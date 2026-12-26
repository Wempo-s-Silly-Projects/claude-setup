# Plugins

The setup enables these Claude Code plugins (`settings.json` → `enabledPlugins`). Plugins are third-party code under their own licences, so they are installed from their marketplaces rather than copied here.

## Marketplace to add first

Run this inside Claude Code:

```text
/plugin marketplace add GoogleChrome/modern-web-guidance
```

`claude-plugins-official` and `anthropic-plugin-directory` are built in.

## Plugins

```text
/plugin install cloudflare@anthropic-plugin-directory
/plugin install frontend-design@anthropic-plugin-directory
/plugin install hookify@anthropic-plugin-directory
/plugin install modern-web-guidance@googlechrome
/plugin install pyright-lsp@claude-plugins-official
/plugin install ruby-lsp@claude-plugins-official
/plugin install security-guidance@anthropic-plugin-directory
/plugin install superpowers@anthropic-plugin-directory
/plugin install typescript-lsp@claude-plugins-official
```

9 plugins in total. Restart Claude Code after installing.

In a cloud session none of this is typed by hand: `install.sh --cloud`
installs the same list from `settings.json` (see
[cloud/README.md](cloud/README.md#plugins)), minus the three `*-lsp`
plugins: cloud sessions never start plugin language servers, so they would
only cost install time.

## Language servers (the `*-lsp` plugins)

On your own machine each LSP plugin needs its language server binary on
`PATH`, or `/plugin` shows `Executable not found in $PATH` on its Errors tab:

```sh
pnpm add -g typescript-language-server typescript   # typescript-lsp
pnpm add -g pyright                                  # pyright-lsp
gem install ruby-lsp                                 # ruby-lsp
```

## Account plugins are off in Claude Code

`settings.json` sets `syncClaudeAiPlugins: false`, so the plugins switched on
for your claude.ai account (legal, sales, finance, social media…) stop loading
in Claude Code sessions. Measured with `claude plugin details` on 2026-12-16
they added about 80k tokens of skill descriptions to every session. They still
work in claude.ai chats. To bring them back, set it to `true`.

## Why so few

Every plugin puts its skill and agent descriptions into every session, used or
not. On 2026-12-26 a session in the forum's folder, with no account connectors,
started at 69,276 tokens with 24 plugins and the ECC rule files, and at 33,601
with these 9 and one rules file. Claude Code itself is about 31,000 of that.

The long list also got cut short: Claude Code shortens skill descriptions when
there are too many, so the forum's own skills were the ones hard to find.

Dropped, and what covers the job now:

| Plugin | Covered by |
|---|---|
| ecc (69 agents, about 280 skills, rule files) | `CLAUDE.md`, `hooks/guard.py`, the forum's own skills, superpowers |
| code-review-anthropics, pr-review-toolkit, coderabbit, feature-dev | the built-in `/code-review`, `/simplify` and `/security-review` |
| aikido | `skills/security-audit/`, security-guidance and the repos' code scanning |
| commit-commands, claude-md-management, claude-code-setup, remember | built into Claude Code, or project memory |
| skill-creator, plugin-dev, mcp-server-dev, firecrawl, icons | rarely used for forum work; install one for the day you need it |

`cloud/install-plugins.py` (`RETIRED`) removes them where an older run of the
installer put them. To see what one costs, run `claude plugin details <name>`;
to check a whole session, run `python3 meter/start.py run --in <folder>`.
