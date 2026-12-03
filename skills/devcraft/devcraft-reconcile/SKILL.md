---
name: devcraft-reconcile
description: "Safely downgrade or offboard devcraft repository pillars (docs, codebase, env, or full detachment) without leaving broken hooks, dead imports, or destroyed historical assets. Replaces ad-hoc manual deletion with audited reverse-wiring checklists. Use after devcraft-audit identifies overuse or needed pillar removal."
---

# Devcraft Reconcile

Reconcile a repository's shared governance wiring to an explicitly user-approved target state across two operations: **`downgrade`** (reduce ceremony while keeping core protection) and **`offboard`** (cleanly remove one repository pillar or detach `devcraft` completely). Worker-local `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml` state is never modified by repository reconciliation.

Read [references/offboard-checklists.md](references/offboard-checklists.md) before executing any pillar or full-repository `offboard`.

## Non-Negotiable Safety Invariants

1. **Strip scaffolding only; never destroy durable assets.**
   - **Safe to remove/trim**: unused hook entries, unused `Makefile` targets, vendored gate copies, the removed pillar's section (`[docs]` or `[env]`) in `.config/devcraft.toml` (deleting `.config/devcraft.toml` only when neither `[docs]` nor `[env]` remains), and zero-caller `env.py` wrappers.
   - **Never delete or revert**: sealed `.agents/notes/archived/` historical originals, `.agents/records/` empirical records, `.agents/notes/concluded/` findings, active product docs, or completed structural code refactors.
2. **Never delete local secrets or data**: repo offboarding never removes untracked `.env.local` files, personal credentials, external datasets, or `~/.config/devcraft/worker.toml`; only print a reminder for optional manual cleanup of untracked `.devcraft/`.
3. **Preserve historical honesty**: when offboarding a pillar, never erase or silently rewrite its past `implemented/` or `archived/` notes; mark supersession in a short note or active index pointing to the removal commit.
4. **Zero silent tool activation**: never auto-enable `UNCONFIGURED` tools during reconciliation. Only run `$DEVCRAFT_HOME/docs/tooling-grill.md` if adding a new external tool or escalating an existing sensor to `blocking`.

## Operation Checklists

### A. `downgrade` (Reduce Ceremony)
1. Identify the specific over-scoped config (e.g., disabling `features.empirical_records`, dropping noisy `Advanced` sensors from `blocking` to `advisory` or `off`, or trimming `[docs.budgets]` to core navigation files).
2. Remove only the downgraded hook/config entries while keeping all durable docs and archives intact.
3. Re-run remaining gates to verify clean exit `0`.

### B. `offboard` (Detach `env`, `docs`, `codebase`, or Full Repository `devcraft`)
1. Confirm the exact offboard scope with the user (`env`, `docs`, `codebase`, or `full`) and confirm disposition of durable directories (`.agents/notes/`, `docs/architecture.md`, `AGENTS.md`).
2. Execute the matching reverse-wiring checklist in [references/offboard-checklists.md](references/offboard-checklists.md):
   - Single pillar: Section 1 (`env`), Section 2 (`docs`), or Section 3 (`codebase`).
   - Full repository detachment: Section 4 (strictly in order: `env` -> `codebase` -> `docs` -> shared surfaces & local cleanup reminder).
3. Verify clean exit `0` across all remaining gates and the repository's native test suite with zero dangling references.
