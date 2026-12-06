#!/usr/bin/env python3
"""Minimal starter pattern for a repo-owned devcraft-env consumer and CLI doctor.

Adapt this pattern to the target repository's language, runtime version, and
linter rules. Keep only the strategies and checks the contract uses, and fail
closed on unsupported strategies, fields, or types.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore[import-not-found]

SUPPORTED_ROOT_KEYS = {"schema_version", "docs", "env"}
SUPPORTED_ENV_KEYS = {"consumer", "resources"}
SUPPORTED_PROFILE_KEYS = {"schema_version", "base_dir", "bindings", "staging"}
SUPPORTED_TYPES = {"string", "file", "directory"}
SUPPORTED_STRATEGIES = {
    "ambient": {"strategy", "var"},
    "local-path": {"strategy", "path"},
}
SUPPORTED_RESOURCE_FIELDS = {
    "type",
    "required",
    "sensitive",
    "role",
    "consumer_key",
    "description",
    "markers",
    "upstream",
    "revision",
}


@dataclass(frozen=True)
class CheckResult:
    resource_id: str
    status: str  # OK | OPTIONAL_MISSING | BE001 | BE002 | BE010 | BE011 | BE015 | BE017 | BE018
    detail: str = ""


def _load_toml(path: Path, allowed_keys: set[str]) -> dict[str, Any]:
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    if (
        not isinstance(data, dict)
        or type(data.get("schema_version")) is not int
        or data["schema_version"] != 1
    ):
        raise ValueError(f"BE001 invalid schema_version in {path.name}")
    unknown = set(data) - allowed_keys
    if unknown:
        raise ValueError(
            f"BE002 unsupported top-level keys in {path.name}: {sorted(unknown)}"
        )
    return data


def resolve_all(
    repo_root: Path, profile: str = "default"
) -> tuple[dict[str, str], list[CheckResult]]:
    """Pure, read-only resolver shared by runtime code and CLI doctor."""
    root_doc = _load_toml(repo_root / ".config" / "devcraft.toml", SUPPORTED_ROOT_KEYS)
    env_doc = root_doc.get("env")
    if not isinstance(env_doc, dict):
        raise TypeError("BE002 missing or invalid [env] table in .config/devcraft.toml")
    unknown_env = set(env_doc) - SUPPORTED_ENV_KEYS
    if unknown_env:
        raise ValueError(
            f"BE002 unsupported [env] keys in devcraft.toml: {sorted(unknown_env)}"
        )
    resources = env_doc.get("resources")
    if not isinstance(resources, dict):
        raise TypeError(
            "BE002 missing or invalid [env.resources] table in .config/devcraft.toml"
        )

    profile_path = repo_root / ".devcraft" / "profiles" / f"{profile}.toml"
    bindings: dict[str, Any] = {}
    if profile_path.exists():
        prof = _load_toml(profile_path, SUPPORTED_PROFILE_KEYS)
        if prof.get("base_dir", "repo") != "repo":
            raise ValueError(
                "BE002 unsupported base_dir in profile (minimal starter supports 'repo' only)"
            )
        raw_bindings = prof.get("bindings", {})
        if not isinstance(raw_bindings, dict):
            raise ValueError("BE002 invalid [bindings] table in profile")
        bindings = raw_bindings

    values: dict[str, str] = {}
    results: list[CheckResult] = []
    for res_id, spec in resources.items():
        if not isinstance(spec, dict):
            results.append(
                CheckResult(res_id, "BE002", "resource spec must be a table")
            )
            continue
        unknown = set(spec) - SUPPORTED_RESOURCE_FIELDS
        if unknown or spec.get("type") not in SUPPORTED_TYPES:
            results.append(
                CheckResult(res_id, "BE002", "unsupported fields or resource type")
            )
            continue

        binding = bindings.get(res_id)
        if binding is None:
            status = "BE010" if spec.get("required") else "OPTIONAL_MISSING"
            results.append(CheckResult(res_id, status, "unbound"))
            continue
        if not isinstance(binding, dict):
            results.append(CheckResult(res_id, "BE002", "binding must be a table"))
            continue

        strategy = binding.get("strategy")
        allowed_binding_keys = SUPPORTED_STRATEGIES.get(str(strategy))
        if allowed_binding_keys is None or set(binding) != allowed_binding_keys:
            results.append(
                CheckResult(res_id, "BE002", "unsupported strategy or binding keys")
            )
            continue

        if strategy == "ambient":
            var_name = binding.get("var")
            if not isinstance(var_name, str) or not var_name:
                results.append(CheckResult(res_id, "BE002", "missing ambient var name"))
                continue
            val = os.environ.get(var_name, "")
            if not val:
                results.append(CheckResult(res_id, "BE011", "unset or empty env var"))
                continue
        else:
            raw_path = binding.get("path")
            if not isinstance(raw_path, str) or not raw_path.strip():
                results.append(CheckResult(res_id, "BE002", "missing local-path value"))
                continue
            p = Path(raw_path).expanduser()
            val = str(p if p.is_absolute() else (repo_root / p))

        if spec["type"] in {"file", "directory"}:
            target = Path(val)
            try:
                if not target.exists():
                    results.append(CheckResult(res_id, "BE015", "missing path"))
                    continue
                wrong_type = (spec["type"] == "file" and not target.is_file()) or (
                    spec["type"] == "directory" and not target.is_dir()
                )
                if wrong_type:
                    results.append(
                        CheckResult(res_id, "BE017", "wrong filesystem type")
                    )
                    continue
                missing = [
                    m for m in spec.get("markers", []) if not (target / m).exists()
                ]
            except OSError:
                results.append(CheckResult(res_id, "BE017", "unreadable path"))
                continue
            if missing:
                results.append(
                    CheckResult(res_id, "BE018", f"missing markers: {missing}")
                )
                continue

        values[res_id] = val
        results.append(CheckResult(res_id, "OK", str(strategy)))
    return values, results


def main() -> int:
    parser = argparse.ArgumentParser(description="Headless devcraft-env doctor")
    parser.add_argument(
        "--repo-root", default=os.environ.get("DEVCRAFT_REPO_ROOT", ".")
    )
    parser.add_argument(
        "--profile", default=os.environ.get("DEVCRAFT_ENV_PROFILE", "default")
    )
    args = parser.parse_args()
    try:
        _, results = resolve_all(Path(args.repo_root).resolve(), profile=args.profile)
    except (OSError, TypeError, ValueError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 1

    failed = False
    for r in results:
        print(f"{r.status:16s} {r.resource_id} ({r.detail})")
        if r.status not in {"OK", "OPTIONAL_MISSING"}:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
