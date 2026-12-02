#!/usr/bin/env python3
"""Tethered first stage: send the Y2's own preloader to SRAM through the
MT6582 BootROM (USB download mode, 0e8d:0003) and jump into it, then let go
of USB so the preloader carries on booting (LK etc.) from the eMMC by itself.

RAM only: nothing is written to the eMMC.
Run with the Python that has mtkclient installed:  python3 tools/tether_pl.py preloader.bin
(preloader.bin = boot1.bin bytes 0x800..0x1e800; useful to test a preloader without writing it anywhere)
The preloader file is the GFH image ('MMM\\x01' header) as extracted from boot1.
"""
import logging, struct, sys, time
from mtkclient.config.mtk_config import MtkConfig
from mtkclient.Library.mtk_class import Mtk

path = sys.argv[1]
img = open(path, 'rb').read()
assert img[:4] == b'MMM\x01', 'not a GFH preloader image'
load_addr, file_len, _max, _content_off, sig_len, jump_off = struct.unpack('<6I', img[0x1C:0x34])
img = img[:file_len]                      # drop trailing padding
entry = load_addr + jump_off
payload = img[jump_off:]                  # what the BootROM itself would execute
print(f'preloader: load {load_addr:#x} jump_off {jump_off:#x} -> entry {entry:#x}, '
      f'{len(payload):#x} bytes (sig {sig_len:#x})')

config = MtkConfig(loglevel=logging.INFO)
mtk = Mtk(config=config, loglevel=logging.INFO)
print('waiting for BootROM (replug the Y2)...')
if not mtk.preloader.init():
    sys.exit('handshake failed')
if not config.is_brom:
    print('WARNING: device is in preloader mode, not BootROM; continuing anyway')
if not mtk.preloader.send_da(entry, len(payload), sig_len, payload):
    sys.exit('send_da failed')
print('sent; jumping...')
ok = mtk.preloader.jump_da(entry)
print('jump_da:', ok)
time.sleep(0.5)
try:
    mtk.port.close(reset=False)
except Exception as e:
    print('close:', e)
print('released USB; the preloader should now continue on its own (watch the UART log)')
