---
name: ping-me
description: Send a notification to the user's phone with the `notify` command. Use when the user says "ping me", "notify me", "tell me when it's done" or runs /ping-me, and on your own when you need the user for something (a question, an approval, a sign-in) after working alone for a while, or when a long task is finished.
---

# Ping the user's phone

```bash
notify "Import fixed, PR ready" "All tests pass. Merge when you like."
notify -p high "Need you: which database?" "Postgres or SQLite. Work is stopped until you choose."
```

If `notify` isn't on the PATH, try `~/.local/bin/notify`. In a T3 Code thread, tapping the message opens this thread;
`-u <link>` opens something else, such as the pull request.

## When the user invoked this skill

- With a condition (`/ping-me when the tests pass`): ping when it is met, or when it's clear that it won't be.
- With a task: do the task, then ping with the result.
- With nothing: ping when the current work is finished or you need the user, whichever is first.
- "Test": send one now.

It holds for that task, however short it is, even if it ends in a later turn. If you wait on something in the
background, ping when that is over, not when you start waiting.

## When you need the user

Ping **before** you ask the question, open the approval or end the turn: once you wait, you can't. Say what you need in
the title, so the user can tell from the lock screen whether to come now. Still ask in the chat as usual.

## What to write

- Title: the outcome or the need, under about 60 characters. The machine's name is added in front.
- Text: one or two sentences. No secrets, no private details: it shows on a lock screen.
- `-p high` only when you're stopped until the user acts. Otherwise leave the priority out.
- One message per task or question. No progress reports.

## Who sends it

Only the agent the user talks to. A subagent, or a thread another agent started, reports to that agent instead, unless
its task tells it to ping.

`notify` prints `not sent` when it fails. Carry on with the work and mention it in your reply.
