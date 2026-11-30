# Brownfield Migration Protocol (`env-evolve`)

Follow this protocol when migrating an existing repository with scattered environment reads, hardcoded local paths, or ad-hoc `.env` loading onto `env-contract.toml` and a single owning consumption surface.

## Pre-flight checks

1. Confirm an approved migration plan from `env-init` exists and check its `Source HEAD:` SHA against current `git rev-parse HEAD`. If files in scope changed since the plan was drafted, inspect the diff before editing.
2. Verify no tracked secret-bearing `.env` files exist in the index (`git ls-files`). If a real secret is already tracked in Git history, stop and warn the user to untrack (`git rm --cached`) and rotate the credential before proceeding; adding a `.gitignore` line alone does not remove tracked files or commit history.
3. Stop at every submodule boundary (`.gitmodules` and index gitlinks). Never search or edit inside unowned submodules.

## Staged migration order

Execute in small, independently verifiable batches:

1. **Batch 1 — Shared contract and ignore floor**:
   - Write the selected contract file (`env-contract.toml` or `env-contract.json`; zero raw secrets, zero private hostnames/paths).
   - Update `.gitignore` idempotently with `.better-env/` and `.env.local` (plus any approved `symlink_path` entries), preserving existing ignore rules and negations (such as `!.env*.example`); verify with `git check-ignore` and `git ls-files`.
   - If the plan approved verbatim vendoring of steady-state skills (`env-bind`, `env-doctor`), copy their complete directories (`SKILL.md` plus `references/`) into `.agents/skills/` and verify links.
   - Validate the contract schema cleanly before touching application code.
2. **Batch 2 — Single owning consumption surface**:
   - Extend the existing config owner (`Hydra`, `Kedro`, `pydantic-settings`, or settings module) or introduce the approved thin owning module.
   - Add unit tests with synthetic fixtures (ambient, dotenv, local-path, missing required, optional missing, secret non-leakage in error messages).
3. **Batch 3 — Call-site migration**:
   - Replace scattered `os.environ` / `process.env` reads and hardcoded local paths (`/home/...`, `/mnt/...`, `/scratch/...`) with calls to the single owning module.
   - Preserve public CLI flags and backward-compatible environment variable names where the migration plan marks them as compatibility contracts.
   - Do not rewrite test fixtures or documentation examples that intentionally use synthetic paths.
4. **Batch 4 — Standing instructions and verification**:
   - Update canonical `AGENTS.md` (not `CLAUDE.md`) via an idempotent scoped update with a concise 1–3 line pointer to the selected contract filename (`[env-contract.toml](env-contract.toml)` or `[env-contract.json](env-contract.json)`) and the doctor command.
   - Run the repository's native formatter, linter, typechecker, unit tests, and the host repo's documented verification entrypoint (or report uncovered checks if none exists). Confirm zero regressions.

## Stop conditions

- Stop and escalate if a call site mutates `os.environ` dynamically at runtime or relies on implicit shell interpolation in `.env` files not covered by the approved parser.
- Stop and escalate if moving a hardcoded path into `env-contract.toml` reveals a private hostname or credential embedded in source code—redact it, replace with a logical resource ID, and advise secret rotation.
