---
name: mistake-flywheel
description: Structured 4-step mistake backtrack (A/B/C/D root-cause classification) and quantitative ledger-driven red-team pruning flywheel. Use when a user catches an error or regression, a CI/runtime failure occurs, documentation drifts from code, or readonly-release-gate issues BLOCK_PUSH.
---

# Mistake Flywheel

## Trigger Conditions

Activate immediately when any of the following occur:
1. A user points out an error, omission, scope drift, or avoidable rework.
2. Testing or runtime execution exposes a regression or secondary defect from a prior fix.
3. Code, configuration, UI, tests, or documentation fall out of sync.
4. `readonly-release-gate` issues `BLOCK_PUSH` or flags a `P0` defect.

## 4-Step Backtrack Loop

### Step 1: Root-Cause Ownership
Record four factual elements without deflection:
- **Symptom**: What failed externally.
- **Why It Slipped Through**: Which shortcut, unverified assumption, or process gap allowed it.
- **Root Cause Location**: Exact file, rule, script, or missing check.
- **Originating Change**: Prior commit or edit that introduced the defect, if applicable.

### Step 2: Mandatory Rule Read & 4-Way Classification
Read the active `AGENTS.md` and applicable rule files directly (never from memory) and classify the failure into exactly one category:
- **`A` — Rule Gap**: Existing governance did not cover this failure mode.
- **`B` — Soft Slogan Failure**: A prose rule existed, proving prose alone failed without a `0/1` mechanical check.
- **`C` — Execution Bypass**: A hard gate already existed, but a step was skipped or incomplete.
- **`D` — Stale / Conflicting Rule**: An outdated or contradictory rule actively caused or masked the bug.

### Step 3: Remediation via `rule-admission-filter`
Apply the category-specific fix through the 4-Filter admission gate:
- **`A`**: Add one verifiable guard (prefer a mechanical script/test check).
- **`B`**: **Delete the ineffective soft prose** and upgrade it into a deterministic check in `cli/hygiene_gate.py` or CI.
- **`C`**: Add a concrete verification item at the exact skipped gate step (do not duplicate prose elsewhere).
- **`D`**: Delete or rewrite the stale/conflicting rule before adding any replacement.

### Step 4: NDA-Safe Ledger Append & Quantitative Red-Team Trigger
1. **Privacy Boundary Check**: Only record sanitized, non-confidential defects in a shared/personal mistake ledger; for confidential/NDA workspaces, complete the root-cause fix strictly inside that isolated workspace without writing to external ledgers.
2. Append one sanitized row to the mistake ledger Markdown table (never store secrets or local user paths) with `ID`, `Date`, `Summary`, `root_tag`, `Classification` (`A`/`B`/`C`/`D`), `Remediation` (`MECHANICAL` / `RULE_ONLY`), and `Status`.
3. Run the quantitative trigger check:

```bash
python cli/hygiene_gate.py --mistake-ledger <mistake_ledger.md>
```

4. **Red-Team Pruning Review** (triggered automatically when `new_mistakes_count >= 3` or any `root_tag` repeats `>= 2` times since `LastAuditedMistakeId`):
   - Convert every repeated `root_tag` into a `0/1` mechanical gate (script, test, or `hook_guard.py` rule).
   - Audit and prune legacy prose rules that are now 100% enforced by scripts with zero recent recurrences.
   - Advance `LastAuditedMistakeId` once the review is complete.
5. **Optional Knowledge Distillation**: Only when a failure reveals a reusable cross-project engineering lesson (not a trivial typo), suggest distilling a sanitized case study (`Symptom -> Detour -> Root Cause & Gate`).
