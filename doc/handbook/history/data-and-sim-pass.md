# 5.2 The data, simulation and tooling pass (December 2026)

A pass over the library with one rule: the same result with fewer computations and fewer reads, no target flags. Every
change below keeps the old output bit for bit, except the ocean (below), whose pinned hashes were refreshed once when the
transform moved to calx's FFT.

| Area | Change | Measured | Pinned by |
|---|---|---|---|
| Ocean | calx `Fft32` and `OceanRows32` sincos; wind gust terms hoisted out of the per-sample loop | ocean update about 146 µs | `regress_water` hashes (refreshed once for the FFT) |
| Adler-32 | i32 sums over blocks of 2048 bytes, one modulo per block | 1.6 to 0.18 ns/byte | data checksum checks |
| CRC-32, FNV-1a | calx slice-by-8 and `fnv1a64` | | data checksum checks |
| Heap | sifting by a hole instead of swaps; keys and serials in plain arrays | | heap and pathfinding checks |
| Broad phase | axis chosen by variance, the order of the step before mended by insertion, plane pre-test, counting sort of the pair keys | | `kinetic_broad` (brute-force pair test on six scenes) |
| Contacts | merge cursor over the previous step's manifolds instead of a binary search per point; one reserve per step | | kinetic checks |
| Sleeper | nothing allocated when no dynamic body is awake | | kinetic checks |
| Hydro | a face between two cells without water answers zero at once | | `regress_water` hashes |
| Scene | `update` visits the changed slots and their subtrees only | | `scene: after any mix of...` (random tree against the chain of locals) |
| Nav mesh | the A* memory is kept and only the touched portals are reset; no modulo in `contains` | | `a mesh that answers many queries...` |
| Neighbour grid | bucket of each agent kept between the two passes, no per-rebuild allocation | | steering checks |
| PNG encode | the five filters costed in one walk over the row, byte access on `u8[]` | 15.1 to 7.0 ms for a 512² picture | `png golden` (length and hash of seven files) |
| PNG decode | one loop per filter, direct 8-bit RGB(A) rows | 3.1 to 2.4 ms | `png golden` round trips |
| Deflate | fixed-code table, length and distance code tables, 64-bit bit accumulator, chain candidates rejected on the byte past the best | 1.9 to 1.7 ms (smooth) and 6.5 to 4.2 ms (noise) | `png golden`, deflate checks, 16 streams compared with the old encoder |
| JSON | plain decimals of up to 15 digits read as one integer over a power of ten (exact, so the same bits) | | `json: plain decimals read to the same bits` |
| VFS listing | merge sort in place of insertion sort | | vfs checks |
| Image | row copies for `crop`, `blit`, `flippedY`; `fill` and `same` on raw bytes | | `image: ... equals a pixel walk` |
| Region file | sector allocation starts at the first sector that can be free; growth by one copy | | region checks |
| Mesher | the shell is read one neighbouring chunk at a time: 27 store lookups, not about 1,700 | | the border checks of `voxworld_mesh` |
| Noise cells | the division of a block offset by the cell size done once per evaluator (tables) | | the 1,614 generator vectors |
| Texture, clip | no modulo for a texel inside its level or a polygon index below the count | | render checks |

## Two suites that were not running

`JsonSuite::run` and `RenderCpuLightSuite::run` had empty bodies since the Axle 0.24 syntax pass, so their checks (more
than 170 of them) never ran. They are wired again and pass. `tools/suites.sh` only proves a suite is called, not that its
`run` calls anything.

## Tried and not kept

- Phasors for the ocean: at most 10% of the update (sincos is 15 µs of 143) and they give up the random access to time
  that the pinned hashes and the replay rely on. The FFT is the cost.
- Swapping the two contact lists at the start of a step: Axle's ownership rules refuse to hand a field to a new owner
  while `self` still owns it (E0765), so the step is copied.
- Swapping two local arrays between passes of a merge sort double-frees; use one flag and two calls instead.

## Not done

Reuse of the BVH between frames, the rasteriser's row interval, sprite and post-process small items, per-vertex transform
once in `CpuTris`, `VoxTerrain` column reuse, and a flux storage layout for the hydro solver. Each changes pictures or
hashes that the render checks pin and none was measured to be the cost of a frame.
