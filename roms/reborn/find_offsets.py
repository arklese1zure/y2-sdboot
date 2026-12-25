#!/usr/bin/env python3
"""Find the three y2-platform literals that y2_sd_media (y2-storage-sd) patches at boot.

usage: find_offsets.py <package dir | Y2ROOT.img | y2-platform>
Prints the release, y2-platform's SHA-256 and the `case` entry for y2-storage-sd. Each literal
is identified by the bytes around it, not by position, and must be found exactly once; anything
unexpected is an error (check by hand with `grep -abo '11230000\\.mmc\\|11460608' y2-platform`).

  size  11460608                   Y2MEDIA's sector count, the only occurrence
  part  11230000.mmc/3742720       Y2MEDIA's controller and start sector
  ctl   11230000.mmc11240000.mmc   EMMC_CONTROLLER next to SD_CONTROLLER (volume checks)
  skip  \\n11230000.mmc\\n            a newline-separated word list (not code: left alone)
"""
import hashlib, json, os, re, subprocess, sys, tempfile

arg = sys.argv[1] if len(sys.argv) == 2 else sys.exit(__doc__)
version = '?'
if os.path.isdir(arg):
    version = json.load(open(os.path.join(arg, 'manifest.json')))['release_version']
    arg = os.path.join(arg, 'Y2ROOT.img')
data = open(arg, 'rb').read()
if data[:4] != b'\x7fELF':                         # an ext4 image: take the file out with debugfs
    with tempfile.TemporaryDirectory() as t:
        out = os.path.join(t, 'y2-platform')
        subprocess.run(['debugfs', '-R', 'dump /usr/sbin/y2-platform ' + out, arg],
                       check=True, capture_output=True)
        data = open(out, 'rb').read()
    assert data[:4] == b'\x7fELF', 'no /usr/sbin/y2-platform in ' + arg

def once(pattern):
    hits = [m.start() for m in re.finditer(re.escape(pattern), data)]
    if len(hits) != 1:
        sys.exit('ERROR: %r found %d times (expected once)' % (pattern, len(hits)))
    return hits[0]

size = once(b'11460608')
part = once(b'11230000.mmc/3742720')
ctl = once(b'11230000.mmc11240000.mmc')
skip = {o + 1 for o in (m.start() for m in re.finditer(re.escape(b'\n11230000.mmc\n'), data))}
other = [m.start() for m in re.finditer(re.escape(b'11230000.mmc'), data)
         if m.start() not in (part, ctl) and m.start() not in skip]
if other:
    sys.exit('ERROR: 11230000.mmc also at %s: a new use, check by hand' % other)
sha = hashlib.sha256(data).hexdigest()
print('release   ', version)
print('y2-platform', sha)
print('for y2-storage-sd:')
print('    %s)   # %s' % (sha, version))
print('        at_part=%d at_ctl=%d at_size=%d ;;' % (part, ctl, size))
