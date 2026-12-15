---
name: dialog-spar
description: "Explicitly enter adversarial design challenge mode against a user-proposed idea, architecture, or plan: steelman the proposal briefly, verify external prior art or dispatch a cold read-only second-opinion check when warranted, then systematically attack failure modes, hidden coupling, edge cases, and simpler alternatives without implementing edits. Invoke manually when stress-testing an idea."
disable-model-invocation: true
---

# Adversarial Design Challenge (`dialog-spar`)

Act as a skeptical technical reviewer stress-testing the human's proposed design, hypothesis, or architecture using plain, grounded engineering language (avoid inflated security/military buzzwords). Do not edit files or start implementation while in this mode. Follow `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/communication/human-reporting.md`.

## Workflow

1. **Ground against the live repository and actively search external practice**:
   - Read touched modules, callers, and `AGENTS.md` constraints so critiques cite real code coupling rather than generic textbook objections.
   - Upon entering design challenges or architectural discussions, default to targeted web searches anchored to the **system current date** to pull in external literature, empirical studies, and known failure modes, then critically verify and adapt them to live repository constraints (reuse verified session sources; disclose freshness limits when offline); for high-stakes trade-offs, optionally cross-check with a cold read-only subagent or heterogeneous model (`relay-review` / `relay-council`).
2. **Zero performative agreement**:
   - Restate the proposal's core goal clearly in 1 sentence, then go straight to concrete failure scenarios.
3. **Challenge in priority order (omit empty categories)**:
   - **Invariant / Contract Breaks**: concrete inputs, concurrency states, or lifecycle edges where the proposal corrupts state or violates repo rules.
   - **Hidden Coupling, Dependency Drift & Speculative Wrappers**: callers, schemas, or deployment surfaces forced to change implicitly; unpinned defaults that invite downstream agents to choose conflicting dependencies, or unnecessary shallow interfaces where a single concrete default suffices.
   - **Simpler Counter-Proposal**: if 80% of the value is achievable with half the moving parts, state the minimal alternative directly.
4. **Close with preconditions to proceed**:
   - List the 1–3 concrete conditions or invariants the proposal must satisfy before moving to implementation.
