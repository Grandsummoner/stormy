#!/usr/bin/env python3
"""Find every patch-relevant site of the stock XY effect plumbing in a Bento image (read-only).

  python3 bento_xy_sites.py derive  ORIGINAL_bento1.bin            print the sites as JSON
  python3 bento_xy_sites.py check   ORIGINAL_bento1.bin VERSION    compare with docs/research/xy-sites.json
  python3 bento_xy_sites.py markdown                               print the site table from the JSON
  python3 bento_xy_sites.py build-json IMG_1.6.1 IMG_1.6.8         (re)write docs/research/xy-sites.json

Needs: pip install capstone. Use your own original images (1.6.1 or 1.6.8, loaded at 0x08040000).
Sites are located by anchors (strings, literal pools, fixed instruction patterns), never by hard-coded
addresses, so a new firmware version either gives a full table or fails loudly. The JSON stores addresses,
sizes and SHA-256 hashes of the bytes at each site, never the bytes themselves.
"""
import hashlib, json, os, re, struct, sys
import capstone

BASE = 0x08040000
BANK1_END = 0x080E0000           # bank 1 = M7 application, bank 2 (0x08100000..) = M4 / UI core
HERE = os.path.dirname(os.path.abspath(__file__))
JSON_PATH = os.path.join(HERE, '..', '..', 'docs', 'research', 'xy-sites.json')


class Image:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        self.cs = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)

    def u32(self, a): return struct.unpack_from('<I', self.d, a - BASE)[0]
    def has(self, a): return 0 <= a - BASE < len(self.d)
    def at(self, a, n): return self.d[a - BASE:a - BASE + n]

    def cstr(self, a):
        if not self.has(a): return None
        o = a - BASE; e = self.d.find(b'\0', o); s = self.d[o:e]
        return s.decode() if 0 < len(s) < 40 and all(32 <= c < 127 for c in s) else None

    def strings(self, text):
        return [BASE + m.start() for m in re.finditer(re.escape(text) + b'\0', self.d)]

    def pool_words(self, value):
        return [BASE + i for i in range(0, len(self.d) - 3, 4) if struct.unpack_from('<I', self.d, i)[0] == value]

    def dis(self, lo, hi):
        out, a = [], lo
        while a < hi:
            got = False
            for i in self.cs.disasm(self.at(a, 4), a, 1):
                out.append(i); a += i.size; got = True
            if not got: a += 2
        return out

    def pc_target(self, i):
        if i.mnemonic.startswith('ldr') and 'pc' in i.op_str and '#' in i.op_str:
            try: return ((i.address + 4) & ~3) + int(i.op_str.split('#')[-1].rstrip(']'), 0)
            except ValueError: return None
        return None

    def loaders(self, pool, span=0x1000):
        return [i for i in self.dis(pool - span, pool) if self.pc_target(i) == pool]


def fail(msg): sys.exit('FAIL: ' + msg)


def one(seq, what):
    seq = list(seq)
    if len(seq) != 1: fail(f'{what}: expected exactly one match, found {len(seq)} (different firmware?)')
    return seq[0]


def site(img, addr, size, desc, core, kind, conf):
    return dict(desc=desc, core=core, kind=kind, confidence=conf, addr=addr, size=size,
                sha256=hashlib.sha256(img.at(addr, size)).hexdigest())


