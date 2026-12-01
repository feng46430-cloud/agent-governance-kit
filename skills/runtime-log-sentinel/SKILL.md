---
name: runtime-log-sentinel
description: >-
  Non-blocking background runtime, service, or build log watcher with zero-trust
  dehydration. Uses cli/log_sentinel.py to classify P0/P1 failures, filter
  configured shutdown/benign noise, capture surrounding context (-20/+5 lines),
  and present deduplicated reports with plain-language repro steps separated from
  engineering locators.
---

# Runtime Log Sentinel (Zero-Trust Dehydration)

> **Core Invariant**: Never dump raw walls of stack traces or unverified shutdown warnings at a user. Filter known noise deterministically, inspect surrounding context (`-20 / +5` lines) to verify whether an alert is real, and separate plain-language reproduction steps from technical locators.

## 1. Deterministic CLI Execution

Run the bundled zero-dependency log sentinel:

```bash
# One-shot scan of a runtime/build/service log (exit 0 clean, exit 1 if P0/P1 found)
python -B cli/log_sentinel.py --file <path/to/app.log> --mode scan [--rules sentinel-rules.json]

# Continuous background tail until idle timeout or configured stop pattern
python -B cli/log_sentinel.py --file <path/to/app.log> --mode tail --idle-timeout 30 [--rules sentinel-rules.json]
```

Project-specific noise allowlists, custom P0/P1/P2 regexes, and `stop_patterns` belong in a project-local `sentinel-rules.json`—never hardcoded inside this skill.

## 2. Zero-Trust Dehydration Protocol (Before Alerting the User)

Whenever `log_sentinel.py` emits a `P0` or `P1` alert:
1. **Check Context for False Positives**: Inspect the captured `context_before` (`-20` lines) and `context_after` (`+5` lines):
   - If the error immediately follows normal process teardown or intentional cancellation, classify it as benign shutdown noise and add it to the project's noise rules instead of raising a false alarm.
2. **Reconstruct Triggering User Action**: Read the preceding state/request/UI events to determine **what action triggered the failure**. If logs lack preceding action context, state explicitly: `Preceding user action not recorded in logs`—never pad with class names.
3. **Separate Environment vs. Product Defect**: For missing files/packages/ports, check local setup/install state before filing a code bug.

## 3. Plain-Language Front / Engineering Back Output

Deliver a single deduplicated summary table where the **first 4 columns contain zero class names, stack traces, internal symbols, or raw log lines**; place all engineering locators strictly in the final column:

| Severity | Reproduction Steps (Plain Language) | User-Visible Symptom | Count | Engineering Locator (For Bug Filing) |
| :--- | :--- | :--- | :---: | :--- |
| `P0/P1/P2` | 1–2 user actions leading to the issue | What breaks from the user's perspective | `N` | Exact file/line, error tag, exception summary |
