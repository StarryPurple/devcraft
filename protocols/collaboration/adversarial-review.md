# Cross-Model Adversarial Review & Delegation Protocol

Provider-agnostic role contract for multi-agent coding and design verification. Bind abstract roles to concrete models/providers in your orchestrator (e.g., `herdr`, CLI flags), never inside this protocol.

## Roles (Decoupled From Vendor Names)

- **Primary Architect / Orchestrator**: holds full conversation context and global repository constraints; owns cross-file design, documentation, and final integration.
- **Bounded Implementer (Optional)**: executes well-scoped, independently testable implementation or test-writing tasks under an explicit file allowlist and verification command.
- **Adversarial Reviewer (Read-Only, Cross-Model)**: a **different model family** running in a clean, read-only context with only the spec/brief and diff—no prior builder reasoning chain.
- **Second-Pass Auditor**: the Primary Architect filters the Adversarial Reviewer's output before acting on it, separating genuine hard bugs from localized, short-sighted, or over-defensive recommendations.

## Hard Rules

1. **Never same-model maker + checker**: the model family that authored a non-trivial design or patch must not be its sole reviewer.
2. **Skip delegation when coordination tax exceeds work**: do not dispatch small (<~50-line) or tightly coupled cross-file edits to an external worker; implement directly and use the cross-model agent purely for read-only diff review.
3. **Structured handoff contract**: every worker dispatch specifies (a) exact goal, (b) allowed writable file paths, (c) explicit non-goals/invariants, and (d) deterministic verification command(s).
4. **Cap review/fix loops at 2 iterations**: if a worker fails verification twice consecutively or reviewer/builder deadlock, halt delegation and let the Primary Architect finish directly or escalate to the human.
5. **Audit the reviewer before adopting**: categorize every external review point into:
   - **Adopt**: verified concrete bug, contract break, or real operational blocker.
   - **Reframe**: valid risk whose proposed fix is over-engineered for current team scale.
   - **Reject**: recommendation based on unverified assumptions, enterprise boilerplate, or local-only optimization that harms global simplicity.
