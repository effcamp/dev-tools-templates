---
name: local-workshop
description: Set up a git repo that stays on one machine (no GitHub, no CI) so several agents can work in it at once - one task board outside the repo (Backlog.md), a worktree and branch per task, a gate that tests main and branch together before main moves, and a release with a way back. Use when asked to set up a new or existing local repo "the usual way", or to add only the board or only the gate. For repos on GitHub use the Copier template instead.
---

# Set up a local repo with a workshop

    a task on the board > a branch in its own worktree > ./work merge > main > ./work gate full > ./work release

The working code is in `files/` beside this file. You copy it, fill in one file, and prove that it works: a few minutes. Afterwards
the repo explains itself (`docs/workshop.md`), and this skill is no longer needed there.

## Is it the right thing?

- **A repo with GitHub, PRs and CI: no.** Those do the same job. Start it with the Copier template of `dev-tools-templates` and use the
  `claim-issue` skill.
- **A repo that stays on this machine, with several agents or long tests: all of it.** The release only when the owner uses
  something made here (an app, a mod, a script in their home folder).
- **A small one: only what it needs.** Several agents but hardly any tests: only the board. One agent, but main must stay good: only the
  gate. A few scripts: neither.
- Needs Linux, Python 3.11 and git 2.31 or newer. The board fetches one program of 126 MB, once for all projects.

## What it is made of, and why

- **One board, outside the repo.** With the tasks inside the repo every branch has its own version of the board, and finished work looks
  open until it is merged. So they are in a git repository of their own (`~/task-boards/<project>`), the same for every worktree. Each
  change is a commit there, one at a time.
- **Done means: in main.** Only the gate sets it, together with the merge. By hand only for tasks without code (`--no-code`). The owner may do
  anything on the page.
- **A worktree and a branch for each task.** Nobody works in the main folder, so it is always clean and always equal to main.
- **The gate.** Two branches can each be good and still not go together. So main and branch are joined in a folder of their own, tested
  there, and only then does main move, to exactly what was tested. Red, a conflict, a killed run: everything is as it was. A lock lets one
  in at a time, a log keeps what was tested, and a git hook refuses every other way into main.
- **The release.** The owner gets the very files that passed everything, not a new build of the same code, and can go back one version.

## Setting it up

In the main folder, on main, with everything committed. Look first whether something is in the way:

```bash
ls -d work workshop docs/workshop.md backlog .git/hooks/reference-transaction 2>/dev/null; git status --short; git remote -v
```

A remote means: ask yourself again whether this is the right thing. The gate moves only the local main and pushes nothing, and the hook
refuses a `git pull` there.

**1. Copy** (`-L` matters: the installed skill consists of links). For Codex the skill is in `~/.agents/skills/`.

```bash
cp -rL ~/.claude/skills/local-workshop/files/. .
printf '\n__pycache__/\n' >> .gitignore
```

Not all of it wanted? Delete `workshop/board.py` and `test_board.py`, or `gate.py`, `test_gate.py`, `release.py` and `test_release.py`, and
cut `docs/workshop.md` down to what is left. The rest goes on without them.

**2. Fill in `workshop/project.py`**, the only file that needs it:

- `NAME`, and a `PORT` that no other board has (look with `ss -tln`).
- `CHECKS`: how this project is tested, quick ones first. `quick` runs for every change, so keep it to a few minutes. Look at what is there
  (package.json, Makefile, pyproject.toml) and run each command by hand once.
- `RULES`: which files need which of the longer checks. What fits no rule needs everything, so a gap costs time, not safety.
- `CARRY`: ignored files the tests can't do without (`node_modules`, `.venv`, something fetched). The joined copy starts without them.
- `RELEASE`, when there is one. A way for the owner to see which version they have is worth adding to the thing itself.

If the repo has a command called `work` already, rename the file and change `COMMAND` and its line in `RULES`. The project's own commands
can go into `work` too, so that there is one to remember.

**3. Try the tests by hand, then commit and switch it on.** `./work setup` makes the board and puts the hook in place.

```bash
./work test && ./work test workshop
git add -A && git commit -m "chore: add the workshop (board, gate, release)"
./work setup
```

In a repo where others are at work already, do steps 1 to 3 on a branch in a worktree and bring it in with its own first `./work merge`.

**4. Prove it**, in a worktree, before anybody relies on it: a small merge that goes in, a change that breaks a test and leaves main as it was,
and a commit in the main folder that is refused. Take the first task through it from beginning to end with `--done`.

**5. Write the docs** (next part), as the first real task.

## The docs

A short `AGENTS.md`, read by every agent every time, which points to the rest; `CLAUDE.md` is only the line `@AGENTS.md`. A start is in
`templates/AGENTS.md` beside this file. The rest has one place for each kind of thing:

| File | What | When it changes |
|---|---|---|
| `docs/state.md` | what is done, what was tried and on what, decisions with their date and reason, what waits for the owner | with every task that changes it |
| `docs/workshop.md` | how work gets in (comes with the files) | seldom |
| `docs/runbook.md` | how to run, test and look inside; "when something looks wrong"; traps, each with what gave it away | when somebody loses an hour |
| `docs/findings.md` | facts about the thing we work on, each marked *seen* or *read* | when something is learned |

Open tasks belong on the board only. A second list in a document is wrong within a day.

## Several agents at once

The `orchestrate` skill says how to hand out work and keep the overview. With a workshop some things differ:

- The board takes the place of GitHub issues; the ledger only says which thread has which task. `In Progress` is set before the work begins.
- A thread's worktree starts from the **local** main (there is no `origin`), and a merged branch is one that `./work gate log` shows as in
  main, not one with a merged PR.
- Before two tasks run side by side, compare the files they will touch. The same file: one after the other, or one agent does both. The
  gate finds conflicts, but only at the end.
- What waits for what is on the task itself (`--dep 12`). Whoever depends on something looks whether it is in main before starting.
- A thing there is only one of (a test account, a port, the owner's copy) gets a lock that ends with the program that holds it: `flock -n <file>
  <command>`, with a line beside it that says who and why. A note saying "taken" stays behind when its writer dies.
- Merges line up by themselves. Run one in the background and do not end the turn before it has ended, else nobody reads "red".
- Reports and notes say what was tried **on the real thing** and what only on a stand-in, what was not tried, and what still fails. "Tests
  pass" alone is not a report.

## Good to know

- A check has to fail when it did nothing. A test runner that finds no tests may well end with 0: use `$REPORT`, or count.
- The gate looks at its own rules in main, not in the branch: a new check guards from the merge after the one that brings it.
- Tests never reach the real board (`WORKSHOP_BOARDS` points nowhere while they run). Keep it so in your own.
- Ignored build output of the main folder is not in the joined copy. If tests pass by hand and fail in the gate, look there first, then
  at files that were never committed.
- The gate ends everything its tests started, also servers and build helpers that stay behind.
- None of this is a backup. Repo and board are on one disk without a remote: tell the owner, and let them decide where a copy goes.
- A newer Backlog.md: change version and checksums in `workshop/board.py` (GitHub shows them beside each file of a release), run
  `./work test workshop`.
