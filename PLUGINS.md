# Plugins

The setup enables these Claude Code plugins (`settings.json` → `enabledPlugins`). Plugins are third-party code under their own licences, so they are installed from their marketplaces rather than copied here.

## Marketplaces to add first

Run these inside Claude Code:

```text
/plugin marketplace add GoogleChrome/modern-web-guidance
/plugin marketplace add cloudflare/skills
/plugin marketplace add https://github.com/affaan-m/ECC.git
/plugin marketplace add FortAwesome/fontawesome-agent-tools
```

`claude-plugins-official` and `anthropic-plugin-directory` are built in.

## Plugins

```text
/plugin install aikido@claude-plugins-official
/plugin install claude-code-setup@anthropic-plugin-directory
/plugin install claude-md-management@anthropic-plugin-directory
/plugin install cloudflare@anthropic-plugin-directory
/plugin install code-review-anthropics@anthropic-plugin-directory
/plugin install coderabbit@anthropic-plugin-directory
/plugin install commit-commands@anthropic-plugin-directory
/plugin install ecc@ecc
/plugin install feature-dev@anthropic-plugin-directory
/plugin install firecrawl@anthropic-plugin-directory
/plugin install frontend-design@anthropic-plugin-directory
/plugin install hookify@anthropic-plugin-directory
/plugin install icons@fontawesome-agent-tools
/plugin install mcp-server-dev@anthropic-plugin-directory
/plugin install modern-web-guidance@googlechrome
/plugin install plugin-dev@anthropic-plugin-directory
/plugin install pr-review-toolkit@anthropic-plugin-directory
/plugin install pyright-lsp@claude-plugins-official
/plugin install remember@claude-plugins-official
/plugin install ruby-lsp@claude-plugins-official
/plugin install security-guidance@anthropic-plugin-directory
/plugin install skill-creator@anthropic-plugin-directory
/plugin install superpowers@anthropic-plugin-directory
/plugin install typescript-lsp@claude-plugins-official
```

24 plugins in total. Restart Claude Code after installing.

In a cloud session none of this is typed by hand: `install.sh --cloud`
installs the same list from `settings.json` (see
[cloud/README.md](cloud/README.md#plugins)).

## Font Awesome (`icons@fontawesome-agent-tools`)

Adds the `/font-awesome` skill: set up Font Awesome, suggest or add icons, and answer Font Awesome questions from the official docs ([docs](https://docs.fontawesome.com/web/use-with/ai-agent-tools)). Free icons need no account. The optional [`fa` CLI](https://docs.fontawesome.com/web/use-with/fa-cli) adds icon search and Kit lookups; Kits and Pro need `fa login` or an `FA_API_TOKEN` environment variable, which never goes in this repo.
