# Troubleshooting

Without a serial console, the screen and USB tell you how far the boot got:

| What you see | Where it stopped | Try |
| --- | --- | --- |
| Black screen; USB `0e8d:0003` for ~40 s, then nothing | BootROM found no bootable preloader | Card seated? Boot region written (`SD-LK PRELOADER v1` in the first MiB)? Re-insert the card and press reset |
| USB `0e8d:2000` briefly, then black | Preloader ran, LK didn't load | LK v3 at 0x3120000? Card readable by a PC? |
| Logo, then a reset after ~16 s | LK hung waiting for the card (an LK without the v3 interrupt fix) | Rebuild with `tools/build_bootchain.py` |
| Logo forever | LK loaded no kernel, or the kernel stopped early | Boot image at 0x3180000 starts with `ANDROID!`? |
| Reborn's rescue screen "missing/invalid internal Y2ROOT/Y2DATA" | Reborn's unpatched boot image | Install the patched one (`roms/reborn/install.sh` does it; `patch_bootimg.py` by hand) |
| `Initramfs unpacking failed: read error` (serial) | Ramdisk changed without updating the device tree | Use `patch_bootimg.py`, which updates `linux,initrd-end` |

**The boot logo is your eMMC's.** LK draws the LOGO partition, which comes from the copy of your
own eMMC (card offset 0x5800000), so you see whatever your Y2 showed before: the Innioasis logo, or
a custom ROM's (for example Classy's) if one was installed. Nothing in this repository contains a
logo; the ROM's own splash follows once its kernel starts. To change it, see [boot-logo.md](boot-logo.md).

After an LK hang the card can be left in a state the BootROM can't read (`System halt!`): take the
card out, put it back, then press reset. After `System halt!` only reset (or a long power press)
helps; replugging USB doesn't.

## Reborn

- **Two "Y2Linux Y2" devices in the file manager, both inaccessible / "file transfer interrupted":**
  no MTP storage is available, usually Internal Storage. Over SSH: `dmesg | grep Y2SD-MEDIA` and
  `y2-platform internal-media status`. `unknown y2-platform` means a Reborn version this project has
  no offsets for yet ([adding them](roms/reborn-update.md#a-new-release)).
- **Wi-Fi/Bluetooth never come up:** firmware not imported (clock behind, see the Reborn page), or
  `y2-factory` not replaced (`update.sh` does it; a manual Y2ROOT write doesn't). `/data/logs/system.log`
  shows the firmware import, `/run/y2/connectivity.log` the factory tool (`y2-factory: SD boot: using ...`).
- **USB network dead on first boot:** power off, unplug, power on, plug in. A dead link shows as
  `rx_packets` staying 0 on the PC's interface.

## Bug reports

Please use the issue templates: they ask for the `build_bootchain.py --check` output, the step that
failed, and, if you have one, the serial log. A serial log of a failing boot is the single most
useful thing (docs/hardware.md).
