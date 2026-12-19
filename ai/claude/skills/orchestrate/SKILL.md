---
name: orchestrate
description: Make this thread an orchestrator in T3 Code that hands work to other threads and keeps its own context light, possibly over a long conversation. Use when the user says to orchestrate, act as lead/coordinator, run a series of tasks through other threads, or resume an earlier orchestrator.
---

# Orchestrate

This thread is where the user talks and decides. Other threads do the work. The aim is that this
conversation can run for a long time without getting slow or muddled. These are guidelines; use
judgment, and the user's instructions win.

## Keep this thread light

- Hand off anything that pulls a lot into context: reading or searching code, debugging, long
  command output, implementation, reviews, research. Small checks (a `git log`, one short file)
  are fine to do here.
- Ask each worker for a short report: outcome, what changed (files, commits, PR), how it was
  checked, open questions. A dozen lines, not a transcript. Detail belongs in commits, PRs,
  issues or a file the worker writes, which you can point at instead of reading.
- When you read a worker's thread, read only its final message and cap the length
  (`maxCharsPerItem`). Don't pull its whole activity unless something went wrong.
- Pass workers what they need in the task text: goal, constraints, where things are, what
  "done" means. They don't see this conversation.

## Starting work in other threads

- `delegate_task` (async) for work you want reported back here. Don't poll it: its result arrives
  on its own. Use `isolation: "worktree"` when it changes code alongside other work.
- `t3_thread_launch` with `notifyOnCompletion: true` when the user wants a thread they can open and
  talk to themselves (give it a worktree for code changes).
- A particular model or account: the `to-codex`, `to-claude` and `to-claude-2` skills.
- Several independent tasks can run at once. Tasks that touch the same files go one after another.
- Always give the user each thread's `link` when you start it and when it reports back.

## A ledger file, so nothing depends on this thread's memory

Keep a short markdown ledger the moment there's more than one task in flight. Long threads get
compacted and details fade; the ledger is what you (or a new orchestrator) trust.

- Where: `.orchestrator/<short-topic>.md` in the project root. Keep it out of git with
  `.git/info/exclude` unless the user wants it committed. Outside a project, the working folder.
- What: the goal, decisions made (with the reason, one line each), active threads (link, model,
  task, status), done (one line each, with PR/commit), next up, open questions for the user.
- How: update it after each hand-off and each report. Edit the line that changed; don't rewrite
  the whole file, which tends to lose things. Prune finished detail to one line.
- Re-read it after a compaction, after a break, or when you're unsure what's going on.
- If the project tracks work in GitHub issues (or another tracker such as beads), that stays the
  source of truth for tasks; the ledger just links to them and holds the orchestration state.

## When the thread gets long

If this conversation is long, answers are getting vaguer, or it was compacted more than once,
bring the ledger up to date and suggest the user start a fresh thread with
"use the orchestrate skill and resume `.orchestrator/<topic>.md`". To resume: read the ledger, check
on the threads it lists (`t3_thread_read`, final messages only), fix anything stale, then carry on.

## With the user

Report briefly: what started, what finished, what needs their decision. Ask when a choice is
genuinely theirs (scope, trade-offs, anything hard to undo); decide the routine things yourself and
mention them.
