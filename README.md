# OmaBoot

**Omarchy themes your desktop. OmaBoot carries the same palette into the Limine
bootloader (when Limine is the active boot backend) — mockup previews in the
Appearance menu, then a managed color block in `/boot/limine.conf`.**

![OmaBoot on Hackerman — Limine mockup wearing the Omarchy palette](preview.png)

Stock Omarchy paints Hyprland, the terminal, and your GTK apps. The boot menu
keeps the install-day Tokyo Night hex. Your desktop wears Hackerman neon; the
firmware menu still looks like 2024.

OmaBoot closes that gap the same way an Appearance image picker:
labelled image picker, one mockup per installed theme, then sudo in Omarchy’s
floating terminal to patch `/boot/limine.conf`. Install / wipe stay in the
TTY you started. Boot is not user-land, so apply is **not** tied to
`omarchy theme set`.

## Goals (and honest limits)

These plugins extend Omarchy’s theme system **without requiring theme
authors — or you — to ship anything extra**. Official themes, your forks, and
third-party installs all work as long as they have a `colors.toml`. That
“every theme” contract is intentional: once the desktop can follow farther,
making *another* theme is more worth it. Longer origin / stop-line:
[Chroma](https://github.com/AlxWolfenstein97/chroma).

| Goal | What that means here |
|------|----------------------|
| Zero extra assets | No per-theme Limine art. Colors come from `colors.toml` alone. |
| Extreme compatibility | Stock + user + foreign themes all appear in the picker automatically. |
| True Theme Vibe | Mockups use **current** Limine's menu and your theme's colors. Still **not** a framebuffer capture. |
| Carousel-safe | Mockups are 1536×864. Real Limine centers its menu; the picture moves it left so the picker's side stripes show the 16 terminal colors instead of sliced text. |
| Snappy pickers | Mockups warm in parallel across CPU cores and **skip tiles whose `colors.toml` / branding / layout haven’t changed** — reopen is near-instant. |

We are **not** putting WYSIWYG screenshots in themes. Themes stay palette-only;
OmaBoot draws the chrome itself. True pixel-identical boot art would need QEMU /
reboot loops or per-theme bitmaps — that narrows the scope we refuse to narrow.
Omarchy 4.6 already themes its own boot splash; the Limine menu before it gets no per-theme colors, so we draw from the palette against a single Limine layout.

### Why a picker (and no theme-set hook)?

Boot needs sudo and only shows up after reboot — not something to rewrite on
every `omarchy theme set`. The Appearance carousel is still the point: preview how
Limine would wear **every** installed theme’s palette without rebooting twenty
times. Same “one surface, many themes, faster than manual” idea as OmaOBS /
OmaCursor / OmaVT.

## What you get

- **Appearance → Extenders → Boot** in the Omarchy menu — the same image
  picker Omarchy uses for Theme and Background.
- **Live theme discovery** — every Omarchy theme with a `colors.toml` under
  `~/.config/omarchy/themes` or `$OMARCHY_PATH/themes`. Stock themes built for
  other hardware are hidden, matching `omarchy theme list`.
- **Mockups** — Limine's menu (branding, help, the snapshot tree with one
  entry selected) on the left, the 16 terminal colors OmaBoot writes down the
  middle, and the `limine.conf` color lines it writes on the right.
- **Safe patch** — one `### omaboot:start` … `### omaboot:end` block in
  `/boot/limine.conf`. Appended once if missing; replaced as a whole when you
  change themes. Boot entries, timeout, branding *text*, and any custom cmdline
  stay untouched — the patcher never rewrites non-color lines.
- **No theme-set hook** — applying needs a password; pick when you mean it.

## Mockups: True Theme Vibe (not theme-bundled WYSIWYG)

Limine has no headless renderer, and we will not ask theme authors to ship boot
screenshots. Instead the drawer in `lib/omaboot.py` paints a **single** Limine
layout once, then recolors it from each theme’s `colors.toml`. At this point
the Tokyo Night mockup is close enough that asking for a framebuffer feels like
a joke — still not pixel-identical UEFI output, but the *vibe* is there.

**How it was done**

1. Grab a clean **current** Omarchy Limine screen in QEMU (crop the gray
   letterbox), on a real palette — Snapshots populated after a moment,
   `linux-omarchy` entry, **EFI fallback** sibling, selection on a snapshot row.
2. Trace that chrome in Pillow: branding, help rows, the
   `-> linux-omarchy` / Snapshots tree, `[+] N | timestamp` rows (dated from
   when the installed Omarchy version arrived), inverse selection,
   `EFI fallback`, the version stamp.
3. Lay it out for the picker rather than centered like real Limine: the menu
   on the left, `term_palette` and `term_palette_bright` as swatches in the
   middle where the picker's side stripes land, and the color lines OmaBoot
   writes into `limine.conf` on the right.
