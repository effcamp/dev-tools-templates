---
name: claim-issue
description: Claim a GitHub issue before working on it, so two agents never take the same one. Use when asked to pick up, claim, start or work on an issue (or "the next ready issue") in a repo that uses the `ready` / `in-progress` labels.
---

# Claim a GitHub issue

Issues that are free to take have the label `ready`. Claiming one means creating its branch
`issue-<N>` on GitHub first. Creating a branch is atomic: if two agents try at once, only one
succeeds, and the loser picks another issue.

If the project's AGENTS.md / CLAUDE.md gives other rules for GitHub (a different account, or not
using some tools), follow those.

## 1. Pick an issue

```bash
gh issue list --label ready --state open --json number,title,labels
```

Use the issue you were given, or the lowest-numbered `ready` one. Read it in full:
`gh issue view <N> --comments`.

## 2. Claim it (the atomic step)

```bash
REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
BASE=$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name)
SHA=$(gh api "repos/$REPO/git/ref/heads/$BASE" -q .object.sha)
gh api "repos/$REPO/git/refs" -f ref="refs/heads/issue-<N>" -f sha="$SHA"
```

- **Success** (prints the new ref): the issue is yours. Go on.
- **422 "Reference already exists"**: someone else has it. Don't touch that branch. Go back to
  step 1 and pick another issue (or stop and say so if you were given this one).

## 3. Mark it taken

```bash
gh issue edit <N> --remove-label ready --add-label in-progress
gh issue comment <N> --body "Claimed: working on this in branch \`issue-<N>\`."
```

## 4. Work on the branch

```bash
git fetch origin issue-<N>
git switch -c issue-<N> --track origin/issue-<N>
```

If you're in a worktree that already sits on another branch, that's fine: switch it to
`issue-<N>` as above. Commit in small steps and push to `origin issue-<N>`.

After the first push, open a draft PR so progress is visible:

```bash
gh pr create --draft --base "$BASE" --head issue-<N> --title "<short title>" --body "Closes #<N>"
```

## 5. Finish

- Tests and checks pass: `gh pr ready <PR>` and say what changed and how you checked it.
- You stop without finishing: comment on the issue with where you got to, then
  `gh issue edit <N> --remove-label in-progress --add-label ready` so someone else can continue
  from the branch.
