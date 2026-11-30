# Soft Protocols (`protocols/`)

Provider-agnostic, human-authored communication and multi-agent collaboration protocols.

## Boundary With Repository Rules

- **Hard project rules** (safety redlines, repository git rules, experiment denominators, build/test commands, frozen-asset constraints) belong in each repository's versioned `AGENTS.md`.
- **`protocols/` is a personal, optional soft layer** defining how agents communicate with the human collaborator and how multiple agents divide work and review each other across projects.
- If a repository's `AGENTS.md` conflicts with a guideline here, **the repository's `AGENTS.md` always wins**.

## Layout

- `communication/`: Human-facing output standards (structure, evidence boundaries, conciseness, anti-slop).
- `collaboration/`: Multi-agent role contracts and handoff protocols decoupled from specific model or vendor names.
- `adapters/`: Thin injection notes or templates for specific orchestrators (e.g., `herdr`, Claude Code, Codex, Antigravity), added only when actively used.
