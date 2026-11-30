# Non-Normative Ecosystem Tooling Lookup

This table provides modern idiomatic starting points for common stacks. It is **non-normative**: verify installed versions, project lockfiles, and current upstream recommendations before wiring any tool. When a target repository already uses a healthy native tool, prefer adopting or modernizing it over churning ecosystems without cause.

## Cross-language floor (universal)

| Role | Idiomatic tools | Native config home |
| :--- | :--- | :--- |
| Text & line-ending hygiene | EditorConfig + Git attributes | `.editorconfig`, `.gitattributes` |
| Version pinning | `mise` (or language-native toolchain files) | `mise.toml`, `.tool-versions` |
| Git hooks | `lefthook`, `prek` (Rust `pre-commit`) | `lefthook.yml`, `.pre-commit-config.yaml` |
| Polyglot format multiplexer (3+ langs) | `treefmt` | `treefmt.toml` |
| Polyglot AST lint / rewrite | `ast-grep` (`sg`), `Semgrep` | `sgconfig.yml`, `.semgrep/` |
| Secret scanning | `gitleaks`, `trufflehog` | `.gitleaks.toml` |
| Blame-noise shielding | Git blame ignore | `.git-blame-ignore-revs` |

## Common language ecosystems

| Language | Formatter | Linter & Types | Boundary / Dead Code | Native Config & Task Home |
| :--- | :--- | :--- | :--- | :--- |
| **Bash / Shell** *(harness gate)* | `shfmt` | `bash -n`, `shellcheck` | Custom hygiene / suppression check (`$BETTER_HARNESS_HOME/gates/check-bash.sh`) | `.editorconfig`, `.shellcheckrc`, `scripts/` |
| **TypeScript / JS** | `oxfmt` or `biome` (or `prettier`) | `oxlint` (type-aware) or `biome`, `tsc --noEmit` | `dependency-cruiser`, `knip`, workspace boundaries | `package.json`, `.oxlintrc.json` / `biome.json`, `tsconfig.json` |
| **Python** | `ruff format` | `ruff check`, `pyright` / `mypy` / `ty` | `tach`, `import-linter`, `vulture` | `pyproject.toml`, `uv.lock`, `tach.toml` |
| **Rust** | `rustfmt` (`cargo fmt`) | `cargo clippy -- -D warnings`, `rustc` | Cargo workspace crates & visibility, `cargo-deny`, `cargo-udeps` | `Cargo.toml`, `rustfmt.toml`, `clippy.toml`, `rust-toolchain.toml`, `xtask` / `justfile` |
| **Go** | `gofmt` / `gofumpt` | `golangci-lint`, `go vet` | `internal/` packages, `depguard` (via `golangci-lint`), `deadcode` | `go.mod`, `.golangci.yml`, `Makefile` / `justfile` |
| **C / C++** | `clang-format` | `clang-tidy`, compiler `-Wall -Wextra -Werror` | CMake target visibility (`PRIVATE`/`PUBLIC`), `include-what-you-use` | `.clang-format`, `.clang-tidy`, `CMakeLists.txt` |
| **Java / Kotlin** | `spotless` / `google-java-format` / `ktfmt` | `errorprone`, `checkstyle`, `detekt` | `ArchUnit`, JPMS / Gradle modules | `build.gradle.kts` / `pom.xml` |

## Choosing for unlisted languages

For any language not listed above (e.g., Zig, Elixir, Ruby, Swift, Lua, Nix, SQL):
1. Identify the official/de-facto AST-preserving formatter shipped with or standard to the toolchain.
2. Identify the strictest fast static analyzer and typechecker.
3. Enforce module boundaries via native package/visibility rules first, falling back to `ast-grep` or a small repo-native `verify-*` script.
4. Keep every config in the language's standard manifest/dotfile location.
