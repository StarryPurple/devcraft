"""Zero-dependency Python SDK for better-env contracts and deterministic resolution."""

from __future__ import annotations

from pathlib import Path

from ._core import (
    ALLOWED_BASE_DIRS,
    ALLOWED_CONTRACT_KEYS,
    ALLOWED_PROFILE_KEYS,
    ALLOWED_RESOURCE_KEYS,
    ALLOWED_RESOURCE_TYPES,
    ALLOWED_ROLES,
    DOTENV_KEY_RE,
    FORBIDDEN_SYMLINK_PREFIXES,
    PROFILE_NAME_RE,
    RESOURCE_ID_RE,
    SCHEMA_VERSION,
    STRATEGY_KEYS,
    URL_CRED_RE,
    WINDOWS_DRIVE_RE,
    BetterEnvError,
    Binding,
    Contract,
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
    "ALLOWED_BASE_DIRS",
    "ALLOWED_CONTRACT_KEYS",
    "ALLOWED_PROFILE_KEYS",
    "ALLOWED_RESOURCE_KEYS",
    "ALLOWED_RESOURCE_TYPES",
    "ALLOWED_ROLES",
    "DOTENV_KEY_RE",
    "FORBIDDEN_SYMLINK_PREFIXES",
    "PROFILE_NAME_RE",
    "RESOURCE_ID_RE",
    "SCHEMA_VERSION",
    "STRATEGY_KEYS",
    "URL_CRED_RE",
    "WINDOWS_DRIVE_RE",
    "BetterEnvError",
    "Binding",
    "Contract",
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
    """Resolve a required file or directory resource path or raise BetterEnvError(BE010)."""
    resolver = Resolver(
        Path(repo_root),
        profile_name=profile,
        profile_file=Path(profile_file) if profile_file is not None else None,
    )
    value = resolver.get_path(resource_id, verify_hash=verify_hash)
    if value is None:
        raise BetterEnvError(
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
