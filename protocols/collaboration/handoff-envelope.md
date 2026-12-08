# Agent-to-Agent Handoff Envelope Spec (`[DEVCRAFT-RELAY-ENVELOPE]`)

Typed wire contract for all `relay-*` dispatches (`relay-review`, `relay-council`, `relay-dispatch`). Replaces lossy natural-language summaries at inter-agent seams.

## Required Outbound Envelope Fields

Every prompt sent to a delegated subagent or external CLI must begin with the literal sentinel `[DEVCRAFT-RELAY-ENVELOPE]` on line 1 and supply:

| Field | Requirement | Purpose |
| :--- | :--- | :--- |
| `Role` | `READ_ONLY_REVIEWER` \| `BLIND_COUNCIL` \| `BOUNDED_WORKER` | Sets execution posture and overrides foreground human-reporting blocks. |
| `Repo Root` | Absolute path | Anchors all relative path citations. |
| `Policy Ref` | Concrete commit SHA resolved before dispatch (`git rev-parse`) | Immutable base commit from which `AGENTS.md` and `docs/architecture.md` are authoritative—prevents symbolic branch drift or a diff under review from weakening its own review rules. |
| `Target Scope` | Explicit commit SHA range, file list, or captured dirty-tree scope | Separates the artifact under inspection/modification from `Policy Ref`; for dirty trees, state explicitly whether staged, unstaged, and named untracked files are included and keep the same snapshot for post-review verification. |
| `Write Boundary` | `READ-ONLY (runner-enforced)` or `WORKTREE + ALLOWLIST (post-hoc audited)` | Distinguish **preventive runner enforcement** (`-s read-only` for read-only roles) from **directory isolation + post-hoc audit** (`git worktree` isolates the checkout, while per-file allowlist enforcement happens during the Primary Architect's post-run diff audit because linked worktrees share `.git` metadata and do not kernel-restrict individual paths). |
| `Objective & Spec` | Self-contained task goal and acceptance criteria | Zero raw chat-transcript dumping. |
| `Non-Goals` | Explicit out-of-scope files, refactors, and actions | Prevents opportunistic scope creep and unauthorized `git commit`/`push`. |
| `Verification` | Exact substantive test or inspection commands + trusted checker revision | Requires reporting exact command strings and numeric exit codes for **substantive behavioral/functional verification** plus any failed or blocked checks; under the Silent Maintenance Axis ([../communication/expression-invariants.md](../communication/expression-invariants.md)), omit passing format, lint, or doc-hygiene gate narration unless that gate failed or is the target of change. When `Target Scope` modifies the gate/checker script itself, pin a trusted checker revision from `Policy Ref` or `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/gates/`—or explicitly disclose `checker modified in target scope` under `UNVERIFIED`. |
| `Counter-Bias` | Optional 1–2 line advisory note from `worker.toml` | Subordinate to `Policy Ref` rules and real system-boundary validation; curbs internal defensive bloat or wrapper churn without suppressing genuine boundary error handling. |
| `Output Schema` | Exact required return sections | Enforces deterministic parsing by the Primary Architect. |

## Non-Interactive Execution & Return Contract

1. **Zero interactive questioning**: delegated runs must never pause to ask the human questions. If blocked by missing context, permission denial, or allowlist boundaries before completing the scoped task, halt immediately and emit `STATUS: BLOCKED` with the exact missing precondition and any partial evidence.
2. **Required return header**: every delegated response begins with `STATUS: OK | PARTIAL | BLOCKED` (`OK` = completed the scoped task and all permitted checks; `PARTIAL` = completed static/scoped analysis with some verification commands unexecuted due to sandbox or environment limits, itemized under `UNVERIFIED`; `BLOCKED` = halted early without completing the scoped task), `COMMANDS_RUN: <cmd -> exit_code | NONE>` (substantive behavioral/functional checks plus any failed or blocked commands; omit passing format/lint/structure gate chatter), and role-specific structured payload (`FINDINGS` ranked `Critical | Major | Minor` with `path:line` for review; `DIAGNOSIS / OPTIONS / RISKS` for council; `CHANGED_FILES / DIFF_STAT / VERIFICATION` for bounded worker).
3. **Post-run workspace check (`BOUNDED_WORKER`)**: before integrating any worker output, the Primary Architect inspects `git -C <wt_path> status --porcelain`, compares all tracked changes (staged and unstaged) against the pinned `BASE_SHA` via `git -C <wt_path> diff "$BASE_SHA"`, inspects every untracked path's file type (rejecting symlinks) and full contents, rejects edits outside `Write Boundary`, and integrates only the exact audited changes against an un-drifted base ref.
