# Codebase Quality Model and Placement Contract

This document defines what the `devcraft` `codebase` pillar considers a healthy repository across four stacked quality layers, six cross-cutting restrictions, progressive-disclosure guidance, and ecosystem-native placement rules.

## Definition of a good codebase

A good codebase is **legible, modular, and self-defending**: a human or AI agent can locate where a change belongs quickly, modify it without unintended side effects, and receive fast, deterministic feedback with actionable fix instructions whenever a project rule is violated.

## Four stacked quality layers

| Layer | Responsibility | Mechanical tools / sensors | What it eliminates |
| :--- | :--- | :--- | :--- |
| **1. Formatting** | Deterministic whitespace, indentation, line wrapping, import order | `.editorconfig`, `.gitattributes`, language-native formatter, optional polyglot multiplexer (`treefmt`) | Diff noise, style debates, cross-OS CRLF churn |
| **2. Linters & types** | Local correctness bugs, type safety, unused bindings, concurrency/security footguns | Language-native linter and strict typechecker (staged fast path + full CI check) | Local logic bugs and type erosion |
| **3. Structural & AST sensors** | Cross-file dependency direction, layer boundaries, forbidden project-specific AST patterns | Ecosystem boundary checkers (`tach`, `dependency-cruiser`, workspace crates), AST matchers (`ast-grep`, `Semgrep`), custom `verify-*` scripts | Architectural drift, circular imports, bypassed ownership |
| **4. Design health** | Deep modules over shallow wrappers, single-source code reuse, dead-code elimination, explicit edge contracts | Dead-code detectors (`knip`, `vulture`, compiler warnings), complexity rules, `codebase-review`, `codebase-gc` | Copy-paste drift, wrapper bloat, context-window rot |

## Six cross-cutting restrictions

Enable checks proportional to repository maturity (lean in Inception/Greenfield; ratcheted in Brownfield so legacy debt never blocks day-1 adoption):

1. **Reproducibility & supply chain**: pin runtimes and tool versions (`mise.toml`, lockfiles, toolchain manifests); ban unused dependencies; expose one deterministic check command for local and CI parity.
2. **Secret & artifact hygiene**: run secret scanning (`gitleaks` or equivalent) in hooks/CI (exempting only exact checksum manifests such as `manifest.sha256`, never entire archive directories); ignore `.env`, `.env.*` (preserving intentional `!.env*.example` templates, verified via `git check-ignore`), build outputs, and `.agents/scratch/`; load secrets/config through one owning module rather than scattered env reads.
3. **Error & edge-contract discipline**: ban silent error swallowing (empty `catch`, bare `except: pass`, ignored error returns) unless annotated with an explicit reason; parse and validate untrusted inputs once at system edges; ban stray debug prints in production code.
4. **Anti-cheat suppression ratchet**: require an inline reason on every lint/type suppression (`# noqa`, `eslint-disable`, `@ts-ignore`, `#[allow(...)]`, `# shellcheck disable=`); track and ratchet total suppression counts downward.
5. **Complexity & file-size guardrails**: enforce soft ceilings on cyclomatic/cognitive complexity and oversized files to keep modules legible for both humans and LLM context windows, with explicit opt-outs for lookup tables, state machines, or fixtures.
6. **Diff, rename & exclusion hygiene**: exclude vendored, generated, immutable archive/evidence directories, and unowned submodule trees from formatters, `.gitattributes` rewrites, and linters; document regeneration commands for generated files; keep mechanical formatting (`.git-blame-ignore-revs`), `git mv` renames, and behavioral changes in separate commits.

## Guides, sensors, and progressive disclosure

Separate **post-edit enforcement** (sensors) from **pre-edit guidance** (progressive-disclosure docs and skills). Prefer encoding constraints where they are hardest to bypass, with complementary layers reinforcing each other:

1. **API, type, and schema design** (make invalid states hard to express)
2. **Deterministic static sensors** (formatters, linters, typecheckers, boundary/AST checks)
3. **Executable runtime verification** (behavior and integration tests producing concrete evidence)
4. **Prose in `AGENTS.md` / docs** (last resort—do not patch recurring agent mistakes by endlessly bloating prose)

