# Outbound Envelope Template (`relay-council`)

```text
[DEVCRAFT-RELAY-ENVELOPE]
Role: BLIND_COUNCIL (independent cold analysis — do NOT spawn subagents or ask interactive questions)
Repo Root: <ABSOLUTE_REPO_ROOT_OR_PROTOCOL_ROOT>
Policy Ref: <RESOLVED_COMMIT_SHA | PROTOCOL_BASELINE:<sha-or-digest> | NONE (pre-design)>
Target Scope: <RELEVANT_SUBSYSTEMS_FILES_OR_PRE_DESIGN_SPEC>
Write Boundary: READ-ONLY (runner-enforced)
Output Language: <EXPLICIT_OR_REPO_PRIMARY_OR_EN> (observable output only; keep schema keys, identifiers, commands, and verbatim evidence literal)

Objective & Spec:
<NEUTRAL_QUESTION_SYMPTOMS_AND_CONSTRAINTS_WITHOUT_BIAS>

Non-Goals:
- Do not edit files or execute mutating commands.
- Do not hedge without citing concrete file:line evidence (or explicit first-principles / failure-mechanism bounds when Target Scope is a code-free pre-design).
- Batch independent file reads in the opening pass; omit raw file dumps and filler prose.

Verification (read-only commands permitted):
<READ_ONLY_DIAGNOSTIC_COMMANDS_OR_NONE>

Counter-Bias:
<RUNNER_COUNTER_BIAS_FROM_WORKER_TOML_OR_NONE>

Output Schema (Output Budget: <= 400-700 words; preserve unique dissents and disclose overflow explicitly):
STATUS: OK | PARTIAL | BLOCKED
COMMANDS_RUN: <cmd -> exit_code | NONE>
DIAGNOSIS_OR_OPTIONS:
- <claim or option>: backed by <path:line / command evidence / failure mechanism>
RISKS_AND_FAILURE_MODES:
- <concrete failure scenario>
RECOMMENDATION:
- <1-2 sentence bottom-line recommendation>
```
