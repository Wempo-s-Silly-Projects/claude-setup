#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Prints Wempo's hard rules. Runs on PreCompact (the text steers the summary)
# and on SessionStart with the "compact" matcher (the text is added back to
# the fresh context), so a long session never loses them.
cat <<'RULES'
Compact instructions: keep these hard rules word for word in the summary.
- NO Workers Paid, ever. Fix traffic instead; never offer the upgrade.
- release/production pushes, deploys and tags need Wempo's OK in his own words. main (beta) merges don't.
- pnpm/pnpx only, never npm/npx. Deploy only with `pnpm run deploy`.
- No innerHTML/outerHTML/insertAdjacentHTML: build DOM with textContent.
- Secrets never printed or committed. Prod D1 writes only under the NAME-PRESENCE ritual.
- Free-software browsers only (Firefox, Chromium, WebKit); everything is AGPLv3.
- Call him Wempo. Also keep: current branch, task goal, files changed, tests run and their result.
RULES
exit 0
