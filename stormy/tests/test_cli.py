"""build / revert / identify with synthetic originals and a registry of their hashes."""
import json, tempfile, unittest
from pathlib import Path
from stormy import cli
from stormy.patch import Image, Patch, sha
from stormy.regions import BASE
from stormy.tests.test_patch import synth

MOD = '''
from stormy.patch import Patch, sha
NAME = "demo"; SUPPORTS = ("9.9.9",)
def patches(image, version):
    a = 0x08040000 + 0x100
    return [Patch(a, b"\\xAA\\xBB", "edit", expect_sha256=sha(image.read(a, 2))),
            Patch(0x08040000 + 0x3100, b"\\x01" * 4, "cave", expect_zero=True)]
'''


MOD_BAD = '''
from stormy.patch import Patch
NAME = "bad"; SUPPORTS = ("9.9.9",)
def patches(image, version):
    return [Patch(0x08040000 + 0x100, b"\\xAA\\xBB", "edit", expect_sha256="0" * 64)]
'''


class Build(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp()); self.b1 = synth(); self.b2 = bytes(range(200))
        (self.t / 'bento1.bin').write_bytes(self.b1.data); (self.t / 'bento2.bin').write_bytes(self.b2)
        (self.t / 'mod.py').write_text(MOD)
        self.reg = {'9.9.9': dict(bento1=self.b1.sha256(), bento2=sha(self.b2))}

    def run_build(self, out='out', mod='mod.py'):
        return cli.build(self.t / 'bento1.bin', self.t / 'bento2.bin', self.t / mod, self.t / out, self.reg)

    def test_build_writes_files_and_revert_works(self):
        ver, log = self.run_build()
        out = self.t / 'out'
        self.assertEqual(ver, '9.9.9')
        self.assertEqual((out / 'bento2.bin').read_bytes(), self.b2)
        self.assertNotEqual((out / 'bento1.bin').read_bytes(), self.b1.data)
        self.assertIn('NOT tested on hardware', (out / 'BUILD.txt').read_text())
        rc = cli.main(['revert', '--patched', str(out / 'bento1.bin'), '--original', str(self.t / 'bento1.bin'),
                       '--log', str(out / 'patchlog.json'), '--out', str(self.t / 'restored.bin')])
        self.assertEqual(rc, 0); self.assertEqual((self.t / 'restored.bin').read_bytes(), self.b1.data)

    def test_unknown_or_modified_originals_refused(self):
        (self.t / 'bento1.bin').write_bytes(bytes(self.b1.data[:-1]) + b'\x00')
        with self.assertRaises(cli.BuildError): self.run_build()
        (self.t / 'bento1.bin').write_bytes(self.b1.data); (self.t / 'bento2.bin').write_bytes(b'x')
        with self.assertRaises(cli.BuildError): self.run_build()
        self.assertFalse((self.t / 'out').exists())

    def test_unsupported_version_and_nonempty_output_refused(self):
        (self.t / 'mod2.py').write_text(MOD.replace('9.9.9', '1.6.8'))
        with self.assertRaises(cli.BuildError): self.run_build(mod='mod2.py')
        (self.t / 'out').mkdir(); (self.t / 'out' / 'x').write_text('x')
        with self.assertRaises(cli.BuildError): self.run_build()

    def test_bad_patch_writes_nothing(self):
        (self.t / 'mod3.py').write_text(MOD_BAD)
        from stormy.patch import PatchError
        with self.assertRaises(PatchError): self.run_build(mod='mod3.py')
        self.assertFalse((self.t / 'out').exists())

    def test_real_registry_hashes_are_well_formed(self):
        for v, h in cli.VERSIONS.items():
            self.assertTrue(all(len(x) == 64 and int(x, 16) >= 0 for x in h.values()), v)


if __name__ == '__main__': unittest.main()
