# SPDX-FileCopyrightText: 2026 ItsWempo
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Finds out what became of a commit: landed, open, reverted or thrown away."""
import re
import subprocess

LANDED_REFS = ("origin/development", "origin/main", "origin/master", "origin/production", "origin/release")
LOCAL_REFS = ("development", "main", "master")
REVERTS = re.compile(r"This reverts commit ([0-9a-f]{7,40})")
SESSION = re.compile(r"claude\.ai/code/(session_[A-Za-z0-9]+)")
FIELD, RECORD = "\x1f", "\x1e"


def git(repo, *args):
    try:
        done = subprocess.run(["git", "-C", repo, *args], capture_output=True,
                              text=True, errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


class Repo:
    """One checkout, read once."""

    def __init__(self, path):
        self.path = path
        self.commits, self.by_date, self.by_subject = {}, {}, {}
        log = git(path, "log", "--branches", "--remotes", "--tags", "HEAD",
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
        self.by_subject.setdefault(subject, []).append(sha)

    def reachable(self):
        refs = [r for r in LANDED_REFS if git(self.path, "rev-parse", "-q", "--verify", r)]
        refs = refs or [r for r in LOCAL_REFS if git(self.path, "rev-parse", "-q", "--verify", r)]
        return set((git(self.path, "rev-list", *refs) or "").split()) if refs else set()

    def find_reverted(self):
        """Commits undone by a revert that was not itself undone."""
        undone = set()
        newest_first = sorted(self.commits.values(), key=lambda c: -c["ts"])
        for commit in newest_first:
            if commit["sha"] in undone:
                continue
            for short in REVERTS.findall(commit["body"]):
                target = self.full(short)
                if target:
                    undone.add(target)
        return undone

    def full(self, short):
        if short in self.commits:
            return short
        hits = [s for s in self.commits if s.startswith(short)]
        return hits[0] if len(hits) == 1 else None

    def find(self, sha, subject=None):
        """The commit as it exists now, after any amend, rebase or squash."""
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
        same = self.by_subject.get(subject or "", [])
        if same:
            return max(same, key=lambda s: (s in self.landed, self.commits[s]["ts"]))
        return next((c["sha"] for c in self.commits.values()
                     if subject and f"* {subject}\n" in c["body"] + "\n"), None)

    def owns(self, sha):
        return bool(self.full(sha) or git(self.path, "cat-file", "-e", sha) is not None)

    def outcome(self, sha):
        if sha in self.reverted:
            return "reverted"
        return "landed" if sha in self.landed else "open"

    def by_session(self, url):
        return [c for c in self.commits.values() if url and c["url"] == url and not c["merge"]]


def resolve(repos, sha, subject=None):
    """(sha now, outcome) of a commit. Gone from every branch means waste."""
    if not repos:
        return sha, "open"
    ordered = sorted(repos, key=lambda r: not r.owns(sha))
    for repo in ordered:
        now = repo.find(sha, subject)
        if now:
            return now, repo.outcome(now)
    return sha, "waste"
