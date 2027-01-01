#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Install this setup's plugins inside a Claude Code cloud container.

Usage: install-plugins.py path/to/settings.json

Reads the marketplaces (extraKnownMarketplaces) and plugins (enabledPlugins)
from the desktop settings.json, so that file stays the one list to edit, then
runs `claude plugin marketplace add` and `claude plugin install` for each.
Afterwards it finishes the parts of ECC a plugin install leaves out: the
language rules and the npm packages its scripts need.

It runs from the cloud environment's setup script, which must finish in about
five minutes and must not fail the session. So every command has a timeout,
the whole run has a deadline, a failure is reported and skipped, and the exit
code is always 0.
"""
import json
import os
import shutil
import subprocess
import sys
import time

# The setup script has to finish within roughly five minutes for the
# container to be cached. Stop starting new work well before that.
DEADLINE_SECONDS = int(os.environ.get("CLAUDE_SETUP_PLUGIN_DEADLINE", "210"))
COMMAND_TIMEOUT_SECONDS = 60
# Never installed, even if settings.json lists them: their hooks need a login
# in a browser, and without one they block every Write, Edit and Bash call.
NEVER_INSTALL = {"semgrep-guardian@anthropic-plugin-directory"}

# Cloud sessions never start plugin language servers (Claude Code docs,
# "Code intelligence"), so the *-lsp plugins only cost install time there.
CLOUD = os.environ.get("CLAUDE_SETUP_CLOUD") == "1"


def skipped_here(name):
    return name in NEVER_INSTALL or (CLOUD and name.split("@")[0].endswith("-lsp"))
# Dropped from the setup on 2026-12-16 (not used for forum work). Uninstalled
# where an older run of this installer put them, so they stop loading.
RETIRED = {
    "agent-sdk-dev@anthropic-plugin-directory",
    "amplitude@anthropic-plugin-directory",
    "browser-use@anthropic-plugin-directory",
    "canva@anthropic-plugin-directory",
    "clangd-lsp@claude-plugins-official",
    "code-modernization@anthropic-plugin-directory",
    "code-simplifier@anthropic-plugin-directory",
    "context7@anthropic-plugin-directory",
    "csharp-lsp@claude-plugins-official",
    "data-engineering@claude-plugins-official",
    "exa-deep-research@anthropic-plugin-directory",
    "figma@claude-plugins-official",
    "github@anthropic-plugin-directory",
    "jdtls-lsp@claude-plugins-official",
    "knowledge-catalog@anthropic-plugin-directory",
    "kotlin-lsp@claude-plugins-official",
    "lua-lsp@claude-plugins-official",
    "mcp-tunnels@anthropic-plugin-directory",
    "microsoft-docs@anthropic-plugin-directory",
    "new-relic@anthropic-plugin-directory",
    "php-lsp@claude-plugins-official",
    "playground@anthropic-plugin-directory",
    "project-artifact@anthropic-plugin-directory",
    "superdesign@anthropic-plugin-directory",
    "swift-lsp@claude-plugins-official",
    "ui-theme-designer@anthropic-plugin-directory",
    "windsor.ai-ads-and-marketing-data@anthropic-plugin-directory",
}
ECC_MARKETPLACE = "ecc"
# common and web ship in this repo (rules/ecc/). ECC's README: "Claude Code plugins cannot distribute rules, so add only the
# rule packs you actually want" (common + your stack). These are the stacks
# our repos use: JS (typescript pack), the Python hook scripts, and Ruby for
# the Discourse repo. https://github.com/affaan-m/ECC#claude-code-details
ECC_RULES_WANTED = {"typescript", "python", "ruby"}

START = time.monotonic()


def time_left():
    return DEADLINE_SECONDS - (time.monotonic() - START)


def run(args, cwd=None):
    """Run one command. Returns (ok, last line of output)."""
    budget = min(COMMAND_TIMEOUT_SECONDS, time_left())
    if budget <= 1:
        return False, "skipped: out of time"
    try:
        done = subprocess.run(
            args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, timeout=budget,
        )
    except subprocess.TimeoutExpired:
        return False, "timed out"
    except OSError as err:
        return False, str(err)
    lines = [line for line in done.stdout.strip().splitlines() if line.strip()]
    return done.returncode == 0, lines[-1].strip() if lines else ""


def marketplace_source(entry):
    """The argument `claude plugin marketplace add` takes for a settings entry."""
    source = entry.get("source", {})
    return source.get("repo") or source.get("url") or source.get("path")


def add_marketplaces(settings):
    failed = []
    for name, entry in settings.get("extraKnownMarketplaces", {}).items():
        source = marketplace_source(entry)
        if not source:
            failed.append(name)
            continue
        ok, note = run(["claude", "plugin", "marketplace", "add", source])
        if not ok:
            failed.append(name)
            print(f"claude-setup: marketplace {name} not added: {note}")
    return failed


def install_plugins(settings):
    wanted = [
        name for name, on in settings.get("enabledPlugins", {}).items()
        if on and not skipped_here(name)
    ]
    failed = []
    for plugin in wanted:
        ok, note = run(["claude", "plugin", "install", plugin])
        if not ok:
            failed.append(plugin)
            print(f"claude-setup: plugin {plugin} not installed: {note}")
    return wanted, failed


def remove_retired(settings):
    """Uninstall retired plugins that are still installed. Errors are ignored."""
    listed = set(settings.get("enabledPlugins", {}))
    installed = os.path.join(config_dir(), "plugins", "installed_plugins.json")
    try:
        with open(installed, encoding="utf-8") as f:
            present = set(json.load(f).get("plugins", {}))
    except (OSError, ValueError):
        return
    for plugin in sorted((RETIRED | NEVER_INSTALL) & present - listed):
        ok, note = run(["claude", "plugin", "uninstall", plugin])
        print(f"claude-setup: retired plugin {plugin} "
              f"{'removed' if ok else 'not removed: ' + note}")


def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def finish_ecc():
    """Add what `claude plugin install ecc@ecc` leaves out."""
    plugins = os.path.join(config_dir(), "plugins")

    # Rules cannot ship inside a plugin. The language sets are scoped with
    # `paths:`, so they only load when a matching file is being worked on.
    upstream = os.path.join(plugins, "marketplaces", ECC_MARKETPLACE, "rules")
    target = os.path.join(config_dir(), "rules", "ecc")
    copied = 0
    if os.path.isdir(upstream):
        for name in sorted(os.listdir(upstream)):
            src = os.path.join(upstream, name)
            if os.path.isdir(src) and name in ECC_RULES_WANTED:
                shutil.copytree(src, os.path.join(target, name), dirs_exist_ok=True)
                copied += 1
    print(f"claude-setup: ECC language rule sets added: {copied} of {len(ECC_RULES_WANTED)}")

    # The plugin install skips ECC's npm packages (its package.json uses
    # overrides), but its scripts need them. --ignore-scripts keeps package
    # install scripts from running, as ECC's own installer does.
    cache = os.path.join(plugins, "cache", ECC_MARKETPLACE, "ecc")
    versions = sorted(os.listdir(cache)) if os.path.isdir(cache) else []
    for version in versions:
        root = os.path.join(cache, version)
        if not os.path.isfile(os.path.join(root, "package.json")):
            continue
        if os.path.isdir(os.path.join(root, "node_modules")):
            continue
        ok, note = run(
            ["npm", "install", "--omit=dev", "--ignore-scripts", "--no-audit",
             "--no-fund", "--loglevel=error"],
            cwd=root,
        )
        print(f"claude-setup: ECC npm packages {'installed' if ok else 'not installed: ' + note}")


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return
    if not shutil.which("claude"):
        print("claude-setup: no claude command here, skipping plugins")
        return
    with open(argv[1], encoding="utf-8") as f:
        settings = json.load(f)
    remove_retired(settings)
    add_marketplaces(settings)
    wanted, failed = install_plugins(settings)
    if f"ecc@{ECC_MARKETPLACE}" in wanted and f"ecc@{ECC_MARKETPLACE}" not in failed:
        finish_ecc()
    print(
        f"claude-setup: {len(wanted) - len(failed)} of {len(wanted)} plugins "
        f"installed in {time.monotonic() - START:.0f}s"
    )


if __name__ == "__main__":
    try:
        main(sys.argv)
    except Exception as err:  # never fail the session over plugins
        print(f"claude-setup: plugin install stopped early: {err}")
    sys.exit(0)
