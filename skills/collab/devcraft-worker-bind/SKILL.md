---
name: devcraft-worker-bind
description: "Explicitly calibrate and persist this worker's local human-interaction preferences and multi-agent runner bindings in ~/.config/devcraft/worker.toml, plus optional idempotent managed blocks in user-level client instruction files. Invoke manually when setting up a workstation, updating personal preferences, or running --unbind."
disable-model-invocation: true
---

# Bind Worker Preferences & Local Runners (`devcraft-worker-bind`)

Calibrate personal **Human ↔ Agent** preferences and **Agent ↔ Agent** runner bindings once on this machine with **zero repository footprint**.

## Shared Asset & Helper Anchor

- Shared protocols and templates live under `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}` (`$DEVCRAFT_HOME/protocols/` and `$DEVCRAFT_HOME/templates/collab/worker.toml.tmpl`).
- Execute all filesystem probes, atomic `worker.toml` writes, and managed-block edits through [scripts/bind_worker.py](scripts/bind_worker.py).
- **Allowed writes**: `${DEVCRAFT_CONFIG:-$HOME/.config/devcraft}/worker.toml` (`0600`) and user-confirmed global client instruction files (`~/.claude/CLAUDE.md`, `${CODEX_HOME:-~/.codex}/AGENTS.md`, `${DSH_HOME:-~/.dsh}/AGENTS.md`, `~/.gemini/GEMINI.md`).
- **Forbidden writes**: never edit any file inside a target project repository or inside `$DEVCRAFT_CONFIG/protocols/`.

## Workflow

### 1. Presence-only local probe (zero secret reads)

Run `python3 <skill_dir>/scripts/bind_worker.py probe --json` to inspect:
- Existing `worker.toml` status (`missing`, `configured`, `disabled`, `invalid`).
- Available CLI binaries on `PATH` (`claude`, `codex`, `dsh`, `herdr`, `gemini`, `agy`)—never inspect API keys, auth tokens, or `.env` files.
- Client global instruction file state, including whether `${CODEX_HOME:-~/.codex}/AGENTS.override.md` shadows `AGENTS.md`.

### 2. One-time Worker Grill (ask only human decisions)

Present detected CLIs concisely, then confirm:
1. **Human interaction preferences (`[human]`)**:
   - Preferred conversation language and identifier rule (`en-literal` vs. `localized`).
   - Default verbosity (`concise` | `balanced` | `detailed`) and pushback directness (`direct` | `measured`).
   - Graded autonomy (`[human.autonomy]`: `read_and_test`, `code_edits`, `destructive_or_git` as `auto` or `confirm`).
   - Short personal rules (`custom_rules`, recommended `<=5`; exceeding warns on stderr rather than rejecting), or opt out (`--disable` records `status = "disabled"` so no future prompt nags). For compute-, batch-, I/O-, or GPU-heavy workflows, offer the optional workload-gated efficiency preset from `$DEVCRAFT_HOME/templates/collab/worker.toml.tmpl` pointing to `codebase-perf` (leaving non-compute users at zero ambient prompt tax).
2. **Multi-agent runner & role bindings (`[runners]`, `[roles]`)**:
   - Map installed CLIs (or arbitrary local executables/wrappers) to concrete vendor `model_family` slugs (e.g., `openai`, `anthropic`, `google`, `deepseek`—avoid collapsing distinct providers into `"other"`), read-only flags, and an optional single-line `counter_bias` (see `$DEVCRAFT_HOME/protocols/collaboration/model-profiles.md` for positive-anchored templates; start empty until an observable failure mode recurs).
   - Select `preferred_reviewers`, `preferred_council`, `preferred_workers`, `max_parallel_workers` (positive integer `>= 1`, default `2`; worker-local host-resource concurrency budget with no static upper ceiling), and `worktree_root`.
3. **Optional client managed blocks**:
   - Confirm which user-level global instruction files (if any) should receive the `<!-- begin:devcraft-human -->` block (recommended `<=15` lines; exceeding warns on stderr). Warn if `AGENTS.override.md` is non-empty in `CODEX_HOME`.

### 3. Apply or Unbind Deterministically

- **Bind / Update**: pass the confirmed TOML payload via stdin to `python3 <skill_dir>/scripts/bind_worker.py apply --stdin` (with repeated `--target <client_file>` for approved global files).
- **Unbind**: when the user asks to remove injected global blocks, run `python3 <skill_dir>/scripts/bind_worker.py unbind` (add `--purge-profile` only if the user explicitly requests deleting `worker.toml`).
