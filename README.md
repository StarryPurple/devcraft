# devcraft

Language-agnostic engineering harness and provider-agnostic collaboration protocols—unifying repository governance (`docs`, `codebase`, `env`) with portable `collab` and `research` skills in one repository.

## Architecture Overview

| Surface | Location | Purpose |
| :--- | :--- | :--- |
| **Deterministic Gates** | `gates/` | Standalone CLI & `.pre-commit-hooks.yaml` script hooks: `check-docs.sh`, `check-bash.sh`, `check-env.sh`, `check-shadow-versions.sh` |
| **Specifications** | `docs/` | Canonical specs (`docs-spec.md`, `codebase-quality-model.md`, `env-contract-spec.md`, `coexistence.md`, `tooling-grill.md`) |
| **Language SDKs** | `sdks/python/` | Python 3.10+ `devcraft-env` package (zero deps on 3.11+, `tomli` on 3.10; `#subdirectory=sdks/python`) |
| **Templates** | `templates/` | Unified `.config/devcraft.toml` contract (`devcraft.toml.tmpl`) plus `docs/`, `codebase/`, `env/`, and `collab/` starters |
| **Agent Skills** | `skills/{docs,codebase,env,collab,research,devcraft}/` | 25 pillar skills + `devcraft-audit` and `devcraft-reconcile` (flattened on install) |
| **Soft Protocols** | `protocols/` | Expression invariants, **Human ↔ Agent** reporting/digests/reports (`communication/{expression-invariants,human-reporting,broadcast-digest,technical-report}.md`), and **Agent ↔ Agent** handoffs & counter-bias profiles (`collaboration/`) |

## Quick Start

### 1. Install Skills & Shared Assets

```bash
./install.sh --all --claude --codex --protocols
# Or install specific pillars only:
./install.sh --only docs,codebase
```

Shared assets are synced to `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}` and selected skills are linked flat into `~/.agents/skills/` (plus `--claude` / `--codex` targets when requested). Run `devcraft-worker-bind` once to calibrate untracked personal preferences in `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml`.

### 2. Consume Static Gates via `prek` / `pre-commit`

```yaml
repos:
  - repo: https://github.com/StarryPurple/devcraft
    rev: <commit-sha>
    hooks:
      - id: docs-check
      - id: bash-check
      - id: env-validate
      - id: shadow-versions-check
```

All four hooks run via `language: script` (`gates/check-docs.sh`, `gates/check-bash.sh`, `gates/check-env.sh`, `gates/check-shadow-versions.sh`), keeping this repository root language-agnostic with zero root `pyproject.toml`. Repository contracts live in `<repo>/.config/devcraft.toml`.

### 3. Consume `devcraft-env` in Python 3.10+ Repositories

```bash
pip install "devcraft-env @ git+https://github.com/StarryPurple/devcraft.git@<commit-sha>#subdirectory=sdks/python"
```

## Verify This Repository

```bash
./scripts/check-repo.sh
```
