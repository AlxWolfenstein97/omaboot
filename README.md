# OmaBoot

**The Limine boot menu, the one with your snapshots, keeps the Tokyo Night
colors it had on install day, whatever theme you use now. OmaBoot repaints it
from any Omarchy theme, picked from a picture of each.**

Catppuccin-inspired: the colors follow [Catppuccin's Limine port](https://github.com/catppuccin/limine), and it works with every Omarchy theme.

![OmaBoot on Hackerman: the Limine menu in Hackerman's colors, drawn as Limine draws it](preview.png)

## Install

OmaBoot only works on machines that start with Limine. Older installs, BIOS
machines, Intel Macs and some installs alongside Windows use it. A new UEFI
install usually boots with systemd-boot, which has no menu colors to theme. To
see which one you have, run:

```bash
omarchy boot backend
```

If it says `limine`, add OmaBoot by pasting this into a terminal:

```bash
omarchy plugin add https://github.com/AlxWolfenstein97/omaboot.git --enable
~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/install.sh
```

The second line asks before it adds a Boot Menu entry to your Appearance menu. If
Pillow (`python-pillow`, which draws the picker's pictures) isn't installed
yet, it offers to install that too. Add `--yes` to answer yes to everything.

On a machine without Limine, OmaBoot still installs, so you can look. Every
picture then carries a band saying which boot menu the machine has instead.
Pick one anyway and it tells you why it can't, changes nothing, and ends as a
failure; there's no option to force it. The pictures stay Limine-shaped, since
that's what OmaBoot would make.

On systemd-boot, [OmaVT](https://github.com/AlxWolfenstein97/omavt) is the
one to look at: it colors the text console, which every machine has.

## Use it

1. Open **Appearance > Extenders > Boot Menu**. It's the same image picker as
   Theme and Background, with one picture of the boot menu per installed
   theme. The pictures show your own boot menu once OmaBoot has applied a
   theme (until then, a sample): your entries, folders open or closed as
   they are at start, and the first row selected, as Limine shows it when
   you stop it at boot (below).
2. Pick one. A terminal opens and asks for your password, because the boot
   menu's settings live in `/boot`.
3. Reboot to see it.

The boot menu doesn't follow theme switches on its own: changing it needs
your password each time, so it only changes when you pick. That's on
purpose: Omarchy's own boot tools ask for your password too, and you only see
the menu after a reboot anyway, so following every switch wouldn't show you
anything sooner. Pick **Tokyo Night** to get Omarchy's install-day colors back.

## Turn it off or remove it

| You want to | Do this |
|-------------|---------|
| Put Omarchy's own boot colors back | `omaboot clear` (asks for your password) |
| Remove OmaBoot completely | `~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/uninstall.sh --yes` |

Removing it puts Omarchy's own boot colors back first. Run the uninstaller
rather than only `omarchy plugin remove`: removing the plugin folder alone
leaves your last colors in place.

## Good to know

- **Updating:** `omarchy update` doesn't update plugins; `omarchy plugin
  update` does. So none slips by, the end of `omarchy update` tells you
  (in the terminal and as a notification) when OmaBoot or my other plugins
  have a newer version. It only looks, from a post-update hook at
  `~/.config/omarchy/hooks/post-update.d/io.github.alxwolfenstein97.omaboot-update-notice`.
  `install.sh` asks first (`--yes` counts as yes); the quiet start-up never
  turns it on by itself, and it leaves alone any hook of that name it didn't
  write.
  After updating there's nothing to run: the shell reloads its plugins and
  OmaBoot picks up from there.
- **The pictures are what Limine draws.** Limine can't be captured without
  rebooting, so OmaBoot draws the menu with Limine's own font and layout, in
  the colors it writes, and checks that against real screenshots pixel for
  pixel. Only the 16 menu colors, as blocks under the menu, aren't on the
  real screen.
- **`omarchy refresh limine` resets the whole boot menu file** to Omarchy's
  defaults, colors included. Pick again afterwards if you want your theme
  back.

### Secure Boot ends Limine

Turning on Secure Boot from the Omarchy menu (**Setup > Security > Secure
Boot**) first moves a Limine machine to systemd-boot, because Secure Boot
needs it. That's often how an install alongside Windows leaves Limine, and
Omarchy says up front that the move can't be undone. Limine goes, and so do
its colors and the snapshots taken before the switch, which systemd-boot
can't start.

From then on there's no boot menu for OmaBoot to color. Its pictures carry a
band saying so, and picking one changes nothing. Remove OmaBoot then, and
look at [OmaVT](https://github.com/AlxWolfenstein97/omavt) for the console.

| Tokyo Night on Limine | The same picture after the switch to systemd-boot |
| --- | --- |
| ![OmaBoot's picture of the Limine menu on Tokyo Night](preview-tokyo-night.png) | ![The same picture with a red band: not on this machine, it starts with systemd-boot](preview-tokyo-night-systemd-boot.png) |

Not sure which one starts your machine? Stop it at its menu:

- **Limine** waits only a moment, so tap the down arrow over and over while
  the machine boots. The arrow keys move between entries, so they stop it
  without starting anything.
- **systemd-boot** shows no menu at all by default. Hold Space from just after
  your machine's maker logo until the menu appears. If that's hard to time
  (a fast machine, or a screen that wakes up after Omarchy is already
  starting), `systemctl reboot --boot-loader-menu=60` restarts into the menu
  and holds it there for a minute.

Limine's menu is colored, with a tree of entries; systemd-boot's is plain
black and gray, with one line per entry. These are both on Omarchy 4.6.1, in a VM:

| Limine (here in Hackerman's colors from OmaBoot) | systemd-boot (no colors to change) |
| --- | --- |
| ![The real Limine menu in a VM, in Hackerman's colors](limine-real.png) | ![The real systemd-boot menu in a VM: black, with a gray bar on the selected entry](systemd-boot-real.png) |

## Siblings

Same idea for other parts of the desktop, one plugin each:
[Chroma](https://github.com/AlxWolfenstein97/chroma) (GTK apps, matched to
Qt), [OmaVT](https://github.com/AlxWolfenstein97/omavt) (the text console),
[OmaOBS](https://github.com/AlxWolfenstein97/omaobs) (OBS Studio),
[OmaOffice](https://github.com/AlxWolfenstein97/omaoffice) (LibreOffice),
[OmaHud](https://github.com/AlxWolfenstein97/omahud) (MangoHud),
[OmaCursor](https://github.com/AlxWolfenstein97/omacursor) (the mouse
pointer), [OmaWeb](https://github.com/AlxWolfenstein97/omaweb) (websites),
[OmaSteam](https://github.com/AlxWolfenstein97/omasteam) (Steam) and
[OmaChat](https://github.com/AlxWolfenstein97/omachat) (Discord).
[OmaMenu](https://github.com/AlxWolfenstein97/omamenu) makes long names in the
Omarchy menu scroll. None of them needs another. [Chroma's
README](https://github.com/AlxWolfenstein97/chroma#why-these-plugins-exist-no-reason-left-for-gray)
tells the longer story.

<details>
<summary><strong>How it works</strong> (for marketplace review and the curious)</summary>

### What it writes

- **A link to `omaboot`** in `~/.local/bin`, so the commands below work as
  written. Uninstall removes it.
- **One block in `/boot/limine.conf`**, between `### omaboot:start` and
  `### omaboot:end`, holding Limine's color keys: `term_palette`,
  `term_palette_bright`, `term_background`, `term_background_bright`,
  `term_foreground`, `term_foreground_bright`, `backdrop`,
  `interface_branding_color`, `interface_help_color` and
  `interface_help_color_bright`. Those keys are taken out of the rest of the
  file so the block is the only place they're set. Boot entries, timeout,
  branding text and kernel command lines are never changed. Picking another
  theme replaces the block as a whole.
- **`omaboot clear`** removes the block and writes back the colors from
  Omarchy's own `default/limine/limine.conf` (Tokyo Night), not Limine's
  plain grays.
- **The Appearance menu entry**, between `// omaboot:start` markers. Picking
  runs `omaboot-set` in Omarchy's floating terminal, where `sudo` asks for
  your password. Install keeps the Extenders in one order (`Boot Menu`, `Console`, `OBS Studio`, `Office`, `Game Overlay`,
  `Pointer`; [Chroma's README](https://github.com/AlxWolfenstein97/chroma#the-extenders-menu) says why) under a shared lock, and removes
  leftover rows of siblings whose folder was deleted without their
  uninstaller.
- **No theme-set hook.** Changing `/boot` needs a password, so it never
  happens behind your back.
- **Picker pictures** in `~/.cache/omarchy/omaboot/previews/`, and the
  saved copy of your boot menu's titles in `boot-menu.json` next to them.

On any backend but Limine (as `omarchy-boot-backend` reports it), `set` and
`clear` change nothing. OmaBoot edits color lines only and rebuilds nothing.
It has no part in Secure Boot: Omarchy's Secure Boot setup replaces Limine
with systemd-boot, and OmaBoot stops there (see
[Secure Boot ends Limine](#secure-boot-ends-limine)).

### Colors

Both palette rows are Omarchy's 16 terminal colors (`color0` to `color15`),
so the boot menu, the console and the terminal agree. `tests/parity.py`
checks three things for every stock theme: the rows match the terminal
colors; the menu colors (branding, help, backgrounds, text) match Omarchy's
own stock boot menu; and the Catppuccin themes match the official
[catppuccin/limine](https://github.com/catppuccin/limine) themes, except
where Omarchy's own menu chooses differently (green branding instead of the
accent, and the lighter background as the bright background). CI runs it on
every push.

### Pictures

Limine has no way to render off-screen, and theme authors aren't asked for
boot screenshots. So OmaBoot draws the screen the way Limine does: Limine's
own 8x16 font (`lib/limine-font.bin`, from Limine 12.11.3, BSD-2; see
`lib/limine-font.LICENSE`) in its 9-pixel cells, and the layout rules of its
menu code: the branding, the help rows for the selected entry, the entry tree
with its box-drawing lines centered on the screen, the selected entry in
reverse video and its first comment near the bottom. `tests/limine_screen.py`
renders the menu of a Limine test VM in three themes and compares it with
real screenshots of that VM (`tests/reference/limine-screen/`): they match
pixel for pixel. CI runs it on every push. [tools/vm](tools/vm/README.md)
retakes those screenshots in throwaway VMs when Limine changes.

The picker's picture is a 768x432 screen doubled to 1536x864. Limine draws
its font 1:1 below about 2560x1440, so that reads like a laptop screen, where
a full-HD one would make the text too small for a picker tile. Below the
tree, `term_palette` and `term_palette_bright` show as two rows of blocks,
which the real screen doesn't have.

The entry tree is your own. `/boot/limine.conf` can only be read as root, so
whenever OmaBoot reads it with your password (to apply or clear colors), it
keeps a small copy in `~/.cache/omarchy/omaboot/boot-menu.json`: each entry's
title, depth, whether a folder starts open (`/+`), whether it boots, and its
first comment. Paths, command lines and the `machine-id=` comment are never
kept. The picture then shows what Limine shows when you stop it at boot: closed folders' contents hidden, the first entry that boots selected
(Omarchy's `default_entry`, its kernel), its first comment at the bottom, and
`S Firmware Setup` only on a UEFI machine. Until OmaBoot has applied a theme,
and in the repo's pictures (`OMABOOT_SAMPLE_MENU=1`), you see the sample: the
`linux-omarchy` tree with five snapshots open (dated from when the installed
Omarchy version arrived, read from pacman), plus `EFI fallback` on a UEFI
machine, so a published picture never shows anyone's own menu.

When `omarchy-boot-backend` reports anything but `limine`, `boot_warning`
adds a full-width band in the theme's red color slot below the color blocks,
naming the boot menu the machine has. The picker's side
stripes land on it, so every tile shows it. `OMABOOT_SAMPLE_MENU=1` leaves it
out. A pick there exits 1 with the reason; the quiet path (`--quiet`) exits
0 silently, so nothing complains on every theme switch.

Pictures render in parallel and skip themes whose `colors.toml` and saved
menu haven't changed. Snapshots made after the last apply show up after the
next one. Stock themes made for other hardware are left out, as in
`omarchy theme list`.

### Setup, consent and removal

`omarchy plugin add` only copies the code. The menu entry changes your
Omarchy config, so `install.sh` asks first; `--yes` answers yes. When the
shell starts, OmaBoot's service only restores what you already agreed to.
Family shortcuts live in Chroma: `chroma/tools/arm-all-family.sh` sets up
every installed sibling, and `chroma/tools/wipe-all-family.sh` runs each
one's `uninstall.sh --yes`.

`uninstall.sh --yes` runs `omaboot clear` (with `sudo`), removes the menu
entry, cache and state, removes Pillow only if this install pulled it in and
nothing else needs it, then removes the plugin. Without `--yes` it asks about
the package in the terminal. It leaves a small note at
`~/.local/state/omarchy/omaboot/uninstalled` that the next install reads and
deletes; `wipe-all-family.sh --purge-tombstones` removes the notes too.
`omarchy plugin remove` on its own only deletes the folder.

### Command line

```sh
omaboot list                        # themes with a colors.toml
omaboot show tokyo-night            # the block a theme would write
omaboot set tokyo-night             # write it to /boot/limine.conf (sudo)
omaboot set tokyo-night --dry-run   # print the patched file instead
omaboot clear                       # Omarchy's own colors back (sudo)
omaboot preview                     # draw every picture
omaboot switcher                    # open the picker, print the chosen theme
omaboot current                     # the theme last applied
bash ~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/check.sh
```

A weekly job also compares the Catppuccin files those checks use with Catppuccin's current Limine port (`tests/upstream.txt`), so a change on their side shows up on its own. It also watches Limine itself: when a new Limine release adds or drops one of its color settings (`tests/app-watch.txt`), the job fails so somebody looks.

### Credits

- [catppuccin/limine](https://github.com/catppuccin/limine): the reference in
  the parity test.
- [Limine](https://github.com/limine-bootloader/limine): the bootloader.
- [Omarchy](https://omarchy.org/): the theme pipeline, image picker and the
  default boot colors OmaBoot puts back.

</details>

## License

MIT, see [LICENSE](LICENSE). `lib/limine-font.bin` is Limine's built-in font (BSD-2-Clause, see
[lib/limine-font.LICENSE](lib/limine-font.LICENSE)).
