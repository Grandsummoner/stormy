# SDK roadmap: from research map to a ready-to-use repo

**Status:** a plan with a gap analysis, written after the XY research ([SDK_MAP.md](SDK_MAP.md)). Nothing in the
"Missing" columns exists yet. Every "exists" entry was checked in this repo.

## Progress (v0.1.0)
Done and tested without firmware (22 tests, every safety rule mutation-checked): **A1** `stormy/patch.py`, **A2**
`stormy/thumb.py` (`b.w`, `bl`, `movs`/`cmp` immediates; literal-load encoders not yet), **B1** `pyproject.toml` and the
`check` / `build` / `revert` commands, **B3** the CI workflow (written, not yet run on GitHub), the identity example
and **B4** in part (`docs/SDK_GUIDE.md`, `CHANGELOG.md`). Not started: A3, A4, A5, A6, B2 (real example), C1, C2.
Run against the real 1.6.1 and 1.6.8 originals: `check` identifies both and the identity build reproduces `bento1.bin`
byte for byte; mixed or modified files are refused.

## 1. What exists
| Area | Where | Notes |
|---|---|---|
| Staged build and 1.6.1 -> 1.6.8 translation | `tools/build_playground_168.py`, `build_g3.py`, `build_k16.py`, `tools/port/translate.py`, `make_tree.py` | Reproduces the published hash (`--expect-sha`) |
| Patch engine | closure `put(a, b, why)` inside `eu4_work/integration/build_fx.py` (1,058 lines) | Records address, size, original bytes, replacement, reason; **region lists are hard-coded in that file** |
| Safety rails | `tools/ks_guard` (Thumb-2 branch guard), bootloader never written, `0x081E0000` assertion, `tools/port/free_space.py`, `hooksig.py`, `hook_features.json` | Per-feature groups (`BENTO_DISABLE`) already exist |
| Tests | 143 files in `eu4_work/integration`, `tools/run_arm_suite.py`, `tools/validate_p30.py` (80 suites), `tools/port/test_hooksig.py` (synthetic image, no firmware) | The synthetic-image test is the pattern to copy |
| Research layer | `tools/research/*`, `docs/SDK_MAP.md`, `docs/research/xy-sites.json` | XY effects only |
| User docs | `README`, `QUICKSTART` (install/restore), `USER_GUIDE`, `DEVELOPER_GUIDE`, `STATUS`, `PUBLISHING` | |

## 2. Missing, in order of how much each blocks a safe first SDK mod
| # | Gap | Why it matters | Deliverable | Verified by |
|---|---|---|---|---|
| A1 | **No reusable patch API.** Authoring a mod means editing a 1,000-line build script | The research recipes (R1/R2) need guarded, reversible, claim-checked writes | `stormy/patch.py`: a `Patch` is address + expected-bytes hash + new bytes + reason; refuses bootloader, `0x080E0000..0x080FFFFF`, overlaps and unproven-free flash; writes a revert log | Unit tests on synthetic images (no firmware) |
| A2 | **No Thumb helpers with range checks** (`b.w`, `bl`, literal loads) | Every cave is a `b.w` plus a few instructions | `stormy/thumb.py`, round-trip tested against capstone | Unit tests |
| A3 | **No site layer beyond XY.** `bento_xy_sites.py` is one-off | New features need the same anchor/hash/check discipline | Generalise to `stormy/sites` (anchors per feature, per version, JSON) | `check` passes on 1.6.1 and 1.6.8 |
| A4 | **No cave allocator tied to claims.** `free_space.py` reports, it does not allocate | Two mods must not take the same zero run | `stormy/caves.py` over the patch log, consuming `free_space` data | Overlap tests; the bank-1 cave of the XY send mod is a fixture |
| A5 | **The R1 primitives do not exist:** relocate a name list, change a count, extend a class table, patch the four count stores | They are the whole of "add an XY choice" | `stormy/xy.py` implementing R1 on top of A1-A4 | Emulator tests (closes open items U1, U2, U7) |
| A6 | **No gate runner.** The gates are a list in prose | A human forgets a gate | `stormy gates IMAGE...`: site check, emulator checks, build hash, selected suites, summary | A deliberately broken image fails |
| B1 | **No package or entry point** (no `pyproject.toml`, no `Makefile`); many scripts, env vars and long arguments | "Ready to use" means one command | `pyproject.toml`, `stormy` CLI (`check`, `build`, `gates`, `new-mod`, `revert`) | Fresh-checkout install test |
| B2 | **No example mod and no mod declaration format** | Authors need something to copy | `examples/xy-choice/`: manifest + patch list + test + revert | Builds and reverts byte for byte |
| B3 | **No CI** (`.github/` has only an issue template) | Regressions in the tools go unseen | `.github/workflows/ci.yml` running firmware-free tests only (firmware can never be in the repo) | CI green on a clean clone |
| B4 | **No SDK docs:** getting started, patch/cave API, flashing and recovery for SDK builds, version support policy, changelog | Without them the research is not usable by others | `docs/SDK_GUIDE.md`, `CHANGELOG.md`, support table (1.6.1, 1.6.8) | Doc walkthrough run by someone else |
| C1 | **New effect class (R2)**: no authoring path, RAM budget unknown (U4) | The second milestone of the XY work | Factory/release hooks, effect template, build with the toolchain the repo already uses for tests (`ziglang`) | Emulator tests + gates |
| C2 | **Hardware procedure** | The one thing emulators cannot give | One written, reversible experiment (restore files and backups ready) | Done by the owner, results recorded |

## 3. Proposed layout (a proposal, nothing moved yet)
```
stormy/            patch.py thumb.py caves.py sites/ xy.py cli.py      (new, firmware-free tests beside them)
examples/xy-choice/  manifest.json patches.py test_*.py README.md        (new)
tools/             existing scripts stay; wrappers call stormy/ over time
docs/              SDK_MAP.md SDK_ROADMAP.md SDK_GUIDE.md (new)  + existing
.github/workflows/ ci.yml                                                (new)
pyproject.toml CHANGELOG.md                                               (new)
```
The existing build is not rewritten: the new package sits beside it, and the old scripts keep working and keep
reproducing the published hash until each is deliberately switched over.

## 4. Milestones and exit criteria
- **M0 Foundation (no firmware needed):** A1, A2, A4 skeleton, B1 skeleton, B3. *Exit:* unit tests green in CI on a
  clean clone; the published build hash still reproduces.
- **M1 XY layer:** A3, A5, A6, B2. *Exit:* R1 applied and reverted byte for byte on 1.6.1 and 1.6.8 in the emulator;
  gates pass; open items U1, U2, U7 closed or turned into tests.
- **M2 Releasable SDK:** B4, C2 (the experiment itself is the owner's step). *Exit:* a newcomer follows `SDK_GUIDE.md`
  from a fresh clone to a verified image without asking questions.
- **M3 New effect class:** C1, U4. *Exit:* a new effect passes the same gates.

## 5. References and what not to do
- The shared "Playground Emulator" web page is a **browser rebuild of the Playground screens** (canvas, no audio, no
  firmware code). It has no licence statement, so nothing from it is vendored here. Useful only as a look at the XY
  page labels (for example Repeater: "Wet/Dry" and "Rpt Len"; Bitcrusher: "Rate Reduc" and "Bit Depth").
- Never commit firmware, disassembly or function bodies; hashes only (see `PUBLISHING.md`).
- Never change the published build by accident: every step above ends with `--expect-sha`.
