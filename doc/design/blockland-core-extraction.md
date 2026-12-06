# What blockland holds that belongs in a core, and how to move it without a regression

**Status, 2026-12-06:** items 1 to 5, 7 and 8 and 9 were done, 6 was refused (the game's collision is Minecraft's), 10 was left, and the program kit of A was cut to its pure helpers; what was measured and what changed is in `doc/handbook/history/blockland-core-pass.md`. The rest of this page is the scan as it stood before the moves.

Scan of `games/blockland/src` (about 38,000 lines: gen 16,300 of which 3,600 generated, app 9,550, render 5,070, assets 2,130, world 1,800, play 1,600,
chunk 1,190, block 780) against calx (`vendor/smalt/vendor/calx`), the engine (`src/`) and the two sibling programs
(`examples/rendering/lumen`, `dusk`). Method: file headers and the contracts they state, then a targeted read or a line
comparison where two things looked alike. **Verified** means measured or read in the code; **to verify** means the header
says it but the arithmetic was not compared. Nothing was changed by this scan.

## 1. The finding that matters most

blockland imports calx for vectors and trigonometry only (and `JavaRandom` in one file). calx already holds, tested and
SIMD-ready, most of what blockland wrote by hand. And three programs repeat each other.

| Verified | |
|---|---|
| `lumen` and `dusk` share most of their lines (`dusk` is a fork) | measure 270 of 414/723, options 227/452/961, headless 145/203/212, window 214/350/477, session 306/493/679, selftest 389/556/917, lightvol 226/376/549, frame 391/641/1171, worker 186/382/779 (lines in common / lumen / dusk) |
| blockland has its own version of the same scaffolding | `mc_options`, `mc_headless`, `mc_golden`, `mc_flicker`, `mc_prof`, `mc_walk`, `mc_memory`, `mc_selftest`, `mc_frame`, `mc_worker`, `render_bake` (lightvol) |
| `McChunk` already stores blocks in the engine's `PalettedPool` | nothing to extract there |

## 2. Candidates, by what already exists (calx or engine)

| # | In blockland | Lines | Already there | Move | Gate |
|---|---|---|---|---|---|
| 1 | `gen_lists` (`GenInts`, `GenFloats`) | 107 | `Vec<i32>`, `Vec<f64>` (numbers only; the string ban does not apply) | replace | gen tests |
| 2 | `mc_hot_cache` (LRU of expanded sections) | 119 | calx `SlotCache` (`find/get/insert/remove`, MRU/LRU slot) | build the pool on it, keep pins and versions | `stv_memory`, bake tests |
| 3 | `gen_random` (`GenXoro` step, `GenLegacy`) | 246 | calx `Xoroshiro128pp` (same ++ algorithm), `JavaRandom` | keep Mojang's seeding (`GenSeed`, forks, positional factory); run the generator step on calx | the real-class vectors of `gen_random` and `gen_noise` |
| 4 | `noise_perlin` (`NoisePerlin`, `NormalNoise`) | 405 | calx `Noise64`: `perlin3`, `octaves3Multi`, `octavesRow3`, `Permutation::fromJavaRandom` | the octave sum and the improved noise onto calx; keep `NormalNoise`, the legacy octave skipping and the order of operations in a thin Minecraft layer | **bit identity** against the 1,614 vectors; the arithmetic order is the contract, so calx must be shown equal first (a benchmark and a bit test over millions of points), or the move is refused |
| 5 | `play_target` (Amanatides-Woo in f64) and the leaf walk of `render_trace` | 224 + part of 1,051 | calx `VoxelRay64`/`32`: anchor-relative origin, zero components, ties (`TIE_LOW/HIGH/DIAGONAL`), `skipEmpty(radius)`; also `src/voxel/light/dda` | `play_target` first; in `render_trace` only the cell loop, and `skipEmpty` stands for the "radius of the largest empty cube" byte | `--golden` fingerprints (3 views and a turn), `--selftest`; the tie rule must be the one the pictures were made with |
| 6 | `play_player` collision (swept box against block boxes, axis order y, long, short; step up) | 596 | calx `Swept3d` (a box moving through boxes) | the sweep onto calx; the 20-tick constants and the sneak/step rules stay | `stv_play` |
| 7 | `gen_hash` (MD5, SHA-256) | 216 | not in calx | generic, move to `core` (or send to calx) with its published-digest tests | digests |
| 8 | `gen_json` (own JSON reader for exact doubles) | 546 | `data/json`, whose numbers now read through the correctly rounded text parser | one reader with an exact number path; prove the engine's number equals `gen_json`'s on every number of the exported data (the test `gen_json` already checks them against Python) before removing it | `gen_json` test over the exported data |
| 9 | `mc_blob` (flat container of typed arrays) | 150 | `data/serial` has NBT only | generic, move to `data/serial` | cache round trip |
| 10 | `climate_tree` (7-dimensional nearest box) | 390 | calx `KdTree` is 3-D, f32 | leave, or generalise in calx | biome tests |

