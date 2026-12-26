#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 ItsWempo
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What our agents cost, per commit, with a stop that works.

  meter.py collect --projects DIR [--ledger DIR] [--repo DIR]...
  meter.py report  [--ledger DIR] [--day YYYY-MM-DD] [--repo DIR]... [--github OWNER/REPO]... [--json]
  meter.py check   --limits FILE [--projects DIR] [--ledger DIR] [--stop-file FILE]
  meter.py save    Stop/SessionEnd hook: writes this session's row
  meter.py stop    PreToolUse hook: stops a session past the limits in $WEMPO_LIMITS

`check` exits 0 to go on, 3 to stop, and 2 when it cannot tell; a loop runner
must start a tick only on 0. Prices are Anthropic's list prices (prices.py). On
a subscription they show relative cost, not a bill.
"""
import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger  # noqa: E402
import limits as brake  # noqa: E402
from commits import Repo, git  # noqa: E402
from transcripts import KINDS, day_of, drop_repeats, find_sessions, read_session  # noqa: E402

STOP, UNSURE = 3, 2


def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def repos_at(paths):
    tops = [(git(p, "rev-parse", "--show-toplevel") or "").strip() for p in paths]
    return [Repo(top) for top in dict.fromkeys(tops) if top]


def nearby_repos(cwd):
    """The checkout we are in, or every checkout right below the folder."""
    if git(cwd, "rev-parse", "--show-toplevel"):
        return repos_at([cwd])
    return repos_at([os.path.join(cwd, n) for n in sorted(os.listdir(cwd))
                     if os.path.exists(os.path.join(cwd, n, ".git"))])


def collect(args):
    repos = repos_at(args.repo)
    sessions = drop_repeats([read_session(p) for p in find_sessions(args.projects)])
    saved = [e for e in (ledger.save(s, repos, args.ledger) for s in sessions) if e]
    print(f"{len(saved)} sessions, ${sum(e['usd'] for e in saved):.2f}, in {args.ledger}")
    return 0


def green(slug, sha, known):
    """Did every check on this commit pass? Finished answers are remembered."""
    key = f"{slug}@{sha}"
    if key not in known:
        done = subprocess.run(["gh", "api", f"repos/{slug}/commits/{sha}/check-runs?per_page=100"],
                              capture_output=True, text=True, timeout=30)
        runs = json.loads(done.stdout).get("check_runs", []) if done.returncode == 0 else []
        if not runs or any(r["status"] != "completed" for r in runs):
            return False
        known[key] = all(r["conclusion"] in ("success", "neutral", "skipped") for r in runs)
    return known[key]


def green_commits(args, shas):
    if not args.github:
        return None
    path = os.path.join(args.ledger, "checks.json")
    try:
        with open(path, encoding="utf-8") as f:
            known = json.load(f)
    except (OSError, ValueError):
        known = {}
    count = sum(any(green(slug, sha, known) for slug in args.github) for sha in shas)
    ledger.write_json(path, known)
    return count


def grouped(rows, key):
    groups = {}
    for row in rows:
        groups[row[key]] = groups.get(row[key], 0.0) + row["usd"]
    return dict(sorted(groups.items(), key=lambda item: -item[1]))


def summary(args):
    entries = ledger.settle_again(ledger.load(args.ledger), repos_at(args.repo))
    rows = [r for e in entries for r in e["rows"] if not args.day or r.get("day") == args.day]
    usd = sum(r["usd"] for r in rows)
    shas = {r["commit"] for r in rows if r["commit"] and r["outcome"] != "waste"}
    undone = {r["commit"] for r in rows if r["outcome"] == "reverted"}
    passing = green_commits(args, shas)
    starts = [e["first_prompt_tokens"] for e in entries if e.get("first_prompt_tokens")
              and any(r in rows for r in e["rows"])]
    each = lambda dollars, count: round(dollars / count, 4) if count else None
    return {
        "day": args.day, "sessions": len({r["session"] for r in rows}), "usd": round(usd, 4),
        "tokens": sum(r[k] for r in rows for k in KINDS), **{k: sum(r[k] for r in rows) for k in KINDS},
        "commits": len(shas), "green_checks": passing, "reverted_commits": len(undone),
        "usd_per_commit": each(usd, len(shas)), "usd_per_green_check": each(usd, passing),
        "usd_per_reverted_commit": each(sum(r["usd"] for r in rows if r["outcome"] == "reverted"), len(undone)),
        "waste_usd": round(sum(r["usd"] for r in rows if r["outcome"] == "waste"), 4),
        "median_first_prompt_tokens": sorted(starts)[len(starts) // 2] if starts else None,
        "by_task": grouped(rows, "task"), "by_model": grouped(rows, "model"),
        "by_outcome": grouped(rows, "outcome"),
        "guessed_prices": sorted({r["model"] for r in rows if r.get("priced") == "guess"}),
    }


def report(args):
    found = summary(args)
    if args.json:
        print(json.dumps(found, indent=1, ensure_ascii=False))
        return 0
    money = lambda value: "no data yet" if value is None else f"${value:,.2f}"
    print(f"{args.day or 'All days'}: {money(found['usd'])} over {found['sessions']} sessions, "
          f"{found['commits']} commits, {found['tokens']:,} tokens")
    for label, key in (("per commit", "usd_per_commit"), ("per green check", "usd_per_green_check"),
                       ("per reverted commit", "usd_per_reverted_commit"), ("no commit (waste)", "waste_usd")):
        print(f"  {label}: {money(found[key])}")
    for title in ("by_task", "by_model"):
        print(title.replace("_", " ") + ":")
        for name, usd in list(found[title].items())[:10]:
            print(f"  {money(usd):>10}  {name}")
    if found["guessed_prices"]:
        print("prices guessed for: " + ", ".join(found["guessed_prices"]))
    return 0


def check(args):
    try:
        limits = brake.read_limits(args.limits)
        day, each = brake.spent(args.projects, args.ledger, time.time())
    except (OSError, ValueError) as err:
        print(json.dumps({"stop": None, "error": str(err)}))
        return UNSURE
    over = brake.passed(limits, day, each)
    print(json.dumps({"stop": bool(over), "why": brake.words(over), "day": day}))
    if over and args.stop_file:
        ledger.write_json(args.stop_file, {"at": int(time.time()), "why": brake.words(over)})
    return STOP if over else 0


def save_hook(args):
    data = json.load(sys.stdin)
    path = data.get("transcript_path") or ""
    if os.path.isfile(path):
        ledger.save(read_session(path), nearby_repos(data.get("cwd") or "."), args.ledger)
    return 0


def stop_hook(args):
    answer = brake.hook(json.load(sys.stdin))
    if answer:
        print(json.dumps(answer))
    return 0


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run in (("collect", collect), ("report", report), ("check", check),
                      ("save", save_hook), ("stop", stop_hook)):
        sub = commands.add_parser(name)
        sub.set_defaults(run=run)
        sub.add_argument("--ledger", default=ledger.default_dir())
        if name in ("collect", "check"):
            sub.add_argument("--projects", default=os.path.join(config_dir(), "projects"))
        if name in ("collect", "report"):
            sub.add_argument("--repo", action="append", default=[])
        if name == "report":
            sub.add_argument("--day", help="UTC day, or 'today'")
            sub.add_argument("--github", action="append", default=[], metavar="OWNER/REPO")
            sub.add_argument("--json", action="store_true")
        if name == "check":
            sub.add_argument("--limits", required=True)
            sub.add_argument("--stop-file")
    args = parser.parse_args(argv)
    if getattr(args, "day", None) == "today":
        args.day = day_of(time.time())
    return args


def main(argv):
    args = parse(argv)
    if args.command not in ("save", "stop"):
        return args.run(args)
    try:  # a bug in the meter must never break a session
        return args.run(args)
    except Exception as err:
        print(f"meter: {err}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
