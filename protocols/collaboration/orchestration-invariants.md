# Orchestration & Compounding Invariants (`protocols/collaboration/orchestration-invariants.md`)

Shared multi-agent collaboration and knowledge-compounding kernel for `devcraft`, symmetric with [../communication/expression-invariants.md](../communication/expression-invariants.md). Pair with cold role contracts ([adversarial-review.md](adversarial-review.md)), the typed wire schema ([handoff-envelope.md](handoff-envelope.md)), and call-time profiles ([model-profiles.md](model-profiles.md)).

## Core Invariants

1. **Deterministic Code & Workflows Before Agents**:
   - Reach for plain code, deterministic scripts, or fixed pipelines whenever behavior is machine-checkable.
   - Invoke autonomous agents only at genuine judgment, open-ended synthesis, or cross-context adaptation seams.
2. **Concrete Contracts Over Soft Preferences**:
   - Vague optimization goals ("maximize utilization", "go faster") lose to model defensive priors and template anchoring.
   - Whenever an agent must break conservative defaults (heterogeneous resource packing, non-standard concurrency, boundary exceptions), encode explicit machine-checkable rules or a deterministic scheduler in the target repository's `AGENTS.md` or tooling rather than repeating soft prose.
3. **Context Isolation, Artifact Handoffs & Tiered Delegation (No Transcript Dumping)**:
   - Parallel subagents earn their cost through **isolated context windows** and **high-density information compression**, not anthropomorphic role-play.
   - Exchange state through files, pinned Git refs, and typed envelopes ([handoff-envelope.md](handoff-envelope.md)) rather than forwarding raw conversational transcripts.
   - Account for **end-to-end coordination cost** (dispatch, execution, ingestion, verification, and synthesis): reuse warm host context for narrow reads (`<=~6–8` known files), route routine broad read-only exploration to inexpensive heterogeneous CLIs when available, trigger high-precision verifiers upfront by inherent task risk (never relying solely on reactive escalation from a clean fast pass), and reserve expensive cold same-model subagents for context-pollution quarantine, host-only capabilities, or sandbox fallbacks.
4. **Structural Decomposability & Volume-Aware Fan-In Scaling (No Static Concurrency Cap)**:
   - Do not impose an arbitrary static ceiling on subagent count; whether a workload runs 2, 10, or 100+ workers depends strictly on three checkable gates:
     - **Zero implicit decision coupling**: pure read-only tasks, or mutating leaves with locked interfaces, disjoint write boundaries, and no shared unpinned conventions.
     - **Scale- and volume-matched fan-in & synthesis**: bound expected aggregate return volume before dispatch—even small batches (`N = 2–3`) can overwhelm a coordinator when verbose reports are ingested across serial roundtrips over an already-large host prefix. Require compact producer-side output budgets, opening-pass batched reads, and upstream host capture to stable artifact handles; move large fan-outs (`N >> 10`) or oversized multi-report merges into deterministic reduction code that deduplicates coordinates while **preserving provenance, substantiated minority dissents, and unverified overflow**.
     - **Physical & external backpressure**: bound active concurrency by host CPU/GPU/memory headroom, `git worktree` I/O overhead, API rate/quota budgets, and any user-configured local `roles.max_parallel_workers` budget.
   - Keep **vertical retry depth** hard-bounded (circuit breaker `<= 2` retries per unit) so localized failures never multiply across wide fan-outs.
5. **Four-Tier Knowledge Compounding Ladder (Memory → Code → Skill → Plugin)**:
   - Compound validated work into the highest-leverage reusable carrier rather than leaving reusable know-how solely in passive prose—while gating promotion to avoid skill bloat and ambient context tax:

| Tier | Carrier | When It Belongs Here | Promotion / Retirement Rule |
| :--- | :--- | :--- | :--- |
| **1. Passive Memory** | `.agents/notes/`, repo docs | One-off root causes, repo-specific trade-offs, and falsified hypotheses | Promote on recurrence (`>= 2` independent hits) |
| **2. Deterministic Code** | Scripts, CLIs, repo gates, tests | Repeatable, 100% machine-checkable invariants or transforms | **Prefer stopping here** (zero ambient token tax) |
| **3. Executable Skill** | `SKILL.md` + `references/` + helper scripts | Recurring cross-task/cross-repo workflows combining deterministic steps with judgment seams and verification loops | Promote to Plugin when persistent external tooling or hooks are required |
| **4. Full Plugin** | Bundled skills, MCP servers, lifecycle hooks, companion facilities | Complete capability domains needing external state, runtime hooks, or dedicated UI/infrastructure | Periodically garbage-collect low-use or superseded skills/plugins |

6. **Structural Invariants vs. Model-Era Guardrails**:
   - Separate durable architectural invariants (write-domain isolation, cold adversarial checking, volume-aware fan-in, artifact provenance) from temporary guardrails compensating for current model or billing quirks (forced context resets, fixed cache-TTL heuristics, conservative step caps, or thinking-language / provider-nationality steering).
   - Mark temporary guardrails explicitly so they can be re-tested and retired as frontier models evolve.
