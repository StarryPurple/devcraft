---
name: relay-dispatch
description: "Delegate interface-locked, file-disjoint leaf implementation or test-writing tasks (>~50 lines or multi-leaf parallel batches) to bounded external workers in isolated git worktrees with strict allowlist auditing, authorization gates, and a 2-attempt circuit breaker."
---

# Bounded Worktree Leaf Dispatch (`relay-dispatch`)

Delegate well-scoped, decoupled leaf implementation tasks safely without triggering parallel implicit-decision collisions (`Actions as Decisions`). Read `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/orchestration-invariants.md`, `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/adversarial-review.md`, `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/handoff-envelope.md`, and [references/worktree-checklist.md](references/worktree-checklist.md).

## Eligibility Gate (Stop Before Dispatching)

1. **Skip delegation and implement single-threaded** if the change is `<~50` lines per independent leaf, alters unfrozen cross-module interfaces, or couples with concurrent edits in another worktree. When cross-module boundaries exist across parallel leaves, freeze shared export tables, callable stubs, and pre-registered baseline-test migrations centrally before fan-out, and keep shared exports, configs, and hidden evaluation oracles outside worker `Write Boundary`.
2. **Discovery is independent of authorization**: before provisioning a worktree or launching a write-mode worker, verify `worker.toml` has `status = "configured"` and non-empty `roles.preferred_workers`, confirm target `AGENTS.md` permits automated edits on the scoped paths, and honor `[human.autonomy]` (`code_edits = "confirm"` requires explicit human turn confirmation before write dispatch; `destructive_or_git = "confirm"` requires explicit confirmation before creating or removing worktrees).
3. Respect the operator-owned `roles.max_parallel_workers` local hard safety valve (`>= 1`; no static global ceiling) alongside atomic dynamic admission (`min(max_parallel_workers, ready_leaves, resource_slots, quota_slots, verification_slots, review_slots, affordable_slots)`), structural decomposability, and fan-in/verification capacity—for large decoupled fan-outs (`N >> 10`), move dispatch, generation fencing, and reduction into deterministic workflow code rather than manual coordinator turns.
4. **Non-speculative overlap & verifier-capacity reservation**: while a slow verifier audits Batch `t`, workers may overlap only with independently frozen backlog leaves whose transitive dependency graph has zero overlap with Batch `t`. Do not launch speculative successor edits depending on unresolved Batch `t` contracts or audit verdicts, and reserve verification capacity (`review_slots` / quota headroom) before dispatching new waves so unverified WIP never saturates review.
5. Note that a linked `git worktree` isolates the checkout directory but does not kernel-enforce per-file allowlists—strict NUL-safe allowlist, symlink, and `HEAD`-immutability enforcement happens in step 3 below before integration.

## Workflow

1. **Provision clean isolated `git worktree`**:
   - Anchor `BASE_SHA="$(git rev-parse HEAD)"` (linked worktrees do **not** inherit uncommitted working-tree edits; commit or export an explicit patch first if needed).
   - Prefer the skill-local helper `python3 ./scripts/dispatch_worker.py` (resolved under `$DEVCRAFT_HOME/skills/collab/relay-dispatch/scripts/dispatch_worker.py` when installed; check `dispatch_worker.py preflight --repo "$REPO" --allow ...` before large waves, and note `run` honors `--out-file` for both `codex` and `dsh` and always kills descendant process groups + executes `audit_worktree` with structured `status: "TIMEOUT"` JSON on timeout) or explicit `git worktree add --detach <wt_path> "$BASE_SHA"` under `worktree_root`. When launching concurrent CLI workers whose launcher writes mutable profile/session files under a shared home directory, apply the isolated `DSH_HOME` adapter in `dispatch_worker.py` / [references/worktree-checklist.md](references/worktree-checklist.md).

2. **Dispatch `[DEVCRAFT-RELAY-ENVELOPE]` (`Role: BOUNDED_WORKER`)**:
   - Follow [references/worktree-checklist.md](references/worktree-checklist.md), specifying the exact writable relative file allowlist, locked signatures/contracts, upstream/downstream caller scan requirement, root-cause purity rule, and exact trusted test/lint verification command.
   - Cap execution at **2 total attempts** per unit; if verification fails twice or returns `STATUS: BLOCKED`, halt delegation and finish directly on the Primary Architect or escalate to the human.

3. **Audit before integration**:
   - Run `dispatch_worker.py audit --worktree <wt_path> --base-sha "$BASE_SHA" --allow <path> ...` (or inspect NUL-delimited `git -C <wt_path> status --porcelain=v1 -z --untracked-files=all` and `git -C <wt_path> diff "$BASE_SHA"`). Verify `HEAD == "$BASE_SHA"`, every modified/staged/untracked path is inside `Write Boundary`, and reject symlinks, special files, or defensive bloat.
   - Verify the primary worktree base has not drifted incompatibly. For multi-module batches or cross-module refactors, first stage the audited diffs onto a detached pre-merge worktree pinned to `BASE_SHA`, confirm passing unmocked producer-to-consumer mainline tests (sealed outside worker `Write Boundary`), and complete an adjudicated cold Seam Inspection (`relay-review`). Then integrate **the exact audited tracked diff plus audited untracked files** on the Primary Architect and run final repository gates (plus cold heterogeneous verification for high-risk diffs) before authorized cleanup (`dispatch_worker.py cleanup --confirm-git` / `git worktree remove <wt_path>` + `git worktree prune`; preserve failed/dirty worktrees containing diagnostic changes until inspected).
