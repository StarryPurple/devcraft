#!/usr/bin/env bash
# Unified verification entrypoint for StarryPurple/devcraft.
# Usage:
#   ./scripts/check-repo.sh          Run full verification suite in parallel (default)
#   ./scripts/check-repo.sh --fast   Run deterministic gates + ruff format/lint only (~2-3s)
#   ./scripts/check-repo.sh --serial Run full verification suite serially
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"

FAST_MODE=0
SERIAL_MODE=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --fast)
      FAST_MODE=1
      shift
      ;;
    --serial)
      SERIAL_MODE=1
      shift
      ;;
    -h | --help)
      sed -n '2,6p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "check-repo.sh: unknown option: $1" >&2
      exit 2
      ;;
  esac
done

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

RUFF_TARGETS=(
  sdks/python
  templates/env/minimal-resolver-example.py
  templates/collab/hooks/antigravity
  skills/codebase/codebase-perf/scripts
  skills/collab/devcraft-worker-bind/scripts
  skills/collab/relay-dispatch/scripts
  skills/collab/relay-review/scripts
  skills/research/lit-scout/scripts
  tests/interop
)

LOG_DIR="$(mktemp -d "${TMPDIR:-/tmp}/devcraft-check-repo-XXXXXX")"
trap 'rm -rf "$LOG_DIR"' EXIT

declare -a JOB_NAMES=()
declare -a JOB_PIDS=()
declare -a JOB_LOGS=()
FAILURES=0

run_job() {
  local name="$1"
  shift
  local log_file="$LOG_DIR/${#JOB_NAMES[@]}_${name}.log"
  JOB_NAMES+=("$name")
  JOB_LOGS+=("$log_file")
  if [[ "$SERIAL_MODE" -eq 1 ]]; then
    echo "==> $name"
    if ! "$@" >"$log_file" 2>&1; then
      cat "$log_file" >&2
      FAILURES=$((FAILURES + 1))
    fi
    JOB_PIDS+=("0")
  else
    "$@" >"$log_file" 2>&1 &
    JOB_PIDS+=("$!")
  fi
}

run_python_tests_parallel() {
  "$PYTHON_BIN" - "$ROOT" <<'PY'
from __future__ import annotations

import concurrent.futures
import os
import subprocess
import sys
import unittest
from pathlib import Path

root = Path(sys.argv[1]).resolve()
def discover_dir(test_dir: Path) -> list[tuple[str, str]]:
    loader = unittest.TestLoader()
    found: list[str] = []

    def walk(suite: unittest.TestSuite) -> None:
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                walk(item)
            else:
                found.append(item.id())

    sys.path.insert(0, str(test_dir))
    try:
        walk(loader.discover(start_dir=str(test_dir), top_level_dir=str(test_dir)))
    finally:
        if sys.path and sys.path[0] == str(test_dir):
            sys.path.pop(0)
    return [(tid, str(test_dir)) for tid in sorted(found)]

tasks = discover_dir(root / "tests" / "interop") + discover_dir(root / "sdks" / "python" / "tests")

def run_one(item: tuple[str, str]) -> tuple[str, int, str]:
    tid, cwd = item
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", tid],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    return tid, proc.returncode, out

workers = min(len(tasks), max(4, min(os.cpu_count() or 4, 16)))
failures = 0
with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
    for tid, rc, out in pool.map(run_one, tasks):
        if rc != 0:
            print(f"FAIL {tid} (exit {rc})\n{out}", file=sys.stderr)
            failures += 1

raise SystemExit(1 if failures else 0)
PY
}

# Fast deterministic gates + lint/format
run_job "docs-gate" ./gates/check-docs.sh --list-budgets
run_job "bash-gate" ./gates/check-bash.sh --root "$ROOT" --max-suppressions 0
run_job "shadow-versions-gate" ./gates/check-shadow-versions.sh --root "$ROOT"
if command -v ruff >/dev/null 2>&1; then
  run_job "ruff-check" ruff check "${RUFF_TARGETS[@]}"
  run_job "ruff-format" ruff format --check "${RUFF_TARGETS[@]}"
fi

if [[ "$FAST_MODE" -eq 0 ]]; then
  run_job "docs-conformance" ./gates/conformance/run.sh
  run_job "bash-conformance" ./gates/test-check-bash.sh
  run_job "shadow-versions-conformance" ./gates/test-check-shadow-versions.sh
  if [[ "$SERIAL_MODE" -eq 1 ]]; then
    run_job "sdk-tests" "$PYTHON_BIN" -m unittest discover -s sdks/python/tests -v
    run_job "interop-tests" "$PYTHON_BIN" -m unittest discover -s tests/interop -v
  else
    run_job "python-tests-parallel" run_python_tests_parallel
  fi
fi

if [[ "$SERIAL_MODE" -eq 0 ]]; then
  for i in "${!JOB_PIDS[@]}"; do
    pid="${JOB_PIDS[$i]}"
    name="${JOB_NAMES[$i]}"
    log_file="${JOB_LOGS[$i]}"
    rc=0
    wait "$pid" || rc=$?
    if [[ "$rc" -ne 0 ]]; then
      printf 'FAIL  %s (exit %d)\n' "$name" "$rc" >&2
      cat "$log_file" >&2
      FAILURES=$((FAILURES + 1))
    fi
  done
fi

if [[ "$FAILURES" -ne 0 ]]; then
  echo "CHECKS FAILED ($FAILURES job(s))" >&2
  exit 1
fi

if [[ "$FAST_MODE" -eq 1 ]]; then
  echo "FAST CHECKS PASSED"
else
  echo "ALL CHECKS PASSED"
fi
