#!/usr/bin/env python3
"""Run the stock effect plumbing of an ORIGINAL Bento bento1.bin in an emulator and check the
facts in docs/research/xy-fx-map.md against what the firmware code actually does.

Usage: python3 bento_verify_fx.py /path/to/original/bento1.bin {1.6.1|1.6.8}
Needs:  pip install unicorn==2.1.4
Read-only: the firmware is only loaded into emulated memory. Nothing is written or flashed.
"""
import struct, sys
import unicorn
from unicorn import *
from unicorn.arm_const import *

BASE = 0x08040000
STOP = 0x2003f000
ADDR = {  # per-version addresses found by tools/research/bento_locate_xyfx.py and the notes
    '1.6.8': dict(pool_get=0x0809e1c0, factory=0x0809de40, release=0x0809df80, settype=0x0809e420),
    '1.6.1': dict(pool_get=0x0809d5c0, factory=0x0809d240, release=0x0809d380, settype=0x0809d820),
}
# (class id, effect, expected pool offsets of instance A and B, flag offsets) -- from the notes
POOL_ADDR = {'1.6.8': 0x2401B248, '1.6.1': None}   # 1.6.1's static address is reported, not asserted
EXPECT = [(0x24,'Bitcrusher',0x4a8,0x4ec,0x5d8), (0x25,'Repeater',0x000,0x0d0,0x5d0),
          (0x26,'Gater',0x530,0x580,0x5da),     (0x27,'Filter',0x3d8,0x440,0x5d6),
          (0x28,'Echo',0x1a0,0x270,0x5d2),      (0x2a,'Flanger',0x340,0x38c,0x5d4)]
# (id, kind): 'cont' = integer 0..1000+, 'sel4' = discrete selector 0..3 (values above 3 clamp to 3; found by this test).
# Parameter ids are NOT stable across firmware versions: Flanger and Bitcrusher were renumbered between 1.6.1 and 1.6.8.
PARAMS_BY_VER = {
    '1.6.8': {'Bitcrusher':((0x161,'cont'),(0x162,'cont')),'Flanger':((0x15f,'cont'),(0x160,'cont')),
              'Gater':((0xf6,'sel4'),(0xf7,'cont')),'Repeater':((0xf4,'cont'),(0xf5,'sel4'))},
    '1.6.1': {'Bitcrusher':((0x163,'cont'),(0x164,'cont')),'Flanger':((0x161,'cont'),(0x162,'cont')),
              'Gater':((0xf6,'sel4'),(0xf7,'cont')),'Repeater':((0xf4,'cont'),(0xf5,'sel4'))},
}

class Emu:
    def __init__(s, image):
        u = s.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB); u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M7)
        u.mem_map(BASE, 0x200000); u.mem_write(BASE, image)
        for a, n in ((0x20000000,0x40000),(0x24000000,0x80000),(0x30000000,0x48000),(0x38000000,0x10000)):
            u.mem_map(a, n)
        u.reg_write(UC_ARM_REG_C1_C0_2, 0xf << 20); u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        s.unmapped = []; s.unmapped_pc = []; s.unmapped_lr = []
        def fix(uc, access, addr, size, value, ud):
            page = addr & ~0xfff; s.unmapped.append(addr); s.unmapped_pc.append(uc.reg_read(UC_ARM_REG_PC)); s.unmapped_lr.append(uc.reg_read(UC_ARM_REG_LR))
            if len(s.unmapped) > 64: return False
            uc.mem_map(page, 0x1000); return True
        u.hook_add(UC_HOOK_MEM_UNMAPPED, fix)
    def call(s, fn, r0=0, r1=0, r2=0, r3=0, sp=0x2003e000, count=3000000):
        u = s.u
        for r, v in ((UC_ARM_REG_R0,r0),(UC_ARM_REG_R1,r1),(UC_ARM_REG_R2,r2),(UC_ARM_REG_R3,r3),
                     (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,STOP|1)):
            u.reg_write(r, v & 0xffffffff)
        u.emu_start(fn | 1, STOP, count=count)
        return u.reg_read(UC_ARM_REG_R0)
    def r32(s, a): return struct.unpack('<I', bytes(s.u.mem_read(a, 4)))[0]
    def r8(s, a): return bytes(s.u.mem_read(a, 1))[0]

