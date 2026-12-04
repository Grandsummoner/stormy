"""stormy command line: check, build, revert."""
import argparse, hashlib, importlib.util, json, os, shutil, subprocess, sys
from pathlib import Path
from .patch import Image, Patch, PatchError, apply, revert, sha

# SHA-256 of the official original files (hashes only). bento2.bin is identical in both releases.
_B2 = '8100906327093463fb58f531ee28583423a9881ea3a7d5b77874a7700735e99d'
VERSIONS = {
    '1.6.1': dict(bento1='14475e9d5068f5659d0fe0b00fc1278c1479c43ed9fda3d40654d5f3a7a6bbb3', bento2=_B2),
    '1.6.8': dict(bento1='cb8f830ec3ab45a92d120ae9688e380573b24ad88710a3ad3d21af6ffb3c8d0d', bento2=_B2),
}


class BuildError(Exception):
    pass


def identify(b1, b2, registry=VERSIONS):
    """Version of an original bento1.bin/bento2.bin pair, or BuildError."""
    for ver, h in registry.items():
        if sha(b1) == h['bento1']:
            if sha(b2) != h['bento2']:
                raise BuildError(f'bento1.bin is {ver}, but bento2.bin is not the original {ver} file')
            return ver
    raise BuildError('bento1.bin is not a known original (use the unchanged file from the official download)')


def load_mod(path):
    spec = importlib.util.spec_from_file_location('stormy_mod', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for attr in ('NAME', 'SUPPORTS', 'patches'):
        if not hasattr(mod, attr):
            raise BuildError(f'mod {path} lacks {attr}')
    return mod


def build(bento1, bento2, mod_path, out_dir, registry=VERSIONS):
    """Verify, patch, prove the revert, then write bento1.bin, bento2.bin, patchlog.json, BUILD.txt."""
    b1, b2 = Path(bento1).read_bytes(), Path(bento2).read_bytes()
    ver = identify(b1, b2, registry)
    mod = load_mod(mod_path)
    if ver not in mod.SUPPORTS:
        raise BuildError(f'mod "{mod.NAME}" does not support {ver} (supports {", ".join(mod.SUPPORTS)})')
    out = Path(out_dir)
    if out.exists() and any(out.iterdir()):
        raise BuildError('choose an empty output directory')
    original = Image(b1)
    patched, log = apply(original, list(mod.patches(original, ver)))
    if revert(patched, log, original).sha256() != original.sha256():   # raises on any mismatch
        raise BuildError('revert check failed')
    out.mkdir(parents=True, exist_ok=True)
    (out / 'bento1.bin').write_bytes(patched.data)
    shutil.copyfile(bento2, out / 'bento2.bin')
    (out / 'patchlog.json').write_text(json.dumps(log, indent=1) + '\n')
    (out / 'BUILD.txt').write_text(
        f'stormy {__import__("stormy").__version__}\nmod: {mod.NAME}\nbase firmware: {ver}\npatches: {len(log["entries"])}\n'
        f'original bento1.bin sha256: {log["original_sha256"]}\npatched  bento1.bin sha256: {log["patched_sha256"]}\n'
        f'bento2.bin: unchanged copy ({_B2})\n'
        'Revert proven at build time. NOT tested on hardware unless you did so yourself.\n'
        'Install BOTH files with the normal update procedure; keep your original files and an SD-card backup.\n')
    return ver, log


def _check_xy(bento1, ver):
    tool = Path(__file__).resolve().parents[1] / 'tools' / 'research' / 'bento_xy_sites.py'
    if not tool.exists():
        return None, 'XY site check skipped (run from a repository checkout)'
    r = subprocess.run([sys.executable, str(tool), 'check', str(bento1), ver], capture_output=True, text=True)
    if r.returncode and 'capstone' in r.stderr:
        return None, 'XY site check skipped (pip install capstone)'
    last = (r.stdout.strip().splitlines() or [r.stderr.strip()])[-1]
    return r.returncode == 0, f'XY sites: {last}'


def main(argv=None):
    ap = argparse.ArgumentParser(prog='stormy', description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('check', help='identify your original files')
    c.add_argument('--bento1', required=True); c.add_argument('--bento2', required=True)
    b = sub.add_parser('build', help='apply a mod to your originals')
    b.add_argument('--bento1', required=True); b.add_argument('--bento2', required=True)
    b.add_argument('--mod', required=True); b.add_argument('--out', required=True)
    r = sub.add_parser('revert', help='restore the original bento1.bin from a build')
    r.add_argument('--patched', required=True); r.add_argument('--original', required=True)
    r.add_argument('--log', required=True); r.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'check':
            ver = identify(Path(a.bento1).read_bytes(), Path(a.bento2).read_bytes())
            print(f'OK: original Bento {ver} (bento1.bin and bento2.bin)')
            ok, msg = _check_xy(a.bento1, ver); print(msg)
            return 0 if ok in (True, None) else 1
        if a.cmd == 'build':
            ver, log = build(a.bento1, a.bento2, a.mod, a.out)
            print(f'built for {ver}: {len(log["entries"])} patches, revert proven, files in {a.out}')
        else:
            out = revert(Image.from_file(a.patched), json.loads(Path(a.log).read_text()), Image.from_file(a.original))
            if Path(a.out).exists(): raise BuildError('output file exists')
            Path(a.out).write_bytes(out.data); print('restored the original bento1.bin')
    except (BuildError, PatchError, ValueError) as e:
        print('REFUSED:', e, file=sys.stderr); return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
