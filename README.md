# devcraft

Language-agnostic engineering harness and provider-agnostic agent protocols—unifying `better-docs`, `better-codebase`, `better-env`, and extensible collaboration rules in one repository.

## Architecture Overview

| Surface | Location | Purpose |
| :--- | :--- | :--- |
| **Deterministic Gates** | `gates/` | Standalone CLI & `.pre-commit-hooks.yaml` script hooks: `check-docs.sh`, `check-bash.sh`, `check-env.sh` |
| **Specifications** | `docs/` | Canonical specs (`docs-spec.md`, `codebase-quality-model.md`, `env-contract-spec.md`, `coexistence.md`, `tooling-grill.md`) |
| **Language SDKs** | `sdks/python/` | Python 3.10+ `better-env` package (zero deps on 3.11+, `tomli` on 3.10; `#subdirectory=sdks/python`) |
| **Templates** | `templates/{docs,codebase,env}/` | Composable starter contracts and dotfiles grouped by pillar |
| **Agent Skills** | `skills/{docs,codebase,env,devcraft}/` | 13 pillar skills + `devcraft-audit` and `devcraft-reconcile` (flattened on install) |
| **Soft Protocols** | `protocols/` | Provider-agnostic human-reporting and cross-model collaboration standards (ready for `herdr` and multi-provider runners) |

## Quick Start

### 1. Install Skills & Shared Assets

```bash
./install.sh --all --claude --codex --protocols
# Or install specific pillars only:
./install.sh --only docs,codebase
```

Shared assets are synced to `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}` and selected skills are linked flat into `~/.agents/skills/` (plus `--claude` / `--codex` targets when requested).

### 2. Consume Static Gates via `prek` / `pre-commit`

```yaml
repos:
  - repo: https://github.com/StarryPurple/devcraft
    rev: <commit-sha>
    hooks:
      - id: docs-check
      - id: bash-check
      - id: env-validate
```

All three hooks run via `language: script` (`gates/check-docs.sh`, `gates/check-bash.sh`, `gates/check-env.sh`), keeping this repository root language-agnostic with zero root `pyproject.toml`. Every gate also runs directly as a standalone local CLI for offline or containerized CI.

### 3. Consume `better-env` in Python 3.10+ Repositories

```bash
pip install "better-env @ git+https://github.com/StarryPurple/devcraft.git@<commit-sha>#subdirectory=sdks/python"
```

## Verify This Repository

```bash
./scripts/check-repo.sh
```
