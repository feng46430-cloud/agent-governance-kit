#!/usr/bin/env python3
"""Portable cross-platform hygiene and governance gate CLI.

Zero external dependencies (Python 3.11+ standard library only).
Checks:
  --root <dir>            Strict UTF-8 (no BOM/NUL), secret & local-user-path leaks,
                          broken relative Markdown links, Mermaid CJK line overflow (>12).
  --rules-dir <dir>       Verifies every *.md rule preserves `trigger: always_on` YAML frontmatter.
  --mistake-ledger <file> Parses LastAuditedMistakeId and emits quantitative red-team trigger JSON.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import unquote

SUPPORTED_EXTENSIONS = {".md", ".py", ".mjs", ".js", ".json", ".svg", ".html", ".htm"}
IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".venv",
    "venv",
    "dist",
    "build",
    "Library",
    "Temp",
    "Obj",
    "Logs",
    "UserSettings",
}

UTF8_BOM = b"\xef\xbb\xbf"
UTF16_LE_BOM = b"\xff\xfe"
UTF16_BE_BOM = b"\xfe\xff"
UTF32_LE_BOM = b"\xff\xfe\x00\x00"
UTF32_BE_BOM = b"\x00\x00\xfe\xff"

# Compiled leak detectors (written so this source file never self-matches).
LOCAL_USER_PATH_RE = re.compile(
    r"(?i)(?:[A-Za-z]:[/\\]Users[/\\][A-Za-z0-9._-]+|(?<![A-Za-z0-9._-])/(?:Users|home)/[A-Za-z0-9._-]+)"
)

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("OPENAI_STYLE_KEY", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("GITHUB_PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("SLACK_TOKEN", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("PRIVATE_KEY_HEADER", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
)

CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]")
MERMAID_BR_SPLIT_RE = re.compile(r"(?i)<br\s*/?>|\\n")
MERMAID_ARROW_SPLIT_RE = re.compile(r"(?:<-->|<-\.->|<==>|-->|---|-\.->|==>|--x|--o|-\.-)")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
URI_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")

TRIGGER_LINE_RE = re.compile(r"^\s*trigger\s*:\s*['\"]?always_on['\"]?\s*(?:#.*)?$")
MISTAKE_ID_RE = re.compile(r"^([A-Za-z]+)-(\d+)$")
CURSOR_ID_RE = re.compile(r"LastAuditedMistakeId[^\n\r]*?([A-Za-z]+)-(\d+)")
CURSOR_NONE_RE = re.compile(r"(?i)LastAuditedMistakeId[^\n\r]*?\b(NONE|0)\b")

SCRIPT_TAG_RE = re.compile(r"(?is)<script\b([^>]*)>(.*?)</script>")
SCRIPT_SRC_ATTR_RE = re.compile(r"(?i)(?<![A-Za-z0-9_-])src\s*=")
SCRIPT_TYPE_ATTR_RE = re.compile(r"""(?i)(?<![A-Za-z0-9_-])type\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""")
JS_SCRIPT_TYPES = {"", "text/javascript", "application/javascript", "module"}
CROSS_REPO_GH_URL_RE = re.compile(
    r"https://(?:"
    r"raw\.githubusercontent\.com/(?P<raw_owner>[^/\s]+)/(?P<raw_repo>[^/\s]+)/(?P<raw_branch>[^/\s]+)/(?P<raw_path>[^\s\)\"'\<\>#?]+)"
    r"|"
    r"github\.com/(?P<gh_owner>[^/\s]+)/(?P<gh_repo>[^/\s]+)/(?:blob|tree)/(?P<gh_branch>[^/\s]+)/(?P<gh_path>[^\s\)\"'\<\>#?]+)"
    r")"
)


def _redact_path_str(raw: Path | str) -> str:
    text = str(raw)
    if LOCAL_USER_PATH_RE.search(text):
        return LOCAL_USER_PATH_RE.sub("<LOCAL_USER_PATH>", text)
    return text


def _rel_str(path: Path, base: Path) -> str:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return _redact_path_str(path.as_posix())


def decode_strict_utf8(path: Path) -> tuple[str | None, list[dict[str, Any]]]:
    """Read raw bytes and enforce strict UTF-8 without BOM or NUL bytes."""
    raw = path.read_bytes()
    errors: list[dict[str, Any]] = []

    if raw.startswith(UTF32_LE_BOM) or raw.startswith(UTF32_BE_BOM):
        errors.append({"code": "UTF32_BOM_FORBIDDEN", "detail": "UTF-32 BOM detected"})
        return None, errors
    if raw.startswith(UTF16_LE_BOM) or raw.startswith(UTF16_BE_BOM):
        errors.append({"code": "UTF16_BOM_FORBIDDEN", "detail": "UTF-16 BOM detected"})
        return None, errors
    if raw.startswith(UTF8_BOM):
        errors.append({"code": "UTF8_BOM_FORBIDDEN", "detail": "UTF-8 BOM detected"})
        return None, errors
    if b"\x00" in raw:
        errors.append({"code": "NUL_BYTE_FORBIDDEN", "detail": "NUL byte (\\x00) detected"})
        return None, errors

    try:
        return raw.decode("utf-8", errors="strict"), errors
    except UnicodeDecodeError as exc:
        errors.append({"code": "INVALID_UTF8", "detail": f"Strict UTF-8 decode failed: {exc}"})
        return None, errors


def _strip_fenced_blocks(lines: list[str]) -> tuple[list[str], list[tuple[int, str]]]:
    """Return lines outside fenced code blocks (preserving indices) and mermaid lines."""
    outside_lines: list[str] = []
    mermaid_lines: list[tuple[int, str]] = []

    in_fence = False
    fence_char = ""
    fence_len = 0
    in_mermaid = False

    for idx, line in enumerate(lines, start=1):
        match = FENCE_OPEN_RE.match(line)
        if not in_fence:
            if match:
                marker, info = match.group(1), match.group(2).strip().lower()
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                in_mermaid = info.startswith("mermaid")
                outside_lines.append("")
                continue
            outside_lines.append(line)
        else:
            stripped = line.strip()
            if (
                stripped.startswith(fence_char * fence_len)
                and set(stripped) == {fence_char}
            ):
                in_fence = False
                in_mermaid = False
                outside_lines.append("")
                continue
            if in_mermaid:
                mermaid_lines.append((idx, line))
            outside_lines.append("")

    return outside_lines, mermaid_lines


def _extract_link_target(raw_target: str) -> str:
    target = raw_target.strip()
    if not target:
        return ""
    if target.startswith("<") and ">" in target:
        return target[1 : target.index(">")].strip()
    return target.split()[0].strip()


def _check_markdown(
    file_path: Path,
    rel_path: str,
    text: str,
    root_dir: Path,
    max_mermaid_cjk: int = 12,
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    lines = text.splitlines()
    outside_lines, mermaid_lines = _strip_fenced_blocks(lines)

    for line_no, line in enumerate(outside_lines, start=1):
        if not line:
            continue
        cleaned = INLINE_CODE_RE.sub("", line)
        for match in MD_LINK_RE.finditer(cleaned):
            raw_target = _extract_link_target(match.group(1))
            if not raw_target or raw_target.startswith("#"):
                continue
            if URI_SCHEME_RE.match(raw_target):
                continue
            if raw_target.startswith("<") or raw_target.startswith("{"):
                continue

            path_part = raw_target.split("#", 1)[0].split("?", 1)[0].strip()
            if not path_part:
                continue
            path_part = unquote(path_part)

            if path_part.startswith("/"):
                resolved = (root_dir / path_part.lstrip("/")).resolve()
            else:
                resolved = (file_path.parent / path_part).resolve()

            if not resolved.exists():
                violations.append(
                    {
                        "file": rel_path,
                        "line": line_no,
                        "code": "BROKEN_RELATIVE_LINK",
                        "detail": f"Broken relative link target: {_redact_path_str(raw_target)}",
                    }
                )

    for line_no, line in mermaid_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("%%"):
            continue
        for visual_part in MERMAID_BR_SPLIT_RE.split(stripped):
            chunks = MERMAID_ARROW_SPLIT_RE.split(visual_part)
            for chunk in chunks:
                cjk_count = len(CJK_CHAR_RE.findall(chunk))
                if cjk_count > max_mermaid_cjk:
                    violations.append(
                        {
                            "file": rel_path,
                            "line": line_no,
                            "code": "MERMAID_CJK_OVERFLOW",
                            "detail": f"Mermaid line segment has {cjk_count} CJK chars (limit {max_mermaid_cjk})",
                        }
                    )
                    break

    return violations


def _load_repo_map(
    repo_map_path: Path | None, owner_override: str = ""
) -> tuple[str, str, dict[str, Path]]:
    """Load optional JSON mapping GitHub repo names to local directories for cross-repo 404 checks."""
    if repo_map_path is None:
        return owner_override.strip(), "", {}
    raw = json.loads(repo_map_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("repo-map JSON must be an object")
    owner = owner_override.strip() or str(raw.get("owner", "")).strip()
    branch_filter = str(raw.get("branch", "")).strip()
    entries = raw.get("repos") if isinstance(raw.get("repos"), dict) else raw
    base_dir = repo_map_path.resolve().parent
    resolved_map: dict[str, Path] = {}
    for repo_name, repo_target in entries.items():
        if repo_name in {"owner", "branch"} and not isinstance(raw.get("repos"), dict):
            continue
        if not isinstance(repo_target, str) or not repo_target.strip():
            continue
        candidate = Path(repo_target)
        if not candidate.is_absolute():
            candidate = (base_dir / candidate).resolve()
        resolved_map[str(repo_name)] = candidate
    return owner, branch_filter, resolved_map


def _check_cross_repo_refs(
    rel_path: str,
    text: str,
    owner_filter: str,
    branch_filter: str,
    repo_map: dict[str, Path],
) -> list[dict[str, Any]]:
    if not repo_map:
        return []
    violations: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for match in CROSS_REPO_GH_URL_RE.finditer(line):
            owner = match.group("raw_owner") or match.group("gh_owner") or ""
            repo_name = match.group("raw_repo") or match.group("gh_repo") or ""
            branch = match.group("raw_branch") or match.group("gh_branch") or ""
            raw_target = match.group("raw_path") or match.group("gh_path") or ""
            if owner_filter and owner.lower() != owner_filter.lower():
                continue
            if repo_name not in repo_map:
                continue
            if branch_filter and branch != branch_filter:
                violations.append(
                    {
                        "file": rel_path,
                        "line": line_no,
                        "code": "CROSS_REPO_BRANCH_MISMATCH",
                        "detail": f"Expected branch '{branch_filter}' for {owner}/{repo_name}, got '{branch}'",
                    }
                )
                continue
            repo_dir = repo_map[repo_name]
            if not repo_dir.is_dir():
                violations.append(
                    {
                        "file": rel_path,
                        "line": line_no,
                        "code": "MISSING_MAPPED_REPO_DIR",
                        "detail": f"Mapped local directory missing for repo '{repo_name}'",
                    }
                )
                continue
            target_rel = unquote(raw_target).rstrip(".,;:")
            if not target_rel:
                continue
            target_path = (repo_dir / target_rel).resolve()
            if not target_path.exists():
                violations.append(
                    {
                        "file": rel_path,
                        "line": line_no,
                        "code": "BROKEN_CROSS_REPO_REF",
                        "detail": f"Cross-repo target missing: {owner}/{repo_name}/{branch}/{target_rel}",
                    }
                )
    return violations


def _check_inline_html_scripts(
    rel_path: str,
    text: str,
    node_exe: str | None,
) -> tuple[list[dict[str, Any]], int, bool]:
    """Validate inline JavaScript <script> blocks inside HTML files via `node --check`."""
    violations: list[dict[str, Any]] = []
    checked_blocks = 0
    skipped_no_node = False

    for match in SCRIPT_TAG_RE.finditer(text):
        attrs = match.group(1) or ""
        body = match.group(2) or ""
        if SCRIPT_SRC_ATTR_RE.search(attrs) or not body.strip():
            continue
        type_match = SCRIPT_TYPE_ATTR_RE.search(attrs)
        if type_match:
            script_type = (type_match.group(1) or type_match.group(2) or type_match.group(3) or "").strip().lower()
            if script_type not in JS_SCRIPT_TYPES:
                continue

        line_no = text.count("\n", 0, match.start()) + 1
        if not node_exe:
            skipped_no_node = True
            continue

        checked_blocks += 1
        is_module = bool(type_match and (type_match.group(1) or type_match.group(2) or type_match.group(3) or "").strip().lower() == "module")
        suffix = ".mjs" if is_module else ".js"
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=suffix,
                delete=False,
            ) as tmp:
                tmp.write(body)
                tmp_path = Path(tmp.name)
            proc = subprocess.run(
                [node_exe, "--check", str(tmp_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                check=False,
            )
            if proc.returncode != 0:
                err_line = (proc.stderr or proc.stdout).strip().splitlines()
                summary = err_line[-1] if err_line else "JavaScript syntax check failed"
                violations.append(
                    {
                        "file": rel_path,
                        "line": line_no,
                        "code": "INLINE_HTML_JS_SYNTAX_ERROR",
                        "detail": f"Inline <script> syntax error: {summary}",
                    }
                )
        finally:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    return violations, checked_blocks, skipped_no_node


def run_root_gate(
    root_dir: Path,
    repo_map_path: Path | None = None,
    owner_override: str = "",
    allow_skip_html_js: bool = False,
) -> dict[str, Any]:
    """Scan --root directory for encoding, leaks, links, Mermaid CJK, cross-repo refs, and HTML JS."""
    if not root_dir.is_dir():
        return {
            "passed": False,
            "checked_files": 0,
            "violations": [
                {
                    "file": _redact_path_str(root_dir),
                    "line": 0,
                    "code": "INVALID_ROOT_DIR",
                    "detail": "Root directory does not exist",
                }
            ],
        }

    try:
        owner_filter, branch_filter, repo_map = _load_repo_map(
            repo_map_path, owner_override=owner_override
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {
            "passed": False,
            "checked_files": 0,
            "violations": [
                {
                    "file": str(repo_map_path),
                    "line": 0,
                    "code": "INVALID_REPO_MAP",
                    "detail": f"Failed to load --repo-map: {exc}",
                }
            ],
        }
    node_exe = shutil.which("node")
    root_resolved = root_dir.resolve()
    violations: list[dict[str, Any]] = []
    checked_files = 0
    checked_html_scripts = 0
    skipped_html_scripts_no_node = False

    for repo_name, mapped_dir in sorted(repo_map.items()):
        if not mapped_dir.is_dir():
            violations.append(
                {
                    "file": str(repo_map_path.name) if repo_map_path else "repo-map",
                    "line": 0,
                    "code": "MISSING_MAPPED_REPO_DIR",
                    "detail": f"Mapped local directory does not exist for repo '{repo_name}'",
                }
            )

    for path in sorted(root_resolved.rglob("*")):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.relative_to(root_resolved).parts):
            continue
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        checked_files += 1
        rel_path = _rel_str(path, root_resolved)
        text, enc_errors = decode_strict_utf8(path)
        for err in enc_errors:
            violations.append({"file": rel_path, "line": 0, **err})
        if text is None:
            continue

        for line_no, line in enumerate(text.splitlines(), start=1):
            path_match = LOCAL_USER_PATH_RE.search(line)
            if path_match:
                violations.append(
                    {
                        "file": rel_path,
                        "line": line_no,
                        "code": "LOCAL_USER_PATH_LEAK",
                        "detail": "Local user profile path pattern detected (redacted)",
                    }
                )
            for key_name, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    violations.append(
                        {
                            "file": rel_path,
                            "line": line_no,
                            "code": "SECRET_PATTERN_LEAK",
                            "detail": f"Potential secret pattern ({key_name}) detected",
                        }
                    )

        suffix_lower = path.suffix.lower()
        if suffix_lower == ".md":
            violations.extend(_check_markdown(path, rel_path, text, root_resolved))
        if suffix_lower in {".md", ".html", ".htm"} and repo_map:
            violations.extend(
                _check_cross_repo_refs(rel_path, text, owner_filter, branch_filter, repo_map)
            )
        if suffix_lower in {".html", ".htm"}:
            js_violations, js_blocks, js_skipped = _check_inline_html_scripts(rel_path, text, node_exe)
            violations.extend(js_violations)
            checked_html_scripts += js_blocks
            if js_skipped:
                skipped_html_scripts_no_node = True
                if not allow_skip_html_js:
                    violations.append(
                        {
                            "file": rel_path,
                            "line": 0,
                            "code": "NODE_UNAVAILABLE_FOR_HTML_JS",
                            "detail": "Node.js is required to verify inline HTML <script> blocks (pass --allow-skip-html-js to opt out explicitly)",
                        }
                    )

    result: dict[str, Any] = {
        "passed": len(violations) == 0,
        "checked_files": checked_files,
        "violations": violations,
    }
    if checked_html_scripts > 0 or skipped_html_scripts_no_node:
        result["inline_html_js"] = {
            "checked_blocks": checked_html_scripts,
            "status": "skipped_no_node" if skipped_html_scripts_no_node else "verified",
        }
    return result


def _has_always_on_frontmatter(text: str) -> bool:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:]:
        if line.strip() == "---":
            return False
        if TRIGGER_LINE_RE.match(line):
            return True
    return False


def run_rules_gate(rules_dir: Path) -> dict[str, Any]:
    """Verify all *.md files under rules_dir preserve `trigger: always_on` YAML frontmatter."""
    if not rules_dir.is_dir():
        return {
            "passed": False,
            "checked_files": 0,
            "violations": [
                {
                    "file": str(rules_dir),
                    "line": 0,
                    "code": "INVALID_RULES_DIR",
                    "detail": "Rules directory does not exist",
                }
            ],
        }

    rules_resolved = rules_dir.resolve()
    md_files = sorted(rules_resolved.rglob("*.md"))
    violations: list[dict[str, Any]] = []

    if not md_files:
        violations.append(
            {
                "file": ".",
                "line": 0,
                "code": "NO_RULE_FILES_FOUND",
                "detail": "No *.md rule files found in rules directory",
            }
        )

    for path in md_files:
        rel_path = _rel_str(path, rules_resolved)
        text, enc_errors = decode_strict_utf8(path)
        for err in enc_errors:
            violations.append({"file": rel_path, "line": 0, **err})
        if text is None:
            continue

        if not _has_always_on_frontmatter(text):
            violations.append(
                {
                    "file": rel_path,
                    "line": 1,
                    "code": "MISSING_ALWAYS_ON_FRONTMATTER",
                    "detail": "Missing YAML frontmatter with `trigger: always_on`",
                }
            )

    return {
        "passed": len(violations) == 0,
        "checked_files": len(md_files),
        "violations": violations,
    }


def _parse_table_cells(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _is_separator_row(line: str) -> bool:
    cells = _parse_table_cells(line)
    if not cells:
        return False
    return all(bool(re.fullmatch(r":?-{3,}:?", c.replace(" ", ""))) for c in cells)


def run_mistake_ledger_gate(ledger_path: Path) -> dict[str, Any]:
    """Parse LastAuditedMistakeId and count new mistakes / repeated root_tags."""
    if not ledger_path.is_file():
        return {
            "passed": False,
            "red_team_triggered": True,
            "error": f"Mistake ledger file not found: {ledger_path}",
        }

    text, enc_errors = decode_strict_utf8(ledger_path)
    if text is None:
        return {
            "passed": False,
            "red_team_triggered": True,
            "encoding_errors": enc_errors,
        }

    cursor_prefix: str | None = None
    cursor_num: int | None = None
    last_audited_id: str | None = None

    for line in text.splitlines():
        if "LastAuditedMistakeId" not in line:
            continue
        match = CURSOR_ID_RE.search(line)
        if match:
            cursor_prefix = match.group(1).upper()
            cursor_num = int(match.group(2))
            last_audited_id = f"{cursor_prefix}-{match.group(2)}"
            break
        if CURSOR_NONE_RE.search(line):
            cursor_prefix = None
            cursor_num = 0
            last_audited_id = "NONE"
            break

    if cursor_num is None:
        return {
            "passed": False,
            "red_team_triggered": True,
            "error": "Could not find `LastAuditedMistakeId` cursor in mistake ledger",
        }

    lines = text.splitlines()
    new_mistake_ids: list[str] = []
    root_tag_counts: Counter[str] = Counter()

    i = 0
    while i < len(lines) - 1:
        line = lines[i].strip()
        if "|" in line and "root_tag" in line.lower() and _is_separator_row(lines[i + 1]):
            headers = [h.lower() for h in _parse_table_cells(line)]
            tag_col = next((idx for idx, h in enumerate(headers) if "root_tag" in h), -1)
            id_col = next(
                (idx for idx, h in enumerate(headers) if "id" in h or "错题" in h),
                0,
            )
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = _parse_table_cells(lines[i])
                if tag_col >= 0 and len(cells) > max(id_col, tag_col):
                    raw_id = cells[id_col].strip("` ").strip()
                    id_match = MISTAKE_ID_RE.match(raw_id)
                    if id_match:
                        prefix = id_match.group(1).upper()
                        num = int(id_match.group(2))
                        if (cursor_prefix is None or prefix == cursor_prefix) and num > cursor_num:
                            tag = cells[tag_col].strip("` ").strip()
                            new_mistake_ids.append(f"{prefix}-{id_match.group(2)}")
                            if tag:
                                root_tag_counts[tag] += 1
                i += 1
            continue
        i += 1

    repeated_root_tags = {tag: count for tag, count in sorted(root_tag_counts.items()) if count >= 2}
    trigger_reasons: list[str] = []
    if len(new_mistake_ids) >= 3:
        trigger_reasons.append(f"NEW_MISTAKES_THRESHOLD_REACHED ({len(new_mistake_ids)} >= 3)")
    for tag, count in repeated_root_tags.items():
        trigger_reasons.append(f"ROOT_TAG_REPEAT_THRESHOLD_REACHED ({tag}: {count} >= 2)")

    triggered = len(trigger_reasons) > 0
    return {
        "passed": not triggered,
        "last_audited_id": last_audited_id,
        "new_mistakes_count": len(new_mistake_ids),
        "new_mistake_ids": new_mistake_ids,
        "root_tag_counts": dict(sorted(root_tag_counts.items())),
        "repeated_root_tags": repeated_root_tags,
        "red_team_triggered": triggered,
        "trigger_reasons": trigger_reasons,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Portable cross-platform agent governance hygiene gate."
    )
    parser.add_argument("--root", type=Path, help="Workspace root directory to scan.")
    parser.add_argument(
        "--repo-map",
        type=Path,
        default=None,
        help="Optional JSON mapping repo names to local dirs for cross-repo GitHub raw/blob/tree 404 checks.",
    )
    parser.add_argument(
        "--owner",
        default="",
        help="Optional GitHub owner filter used with --repo-map.",
    )
    parser.add_argument(
        "--allow-skip-html-js",
        action="store_true",
        help="Explicitly allow skipping inline HTML <script> checks when Node.js is unavailable.",
    )
    parser.add_argument(
        "--rules-dir",
        type=Path,
        help="Global rules directory to verify `trigger: always_on` YAML frontmatter.",
    )
    parser.add_argument(
        "--mistake-ledger",
        type=Path,
        help="Mistake ledger Markdown file to evaluate quantitative red-team triggers.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.root is None and args.rules_dir is None and args.mistake_ledger is None:
        parser.print_help(sys.stderr)
        return 2

    gates: dict[str, Any] = {}
    overall_passed = True

    if args.root is not None:
        res = run_root_gate(
            args.root,
            repo_map_path=args.repo_map,
            owner_override=args.owner,
            allow_skip_html_js=args.allow_skip_html_js,
        )
        gates["root"] = res
        overall_passed = overall_passed and bool(res["passed"])

    if args.rules_dir is not None:
        res = run_rules_gate(args.rules_dir)
        gates["rules_dir"] = res
        overall_passed = overall_passed and bool(res["passed"])

    if args.mistake_ledger is not None:
        res = run_mistake_ledger_gate(args.mistake_ledger)
        gates["mistake_ledger"] = res
        overall_passed = overall_passed and bool(res["passed"])

    report = {
        "passed": overall_passed,
        "gates": gates,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if overall_passed else 1


if __name__ == "__main__":
    sys.exit(main())
