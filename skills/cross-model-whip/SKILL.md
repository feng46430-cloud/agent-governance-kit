---
name: cross-model-whip
description: >-
  Provider-agnostic cross-model read-only auditor ("Zero-Mercy Whip") that routes
  reviews by architecture risk tier and invokes an independent model CLI via
  cli/cross_model_whip.py to enforce deterministic exit codes (0 PASS / 3 FAIL /
  42 rate-limit) and issue verifiable [WHIP_TICKET] receipts.
---

# Cross-Model Whip (Independent Read-Only Auditor)

> **Core Invariant**: The model or agent that wrote code, ran experiments, or proposed an architecture **must not** self-certify readiness. Route audits to an independent read-only model CLI and require a verifiable `[WHIP_TICKET]` before reporting success.

## Difficulty-Based Routing

Choose audit weight proportionally to blast radius:
1. **Light / Local Change** (single module or config tweak): Run `cli/hygiene_gate.py` plus a fast read-only audit (`--tier fast`) or controlled RED -> GREEN probe.
2. **Medium Cross-Module Change** (multi-file feature, test suite, or release prep): Dispatch an independent cross-model read-only audit (`--tier work`).
3. **Heavy Core Architecture / Contract Redesign** (new data contract, cognitive/orchestration engine, security boundary): Escalate to deep cross-model review (`--tier deep`) before freezing the design.

## Deterministic CLI Invocation

Run the bundled zero-dependency wrapper (works with Codex CLI, Claude Code, Gemini CLI, or any custom CLI):

```bash
# Audit using Codex CLI in read-only sandbox (default provider)
python cli/cross_model_whip.py --provider codex --tier work --cwd <repo_root> \
  --prompt "Inspect <files> and raw logs; verify no skipped paths, leaks, or hidden failures."

# Audit using Claude Code, Gemini CLI, or a custom local command
python cli/cross_model_whip.py --provider claude --tier deep --cwd <repo_root> --prompt-file brief.txt
python cli/cross_model_whip.py --provider custom --custom-cmd "my-auditor --readonly" --cwd <repo_root> --prompt-file brief.txt

# Preview resolved command without calling the upstream CLI
python cli/cross_model_whip.py --provider codex --tier work --cwd <repo_root> --prompt "Check tests" --dry-run
```

## Exit-Code Contract & Ticket Protocol

- **`0` (`VERDICT: PASS`)**: Audit passed; attach the emitted `[WHIP_TICKET]` JSON receipt in the delivery report.
- **`3` (`VERDICT: FAIL` or missing/ambiguous verdict)**: Fail-closed block. Never report completion—fix root causes, log recurring failures via `mistake-flywheel`, and re-audit.
- **`2` (`BLOCKED`)**: Target path hit a configured privacy/NDA boundary (`WHIP_BLOCKED_PATHS` or `--config`) or invalid arguments. Never bypass blocked boundaries.
- **`42` (`RATE_LIMITED`)**: Upstream quota/rate-limit hit; fall back explicitly to an isolated read-only subagent in the current host and state the fallback transparently.
