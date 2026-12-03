---
name: relay-council
description: "Fan out a complex architecture trade-off, root-cause diagnosis, or codebase investigation to 2-3 independent cold read-only models in parallel with zero peer cross-talk, then synthesize verified consensus vs. divergence against live repository code."
---

# Independent Blind Multi-Model Council (`relay-council`)

Gather genuinely independent perspectives on hard architectural trade-offs or elusive root-cause bugs without multi-round debate groupthink. Read `$DEVCRAFT_HOME/protocols/collaboration/adversarial-review.md`, `$DEVCRAFT_HOME/protocols/collaboration/handoff-envelope.md`, and [references/council-template.md](references/council-template.md).

## Workflow

1. **Select independent read-only advisors**:
   - Read `roles.preferred_council` (or `preferred_reviewers`) from `${DEVCRAFT_CONFIG:-$HOME/.config/devcraft}/worker.toml` if available, or confirm runners in-turn.
   - Launch each advisor **independently in read-only mode** with the identical neutral problem brief—never pass your preferred hypothesis or another advisor's output into the prompt.

2. **Dispatch `[DEVCRAFT-RELAY-ENVELOPE]` (`Role: BLIND_COUNCIL`)**:
   - Use [references/council-template.md](references/council-template.md) so every advisor inspects the live repository cold and returns evidence-backed root causes or design options.

3. **Evidence-grounded synthesis (no majority-vote rubber-stamping)**:
   - Verify each advisor's cited `path:line` claims directly in the codebase (a lone advisor citing a real bug beats two advisors sharing a surface assumption).
   - Report a concise table: `Convergent Verified Facts`, `Divergent Claims & Codebase Verdict`, and `Recommended Action`.
