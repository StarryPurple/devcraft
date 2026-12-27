# Canonical Status Codes and Remediations (`env-doctor`)

Every diagnostic emitted by `env-doctor` and `devcraft-env` reports only `resource_id`, `strategy`, `status_code`, and non-secret structural metadata. Never include raw secret values or dotenv line text in output.

| Code | Severity | Condition | Concrete remediation |
| :--- | :--- | :--- | :--- |
| `OK` | pass | Bound and verified against contract rules. | None. |
| `OPTIONAL_MISSING` | pass | Unbound optional (`required = false`) resource; CLI `resolve` exits `3` with empty `stdout`. | None unless needed for this run; bind with `env-bind` if required later (bound optional paths that are missing fail `BE015`). |
| `SKIPPED` | pass | Resource excluded by active `--group` filter. | None unless that workload group is required; pass `--group <name>` to include it. |
| `BE001` | error | Missing or unsupported `schema_version`. | Set `schema_version = 1` in `.config/devcraft.toml` or the local profile. |
| `BE002` | error | Invalid schema (unknown key, bad ID, duplicate `consumer_key`, absolute or `..` marker path). | Fix the reported field in `.config/devcraft.toml` `[env]` (via `env-evolve`) or local profile (via `env-bind`). |
| `BE010` | error | Required resource has no binding in the active profile. | Run `env-bind` to bind the resource in the active profile. |
| `BE011` | error | `ambient` variable is unset or empty (`len == 0`). | Export the variable in your shell or `sbatch` environment, or rebind via `env-bind`. |
| `BE012` | error | Bound `dotenv` file does not exist or is unreadable. | Create the gitignored dotenv file or rebind the file path via `env-bind`. |
| `BE013` | error | Dotenv syntax error on reported line number. | Fix the syntax on the reported line using `KEY=VALUE` data format. |
| `BE014` | error | Bound `dotenv` key is absent or empty. | Populate the key in the bound dotenv file or switch strategy via `env-bind`. |
| `BE015` | error | Bound `local-path` target does not exist. | Check mount availability, stage the asset via `env-bind`, or update the path. |
| `BE016` | error | Bound `local-path` is a broken symlink. | Repair the symlink target or point the profile directly to the real mounted path. |
| `BE017` | error | Target exists with wrong type, lacks read permission, or lacks `X_OK` when `verify_executable = true`. | Point to the correct filesystem type or fix local read/execute permissions. |
| `BE018` | error | Declared directory `markers` entry is missing, unreadable, or escapes root (unless `allow_external_marker_symlinks = true`). | Verify the directory contains the expected asset layout or re-stage via `env-bind`. |
| `BE019` | error | File SHA-256 digest does not match contract `sha256`. | Re-stage or replace the file so its raw-byte SHA-256 matches the contract pin. |
| `BE020` | warning | Local profile contains a binding for a resource ID absent from `[env.resources]`. | Run `env-bind` to review and prune the stale binding. |
| `BE021` | error | Reserved local file (`.devcraft/`, bound dotenv file, or workspace symlink) is tracked in Git or unignored. | Remove from index (`git rm --cached <path>`) and add to `.gitignore`; rotate secrets if committed. |
| `BE022` | error | Opt-in `symlink_path` escapes repo root, targets `.agents/notes/` or `.agents/records/`, or collides with a tracked regular file. | Move `symlink_path` to a gitignored workspace location outside `.agents/` via `env-evolve`. |
