#!/usr/bin/env python3
"""Build the Alpine ROM's boot image: the Y2's stock kernel 3.4 (taken from your own eMMC dump)
plus a small busybox ramdisk (ramdisk/init) that mounts the card and starts Alpine from p2.

usage: mkboot.py --user user96.bin --busybox busybox-armv7l --out boot-alpine.img [--ramdisk DIR]

user96.bin    first 96 MiB of the eMMC user area (docs/dumping.md); the stock boot image is at 0x2900000
busybox       a static ARMv7 busybox (e.g. busybox-armv7l from busybox.net binaries)
The ramdisk is written as a newc cpio here, so no root is needed.
"""
import argparse, gzip, hashlib, os, struct, time

BOOTIMG = 0x2900000   # real eMMC user-area offset of BOOTIMG

ap = argparse.ArgumentParser()
ap.add_argument('--user', required=True); ap.add_argument('--busybox', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--ramdisk', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ramdisk'))
a = ap.parse_args()

u = open(a.user, 'rb'); u.seek(BOOTIMG); stock = u.read(0x1000000)
assert stock[:8] == b'ANDROID!', 'no stock boot image at user 0x2900000'
ks, ka, rs, ra, ss, sa, tg, ps = struct.unpack_from('<8I', stock, 8)
assert ps == 2048
P = lambda n: (n + ps - 1) // ps * ps
hdr = bytearray(stock[:ps])
kernel = stock[ps:ps + ks]
rd_stock = stock[ps + P(ks):ps + P(ks) + rs]
assert kernel[:4] == rd_stock[:4] == bytes.fromhex('88168858'), 'missing MTK part headers'

ino = [300000]
def cpio_entry(name, mode, data=b'', rdev=(0, 0)):
    ino[0] += 1
    nb = name.encode() + b'\0'
    h = b'070701' + b''.join(b'%08X' % v for v in (
        ino[0], mode, 0, 0, 1, int(time.time()), len(data), 0, 0, rdev[0], rdev[1], len(nb), 0))
    e = h + nb
    e += b'\0' * (-len(e) % 4) + data
    return e + b'\0' * (-len(e) % 4)

D, F, C = 0o040000, 0o100000, 0o020000
arc = b''
for d in ('dev', 'proc', 'sys', 'sbin', 'etc', 'mnt', 'tmp', 'system'):
    arc += cpio_entry(d, D | 0o755)
arc += cpio_entry('dev/console', C | 0o600, rdev=(5, 1))
arc += cpio_entry('init', F | 0o755, open(os.path.join(a.ramdisk, 'init'), 'rb').read())
arc += cpio_entry('sbin/busybox', F | 0o755, open(a.busybox, 'rb').read())
hello = os.path.join(a.ramdisk, 'y2-hello.py')
if os.path.exists(hello):
    arc += cpio_entry('etc/y2-hello.py', F | 0o644, open(hello, 'rb').read())
arc += cpio_entry('TRAILER!!!', 0)
arc += b'\0' * (-len(arc) % 512)
gz = gzip.compress(arc, 9, mtime=0)

rhdr = bytearray(rd_stock[:0x200])                 # MTK part header of the stock ramdisk
struct.pack_into('<I', rhdr, 4, len(gz))
ramdisk = bytes(rhdr) + gz
struct.pack_into('<I', hdr, 8, len(kernel))
struct.pack_into('<I', hdr, 0x10, len(ramdisk))
struct.pack_into('<I', hdr, 0x18, 0)
sha = hashlib.sha1()
for blob in (kernel, ramdisk, b''):
    sha.update(blob); sha.update(struct.pack('<I', len(blob)))
hdr[0x240:0x260] = sha.digest() + bytes(12)
pad = lambda b: b + b'\0' * (-len(b) % ps)
img = pad(bytes(hdr)) + pad(kernel) + pad(ramdisk)
assert len(img) <= 0x1000000, 'does not fit the 16 MiB BOOTIMG partition'
open(a.out, 'wb').write(img)
print(f'{a.out}: {len(img)} bytes (kernel {len(kernel)}, ramdisk {len(ramdisk)})')
