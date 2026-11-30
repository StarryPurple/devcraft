#!/usr/bin/env bash
# better-codebase Bash reference baseline gate.
# Enforces text hygiene, Bash syntax, strict-mode usage, suppression justification/ratchet,
# lightweight secret detection, and optional shfmt/shellcheck checks with remediation diagnostics.
# Prerequisites: bash (>= 4.4), POSIX awk/utilities, git (unless --no-git).

set -uo pipefail

ROOT="."
STAGED_MODE=0
NO_GIT=0
REQUIRE_SHFMT=0
REQUIRE_SHELLCHECK=0
MAX_SUPPRESSIONS=""

usage() {
  cat <<'EOF'
Usage: check-bash.sh [options]
  --root <dir>              Target repository root (default: .)
  --staged                  Check only staged shell files (fast pre-commit path; requires git)
  --no-git                  Scan via find instead of git ls-files (incompatible with --staged)
  --require-shfmt           Fail if shfmt is missing (otherwise advisory skip)
  --require-shellcheck      Fail if shellcheck is missing (otherwise advisory skip)
  --max-suppressions <N>    Fail if total shellcheck suppressions exceed non-negative integer N
  -h, --help                Show this help text and exit 0

Exit codes:
  0  All hard checks passed (advisory tool skips do not fail)
  1  One or more hard diagnostics failed
  2  Invocation or prerequisite error
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --root)
      [[ $# -ge 2 && -n "$2" ]] || {
        echo "CB-CLI-01 --root requires a directory argument. Fix: pass --root <dir>." >&2
        exit 2
      }
      ROOT="$2"
      shift 2
      ;;
    --staged)
      STAGED_MODE=1
      shift
      ;;
    --no-git)
      NO_GIT=1
      shift
      ;;
    --require-shfmt)
      REQUIRE_SHFMT=1
      shift
      ;;
    --require-shellcheck)
      REQUIRE_SHELLCHECK=1
      shift
      ;;
    --max-suppressions)
      [[ $# -ge 2 && "$2" =~ ^[0-9]+$ ]] || {
        echo "CB-CLI-01 --max-suppressions requires a non-negative integer. Fix: pass --max-suppressions <N>." >&2
        exit 2
      }
      MAX_SUPPRESSIONS="$2"
      shift 2
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "CB-CLI-01 Unknown flag: $1. Fix: run check-bash.sh --help for valid options." >&2
      exit 2
      ;;
  esac
done

if [[ "$STAGED_MODE" -eq 1 && "$NO_GIT" -eq 1 ]]; then
  echo "CB-CLI-01 --staged and --no-git are incompatible. Fix: omit one of the flags." >&2
  exit 2
fi

if [[ ! -d "$ROOT" ]]; then
  echo "CB-CLI-01 Target root does not exist: $ROOT. Fix: pass an existing directory to --root." >&2
  exit 2
fi

ROOT_ABS="$(cd "$ROOT" && pwd -P)"

FAILURES=0
SUPPRESSION_COUNT=0

fail_diag() {
  local rule="$1" loc="$2" msg="$3" fix="$4"
  printf '%s %s %s. Fix: %s\n' "$rule" "$loc" "$msg" "$fix" >&2
  FAILURES=$((FAILURES + 1))
}

advisory_note() {
  local rule="$1" loc="$2" msg="$3"
  printf '%s %s %s\n' "$rule" "$loc" "$msg"
}

IN_GIT=0
if [[ "$NO_GIT" -eq 0 ]]; then
  if ! command -v git >/dev/null 2>&1; then
    echo "CB-CLI-02 git is not installed. Fix: install git or pass --no-git." >&2
    exit 2
  fi
  if [[ "$(git -C "$ROOT_ABS" rev-parse --is-inside-work-tree 2>/dev/null || true)" == "true" ]]; then
    IN_GIT=1
  elif [[ "$STAGED_MODE" -eq 1 ]]; then
    echo "CB-CLI-02 --staged requires a git worktree. Fix: run inside a git repo or omit --staged." >&2
    exit 2
  fi
fi

# Collect default-closed submodule paths from .gitmodules
declare -a SUBMODULE_PATHS=()
if [[ -f "$ROOT_ABS/.gitmodules" ]]; then
  while IFS= read -r sub_path; do
    [[ -n "$sub_path" ]] && SUBMODULE_PATHS+=("$sub_path")
  done < <(awk -F'=' '/^[[:space:]]*path[[:space:]]*=/{gsub(/^[[:space:]]+|[[:space:]]+$/, "", $2); print $2}' "$ROOT_ABS/.gitmodules")
fi

is_excluded_path() {
  local rel="$1"
  case "$rel" in
    vendor/* | */vendor/* | third_party/* | */third_party/* | node_modules/* | */node_modules/* | .git/* | .agents/scratch/* | */.agents/scratch/*)
      return 0
      ;;
  esac
  local sub
  for sub in "${SUBMODULE_PATHS[@]}"; do
    if [[ "$rel" == "$sub" || "$rel" == "$sub/"* ]]; then
      return 0
    fi
  done
  return 1
}

# Check CB-HYG-01: tracked files under .agents/scratch/
if [[ "$IN_GIT" -eq 1 ]]; then
  while IFS= read -r scratch_file; do
    [[ -n "$scratch_file" ]] || continue
    fail_diag "CB-HYG-01" "$scratch_file" \
      "Tracked file under .agents/scratch/" \
      "remove it from git with git rm --cached '$scratch_file' and keep .agents/scratch/ in .gitignore"
  done < <(git -C "$ROOT_ABS" -c core.quotePath=false ls-files -- .agents/scratch)
fi

# Discover in-scope Bash/shell scripts
declare -a TARGET_FILES=()
if [[ "$IN_GIT" -eq 1 ]]; then
  if [[ "$STAGED_MODE" -eq 1 ]]; then
    while IFS= read -r rel; do
      [[ -n "$rel" ]] || continue
      case "$rel" in
        *.sh | *.bash) ;;
        *) continue ;;
      esac
      is_excluded_path "$rel" && continue
      [[ -f "$ROOT_ABS/$rel" && ! -L "$ROOT_ABS/$rel" ]] || continue
      TARGET_FILES+=("$rel")
    done < <(git -C "$ROOT_ABS" -c core.quotePath=false diff --cached --name-only --diff-filter=ACMR)
  else
    while IFS= read -r rel; do
      [[ -n "$rel" ]] || continue
      is_excluded_path "$rel" && continue
      [[ -f "$ROOT_ABS/$rel" && ! -L "$ROOT_ABS/$rel" ]] || continue
      TARGET_FILES+=("$rel")
    done < <(git -C "$ROOT_ABS" -c core.quotePath=false ls-files --cached --others --exclude-standard -- '*.sh' '*.bash' | LC_ALL=C sort -u)
  fi
else
  while IFS= read -r abs; do
    [[ -n "$abs" ]] || continue
    rel="${abs#"$ROOT_ABS"/}"
    is_excluded_path "$rel" && continue
    [[ -f "$abs" && ! -L "$abs" ]] || continue
    TARGET_FILES+=("$rel")
  done < <(find "$ROOT_ABS" -type f \( -name '*.sh' -o -name '*.bash' \) | LC_ALL=C sort)
fi

# Construct high-confidence secret regex without embedding raw trigger prefixes verbatim
SECRET_RE="(-----BEGIN [A-Z ]*PRIVATE KEY-----|""ghp""_[A-Za-z0-9]{20,}|""github_pat""_[A-Za-z0-9_]{20,}|""AKIA""[0-9A-Z]{16}|""sk""-[A-Za-z0-9]{24,})"

check_file() {
  local rel="$1"
  local abs="$ROOT_ABS/$rel"

  # CB-HYG-02: CRLF, trailing whitespace, missing trailing newline
  local cr_line
  cr_line="$(awk '/\r$/{print NR; exit}' "$abs")"
  if [[ -n "$cr_line" ]]; then
    fail_diag "CB-HYG-02" "${rel}:${cr_line}" \
      "CRLF line ending detected" \
      "convert '$rel' to LF line endings and enforce eol=lf in .gitattributes"
  fi

  local ws_line
  ws_line="$(awk '/[ \t]+$/{print NR; exit}' "$abs")"
  if [[ -n "$ws_line" ]]; then
    fail_diag "CB-HYG-02" "${rel}:${ws_line}" \
      "Trailing whitespace detected" \
      "strip trailing spaces/tabs on line ${ws_line} of '$rel'"
  fi

  if [[ -s "$abs" ]]; then
    local last_byte
    last_byte="$(tail -c 1 "$abs" | od -An -t u1 | tr -d '[:space:]')"
    if [[ "$last_byte" != "10" ]]; then
      fail_diag "CB-HYG-02" "$rel" \
        "Missing single trailing newline at EOF" \
        "append a trailing LF newline to '$rel'"
    fi
  fi

  # CB-SH-01: Bash syntax validation
  local syn_err
  if ! syn_err="$(bash -n "$abs" 2>&1)"; then
    syn_err="$(printf '%s' "$syn_err" | tr '\n' ' ' | sed -E 's/[[:space:]]+/ /g; s/[[:space:]]+$//')"
    fail_diag "CB-SH-01" "$rel" \
      "Bash syntax error (${syn_err})" \
      "fix the shell syntax error and verify with bash -n '$rel'"
  fi

  # CB-SH-02: Strict mode check for executable Bash scripts with a bash shebang
  local first_line=""
  IFS= read -r first_line <"$abs" || true
  if [[ "$first_line" =~ ^#!.*bash ]]; then
    if ! grep -Eq '^[[:space:]]*set[[:space:]]+-(eu|euo[[:space:]]+pipefail|uo[[:space:]]+pipefail|e[[:space:]]+-u)' "$abs" &&
      ! grep -Eq '#[[:space:]]*better-codebase:[[:space:]]*allow-no-strict[[:space:]]+--[[:space:]]+[^[:space:]]' "$abs"; then
      fail_diag "CB-SH-02" "${rel}:1" \
        "Bash script lacks strict mode (set -euo pipefail or set -uo pipefail)" \
        "add 'set -euo pipefail' (or 'set -uo pipefail' for diagnostic aggregators) near the top of '$rel'"
    fi
  fi

  # CB-SUP-01: Require inline reason on every shellcheck disable directive
  while IFS=: read -r lineno line_text; do
    [[ -n "$lineno" ]] || continue
    SUPPRESSION_COUNT=$((SUPPRESSION_COUNT + 1))
    if [[ ! "$line_text" =~ shellcheck[[:space:]]+disable=[^[:space:]#]+[[:space:]]+(--|#)[[:space:]]*[^[:space:]] ]]; then
      fail_diag "CB-SUP-01" "${rel}:${lineno}" \
        "Unjustified shellcheck suppression" \
        "fix the warning or add an inline reason ('# shellcheck disable=SCXXXX # reason') on ${rel}:${lineno}"
    fi
  done < <(grep -nE '^[[:space:]]*#[[:space:]]*shellcheck[[:space:]]+disable=' "$abs" || true)

  # CB-SEC-01: Lightweight high-confidence secret pattern guard
  while IFS=: read -r lineno _line_text; do
    [[ -n "$lineno" ]] || continue
    fail_diag "CB-SEC-01" "${rel}:${lineno}" \
      "Potential hardcoded secret or private key material" \
      "rotate the credential, load it from an environment variable or secret manager, and run gitleaks"
  done < <(grep -nE "$SECRET_RE" "$abs" || true)
}

for rel in "${TARGET_FILES[@]}"; do
  check_file "$rel"
done

if [[ -n "$MAX_SUPPRESSIONS" && "$SUPPRESSION_COUNT" -gt "$MAX_SUPPRESSIONS" ]]; then
  fail_diag "CB-SUP-02" "$ROOT" \
    "Suppression count (${SUPPRESSION_COUNT}) exceeds ratchet ceiling (${MAX_SUPPRESSIONS})" \
    "resolve legacy shellcheck suppressions until count <= ${MAX_SUPPRESSIONS}"
fi

# Optional external hooks: shfmt & shellcheck
if [[ "${#TARGET_FILES[@]}" -gt 0 ]]; then
  declare -a ABS_FILES=()
  for rel in "${TARGET_FILES[@]}"; do
    ABS_FILES+=("$ROOT_ABS/$rel")
  done

  if command -v shfmt >/dev/null 2>&1; then
    if ! shfmt -d -i 2 -ci "${ABS_FILES[@]}" >/dev/null 2>&1; then
      fail_diag "CB-FMT-01" "$ROOT" \
        "Shell formatting diff detected by shfmt" \
        "run shfmt -w -i 2 -ci on the flagged shell scripts"
    fi
  elif [[ "$REQUIRE_SHFMT" -eq 1 ]]; then
    fail_diag "CB-TOOL-01" "shfmt" \
      "Required formatter shfmt is not installed on PATH" \
      "install shfmt (e.g. via mise or your package manager) and re-run"
  else
    advisory_note "CB-ADV-01" "shfmt" "SKIPPED (not installed; pass --require-shfmt to enforce)"
  fi

  if command -v shellcheck >/dev/null 2>&1; then
    if ! shellcheck "${ABS_FILES[@]}" >&2; then
      fail_diag "CB-LINT-01" "$ROOT" \
        "shellcheck reported lint warnings or errors" \
        "resolve each reported SCXXXX diagnostic or document a justified suppression"
    fi
  elif [[ "$REQUIRE_SHELLCHECK" -eq 1 ]]; then
    fail_diag "CB-TOOL-01" "shellcheck" \
      "Required linter shellcheck is not installed on PATH" \
      "install shellcheck (e.g. via mise or your package manager) and re-run"
  else
    advisory_note "CB-ADV-01" "shellcheck" "SKIPPED (not installed; pass --require-shellcheck to enforce)"
  fi
fi

if [[ "$FAILURES" -gt 0 ]]; then
  exit 1
fi
exit 0
