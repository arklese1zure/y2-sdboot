# Dumping the eMMC

The boot chain is built from your own Y2's firmware, so you need two dumps:

| File | What | Size |
| --- | --- | --- |
| `boot1.bin` | eMMC boot partition 1 (EMMC_BOOT header, BRLYT, preloader) | 4 MiB |
| `user96.bin` | first 96 MiB of the eMMC user area (LK, boot image, recovery, logo, NVRAM...) | 100663296 bytes |

Keep these private: they contain your unit's calibration data and MediaTek's code.

## With mtkclient

Install [mtkclient](https://github.com/bkerler/mtkclient) (its README covers the udev rules), then
run each command and **reset the Y2** (or plug it in) while it waits. A Y2 with a dead eMMC usually
lands in the BootROM by itself; a working one is caught in the preloader's short USB window.

```sh
mkdir -p dumps
python3 mtk.py ro 0x0 0x400000  dumps/boot1.bin  --parttype boot1
python3 mtk.py ro 0x0 0x6000000 dumps/user96.bin --parttype user
ls -l dumps/      # user96.bin must be exactly 100663296 bytes
```

Reads can stop early without an error (one read here stopped at 72 MiB): check the size, and if in
doubt, read twice and compare the files.

These are **read** commands only. Never write to a failing eMMC: nothing you write sticks, and a
half-working one may stop being readable.

## Check them

```sh
python3 tools/build_bootchain.py --boot1 dumps/boot1.bin --user dumps/user96.bin --check
```

It prints the SHA-256 of your preloader and LK and whether every patch point has the expected
bytes. If it stops with "found … expected …", your unit runs a different build: please open a
"New unit / firmware" issue with that output (the hashes identify the build, they don't contain it).
