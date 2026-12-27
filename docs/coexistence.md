# Pillar Coexistence Contract (`docs/coexistence.md`)

`devcraft`'s repository pillars (`docs`, `codebase`, `env`) and portable workflow pillars (`collab`, `research`) are designed to coexist in any adoption order or standalone.

## Ownership boundaries

| Surface | `docs` pillar owns | `codebase` pillar owns | `env` pillar owns | `collab` & `research` own | Non-collision rule |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Root `AGENTS.md`** (`CLAUDE.md` symlink) | `docs/AGENTS.md` pointer, `check-docs.sh`, `doc-garden`/`doc-verify` triggers | Code commands, `docs/architecture.md` pointer, `codebase-review`/`codebase-gc` triggers | `.config/devcraft.toml` `[env]` pointer, headless doctor command, `env-bind`/`env-doctor` triggers | **Zero repo edits** (read repo `AGENTS.md` as authoritative constraint) | Edit canonical `AGENTS.md` (never `CLAUDE.md`) via additive merge within `BD010` budgets. |
| **Shared repo contract** | `[docs]` table in `.config/devcraft.toml` | Native language manifests (`pyproject.toml`, `package.json`, `mise.toml`, `lefthook.yml`) | `[env]` table in `.config/devcraft.toml` | **Forbidden in repo** (`[human]`/`[runners]`/`[roles]` fail `BD002`/`BE002`) | Merge `[docs]` and `[env]` additively in `.config/devcraft.toml`; single-pillar offboard removes only its own table. |
| **Untracked local state** | `.agents/scratch/` (`BD001`) | `.env*`, build outputs, `.agents/scratch/` | `.devcraft/profiles/<name>.toml`, `.env.local`, node-local `/tmp/svc-<uid>-<service>/` (`service-harness`), opt-in symlinks (`BE021`) | `${DEVCRAFT_CONFIG:-~/.config/devcraft}/worker.toml`, client blocks, `/tmp` literature outputs | Write gitignored and `$HOME` paths in inline code backticks, never as Markdown links (`BD020`). |
| **`.agents/notes/`** | Lifecycle, `BD030`–`BD033`, `BD040`–`BD043` | Routes brownfield `codebase-refactor` plans to `proposed/architecture/` or scratch | Routes brownfield `env-evolve` migration plans to `proposed/<class>/` or scratch | None (ephemeral session alignment or scratch outputs only) | Honor `[docs].note_classes` and `BD060` pairing under `i18n-en-zh`; never place symlinks inside `.agents/notes/` or `.agents/records/`. |
| **Git hooks & CI** | Optional `docs-check` hook after formatters | Owns hook runner ordering (formatters before read-only checks) | Static `env-validate` hook only; **never** wire machine-local `env-doctor` into CI/hooks | **Never** wire worker-local state or live literature queries into repo hooks, CI, or `devcraft-audit` | Static `env-validate` passes cleanly (`0`) on docs-only `.config/devcraft.toml` files lacking `[env]`. |
| **Git submodules** | Default-closed `submodule_*` | Default-closed gitlinks | Default-closed gitlinks | Default-closed gitlinks | Stop before content search, symlink traversal, or writes inside unowned submodules. |

## File architecture vs. content expression separation

`devcraft` keeps **repository file architecture** orthogonal to **audience- and medium-specific content expression**:

- **File architecture & lifecycle (`docs`, `codebase`, `env` + `gates/`)**: owns file placement, canonical ownership tiers, directory lifecycles, link/anchor integrity, SHA-256 sealing, i18n pairing, budgets, and secret/ignore boundaries.
- **Content & expression (`protocols/communication/expression-invariants.md`, `prose-standard`, `presentation-standard`)**: owns audience cognitive projection, net uncertainty reduction, positive anchoring, and medium-matched rendering. `presentation-standard` stays in `collab` with zero `[docs]` contract requirement so external reports and slides never inherit repository topology plumbing.

## Scoped sibling detection

- Only `*-init` / `doc-bootstrap` skills check for sibling pillars once during onboarding; steady-state skills (`doc-garden`, `doc-verify`, `codebase-review`, `codebase-perf`, `codebase-gc`, `env-bind`, `env-doctor`, `env-evolve`, `service-harness`, `dialog-*`, `relay-*`, `presentation-standard`, `lit-scout`) never emit cross-pillar suggestions.
- Detect `docs` from `[docs]` in `.config/devcraft.toml` or `docs/AGENTS.md`; detect `codebase` from native formatter/linter/hook setup or `codebase-review` triggers; detect `env` from `[env]` in `.config/devcraft.toml`.

## Verification matrix

Coexistence is verified automatically across `sdks/python/tests/test_devcraft_env.py` and `tests/interop/test_devcraft_interop.py`:
1. Unified `.config/devcraft.toml` carrying both `[docs]` (`i18n-en-zh`, tight `BD010` budget, `notes = true`, `archive_seal = true`) and `[env]` (`.devcraft/profiles/`, `.env.example` vs. `BE021` reserved-path rejection) passes standalone `check-docs.sh`, `check-bash.sh`, `check-env.sh`, and `check-shadow-versions.sh`.
2. Docs-only `.config/devcraft.toml` passes static `check-env.sh validate-contract`, while personal keys (`[human]`, `[runners]`) fail both `BD002` and `BE002`.
3. `devcraft-worker-bind` (`bind_worker.py`) manages `${DEVCRAFT_CONFIG}/worker.toml` and client blocks without touching repository trees or breaking `install.sh --uninstall`.
