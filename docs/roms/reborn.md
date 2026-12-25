# Y2 Reborn on the SD card

[Y2 Reborn](https://github.com/SchulzCode/Y2Reborn) is a music player app on
[Y2Linux](https://github.com/SchulzCode/Y2Linux), a Linux 6.18 + Buildroot system made for the Y2.
Its installer writes to the eMMC, which is exactly what a dead eMMC can't take. `roms/reborn/`
installs it onto the card instead and patches the few places that insist on the eMMC.

Tested: **Y2Linux 1.0.0-beta.9.3.46** (installed) and **9.3.71** (updated with `update.sh`) on one
unit, with a 32 GB card. **Updating:** [reborn-update.md](reborn-update.md); don't use Software Update.

## Install

```sh
roms/reborn/factory/build.sh --package <unpacked Y2Linux release>   # builds roms/reborn/factory/build/y2-factory-sd
sudo roms/reborn/install.sh /dev/sdX --dumps dumps --package <unpacked Y2Linux release> \
     --system-img <stock system.img> --factory roms/reborn/factory/build/y2-factory-sd \
     --ssh-key ~/.ssh/id_ed25519.pub
```

- `--package`: the release folder with `BOOTIMG.img`, `Y2ROOT.img`, `Y2DATA.img`, `manifest.json`.
- `--system-img`: the stock Innioasis `system.img` (the 3.2.8 firmware package's matches). Reborn
  takes the Wi-Fi/Bluetooth firmware from it. Without it, the radios stay off until you copy
  `system.img` over USB into the "Firmware" storage.
- `--factory`: the patched factory tool (below). Without it, Wi-Fi and Bluetooth don't start.
- `--ssh-key`: Reborn's public build has no SSH key; this one gives you root SSH over USB.
- `--logo`: a boot logo instead of your eMMC's own ([boot-logo.md](../boot-logo.md)).

The script builds everything in a temporary folder first, shows the plan and asks for `YES`, then
writes and reads back every piece. It needs a card of 16 GB or more.

| Partition | Start (sector) | Size | Content |
| --- | --- | --- | --- |
| boot region | 0 | 128 MiB | preloader v1, eMMC copy, LK v3, patched Reborn boot image |
| p1 FAT32 `Y2SD` | 262144 | 64 MiB | free |
| p2 ext4 `y2root` | 393216 | 1 GiB | empty, for the [Alpine ROM](alpine.md) |
| p3 ext4 `Y2ROOT` | 2490368 | 512 MiB | Reborn's system |
| p4 extended | 3538944 | rest | |
| p5 ext4 `Y2MEDIA` | 3742720 | rest | Internal Storage: your music |
| p6 ext4 `Y2DATA` | last 2 GiB | 2 GiB | settings, pairing, logs |

## First boot

- With USB plugged in, the Y2 shows a charging screen and waits: press and release the power
  button to start Reborn.
- On the first boot after an install the USB connection may be dead (the PC sees the device but no
  traffic): power off, unplug, power on, plug in again.
- Wi-Fi/Bluetooth firmware is imported from `system.img` in the background. The importer waits
  until the file's time is 5 s in the past **by the Y2's clock**; if the clock is behind, it waits
  forever. Over SSH: `date -u -s @<epoch>; hwclock -w -u`, then
  `y2-platform firmware install /data/firmware/inbox/system.img`.

## USB: files and SSH

- **Files:** the PC sees an MTP device "Y2Linux Y2" with **Internal Storage**. Copy music there; Reborn
  rescans when the copy is done.
- **SSH:** the Y2 is `10.42.0.1` on a USB network (CDC Ethernet). Give the PC's new interface a
  static `10.42.0.2/24` (NetworkManager: a "manual" IPv4 profile on that interface), then
  `ssh root@10.42.0.1` with the key you installed. The interface name follows the USB port.

## What is patched, and why

### The boot image (`patch_bootimg.py`)

Everything is Reborn's own boot image byte for byte, except:

1. **`sbin/y2-storage`** (`y2-storage-sd`): their partition lookup accepts only the eMMC (controller,
   disk size, exact offsets). The SD branch accepts a partition on the SD controller (`11240000.mmc`)
   by ext4 type, label and UUID. The eMMC branch is unchanged. Under kernel 6.18 the card is
   sometimes `mmcblk0`, sometimes `mmcblk1`; the label lookup doesn't care.
2. **The device tree's `linux,initrd-end`** is hard-coded to the original ramdisk size, and the
   kernel trusts it over the loader. Every ramdisk change must update it, or the kernel reports
   `Initramfs unpacking failed: read error`. (`Y2_LOGLEVEL=8` also sets a verbose kernel log.)
3. **Three lines in `init`** call `y2_sd_media`, `y2_sd_services` and `y2_sd_no_ota` once root and
   data are mounted:

### Internal Storage on the card (`y2_sd_media`)

Reborn's "Internal Storage" is `Y2MEDIA`: an ext4 partition that `y2-platform` (a compiled
program) accepts only on the **eMMC controller**, at **start sector 3742720** and **exactly 11460608
sectors** long. The MTP service checks the same. ("SD Card" over MTP is meant for a plain music card:
it needs exactly one filesystem on the card, which a system card can't offer.)

So the card has a real `Y2MEDIA` at sector 3742720, and at every boot `y2_sd_media` copies
`y2-platform` into RAM, changes three literals, and bind-mounts the copy over the original:

| Offset 9.3.46 | Offset 9.3.71 | Literal | Becomes |
| --- | --- | --- | --- |
| 3901755 | 3919539 | `11230000.mmc` (Y2Media's controller) | `11240000.mmc` |
| 4279825 | 4297985 | `11230000.mmc` (`EMMC_CONTROLLER`: volume checks) | `11240000.mmc` |
| 3868032 | 3885496 | `11460608` (Y2Media's size) | the partition's size (8 digits) |

Y2ROOT itself is never written. It only patches a `y2-platform` whose SHA-256 is listed in
`y2-storage-sd`; any other runs unchanged and Internal Storage disappears (your music stays on the
card). `roms/reborn/find_offsets.py <package>` finds the offsets of a new release
([reborn-update.md](reborn-update.md#a-new-release)), and `install.sh`/`update.sh` refuse a release
that isn't listed.

Side effects of the controller swap: `/` and `/data` show as `Ready` instead of
`Failed (wrong controller)` in `y2-platform status storage`, and the status no longer lists the
eMMC's blocks. Their automatic setup answers `NotNeeded` for an existing ext4 `Y2MEDIA`; it only
formats a vfat partition at that position, so it never touches yours.

### Owner services (`y2_sd_services`)

If `/data/y2sd/init.d/` holds executable `S*` scripts, the boot image copies `/etc/init.d` to RAM,
adds one entry that runs them (start in order, stop in reverse) and bind-mounts the copy. The music
sync below uses it. The scripts live on Y2DATA, so they survive Reborn updates.

### Software Update off (`y2_sd_no_ota`)

Reborn's OTA installs through the RECOVERY image, which can't work from the card
([reborn-update.md](reborn-update.md#why-software-update-ota-is-off)). At every boot the boot image
copies `/etc/y2linux/capabilities.json` to RAM, sets `"enabled": false` in its `"ota"` entry and
bind-mounts the copy. Reborn then shows its own "Updates Are Installed with a Computer" page with no
check, download or install, and no update notices. Y2ROOT is never written. If the file doesn't
have exactly one `"enabled": true,` line in that entry (a new format), the hook changes nothing and
logs `Y2SD-OTA: capabilities.json not as expected, Software Update left on`.

### Wi-Fi and Bluetooth (`factory/`)

`y2-factory` builds the radio configuration from the factory records on the eMMC. It finds the eMMC
through `/` and `/data` being its partitions, which fails on an SD boot
(`mounted production eMMC identity/geometry mismatch`). `factory-sd.patch` adds a fallback: the whole
MMC disk on the eMMC controller with the exact production size, opened read-only.
`factory/build.sh --package <release>` builds it from that release's source (static, ARMv7, against
an Alpine sysroot; no root needed) and records the commit in `y2-factory-sd.commit`; the scripts
refuse a build for another release. The installer puts it at `/usr/sbin/y2-factory` (original kept
as `y2-factory.orig`); `update.sh` does it again after replacing Y2ROOT.

## Music sync with Syncthing (optional)

`roms/reborn/y2sd/` runs [Syncthing](https://syncthing.net) for the music folder whenever Wi-Fi is up
and the Y2 is charging (Reborn doesn't sleep while charging, so a sync is never cut short). If a
Wi-Fi network is saved, it switches Wi-Fi on when charging starts and off again afterwards. After
a sync it asks Reborn to rescan. See [roms/reborn/y2sd/README.md](../../roms/reborn/y2sd/README.md).

## Known issues

- Bluetooth audio: upstream has qualified only some headphones; others may need the SBC codec
  (and Wi-Fi off while testing).
- Cards under 16 GB: no Internal Storage (the size must have 8 digits). Not supported by the installer.
- Software Update (OTA) can't run from the card, so the boot image turns it off: update with
  `update.sh` ([reborn-update.md](reborn-update.md)).
- Untested on a Y2: Y2Linux releases other than 9.3.46 and 9.3.71, cards over 32 GB, a fresh install with
  `install.sh` on a second unit. Reports welcome.
