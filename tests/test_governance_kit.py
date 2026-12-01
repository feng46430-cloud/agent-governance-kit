#!/usr/bin/env python3
"""Controlled RED -> GREEN unit tests for agent-governance-kit."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HYGIENE_CLI = REPO_ROOT / "cli" / "hygiene_gate.py"
INSTALLER_CLI = REPO_ROOT / "install.py"


def run_cli(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run a kit CLI script with the active Python interpreter (no bytecode files)."""
    return subprocess.run(
        [sys.executable, "-B", str(script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class HygieneGateControlledRedGreenTests(unittest.TestCase):
    def test_utf16_and_utf8_bom_and_nul_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "notes.md"

            # Controlled RED 1: UTF-16 LE BOM + NUL bytes
            target.write_bytes("Clean header\n".encode("utf-16"))
            res_red = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_red.returncode, 1)
            payload = json.loads(res_red.stdout)
            codes = {v["code"] for v in payload["gates"]["root"]["violations"]}
            self.assertIn("UTF16_BOM_FORBIDDEN", codes)

            # Controlled RED 2: UTF-8 BOM
            target.write_bytes(b"\xef\xbb\xbf# Title\n")
            res_bom = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_bom.returncode, 1)
            codes_bom = {v["code"] for v in json.loads(res_bom.stdout)["gates"]["root"]["violations"]}
            self.assertIn("UTF8_BOM_FORBIDDEN", codes_bom)

            # Controlled RED 3: NUL byte inside JSON
            (root / "cfg.json").write_bytes(b'{"ok": true}\x00')
            target.write_text("# Title\n", encoding="utf-8")
            res_nul = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_nul.returncode, 1)
            codes_nul = {v["code"] for v in json.loads(res_nul.stdout)["gates"]["root"]["violations"]}
            self.assertIn("NUL_BYTE_FORBIDDEN", codes_nul)

            # GREEN: strict UTF-8 without BOM or NUL
            (root / "cfg.json").write_text('{"ok": true}\n', encoding="utf-8")
            res_green = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)
            self.assertTrue(json.loads(res_green.stdout)["passed"])

    def test_local_user_path_and_api_key_leak_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "config.js"

            # Construct synthetic leak strings dynamically so this test file stays leak-free.
            fake_win_path = "C:\\" + "Users\\" + "alice_dev\\secrets.txt"
            fake_unix_path = "/home" + "/alice_dev/.ssh/id_rsa"
            fake_api_key = "sk-" + "AbCdEfGhIjKlMnOpQrStUvWxYz123456"

            # Controlled RED: local paths + generic API key
            cfg.write_text(
                f'const a = "{fake_win_path}";\n'
                f'const b = "{fake_unix_path}";\n'
                f'const k = "{fake_api_key}";\n',
                encoding="utf-8",
            )
            res_red = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_red.returncode, 1)
            self.assertNotIn("alice_dev", res_red.stdout)
            violations = json.loads(res_red.stdout)["gates"]["root"]["violations"]
            codes = {v["code"] for v in violations}
            self.assertIn("LOCAL_USER_PATH_LEAK", codes)
            self.assertIn("SECRET_PATTERN_LEAK", codes)

            # GREEN: portable relative paths + placeholder
            cfg.write_text(
                'const a = "./secrets.txt";\n'
                'const k = "<OPENAI_API_KEY>";\n',
                encoding="utf-8",
            )
            res_green = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)

    def test_broken_relative_markdown_link_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            readme = root / "README.md"

            # Controlled RED: broken relative link
            readme.write_text(
                "# Doc\n\nSee [Guide](docs/guide.md#intro) and [Web](https://example.com).\n",
                encoding="utf-8",
            )
            res_red = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_red.returncode, 1)
            violations = json.loads(res_red.stdout)["gates"]["root"]["violations"]
            self.assertEqual(len(violations), 1)
            self.assertEqual(violations[0]["code"], "BROKEN_RELATIVE_LINK")

            # GREEN: create target file
            (root / "docs").mkdir()
            (root / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
            res_green = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)

    def test_mermaid_cjk_overflow_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = root / "arch.md"

            # Controlled RED: 16 CJK characters on a single Mermaid node line (>12)
            doc.write_text(
                "# Arch\n\n```mermaid\nflowchart LR\n"
                '    A["这是一个超过十二个汉字的单行标签"] --> B["正常节点"]\n'
                "```\n",
                encoding="utf-8",
            )
            res_red = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_red.returncode, 1)
            violations = json.loads(res_red.stdout)["gates"]["root"]["violations"]
            self.assertTrue(any(v["code"] == "MERMAID_CJK_OVERFLOW" for v in violations))

            # GREEN: wrap with <br/> so each visual line is <= 12 CJK chars
            doc.write_text(
                "# Arch\n\n```mermaid\nflowchart LR\n"
                '    A["前八个中文字符呀<br/>后八个中文字符呀"] --> B["正常节点"]\n'
                "```\n",
                encoding="utf-8",
            )
            res_green = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)

    def test_rules_dir_always_on_frontmatter_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rules_dir = Path(tmp) / "rules"
            rules_dir.mkdir()
            rule_a = rules_dir / "alpha.md"
            rule_b = rules_dir / "beta.md"

            rule_a.write_text("---\ntrigger: always_on\n---\n\n# Alpha\n", encoding="utf-8")
            # Controlled RED: missing YAML frontmatter
            rule_b.write_text("# Beta\n\nMissing frontmatter.\n", encoding="utf-8")

            res_red = run_cli(HYGIENE_CLI, "--rules-dir", str(rules_dir))
            self.assertEqual(res_red.returncode, 1)
            violations = json.loads(res_red.stdout)["gates"]["rules_dir"]["violations"]
            self.assertEqual(len(violations), 1)
            self.assertEqual(violations[0]["code"], "MISSING_ALWAYS_ON_FRONTMATTER")
            self.assertEqual(violations[0]["file"], "beta.md")

            # GREEN: restore `trigger: always_on` YAML frontmatter
            rule_b.write_text("---\ntrigger: always_on\n---\n\n# Beta\n", encoding="utf-8")
            res_green = run_cli(HYGIENE_CLI, "--rules-dir", str(rules_dir))
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)
            self.assertEqual(json.loads(res_green.stdout)["gates"]["rules_dir"]["checked_files"], 2)

    def test_mistake_ledger_thresholds_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "MISTAKE-LEDGER.md"

            # Controlled RED 1: repeated root_tag >= 2 since LastAuditedMistakeId (M-12)
            ledger.write_text(
                "# Mistake Ledger\n\n"
                "- **Cursor (`LastAuditedMistakeId`)**: `M-12`\n\n"
                "| ID | Date | Summary | `root_tag` | Class |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                "| `M-12` | 2026-11-28 | Archived | `legacy_issue` | A |\n"
                "| `M-13` | 2026-11-29 | Missing schema | `acting_prescription` | B |\n"
                "| `M-14` | 2026-11-29 | Repeated drift | `acting_prescription` | B |\n",
                encoding="utf-8",
            )
            res_repeat = run_cli(HYGIENE_CLI, "--mistake-ledger", str(ledger))
            self.assertEqual(res_repeat.returncode, 1)
            data_repeat = json.loads(res_repeat.stdout)["gates"]["mistake_ledger"]
            self.assertTrue(data_repeat["red_team_triggered"])
            self.assertEqual(data_repeat["new_mistakes_count"], 2)
            self.assertEqual(data_repeat["repeated_root_tags"], {"acting_prescription": 2})

            # Controlled RED 2: >= 3 distinct new mistakes since M-12
            ledger.write_text(
                "# Mistake Ledger\n\n"
                "- **Cursor (`LastAuditedMistakeId`)**: `M-12`\n\n"
                "| ID | Date | Summary | `root_tag` | Class |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                "| `M-13` | 2026-11-29 | One | `tag_one` | A |\n"
                "| `M-14` | 2026-11-29 | Two | `tag_two` | C |\n"
                "| `M-15` | 2026-11-29 | Three | `tag_three` | D |\n",
                encoding="utf-8",
            )
            res_count = run_cli(HYGIENE_CLI, "--mistake-ledger", str(ledger))
            self.assertEqual(res_count.returncode, 1)
            data_count = json.loads(res_count.stdout)["gates"]["mistake_ledger"]
            self.assertTrue(data_count["red_team_triggered"])
            self.assertEqual(data_count["new_mistakes_count"], 3)

            # GREEN: advance LastAuditedMistakeId after red-team review (only 1 new mistake)
            ledger.write_text(
                "# Mistake Ledger\n\n"
                "- **Cursor (`LastAuditedMistakeId`)**: `M-15`\n\n"
                "| ID | Date | Summary | `root_tag` | Class |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                "| `M-13` | 2026-11-29 | One | `tag_one` | A |\n"
                "| `M-14` | 2026-11-29 | Two | `tag_two` | C |\n"
                "| `M-15` | 2026-11-29 | Three | `tag_three` | D |\n"
                "| `M-16` | 2026-11-29 | Four | `tag_four` | A |\n",
                encoding="utf-8",
            )
            res_green = run_cli(HYGIENE_CLI, "--mistake-ledger", str(ledger))
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)
            data_green = json.loads(res_green.stdout)["gates"]["mistake_ledger"]
            self.assertFalse(data_green["red_team_triggered"])
            self.assertEqual(data_green["new_mistakes_count"], 1)
            self.assertEqual(data_green["new_mistake_ids"], ["M-16"])

    def test_cross_repo_github_ref_404_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo_a = base / "repo-a"
            repo_b = base / "repo-b"
            repo_a.mkdir()
            repo_b.mkdir()
            repo_map = base / "repos.json"
            repo_map.write_text(
                json.dumps({"owner": "demo-org", "repos": {"repo-b": str(repo_b)}}),
                encoding="utf-8",
            )
            readme = repo_a / "README.md"
            readme.write_text(
                "# Demo\n\n"
                "![Hero](https://raw.githubusercontent.com/demo-org/repo-b/main/media/hero.png)\n"
                "[Spec](https://github.com/demo-org/repo-b/blob/main/docs/spec.md)\n",
                encoding="utf-8",
            )

            # Controlled RED: both cross-repo targets missing
            res_red = run_cli(HYGIENE_CLI, "--root", str(repo_a), "--repo-map", str(repo_map))
            self.assertEqual(res_red.returncode, 1)
            violations = json.loads(res_red.stdout)["gates"]["root"]["violations"]
            self.assertEqual(len(violations), 2)
            self.assertTrue(all(v["code"] == "BROKEN_CROSS_REPO_REF" for v in violations))

            # GREEN: create both target files in repo-b
            (repo_b / "media").mkdir()
            (repo_b / "docs").mkdir()
            (repo_b / "media" / "hero.png").write_bytes(b"PNG")
            (repo_b / "docs" / "spec.md").write_text("# Spec\n", encoding="utf-8")
            res_green = run_cli(HYGIENE_CLI, "--root", str(repo_a), "--repo-map", str(repo_map))
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)

            # Controlled RED 2: missing mapped directory fails closed instead of silently skipping
            bad_map = base / "bad_repos.json"
            bad_map.write_text(
                json.dumps({"owner": "demo-org", "branch": "main", "repos": {"repo-b": str(base / "missing-dir")}}),
                encoding="utf-8",
            )
            res_missing = run_cli(HYGIENE_CLI, "--root", str(repo_a), "--repo-map", str(bad_map))
            self.assertEqual(res_missing.returncode, 1)
            miss_codes = {v["code"] for v in json.loads(res_missing.stdout)["gates"]["root"]["violations"]}
            self.assertIn("MISSING_MAPPED_REPO_DIR", miss_codes)

    def test_inline_html_script_syntax_controlled_red_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            page = root / "index.html"

            # Controlled RED: literal newline breaks inline JS regex literal (even with data-src/data-type attrs!)
            page.write_text(
                "<!doctype html><html><body>"
                "<script type='application/json'>{\"ignored\": true}</script>"
                "<script data-src='ignored.js' data-type='application/json'>const bad = /foo\nbar/;</script>"
                "</body></html>\n",
                encoding="utf-8",
            )
            res_red = run_cli(HYGIENE_CLI, "--root", str(root))
            payload_red = json.loads(res_red.stdout)["gates"]["root"]
            if payload_red.get("inline_html_js", {}).get("status") == "skipped_no_node":
                self.skipTest("node is not installed in PATH")
            self.assertEqual(res_red.returncode, 1)
            codes = {v["code"] for v in payload_red["violations"]}
            self.assertIn("INLINE_HTML_JS_SYNTAX_ERROR", codes)

            # GREEN: properly escaped JS regex literal
            page.write_text(
                "<!doctype html><html><body>"
                "<script type='application/json'>{\"ignored\": true}</script>"
                "<script>const ok = /foo\\nbar/; console.log(ok);</script>"
                "</body></html>\n",
                encoding="utf-8",
            )
            res_green = run_cli(HYGIENE_CLI, "--root", str(root))
            self.assertEqual(res_green.returncode, 0, msg=res_green.stdout)

    def test_clean_combined_fixture_and_self_repo_pass(self) -> None:
        # Verify the repository itself passes `hygiene_gate.py --root` cleanly.
        res_self = run_cli(HYGIENE_CLI, "--root", str(REPO_ROOT))
        self.assertEqual(res_self.returncode, 0, msg=res_self.stdout)
        self_payload = json.loads(res_self.stdout)
        self.assertTrue(self_payload["passed"])
        self.assertGreaterEqual(self_payload["gates"]["root"]["checked_files"], 14)


