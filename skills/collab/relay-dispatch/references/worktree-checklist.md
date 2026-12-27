# Bounded Worker Envelope & Audit Checklist (`relay-dispatch`)

```text
[DEVCRAFT-RELAY-ENVELOPE]
Role: BOUNDED_WORKER (isolated git worktree — do NOT run git commit/push or ask interactive questions)
Repo Root: <ABSOLUTE_WORKTREE_PATH>
Policy Ref: <RESOLVED_COMMIT_SHA>
Target Scope: <LOCKED_MODULE_AND_INTERFACE_SPEC>
Write Boundary: WORKTREE + ALLOWLIST (post-hoc audited) -> <COMMA_SEPARATED_REL_PATHS>
Output Language: <EXPLICIT_OR_REPO_PRIMARY_OR_EN> (observable output only; keep schema keys, identifiers, commands, and verbatim evidence literal)

Objective & Spec:
<EXACT_BEHAVIOR_AND_SIGNATURE_CONTRACT>
# Optional (only for compute-, batch-, I/O-, or GPU-heavy leaves—relay workers ignore foreground managed blocks and isolated DSH_HOME omits ~/.dsh/AGENTS.md):
# Performance & Resource Bounds: <representative input, correctness tolerance, target throughput/latency, RAM/VRAM & thread-cap limits; keep simpler code if measurements favor it>

Mainline Wiring Checklist (complete every applicable, authorized item before `STATUS: OK`; emit `STATUS: BLOCKED` immediately on allowlist/permission barriers or unresolvable ambiguities):
1. <implement core change inside allowlist>
2. <wire change into every in-scope caller / export seam>
3. <delete superseded legacy code/config paths in place>
4. <execute the concrete Verification command below>

Mandatory Pre-Edit & Purity Rules:
- Scan upstream callers, importers, and sibling tests before editing.
- Fix root causes cleanly; do not add broad exception-swallowing, silent fallbacks, or out-of-allowlist edits.
- Edit canonical files in place and delete superseded files in the same change: never create `v1`/`v2`/`_old`/`_bak`/`_legacy`/`_rewrite` or sibling `_new`/`_copy`/`foo2` shadow copies as makeshift backups (checkpoint via Git or detached `GIT_DIR` under `~/.local/share/devcraft/subvcs/` before replacement rewrites; keep `gates/check-shadow-versions.sh` green).
- Never run git commit, git push, or modify shared git config/refs.

Non-Goals:
<EXPLICIT_OUT_OF_SCOPE_FILES_AND_REFACTORS>

Verification (must execute against trusted checker/test revision and report exact exit codes; report `UNVERIFIED` / `NONE` only if blocked before running):
<EXACT_TEST_AND_LINT_COMMANDS>
# Optional measured run for heavy workloads:
# python3 "${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/skills/codebase/codebase-perf/scripts/perf_run.py" --label candidate -- <REPRESENTATIVE_BENCH_CMD>

Counter-Bias:
<RUNNER_COUNTER_BIAS_FROM_WORKER_TOML_OR_NONE>

Output Schema:
STATUS: OK | PARTIAL | BLOCKED
COMMANDS_RUN: <cmd -> exit_code | NONE>
CHANGED_FILES: <list | NONE>
DIFF_STAT: <git diff "$BASE_SHA" --stat output + untracked files | NONE>
VERIFICATION: <pass/fail summary tied to COMMANDS_RUN or exact blocker>
NOTES_OR_BLOCKERS: <concise root-cause summary or exact missing precondition>
```

## Post-Run Primary Audit Checklist

1. Run `python3 $DEVCRAFT_HOME/skills/collab/relay-dispatch/scripts/dispatch_worker.py audit --worktree <wt_path> --base-sha "$BASE_SHA" --allow <rel_path> ...` (or inspect NUL-delimited `git -C <wt_path> status --porcelain=v1 -z --untracked-files=all` and `git -C <wt_path> diff "$BASE_SHA"`): confirm `HEAD == "$BASE_SHA"`, every modified, staged, or untracked path is inside `Write Boundary`, inspect every untracked file's type and full contents, and reject unexpected symlinks, special files, or escape artifacts.
2. Inspect every diff hunk and new file for hidden contract drift, swallowed errors, weakened test assertions, or mocked-away module boundaries; confirm cross-module seam correctness via the unmocked producer-to-consumer checks in step 3.
3. For multi-module batches or cross-module refactors, apply the exact audited tracked diffs plus audited untracked files onto a detached staging worktree pinned to `BASE_SHA`, verify **passing unmocked producer-to-consumer mainline/contract tests** (sealed outside worker `Write Boundary`), and complete an **adjudicated cold Seam Inspection** (`relay-review`) on that same pinned composite before primary integration (re-verify if the composite drifts).
4. Integrate the exact audited tracked diff plus audited untracked files onto the primary worktree and run final repository gates (plus cold heterogeneous verification for high-risk diffs) before authorized cleanup (`dispatch_worker.py cleanup --confirm-git` / `git worktree remove <wt_path>` + `git worktree prune`; preserve dirty/failed worktrees until inspected).

## Explicit Trusted Write-Mode Adapters (`scripts/dispatch_worker.py`)

`worker.toml` (`schema_version = 1`) stores only `read_only_args` and never adds secret-bearing env keys. `scripts/dispatch_worker.py` derives write-mode invocations strictly through explicit trusted adapters (failing closed on unknown runners and honoring `[human.autonomy]` gates):

- **`dsh` adapter**: launches `dsh --profile headless <prompt>` with `DSH_PERMISSION_MODE=workspace-write` and an isolated temporary `DSH_HOME` (fresh empty `sessions/`, `storages/`, `attachments/`, copied `profiles/headless/`, symlinked static runtime assets) cleaned up after telemetry capture.
- **`codex` adapter**: launches `codex exec --ephemeral --json -s workspace-write` carrying over only allowlisted `-m` / `-c` flags from `worker.toml`.
- **Operational caveats (version-tested adapter, not a kernel sandbox)**: symlinks do not enforce OS-level read-only permissions on credential files; copied profile files can drift across CLI upgrades; assert candidate-local package imports (for example, `PYTHONPATH="$WT/src"` in Python) so editable installs never shadow worktree edits.
