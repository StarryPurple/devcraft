# Cross-Model Collaboration & Topology Protocol (Set B: Agent ↔ Agent)

Provider-agnostic role and topology rules grounded in empirical multi-agent failure modes (Degeneration-of-Thought in self-review, implicit-decision collisions in parallel writes, and groupthink in multi-round free chat). Pair with [orchestration-invariants.md](orchestration-invariants.md) and [handoff-envelope.md](handoff-envelope.md).

## Roles (Decoupled From Vendor Names)

- **Primary Architect**: holds full session context and repository constraints; owns cross-file design, single-threaded core edits, synthesis, and any user-authorized Git operations.
- **Adversarial Reviewer (`relay-review`, Read-Only)**: a **different `model_family`** running cold in a read-only sandbox with zero exposure to the builder's reasoning chain.
- **Blind Council Member (`relay-council`, Read-Only)**: one of 2–3 cold, independent read-only evaluators diagnosing an open design or bug question in parallel with zero peer cross-talk.
- **Bounded Leaf Worker (`relay-dispatch`, Optional)**: executes an interface-locked, file-disjoint leaf implementation task inside an isolated `git worktree` under a strict writable file allowlist; never runs `git commit` or `git push`.

## Hard Rules

1. **Read-only multi-agent by default; single-threaded core writes**:
   - Prefer single-threaded writes by the Primary Architect paired with read-only `relay-review` or `relay-council`.
   - Never dispatch parallel mutating workers on coupled modules where independent implicit design choices (`Actions as Decisions`) can conflict at merge time; skip delegation for small (`<~50`-line) edits.
2. **Single-round blind critique over free-form multi-round debate & anti-self-review**:
   - Never run unconstrained multi-round agent chat loops, which collapse into sycophantic false consensus or amplify early hallucinations.
   - Run 1 cold blind pass per reviewer/advisor (including optional privacy-cleared heterogeneous VLM visual critiques), then judge claims strictly against repository code and test execution.
   - **No single-model self-audit on new design rounds**: whenever a new architectural proposal, conflict-resolution spec, or cross-protocol revision is authored—even in a follow-up turn of a session that already completed an earlier council—dispatch a fresh cold heterogeneous review/council rather than self-auditing (superseding the `<~50`-line routine small-edit skip above). If heterogeneous external runners are unavailable, apply Rule 3's transparent fallback (`cold-native-same-model` or `self-audit fallback`), noting explicitly that fallback does not constitute heterogeneous sign-off.
3. **Heterogeneous maker/checker, upfront risk selection & cold-context capability verification**:
   - Prefer an external runner whose `model_family` in `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml` differs from the active host model family (using concrete vendor slugs such as `openai`, `anthropic`, `google`, `deepseek` rather than collapsing distinct providers into `"other"`).
   - Select verification depth **upfront by inherent task risk** (security/auth boundaries, concurrency/races, quantitative/physical invariants, schema/protocol contracts, or release-blocking diffs) rather than relying solely on reactive escalation from a clean low-cost pass; use cost/latency only to order among qualified runners. Seal hidden evaluation oracles and acceptance tests outside the coding worker's `Write Boundary`, and require cold heterogeneous verification of integrated high-risk diffs independent of local mechanical gate passes.
   - Before launching either an external CLI runner or a native host read-only subagent, verify which independence guarantees the runtime actually supplies (**fresh/cold context** with zero inherited parent conversation, **runner-enforced read-only**, and **heterogeneous vs. same model family**).
   - Never treat an inherited-context child session as a cold reviewer or blind council member. When external CLIs are unavailable, sandbox-blocked, or behind an opaque proxy, disclose the exact fallback transparently (`cold-native-same-model`, `cross-model unverified`, or `self-audit fallback`)—never disguise same-model or warm-context review as cold cross-model review.
4. **Two-stage review priority (Silent Execution & Maintenance Plumbing)**:
   - **Stage 1 — Spec & Contract Compliance**: verify requested behavior, acceptance criteria, and `AGENTS.md` rules from the resolved `Policy Ref` SHA.
   - **Stage 2 — Invariants, Architecture & Anti-Slop**: check correctness, edge cases, module boundaries, root-cause purity, substantive test evidence, and dependency-boundary discipline (flag both unpinned defaults causing divergent downstream dependencies and speculative shallow wrappers over single-implementation defaults).
   - **Zero deterministic maintenance or execution chatter**: keep required wire-contract fields, `Policy Ref`, isolation/capability disclosures, and substantive `COMMANDS_RUN` intact, while omitting passing format, lint, doc-budget, link/probe narration, execution play-by-play, and mechanical style nits enforced by deterministic formatters or gates—report maintenance gates only when broken, bypassed, or explicitly audited.
5. **Worktree isolation, decomposability scaling & retry circuit breaker**:
   - Isolate mutating workers in external `git worktree` directories created from a pinned commit SHA. Do not enforce a static global worker cap: size horizontal concurrency strictly by structural decomposability (zero implicit decision coupling), scale-matched fan-in/synthesis capacity (programmatic orchestration + structured schemas/tree reduction for large fan-outs), host/API backpressure, and any user-configured local `roles.max_parallel_workers` budget ([orchestration-invariants.md](orchestration-invariants.md)).
   - Keep vertical review/fix retries capped at **2** iterations per unit. Treat linked worktrees as directory isolation paired with mandatory post-run allowlist diff audit, not kernel-enforced per-file locks.
6. **Mandatory Second-Pass Anti-Sycophancy Audit**:
   - Treat every reviewer, council, or worker output as untrusted evidence. Upstream reduction or deduplication may strip repetition, never substantiated minority findings or unverified overflow disclosures. Verify cited `path:line` claims against the pinned review snapshot (flagging any working-tree drift since dispatch) and classify each point into **Adopt** (verified defect/insight), **Reframe** (real issue with over-engineered fix), or **Reject** (false premise, boilerplate, or out-of-scope churn).
