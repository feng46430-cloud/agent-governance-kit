#!/usr/bin/env python3
"""Cross-platform lifecycle hook guard for AI coding agents.

Zero external dependencies (Python 3.11+ standard library only).
One shared deterministic policy core + thin host dialect adapters:
  --adapter agy            Reads AGY PreToolUse/PostToolUse camelCase JSON on stdin,
                           emits {"decision": "allow"|"deny", "reason": "..."} on stdout.
  --adapter codex          Reads Codex CLI PreToolUse/PostToolUse JSON on stdin,
                           blocks with exit code 2 + stderr reason (0 = allow).
  --adapter git-pre-commit Runs hygiene_gate.py against the target repository root.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

# Ensure sibling cli module imports work regardless of working directory.
_CLI_DIR = Path(__file__).resolve().parent
if str(_CLI_DIR) not in sys.path:
    sys.path.insert(0, str(_CLI_DIR))

from hygiene_gate import (  # noqa: E402
    LOCAL_USER_PATH_RE,
    SECRET_PATTERNS,
    decode_strict_utf8,
    run_root_gate,
)

SHELL_TOOL_NAMES = {
    "run_command",
    "bash",
    "shell",
    "shell_command",
    "exec_command",
    "terminal",
}

WRITE_TOOL_NAMES = {
    "write_file",
    "write_to_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "write",
    "edit",
    "apply_patch",
}

SHELL_FILE_WRITE_HINT_RE = re.compile(
    r"(?is)(?:\*\*\*\s*Begin Patch|\bapply_patch\b|<<-?\s*['\"]?[A-Za-z0-9_]+['\"]?|\bSet-Content\b|\bOut-File\b|\btee\b|(?<![0-9&])>{1,2}\s*[^\s&|])"
)

DANGEROUS_SHELL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "DESTRUCTIVE_RM_ROOT",
        re.compile(
            r"(?i)\brm\s+-[a-z]*r[a-z]*f[a-z]*\s+(?:/(?:\s|$|\*)|~(?:/|\s|$)|\$HOME(?:/|\s|$)|[A-Za-z]:[/\\](?:\s|$|\*))"
        ),
    ),
    (
        "DESTRUCTIVE_RM_RF_ALT",
        re.compile(
            r"(?i)\brm\s+-[a-z]*f[a-z]*r[a-z]*\s+(?:/(?:\s|$|\*)|~(?:/|\s|$)|\$HOME(?:/|\s|$)|[A-Za-z]:[/\\](?:\s|$|\*))"
        ),
    ),
    (
        "FORCE_PUSH_PROTECTED_BRANCH",
        re.compile(
            r"(?i)\bgit\s+push\b[^\n;|&]*(?:--force\b|-f\b)[^\n;|&]*\b(?:main|master)\b"
        ),
    ),
    (
        "FORCE_PUSH_PROTECTED_REV",
        re.compile(
            r"(?i)\bgit\s+push\b[^\n;|&]*\b(?:main|master)\b[^\n;|&]*(?:--force\b|-f\b)"
        ),
    ),
    (
        "GIT_RESET_HARD",
        re.compile(r"(?i)\bgit\s+reset\s+--hard\b"),
    ),
    (
        "REMOTE_PIPE_TO_SHELL",
        re.compile(r"(?i)\b(?:curl|wget)\b[^\n|]*\|\s*(?:sh|bash|zsh|pwsh|powershell)\b"),
    ),
    (
        "POWERSHELL_REMOTE_IEX",
        re.compile(r"(?i)(?:irm|iwr|Invoke-RestMethod|Invoke-WebRequest)\b[^\n|]*\|\s*(?:iex|Invoke-Expression)\b"),
    ),
)


def load_policy_config(config_path: Path | None) -> dict[str, Any]:
    """Load optional JSON policy configuration and merge env overrides."""
    config: dict[str, Any] = {
        "blocked_paths": [],
        "allow_local_user_paths_in_writes": False,
        "allow_local_user_paths_in_shell": True,
        "extra_blocked_shell_patterns": [],
    }
    if config_path is not None and config_path.is_file():
        loaded = json.loads(config_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            config.update(loaded)

    env_blocked = os.environ.get("AGENT_GUARD_BLOCKED_PATHS", "").strip()
    if env_blocked:
        sep = ";" if ";" in env_blocked else os.pathsep
        extras = [item.strip() for item in env_blocked.split(sep) if item.strip()]
        existing = list(config.get("blocked_paths", []))
        for item in extras:
            if item not in existing:
                existing.append(item)
        config["blocked_paths"] = existing

    return config


def _normalize_path_str(raw: str) -> str:
    return raw.replace("\\", "/").rstrip("/").lower()


def _path_variants(raw: str) -> list[str]:
    norm = _normalize_path_str(raw)
    variants = [norm] if norm else []
    try:
        p = Path(raw)
        if p.exists():
            resolved = _normalize_path_str(str(p.resolve()))
            if resolved and resolved not in variants:
                variants.append(resolved)
    except OSError:
        pass
    return variants


def _matches_blocked_path(text: str, blocked_paths: list[str]) -> str | None:
    if not text or not blocked_paths:
        return None
    text_variants = _path_variants(text)
    for bp in blocked_paths:
        bp_variants = _path_variants(bp)
        for norm_bp in bp_variants:
            if any(norm_bp in tv for tv in text_variants):
                return bp
    return None


def _extract_tool_info(payload: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    """Normalize AGY and Codex hook payloads into (event_name, tool_name, tool_args)."""
    event_name = str(
        payload.get("hookEventName")
        or payload.get("hook_event_name")
        or payload.get("event")
        or "PreToolUse"
    )

    # AGY format: {"toolCall": {"name": "run_command", "args": {...}}}
    tool_call = payload.get("toolCall")
    if isinstance(tool_call, dict):
        name = str(tool_call.get("name") or "")
        args = tool_call.get("args")
        return event_name, name, args if isinstance(args, dict) else {}

    # Codex / Claude format: {"tool_name": "Bash", "tool_input": {...}}
    name = str(payload.get("tool_name") or payload.get("toolName") or payload.get("name") or "")
    raw_input = payload.get("tool_input")
    if raw_input is None:
        raw_input = payload.get("toolInput")
    if raw_input is None:
        raw_input = payload.get("input")
    if isinstance(raw_input, str):
        try:
            parsed = json.loads(raw_input)
            raw_input = parsed if isinstance(parsed, dict) else {"command": raw_input}
        except json.JSONDecodeError:
            raw_input = {"command": raw_input}
    return event_name, name, raw_input if isinstance(raw_input, dict) else {}


def _collect_strings(obj: Any) -> list[str]:
    found: list[str] = []
    if isinstance(obj, str):
        found.append(obj)
    elif isinstance(obj, dict):
        for val in obj.values():
            found.extend(_collect_strings(val))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_collect_strings(item))
    return found


def evaluate_pre_tool_use(
    tool_name: str,
    tool_args: dict[str, Any],
    cwd: str,
    config: dict[str, Any],
) -> tuple[bool, list[str]]:
    """Evaluate a PreToolUse invocation. Returns (allowed, list_of_reasons)."""
    reasons: list[str] = []
    norm_tool = tool_name.strip().lower()
    blocked_paths = [str(p) for p in config.get("blocked_paths", []) if str(p).strip()]

    # 1. Path boundary protection (checks cwd + explicit path arguments + command strings).
    if blocked_paths:
        hit_cwd = _matches_blocked_path(cwd, blocked_paths)
        if hit_cwd:
            reasons.append(f"BLOCKED_PATH_BOUNDARY: cwd matches protected path '{hit_cwd}'")
        for key in ("Path", "path", "file_path", "TargetFile", "target_file", "CommandLine", "command", "cmd"):
            val = tool_args.get(key)
            if isinstance(val, str):
                hit = _matches_blocked_path(val, blocked_paths)
                if hit:
                    reasons.append(f"BLOCKED_PATH_BOUNDARY: argument '{key}' references protected path '{hit}'")
                    break

    # 2. Shell command safety checks.
    if norm_tool in SHELL_TOOL_NAMES or any(k in tool_args for k in ("CommandLine", "command", "cmd")):
        cmd_text = str(
            tool_args.get("CommandLine")
            or tool_args.get("command")
            or tool_args.get("cmd")
            or ""
        )
        for code, pattern in DANGEROUS_SHELL_PATTERNS:
            if pattern.search(cmd_text):
                reasons.append(f"{code}: blocked dangerous shell command")
        for idx, raw_pat in enumerate(config.get("extra_blocked_shell_patterns", []), start=1):
            try:
                if re.search(str(raw_pat), cmd_text):
                    reasons.append(f"CUSTOM_SHELL_BLOCK_{idx}: command matched configured block pattern")
            except re.error:
                continue
        for key_name, pattern in SECRET_PATTERNS:
            if pattern.search(cmd_text):
                reasons.append(f"SECRET_IN_SHELL_COMMAND: detected {key_name}")
        is_shell_file_write = bool(SHELL_FILE_WRITE_HINT_RE.search(cmd_text))
        if (not config.get("allow_local_user_paths_in_shell", True)) or (
            is_shell_file_write and not config.get("allow_local_user_paths_in_writes", False)
        ):
            if LOCAL_USER_PATH_RE.search(cmd_text):
                code_tag = (
                    "LOCAL_USER_PATH_IN_FILE_WRITE"
                    if is_shell_file_write
                    else "LOCAL_USER_PATH_IN_SHELL"
                )
                reasons.append(f"{code_tag}: local user profile path detected")

    # 3. File write/edit leak guard.
    if norm_tool in WRITE_TOOL_NAMES or any(
        k in tool_args
        for k in (
            "Content",
            "content",
            "CodeContent",
            "Replacement",
            "ReplacementContent",
            "new_string",
            "patch",
            "ReplacementChunks",
        )
    ):
        target_path = str(
            tool_args.get("Path")
            or tool_args.get("path")
            or tool_args.get("file_path")
            or tool_args.get("TargetFile")
            or ""
        )
        content_keys = (
            "Content",
            "content",
            "CodeContent",
            "Replacement",
            "ReplacementContent",
            "new_string",
            "patch",
            "ReplacementChunks",
            "input",
            "command",
        )
        blobs: list[str] = []
        for k in content_keys:
            if k in tool_args:
                if k == "command" and norm_tool not in WRITE_TOOL_NAMES:
                    continue
                blobs.extend(_collect_strings(tool_args[k]))
        combined = "\n".join(blobs)

        for key_name, pattern in SECRET_PATTERNS:
            if pattern.search(combined):
                msg = f"SECRET_IN_FILE_WRITE: detected {key_name} in '{target_path or norm_tool}'"
                if msg not in reasons:
                    reasons.append(msg)
        if not config.get("allow_local_user_paths_in_writes", False):
            if LOCAL_USER_PATH_RE.search(combined):
                msg = f"LOCAL_USER_PATH_IN_FILE_WRITE: hardcoded user path detected in '{target_path or norm_tool}'"
                if msg not in reasons:
                    reasons.append(msg)

    return len(reasons) == 0, reasons


def evaluate_post_tool_use(tool_name: str, tool_args: dict[str, Any]) -> list[str]:
    """Optional PostToolUse encoding check on written files (advisory warnings)."""
    warnings: list[str] = []
    norm_tool = tool_name.strip().lower()
    if norm_tool not in WRITE_TOOL_NAMES:
        return warnings
    target = str(
        tool_args.get("Path")
        or tool_args.get("path")
        or tool_args.get("file_path")
        or tool_args.get("TargetFile")
        or ""
    ).strip()
    if not target:
        return warnings
    target_path = Path(target)
    if target_path.is_file():
        _, enc_errors = decode_strict_utf8(target_path)
        for err in enc_errors:
            warnings.append(f"{err['code']}: {err['detail']} ({target_path.name})")
    return warnings


def _read_stdin_json() -> dict[str, Any]:
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def run_agy_adapter(payload: dict[str, Any], config: dict[str, Any]) -> int:
    event_name, tool_name, tool_args = _extract_tool_info(payload)
    cwd = str(payload.get("cwd") or "")
    if event_name.lower() == "posttooluse":
        # AGY PostToolUse expects an empty JSON object `{}` on stdout.
        _ = evaluate_post_tool_use(tool_name, tool_args)
        print("{}")
        return 0

    allowed, reasons = evaluate_pre_tool_use(tool_name, tool_args, cwd, config)
    if allowed:
        print(json.dumps({"decision": "allow"}, ensure_ascii=False))
    else:
        print(
            json.dumps(
                {
                    "decision": "deny",
                    "reason": "Blocked by agent-governance hook_guard: " + "; ".join(reasons),
                },
                ensure_ascii=False,
            )
        )
    return 0


def run_codex_adapter(payload: dict[str, Any], config: dict[str, Any]) -> int:
    event_name, tool_name, tool_args = _extract_tool_info(payload)
    cwd = str(payload.get("cwd") or "")
    if event_name.lower() == "posttooluse":
        warnings = evaluate_post_tool_use(tool_name, tool_args)
        if warnings:
            print("hook_guard PostToolUse warning: " + "; ".join(warnings), file=sys.stderr)
        return 0

    allowed, reasons = evaluate_pre_tool_use(tool_name, tool_args, cwd, config)
    if allowed:
        return 0

    print(
        "Blocked by agent-governance hook_guard: " + "; ".join(reasons),
        file=sys.stderr,
    )
    # Codex CLI hard-blocks PreToolUse execution on exit code 2.
    return 2


def run_git_pre_commit_adapter(root_dir: Path) -> int:
    report = run_root_gate(root_dir)
    if report["passed"]:
        return 0
    print(json.dumps(report, ensure_ascii=False, indent=2), file=sys.stderr)
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Portable lifecycle hook guard (AGY / Codex CLI / Git pre-commit)."
    )
    parser.add_argument(
        "--adapter",
        required=True,
        choices=("agy", "codex", "git-pre-commit"),
        help="Host hook protocol adapter.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional JSON policy config (blocked_paths, extra_blocked_shell_patterns, etc.).",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Repository root directory (used by git-pre-commit adapter).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_policy_config(args.config)

    if args.adapter == "git-pre-commit":
        return run_git_pre_commit_adapter(args.root)

    payload = _read_stdin_json()
    if args.adapter == "agy":
        return run_agy_adapter(payload, config)
    if args.adapter == "codex":
        return run_codex_adapter(payload, config)
    return 2


if __name__ == "__main__":
    sys.exit(main())
