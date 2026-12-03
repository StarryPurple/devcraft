---
name: codebase-init
description: "Audit a repository, evaluate whether codebase governance adds value (or recommend skipping), require the declared project language set, and wire ecosystem-native formatting, linting, boundary sensors, hooks, and thin architecture contracts (in Minimal, Incremental, or Full Refactor brownfield tiers). Use for evolving executable codebases; skip for pure docs/spec repos or repos already running a healthy native harness."
---

# Initialize Codebase Governance (`codebase-init`)

Establish ecosystem-native formatting, linting, structural boundaries, hooks, and thin progressive-disclosure contracts without forcing foreign wrappers, hardcoded language packs, or LLM-paraphrased copies of `codebase-*` skills onto target repositories.

Read [references/grill-protocol.md](references/grill-protocol.md) for the interactive discovery sequence, [references/selection-rubric.md](references/selection-rubric.md) for language-agnostic tool and sensor criteria, and [references/ecosystem-lookup.md](references/ecosystem-lookup.md) for non-normative idiomatic tooling defaults.

## Mode detection

Classify the target root before proposing changes:

1. **Inception (empty directory or rough plan only)**:
   - Do not fail inspection on a missing `.git` directory or empty folder. Offer `git init` if absent.
   - Wire the universal stack-agnostic floor (`.editorconfig`, `.gitattributes`, `.gitignore`) plus native configs only for languages the user explicitly declares now.
   - Never generate speculative source trees, empty module skeletons, or bloated lint overrides before code exists.
2. **Greenfield (converged architecture plan, little or no code)**:
   - Wire the universal repo floor (`.editorconfig`, `.gitattributes`, `.gitignore`), native toolchain pinning, formatters, linters/typecheckers, hook runner, and coarse module-boundary rules matching the declared architecture.
   - Keep architectural contracts declarative (layer table + ownership map in `docs/architecture.md` or an equivalent existing doc, linked from `AGENTS.md`) without premature abstractions.
3. **Brownfield (existing source code, legacy configs, or structural debt)**:
   - Run **read-only first**. Make zero edits to source code or existing configs during inspection.
   - Choose the right adoption tier with the user rather than forcing a full overhaul:
     - **Minimal Adoption**: wire universal floor + native formatter/linter/hook + baseline/ratchet without rewriting legacy modules (may apply directly once approved).
     - **Incremental Hardening**: tighten selected Core directories or new diffs progressively while leaving Frontier/legacy code on a baseline.
     - **Full Refactor**: output a reviewable read-only **refactor plan** and target harness draft for `codebase-refactor`, then stop for approval.

## Workflow

### 1. Read-only inspection

Inspect the target repository without mutating files:

1. **Git and submodule state**: check `git rev-parse --is-inside-work-tree`, `git status --short`, `HEAD` SHA, and `.gitmodules` (including nested submodules). Treat every gitlink as **default-closed** until classified by the user.
2. **Language, hook, and toolchain inventory**: detect manifest files (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `CMakeLists.txt`, `Makefile`, `justfile`, `mise.toml`, `*.sh`, etc.), existing config/resource contracts, existing formatter/linter configs, existing hook runners (`lefthook.yml`, `.pre-commit-config.yaml`, `.husky/`), CI workflows, and documented check/test commands.
3. **Existing instruction and skill inventory**: walk **all** nested `**/AGENTS.md` and `**/CLAUDE.md` files, plus `.agents/skills/*/SKILL.md`, `.claude/skills/*`, `.cursor/rules/*`, `CONTRIBUTING.md`, and any existing architecture doc. Record each discovered convention's **source path, scope, and authority** (team contract vs. tool-specific hint vs. historical workflow).
4. **Exclusion & boundary inventory**: identify vendored trees (`vendor/`, `third_party/`, `node_modules/`), generated files (`*.pb.*`, `dist/`, `build/`, migrations, lockfiles), immutable archive/evidence directories (e.g. sealed archives with checksum manifests), binary fixtures, and any Core vs. Frontier (experimental) split.

### 1b. Step 0 — Applicability gate (Apply vs. Skip)

Before grilling or scaffolding, evaluate whether adding `devcraft` codebase governance adds net value over existing tooling:

- **Recommend `Skip`**: if the repository is pure docs/specs/knowledge, a throwaway experiment script, or already maintains a healthy native formatter/linter/typecheck/CI harness with no structural debt. State the reason clearly and **stop without writing files** unless the user explicitly chooses to proceed.
- **Downgrade or Offboard**: if the `codebase` pillar is already installed and the user wants to remove specific sensors or detach it completely, route to `devcraft-reconcile` (`downgrade` / `offboard`) rather than deleting configs ad hoc.
- **Recommend `Apply`**: propose the appropriate mode/tier (Greenfield/Inception, or Brownfield **Minimal Adoption** / **Incremental Hardening** / **Full Refactor**) and present a ready-to-apply default configuration.

### 2. Conditional discovery grill

Follow [references/grill-protocol.md](references/grill-protocol.md):

