---
name: env-init
description: "Audit a repository for local-only secrets, environment variables, and large assets, evaluate whether local-resource governance adds value (or recommend skipping), run a conditional discovery grill, and scaffold .config/devcraft.toml [env] plus a minimal, language- and runtime-version-adapted owning consumer and invariant tests. Use for repos with machine-local assets, cluster/SLURM paths, or multi-collaborator secrets; skip for pure libraries or simple 1-2 env-var apps."
---

# Initialize Local-Resource Governance (`env-init`)

Declare what local-only resources a repository requires without committing secrets, private hostnames, or machine-specific paths—and wire one deterministic consumption surface matched to the repository's ecosystem and workload targets.

Read [references/grill-protocol.md](references/grill-protocol.md) for the interactive discovery sequence and [references/consumption-patterns.md](references/consumption-patterns.md) for ecosystem-native consumer integration patterns.

## Mode detection

Classify the target root before proposing changes:

1. **Inception (empty directory or rough plan only)**:
   - Do not fail inspection on a missing `.git` directory or empty folder. Offer `git init` if absent.
   - Scaffold `.config/devcraft.toml` (`[env]`, only for resources the user explicitly declares now), additive `.gitignore` entries, and minimal `AGENTS.md` pointer. Never invent speculative resources or unused loader frameworks.
2. **Greenfield (converged architecture plan, little or no code)**:
   - Write `.config/devcraft.toml` (`[env]`), wire the grilled single owning consumer surface, and optionally add a standalone headless doctor script for local and batch runs.
3. **Brownfield (existing source code with scattered env reads, hardcoded local paths, or legacy `.env` conventions)**:
   - Run **read-only first**. Make zero edits to source code, `.gitignore`, or `AGENTS.md` during `env-init`.
   - Inventory existing resource references, config owners, and hygiene gaps, then output a reviewable migration plan for `env-evolve` and stop for approval.

## Workflow

### 1. Read-only inspection

Inspect the target repository without mutating files or reading raw secret values:

1. **Git, ignore, and submodule state**: check `git rev-parse --is-inside-work-tree`, `git status --short`, `HEAD` SHA, `.gitignore`, `.gitmodules`, and Git index gitlinks (`git ls-files --stage` mode `160000`). Treat every gitlink as **default-closed**; never descend into submodules during scans.
2. **Existing resource and config inventory**:
   - Locate `.env*` files by **filename and tracking status only** (`git ls-files`, `git check-ignore`); never `cat` secret-bearing `.env` files into context. Inspect tracked templates such as `.env.example` for key names only.
   - Scan source files (excluding `vendor/`, `third_party/`, `node_modules/`, build outputs, fixtures, and submodules) for scattered environment reads (`os.environ`, `os.getenv`, `process.env`, `std::env`) and likely hardcoded machine paths (`/home/`, `/Users/`, `/mnt/`, `/scratch/`, `/gpfs/`).
   - Detect existing config/resource owners (`Hydra`, `Kedro`, `pydantic-settings`, `direnv`, `mise.toml`, existing `config.py`/`settings.ts`).
3. **Host-repo context**: detect existing check/test entrypoints (`Makefile`, `justfile`, `package.json`, `AGENTS.md`), `.config/devcraft.toml` (if `[docs]` is already present), target language(s) and pinned runtime versions, and existing linter/formatter/typechecker rules.

### 1b. Step 0 — Applicability gate (Apply vs. Skip)

Before grilling or scaffolding, evaluate whether adding `devcraft` env governance adds net value over existing repo conventions:

- **Recommend `Skip`**: if the repository is a pure library, CLI tool, or docs repo with zero local-only assets or secrets, a one-off local script, or a simple app where 1–2 standard env vars in `.env.example` already suffice. State the reason clearly and **stop without writing files** unless the user explicitly chooses to proceed.
- **Offboard**: if the `env` pillar is already installed on a repository that no longer needs it, route to `devcraft-reconcile` (`offboard`) rather than deleting files ad hoc.
- **Recommend `Apply`**: propose a concrete default contract and minimal native consumer tailored to the repo's language, runtime version, and active resources.

