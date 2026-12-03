# Offboard Checklists (Per-Pillar & Full Detachment)

Use these reverse-wiring checklists when executing `devcraft-reconcile` in **`offboard`** mode. Never perform ad-hoc deletions—every pillar fans out across configs, hooks, docs, and ignore rules.

## Global Invariants

1. **Strip scaffolding only; never destroy durable assets.** Sealed `.agents/notes/archived/`, `.agents/records/`, `.agents/notes/concluded/`, active product docs, and completed structural code refactors are durable project assets.
2. **Never delete user-local secrets, external data, or worker profiles.** Untracked `.env.local` files, personal credentials, local datasets, external model caches, and `~/.config/devcraft/worker.toml` are strictly out of bounds.
3. **Preserve historical honesty.** If a past note exists under `.agents/notes/implemented/` or `.agents/notes/archived/`, never erase or rewrite it—record a brief superseding note or index line pointing to the offboard commit.
4. **Leave intent explicit when keeping other pillars.** If the repo retains `AGENTS.md`, record a one-line exclusion reason so future `devcraft-audit` runs classify the removed pillar as `EXPLICITLY_EXCLUDED` rather than `UNCONFIGURED`.

---

## 1. Offboarding `env`

Use when a repository (e.g., a pure zero-dependency library) has no machine-local assets, cluster paths, or multi-collaborator secrets needing a contract.

1. **Confirm zero live callers**: search `src/`, `scripts/`, `tools/`, and `tests/` for imports or CLI invocations of the owning env module (`src/<pkg>/env.py`, `devcraft_env`). Restore explicit CLI arguments or standard env-var reads where wrappers previously called the resolver.
2. **Remove tracked `env` scaffolding (preserving `[docs]` if present)**:
   - Remove the `[env]` table (including `[env.consumer]` and `[env.resources.*]`) from `.config/devcraft.toml` (or `.json`). Delete `.config/devcraft.toml` **only** if no `[docs]` table remains in the file.
   - Remove the owning env adapter (`src/<pkg>/env.py`) and its unit tests (`tests/test_env.py`), plus `devcraft-env` in `pyproject.toml` / lockfiles if installed as an SDK.
3. **Clean integration surfaces**:
   - Boundary config (`tach.toml`: remove env module and `depends_on` edges)
   - `Makefile` / CI (`validate-contract` target or step)
   - `.pre-commit-config.yaml` (`env-validate` hook)
   - `.secrets.baseline` (refresh if deleted files were indexed)
   - `.gitignore` (remove `.devcraft/` only if no local profiles will be used; **preserve** shared secret ignores like `.env*`, `.env.local`, `!.env.example`)
   - `docs/architecture.md` and root `AGENTS.md` (remove `[env]` contract/doctor pointers; keep `.config/devcraft.toml` link if `[docs]` remains; add one-line explicit exclusion rationale)
4. **Local machine boundary**: do **not** delete `.env.local` or external dataset paths. If an untracked `.devcraft/` directory exists locally, inform the user they may remove it manually.
5. **Verify**: run remaining repo checks (`check-docs` if retained, formatter, linter, typechecker, boundary checker, full unit tests) and confirm exit `0`.

---

## 2. Offboarding `docs`

Use when a repository no longer wants the `docs` gate, budgets, or note-lifecycle checks.

1. **Confirm disposition of `.agents/notes/` and `.agents/records/` with the user first**:
   - **Default (keep in place)**: retain existing `.agents/notes/` and `.agents/records/` directories read-only as plain Markdown history.
   - **Relocate (if user explicitly wants `.agents/` gone)**: move retained historical files with `git mv` into a user-chosen folder (e.g., `docs/archive/`) and never silently delete sealed originals or study records.
