# Three-Way Coexistence Contract

`better-env` is designed to coexist cleanly with `better-docs` and `better-codebase` in any installation order, as well as standalone in repositories that use neither sibling kit.

## Ownership boundaries

| Shared surface | `better-docs` owns | `better-codebase` owns | `better-env` owns | Non-collision rule |
| :--- | :--- | :--- | :--- | :--- |
| **Root `AGENTS.md`** (`CLAUDE.md` symlink) | Doc tier pointer (`docs/AGENTS.md`), `check-docs.sh`, notes/roadmap/theory orders, `doc-garden`/`doc-verify` triggers | Code commands, `docs/architecture.md` pointer, `codebase-review`/`codebase-gc` triggers | `env-contract.toml` pointer, headless doctor command, `env-bind`/`env-doctor` triggers | Edit canonical `AGENTS.md` (never `CLAUDE.md`) via additive merge. Keep `better-env` additions to 1–3 lines so merged token counts stay within `better-docs` `BD010` budgets; run `./scripts/check-docs.sh` after editing when present. |
| **Shared contract file** | `docs-check.conf` | Native language manifests (`pyproject.toml`, `package.json`, `mise.toml`) | `env-contract.toml` (or `env-contract.json` when no TOML parser exists) | Never name the committed contract `.env*` (avoids colliding with `better-codebase`'s `.env*` gitignore floor). Never store `better-env` keys or hooks inside `docs-check.conf` (`BD002` rejects unknown keys). |
| **`docs/` and `i18n-en-zh` (`BD060`)** | `docs/AGENTS.md`, `docs/theory.md`, `BD060` pairing enforcement | `docs/architecture.md` (subject to `language_mode`) | None required; canonical resource contract lives at repo root as TOML/JSON | Structured root contracts avoid `BD060` translation-pair churn. If a team opts into an extra prose guide under `docs/`, honor the repo's `language_mode` and register its tier in `docs/AGENTS.md`. |
| **Markdown links (`BD020`)** | Enforces relative link existence and root containment | Links `docs/architecture.md` and subtree `**/AGENTS.md` | Links tracked `env-contract.toml` only | Write gitignored paths (`.env.local`, `.better-env/profiles/default.toml`, `.agents/scratch/`) in inline code backticks, never as Markdown links (`[label](target)` checks fail in clean clones). |
| **`.gitignore` and Git index** | `.agents/scratch/` (`BD001`) | `.env*`, build outputs, `.agents/scratch/` | `.better-env/`, `.env.local`, opt-in workspace symlink targets | Append additively without removing sibling entries or breaking intentional tracked templates such as `.env.example`. Check `git check-ignore` and `git ls-files` separately on reserved local paths. |
| **`.agents/notes/` and `.agents/scratch/`** | Lifecycle, `BD030`–`BD032`, `BD043` symlink ban, `BD001` scratch ban | Routes brownfield `codebase-refactor` plans to `proposed/architecture/` or gitignored scratch | Routes brownfield `env-evolve` migration plans to `proposed/<enabled-class>/` or gitignored scratch | When `better-docs` has `feature_notes=true`, emit brownfield plans with an enabled class from `docs-check.conf`, exact 4-line `BD031` header, required `BD032` headings, and `BD060` `.zh.md` + `.i18n.yaml` companions under `i18n-en-zh`. Never place local profiles or symlinks inside `.agents/notes/` or `.agents/records/` (`BD043`). |
| **Config/secret ownership & `gitleaks`** | — | Quality-model restriction #2 (one owning config/secret module + `gitleaks`) | Supplies the contract and owning consumer adapter | Reuse an existing owning config module (e.g., Hydra, Kedro, `pydantic-settings`, app settings module) instead of creating a competing wrapper. Run the repo's native formatter and linter on any generated code. Keep existing `gitleaks` hook placement intact. |
| **Git hook runners & CI** | Optional additive `check-docs.sh` entry after formatters | Owns hook runner (`lefthook.yml`, `.pre-commit-config.yaml`, `.husky/`) and sequential format-before-check ordering | **Never** wire machine-local `env-doctor` into pre-commit, CI, or `docs-check.conf` hooks | Separate static shared checks (contract schema validation, tracked reserved-path guard—eligible for optional hook/CI entry with separate approval) from machine-local `env-doctor` checks (local/SLURM runtime only). |
| **Git submodules** | Default-closed `submodule_owned/shared/external=` | Default-closed gitlinks | Default-closed gitlinks | Inspect both `.gitmodules` and Git index gitlinks (`160000`). Stop before content search, symlink traversal, or writes inside any submodule boundary. |
| **Skill install & vendoring** | `~/.local/share/better-docs`, `doc-*` / `prose-standard` | `~/.local/share/better-codebase`, `codebase-*` | `~/.local/share/better-env`, `env-*` | Disjoint `env-*` namespace. Global install by default; opt-in verbatim vendoring only for steady-state `env-bind` and `env-doctor` (never `env-init` or `env-evolve`, never paraphrased copies). Vendored skills are exempt from `BD060` but must pass `BD020` and `BD050`. |

## Scoped sibling detection

- **Only `env-init`** checks for `better-docs` and `better-codebase`. Steady-state skills (`env-bind`, `env-doctor`, `env-evolve`) never emit sibling kit suggestions.
- **Evidence-based detection**:
  - Detect `better-docs` from `docs-check.conf` plus a docs gate or `docs/AGENTS.md` (not from a generic `AGENTS.md` alone).
  - Detect `better-codebase` from `codebase-review`/`codebase-gc` triggers or a maintained native formatter/linter/hook setup (not from `.editorconfig` alone).
- **Non-blocking advice**: emit at most one concise suggestion per absent, eligible sibling during `env-init`, stay silent when ambiguous, and never re-ask once declined.

## Verification matrix

Three-way coexistence is verified in `reference/python/test_better_env.py` across clean temporary git repositories testing both install orders:

1. `better-docs` (`i18n-en-zh`, tight `BD010` budget, `feature_notes=true`, `feature_archive_seal=true`, closed submodule) + `better-env` (`env-contract.toml`, `.better-env/`, additive `AGENTS.md`, brownfield proposed note + companions).
2. `better-codebase` (`.env*` + `!.env.example`, `lefthook.yml`, owning module) + `better-env` (validating tracked `.env.example` does not false-positive `BE021` while tracked `.better-env/` or `.env.local` fails `BE021`).
3. Reverse order (`better-env` present first, then `better-docs` gate verification confirming zero `BD001`–`BD070` failures).
