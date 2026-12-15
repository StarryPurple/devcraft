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

Mandatory Pre-Edit & Purity Rules:
- Scan upstream callers, importers, and sibling tests before editing.
- Fix root causes cleanly; do not add broad exception-swallowing, silent fallbacks, or out-of-allowlist edits.
- Never run git commit, git push, or modify shared git config/refs.

Non-Goals:
<EXPLICIT_OUT_OF_SCOPE_FILES_AND_REFACTORS>

Verification (must execute and report exact exit codes; report NONE only if blocked before running):
<EXACT_TEST_AND_LINT_COMMANDS>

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

1. `git -C <wt_path> status --porcelain` and `git -C <wt_path> diff "$BASE_SHA"`: confirm every modified, staged, or untracked path is inside `Write Boundary`, inspect every untracked file's type and full contents, and reject unexpected symlinks or escape artifacts.
2. Inspect every diff hunk and new file for hidden contract drift, swallowed errors, or weakened test assertions.
3. Integrate the exact audited tracked diff plus audited untracked files onto the primary worktree and re-run the target repository's verification gate before cleanup (`git worktree remove <wt_path>`).
