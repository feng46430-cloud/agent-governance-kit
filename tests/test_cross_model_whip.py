#!/usr/bin/env python3
"""Controlled RED -> GREEN unit tests for cli/cross_model_whip.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WHIP_CLI = REPO_ROOT / "cli" / "cross_model_whip.py"


def run_whip(*args: str, env_override: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if env_override:
        env.update(env_override)
    return subprocess.run(
        [sys.executable, "-B", str(WHIP_CLI), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )


def _extract_ticket(text: str) -> dict:
    for line in text.splitlines():
        if line.startswith("[WHIP_TICKET] "):
            return json.loads(line[len("[WHIP_TICKET] ") :])
    raise AssertionError(f"Missing [WHIP_TICKET] line in output:\n{text}")


class CrossModelWhipControlledRedGreenTests(unittest.TestCase):
    def _write_mock_provider(self, directory: Path, stdout_text: str, stderr_text: str = "", rc: int = 0) -> str:
        script = directory / "mock_auditor.py"
        script.write_text(
            "import sys\n"
            "_ = sys.stdin.read()\n"
            f"sys.stdout.write({stdout_text!r})\n"
            f"sys.stderr.write({stderr_text!r})\n"
            f"sys.exit({rc})\n",
            encoding="utf-8",
        )
        return f'"{sys.executable}" "{script}"'

    def test_verdict_fail_ambiguous_rate_limit_and_pass_ticket(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = root / "whip-ledger.jsonl"

            # Controlled RED 1: explicit FAIL -> exit 3
            fail_cmd = self._write_mock_provider(root, "VERDICT: FAIL\n1. Missing test coverage.\n")
            res_fail = run_whip(
                "--provider", "custom",
                "--custom-cmd", fail_cmd,
                "--cwd", str(root),
                "--prompt", "Audit target",
                "--ledger", str(ledger),
            )
            self.assertEqual(res_fail.returncode, 3)
            self.assertEqual(_extract_ticket(res_fail.stdout)["verdict"], "FAIL")

            # Controlled RED 2: lowercase / non-exact verdict format -> fail-closed exit 3
            ambig_cmd = self._write_mock_provider(root, "verdict: pass\n1. Looks fine.\n")
            res_ambig = run_whip(
                "--provider", "custom",
                "--custom-cmd", ambig_cmd,
                "--cwd", str(root),
                "--prompt", "Audit target",
                "--ledger", str(ledger),
            )
            self.assertEqual(res_ambig.returncode, 3)
            t_ambig = _extract_ticket(res_ambig.stdout)
            self.assertEqual(t_ambig["verdict"], "FAIL")
            self.assertEqual(t_ambig["parsed_verdict"], "AMBIGUOUS")

            # Controlled RED 2b: bare VERDICT: PASS without evidence lines -> fail-closed exit 3
            bare_cmd = self._write_mock_provider(root, "VERDICT: PASS\n")
            res_bare = run_whip(
                "--provider", "custom",
                "--custom-cmd", bare_cmd,
                "--cwd", str(root),
                "--prompt", "Audit target",
                "--ledger", str(ledger),
            )
            self.assertEqual(res_bare.returncode, 3)
            self.assertEqual(_extract_ticket(res_bare.stdout)["parsed_verdict"], "INSUFFICIENT_EVIDENCE")

            # Controlled RED 3: upstream 429 rate-limit -> exit 42
            rl_cmd = self._write_mock_provider(root, "", "HTTP 429 rate limit exceeded", rc=1)
            res_rl = run_whip(
                "--provider", "custom",
                "--custom-cmd", rl_cmd,
                "--cwd", str(root),
                "--prompt", "Audit target",
                "--ledger", str(ledger),
            )
            self.assertEqual(res_rl.returncode, 42)
            self.assertEqual(_extract_ticket(res_rl.stderr)["verdict"], "RATE_LIMITED")

            # GREEN: explicit first-line VERDICT: PASS + evidence -> exit 0 + bound PASS ticket
            pass_cmd = self._write_mock_provider(root, "VERDICT: PASS\n1. Verified tests and zero leaks.\n")
            res_pass = run_whip(
                "--provider", "custom",
                "--custom-cmd", pass_cmd,
                "--cwd", str(root),
                "--prompt", "Audit target",
                "--ledger", str(ledger),
            )
            self.assertEqual(res_pass.returncode, 0, msg=res_pass.stderr)
            t_pass = _extract_ticket(res_pass.stdout)
            self.assertEqual(t_pass["verdict"], "PASS")
            self.assertTrue(t_pass["ticket_id"].startswith("WHIP-"))
            self.assertTrue(t_pass["workspace_fingerprint"].startswith(("git:", "tree:")))
            self.assertEqual(len(t_pass["output_sha256"]), 16)

            # Usage ledger report matches all 5 runs
            res_usage = run_whip("--usage", "--ledger", str(ledger))
            self.assertEqual(res_usage.returncode, 0)
            usage = json.loads(res_usage.stdout)
            self.assertEqual(usage["total_runs"], 5)
            self.assertEqual(usage["by_verdict"]["PASS"], 1)
            self.assertEqual(usage["by_verdict"]["FAIL"], 3)
            self.assertEqual(usage["by_verdict"]["RATE_LIMITED"], 1)

    def test_blocked_path_boundary_and_provider_dry_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            secret_dir = Path(tmp) / "confidential"
            secret_dir.mkdir()

            # Controlled RED: blocked boundary stops with exit 2
            res_blocked = run_whip(
                "--provider", "codex",
                "--cwd", str(secret_dir),
                "--prompt", "Audit repo",
                "--dry-run",
                env_override={"WHIP_BLOCKED_PATHS": str(secret_dir)},
            )
            self.assertEqual(res_blocked.returncode, 2)

            # GREEN: dry-run builds clean read-only commands for codex/claude/gemini
            for provider in ("codex", "claude", "gemini"):
                res_dry = run_whip(
                    "--provider", provider,
                    "--tier", "deep",
                    "--cwd", str(REPO_ROOT),
                    "--prompt", "Audit kit",
                    "--dry-run",
                )
                self.assertEqual(res_dry.returncode, 0, msg=res_dry.stderr)
                data = json.loads(res_dry.stdout)
                self.assertTrue(data["dry_run"])
                self.assertEqual(data["provider"], provider)

            # Git workspace fingerprint must change when an already-modified file changes again
            git_repo = Path(tmp) / "git_fp_repo"
            git_repo.mkdir()
            subprocess.run(["git", "-C", str(git_repo), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(git_repo), "config", "user.email", "t@example.com"], check=True)
            subprocess.run(["git", "-C", str(git_repo), "config", "user.name", "T"], check=True)
            tracked = git_repo / "a.txt"
            tracked.write_text("v1\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(git_repo), "add", "a.txt"], check=True)
            subprocess.run(["git", "-C", str(git_repo), "commit", "-q", "-m", "init"], check=True)

            tracked.write_text("v2\n", encoding="utf-8")
            fp1 = json.loads(
                run_whip("--provider", "codex", "--cwd", str(git_repo), "--prompt", "Audit", "--dry-run").stdout
            )["workspace_fingerprint"]
            tracked.write_text("v3\n", encoding="utf-8")
            fp2 = json.loads(
                run_whip("--provider", "codex", "--cwd", str(git_repo), "--prompt", "Audit", "--dry-run").stdout
            )["workspace_fingerprint"]
            self.assertNotEqual(fp1, fp2)

            # Non-ASCII untracked file must also mutate fingerprint cleanly (git ls-files -z)
            cjk_file = git_repo / "说明.txt"
            cjk_file.write_text("hello\n", encoding="utf-8")
            fp3 = json.loads(
                run_whip("--provider", "codex", "--cwd", str(git_repo), "--prompt", "Audit", "--dry-run").stdout
            )["workspace_fingerprint"]
            self.assertNotEqual(fp2, fp3)


if __name__ == "__main__":
    unittest.main()
