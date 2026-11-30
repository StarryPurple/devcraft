# better-codebase

Portable codebase governance, formatting, and invariant-preserving refactoring for AI-assisted repositories: four cross-agent skills, a language-agnostic quality model, and a dogfooded Bash reference baseline.

## When to use / When to skip

- **Use when**: the repository maintains evolving executable code and needs consistent formatting, linting/typechecking, structural boundaries, or staged brownfield refactoring.
- **Skip when**: the repository is pure docs/specs/knowledge, a throwaway experiment script, or already runs a healthy native formatter/linter/CI harness with no structural debt.

## What this repo ships

- **`skills/`**: Four portable Agent Skills (`.agents/skills/` standard) split by engineering risk:
  - `codebase-init`: Inception, Greenfield, or Brownfield audit and grill; wires ecosystem-native formatters, linters, boundary sensors, hooks, and architecture contracts from a user-declared language set.
  - `codebase-refactor`: Invariant-first brownfield overhaul with frozen characterization tests, atomic formatting (`.git-blame-ignore-revs`), deterministic AST transforms, and autonomous leaf-first Mikado staging.
  - `codebase-review`: Steady-state code review for deep modules, single-source reuse, boundary integrity, error contracts, and anti-cheat suppression discipline.
  - `codebase-gc`: Continuous entropy reduction (dead-code removal, ratchet tightening, new-language onboarding, and graduating recurring failures into deterministic sensors).
- **`docs/quality-model.md`**: Canonical four-layer quality model, six cross-cutting restrictions, and ecosystem-native placement contract.
- **`reference/bash/`**: Reference Bash baseline (`check-bash.sh`, `test-check-bash.sh`, `.editorconfig`, `.gitattributes`) dogfooded by this repository.

## Quick start

1. **Clone once to a machine-local directory** (HTTPS or SSH):

```sh
# HTTPS
git clone https://github.com/StarryPurple/better-codebase.git "$HOME/.local/share/better-codebase"

# or SSH
git clone git@github.com:StarryPurple/better-codebase.git "$HOME/.local/share/better-codebase"
```

2. **Link the four skills globally**, then open a new agent session:

```sh
"$HOME/.local/share/better-codebase/install.sh"
# Options: --mode dev (link current checkout), --claude, --codex, --uninstall
```

3. **Use inside a target repository**:
   - Run `codebase-init`, declare your target language set, and answer the conditional grill.
   - For greenfield projects, `codebase-init` wires ecosystem-native scaffolding (universal repo floor plus Layers 1–3) without premature speculative code.
   - For brownfield projects, review the generated target architecture and refactor plan, then run `codebase-refactor` to pin invariants, freeze characterization tests, and execute the migration safely.
   - Use `codebase-review` on diffs/modules and `codebase-gc` periodically to tighten ratchets and graduate recurring mistakes into deterministic sensors.

## Verify this repo

Run from the repository root:

```sh
./reference/bash/check-bash.sh
./reference/bash/test-check-bash.sh
./scripts/check-docs.sh
```

## Uninstall

```sh
for s in codebase-init codebase-refactor codebase-review codebase-gc; do
  rm -f "$HOME/.agents/skills/$s"
done
rm -rf "$HOME/.local/share/better-codebase"
```

Because `better-codebase` installs configs in each target repository's native tool locations, uninstalling the kit leaves target repositories working standalone with zero runtime dependency on this repo.

## Layout

```text
better-codebase/
├── AGENTS.md                 # Standing orders (CLAUDE.md symlinks here)
├── ROADMAP.md                # Agreed near-term task board
├── docs-check.conf           # better-docs gate configuration
├── docs/
│   ├── AGENTS.md             # Documentation tiers, writing rules, budgets
│   └── quality-model.md      # Four-layer quality model and placement rules
├── skills/                   # Portable Agent Skills (codebase-init, codebase-refactor, codebase-review, codebase-gc)
├── reference/bash/           # Dogfooded Bash reference gate, tests, and hygiene templates
├── scripts/check-docs.sh     # Standalone better-docs check gate
└── .agents/notes/            # Durable architecture and process decision records
```
