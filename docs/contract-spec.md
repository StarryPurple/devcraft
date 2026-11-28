# Resource Contract and Two-Phase Resolution Spec

This document defines the canonical schema for `env-contract.toml`, machine-local profiles under `.better-env/profiles/`, dotenv data semantics, secret non-leakage boundaries, and deterministic diagnostic status codes.

## Two-phase execution model

`better-env` separates **binding and staging** from **runtime resolution and verification**:

| Phase | Owner | Allowed operations | Side effects |
| :--- | :--- | :--- | :--- |
| **Phase 1: Bind & Stage** | `env-bind` (interactive collaborator workflow) | Safe local probes, explicit collaborator-invoked staging (`https-mirror` download, SSH `rsync`/`sshfs`, or user-approved local tool), atomic profile writes, opt-in workspace symlinks | Writes gitignored `.better-env/profiles/<name>.toml` and collaborator-chosen local caches |
| **Phase 2: Resolve & Verify** | Project owning consumer module + `env-doctor` | Read `env-contract.toml`, read selected local profile, resolve `ambient`, `dotenv` (as data), and `local-path`, verify existence/type/markers/digest | **Pure and read-only.** Zero network I/O, zero SSH calls, zero shell `eval`, zero arbitrary command execution |

Runtime code and `env-doctor` must call the **same resolver implementation** so pre-flight checks match actual execution across laptops, login nodes, SLURM allocations (`sbatch`/`srun`), and containers.

---

## Shared contract (`env-contract.toml`)

Place `env-contract.toml` at the repository root (committed to Git). For non-Python repositories without a TOML parser, `env-contract.json` uses the identical logical schema; ship only one contract format per repository.

### Top-level schema

| Field | Required | Type | Rules |
| :--- | :--- | :--- | :--- |
| `schema_version` | Yes | integer | Must equal `1`. Unknown versions fail parse (`BE001`). |
| `consumer` | No | table | Declarative metadata recording the grilled consumption mode (`mode`, `owner_path`, optional `symlink_root`). Unknown keys fail parse (`BE002`). |
| `resources` | Yes | table | Map of `<resource_id>` to resource record. IDs must match `^[a-z][a-z0-9_-]{0,63}$`. Duplicate IDs or unknown keys fail parse (`BE002`). |

### Resource record (`[resources.<id>]`)

| Field | Required | Type | Rules |
| :--- | :--- | :--- | :--- |
| `type` | Yes | string | One of `string`, `file`, `directory`. |
| `required` | Yes | bool | `true` fails validation when unbound or missing; `false` distinguishes optional-missing (`OPTIONAL_MISSING`) from invalid (`INVALID_*`). |
| `sensitive` | Yes | bool | Marks secret-bearing resources. Values must never appear in stdout, stderr, exceptions, logs, or agent context. |
| `role` | No | string | Descriptive metadata (`secret`, `env`, `model`, `dataset`, `asset`, `config`). Does not change validation semantics. |
| `consumer_key` | No | string | Logical key exposed to project code (e.g., `OPENAI_API_KEY` or `BASE_MODEL_PATH`). Must be unique across resources when set. |
| `description` | No | string | Short human summary of what the resource provides. |
| `markers` | No | list of strings | Valid only when `type = "directory"`. Relative file or directory paths required inside the bound directory. Absolute paths, Windows drive prefixes, and `..` traversal components fail parse (`BE002`). |
| `sha256` | No | string | Valid only when `type = "file"`. 64 lowercase hex characters verified against raw file bytes when `--verify-hash` is enabled (or always if `verify_hash = true`). |
| `verify_hash` | No | bool | Defaults to `false`. Valid only with `sha256` on `type = "file"`. |
| `upstream` | No | string | Public, non-sensitive provenance URL or public identifier (e.g., HuggingFace repo ID). Never commit credentials-in-URLs (`user:pass@host`), internal lab hostnames, private IPs, or personal paths. |
| `revision` | No | string | Optional public revision, tag, or commit pin for reproducibility. |
| `symlink_path` | No | string | Opt-in relative workspace path for the workspace-symlink consumption adapter (`type` must be `file` or `directory`). Must stay inside repo root, must be gitignored, and must never target `.agents/notes/` or `.agents/records/`. |

---

## Machine-local profiles (`.better-env/profiles/<name>.toml`)

Local profiles are strictly gitignored. Because a shared `$HOME` or NFS checkout may be mounted across multiple machines or cluster nodes, profiles are **explicitly named** rather than assuming one global `.env.local` or a mutable `current` symlink.

### Profile selection precedence

1. Explicit CLI flag (`--profile <name>` or `--profile-file <path>`) or explicit function argument (supplying both simultaneously fails `BE002`).
2. Environment variable `BETTER_ENV_PROFILE` (name matching `^[a-zA-Z0-9._-]+$`) or `BETTER_ENV_PROFILE_FILE` (explicit path).
3. Default profile name `default` (`.better-env/profiles/default.toml`, or `.json` in JSON mode).

