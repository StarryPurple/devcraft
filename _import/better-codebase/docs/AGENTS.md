# AGENTS.md — Documentation Standard

This file defines document tiers, language rules, and maintenance contracts for `better-codebase`. Use `prose-standard` for writing/trimming, `doc-garden` for periodic maintenance, and `doc-verify` for fresh-context fact-checking.

## Verification authority

- **Deliverable authority**: `skills/*/SKILL.md`, `skills/*/references/*.md`, `reference/bash/check-bash.sh`, and `reference/bash/test-check-bash.sh` (executed commands and conformance assertions).
- **Non-code authorities**: upstream ecosystem documentation for tools listed in `skills/codebase-init/references/ecosystem-lookup.md`, verified against live tool versions when instantiated into target repositories.

## Tier taxonomy: one home per fact

| Tier | Job | Does NOT belong there |
| :--- | :--- | :--- |
| Root `AGENTS.md` | Always-loaded standing orders, layout, and commands (1–3 lines per rule, linking owners) | Worked examples, situational procedures, restated reference docs |
| `docs/AGENTS.md` | Tier boundaries, fact-to-home map, language mode, and maintenance rules | Quality-model internals (→ `docs/quality-model.md`), skill workflows (→ `skills/`) |
| `README.md` | Entry point: what the kit ships, install, quick start, layout, verification, uninstall | Exhaustive skill runbooks (→ `skills/`), decision history (→ `.agents/notes/`) |
| `docs/quality-model.md` | Canonical 4-layer quality model, 6 cross-cutting restrictions, and ecosystem-native placement contract | Per-skill step-by-step procedures (→ `skills/`), Bash script implementation details (→ `reference/bash/`) |
| `skills/<name>/` | Portable, reusable workflows (`SKILL.md`) and decision references (`references/`) | Repo-specific paths, project history, hardcoded mandatory language packs |
| `reference/bash/` | Dogfooded Bash reference baseline and conformance tests | Non-Bash language packs |
| `ROADMAP.md` | Agreed near-term tasks and `@owner` assignment; human-editable, agent-authorized; prune completed rows once shipped | Unagreed proposals (→ `.agents/notes/proposed/`), architectural rationale (→ `.agents/notes/implemented/`) |
| `.agents/notes/` | Durable decision records (`proposed/`, `implemented/`, `rejected/`, `archived/`) | Ephemeral review dumps (→ `.agents/scratch/`), current reference specs (→ `docs/`) |
| `.agents/scratch/` *(gitignored)* | Ephemeral session scratch and review dumps | Anything committed to git (`BD001` fails on tracked files) |

## Language and i18n

- Mode: `single-en` (primary: `en`).

## Writing rules

- State current truth at `HEAD`; never copy AI-slop prose or narrate past revisions on current-state pages.
- Retrieval surface first: answer first, inventory then expand, path before concept, load-bearing facts on scan anchors.
- Preserve complete propositions (actor, timing, modality, negative guarantees, failure modes) when condensing.
- UTF-8, LF endings, no trailing whitespace, single trailing newline.

## Wordcount budgets

`docs-check.conf` pins wordcount ceilings for `AGENTS.md`, `docs/AGENTS.md`, `README.md`, and `ROADMAP.md`. When `./scripts/check-docs.sh` fails on `BD010`:

1. **Relocate** content owned by a narrower tier and leave a one-line link.
2. **Condense** prose while preserving every factual proposition.
3. **Raise** the ceiling in `docs-check.conf` only when required facts genuinely need the space, and justify the diff in the commit/PR.