def derive(path):
    m = Image(path); S = {}; L = {}; P = {}

    # ---- M7: set-type, class-id tables, factory, release (anchored on byte patterns of the code) ----
    fn = BASE + one([x.start() for x in re.finditer(re.escape(bytes([0xfc, 0x29, 0x00, 0xb5])), m.d)], 'set-type signature')
    S['m7_settype'] = site(m, fn, 2, 'set-type function for ids 0xFC/0xFD (first instruction)', 'M7', 'function', 'confirmed')
    tabs = sorted({m.u32(fn + o) for o in range(0x40, 0xc0, 4)
                   if BASE <= m.u32(fn + o) < BANK1_END and all(0x20 <= x <= 0x30 for x in m.at(m.u32(fn + o), 3))})
    if len(tabs) != 2 or tabs[1] != tabs[0] + 4: fail(f'class-id tables not found as an adjacent pair: {[hex(t) for t in tabs]}')
    S['m7_classtab_A'] = site(m, tabs[0], 3, 'LiveA value -> effect class id (3 bytes)', 'M7', 'data', 'confirmed')
    S['m7_classtab_B'] = site(m, tabs[1], 6, 'LiveB value -> effect class id (6 bytes)', 'M7', 'data', 'confirmed')
    sins = m.dis(fn, fn + 0x100)
    cA = one([i for i in sins if i.mnemonic == 'cmp' and i.op_str == 'r2, #2'], 'set-type LiveA range check')
    cB = one([i for i in sins if i.mnemonic == 'cmp' and i.op_str == 'r2, #5'], 'set-type LiveB range check')
    S['m7_cmp_A'] = site(m, cA.address, 2, 'set-type: LiveA value range check (cmp r2,#2; values above are ignored)', 'M7', 'instruction', 'confirmed')
    S['m7_cmp_B'] = site(m, cB.address, 2, 'set-type: LiveB value range check (cmp r2,#5; values above are ignored)', 'M7', 'instruction', 'confirmed')
    for nm, tab in (('A', tabs[0]), ('B', tabs[1])):
        pw = one([m.pc_target(i) for i in sins if m.pc_target(i) is not None and m.u32(m.pc_target(i)) == tab], f'pool word of class table {nm}')
        S[f'm7_classtab_pool_{nm}'] = site(m, pw, 4, f'set-type: literal-pool word pointing at the Live{nm} class-id table', 'M7', 'pool word', 'confirmed')
    fac = BASE + one([x.start() for x in re.finditer(re.escape(bytes([0x24, 0x39, 0x03, 0x46, 0x06, 0x29])), m.d)], 'factory signature')
    S['m7_factory'] = site(m, fac, 2, 'effect factory: class id 0x24..0x2A -> preallocated instance', 'M7', 'function', 'confirmed')
    # fixed offsets from the factory (the same in 1.6.1 and 1.6.8); the first instruction is checked as a function start
    for name, off, desc, want in (('m7_release', 0x140, 'effect release routine (clears the pool in-use flag)', ('cmp', 'r1, #0')),
                                  ('m7_pool_get', 0x380, 'getter for the pool singleton (creates it on first use)', ('push', '{r3, lr}'))):
        a = fac + off
        first = m.dis(a, a + 4)[0]
        if (first.mnemonic, first.op_str) != want: fail(f'{name}: expected `{want[0]} {want[1]}` at {a:#x}, found `{first.mnemonic} {first.op_str}`')
        S[name] = site(m, a, 2, desc + ' (fixed offset from the factory)', 'M7', 'function', 'confirmed')

    # ---- M7: the registration records for LiveA/LiveB (same record layout as the UI's) ----
    def key_loader(text, lo, hi):
        a = one([x for x in m.strings(text) if lo <= x < hi], f'{text.decode()} string in {lo:#x}..{hi:#x}')
        pw = one(m.pool_words(a), f'pool word for {text.decode()}')
        return pw, one(m.loaders(pw), f'loader of {text.decode()} pool word')

    pwA, kA = key_loader(b'fxliveatype', BASE, BANK1_END)
    pwB, kB = key_loader(b'fxlivebtype', BASE, BANK1_END)
    ins = m.dis(kA.address - 0x40, kB.address + 0x20)

    def find_ins(pred, what):
        return one([i for i in ins if pred(i)], what)

    sA = find_ins(lambda i: i.mnemonic == 'str.w' and i.op_str == 'r0, [r7, #0xf8c]', 'M7 LiveA count store')
    sB = find_ins(lambda i: i.mnemonic == 'str.w' and i.op_str == 'fp, [r7, #0xfac]', 'M7 LiveB count store')
    S['m7_countstore_A'] = site(m, sA.address, 4, 'M7 LiveA record: store of the item count (the source register is shared with the fx3type record)', 'M7', 'instruction', 'confirmed')
    S['m7_countstore_B'] = site(m, sB.address, 4, 'M7 LiveB record: store of the item count (the source register holds a constant shared by dozens of records)', 'M7', 'instruction', 'confirmed')

    def list_pool(ins_list, store_op):
        st = find_ins(lambda i: i.mnemonic == 'str.w' and i.op_str == store_op, f'M7 store {store_op}')
        prev = ins_list[ins_list.index(st) - 1]
        t = m.pc_target(prev)
        if t is None: fail(f'no literal load before {store_op}')
        return t, m.u32(t)

    poolLA, listLA = list_pool(ins, 'r2, [r7, #0xf88]')
    poolLB, listLB = list_pool(ins, 'r2, [r7, #0xfa8]')
    S['m7_listpool_A'] = site(m, poolLA, 4, 'M7 LiveA record: literal-pool word holding the name-list pointer', 'M7', 'pool word', 'confirmed')
    S['m7_listpool_B'] = site(m, poolLB, 4, 'M7 LiveB record: literal-pool word holding the name-list pointer', 'M7', 'pool word', 'confirmed')
    L['m7_list_A'] = dict(addr=listLA, names=[m.cstr(m.u32(listLA + 4 * i)) for i in range(3)])
    L['m7_list_B'] = dict(addr=listLB, names=[m.cstr(m.u32(listLB + 4 * i)) for i in range(6)])

    # ---- M4 / UI core: registration of the two choices ----
    uwA, ukA = key_loader(b'fxliveatype', BANK1_END, BASE + len(m.d))
    uwB, ukB = key_loader(b'fxlivebtype', BANK1_END, BASE + len(m.d))
    ui = m.dis(ukA.address - 2, ukB.address + 0x14)

    def at_off(base_addr, off): return one([i for i in ui if i.address == base_addr + off], f'UI instruction at {base_addr + off:#x}')

    cA = at_off(ukA.address, 4)
    if not (cA.mnemonic == 'movs' and cA.op_str == 'r3, #3'): fail(f'UI LiveA count is not `movs r3,#3`: {cA.mnemonic} {cA.op_str}')
    S['ui_countimm_A'] = site(m, cA.address, 2, 'UI LiveA registration: item count immediate (movs r3,#3)', 'M4', 'instruction', 'confirmed')
    cB = at_off(ukB.address, 4)
    if not (cB.mnemonic == 'str' and cB.op_str == 'r7, [sp]'): fail(f'UI LiveB count store changed: {cB.mnemonic} {cB.op_str}')
    lB = at_off(ukB.address, 6)
    if m.pc_target(lB) is None: fail('UI LiveB list load not found')
    S['ui_countstore_B'] = site(m, cB.address, 4, 'UI LiveB registration: `str r7,[sp]` + list-pointer load (4 bytes, the size of a b.w)', 'M4', 'instruction', 'confirmed')
    lA = at_off(ukA.address, 8)
    poolUA, poolUB = m.pc_target(lA), m.pc_target(lB)
    if poolUA != uwA + 4 or poolUB != uwB + 4: fail('UI list pool words are not adjacent to the key pool words')
    S['ui_listpool_A'] = site(m, poolUA, 4, 'UI LiveA registration: literal-pool word holding the name-list pointer', 'M4', 'pool word', 'confirmed')
    S['ui_listpool_B'] = site(m, poolUB, 4, 'UI LiveB registration: literal-pool word holding the name-list pointer', 'M4', 'pool word', 'confirmed')
    L['ui_list_A'] = dict(addr=m.u32(poolUA), names=[m.cstr(m.u32(m.u32(poolUA) + 4 * i)) for i in range(3)])
    L['ui_list_B'] = dict(addr=m.u32(poolUB), names=[m.cstr(m.u32(m.u32(poolUB) + 4 * i)) for i in range(6)])
    bl = [i for i in ui if i.mnemonic == 'bl']
    helper = {int(i.op_str[1:], 16) for i in bl if i.address in (ukA.address + 0x10, ukB.address + 0x0e)}
    if len(helper) != 1: fail('the two UI registrations do not call one helper')
    S['ui_choice_helper'] = site(m, helper.pop(), 2, 'UI helper that builds a choice-parameter record (id, kind 7, label, list, count, key)', 'M4', 'function', 'confirmed')

    # ---- M4 / UI core: the XY view's own per-choice (X id, Y id) tables, each with its own count word ----
    import capstone as _cap
    sk = _cap.Cs(_cap.CS_ARCH_ARM, _cap.CS_MODE_THUMB); sk.skipdata = True
    b2 = list(sk.disasm(m.at(BANK1_END, BASE + len(m.d) - BANK1_END), BANK1_END))
    byaddr = {i.address: i for i in b2}
    def movs_r2(i, v): return i is not None and i.mnemonic == 'movs' and i.op_str == f'r2, #{v}'
    starts = [i.address for i in b2 if movs_r2(i, '0xfc') and movs_r2(byaddr.get(i.address + 0x0e), '0xfd')
              and movs_r2(byaddr.get(i.address + 0x1c), '0xf1') and movs_r2(byaddr.get(i.address + 0x2a), '0xf2')]
    a0 = one(starts, 'XY view update (reads ids 0xFC, 0xFD, 0xF1, 0xF2)')
    pools = [m.pc_target(i) for i in b2 if a0 + 0x30 <= i.address < a0 + 0x90 and m.pc_target(i) is not None]
    if len(pools) != 4: fail(f'XY view update: expected 4 literal loads after the id reads, found {len(pools)}')
    cA, cB, pA, pB = (m.u32(x) for x in pools)
    nA, nB = m.u32(cA), m.u32(cB)
    if (nA, nB) != (3, 6) or pA != cA + 4 or pB != cB + 4: fail(f'XY view tables not as expected: counts {nA},{nB}')
    for nm, pw in zip(('countpool_A', 'countpool_B', 'pairspool_A', 'pairspool_B'), pools):
        S[f'ui_xy_{nm}'] = site(m, pw, 4, f'XY view update: literal-pool word of the {nm.replace("_", " ")} (count word / (X,Y) id table address)', 'M4', 'pool word', 'confirmed')
    for nm, cw, n in (('A', cA, nA), ('B', cB, nB)):
        S[f'ui_xy_count_{nm}'] = site(m, cw, 4, f'XY view: item count word of the Live{nm} (X,Y) id table (also read by the clamp)', 'M4', 'data', 'confirmed')
        S[f'ui_xy_pairs_{nm}'] = site(m, cw + 4, n * 4, f'XY view: Live{nm} table of (X id, Y id) u16 pairs, one per choice', 'M4', 'data', 'confirmed')
        P[f'ui_xy_pairs_{nm}'] = dict(addr=cw + 4, count=n,
                                      pairs=[[struct.unpack_from('<H', m.d, cw + 4 - BASE + 4 * i + 2 * k)[0] for k in (0, 1)] for i in range(n)])

    # save keys, one copy per bank
    for nm, text in (('A', b'fxliveatype'), ('B', b'fxlivebtype')):
        for core, lo, hi in (('M7', BASE, BANK1_END), ('M4', BANK1_END, BASE + len(m.d))):
            a = one([x for x in m.strings(text) if lo <= x < hi], f'{text.decode()} in {core}')
            S[f'{core.lower()}_key_{nm}'] = site(m, a, len(text) + 1, f'save key string of Live{nm} type ({core} copy)', core, 'string', 'confirmed')
    return dict(sites=S, lists=L, pairs=P)


