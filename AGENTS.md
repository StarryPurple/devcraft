# AGENTS.md

`devcraft` is a language-agnostic monorepo unifying repository governance (`docs`, `codebase`, `env`) with portable workflow skills (`collab`, `research`) and `protocols/`.

## Repository Rules

1. **Keep the repository root language-agnostic**: never add a root `pyproject.toml`; keep the Python `devcraft-env` package strictly self-contained under `sdks/python/`.
2. **Preserve dual-entry gates**: every hook in `.pre-commit-hooks.yaml` must also work directly as a standalone local CLI (`gates/check-docs.sh`, `gates/check-bash.sh`, `gates/check-env.sh`, `gates/check-shadow-versions.sh`).
3. **Zero relative parent-climbing in skills**: `skills/{docs,codebase,env,collab,research,devcraft}/<name>/SKILL.md` is flattened on install—keep private references under `./references/` and reference shared assets via `$DEVCRAFT_HOME/...`.
4. **Soft protocols never override repo rules**: `protocols/` and `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml` stay strictly worker-local; target repositories own hard constraints in their own `AGENTS.md` and `.config/devcraft.toml`.
5. **Pin by commit SHA**: downstream repos should pin a concrete commit SHA until formal versioned releases are adopted.

## Documentation & Verification

- Repository contract: [.config/devcraft.toml](.config/devcraft.toml)
- Documentation tiers and budgets: [docs/AGENTS.md](docs/AGENTS.md)
- Pre-install tooling grill standard: [docs/tooling-grill.md](docs/tooling-grill.md)
- Pillar coexistence contract: [docs/coexistence.md](docs/coexistence.md)
- Soft protocols and expression invariants: [protocols/README.md](protocols/README.md)
- Full verification command: `./scripts/check-repo.sh`
- Docs gate only: `./gates/check-docs.sh --list-budgets`
