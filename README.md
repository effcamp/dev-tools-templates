# dev-tools-templates

My dev setup in one place: dotfiles, tools, rules and skills for coding agents, and a
[Copier](https://copier.readthedocs.io/) template for new projects. Nothing in here is specific to
one machine, so it works on any Linux or WSL box.

| Folder | What | Where it ends up |
|---|---|---|
| `dotfiles/tmux` | tmux settings | `~/.config/tmux/tmux.conf` |
| `dotfiles/nvim`, `dotfiles/vim` | Neovim and plain Vim settings | `~/.config/nvim`, `~/.vimrc` |
| `dotfiles/git` | shared git settings and global ignore (no name or email) | `~/.config/git/` |
| `dotfiles/shell` | aliases and helpers for bash and zsh | sourced from `~/.bashrc` / `~/.zshrc` |
| `tools/apt-packages.txt` | command-line tools | `./install.sh --packages` |
| `ai/rules/AGENTS.md` | global rules for every coding agent | `~/.claude/CLAUDE.md` (and any `~/.claude-*/`), `~/.codex/AGENTS.md` |
| `ai/skills/` | agent skills, e.g. `claim-issue` | `~/.claude/skills/`, `~/.agents/skills/` (Codex) |
| `copier.yml`, `template/` | template for new repos | `copier copy` |

## Set up a machine

```bash
git clone https://github.com/effcamp/dev-tools-templates.git ~/dev-tools-templates
~/dev-tools-templates/install.sh
```

Everything is linked, not copied, so `git pull` in the clone updates every machine. Files that
already exist are skipped and listed; `./install.sh --force` moves them aside (`<file>.bak-<date>`)
and links instead. `--packages` also installs `tools/apt-packages.txt` with apt.

Name, email and per-account git settings stay in each machine's own `~/.gitconfig`. Git reads
that after `~/.config/git/config`, so it wins where both set something.

## Start a new project

Needs [Copier](https://copier.readthedocs.io/) (`uv tool install copier` or `pipx install copier`).

```bash
copier copy gh:effcamp/dev-tools-templates my-project
```

It asks for a name, the GitHub owner, the language (none, Rust, TypeScript) and whether the repo
will be public. Every project gets `AGENTS.md` + `CLAUDE.md` (agent rules, issue workflow), CI,
`.editorconfig` and `.gitignore`. Later, `copier update` inside the project pulls in template
changes. Template versions are git tags (`v0.1.0`, ...); tag a release after changing `template/`.

## Keep it public-safe

This repo is public. Before pushing, check that nothing private slipped in: no hostnames, IP
addresses, email addresses, tokens or account names. Machine-specific setup lives in a separate,
private repo.

## Licence

MIT
