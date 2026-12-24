#!/usr/bin/env bash
# Conformance fixture suite for gates/check-shadow-versions.sh (parallelized).
# Exercises unconditional rules, whole-tree sibling pairing (files & dirs),
# prefix-stripping allowlists, rename-origin exemption, allowlist tamper warnings,
# and boundary rulings (dotted semver allowed; bare v8.js blocked unless allowlisted).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
GATE="$SCRIPT_DIR/check-shadow-versions.sh"

TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT

PASS=0
FAIL=0
LAST_OUT=""
LAST_RC=0

assert_eq() {
  local name="$1" expected="$2" actual="$3" detail="${4:-}"
  if [[ "$expected" == "$actual" ]]; then
    PASS=$((PASS + 1))
  else
    printf 'FAIL [%s]: expected=%s actual=%s %s\n' "$name" "$expected" "$actual" "$detail" >&2
    FAIL=$((FAIL + 1))
  fi
}

assert_contains() {
  local name="$1" needle="$2" haystack="$3"
  if [[ "$haystack" == *"$needle"* ]]; then
    PASS=$((PASS + 1))
  else
    printf 'FAIL [%s]: output missing %q\nOutput:\n%s\n' "$name" "$needle" "$haystack" >&2
    FAIL=$((FAIL + 1))
  fi
}

new_git_fixture() {
  local dir="$TMP_ROOT/$1"
  mkdir -p "$dir"
  git -C "$dir" init -q -b main
  git -C "$dir" config user.email "test@example.com"
  git -C "$dir" config user.name "Test"
  printf '%s' "$dir"
}

touch_file() {
  local root="$1" rel="$2"
  mkdir -p "$root/$(dirname "$rel")"
  printf 'x\n' >"$root/$rel"
}

run_gate() {
  LAST_RC=0
  LAST_OUT="$("$GATE" "$@" 2>&1)" || LAST_RC=$?
}

declare -a JOB_IDS=()
declare -a JOB_PIDS=()

TOTAL_PASS=0
TOTAL_FAIL=0

_run_shadow_worker() {
  local id="$1"
  local kind="$2"
  shift 2
  PASS=0
  FAIL=0
  case "$kind" in
    test_allowed) test_allowed ;;
    test_unconditional_one) test_unconditional_one "$@" ;;
    test_pair_one) test_pair_one "$@" ;;
    test_staged_sibling) test_staged_sibling ;;
    test_rename_cleanup) test_rename_cleanup ;;
    test_allowlist_ok) test_allowlist_ok ;;
    test_allowlist_bad) test_allowlist_bad ;;
    test_nogit) test_nogit ;;
    *) return 1 ;;
  esac
  printf '%d %d\n' "$PASS" "$FAIL" >"$TMP_ROOT/_counts_${id}"
}

spawn_test() {
  local id="$1"
  shift
  JOB_IDS+=("$id")
  _run_shadow_worker "$id" "$@" >"$TMP_ROOT/_out_${id}" 2>"$TMP_ROOT/_err_${id}" &
  JOB_PIDS+=("$!")
}

test_allowed() {
  local f_allow rel
  f_allow="$(new_git_fixture allow)"
  for rel in \
    deep_copy.py \
    file_copy.sh \
    brand_new.md \
    new_user.py \
    oauth2.py \
    ipv4.py \
    ipv6.go \
    sha256.py \
    utf8.py \
    base64.py \
    h2.go \
    utils_new.py \
    tls_v1.3.md \
    ruff_v0.5_migration.md \
    backup_manager.py \
    db_backup.sh \
    url_rewrite.py \
    step1.md \
    step2.md \
    shard1.json \
    shard2.json \
    vendor/x_v2.py \
    node_modules/a/b_v1.js \
    docs/archive/legacy_v1.md; do
    touch_file "$f_allow" "$rel"
  done
  run_gate --root "$f_allow"
  assert_eq "allowed filenames and dotted semver pass" "0" "$LAST_RC" "$LAST_OUT"
}

