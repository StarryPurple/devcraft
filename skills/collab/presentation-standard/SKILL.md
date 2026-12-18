---
name: presentation-standard
description: "Write, structure, or review external analysis reports, stakeholder narratives, and presentation decks/slides by projecting internal work onto the target audience's cognitive base while matching visual weight to the rendered medium. Decoupled from repository file-architecture contracts; use for external reports, executive/partner briefs, narrative documents, or slide decks (not internal operator briefings, push digests, or diagnostic reports—invoke manual dialog-brief for those)."
---

# Audience-Adapted Reports & Slides (`presentation-standard`)

Shape content for **human comprehension, narrative clarity, and medium-native visual hierarchy**—strictly decoupled from repository file-architecture contracts (`.config/devcraft.toml [docs]`, `docs/AGENTS.md`, `gates/check-docs.sh`). Shared first-principles invariants live in `$DEVCRAFT_HOME/protocols/communication/expression-invariants.md`. Read [references/calibration.md](references/calibration.md) for EN/ZH before/after calibration pairs.

## Scope & Decoupling Boundary

- Use this skill for **external or stakeholder-facing reports**, **narrative explanations**, and **slide decks** (Markdown, HTML, Lark Docs/Slides, Marp, Reveal.js, PowerPoint outlines).
- For **repository retrieval documentation** (READMEs, architecture specs, Agent Notes, code comments), use `prose-standard` instead.
- Never leak repository storage plumbing (internal folder layouts, gate error codes, ignore rules, tier IDs, raw commit SHAs, or script flags) into audience-facing prose unless repository governance itself is the subject.

## Core Expression Rules (All Presentation Media)

1. **Audience-prior projection with real conceptual depth**:
   - Identify the target audience's reference frame before drafting (external non-developer, research advisor, engineering peer, executive sponsor).
   - Hide unanchored internal metrics and implementation trivia behind optional drill-down, while **keeping concrete named concepts and mechanisms** that embody the system's genuine design value (explain each concept in one plain operational clause).
2. **Positive definition first, bounded cleanly**:
   - Anchor unfamiliar subjects with a positive classification or the intersection of two familiar concepts so structural invariants transfer immediately.
   - Add only targeted boundary exclusions for properties that do not transfer; avoid open-ended negative lists.
3. **Net uncertainty reduction**:
   - State positive claims directly; retain `not A, but B` (`不是 A，而是 B`) only when `A` is already active in prior context (explicit overwrite) or referenced downstream.
   - Omit ungrounded superlatives (`most`, `best`, `always`, `最`, `绝对`) unless stating a logical or measured maximum over an explicit bounded set.
   - Omit zero-gain verbal signposts (`Conclusion:`, `Summary:`, `一句话总结`) when headings or line-start position already establish emphasis.
   - Expand into adjacent domains or add examples only when the expansion yields actionable value that outweighs the added scope entropy.

4. **Fact vs. narrative visuals (all presentation media)**:
   - Generate factual diagrams (architecture, dataflow, state machines, quantitative charts, or mixed diagrams embedding real topology) from structured editable source paired with a concise text equivalent of key relationships (preventing spatial proximity from implying false causality and preserving degraded-medium accessibility).
   - Narrative visuals (covers, conceptual metaphors) never carry sole factual claims; optional visual critique is bounded to a single-round cold heterogeneous VLM pass subject to privacy/trust-boundary clearance (never sending unredacted internal secrets to untrusted external APIs). Keep repository token budgets on the file-architecture axis and retain `< 5`-second scan discipline on slides.

## Medium-Specific Rendering Split

Choose the track matching the final rendered medium; never blend slide layout rules with long-form Markdown report rules.

### Track A — External Analysis & Narrative Reports (Markdown / Doc)

- **Use native visual hierarchy for trees and parallel items**: employ headings, nested lists, and selective **bold** anchors to visually reinforce parallel enumerations and hierarchical decompositions.
- **Preserve perceptual unity within an item**: when multiple dimensions describe cohesive facets of one unified object, coordinate them inline (e.g., Chinese `、` or compact parallel phrases) rather than shattering one idea into heavy bullet blocks.
- **Opening position carries the thesis**: open the document and each major section directly with its core claim, followed by structured evidence, mechanisms, and explicit operating boundaries.

### Track B — Slides & Presentation Decks

- **Strict channel isolation (zero serialization scaffolding)**: keep Markdown list prefixes (`- `, `1. `), colon-label splits (`Impact: ...`), and raw markup tags out of visible slide titles, subtitles, and captions. Serialization structure belongs to the layout engine, never to audience-visible text.
- **Assertion-Evidence slide titles**: state one verifiable takeaway per slide title rather than generic topic labels (`Architecture Overview`).
- **One core claim per slide**: match visual weight to conceptual independence; split distinct arguments across slides rather than compressing dense tables or multi-paragraph prose onto one frame.
- **Separate visual layer from speaker notes**: keep on-slide text scannable in `< 5` seconds (visuals, diagrams, short anchor phrases) and place transitions, caveats, and spoken narration strictly in speaker notes.

**Cross-Track Degraded Plain-Text / Weak-IM Overlay** *(rendering adapter, not a separate writing track)*: when projecting Track A or Track B content onto channels that strip or break Markdown rendering, project from the same semantic source without renderer-dependent Markdown syntax, using blank-line grouping, indentation, and explicit labeled lines; attach a side-channel handle only when a downstream consumer exists.

## Workflow

1. Confirm **audience cognitive base**, **purpose/decision**, and **target medium** (Track A Report vs. Track B Slides).
2. Extract verified facts, concrete mechanisms, and genuine boundaries from authoritative sources (separate live-verified facts from inferences).
3. Draft using the matching track rules, then run a single-pass self-audit:
   - Strip leaked repo/pipeline plumbing and composition scaffolding.
   - Replace ungrounded superlatives and standalone `not A, but B` contrasts with direct positive claims.
   - Verify visual weight matches conceptual topology (hierarchy trees/parallel items use list+bold in Track A; cohesive facets stay inline; slide slots stay clean in Track B).
