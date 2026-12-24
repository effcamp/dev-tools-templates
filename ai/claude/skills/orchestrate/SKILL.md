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
- **Reuse worktrees, don't keep making them.** Every new one downloads and builds everything again,
  and that wears out the SSD. If the project has fixed slots (its AGENTS.md or CLAUDE.md says so,
  usually with `scripts/worktree.sh take`), give each lane one slot and keep it there from task to
  task: `workspaceStrategy: { type: "existing_worktree", worktreePath: "<the slot>" }`, never
  `type: "worktree"` or `isolation: "worktree"`. Without slots, keep a lane in the worktree it has.
- A particular model or account: the `to-codex`, `to-claude`, `to-claude-2` and `to-gemini` skills.
- Several independent tasks can run at once. Tasks that touch the same files go one after another.
- Always give the user each thread's `link` when you start it and when it reports back.

## Choosing a provider

Unless the user named a model or account, you pick which provider gets each task, and you keep
an eye on usage limits so work doesn't stall when one fills up.

**Check the limits before each hand-off.** Run `provider-usage` (next to this file, so
`~/.claude/skills/orchestrate/provider-usage`; `--json` for scripts). It prints one line per
provider: 5-hour %, time to its reset, weekly %, time to its reset, and how fresh the figure is
(`live`, or the age of Codex's log). Antigravity has two rows with separate quotas:
`antigravity` (Gemini models, for `to-gemini`) and `antigravity-3p` (its Claude/GPT pool, not
used for hand-offs). Note the figures in the ledger with the hand-off. Call it
freely: figures read live in the last 60 s are reused (`cached 40s`, no note; JSON
`reused: true`) instead of querying the providers again, whose usage endpoints rate-limit. Use
`--fresh` only when a decision depends on a figure being exact. A provider
it can't read live shows its last live figures as `cached <age>` (JSON: `source: "cached"`,
`read_at`) with the reason; a window that has reset since shows 0 % "reset since". Treat cached
figures as a floor: usage may have grown since, so be more careful the older they are. With no
cached figures it shows only the reason; treat that provider as unknown, not as empty.

**Task type first.** From a side-by-side comparison of the same task:
- Claude (`to-claude`, `to-claude-2`): the most robust work with the strongest tests, and used
  the smallest share of its allowance. Give it safety-critical or subtle work: security, data
  migrations, concurrency, anything where a missed edge case is expensive.
- Codex (`to-codex`): fastest and leanest, but missed a robustness trap and tends to end its turn
  before CI finishes. Give it well-specified, mechanical work, have its result reviewed, and check
  that CI really finished.
- Gemini (`to-gemini`): careful and mostly correct (one real bug), on a quota separate from the
  others. Good for parallel lanes, second opinions and reviews, and as spare capacity.

**Then headroom.**
- Skip a provider above about 85 % of its 5-hour window or 90 % of its weekly, unless that window
  resets before the task would finish. A weekly cap costs days, a 5-hour cap costs hours, so guard
  the weekly figure harder.
- Keep the account this thread runs on for orchestration and reviews when its weekly is tight;
  send the work to the other providers.
- Between the two Claude accounts, prefer the one with more weekly headroom.

**When things change.**
- If a worker hits its limit mid-task, move the task to the next best provider (with what the
  first one finished) and tell the user in one line.
- Tell the user in one line whenever routing departs from what they'd expect, e.g. "Codex is at
  92 % of its 5-hour window, so this goes to Gemini."
- Ask the user only when every suitable provider is tight.
- Don't switch models silently when the user named one: if that provider is tight, say so and
  ask.

## Check on the workers every hour

Workers stall without a sound: they stop at a question, end their turn before CI is done, or finish a
queued task that notifies nobody. So keep one hourly check running for as long as any worker is.
This is part of orchestrating; don't wait for the user to ask for it.

- **Set it up with the first hand-off.** Look in `list_scheduled_tasks` first: if this thread already
  has a check, turn it on again (`scheduledTaskId`, `enabled: true`). Otherwise create one with
  `schedule_task`: `schedule: { type: "interval", everyMs: 3600000 }`, `bindToCurrentThread: true`.
  One per orchestrator, never one per worker. Write its id in the ledger and tell the user in one line.
- **Pause it when nothing is running** (`enabled: false`), and turn it on again with the next hand-off.
  Every check costs usage. If the work starts later, have a `once` task start the work and turn the
  check on.
- **It adds to `notifyOnCompletion` and PR watches, it doesn't replace them.** Don't poll in between.
- **Its prompt must stand alone**, because this thread may be compacted by then. Say that it is an
  automatic message and not the user, where the ledger is, what to do for each worker, the order of
  what is queued, and what not to start or touch. When the plan changes, update the prompt too.

Each check:

1. Read the ledger, then the state and last message of each worker in it. "Completed" often only
   means that its turn ended, so look at the PR as well.
2. Stuck or stopped too early: send one short message that gets it going. Waiting for an answer:
   decide it if it's routine; if it's really the user's choice, hold only that part and let the rest go on.
