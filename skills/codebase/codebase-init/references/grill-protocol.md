# Interactive Grill Protocol (`codebase-init`)

Use this protocol during `codebase-init` to lock down project languages, native tooling, existing skill conventions, architectural boundaries, and exclusions before writing files or producing a brownfield refactor plan.

## Core rules

1. **Detect first, propose defaults, then grill.** Present concrete findings from read-only inspection and ask only where engineering judgment or preference decides.
2. **Require the language set first.** Every tool choice, native config placement, hook command, and boundary sensor depends on the declared languages.
3. **Skip inapplicable branches.** Do not ask about submodule boundaries when `.gitmodules` is absent; do not ask about legacy linter migration on an Inception repo.
4. **Never elevate personal or historical hints silently.** Record each discovered rule's source, scope, and authority, and confirm before adopting it as repository policy.
5. **Never invent speculative code.** In Inception/Greenfield repos with only a rough plan, lock conventions and coarse boundaries—defer fine-grained module layouts until real features materialize.

## Grill sequence

### Round 1 — Languages, runtime, and placement (always first)
- **Declared language set**: confirm all target languages (for brownfield, verify detected languages and ask whether any legacy language is being retired or a new one added).
- **Toolchain pinning & task runner**: confirm the native version manager/manifest (`mise.toml`, `pyproject.toml`, `package.json`, `rust-toolchain.toml`, etc.) and preferred single-command entrypoint (`justfile`, `Makefile`, `package.json` scripts, `cargo xtask`, or Bash `scripts/` fallback).
- **Git hook runner & ordering**: preserve an existing healthy hook runner if present, or confirm `lefthook`, `prek` (`.pre-commit-config.yaml`), native hooks, or CI-only. Confirm sequential format-before-check ordering and keep any existing host verification hooks in their appropriate stage.

### Round 2 — Quality depth, architecture, and existing skill conventions
- **Layer 1 & 2 (Format + Lint/Type)**: propose modern ecosystem-native defaults verified via [ecosystem-lookup.md](ecosystem-lookup.md) and [selection-rubric.md](selection-rubric.md); confirm strictness (standard vs. strict typecheck + complexity ceilings).
- **Layer 3 (Boundaries & custom sensors)**: ask for the coarse dependency model (e.g., `cli -> core -> storage`, workspace crates, package tags), any project-specific forbidden patterns, and whether directory-specific conventions warrant subtree `**/AGENTS.md` files.
- **Existing & external skill conventions**: present any conventions discovered across `**/AGENTS.md`, `.agents/skills/`, `.claude/skills/`, `.cursor/rules/`, and `CONTRIBUTING.md`, ask whether any global/external coding or framework skills also apply to this repo, and confirm the 5-way triage (*Absorb into sensor*, *Adopt in architecture/subtree docs*, *Resolve conflict explicitly*, *Link workflow-only*, or *Retain in place / ignore*).
- **Cross-cutting restrictions**: confirm secret scanning (`gitleaks` or equivalent), suppression-reason enforcement, and generated/vendored exclusion paths.

### Round 3 — Topology and brownfield handoff (conditional)
- **Submodules** (only if `.gitmodules` exists): classify every gitlink as `owned`, `shared`, or `external` (default-closed).
- **Brownfield adoption tier & test oracle** (brownfield only): confirm Minimal Adoption vs. Incremental Hardening vs. Full Refactor, existing build/test commands, whether atomic Big-Bang formatting + `.git-blame-ignore-revs` is acceptable for active branches, and which public surfaces (CLIs, APIs, file schemas, library exports) have real compatibility obligations requiring invariant pinning during `codebase-refactor`.

## Exit criterion

Stop grilling once the declared language set, native tool placement and hook ordering, existing-skill triage, exclusion/submodule boundaries, and target architecture contract are confirmed. In Inception/Greenfield, apply and verify the harness; in Brownfield, write the refactor plan and wait for explicit approval before invoking `codebase-refactor`.
