# Extra bash settings, sourced from ~/.bashrc (install.sh adds the line).
# Kept small: zsh is the main shell, this makes plain bash sessions feel similar.

has() { command -v "$1" >/dev/null 2>&1; }

case ":$PATH:" in *":$HOME/.local/scripts:"*) ;; *) PATH="$HOME/.local/scripts:$PATH" ;; esac

if has nvim; then
  export EDITOR=nvim
  alias vim='nvim'
else
  export EDITOR=vim
fi
export VISUAL=$EDITOR
export GIT_EDITOR=$EDITOR

alias ll='ls -la --color'
alias c='clear'
alias lg='lazygit'

y() {
  local tmp cwd
  tmp="$(mktemp -t "yazi-cwd.XXXXXX")"
  yazi "$@" --cwd-file="$tmp"
  if cwd="$(command cat -- "$tmp")" && [ -n "$cwd" ] && [ "$cwd" != "$PWD" ]; then
    builtin cd -- "$cwd"
  fi
  rm -f -- "$tmp"
}

if [[ $- == *i* ]]; then
  bind -x '"\C-f": tmux-sessionizer'
  has fzf && eval "$(fzf --bash)"
  has zoxide && eval "$(zoxide init --cmd cd bash)"
fi
