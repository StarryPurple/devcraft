# Soft Protocols (`protocols/`)

Provider-agnostic communication and multi-agent collaboration contracts separating **Human ↔ Agent** interaction from **Agent ↔ Agent** handoffs.

## Precedence Hierarchy

1. **Session safety & explicit human turn instruction**: active sandbox/permission boundaries and direct instructions in the current turn.
2. **Repository `AGENTS.md`**: hard project rules (git policy, safety redlines, test commands, frozen assets) in the target repository.
3. **Worker local profile**: untracked personal preferences and runner bindings in `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml`.
4. **Protocol defaults**: baseline rules in [communication/human-reporting.md](communication/human-reporting.md), [communication/broadcast-digest.md](communication/broadcast-digest.md), [communication/technical-report.md](communication/technical-report.md), [collaboration/adversarial-review.md](collaboration/adversarial-review.md), and [collaboration/handoff-envelope.md](collaboration/handoff-envelope.md).

## Layout

- `communication/`: Foreground 1-on-1 **Human ↔ Agent** reporting ([human-reporting.md](communication/human-reporting.md)), asynchronous push/bot digests ([broadcast-digest.md](communication/broadcast-digest.md)), and standalone analytical/research reports ([technical-report.md](communication/technical-report.md)).
- `collaboration/`: Cold **Agent ↔ Agent** role contracts ([adversarial-review.md](collaboration/adversarial-review.md)) and wire schema ([handoff-envelope.md](collaboration/handoff-envelope.md)).
- `adapters/`: Verified client integration notes ([adapters/README.md](adapters/README.md)).

## Quick Invocation Routing (EN / ZH)

| Need | Explicit Skill | Governing Protocol |
| :--- | :--- | :--- |
| Session sign-off / handoff / 里程碑签收 | `/dialog-brief` | [communication/human-reporting.md](communication/human-reporting.md) |
| Alert / Daily pulse / Weekly digest / 日报 / 组会周报 | `/dialog-brief` | [communication/broadcast-digest.md](communication/broadcast-digest.md) |
| Standalone ablation / audit / advisor report / 实验与根因报告 | `/dialog-brief` | [communication/technical-report.md](communication/technical-report.md) |
| Cold cross-model diff or doc review | `relay-review` | [collaboration/adversarial-review.md](collaboration/adversarial-review.md) |
| Independent blind design/bug council | `relay-council` | [collaboration/adversarial-review.md](collaboration/adversarial-review.md) |
| Bounded worktree leaf implementation | `/relay-dispatch` | [collaboration/handoff-envelope.md](collaboration/handoff-envelope.md) |
