---
name: relay-council
description: "Fan out a pre-design architecture trade-off, root-cause diagnosis, or codebase investigation to 2-3 independent cold read-only models in parallel with zero peer cross-talk, then synthesize verified consensus vs. divergence against live repository code. Use for open option exploration or multi-hypothesis diagnosis—not for auditing a concrete diff or completed proposal (use relay-review) or interactive 1-on-1 premise questioning (invoke manual dialog-grill/dialog-spar)."
---

# Independent Blind Multi-Model Council (`relay-council`)

Gather genuinely independent perspectives on hard architectural trade-offs (including **pre-implementation design discussions** as well as post-hoc debugging) without multi-round debate groupthink. Read `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/orchestration-invariants.md`, `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/adversarial-review.md`, `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/collaboration/handoff-envelope.md`, and [references/council-template.md](references/council-template.md).

## Workflow

1. **Select independent read-only advisors and verify isolation capabilities**:
   - Read `roles.preferred_council` (or `preferred_reviewers`) from `${DEVCRAFT_CONFIG:-$HOME/.config/devcraft}/worker.toml` if available, or confirm runners in-turn. Prefer heterogeneous external CLIs over expensive cold same-model subagents for routine breadth unless context quarantine or host-only tools justify a native subagent.
   - Before launch, verify each advisor's runtime capabilities: **fresh/cold context** (never fork or inherit the parent conversation), **read-only enforcement**, and **model family diversity**. Disclose which independence guarantees were actually supplied in the final synthesis.
   - Launch each advisor **independently in read-only mode** with the identical neutral problem brief and resolved `Policy Ref` SHA (or, strictly for repo-less pre-design, `PROTOCOL_BASELINE:<sha-or-digest>` anchored to an immutable protocol ref separate from the proposal under audit, or `NONE (pre-design)` when no baseline exists)—never pass your preferred hypothesis or another advisor's output into the prompt.

2. **Dispatch `[DEVCRAFT-RELAY-ENVELOPE]` (`Role: BLIND_COUNCIL`)**:
   - Use [references/council-template.md](references/council-template.md) with an explicit repo-aligned `Output Language` (observable output only) and compact `Output Budget` so every advisor inspects the pinned repository state (or pinned protocol/spec baseline for code-free pre-design) cold and returns evidence-backed root causes or design options. Capture raw stdout (plus optional `--json` usage telemetry) via parent side-channel handles so read-only advisors stay zero-write.
   - **Optional fast-tier supplementary lenses inside the slow advisor's window**: when a slow heterogeneous advisor sets the critical path on a broad problem, the parent may launch `2–3` orthogonal, cold fast-tier probes (for example, invariants/edge cases, call-sites/tests/configs, or dated external docs) inside the **same single batch wakeup** against the identical pinned `Policy Ref`/snapshot with compact aggregate output budgets and zero cross-feed. Classify differentiated fast probes strictly as **supplementary evidence**—never as additional independent council votes—while keeping core voting advisors on the identical neutral brief.

3. **Evidence-grounded synthesis (no majority-vote rubber-stamping)**:
   - Ingest advisor outputs in a single batch (or via deterministic reduction when aggregate volume is large), deduplicating coordinates while **preserving attribution, substantiated minority dissents, and overflow disclosures**.
   - Verify each advisor's cited `path:line` claims directly against the pinned codebase or `PROTOCOL_BASELINE` (or audit explicit failure-mechanism bounds when `Policy Ref` is `NONE (pre-design)`; a lone advisor citing a real bug or concrete failure mechanism beats two advisors sharing a surface assumption).
   - Report a concise table: `Runtime Guarantees Supplied`, `Convergent Verified Facts`, `Divergent Claims & Codebase Verdict`, and `Recommended Action`.
