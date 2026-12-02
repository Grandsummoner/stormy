#!/usr/bin/env python3
"""Locate the stock Live A / Live B effect plumbing in a Bento application image (read-only).

Usage: python3 bento_locate_xyfx.py /path/to/original/bento1.bin

Prints, for the image you supply (1.6.1 or 1.6.8, base address 0x08040000):
  - the set-type function for the LiveA/LiveB parameters (ids 0xFC / 0xFD)
  - the two byte tables mapping the UI choice to an internal effect-class id
  - the effect factory that turns a class id into an effect instance
  - the effect-name pointer lists the UI shows
No firmware is written or modified, and nothing here belongs in Git except this script.
"""
import struct, sys
BASE = 0x08040000

def main(path):
    d = open(path, 'rb').read()
    def at(a, n): return d[a - BASE:a - BASE + n]
    def u32(a): return struct.unpack_from('<I', d, a - BASE)[0]
    def cstr(a):
        o = a - BASE
        if not 0 <= o < len(d): return None
        e = o
        while e < len(d) and 32 <= d[e] < 127 and e - o < 40: e += 1
        return d[o:e].decode() if e - o >= 2 and d[e:e+1] == b'\0' else None

    hit = d.find(bytes([0xfc, 0x29, 0x00, 0xb5]))     # cmp r1,#0xfc ; push {lr}
    if hit < 0: sys.exit('set-type function signature not found (different firmware?)')
    fn = BASE + hit
    print(f'set-type function (ids 0xFC LiveA / 0xFD LiveB): {fn:#010x}')
    for off in range(0x40, 0xc0, 4):
        w = u32(fn + off)
        if BASE <= w < 0x080e0000 and all(0x20 <= x <= 0x30 for x in at(w, 3)):
            print(f'  class-id table at {w:#010x} (literal {fn+off:#010x}): {[hex(x) for x in at(w, 6)]}')
    f = d.find(bytes([0x24, 0x39, 0x03, 0x46, 0x06, 0x29]))   # subs r1,#0x24 ; mov r3,r0 ; cmp r1,#6
    print('effect factory (class ids 0x24..0x2A):', f'{BASE+f:#010x}' if f >= 0 else 'not found')

    print('\nEffect-name pointer lists (M7 side) containing Repeater/Bitcrusher:')
    name_at = {}
    for a in range(BASE, BASE + len(d) - 4, 4):
        s = cstr(u32(a)) if BASE <= u32(a) < BASE + len(d) else None
        if s in ('Repeater', 'Bitcrusher'): name_at[a] = s
    for a, s in sorted(name_at.items()):
        print(f'  {a:#010x}: starts at "{s}":', [cstr(u32(a + 4 * i)) for i in range(9)])

if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
