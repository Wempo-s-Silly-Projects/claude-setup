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
| `settings.json` | Settings: the output style, sandbox on, the plugin list and marketplaces, and three style hooks (a pre-tool reminder, a stop-length check, a per-prompt reminder). |
| `rules/ecc/` | Coding, testing, git, security and agent rules from [ECC](https://github.com/affaan-m/ECC) (MIT, see `rules/ecc/LICENSE-ECC-MIT`). |
| `PLUGINS.md` | The 51 plugins this setup enables and the commands to install them. |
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
It runs `bash install.sh --cloud`, which installs everything, the 51 plugins
and all of ECC included, except the parts a cloud container manages itself
(sandbox, terminal look).
[cloud/README.md](cloud/README.md) has the steps and the details.

## Not included, on purpose

- Session transcripts, project memory (`~/.claude/projects/`), history, logs
  and caches: personal data.
- Installed plugin code (`~/.claude/plugins/`): third-party code; install it
  from the marketplaces instead (see PLUGINS.md).
- Anthropic's synced claude.ai skills and third-party skills with unclear
  licences: install them from their sources.
- Machine-specific hooks (terminal integrations, desktop notifications) and
  auto-mode notes about the original machine.

## Licence

Everything here is AGPL-3.0-or-later (see `LICENSE`), except `rules/ecc/`,
which is MIT (ECC by Affaan Mustafa).
