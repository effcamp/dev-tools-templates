# Read by every zsh, including scripts and coding agents' shells: environment only, no output.

# Installers (rustup, SDKs, ...) add their setup to ~/.profile, which only sh and bash read.
# Load it here too so zsh, and agents running zsh, get the same tools. The Debian/Ubuntu
# ~/.profile only sources ~/.bashrc under bash, so this doesn't pull in bash settings.
[[ -f ~/.profile ]] && emulate sh -c '. ~/.profile'

typeset -U path PATH
path=("$HOME/.local/bin" $path)
[[ -d $HOME/.local/share/mise/shims ]] && path+=("$HOME/.local/share/mise/shims")
export PATH

# Machine-specific environment that isn't in ~/.profile.
[[ -f ~/.zshenv.local ]] && source ~/.zshenv.local
