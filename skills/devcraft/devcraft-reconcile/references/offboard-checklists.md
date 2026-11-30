# Offboard Checklists (Per-Pillar & Full Detachment)

Use these reverse-wiring checklists when executing `devcraft-reconcile` in **`offboard`** mode. Never perform ad-hoc deletions—every pillar fans out across configs, hooks, docs, and ignore rules.

## Global Invariants

1. **Strip scaffolding only; never destroy durable assets.** Sealed `.agents/notes/archived/`, `.agents/records/`, `.agents/notes/concluded/`, active product docs, and completed structural code refactors are durable project assets.
2. **Never delete user-local secrets or external data.** Untracked `.env.local` files, personal credentials, local datasets, and external model caches are strictly out of bounds.
3. **Preserve historical honesty.** If a past migration note exists under `.agents/notes/implemented/` or `.agents/notes/archived/`, never erase or rewrite it—record a brief superseding note or index line pointing to the offboard commit.
4. **Leave intent explicit when keeping other pillars.** If the repo retains `AGENTS.md`, record a one-line exclusion reason so future `devcraft-audit` runs classify the removed pillar as `EXPLICITLY_EXCLUDED` rather than `UNCONFIGURED`.

---

## 1. Offboarding `better-env`

Use when a repository (e.g., a pure zero-dependency library) has no machine-local assets, cluster paths, or multi-collaborator secrets needing a contract.

1. **Confirm zero live callers**: search `src/`, `scripts/`, `tools/`, and `tests/` for imports or CLI invocations of the owning env module (`src/<pkg>/env.py`, `tools/env_contract.py`, `better_env`). Restore explicit CLI arguments or standard env-var reads where wrappers previously fell back to the resolver.
2. **Remove tracked env scaffolding**:
   - `env-contract.toml` or `env-contract.json`
   - Vendored owning module (`src/<pkg>/env.py`, `tools/env_contract.py`) and its unit tests (`tests/test_env.py`, `tools/test_env_contract.py`)
   - `better-env` dependency entry in `pyproject.toml` / lockfiles (if installed as SDK)
3. **Clean integration surfaces**:
   - Boundary config (`tach.toml`: remove env module and `depends_on` edges)
   - `Makefile` / CI (`validate-contract` target or step)
   - `.pre-commit-config.yaml` (`env-validate` / `validate-env-contract` hook)
   - `.secrets.baseline` (refresh if deleted files were indexed)
   - `.gitignore` (remove `.better-env/` only if no local profiles will be used; **preserve** shared secret ignores like `.env*`, `.env.local`, `!.env.example`)
   - `docs/architecture.md` and root `AGENTS.md` (remove dead `[env-contract.toml]` link; add one-line explicit exclusion rationale)
4. **Local machine boundary**: do **not** delete `.env.local` or external dataset paths. If an untracked `.better-env/` directory exists locally, inform the user they may remove it manually.
5. **Verify**: run remaining repo checks (`check-docs`, formatter, linter, typechecker, boundary checker, full unit tests) in a clean environment and confirm exit `0`.

---

## 2. Offboarding `better-docs`

Use when a repository no longer wants the `better-docs` gate, budgets, or note-lifecycle checks.

1. **Confirm disposition of `.agents/notes/` and `.agents/records/` with the user first**:
   - **Default (keep in place)**: retain existing `.agents/notes/` and `.agents/records/` directories read-only as plain Markdown history.
   - **Relocate (if user explicitly wants `.agents/` gone)**: move retained historical files with `git mv` into a plain user-chosen folder (e.g., `docs/archive/`) and never silently delete sealed originals or study records.
2. **Remove tracked docs-gate scaffolding**:
   - `docs-check.conf`
   - Vendored `scripts/check-docs.sh` (if present)
   - Copied `gates/optional/` configs (`lychee.toml`, `vale.ini`, `vale-styles/`) **only** if not actively used outside `better-docs`
   - Vendored steady-state doc skills under `.agents/skills/{doc-garden,doc-verify,prose-standard}` (only if vendored in-repo and no longer wanted)
