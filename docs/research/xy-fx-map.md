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

## Effect object interface (1.6.8, read from the Bitcrusher; confirmed unless marked)
The factory's pool is one static object at RAM **`0x2401B248`** (created on first use by the
initialiser at `0x0809E220`; getter `0x0809E1C0`). Six effect classes are embedded in it, two
instances each (one per slot), with in-use flags at pool+`0x5D0..0x5DB`. Pool size is about `0x5E0`.

| Class id(s) | Effect | Constructor | Instances at pool+ | Size |
|---|---|---|---|---|
| 0x24 | Bitcrusher | `0x08064A20` | `0x4A8`, `0x4EC` | `0x44` |
| 0x25 | Repeater | `0x08056000` | `0x000`, `0x0D0` | `0xD0` |
| 0x26 | Gater | `0x0809F480` | `0x530`, `0x580` | `0x50` |
| 0x27 | Filter | `0x080A0280` | `0x3D8`, `0x440` | `0x68` |
| 0x28, 0x29 | Echo / Echo 2 (same object type) | `0x0809DCA0` | `0x1A0`, `0x270` | `0xD0` |
| 0x2A | Flanger | `0x080A1F40` | `0x340`, `0x38C` | `0x4C` |

Every effect derives from one base class (constructor `0x0809D160`, argument 2 = channels:
**inferred**). The Bitcrusher's method table is at `0x080AC82C`. Slots used:

| Slot | Role | Bitcrusher |
|---|---|---|
| +0x08 | **process(this, ctx)**: reads the master bus via ctx and `this+0x12` (bus id), works in place on the L/R float buffers for the block, returns 1 | `0x08064760` |
| +0x28 / +0x2C / +0x30 | base setters (store a word at +0x0C, a halfword at +0x12, ...). Stock code compares the slot to the default and inlines it | `0x08054540` / `0x08054580` / `0x08054560` |
| +0x3C | returns a pointer whose first byte is the class id (**inferred**) | shared `0x080A2880` |
| +0x40 | **setParam(this, id, value)**: value is an integer, scaled to float. Bitcrusher uses ids `0x161` and `0x162` (the XY pad's X and Y) | `0x08064980` |
| +0x50 | setHold(this, bool) (Hold A / Hold B) | shared `0x0809D0A0` |
| +0x54 | reset(this): called when an instance is claimed and when it is released | `0x08064740` |

State in the Bitcrusher object: sample-hold counters and a float at +0x28..+0x40, a block
constant at +0x20. The base class keeps a hold flag at +0x15 (copied from the old effect to
the new one when the choice changes).

Swapping: the XY slot object keeps the active effect at `+0x14` and a fading-out one at
`+0x18` with a counter (`0x100`) at `+0x1C`; the old effect is released through
`0x0809DF80(pool, old)` after the swap.

## Consequences for a new effect (design, not implemented)
- **No room in the pool.** Its size is fixed, so a new effect's instances must live in memory
  we own, not in the pool. The factory and the release routine both identify instances by
  pool offset, so both need a small hook for the new class ids (new object returned; release
  must not touch pool flags for it).
- **Clone, don't invent.** The cheapest route is a copy of an existing effect's method table
  (24 words; slots +0x58 and +0x5C are null) with our own process, setParam and reset in slots +0x08, +0x40, +0x54, and
  the rest left as the stock base-class functions.
- **Parameters.** New X/Y parameter ids and labels on the XY page are still needed (the stock
  XY page gets names such as "Rate Reduc" from its parameter descriptors on the UI core).
- **Still unmapped:** the exact base-class fields, the ctx structure beyond what the Bitcrusher
  uses, and the UI-core descriptors for the effect parameters.

## Differential comparison of the six effects (1.6.8)
Method: find each class's method table through its constructor (called from the pool
initialiser), then compare slot by slot.

| Slot | Role | Same for every effect? |
|---|---|---|
| +0x0C..+0x38 (11 slots) | base-class defaults | **Yes**, identical code in all six |
| +0x48, +0x4C | per-class stubs that jump straight to shared code (`0x0809CC00`, `0x080A3440`) | behaviour shared |
| +0x50 setHold | default `0x0809D0A0` for Bitcrusher, Gater, Filter, Flanger; Repeater and Echo override it | mostly shared |
| +0x00 / +0x04 | destructors | per class |
| +0x08 | **process** | per class |
| +0x3C | returns a pointer to a 32-bit constant holding the **class id** | per class (confirmed) |
| +0x40 | **setParam(this, id, value)** | per class |
| +0x44 | **getParam(this, id)**: returns the current value as an integer (float state x scale) | per class (new finding) |
| +0x54 | **reset(this)** | per class |

So a new effect supplies eight small functions (two destructors, process, class-id getter,
setParam, getParam, reset) and reuses the shared ones for everything else.

### XY parameter ids per effect (from getParam; the pad's X and Y)
| Effect | Ids |
|---|---|
| Repeater | `0xF4`, `0xF5` |
| Gater | `0xF6`, `0xF7` |
| Echo | `0xF8` and a second one (not fully decoded) |
| Filter | `0x33`, `0xCF` (looks like it reuses existing generic ids) |
| Flanger | `0x15F`, `0x160` |
| Bitcrusher | `0x161`, `0x162` |

Ids grow with the order effects were added, so a new effect would take the next free ids
(**inferred**; the registry must be checked for what is actually unused).

Bitcrusher state: normalised floats at +0x28 (X) and +0x2C (Y); getParam multiplies by a
constant and truncates to an integer, setParam does the inverse.

### Version stability (1.6.1 vs 1.6.8)
All 24 class-specific methods compared (process, setParam, getParam, reset for six effects)
have **identical instruction counts** in both versions. In 15 of 24 the instruction sequence is
also identical; the other 9 differ only in how my comparison treats address-dependent operands
(not individually verified). Conclusion: the effect interface and DSP did not change between
versions, only their addresses (up to a few hundred bytes for some classes, `0xC00` for others).
