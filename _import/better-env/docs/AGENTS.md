# AGENTS.md — Documentation Standard

This file defines document tiers, language rules, and maintenance contracts for `better-env`. Use `prose-standard` for writing and trimming, `doc-garden` for periodic maintenance, and `doc-verify` for fresh-context fact-checking.

## Verification authority

- **Deliverable authority**: `skills/*/SKILL.md`, `skills/*/references/*.md`, `reference/python/better_env.py`, `reference/python/test_better_env.py`, and `scripts/check-repo.sh`.
- **Sibling coexistence authority**: live contracts in `better-docs` (`docs/check-spec.md`) and `better-codebase` (`docs/quality-model.md`), verified through the install-order fixtures in `reference/python/test_better_env.py`.

## Tier taxonomy: one home per fact

| Tier | Job | Does NOT belong there |
| :--- | :--- | :--- |
| Root `AGENTS.md` | Always-loaded standing orders, layout, and commands (1–3 lines per rule, linking owners) | Worked examples, situational procedures, restated reference specs |
| `docs/AGENTS.md` | Tier boundaries, fact-to-home map, language mode, and maintenance rules | Schema grammar (→ `docs/contract-spec.md`), skill workflows (→ `skills/`) |
| `README.md` | Entry point: what the kit ships, install, quick start, layout, verification, uninstall | Exhaustive contract rules (→ `docs/contract-spec.md`), decision history (→ `.agents/notes/`) |
| `docs/contract-spec.md` | Authoritative schema for `env-contract.toml`, local profiles, dotenv data semantics, status codes, and two-phase resolution | Per-skill interactive prompts (→ `skills/`), sibling kit matrices (→ `docs/coexistence.md`) |
| `docs/coexistence.md` | Three-way non-collision rules with `better-docs` and `better-codebase` | Resource schema internals (→ `docs/contract-spec.md`), Python test internals (→ `reference/python/`) |
| `skills/<name>/` | Portable, reusable workflows (`SKILL.md`) and decision references (`references/`) | Repo-specific paths, project history, hardcoded consumer frameworks |
| `templates/` | Starter contract, local profile, and gitignore snippets instantiated by skills | Narrative rationale (→ `.agents/notes/`) |
| `reference/python/` | Dogfooded stdlib Python 3.11+ resolver, CLI doctor, and conformance/coexistence suite | Non-Python ecosystem packs |
| `.agents/notes/` | Durable decision records (`proposed/`, `implemented/`, `rejected/`, `archived/`) | Ephemeral review dumps (→ `.agents/scratch/`), current reference specs (→ `docs/`) |
| `.agents/scratch/` *(gitignored)* | Ephemeral session scratch and review dumps | Anything committed to git (`BD001` fails on tracked files) |

## Language and i18n

- Mode: `single-en` (primary: `en`).

## Writing rules

- State current truth at `HEAD`; omit change narration, review choreography, and hype adjectives.
- Retrieval surface first: answer first, inventory then expand, path before concept, load-bearing facts on scan anchors.
- Preserve complete propositions (actor, timing, modality, negative guarantees, failure modes) when condensing.
- Reference gitignored local files in inline code backticks, never as relative Markdown links (`BD020`).
- UTF-8, LF endings, no trailing whitespace, single trailing newline.

## Wordcount budgets

`docs-check.conf` pins wordcount ceilings for `AGENTS.md`, `docs/AGENTS.md`, and `README.md`. When `./scripts/check-docs.sh` fails on `BD010`:

1. **Relocate** content owned by a narrower tier and leave a one-line link.
2. **Condense** prose while preserving every factual proposition.
3. **Raise** the ceiling in `docs-check.conf` only when required facts genuinely need the space, and justify the diff in the commit/PR.
