# Pre-Install Tooling Grill (`docs/tooling-grill.md`)

Shared decision flow referenced by `devcraft-audit`, `devcraft-reconcile`, and repository `*-init` / `doc-bootstrap` skills (`${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/docs/tooling-grill.md`). Keep pillar-specific tool catalogs and false-positive notes inside each pillar's init skill; do not duplicate this workflow.

## 1. Tool Categories

Separate **execution runners** from **checking sensors**:

| Category | Examples | Valid States | Default Policy |
| :--- | :--- | :--- | :--- |
| **Core (Built-in)** | `gates/check-docs.sh`, `gates/check-bash.sh` (`bash -n`), `gates/check-env.sh`, `gates/check-shadow-versions.sh` | `enabled` / `disabled` | Enabled when the pillar is adopted; zero external binary install |
| **Hook Runners** | `prek`, `pre-commit`, `lefthook` | `enabled` / `disabled` | Confirm before wiring; never treat as `advisory` |
| **Standard Ecosystem Sensors** | `ruff` (Python), `rustfmt`/`clippy` (Rust), `shfmt`/`shellcheck` (Shell) | `off` / `advisory` / `blocking` | Confirm in grill before installing or writing CI/hook entries |
| **Advanced / Optional Sensors** | `lychee`, `vale`, `tach`, `pyright`, `detect-secrets`, `gitleaks` | `off` / `advisory` / `blocking` | **Strictly opt-in.** Never auto-install or wire as `blocking` without explicit collaborator approval |

## 2. When to Run the Grill

- Run **once** before installing external binaries or adding/escalating a sensor to `blocking`.
- **Skip re-grilling** on routine version pin bumps or mechanical updates that preserve existing tool choices.

## 3. Probe Before Asking

Before prompting the user, run read-only checks to determine:
1. Which candidate binaries are already installed in the current environment (`command -v`).
2. Whether the target repository runs in offline/containerized clusters or multiple virtualenvs.
3. Existing repo configs (`.pre-commit-config.yaml`, `pyproject.toml`, `.config/devcraft.toml`, `AGENTS.md`).

## 4. Decision Disclosure

For each candidate Standard or Advanced tool not yet active in the repo, present four facts concisely before asking:
1. **Concrete failure prevented** (why it matters for *this* repo).
2. **Install & runtime footprint** (binary/toolchain requirement, offline availability).
3. **Expected noise / false positives** (e.g., `vale` skews English, `detect-secrets` flags high-entropy dataset paths, `pyright` flags C-extension stubs like `mujoco`/`sapien`).
4. **Recommended starting mode** (`off`, `advisory`, or `blocking`; prefer `advisory` first when false-positive risk is non-trivial, then graduate via `codebase-gc`).

## 5. Recording Intent (Absence Is Not Opt-Out)

- **Configured**: tool appears in repo config (`.pre-commit-config.yaml`, `.config/devcraft.toml`, `Makefile`, CI).
- **Explicitly Excluded**: repo `AGENTS.md` records a one-line rationale for skipping a pillar or tool (e.g., pure library skipping the `env` pillar).
- **Unconfigured (`intent unknown`)**: no config and no explicit exclusion note. Read-only audits must report `UNCONFIGURED`, and reconciliation must never silently auto-enable unconfigured tools.