def load_json():
    return json.load(open(JSON_PATH))


def cmd_derive(path):
    print(json.dumps(derive(path), indent=1, sort_keys=True))


def cmd_check(path, ver):
    want, got = load_json(), derive(path)
    bad = 0
    for name, s in got['sites'].items():
        w = want['sites'].get(name, {}).get('versions', {}).get(ver)
        ok = w and w['addr'] == s['addr'] and w['size'] == s['size'] and w['sha256'] == s['sha256']
        bad += not ok
        print(('PASS ' if ok else 'FAIL ') + f"{name} @ {s['addr']:#010x}" + ('' if ok else f"  (map says {w})"))
    for name, l in got['lists'].items():
        w = want['lists'].get(name, {}).get(ver)
        ok = w and w['addr'] == l['addr'] and w['names'] == l['names']
        bad += not ok
        print(('PASS ' if ok else 'FAIL ') + f"{name} @ {l['addr']:#010x} {l['names']}")
    for name, l in got['pairs'].items():
        w = want.get('pairs', {}).get(name, {}).get(ver)
        ok = w and w['addr'] == l['addr'] and w['count'] == l['count'] and w['pairs'] == l['pairs']
        bad += not ok
        print(('PASS ' if ok else 'FAIL ') + f"{name} @ {l['addr']:#010x} {l['count']} pairs")
    missing = set(want['sites']) - set(got['sites'])
    for name in missing: print('FAIL ' + name + ' not derived'); bad += 1
    print(f'{len(got["sites"]) + len(got["lists"]) + len(got["pairs"]) - bad} passed, {bad} failed')
    return 1 if bad else 0