3. **Clean integration surfaces**:
   - `.pre-commit-config.yaml` (`docs-check` / `check-docs` hook)
   - `Makefile` / CI (`docs-check` target or workflow step)
   - `docs/AGENTS.md` (remove gate-specific rules or remove file if it holds no surviving human documentation rules; **never** delete product docs, `README.md`, or `docs/architecture.md`)
   - Root `AGENTS.md` (remove `docs-check.conf` / `check-docs.sh` references; keep project operational/code rules and `CLAUDE.md` symlink unless user explicitly requests removing them; add explicit exclusion note if keeping other pillars)
   - `.gitignore` (keep `.agents/scratch/` if agents still use scratch)
4. **Verify**: run remaining repo checks (codebase linters/tests, `env-validate` if retained) and confirm zero dangling links to removed files.

---

## 3. Offboarding `better-codebase`

Use when a repository is switching to another native quality harness or dropping `better-codebase` gates.

1. **Preserve completed engineering work**: **never** revert Mikado structural refactors, formatting commits, `.git-blame-ignore-revs`, or real characterization/unit tests unless the user explicitly asks to revert code.
2. **Confirm which native tools stay vs. leave**: distinguish tools the team still wants natively (e.g., `ruff`, `pytest`, `rustfmt`) from `devcraft`-specific wrappers.
3. **Remove approved codebase-gate scaffolding**:
   - Vendored `scripts/check-bash.sh` (if present)
   - `tach.toml` (only if dropping module-boundary enforcement)
   - `.secrets.baseline` (only if dropping `detect-secrets`)
   - `.pre-commit-config.yaml` (`bash-check`, `tach-check`, `detect-secrets`, or other user-selected hooks; delete `.pre-commit-config.yaml` only if zero hooks remain)
   - `Makefile` / CI check targets for removed gates
   - `.editorconfig` / `.gitattributes` (keep by default; remove only if explicitly requested)
4. **Clean docs references**:
   - `docs/architecture.md` (keep live architectural facts; strip only removed `tach` / `codebase-gc` gate references, or remove file if empty)
   - Root `AGENTS.md` (remove commands/triggers for removed gates; add explicit exclusion note if keeping other pillars)
5. **Verify**: run remaining gates (`check-docs`, `env-validate` if retained) and the project's native test suite; confirm exit `0`.

---

## 4. Full Repository Offboard (Detaching All `devcraft` Pillars)

Execute strictly in **reverse dependency order** so removing an earlier pillar never breaks an active gate from a remaining pillar mid-cleanup:

1. **Phase 1 — `better-env`**: remove env callers, `env-contract.*`, `env.py`, SDK dep, and env hooks while `codebase` and `docs` checks can still catch dangling imports or links.
2. **Phase 2 — `better-codebase`**: remove codebase hooks (`bash-check`, `tach`, etc.), `Makefile`/CI targets, and `devcraft` references in `docs/architecture.md`.
3. **Phase 3 — `better-docs`**: remove `docs-check.conf`, `docs-check` hook/script, and doc-gate pointers in `AGENTS.md` / `docs/AGENTS.md` last (after all `AGENTS.md` and `docs/` edits from Phases 1–2 are complete), while preserving all durable docs and archives per Section 2.
4. **Phase 4 — Shared Surfaces & Local Cleanup Reminder**:
   - Remove `.pre-commit-config.yaml` only if no hooks remain; preserve any non-devcraft hooks.
   - Keep `.gitignore` safe (never strip `.env*`, `.env.local`, build outputs, or `__pycache__/`).
   - Run the repository's own native build/test command and `git status` to verify a clean state.
   - Remind the user of optional machine-local cleanup (not automated by repo offboard):
     - Delete untracked `.better-env/` if no longer needed (keep `.env.local` if still used).
     - To uninstall global `devcraft` skills/protocols on this machine, run `./install.sh --uninstall` from your `devcraft` checkout.
