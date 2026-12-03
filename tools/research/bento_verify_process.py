#!/usr/bin/env python3
"""Run an effect's stock process() method in an emulator on known audio (original bento1.bin).

Usage: python3 bento_verify_process.py /path/to/original/bento1.bin {1.6.1|1.6.8}
Needs: pip install unicorn==2.1.4 numpy   (reuses bento_verify_fx.py in the same folder)

Builds a minimal audio context: buses are 20-byte records at ctx+0x5AC+id*20 (master = id 0xF) and
scratch buses at ctx+0x764+n*20: +0 capacity, +4 frames (0 = capacity), +8 L ptr, +0xC R ptr,
+0x10 silent flag, +0x11 stereo flag. Read-only: firmware is only loaded into emulated memory.
"""
import struct, sys
import numpy as np
import bento_verify_fx as V

CTX, FRAMES = 0x20020000, 128
ARENA = 0x24100000          # (own RAM block; must not overlap the effect pool at 0x2401B248) per-effect event queues live here: queue n = ARENA + n*0x604; ctx[1] holds this base
DUMMY_QUEUE = 0x3bc7c       # offset of the always-empty queue returned when a key has no entry
MASTER_L, MASTER_R, SCR_L, SCR_R = 0x20030000, 0x20031000, 0x20032000, 0x20033000

def setup_ctx(e, stereo=True):
    e.u.mem_write(CTX, bytes(0x2000))
    bus = lambda a, l, r, st: e.u.mem_write(a, struct.pack('<IIIIBB', FRAMES, FRAMES, l, r, 0, int(st)))
    bus(CTX + 0x5ac + 15 * 20, MASTER_L, MASTER_R, stereo)      # master bus
    bus(CTX + 0x764, SCR_L, SCR_R, stereo)                       # scratch bus 0 (used by the base-class helpers)
    try: e.u.mem_map(ARENA, 0x40000)                              # event arena (all queues empty)
    except Exception: pass
    e.u.mem_write(ARENA, bytes(0x3d000))
    e.u.mem_write(CTX + 4, struct.pack('<I', ARENA))             # ctx[1] = arena base


def push_event(e, inst, vt, etype, pid=0, value=0, key=7):
    """Append one 24-byte event to the effect's queue: [+0]=type, [+0xC]=id (u16), [+0x10]=value (s32)."""
    e.call(e.r32(vt + 0x28) & ~1, inst, key)                              # base setter: queue key (+0xC)
    if e.r32(CTX + 0x508) == 0:                                           # register queue 0 under this key
        e.u.mem_write(CTX + 0x508, struct.pack('<I', 1)); e.u.mem_write(CTX + 8, struct.pack('<II', key, 0))
    n = e.r32(ARENA + 0x600); rec = bytearray(24); rec[0] = etype
    struct.pack_into('<H', rec, 0xc, pid); struct.pack_into('<i', rec, 0x10, value)
    e.u.mem_write(ARENA + 24 * n, bytes(rec)); e.u.mem_write(ARENA + 0x600, struct.pack('<I', n + 1))
def clear_events(e): e.u.mem_write(ARENA + 0x600, struct.pack('<I', 0))

def put_audio(e, left, right):
    e.u.mem_write(MASTER_L, np.asarray(left, 'float32').tobytes())
    e.u.mem_write(MASTER_R, np.asarray(right, 'float32').tobytes())
def get_audio(e):
    f = lambda a: np.frombuffer(bytes(e.u.mem_read(a, FRAMES * 4)), 'float32').copy()
    return f(MASTER_L), f(MASTER_R)

