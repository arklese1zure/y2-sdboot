# Hardware

| Item | Value |
| --- | --- |
| SoC | MediaTek MT6582 (hardware code 0x6582), quad Cortex-A7, secure boot/SLA/DAA off |
| RAM | ~971 MB |
| eMMC | 8 GB (the tested unit: Samsung "F722MB") |
| Screen | 480×360 |
| Partition table (stock) | MediaTek MBR/EBR + PMT, not GPT |
| Debug UART | 1.8 V logic; BootROM at 115200 baud, everything after at 921600 |
| USB IDs | BootROM `0e8d:0003`, preloader `0e8d:2000` (a few seconds), LK fastboot `0bb4:0c01` |

## Boot stages (stock)

1. **BootROM**: loads the preloader from an SD card with an `SDMMC_BOOT` area, else from eMMC boot1.
   If both fail it waits ~40 s for a USB download (this is when mtkclient connects), then prints
   `System halt!`. After a halt only the reset button (or a long press on power) helps; replugging
   USB does nothing, because the battery keeps the chip on.
2. **Preloader** (SRAM): sets up the RAM, loads LK. Accepts a `FASTBOOT` handshake over USB.
3. **LK**: loads LOGO, then BOOTIMG (or RECOVERY). Fastboot has no `boot` command.
4. **Kernel 3.4.67**, console `ttyMT0,921600n1`, then Android, recovery or charging mode.

Real eMMC user-area offsets on the tested unit: LK 0x28a0000, BOOTIMG 0x2900000, RECOVERY
0x3900000, LOGO 0x4f80000. Scatter files give linear addresses (0x880000 more).

## The dead eMMC

A worn-out eMMC can set `PERM_WRITE_PROTECT` (CSD bit 13). The standard makes that bit permanent:
reads keep working (mostly), writes are accepted and silently thrown away. Any tool that "flashes
successfully" without reading back proves nothing. Check with a one-sector write and read-back, or
read the CSD over the kernel's `/sys/class/mmc_host/*/mmc*/csd` (bit 13 of the 128-bit value).

## Test pads and the debug UART

![The Y2's board with the back cover off: TX and RX pads above the screw left of the USB-C port](images/board-overview.jpg)

The **UART pads are labelled `TX` and `RX`** on the silkscreen: two small round pads above the screw
to the left of the USB-C port, below the speaker wires (`SPK`). They idle at 1.8 V.

Right of them, between the USB-C port and the small flex connector, is a cluster of eight unlabelled
test pads (A–H in the close-up below). Pad H is a handy 1.8 V reference for the level shifter:

![Test pads A–H between the USB-C port and the small flex connector](images/testpads-labelled.jpg)

Measured on the tested unit with the Y2 running:

| Pad | Voltage | Use |
| --- | --- | --- |
| A, B, C, D, F | 0 V | |
| E, G | 2.7 V | |
| H | 1.8 V | a real 1.8 V supply (1.80 → 1.77 V under 10.5 kΩ): reference for a level shifter |
| GND | | USB-C shell, or the tinned tab next to pad C |

TX and RX are the Y2's own: TX goes to the adapter's RX and the other way round.

A 3.3 V USB-UART (an RP2040 with debugprobe firmware works) needs a level shifter such as a
TXS0108E: VA = 1.8 V (pad H), VB = 3.3 V, and **OE tied to VA** (a floating OE passes nothing).
The shifter dislikes VA powered while VB is off; disconnect pad H for long unattended charges.
The pads are small and lift easily: use thin wire and strain relief.

`tools/uartlog.py` logs the console and switches from 115200 (BootROM) to 921600 by itself:

```sh
python3 tools/uartlog.py --auto --seconds 7200      # logs land in uart/uart-<date>-<time>.log
```

The serial console is not needed for installing; it is how the patch points were found, and the
best evidence for a bug report when a card doesn't boot.

## Charging and power

- Charging needs a running kernel: a Y2 halted in the BootROM does not charge.
- A PC port can trip at ~1.3 A and fake an "unplug"; a powered hub avoids that.
- Powering off with USB plugged in restarts the chip into the BootROM.
