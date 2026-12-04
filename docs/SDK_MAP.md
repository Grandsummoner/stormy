# Bento XY effects: SDK map

**Status:** a research map, not SDK code. Evidence is the stock `bento1.bin` of **1.6.1** and **1.6.8**, read
statically and run in an emulator. **Nothing here has been run on a device.** Addresses only; no firmware
excerpts. Narrative evidence for every claim is in [research/xy-fx-map.md](research/xy-fx-map.md); this page is the
index, the recipes and the checklist.

## 0. How to use this map
- **Machine-readable table:** [research/xy-sites.json](research/xy-sites.json). Each site has an address, a size and a
  SHA-256 of the bytes there (never the bytes), per version.
- **Always check the user's own image first:**
  `python3 tools/research/bento_xy_sites.py check ORIGINAL_bento1.bin 1.6.8` (or `1.6.1`). It finds every site by
  anchors (strings, literal pools, fixed instruction patterns), compares it with the table, and fails loudly on
  any mismatch. An SDK must refuse to patch an image that does not pass.
- **New firmware version:** `bento_xy_sites.py derive IMAGE` either prints a full table or says which anchor broke;
  `build-json` rewrites the JSON from two images.
- **Confidence:** *confirmed* = read from the image and/or run in the emulator on both versions; *inferred* = a
  conclusion not yet checked; *open* = not looked at (section 8).

## 1. Architecture in one page
1. The **UI core (M4)** builds a table of 32-byte parameter records in RAM at start-up. Two of them are the XY
   effect choices: **LiveA FX** (id `0xFC`) and **LiveB FX** (id `0xFD`). Each carries a pointer to an array of name
   strings, an item count and a save key (`fxliveatype`, `fxlivebtype`). The selector widget and the text routine
   read count and list from the record, so they follow it.
2. When the value changes, the **audio core (M7)** runs the **set-type function**. It ignores values above 2
   (LiveA) or 5 (LiveB), maps the value through a byte table to an effect **class id**, and hands it to a shared
   routine that swaps the active effect.
3. The **factory** turns a class id (`0x24..0x2A`) into one of **preallocated instances** embedded in a single pool
   object in RAM (`0x2401B248`, about `0x5E0` bytes, created on first use). It does not allocate. In-use flags
   (two per class) stop a third claim. The **release** routine frees one.
4. An instance is an object with a method table (activate, process, set X/Y, hold, and others). The two XY effects
   process the **master bus in place**, between the summer and the master compressor.
5. The M7 also registers records of the same layout for LiveA/LiveB, with **its own** name lists and counts; both
   cores keep a copy of each save key string.

## 2. Image layout
All addresses are flash addresses in `bento1.bin` loaded at `0x08040000` (file offset = address - `0x08040000`).

| | Bank 1 | Bank 2 |
|---|---|---|
| Range | `0x08040000..0x080DFFFF` | `0x08100000..0x081DFFFF` |
| Core | M7 (audio) | M4 (UI) |
| Vector table | `0x08040000`: SP `0x2404CDA0`, reset `0x080403CD` (both versions) | `0x08100000`: reset `0x081003CD`, SP `0x300390F0` (1.6.1) / `0x3003AAA8` (1.6.8) |

Off limits: `0x08000000..0x0803FFFF` (bootloader) and `0x080E0000..0x080FFFFF` (the disk-mode area; a build that
wrote there boot-looped). Core-to-bank assignment is **inferred** from the vector tables and the existing notes.

## 3. Site table (generated: `bento_xy_sites.py markdown`)
Every row passes `check` on both images (37 of 37 on each).

