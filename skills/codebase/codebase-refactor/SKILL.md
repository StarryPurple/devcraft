---
name: codebase-refactor
description: "Execute an approved brownfield codebase overhaul using invariant-first classification, frozen characterization tests, atomic formatting with .git-blame-ignore-revs, deterministic AST transforms, and autonomous leaf-first Mikado staging. Use after codebase-init produces an approved brownfield refactor plan, or for major invariant-preserving codebase restructuring."
---

# Invariant-First Brownfield Refactoring (`codebase-refactor`)

Transform a messy brownfield codebase into a formatted, statically checked, modular, and boundary-enforced repository without introducing silent regressions or trapping the tree in a broken half-migrated state.

Read [references/invariant-matrix.md](references/invariant-matrix.md) for behavior classification and characterization-test immutability rules, and [references/mikado-protocol.md](references/mikado-protocol.md) for the autonomous Mikado execution loop and escalation triggers.

## Inputs required

1. Target repository root.
2. Approved refactor plan from `codebase-init` (default `.agents/scratch/codebase-refactor.md`, or an explicit user-supplied plan path).
3. Explicit user approval to begin migration (plus explicit approval of any `submodule_owned` entries).

If no plan exists, route back to `codebase-init` first.

## Pre-flight checks (abort on failure)

1. **Clean working tree (exempting the refactor plan)**: run `git status --porcelain`. If unrelated modified or untracked files exist, stop and ask the user to commit or stash them first.
2. **Stale-plan check**: compare `git rev-parse HEAD` against `Source HEAD:` in the plan. If `HEAD` advanced, inspect the diff and re-confirm affected plan items before editing.
3. **Checkpoint branch**: create a dedicated branch (e.g., `refactor/codebase-governance`) so every phase is independently reviewable and revertible.
4. **Baseline health check**: run the repo's existing build and test commands before making any edit; record the exact baseline pass/fail state so pre-existing failures are never confused with refactor regressions.
5. **Submodule boundary check**: verify zero actions touch `shared` or `external` submodules. Any `owned` submodule runs its own pre-flight and child-first completion order.

## Risk-stratified execution phases

Commit after every completed phase (and every completed Mikado leaf) so rollback stays deterministic.

### Phase 1 — Upfront invariant grill & frozen characterization tests (Human gate)

Follow [references/invariant-matrix.md](references/invariant-matrix.md):

1. Grill the user **once** on every externally observable contract (public APIs, CLI flags/exit codes, serialized schemas, side effects, performance/concurrency bounds) plus any structural/interface contracts triaged from existing repository skills, and classify each—backed by actual compatibility evidence—into:
   - **Hard Invariant**: exact behavior must be preserved.
   - **Compatible Change**: may evolve via deprecation shim or expand-and-contract.
   - **Free to Redesign**: user explicitly authorizes breaking/rewriting (including superseding legacy skill conventions).
2. Write black-box characterization / golden-master tests pinning every **Hard Invariant** against the unmodified codebase.
3. Run the characterization suite on the unmodified tree and confirm all tests pass.
4. Present the invariant classification and characterization test summary to the user for approval, then commit them as the **frozen baseline commit**.
5. **Anti-circular-test rule**: treat frozen characterization tests as **read-only** for Phases 2–6. Never edit, weaken, skip, or mock away a frozen test to make a refactor pass without explicit user authorization.

### Phase 2 — Wire native harness, exclusions, and hooks

- Write approved `.editorconfig`, `.gitattributes` (excluding immutable archive/evidence directories), `.gitignore` (preserving existing ignore rules and negations such as `!.env*.example`, verified via `git check-ignore`), native formatter/linter/typechecker/hook configs (respecting sequential format-before-check ordering), and exclusion lists (`vendor/`, generated files, immutable archives, unowned submodules). Preserve any existing non-code contracts intact.
- Wire new lints and structural sensors initially in **baseline / ratchet** or advisory mode so legacy violations do not block formatting or early Mikado leaves.
- Verify build and frozen characterization tests pass, then commit.

### Phase 3 — Atomic mechanical formatting + `.git-blame-ignore-revs`

- Run configured AST-preserving formatters across all in-scope files in **one pure formatting commit** (zero logic, import-semantic, or structural edits mixed in).
- Verify idempotency (second format run yields empty diff) and run frozen characterization tests.
- Capture the full 40-character commit SHA of the formatting commit and append it (with a short description comment) to root `.git-blame-ignore-revs`. Commit `.git-blame-ignore-revs` immediately after.
- *(Exception: only if the user explicitly forbade a Big-Bang commit during the grill due to active parallel branches, configure diff-only staged formatting and record the deferral in the plan receipt.)*

### Phase 4 — Deterministic AST & safe lint transforms

- Apply deterministic, behavior-preserving transforms *before* LLM semantic edits: safe linter auto-fixes, `ast-grep` / native codemod rewrites, and `git mv` file relocations paired with deterministic import updates.
- Never run unsafe auto-fixes blindly without reviewing the diff against the invariant matrix.
- Snapshot remaining legacy lint and suppression counts into the repo's ratchet/baseline.
- Verify build and frozen characterization tests pass, then commit.

### Phase 5 — Autonomous Mikado structural refactoring

Follow [references/mikado-protocol.md](references/mikado-protocol.md):

- Execute directory/module restructuring, dependency-cycle breaking, god-module extraction (deep modules behind seams via Branch by Abstraction or Strangler Fig), error-contract cleanup, and single-source deduplication.
- Run the **Mikado leaf-first loop autonomously**: probe target goal → record blockers → revert to last green commit → implement leaf prerequisites → verify build + frozen tests → commit each green leaf.
- Do **not** interrupt the user for routine leaf commits. Escalate **only** on the explicit stop triggers in [references/mikado-protocol.md](references/mikado-protocol.md) (frozen-test conflict, unclassified external break, 2-attempt non-convergence, or cross-repo submodule break).

### Phase 6 — Lock-in, consumer sync, fresh verification, and receipt

1. Remove temporary migration seams/facades once all callers use the target boundary.
2. Tighten ratchets and flip approved boundary/structural sensors from advisory to hard-fail in local hooks and CI.
3. Update root `AGENTS.md` (via idempotent scoped update preserving unrelated host sections verbatim), `docs/architecture.md`, and affected subtree `**/AGENTS.md` files to match the shipped `HEAD` structure.
4. **Consumer skill sync**: scan repo-local `.agents/skills/*` (and any other in-scope instruction files identified during init) for broken paths, renamed commands, or user-approved superseded conventions; update only affected references in the same cutover commit without altering unrelated workflows.
5. Run the full native verification suite (format `--check`, lint, typecheck, boundary/AST sensors, secret scan, full test suite + frozen characterization tests) plus the host repo's documented verification entrypoint (or report uncovered checks if none exists) and confirm exit code `0`.
6. Run a fresh-context `codebase-review` pass over the architectural boundaries and invariants.
7. Finalize the refactor plan with a compact receipt (starting SHA, formatting SHA recorded in `.git-blame-ignore-revs`, remaining ratchet baseline if any, checks run): delete ephemeral `.agents/scratch/codebase-refactor.md` and record the receipt in the final commit message (or update a user-chosen tracked plan per the host repo's own `AGENTS.md` rules).

## Recursive submodule completion order

For `submodule_owned` repositories: complete Phases 1–6 and verify all gates inside each child repository first, confirm child commits are pushed (or notify the user that they are local-only), and update parent gitlink pointers last.
