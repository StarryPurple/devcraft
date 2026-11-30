#!/usr/bin/env bash
# Idempotent installer for StarryPurple/better-harness.
# Installs shared assets into BETTER_HARNESS_HOME and links selected skills flat
# into agent skill directories while preserving cognitive pillar grouping in source.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
INSTALL_DIR="${BETTER_HARNESS_HOME:-$HOME/.local/share/better-harness}"
CONFIG_DIR="${BETTER_HARNESS_CONFIG:-$HOME/.config/better-harness}"
ALL_PILLARS=(docs codebase env harness)

MODE="release"
ONLY_SPEC=""
UNINSTALL=0
LINK_CLAUDE=0
LINK_CODEX=0
LINK_PROTOCOLS=0

usage() {
  cat <<'EOF'
Usage: install.sh [options]
  --mode release|dev       Sync assets to $BETTER_HARNESS_HOME and link (release, default),
                           or link directly from this checkout (dev)
  --all                    Install all pillars: docs,codebase,env,harness (default)
  --only <csv>             Comma-separated pillars to install: docs,codebase,env,harness
  --claude                 Also link skills into ~/.claude/skills
  --codex                  Also link skills into ~/.codex/skills
  --protocols              Also link protocols/ into ~/.config/better-harness/protocols
  --uninstall              Remove symlinks created by better-harness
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
  IFS=',' read -r -a RAW_PILLARS <<< "$ONLY_SPEC"
  for p in "${RAW_PILLARS[@]}"; do
    valid=0
    for allowed in "${ALL_PILLARS[@]}"; do
      if [[ "$p" == "$allowed" ]]; then
        valid=1
        break
      fi
    done
    if [[ "$valid" -ne 1 ]]; then
      echo "install.sh: unknown pillar '$p' (allowed: docs,codebase,env,harness)" >&2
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
  TARGETS+=("$HOME/.codex/skills")
fi

is_owned_link() {
  local link_target="$1"
  local resolved_install="$INSTALL_DIR"
  if [[ -d "$INSTALL_DIR" ]]; then
    resolved_install="$(cd "$INSTALL_DIR" && pwd -P)"
  fi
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
  local resolved_install="$INSTALL_DIR"
  if [[ -d "$INSTALL_DIR" ]]; then
    resolved_install="$(cd "$INSTALL_DIR" && pwd -P)"
  fi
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
  rm -f "$INSTALL_DIR/.installed-skills"
  exit 0
fi

# Discover skills from source checkout first and validate uniqueness + manifests before mutating.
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

# Pre-flight destination conflict check before mutating anything.
for target in "${TARGETS[@]}"; do
  for skill_name in "${SKILL_NAMES[@]}"; do
    dest="$target/$skill_name"
    if [[ -e "$dest" && ! -L "$dest" ]]; then
      echo "install.sh: refusing to overwrite non-symlink at $dest" >&2
      exit 1
    fi
  done
done

if [[ "$LINK_PROTOCOLS" -eq 1 ]]; then
  proto_dest="$CONFIG_DIR/protocols"
  if [[ -e "$proto_dest" && ! -L "$proto_dest" ]]; then
    echo "install.sh: refusing to overwrite non-symlink at $proto_dest" >&2
    exit 1
  fi
fi

# Sync stable release assets when in release mode so symlinks never break if a temp checkout is removed.
if [[ "$MODE" == "release" ]]; then
  mkdir -p "$INSTALL_DIR"
  RESOLVED_INSTALL="$(cd "$INSTALL_DIR" && pwd -P)"
  if [[ "$RESOLVED_INSTALL" != "$SCRIPT_DIR" ]]; then
    for asset_dir in docs gates sdks templates protocols skills; do
      rm -rf "${RESOLVED_INSTALL:?}/${asset_dir}"
      cp -R "$SCRIPT_DIR/$asset_dir" "$RESOLVED_INSTALL/$asset_dir"
    done
  fi
  SRC_DIR="$RESOLVED_INSTALL"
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
mkdir -p "$INSTALL_DIR"
printf '%s\n' "${SKILL_NAMES[@]}" > "$INSTALL_DIR/.installed-skills"
