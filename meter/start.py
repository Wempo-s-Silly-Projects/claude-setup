#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 ItsWempo
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a session costs before it does anything.

  start.py run [--in DIR] [--model M] [--budget TOKENS]   start one, measure it
  start.py show TRANSCRIPT.jsonl [--budget TOKENS]        measure a recorded one

Prints the exact tokens of the first call, then where they came from. The
parts are estimates: characters over the usual characters per token. Exits 1
when the first call is over the budget. `run` spends about a cent on Haiku.
"""
import argparse
import json
import os
import re
import subprocess
import sys

CHARS_PER_TOKEN = 3.8
BUDGET = 36000  # a forum session with no account connectors, measured 2026-12-26: 33,601
PARTS = {  # attachment type -> (label, field holding its text)
    "skill_listing": ("skill list", "content"),
    "agent_listing_delta": ("agent list", "addedLines"),
    "deferred_tools_delta": ("connector and tool names", "addedLines"),
    "mcp_instructions_delta": ("connector instructions", "addedBlocks"),
    "instructions": ("CLAUDE.md, AGENTS.md and rules", "files"),
    "hook_additional_context": ("text added by hooks", "content"),
    "prompt_snapshot": ("Claude Code's own prompt", "systemPrompt"),
}


def text_of(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(text_of(v) for v in value)
    if isinstance(value, dict):
        return "\n".join(text_of(v) for v in value.values())
    return ""


def tool_server(name):
    found = re.match(r"(?:- )?mcp__(.+?)__", name)
    return found.group(1) if found else None


def measure(path):
    """(first call tokens, {part: chars}, {connector: chars})"""
    parts, servers = {}, {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("type") == "assistant":
                usage = (entry.get("message") or {}).get("usage") or {}
                total = sum(usage.get(k) or 0 for k in (
                    "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                if total:
                    return total, parts, servers
            held = entry.get("attachment") or {}
            if held.get("type") in PARTS:
                label, field = PARTS[held["type"]]
                parts[label] = parts.get(label, 0) + len(text_of(held.get(field)))
            if held.get("type") == "deferred_tools_delta":
                for name in held.get("addedLines") or []:
                    server = tool_server(name)
                    if server:
                        servers[server] = servers.get(server, 0) + len(name) + 1
            if held.get("type") == "mcp_instructions_delta":
                for block in held.get("addedBlocks") or []:
                    title = re.match(r"\s*##\s*(\S+)", text_of(block))
                    if title:
                        servers[title.group(1)] = servers.get(title.group(1), 0) + len(text_of(block))
    return 0, parts, servers


def tokens(chars):
    return round(chars / CHARS_PER_TOKEN)


def start_one(folder, model):
    done = subprocess.run(
        ["claude", "-p", "Reply with the word ok.", "--model", model, "--output-format", "json",
         "--strict-mcp-config"],
        cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    session = json.loads(done.stdout)["session_id"]
    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    for root, _, names in os.walk(os.path.join(config, "projects")):
        if session + ".jsonl" in names:
            return os.path.join(root, session + ".jsonl")
    raise FileNotFoundError(f"no transcript for {session}")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("run", "show"))
    parser.add_argument("transcript", nargs="?")
    parser.add_argument("--in", dest="folder", default=".")
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--budget", type=int, default=BUDGET)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.what == "show" and not args.transcript:
        parser.error("show needs a transcript")
    first, parts, servers = measure(start_one(args.folder, args.model) if args.what == "run" else args.transcript)
    over = first == 0 or first > args.budget
    by_size = lambda sizes: {k: tokens(v) for k, v in sorted(sizes.items(), key=lambda i: -i[1])}
    if args.json:
        print(json.dumps({"first_call": first, "budget": args.budget, "over": over,
                          "parts": by_size(parts), "connectors": by_size(servers)}, indent=1))
        return int(over)
    print(f"first call: {first:,} tokens, budget {args.budget:,}: {'OVER' if over else 'ok'}")
    for title, sizes in (("where from (estimate)", parts), ("connectors (estimate)", servers)):
        if sizes:
            print(title + ":")
            for name, size in by_size(sizes).items():
                print(f"  {size:>7,}  {name}")
    return int(over)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
