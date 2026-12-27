#!/usr/bin/env python3
"""Zero-dependency reference resolver and CLI doctor for devcraft-env.

Implements docs/env-contract-spec.md with single-resolver parity between
application code and headless pre-flight checks (local, SLURM, containers).
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any


def _get_tomllib() -> Any:
    if sys.version_info >= (3, 11):
        import tomllib

        return tomllib
    try:
        import tomli  # type: ignore[import-not-found]

        return tomli
    except ModuleNotFoundError as exc:
        raise ImportError(
            "devcraft-env requires Python 3.11+ (stdlib tomllib) or 'tomli' on Python 3.10 for TOML files"
        ) from exc


SCHEMA_VERSION = 1
RESOURCE_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
DOTENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
URL_CRED_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s@]+:[^/\s@]*@")

ALLOWED_ROOT_KEYS = {"schema_version", "docs", "env"}
ALLOWED_CONTRACT_KEYS = {"consumer", "resources"}
ALLOWED_CONSUMER_KEYS = {"mode", "owner_path", "symlink_root"}
ALLOWED_RESOURCE_KEYS = {
    "type",
    "required",
    "sensitive",
    "role",
    "access",
    "groups",
    "consumer_key",
    "description",
    "markers",
    "allow_external_marker_symlinks",
    "sha256",
    "verify_hash",
    "verify_executable",
    "upstream",
    "revision",
    "symlink_path",
}
ALLOWED_RESOURCE_TYPES = {"string", "file", "directory"}
ALLOWED_ROLES = {"secret", "env", "model", "dataset", "asset", "config", "runtime"}
ALLOWED_ACCESS_MODES = {"read-only", "read-write"}
ALLOWED_PROFILE_KEYS = {"schema_version", "base_dir", "bindings", "staging"}
ALLOWED_BASE_DIRS = {"repo", "profile"}
STRATEGY_KEYS = {
    "ambient": {"strategy", "var"},
    "dotenv": {"strategy", "file", "key"},
    "local-path": {"strategy", "path"},
}
FORBIDDEN_SYMLINK_PREFIXES = (".agents/notes", ".agents/records")


class DevcraftEnvError(Exception):
    """Structured error carrying a canonical status code and zero secret values."""

    def __init__(self, code: str, message: str, resource_id: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.resource_id = resource_id


class DotenvParseError(DevcraftEnvError):
    """Raised on dotenv syntax failure; reports line number only, never line text."""

    def __init__(self, line_number: int) -> None:
        super().__init__("BE013", f"dotenv syntax error on line {line_number}")
        self.line_number = line_number


@dataclass(frozen=True)
class ResourceSpec:
    resource_id: str
    resource_type: str
    required: bool
    sensitive: bool
    role: str | None = None
    consumer_key: str | None = None
    description: str | None = None
    markers: tuple[str, ...] = ()
    sha256: str | None = None
    verify_hash: bool = False
    upstream: str | None = None
    revision: str | None = None
    symlink_path: str | None = None
    access: str | None = None
    groups: tuple[str, ...] = ()
    allow_external_marker_symlinks: bool = False
    verify_executable: bool = False


@dataclass(frozen=True)
class Contract:
    schema_version: int
    resources: dict[str, ResourceSpec]
    consumer: dict[str, str] = field(default_factory=dict)
    source_path: Path | None = None
    has_env_section: bool = True


@dataclass(frozen=True)
class Binding:
    resource_id: str
    strategy: str
    var: str | None = None
    file: str | None = None
    key: str | None = None
    path: str | None = None


@dataclass(frozen=True)
class Profile:
    schema_version: int
    base_dir: str
    bindings: dict[str, Binding]
    source_path: Path


@dataclass(frozen=True)
class Diagnostic:
    resource_id: str
    strategy: str
    status: str
    severity: str
    detail: str


@dataclass(frozen=True)
class DoctorReport:
    """Status-only diagnostic report; never stores or exposes resolved secret values."""

    ok: bool
    profile_label: str
    diagnostics: tuple[Diagnostic, ...]

    def to_safe_dict(self) -> dict[str, Any]:
        """Serialize status-only report with zero secret values or raw host paths."""
        return {
            "ok": self.ok,
            "profile": self.profile_label,
            "diagnostics": [
                {
                    "resource_id": d.resource_id,
                    "strategy": d.strategy,
                    "status": d.status,
                    "severity": d.severity,
                    "detail": d.detail,
                }
                for d in self.diagnostics
            ],
        }


def _json_no_duplicates_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for k, v in pairs:
        if k in obj:
            raise DevcraftEnvError("BE002", "duplicate key in JSON configuration")
        obj[k] = v
    return obj


def _read_regular_file_bytes(path: Path, error_code: str) -> bytes:
    """Open path safely without blocking on FIFOs and verify it is a regular file."""
    flags = os.O_RDONLY
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise DevcraftEnvError(error_code, f"unable to open file: {path.name}") from exc

    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise DevcraftEnvError(error_code, f"expected regular file: {path.name}")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)
    except DevcraftEnvError:
        raise
    except OSError as exc:
        raise DevcraftEnvError(error_code, f"unable to read file: {path.name}") from exc
    finally:
        os.close(fd)


def _load_structured_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise DevcraftEnvError("BE002", f"config file not found: {path.name}")
    suffix = path.suffix.lower()
    raw_bytes = _read_regular_file_bytes(path, "BE002")
    if suffix == ".json":
        try:
            data = json.loads(
                raw_bytes.decode("utf-8"),
                object_pairs_hook=_json_no_duplicates_hook,
            )
        except DevcraftEnvError:
            raise
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DevcraftEnvError("BE002", f"invalid JSON in {path.name}") from exc
    elif suffix == ".toml":
        tomllib = _get_tomllib()
        try:
            data = tomllib.loads(raw_bytes.decode("utf-8"))
        except Exception as exc:
            raise DevcraftEnvError("BE002", f"invalid TOML in {path.name}") from exc
    else:
        raise DevcraftEnvError("BE002", f"unsupported config extension: {suffix}")

    if not isinstance(data, dict):
        raise DevcraftEnvError(
            "BE002", f"root document in {path.name} must be a table/object"
        )
    return data


def _validate_relative_subpath(raw_path: str, field_name: str, resource_id: str) -> str:
    if not isinstance(raw_path, str) or not raw_path or "\x00" in raw_path:
        raise DevcraftEnvError(
            "BE002", f"invalid {field_name} for {resource_id}", resource_id
        )
    normalized = raw_path.replace("\\", "/")
    if normalized.startswith("/") or WINDOWS_DRIVE_RE.match(normalized):
        raise DevcraftEnvError(
            "BE002",
            f"{field_name} must be relative for {resource_id}",
            resource_id,
        )
    parts = [p for p in normalized.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise DevcraftEnvError(
            "BE002",
            f"{field_name} must not traverse upward for {resource_id}",
            resource_id,
        )
    return "/".join(parts)


def find_contract_path(repo_root: Path) -> Path:
    config_dir = repo_root / ".config"
    toml_path = config_dir / "devcraft.toml"
    json_path = config_dir / "devcraft.json"
    if toml_path.exists() and json_path.exists():
        raise DevcraftEnvError(
            "BE002",
            "both .config/devcraft.toml and .config/devcraft.json exist; keep one contract format",
        )
    if toml_path.exists():
        return toml_path
    if json_path.exists():
        return json_path
    raise DevcraftEnvError(
        "BE002", "missing .config/devcraft.toml (or .config/devcraft.json)"
    )


def load_contract(contract_path: Path, *, allow_missing_env: bool = False) -> Contract:
    data = _load_structured_file(contract_path)

    version = data.get("schema_version")
    if type(version) is not int or version != SCHEMA_VERSION:
        raise DevcraftEnvError(
            "BE001", f"unsupported schema_version (expected {SCHEMA_VERSION})"
        )

    unknown_top = set(data) - ALLOWED_ROOT_KEYS
    if unknown_top:
        raise DevcraftEnvError("BE002", "unknown top-level key in contract")

    if "docs" in data and not isinstance(data["docs"], dict):
        raise DevcraftEnvError("BE002", "docs section must be a table")

    if "env" not in data:
        if allow_missing_env:
            return Contract(
                schema_version=SCHEMA_VERSION,
                resources={},
                consumer={},
                source_path=contract_path,
                has_env_section=False,
            )
        raise DevcraftEnvError("BE002", "missing [env] table in contract")

    env_data = data["env"]
    if not isinstance(env_data, dict):
        raise DevcraftEnvError("BE002", "env section must be a table")

    unknown_env = set(env_data) - ALLOWED_CONTRACT_KEYS
    if unknown_env:
        raise DevcraftEnvError("BE002", "unknown key in [env] table")

    consumer_raw = env_data.get("consumer", {})
    if not isinstance(consumer_raw, dict):
        raise DevcraftEnvError("BE002", "env.consumer must be a table")
    unknown_consumer = set(consumer_raw) - ALLOWED_CONSUMER_KEYS
    if unknown_consumer:
        raise DevcraftEnvError("BE002", "unknown key in env.consumer table")
    consumer: dict[str, str] = {}
    for k, v in consumer_raw.items():
        if not isinstance(v, str) or not v:
            raise DevcraftEnvError("BE002", f"consumer.{k} must be a non-empty string")
        consumer[k] = v

    resources_raw = env_data.get("resources")
    if not isinstance(resources_raw, dict):
        raise DevcraftEnvError("BE002", "env.resources must be a table")

    resources: dict[str, ResourceSpec] = {}
    seen_consumer_keys: set[str] = set()

    for res_id, entry in resources_raw.items():
        if not isinstance(res_id, str) or not RESOURCE_ID_RE.fullmatch(res_id):
            raise DevcraftEnvError("BE002", "invalid resource id in contract")
        if not isinstance(entry, dict):
            raise DevcraftEnvError(
                "BE002", f"resource {res_id} must be a table", res_id
            )

        unknown_fields = set(entry) - ALLOWED_RESOURCE_KEYS
        if unknown_fields:
            raise DevcraftEnvError(
                "BE002", f"unknown field on resource {res_id}", res_id
            )

        res_type = entry.get("type")
        if not isinstance(res_type, str) or res_type not in ALLOWED_RESOURCE_TYPES:
            raise DevcraftEnvError("BE002", f"invalid type on {res_id}", res_id)

        required = entry.get("required")
        sensitive = entry.get("sensitive")
        if not isinstance(required, bool) or not isinstance(sensitive, bool):
            raise DevcraftEnvError(
                "BE002",
                f"required and sensitive must be booleans on {res_id}",
                res_id,
            )

        role = entry.get("role")
        if role is not None and (
            not isinstance(role, str) or role not in ALLOWED_ROLES
        ):
            raise DevcraftEnvError("BE002", f"invalid role on {res_id}", res_id)

        access: str | None = None
        if "access" in entry:
            access_raw = entry["access"]
            if res_type not in ("file", "directory"):
                raise DevcraftEnvError(
                    "BE002",
                    f"access only allowed on file/directory resource {res_id}",
                    res_id,
                )
            if (
                not isinstance(access_raw, str)
                or access_raw not in ALLOWED_ACCESS_MODES
            ):
                raise DevcraftEnvError("BE002", f"invalid access on {res_id}", res_id)
            access = access_raw

        groups: tuple[str, ...] = ()
        if "groups" in entry:
            groups_raw = entry["groups"]
            if (
                not isinstance(groups_raw, list)
                or len(groups_raw) == 0
                or not all(
                    isinstance(g, str) and RESOURCE_ID_RE.fullmatch(g)
                    for g in groups_raw
                )
            ):
                raise DevcraftEnvError(
                    "BE002",
                    f"groups must be a non-empty list of valid group IDs on {res_id}",
                    res_id,
                )
            if len(set(groups_raw)) != len(groups_raw):
                raise DevcraftEnvError(
                    "BE002", f"duplicate group id on {res_id}", res_id
                )
            groups = tuple(groups_raw)

        consumer_key = entry.get("consumer_key")
        if consumer_key is not None:
            if not isinstance(consumer_key, str) or not DOTENV_KEY_RE.fullmatch(
                consumer_key
            ):
                raise DevcraftEnvError(
                    "BE002", f"invalid consumer_key on {res_id}", res_id
                )
            if consumer_key in seen_consumer_keys:
                raise DevcraftEnvError(
                    "BE002",
                    f"duplicate consumer_key on {res_id}",
                    res_id,
                )
            seen_consumer_keys.add(consumer_key)

        description = entry.get("description")
        if description is not None and not isinstance(description, str):
            raise DevcraftEnvError(
                "BE002", f"description must be string on {res_id}", res_id
            )

        markers_raw = entry.get("markers")
        markers: tuple[str, ...] = ()
        if markers_raw is not None:
            if res_type != "directory":
                raise DevcraftEnvError(
                    "BE002",
                    f"markers only allowed on directory resource {res_id}",
                    res_id,
                )
            if not isinstance(markers_raw, list) or not all(
                isinstance(m, str) for m in markers_raw
            ):
                raise DevcraftEnvError(
                    "BE002", f"markers must be string list on {res_id}", res_id
                )
            markers = tuple(
                _validate_relative_subpath(m, "markers", res_id) for m in markers_raw
            )

        allow_ext_markers = False
        if "allow_external_marker_symlinks" in entry:
            raw_ext = entry["allow_external_marker_symlinks"]
            if not isinstance(raw_ext, bool):
                raise DevcraftEnvError(
                    "BE002",
                    f"allow_external_marker_symlinks must be boolean on {res_id}",
                    res_id,
                )
            if res_type != "directory" or not markers:
                raise DevcraftEnvError(
                    "BE002",
                    f"allow_external_marker_symlinks requires directory resource with non-empty markers on {res_id}",
                    res_id,
                )
            allow_ext_markers = raw_ext

        sha256 = entry.get("sha256")
        if sha256 is not None:
            if res_type != "file":
                raise DevcraftEnvError(
                    "BE002",
                    f"sha256 only allowed on file resource {res_id}",
                    res_id,
                )
            if not isinstance(sha256, str) or not SHA256_RE.fullmatch(sha256):
                raise DevcraftEnvError(
                    "BE002",
                    f"sha256 must be 64 lowercase hex chars on {res_id}",
                    res_id,
                )

        verify_hash = entry.get("verify_hash", False)
        if not isinstance(verify_hash, bool):
            raise DevcraftEnvError(
                "BE002", f"verify_hash must be boolean on {res_id}", res_id
            )
        if verify_hash and sha256 is None:
            raise DevcraftEnvError(
                "BE002", f"verify_hash requires sha256 on {res_id}", res_id
            )

        verify_executable = False
        if "verify_executable" in entry:
            raw_exec = entry["verify_executable"]
            if not isinstance(raw_exec, bool):
                raise DevcraftEnvError(
                    "BE002", f"verify_executable must be boolean on {res_id}", res_id
                )
            if res_type != "file":
                raise DevcraftEnvError(
                    "BE002",
                    f"verify_executable only allowed on file resource {res_id}",
                    res_id,
                )
            verify_executable = raw_exec

        upstream = entry.get("upstream")
        if upstream is not None:
            if not isinstance(upstream, str) or not upstream:
                raise DevcraftEnvError(
                    "BE002", f"upstream must be string on {res_id}", res_id
                )
            if URL_CRED_RE.match(upstream):
                raise DevcraftEnvError(
                    "BE002",
                    f"upstream must not embed URL credentials on {res_id}",
                    res_id,
                )

        revision = entry.get("revision")
        if revision is not None and (not isinstance(revision, str) or not revision):
            raise DevcraftEnvError(
                "BE002", f"revision must be string on {res_id}", res_id
            )

        symlink_raw = entry.get("symlink_path")
        symlink_path: str | None = None
        if symlink_raw is not None:
            if res_type not in ("file", "directory"):
                raise DevcraftEnvError(
                    "BE022",
                    f"symlink_path only allowed on file/directory resource {res_id}",
                    res_id,
                )
            if sensitive:
                raise DevcraftEnvError(
                    "BE022",
                    f"symlink_path forbidden on sensitive resource {res_id}",
                    res_id,
                )
            try:
                symlink_path = _validate_relative_subpath(
                    symlink_raw, "symlink_path", res_id
                )
            except DevcraftEnvError as exc:
                raise DevcraftEnvError("BE022", exc.message, res_id) from exc
            for forbidden in FORBIDDEN_SYMLINK_PREFIXES:
                if symlink_path == forbidden or symlink_path.startswith(
                    f"{forbidden}/"
                ):
                    raise DevcraftEnvError(
                        "BE022",
                        f"symlink_path must not target {forbidden} on {res_id}",
                        res_id,
                    )

        resources[res_id] = ResourceSpec(
            resource_id=res_id,
            resource_type=res_type,
            required=required,
            sensitive=sensitive,
            role=role,
            consumer_key=consumer_key,
            description=description,
            markers=markers,
            sha256=sha256,
            verify_hash=verify_hash,
            upstream=upstream,
            revision=revision,
            symlink_path=symlink_path,
            access=access,
            groups=groups,
            allow_external_marker_symlinks=allow_ext_markers,
            verify_executable=verify_executable,
        )

    return Contract(
        schema_version=SCHEMA_VERSION,
        resources=resources,
        consumer=consumer,
        source_path=contract_path,
        has_env_section=True,
    )


def resolve_profile_path(
    repo_root: Path,
    contract_path: Path,
    profile_name: str | None = None,
    profile_file: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Path:
    if profile_name is not None and profile_file is not None:
        raise DevcraftEnvError(
            "BE002",
            "cannot specify both explicit profile name and explicit profile file",
        )

    ext = contract_path.suffix.lower()

    # Precedence 1: explicit arguments/flags before any environment variable.
    if profile_file is not None:
        expanded = profile_file.expanduser()
        return expanded if expanded.is_absolute() else (repo_root / expanded)
    if profile_name is not None:
        if not PROFILE_NAME_RE.fullmatch(profile_name) or profile_name in (".", ".."):
            raise DevcraftEnvError("BE002", "invalid profile name")
        return repo_root / ".devcraft" / "profiles" / f"{profile_name}{ext}"

    # Precedence 2: environment selectors.
    active_env = os.environ if env is None else env
    env_profile_file = active_env.get("DEVCRAFT_ENV_PROFILE_FILE")
    if env_profile_file:
        expanded = Path(env_profile_file).expanduser()
        return expanded if expanded.is_absolute() else (repo_root / expanded)
    env_profile_name = active_env.get("DEVCRAFT_ENV_PROFILE")
    if env_profile_name:
        if not PROFILE_NAME_RE.fullmatch(env_profile_name) or env_profile_name in (
            ".",
            "..",
        ):
            raise DevcraftEnvError(
                "BE002", "invalid profile name in DEVCRAFT_ENV_PROFILE"
            )
        return repo_root / ".devcraft" / "profiles" / f"{env_profile_name}{ext}"

    # Precedence 3: default profile.
    return repo_root / ".devcraft" / "profiles" / f"default{ext}"


def load_profile(profile_path: Path) -> Profile:
    data = _load_structured_file(profile_path)

    version = data.get("schema_version")
    if type(version) is not int or version != SCHEMA_VERSION:
        raise DevcraftEnvError(
            "BE001", f"unsupported profile schema_version in {profile_path.name}"
        )

    unknown_top = set(data) - ALLOWED_PROFILE_KEYS
    if unknown_top:
        raise DevcraftEnvError("BE002", "unknown top-level key in local profile")

    base_dir = data.get("base_dir", "repo")
    if not isinstance(base_dir, str) or base_dir not in ALLOWED_BASE_DIRS:
        raise DevcraftEnvError(
            "BE002", "invalid base_dir in local profile (expected repo or profile)"
        )

    bindings_raw = data.get("bindings")
    if not isinstance(bindings_raw, dict):
        raise DevcraftEnvError("BE002", "profile bindings must be a table")

    bindings: dict[str, Binding] = {}
    for res_id, entry in bindings_raw.items():
        if not isinstance(res_id, str) or not RESOURCE_ID_RE.match(res_id):
            raise DevcraftEnvError("BE002", "invalid resource id in local profile")
        if not isinstance(entry, dict):
            raise DevcraftEnvError("BE002", f"binding {res_id} must be a table", res_id)
        strategy = entry.get("strategy")
        if not isinstance(strategy, str) or strategy not in STRATEGY_KEYS:
            raise DevcraftEnvError("BE002", f"unsupported strategy on {res_id}", res_id)
        expected_keys = STRATEGY_KEYS[strategy]
        if set(entry) != expected_keys:
            raise DevcraftEnvError(
                "BE002",
                f"binding {res_id} keys must match {sorted(expected_keys)}",
                res_id,
            )
        for key in expected_keys:
            val = entry[key]
            if not isinstance(val, str) or not val:
                raise DevcraftEnvError(
                    "BE002",
                    f"binding {res_id}.{key} must be a non-empty string",
                    res_id,
                )

        if strategy == "ambient" and not DOTENV_KEY_RE.match(entry["var"]):
            raise DevcraftEnvError(
                "BE002", f"invalid ambient var name on {res_id}", res_id
            )
        if strategy == "dotenv" and not DOTENV_KEY_RE.match(entry["key"]):
            raise DevcraftEnvError(
                "BE002", f"invalid dotenv key name on {res_id}", res_id
            )

        bindings[res_id] = Binding(
            resource_id=res_id,
            strategy=strategy,
            var=entry.get("var"),
            file=entry.get("file"),
            key=entry.get("key"),
            path=entry.get("path"),
        )

    return Profile(
        schema_version=SCHEMA_VERSION,
        base_dir=base_dir,
        bindings=bindings,
        source_path=profile_path,
    )


def parse_dotenv(path: Path) -> dict[str, str]:
    """Parse a dotenv file strictly as static data. Never echoes line content on error."""
    raw_bytes = _read_regular_file_bytes(path, "BE012")
    try:
        raw_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DotenvParseError(1) from exc

    raw_text = raw_text.removeprefix("\ufeff")

    # Split strictly on LF / CRLF (never Unicode line separators).
    raw_lines = raw_text.split("\n")
    if raw_lines and raw_lines[-1] == "":
        raw_lines = raw_lines[:-1]

    values: dict[str, str] = {}
    for line_no, raw_line in enumerate(raw_lines, start=1):
        line = raw_line.removesuffix("\r")
        stripped = line.lstrip(" \t")
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith(("export ", "export\t")):
            stripped = stripped[6:].lstrip(" \t")

        if "=" not in stripped:
            raise DotenvParseError(line_no)

        key_part, val_part = stripped.split("=", 1)
        key = key_part.rstrip(" \t")
        if not DOTENV_KEY_RE.match(key):
            raise DotenvParseError(line_no)

        has_leading_ws = len(val_part) > 0 and val_part[0] in (" ", "\t")
        val_raw = val_part.lstrip(" \t")
        if not val_raw:
            values[key] = ""
            continue

        # Handle comment-only assignments with whitespace between '=' and '#' (e.g. KEY= # comment).
        if has_leading_ws and val_raw.startswith("#"):
            values[key] = ""
            continue

        if val_raw[0] == "'":
            end_idx = val_raw.find("'", 1)
            if end_idx == -1:
                raise DotenvParseError(line_no)
            trailing = val_raw[end_idx + 1 :].lstrip(" \t")
            if trailing and not trailing.startswith("#"):
                raise DotenvParseError(line_no)
            values[key] = val_raw[1:end_idx]
        elif val_raw[0] == '"':
            parsed_chars: list[str] = []
            i = 1
            closed = False
            while i < len(val_raw):
                ch = val_raw[i]
                if ch == "\\":
                    if i + 1 >= len(val_raw):
                        raise DotenvParseError(line_no)
                    nxt = val_raw[i + 1]
                    escapes = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
                    if nxt not in escapes:
                        raise DotenvParseError(line_no)
                    parsed_chars.append(escapes[nxt])
                    i += 2
                elif ch == '"':
                    closed = True
                    trailing = val_raw[i + 1 :].lstrip(" \t")
                    if trailing and not trailing.startswith("#"):
                        raise DotenvParseError(line_no)
                    break
                else:
                    parsed_chars.append(ch)
                    i += 1
            if not closed:
                raise DotenvParseError(line_no)
            values[key] = "".join(parsed_chars)
        else:
            comment_pos: int | None = None
            for idx, ch in enumerate(val_raw):
                if ch == "#" and idx > 0 and val_raw[idx - 1] in (" ", "\t"):
                    comment_pos = idx
                    break
            unquoted = val_raw[:comment_pos] if comment_pos is not None else val_raw
            values[key] = unquoted.rstrip(" \t")

    return values


def _resolve_relative_path(raw: str, base_root: Path) -> Path:
    expanded = Path(os.path.expanduser(raw))
    if expanded.is_absolute():
        return expanded
    return base_root / expanded


def _open_and_hash_regular_file(
    path: Path, compute_hash: bool, *, check_executable: bool = False
) -> str | None:
    """Open path once nonblocking, verify S_ISREG, optional X_OK on same identity, and optional SHA-256."""
    flags = os.O_RDONLY
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise DevcraftEnvError("BE017", "bound file is not readable") from exc

    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise DevcraftEnvError("BE017", "expected regular file at bound path")
        if check_executable:
            proc_fd = Path(f"/proc/self/fd/{fd}")
            if proc_fd.exists():
                if not os.access(proc_fd, os.X_OK):
                    raise DevcraftEnvError("BE017", "bound file is not executable")
            else:
                try:
                    path_st = os.stat(path)
                except OSError as exc:
                    raise DevcraftEnvError(
                        "BE017", "bound file is not executable"
                    ) from exc
                if (path_st.st_dev, path_st.st_ino) != (st.st_dev, st.st_ino):
                    raise DevcraftEnvError(
                        "BE017", "bound file identity changed during verification"
                    )
                if not os.access(path, os.X_OK):
                    raise DevcraftEnvError("BE017", "bound file is not executable")
        if not compute_hash:
            return None
        digest = hashlib.sha256()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            digest.update(chunk)
        return digest.hexdigest()
    except DevcraftEnvError:
        raise
    except OSError as exc:
        raise DevcraftEnvError("BE017", "failed reading bound file") from exc
    finally:
        os.close(fd)


def _run_git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None


def _is_git_worktree(repo_root: Path) -> bool | None:
    """Returns True/False, or None if the git binary is unavailable."""
    proc = _run_git(repo_root, "rev-parse", "--is-inside-work-tree")
    if proc is None:
        return None
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def _git_ls_files(repo_root: Path, rel_path: str) -> list[str]:
    proc = _run_git(repo_root, "-c", "core.quotePath=false", "ls-files", "--", rel_path)
    if proc is None or proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line]


def _git_ignored_by_repo_gitignore(repo_root: Path, rel_path: str) -> bool:
    """Confirm rel_path is ignored by a repo-owned .gitignore (not global/info exclude)."""
    proc = _run_git(repo_root, "check-ignore", "-v", "--no-index", "--", rel_path)
    if proc is None or proc.returncode != 0:
        return False
    for line in proc.stdout.splitlines():
        if "\t" not in line:
            continue
        meta = line.split("\t", 1)[0]
        source_file = meta.split(":", 1)[0]
        if source_file == ".gitignore" or source_file.endswith("/.gitignore"):
            return True
    return False


def _literal_rel_to_repo(path: Path, repo_root: Path) -> str | None:
    """Compute repo-relative path without resolving symlinks on path itself."""
    norm_path = Path(os.path.normpath(str(path)))
    norm_root = Path(os.path.normpath(str(repo_root)))
    try:
        return norm_path.relative_to(norm_root).as_posix()
    except ValueError:
        return None


def _resolved_rel_to_repo(path: Path, repo_root: Path) -> str | None:
    try:
        return (
            path.resolve(strict=False)
            .relative_to(repo_root.resolve(strict=False))
            .as_posix()
        )
    except ValueError:
        return None


def _open_or_create_private_dir_fd(target_dir: Path, anchor: Path | None = None) -> int:
    """Walk/create target_dir using pinned O_NOFOLLOW dirfds; chmod 0700 only newly created dirs."""
    if ".." in target_dir.parts:
        raise DevcraftEnvError(
            "BE002", "profile directory must not contain parent traversal ('..')"
        )
    o_dir = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    o_nofollow_dir = o_dir | getattr(os, "O_NOFOLLOW", 0)

    if anchor is not None:
        if ".." in anchor.parts:
            raise DevcraftEnvError("BE002", "anchor must not contain parent traversal")
        try:
            anchor_st = os.lstat(anchor)
        except OSError as exc:
            raise DevcraftEnvError("BE002", "profile anchor does not exist") from exc
        if stat.S_ISLNK(anchor_st.st_mode):
            raise DevcraftEnvError(
                "BE002", "refusing to traverse symlinked profile anchor"
            )
        if not stat.S_ISDIR(anchor_st.st_mode):
            raise DevcraftEnvError("BE002", "profile anchor is not a directory")
        if os.name == "posix" and (stat.S_IMODE(anchor_st.st_mode) & stat.S_IWOTH):
            raise DevcraftEnvError("BE002", "profile anchor must not be world-writable")

        abs_anchor = Path(os.path.abspath(str(anchor)))
        abs_target = Path(os.path.abspath(str(target_dir)))
        try:
            rel_parts = abs_target.relative_to(abs_anchor).parts
        except ValueError:
            try:
                rel_parts = abs_target.relative_to(anchor.resolve()).parts
            except ValueError:
                raise DevcraftEnvError(
                    "BE002", "profile directory escapes explicit anchor"
                ) from None
        if any(p == ".." for p in rel_parts):
            raise DevcraftEnvError("BE002", "profile directory escapes explicit anchor")
        try:
            cur_fd = os.open(anchor, o_nofollow_dir)
        except OSError as exc:
            raise DevcraftEnvError("BE002", "unsafe profile anchor") from exc
        check_initial_world_writable = True
    else:
        abs_target = Path(os.path.abspath(str(target_dir)))
        tmp_root = Path(os.path.realpath(tempfile.gettempdir()))
        start_path = Path(abs_target.anchor or "/")
        rel_parts = abs_target.parts[1:]
        check_initial_world_writable = False
        try:
            rel_from_tmp = abs_target.relative_to(tmp_root).parts
        except ValueError:
            rel_from_tmp = None
        if rel_from_tmp is not None:
            start_path = tmp_root
            rel_parts = rel_from_tmp
            # Writing directly into /tmp (empty rel_parts) must still fail world-writable check.
            check_initial_world_writable = len(rel_parts) == 0
        try:
            cur_fd = os.open(start_path, o_dir)
        except OSError as exc:
            raise DevcraftEnvError(
                "BE002", "profile parent root does not exist"
            ) from exc

    try:
        if check_initial_world_writable and os.name == "posix":
            st0 = os.fstat(cur_fd)
            if stat.S_IMODE(st0.st_mode) & stat.S_IWOTH:
                raise DevcraftEnvError(
                    "BE002", "profile directory must not be world-writable"
                )
        for part in rel_parts:
            created = False
            try:
                next_fd = os.open(part, o_nofollow_dir, dir_fd=cur_fd)
            except FileNotFoundError:
                os.mkdir(part, 0o700, dir_fd=cur_fd)
                next_fd = os.open(part, o_nofollow_dir, dir_fd=cur_fd)
                created = True
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise DevcraftEnvError(
                        "BE002", "refusing to traverse symlinked profile directory"
                    ) from exc
                if exc.errno == errno.ENOTDIR:
                    raise DevcraftEnvError(
                        "BE002", "profile parent path is not a directory"
                    ) from exc
                raise DevcraftEnvError("BE002", "unsafe profile directory") from exc

            try:
                st = os.fstat(next_fd)
                if not stat.S_ISDIR(st.st_mode):
                    raise DevcraftEnvError(
                        "BE002", "profile parent path is not a directory"
                    )
                if created:
                    if os.name == "posix":
                        os.fchmod(next_fd, 0o700)
                elif os.name == "posix" and (stat.S_IMODE(st.st_mode) & stat.S_IWOTH):
                    raise DevcraftEnvError(
                        "BE002", "profile directory must not be world-writable"
                    )
            except Exception:
                os.close(next_fd)
                raise

            os.close(cur_fd)
            cur_fd = next_fd
        return cur_fd
    except Exception:
        os.close(cur_fd)
        raise


def _ensure_private_dir_chain(target_dir: Path, anchor: Path | None = None) -> None:
    """Create missing directories with 0700 without following symlinks or mutating existing parents."""
    fd = _open_or_create_private_dir_fd(target_dir, anchor=anchor)
    os.close(fd)


def write_profile_atomic(
    profile_path: Path,
    content: str,
    *,
    anchor: Path | None = None,
) -> None:
    """Write a local profile atomically with private non-symlinked directories and 0600 mode."""
    if (
        ".." in profile_path.parts
        or not profile_path.name
        or profile_path.name in (".", "..")
    ):
        raise DevcraftEnvError("BE002", "invalid profile target path")
    parent = profile_path.parent
    filename = profile_path.name

    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        _ensure_private_dir_chain(parent, anchor=anchor)
        if profile_path.is_symlink():
            raise DevcraftEnvError(
                "BE002", "refusing to overwrite symlinked profile path"
            )
        fd, tmp_name = tempfile.mkstemp(
            prefix=".profile.", suffix=".tmp", dir=str(parent)
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(content)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, profile_path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return

    dir_fd = _open_or_create_private_dir_fd(parent, anchor=anchor)
    tmp_name: str | None = None
    try:
        try:
            st_target = os.lstat(filename, dir_fd=dir_fd)
            if stat.S_ISLNK(st_target.st_mode):
                raise DevcraftEnvError(
                    "BE002", "refusing to overwrite symlinked profile path"
                )
            if not stat.S_ISREG(st_target.st_mode):
                raise DevcraftEnvError(
                    "BE002", "refusing to overwrite non-regular profile path"
                )
        except FileNotFoundError:
            pass

        pid = os.getpid()
        for attempt in range(32):
            candidate = f".profile.{pid}.{time.monotonic_ns()}.{attempt}.tmp"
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
            raise DevcraftEnvError("BE002", "failed creating temporary profile file")

        try:
            os.fchmod(tmp_fd, 0o600)
            with os.fdopen(tmp_fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(content)
                fh.flush()
                os.fsync(fh.fileno())
            try:
                st_final = os.lstat(filename, dir_fd=dir_fd)
                if stat.S_ISLNK(st_final.st_mode):
                    raise DevcraftEnvError(
                        "BE002", "refusing to overwrite symlinked profile path"
                    )
            except FileNotFoundError:
                pass
            os.replace(tmp_name, filename, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            tmp_name = None
        finally:
            if tmp_name is not None:
                try:
                    os.unlink(tmp_name, dir_fd=dir_fd)
                except OSError:
                    pass
    finally:
        os.close(dir_fd)


class Resolver:
    """Single deterministic resolver shared by runtime consumers and env-doctor."""

    def __init__(
        self,
        repo_root: Path,
        profile_name: str | None = None,
        profile_file: Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.repo_root = repo_root.resolve()
        self.contract_path = find_contract_path(self.repo_root)
        self.contract = load_contract(self.contract_path)
        self.profile_path = resolve_profile_path(
            self.repo_root,
            self.contract_path,
            profile_name=profile_name,
            profile_file=profile_file,
            env=env,
        )
        self.env = os.environ if env is None else env

    def _safe_profile_label(self) -> str:
        rel = _literal_rel_to_repo(self.profile_path, self.repo_root)
        if rel is not None:
            return rel
        return self.profile_path.name

    def _validate_local_path(
        self,
        res_id: str,
        spec: ResourceSpec,
        strategy: str,
        raw_path: str,
        base_root: Path,
        verify_hash: bool,
    ) -> tuple[Diagnostic, Path | None]:
        target = _resolve_relative_path(raw_path, base_root)
        try:
            is_link = target.is_symlink()
            target_exists = target.exists()
        except OSError:
            return (
                Diagnostic(
                    res_id, strategy, "BE017", "error", "bound path is not accessible"
                ),
                None,
            )
        if is_link and not target_exists:
            return (
                Diagnostic(
                    res_id, strategy, "BE016", "error", "broken symlink at bound path"
                ),
                None,
            )
        if not target_exists:
            if spec.required:
                return (
                    Diagnostic(
                        res_id, strategy, "BE015", "error", "bound path does not exist"
                    ),
                    None,
                )
            return (
                Diagnostic(
                    res_id,
                    strategy,
                    "OPTIONAL_MISSING",
                    "pass",
                    "optional path missing",
                ),
                None,
            )

        if spec.resource_type == "file":
            try:
                need_hash = bool(spec.sha256 and (verify_hash or spec.verify_hash))
                actual = _open_and_hash_regular_file(
                    target,
                    compute_hash=need_hash,
                    check_executable=spec.verify_executable,
                )
            except DevcraftEnvError as exc:
                return Diagnostic(
                    res_id, strategy, exc.code, "error", exc.message
                ), None
            if need_hash and actual != spec.sha256:
                return (
                    Diagnostic(
                        res_id, strategy, "BE019", "error", "file sha256 mismatch"
                    ),
                    None,
                )
            return Diagnostic(res_id, strategy, "OK", "pass", "verified"), target

        # Directory resource validation.
        try:
            is_dir = target.is_dir()
        except OSError:
            is_dir = False
        if not is_dir:
            return (
                Diagnostic(
                    res_id,
                    strategy,
                    "BE017",
                    "error",
                    "expected directory at bound path",
                ),
                None,
            )
        if not os.access(target, os.R_OK | os.X_OK):
            return (
                Diagnostic(
                    res_id,
                    strategy,
                    "BE017",
                    "error",
                    "bound directory is not readable",
                ),
                None,
            )

        if spec.markers:
            try:
                resolved_dir = target.resolve()
            except (OSError, RuntimeError):
                return (
                    Diagnostic(
                        res_id,
                        strategy,
                        "BE017",
                        "error",
                        "failed resolving bound directory",
                    ),
                    None,
                )
            missing_or_invalid: list[str] = []
            for marker in spec.markers:
                marker_path = target / marker
                try:
                    resolved_marker = marker_path.resolve(strict=True)
                except (OSError, RuntimeError):
                    missing_or_invalid.append(marker)
                    continue
                if not spec.allow_external_marker_symlinks:
                    try:
                        resolved_marker.relative_to(resolved_dir)
                    except ValueError:
                        missing_or_invalid.append(marker)
                        continue
                try:
                    st = resolved_marker.stat()
                except OSError:
                    missing_or_invalid.append(marker)
                    continue
                if stat.S_ISREG(st.st_mode):
                    if not os.access(resolved_marker, os.R_OK):
                        missing_or_invalid.append(marker)
                        continue
                elif stat.S_ISDIR(st.st_mode):
                    if not os.access(resolved_marker, os.R_OK | os.X_OK):
                        missing_or_invalid.append(marker)
                        continue
                else:
                    missing_or_invalid.append(marker)
            if missing_or_invalid:
                return (
                    Diagnostic(
                        res_id,
                        strategy,
                        "BE018",
                        "error",
                        f"missing or invalid markers: {', '.join(missing_or_invalid)}",
                    ),
                    None,
                )

        return Diagnostic(res_id, strategy, "OK", "pass", "verified"), target

    def _check_symlink_containment(
        self,
        diagnostics: list[Diagnostic],
        *,
        active_ids: Collection[str] | None = None,
    ) -> None:
        """Check workspace symlink parent containment independently of Git availability."""
        resolved_root = self.repo_root.resolve()
        active_set = set(active_ids) if active_ids is not None else None
        for res_id, spec in self.contract.resources.items():
            if active_set is not None and res_id not in active_set:
                continue
            if spec.symlink_path is None:
                continue
            dest = self.repo_root / spec.symlink_path
            parent_resolved = dest.parent.resolve(strict=False)
            try:
                parent_rel = parent_resolved.relative_to(resolved_root).as_posix()
            except ValueError:
                diagnostics.append(
                    Diagnostic(
                        res_id,
                        "symlink",
                        "BE022",
                        "error",
                        f"symlink_path {spec.symlink_path} parent resolves outside repo root",
                    )
                )
                continue
            full_resolved_rel = (
                spec.symlink_path.split("/")[-1]
                if parent_rel == "."
                else f"{parent_rel}/{dest.name}"
            )
            for forbidden in FORBIDDEN_SYMLINK_PREFIXES:
                if full_resolved_rel == forbidden or full_resolved_rel.startswith(
                    f"{forbidden}/"
                ):
                    diagnostics.append(
                        Diagnostic(
                            res_id,
                            "symlink",
                            "BE022",
                            "error",
                            f"symlink_path {spec.symlink_path} resolves into protected {forbidden}",
                        )
                    )
                    break

    def _validate_groups(self, groups: Collection[str] | None) -> set[str] | None:
        if groups is None:
            return None
        if isinstance(groups, (str, bytes)):
            raise DevcraftEnvError("BE002", "groups must be a collection of group IDs")
        selected: set[str] = set()
        for raw in groups:
            if not isinstance(raw, str) or not RESOURCE_ID_RE.fullmatch(raw):
                raise DevcraftEnvError("BE002", "invalid group id")
            selected.add(raw)
        if not selected:
            raise DevcraftEnvError("BE002", "groups filter must not be empty")
        declared = {g for spec in self.contract.resources.values() for g in spec.groups}
        unknown = selected - declared
        if unknown:
            raise DevcraftEnvError("BE002", "unknown resource group selection")
        return selected

    def _evaluate(
        self,
        *,
        resource_ids: Collection[str] | None = None,
        groups: Collection[str] | None = None,
        verify_hash: bool = False,
        check_git: bool = True,
    ) -> tuple[DoctorReport, dict[str, str | Path]]:
        selected_groups = self._validate_groups(groups)
        target_ids: list[str]
        single_subset = resource_ids is not None
        if resource_ids is not None:
            target_ids = []
            for res_id in resource_ids:
                if res_id not in self.contract.resources:
                    raise DevcraftEnvError("BE002", "unknown resource id", res_id)
                if res_id not in target_ids:
                    target_ids.append(res_id)
        else:
            target_ids = list(self.contract.resources.keys())

        diagnostics: list[Diagnostic] = []
        resolved: dict[str, str | Path] = {}
        dotenv_cache: dict[Path, dict[str, str] | DevcraftEnvError] = {}

        profile: Profile | None = None
        if self.profile_path.exists():
            profile = load_profile(self.profile_path)
        base_root = (
            self.profile_path.parent
            if (profile is not None and profile.base_dir == "profile")
            else self.repo_root
        )

        active_ids: list[str] = []
        for res_id in target_ids:
            spec = self.contract.resources[res_id]
            if (
                not single_subset
                and selected_groups is not None
                and spec.groups
                and not (set(spec.groups) & selected_groups)
            ):
                diagnostics.append(
                    Diagnostic(
                        res_id,
                        "group",
                        "SKIPPED",
                        "pass",
                        "excluded by active group filter",
                    )
                )
                continue
            active_ids.append(res_id)

            binding = profile.bindings.get(res_id) if profile is not None else None
            if binding is None:
                if spec.required:
                    diagnostics.append(
                        Diagnostic(
                            res_id, "unbound", "BE010", "error", "missing local binding"
                        )
                    )
                else:
                    diagnostics.append(
                        Diagnostic(
                            res_id,
                            "unbound",
                            "OPTIONAL_MISSING",
                            "pass",
                            "optional resource not bound",
                        )
                    )
                continue

            if binding.strategy == "local-path" and spec.resource_type == "string":
                diagnostics.append(
                    Diagnostic(
                        res_id,
                        binding.strategy,
                        "BE002",
                        "error",
                        "strategy local-path requires file or directory resource",
                    )
                )
                continue

            strict_spec = replace(spec, required=True)

            if binding.strategy == "ambient":
                assert binding.var is not None
                val = self.env.get(binding.var)
                if val is None or len(val) == 0:
                    diagnostics.append(
                        Diagnostic(
                            res_id,
                            "ambient",
                            "BE011",
                            "error",
                            f"ambient variable {binding.var} unset or empty",
                        )
                    )
                elif spec.resource_type == "string":
                    resolved[res_id] = val
                    diagnostics.append(
                        Diagnostic(res_id, "ambient", "OK", "pass", "verified")
                    )
                else:
                    diag, path_val = self._validate_local_path(
                        res_id, strict_spec, "ambient", val, base_root, verify_hash
                    )
                    diagnostics.append(diag)
                    if path_val is not None:
                        resolved[res_id] = path_val

            elif binding.strategy == "dotenv":
                assert binding.file is not None and binding.key is not None
                dotenv_path = _resolve_relative_path(binding.file, base_root)
                if not dotenv_path.exists():
                    diagnostics.append(
                        Diagnostic(
                            res_id,
                            "dotenv",
                            "BE012",
                            "error",
                            f"dotenv file missing: {dotenv_path.name}",
                        )
                    )
                    continue

                if dotenv_path not in dotenv_cache:
                    try:
                        dotenv_cache[dotenv_path] = parse_dotenv(dotenv_path)
                    except DevcraftEnvError as exc:
                        dotenv_cache[dotenv_path] = exc

                parsed = dotenv_cache[dotenv_path]
                if isinstance(parsed, DevcraftEnvError):
                    diagnostics.append(
                        Diagnostic(
                            res_id, "dotenv", parsed.code, "error", parsed.message
                        )
                    )
                    continue

                val = parsed.get(binding.key)
                if val is None or len(val) == 0:
                    diagnostics.append(
                        Diagnostic(
                            res_id,
                            "dotenv",
                            "BE014",
                            "error",
                            f"dotenv key {binding.key} missing or empty",
                        )
                    )
                elif spec.resource_type == "string":
                    resolved[res_id] = val
                    diagnostics.append(
                        Diagnostic(res_id, "dotenv", "OK", "pass", "verified")
                    )
                else:
                    diag, path_val = self._validate_local_path(
                        res_id, strict_spec, "dotenv", val, base_root, verify_hash
                    )
                    diagnostics.append(diag)
                    if path_val is not None:
                        resolved[res_id] = path_val

            elif binding.strategy == "local-path":
                assert binding.path is not None
                diag, path_val = self._validate_local_path(
                    res_id,
                    strict_spec,
                    "local-path",
                    binding.path,
                    base_root,
                    verify_hash,
                )
                diagnostics.append(diag)
                if path_val is not None:
                    resolved[res_id] = path_val

        # Flag stale local bindings and check symlink/Git hygiene on full evaluations.
        if not single_subset:
            if profile is not None:
                for bound_id, binding in profile.bindings.items():
                    if bound_id not in self.contract.resources:
                        diagnostics.append(
                            Diagnostic(
                                bound_id,
                                binding.strategy,
                                "BE020",
                                "warning",
                                "stale binding not declared in contract",
                            )
                        )

            # Always verify workspace symlink containment for active resources even when --no-git is set.
            self._check_symlink_containment(diagnostics, active_ids=active_ids)

            # Git hygiene checks when requested and inside a Git worktree.
            if check_git:
                in_git = _is_git_worktree(self.repo_root)
                if in_git is True:
                    self._check_git_hygiene(profile, base_root, diagnostics)
                elif in_git is None and (self.repo_root / ".git").exists():
                    diagnostics.append(
                        Diagnostic(
                            "_git_hygiene",
                            "git",
                            "BE021",
                            "warning",
                            "git executable not found; pass --no-git in minimal containers",
                        )
                    )

        has_errors = any(d.severity == "error" for d in diagnostics)
        report = DoctorReport(
            ok=not has_errors,
            profile_label=self._safe_profile_label(),
            diagnostics=tuple(diagnostics),
        )
        return report, resolved

    def _check_git_hygiene(
        self,
        profile: Profile | None,
        base_root: Path,
        diagnostics: list[Diagnostic],
    ) -> None:
        # Check .devcraft/ and the selected in-repo profile path.
        if _git_ls_files(self.repo_root, ".devcraft"):
            diagnostics.append(
                Diagnostic(
                    "_git_hygiene",
                    "git",
                    "BE021",
                    "error",
                    ".devcraft/ contains tracked files in Git index",
                )
            )
        else:
            ext = self.contract_path.suffix.lower()
            probe_rel = (
                _literal_rel_to_repo(self.profile_path, self.repo_root)
                or f".devcraft/profiles/default{ext}"
            )
            if _git_ls_files(
                self.repo_root, probe_rel
            ) or not _git_ignored_by_repo_gitignore(self.repo_root, probe_rel):
                diagnostics.append(
                    Diagnostic(
                        "_git_hygiene",
                        "git",
                        "BE021",
                        "error",
                        f"{probe_rel} must be untracked and ignored by repo .gitignore",
                    )
                )

        if profile is not None:
            checked_dotenv: set[str] = set()
            for res_id, binding in profile.bindings.items():
                if binding.strategy != "dotenv" or binding.file is None:
                    continue
                dotenv_path = _resolve_relative_path(binding.file, base_root)
                # Check both literal in-repo path (e.g., symlink) and resolved in-repo referent.
                candidates = {
                    rel
                    for rel in (
                        _literal_rel_to_repo(dotenv_path, self.repo_root),
                        _resolved_rel_to_repo(dotenv_path, self.repo_root),
                    )
                    if rel is not None
                }
                for rel in sorted(candidates):
                    if rel in checked_dotenv:
                        continue
                    checked_dotenv.add(rel)
                    if _git_ls_files(
                        self.repo_root, rel
                    ) or not _git_ignored_by_repo_gitignore(self.repo_root, rel):
                        diagnostics.append(
                            Diagnostic(
                                res_id,
                                "dotenv",
                                "BE021",
                                "error",
                                f"bound dotenv path {rel} must be untracked and ignored by repo .gitignore",
                            )
                        )

        for res_id, spec in self.contract.resources.items():
            if spec.symlink_path is None:
                continue
            if _git_ls_files(self.repo_root, spec.symlink_path):
                diagnostics.append(
                    Diagnostic(
                        res_id,
                        "symlink",
                        "BE022",
                        "error",
                        f"symlink_path {spec.symlink_path} conflicts with tracked file",
                    )
                )
            elif not _git_ignored_by_repo_gitignore(self.repo_root, spec.symlink_path):
                diagnostics.append(
                    Diagnostic(
                        res_id,
                        "symlink",
                        "BE021",
                        "error",
                        f"symlink_path {spec.symlink_path} must be ignored by repo .gitignore",
                    )
                )

    def doctor(
        self,
        *,
        verify_hash: bool = False,
        check_git: bool = True,
        groups: Collection[str] | None = None,
    ) -> DoctorReport:
        report, _ = self._evaluate(
            groups=groups, verify_hash=verify_hash, check_git=check_git
        )
        return report

    def load_all(
        self,
        *,
        verify_hash: bool = False,
        check_git: bool = False,
        groups: Collection[str] | None = None,
    ) -> Mapping[str, str | Path]:
        report, resolved = self._evaluate(
            groups=groups, verify_hash=verify_hash, check_git=check_git
        )
        if not report.ok:
            first = next(d for d in report.diagnostics if d.severity == "error")
            raise DevcraftEnvError(
                first.status,
                f"{first.resource_id}: {first.detail}",
                first.resource_id,
            )
        return resolved

    def resolve(
        self, resource_id: str, *, verify_hash: bool = False
    ) -> str | Path | None:
        """Evaluate and resolve a single declared resource via the unified evaluator.

        Ignores unrelated bindings while failing closed on invalid bindings for `resource_id`.
        """
        report, resolved = self._evaluate(
            resource_ids=(resource_id,),
            verify_hash=verify_hash,
            check_git=False,
        )
        if not report.ok:
            first = next(d for d in report.diagnostics if d.severity == "error")
            raise DevcraftEnvError(
                first.status,
                f"{first.resource_id}: {first.detail}",
                first.resource_id,
            )
        return resolved.get(resource_id)

    def protected_read_only_roots(
        self, *, groups: Collection[str] | None = None
    ) -> tuple[Path, ...]:
        """Return deduplicated absolute literal and canonical paths for bound read-only resources."""
        selected_groups = self._validate_groups(groups)
        ro_ids = [
            res_id
            for res_id, spec in self.contract.resources.items()
            if spec.access == "read-only"
            and spec.resource_type in ("file", "directory")
            and (
                selected_groups is None
                or not spec.groups
                or bool(set(spec.groups) & selected_groups)
            )
        ]
        if not ro_ids:
            return ()
        report, resolved = self._evaluate(
            resource_ids=ro_ids, verify_hash=False, check_git=False
        )
        if not report.ok:
            first = next(d for d in report.diagnostics if d.severity == "error")
            raise DevcraftEnvError(
                first.status,
                f"{first.resource_id}: {first.detail}",
                first.resource_id,
            )
        roots: list[Path] = []
        seen: set[str] = set()
        for res_id in ro_ids:
            val = resolved.get(res_id)
            if not isinstance(val, Path):
                continue
            literal_path = val if val.is_absolute() else (self.repo_root / val)
            canonical = literal_path.resolve()
            for candidate in (literal_path, canonical):
                key = str(candidate)
                if key not in seen:
                    seen.add(key)
                    roots.append(candidate)
        return tuple(roots)

    def get_string(self, resource_id: str) -> str | None:
        if resource_id not in self.contract.resources:
            raise DevcraftEnvError("BE002", "unknown resource id", resource_id)
        spec = self.contract.resources[resource_id]
        if spec.resource_type != "string":
            raise DevcraftEnvError(
                "BE002", f"resource {resource_id} is not a string", resource_id
            )
        val = self.resolve(resource_id)
        return str(val) if val is not None else None

    def get_path(self, resource_id: str, *, verify_hash: bool = False) -> Path | None:
        if resource_id not in self.contract.resources:
            raise DevcraftEnvError("BE002", "unknown resource id", resource_id)
        spec = self.contract.resources[resource_id]
        if spec.resource_type not in ("file", "directory"):
            raise DevcraftEnvError(
                "BE002", f"resource {resource_id} is not a path", resource_id
            )
        val = self.resolve(resource_id, verify_hash=verify_hash)
        return val if isinstance(val, Path) else None


def _cmd_validate_contract(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo_root).resolve()
    try:
        contract_path = find_contract_path(repo_root)
        contract = load_contract(contract_path, allow_missing_env=True)
    except DevcraftEnvError as exc:
        print(f"{exc.code} {exc.message}", file=sys.stderr)
        return 1
    if not contract.has_env_section:
        print(f"OK {contract_path.name} (no [env] section; skipped)")
        return 0
    print(f"OK {contract_path.name} ({len(contract.resources)} resources)")
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo_root).resolve()
    profile_file = Path(args.profile_file) if args.profile_file else None
    try:
        resolver = Resolver(
            repo_root=repo_root,
            profile_name=args.profile,
            profile_file=profile_file,
        )
        report = resolver.doctor(
            verify_hash=args.verify_hash,
            check_git=not args.no_git,
            groups=args.group,
        )
    except DevcraftEnvError as exc:
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "diagnostics": [
                            {
                                "resource_id": exc.resource_id or "_schema",
                                "strategy": "schema",
                                "status": exc.code,
                                "severity": "error",
                                "detail": exc.message,
                            }
                        ],
                    },
                    indent=2,
                )
            )
        else:
            print(f"{exc.code} {exc.message}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report.to_safe_dict(), indent=2))
    else:
        for d in report.diagnostics:
            stream = sys.stderr if d.severity == "error" else sys.stdout
            print(f"{d.status} {d.resource_id} [{d.strategy}] {d.detail}", file=stream)

    return 0 if report.ok else 1


def _cmd_resolve(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo_root).resolve()
    profile_file = Path(args.profile_file) if args.profile_file else None
    try:
        resolver = Resolver(
            repo_root=repo_root,
            profile_name=args.profile,
            profile_file=profile_file,
        )
        if args.resource_id not in resolver.contract.resources:
            raise DevcraftEnvError("BE002", "unknown resource id", args.resource_id)
        spec = resolver.contract.resources[args.resource_id]
        if spec.sensitive or spec.resource_type not in ("file", "directory"):
            raise DevcraftEnvError(
                "BE002",
                f"refusing to print sensitive or non-path resource '{args.resource_id}'",
                args.resource_id,
            )
        val = resolver.resolve(args.resource_id, verify_hash=args.verify_hash)
        if val is None:
            print(
                f"OPTIONAL_MISSING {args.resource_id}: optional resource not bound",
                file=sys.stderr,
            )
            return 3
    except DevcraftEnvError as exc:
        print(f"{exc.code} {exc.message}", file=sys.stderr)
        return 1
    print(str(val))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="devcraft-env",
        description="Deterministic local-resource contract validator and doctor.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser(
        "validate-contract",
        help="Validate .config/devcraft.toml [env] statically (CI-safe)",
    )
    p_val.add_argument(
        "--repo-root",
        default=os.environ.get("DEVCRAFT_REPO_ROOT", "."),
        help="Repository root directory",
    )
    p_val.add_argument(
        "--no-git",
        action="store_true",
        help="Accepted for CLI compatibility; validate-contract is purely static",
    )
    p_val.set_defaults(func=_cmd_validate_contract)

    p_doc = sub.add_parser(
        "doctor", help="Verify active local profile against .config/devcraft.toml [env]"
    )
    p_doc.add_argument(
        "--repo-root",
        default=os.environ.get("DEVCRAFT_REPO_ROOT", "."),
        help="Repository root directory",
    )
    p_doc.add_argument(
        "--profile",
        default=None,
        help="Named local profile (overrides DEVCRAFT_ENV_PROFILE)",
    )
    p_doc.add_argument(
        "--profile-file", default=None, help="Explicit path to local profile file"
    )
    p_doc.add_argument(
        "--verify-hash", action="store_true", help="Verify sha256 on file resources"
    )
    p_doc.add_argument(
        "--no-git", action="store_true", help="Skip Git ignore/index hygiene checks"
    )
    p_doc.add_argument(
        "--group",
        action="append",
        default=None,
        help="Workload group filter (repeatable; evaluates globals plus selected groups)",
    )
    p_doc.add_argument(
        "--json", action="store_true", help="Emit status-only JSON report"
    )
    p_doc.set_defaults(func=_cmd_doctor)

    p_res = sub.add_parser(
        "resolve",
        help="Resolve and print a single non-sensitive file or directory resource path",
    )
    p_res.add_argument("resource_id", help="Declared resource ID from [env.resources]")
    p_res.add_argument(
        "--repo-root",
        default=os.environ.get("DEVCRAFT_REPO_ROOT", "."),
        help="Repository root directory",
    )
    p_res.add_argument(
        "--profile",
        default=None,
        help="Named local profile (overrides DEVCRAFT_ENV_PROFILE)",
    )
    p_res.add_argument(
        "--profile-file", default=None, help="Explicit path to local profile file"
    )
    p_res.add_argument(
        "--verify-hash", action="store_true", help="Verify sha256 on file resources"
    )
    p_res.set_defaults(func=_cmd_resolve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
