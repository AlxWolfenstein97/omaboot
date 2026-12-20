#!/usr/bin/env python3
"""OmaBoot — Appearance-menu Limine boot palettes from any Omarchy theme.

Discovers every theme with a colors.toml (no extra theme assets required),
draws the Limine menu in each theme for the Appearance carousel (Limine's own
font and layout, checked pixel for pixel against real Limine), and patches
only a managed color block in limine.conf (sudo). Boot entries and any
custom cmdline stay untouched. Not hooked to theme-set — boot is not
user-land and needs a password.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

import omakit
from omakit import (
    atomic_write,
    bare_hex,
    darken,
    ensure_extender_parent,
    hex_to_rgb,
    input_token as _input_token,
    lighten,
    normalize_style_extender_menu_order,
    omarchy_path,
    parse_hex,
    pretty_name,
    preview_fresh as _preview_fresh,
    preview_meta_path as _preview_meta_path,
    preview_pool as _preview_pool,
    prewarm_picker_cache as _prewarm_picker_cache,
    remove_marked,
    resolved_colors,
    slugify,
    write_preview_meta as _write_preview_meta,
)


class _PilProxy:
    """Lazy PIL module stand-in — bare Image.foo works; clear needs no pillow."""

    __slots__ = ("_name", "_mod")

    def __init__(self, name: str):
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_mod", None)

    def _load(self):
        mod = object.__getattribute__(self, "_mod")
        if mod is not None:
            return mod
        from PIL import Image as _Image, ImageDraw as _ImageDraw

        mapping = {"Image": _Image, "ImageDraw": _ImageDraw}
        for key, value in mapping.items():
            object.__setattr__(globals()[key], "_mod", value)
        return object.__getattribute__(self, "_mod")

    def __getattr__(self, item: str):
        return getattr(self._load(), item)

    def __repr__(self) -> str:
        return f"<lazy PIL.{object.__getattribute__(self, '_name')}>"


Image = _PilProxy("Image")
ImageDraw = _PilProxy("ImageDraw")

PLUGIN_ID = "io.github.alxwolfenstein97.omaboot"
BLOCK_START = "### omaboot:start"
BLOCK_END = "### omaboot:end"
MENU_START = "  // omaboot:start"
MENU_END = "  // omaboot:end"

ENTRY_LINE_RE = re.compile(r"^/")  # Limine boot entries start with /

# Aesthetic keys we own. Both spellings so stock or user British aliases get
# scooped into the managed block instead of left as duplicates.
MANAGED_KEYS = frozenset(
    {
        "interface_branding_color",
        "interface_branding_colour",
        "interface_help_color",
        "interface_help_colour",
        "interface_help_color_bright",
        "interface_help_colour_bright",
        "term_background",
        "backdrop",
        "term_palette",
        "term_palette_bright",
        "term_foreground",
        "term_foreground_bright",
        "term_background_bright",
    }
)

# Written form (American, matches stock Omarchy limine.conf).
WRITE_KEYS = (
    "interface_branding_color",
    "interface_help_color",
    "interface_help_color_bright",
    "term_background",
    "backdrop",
    "term_palette",
    "term_palette_bright",
    "term_foreground",
    "term_foreground_bright",
    "term_background_bright",
)


def home() -> Path:
    return Path(os.environ.get("OMABOOT_HOME", Path.home())).expanduser()


def plugin_dir() -> Path:
    override = os.environ.get("OMABOOT_PLUGIN_DIR")
    if override:
        return Path(override).expanduser()
    return Path(__file__).resolve().parent.parent


def limine_conf_path() -> Path:
    override = os.environ.get("OMABOOT_LIMINE_CONF")
    if override:
        return Path(override).expanduser()
    return Path("/boot/limine.conf")


def paths() -> dict[str, Path]:
    h = home()
    return {
        "user_themes": h / ".config/omarchy/themes",
        "stock_themes": omarchy_path() / "themes",
        "state": Path(os.environ.get("OMABOOT_STATE_DIR", h / ".local/state/omarchy/omaboot")),
        "cache": Path(os.environ.get("OMABOOT_CACHE_DIR", h / ".cache/omarchy/omaboot")),
        "menu": h / ".config/omarchy/extensions/omarchy-menu.jsonc",
        "current_theme_name": h / ".local/state/omarchy/current/theme.name",
        "limine": limine_conf_path(),
    }


def note(msg: str) -> None:
    print(f"omaboot: {msg}", file=sys.stderr)


def theme_dir(slug: str) -> Path | None:
    return omakit.theme_dir(slug, paths()["user_themes"], paths()["stock_themes"])


def list_theme_slugs() -> list[str]:
    return omakit.list_theme_slugs(paths()["user_themes"], paths()["stock_themes"])


def current_omarchy_slug() -> str | None:
    return omakit.current_omarchy_slug(paths()["current_theme_name"])


def current_omaboot_slug() -> str | None:
    current = paths()["state"] / "current"
    if current.is_file():
        return slugify(current.read_text(encoding="utf-8").strip())
    return None


def palette_from_theme(slug: str) -> dict[str, Any]:
    """Map colors.toml → Limine keys without assuming a stock Omarchy palette."""
    directory = theme_dir(slug)
    if directory is None:
        raise FileNotFoundError(f"theme not found or missing colors.toml: {slug}")

    raw = resolved_colors(directory / "colors.toml")

    background = parse_hex(raw.get("background", ""), "#1a1b26")
    dark_background = parse_hex(raw.get("dark_background", ""), darken(background, 0.2))
    darker_background = parse_hex(raw.get("darker_background", ""), darken(background, 0.35))
    lighter_background = parse_hex(raw.get("lighter_background", ""), lighten(background, 0.12))
    foreground = parse_hex(raw.get("foreground", ""), "#a9b1d6")
    bright_foreground = parse_hex(
        raw.get("bright_foreground", raw.get("light_foreground", "")),
        lighten(foreground, 0.15),
    )
    muted = parse_hex(raw.get("muted", ""), lighten(dark_background, 0.25))
    accent = parse_hex(raw.get("accent", raw.get("blue", "")), "#7aa2f7")
    red = parse_hex(raw.get("red", ""), "#f7768e")
    green = parse_hex(raw.get("green", ""), accent)
    yellow = parse_hex(raw.get("yellow", ""), "#e0af68")
    blue = parse_hex(raw.get("blue", ""), accent)
    magenta = parse_hex(raw.get("magenta", ""), "#bb9af7")
    cyan = parse_hex(raw.get("cyan", ""), "#7dcfff")

    bright_red = parse_hex(raw.get("bright_red", ""), lighten(red, 0.1))
    bright_green = parse_hex(raw.get("bright_green", ""), lighten(green, 0.1))
    bright_yellow = parse_hex(raw.get("bright_yellow", ""), lighten(yellow, 0.1))
    bright_blue = parse_hex(raw.get("bright_blue", ""), lighten(blue, 0.1))
    bright_magenta = parse_hex(raw.get("bright_magenta", ""), lighten(magenta, 0.1))
    bright_cyan = parse_hex(raw.get("bright_cyan", ""), lighten(cyan, 0.1))

    # Branding tint: prefer green when the theme ships one, else accent.
    brand = green if raw.get("green") else accent

    # Both rows are Omarchy's terminal colors (color0..color15), so the boot
    # menu, the console and the terminal agree; slot 0 is the background, as
    # in Omarchy's terminals and catppuccin/limine.
    term_palette = ";".join(
        bare_hex(c)
        for c in (
            background,
            red,
            green,
            yellow,
            blue,
            magenta,
            cyan,
            foreground,
        )
    )
    term_palette_bright = ";".join(
        bare_hex(c)
        for c in (
            muted,
            bright_red,
            bright_green,
            bright_yellow,
            bright_blue,
            bright_magenta,
            bright_cyan,
            bright_foreground,
        )
    )

    return {
        "slug": slugify(slug),
        "name": pretty_name(slug),
        "background": background,
        "dark_background": dark_background,
        "darker_background": darker_background,
        "lighter_background": lighter_background,
        "foreground": foreground,
        "bright_foreground": bright_foreground,
        "muted": muted,
        "accent": accent,
        "brand": brand,
        "red": red,
        "green": green,
        "yellow": yellow,
        "blue": blue,
        "magenta": magenta,
        "cyan": cyan,
        "limine": {
            "interface_branding_color": bare_hex(brand),
            "interface_help_color": bare_hex(brand),
            "interface_help_color_bright": bare_hex(brand),
            "term_background": bare_hex(background),
            "backdrop": bare_hex(background),
            "term_palette": term_palette,
            "term_palette_bright": term_palette_bright,
            "term_foreground": bare_hex(bright_foreground),
            "term_foreground_bright": bare_hex(bright_foreground),
            "term_background_bright": bare_hex(lighter_background),
        },
    }


def render_block(palette: dict[str, Any]) -> str:
    lines = [
        BLOCK_START,
        f"# Omarchy boot palette — managed by omaboot ({PLUGIN_ID})",
        f"# theme: {palette['slug']}",
        "# Edit via Appearance → Extenders → Boot Menu. Everything outside this block is left alone.",
    ]
    for key in WRITE_KEYS:
        lines.append(f"{key}: {palette['limine'][key]}")
    lines.append(BLOCK_END)
    return "\n".join(lines) + "\n"


def _is_managed_assignment(line: str) -> bool:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return False
    if ":" not in stripped:
        return False
    key = stripped.split(":", 1)[0].strip().lower()
    return key in MANAGED_KEYS


def _strip_managed_outside_block(text: str) -> str:
    """Drop loose managed color lines and any prior omaboot block."""
    # Remove existing managed block first.
    text = re.sub(
        re.escape(BLOCK_START) + r".*?" + re.escape(BLOCK_END) + r"\n?",
        "",
        text,
        flags=re.S,
    )
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        if _is_managed_assignment(line):
            continue
        # Drop the stock "Terminal colors (...)" and "Text colors" comments that
        # only describe the palette we just removed — leave every other comment.
        if re.match(r"^#\s*(Terminal|Text) colors\b", line.strip()):
            continue
        out.append(line)
    return "".join(out)


def patch_limine_conf(existing: str, palette: dict[str, Any]) -> str:
    """Insert or replace the managed color block; preserve all other content.

    Boot entries (lines starting with `/`), custom cmdline, iommu flags,
    timeout, branding text, etc. are never rewritten — only aesthetic keys.
    """
    cleaned = _strip_managed_outside_block(existing)
    block = render_block(palette)

    lines = cleaned.splitlines(keepends=True)
    insert_at = len(lines)
    for index, line in enumerate(lines):
        if ENTRY_LINE_RE.match(line):
            insert_at = index
            break

    # Keep a blank line before the first entry when we insert ahead of one.
    prefix = lines[:insert_at]
    suffix = lines[insert_at:]
    while prefix and prefix[-1].strip() == "":
        prefix.pop()
    while suffix and suffix[0].strip() == "":
        suffix.pop(0)

    parts: list[str] = []
    if prefix:
        parts.append("".join(prefix).rstrip("\n") + "\n\n")
    parts.append(block)
    if suffix:
        parts.append("\n" + "".join(suffix).lstrip("\n"))
        if not parts[-1].endswith("\n"):
            parts[-1] += "\n"
    return "".join(parts)


def read_limine_conf() -> str:
    path = limine_conf_path()
    if path.is_file() and os.access(path, os.R_OK):
        return path.read_text(encoding="utf-8")
    result = omakit.as_root(["cat", "--", str(path)])
    if result is None or result.returncode != 0:
        raise omakit.root_failed(f"failed to read {path}", result, "omaboot set <theme>")
    save_boot_menu(result.stdout)
    return result.stdout


# ------------------------------------------------------------ your boot menu
# The picker draws your own boot menu, as Limine shows it when you press a key
# during boot: folders open or closed as limine.conf says, the first row
# selected, its first comment at the bottom. /boot is root-only, so OmaBoot
# keeps a small copy (titles and first comments only, never paths or
# machine ids) whenever it reads the file with your password. Repo pictures
# use the sample (OMABOOT_SAMPLE_MENU=1), so nobody's own menu is published.
BOOT_MENU_MAX_ROWS = 11


def parse_boot_menu(text: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"^(/+)(\+?)(.*)$", line)
        if m:
            entries.append({
                "depth": len(m.group(1)), "open": bool(m.group(2)),
                "title": m.group(3).strip()[:60], "comment": "", "boots": False,
            })
            continue
        if not entries:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        if key == "comment" and not entries[-1]["comment"]:
            value = value.strip()
            if "=" not in value:  # skip machine-id=… style tags
                entries[-1]["comment"] = value[:60]
        elif key == "protocol":
            entries[-1]["boots"] = True
    return entries


def boot_menu_cache() -> Path:
    return paths()["cache"] / "boot-menu.json"


def save_boot_menu(text: str) -> None:
    try:
        entries = parse_boot_menu(text)
        if entries:
            omakit.atomic_write(boot_menu_cache(), json.dumps(entries) + "\n")
    except Exception:  # noqa: BLE001 - a picture cache must never break apply
        pass


def your_boot_menu() -> list[dict[str, Any]] | None:
    if os.environ.get("OMABOOT_SAMPLE_MENU") == "1":
        return None
    path = limine_conf_path()
    try:
        if path.is_file() and os.access(path, os.R_OK):
            return parse_boot_menu(path.read_text(encoding="utf-8")) or None
        return json.loads(boot_menu_cache().read_text(encoding="utf-8")) or None
    except (OSError, ValueError):
        return None


def boot_menu_rows(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows Limine shows at start: children of closed folders hidden."""
    rows: list[dict[str, Any]] = []
    closed_below: int | None = None
    for i, e in enumerate(entries):
        depth = e["depth"]
        if closed_below is not None:
            if depth > closed_below:
                continue
            closed_below = None
        nxt = entries[i + 1]["depth"] if i + 1 < len(entries) else 0
        folder = nxt > depth and not e.get("boots")
        rows.append({**e, "folder": folder})
        if folder and not e["open"]:
            closed_below = depth
    return rows


