"""Thumb encoders against capstone."""
import random, unittest
import capstone
from stormy import thumb

CS = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)


def dis(code, addr):
    i = next(CS.disasm(code, addr))
    return i.mnemonic, i.op_str, i.size


class Branches(unittest.TestCase):
    def test_b_w_and_bl_roundtrip_random(self):
        r = random.Random(1)
        for _ in range(3000):
            src = r.randrange(0x08040000, 0x081E0000) & ~1
            dst = max(0x08000000, min(0x081FFFFE, src + r.randrange(-(1 << 23), 1 << 23))) & ~1
            for fn, mn in ((thumb.b_w, 'b.w'), (thumb.bl, 'bl')):
                m, ops, size = dis(fn(src, dst), src)
                self.assertEqual((m, size, int(ops.lstrip('#'), 16)), (mn, 4, dst))

    def test_edges_and_range(self):
        src = 0x08100000
        for dst in (src + 4, src - 4, src + 0x7FFFFE, src - 0x800000 + 4):
            self.assertEqual(int(dis(thumb.b_w(src, dst), src)[1].lstrip('#'), 16), dst)
        with self.assertRaises(thumb.ThumbError): thumb.b_w(src, src + (1 << 24) + 8)
        with self.assertRaises(thumb.ThumbError): thumb.b_w(src, src + 3)

    def test_movs_and_cmp(self):
        for reg in range(8):
            for imm in (0, 1, 3, 6, 7, 255):
                for fn, mn in ((thumb.movs_imm8, 'movs'), (thumb.cmp_imm8, 'cmp')):
                    m, ops, _ = dis(fn(reg, imm), 0)
                    r_, i_ = ops.split(', #')
                    self.assertEqual((m, r_, int(i_, 0)), (mn, f'r{reg}', imm))
        for bad in ((8, 0), (0, 256), (0, -1)):
            with self.assertRaises(thumb.ThumbError): thumb.movs_imm8(*bad)


if __name__ == '__main__': unittest.main()
