# Interactive zsh config. PATH lives in ~/.zshenv so every zsh gets it.
# Machine-specific settings go in ~/.zshrc.local (not in this repo).

# Coding agents get a plain shell: no aliases, no `cd` replacement, no plugins.
# Claude Code sets CLAUDECODE and reads this file to copy your shell setup; Codex sets CODEX_*;
# many tools use TERM=dumb. Non-interactive shells (scripts, `zsh -c`, `zsh -lc`) stop here too.
[[ -o interactive ]] || return
[[ -n $CLAUDECODE || -n ${(k)parameters[(I)CODEX_*]} || $TERM == dumb ]] && return

has() { (( $+commands[$1] )); }

# Editor: Neovim when it's there, otherwise Vim. GIT_EDITOR is left alone on purpose.
if has nvim; then
  export EDITOR=nvim
  alias vim='nvim'
else
  export EDITOR=vim
fi
export VISUAL=$EDITOR

# Mise: real tool paths (and per-project versions) on each prompt. ~/.zshenv has the shims.
has mise && eval "$(mise activate zsh)"

# Plugins via zinit, cloned on first start.
ZINIT_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}/zinit/zinit.git"
if [[ ! -d $ZINIT_HOME ]]; then
  mkdir -p "$(dirname "$ZINIT_HOME")"
  git clone https://github.com/zdharma-continuum/zinit.git "$ZINIT_HOME"
fi
source "${ZINIT_HOME}/zinit.zsh"

zinit light zsh-users/zsh-completions
zinit light trystan2k/zsh-tab-title
zinit snippet OMZP::git
zinit snippet OMZP::sudo
zinit snippet OMZP::command-not-found
has kubectl && zinit snippet OMZP::kubectl
has kubectx && zinit snippet OMZP::kubectx
has aws && zinit snippet OMZP::aws

# Completion first, then fzf-tab, then the widget-wrapping plugins, syntax highlighting last
# (the order those plugins document).
autoload -Uz compinit && compinit
zinit cdreplay -q
zinit light Aloxaf/fzf-tab
zinit light zsh-users/zsh-autosuggestions
zinit light zsh-users/zsh-syntax-highlighting

# Options
setopt interactive_comments
HISTSIZE=50000
HISTFILE=~/.zsh_history
SAVEHIST=$HISTSIZE
HISTDUP=erase
setopt appendhistory sharehistory hist_ignore_space hist_ignore_all_dups \
  hist_save_no_dups hist_ignore_dups hist_find_no_dups

# Keys
bindkey -e
bindkey '^[[1;5A' history-search-backward
bindkey '^[[1;5B' history-search-forward
bindkey '^[w' kill-region
bindkey '^[[1;5C' forward-word
bindkey '^[[1;5D' backward-word
bindkey '^@' autosuggest-accept
bindkey '^[f' autosuggest-accept
bindkey -s '^f' 'sesh picker -d\n'

# Completion styling
has dircolors && eval "$(dircolors -b)"
zstyle ':completion:*' matcher-list 'm:{a-z}={A-Za-z}'
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"
zstyle ':completion:*' menu no
zstyle ':fzf-tab:complete:cd:*' fzf-preview 'ls --color=always $realpath'
zstyle ':fzf-tab:complete:__zoxide_z:*' fzf-preview 'ls --color=always $realpath'

# Aliases
alias ls='ls --color=auto'
alias ll='ls -la --color=auto'
alias c='clear'
alias lg='lazygit'
has lazydocker && alias lzd='lazydocker'
alias s='sesh picker -d'

# y: open yazi, and cd to wherever you were when you quit it.
y() {
  local tmp="$(mktemp -t "yazi-cwd.XXXXXX")" cwd
  yazi "$@" --cwd-file="$tmp"
  if cwd="$(command cat -- "$tmp")" && [[ -n $cwd && $cwd != $PWD ]]; then
    builtin cd -- "$cwd"
  fi
  rm -f -- "$tmp"
}

# Tool integrations, each only if installed.
if [[ -f ~/.fzf.zsh ]]; then
  source ~/.fzf.zsh
elif has fzf; then
  source <(fzf --zsh)
fi
has zoxide && eval "$(zoxide init --cmd cd zsh)"
has uv && eval "$(uv generate-shell-completion zsh)"
has uvx && eval "$(uvx --generate-shell-completion zsh)"
has sesh && eval "$(sesh completion zsh)"

export NVM_DIR="$HOME/.nvm"
[[ -s $NVM_DIR/nvm.sh ]] && source "$NVM_DIR/nvm.sh"
if [[ -d $HOME/.bun ]]; then
  export BUN_INSTALL="$HOME/.bun"
  path+=("$BUN_INSTALL/bin")
  [[ -s $HOME/.bun/_bun ]] && source "$HOME/.bun/_bun"
fi

[[ -f ~/.zshrc.local ]] && source ~/.zshrc.local

has starship && eval "$(starship init zsh)"
