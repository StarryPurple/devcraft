---
name: harness-reconcile
description: "Safely migrate, downgrade, or offboard better-harness pillars in an existing repository without leaving broken hooks, dead imports, or destroyed historical assets. Replaces ad-hoc manual deletion with an audited reverse-wiring checklist. Use after harness-audit identifies overuse, vendored script drift, or needed pillar removal."
---

# Harness Reconcile

Reconcile a repository from its current governance wiring to an explicitly user-approved target state across three operations: **`migrate`** (vendored copies -> versioned hooks/SDK), **`downgrade`** (reduce ceremony while keeping core protection), and **`offboard`** (cleanly remove an unneeded pillar).

## Non-Negotiable Safety Invariants

1. **Strip scaffolding only; never destroy durable assets.**
   - **Safe to remove/replace**: vendored `scripts/check-docs.sh`, vendored `scripts/check-bash.sh`, copied 700-line `env.py` resolvers (when replaced by installed SDK or offboarded with 0 callers), redundant hook entries, unused `Makefile` targets, unused `env-contract.toml`.
   - **Never delete or revert**: sealed `.agents/notes/archived/` historical originals, `.agents/notes/archived/manifest.sha256` entries for retained archives, `.agents/records/` empirical records, `.agents/notes/concluded/` findings, or completed structural code refactors.
2. **Preserve historical honesty**: when offboarding a previously migrated pillar, never erase or silently rewrite its past migration note; mark it superseded in a short note or active index pointing to the removal commit.
3. **Zero silent tool activation**: never auto-enable `UNCONFIGURED` tools during reconciliation. Only run `$BETTER_HARNESS_HOME/docs/tooling-grill.md` if the reconciliation adds a brand-new external tool or escalates an existing sensor to `blocking`.

## Operation Checklists

### A. `migrate` (Replace Vendored Copies with `better-harness`)
1. Confirm target `better-harness` release tag or full commit SHA with the user.
2. **Docs & Bash gates**: replace vendored `scripts/check-docs.sh` / `scripts/check-bash.sh` with `.pre-commit-config.yaml` remote hooks (referencing `better-harness` `gates/*.sh`) and/or documented local CLI commands (verify offline/CI execution path).
3. **Python `better-env` SDK**: add `better-env @ git+https://github.com/StarryPurple/better-harness.git@<tag-or-sha>#subdirectory=sdks/python` to `pyproject.toml`, verify installation in each target virtualenv, replace the copied 700-line `src/<pkg>/env.py` with a thin re-export adapter (preserving existing `python -m <pkg>.env` CLI and public symbols), and verify shell launchers accept explicit interpreter paths before `exec`.
4. Run all remaining repo checks and tests; confirm zero regressions.

### B. `downgrade` (Reduce Ceremony)
1. Identify the specific over-scoped config (e.g., disabling unused `feature_empirical_records`, dropping noisy `Advanced` sensors from `blocking` to `advisory` or `off`, trimming `docs-check.conf` to minimal active docs).
2. Remove only the downgraded hook/config entries while keeping all durable docs and archives intact.
3. Re-run remaining gates to verify clean exit `0`.

### C. `offboard` (Cleanly Remove an Unneeded Pillar)
Execute a full reverse-wiring sweep before committing (e.g., offboarding `better-env` from a pure library):
1. **Verify zero live callers** (`grep`/AST check across `src/`, `scripts/`, `tests/`). Restore explicit CLI arguments where a wrapper previously fell back to `env.py`.
2. **Remove owned artifacts**: `env-contract.toml` / `.json`, `src/<pkg>/env.py`, `tests/test_env.py`.
3. **Clean all integration surfaces**:
   - Module boundary config (`tach.toml` / dependency lists)
   - `Makefile` / CI targets (`validate-contract`)
   - `.pre-commit-config.yaml` hook entry
   - `.secrets.baseline` (refresh if removed files were indexed)
   - `.gitignore` (remove pillar-specific ignores only if unused; preserve shared `.env*` / `!.env.example`)
   - `docs/architecture.md` and root `AGENTS.md` (remove dead contract link; add one-line explicit exclusion rationale so future `harness-audit` reports `EXPLICITLY_EXCLUDED`)
4. **Verify clean state**: run the repository's remaining checks (`check-docs`, formatter, linter, typechecker, boundary checker, full unit test suite) and confirm exit `0` with zero dangling references.
