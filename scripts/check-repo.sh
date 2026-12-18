#!/usr/bin/env bash
# Unified verification entrypoint for StarryPurple/devcraft.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"

PYTHON_BIN="${DEVCRAFT_PYTHON:-}"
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
export DEVCRAFT_PYTHON="$PYTHON_BIN"

echo "==> 1. devcraft docs deterministic gate"
./gates/check-docs.sh --list-budgets

echo "==> 2. devcraft docs conformance suite"
./gates/conformance/run.sh

echo "==> 3. devcraft codebase Bash & shadow-version hygiene suites"
./gates/check-bash.sh --root "$ROOT" --max-suppressions 0
./gates/test-check-bash.sh
./gates/check-shadow-versions.sh --root "$ROOT"
./gates/test-check-shadow-versions.sh

echo "==> 4. devcraft-env Python SDK unit & coexistence suite"
"$PYTHON_BIN" -m unittest discover -s sdks/python/tests -v

echo "==> 5. devcraft interop, installer & worker-bind suite"
"$PYTHON_BIN" -m unittest discover -s tests/interop -v

if command -v ruff >/dev/null 2>&1; then
  echo "==> 6. optional Python lint & format (ruff)"
  ruff check sdks/python templates/env/minimal-resolver-example.py skills/collab/devcraft-worker-bind/scripts skills/collab/relay-dispatch/scripts skills/collab/relay-review/scripts skills/research/lit-scout/scripts tests/interop
  ruff format --check sdks/python templates/env/minimal-resolver-example.py skills/collab/devcraft-worker-bind/scripts skills/collab/relay-dispatch/scripts skills/collab/relay-review/scripts skills/research/lit-scout/scripts tests/interop
fi

echo "ALL CHECKS PASSED"
