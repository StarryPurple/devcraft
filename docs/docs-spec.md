# Deterministic Documentation Gate Specification (`docs/docs-spec.md`)

This document is the single authority for every deterministic check implemented by [gates/check-docs.sh](../gates/check-docs.sh) and any repo-native gate engine. Every engine must pass [gates/conformance/run.sh](../gates/conformance/run.sh).

**Scope boundary (file architecture vs. content expression)**: this gate enforces repository **file architecture, topology, and lifecycle invariants** (`BD001`–`BD043`, `BD060`) alongside lightweight deterministic hygiene/lexical aids (`BD050`, `BD051`, `BD901`, optional hooks). Audience- and medium-specific writing standards live separately in [expression-invariants.md](../protocols/communication/expression-invariants.md), `prose-standard` (repository retrieval docs), and `presentation-standard` (external reports and slides).

## Prerequisites and CLI contract

### Baseline prerequisites (`gates/check-docs.sh`)
- `bash` (>= 4.4)
- `python3` (>= 3.11 with stdlib `tomllib`, or 3.10 with `tomli` for TOML configs; override via `DEVCRAFT_PYTHON`)
- POSIX `awk` (portable across `mawk`, `gawk`, and BSD `awk` without `{m,n}` regex intervals) and standard POSIX utilities (`sed -E`, `find`, `sort`, `tr`, `tail`, `od`, `dirname`, `mkdir`)
- `git` (required unless `--no-git` is passed; missing `git` without `--no-git` exits `2`. When `git` is installed and `--root` is not inside a git worktree, git-dependent checks are skipped unless `--ci` is passed.)
- `sha256sum` or `shasum -a 256`

### CLI flags

| Flag | Behavior |
| :--- | :--- |
| `--root <dir>` | Target repository root (default: current working directory); requires an argument. |
| `--config <path>` | Path to config file (default: `<root>/.config/devcraft.toml` or `.json`; fails `BD002` if both exist during auto-discovery); requires a non-empty argument. |
| `--ci` | CI enforcement mode: requires a git worktree and `--base-ref` (or `DEVCRAFT_DOCS_BASE_REF`) resolving to a commit distinct from `HEAD` (`BD040`). Incompatible with `--seal` and `--no-git` (exit `2`). |
| `--base-ref <ref>` | Baseline git ref for append-only archive seal checks (default outside `--ci`: `HEAD`); requires a non-empty argument (exit `2` if empty). An explicitly supplied unresolvable ref fails `BD040` and blocks `--seal` from rewriting `manifest.sha256`. |
| `--seal` | Verify all existing seals and baseline append-only integrity (`BD040`–`BD043`); if no archive seal errors occurred, atomically rewrite `.agents/notes/archived/manifest.sha256` (stage via exclusive temp file `.agents/notes/archived/.manifest.sha256.tmp.*`, sorted by path via `LC_ALL=C sort -k1.67`, then replace via `mv -T -f` when supported or validated `mv -f` fallback on non-GNU `mv`; non-regular destinations fail `BD043` and any write error preserves the prior manifest and fails `BD040`). Incompatible with `--ci` (exit `2`). |
| `--probes` | Also emit advisory EN/ZH lexical CoT/slop recall diagnostics (`BD901`); never changes exit code. |
| `--list-budgets` | Also print current token usage (`ok`/`OVER`/`MISS`) for every configured `[docs.budgets]` entry during the check run (enforces `BD010` only when `features.budgets = true`). |
| `--no-git` | Run without `git` (disables tracked-scratch `BD001`, baseline `BD041`, and `.gitmodules` `BD903` checks). Incompatible with `--ci` (exit `2`). |
| `--version` | Print the gate kit version (`0.2.0`) and exit `0`. |
| `-h`, `--help` | Print CLI usage and exit `0`. |

### Exit codes
- `0`: all hard-fail checks passed (advisory diagnostics, skipped advisory hooks, and advisory hook warnings do not fail the run).
- `1`: one or more hard-fail diagnostics (`BD001`–`BD070`) failed.
- `2`: invocation error (unknown CLI flag, missing option argument, incompatible flag pair `--ci --seal` or `--ci --no-git`, missing `--root` or `--config`, `--ci` outside a git worktree, or missing required prerequisite binary).

