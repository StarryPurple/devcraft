---
name: devcraft-reconcile
description: "Safely migrate, downgrade, or offboard devcraft pillars (better-docs, better-codebase, better-env, or full detachment) in an existing repository without leaving broken hooks, dead imports, or destroyed historical assets. Replaces ad-hoc manual deletion with audited reverse-wiring checklists. Use after devcraft-audit identifies overuse, vendored script drift, or needed pillar removal."
---

# Devcraft Reconcile

Reconcile a repository from its current governance wiring to an explicitly user-approved target state across three operations: **`migrate`** (vendored copies -> versioned hooks/SDK), **`downgrade`** (reduce ceremony while keeping core protection), and **`offboard`** (cleanly remove one pillar or detach `devcraft` completely).

Read [references/offboard-checklists.md](references/offboard-checklists.md) before executing any pillar or full-repository `offboard`.

## Non-Negotiable Safety Invariants

1. **Strip scaffolding only; never destroy durable assets.**
   - **Safe to remove/replace**: vendored `scripts/check-docs.sh`, vendored `scripts/check-bash.sh`, copied 700-line `env.py` resolvers (when replaced by installed SDK or offboarded with 0 callers), redundant hook entries, unused `Makefile` targets, `docs-check.conf`, `env-contract.toml`.
   - **Never delete or revert**: sealed `.agents/notes/archived/` historical originals, `.agents/records/` empirical records, `.agents/notes/concluded/` findings, active product docs, or completed structural code refactors.
2. **Never delete local secrets or data**: repo offboarding never removes untracked `.env.local` files, personal credentials, or local datasets; only print a reminder for optional manual cleanup of untracked `.better-env/`.
3. **Preserve historical honesty**: when offboarding a previously migrated pillar, never erase or silently rewrite its past migration note; mark it superseded in a short note or active index pointing to the removal commit.
4. **Zero silent tool activation**: never auto-enable `UNCONFIGURED` tools during reconciliation. Only run `$DEVCRAFT_HOME/docs/tooling-grill.md` if the reconciliation adds a brand-new external tool or escalates an existing sensor to `blocking`.

## Operation Checklists

### A. `migrate` (Replace Vendored Copies with `devcraft`)
1. Confirm target `devcraft` commit SHA with the user.
2. **Docs & Bash gates**: replace vendored `scripts/check-docs.sh` / `scripts/check-bash.sh` with `.pre-commit-config.yaml` remote hooks (referencing `devcraft` `gates/*.sh`) and/or documented local CLI commands (verify offline/CI execution path).
3. **Python `better-env` SDK**: add `better-env @ git+https://github.com/StarryPurple/devcraft.git@<commit-sha>#subdirectory=sdks/python` to `pyproject.toml`, verify installation in each target virtualenv, replace the copied 700-line `src/<pkg>/env.py` with a thin re-export adapter (preserving existing `python -m <pkg>.env` CLI and public symbols), and verify shell launchers accept explicit interpreter paths before `exec`.
4. Run all remaining repo checks and tests; confirm zero regressions.

### B. `downgrade` (Reduce Ceremony)
1. Identify the specific over-scoped config (e.g., disabling unused `feature_empirical_records`, dropping noisy `Advanced` sensors from `blocking` to `advisory` or `off`, trimming `docs-check.conf` to minimal active docs).
2. Remove only the downgraded hook/config entries while keeping all durable docs and archives intact.
3. Re-run remaining gates to verify clean exit `0`.

### C. `offboard` (Detach `better-env`, `better-docs`, `better-codebase`, or Full `devcraft`)
1. Confirm the exact offboard scope with the user (`env`, `docs`, `codebase`, or `full`) and confirm disposition of durable directories (`.agents/notes/`, `docs/architecture.md`, `AGENTS.md`).
2. Execute the matching reverse-wiring checklist in [references/offboard-checklists.md](references/offboard-checklists.md):
   - Single pillar: Section 1 (`better-env`), Section 2 (`better-docs`), or Section 3 (`better-codebase`).
   - Full repository detachment: Section 4 (strictly in order: `better-env` -> `better-codebase` -> `better-docs` -> shared surfaces & local cleanup reminder).
3. Verify clean exit `0` across all remaining gates and the repository's native test suite with zero dangling references.