4. Recolor from every installed theme's `colors.toml`. Themes stay
   palette-only; the plugin owns the art.

The [System snapshots](https://omarchy.org/manual/system-snapshots/) page of the
[Official Omarchy Manual](https://omarchy.org/manual/) still shows a Tokyo Night
boot screen from an older corner-help era — we don’t redistribute that shot.
This release tracks live Limine 12 / current Omarchy 4 chrome from our own QEMU
captures instead.

**Compare — real QEMU capture vs generated mockup (same chrome, Tokyo Night):**

| Real Limine (QEMU — gray letterbox cropped) | OmaBoot mockup |
| --- | --- |
| ![Real Omarchy Limine — Tokyo Night QEMU reference with linux-omarchy, Snapshots, EFI fallback](reference-limine-tokyo-night.png) | ![OmaBoot mockup — same layout, Tokyo Night from colors.toml](preview-tokyo-night.png) |

The picture at the top is the same layout on **Hackerman**. The real shot
above is current Limine (`linux-omarchy`, Snapshots, **EFI fallback**) on
**Tokyo Night**; the mockup uses the same menu and colors, moved aside.

## Marketplace consent (hooks & Appearance menu)

Installing the plugin only drops the code. Appearance menu rows and theme-set hooks
edit your Omarchy config, so they stay **opt-in**.

**Fast path (no prompts)** — from your home folder:

```sh
~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/install.sh --yes
```

`--yes` means: I consent — arm everything this plugin supports, skip Y/n. Interactive `./install.sh` (no `--yes`) still asks — Workshop-safe; `--yes` / arm-all are optional shortcuts.
Appearance menu helper: `./tools/install-style-menu.sh --yes`.

**Arm the whole family in one shot** (arms only what’s already installed — omit any `plugin add` you don’t want):

```sh
~/.config/omarchy/plugins/io.github.alxwolfenstein97.chroma/tools/arm-all-family.sh
```

**Full wipe (this plugin)** — same ease as `install.sh --yes`
(full teardown + `plugin remove`; ledger-only `pkg drop` — only packages this install
recorded pulling; pre-existing deps stay; drop may fail and the package stays if something
else still needs it — e.g. another package you installed later still depends on it — that’s fine):

```sh
~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/uninstall.sh --yes
```

**Wipe the whole family** (runs each plugin’s `uninstall.sh --yes` — same full
teardown as a single-plugin wipe; ledger-only pkg drops, no blanket shared-dep sweep —
drop may fail and stay if something else still requires the package):

```sh
~/.config/omarchy/plugins/io.github.alxwolfenstein97.chroma/tools/wipe-all-family.sh
# optional OCD: add --purge-tombstones (see Tombstones below)
```

### Tombstones (after wipe)

Harmless sticky note at `~/.local/state/omarchy/<plugin>/uninstalled`. The next
install (quiet or loud) uses it to clear same-session `/run` package-prompt
stamps / shared Pillow claims, then deletes the note. Logout/reboot clears those
stamps anyway. The menu entry stays off after wipe because armed state is gone — not
because of the stone. Normal boom-out → loud boom-in (arm-all) does **not** need
`--purge-tombstones`.

Optional OCD wipe of the notes themselves:

```sh
~/.config/omarchy/plugins/io.github.alxwolfenstein97.chroma/tools/wipe-all-family.sh --purge-tombstones
```

Interactive `./install.sh` still asks [Y/n] if you prefer. Quiet shell restarts
only restore what you already armed. `./uninstall.sh --yes` is a full wipe for
that plugin (same teardown family wipe runs); without `--yes` you get TTY
prompts for optional package drops.

## Install

Workshop-style one paste (enable + integrate; installer asks [Y/n]):

```bash
omarchy plugin add https://github.com/AlxWolfenstein97/omaboot.git --enable
~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/install.sh
```

That clones into `~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot` and arms hooks and the Appearance menu after you
confirm. Skip prompts: `~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/install.sh --yes`.

Or from an existing checkout:

```bash
~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/install.sh
omarchy plugin enable io.github.alxwolfenstein97.omaboot
```

## How it works

1. `bin/omaboot-switcher` renders PNG mockups into
   `~/.cache/omarchy/omaboot/previews/`, then opens `omarchy-menu-images`.
2. On selection, the menu launches Omarchy’s floating terminal running
   `omaboot-set`, which asks for sudo and patches `/boot/limine.conf`.
3. Color keys (`term_*`, `backdrop`, branding/help colors) live inside the
   managed block. Everything else in the file is preserved.

## Boot backend support (4.6-aware)

OmaBoot is **Limine-only** (it manages Limine color keys in `limine.conf`).

- **Supported (apply/clear writes):** systems where `omarchy-boot-backend` reports `limine` and `/boot/limine.conf` exists.
- **Unsupported backends:** no-op (no limine config written).
- **Who has Limine:** older installs, BIOS machines, Intel Macs and some installs alongside Windows. A new UEFI install usually boots `systemd-boot`, where OmaBoot does nothing. `omarchy boot backend` tells you which one you have.
- **Secure Boot:** OmaBoot only edits Limine color entries in `limine.conf` (no kernel cmdline/boot image rebuild). Any Secure Boot behavior depends on your existing Limine/Omarchy boot setup.

If you want VT/console *color* theming on systemd-boot, use **OmaVT** (kernel `vt.default_*` params via Omarchy boot cmdline).

CLI:

```sh
omaboot list
omaboot preview              # warm all mockups
omaboot switcher             # picker → prints slug
omaboot show tokyo-night     # print managed block
omaboot set tokyo-night      # patch limine.conf (sudo)
omaboot set tokyo-night --dry-run
omaboot current
```

## Disable vs remove

| Action | What happens |
|--------|----------------|
| `omarchy plugin disable …` | Shell service stops. No theme-set hook — last limine color block stays. |
| `./uninstall.sh` then disable / remove | Menu + cache/state gone. Quiet Service only restores what was already armed — after wipe that’s nothing until a loud install. This TTY runs `omaboot clear` (sudo) — restores **Omarchy default Limine colors (Tokyo Night)**, drops `### omaboot` markers (not bare Limine grays). Optional y/N `pkg drop` of packages this install recorded pulling. |
| `omarchy pkg drop python-pillow` | Optional — only if this install recorded pulling it; may fail/stay if something else still requires it. TTY prompts show why + `pacman Required By`. |

Quiet Service install (`--quiet`): restores already-armed wiring only. Deps + menu consent come from interactive `install.sh`, `--yes`, or
family `arm-all-family.sh`. Menu written only if `// omaboot:start` markers are
missing; `omarchy.menu refresh` + `shell rescanPlugins` so Extender rows show without
a manual shell restart; also scrubs orphan Extender rows for siblings removed without
`uninstall.sh`.

Omarchy `plugin remove` never runs `uninstall.sh` (dir delete only) — always
`./uninstall.sh` first so this TTY can restore Omarchy Tokyo Night boot paint.

**Full wipe** — one shot (`--yes` skips pkg Y/n, ledger-only drops of packages this install recorded pulling (may fail and stay if something else still needs them), and removes the plugin):

```sh
~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/uninstall.sh --yes
```

## Limits, honestly

- Limine only reads the conf at boot — reboot to see the new palette on bare
  metal.
- There is no separate Plymouth-style **Default** tile: Omarchy’s stock Limine
  palette is Tokyo Night in practice, so pick **Tokyo Night** for install-day
  colors.
- `omarchy refresh limine` replaces the whole conf from Omarchy defaults; run
  Appearance → Extenders → Boot again afterwards if you still want a themed palette.

## Check

```sh
bash ~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaboot/check.sh
```

`tests/parity.py` checks the colors against three references: for every stock
theme, the two Limine palette rows equal Omarchy's terminal colors (color0 to
color15), so boot menu, console and terminal agree; the menu colors (branding,
help, backgrounds, foregrounds) equal Omarchy's own stock boot menu; and the
Catppuccin themes equal the official [catppuccin/limine](https://github.com/catppuccin/limine)
themes, except where Omarchy's own menu chooses differently (green branding
instead of the accent, and the lighter background for the bright background).
CI runs it on every push.

## Credits

- **Layout reference:** [`reference-limine-tokyo-night.png`](reference-limine-tokyo-night.png)
  — QEMU capture of current Omarchy Limine on Tokyo Night (`linux-omarchy`,
  Snapshots, EFI fallback; gray letterbox cropped). Compare mockup:
  [`preview-tokyo-night.png`](preview-tokyo-night.png).
- Hero mockup: official **Hackerman** theme (the loudest stock neon Omarchy
  ships).
- Sibling plugins: [OmaOBS](https://github.com/AlxWolfenstein97/omaobs),
  [OmaVT](https://github.com/AlxWolfenstein97/omavt),
  [OmaCursor](https://github.com/AlxWolfenstein97/omacursor),
  [OmaHud](https://github.com/AlxWolfenstein97/omahud),
  [Chroma](https://github.com/AlxWolfenstein97/chroma),
  [OmaOffice](https://github.com/AlxWolfenstein97/omaoffice).
- [Omarchy](https://omarchy.org/) — theme pipeline, Appearance menu image picker,
  and Limine defaults this plugin patches carefully.

## License

MIT — see [LICENSE](LICENSE).
