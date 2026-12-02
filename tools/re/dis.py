#!/usr/bin/env python3
"""usage: dis.py image base start end [arm]  -- Thumb disassembly of a range"""
import sys
from capstone import *
d=open(sys.argv[1],'rb').read(); base=int(sys.argv[2],0); a=int(sys.argv[3],0); b=int(sys.argv[4],0)
md=Cs(CS_ARCH_ARM, CS_MODE_ARM if len(sys.argv)>5 else CS_MODE_THUMB)
for i in md.disasm(d[a-base:b-base],a): print(f'{i.address:#x}: {i.bytes.hex():<9} {i.mnemonic} {i.op_str}')
