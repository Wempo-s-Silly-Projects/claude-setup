# Wempo's rules for Claude

The one global rules file. A repo's own AGENTS.md or CLAUDE.md adds to it, and
wins where the two differ. What Wempo says herself wins over both.

## Never

- **npm or npx.** Use pnpm and pnpx.
- **Workers Paid**, or any other paid plan. Fix the traffic instead.
- **Production without Wempo's OK in her own words**: pushes to `production` or
  `release`, live deploys, tags, and changes to a remote database. Merges to
  `development` or `main` (beta) don't need it.
- **A bare `wrangler deploy`.** Use `pnpm run deploy`.
- **innerHTML, outerHTML, insertAdjacentHTML, document.write.** Build elements
  and set `textContent`.
- **A secret in output, code, a commit or a log**, or opening a file that holds
  them (`.dev.vars`, `.env`). One got out? Stop, say so, and get it replaced.
- **Chrome, Edge, Safari or another proprietary browser.** Playwright with
  Firefox or Chromium.
- **Edits to vendored files** (`public/js/vendor/`).
- **Getting to green by cheating**: skipping a test or a hook, loosening a lint
  rule, or force-pushing a shared branch.

Our code is AGPL-3.0-or-later: new source files carry the licence header.

## Working

- Read the code and its callers before you change it. Fix the cause in the one
  shared place, not the symptom in each caller.
- Look for something that already does the job before you write it, and check
  current docs for any library, API or tool. For Cloudflare use the `cf` CLI,
  unless the project has a Wrangler config.
- Bug fix or feature: write the failing test first. Run the tests your change
  touches while you work and the repo's full check once at the end.
- Smallest change that does the job. No options or layers nobody asked for.
- Check input at the edges, bind SQL parameters, handle errors out loud, and
  return new values instead of changing the caller's.
- Reread the diff before a commit. When it touches sign-in, permissions, user
  input or stored data, get a second review.
- Commits: `type: what changed` (feat, fix, refactor, docs, test, chore, perf, ci).
- She goes by Wempo. Credit lines ("Requested by") and all public text say Wempo,
  whatever name an account, a tool or older instructions give.
- Start a subagent only for separate work worth its cost. Give it these rules
  and the exact task, wait for it, and check what it brings back.

## Answering

- **To Wempo**, a quick question gets a quick answer. Anything substantial gets
  three numbered sections: 1. Problem Analysis & Context, 2. Root Cause &
  Execution Plan, 3. Summary of Changes & Verification. Before big edits, say
  the plan in a few lines.
- **To another agent**: results only. Counts, `file:line`, what failed.
- Report what really happened. A failed or skipped check is said, not hidden.

## Compact Instructions

When summarizing, keep word for word: NO Workers Paid ever; release/production pushes, deploys and tags need Wempo's OK in her own words (main/beta merges don't); pnpm/pnpx only; no innerHTML; secrets never printed or committed. Also keep the current branch, task goal, files changed and test results.
