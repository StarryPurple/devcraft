# Broadcast & Digest Protocol (`protocols/communication/broadcast-digest.md`)

Formatting and anti-noise rules for **push-based** asynchronous messages (scheduled digests, group broadcasts, monitoring alerts, and literature radars) sent to chat channels, email, or dashboards.

Unlike interactive 1-on-1 replies ([human-reporting.md](human-reporting.md), where the reader just asked a question), push broadcasts hit cold-reading audiences on mobile/IM within a **5–30 second** scan window.

## Global Anti-Noise Invariants

1. **Delta-Only (Never Re-Dump Static State)**: Report only **state transitions** since the previous window (new P0/P1 findings, crossed training milestones, newly closed items, health flips `Green -> Red`). Never re-list unchanged active tasks or yesterday's steady state.
2. **Quiet-Day Suppression**: When zero anomalies and zero state transitions occurred, collapse all healthy targets into **one single heartbeat line** (e.g., `🟢 3 monitored projects healthy; zero new blockers in the last 24h`), or skip pushing entirely when `quiet_on_idle` is enabled. Never pad idle days with filler prose.
3. **Link, Don't List (Progressive Disclosure)**: Never paste `> 5` lines of raw logs, stack traces, or full task tables into chat streams. Keep the primary card scannable and push granular evidence to a single deep link (Docx, dashboard, commit, or issue).
4. **Explicit Owner Binding (Anti-Bystander Rule)**: Every actionable anomaly or pending verification item must name a concrete `project_id` / `@owner` and one next action so group alerts do not diffuse responsibility.
5. **Actionable Interrupts Only**: Real-time push notifications (`Archetype A`) are reserved strictly for *urgent + actionable* events (wasted compute, crashed runs, broken auth, P0 regressions). Defer P1/P2 items and routine progress to predictable scheduled batches (`Archetype B` / `C`).

---

## Four Standard Broadcast Archetypes

Select the archetype matching the trigger and audience; never use one generic template across real-time alerts, daily ops, and weekly reviews.

### Archetype A — `Interrupt Alert` (Real-Time Fault / P0, `<= 80` words, `< 5s` scan)

Use for crashed jobs, NaN divergence, expired daemon credentials, or verified P0 defects.

```markdown
🔴 **[<project_id>] <Fault Summary in <= 8 words>**
- **Impact**: <affected run / branch / wasted GPU count>
- **Evidence**: `<file:line or metric=value>` (<1-line cause>)
- **Owner & Action**: <@owner or role> — <immediate remediation command or decision>
- **Inspect**: [<label>](<deep-link>)
```

### Archetype B — `Daily Delta Pulse` (Operational Morning Digest, `<= 220` words, `< 30s` scan)

Smart Brevity layout for contributors checking daily execution status:

```markdown
🟡 **Daily Pulse · <Scope/Date>** — <1-line status tally: e.g., 2 runs steady | 1 new P1>

- **One Big Thing**: <single most important milestone, regression, or blocker in the last 24h>.
- **Why It Matters**: <concrete impact on the active milestone, evaluation, or release window>.

**24h Deltas**
- 🔴 **Attention**: `<project_id>` · <new blocker/anomaly> — Owner: <owner> ([details](<link>))
- 🟢 **Shipped / Crossed**: `<project_id>` · <closed item or step milestone> ([diff/run](<link>))
- ⚪ **Steady**: <N other projects/runs healthy with zero new blockers>

👉 **Cockpit**: [<Dashboard / Full Log>](<deep-link>)
```

### Archetype C — `Weekly Narrative Synthesis` (Advisor / Group Review, `<= 400` words)

Synthesize research and engineering trajectory by **hypotheses and decisions**, never as a 7-day commit concatenation:

1. **Headline Verdict**: 1–2 sentences on overall cycle health and primary milestone movement.
2. **Hypotheses & Experiments**: what was tested, key metric shifts (`baseline -> current`), and whether the hypothesis held or was falsified.
3. **Key Pitfalls & Root Causes**: non-trivial bugs resolved or architectural invariants tightened (with durable doc/commit links).
4. **Next Cycle Decisions**: 1–3 concrete priorities or trade-offs requiring alignment next week.

### Archetype D — `Literature / Code Radar` (External Scout Digest, `<= 3` lines per item)

Cap each digest at **3–5 high-signal items**. Drop any paper/repo that lacks a concrete connection to active work:

```markdown
- **[<Paper or Repo Title>](<url>)** (`<arXiv:ID or venue year>`) · `[Code: <stars/status>]` `[Weights]` `[Abstract-Only | Verified]`
  - **What's New**: <1 sentence on core mechanism or empirical delta over prior baseline>.
  - **Why It Matters to `<project_id>`**: <1 sentence linking directly to an active bottleneck, baseline, or design choice>.
```
