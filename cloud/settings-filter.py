#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Print the cloud profile of settings.json.

Usage: settings-filter.py path/to/settings.json > ~/.claude/settings.json

A Claude Code cloud session runs in a container that Anthropic manages, so a
few keys from the desktop setup either do nothing there or get in the way.
This drops them and keeps everything else, so settings.json stays the one
place to edit.
"""
import json
import sys

# Top-level keys left out in the cloud, and why.
DROP = {
    # The container is already the sandbox; nesting another one inside it
    # can stop Bash from starting.
    "sandbox": "the cloud container is the sandbox",
    # Cloud sessions load plugins from the claude.ai account
    # (claude.ai/customize/plugins), not from user settings, and do not add
    # marketplaces listed here.
    "enabledPlugins": "plugins come from the claude.ai account",
    "extraKnownMarketplaces": "marketplaces are not added in cloud sessions",
    "pluginConfigs": "goes with the plugins above",
    # Terminal look: there is no terminal UI in a cloud session.
    "tui": "no terminal UI",
    "theme": "no terminal UI",
}

# env keys left out in the cloud, and why.
DROP_ENV = {
    # The host sets the compaction threshold to fit the session's context
    # window; overriding it can run the session out of room.
    "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "set by the cloud host",
    # Model routing belongs to the host too: Claude Code ignores this key
    # in a cloud session and logs a warning for it.
    "CLAUDE_CODE_SUBAGENT_MODEL": "model routing is managed by the cloud host",
}


def cloud_profile(settings):
    out = {k: v for k, v in settings.items() if k not in DROP}
    env = {k: v for k, v in settings.get("env", {}).items() if k not in DROP_ENV}
    if env:
        out["env"] = env
    else:
        out.pop("env", None)
    return out


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as f:
        settings = json.load(f)
    json.dump(cloud_profile(settings), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
