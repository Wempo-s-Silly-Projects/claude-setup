# The meter

What our agents cost, which commit it bought, and a stop that works. Python's
standard library only.

| Command | What it does |
|---|---|
| `meter.py save` | Stop and SessionEnd hook: writes this session's cost to the ledger. |
| `meter.py collect --projects DIR --repo DIR` | Reads every transcript under a folder into the ledger. |
| `meter.py report [--day YYYY-MM-DD] [--github OWNER/REPO]` | The day: dollars per commit, per green check, per reverted commit, and what bought nothing. Green checks need `--github`. |
| `meter.py check --limits FILE [--stop-file FILE]` | For a loop runner: exit 0 = go on, 3 = stop, 2 = can't tell, which also means stop. Run it before every tick. |
| `meter.py stop` | PreToolUse hook, only when `WEMPO_LIMITS` names a limits file: stops a session that is over by more than 10%. |
| `start.py run --in DIR` | Starts one session and measures what it loads before doing anything. Exits 1 over the budget. |

## Limits

`loop-limits.json`; any mix of `usd_per_day`, `tokens_per_day` and
`usd_per_session`. Tokens count every kind, cached ones too, and cached ones
are most of them, so dollars are the steadier limit.

## Where the ledger lives

One small JSON file per session, in the first of these that exists:
`$WEMPO_LEDGER_DIR`, `/mnt/project-files/agent-ledger/` (project threads: it
outlives the container), `~/.claude/agent-ledger/`. A row holds counts,
dollars, the session's title, branch and commit ids, never prompts or answers.

## How spend finds its commit

A call belongs to the next commit made after it, and what follows the last
commit belongs to that one. A subagent is matched to its own commits first.
Quiet commits are found by their `Claude-Session:` trailer. A session with no
commit is waste. A commit in a checkout the meter can't see counts as open.

## Good to know

- One API call is several lines in a transcript, all with the same usage. They
  are counted once, by message id.
- Prices are Anthropic's list prices (`prices.py`, with the date). On a
  subscription they show relative cost, not a bill. An unknown model is
  priced like the newest one in its family.

Tests: `python3 meter/test_meter.py`.
