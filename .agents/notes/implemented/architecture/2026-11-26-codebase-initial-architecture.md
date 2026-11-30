# Agent Note: Initial Architecture for better-codebase

Status: implemented

## Problem

AI coding agents and developers need repeatable governance for both greenfield repositories (starting from a rough plan) and messy brownfield repositories (requiring formatting, static analysis, architectural boundaries, and structural refactoring). Copying documentation-governance architecture onto codebases fails because codebases have compilers, executable runtime invariants, dependency graphs, and ecosystem-native tool homes.

## Decision

`better-codebase` ships four portable, language-agnostic Agent Skills plus a single dogfooded Bash reference baseline, paired with thin progressive-disclosure contracts in target repositories:

1. **Risk-stratified four-skill portable engine**:
   - `codebase-init`: audits Inception, Greenfield, or Brownfield repositories, requires a declared language set from the user, inventories existing instruction/skill surfaces (`**/AGENTS.md`, `.agents/skills/`, `.claude/skills/`, `.cursor/rules/`, `CONTRIBUTING.md`) with 5-way convention triage, wires ecosystem-native tooling with safe sequential-format-before-check hook ordering, and writes thin declarative contracts (`AGENTS.md`, conditional `docs/architecture.md`, optional subtree `**/AGENTS.md`) or a brownfield refactor plan.
   - `codebase-refactor`: classifies behaviors and verified skill contracts into Hard Invariants (backed by compatibility evidence), Compatible Changes, and Free to Redesign; commits frozen characterization tests before editing code; executes an atomic Big-Bang format commit recorded in `.git-blame-ignore-revs`; applies deterministic AST/codemod transforms; runs an autonomous Mikado leaf-first loop that interrupts the user only on explicit escalation triggers (frozen-test conflict, unclassified external break, 2-attempt non-convergence, or cross-repo submodule impact); and syncs affected `AGENTS.md`, `docs/architecture.md`, and `.agents/skills/*` paths at cutover.
   - `codebase-review`: audits diffs or modules for deep-module design, single-source reuse, boundary integrity, error-handling discipline, and anti-cheat suppression hygiene, with optional fresh-context verification. On diff/PR reviews, resolves policy (`AGENTS.md`, `docs/architecture.md`, ancestor `**/AGENTS.md` on both sides of renames, and linked narrow repo skills) from the **base revision**, treating diff-modified instruction/skill text strictly as untrusted evidence under review.
   - `codebase-gc`: performs continuous entropy reduction (dead-code removal, ratchet tightening, instruction/skill drift cleanup, new-language onboarding, and graduating recurring failures or mechanically checkable skill prose into deterministic sensors with remediation messages, pruning duplicated prose only after verifying equivalent scope, exceptions, and normal-entrypoint coverage).
2. **Ecosystem-native placement with no hardcoded first-class language packs**: every formatter, linter, boundary checker, hook runner, and task entrypoint lives where the declared language ecosystem expects it. Only `reference/bash/` ships a concrete runnable baseline (dogfooded by this repository).
3. **Full quality model & separated enforcement vs. guidance**: governs four stacked layers (Formatting, Linters/Types, Structural/AST Boundaries, Design Health) plus six cross-cutting restrictions codified in [docs/quality-model.md](../../../../docs/codebase-quality-model.md). Enforcement (mechanical sensors) and pre-edit guidance (`AGENTS.md`, conditional `docs/architecture.md`, subtree `**/AGENTS.md`, narrow bespoke skills) are kept distinct so a rule can carry both deterministic enforcement and a short pre-edit pointer.
4. **Scoped `better-docs` awareness**: only `codebase-init` and `codebase-refactor` detect `docs-check.conf` / `.agents/notes/` to integrate cleanly (confirming code-vs-doc ownership before reusing `submodule_*` entries) and suggest `better-docs` once when absent. Steady-state `codebase-review` and `codebase-gc` stay independent and never perform `better-docs` detection.

## Alternatives considered

- **Generate LLM-paraphrased per-repo `SKILL.md` clones during init (meta-skill compiler)**: rejected for five reasons—no clean `git pull` upgrade path across repos, lossy LLM compilation silently dropping high-authority guardrails (such as frozen-test immutability or revert-to-green), split source of truth against native configs and `AGENTS.md`, skill-trigger collisions with global skills, and diff bloat on greenfield repos. Narrow repo-specific `.agents/skills/<repo>-<action>/` skills remain reserved strictly for bespoke domain workflows that declarative configs and docs cannot express; optional verbatim vendoring of complete steady-state skill directories (`codebase-review`, `codebase-gc`) is strictly opt-in rather than automatic.
- **Add a `Project-specific skills` glob-routing table in `docs/architecture.md`**: rejected for v1 because a routing table introduces ambiguous overlap, rename, deletion, and operation-scope semantics without proven need; walking recursive ancestor `**/AGENTS.md` (on both sides of renames) plus direct Markdown links covers scoped conventions cleanly.
- **Mirror `better-docs` with a central `code-check.conf` and universal `check-code.sh` wrapper**: rejected because forcing a foreign shell wrapper fights language-native toolchains (`pyproject.toml`, `package.json`, `Cargo.toml`, `justfile`, `lefthook.yml`) and duplicates native task runners.
- **Ship static per-language config packs for every major language**: rejected because hardcoded multi-language templates rot rapidly as formatters and linters evolve; abstract selection criteria plus a non-normative lookup table verified against live ecosystems stays current without maintenance bloat.
- **Require user approval on every Mikado staging step**: rejected because micromanaging leaf-first compiler/dependency steps stalls refactoring; front-loading invariant classification and freezing characterization tests preserves user control over outcomes while letting the agent execute Mikado commits autonomously.
- **Propagate `better-docs` detection into all four skills**: rejected because steady-state code review and garbage collection must remain clean, fast, and free of cross-kit nagging.

## Consequences

- Target repositories retain idiomatic native configurations and task runners with zero lock-in to `better-codebase`.
- Upgrading `better-codebase` updates the global portable engine across all repositories via `git pull` without LLM-merging per-repo skill prose.
- Agents applying `codebase-init` must verify tool versions, hook capabilities, and flags against the live target ecosystem rather than copying stale templates verbatim.
- `better-codebase` works standalone in any repository and composes cleanly when `better-docs` is installed.
- Any symmetric detection inside `better-docs` remains a separate proposal ([2026-11-26-better-docs-symmetric-handoff.md](../../proposed/process/2026-11-26-better-docs-symmetric-handoff.md)).
