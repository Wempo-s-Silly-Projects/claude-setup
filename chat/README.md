# Using this setup in normal claude.ai chats

A normal chat on claude.ai (or in the Claude apps) is not Claude Code. It has
no `~/.claude`, so hooks, plugins, output styles, `settings.json` and rules do
not exist there. What can come along is the way of working: plan first, say
what you are checking, and answer in the three-part format.

## Turn it on

Copy the text of [`instructions.md`](instructions.md) into one of these:

- **Every chat:** claude.ai **Settings**, then the personal preferences box
  on the profile page.
- **One project:** the Project's **Instructions**.

New chats pick it up. Chats that are already open keep what they started with.

## What carries over

| From the setup | In a normal chat |
|---|---|
| `CLAUDE.md` (plan, think, narrate, three-part answers) | Yes, as `instructions.md`. |
| GLM-Flash output style | Mostly: the same habits, written as instructions. |
| ECC rules | A short summary of the coding rules only. |
| Style hooks | No. Nothing enforces the format; Claude follows it as a preference. |
| Plugins, ECC agents and commands | No. Chats use the skills and connectors on your claude.ai account instead (**Customize** on claude.ai). |
| Sandbox, terminal settings | No, not applicable. |
