# Cross-Model Delegation & Counter-Bias Profiles (`protocols/collaboration/model-profiles.md`)

Call-time guidance for authoring `counter_bias` lines in `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml` and assembling `[DEVCRAFT-RELAY-ENVELOPE]` prompts ([handoff-envelope.md](handoff-envelope.md)). Zero ambient global prompt tax: load only during `devcraft-worker-bind` calibration or `relay-*` dispatch.

## Authoring Rules (Positive Anchoring First)

1. **Decouple from brittle version names**: anchor `counter_bias` to observable failure modes of a runner role rather than marketing labels, and re-verify when switching model snapshots.
2. **Positive archetype + targeted boundary**: define the exact posture expected in one short positive clause, then add at most one concrete exclusion (per [expression-invariants.md](../communication/expression-invariants.md)). Avoid sprawling "do not ..." ban-lists.
3. **Subordinate to `Policy Ref` and boundary safety**: `counter_bias` never weakens repository `AGENTS.md`, test verification, or real system-boundary input validation.
4. **Stay inside 1–2 lines**: keep each runner's `counter_bias` concise so the envelope's `Objective & Spec`, `Target Scope`, and `Verification` remain the dominant signal.

## Behavioral Counter-Bias Archetypes

Select or adapt the entry matching the failure mode you actually observe on a local runner:

| Observed Runner Tendency | Positive-Anchored `counter_bias` Template | Target Failure Mode |
| :--- | :--- | :--- |
| **Over-engineering & defensive wrapper churn** | `Favor direct root-cause edits matching existing module depth; preserve real boundary checks and reject speculative internal wrappers or unused abstractions.` | Bloat, redundant try/catch layers, premature helpers |
| **Soft-pedaling or sycophantic review** | `Audit claims strictly against cited file:line evidence and live command output; rank verified defects directly and omit praise or hedged consensus.` | False approval, missed regressions in `relay-review` |
| **Scope drift & opportunistic refactoring** | `Execute strictly inside Target Scope and Write Boundary; log adjacent issues as out-of-scope notes without editing untouched files.` | Merge conflicts and unrequested churn in `relay-dispatch` |
| **Premature convergence on first hypothesis** | `Evaluate at least two competing root causes against repository code before concluding; mark unexecuted claims explicitly as hypotheses.` | Tunnel vision in `relay-council` diagnosis |
| **Prose bloat & ungrounded superlatives** | `Return high-signal findings with exact paths, bounded comparisons, and direct positive statements; omit filler narration and ungrounded superlatives.` | Noisy handoff summaries that waste primary context |

## Calibration Loop

1. Start a newly bound runner in `worker.toml` with `counter_bias = ""` (empty) until an actual recurring bias appears across runs.
2. When the same failure mode recurs in `relay-review`, `relay-council`, or `relay-dispatch`, add one matching 1-line `counter_bias` entry to `[runners.<id>]`.
3. Drop any `counter_bias` line that stops preventing concrete defects on newer model releases (keep-or-cut ablation).
