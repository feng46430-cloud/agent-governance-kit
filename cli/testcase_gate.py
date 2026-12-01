#!/usr/bin/env python3
"""Deterministic single-source QA testcase validator (CSV <-> Markdown + jargon isolation).

Zero external dependencies (Python 3.11+ standard library only).
Validates:
  1. RFC-4180 CSV structure, unique non-empty Case IDs, and strict UTF-8 decoding.
  2. 100% ID parity and normalized cell parity between single-source CSV and Markdown tables.
  3. Zero unescaped pipe characters breaking Markdown table column counts.
  4. Plain-Language Front / Technical Back separation: flags raw code identifiers, function
     signatures, dotted code refs, snake_case config keys, or source filenames inside execution
     columns (Title / Precondition / Steps / Expected) while permitting them in Troubleshooting.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

COL_PATTERNS: dict[str, re.Pattern[str]] = {
    "id": re.compile(r"^(?:tc[_-]?id|case[_-]?id|id|用例\s*id)$", re.IGNORECASE),
    "dimension": re.compile(r"(?:dimension|category|type|维度|测试维度|测试类型)", re.IGNORECASE),
    "priority": re.compile(r"(?:priority|sev|优先级)", re.IGNORECASE),
    "title": re.compile(r"(?:^title$|case\s*title|用例标题|^标题$)", re.IGNORECASE),
    "precondition": re.compile(r"(?:precondition|setup|前置)", re.IGNORECASE),
    "steps": re.compile(r"(?:steps|action|操作步骤|^步骤$)", re.IGNORECASE),
    "expected": re.compile(r"(?:expected|result|预期结果|^预期$)", re.IGNORECASE),
    "troubleshoot": re.compile(r"(?:troubleshoot|debug|locator|排查参考|技术定位)", re.IGNORECASE),
}

COMPARE_KEYS: tuple[str, ...] = (
    "dimension",
    "priority",
    "title",
    "precondition",
    "steps",
    "expected",
    "troubleshoot",
)
EXECUTION_KEYS: tuple[str, ...] = ("title", "precondition", "steps", "expected")

DEFAULT_BANNED_EXEC_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SNAKE_CONFIG_KEY", re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+){1,}\b")),
    (
        "SOURCE_FILENAME",
        re.compile(r"\b[A-Za-z0-9_-]+\.(?:py|js|mjs|ts|tsx|cpp|cs|go|rs|java|json|yaml|yml|ini|toml)\b", re.IGNORECASE),
    ),
    ("BOOL_PROP_ASSIGN", re.compile(r"\b[A-Za-z][A-Za-z0-9_]{2,}\s*=\s*(?:true|false)\b", re.IGNORECASE)),
    ("DOTTED_CODE_REF", re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*){1,}\b")),
    ("FN_SIGNATURE", re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\([^)\n]*\)")),
)

MD_DELIM_RE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")
MD_PIPE_SPLIT_RE = re.compile(r"(?<!\\)\|")


def _load_extra_rules(rules_path: Path | None) -> tuple[list[tuple[str, re.Pattern[str]]], set[str]]:
    extra_banned: list[tuple[str, re.Pattern[str]]] = []
    allowlist: set[str] = set()
    if rules_path is None:
        return extra_banned, allowlist
    if not rules_path.is_file():
        raise FileNotFoundError(f"Rules file not found: {rules_path}")
    raw = json.loads(rules_path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("Rules JSON must be an object")
    for item in raw.get("extra_banned_patterns", []):
        if isinstance(item, dict) and item.get("pattern"):
            label = str(item.get("label") or "CUSTOM_BANNED")
            flags = re.IGNORECASE if "i" in str(item.get("flags", "")).lower() else 0
            extra_banned.append((label, re.compile(str(item["pattern"]), flags)))
    for tok in raw.get("allowlist_tokens", []):
        if str(tok).strip():
            allowlist.add(str(tok).strip())
    return extra_banned, allowlist


def _map_columns(headers: list[str]) -> dict[str, int]:
    mapped: dict[str, int] = {}
    for idx, raw in enumerate(headers):
        cell = raw.strip()
        for key, pat in COL_PATTERNS.items():
            if key not in mapped and pat.search(cell):
                mapped[key] = idx
    return mapped


def _normalize_cell(raw: str) -> str:
    text = raw.replace("\\|", "|")
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = text.replace("\r\n", "\n")
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text, flags=re.S)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    lines = [re.sub(r"[ \t]+", " ", ln.strip()) for ln in text.split("\n")]
    return "\n".join(lines).strip()


def _split_md_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip() for c in MD_PIPE_SPLIT_RE.split(s)]


def parse_csv_cases(csv_path: Path) -> tuple[dict[str, dict[str, str]], list[dict[str, Any]]]:
    violations: list[dict[str, Any]] = []
    raw = csv_path.read_bytes()
    if b"\x00" in raw or raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return {}, [{"file": csv_path.name, "line": 0, "code": "INVALID_ENCODING", "detail": "UTF-16 BOM or NUL byte found"}]
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        return {}, [{"file": csv_path.name, "line": 0, "code": "INVALID_UTF8", "detail": str(exc)}]

    reader = csv.reader(io.StringIO(text, newline=""))
    rows = list(reader)
    if not rows:
        return {}, [{"file": csv_path.name, "line": 1, "code": "EMPTY_CSV", "detail": "CSV file has no header row"}]

    col_map = _map_columns(rows[0])
    if "id" not in col_map:
        return {}, [{"file": csv_path.name, "line": 1, "code": "MISSING_ID_COLUMN", "detail": "CSV header lacks an ID/TC_ID column"}]

    cases: dict[str, dict[str, str]] = {}
    expected_width = len(rows[0])
    for row_idx, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != expected_width:
            violations.append(
                {
                    "file": csv_path.name,
                    "line": row_idx,
                    "code": "CSV_COLUMN_COUNT_MISMATCH",
                    "detail": f"Expected {expected_width} columns, got {len(row)}",
                }
            )
            continue
        case_id = _normalize_cell(row[col_map["id"]])
        if not case_id:
            violations.append({"file": csv_path.name, "line": row_idx, "code": "EMPTY_CASE_ID", "detail": "Blank case ID"})
            continue
        if case_id in cases:
            violations.append({"file": csv_path.name, "line": row_idx, "code": "DUPLICATE_CASE_ID", "detail": f"Duplicate ID: {case_id}"})
            continue
        record: dict[str, str] = {"_line": str(row_idx)}
        for key in COMPARE_KEYS:
            if key in col_map:
                record[key] = _normalize_cell(row[col_map[key]])
        cases[case_id] = record
    return cases, violations


def parse_md_cases(md_path: Path) -> tuple[dict[str, dict[str, str]], list[dict[str, Any]]]:
    violations: list[dict[str, Any]] = []
    raw = md_path.read_bytes()
    if b"\x00" in raw or raw.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")):
        return {}, [{"file": md_path.name, "line": 0, "code": "INVALID_ENCODING", "detail": "BOM or NUL byte found in Markdown"}]
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return {}, [{"file": md_path.name, "line": 0, "code": "INVALID_UTF8", "detail": str(exc)}]

    lines = text.splitlines()
    cases: dict[str, dict[str, str]] = {}
    i = 0
    while i < len(lines) - 1:
        if "|" in lines[i] and MD_DELIM_RE.match(lines[i + 1]):
            headers = _split_md_row(lines[i])
            col_map = _map_columns(headers)
            expected_width = len(headers)
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                cells = _split_md_row(lines[j])
                line_no = j + 1
                if len(cells) != expected_width:
                    violations.append(
                        {
                            "file": md_path.name,
                            "line": line_no,
                            "code": "MD_COLUMN_COUNT_MISMATCH",
                            "detail": f"Expected {expected_width} columns, got {len(cells)} (check for unescaped '|')",
                        }
                    )
                elif "id" in col_map:
                    case_id = _normalize_cell(cells[col_map["id"]])
                    if case_id:
                        if case_id in cases:
                            violations.append(
                                {
                                    "file": md_path.name,
                                    "line": line_no,
                                    "code": "DUPLICATE_MD_CASE_ID",
                                    "detail": f"Duplicate Markdown ID: {case_id}",
                                }
                            )
                        else:
                            rec: dict[str, str] = {"_line": str(line_no)}
                            for key in COMPARE_KEYS:
                                if key in col_map:
                                    rec[key] = _normalize_cell(cells[col_map[key]])
                            cases[case_id] = rec
                j += 1
            i = j
            continue
        i += 1

    if not cases and not violations:
        violations.append({"file": md_path.name, "line": 1, "code": "NO_MD_TESTCASE_TABLE", "detail": "No Markdown table with ID column found"})
    return cases, violations


def validate_suite(
    csv_path: Path,
    md_path: Path,
    rules_path: Path | None = None,
) -> dict[str, Any]:
    extra_banned, allowlist = _load_extra_rules(rules_path)
    banned_rules = [*DEFAULT_BANNED_EXEC_PATTERNS, *extra_banned]

    csv_cases, csv_viols = parse_csv_cases(csv_path)
    md_cases, md_viols = parse_md_cases(md_path)
    violations: list[dict[str, Any]] = [*csv_viols, *md_viols]

    # 1. ID parity between CSV and Markdown
    for cid in sorted(set(csv_cases) - set(md_cases)):
        violations.append(
            {
                "file": md_path.name,
                "line": 0,
                "code": "MISSING_IN_MARKDOWN",
                "detail": f"Case ID '{cid}' exists in CSV but is missing from Markdown",
            }
        )
    for cid in sorted(set(md_cases) - set(csv_cases)):
        violations.append(
            {
                "file": csv_path.name,
                "line": 0,
                "code": "EXTRA_IN_MARKDOWN",
                "detail": f"Case ID '{cid}' exists in Markdown but is missing from CSV",
            }
        )

    # 2. Cell parity & execution-column jargon isolation
    for cid in sorted(set(csv_cases) & set(md_cases)):
        c_row = csv_cases[cid]
        m_row = md_cases[cid]
        for key in COMPARE_KEYS:
            if key in c_row and key in m_row and c_row[key] != m_row[key]:
                violations.append(
                    {
                        "file": md_path.name,
                        "line": int(m_row.get("_line", "0")),
                        "code": "CSV_MD_CELL_DRIFT",
                        "detail": f"Case '{cid}' column '{key}' drifted between CSV and Markdown",
                    }
                )
        for key in EXECUTION_KEYS:
            val = c_row.get(key, "")
            if not val:
                continue
            for label, pat in banned_rules:
                for match in pat.finditer(val):
                    tok = match.group(0)
                    if tok in allowlist:
                        continue
                    violations.append(
                        {
                            "file": csv_path.name,
                            "line": int(c_row.get("_line", "0")),
                            "code": "EXEC_COLUMN_CODE_JARGON",
                            "detail": f"Case '{cid}' column '{key}' leaked {label} token '{tok}' (move to Troubleshooting column)",
                        }
                    )

    return {
        "passed": len(violations) == 0,
        "csv_cases": len(csv_cases),
        "md_cases": len(md_cases),
        "violations": violations,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Mechanical single-source QA testcase validator (CSV <-> Markdown + jargon isolation)."
    )
    parser.add_argument("--csv", required=True, type=Path, help="Single-source RFC-4180 CSV testcase file.")
    parser.add_argument("--md", required=True, type=Path, help="Markdown review table file.")
    parser.add_argument("--rules", type=Path, default=None, help="Optional JSON rules (extra_banned_patterns, allowlist_tokens).")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.csv.is_file():
        print(json.dumps({"passed": False, "error": f"CSV not found: {args.csv.name}"}), file=sys.stderr)
        return 2
    if not args.md.is_file():
        print(json.dumps({"passed": False, "error": f"Markdown not found: {args.md.name}"}), file=sys.stderr)
        return 2

    try:
        report = validate_suite(args.csv, args.md, rules_path=args.rules)
    except (OSError, ValueError, json.JSONDecodeError, re.error) as exc:
        print(json.dumps({"passed": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
