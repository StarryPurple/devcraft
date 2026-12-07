---
name: relay-council
description: "Fan out a pre-design architecture trade-off, root-cause diagnosis, or codebase investigation to 2-3 independent cold read-only models in parallel with zero peer cross-talk, then synthesize verified consensus vs. divergence against live repository code."
---

# Independent Blind Multi-Model Council (`relay-council`)

Gather genuinely independent perspectives on hard architectural trade-offs (including **pre-implementation design discussions** as well as post-hoc debugging) without multi-round debate groupthink. Read `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/adversarial-review.md`, `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/handoff-envelope.md`, and [references/council-template.md](references/council-template.md).

## Workflow

1. **Select independent read-only advisors and verify isolation capabilities**:
   - Read `roles.preferred_council` (or `preferred_reviewers`) from `${DEVCRAFT_CONFIG:-$HOME/.config/devcraft}/worker.toml` if available, or confirm runners in-turn.
   - Before launch, verify each advisor's runtime capabilities: **fresh/cold context** (never fork or inherit the parent conversation), **read-only enforcement**, and **model family diversity**. Disclose which independence guarantees were actually supplied in the final synthesis.
   - Launch each advisor **independently in read-only mode** with the identical neutral problem brief and resolved `Policy Ref` SHA—never pass your preferred hypothesis or another advisor's output into the prompt.

2. **Dispatch `[DEVCRAFT-RELAY-ENVELOPE]` (`Role: BLIND_COUNCIL`)**:
   - Use [references/council-template.md](references/council-template.md) so every advisor inspects the pinned repository state cold and returns evidence-backed root causes or design options.

3. **Evidence-grounded synthesis (no majority-vote rubber-stamping)**:
   - Verify each advisor's cited `path:line` claims directly against the pinned codebase state (a lone advisor citing a real bug beats two advisors sharing a surface assumption).
   - Report a concise table: `Runtime Guarantees Supplied`, `Convergent Verified Facts`, `Divergent Claims & Codebase Verdict`, and `Recommended Action`.
