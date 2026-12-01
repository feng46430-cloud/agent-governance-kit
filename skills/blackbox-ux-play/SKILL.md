---
name: blackbox-ux-play
description: >-
  Physically isolated black-box first-time user experience (FTUE) and friction
  diagnostic runner for any web app, desktop UI, interactive demo, or CLI tool.
  Spawns a fresh context-isolated subagent with zero access to source code or
  design docs to experience the live product as a naive, impatient new user and
  output an objective Friction Timeline and Usability x Engagement report.
---

# Black-Box UX Play (Isolated FTUE & Friction Diagnostic)

> **Core Invariant**: An agent that has already read the source code cannot genuinely pretend amnesia. Always spawn a **fresh context-isolated black-box session** with zero code/doc visibility and enforce impatient-human churn triggers instead of polite numerical scores.

## 1. Physical Isolation Rules

1. **Zero Source / Architecture Leakage**: The black-box tester prompt must **never** include:
   - Source files, directory trees, component/state-machine names, or internal engineering terms;
   - Hidden hints, optimal paths, or explanations of intended behavior;
   - Prior bug discussions from the main session.
2. **Provide Only What a Real New User Gets**:
   - The runnable entry point (URL, live window, or CLI command);
   - A concise user persona (default: first-time user who has not read any manual, has limited patience, and will close the app if confused for 30+ seconds).
3. **Tester Restrictions**:
   - Never open source code, `README.md`, developer tools, or internal debug views;
   - Never rationalize defects ("the author probably meant...").

## 2. Impatient-Human Flow Protocol

Run a **5–8 minute (or 6–10 turn)** live session logging every step (`What I saw -> First instinctive action -> Observed feedback & wait time -> User reaction`):
1. **10-Second First-Screen Scan**: Judge what the product does and where to click/type strictly from visual hierarchy; if the opening screen looks like a dense manual, skip reading it as a real user would.
2. **Natural & Off-Script Probing**: Include at least 1–2 casual, imprecise, or unexpected inputs to see whether the product recovers gracefully or hits dead ends / cryptic errors.
3. **Mechanical Churn Triggers (`CHURN_POINT`)**: Flag immediately whenever any of the following occurs:
   - Two consecutive steps with unclear next action (goal breakdown);
   - Noticeable silent hang or missing feedback after an action (rhythm break);
   - Raw internal IDs, JSON dumps, broken layout/clipping, or obvious repetition;
   - Same action fails twice with an unhelpful message (loss of control).

## 3. Output Format (No Sycophancy Scores)

Keep user-perspective observations physically separated from engineering root causes:
1. **One-Sentence Verdict**: At what minute/step a real user would keep going, hesitate, or close the app—and why.
2. **Friction Timeline**: `Step/Time | First Instinct | Observed Feedback (with Screenshot) | User Reaction | Tag (SMOOTH / FRICTION / CHURN_POINT)`.
3. **Six-Dimension Traffic Light (`Green / Yellow / Red`, no comfort scores)**: Clear Goals, Cognitive Load & Readability, Control & Responsiveness, Progression Curve, Immersion & Polish, Retention Hook (Aha Moment).
4. **Top 3 Churn Risks**: Ranked by abandonment probability.
5. **Epistemic Boundary**: Explicitly note that AI black-box testing catches major onboarding/UI/clarity gaps fast, but does not replace final human usability testing.
