---
name: env-evolve
description: "Apply approved shared changes to .config/devcraft.toml [env] (adding or retiring resources, updating markers or digests) and execute approved brownfield migrations that replace scattered environment reads and hardcoded local paths with the repository's single owning consumption surface. Use when evolving a repository's shared resource contract or executing an env-init migration plan."
---

# Evolve Shared Contract and Migrate Consumers (`env-evolve`)

Own all shared repository edits to `.config/devcraft.toml` (`[env]`), `.gitignore`, additive `AGENTS.md` triggers, and application consumer migrations—keeping machine-local profile edits strictly separated in `env-bind`.

Read [references/migration-protocol.md](references/migration-protocol.md) before executing a brownfield migration or retiring shared resources.

## Scope and write authority

- **Allowed writes**: `[env]` section in `.config/devcraft.toml` (or `.config/devcraft.json`, preserving `[docs]` if present), the repository's single owning consumption module, refactored call sites replacing scattered env reads and hardcoded paths, additive `.gitignore` entries, and canonical `AGENTS.md` pointers.
- **Forbidden writes**: never write or overwrite collaborator profiles under `.devcraft/profiles/` or `.env.local` (delegate local binding to `env-bind`). Never edit `.agents/notes/archived/`, concluded `.agents/records/`, vendored trees, or `shared`/`external` submodules.
- **Plan gate for broad brownfield migrations**: require an approved `env-init` migration plan before refactoring multiple modules across a brownfield codebase.
- **Full pillar removal**: `env-evolve` retires individual resources inside an active contract; to detach the `env` pillar completely from a repository, route to `devcraft-reconcile` (`offboard`).

## Workflows

### Mode A — Add or update a shared resource

1. Confirm the resource's logical ID, `type` (`string | file | directory`), `required`, `sensitive`, optional `role`, `consumer_key`, bounded validation (`markers`, optional `sha256`), and non-sensitive public provenance (`description`, `upstream`, `revision`). Reject private hostnames, URL credentials, or personal paths.
2. Update `.config/devcraft.toml` (`[env.resources.<id>]`) and expose the resource through the repository's single owning consumer module.
3. If `symlink_path` is added, verify it stays inside repo root, does not enter `.agents/notes/` or `.agents/records/`, does not conflict with a tracked file, and is added to `.gitignore`.
4. Run contract schema validation, the owning module's invariant unit tests, and the host repo's documented verification entrypoint.
5. Remind collaborators to run `env-bind` after pulling to bind the new resource locally.

### Mode B — Retire a shared resource

1. Search the repository (excluding vendored trees and closed submodules) for every reference to the resource ID, `consumer_key`, and `symlink_path`.
2. Confirm zero active callers remain before removing the entry from `[env.resources]` and the owning consumer module.
3. Keep collaborator local profiles untouched—`env-doctor` will surface the retired ID safely as an advisory `BE020` warning until each collaborator prunes it via `env-bind`.

### Mode C — Execute an approved brownfield migration

Follow [references/migration-protocol.md](references/migration-protocol.md):

1. Verify the approved `env-init` plan matches current `HEAD` and confirm the working tree is clean (exempting the plan file itself).
2. Land `.config/devcraft.toml` (`[env]`), idempotent `.gitignore` entries (`.devcraft/`, `.env.local`), and the minimal language-native owning consumer module (plus its invariant unit tests) first.
3. Migrate scattered env reads and hardcoded local paths incrementally in small, testable batches without altering unrelated business logic.
4. Update canonical `AGENTS.md` (never `CLAUDE.md`) via an **idempotent scoped update** (1–3 lines), preserving all unrelated host sections verbatim and keeping gitignored paths in backticks.
5. Run contract validation, the repository's native format/lint/test suite, and the host repo's documented verification entrypoint. Clean up ephemeral `.agents/scratch/env-migration.md`.
6. Instruct the user to run `env-bind` and `env-doctor` to verify their local profile against the migrated code.
