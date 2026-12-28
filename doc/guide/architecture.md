# Architecture

Ludax is one crate organised in layers. A module imports from its own layer or below, never above.

| Layer | Directory | Responsibility |
|---|---|---|
| 1 | `src/core` | maths, the lane exponential, fields, memory, containers (packed and paletted ones, the pinned LRU pool), byte buffers and text, hashes (MD5, SHA-256), ids, time, log, jobs, profiler, process, test harness |
| 2 | `src/data` | whole-file reads and writes and folder listings (`io`), codecs (LZ4, inflate/deflate), sector region files and zip archives, images, audio, models and their importers (glTF, `.bbmodel`), serialisation (NBT, name tables, typed-array blobs), virtual file system and packs, asset database |
| 3 | `src/world` | sparse-set ECS, scenes and their transform hierarchy, spatial queries (box grid, neighbours, cell walk, ground height), cell partition and streaming, worlds made of cells (`cells`: chunks and their files, the dense grid, the streamed and edited world) and a small stock terrain to fill one |
| 4 | `src/sim` | `kinetic` physics, `fluid` water, animation, audio, navigation, particles, vehicles, missions, time of day and weather |
| 5 | `src/render` | scene extraction, command stream, render graph, everything about light (`light`), the environment (water, media), surfaces, the finished image, the CPU backend, the 2D interface |
| 6 | `src/runtime` | main loop, game modules, settings |

Above the library sit programs, each a package depending on `ludax` by path: `examples/engine/*` (one example per
engine area), `examples/water/*` (the fluid demos and their shared `fluidview` library), `examples/rendering/lumen`
(the lit valley), and `games/*`. `games/blockland` is the voxel-world game: a library (`src/lib.axle`: block
registry, chunk and world formats, worldgen, the renderer's view of a streamed world, the player) plus the program
(`src/main.axle`, `src/app`) and its own tests, tools and docs (`games/blockland/{tests,tools,doc}`). The engine
imports none of them. The path-lit picture shared by lumen, dusk and blockland is
built from layer 5: `render/light` (the sky, the shading core `lumenShadeCore`, light reuse, and `layers`: which light runs
when), `render/environment` (water, media), `render/surface` (textures, looks) and `render/image` (display, settings).

## Where a brick goes

- `sim/kinetic` and `sim/fluid` are to leave for a repository of their own. They import `core` and calx only, and no other folder of `src`
  imports them: keep it so.
- A file goes to the lowest layer its imports allow, in the folder named for what it *does*, not for its first user.
- There is no folder for a kind of game. A world of blocks is made of general bricks: cells and chunks in `world/cells`, their
  light in `render/light`, their triangles in `render/scene/cells`, their look in `render/surface/material`.
- Everything about light is under `render/light`, one folder a question: `sky` (what the sky sends), `brdf` (what a material answers),
  `shading` (one surface point), `flood`, `bake` and `cells` (light carried through a grid of cells), `reuse` (few samples for many pixels),
  `layers` (what runs when), and at its root the sources, units and closed forms they share. The water's caustics stay with the
  water, the shafts and the bloom with the display.
- A brick knows no content. `world/cells` never names a block: what an id means is a `CellKinds` table, how it takes light a
  `BlockLightTable`, and who fills a chunk is the program's generator (a `RangeKernel` over a `ChunkBatch`). `world/terrain` is one such
  content, ready made; the bricks do not import it, and `tests/src/voxworld_custom.axle` holds a world without it.
- Folders form no import cycle, at any depth; a folder that passes ten files is split along its import graph.
- The file prefixes `pathlight_*` and `lux_*` follow the type names (`Lumen*`, `Lux*`), as `Vox*` marks the types of the cell world; they are not
  folders.

The platform (windowing, GPU) is [smalt](https://github.com/Axle-lang/smalt); the editor, Ludax Studio, is built
on [zaffre](https://github.com/Axle-lang/zaffre) and lives outside the runtime.

What each module does, file by file, is in [the module pages](../modules/README.md), generated from the file headers.

## Design rules

1. **No fixed-size array as a value** (`T[N]`): the compiler we pin miscompiles it. Scalars, `malloc` buffers or
   our own containers instead.
2. **Data first.** Components are plain structs; systems are free functions over them.
3. **Generated code replaces reflection.** Axle has none: serialisation, the inspector and component
   registration are produced by a tool from the declarations.
4. **Determinism.** No wall clock in the simulation, no iteration order that depends on a hash or a thread,
   random numbers from an explicit `Pcg32`.
5. **Large worlds.** Positions are `f64`; rendering works camera-relative in `f32`.
6. **Rendering is data.** The scene is extracted into a command stream; a backend consumes it. The CPU reference
   backend is deterministic and is the oracle the GPU backend is tested against.
7. **One lighting library**, written once in GLSL and mirrored on the CPU, with numeric parity tests.
8. **Observable.** Per-pass CPU/GPU cost, the resources a pass used, and `LightExplain(pixel)`: which lights reach
   a pixel, with what contribution, and why a light was excluded.

## Lighting contract

Linear HDR throughout, tone-mapped once at the end. A white-furnace scene must return exactly its albedo.
Energy is conserved; light falloff, shadow mode (none / map / ray / baked) and include/exclude masks are explicit
per light. A CPU path tracer provides the reference every shortcut is compared with.

## Build and checks

```sh
tools/fmt.sh --check
cd tests && axle build -O 3 && ./target/tests
cd games/blockland/tests && axle build -O 3 && ./target/blockland_tests
```

Use `-O 3` (the default is several times slower) and pin the compiler version: Axle breaks between weekly
releases.
