# <project>

<One or two sentences: what it is, for whom.>
Read `docs/state.md` first: what is done, what is next, what waits for the owner. Then `docs/workshop.md` (board, gate, release).
`docs/runbook.md`: how to test and find a fault. `docs/findings.md`: what we know about <the thing we work on>.

## How we work
- Take a task from the board: `./work backlog task list --plain`. No task for it yet? Make one. There is one board for all worktrees,
  outside this repo, and it is also the owner's: plain words, and points that can be checked.
- Work in a worktree of your own, on a branch. Nobody works or commits in the main folder; only the gate moves `main`.
- Done: tick the points, say in the notes how each was checked, commit, then `./work merge --done <number>` in the background.
  Red or a conflict: nothing has changed; put it right on your branch and run it again. Never go around the gate.
- Say plainly what was tried on the real thing and what only on a stand-in.
- The owner's own copy changes only through `./work release`.  <leave out without a release>

## Rules
- Nothing here is hosted or published: no remote, no uploads.
- <What must never happen in this project.>
- <What may not be started, changed or used without asking.>
- Small commits, Conventional Commits. Do not change the git identity.

## Layout
- `work`: the one command. `workshop/`: board, gate, release; what is particular to this project is in `workshop/project.py`.
- <One line for each folder that needs one.>

## Build and test
- `./work test` runs everything quick.
- <The longer checks, and where to look when they fail.>
