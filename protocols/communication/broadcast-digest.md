# Broadcast & Digest Protocol (`protocols/communication/broadcast-digest.md`)

Formatting and anti-noise rules for **push-based** asynchronous messages (scheduled digests, group broadcasts, monitoring alerts, and literature radars) sent to chat channels, email, or dashboards.

Unlike interactive 1-on-1 replies ([human-reporting.md](human-reporting.md), where the reader just asked a question), push broadcasts hit cold-reading audiences on mobile/IM within a **5–30 second** scan window.

## Global Anti-Noise Invariants

1. **Delta-Only With Human-Readable Cursor**: Report only **state transitions** since the last successfully delivered cursor. Keep exact machine cursors (commit SHAs, run offsets) in bot state, while displaying **human-readable windows** (dates to day precision `YYYY-MM-DD`, version/PR names, or training steps) in the message itself. On first run with no prior cursor, state `Baseline: <window>` explicitly instead of re-dumping static backlog as new deltas.
2. **Quiet-Day Suppression, Coverage Integrity & Visibility Scope**: In multi-principal digests, filter sources and anomalies by recipient visibility **first**, then evaluate coverage, anomalies, and quiet-day suppression strictly on the authorized subset (never leaking private source names and never suppressing authorized public anomalies because a private source failed). Before declaring the visible targets healthy, verify every authorized source was collected: if any failed, timed out, or was unreachable, report `🟡 Coverage degraded: <source> uncollected` instead of emitting a false green heartbeat; if coverage of the visible subset cannot be stated safely without leaking hidden project existence, suppress the healthy heartbeat. Only when all authorized sources succeeded with zero anomalies or transitions, collapse them into **one single heartbeat line** (e.g., `🟢 3 monitored projects healthy; zero new blockers in the last 24h`), or skip pushing when `quiet_on_idle` is enabled.
3. **Link, Don't List (Progressive Disclosure)**: Never paste `> 5` lines of raw logs, stack traces, or full task tables into chat streams. Keep the primary card scannable and push granular evidence to a single deep link (Docx, dashboard, commit, or issue).
4. **Explicit Owner Binding (Anti-Bystander Rule)**: Every actionable anomaly or pending verification item must name a concrete `project_id` / `@owner` and one next action so group alerts do not diffuse responsibility.
5. **Actionable Interrupts Only**: Real-time push notifications (`Archetype A`) are reserved strictly for *urgent + actionable* events (wasted compute, crashed runs, broken auth, P0 regressions). Defer P1/P2 items and routine progress to predictable scheduled batches (`Archetype B` / `C`).

---

## Single Source, Dual Projection (Human Digest vs. Agent State)

Separate **machine state** from **human group messages** without maintaining two independent reporting pipelines or posting two daily reports into the same chat channel (per [expression-invariants.md](expression-invariants.md)):

- **Canonical Machine State Snapshot (Agent-Facing)**: collectors and monitoring bots write one structured snapshot (JSON, YAML, database table, or versioned state artifact) containing lossless pointers: `project_id`, `status` (`healthy` | `degraded` | `blocked` | `done`), `ref_or_sha`, `window`, `coverage`, `metrics`, `blockers`, `owner`, `next_action`, `evidence_path`, and `updated_at`. Downstream agents read this snapshot directly rather than parsing chat prose.
- **Unidirectional Human Projection (Channel-Facing)**: render **one** compact digest into the human work group from the snapshot using the archetypes below. If another bot listens to the group stream to trigger follow-ups, attach a single bottom pointer (deep link or `snapshot_id` in the `Cockpit` line) so the bot fetches the structured snapshot directly.

---

## Four Standard Broadcast Archetypes

Select the archetype matching the trigger and audience; never use one generic template across real-time alerts, daily ops, and weekly reviews.

