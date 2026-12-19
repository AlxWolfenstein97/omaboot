#!/usr/bin/env bash
# Lightweight self-check for OmaBoot (no sudo, no live /boot writes).
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fail=0
pass() { printf 'ok  %s\n' "$1"; }
bad()  { printf 'FAIL %s\n' "$1"; fail=1; }

[[ -x $here/bin/omaboot ]] || bad "omaboot not executable"
[[ -x $here/bin/omaboot-switcher ]] || bad "omaboot-switcher not executable"
[[ -f $here/manifest.json ]] || bad "manifest.json missing"
[[ -f $here/lib/omaboot.py ]] || bad "lib/omaboot.py missing"

# Real Omarchy, saved before the fixtures below replace OMARCHY_PATH.
real_omarchy="${OMARCHY_PATH:-/usr/share/omarchy}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

if [[ -x $real_omarchy/bin/omarchy-theme-color && -f $real_omarchy/default/limine/limine.conf ]]; then
  if out=$(python3 "$here/tests/parity.py" "$real_omarchy" "$here/lib" "$tmp/parity" 2>&1); then
    pass "boot palette matches Omarchy's terminals, stock menu and catppuccin/limine ($(grep -c '^ok' <<<"$out") checks)"
  else
    grep '^FAIL' <<<"$out" || printf '%s\n' "$out" | tail -5
    bad "boot palette parity"
  fi
else
  printf 'skip boot palette parity (no Omarchy at %s)\n' "$real_omarchy"
fi

# The picture is what Limine draws: real VM screenshots, pixel for pixel.
if [[ -x $real_omarchy/bin/omarchy-theme-color ]]; then
  if out=$(python3 "$here/tests/limine_screen.py" "$real_omarchy" "$here/lib" "$tmp/screen" 2>&1); then
    pass "the menu picture matches real Limine pixel for pixel ($(grep -c '^ok' <<<"$out") themes)"
  else
    grep '^FAIL' <<<"$out" || printf '%s\n' "$out" | tail -5
    bad "Limine screen"
  fi
else
  printf 'skip Limine screen (no Omarchy at %s)\n' "$real_omarchy"
