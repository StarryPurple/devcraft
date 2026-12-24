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
import socket
import subprocess
import sys
import tempfile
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
ALLOWED_CODEX_READ_ONLY_FLAGS_NO_VAL = frozenset({"--ephemeral", "--json", "--search"})
ALLOWED_CODEX_READ_ONLY_FLAGS_WITH_VAL = frozenset({"-s", "--sandbox"})
DEFAULT_SAFE_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
CODEX_SHARED_WRITABLE_ROOTS = (Path("/tmp"), Path("/var/tmp"))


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
    if key != "model_reasoning_effort":
        raise ValueError(
            f"disallowed codex -c key {key!r}; only 'model_reasoning_effort' is permitted"
        )
    unquoted = (
        val.strip('"') if (len(val) >= 2 and val[0] == '"' and val[-1] == '"') else val
    )
    if unquoted not in ALLOWED_CODEX_REASONING_EFFORTS:
        raise ValueError(f"unsupported model_reasoning_effort value: {unquoted!r}")
    return f'model_reasoning_effort="{unquoted}"'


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
        effort_seen = False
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
                if effort_seen or i + 1 >= len(target_args):
                    raise ValueError(
                        "malformed or duplicate -c/--config in codex runner"
                    )
                cfg_val = target_args[i + 1]
                if cfg_val.startswith("-"):
                    raise ValueError("option-shaped value for codex -c override")
                exec_cmd.extend(["-c", _parse_codex_config_override(cfg_val)])
                effort_seen = True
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
        raw_cmd = str(runner_cfg.get("command", "")).strip()
        target_cmd, _, _ = _unwrap_env_command(
            raw_cmd, list(runner_cfg.get("read_only_args", []))
        )
        bwrap_bin = shutil.which("bwrap")
        planned_dsh_home = scratch_real / "dsh_home" if target_cmd == "dsh" else None
        # Pre-validate runner adapter & paths before mutating scratch or provisioning DSH_HOME.
        build_review_runner_cmd(
            runner_id,
            runner_cfg,
            repo=repo_real,
            scratch=scratch_real,
            prompt=prompt,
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
    report_delivered = False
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
            prompt=prompt,
            out_file=out_real,
            git_common_dir=git_real,
            bwrap_bin=bwrap_bin,
            dsh_home=dsh_home,
            dsh_sessions_dir=dsh_sessions,
        )
        env = os.environ.copy()
        if adapter_kind == "codex":
            env.pop("DSH_PERMISSION_MODE", None)
        env.update(extra_env)
        proc = subprocess.run(
            exec_cmd,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=args.timeout,
            check=False,
        )
        rc = proc.returncode
        if adapter_kind == "dsh":
            out_real.write_text(proc.stdout or "", encoding="utf-8")
        report_delivered = out_real.is_file() and out_real.stat().st_size > 0
        stdout_tail = (proc.stdout or "")[-800:]
        stderr_tail = (proc.stderr or "")[-400:]
    finally:
        if owned_scratch and not args.keep_scratch:
            shutil.rmtree(scratch_real, ignore_errors=True)

    after = capture_repo_snapshot(repo_real)
    repo_unchanged = before == after
    result = {
        "runner_id": runner_id,
        "adapter": adapter_kind,
        "mode": "REPO_RO+PRIVATE_SCRATCH",
        "returncode": rc,
        "out_file": str(out_real),
        "report_delivered": report_delivered,
        "repo_unchanged": repo_unchanged,
        "stdout_tail": stdout_tail,
        "stderr_tail": stderr_tail,
    }
    print(json.dumps(result, indent=2))
    return 0 if (rc == 0 and repo_unchanged and report_delivered) else 1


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
    sp_launch.add_argument("--timeout", type=int, default=420)
    sp_launch.set_defaults(func=cmd_launch)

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
