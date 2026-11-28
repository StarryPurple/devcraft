---
name: env-bind
description: "Onboard a collaborator's machine or cluster profile against env-contract.toml by safely probing local environment presence and paths, running explicit collaborator-approved staging (HTTPS mirror downloads, SSH rsync/sshfs, or local tools), and atomically writing a gitignored local profile under .better-env/profiles/. Use when setting up a fresh clone, switching to a new machine/cluster, or reconciling newly added resources after git pull."
---

# Bind Machine-Local Resources (`env-bind`)

Map every resource in `env-contract.toml` to how **this collaborator on this machine** accesses it—producing a pure, gitignored local profile that runtime code and `env-doctor` evaluate deterministically with zero network or shell side effects.

Read [references/staging-safety.md](references/staging-safety.md) before probing secrets, staging from HTTPS mirrors or SSH hosts, or writing profiles on shared filesystems.

## Scope and write authority

- **Allowed writes**: gitignored local profile under `.better-env/profiles/<name>.toml` (or `.json` in JSON-mode repos), collaborator-chosen local cache directories outside Git tracking, and opt-in gitignored workspace symlinks declared in `env-contract.toml`.
- **Forbidden writes**: never edit `env-contract.toml`, `AGENTS.md`, application source code, `docs-check.conf`, or tracked files during `env-bind` (route contract edits to `env-evolve`). Never write inside `.agents/notes/`, `.agents/records/`, or submodule trees.
- **No sibling suggestions**: `env-bind` is a steady-state skill and never suggests installing `better-docs` or `better-codebase`.

## Workflow

### 1. Read contract and choose profile

1. Read `env-contract.toml` (or `env-contract.json`) at repository root. Abort with a clear message if no contract exists (instruct the user to run `env-init` first).
2. Confirm the target profile name (`default` for a single-machine checkout, or a descriptive name such as `laptop`, `lab-gpu`, `slurm-cluster` when a shared `$HOME` or NFS checkout spans multiple environments). Never rely on hostname heuristics across login and compute nodes.
3. Verify `.better-env/` is ignored by Git (`git check-ignore -q .better-env/` when inside a Git worktree) and not tracked in the index (`git ls-files .better-env`). Stop and warn the user if `.better-env/` is not ignored.
4. If the selected profile already exists, load its non-secret structure to preserve existing valid bindings and identify:
   - newly added contract resources missing a binding,
   - broken/invalid existing bindings, and
   - stale local bindings whose IDs are absent from `env-contract.toml` (report them; confirm before removing).

### 2. Safe local discovery (zero secret reads)

Probe only what is safe to inspect without leaking secrets or triggering remote execution:

- **Ambient env**: for `string` resources, test **presence only** via exit code (e.g., `test -n "${VAR:-}"`)—never print values, never run `env` or `printenv` dumps.
- **Dotenv files**: detect whether `.env` or `.env.local` exists on disk, and verify it is gitignored. Never `cat`, `grep`, or `source` `.env` files in the agent shell; let the repository's data-only parser report key presence by ID only.
- **Local paths**: check collaborator-suggested directories or standard local mounts (`path/to/model`, `/mnt/...`, user-named cache dirs) for existence and declared `markers`.
- **SSH and HTTPS**: never read `~/.ssh/config` into agent context and never invoke `ssh` automatically as a discovery probe. Ask the collaborator directly if a resource lives on a remote SSH host or HTTPS mirror.

### 3. Resolve each unbound resource (heterogeneous per resource)

Allow every resource to choose its own strategy independently:

1. **`ambient`** *(Collaborator B — already exported globally or via SLURM)*:
   - Record `strategy = "ambient"`, `var = "<ENV_VAR>"`. Do not duplicate the secret into `.env.local`.
2. **`dotenv`** *(Collaborator A — stored in a local `.env` file)*:
   - Record `strategy = "dotenv"`, `file = "<path>"`, `key = "<KEY>"`. Verify the dotenv file is gitignored and untracked. If the user needs to enter a new secret value, instruct them to edit `.env.local` directly rather than pasting secrets into chat when avoidable.
3. **`local-path`** *(Collaborators C & D — local disk or mounted NFS/cluster path)*:
   - Record `strategy = "local-path"`, `path = "<path>"`. Decide whether `base_dir` is `repo` or `profile` for relative paths.
4. **Explicit staging → `local-path`** *(Collaborators E & F — HTTPS mirror, SSH `host:/path`, or user-approved local tool)*:
   - Follow [references/staging-safety.md](references/staging-safety.md).
   - Execute staging **only with explicit collaborator confirmation** of destination path and transfer command:
     - **HTTPS mirror**: download to a sibling temp path, verify optional `sha256` or declared `markers`, then move atomically into the final local cache directory.
     - **SSH (`host:/path`)**: stage via `rsync` to a local/scratch directory (using existing host verification—never disabling `StrictHostKeyChecking`) or verify a collaborator-managed `sshfs` mount.
     - **Custom local tool** *(escape hatch: `op://`, SOPS, `module load`, custom URI)*: run the collaborator-approved local command once (or document the collaborator's local launch step) so runtime resolution still consumes a pure `ambient`, `dotenv`, or `local-path` binding.
   - Store the resulting pure `local-path` in `[bindings.<id>]` and record optional non-secret re-sync provenance in `[staging.<id>]` (never executed automatically at runtime).

### 4. Write profile atomically and materialize opt-in symlinks

1. Write `.better-env/profiles/<name>.toml` atomically inside verified non-symlink, non-world-writable `0700` directories (`.better-env` and `profiles`) with `0600` file permissions, rejecting symlinked destination files.
2. If `env-contract.toml` declares opt-in `symlink_path` entries and the collaborator approved workspace symlinks:
   - Verify the resolved parent directory stays inside repo root and outside `.agents/notes/` and `.agents/records/`, and that `symlink_path` is gitignored and untracked.
   - Allow creating or updating the symlink **only** when the destination does not exist or is already a symlink—never overwrite an existing regular file or directory (tracked or ignored).

### 5. Verify with `env-doctor`

Run the repository's headless doctor command (or `env-doctor`) with `--profile <name>` and confirm every required resource reports `OK` (with zero raw secret values printed). Remind SLURM/container users to run the same doctor command inside their job allocation (`BETTER_ENV_PROFILE=<name>`).
