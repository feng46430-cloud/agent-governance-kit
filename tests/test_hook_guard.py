#!/usr/bin/env python3
"""Controlled RED -> GREEN unit tests for cli/hook_guard.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_GUARD_CLI = REPO_ROOT / "cli" / "hook_guard.py"


def run_hook(
    adapter: str,
    payload: dict | None = None,
    extra_args: list[str] | None = None,
    env_override: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if env_override:
        env.update(env_override)
    cmd = [sys.executable, "-B", str(HOOK_GUARD_CLI), "--adapter", adapter, *(extra_args or [])]
    stdin_text = json.dumps(payload, ensure_ascii=False) if payload is not None else ""
    return subprocess.run(
        cmd,
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )


class HookGuardControlledRedGreenTests(unittest.TestCase):
    def test_agy_pre_tool_use_shell_and_write_controlled_red_green(self) -> None:
        # Controlled RED 1: force push to main -> deny
        red_shell = run_hook(
            "agy",
            {
                "hookEventName": "PreToolUse",
                "cwd": "/workspace/demo",
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git push origin main --force"},
                },
            },
        )
        self.assertEqual(red_shell.returncode, 0)
        self.assertEqual(json.loads(red_shell.stdout)["decision"], "deny")

        # Controlled RED 2: secret key inside write_to_file -> deny
        fake_key = "sk-" + "AbCdEfGhIjKlMnOpQrStUvWxYz123456"
        red_write = run_hook(
            "agy",
            {
                "hookEventName": "PreToolUse",
                "cwd": "/workspace/demo",
                "toolCall": {
                    "name": "write_to_file",
                    "args": {"TargetFile": "cfg.py", "CodeContent": f'KEY = "{fake_key}"\n'},
                },
            },
        )
        self.assertEqual(red_write.returncode, 0)
        self.assertEqual(json.loads(red_write.stdout)["decision"], "deny")

        # Controlled RED 3: local path inside replace_file_content -> deny
        fake_path = "/home" + "/alice_dev/secret.txt"
        red_replace = run_hook(
            "agy",
            {
                "hookEventName": "PreToolUse",
                "cwd": "/workspace/demo",
                "toolCall": {
                    "name": "replace_file_content",
                    "args": {"TargetFile": "cfg.py", "ReplacementContent": f'P = "{fake_path}"\n'},
                },
            },
        )
        self.assertEqual(red_replace.returncode, 0)
        self.assertEqual(json.loads(red_replace.stdout)["decision"], "deny")

        # GREEN: clean shell command -> allow
        green_shell = run_hook(
            "agy",
            {
                "hookEventName": "PreToolUse",
                "cwd": "/workspace/demo",
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git status -sb"},
                },
            },
        )
        self.assertEqual(green_shell.returncode, 0)
        self.assertEqual(json.loads(green_shell.stdout)["decision"], "allow")

        # PostToolUse returns empty JSON object {}
        post_res = run_hook(
            "agy",
            {
                "hookEventName": "PostToolUse",
                "cwd": "/workspace/demo",
                "toolCall": {"name": "run_command", "args": {"CommandLine": "echo ok"}},
            },
        )
        self.assertEqual(post_res.returncode, 0)
        self.assertEqual(json.loads(post_res.stdout), {})

    def test_codex_pre_tool_use_exit_code_2_and_blocked_path(self) -> None:
        # Controlled RED 1: destructive rm -rf / -> exit code 2
        red_rm = run_hook(
            "codex",
            {
                "hook_event_name": "PreToolUse",
                "cwd": "/workspace/demo",
                "tool_name": "Bash",
                "tool_input": {"command": "rm -rf /"},
            },
        )
        self.assertEqual(red_rm.returncode, 2)
        self.assertIn("DESTRUCTIVE_RM_ROOT", red_rm.stderr)

        # Controlled RED 2: Codex Bash carrying apply_patch text with local user path -> exit code 2
        fake_win = "C:\\" + "Users\\" + "alice_dev\\notes.txt"
        red_patch = run_hook(
            "codex",
            {
                "hook_event_name": "PreToolUse",
                "cwd": "/workspace/demo",
                "tool_name": "Bash",
                "tool_input": {
                    "command": f"apply_patch <<'EOF'\n*** Begin Patch\n+PATH = '{fake_win}'\n*** End Patch\nEOF"
                },
            },
        )
        self.assertEqual(red_patch.returncode, 2)
        self.assertIn("LOCAL_USER_PATH_IN_FILE_WRITE", red_patch.stderr)

        # Controlled RED 3: blocked boundary via env -> exit code 2
        red_boundary = run_hook(
            "codex",
            {
                "hook_event_name": "PreToolUse",
                "cwd": "/restricted/vault/sub",
                "tool_name": "Bash",
                "tool_input": {"command": "ls -la"},
            },
            env_override={"AGENT_GUARD_BLOCKED_PATHS": "/restricted/vault"},
        )
        self.assertEqual(red_boundary.returncode, 2)
        self.assertIn("BLOCKED_PATH_BOUNDARY", red_boundary.stderr)

        # GREEN: clean command outside blocked boundary -> exit code 0
        green_cmd = run_hook(
            "codex",
            {
                "hook_event_name": "PreToolUse",
                "cwd": "/workspace/demo",
                "tool_name": "Bash",
                "tool_input": {"command": "python -m unittest"},
            },
            env_override={"AGENT_GUARD_BLOCKED_PATHS": "/restricted/vault"},
        )
        self.assertEqual(green_cmd.returncode, 0, msg=green_cmd.stderr)

    def test_git_pre_commit_adapter_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = root / "README.md"
            doc.write_text("# Doc\n[Broken](missing.md)\n", encoding="utf-8")

            res_red = run_hook("git-pre-commit", extra_args=["--root", str(root)])
            self.assertEqual(res_red.returncode, 1)

            (root / "missing.md").write_text("# Exists\n", encoding="utf-8")
            res_green = run_hook("git-pre-commit", extra_args=["--root", str(root)])
            self.assertEqual(res_green.returncode, 0, msg=res_green.stderr)


if __name__ == "__main__":
    unittest.main()
