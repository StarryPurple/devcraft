# Resource Contract and Two-Phase Resolution Spec (`docs/env-contract-spec.md`)

This document defines the canonical schema for `.config/devcraft.toml` `[env]` (or `.config/devcraft.json`), machine-local profiles under `.devcraft/profiles/`, dotenv data semantics, secret non-leakage boundaries, and deterministic diagnostic status codes.

## Two-phase execution model

The `env` pillar (`devcraft-env`) separates **binding and staging** from **runtime resolution and verification**:

| Phase | Owner | Allowed operations | Side effects |
| :--- | :--- | :--- | :--- |
| **Phase 1: Bind & Stage** | `env-bind` (interactive collaborator workflow) | Safe local probes, explicit collaborator-invoked staging (`https-mirror` download, SSH `rsync`/`sshfs`, or user-approved local tool), atomic profile writes, opt-in workspace symlinks | Writes gitignored `.devcraft/profiles/<name>.toml` (or `.json`) and collaborator-chosen local caches |
| **Phase 2: Resolve & Verify** | Project owning consumer module + `env-doctor` | Read `.config/devcraft.toml` `[env]`, read selected local profile, resolve `ambient`, `dotenv` (as data), and `local-path`, verify existence/type/markers/digest | **Pure and read-only.** Zero network I/O, zero SSH calls, zero shell `eval`, zero arbitrary command execution |

Runtime code and `env-doctor` must call the **same resolver implementation** so pre-flight checks match actual execution across laptops, login nodes, SLURM allocations (`sbatch`/`srun`), and containers.

---

## Shared contract (`.config/devcraft.toml` `[env]`)

Place `.config/devcraft.toml` inside `<repo>/.config/` (committed to Git). For non-Python repositories without a TOML parser, `.config/devcraft.json` uses the identical logical schema; ship only one contract format per repository (`BE002` rejects having both).

### Root & `[env]` schema

| Field | Required | Type | Rules |
| :--- | :--- | :--- | :--- |
| `schema_version` | Yes | integer | Must equal `1` (`type(v) is int`). Unknown versions fail parse (`BE001`). |
| `docs` | No | table | Optional documentation contract owned by `gates/check-docs.sh`; ignored opaquely by `devcraft-env`. Unknown root keys (including `human`, `runners`, `roles`) fail `BE002`. |
| `env` | Conditional | table | Required when resolving resources (`Resolver`, `doctor`, `resolve`). Static `validate-contract` exits `0` cleanly when `env` is omitted in a docs-only repository. |
| `env.consumer` | No | table | Declarative metadata recording the grilled consumption mode (`mode`, `owner_path`, optional `symlink_root`). Unknown keys fail `BE002`. |
| `env.resources` | Yes (inside `[env]`) | table | Map of `<resource_id>` to resource record. IDs must match `^[a-z][a-z0-9_-]{0,63}$`. Duplicate IDs or unknown keys fail `BE002`. |

### Resource record (`[env.resources.<id>]`)

