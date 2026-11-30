---
name: harness-audit
description: "Read-only inventory of a repository's better-harness footprint (docs, codebase, env gates, vendored copies, SDK bindings, and external tools). Detects overuse, version drift, and unconfigured surfaces without modifying files. Use before onboarding, upgrading, downgrading, or offboarding any pillar."
---

# Harness Audit

Perform a strictly read-only audit of a repository's current governance wiring and report concrete evidence. Never edit files, install packages, or infer opt-out intent from missing configuration.

## Shared Asset Anchor

Resolve shared `better-harness` assets from `${BETTER_HARNESS_HOME:-$HOME/.local/share/better-harness}` (or the checkout root when running inside `better-harness`). Read `$BETTER_HARNESS_HOME/docs/tooling-grill.md` for tool category semantics (`Core`, `Hook Runners`, `Standard Ecosystem`, `Advanced / Optional`).

## Procedure

1. **Inventory repository shape (read-only)**:
   - Measure tracked source files by language, executable scripts, Markdown document count and largest handoff/log files, and hardcoded machine-specific path literals (e.g. `/mnt/`, `/home/`, `/Users/`) in active code/scripts.
   - Check whether the repository is a standalone library, an application/experiment repo, or a multi-repo submodule superproject (`.gitmodules`).

2. **Inventory active wiring**:
   - **Docs pillar**: `docs-check.conf`, `docs/AGENTS.md`, root `AGENTS.md` / `CLAUDE.md`, `.agents/notes/`, vendored `scripts/check-docs.sh` (and its SHA-256), or remote `.pre-commit-config.yaml` hook.
   - **Codebase pillar**: native linter/formatter/type/boundary configs (`pyproject.toml`, `tach.toml`, `rustfmt.toml`, etc.), `.pre-commit-config.yaml`, vendored `scripts/check-bash.sh`, `Makefile` / CI check targets.
   - **Env pillar**: `env-contract.toml` / `env-contract.json`, vendored owning resolver (`src/*/env.py`, `tools/env_contract.py`) vs. installed `better-env` SDK, `.gitignore` hygiene (`.better-env/`, `.env.local`, `!.env.example`), and actual call sites importing or invoking it.

3. **Classify each pillar and optional tool with evidence**:
   - `CONFIGURED`: active config/hook/dependency found (report exact file paths and pinned version/SHA if vendored or pinned).
   - `EXPLICITLY_EXCLUDED`: deliberate skip rationale recorded in repo `AGENTS.md`.
   - `UNCONFIGURED`: neither configured nor explicitly excluded (**intent unknown**; do not report as `off`).

4. **Flag concrete smells (advisory only)**:
   - **Overuse candidate**: e.g., a pure zero-dependency library with 0 local path literals carrying a full `env-contract.toml` + vendored resolver, or a <5-doc repo carrying full archive-seal ceremony.
   - **Copy-paste drift**: vendored `check-docs.sh`, `check-bash.sh`, or copied 700-line `env.py` that can migrate to versioned `better-harness` hooks/SDK.
   - **Partial coverage mismatch**: e.g., `pyright` configured on <25% of subpackages while docs claim full type coverage.
   - **Bootstrap hazard**: shell launchers invoking system `python3` to locate a Python 3.11+ interpreter via a `tomllib`-dependent resolver.

## Output Format

Emit a concise table (`Pillar / Tool | Status | Evidence | Observation`) followed by up to 3 recommended next actions (`keep`, `migrate`, `downgrade`, `offboard`, or `run *-init`). Stop after reporting; hand execution to `harness-reconcile` or a pillar skill only after user confirmation.