test_unconditional_one() {
  local bad="$1" safe_name="$2" f_bad
  f_bad="$(new_git_fixture "uncond_$safe_name")"
  touch_file "$f_bad" "$bad"
  run_gate --root "$f_bad"
  assert_eq "unconditional blocks $bad" "1" "$LAST_RC" "$LAST_OUT"
  assert_contains "unconditional emits SV-NAM-01 for $bad" "SV-NAM-01" "$LAST_OUT"
}

test_pair_one() {
  local label="$1" base_rel="$2" shadow_rel="$3" f_pair
  f_pair="$(new_git_fixture "pair_$label")"
  touch_file "$f_pair" "$base_rel"
  touch_file "$f_pair" "$shadow_rel"
  run_gate --root "$f_pair"
  assert_eq "sibling pair blocks $label" "1" "$LAST_RC" "$LAST_OUT"
  assert_contains "sibling pair emits SV-NAM-02 for $label" "SV-NAM-02" "$LAST_OUT"
}

test_staged_sibling() {
  local f_staged
  f_staged="$(new_git_fixture staged_sibling)"
  touch_file "$f_staged" "utils.py"
  git -C "$f_staged" add utils.py
  git -C "$f_staged" commit -q -m "base"
  touch_file "$f_staged" "utils_new.py"
  git -C "$f_staged" add utils_new.py
  run_gate --root "$f_staged" --staged
  assert_eq "staged sibling blocks utils_new.py against HEAD utils.py" "1" "$LAST_RC" "$LAST_OUT"
  assert_contains "staged sibling emits SV-NAM-02" "SV-NAM-02" "$LAST_OUT"
}

test_rename_cleanup() {
  local f_ren
  f_ren="$(new_git_fixture rename_cleanup)"
  touch_file "$f_ren" "foo_v2.py"
  touch_file "$f_ren" "bar_old.py"
  git -C "$f_ren" add foo_v2.py bar_old.py
  git -C "$f_ren" commit -q -m "legacy commit"
  git -C "$f_ren" mv foo_v2.py foo.py
  git -C "$f_ren" rm -q bar_old.py
  run_gate --root "$f_ren" --staged
  assert_eq "staged rename cleanup exits 0" "0" "$LAST_RC" "$LAST_OUT"
  run_gate --root "$f_ren"
  assert_eq "worktree rename cleanup exits 0" "0" "$LAST_RC" "$LAST_OUT"
}

test_allowlist_ok() {
  local f_al
  f_al="$(new_git_fixture allowlist_ok)"
  mkdir -p "$f_al/.config"
  cat >"$f_al/.config/shadow-versions.allowlist" <<'EOF'
# External wire API and V8 engine adapter
api/v1/ | Public REST API v1 wire contract
v8.js | Google V8 engine integration module
EOF
  touch_file "$f_al" "api/v1/handler.py"
  touch_file "$f_al" "v8.js"
  git -C "$f_al" add .config/shadow-versions.allowlist api/v1/handler.py v8.js
  run_gate --root "$f_al" --staged
  assert_eq "allowlisted api/v1/handler.py and v8.js pass" "0" "$LAST_RC" "$LAST_OUT"
  assert_contains "modified allowlist emits SV-AUD-01 warning" "SV-AUD-01" "$LAST_OUT"

  touch_file "$f_al" "api/v1/handler_v2.py"
  git -C "$f_al" add api/v1/handler_v2.py
  run_gate --root "$f_al" --staged
  assert_eq "descendant api/v1/handler_v2.py still blocked" "1" "$LAST_RC" "$LAST_OUT"
  assert_contains "descendant emits SV-NAM-01" "SV-NAM-01" "$LAST_OUT"
}

test_allowlist_bad() {
  local f_bad_al
  f_bad_al="$(new_git_fixture allowlist_bad)"
  mkdir -p "$f_bad_al/.config"
  printf 'src/ | trying to exempt entire source tree\n' >"$f_bad_al/.config/shadow-versions.allowlist"
  run_gate --root "$f_bad_al"
  assert_eq "blanket non-version prefix exits 2" "2" "$LAST_RC" "$LAST_OUT"
  assert_contains "blanket prefix emits SV-CFG-01" "SV-CFG-01" "$LAST_OUT"

  printf 'api/v1/ |\n' >"$f_bad_al/.config/shadow-versions.allowlist"
  run_gate --root "$f_bad_al"
  assert_eq "empty reason exits 2" "2" "$LAST_RC" "$LAST_OUT"
}

