#!/usr/bin/env python3
"""Provider-agnostic cross-model read-only auditor ("Zero-Mercy Whip").

Zero external dependencies (Python 3.11+ standard library only).
Prevents author self-certification by dispatching a strictly read-only audit prompt
to an external model CLI (Codex, Claude Code, Gemini CLI, or any custom command)
and enforcing deterministic exit codes plus a verifiable [WHIP_TICKET]:
  Exit 0  -> VERDICT: PASS (ticket issued)
  Exit 3  -> VERDICT: FAIL or missing/ambiguous verdict (fail-closed)
  Exit 2  -> Boundary/blocked-path violation or invalid arguments
  Exit 42 -> Upstream provider rate-limit / quota exhaustion (safe fallback signal)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WHIP_SYSTEM_HEADER = (
    "[INDEPENDENT READ-ONLY AUDIT — ZERO MERCY]\n"
    "You are an independent read-only auditor from a separate model/session.\n"
    "Hard rules:\n"
    "1. Never trust author summaries. Inspect real files, diffs, and raw logs on disk.\n"
    "2. Check for: (a) skipped main pipelines, hardcoded test fixtures, or dead code; "
    "(b) bundled multi-variable edits or tiny-sample hype without controlled proof; "
    "(c) hidden failures, leaks, or broken links/syntax in raw outputs; "
    "(d) downstream patches that violate SSOT or bypass core contracts.\n"
    "3. Your FIRST non-empty line MUST be exactly `VERDICT: PASS` or `VERDICT: FAIL`.\n"
    "   Any real defect, missing evidence, or unverified claim MUST produce `VERDICT: FAIL`.\n"
    "4. Follow with at most 5 concise numbered findings citing concrete `file:line` evidence.\n"
    "--- AUDIT BRIEF ---\n"
)

VERDICT_RE = re.compile(r"^VERDICT: (PASS|FAIL)$")
RATE_LIMIT_RE = re.compile(
    r"(rate.?limit|usage.?limit|quota.?exceeded|too many requests|\b429\b)",
    re.IGNORECASE,
)

# Configurable default presets (override freely via --model / --effort / --config).
DEFAULT_PROVIDER_PRESETS: dict[str, dict[str, dict[str, str]]] = {
    "codex": {
        "fast": {"model": "", "effort": "medium"},
        "work": {"model": "", "effort": "high"},
        "deep": {"model": "", "effort": "high"},
    },
    "claude": {
        "fast": {"model": "", "effort": ""},
        "work": {"model": "", "effort": ""},
        "deep": {"model": "", "effort": ""},
    },
    "gemini": {
        "fast": {"model": "", "effort": ""},
        "work": {"model": "", "effort": ""},
        "deep": {"model": "", "effort": ""},
    },
}


def _normalize_path(p: Path | str) -> str:
    return str(p).replace("\\", "/").rstrip("/").lower()


def load_whip_config(config_path: Path | None) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "blocked_paths": [],
        "presets": DEFAULT_PROVIDER_PRESETS,
        "ledger_path": "",
    }
    if config_path is not None and config_path.is_file():
        loaded = json.loads(config_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            cfg.update(loaded)

    env_blocked = os.environ.get("WHIP_BLOCKED_PATHS", "").strip()
    if env_blocked:
        sep = ";" if ";" in env_blocked else os.pathsep
        existing = list(cfg.get("blocked_paths", []))
        for item in (x.strip() for x in env_blocked.split(sep) if x.strip()):
            if item not in existing:
                existing.append(item)
        cfg["blocked_paths"] = existing
    return cfg


def _expand_path_variants(raw_path: Path | str) -> list[str]:
    variants = [_normalize_path(raw_path)]
    try:
        resolved = _normalize_path(Path(raw_path).resolve())
        if resolved not in variants:
            variants.append(resolved)
    except OSError:
        pass
    return [v for v in variants if v]


def check_blocked_paths(cwd: Path, prompt: str, blocked_paths: list[str]) -> str | None:
    cwd_variants = _expand_path_variants(cwd)
    norm_prompt = prompt.replace("\\", "/").lower()
    for raw_bp in blocked_paths:
        bp_variants = _expand_path_variants(raw_bp)
        for norm_bp in bp_variants:
            if any(cv == norm_bp or cv.startswith(norm_bp + "/") for cv in cwd_variants):
                return f"Target cwd '{cwd}' is inside blocked boundary '{raw_bp}'"
            if norm_bp in norm_prompt:
                return f"Audit prompt references blocked boundary '{raw_bp}'"
    return None


def compute_workspace_fingerprint(cwd: Path) -> str:
    """Compute a deterministic content-addressed fingerprint of the audited directory."""
    root = cwd.resolve()
    if (root / ".git").exists():
        try:
            rev = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                check=False,
            )
            diff = subprocess.run(
                ["git", "-C", str(root), "diff", "HEAD"],
                capture_output=True,
                timeout=10,
                check=False,
            )
            untracked = subprocess.run(
                ["git", "-C", str(root), "ls-files", "-z", "--others", "--exclude-standard"],
                capture_output=True,
                timeout=10,
                check=False,
            )
            if rev.returncode == 0 and diff.returncode == 0 and untracked.returncode == 0:
                h = hashlib.sha256()
                h.update(rev.stdout.strip().encode("utf-8"))
                h.update(b"\0")
                h.update(diff.stdout)
                rel_entries = sorted(
                    raw_name.decode("utf-8", errors="surrogateescape")
                    for raw_name in untracked.stdout.split(b"\x00")
                    if raw_name
                )
                for rel in rel_entries:
                    fp = root / rel
                    if fp.is_file():
                        h.update(rel.encode("utf-8", errors="surrogateescape"))
                        h.update(b"\0")
                        h.update(hashlib.sha256(fp.read_bytes()).digest())
                return f"git:{rev.stdout.strip()[:8]}:{h.hexdigest()[:12]}"
        except OSError:
            pass

    hasher = hashlib.sha256()
    ignored = {".git", "__pycache__", "node_modules", ".venv", "venv"}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in ignored for part in rel_parts):
            continue
        hasher.update(path.relative_to(root).as_posix().encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(hashlib.sha256(path.read_bytes()).digest())
    return f"tree:{hasher.hexdigest()[:16]}"


def parse_verdict(output_text: str) -> str:
    """Parse strict first non-empty line `VERDICT: PASS|FAIL`; require substantive evidence for PASS."""
    non_empty = [line.strip() for line in output_text.splitlines() if line.strip()]
    if not non_empty:
        return "EMPTY"
    match = VERDICT_RE.match(non_empty[0])
    if not match:
        return "AMBIGUOUS"
    verdict = match.group(1).upper()
    if verdict == "PASS":
        evidence_chars = sum(len(re.sub(r"\s+", "", ln)) for ln in non_empty[1:])
        if evidence_chars < 12:
            return "INSUFFICIENT_EVIDENCE"
    return verdict


def _split_custom_cmd(custom_cmd: str) -> list[str]:
    tokens = shlex.split(custom_cmd, posix=(os.name != "nt"))
    if os.name == "nt":
        cleaned: list[str] = []
        for tok in tokens:
            if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ("'", '"'):
                cleaned.append(tok[1:-1])
            else:
                cleaned.append(tok)
        return cleaned
    return tokens


def build_provider_command(
    provider: str,
    cwd: Path,
    model: str,
    effort: str,
    custom_cmd: str,
    output_file: Path | None = None,
) -> list[str]:
    """Construct the read-only CLI invocation for the selected provider."""
    if provider == "custom":
        if not custom_cmd.strip():
            raise ValueError("--custom-cmd is required when --provider custom is used")
        return _split_custom_cmd(custom_cmd)

    if provider == "codex":
        exe = shutil.which("codex") or "codex"
        cmd = [
            exe,
            "exec",
            "--sandbox",
            "read-only",
            "--ephemeral",
            "--skip-git-repo-check",
            "-C",
            str(cwd),
        ]
        if output_file is not None:
            cmd.extend(["-o", str(output_file)])
        if model:
            cmd.extend(["-m", model])
        if effort:
            cmd.extend(["-c", f'model_reasoning_effort="{effort}"'])
        cmd.append("-")
        return cmd

    if provider == "claude":
        exe = shutil.which("claude") or "claude"
        cmd = [exe, "-p", "--permission-mode", "plan"]
        if model:
            cmd.extend(["--model", model])
        return cmd

    if provider == "gemini":
        exe = shutil.which("gemini") or "gemini"
        cmd = [exe, "-p", "-"]
        if model:
            cmd.extend(["-m", model])
        return cmd

    raise ValueError(f"Unsupported provider: {provider}")


def _append_ledger(ledger_path: Path, entry: dict[str, Any]) -> None:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _print_usage(ledger_path: Path) -> int:
    if not ledger_path.is_file():
        print(json.dumps({"ledger": str(ledger_path), "total_runs": 0, "by_verdict": {}}, indent=2))
        return 0
    rows = []
    for line in ledger_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    by_verdict: dict[str, int] = {}
    by_provider: dict[str, int] = {}
    for r in rows:
        v = str(r.get("verdict", "UNKNOWN"))
        p = str(r.get("provider", "unknown"))
        by_verdict[v] = by_verdict.get(v, 0) + 1
        by_provider[p] = by_provider.get(p, 0) + 1
    print(
        json.dumps(
            {
                "ledger": str(ledger_path),
                "total_runs": len(rows),
                "by_verdict": by_verdict,
                "by_provider": by_provider,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Provider-agnostic cross-model read-only auditor with deterministic [WHIP_TICKET]."
    )
    parser.add_argument(
        "--provider",
        default="codex",
        choices=("codex", "claude", "gemini", "custom"),
        help="External read-only CLI provider (default: codex).",
    )
    parser.add_argument(
        "--tier",
        default="work",
        choices=("fast", "work", "deep"),
        help="Audit difficulty tier (default: work).",
    )
    parser.add_argument("--model", default="", help="Optional explicit model override.")
    parser.add_argument("--effort", default="", help="Optional explicit reasoning effort override.")
    parser.add_argument("--custom-cmd", default="", help="Command line for --provider custom (reads prompt on stdin).")
    parser.add_argument("--cwd", type=Path, default=Path("."), help="Target repository directory to audit.")
    parser.add_argument("--prompt", default="", help="Inline audit brief.")
    parser.add_argument("--prompt-file", type=Path, default=None, help="Read audit brief from UTF-8 file.")
    parser.add_argument("--config", type=Path, default=None, help="Optional JSON config (blocked_paths, presets).")
    parser.add_argument("--ledger", type=Path, default=None, help="Optional JSONL audit ledger file path.")
    parser.add_argument("--timeout", type=int, default=300, help="Execution timeout in seconds (default: 300).")
    parser.add_argument("--dry-run", action="store_true", help="Print resolved command & ticket preview without executing.")
    parser.add_argument("--usage", action="store_true", help="Show summary of recorded audit runs from --ledger.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_whip_config(args.config)

    ledger_path = args.ledger or (Path(cfg["ledger_path"]) if cfg.get("ledger_path") else None)
    if args.usage:
        if ledger_path is None:
            print(json.dumps({"error": "Provide --ledger <path> to view audit usage"}, indent=2), file=sys.stderr)
            return 2
        return _print_usage(ledger_path)

    brief = args.prompt
    if args.prompt_file is not None:
        if not args.prompt_file.is_file():
            print(json.dumps({"error": f"Prompt file not found: {args.prompt_file}"}), file=sys.stderr)
            return 2
        brief = args.prompt_file.read_text(encoding="utf-8")

    if not brief.strip():
        print(json.dumps({"error": "Provide --prompt or --prompt-file with an audit brief"}), file=sys.stderr)
        return 2

    if not args.cwd.is_dir():
        print(json.dumps({"error": f"Target --cwd directory does not exist: {args.cwd}"}), file=sys.stderr)
        return 2

    blocked_reason = check_blocked_paths(args.cwd, brief, [str(x) for x in cfg.get("blocked_paths", [])])
    if blocked_reason:
        print(json.dumps({"verdict": "BLOCKED", "reason": blocked_reason}, ensure_ascii=False), file=sys.stderr)
        return 2

    preset = cfg.get("presets", {}).get(args.provider, {}).get(args.tier, {})
    model = args.model or str(preset.get("model", ""))
    effort = args.effort or str(preset.get("effort", ""))

    codex_out_path: Path | None = None
    if args.provider == "codex" and not args.dry_run:
        with tempfile.NamedTemporaryFile(
            prefix="whip-codex-", suffix=".txt", delete=False
        ) as tf:
            codex_out_path = Path(tf.name)

    try:
        cmd = build_provider_command(
            args.provider,
            args.cwd.resolve(),
            model,
            effort,
            args.custom_cmd,
            output_file=codex_out_path,
        )
    except ValueError as exc:
        if codex_out_path is not None:
            codex_out_path.unlink(missing_ok=True)
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    full_prompt = WHIP_SYSTEM_HEADER + brief.strip() + "\n"
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    workspace_fp = compute_workspace_fingerprint(args.cwd)
    preview_hash = hashlib.sha256(
        f"{now_iso}|{args.provider}|{model}|{workspace_fp}|{brief}".encode("utf-8")
    ).hexdigest()[:12]
    ticket_id = f"WHIP-{preview_hash.upper()}"

    if args.dry_run:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "ticket_id": ticket_id,
                    "provider": args.provider,
                    "tier": args.tier,
                    "model": model or "(provider-default)",
                    "effort": effort or "(provider-default)",
                    "cwd": str(args.cwd.resolve()),
                    "workspace_fingerprint": workspace_fp,
                    "command": cmd,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    try:
        proc = subprocess.run(
            cmd,
            input=full_prompt,
            cwd=str(args.cwd.resolve()),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=args.timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        if codex_out_path is not None:
            codex_out_path.unlink(missing_ok=True)
        print(json.dumps({"error": f"Provider CLI not found: {exc}"}, ensure_ascii=False), file=sys.stderr)
        return 2
    except subprocess.TimeoutExpired:
        if codex_out_path is not None:
            codex_out_path.unlink(missing_ok=True)
        print(json.dumps({"verdict": "FAIL", "error": f"Audit timed out after {args.timeout}s"}), file=sys.stderr)
        return 3

    final_output = proc.stdout
    if codex_out_path is not None:
        try:
            if codex_out_path.is_file():
                captured = codex_out_path.read_text(encoding="utf-8", errors="replace").strip()
                if captured:
                    final_output = captured
        finally:
            codex_out_path.unlink(missing_ok=True)

    combined_err = f"{final_output}\n{proc.stderr}"
    if proc.returncode != 0 and RATE_LIMIT_RE.search(combined_err):
        ticket = {
            "ticket_id": ticket_id,
            "verdict": "RATE_LIMITED",
            "provider": args.provider,
            "tier": args.tier,
            "model": model or "(provider-default)",
            "timestamp": now_iso,
            "exit_code": 42,
        }
        if ledger_path is not None:
            _append_ledger(ledger_path, ticket)
        print(f"[WHIP_TICKET] {json.dumps(ticket, ensure_ascii=False)}", file=sys.stderr)
        return 42

    verdict = parse_verdict(final_output)
    passed = verdict == "PASS" and proc.returncode == 0
    exit_code = 0 if passed else 3
    output_sha256 = hashlib.sha256(final_output.encode("utf-8")).hexdigest()[:16]
    bound_hash = hashlib.sha256(
        f"{now_iso}|{args.provider}|{model}|{workspace_fp}|{output_sha256}".encode("utf-8")
    ).hexdigest()[:12]
    ticket_id = f"WHIP-{bound_hash.upper()}"

    ticket = {
        "ticket_id": ticket_id,
        "verdict": "PASS" if passed else "FAIL",
        "parsed_verdict": verdict,
        "provider": args.provider,
        "tier": args.tier,
        "model": model or "(provider-default)",
        "workspace_fingerprint": workspace_fp,
        "output_sha256": output_sha256,
        "timestamp": now_iso,
        "provider_returncode": proc.returncode,
        "exit_code": exit_code,
    }
    if ledger_path is not None:
        _append_ledger(ledger_path, ticket)

    if final_output.strip():
        print(final_output.strip())
    elif proc.stderr.strip():
        print(proc.stderr.strip(), file=sys.stderr)
    print(f"\n[WHIP_TICKET] {json.dumps(ticket, ensure_ascii=False)}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