| Field | Required | Type | Rules |
| :--- | :--- | :--- | :--- |
| `type` | Yes | string | One of `string`, `file`, `directory`. |
| `required` | Yes | bool | `true` fails validation when unbound or missing; `false` distinguishes optional-missing (`OPTIONAL_MISSING`) from invalid (`BE0xx`). |
| `sensitive` | Yes | bool | Marks secret-bearing resources. Values must never appear in stdout, stderr, exceptions, logs, or agent context. |
| `role` | No | string | Descriptive metadata (`secret`, `env`, `model`, `dataset`, `asset`, `config`, `runtime`). |
| `access` | No | string | Optional advisory access intent on `file` or `directory` resources (`read-only` or `read-write`). Consumed by `Resolver.protected_read_only_roots()` (advisory guard; does not prevent OS-level symlink TOCTOU races). |
| `groups` | No | list of strings | Optional non-empty list of unique group IDs (`^[a-z][a-z0-9_-]{0,63}$`). Omitted means global (always active). Selecting `--group <name>` evaluates global resources plus resources matching any requested group; out-of-group resources are skipped (`SKIPPED`). |
| `consumer_key` | No | string | Descriptive logical key exposed to project code (e.g., `OPENAI_API_KEY` or `BASE_MODEL_PATH`). Must be unique across resources when set; never acts as an implicit ambient override over explicit `local-path` or `dotenv` bindings. |
| `description` | No | string | Short human summary of what the resource provides. |
| `markers` | No | list of strings | Valid only when `type = "directory"`. Relative file or directory paths required inside the bound directory (`..` and absolute paths fail `BE002`). |
| `allow_external_marker_symlinks` | No | bool | Defaults to `false`. Valid only on `type = "directory"` with non-empty `markers`. When `true`, markers may resolve via symlinks outside the bound directory root (still rejecting `..`/absolute marker strings and requiring readable regular file or directory targets; relaxes canonical containment for read-only stitched mount views—prefer separate resource entries when strict containment integrity is required). |
| `sha256` | No | string | Valid only when `type = "file"`. 64 lowercase hex characters verified against raw file bytes when `--verify-hash` is enabled (or `verify_hash = true`). |
| `verify_hash` | No | bool | Defaults to `false`. Valid only with `sha256` on `type = "file"`. |
| `verify_executable` | No | bool | Defaults to `false`. Valid only on `type = "file"`. Verifies regular file readability plus `os.X_OK` (failing `BE017` when non-executable) while returning the literal bound path without dereferencing symlinks (preserving Python `.venv/bin/python` symlinks). |
| `upstream` | No | string | Public, non-sensitive provenance URL or public identifier. Credentials-in-URLs (`user:pass@host`) fail `BE002`. |
| `revision` | No | string | Optional public revision, tag, or commit pin for reproducibility. |
| `symlink_path` | No | string | Opt-in relative workspace path for non-sensitive `file`/`directory` resources. Must stay inside repo root, be gitignored, and never target `.agents/notes/` or `.agents/records/` (`BE022`). |

---

## Machine-local profiles (`.devcraft/profiles/<name>.toml`)

Local profiles are strictly gitignored (`.devcraft/`). Because a shared `$HOME` or NFS checkout may be mounted across multiple machines or cluster nodes, profiles are **explicitly named** rather than inferred from `hostname`.

### Profile selection precedence

1. Explicit CLI flag (`--profile <name>` or `--profile-file <path>`) or explicit function argument (supplying both fails `BE002`). Relative `profile_file` / `DEVCRAFT_ENV_PROFILE_FILE` values expand `~` and resolve against `repo_root` (never arbitrary `cwd`).
2. Environment variable `DEVCRAFT_ENV_PROFILE` (name matching `^[A-Za-z0-9._-]+$`) or `DEVCRAFT_ENV_PROFILE_FILE` (explicit path; relative paths anchor to `repo_root`).
3. Default profile name `default` (`.devcraft/profiles/default.toml`, or `.json` when `.config/devcraft.json` is used).

Per-run overrides select a dedicated `--profile` / `--profile-file` (or an explicit `ambient` strategy profile) rather than letting `consumer_key` silently shadow `local-path` or `dotenv` bindings.

### Profile schema & binding strategies

| Field | Required | Type | Rules |
| :--- | :--- | :--- | :--- |
| `schema_version` | Yes | integer | Must equal `1`. |
| `base_dir` | No | string | `repo` (default) or `profile`. Base directory for relative `local-path` and `dotenv` paths. |
| `bindings` | Yes | table | Map of `<resource_id>` to binding record (`ambient`, `dotenv`, or `local-path`). |
| `staging` | No | table | Optional local-only provenance metadata written by `env-bind`; ignored by runtime resolution and `env-doctor`. |

1. **`ambient`** (`string`, `file`, or `directory`): `strategy = "ambient"`, `var = "<ENV_VAR_NAME>"`. Fails `BE011` if unset or empty.
2. **`dotenv`** (`string`, `file`, or `directory`): `strategy = "dotenv"`, `file = "<path>"`, `key = "<KEY_NAME>"`. Parsed strictly as static data (`LF`/`CRLF`, optional `export `, single/double quotes, no shell expansion; ambient env never shadows an explicit `dotenv` binding). Fails `BE012` (missing file), `BE013` (syntax error—line number only, zero line text), or `BE014` (missing/empty key).
3. **`local-path`** (`file` or `directory`): `strategy = "local-path"`, `path = "<local-or-mount-path>"`. Expands `~` and resolves relative paths against `base_dir` while preserving symlink paths verbatim (never dereferencing `.venv/bin/python` symlinks). Broken symlinks fail `BE016`, missing paths fail `BE015`, wrong type/unreadable/non-executable (`verify_executable = true`) paths fail `BE017`, and missing or escaped directory `markers` fail `BE018`.

