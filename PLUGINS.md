# Plugins

The setup enables these Claude Code plugins (`settings.json` → `enabledPlugins`). Plugins are third-party code under their own licences, so they are installed from their marketplaces rather than copied here.

## Marketplaces to add first

Run these inside Claude Code:

```text
/plugin marketplace add jeffallan/claude-skills
/plugin marketplace add google/skills
/plugin marketplace add GoogleChrome/modern-web-guidance
/plugin marketplace add cloudflare/skills
/plugin marketplace add https://github.com/affaan-m/ECC.git
```

`claude-plugins-official` and `anthropic-plugin-directory` are built in.

## Plugins

```text
/plugin install agent-sdk-dev@anthropic-plugin-directory
/plugin install aikido@claude-plugins-official
/plugin install amplitude@anthropic-plugin-directory
/plugin install browser-use@anthropic-plugin-directory
/plugin install canva@anthropic-plugin-directory
/plugin install clangd-lsp@claude-plugins-official
/plugin install claude-code-setup@anthropic-plugin-directory
/plugin install claude-md-management@anthropic-plugin-directory
/plugin install cloudflare@anthropic-plugin-directory
/plugin install code-modernization@anthropic-plugin-directory
/plugin install code-review-anthropics@anthropic-plugin-directory
/plugin install code-simplifier@anthropic-plugin-directory
/plugin install coderabbit@anthropic-plugin-directory
/plugin install commit-commands@anthropic-plugin-directory
/plugin install context7@anthropic-plugin-directory
/plugin install csharp-lsp@claude-plugins-official
/plugin install data-engineering@claude-plugins-official
/plugin install ecc@ecc
/plugin install exa-deep-research@anthropic-plugin-directory
/plugin install feature-dev@anthropic-plugin-directory
/plugin install figma@claude-plugins-official
/plugin install firecrawl@anthropic-plugin-directory
/plugin install frontend-design@anthropic-plugin-directory
/plugin install github@anthropic-plugin-directory
/plugin install hookify@anthropic-plugin-directory
/plugin install jdtls-lsp@claude-plugins-official
/plugin install knowledge-catalog@anthropic-plugin-directory
/plugin install kotlin-lsp@claude-plugins-official
/plugin install lua-lsp@claude-plugins-official
/plugin install mcp-server-dev@anthropic-plugin-directory
/plugin install mcp-tunnels@anthropic-plugin-directory
/plugin install microsoft-docs@anthropic-plugin-directory
/plugin install modern-web-guidance@googlechrome
/plugin install new-relic@anthropic-plugin-directory
/plugin install php-lsp@claude-plugins-official
/plugin install playground@anthropic-plugin-directory
/plugin install plugin-dev@anthropic-plugin-directory
/plugin install pr-review-toolkit@anthropic-plugin-directory
/plugin install project-artifact@anthropic-plugin-directory
/plugin install pyright-lsp@claude-plugins-official
/plugin install remember@claude-plugins-official
/plugin install ruby-lsp@claude-plugins-official
/plugin install security-guidance@anthropic-plugin-directory
/plugin install semgrep-guardian@anthropic-plugin-directory
/plugin install skill-creator@anthropic-plugin-directory
/plugin install superdesign@anthropic-plugin-directory
/plugin install superpowers@anthropic-plugin-directory
/plugin install swift-lsp@claude-plugins-official
/plugin install typescript-lsp@claude-plugins-official
/plugin install ui-theme-designer@anthropic-plugin-directory
/plugin install windsor.ai-ads-and-marketing-data@anthropic-plugin-directory
```

51 plugins in total. Restart Claude Code after installing.

In a cloud session none of this is typed by hand: `install.sh --cloud`
installs the same list from `settings.json` (see
[cloud/README.md](cloud/README.md#plugins)).
