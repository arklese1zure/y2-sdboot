#!/usr/bin/env python3
"""y2ui: a small wheel-driven UI for the Innioasis Y2 (runs inside Alpine on the Y2).

Controls: wheel = move, centre = select, BACK edge = back, power button = screen off/on.
Screens: main menu, clock, system info, file browser (FAT partition), wheel test,
brightness, reboot, power off.

Framebuffer: whatever mode it is in (LK leaves 32 bpp XRGB, 3 pages); draw with Pillow,
copy to a hidden page, FBIOPAN_DISPLAY (the MTK driver only refreshes the LCD on pan).
"""
import fcntl, mmap, os, select, socket, struct, subprocess, sys, time
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------- framebuffer
class FB:
    def __init__(self, path='/dev/graphics/fb0'):
        self.fd = os.open(path, os.O_RDWR)
        self.vi = bytearray(160)
        fcntl.ioctl(self.fd, 0x4600, self.vi)                     # FBIOGET_VSCREENINFO
        self.w, self.h, xv, yv, _, yo, self.bpp = struct.unpack_from('<7I', self.vi, 0)
        self.stride = xv * self.bpp // 8                         # line_length reads as 0 here
        self.pages = max(1, yv // self.h)
        self.page = yo // self.h
        self.mem = mmap.mmap(self.fd, self.stride * yv)
        self.raw = {32: 'BGRX', 16: 'BGR;16'}[self.bpp]         # XRGB8888 / RGB565, little endian

    def show(self, img):
        data = img.tobytes('raw', self.raw)
        row = self.w * self.bpp // 8
        self.page = (self.page + 1) % self.pages
        base = self.page * self.h * self.stride
        if row == self.stride:
            self.mem[base:base + len(data)] = data
        else:
            for y in range(self.h):
                self.mem[base + y * self.stride:base + y * self.stride + row] = data[y * row:(y + 1) * row]
        struct.pack_into('<I', self.vi, 20, self.page * self.h)   # yoffset
        fcntl.ioctl(self.fd, 0x4606, self.vi)                     # FBIOPAN_DISPLAY

# ---------------------------------------------------------------- input
KEY = dict(UP=103, DOWN=108, LEFT=105, RIGHT=106, ENTER=28, BACK=158, PLAYPAUSE=164,
           VOLUMEUP=115, VOLUMEDOWN=114, POWER=116)
NAME = {v: k for k, v in KEY.items()}
EV = struct.Struct('llHHi')                                       # 32-bit input_event

class Input:
    def __init__(self):
        self.fds = []
        for n in range(8):
            p = f'/dev/input/event{n}'
            if os.path.exists(p):
                self.fds.append(os.open(p, os.O_RDONLY | os.O_NONBLOCK))

    def poll(self, timeout):
        """Return a list of key names pressed (value 1) or repeated (value 2)."""
        out = []
        r, _, _ = select.select(self.fds, [], [], timeout)
        for fd in r:
            try:
                data = os.read(fd, EV.size * 64)
            except BlockingIOError:
                continue
            for i in range(0, len(data) - EV.size + 1, EV.size):
                _, _, typ, code, val = EV.unpack_from(data, i)
                if typ == 1 and val in (1, 2) and code in NAME:
                    out.append(NAME[code])
        return out

# ---------------------------------------------------------------- helpers
def rd(path, default='?'):
    try:
        return open(path).read().strip()
    except OSError:
        return default

def ip_addr():
    try:
        out = subprocess.run(['ip', '-4', '-o', 'addr', 'show', 'rndis0'], capture_output=True, text=True).stdout
        return out.split()[3].split('/')[0]
    except Exception:
        return 'no network'

def backlight(v=None):
    p = '/sys/class/leds/lcd-backlight/brightness'
    if v is None:
        return int(rd(p, '0') or 0)
    try:
        open(p, 'w').write(str(int(v)))
    except OSError:
        pass

FONT = '/usr/share/fonts/dejavu/DejaVuSans.ttf'
BOLD = '/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf'
MONO = '/usr/share/fonts/dejavu/DejaVuSansMono.ttf'
F = {k: ImageFont.truetype(p, s) for k, (p, s) in dict(
    small=(FONT, 16), item=(FONT, 26), title=(BOLD, 24), big=(BOLD, 96), mono=(MONO, 16), med=(FONT, 22)).items()}
BG, FG, DIM, ACC, BAR = (16, 18, 24), (235, 235, 240), (130, 135, 150), (60, 150, 255), (30, 33, 44)

# ---------------------------------------------------------------- screens
class Screen:
    title = ''
    def key(self, k, app): pass
    def draw(self, d, app): pass
    def tick(self): return False          # True = redraw needed

class Menu(Screen):
    def __init__(self, title, items):
        self.title, self.items, self.sel, self.top = title, items, 0, 0
    def key(self, k, app):
        if k == 'DOWN': self.sel = min(self.sel + 1, len(self.items) - 1)
        elif k == 'UP': self.sel = max(self.sel - 1, 0)
        elif k == 'ENTER': self.items[self.sel][1](app)
        elif k == 'BACK': app.pop()
    def draw(self, d, app):
        rows, rh, y0 = 7, 42, 52
        self.top = min(max(self.top, self.sel - rows + 1), self.sel)
        for i in range(self.top, min(self.top + rows, len(self.items))):
            y = y0 + (i - self.top) * rh
            if i == self.sel:
                d.rounded_rectangle([10, y, app.W - 18, y + rh - 4], 8, fill=ACC)
            d.text((26, y + 5), self.items[i][0], font=F['item'], fill=FG)
        if len(self.items) > rows:                                    # scroll bar
            h = (app.H - y0 - 8) * rows // len(self.items)
            t = y0 + (app.H - y0 - 8 - h) * self.top // max(1, len(self.items) - rows)
            d.rectangle([app.W - 10, t, app.W - 6, t + h], fill=DIM)

class Clock(Screen):
    title = 'Clock'
    def __init__(self): self.last = ''
    def tick(self):
        now = time.strftime('%H:%M:%S')
        if now != self.last:
            self.last = now; return True
        return False
    def key(self, k, app):
        if k in ('BACK', 'ENTER'): app.pop()
    def draw(self, d, app):
        t = time.strftime('%H:%M')
        w = d.textlength(t, font=F['big'])
        d.text(((app.W - w) / 2, 90), t, font=F['big'], fill=FG)
        s = time.strftime(':%S   %A %d %B %Y')
        d.text(((app.W - d.textlength(s, font=F['med'])) / 2, 220), s, font=F['med'], fill=DIM)
        d.text((20, app.H - 30), 'UTC (no time zone set)', font=F['small'], fill=DIM)

class Info(Screen):
    title = 'System info'
    def __init__(self): self.t = 0
    def tick(self):
        if time.time() - self.t > 2:
            self.t = time.time(); return True
        return False
    def key(self, k, app):
        if k in ('BACK', 'ENTER'): app.pop()
    def draw(self, d, app):
        up = float(rd('/proc/uptime', '0 0').split()[0])
        mem = {l.split(':')[0]: int(l.split()[1]) for l in open('/proc/meminfo')}
        # kernel 3.4 has no MemAvailable (added in 3.14): estimate it the old way
        avail = mem.get('MemAvailable', mem.get('MemFree', 0) + mem.get('Buffers', 0) + mem.get('Cached', 0))
        st = os.statvfs('/')
        lines = [
            ('Kernel', os.uname().release),
            ('Alpine', rd('/etc/alpine-release')),
            ('Uptime', '%dh %02dm' % (up // 3600, up % 3600 // 60)),
            ('Load', ' '.join(rd('/proc/loadavg').split()[:3])),
            ('Memory', '%d / %d MB free' % (avail // 1024, mem['MemTotal'] // 1024)),
            ('SD ext4', '%.1f GB free' % (st.f_bavail * st.f_frsize / 1e9)),
            ('Battery', '%s %%  %s' % (rd('/sys/class/power_supply/battery/capacity'), rd('/sys/class/power_supply/battery/status'))),
            ('Network', '%s  (%s)' % (ip_addr(), socket.gethostname())),
            ('CPUs', '%s online' % rd('/sys/devices/system/cpu/online')),
        ]
        for i, (k, v) in enumerate(lines):
            d.text((20, 52 + i * 33), k, font=F['med'], fill=DIM)
            d.text((150, 52 + i * 33), v, font=F['med'], fill=FG)

class Files(Menu):
    def __init__(self, path):
        self.path = path
        try:
            names = sorted(os.listdir(path), key=lambda n: (not os.path.isdir(os.path.join(path, n)), n.lower()))
        except OSError as e:
            names = []
        items = []
        for n in names:
            full = os.path.join(path, n)
            if os.path.isdir(full):
                items.append((n + '/', lambda app, f=full: app.push(Files(f))))
            else:
                size = os.path.getsize(full)
                items.append(('%s  (%s)' % (n, human(size)), lambda app: None))
        super().__init__(path, items or [('(empty)', lambda app: None)])
        self.title = path

def human(n):
    for u in ('B', 'KB', 'MB', 'GB'):
        if n < 1024: return '%d %s' % (n, u)
        n /= 1024
    return '%.1f TB' % n

class WheelTest(Screen):
    title = 'Wheel test'
    def __init__(self): self.pos, self.log = 0, []
    def key(self, k, app):
        if k == 'DOWN': self.pos += 1
        elif k == 'UP': self.pos -= 1
        self.log = (self.log + [k])[-8:]
        if k == 'BACK' and len(self.log) >= 2 and self.log[-2] == 'BACK': app.pop()
    def draw(self, d, app):
        import math
        cx, cy, r = 150, 200, 110
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=DIM, width=3)
        a = math.radians(self.pos * 36 - 90)                         # ~10 notches per turn
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        d.ellipse([x - 14, y - 14, x + 14, y + 14], fill=ACC)
        d.text((cx - 30, cy - 15), '%+d' % self.pos, font=F['item'], fill=FG)
        d.text((300, 52), 'last keys:', font=F['small'], fill=DIM)
        for i, k in enumerate(reversed(self.log)):
            d.text((300, 76 + i * 28), k, font=F['med'], fill=FG if i == 0 else DIM)
        d.text((20, app.H - 30), 'press BACK twice to leave', font=F['small'], fill=DIM)

class Brightness(Screen):
    title = 'Brightness'
    def __init__(self): self.v = backlight() or 255
    def key(self, k, app):
        if k == 'DOWN': self.v = min(255, self.v + 16)
        elif k == 'UP': self.v = max(16, self.v - 16)
        elif k in ('BACK', 'ENTER'): app.pop(); return
        backlight(self.v)
    def draw(self, d, app):
        d.rectangle([40, 160, app.W - 40, 200], outline=DIM, width=2)
        d.rectangle([44, 164, 44 + (app.W - 88) * self.v // 255, 196], fill=ACC)
        d.text((40, 120), '%d %%' % (self.v * 100 // 255), font=F['item'], fill=FG)

class Confirm(Menu):
    def __init__(self, what, cmd):
        def run(app):
            app.message(what + '...')
            os.sync()
            subprocess.run(cmd)
        super().__init__(what + '?', [('No', lambda app: app.pop()), ('Yes, ' + what.lower(), run)])

# ---------------------------------------------------------------- app
class App:
    def __init__(self):
        self.fb, self.inp = FB(), Input()
        self.W, self.H = self.fb.w, self.fb.h
        self.stack = [Menu('Y2', [
            ('Clock', lambda a: a.push(Clock())),
            ('System info', lambda a: a.push(Info())),
            ('Files', lambda a: a.push(Files('/mnt/sd'))),
            ('Wheel test', lambda a: a.push(WheelTest())),
            ('Brightness', lambda a: a.push(Brightness())),
            ('Reboot', lambda a: a.push(Confirm('Reboot', ['reboot', '-f']))),
            ('Power off', lambda a: a.push(Confirm('Power off', ['poweroff', '-f']))),
        ])]
        self.screen_on, self.saved_bl, self.dirty = True, backlight() or 255, True

    def push(self, s): self.stack.append(s); self.dirty = True
    def pop(self):
        if len(self.stack) > 1: self.stack.pop(); self.dirty = True

    def message(self, text):
        img = Image.new('RGB', (self.W, self.H), BG)
        d = ImageDraw.Draw(img)
        d.text(((self.W - d.textlength(text, font=F['title'])) / 2, self.H / 2 - 15), text, font=F['title'], fill=FG)
        self.fb.show(img)

    def render(self):
        img = Image.new('RGB', (self.W, self.H), BG)
        d = ImageDraw.Draw(img)
        s = self.stack[-1]
        d.rectangle([0, 0, self.W, 40], fill=BAR)
        d.text((12, 8), s.title, font=F['title'], fill=FG)
        status = '%s   %s %%%s' % (time.strftime('%H:%M'), rd('/sys/class/power_supply/battery/capacity'),
                                  '+' if rd('/sys/class/power_supply/battery/status') == 'Charging' else '')
        d.text((self.W - d.textlength(status, font=F['small']) - 12, 12), status, font=F['small'], fill=DIM)
        try:
            s.draw(d, self)
        except Exception as e:
            self.error(d, e)
        self.fb.show(img)

    def error(self, d, e):
        import traceback
        traceback.print_exc()
        d.rectangle([0, 41, self.W, self.H], fill=(70, 20, 20))
        d.text((12, 52), 'Error on this screen:', font=F['med'], fill=FG)
        y = 86
        for line in ('%s: %s' % (type(e).__name__, e)).splitlines()[:6]:
            d.text((12, y), line[:52], font=F['mono'], fill=FG); y += 22
        d.text((12, self.H - 30), 'BACK = go back', font=F['small'], fill=DIM)

    def run(self):
        backlight(self.saved_bl)
        last_min = ''
        while True:
            for k in self.inp.poll(0.25):
                if k == 'POWER':
                    self.screen_on = not self.screen_on
                    if self.screen_on: backlight(self.saved_bl); self.dirty = True
                    else: self.saved_bl = backlight() or self.saved_bl; backlight(0)
                    continue
                if self.screen_on:
                    try:
                        self.stack[-1].key(k, self)
                    except Exception:
                        import traceback; traceback.print_exc()
                        if k == 'BACK': self.pop()
                    self.dirty = True
            if self.stack[-1].tick(): self.dirty = True
            if time.strftime('%H:%M') != last_min:
                last_min = time.strftime('%H:%M'); self.dirty = True
            if self.dirty and self.screen_on:
                self.render(); self.dirty = False

if __name__ == '__main__':
    App().run()
