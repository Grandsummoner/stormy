# Stock XY performance effects (Live A / Live B): what is mapped

Research notes for extending the XY effects. Read-only analysis of the official
1.6.1 and 1.6.8 `bento1.bin`. Addresses only; no firmware excerpts are included.
Status of each item is marked **confirmed** (read directly in the code/data) or **inferred**.

## What the XY effects are
Two slots, **LiveA FX** (parameter id `0xFC`, key `fxliveatype`) and **LiveB FX**
(`0xFD`, key `fxlivebtype`), each with a Hold toggle (`0xF1` / `0xF2`). They process the
master in place after the summer and before the master compressor (the same point
Playground's XY routing hooks around).

## Choices per slot (confirmed, identical in 1.6.1 and 1.6.8)
| Slot | UI values | Choices | Internal class ids |
|---|---|---|---|
| LiveA | 0..2 (3) | Repeater, Gater, Filter | 0x25, 0x26, 0x27 |
| LiveB | 0..5 (6) | Bitcrusher, Filter, Echo, Echo HPF, Flanger, Echo 2 | 0x24, 0x27, 0x28, 0x28, 0x2A, 0x29 |

"Echo" and "Echo HPF" share class 0x28 (a mode difference, not a separate class: **inferred**).
Filter (0x27) is offered in both slots.

## Where it lives (1.6.1 -> 1.6.8, same structure, code moved by 0xC00)
| Item | 1.6.1 | 1.6.8 |
|---|---|---|
| Set-type function (value range check, then class-id lookup) | `0x0809D820` | `0x0809E420` |
| LiveA class-id table (3 bytes) | `0x080A65CC` | `0x080A6D8C` |
| LiveB class-id table (6 bytes) | `0x080A65D0` | `0x080A6D90` |
| Effect factory (class id -> instance) | `0x0809D240` | `0x0809DE40` |

- **Confirmed:** the set-type function rejects LiveA values above 2 and LiveB values above 5,
  maps the value through the byte table, and hands the class id to a shared routine that
  swaps the active effect.
- **Confirmed:** the factory accepts ids `0x24..0x2A` (seven classes) and returns **preallocated
  instance objects embedded in one pool object**, with in-use flags (two per class, so each
  class can be live in both slots). It does not allocate. Each instance has a vtable and the
  factory calls one of its methods on activation.
- **Inferred:** the vtable slots used by this code (+0x28, +0x2C, +0x3C, +0x40, +0x50, +0x54)
  are the effect interface (activate, process, set X/Y, hold). Not yet identified one by one.

## UI side (second core, still inside `bento1.bin`, 1.6.8)
- The XY page's parameter descriptors carry the same two name lists. LiveA list pointer
  `0x081A1FC8`, LiveB list pointer `0x081A1FB0`; they sit in a literal pool around
  `0x08167668..0x08167690` (**confirmed**). The M7 side builds equivalent descriptors in code
  with the item count as an immediate (3 and 6).
- Playground already patches this view (vtable slot and bar update), so UI hooks there have a
  precedent.

## What adding a new effect would need (design, nothing implemented)
1. A new effect class with a compatible vtable, its state in RAM we are allowed to use.
2. A new class id and entry in the factory path (the factory is a fixed 7-way switch with
   embedded instances, so this is a hook, not a table edit).
3. Longer enum lists (new arrays in verified-free space), updated item counts, and the range
   checks in the set-type function (`<=2`, `<=5`), on **both** cores' descriptors.
4. Class-id table entry for the new choice.
5. XY page labels/parameter mapping.
6. Project save/load: the type is stored by index under the keys above; appending choices at
   the END keeps old projects valid (**inferred**, needs an emulator check).

## Not yet known
- The effect vtable layout, and how XY X/Y values reach an effect.
- How much room is left for new code/RAM after Playground's own use (`tools/port/free_space.py`).
- Whether Playground's 1.6.1 -> 1.6.8 hook finder can carry these new hook sites (they must be
  added to its hook inventory).

## Reproduce
```sh
python3 tools/research/bento_locate_xyfx.py /path/to/original/bento1.bin
pip install capstone
python3 tools/research/bento_disasm.py /path/to/original/bento1.bin 0x0809e420 0x0809e4a0
```
Use your own original files. Never commit firmware or disassembly dumps of it.