fi
for f in "$here"/tools/vm/omavm "$here"/tools/vm/shoot-*; do bash -n "$f" || bad "syntax: $f"; done
python3 -c "import json,sys; [json.load(open(f)) for f in sys.argv[1:]]" "$here"/tools/vm/*.json && pass "test VM scripts parse"
mkdir -p "$tmp/themes/fixture" "$tmp/state" "$tmp/cache" \
  "$tmp/.config/omarchy/themes" "$tmp/.config/omarchy/extensions" \
  "$tmp/.local/state/omarchy/current"

cat >"$tmp/themes/fixture/colors.toml" <<'EOF'
mode = "dark"
accent = "#FF3D9A"
background = "#0B0618"
foreground = "#F2E8FF"
dark_background = "#070412"
darker_background = "#04020C"
lighter_background = "#1A1030"
muted = "#5A4A78"
selection = "#2A1848"
red = "#FF3355"
green = "#3DFF9A"
yellow = "#FFD400"
blue = "#5B7CFF"
magenta = "#FF3D9A"
cyan = "#00E8FF"
EOF

# Fake limine.conf with custom cmdline (iommu-style extras) that must survive.
cat >"$tmp/limine.conf" <<'EOF'
### Read more at config document: https://github.com/limine-bootloader/limine/blob/trunk/CONFIG.md
#timeout: 3
default_entry: 2
interface_branding: Omarchy Bootloader
interface_branding_color: 9ece6a
interface_help_color: 9ece6a
interface_help_color_bright: 9ece6a
hash_mismatch_panic: no

term_background: 1a1b26
backdrop: 1a1b26

# Terminal colors (Tokyo Night palette)
term_palette: 15161e;f7768e;9ece6a;e0af68;7aa2f7;bb9af7;7dcfff;a9b1d6
term_palette_bright: 414868;f7768e;9ece6a;e0af68;7aa2f7;bb9af7;7dcfff;c0caf5

# Text colors
term_foreground: c0caf5
term_foreground_bright: c0caf5
term_background_bright: 24283b
/+Omarchy
comment: Omarchy
  //linux
  protocol: efi
  path: boot():/EFI/Linux/omarchy_linux.efi
  cmdline: root=PARTUUID=deadbeef rw intel_iommu=on iommu=pt video=efifb:off quiet splash

/EFI fallback
comment: Default EFI loader
protocol: efi
path: boot():/EFI/BOOT/BOOTX64.EFI
EOF

ln -s "$tmp/themes/fixture" "$tmp/.config/omarchy/themes/fixture"
printf 'fixture\n' >"$tmp/.local/state/omarchy/current/theme.name"

export OMABOOT_HOME="$tmp"
export OMABOOT_PLUGIN_DIR="$here"
export OMARCHY_PATH="$tmp"
export OMABOOT_STATE_DIR="$tmp/state"
export OMABOOT_CACHE_DIR="$tmp/cache"
export OMABOOT_LIMINE_CONF="$tmp/limine.conf"

# Force limine backend for the limine-specific behavior tests below.
fakebin="$tmp/fakebin-limine"
mkdir -p "$fakebin"
cat >"$fakebin/omarchy-boot-backend" <<'FAKE'
#!/usr/bin/env bash
if [[ "${1:-}" == "--managed" ]]; then echo "limine"; else echo "limine"; fi
FAKE
chmod +x "$fakebin/omarchy-boot-backend"
export PATH="$fakebin:$PATH"

# Omarchy mounts /boot root-only: an unprivileged stat of limine.conf fails, and a
# Limine machine must still count as supported (found on a real Limine VM).
locked="$tmp/locked-boot"
mkdir -p "$locked"; printf 'timeout: 1\n' >"$locked/limine.conf"; chmod 000 "$locked"
if OMABOOT_LIMINE_CONF="$locked/limine.conf" PYTHONPATH="$here/lib" python3 -c '
import sys, omaboot
ok, reason = omaboot.limine_supported_reason()
sys.exit(0 if ok and omaboot.limine_conf_present() else 1)'; then
  pass "limine supported when /boot is root-only"
else
  bad "limine supported when /boot is root-only"
fi
chmod 700 "$locked"

if "$here/bin/omaboot" list | grep -qx fixture; then
  pass "list discovers fixture"
else
  bad "list discovers fixture"
fi

if "$here/bin/omaboot" set fixture --quiet; then
  pass "set fixture"
else
  bad "set fixture"
fi

grep -q '### omaboot:start' "$tmp/limine.conf" && pass "managed block start" || bad "managed block start"
grep -q '### omaboot:end' "$tmp/limine.conf" && pass "managed block end" || bad "managed block end"
grep -q 'theme: fixture' "$tmp/limine.conf" && pass "theme tag" || bad "theme tag"
grep -q 'interface_branding_color: 3dff9a' "$tmp/limine.conf" && pass "brand green" || bad "brand green"
grep -q 'term_background: 0b0618' "$tmp/limine.conf" && pass "background" || bad "background"
grep -q 'intel_iommu=on iommu=pt' "$tmp/limine.conf" && pass "custom cmdline kept" || bad "custom cmdline kept"
grep -q 'interface_branding: Omarchy Bootloader' "$tmp/limine.conf" && pass "branding text kept" || bad "branding text kept"
grep -q 'default_entry: 2' "$tmp/limine.conf" && pass "default_entry kept" || bad "default_entry kept"
# Stock palette lines should not remain outside the block as duplicates.
stock_outside=$(awk '
  /### omaboot:start/{inblock=1; next}
  /### omaboot:end/{inblock=0; next}
  !inblock && /^term_palette:/ {print}
' "$tmp/limine.conf" | wc -l)
[[ $stock_outside -eq 0 ]] && pass "no duplicate term_palette" || bad "no duplicate term_palette"

# Second apply replaces the one block (not append another).
"$here/bin/omaboot" set fixture --quiet
blocks=$(grep -c '### omaboot:start' "$tmp/limine.conf" || true)
[[ $blocks -eq 1 ]] && pass "single block after re-set" || bad "single block after re-set"

[[ "$(cat "$tmp/state/current")" == "fixture" ]] && pass "state current" || bad "state current"

if python3 -c "from PIL import Image" >/dev/null 2>&1; then
  if "$here/bin/omaboot" preview fixture >/dev/null; then
    [[ -f $tmp/cache/previews/fixture.png ]] && pass "preview png" || bad "preview png"
  else
    bad "preview fixture"
  fi
else
  pass "preview png (skipped: python-pillow not installed)"
fi

# Append-once path: conf with no color keys at all.
cat >"$tmp/limine-bare.conf" <<'EOF'
default_entry: 1
interface_branding: Custom Box
/+OS
  protocol: efi
  path: boot():/EFI/Linux/os.efi
  cmdline: root=UUID=abc rw custom_flag=1
EOF
export OMABOOT_LIMINE_CONF="$tmp/limine-bare.conf"
"$here/bin/omaboot" set fixture --quiet
grep -q '### omaboot:start' "$tmp/limine-bare.conf" && pass "append block when missing" || bad "append block when missing"
grep -q 'custom_flag=1' "$tmp/limine-bare.conf" && pass "bare cmdline kept" || bad "bare cmdline kept"
grep -q 'interface_branding: Custom Box' "$tmp/limine-bare.conf" && pass "custom branding kept" || bad "custom branding kept"

# systemd-boot / unsupported backend: silent no-op (no limine writes)
export OMABOOT_LIMINE_CONF="$tmp/limine-systemdboot.conf"
cat >"$tmp/limine-systemdboot.conf" <<'EOF'
default_entry: 1
/+OS
  protocol: efi
EOF
cp "$tmp/limine-systemdboot.conf" "$tmp/limine-systemdboot.orig"
fakebin="$tmp/fakebin"
mkdir -p "$fakebin"
cat >"$fakebin/omarchy-boot-backend" <<'FAKE'
#!/usr/bin/env bash
if [[ "${1:-}" == "--managed" ]]; then echo "systemd-boot"; else echo "systemd-boot"; fi
FAKE
chmod +x "$fakebin/omarchy-boot-backend"
PATH="$fakebin:$PATH" "$here/bin/omaboot" set fixture --quiet >/dev/null 2>&1 \
  && pass "unsupported backend stays quiet in quiet mode" || bad "unsupported backend stays quiet in quiet mode"
if PATH="$fakebin:$PATH" "$here/bin/omaboot" set fixture >/tmp/omaboot-unsupported.out 2>/tmp/omaboot-unsupported.err; then
  bad "unsupported backend refuses a pick"
else
  grep -q "told you so: this machine starts with systemd-boot" /tmp/omaboot-unsupported.err \
    && pass "unsupported backend tells you why" || bad "unsupported backend tells you why"
fi
PATH="$fakebin:$PATH" python3 -c "import sys; sys.path.insert(0, '$here/lib'); import omaboot; sys.exit(0 if 'systemd-boot' in (omaboot.boot_warning() or '') else 1)" \
  && pass "pictures warn without Limine" || bad "pictures warn without Limine"
cmp -s "$tmp/limine-systemdboot.conf" "$tmp/limine-systemdboot.orig" && pass "unsupported backend leaves limine.conf untouched" || bad "unsupported backend leaves limine.conf untouched"
PATH="$fakebin:$PATH" "$here/bin/omaboot" clear --quiet >/tmp/omaboot-unsupported-clear.out 2>/tmp/omaboot-unsupported-clear.err
cmp -s "$tmp/limine-systemdboot.conf" "$tmp/limine-systemdboot.orig" && pass "unsupported backend clear is no-op" || bad "unsupported backend clear is no-op"
PATH="$fakebin:$PATH" "$here/bin/omaboot" clear >/tmp/omaboot-unsupported-clear-msg.out 2>/tmp/omaboot-unsupported-clear-msg.err
grep -q "unsupported boot backend" /tmp/omaboot-unsupported-clear-msg.err \
  && pass "unsupported backend clear explains no-op" \
  || bad "unsupported backend clear explains no-op"

# restore limine context for final clear test
export OMABOOT_LIMINE_CONF="$tmp/limine-bare.conf"

# clear → Omarchy default Tokyo Night colors, no ### omaboot markers
mkdir -p "$tmp/omarchy/default/limine"
cp /usr/share/omarchy/default/limine/limine.conf "$tmp/omarchy/default/limine/limine.conf" 2>/dev/null \
  || cat >"$tmp/omarchy/default/limine/limine.conf" <<'EOF'
interface_branding_color: 9ece6a
interface_help_color: 9ece6a
interface_help_color_bright: 9ece6a
term_background: 1a1b26
backdrop: 1a1b26
term_palette: 15161e;f7768e;9ece6a;e0af68;7aa2f7;bb9af7;7dcfff;a9b1d6
term_palette_bright: 414868;f7768e;9ece6a;e0af68;7aa2f7;bb9af7;7dcfff;c0caf5
term_foreground: c0caf5
term_foreground_bright: c0caf5
term_background_bright: 24283b
EOF
export OMARCHY_PATH="$tmp/omarchy"
"$here/bin/omaboot" clear --quiet
grep -q '### omaboot:start' "$tmp/limine-bare.conf" && bad "clear left omaboot markers" || pass "clear dropped omaboot markers"
grep -q 'term_background: 1a1b26' "$tmp/limine-bare.conf" && pass "clear restored Omarchy Tokyo Night bg" || bad "clear restored Omarchy Tokyo Night bg"
grep -q 'custom_flag=1' "$tmp/limine-bare.conf" && pass "clear kept cmdline" || bad "clear kept cmdline"
grep -q 'interface_branding: Custom Box' "$tmp/limine-bare.conf" && pass "clear kept branding text" || bad "clear kept branding text"

# Byte-exact restore: a stock limine.conf is Omarchy's template with
# limine-entry-tool's entries appended straight after it. set then clear must
# give back exactly that file (checked on a real Limine VM, Omarchy 4.6.1).
entries='/+Omarchy
  //linux-omarchy
  protocol: linux
  cmdline: root=/dev/mapper/root quiet splash
'
{ cat "$tmp/omarchy/default/limine/limine.conf"; printf '%s' "$entries"; } >"$tmp/limine-stock.conf"
export OMABOOT_LIMINE_CONF="$tmp/limine-roundtrip.conf"
cp "$tmp/limine-stock.conf" "$OMABOOT_LIMINE_CONF"
"$here/bin/omaboot" set fixture --quiet && "$here/bin/omaboot" clear --quiet
cmp -s "$tmp/limine-stock.conf" "$OMABOOT_LIMINE_CONF" \
  && pass "set then clear gives back stock limine.conf byte for byte" \
  || bad "set then clear gives back stock limine.conf byte for byte"

# The user's own header changes survive: a different timeout, an extra
# setting with its comment, in place.
sed 's/^timeout: .*/timeout: 5/' "$tmp/limine-stock.conf" >"$tmp/limine-custom.conf"
if grep -q '^timeout:' "$tmp/limine-custom.conf"; then
  sed -i '/^timeout:/a # mine\nwallpaper_style: centered' "$tmp/limine-custom.conf"
