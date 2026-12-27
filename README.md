# dev-tools-templates

My dev setup in one place: dotfiles, tools, rules and skills for coding agents, and a
[Copier](https://copier.readthedocs.io/) template for new projects. Nothing in here is specific to
one machine, so it works on any Debian/Ubuntu box or WSL.

Configs are managed with [GNU Stow](https://www.gnu.org/software/stow/): every folder in
`dotfiles/` and `ai/` is a Stow package laid out like the folder it goes into.

| Package | What |
|---|---|
| `dotfiles/zsh` | `~/.zshenv` (PATH, for every zsh) and `~/.zshrc` (interactive: zinit plugins, fzf, zoxide, starship, `y` for yazi, `s` for sesh) |
| `dotfiles/bash` | `~/.config/bash/rc.sh`, sourced from `~/.bashrc`, for plain bash sessions |
| `dotfiles/tmux` | tmux config, toggle-terminal script (prefix + Ctrl-j), sesh picker (prefix + T) |
| `dotfiles/sesh` | sesh picker config: running sessions, git repos in `~/projects` and `~/1repos`, zoxide folders. Ctrl-f or `s` in the shell |
| `dotfiles/git` | shared git settings and global ignore (no name or email) |
| `dotfiles/lazygit`, `dotfiles/vim` | their configs |
| `ai/claude` | global agent rules (`CLAUDE.md`) and skills, into `~/.claude` and every `~/.claude-*` |
| `ai/codex` | the same rules as `~/.codex/AGENTS.md` (a link to `ai/claude/CLAUDE.md`) |
| `ai/gemini` | the same rules as `~/.gemini/GEMINI.md` for Antigravity (`agy`) |
| `ai/agents` | the same skills in `~/.agents/skills` (Codex, Antigravity) |

No Neovim config yet: plain Neovim is used as the editor until one is added.

## Set up a machine

```bash
git clone https://github.com/effcamp/dev-tools-templates.git ~/dev-tools-templates
~/dev-tools-templates/install.sh --packages
```

- `--packages` installs `tools/apt-packages.txt` with apt (skipping any your distro lacks) and
  `tools/mise-tools.txt` (yazi, uv, sesh) with [mise](https://mise.jdx.dev/), plus Copier.
  Leave it out to only link the configs.
- Files are linked with `stow --no-folding`: only files become links, folders stay real, so a
  program writing into `~/.config/...` never writes into this repo.
- A package with an existing file in the way is skipped and listed. Compare, then run
  `./install.sh --force` to move those files aside (`<file>.bak-<date>`) and link.
- `git pull` in the clone updates every linked config. After adding or removing files, run
  `./install.sh` again (it restows). Update a machine: `git -C ~/dev-tools-templates pull && ~/dev-tools-templates/install.sh`.
- Agents working in this repo follow [AGENTS.md](AGENTS.md).
- Machine-specific settings stay outside the repo: `~/.gitconfig` (name, email, per-account
  includes; git reads it after `~/.config/git/config`, so it wins), `~/.profile` or `~/.zshenv.local`
  (environment) and `~/.zshrc.local` (interactive zsh).
- zsh as login shell: `chsh -s "$(command -v zsh)"`.

### Shells and coding agents

Agents run commands in shells too, and personal shell tweaks can trip them up: `cd` replaced
by zoxide jumps somewhere else when a folder doesn't exist, `ls --color=always` puts escape codes
into output they parse, and an exported `GIT_EDITOR` overrides Claude Code's `GIT_EDITOR=true`,
so a rebase would hang waiting for an editor. So:

- `~/.zshenv` (read by every zsh) only sets the environment: it loads `~/.profile`, where
  installers like rustup put their setup, so zsh and agents running zsh find the same tools as bash.
- `~/.zshrc` and `~/.config/bash/rc.sh` stop right away in non-interactive shells and when
  `CLAUDECODE`, any `CODEX_*` variable or `TERM=dumb` is set. Agents get a plain shell with the
  right PATH; you get everything else.
- `GIT_EDITOR` and git's `core.editor` are never set; git falls back to `$VISUAL`/`$EDITOR`.

### Add a config

Put it under `dotfiles/<program>/` at the path it has relative to `~` (e.g.
`dotfiles/yazi/.config/yazi/yazi.toml`) and run `./install.sh`.

### Add a skill

Create `ai/claude/skills/<name>/SKILL.md`, then let Codex and Antigravity see it too:

```bash
ln -s ../../claude/skills/<name> ai/agents/skills/<name>
./install.sh
```

Worth knowing about:

- `local-workshop`: a repo that stays on one machine, for several agents at once: a task board, a gate that tests before `main`
  moves, and a release with a way back. The scripts are in its `files/` folder, with their tests:
  `cd ai/claude/skills/local-workshop/files && python3 -B -m unittest discover -s workshop -t .`
- `ping-me`: a message on your phone when the work is done or an agent needs you. It needs a `notify "title" "text"`
  command on the machine, which is yours to provide (e.g. a small script around [ntfy](https://ntfy.sh)).
- `game-modding`: how to mod a single-player game and let robots test it in the real game.
- `ci-fast-again`: slow CI and deploys on your own runners made fast again: what to measure, in which order to fix it, and a
  script for the numbers (`ci-metrics.py`, no dependencies).

## Start a new project

For a repo on GitHub. For one that never leaves your machine, ask an agent to use the `local-workshop` skill instead.

```bash
copier copy gh:effcamp/dev-tools-templates my-project
```

It asks for a name, the GitHub owner, the language (none, Rust, TypeScript) and whether the repo
will be public. Every project gets `AGENTS.md` + `CLAUDE.md` (agent rules, issue workflow), CI,
`.editorconfig` and `.gitignore`. Later, `copier update` inside the project pulls in template
changes. Template versions are git tags (`v0.1.0`, ...); tag a release after changing `template/`.

## Keep it public-safe

This repo is public. Because configs are linked, edits made through `~` (by you or an agent)
land in this repo's working tree. Before committing, check that nothing private slipped in: no
hostnames, IP addresses, email addresses, tokens or account names. Machine-specific setup lives
in a separate, private repo.

## Licence

MIT