def cmd_markdown():
    j = load_json(); vers = j['versions']
    rows = ['| Site | Core | Kind | ' + ' | '.join(f'{v}' for v in vers) + ' | Size | What |', '|---|---|---|' + '---|' * len(vers) + '---|---|']
    for name, s in j['sites'].items():
        rows.append(f"| `{name}` | {s['core']} | {s['kind']} | " + ' | '.join(f"`{s['versions'][v]['addr']:#010x}`" for v in vers)
                    + f" | {s['size']} | {s['desc']} |")
    rows += ['', '| List | ' + ' | '.join(vers) + ' | Entries |', '|---|' + '---|' * len(vers) + '---|']
    for name, l in j['lists'].items():
        rows.append(f"| `{name}` | " + ' | '.join(f"`{l[v]['addr']:#010x}`" for v in vers) + ' | ' + ', '.join(l[vers[-1]]['names']) + ' |')
    rows += ['', '| (X id, Y id) table | ' + ' | '.join(vers) + ' | Pairs in ' + vers[-1] + ' |', '|---|' + '---|' * len(vers) + '---|']
    for name, l in j.get('pairs', {}).items():
        rows.append(f"| `{name}` | " + ' | '.join(f"`{l[v]['addr']:#010x}`" for v in vers) + ' | ' + ', '.join(f"{x:#x}/{y:#x}" for x, y in l[vers[-1]]['pairs']) + ' |')
    print('\n'.join(rows))