else
  sed -i '1i timeout: 5\n# mine\nwallpaper_style: centered' "$tmp/limine-custom.conf"
fi
cp "$tmp/limine-custom.conf" "$OMABOOT_LIMINE_CONF"
"$here/bin/omaboot" set fixture --quiet && "$here/bin/omaboot" clear --quiet
cmp -s "$tmp/limine-custom.conf" "$OMABOOT_LIMINE_CONF" \
  && pass "set then clear keeps the user's own header settings in place" \
  || bad "set then clear keeps the user's own header settings in place"

# A file left by an older clear (stock colors lumped under OmaBoot's comment)
# is put back in Omarchy's layout.
{ grep -v -E '^(interface_(branding|help)_colou?r|interface_help_colou?r_bright|term_|backdrop)' "$tmp/omarchy/default/limine/limine.conf" || true
  printf '# Terminal colors (Tokyo Night palette — Omarchy default)\n# Restored by omaboot clear / uninstall (not an omaboot managed block).\n'
  grep -E '^(interface_(branding|help)_color|term_|backdrop)' "$tmp/omarchy/default/limine/limine.conf"
  printf '\n%s' "$entries"; } >"$OMABOOT_LIMINE_CONF"
"$here/bin/omaboot" clear --quiet
cmp -s "$tmp/limine-stock.conf" "$OMABOOT_LIMINE_CONF" \
  && pass "clear repairs an older clear's layout" \
  || bad "clear repairs an older clear's layout"

