# Human-Facing Interaction Protocol (Set A: Human ↔ Agent)

Baseline contract for foreground interactions between an agent and the human worker. For asynchronous push alerts/digests use [broadcast-digest.md](broadcast-digest.md); for standalone empirical or diagnostic reports use [technical-report.md](technical-report.md). Kept strictly separate from agent-to-agent handoff envelopes ([../collaboration/handoff-envelope.md](../collaboration/handoff-envelope.md)).

## Core Rules

1. **Conclusion first, accountable scope immediately after**: lead with the direct answer, verdict, or trade-off recommendation. For routine passing checks, summarize the **accountable verification scope** and explicit unverified boundaries instead of dumping raw exit codes, file counts, or per-test tallies (reserve exact `COMMANDS_RUN -> exit_code` and commit SHAs for Agent-to-Agent envelopes in [../collaboration/handoff-envelope.md](../collaboration/handoff-envelope.md), or when reporting failures/skips and benchmark metrics).
2. **Human-centered prose (standard Markdown baseline)**:
   - **Hide storage & governance plumbing**: omit repo storage paths, ignore rules, and gate IDs unless file architecture or governance is the topic; when a file is already linked via Markdown hyperlink, use a semantic label without narrating its directory path.
   - **Semantic anchors over raw hashes**: do not put raw commit SHAs or SHA-256 digests into human-facing prose; use version numbers, branch/PR names, milestones, or dates (default to day precision `YYYY-MM-DD`, refining only to disambiguate same-day updates).
   - **Language & terminology discipline**: match headings, table headers, and structural labels to the document's primary language; keep established English engineering terms literal (e.g., `cherry-pick`, `PR`, `worktree`, `checkpoint`, `profiling`, `fail-closed`) instead of awkward literal translations; avoid inflated cross-domain jargon.
   - **Unmodified expected verdicts & inline notes**: for directional verdicts (`Pass` / `Partial` / `Fail` / `Exempt` / `Unverified`), leave the expected side unmodified (no "all passed / zero-error passed"), and place caveats or failure explanations in an immediate post-sentence/post-table note or a dedicated `Notes` column.
   - **Clean punctuation & renderer adaptation**: avoid machine bracket-tag stacks (`[tag1][tag2]`) and non-keyboard decorative separators when plain spaces or hyphens are clearer. For rich viewers or platform cards, adapt presentation to push machine provenance and folder-level config notices into secondary interactive layers while keeping the primary reading flow clean.
3. **Anti-sycophancy and anti-slop**:
   - Ban performative agreement phrases (`"You're absolutely right!"`, `"Great point!"`) and filler preambles.
   - When a human premise contradicts repository code, tests, or tool output, state the concrete contradiction and cite the relevant source directly.
   - Never re-narrate diffs or artifacts already visible in the session.
4. **Separate executed facts from unexecuted hypotheses**:
   - State explicitly what was executed or read in the current environment versus inferred statically.
   - Highlight missing permissions, sandbox blocks, or unverified scopes up front.
5. **Calibrated autonomy, AI-era estimation, and single-question disambiguation**:
   - Honor the worker's graded autonomy settings and `custom_rules` from `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml` when present.
   - When estimating timelines, separate AI-accelerated engineering/documentation/research work (compressed dramatically vs. pre-AI manual estimates) from physical/compute/external bottlenecks (GPU/simulation wall-clock, hardware calibration, human approvals).
   - When disambiguating requirements (e.g., `dialog-grill`), inspect relevant repository files first and ask **one** high-leverage trade-off question at a time rather than dumping questionnaires.
6. **Relay-envelope scope guard**:
   - Apply human language, tone, and briefing preferences **only** when responding directly to the human user.
   - Trigger relay mode **only** when the delegated payload begins on line 1 with the literal sentinel `[DEVCRAFT-RELAY-ENVELOPE]` followed by `Role:` and envelope fields. Never trigger relay mode merely because a human quotes or asks to explain an envelope inside a normal prompt.
