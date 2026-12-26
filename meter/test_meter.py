#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 ItsWempo
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Runs the meter on made-up sessions with known counts and a throwaway repo."""
import contextlib
import datetime
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import meter
import start
from prices import cost

HAIKU, OPUS = "claude-haiku-5-5", "claude-opus-5-5"
URL = "https://claude.ai/code/session_TEST"


def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def call(ts, key, model=OPUS, output=100, lines=2, **usage):
    """One API call as Claude Code writes it: several lines, the same usage."""
    message = {"id": key, "model": model, "role": "assistant", "content": [{"type": "text", "text": "."}],
               "usage": {"input_tokens": 10, "output_tokens": output, "cache_read_input_tokens": 1000,
                         "cache_creation_input_tokens": 200,
                         "cache_creation": {"ephemeral_5m_input_tokens": 50, "ephemeral_1h_input_tokens": 150},
                         **usage}}
    return [{"type": "assistant", "timestamp": iso(ts), "requestId": "r" + key, "message": message}] * lines


def ran(ts, command, text):
    """One shell command and what it printed."""
    return [{"type": "assistant", "timestamp": iso(ts), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": command}}]}},
            {"type": "user", "timestamp": iso(ts), "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "t", "content": text}]}}]


def committed(ts, sha, subject, branch="work"):
    return ran(ts, "git add -A && git commit -m x", f"[{branch} {sha}] {subject}\n 1 file changed, 1 insertion(+)")


ONE_CALL = cost(OPUS, {"input": 10, "output": 100, "cache_read": 1000, "cache_write_5m": 50, "cache_write_1h": 150})


class Sandbox(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        self.projects = os.path.join(self.root, "projects")
        self.ledger = os.path.join(self.root, "ledger")
        self.now = int(time.time())
        clean = {k: v for k, v in os.environ.items() if not k.startswith("WEMPO_")}
        patch = mock.patch.dict(os.environ, {**clean, "WEMPO_LEDGER_DIR": self.ledger}, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def session(self, name, *entries, sub=None):
        path = os.path.join(self.projects, "slug", name + ".jsonl")
        if sub:
            path = os.path.join(self.projects, "slug", name, "subagents", f"agent-{sub}.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            for entry in (e for group in entries for e in group):
                f.write(json.dumps({"sessionId": name, "cwd": self.root, **entry}) + "\n")
        return path

    def git(self, *args, ts=None):
        stamp = {"GIT_AUTHOR_DATE": f"{ts} +0000", "GIT_COMMITTER_DATE": f"{ts} +0000"} if ts else {}
        done = subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@example.com",
                               "-c", "commit.gpgsign=false", *args],
                              capture_output=True, text=True, check=True, env={**os.environ, **stamp})
        return done.stdout.strip()

    def commit(self, subject, ts, body=""):
        self.git("commit", "-q", "--allow-empty", "-m", subject, "-m", body or "body", ts=ts)
        return self.git("rev-parse", "HEAD")

    def run_meter(self, *args, stdin=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch("sys.stdin", io.StringIO(json.dumps(stdin))):
            code = meter.main([*args])
        return code, out.getvalue()

    def collect(self, *more):
        self.assertEqual(self.run_meter("collect", "--projects", self.projects, *more)[0], 0)

    def rows(self, name):
        with open(os.path.join(self.ledger, name + ".json"), encoding="utf-8") as f:
            return json.load(f)["rows"]

    def report(self, *more):
        return json.loads(self.run_meter("report", "--json", *more)[1])


class Counting(Sandbox):
    def test_repeated_lines_of_one_call_count_once(self):
        self.session("a", call(self.now, "m1", lines=3), call(self.now + 1, "m2"))
        self.collect()
        (row,) = self.rows("a")
        self.assertEqual([row[k] for k in ("calls", "input", "output", "cache_read", "cache_write_5m", "cache_write_1h")],
                         [2, 20, 200, 2000, 100, 300])
        self.assertAlmostEqual(row["usd"], 2 * ONE_CALL, places=6)

    def test_price_of_a_call_by_hand(self):
        by_hand = (10 * 4 + 100 * 20 + 1000 * 0.20 + 50 * 5 + 150 * 8) / 1e6
        self.assertAlmostEqual(ONE_CALL, by_hand, places=12)

    def test_subagents_and_models_get_their_own_rows(self):
        self.session("a", call(self.now, "m1"))
        self.session("a", call(self.now, "s1", model=HAIKU), sub="x")
        self.collect()
        self.assertEqual({(r["agent"], r["model"]) for r in self.rows("a")}, {("main", OPUS), ("sub", HAIKU)})

    def test_a_forked_session_does_not_pay_twice(self):
        self.session("a", call(self.now, "m1"))
        self.session("b", call(self.now, "m1"), call(self.now + 5, "m2"))
        self.collect()
        self.assertAlmostEqual(self.report()["usd"], 2 * ONE_CALL, places=4)

    def test_the_save_hook_does_not_pay_a_fork_twice(self):
        a = self.session("a", call(self.now, "m1"))
        b = self.session("b", call(self.now, "m1"), call(self.now + 5, "m2"))
        for path in (a, b, a, b):
            self.run_meter("save", stdin={"transcript_path": path, "cwd": self.root})
        self.assertAlmostEqual(self.report()["usd"], 2 * ONE_CALL, places=4)

    def test_a_fork_is_not_paid_twice_when_the_original_is_elsewhere_or_gone(self):
        for how in ("save", "collect"):
            for gone in (True, False):
                with self.subTest(how=how, gone=gone), tempfile.TemporaryDirectory() as home:
                    ledger = os.path.join(home, "ledger")
                    paths = []
                    for folder, entries in (("one", call(self.now, "m1")),
                                            ("two", call(self.now, "m1") + call(self.now + 5, "m2"))):
                        os.makedirs(os.path.join(home, "projects", folder))
                        paths.append(os.path.join(home, "projects", folder, folder + ".jsonl"))
                        with open(paths[-1], "w", encoding="utf-8") as f:
                            f.writelines(json.dumps(e) + "\n" for e in entries)
                    self.run_meter("save", "--ledger", ledger, stdin={"transcript_path": paths[0], "cwd": home})
                    if gone:
                        os.unlink(paths[0])
                    if how == "save":
                        self.run_meter("save", "--ledger", ledger, stdin={"transcript_path": paths[1], "cwd": home})
                    else:
                        self.run_meter("collect", "--ledger", ledger, "--projects", os.path.join(home, "projects"))
                    out = self.run_meter("report", "--ledger", ledger, "--json")
                    self.assertAlmostEqual(json.loads(out[1])["usd"], 2 * ONE_CALL, places=4)

    def test_an_idle_fork_saved_first_leaves_no_second_bill(self):
        original = self.session("b", call(self.now, "m1"))
        self.run_meter("save", stdin={"transcript_path": original, "cwd": self.root})
        self.session("a", call(self.now, "m1"))
        self.collect()
        self.assertAlmostEqual(self.report()["usd"], ONE_CALL, places=4)

    def test_one_session_in_two_folders_keeps_all_its_spend(self):
        self.session("a", call(self.now, "m1"))
        os.rename(os.path.join(self.projects, "slug"), os.path.join(self.projects, "other"))
        self.session("a", call(self.now, "m1"), call(self.now + 5, "m2"))
        self.session("a", call(self.now + 9, "m3"), sub="x")
        self.collect()
        self.assertAlmostEqual(self.report()["usd"], 3 * ONE_CALL, places=4)

    def test_a_call_copied_into_a_subagent_counts_once(self):
        path = self.session("a", call(self.now, "m1"))
        self.session("a", call(self.now, "m1"), call(self.now, "m2"), sub="x")
        self.run_meter("save", stdin={"transcript_path": path, "cwd": self.root})
        self.assertEqual(sum(r["calls"] for r in self.rows("a")), 2)

    def test_text_that_only_looks_like_a_commit_stays_out(self):
        self.session("a", call(self.now, "m1"),
                     ran(self.now, "cat log.txt", "[worker 20261226] login token for bob@example.com sent"))
        self.collect()
        self.assertNotIn("bob", json.dumps(self.rows("a")))
        self.assertIsNone(self.rows("a")[0]["commit"])

    def test_broken_lines_are_skipped(self):
        path = self.session("a", call(self.now, "m1"))
        with open(path, "a", encoding="utf-8") as f:
            f.write('{"type": "assistant", "mess')
        self.collect()
        self.assertEqual(self.rows("a")[0]["calls"], 1)

    def test_no_prompt_text_reaches_the_ledger(self):
        said = {"type": "user", "timestamp": iso(self.now), "message": {"role": "user", "content": "hunter2"}}
        self.session("a", [said], call(self.now, "m1"))
        self.collect()
        self.assertNotIn("hunter2", json.dumps(self.rows("a")))


class Outcomes(Sandbox):
    def setUp(self):
        super().setUp()
        self.git("init", "-q", "-b", "main")
        self.commit("chore: start", self.now - 9000)
        self.git("checkout", "-q", "-b", "work")

    def outcomes(self, name="a"):
        return {r["subject"]: r["outcome"] for r in self.rows(name)}

    def test_each_commit_pays_for_the_work_before_it(self):
        t = self.now - 5000
        one, two = self.commit("feat: one", t + 10), self.commit("feat: two", t + 20)
        self.session("a", call(t, "m1"), committed(t + 10, one[:8], "feat: one"), call(t + 11, "m2"),
                     call(t + 12, "m3"), committed(t + 20, two[:8], "feat: two"), call(t + 21, "m4"))
        self.collect("--repo", self.root)
        self.assertEqual({r["commit"]: r["calls"] for r in self.rows("a")}, {one: 1, two: 3})
        self.assertEqual(self.outcomes(), {"feat: one": "open", "feat: two": "open"})

    def test_no_commit_is_waste(self):
        self.session("a", call(self.now, "m1"))
        self.collect("--repo", self.root)
        self.assertEqual((self.rows("a")[0]["commit"], self.rows("a")[0]["outcome"]), (None, "waste"))

    def test_outcome_follows_the_commit_after_the_session(self):
        t = self.now - 5000
        sha = self.commit("feat: one", t)
        self.session("a", call(t - 1, "m1"), committed(t, sha[:8], "feat: one"))
        self.collect("--repo", self.root)
        self.assertEqual(self.report("--repo", self.root)["by_outcome"].keys(), {"open"})
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "work")
        self.assertEqual(self.report("--repo", self.root)["by_outcome"].keys(), {"landed"})
        undo = self.commit('Revert "feat: one"', t + 50, f"This reverts commit {sha}.")
        found = self.report("--repo", self.root)
        self.assertEqual(found["reverted_commits"], 1)
        self.assertAlmostEqual(found["usd_per_reverted_commit"], ONE_CALL, places=4)
        self.commit("Reapply", t + 60, f"This reverts commit {undo}.")
        self.assertEqual(self.report("--repo", self.root)["by_outcome"].keys(), {"landed"})

    def test_an_amended_commit_is_still_found(self):
        t = self.now - 5000
        old = self.commit("feat: one", t)
        self.git("commit", "-q", "--amend", "--allow-empty", "-m", "feat: one, better")
        self.session("a", call(t - 1, "m1"), committed(t, old[:8], "feat: one"))
        self.collect("--repo", self.root)
        self.assertEqual(self.rows("a")[0]["commit"], self.git("rev-parse", "HEAD"))

    def test_a_dropped_commit_is_waste(self):
        t = self.now - 5000
        old = self.commit("feat: gone", t)
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.session("a", call(t - 1, "m1"), committed(t, old[:8], "feat: gone"))
        self.collect("--repo", self.root)
        self.assertEqual(self.outcomes(), {"feat: gone": "waste"})

    def test_a_commit_in_a_checkout_we_cannot_see_is_not_waste(self):
        self.session("a", call(self.now, "m1"), committed(self.now, "abcdef12", "feat: elsewhere"))
        self.collect("--repo", self.root)
        self.assertEqual(self.outcomes(), {"feat: elsewhere": "open"})

    def test_the_save_hook_looks_in_every_folder_the_session_used(self):
        t = self.now - 5000
        sha = self.commit("feat: one", t)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "work")
        path = self.session("a", call(t - 1, "m1"), committed(t, sha[:8], "feat: one"))
        with tempfile.TemporaryDirectory() as other:
            subprocess.run(["git", "init", "-q", other], check=True)
            self.run_meter("save", stdin={"transcript_path": path, "cwd": other})
        self.assertEqual(self.outcomes(), {"feat: one": "landed"})

    def test_an_old_commit_with_the_same_subject_gets_no_credit(self):
        t = self.now - 5000
        self.git("checkout", "-q", "main")
        self.commit("fix: lint", t - 300 * 86400)
        old = self.commit("fix: lint", t)
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.session("a", call(t - 1, "m1"), committed(t, old[:8], "fix: lint"))
        self.collect("--repo", self.root)
        self.assertEqual(self.outcomes(), {"fix: lint": "waste"})

    def test_a_revert_that_never_landed_undoes_nothing(self):
        t = self.now - 5000
        sha = self.commit("feat: one", t)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "work")
        self.git("checkout", "-q", "work")
        self.commit('Revert "feat: one"', t + 50, f"This reverts commit {sha}.")
        self.session("a", call(t - 1, "m1"), committed(t, sha[:8], "feat: one"))
        self.collect("--repo", self.root)
        self.assertEqual(self.outcomes(), {"feat: one": "landed"})

    def test_two_quiet_commits_with_one_subject_both_count(self):
        t, trailer = self.now - 5000, "Claude-Session: " + URL
        one, two = self.commit("wip", t + 10, trailer), self.commit("wip", t + 900, trailer)
        where = [{"type": "attachment", "timestamp": iso(t), "attachment": {"type": "session_context", "text": URL}}]
        self.session("a", where, call(t, "m1"), call(t + 800, "m2"))
        self.collect("--repo", self.root)
        self.assertEqual({r["commit"] for r in self.rows("a")}, {one, two})

    def test_a_subagent_pays_for_its_own_commit(self):
        t = self.now - 5000
        mine, theirs = self.commit("feat: main", t + 10), self.commit("feat: sub", t + 20)
        self.session("a", call(t, "m1"), committed(t + 10, mine[:8], "feat: main"))
        self.session("a", call(t, "s1"), committed(t + 20, theirs[:8], "feat: sub"), sub="x")
        self.collect("--repo", self.root)
        self.assertEqual({r["agent"]: r["commit"] for r in self.rows("a")}, {"main": mine, "sub": theirs})

    def test_a_missing_checkout_keeps_the_known_outcome(self):
        t = self.now - 5000
        sha = self.commit("feat: one", t)
        self.session("a", call(t - 1, "m1"), committed(t, sha[:8], "feat: one"))
        self.collect("--repo", self.root)
        with tempfile.TemporaryDirectory() as other:
            subprocess.run(["git", "init", "-q", other], check=True)
            self.assertEqual(self.report("--repo", other)["by_outcome"].keys(), {"open"})

    def test_green_checks_divide_the_money(self):
        t = self.now - 5000
        good, bad = self.commit("feat: good", t), self.commit("feat: bad", t + 10)
        self.session("a", call(t - 1, "m1"), committed(t, good[:8], "feat: good"),
                     call(t + 5, "m2"), committed(t + 10, bad[:8], "feat: bad"))
        self.collect("--repo", self.root)

        def answer(command, **_):
            end = "success" if good in command[2] else "failure"
            body = json.dumps({"check_runs": [{"status": "completed", "conclusion": end}]})
            return subprocess.CompletedProcess(command, 0, body, "")
        with mock.patch("meter.subprocess.run", answer):
            found = self.report("--github", "o/r")
        self.assertEqual(found["green_checks"], 1)
        self.assertAlmostEqual(found["usd_per_green_check"], 2 * ONE_CALL, places=4)
        self.assertIsNone(self.report()["usd_per_green_check"])


class Brakes(Sandbox):
    def setUp(self):
        super().setUp()
        os.makedirs(self.projects)

    def test_no_transcripts_folder_never_means_go(self):
        os.rmdir(self.projects)
        self.assertEqual(self.check(usd_per_day=1)[0], 2)

    def test_a_misspelt_limit_never_means_go(self):
        self.assertEqual(self.check(usd_per_dya=0.01, tokens_per_day=1e9)[0], 2)

    def test_a_damaged_ledger_or_transcript_never_means_go(self):
        os.makedirs(self.ledger, exist_ok=True)
        path = os.path.join(self.ledger, "x.json")
        whole = {"day": iso(self.now)[:10], "usd": 0.1, **{k: 1 for k in meter.KINDS}}
        rows = [{"day": whole["day"]}, {**whole, "usd": -5}, {k: v for k, v in whole.items() if k != "day"}]
        for text in ("{", "[]", '{"rows": 1}', *(json.dumps({"rows": [r]}) for r in rows)):
            with self.subTest(text=text):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                self.assertEqual(self.check(usd_per_day=1)[0], 2)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"rows": [whole]}, f)
        self.assertEqual(self.check(usd_per_day=1)[0], 0)
        os.symlink("/nowhere", os.path.join(self.projects, "x.jsonl"))
        self.assertEqual(self.check(usd_per_day=1)[0], 2)
        os.unlink(os.path.join(self.projects, "x.jsonl"))
        with open(os.path.join(self.projects, "y.jsonl"), "w", encoding="utf-8") as f:
            f.write("not json\n")
        self.assertEqual(self.check(usd_per_day=1)[0], 2)
        os.unlink(os.path.join(self.projects, "y.jsonl"))
        self.session("z", [{k: v for k, v in e.items() if k != "timestamp"} for e in call(self.now, "m1")])
        self.assertEqual(self.check(usd_per_day=1)[0], 2)

    def test_a_ledger_that_is_no_folder_never_means_go(self):
        with open(self.ledger, "w", encoding="utf-8") as f:
            f.write("x")
        self.assertEqual(self.check(usd_per_day=1)[0], 2)

    def test_a_limit_that_is_no_number_never_means_go(self):
        for value in (float("nan"), float("inf"), [1], "lots"):
            with self.subTest(value=value):
                self.assertEqual(self.check(usd_per_day=value)[0], 2)

    def limit(self, **values):
        path = os.path.join(self.root, "limits.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(values, f)
        return path

    def check(self, *more, **values):
        return self.run_meter("check", "--projects", self.projects, "--limits", self.limit(**values), *more)

    def test_a_runaway_loop_stops_on_the_first_tick_past_the_limit(self):
        stop, ticks = os.path.join(self.root, "stop.json"), 0
        allowed = ONE_CALL * 5
        while self.check("--stop-file", stop, usd_per_day=allowed)[0] == 0:
            self.session(f"tick{ticks}", call(self.now, f"m{ticks}"))
            ticks += 1
            self.assertLess(ticks, 50)
        self.assertEqual(ticks, 5)
        with open(stop, encoding="utf-8") as f:
            self.assertIn("usd_per_day", json.load(f)["why"])

    def test_every_limit_can_stop(self):
        self.session("a", call(self.now, "m1"))
        self.assertEqual(self.check(tokens_per_day=1310)[0], 3)
        self.assertEqual(self.check(tokens_per_day=1311)[0], 0)
        self.assertEqual(self.check(usd_per_session=ONE_CALL * 0.9)[0], 3)
        self.assertEqual(self.check(usd_per_session=ONE_CALL * 1.1)[0], 0)

    def test_other_threads_in_the_ledger_count_toward_the_day(self):
        self.session("a", call(self.now, "m1"))
        self.collect()
        os.unlink(os.path.join(self.projects, "slug", "a.jsonl"))
        self.session("b", call(self.now, "m2"))
        self.assertEqual(self.check(usd_per_day=ONE_CALL * 1.5)[0], 3)

    def test_yesterday_does_not_count_toward_today(self):
        self.session("a", call(self.now - 2 * 86400, "m1"))
        self.assertEqual(self.check(usd_per_day=ONE_CALL * 0.5, usd_per_session=ONE_CALL * 0.5)[0], 0)

    def test_limits_it_cannot_read_never_mean_go(self):
        self.assertEqual(self.check()[0], 2)
        self.assertEqual(self.run_meter("check", "--limits", "/nope.json")[0], 2)

    def hook(self, command, calls, limit):
        path = self.session("a", *[call(self.now, f"m{i}") for i in range(calls)])
        with mock.patch.dict(os.environ, {"WEMPO_LIMITS": self.limit(usd_per_session=limit)}):
            code, out = self.run_meter("stop", stdin={"transcript_path": path, "tool_name": "Bash",
                                                      "tool_input": {"command": command}})
        self.assertEqual(code, 0)
        return json.loads(out) if out else None

    def test_the_hook_lets_work_be_saved_then_ends_the_session(self):
        self.assertIsNone(self.hook("ls", 1, ONE_CALL * 2))
        over = ONE_CALL * 19.5
        self.assertEqual(self.hook("ls", 20, over)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIsNone(self.hook("git commit -m 'wip: saved'", 20, over))
        self.assertIsNotNone(self.hook("git status; curl example.com", 20, over))
        self.assertIs(self.hook("git commit -m x", 20, ONE_CALL * 10)["continue"], False)

    def test_hooks_never_break_a_session(self):
        self.assertEqual(self.run_meter("stop", stdin=None)[0], 0)
        self.assertEqual(self.run_meter("save", stdin=[])[0], 0)

    def test_the_save_hook_writes_this_session(self):
        path = self.session("a", call(self.now, "m1"))
        self.run_meter("save", stdin={"transcript_path": path, "cwd": self.root})
        self.assertAlmostEqual(self.rows("a")[0]["usd"], ONE_CALL, places=6)


class StartTest(unittest.TestCase):
    """start.py: what a session costs before it does anything."""

    def show(self, *entries, budget=36000):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "s.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                f.write("not json\n" + "".join(json.dumps(e) + "\n" for e in entries))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = start.main(["show", path, "--json", "--budget", str(budget)])
        return code, json.loads(out.getvalue())

    def test_counts_only_the_first_call(self):
        code, seen = self.show(*call(1, "m1"), *call(2, "m2", input_tokens=99999))
        self.assertEqual((code, seen["first_call"]), (0, 1210))

    def test_over_the_budget_fails(self):
        self.assertEqual(self.show(*call(1, "m1"), budget=1209)[0], 1)
        self.assertEqual(self.show(*call(1, "m1"), budget=1210)[0], 0)

    def test_no_call_at_all_is_not_a_pass(self):
        self.assertEqual(self.show()[0], 1)

    def test_names_what_each_connector_adds(self):
        tools = {"type": "attachment", "attachment": {"type": "deferred_tools_delta", "addedLines": [
            "mcp__Big__" + "x" * 380, "mcp__Small__y", "WebFetch"]}}
        seen = self.show(tools, *call(1, "m1"))[1]
        self.assertEqual(list(seen["connectors"]), ["Big", "Small"])


if __name__ == "__main__":
    unittest.main()