# Hardware-only stock theme gate: Omarchy hides built-ins for other machines
# (anduril-bluechip is ARM-only). The pickers must not offer it on x86 while
# still keeping a user-installed theme that carries the same hardware file.
stock="${OMARCHY_PATH}/themes"
mkdir -p "$stock/stock-ok" "$stock/arm-only" "$tmp/.config/omarchy/themes/user-arm-only"
for theme_dir in "$stock/stock-ok" "$stock/arm-only" "$tmp/.config/omarchy/themes/user-arm-only"; do
  cp "$tmp/.config/omarchy/themes/fixture/colors.toml" "$theme_dir/colors.toml"
done
printf 'anduril,bluechip\n' >"$stock/arm-only/hardware"
printf 'anduril,bluechip\n' >"$tmp/.config/omarchy/themes/user-arm-only/hardware"
listed=$("$here/bin/omaboot" list)
grep -qx 'stock-ok' <<<"$listed" && pass "stock theme listed" || bad "stock theme listed"
grep -qx 'user-arm-only' <<<"$listed" && pass "user hardware theme kept" || bad "user hardware theme kept"
grep -qx 'arm-only' <<<"$listed" && bad "stock hardware theme hidden" || pass "stock hardware theme hidden"

if command -v omarchy >/dev/null 2>&1; then
  if omarchy plugin validate "$here" >/dev/null 2>&1; then
    pass "omarchy plugin validate"
  else
    bad "omarchy plugin validate"
  fi
