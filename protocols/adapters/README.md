# Orchestrator & Client Adapters (`protocols/adapters/`)

Verified client integration mechanics for mounting Set A human-reporting preferences and invoking Set B `relay-*` skills without cross-contaminating foreground and background sessions.

## Dual-Track Delivery Rules

1. **Keep canonical protocol prose in `../communication/` and `../collaboration/`**: client files never duplicate full protocol documents.
2. **Track 1 — Foreground Human Managed Block (recommended `<=15` lines; soft warning above)**:
   - Written **only** by explicit `devcraft-worker-bind` invocation into user-selected global instruction files using idempotent markers `<!-- begin:devcraft-human -->` and `<!-- end:devcraft-human -->`.
   - Contains only rendered `[human]` preferences (`worker.toml`) plus the `[DEVCRAFT-RELAY-ENVELOPE]` scope exemption line; never includes `[runners]` or multi-agent orchestration rules.
   - Recorded in `worker.toml` (`managed_targets`) before each target write so `devcraft-worker-bind --unbind` strips owned blocks cleanly while preserving all surrounding user text.
3. **Track 2 — Call-Time Handoff Envelope**:
   - `relay-review`, `relay-council`, and `relay-dispatch` assemble `[DEVCRAFT-RELAY-ENVELOPE]` dynamically at invocation time with zero ambient global prompt tax.

## Client-Specific Surface Notes

| Client | Skill Discovery Path | Global Instruction Surface & Gotchas | Explicit-Only Skill Guard |
| :--- | :--- | :--- | :--- |
| **Claude Code** | `~/.claude/skills/<name>/SKILL.md` (`install.sh --claude`) | `~/.claude/CLAUDE.md`. Subagents may inherit `CLAUDE.md` unless `omitClaudeMd` is set; line-1 `[DEVCRAFT-RELAY-ENVELOPE]` guard neutralizes conversational preferences in `claude -p` runs. Fresh read-only subagents serve as `cold-native-same-model` fallback when external CLIs are unavailable. | Frontmatter `disable-model-invocation: true` in `SKILL.md` |
| **Codex CLI** | `${CODEX_HOME:-~/.codex}/skills/<name>/SKILL.md` (`install.sh --codex`) | `${CODEX_HOME:-~/.codex}/AGENTS.md`. A non-empty `AGENTS.override.md` in the same directory shadows `AGENTS.md`—`bind_worker.py` checks and warns before writing. | `agents/openai.yaml` with `policy.allow_implicit_invocation: false` |
| **Antigravity** | `~/.agents/skills/<name>/SKILL.md` (default `install.sh` target) | `~/.gemini/GEMINI.md` (or `~/.gemini/config/`). Workspace `AGENTS.md` overrides global preferences automatically. Inside default sandboxes that block external CLIs or `$HOME/.config/`, a fresh read-only `research` subagent (`invoke_subagent`) provides `cold-native-same-model` isolation (disclose explicitly vs. external cross-model CLI; reserve for context quarantine or fallback rather than routine breadth). | Explicit user invocation (`/<skill-name>`) + narrow trigger descriptions |
| **DeepSeek Harness (`dsh`)** | `~/.agents/skills/<name>/SKILL.md` (native discovery alongside `~/.dsh/skills`; no extra `install.sh` flag needed) | `${DSH_HOME:-~/.dsh}/AGENTS.md` (discovered by `devcraft-worker-bind probe`). Headless read-only mode uses `DSH_PERMISSION_MODE=read-only` (e.g., `env DSH_PERMISSION_MODE=read-only dsh --profile headless`); for dynamic review testing under `REPO_RO + PRIVATE_SCRATCH`, launch through `relay-review/scripts/review_sandbox.py` (outer Bubblewrap pins repo and `.git` read-only). Session logs under `$DSH_HOME/sessions` are normal out-of-repo observability (do not report as a review isolation caveat); isolate mutable `profiles/headless/cordis.yml` per concurrent run via per-run `DSH_HOME` (note: isolated `DSH_HOME` intentionally omits global `AGENTS.md`, so relay prompts carry all required constraints inside the envelope). | Skill frontmatter / explicit headless invocation |
| **External Runners (`herdr`, custom)** | Consumes `$DEVCRAFT_HOME/protocols/` directly | Injects role prompts per worker process without mutating `$HOME` client files. | Controlled by runner CLI |

## Optional Client Hook Templates (Manual Opt-In)

Reference client hook templates live under `$DEVCRAFT_HOME/templates/collab/hooks/` (covering Antigravity `PreInvocation` session/post-compact re-anchoring and Codex `SessionStart` advisory reminders). `install.sh` never edits client hook configs (`~/.codex/hooks.json`, `~/.gemini/config/plugins/`): inspect, copy, and trust them explicitly in the target client. Keep hooks advisory, debounced, and fail-open—never auto-execute user scripts or block `Stop` unconditionally.
