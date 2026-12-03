---
name: devcraft-audit
description: "Read-only inventory of a repository's devcraft footprint (docs, codebase, and env contracts, SDK bindings, hooks, and external tools). Detects overuse, version drift, and unconfigured surfaces without modifying files. Use before onboarding, upgrading, downgrading, or offboarding any repository pillar."
---

# Devcraft Audit

Perform a strictly read-only audit of a repository's shared governance wiring and report concrete evidence. Never edit files, install packages, inspect worker-local `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml` state, or infer opt-out intent from missing configuration.

## Shared Asset Anchor

Resolve shared `devcraft` assets from `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}` (or the checkout root when running inside `devcraft`). Read `$DEVCRAFT_HOME/docs/tooling-grill.md` for tool category semantics (`Core`, `Hook Runners`, `Standard Ecosystem`, `Advanced / Optional`).

## Procedure

1. **Inventory repository shape (read-only)**:
   - Measure tracked source files by language, executable scripts, Markdown document count, and hardcoded machine-specific path literals (`/mnt/`, `/home/`, `/Users/`) in active code/scripts.
   - Check whether the repository is a standalone library, an application/experiment repo, or a multi-repo submodule superproject (`.gitmodules`).

2. **Inventory active repository wiring**:
   - **Docs pillar**: `[docs]` table in `.config/devcraft.toml` (or `.json`), `docs/AGENTS.md`, root `AGENTS.md` / `CLAUDE.md`, `.agents/notes/`, and `docs-check` hook/CLI wiring.
   - **Codebase pillar**: native linter/formatter/type/boundary configs (`pyproject.toml`, `tach.toml`, `rustfmt.toml`, etc.), `.pre-commit-config.yaml` / `lefthook.yml`, `bash-check` hook, and `Makefile` / CI check targets.
   - **Env pillar**: `[env]` table in `.config/devcraft.toml` (or `.json`), owning resolver (`src/*/env.py`) or `devcraft-env` SDK dependency, `.gitignore` hygiene (`.devcraft/`, `.env.local`, `!.env.example`), and call sites importing or invoking it.

3. **Classify each repository pillar and optional tool with evidence**:
   - `CONFIGURED`: active config/hook/dependency found (report exact file paths and pinned commit SHA/version).
   - `EXPLICITLY_EXCLUDED`: deliberate skip rationale recorded in repo `AGENTS.md`.
   - `UNCONFIGURED`: neither configured nor explicitly excluded (**intent unknown**; do not report as `off`).

4. **Flag concrete smells (advisory only)**:
   - **Overuse candidate**: e.g., a pure zero-dependency library with 0 local path literals carrying a full `[env]` contract, or a `<5`-doc repo carrying archive-seal ceremony.
   - **Partial coverage mismatch**: e.g., `pyright` configured on `<25%` of subpackages while docs claim full type coverage.
   - **Bootstrap hazard**: shell launchers invoking system `python3` to locate a target virtualenv interpreter after importing a virtualenv-dependent resolver.

## Output Format

Emit a concise table (`Pillar / Tool | Status | Evidence | Observation`) followed by up to 3 recommended next actions (`keep`, `downgrade`, `offboard`, or `run *-init / doc-bootstrap`). Stop after reporting; hand execution to `devcraft-reconcile` or a pillar skill only after user confirmation.
