"""omakit: helpers shared by the Oma* extender plugins.

The source is Chroma's tools/omakit.py; tools/sync-shared.sh there copies it
into each plugin. Do not edit a plugin's copy: edit Chroma's and re-sync, so the
plugins cannot drift apart. Each plugin still ships its own copy and stays
installable alone.

Nothing here knows a plugin's own paths or environment variables; helpers that
need them take them as arguments.
"""

from __future__ import annotations

import os
import re
import sys
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # imported lazily: the warm picker path never needs them
    from concurrent.futures import ProcessPoolExecutor

HEX_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")

EXTENDER_PARENT = '  "appearance.extenders": {"icon": "\U000f03d8", "label": "Extenders"},'

# File order of the plugins' Appearance → Extenders menu blocks.
# Appearance > Extenders order. Downstairs first, in the order you meet them
# when the machine starts (Boot Menu, then Console); then the desktop by how
# often people open the app (OBS Studio, Office, Game Overlay); Pointer last,
# since it's seldom used on Omarchy, but should look right when it is.
STYLE_EXTENDER_BLOCKS = (
    "omaboot",
    "omavt",
    "omaobs",
    "omaoffice",
    "omahud",
    "omacursor",
)


# --------------------------------------------------------------------------- colors


def parse_hex(value: str, fallback: str) -> str:
    raw = (value or fallback).strip().strip('"').strip("'")
    if not HEX_RE.match(raw):
        raw = fallback
    if not raw.startswith("#"):
        raw = "#" + raw
    return raw.lower()


def bare_hex(value: str, fallback: str = "000000") -> str:
    return parse_hex(value, fallback).lstrip("#")


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    h = bare_hex(value)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(c))) for c in rgb))


def mix(a: str, b: str, t: float) -> str:
    ar, ag, ab = hex_to_rgb(a)
    br, bg, bb = hex_to_rgb(b)
    return rgb_to_hex(
        (
            round(ar + (br - ar) * t),
            round(ag + (bg - ag) * t),
            round(ab + (bb - ab) * t),
        )
    )


def lighten(color: str, amount: float) -> str:
    return mix(color, "#ffffff", amount)


def darken(color: str, amount: float) -> str:
    return mix(color, "#000000", amount)


def contrast_ratio(a: str, b: str) -> float:
    """WCAG contrast ratio between two colors (1.0 to 21.0)."""
    def lum(color: str) -> float:
        out = []
        for c in hex_to_rgb(color):
            c = c / 255
            out.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def read_colors_toml(path: Path) -> dict[str, str]:
    """The key = "value" pairs of a colors.toml, as written (no derived shades)."""
    data: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        key = key.strip()
        if key:
            data[key] = value.strip().strip('"').strip("'")
    return data


def theme_color_tool() -> str | None:
    found = shutil.which("omarchy-theme-color")
    if found:
        return found
    for base in (os.environ.get("OMARCHY_PATH"), "/usr/share/omarchy"):
        if base and (Path(base) / "bin" / "omarchy-theme-color").is_file():
            return str(Path(base) / "bin" / "omarchy-theme-color")
    return None


