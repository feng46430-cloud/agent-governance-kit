---
name: qa-testcase-gate
description: >-
  Structured 6-gate methodology and mechanical exit-code-0 validator for software
  QA testcase authoring (tiered scoping, single-source CSV <-> Markdown parity,
  plain-language execution vs technical troubleshooting column separation via
  cli/testcase_gate.py) and automated test-script authoring.
---

# QA Testcase & Test-Script Gate (6-Gate Mechanical SOP)

> **Core Invariant**: Never rely on prose-only QA reviews or let CSV and Markdown test suites drift apart. Match deliverable weight to feature maturity, enforce plain-language execution columns mechanically, and prove every automated test script with Controlled RED -> GREEN evidence.

## Gates 0–5: Testcase Suite Design

1. **Gate 0 — Tiered Scoping (Anti-Bloat)**:
   - **Tier A (Stable Core Contracts / Auth / Payments / Data Invariants)**: Full single-source RFC-4180 CSV + synced Markdown review table + mechanical validator (`cli/testcase_gate.py`).
   - **Tier B (Rapidly Iterating Features)**: Lightweight risk charter and state-interrupt matrix; defer heavy static CSV suites until design stabilizes.
   - **Tier C (Unimplemented Proposals)**: Testability review only; isolate planned items under `[Planned]` so QA never files false defects.
2. **Gate 1 — Full Spec Discovery**: Read all linked specs, config tables, and known-issue trackers under the target module—never skip spreadsheets or boundary tables.
3. **Gate 2 — Live Ground-Truth Cross-Check**: Compare written specs against the live build/runtime. Separate verifiable behavior, `[Planned]` gaps, spec conflicts, and `[Matches Spec / Hurts UX]` design bugs.
4. **Gate 3 — 5-Point Coverage Audit**: Cover (a) meaningful multi-attribute/state combinations, (b) 4 dimensions (Happy Path, Boundaries/Numerics, Exceptions/Interrupts, Persistence/Concurrency), (c) historical bug regressions, (d) concrete executable preconditions/locators, and (e) instinctive user-risk actions (rapid double-clicks, mid-flow cancels, out-of-order inputs).
5. **Gate 4 — Plain-Language Front / Grey-Box Back Separation**:
   - **Execution columns (`Title / Precondition / Steps / Expected`)**: Concise, plain-language instructions executable in seconds—strictly zero raw code symbols, function signatures, config keys, or source filenames.
   - **Troubleshooting column (`Troubleshooting`)**: Place all technical locators (API endpoints, error codes, config keys, log tags, source files) exclusively in this final column.
6. **Gate 5 — Single-Source Mechanical Validation (Exit Code `0`)**:
   Treat the RFC-4180 CSV as the single source of truth, keep Markdown deterministically synced, tag unexecuted rows `[U0 Unexecuted]`, and require exit code `0` from:

```bash
python -B cli/testcase_gate.py --csv <cases.csv> --md <cases.md> [--rules qa-rules.json]
```

## Gate 6: Automated Test-Script Hard Contract

Every regression, smoke, or contract script must satisfy:
1. **Native Harness First**: Reuse the repository's native test framework before adding external wrappers.
2. **Size & Structure Cap**: Keep scripts `< 400` lines (`< 50` lines/function); extract reusable parsers/oracles into library modules and retire superseded prototypes.
3. **Controlled RED -> GREEN**: Verify injected faults fail RED with explicit error codes/assertions before confirming the fix passes GREEN (never pass on silent no-ops or bare non-zero checks).
4. **Strict Exit Codes & Zero Silent Swallows**: Exit non-zero on any failure, zero-matched filter (`0/0`), or teardown error; forbid empty `catch`/`except: pass` blocks.
5. **Deterministic Waits & Safe Teardown**: Poll state predicates with explicit timeouts instead of blind `sleep()`; clean up temporary state reliably on `SIGINT`/`SIGTERM`.
