# Code Consumption Patterns

`env-init` grills the user on how repository code consumes resolved local resources rather than imposing one mandatory framework. Every chosen pattern must preserve two invariants:

1. **Single owning boundary**: application modules read resources through one documented owner rather than scattering raw `os.environ` calls or hardcoded paths.
2. **Exact doctor parity**: runtime code and `env-doctor` evaluate the same contract, selected profile, dotenv parser, and path-resolution rules.

## Pattern A — Thin owning module (recommended default)

Best for Python, TypeScript, Go, or Rust repositories without an existing config framework.

- **How it works**: on Python 3.10+, install `devcraft-env` (`#subdirectory=sdks/python`) with a thin re-export adapter (`src/<pkg>/env.py`), or start additively from `$DEVCRAFT_HOME/templates/env/minimal-resolver-example.py` (or a language-native equivalent in TypeScript/Go/Rust/Bash) tailored to the repository's pinned runtime version, linter rules, and active contract features (failing closed on unsupported strategies or fields).
- **Dotenv parity**: if `dotenv` bindings are enabled, use a single data-only dotenv parser (never shell `source`); omit dotenv parsing if unused and reject `strategy = "dotenv"` explicitly.
- **Headless / SLURM parity**: expose a CLI doctor entrypoint from the same module (e.g., `python -m <pkg>.env doctor`) runnable at the top of `sbatch` jobs and container entrypoints.

## Pattern B — Existing framework overlay (Hydra, Kedro, `pydantic-settings`)

Best for brownfield research repositories already structured around Hydra, Kedro, or Pydantic settings.

- **Hydra / OmegaConf**: keep `.config/devcraft.toml` (`[env]`) as the canonical resource contract; generate or verify the gitignored `conf/local/` override or OmegaConf resolver hook from the active `.devcraft/profiles/<name>.toml` so training entrypoints consume `${env_resource:...}` or `paths.*` through Hydra without duplicating secret values into committed configs.
- **Kedro**: bind `conf/local/catalog.yml` and `conf/local/credentials.yml` from the local profile while keeping `conf/base/` free of machine paths and secrets.
- **`pydantic-settings`**: back the single `Settings` owner with the profile resolver so `ambient`, `dotenv`, and `local-path` strategies follow identical precedence in runtime and `env-doctor`.

## Pattern C — Process wrapper / shell runner (`direnv`, `mise`, or batch wrapper)

Best for polyglot repositories, shell pipelines, or compiled binaries that only accept environment variables or CLI flags.

- **How it works**: a thin runner invokes the single resolver, exports only the contract's `consumer_key` variables into the child process environment in memory (never printing values to stdout/stderr or passing secrets as CLI arguments), and execs the workload command.
- **Existing `direnv` / `mise`**: preserve existing `.envrc` or `mise.toml`; avoid clobbering user-managed global exports.
- **Limitation**: if application code reads arbitrary undocumented env vars outside `.config/devcraft.toml` `[env]`, `env-doctor` cannot validate them—pair with a single config owner or documented `consumer_key` contract.

## Pattern D — Opt-in workspace symlinks (legacy fixed-path consumers)

Best for brownfield repos or third-party evaluation scripts that hardcode relative paths (`./data/eval` or `./checkpoints/base`) and cannot be refactored immediately.

- **How it works**: declare `symlink_path` on `file` or `directory` resources in `.config/devcraft.toml` (`[env.resources.<id>]`), add every `symlink_path` to `.gitignore`, and let `env-bind` create/update the symlink pointing to the resolved `local-path`.
- **Mandatory guardrails**:
  - Opt-in only; document POSIX / Windows Developer Mode caveat clearly.
  - Reject any `symlink_path` that escapes the repository root, overwrites a tracked regular file, or enters immutable archive/evidence directories (`.agents/notes/` or `.agents/records/`).
  - Never use symlinks for secret-bearing files.
