# How it works

The Y2 is a MediaTek MT6582 board with secure boot, SLA and DAA off, so it runs unsigned code.
Its normal boot chain is BootROM → preloader → LK → kernel → Android, everything from the eMMC.
Here, each stage is moved to the SD card.

## 1. The BootROM boots from the SD card

The BootROM (mask ROM, USB `0e8d:0003`) first looks for an `SDMMC_BOOT` area on the SD card and
only then falls back to the eMMC's boot partition. The SD card gets the same layout as the eMMC
boot partition with a different header:

| Offset on the card | Content |
| --- | --- |
| 0x000 | `SDMMC_BOOT` header: 12-byte name, u32 version 1, u32 0x200. It lives in the MBR's unused boot-code area |
| 0x1BE–0x1FF | The normal MBR partition table |
| 0x200 | `BRLYT` layout table, copied from the eMMC's boot1 |
| 0x800 | Preloader image (GFH header `MMM\x01`), 0x1e000 bytes |

The preloader has no checked signature (secure boot is off), but its last 0x124 bytes are a trailer:
a u32 `1`, a SHA-256 over everything before the trailer, then a signature the BootROM ignores. Change
any byte and the hash must be recomputed, or the BootROM rejects the image (`V0: 7027 6006` in its
halt dump). With a good SD boot area the BootROM prefers the card, even when the eMMC is readable.

## 2. Preloader v1: load LK from the SD card

The preloader picks its storage with one build-time constant (`MMC_HOST_ID 0`). Simply switching it
to host 1 would break RAM setup: the DRAM init runs *before* the boot device is set up, and looks
up its timing table by the eMMC's ID through the same `mmc_init_device()` that registers the boot
device. The v1 patch separates the two:

| Address | Function | Change |
| --- | --- | --- |
| 0x201100 / 0x201108 | (0xff filler after `start.S`) | Stubs: `movs r0,#0` / `#1`, then `b.w mmc_init` |
| 0x207ace | `mmc_get_device_id` | Calls the host-0 stub: the eMMC's ID still feeds the DRAM table, but the eMMC is no longer the boot device |
| 0x2078be, 0x2078e0, 0x2078f2 | `mmc_init_device` | `mmc_init`, `mmc_get_card`, `mmc_get_host` use host 1 (the SD slot) |
| 0x2077d8, 0x2077e0 | `mmc_switch_part` | Host 1: it sees a non-eMMC card and returns (otherwise every read would send partition switches) |

The UART shows `==== SD-LK PRELOADER v1 ==` (replacing a debug banner of the same length).

The preloader looks for MediaTek's partition table (PMT) 1 MiB before the end of the eMMC. On the
SD card that address comes out negative (`Out of block range: blknr(-2048)`), the search fails
harmlessly, and it falls back to the table compiled into it. That table gives **linear addresses**,
which on an eMMC count from the start of the boot partitions (hence a 0x880000 shift to user-area
offsets). On an SD card the translation is off, so a linear address is simply the byte offset on the
card:

| Partition | Linear address = SD offset | Size |
| --- | --- | --- |
| UBOOT (LK) | 0x3120000 | 0x60000 |
| BOOTIMG | 0x3180000 | 16 MiB |
| RECOVERY | 0x4180000 | 16 MiB |
| LOGO | 0x5800000 | 3 MiB |

That is why the install scripts copy the eMMC's first 96 MiB to card offset 0x880000: every partition
LK reads then sits where the compiled table says.

## 3. LK v3: load the kernel from the SD card

LK has its own copy of the storage driver, built with room for one controller only (asking for
controller 1 stops on purpose). So LK keeps "controller 0" and only the hardware underneath changes:

| Address | Function | Change |
| --- | --- | --- |
| 0x81e07024 | `msdc_init` | `ldr r5,[r5,#-0x10]` (`baddr[id]`) → `ldr r5,[r6,#-0xc]` (`baddr[1]`): always MSDC1's registers, the SD slot |
| 0x81e04b20 | `msdc_intr_wait` | → `b.w msdc_intr_cmd_wait`: poll the status register instead of waiting for an interrupt |

The second change matters: LK waits for "transfer done" through an interrupt that is hard-wired to
the eMMC controller (IRQ 71). With the SD controller doing the work, the first block read never
finishes and the watchdog resets the chip after 16 s. The other controller-dependent bits are
harmless: LK's "card power" switches VMCH, which is the SD supply anyway; host power and clock
functions are empty; pin setup lands on the eMMC pins while the SD pins keep the preloader's
settings. LK runs the card at 10 MHz; loading a boot image takes about 1.4 s. The UART shows
`SD-LK v3 ok --> jump to linux kernel`.

**LK ignores the boot image's command line** and builds its own. A ROM that needs kernel arguments
must build them in (the Reborn kernel has its own in its device tree).

## 4. The kernel and the ROM

From here on it depends on the ROM:

- **Reborn's kernel 6.18** has a proper SD driver (UHS-I SDR104). Its startup only accepted root and
  data partitions on the eMMC; `roms/reborn/y2-storage-sd` adds an SD branch. See
  [roms/reborn.md](roms/reborn.md).
- **The stock kernel 3.4** sees the card as `mmcblk1` and runs whatever ramdisk you give it; the
  Alpine ROM uses that. See [roms/alpine.md](roms/alpine.md).

## The card layout

The first 128 MiB of every card is the **boot region**, written the same way for every ROM:

| Card offset | Content |
| --- | --- |
| 0 – 1 MiB | `SDMMC_BOOT` header, BRLYT, preloader v1, MBR |
| 0x880000 – 104.5 MiB | the eMMC's first 96 MiB, at their linear addresses |
| 0x3120000 | LK v3 (over the copied stock LK) |
| 0x3180000 | the ROM's boot image (BOOTIMG slot, 16 MiB) |
| 128 MiB | first partition |

Partitions after that belong to the ROMs; one card can hold several ROMs' partitions, and the boot
image in the BOOTIMG slot decides which one starts (`tools/flash_boot.sh`). The Reborn installer's
layout keeps p1/p2 for Alpine for exactly that reason.

## What still uses the eMMC

The preloader reads its ID (for the RAM timings), Reborn's factory tool reads the Wi-Fi/Bluetooth
calibration (NVRAM, PROTECT_F/S) from it, read-only. Nothing writes to it: a worn-out Samsung eMMC
sets `PERM_WRITE_PROTECT` (CSD bit 13), which the eMMC standard makes irreversible, and then drops
every write without an error.