def cmd_build_json(p161, p168):
    d = {v: derive(p) for v, p in (('1.6.1', p161), ('1.6.8', p168))}
    vers = ['1.6.1', '1.6.8']; out = dict(schema=1, versions=vers, sites={}, lists={}, pairs={})
    out['note'] = ('Addresses are flash addresses in bento1.bin loaded at 0x08040000. sha256 is of the bytes at the site; the bytes '
                   'themselves are never stored. Regenerate with tools/research/bento_xy_sites.py build-json.')
    for name in d['1.6.8']['sites']:
        ref = d['1.6.8']['sites'][name]
        out['sites'][name] = dict(desc=ref['desc'], core=ref['core'], kind=ref['kind'], confidence=ref['confidence'], size=ref['size'],
                                  versions={v: dict(addr=d[v]['sites'][name]['addr'], size=d[v]['sites'][name]['size'],
                                                    sha256=d[v]['sites'][name]['sha256']) for v in vers})
    for name in d['1.6.8']['lists']:
        out['lists'][name] = {v: d[v]['lists'][name] for v in vers}
    for name in d['1.6.8']['pairs']:
        out['pairs'][name] = {v: d[v]['pairs'][name] for v in vers}
    json.dump(out, open(JSON_PATH, 'w'), indent=1, sort_keys=False); open(JSON_PATH, 'a').write('\n')
    print('wrote', os.path.normpath(JSON_PATH), len(out['sites']), 'sites,', len(out['lists']), 'lists,', len(out['pairs']), 'pair tables')


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == 'derive': cmd_derive(a[1])
    elif len(a) == 3 and a[0] == 'check': sys.exit(cmd_check(a[1], a[2]))
    elif len(a) == 1 and a[0] == 'markdown': cmd_markdown()
    elif len(a) == 3 and a[0] == 'build-json': cmd_build_json(a[1], a[2])
    else: sys.exit(__doc__)