def write_limine_conf(content: str) -> None:
    path = limine_conf_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except PermissionError:
        pass
    if path.parent.is_dir() and os.access(path.parent, os.W_OK) and (not path.exists() or os.access(path, os.W_OK)):
        atomic_write(path, content)
        return

    # Privileged path: stage then install so a partial tee cannot truncate the
    # live boot config if sudo fails mid-write.
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        prefix="omaboot-limine.",
        suffix=".conf",
        delete=False,
    ) as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
        staged = handle.name

    # Two single commands, never a script: install a root-owned copy under
    # a temporary name beside limine.conf, then rename it into place.
    tmp = path.parent / f".{path.name}.omaboot-new"
    try:
        result = omakit.as_root(["install", "-D", "-m", "644", "-o", "root", "-g", "root",
                                 "-T", "--", staged, str(tmp)])
        if result is None or result.returncode != 0:
            raise omakit.root_failed(f"failed to write {path}", result, "omaboot set <theme>")
        result = omakit.as_root(["mv", "-f", "-T", "--", str(tmp), str(path)])
        if result is None or result.returncode != 0:
            omakit.as_root(["rm", "-f", "--", str(tmp)])
            raise omakit.root_failed(f"failed to write {path}", result, "omaboot set <theme>")
    finally:
        try:
            os.unlink(staged)
        except FileNotFoundError:
            pass


