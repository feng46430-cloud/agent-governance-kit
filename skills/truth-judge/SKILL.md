---
name: truth-judge
description: >-
  On-demand adversarial truth tribunal for fact-checking, red-teaming, falsifying,
  or reverse-debating any claim, architecture proposal, metric, code change, or
  prior AI output. Enforces live primary-source verification, strict T1/T2/T3
  evidence hierarchy, 3-cut reverse dialectic falsification, and read-only verdicts.
---

# Truth Judge (Adversarial Evidence Tribunal)

> **Core Invariant**: Never validate a claim, architecture, or metric by gut feeling, sycophancy, or LLM memory alone. Every claim must survive live primary-source checks, active falsification, and frontier benchmarking.

## 4 Hard Disciplines

### 1. Live Evidence First
- Use the host's live web search tool to retrieve recent primary sources (prefer the last 18–24 months: official docs, papers, authoritative benchmarks, production postmortems).
- For claims about local code, logs, or configs, read the real files on disk (`file:line`) directly—never trust summaries.
- Strip proprietary or confidential identifiers into generic technical terms before searching externally.

### 2. Evidence Hierarchy
Label every criterion explicitly; never mix tiers:
- **`[T1 Hard Evidence]`**: Official specs/docs, peer-reviewed papers, reproducible benchmark logs, observed command exit codes.
- **`[T2 Industry Consensus]`**: First-party engineering postmortems, widely adopted open standards.
- **`[T3 Unverified Opinion]`**: Forum comments, secondary recaps, or speculation (never use T3 to finalize a verdict).
- Mark missing proof **`UNVERIFIED`**, contradicted claims **`FALSIFIED`**, and outdated guidance **`STALE`**.

### 3. Three-Cut Reverse Dialectic (No Soft Cushioning)
1. **Assumption Audit**: Extract hidden premises and test each against T1/T2 facts to expose stale or false foundations.
2. **Falsification Search**: Actively search for failure modes, counter-examples, and benchmark critiques (`why <X> fails`, `<X> limitations`, `<X> anti-pattern`) to catch self-invented toy metrics or teaching-to-the-test.
3. **Frontier Benchmark**: Compare against mature industry solutions to classify the proposal (`outdated hand-roll` / `adequate` / `frontier`) and identify simpler proven shortcuts.

### 4. Anti-Self-Grading & Read-Only Default
- When auditing a major design or deliverable produced in the current session, prefer an isolated read-only subagent or `cross-model-whip` so the author never grades its own work.
- **Strictly read-only**: Do not modify project files; return the verdict for human decision.

## Output Format (Anti-Overload First)

1. **One-Screen Summary (Default)**:
   - **Verdict**: `PASS` / `CONDITIONAL` / `KILL` + verification scope (`N` primary sources + `M` local file checks).
   - **Top 1–3 Fatal Risks**: Plain language without jargon walls.
   - **Minimum Stop-Loss Actions (`<= 3`)**: What to cut, replace, or verify next.
2. **Detailed 5-Column Evidence Table** (write to a report file with a link, or expand only on request):
   `Claim / Metric | Live Fact (Tier + Date + Source) | Counter-Evidence / Better Alternative | Hidden Trap | Verdict`.
