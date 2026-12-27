#!/usr/bin/env python3
"""Portable Antigravity PreInvocation hook template for devcraft session & compact alignment.

Fires only on turn start (`invocationNum == 0`):
- New conversation: injects a compact devcraft alignment anchor once.
- After context compaction (`SYSTEM` `CHECKPOINT` in `transcriptPath`):
  re-injects a compact post-compact anchor on the next turn.
- All other turns, `[DEVCRAFT-RELAY-ENVELOPE]` prompts, or unwritable state:
  returns `{}` (zero token cost; fails quiet instead of repeating every turn).

Optional environment toggles:
- `DEVCRAFT_ALIGN_PERF=1`: include workload-gated script-efficiency & `perf_run.py` reminder.
"""

from __future__ import annotations

import contextlib
import errno
import json
import os
import re
import stat
import sys
import tempfile
import time
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None  # type: ignore[assignment]

RELAY_SENTINEL = "[DEVCRAFT-RELAY-ENVELOPE]"
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _perf_enabled() -> bool:
    return os.environ.get("DEVCRAFT_ALIGN_PERF", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _freshness_clause(today: date | None = None) -> str:
    d = today or date.today()
    week_ago = d - timedelta(days=7)
    return (
        f"(today {d.isoformat()}: prefer sources up to {d.strftime('%Y-%m')}, "
        f"narrowing fast-moving releases/benchmarks to {week_ago.isoformat()}..{d.isoformat()} with dated citations)"
    )


def _perf_clause() -> str:
    if not _perf_enabled():
        return ""
    return (
        " For compute-, batch-, I/O-, or GPU-heavy scripts (>15s), apply `codebase-perf`: "
        "probe free resources, identify the primary bottleneck before coding, prefer "
        "vectorization/batching/bounded concurrency (cap inner threads), and verify with "
        "`$DEVCRAFT_HOME/skills/codebase/codebase-perf/scripts/perf_run.py` (keep trivial scripts simple)."
    )


def _startup_anchor(today: date | None = None) -> str:
    return (
        "Follow devcraft posture: lead with the direct answer, separate executed facts from hypotheses, "
        "keep passing plumbing silent, surface decision seams and falsified hypotheses with bounds, "
        "build directly toward the full target (VoI-gate extra demos/spikes/pilots only; keep required preflight/smoke checks, Frontier staging, and frozen stubs), "
        "keep decision-bearing caveats adjacent and group remaining cross-cutting limitations at reply end, "
        "check the 5 parallel conditions before committing linear step lists or serial cross-repo batches, "
        f"ground technical design via web search {_freshness_clause(today)}, "
        "run cold heterogeneous `relay-council`/`relay-review` on high-impact architecture or protocol design, "
        "and keep repository hard contracts authoritative."
        f"{_perf_clause()} "
        "Read `${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}/protocols/communication/"
        "{expression-invariants,human-reporting}.md` on demand."
    )


def _post_compact_anchor(today: date | None = None) -> str:
    return (
        "[devcraft compact re-anchor] Context was just compacted. Re-align with devcraft invariants: "
        "direct answer first, facts vs. hypotheses separated, exception-only reporting, "
        "direct-to-full default (VoI-gate extra demos/spikes/pilots only; keep preflight/smoke checks and Frontier staging), "
        "tiered caveats (decision-bearing adjacent, remaining macro limits at reply end), "
        "parallel-before-linear 5-condition check, "
        f"system-date-anchored web grounding {_freshness_clause(today)}, "
        "and cold heterogeneous review for high-impact design."
        f"{_perf_clause()}"
    )


def _latest_compaction_marker(transcript_path: str) -> int:
    """Return the monotonic 1-based JSONL line number of the latest completed SYSTEM CHECKPOINT, or 0."""
    if not transcript_path:
        return 0
    path = Path(transcript_path)
    try:
        if path.is_symlink() or not path.is_file():
            return 0
    except OSError:
        return 0

    latest_line = 0
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line_no, raw in enumerate(fh, 1):
                if '"CHECKPOINT"' not in raw:
                    continue
                try:
                    entry = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                if (
                    entry.get("type") == "CHECKPOINT"
                    and entry.get("source") == "SYSTEM"
                    and entry.get("status") == "DONE"
                ):
                    latest_line = line_no
    except OSError:
        return 0
    return latest_line


def _candidate_state_paths(payload: dict[str, Any]) -> list[Path]:
    conv_id = str(payload.get("conversationId") or "default").strip()
    if not SAFE_ID_RE.fullmatch(conv_id):
        conv_id = re.sub(r"[^A-Za-z0-9._-]+", "_", conv_id)[:64] or "default"

    candidates: list[Path] = []
    artifact_dir = str(payload.get("artifactDirectoryPath") or "").strip()
    if artifact_dir:
        candidates.append(
            Path(artifact_dir) / "scratch" / ".devcraft_align_hook_state.json"
        )

    uid = os.getuid() if hasattr(os, "getuid") else 0
    tmp_root = Path(os.path.realpath(tempfile.gettempdir()))
    candidates.append(tmp_root / f"devcraft-align-hook-{uid}" / f"{conv_id}.json")
    return candidates


def _open_nofollow_dir(parent: Path) -> int:
    abs_parent = Path(os.path.abspath(str(parent)))
    o_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    cur_fd = os.open(
        abs_parent.anchor or "/", os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    )
    try:
        for part in abs_parent.parts[1:]:
            try:
                next_fd = os.open(part, o_flags, dir_fd=cur_fd)
            except FileNotFoundError:
                os.mkdir(part, 0o700, dir_fd=cur_fd)
                next_fd = os.open(part, o_flags, dir_fd=cur_fd)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise OSError(f"symlinked directory component: {part}") from exc
                raise
            os.close(cur_fd)
            cur_fd = next_fd
        return cur_fd
    except Exception:
        os.close(cur_fd)
        raise


@contextlib.contextmanager
def _locked_state_dir(state_path: Path) -> Iterator[int]:
    """Open state parent directory without following symlinks and acquire an exclusive lock."""
    dir_fd = _open_nofollow_dir(state_path.parent)
    lock_fd: int | None = None
    try:
        lock_name = f"{state_path.name}.lock"
        lock_fd = os.open(
            lock_name,
            os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0),
            0o600,
            dir_fd=dir_fd,
        )
        if fcntl is not None:
            fcntl.flock(lock_fd, fcntl.LOCK_EX)
        yield dir_fd
    finally:
        if lock_fd is not None:
            if fcntl is not None:
                try:
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
                except OSError:
                    pass
            os.close(lock_fd)
        os.close(dir_fd)