1. **Require the declared language set first**: confirm every language the project uses or plans to use (in brownfield, propose the detected set and ask for additions/removals). Treat Bash as the fallback only when a repo is shell-only or has no native task runner.
2. **Triage existing skill and instruction conventions**: ask whether the user relies on any external/global coding or framework skills for this repo, and classify every relevant discovered convention into one of five explicit outcomes:
   - **Absorb into sensor**: promote a mechanically checkable rule into a native linter, boundary check, or AST rule.
   - **Adopt in architecture/subtree docs**: preserve a structural or ownership rule in `docs/architecture.md` or a subtree `**/AGENTS.md` (linking the owning skill instead of duplicating its workflow).
   - **Resolve conflict explicitly**: decide whether an existing skill's legacy convention stays or is superseded (and updated during `codebase-refactor` Phase 6).
   - **Link workflow-only**: leave narrow bespoke workflows intact and link them from relevant architecture or subtree docs.
   - **Retain in place / ignore**: leave tool-specific, personal, or out-of-scope rules untouched without elevating them into team policy.
3. **Confirm adoption tier, native tools, and hooks**: apply [references/selection-rubric.md](references/selection-rubric.md) and verify candidates from [references/ecosystem-lookup.md](references/ecosystem-lookup.md) against live versions. Preserve an existing healthy hook runner via idempotent updates; sequence mutating formatters before read-only checks, parallelize only independent read-only checks where the runner supports it, and keep any existing host checks (such as doc or static contract checks) in their appropriate stage.
4. **Confirm architecture, exclusions, and submodules**: lock coarse layer/module dependency rules (including any Core vs. Frontier boundary for research repos), generated/vendored/immutable-archive exclusions, and submodule classifications (`owned`, `shared`, `external`).
5. **Brownfield Full Refactor only — preview invariants and test oracle**: identify existing test/build commands and candidate external contracts for `codebase-refactor` to verify and classify.

### 3. Apply or output plan (write boundary by mode)

Never generate LLM-paraphrased copies of `codebase-*` skills inside target repositories, and do not vendor skills automatically. (If the user explicitly requests self-contained vendored steady-state skills for collaborators, copy the complete `codebase-review` and/or `codebase-gc` directories—`SKILL.md` plus `references/`—verbatim, pin the kit version, and document that repo-local `.agents/skills/` overrides global installs; never vendor `codebase-init` or `codebase-refactor`.)

- **Inception / Greenfield / Brownfield Minimal Adoption or Incremental Hardening (write and verify)**:
  1. Update the universal repo floor idempotently: `.editorconfig`, `.gitattributes` (excluding immutable archive/evidence directories), and `.gitignore` (ignoring `.agents/scratch/`, `.env`, and `.env.*` while preserving existing ignore rules and negations such as `!.env*.example`; verify effective behavior with `git check-ignore` and `git ls-files`).
  2. Write ecosystem-native toolchain pinning, formatter, linter/typechecker, boundary sensor, secret-scan (exempting exact checksum manifests rather than whole archive directories), and hook configs in their native homes—preserving any existing config/resource owner module rather than introducing a competing wrapper. For **Incremental Hardening**, tighten lints/types/boundaries on the user-approved Core directories or new diffs while keeping untouched legacy or Frontier code on a baseline/ratchet.
  3. Write or update a lean `docs/architecture.md` (or preserve an equivalent existing architecture doc) containing only conditional sections that carry real repo truth not already owned elsewhere (layer/boundary table, Core vs. Frontier boundary if applicable, golden principles & domain invariants, generated-file rebuild rules & exclusions, direct links to any narrow bespoke skills). Put directory-scoped rules in subtree `**/AGENTS.md` files rather than root `AGENTS.md`.
  4. Update or create root `AGENTS.md` (with `CLAUDE.md -> AGENTS.md` symlink; if a regular `CLAUDE.md` with unique rules exists, merge first) via an **idempotent scoped update** preserving all unrelated host sections verbatim: repository layout, unified check/format/test commands, conditional read trigger pointing to `docs/architecture.md` (and any subtree `**/AGENTS.md`), and triggers to `codebase-review` and `codebase-gc`.
  5. Run every configured local check command plus the host repo's documented verification entrypoint (or report uncovered checks if none exists) and confirm exit code `0`. Report any optional/uninstalled tools explicitly instead of silently skipping them.

- **Brownfield Full Refactor (read-only output)**:
  1. Do not overwrite existing configs or reformat code yet.
  2. Write the refactor plan as plain Markdown to gitignored `.agents/scratch/codebase-refactor.md` (after verifying `.agents/scratch/` is gitignored), or to an explicit user-chosen tracked path conforming to the host repo's own `AGENTS.md` rules.
  3. Required plan contents:
     - Pinned `Source HEAD: <sha>` and working-tree status.
     - Declared language set, approved ecosystem-native tool stack, hook ordering, and config placement map.
     - Discovered instruction/skill convention inventory (source, scope, authority, and 5-way triage outcome).
     - Exclusion list (vendored, generated, immutable archives, `submodule_shared`, `submodule_external`) and approved `submodule_owned` entries (path, repo ID, starting SHA).
     - Target architecture map (layers, Core vs. Frontier boundary if applicable, allowed dependency directions, golden principles, subtree `**/AGENTS.md` scopes) and structural hotspot inventory.
     - Preliminary list of observable behaviors/APIs and skill-declared contracts for `codebase-refactor` to verify and classify.

### 4. Stop for approval

In Brownfield Full Refactor mode, present the proposed harness configs and refactor plan and stop. Do not run formatting, codemods, or structural refactors until the user approves the plan and invokes `codebase-refactor`.
