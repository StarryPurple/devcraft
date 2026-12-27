#!/usr/bin/env python3
"""Zero-dependency preventive sandbox helper for dynamic adversarial review (`relay-review`).

Enforces `REPO_RO + PRIVATE_SCRATCH` via Linux Bubblewrap (`bwrap`):
- Keeps the target repository (and linked-worktree Git common-dir) strictly read-only
  while `exec` preserves `cwd == <repo>` and zero-copy dirty-tree visibility.
- Isolates incidental caches, temp files, and exploratory PoC scripts inside a private
  ephemeral scratch directory that is cleaned up automatically on exit.
- Separates authenticated reviewer runner launch (`launch`) from network-isolated,
  env-sanitized test execution (`exec`), honoring `worker.toml` `schema_version = 1`
  and `[human.autonomy].read_and_test` fail-closed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

try:
    import tomllib  # type: ignore[import-not-found]
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    import tomli as tomllib  # type: ignore[import-not-found]

SAFE_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
SAFE_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
NO_PROXY_TOKEN_RE = re.compile(r"^[A-Za-z0-9._:/-]+$")
ALLOWED_ENV_WRAPPERS = frozenset({"env", "/usr/bin/env"})
PROXY_URL_KEYS = frozenset(
    {
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
    }
)
NO_PROXY_KEYS = frozenset({"no_proxy", "NO_PROXY"})
ALLOWED_PROXY_SCHEMES = frozenset({"http", "https", "socks5", "socks5h"})
ALLOWED_CODEX_REASONING_EFFORTS = frozenset(
    {"minimal", "low", "medium", "high", "xhigh", "max"}
)
ALLOWED_CODEX_SERVICE_TIERS = frozenset({"default", "fast", "flex", "priority"})
ALLOWED_CODEX_READ_ONLY_FLAGS_NO_VAL = frozenset({"--ephemeral", "--json", "--search"})
ALLOWED_CODEX_READ_ONLY_FLAGS_WITH_VAL = frozenset({"-s", "--sandbox"})
DEFAULT_SAFE_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
CODEX_SHARED_WRITABLE_ROOTS = (Path("/tmp"), Path("/var/tmp"))
DEFAULT_REVIEW_TIMEOUTS = {"dsh": 600, "codex": 900}
PREFLIGHT_DIFF_BUDGETS = {"dsh": (1800, 2000), "codex": (2500, 3000)}
EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def resolve_default_review_timeout(adapter_kind: str) -> int:
    return DEFAULT_REVIEW_TIMEOUTS.get(adapter_kind, 600)


def _inspect_file_lines_and_binary(path: Path) -> tuple[int, bool]:
    """Return (line_count, is_binary) safely without following symlinks."""
    try:
        if path.is_symlink() or not path.is_file():
            return 0, False
        raw = path.read_bytes()
        if b"\x00" in raw[:8192]:
            return 0, True
        return len(raw.splitlines()), False
    except OSError:
        return 0, False


def _parse_numstat_z(raw: bytes) -> tuple[set[str], int, int, int]:
    """Parse `git diff --numstat -z -M` NUL records accurately including renames."""
    tokens = raw.split(b"\x00")
    touched: set[str] = set()
    lines_added = 0
    lines_deleted = 0
    binary_files = 0
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if not entry:
            continue
        parts = entry.split(b"\t", 2)
        if len(parts) != 3:
            continue
        add_b, del_b, path_b = parts
        if path_b == b"":
            # Rename record in -z mode: `add\tdel\t\0old_path\0new_path\0`
            if i + 1 >= len(tokens):
                break
            _old_path = tokens[i].decode("utf-8", errors="surrogateescape")
            new_path = tokens[i + 1].decode("utf-8", errors="surrogateescape")
            i += 2
            rel = new_path
        else:
            rel = path_b.decode("utf-8", errors="surrogateescape")
        touched.add(rel)
        if add_b == b"-" or del_b == b"-":
            binary_files += 1
        else:
            try:
                lines_added += int(add_b)
                lines_deleted += int(del_b)
            except ValueError:
                pass
    return touched, lines_added, lines_deleted, binary_files


def estimate_review_scope(
    repo: Path,
    *,
    base_ref: str | None = None,
    paths: list[str] | None = None,
    adapter_kind: str = "dsh",
    verify_seconds: int = 0,
) -> dict[str, Any]:
    """Deterministically estimate diff volume, read surface, and headroom before launching a cold reviewer."""
    if verify_seconds < 0:
        raise ValueError("--verify-seconds must be >= 0")
    repo_real = repo.resolve()
    in_git = subprocess.run(
        ["git", "-C", str(repo_real), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        check=False,
    )
    if in_git.returncode != 0 or in_git.stdout.strip() != "true":
        raise ValueError(f"preflight requires a Git worktree: {repo_real}")

    if base_ref:
        ref_check = subprocess.run(
            [
                "git",
                "-C",
                str(repo_real),
                "rev-parse",
                "--verify",
                f"{base_ref}^{{tree}}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if ref_check.returncode != 0:
            raise ValueError(f"invalid --base-ref {base_ref!r} in {repo_real}")
        diff_base = base_ref
    else:
        has_head = (
            subprocess.run(
                ["git", "-C", str(repo_real), "rev-parse", "--verify", "HEAD"],
                capture_output=True,
                check=False,
            ).returncode
            == 0
        )
        diff_base = "HEAD" if has_head else EMPTY_TREE_SHA

    numstat_cmd = [
        "git",
        "-C",
        str(repo_real),
        "diff",
        "--numstat",
        "-z",
        "-M",
        diff_base,
    ]
    if paths:
        numstat_cmd.append("--")
        numstat_cmd.extend(paths)
    proc = subprocess.run(numstat_cmd, capture_output=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git diff --numstat failed: {err}")

    touched_files, lines_added, lines_deleted, binary_files = _parse_numstat_z(
        proc.stdout
    )

    untracked_cmd = [
        "git",
        "-C",
        str(repo_real),
        "ls-files",
        "--others",
        "--exclude-standard",
        "-z",
    ]
    if paths:
        untracked_cmd.append("--")
        untracked_cmd.extend(paths)
    u_proc = subprocess.run(untracked_cmd, capture_output=True, check=False)
    if u_proc.returncode != 0:
        err = (u_proc.stderr or b"").decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git ls-files failed: {err}")
    if u_proc.stdout:
        for raw_rel in u_proc.stdout.split(b"\x00"):
            if not raw_rel:
                continue
            rel = raw_rel.decode("utf-8", errors="surrogateescape")
            touched_files.add(rel)
            u_lines, u_bin = _inspect_file_lines_and_binary(repo_real / rel)
            if u_bin:
                binary_files += 1
            else:
                lines_added += u_lines

    diff_lines = lines_added + lines_deleted
    read_surface_lines = sum(
        _inspect_file_lines_and_binary(repo_real / rel)[0]
        for rel in sorted(touched_files)
    )

    recommended_timeout_s = resolve_default_review_timeout(adapter_kind)
    warn_cap, reassess_cap = PREFLIGHT_DIFF_BUDGETS.get(adapter_kind, (1800, 2000))
    warnings: list[str] = []
    if diff_lines > reassess_cap:
        warnings.append(
            f"diff_lines ({diff_lines}) exceeds {adapter_kind} reassessment threshold ({reassess_cap}); "
            "partition along invariant clusters / call paths rather than raw file counts"
        )
    elif diff_lines > warn_cap:
        warnings.append(
            f"diff_lines ({diff_lines}) is near {adapter_kind} ceiling ({reassess_cap}); "
            "compress invariant-dense core kernels to 800-1200 lines or route to a high-precision verifier"
        )
    if read_surface_lines > reassess_cap * 4:
        warnings.append(
            f"read_surface_lines ({read_surface_lines}) is high; keep Target Scope narrow to avoid timeout"
        )
    remaining_after_verify = recommended_timeout_s - verify_seconds
    if verify_seconds > 0 and remaining_after_verify < int(
        recommended_timeout_s * 0.25
    ):
        warnings.append(
            f"verify_seconds ({verify_seconds}s) leaves <25% headroom within {recommended_timeout_s}s timeout; "
            "narrow verification commands or raise --timeout"
        )

    return {
        "repo": str(repo_real),
        "adapter": adapter_kind,
        "base_ref": diff_base,
        "files_touched": len(touched_files),
        "binary_files": binary_files,
        "lines_added": lines_added,
        "lines_deleted": lines_deleted,
        "diff_lines": diff_lines,
        "read_surface_lines": read_surface_lines,
        "verify_seconds": verify_seconds,
        "recommended_timeout_s": recommended_timeout_s,
        "budget_warn_lines": warn_cap,
        "budget_reassess_lines": reassess_cap,
        "split_recommended": bool(warnings),
        "warnings": warnings,
    }


def _read_tail_text(path: Path, max_chars: int) -> str:
    try:
        if not path.is_file():
            return ""
        text = path.read_text(encoding="utf-8", errors="replace")
        return text[-max_chars:]
    except OSError:
        return ""


def _open_excl_private(path: Path) -> Any:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    return os.fdopen(fd, "wb")


def _publish_file_atomic(src_path: Path, dst_path: Path) -> int:
    """Atomically publish regular file `src_path` to `dst_path` using pinned dirfd + O_CREAT|O_EXCL."""
    if not src_path.is_file() or src_path.is_symlink():
        raise OSError(f"staged output is not a regular file: {src_path}")
    data = src_path.read_bytes()
    dst_path.parent.mkdir(parents=True, exist_ok=True)

    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        if dst_path.is_symlink() or dst_path.is_dir():
            raise OSError(f"refusing to overwrite unsafe destination: {dst_path}")
        dst_path.write_bytes(data)
        return len(data)

    o_dir = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW
    dir_fd = os.open(dst_path.parent, o_dir)
    tmp_name: str | None = None
    try:
        try:
            st = os.lstat(dst_path.name, dir_fd=dir_fd)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
                raise OSError(
                    f"refusing to overwrite symlink or non-regular destination: {dst_path}"
                )
        except FileNotFoundError:
            pass

        pid = os.getpid()
        for attempt in range(32):
            candidate = f".devcraft_pub.{pid}.{time.monotonic_ns()}.{attempt}.tmp"
            try:
                tmp_fd = os.open(
                    candidate,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600,
                    dir_fd=dir_fd,
                )
                tmp_name = candidate
                break
            except FileExistsError:
                continue
        else:
            raise OSError(f"failed creating staging temp file in {dst_path.parent}")

        try:
            with os.fdopen(tmp_fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            try:
                st_final = os.lstat(dst_path.name, dir_fd=dir_fd)
                if stat.S_ISLNK(st_final.st_mode) or not stat.S_ISREG(st_final.st_mode):
                    raise OSError(
                        f"refusing to overwrite symlink or non-regular destination: {dst_path}"
                    )
            except FileNotFoundError:
                pass
            os.replace(tmp_name, dst_path.name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            tmp_name = None
            return len(data)
        finally:
            if tmp_name is not None:
                try:
                    os.unlink(tmp_name, dir_fd=dir_fd)
                except OSError:
                    pass
    finally:
        os.close(dir_fd)


def _group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _terminate_process_group(proc: subprocess.Popen[Any], pgid: int) -> None:
    """Terminate the entire child process group (even if leader exited), escalating to SIGKILL."""
    if os.name == "posix":
        try:
            os.killpg(pgid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except OSError:
            if proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if proc.poll() is not None and not _group_alive(pgid):
                break
            try:
                proc.wait(timeout=0.05)
            except subprocess.TimeoutExpired:
                pass
            if proc.poll() is not None and not _group_alive(pgid):
                break

        if proc.poll() is None or _group_alive(pgid):
            try:
                os.killpg(pgid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except OSError:
                if proc.poll() is None:
                    try:
                        proc.kill()
                    except OSError:
                        pass
            kill_deadline = time.monotonic() + 2.0
            while time.monotonic() < kill_deadline and _group_alive(pgid):
                if proc.poll() is None:
                    try:
                        proc.wait(timeout=0.05)
                    except subprocess.TimeoutExpired:
                        pass
                else:
                    time.sleep(0.05)
        if proc.poll() is None:
            proc.wait()
        return

    if proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def _run_streaming_with_timeout(
    exec_cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout_s: int,
    stdout_path: Path,
    stderr_path: Path,
) -> tuple[int | None, bool, bool, float]:
    """Stream child stdout/stderr to private exclusive files, handling timeout and wrapper SIGTERM."""
    start_ns = time.monotonic_ns()
    cancelled = False
    proc: subprocess.Popen[Any] | None = None
    pgid: int | None = None
    prev_sigterm: Any = None
    prev_sigint: Any = None

    def _on_cancel(_signum: int, _frame: Any) -> None:
        nonlocal cancelled
        cancelled = True
        if pgid is not None and os.name == "posix":
            try:
                os.killpg(pgid, signal.SIGTERM)
            except OSError:
                pass

    with (
        _open_excl_private(stdout_path) as out_fh,
        _open_excl_private(stderr_path) as err_fh,
    ):
        try:
            if hasattr(signal, "SIGTERM"):
                prev_sigterm = signal.signal(signal.SIGTERM, _on_cancel)
            if hasattr(signal, "SIGINT"):
                prev_sigint = signal.signal(signal.SIGINT, _on_cancel)

            proc = subprocess.Popen(
                exec_cmd,
                cwd=cwd,
                env=env,
                stdout=out_fh,
                stderr=err_fh,
                start_new_session=(os.name == "posix"),
            )
            pgid = proc.pid
            deadline = time.monotonic() + timeout_s
            while True:
                if cancelled:
                    _terminate_process_group(proc, pgid)
                    elapsed_s = round(
                        max(0.0, (time.monotonic_ns() - start_ns) / 1e9), 3
                    )
                    return None, False, True, elapsed_s
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    _terminate_process_group(proc, pgid)
                    elapsed_s = round(
                        max(0.0, (time.monotonic_ns() - start_ns) / 1e9), 3
                    )
                    return None, True, False, elapsed_s
                try:
                    rc = proc.wait(timeout=min(0.25, remaining))
                    if cancelled:
                        _terminate_process_group(proc, pgid)
                        elapsed_s = round(
                            max(0.0, (time.monotonic_ns() - start_ns) / 1e9), 3
                        )
                        return None, False, True, elapsed_s
                    if os.name == "posix" and _group_alive(pgid):
                        _terminate_process_group(proc, pgid)
                    elapsed_s = round(
                        max(0.0, (time.monotonic_ns() - start_ns) / 1e9), 3
                    )
                    return rc, False, False, elapsed_s
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            if proc is not None and pgid is not None:
                _terminate_process_group(proc, pgid)
            raise
        finally:
            if prev_sigterm is not None:
                signal.signal(signal.SIGTERM, prev_sigterm)
            if prev_sigint is not None:
                signal.signal(signal.SIGINT, prev_sigint)


def default_worker_toml() -> Path:
    cfg_root = os.environ.get("DEVCRAFT_CONFIG")
    if cfg_root:
        return Path(cfg_root).expanduser() / "worker.toml"
    return Path.home() / ".config" / "devcraft" / "worker.toml"


def load_worker_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ValueError(f"worker.toml not found at {path}")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    schema_ver = data.get("schema_version")
    if type(schema_ver) is not int or schema_ver != 1:
        raise ValueError("worker.toml schema_version must be integer 1")
    if data.get("status") != "configured":
        raise ValueError(
            f"worker.toml status must be 'configured', got {data.get('status')!r}"
        )
    return data


def check_test_autonomy(
    config_path: Path,
    *,
    allow_test_flag: bool,
    require_configured: bool = False,
) -> tuple[dict[str, Any] | None, str]:
    """Enforce `[human.autonomy].read_and_test` fail-closed.

    When `worker.toml` is missing and `require_configured` is False (standalone `exec`),
    default to requiring explicit `--allow-test`.
    """
    if not config_path.is_file():
        if require_configured:
            raise ValueError(f"worker.toml not found at {config_path}")
        if not allow_test_flag:
            raise PermissionError(
                f"worker.toml not found at {config_path}; pass --allow-test to authorize sandboxed test execution"
            )
        return None, "missing-config-override"

    cfg = load_worker_config(config_path)
    autonomy = cfg.get("human", {}).get("autonomy", {})
    policy = autonomy.get("read_and_test", "confirm")
    if policy not in ("auto", "confirm"):
        raise ValueError(f"invalid human.autonomy.read_and_test value: {policy!r}")
    if policy != "auto" and not allow_test_flag:
        raise PermissionError(
            "worker.toml sets human.autonomy.read_and_test='confirm'; "
            "pass --allow-test after human approval"
        )
    return cfg, policy


def _is_same_or_nested(a: Path, b: Path) -> bool:
    return a == b or a in b.parents or b in a.parents


def resolve_git_common_dir(repo: Path) -> Path | None:
    """Return resolved git common-dir if `repo` is inside a git worktree."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    if proc.returncode != 0:
        return None
    raw = proc.stdout.strip()
    if not raw:
        return None
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = repo / candidate
    return candidate.resolve()


