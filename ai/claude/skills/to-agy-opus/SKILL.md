---
name: to-agy-opus
description: Start a task in a new T3 Code thread running Claude Opus 5.5 (high thinking) through Antigravity (instance antigravity), on the Google AI Pro "Claude and GPT models" quota. Use when the user asks to send a task to Opus or Claude via Antigravity, agy or Google, or on the Google quota. Plain "Opus" or "Claude" means the to-claude skill instead.
---

# Hand a task to Claude Opus via Antigravity

Default: provider instance `antigravity`, model `claude-opus-5-5`, option `thought_level: "high"`.
Thinking levels here are `low`, `medium` and `high` only (no xhigh or max: say so and use `high`
if the user asks for more). If the user asks for Sonnet, use model `claude-sonnet-5-5`.

This uses the Google AI Pro plan's "Claude and GPT models" quota, separate from the Gemini quota
and from the user's own Claude accounts. The agent is Antigravity's, not Claude Code.

## How

1. Launch the thread with `t3_thread_launch`:
   - `modelSelection`: `{ instanceId: "antigravity", model: "claude-opus-5-5", options: { thought_level: "high" } }`
   - `title`: a few words for the task; `message`: the full task. The new thread does not see
     this conversation, so include the goal, constraints, where things are, what "done" means, and
     ask it to end with a short report (outcome, changes, how it checked, open questions).
   - Antigravity reads a project's `AGENTS.md` or `GEMINI.md`, not `CLAUDE.md`. If the project
     only has `CLAUDE.md`, tell the thread in the message to read and follow it first.
   - Code changes in a git project: `workspaceStrategy: { type: "worktree", baseRef: "origin/<default branch>", startFromOrigin: true }`
     unless the user names a base or it builds on unpushed local work.
   - `notifyOnCompletion: true` when you need to act on the result (e.g. you are orchestrating).
2. Give the user the thread's `link`. Don't poll it; a notification or the user brings you back.

If the user says to run it as a delegate instead of a new thread, use `delegate_task` with the same
model as `target` (`providerInstanceId`, `model`, `options`).

If the provider instance or model isn't available in this environment (`orchestrator_capabilities`
shows it disabled or missing), or the thread fails on quota, say so and stop. Don't switch to
another model or account unasked. The project's own rules (CLAUDE.md / AGENTS.md, e.g. which
GitHub account to use) still apply in the new thread.
