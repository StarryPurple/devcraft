# Soft Protocols (`protocols/`)

Provider-agnostic communication and multi-agent collaboration contracts separating **Human ↔ Agent** interaction from **Agent ↔ Agent** handoffs.

## Precedence Hierarchy

1. **Session safety & explicit human turn instruction**: active sandbox/permission boundaries and direct instructions in the current turn.
2. **Repository `AGENTS.md`**: hard project rules (git policy, safety redlines, test commands, frozen assets) in the target repository.
3. **Worker local profile**: untracked personal preferences and runner bindings in `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml`.
4. **Protocol defaults**: baseline rules in [communication/human-reporting.md](communication/human-reporting.md), [communication/broadcast-digest.md](communication/broadcast-digest.md), [collaboration/adversarial-review.md](collaboration/adversarial-review.md), and [collaboration/handoff-envelope.md](collaboration/handoff-envelope.md).

## Layout

- `communication/`: Foreground 1-on-1 **Human ↔ Agent** reporting ([human-reporting.md](communication/human-reporting.md)) and asynchronous push/bot digests ([broadcast-digest.md](communication/broadcast-digest.md)).
- `collaboration/`: Cold **Agent ↔ Agent** role contracts ([adversarial-review.md](collaboration/adversarial-review.md)) and wire schema ([handoff-envelope.md](collaboration/handoff-envelope.md)).
- `adapters/`: Verified client integration notes ([adapters/README.md](adapters/README.md)).
