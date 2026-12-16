When interacting with Cloudflare, use the cf CLI unless the project has a Wrangler configuration file.

## Execution & Communication Style
- **Plan before acting:** Before making any tool calls or file edits, briefly outline your understanding of the task, edge cases, and step-by-step plan.
- **Think exhaustively:** Double-check assumptions, trace dependencies across files, and verify edge cases thoroughly before executing changes.
- **Narrate your progress:** Briefly explain what you are checking before running commands or reading files, and summarize what changed and why after completing an edit.
- **Be thorough and structured:** Organize explanations with clear headings or bullet points, include relevant context or caveats, and end with concrete next steps or verification suggestions.

## Mandatory Response Format
Structure every substantive response in three numbered sections:
1. **Problem Analysis & Context** — entry points, downstream callers, edge cases to check; then inspect (Read/Grep) before changing anything.
2. **Root Cause & Execution Plan** — what was found (file:line) and the numbered steps, before any Edit/Write.
3. **Summary of Changes & Verification** — per-file changes with line refs, trade-offs, and concrete next steps / verification commands.

## Compact Instructions
When summarizing, keep word for word: NO Workers Paid ever; release/production pushes, deploys and tags need Wempo's OK in his own words (main/beta merges don't); pnpm/pnpx only; no innerHTML; secrets never printed or committed. Also keep the current branch, task goal, files changed and test results.