def resolved_colors(path: Path) -> dict[str, str]:
    """colors.toml resolved the way Omarchy's terminal templates see it.

    omarchy-theme-color fills in shades a theme leaves out (bright_foreground,
    bright_red, ...) with Omarchy's own cascade, so the console gets exactly
    the colors Omarchy's terminals get. Raw values are the fallback when the
    tool is missing.
    """
    raw = read_colors_toml(path)
    tool = theme_color_tool()
    if not tool:
        return raw
    try:
        out = subprocess.run([tool, "--file", str(path), "--all"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return raw
    if out.returncode != 0:
        return raw
    resolved = dict(raw)
    for line in out.stdout.splitlines():
        key, _, value = line.partition("\t")
        if key and value:
            resolved[key.strip()] = value.strip()
    return resolved


# --------------------------------------------------------------------------- themes


def omarchy_path() -> Path:
    return Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy"))


def slugify(name: str) -> str:
    cleaned = re.sub(r"<[^>]+>", "", name or "")
    return cleaned.strip().lower().replace(" ", "-")


def pretty_name(slug: str) -> str:
    return re.sub(
        r"(^|-)([a-z])",
        lambda m: (" " if m.group(1) == "-" else "") + m.group(2).upper(),
        slugify(slug),
    )


def theme_available(entry: Path, root: Path) -> bool:
    """Respect Omarchy's hardware-only gate for stock themes.

    A built-in theme for another machine ships a ``hardware`` file listing the
    device-tree compatible strings it targets (for example the ARM-only
    anduril-bluechip theme).  Omarchy's own ``omarchy theme list`` hides those;
    extenders scan the stock theme directory directly and must apply the same
    gate so they never offer a theme that cannot work here.  User themes are
    never gated: dropping one in ~/.config/omarchy/themes is an explicit choice.
    """
    hardware = entry / "hardware"
    if root != omarchy_path() / "themes" or not hardware.is_file():
        return True
    try:
        wanted = {
            line.strip().lower()
            for line in hardware.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
    except OSError:
        return True
    if not wanted:
        return True
    for source in (
        Path("/proc/device-tree/compatible"),
        Path("/sys/firmware/devicetree/base/compatible"),
    ):
        try:
            data = source.read_bytes()
        except OSError:
            continue
        have = {
            item.decode("utf-8", "replace").strip().lower()
            for item in data.split(b"\0")
            if item.strip()
        }
        return bool(wanted & have)
    return False


def list_theme_slugs(user_themes: Path, stock_themes: Path) -> list[str]:
    """Every theme with a colors.toml, user themes first, hardware gate applied."""
    found: set[str] = set()
    for root in (user_themes, stock_themes):
        if not root.is_dir():
            continue
        for entry in root.iterdir():
            if entry.name.startswith("."):
                continue
            if (entry.is_dir() or entry.is_symlink()) and (entry / "colors.toml").is_file() \
                    and theme_available(entry, root):
                found.add(entry.name)
    return sorted(found)


def theme_dir(slug: str, user_themes: Path, stock_themes: Path) -> Path | None:
    """A theme's folder, user themes shadowing stock ones of the same name."""
    slug = slugify(slug)
    for root in (user_themes, stock_themes):
        candidate = root / slug
        if (candidate / "colors.toml").is_file():
            return candidate
    return None


def current_omarchy_slug(theme_name_file: Path) -> str | None:
    if theme_name_file.is_file():
        return slugify(theme_name_file.read_text(encoding="utf-8").strip())
    return None


# --------------------------------------------------------------------------- pin
# Theme mixing, the same for every picker extender. A plugin follows the
# desktop theme until you pick (or `set`) a different one: then it is pinned
# and desktop switches leave it alone. Picking the desktop's own theme, or
# `<plugin> follow`, unpins it. The pin is one line in <state>/pin.


def read_pin(state: Path) -> str | None:
    try:
        slug = (state / "pin").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return slug or None


def clear_pin(state: Path) -> None:
    (state / "pin").unlink(missing_ok=True)


def record_pick(state: Path, slug: str, desktop: str | None) -> bool:
    """Remember an explicit pick. Returns True when it pins."""
    if desktop and slug == desktop:
        clear_pin(state)
        return False
    atomic_write(state / "pin", slug + "\n")
    return True


def sync_slug(state: Path, desktop: str | None, available) -> str | None:
    """The theme a theme-set sync should apply: the pin if it still exists,
    else the desktop theme. A pin whose theme was removed is dropped."""
    pin = read_pin(state)
    if pin:
        if available(pin):
            return pin
        clear_pin(state)
    return desktop


# --------------------------------------------------------------------------- files


def write_if_changed(path: Path, content: str | bytes, mode: int | None = None) -> bool:
    """atomic_write, but only when the content differs; True when it wrote.

    For files another program watches (Hyprland reloads its whole config
    when a file it reads is written, even with the same content, and a
    reload resets runtime state such as the screen zoom)."""
    try:
        current = path.read_bytes()
        wanted = content if isinstance(content, bytes) else content.encode("utf-8")
        if current == wanted:
            return False
    except OSError:
        pass
    atomic_write(path, content, mode)
    return True


def atomic_write(path: Path, content: str | bytes, mode: int | None = None) -> None:
    """Replace ``path`` in one step: a crash leaves the old file or the new one.

    A link is followed and the file it points at is replaced, so a dotfile
    kept in a dotfiles folder stays linked. An existing file keeps its
    permissions unless ``mode`` says otherwise; a new one gets 0644."""
    target = Path(os.path.realpath(path))
    if mode is None:
        try:
            mode = target.stat().st_mode & 0o7777
        except OSError:
            mode = 0o644
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.", suffix=".tmp")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb" if isinstance(content, bytes) else "w",
                       **({} if isinstance(content, bytes) else {"encoding": "utf-8"})) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def remove_marked(content: str, start: str, end: str) -> str:
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end) + r"\n?", re.S)
    return pattern.sub("", content)


