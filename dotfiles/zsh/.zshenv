# Read by every zsh, including scripts and coding agents' shells: environment only, no output.
typeset -U path PATH
path=("$HOME/.local/bin" "$HOME/.local/scripts" $path)
[[ -d $HOME/.local/share/mise/shims ]] && path+=("$HOME/.local/share/mise/shims")
export PATH
