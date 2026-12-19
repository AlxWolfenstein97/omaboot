#!/usr/bin/env bash
#
# Menu + cache/state. Clears ### omaboot Limine color block in this TTY (sudo)
# + optional y/N pkg drop. --yes does both inline (no prompts). Prompts stay in this TTY.
# Omarchy's plugin remove does not run this script.
#
set -euo pipefail

assume_yes=0
for arg in "$@"; do
  case $arg in --yes|-y) assume_yes=1 ;; esac
done

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$here/bin/oma-update-notice" --disarm io.github.alxwolfenstein97.omaboot >/dev/null 2>&1 || true
[[ $(readlink "$HOME/.local/bin/omaboot" 2>/dev/null) == "$here/bin/omaboot" ]] && rm -f "$HOME/.local/bin/omaboot"
plugin_id="io.github.alxwolfenstein97.omaboot"
state="$HOME/.local/state/omarchy/omaboot"
cache="$HOME/.cache/omarchy/omaboot"
menu_lock="$HOME/.local/state/omarchy/style-extenders/menu.lock"

note() { printf 'omaboot: %s\n' "$1"; }

reset_limine_paint() {
  local backend
  backend="$(omarchy-boot-backend 2>/dev/null || echo unknown)"
  if [[ $backend == limine ]]; then
    if "$here/bin/omaboot" clear; then
      note "Omarchy default Limine colors restored"
    else
      note "clear failed — limine.conf may still have ### omaboot markers"
    fi
  else
    "$here/bin/omaboot" clear >/dev/null 2>&1 || true
    note "Limine paint skipped — boot backend is ${backend}; OmaBoot only patches Limine"
  fi
}

try_pkg_drop() {
  # Best-effort: drop packages we may have pulled. If something else still
  # needs them, pacman refuses and we leave them — that is fine.
  local pkg
  for pkg in "$@"; do
    pacman -Q "$pkg" &>/dev/null || continue
    if command -v omarchy >/dev/null 2>&1 && omarchy pkg drop "$pkg"; then
      note "dropped $pkg"
    else
      note "kept $pkg (still required elsewhere or drop failed — fine)"
    fi
  done
}

ask_pkg_drop() {
  # Interactive — prompts in this terminal (this TTY).
  local -a have=()
  local pkg a req
  for pkg in "$@"; do
    pacman -Q "$pkg" &>/dev/null && have+=("$pkg")
  done
  ((${#have[@]})) || return 0
  note "optional package drops — n / Enter keeps; pacman may refuse if still required"
  for pkg in "${have[@]}"; do
    case $pkg in
      python-pillow)
        note "python-pillow — Appearance carousel mockups (shared); Lutris needs it too"
        req=$(pacman -Qi python-pillow 2>/dev/null | awk -F': ' '/^Required By/{print $2}')
        note "  pacman Required By: ${req:-none}"
        ;;
      python-numpy)
        note "python-numpy — OmaCursor Adwaita remaps"
        req=$(pacman -Qi python-numpy 2>/dev/null | awk -F': ' '/^Required By/{print $2}')
        note "  pacman Required By: ${req:-none}"
        ;;
      adw-gtk-theme)
        note "adw-gtk-theme — GTK theme Chroma paints over"
        ;;
      *)
        note "package: $pkg"
        ;;
    esac
    read -r -p "Drop $pkg? [y/N] " a || a=
    case $a in
      [yY]|[yY][eE][sS]) try_pkg_drop "$pkg" ;;
      *) note "kept $pkg" ;;
    esac
  done
}



export OMABOOT_PLUGIN_DIR="$here"

mkdir -p "$state"
touch "$state/uninstalled"
if command -v omarchy >/dev/null 2>&1; then
  omarchy plugin disable "$plugin_id" >/dev/null 2>&1 || true
fi

mkdir -p "$(dirname "$menu_lock")"
(
  flock 9
  "$here/bin/omaboot" uninstall-menu || true
) 9>"$menu_lock"

rm -rf "$cache"
mapfile -t pkgs_we_pulled < <(grep -v '^[[:space:]]*$' "$state/pkgs-installed" 2>/dev/null || true)
find "$state" -mindepth 1 ! -name uninstalled -delete 2>/dev/null || true
touch "$state/uninstalled"
note "cleared state/cache (tombstone left so quiet install cannot resurrect)"

omarchy-shell -q omarchy.menu refresh >/dev/null 2>&1 || true
omarchy-shell -q shell rescanPlugins >/dev/null 2>&1 || true

if (( assume_yes )); then
  note "full wipe (--yes): resetting Limine paint inline"
  reset_limine_paint
  if ((${#pkgs_we_pulled[@]})); then
    note "full wipe (--yes): dropping only packages this install recorded pulling"
    try_pkg_drop "${pkgs_we_pulled[@]}"
  else
    note "no package ledger — skipping pkg drop (nothing this install recorded pulling)"
  fi
else
  note "resetting Limine paint (may prompt for sudo)"
  reset_limine_paint
  if ((${#pkgs_we_pulled[@]})); then
    ask_pkg_drop "${pkgs_we_pulled[@]}"
  else
    note "no package ledger — skipping pkg drop (nothing this install recorded pulling)"
  fi
fi

note "done — no omaboot menu left"
if (( assume_yes )); then
  note "full wipe (--yes): removing plugin $plugin_id"
  if command -v omarchy >/dev/null 2>&1; then
    # Leave the tree before Omarchy deletes it out from under us.
    cd "${HOME:-/}" || cd /
    omarchy plugin remove "$plugin_id" --yes \
      || note "plugin remove failed — try: omarchy plugin remove $plugin_id --yes"
  else
    note "omarchy CLI missing — delete by hand: $here"
  fi
else
  note "plugin files remain at $here until you omit/remove the plugin"
  note "  omarchy plugin remove $plugin_id"
fi

exit 0
