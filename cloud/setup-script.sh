#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Setup script for a Claude Code cloud environment: installs Wempo's Claude
# Code setup into ~/.claude before Claude starts. Paste it into the
# environment's "Setup script" box (see cloud/README.md).
#
# It never fails the session: if the clone or the install goes wrong, the
# session just starts without the setup (or without a plugin that failed).
src=claude-setup
if [ ! -f "$src/install.sh" ]; then
  src="$(mktemp -d)/claude-setup"
  git clone --depth 1 https://github.com/Wempo-s-Silly-Projects/claude-setup.git "$src" \
    || echo "claude-setup: clone failed, starting without it"
fi
if [ -f "$src/install.sh" ]; then
  bash "$src/install.sh" --cloud || echo "claude-setup: install failed, starting without it"
fi
exit 0