2. **Remove tracked `docs` scaffolding (preserving `[env]` if present)**:
   - Remove the `[docs]` table (including `[docs.features]` and `[docs.budgets]`) from `.config/devcraft.toml` (or `.json`). Delete `.config/devcraft.toml` **only** if no `[env]` table remains in the file.
   - Remove vendored `scripts/check-docs.sh` (if present), copied `gates/optional/` configs (`lychee.toml`, `vale.ini`, `vale-styles/`) if unused outside `docs`, and vendored `.agents/skills/{doc-garden,doc-verify,prose-standard}` if no longer wanted.
3. **Clean integration surfaces**:
   - `.pre-commit-config.yaml` (`docs-check` hook)
   - `Makefile` / CI (`docs-check` target or workflow step)
   - `docs/AGENTS.md` (remove gate-specific rules or remove file if empty; **never** delete product docs, `README.md`, or `docs/architecture.md`)
   - Root `AGENTS.md` (remove `check-docs.sh` / `docs/AGENTS.md` gate pointers; keep `.config/devcraft.toml` link if `[env]` remains; add explicit exclusion note if keeping other pillars)
   - `.gitignore` (keep `.agents/scratch/` if agents still use scratch)
4. **Verify**: run remaining repo checks (codebase linters/tests, `env-validate` if `[env]` was retained) and confirm zero dangling links.

---

## 3. Offboarding `codebase`

Use when a repository is switching to another quality harness or dropping `codebase` gates.

1. **Preserve completed engineering work**: **never** revert Mikado structural refactors, formatting commits, `.git-blame-ignore-revs`, or characterization/unit tests unless explicitly requested.
2. **Confirm which native tools stay vs. leave**: distinguish native tools the team still wants (`ruff`, `pytest`, `rustfmt`) from `devcraft`-specific wrappers.
3. **Remove approved codebase-gate scaffolding**:
   - Vendored `scripts/check-bash.sh` (if present), `tach.toml` (if dropping module-boundary checks), `.secrets.baseline` (if dropping `detect-secrets`), selected hooks in `.pre-commit-config.yaml`, and `Makefile` / CI targets for removed gates.
4. **Clean docs references**:
   - `docs/architecture.md` (keep live architectural facts; strip only removed gate references)
   - Root `AGENTS.md` (remove commands/triggers for removed gates; add explicit exclusion note if keeping other pillars)
5. **Verify**: run remaining gates (`check-docs`, `env-validate` if retained) and the project's native test suite; confirm exit `0`.

---

## 4. Full Repository Offboard (Detaching All `devcraft` Repository Pillars)

Execute strictly in **reverse dependency order** so removing an earlier pillar never breaks an active gate from a remaining pillar mid-cleanup:

1. **Phase 1 — `env`**: remove env callers, `[env]` from `.config/devcraft.toml`, `env.py`, `devcraft-env` dependency, and `env-validate` hooks while `codebase` and `docs` checks still catch dangling imports or links.
2. **Phase 2 — `codebase`**: remove codebase hooks (`bash-check`, `tach`, etc.), `Makefile`/CI targets, and `devcraft` gate references in `docs/architecture.md`.
3. **Phase 3 — `docs`**: remove `.config/devcraft.toml` (now empty of both `[env]` and `[docs]`), `.config/` if empty, `docs-check` hook/script, and doc-gate pointers in `AGENTS.md` / `docs/AGENTS.md` last, preserving all durable docs and archives per Section 2.
4. **Phase 4 — Shared Surfaces & Local Cleanup Reminder**:
   - Remove `.pre-commit-config.yaml` only if zero hooks remain; preserve non-devcraft hooks.
   - Keep `.gitignore` safe (never strip `.env*`, `.env.local`, build outputs, or `__pycache__/`).
   - Run the repository's native build/test command and `git status` to verify a clean state.
   - Remind the user of optional machine-local cleanup (not automated by repo offboard):
     - Delete untracked `.devcraft/` in this repo if no longer needed (keep `.env.local` if still used).
     - Worker-local preferences in `~/.config/devcraft/worker.toml` remain intact across repositories; to unbind client blocks or uninstall global `devcraft` links on this machine, run `devcraft-worker-bind` (`unbind`) or `./install.sh --uninstall`.