def main(path, ver):
    A = ADDR[ver]; image = open(path, 'rb').read(); e = Emu(image); ok = fail = 0
    def check(name, cond, detail=''):
        nonlocal ok, fail
        print(('PASS ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
        ok += bool(cond); fail += (not cond)
    pool = e.call(A['pool_get'])
    if POOL_ADDR[ver] is None: print(f'INFO pool singleton address in {ver}: {pool:#x}')
    else: check(f'pool singleton address is {POOL_ADDR[ver]:#x}', pool == POOL_ADDR[ver], f'{pool:#x}')
    inst = {}
    for cid, name, offa, offb, flag in EXPECT:
        a = e.call(A['factory'], pool, cid); b = e.call(A['factory'], pool, cid if cid != 0x28 else 0x29)
        check(f'{name}: factory returns instance A at pool+{offa:#x}', a == pool + offa, f'{a-pool:#x}')
        check(f'{name}: second claim returns instance B at pool+{offb:#x}', b == pool + offb, f'{b-pool:#x}')
        check(f'{name}: both in-use flags set', e.r8(pool+flag) == 1 and e.r8(pool+flag+1) == 1)
        inst[name] = (a, b)
        c = e.call(A['factory'], pool, cid)
        check(f'{name}: third claim fails (only two instances)', c == 0, f'{c:#x}')
        for tag, p, want in (('A',a,cid),('B',b,cid if cid != 0x28 else 0x28)):
            vt = e.r32(p); getter = e.r32(vt + 0x3c)
            ptr = e.call(getter & ~1, p)
            got = e.r32(ptr)
            check(f'{name} {tag}: class-id getter (+0x3c) returns a u32 holding {want:#x}', got == want, f'vt={vt:#x} id={got:#x}')
    for cls in (0x23, 0x2b, 0x00):
        check(f'factory rejects class id {cls:#x}', e.call(A['factory'], pool, cls) == 0)
    for name, spec in PARAMS_BY_VER[ver].items():
        p = inst[name][0]; vt = e.r32(p); setp = e.r32(vt+0x40) & ~1; getp = e.r32(vt+0x44) & ~1
        for pid, kind in spec:
            if kind == 'cont':
                row = []
                for v in (0, 250, 500, 1000):
                    e.call(setp, p, pid, v); row.append(e.call(getp, p, pid))
                check(f'{name}: id {pid:#x} is continuous (set/get round-trip within 1)',
                      all(abs(r - v) <= 1 for r, v in zip(row, (0,250,500,1000))), f'{row}')
            else:
                row = []
                for v in (0, 1, 2, 3, 4, 500):
                    e.call(setp, p, pid, v); row.append(e.call(getp, p, pid))
                check(f'{name}: id {pid:#x} is a 4-step selector (0..3, higher values clamp to 3)',
                      row == [0, 1, 2, 3, 3, 3], f'{row}')
    # release returns the instance to the pool
    name = 'Gater'; a, b = inst[name]
    e.call(A['release'], pool, a)
    check('release(Gater A) clears its in-use flag', e.r8(pool+0x5da) == 0)
    again = e.call(A['factory'], pool, 0x26)
    check('next Gater claim reuses the released instance', again == a, f'{again-pool:#x}')
    e.call(A['release'], pool, again)
    # Fresh emulator for the set-type tests: the sections above deliberately used up every pool instance.
    bc_vt = e.r32(inst['Bitcrusher'][0])
    e = Emu(image); pool = e.call(A['pool_get'])
    # set-type routine. The owner (the LiveA/LiveB wrapper) is itself an object of the same base
    # class, so the fake owner needs a method table; use an effect's (its +0x28/+0x2C/+0x30 are base defaults).
    owner = 0x20010000; e.u.mem_write(owner, bytes(0x100))
    e.u.mem_write(owner, struct.pack('<I', bc_vt))        # owner+0x00: method table
    e.u.mem_write(owner+0x0c, struct.pack('<I', 0x1234abcd))                      # base field +0x0C
    e.u.mem_write(owner+0x12, struct.pack('<H', 0x000f))                          # base field +0x12 (bus id)
    def active_class():
        cur = e.r32(owner+0x14)
        return cur, (e.r32(e.call(e.r32(e.r32(cur)+0x3c) & ~1, cur)) if cur else None)
    prev = None
    for val, ident, exp in ((1,'LiveA=Gater(value 1)',0x26),(0,'LiveA=Repeater(value 0)',0x25),(2,'LiveA=Filter(value 2)',0x27)):
        e.call(A['settype'], owner, 0xfc, val); cur, cid = active_class()
        check(f'set-type 0xFC {ident} -> active effect class {exp:#x}', cid == exp, f'cur={cur:#x} id={cid}')
        check(f'  new effect inherits owner base fields (+0x0C, +0x12)', e.r32(cur+0xc) == 0x1234abcd and bytes(e.u.mem_read(cur+0x12,2)) == b'\x0f\x00')
        if prev:
            check(f'  previous effect parked at owner+0x18 with fade counter 0x100 at +0x1C',
                  e.r32(owner+0x18) == prev and e.r32(owner+0x1c) == 0x100, f'+0x18={e.r32(owner+0x18):#x} +0x1c={e.r32(owner+0x1c):#x}')
        prev = cur
    before = e.r32(owner+0x14); e.call(A['settype'], owner, 0xfc, 3)
    check('set-type 0xFC value 3 is rejected (LiveA has 3 choices)', e.r32(owner+0x14) == before)
    for val, name_, exp in ((0,'Bitcrusher',0x24),(1,'Filter',0x27),(2,'Echo',0x28),(3,'Echo HPF',0x28),(4,'Flanger',0x2a),(5,'Echo 2 (alias: Echo object, class 0x29 requested)',0x28)):
        e.call(A['settype'], owner, 0xfd, val); cur, cid = active_class()
        check(f'set-type 0xFD LiveB={name_}(value {val}) -> class {exp:#x}', cid == exp, f'id={cid}')
    before = e.r32(owner+0x14); e.call(A['settype'], owner, 0xfd, 6)
    check('set-type 0xFD value 6 is rejected (LiveB has 6 choices)', e.r32(owner+0x14) == before)
    # 0x28 and 0x29 must be the same object type (Echo / Echo HPF / Echo 2 share one class)
    snaps = []
    for cid in (0x28, 0x29):
        t = Emu(image); tp = t.call(A['pool_get']); q = t.call(A['factory'], tp, cid)
        snaps.append((q - tp, bytes(t.u.mem_read(q, 0xd0))))
    check('class ids 0x28 and 0x29 give the same Echo instance with identical initial state', snaps[0] == snaps[1], f'offset={snaps[0][0]:#x}')
    print(f'\n{ok} passed, {fail} failed; pages auto-mapped for stray accesses: {len(e.unmapped)}')
    return fail

if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[2] not in ADDR: sys.exit(__doc__)
    sys.exit(1 if main(sys.argv[1], sys.argv[2]) else 0)