test_nogit() {
  local f_nogit="$TMP_ROOT/nogit_dir"
  mkdir -p "$f_nogit"
  touch_file "$f_nogit" "mod.py"
  touch_file "$f_nogit" "mod_v2.py"
  run_gate --root "$f_nogit" --no-git
  assert_eq "no-git mode blocks mod_v2.py" "1" "$LAST_RC" "$LAST_OUT"
}

spawn_test "allowed" test_allowed
for bad in \
  foo_v2.py \
  foo_v2_test.py \
  config-v2.yaml \
  schema.v2.json \
  v2/handler.py \
  V2/readme.md \
  a/b/c_v10.py \
  foo_old.py \
  foo_bak.sh \
  foo_orig.c \
  foo_legacy.ts \
  v8.js; do
  safe_name="$(printf '%s' "$bad" | tr '/.-' '___')"
  spawn_test "uncond_${safe_name}" test_unconditional_one "$bad" "$safe_name"
done

spawn_test "pair_utils_new" test_pair_one "utils_new" "utils.py" "utils_new.py"
spawn_test "pair_train2" test_pair_one "train2" "train.py" "train2.py"
spawn_test "pair_report_final" test_pair_one "report_final" "report.md" "report_final.md"
spawn_test "pair_app_copy" test_pair_one "app_copy" "app.py" "app_copy.py"
spawn_test "pair_foo_tmp" test_pair_one "foo_tmp" "foo.py" "foo_tmp.py"
spawn_test "pair_foo_next" test_pair_one "foo_next" "foo.py" "foo_next.py"
spawn_test "pair_foo_draft" test_pair_one "foo_draft" "foo.py" "foo_draft.py"
spawn_test "pair_foo_backup" test_pair_one "foo_backup" "foo.ts" "foo_backup.ts"
spawn_test "pair_foo_rewrite" test_pair_one "foo_rewrite" "foo.py" "foo_rewrite.py"
spawn_test "pair_config_dot_new" test_pair_one "config_dot_new" "config.yaml" "config.new.yaml"
spawn_test "pair_compound_copy" test_pair_one "compound_copy" "archive.tar.gz" "archive_copy.tar.gz"
spawn_test "pair_parser_new_dir" test_pair_one "parser_new_dir" "parser/core.py" "parser_new/core.py"
spawn_test "pair_parser2_dir" test_pair_one "parser2_dir" "parser/core.py" "parser2/core.py"
spawn_test "staged_sibling" test_staged_sibling
spawn_test "rename_cleanup" test_rename_cleanup
spawn_test "allowlist_ok" test_allowlist_ok
spawn_test "allowlist_bad" test_allowlist_bad
spawn_test "nogit" test_nogit

for i in "${!JOB_PIDS[@]}"; do
  id="${JOB_IDS[$i]}"
  wait "${JOB_PIDS[$i]}" || true
  [[ -s "$TMP_ROOT/_out_${id}" ]] && cat "$TMP_ROOT/_out_${id}"
  [[ -s "$TMP_ROOT/_err_${id}" ]] && cat "$TMP_ROOT/_err_${id}" >&2
  if [[ -f "$TMP_ROOT/_counts_${id}" ]]; then
    read -r p_cnt f_cnt <"$TMP_ROOT/_counts_${id}"
    TOTAL_PASS=$((TOTAL_PASS + p_cnt))
    TOTAL_FAIL=$((TOTAL_FAIL + f_cnt))
  else
    printf 'FAIL [%s]: subshell aborted\n' "$id" >&2
    TOTAL_FAIL=$((TOTAL_FAIL + 1))
  fi
done

printf 'check-shadow-versions conformance: %d passed, %d failed\n' "$TOTAL_PASS" "$TOTAL_FAIL"
[[ "$TOTAL_FAIL" -eq 0 ]]
