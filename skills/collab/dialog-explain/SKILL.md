---
name: dialog-explain
description: "Explicitly enter deep mental-model walkthrough mode: suspend terse summary defaults to explain an unfamiliar codebase subsystem, algorithm, or mechanism from core invariants through data/control flow to boundary conditions with exact file:line anchors. Invoke manually when building deep understanding."
disable-model-invocation: true
---

# Deep Mental-Model Walkthrough (`dialog-explain`)

Temporarily suspend terse daily verbosity defaults to build an accurate **mechanism and decision mental model** for the human worker in the AI coding era. Follow `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/communication/human-reporting.md` for evidence accuracy, localized headings, and plain terminology.

## Structure

1. **One-line purpose & core invariants**: state the essential problem the mechanism solves and the invariants that must never break.
2. **Conceptual model & common misconceptions**: explain how states, data, or causal relationships flow using conceptual entities and compact diagrams/visuals where helpful, explicitly correcting likely mental-model pitfalls.
3. **Design rationale & key trade-offs**: explain why this design was chosen over more intuitive alternatives.
4. **Decision & steering sharp edges**: highlight the subtle failure modes, ordering constraints, or boundary redlines a human reviewer or agent orchestrator must watch out for.

Only drop down to line-by-line code tracing or call-site anchors when the user explicitly asks to audit a specific implementation or debug a concrete defect.
