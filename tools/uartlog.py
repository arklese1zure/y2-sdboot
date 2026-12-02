#!/usr/bin/env python3
"""Log the Y2 debug UART (via RP2040 debugprobe) to the terminal and a file.

Usage:  python3 tools/uartlog.py [--port /dev/ttyACM0] [--baud 921600] [--auto]
                                [--seconds N] [--loopback] [--outdir DIR]   (needs pyserial)
Logs go to <outdir>/uart-YYYYmmdd-HHMMSS.log, each line
prefixed with the host time since the logger started.
--loopback: send a test string and check it comes back (jumper GP4<->GP5).
"""
import argparse, os, sys, time
import serial

ap = argparse.ArgumentParser()
ap.add_argument('--port', default='/dev/ttyACM0')
ap.add_argument('--baud', type=int, default=921600)
ap.add_argument('--seconds', type=float, default=0, help='stop after N seconds (0 = until Ctrl-C)')
ap.add_argument('--loopback', action='store_true')
ap.add_argument('--outdir', default='uart', help='log folder (default ./uart)')
ap.add_argument('--auto', action='store_true', help='start at 115200 (BootROM), switch to 921600 after "Jump to BL", back to 115200 on 0x00/0x80 garbage (new BootROM run)')
a = ap.parse_args()

if a.auto: a.baud = 115200
s = serial.Serial(a.port, a.baud, timeout=0.2)
def note(f, msg):
    out = b'[%9.3f] ### ' % (time.monotonic() - t0) + msg.encode() + b'\n'
    f.write(out); f.flush(); sys.stdout.buffer.write(out); sys.stdout.flush()

if a.loopback:
    msg = b'Y2-LOOPBACK-TEST-0123456789\r\n'
    s.reset_input_buffer(); s.write(msg); time.sleep(0.5)
    got = s.read(len(msg) * 2)
    print('sent    :', msg); print('received:', got)
    print('LOOPBACK OK' if msg in got else 'LOOPBACK FAILED (check the GP4-GP5 jumper)')
    sys.exit(0 if msg in got else 1)

outdir = os.path.abspath(a.outdir)
os.makedirs(outdir, exist_ok=True)
path = os.path.join(outdir, time.strftime('uart-%Y%m%d-%H%M%S.log'))
print(f'# logging {a.port} @ {a.baud} to {path} (Ctrl-C to stop)', file=sys.stderr)
t0 = time.monotonic(); buf = b''; total = 0
raw = open(path[:-4] + '.raw', 'ab')
with open(path, 'ab') as f:
    try:
        while not a.seconds or time.monotonic() - t0 < a.seconds:
            chunk = s.read(4096)
            if chunk:
                raw.write(chunk); raw.flush(); total += len(chunk)
            if a.auto and s.baudrate == 115200 and len(chunk) >= 16 and sum(not (32 <= c < 127 or c in (9, 10, 13)) for c in chunk) > len(chunk) // 2:
                s.baudrate = 921600; note(f, 'garbage at 115200 -> switching to 921600 (preloader/LK/kernel?)'); buf = b''; continue
            if a.auto and s.baudrate == 921600 and len(chunk) >= 4 and sum(c in (0, 0x80) for c in chunk) > len(chunk) // 2:
                s.baudrate = 115200; note(f, 'garbage at 921600 -> switching to 115200 (BootROM restart?)'); buf = b''; continue
            buf += chunk
            while b'\n' in buf:
                line, buf = buf.split(b'\n', 1)
                out = b'[%9.3f] ' % (time.monotonic() - t0) + line.rstrip(b'\r') + b'\n'
                f.write(out); f.flush()
                sys.stdout.buffer.write(out); sys.stdout.flush()
                if a.auto and s.baudrate == 115200 and b'Jump to BL' in line:
                    s.baudrate = 921600; note(f, 'BootROM jumped to preloader -> switching to 921600')
    except KeyboardInterrupt:
        pass
    if buf:
        f.write(b'[partial] ' + buf + b'\n')
print(f'# {total} raw bytes received', file=sys.stderr)
