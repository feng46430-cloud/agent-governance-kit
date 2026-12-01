---
name: isolated-probe
description: >-
  Runs an isolated, time-boxed minimal spike/probe in a sandbox directory (probes/
  or scratch/) to validate a new idea, mechanism, or technical feasibility before
  touching main production code. Enforces a pre-declared kill threshold and
  sunk-cost stop-loss to prevent scope creep.
---

# Isolated Probe (Sunk-Cost Stop-Loss Protocol)

> **Core Invariant**: Never modify main production code or build full pipelines to test an unproven idea. Run a tiny falsifiable probe in isolation first—**`KILL` immediately if it misses the bar; promote only after proof**.

## 4-Step Discipline

### Step 1: Declare the Kill Line Before Coding (<= 5 Lines)
State three items upfront before writing any probe code:
1. **Single Hypothesis**: Which one critical assumption is being falsified?
2. **Pass Bar vs. Kill Threshold**: Objective, external-grounded quantitative bar (use `truth-judge` if needed—never invent trivial auto-pass toy metrics).
3. **Isolation Sandbox**: Place all probe scripts and outputs strictly under `./probes/<probe-name>/` or a temporary `scratch/` directory—never inside main source trees.

### Step 2: Minimal Implementation & Scope-Creep Brake
- **Size Cap**: Keep the probe script `<= 150` lines with zero heavy new dependencies; reuse existing local data or free/local tooling.
- **Mid-Flight Brake**: If implementation starts requiring core architecture rewrites, custom data pipelines, or snowballing scope, **stop immediately** and report real engineering cost for a kill/promote decision.

### Step 3: Positive + Adversarial Dual Probe (Zero Leakage)
- Test both **positive cases** and **adversarial / out-of-distribution negative cases**.
- Never copy test case wording into prompts, rules, or classifiers (no teaching-to-the-test).
- Report real exit codes, latency/cost, and raw failure examples—never summary accuracy alone.

### Step 4: Binary Verdict & Cleanup
Deliver an unambiguous decision:
- **`GO`**: Provide the minimal promotion path and specify what obsolete code/config will be removed.
- **`KILL`**: Record a 2-line postmortem of why it failed (for example in `NON-GOALS.md` or a backlog ledger) and clean up disposable artifacts.
