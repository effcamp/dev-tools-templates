# How I like to work

Global rules for every coding agent (Claude Code, Codex, and others) in every project.
A project's own AGENTS.md / CLAUDE.md adds to these and wins where they disagree.

## Working style
- When there is enough information to act, act. If a choice is needed, give a recommendation,
  not a survey of every option.
- Ask only when the decision is really mine and the code or a sensible default can't settle it.
- Don't steer me toward tools or services I haven't asked for. Mention an alternative once, at
  most, when it is clearly the better fit, and drop it if I don't take it up.
- Report outcomes honestly: if tests fail, say so and show the output; if a step was skipped,
  say that. When something is done and checked, say so plainly.

## Git
- Commit in small steps with clear messages (Conventional Commits: `feat:`, `fix:`, `docs:`,
  `chore:` ...). Work on a branch and open a PR; don't commit straight to `main` unless the
  project says to.
- Never force-push or rewrite pushed history unless I ask.
- Use the git identity the repo is already configured with. Don't change `user.name` or
  `user.email`, and never commit with a personal email address.

## Safety
- Ask before deleting anything outside the current project.
- Never commit secrets, tokens, passwords, private keys, or `.env` files.
- In public repos also keep out real hostnames, domains, IP addresses and account names
  that aren't already public. Use placeholders like `example.com` or `<SERVER_IP>`.
- Agents don't have passwordless sudo. When something needs root, give me the exact
  command to run instead of working around it.

## Messages to my phone
- Where the `notify` command exists, `notify "title" "text"` reaches my phone. Send one when I asked to be told, when
  a task I gave you took more than about 15 minutes and is finished, or when you're stuck on something only I can do
  and I'm not in the chat. `-p high` when you need me, `-u <link>` for what a tap should open (thread, PR).
- One message per task, with the result in it ("Import fixed, PR ready"). No progress reports, no private details.
- Only the agent I talk to sends it: not a subagent, and not a thread another agent started.
- If it fails, carry on and say so in your reply.

## Commands you give me
- Use bash. My shell is zsh without interactive comments, so don't put `# comments`
  inside command blocks meant for pasting; explain outside the block.
- My editor is vim. Never suggest nano.

## My setup files
- These global rules, my agent skills and my dotfiles live in one git repo, `~/dev-tools-templates`
  (public). `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.claude/skills/<name>`, `~/.zshrc`,
  `~/.config/tmux/tmux.conf` and similar are symlinks into it (GNU Stow), so editing them edits
  the repo.
- When I ask to change a global rule, skill or config, or say a preference should hold for every
  project, change it in that repo, then commit and push there, following that repo's AGENTS.md
  (including its public-safety check). Project-specific rules go in the project's own AGENTS.md.
