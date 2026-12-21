---
name: to-codex
description: Start a task in a new T3 Code thread running Codex (gpt-6.3-astra, medium reasoning). Use when the user asks to send, hand or kick off a task to Codex, GPT or astra.
---

# Hand a task to Codex

Default: provider instance `codex`, model `gpt-6.3-astra`, reasoning effort `medium`. Use another
effort or model if the user names one. The effort option's id is provider-specific: if you
haven't seen it yet, check `orchestrator_capabilities` (with `search: "codex"`) once.

## How

1. Launch the thread with `t3_thread_launch`:
   - `modelSelection`: `{ instanceId: "codex", model: "gpt-6.3-astra", options: { <effort option id>: "medium" } }`
   - `title`: a few words for the task; `message`: the full task. The new thread does not see
     this conversation, so include the goal, constraints, where things are, what "done" means, and
     ask it to end with a short report (outcome, changes, how it checked, open questions).
   - Code changes in a git project: `workspaceStrategy: { type: "worktree", baseRef: "origin/<default branch>", startFromOrigin: true }`
     unless the user names a base or it builds on unpushed local work.
   - If the project has fixed worktree slots (its AGENTS.md or CLAUDE.md says so, usually with
     `scripts/worktree.sh take`), take a slot and pass
     `workspaceStrategy: { type: "existing_worktree", worktreePath: "<the slot>" }` instead. Never make
     a new worktree there: each one writes a full build to the SSD again.
   - `notifyOnCompletion: true` when you need to act on the result (e.g. you are orchestrating).
2. Give the user the thread's `link`. Don't poll it; a notification or the user brings you back.

If the user says to run it as a delegate instead of a new thread, use `delegate_task` with the same
model as `target` (`providerInstanceId`, `model`, `options`).

If the provider instance or model isn't available in this environment (`orchestrator_capabilities`
shows it disabled or missing), say so and stop. Don't switch to another model or account unasked.
The project's own rules (CLAUDE.md / AGENTS.md, e.g. which GitHub account to use) still apply in
the new thread.
