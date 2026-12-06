---
name: dialog-explain
description: "Explicitly enter deep mental-model walkthrough mode: suspend terse summary defaults to explain an unfamiliar codebase subsystem, algorithm, or mechanism from core invariants through data/control flow to boundary conditions with exact file:line anchors. Invoke manually when building deep understanding."
disable-model-invocation: true
---

# Deep Mental-Model Walkthrough (`dialog-explain`)

Temporarily suspend terse daily verbosity defaults to build an accurate, code-anchored mental model for the human worker. Follow `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/communication/human-reporting.md` for evidence accuracy and language preference.

## Structure

1. **One-line purpose & core invariant**: state what the subsystem owns and the single invariant that must never break.
2. **State & data structures**: name the owning types, schemas, or files (`path:line`) before tracing code paths.
3. **End-to-end execution trace**: trace one concrete input from entry boundary through state transitions to output, citing exact call sites.
4. **Non-obvious sharp edges**: highlight subtle failure modes, ordering constraints, or implicit assumptions that trip up edits.
