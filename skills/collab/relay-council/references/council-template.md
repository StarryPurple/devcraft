# Outbound Envelope Template (`relay-council`)

```text
[DEVCRAFT-RELAY-ENVELOPE]
Role: BLIND_COUNCIL (independent cold analysis — do NOT spawn subagents or ask interactive questions)
Repo Root: <ABSOLUTE_REPO_ROOT>
Policy Ref: <COMMIT_SHA_OR_HEAD>
Target Scope: <RELEVANT_SUBSYSTEMS_OR_FILES>
Write Boundary: READ-ONLY (runner-enforced)

Objective & Spec:
<NEUTRAL_QUESTION_SYMPTOMS_AND_CONSTRAINTS_WITHOUT_BIAS>

Non-Goals:
- Do not edit files or execute mutating commands.
- Do not hedge without citing concrete file:line evidence.

Verification (read-only commands permitted):
<READ_ONLY_DIAGNOSTIC_COMMANDS_OR_NONE>

Counter-Bias:
<RUNNER_COUNTER_BIAS_FROM_WORKER_TOML_OR_NONE>

Output Schema:
STATUS: OK | PARTIAL | BLOCKED
COMMANDS_RUN: <cmd -> exit_code | NONE>
DIAGNOSIS_OR_OPTIONS:
- <claim or option>: backed by <path:line / command evidence>
RISKS_AND_FAILURE_MODES:
- <concrete failure scenario>
RECOMMENDATION:
- <1-2 sentence bottom-line recommendation>
```
