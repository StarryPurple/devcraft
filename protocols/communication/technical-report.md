# Standalone Technical & Empirical Report Protocol (`protocols/communication/technical-report.md`)

Formatting and evidence contract for **standalone analytical, diagnostic, or research reports** (experiment ablations, evaluation comparisons, root-cause investigations, advisor milestone reports) that exceed a 400-word push card ([broadcast-digest.md](broadcast-digest.md)) and need fuller provenance than a terse session sign-off ([human-reporting.md](human-reporting.md)).

Do not force an artificial short word cap onto empirical reports; instead enforce **retrieval-surface structure**, **visual clarity where charts/diagrams outperform prose**, **traceability without raw-hash noise**, and **zero CoT leakage**.

## Required Sections

1. **Header & Scope**:
   - **Audience**: who makes a decision from this report (advisor, teammate, maintainer).
   - **Question / Hypothesis**: exact engineering or research question being evaluated.
   - **Baseline & Window**: human-readable version, branch/PR, dataset/checkpoint name, and date window (default to day precision `YYYY-MM-DD`; for current-state literature or external-practice syntheses, anchor to the system current date and state **retrieval date**, **target window**, and **observed coverage / sampling boundary** separately, while keeping fixed historical study windows intact; keep raw commit SHAs and SHA-256 digests in machine metadata or Agent-to-Agent envelopes rather than human prose).
2. **Executive Verdict** *(top of document, `<= 3` bullets)*:
   - Bottom-line finding, pass/fail status (unmodified on the expected side), or decision recommendation before any methodology narrative.
3. **Method & Evaluation Contract**:
   - Baselines, fixed denominator/splits, accountable verification scope, and explicit separation of **executed** measurements versus **statically inferred** claims.
   - Keep engineering/environment errors and invalid initial states segregated from model/policy metrics; never shrink denominators silently.
4. **Evidence & Quantitative Breakdown**:
   - Structured tables (using unmodified verdict cells + a dedicated `Notes` column or immediate post-table notes for caveats), diagrams/charts when they convey trends or mechanisms faster than text, and clickable source links.
   - Surface worst-case slices and failure taxonomies alongside headline averages.
5. **Limitations & Unverified Scope**:
   - Missing hardware/cluster checks, confounders, small sample sizes, or sandbox/permission exclusions.
6. **Decisions, Trade-Offs & Next Actions**:
   - Rejected alternatives with concrete failure modes, plus `@owner`-bound next actions with three-track AI-era timing where relevant (separating AI-accelerated generation/drafting/local tests, human review/integration/contract alignment overhead, and physical/compute/external wall-clock bottlenecks).

## Anti-Slop & Channel-Decoupling Invariants

- Apply [expression-invariants.md](expression-invariants.md) and [human-reporting.md](human-reporting.md) rigor (Silent Execution & Maintenance Plumbing—omit passing format, lint, doc-budget, link/probe, execution play-by-play, and repository storage plumbing unless governance/execution itself is under study or a check fails; in exploratory RFCs/research analyses include high-signal cross-domain alternatives and second-order failure modes while compressing exploratory narration in final sign-offs; localized headings matching body language, positive anchoring, bounded comparisons without ungrounded superlatives, no sycophancy, no raw commit SHA clutter, explicit executed vs. inferred boundaries).
- Keep standard Markdown as the canonical semantic source; when targeting presentation channels (HTML slides/reports, Lark Docs/Cards, WeChat image cards), render a channel-specific presentation layer via `presentation-standard` without polluting the canonical Markdown contract or leaking repository file-architecture plumbing into audience prose.
- Keep committed repository copies subject to the target repo's `docs/AGENTS.md` tier rules (e.g., `.agents/records/<study-id>/` + `.agents/notes/concluded/`).
