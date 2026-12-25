# Updating Y2 Reborn on the SD card

A card made by `roms/reborn/install.sh` is updated from a PC with `roms/reborn/update.sh`. It
replaces the system and keeps your music, settings, Bluetooth pairings, Wi-Fi networks and SSH key.
Reborn's own Software Update can't work from the card, so the boot image turns it off (below).

Tested: **9.3.46 → 9.3.71** on one unit (32 GB card). Afterwards the music and Internal Storage,
Wi-Fi, Bluetooth audio (AAC, SOUNDPEATS Air4), SSH (same key, same host key) and the music sync
services all worked.

## Why Software Update (OTA) is off

On the card, Settings → System → Software Update says **"Updates Are Installed with a Computer"**
and offers no check, download or install. That is Reborn's own page for a platform without OTA:
at every boot, `y2_sd_no_ota` sets capability `ota` to not enabled
([how](reborn.md#software-update-off-y2_sd_no_ota)); `dmesg | grep Y2SD-OTA` shows it.

Reborn's Software Update can't work on the card, and it isn't harmless to try:

1. The running system writes the new **recovery image** into RECOVERY, sets `boot-recovery` in the
   MISC partition and restarts. The recovery image then writes the new system and boot image
   (Y2Linux's `recovery.md` in the release package).
2. On the card, RECOVERY (offset `0x4180000`) is whatever your eMMC held when you dumped it, usually
   **stock Android recovery**. Even with the Y2 recovery image there, it has none of the SD
   patches: its partition lookup only accepts the eMMC.
3. At boot the SD patches make `y2-platform` treat the SD controller as the eMMC controller (for
   Internal Storage). During an OTA, `y2-platform` could then write at eMMC positions on the card.
   That can't be ruled out without Y2Linux's source.

At best it refuses ("RECOVERY holds no Y2 recovery image" or "needs a computer"). At worst it
leaves a boot request for a recovery that can't start. If the Y2 ever offers **Update Now** (on a
boot image without the hook, or if `dmesg` says `Software Update left on`), don't press it.

## What an update changes

| Part of the card | `update.sh` |
| --- | --- |
| Boot chain (preloader, LK), logo, eMMC copy | not touched |
| Boot image at `0x3180000` (kernel, modules, rescue) | **replaced**, patched as at install |
| p3 `Y2ROOT` (the system) | **replaced**, then `y2-factory-sd` put in again |
| p5 `Y2MEDIA` (music), p6 `Y2DATA` (settings, pairing, logs, SSH key) | not touched |
| p1 `Y2SD`, p2 `y2root` (Alpine) | not touched |

Kernel and system always come from the same release: the boot image carries the kernel modules
the system loads.

Y2DATA is kept as it is, so a release must use the same data schema (`data_schema_version` in
its `manifest.json`; 1 for every release so far). The music sync on Y2DATA
([roms/reborn/y2sd](../../roms/reborn/y2sd/README.md)) keeps running after an update.

## Update

You need the card in a card reader on a Linux PC, and the new release's **first-install** package
(`Y2Linux-<version>-first-install.zip` from the
[Y2Linux releases](https://github.com/SchulzCode/Y2Linux/releases)), unpacked.

1. **Check the release is supported.** `update.sh` checks this too and stops if anything is missing:

   ```sh
   python3 roms/reborn/find_offsets.py Y2Linux-<version>-first-install
   ```

   If the `y2-platform` hash it prints isn't in `roms/reborn/y2-storage-sd`, this project doesn't
   support that release yet: see [A new release](#a-new-release).
2. **Build the factory tool for that release.** It must come from the same source commit as the
   system:

   ```sh
   roms/reborn/factory/build.sh --package Y2Linux-<version>-first-install
   ```

3. **Power the Y2 off**, take the card out, put it in the reader. Find its name with `lsblk` (e.g. `/dev/sdX`). Unmount any of its partitions your
   desktop mounted.
4. **Update:**

   ```sh
   sudo roms/reborn/update.sh /dev/sdX --package Y2Linux-<version>-first-install \
        --factory roms/reborn/factory/build/y2-factory-sd
   ```

   It checks that the card was made by `install.sh` and that the release is supported, and shows
   the old and new version. After you type `YES`, it saves the current boot image and Y2ROOT to
   `/var/tmp/y2sd-backup-<old version>-<date>` (about 530 MB; `--backup DIR` puts it elsewhere).
   Then it writes the new system and boot image, reads both back, and checks the version and
   `y2-factory` on the card.
5. **Put the card back** and press reset (or power on).

## First boot after an update

- The Wi-Fi/Bluetooth firmware was imported into Y2DATA at install, so it doesn't need importing
  again.
- SSH: the host keys live on Y2DATA, so `ssh root@10.42.0.1` works as before, with no
  host key warning.
- Check over SSH:

  ```sh
  cat /etc/y2linux/versions.json            # the new release_version
  dmesg | grep Y2SD                         # "y2-platform patched for ...", services added, OTA off
  y2-platform internal-media status         # Internal Storage ready
  cat /run/y2/factory/ready                 # version=1 ... (the factory tool finished)
  grep y2-factory /run/y2/connectivity.log  # "SD boot: using /dev/mmcblkN (eMMC controller ...)"
  ```

  `unknown y2-platform` in `dmesg` means the boot image and system don't match the offsets in
  `y2-storage-sd`. Restore and report it.

## Going back

```sh
sudo roms/reborn/update.sh /dev/sdX --restore /var/tmp/y2sd-backup-<old version>-<date>
```

This writes the saved boot image and Y2ROOT back (checked against the backup's `SHA256SUMS`).
Music and settings aren't touched. Keep the backup until the new version has run for a while.

## A new release

Each release needs four things checked before `update.sh` (or `install.sh`) accepts it. The
scripts stop at the first one that is missing.

1. **`y2-platform` offsets.** At boot, `y2_sd_media` patches three literals in `y2-platform` (see
   [Internal Storage on the card](reborn.md#internal-storage-on-the-card-y2_sd_media)). Their
   positions change with every build:

   ```sh
   python3 roms/reborn/find_offsets.py Y2Linux-<version>-first-install
   ```

   It finds each literal by the bytes around it and prints the `case` entry. Add it to
   `y2_sd_media` in `roms/reborn/y2-storage-sd`. If it reports a literal more than once, or a new
   use of `11230000.mmc`, upstream changed something: look at it by hand before adding anything.
2. **Upstream's `y2-storage`.** `y2-storage-sd` replaces the boot image's `sbin/y2-storage` whole.
   `patch_bootimg.py` stops when upstream's file has a hash it doesn't know (`KNOWN_Y2_STORAGE`).
   Then diff upstream's new file against `y2-storage-sd`, carry their changes over, and add the
   hash. It also stops if `init` no longer has the line the SD hooks go before.
3. **`factory.c`.** `factory/build.sh --package` applies `factory-sd.patch` to the release's own
   source and fails if it no longer applies. Read upstream's changes to the file anyway: from
   9.3.46 to 9.3.71 they changed how a non-empty NVRAM backup is handled (Y2Reborn #286). That
   doesn't touch our fallback, but the 9.3.46 binary would miss it.

4. **`capabilities.json`.** `y2_sd_no_ota` needs exactly one `"enabled": true,` line in its `"ota"`
   entry (2-space JSON indentation). The scripts stop if the release's file differs; adapt the
   `awk` in `y2-storage-sd` and `common.sh` together.

After a successful run on a Y2, add the release to `TESTED_VERSIONS` in `roms/reborn/common.sh`.

To rehearse without a card (as root; makes a fake card, installs, updates, restores, and checks
music and settings survive):

```sh
sudo tests/loop_update.sh --dumps dumps --from <old package> --from-factory <its y2-factory-sd> \
     --package <new package> --factory roms/reborn/factory/build/y2-factory-sd
```

`--from` can be the same release as `--package` when the old package is no longer available.