def _load_state_at(dir_fd: int, filename: str) -> dict[str, Any]:
    default = {"initialized": False, "last_checkpoint_line": 0}
    try:
        fd = os.open(
            filename, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0), dir_fd=dir_fd
        )
    except OSError:
        return default
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return default
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            return default
        return {
            "initialized": bool(data.get("initialized", False)),
            "last_checkpoint_line": int(data.get("last_checkpoint_line", 0)),
        }
    except (OSError, ValueError, TypeError):
        return default


def _save_state_at(dir_fd: int, filename: str, state: dict[str, Any]) -> bool:
    encoded = json.dumps(state).encode("utf-8")
    tmp_name: str | None = None
    try:
        try:
            st = os.lstat(filename, dir_fd=dir_fd)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
                return False
        except FileNotFoundError:
            pass

        pid = os.getpid()
        for attempt in range(16):
            candidate = f".devcraft_state.{pid}.{time.monotonic_ns()}.{attempt}.tmp"
            try:
                tmp_fd = os.open(
                    candidate,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                    dir_fd=dir_fd,
                )
                tmp_name = candidate
                break
            except FileExistsError:
                continue
        else:
            return False

        with os.fdopen(tmp_fd, "wb") as fh:
            fh.write(encoded)
            fh.flush()
        os.replace(tmp_name, filename, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
        tmp_name = None
        return True
    except OSError:
        return False
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name, dir_fd=dir_fd)
            except OSError:
                pass


def handle_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a PreInvocation payload and return a strict PreInvocationHookResult dict."""
    if payload.get("invocationNum", 0) != 0:
        return {}

    last_input = payload.get("lastUserInput")
    if isinstance(last_input, str) and last_input.lstrip().startswith(RELAY_SENTINEL):
        return {}

    latest_cp = _latest_compaction_marker(str(payload.get("transcriptPath") or ""))

    for state_path in _candidate_state_paths(payload):
        try:
            with _locked_state_dir(state_path) as dir_fd:
                state = _load_state_at(dir_fd, state_path.name)
                if latest_cp > state["last_checkpoint_line"]:
                    new_state = {
                        "initialized": True,
                        "last_checkpoint_line": latest_cp,
                    }
                    if not _save_state_at(dir_fd, state_path.name, new_state):
                        continue
                    return {
                        "injectSteps": [
                            {
                                "systemMessage": {
                                    "systemMessage": _post_compact_anchor(),
                                }
                            }
                        ]
                    }
                if not state["initialized"]:
                    new_state = {
                        "initialized": True,
                        "last_checkpoint_line": latest_cp,
                    }
                    if not _save_state_at(dir_fd, state_path.name, new_state):
                        continue
                    return {
                        "injectSteps": [
                            {
                                "systemMessage": {
                                    "systemMessage": _startup_anchor(),
                                }
                            }
                        ]
                    }
                return {}
        except OSError:
            continue

    # Fail quiet if no writable state directory exists so we never re-inject every turn.
    return {}


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        result = handle_payload(payload)
    except Exception:
        result = {}
    sys.stdout.write(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
