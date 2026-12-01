# Agent Governance Kit

[![Verify](https://github.com/feng46430-cloud/agent-governance-kit/actions/workflows/verify.yml/badge.svg)](https://github.com/feng46430-cloud/agent-governance-kit/actions/workflows/verify.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**English** | [简体中文](README.zh-CN.md)

A zero-dependency, cross-platform, model-agnostic governance toolkit for AI coding agents. Built strictly with the Python 3.11+ standard library and portable [agentskills.io](https://agentskills.io) `SKILL.md` modules, it decouples deterministic safety guardrails from probabilistic prompts so your engineering workflow stays portable across tools, models, and domains.

## Architecture

```mermaid
flowchart LR
    Work["Code & Docs"] --> Hook["hook_guard.py"]
    Hook --> Gate["hygiene_gate.py"]
    Gate --> Whip["cross_model_whip.py"]
    Whip -->|PASS Ticket| Ship["Release"]
    Whip -->|FAIL / Block| Flywheel["mistake-flywheel"]
    Flywheel --> Filter["rule-admission-filter"]
    Filter -->|Mechanical First| Hook
```

## Components

### 1. Deterministic CLI Engines (`cli/`)

| Component | Path | Purpose |
| :--- | :--- | :--- |
| Hygiene Gate CLI | [`cli/hygiene_gate.py`](cli/hygiene_gate.py) | Enforces strict UTF-8 (no BOM/NUL), redacted secret & local-path leak checks, broken relative Markdown links, cross-repo GitHub 404 & branch checks (`--repo-map`), inline HTML `<script>` syntax validation (`node --check`), Mermaid CJK line length (`<= 12`), always-on rule frontmatter, and mistake-ledger thresholds. |
| Lifecycle Hook Guard | [`cli/hook_guard.py`](cli/hook_guard.py) | One shared policy core (blocks destructive shell commands, secret/local-path leaks in writes and patches, and configurable protected-path boundaries) + thin adapters for `agy` (stdout JSON `allow`/`deny`), `codex` (exit code `2` block), and `git-pre-commit`. |
| Cross-Model Auditor | [`cli/cross_model_whip.py`](cli/cross_model_whip.py) | Provider-agnostic read-only auditor (`codex`, `claude`, `gemini`, or `--custom-cmd`) with fail-closed exit codes (`0` PASS / `3` FAIL / `2` blocked boundary / `42` rate-limit) and content-bound `[WHIP_TICKET]` receipts (`workspace_fingerprint` + `output_sha256`). |
| Runtime Log Sentinel | [`cli/log_sentinel.py`](cli/log_sentinel.py) | Generic runtime/build/service log scanner and tail-watcher with configurable noise allowlists, P0/P1/P2 deduplication, and automatic `-20/+5` context extraction. |
| QA Testcase Validator | [`cli/testcase_gate.py`](cli/testcase_gate.py) | Mechanical exit-code-0 validator enforcing RFC-4180 CSV <-> Markdown parity, unescaped pipe detection, and plain-language execution vs. technical troubleshooting column isolation. |

### 2. Portable AAIF Skills (`skills/`, 13 selectable via `--skills`)

| Skill | Path | Purpose |
| :--- | :--- | :--- |
| `fact-search` | [`skills/fact-search/SKILL.md`](skills/fact-search/SKILL.md) | Zero-parametric-memory live primary-source lookup with explicit abstention (standalone). |
| `truth-judge` | [`skills/truth-judge/SKILL.md`](skills/truth-judge/SKILL.md) | Adversarial truth tribunal: live sources, `T1/T2/T3` evidence hierarchy, and 3-cut reverse dialectic. |
| `isolated-probe` | [`skills/isolated-probe/SKILL.md`](skills/isolated-probe/SKILL.md) | Time-boxed sandbox spike (`<= 150` lines) with pre-declared kill threshold and `GO`/`KILL` stop-loss. |
| `feedback-digest` | [`skills/feedback-digest/SKILL.md`](skills/feedback-digest/SKILL.md) | Read-only 3-bucket triage of external reviews/docs to prevent knee-jerk overcorrection. |
| `cross-model-whip` | [`skills/cross-model-whip/SKILL.md`](skills/cross-model-whip/SKILL.md) | Difficulty-tiered routing and `[WHIP_TICKET]` protocol for independent cross-model audits. |
| `readonly-release-gate` | [`skills/readonly-release-gate/SKILL.md`](skills/readonly-release-gate/SKILL.md) | Write/Audit physical isolation + 6-point pre-release checklist (including visual render inspection). |
| `mistake-flywheel` | [`skills/mistake-flywheel/SKILL.md`](skills/mistake-flywheel/SKILL.md) | One-shot 4-step backtrack (`A/B/C/D`), NDA-safe ledger append, and quantitative red-team pruning. |
| `rule-admission-filter` | [`skills/rule-admission-filter/SKILL.md`](skills/rule-admission-filter/SKILL.md) | 4-Filter rule gate: mechanical-first routing, synonym scan, anti-bloat conservation, SSOT lock. |
| `blackbox-ux-play` | [`skills/blackbox-ux-play/SKILL.md`](skills/blackbox-ux-play/SKILL.md) | Physically isolated black-box FTUE & friction diagnostic for any web app, UI, demo, or CLI. |
| `runtime-log-sentinel` | [`skills/runtime-log-sentinel/SKILL.md`](skills/runtime-log-sentinel/SKILL.md) | Non-blocking runtime/build log watcher with zero-trust dehydration and plain-language repro tables. |
| `qa-testcase-gate` | [`skills/qa-testcase-gate/SKILL.md`](skills/qa-testcase-gate/SKILL.md) | 6-gate QA testcase design + single-source CSV/MD mechanical gate (`cli/testcase_gate.py`) + script contract. |
| `autopilot-loop` | [`skills/autopilot-loop/SKILL.md`](skills/autopilot-loop/SKILL.md) | Bounded 3-phase autonomous engineering loop with external-grounded acceptance bars and hard circuit breaker. |
| `multi-repo-release` | [`skills/multi-repo-release/SKILL.md`](skills/multi-repo-release/SKILL.md) | Unidirectional cross-repo release topology, change-ripple matrix, public repo scaffolding, and 6-step release SOP. |

### 3. Modular Installer & Minimal Project Starter

| Component | Path | Purpose |
| :--- | :--- | :--- |
| Modular Installer | [`install.py`](install.py) | Installs all or selected `--skills` across `agy`, `codex`, `cursor`, and `claude`; atomically merges native `hooks.json` (`agy`, `codex` with subdirectory parent-walk resolution), managed Git `pre-commit` hooks, and optional starter `AGENTS.md`. |
| Minimal `AGENTS.md` | [`templates/AGENTS.minimal.md`](templates/AGENTS.minimal.md) | `< 30`-line starter containing only non-discoverable invariants (root-cause first, no unverified assertions, RED -> GREEN, write/audit split, anti-overload communication). |

## Quick Start

```bash
# 1. Run repository hygiene checks (add --repo-map repos.json for cross-repo 404 checks)
python -B cli/hygiene_gate.py --root .

# 2. List bundled portable skills
python -B install.py --list-skills

# 3. Preview modular install with native hooks and starter AGENTS.md
python -B install.py --target agy --dest /path/to/repo \
  --skills truth-judge,fact-search,isolated-probe --with-hooks --with-agents-template --dry-run

# 4. Install for Codex CLI with native hooks and Git pre-commit guard
python -B install.py --target codex --dest /path/to/repo --with-hooks --with-git-hook

# 5. Preview an independent cross-model read-only audit command
python -B cli/cross_model_whip.py --provider codex --tier work --cwd . \
  --prompt "Audit changed files and raw test outputs" --dry-run

# 6. Run the full Controlled RED -> GREEN test suite
python -B -m unittest discover -s tests -v
```

## Verification Coverage

| Suite | File | What Is Verified |
| :--- | :--- | :--- |
| Hygiene & Installer | [`tests/test_governance_kit.py`](tests/test_governance_kit.py) | Strict UTF-8/BOM/NUL, redacted path/secret leaks, relative & cross-repo 404s, inline HTML `<script>` JS (incl. `data-src`/`data-type`), Mermaid CJK `<= 12`, always-on frontmatter, mistake ledger triggers, selective skill install, atomic handler-level hook merge, Codex subdirectory hook execution, and non-destructive Git hook / `AGENTS.md` installs. |
| Lifecycle Hook Guard | [`tests/test_hook_guard.py`](tests/test_hook_guard.py) | AGY stdout `deny`/`allow` (`run_command`, `write_to_file`, `replace_file_content`), Codex exit code `2` (`rm -rf /`, `Bash` `apply_patch` leaks, protected-path boundaries), and Git `pre-commit` RED -> GREEN. |
| Cross-Model Auditor | [`tests/test_cross_model_whip.py`](tests/test_cross_model_whip.py) | Fail-closed exit `3` (`FAIL`, malformed/lowercase verdict, bare `PASS` without evidence), exit `42` rate-limit, exit `2` blocked path, content-addressed Git diff + non-ASCII untracked fingerprint, and JSONL usage ledger. |
| Runtime Log Sentinel | [`tests/test_log_sentinel.py`](tests/test_log_sentinel.py) | P0/P1 fatal detection with `-20/+5` context extraction, built-in & custom noise suppression, incremental `--offset` scans, and `--mode tail` stop-pattern termination. |
| QA Testcase Validator | [`tests/test_testcase_gate.py`](tests/test_testcase_gate.py) | CSV <-> Markdown cell drift, unescaped pipe column breakage, execution-column code-jargon leak blocking vs. Troubleshooting-column allowance, and clean synced UTF-8 BOM CSV pass. |

## License

[MIT](LICENSE)
