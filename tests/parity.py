"""OmaBoot Limine palette parity, against three references.

1. Omarchy's terminals: for every stock theme, term_palette and
   term_palette_bright equal the theme's color0..color15 as
   omarchy-theme-color resolves them, so boot menu, console and terminal agree.
2. Omarchy's stock boot menu (default/limine/limine.conf, Tokyo Night): the
   menu-only keys (branding, help, backgrounds, foregrounds) must match it.
3. Catppuccin: Omarchy's Catppuccin themes must match the official
   catppuccin/limine blue themes (vendored, MIT), except where Omarchy's own
   boot menu chooses differently: green branding/help instead of the accent,
   and lighter_background for term_background_bright instead of surface2. On
   Latte, bright black follows Omarchy's terminal (muted) instead of subtext0.

usage: parity.py <omarchy-path> <omaboot-lib-dir> <scratch-dir>
"""
import os
import subprocess
import sys
from pathlib import Path

omarchy, lib, scratch = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
os.environ.update(OMARCHY_PATH=str(omarchy), OMABOOT_HOME=str(scratch),
                  OMABOOT_STATE_DIR=str(scratch / "state"),
                  OMABOOT_CACHE_DIR=str(scratch / "cache"))
sys.path.insert(0, lib)
import omaboot  # noqa: E402

here = Path(__file__).resolve().parent
fail = 0


def check(cond, label):
    global fail
    print(("ok  " if cond else "FAIL ") + label)
    if not cond:
        fail = 1


def parse(path):
    out = {}
    for line in path.read_text().splitlines():
        key, sep, value = line.partition(":")
        if sep and not line.startswith("#"):
            out[key.strip()] = value.strip().lower()
    return out


def expand(conf):
    flat = {}
    for key, value in conf.items():
        if key.startswith("term_palette"):
            for i, part in enumerate(value.split(";")):
                flat[f"{key}[{i}]"] = part
        else:
            flat[key] = value
    return flat


def ours(slug):
    return expand({k: v.lower() for k, v in omaboot.palette_from_theme(slug)["limine"].items()})


def resolved(theme):
    out = subprocess.run([str(omarchy / "bin" / "omarchy-theme-color"), "--file",
                          str(theme / "colors.toml"), "--all"],
                         capture_output=True, text=True, check=True).stdout
    return {k: v.lstrip("#").lower() for k, v in
            (line.split("\t", 1) for line in out.splitlines() if "\t" in line)}


for theme in sorted(p for p in (omarchy / "themes").iterdir() if (p / "colors.toml").is_file()):
    term = resolved(theme)
    got = ours(theme.name)
    diff = []
    for i in range(16):
        key = f"term_palette[{i}]" if i < 8 else f"term_palette_bright[{i - 8}]"
        if got[key] != term[f"color{i}"]:
            diff.append(f"{key} {got[key]} != color{i} {term[f'color{i}']}")
    check(not diff, f"{theme.name}: boot palette matches Omarchy's terminal" + (": " + "; ".join(diff) if diff else ""))

MENU = ["interface_branding_color", "interface_help_color", "interface_help_color_bright",
        "term_background", "backdrop", "term_foreground", "term_foreground_bright",
        "term_background_bright"]
stock = parse(omarchy / "default" / "limine" / "limine.conf")
got = ours("tokyo-night")
for key in MENU:
    check(got[key] == stock[key], f"tokyo-night {key}: {got[key]} (Omarchy stock menu {stock[key]})")

ALLOWED = {"interface_branding_color", "interface_help_color", "interface_help_color_bright",
           "term_background_bright"}
for flavor, theme in (("mocha", "catppuccin"), ("latte", "catppuccin-latte")):
    want = expand(parse(here / f"catppuccin-{flavor}-blue.conf"))
    got = ours(theme)
    allowed = ALLOWED | ({"term_palette_bright[0]"} if flavor == "latte" else set())
    for key, value in want.items():
        if key in allowed:
            continue
        check(got.get(key) == value, f"catppuccin {flavor} {key}: {got.get(key)} (catppuccin/limine {value})")

sys.exit(fail)
