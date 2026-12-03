# Agent-to-Agent Handoff Envelope Spec (`[DEVCRAFT-RELAY-ENVELOPE]`)

Typed wire contract for all `relay-*` dispatches (`relay-review`, `relay-council`, `relay-dispatch`). Replaces lossy natural-language summaries at inter-agent seams.

## Required Outbound Envelope Fields

Every prompt sent to a delegated subagent or external CLI must begin with the literal sentinel `[DEVCRAFT-RELAY-ENVELOPE]` on line 1 and supply:

| Field | Requirement | Purpose |
| :--- | :--- | :--- |
| `Role` | `READ_ONLY_REVIEWER` \| `BLIND_COUNCIL` \| `BOUNDED_WORKER` | Sets execution posture and overrides foreground human-reporting blocks. |
| `Repo Root` | Absolute path | Anchors all relative path citations. |
| `Policy Ref` | Commit SHA or ref (e.g., `HEAD`, `main`) | Base commit from which `AGENTS.md` and `docs/architecture.md` are authoritative—prevents a diff under review from weakening its own review rules. |
| `Target Scope` | Explicit diff command, file list, or commit range | Separates the artifact under inspection/modification from `Policy Ref`; for dirty trees, state explicitly whether staged, unstaged, and named untracked files are included. |
| `Write Boundary` | `READ-ONLY (runner-enforced)` or explicit relative file allowlist | Must be backed by runner flags (e.g., `-s read-only` or isolated `git worktree`). |
| `Objective & Spec` | Self-contained task goal and acceptance criteria | Zero raw chat-transcript dumping. |
| `Non-Goals` | Explicit out-of-scope files, refactors, and actions | Prevents opportunistic scope creep and unauthorized `git commit`/`push`. |
| `Verification` | Exact read-only or test commands to run (from `Policy Ref`) | Requires reporting exact command strings and numeric exit codes. |
| `Counter-Bias` | Optional 1–2 line advisory note from `worker.toml` | Subordinate to `Policy Ref` rules and real system-boundary validation; curbs internal defensive bloat or wrapper churn without suppressing genuine boundary error handling. |
| `Output Schema` | Exact required return sections | Enforces deterministic parsing by the Primary Architect. |

## Non-Interactive Execution & Return Contract

1. **Zero interactive questioning**: delegated runs must never pause to ask the human questions. If blocked by missing context, permission denial, or allowlist boundaries, halt immediately and emit `STATUS: BLOCKED` with the exact missing precondition and any partial evidence.
2. **Required return header**: every delegated response begins with `STATUS: OK | BLOCKED`, `COMMANDS_RUN: <cmd -> exit_code | NONE>`, and role-specific structured payload (`FINDINGS` ranked `Critical | Major | Minor` with `path:line` for review; `DIAGNOSIS / OPTIONS / RISKS` for council; `CHANGED_FILES / DIFF_STAT / VERIFICATION` for bounded worker).
3. **Post-run workspace check (`BOUNDED_WORKER`)**: before integrating any worker output, the Primary Architect runs `git status --porcelain` and `git diff` in the worker's worktree to reject untracked escape files, unexpected symlinks, edits outside `Write Boundary`, or conflicts against an updated primary base ref.
