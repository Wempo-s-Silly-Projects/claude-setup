# SPDX-FileCopyrightText: 2026 ItsWempo
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Spend limits: the check a loop runner makes before each tick, and the hook
that stops a session in the middle of one."""
import json
import math
import os
import re
import time

import ledger
from transcripts import KINDS, day_of, drop_repeats, find_sessions, read_sessions

LIMITS = ("usd_per_session", "usd_per_day", "tokens_per_day")
WRAP_UP = re.compile(r"^\s*git (?:add|commit|push|status|diff|log)\b[^;&|`$<>\n]*$")
GRACE = 1.10  # past this much of a limit even wrapping up is over


def read_limits(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    unknown = sorted(set(raw) - set(LIMITS))
    if unknown:  # a misspelt limit must not look like no limit
        raise ValueError(f"{path} has {', '.join(unknown)}; the limits are {', '.join(LIMITS)}")
    limits = {k: float(raw[k]) for k in LIMITS if raw.get(k) is not None}
    if not all(math.isfinite(v) for v in limits.values()):
        raise ValueError(f"{path} has a limit that is not a real number")
    if not limits:
        raise ValueError(f"{path} sets none of {', '.join(LIMITS)}")
    return limits


def total(calls):
    return {"usd": sum(c["usd"] for c in calls),
            "tokens": sum(c[k] for c in calls for k in KINDS)}


def spent(projects, folder, now, only=None):
    """Today's spend here and in the ledger, and each session's own total."""
    if not only and not os.path.isdir(projects):
        raise ValueError(f"no transcripts folder at {projects}, so nothing can be counted")
    today = day_of(now)
    midnight = now - now % 86400
    paths = only or [p for p in find_sessions(projects) if touched(p) >= midnight - 86400]
    sessions = read_sessions(paths)
    unread = [file for s in sessions for file in s["unread"]]
    if unread:
        raise ValueError(f"cannot read {unread[0]}")
    if not all(c["ts"] for s in sessions for p in s["parts"] for c in p["calls"].values()):
        raise ValueError("a transcript has calls with no time, so their day is unknown")
    here = {s["session"] for s in sessions}
    entries = ledger.load(folder, strict=True)
    drop_repeats(sessions, ledger.paid_elsewhere(entries, here))
    day, each = {"usd": 0.0, "tokens": 0}, {}
    for session in sessions:
        calls = [c for p in session["parts"] for c in p["calls"].values()]
        current = total([c for c in calls if day_of(c["ts"]) == today])
        if current["tokens"]:
            each[session["session"]] = total(calls)["usd"]
        day = {k: day[k] + current[k] for k in day}
    for entry in entries:
        if entry.get("session") in here:
            continue
        rows = [r for r in entry["rows"] if r.get("day") == today]
        day["usd"] += sum(r["usd"] for r in rows)
        day["tokens"] += sum(r[k] for r in rows for k in KINDS)
    return day, each


def touched(path):
    """Newest write to a transcript or any of its subagents'."""
    newest = os.lstat(path).st_mtime
    for root, _, names in os.walk(path[:-len(".jsonl")]):
        newest = max([newest] + [os.path.getmtime(os.path.join(root, n)) for n in names if n.endswith(".jsonl")])
    return newest


def passed(limits, day, each):
    """[(limit, spent, allowed)] for every limit that has been reached."""
    over = []
    if "usd_per_session" in limits:
        over += [(f"usd_per_session ({s})", usd, limits["usd_per_session"])
                 for s, usd in each.items() if usd >= limits["usd_per_session"]]
    if day["usd"] >= limits.get("usd_per_day", float("inf")):
        over.append(("usd_per_day", day["usd"], limits["usd_per_day"]))
    if day["tokens"] >= limits.get("tokens_per_day", float("inf")):
        over.append(("tokens_per_day", day["tokens"], limits["tokens_per_day"]))
    return over


def words(over):
    return "; ".join(f"{name}: {value:,.2f} of {limit:,.2f}" for name, value, limit in over)


def hook(data):
    """PreToolUse answer for one tool call, or None to let it run."""
    path = os.environ.get("WEMPO_LIMITS")
    transcript = data.get("transcript_path") or ""
    if not path or not transcript.endswith(".jsonl") or not os.path.isfile(transcript):
        return None
    limits = read_limits(path)
    day, each = spent(None, ledger.default_dir(), time.time(), only=[transcript])
    over = passed(limits, day, each)
    if not over:
        return None
    if max(value / limit for _, value, limit in over) >= GRACE:
        return {"continue": False, "stopReason": f"Spend limit passed ({words(over)})."}
    command = (data.get("tool_input") or {}).get("command", "")
    if data.get("tool_name") == "Bash" and WRAP_UP.match(command):
        return None
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": f"Spend limit reached ({words(over)}). Only plain git "
                                    "add/commit/push still runs: save the work, say where it stands, stop."}}