def main(path, ver):
    A = V.ADDR[ver]; image = open(path, 'rb').read(); ok = fail = 0
    def check(name, cond, detail=''):
        nonlocal ok, fail
        print(('PASS ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail else '')); ok += bool(cond); fail += (not cond)
    k = np.arange(FRAMES)
    sig_l = (0.8 * np.sin(2 * np.pi * k / 37.0)).astype('float32'); sig_r = (0.6 * np.cos(2 * np.pi * k / 23.0)).astype('float32')
    (px, _), (py, _) = V.PARAMS_BY_VER[ver]['Bitcrusher']

    def fresh(stereo=True):
        e = V.Emu(image); pool = e.call(A['pool_get']); inst = e.call(A['factory'], pool, 0x24)
        vt = e.r32(inst); setup_ctx(e, stereo)
        e.call(e.r32(vt + 0x2c) & ~1, inst, 0xf)                       # base setter: bus id (+0x12) = master
        return e, inst, vt
    def process(e, inst, vt, blocks=1):
        for _ in range(blocks):
            r = e.call(e.r32(vt + 0x08) & ~1, inst, CTX)
        return r

    # 1. inactive effect leaves the audio untouched and still returns 1
    e, inst, vt = fresh(); put_audio(e, sig_l, sig_r)
    r = process(e, inst, vt); l, rr = get_audio(e)
    check('process returns 1 and leaves audio untouched while the effect is inactive', r == 1 and np.array_equal(l, sig_l) and np.array_equal(rr, sig_r))
    # 2. enabling (vt+0x48) then processing changes the audio, in place on the master bus
    e, inst, vt = fresh(); put_audio(e, sig_l, sig_r)
    e.call(e.r32(vt + 0x48) & ~1, inst, 1)
    check('base enable flag (+0x14) is set by vt+0x48', e.r8(inst + 0x14) == 1)
    e.call(e.r32(vt + 0x40) & ~1, inst, px, 1000); e.call(e.r32(vt + 0x40) & ~1, inst, py, 300)
    for _ in range(8): put_audio(e, sig_l, sig_r); r = process(e, inst, vt)
    l, rr = get_audio(e)
    check('enabled effect: process returns 1', r == 1)
    check('enabled effect: master bus buffers changed in place', not np.array_equal(l, sig_l) and not np.array_equal(rr, sig_r))
    check('output stays finite and bounded', np.all(np.isfinite(l)) and np.abs(l).max() <= 1.0 + 1e-6, f'max={np.abs(l).max():.3f}')
    check('no stray memory accesses (no auto-mapped pages)', len(e.unmapped) == 0, ', '.join(f'{a:#x} (pc {pc:#x})' for a, pc in zip(e.unmapped, e.unmapped_pc)))
    # 3. what the X and Y pad values do: number of distinct output values and similarity to the input
    def probe(x, y):
        e, inst, vt = fresh(); e.call(e.r32(vt + 0x48) & ~1, inst, 1)
        e.call(e.r32(vt + 0x40) & ~1, inst, px, x); e.call(e.r32(vt + 0x40) & ~1, inst, py, y)
        for _ in range(12): put_audio(e, sig_l, sig_r); process(e, inst, vt)
        l, _ = get_audio(e)
        return len(np.unique(np.round(l, 5))), float(np.mean(np.abs(l - sig_l)))
    print('  X (id %#x) sweep at Y=0:' % px, [(x,) + probe(x, 0) for x in (0, 250, 500, 750, 1000)])
    print('  Y (id %#x) sweep at X=0:' % py, [(y,) + probe(0, y) for y in (0, 250, 500, 750, 1000)])
    dx = [probe(x, 0)[0] for x in (0, 500, 1000)]; dy = [probe(0, y)[0] for y in (0, 500, 1000)]
    check('X changes the output (distinct-value count differs across the sweep)', len(set(dx)) > 1, f'{dx}')
    check('Y changes the output (distinct-value count differs across the sweep)', len(set(dy)) > 1, f'{dy}')
    # 4. frames beyond the bus frame count are not touched
    e, inst, vt = fresh(); e.call(e.r32(vt + 0x48) & ~1, inst, 1)
    e.call(e.r32(vt + 0x40) & ~1, inst, px, 1000); e.call(e.r32(vt + 0x40) & ~1, inst, py, 300)
    e.u.mem_write(CTX + 0x5ac + 15 * 20 + 4, struct.pack('<I', 64))   # frames = 64 of capacity 128
    for _ in range(8): put_audio(e, sig_l, sig_r); process(e, inst, vt)
    l, _ = get_audio(e)
    check('samples past the bus frame count (64..127) are untouched', np.array_equal(l[64:], sig_l[64:]) and not np.array_equal(l[:64], sig_l[:64]))
    # 5. mono bus: only the left buffer is processed
    e, inst, vt = fresh(stereo=False); e.call(e.r32(vt + 0x48) & ~1, inst, 1)
    e.call(e.r32(vt + 0x40) & ~1, inst, px, 1000); e.call(e.r32(vt + 0x40) & ~1, inst, py, 300)
    for _ in range(8): put_audio(e, sig_l, sig_r); r = process(e, inst, vt)
    l, rr = get_audio(e)
    check('mono bus: left processed, right buffer untouched', r == 1 and not np.array_equal(l, sig_l) and np.array_equal(rr, sig_r))
    # 6. the real control path: events in the effect's queue are drained at the start of process()
    e, inst, vt = fresh(); put_audio(e, sig_l, sig_r)
    get_p = lambda pid: e.call(e.r32(vt + 0x44) & ~1, inst, pid)
    push_event(e, inst, vt, 0x3e, px, 640); push_event(e, inst, vt, 0x3e, py, 410)
    process(e, inst, vt); clear_events(e)
    check('event 0x3E with the effect\'s X/Y ids sets those parameters', (get_p(px), get_p(py)) == (640, 410) or
          (abs(get_p(px) - 640) <= 1 and abs(get_p(py) - 410) <= 1), f'X={get_p(px)} Y={get_p(py)}')
    push_event(e, inst, vt, 0x3e, 0xef, 1); process(e, inst, vt); clear_events(e)
    check('event 0x3E id 0xEF value 1 enables the effect (+0x14 = 1)', e.r8(inst + 0x14) == 1)
    push_event(e, inst, vt, 0x3e, 0xef, 0); process(e, inst, vt); clear_events(e)
    check('event 0x3E id 0xEF value 0 disables it (+0x14 = 0)', e.r8(inst + 0x14) == 0)
    push_event(e, inst, vt, 0x3e, 0xf0, 5); process(e, inst, vt); clear_events(e)
    check('event 0x3E id 0xF0 with a non-zero value enables it', e.r8(inst + 0x14) == 1)
    push_event(e, inst, vt, 0x48); process(e, inst, vt); clear_events(e)
    check('event 0x48 runs the effect reset (calls vtable +0x54; state at +0x30..+0x40 cleared)',
          all(e.r32(inst + o) == 0 for o in (0x34, 0x38, 0x3c)))
    check('event path made no stray memory accesses', len(e.unmapped) == 0, ', '.join(f'{a:#x} (pc {pc:#x})' for a, pc in zip(e.unmapped, e.unmapped_pc)))
    print(f'\n{ok} passed, {fail} failed')
    return fail

if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[2] not in V.ADDR: sys.exit(__doc__)
    sys.exit(1 if main(sys.argv[1], sys.argv[2]) else 0)