def remove_marked_block(content: str, start: str, end: str) -> str:
    """remove_marked, plus the blank lines after the block, so taking a block
    out and putting it back never leaves an extra blank line behind."""
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end) + r"\n(?:[ \t]*\n)*", re.S)
    return pattern.sub("", content)


def insert_after_autostart(content: str, block: str) -> str:
    """Put a marked block (ending in one newline) right after hyprland.lua's
    require("hypr.autostart") line, with one blank line after it; at the end
    when that line is missing."""
    anchor = re.search(r'^require\("hypr\.autostart"\)[^\n]*\n', content, re.M)
    if anchor:
        return content[:anchor.end()] + block + "\n" + content[anchor.end():]
    return content.rstrip("\n") + "\n\n" + block



# --------------------------------------------------------------------------- root


def as_root(args: list[str]) -> "subprocess.CompletedProcess[str] | None":
    """One system command as root: directly when already root, else through
    sudo, and only from a terminal, where sudo can ask for the password.
    Never a script. Name commands bare, so sudo finds them on its own
    secure_path (root's to change), never through the caller's PATH. None
    when there is no terminal to ask in."""
    if os.geteuid() == 0:
        return subprocess.run(args, check=False, capture_output=True, text=True)
    if not sys.stdin.isatty():
        return None
    return subprocess.run(["sudo", "--", *args], check=False, capture_output=True, text=True)


def root_failed(what: str, result: "subprocess.CompletedProcess[str] | None",
                hint: str = "") -> RuntimeError:
    """The error for a failed as_root step; hint says how to run it in a terminal."""
    if result is None:
        return RuntimeError(f"{what}: this needs root, and sudo can only ask in a terminal"
                            + (f" ({hint})" if hint else ""))
    err = (result.stderr or result.stdout or "").strip() or f"exit {result.returncode}"
    return RuntimeError(f"{what}: {err}")

# --------------------------------------------------------------------------- menu


def ensure_extender_parent(content: str) -> str:
    """Define the shared Appearance → Extenders row once, before its children."""
    if re.search(r'^[ \t]*"appearance\.extenders"[ \t]*:', content, re.M):
        return content
    brace = content.find("{")
    if brace < 0:
        raise RuntimeError("menu config has no root object")
    return content[: brace + 1] + "\n" + EXTENDER_PARENT + content[brace + 1 :]


def prune_extender_parent(content: str) -> str:
    """Drop the shared parent once the last extender child is gone."""
    if re.search(r'"appearance\.extenders\.[^"]+"', content):
        return content
    return re.sub(
        r'^[ \t]*"appearance\.extenders"[ \t]*:[ \t]*\{[^\n]*\},[ \t]*\n?',
        "",
        content,
        flags=re.M,
    )


