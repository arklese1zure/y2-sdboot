#!/usr/bin/env python3
"""Find Thumb PIC string references (ldr rX,[pc,#n] ... add rX,pc) in a raw ARM image.
usage: strrefs.py image base [substring...]"""
import sys,struct
d=open(sys.argv[1],'rb').read(); base=int(sys.argv[2],0); pats=[s.encode() for s in sys.argv[3:]]
H=lambda o: struct.unpack_from('<H',d,o)[0]
def cstr(o):
    e=d.find(b'\0',o); return d[o:e] if 0<=o<len(d) and e>=0 else b''
out=[]
for p in range(0,len(d)-2,2):
    h=H(p)
    if h&0xfff8!=0x4478: continue           # add rd, pc  (rd<8)
    rd=h&7
    for q in range(p-2,max(p-24,0),-2):
        g=H(q)
        if g>>11==0b01001 and (g>>8)&7==rd:
            lit=((base+q+4)&~3)+(g&0xff)*4-base
            if 0<=lit<len(d)-4:
                t=(struct.unpack_from('<I',d,lit)[0]+base+p+4)&0xffffffff
                s=cstr(t-base)
                if len(s)>=3: out.append((base+p,t,s))
            break
for a,t,s in out:
    if not pats or any(x in s for x in pats):
        print(f'{a:#x} -> {t:#x} {s[:70]!r}')