---

## Configuration schema (`.config/devcraft.toml` `[docs]`)

Top-level keys allowed in `.config/devcraft.toml` (or `.config/devcraft.json`): `schema_version` (integer `1`), `docs` (table), and `env` (table, owned by `devcraft-env`). Unknown top-level keys (including worker-local `human`, `runners`, `roles`), duplicate JSON keys, NUL bytes, or missing `[docs]` fail `BD002`.

| `[docs]` Key | Type | Allowed values / format | Default |
| :--- | :--- | :--- | :--- |
| `kit_version` | string | Semver string (`0.2.0` or `0.2.0-alpha.1`) | required |
| `language_mode` | string | `single-en`, `single-zh`, `split-by-surface`, `i18n-en-zh` | `single-en` |
| `language_primary` | string | `en`, `zh` (unmatched fallback for `split-by-surface`) | `en` |
| `surface_rules` | list[str] | `<glob>\|<en\|zh>\|<owner\|derived>` (first-match wins for skills) | `[]` |
| `features` | table[bool] | Keys: `notes`, `empirical_records` (requires `notes = true`), `archive_seal` (requires `notes = true`), `budgets` | all `false` |
| `note_classes` | list[str] | Non-empty list of lowercase kebab-case class names (`[a-z0-9-]+`) | `["feature", "bug-fix", "architecture", "simplification", "process", "testing"]` |
| `grandfathered_notes` | list[str] | Exact normalized repo-relative paths to pre-adoption notes | `[]` |
| `exclude` | list[str] | Normalized repo-relative file paths or directory prefixes (no leading/trailing `/`, no `..`) skipped during active Markdown discovery. Does not bypass `BD001`, `BD002`, `BD003`, or `BD040`–`BD043`. | `[]` |
| `subtrees` | list[str] | Normalized repo-relative directories containing a subtree `AGENTS.md` | `[]` |
| `submodule_owned` | list[str] | `<path>\|<repo_id>[|<scope>]` (`<path>` normalized repo-relative; 4-field `<path>\|<repo_id>\|<starting_sha>\|<scope>` also accepted) | `[]` |
| `submodule_shared` | list[str] | Normalized repo-relative gitlink paths (read-only) | `[]` |
| `submodule_external` | list[str] | Normalized repo-relative gitlink paths (read-only) | `[]` |
| `budgets` | table[int] | Map of `<normalized-repo-relative-path>` (no `:`) to positive integer ceiling | `{}` |
| `hook_required` | list[str] | Executable names on `PATH` (`lychee`, `vale`, or custom `<tool> <root>`). Missing binary/config or non-zero exit fails `BD070`. | `[]` |
| `hook_advisory` | list[str] | Executable names on `PATH` (same contract as `hook_required`; missing binary/config or non-zero exit emits `BD902` only). | `[]` |

---

## Scope, parsing, and counting semantics

### Tracked-file scope
- In a git worktree (confirmed via `git rev-parse --is-inside-work-tree == true`, unless `--no-git`), active Markdown files are discovered via `git -c core.quotePath=false ls-files --cached --others --exclude-standard -- '*.md'` so non-ASCII/CJK filenames are preserved verbatim.
- Outside git or with `--no-git`, scan `*.md` via `find`.
- Both modes skip symlinks and exclude `vendor/`, `node_modules/`, `.git/`, `.agents/scratch/`, `.agents/notes/archived/`, all configured `exclude` paths/prefixes, and all declared submodule paths (and, in git mode, `.gitmodules` gitlink paths).
- **Default-closed gitlinks**: checking stops at every submodule boundary; in git mode, any gitlink in `.gitmodules` that is unlisted or uninitialized emits `BD903` unconditionally.

