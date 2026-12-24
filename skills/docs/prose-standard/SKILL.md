---
name: prose-standard
description: "Write, audit, restore, or trim technical documentation, Agent Notes, code comments, and bilingual (EN/ZH) prose using retrieval-surface structure, complete-proposition preservation, and Chain-of-Thought leakage removal. Use whenever drafting, editing, or reviewing docs, READMEs, notes, comments, or bilingual surfaces."
---

# Prose Standard and Anti-Slop Discipline (`prose-standard`)

Write enough to preserve the exact contract, then remove reasoning transcripts, repetition, hype, and defensive filler. Shared first-principles expression rules live in `$DEVCRAFT_HOME/protocols/communication/expression-invariants.md`; read [references/recall-batteries.md](references/recall-batteries.md) for advisory EN/ZH probe patterns and [references/examples.md](references/examples.md) for before/after calibration.

## Scope and exclusions

- **Content vs. file-architecture boundary (Silent Maintenance Axis)**: this skill governs **expression quality on repository retrieval surfaces** (READMEs, technical docs, Agent Notes, code comments). File topology, directory lifecycles, formatting, linting, budgets, links, and seals are enforced silently by `.config/devcraft.toml [docs]` and deterministic gates—never narrate passing format, lint, budget, probe, or archive-maintenance compliance inside documentation prose unless repository governance itself is the documented subject. External stakeholder reports and slide decks belong to `presentation-standard`.
- Require an explicit target scope (files or directories); do not silently audit the whole repository unless requested.
- Never edit or audit `vendor/`, `node_modules/`, `.agents/notes/archived/`, concluded `.agents/records/<study-id>/`, or `submodule_shared=` / `submodule_external=` paths.
- Audit tasks report findings without editing; write/fix tasks apply clear changes.

## Structural & expression rules (retrieval surface first)

1. **Retrieval surface at line-start**: open every section directly with the answer, command, or inventory; omit redundant signposts (`Conclusion:`, `Summary:`, `一句话总结`) and place context after.
2. **One job per slot**: one fact per sentence; list intros only announce the list; one lookup target per section.
3. **Inventory, then expand**: list every item in one line first, then expand each in its own unit below.
4. **Place first, meaning second**: name files, paths, flags, and commands before glossing their concept.
5. **One canonical home per fact**: state each fact in its owning tier (`docs/AGENTS.md`) and link everywhere else.
6. **Match visual weight to conceptual topology**: use headings, code fences, tables, nested lists, and selective `**Term**: fact` bold anchors for independent lookup items and hierarchy trees; keep cohesive facets of one unified object inline (e.g., Chinese `、` or compact parallel phrases).
7. **Positive anchoring & bounded claims**: prefer positive definitions (with targeted exclusions where needed) over sprawling negative lists; omit redundant negative-complement disclaimers (`"cannot be called X"`, `"does not constitute Y"`, `"不能称..."`) that merely restate the logical complement of an already-stated positive scope unless explicitly requested or disclosing an unmet requirement/gate (preserve independently informative `never` guarantees and exceptions under Complete-proposition preservation); retain `not A, but B` (`不是 A，而是 B`) only when overwriting an active prior claim or anchoring a downstream reference; omit ungrounded superlatives (`most`, `best`, `最`, `绝对`) unless ordered over an explicit bounded set.

## Complete-proposition preservation

Trimming is never word-count golf. Before deleting or shortening any passage, list its factual propositions and preserve every relevant:

- actor and concrete action;
- condition, timing, and ordering;
- modality (`must`, `may`, `never`);
- negative guarantee and exception;
- ownership, side effect, failure mode, and consequence.

Delete adjectives, wind-up, and narration only when every load-bearing clause survives.

## The One Test for Chain-of-Thought leakage

Ask of every passage: **could a reader at `HEAD`, with no access to any chat transcript, PR thread, or uncommitted draft, resolve every reference and verify every claim?**

If no, restate the surviving facts from the repository's vantage at `HEAD` and delete the transcript around it.

### Eight leakage classes (EN + ZH)

