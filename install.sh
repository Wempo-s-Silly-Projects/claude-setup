#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copies this Claude Code setup into ~/.claude after backing up the files it
# replaces. Never touches projects/, history, sessions or installed plugins.
#
#   bash install.sh           your own machine (the full setup)
#   bash install.sh --cloud   a Claude Code cloud session (see cloud/README.md)
#   bash install.sh --plugins  your own machine, and install the plugins too
#
# --cloud is non-interactive, leaves out the settings a cloud container
# manages itself (sandbox, terminal look) and installs the plugins too. It is
# also picked automatically when CLAUDE_CODE_REMOTE=true.
# CLAUDE_SETUP_SKIP_PLUGINS=1 skips the plugin step.
set -euo pipefail

CLOUD=0
PLUGINS=0
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] && CLOUD=1
for arg in "$@"; do
  case "$arg" in
    --cloud) CLOUD=1 ;;
    --local) CLOUD=0 ;;
    --plugins) PLUGINS=1 ;;
    -h|--help) sed -n '3,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "install.sh: unknown option: $arg" >&2; exit 2 ;;
  esac
done

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
BACKUP="$DEST/backup-$(date +%Y%m%d-%H%M%S)"

mkdir -p "$DEST"
backed_up=0
for item in CLAUDE.md settings.json rules hooks meter skills; do
  if [ -e "$DEST/$item" ]; then
    mkdir -p "$BACKUP"
    cp -R "$DEST/$item" "$BACKUP/"
    backed_up=1
  fi
done
[ "$backed_up" = 1 ] && echo "Backed up existing files to $BACKUP"

cp "$SRC/CLAUDE.md" "$DEST/CLAUDE.md"
mkdir -p "$DEST/hooks"
# Older versions copied ECC's rule packs here, and Claude loads every rule file
# it finds. CLAUDE.md replaced them; the backup above still has them.
rm -rf "${DEST:?}/rules/ecc"
# Hook scripts settings.json runs: the hard-rule guard and the compaction rules.
cp "$SRC/hooks/guard.py" "$SRC/hooks/hard-rules.sh" "$DEST/hooks/"
chmod +x "$DEST/hooks/guard.py" "$DEST/hooks/hard-rules.sh"
# The cost meter those hooks run (meter/README.md). Limits you set stay yours.
mkdir -p "$DEST/meter"
cp "$SRC"/meter/*.py "$DEST/meter/"
[ -f "$DEST/meter/loop-limits.json" ] || cp "$SRC/meter/loop-limits.json" "$DEST/meter/"
# Skills: each one replaces its old copy whole, so two versions never mix.
# Skills of your own in ~/.claude/skills/ are left alone.
mkdir -p "$DEST/skills"
for skill in "$SRC"/skills/*/; do
  name="$(basename "$skill")"
  rm -rf "${DEST:?}/skills/$name"
  cp -RL "$skill" "$DEST/skills/$name"
done

if [ "$CLOUD" = 1 ]; then
  # Settings come from the same settings.json, minus the keys in
  # cloud/settings-filter.py. Written to a temp file first so a failed
  # filter never leaves a half-written settings.json behind.
  python3 "$SRC/cloud/settings-filter.py" "$SRC/settings.json" > "$DEST/settings.json.tmp"
  mv "$DEST/settings.json.tmp" "$DEST/settings.json"
  echo "Installed the cloud profile into $DEST."
  PLUGINS=1
else
  cp "$SRC/settings.json" "$DEST/settings.json"
  if [ "$PLUGINS" = 1 ]; then
    echo "Installed. Adding the plugins now; restart Claude Code when it finishes."
  else
    echo "Installed. Now add the plugins listed in PLUGINS.md and restart Claude Code."
  fi
fi

# Marks the setup as installed, so the wempos-forum SessionStart hook (and
# anything else that checks) does not install it a second time.
date -u +%Y-%m-%dT%H:%M:%SZ > "$DEST/.claude-setup-installed"

# Plugins last, and never fatal: the setup above is already in place.
if [ "$PLUGINS" = 1 ] && [ "${CLAUDE_SETUP_SKIP_PLUGINS:-}" != 1 ]; then
  CLAUDE_SETUP_CLOUD="$CLOUD" CLAUDE_CONFIG_DIR="$DEST" python3 "$SRC/cloud/install-plugins.py" "$SRC/settings.json" \
    || echo "claude-setup: plugin step failed, carrying on without it"
fi
