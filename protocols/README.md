# Soft Protocols (`protocols/`)

Provider-agnostic communication and multi-agent collaboration contracts built on two structural separations: **Human ↔ Agent** vs. **Agent ↔ Agent** handoffs, and **content/expression** vs. **repository maintenance** (`docs/docs-spec.md`, `.config/devcraft.toml`). Under the **Silent Execution & Maintenance Plumbing** invariant ([communication/expression-invariants.md](communication/expression-invariants.md)), routine structure-maintenance mechanics (formatting, linting, doc budgets, link/probe gates) and zero-decision-value execution narration (parallel/background choreography, intermediate tool chatter) stay silent across **all** content channels—human dialogue, documentation, and agent-to-agent messages—while preserving explicit contract seams, failures/blocks, high-impact boundaries, and reproducible substantive verification evidence.

## Precedence Hierarchy

1. **Session safety & explicit human turn instruction**: active sandbox/permission boundaries and direct instructions in the current turn.
2. **Repository `AGENTS.md`**: hard project rules (git policy, safety redlines, test commands, frozen assets) in the target repository.
3. **Worker local profile**: untracked personal preferences and runner bindings in `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml`.
4. **Protocol defaults**: shared kernels in [communication/expression-invariants.md](communication/expression-invariants.md) and [collaboration/orchestration-invariants.md](collaboration/orchestration-invariants.md), specialized by [communication/human-reporting.md](communication/human-reporting.md), [communication/broadcast-digest.md](communication/broadcast-digest.md), [communication/technical-report.md](communication/technical-report.md), [collaboration/adversarial-review.md](collaboration/adversarial-review.md), [collaboration/handoff-envelope.md](collaboration/handoff-envelope.md), and [collaboration/model-profiles.md](collaboration/model-profiles.md).

## Layout

- `communication/`: Shared expression kernel ([expression-invariants.md](communication/expression-invariants.md)), foreground 1-on-1 **Human ↔ Agent** reporting ([human-reporting.md](communication/human-reporting.md)), asynchronous push/bot digests and dual-projection snapshots ([broadcast-digest.md](communication/broadcast-digest.md)), and standalone analytical/research reports ([technical-report.md](communication/technical-report.md)).
- `collaboration/`: Shared orchestration & compounding kernel ([orchestration-invariants.md](collaboration/orchestration-invariants.md)), cold **Agent ↔ Agent** role contracts ([adversarial-review.md](collaboration/adversarial-review.md)), wire schema ([handoff-envelope.md](collaboration/handoff-envelope.md)), and call-time counter-bias profiles ([model-profiles.md](collaboration/model-profiles.md)).
- `adapters/`: Verified client integration notes ([adapters/README.md](adapters/README.md)).

## Surface-to-Carrier Routing

| Surface | Delivery Carrier | Scope & Override Rule | Governing Spec / Skill |
| :--- | :--- | :--- | :--- |
| **Human 1-on-1 dialogue** | Always-on managed block (`<=15` lines) via `devcraft-worker-bind` | Active by default; silenced when line 1 begins with `[DEVCRAFT-RELAY-ENVELOPE]` | [communication/human-reporting.md](communication/human-reporting.md) |
| **Async push / group daily digest** | Single structured state snapshot → unidirectional human digest projection | One digest per channel; agents consume the snapshot, never the chat prose | [communication/broadcast-digest.md](communication/broadcast-digest.md) |
| **Cross-model / Agent handoff** | Call-time `[DEVCRAFT-RELAY-ENVELOPE]` + per-runner `counter_bias` | Zero ambient global token tax; overrides receiver human preferences | [collaboration/handoff-envelope.md](collaboration/handoff-envelope.md), [collaboration/model-profiles.md](collaboration/model-profiles.md) |
| **Repository retrieval docs** | Repo `.config/devcraft.toml [docs]` + deterministic gate + writing skill | Repo `language_mode` overrides user chat language; topology checks stay in `gates/` | `prose-standard`, [docs/docs-spec.md](../docs/docs-spec.md) |
| **External reports & slides** | Portable presentation skill (`presentation-standard`) + report contract | Decoupled from repo file-architecture contracts; splits Markdown reports vs. Slides | `presentation-standard`, [communication/technical-report.md](communication/technical-report.md) |

## Quick Invocation Routing (EN / ZH)

| Need | Skill | Governing Protocol |
| :--- | :--- | :--- |
| Align dialogue expression & decision posture / 对话表达与思考方式按 devcraft 适配 | `/dialog-align` | [communication/expression-invariants.md](communication/expression-invariants.md), [communication/human-reporting.md](communication/human-reporting.md) |
| Session sign-off / handoff / 里程碑签收 | `/dialog-brief` | [communication/human-reporting.md](communication/human-reporting.md) |
| Alert / Daily pulse / Weekly digest / 日报 / 组会周报 | `/dialog-brief` | [communication/broadcast-digest.md](communication/broadcast-digest.md) |
| Standalone ablation / audit / advisor report / 实验与根因报告 | `/dialog-brief` | [communication/technical-report.md](communication/technical-report.md) |
| External narrative report / stakeholder brief / Slides / 展示文档与幻灯片 | `presentation-standard` | [communication/expression-invariants.md](communication/expression-invariants.md) |
| Cold cross-model diff or doc review | `relay-review` | [collaboration/adversarial-review.md](collaboration/adversarial-review.md) |
| Independent blind design/bug council | `relay-council` | [collaboration/adversarial-review.md](collaboration/adversarial-review.md) |
| Bounded worktree leaf implementation | `/relay-dispatch` | [collaboration/handoff-envelope.md](collaboration/handoff-envelope.md) |
