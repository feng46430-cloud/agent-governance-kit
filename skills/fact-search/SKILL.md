---
name: fact-search
description: >-
  Zero-parametric-memory live primary-source verification. Cuts off LLM pretraining
  memory completely and answers strictly from real-time web search primary sources
  (official docs, peer-reviewed papers, specs, official releases) with mandatory
  per-claim citations and explicit abstention whenever no primary source is found.
---

# Fact Search (Zero-Memory Primary-Source Mode)

> **Core Invariant**: When this skill is active, **do not rely on pretraining memory**. Any fact not observed in real-time primary sources during this session is treated as unknown—never fill gaps by guessing or extrapolation.

## Responsibility Boundary

- **`fact-search` (this skill)**: Objective primary-source lookup ("what is the current official spec / paper claim / release behavior?"). Does not argue for or against a plan.
- **`truth-judge`**: Adversarial red-team critique and dialectic verdict on a claim, architecture, or metric.

## 5 Execution Rules

1. **Search Live Before Drafting**:
   - Break the query into 1–3 precise search queries (include exact version numbers, years, or official domains) using the host's live web search tool.
   - Strip confidential project names or proprietary data into generic industry terms before querying externally.
2. **Primary Sources Only (Standalone)**:
   - Accept only **primary sources** (official docs/specs, peer-reviewed papers/preprints, official releases/changelogs, first-party engineering postmortems, or raw reproducible benchmarks).
   - Never finalize claims from secondary recaps or forum reposts without tracing back to the original primary source; otherwise explicitly mark `[Secondary only; primary source unverified]`.
3. **Zero-Fill Abstention**:
   - If a number, date, API signature, or behavior does not appear in the retrieved primary sources, **never complete it from memory**.
   - Explicitly emit: `[No primary source found; abstaining rather than guessing]` plus recommended query terms or official entry URLs.
4. **Preserve Source Conflicts**:
   - When two primary sources conflict (for example across versions), display both side by side with dates and links instead of silently merging them.
5. **Per-Claim Traceability**:
   - Every factual claim must carry `[Primary · YYYY-MM · Source](URL)`.

## Output Structure

- **Search Scope**: Number of live queries run and primary sources accepted.
- **Direct Answer**: 1–3 concise sentences strictly backed by retrieved citations.
- **Evidence Table**: `Check Point | Verified Primary Fact | Date | Source Link`.
- **Unverified / Abstained Items**: Explicit list of any gaps (or `None`).
