"""Thumb-2 encoders with range checks (verified against capstone in the tests)."""
import struct


class ThumbError(ValueError):
    pass


def _t4(src, dst, second):
    if src & 1 or dst & 1:
        raise ThumbError('addresses must be even')
    off = dst - (src + 4)
    if not -(1 << 24) <= off < (1 << 24):
        raise ThumbError(f'target {dst:#x} is out of range of {src:#x} (+-16 MB)')
    s = (off >> 24) & 1
    j1 = ~((off >> 23) & 1 ^ s) & 1
    j2 = ~((off >> 22) & 1 ^ s) & 1
    hw1 = 0xF000 | (s << 10) | ((off >> 12) & 0x3FF)
    hw2 = second | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7FF)
    return struct.pack('<HH', hw1, hw2)


def b_w(src, dst):
    """4-byte unconditional branch from the instruction at src to dst."""
    return _t4(src, dst, 0x9000)


def bl(src, dst):
    """4-byte branch with link from the instruction at src to dst."""
    return _t4(src, dst, 0xD000)


def _imm8(base, reg, imm):
    if not 0 <= reg <= 7:
        raise ThumbError('only r0..r7')
    if not 0 <= imm <= 255:
        raise ThumbError('immediate must be 0..255')
    return struct.pack('<H', base | (reg << 8) | imm)


def movs_imm8(reg, imm):
    """movs rN, #imm (2 bytes)."""
    return _imm8(0x2000, reg, imm)


def cmp_imm8(reg, imm):
    """cmp rN, #imm (2 bytes)."""
    return _imm8(0x2800, reg, imm)