1. **Dead session/draft citations**: `(decision 7)`, `(audit C2)`, `design §4.7`, phase labels (`T4`, `P-I`), `设计稿 §3`. Cite a committed owner by path, or delete the citation and keep the standalone fact.
2. **PR/branch vantage**: `"this PR adds"`, `"in a later PR"`, `"previous commit"`, `"本 PR"`, `"上一次提交"`. State the current mechanism; deferrals go to `TODO` or an issue reference.
3. **Change narration on current-state surfaces**: `"used to"`, `"no longer"`, `"previously"`, `"the old X"`, `"以前"`, `"不再"`, `"旧版"`, `"本版"`. State present behavior; express regression pins as present-tense counterfactuals (`"without X, Y happens"`).
4. **Review choreography**: `"rejected in review"`, `"Codex suggested"`, `"round 2"`, `"评审通过"`, `"上一轮评审"`. Keep only the surviving decision or caveat as plain fact.
5. **Defensive reviewer justification**: `"this cast is safe because it simply..."`, `"需要注意的是..."`, `"值得一提的是..."`. State the concrete invariant, or delete if code shows it.
6. **Derivation and control-flow narration**: `"first we X, then we Y"`, test walkthroughs, proofs of obvious branches. Keep only non-obvious invariants, contracts, or load-bearing mathematical proofs/derivations.
7. **Hedges and hype/comfort adjectives**: `"probably fine"`, `"should suffice"`, `"easy"`, `"simple"`, `"just"`, `"powerful"`, `"seamless"`, `"robust"`, `"简单来说"`, `"非常强大"`, `"总而言之"`. Replace with observable behavior, concrete limits, or a `TODO`.
8. **Unintended mixed-language residue**: untranslated authoring fragments leaking into a single-language surface (e.g., stray Chinese notes in an English doc, or vice versa), except explicit code identifiers and declared bilingual glosses.

### What is NOT leakage (do not over-delete)

- Committed issue/PR citations inside `.agents/notes/` or postmortems.
- Linter/checker suppression reasons (`eslint-disable ... -- reason`, empty-catch reasons).
- Present-tense counterfactual regression pins (`"without lock X, concurrent writers corrupt Y"`).
- Measured bounds and provenance (`"(measured: 512 nests ≈ 0.15s)"`, commit SHAs, run IDs).
- Runtime old/new state transitions (`"the old connection drains before the new one accepts"`).
- External standard citations (`RFC 9110 §10.1.5`).
- Instrumental `"used to"` (`"the key used to sign tokens"`).
- Load-bearing mathematical proofs and formal derivations (e.g., in `docs/theory.md` or formal specs).
- Agreed future-tense task checkboxes in root `ROADMAP.md` and explicit working hypotheses in `docs/theory.md` (governed by their tier rows in `docs/AGENTS.md`).

## Language-mode rules

- `single-en`: direct, active technical English; no binary contrasts (`"not X, it's Y"`), no summary endings.
- `single-zh`: direct, active technical Chinese; keep exact English code symbols, CLI flags, and file paths verbatim; ban ChatGPT-style Chinese padding (`"需要注意的是"`, `"值得一提的是"`, `"不仅如此"`, `"总而言之"`, `"本质上来说"`).
- `split-by-surface`: honor `[docs].surface_rules` in `.config/devcraft.toml` (first match wins, fallback to `language_primary`); do not duplicate canonical facts across languages—link the owning surface.
- `i18n-en-zh`: keep both `.md` and `.zh.md` natural and idiomatic in their respective languages; update `.i18n.yaml` `source_sha256` only when semantic content is genuinely synchronized. Root `ROADMAP.md` is exempt from `BD060`; follow the repo's `docs/AGENTS.md` roadmap format rule.

## Workflow

1. Read `AGENTS.md`, `docs/AGENTS.md`, and `.config/devcraft.toml` to confirm language mode and excluded paths.
2. Run advisory recall probes (the repo's configured check-gate command with `--probes`, or [references/recall-batteries.md](references/recall-batteries.md)), then inspect the densest prose without a pattern in hand.
3. Judge each hit semantically: classify as `keep`, `trim`, `restate`, `add`, or `relocate`.
4. Edit owner files before derivative files; run the repo's check gate afterward.
