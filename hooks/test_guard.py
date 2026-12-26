#!/usr/bin/env python3
"""Runs every case in guard-cases.json through guard.py and checks its decision.

Usage: python3 hooks/test_guard.py   (exit 1 on any mismatch; CI runs it)
Each case is [expected, hook_input]: "deny" means guard.py must print a
PreToolUse deny decision, "allow" means it must print nothing.

A "cwd" in capitals names a throwaway folder that build_fixtures() makes, such
as HERE (its package.json has a deploy script) or PROD (a repo on the
production branch). {{GITHUB}} becomes a made-up key: the JSON never holds
anything shaped like a real one, so secret scanners stay quiet.
"""
import json
import pathlib
import statistics
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
GUARD = HERE / "guard.py"
FAKE_KEYS = {
    "GITHUB": "ghp" + "_" + "a1B2c3D4e5F6" * 3,
    "ANTHROPIC": "sk-" + "ant-api03-" + "a1B2c3D4e5" * 4,
    "AWS": "AKI" + "A" + "Q3EGRTY7UIOP2KLM",
    "CLOUDFLARE": "CLOUDFLARE_API_TOKEN=" + "a1B2c3D4e5" * 4,
    "PEM": "-----BEGIN " + "PRIVATE KEY-----\n" + "MIIEvQIBADANBgkq" * 4,
}


def git(folder, *args):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "-C", str(folder), *who, *args], check=True, capture_output=True)


def make_repo(root, name, branch="claude/x"):
    folder = root / name.lower()
    folder.mkdir()
    git(folder, "init", "-q", "-b", branch)
    (folder / "a.txt").write_text("hello\n")
    git(folder, "add", "a.txt")
    git(folder, "commit", "-qm", "first")
    return folder


def build_fixtures(root):
    """Makes the folders the cases name in "cwd" and returns {name: path}."""
    folders = {name: make_repo(root, name) for name in ("WORK", "CLEAN", "STAGED", "UNADDED", "MODIFIED")}
    folders["PROD"] = make_repo(root, "PROD", "production")
    for name, key in FAKE_KEYS.items():
        folders["STAGED_" + name] = make_repo(root, "STAGED_" + name)
        (folders["STAGED_" + name] / "key.txt").write_text(key + "\n")
        git(folders["STAGED_" + name], "add", "key.txt")
    (folders["STAGED"] / "key.txt").write_text(FAKE_KEYS["GITHUB"] + "\n")
    git(folders["STAGED"], "add", "key.txt")
    (folders["UNADDED"] / "key.txt").write_text(FAKE_KEYS["GITHUB"] + "\n")
    (folders["MODIFIED"] / "a.txt").write_text(FAKE_KEYS["GITHUB"] + "\n")
    (folders["CLEAN"] / "b.txt").write_text("-----BEGIN " + "PRIVATE KEY----- is only a header\n")
    for name, scripts in (("HERE", {"deploy": "wrangler deploy"}), ("NODEPLOY", {})):
        folders[name] = root / name.lower()
        folders[name].mkdir()
        (folders[name] / "package.json").write_text(json.dumps({"scripts": scripts}))
    folders["FORUM"] = root / "wempos-forum"
    folders["FORUM"].mkdir()
    folders["LINT"] = root / "lint"
    folders["LINT"].mkdir()
    (folders["LINT"] / "eslint.config.js").write_text("export default [];\n")
    return folders


def payload_for(hook_input, folders):
    if isinstance(hook_input, dict) and hook_input.get("cwd") in folders:
        hook_input = {**hook_input, "cwd": str(folders[hook_input["cwd"]])}
    payload = hook_input if isinstance(hook_input, str) else json.dumps(hook_input)
    for name, key in FAKE_KEYS.items():
        payload = payload.replace("{{" + name + "}}", key)
    return payload


