# Language-Agnostic Tool & Sensor Selection Rubric

Apply these criteria when selecting tools for any user-declared language set. Never hardcode obsolete defaults without checking live ecosystem support.

## Mandatory selection criteria

1. **Ecosystem-native config placement**: place configurations in the language's idiomatic home (`pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, `.golangci.yml`, `.clang-format`, etc.) and run commands via the repo's native package/task runner. Avoid introducing alien language runtimes solely to lint another language.
2. **Separate AST-preserving formatting from semantic linting**:
   - Formatting must be 100% deterministic, idempotent, and safe for atomic repository-wide runs (`--check` in CI, write mode locally).
   - Semantic linters must distinguish safe auto-fixes from unsafe behavioral fixes; never wire unsafe auto-fixes into pre-commit hooks.
3. **Version pinning for local/CI parity**: pin runtime, formatter, linter, and hook versions in lockfiles or `mise.toml` so formatting does not drift across developer machines and CI.
4. **Two-speed verification loop with safe hook ordering**:
   - **Fast staged path** (pre-commit hook, sub-second to few seconds): preserve the repo's existing hook runner; run mutating formatters/fixers sequentially before read-only checks to prevent file or Git-index races; parallelize only independent read-only checks where the runner natively supports cross-hook parallelism (`lefthook`, not `pre-commit`'s intra-hook `require_serial`).
   - **Full verification path** (pre-push / CI): full format `--check`, full lint + typecheck, boundary/structural fitness checks, custom `verify-*` scripts, full-repo doc checks (unless fast enough for staged hooks), and test suite.
5. **Structural and AST enforcement**:
   - Prefer native module-boundary tools when the ecosystem has a mature one (`dependency-cruiser`, `tach`, `import-linter`, `ArchUnit`, workspace/crate visibility).
   - Use polyglot AST matchers (`ast-grep`, `Semgrep`) or small repo-native `verify-*` scripts for project-specific invariants that standard linters miss.
6. **Remediation-embedded diagnostics**: every custom lint rule or `verify-*` script must output:
   - exact `path:line` location,
   - violated rule ID/name, and
   - a one-line concrete fix instruction so agents self-correct without re-reading prose docs.
7. **Anti-cheat suppression hygiene**: configure linters or a custom check to require an inline justification comment on every suppression directive (`# noqa`, `eslint-disable`, `@ts-ignore`, `#[allow(...)]`, `# shellcheck disable=`) and fail on blanket file-wide disables unless explicitly grandfathered.
8. **Explicit exclusion boundaries**: every formatter and linter must explicitly exclude `vendor/`, `third_party/`, `node_modules/`, build outputs, generated artifacts, `.agents/scratch/`, and all `shared`/`external` submodules.
9. **Keep-or-cut ablation**: every enabled rule group or custom sensor must correspond to a concrete failure mode. Disable purely stylistic rules already owned by the formatter to prevent tool conflict.

## Verification contract for initialized harnesses

Before `codebase-init` declares an Inception or Greenfield setup complete:
- Every configured check command runs end-to-end and exits `0` on the initialized tree.
- Missing optional binaries are clearly classified as **required** (hard fail until installed) or **advisory** (reported explicitly as skipped, never silently ignored).
- Formatter idempotency holds: running format twice produces zero diff on the second run.
