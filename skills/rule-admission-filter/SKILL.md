---
name: rule-admission-filter
description: 4-Filter governance gate for admitting or revising agent rules—enforcing mechanical-first carrier routing, global synonym/coupling deduplication, anti-bloat replacement conservation, and SSOT placement with YAML frontmatter locking. Use whenever proposing, adding, or editing global rules, project AGENTS.md constraints, or skill instructions.
---

# Rule Admission Filter

Every new governance constraint or rule edit must pass all **4 Filters** in order before touching any rule file. Never stack prose warnings where a deterministic script can enforce the invariant.

## Filter 1: Carrier Routing (Mechanical First)

Route the constraint to the lowest-maintenance, highest-enforcement carrier:

1. **Deterministic Script / CI / Hook (`0/1` exit code)**: Anything verifiable by regex, AST/compiler, schema check, encoding scan, or link check belongs in `cli/hygiene_gate.py` or CI—never as prose alone.
2. **On-Demand Skill (`skills/<name>/SKILL.md`)**: Low-frequency, multi-step operational workflows belong in an explicitly triggered skill.
3. **Project Contract (`AGENTS.md`)**: Project-specific invariants belong strictly in that project's `AGENTS.md`.
4. **Global Always-On Rules (`rules/*.md`)**: Reserved exclusively for high-frequency, cross-project invariants that cannot be checked purely at commit time.

## Filter 2: Global Synonym & Coupling Scan

Before drafting new text:

1. Read existing global rules, the active project `AGENTS.md`, and related `SKILL.md` files.
2. Check whether an existing rule already covers the failure mode or conflicts with the proposal.
3. **Merge and upgrade in place** rather than appending parallel clauses or creating redundant rule files.

## Filter 3: Anti-Bloat Replacement Conservation

Always-on context is a finite budget:

1. Adding prose to an always-on rule requires nominating obsolete prose, duplicate guidance, or now-scripted checks to **delete or demote** to a skill/script.
2. Reject net-positive prose bloat when no concrete invariant precision is gained.

## Filter 4: SSOT Placement & Frontmatter Lock

1. **Single Source of Truth (SSOT)**: Define each invariant in exactly one authoritative file; any cross-reference elsewhere must be at most a one-line pointer.
2. **Frontmatter Preservation Lock**: Global always-on rule files (`*.md`) require YAML frontmatter containing `trigger: always_on` at the top of the file. After editing any rules directory, run:

```bash
python cli/hygiene_gate.py --rules-dir <rules_dir>
```

Confirm exit code `0` and verify by re-reading the edited block that zero frontmatter keys were dropped or duplicated.