Never select profiles heuristically from `hostname` across login and compute nodes.

### Profile schema

| Field | Required | Type | Rules |
| :--- | :--- | :--- | :--- |
| `schema_version` | Yes | integer | Must equal `1`. |
| `base_dir` | No | string | `repo` (default) or `profile`. Controls the base directory for resolving relative `local-path` and `dotenv` file paths, independent of `cwd`. |
| `bindings` | Yes | table | Map of `<resource_id>` to binding record. |
| `staging` | No | table | Optional local-only provenance metadata written by `env-bind` (e.g., `https-mirror`, `remote-ssh`, `custom-cmd` recipe notes) for collaborator re-sync. **Ignored completely by runtime resolution and `env-doctor`.** |

### Binding strategies (`[bindings.<id>]`)

Every resource binds independently to one of three pure runtime strategies:

1. **`ambient`** (`type = "string"`, `"file"`, or `"directory"`):
   - Fields: `strategy = "ambient"`, `var = "<ENV_VAR_NAME>"`.
   - Reads `os.environ.get(var)` from the active process environment. Fails `BE011` if unset or empty (`len == 0`). When bound to a `file` or `directory` resource, the resolved path string runs through the same `base_dir` resolution, readability, marker, and digest validation as `local-path`.
2. **`dotenv`** (`type = "string"`, `"file"`, or `"directory"`):
   - Fields: `strategy = "dotenv"`, `file = "<path>"`, `key = "<KEY_NAME>"`.
   - Reads strictly from the specified dotenv file as data (an existing ambient variable does **not** silently shadow an explicit `dotenv` binding). Fails `BE012` if the dotenv file is absent or non-regular, or `BE014` if the key is absent or empty. When bound to a `file` or `directory` resource, the resolved path string runs through the same `base_dir` resolution and path validation as `local-path`.
3. **`local-path`** (`type = "file"` or `type = "directory"`):
   - Fields: `strategy = "local-path"`, `path = "<local-or-mount-path>"`.
   - Expands leading `~` and resolves relative paths against `base_dir` (`repo` root or profile directory), never arbitrary `cwd`.
   - Deliberate symlinks pointing to real external storage are allowed on read; broken symlinks report `BE016`, missing targets report `BE015`, unreadable targets or wrong filesystem types report `BE017`, and directory `markers` must resolve to regular files or directories contained inside the bound directory (`BE018`).

### Atomic profile writes

When `env-bind` writes a profile:

- Store inside a private directory (`0700` on POSIX) with file permissions `0600`.
- Reject symlinked profile destination files and world-writable parent directories.
- Write to a sibling temporary file in the same directory, flush/`fsync`, and atomically `os.replace` onto the target path so concurrent SLURM jobs never read partial writes.

---

## Dotenv data semantics

The baseline resolver parses dotenv files strictly as **static data** (never `source`, `eval`, or shell expansion):

- **Line endings**: accepts LF and CRLF; strips UTF-8 BOM on line 1 if present.
- **Blank lines and comments**: lines whose first non-whitespace character is `#` are ignored.
- **Optional `export ` prefix**: leading `export ` (followed by ASCII space/tab) is stripped.
- **Key/value split**: split on the first `=`; embedded `=` inside the value is preserved verbatim. Key must match `^[A-Za-z_][A-Za-z0-9_]*$`. Malformed non-blank lines fail with `PARSE_ERROR` (reporting line number only, never the line text).
- **Unquoted values**: trimmed of leading/trailing spaces and tabs; an inline `#` preceded by whitespace starts a comment.
- **Single-quoted values (`'...'`)**: literal contents between matching single quotes; `#` and backslashes remain literal; no interpolation.
- **Double-quoted values (`"..."`)**: supports `\n`, `\r`, `\t`, `\"`, `\\`; `#` inside quotes remains literal; no shell variable expansion (`$VAR` stays literal).
- **Multiline values**: rejected in the strict baseline parser (`PARSE_ERROR`) unless the repository explicitly selects a third-party parser that documents multiline semantics identically for runtime and doctor.
- **Duplicate keys**: last definition wins deterministically.
- **Requiredness rule**: present and `len(value) > 0` without silently stripping quoted whitespace.

---

## Secret non-leakage boundary

- Secret-bearing sources (`.env*`, local secret files) are opened **only by the runtime/doctor parser**, never inspected with `cat`, `grep`, or shell tracing (`set -x`) inside an agent turn.
- Diagnostic output, structured JSON reports, and exception messages must emit only `resource_id`, `strategy`, `status_code`, and safe non-secret metadata (e.g., missing marker name or line number). Never include raw secret values, dotenv line excerpts, or `~/.ssh/config` contents.
- Never pass secret values on command-line argument vectors where process listings (`ps`) expose them; pass via environment or in-process memory.

