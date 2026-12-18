# Sourced by ~/.bashrc and ~/.zshrc (install.sh adds the line). Works in bash and zsh.
export EDITOR=vim
export VISUAL=vim
alias ll='ls -lah'
alias gs='git status -sb'

t() { tmux new-session -A -s "${1:-main}"; }
