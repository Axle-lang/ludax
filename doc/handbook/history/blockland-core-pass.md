# 5.3 What blockland handed to the core

A scan of `games/blockland` for what is not the game's own logic, and the moves that were made, each held to the same
gates: the 1,614 worldgen vectors from the real classes, the exact fingerprints of `--golden` (three views and a turn),
the programs' `--selftest`s, and the engine suites. A move was kept only when every gate stayed equal; the numbers
are in the table.

## Moved

| Was | Now | Gate and measure |
|---|---|---|
| `gen_lists` (`GenInts`, `GenFloats`) | `core/collections` `Vec` with `pushIndex` and `toArray` | worldgen vectors equal |
| `world/mc_hot_cache` | `core/collections` `LruSlots`: a bounded pool of equal arrays, pinned entries, a 4-integer key and a version | 22 new checks; pictures equal. calx's `SlotCache` was not used: it has no pinning and an `i64` key |
| `gen_hash` MD5 and SHA-256 | `core/hash` `Md5`, `Sha256` (any length); what stays is Guava's reading of the bytes | the published digests, a million `a` each, and the padding edges; worldgen vectors equal |
| `assets/mc_blob` | `data/serial` `ArrayBlob` | round trip, a truncated file, a lying count |
| `GenXoro` step | calx `Xoroshiro128pp` (the same algorithm; the game's seeding and its zero-state rule stay) | 200 million draws: same bits, 146 ms against 147 ms |
| `NoisePerlin.octave` without the terrain smear | calx `Noise64.perlin3At` | 4 million points: the same checksum to the last bit; 571 ms to 382 ms (-33 %) |
| `play_target` walk | calx `VoxelWalker64` with `TIE_HIGH` | see below |
| `gen_json` reader | the engine's `JsonDoc`; `GenJson` is the loaders' view of it | see below |
| `flicker` and `golden` helpers copied in lumen, dusk and blockland | `render/measure` `FrameStats` (change between pictures, grey of a change, FNV fingerprints) | the `--selftest` of each program pins fingerprints; expected values computed apart |
| the atlas machinery copied in lumen and dusk (`LumenAtlas`: mip chain, nearest and bilinear reads, level of detail, relief) | `render/texture` `TileAtlas`, any tile edge that is a power of two; the programs keep their procedural texels and the blocks that move with time; clamping is calx's `Addressing32.wrapClamp`. 190 lines fewer in the two programs | lumen and dusk `--selftest` pins (dusk's underwater picture included) unchanged; `--bench` trace 9.12 and 9.13 ms before, 9.33 and 8.94 after; 15 checks with hand-worked values |

### The two moves that are not bit for bit

- **`play_target`.** Over 30 million random rays the sequences of cells are identical. They differ only on rays that
  pass exactly through an edge or a corner of the lattice (a unit vector of small integers from a half-grid origin):
  the old walk added `tdx` each step and chose between equal boundaries by rounding, which is arbitrary there; calx
  recomputes each boundary from the origin and decides a tie exactly. The convention (`TIE_HIGH`: z, then y, then x)
  is the old code's.
- **`gen_json`.** Over the 976 worldgen files and their 12,161 numbers, 3 differ: the literal `-0.0` of
  `jaggedness.json`, which the old reader gave as `+0` and the engine gives as `-0`, as Java does. No file repeats a key
  (the old `field` took the first, the engine's takes the last). Loading all the files takes 60 to 70 ms either way.

## Refused

- **Player collision on calx `Swept3d`.** The game's collision is Minecraft's: the order of the axes (y, the longer
  horizontal, the other), its own epsilon, the half-block step and the sneak edge. `Swept3d` has another contact policy
  and another axis order; it would move the player by the last bits and change which wall is met first. It stays in
  `games/blockland`.
- **Climate tree.** A 7-dimensional nearest box on integers: calx's `KdTree` is 3-D and `f32`.

## Left, and why

- The render-side pieces (the shell bake, the frame loop with its tiles, the section summaries of `render_view`) and
  the streamed-world policy need a seam between a program's world and the shared code; the three programs do not share
  a world type, and the programs' pictures are pinned. They are design changes, not moves, and were not started.
- The program kit (command line, headless run, memory report) is the same text in lumen and dusk but each drives its
  own session type; only the pure helpers could be shared without a trait.
