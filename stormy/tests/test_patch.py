"""Patch engine on synthetic images. No firmware needed: python3 -m unittest discover -s stormy/tests"""
import random, unittest
from stormy.patch import Image, Patch, PatchError, apply, revert, sha
from stormy.regions import BASE, APP_END, RegionError


def synth(n=0x4000, zero=(0x3000, 0x3800)):
    r = random.Random(7)
    d = bytearray(r.randrange(1, 256) for _ in range(n))
    d[zero[0]:zero[1]] = bytes(zero[1] - zero[0])
    return Image(d)


def guard(img, a, n): return sha(img.read(a, n))


class Engine(unittest.TestCase):
    def setUp(self): self.img = synth()

    def test_apply_and_revert_roundtrip(self):
        a = BASE + 0x100
        ps = [Patch(a, b'\xAA\xBB', 'edit', expect_sha256=guard(self.img, a, 2)),
              Patch(BASE + 0x3100, b'\x01' * 16, 'cave', expect_zero=True)]
        out, log = apply(self.img, ps)
        self.assertNotEqual(out.sha256(), self.img.sha256())
        self.assertEqual(out.read(a, 2), b'\xAA\xBB')
        back = revert(out, log, self.img)
        self.assertEqual(back.data, self.img.data)

    def test_original_not_modified_and_deterministic(self):
        a = BASE + 0x10
        p = Patch(a, b'\x00\x01', 'x', expect_sha256=guard(self.img, a, 2))
        before = self.img.sha256()
        o1, _ = apply(self.img, [p]); o2, _ = apply(self.img, [p])
        self.assertEqual(self.img.sha256(), before); self.assertEqual(o1.sha256(), o2.sha256())

    def test_guard_mismatch_refused(self):
        with self.assertRaises(PatchError):
            apply(self.img, [Patch(BASE + 0x100, b'\x00\x00', 'x', expect_sha256='0' * 64)])

    def test_double_apply_refused(self):
        a = BASE + 0x100
        p = Patch(a, b'\xAA\xBB', 'x', expect_sha256=guard(self.img, a, 2))
        out, _ = apply(self.img, [p])
        with self.assertRaises(PatchError): apply(out, [p])

    def test_exactly_one_guard_required(self):
        with self.assertRaises(PatchError): apply(self.img, [Patch(BASE + 0x100, b'\x00', 'x')])
        with self.assertRaises(PatchError):
            apply(self.img, [Patch(BASE + 0x3100, b'\x00', 'x', expect_sha256=guard(self.img, BASE + 0x3100, 1), expect_zero=True)])

    def test_zero_guard_refuses_nonzero(self):
        with self.assertRaises(PatchError): apply(self.img, [Patch(BASE + 0x100, b'\x01', 'x', expect_zero=True)])

    def test_overlap_refused_adjacent_allowed(self):
        a = BASE + 0x3100
        z = lambda off, n, why: Patch(a + off, b'\x07' * n, why, expect_zero=True)
        with self.assertRaises(PatchError): apply(self.img, [z(0, 8, 'a'), z(4, 8, 'b')])
        apply(self.img, [z(0, 8, 'a'), z(8, 8, 'b')])

    def test_forbidden_regions(self):
        for addr in (0x08000000, 0x0803FFFF, 0x080E0000, 0x080FFFFF, APP_END, APP_END - 1 + 1):
            with self.assertRaises((RegionError, PatchError)):
                apply(self.img, [Patch(addr, b'\x00', 'x', expect_zero=True)])
        with self.assertRaises(RegionError):   # straddles the disk-mode start
            apply(self.img, [Patch(0x080DFFFF, b'\x00\x00', 'x', expect_zero=True)])

    def test_cave_may_extend_the_file_but_not_past_the_limit(self):
        end = self.img.end
        out, log = apply(self.img, [Patch(end + 0x20, b'\x05' * 8, 'cave', expect_zero=True)])
        self.assertEqual(len(out.data), len(self.img.data) + 0x28)
        self.assertEqual(revert(out, log, self.img).data, self.img.data)
        with self.assertRaises((RegionError, PatchError)):
            apply(self.img, [Patch(APP_END - 4, b'\x00' * 8, 'x', expect_zero=True)])

    def test_hash_guarded_patch_cannot_extend(self):
        with self.assertRaises(PatchError):
            apply(self.img, [Patch(self.img.end - 1, b'\x00\x00', 'x', expect_sha256=sha(bytes(2)))])

    def test_revert_refuses_wrong_images_and_tampering(self):
        a = BASE + 0x100
        out, log = apply(self.img, [Patch(a, b'\xAA\xBB', 'x', expect_sha256=guard(self.img, a, 2))])
        with self.assertRaises(PatchError): revert(self.img, log, self.img)            # not the patched image
        with self.assertRaises(PatchError): revert(out, log, synth(0x4100))              # wrong original
        bad = Image(out.data); bad.data[5] ^= 1
        with self.assertRaises(PatchError): revert(bad, log, self.img)                  # tampered

    def test_revert_checks_each_entry_not_only_the_whole_image(self):
        a = BASE + 0x100
        out, log = apply(self.img, [Patch(a, b'\xAA\xBB', 'x', expect_sha256=guard(self.img, a, 2))])
        forged = dict(log, entries=[dict(log['entries'][0], new_sha256='0' * 64)])   # whole-image hash still matches
        with self.assertRaises(PatchError) as cm: revert(out, forged, self.img)
        self.assertIn('changed since the build', str(cm.exception))

    def test_bootloader_is_named_in_the_refusal(self):
        for addr in (0x08000000, 0x0803FFFF):
            with self.assertRaises(RegionError) as cm: apply(self.img, [Patch(addr, b'\x00', 'x', expect_zero=True)])
            self.assertIn('bootloader', str(cm.exception))

    def test_log_holds_hashes_only(self):
        a = BASE + 0x100
        _, log = apply(self.img, [Patch(a, b'\xAA\xBB', 'x', expect_sha256=guard(self.img, a, 2))])
        text = repr(log)
        self.assertNotIn(self.img.read(a, 16).hex(), text); self.assertNotIn('original_hex', text)


if __name__ == '__main__': unittest.main()
