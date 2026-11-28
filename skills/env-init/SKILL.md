---
name: env-init
description: "Audit an Inception, Greenfield, or Brownfield repository for local-only secrets, environment variables, and large assets, run a conditional discovery grill (including code consumption style and execution targets), and scaffold env-contract.toml plus additive gitignore and AGENTS.md wiring (or produce a read-only brownfield migration plan for env-evolve). Use when initializing local-resource governance on a new project or preparing an existing repository with scattered env reads or hardcoded local paths."
---

# Initialize Local-Resource Governance (`env-init`)

Declare what local-only resources a repository requires without committing secrets, private hostnames, or machine-specific paths—and wire one deterministic consumption surface matched to the repository's ecosystem and workload targets.

Read [references/grill-protocol.md](references/grill-protocol.md) for the interactive discovery sequence and [references/consumption-patterns.md](references/consumption-patterns.md) for ecosystem-native consumer integration patterns.

## Mode detection

Classify the target root before proposing changes:

1. **Inception (empty directory or rough plan only)**:
   - Do not fail inspection on a missing `.git` directory or empty folder. Offer `git init` if absent.
   - Scaffold `env-contract.toml` (only for resources the user explicitly declares now), additive `.gitignore` entries, and minimal `AGENTS.md` pointer. Never invent speculative resources or unused loader frameworks.
2. **Greenfield (converged architecture plan, little or no code)**:
   - Write `env-contract.toml`, wire the grilled single owning consumer surface, and optionally add a standalone headless doctor script for local and batch runs.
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
3. **Sibling governance detection (evidence-based)**:
   - **`better-docs`**: detect from `docs-check.conf` plus a docs gate (`scripts/check-docs.sh`, `gates/check-docs.sh`) or `docs/AGENTS.md` (not from a generic `AGENTS.md` alone). Read `language_mode`, `feature_notes`, `note_classes`, `feature_budgets`, and `budget=AGENTS.md:...`.
   - **`better-codebase`**: detect from `codebase-review`/`codebase-gc` triggers in `AGENTS.md` or a maintained native formatter/linter/hook setup (`lefthook.yml`, `.pre-commit-config.yaml`, `pyproject.toml`, `docs/architecture.md`)—not from `.editorconfig` alone.
   - When an eligible sibling is absent, emit at most one concise, non-blocking suggestion during the grill and stay silent when ambiguous.

### 2. Conditional discovery grill

Follow [references/grill-protocol.md](references/grill-protocol.md):

1. **Resource inventory**: confirm each logical resource ID, `type` (`string | file | directory`), `required`, `sensitive`, optional `role` (`secret | env | model | dataset | asset`), bounded validation (`markers`, optional `sha256`), and optional non-sensitive public provenance (`upstream`, `revision`, short description). Reject private hostnames, URL credentials, internal IPs, and personal paths from the shared contract.
2. **Code consumption surface (always grilled)**: confirm how code consumes resolved resources using [references/consumption-patterns.md](references/consumption-patterns.md)—reusing an existing owning module (`Hydra`, `Kedro`, `pydantic-settings`, app settings module) whenever present, or selecting a thin owning module, env/path loader, or opt-in gitignored workspace symlink adapter.
3. **Workload execution targets**: confirm where code actually runs (laptop, shared NFS lab server, SLURM `sbatch`/`srun`, Docker/Apptainer containers) and whether to copy or adapt the standalone headless resolver/doctor script.
4. **Static checks and vendoring**: confirm optional static contract/ignore hygiene checks (separate explicit approval before editing any local hook runner or CI workflow; never wire machine-local `env-doctor` into pre-commit, CI, or `docs-check.conf`). Confirm global vs. opt-in verbatim vendoring of `env-bind` and `env-doctor` only (never vendor `env-init` or `env-evolve`, and never generate paraphrased skill copies).

### 3. Apply or output plan (write boundary by mode)

- **Inception / Greenfield (write and verify)**:
  1. Write `env-contract.toml` at repository root (or `env-contract.json` only if the target ecosystem lacks a TOML parser; ship one format per repo). Never name the committed contract `.env*`.
  2. Update `.gitignore` additively to ignore `.better-env/` and `.env.local` (plus any approved workspace symlink paths), preserving existing `.env*`, `!.env.example`, and `.agents/scratch/` rules.
  3. Wire the approved single owning consumption surface (and headless doctor command if selected). Run the repository's native formatter and linter on any generated code.
  4. If the user opted into verbatim vendoring of steady-state skills (`env-bind`, `env-doctor`), copy each complete skill directory (`SKILL.md` plus `references/`) verbatim into `.agents/skills/` and verify all internal relative links resolve.
  5. Edit canonical `AGENTS.md` (never the `CLAUDE.md` symlink) additively with a 1–3 line block linking the selected contract filename (`[env-contract.toml](env-contract.toml)` or `[env-contract.json](env-contract.json)`), stating the headless doctor command, and noting `env-bind` / `env-doctor`. Cite gitignored files (`.better-env/`, `.env.local`) in inline code backticks only, never as Markdown links.
  6. Validate the contract schema and, if `better-docs` is present, run `./scripts/check-docs.sh` to confirm zero `BD010` budget or `BD020` link regressions.
- **Brownfield (read-only output)**:
  1. Do not edit source code, `.gitignore`, `AGENTS.md`, or hook runners yet.
  2. Write the migration plan as an explicit planning artifact to:
     - `.agents/notes/proposed/<enabled-class>/YYYY-MM-DD-env-migration.md` when `better-docs` has `feature_notes=true`—conforming strictly to `BD030`–`BD032` (exact 4-line header `# Agent Note: ...` / blank / `Status: proposed` / blank, and required `##` sections: `Problem`, `Proposal`, `Alternatives considered`, `Acceptance criteria`, `Risks`), plus `.zh.md` and `.i18n.yaml` companions when `language_mode=i18n-en-zh`; or
     - `.agents/scratch/env-migration.md` only after verifying `.agents/scratch/` is gitignored; otherwise return the plan in the session or runtime scratch.
  3. Keep all raw secret values, private hostnames, and personal machine paths out of the migration plan.
  4. Required plan contents: pinned `Source HEAD: <sha>`, working-tree status, proposed `env-contract.toml` draft, approved consumption surface and owning module path, file-by-file inventory of scattered env reads and hardcoded paths to migrate, `.gitignore` and `AGENTS.md` additive diffs, and sibling coexistence checks.

### 4. Stop for approval

In brownfield mode, present the proposed contract and migration plan and stop. Do not rewrite application code until the user approves the plan and invokes `env-evolve`.
