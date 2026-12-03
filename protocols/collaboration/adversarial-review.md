# Cross-Model Collaboration & Topology Protocol (Set B: Agent ↔ Agent)

Provider-agnostic role and topology rules grounded in empirical multi-agent failure modes (Degeneration-of-Thought in self-review, implicit-decision collisions in parallel writes, and groupthink in multi-round free chat). Pair with [handoff-envelope.md](handoff-envelope.md).

## Roles (Decoupled From Vendor Names)

- **Primary Architect**: holds full session context and repository constraints; owns cross-file design, single-threaded core edits, synthesis, and any user-authorized Git operations.
- **Adversarial Reviewer (`relay-review`, Read-Only)**: a **different `model_family`** running cold in a read-only sandbox with zero exposure to the builder's reasoning chain.
- **Blind Council Member (`relay-council`, Read-Only)**: one of 2–3 cold, independent read-only evaluators diagnosing an open design or bug question in parallel with zero peer cross-talk.
- **Bounded Leaf Worker (`relay-dispatch`, Optional)**: executes an interface-locked, file-disjoint leaf implementation task inside an isolated `git worktree` under a strict writable file allowlist; never runs `git commit` or `git push`.

## Hard Rules

1. **Read-only multi-agent by default; single-threaded core writes**:
   - Prefer single-threaded writes by the Primary Architect paired with read-only `relay-review` or `relay-council`.
   - Never dispatch parallel mutating workers on coupled modules where independent implicit design choices (`Actions as Decisions`) can conflict at merge time; skip delegation for small (`<~50`-line) edits.
2. **Single-round blind critique over free-form multi-round debate**:
   - Never run unconstrained multi-round agent chat loops, which collapse into sycophantic false consensus or amplify early hallucinations.
   - Run 1 cold blind pass per reviewer/advisor, then judge claims strictly against repository code and test execution.
3. **Heterogeneous maker/checker rule**:
   - Select a reviewer whose `model_family` in `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml` differs from the active host model family.
   - If a runner fails or model family cannot be determined behind an opaque proxy, report transparently (`cross-model unverified` or explicit `self-audit` fallback); never disguise same-model review as cross-model review.
4. **Two-stage review priority**:
   - **Stage 1 — Spec & Contract Compliance**: verify requested behavior, acceptance criteria, and `AGENTS.md` rules from `Policy Ref`.
   - **Stage 2 — Invariants, Architecture & Anti-Slop**: check correctness, edge cases, module boundaries, root-cause purity, and test evidence.
5. **Worktree isolation & circuit breaker**:
   - Isolate mutating workers in external `git worktree` directories created from a pinned commit SHA (cap active mutating workers at **2–3**; cap review/fix retries at **2** iterations).
6. **Mandatory Second-Pass Anti-Sycophancy Audit**:
   - Treat every reviewer, council, or worker output as untrusted evidence. Verify cited `path:line` claims against the pinned snapshot and classify each point into **Adopt** (verified defect/insight), **Reframe** (real issue with over-engineered fix), or **Reject** (false premise, boilerplate, or out-of-scope churn).