When `env-bind` writes a profile, it creates only newly missing directories with `0700` (refusing symlinked or world-writable pre-existing ancestors without mutating existing parent permissions) and atomically replaces the `0600` target file via sibling temp file + `fsync`.

---

## SLURM, HPC, container parity & status codes

Invoke `env-doctor` inside the actual workload allocation (`sbatch` / container entrypoint), passing `--repo-root` (or `DEVCRAFT_REPO_ROOT`), `--profile` (or `DEVCRAFT_ENV_PROFILE`), and optional repeatable `--group <name>` flags for workload-scoped checks. For CLI single-resource lookups (`devcraft-env resolve <id>`), resolved paths exit `0` with only `<path>\n` on `stdout`, unbound optional resources exit `3` with empty `stdout` and `OPTIONAL_MISSING <id>` on `stderr`, and schema/binding errors exit `1` with empty `stdout` and `BE0xx` on `stderr`.

| Code | Severity | Meaning |
| :--- | :--- | :--- |
| `OK` | pass | Bound and all contract checks passed. |
| `OPTIONAL_MISSING` | pass | Unbound optional (`required = false`) resource; valid degraded state (bound optional paths that are missing on disk still fail closed with `BE015` when in active scope). |
| `SKIPPED` | pass | Resource excluded by active `--group` / `groups` filter; binding and path checks skipped for this run. |
| `BE001` | error | Unsupported or missing `schema_version`. |
| `BE002` | error | Malformed contract or profile schema (unknown key, invalid ID, duplicate `consumer_key`, invalid marker path). |
| `BE010` | error | Required resource has no binding in the selected local profile. |
| `BE011` | error | `ambient` variable is unset or empty. |
| `BE012` | error | `dotenv` file is missing or unreadable. |
| `BE013` | error | `dotenv` parse error (line number reported; line content redacted). |
| `BE014` | error | `dotenv` key is missing or empty. |
| `BE015` | error | `local-path` target does not exist. |
| `BE016` | error | `local-path` is a broken symlink. |
| `BE017` | error | `local-path` exists with wrong filesystem type, is unreadable, or lacks `X_OK` when `verify_executable = true`. |
| `BE018` | error | Directory marker path missing or invalid inside bound directory. |
| `BE019` | error | File SHA-256 digest mismatch against contract `sha256`. |
| `BE020` | warning | Stale binding in local profile refers to a resource ID absent from `[env.resources]`. |
| `BE021` | error | Git hygiene failure: reserved local state (`.devcraft/`, bound dotenv file, or workspace symlink) is tracked or not ignored by repo `.gitignore`. |
| `BE022` | error | Opt-in workspace symlink target escapes repo root, enters `.agents/notes/` or `.agents/records/`, or conflicts with a tracked regular file. |

### Core non-negotiable invariants (every repo-native implementation)
1. **Pure, read-only runtime & doctor parity**: zero network I/O, SSH, shell `eval`, or profile writes; runtime code and doctor invoke the same resolver entrypoint.
2. **Secret non-leakage**: diagnostic output, structured reports, and exception messages never emit raw secret values or dotenv line text.
3. **Fail-closed on unsupported features**: encountering an unsupported strategy or contract field fails explicitly (`BE002`).
4. **Optional-missing vs. invalid-config**: an unbound `required = false` resource resolves to `OPTIONAL_MISSING`; a bound optional resource with a missing path or invalid config fails closed with `BE0xx`.
5. **Explicit path base & symlink preservation**: relative contract/profile/binding paths resolve against `repo` root or `profile` directory, never arbitrary `cwd`, and resolved paths preserve literal symlink paths without dereferencing (preserving virtual-environment executable symlinks).
