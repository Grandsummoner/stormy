#!/usr/bin/env python3
"""Read-only Thumb-2 disassembly of a range of a Bento application image.
Usage: python3 bento_disasm.py bento1.bin 0x0809e420 0x0809e4a0   (needs: pip install capstone)
Annotates PC-relative literal loads with the word they load."""
import struct, sys, capstone
BASE = 0x08040000
def main(path, lo, hi):
    d = open(path, 'rb').read()
    cs = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    for i in cs.disasm(d[lo - BASE:hi - BASE], lo):
        extra = ''
        if i.mnemonic.startswith('ldr') and 'pc' in i.op_str and '#' in i.op_str:
            try:
                a = ((i.address + 4) & ~3) + int(i.op_str.split('#')[-1].rstrip(']'), 0)
                extra = f'   ; [{a:08x}]={struct.unpack_from("<I", d, a - BASE)[0]:08x}'
            except Exception: pass
        print(f'{i.address:08x}: {i.mnemonic:8s} {i.op_str}{extra}')
if __name__ == '__main__':
    if len(sys.argv) != 4: sys.exit(__doc__)
    main(sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16))
