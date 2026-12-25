#!/usr/bin/env python3
"""Make a Y2 Reborn boot image that finds Y2ROOT/Y2DATA on the SD card.

usage: patch_bootimg.py <package BOOTIMG.img> <out.img> [name=file ...]
Replaces files inside the ramdisk's newc cpio at the archive level (every other entry,
including device nodes, is kept byte for byte). Default: sbin/y2-storage <- y2-storage-sd.
Always: three lines in init before `y2_stage root_data_mounted`: `y2_sd_media /newroot` (Internal
Storage on a Y2MEDIA partition of the card; a no-op without one), `y2_sd_services /newroot` (owner
services on Y2DATA) and `y2_sd_no_ota /newroot` (Software Update off). They need the y2-storage-sd above.
The kernel blob (MTK KERNEL header + zImage + DTB) is not touched.
"""
import gzip, hashlib, os, struct, sys
here = os.path.dirname(os.path.abspath(__file__))
# upstream sbin/y2-storage versions that y2-storage-sd was compared against
KNOWN_Y2_STORAGE = {
    '5d113b795ec52b979c2223c96c8015786f1016488ff12dc407c28e64544648a1',  # 1.0.0-beta.9.3.46 .. 9.3.71
}
src, out = sys.argv[1], sys.argv[2]
repl = dict(a.split('=', 1) for a in sys.argv[3:]) or {'sbin/y2-storage': os.path.join(here, 'y2-storage-sd')}
d = open(src, 'rb').read()
assert d[:8] == b'ANDROID!'
ks, ka, rs, ra, ss, sa, tg, ps = struct.unpack_from('<8I', d, 8)
P = lambda n: (n + ps - 1) // ps * ps
kernel = d[ps:ps + ks]
rd = d[ps + P(ks):ps + P(ks) + rs]
assert rd[:4] == bytes.fromhex('88168858') and rd[8:14] == b'ROOTFS'
arc = gzip.decompress(rd[0x200:0x200 + struct.unpack_from('<I', rd, 4)[0]])

# walk newc entries, replacing file data where asked
o, outarc, done = 0, b'', set()
while True:
    h = arc[o:o + 110]; assert h[:6] == b'070701', 'not newc at %d' % o
    f = [int(h[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
    mode, fsize, nsize = f[1], f[6], f[11]
    name = arc[o + 110:o + 110 + nsize - 1].decode()
    dstart = o + 110 + nsize; dstart += -dstart % 4
    data = arc[dstart:dstart + fsize]
    nxt = dstart + fsize; nxt += -nxt % 4
    if name == 'sbin/y2-storage' and name in repl:
        # y2-storage-sd is a full copy of upstream's file plus the SD parts. Replacing a version
        # we have not compared would drop upstream's changes: compare, update y2-storage-sd, add it.
        sha = hashlib.sha256(data).hexdigest()
        assert sha in KNOWN_Y2_STORAGE, ('upstream sbin/y2-storage %s is new: diff it against '
                                         'y2-storage-sd before using this release' % sha)
    if name in repl:
        data = open(repl[name], 'rb').read(); f[6] = len(data); done.add(name)
        print('replaced', name, len(data), 'bytes')
    if name == 'init':                              # Internal Storage on SD (y2_sd_media in y2-storage-sd)
        anchor = b'\ny2_stage root_data_mounted\n'
        assert data.count(anchor) == 1, 'init: root_data_mounted anchor not found exactly once'
        data = data.replace(anchor, b'\ny2_sd_media /newroot\ny2_sd_services /newroot\ny2_sd_no_ota /newroot\ny2_stage root_data_mounted\n')
        f[6] = len(data); done.add(name)
        print('init: y2_sd_media + y2_sd_services + y2_sd_no_ota hooks added')
    hdr = b'070701' + b''.join(b'%08x' % v for v in f)
    e = hdr + name.encode() + b'\0'; e += b'\0' * (-len(e) % 4) + data; e += b'\0' * (-len(e) % 4)
    outarc += e
    o = nxt
    if name == 'TRAILER!!!': break
missing = (set(repl) | {'init'}) - done; assert not missing, 'not in ramdisk: %s' % missing
outarc += b'\0' * (-len(outarc) % 512)
gz = gzip.compress(outarc, 9, mtime=0)
rhdr = bytearray(rd[:0x200]); struct.pack_into('<I', rhdr, 4, len(gz))
ramdisk = bytes(rhdr) + gz

# The appended DTB hardcodes /chosen linux,initrd-end = 0x84000000 + original ramdisk size;
# the kernel ignores the loader's size, so update that 4-byte big-endian value in place.
orig_rsz = struct.unpack_from('<I', rd, 4)[0]
start = 0x84000000
old_end, new_end = struct.pack('>I', start + orig_rsz), struct.pack('>I', start + len(gz))
kernel = bytearray(kernel)
dtb = kernel.rfind(b'\xd0\x0d\xfe\xed')
assert dtb > 0 and kernel.count(old_end, dtb) == 1, 'initrd-end not found exactly once in the DTB'
assert kernel.count(struct.pack('>I', start), dtb) >= 1
i = kernel.index(old_end, dtb); kernel[i:i + 4] = new_end
print('DTB initrd-end %s -> %s' % (old_end.hex(), new_end.hex()))
if os.environ.get('Y2_LOGLEVEL'):                   # e.g. Y2_LOGLEVEL=8: same length, in place
    old, new = b' loglevel=3 ', b' loglevel=%s ' % os.environ['Y2_LOGLEVEL'].encode()
    assert len(old) == len(new) and kernel.count(old, dtb) == 1
    i = kernel.index(old, dtb); kernel[i:i + len(new)] = new
    print('DTB bootargs:', old.strip().decode(), '->', new.strip().decode())
kernel = bytes(kernel)

hdr = bytearray(d[:ps])
struct.pack_into('<I', hdr, 0x10, len(ramdisk))
sha = hashlib.sha1()
for blob, n in ((kernel, ks), (ramdisk, len(ramdisk)), (b'', 0)):
    sha.update(blob); sha.update(struct.pack('<I', n))
hdr[0x240:0x260] = sha.digest() + bytes(12)
pad = lambda b: b + b'\0' * (-len(b) % ps)
img = pad(bytes(hdr)) + pad(kernel) + pad(ramdisk)
assert len(img) <= 0x1000000
open(out, 'wb').write(img)
print('%s: %d bytes (ramdisk %d -> %d)' % (out, len(img), rs, len(ramdisk)))
