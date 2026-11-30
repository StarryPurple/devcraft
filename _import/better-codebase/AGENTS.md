# AGENTS.md

`better-codebase` is a cross-agent codebase governance, formatting, and invariant-preserving refactoring kit: four portable Agent Skills, a language-agnostic quality model, and a Bash reference baseline. Follow [docs/AGENTS.md](docs/AGENTS.md) for documentation tiers, prose standards, and budgets, and [docs/quality-model.md](docs/quality-model.md) for codebase quality layers and placement rules.

## Repository layout

```text
skills/             Four portable Agent Skills (codebase-init, codebase-refactor, codebase-review, codebase-gc)
docs/               Documentation contract (docs/AGENTS.md) and codebase quality model (docs/quality-model.md)
reference/bash/     Dogfooded Bash reference baseline (check-bash.sh, test-check-bash.sh, text hygiene configs)
scripts/            Standalone better-docs deterministic gate (check-docs.sh)
ROADMAP.md          Agreed near-term task board (human-editable; agent edits require authorization)
.agents/notes/      Durable decision records; .agents/scratch/ is gitignored and never tracked
```

## Commands

```sh
./reference/bash/check-bash.sh          # Run Bash syntax, text hygiene, secret, and suppression checks
./reference/bash/test-check-bash.sh     # Run conformance suite for reference/bash/check-bash.sh
./scripts/check-docs.sh                 # Run deterministic better-docs checks
./scripts/check-docs.sh --probes        # Run doc checks plus advisory slop probes
```

## Standing rules

- **Skills follow the open Agent Skills format**: one level under `skills/<name>/SKILL.md` with YAML frontmatter (`name`, quoted `description`). Keep `skills/` project-agnostic and language-agnostic; concrete ecosystem tools live only in non-normative lookup references or `reference/bash/`.
- **Ecosystem-native placement**: never force a foreign wrapper gate onto target repositories; place configs, formatters, linters, boundary checks, and hooks where the target language ecosystem expects them.
- **Host-neutral coexistence**: keep `skills/` free of sibling-kit hardcoding or cross-kit suggestions; preserve unrelated host instructions, contracts, and immutable archive directories via idempotent scoped updates.
- **Current-state docs only**: update `README.md` and `docs/` in the same change as behavior edits. Apply `prose-standard` (no CoT leakage, change narration, or defensive filler).
- **One home per fact**: place every fact in its canonical tier ([docs/AGENTS.md](docs/AGENTS.md)) and link everywhere else.
- **Notes, roadmap, and scratch**: keep `.agents/scratch/` untracked (`BD001`). Record lasting rationale in [.agents/notes/](.agents/notes/README.md); sealed files in `.agents/notes/archived/` are frozen. Never add, reword, or reassign rows in [ROADMAP.md](ROADMAP.md) without explicit collaborator authorization.
- **Verify before finishing**: run `./reference/bash/check-bash.sh`, `./reference/bash/test-check-bash.sh`, and `./scripts/check-docs.sh`; report only checks actually executed.
