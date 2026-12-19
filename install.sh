#!/usr/bin/env bash
# Link the dotfiles, agent rules and skills into $HOME with GNU Stow. Safe to run again.
#
#   ./install.sh              stow everything; packages with files already in the way are skipped
#   ./install.sh --force      move files in the way aside (to <file>.bak-<date>), then stow
#   ./install.sh --packages   first install the tools (apt + mise; asks for sudo)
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
list() { grep -vE '^[[:space:]]*(#|$)' "$1"; }
STAMP="$(date +%Y%m%d-%H%M%S)"
SKIPPED=()

if [ "$PACKAGES" = 1 ]; then
  say "Packages (apt)"
  if command -v apt-get >/dev/null; then
    sudo apt-get update -q
    want=() missing=()
    while read -r p; do
      if [ -n "$(apt-cache policy "$p" 2>/dev/null | awk '/Candidate:/ && $2 != "(none)" {print $2}')" ]; then
        want+=("$p")
      else
        missing+=("$p")
      fi
    done < <(list "$REPO/tools/apt-packages.txt")
    sudo apt-get install -y -q "${want[@]}"
    [ ${#missing[@]} -eq 0 ] || echo "   not in this distro's apt, install another way: ${missing[*]}"
  else
    echo "   no apt-get here; install tools/apt-packages.txt by hand"
  fi

  say "Tools (mise)"
  MISE="$(command -v mise || echo "$HOME/.local/bin/mise")"
  [ -x "$MISE" ] || curl -fsSL https://mise.run | sh
  list "$REPO/tools/mise-tools.txt" | xargs "$MISE" use -g -q
  "$MISE" exec uv -- uv tool install -q copier 2>/dev/null || echo "   copier: already installed or uv missing"
fi

command -v stow >/dev/null || { echo "GNU Stow isn't installed. Run ./install.sh --packages, or: sudo apt install stow" >&2; exit 1; }

# Stow one package into a target folder. Files already in the way (not our links) stop the
# package, unless --force, which moves them aside first.
stow_pkg() {
  local dir="$1" pkg="$2" target="$3" rel src dest blocked=()
  mkdir -p "$target"
  while IFS= read -r rel; do
    src="$dir/$pkg/$rel"
    dest="$target/$rel"
    if [ -e "$dest" ] || [ -L "$dest" ]; then
      [ "$(readlink -f "$dest")" = "$(readlink -f "$src")" ] || blocked+=("$dest")
    fi
  done < <(cd "$dir/$pkg" && find . -mindepth 1 \( -type f -o -type l \) -printf '%P\n')
  if [ ${#blocked[@]} -gt 0 ]; then
    if [ "$FORCE" = 1 ]; then
      for dest in "${blocked[@]}"; do
        mv "$dest" "$dest.bak-$STAMP"
        echo "   moved old $dest to $dest.bak-$STAMP"
      done
    else
      echo "   skipped $pkg -> ${target/#$HOME/\~} (in the way: ${blocked[*]/#$HOME/\~})"
      SKIPPED+=("$pkg")
      return 0
    fi
  fi
  stow --no-folding --restow --dir "$dir" --target "$target" "$pkg"
  echo "   $pkg -> ${target/#$HOME/\~}"
}

say "Dotfiles"
for pkg in "$REPO"/dotfiles/*/; do
  stow_pkg "$REPO/dotfiles" "$(basename "$pkg")" "$HOME"
done

say "bash: source ~/.config/bash/rc.sh from ~/.bashrc"
if [ ! -e "$HOME/.bashrc" ]; then
  echo "   no ~/.bashrc, skipped"
elif grep -q '>>> dev-tools-templates >>>' "$HOME/.bashrc"; then
  echo "   already set up"
else
  printf '\n# >>> dev-tools-templates >>>\n[ -f ~/.config/bash/rc.sh ] && . ~/.config/bash/rc.sh\n# <<< dev-tools-templates <<<\n' >> "$HOME/.bashrc"
  echo "   added"
fi

say "Agent rules and skills"
for d in "$HOME/.claude" "$HOME"/.claude-*/; do
  [ "$d" = "$HOME/.claude" ] || [ -d "$d" ] || continue
  stow_pkg "$REPO/ai" claude "${d%/}"
done
stow_pkg "$REPO/ai" codex "$HOME/.codex"
stow_pkg "$REPO/ai" gemini "$HOME/.gemini"
stow_pkg "$REPO/ai" agents "$HOME/.agents"

say "Done"
if [ ${#SKIPPED[@]} -gt 0 ]; then
  echo "Skipped because files were in the way: ${SKIPPED[*]}"
  echo "Compare them with this repo, then run ./install.sh --force (old files are kept as .bak)."
fi
echo "Machine-specific settings stay outside the repo: ~/.gitconfig (name, email, accounts), ~/.zshrc.local."
command -v zsh >/dev/null && [ "$(basename "${SHELL:-}")" != zsh ] && echo "To make zsh your login shell: chsh -s $(command -v zsh)"
exit 0
