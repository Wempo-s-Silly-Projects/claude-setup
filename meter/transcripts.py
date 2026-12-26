# SPDX-FileCopyrightText: 2026 ItsWempo
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reads Claude Code transcripts: every paid API call, and every commit made."""
import json
import os
import re
from datetime import datetime, timezone

from prices import cost, known_model

KINDS = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")
# What git prints after a commit: [branch abc1234] subject
COMMIT_LINE = re.compile(r"^\[(?:detached HEAD|\S+)(?: \(root-commit\))? ([0-9a-f]{7,40})\] (.+)$", re.M)
MAKES_COMMITS = re.compile(r"\bgit\b[^\n]*?\b(?:commit|cherry-pick|revert|merge|am)\b")
SESSION_URL = re.compile(r"claude\.ai/code/(session_[A-Za-z0-9]+)")
THREAD_TITLE = re.compile(r'Thread title: \\?"(.+?)\\?"')


def stamp(text):
    """Seconds since 1970 for an ISO time, or None."""
    try:
        return datetime.fromisoformat((text or "").replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def day_of(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%d")


def tokens_of(usage):
    number = lambda key, source=usage: int(source.get(key) or 0)
    split = usage.get("cache_creation") or {}
    hour = number("ephemeral_1h_input_tokens", split)
    five = number("ephemeral_5m_input_tokens", split)
    # Older lines give only the total; the difference was a five-minute write.
    five += max(0, number("cache_creation_input_tokens") - hour - five)
    return {"input": number("input_tokens"), "output": number("output_tokens"),
            "cache_read": number("cache_read_input_tokens"),
            "cache_write_5m": five, "cache_write_1h": hour}


def usage_parts(message):
    """(model, usage) for each billed part of one response.

    The top-level usage covers the `message` iterations only. Compaction and
    advisor passes are billed too, and are listed only under `iterations`.
    """
    usage = message.get("usage") or {}
    yield message.get("model"), usage
    for part in usage.get("iterations") or []:
        if part.get("type") not in (None, "message"):
            yield part.get("model") or message.get("model"), part


def read_lines(path):
    """Parsed lines of a transcript. A half-written last line is skipped."""
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict):
                yield entry


def blocks(entry, kind):
    content = (entry.get("message") or {}).get("content")
    return [b for b in content if isinstance(b, dict) and b.get("type") == kind] if isinstance(content, list) else []


def commit_commands(entry):
    """Ids of the tool calls whose shell command can make a commit."""
    for block in blocks(entry, "tool_use"):
        command = (block.get("input") or {}).get("command")
        if isinstance(command, str) and MAKES_COMMITS.search(command):
            yield block.get("id")


def result_text(entry, wanted):
    """Output of the wanted tool calls only: any other text may be private."""
    for block in blocks(entry, "tool_result"):
        if block.get("tool_use_id") not in wanted:
            continue
        inner = block.get("content")
        if isinstance(inner, str):
            yield inner
        elif isinstance(inner, list):
            yield "\n".join(b.get("text", "") for b in inner if isinstance(b, dict))


class Call(dict):
    """One billed API call: key, ts, model, agent, the token kinds, usd."""


def merge_call(calls, key, fresh):
    """One response is written as several lines that repeat (or grow) its usage."""
    old = calls.get(key)
    if old:
        for kind in KINDS:
            fresh[kind] = max(old[kind], fresh[kind])
        fresh["searches"] = max(old["searches"], fresh["searches"])
        fresh["ts"] = min(old["ts"], fresh["ts"])
    fresh["usd"] = cost(fresh["model"], fresh, fresh["fast"], fresh["searches"])
    calls[key] = fresh


def read_file(path, agent):
    """(calls, commits, facts) of one transcript file."""
    calls, commits, facts, last_ts, committing = {}, [], {"cwds": []}, 0.0, set()
    entries = list(read_lines(path))
    if not entries and os.path.getsize(path):
        raise OSError(f"{path} holds no readable line")
    for entry in entries:
        ts = stamp(entry.get("timestamp")) or last_ts
        last_ts = ts or last_ts
        branch = entry.get("gitBranch")
        if branch and branch != "HEAD":
            facts["branch"] = branch
        if entry.get("cwd"):
            if entry["cwd"] not in facts["cwds"]:
                facts["cwds"].append(entry["cwd"])
        kind = entry.get("type")
        if kind == "assistant":
            committing.update(commit_commands(entry))
            message = entry.get("message") or {}
            if message.get("model") in (None, "<synthetic>"):
                continue
            base = message.get("id") or entry.get("requestId") or entry.get("uuid")
            for n, (model, usage) in enumerate(usage_parts(message)):
                call = Call(tokens_of(usage), ts=ts, model=model, agent=agent,
                            fast=usage.get("speed") == "fast",
                            searches=int((usage.get("server_tool_use") or {}).get("web_search_requests") or 0))
                merge_call(calls, (base, n), call)
        elif kind == "user":
            for text in result_text(entry, committing):
                for sha, subject in COMMIT_LINE.findall(text):
                    commits.append({"sha": sha, "subject": subject.strip(), "ts": ts})
            if "title" not in facts:
                found = THREAD_TITLE.search(json.dumps(entry.get("message"), ensure_ascii=False))
                if found:
                    facts["title"] = found.group(1)
        elif kind in ("custom-title", "ai-title", "summary"):
            facts["title"] = entry.get("customTitle") or entry.get("aiTitle") or entry.get("summary") or facts.get("title")
        elif kind == "attachment" and "url" not in facts:
            attached = entry.get("attachment") or {}
            if attached.get("type") in ("remote_session_change", "session_context"):
                found = SESSION_URL.search(json.dumps(attached))
                if found:
                    facts["url"] = found.group(1)
    return calls, commits, facts


def session_files(path):
    """The main transcript and every subagent transcript that belongs to it."""
    yield path, "main"
    folder = path[:-len(".jsonl")]
    for root, _, names in os.walk(folder):
        for name in sorted(names):
            if name.endswith(".jsonl") and "subagents" in os.path.relpath(root, folder).split(os.sep):
                yield os.path.join(root, name), "sub"


def find_sessions(projects):
    """Every main transcript under a projects folder."""
    found = []
    for root, folders, names in os.walk(projects):
        folders[:] = [f for f in folders if f not in ("subagents", "tool-results")]
        found += [os.path.join(root, n) for n in names if n.endswith(".jsonl")]
    return sorted(found)


def read_session(path):
    """One session: its id, facts, and one part per transcript file."""
    parts, facts, unread = [], {}, []
    for file, agent in session_files(path):
        try:
            calls, commits, own = read_file(file, agent)
        except OSError:
            unread.append(file)
            continue
        parts.append({"calls": calls, "commits": commits, "agent": agent})
        for key, value in own.items():
            facts.setdefault(key, value)
    return {"session": os.path.basename(path)[:-len(".jsonl")], "facts": facts, "parts": parts,
            "unread": unread}


def read_sessions(paths):
    """Every session once, also when its transcript sits in two folders."""
    sessions = {}
    for session in map(read_session, paths):
        known = sessions.setdefault(session["session"], session)
        if known is not session:
            known["parts"] += session["parts"]
            known["unread"] += session["unread"]
            known["facts"] = {**session["facts"], **known["facts"]}
    return list(sessions.values())


def drop_repeats(sessions, paid=()):
    """A resumed or forked session copies old lines. Count each call once, in
    the session that finished first. `paid` holds ids of calls the ledger already has."""
    def finished(session):
        return max((c["ts"] for p in session["parts"] for c in p["calls"].values()), default=0.0)
    seen = set()
    for session in sorted(sessions, key=lambda s: (finished(s), s["session"])):
        session["copied"] = False
        for part in session["parts"]:
            before = len(part["calls"])
            part["calls"] = {k: c for k, c in part["calls"].items() if k not in seen and k[0] not in paid}
            session["copied"] |= len(part["calls"]) < before
            seen.update(part["calls"])
    return sessions


def priced(model):
    return "list" if known_model(model)[1] else "guess"
