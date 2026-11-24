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
   marketplaces and install the plugins, then restart Claude Code.

Prefer to merge by hand? Copy only the pieces you want (for example just
`output-styles/glm-flash.md`) into `~/.claude/`.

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
