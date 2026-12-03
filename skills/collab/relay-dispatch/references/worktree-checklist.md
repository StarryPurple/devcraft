# Bounded Worker Envelope & Audit Checklist (`relay-dispatch`)

```text
[DEVCRAFT-RELAY-ENVELOPE]
Role: BOUNDED_WORKER (isolated git worktree — do NOT run git commit/push or ask interactive questions)
Repo Root: <ABSOLUTE_WORKTREE_PATH>
Policy Ref: <BASE_COMMIT_SHA>
Target Scope: <LOCKED_MODULE_AND_INTERFACE_SPEC>
Write Boundary: ALLOWLIST ONLY -> <COMMA_SEPARATED_REL_PATHS>

Objective & Spec:
<EXACT_BEHAVIOR_AND_SIGNATURE_CONTRACT>

Mandatory Pre-Edit & Purity Rules:
- Scan upstream callers, importers, and sibling tests before editing.
- Fix root causes cleanly; do not add broad exception-swallowing, silent fallbacks, or out-of-allowlist edits.
- Never run git commit, git push, or modify shared git config/refs.

Non-Goals:
<EXPLICIT_OUT_OF_SCOPE_FILES_AND_REFACTORS>

Verification (must execute and report exact exit codes):
<EXACT_TEST_AND_LINT_COMMANDS>

Counter-Bias:
<RUNNER_COUNTER_BIAS_FROM_WORKER_TOML_OR_NONE>

Output Schema:
STATUS: OK | BLOCKED
COMMANDS_RUN: <cmd -> exit_code>
CHANGED_FILES: <list>
DIFF_STAT: <git diff --stat output>
NOTES_OR_BLOCKERS: <concise root-cause summary or exact blocker>
```

## Post-Run Primary Audit Checklist

1. `git -C <wt_path> status --porcelain`: confirm every modified/added path is inside `Write Boundary` and zero unexpected symlinks or untracked artifacts exist.
2. Inspect every diff hunk for hidden contract drift, swallowed errors, or weakened test assertions.
3. Re-run the target repository's verification gate on the integrated primary worktree before cleanup (`git worktree remove <wt_path>`).
