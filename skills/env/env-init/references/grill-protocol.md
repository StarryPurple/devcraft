# Interactive Grill Protocol (`env-init`)

Use this protocol during `env-init` to lock down required local-only resources, code consumption style, workload execution contexts, and sibling coexistence before writing contracts or a brownfield migration plan.

## Core rules

1. **Inspect first, propose defaults, then grill.** Present concrete findings from read-only inspection and ask only where project semantics or team preference decides.
2. **Never read raw secret values.** Report discovered `.env*` files by path and Git status only; ask the user for logical resource names rather than inspecting secret contents.
3. **Skip inapplicable branches.** Do not ask about brownfield migration on an Inception repo; do not ask about SLURM/container specifics when the user confirms local-only execution.
4. **Keep private infrastructure out of Git.** Reject internal hostnames, private IPs, credentials-in-URLs, and personal paths from `env-contract.toml`; record those locally during `env-bind`.

## Grill sequence

### Round 1 — Resource inventory and contract bounds
- **Contract format**: default to `env-contract.toml` at repository root (offer `env-contract.json` only if the target stack has no TOML parser).
- **Logical resources**: for each secret, env setting, model, dataset, or local asset, confirm:
  - stable `id` (`^[a-z][a-z0-9_-]{0,63}$`),
  - `type` (`string | file | directory`),
  - `required` (`true | false`) and `sensitive` (`true | false`),
  - optional `role` (`secret | env | model | dataset | asset`),
  - bounded validation (`markers` relative paths for directories; optional `sha256` + `verify_hash` for files),
  - optional public, non-sensitive provenance (`description`, public `upstream` URL/ID, `revision`).

### Round 2 — Code consumption surface (always grilled)
- **Existing config owner**: if inspection found `Hydra`, `Kedro`, `pydantic-settings`, `direnv`, `mise.toml`, or an existing settings module, propose extending that single owner rather than creating a second config layer.
- **Consumption pattern**: confirm the primary code interface from [consumption-patterns.md](consumption-patterns.md) tailored to the target language and runtime version:
  1. For Python 3.10+ repos: install the `better-env` SDK (`#subdirectory=sdks/python`; zero dependencies on Python 3.11+, `tomli` backport on 3.10) with a thin repo adapter (preferred over copying 700+ lines of resolver code); for non-Python or pre-3.10 repos: build a minimal owning loader starting from `$DEVCRAFT_HOME/templates/env/minimal-resolver-example.py` (or a language-native equivalent).
  2. Framework-native local config overlay (`Hydra` `conf/local/`, `Kedro` `conf/local/`, `mise`/`direnv`) when precedence matches the contract.
  3. Opt-in gitignored workspace symlinks (POSIX / Windows dev-mode only; useful for legacy scripts that require fixed relative paths—never inside immutable archive directories).
- **Bootstrap boundary**: shell launchers that select a target Python virtualenv must accept an explicit interpreter path (e.g., via job spec or env var) and `exec` directly before invoking `check-env.sh resolve` or a Python resolver inside that environment.
- **External tooling**: follow `$DEVCRAFT_HOME/docs/tooling-grill.md` before wiring hook runners or optional scanners.
- **Single-resolver parity**: confirm that runtime code and `env-doctor` invoke the same resolver semantics (including dotenv parser semantics if `.env` files are supported).

### Round 3 — Workload context, hooks, and placement (conditional)
- **Execution contexts**: confirm whether workloads run on laptops, shared NFS lab servers, SLURM (`sbatch`/`srun`), or containers (Docker/Apptainer), and expose the headless doctor command from the owning module.
- **Static checks in hooks/CI (separate approval)**: offer optional static checks (contract schema validation, reserved local-path tracking guard) for an existing hook runner or CI workflow. Never propose wiring machine-local `env-doctor` into generic pre-commit or CI.
- **Skill placement**: default to global `~/.agents/skills/`; confirm only if collaborators need opt-in verbatim vendoring of steady-state `env-bind` and `env-doctor`.

## Exit criterion

Stop grilling once every declared resource, the code consumption surface, workload execution parity, static check placement, and (for brownfield) migration scope are confirmed. In Inception/Greenfield, apply and verify; in Brownfield, write the migration plan and wait for explicit approval before invoking `env-evolve`.
