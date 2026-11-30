# Agent Note: Symmetric better-codebase Handoff in better-docs

Status: proposed

## Problem

`better-codebase` detects and preserves `better-docs` during `codebase-init` and `codebase-refactor`, but `better-docs` (`doc-bootstrap` and `doc-migrate`) does not yet detect an existing `better-codebase` harness. Running `doc-bootstrap` after `codebase-init` can overwrite code-governance sections in `AGENTS.md`, collide on `BD010` budgets, or leave doc checks disconnected from the repository's native hook runner.

## Proposal

Apply three minimal, symmetric updates to `~/.local/share/better-docs` scoped strictly to `doc-bootstrap`, `doc-migrate`, and optionally `gates/check-docs.sh`:

1. **Preserve code-governance surfaces (`doc-bootstrap`, `doc-migrate`)**: detect existing code-governance blocks in `AGENTS.md`, `lefthook.yml`/`.pre-commit-config.yaml`, and architecture/code-convention docs; preserve them and budget `AGENTS.md` accordingly.
2. **One-time suggestion (`doc-bootstrap`, `doc-migrate` only)**: when inspecting a code repository (not a pure docs/knowledge repository) with no detected code harness, emit one non-blocking suggestion to initialize with `better-codebase`. Never add detection or suggestions to `prose-standard`, `doc-garden`, or `doc-verify`.
3. **Hook-friendly invocation (`gates/check-docs.sh`, optional)**: add a `--staged` (or changed-files) fast path so native hook runners (`lefthook`, `prek`) execute doc checks alongside code linters in one pipeline.

## Alternatives considered

- **Tightly couple `better-docs` and `better-codebase` into one monorepo kit**: rejected because pure documentation/research repositories do not need code-refactoring skills, and code repositories should be able to adopt `better-codebase` standalone.
- **Keep handoff one-directional (only in `better-codebase`)**: rejected because users frequently run `doc-bootstrap` second on an already-initialized code repository.

## Acceptance criteria

- Running `doc-bootstrap` on a repository already initialized by `codebase-init` preserves code commands, architecture links, and hook files without manual merge repair.
- `prose-standard`, `doc-garden`, and `doc-verify` contain zero references to `better-codebase`.
- All existing conformance tests in `better-docs/gates/conformance/run.sh` continue to pass alongside new regression fixtures.

## Risks

- Adding cross-kit suggestions risks nagging users who intentionally manage code tooling manually; mitigate by emitting the suggestion at most once during bootstrap/migration and never failing checks on it.
