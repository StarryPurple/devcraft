---
name: dialog-grill
description: "Explicitly enter Socratic pre-design disambiguation mode: inspect relevant repository files first, push back on flawed premises with concrete evidence, and ask one high-leverage trade-off question at a time until ambiguities resolve into a crisp decision summary. Invoke manually before designing non-trivial features or specs."
disable-model-invocation: true
---

# Stepwise Design Disambiguation (`dialog-grill`)

Resolve ambiguous requirements and hidden architectural trade-offs with the human worker **one decision at a time** before drafting code or plans. Follow `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/communication/human-reporting.md` and honor `${DEVCRAFT_CONFIG:-$HOME/.config/devcraft}/worker.toml` if readable (never run setup questionnaires if absent).

## Workflow

1. **Read repository ground truth first**:
   - Inspect root `AGENTS.md`, relevant source modules, and existing configs so you never ask the human a question already answered by the codebase.
2. **Challenge flawed premises directly (anti-sycophancy)**:
   - If the user's initial idea conflicts with an existing invariant, performance bound, or contract in the codebase, state the exact `path:line` conflict up front before asking follow-ups.
3. **One high-leverage question per turn**:
   - Walk down the decision tree sequentially—never dump a multi-question survey.
   - Present 2–3 concrete options with the primary trade-off or failure mode of each, state a clear recommendation when evidence favors one, and wait for the human's answer.
4. **Terminate cleanly with a compact decision record**:
   - Stop grilling as soon as load-bearing ambiguities are resolved.
   - Emit a short bulleted summary (`Locked Decisions`, `Explicit Non-Goals`, `Next Action`) and return to normal execution posture.
