# Wempo's Claude Code setup

The Claude Code setup used to build [Wempo's Forum](https://github.com/Wempo-s-Silly-Projects/wempos-forum),
shared so contributors (and anyone else) can work the same way. Personal and
private data is stripped: no tokens, no session history, no memory, no
machine-specific paths.

## What's inside

| Path | What it is |
|---|---|
| `CLAUDE.md` | The one global rules file: what never to do, how to work, how to answer. Under 3 KB, because every session reads it. |
| `settings.json` | Settings: sandbox on, the plugin list, the hooks below, and permission rules (routine git/pnpm/read commands run without asking; npm/npx are denied). |
| `hooks/guard.py` | PreToolUse guard that blocks, whatever Claude remembers: npm/npx, a push to `production` or `release`, a live deploy, a tag or a rollback without `WEMPO_RELEASE_OK=1` (only after Wempo OKs that release), a bare `wrangler deploy` where the repo has a deploy script, remote database changes, paid Cloudflare plans, reading secret files, the skip-permissions flag, and innerHTML/outerHTML/insertAdjacentHTML/document.write in code. Test cases: `hooks/guard-cases.json`. |
| `hooks/hard-rules.sh` | Prints the hard rules on PreCompact (steers the summary) and on SessionStart after a compaction (puts them back in context). |
| `meter/` | What sessions cost, per commit, with a stop that works. See [meter/README.md](meter/README.md). |
| `skills/security-audit/` | Cloudflare's [security audit skill](https://github.com/cloudflare/security-audit-skill) (MIT), copied to `~/.claude/skills/`: a full codebase audit and a cheap per-change diff review. See [skills/README.md](skills/README.md). |
| `PLUGINS.md` | The 9 plugins this setup enables, how to install them, the LSP binaries they need, and why the rest went. Account plugins from claude.ai are switched off in Claude Code (`syncClaudeAiPlugins: false`, ~80k tokens a session). |
| `install.sh` | Backs up your current `~/.claude` files, then copies this setup in. |
| `cloud/` | Makes the setup work in Claude Code cloud sessions: a setup script for the cloud environment, the settings filter it uses and the plugin installer. See [cloud/README.md](cloud/README.md). |
| `chat/` | A cut-down version for normal claude.ai chats, which have no hooks or plugins. See [chat/README.md](chat/README.md). |

## Install

1. Clone:

   ```bash
   git clone https://github.com/Wempo-s-Silly-Projects/claude-setup.git ~/claude-setup
   ```

2. Copy it into `~/.claude` (your existing files are backed up first to
   `~/.claude/backup-<date>/`):

   ```bash
   bash ~/claude-setup/install.sh
   ```

3. Inside Claude Code, run the commands in [PLUGINS.md](PLUGINS.md) to add the
   marketplaces and install the plugins, then restart Claude Code. Or let the
   installer do it: `bash ~/claude-setup/install.sh --plugins`.

Prefer to merge by hand? Copy only the pieces you want (for example just
`hooks/guard.py`) into `~/.claude/`.

## Cloud sessions

Cloud sessions (claude.ai/code, the mobile app, `claude --cloud`, Claude
project threads) start in a fresh container and never see your `~/.claude`.
To get this setup there, paste [`cloud/setup-script.sh`](cloud/setup-script.sh)
into your cloud environment's **Setup script** box and start a new session.
It runs `bash install.sh --cloud`, which installs everything except the parts a cloud container manages itself
(sandbox, terminal look, language servers).
[cloud/README.md](cloud/README.md) has the steps and the details.

## Not included, on purpose

- Session transcripts, project memory (`~/.claude/projects/`), history, logs
  and caches: personal data.
- Installed plugin code (`~/.claude/plugins/`): third-party code; install it
  from the marketplaces instead (see PLUGINS.md).
- Anthropic's synced claude.ai skills and third-party skills with unclear
  licences: install them from their sources. (`skills/` holds only skills
  with a clear, compatible licence.)
- Machine-specific hooks (terminal integrations, desktop notifications) and
  auto-mode notes about the original machine.

## Licence

Everything here is AGPL-3.0-or-later (see `LICENSE`), except
`skills/security-audit/`, which is MIT (Cloudflare, Inc.).
