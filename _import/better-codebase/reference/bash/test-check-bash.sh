#!/usr/bin/env bash
# Conformance test suite for reference/bash/check-bash.sh.
# Creates isolated temp repositories to verify positive and negative fixtures for every rule.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd -P)"
GATE="$SCRIPT_DIR/check-bash.sh"

TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT

PASS=0
FAIL=0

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

SC_PREFIX="# shellcheck ""disable="

# 1. Valid clean fixture passes (exit 0)
f1="$(new_git_fixture valid)"
cat >"$f1/ok.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
${SC_PREFIX}SC2034 # intentionally exported for caller
EXAMPLE_VAR="ok"
printf '%s\n' "\$EXAMPLE_VAR"
EOF
out="$("$GATE" --root "$f1" 2>&1)"
rc=$?
assert_eq "valid fixture exits 0" "0" "$rc" "$out"

# 2. CB-HYG-01: tracked .agents/scratch/ file fails
f2="$(new_git_fixture tracked-scratch)"
mkdir -p "$f2/.agents/scratch"
printf 'temp\n' >"$f2/.agents/scratch/dump.txt"
git -C "$f2" add -f .agents/scratch/dump.txt
out="$("$GATE" --root "$f2" 2>&1)"
rc=$?
assert_eq "tracked scratch exits 1" "1" "$rc" "$out"
assert_contains "tracked scratch emits CB-HYG-01" "CB-HYG-01" "$out"

# 3. CB-HYG-02: trailing whitespace, CRLF, missing EOF newline fail
f3="$(new_git_fixture hygiene)"
printf '#!/usr/bin/env bash\nset -euo pipefail\necho hi   \n' >"$f3/ws.sh"
printf '#!/usr/bin/env bash\r\nset -euo pipefail\r\n' >"$f3/crlf.sh"
printf '#!/usr/bin/env bash\nset -euo pipefail' >"$f3/noeof.sh"
out="$("$GATE" --root "$f3" 2>&1)"
rc=$?
assert_eq "hygiene violations exit 1" "1" "$rc" "$out"
assert_contains "hygiene emits CB-HYG-02" "CB-HYG-02" "$out"
assert_contains "hygiene mentions CRLF" "CRLF" "$out"
assert_contains "hygiene mentions Trailing whitespace" "Trailing whitespace" "$out"
assert_contains "hygiene mentions Missing single trailing newline" "Missing single trailing newline" "$out"

# 4. CB-SH-01: syntax error fails
f4="$(new_git_fixture syntax)"
cat >"$f4/broken.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
if [[ 1 -eq 1 ]]; then
  echo "missing fi"
EOF
out="$("$GATE" --root "$f4" 2>&1)"
rc=$?
assert_eq "syntax error exits 1" "1" "$rc" "$out"
assert_contains "syntax error emits CB-SH-01" "CB-SH-01" "$out"

# 5. CB-SH-02: missing strict mode fails unless explicitly exempted
f5="$(new_git_fixture strict-mode)"
cat >"$f5/loose.sh" <<'EOF'
#!/usr/bin/env bash
echo "no strict mode"
EOF
out="$("$GATE" --root "$f5" 2>&1)"
rc=$?
assert_eq "missing strict mode exits 1" "1" "$rc" "$out"
assert_contains "missing strict mode emits CB-SH-02" "CB-SH-02" "$out"

cat >"$f5/loose.sh" <<'EOF'
#!/usr/bin/env bash
# better-codebase: allow-no-strict -- legacy interactive wrapper
echo "exempted"
EOF
out="$("$GATE" --root "$f5" 2>&1)"
rc=$?
assert_eq "exempted strict mode exits 0" "0" "$rc" "$out"

# 6. CB-SUP-01 & CB-SUP-02: unjustified suppression and ratchet ceiling
f6="$(new_git_fixture suppressions)"
cat >"$f6/bad-sup.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
${SC_PREFIX}SC2034
UNUSED="x"
EOF
out="$("$GATE" --root "$f6" 2>&1)"
rc=$?
assert_eq "unjustified suppression exits 1" "1" "$rc" "$out"
assert_contains "unjustified suppression emits CB-SUP-01" "CB-SUP-01" "$out"

cat >"$f6/bad-sup.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
${SC_PREFIX}SC2034 # used by sourced caller
UNUSED="x"
EOF
out="$("$GATE" --root "$f6" --max-suppressions 0 2>&1)"
rc=$?
assert_eq "ratchet ceiling exceeded exits 1" "1" "$rc" "$out"
assert_contains "ratchet ceiling emits CB-SUP-02" "CB-SUP-02" "$out"

out="$("$GATE" --root "$f6" --max-suppressions 1 2>&1)"
rc=$?
assert_eq "within ratchet ceiling exits 0" "0" "$rc" "$out"

# 7. CB-SEC-01: hardcoded secret pattern fails
f7="$(new_git_fixture secret)"
FAKE_TOKEN="ghp""_1234567890abcdefghij1234567890"
cat >"$f7/leak.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
TOKEN="${FAKE_TOKEN}"
echo "\$TOKEN"
EOF
out="$("$GATE" --root "$f7" 2>&1)"
rc=$?
assert_eq "secret leak exits 1" "1" "$rc" "$out"
assert_contains "secret leak emits CB-SEC-01" "CB-SEC-01" "$out"

# 8. Excluded vendor/ and submodule paths are skipped
f8="$(new_git_fixture exclusions)"
mkdir -p "$f8/vendor" "$f8/submod"
printf '#!/usr/bin/env bash\nif [[ 1 ]]; then\n' >"$f8/vendor/bad.sh"
printf '#!/usr/bin/env bash\nif [[ 1 ]]; then\n' >"$f8/submod/bad.sh"
cat >"$f8/.gitmodules" <<'EOF'
[submodule "submod"]
  path = submod
  url = https://example.com/submod.git
EOF
out="$("$GATE" --root "$f8" 2>&1)"
rc=$?
assert_eq "excluded vendor and submodule paths exit 0" "0" "$rc" "$out"

# 9. --staged checks only staged files; --no-git works outside git
f9="$(new_git_fixture staged)"
cat >"$f9/good.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
echo "good"
EOF
cat >"$f9/unstaged-bad.sh" <<'EOF'
#!/usr/bin/env bash
echo "missing strict"
EOF
git -C "$f9" add good.sh
out="$("$GATE" --root "$f9" --staged 2>&1)"
rc=$?
assert_eq "--staged ignores unstaged broken file" "0" "$rc" "$out"

f10="$TMP_ROOT/nogit"
mkdir -p "$f10"
cat >"$f10/ok.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
echo "ok"
EOF
out="$("$GATE" --root "$f10" --no-git 2>&1)"
rc=$?
assert_eq "--no-git passes outside git" "0" "$rc" "$out"

# 10. Incompatible flags exit 2
out="$("$GATE" --staged --no-git 2>&1)"
rc=$?
assert_eq "--staged --no-git exits 2" "2" "$rc" "$out"

# 11. Self-dogfooding: better-codebase repo itself passes with 0 suppressions
out="$("$GATE" --root "$REPO_ROOT" --max-suppressions 0 2>&1)"
rc=$?
assert_eq "better-codebase self-check exits 0" "0" "$rc" "$out"

printf 'Conformance summary: %d passed, %d failed\n' "$PASS" "$FAIL"
if [[ "$FAIL" -gt 0 ]]; then
  exit 1
fi
exit 0
