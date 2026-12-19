"""OmaBoot screen check: the picture of the Limine menu is pixel for pixel
what Limine draws. tests/reference/limine-screen holds real screenshots of
Limine 12.11.3 in a VM (BIOS, 1024x768) with OmaBoot's colors for each theme,
and the VM's limine.conf entries; this renders the same menu and compares.

usage: limine_screen.py <omarchy-path> <lib> <scratch>
"""
import os
import sys
from pathlib import Path

omarchy, lib, scratch = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
os.environ.update(OMARCHY_PATH=str(omarchy), OMABOOT_HOME=str(scratch), HOME=str(scratch),
                  OMABOOT_STATE_DIR=str(scratch / "state"),
                  OMABOOT_CACHE_DIR=str(scratch / "cache"))
sys.path.insert(0, lib)
import omaboot  # noqa: E402
from PIL import Image, ImageChops  # noqa: E402

ref = Path(__file__).parent / "reference/limine-screen"
menu = omaboot.parse_boot_menu((ref / "limine.conf").read_text())
omaboot.your_boot_menu = lambda: menu
omaboot.firmware_setup_shown = lambda: False  # the VM boots through BIOS
omaboot.boot_warning = lambda: None
fail = 0
for shot in sorted(ref.glob("*.png")):
    out = scratch / f"{shot.stem}.png"
    omaboot.render_mockup(omaboot.palette_from_theme(shot.stem), out,
                          size=(1024, 768), screen=(1024, 768), blocks=False)
    diff = ImageChops.difference(Image.open(shot).convert("RGB"), Image.open(out).convert("RGB"))
    off = diff.getbbox()
    fail |= off is not None
    print(("FAIL " if off else "ok  ") + f"{shot.stem}: " + (f"differs in {off}" if off else "pixel for pixel"))
sys.exit(fail)
