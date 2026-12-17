# Skills

Skills that `install.sh` copies into `~/.claude/skills/` (a copy, not a link:
a skill that changes in the middle of an audit mixes two versions).

| Skill | Source | Licence |
|---|---|---|
| `security-audit/` | [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill), `skills/security-audit/` at commit `0f8d276b99c3d6ad50bd37c919d8ee76f92c5ba9` (2026-12-16), copied unchanged | MIT, Cloudflare, Inc. (`security-audit/LICENSE-CLOUDFLARE-MIT`) |

## security-audit

Cloudflare's security audit skill. Ask Claude Code, from outside the repo you
want checked:

- `security audit <path>`: the full audit (one read-only reviewer per unit of
  about 12 files, a second check of every finding, cross-unit passes). It runs
  `advise.cjs` first and asks before it starts agents. Costly: about 120 agents
  for the forum. Run it rarely (before a big release).
- `security review of this branch against main`: the cheap diff review, one
  agent, one pass over the change. Give it the baseline of the last full audit
  (`baseline.json`) so it does not report known findings again.

Audit reports and baselines list defects that may not be fixed yet: keep them
out of public repos and out of chats with other AI tools.

Update: clone the upstream repo, replace `security-audit/` with its
`skills/security-audit/` (keep `LICENSE-CLOUDFLARE-MIT`), and bump the commit
above.
