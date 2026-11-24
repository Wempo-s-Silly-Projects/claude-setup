#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copies this Claude Code setup into ~/.claude after backing up the files it
# replaces. Never touches projects/, history, sessions or installed plugins.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
BACKUP="$DEST/backup-$(date +%Y%m%d-%H%M%S)"

mkdir -p "$DEST" "$BACKUP"
for item in CLAUDE.md settings.json output-styles rules .remember; do
  if [ -e "$DEST/$item" ]; then
    cp -R "$DEST/$item" "$BACKUP/"
  fi
done
echo "Backed up existing files to $BACKUP"

cp "$SRC/CLAUDE.md" "$DEST/CLAUDE.md"
cp "$SRC/settings.json" "$DEST/settings.json"
mkdir -p "$DEST/output-styles" "$DEST/rules" "$DEST/.remember"
cp -R "$SRC/output-styles/." "$DEST/output-styles/"
cp -R "$SRC/rules/." "$DEST/rules/"
cp -Rn "$SRC/.remember/." "$DEST/.remember/" 2>/dev/null || true

echo "Installed. Now add the plugins listed in PLUGINS.md and restart Claude Code."
