# Test VMs

OmaBoot's and OmaVT's pictures are checked against real screens:
`tests/reference/limine-screen/` here and `tests/reference/console-screen/` in
OmaVT are screenshots of Omarchy test installs in QEMU. CI only compares
against them, so nothing here runs on push. Retake them when Limine, the
kernel console or Omarchy's boot setup changes.

Run it on a real Omarchy machine (QEMU uses KVM; not from inside a VM).
Everything goes in one folder, `~/.cache/omavm`, and `omavm clean` deletes it
and drops the packages `omavm need` added, so nothing is left behind.

```bash
tools/vm/omavm need               # QEMU, OVMF, socat, mtools (recorded)
tools/vm/omavm fetch              # the ISO of your Omarchy version, checked
tools/vm/omavm install limine     # BIOS: Omarchy installs Limine
tools/vm/omavm install uefi       # UEFI: Omarchy installs systemd-boot
tools/vm/omavm unlock limine      # after the install reboots: unlock, wait for SSH
...
tools/vm/omavm clean              # all gone
```

Each install is unattended (15-30 minutes, 40 GB sparse disk, 6 GB RAM) from
`user_configuration.json` and `user_credentials.json`, in the shape of
omarchy-iso's own CI. The test login is `tester` with the password and LUKS
passphrase `omarchy`, with passwordless sudo, SSH reachable only from this
machine.

**Limine menus** (OmaBoot): with the limine VM unlocked,
`tools/vm/shoot-omaboot hackerman catppuccin catppuccin-latte` writes each
theme's colors into the guest's `limine.conf`, reboots holding the menu, and
saves the screenshots as the test references. Then run `bash check.sh`.

**Consoles** (OmaVT): `omavm boot limine big` (2560×1440, so the kernel picks
Terminus 16×32), unlock, log in on tty2 as tester (`omavm keys limine
ctrl-alt-f2`, `omavm type …`) and run `fastfetch` once. Then
`tools/vm/shoot-omavt limine ~/path/to/omavt hackerman catppuccin
catppuccin-latte`.

**systemd-boot's menu** shows no colors to change. `omavm menu uefi out.png`
holds it (through the desktop's own terminal; polkit refuses it over SSH),
which is how `systemd-boot-real.png` was made.

Good to know:
- Over SSH, `omavt set` and `omaboot set` want a terminal for sudo: run them
  under `script -qc '…' /dev/null`, and set `OMARCHY_PATH=/usr/share/omarchy`
  for uninstall scripts.
- A truecolor console repaints only when drawn: switch consoles before a shot.
- `qemu-img snapshot -c clean ~/.cache/omavm/<vm>/disk.qcow2` while stopped
  keeps a fresh install to go back to (`-a clean`).