---

## SLURM, HPC, and container parity

- Invoke the doctor **inside the actual workload execution context** (e.g., the top of an `sbatch` script or container entrypoint), after launcher export policies (`sbatch --export=ALL|NONE|NIL`) and container bind-mounts take effect.
- Pass `--repo-root` (or `BETTER_ENV_REPO_ROOT`) and `--profile` (or `BETTER_ENV_PROFILE`) explicitly in batch scripts so job execution does not depend on working directory or login-node state.
- For node-local scratch staging, verify on every allocated node (`srun --ntasks-per-node=1`) and stage via atomic rename (`tmp` → final path) so concurrent jobs never read partial transfers.

---

## Canonical diagnostic status codes

| Code | Severity | Meaning |
| :--- | :--- | :--- |
| `OK` | pass | Bound and all contract checks passed. |
| `OPTIONAL_MISSING` | pass | Optional resource is unbound or absent; valid degraded state. |
| `BE001` | error | Unsupported or missing `schema_version`. |
| `BE002` | error | Malformed contract or profile schema (unknown key, invalid ID, duplicate `consumer_key`, invalid marker path). |
| `BE010` | error | Required resource has no binding in the selected local profile. |
| `BE011` | error | `ambient` variable is unset or empty. |
| `BE012` | error | `dotenv` file is missing or unreadable. |
| `BE013` | error | `dotenv` parse error (line number reported; line content redacted). |
| `BE014` | error | `dotenv` key is missing or empty. |
| `BE015` | error | `local-path` target does not exist (`MISSING_PATH`). |
| `BE016` | error | `local-path` is a broken symlink (`BROKEN_SYMLINK`). |
| `BE017` | error | `local-path` exists but has wrong type (expected file vs. directory) or is unreadable. |
| `BE018` | error | Directory marker path missing or non-existent inside bound directory. |
| `BE019` | error | File SHA-256 digest mismatch against contract `sha256`. |
| `BE020` | warning | Stale binding in local profile refers to a resource ID absent from `env-contract.toml`. |
| `BE021` | error | Git hygiene failure: reserved local state (`.better-env/`, bound dotenv file, or workspace symlink) is tracked in Git index or not ignored by repo `.gitignore`. |
| `BE022` | error | Opt-in workspace symlink target escapes repo root, enters `.agents/notes/` or `.agents/records/`, or conflicts with a tracked regular file. |

---

## Implementation tiers, non-negotiable invariants, and test vectors

Target repositories are **not** required to copy the full Python reference implementation verbatim. A repository should implement a small, idiomatic resolver in its own language and runtime version (e.g., adapting `templates/minimal-resolver-example.py` or a TypeScript/Go/Rust/Bash equivalent) covering only the contract features it actually uses.

### Core non-negotiable invariants (every implementation)
1. **Pure, read-only runtime & doctor parity**: importing, resolving, and running doctor perform zero network I/O, SSH, shell `eval`, or profile writes; runtime code and doctor invoke the same resolver entrypoint.
2. **Secret non-leakage**: diagnostic output, structured reports, and exception messages emit allowlisted fields only—never raw secret values or dotenv line text.
3. **Fail-closed on unsupported features**: omitting optional modules (`dotenv`, JSON fallback, `sha256` verification, `symlink_path`) is encouraged, but encountering an unsupported strategy or contract field must fail explicitly (`BE002`), never silently ignore it.
4. **Optional-missing vs. invalid-config**: an unbound `required = false` resource resolves to `OPTIONAL_MISSING`; a bound optional resource with a missing path, wrong type, missing marker, or invalid config still fails with its `BE0xx` error (never silently swallowed as `None`).
5. **Explicit path base**: relative `local-path` and `dotenv` paths resolve against `repo` root (default) or `profile` directory, never arbitrary `cwd`.

### Minimum behavioral test vectors (language-agnostic)
Every repo-native implementation should ship unit tests asserting these fixed outcomes:
1. Unbound `required = true` resource → fails `BE010`.
2. Unbound `required = false` resource → passes `OPTIONAL_MISSING`.
3. Bound `required = false` resource pointing to a nonexistent path → fails `BE015` (not `OPTIONAL_MISSING`).
4. Bound `sensitive = true` resource failing validation (or passing doctor) → diagnostic stdout/stderr/exception contains zero substring of the synthetic secret value.
5. Unsupported strategy or unknown contract field → fails `BE002` (fail-closed).
6. Bound `directory` resource missing a declared `markers` entry → fails `BE018`; wrong filesystem type (file vs. directory) → fails `BE017`.
7. *(If `dotenv` is enabled)* `dotenv` file containing `export KEY="a=b # literal"` parses literally as data without shell expansion, and ambient env does not silently shadow an explicit `dotenv` binding.
