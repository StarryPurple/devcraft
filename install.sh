#!/usr/bin/env bash
# Idempotent installer for StarryPurple/devcraft.
# Installs shared assets into DEVCRAFT_HOME and links selected skills flat
# into agent skill directories while preserving cognitive pillar grouping in source.
set -euo pipefail

SCRIPT_DIR="$(CDPATH="" cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
INSTALL_DIR="${DEVCRAFT_HOME:-$HOME/.local/share/devcraft}"
CONFIG_DIR="${DEVCRAFT_CONFIG:-$HOME/.config/devcraft}"
CODEX_SKILLS_DIR="${CODEX_HOME:-$HOME/.codex}/skills"
MANAGED_MARKER=".devcraft-managed"
ALL_PILLARS=(docs codebase env collab research devcraft)
ASSET_DIRS=(docs gates sdks templates protocols skills)

MODE="release"
ONLY_SPEC=""
UNINSTALL=0
LINK_CLAUDE=0
LINK_CODEX=0
LINK_PROTOCOLS=0

usage() {
  cat <<'EOF'
Usage: install.sh [options]
  --mode release|dev       Sync assets to $DEVCRAFT_HOME and link (release, default),
                           or link directly from this checkout (dev)
  --all                    Install all pillars: docs,codebase,env,collab,research,devcraft (default)
  --only <csv>             Comma-separated pillars to install: docs,codebase,env,collab,research,devcraft
  --claude                 Also link skills into ~/.claude/skills
  --codex                  Also link skills into ${CODEX_HOME:-~/.codex}/skills
  --protocols              Also link protocols/ into ${DEVCRAFT_CONFIG:-~/.config/devcraft}/protocols
  --uninstall              Remove symlinks created by devcraft
  -h, --help               Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)
      [[ $# -ge 2 ]] || {
        echo "install.sh: --mode requires release or dev" >&2
        exit 2
      }
      MODE="$2"
      shift 2
      ;;
    --all)
      ONLY_SPEC=""
      shift
      ;;
    --only)
      [[ $# -ge 2 ]] || {
        echo "install.sh: --only requires a comma-separated pillar list" >&2
        exit 2
      }
      ONLY_SPEC="$2"
      shift 2
      ;;
    --claude)
      LINK_CLAUDE=1
      shift
      ;;
    --codex)
      LINK_CODEX=1
      shift
      ;;
    --protocols)
      LINK_PROTOCOLS=1
      shift
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "install.sh: unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

case "$MODE" in
  release | dev) ;;
  *)
    echo "install.sh: invalid --mode '$MODE' (expected release or dev)" >&2
    exit 2
    ;;
esac

SELECTED_PILLARS=()
if [[ -z "$ONLY_SPEC" ]]; then
  SELECTED_PILLARS=("${ALL_PILLARS[@]}")
else
  IFS=',' read -r -a RAW_PILLARS <<<"$ONLY_SPEC"
  for p in "${RAW_PILLARS[@]}"; do
    valid=0
    for allowed in "${ALL_PILLARS[@]}"; do
      if [[ "$p" == "$allowed" ]]; then
        valid=1
        break
      fi
    done
    if [[ "$valid" -ne 1 ]]; then
      echo "install.sh: unknown pillar '$p' (allowed: docs,codebase,env,collab,research,devcraft)" >&2
      exit 2
    fi
    already=0
    for existing in "${SELECTED_PILLARS[@]+"${SELECTED_PILLARS[@]}"}"; do
      if [[ "$existing" == "$p" ]]; then
        already=1
        break
      fi
    done
    if [[ "$already" -eq 0 ]]; then
      SELECTED_PILLARS+=("$p")
    fi
  done
  if [[ "${#SELECTED_PILLARS[@]}" -eq 0 ]]; then
    echo "install.sh: --only must select at least one pillar" >&2
    exit 2
  fi
fi

TARGETS=("$HOME/.agents/skills")
if [[ "$LINK_CLAUDE" -eq 1 ]]; then
  TARGETS+=("$HOME/.claude/skills")
fi
if [[ "$LINK_CODEX" -eq 1 ]]; then
  TARGETS+=("$CODEX_SKILLS_DIR")
fi

resolve_dir_if_exists() {
  local dir="$1"
  if [[ -d "$dir" ]]; then
    CDPATH="" cd "$dir" && pwd -P
  else
    printf '%s\n' "$dir"
  fi
}

