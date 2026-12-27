#!/usr/bin/env python3
"""Zero-dependency helper for bounded worktree leaf dispatch (`relay-dispatch`).

Provision detached git worktrees, execute explicit trusted write-mode adapters
(`dsh` with optional isolated DSH_HOME, or `codex` with workspace-write) without
changing worker.toml schema_version = 1, and perform NUL-safe post-run allowlist,
symlink, and HEAD-immutability audits. Never auto-integrates or runs git commit/push.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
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

GLOB_CHARS = frozenset("*?[")
SAFE_WORKTREE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,96}$")
SAFE_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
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


def resolve_default_dispatch_timeout(adapter_kind: str, exec_cmd: list[str]) -> int:
    if adapter_kind == "dsh":
        return 600
    if adapter_kind == "codex":
        for tok in exec_cmd:
            if (
                'model_reasoning_effort="max"' in tok
                or 'model_reasoning_effort="xhigh"' in tok
            ):
                return 1800
        return 900
    return 600


def _count_file_lines_safe(path: Path) -> int:
    try:
        if path.is_symlink() or not path.is_file():
            return 0
        raw = path.read_bytes()
        if b"\x00" in raw[:8192]:
            return 0
        return len(raw.splitlines())
    except OSError:
        return 0


def estimate_dispatch_scope(
    repo: Path,
    allowlist: tuple[str, ...],
    *,
    planned_lines: int | None = None,
    verify_seconds: int = 0,
    adapter_kind: str = "codex",
    exec_cmd: list[str] | None = None,
) -> dict[str, Any]:
    """Estimate coding leaf read/write surface and headroom prospectively before worktree launch."""
    if verify_seconds < 0:
        raise ValueError("--verify-seconds must be >= 0")
    repo_real = repo.resolve()
    existing_files = 0
    existing_lines = 0
    for rel in allowlist:
        p = repo_real / rel
        if p.exists() and not p.is_symlink() and p.is_file():
            existing_files += 1
            existing_lines += _count_file_lines_safe(p)

    recommended_timeout_s = resolve_default_dispatch_timeout(
        adapter_kind, exec_cmd or []
    )
    warnings: list[str] = []
    if len(allowlist) > 10:
        warnings.append(
            f"allowlist spans {len(allowlist)} files; verify this leaf represents one cohesive contract"
        )
    if existing_lines > 3000:
        warnings.append(
            f"existing_lines ({existing_lines}) across allowlisted files is large; consider splitting by submodule"
        )
    if planned_lines is not None and planned_lines > 1000:
        warnings.append(
            f"planned_lines ({planned_lines}) exceeds 800-1000 coding-leaf reassessment range; consider splitting"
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
        "allowlist_files": len(allowlist),
        "existing_files": existing_files,
        "existing_lines": existing_lines,
        "planned_lines": planned_lines,
        "verify_seconds": verify_seconds,
        "recommended_timeout_s": recommended_timeout_s,
        "split_recommended": bool(warnings),
        "warnings": warnings,
    }


def _validate_dispatch_out_file(out_file: Path, wt_path: Path) -> Path:
    resolved_wt = wt_path.resolve()
    parent_real = out_file.parent.resolve()
    candidate_real = parent_real / out_file.name
    if out_file.is_symlink():
        raise ValueError(f"refusing symlinked --out-file: {out_file}")
    if candidate_real == resolved_wt or resolved_wt in candidate_real.parents:
        raise ValueError(
            f"--out-file must stay outside worktree ({resolved_wt}): {out_file}"
        )
    return candidate_real


def _open_excl_private(path: Path) -> Any:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    return os.fdopen(fd, "wb")


def _publish_file_atomic(src_path: Path, dst_path: Path) -> int:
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


def _read_tail_text(path: Path, max_chars: int) -> str:
    try:
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8", errors="replace")[-max_chars:]
    except OSError:
        return ""


def _group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _terminate_process_group(proc: subprocess.Popen[Any], pgid: int) -> None:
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


def normalize_allowlist(raw_paths: list[str]) -> tuple[str, ...]:
    """Validate and normalize relative file allowlist paths; fail closed on escapes/globs."""
    if not raw_paths:
        raise ValueError("allowlist must contain at least one relative file path")
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in raw_paths:
        item = raw.strip()
        if not item:
            raise ValueError("allowlist contains an empty path")
        if any(ch in item for ch in GLOB_CHARS):
            raise ValueError(f"allowlist forbids glob patterns: {item!r}")
        if item.startswith("/") or item.startswith("\\") or "\x00" in item:
            raise ValueError(f"allowlist requires clean relative paths: {item!r}")
        posix = item.replace("\\", "/")
        parts = [p for p in posix.split("/") if p not in ("", ".")]
        if (
            not parts
            or any(p == ".." for p in parts)
            or any(p == ".git" for p in parts)
        ):
            raise ValueError(
                f"allowlist forbids parent traversal or .git paths: {item!r}"
            )
        clean = "/".join(parts)
        if clean not in seen:
            seen.add(clean)
            normalized.append(clean)
    return tuple(normalized)


def check_autonomy(
    cfg: dict[str, Any],
    *,
    needs_edit: bool,
    needs_git: bool,
    allow_edit_flag: bool,
    confirm_git_flag: bool,
) -> None:
    """Enforce worker.toml [human.autonomy] gates; fail closed when confirmation is missing."""
    autonomy = cfg.get("human", {}).get("autonomy", {})
    code_edits = autonomy.get("code_edits", "confirm")
    destructive_or_git = autonomy.get("destructive_or_git", "confirm")
    if needs_edit and code_edits != "auto" and not allow_edit_flag:
        raise PermissionError(
            "worker.toml sets human.autonomy.code_edits='confirm'; pass --allow-edit after human approval"
        )
    if needs_git and destructive_or_git != "auto" and not confirm_git_flag:
        raise PermissionError(
            "worker.toml sets human.autonomy.destructive_or_git='confirm'; "
            "pass --confirm-git after human approval for worktree provisioning/removal"
        )


def resolve_runner(
    cfg: dict[str, Any], runner_id: str | None
) -> tuple[str, dict[str, Any]]:
    runners = cfg.get("runners", {})
    roles = cfg.get("roles", {})
    preferred = roles.get("preferred_workers", [])
    chosen = runner_id or (preferred[0] if preferred else None)
    if not chosen:
        raise ValueError("no runner specified and roles.preferred_workers is empty")
    if chosen not in runners:
        raise ValueError(f"runner {chosen!r} not found in worker.toml [runners]")
    return chosen, runners[chosen]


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
    """Two-phase fail-closed GNU env wrapper parser returning (target_cmd, target_args, env)."""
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
            if not key or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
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
    """Allowlist strictly safe Codex -c overrides (prevent sandbox/hook escapes)."""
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


def build_trusted_write_adapter(
    runner_id: str,
    runner_cfg: dict[str, Any],
    *,
    prompt: str,
    out_file: Path | None = None,
) -> tuple[str, list[str], dict[str, str]]:
    """Derive write-mode command strictly via explicit trusted adapters (fail closed on unknown)."""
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

    target_cmd, target_args, forwarded_env = _unwrap_env_command(
        raw_cmd.strip(), list(raw_args)
    )

    # Adapter 1: DeepSeek Harness (`dsh`)
    if target_cmd == "dsh":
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
        env_out = dict(forwarded_env)
        env_out["DSH_PERMISSION_MODE"] = "workspace-write"
        return ("dsh", ["dsh", "--profile", "headless", "--", prompt], env_out)

    # Adapter 2: OpenAI Codex CLI (`codex`)
    if target_cmd == "codex":
        if not target_args or target_args[0] != "exec":
            raise ValueError("codex runner read_only_args must begin with 'exec'")
        write_cmd = ["codex", "exec", "--ephemeral", "--json", "-s", "workspace-write"]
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
                write_cmd.extend(["-m", model_val])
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
                write_cmd.extend(["-c", normalized_cfg])
                seen_config_keys.add(cfg_key)
                i += 2
                continue
            raise ValueError(f"unsupported codex read_only_args token: {tok!r}")
        if out_file is not None:
            write_cmd.extend(["-o", str(out_file)])
        write_cmd.extend(["--", prompt])
        return ("codex", write_cmd, dict(forwarded_env))

    raise ValueError(
        f"unsupported runner {runner_id!r} (command={target_cmd!r}); "
        "only explicit trusted adapters ('dsh', 'codex') are permitted for write dispatch"
    )


def provision_isolated_dsh_home(
    target_dir: Path, source_dsh_home: Path | None = None
) -> Path:
    """Create an isolated per-worker DSH_HOME avoiding shared cordis.yml and session collisions."""
    src = source_dsh_home or (Path.home() / ".dsh")
    if target_dir.exists():
        shutil.rmtree(target_dir)
    (target_dir / "profiles" / "headless").mkdir(parents=True, exist_ok=True)
    for sub in ("sessions", "storages", "attachments"):
        (target_dir / sub).mkdir(parents=True, exist_ok=True)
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
    return target_dir


def _git(
    cwd: Path, *args: str, check: bool = True
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        check=check,
    )


def _parse_porcelain_z(raw: bytes) -> tuple[list[str], list[str]]:
    """Parse NUL-delimited `git status --porcelain=v1 -z` into (tracked, untracked)."""
    tracked: list[str] = []
    untracked: list[str] = []
    tokens = raw.split(b"\x00")
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if not entry:
            continue
        if len(entry) < 4:
            continue
        xy = entry[:2].decode("utf-8", errors="replace")
        path = entry[3:].decode("utf-8", errors="surrogateescape")
        if xy == "??":
            untracked.append(path)
        else:
            tracked.append(path)
            if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
                if i < len(tokens) and tokens[i]:
                    orig = tokens[i].decode("utf-8", errors="surrogateescape")
                    tracked.append(orig)
                    i += 1
    return tracked, untracked


def audit_worktree(
    worktree: Path,
    base_sha: str,
    allowlist: tuple[str, ...],
    *,
    patch_out: Path | None = None,
) -> dict[str, Any]:
    """Run NUL-safe post-run audit verifying HEAD, allowlist, and file types."""
    allowed_set = set(allowlist)
    violations: list[str] = []

    head_sha = _git(worktree, "rev-parse", "HEAD").stdout.decode("utf-8").strip()
    resolved_base = (
        _git(worktree, "rev-parse", f"{base_sha}^{{commit}}")
        .stdout.decode("utf-8")
        .strip()
    )
    if head_sha != resolved_base:
        violations.append(f"head_drift: expected {resolved_base}, got {head_sha}")

    status_raw = _git(
        worktree, "status", "--porcelain=v1", "-z", "--untracked-files=all"
    ).stdout
    tracked_status, untracked = _parse_porcelain_z(status_raw)

    diff_raw = _git(worktree, "diff", "--name-only", "-z", resolved_base).stdout
    diff_paths = [
        p.decode("utf-8", errors="surrogateescape")
        for p in diff_raw.split(b"\x00")
        if p
    ]

    all_touched = sorted(set(tracked_status) | set(untracked) | set(diff_paths))
    outside = [p for p in all_touched if p not in allowed_set]
    if outside:
        violations.append(f"out_of_allowlist: {outside}")

    # Inspect filesystem type of every touched/untracked path (reject symlinks & special files)
    wt_real = worktree.resolve()
    for rel in all_touched:
        full = worktree / rel
        if not full.exists() and not full.is_symlink():
            continue  # deleted tracked file inside allowlist
        st = os.lstat(full)
        if stat.S_ISLNK(st.st_mode):
            violations.append(f"forbidden_symlink: {rel}")
            continue
        if not stat.S_ISREG(st.st_mode):
            violations.append(f"forbidden_special_file: {rel}")
            continue
        if wt_real not in full.resolve().parents:
            violations.append(f"path_escape: {rel}")

    patch_written = ""
    if patch_out is not None and not violations:
        patch_bytes = _git(worktree, "diff", resolved_base, "--", *allowlist).stdout
        patch_out.parent.mkdir(parents=True, exist_ok=True)
        patch_out.write_bytes(patch_bytes)
        patch_written = str(patch_out)

    return {
        "clean": len(violations) == 0,
        "worktree": str(worktree),
        "base_sha": resolved_base,
        "head_sha": head_sha,
        "allowlist": list(allowlist),
        "touched_files": all_touched,
        "untracked_files": sorted(untracked),
        "violations": violations,
        "patch_out": patch_written,
    }


def cmd_prepare(args: argparse.Namespace) -> int:
    cfg = load_worker_config(Path(args.config))
    check_autonomy(
        cfg,
        needs_edit=False,
        needs_git=True,
        allow_edit_flag=False,
        confirm_git_flag=args.confirm_git,
    )
    allowlist = normalize_allowlist(args.allow)
    repo = Path(args.repo).resolve()
    base_sha = (
        _git(repo, "rev-parse", f"{args.base_ref}^{{commit}}")
        .stdout.decode("utf-8")
        .strip()
    )
    if not SAFE_WORKTREE_NAME_RE.fullmatch(args.name):
        raise ValueError(f"invalid worktree name: {args.name!r}")
    wt_root = Path(
        cfg.get("roles", {}).get("worktree_root", "~/.cache/devcraft/worktrees")
    ).expanduser()
    wt_path = wt_root / args.name
    if wt_path.exists():
        raise FileExistsError(f"worktree path already exists: {wt_path}")
    wt_path.parent.mkdir(parents=True, exist_ok=True)
    _git(repo, "worktree", "add", "--detach", str(wt_path), base_sha)
    print(
        json.dumps(
            {
                "status": "PREPARED",
                "worktree": str(wt_path),
                "base_sha": base_sha,
                "allowlist": list(allowlist),
            },
            indent=2,
        )
    )
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    cfg = load_worker_config(Path(args.config))
    check_autonomy(
        cfg,
        needs_edit=True,
        needs_git=bool(args.create_worktree),
        allow_edit_flag=args.allow_edit,
        confirm_git_flag=args.confirm_git,
    )
    allowlist = normalize_allowlist(args.allow)
    runner_id, runner_cfg = resolve_runner(cfg, args.runner)
    prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    out_file_raw = Path(args.out_file) if args.out_file else None
    # Validate adapter BEFORE provisioning any worktree to prevent orphaned worktrees on failure.
    adapter_kind, exec_cmd, extra_env = build_trusted_write_adapter(
        runner_id, runner_cfg, prompt=prompt, out_file=out_file_raw
    )
    timeout_s = (
        args.timeout
        if args.timeout is not None
        else resolve_default_dispatch_timeout(adapter_kind, exec_cmd)
    )
    if timeout_s <= 0:
        raise ValueError("--timeout must be a positive integer")

    wt_path: Path
    out_file: Path | None = None
    partial_out_file: Path | None = None
    if args.create_worktree:
        repo = Path(args.repo).resolve()
        base_sha = (
            _git(repo, "rev-parse", f"{args.base_ref}^{{commit}}")
            .stdout.decode("utf-8")
            .strip()
        )
        if not SAFE_WORKTREE_NAME_RE.fullmatch(args.create_worktree):
            raise ValueError(f"invalid worktree name: {args.create_worktree!r}")
        wt_root = Path(
            cfg.get("roles", {}).get("worktree_root", "~/.cache/devcraft/worktrees")
        ).expanduser()
        wt_path = wt_root / args.create_worktree
        # Validate --out-file BEFORE creating any worktree so failures leave zero orphans.
        if out_file_raw is not None:
            out_file = _validate_dispatch_out_file(out_file_raw, wt_path)
            partial_out_file = _validate_dispatch_out_file(
                out_file.with_name(f"{out_file.name}.partial"), wt_path
            )
        wt_path.parent.mkdir(parents=True, exist_ok=True)
        _git(repo, "worktree", "add", "--detach", str(wt_path), base_sha)
    else:
        wt_path = Path(args.worktree).resolve()
        base_sha = (
            _git(wt_path, "rev-parse", f"{args.base_ref}^{{commit}}")
            .stdout.decode("utf-8")
            .strip()
        )
        if out_file_raw is not None:
            out_file = _validate_dispatch_out_file(out_file_raw, wt_path)
            partial_out_file = _validate_dispatch_out_file(
                out_file.with_name(f"{out_file.name}.partial"), wt_path
            )

    staging_dir = Path(tempfile.mkdtemp(prefix="devcraft-dispatch-stage-"))
    if os.name == "posix":
        os.chmod(staging_dir, 0o700)
    stdout_log = staging_dir / "stdout.log"
    stderr_log = staging_dir / "stderr.log"
    staged_codex_out = staging_dir / "codex_out.md"

    if out_file is not None and adapter_kind == "codex":
        _, exec_cmd, extra_env = build_trusted_write_adapter(
            runner_id, runner_cfg, prompt=prompt, out_file=staged_codex_out
        )

    env = os.environ.copy()
    if adapter_kind == "codex":
        env.pop("DSH_PERMISSION_MODE", None)
    env.update(extra_env)
    temp_dsh_home: Path | None = None
    if adapter_kind == "dsh" and args.isolate_dsh_home:
        temp_dsh_home = Path(tempfile.mkdtemp(prefix="devcraft-dsh-home-"))
        provision_isolated_dsh_home(temp_dsh_home)
        env["DSH_HOME"] = str(temp_dsh_home)

    rc: int | None = None
    timed_out = False
    cancelled = False
    elapsed_s = 0.0
    stdout_bytes = 0
    retained_partial_bytes = 0
    report_delivered = out_file is None
    saved_partial_path: str | None = None
    salvage_error: str | None = None
    stdout_tail = ""
    stderr_tail = ""

    try:
        rc, timed_out, cancelled, elapsed_s = _run_streaming_with_timeout(
            exec_cmd,
            cwd=wt_path,
            env=env,
            timeout_s=timeout_s,
            stdout_path=stdout_log,
            stderr_path=stderr_log,
        )
        stdout_tail = _read_tail_text(stdout_log, 800)
        stderr_tail = _read_tail_text(stderr_log, 400)
        stdout_bytes = stdout_log.stat().st_size if stdout_log.is_file() else 0
    finally:
        if temp_dsh_home is not None and not args.keep_dsh_home:
            shutil.rmtree(temp_dsh_home, ignore_errors=True)

    patch_out = Path(args.patch_out) if args.patch_out else None
    audit = audit_worktree(wt_path, base_sha, allowlist, patch_out=patch_out)

    try:
        if not timed_out and not cancelled and rc == 0 and audit["clean"]:
            if out_file is not None:
                candidate = stdout_log if adapter_kind == "dsh" else staged_codex_out
                if (
                    candidate.is_file()
                    and not candidate.is_symlink()
                    and candidate.stat().st_size > 0
                ):
                    try:
                        _publish_file_atomic(candidate, out_file)
                        report_delivered = True
                    except OSError as exc:
                        report_delivered = False
                        salvage_error = f"failed publishing out_file: {exc}"
                else:
                    report_delivered = False
        else:
            report_delivered = False
            if out_file is not None and partial_out_file is not None:
                try:
                    source = (
                        staged_codex_out
                        if (
                            adapter_kind == "codex"
                            and staged_codex_out.is_file()
                            and staged_codex_out.stat().st_size > 0
                        )
                        else stdout_log
                    )
                    if source.is_file() and not source.is_symlink():
                        retained_partial_bytes = _publish_file_atomic(
                            source, partial_out_file
                        )
                        saved_partial_path = str(partial_out_file)
                except OSError as exc:
                    salvage_error = f"failed writing partial output: {exc}"
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)

    if timed_out:
        status = "TIMEOUT"
    elif cancelled:
        status = "CANCELLED"
    elif rc == 0 and audit["clean"] and report_delivered:
        status = "OK"
    else:
        status = "ERROR"

    result: dict[str, Any] = {
        "status": status,
        "timed_out": timed_out,
        "cancelled": cancelled,
        "runner_id": runner_id,
        "adapter": adapter_kind,
        "timeout_s": timeout_s,
        "elapsed_s": elapsed_s,
        "returncode": rc,
        "out_file": str(out_file) if out_file is not None else None,
        "report_delivered": report_delivered,
        "stdout_bytes": stdout_bytes,
        "retained_partial_bytes": retained_partial_bytes,
        "partial_out_path": saved_partial_path,
        "salvage_error": salvage_error,
        "audit": audit,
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
    allowlist = normalize_allowlist(args.allow)
    adapter_kind = args.adapter
    exec_cmd: list[str] = []
    if args.runner:
        cfg = load_worker_config(Path(args.config))
        runner_id, runner_cfg = resolve_runner(cfg, args.runner)
        adapter_kind, exec_cmd, _ = build_trusted_write_adapter(
            runner_id, runner_cfg, prompt="preflight"
        )
    report = estimate_dispatch_scope(
        Path(args.repo),
        allowlist,
        planned_lines=args.planned_lines,
        verify_seconds=args.verify_seconds,
        adapter_kind=adapter_kind,
        exec_cmd=exec_cmd,
    )
    print(json.dumps(report, indent=2))
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    allowlist = normalize_allowlist(args.allow)
    wt = Path(args.worktree).resolve()
    patch_out = Path(args.patch_out) if args.patch_out else None
    audit = audit_worktree(wt, args.base_sha, allowlist, patch_out=patch_out)
    print(json.dumps(audit, indent=2))
    return 0 if audit["clean"] else 1


def cmd_cleanup(args: argparse.Namespace) -> int:
    cfg = load_worker_config(Path(args.config))
    check_autonomy(
        cfg,
        needs_edit=False,
        needs_git=True,
        allow_edit_flag=False,
        confirm_git_flag=args.confirm_git,
    )
    repo = Path(args.repo).resolve()
    wt = Path(args.worktree).resolve()
    if not args.force:
        st = _git(wt, "status", "--porcelain=v1", "-z", check=False).stdout
        if st:
            raise RuntimeError(
                f"refusing to remove dirty worktree {wt} without --force; preserve failed worktrees or audit first"
            )
    rm_args = ["worktree", "remove"]
    if args.force:
        rm_args.append("--force")
    rm_args.append(str(wt))
    _git(repo, *rm_args)
    _git(repo, "worktree", "prune")
    print(json.dumps({"status": "REMOVED", "worktree": str(wt)}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Bounded worktree leaf dispatch helper for devcraft."
    )
    p.add_argument(
        "--config", default=str(default_worker_toml()), help="Path to worker.toml"
    )
    sub = p.add_subparsers(dest="command", required=True)

    sp_prep = sub.add_parser(
        "prepare", help="Create a detached git worktree at pinned BASE_SHA."
    )
    sp_prep.add_argument("--repo", required=True)
    sp_prep.add_argument("--base-ref", default="HEAD")
    sp_prep.add_argument("--name", required=True)
    sp_prep.add_argument("--allow", action="append", required=True)
    sp_prep.add_argument("--confirm-git", action="store_true")
    sp_prep.set_defaults(func=cmd_prepare)

    sp_run = sub.add_parser(
        "run", help="Run a trusted write-mode adapter and audit worktree diff."
    )
    sp_run.add_argument("--worktree", help="Existing detached worktree path")
    sp_run.add_argument(
        "--create-worktree", help="Optional new worktree name under worktree_root"
    )
    sp_run.add_argument(
        "--repo", default=".", help="Source repo when --create-worktree is set"
    )
    sp_run.add_argument("--base-ref", default="HEAD")
    sp_run.add_argument(
        "--runner",
        default=None,
        help="Runner ID from worker.toml (default: preferred_workers[0])",
    )
    sp_run.add_argument("--prompt-file", required=True)
    sp_run.add_argument("--allow", action="append", required=True)
    sp_run.add_argument("--out-file", default=None)
    sp_run.add_argument("--patch-out", default=None)
    sp_run.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="Hard timeout in seconds (defaults by runner: codex max/xhigh=1800, codex=900, dsh=600)",
    )
    sp_run.add_argument("--isolate-dsh-home", action="store_true", default=True)
    sp_run.add_argument(
        "--no-isolate-dsh-home", dest="isolate_dsh_home", action="store_false"
    )
    sp_run.add_argument("--keep-dsh-home", action="store_true")
    sp_run.add_argument("--allow-edit", action="store_true")
    sp_run.add_argument("--confirm-git", action="store_true")
    sp_run.set_defaults(func=cmd_run)

    sp_aud = sub.add_parser(
        "audit", help="Run standalone NUL-safe allowlist & symlink audit."
    )
    sp_aud.add_argument("--worktree", required=True)
    sp_aud.add_argument("--base-sha", required=True)
    sp_aud.add_argument("--allow", action="append", required=True)
    sp_aud.add_argument("--patch-out", default=None)
    sp_aud.set_defaults(func=cmd_audit)

    sp_cln = sub.add_parser(
        "cleanup", help="Remove an audited worktree and prune git worktree metadata."
    )
    sp_cln.add_argument("--repo", required=True)
    sp_cln.add_argument("--worktree", required=True)
    sp_cln.add_argument("--force", action="store_true")
    sp_cln.add_argument("--confirm-git", action="store_true")
    sp_cln.set_defaults(func=cmd_cleanup)

    sp_pre = sub.add_parser(
        "preflight",
        help="Estimate coding leaf read/write surface against runner leaf-sizing budgets.",
    )
    sp_pre.add_argument("--repo", default=".", help="Target repository directory")
    sp_pre.add_argument("--allow", action="append", required=True)
    sp_pre.add_argument("--planned-lines", type=int, default=None)
    sp_pre.add_argument("--verify-seconds", type=int, default=0)
    sp_pre.add_argument("--runner", default=None)
    sp_pre.add_argument("--adapter", choices=("codex", "dsh"), default="codex")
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
        FileExistsError,
        RuntimeError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
    ) as exc:
        print(f"dispatch_worker: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
