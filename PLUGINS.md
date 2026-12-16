# Plugins

The setup enables these Claude Code plugins (`settings.json` → `enabledPlugins`). Plugins are third-party code under their own licences, so they are installed from their marketplaces rather than copied here.

## Marketplaces to add first

Run these inside Claude Code:

```text
/plugin marketplace add GoogleChrome/modern-web-guidance
/plugin marketplace add cloudflare/skills
/plugin marketplace add https://github.com/affaan-m/ECC.git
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

23 plugins in total. Restart Claude Code after installing.

In a cloud session none of this is typed by hand: `install.sh --cloud`
installs the same list from `settings.json` (see
[cloud/README.md](cloud/README.md#plugins)).