def normalize_style_extender_menu_order(menu_path: Path) -> None:
    """Keep Extender rows in a stable file order.

    Each plugin's install-menu inserts at the top of the extensions object, so
    whichever service warms last wins the first slot and the Extenders submenu
    shuffles. Extract known blocks and rewrite them in a fixed sequence.
    """
    if not menu_path.is_file():
        return
    text = menu_path.read_text(encoding="utf-8")
    found: dict[str, str] = {}
    for name in STYLE_EXTENDER_BLOCKS:
        start, end = f"  // {name}:start", f"  // {name}:end"
        pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
        match = pattern.search(text)
        if not match:
            continue
        found[name] = match.group(0).strip("\n")
        text = pattern.sub("", text)
    if not found:
        return
    text = re.sub(r"\n{3,}", "\n\n", text)
    blocks = "\n\n".join(found[name] for name in STYLE_EXTENDER_BLOCKS if name in found)
    idx = text.rfind("}")
    if idx < 0:
        return
    head, tail = text[:idx].rstrip(), text[idx:]
    if head and not head.endswith("\n"):
        head += "\n"
    new = head + "\n" + blocks + "\n" + tail
    if not new.endswith("\n"):
        new += "\n"
    try:
        old = menu_path.read_text(encoding="utf-8")
    except OSError:
        old = ""
    if new != old:
        atomic_write(menu_path, new)


def uninstall_menu_entry(menu: Path, start: str, end: str) -> None:
    """Remove one plugin's marked block, and the shared parent if it was the last."""
    if not menu.is_file():
        return
    content = menu.read_text(encoding="utf-8")
    if start in content:
        content = remove_marked(content, start, end)
        atomic_write(menu, prune_extender_parent(content))


# --------------------------------------------------------------------------- previews


def input_token(path: Path | None) -> str:
    """Cheap staleness key (mtime_ns:size) for colors.toml / PSF / etc."""
    if path is None:
        return "none"
    try:
        st = path.stat()
    except OSError:
        return "missing"
    return f"{st.st_mtime_ns}:{st.st_size}"


def preview_meta_path(dest: Path) -> Path:
    return Path(str(dest) + ".meta")


def preview_fresh(dest: Path, fingerprint: str) -> bool:
    if not dest.is_file():
        return False
    try:
        return preview_meta_path(dest).read_text(encoding="utf-8").strip() == fingerprint
    except OSError:
        return False


def write_preview_meta(dest: Path, fingerprint: str) -> None:
    try:
        preview_meta_path(dest).write_text(fingerprint + "\n", encoding="utf-8")
    except OSError:
        pass


def preview_pool(workers: int) -> "ProcessPoolExecutor":
    # Python 3.14 defaults to forkserver; that re-imports __main__ for every
    # worker when bin/* runs `python3 lib/<plugin>.py`. fork inherits the
    # already-loaded module and actually parallelizes Pillow work.
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor

    try:
        ctx = mp.get_context("fork")
    except ValueError:
        ctx = mp.get_context()
    return ProcessPoolExecutor(max_workers=workers, mp_context=ctx)