- **Mechanical sensors (post-edit enforcement)**: formatters, linters, typecheckers, boundary checks, AST rules, and custom `verify-*` scripts. Every custom sensor must include the concrete fix instruction in its failure output so agents self-correct in one turn.
- **Anti-pattern contagion**: AI agents copy nearby patterns in the repository. Once a replacement pattern is adopted in Core code, sweep or lint-ban deprecated instances (while preserving historical reproducibility artifacts) so legacy workarounds do not propagate.
- **Core vs. Frontier (experimental) boundary**: draw rigor by **blast radius**, not folder labels alone. **Core** infrastructure (data pipelines, evaluation/metrics, shared libraries, config/env resolution—anything whose bugs silently corrupt results) receives full constraint rigor. **Frontier / experimental** code (ablations, prototypes, unvalidated hypotheses where findings may overturn theory or architecture) stays a low-friction sandbox enforcing safety, reproducibility metadata, and data-integrity floors only; any experimental change that touches shared Core pipelines still follows Core rules. Graduate Frontier code into Core only after meeting explicit acceptance criteria with a maintenance owner.
- **Keep-or-cut ablation**: every custom sensor or standing rule must name the concrete failure mode it prevents; drop rules that produce noise without preventing real defects.
- **Coverage-verified prose pruning**: after graduating a prose rule into a mechanical sensor, delete duplicated prose predicates only after verifying equivalent scope, exception handling, and enforcement through the normal check entry point. Keep a short pre-edit pointer wherever knowing the rule upfront prevents wasted implementation work.

### Placement by kind of fact (one canonical home)

Place each project-specific fact in its single canonical owner and link from everywhere else:

| Kind of fact | Canonical home | Loading & ownership rule |
| :--- | :--- | :--- |
| Mechanically checkable code rule | Native tool config, boundary checker, AST rule, or `verify-*` script | Zero prompt tokens on clean turns; diagnostics fire on violation |
| Always-needed repo commands, layout, hard global bans, and read triggers | Root `AGENTS.md` | Keep proportional to what every session must know up front; link narrower docs instead of restating them |
| Cross-cutting architecture, layer boundaries, domain invariants, generated-file rules, and exclusions | `docs/architecture.md` (or preserve an equivalent existing architecture doc) | Conditional sections only—include a section only when real content exists and is not already canonically owned elsewhere (link root `AGENTS.md` commands or `.config/devcraft.toml` rather than duplicating them) |
| Directory- or subsystem-specific conventions | Subtree `**/AGENTS.md` | Loaded only when reading or editing files inside that subtree (walk full ancestor chains, including both old and new paths on renames) |
| Multi-step bespoke domain workflow (codegen sync, framework authoring, release runbook) | Narrow repo skill `.agents/skills/<repo>-<action>/SKILL.md` | Reserve strictly for workflows declarative configs and docs cannot drive; link `docs/architecture.md` rather than duplicating generic rules |

### Skill portability and vendoring policy

- **Never generate LLM-paraphrased copies of `codebase-*` skills** inside target repositories. Paraphrased skills lose edge-case guardrails, split the source of truth, collide on triggers, and block clean `git pull` upgrades.
- **Portable global engine by default**: target repositories consume `codebase-init`, `codebase-refactor`, `codebase-review`, `codebase-perf`, and `codebase-gc` from the installed kit while storing repo-specific truth in native configs, `AGENTS.md`, `docs/architecture.md`, and subtree `**/AGENTS.md`.
- **Explicit opt-in vendoring only**: do not vendor skills automatically during `codebase-init`. If a team explicitly chooses self-contained vendored steady-state skills (`codebase-review`, `codebase-gc`—never one-shot `codebase-init` or `codebase-refactor`), copy the **complete skill directory** (`SKILL.md` plus `references/`) verbatim, record the kit version, and document that repo-local `.agents/skills/` overrides global installs.

## Ecosystem-native placement contract

The `codebase` pillar does not force a foreign central wrapper onto target repositories. Place every artifact where the declared language ecosystem expects it:

- **Universal repo floor** (every repository): `.editorconfig`, `.gitattributes`, `.gitignore`, `.git-blame-ignore-revs` (when atomic reformatting occurs), and the repository's native or chosen Git hook runner (`lefthook.yml`, `.pre-commit-config.yaml` via `prek`, or native hooks).
- **Safe hook ordering**: preserve the existing hook runner and ordering; run mutating formatters/fixers sequentially before read-only checks to avoid file or Git-index races; parallelize only independent read-only checks where the hook runner natively supports cross-hook parallelism (such as `lefthook`, not `pre-commit`'s intra-hook `require_serial`).
- **Language-native configs**: formatter, linter, typechecker, and boundary configs live in native manifests or standard dotfiles (`pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, `.golangci.yml`, `.clang-format`, etc.).
- **Task entrypoints**: expose unified check/format/test commands through the repo's idiomatic runner (`package.json` scripts, `Makefile`, `justfile`, `cargo xtask`, `mise` tasks, or `scripts/` for Bash-only projects).
- **Bash fallback**: when a repository is shell-only or has no native task runner, adapt [gates/check-bash.sh](../gates/check-bash.sh).
- **Default-closed submodules**: never format, lint, or refactor inside `shared` or `external` git submodules; `owned` submodules are validated and committed child-first before updating parent gitlinks.