### 2. Conditional discovery grill

Follow [references/grill-protocol.md](references/grill-protocol.md):

1. **Resource inventory**: confirm each logical resource ID, `type` (`string | file | directory`), `required`, `sensitive`, optional `role` (`secret | env | model | dataset | asset | config`), bounded validation (`markers`, optional `sha256`), and optional non-sensitive public provenance (`upstream`, `revision`, short description). Reject private hostnames, URL credentials, internal IPs, and personal paths from `.config/devcraft.toml`.
2. **Code consumption surface & language tailoring (always grilled)**: confirm how code consumes resolved resources using [references/consumption-patterns.md](references/consumption-patterns.md)—reusing an existing owning module (`Hydra`, `Kedro`, `pydantic-settings`, app settings module) whenever its precedence matches the contract, installing `devcraft-env` (`#subdirectory=sdks/python`) on Python 3.10+, or building a minimal native owning module starting from `$DEVCRAFT_HOME/templates/env/minimal-resolver-example.py`.
3. **Workload execution targets**: confirm where code runs (laptop, shared NFS lab server, SLURM `sbatch`/`srun`, Docker/Apptainer containers) and expose a headless CLI doctor entrypoint from the same owning module.
4. **Static checks and vendoring**: confirm optional static contract/ignore hygiene checks (separate explicit approval before editing any local hook runner or CI workflow; never wire machine-local `env-doctor` into generic pre-commit or CI). Confirm global vs. opt-in verbatim vendoring of `env-bind` and `env-doctor` only (never vendor `env-init` or `env-evolve`).

### 3. Apply or output plan (write boundary by mode)

- **Inception / Greenfield (write and verify)**:
  1. Write or additively update `.config/devcraft.toml` (`[env]` table; or `.config/devcraft.json` if the stack lacks a TOML parser; preserve `[docs]` if already present). Never name the committed contract `.env*`.
  2. Update `.gitignore` idempotently to ignore `.devcraft/` and `.env.local` (plus any approved workspace symlink paths), preserving existing ignore rules and negations (`!.env*.example`); verify with `git check-ignore` and `git ls-files`.
  3. Wire the approved minimal owning consumption surface and repo-native unit tests covering the behavioral test vectors in `$DEVCRAFT_HOME/docs/env-contract-spec.md`.
  4. If the user opted into verbatim vendoring of steady-state skills (`env-bind`, `env-doctor`), copy each complete skill directory (`SKILL.md` plus `references/`) verbatim into `.agents/skills/`.
  5. Update canonical `AGENTS.md` (never `CLAUDE.md`) via an **idempotent scoped update** (1–3 lines) linking `[.config/devcraft.toml](.config/devcraft.toml)` (or `.json`), stating the headless doctor command, and noting `env-bind` / `env-doctor`. Cite gitignored files (`.devcraft/`, `.env.local`) in inline code backticks only.
  6. Run the new unit tests, contract validation, and the host repo's documented verification entrypoint and confirm exit code `0`.
- **Brownfield (read-only output)**:
  1. Do not edit source code, `.gitignore`, `AGENTS.md`, or hook runners yet.
  2. Write the migration plan to gitignored `.agents/scratch/env-migration.md` (or a user-chosen tracked path conforming to host `AGENTS.md` rules) with zero secret values or private paths.
  3. Include pinned `Source HEAD: <sha>`, working-tree status, proposed `.config/devcraft.toml` `[env]` draft, approved consumption surface, file-by-file inventory of scattered env reads and hardcoded paths, and `.gitignore` / `AGENTS.md` scoped diffs.

### 4. Stop for approval

In brownfield mode, present the proposed contract and migration plan and stop. Do not rewrite application code until the user approves the plan and invokes `env-evolve`.
