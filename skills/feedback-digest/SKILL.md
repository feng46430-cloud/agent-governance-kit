---
name: feedback-digest
description: >-
  Ingests external feedback—reviews, audio transcripts, articles, URLs, screenshots,
  or competitor analyses—strips binary or over-critical bias to prevent knee-jerk
  overcorrection, and outputs a strictly read-only triaged summary plus ROI-ranked
  action checklist without editing any project files.
---

# Feedback Digest (Read-Only Signal Triage)

> **Core Invariant**: External critiques are valuable inputs, never blind marching orders. Verify every claim against actual repository state, filter out binary noise, and output an ROI-ranked checklist **without modifying any files**.

## 3 Hard Rules

### 1. Full Ingestion + Ground-Truth Cross-Check
- Read or inspect 100% of the provided feedback artifacts (documents, transcripts, screenshots, links).
- Cross-check every critique against real code, benchmarks, or locked decisions in the repository—first verify whether the reviewer missed recent progress or misunderstood context.

### 2. Three-Bucket Signal Filter (Anti-Overcorrection)
Classify every extracted point into exactly one bucket—never accept everything uncritically:
- **`[Hard Fact / Real Gap]`**: Backed by objective evidence and exposes a genuine architectural, UX, or correctness flaw.
- **`[Actionable Insight]`**: Useful perspective worth adapting at low cost for the current stage (state the minimal adaptation).
- **`[Binary Noise / Rejected]`**: Context-free criticism, cliché advice, or claims contradicted by verified baselines (state **why it is rejected** so the team avoids reactive overcorrection).

### 3. Strictly Read-Only
- **Never edit code, docs, or configs** during a digest pass.
- If a disputed critique hinges on current industry facts, invoke `truth-judge` or `fact-search` before bucketing it.

## Output Format

- **Sources Reviewed**: List of files/links (`N` items).
- **One-Sentence Verdict**: What genuinely new signal exists and roughly how much is noise.
- **Triage Table**: `Point (Plain Language) | Bucket | Ground-Truth Check / Rejection Reason | Suggested Action | ROI`.
- **Decision Checklist (Zero Files Modified)**: Grouped into `P0 (Do First)`, `P1 (Optional)`, and `Explicitly Skipped`.
