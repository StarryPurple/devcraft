---
name: dialog-brief
description: "Explicitly format a high-density human decision, verification, or handoff briefing: lead with the direct verdict, separate live-verified facts from unexecuted hypotheses, and list rejected options with concrete failure modes. Invoke manually for milestone sign-offs or session handoffs."
disable-model-invocation: true
---

# Decision & Verification Briefing (`dialog-brief`)

Emit a scannable, high-signal briefing for human sign-off or session handoff without re-narrating visible diffs. Follow `$DEVCRAFT_HOME/protocols/communication/human-reporting.md` for interactive 1-on-1 sign-offs; when asked to draft an asynchronous push alert, daily pulse, weekly digest, or literature radar for a bot or team channel, follow `$DEVCRAFT_HOME/protocols/communication/broadcast-digest.md` instead (both distinct from `prose-standard`, which governs committed repository documents).

## Output Sections

1. **Verdict / Current State**: 1–2 sentences stating the decision recommendation or completion status.
2. **Verified Evidence**: exact commands executed, exit codes, and `path:line` facts confirmed in this session.
3. **Unverified / Assumed Scope**: anything inferred statically, blocked by sandbox/environment limits, or deferred.
4. **Trade-Offs & Rejected Options** *(when choosing a design)*: `Option | Verdict | Concrete Failure Mode / Cost`.
5. **Open Human Decisions** *(omit if none)*: exact decision needed next.
