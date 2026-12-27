# Cross-Model Delegation & Counter-Bias Profiles (`protocols/collaboration/model-profiles.md`)

Call-time guidance for authoring `counter_bias` lines in `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml` and assembling `[DEVCRAFT-RELAY-ENVELOPE]` prompts ([handoff-envelope.md](handoff-envelope.md)). Zero ambient global prompt tax: load only during `devcraft-worker-bind` calibration or `relay-*` dispatch.

## Authoring Rules (Positive Anchoring First)

1. **Decouple from brittle version names & volatile pricing**: anchor `counter_bias` to observable failure modes of a runner role rather than marketing labels, token prices, or latency multipliers, and re-verify when switching model snapshots.
2. **Positive archetype + targeted boundary**: define the exact posture expected in one short positive clause, then add at most one concrete exclusion (per [expression-invariants.md](../communication/expression-invariants.md)). Avoid sprawling "do not ..." ban-lists.
3. **Subordinate to `Policy Ref` and boundary safety**: `counter_bias` never weakens repository `AGENTS.md`, test verification, or real system-boundary input validation.
4. **Single physical line (`worker.toml` contract)**: `bind_worker.py` enforces a single-line string (no embedded newlines) per runner `counter_bias` so the envelope's `Objective & Spec`, `Target Scope`, and `Verification` remain the dominant signal.

## Behavioral Counter-Bias Archetypes

Select or adapt the entry matching the failure mode you actually observe on a local runner:

| Observed Runner Tendency | Positive-Anchored `counter_bias` Template | Target Failure Mode |
| :--- | :--- | :--- |
| **Over-engineering & defensive wrapper churn** | `Favor direct root-cause edits matching existing module depth; preserve real boundary checks and reject speculative internal wrappers or unused abstractions.` | Bloat, redundant try/catch layers, premature helpers |
| **Soft-pedaling or sycophantic review** | `Audit claims strictly against cited file:line evidence and live command output; rank verified defects directly and omit praise or hedged consensus.` | False approval, missed regressions in `relay-review` |
| **Scope drift & opportunistic refactoring** | `Execute strictly inside Target Scope and Write Boundary; log adjacent issues as out-of-scope notes without editing untouched files.` | Merge conflicts and unrequested churn in `relay-dispatch` |
| **Premature convergence on first hypothesis** | `Evaluate at least two competing root causes against repository code before concluding; mark unexecuted claims explicitly as hypotheses.` | Tunnel vision in `relay-council` diagnosis |
| **Prose bloat & ungrounded superlatives** | `Return high-signal findings with exact paths, bounded comparisons, and direct positive statements; omit filler narration and ungrounded superlatives.` | Noisy handoff summaries that waste primary context |
| **Fast-pass omission of hard limits & config drift** | `Verify numeric ceilings, validator rules, startup side effects, and cross-file identifier parity against exact file:line quotes before concluding; mark unchecked scopes explicitly.` | Shallow fast-tier skims missing test/config boundaries |
| **Fragmented reads & reasoning/output verbosity** | `Batch independent file reads in the opening turn to preserve prefix cache, then return only decision-changing findings within the output word budget; omit exploratory narration.` | Uncached multi-round read tax and oversized cold-subagent output |
| **Naive serial defaults or unmeasured optimization claims** | `For compute-, batch-, I/O-, or GPU-heavy code, identify the primary bottleneck, prefer vectorization/batching/bounded concurrency, and verify representative workloads before and after while keeping simpler code when measurements favor it.` | Conservative serial loops, nested-thread oversubscription, or performative rewrites |
| **Point-patch tunnel vision (missed sibling bugs)** | `After confirming a root-cause invariant violation, run a bounded 1-hop read-only sweep across authorized direct callers and same-pattern siblings within review budget, ranking in-scope hits and logging out-of-scope hits as follow-up notes without widening Write Boundary.` | Fixing one symptom while leaving identical defect-class siblings intact |

## Reasoning-Effort Tiering (Decision Complexity × Blast Radius)

Route reasoning effort by **invariant density and integration blast radius** rather than splitting "planning high, coding low" (on Codex-family adapters, `model_reasoning_effort` supports `minimal` / `low` / `medium` / `high` / `xhigh` / `max`; auto-delegating effort modes such as `ultra` remain excluded from single-process leaf adapters):

| Tier | Workload Profile | Recommended Runner Role / Effort |
| :--- | :--- | :--- |
| **Deep Reasoning (`max`)** | Coupled core architecture, invariant-heavy / security / concurrency implementation, subtle root-cause debugging, and high-risk **Pre-Merge Seam Inspection** | Flagship high-precision runner at maximum leaf effort (e.g., `model_reasoning_effort="max"`) |
| **Bounded Complex (`xhigh`)** | Contract-locked single-module feature implementation with non-trivial internal logic | Flagship runner at `xhigh` |
| **High-Fanout / Mechanical (`low` / `medium` / fast)** | Bulk unit-test generation, boilerplate migrations, and wide read-only evidence sweeps (e.g., `10–30+` leaves) | Low-cost fast external CLI or `low`/`medium` effort |

## Calibration Loop

1. Start a newly bound runner in `worker.toml` with `counter_bias = ""` (empty) until an actual recurring bias appears across runs.
2. When the same failure mode recurs in `relay-review`, `relay-council`, or `relay-dispatch`, add one matching 1-line `counter_bias` entry to `[runners.<id>]`.
3. Drop any `counter_bias` line that stops preventing concrete defects on newer model releases (keep-or-cut ablation).
