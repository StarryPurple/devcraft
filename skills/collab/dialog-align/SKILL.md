---
name: dialog-align
description: "Explicitly load devcraft's communication and expression alignment baseline (expression-invariants.md and human-reporting.md) for the active human conversation without recursive link traversal or repository governance bloat. Invoke manually via /dialog-align when aligning dialogue style and decision posture to devcraft."
disable-model-invocation: true
---

# Align Dialogue & Expression Baseline (`dialog-align`)

Load the bounded **communication and alignment defaults** from `DEVCRAFT_ROOT="${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}"` for the active foreground human conversation.

## Exact Read Set (Read-Only, Non-Recursive)

Read **only** these two files when readable in the current environment:

1. `$DEVCRAFT_ROOT/protocols/communication/expression-invariants.md`
2. `$DEVCRAFT_ROOT/protocols/communication/human-reporting.md`

## Guardrails

- **No recursive traversal**: do not follow links inside those files to load `broadcast-digest.md`, `technical-report.md`, `adversarial-review.md`, `handoff-envelope.md`, `docs-spec.md`, `env-contract-spec.md`, `codebase-quality-model.md`, or runner configs. Route specialist workflows (`dialog-grill`, `dialog-spar`, `dialog-explain`, `dialog-brief`, `prose-standard`, `presentation-standard`, `relay-review`, `relay-council`) only when separately requested or applicable.
- **Unreadable-path fallback**: if `$DEVCRAFT_ROOT` is missing or blocked by sandbox restrictions, report transparently that the full protocol files could not be read and continue using the inline `devcraft-human` managed block—never claim full alignment succeeded when files were unread.
- **Precedence & human-only scope**: subordinate to session safety, explicit human instructions, and target repository `AGENTS.md`. Immediately suspend this baseline whenever input begins on line 1 with `[DEVCRAFT-RELAY-ENVELOPE]` followed by `Role:`.
- **Lifetime**: stays active for the remainder of the current foreground human conversation until superseded by explicit user instruction or a specialist mode.
- **Read-only**: never edit repository files, `worker.toml`, or global client configs while running this skill.
