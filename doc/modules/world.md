# `src/world`

Layer 3. Sparse-set ECS, scenes and their transform hierarchy, spatial queries (box grid, neighbours, cell walk, ground height), cell partition and streaming, worlds made of cells (`cells`: chunks and their files, the dense grid, the streamed and edited world) and a small stock terrain to fill one.

30 files in 8 sub-areas. Generated from the file headers by `tools/gen_module_docs.py`: edit the header, not this page.

Read more: [problems: core, world, runtime](../handbook/problems/core-world-runtime.md).

## `src/world/cells/chunk`

Chunks of cells and what an id means: palette storage, the store, the edit journal, bytes and region files.

Read more: [problems: the cell world and its light](../handbook/problems/data-voxel.md).

| File | What it does |
|---|---|
| `cell_kinds.axle` | what a block id means to whoever looks at the cells: does it hide its neighbours, does a pointer stop at it. |
| `chunk.axle` | 16 x 16 x 16 blocks stored as a palette and packed indices. |
| `chunk_codec.axle` | one chunk as bytes, and back. |
| `chunk_region.axle` | many chunks in one file: a table of contents and one deflated payload per chunk. |
| `chunk_store.axle` | the chunks that are in memory, found by integer chunk coordinate. |
| `edit_journal.axle` | the log of block changes that the mesher and the light bridge consume. |

## `src/world/cells/grid`

The dense grid of cells that light works on, shapes made of a few boxes inside a cell, and what a ray found.

Read more: [small things](../handbook/render/18-shapes.md).

| File | What it does |
|---|---|
| `shape_bank.axle` | the small solid parts a cell may hold instead of filling it: a flower's stem and bloom, a torch's stick and flame, a button, a lever's base and handle, a fence post, a lantern on its chain. |
| `surface_hit.axle` | what a ray found in a voxel world. |
| `voxel_grid.axle` | a minimal chunked voxel grid: 16x16x16 chunks of block ids, found by chunk coordinate. |

## `src/world/cells/world`

The endless world: chunks made by a generator, edits kept over them, streaming around a focus, pointing at a cell, saving.

Read more: [problems: the cell world and its light](../handbook/problems/data-voxel.md).

| File | What it does |
|---|---|
| `cell_interact.axle` | pointing at a block, breaking it, placing one against it. |
| `cell_world.axle` | an endless world of cells: a sparse layer of edits over generated chunks, and the chunks in memory. |
| `chunk_loader.axle` | a batch of chunks to make, and the threads that make it. |
| `chunk_streamer.axle` | which chunks to hold, given where the player is. |
| `world_files.axle` | saving a world's edits to a file and reading them back. |

## `src/world/ecs`

Entities, sparse-set component stores and joins.

| File | What it does |
|---|---|
| `query.axle` | the entities that have several kinds of component at once. |
| `store.axle` | the components of one kind, packed. |
| `world.axle` | which entities exist. |

## `src/world/scene`

Scenes: names, the transform hierarchy, a JSON form and an inspector.

| File | What it does |
|---|---|
| `hierarchy.axle` | who is whose child. |
| `inspect.axle` | a scene as readable text: the tree, names, and where everything is. |
| `scene.axle` | entities with names, a parent/child tree and transforms. |
| `scene_json.axle` | a scene saved to JSON and loaded back. |

## `src/world/spatial`

Questions about space: boxes near a box, agents near a point, the cells a ray crosses, the height of the ground.

| File | What it does |
|---|---|
| `ground.axle` | the one question vehicles, props and missions ask of the ground: how high is it here? |
| `neighbor_grid.axle` | find the agents near a point without comparing every pair. |
| `spatial_grid.axle` | a uniform grid that answers "what is near this box". |
| `voxel_dda.axle` | walking a ray through the voxel cells it crosses, in order (Amanatides & Woo). |

## `src/world/streaming`

The world cut into cells, and the cells around a player kept alive as entities.

| File | What it does |
|---|---|
| `cell_streamer.axle` | keeps the cells around the player alive as entities, and only those. |
| `partition.axle` | the world cut into square cells, each with a list of things that live in it. |

## `src/world/terrain`

A small ready-made content for a cell world: a dozen blocks, a seeded terrain, and the world that joins them.

| File | What it does |
|---|---|
| `stock_blocks.axle` | a small ready-made set of blocks: what the stock terrain is made of. |
| `stock_terrain.axle` | the world generator: a seeded terrain that is a pure function of the cell. |
| `stock_world.axle` | a cell world whose chunks come from the stock terrain, ready to stream. |