fi

# Your boot menu: rows as Limine shows them at start, no machine ids kept.
menu_out=$(python3 - "$here/lib" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import omaboot as o
conf = """timeout: 1
/+Omarchy
comment: Omarchy
comment: machine-id=0000 order-priority=50
  //linux-omarchy
  comment: Kernel version: 7.3.6-17-omarchy
  protocol: linux
     //Snapshots
     comment: 2 snapshots
     ///2 | 2026-12-10 21:09:30
     ////linux-omarchy
     protocol: linux
/Windows
protocol: efi
"""
e = o.parse_boot_menu(conf)
rows = [(r["title"], r["folder"], r["open"]) for r in o.boot_menu_rows(e)]
print(rows == [("Omarchy", True, True), ("linux-omarchy", False, False),
               ("Snapshots", True, False), ("Windows", False, False)])
print(all("machine-id" not in x["comment"] for x in e) and e[0]["comment"] == "Omarchy")
PY
)
[[ $menu_out == $'True\nTrue' ]] && pass "reads your boot menu" || bad "reads your boot menu"


# Root: one system command at a time through omakit.as_root, and only from a
# terminal.
! grep -nE '"sudo"' "$here/lib/omaboot.py" | grep -q . \
  && pass "sudo only through omakit.as_root" || bad "sudo outside omakit.as_root"
! grep -nE '/bin/(ba)?sh"|"bash", "-c"|"sh", "-c"' "$here/lib/omaboot.py" | grep -q . \
  && pass "no shell script runs as root" || bad "a shell script is handed to sudo"
no_tty=$(python3 -c "import sys; sys.path.insert(0, '$here/lib'); import omakit; print(omakit.as_root(['true']))" </dev/null 2>&1)
[[ $no_tty == None || $EUID == 0 ]] && pass "no terminal, no sudo" || bad "as_root ran without a terminal: $no_tty"

# Every message names the menu row by its real label.
label=$(grep -oE '"label": "[^"]+"' "$here/lib/omaboot.py" | grep -v Extenders | head -1 | cut -d'"' -f4)
stale=$(grep -rhoE 'Extenders (→|>) [A-Za-z]+( [A-Z][a-z]+)?' "$here" --include=*.sh --include=*.md --include=*.py --include=*.qml \
  | sed -E 's/Extenders (→|>) //' | sort -u | grep -vxF "$label" || true)
[[ -n $label && -z $stale ]] && pass "messages name the menu row \"$label\"" || bad "messages name the menu row \"$label\", not: ${stale//$'\n'/, }"

if (( fail )); then
  echo "omaboot check: FAILED"
  exit 1
fi
echo "omaboot check: all good"
exit 0
