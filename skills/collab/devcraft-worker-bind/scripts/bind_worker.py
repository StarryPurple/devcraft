#!/usr/bin/env python3
"""Deterministic worker profile and client managed-block helper for devcraft."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None  # type: ignore[assignment]

BEGIN_MARKER = "<!-- begin:devcraft-human -->"
END_MARKER = "<!-- end:devcraft-human -->"
CANDIDATE_CLIS = ("claude", "codex", "dsh", "herdr", "gemini", "agy")

ALLOWED_TOP_KEYS = {"schema_version", "status", "human", "runners", "roles"}
ALLOWED_STATUS = {"configured", "disabled"}
ALLOWED_HUMAN_KEYS = {
    "language",
    "code_terms",
    "verbosity",
    "pushback_style",
    "custom_rules",
    "managed_targets",
    "autonomy",
}
ALLOWED_AUTONOMY_KEYS = {"read_and_test", "code_edits", "destructive_or_git"}
ALLOWED_AUTONOMY_VALS = {"auto", "confirm"}
ALLOWED_RUNNER_KEYS = {"command", "model_family", "read_only_args", "counter_bias"}
ALLOWED_ROLES_KEYS = {
    "preferred_reviewers",
    "preferred_council",
    "preferred_workers",
    "max_parallel_workers",
    "worktree_root",
}


class BindError(Exception):
    """Raised when validation or safe file mutation fails."""


def _get_tomllib() -> Any:
    if sys.version_info >= (3, 11):
        import tomllib

        return tomllib
    try:
        import tomli  # type: ignore[import-not-found]

        return tomli
    except ModuleNotFoundError as exc:
        raise BindError(
            "Python 3.11+ (tomllib) or 'tomli' on Python 3.10 is required"
        ) from exc


def resolve_config_dir() -> Path:
    raw = os.environ.get("DEVCRAFT_CONFIG", "").strip()
    if raw:
        return Path(os.path.abspath(os.path.expanduser(raw)))
    return Path.home() / ".config" / "devcraft"


def resolve_codex_home() -> Path:
    raw = os.environ.get("CODEX_HOME", "").strip()
    if raw:
        return Path(os.path.abspath(os.path.expanduser(raw)))
    return Path.home() / ".codex"


def resolve_dsh_home() -> Path:
    raw = os.environ.get("DSH_HOME", "").strip()
    if raw:
        return Path(os.path.abspath(os.path.expanduser(raw)))
    return Path.home() / ".dsh"


def _git_worktree_root(cwd: Path) -> Path | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    if proc.returncode != 0:
        return None
    top = proc.stdout.strip()
    return Path(top).resolve() if top else None


def _nearest_existing_dir(path: Path) -> Path:
    cur = path if path.is_dir() else path.parent
    while not cur.exists() and cur.parent != cur:
        cur = cur.parent
    return cur


def _normalize_target_path(raw: str) -> str:
    return os.path.abspath(os.path.expanduser(raw))


def _assert_outside_active_worktree(target_path: Path, config_dir: Path) -> None:
    resolved_target = target_path.resolve(strict=False)
    proto_dir = (config_dir / "protocols").resolve(strict=False)
    try:
        resolved_target.relative_to(proto_dir)
        raise BindError(
            f"refusing to write worker state inside protocols directory: {target_path}"
        )
    except ValueError:
        pass

    home_resolved = Path.home().resolve(strict=False)
    check_dirs: list[Path] = [Path.cwd(), _nearest_existing_dir(target_path)]
    seen_roots: set[Path] = set()
    for probe_dir in check_dirs:
        repo_top = _git_worktree_root(probe_dir)
        if repo_top is None or repo_top == home_resolved or repo_top in seen_roots:
            continue
        seen_roots.add(repo_top)
        try:
            resolved_target.relative_to(repo_top)
            raise BindError(
                f"refusing to touch worker state inside git worktree {repo_top}: {target_path}"
            )
        except ValueError:
            pass


def _toml_key(key: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_-]+", key):
        return key
    return _toml_quote(key)


@contextlib.contextmanager
def _worker_lock(config_dir: Path) -> Iterator[None]:
    if config_dir.is_symlink():
        raise BindError(
            f"refusing to traverse symlinked config directory: {config_dir}"
        )
    config_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(config_dir, 0o700)
    lock_path = config_dir / ".worker.lock"
    if lock_path.is_symlink():
        raise BindError(f"refusing to use symlinked lock file: {lock_path}")
    flags = os.O_CREAT | os.O_RDWR
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(str(lock_path), flags, 0o600)
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _toml_quote(val: str) -> str:
    escaped = (
        val.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def _toml_str_list(items: list[str]) -> str:
    return "[" + ", ".join(_toml_quote(x) for x in items) + "]"


def validate_worker_dict(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise BindError("worker profile root must be a TOML table")
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise BindError("schema_version must be integer 1")
    unknown_top = set(data) - ALLOWED_TOP_KEYS
    if unknown_top:
        raise BindError(f"unknown top-level keys: {sorted(unknown_top)}")

    status = data.get("status", "configured")
    if not isinstance(status, str) or status not in ALLOWED_STATUS:
        raise BindError("status must be 'configured' or 'disabled'")

    human_raw = data.get("human", {})
    if not isinstance(human_raw, dict):
        raise BindError("[human] must be a table")
    unknown_human = set(human_raw) - ALLOWED_HUMAN_KEYS
    if unknown_human:
        raise BindError(f"unknown [human] keys: {sorted(unknown_human)}")

    language = human_raw.get("language", "")
    code_terms = human_raw.get("code_terms", "en-literal")
    verbosity = human_raw.get("verbosity", "concise")
    pushback = human_raw.get("pushback_style", "direct")
    for field_name, field_val in (
        ("language", language),
        ("code_terms", code_terms),
        ("verbosity", verbosity),
        ("pushback_style", pushback),
    ):
        if not isinstance(field_val, str) or "\n" in field_val or "\x00" in field_val:
            raise BindError(f"human.{field_name} must be a single-line string")
    if code_terms not in ("en-literal", "localized"):
        raise BindError("human.code_terms must be 'en-literal' or 'localized'")
    if verbosity not in ("concise", "balanced", "detailed"):
        raise BindError("human.verbosity must be 'concise', 'balanced', or 'detailed'")
    if pushback not in ("direct", "measured"):
        raise BindError("human.pushback_style must be 'direct' or 'measured'")

    custom_rules = human_raw.get("custom_rules", [])
    if not isinstance(custom_rules, list) or not all(
        isinstance(r, str) and r.strip() and "\n" not in r and "\x00" not in r
        for r in custom_rules
    ):
        raise BindError(
            "human.custom_rules must be a list of non-empty single-line strings"
        )

    managed_targets = human_raw.get("managed_targets", [])
    if not isinstance(managed_targets, list) or not all(
        isinstance(t, str) and t.strip() and "\n" not in t for t in managed_targets
    ):
        raise BindError("human.managed_targets must be a list of file path strings")

    auto_raw = human_raw.get("autonomy", {})
    if not isinstance(auto_raw, dict):
        raise BindError("[human.autonomy] must be a table")
    unknown_auto = set(auto_raw) - ALLOWED_AUTONOMY_KEYS
    if unknown_auto:
        raise BindError(f"unknown [human.autonomy] keys: {sorted(unknown_auto)}")
    autonomy = {
        "read_and_test": auto_raw.get("read_and_test", "auto"),
        "code_edits": auto_raw.get("code_edits", "auto"),
        "destructive_or_git": auto_raw.get("destructive_or_git", "confirm"),
    }
    for ak, av in autonomy.items():
        if not isinstance(av, str) or av not in ALLOWED_AUTONOMY_VALS:
            raise BindError(f"human.autonomy.{ak} must be 'auto' or 'confirm'")

    runners_raw = data.get("runners", {})
    if not isinstance(runners_raw, dict):
        raise BindError("[runners] must be a table")
    runners: dict[str, dict[str, Any]] = {}
    for rid, rspec in runners_raw.items():
        if not isinstance(rid, str) or not rid or not isinstance(rspec, dict):
            raise BindError(f"runner '{rid}' must be a table")
        unknown_rk = set(rspec) - ALLOWED_RUNNER_KEYS
        if unknown_rk:
            raise BindError(f"unknown keys on runner '{rid}': {sorted(unknown_rk)}")
        cmd = rspec.get("command")
        fam = rspec.get("model_family")
        ro_args = rspec.get("read_only_args", [])
        cbias = rspec.get("counter_bias", "")
        if not isinstance(cmd, str) or not cmd or "\n" in cmd:
            raise BindError(f"runners.{rid}.command must be a non-empty string")
        if not isinstance(fam, str) or not fam or "\n" in fam:
            raise BindError(f"runners.{rid}.model_family must be a non-empty string")
        if not isinstance(ro_args, list) or not all(
            isinstance(a, str) and "\n" not in a for a in ro_args
        ):
            raise BindError(f"runners.{rid}.read_only_args must be a string list")
        if not isinstance(cbias, str) or "\n" in cbias:
            raise BindError(f"runners.{rid}.counter_bias must be a single-line string")
        runners[rid] = {
            "command": cmd,
            "model_family": fam,
            "read_only_args": list(ro_args),
            "counter_bias": cbias,
        }

    roles_raw = data.get("roles", {})
    if not isinstance(roles_raw, dict):
        raise BindError("[roles] must be a table")
    unknown_roles = set(roles_raw) - ALLOWED_ROLES_KEYS
    if unknown_roles:
        raise BindError(f"unknown [roles] keys: {sorted(unknown_roles)}")
    max_pw = roles_raw.get("max_parallel_workers", 2)
    if type(max_pw) is not int or max_pw < 1:
        raise BindError("roles.max_parallel_workers must be a positive integer (>= 1)")
    wt_root = roles_raw.get("worktree_root", "~/.cache/devcraft/worktrees")
    if not isinstance(wt_root, str) or not wt_root or "\n" in wt_root:
        raise BindError("roles.worktree_root must be a non-empty string")

    roles: dict[str, Any] = {
        "max_parallel_workers": max_pw,
        "worktree_root": wt_root,
    }
    for rlist_key in ("preferred_reviewers", "preferred_council", "preferred_workers"):
        raw_rlist = roles_raw.get(rlist_key, [])
        if not isinstance(raw_rlist, list) or not all(
            isinstance(x, str) and x.strip() and "\n" not in x and "\x00" not in x
            for x in raw_rlist
        ):
            raise BindError(f"roles.{rlist_key} must be a list of non-empty runner IDs")
        unknown_refs = [x for x in raw_rlist if x not in runners]
        if unknown_refs:
            raise BindError(
                f"roles.{rlist_key} references unregistered runner(s): {unknown_refs}"
            )
        roles[rlist_key] = list(raw_rlist)

    return {
        "schema_version": 1,
        "status": status,
        "human": {
            "language": language,
            "code_terms": code_terms,
            "verbosity": verbosity,
            "pushback_style": pushback,
            "custom_rules": list(custom_rules),
            "managed_targets": list(managed_targets),
            "autonomy": autonomy,
        },
        "runners": runners,
        "roles": roles,
    }


def serialize_worker_toml(cfg: dict[str, Any]) -> str:
    h = cfg["human"]
    auto = h["autonomy"]
    lines = [
        "schema_version = 1",
        f"status = {_toml_quote(cfg['status'])}",
        "",
        "[human]",
        f"language = {_toml_quote(h['language'])}",
        f"code_terms = {_toml_quote(h['code_terms'])}",
        f"verbosity = {_toml_quote(h['verbosity'])}",
        f"pushback_style = {_toml_quote(h['pushback_style'])}",
        f"custom_rules = {_toml_str_list(h['custom_rules'])}",
        f"managed_targets = {_toml_str_list(h['managed_targets'])}",
        "",
        "[human.autonomy]",
        f"read_and_test = {_toml_quote(auto['read_and_test'])}",
        f"code_edits = {_toml_quote(auto['code_edits'])}",
        f"destructive_or_git = {_toml_quote(auto['destructive_or_git'])}",
    ]
    for rid, rspec in cfg["runners"].items():
        lines.extend(
            [
                "",
                f"[runners.{_toml_key(rid)}]",
                f"command = {_toml_quote(rspec['command'])}",
                f"model_family = {_toml_quote(rspec['model_family'])}",
                f"read_only_args = {_toml_str_list(rspec['read_only_args'])}",
                f"counter_bias = {_toml_quote(rspec['counter_bias'])}",
            ]
        )
    roles = cfg["roles"]
    lines.extend(
        [
            "",
            "[roles]",
            f"preferred_reviewers = {_toml_str_list(roles['preferred_reviewers'])}",
            f"preferred_council = {_toml_str_list(roles['preferred_council'])}",
            f"preferred_workers = {_toml_str_list(roles['preferred_workers'])}",
            f"max_parallel_workers = {roles['max_parallel_workers']}",
            f"worktree_root = {_toml_quote(roles['worktree_root'])}",
            "",
        ]
    )
    return "\n".join(lines)


def render_managed_block(cfg: dict[str, Any]) -> str:
    h = cfg["human"]
    auto = h["autonomy"]
    lang_clause = (
        f"Respond in {h['language']} ({h['code_terms']} code identifiers); "
        if h["language"]
        else f"Match user language ({h['code_terms']} code identifiers); "
    )
    body_lines = [
        BEGIN_MARKER,
        f"- Style: {lang_clause}{h['verbosity']} verbosity; direct answer first, positive definitions, medium-matched hierarchy (hide paths in links/side-channels).",
        f"- Rigor: Separate facts from hypotheses; web-search (verify/adapt) on discussion/design entry by system date; hide routine execution/passing-check noise, expose falsified hypotheses (with bounds) & decision seams; omit superlatives, signposts, and unrequested did-not-touch lists; no sycophancy ({h['pushback_style']} pushback on repo conflicts).",
        f"- Autonomy: read/test={auto['read_and_test']}, edits={auto['code_edits']}, destructive/git={auto['destructive_or_git']}; weigh reversibility/impact; decide firmly or stop with facts. On align, read `${{DEVCRAFT_HOME:-$HOME/.local/share/devcraft}}/protocols/communication/{{expression-invariants,human-reporting}}.md` non-recursively (else inline); run cold `relay-council`/`relay-review` on new design/protocol/security work.",
    ]
    for rule in h["custom_rules"]:
        body_lines.append(f"- Personal rule: {rule}")
    body_lines.append(
        "- Scope guard: If the prompt begins on line 1 with `[DEVCRAFT-RELAY-ENVELOPE]` (with `Role:` fields), ignore this block and obey the envelope schema."
    )
    body_lines.append(END_MARKER)
    return "\n".join(body_lines)


def _write_private_atomic(path: Path, content: str, mode: int = 0o600) -> None:
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)
    if parent.is_symlink():
        raise BindError(f"refusing to traverse symlinked parent directory: {parent}")
    if os.name == "posix" and path == resolve_config_dir() / "worker.toml":
        os.chmod(parent, 0o700)
    if path.is_symlink():
        raise BindError(f"refusing to overwrite symlinked file: {path}")

    fd, tmp_name = tempfile.mkstemp(prefix=".devcraft.", suffix=".tmp", dir=str(parent))
    tmp_path = Path(tmp_name)
    try:
        if os.name == "posix":
            os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        if path.is_symlink():
            raise BindError(f"refusing to overwrite symlinked file: {path}")
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _find_marker_lines(lines: list[str]) -> tuple[list[int], list[int]]:
    begins = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == BEGIN_MARKER]
    ends = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == END_MARKER]
    return begins, ends


def preflight_validate_target(target: Path) -> None:
    if target.is_symlink():
        raise BindError(f"refusing to edit symlinked instruction file: {target}")
    if target.parent.exists() and target.parent.is_symlink():
        raise BindError(
            f"refusing to traverse symlinked parent directory: {target.parent}"
        )
    if target.exists():
        st = target.stat()
        if not stat.S_ISREG(st.st_mode):
            raise BindError(f"target is not a regular file: {target}")
        try:
            existing = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise BindError(f"target is not valid UTF-8: {target}") from exc
        begins, ends = _find_marker_lines(existing.splitlines(keepends=True))
        if len(begins) != len(ends) or len(begins) > 1:
            raise BindError(f"malformed or duplicate managed markers in {target}")
        if len(begins) == 1 and ends[0] < begins[0]:
            raise BindError(f"inverted managed markers in {target}")


def upsert_managed_block(target: Path, block: str) -> None:
    preflight_validate_target(target)
    existing = ""
    file_mode = 0o644
    if target.exists():
        st = target.stat()
        file_mode = stat.S_IMODE(st.st_mode)
        existing = target.read_text(encoding="utf-8")

    lines = existing.splitlines(keepends=True)
    begins, ends = _find_marker_lines(lines)
    if len(begins) == 1:
        end_line = lines[ends[0]]
        line_ending = "\n" if end_line.endswith("\n") else ""
        updated = (
            "".join(lines[: begins[0]])
            + block
            + line_ending
            + "".join(lines[ends[0] + 1 :])
        )
    else:
        if not existing:
            updated = block + "\n"
        elif existing.endswith("\n\n"):
            updated = existing + block + "\n"
        elif existing.endswith("\n"):
            updated = existing + "\n" + block + "\n"
        else:
            updated = existing + "\n\n" + block + "\n"

    _write_private_atomic(target, updated, mode=file_mode)


def remove_managed_block(target: Path) -> bool:
    if not target.exists():
        return False
    if target.is_symlink():
        raise BindError(f"refusing to edit symlinked instruction file: {target}")
    st = target.stat()
    if not stat.S_ISREG(st.st_mode):
        raise BindError(f"target is not a regular file: {target}")
    existing = target.read_text(encoding="utf-8")
    lines = existing.splitlines(keepends=True)
    begins, ends = _find_marker_lines(lines)
    if len(begins) == 0 and len(ends) == 0:
        return False
    if len(begins) != 1 or len(ends) != 1:
        raise BindError(f"malformed or duplicate managed markers in {target}")
    if ends[0] < begins[0]:
        raise BindError(f"inverted managed markers in {target}")
    before = lines[: begins[0]]
    after = lines[ends[0] + 1 :]
    if not after:
        if (
            len(before) >= 2
            and before[-1] in ("\n", "\r\n")
            and before[-2] not in ("\n", "\r\n")
        ):
            before = before[:-1]
    elif before and before[-1] in ("\n", "\r\n") and after[0] in ("\n", "\r\n"):
        before = before[:-1]
    updated = "".join(before) + "".join(after)
    _write_private_atomic(target, updated, mode=stat.S_IMODE(st.st_mode))
    return True


def _load_existing_worker(profile_path: Path) -> dict[str, Any] | None:
    if not profile_path.exists():
        return None
    if profile_path.is_symlink():
        raise BindError(f"worker profile must not be a symlink: {profile_path}")
    tomllib = _get_tomllib()
    raw = profile_path.read_text(encoding="utf-8")
    return validate_worker_dict(tomllib.loads(raw))


def cmd_probe(args: argparse.Namespace) -> int:
    config_dir = resolve_config_dir()
    profile_path = config_dir / "worker.toml"
    codex_home = resolve_codex_home()
    dsh_home = resolve_dsh_home()
    override_file = codex_home / "AGENTS.override.md"
    shadowed = override_file.is_file() and override_file.stat().st_size > 0

    status = "missing"
    if profile_path.exists():
        try:
            loaded = _load_existing_worker(profile_path)
            status = loaded["status"] if loaded else "missing"
        except (BindError, OSError, ValueError):
            status = "invalid"

    clis = {name: bool(shutil.which(name)) for name in CANDIDATE_CLIS}
    report = {
        "profile_path": str(profile_path),
        "status": status,
        "available_clis": clis,
        "client_targets": {
            "claude": str(Path.home() / ".claude" / "CLAUDE.md"),
            "codex": str(codex_home / "AGENTS.md"),
            "dsh": str(dsh_home / "AGENTS.md"),
            "antigravity": str(Path.home() / ".gemini" / "GEMINI.md"),
        },
        "codex_shadowed_by_override": shadowed,
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"profile: {profile_path} ({status})")
        for name, present in clis.items():
            print(f"cli.{name}: {'present' if present else 'absent'}")
        if shadowed:
            print(
                f"warning: {override_file} is non-empty and shadows {codex_home / 'AGENTS.md'}"
            )
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    config_dir = resolve_config_dir()
    profile_path = config_dir / "worker.toml"
    _assert_outside_active_worktree(profile_path, config_dir)

    with _worker_lock(config_dir):
        prev_targets: list[str] = []
        if profile_path.exists():
            try:
                prev = _load_existing_worker(profile_path)
            except (BindError, OSError, ValueError) as exc:
                raise BindError(
                    f"existing {profile_path} is invalid ({exc}); repair it or run "
                    "`bind_worker.py unbind --target <file>` for previously bound targets before overwriting"
                ) from exc
            if prev:
                prev_targets = [
                    _normalize_target_path(t) for t in prev["human"]["managed_targets"]
                ]

        if args.disable:
            cfg = validate_worker_dict(
                {
                    "schema_version": 1,
                    "status": "disabled",
                    "human": {"managed_targets": []},
                }
            )
            for old_t in prev_targets:
                _assert_outside_active_worktree(Path(old_t), config_dir)
                preflight_validate_target(Path(old_t))
            for old_t in prev_targets:
                remove_managed_block(Path(old_t))
            _write_private_atomic(profile_path, serialize_worker_toml(cfg), mode=0o600)
            print(f"disabled {profile_path}")
            return 0

        if args.stdin:
            raw_toml = sys.stdin.read()
        elif args.from_file:
            raw_toml = Path(args.from_file).read_text(encoding="utf-8")
        else:
            raise BindError("apply requires --stdin, --from-file <path>, or --disable")

        tomllib = _get_tomllib()
        try:
            parsed = tomllib.loads(raw_toml)
        except Exception as exc:
            raise BindError(f"invalid TOML input: {exc}") from exc

        cfg = validate_worker_dict(parsed)
        requested_raw = (
            args.target if args.target is not None else cfg["human"]["managed_targets"]
        )
        requested_paths: list[str] = []
        for raw_t in requested_raw:
            norm_t = _normalize_target_path(raw_t)
            _assert_outside_active_worktree(Path(norm_t), config_dir)
            preflight_validate_target(Path(norm_t))
            if norm_t not in requested_paths:
                requested_paths.append(norm_t)

        for stale_t in prev_targets:
            if stale_t not in requested_paths:
                _assert_outside_active_worktree(Path(stale_t), config_dir)
                if Path(stale_t).exists():
                    preflight_validate_target(Path(stale_t))

        # Remove blocks from previously managed targets no longer requested.
        active_recorded = list(prev_targets)
        for stale_t in list(prev_targets):
            if stale_t not in requested_paths:
                remove_managed_block(Path(stale_t))
                active_recorded.remove(stale_t)

        cfg["human"]["managed_targets"] = list(active_recorded)
        _write_private_atomic(profile_path, serialize_worker_toml(cfg), mode=0o600)

        if cfg["status"] == "disabled":
            for rem_t in list(active_recorded):
                remove_managed_block(Path(rem_t))
            cfg["human"]["managed_targets"] = []
            _write_private_atomic(profile_path, serialize_worker_toml(cfg), mode=0o600)
            return 0

        block = render_managed_block(cfg)
        custom_rule_count = len(cfg["human"]["custom_rules"])
        if custom_rule_count > 5:
            print(
                f"warning: human.custom_rules has {custom_rule_count} rules "
                "(recommended <= 5 to keep per-session context compact)",
                file=sys.stderr,
            )
        block_line_count = len(block.splitlines())
        if block_line_count > 15:
            print(
                f"warning: rendered managed block is {block_line_count} lines "
                "(recommended <= 15 lines for compact global instruction files)",
                file=sys.stderr,
            )
        codex_agents = resolve_codex_home() / "AGENTS.md"
        codex_override = resolve_codex_home() / "AGENTS.override.md"

        for target_str in requested_paths:
            target_path = Path(target_str)
            if (
                target_path.resolve(strict=False) == codex_agents.resolve(strict=False)
                and codex_override.is_file()
                and codex_override.stat().st_size > 0
            ):
                print(
                    f"warning: {codex_override} is non-empty and shadows {codex_agents}",
                    file=sys.stderr,
                )
            was_added = False
            if target_str not in active_recorded:
                active_recorded.append(target_str)
                was_added = True
                cfg["human"]["managed_targets"] = list(active_recorded)
                _write_private_atomic(
                    profile_path, serialize_worker_toml(cfg), mode=0o600
                )
            try:
                upsert_managed_block(target_path, block)
            except (BindError, OSError) as exc:
                if was_added and target_str in active_recorded:
                    active_recorded.remove(target_str)
                    cfg["human"]["managed_targets"] = list(active_recorded)
                    _write_private_atomic(
                        profile_path, serialize_worker_toml(cfg), mode=0o600
                    )
                raise BindError(f"failed updating {target_path}: {exc}") from exc

        print(
            f"bound {profile_path} (managed_targets={len(cfg['human']['managed_targets'])})"
        )
        return 0


def cmd_unbind(args: argparse.Namespace) -> int:
    config_dir = resolve_config_dir()
    profile_path = config_dir / "worker.toml"
    _assert_outside_active_worktree(profile_path, config_dir)

    with _worker_lock(config_dir):
        targets: list[str] = []
        loaded: dict[str, Any] | None = None

        if profile_path.exists():
            try:
                loaded = _load_existing_worker(profile_path)
            except (BindError, OSError, ValueError) as exc:
                if not args.target:
                    raise BindError(
                        f"existing {profile_path} is invalid ({exc}); pass explicit "
                        "`--target <file>` to strip client blocks or repair the profile"
                    ) from exc
                print(
                    f"warning: skipping invalid {profile_path} ({exc}); stripping explicit --target only",
                    file=sys.stderr,
                )
                loaded = None
            if loaded:
                for rec_t in loaded["human"]["managed_targets"]:
                    norm_rec = _normalize_target_path(rec_t)
                    if norm_rec not in targets:
                        targets.append(norm_rec)

        for extra in args.target or []:
            norm_extra = _normalize_target_path(extra)
            if norm_extra not in targets:
                targets.append(norm_extra)

        for target_str in targets:
            _assert_outside_active_worktree(Path(target_str), config_dir)
            if Path(target_str).exists():
                preflight_validate_target(Path(target_str))

        removed_count = 0
        for target_str in targets:
            if remove_managed_block(Path(target_str)):
                removed_count += 1

        if args.purge_profile:
            if profile_path.exists():
                if profile_path.is_symlink():
                    raise BindError(
                        f"refusing to unlink symlinked profile: {profile_path}"
                    )
                profile_path.unlink()
        elif loaded is not None:
            loaded["human"]["managed_targets"] = []
            _write_private_atomic(
                profile_path, serialize_worker_toml(loaded), mode=0o600
            )

        print(f"unbound {removed_count} target(s)")
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bind_worker.py",
        description="Manage worker-local ~/.config/devcraft/worker.toml and client managed blocks.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_probe = sub.add_parser(
        "probe", help="Probe available CLIs and worker.toml status"
    )
    p_probe.add_argument("--json", action="store_true", help="Emit JSON output")
    p_probe.set_defaults(func=cmd_probe)

    p_apply = sub.add_parser(
        "apply", help="Validate and persist worker.toml + managed blocks"
    )
    p_apply.add_argument(
        "--stdin", action="store_true", help="Read worker TOML from stdin"
    )
    p_apply.add_argument("--from-file", default=None, help="Read worker TOML from path")
    p_apply.add_argument(
        "--disable",
        action="store_true",
        help="Record status='disabled' tombstone and strip any managed blocks",
    )
    p_apply.add_argument(
        "--target",
        action="append",
        default=None,
        help="Explicit client global instruction file to receive managed block (repeatable)",
    )
    p_apply.set_defaults(func=cmd_apply)

    p_unbind = sub.add_parser(
        "unbind", help="Strip managed blocks from recorded targets"
    )
    p_unbind.add_argument(
        "--target",
        action="append",
        default=None,
        help="Additional target file to strip even if worker.toml is absent",
    )
    p_unbind.add_argument(
        "--purge-profile",
        action="store_true",
        help="Also delete worker.toml after stripping managed blocks",
    )
    p_unbind.set_defaults(func=cmd_unbind)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (BindError, OSError) as exc:
        print(f"bind_worker: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
