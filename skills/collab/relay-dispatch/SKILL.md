---
name: relay-dispatch
description: "Explicitly delegate an interface-locked, file-disjoint leaf implementation or test-writing task to a bounded worker inside an isolated git worktree with a strict writable allowlist, verification command, and 2-iteration circuit breaker. Invoke manually only for decoupled leaf tasks."
disable-model-invocation: true
---

# Bounded Worktree Leaf Dispatch (`relay-dispatch`)

Delegate well-scoped, decoupled leaf implementation tasks safely without triggering parallel implicit-decision collisions (`Actions as Decisions`). Read `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/orchestration-invariants.md`, `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/adversarial-review.md`, `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/handoff-envelope.md`, and [references/worktree-checklist.md](references/worktree-checklist.md).

## Eligibility Gate (Stop Before Dispatching)

1. **Skip delegation and implement single-threaded** if the change is `<~50` lines, alters unfrozen cross-module interfaces, or couples with concurrent edits in another worktree. When cross-module boundaries exist across parallel leaves, freeze shared export tables, callable stubs, and pre-registered baseline-test migrations centrally before fan-out, and keep shared exports, configs, and hidden evaluation oracles outside worker `Write Boundary`.
2. Respect the operator-owned `roles.max_parallel_workers` local hard safety valve (`>= 1`; no static global ceiling) alongside atomic dynamic admission (`min(max_parallel_workers, ready_leaves, resource_slots, quota_slots, verification_slots, review_slots, affordable_slots)`), structural decomposability, and fan-in/verification capacity—for large decoupled fan-outs (`N >> 10`), move dispatch, generation fencing, and reduction into deterministic workflow code rather than manual coordinator turns.
3. Confirm target `AGENTS.md` permits automated code edits on the scoped paths. Note that a linked `git worktree` isolates the checkout directory but does not kernel-enforce per-file allowlists—strict allowlist enforcement happens in step 3 below before integration.

## Workflow

1. **Provision clean isolated `git worktree`**:
   - Anchor `BASE_SHA="$(git rev-parse HEAD)"` (linked worktrees do **not** inherit uncommitted working-tree edits; commit or export an explicit patch first if needed).
   - Create an external worktree under `worktree_root` (`git worktree add --detach <wt_path> "$BASE_SHA"`). When launching concurrent CLI workers whose launcher writes mutable profile/session files under a shared home directory, apply the optional host-adapter isolation recipe in [references/worktree-checklist.md](references/worktree-checklist.md).

2. **Dispatch `[DEVCRAFT-RELAY-ENVELOPE]` (`Role: BOUNDED_WORKER`)**:
   - Follow [references/worktree-checklist.md](references/worktree-checklist.md), specifying the exact writable relative file allowlist, locked signatures/contracts, upstream/downstream caller scan requirement, root-cause purity rule, and exact test/lint verification command.
   - Cap retries at **2 iterations**; if verification fails twice or returns `STATUS: BLOCKED`, halt delegation and finish directly on the Primary Architect or escalate to the human.

3. **Audit before integration**:
   - Inspect `git -C <wt_path> status --porcelain` and compare **all tracked changes (staged and unstaged)** against `"$BASE_SHA"` via `git -C <wt_path> diff "$BASE_SHA"`.
   - For every untracked path (`??`), verify its file type (reject symlinks or special files) and read its full contents; reject any modified or added path outside `Write Boundary` or any defensive bloat.
   - Verify the primary worktree base has not drifted incompatibly, then integrate **the exact audited tracked diff plus audited untracked files** and run final repository gates before cleanup (`git worktree remove <wt_path>`; preserve failed worktrees containing diagnostic changes until inspected).
