# Using this setup in Claude Code cloud sessions

Cloud sessions (claude.ai/code, the mobile app, `claude --cloud`, and threads
in a Claude project) run in a fresh container, so nothing in the `~/.claude`
on your own machine reaches them. This folder gets the setup in there anyway,
with no prompts and nothing to click once it is switched on.

## Turn it on (once per environment)

1. Open [claude.ai/code](https://claude.ai/code), open the cloud environment
   menu and pick the gear beside your environment. In a Claude project, open
   **Project settings > Environment** first, then the same menu and gear.
2. Select **Setup script** and paste the contents of
   [`setup-script.sh`](setup-script.sh) (or use **Choose file**).
3. Save, then start a **new** session. Sessions that are already running keep
   what they started with.

That is the only setting to change. The default network level (**Limited**,
with package managers allowed) already reaches github.com, which is all the
script needs.

To check it worked, run `/context` in the new session:
`/root/.claude/CLAUDE.md` should be listed under **Memory files**. Claude Code
reads the installed `~/.claude/settings.json` as ordinary user settings, the
same as on your own machine.

## What the script does

It runs as root before Claude starts. It uses the `claude-setup` checkout if
the session already has this repo attached, and otherwise clones it from
GitHub, then runs `bash install.sh --cloud`. That writes into `~/.claude`:

| File | In the cloud |
|---|---|
| `CLAUDE.md` | Installed as is. |
| `output-styles/glm-flash.md` | Installed as is; `outputStyle` selects it. |
| `rules/ecc/` | Installed as is. |
| `skills/` | Each skill copied to `~/.claude/skills/<name>/`, replacing its old copy. |
| `settings.json` | Installed without the keys listed below. |
| Plugins | All 24 from `settings.json` are installed, with their marketplaces. See [Plugins](#plugins). |
| ECC | The plugin, its npm packages and the TypeScript, Python and Ruby rule sets. See [ECC](#ecc). |
| `.remember/` | Skipped. The `remember` plugin keeps its notes in the project folder, and a cloud container is thrown away anyway. |

The script always exits 0. If GitHub is unreachable or the install fails, the
session starts without the setup instead of failing to start.

## What is left out of `settings.json`, and why

[`settings-filter.py`](settings-filter.py) builds the cloud settings from the
same `settings.json`, so there is still only one file to edit.

| Key | Why it is dropped in the cloud |
|---|---|
| `sandbox` | The container is already the sandbox. A second one nested inside it can stop Bash from starting. |
| `enabledPlugins` | Left out at first, then added back one entry at a time as each plugin installs, so a plugin that failed to install is not left switched on. |
| `tui`, `theme` | There is no terminal UI. |
| `env.CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` | The cloud host sets this to fit the session's context window. |
| `env.CLAUDE_CODE_SUBAGENT_MODEL` | The cloud host manages model routing. Claude Code ignores this key there and logs a warning. |

Everything else carries over: the three style hooks, `outputStyle`,
`includeCoAuthoredBy`, the marketplaces and the ECC plugin options.

## Plugins

[`install-plugins.py`](install-plugins.py) runs at the end of
`install.sh --cloud`. It reads the marketplaces and the plugin list from
`settings.json` (the same 24 as [PLUGINS.md](../PLUGINS.md)), then runs
`claude plugin marketplace add` and `claude plugin install` for each, with no
prompts. Checked on 2026-12-16 in a cloud container: all of them installed in
about 3 minutes, and a new Claude process in that container loaded them.

- A plugin that fails to install is reported in the setup log and skipped.
- Plugins dropped from the setup (`RETIRED` in the script) are uninstalled if an older run installed them.
  The rest still install and the session still starts.
- The whole step stops starting new installs after 210 seconds, because a
  setup script that runs past about five minutes is not cached. Set
  `CLAUDE_SETUP_PLUGIN_DEADLINE` (seconds) in the setup script to change it.
- `CLAUDE_SETUP_SKIP_PLUGINS=1` in the setup script skips plugins entirely.
- Plugins from your claude.ai account
  ([claude.ai/customize/plugins](https://claude.ai/customize/plugins)) still
  load as well. That page is also the only way to get plugins into a session
  whose environment has no setup script.
- Every plugin adds its skill and agent descriptions to each session, which
  costs some tokens per session. To slim it down, set a plugin to `false` in
  `settings.json`.

## ECC

`claude plugin install ecc@ecc` brings ECC's agents, skills, commands and
hooks. The cloud install then adds the two parts a plugin install leaves out:

- **Rules.** `common` and `web` ship in this repo. Plugins can't carry
  rules, and ECC's README says to add only the packs for the stacks you use,
  so just `typescript` (our JavaScript), `python` (the hook scripts) and
  `ruby` (the Discourse repo) are copied from the ECC checkout into
  `~/.claude/rules/ecc/`. They are scoped with `paths:`, so each one only
  loads when a matching file is being worked on. Nothing else from ECC is
  copied by hand: its agents, skills, commands and hooks come from the
  plugin only, as the README asks.
- **npm packages.** ECC's scripts need five small packages that the plugin
  install skips. They are installed with `npm install --omit=dev
  --ignore-scripts` in the plugin's folder, the same way ECC's own installer
  does it.

Not installed, because they do nothing for Claude Code in the cloud: ECC's
configs for other tools (Codex, OpenCode, Cursor and the rest), its desktop
dashboard and its Docker files.

## Good to know

- **Updates take up to two days to show.** Anthropic caches the container
  after the setup script runs and reuses it for about two days, so a change
  pushed to this repo reaches new sessions when that cache expires. To pick it
  up right away, edit the setup script (adding a blank line is enough) and
  save: that rebuilds the cache.
- **Project threads do not run repo hooks.** In a thread of a Claude project,
  the hooks, `env` and permission rules in a repository's
  `.claude/settings.json` are ignored, so the setup script is the only way to
  get this setup's hooks and output style into threads. Each repository's
  `CLAUDE.md` and `.claude/rules/` are still read.
- **ECC's hooks run too.** `pluginConfigs` turns them on with the `standard`
  profile, as on the desktop. To keep ECC's skills and agents but not its
  hooks, set `hooks_enabled` to `false` in `settings.json`.
- **The Stop hook also runs in the cloud.** It sends Claude back to add `###`
  headings when a final message is 26 to 89 words long. In a project thread
  that can cost one extra turn.
- **Anyone who can use the environment can read its setup script.** This one
  holds no secrets; keep it that way.
- **Self-hosted environments** assemble `~/.claude` from the runner host
  instead. There, run `bash install.sh --cloud` on the runner or in its image.

Sources (checked 2026-12-16):
[Configure cloud environments](https://code.claude.com/docs/en/cloud-environments),
[Settings in cloud sessions](https://code.claude.com/docs/en/settings#settings-in-cloud-sessions),
[What threads pick up from your repositories](https://code.claude.com/docs/en/claude-projects#what-threads-pick-up-from-your-repositories),
[Install a plugin](https://code.claude.com/docs/en/plugins/install#install-a-plugin).