3. PR ready: merge it if the user or the project lets you, once every check is green. Then do the
   clean-up below, and start what is next in the queue.
4. Update the ledger. If nothing changed, answer in one line.

A check is never a yes from the user: it doesn't approve anything or start work they haven't agreed to.
After a night of work, end with a short summary: what landed, what you decided, what waits for them.

## Queuing several tasks in one thread

To run a list of tasks one after another in a single worker thread, launch it with the first task,
then add each later task with `t3_thread_send` (`mode: "queue"`, often `freshContext: true`). The
next queued task starts the moment the previous turn ends, which has three consequences:

- **The worker must not end its turn while something it has to finish is still running**: CI on
  its PR, a merge, a deploy. Once its turn ends, the next task starts, and nobody comes back to the
  waiting work. Say so in every queued message, e.g. "wait with `gh pr checks <n> --watch` until
  every check has finished, then merge; don't end your turn while CI runs". The same goes for a
  PR left open for the user: wait for green CI first. Workers still sometimes end early (they may
  expect a PR watch to wake them later). So when a queued task depends on an earlier one, have it
  check the dependency first and stop if it isn't met, and check the thread yourself once the
  dependency lands: the early-stopped task won't restart by itself.
- **`notifyOnCompletion` only wakes you for the thread's first run.** The queued runs end silently.
  The hourly check catches their results; when an hour is too long to wait, watch the PR.
- **With `freshContext`, every queued message must stand alone**: the task plus all the rules,
  because the worker no longer sees the earlier messages. Queued messages can still be edited
  (`t3_queue`) until they start, so a lesson from task 1 can be added to the rest.

When two lanes run in parallel, anything numbered in sequence (decision records, migrations,
changelog entries) can collide, including numbers held by **open PRs** that main doesn't show yet.
Tell workers to check main and every open PR before they pick a number.

**Clean up a worker's worktree each time its PR merges.** Every worktree builds its own copy of the
project (a Rust `target/` folder is often 10-20 GB), and worktrees T3 makes for threads stay on disk
after the work is done. They are yours to clean up, since nobody else will. If the project has fixed
slots, give the slot back instead of deleting it. Otherwise remove the worktree without asking (the user
agreed to this, also for worktrees outside the project folder), once all of this is true at that moment:

1. The PR is merged, and the worktree's `HEAD` is the PR's `headRefOid`
   (`gh pr view <n> --json state,headRefOid`). After a squash merge `git branch --merged` can't tell.
2. `git status --porcelain` is empty. Look at the ignored files too (`git status --porcelain --ignored`):
   caches, builds and generated env files may go; anything else someone might miss is a reason to
   leave it.
3. No process, running thread or queued task is using it.

Use the project's own clean-up command if it has one (its AGENTS.md or CLAUDE.md says so); it may also
free ports and containers. Otherwise `git worktree remove <path>`, then `git branch -D <branch>`. Never
`--force`. Leave anything else (a PR closed without merging, no PR, extra commits, changed files, a
worktree your workers didn't make, or you can't tell) and list it for the user with the reason. Check
the disk now and then during a long run (`df -h`).

## A ledger file, so nothing depends on this thread's memory

Keep a short markdown ledger from the first hand-off (the hourly check reads it). Long threads get
compacted and details fade; the ledger is what you (or a new orchestrator) trust.

- Where: `.orchestrator/<short-topic>.md` in the project root. Keep it out of git with
  `.git/info/exclude` unless the user wants it committed. Outside a project, the working folder.
- What: the goal, decisions made (with the reason, one line each), active threads (link, model,
  task, status), done (one line each, with PR/commit), next up, open questions for the user.
- What the user said that still holds, close to their own words and with the date: standing permissions
  ("always fine to …"), things never to do or offer again, what may start only on their word. These
  are the first things a compaction blurs, and the costliest to get wrong.
- Longer task texts go in their own file next to it (`brief-<topic>.md`). The worker is told to read
  that file, and the text stays out of this thread.
- How: update it after each hand-off, each report and each decision by the user. Edit the line that changed; don't rewrite
  the whole file, which tends to lose things. Prune finished detail to one line.
- Re-read it after a compaction, after a break, or when you're unsure what's going on.
- If the project tracks work in GitHub issues (or another tracker such as beads), that stays the
  source of truth for tasks; the ledger just links to them and holds the orchestration state.

## When the thread gets long

If this conversation is long, answers are getting vaguer, or it was compacted more than once,
bring the ledger up to date and suggest the user start a fresh thread with
"use the orchestrate skill and resume `.orchestrator/<topic>.md`". To resume: read the ledger, check
on the threads it lists (`t3_thread_read`, final messages only), fix anything stale, then carry on.
The old thread's hourly check still posts there: delete it and set up one here.

## With the user

Report briefly: what started, what finished, what needs their decision. Ask when a choice is
genuinely theirs (scope, trade-offs, anything hard to undo); decide the routine things yourself and
mention them.
