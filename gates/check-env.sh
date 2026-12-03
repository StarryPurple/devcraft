#!/usr/bin/env bash
# Zero-dependency script gate for devcraft [env] contract validation.
# Works both as a direct local CLI and as a pre-commit/prek script hook
# without requiring a root pyproject.toml in devcraft.
set -euo pipefail

SCRIPT_DIR="$(CDPATH="" cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
DEVCRAFT_ROOT="$(CDPATH="" cd "$SCRIPT_DIR/.." && pwd -P)"
SDK_SRC="$DEVCRAFT_ROOT/sdks/python/src"

if [[ ! -d "$SDK_SRC/devcraft_env" ]]; then
  echo "check-env.sh: devcraft_env SDK not found at $SDK_SRC/devcraft_env" >&2
  exit 2
fi

PYTHON_BIN="${DEVCRAFT_PYTHON:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if command -v python3 >/dev/null 2>&1 && python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  elif command -v python3.11 >/dev/null 2>&1; then
    PYTHON_BIN="python3.11"
  elif command -v python3 >/dev/null 2>&1 && python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  elif command -v python3.10 >/dev/null 2>&1; then
    PYTHON_BIN="python3.10"
  else
    echo "check-env.sh: Python 3.10+ is required to run devcraft-env (set DEVCRAFT_PYTHON to override)" >&2
    exit 2
  fi
fi

if [[ $# -eq 0 ]]; then
  set -- validate-contract --repo-root .
else
  case "$1" in
    validate-contract | doctor | resolve) ;;
    *)
      set -- validate-contract "$@"
      ;;
  esac
fi

export PYTHONPATH="$SDK_SRC${PYTHONPATH:+:$PYTHONPATH}"
if "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
  exec "$PYTHON_BIN" -P -m devcraft_env "$@"
fi
exec "$PYTHON_BIN" -c 'import sys; sys.path = [p for p in sys.path if p != ""]; import devcraft_env; raise SystemExit(devcraft_env.main(sys.argv[1:]))' "$@"
