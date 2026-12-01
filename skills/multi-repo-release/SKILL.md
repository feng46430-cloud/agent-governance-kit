---
name: multi-repo-release
description: >-
  Cross-repository release hygiene, change-ripple consistency, and public repo
  scaffolding playbook. Enforces unidirectional public/private reference
  topology, cross-repo 404 checks via cli/hygiene_gate.py --repo-map, visual
  render verification, and strict write/audit isolation before pushing.
---

# Multi-Repo Release Playbook

> **Core Invariant**: Private code or confidential data must never leak upward into public repos, and renaming or deleting an asset in Repo A must never leave silent 404s or stale counts in Repo B. Never self-approve a public push.

## 1. Unidirectional Reference Topology
Keep references strictly one-way:
- `Private Core Repo` --(sanitized outputs/benchmarks only)--> `Public Showcase / Library Repo` --> `Public Hub / Profile README`.
- Public documentation and field notes may link to public repos only—never reference private repo names, internal hostnames, or confidential directories.

## 2. Change-Ripple Checklist (Update A -> Check B & C)
- **New test / benchmark / CLI**: Wire into `.github/workflows/verify.yml`, document exact CLI usage in `README.md`, and align any hub index counts.
- **Asset rename or deletion**: Run `python -B cli/hygiene_gate.py --root <repo> --repo-map <repos.json>` across every downstream repo that hotlinks `raw.githubusercontent.com` or `github.com/.../blob|tree/...` URLs before deleting.
- **Diagram / SVG / HTML update**: Verify syntax AND visually inspect a real browser screenshot (`readonly-release-gate` check #6).
- **Metric / count update**: Grep the old number across the entire repo (including bilingual READMEs, badges, and landing pages) so no stale count remains.

## 3. Mandatory Public Repo Scaffolding
Every standalone public repository should include:
1. `.gitignore` (excluding `__pycache__/`, `*.py[cod]`, `.env`, local handoff/scratch files);
2. Explicit `LICENSE`;
3. Neutral, factual `README.md` (with CI badge and reproducible Quick Start commands);
4. `.github/workflows/verify.yml` running deterministic tests and `cli/hygiene_gate.py --root .`.

## 4. 6-Step Release SOP
1. **Sync First**: Run `git fetch` and `git pull --ff-only` before editing.
2. **Edit & Scrub**: Apply changes cleanly with zero hardcoded user paths, secrets, or internal identifiers.
3. **Run Local Gates**: Execute full unit tests and `python -B cli/hygiene_gate.py --root . [--repo-map repos.json]` (exit code `0`).
4. **Visual Render Check**: Render any changed Mermaid/SVG/HTML in a headless browser and inspect screenshots.
5. **Independent Read-Only Audit**: Obtain `PASS_TO_PUSH` from `readonly-release-gate` / `cross-model-whip` without modifying files.
6. **Push & Verify Remote CI**: Commit, push, and verify the remote CI workflow completes with `success`.
