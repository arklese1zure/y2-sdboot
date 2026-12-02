#!/usr/bin/env python3
"""Make, inspect and check the Y2's boot logo (LK's LOGO partition, 3 MiB).

  mklogo.py --base logo.bin|user96.bin --boot picture.png --out logo.bin   custom boot logo
  mklogo.py --base logo.bin|user96.bin --extract DIR                         see what's inside
  mklogo.py --check logo.bin                                                 is it a valid LOGO?
  mklogo.py --base user96.bin --out original-logo.bin                        your eMMC's logo, unchanged

--base is a LOGO partition image (e.g. logo.bin from a stock Innioasis firmware package) or your
user96.bin dump (its LOGO partition is used). The format: a MediaTek part header (0x200 bytes,
name "LOGO"), then u32 count, u32 total size, count u32 offsets, and count zlib-compressed raw
images. Full-screen images are 480x360 RGB565 (little-endian, red in the top bits). On the Y2,
image 0 is the logo LK shows at power-on and the last image is the kernel's boot logo; the others
are the charging screens and battery digits. --boot replaces the first and last image; --set N=PNG
replaces any other full-screen one. The picture is scaled to fit (aspect kept) and centred on
--bg (default black). Needs Pillow (python3-pillow / pip install pillow).
"""
import argparse, os, struct, sys, zlib

W, H = 480, 360
FULL = W * H * 2
PART = 0x300000          # LOGO partition size
USER_LOGO = 0x4f80000    # LOGO in the eMMC user area (user96.bin)

def die(msg):
    sys.exit('ERROR: ' + msg)

def load_partition(path):
    b = open(path, 'rb').read()
    if len(b) > PART and b[USER_LOGO + 8:USER_LOGO + 12] == b'LOGO':
        b = b[USER_LOGO:USER_LOGO + PART]                # a user-area dump
    return b

def parse(b):
    """-> (header, [compressed images]); raises ValueError if it is no valid LOGO."""
    if len(b) < 0x200 or b[:4] != bytes.fromhex('88168858') or b[8:12] != b'LOGO':
        raise ValueError('no MediaTek LOGO part header')
    size = struct.unpack_from('<I', b, 4)[0]
    if 0x200 + size > PART or 0x200 + size > len(b):
        raise ValueError('payload larger than the 3 MiB partition')
    d = b[0x200:0x200 + size]
    n, total = struct.unpack_from('<II', d, 0)
    if not 0 < n < 256 or total != size:
        raise ValueError(f'bad index (count {n}, total {total}, payload {size})')
    offs = struct.unpack_from(f'<{n}I', d, 8)
    if offs[0] != 8 + 4 * n or list(offs) != sorted(offs) or offs[-1] >= total:
        raise ValueError('bad image offsets')
    blobs = [d[offs[i]:(offs[i + 1] if i + 1 < n else total)] for i in range(n)]
    for i, x in enumerate(blobs):
        try:
            zlib.decompress(x)
        except zlib.error:
            raise ValueError(f'image {i} does not decompress')
    if len(zlib.decompress(blobs[0])) != FULL or len(zlib.decompress(blobs[-1])) != FULL:
        raise ValueError('first/last image is not 480x360 RGB565')
    return b[:0x200], blobs

def pack(header, blobs):
    n = len(blobs)
    table, body, o = [], b'', 8 + 4 * n
    for x in blobs:
        table.append(o); body += x; o += len(x)
    payload = struct.pack('<II', n, 8 + 4 * n + len(body)) + struct.pack(f'<{n}I', *table) + body
    h = bytearray(header); struct.pack_into('<I', h, 4, len(payload))
    out = bytes(h) + payload
    if len(out) > PART:
        die(f'logo is {len(out)} bytes, the partition holds {PART}; use a simpler picture')
    return out + b'\0' * (PART - len(out))

def to_rgb565(path, bg):
    from PIL import Image
    im = Image.open(path).convert('RGBA')
    im.thumbnail((W, H), Image.LANCZOS) if im.width > W or im.height > H else None
    if im.width < W and im.height < H:                      # small pictures: scale up to fit
        k = min(W / im.width, H / im.height)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    canvas = Image.new('RGBA', (W, H), bg)
    canvas.alpha_composite(im, ((W - im.width) // 2, (H - im.height) // 2))
    px = canvas.convert('RGB').tobytes()
    out = bytearray(FULL)
    for i in range(W * H):
        r, g, b = px[3 * i], px[3 * i + 1], px[3 * i + 2]
        struct.pack_into('<H', out, 2 * i, ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3))
    return zlib.compress(bytes(out), 9)

def from_rgb565(raw):
    from PIL import Image
    return Image.frombytes('RGB', (W, H), raw, 'raw', 'BGR;16')

def main():
    ap = argparse.ArgumentParser(description='Y2 boot logo tool', epilog=__doc__.split('\n\n', 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--base'); ap.add_argument('--out')
    ap.add_argument('--boot', help='picture for the boot logo (first and last image)')
    ap.add_argument('--set', action='append', default=[], metavar='N=PNG', help='replace full-screen image N')
    ap.add_argument('--bg', default='black', help='background colour around the picture')
    ap.add_argument('--extract', metavar='DIR')
    ap.add_argument('--check', metavar='LOGO')
    a = ap.parse_args()
    if a.check:
        try:
            _, blobs = parse(load_partition(a.check))
        except ValueError as e:
            die(f'{a.check}: {e}')
        print(f'{a.check}: valid LOGO, {len(blobs)} images')
        return
    if not a.base:
        die('--base is required (or --check)')
    try:
        header, blobs = parse(load_partition(a.base))
    except ValueError as e:
        die(f'{a.base}: {e}')
    if a.extract:
        os.makedirs(a.extract, exist_ok=True)
        for i, x in enumerate(blobs):
            raw = zlib.decompress(x)
            if len(raw) == FULL:
                from_rgb565(raw).save(os.path.join(a.extract, f'{i:02d}.png'))
            else:
                open(os.path.join(a.extract, f'{i:02d}-{len(raw)}bytes.raw'), 'wb').write(raw)
        print(f'{len(blobs)} images -> {a.extract} (00.png is the power-on logo, {len(blobs) - 1:02d}.png the kernel logo)')
        return
    if not a.out:
        die('--out is required (with --boot/--set; without them the base logo is written unchanged)')
    blobs = list(blobs)
    if a.boot:
        new = to_rgb565(a.boot, a.bg)
        blobs[0] = blobs[-1] = new
    for s in a.set:
        n, _, path = s.partition('=')
        i = int(n)
        if not 0 <= i < len(blobs) or len(zlib.decompress(blobs[i])) != FULL:
            die(f'image {n} is not a full-screen image')
        blobs[i] = to_rgb565(path, a.bg)
    out = pack(header, blobs)
    parse(out)
    open(a.out, 'wb').write(out)
    print(f'wrote {a.out} ({len(blobs)} images); write it with tools/flash_logo.sh or install.sh --logo')

if __name__ == '__main__':
    main()
