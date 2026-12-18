#!/usr/bin/env bash
# Link these dotfiles, agent rules and skills into $HOME. Safe to run again.
#
#   ./install.sh              link everything, skip files that already exist
#   ./install.sh --force      move existing files aside (to <file>.bak-<date>) and link
#   ./install.sh --packages   also apt-get install tools/apt-packages.txt (asks for sudo)
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
FORCE=0
PACKAGES=0
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=1 ;;
    --packages) PACKAGES=1 ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done
say() { printf '\n==> %s\n' "$*"; }
STAMP="$(date +%Y%m%d-%H%M%S)"
SKIPPED=0

link() {
  local src="$REPO/$1" dest="$2"
  mkdir -p "$(dirname "$dest")"
  if [ -L "$dest" ]; then
    ln -sfn "$src" "$dest"
  elif [ -e "$dest" ]; then
    if [ "$FORCE" = 1 ]; then
      mv "$dest" "$dest.bak-$STAMP"
      echo "   moved old $dest to $dest.bak-$STAMP"
      ln -s "$src" "$dest"
    else
      echo "   skipped $dest (already exists; --force moves it aside)"
      SKIPPED=1
      return 0
    fi
  else
    ln -s "$src" "$dest"
  fi
  echo "   $dest -> $1"
}

if [ "$PACKAGES" = 1 ]; then
  say "Packages"
  if command -v apt-get >/dev/null; then
    grep -vE '^\s*(#|$)' "$REPO/tools/apt-packages.txt" | xargs sudo apt-get install -y -q
  else
    echo "   no apt-get here; install tools/apt-packages.txt by hand"
  fi
fi

say "Dotfiles"
link dotfiles/tmux/tmux.conf "$HOME/.config/tmux/tmux.conf"
link dotfiles/nvim           "$HOME/.config/nvim"
link dotfiles/vim/vimrc      "$HOME/.vimrc"
link dotfiles/git/config     "$HOME/.config/git/config"
link dotfiles/git/ignore     "$HOME/.config/git/ignore"

say "Shell (bash and zsh source dotfiles/shell/rc.sh)"
for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
  [ -e "$rc" ] || continue
  if grep -q '>>> dev-tools-templates >>>' "$rc"; then
    echo "   $rc already set up"
  else
    printf '\n# >>> dev-tools-templates >>>\n[ -f "%s/dotfiles/shell/rc.sh" ] && . "%s/dotfiles/shell/rc.sh"\n# <<< dev-tools-templates <<<\n' \
      "$REPO" "$REPO" >> "$rc"
    echo "   added to $rc"
  fi
done

say "Agent rules and skills"
CLAUDE_DIRS=("$HOME/.claude")
for d in "$HOME"/.claude-*/; do
  [ -d "$d" ] && CLAUDE_DIRS+=("${d%/}")
done
for d in "${CLAUDE_DIRS[@]}"; do
  link ai/rules/AGENTS.md "$d/CLAUDE.md"
done
link ai/rules/AGENTS.md "$HOME/.codex/AGENTS.md"
for skill in "$REPO"/ai/skills/*/; do
  name="$(basename "$skill")"
  for d in "${CLAUDE_DIRS[@]}"; do
    link "ai/skills/$name" "$d/skills/$name"
  done
  link "ai/skills/$name" "$HOME/.agents/skills/$name"
done

say "Done"
if [ "$SKIPPED" = 1 ]; then
  echo "Some files were skipped because they already exist. Compare them with this repo,"
  echo "then run ./install.sh --force to replace them (the old ones are kept as .bak files)."
fi
echo "Machine-specific git settings (name, email, per-account includes) stay in ~/.gitconfig."
