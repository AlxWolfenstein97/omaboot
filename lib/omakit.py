"""omakit: helpers shared by the Oma* extender plugins.

Synced from oma-workbench/shared/omakit.py by tools/sync-shared.sh. Do not edit
a plugin's copy: edit the workbench file and re-sync, so the plugins cannot
drift apart. Each plugin still ships its own copy and stays installable alone.

Nothing here knows a plugin's own paths or environment variables; helpers that
need them take them as arguments.
"""

from __future__ import annotations

import os
import re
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
STYLE_EXTENDER_BLOCKS = (
    "omacursor",
    "omaobs",
    "omaboot",
    "omavt",
    "omahud",
    "omaoffice",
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


def atomic_write(path: Path, content: str | bytes, mode: int = 0o644) -> None:
    """Replace ``path`` in one step: a crash leaves the old file or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb" if isinstance(content, bytes) else "w",
                       **({} if isinstance(content, bytes) else {"encoding": "utf-8"})) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def remove_marked(content: str, start: str, end: str) -> str:
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end) + r"\n?", re.S)
    return pattern.sub("", content)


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


def bust_image_picker_cache(preview_root: Path, cache_dir: Path) -> None:
    """Invalidate omarchy-menu-images' rows and JPEG thumbnails for one preview dir.

    ``cache_dir`` is the picker's cache (~/.cache/omarchy/image-selector).
    Both the row lists and the thumbnails must go: the thumbnails are keyed by
    path, so a re-rendered tile would otherwise keep its old picture."""
    try:
        os.utime(preview_root, None)
    except OSError:
        pass

    if not cache_dir.is_dir():
        return

    needle = str(preview_root.resolve())
    for path in cache_dir.iterdir():
        name = path.name
        if not (
            name.endswith(".rows")
            or name.endswith(".signature")
            or name.endswith(".fast-signature")
            or name.endswith(".rows.lock")
        ):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if needle in text or str(preview_root) in text:
            path.unlink(missing_ok=True)

    index = cache_dir / "index.tsv"
    if index.is_file():
        try:
            lines = index.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            lines = []
        kept: list[str] = []
        for line in lines:
            parts = line.split("\t")
            if parts and (needle in parts[0] or str(preview_root) in parts[0]):
                if len(parts) >= 3:
                    (cache_dir / f"{parts[2]}.jpg").unlink(missing_ok=True)
                    (cache_dir / f"{parts[2]}.jpg.lock").unlink(missing_ok=True)
                continue
            kept.append(line)
        try:
            atomic_write(index, ("\n".join(kept) + ("\n" if kept else "")))
        except OSError:
            pass
