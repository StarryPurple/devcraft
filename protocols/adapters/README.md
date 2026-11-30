# Orchestrator & Client Adapters

Thin, tool-specific integration notes for injecting `protocols/` and `skills/` into multi-agent runners and coding clients (such as `herdr`, Claude Code, Codex CLI, or Antigravity).

## Rules

- Keep protocol prose in `../communication/` and `../collaboration/` as the single source of truth; adapters only specify how a tool discovers, mounts, or includes those files.
- Add an adapter directory (e.g., `herdr/`) only when that orchestrator is actively configured and verified—do not commit speculative config schemas.
- Verify per-client skill discovery paths and symlink handling on the actual target environment whenever adding a new runner.
