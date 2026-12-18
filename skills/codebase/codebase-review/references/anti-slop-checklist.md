# Code Anti-Slop & Design Health Checklist

Use this checklist during `codebase-review` to spot high-impact defects that pass standard formatters and linters.

## 1. Error handling & edge contracts

- **Silent error swallowing**: flag empty `catch {}`, bare `except: pass`, `|| true` hiding real command failures, or discarded error returns (`_ = err`) that lack an explicit inline justification explaining why failure is safe to ignore.
- **Scattered defensive checks**: flag repeated null/type/schema checks deep inside internal helpers when the value should be parsed and validated once at the system boundary ("parse, don't validate").
- **Opaque failures**: flag generic errors (`"failed"`, `"invalid input"`) that omit the failing operation, input identifier, or recovery context.
- **Stray debug output**: flag leftover `console.log`, `print`, `dbg!`, or `set -x` in production/library paths.

## 2. Anti-cheat suppressions & test integrity

- **Unjustified suppressions**: flag any newly added `# noqa`, `eslint-disable`, `@ts-ignore`, `@ts-expect-error`, `#[allow(...)]`, `//nolint`, or `# shellcheck disable=` without a concrete inline reason.
- **Type-system escapes**: flag `as unknown as T`, untyped `any`, `cast(...)`, or raw pointer/unsafe blocks that bypass invariants without an explicit safety comment.
- **Weakened or circular tests**: flag diffs that delete assertions, loosen tolerances, skip failing tests, or mock the system under test to force green CI.

## 3. Architectural boundaries & ownership

- **Layer skipping**: flag UI/CLI modules importing storage/DB/network internals directly instead of going through the owning service/core seam.
- **Scattered config/secrets**: flag direct `process.env`, `os.environ`, or hardcoded endpoints/credentials outside the repository's single config owner.
- **Circular imports & god-files**: flag newly introduced mutual imports or files/functions crossing complexity ceilings without an explicit exemption (such as lookup tables, state machines, or conformance fixtures).

## 4. Module shape & single-source reuse

- **Shallow pass-through wrappers**: flag classes, functions, or files whose only job is forwarding arguments unchanged to another single target (prefer fewer, deeper modules with simple interfaces hiding real complexity).
- **Copy-paste drift**: flag newly written utility helpers (path normalization, config parsing, retry loops, date/hash formatting) that duplicate an existing canonical helper in the repository.
- **Speculative dead abstractions**: flag unused interfaces, single-implementation factories, or feature flags with no second caller or active requirement.
- **Dead code & orphan files**: flag unreachable branches, unused exports, commented-out legacy code blocks, and unreferenced helper files.
- **Shadow-version files & parallel copies**: flag `v1`/`v2`/`_old`/`_bak`/`_legacy`/`_rewrite` paths, sibling `_new`/`_copy`/`_final`/`_tmp`/numbered duplicates (enforced deterministically by `gates/check-shadow-versions.sh`), and orphan renames where the old canonical file was deleted leaving `foo_new.*` behind (known lexical boundary outside filename-only checks). Require editing canonical paths in place after a Git checkpoint—never keep `v1` alongside `v2` (which poisons later agents into reusing stale configs). For outer-untracked nested tools needing independent `log`/`diff`/`show` without nested `.git/`, isolate history via a wrapped detached `GIT_DIR` under `${XDG_DATA_HOME:-$HOME/.local/share}/devcraft/subvcs/` (explicitly noting it sits outside outer-repo backups).
- **Comment / CoT leakage**: flag code comments referencing chat sessions, PR numbers, review rounds, or obvious line-by-line narration instead of non-obvious invariants.
