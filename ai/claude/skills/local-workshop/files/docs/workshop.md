# The workshop: board, gate, release

How work gets from an idea into main, and from there to the owner. Everything stays on this machine.

    a task on the board > a branch in its own worktree > ./work merge > main > ./work gate full > ./work release

What is particular to this project (tests, rules, names) is in `workshop/project.py`, and nowhere else.
Needs Linux, Python 3.11 and git 2.31 or newer.

## A task, from start to end

    ./work backlog task list --plain
    ./work backlog task edit 12 -s "In Progress"
    git worktree add -b mend-the-door ../<project>-worktrees/mend-the-door main

Work there and commit in small steps. Then tick the points, say in the notes how each was checked, and merge:

    ./work backlog task edit 12 --check-ac 1 --check-dod 1 --append-notes "Opened and closed it in the real app, 20 times."
    ./work merge --done 12

Once it is in main, go on in the same worktree with `git merge main` and a new branch, or take it away:
`git worktree remove <folder>`, `git branch -d <branch>`. Nobody works or commits in the main folder.

## The board
`./work board` opens it in the browser (this machine only; Ctrl+C closes it). It is
[Backlog.md](https://github.com/MrLesk/Backlog.md), one program, fetched once at a fixed version and checked by its checksum.
The tasks are text files in `~/task-boards/<project>` (`WORKSHOP_BOARDS` names another place), a git repository of its own.

- One board for all worktrees and branches. Every change counts at once and needs no merge.
- `./work backlog …` does everything for programs; `./work backlog instructions overview` explains it. Do not edit the files by hand.
- One writes at a time, and each change is a commit there, with the branch it came from. What is changed on the page is one within a second.
- **Done comes from the gate**, with `--done`. Before the tests it looks whether the tasks exist and all their points are ticked. After main
  has moved it sets them to Done and writes the commit into their notes. If only that last step fails, the merge stands, and the same command
  does just what is left.
- A task without code: `./work backlog task edit 12 -s Done --no-code`. On the page the owner may do anything.
- The board is the owner's page as well: what and why, in plain words, and points that can be checked.

## The gate
`./work merge`, in your worktree, with everything committed:

1. waits until no other merge runs;
2. joins the newest main and your branch in a folder of its own and tests the two **together**;
3. moves main and the main folder, if all is well. If main moved meanwhile, it does 2 again. Otherwise nothing has changed, and it says
   what to do.

**Red or a conflict:** put it right on your branch (`git merge main` brings what is new), commit, run it again. Never go around it.
**It can take long:** start it in the background and wait for it to end.

- Which files need which tests is in `RULES` in `workshop/project.py`; a file nobody thought of needs all of them. `./work test [check]` runs
  the same commands on your folder as it is. `--full` runs everything in its long form.
- Main's own gate and settings are used, not the branch's: new rules count from the merge after the one that brings them.
- `./work gate log` shows what was tested and how it went; with a commit also where all the output is. It is kept in `.git/workshop/`.
- A killed run leaves nothing in the way: the next one clears up after it.
- A git hook refuses every other way to move main (`./work gate on`, `off`, `status`). It is against accidents: a refused commit is still
  there to be taken to a branch. A clone does not have it, so after cloning: `./work setup`.

## The release
Only when `RELEASE` is set, for something the owner uses themselves.

- `./work gate full` builds the newest main, runs every check in its long form with what it built, and keeps those files.
- `./work release` gives the owner exactly those files, not a new build, and only while they are not using it. `./work release status` says
  which version they have.
- `./work release back` brings back the version before; once more, and the newer one is there again.