is_owned_link() {
  local link_target="$1"
  local resolved_install
  resolved_install="$(resolve_dir_if_exists "$INSTALL_DIR")"
  case "$link_target" in
    "$resolved_install"/skills/*/* | "$INSTALL_DIR"/skills/*/* | "$SCRIPT_DIR"/skills/*/*)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

is_owned_protocols_link() {
  local link_target="$1"
  local resolved_install
  resolved_install="$(resolve_dir_if_exists "$INSTALL_DIR")"
  [[ "$link_target" == "$resolved_install/protocols" || "$link_target" == "$INSTALL_DIR/protocols" || "$link_target" == "$SCRIPT_DIR/protocols" ]]
}

if [[ "$UNINSTALL" -eq 1 ]]; then
  for target in "${TARGETS[@]}"; do
    if [[ ! -d "$target" ]]; then
      continue
    fi
    for dest in "$target"/*; do
      if [[ -L "$dest" ]]; then
        link_target="$(readlink "$dest")"
        if is_owned_link "$link_target"; then
          rm -f "$dest"
          printf 'removed %s\n' "$dest"
        fi
      fi
    done
  done
  proto_dest="$CONFIG_DIR/protocols"
  if [[ -L "$proto_dest" ]]; then
    proto_target="$(readlink "$proto_dest")"
    if is_owned_protocols_link "$proto_target"; then
      rm -f "$proto_dest"
      printf 'removed %s\n' "$proto_dest"
    fi
  fi
  if [[ -f "$INSTALL_DIR/$MANAGED_MARKER" ]]; then
    rm -f "$INSTALL_DIR/.installed-skills"
  fi
  exit 0
fi

# Discover skills from source checkout and validate uniqueness + manifests before mutating.
SKILL_NAMES=()
SKILL_REL_PATHS=()
for pillar in "${SELECTED_PILLARS[@]}"; do
  pillar_dir="$SCRIPT_DIR/skills/$pillar"
  if [[ ! -d "$pillar_dir" ]]; then
    echo "install.sh: missing pillar directory $pillar_dir" >&2
    exit 1
  fi
  for skill_path in "$pillar_dir"/*; do
    if [[ ! -d "$skill_path" ]]; then
      continue
    fi
    skill_name="$(basename "$skill_path")"
    if [[ ! -f "$skill_path/SKILL.md" ]]; then
      echo "install.sh: missing manifest $skill_path/SKILL.md" >&2
      exit 1
    fi
    for seen in "${SKILL_NAMES[@]+"${SKILL_NAMES[@]}"}"; do
      if [[ "$seen" == "$skill_name" ]]; then
        echo "install.sh: duplicate skill name '$skill_name' across selected pillars" >&2
        exit 1
      fi
    done
    SKILL_NAMES+=("$skill_name")
    SKILL_REL_PATHS+=("skills/$pillar/$skill_name")
  done
done

if [[ "${#SKILL_NAMES[@]}" -eq 0 ]]; then
  echo "install.sh: no skills found for selected pillars" >&2
  exit 1
fi

# Pre-flight: protect non-empty unmanaged DEVCRAFT_HOME directories from destructive overwrite.
if [[ -e "$INSTALL_DIR" && ! -d "$INSTALL_DIR" ]]; then
  echo "install.sh: DEVCRAFT_HOME exists and is not a directory: $INSTALL_DIR" >&2
  exit 1
fi
if [[ -d "$INSTALL_DIR" ]]; then
  RESOLVED_CHECK="$(CDPATH="" cd "$INSTALL_DIR" && pwd -P)"
  if [[ "$RESOLVED_CHECK" != "$SCRIPT_DIR" && ! -f "$RESOLVED_CHECK/$MANAGED_MARKER" ]]; then
    if [[ -n "$(ls -A "$RESOLVED_CHECK")" ]]; then
      echo "install.sh: refusing to manage non-empty directory without $MANAGED_MARKER: $RESOLVED_CHECK" >&2
      exit 1
    fi
  fi
fi

# Pre-flight: refuse to overwrite non-symlinks OR foreign symlinks at skill/protocol destinations.
for target in "${TARGETS[@]}"; do
  for skill_name in "${SKILL_NAMES[@]}"; do
    dest="$target/$skill_name"
    if [[ -L "$dest" ]]; then
      existing_target="$(readlink "$dest")"
      if ! is_owned_link "$existing_target"; then
        echo "install.sh: refusing to overwrite foreign symlink at $dest -> $existing_target" >&2
        exit 1
      fi
    elif [[ -e "$dest" ]]; then
      echo "install.sh: refusing to overwrite non-symlink at $dest" >&2
      exit 1
    fi
  done
done

if [[ "$LINK_PROTOCOLS" -eq 1 ]]; then
  proto_dest="$CONFIG_DIR/protocols"
  if [[ -L "$proto_dest" ]]; then
    existing_proto="$(readlink "$proto_dest")"
    if ! is_owned_protocols_link "$existing_proto"; then
      echo "install.sh: refusing to overwrite foreign symlink at $proto_dest -> $existing_proto" >&2
      exit 1
    fi
  elif [[ -e "$proto_dest" ]]; then
    echo "install.sh: refusing to overwrite non-symlink at $proto_dest" >&2
    exit 1
  fi
fi

# Provision DEVCRAFT_HOME safely (release copies via staging; dev symlinks shared asset dirs).
mkdir -p "$INSTALL_DIR"
RESOLVED_INSTALL="$(CDPATH="" cd "$INSTALL_DIR" && pwd -P)"
if [[ "$RESOLVED_INSTALL" != "$SCRIPT_DIR" ]]; then
  printf 'devcraft\n' >"$RESOLVED_INSTALL/$MANAGED_MARKER"
  if [[ "$MODE" == "release" ]]; then
    STAGE_DIR="$(mktemp -d "$RESOLVED_INSTALL/.staging.XXXXXX")"
    trap 'rm -rf "$STAGE_DIR"' EXIT
    for asset_dir in "${ASSET_DIRS[@]}"; do
      cp -R "$SCRIPT_DIR/$asset_dir" "$STAGE_DIR/$asset_dir"
    done
    # Strip repo-development test suites from runtime DEVCRAFT_HOME sync.
    rm -rf "$STAGE_DIR/gates/conformance" "$STAGE_DIR/gates/test-check-bash.sh" "$STAGE_DIR/gates/test-check-shadow-versions.sh" "$STAGE_DIR/sdks/python/tests"
    find "$STAGE_DIR" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
    for asset_dir in "${ASSET_DIRS[@]}"; do
      rm -rf "${RESOLVED_INSTALL:?}/${asset_dir}"
      mv "$STAGE_DIR/$asset_dir" "$RESOLVED_INSTALL/$asset_dir"
    done
    rmdir "$STAGE_DIR"
    trap - EXIT
    SRC_DIR="$RESOLVED_INSTALL"
  else
    for asset_dir in "${ASSET_DIRS[@]}"; do
      rm -rf "${RESOLVED_INSTALL:?}/${asset_dir}"
      ln -sfn "$SCRIPT_DIR/$asset_dir" "$RESOLVED_INSTALL/$asset_dir"
    done
    SRC_DIR="$SCRIPT_DIR"
  fi
else
  SRC_DIR="$SCRIPT_DIR"
fi

# Prune stale owned symlinks (renamed/removed skills or pillars deselected via --only).
for target in "${TARGETS[@]}"; do
  mkdir -p "$target"
  for existing_dest in "$target"/*; do
    if [[ ! -L "$existing_dest" ]]; then
      continue
    fi
    existing_target="$(readlink "$existing_dest")"
    if ! is_owned_link "$existing_target"; then
      continue
    fi
    existing_name="$(basename "$existing_dest")"
    keep=0
    for want in "${SKILL_NAMES[@]}"; do
      if [[ "$want" == "$existing_name" ]]; then
        keep=1
        break
      fi
    done
    if [[ "$keep" -eq 0 ]]; then
      rm -f "$existing_dest"
      printf 'pruned stale %s\n' "$existing_dest"
    fi
  done
done

# Link selected skills flat into every requested target.
for target in "${TARGETS[@]}"; do
  i=0
  while [[ "$i" -lt "${#SKILL_NAMES[@]}" ]]; do
    skill_name="${SKILL_NAMES[$i]}"
    rel_path="${SKILL_REL_PATHS[$i]}"
    src="$SRC_DIR/$rel_path"
    dest="$target/$skill_name"
    ln -sfn "$src" "$dest"
    printf 'linked %s -> %s\n' "$dest" "$src"
    i=$((i + 1))
  done
done

if [[ "$LINK_PROTOCOLS" -eq 1 ]]; then
  mkdir -p "$CONFIG_DIR"
  ln -sfn "$SRC_DIR/protocols" "$CONFIG_DIR/protocols"
  printf 'linked %s -> %s\n' "$CONFIG_DIR/protocols" "$SRC_DIR/protocols"
fi

# Record installed skill list for auditability.
printf '%s\n' "${SKILL_NAMES[@]}" >"$RESOLVED_INSTALL/.installed-skills"
