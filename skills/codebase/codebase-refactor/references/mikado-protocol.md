# Autonomous Mikado Refactoring Protocol

Use this protocol during `codebase-refactor` Phase 5 to execute large structural changes without leaving the repository broken or interrupting the user on routine intermediate steps.

## Why Mikado for AI agents

Attempting to restructure 30 tangled files in one pass triggers "cognitive split": half-migrated imports and cascading compiler errors cause agents to hallucinate hacks or weaken tests. The Mikado Method turns a tangled refactor into a sequence of small, independently green commits.

## The autonomous execution loop

Maintain a working Mikado dependency graph in untracked `.agents/scratch/mikado-graph.md` (or runtime scratch):

1. **Pick the current target goal** (e.g., "Move storage queries out of `cli/` behind `core/` service seam").
2. **Run a quick naive probe** (time-boxed): attempt the minimal edit toward the goal and run the compiler/typechecker/tests.
3. **Evaluate the outcome**:
   - **Green (all checks and frozen tests pass)**: keep the change, commit it cleanly (`git mv` separated from logic edits where practical), check off the node, and move to the parent node.
   - **Red (blockers appear)**:
     1. Inspect every compilation, type, import-cycle, or test error.
     2. Add each concrete blocker as a child prerequisite node in the Mikado graph (e.g., "Extract shared `Config` type to break `cli <-> storage` cycle").
     3. **Revert working-tree edits back to the last green commit** (`git checkout -- .` and clean untracked probe files — never leave half-broken edits lying around).
     4. Recurse onto the **leaf prerequisites** (nodes with zero unsatisfied children).
4. **Repeat leaf-first** until the root goal lands green.

## Structural tactics for Mikado leaves

- **Branch by Abstraction**: introduce a narrow interface/seam → migrate callers leaf-by-leaf to the seam → swap implementation behind the seam → delete legacy code.
- **Strangler Fig**: carve one cohesive subdomain out of a god-module at a time, route through the new deep module, verify frozen tests, and shrink the legacy module until empty.
- **Deterministic first**: whenever a leaf is a repetitive cross-file rewrite (renaming imports, replacing deprecated calls), prefer `ast-grep` or a small codemod over manual per-file LLM edits.
- **Preserve rename history**: commit pure `git mv` moves separately from heavy body rewrites when feasible so git rename detection stays intact.

## Escalation triggers (when to stop and involve the user)

Run the Mikado loop **autonomously** without asking approval per leaf commit. Stop and escalate to the user **only** when one of these four conditions triggers:

1. **Frozen-test conflict**: a Hard Invariant test fails and cannot pass under the approved target architecture without changing externally observable behavior.
2. **Unclassified external break**: a leaf discovers an undocumented public API, persisted data format, or external consumer not covered by the Phase 1 invariant matrix.
3. **Non-convergence (anti-loop rule)**: two distinct Mikado decomposition attempts on the same node fail to produce a green leaf.
4. **Cross-repo submodule impact**: completing a leaf requires a breaking change inside a `shared`/`external` submodule (forbidden) or an unapproved scope expansion inside an `owned` submodule.
