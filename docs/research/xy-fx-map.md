# Stock XY performance effects (Live A / Live B): what is mapped

Research notes for extending the XY effects. Read-only analysis of the official
1.6.1 and 1.6.8 `bento1.bin`. Addresses only; no firmware excerpts are included.
Status of each item is marked **confirmed** (read directly in the code/data) or **inferred**.

## What the XY effects are
Two slots, **LiveA FX** (parameter id `0xFC`, key `fxliveatype`) and **LiveB FX**
(`0xFD`, key `fxlivebtype`), each with a Hold toggle (`0xF1` / `0xF2`). They process the
master in place after the summer and before the master compressor (the same point
Playground's XY routing hooks around).

## Image layout and cores (read first; checked on 1.6.8 on 3 Dec 2026)
Every address in this note is a flash address in `bento1.bin` loaded at **`0x08040000`** (file offset =
address - `0x08040000`). The image holds two application banks, one per core of the dual-core chip:

| Bank | Flash range | Core | Evidence | Holds |
|---|---|---|---|---|
| 1 | `0x08040000..0x080DFFFF` | **M7** | vector table at `0x08040000` (initial SP `0x2404CDA0`, reset `0x080403CD`) | audio engine, the XY effect pool, HAL (LTDC init at `0x080446BA`) |
| 2 | `0x08100000..0x081DFFFF` | **M4** (the UI core) | vector table at `0x08100000` (initial SP `0x3003AAA8`, reset `0x081003CD`); the palette tool places the UI's initialised data at RAM `0x30000000` | display pages, parameter descriptors, name lists |

Vector tables and stack addresses are **confirmed** (read directly). Which core runs which bank is **inferred**
from them and from the existing notes in `tools/playground_palette.py` and `tools/port/free_space.py`; the
STM32H7 dual-core boot convention (M7 from bank 1, M4 from bank 2) agrees. `0x08000000..0x0803FFFF` is the
bootloader and is not part of this image. `bento2.bin` (85,696 bytes, the second chip; see the developer
guide) is not used by anything in this note; its vector table points at `0x9000xxxx` addresses, not at
these banks.

Reference image for this note: 1.6.8 `bento1.bin`, SHA-256
`cb8f830ec3ab45a92d120ae9688e380573b24ad88710a3ad3d21af6ffb3c8d0d`, 1,535,540 bytes.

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

## UI side (M4 core, bank 2 of `bento1.bin`, 1.6.8)
- The XY page's parameter descriptors carry the same two name lists. LiveA list pointer
  `0x081A1FC8`, LiveB list pointer `0x081A1FB0`; they sit in a literal pool around
  `0x08167668..0x08167690` (**confirmed**). The M7 side builds equivalent descriptors in code
  with the item count as an immediate (3 and 6).
- **Confirmed:** the two name lists are referenced from exactly one place each: the pool words at
  `0x08167670` (LiveA) and `0x0816767C` (LiveB).
- Playground already patches this view (vtable slot and bar update), so UI hooks there have a
  precedent.

### How the UI core registers the two XY choices (read-only analysis, 1.6.8; nothing patched or run on a device)
- **Registration function:** a very large UI-construction function starting at `0x08165848`
  (`push.w {r4-r11,lr}`). It registers LiveA at `0x081673FA..0x0816740A` and LiveB at `0x0816740E..0x0816741C`,
  after the `fx3type` choice (id `0x103`) and before the Hold toggles (`0xF1`, `0xF2`).
- **Helper `0x0816576C` (choice parameter):** builds a `0x24`-byte descriptor on the stack and passes it to
  `0x08165740`. Layout: `+0` id (u16), `+2` kind (`7` = choice list), `+4` label pointer, `+8` list pointer,
  `+0xC` item count, `+0x18` save-key pointer. `0x08165740` copies it into a table of 32-byte records indexed by id
  (table base read from the pointer at `0x08165768` = RAM `0x30032DE4`) and **silently ignores ids >= `0x1F2`**.
  It does no range check on the count or the list.
- **LiveA (id `0xFC`):** list pointer from the pool word at `0x08167670` (`0x081A1FC8`), count is the immediate in
  `movs r3,#3` at `0x081673FE`, key `fxliveatype`, label "LiveA FX".
- **LiveB (id `0xFD`):** list pointer from the pool word at `0x0816767C` (`0x081A1FB0`), key `fxlivebtype`, label
  "LiveB FX". The count is **not** an immediate here: `str r7,[sp]` at `0x08167412` stores `r7`, which was set by
  `movs r7,#6` at `0x08166CD2` and is read again later (`0x0816742A`, `0x0816743E`), so editing that immediate
  would change other registrations too.
- **The lists are packed back to back** as arrays of string pointers: LiveB (6 entries, `0x081A1FB0`), LiveA
  (3 entries, `0x081A1FC8`), then the `fx3type` list (`Flanger+Dist`, `Chorus`, `Phaser`, `0x081A1FD4`) and the
  others. A list cannot grow in place without overwriting its neighbour, so a longer list has to be copied to free
  flash in bank 2 together with the new name strings.
- **Consequence for a design (not implemented, not tested):** LiveA needs a pool-word change plus a one-byte
  count change. LiveB needs the pool-word change and a way to give a different count: the four bytes at
  `0x08167412..0x08167415` (`str r7,[sp]` and `ldr r3,[pc,#0x264]`) could become a `b.w` to a small routine in
  free bank-2 flash that stores the new count, loads the new list pointer and branches back to `0x08167416`.
- **Still open:** who else reads the chosen type values (the XY page drawing, Playground's XY views, anything
  that clamps a stored index on project load), and the M7's own count checks (see "What adding a new effect would
  need"). A UI-only change would let the user pick an index the M7 rejects.

### The M7 copy of the same two parameters, and the load path (read-only analysis, 1.6.8)
- **M7 registration:** a function starting at `0x08068BE0` (about 4,100 instructions) fills an object with records
  of the same layout as the UI's (id, kind, label, list pointer, count, key). The LiveA record is at object
  `+0xF80`, LiveB at `+0xFA0`. The M7 has its **own** packed name lists: LiveA `0x080A763C` (3 entries) and
  LiveB `0x080A7648` (6 entries), followed by an unrelated list.
- **M7 counts cannot be edited in place.** LiveA's count comes from `movs r0,#3` at `0x0806BBB8`, which also feeds
  the `fx3type` record (id `0x103`, stored at `0x0806BBC4`); its own store is `str.w r0,[r7,#0xF8C]` at
  `0x0806BBF6`. LiveB's count is register `fp`, set once by `mov.w fp,#6` at `0x08068C74` and stored by 46
  records; its own store is `str.w fp,[r7,#0xFAC]` at `0x0806BC28`. Each store is one 4-byte instruction, the
  size of a `b.w`.
- **M7 set-type (`0x0809E420`) ignores out-of-range values silently.** For id `0xFC` it returns without doing
  anything when the value is above 2 (`cmp r2,#2` at `0x0809E460`); the emulator check confirms the same for
  `0xFD` (value 6 rejected). It has one direct caller (`0x0809E380`); everything else reaches it through the
  object's method table.
- **UI consumers of the descriptor count (all 10 call sites of the count getter `0x08168498`):** the choice-value
  text routine (`0x081685E8`: an index at or above the count prints a placeholder instead of reading the list);
  the selector widget set-up (`0x08173268`: count becomes the widget range, list and field `+0x1C` are copied;
  its range setter `0x081742D8` has no fixed cap); two slider drawing helpers (`0x0817DF18`, `0x0817E11C`); the
  unrelated ids `0x1EA`, `0x1EE`, `0x1F0` (clamped to 8, 4, 8); and a step-count helper at `0x0814943E` whose
  purpose was not determined. None of them is a project loader.
- **Load path:** the save key is turned into an id by `0x08168580` (scans the 32-byte records, compares the key at
  `+0x18`), called from `0x0812F11A` and `0x08130D46`. No clamp of a loaded index against the descriptor count
  was found on the UI core. Limit of this check: it follows calls to the accessors, so a direct read of a record's
  count field would not show up.
- **Consequences (risks, not tested):** an out-of-range index is harmless where it was read (text is bounds-checked,
  the M7 ignores it), but other readers of the stored type were not audited (anything indexing an array by the
  type, Playground's XY views). A project saved with a new index and opened in stock firmware hands stock an
  index it never produces; what stock does with it is unknown.

### Who can read a descriptor's count, and who uses the XY ids (read-only analysis, 1.6.8, 4 Dec 2026)
- **The UI table is reached only through one RAM variable.** `0x30032DE4` is a *pointer variable* (not the table):
  the registration function allocates `0x3E40` bytes with the allocator at `0x08104DB4`, stores the pointer there
  (`0x0816585A`) and zeroes the block. Exactly **12 words in the whole image** equal that variable's address: the
  helper (`0x08165768`), the registration function (`0x08165B24`) and 10 in the accessor module
  (`0x081683F4..0x081685E4`). Nine record-address computations in that module each load a field; **none returns a
  pointer to the record**. Statically, no code outside the module can read a record's count field, so the ten count
  call sites listed above are *all* the readers (open item U7 is closed, with the usual limit that a runtime copy of
  the pointer cannot be seen statically, and every load of it is in this module).
- **Candidate users of the XY ids `0xFC`/`0xFD` (open item U1, narrowed):** 52 immediates were found across both
  banks; those in bank-1 data above `0x080AE95C` and bank-2 data above `0x081A1B30` are data tables decoded as code
  and are excluded (not individually checked). The rest:

| Core | Address | What was observed | Reader of the stored value? |
|---|---|---|---|
| M4 | `0x08149838..0x081498E2` | XY view update reads the values of ids `0xFC`, `0xFD`, `0xF1`, `0xF2` through `0x08134A70` into view fields `+0x38/+0x3C/+0x40/+0x44`, **resets LiveA/LiveB to 0 when below 0 or at/above the count words** (see below), builds the page with `0x0814979C` and `0x081724F4` and binds each choice's id pair through `0x08149478` | **Yes**; read; see below |
| M4 | `0x08142A1C..0x08142A32` | tiny function returning the ids `0xFA, 0xFB, 0xFE, 0xFD, 0xFC, 0xF2` (index to id) | No (maps only) |
| M4 | `0x081358B8` | handler special-casing ids `0xF1` and `0xFC`, otherwise scanning a 20-entry table (stride `0x70`, `0x30031AC8`) for the id | Not determined |
| M4 | `0x08105340` | builds a record and passes `0xFC` to `0x08105E0C`, then loads a queue pointer (`0x30001120`) | Not determined (looks like an event) |
| M4 | `0x0813F2D0..0x0813F2F2`, `0x08143028`, `0x0814316E`, `0x08160B64`, `0x081050C8` | ids passed to helpers `0x0812EB68`, `0x08142D70`; a `cmp r0,#0xfc` range check | Not determined |
| M4 | `0x08167406`, `0x08167418`, `0x08177C5E` | registration and the selector widget range (already mapped) | Count only |
| M7 | `0x0805B080`, `0x0806E74A` | id dispatchers special-casing `0xFA`, `0xFC`, `0xF8`; the `0xFC` handler at `0x0806E760` reads/writes a **byte at object offset `+0x2C68`** (values 0 and 2) next to 64-bit position/timing fields | **Probably not** (inferred): timing/state in a different id space; confirm in the emulator |
| M7 | `0x0806BBEA`, `0x0806BC1C`, `0x0809E420`, `0x0809E428` | registration and set-type (already mapped) | Set-type only |

  So U1 is not closed: the XY view update and the M7 `+0x2C68` byte must be read before any index above the stock
  maximum is trusted.

### The XY view's own tables (1.6.8; found 4 Dec 2026, anchored in `bento_xy_sites.py`)
The view update (`0x08149838`) loads four literal-pool words (`0x081498E8..0x081498F4`) pointing at two tables in
bank-2 flash: for LiveB a count word `6` at `0x081B58AC` followed by six **(X id, Y id)** pairs of u16 at `0x081B58B0`
(Bitcrusher `0x161/0x162`, Filter `0xCF/0x33`, Echo `0xF8/0xF9`, Echo HPF `0xF8/0xFA`, Flanger `0x15F/0x160`, Echo 2
`0xFB/0xF9`); for LiveA a count word `3` at `0x081B58C8` followed by three pairs at `0x081B58CC` (Repeater `0xF5/0xF4`,
Gater `0xF6/0xF7`, Filter `0xCF/0x33`). LiveB's table ends exactly at LiveA's count word, so neither grows in place.
For each slot the update compares the stored value with the count word and writes 0 into the view field if it is
negative or not below it; `0x08149478` then copies the pair at `table + 4 * value` into the page's widgets. The
addresses differ in 1.6.1 (`0x081B29D0`, `0x081B29EC`); the finder derives them per version.

## Project save keys (1.6.8)
The strings `fxliveatype` and `fxlivebtype` exist twice each, once per bank: M7 copies at `0x080A928C` and
`0x080A92A4` (next to the labels "LiveA FX", "LiveB FX", "Hold A", "Hold B"), M4 copies at `0x0819037C` and
`0x08190394`. **Confirmed** that they are present; **not read:** the code that writes the type index into a project
and the code that restores it (including whether a stored index is range-checked on load). The claim in
"What adding a new effect would need", item 6, therefore stays **inferred**.

## Room for new code (stock 1.6.8 only; Playground already uses some of it)
Zero-filled flash after the stock content, by the same method as `tools/port/free_space.py` (no guard bytes
subtracted, no Playground use subtracted):

| Bank | Content ends | Zero room up to the bank end |
|---|---|---|
| 1 (M7) | `0x080CFC59` | about 66,000 bytes (to `0x080E0000`) |
| 2 (M4) | `0x081B6E34` | about 168,000 bytes (to `0x081E0000`) |

These are upper bounds for the stock image. The real budget is whatever `tools/port/free_space.py --build <built
folder>` reports for a built Playground, because Playground's own code lives there. Effect code runs on the M7,
so it belongs in bank 1; the XY page labels belong in bank 2.

## Hook sites to add to the hook inventory (1.6.8 addresses)
None of these is in `tools/port/hook_features.json` or `hooks_168.py` yet.
| Site | 1.6.8 | Purpose |
|---|---|---|
| Effect factory | `0x0809DE40` | return a new class's object for ids beyond `0x2A` |
| Release routine | `0x0809DF80` | must not touch pool flags for an object outside the pool |
| Set-type function | `0x0809E420` | range checks (`<=2`, `<=5`) and class-id tables at `0x080A6D8C` / `0x080A6D90` |
| UI name lists (M4) | pool words `0x08167670`, `0x0816767C` | longer lists and item counts |
| UI descriptors built in code (M7) | not located | item count immediates (3 and 6) |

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
- How Echo / Echo HPF / Echo 2 differ.
- Every reader of the stored XY types beyond the ten count call sites (array indexing by type, Playground's XY views).
- What stock firmware does with a stored index it never produces (a project saved with a new effect, opened on stock).
- The purpose of the step-count helper at `0x0814943E`.
- How much room is left for new code/RAM after Playground's own use (stock capacity is in "Room for new code"; RAM is not assessed).
- Whether Playground's 1.6.1 -> 1.6.8 hook finder can carry these new hook sites (they must be
  added to its hook inventory).

## Reproduce
```sh
python3 tools/research/bento_locate_xyfx.py /path/to/original/bento1.bin
pip install capstone unicorn==2.1.4
python3 tools/research/bento_xy_sites.py check /path/to/original/bento1.bin 1.6.8   # every site in docs/SDK_MAP.md, or 1.6.1
python3 tools/research/bento_disasm.py /path/to/original/bento1.bin 0x0809e420 0x0809e4a0
python3 tools/research/bento_verify_fx.py /path/to/original/bento1.bin 1.6.8   # or 1.6.1
pip install numpy
python3 tools/research/bento_verify_process.py /path/to/original/bento1.bin 1.6.8   # or 1.6.1
```
Use your own original files. Never commit firmware or disassembly dumps of it. The scripts load the image at
`0x08040000` (see "Image layout"); `tools/port/*` scripts need `BENTO_STOCK_OLD` / `BENTO_STOCK_NEW`
(your own originals) set in the environment.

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
**Ids are not stable across versions.** Flanger and Bitcrusher were renumbered between 1.6.1
and 1.6.8 (found because the emulator check failed on 1.6.1; see "Verified in an emulator").
| Effect | 1.6.1 | 1.6.8 | Kind of each |
|---|---|---|---|
| Repeater | `0xF4`, `0xF5` | `0xF4`, `0xF5` | continuous, **4-step selector** |
| Gater | `0xF6`, `0xF7` | `0xF6`, `0xF7` | **4-step selector**, continuous |
| Echo | `0xF8` + one more | `0xF8` + one more | (not fully decoded) |
| Filter | `0x33`, `0xCF` | `0x33`, `0xCF` | (not tested; looks like shared generic ids) |
| Flanger | `0x161`, `0x162` | `0x15F`, `0x160` | continuous, continuous |
| Bitcrusher | `0x163`, `0x164` | `0x161`, `0x162` | continuous, continuous |

Continuous ids take integers around 0..1000 and read back within 1. A **4-step selector**
accepts 0..3 and clamps anything higher to 3 (confirmed in the emulator). Bitcrusher state is
normalised floats at +0x28 (X) and +0x2C (Y); getParam multiplies by a constant and truncates.
Ids appear to follow registration order, so a new effect should not hard-code an id from another
version (**inferred**; the registry must be checked for what is actually unused).

### Version stability (1.6.1 vs 1.6.8)
All 24 class-specific methods compared (process, setParam, getParam, reset for six effects)
have **identical instruction counts** in both versions, and the effect DSP did not change
materially. What did change: addresses, and **the parameter ids of Flanger and Bitcrusher**
(table above). Of the nine methods whose instructions differed, those are the ones that
embed the ids. Treat addresses *and* ids as per-version data.

## Verified in an emulator (stock code, original images)
`tools/research/bento_verify_fx.py` loads an original `bento1.bin` into Unicorn (Cortex-M7),
runs the firmware's own pool initialiser, factory, release, class-id getters, setParam/getParam
and set-type routine, and checks the claims above. Results: **67/67 on 1.6.8, 66/66 on 1.6.1.**

Verified (by running the code, not just reading it):
- The pool singleton is created at `0x2401B248` (same address in both versions).
- Each class returns instance A and then instance B at the documented pool offsets; in-use flags
  are set; a third claim fails; unknown class ids (`0x23`, `0x2B`, `0x00`) are rejected.
- Every instance's `+0x3C` returns a pointer to a 32-bit class id.
- Release clears the flag and the next claim reuses that instance.
- setParam/getParam round-trip on the ids listed, including the two 4-step selectors.
- The set-type routine maps LiveA values 0..2 and LiveB values 0..5 to the documented classes,
  rejects LiveA 3 and LiveB 6, copies the owner's base fields (+0x0C, +0x12) into the new
  effect, and parks the previous effect at owner+0x18 with a 0x100 counter at +0x1C.
- **The owner is itself an object of the same base class** (it needs a method table; the swap
  routine calls its base-class getters).
- Class ids `0x28` and `0x29` yield the same Echo instance with identical initial state: Echo,
  Echo HPF and Echo 2 are one object type, distinguished some other way (not yet found).

## `process` and the per-effect event queue (verified in an emulator)
`tools/research/bento_verify_process.py` builds a minimal audio context and runs the stock
Bitcrusher `process` on known audio. **16/16 on 1.6.8 and 16/16 on 1.6.1, with identical audio
output in both versions** (so the DSP itself is unchanged).

**Audio context (`ctx`) layout used by effects**
- Buses are 20-byte records at `ctx + 0x5AC + id*20` (master = id `0xF`) and scratch buses at
  `ctx + 0x764 + n*20`: `+0` capacity, `+4` frames (0 = capacity), `+8` left pointer,
  `+0xC` right pointer, `+0x10` silent flag, `+0x11` stereo flag. A bus is identified by
  the effect's base field `+0x12`.
- `process(this, ctx)` returns 1. While the effect is neither enabled, held, nor fading it
  returns immediately and leaves the audio untouched. When active it works **in place** on the
  master bus's float buffers for exactly the bus's frame count (samples after that are untouched).
  A mono bus processes the left buffer only.

**How the XY pad reaches an effect: events, drained at the start of every `process`.**
- Each effect has a queue keyed by its base field `+0x0C`. Lookup: `ctx+0x508` holds an entry
  count, entries are `{key, index}` pairs of 8 bytes starting at `ctx+8`; queue `n` is at
  `ctx[1] + n*0x604` (`ctx[1]` is the arena base). A key with no entry returns an always-empty
  queue at `arena + 0x3BC7C`.
- A queue is 24-byte event records, the count at queue `+0x600`. Record: `+0` type (byte),
  `+0xC` id (u16), `+0x10` value (s32). The engine clears the count; the effect does not.
- Event **`0x3E`** carries a control: ids `0xEF` (value 1 = enable, otherwise disable) and `0xF0`
  (non-zero = enable) go to the base enable method (vtable `+0x48`); any other id goes to the
  effect's `setParam` (the Bitcrusher handles it inline for its own two ids).
- Event **`0x48`** resets the effect (vtable `+0x54`) and clears its sample-hold state.
- The drain loop is **per class**, not shared: each effect's `process` begins with its own
  copy, built from three shared helpers (queue lookup, event fetch, event record init).
  A new effect must include the same loop.

**Bitcrusher behaviour measured through the stock code**
- X (the first id, bit depth): clean up to about 500, audibly crushing from about 750, five
  distinct output levels at 1000.
- Y (the second id, rate reduction): 0 is clean, and even 250 holds samples heavily.
- Both at 0 = untouched audio. The effect is a straight in-place insert on the master bus.

## Still not verified
- Anything on the UI core (the XY page labels and how new parameters get names).
- Project save/load of a new choice.
- Echo / Echo HPF / Echo 2 differences, and the other effects' `process` details.
- Everything on real hardware.