def decision(payload):
    """Returns (decision, reason, seconds) for one hook call."""
    start = time.perf_counter()
    try:
        run = subprocess.run(
            [sys.executable, "-I", str(GUARD)],
            input=payload, capture_output=True, text=True, timeout=10, check=False,
        )
    except subprocess.TimeoutExpired:
        return "crash", "no answer in 10 s", 10.0
    took = time.perf_counter() - start
    if run.returncode != 0 or run.stderr:
        return "crash", run.stderr, took
    if not run.stdout.strip():
        return "allow", "", took
    out = json.loads(run.stdout)["hookSpecificOutput"]
    return out["permissionDecision"], out["permissionDecisionReason"], took


def hostile_commands():
    """Input that sends a careless regex into a backtracking spin."""
    many = 20_000
    return [
        "sed -i 's/" + "\\a" * many + "' src/a.ts",
        "sed -i 's/x/" + "\\a" * many + "' src/a.ts",
        "git push -" + "f" * many * 3 + "! origin",
        "bash -" + "c" * many * 3 + "! x",
        "wrangler d1 execute db --remote --command '" + "/*" * many + "'",
        "wrangler d1 execute db --remote --command \"" + "'" * (many + 1) + "\"",
        "cat > wrangler.toml <<'EOF'\n" + "\n" * many * 3 + "x\nEOF",
        "curl -d '" + "/subscriptions POST " * many + "' https://example.com",
        "gh api -f 'body=" + "/refs/tags/a" * many + " x'",
        "python3 - <<'EOF'\n" + "read" * many * 3 + "\nEOF",
        "python3 - <<'EOF'\n" + "run([" * many + "\nEOF",
        "python3 - <<'EOF'\n" + "run(x) " * many + "\nEOF",
        "python3 - <<'EOF'\n" + "'\"" * many + "\nEOF",
        "eval " * 9 + "wrangler " * many,
        "echo " + "$((" * many,
        "echo " + "${" * many,
        "echo " + '"$(' * many,
        "git commit -m $'" + "\\a" * many,
        "echo `" + "\\a" * many,
        "cat .e" + "*a" * many,
        "cat .e" + "*a" * 29,
        "sed 's/=.*" + "/g" * many + "!' .env",
        "curl -" + "s" * many * 3 + "! https://example.com",
        "cat > a.js <<'EOF'\nchannel: 'chrome'\n" + "/* " * many + "\n" + " " * many + "\nEOF",
        "cat > a.js <<'EOF'\n" + "['innerHTML'] " * many + "[" + " " * many + "\nEOF",
    ]


def check_speed(limit=1.0):
    slow = 0
    for command in hostile_commands():
        got, reason, took = decision(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))
        if got == "crash" or took > limit:
            slow += 1
            print(f"hostile input: {got} after {took:.1f} s: {command[:60]!r} {reason[-80:]}")
    return slow


def check(cases, folders):
    failures, times = 0, []
    for number, (expected, hook_input) in enumerate(cases, 1):
        got, reason, took = decision(payload_for(hook_input, folders))
        times.append(took * 1000)
        if any(key in reason for key in FAKE_KEYS.values()):
            got = "leaked the key"
        if "WEMPO_" in reason:
            got = "told the model how to approve itself"
        if got != expected:
            failures += 1
            print(f"case {number}: expected {expected}, got {got}: {json.dumps(hook_input)[:160]} {reason[:80]}")
    return failures, times


def main():
    cases = json.loads((HERE / "guard-cases.json").read_text())
    with tempfile.TemporaryDirectory() as root:
        folders = build_fixtures(pathlib.Path(root))
        cases += [
            ["deny", {"tool_name": "Bash", "cwd": "STAGED_" + name, "tool_input": {"command": "git commit -m x"}}]
            for name in FAKE_KEYS
        ]
        failures, times = check(cases, folders)
    print(f"{len(cases) - failures}/{len(cases)} guard cases pass")
    slow = check_speed()
    print(f"{len(hostile_commands()) - slow}/{len(hostile_commands())} hostile inputs answered within 1 s")
    print(f"time per call: median {statistics.median(times):.0f} ms, slowest {max(times):.0f} ms")
    return 1 if failures or slow else 0


if __name__ == "__main__":
    sys.exit(main())
