#!/usr/bin/env python3
"""Build the SD-card boot chain for an Innioasis Y2 (MT6582) from the owner's own eMMC dumps.

usage: build_bootchain.py --boot1 boot1.bin --user user96.bin --out DIR
       build_bootchain.py --boot1 boot1.bin --user user96.bin --check     (identify only)

Inputs (read with mtkclient, see docs/dumping.md):
  boot1.bin   eMMC boot partition 1 (EMMC_BOOT header, BRLYT, preloader), at least 0x1e800 bytes
  user96.bin  first 96 MiB of the eMMC user area (LK, BOOTIMG, RECOVERY, LOGO, ...)

Outputs in DIR:
  bootarea.bin   first MiB of the card: SDMMC_BOOT header, BRLYT, patched preloader ("v1"),
                 MBR boot code area (empty table: the ROM's install script writes the entries)
  lk-sd-v3.bin   LK patched to read the SD slot (with its 512-byte MTK part header), for SD 0x3120000
  user96.bin is written to the card unchanged at 0x880000 by the install scripts.

Every patched location is checked against the expected original bytes; a different preloader
or LK build stops with an error instead of being patched blindly. Nothing MediaTek-made is
shipped with this project: the output is made from your own dumps.
"""
import argparse, hashlib, os, struct, sys

# Known-good originals (sha256 of the preloader image and of LK incl. its part header).
KNOWN = {
    'preloader': {'b3e636c9bdab0431': 'known: tested on a Y2 (Classy ROM era)'},
    'lk': {'ed193726fff3f6d9': 'known: tested on a Y2 (Classy ROM era)'},
}

PL_OFF, PL_LEN = 0x800, 0x1e000      # preloader inside boot1 / the SD boot area
PL_BASE = 0x200d00                  # preloader load address
LK_USER = 0x28a0000                 # LK partition in the eMMC user area (real offset)
LK_BASE, LK_HDR = 0x81e00000, 0x200

def die(msg):
    sys.exit('ERROR: ' + msg)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def patch_at(buf, off, expect, new, what):
    cur = bytes(buf[off:off + len(expect)])
    if cur != expect:
        die(f'{what}: found {cur.hex()} expected {expect.hex()} (different build? please open an issue)')
    buf[off:off + len(new)] = new

def preloader_v1(boot1):
    if boot1[:10] != b'EMMC_BOOT\0':
        die('boot1.bin does not start with EMMC_BOOT (is it the boot1 partition?)')
    pl = bytearray(boot1[PL_OFF:PL_OFF + PL_LEN])
    if pl[:4] != b'MMM\x01':
        die('no GFH preloader image at boot1 0x800')
    file_len, sig_len = struct.unpack_from('<I', pl, 0x20)[0], struct.unpack_from('<I', pl, 0x2c)[0]
    if (file_len, sig_len) != (0x1d638, 0x124):
        die(f'unexpected preloader size {file_len:#x}/{sig_len:#x} (different build? please open an issue)')
    orig = bytes(pl[:file_len])
    P = lambda addr: addr - PL_BASE
    # Two stubs in 0xff filler after start.S: mmc_init(0) and mmc_init(1)  (movs r0,#n; b.w 0x208d68)
    patch_at(pl, P(0x201100), b'\xff' * 16, bytes.fromhex('002007f031beffff012007f02dbeffff'), 'filler')
    # mmc_get_device_id: bl mmc_init_device -> bl stub0  (eMMC still feeds the DRAM table, not the boot device)
    patch_at(pl, P(0x207ace), bytes.fromhex('fff7ebfe'), bytes.fromhex('f9f717fb'), 'mmc_get_device_id')
    # mmc_init_device: bl mmc_init -> bl stub1; mmc_get_card/mmc_get_host(0) -> (1)
    patch_at(pl, P(0x2078be), bytes.fromhex('01f053fa'), bytes.fromhex('f9f723fc'), 'mmc_init_device')
    patch_at(pl, P(0x2078e0), bytes.fromhex('3846'), bytes.fromhex('0120'), 'mmc_get_card')
    patch_at(pl, P(0x2078f2), bytes.fromhex('3846'), bytes.fromhex('0120'), 'mmc_get_host')
    # mmc_switch_part: host 1 is no eMMC, so it returns early
    patch_at(pl, P(0x2077d8), bytes.fromhex('0020'), bytes.fromhex('0120'), 'mmc_switch_part card')
    patch_at(pl, P(0x2077e0), bytes.fromhex('0020'), bytes.fromhex('0120'), 'mmc_switch_part host')
    # marker on the UART: "==== Dump RGU Reg ========" -> "==== SD-LK PRELOADER v1 =="
    old, new = b'==== Dump RGU Reg ========', b'==== SD-LK PRELOADER v1 =='
    if pl.count(old) != 1:
        die('marker string not found exactly once')
    i = pl.find(old); pl[i:i + len(old)] = new
    # trailer: u32 1, then SHA-256 over everything before the trailer (the BootROM checks it)
    t = file_len - sig_len
    if struct.unpack_from('<I', pl, t)[0] != 1:
        die('unexpected preloader trailer')
    pl[t + 4:t + 36] = hashlib.sha256(pl[:t]).digest()
    return orig, bytes(pl)

