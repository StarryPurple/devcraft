# better-harness

Language-agnostic repository governance harness, Python `better-env` SDK, and provider-agnostic agent collaboration protocols—unifying `better-docs`, `better-codebase`, and `better-env` under a single lockstep release (`v0.2.0`).

## Architecture Overview

| Surface | Location | Purpose |
| :--- | :--- | :--- |
| **Deterministic Gates** | `gates/` | Standalone CLI & `.pre-commit-hooks.yaml` script hooks: `check-docs.sh`, `check-bash.sh`, `check-env.sh` |
| **Specifications** | `docs/` | Canonical specs (`docs-spec.md`, `codebase-quality-model.md`, `env-contract-spec.md`, `coexistence.md`, `tooling-grill.md`) |
| **Language SDKs** | `sdks/python/` | Zero-dependency Python 3.11+ `better-env` package (`#subdirectory=sdks/python`, lockstep version) |
| **Templates** | `templates/{docs,codebase,env}/` | Composable starter contracts and dotfiles grouped by pillar |
| **Agent Skills** | `skills/{docs,codebase,env,harness}/` | 13 pillar skills + `harness-audit` and `harness-reconcile` (flattened on install) |
| **Soft Protocols** | `protocols/` | Provider-agnostic human-reporting and cross-model collaboration standards (ready for `herdr` and multi-provider runners) |

## Quick Start

### 1. Install Skills & Shared Assets

```bash
./install.sh --all --claude --codex --protocols
# Or install specific pillars only:
./install.sh --only docs,codebase
```

Shared assets are synced to `${BETTER_HARNESS_HOME:-$HOME/.local/share/better-harness}` and selected skills are linked flat into `~/.agents/skills/` (plus `--claude` / `--codex` targets when requested).

### 2. Consume Static Gates via `prek` / `pre-commit`

```yaml
repos:
  - repo: https://github.com/StarryPurple/better-harness
    rev: v0.2.0
    hooks:
      - id: better-docs-check
      - id: better-bash-check
      - id: better-env-validate
```

All three hooks run via `language: script` (`gates/check-docs.sh`, `gates/check-bash.sh`, `gates/check-env.sh`), keeping this repository root language-agnostic with zero root `pyproject.toml`. Every gate also runs directly as a standalone local CLI for offline or containerized CI.

### 3. Consume `better-env` in Python 3.11+ Repositories

```bash
pip install "better-env @ git+https://github.com/StarryPurple/better-harness.git@v0.2.0#subdirectory=sdks/python"
```

## Verify This Repository

```bash
./scripts/check-repo.sh
```
