# AGENTS.md

`better-harness` is a language-agnostic monorepo unifying `better-docs`, `better-codebase`, `better-env`, and provider-agnostic `protocols/` under lockstep versioning.

## Repository Rules

1. **Keep the repository root language-agnostic**: never add a root `pyproject.toml`; keep the Python `better-env` package strictly self-contained under `sdks/python/`.
2. **Preserve dual-entry gates**: every hook in `.pre-commit-hooks.yaml` must also work directly as a standalone local CLI (`gates/check-docs.sh`, `gates/check-bash.sh`, `gates/check-env.sh`).
3. **Zero relative parent-climbing in skills**: `skills/{docs,codebase,env,harness}/<name>/SKILL.md` is flattened on install—keep private references under `./references/` and reference shared assets via `$BETTER_HARNESS_HOME/...`.
4. **Soft protocols never override repo rules**: files under `protocols/` are personal/optional guidance; target repositories own hard constraints in their own `AGENTS.md`.
5. **Immutable release discipline**: keep `sdks/python/pyproject.toml` and `docs-check.conf` aligned with release tags; never retag an already published version.

## Documentation & Verification

- Documentation tiers and budgets: [docs/AGENTS.md](docs/AGENTS.md)
- Pre-install tooling grill standard: [docs/tooling-grill.md](docs/tooling-grill.md)
- Three-way coexistence contract: [docs/coexistence.md](docs/coexistence.md)
- Full verification command: `./scripts/check-repo.sh`
- Docs gate only: `./gates/check-docs.sh --list-budgets`
