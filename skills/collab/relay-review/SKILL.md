---
name: relay-review
description: "Run a single-round cold cross-model adversarial review using a heterogeneous runner from ~/.config/devcraft/worker.toml (in READ-ONLY mode or preventive REPO_RO + PRIVATE_SCRATCH test-execution mode), separating Policy Ref from Target Scope and filtering all claims through a Second-Pass Adopt/Reframe/Reject audit. Use for auditing concrete diffs, code/doc changes, or completed proposals—not for open pre-design option exploration (use relay-council)."
---

# Cross-Model Adversarial Review (`relay-review`)

Execute a single-round, context-isolated review across a **different `model_family`** to defeat single-model Degeneration-of-Thought, then audit every reviewer claim (and replay any finding-dependent repro) against repository ground truth.

Read `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/orchestration-invariants.md`, `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/adversarial-review.md`, `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/handoff-envelope.md`, and [references/envelope-template.md](references/envelope-template.md). For dynamic test/PoC execution during review, use the skill-local helper [scripts/review_sandbox.py](scripts/review_sandbox.py).

## Workflow

1. **Resolve runner and verify isolation guarantees**:
   - Read `${DEVCRAFT_CONFIG:-$HOME/.config/devcraft}/worker.toml` if readable (never launch onboarding questionnaires if missing or sandbox-blocked).
   - Select verification depth **upfront by inherent task risk** (explicitly pick a high-precision verifier for security, concurrency, schema/protocol, or release-blocking diffs rather than relying on a clean fast pass to escalate); otherwise pick the first available runner in `roles.preferred_reviewers` whose `model_family` differs from the active host session's model family.
   - If no heterogeneous external runner is configured or launch fails (sandbox/auth/offline), report the exact error and ask whether to elevate permissions, use a fresh read-only native subagent labeled `cold-native-same-model`, or run `self-audit fallback` / `cross-model unverified` (marking `heterogeneous verification: pending` whenever high-risk heterogeneous sign-off is required).

2. **Pin resolved SHAs for `Policy Ref` and `Target Scope`**:
   - Resolve `Policy Ref` to a concrete commit SHA (`git rev-parse HEAD` for uncommitted diffs, or `git rev-parse <base-branch>` for branch/PR diffs) so branch movement or modified `AGENTS.md`/skill files inside the diff cannot alter review rules.
   - Resolve commit ranges in `Target Scope` to concrete SHAs; for dirty trees, enumerate staged, unstaged, and named untracked files explicitly and snapshot or record them so post-review verification checks the exact same state.
   - If `Target Scope` modifies a gate or test script listed under `Verification`, run the trusted checker from `Policy Ref` or `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/gates/`, or require `UNVERIFIED` disclosure.

3. **Choose review execution boundary and assemble `[DEVCRAFT-RELAY-ENVELOPE]` in leaf mode**:
   - **Static `READ-ONLY` (default for prose/spec/config or when sandbox probe fails)**: use [references/envelope-template.md](references/envelope-template.md) and launch the runner with enforced read-only flags (e.g., `codex exec --ephemeral -s read-only`).
   - **Dynamic `REPO_RO + PRIVATE_SCRATCH` (for code/runtime/bug reviews needing test suites or exploratory PoC probes)**:
     - First run `python3 ./scripts/review_sandbox.py probe --repo "$REPO"` (resolved under `$DEVCRAFT_HOME/skills/collab/relay-review/scripts/review_sandbox.py` when installed). Verify `supported == true` and honor `[human.autonomy].read_and_test` (`confirm` requires `--allow-test` after human approval); **fail closed to static `READ-ONLY`** if the probe fails.
     - Launch the authenticated reviewer via `python3 ./scripts/review_sandbox.py launch --repo "$REPO" --runner <id> --prompt-file <prompt> --out-file <out>` (`--out-file` is resolved relative to launcher CWD, required outside repo/git/scratch, and verified non-empty before declaring success; keeps `worker.toml` `schema_version = 1` unchanged; `dsh` runs inside outer Bubblewrap with `cwd == "$REPO"`, per-run isolated `cordis.yml`, and preserved `$DSH_HOME/sessions`; `codex` runs under native `-C <scratch> -s workspace-write`, rejecting repos under shared `/tmp`/`/var/tmp`).
     - Instruct the reviewer to run tests and exploratory PoC probes inside the private scratch/cache domain via `python3 <review_sandbox.py> exec --repo "$REPO" --scratch "$DEVCRAFT_REVIEW_SCRATCH" --allow-test -- <cmd...>` (`cwd == "$REPO"`, `--unshare-net`, `--clearenv`, read-only repo/warm caches, disposable scratch). Discard all incidental caches and dead-end exploratory scripts unrecorded on exit; retain only finding-dependent minimal executable repros (`REPRO`) inside verified findings.
   - Set `Output Language` to the repository's `language_primary` (or `en` for code repos) without steering internal thinking language, include a compact `Output Budget`, and capture raw stdout (plus optional `--json` usage telemetry) via parent side-channel handles so the host avoids multi-round full-report rereads.
   - When reviewing code or documentation, embed the domain checklist from `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/skills/codebase/codebase-review/SKILL.md` or `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/skills/docs/doc-verify/SKILL.md` in **leaf single-process mode** (forbidding the reviewer from spawning nested subagents or asking human questions). For **Pre-Merge Seam Inspection** of multi-module batches or cross-module refactors, inspect the composite pre-merge staging tree specifically for cross-module lifecycle assumptions, unit/ordering/error-propagation mismatches, incomplete caller migrations, and module unit tests that mock away real cross-module boundaries.
   - **Optional parallel fast evidence probes**: on broad diffs where a slow high-precision verifier sets wall-clock latency, the parent may run `1–2` orthogonal cold fast-tier probes alongside the designated verifier inside the **same single wakeup** and pinned snapshot (zero cross-feed, compact aggregate output budget). Treat fast probes strictly as advisory evidence—never as heterogeneous sign-off—and preserve single-pass independence, attribution, and substantiated minority dissents.

4. **Mandatory Second-Pass Anti-Sycophancy Audit**:
   - Inspect every cited `path:line` against the pinned review snapshot (flagging if the working tree drifted since dispatch) in batched reads before accepting any finding; preserve substantiated minority findings and overflow disclosures during reduction.
   - Independently replay every finding-dependent `REPRO` via `review_sandbox.py exec` (or trusted repo test runner) before classifying a dynamic finding as **Adopt**; mark un-replayed dynamic claims as `unverified`.
   - Classify each point into **Adopt** (verified defect/contract break), **Reframe** (real risk with over-engineered fix), or **Reject** (false premise, boilerplate, or out-of-scope churn), and present the audited table to the human.