def lk_v3(user):
    if user[LK_USER:LK_USER + 4] != bytes.fromhex('88168858') or user[LK_USER + 8:LK_USER + 10] != b'LK':
        die('no LK part header at user-area 0x28a0000 (is user96.bin the first 96 MiB of the user area?)')
    size = struct.unpack_from('<I', user, LK_USER + 4)[0]
    lk = bytearray(user[LK_USER:LK_USER + LK_HDR + size])
    orig = bytes(lk)
    P = lambda addr: LK_HDR + addr - LK_BASE
    if struct.unpack_from('<4I', lk, P(0x81e29a8c)) != (0x11230000, 0x11240000, 0x11250000, 0x11260000):
        die('MSDC base table not where expected (different LK build? please open an issue)')
    # msdc_init: ldr r5,[r5,#-0x10] (baddr[id]) -> ldr r5,[r6,#-0xc] (baddr[1] = MSDC1, the SD slot)
    patch_at(lk, P(0x81e07024), bytes.fromhex('55f8105c'), bytes.fromhex('56f80c5c'), 'msdc_init')
    # msdc_intr_wait waits for the MSDC0 interrupt only -> b.w msdc_intr_cmd_wait (polls status)
    patch_at(lk, P(0x81e04b20), bytes.fromhex('08b58369'), bytes.fromhex('00f010b8'), 'msdc_intr_wait')
    old, new = b'lk finished --> jump', b'SD-LK v3 ok --> jump'
    if lk.count(old) != 1:
        die('LK marker string not found')
    i = lk.find(old); lk[i:i + len(old)] = new
    return orig, bytes(lk)

def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--boot1', required=True)
    ap.add_argument('--user', required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--out')
    g.add_argument('--check', action='store_true')
    a = ap.parse_args()
    boot1 = open(a.boot1, 'rb').read()
    user = open(a.user, 'rb').read()
    if len(boot1) < PL_OFF + PL_LEN:
        die('boot1.bin is too short')
    if len(user) < 0x5b00000:
        die('user96.bin is too short (need at least the first 91 MiB, up to the end of LOGO)')
    pl_orig, pl = preloader_v1(boot1)
    lk_orig, lk = lk_v3(user)
    for name, blob in (('preloader', pl_orig), ('lk', lk_orig)):
        h = sha(blob)
        note = next((v for k, v in KNOWN[name].items() if h.startswith(k)), 'not in the known list (patches still checked byte by byte)')
        print(f'{name:9} sha256 {h}  {note}')
    if a.check:
        print('both patch sets apply to these dumps')
        return
    area = bytearray(0x100000)
    area[0:0x200] = b'SDMMC_BOOT\0\0' + struct.pack('<II', 1, 0x200) + bytes(0x200 - 20)
    area[0x200:PL_OFF] = boot1[0x200:PL_OFF]                   # BRLYT
    area[PL_OFF:PL_OFF + PL_LEN] = pl
    area[0x1fe:0x200] = b'\x55\xaa'                            # MBR signature; entries left empty
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, 'bootarea.bin'), 'wb').write(area)
    open(os.path.join(a.out, 'lk-sd-v3.bin'), 'wb').write(lk)
    print(f'wrote {a.out}/bootarea.bin and {a.out}/lk-sd-v3.bin')

if __name__ == '__main__':
    main()
