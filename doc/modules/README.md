# Modules

What each part of the engine is for. One page per area of `src/`, each with its sub-areas and, for every file, what it does. Pages are generated from the file headers (`tools/gen_module_docs.py`).

The rules for where code goes are in [the architecture](../guide/architecture.md); how a mechanism works is in [the handbook](../handbook/README.md); to find the means for a need, read [the problems glossary](../handbook/README.md#problems-glossary).

| Layer | Area | Responsibility | Files |
|---|---|---|---|
| 1 | [`src/core`](core.md) | maths, SIMD lanes, noise and fields, memory, containers (packed and paletted ones, the pinned LRU pool), byte buffers and text, hashes (MD5, SHA-256), ids, random numbers, time, log, jobs, profiler, process, test harness | 54 |
| 2 | [`src/data`](data.md) | whole-file reads and writes and folder listings (`io`), codecs (LZ4, inflate/deflate), sector region files and zip archives, images, audio, models and their importers (glTF, `.bbmodel`), serialisation (NBT, name tables, typed-array blobs), virtual file system and packs, asset database | 41 |
| 3 | [`src/world`](world.md) | sparse-set ECS, scenes and their transform hierarchy, spatial queries (box grid, neighbours, cell walk, ground height), cell partition and streaming, worlds made of cells (`cells`: chunks and their files, the dense grid, the streamed and edited world) and a small stock terrain to fill one | 30 |
| 4 | [`src/sim`](sim.md) | `kinetic` physics, `fluid` water, animation, audio, navigation, particles, vehicles, missions, time of day and weather | 103 |
| 5 | [`src/render`](render.md) | scene extraction, command stream, render graph, everything about light (`light`), the environment (water, media), surfaces, the finished image, the CPU backend, the 2D interface | 103 |
| 6 | [`src/runtime`](runtime.md) | main loop, game modules, settings | 8 |
