---
name: relay-dispatch
description: "Explicitly delegate an interface-locked, file-disjoint leaf implementation or test-writing task to a bounded worker inside an isolated git worktree with a strict writable allowlist, verification command, and 2-iteration circuit breaker. Invoke manually only for decoupled leaf tasks."
disable-model-invocation: true
---

# Bounded Worktree Leaf Dispatch (`relay-dispatch`)

Delegate well-scoped, decoupled leaf implementation tasks safely without triggering parallel implicit-decision collisions (`Actions as Decisions`). Read `$DEVCRAFT_HOME/protocols/collaboration/adversarial-review.md`, `$DEVCRAFT_HOME/protocols/collaboration/handoff-envelope.md`, and [references/worktree-checklist.md](references/worktree-checklist.md).

## Eligibility Gate (Stop Before Dispatching)

1. **Skip delegation and implement single-threaded** if the change is `<~50` lines, alters shared cross-module interfaces, or couples with concurrent edits in another worktree.
2. Cap concurrent mutating worktrees at `roles.max_parallel_workers` (1–3, default `2`).
3. Confirm target `AGENTS.md` permits automated code edits on the scoped paths.

## Workflow

1. **Provision clean isolated `git worktree`**:
   - Anchor `BASE_SHA="$(git rev-parse HEAD)"` (linked worktrees do **not** inherit uncommitted working-tree edits; commit or export an explicit patch first if needed).
   - Create an external worktree under `worktree_root` (`git worktree add --detach <wt_path> "$BASE_SHA"`).

2. **Dispatch `[DEVCRAFT-RELAY-ENVELOPE]` (`Role: BOUNDED_WORKER`)**:
   - Follow [references/worktree-checklist.md](references/worktree-checklist.md), specifying the exact writable relative file allowlist, locked signatures/contracts, upstream/downstream caller scan requirement, root-cause purity rule, and exact test/lint verification command.
   - Cap retries at **2 iterations**; if verification fails twice or returns `STATUS: BLOCKED`, halt delegation and finish directly on the Primary Architect or escalate to the human.

3. **Audit before integration**:
   - Run `git -C <wt_path> status --porcelain` and `git -C <wt_path> diff` to reject edits outside the allowlist, untracked escape artifacts, unexpected symlinks, or defensive bloat.
   - Verify the primary worktree base has not drifted incompatibly before applying the verified patch and running final repository gates; remove the temporary worktree only after clean integration (preserve failed worktrees containing diagnostic changes until inspected).
