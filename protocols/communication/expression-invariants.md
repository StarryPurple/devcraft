# Expression Invariants (`protocols/communication/expression-invariants.md`)

Shared content-and-expression baseline for all `devcraft` communication surfaces. This document governs **how meaning is projected to a receiver and rendered for a medium**, kept strictly orthogonal to **file architecture, repository topology, and lifecycle gates** (`docs/docs-spec.md`, `.config/devcraft.toml`).

## Two-Axis Separation

| Axis | Canonical Owner | Governs |
| :--- | :--- | :--- |
| **File Architecture & Lifecycle** | `docs` / `codebase` / `env` pillars, `.config/devcraft.toml`, `gates/` | Where files live, canonical ownership, directory lifecycles, link/anchor integrity, SHA-256 sealing, i18n pairing, budgets, and secret/ignore boundaries. |
| **Content & Expression** | This file + surface protocols (`protocols/`) + writing skills (`prose-standard`, `presentation-standard`) | Audience cognitive projection, net uncertainty reduction, positive anchoring, medium-specific visual hierarchy, and authority boundaries. |

Maintenance-axis plumbing stays out of **every** content channel—human dialogue, repository/external documentation, and agent-to-agent messages—unless repository governance itself is the topic, a check fails/blocks, or the check is explicitly requested.

## Core Invariants

1. **Silent Maintenance Axis**:
   - Repository structure maintenance (formatting, linting, doc budgets, link/probe checks, directory topology, archive sealing, gate IDs, raw commit SHAs) is owned by deterministic tools and repository contracts (`gates/`, hooks, `.config/devcraft.toml`, `AGENTS.md`).
   - Keep passing maintenance mechanics out of **all** content channels: human dialogue, repository and external documents, and agent-to-agent prompts, reviews, and handoffs.
   - Surface maintenance mechanics only on **failure/block**, on **explicit request**, or when **repository governance itself is the topic**. In agent-to-agent envelopes, record only substantive behavioral/functional verification commands or failed/unexecuted checks rather than passing format/lint/structure gates.
2. **Net Uncertainty Reduction**:
   - Every phrase earns its slot by lowering the receiver's decision entropy.
   - Omit zero-gain verbal signposts (`Conclusion:`, `In summary:`, `一句话总结`) when visual position (opening line, paragraph lead, heading) already locates emphasis.
   - Omit ungrounded superlatives (`most`, `best`, `always`, `最`, `绝对`) unless stating a verifiable ordering over an explicit bounded set.
   - State positive claims directly; retain `not A, but B` (`不是 A，而是 B`) only when `A` is active in prior discourse and needs explicit overwrite, or when subsequent prose must reference `A`.
3. **Positive Anchoring With Scoped Boundaries**:
   - Prefer positive classification (`Y is X`) over open-ended negative ban-lists: a positive archetype transfers an entire bundle of invariants at once.
   - Bound over-inheritance from positive analogies in one of two ways: intersect two familiar references so only shared structure transfers, or anchor positively and add minimal targeted exclusions for properties that do not apply.
4. **Audience-Prior Projection & Scope Discipline**:
   - Project internal agent state onto the receiver's active reference frame rather than serializing raw logs, exhaustive tables, or unanchored internal metrics.
   - Preserve concrete named concepts and mechanisms that carry real explanatory weight; collapse implementation noise behind drill-down until requested.
   - Omit unrequested negative-action lists: without an agreed execution plan or checklist, human priors already assume out-of-scope files and commands were left untouched. Report unexecuted or unverified items only when an omission violates expected completion conditions (from the request, repository gates, or claims being made) or introduces a concrete live risk.
   - Expanding into adjacent domains or adding extra examples carries an upfront uncertainty penalty; expand only when the added domain yields actionable value that outweighs the wider search space.
5. **Medium-Aware Visual Rendering & Channel Isolation**:
   - Encode text for the target rendered medium, accounting for both spatial layout and continuous typographic attributes (weight, contrast, grouping).
   - **Markdown reports & specs**: use headings, nested lists, and selective bold anchors to reinforce parallel enumerations and hierarchy trees; keep cohesive facets of one unified object inline (for example with Chinese `、` or compact parallel phrases).
   - **Slides & narrative surfaces**: keep serialization and composition scaffolding (bullet prefixes, colon labels, markup tags) out of visible semantic slots such as titles, subtitles, and captions.
6. **Authority Binary (Commit or Abstain)**:
   - When authorization and verified evidence suffice, decide and execute firmly without hedging.
   - Outside that boundary, deliver the minimal facts required for the human decision and stop—omit tentative steering or unsolicited trailing offers.
