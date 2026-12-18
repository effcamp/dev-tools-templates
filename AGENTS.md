# dev-tools-templates

Public repo with my dotfiles, global coding-agent rules and skills, and a Copier template for new
projects. Each machine clones it to `~/dev-tools-templates` and runs `./install.sh`, which links
everything into `~` with GNU Stow (`--no-folding`: files are links, folders stay real).

## One source for each thing
- `dotfiles/<package>/` mirrors `$HOME` (e.g. `dotfiles/tmux/.config/tmux/tmux.conf`).
- `ai/claude/CLAUDE.md` is the only global rules file. `ai/codex/AGENTS.md` is a symlink to it,
  and both Claude accounts link to it. Edit only `ai/claude/CLAUDE.md`.
- Skills live in `ai/claude/skills/<name>/`. A new skill also needs the Codex link:
  `ln -s ../../claude/skills/<name> ai/agents/skills/<name>`.
- `copier.yml` + `template/`: the project template. After changing it, tag a new version
  (`git tag -a vX.Y.Z -m vX.Y.Z && git push --tags`) so `copier update` picks it up.
- `tools/apt-packages.txt`, `tools/mise-tools.txt`: tools installed by `./install.sh --packages`.

## After a change
- Edits to existing files take effect right away (they're linked). Added, moved or removed files
  need `./install.sh` again (it restows). Other machines: `git pull` then `./install.sh`.
- Keep `install.sh` safe to rerun. Test it in a throwaway home: `HOME=$(mktemp -d) ./install.sh`.
- Shell configs: `.zshenv` holds environment only. Keep the early `return` for agents and
  non-interactive shells at the top of `.zshrc` and `bash/.config/bash/rc.sh`. Never set
  `GIT_EDITOR` or git's `core.editor`; never alias `ls` to `--color=always`.

## This repo is public
- Commit straight to `main` and push; no PRs needed here.
- Before every commit, read `git diff --cached`. Keep out hostnames, domains, IP addresses, email
  addresses, tokens, account names and usernames (including inside paths like `/home/<user>`).
  Machine-specific values belong in `~/.gitconfig`, `~/.zshrc.local` or the private bootstrap repo.
- Files edited through the links in `~` (by me or an agent, e.g. "remember this" in Claude Code)
  show up here as uncommitted changes. Review them like any other diff.
