# Optional Client Hook Templates (`templates/collab/hooks/`)

Manually activated, fail-open lifecycle hook examples for clients that support shell hooks. `install.sh` never edits client hook files (`~/.codex/hooks.json`, `~/.gemini/config/plugins/`).

## Guardrails

1. **Advisory & debounced only**: inject compact reminders once on session start and after context compaction; never inject repeated prompts on every tool call.
2. **Zero automatic script execution**: never run user build/training scripts or benchmarks automatically inside a hook (prevents duplicated side effects and tool-loop latency).
3. **Fail-open & non-deadlocking**: keep timeouts short (`<= 5–10s`), exit cleanly on unexpected input, and avoid unconditional blocking `Stop` hooks.

## Included Examples

- **`antigravity/`** (Antigravity `PreInvocation` plugin template):
  - Copy `hooks.json` and `devcraft-align-hook.py` into `~/.gemini/config/plugins/<your-plugin>/` alongside a minimal `plugin.json`.
  - Fires only when `invocationNum == 0` (new session or after a completed `SYSTEM CHECKPOINT` compaction) and returns `{}` for `[DEVCRAFT-RELAY-ENVELOPE]` prompts.
  - Set `DEVCRAFT_ALIGN_PERF=1` in the hook command environment to include the workload-gated script-efficiency clause in the anchor.
- **`codex/`** (Codex CLI `hooks.json` template; verify event names against your installed `codex --version`):
  - Merge the `SessionStart` entry into `${CODEX_HOME:-~/.codex}/hooks.json` and enable/trust it explicitly via `/hooks` inside Codex CLI (`[features] hooks = true` in `config.toml`).
- **DeepSeek Harness (`dsh`)**: no native shell-hook layer; rely on `${DSH_HOME:-~/.dsh}/AGENTS.md` (via `devcraft-worker-bind`), `~/.agents/skills/codebase-perf/`, and `perf_run.py`.
