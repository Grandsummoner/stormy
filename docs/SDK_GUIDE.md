# stormy SDK guide (v0.1.0)

stormy takes **your own** original `bento1.bin` and `bento2.bin`, applies the patches of a mod, proves the result can
be reverted byte for byte, and writes a new `bento1.bin` next to an unchanged `bento2.bin`. It contains no firmware.

**Status:** the foundation is done and tested without firmware. There are **no effect mods yet**: new XY effects
need the work listed in [SDK_ROADMAP.md](SDK_ROADMAP.md) (milestones M1 and M3) and open items U1 to U8 in
[SDK_MAP.md](SDK_MAP.md). Nothing here has been run on a device.

## Quick start (from a checkout)
```
pip install capstone==5.0.9            # only for the tests and the XY site check
python -m stormy check --bento1 bento1.bin --bento2 bento2.bin
python -m stormy build --bento1 bento1.bin --bento2 bento2.bin --mod examples/identity/mod.py --out out-identity
```
`check` names the version (1.6.1 or 1.6.8) and, from a checkout, runs the 27 XY site checks. The identity mod has no
patches: its `bento1.bin` must equal your original (the two sha256 lines in `BUILD.txt` match).
`python -m stormy revert --patched P --original O --log patchlog.json --out restored.bin` undoes a build.
(`pip install .` also gives a `stormy` command, but the XY site check only runs from a checkout.)

## What stormy guarantees
- Refuses unknown, modified or mismatched originals (a 1.6.1 `bento1.bin` with a 1.6.8 `bento2.bin` is refused).
- Every patch states what it replaces (SHA-256 of the original bytes, or "all zero" for a cave). A wrong guard, an
  overlap, a write to the bootloader (`0x08000000..0x0803FFFF`), to the disk-mode area (`0x080E0000..0x080FFFFF`) or
  past `0x081E0000` stops the build before anything is written.
- Before writing, the build reverts its own result and checks it equals your original; if not, nothing is written.
- `bento2.bin` is copied unchanged. The log holds hashes only, never firmware bytes.

## What stormy does not do
- It does not flash anything. Install both files with the normal update procedure ([QUICKSTART.md](QUICKSTART.md)),
  keeping your original files and an SD-card backup.
- It does not yet stop two mods claiming the same free flash (a cave allocator is roadmap item A4).
- It cannot tell you a build is safe on hardware. Emulator evidence is not hardware evidence.

## Writing a mod
A mod is a Python file:
```python
NAME = "my-mod"
SUPPORTS = ("1.6.8",)
def patches(image, version):          # image.read(addr, n) gives original bytes; addresses are flash addresses
    from stormy.patch import Patch, sha
    a = SITE_ADDRESS                  # from docs/research/xy-sites.json for this version, never typed by hand
    new_bytes = ...                   # your replacement bytes
    return [Patch(a, new_bytes, "why this patch exists", expect_sha256=sha(image.read(a, len(new_bytes))))]
```
`stormy.thumb` gives `b_w`, `bl`, `movs_imm8` and `cmp_imm8` (range-checked, tested against capstone). Site addresses for
the XY effects are in `docs/research/xy-sites.json`; find them with `bento_xy_sites.py`, never by hard-coding.
A mod is ordinary Python and runs with your permissions: read a mod before you run it.

## Tests
`python -m unittest discover -s stormy/tests -t .` (22 tests, no firmware). The safety rules were mutation-checked: each
guard was disabled in a copy and the tests failed every time. `.github/workflows/ci.yml` runs these tests and
`tools/port/test_hooksig.py` on every push (written here, not yet run on GitHub).
