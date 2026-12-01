#!/usr/bin/env python3
"""Controlled RED -> GREEN unit tests for cli/testcase_gate.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TESTCASE_CLI = REPO_ROOT / "cli" / "testcase_gate.py"


def run_gate(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(TESTCASE_CLI), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class TestcaseGateControlledRedGreenTests(unittest.TestCase):
    def test_drift_jargon_and_pipe_corruption_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_file = root / "cases.csv"
            md_file = root / "cases.md"

            # Controlled RED 1: execution column leaks code jargon + Markdown drifts + unescaped pipe
            csv_file.write_bytes(
                b"\xef\xbb\xbf"
                + (
                    "TC_ID,Priority,Title,Precondition,Steps,Expected,Troubleshooting\n"
                    "AUTH-01,P0,Check auth_token_ttl,Open login.py,Call loginUser(),User logs in,POST /api/login auth.service.ts\n"
                    "AUTH-02,P1,Logout cleanly,Logged in,Click Sign Out,Returns to home,session.clear()\n"
                ).encode("utf-8")
            )
            md_file.write_text(
                "# Auth Cases\n\n"
                "| TC_ID | Priority | Title | Precondition | Steps | Expected | Troubleshooting |\n"
                "| :--- | :---: | :--- | :--- | :--- | :--- | :--- |\n"
                "| AUTH-01 | P0 | Different title | Open login.py | Call loginUser() | User logs in | POST /api/login auth.service.ts |\n"
                "| AUTH-02 | P1 | Logout | extra | pipe | Click Sign Out | Returns to home | session.clear() |\n",
                encoding="utf-8",
            )
            res_red = run_gate("--csv", str(csv_file), "--md", str(md_file))
            self.assertEqual(res_red.returncode, 1)
            codes = {v["code"] for v in json.loads(res_red.stdout)["violations"]}
            self.assertIn("EXEC_COLUMN_CODE_JARGON", codes)
            self.assertIn("CSV_MD_CELL_DRIFT", codes)
            self.assertIn("MD_COLUMN_COUNT_MISMATCH", codes)

            # GREEN: plain-language execution columns, technical refs ONLY in Troubleshooting, 100% synced
            csv_file.write_bytes(
                b"\xef\xbb\xbf"
                + (
                    "TC_ID,Priority,Title,Precondition,Steps,Expected,Troubleshooting\n"
                    "AUTH-01,P0,Sign in with valid credentials,User is on Sign In page,Enter valid email and password then click Sign In,Dashboard loads within 2 seconds,POST /api/login auth.service.ts auth_token_ttl\n"
                    "AUTH-02,P1,Sign out cleanly,User is signed in,Click Sign Out in top menu,User returns to Sign In page,session.clear() revokeToken()\n"
                ).encode("utf-8")
            )
            md_file.write_text(
                "# Auth Cases\n\n"
                "| TC_ID | Priority | Title | Precondition | Steps | Expected | Troubleshooting |\n"
                "| :--- | :---: | :--- | :--- | :--- | :--- | :--- |\n"
                "| AUTH-01 | P0 | Sign in with valid credentials | User is on Sign In page | Enter valid email and password then click Sign In | Dashboard loads within 2 seconds | `POST /api/login auth.service.ts auth_token_ttl` |\n"
                "| AUTH-02 | P1 | Sign out cleanly | User is signed in | Click Sign Out in top menu | User returns to Sign In page | `session.clear() revokeToken()` |\n",
                encoding="utf-8",
            )
            res_green = run_gate("--csv", str(csv_file), "--md", str(md_file))
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)
            payload = json.loads(res_green.stdout)
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["csv_cases"], 2)
            self.assertEqual(payload["md_cases"], 2)


if __name__ == "__main__":
    unittest.main()