### Fenced-code and inline-code stripping
- A line starting with up to 3 spaces followed by three or more backticks (`` ``` ``) or tildes (`~~~`) opens a fenced code block (per CommonMark, a backtick fence opens only when the remainder of the line contains no backtick) and stays open until a matching closing fence of at least the same length followed only by optional whitespace.
- Inline code spans are stripped left-to-right using CommonMark backtick-run matching (a maximal run of `k` backticks closes only at the next exact run of `k` backticks), replacing each matched code span with a non-empty placeholder so `[broken](missing.md)` inside code spans is ignored while code-labeled links such as `` [`foo.md`](foo.md) `` remain checked.
- Heading extraction, inline link extraction, Agent Note section/status scanning (`BD031`–`BD033`), draft-marker checks (`BD051`), and lexical probes (`BD901`) ignore lines inside fenced code blocks.
- File-level whitespace and EOF newline hygiene (`BD050`) applies to every line in active Markdown files, including lines inside code fences.

### Token counting unit (`features.budgets = true`)
- Every non-CJK whitespace-delimited token counts as `1`.
- Every CJK Unified Ideograph (`U+4E00`–`U+9FFF`, `U+3400`–`U+4DBF`, `U+F900`–`U+FAFF`) counts as `1`, even without spaces (consecutive non-ideograph punctuation without spaces counts as `1` non-CJK token).

### ATX heading and anchor normalization
- Extracted headings are ATX headings matching `^#{1,6}[ \t]+` outside fenced code blocks, with optional trailing `#` runs stripped and inline Markdown links `[text](url)` unwrapped to `text`.
- Slug normalization: lowercase ASCII, strip inline formatting (`` ` ``, `*`, `_`), retain only ASCII `[a-z0-9 -]` and UTF-8 CJK Unified Ideographs (dropping ASCII and non-ASCII punctuation such as `—` or `。`), trim outer spaces, replace each space with `-`, and disambiguate duplicate slugs with `-1`, `-2`, ...

### Inline Markdown link extraction
- Scans inline `[label](target)` and `![alt](target)` links outside fenced code blocks after CommonMark inline-code stripping, supporting empty alt text (`![](img.png)`), nested image-in-link constructs (`[![alt](img.png)](dest.md)`), and balanced parentheses inside targets or titles (`docs/foo_(bar).md`).
- Ignores empty targets, bare `#`, external schemes (`http://`, `https://`, `mailto:`, `tel:`, `data:`, `file://`), angle-bracket targets starting with `<`, and template targets containing `{{`.
- Strips optional double- or single-quoted titles (`"..."`, `'...'`) and splits `path#anchor`.
- Resolves `path` relative to the containing file's directory (or repo root if starting with `/`); rejects paths escaping `<root>` (`BD020`) and checks existence via `-e` (files or directories).
- When `#anchor` is present and the target is a `.md` file, verifies the ASCII-lowercased anchor exists in the target file's extracted slugs (`BD021`).

### Raw-byte SHA-256 sealing (`features.archive_seal = true`)
- Manifest path: `.agents/notes/archived/manifest.sha256`.
- Format: unique lines of `<64-lowercase-hex-sha256>  <repo-relative-path>` (two literal spaces, standard `sha256sum` format), written sorted by path starting at byte offset 67 (`LC_ALL=C sort -k1.67`) by `--seal`.
- Sealed scope:
  - All regular files under `.agents/notes/archived/` except `.agents/notes/archived/AGENTS.md`, `.agents/notes/archived/manifest.sha256`, and direct-child staging files `.agents/notes/archived/.manifest.sha256.tmp.<suffix>` (files inside nested directories matching that prefix remain sealed).
  - When `features.empirical_records = true`, all regular files inside any `.agents/records/<study-id>/` directory whose `README.md` (or `index.md` if `README.md` is absent) has exact `Status: concluded` on line 3.
- Symlinks anywhere under `.agents/notes/archived/` or `.agents/records/` (including the directories themselves, `AGENTS.md`, `manifest.sha256`, and study files) and non-normalized paths in `manifest.sha256` are rejected (`BD043`).
- Raw file bytes are hashed via stdin (`sha256sum < file` or `shasum -a 256 < file`, no CRLF/LF rewriting).

### `i18n-en-zh` pairing format (`BD060`)
- Applies to active `.md` files except `*.zh.md`, `AGENTS.md`, `CLAUDE.md`, `*/AGENTS.md`, `*/CLAUDE.md`, root `ROADMAP.md`, and `.agents/skills/*`.
- Each in-scope source `<stem>.md` requires an active, regular, non-symlink, non-ignored `<stem>.zh.md` and a regular, non-symlink, non-ignored `<stem>.i18n.yaml` containing an unquoted `source_sha256: <64-hex>` line matching the raw-byte SHA-256 digest of `<stem>.md`.

---

## Diagnostic catalog

Hard failures (`BD001`–`BD070`) print `<ID> <loc> <message>` to **stderr**. Advisory diagnostics (`BD901`–`BD903`) print to **stdout**.

### Hard-fail diagnostics (exit `1`)

| ID | Category | Condition |
| :--- | :--- | :--- |
| `BD001` | Tracked scratch | Any file under `.agents/scratch/` is tracked by git. |
| `BD002` | Config | Invalid TOML/JSON, dual `.toml`/`.json` collision, invalid `schema_version`, unknown root or `[docs]` key, missing `[docs]` table, invalid field type/path, or violated feature dependency (`empirical_records` or `archive_seal` enabled while `notes = false`). |
| `BD003` | Subtree | Configured `subtrees` directory lacks an `AGENTS.md` file. |
| `BD010` | Budget | When `features.budgets = true`, budgeted file is missing or token count exceeds configured `budgets` ceiling. |
| `BD020` | Link | Relative Markdown link target does not exist (`-e`) or escapes repository root. |
| `BD021` | Anchor | Relative Markdown `#anchor` fragment does not match any normalized ATX heading in target `.md` file. |
| `BD030` | Note tree | Active note under `.agents/notes/` does not match `{proposed,implemented,concluded,rejected}/{class}/YYYY-MM-DD-slug.md`, uses an unknown class, or uses `concluded/` while `features.empirical_records = false`. |
| `BD031` | Note header | Line 1–4 header violates `# Agent Note: <title>` / blank / exact lifecycle `Status:` / blank, or repeats `Status:` outside fenced code. |
| `BD032` | Note sections | Missing required `##` sections (`grandfathered_notes` entries are exempt from `## Alternatives considered`). |
| `BD033` | Note spec-speak | `implemented/` note contains a proposal-era heading (`## Proposal`, `## Plan`, `## Migration plan`, `## Acceptance criteria`). |
| `BD040` | Archive seal / CI | Missing `manifest.sha256` (outside `--seal`), atomic `--seal` write failure, `--ci` invoked without a valid `--base-ref` / `DEVCRAFT_DOCS_BASE_REF` distinct from `HEAD`, or unresolvable `--base-ref`. |
| `BD041` | Archive seal | Baseline manifest entry from `--base-ref` was modified or removed (append-only violation). |
| `BD042` | Archive seal | Malformed/duplicate manifest line, sealed file digest mismatch, sealed file missing from manifest, or manifest entry missing on disk. |
| `BD043` | Archive seal | Symlink anywhere in `.agents/notes/archived/` or `.agents/records/`, non-regular `manifest.sha256`, or non-normalized path in `manifest.sha256`. |
| `BD050` | Hygiene | Trailing whitespace on any line, or missing trailing EOF newline in a non-empty active Markdown file. |
| `BD051` | Draft marker | Unresolved internal draft marker (`(decision N)`, `(audit XN)`) in prose outside fenced code blocks and inline code spans. |
| `BD060` | i18n pairing | Under `i18n-en-zh`, an in-scope `.md` file lacks a valid `.zh.md` or `.i18n.yaml` with matching `source_sha256`. |
| `BD070` | Required hook | Executable listed in `hook_required` is missing from `PATH`, lacks a repo config (`vale`), or exited non-zero. |

### Advisory diagnostics (exit `0`)

| ID | Category | Condition |
| :--- | :--- | :--- |
| `BD901` | Lexical probe | Emitted with `--probes` on active `.md` files (excluding `prose-standard/references/*` and concluded `.agents/records/<study-id>/*`) matching EN and/or ZH CoT/slop recall probes outside fences and inline code. |
| `BD902` | Advisory hook | Executable listed in `hook_advisory` is missing (`SKIPPED (not installed)`), lacks a repo config, emitted warning lines, or exited non-zero. |
| `BD903` | Submodule | Emitted in git mode whenever `.gitmodules` contains an unlisted or uninitialized gitlink. |
