# y2-sdboot

Boot an **Innioasis Y2** music player entirely from its **SD card**, for when the built-in eMMC
has failed.

A worn-out eMMC on the Y2 typically locks itself permanently read-only: the player keeps
showing its boot logo or loops, and no flashing tool can fix it, because every write is silently
dropped. The Y2's MediaTek MT6582 BootROM can boot from the SD card instead. This project patches
the Y2's own preloader and LK bootloader so that the whole boot chain, the kernel and the
operating system all come from the card, while the eMMC is only ever read.

What you get on a working card:

| ROM | Status | What works |
| --- | --- | --- |
| [Y2 Reborn](https://github.com/SchulzCode/Y2Reborn) (Y2Linux 1.0.0-beta.9.3.71; 9.3.46) | **Works** (tested on one unit) | Playback (speaker, headphones), Wi-Fi, Bluetooth audio (SBC; AAC on 9.3.71), USB file transfer (MTP "Internal Storage" on the card), charging, optional music sync with Syncthing |
| Alpine Linux (the Y2's stock kernel 3.4 + a tiny ramdisk) | Experimental | Shell over USB serial/SSH, wheel menu; no sound or Wi-Fi |
| Stock Android (Classy / Innioasis ROM) | Not supported | Its system lives on the eMMC; help welcome |

> **Status:** this has been done on **one** Y2. The patches check every byte they change and stop
> on anything unexpected, so a different firmware version fails safely, but it will fail. If that
> happens, please [open an issue](../../issues/new/choose) with the output: that is exactly how
> support for more units gets added.

## Is this for me?

You need:

- A Y2 whose **eMMC can still be read** (mtkclient can dump it). The patched boot chain is built
  from your own dumps; nothing MediaTek-made is distributed here. A Y2 whose eMMC is completely
  unreadable can't be helped yet ([issue template](../../issues/new/choose) if that's you).
- A PC with Linux (the scripts use `dd`, `e2fsprogs`, `python3`, `sudo`), and
  [mtkclient](https://github.com/bkerler/mtkclient).
- A microSD card of **16 GB or more** for Y2 Reborn (Internal Storage needs that much; see the
  ROM page).
- The ROM files: the [Y2Linux release package](https://github.com/SchulzCode/Y2Linux) and, for
  Wi-Fi/Bluetooth firmware, the stock Innioasis `system.img`.

Nothing here can brick the Y2: the BootROM is in ROM, and it only boots from the card while a
card with a valid boot area is inserted. A bad card is fixed by putting a good one in (or removing
it) and pressing reset. **Keep the card in** once the eMMC is dead: without it the Y2 can't boot.

## Quick start (Y2 Reborn)

1. **Dump your eMMC** with mtkclient: [docs/dumping.md](docs/dumping.md) (about 5 minutes).
2. **Check the dumps** against the patches:
   `python3 tools/build_bootchain.py --boot1 dumps/boot1.bin --user dumps/user96.bin --check`
3. **Build the factory tool** (Wi-Fi/Bluetooth on an SD-booted unit), for the release you install:
   `roms/reborn/factory/build.sh --package Y2Linux-<version>-first-install`
4. **Install** onto the card (everything on it is erased):

   ```sh
   sudo roms/reborn/install.sh /dev/sdX --dumps dumps --package Y2Linux-<version>-first-install \
        --system-img system.img --factory roms/reborn/factory/build/y2-factory-sd --ssh-key ~/.ssh/id_ed25519.pub
   ```
5. Put the card in the Y2, press reset, and follow [docs/roms/reborn.md](docs/roms/reborn.md).

Later releases: update the card with `roms/reborn/update.sh`, which keeps music and settings
([docs/roms/reborn-update.md](docs/roms/reborn-update.md)). Reborn's Software Update is turned off on the card.

## Documentation

- [How it works](docs/how-it-works.md): BootROM SD boot, the preloader and LK patches, the card layout
- [Hardware](docs/hardware.md): board facts, debug UART pads, the eMMC write-protect
- [Dumping the eMMC](docs/dumping.md)
- [Boot logo](docs/boot-logo.md): the stock logo or your own picture
- ROMs: [Y2 Reborn](docs/roms/reborn.md) ([updating](docs/roms/reborn-update.md)) · [Alpine](docs/roms/alpine.md) · [Adding a ROM](docs/adding-a-rom.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Contributing and bug reports](CONTRIBUTING.md)

## Layout of this repository

| Path | What |
| --- | --- |
| `tools/build_bootchain.py` | Builds the patched preloader (v1) and LK (v3) from your dumps; `--check` only identifies them |
| `tools/flash_boot.sh` | Writes a boot image into the card's BOOTIMG slot (switch ROMs, update) |
| `tools/mklogo.py`, `tools/flash_logo.sh` | Boot logo: inspect it, make a custom one, write it to a card |
| `tools/lib.sh` | Shared safety checks for the card scripts |
| `tools/uartlog.py`, `tools/tether_pl.py` | Serial console logger; RAM-only tethered boot through the BootROM |
| `tools/re/` | Small reverse-engineering helpers (Thumb disassembly, PC-relative string references) |
| `roms/reborn/` | Y2 Reborn: card installer and updater, boot image patcher, `y2-platform` offset finder, SD storage support, factory tool patch, music sync |
| `roms/alpine/` | Alpine: boot image builder (stock kernel + ramdisk), ramdisk, wheel UI |

## Credits

- [SchulzCode](https://github.com/SchulzCode) for Y2 Reborn and Y2Linux, which this project boots
  and patches for SD; `roms/reborn/y2-storage-sd` and `roms/reborn/factory/factory-sd.patch` are
  derived from their GPL-2.0-only code.
- [mtkclient](https://github.com/bkerler/mtkclient) for BootROM access.
- The MT6582 preloader/LK reference source in
  [manjotsidhu/GODz_Kernel_a106_wiko](https://github.com/manjotsidhu/GODz_Kernel_a106_wiko), which
  matched the Y2's binaries closely enough to find the patch points.

## License

GPL-2.0-only, see [LICENSE](LICENSE). Not affiliated with Innioasis, MediaTek or SchulzCode.
