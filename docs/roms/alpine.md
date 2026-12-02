# Alpine Linux (experimental)

A minimal system for poking at the hardware: the Y2's **stock kernel 3.4** (from your own dump),
a small busybox ramdisk, and an Alpine Linux armv7 root on the card's p2 (`y2root`).

What works: USB serial shell (CDC ACM) and USB networking (RNDIS) with SSH, the screen (32 bpp
framebuffer after LK), the wheel and buttons, charging, a small wheel menu (`y2ui`).
What doesn't: sound (MediaTek's private `/dev/eac`), Wi-Fi (needs Android's loader).

This ROM has no installer yet; the pieces:

1. **Root filesystem** on p2 (ext4 made for kernel 3.4: `-O ^metadata_csum,^metadata_csum_seed,^orphan_file,^64bit`;
   the Reborn installer already creates it): unpack the
   [Alpine minirootfs](https://alpinelinux.org/downloads/) for **armv7** into `p2/alpine/`. For extra
   packages without network, fetch them on the PC with `apk.static --arch armv7 fetch -R`, copy them
   over and `apk add --no-network` inside. `y2ui` needs `python3 py3-pillow font-dejavu`; SSH needs
   `dropbear` and `/root/.ssh/authorized_keys`.
2. **Boot image:** `python3 roms/alpine/mkboot.py --user dumps/user96.bin --busybox busybox-armv7l --out boot-alpine.img`
   (a static ARMv7 busybox, e.g. from busybox.net's binaries), then `sudo tools/flash_boot.sh /dev/sdX boot-alpine.img`.
   Switch back to Reborn the same way with its patched boot image.
3. **Wheel menu:** copy `roms/alpine/y2ui/` to `/root/y2ui/` in the Alpine root; the ramdisk starts it.

The ramdisk (`ramdisk/init`) mounts p1/p2 **by number** (`mmcblk1p1`, `mmcblk1p2`), creates the device
nodes itself (this kernel has no devtmpfs), turns on the USB gadget (RNDIS + ACM), logs to
`p1/y2/`, asks the PC for DHCP, sets the clock by NTP and starts dropbear.

Gotchas: Alpine's `/bin/sh` is an absolute symlink (test with `$A/bin/busybox` from outside the
chroot); Python needs `/dev/urandom` (kernel 3.4 has no `getrandom()`); `/proc/meminfo` has no
`MemAvailable`; never switch the USB gadget's functions while it runs (the serial channel then
corrupts data); the shell-script init ignores plain `reboot`, use `reboot -f`.
