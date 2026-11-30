# Sensor Graduation Protocol

Use this protocol during `codebase-gc` Pass 4 to convert recurring code-review findings, agent mistakes, or mechanically checkable rules in repo-local skills into deterministic, self-correcting checks.

## When to graduate a finding into a sensor

Graduate a finding or prose rule **only** when all three hold:
1. **Recurrence**: the same mistake happened more than once, or carries high blast radius (security, data loss, silent corruption, boundary breach).
2. **Mechanical decidability**: the violation can be detected deterministically from syntax, AST, types, imports, or repository metadata without high false-positive noise.
3. **Clear ablation win**: enforcing the check prevents real defects without slowing the local inner loop past acceptable hook latency.

If a rule requires nuanced human design judgment (e.g., naming taste or module cohesion), keep it in `codebase-review` or declarative architecture docs instead of writing a noisy linter.

## Escalation ladder (pick the lightest mechanism that works)

Always choose the earliest rung that cleanly detects the violation:

| Rung | Mechanism | Example |
| :--- | :--- | :--- |
| **1. Built-in linter / compiler flag** | Enable an existing rule in `ruff`, `oxlint`, `clippy`, `golangci-lint`, `tsconfig`, or `shellcheck` | Ban unused vars, empty catches, unsafe casts, or high cyclomatic complexity |
| **2. Native boundary checker** | Add a module/layer rule in `tach`, `dependency-cruiser`, `depguard`, `ArchUnit`, or workspace crate visibility | Block `cli/` from importing `storage/` directly |
| **3. Polyglot AST matcher** | Write a concise `ast-grep` (`sgconfig.yml`) or `Semgrep` rule | Ban `subprocess.run(..., shell=True)` outside `sandbox/`; ban direct `os.environ[...]` outside `config/` |
| **4. Repo-native `verify-*` script** | Write a focused script in the repo's own language (e.g., `scripts/verify-*.ts`, `verify_*.py`, `xtask`, or Bash) | Cross-file ownership checks, entry-point parity, suppression-count ratchets |

## Remediation-embedded diagnostic contract

Every custom AST rule or `verify-*` script must print diagnostics in this exact structure so AI agents fix violations in one turn:

```text
<RULE_ID> <path>:<line> <what violated the rule>. Fix: <concrete action naming the canonical helper, module, or command>.
```

Example:
```text
CB-CFG-01 src/cli/run.py:42 Direct os.environ read outside src/config/. Fix: read the setting via src/config/settings.py:load_settings().
```

Avoid vague errors (`"Forbidden pattern detected"`) that force the agent to guess the intended replacement.

## Required validation before landing a new sensor

1. **Positive + negative fixture test**: prove the sensor rejects a minimal violating fixture and accepts a minimal compliant fixture (including allowed exemptions).
2. **Zero false positives on `HEAD`**: run the sensor across the full repository; either fix existing violations in a dedicated commit or pin an explicit shrinking baseline.
3. **Hook & CI parity**: wire fast sensors into local hooks (after sequential formatters, never racing mutating steps) and CI; wire heavier repo-wide sensors into pre-push and CI.
4. **Coverage-verified prose pruning**: before deleting the original prose rule from `AGENTS.md`, `docs/architecture.md`, or `.agents/skills/*`, verify three conditions:
   - **Equivalent scope**: the sensor covers the same file paths, dynamic/generated edge cases, and entry points as the prose rule (do not silently narrow an invariant).
   - **Equivalent exceptions**: allowed opt-outs or exemptions match the intended policy.
   - **Normal-entrypoint enforcement**: the sensor runs through the standard check command and CI, not an unreferenced script.
   Once verified, delete duplicated prose predicates while retaining a concise pre-edit pointer if knowing the constraint upfront materially shapes design before editing.
5. **Document ownership**: register the check command in root `AGENTS.md` (one line) if it introduces a new command, or keep it automatically invoked by the existing single check entrypoint.
