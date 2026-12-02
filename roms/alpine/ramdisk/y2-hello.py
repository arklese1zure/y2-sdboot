# Draw a test screen on the Y2 framebuffer in whatever mode it is in (LK leaves 32 bpp, 3 pages;
# Android's UI used 16 bpp). The MTK driver only refreshes the LCD on FBIOPAN_DISPLAY.
import fcntl, mmap, os, struct
fd = os.open('/dev/graphics/fb0', os.O_RDWR)
vi = bytearray(160); fcntl.ioctl(fd, 0x4600, vi)
xres, yres, xv, yv, xo, yo, bpp = struct.unpack_from('<7I', vi, 0)
(ro, rl, _), (go, gl, _), (bo, bl, _) = [struct.unpack_from('<3I', vi, 32 + 12 * i) for i in range(3)]
Bpp = bpp // 8; stride = xv * Bpp; pages = yv // yres
def px(r, g, b):
    v = (r >> (8 - rl)) << ro | (g >> (8 - gl)) << go | (b >> (8 - bl)) << bo
    if bpp == 32: v |= 0xff << 24
    return v.to_bytes(Bpp, 'little')
bars = [px(255,255,255), px(255,255,0), px(0,255,255), px(0,255,0),
        px(255,0,255), px(255,0,0), px(0,0,255), px(0,0,0)]
row = b''.join(bars[x * 8 // xres] for x in range(xres)) + bytes(stride - xres * Bpp)
green = px(0, 160, 60) * xres + bytes(stride - xres * Bpp)
fb = mmap.mmap(fd, stride * yv)
page = (yo // yres + 1) % pages                       # draw on a page that is not shown
off = page * yres * stride
fb[off:off + yres * stride] = row * (yres * 2 // 3) + green * (yres - yres * 2 // 3)
struct.pack_into('<I', vi, 20, page * yres)
fcntl.ioctl(fd, 0x4606, vi)
print('y2-hello: %dx%d %dbpp, %d pages, r%d g%d b%d, drew on page %d' % (xres, yres, bpp, pages, ro, go, bo, page))
