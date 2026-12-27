"""Zero-dependency Python SDK for devcraft [env] contracts and deterministic resolution."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from ._core import (
    ALLOWED_ACCESS_MODES,
    ALLOWED_BASE_DIRS,
    ALLOWED_CONTRACT_KEYS,
    ALLOWED_PROFILE_KEYS,
    ALLOWED_RESOURCE_KEYS,
    ALLOWED_RESOURCE_TYPES,
    ALLOWED_ROOT_KEYS,
    ALLOWED_ROLES,
    DOTENV_KEY_RE,
    FORBIDDEN_SYMLINK_PREFIXES,
    PROFILE_NAME_RE,
    RESOURCE_ID_RE,
    SCHEMA_VERSION,
    STRATEGY_KEYS,
    URL_CRED_RE,
    WINDOWS_DRIVE_RE,
    Binding,
    Contract,
    DevcraftEnvError,
    Diagnostic,
    DoctorReport,
    DotenvParseError,
    Profile,
    Resolver,
    ResourceSpec,
    build_parser,
    find_contract_path,
    load_contract,
    load_profile,
    main,
    parse_dotenv,
    resolve_profile_path,
    write_profile_atomic,
)

__version__ = "0.2.0"

__all__ = [
    "ALLOWED_ACCESS_MODES",
    "ALLOWED_BASE_DIRS",
    "ALLOWED_CONTRACT_KEYS",
    "ALLOWED_PROFILE_KEYS",
    "ALLOWED_RESOURCE_KEYS",
    "ALLOWED_RESOURCE_TYPES",
    "ALLOWED_ROOT_KEYS",
    "ALLOWED_ROLES",
    "DOTENV_KEY_RE",
    "FORBIDDEN_SYMLINK_PREFIXES",
    "PROFILE_NAME_RE",
    "RESOURCE_ID_RE",
    "SCHEMA_VERSION",
    "STRATEGY_KEYS",
    "URL_CRED_RE",
    "WINDOWS_DRIVE_RE",
    "Binding",
    "Contract",
    "DevcraftEnvError",
    "Diagnostic",
    "DoctorReport",
    "DotenvParseError",
    "Profile",
    "Resolver",
    "ResourceSpec",
    "__version__",
    "build_parser",
    "find_contract_path",
    "load_contract",
    "load_profile",
    "main",
    "optional_path",
    "parse_dotenv",
    "repo_main",
    "require_path",
    "resolve_profile_path",
    "write_profile_atomic",
]


def require_path(
    resource_id: str,
    *,
    repo_root: str | Path = ".",
    profile: str | None = None,
    profile_file: str | Path | None = None,
    verify_hash: bool = False,
) -> Path:
    """Resolve a required file or directory resource path or raise DevcraftEnvError(BE010)."""
    resolver = Resolver(
        Path(repo_root),
        profile_name=profile,
        profile_file=Path(profile_file) if profile_file is not None else None,
    )
    value = resolver.get_path(resource_id, verify_hash=verify_hash)
    if value is None:
        raise DevcraftEnvError(
            "BE010",
            f"resource '{resource_id}' is not bound in the active profile",
            resource_id,
        )
    return value


def optional_path(
    resource_id: str,
    *,
    repo_root: str | Path = ".",
    profile: str | None = None,
    profile_file: str | Path | None = None,
    verify_hash: bool = False,
) -> Path | None:
    """Resolve an optional file or directory resource path, returning None if unbound."""
    resolver = Resolver(
        Path(repo_root),
        profile_name=profile,
        profile_file=Path(profile_file) if profile_file is not None else None,
    )
    return resolver.get_path(resource_id, verify_hash=verify_hash)


def repo_main(repo_root: str | Path, argv: list[str] | None = None) -> int:
    """Run devcraft-env CLI defaulting --repo-root to repo_root unless overridden."""
    args = list(sys.argv[1:] if argv is None else argv)
    has_repo_root = any(
        a == "--repo-root" or a.startswith("--repo-root=") for a in args
    )
    has_help = any(a in ("-h", "--help") for a in args)
    if (
        args
        and args[0] in ("validate-contract", "doctor", "resolve")
        and not has_repo_root
        and not has_help
        and "DEVCRAFT_REPO_ROOT" not in os.environ
    ):
        args = [*args, "--repo-root", str(Path(repo_root))]
    return int(main(args))
