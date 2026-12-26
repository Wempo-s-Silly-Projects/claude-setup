# SPDX-FileCopyrightText: 2026 ItsWempo
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Finds out what became of a commit: landed, open, reverted or thrown away."""
import os
import re
import subprocess

LANDED_REFS = ("origin/development", "origin/main", "origin/master", "origin/production", "origin/release")
LOCAL_REFS = ("development", "main", "master")
REVERTS = re.compile(r"This reverts commit ([0-9a-f]{7,40})")
SESSION = re.compile(r"claude\.ai/code/(session_[A-Za-z0-9]+)")
FIELD, RECORD = "\x1f", "\x1e"


# Never go to the network for an object a partial clone lacks.
OFFLINE = {**os.environ, "GIT_NO_LAZY_FETCH": "1"}


def git(repo, *args):
    try:
        done = subprocess.run(["git", "-C", repo, *args], capture_output=True,
                              text=True, errors="replace", timeout=60, env=OFFLINE)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


class Repo:
    """One checkout, read once, from `since` (seconds since 1970) on."""

    def __init__(self, path, since=None):
        self.path = path
        self.window = [f"--since=@{int(since)}"] if since else []
        self.commits, self.by_date = {}, {}
        log = git(path, "log", *self.window, "--branches", "--remotes", "--tags", "HEAD",
                  "--format=%H%x1f%P%x1f%at%x1f%ct%x1f%s%x1f%b%x1e") or ""
        for record in log.split(RECORD):
            fields = record.strip("\n").split(FIELD)
            if len(fields) == 6:
                self.add(*fields)
        self.landed = self.reachable()
        self.reverted = self.find_reverted()

    def add(self, sha, parents, author_ts, commit_ts, subject, body):
        found = SESSION.findall(body)
        self.commits[sha] = {"sha": sha, "merge": " " in parents, "author_ts": int(author_ts),
                             "ts": int(commit_ts), "subject": subject, "body": body,
                             "url": found[-1] if found else None}
        self.by_date.setdefault(int(author_ts), []).append(sha)

    def reachable(self):
        names = (git(self.path, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes") or "").split()
        refs = [r for r in LANDED_REFS if r in names] or [r for r in LOCAL_REFS if r in names]
        return set((git(self.path, "rev-list", *self.window, *refs) or "").split()) if refs else set()

    def find_reverted(self):
        """Commits undone by a revert that was not itself undone."""
        undone = set()
        newest_first = sorted(self.commits.values(), key=lambda c: -c["ts"])
        for commit in newest_first:
            if commit["sha"] in undone:
                continue
            for short in REVERTS.findall(commit["body"]):
                target = self.full(short)
                # A revert waiting on a branch has not undone landed work.
                if target and (commit["sha"] in self.landed or target not in self.landed):
                    undone.add(target)
        return undone

    def full(self, short):
        if short in self.commits:
            return short
        hits = [s for s in self.commits if s.startswith(short)]
        return hits[0] if len(hits) == 1 else None

    def find(self, sha, subject=None, after=0):
        """The commit as it exists now, after any amend, rebase or squash.
        `after` is the earliest it can have been made."""
        here = self.full(sha)
        if here:
            return here
        old = git(self.path, "show", "-s", "--format=%at%x1f%s", sha)
        if old:
            author_ts, _, old_subject = old.strip().partition(FIELD)
            same = self.by_date.get(int(author_ts), [])
            if same:
                return max(same, key=lambda s: s in self.landed)
            subject = subject or old_subject
        # Without the old object the subject has to do, but only a clear match.
        recent = [c for c in self.commits.values() if c["ts"] >= after]
        same = [c["sha"] for c in recent if subject and c["subject"] == subject]
        if same:
            return max(same, key=lambda s: (s in self.landed, self.commits[s]["ts"]))
        return next((c["sha"] for c in recent
                     if subject and f"* {subject}\n" in c["body"] + "\n"), None)

    def owns(self, sha):
        return bool(self.full(sha) or git(self.path, "cat-file", "-e", sha) is not None)

    def outcome(self, sha):
        if sha in self.reverted:
            return "reverted"
        return "landed" if sha in self.landed else "open"

    def by_session(self, url):
        return [c for c in self.commits.values() if url and c["url"] == url and not c["merge"]]


def resolve(repos, sha, subject=None, after=0):
    """(sha now, outcome) of a commit. Gone from every branch means waste; None
    means no checkout here knows it."""
    owners = [r for r in repos if r.full(sha)] or [r for r in repos if r.owns(sha)]
    for repo in owners or repos:
        now = repo.find(sha, subject, after)
        if now:
            return now, repo.outcome(now)
    return sha, "waste" if owners else None
