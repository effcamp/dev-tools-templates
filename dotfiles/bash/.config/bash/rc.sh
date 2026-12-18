# Extra bash settings, sourced from ~/.bashrc (install.sh adds the line).
# Kept small: zsh is the main shell, this makes plain bash sessions feel similar.

case ":$PATH:" in *":$HOME/.local/scripts:"*) ;; *) PATH="$HOME/.local/scripts:$PATH" ;; esac

# Coding agents get a plain shell: no aliases, no `cd` replacement (see ~/.zshrc for why).
[[ $- == *i* ]] || return
[[ -n $CLAUDECODE || -n $(compgen -v CODEX_) || $TERM == dumb ]] && return

has() { command -v "$1" >/dev/null 2>&1; }

if has nvim; then
  export EDITOR=nvim
  alias vim='nvim'
else
  export EDITOR=vim
fi
export VISUAL=$EDITOR

alias ls='ls --color=auto'
alias ll='ls -la --color=auto'
alias c='clear'
alias lg='lazygit'
alias s='sesh picker'

y() {
  local tmp cwd
  tmp="$(mktemp -t "yazi-cwd.XXXXXX")"
  yazi "$@" --cwd-file="$tmp"
  if cwd="$(command cat -- "$tmp")" && [ -n "$cwd" ] && [ "$cwd" != "$PWD" ]; then
    builtin cd -- "$cwd"
  fi
  rm -f -- "$tmp"
}

bind -x '"\C-f": tmux-sessionizer'
has fzf && eval "$(fzf --bash)"
has zoxide && eval "$(zoxide init --cmd cd bash)"
has sesh && eval "$(sesh completion bash)"