def branding_label(existing_conf: str | None = None) -> str:
    if existing_conf:
        for line in existing_conf.splitlines():
            stripped = line.strip()
            if ":" not in stripped:
                continue
            key, _, value = stripped.partition(":")
            if key.strip().lower() == "interface_branding" and value.strip():
                return value.strip()
    return "Omarchy Bootloader"


def branding_for_mockups() -> str:
    """Picker warm branding without sudo — /boot is often root-only."""
    path = limine_conf_path()
    try:
        if path.is_file() and os.access(path, os.R_OK):
            return branding_label(path.read_text(encoding="utf-8"))
    except OSError:
        pass
    return "Omarchy Bootloader"


# omarchy-menu-images thumbnails every source to 1536×864 (16:9) with
# smartcrop BEFORE the Appearance carousel shows it in a 768×475 tile. Matching
# that size avoids a second crop. Current Limine chrome is dead-centered, so
# side gutters are mostly empty — carousel crop barely touches the subject.
MOCKUP_SIZE = (1536, 864)
# Bump when render_mockup chrome changes so cached tiles re-draw.
MOCKUP_LAYOUT_VERSION = "10"


def omarchy_pkg_version() -> str:
    """Best-effort Omarchy package version for the footer stamp (e.g. 4.0.3-1)."""
    cached = getattr(omarchy_pkg_version, "_cached", None)
    if cached is not None:
        return cached
    ver = "4.6.1-1"
    try:
        out = subprocess.check_output(
            ["pacman", "-Q", "omarchy"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        parts = out.split()
        if len(parts) >= 2:
            ver = parts[1]
    except (OSError, subprocess.SubprocessError):
        pass
    omarchy_pkg_version._cached = ver  # type: ignore[attr-defined]
    return ver


def snapshot_stamps(ver: str, count: int = 5) -> list[str]:
    """Snapshot times for the mockup, newest first, ending when this Omarchy
    version was installed, so the dates line up with the version footer.

    An update snapshots just before it runs, so the newest snapshot sits at the
    install time and the older ones a little earlier, the way limine-snapper-sync
    lists them. Falls back to now when pacman's record can't be read.
    """
    from datetime import datetime, timedelta

    when = None
    try:
        desc = Path(f"/var/lib/pacman/local/omarchy-{ver}/desc").read_text()
        lines = desc.splitlines()
        stamp = lines[lines.index("%INSTALLDATE%") + 1]
        when = datetime.fromtimestamp(int(stamp))
    except (OSError, ValueError, IndexError):
        when = datetime.now()
    offsets = [0, 13, 25, 40, 3990]
    return [
        (when - timedelta(seconds=offsets[i % len(offsets)])).strftime("%Y-%m-%d %H:%M:%S")
        for i in range(count)
    ]


def _preview_fingerprint(slug: str, branding: str, *, ver: str | None = None) -> str:
    directory = theme_dir(slug)
    colors = (directory / "colors.toml") if directory else None
    return (
        f"layout:{MOCKUP_LAYOUT_VERSION}"
        f"|colors:{_input_token(colors)}"
        f"|brand:{branding}"
        f"|ver:{ver or omarchy_pkg_version()}"
        f"|menu:{_input_token(boot_menu_cache()) if your_boot_menu() else 'sample'}"
        f"|warn:{boot_warning() or ''}"
    )


LIMINE_FONT = Path(__file__).with_name("limine-font.bin")
CELL_W, CELL_H = 9, 16  # Limine's 8x16 font in 9-dot cells
# The screen the picture shows, before doubling to MOCKUP_SIZE: Limine draws
# 1:1 below about 2560x1440, so this reads like a laptop screen.
VIRTUAL_SCREEN = (768, 432)
CP437 = {"│": 0xB3, "├": 0xC3, "└": 0xC0, "─": 0xC4, "►": 0x10, "↑": 0x18, "↓": 0x19}


@lru_cache(maxsize=1)
def _limine_glyphs() -> list[Any]:
    data = LIMINE_FONT.read_bytes()
    glyphs = []
    for code in range(256):
        glyph = Image.new("1", (CELL_W, CELL_H), 0)
        px = glyph.load()
        for y, bits in enumerate(data[code * 16:(code + 1) * 16]):
            for x in range(8):
                if bits & (0x80 >> x):
                    px[x, y] = 1
            # VGA line graphics: box-drawing glyphs repeat their 8th column.
            if 0xC0 <= code <= 0xDF and bits & 1:
                px[8, y] = 1
        glyphs.append(glyph)
    return glyphs


class _LimineScreen:
    """Limine's text grid: whole cells, centered on the framebuffer."""

    def __init__(self, size: tuple[int, int], bg: tuple[int, int, int]) -> None:
        self.img = Image.new("RGB", size, bg)
        self.cols, self.rows = size[0] // CELL_W, size[1] // CELL_H
        self.x0 = (size[0] - self.cols * CELL_W) // 2
        self.y0 = (size[1] - self.rows * CELL_H) // 2

    def put(self, col: int, row: int, text: str, fg, bg=None) -> int:
        glyphs = _limine_glyphs()
        for ch in text:
            x, y = self.x0 + col * CELL_W, self.y0 + row * CELL_H
            if bg is not None:
                self.img.paste(bg, (x, y, x + CELL_W, y + CELL_H))
            code = ord(ch) if ord(ch) < 128 else CP437.get(ch, ord("?"))
            self.img.paste(fg, (x, y), glyphs[code])
            col += 1
        return col

    def centered(self, row: int, parts: list[tuple[str, Any]]) -> None:
        col = max(0, (self.cols - sum(len(t) for t, _ in parts)) // 2)
        for text, ink in parts:
            col = self.put(col, row, text, ink)


def _tree_lines(entries: list[dict[str, Any]], selected: int) -> list[tuple[str, str, bool]]:
    """(decoration, name, selected) per row, decorated as Limine's print_tree."""
    levels = [e["depth"] - 1 for e in entries]

    def has_next(i: int) -> bool:
        for j in range(i + 1, len(levels)):
            if levels[j] < levels[i]:
                return False
            if levels[j] == levels[i]:
                return True
        return False

    lines = []
    for i, e in enumerate(entries):
        level, deco = levels[i], ""
        if level:
            for up in range(1, level):  # ancestors, outermost first
                k = max(j for j in range(i) if levels[j] == up)
                deco += " │" if has_next(k) else "  "
            deco += " ├" if has_next(i) else " └"
        if e["folder"]:
            deco += "[-]" if e["open"] else "[+]"
        else:
            deco += "──►" if level else "   "
        lines.append((deco, e["title"], i == selected))
    return lines


def firmware_setup_shown() -> bool:
    """Limine offers S Firmware Setup only when it booted through UEFI."""
    return Path("/sys/firmware/efi").exists()


def sample_boot_menu(ver: str) -> list[dict[str, Any]]:
    """Omarchy's Limine menu with a few snapshots, Snapshots opened."""
    kernel = platform.release() or "linux-omarchy"
    menu = [
        {"depth": 1, "open": True, "title": "Omarchy", "comment": "Omarchy", "boots": False},
        {"depth": 2, "open": False, "title": "linux-omarchy", "comment": f"Kernel version: {kernel}", "boots": True},
        {"depth": 2, "open": True, "title": "Snapshots", "comment": "5 snapshots", "boots": False},
    ]
    for i, stamp in enumerate(snapshot_stamps(ver)):
        menu.append({"depth": 3, "open": False, "title": f"{5 - i} │ {stamp}", "comment": "", "boots": False})
        menu.append({"depth": 4, "open": False, "title": "linux-omarchy", "comment": "", "boots": True})
    if firmware_setup_shown():
        menu.append({"depth": 1, "open": False, "title": "EFI fallback", "comment": "", "boots": True})
    return menu


def render_mockup(
    palette: dict[str, Any],
    dest: Path,
    size: tuple[int, int] = MOCKUP_SIZE,
    branding: str = "Omarchy Bootloader",
    version: str | None = None,
    screen: tuple[int, int] = VIRTUAL_SCREEN,
    blocks: bool = True,
) -> Path:
    """Limine's menu in the theme's colors, drawn the way Limine draws it.

    Limine's own font and cell grid, laid out by the same rules as its menu
    code (menu.c): branding, help rows, the entry tree with its box-drawing
    lines centered on the screen, the selected entry in reverse video and its
    comment near the bottom. Your own menu when OmaBoot has read limine.conf,
    else Omarchy's with a few snapshots. Below the tree, not on the real
    screen, the 16 terminal colors OmaBoot writes as two rows of blocks, so
    the theme reads at a glance. Drawn at `screen`, then scaled to `size`.
    """
    limine = palette["limine"]
    hexrgb = lambda value: hex_to_rgb("#" + value.lstrip("#"))  # noqa: E731
    bg = hexrgb(limine["term_background"])
    fg = hexrgb(limine["term_foreground"])
    brand = hexrgb(limine["interface_branding_color"])
    help_ink = hexrgb(limine["interface_help_color"])
    normal = [hexrgb(c) for c in limine["term_palette"].split(";")]
    bright = [hexrgb(c) for c in limine["term_palette_bright"].split(";")]
    cyan = normal[6] if len(normal) > 6 else fg
    ver = version or omarchy_pkg_version()

    scr = _LimineScreen(screen, bg)
    entries = your_boot_menu() or sample_boot_menu(ver)
    rows = boot_menu_rows(entries)[:BOOT_MENU_MAX_ROWS]
    # Omarchy's default_entry is its kernel: the first entry that boots.
    selected = next((i for i, r in enumerate(rows) if r.get("boots")), 0)
    lines = _tree_lines(rows, selected)

    scr.centered(1, [(branding, brand)])
    current = rows[selected] if rows else {"folder": False, "open": False}
    if current["folder"]:
        primary = [("ARROWS", help_ink), (" Select    ", fg), ("ENTER", help_ink),
                   (" Collapse" if current["open"] else " Expand", fg)]
    else:
        primary = [("ARROWS", help_ink), (" Select    ", fg), ("ENTER", help_ink),
                   (" Boot    ", fg), ("E", help_ink), (" Edit", fg)]
    secondary = [("B", help_ink), (" Blank Entry", fg)]
    if firmware_setup_shown():
        secondary = [("S", help_ink), (" Firmware Setup    ", fg)] + secondary
    scr.centered(3, primary)
    scr.centered(5, secondary)

    tree_len = max((len(d) + len(n) + 2 for d, n, _ in lines), default=0)
    left = (scr.cols - tree_len - 3) // 2 if scr.cols > tree_len + 3 else 1
    top = max((scr.rows - len(lines)) // 2, 6)
    for row, (deco, name, chosen) in enumerate(lines, start=top):
        col = scr.put(left, row, deco, fg)
        if chosen:
            scr.put(col, row, f" {name} ", bg, fg)
        else:
            scr.put(col, row, f" {name} ", fg)
    if rows and rows[selected].get("comment"):
        scr.centered(scr.rows - 2, [(rows[selected]["comment"], cyan)])

    img, draw = scr.img, ImageDraw.Draw(scr.img)
    if blocks:
        # Not on the real screen: term_palette and term_palette_bright.
        bw, bh, gap = 8 * CELL_W, CELL_H, 4
        bx0 = (screen[0] - (8 * bw + 7 * gap)) // 2
        by = scr.y0 + (top + len(lines) + 1) * CELL_H
        for colors in (normal, bright):
            for i, color in enumerate(colors[:8]):
                x0 = bx0 + i * (bw + gap)
                draw.rectangle((x0, by, x0 + bw - 1, by + bh - 1), fill=color,
                               outline=bright[0] if bright else fg)
            by += bh + gap

    warning = boot_warning()
    if warning:
        # A full-width band in the theme's red slot below the blocks (without
        # Limine the menu is always the sample), so every picker tile says it
        # before you pick.
        red = normal[1] if len(normal) > 1 else (200, 40, 40)
        row = min(top + len(lines) + 5, scr.rows - 5)
        band = scr.y0 + row * CELL_H
        draw.rectangle((0, band - 6, screen[0], band + 2 * CELL_H + 6), fill=red)
        scr.centered(row, [(warning, bg)])
        scr.centered(row + 1, [("Pick one anyway and OmaBoot tells you why", bg)])

    if img.size != size:
        exact = size[0] % img.size[0] == 0 and size[0] * img.size[1] == size[1] * img.size[0]
        img = img.resize(size, Image.Resampling.NEAREST if exact else Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, format="PNG", compress_level=3)
    return dest


def preview_path(slug: str) -> Path:
    return paths()["cache"] / "previews" / f"{slugify(slug)}.png"


def generate_preview(
    slug: str,
    branding: str | None = None,
    *,
    force: bool = False,
    version: str | None = None,
) -> Path:
    dest = preview_path(slug)
    label = branding or "Omarchy Bootloader"
    fp = _preview_fingerprint(slug, label, ver=version)
    if not force and _preview_fresh(dest, fp):
        return dest
    palette = palette_from_theme(slug)
    render_mockup(palette, dest, branding=label, version=version)
    _write_preview_meta(dest, fp)
    return dest


def _preload_render() -> None:
    """Import Pillow before forking so every worker inherits it."""
    Image._load()


def _warm_one_preview(job: tuple[str, str, str]) -> Path:
    slug, branding, version = job
    return generate_preview(slug, branding=branding, force=True, version=version)


def generate_all_previews(branding: str | None = None) -> list[Path]:
    out: list[Path] = []
    preview_root = paths()["cache"] / "previews"
    preview_root.mkdir(parents=True, exist_ok=True)
    wanted = sorted(set(list_theme_slugs()))
    wanted_set = set(wanted)
    for existing in preview_root.glob("*.png"):
        if existing.stem not in wanted_set:
            existing.unlink(missing_ok=True)
            _preview_meta_path(existing).unlink(missing_ok=True)
    label = branding or "Omarchy Bootloader"
    ver = omarchy_pkg_version()
    dirty = [
        (slug, label, ver)
        for slug in wanted
        if not _preview_fresh(
            preview_path(slug), _preview_fingerprint(slug, label, ver=ver)
        )
    ]
    if not dirty:
        return out
    _preload_render()
    # Respect CPU affinity (containers, taskset); fall back on older Pythons.
    cpus = getattr(os, "process_cpu_count", os.cpu_count)() or 2
    workers = max(1, min(len(dirty), cpus))
    from concurrent.futures import as_completed  # only when rendering
    with _preview_pool(workers) as pool:
        futures = {pool.submit(_warm_one_preview, job): job[0] for job in dirty}
        for fut in as_completed(futures):
            slug = futures[fut]
            try:
                out.append(fut.result())
            except Exception as error:  # noqa: BLE001
                note(f"preview {slug}: {error}")
    return out


def boot_backend() -> str:
    tool = shutil.which("omarchy-boot-backend")
    if not tool:
        return "unknown"
    result = subprocess.run([tool], check=False, capture_output=True, text=True)
    if result.returncode != 0:
        return "unknown"
    return (result.stdout or "").strip() or "unknown"


def limine_conf_present(path: Path | None = None) -> bool:
    """Whether limine.conf exists, as far as this user can tell.

    Omarchy mounts /boot root-only, so an unprivileged stat of
    /boot/limine.conf fails and ``is_file()`` says False even on a Limine
    machine. When the folder can't be looked into, trust the boot backend
    (a Limine install always has one) and let the sudo read decide.
    """
    path = path or limine_conf_path()
    if path.is_file():
        return True
    parent = path.parent
    return parent.is_dir() and not os.access(parent, os.X_OK)


BOOT_BACKEND_NAMES = {"systemd-boot": "systemd-boot", "none": "no boot menu Omarchy knows", "unknown": "a boot menu Omarchy can't name"}


def boot_warning() -> str | None:
    """The line the pictures carry when this machine doesn't boot Limine."""
    if os.environ.get("OMABOOT_SAMPLE_MENU") == "1":
        return None
    backend = _boot_backend_cached()
    if backend == "limine":
        return None
    name = BOOT_BACKEND_NAMES.get(backend, backend)
    return f"Not on this machine: it starts with {name}, not Limine"


@lru_cache(maxsize=1)
def _boot_backend_cached() -> str:
    return boot_backend()


def limine_supported_reason() -> tuple[bool, str]:
    backend = boot_backend()
    limine = limine_conf_path()
    if backend == "limine":
        if limine_conf_present(limine):
            return True, "limine backend active"
        return False, f"limine backend active but {limine} not found"
    if backend in {"systemd-boot", "none", "unknown", ""}:
        return False, f"active boot backend is '{backend or 'unknown'}' (OmaBoot currently patches Limine only)"
    # staged/promoted/trial states can report managed backends differently; be explicit.
    return False, f"active boot backend is '{backend}' (OmaBoot currently patches Limine only)"


def set_theme(slug: str, *, quiet: bool = False, dry_run: bool = False) -> int:
    slug = slugify(slug)
    if theme_dir(slug) is None:
        note(f"theme not found: {slug}")
        return 1

    supported, reason = limine_supported_reason()
    if not supported:
        backend = boot_backend() or "unknown"
        if backend == "limine":
            note(f"can't theme Limine: {reason}")
            return 1
        if quiet:
            return 0
        name = BOOT_BACKEND_NAMES.get(backend, backend)
        note(f"told you so: this machine starts with {name}, not Limine.")
        note(f"{name} has no menu colors to set, so OmaBoot can't do anything here, and there's no way to force it.")
        note("Nothing was changed. On a machine that starts with Limine (older installs, BIOS machines, Intel Macs, installs alongside Windows), this works.")
        return 1

    palette = palette_from_theme(slug)
    existing = read_limine_conf()
    before_entries = [ln for ln in existing.splitlines() if ENTRY_LINE_RE.match(ln)]
    patched = patch_limine_conf(existing, palette)
    after_entries = [ln for ln in patched.splitlines() if ENTRY_LINE_RE.match(ln)]
    if before_entries != after_entries:
        note("refusing to write: boot entry lines would change")
        return 1
    if BLOCK_START not in patched or BLOCK_END not in patched:
        note("refusing to write: managed block missing after patch")
        return 1

    if dry_run:
        sys.stdout.write(patched)
        return 0

    write_limine_conf(patched)

    state = paths()["state"]
    state.mkdir(parents=True, exist_ok=True)
    atomic_write(state / "current", slug + "\n")
    atomic_write(state / "last-block.conf", render_block(palette))

    if not quiet:
        note(f"limine.conf ← {pretty_name(slug)} ({limine_conf_path()})")
        note("boot entries and cmdline left untouched; reboot to see the palette")
    return 0


def omarchy_default_color_stanza() -> str:
    """Omarchy stock Limine colors (Tokyo Night) — no ### omaboot markers.

    Sourced from $OMARCHY_PATH/default/limine/limine.conf when present so
    uninstall/clear matches what a fresh Omarchy install paints, not bare
    Limine built-in grays.
    """
    default = omarchy_path() / "default" / "limine" / "limine.conf"
    keys: dict[str, str] = {}
    if default.is_file():
        for line in default.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or ":" not in stripped:
                continue
            key, _, value = stripped.partition(":")
            key = key.strip()
            if key in WRITE_KEYS:
                keys[key] = value.strip()
    if len(keys) < len(WRITE_KEYS):
        # Theme pack fallback when the packaged default conf is missing.
        try:
            palette = palette_from_theme("tokyo-night")
            for key in WRITE_KEYS:
                keys.setdefault(key, palette["limine"][key])
        except Exception:  # noqa: BLE001 — best-effort fallback
            pass
    if not keys:
        return ""
    lines = [
        "# Terminal colors (Tokyo Night palette — Omarchy default)",
        "# Restored by omaboot clear / uninstall (not an omaboot managed block).",
    ]
    for key in WRITE_KEYS:
        if key in keys:
            lines.append(f"{key}: {keys[key]}")
    return "\n".join(lines) + "\n"


def _insert_before_entries(existing: str, stanza: str) -> str:
    """Insert a color stanza before the first boot entry; preserve the rest."""
    if not stanza:
        return existing
    lines = existing.splitlines(keepends=True)
    insert_at = len(lines)
    for index, line in enumerate(lines):
        if ENTRY_LINE_RE.match(line):
            insert_at = index
            break
    prefix = lines[:insert_at]
    suffix = lines[insert_at:]
    while prefix and prefix[-1].strip() == "":
        prefix.pop()
    while suffix and suffix[0].strip() == "":
        suffix.pop(0)
    parts: list[str] = []
    if prefix:
        parts.append("".join(prefix).rstrip("\n") + "\n\n")
    parts.append(stanza if stanza.endswith("\n") else stanza + "\n")
    if suffix:
        parts.append("\n" + "".join(suffix).lstrip("\n"))
        if not parts[-1].endswith("\n"):
            parts[-1] += "\n"
    return "".join(parts)


def omarchy_default_conf() -> str:
    path = omarchy_path() / "default" / "limine" / "limine.conf"
    try:
        return path.read_text(encoding="utf-8") if path.is_file() else ""
    except OSError:
        return ""


# Comments older OmaBoot versions wrote on clear; never worth keeping.
_OLD_CLEAR_COMMENTS = (
    "# Terminal colors (Tokyo Night palette — Omarchy default)",
    "# Restored by omaboot clear / uninstall (not an omaboot managed block).",
)


def _setting_key(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or ":" not in stripped:
        return None
    return stripped.split(":", 1)[0].strip().lower()


def restore_stock_header(cleaned: str, template: str) -> str | None:
    """Rebuild the settings above the boot entries in Omarchy's stock layout.

    Walks Omarchy's own default limine.conf line by line: its color lines and
    comments come back exactly where a fresh install has them, and each other
    setting keeps the user's line (a changed timeout stays changed; one the
    user deleted stays deleted). Settings and comments the template doesn't
    have follow the template's last such setting, in their original order.
    On an untouched install the result is byte-identical to stock.
    """
    if not template.strip():
        return None
    lines = cleaned.splitlines(keepends=True)
    split = next((i for i, ln in enumerate(lines) if ENTRY_LINE_RE.match(ln)), len(lines))
    head, entries = lines[:split], lines[split:]

    tmpl = [ln if ln.endswith("\n") else ln + "\n" for ln in template.splitlines(keepends=True)]
    tmpl_lines = {ln.rstrip() for ln in tmpl}

    tmpl_keys = {k for k in (_setting_key(ln) for ln in tmpl) if k}
    user_by_key: dict[str, str] = {}
    # The user's own settings and comments, each kept after the stock setting
    # it followed (None: before any stock setting).
    extras: dict[str | None, list[str]] = {}
    anchor: str | None = None
    for raw in head:
        ln = raw if raw.endswith("\n") else raw + "\n"
        key = _setting_key(ln)
        if key in MANAGED_KEYS:
            continue
        if key is not None and key in tmpl_keys:
            user_by_key.setdefault(key, ln)
            anchor = key
        elif key is not None or (
            ln.strip() and ln.rstrip() not in tmpl_lines and ln.rstrip() not in _OLD_CLEAR_COMMENTS
        ):
            extras.setdefault(anchor, []).append(ln)

    out: list[str] = []
    leading = extras.pop(None, [])
    for ln in tmpl:
        key = _setting_key(ln)
        if key is not None and leading:
            out.extend(leading)
            leading = []
        if key is None or key in MANAGED_KEYS:
            out.append(ln)
            continue
        if key in user_by_key:
            out.append(user_by_key[key])
            out.extend(extras.pop(key, []))
        # else: the user removed this stock setting; leave it out.
    out.extend(leading)
    for rest in extras.values():  # anchors the template doesn't have
        out.extend(rest)

    # limine-entry-tool appends entries straight after Omarchy's template, so
    # the template's own trailing spacing is the stock spacing.
    return "".join(out) + "".join(entries).lstrip("\n")


def clear_limine_colors(*, quiet: bool = False, dry_run: bool = False) -> int:
    """Strip omaboot markers and restore Omarchy default (Tokyo Night) colors.

    Bare Limine grays are not what Omarchy ships — uninstall / clear should
    leave the familiar Omarchy boot look, not stock Limine.
    """
    supported, _reason = limine_supported_reason()
    limine = limine_conf_path()
    if not supported:
        # Unsupported backend: no-op.
        state = paths()["state"]
        for name in ("current", "last-block.conf"):
            (state / name).unlink(missing_ok=True)
        if not quiet:
            backend = boot_backend() or "unknown"
            note(f"unsupported boot backend: {backend}")
            note("OmaBoot themes Limine only; there is no limine.conf-style theme to clear here.")
        return 0

    if not limine_conf_present(limine):
        state = paths()["state"]
        for name in ("current", "last-block.conf"):
            (state / name).unlink(missing_ok=True)
        if not quiet:
            note(f"no limine.conf at {limine}; nothing to clear")
        return 0

    existing = read_limine_conf()
    has_block = BLOCK_START in existing
    has_loose = any(_is_managed_assignment(ln) for ln in existing.splitlines())
    cleaned = _strip_managed_outside_block(existing) if (has_block or has_loose) else existing
    restored = restore_stock_header(cleaned, omarchy_default_conf())
    if restored is None:
        # No Omarchy template to follow: put the stock colors back as one group.
        stanza = omarchy_default_color_stanza()
        restored = _insert_before_entries(cleaned, stanza) if stanza else cleaned
        restored = re.sub(r"\n{3,}", "\n\n", restored)
    if not restored.endswith("\n"):
        restored += "\n"
    if dry_run:
        sys.stdout.write(restored)
        return 0
    if restored == existing and not has_block and not has_loose:
        if not quiet:
            note("limine.conf already looks like Omarchy default colors")
        return 0
    write_limine_conf(restored)
    state = paths()["state"]
    for name in ("current", "last-block.conf"):
        path = state / name
        path.unlink(missing_ok=True)
    if not quiet:
        note(f"restored Omarchy default (Tokyo Night) colors in {limine_conf_path()}")
        note("boot entries and cmdline left untouched; no ### omaboot markers")
    return 0


def menu_action() -> str:
    switcher = plugin_dir() / "bin" / "omaboot-switcher"
    setter = plugin_dir() / "bin" / "omaboot-set"
    # Picker first, then a floating terminal so sudo can prompt for a password.
    return (
        f'theme="$({switcher})"; '
        f'[[ -n $theme ]] && omarchy-launch-floating-terminal-with-presentation '
        f'"{setter} $(printf %q "$theme")"'
    )


def install_menu_entry() -> None:
    path = paths()["menu"]
    content = path.read_text(encoding="utf-8") if path.is_file() else "{\n}\n"
    content = remove_marked(content, MENU_START, MENU_END)
    entries = [
        (
            "appearance.extenders.boot",
            {
                "icon": "󰣆",
                "label": "Boot Menu",
                "aliases": ["boot", "boot menu", "limine", "bootloader"],
                "description": "Color the Limine boot menu from any Omarchy theme (asks for your password)",
                "action": menu_action(),
            },
        )
    ]
    brace = content.find("{")
    if brace < 0:
        raise RuntimeError(f"menu config has no root object: {path}")
    body = [MENU_START]
    for key, value in entries:
        body.append(f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)},")
    body.append(MENU_END)
    insertion = "\n".join(body) + "\n"
    updated = content[: brace + 1] + "\n" + insertion + content[brace + 1 :]
    atomic_write(path, ensure_extender_parent(updated))


    normalize_style_extender_menu_order(path)


def uninstall_menu_entry() -> None:
    omakit.uninstall_menu_entry(paths()["menu"], MENU_START, MENU_END)


def cmd_list(_: argparse.Namespace) -> int:
    for slug in list_theme_slugs():
        print(slug)
    return 0


def cmd_current(_: argparse.Namespace) -> int:
    slug = current_omaboot_slug()
    if not slug:
        return 1
    print(slug)
    return 0


def cmd_preview(args: argparse.Namespace) -> int:
    branding = branding_for_mockups()

    if args.theme:
        if theme_dir(args.theme) is None:
            note(f"theme not found: {args.theme}")
            return 1
        path = generate_preview(args.theme, branding=branding)
        _prewarm_picker_cache(path.parent)
        print(path)
        return 0
    written = generate_all_previews(branding=branding)
    _prewarm_picker_cache(paths()["cache"] / "previews")
    print(len(written))
    return 0


def cmd_set(args: argparse.Namespace) -> int:
    return set_theme(args.theme, quiet=args.quiet, dry_run=args.dry_run)


def cmd_clear(args: argparse.Namespace) -> int:
    return clear_limine_colors(quiet=args.quiet, dry_run=args.dry_run)


def cmd_show(args: argparse.Namespace) -> int:
    slug = slugify(args.theme)
    if theme_dir(slug) is None:
        note(f"theme not found: {slug}")
        return 1
    palette = palette_from_theme(slug)
    sys.stdout.write(render_block(palette))
    return 0


def cmd_switcher(_: argparse.Namespace) -> int:
    branding = branding_for_mockups()
    generate_all_previews(branding=branding)
    preview_dir = paths()["cache"] / "previews"
    current = current_omaboot_slug() or current_omarchy_slug()
    selected = ""
    if current and (preview_dir / f"{current}.png").is_file():
        selected = str(preview_dir / f"{current}.png")

    cmd = [
        "omarchy-menu-images",
        # Our tiles are already 1536×864. Let the picker draw them immediately
        # and warm omarchy-menu-images' JPEG cache in the background instead of
        # blocking the open on a thumbnail pass.
        "--lazy-thumbnails",
        "--print-name",
        "--show-labels",
        "--filterable",
    ]
    if selected:
        cmd.extend(["--selected", selected])
    cmd.append(str(preview_dir))

    try:
        result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    except FileNotFoundError:
        note("omarchy-menu-images not found")
        return 1

    choice = (result.stdout or "").strip()
    if result.returncode != 0 and not choice:
        return result.returncode or 1
    if choice:
        print(choice)
    return 0


def cmd_install_menu(_: argparse.Namespace) -> int:
    install_menu_entry()
    note(f"menu entry → {paths()['menu']}")
    return 0


def cmd_uninstall_menu(_: argparse.Namespace) -> int:
    uninstall_menu_entry()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="omaboot", description="OmaBoot: the Limine boot menu in your Omarchy theme's colors.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List Omarchy theme slugs with colors.toml").set_defaults(func=cmd_list)
    sub.add_parser("current", help="Print the last applied omaboot theme slug").set_defaults(func=cmd_current)

    preview = sub.add_parser("preview", help="Render Limine mockup PNG(s)")
    preview.add_argument("theme", nargs="?", help="Theme slug; omit for all")
    preview.set_defaults(func=cmd_preview)

    show = sub.add_parser("show", help="Print the managed limine color block for a theme")
    show.add_argument("theme", help="Theme slug")
    show.set_defaults(func=cmd_show)

    setter = sub.add_parser("set", help="Patch limine.conf with a theme palette (sudo)")
    setter.add_argument("theme", help="Theme slug")
    setter.add_argument("--quiet", action="store_true")
    setter.add_argument("--dry-run", action="store_true", help="Print patched conf to stdout")
    setter.set_defaults(func=cmd_set)

    clear = sub.add_parser(
        "clear",
        help="Restore Omarchy default (Tokyo Night) Limine colors; drop ### omaboot markers (sudo)",
    )
    clear.add_argument("--quiet", action="store_true")
    clear.add_argument("--dry-run", action="store_true")
    clear.set_defaults(func=cmd_clear)

    sub.add_parser("switcher", help="Open image picker; print chosen slug").set_defaults(func=cmd_switcher)
    sub.add_parser("install-menu", help="Add Appearance → Extenders → Boot Menu").set_defaults(func=cmd_install_menu)
    sub.add_parser("uninstall-menu", help="Remove Appearance → Extenders → Boot Menu").set_defaults(func=cmd_uninstall_menu)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BrokenPipeError:
        return 0
    except Exception as exc:  # noqa: BLE001 — CLI surface
        note(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
