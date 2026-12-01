#!/usr/bin/env python3
"""Generic runtime/build/service log sentinel with noise filtering and context extraction.

Zero external dependencies (Python 3.11+ standard library only).
Modes:
  --mode scan   Scan a log file from --offset (default 0), classify P0/P1 vs P2 vs noise,
                extract surrounding context lines (-20/+5) for every P0/P1 alert, and exit
                1 if any P0/P1 alert is detected (0 when clean).
  --mode tail   Continuously watch an active log file until --idle-timeout seconds pass
                without new bytes or a configured stop pattern matches.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

DEFAULT_NOISE_PATTERNS: tuple[str, ...] = (
    r"graceful shutdown|shutting down cleanly|SIGTERM received",
    r"deprecated warning|deprecationwarning",
)

DEFAULT_P0_P1_SPECS: tuple[tuple[str, str, str], ...] = (
    (
        "P0",
        "CRASH_OR_FATAL",
        r"(?i)\b(?:fatal error|segmentation fault|sigsegv|access violation|panic:|unhandled exception|out of memory|oom-killer|assertion failed)\b",
    ),
    (
        "P1",
        "RUNTIME_EXCEPTION",
        r"(?i)\b(?:traceback \(most recent call last\)|nullpointerexception|nullreferenceexception|typeerror:|referenceerror:|syntaxerror:)\b",
    ),
    (
        "P1",
        "DEPENDENCY_OR_IO_ERROR",
        r"(?i)\b(?:connection refused|connection lost|socket timeout|econnrefused|enoent|permission denied|module not found|modulenotfounderror)\b",
    ),
)

DEFAULT_P2_SPECS: tuple[tuple[str, str, str], ...] = (
    ("P2", "ERROR_LOG", r"(?i)(?:^|\s)(?:\[error\]|level=error|error:)\s"),
    ("P2", "TIMEOUT_WARN", r"(?i)\b(?:timed out|retry attempt|rate limit)\b"),
)


def _compile_rule(spec: Any, default_sev: str) -> dict[str, Any]:
    if isinstance(spec, str):
        return {"sev": default_sev, "tag": "CUSTOM", "re": re.compile(spec)}
    if isinstance(spec, dict):
        pattern = str(spec.get("pattern") or "")
        flags = re.IGNORECASE if "i" in str(spec.get("flags", "")).lower() else 0
        return {
            "sev": str(spec.get("sev") or default_sev),
            "tag": str(spec.get("tag") or "CUSTOM"),
            "re": re.compile(pattern, flags),
        }
    raise ValueError(f"Unsupported rule entry: {spec!r}")


def load_rules(rules_path: Path | None) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "noise": [re.compile(p, re.IGNORECASE) for p in DEFAULT_NOISE_PATTERNS],
        "p0p1": [
            {"sev": sev, "tag": tag, "re": re.compile(pat)}
            for sev, tag, pat in DEFAULT_P0_P1_SPECS
        ],
        "p2": [
            {"sev": sev, "tag": tag, "re": re.compile(pat)}
            for sev, tag, pat in DEFAULT_P2_SPECS
        ],
        "stop_patterns": [],
    }
    if rules_path is None:
        return cfg
    if not rules_path.is_file():
        raise FileNotFoundError(f"Sentinel rules file not found: {rules_path}")
    raw = json.loads(rules_path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("Sentinel rules JSON must be an object")

    for entry in raw.get("noise", []):
        if isinstance(entry, str):
            cfg["noise"].append(re.compile(entry))
        elif isinstance(entry, dict) and entry.get("pattern"):
            flags = re.IGNORECASE if "i" in str(entry.get("flags", "")).lower() else 0
            cfg["noise"].append(re.compile(str(entry["pattern"]), flags))
    for entry in raw.get("p0p1", []):
        cfg["p0p1"].append(_compile_rule(entry, "P1"))
    for entry in raw.get("p2", []):
        cfg["p2"].append(_compile_rule(entry, "P2"))
    for entry in raw.get("stop_patterns", []):
        cfg["stop_patterns"].append(re.compile(str(entry)))
    return cfg


def normalize_dedup_key(line: str) -> str:
    cleaned = re.sub(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\b", "<TS>", line)
    cleaned = re.sub(r"\b0x[0-9a-fA-F]+\b", "<HEX>", cleaned)
    cleaned = re.sub(r"\b\d{4,}\b", "<NUM>", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:160]


def classify_line(line: str, cfg: dict[str, Any]) -> dict[str, str] | None:
    stripped = line.strip()
    if not stripped:
        return None
    for noise_re in cfg["noise"]:
        if noise_re.search(stripped):
            return {"level": "NOISE", "sev": "NOISE", "tag": "NOISE"}
    for rule in cfg["p0p1"]:
        if rule["re"].search(stripped):
            return {"level": "IMMEDIATE", "sev": rule["sev"], "tag": rule["tag"]}
    for rule in cfg["p2"]:
        if rule["re"].search(stripped):
            return {"level": "SILENT", "sev": rule["sev"], "tag": rule["tag"]}
    return None


def scan_log_lines(
    lines: list[str],
    cfg: dict[str, Any],
    context_before: int = 20,
    context_after: int = 5,
    start_line_no: int = 1,
) -> dict[str, Any]:
    p0p1_by_key: dict[str, dict[str, Any]] = {}
    p2_by_key: dict[str, dict[str, Any]] = {}
    noise_filtered = 0

    for idx, line in enumerate(lines):
        result = classify_line(line, cfg)
        if result is None:
            continue
        if result["level"] == "NOISE":
            noise_filtered += 1
            continue

        line_no = start_line_no + idx
        key = normalize_dedup_key(line)
        if result["level"] == "IMMEDIATE":
            if key not in p0p1_by_key:
                ctx_start = max(0, idx - context_before)
                ctx_end = min(len(lines), idx + context_after + 1)
                p0p1_by_key[key] = {
                    "severity": result["sev"],
                    "tag": result["tag"],
                    "first_line": line_no,
                    "count": 1,
                    "sample": line.strip()[:300],
                    "context_before": [ln.rstrip() for ln in lines[ctx_start:idx]],
                    "context_after": [ln.rstrip() for ln in lines[idx + 1 : ctx_end]],
                }
            else:
                p0p1_by_key[key]["count"] += 1
        else:
            if key not in p2_by_key:
                p2_by_key[key] = {
                    "severity": result["sev"],
                    "tag": result["tag"],
                    "first_line": line_no,
                    "count": 1,
                    "sample": line.strip()[:240],
                }
            else:
                p2_by_key[key]["count"] += 1

    p0p1_alerts = sorted(p0p1_by_key.values(), key=lambda x: (x["severity"], x["first_line"]))
    p2_summary = sorted(p2_by_key.values(), key=lambda x: (-x["count"], x["first_line"]))
    return {
        "passed": len(p0p1_alerts) == 0,
        "lines_scanned": len(lines),
        "noise_filtered": noise_filtered,
        "p0p1_count": sum(a["count"] for a in p0p1_alerts),
        "p0p1_unique": len(p0p1_alerts),
        "p0p1_alerts": p0p1_alerts,
        "p2_unique": len(p2_summary),
        "p2_summary": p2_summary,
    }


def run_scan(
    log_path: Path,
    cfg: dict[str, Any],
    offset: int = 0,
    context_before: int = 20,
    context_after: int = 5,
) -> tuple[dict[str, Any], int]:
    if not log_path.is_file():
        return {"passed": False, "error": f"Log file not found: {log_path.name}"}, 2
    raw = log_path.read_bytes()
    safe_offset = max(0, min(offset, len(raw)))
    chunk = raw[safe_offset:].decode("utf-8", errors="replace")
    lines = chunk.splitlines()
    start_line_no = raw[:safe_offset].count(b"\n") + 1
    report = scan_log_lines(
        lines,
        cfg,
        context_before=context_before,
        context_after=context_after,
        start_line_no=start_line_no,
    )
    report["log_file"] = log_path.name
    report["next_offset"] = len(raw)
    return report, (0 if report["passed"] else 1)


def run_tail(
    log_path: Path,
    cfg: dict[str, Any],
    offset: int,
    idle_timeout: float,
    poll_interval: float,
    context_before: int,
    context_after: int,
) -> tuple[dict[str, Any], int]:
    if not log_path.is_file():
        return {"passed": False, "error": f"Log file not found: {log_path.name}"}, 2
    cur_offset = max(0, offset)
    collected_lines: list[str] = []
    start_line_no = log_path.read_bytes()[:cur_offset].count(b"\n") + 1
    last_activity = time.monotonic()
    stop_reason = "IDLE_TIMEOUT"

    while True:
        raw = log_path.read_bytes()
        if len(raw) < cur_offset:
            # Log rotated/truncated; restart from beginning.
            cur_offset = 0
        if len(raw) > cur_offset:
            new_text = raw[cur_offset:].decode("utf-8", errors="replace")
            cur_offset = len(raw)
            last_activity = time.monotonic()
            new_lines = new_text.splitlines()
            collected_lines.extend(new_lines)
            if any(
                sp.search(ln)
                for ln in new_lines
                for sp in cfg.get("stop_patterns", [])
            ):
                stop_reason = "STOP_PATTERN_MATCHED"
                break
        if time.monotonic() - last_activity >= idle_timeout:
            break
        time.sleep(max(0.05, poll_interval))

    report = scan_log_lines(
        collected_lines,
        cfg,
        context_before=context_before,
        context_after=context_after,
        start_line_no=start_line_no,
    )
    report["log_file"] = log_path.name
    report["next_offset"] = cur_offset
    report["stop_reason"] = stop_reason
    return report, (0 if report["passed"] else 1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Portable runtime/build log sentinel with noise filtering and context extraction."
    )
    parser.add_argument("--file", required=True, type=Path, help="Log file to inspect.")
    parser.add_argument("--mode", default="scan", choices=("scan", "tail"), help="Execution mode (default: scan).")
    parser.add_argument("--rules", type=Path, default=None, help="Optional JSON rules file (noise, p0p1, p2, stop_patterns).")
    parser.add_argument("--offset", type=int, default=0, help="Starting byte offset (default: 0).")
    parser.add_argument("--context-before", type=int, default=20, help="Lines before a P0/P1 hit to capture (default: 20).")
    parser.add_argument("--context-after", type=int, default=5, help="Lines after a P0/P1 hit to capture (default: 5).")
    parser.add_argument("--idle-timeout", type=float, default=5.0, help="Idle seconds before tail mode stops (default: 5.0).")
    parser.add_argument("--poll-interval", type=float, default=0.2, help="Polling interval in seconds for tail mode.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        cfg = load_rules(args.rules)
    except (OSError, ValueError, json.JSONDecodeError, re.error) as exc:
        print(json.dumps({"passed": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    if args.mode == "scan":
        report, code = run_scan(
            args.file,
            cfg,
            offset=args.offset,
            context_before=args.context_before,
            context_after=args.context_after,
        )
    else:
        report, code = run_tail(
            args.file,
            cfg,
            offset=args.offset,
            idle_timeout=args.idle_timeout,
            poll_interval=args.poll_interval,
            context_before=args.context_before,
            context_after=args.context_after,
        )

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
