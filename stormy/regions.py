"""Memory map of a Bento image and the areas no patch may ever touch."""

BASE = 0x08040000                 # bento1.bin is loaded here; file offset = address - BASE
APP_END = 0x081E0000              # the application must stay below this address
BOOTLOADER = (0x08000000, 0x08040000)
DISK_MODE = (0x080E0000, 0x08100000)   # a build that wrote here boot-looped
M7_BANK = (0x08040000, 0x080E0000)     # audio core
M4_BANK = (0x08100000, 0x081E0000)     # UI core


class RegionError(ValueError):
    pass


def check_writable(addr, size):
    """Raise RegionError unless [addr, addr+size) may be written."""
    end = addr + size
    if size <= 0:
        raise RegionError(f'empty write at {addr:#x}')
    if addr < BOOTLOADER[1] and end > BOOTLOADER[0]:
        raise RegionError(f'{addr:#x}..{end:#x} touches the bootloader')
    if addr < DISK_MODE[1] and end > DISK_MODE[0]:
        raise RegionError(f'{addr:#x}..{end:#x} touches the disk-mode area {DISK_MODE[0]:#x}..{DISK_MODE[1]:#x}')
    if addr < BASE or end > APP_END:
        raise RegionError(f'{addr:#x}..{end:#x} is outside the application {BASE:#x}..{APP_END:#x}')
