# Wempo's Claude Code setup

The Claude Code setup used to build [Wempo's Forum](https://github.com/Wempo-s-Silly-Projects/wempos-forum),
shared so contributors (and anyone else) can work the same way. Personal and
private data is stripped: no tokens, no session history, no memory, no
machine-specific paths.

## What's inside

| Path | What it is |
|---|---|
| `CLAUDE.md` | Global instructions: plan before acting, think through edge cases, narrate progress, and answer in a fixed three-part format (analysis, plan, summary). |
| `output-styles/glm-flash.md` | The **GLM-Flash** output style: a hypothesis before every tool batch, parallel exploration, and a structured `###` wrap-up. |
| `settings.json` | Settings: the output style, sandbox on, the plugin list and marketplaces, the three style hooks (a pre-tool reminder, a stop-length check, a per-prompt reminder), the hard-rule hooks below, and permission rules (routine git/pnpm/read commands run without asking; npm/npx are denied). |
| `hooks/guard.py` | PreToolUse guard that blocks, whatever Claude remembers: npm/npx, a push to `release` without `WEMPO_RELEASE_OK=1` (only after Wempo OKs that release), a bare `wrangler deploy` where the repo has a deploy script, Workers Paid / usage-model changes, the skip-permissions flag, and innerHTML/outerHTML/insertAdjacentHTML/document.write in code. Test cases: `hooks/guard-cases.json`. |
| `hooks/hard-rules.sh` | Prints the hard rules on PreCompact (steers the summary) and on SessionStart after a compaction (puts them back in context). |
| `rules/ecc/` | Coding, testing, git, security and agent rules from [ECC](https://github.com/affaan-m/ECC) (MIT, see `rules/ecc/LICENSE-ECC-MIT`). |
| `skills/security-audit/` | Cloudflare's [security audit skill](https://github.com/cloudflare/security-audit-skill) (MIT), copied to `~/.claude/skills/`: a full codebase audit and a cheap per-change diff review. See [skills/README.md](skills/README.md). |
| `PLUGINS.md` | The 24 plugins this setup enables, the commands to install them, the LSP binaries they need, and what each costs in context. Account plugins from claude.ai are switched off in Claude Code (`syncClaudeAiPlugins: false`, ~80k tokens a session). |
| `.remember/` | Empty scaffold for the `remember` plugin's memory files (fill it yourself; nothing personal is included). |
| `install.sh` | Backs up your current `~/.claude` files, then copies this setup in. |
| `cloud/` | Makes the setup work in Claude Code cloud sessions: a setup script for the cloud environment, the settings filter it uses and the plugin installer. See [cloud/README.md](cloud/README.md). |
| `chat/` | A cut-down version for normal claude.ai chats, which have no hooks, plugins or output styles. See [chat/README.md](chat/README.md). |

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
`output-styles/glm-flash.md`) into `~/.claude/`.

## Cloud sessions

Cloud sessions (claude.ai/code, the mobile app, `claude --cloud`, Claude
project threads) start in a fresh container and never see your `~/.claude`.
To get this setup there, paste [`cloud/setup-script.sh`](cloud/setup-script.sh)
into your cloud environment's **Setup script** box and start a new session.
It runs `bash install.sh --cloud`, which installs everything, the 24 plugins
and all of ECC included, except the parts a cloud container manages itself
(sandbox, terminal look).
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

Everything here is AGPL-3.0-or-later (see `LICENSE`), except `rules/ecc/`,
which is MIT (ECC by Affaan Mustafa), and `skills/security-audit/`, which is
MIT (Cloudflare, Inc.).
