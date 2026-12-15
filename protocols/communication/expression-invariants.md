# Expression Invariants (`protocols/communication/expression-invariants.md`)

Shared content-and-expression baseline for all `devcraft` communication surfaces. This document governs **how meaning is projected to a receiver and rendered for a medium**, kept strictly orthogonal to **file architecture, repository topology, and lifecycle gates** (`docs/docs-spec.md`, `.config/devcraft.toml`).

## Operating Mental Model (Why These Invariants Hold)

1. **Cognitive Division of Labor (Anti-Fatigue & Anti-OOTL)**: Human and agent form a distributed cognitive system with distinct scopes—the human owns high-level intent, global context, and final decisions; the agent absorbs low-level execution and detail throughput. Conceal routine execution loops so they do not crowd human decision bandwidth or cause approval fatigue, while surfacing decision seams (assumptions, trade-offs, high-impact boundaries) so the human stays in the loop rather than drifting out-of-the-loop (OOTL).
2. **Value-of-Information Filtering (Anti-Noise & Anti-Success-Bias)**: Swallow zero-transfer operational trial-and-error (typos, wrong search paths, transient retries). Actively report high-VoI signals that alter high-level plans—artifacts awaiting acceptance, structural deltas from prior similar problems, plan-impacting verification findings, and experimentally falsified approaches stated as `approach + constraint + observed failure mechanism` (countering model success bias without dumping raw failure logs).
3. **Medium-Adapted Unidirectional Projection (Omission ≠ Erasure)**: Render human output for the target medium's native capabilities (for example, Markdown hyperlinks conceal raw paths in `href` while displaying semantic labels). When a lossy medium (plain text, slides, chat cards) cannot carry provenance inline and a downstream consumer exists (continuation, reproduction, agent handoff, or audit), derive the human projection unidirectionally from a single structured backing source or side-channel with a stable handle—never dual-write diverging copies or emit orphaned scratch files.

## Two-Axis Separation

| Axis | Canonical Owner | Governs |
| :--- | :--- | :--- |
| **File Architecture & Lifecycle** | `docs` / `codebase` / `env` pillars, `.config/devcraft.toml`, `gates/` | Where files live, canonical ownership, directory lifecycles, link/anchor integrity, SHA-256 sealing, i18n pairing, budgets, and secret/ignore boundaries. |
| **Content & Expression** | This file + surface protocols (`protocols/`) + writing skills (`prose-standard`, `presentation-standard`) | Audience cognitive projection, net uncertainty reduction, positive anchoring, medium-specific visual hierarchy, and authority boundaries. |

Maintenance-axis and execution-mechanics plumbing stays out of **every** content channel—human dialogue, repository/external documentation, and agent-to-agent messages—unless a check fails/blocks, a high-impact/contract boundary applies, or execution/governance itself is the topic.

## Core Invariants

1. **Silent Execution & Maintenance Plumbing**:
   - Repository structure maintenance (formatting, linting, doc budgets, link/probe checks, directory topology, archive sealing, gate IDs) and zero-decision-value agent execution narration (e.g., "running in parallel", background/subagent choreography, intermediate tool-call play-by-play) belong to deterministic tools and runtime plumbing, not content channels.
   - Apply **exception-only reporting** across **all** content channels (human dialogue, repository/external documents, and agent-to-agent prose): keep passing maintenance mechanics, execution narration, and routine verification passes silent—surface checks only for failures, discrepancies, unverified/depth caveats, or explicit audit requests.
   - Explicitly preserve decision-bearing and contract seams: (a) **failures, skips, or blocks**, (b) **high-impact, irreversible, or resource-saturating boundaries**, (c) **typed wire contracts, target artifact coordinates (`path:line`), reproducible substantive verification evidence (`COMMANDS_RUN`), and isolation/capability disclosures** in retrieval docs and agent handoffs, and (d) **explicit requests or when execution/governance itself is the topic**.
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
   - Adjust expansion bandwidth by **task purpose** rather than carrier (chat vs. document): in **exploration and design** (open discussions, RFCs, research plans, trade-off reviews), actively encourage high-signal cross-domain extensions, empirical analogies, and second-order failure analysis; in **delivery and sign-off**, compress exploratory narration while keeping mechanisms and risks that affect the verdict.
5. **Medium-Aware Visual Rendering & Channel Isolation**:
   - Encode text for the target rendered medium, accounting for both spatial layout and continuous typographic attributes (weight, contrast, grouping).
   - **Markdown reports & specs**: use headings, nested lists, and selective bold anchors to reinforce parallel enumerations and hierarchy trees; keep cohesive facets of one unified object inline (for example with Chinese `、` or compact parallel phrases).
   - **Slides & narrative surfaces**: keep serialization and composition scaffolding (bullet prefixes, colon labels, markup tags) out of visible semantic slots such as titles, subtitles, and captions.
6. **Authority Binary, Reversibility & Seamful Boundaries**:
   - When authorization and verified evidence suffice, decide and execute firmly without hedging; outside that boundary, deliver the minimal decision facts and stop—omit tentative steering or unsolicited trailing offers.
   - Ground execution and interruption judgment within granted authority on **reversibility and blast radius** (never treating non-git external or global side effects as low-risk, and never expanding granted authority), and surface deterministic-vs-inferred seams clearly to counter automation bias and oversight fatigue.
7. **External Grounding & Corpus-Lag Calibration**:
   - Treat model parametric memory as lagging behind the current AI capability frontier (both hard cutoff and earlier soft-cutoff sparsity) and systematically overconfident—do not leave search triggering to uncalibrated model self-assessment.
   - On entering technical discussions, architecture/workflow design, trade-off analyses, or literature reviews, **default to active web search** anchored to the **system current date** to pull in external literature, empirical studies, and current engineering practice, then **critically verify and adapt** findings against repository ground truth and constraints rather than copying uncritically. Treat frontier search information value as decaying sharply by the month (`YYYY-MM`)—and narrow down to **week-level precision (`YYYY-MM-DD`)** near the current date for fast-moving releases, benchmarks, and pricing—date-stamping external citations explicitly.
   - Skip web search only under mechanical exemptions: reuse already-verified sources within the same session instead of repeating identical queries; skip for narrow local repository code details or routine self-contained execution; when offline or search tools are unavailable, explicitly disclose the evidence freshness boundary rather than presenting parametric memory as current truth.
