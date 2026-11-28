---
name: env-doctor
description: "Run a read-only, deterministic pre-flight check of env-contract.toml against a selected local profile using the exact same resolver semantics as project runtime code, emitting safe status-only diagnostics with zero secret leakage. Use before running experiments, after git pull, or inside SLURM jobs and containers."
---

# Verify Local Environment (`env-doctor`)

Confirm that the active execution environment satisfies every required resource in `env-contract.toml` without modifying files, invoking network/SSH calls, or exposing secret values.

Read [references/status-codes.md](references/status-codes.md) for the canonical status-code catalog and remediation steps.

## Guardrails

- **Read-only by default**: never edit `env-contract.toml`, local profiles, `.gitignore`, or source files during `env-doctor`.
- **Single-resolver parity**: invoke the repository's configured headless doctor/resolver entrypoint whenever one exists rather than writing an ad-hoc shell check.
- **Zero secret leakage**: report only `resource_id`, `strategy`, `status_code`, and safe non-secret hints (e.g., missing marker filename or dotenv line number). Never print secret values, dotenv line excerpts, or `~/.ssh/config` contents.
- **No network or arbitrary execution**: never fetch mirrors, invoke `ssh`, or execute `custom-cmd` hooks during `env-doctor`.
- **No sibling suggestions**: `env-doctor` is a steady-state skill and never suggests installing `better-docs` or `better-codebase`.

## Workflow

### 1. Identify contract, profile, and execution context

1. Locate `env-contract.toml` (or `env-contract.json`) at repository root.
2. Determine the target profile from the user's explicit `--profile` / `--profile-file` argument, `BETTER_ENV_PROFILE`, or default `default`.
3. Note the execution context: if the user plans to run on a SLURM allocation (`sbatch` / `srun`) or inside a container (Docker / Apptainer), warn that a passing login-node check does not prove compute-node or container visibility, and provide the exact in-context pre-flight command to place at the top of the batch script or container entrypoint.

### 2. Run deterministic checks

Execute the repository's headless doctor command (or apply the exact equivalent checks when no script is installed):

1. **Contract validation (`BE001`–`BE002`)**: verify `schema_version = 1`, valid IDs, allowed fields only, valid `type`, unique `consumer_key`s, and relative-only `markers` (no absolute paths or `..`).
2. **Profile & binding validation (`BE010`, `BE020`)**:
   - Report every required resource missing from the profile (`BE010`).
   - Report optional missing resources cleanly as `OPTIONAL_MISSING` (distinct from invalid bindings).
   - Flag stale profile bindings whose IDs are absent from `env-contract.toml` (`BE020`, advisory warning; do not delete automatically).
3. **Per-strategy resolution (`BE011`–`BE019`)**:
   - `ambient`: non-empty in active process environment (`BE011`).
   - `dotenv`: file readable (`BE012`), valid data-only syntax (`BE013`), key present and non-empty (`BE014`) without ambient shadowing.
   - `local-path`: resolved against profile `base_dir` (`repo` or `profile`), distinguishing missing path (`BE015`), broken symlink (`BE016`), wrong type or unreadable (`BE017`), missing directory marker (`BE018`), and optional file SHA-256 mismatch (`BE019`).
4. **Git & symlink hygiene (`BE021`–`BE022`)**:
   - Confirm `.better-env/` and every bound dotenv file are ignored (`git check-ignore`) and untracked in the Git index (`git ls-files`)—without flagging intentional tracked templates such as `.env.example`.
   - For opt-in `symlink_path` entries, confirm the target stays inside repo root, is ignored and untracked, and does not enter `.agents/notes/` or `.agents/records/`.

### 3. Report ranked findings

Output a compact status table (`Resource ID | Strategy | Status | Remediation`) followed by:

- exact headless command executed and exit code,
- stale profile warnings (`BE020`), if any,
- execution-context note (login node vs. SLURM compute node / container), and
- next action (`env-bind` for missing/broken local bindings, `env-evolve` for contract errors).
