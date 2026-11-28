# AGENTS.md

`better-env` is a cross-agent local-resource governance kit for collaborative repositories: four portable Agent Skills, a declarative contract and two-phase resolution spec, reusable templates, and a zero-dependency Python 3.11+ reference resolver and doctor. Follow [docs/AGENTS.md](docs/AGENTS.md) for documentation tiers and budgets, [docs/contract-spec.md](docs/contract-spec.md) for schema and secret-boundary rules, and [docs/coexistence.md](docs/coexistence.md) for three-way compatibility with `better-docs` and `better-codebase`.

## Repository layout

```text
skills/             Four portable Agent Skills (env-init, env-bind, env-doctor, env-evolve)
docs/               Documentation contract (docs/AGENTS.md), resource spec (docs/contract-spec.md), coexistence rules (docs/coexistence.md)
templates/          Starter shared contract, local profile, and gitignore snippet
reference/python/   Stdlib Python 3.11+ reference resolver/doctor (better_env.py) and conformance suite (test_better_env.py)
scripts/            Repo check entrypoint (check-repo.sh) and standalone better-docs gate (check-docs.sh)
.agents/notes/      Durable decision records; .agents/scratch/ is gitignored and never tracked
```

## Commands

```sh
./scripts/check-repo.sh                 # Run Python lint/format, shell checks, conformance + coexistence tests, and doc gate
python3.11 -m unittest discover -s reference/python -v  # Run resolver, doctor, and 3-way coexistence fixtures
./scripts/check-docs.sh                 # Run deterministic better-docs checks
./scripts/check-docs.sh --probes        # Run doc checks plus advisory slop probes
```

## Standing rules

- **Open Agent Skills format**: keep each skill one level under `skills/<name>/SKILL.md` with YAML frontmatter (`name`, quoted `description`). Keep `skills/` project-agnostic and runtime-agnostic; concrete reference code lives in `reference/`.
- **Two-phase boundary**: separate interactive binding and explicit staging (`env-bind`) from pure, side-effect-free runtime resolution (`reference/python/better_env.py` and `env-doctor`). Runtime resolution and doctor checks must never invoke network I/O, SSH, or arbitrary shell commands.
- **Secret non-leakage**: treat dotenv files strictly as data (never `source` or `eval`). Never print raw secret values, dotenv excerpts, or `~/.ssh/config` contents in diagnostics, exceptions, logs, or agent output.
- **Host-neutral coexistence**: keep `skills/` free of sibling-kit hardcoding or cross-kit suggestions; name shared contracts `env-contract.toml` (never `.env*`), keep local bindings gitignored under `.better-env/`, never link gitignored files as Markdown links, and update shared host files idempotently. See [docs/coexistence.md](docs/coexistence.md) for architecture notes.
- **Current-state docs only**: update `README.md` and `docs/` in the same change as contract or skill edits. Keep one canonical home per fact ([docs/AGENTS.md](docs/AGENTS.md)) and keep `CLAUDE.md` symlinked to `AGENTS.md`.
- **Notes and scratch**: keep `.agents/scratch/` untracked (`BD001`). Record lasting rationale in [.agents/notes/](.agents/notes/README.md); sealed files in `.agents/notes/archived/` are frozen.
- **Verify before finishing**: run `./scripts/check-repo.sh` and report only checks actually executed.
