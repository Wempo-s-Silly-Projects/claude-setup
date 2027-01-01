#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""PreToolUse guard: turns Wempo's must-hold rules into hard blocks.

Prose in CLAUDE.md is guidance Claude can lose in a long session; this hook
runs on every Bash, Edit, Write and MultiEdit call whatever Claude remembers.
It denies a call by printing a PreToolUse JSON decision and exits 0 in every
other case, so a bug here never stops a session from working.

Rules:
  - pnpm/pnpx only: no npm or npx commands. In pnpm 12 the runner is `pnx`
    (`pnpx` and `pnpm dlx` are aliases); all of them are fine.
  - release is production: no push to the release branch unless Wempo OK'd
    that exact release in his own words (then prefix WEMPO_RELEASE_OK=1).
  - deploy through the repo's script: no bare `wrangler deploy` in a repo
    whose package.json has a "deploy" script.
  - NO Workers Paid, ever: no usage-model or subscription changes.
  - no skip-permissions flag.
  - no innerHTML / outerHTML / insertAdjacentHTML / document.write in code.
"""
import json
import os
import re
import sys

SEP = r"(?:^|[;&|(`]\s*|\$\(\s*|\b(?:then|do|xargs|env|sudo|exec|time)\s+)"
NPM = re.compile(SEP + r"(?:[A-Z_][A-Z0-9_]*=\S*\s+)*(npm|npx)(?:\s|$)")
PUSH = re.compile(r"\bgit\b.*\bpush\b")
RELEASE_REF = re.compile(r"(?:^|[\s:+/])(?:refs/heads/)?release(?:\s|$)")
WRANGLER_DEPLOY = re.compile(r"\bwrangler\s+(?:\S+\s+)*?deploy\b")
WORKERS_PAID = re.compile(
    r"usage_model|usage-model|workers[_ -]?paid|workers/subscription"
    r"|/subscriptions\b.*\b(?:POST|PUT|PATCH)\b|\b(?:POST|PUT|PATCH)\b.*/subscriptions\b",
    re.I,
)
HTML_SINK = re.compile(
    r"\.(?:inner|outer)HTML\s*\+?=(?!=)|\binsertAdjacentHTML\s*\(|\bdocument\.write(?:ln)?\s*\("
)
SKIP_FLAG = "--dangerously-" + "skip-permissions"
CODE_EXT = (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".gjs", ".gts", ".html", ".vue", ".svelte")


def deny(reason):
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        },
        sys.stdout,
    )
    sys.exit(0)


def has_deploy_script(cwd):
    try:
        with open(os.path.join(cwd or ".", "package.json"), encoding="utf-8") as f:
            return "deploy" in json.load(f).get("scripts", {})
    except (OSError, ValueError, AttributeError):
        return False


def check_bash(cmd, cwd):
    if NPM.search(cmd):
        deny(
            "pnpm/pnpx only: rewrite this with pnpm instead of npm, and pnx "
            "(same as pnpx / pnpm dlx) or `pnpm exec` instead of npx."
        )
    if SKIP_FLAG in cmd:
        deny("The skip-permissions flag is never used here.")
    if "WEMPO_RELEASE_OK=1" not in cmd:
        for part in re.split(r"&&|\|\||;|\n|\|", cmd):
            if PUSH.search(part) and RELEASE_REF.search(part):
                deny(
                    "release is production: push to it only after Wempo approved this exact "
                    "release in his own words. If he did, run the same command again prefixed "
                    "with WEMPO_RELEASE_OK=1. Never --force."
                )
    if WRANGLER_DEPLOY.search(cmd) and has_deploy_script(cwd):
        deny("Deploy only with `pnpm run deploy` (it stamps the build); never a bare wrangler deploy.")
    if WORKERS_PAID.search(cmd):
        deny("NO Workers Paid, ever: no usage-model or subscription change. Cut traffic instead.")


def added_text(tool, inp):
    if tool == "Write":
        return inp.get("content", "") or ""
    if tool == "MultiEdit":
        return "\n".join(e.get("new_string", "") or "" for e in inp.get("edits", []))
    return inp.get("new_string", "") or ""


def check_edit(tool, inp):
    path = (inp.get("file_path", "") or "").replace("\\", "/")
    text = added_text(tool, inp)
    if os.path.basename(path).startswith("wrangler.") and "usage_model" in text:
        deny("NO Workers Paid, ever: don't set usage_model in wrangler config.")
    if (
        path.endswith(CODE_EXT)
        and "/vendor/" not in path
        and "/node_modules/" not in path
        and not re.search(r"/(tests?|spec)/", path)
        and HTML_SINK.search(text)
    ):
        deny(
            "No innerHTML/outerHTML/insertAdjacentHTML/document.write: build DOM with "
            "createElement + textContent (or the project's safe renderer)."
        )


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(data, dict):
        return 0
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}
    if tool == "Bash":
        check_bash(inp.get("command", "") or "", data.get("cwd"))
    elif tool in ("Edit", "Write", "MultiEdit"):
        check_edit(tool, inp)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:  # never break a session over a guard bug
        sys.exit(0)
