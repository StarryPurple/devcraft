# Invariant Classification Matrix & Characterization Test Rules

Use this reference during `codebase-refactor` Phase 1 before modifying legacy production code.

## Three-way behavior classification

Every externally observable behavior, public symbol, CLI surface, wire/file format, side effect, or existing-skill contract in scope gets one explicit class from the user. Require concrete evidence of an actual compatibility obligation (external callers, stored data, published CLI/API, or verified team contract) before classifying an item as a **Hard Invariant**—do not promote personal preferences or accidental legacy quirks into Hard Invariants without user confirmation.

| Class | Meaning | Refactor rule | Test requirement |
| :--- | :--- | :--- | :--- |
| **Hard Invariant** | Must remain behaviorally identical (outputs, exit codes, schemas, error semantics, timing/concurrency invariants, or confirmed skill-enforced interface contracts) | Preserve identically; never silently alter | Covered by **frozen characterization / golden-master tests** before any refactor edit |
| **Compatible Change** | May evolve without breaking existing callers immediately | Use Expand-and-Contract or deprecation shims; remove legacy path only after callers migrate | Pin both compatibility seam and new contract |
| **Free to Redesign** | User explicitly authorizes breaking or replacing the behavior, interface, or legacy skill convention | Redesign cleanly to target architecture; update callers, docs, and affected repo-local `.agents/skills/*` in Phase 6 | Write new contract tests after the redesign lands |

## Building characterization tests

1. **Test at external seams, not internal implementation details**: exercise public functions, CLI commands, HTTP handlers, file parsers/writers, or state transitions so internal restructuring does not break valid tests.
2. **Capture actual legacy behavior first**: record current inputs, outputs, exit codes, and edge cases (including quirks unless the user explicitly marked a quirk as `Free to Redesign`).
3. **Keep tests fast and deterministic**: avoid network calls, wall-clock races, or global host mutations; use temp directories, fixed seeds, and recorded fixtures.
4. **Pin high-stakes rewrites with parallel-run comparison**: for critical pure/read logic, compare legacy ("control") and refactored ("candidate") outputs across recorded input corpora before deleting the control path.

## Anti-circular-test immutability rule

LLMs that edit production code and tests together routinely weaken assertions or mock out failing paths to force a green run. Prevent this structurally:

- Commit characterization tests in a dedicated **frozen baseline commit** before Phase 2 starts.
- During Phases 2–6, treat every file introduced or locked in the frozen baseline commit as **read-only**.
- If a refactor breaks a frozen test:
  1. Assume the refactor introduced a regression and fix the production code.
  2. If the failure reveals an impossible conflict with the target architecture (or an undocumented bug the user actually wants fixed), **stop and ask the user** before touching the frozen test.
  3. Record any user-approved test update explicitly in the commit message and refactor receipt.
