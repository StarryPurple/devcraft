---
name: env-evolve
description: "Apply approved shared changes to env-contract.toml (adding or retiring resources, updating markers or digests) and execute approved brownfield migrations that replace scattered environment reads and hardcoded local paths with the repository's single owning consumption surface. Use when evolving a repository's shared resource contract or executing an env-init migration plan."
---

# Evolve Shared Contract and Migrate Consumers (`env-evolve`)

Own all shared repository edits to `env-contract.toml`, `.gitignore`, additive `AGENTS.md` triggers, and application consumer migrations—keeping machine-local profile edits strictly separated in `env-bind`.

Read [references/migration-protocol.md](references/migration-protocol.md) before executing a brownfield migration or retiring shared resources.

## Scope and write authority

- **Allowed writes**: `env-contract.toml` (or `env-contract.json`), the repository's single owning consumption module, refactored call sites replacing scattered env reads and hardcoded paths, additive `.gitignore` entries, and canonical `AGENTS.md` pointers.
- **Forbidden writes**: never write or overwrite collaborator profiles under `.better-env/profiles/` or `.env.local` (delegate local binding to `env-bind`). Never edit `.agents/notes/archived/`, concluded `.agents/records/`, vendored trees, or `shared`/`external` submodules.
- **Plan gate for broad brownfield migrations**: require an approved `env-init` migration plan before refactoring multiple modules across a brownfield codebase.
- **No sibling suggestions**: `env-evolve` never suggests installing `better-docs` or `better-codebase`.

## Workflows

### Mode A — Add or update a shared resource

1. Confirm the resource's logical ID, `type` (`string | file | directory`), `required`, `sensitive`, optional `role`, `consumer_key`, bounded validation (`markers`, optional `sha256`), and non-sensitive public provenance (`description`, `upstream`, `revision`). Reject private hostnames, URL credentials, or personal paths.
2. Update `env-contract.toml` and expose the resource through the repository's single owning consumer module (never adding scattered `os.environ` or hardcoded path reads).
3. If `symlink_path` is added, verify it stays inside repo root, does not enter `.agents/notes/` or `.agents/records/`, does not conflict with a tracked file, and is added to `.gitignore`.
4. Run contract schema validation, the repository's native formatter/linter/tests, and `./scripts/check-docs.sh` (when present).
5. Remind collaborators to run `env-bind` after pulling to bind the new resource locally.

### Mode B — Retire a shared resource

1. Search the repository (excluding vendored trees and closed submodules) for every reference to the resource ID, `consumer_key`, and `symlink_path`.
2. Confirm zero active callers remain before removing the entry from `env-contract.toml` and the owning consumer module.
3. Keep collaborator local profiles untouched—`env-doctor` will surface the retired ID safely as an advisory `BE020` warning until each collaborator prunes it via `env-bind`.

### Mode C — Execute an approved brownfield migration

Follow [references/migration-protocol.md](references/migration-protocol.md):

1. Verify the approved `env-init` plan matches current `HEAD` (or re-verify touched files if `HEAD` moved) and confirm the working tree is clean.
2. Land the shared contract (`env-contract.toml`), additive `.gitignore` entries, and the single owning consumer module first.
3. Migrate scattered env reads and hardcoded local paths incrementally in small, testable batches without altering unrelated business logic.
4. Update canonical `AGENTS.md` (never the `CLAUDE.md` symlink) additively with a 1–3 line pointer, preserving `better-docs` and `better-codebase` sections verbatim and keeping gitignored paths in backticks.
5. Run the repository's native format/lint/test suite, contract schema check, and `./scripts/check-docs.sh` (when present). If the migration plan lived under `.agents/notes/proposed/`, remind the user (or update per `better-docs` lifecycle rules if requested) to transition or archive the note once landed.
6. Instruct the user to run `env-bind` and `env-doctor` to verify their local profile against the migrated code.