class InstallerTests(unittest.TestCase):
    EXPECTED_SKILLS = (
        "readonly-release-gate",
        "rule-admission-filter",
        "mistake-flywheel",
        "fact-search",
        "truth-judge",
        "isolated-probe",
        "feedback-digest",
        "cross-model-whip",
        "blackbox-ux-play",
        "runtime-log-sentinel",
        "qa-testcase-gate",
        "autopilot-loop",
        "multi-repo-release",
    )
    WORKSPACE_PATHS = {
        "agy": Path(".agents") / "skills",
        "cursor": Path(".agents") / "skills",
        "codex": Path(".agents") / "skills",
        "claude": Path(".claude") / "skills",
    }
    GLOBAL_PATHS = {
        "agy": Path(".gemini") / "config" / "skills",
        "cursor": Path(".cursor") / "skills",
        "codex": Path(".codex") / "skills",
        "claude": Path(".claude") / "skills",
    }

    def test_dry_run_does_not_write_files(self) -> None:
        for scope, mapping in (("workspace", self.WORKSPACE_PATHS), ("global", self.GLOBAL_PATHS)):
            for target, rel_dir in mapping.items():
                with self.subTest(scope=scope, target=target), tempfile.TemporaryDirectory() as tmp:
                    dest = Path(tmp) / "root"
                    res = run_cli(
                        INSTALLER_CLI,
                        "--target",
                        target,
                        "--scope",
                        scope,
                        "--dest",
                        str(dest),
                        "--dry-run",
                    )
                    self.assertEqual(res.returncode, 0, msg=res.stderr)
                    payload = json.loads(res.stdout)
                    self.assertTrue(payload["dry_run"])
                    self.assertEqual(payload["scope"], scope)
                    self.assertEqual(payload["skills_subdir"], rel_dir.as_posix())
                    self.assertFalse(dest.exists())

    def test_install_all_targets_and_scopes_pass_hygiene_gate(self) -> None:
        for scope, mapping in (("workspace", self.WORKSPACE_PATHS), ("global", self.GLOBAL_PATHS)):
            for target, rel_dir in mapping.items():
                with self.subTest(scope=scope, target=target), tempfile.TemporaryDirectory() as tmp:
                    dest = Path(tmp) / "root"
                    res = run_cli(
                        INSTALLER_CLI,
                        "--target",
                        target,
                        "--scope",
                        scope,
                        "--dest",
                        str(dest),
                    )
                    self.assertEqual(res.returncode, 0, msg=res.stderr)
                    payload = json.loads(res.stdout)
                    self.assertFalse(payload["dry_run"])
                    self.assertEqual(payload["scope"], scope)

                    for skill_name in self.EXPECTED_SKILLS:
                        installed_md = dest / rel_dir / skill_name / "SKILL.md"
                        self.assertTrue(installed_md.is_file(), msg=f"Missing {installed_md}")
                        content = installed_md.read_text(encoding="utf-8")
                        self.assertTrue(content.startswith("---\n"))
                        self.assertIn(f"name: {skill_name}", content)
                        self.assertIn("description:", content)

                    gate_res = run_cli(HYGIENE_CLI, "--root", str(dest))
                    self.assertEqual(gate_res.returncode, 0, msg=gate_res.stdout)
                    gate_payload = json.loads(gate_res.stdout)
                    self.assertTrue(gate_payload["passed"])
                    self.assertEqual(
                        gate_payload["gates"]["root"]["checked_files"],
                        len(self.EXPECTED_SKILLS),
                    )

    def test_list_skills_and_selective_install(self) -> None:
        res_list = run_cli(INSTALLER_CLI, "--list-skills")
        self.assertEqual(res_list.returncode, 0, msg=res_list.stderr)
        listed = json.loads(res_list.stdout)["skills"]
        self.assertEqual(tuple(listed), self.EXPECTED_SKILLS)

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "proj"
            res = run_cli(
                INSTALLER_CLI,
                "--target",
                "codex",
                "--dest",
                str(dest),
                "--skills",
                "fact-search,truth-judge",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertTrue((dest / ".agents" / "skills" / "fact-search" / "SKILL.md").is_file())
            self.assertTrue((dest / ".agents" / "skills" / "truth-judge" / "SKILL.md").is_file())
            self.assertFalse((dest / ".agents" / "skills" / "isolated-probe").exists())

    def test_hooks_safe_merge_idempotent_and_hygiene_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # 1. AGY hooks merge preserves existing named hooks & sibling handlers inside same group
            agy_root = Path(tmp) / "agy_proj"
            agy_hooks = agy_root / ".agents" / "hooks.json"
            agy_hooks.parent.mkdir(parents=True)
            agy_hooks.write_text(
                json.dumps(
                    {
                        "user-custom-hook": {"Stop": [{"type": "command", "command": "echo done"}]},
                        "agent-governance-guard": {
                            "Stop": [{"type": "command", "command": "echo keep-stop"}],
                            "PreToolUse": [
                                {
                                    "matcher": "run_command",
                                    "hooks": [
                                        {"type": "command", "command": "echo user-sibling"},
                                        {"type": "command", "command": "python ./hooks/scripts/hook_guard.py --adapter agy"},
                                    ],
                                }
                            ],
                        },
                    }
                ),
                encoding="utf-8",
            )
            for _ in range(2):
                res = run_cli(
                    INSTALLER_CLI,
                    "--target",
                    "agy",
                    "--dest",
                    str(agy_root),
                    "--skills",
                    "truth-judge",
                    "--with-hooks",
                )
                self.assertEqual(res.returncode, 0, msg=res.stderr)
            agy_data = json.loads(agy_hooks.read_text(encoding="utf-8"))
            self.assertIn("user-custom-hook", agy_data)
            self.assertIn("Stop", agy_data["agent-governance-guard"])
            agy_pre = agy_data["agent-governance-guard"]["PreToolUse"]
            self.assertEqual(len(agy_pre), 2)
            self.assertEqual(agy_pre[0]["hooks"][0]["command"], "echo user-sibling")
            self.assertIn("write_to_file", agy_pre[1]["matcher"])
            self.assertEqual(run_cli(HYGIENE_CLI, "--root", str(agy_root)).returncode, 0)

            # 2. Codex hooks merge preserves sibling handlers (even same label if different command)
            codex_root = Path(tmp) / "codex_proj"
            codex_hooks = codex_root / ".codex" / "hooks.json"
            codex_hooks.parent.mkdir(parents=True)
            codex_hooks.write_text(
                json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "Bash",
                                    "hooks": [
                                        {"type": "command", "command": "echo existing-sibling"},
                                        {
                                            "type": "command",
                                            "command": "python custom_user_check.py",
                                            "statusMessage": "agent-governance-guard",
                                        },
                                        {
                                            "type": "command",
                                            "command": "python .codex/hooks/scripts/hook_guard.py --adapter codex",
                                            "statusMessage": "agent-governance-guard",
                                        },
                                    ],
                                }
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )
            for _ in range(2):
                res = run_cli(
                    INSTALLER_CLI,
                    "--target",
                    "codex",
                    "--dest",
                    str(codex_root),
                    "--skills",
                    "truth-judge",
                    "--with-hooks",
                    "--python-cmd",
                    f'"{sys.executable}"',
                )
                self.assertEqual(res.returncode, 0, msg=res.stderr)
            codex_data = json.loads(codex_hooks.read_text(encoding="utf-8"))
            pre_entries = codex_data["hooks"]["PreToolUse"]
            self.assertEqual(len(pre_entries), 2)
            self.assertEqual(len(pre_entries[0]["hooks"]), 2)
            self.assertEqual(pre_entries[0]["hooks"][1]["command"], "python custom_user_check.py")
            self.assertIn("apply_patch", pre_entries[1]["matcher"])

            # Verify installed Codex hook command actually executes from a nested subdirectory
            nested_dir = codex_root / "src" / "deep"
            nested_dir.mkdir(parents=True)
            installed_cmd = pre_entries[1]["hooks"][0]["command"]
            sub_red = subprocess.run(
                installed_cmd,
                shell=True,
                cwd=str(nested_dir),
                input=json.dumps(
                    {
                        "hook_event_name": "PreToolUse",
                        "cwd": str(nested_dir),
                        "tool_name": "Bash",
                        "tool_input": {"command": "rm -rf /"},
                    }
                ),
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(sub_red.returncode, 2, msg=sub_red.stderr)

            # Re-install with default portable python command and verify zero local-path leaks
            res_portable = run_cli(
                INSTALLER_CLI,
                "--target",
                "codex",
                "--dest",
                str(codex_root),
                "--skills",
                "truth-judge",
                "--with-hooks",
            )
            self.assertEqual(res_portable.returncode, 0, msg=res_portable.stderr)
            self.assertEqual(run_cli(HYGIENE_CLI, "--root", str(codex_root)).returncode, 0)

    def test_git_hook_and_agents_template_non_destructive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            (repo / ".git" / "hooks").mkdir(parents=True)

            # Install git hook + AGENTS.md template cleanly
            res = run_cli(
                INSTALLER_CLI,
                "--target",
                "agy",
                "--dest",
                str(repo),
                "--skills",
                "isolated-probe",
                "--with-git-hook",
                "--with-agents-template",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            pre_commit = repo / ".git" / "hooks" / "pre-commit"
            agents_md = repo / "AGENTS.md"
            self.assertTrue(pre_commit.is_file())
            self.assertTrue(agents_md.is_file())

            # Existing AGENTS.md must not be overwritten
            agents_md.write_text("# Custom AGENTS\n", encoding="utf-8")
            res2 = run_cli(
                INSTALLER_CLI,
                "--target",
                "agy",
                "--dest",
                str(repo),
                "--skills",
                "isolated-probe",
                "--with-agents-template",
            )
            self.assertEqual(res2.returncode, 0, msg=res2.stderr)
            self.assertEqual(agents_md.read_text(encoding="utf-8"), "# Custom AGENTS\n")

            # Unmanaged custom pre-commit hook must refuse to overwrite
            pre_commit.write_text("#!/bin/sh\necho custom\n", encoding="utf-8")
            res3 = run_cli(
                INSTALLER_CLI,
                "--target",
                "agy",
                "--dest",
                str(repo),
                "--skills",
                "isolated-probe",
                "--with-git-hook",
            )
            self.assertEqual(res3.returncode, 1)


if __name__ == "__main__":
    unittest.main()