**Bilingual Length Budget & Presentation Rules (EN / ZH)**: Measure mixed EN/ZH digests with the CJK-aware token unit in [docs-spec.md](../../docs/docs-spec.md#token-counting-unit-featuresbudgets--true) (`1` non-CJK whitespace word = `1` token; `1` CJK Unified Ideograph = `1` token). Localize all headings and card labels to the target language (never leave English labels on Chinese digests), avoid decorative middle dots (`·`) and stacked bracket tags (`[tag1][tag2]`) in human prose, and keep standard Markdown as the semantic baseline while adapting layout for target channels (Lark cards/docs, WeChat image cards, HTML) when requested.

### Archetype A — `Interrupt Alert` (Real-Time Fault / P0, `<= 80` EN words / `<= 140` CJK tokens, `< 5s` scan)

Use for crashed jobs, NaN divergence, expired daemon credentials, or verified P0 defects.

```markdown
🔴 **[<project_id>] <Fault Summary in <= 8 words>**
- **Impact**: <affected run / branch / wasted GPU count>
- **Evidence**: `<file:line or metric=value>` (<1-line cause>)
- **Owner & Action**: <@owner or role> — <immediate remediation command or decision>
- **Inspect**: [<label>](<deep-link>)
```

### Archetype B — `Daily Delta Pulse` (Operational Morning Digest, `<= 220` EN words / `<= 380` CJK tokens, `< 30s` scan)

Smart Brevity layout for contributors checking daily execution status:

```markdown
🟡 **Daily Pulse  <Scope / Date>** — <1-line status tally: e.g., 2 runs steady | 1 new P1>

- **Window**: `<date-or-milestone window>` *(note any uncollected source)*
- **One Big Thing**: <single most important milestone, regression, or blocker in the window>.
- **Why It Matters**: <concrete impact on the active milestone, evaluation, or release window>.

**Window Deltas**
- 🔴 **Attention**: `<project_id>`  <new blocker/anomaly> — Owner: <owner> ([details](<link>))
- 🟢 **Shipped / Crossed**: `<project_id>`  <closed item or step milestone> ([diff/run](<link>))
- ⚪ **Steady**: <N other projects/runs healthy with zero new blockers>

👉 **Cockpit**: [<Dashboard / Full Log>](<deep-link>)
```

### Archetype C — `Weekly Narrative Synthesis` (Advisor / Group Review, `<= 400` EN words / `<= 700` CJK tokens baseline; visual aids encouraged)

Synthesize research and engineering trajectory by **hypotheses and decisions**, never as a 7-day commit concatenation. Unlike real-time alerts or daily pulses, weekly and milestone syntheses may relax strict brevity slightly to include **purposeful visual aids** (charts, diagrams, comparison tables, or channel-adapted HTML/Lark/image layouts) when visuals convey trends faster than prose:

1. **Headline Verdict**: 1–2 sentences on overall cycle health and primary milestone movement.
2. **Hypotheses & Experiments**: what was tested, key metric shifts (`baseline -> current`), and whether the hypothesis held or was falsified.
3. **Key Pitfalls & Root Causes**: non-trivial bugs resolved or architectural invariants tightened (with durable doc/PR links).
4. **Next Cycle Decisions**: 1–3 concrete priorities or trade-offs requiring alignment next week.

### Archetype D — `Literature / Code Radar` (External Scout Digest, `<= 3` lines per item)

Cap each digest at **3–5 high-signal items**. Drop any paper/repo that lacks a concrete connection to active work. Do not repeat retrieval scripts or missing-config boilerplate in every issue body, and express evidence depth (e.g., abstract-only or unverified code) in plain language or a single unified closing note rather than stacked bracket badges:

```markdown
- **[<Paper or Repo Title>](<url>)** (<arXiv:ID or venue year>  <optional plain-language code note>)
  - **What's New**: <1 sentence on core mechanism or empirical delta over prior baseline>.
  - **Why It Matters to `<project_id>`**: <1 sentence linking directly to an active bottleneck, baseline, or design choice>.

Note: <optional—omit when no caveats apply; otherwise 1 unified plain-language line stating shared unverified/depth bounds, e.g., summarized from abstracts; linked repositories not yet audited. Never re-list passing verified items.>
```
