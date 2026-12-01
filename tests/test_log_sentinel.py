#!/usr/bin/env python3
"""Controlled RED -> GREEN unit tests for cli/log_sentinel.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SENTINEL_CLI = REPO_ROOT / "cli" / "log_sentinel.py"


def run_sentinel(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(SENTINEL_CLI), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class LogSentinelControlledRedGreenTests(unittest.TestCase):
    def test_p0p1_context_noise_suppression_and_clean_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log_file = root / "app.log"
            rules_file = root / "sentinel-rules.json"

            # Controlled RED: crash line with preceding user action context + benign shutdown noise
            log_file.write_text(
                "2026-12-01T10:00:01Z INFO User clicked Checkout button\n"
                "2026-12-01T10:00:02Z INFO Submitting order payload\n"
                "2026-12-01T10:00:03Z ERROR Fatal error: payment gateway crashed\n"
                "2026-12-01T10:00:04Z INFO Rollback triggered\n"
                "2026-12-01T10:00:05Z WARN Graceful shutdown initiated\n"
                "2026-12-01T10:00:06Z [ERROR] minor retry warning\n",
                encoding="utf-8",
            )

            res_red = run_sentinel("--file", str(log_file), "--mode", "scan")
            self.assertEqual(res_red.returncode, 1)
            data = json.loads(res_red.stdout)
            self.assertFalse(data["passed"])
            self.assertEqual(data["p0p1_unique"], 1)
            self.assertEqual(data["noise_filtered"], 1)
            self.assertEqual(data["p2_unique"], 1)
            alert = data["p0p1_alerts"][0]
            self.assertEqual(alert["severity"], "P0")
            self.assertIn("User clicked Checkout button", "\n".join(alert["context_before"]))

            # Custom noise rule suppresses known benign pattern -> GREEN
            rules_file.write_text(
                json.dumps({"noise": ["payment gateway crashed"]}),
                encoding="utf-8",
            )
            res_green = run_sentinel(
                "--file", str(log_file), "--mode", "scan", "--rules", str(rules_file)
            )
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)
            green_data = json.loads(res_green.stdout)
            self.assertTrue(green_data["passed"])
            self.assertEqual(green_data["noise_filtered"], 2)

            # Incremental --offset starting at EOF scans 0 new lines -> GREEN
            res_offset = run_sentinel(
                "--file", str(log_file), "--mode", "scan", "--offset", str(data["next_offset"])
            )
            self.assertEqual(res_offset.returncode, 0)
            self.assertEqual(json.loads(res_offset.stdout)["lines_scanned"], 0)

    def test_tail_mode_stops_on_stop_pattern(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log_file = root / "service.log"
            rules_file = root / "rules.json"
            log_file.write_text(
                "INFO Booting service\n"
                "INFO SESSION_FINISHED_OK\n",
                encoding="utf-8",
            )
            rules_file.write_text(
                json.dumps({"stop_patterns": ["SESSION_FINISHED_OK"]}),
                encoding="utf-8",
            )
            res = run_sentinel(
                "--file", str(log_file),
                "--mode", "tail",
                "--rules", str(rules_file),
                "--idle-timeout", "2.0",
                "--poll-interval", "0.05",
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["stop_reason"], "STOP_PATTERN_MATCHED")


if __name__ == "__main__":
    unittest.main()
