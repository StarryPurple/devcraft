---
name: env-doctor
description: "Run a read-only, deterministic pre-flight check of .config/devcraft.toml [env] against a selected local profile using the exact same resolver semantics as project runtime code, emitting safe status-only diagnostics with zero secret leakage. Use before running experiments, after git pull, or inside SLURM jobs and containers."
---

# Verify Local Environment (`env-doctor`)

Confirm that the active execution environment satisfies every required resource in `.config/devcraft.toml` (`[env.resources]`) without modifying files, invoking network/SSH calls, or exposing secret values.

Read [references/status-codes.md](references/status-codes.md) for the canonical status-code catalog and remediation steps.

## Guardrails

- **Read-only by default**: never edit `.config/devcraft.toml`, local profiles, `.gitignore`, or source files during `env-doctor`.
- **Single-resolver parity**: invoke the repository's configured headless doctor/resolver entrypoint whenever one exists rather than writing an ad-hoc shell check.
- **Zero secret leakage**: report only `resource_id`, `strategy`, `status_code`, and safe non-secret hints. Never print secret values, dotenv line excerpts, or `~/.ssh/config` contents.
- **No network or arbitrary execution**: never fetch mirrors, invoke `ssh`, or execute custom staging commands during `env-doctor`.

## Workflow

### 1. Identify contract, profile, and execution context

1. Locate `.config/devcraft.toml` (or `.config/devcraft.json`) `[env]`.
2. Determine the target profile from the user's explicit `--profile` / `--profile-file` argument, `DEVCRAFT_ENV_PROFILE`, or default `default`.
3. Note the execution context: if the user plans to run on a SLURM allocation (`sbatch` / `srun`) or inside a container (Docker / Apptainer), warn that a passing login-node check does not prove compute-node or container visibility, and provide the exact in-context pre-flight command.

### 2. Run deterministic checks

Execute the repository's headless doctor command:

1. **Contract validation (`BE001`–`BE002`)**: verify `schema_version = 1`, allowed root and `[env]` keys, valid IDs, valid `type`, unique `consumer_key`s, and relative-only `markers`.
2. **Profile & binding validation (`BE010`, `BE020`)**: report missing required bindings (`BE010`), optional unbound resources (`OPTIONAL_MISSING`), out-of-group resources (`SKIPPED` when `--group <name>` is active), and stale profile bindings absent from `[env.resources]` (`BE020`).
3. **Per-strategy resolution (`BE011`–`BE019`)**: validate `ambient`, `dotenv`, and `local-path` bindings deterministically.
4. **Git & symlink hygiene (`BE021`–`BE022`)**: confirm `.devcraft/` and every bound dotenv file are ignored (`git check-ignore`) and untracked (`git ls-files`) without flagging tracked templates like `.env.example`, and verify `symlink_path` containment.

### 3. Report ranked findings

Output a compact status table (`Resource ID | Strategy | Status | Remediation`) followed by the exact headless command executed, exit code, any `BE020` warnings, execution-context note, and next action (`env-bind` or `env-evolve`).
