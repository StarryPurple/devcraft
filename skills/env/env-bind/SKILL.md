---
name: env-bind
description: "Onboard a collaborator's machine or cluster profile against .config/devcraft.toml [env] by safely probing local environment presence and paths, running explicit collaborator-approved staging (HTTPS mirror downloads, SSH rsync/sshfs, or local tools), and atomically writing a gitignored local profile under .devcraft/profiles/. Use when setting up a fresh clone, switching to a new machine/cluster, or reconciling newly added resources after git pull."
---

# Bind Machine-Local Resources (`env-bind`)

Map every resource in `.config/devcraft.toml` (`[env.resources]`) to how **this collaborator on this machine** accesses it—producing a pure, gitignored local profile that runtime code and `env-doctor` evaluate deterministically with zero network or shell side effects.

Read [references/staging-safety.md](references/staging-safety.md) before probing secrets, staging from HTTPS mirrors or SSH hosts, or writing profiles on shared filesystems.

## Scope and write authority

- **Allowed writes**: gitignored local profile under `.devcraft/profiles/<name>.toml` (or `.json` in JSON-mode repos), collaborator-chosen local cache directories outside Git tracking, and opt-in gitignored workspace symlinks declared in `.config/devcraft.toml` (`[env.resources]`).
- **Forbidden writes**: never edit `.config/devcraft.toml`, `AGENTS.md`, application source code, or any other tracked files during `env-bind` (route contract edits to `env-evolve`). Never write inside immutable archive directories or submodule trees.

## Workflow

### 1. Read contract and choose profile

1. Read `.config/devcraft.toml` (or `.config/devcraft.json`) `[env]`. Abort with a clear message if `[env]` is absent (instruct the user to run `env-init` first).
2. Confirm the target profile name (`default` for a single-machine checkout, or a descriptive name such as `laptop`, `lab-gpu`, `slurm-cluster` when a shared `$HOME` or NFS checkout spans multiple environments). Never rely on hostname heuristics across login and compute nodes.
3. Verify `.devcraft/` is ignored by Git (`git check-ignore -q .devcraft/` when inside a Git worktree) and not tracked in the index (`git ls-files .devcraft`). Stop and warn the user if `.devcraft/` is not ignored.
4. If the selected profile already exists, load its non-secret structure to preserve existing valid bindings and identify newly added contract resources, broken bindings, and stale bindings absent from `[env.resources]`.

### 2. Safe local discovery (zero secret reads)

Probe only what is safe to inspect without leaking secrets or triggering remote execution:

- **Ambient env**: for `string` resources, test **presence only** via exit code (`test -n "${VAR:-}"`)—never print values or run `env` / `printenv` dumps.
- **Dotenv files**: detect whether `.env` or `.env.local` exists on disk and verify it is gitignored. Never `cat`, `grep`, or `source` `.env` files in the agent shell; let the data-only parser report key presence by ID only.
- **Local paths**: check collaborator-suggested directories or standard local mounts for existence and declared `markers`.
- **SSH and HTTPS**: never read `~/.ssh/config` into agent context and never invoke `ssh` automatically as a discovery probe. Ask the collaborator directly if a resource lives on a remote SSH host or HTTPS mirror.

### 3. Resolve each unbound resource (heterogeneous per resource)

Allow every resource to choose its own strategy independently:

1. **`ambient`** *(already exported globally or via SLURM)*: record `strategy = "ambient"`, `var = "<ENV_VAR>"`.
2. **`dotenv`** *(stored in a local `.env` file)*: record `strategy = "dotenv"`, `file = "<path>"`, `key = "<KEY>"`. Verify the dotenv file is gitignored and untracked; instruct the user to edit `.env.local` directly rather than pasting secrets into chat.
3. **`local-path`** *(local disk or mounted NFS/cluster path)*: record `strategy = "local-path"`, `path = "<path>"` (confirming `base_dir` as `repo` or `profile`).
4. **Explicit staging → `local-path`** *(HTTPS mirror, SSH `host:/path`, or user-approved local tool)*: follow [references/staging-safety.md](references/staging-safety.md), staging via temp sibling path + atomic move only after explicit collaborator confirmation, then store the resulting pure `local-path` in `[bindings.<id>]` and optional provenance in `[staging.<id>]`.

### 4. Write profile atomically and materialize opt-in symlinks

1. Write `.devcraft/profiles/<name>.toml` atomically inside verified non-symlink, non-world-writable `0700` directories (`.devcraft` and `profiles`) with `0600` file permissions, rejecting symlinked destination files.
2. If `[env.resources]` declares opt-in `symlink_path` entries and the collaborator approved workspace symlinks, verify the target stays inside repo root, outside `.agents/notes/` and `.agents/records/`, and is gitignored and untracked—never overwriting an existing regular file or directory.

### 5. Verify with `env-doctor`

Run the repository's headless doctor command with `--profile <name>` and confirm every required resource reports `OK` (zero raw secret values printed). Remind SLURM/container users to run the same doctor command inside their job allocation (`DEVCRAFT_ENV_PROFILE=<name>`).