Items 1 to 3 and 7 and 9 are mechanical. Items 4 to 6 and 8 carry the risk (bit order), and each has a measure to do first.

## 3. Candidates that are only in blockland, and generic

| # | Piece | Why it is generic | Where it goes |
|---|---|---|---|
| A | The program kit shared by `lumen`, `dusk` and blockland: command line, headless run, golden fingerprints, flicker and series measure, per-stage bench, memory report, self-test harness | the three copy it with other prefixes; the series method is the one the memory notes call the way to find flicker | `src/runtime`: a `ProgramKit` the three programs configure |
| B | The shell bake (sun and moon disc fans, sky hemisphere fan, bounce tint, `then`/`next` sun phases so a shadow moves only when the sun does) | `render_bake` and `lumen`'s `lightvol` do the same job; the phase blend is a general property | `render/pathlight`, generic over a small "what is solid, what is its albedo" read seam |
| C | The frame loop: tiles per worker, accumulation of successive frames, settle-after-stop | `mc_frame`, `lumen` and `dusk` `frame` do it | `render/pathlight` frame, with the program's `trace` as the seam |
| D | The streamed-world policy: nearest first, hysteresis, a budget per update | `src/voxel/world/streamer` has it; blockland has `mc_pipeline` and `mc_world` | to verify that the order rules are the same, then share |
| E | Section summaries and flat caches (`render_view`: "all air", "clear cube radius", per-section light) | the structure is generic to any voxel view | `src/voxel`, after 5 |

## 4. What must stay in blockland

The game's own format and rules: `feat_*`, `gen_aquifer`, `gen_carve`, `gen_surface*`, `feat_hashorder` (Java `HashSet`
order), `mc_registry` and the generated enums, `mc_model_files`, `mc_state_models`, `mc_import`, the chunk NBT, the
Minecraft light levels (`render_light`: brightest wins, 4 bits, which is not the engine's sum of inverse-square fields),
`play_edit`, the hotbar. `GenGraph`/`GenEval` (a flat typed-node DAG with memo stamps, 2-D and flat caches and corner
interpolation) is general in shape but built round the game's functions; extract only after items 3 to 5.

## 5. The "optimised like calx" part

What calx offers that the hot paths do not use yet: row-wise noise (`octavesRow3`: the corner grids of `GenEval.beginChunk`
are exactly rows), `Hash` X8 lanes for the face cache's hashing, `BitSet`/`popcount` for "section all air" flags,
`skipEmpty` for empty-space skipping, `srgbrows32`/`tonemap32` for the display, `prefixsum`. None was measured against
the present code; each needs a before/after on the stage it touches (`--bench`, `--prof`) and is kept only if it wins.

## 6. How to do it with no regression

- Gates that exist: `games/blockland/tests` (1,625 checks, 1,614 of them worldgen vectors from the real classes), `--golden`
  (exact fingerprints of three views and a turn), `--selftest`, `lumen --selftest`, `dusk --selftest` (three fingerprints),
  the engine's 78 `regress_*` checks.
- One piece per change; before it, record the gate's numbers; after it, they must be equal. A piece that cannot be equal
  to the last bit is refused, or, if the last bit moves for a reason that is the better arithmetic (as the ocean's FFT did),
  the pins are refreshed once, said so, and never silently.
- Order: 1, 2, 7, 9 (mechanical); 3; 5 (`play_target`); 6; 4 (after the bit test); 8; then A, then B and C.
- Layers: engine modules stay below the programs and never import a game; what moves out of blockland takes no Minecraft
  name with it, and what stays keeps the `mc_` prefix.
