"""Guarded, reversible patches on a Bento image.

A Patch must say what it expects to replace: either the SHA-256 of the original bytes, or that the area is
zero (a cave). Applying checks every guard against the ORIGINAL image, refuses forbidden regions and overlaps,
and returns a log of hashes only (never firmware bytes). Reverting needs your own original image.
"""
import hashlib
from dataclasses import dataclass
from .regions import BASE, APP_END, check_writable


class PatchError(Exception):
    pass


def sha(b):
    return hashlib.sha256(bytes(b)).hexdigest()


class Image:
    def __init__(self, data):
        self.data = bytearray(data)

    @classmethod
    def from_file(cls, path):
        with open(path, 'rb') as f:
            return cls(f.read())

    @property
    def end(self):
        return BASE + len(self.data)

    def sha256(self):
        return sha(self.data)

    def read(self, addr, n):
        """Bytes at addr; anything past the end of the file reads as zero (a cave may extend the file)."""
        if addr < BASE:
            raise PatchError(f'{addr:#x} is below the image base')
        o = addr - BASE
        got = bytes(self.data[o:o + n])
        return got + bytes(n - len(got))


@dataclass(frozen=True)
class Patch:
    addr: int
    new: bytes
    reason: str
    expect_sha256: str = None   # SHA-256 of the original bytes at addr..addr+len(new)
    expect_zero: bool = False   # the original bytes must all be zero (cave)


def _validate(p, original):
    if not isinstance(p.new, (bytes, bytearray)) or not p.new:
        raise PatchError(f'{p.reason}: no bytes to write')
    if not p.reason:
        raise PatchError(f'patch at {p.addr:#x} has no reason')
    if bool(p.expect_sha256) == bool(p.expect_zero):
        raise PatchError(f'{p.reason}: give exactly one guard (expect_sha256 or expect_zero)')
    check_writable(p.addr, len(p.new))
    orig = original.read(p.addr, len(p.new))
    if p.expect_zero and any(orig):
        raise PatchError(f'{p.reason}: {p.addr:#x}..{p.addr + len(p.new):#x} is not zero in the original')
    if p.expect_sha256 and sha(orig) != p.expect_sha256:
        raise PatchError(f'{p.reason}: original bytes at {p.addr:#x} are not the expected ones (wrong firmware version?)')
    if p.expect_sha256 and p.addr + len(p.new) > original.end:
        raise PatchError(f'{p.reason}: a hash-guarded patch cannot extend the image')


def apply(original, patches):
    """Return (patched Image, log dict). The original is not modified."""
    ps = sorted(patches, key=lambda p: p.addr)
    for p in ps:
        _validate(p, original)
    for a, b in zip(ps, ps[1:]):
        if a.addr + len(a.new) > b.addr:
            raise PatchError(f'overlap: "{a.reason}" and "{b.reason}"')
    data = bytearray(original.data)
    if ps:
        top = max(p.addr + len(p.new) for p in ps)
        if top > APP_END:
            raise PatchError('write beyond the application end')
        if top - BASE > len(data):
            data.extend(bytes(top - BASE - len(data)))
    entries = []
    for p in ps:
        o = p.addr - BASE
        entries.append(dict(addr=p.addr, size=len(p.new), reason=p.reason,
                            original_sha256=sha(original.read(p.addr, len(p.new))), new_sha256=sha(p.new)))
        data[o:o + len(p.new)] = p.new
    patched = Image(data)
    log = dict(schema=1, original_sha256=original.sha256(), original_size=len(original.data),
               patched_sha256=patched.sha256(), patched_size=len(patched.data), entries=entries)
    return patched, log


def revert(patched, log, original):
    """Undo apply(): needs the original image. Verifies every step and the final hash."""
    if patched.sha256() != log['patched_sha256']:
        raise PatchError('this image is not the one the log describes')
    if original.sha256() != log['original_sha256']:
        raise PatchError('the original image is not the one the log was made from')
    data = bytearray(patched.data)
    for e in reversed(log['entries']):
        o = e['addr'] - BASE
        if sha(data[o:o + e['size']]) != e['new_sha256']:
            raise PatchError(f'bytes at {e["addr"]:#x} changed since the build')
        data[o:o + e['size']] = original.read(e['addr'], e['size'])
    del data[log['original_size']:]
    out = Image(data)
    if out.sha256() != log['original_sha256']:
        raise PatchError('revert did not reproduce the original (not written)')
    return out
