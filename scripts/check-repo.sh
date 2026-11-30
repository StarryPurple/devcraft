#!/usr/bin/env bash
# Unified verification entrypoint for StarryPurple/better-harness.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"

PYTHON_BIN="${BETTER_ENV_PYTHON:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if command -v python3 >/dev/null 2>&1 && python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  elif command -v python3.11 >/dev/null 2>&1; then
    PYTHON_BIN="python3.11"
  else
    echo "check-repo.sh: Python 3.11+ is required" >&2
    exit 1
  fi
fi

echo "==> 1. better-docs deterministic gate"
./gates/check-docs.sh --list-budgets

echo "==> 2. better-docs conformance suite"
./gates/conformance/run.sh

echo "==> 3. better-codebase Bash hygiene & conformance suite"
./gates/check-bash.sh --root "$ROOT" --max-suppressions 0
./gates/test-check-bash.sh

echo "==> 4. better-env Python SDK unit & coexistence suite"
"$PYTHON_BIN" -m unittest discover -s sdks/python/tests -v

echo "==> 5. better-harness interop & installer suite"
"$PYTHON_BIN" -m unittest discover -s tests/interop -v

if command -v ruff >/dev/null 2>&1; then
  echo "==> 6. optional Python lint & format (ruff)"
  ruff check sdks/python templates/env/minimal-resolver-example.py tests/interop
  ruff format --check sdks/python templates/env/minimal-resolver-example.py tests/interop
fi

echo "ALL CHECKS PASSED"
