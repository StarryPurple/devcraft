#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN="python3.11"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python3"
fi

if ! "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
  echo "error: Python 3.11+ is required (selected: $PYTHON_BIN)" >&2
  exit 1
fi

echo "==> Python lint & format check (ruff)"
ruff check reference/python/ templates/minimal-resolver-example.py
ruff format --check reference/python/ templates/minimal-resolver-example.py

echo "==> Bash syntax, lint, and format check (scripts/check-repo.sh, install.sh)"
bash -n scripts/check-repo.sh install.sh
shellcheck scripts/check-repo.sh install.sh
shfmt -i 2 -ci -d scripts/check-repo.sh install.sh

echo "==> Python conformance & 3-way coexistence suite"
"$PYTHON_BIN" -m unittest discover -s reference/python -v

echo "==> better-docs deterministic gate & advisory probes"
./scripts/check-docs.sh --probes
