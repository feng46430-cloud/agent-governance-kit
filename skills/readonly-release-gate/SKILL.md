---
name: readonly-release-gate
description: Independent read-only pre-release audit gate enforcing Write/Audit physical isolation and a 6-point verification checklist (including real visual-render screenshot inspection) before public release or high-risk merges. Use before pushing to public repositories, shipping core contract/engine changes, or finalizing multi-file refactors.
---

# Read-Only Release Gate

## Core Principle: Write / Audit Physical Isolation

The author agent or subagent that implemented code, documentation, or visual assets **must not** self-certify readiness. Before publishing or merging high-risk changes, invoke an **independent read-only auditor** (prefer `cross-model-whip` via `cli/cross_model_whip.py` for cross-model verification and a verifiable `[WHIP_TICKET]`, or an isolated read-only subagent when external providers are restricted) to verify the exact repository state and raw command outputs.

## Pre-Audit Deterministic Gate

Run the portable hygiene CLI against the target repository root before manual inspection (pass `--repo-map` when validating cross-repo GitHub links):

```bash
python cli/hygiene_gate.py --root <repo_root> [--repo-map <repos.json>]
```

If `hygiene_gate.py` exits non-zero, immediately issue `BLOCK_PUSH` and resolve all mechanical violations (including encoding, leaks, relative/cross-repo 404s, Mermaid CJK overflow, or inline HTML `<script>` syntax errors) before re-auditing.

## 6-Point Release Audit Checklist

The independent read-only auditor must verify every item below using direct file reads and observed command logs:

1. **Privacy, Secrets & Local-Path Zero-Leak**:
   - Confirm zero API keys, tokens, private keys, internal/NDA material, or local user profile paths (`<Drive>:\Users\<name>`, `/Users/<name>`, `/home/<name>`) anywhere in tracked files, logs, or fixtures.
2. **Cross-File Numeric & Claim Consistency**:
   - Cross-check all counts, benchmarks, version identifiers, and pass/fail metrics across `README.md`, documentation, and actual test output so no numbers contradict each other.
3. **Source-Code & Raw-Log Truthfulness**:
   - Verify every documented CLI flag, file path, symbol name, and test claim matches actual source files and unedited command exit codes (`0`).
4. **Dead Links, Encoding & CI Gate Compliance**:
   - Confirm strict UTF-8 encoding without BOM (`UTF-8/16/32`) or `NUL` (`\x00`) bytes, zero broken relative Markdown links, and passing CI workflows.
5. **Governance & Anti-Bloat Compliance**:
   - Verify scope discipline (no unapproved dependencies or dead configuration keys) and neutral, evidence-backed public wording (no unverified exaggeration or defensive padding).
6. **Visual-Render Screenshot Inspection**:
   - For any Mermaid diagram, SVG, HTML, PDF, or UI deliverable, **never rely on source-syntax checks alone**. Render the output in a real browser or viewer, capture screenshots, and visually inspect for text truncation (such as `MERMAID_CJK_OVERFLOW`), overlapping elements, clipping, or layout breakage.

## Audit Verdict Protocol

- Emit **`PASS_TO_PUSH`** only when all 6 checks pass with observed evidence.
- Emit **`BLOCK_PUSH`** on any `P0` blocker (privacy/secret leak, fabricated metric, broken artifact, encoding corruption, or failed visual render). Every `P0` block automatically triggers the `mistake-flywheel` backtrack workflow before re-submission.
