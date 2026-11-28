# better-env

Portable local-resource governance for collaborative AI-assisted and research repositories: four cross-agent skills, a versioned contract and two-phase resolution spec, reusable templates, and a zero-dependency Python 3.11+ reference resolver and doctor.

## What this repo ships

- **`skills/`**: Four portable Agent Skills (`.agents/skills/` standard) separated by write authority:
  - `env-init`: Inception, Greenfield, or Brownfield audit and conditional grill (including code consumption surface); writes `env-contract.toml` and additive repo wiring (or a read-only brownfield migration plan for `env-evolve`).
  - `env-bind`: Per-collaborator interactive onboarding and explicit staging (ambient env, `.env` files, local or mounted paths, HTTPS mirror downloads, SSH `rsync`/`sshfs`, or user-approved local tools) writing pure gitignored local profiles under `.better-env/profiles/`.
  - `env-doctor`: Read-only pre-flight check sharing exact resolver semantics with runtime code; runnable on laptops, SLURM compute allocations, and containers with status-only output (zero secret values).
  - `env-evolve`: Approved shared contract additions, retirements, and brownfield migration of scattered environment reads and hardcoded paths onto the project's single owning consumption surface.
- **`docs/`**: Canonical resource contract and two-phase specification ([docs/contract-spec.md](docs/contract-spec.md)), three-way coexistence contract with `better-docs` and `better-codebase` ([docs/coexistence.md](docs/coexistence.md)), and documentation rules ([docs/AGENTS.md](docs/AGENTS.md)).
- **`templates/`**: Starter `env-contract.toml.tmpl`, `local-profile.toml.tmpl`, and additive `.gitignore` snippet.
- **`reference/python/`**: Zero-dependency Python 3.11+ reference resolver and CLI doctor (`better_env.py`, with JSON parity fallback) plus conformance and install-order coexistence tests (`test_better_env.py`).

## Quick start

1. **Clone once to a machine-local directory** (HTTPS or SSH):

```sh
# HTTPS
git clone https://github.com/StarryPurple/better-env.git "$HOME/.local/share/better-env"

# or SSH
git clone git@github.com:StarryPurple/better-env.git "$HOME/.local/share/better-env"
```

2. **Link the four skills globally**, then open a new agent session:

```sh
KIT="$HOME/.local/share/better-env"
mkdir -p "$HOME/.agents/skills"
for s in env-init env-bind env-doctor env-evolve; do
  ln -sfn "$KIT/skills/$s" "$HOME/.agents/skills/$s"
done
```

3. **Use inside a target repository**:
   - **Repo maintainer**: run `env-init`, declare required local-only resources, and answer the conditional grill on code consumption style and execution targets (local, SLURM, containers).
   - **Each collaborator (on every machine/cluster)**: run `env-bind` to map each contract resource using that machine's strategy (ambient env, `.env`, local or `/mnt` path, explicit HTTPS mirror cache, or SSH `rsync` staging) into a named gitignored profile under `.better-env/profiles/`.
   - **Before any run (interactive or `sbatch`)**: run `env-doctor` or the repo's headless doctor command inside the target execution context.
   - **When resources change**: run `env-evolve` to update `env-contract.toml` or execute an approved brownfield migration.

## Verify this repo

Run from the repository root:

```sh
./scripts/check-repo.sh
```

## Uninstall

```sh
for s in env-init env-bind env-doctor env-evolve; do
  rm -f "$HOME/.agents/skills/$s"
done
rm -rf "$HOME/.local/share/better-env"
```

Target repositories store `env-contract.toml` and their chosen consumption code natively; uninstalling the kit leaves target repositories working standalone with zero runtime dependency on this repo.

## Layout

```text
better-env/
├── AGENTS.md                 # Standing orders (CLAUDE.md symlinks here)
├── docs-check.conf           # better-docs gate configuration
├── docs/
│   ├── AGENTS.md             # Documentation tiers, writing rules, budgets
│   ├── contract-spec.md      # Shared contract, local profiles, two-phase resolver spec
│   └── coexistence.md        # Three-way compatibility with better-docs and better-codebase
├── skills/                   # Portable Agent Skills (env-init, env-bind, env-doctor, env-evolve)
├── templates/                # Starter contract, local profile, and gitignore snippet
├── reference/python/         # Stdlib Python 3.11+ resolver/doctor and conformance suite
├── scripts/                  # check-repo.sh and standalone check-docs.sh
└── .agents/notes/            # Durable architecture and process decision records
```
