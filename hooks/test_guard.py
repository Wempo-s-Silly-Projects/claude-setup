#!/usr/bin/env python3
"""Runs every case in guard-cases.json through guard.py and checks its decision.

Usage: python3 hooks/test_guard.py   (exit 1 on any mismatch; CI runs it)
Each case is [expected, hook_input]: "deny" means guard.py must print a
PreToolUse deny decision, "allow" means it must print nothing. A "cwd" of
"HERE" becomes a temp folder whose package.json has a deploy script, which
is what makes a bare wrangler deploy a violation.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
GUARD = HERE / "guard.py"


def decision(hook_input, here):
    if isinstance(hook_input, dict) and hook_input.get("cwd") == "HERE":
        hook_input = {**hook_input, "cwd": here}
    payload = hook_input if isinstance(hook_input, str) else json.dumps(hook_input)
    out = subprocess.run(
        [sys.executable, "-I", str(GUARD)],
        input=payload, capture_output=True, text=True, timeout=10, check=False,
    ).stdout.strip()
    if not out:
        return "allow"
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"]


def main():
    cases = json.loads((HERE / "guard-cases.json").read_text())
    failures = 0
    with tempfile.TemporaryDirectory() as here:
        pathlib.Path(here, "package.json").write_text('{"scripts": {"deploy": "wrangler deploy"}}')
        results = [decision(hook_input, here) for _, hook_input in cases]
    for number, ((expected, hook_input), got) in enumerate(zip(cases, results), 1):
        if got != expected:
            failures += 1
            print(f"case {number}: expected {expected}, got {got}: {json.dumps(hook_input)[:120]}")
    print(f"{len(cases) - failures}/{len(cases)} guard cases pass")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
