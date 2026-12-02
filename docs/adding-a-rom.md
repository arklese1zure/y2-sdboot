# Adding a ROM

The boot region (first 128 MiB) is the same for every ROM; a ROM brings a **boot image** for the
BOOTIMG slot and its own **partitions** after 128 MiB. Several ROMs can share a card; the boot image
in the slot picks one (`tools/flash_boot.sh`).

## What a ROM's boot image gets

- LK v3 loads the image from card offset 0x3180000 (≤ 16 MiB, Android boot image with MediaTek's
  512-byte `KERNEL`/`ROOTFS` part headers on kernel and ramdisk, page size 2048).
- **LK ignores the image's command line** and passes its own; build what you need into the kernel
  (device tree `bootargs`) or the ramdisk.
- The eMMC is readable (never write to it). The SD card is on MSDC1 (`11240000.mmc`); with the stock
  kernel it is `mmcblk1`, with Reborn's kernel the number changes between boots: find partitions by
  label/UUID, not by number.
- The first 128 MiB of the card belong to the boot chain. Don't create partitions there.

## What to add here

```
roms/<name>/
  install.sh        sudo roms/<name>/install.sh /dev/sdX --dumps DIR ...  (use tools/lib.sh:
                    check_disk, confirm, write_at; build_bootchain.py for the boot region)
  ...               patches against the ROM's own files, never its binaries
docs/roms/<name>.md what works, what's patched and why, tested versions
```

Rules of thumb that kept this project safe:

- Patch by checking the expected original bytes first, and refuse anything else.
- Ship patches and scripts, not other people's binaries (MediaTek's, the ROM's).
- Read back everything you write. Some media (a dying eMMC) accept writes and drop them.
- Never write to a partition node right after re-reading a partition table: udev may not have
  created it yet, and `dd` then writes into a RAM file in `/dev`. Write to the whole disk with an
  offset.

Wanted: the stock Android ROM (its `/system` and `/data` would have to move to the card, and its
storage paths with them), and newer Y2Linux releases.
