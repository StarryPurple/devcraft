#!/usr/bin/env bash
# devcraft Shadow-Version Naming Gate (dual-entry standalone CLI & pre-commit hook).
# Prevents AI agents and contributors from leaving parallel v1/v2/old/bak/sibling
# shadow files or directories in the live working tree; history belongs in Git
# (or a detached GIT_DIR under ~/.local/share/devcraft/subvcs/ for nested untracked tools).
#
# Known lexical boundary: creating `utils_new.py` and deleting `utils.py` leaves an
# orphan file without a sibling, which cannot be distinguished lexically from
# legitimate names like `brand_new.md`; catch orphan renames during code review.
#
# Prerequisites: bash (>= 4.4), python3 (>= 3.10), git (unless --no-git).

set -euo pipefail

ROOT="."
STAGED_MODE=0
NO_GIT=0
ALLOWLIST_ARG=""

usage() {
  cat <<'EOF'
Usage: check-shadow-versions.sh [options]
  --root <dir>          Target repository root (default: .)
  --staged              Check staged surviving paths against the full surviving Git index
  --no-git              Scan filesystem instead of git ls-files (incompatible with --staged)
  --allowlist <file>    Explicit allowlist file (default: <root>/.config/shadow-versions.allowlist if present)
  -h, --help            Show this help text and exit 0

Rules:
  SV-NAM-01  Unconditional shadow-version / backup path segment (v[0-9]+ except dotted semver vX.Y;
             suffixes _old/_bak/_orig/_legacy).
  SV-NAM-02  Sibling-paired shadow file or directory (_new/_copy/_final/_next/_draft/_tmp/_backup/
             _rewrite, multi-dot infixes like config.new.yaml, or trailing digits >= 2 when an
             unnumbered canonical sibling exists in the same directory).
  SV-AUD-01  Advisory warning emitted whenever the allowlist file itself is added or modified.

Exit codes:
  0  All hard checks passed
  1  One or more shadow-version violations detected
  2  Invocation, prerequisite, or allowlist format error
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --root)
      [[ $# -ge 2 && -n "$2" ]] || {
        echo "SV-CLI-01 --root requires a directory argument. Fix: pass --root <dir>." >&2
        exit 2
      }
      ROOT="$2"
      shift 2
      ;;
    --staged)
      STAGED_MODE=1
      shift
      ;;
    --no-git)
      NO_GIT=1
      shift
      ;;
    --allowlist)
      [[ $# -ge 2 && -n "$2" ]] || {
        echo "SV-CLI-01 --allowlist requires a file path. Fix: pass --allowlist <file>." >&2
        exit 2
      }
      ALLOWLIST_ARG="$2"
      shift 2
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "SV-CLI-01 Unknown flag: $1. Fix: run check-shadow-versions.sh --help for valid options." >&2
      exit 2
      ;;
  esac
done

if [[ "$STAGED_MODE" -eq 1 && "$NO_GIT" -eq 1 ]]; then
  echo "SV-CLI-01 --staged and --no-git are incompatible. Fix: omit one of the flags." >&2
  exit 2
fi

if [[ ! -d "$ROOT" ]]; then
  echo "SV-CLI-01 Target root does not exist: $ROOT. Fix: pass an existing directory to --root." >&2
  exit 2
fi

PYTHON_BIN="${DEVCRAFT_PYTHON:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  else
    echo "SV-CLI-02 python3 is required. Fix: install Python 3.10+ or set DEVCRAFT_PYTHON." >&2
    exit 2
  fi
fi

if [[ "$NO_GIT" -eq 0 ]]; then
  if ! command -v git >/dev/null 2>&1; then
    echo "SV-CLI-02 git is not installed. Fix: install git or pass --no-git." >&2
    exit 2
  fi
fi

ROOT_ABS="$(cd "$ROOT" && pwd -P)"

"$PYTHON_BIN" -I - "$ROOT_ABS" "$STAGED_MODE" "$NO_GIT" "$ALLOWLIST_ARG" <<'PY'
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
STAGED_MODE = sys.argv[2] == "1"
NO_GIT = sys.argv[3] == "1"
ALLOWLIST_ARG = sys.argv[4]

EXCLUDED_TOP_DIRS = frozenset(
    {
        ".git",
        "vendor",
        "third_party",
        "node_modules",
    }
)
EXCLUDED_PREFIXES = (
    ".agents/scratch/",
    "docs/archive/",
)
GLOB_CHARS = frozenset("*?[")

# Tier 1: unconditional shadow-version & backup tokens.
# Dotted semver (e.g. tls_v1.3.md, ruff_v0.5_migration.md) is excluded via (?![0-9]|\.[0-9]).
UNCONDITIONAL_V_RE = re.compile(
    r"(?:^|[_.-])v[0-9]+(?![0-9]|\.[0-9])(?:[_.-]|\Z)", re.IGNORECASE | re.ASCII
)
UNCONDITIONAL_FILE_SUFFIX_RE = re.compile(
    r"[_.-](?:old|bak|orig|legacy)(?:[_.-]test)?(?=\.|\Z)",
    re.IGNORECASE | re.ASCII,
)
UNCONDITIONAL_DIR_RE = re.compile(
    r"(?:^|[_.-])(?:old|bak|orig|legacy)\Z",
    re.IGNORECASE | re.ASCII,
)

# Tier 2: sibling-paired shadow patterns (only fail when unnumbered canonical sibling exists).
SIBLING_WORD_RE = re.compile(
    r"^(.+?)[_.-](new|copy|final|next|draft|tmp|backup|rewrite)$",
    re.IGNORECASE | re.ASCII,
)
SIBLING_DIGIT_RE = re.compile(r"^(.+?[A-Za-z_])([2-9]|[1-9][0-9]+)$", re.ASCII)


def git_run(*args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        check=False,
    )


def in_git_worktree() -> bool:
    if NO_GIT:
        return False
    proc = git_run("rev-parse", "--is-inside-work-tree")
    return proc.returncode == 0 and proc.stdout.strip() == b"true"


def parse_submodules() -> tuple[str, ...]:
    gm = ROOT / ".gitmodules"
    if not gm.is_file():
        return ()
    paths: list[str] = []
    for line in gm.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^\s*path\s*=\s*(.+?)\s*$", line)
        if m:
            norm = m.group(1).strip().strip("/").replace("\\", "/")
            if norm:
                paths.append(norm + "/")
    return tuple(paths)


def is_excluded(rel_path: str, submodule_prefixes: tuple[str, ...]) -> bool:
    parts = rel_path.split("/")
    if any(p in EXCLUDED_TOP_DIRS for p in parts):
        return True
    for pref in EXCLUDED_PREFIXES:
        if rel_path.startswith(pref):
            return True
    for sub in submodule_prefixes:
        if rel_path == sub.rstrip("/") or rel_path.startswith(sub):
            return True
    return False


def iter_stem_ext_splits(filename: str) -> list[tuple[str, str]]:
    """Yield `(stem, ext)` at every non-leading dot boundary (plus whole name if no ext).

    Checking every dot boundary catches both compound extensions (`foo_new.tar.gz`)
    and multi-dot shadow infixes (`config.new.yaml` alongside `config.yaml`).
    """
    dot_positions = [i for i, ch in enumerate(filename) if ch == "." and i > 0]
    if not dot_positions:
        return [(filename, "")]
    return [(filename[:pos], filename[pos:]) for pos in dot_positions]


def segment_has_shadow_token(seg: str, *, is_dir: bool) -> bool:
    if UNCONDITIONAL_V_RE.search(seg):
        return True
    if is_dir:
        if UNCONDITIONAL_DIR_RE.search(seg):
            return True
        return bool(SIBLING_WORD_RE.match(seg) or SIBLING_DIGIT_RE.match(seg))
    if UNCONDITIONAL_FILE_SUFFIX_RE.search(seg):
        return True
    return any(
        SIBLING_WORD_RE.match(stem) or SIBLING_DIGIT_RE.match(stem)
        for stem, _ in iter_stem_ext_splits(seg)
    )


def normalize_allowlist_entry(raw_entry: str) -> tuple[str, bool]:
    item = raw_entry.strip()
    if not item or any(ch in item for ch in GLOB_CHARS):
        raise ValueError(f"blank or globbed allowlist pattern is forbidden: {raw_entry!r}")
    if item.startswith("/") or item.startswith("\\") or "\x00" in item:
        raise ValueError(f"allowlist pattern must be relative: {raw_entry!r}")
    is_dir = item.endswith("/")
    parts = [p for p in item.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts) or any(p == ".git" for p in parts):
        raise ValueError(f"invalid allowlist path: {raw_entry!r}")
    clean = "/".join(parts)
    if is_dir:
        if not any(segment_has_shadow_token(p, is_dir=True) for p in parts):
            raise ValueError(
                f"blanket non-version directory prefix is forbidden: {raw_entry!r} "
                "(exempt only the specific versioned prefix, e.g. 'api/v1/')"
            )
        return clean + "/", True
    return clean, False


def load_allowlist(
    allowlist_path: Path, *, explicit: bool
) -> tuple[set[str], tuple[str, ...]]:
    if not allowlist_path.is_file():
        if explicit:
            print(
                f"SV-CFG-01 Allowlist file not found: {allowlist_path}. "
                "Fix: pass an existing file to --allowlist.",
                file=sys.stderr,
            )
            raise SystemExit(2)
        return set(), ()

    exact: set[str] = set()
    prefixes: list[str] = []
    for lineno, raw in enumerate(
        allowlist_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "|" not in stripped:
            print(
                f"SV-CFG-01 {allowlist_path}:{lineno} missing '| <reason>' separator. "
                "Fix: use '<path-or-prefix/> | <non-empty reason>'.",
                file=sys.stderr,
            )
            raise SystemExit(2)
        pat_raw, reason_raw = stripped.split("|", 1)
        reason = reason_raw.strip()
        if not reason:
            print(
                f"SV-CFG-01 {allowlist_path}:{lineno} empty exemption reason. "
                "Fix: provide a concrete reason after '|'.",
                file=sys.stderr,
            )
            raise SystemExit(2)
        try:
            clean, is_dir = normalize_allowlist_entry(pat_raw)
        except ValueError as exc:
            print(
                f"SV-CFG-01 {allowlist_path}:{lineno} {exc}. "
                "Fix: specify a clean relative file path or versioned directory prefix.",
                file=sys.stderr,
            )
            raise SystemExit(2)
        if is_dir:
            prefixes.append(clean)
        else:
            exact.add(clean)

    # Sort longest prefix first so nested allowlisted prefixes strip deterministically.
    prefixes.sort(key=len, reverse=True)
    return exact, tuple(prefixes)


def warn_if_allowlist_modified(allowlist_path: Path, is_git: bool) -> None:
    if not is_git:
        return
    try:
        rel = allowlist_path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return
    if STAGED_MODE:
        proc = git_run("diff", "--cached", "--name-only", "--", rel)
        changed = bool(proc.stdout.strip())
    else:
        proc = git_run("status", "--porcelain=v1", "--", rel)
        changed = bool(proc.stdout.strip())
    if changed:
        print(
            f"SV-AUD-01 {rel} Shadow-version allowlist was added or modified in this change; "
            "verify each entry and reason manually.",
            file=sys.stderr,
        )


def collect_paths(is_git: bool) -> tuple[list[str], list[str]]:
    """Return `(surviving_tree_paths, target_paths_to_check)`."""
    if is_git:
        if STAGED_MODE:
            idx_proc = git_run("ls-files", "-z")
            if idx_proc.returncode != 0:
                print(
                    "SV-CLI-02 failed to read git index. Fix: verify repository integrity.",
                    file=sys.stderr,
                )
                raise SystemExit(2)
            surviving = [
                p.decode("utf-8", errors="surrogateescape")
                for p in idx_proc.stdout.split(b"\x00")
                if p
            ]
            staged_proc = git_run(
                "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"
            )
            if staged_proc.returncode != 0:
                print(
                    "SV-CLI-02 failed to read staged diff. Fix: verify repository integrity.",
                    file=sys.stderr,
                )
                raise SystemExit(2)
            targets = [
                p.decode("utf-8", errors="surrogateescape")
                for p in staged_proc.stdout.split(b"\x00")
                if p
            ]
            return surviving, targets

        ls_proc = git_run("ls-files", "--cached", "--others", "--exclude-standard", "-z")
        if ls_proc.returncode != 0:
            print(
                "SV-CLI-02 failed to enumerate repository files. Fix: verify git repo or pass --no-git.",
                file=sys.stderr,
            )
            raise SystemExit(2)
        seen: set[str] = set()
        surviving = []
        for raw in ls_proc.stdout.split(b"\x00"):
            if not raw:
                continue
            rel = raw.decode("utf-8", errors="surrogateescape")
            if rel in seen:
                continue
            if os.path.lexists(ROOT / rel):
                seen.add(rel)
                surviving.append(rel)
        return surviving, surviving

    # --no-git filesystem walk
    surviving = []
    for dirpath, dirnames, filenames in os.walk(ROOT, followlinks=False):
        rel_dir = Path(dirpath).relative_to(ROOT).as_posix()
        dirnames[:] = [
            d
            for d in sorted(dirnames)
            if d not in EXCLUDED_TOP_DIRS
            and not any(
                (f"{rel_dir}/{d}/" if rel_dir != "." else f"{d}/").startswith(pref)
                for pref in EXCLUDED_PREFIXES
            )
        ]
        for fname in sorted(filenames):
            rel = f"{rel_dir}/{fname}" if rel_dir != "." else fname
            surviving.append(rel)
    return surviving, surviving


def build_tree_indices(
    surviving_paths: list[str],
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Build `(dir -> lowercase filenames, dir -> lowercase immediate subdirs)` from full tree."""
    dir_files: dict[str, set[str]] = {}
    dir_subdirs: dict[str, set[str]] = {}
    for rel in surviving_paths:
        parts = rel.split("/")
        parent = "/".join(parts[:-1])
        dir_files.setdefault(parent, set()).add(parts[-1].lower())
        for i in range(len(parts) - 1):
            sub_parent = "/".join(parts[:i])
            dir_subdirs.setdefault(sub_parent, set()).add(parts[i].lower())
    return dir_files, dir_subdirs


def check_unconditional(rel_path: str, *, start_idx: int) -> str | None:
    parts = rel_path.split("/")
    for seg in parts[start_idx:-1]:
        if UNCONDITIONAL_V_RE.search(seg) or UNCONDITIONAL_DIR_RE.search(seg):
            return f"directory segment {seg!r} uses banned version/legacy naming"
    fname = parts[-1]
    if UNCONDITIONAL_V_RE.search(fname) or UNCONDITIONAL_FILE_SUFFIX_RE.search(fname):
        return f"filename {fname!r} uses banned version/backup naming"
    return None


def check_sibling(
    rel_path: str,
    *,
    start_idx: int,
    dir_files: dict[str, set[str]],
    dir_subdirs: dict[str, set[str]],
) -> str | None:
    parts = rel_path.split("/")
    # Check directory segments (after allowlisted prefix) against immediate sibling dirs.
    for i in range(start_idx, len(parts) - 1):
        seg = parts[i]
        parent = "/".join(parts[:i])
        siblings = dir_subdirs.get(parent, set())
        m_word = SIBLING_WORD_RE.match(seg)
        if m_word:
            base = m_word.group(1).lower()
            if base in siblings and base != seg.lower():
                return (
                    f"directory {seg!r} is a shadow copy alongside canonical sibling directory {base!r}"
                )
        m_dig = SIBLING_DIGIT_RE.match(seg)
        if m_dig:
            base = m_dig.group(1).lower()
            if base in siblings and base != seg.lower():
                return (
                    f"directory {seg!r} is a numbered shadow copy alongside sibling directory {base!r}"
                )

    # Check filename against sibling files in same directory across all dot boundaries.
    fname = parts[-1]
    parent = "/".join(parts[:-1])
    siblings = dir_files.get(parent, set())
    for stem, ext in iter_stem_ext_splits(fname):
        ext_low = ext.lower()
        m_word = SIBLING_WORD_RE.match(stem)
        if m_word:
            cand = f"{m_word.group(1).lower()}{ext_low}"
            if cand in siblings and cand != fname.lower():
                return f"filename {fname!r} is a shadow copy alongside canonical sibling {cand!r}"

        m_dig = SIBLING_DIGIT_RE.match(stem)
        if m_dig:
            cand = f"{m_dig.group(1).lower()}{ext_low}"
            if cand in siblings and cand != fname.lower():
                return (
                    f"filename {fname!r} is a numbered shadow copy alongside sibling {cand!r}"
                )
    return None


def main() -> int:
    is_git = in_git_worktree()
    if STAGED_MODE and not is_git:
        print(
            "SV-CLI-02 --staged requires a git worktree. Fix: run inside a git repo or omit --staged.",
            file=sys.stderr,
        )
        return 2

    if ALLOWLIST_ARG:
        allowlist_path = Path(ALLOWLIST_ARG)
        if not allowlist_path.is_absolute():
            allowlist_path = (ROOT / allowlist_path).resolve()
        explicit_allowlist = True
    else:
        allowlist_path = ROOT / ".config" / "shadow-versions.allowlist"
        explicit_allowlist = False

    exact_allow, prefix_allow = load_allowlist(allowlist_path, explicit=explicit_allowlist)
    warn_if_allowlist_modified(allowlist_path, is_git)

    submodules = parse_submodules()
    surviving, targets = collect_paths(is_git)
    surviving_filtered = [p for p in surviving if not is_excluded(p, submodules)]
    dir_files, dir_subdirs = build_tree_indices(surviving_filtered)

    failures = 0
    for rel in sorted(targets):
        if is_excluded(rel, submodules):
            continue
        if rel in exact_allow:
            continue

        # Strip matched directory prefix so descendants are still checked (blocks api/v1/handler_v2.py).
        start_idx = 0
        for pref in prefix_allow:
            if rel.startswith(pref):
                start_idx = len(pref.rstrip("/").split("/"))
                break

        reason1 = check_unconditional(rel, start_idx=start_idx)
        if reason1:
            print(
                f"SV-NAM-01 {rel} {reason1}. Fix: edit the canonical file in place and let Git "
                "(or detached GIT_DIR under ~/.local/share/devcraft/subvcs/) own version history.",
                file=sys.stderr,
            )
            failures += 1
            continue

        reason2 = check_sibling(
            rel, start_idx=start_idx, dir_files=dir_files, dir_subdirs=dir_subdirs
        )
        if reason2:
            print(
                f"SV-NAM-02 {rel} {reason2}. Fix: merge changes into the canonical path in place "
                "and remove the duplicate shadow file/directory.",
                file=sys.stderr,
            )
            failures += 1

    if failures > 0:
        return 1
    return 0


raise SystemExit(main())
PY