def prewarm_picker_cache(preview_root: Path) -> None:
    """Warm omarchy-menu-images' thumbnail cache in the background.

    Otherwise the first real open spends ~100 ms turning our already
    1536x864 tiles into the picker's JPEG cache. --cache-only does that and
    exits, so run it detached and at low priority: install stays quick and
    the picker opens from a warm cache.
    """
    if not preview_root.is_dir():
        return
    command = [
        "timeout",
        "120",
        "nice",
        "-n",
        "10",
        "ionice",
        "-c",
        "3",
        "omarchy-menu-images",
        "--cache-only",
        str(preview_root),
    ]
    try:
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        # A trimmed system may lack nice/ionice; the picker still works.
        try:
            subprocess.Popen(
                ["omarchy-menu-images", "--cache-only", str(preview_root)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            pass


# --------------------------------------------------------------------------
# Desktop framing for picker mockups, after Omarchy 4.6.1's own theme
# previews: windows on the theme's wallpaper, with Hyprland's gap and a
# 2 px border in the theme's active-border color.

WALLPAPER_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")


def first_wallpaper(directory: Path | None) -> Path | None:
    """The theme's first still wallpaper, the one Omarchy shows first."""
    folder = (directory / "backgrounds") if directory else None
    if not folder or not folder.is_dir():
        return None
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in WALLPAPER_SUFFIXES and path.is_file():
            return path
    return None


def active_border_colors(directory: Path | None, fallback: str = "#888888") -> list[tuple[int, int, int]]:
    """Hyprland's active-border colors for a theme, as Omarchy picks them:
    hyprland_active_border (one color or a gradient), else accent."""
    colors: dict[str, str] = {}
    if directory and (directory / "colors.toml").is_file():
        try:
            colors = read_colors_toml(directory / "colors.toml")
        except (OSError, ValueError):
            colors = {}
    raw = str(colors.get("hyprland_active_border") or "")
    found = re.findall(r"rgba?\(\s*([0-9a-fA-F]{6})[0-9a-fA-F]{0,2}\s*\)", raw)
    found += re.findall(r"#([0-9a-fA-F]{6})\b", raw) if not found else []
    if found:
        return [hex_to_rgb("#" + value) for value in found]
    accent = colors.get("accent") or fallback
    return [hex_to_rgb(parse_hex(accent, fallback))]


def cover(image, box_w: int, box_h: int):
    """Scale and center-crop an image to fill box_w × box_h."""
    from PIL import Image

    image = image.convert("RGB")
    scale = max(box_w / image.width, box_h / image.height)
    resized = image.resize(
        (max(1, int(image.width * scale + 0.5)), max(1, int(image.height * scale + 0.5))),
        Image.Resampling.LANCZOS,
    )
    left = (resized.width - box_w) // 2
    top = (resized.height - box_h) // 2
    return resized.crop((left, top, left + box_w, top + box_h))


def paint_wallpaper(img, wallpaper: Path | None, fill: tuple[int, int, int]) -> bool:
    """Fill img with the wallpaper (or a flat color). True if one was used."""
    from PIL import Image

    if wallpaper is not None:
        try:
            with Image.open(wallpaper) as source:
                source.draft("RGB", (img.width * 2, img.height * 2))
                img.paste(cover(source, img.width, img.height), (0, 0))
                return True
        except (OSError, ValueError):
            pass
    img.paste(fill, (0, 0, img.width, img.height))
    return False


def window_border(img, box: tuple[int, int, int, int], colors: list[tuple[int, int, int]], width: int = 2) -> None:
    """Hyprland-style border just outside box; a gradient runs at 45°."""
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    if len(colors) < 2:
        for k in range(width):
            draw.rectangle((x0 - 1 - k, y0 - 1 - k, x1 + 1 + k, y1 + 1 + k), outline=colors[0] if colors else (136, 136, 136))
        return
    span = max(1, (x1 - x0) + (y1 - y0))

    def color_at(x: int, y: int) -> tuple[int, int, int]:
        t = min(1.0, max(0.0, ((x - x0) + (y - y0)) / span)) * (len(colors) - 1)
        i = min(int(t), len(colors) - 2)
        f = t - i
        a, b = colors[i], colors[i + 1]
        return tuple(int(a[c] + (b[c] - a[c]) * f) for c in range(3))  # type: ignore[return-value]

    for k in range(width):
        left, top, right, bottom = x0 - 1 - k, y0 - 1 - k, x1 + 1 + k, y1 + 1 + k
        for x in range(left, right + 1, 2):
            draw.line((x, top, x + 1, top), fill=color_at(x, top))
            draw.line((x, bottom, x + 1, bottom), fill=color_at(x, bottom))
        for y in range(top, bottom + 1, 2):
            draw.line((left, y, left, y + 1), fill=color_at(left, y))
            draw.line((right, y, right, y + 1), fill=color_at(right, y))
