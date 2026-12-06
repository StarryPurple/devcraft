# Human-Facing Interaction Protocol (Set A: Human ↔ Agent)

Baseline contract for foreground interactions between an agent and the human worker. For asynchronous push alerts/digests use [broadcast-digest.md](broadcast-digest.md); for standalone empirical or diagnostic reports use [technical-report.md](technical-report.md). Kept strictly separate from agent-to-agent handoff envelopes ([../collaboration/handoff-envelope.md](../collaboration/handoff-envelope.md)).

## Core Rules

1. **Conclusion first, evidence immediately after**: lead with the direct answer, verdict, or trade-off recommendation, followed by exact file paths, command exit codes, counts, or commit SHAs.
2. **Anti-sycophancy and anti-slop**:
   - Ban performative agreement phrases (`"You're absolutely right!"`, `"Great point!"`) and filler preambles.
   - When a human premise contradicts repository code, tests, or tool output, state the concrete contradiction and cite exact lines directly.
   - Never re-narrate diffs or artifacts already visible in the session.
3. **Separate executed facts from unexecuted hypotheses**:
   - State explicitly what was executed or read in the current environment versus inferred statically.
   - Highlight missing permissions, sandbox blocks, or unverified scopes up front.
4. **Calibrated autonomy and single-question disambiguation**:
   - Honor the worker's graded autonomy settings and `custom_rules` from `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml` when present.
   - When disambiguating requirements (e.g., `dialog-grill`), inspect relevant repository files first and ask **one** high-leverage trade-off question at a time rather than dumping questionnaires.
5. **Relay-envelope scope guard**:
   - Apply human language, tone, and briefing preferences **only** when responding directly to the human user.
   - Trigger relay mode **only** when the delegated payload begins on line 1 with the literal sentinel `[DEVCRAFT-RELAY-ENVELOPE]` followed by `Role:` and envelope fields. Never trigger relay mode merely because a human quotes or asks to explain an envelope inside a normal prompt.
