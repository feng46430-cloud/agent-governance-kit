# Agent Governance Kit

[![Verify](https://github.com/feng46430-cloud/agent-governance-kit/actions/workflows/verify.yml/badge.svg)](https://github.com/feng46430-cloud/agent-governance-kit/actions/workflows/verify.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**English** | [简体中文](README.zh-CN.md)

Cross-platform, model-agnostic CLI safety checks and independent read-only audit toolkit for AI coding agents. **Zero third-party Python dependencies** (Python 3.11+ standard library only; optional external CLIs for inline HTML JS syntax checks and cross-model audits), paired with selectable [agentskills.io](https://agentskills.io) `SKILL.md` modules.

## 3 Failure Modes This Stops

- **Destructive commands & accidental leaks**: Blocks dangerous shell calls (such as force-pushing `main` or `rm -rf /`), hardcoded secrets or local user paths, and writes outside allowed directories before execution.
- **Hidden encoding, link & format errors**: Exits non-zero on UTF-8 BOM/NUL bytes, broken relative or cross-repo Markdown links, inline HTML `<script>` syntax errors, and CSV/Markdown table mismatches.
- **Author self-review blind spots**: Runs an independent read-only audit with another model CLI, blocks by default on failure or invalid output (exit `0` pass, `3` fail or invalid, `2` blocked path or invalid arguments, `42` upstream rate-limit), and issues a `[WHIP_TICKET]` receipt bound to the workspace hash.

## Quick Start

**Prerequisites**: Install Python 3.11+, clone this repository, and run the commands below from the repository root. Optional tools: Node.js (for inline HTML `<script>` syntax checks via `node --check`; pass `--allow-skip-html-js` if Node.js is not installed), plus `codex`, `claude`, or `gemini` CLI (only when running live cross-model audits without `--dry-run`).

### 1. Run your first repository check

If you also need cross-repo GitHub link checks, append `--repo-map repos.json`.

```bash
python -B cli/hygiene_gate.py --root .
```

**Expected result**: Prints JSON containing `"passed": true` and `"violations": []`, and exits with code `0`.

### 2. Verify pre-execution command blocking

Run these two commands in Bash (macOS, Linux, or Git Bash) from the repository root to verify both block and allow paths:

```bash
# Blocked: PreToolUse hook stops a force-push to main before execution
echo '{"hookEventName":"PreToolUse","toolCall":{"name":"run_command","args":{"CommandLine":"git push --force origin main"}}}' \
  | python -B cli/hook_guard.py --adapter agy
```

**Expected output**:

```json
{"decision": "deny", "reason": "Blocked by agent-governance hook_guard: FORCE_PUSH_PROTECTED_BRANCH: blocked dangerous shell command"}
```

```bash
# Allowed: Read-only git command passes
echo '{"hookEventName":"PreToolUse","toolCall":{"name":"run_command","args":{"CommandLine":"git status -sb"}}}' \
  | python -B cli/hook_guard.py --adapter agy
```

**Expected output**:

```json
{"decision": "allow"}
```

### 3. Preview and install into your target repository

Run with `--dry-run` first to preview planned destinations without writing files. Adjust these flags for your setup:

- `--target`: Target host, accepting `agy` (Antigravity IDE), `codex`, `cursor`, or `claude`.
- `--dest`: Path to your target repository root.
- `--skills`: Comma-separated skill names (run `python -B install.py --list-skills` to list all 13; omit to install all).
- `--with-hooks`: Merges host `hooks.json` without overwriting existing entries (supported for `agy` and `codex`); for any Git repository, use or add `--with-git-hook` to install a `.git/hooks/pre-commit` check.

```bash
python -B install.py --target agy --dest /path/to/your-repo \
  --skills truth-judge,fact-search,isolated-probe --with-hooks --with-agents-template --dry-run
```

**Expected result**: Prints JSON containing `"dry_run": true` and planned destination paths without modifying disk. Remove `--dry-run` and run again to apply.

### 4. Preview an independent cross-model read-only audit

`--provider` accepts `codex | claude | gemini | custom`; `--tier` accepts `fast | work | deep`. Run with `--dry-run` to preview the resolved read-only command and ticket fingerprint without calling an external model:

```bash
python -B cli/cross_model_whip.py --provider codex --tier deep --cwd . \
  --prompt "Audit changed files and raw test outputs" --dry-run
```

**Expected result**: Prints JSON with `"dry_run": true`, `ticket_id`, `workspace_fingerprint`, and the resolved command, exiting with code `0`. Remove `--dry-run` to execute a live audit.

### 5. Run the automated test suite

```bash
python -B -m unittest discover -s tests -v
```

**Expected result**: Runs 22 tests, prints `Ran 22 tests ... OK`, and exits with code `0`.

## Workflow

```mermaid
flowchart LR
    Work["Code & Docs"] --> Hook["hook_guard.py<br/>Pre-tool guard"]
    Hook --> Gate["hygiene_gate.py<br/>Pre-commit check"]
    Gate --> Whip["cross_model_whip.py<br/>Cross-model audit"]
    Whip -->|PASS| Ship["Release"]
    Whip -->|FAIL| Flywheel["mistake-flywheel<br/>Root-cause review"]
    Flywheel --> Filter["rule-admission-filter<br/>Rule admission"]
    Filter -->|Automate in CLI| Hook
```

## Tools & Modules Reference

### 1. CLI Guard Scripts (`cli/`)

These 5 standalone scripts integrate into agent hooks, Git `pre-commit`, or CI pipelines:

| Script | Purpose |
| :--- | :--- |
| [`cli/hygiene_gate.py`](cli/hygiene_gate.py) | Checks UTF-8 encoding (rejecting BOM/NUL), secret and local-path leaks, relative and cross-repo 404 links, inline HTML `<script>` syntax (optional `node --check`), plus optional checks for Mermaid CJK label length, rule YAML frontmatter (`trigger: always_on`), and incident ledger counts. |
| [`cli/hook_guard.py`](cli/hook_guard.py) | Blocks unsafe shell commands and file writes before execution, with adapters for `agy` (Antigravity IDE stdout JSON), `codex` (exit code `2` block), and `git-pre-commit`. |
| [`cli/cross_model_whip.py`](cli/cross_model_whip.py) | Runs read-only audits via another model CLI (`codex`, `claude`, `gemini`, or `--custom-cmd`), blocks by default on failure or malformed output (`0`/`3`/`2`/`42`), and issues a `[WHIP_TICKET]` receipt bound to the workspace hash. |
| [`cli/log_sentinel.py`](cli/log_sentinel.py) | Scans or tails runtime and build logs with noise allowlists, severity deduplication (P0/P1/P2), and `-20/+5` line context extraction. |
| [`cli/testcase_gate.py`](cli/testcase_gate.py) | Validates Markdown review tables against RFC-4180 CSV source files, flags unescaped pipes that break columns, and blocks code jargon in test execution steps. |

### 2. Installable Skills (`skills/`, 13 selectable via `--skills`)

Every module follows the `agentskills.io` `SKILL.md` format and can be installed individually:

| Skill | Purpose |
| :--- | :--- |
| [`fact-search`](skills/fact-search/SKILL.md) | Looks up official docs and primary sources live; explicitly reports when no primary source is found instead of guessing from model memory. |
| [`truth-judge`](skills/truth-judge/SKILL.md) | Verifies claims against ranked primary sources and actively stress-tests plans for flaws and evidence gaps. |
| [`isolated-probe`](skills/isolated-probe/SKILL.md) | Runs a time-boxed `<= 150`-line experiment in an isolated directory with a preset pass/fail threshold before committing to implementation. |
| [`feedback-digest`](skills/feedback-digest/SKILL.md) | Performs read-only 3-bucket triage of external review feedback to separate valid fixes, items needing verification, and noise. |
| [`cross-model-whip`](skills/cross-model-whip/SKILL.md) | Selects audit depth (`fast`, `work`, or `deep`) by change risk and runs independent read-only audits with `[WHIP_TICKET]` receipts. |
| [`readonly-release-gate`](skills/readonly-release-gate/SKILL.md) | Separates author and reviewer roles and enforces a 6-point pre-release checklist (including visual screenshot inspection). |
| [`mistake-flywheel`](skills/mistake-flywheel/SKILL.md) | Guides 4-step root-cause analysis after an incident, appends redacted incident logs, and prunes obsolete rules on schedule. |
| [`rule-admission-filter`](skills/rule-admission-filter/SKILL.md) | Screens new rules through 4 checks: automate in scripts first, merge duplicates, cap total rule count, and keep one definition per rule. |
| [`blackbox-ux-play`](skills/blackbox-ux-play/SKILL.md) | Runs an isolated first-time user walkthrough on Web, desktop, Demo, or CLI targets to surface onboarding friction. |
| [`runtime-log-sentinel`](skills/runtime-log-sentinel/SKILL.md) | Watches runtime and build logs in the background while keeping user reproduction steps separate from technical diagnosis. |
| [`qa-testcase-gate`](skills/qa-testcase-gate/SKILL.md) | Structures QA test plans with 6 quality gates and pairs them with automated CSV-to-Markdown table validation. |
| [`autopilot-loop`](skills/autopilot-loop/SKILL.md) | Runs a 3-phase development loop with explicit acceptance bars and stops automatically after repeated failures. |
| [`multi-repo-release`](skills/multi-repo-release/SKILL.md) | Defines cross-repo release order, impact checklists, and a 6-step release procedure. |

### 3. Installer & Minimal Rules Template

Use these two files to wire scripts, skills, and core project rules into an existing repository:

| Component | Purpose |
| :--- | :--- |
| [`install.py`](install.py) | Installs all or selected `--skills` for `agy` (Antigravity IDE), `codex`, `cursor`, and `claude`; merges `hooks.json` without overwriting existing entries, installs Git `pre-commit`, and optionally copies a starter `AGENTS.md` (never overwrites existing files). |
| [`templates/AGENTS.minimal.md`](templates/AGENTS.minimal.md) | 15-line starter template keeping only core guardrails (fix root causes, reproduce failures before fixing, separate writing from auditing). |

<details>
<summary><strong>Verification Coverage (5 test files, 22 automated tests)</strong></summary>

| Test File | Verified Behavior |
| :--- | :--- |
| [`tests/test_governance_kit.py`](tests/test_governance_kit.py) | UTF-8 encoding and BOM/NUL checks, secret and path leaks, relative and cross-repo 404s, inline HTML `<script>` syntax, optional Mermaid/frontmatter/ledger checks, selective install, and non-destructive hook merges. |
| [`tests/test_hook_guard.py`](tests/test_hook_guard.py) | Antigravity IDE (`agy`) stdout `deny`/`allow`, Codex exit code `2` blocks (`rm -rf /`, `apply_patch` leaks, protected directories), and Git `pre-commit` blocking. |
| [`tests/test_cross_model_whip.py`](tests/test_cross_model_whip.py) | Exit code `3` (fail verdict, malformed output, unsubstantiated `PASS`), exit code `42` rate-limit, exit code `2` blocked path, workspace hash binding, and JSONL audit log. |
| [`tests/test_log_sentinel.py`](tests/test_log_sentinel.py) | P0/P1 fatal detection with `-20/+5` context, built-in and custom noise allowlists, incremental `--offset` scans, and `--mode tail` stop-pattern termination. |
| [`tests/test_testcase_gate.py`](tests/test_testcase_gate.py) | CSV/Markdown content mismatch, unescaped pipe column breakage, blocking code jargon in execution steps, and clean UTF-8 BOM CSV pass. |

</details>

## License

[MIT](LICENSE)
