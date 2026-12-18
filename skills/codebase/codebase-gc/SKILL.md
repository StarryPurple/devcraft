---
name: codebase-gc
description: "Run continuous codebase entropy reduction and garbage collection: sweep dead code and unused dependencies, tighten lint and suppression ratchets, audit repo-local skill and instruction drift, onboard newly added languages into ecosystem-native configs, and graduate recurring review or agent failures into deterministic sensors with remediation messages. Use periodically, after major feature milestones, or when review findings repeat."
---

# Continuous Codebase Garbage Collection (`codebase-gc`)

Prevent architectural entropy and agent-pattern drift through small, focused, mechanically verified cleanup passes—turning recurring human or review feedback into deterministic sensors so mistakes cannot recur.

Read [references/sensor-graduation.md](references/sensor-graduation.md) for converting recurring failures into linters, AST rules, or custom `verify-*` scripts and verifying coverage before pruning prose.

## Scope and guardrails

- Read root `AGENTS.md`, `docs/architecture.md` (if present), relevant subtree `**/AGENTS.md` files, and the repository's native tool configs first.
- Never edit `vendor/`, `third_party/`, `node_modules/`, generated artifacts, or `shared`/`external` git submodules.
- For `owned` submodules, run GC, verify, commit, and confirm push reachability inside the child repository before bumping parent gitlink pins.
- **Small, isolated sweeps**: keep each GC concern (dead-code removal, ratchet tightening, instruction/skill drift cleanup, new sensor addition, toolchain upgrade) in its own atomic, green commit or small PR. Never mix large behavioral refactors into a GC sweep (route major restructuring to `codebase-refactor`).
- **Keep-or-cut ablation**: never add a lint rule, AST check, or hook unless it prevents a concrete, observed failure mode. Remove noisy rules or stale exclusions that do not prevent observed defects.

## Maintenance passes

Run only the passes relevant to the repository's active stack and current health:

### 1. Sensor health & baseline inventory

1. Run the repository's full native verification suite (format `--check`, lint, typecheck, boundary checks, secret scan, tests) and record baseline pass/fail status.
2. Inventory current ratchet debt: total baseline lint violations, total inline suppressions (`# noqa`, `eslint-disable`, `@ts-ignore`, `#[allow(...)]`, `# shellcheck disable=`), and stale ignore/exclusion globs pointing to deleted paths.
3. Check for newly introduced source languages or workspaces not yet covered by native formatters, linters, or hooks.

### 2. Dead code, orphan files, and unused dependencies

1. Run ecosystem-native dead-code and unused-dependency analyzers (`knip`, `vulture`, `cargo-udeps`/compiler warnings, `deadcode`, etc.) where available.
2. Verify every flagged file, export, or dependency has zero dynamic, reflection, CLI-entrypoint, or external-consumer callers before deleting.
3. Delete confirmed dead code, shadow-version duplicates (`*_v1`/`*_v2`/`*_old`/`*_bak`/sibling `*_new` — verify with `gates/check-shadow-versions.sh`), and stale exclusion entries; re-run full tests and commit cleanly. For replacement rewrites on dirty trees, checkpoint first rather than forking shadow copies; isolate independent outer-untracked nested tools via a detached `GIT_DIR` under `${XDG_DATA_HOME:-$HOME/.local/share}/devcraft/subvcs/` (never `~/.cache/`, and note it sits outside outer-repo remote backups).

### 3. Ratchet tightening & suppression audit

1. Audit inline suppressions:
   - Remove unused suppressions that do not match any active warning (stale disables).
   - Add concrete justification comments or fix the underlying code for unjustified suppressions.
2. Pay down a bounded batch of legacy baseline/ratchet lint violations (focusing on hotspots with frequent recent git churn) and tighten the recorded ratchet ceiling so debt strictly decreases.
3. Never raise a ratchet ceiling during GC without explicit user approval and justification.

### 4. Failure-to-sensor graduation & instruction-drift audit

Follow [references/sensor-graduation.md](references/sensor-graduation.md):

1. Review recent `codebase-review` candidate sensors, recurring PR comments, repeated agent mistakes, and repo-local `.agents/skills/*` / `**/AGENTS.md` files for:
   - stale file paths, outdated commands, or contradictions against native configs and `docs/architecture.md`;
   - repeatable, mechanically checkable rules still expressed only as prose.
2. For each repeatable failure mode, push the fix as far down the constraint hierarchy as fits: API/type design (make invalid states unrepresentable) → built-in linter / native boundary config → `ast-grep`/Semgrep rule → small repo-native `verify-*` script or runtime test.
3. **Anti-pattern contagion sweep**: when a replacement pattern is adopted in Core code, sweep or lint-ban remaining deprecated instances and shadow-version copies (`gates/check-shadow-versions.sh`, preserving sealed historical reproducibility artifacts and explicit prefix-allowlisted external wire versions) so AI agents stop copying legacy workarounds.
4. Embed a **concrete one-line fix instruction** inside every custom diagnostic message.
5. Wire the sensor into local hooks (respecting sequential format-before-check ordering) and CI, add at least one positive and one negative regression test, and verify the repo passes clean.
6. **Coverage-verified prose pruning**: only after verifying that the graduated sensor covers the exact same scope, exception handling, and normal check entry points as the prose rule, delete the duplicated prose predicate from `AGENTS.md`, `docs/architecture.md`, or repo-local `.agents/skills/*`—retaining a concise pre-edit pointer wherever knowing the rule before editing prevents wasted implementation work.

### 5. Toolchain & language-set evolution

- When a new language has entered the repository, wire its native formatter, linter, exclusions, and hooks in its idiomatic ecosystem home (applying the same criteria as initial setup: version pinning, safe hook ordering, CI parity, zero foreign wrappers).
- Flag outdated pinned tool versions or formatter/CI version drift and upgrade intentionally in an isolated commit (recording any mass-reformat SHA in `.git-blame-ignore-revs`).

## Report

Summarize: checks executed, dead code/dependencies removed, ratchet/suppression delta (before → after), instruction/skill drift fixed, new sensors graduated (with prevented failure mode and verified prose pruning), any newly covered languages, and borderline items requiring user judgment.
