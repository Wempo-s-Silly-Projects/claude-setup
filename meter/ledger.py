# SPDX-FileCopyrightText: 2026 ItsWempo
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The ledger: one small JSON file per session, so two threads never overwrite
each other. It holds counts, dollars, titles and commit ids, never prompts.

How spend is attributed: a session's calls are put in time order, and each call
belongs to the next commit made after it. What follows the last commit (the
push, the PR, the report) belongs to that last commit. A subagent that commits
is matched to its own commits first. No commit at all means waste.
"""
import json
import math
import os
import sys
import tempfile
from bisect import bisect_left
from datetime import datetime

from commits import resolve
from transcripts import KINDS, day_of, priced

SHARED = "/mnt/project-files/"
SAME_COMMIT = 120  # seconds between git printing a commit and its author date, at most
HOUR, DAY = 3600, 86400


def default_dir():
    """Outside the container when there is somewhere to put it."""
    if os.environ.get("WEMPO_LEDGER_DIR"):
        return os.environ["WEMPO_LEDGER_DIR"]
    if os.path.isdir(SHARED):
        return os.path.join(SHARED, "agent-ledger")
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    return os.path.join(home, "agent-ledger")


def commit_times(session, repos):
    """Commits seen in each transcript, plus quiet ones found by trailer."""
    parts = [sorted(p["commits"], key=lambda c: c["ts"]) for p in session["parts"]]
    seen = [c for commits in parts for c in commits]
    calls = [c["ts"] for p in session["parts"] for c in p["calls"].values()]
    if calls:
        for repo in repos:
            known = {repo.full(c["sha"]) for c in seen}
            for extra in repo.by_session(session["facts"].get("url")):
                again = any(c["subject"] == extra["subject"] and abs(c["ts"] - extra["author_ts"]) < SAME_COMMIT
                            for c in seen)
                if extra["sha"] not in known and not again and min(calls) <= extra["author_ts"]:
                    seen.append({"sha": extra["sha"], "subject": extra["subject"], "ts": extra["author_ts"]})
    return parts, sorted(seen, key=lambda c: c["ts"])


def next_commit(commits, ts):
    if not commits:
        return None
    at = bisect_left([c["ts"] for c in commits], ts)
    return commits[min(at, len(commits) - 1)]


def task_of(facts):
    return os.environ.get("WEMPO_TASK") or facts.get("title") or facts.get("branch") or "untitled"


def rows_of(session, repos):
    per_part, everyone = commit_times(session, repos)
    rows, settled = {}, {}
    for part, own in zip(session["parts"], per_part):
        for call in part["calls"].values():
            commit = next_commit(own if part["agent"] == "sub" and own else everyone, call["ts"])
            sha, outcome, subject = None, "waste", None
            if commit:
                if commit["sha"] not in settled:
                    settled[commit["sha"]] = resolve(repos, commit["sha"], commit["subject"], commit["ts"] - HOUR)
                sha, outcome = settled[commit["sha"]]
                outcome = outcome or "open"
                subject = commit["subject"]
            key = (sha, call["model"], part["agent"], day_of(call["ts"]))
            row = rows.setdefault(key, {
                "session": session["session"], "url": session["facts"].get("url"),
                "task": task_of(session["facts"]), "model": call["model"], "agent": part["agent"],
                "commit": sha, "subject": subject, "outcome": outcome, "day": key[3],
                "calls": 0, **{k: 0 for k in KINDS}, "usd": 0.0, "priced": priced(call["model"])})
            row["calls"] += 1
            row["usd"] += call["usd"]
            for kind in KINDS:
                row[kind] += call[kind]
    return [{**r, "usd": round(r["usd"], 6)} for r in rows.values()]


def first_prompt(session):
    """Tokens in the main agent's first call: what the setup cost at the door."""
    main = [c for p in session["parts"] if p["agent"] == "main" for c in p["calls"].values()]
    if not main:
        return 0
    first = min(main, key=lambda c: c["ts"])
    return sum(first[k] for k in KINDS if k != "output")


def write_json(path, value):
    """Whole file or nothing, so a reader never sees half a row."""
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=folder, prefix=".tmp-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            json.dump(value, f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.replace(temp, path)
    except OSError:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def save(session, repos, folder):
    rows = rows_of(session, repos)
    path = os.path.join(folder, session["session"] + ".json")
    if not rows:
        if session.get("copied") and os.path.exists(path):
            os.unlink(path)  # every call in it is on another session's bill now
        return None
    entry = {"session": session["session"], "first_prompt_tokens": first_prompt(session),
             "usd": round(sum(r["usd"] for r in rows), 6), "rows": rows,
             "calls": sorted({key[0] for p in session["parts"] for key in p["calls"] if key[0]})}
    write_json(path, entry)
    return entry


def countable(entry):
    """Can this entry's money be added up? Each row needs a day and real sums."""
    if not isinstance(entry, dict) or not isinstance(entry.get("rows"), list):
        return False
    try:
        for row in entry["rows"]:
            day_start(row["day"])
            if not all(math.isfinite(row[k]) and row[k] >= 0 for k in ("usd", *KINDS)):
                return False
    except (KeyError, TypeError, ValueError):
        return False
    return True


def load(folder, strict=False):
    """Every session in the ledger. A damaged file is said out loud, or with
    `strict` is an error: a limit can't be checked against money we can't see."""
    entries = []
    for name in sorted(os.listdir(folder)) if os.path.exists(folder) else []:
        if not name.endswith(".json") or name.startswith((".", "checks")):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                entry = json.load(f)
            if not countable(entry):
                raise ValueError("not a ledger entry")
        except (OSError, ValueError) as err:
            if strict:
                raise ValueError(f"cannot read {name} in the ledger: {err}") from err
            print(f"meter: skipped {name} in the ledger: {err}", file=sys.stderr)
            continue
        entries.append(entry)
    return entries


def paid_elsewhere(entries, here):
    """Calls the ledger already has under sessions other than `here`: a fork or
    a resumed session copies those lines into its own transcript."""
    return {key for e in entries if e.get("session") not in here for key in e.get("calls", [])}


def day_start(day):
    return datetime.fromisoformat(day + "T00:00:00+00:00").timestamp()


def settle_again(entries, repos):
    """Commits land, or get reverted, after their session ends."""
    def fresh(row):
        if not repos or not row.get("commit"):
            return row
        sha, outcome = resolve(repos, row["commit"], row.get("subject"), day_start(row["day"]))
        if outcome is None:  # not in any checkout here: keep what the session knew
            return row
        return {**row, "commit": sha, "outcome": outcome}
    return [{**e, "rows": [fresh(r) for r in e["rows"]]} for e in entries]
