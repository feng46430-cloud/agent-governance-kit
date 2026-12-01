# Project Agent Contract (Minimal Starter)

> Keep this file short (`< 50` lines). Store multi-step workflows in on-demand `SKILL.md` skills and deterministic checks in scripts/hooks—never paste directory trees or long tutorials here.

## Non-Negotiable Invariants

1. **Root-Cause First (No Downstream Patches)**: Fix the upstream contract, schema, or mechanism. Never stack downstream `if` workarounds, hardcoded exception lists, or counter-patches without removing the broken rule that caused the defect.
2. **No Unverified Design Assertions**: Before locking architecture thresholds, formulas, or tool protocols, verify via a minimal probe or live primary-source docs—never guess from model memory alone.
3. **Controlled RED -> GREEN Evidence**: Every bug fix or gate must prove the failure reproduces RED before the fix and turns GREEN with exit code `0` after the fix. Never report unexecuted or skipped checks as passing.
4. **Write / Audit Physical Separation**: Never self-certify high-risk releases, core contract changes, or multi-file refactors. Run deterministic hygiene gates plus an independent read-only audit (`cross_model_whip.py` or separate read-only session) before shipping.
5. **Anti-Overload Human Communication**:
   - Focus on **1 priority decision/item per turn** when multiple open items exist.
   - Lead with plain language in **<= 1 screen**; keep long tables, raw logs, and full subagent reports in files with links.
6. **Zero Leaks & Clean Encoding**: Enforce strict UTF-8 (no BOM/NUL), zero secrets/API keys, and zero hardcoded local user paths anywhere in tracked files.
7. **Deterministic Gates Over Prose**: When a mistake repeats, delete the ineffective prose warning and move the invariant into a script, CI check, or lifecycle hook.