def _fingerprint_non_git_tree(root: Path) -> str:
    """Deterministic metadata digest for non-git repositories to detect concurrent drift."""
    hasher = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        filenames.sort()
        rel_dir = os.path.relpath(dirpath, root)
        hasher.update(f"D:{rel_dir}\0".encode("utf-8", errors="surrogateescape"))
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            st = os.lstat(full)
            hasher.update(
                f"F:{rel}:{st.st_mode}:{st.st_size}:{st.st_mtime_ns}\0".encode(
                    "utf-8", errors="surrogateescape"
                )
            )
    return hasher.hexdigest()


def capture_repo_snapshot(repo: Path) -> dict[str, Any]:
    """Capture repository state fingerprint (git HEAD/status + diff, or non-git tree digest)."""
    try:
        head = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        status = subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "status",
                "--porcelain=v1",
                "-z",
                "--untracked-files=all",
            ],
            capture_output=True,
            check=False,
        )
        diff = subprocess.run(
            ["git", "-C", str(repo), "diff", "--no-ext-diff", "--no-textconv", "HEAD"],
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return {"is_git": False, "tree_sha256": _fingerprint_non_git_tree(repo)}
    if head.returncode != 0 or status.returncode != 0 or diff.returncode != 0:
        return {"is_git": False, "tree_sha256": _fingerprint_non_git_tree(repo)}
    return {
        "is_git": True,
        "head": head.stdout.strip(),
        "status_sha256": hashlib.sha256(status.stdout).hexdigest(),
        "diff_sha256": hashlib.sha256(diff.stdout).hexdigest(),
    }


def validate_disjoint_paths(
    repo: Path,
    scratch: Path,
    git_common_dir: Path | None,
    ro_caches: tuple[Path, ...] = (),
) -> tuple[Path, Path, Path | None, tuple[Path, ...]]:
    """Resolve and verify that writable scratch never overlaps repo, git metadata, or ro-caches.

    Safe to call BEFORE `scratch` exists on disk (uses `resolve(strict=False)`).
    """
    if not repo.is_dir():
        raise ValueError(f"repo path does not exist or is not a directory: {repo}")
    if scratch.is_symlink():
        raise ValueError(f"scratch path must not be a symlink: {scratch}")
    repo_real = repo.resolve()
    scratch_real = scratch.resolve(strict=False)
    git_real = git_common_dir.resolve() if git_common_dir is not None else None

    if _is_same_or_nested(repo_real, scratch_real):
        raise ValueError(
            f"scratch directory ({scratch_real}) must be disjoint from repo ({repo_real})"
        )
    if git_real is not None and _is_same_or_nested(git_real, scratch_real):
        raise ValueError(
            f"scratch directory ({scratch_real}) must be disjoint from git metadata ({git_real})"
        )

    resolved_caches: list[Path] = []
    for raw_cache in ro_caches:
        if not raw_cache.exists():
            raise ValueError(f"ro-cache path does not exist: {raw_cache}")
        cache_real = raw_cache.resolve()
        if _is_same_or_nested(cache_real, scratch_real):
            raise ValueError(
                f"ro-cache ({cache_real}) must be disjoint from scratch ({scratch_real})"
            )
        resolved_caches.append(cache_real)

    return repo_real, scratch_real, git_real, tuple(resolved_caches)


def validate_out_file(
    out_file: Path,
    *,
    repo_real: Path,
    scratch_real: Path,
    git_real: Path | None,
) -> Path:
    """Resolve `--out-file` relative to launcher CWD and keep it disjoint from repo, git, and scratch."""
    if out_file.is_symlink():
        raise ValueError(f"out-file must not be a symlink: {out_file}")
    resolved = out_file.resolve(strict=False)
    if _is_same_or_nested(repo_real, resolved):
        raise ValueError(
            f"out-file ({resolved}) must not reside inside repo ({repo_real})"
        )
    if git_real is not None and _is_same_or_nested(git_real, resolved):
        raise ValueError(
            f"out-file ({resolved}) must not reside inside git metadata ({git_real})"
        )
    if _is_same_or_nested(scratch_real, resolved):
        raise ValueError(
            f"out-file ({resolved}) must not reside inside ephemeral scratch ({scratch_real})"
        )
    return resolved


def ensure_scratch_layout(scratch: Path) -> dict[str, Path]:
    """Create private ephemeral subdirectories inside scratch for temp/home/cache/pyc."""
    dirs = {
        "tmp": scratch / "tmp",
        "home": scratch / "home",
        "cache": scratch / "cache",
        "pyc": scratch / "pyc",
        "pytest_cache": scratch / "pytest_cache",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def build_bwrap_exec_cmd(
    *,
    bwrap_bin: str,
    repo: Path,
    scratch: Path,
    cmd: list[str],
    git_common_dir: Path | None = None,
    ro_caches: tuple[Path, ...] = (),
    allow_net: bool = False,
    pass_env: tuple[str, ...] = (),
    host_env: dict[str, str] | None = None,
) -> list[str]:
    """Build deterministic Bubblewrap command enforcing `REPO_RO + PRIVATE_SCRATCH`.

    Mount order is security-critical:
    1. `--ro-bind / /` sets the baseline read-only view.
    2. `--tmpfs /tmp` and `--tmpfs /var/tmp` hide host temp trees behind private tmpfs.
    3. `--ro-bind <repo> <repo>` (and external `git_common_dir`) come AFTER `--tmpfs /tmp`
       so even repositories hosted under `/tmp` remain visible and strictly read-only.
    4. `--bind <scratch> <scratch>` exposes the single writable scratch root last.
    """
    if not cmd:
        raise ValueError("command to execute must not be empty")
    repo_real, scratch_real, git_real, caches_real = validate_disjoint_paths(
        repo, scratch, git_common_dir, ro_caches
    )
    layout = ensure_scratch_layout(scratch_real)
    env_src = host_env if host_env is not None else os.environ

    bwrap_cmd: list[str] = [
        bwrap_bin,
        "--die-with-parent",
        "--ro-bind",
        "/",
        "/",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--tmpfs",
        "/var/tmp",
        "--ro-bind",
        str(repo_real),
        str(repo_real),
    ]
    if git_real is not None and not _is_same_or_nested(repo_real, git_real):
        bwrap_cmd.extend(["--ro-bind", str(git_real), str(git_real)])
    for cache_path in caches_real:
        bwrap_cmd.extend(["--ro-bind", str(cache_path), str(cache_path)])

    bwrap_cmd.extend(["--bind", str(scratch_real), str(scratch_real)])
    if not allow_net:
        bwrap_cmd.append("--unshare-net")
    bwrap_cmd.extend(["--chdir", str(repo_real), "--clearenv"])

    base_env = {
        "PATH": env_src.get("PATH", DEFAULT_SAFE_PATH),
        "LANG": env_src.get("LANG", "C.UTF-8"),
        "LC_ALL": env_src.get("LC_ALL", "C.UTF-8"),
        "TMPDIR": str(layout["tmp"]),
        "HOME": str(layout["home"]),
        "XDG_CACHE_HOME": str(layout["cache"]),
        "PYTHONPYCACHEPREFIX": str(layout["pyc"]),
        "PYTEST_ADDOPTS": (
            f"-o cache_dir={layout['pytest_cache']} --basetemp={layout['tmp']}"
        ),
        "DEVCRAFT_REVIEW_SCRATCH": str(scratch_real),
    }
    for key in pass_env:
        if not SAFE_ENV_KEY_RE.fullmatch(key):
            raise ValueError(f"invalid --pass-env key: {key!r}")
        if key in env_src:
            base_env[key] = env_src[key]

    for key, val in base_env.items():
        bwrap_cmd.extend(["--setenv", key, val])

    bwrap_cmd.append("--")
    bwrap_cmd.extend(cmd)
    return bwrap_cmd


def _has_control_or_ws(val: str) -> bool:
    return any(ord(ch) < 0x21 or ord(ch) == 0x7F for ch in val)


def _validate_proxy_url(key: str, val: str) -> str:
    if not val or _has_control_or_ws(val):
        raise ValueError(f"invalid proxy URL for {key!r} (value redacted)")
    parsed = urlsplit(val)
    if parsed.scheme.lower() not in ALLOWED_PROXY_SCHEMES:
        raise ValueError(f"unsupported proxy scheme for {key!r} (value redacted)")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(
            f"proxy credentials are forbidden for {key!r} (value redacted)"
        )
    if (
        not parsed.hostname
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):
        raise ValueError(f"malformed proxy URL for {key!r} (value redacted)")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"invalid proxy port for {key!r} (value redacted)") from exc
    if port is not None and not (1 <= port <= 65535):
        raise ValueError(f"out-of-range proxy port for {key!r} (value redacted)")
    return val


def _validate_no_proxy(key: str, val: str) -> str:
    if not val or _has_control_or_ws(val):
        raise ValueError(f"invalid no_proxy value for {key!r} (value redacted)")
    entries = [tok.strip() for tok in val.split(",")]
    if not entries or any(
        not tok or tok == "*" or not NO_PROXY_TOKEN_RE.fullmatch(tok) for tok in entries
    ):
        raise ValueError(f"disallowed no_proxy entry for {key!r} (value redacted)")
    return val


def _unwrap_env_command(
    cmd: str, ro_args: list[str]
) -> tuple[str, list[str], dict[str, str]]:
    """Fail-closed GNU env wrapper parser matching `dispatch_worker.py` safety rules."""
    if cmd not in ALLOWED_ENV_WRAPPERS:
        return cmd, list(ro_args), {}

    idx = 0
    if idx < len(ro_args) and ro_args[idx] == "--":
        idx += 1

    raw_assignments: list[tuple[str, str]] = []
    seen_exact: set[str] = set()
    while idx < len(ro_args):
        tok = ro_args[idx]
        if tok.startswith("-"):
            raise ValueError(
                f"env wrapper forbids option flags before executable: {tok!r}"
            )
        if "=" in tok:
            key, val = tok.split("=", 1)
            if not key or not SAFE_ENV_KEY_RE.fullmatch(key):
                raise ValueError(f"invalid env assignment key: {key!r}")
            if key in seen_exact:
                raise ValueError(f"duplicate env assignment key: {key!r}")
            if not val:
                raise ValueError(f"empty env assignment value for {key!r}")
            seen_exact.add(key)
            raw_assignments.append((key, val))
            idx += 1
            continue
        break

    if idx >= len(ro_args):
        raise ValueError("env wrapper missing executable token after assignments")

    target_cmd = ro_args[idx]
    target_args = ro_args[idx + 1 :]
    if target_cmd in ALLOWED_ENV_WRAPPERS or target_cmd.startswith("-"):
        raise ValueError(f"invalid wrapped executable token: {target_cmd!r}")

    forwarded_env: dict[str, str] = {}
    canonical_proxy_vals: dict[str, str] = {}
    for key, val in raw_assignments:
        if key == "DSH_PERMISSION_MODE":
            if target_cmd != "dsh":
                raise ValueError(
                    "DSH_PERMISSION_MODE env assignment is only permitted for 'dsh' runners"
                )
            continue
        if key in PROXY_URL_KEYS:
            clean_val = _validate_proxy_url(key, val)
            canon = key.lower()
            prev = canonical_proxy_vals.get(canon)
            if prev is not None and prev != clean_val:
                raise ValueError(
                    f"conflicting case variants for proxy key {canon!r} (values redacted)"
                )
            canonical_proxy_vals[canon] = clean_val
            forwarded_env[key] = clean_val
            continue
        if key in NO_PROXY_KEYS:
            clean_val = _validate_no_proxy(key, val)
            canon = key.lower()
            prev = canonical_proxy_vals.get(canon)
            if prev is not None and prev != clean_val:
                raise ValueError(
                    f"conflicting case variants for {canon!r} (values redacted)"
                )
            canonical_proxy_vals[canon] = clean_val
            forwarded_env[key] = clean_val
            continue
        raise ValueError(
            f"disallowed env key {key!r} in runner wrapper (value redacted)"
        )

    return target_cmd, target_args, forwarded_env


def _parse_codex_config_override(raw: str) -> str:
    if "=" not in raw or _has_control_or_ws(raw):
        raise ValueError("malformed codex -c override")
    key, val = raw.split("=", 1)
    unquoted = (
        val[1:-1] if (len(val) >= 2 and val[0] == '"' and val[-1] == '"') else val
    )
    if key == "model_reasoning_effort":
        if unquoted not in ALLOWED_CODEX_REASONING_EFFORTS:
            raise ValueError(f"unsupported model_reasoning_effort value: {unquoted!r}")
        return f'model_reasoning_effort="{unquoted}"'
    if key == "service_tier":
        if unquoted not in ALLOWED_CODEX_SERVICE_TIERS:
            raise ValueError(f"unsupported service_tier value: {unquoted!r}")
        return f'service_tier="{unquoted}"'
    raise ValueError(
        f"disallowed codex -c key {key!r}; only 'model_reasoning_effort' and 'service_tier' are permitted"
    )


def resolve_reviewer_runner(
    cfg: dict[str, Any], runner_id: str | None
) -> tuple[str, dict[str, Any]]:
    runners = cfg.get("runners", {})
    roles = cfg.get("roles", {})
    preferred = roles.get("preferred_reviewers", [])
    chosen = runner_id or (preferred[0] if preferred else None)
    if not chosen:
        raise ValueError("no runner specified and roles.preferred_reviewers is empty")
    if chosen not in runners:
        raise ValueError(f"runner {chosen!r} not found in worker.toml [runners]")
    return chosen, runners[chosen]


def provision_review_dsh_home(
    target_dir: Path,
    *,
    source_dsh_home: Path | None = None,
    persist_sessions: bool = True,
) -> tuple[Path, Path | None]:
    """Create per-run DSH_HOME isolating mutable `cordis.yml` while optionally preserving session logs.

    Returns `(isolated_dsh_home, writable_sessions_dir_or_none)`.
    """
    src = (source_dsh_home or (Path.home() / ".dsh")).resolve()
    if target_dir.exists():
        shutil.rmtree(target_dir)
    (target_dir / "profiles" / "headless").mkdir(parents=True, exist_ok=True)
    for sub in ("storages", "attachments"):
        (target_dir / sub).mkdir(parents=True, exist_ok=True)

    writable_sessions: Path | None = None
    src_sessions = src / "sessions"
    if persist_sessions and src_sessions.is_dir() and not src_sessions.is_symlink():
        (target_dir / "sessions").symlink_to(src_sessions)
        writable_sessions = src_sessions.resolve()
    else:
        (target_dir / "sessions").mkdir(parents=True, exist_ok=True)

    for item in (".credentials.yaml", ".anonymous-user-id", "llm-deepseek"):
        src_item = src / item
        if src_item.exists():
            (target_dir / item).symlink_to(src_item)
    node_mods = src / "profiles" / "node_modules"
    if node_mods.exists():
        (target_dir / "profiles" / "node_modules").symlink_to(node_mods)
    src_headless = src / "profiles" / "headless"
    if src_headless.is_dir():
        for entry in src_headless.iterdir():
            if entry.is_file():
                shutil.copy2(entry, target_dir / "profiles" / "headless" / entry.name)
    return target_dir, writable_sessions


def build_review_runner_cmd(
    runner_id: str,
    runner_cfg: dict[str, Any],
    *,
    repo: Path,
    scratch: Path,
    prompt: str,
    out_file: Path,
    git_common_dir: Path | None = None,
    bwrap_bin: str | None = None,
    dsh_home: Path | None = None,
    dsh_sessions_dir: Path | None = None,
) -> tuple[str, list[str], dict[str, str], Path]:
    """Build fail-closed `REPO_RO + PRIVATE_SCRATCH` runner invocation for `codex` or `dsh`.

    Returns `(adapter_kind, argv, extra_env, cwd)`.
    """
    if not isinstance(prompt, str) or not prompt or "\x00" in prompt:
        raise ValueError("prompt must be a non-empty string without NUL bytes")
    raw_cmd = runner_cfg.get("command")
    if not isinstance(raw_cmd, str) or not raw_cmd.strip() or "\x00" in raw_cmd:
        raise ValueError(f"runner {runner_id!r} command must be a non-empty string")
    raw_args = runner_cfg.get("read_only_args", [])
    if not isinstance(raw_args, list) or any(
        not isinstance(a, str) or "\x00" in a or "\n" in a or "\r" in a
        for a in raw_args
    ):
        raise ValueError(
            f"runner {runner_id!r} read_only_args must be a list of single-line strings without NUL"
        )

    repo_real, scratch_real, git_real, _ = validate_disjoint_paths(
        repo, scratch, git_common_dir
    )
    out_real = validate_out_file(
        out_file, repo_real=repo_real, scratch_real=scratch_real, git_real=git_real
    )
    target_cmd, target_args, forwarded_env = _unwrap_env_command(
        raw_cmd.strip(), list(raw_args)
    )

    if target_cmd == "codex":
        # Codex `-s workspace-write` keeps `/tmp` writable; fail closed if repo or git metadata
        # lives under shared `/tmp` or `/var/tmp` so Codex cannot mutate the review target.
        for shared_root in CODEX_SHARED_WRITABLE_ROOTS:
            shared_real = shared_root.resolve()
            if _is_same_or_nested(shared_real, repo_real):
                raise ValueError(
                    f"refusing codex workspace-write review for repo under shared writable root {shared_real}: {repo_real}"
                )
            if git_real is not None and _is_same_or_nested(shared_real, git_real):
                raise ValueError(
                    f"refusing codex workspace-write review for git metadata under shared writable root {shared_real}: {git_real}"
                )
        if not target_args or target_args[0] != "exec":
            raise ValueError("codex runner read_only_args must begin with 'exec'")
        exec_cmd = [
            "codex",
            "exec",
            "--ephemeral",
            "--json",
            "--skip-git-repo-check",
            "-C",
            str(scratch_real),
            "-s",
            "workspace-write",
        ]
        model_seen = False
        seen_config_keys: set[str] = set()
        i = 1
        while i < len(target_args):
            tok = target_args[i]
            if tok == "--":
                raise ValueError("unexpected '--' operand in codex read_only_args")
            if tok in ALLOWED_CODEX_READ_ONLY_FLAGS_NO_VAL:
                i += 1
                continue
            if tok in ALLOWED_CODEX_READ_ONLY_FLAGS_WITH_VAL:
                if i + 1 >= len(target_args) or target_args[i + 1].startswith("-"):
                    raise ValueError(f"missing value for codex flag {tok!r}")
                i += 2
                continue
            if tok == "-m" or tok == "--model":
                if model_seen or i + 1 >= len(target_args):
                    raise ValueError(
                        "malformed or duplicate -m/--model in codex runner"
                    )
                model_val = target_args[i + 1]
                if not SAFE_MODEL_RE.fullmatch(model_val):
                    raise ValueError(f"invalid codex model identifier: {model_val!r}")
                exec_cmd.extend(["-m", model_val])
                model_seen = True
                i += 2
                continue
            if tok == "-c" or tok == "--config":
                if i + 1 >= len(target_args):
                    raise ValueError("malformed -c/--config in codex runner")
                cfg_val = target_args[i + 1]
                if cfg_val.startswith("-"):
                    raise ValueError("option-shaped value for codex -c override")
                normalized_cfg = _parse_codex_config_override(cfg_val)
                cfg_key = normalized_cfg.split("=", 1)[0]
                if cfg_key in seen_config_keys:
                    raise ValueError(
                        f"duplicate codex -c/--config key {cfg_key!r} in codex runner"
                    )
                exec_cmd.extend(["-c", normalized_cfg])
                seen_config_keys.add(cfg_key)
                i += 2
                continue
            raise ValueError(f"unsupported codex read_only_args token: {tok!r}")
        exec_cmd.extend(["-o", str(out_real), "--", prompt])
        return ("codex", exec_cmd, dict(forwarded_env), scratch_real)

    if target_cmd == "dsh":
        if not bwrap_bin:
            raise ValueError(
                "dsh REPO_RO+PRIVATE_SCRATCH launch requires Bubblewrap (`bwrap`) on PATH"
            )
        if dsh_home is None:
            raise ValueError("dsh launch requires an isolated dsh_home path")
        if dsh_home.is_symlink():
            raise ValueError(f"dsh_home must not be a symlink: {dsh_home}")
        dsh_home_real = dsh_home.resolve(strict=False)
        if _is_same_or_nested(repo_real, dsh_home_real) or (
            git_real is not None and _is_same_or_nested(git_real, dsh_home_real)
        ):
            raise ValueError(
                f"dsh_home ({dsh_home_real}) must not overlap repo or git metadata"
            )
        profile_seen = False
        i = 0
        while i < len(target_args):
            tok = target_args[i]
            if tok == "--profile":
                if profile_seen or i + 1 >= len(target_args):
                    raise ValueError("malformed or duplicate --profile in dsh runner")
                prof = target_args[i + 1]
                if prof != "headless":
                    raise ValueError(
                        f"unsupported dsh profile {prof!r}; only 'headless' is isolated"
                    )
                profile_seen = True
                i += 2
                continue
            if tok.startswith("--profile="):
                prof = tok.split("=", 1)[1]
                if profile_seen or prof != "headless":
                    raise ValueError(
                        f"unsupported or duplicate dsh profile {prof!r}; only 'headless' is isolated"
                    )
                profile_seen = True
                i += 1
                continue
            raise ValueError(f"unsupported dsh read_only_args token: {tok!r}")

        # Outer bwrap pins repo & .git strictly read-only while allowing network for the
        # authenticated LLM runner and writable isolated scratch + optional session log dir.
        bwrap_cmd: list[str] = [
            bwrap_bin,
            "--die-with-parent",
            "--ro-bind",
            "/",
            "/",
            "--dev",
            "/dev",
            "--proc",
            "/proc",
            "--tmpfs",
            "/tmp",
            "--tmpfs",
            "/var/tmp",
            "--ro-bind",
            str(repo_real),
            str(repo_real),
        ]
        if git_real is not None and not _is_same_or_nested(repo_real, git_real):
            bwrap_cmd.extend(["--ro-bind", str(git_real), str(git_real)])
        bwrap_cmd.extend(["--bind", str(scratch_real), str(scratch_real)])
        if not _is_same_or_nested(scratch_real, dsh_home_real):
            bwrap_cmd.extend(["--bind", str(dsh_home_real), str(dsh_home_real)])
        if dsh_sessions_dir is not None:
            sess_real = dsh_sessions_dir.resolve()
            if _is_same_or_nested(repo_real, sess_real) or (
                git_real is not None and _is_same_or_nested(git_real, sess_real)
            ):
                raise ValueError(
                    f"dsh sessions dir ({sess_real}) must not overlap repo or git metadata"
                )
            bwrap_cmd.extend(["--bind", str(sess_real), str(sess_real)])

        bwrap_cmd.extend(
            [
                "--chdir",
                str(repo_real),
                "--",
                "dsh",
                "--profile",
                "headless",
                "--",
                prompt,
            ]
        )
        env_out = dict(forwarded_env)
        env_out["DSH_PERMISSION_MODE"] = "workspace-write"
        env_out["DSH_HOME"] = str(dsh_home_real)
        env_out["DEVCRAFT_REVIEW_SCRATCH"] = str(scratch_real)
        return ("dsh", bwrap_cmd, env_out, repo_real)

    raise ValueError(
        f"unsupported runner {runner_id!r} (command={target_cmd!r}); "
        "only explicit preventive adapters ('codex', 'dsh') are supported for REPO_RO+PRIVATE_SCRATCH"
    )


def run_bwrap_self_probe(repo: Path) -> dict[str, Any]:
    """Execute a real kernel-enforced self-check verifying repo/git RO, scratch RW, and net off."""
    bwrap_bin = shutil.which("bwrap")
    if not bwrap_bin:
        return {
            "supported": False,
            "mode": "STATIC_FALLBACK",
            "reason": "bwrap binary not found on PATH",
        }
    repo_real = repo.resolve()
    git_real = resolve_git_common_dir(repo_real)
    scratch = Path(tempfile.mkdtemp(prefix="devcraft-review-probe-"))
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        host_loopback_port = int(listener.getsockname()[1])
        probe_code = (
            "import json, os, pathlib, socket, sys\n"
            "repo = pathlib.Path(sys.argv[1])\n"
            "git_dir = pathlib.Path(sys.argv[2]) if sys.argv[2] else None\n"
            "host_port = int(sys.argv[3])\n"
            "scratch = pathlib.Path(os.environ['DEVCRAFT_REVIEW_SCRATCH'])\n"
            "def try_write(target):\n"
            "    p = target / '.devcraft_ro_probe_should_fail'\n"
            "    try:\n"
            "        p.open('x').close()\n"
            "        p.unlink(missing_ok=True)\n"
            "        return False\n"
            "    except OSError:\n"
            "        return True\n"
            "scratch_ok = False\n"
            "sp = scratch / 'tmp' / 'probe_ok'\n"
            "try:\n"
            "    sp.write_text('ok', encoding='utf-8')\n"
            "    scratch_ok = sp.read_text(encoding='utf-8') == 'ok'\n"
            "except OSError:\n"
            "    scratch_ok = False\n"
            "net_blocked = False\n"
            "s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
            "s.settimeout(0.3)\n"
            "try:\n"
            "    s.connect(('127.0.0.1', host_port))\n"
            "except OSError:\n"
            "    net_blocked = True\n"
            "finally:\n"
            "    s.close()\n"
            "res = {\n"
            "    'cwd_matches_repo': pathlib.Path(os.getcwd()).resolve() == repo,\n"
            "    'repo_write_blocked': try_write(repo),\n"
            "    'git_write_blocked': try_write(git_dir) if git_dir else True,\n"
            "    'scratch_writable': scratch_ok,\n"
            "    'net_unshared': net_blocked,\n"
            "}\n"
            "print(json.dumps(res))\n"
        )
        bwrap_cmd = build_bwrap_exec_cmd(
            bwrap_bin=bwrap_bin,
            repo=repo_real,
            scratch=scratch,
            git_common_dir=git_real,
            cmd=[
                sys.executable,
                "-c",
                probe_code,
                str(repo_real),
                str(git_real) if git_real is not None else "",
                str(host_loopback_port),
            ],
        )
        proc = subprocess.run(
            bwrap_cmd,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0:
            return {
                "supported": False,
                "mode": "STATIC_FALLBACK",
                "reason": (
                    proc.stderr or proc.stdout or f"bwrap exit {proc.returncode}"
                ).strip(),
            }
        checks = json.loads(proc.stdout.strip())
        ok = all(bool(v) for v in checks.values())
        return {
            "supported": ok,
            "mode": "REPO_RO+PRIVATE_SCRATCH" if ok else "STATIC_FALLBACK",
            "repo": str(repo_real),
            "git_common_dir": str(git_real) if git_real is not None else None,
            "checks": checks,
            "reason": "" if ok else "one or more sandbox isolation invariants failed",
        }
    except (
        OSError,
        ValueError,
        json.JSONDecodeError,
        subprocess.SubprocessError,
    ) as exc:
        return {
            "supported": False,
            "mode": "STATIC_FALLBACK",
            "reason": str(exc),
        }
    finally:
        listener.close()
        shutil.rmtree(scratch, ignore_errors=True)


def cmd_probe(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    config_path = Path(args.config)
    autonomy_policy = "missing-config"
    if config_path.is_file():
        cfg = load_worker_config(config_path)
        autonomy_policy = (
            cfg.get("human", {}).get("autonomy", {}).get("read_and_test", "confirm")
        )
    result = run_bwrap_self_probe(repo)
    result["read_and_test_policy"] = autonomy_policy
    print(json.dumps(result, indent=2))
    return 0 if result.get("supported") else 1


def cmd_exec(args: argparse.Namespace) -> int:
    check_test_autonomy(
        Path(args.config), allow_test_flag=args.allow_test, require_configured=False
    )
    bwrap_bin = shutil.which("bwrap")
    if not bwrap_bin:
        raise RuntimeError(
            "bwrap binary not found on PATH; fail closed to static read-only review"
        )
    cmd = list(args.cmd)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        raise ValueError("no command provided after '--'")

    repo_real = Path(args.repo).resolve()
    git_real = resolve_git_common_dir(repo_real)
    ro_caches = tuple(Path(p) for p in (args.ro_cache or []))
    pass_env = tuple(args.pass_env or [])

    # Validate disjointness BEFORE creating any directories or touching the filesystem.
    owned_scratch = args.scratch is None
    if owned_scratch:
        scratch = Path(tempfile.mkdtemp(prefix="devcraft-review-scratch-"))
    else:
        scratch = Path(args.scratch)
        validate_disjoint_paths(repo_real, scratch, git_real, ro_caches)

    before = capture_repo_snapshot(repo_real)
    try:
        scratch.mkdir(parents=True, exist_ok=True)
        bwrap_cmd = build_bwrap_exec_cmd(
            bwrap_bin=bwrap_bin,
            repo=repo_real,
            scratch=scratch,
            git_common_dir=git_real,
            ro_caches=ro_caches,
            allow_net=args.allow_net,
            pass_env=pass_env,
            cmd=cmd,
        )
        proc = subprocess.run(
            bwrap_cmd,
            timeout=args.timeout,
            check=False,
        )
        rc = proc.returncode
    finally:
        if owned_scratch and not args.keep_scratch:
            shutil.rmtree(scratch, ignore_errors=True)

    after = capture_repo_snapshot(repo_real)
    if before != after:
        print(
            "review_sandbox: error: repository snapshot drifted concurrently during sandboxed exec",
            file=sys.stderr,
        )
        return 3 if rc == 0 else int(rc)
    return int(rc)


def cmd_launch(args: argparse.Namespace) -> int:
    cfg, _ = check_test_autonomy(
        Path(args.config), allow_test_flag=args.allow_test, require_configured=True
    )
    assert cfg is not None
    runner_id, runner_cfg = resolve_reviewer_runner(cfg, args.runner)
    prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    repo_real = Path(args.repo).resolve()
    git_real = resolve_git_common_dir(repo_real)

    # Validate scratch and out-file BEFORE any directory creation or DSH_HOME provisioning.
    owned_scratch = args.scratch is None
    if owned_scratch:
        scratch = Path(tempfile.mkdtemp(prefix="devcraft-review-runner-"))
    else:
        scratch = Path(args.scratch)

    try:
        _, scratch_real, git_real, _ = validate_disjoint_paths(
            repo_real, scratch, git_real
        )
        out_real = validate_out_file(
            Path(args.out_file),
            repo_real=repo_real,
            scratch_real=scratch_real,
            git_real=git_real,
        )
        partial_stdout_real = validate_out_file(
            out_real.with_name(f"{out_real.name}.stdout.partial"),
            repo_real=repo_real,
            scratch_real=scratch_real,
            git_real=git_real,
        )
        partial_stderr_real = validate_out_file(
            out_real.with_name(f"{out_real.name}.stderr.partial"),
            repo_real=repo_real,
            scratch_real=scratch_real,
            git_real=git_real,
        )
        partial_out_real = validate_out_file(
            out_real.with_name(f"{out_real.name}.partial"),
            repo_real=repo_real,
            scratch_real=scratch_real,
            git_real=git_real,
        )
        raw_cmd = str(runner_cfg.get("command", "")).strip()
        target_cmd, _, _ = _unwrap_env_command(
            raw_cmd, list(runner_cfg.get("read_only_args", []))
        )
        timeout_s = (
            args.timeout
            if args.timeout is not None
            else resolve_default_review_timeout(target_cmd)
        )
        if timeout_s <= 0:
            raise ValueError("--timeout must be a positive integer")
        soft_deadline_s = (
            args.soft_deadline
            if args.soft_deadline is not None
            else (int(timeout_s * 0.75) if timeout_s >= 30 else None)
        )
        if soft_deadline_s is not None and (
            soft_deadline_s <= 0 or soft_deadline_s >= timeout_s
        ):
            raise ValueError("--soft-deadline must satisfy 0 < soft_deadline < timeout")
        effective_prompt = prompt
        if soft_deadline_s is not None and "[DEVCRAFT-DEADLINE]" not in prompt:
            effective_prompt = (
                f"{prompt.rstrip()}\n\n"
                f"[DEVCRAFT-DEADLINE] Soft deadline: {soft_deadline_s}s "
                f"(hard timeout: {timeout_s}s; >=25% headroom). "
                "Emit verified findings and UNVERIFIED overflow before the soft deadline.\n"
            )
        bwrap_bin = shutil.which("bwrap")
        planned_dsh_home = scratch_real / "dsh_home" if target_cmd == "dsh" else None
        # Pre-validate runner adapter & paths before mutating scratch or provisioning DSH_HOME.
        build_review_runner_cmd(
            runner_id,
            runner_cfg,
            repo=repo_real,
            scratch=scratch_real,
            prompt=effective_prompt,
            out_file=out_real,
            git_common_dir=git_real,
            bwrap_bin=bwrap_bin,
            dsh_home=planned_dsh_home,
        )
    except Exception:
        if owned_scratch:
            shutil.rmtree(scratch, ignore_errors=True)
        raise

    before = capture_repo_snapshot(repo_real)
    staging_dir = Path(tempfile.mkdtemp(prefix="devcraft-review-stage-"))
    if os.name == "posix":
        os.chmod(staging_dir, 0o700)
    staged_stdout = staging_dir / "stdout.log"
    staged_stderr = staging_dir / "stderr.log"
    staged_codex_out = staging_dir / "codex_out.md"

    report_delivered = False
    timed_out = False
    cancelled = False
    elapsed_s = 0.0
    rc: int | None = None
    retained_partial_bytes = 0
    saved_partial_stdout: str | None = None
    saved_partial_stderr: str | None = None
    saved_partial_out: str | None = None
    salvage_error: str | None = None
    stdout_tail = ""
    stderr_tail = ""
    adapter_kind = target_cmd
    repo_unchanged = False
    try:
        scratch_real.mkdir(parents=True, exist_ok=True)
        ensure_scratch_layout(scratch_real)
        out_real.parent.mkdir(parents=True, exist_ok=True)
        dsh_home: Path | None = None
        dsh_sessions: Path | None = None
        if target_cmd == "dsh":
            dsh_home, dsh_sessions = provision_review_dsh_home(
                scratch_real / "dsh_home",
                persist_sessions=args.persist_dsh_sessions,
            )

        adapter_kind, exec_cmd, extra_env, cwd = build_review_runner_cmd(
            runner_id,
            runner_cfg,
            repo=repo_real,
            scratch=scratch_real,
            prompt=effective_prompt,
            out_file=staged_codex_out if target_cmd == "codex" else out_real,
            git_common_dir=git_real,
            bwrap_bin=bwrap_bin,
            dsh_home=dsh_home,
            dsh_sessions_dir=dsh_sessions,
        )
        env = os.environ.copy()
        if adapter_kind == "codex":
            env.pop("DSH_PERMISSION_MODE", None)
        env.update(extra_env)
        if soft_deadline_s is not None:
            env["DEVCRAFT_REVIEW_SOFT_DEADLINE_S"] = str(soft_deadline_s)
            env["DEVCRAFT_REVIEW_DEADLINE_EPOCH"] = str(
                int(time.time()) + soft_deadline_s
            )

        rc, timed_out, cancelled, elapsed_s = _run_streaming_with_timeout(
            exec_cmd,
            cwd=cwd,
            env=env,
            timeout_s=timeout_s,
            stdout_path=staged_stdout,
            stderr_path=staged_stderr,
        )
        stdout_tail = _read_tail_text(staged_stdout, 800)
        stderr_tail = _read_tail_text(staged_stderr, 400)
    finally:
        if owned_scratch and not args.keep_scratch:
            shutil.rmtree(scratch_real, ignore_errors=True)

    after = capture_repo_snapshot(repo_real)
    repo_unchanged = before == after

    try:
        candidate_report = staged_stdout if adapter_kind == "dsh" else staged_codex_out
        if not timed_out and not cancelled and rc == 0 and repo_unchanged:
            if (
                candidate_report.is_file()
                and not candidate_report.is_symlink()
                and candidate_report.stat().st_size > 0
            ):
                try:
                    _publish_file_atomic(candidate_report, out_real)
                    report_delivered = True
                except OSError as exc:
                    salvage_error = f"failed publishing report: {exc}"
        else:
            # Never publish timed-out, cancelled, failed, or repo-drifted output to --out-file.
            try:
                if (
                    adapter_kind == "codex"
                    and staged_codex_out.is_file()
                    and not staged_codex_out.is_symlink()
                    and staged_codex_out.stat().st_size > 0
                ):
                    retained_partial_bytes += _publish_file_atomic(
                        staged_codex_out, partial_out_real
                    )
                    saved_partial_out = str(partial_out_real)
                if staged_stdout.is_file() and not staged_stdout.is_symlink():
                    retained_partial_bytes += _publish_file_atomic(
                        staged_stdout, partial_stdout_real
                    )
                    saved_partial_stdout = str(partial_stdout_real)
                if (
                    staged_stderr.is_file()
                    and not staged_stderr.is_symlink()
                    and staged_stderr.stat().st_size > 0
                ):
                    _publish_file_atomic(staged_stderr, partial_stderr_real)
                    saved_partial_stderr = str(partial_stderr_real)
            except OSError as exc:
                salvage_error = f"failed writing segregated partial logs: {exc}"
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)

    if timed_out:
        status = "TIMEOUT"
    elif cancelled:
        status = "CANCELLED"
    elif rc == 0 and repo_unchanged and report_delivered:
        status = "OK"
    else:
        status = "ERROR"

    result: dict[str, Any] = {
        "status": status,
        "timed_out": timed_out,
        "cancelled": cancelled,
        "runner_id": runner_id,
        "adapter": adapter_kind,
        "mode": "REPO_RO+PRIVATE_SCRATCH",
        "timeout_s": timeout_s,
        "elapsed_s": elapsed_s,
        "returncode": rc,
        "out_file": str(out_real),
        "report_delivered": report_delivered,
        "repo_unchanged": repo_unchanged,
        "partial_bytes": retained_partial_bytes,
        "partial_stdout_path": saved_partial_stdout,
        "partial_stderr_path": saved_partial_stderr,
        "partial_out_file_path": saved_partial_out,
        "salvage_error": salvage_error,
        "stdout_tail": stdout_tail,
        "stderr_tail": stderr_tail,
    }
    print(json.dumps(result, indent=2))
    if timed_out:
        return 124
    if cancelled:
        return 143
    return 0 if status == "OK" else 1


def cmd_preflight(args: argparse.Namespace) -> int:
    adapter_kind = args.adapter
    if args.runner:
        cfg = load_worker_config(Path(args.config))
        _, runner_cfg = resolve_reviewer_runner(cfg, args.runner)
        raw_cmd = str(runner_cfg.get("command", "")).strip()
        adapter_kind, _, _ = _unwrap_env_command(
            raw_cmd, list(runner_cfg.get("read_only_args", []))
        )
    report = estimate_review_scope(
        Path(args.repo),
        base_ref=args.base_ref,
        paths=args.path or None,
        adapter_kind=adapter_kind,
        verify_seconds=args.verify_seconds,
    )
    print(json.dumps(report, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Preventive REPO_RO + PRIVATE_SCRATCH helper for devcraft relay-review."
    )
    p.add_argument(
        "--config", default=str(default_worker_toml()), help="Path to worker.toml"
    )
    sub = p.add_subparsers(dest="command", required=True)

    sp_probe = sub.add_parser(
        "probe",
        help="Verify bwrap preventive REPO_RO + PRIVATE_SCRATCH isolation on target repo.",
    )
    sp_probe.add_argument("--repo", default=".", help="Target repository directory")
    sp_probe.set_defaults(func=cmd_probe)

    sp_exec = sub.add_parser(
        "exec",
        help="Run a test or PoC command with repo read-only, private scratch, and unshared net.",
    )
    sp_exec.add_argument("--repo", default=".", help="Target repository directory")
    sp_exec.add_argument("--scratch", default=None, help="Optional scratch directory")
    sp_exec.add_argument("--keep-scratch", action="store_true")
    sp_exec.add_argument("--allow-test", action="store_true")
    sp_exec.add_argument("--allow-net", action="store_true")
    sp_exec.add_argument("--pass-env", action="append", default=[])
    sp_exec.add_argument("--ro-cache", action="append", default=[])
    sp_exec.add_argument("--timeout", type=int, default=180)
    sp_exec.add_argument("cmd", nargs=argparse.REMAINDER)
    sp_exec.set_defaults(func=cmd_exec)

    sp_launch = sub.add_parser(
        "launch",
        help="Launch an authenticated codex or dsh reviewer under REPO_RO + PRIVATE_SCRATCH.",
    )
    sp_launch.add_argument("--repo", default=".", help="Target repository directory")
    sp_launch.add_argument("--runner", default=None, help="Runner ID from worker.toml")
    sp_launch.add_argument("--prompt-file", required=True)
    sp_launch.add_argument(
        "--out-file",
        required=True,
        help="Durable parent-side path (outside repo, git, and scratch) for the complete review report.",
    )
    sp_launch.add_argument("--scratch", default=None)
    sp_launch.add_argument("--keep-scratch", action="store_true")
    sp_launch.add_argument("--allow-test", action="store_true")
    sp_launch.add_argument("--persist-dsh-sessions", action="store_true", default=True)
    sp_launch.add_argument(
        "--no-persist-dsh-sessions",
        dest="persist_dsh_sessions",
        action="store_false",
    )
    sp_launch.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="Hard timeout in seconds (defaults by runner: dsh=600, codex=900)",
    )
    sp_launch.add_argument(
        "--soft-deadline",
        type=int,
        default=None,
        help="Optional inner soft-deadline seconds exported via DEVCRAFT_REVIEW_SOFT_DEADLINE_S",
    )
    sp_launch.set_defaults(func=cmd_launch)

    sp_pre = sub.add_parser(
        "preflight",
        help="Estimate diff volume and read surface against runner leaf-sizing budgets.",
    )
    sp_pre.add_argument("--repo", default=".", help="Target repository directory")
    sp_pre.add_argument(
        "--base-ref", default=None, help="Optional git base ref for diff estimation"
    )
    sp_pre.add_argument(
        "--runner", default=None, help="Optional runner ID from worker.toml"
    )
    sp_pre.add_argument(
        "--adapter",
        choices=("dsh", "codex"),
        default="dsh",
        help="Adapter budget profile when --runner is omitted (default: dsh)",
    )
    sp_pre.add_argument(
        "--path",
        action="append",
        default=[],
        help="Optional relative path filter (repeatable)",
    )
    sp_pre.add_argument(
        "--verify-seconds",
        type=int,
        default=0,
        help="Optional expected verification/test runtime in seconds for combined headroom check",
    )
    sp_pre.set_defaults(func=cmd_preflight)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (
        ValueError,
        PermissionError,
        RuntimeError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
    ) as exc:
        print(f"review_sandbox: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