| Site | Core | Kind | 1.6.1 | 1.6.8 | Size | What |
|---|---|---|---|---|---|---|
| `m7_settype` | M7 | function | `0x0809d820` | `0x0809e420` | 2 | set-type function for ids 0xFC/0xFD (first instruction) |
| `m7_classtab_A` | M7 | data | `0x080a65cc` | `0x080a6d8c` | 3 | LiveA value -> effect class id (3 bytes) |
| `m7_classtab_B` | M7 | data | `0x080a65d0` | `0x080a6d90` | 6 | LiveB value -> effect class id (6 bytes) |
| `m7_cmp_A` | M7 | instruction | `0x0809d860` | `0x0809e460` | 2 | set-type: LiveA value range check (cmp r2,#2; values above are ignored) |
| `m7_cmp_B` | M7 | instruction | `0x0809d8c0` | `0x0809e4c0` | 2 | set-type: LiveB value range check (cmp r2,#5; values above are ignored) |
| `m7_classtab_pool_A` | M7 | pool word | `0x0809d8d0` | `0x0809e4d0` | 4 | set-type: literal-pool word pointing at the LiveA class-id table |
| `m7_classtab_pool_B` | M7 | pool word | `0x0809d8d4` | `0x0809e4d4` | 4 | set-type: literal-pool word pointing at the LiveB class-id table |
| `m7_factory` | M7 | function | `0x0809d240` | `0x0809de40` | 2 | effect factory: class id 0x24..0x2A -> preallocated instance |
| `m7_release` | M7 | function | `0x0809d380` | `0x0809df80` | 2 | effect release routine (clears the pool in-use flag) (fixed offset from the factory) |
| `m7_pool_get` | M7 | function | `0x0809d5c0` | `0x0809e1c0` | 2 | getter for the pool singleton (creates it on first use) (fixed offset from the factory) |
| `m7_countstore_A` | M7 | instruction | `0x0806b3ee` | `0x0806bbf6` | 4 | M7 LiveA record: store of the item count (the source register is shared with the fx3type record) |
| `m7_countstore_B` | M7 | instruction | `0x0806b420` | `0x0806bc28` | 4 | M7 LiveB record: store of the item count (the source register holds a constant shared by dozens of records) |
| `m7_listpool_A` | M7 | pool word | `0x0806b5a8` | `0x0806bd78` | 4 | M7 LiveA record: literal-pool word holding the name-list pointer |
| `m7_listpool_B` | M7 | pool word | `0x0806b5b4` | `0x0806bd84` | 4 | M7 LiveB record: literal-pool word holding the name-list pointer |
| `ui_countimm_A` | M4 | instruction | `0x0816555e` | `0x081673fe` | 2 | UI LiveA registration: item count immediate (movs r3,#3) |
| `ui_countstore_B` | M4 | instruction | `0x08165572` | `0x08167412` | 4 | UI LiveB registration: `str r7,[sp]` + list-pointer load (4 bytes, the size of a b.w) |
| `ui_listpool_A` | M4 | pool word | `0x081657d8` | `0x08167670` | 4 | UI LiveA registration: literal-pool word holding the name-list pointer |
| `ui_listpool_B` | M4 | pool word | `0x081657e4` | `0x0816767c` | 4 | UI LiveB registration: literal-pool word holding the name-list pointer |
| `ui_choice_helper` | M4 | function | `0x081638cc` | `0x0816576c` | 2 | UI helper that builds a choice-parameter record (id, kind 7, label, list, count, key) |
| `ui_xy_countpool_A` | M4 | pool word | `0x08147d58` | `0x081498e8` | 4 | XY view update: literal-pool word of the countpool A (count word / (X,Y) id table address) |
| `ui_xy_countpool_B` | M4 | pool word | `0x08147d5c` | `0x081498ec` | 4 | XY view update: literal-pool word of the countpool B (count word / (X,Y) id table address) |
| `ui_xy_pairspool_A` | M4 | pool word | `0x08147d60` | `0x081498f0` | 4 | XY view update: literal-pool word of the pairspool A (count word / (X,Y) id table address) |
| `ui_xy_pairspool_B` | M4 | pool word | `0x08147d64` | `0x081498f4` | 4 | XY view update: literal-pool word of the pairspool B (count word / (X,Y) id table address) |
| `ui_xy_count_A` | M4 | data | `0x081b29e8` | `0x081b58c8` | 4 | XY view: item count word of the LiveA (X,Y) id table (also read by the clamp) |
| `ui_xy_pairs_A` | M4 | data | `0x081b29ec` | `0x081b58cc` | 12 | XY view: LiveA table of (X id, Y id) u16 pairs, one per choice |
| `ui_xy_count_B` | M4 | data | `0x081b29cc` | `0x081b58ac` | 4 | XY view: item count word of the LiveB (X,Y) id table (also read by the clamp) |
| `ui_xy_pairs_B` | M4 | data | `0x081b29d0` | `0x081b58b0` | 24 | XY view: LiveB table of (X id, Y id) u16 pairs, one per choice |
| `m7_key_A` | M7 | string | `0x080a8ad4` | `0x080a928c` | 12 | save key string of LiveA type (M7 copy) |
| `m4_key_A` | M4 | string | `0x0818de80` | `0x0819037c` | 12 | save key string of LiveA type (M4 copy) |
| `m7_key_B` | M7 | string | `0x080a8aec` | `0x080a92a4` | 12 | save key string of LiveB type (M7 copy) |
| `m4_key_B` | M4 | string | `0x0818de98` | `0x08190394` | 12 | save key string of LiveB type (M4 copy) |

| List | 1.6.1 | 1.6.8 | Entries |
|---|---|---|---|
| `m7_list_A` | `0x080a6e7c` | `0x080a763c` | Repeater, Gater, Filter |
| `m7_list_B` | `0x080a6e88` | `0x080a7648` | Bitcrusher, Filter, Echo, Echo HPF, Flanger, Echo 2 |
| `ui_list_A` | `0x0819f100` | `0x081a1fc8` | Repeater, Gater, Filter |
| `ui_list_B` | `0x0819f0e8` | `0x081a1fb0` | Bitcrusher, Filter, Echo, Echo HPF, Flanger, Echo 2 |

| (X id, Y id) table | 1.6.1 | 1.6.8 | Pairs in 1.6.8 |
|---|---|---|---|
| `ui_xy_pairs_A` | `0x081b29ec` | `0x081b58cc` | 0xf5/0xf4, 0xf6/0xf7, 0xcf/0x33 |
| `ui_xy_pairs_B` | `0x081b29d0` | `0x081b58b0` | 0x161/0x162, 0xcf/0x33, 0xf8/0xf9, 0xf8/0xfa, 0x15f/0x160, 0xfb/0xf9 |

Other facts per record: layout (UI and M7) is `+0` id (u16), `+2` kind (`7` = choice list), `+4` label pointer,
`+8` list pointer, `+0xC` item count, `+0x18` save-key pointer; the UI keeps 32-byte records indexed by id and
silently ignores ids `>= 0x1F2`. In the M7 object LiveA's record is at `+0xF80` and LiveB's at `+0xFA0` (both
versions).

## 4. Facts that shape every change
- **Name lists are packed back to back** (LiveB 6 entries, LiveA 3, then other lists), on both cores. A list cannot
  grow in place; a longer one must be copied to free flash together with its name strings.
- **A third copy exists: the XY view's own per-choice tables** of (X id, Y id) pairs, each with a count word that sits
  directly after the previous table (LiveB's table ends where LiveA's count begins). The view update reads both counts
  and **resets any stored value below 0 or at/above the count to 0** every time it runs. A new choice needs its own
  pair here (the ids of the two parameters the XY pad controls), so these must be relocated with the count words.
- **Counts are not always editable in place.** UI LiveA: yes (`movs r3,#3`, one byte). UI LiveB and both M7 records:
  no. The source register is shared with other records (the M7 LiveA count with the `fx3type` record, the LiveB
  constant by dozens), so each needs its 4-byte store replaced (a `b.w` to a cave).
- **Both M7 range checks are `cmp` + branch** (`cmp r2,#2`, `cmp r2,#5`); the class tables are indexed by byte.
  Out-of-range values are **ignored silently**, so a UI-only change cannot crash the M7.
- **The UI table cannot be read around the accessors** (one pointer variable, 12 references, no accessor returns a
  record pointer), so the ten count call sites are all the count readers.
- **The UI value text is bounds-checked** against the record's count (placeholder when out of range) and the
  selector widget has no fixed cap.
- **Ids are per-version data.** Flanger and Bitcrusher XY parameter ids changed between 1.6.1 and 1.6.8
  (`0x161/0x162` and `0x163/0x164` became `0x15F/0x160` and `0x161/0x162`). Never reuse an id across versions.
- **The factory takes only `0x24..0x2A`** and returns preallocated objects; the instance flags are two per class,
  so Echo and Echo 2 (ids `0x28`, `0x29`) are one object type.
- **Existing Playground work in this area (1.6.8, do not collide):** the XY per-track send mod hooks the M7 audio
  chain at `0x080A1166`, `0x0808F024`, `0x0808F034` and `0x08071C60` and keeps its code in the bank-1 cave
  `0x080DB8B0..0x080DB9F0`; its state words are `0x240416AC` and `0x240416B0`. The UI registration function
  (`0x08165848`), the XY view constructor/update (`0x081496A8`, `0x0814979C`) and slot-turn (`0x08173FA4`) are also
  referenced there. A new cave must come from `tools/port/free_space.py` (it knows what is used), not from the
  numbers in this page.

## 5. Recipes (designs only; nothing below has been built or tested)
**R1. Add a choice to LiveA and/or LiveB (reusing an existing effect class).** Needs all of:
1. New name list(s) and strings in free flash, one per core (UI in bank 2, M7 in bank 1), with the new entries.
2. UI: point `ui_listpool_A/B` at the new list; LiveA: change the `ui_countimm_A` immediate; LiveB: replace the 4
   bytes at `ui_countstore_B` with a `b.w` to a cave that stores the new count, loads the list pointer and returns
   to `ui_countstore_B + 4`.
3. M7: point `m7_listpool_A/B` at the M7 list; replace each 4-byte `m7_countstore_A/B` with a `b.w` to a cave.
   LiveA's source register is overwritten right after (checked in 1.6.8 and 1.6.1); LiveB's register `fp` holds a
   shared constant and **must be preserved** by the cave.
4. M7 set-type: raise `m7_cmp_A/B` (the immediate) and give the class tables (`m7_classtab_pool_A/B`) a longer
   table in free flash whose new entries are class ids the factory already accepts.
5. XY view: copy both (X id, Y id) tables and count words to free bank-2 flash with the new pairs, and point the four
   literal-pool words `ui_xy_countpool_A/B` and `ui_xy_pairspool_A/B` at them (data patches, no instruction change).
6. Check the stored-value readers (section 8, U1) before trusting any index above the stock maximum.

**R2. Add a new effect class.** Everything in R1 plus: a factory hook for ids above `0x2A`, a release hook that
does not touch pool flags for objects outside the pool, RAM for the instances (the pool is a fixed `0x5E0` bytes,
so new instances need their own RAM, not yet assessed), the effect object (constructor on the shared base class,
the methods in the interface table of `research/xy-fx-map.md`), and an unused parameter id for each of its X/Y
parameters, chosen per version from the unused records.

**R3. Port to a new firmware version.** Run `derive`; if every anchor holds, regenerate the JSON and re-run the
emulator checks; if one breaks, only that site needs re-analysis (the failure message names it).

## 6. Verification gates (all must pass before any image is trusted)
1. `bento_xy_sites.py check` on the original image: 37 of 37.
2. `bento_verify_fx.py` (66 of 66 on 1.6.1, 67 of 67 on 1.6.8) and `bento_verify_process.py` (16 of 16 on both): the
   stock code behaves as documented in the emulator. Re-run today on both images.
3. New emulator tests to write for any change: the new count is accepted and one above it is ignored; the new class
   id yields a distinct instance; the new list text appears in the UI record (`test_xy_send.py` already reads the
   rows); a project value above the old maximum survives save and load.
4. The full build with `--expect-sha` (`6ec8d50fb4dd43241c50a15d38a6832bdcf54f3fb45b423f85a6b0f361de7bff` for the
   published 1.6.8 build) and the suites in `tools/validate_p30.py` (80 suites; three are too slow for a short
   time limit and need to be run in pieces).
5. Hardware only after all of the above, from a state you can restore (section 7).

## 7. Safety rules
- Never write the bootloader (`0x08000000..0x0803FFFF`) or `0x080E0000..0x080FFFFF`.
- Every patch is guarded by the hash of the original bytes and is reversible byte for byte.
- Free flash is used only where it is proven zero and not claimed by another hook.
- Keep the official 1.6.8 (or 1.6.1) files, an SD-card backup and project backups from before any experiment. A
  project saved with a new index and opened on stock firmware hands stock an index it never produces (U2).
- Emulator evidence is not hardware evidence.

## 8. What is still open (finite list; each has its own check)
| # | Question | How to close it |
|---|---|---|
| U1 | Which code reads the stored XY type values? **Mostly answered:** the XY view update is read (it clamps to the count tables and builds the page from the id pairs; see above); the M7 byte at object `+0x2C68` looks like timing/state in a different id space (inferred, not proven); the M4 helpers `0x0812EB68`, `0x08142D70`, `0x08105E0C`, `0x08134A70` callers are not determined | Read the remaining helpers and confirm the `+0x2C68` reading in the emulator |
| U2 | What does stock do with a stored index it never produces? **Static answer:** the XY view resets it to 0, the value text is bounds-checked, the M7 ignores it, and no crash path was found | Confirm in the emulator: set the stored value to 3 (LiveA) / 6 (LiveB) and exercise the page and the M7 |
| U3 | How much flash is left after Playground's own use, per bank? | `tools/port/free_space.py --build <built folder>` |
| U4 | Where does RAM for new effect instances come from? | Map free RAM in both cores' address ranges and the pool's neighbours |
| U5 | What does the step-count helper at `0x0814943E` (1.6.8) do? | Read its callers |
| U6 | How do Echo, Echo HPF and Echo 2 differ if they are one object type? | Compare their `process` paths in the emulator |
| U7 | ~~Does any code read a record's count field directly, bypassing the accessors?~~ **Closed (static):** no; see the facts above and `research/xy-fx-map.md` | none |
| U8 | Hardware behaviour | One experiment, from a restorable state, after gates 1 to 4 |
