---
name: autopilot-loop
description: >-
  Bounded 3-phase autonomous engineering loop (Start Sync -> Bounded Auto-Close
  with External-Grounded Criteria & Circuit Breaker -> Wrap-Up Summary) that
  orchestrates isolated verification, prevents LLM self-invented toy metrics,
  and halts cleanly on repeated audit failures.
---

# Autopilot Loop (Bounded 3-Phase Engineering Protocol)

> **Core Invariant**: Autonomous execution must never invent easy toy metrics, bypass independent verification, or spin endlessly on failing fixes. Every loop is bounded by task cap, external acceptance criteria, read-only audit sign-off, and a hard circuit breaker.

## Phase 1: Start & Baseline Sync
1. Inspect repository status (`git fetch`, `git status -sb`) and sync workspace state before editing.
2. Run deterministic baseline gates (`cli/hygiene_gate.py --root .` plus project unit tests) to confirm starting health.
3. Summarize in `<= 5` lines: active top-priority tasks, whether the mistake flywheel red-team threshold is triggered, and the single highest-leverage next action.

## Phase 2: Bounded Auto-Close Loop (Default Cap: `<= 2` Tasks per Run)
1. **Auto-Select Only `AUTO_CLOSABLE` Tasks**: Pick the highest-priority task that can be verified offline/deterministically by code and tests. Automatically skip tasks requiring human subjective judgment, external user testing, credentials, or confidential/NDA crossings.
2. **External-Grounded Acceptance Bar**: Anchor pass/fail thresholds to real specs, upstream documentation, or reproducible RED -> GREEN failure reproduction (use `fact-search` or `truth-judge` when uncertain—never fabricate self-congratulatory metrics).
3. **Execute & Prove RED -> GREEN**: Implement the minimal root-cause fix and prove the failure reproduces RED before turning GREEN with exit code `0`.
4. **Independent Read-Only Audit Gate**: Hand off changed files and raw command logs to an independent read-only auditor (`cross-model-whip` via `cli/cross_model_whip.py` or `readonly-release-gate`) and require explicit `PASS` before committing or advancing.
5. **Hard Circuit Breaker (Stop-Loss)**:
   - If the same task fails independent audit **2 consecutive times** or reaches **3 unconverged iterations**, **stop immediately**.
   - Log the real root cause via `mistake-flywheel`, preserve clean rollback state, and deliver a concise blocker report for human decision—never force-push broken code.

## Phase 3: Wrap-Up Summary
1. Re-run full unit tests and `cli/hygiene_gate.py --root .` (confirm exit code `0` and zero stray scratch/bytecode artifacts).
2. Update the project's handoff/backlog status cleanly.
3. Report completed tasks, exact verification receipts, remaining deferred items, and any human decisions required next.
