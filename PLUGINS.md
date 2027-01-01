# Plugins

The setup enables these Claude Code plugins (`settings.json` → `enabledPlugins`). Plugins are third-party code under their own licences, so they are installed from their marketplaces rather than copied here.

## Marketplaces to add first

Run these inside Claude Code:

```text
/plugin marketplace add GoogleChrome/modern-web-guidance
/plugin marketplace add cloudflare/skills
/plugin marketplace add affaan-m/ECC
/plugin marketplace add FortAwesome/fontawesome-agent-tools
```

`claude-plugins-official` and `anthropic-plugin-directory` are built in.

## Plugins
first run:
if u use npm/npx:
```bash
npx ecc-universal@2.2.3 setup
```
if u use pnpm:
```bash
pnpm dlx ecc-universal@2.2.3 setup
# Or
pnpx ecc-universal@2.2.3 setup
``` 
if you use Yarn 2+:
```bash
yarn dlx ecc-universal@2.2.3 setup
```
if you use Bun:
```bash
bunx ecc-universal@2.2.3 setup
```
then

```text
/plugin install aikido@claude-plugins-official
/plugin install claude-code-setup@anthropic-plugin-directory
/plugin install claude-md-management@anthropic-plugin-directory
/plugin install cloudflare@anthropic-plugin-directory
/plugin install code-review-anthropics@anthropic-plugin-directory
/plugin install coderabbit@anthropic-plugin-directory
/plugin install commit-commands@anthropic-plugin-directory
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

23 plugins in total. Restart Claude Code after installing.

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

## What each plugin costs

`claude plugin details <name>` prints a plugin's always-on token cost (the
skill and agent descriptions every session carries). On 2026-12-16 `ecc@ecc`
was by far the largest at about 50k tokens; most others are under 2.5k.

## Font Awesome (`icons@fontawesome-agent-tools`)

Adds the `/font-awesome` skill: set up Font Awesome, suggest or add icons, and answer Font Awesome questions from the official docs ([docs](https://docs.fontawesome.com/web/use-with/ai-agent-tools)). Free icons need no account. The optional [`fa` CLI](https://docs.fontawesome.com/web/use-with/fa-cli) adds icon search and Kit lookups; Kits and Pro need `fa login` or an `FA_API_TOKEN` environment variable, which never goes in this repo.
