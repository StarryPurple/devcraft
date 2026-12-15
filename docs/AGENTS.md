# Documentation Standard (`docs/AGENTS.md`)

`devcraft` dogfoods the `docs` pillar in `single-en` mode ([.config/devcraft.toml](../.config/devcraft.toml)).

## Active Current-State Tiers

| Tier | Files | Owner |
| :--- | :--- | :--- |
| **Root navigation** | [README.md](../README.md), [AGENTS.md](../AGENTS.md) (`CLAUDE.md` symlink) | Repository maintainer |
| **Canonical specifications** | [docs-spec.md](docs-spec.md), [codebase-quality-model.md](codebase-quality-model.md), [env-contract-spec.md](env-contract-spec.md), [coexistence.md](coexistence.md), [tooling-grill.md](tooling-grill.md) | Repository maintainer |
| **SDK documentation** | [sdks/python/README.md](../sdks/python/README.md) (strictly self-contained for PEP 508 builds) | Repository maintainer |
| **Soft protocols** | [protocols/README.md](../protocols/README.md), [protocols/communication/expression-invariants.md](../protocols/communication/expression-invariants.md), [protocols/communication/human-reporting.md](../protocols/communication/human-reporting.md), [protocols/communication/broadcast-digest.md](../protocols/communication/broadcast-digest.md), [protocols/communication/technical-report.md](../protocols/communication/technical-report.md), [protocols/collaboration/orchestration-invariants.md](../protocols/collaboration/orchestration-invariants.md), [protocols/collaboration/adversarial-review.md](../protocols/collaboration/adversarial-review.md), [protocols/collaboration/handoff-envelope.md](../protocols/collaboration/handoff-envelope.md), [protocols/collaboration/model-profiles.md](../protocols/collaboration/model-profiles.md), [protocols/adapters/README.md](../protocols/adapters/README.md) | Repository maintainer |
| **Decision & architecture notes** | [.agents/notes/README.md](../.agents/notes/README.md) (`proposed/`, `implemented/`, `rejected/`, sealed `archived/`) | Repository maintainer |

## Guardrails

- Keep `AGENTS.md`, `docs/AGENTS.md`, and `README.md` within the budgets declared in [.config/devcraft.toml](../.config/devcraft.toml).
- Never place gitignored or `$HOME` paths in Markdown links (`[label](target)`); write them in inline code backticks.
- Run `./gates/check-docs.sh --list-budgets` after editing any documentation or note file.
