# `src/render`

Layer 5. Scene extraction, command stream, render graph, everything about light (`light`), the environment (water, media), surfaces, the finished image, the CPU backend, the 2D interface.

103 files in 24 sub-areas. Generated from the file headers by `tools/gen_module_docs.py`: edit the header, not this page.

Read more: [the frame](../handbook/render/01-frame.md); [problems: classic rendering](../handbook/problems/render-classic.md); [problems: light and display](../handbook/problems/render-light.md).

## `src/render/cmd`

The render command stream: recording, its byte codec and per-pass costs.

Read more: [the rendering specification](../spec/rendering.md).

| File | What it does |
|---|---|
| `cmd_codec.axle` | a command stream as bytes, and back. |
| `cmd_costs.axle` | what each pass of a frame cost, filled in by the backend that ran it. |
| `cmd_stream.axle` | the render command stream: what to draw, as plain data in flat arrays. |

## `src/render/cpu`

The CPU backend: triangle setup, the tile rasteriser and shader, surface sampling, the BVH and shadow rays, and the pixel explainer. The reference a GPU backend is tested against.

Read more: [the rendering specification](../spec/rendering.md).

| File | What it does |
|---|---|
| `cpu_bvh.axle` | a bounding-volume hierarchy over triangles, for the shadow rays of the CPU backend. |
| `cpu_explain.axle` | why a pixel has its colour (design rule 8, doc/spec/lighting.md section 9), for the CPU backend. |
| `cpu_kernel.axle` | the tile rasteriser and shader: one tile of the picture per unit of parallel work. |
| `cpu_renderer.axle` | the CPU backend: executes a command stream and produces the picture. |
| `cpu_shadow.axle` | shadow rays against a triangle BVH, behind the lighting library's `LightShadowQuery`. |
| `cpu_surface.axle` | the surface at one pixel of a stored triangle: position, normals, material and texture reads. |
| `cpu_tris.axle` | triangle setup for the CPU rasteriser: transform, clip, snap to a sub-pixel grid, bin into tiles. |

## `src/render/environment/medium`

Light in a medium and at its boundary: Beer-Lambert, Snell, exact Fresnel, rough interfaces and the view from inside. Also the colours that show what the water's rendering computes.

Read more: [media and interfaces](../handbook/render/17-media-and-interfaces.md).

| File | What it does |
|---|---|
| `lux_immersion.axle` | the view from inside a medium bounded by a free surface: an eye under water, in a lava lake, in a fog bank with a top. |
| `lux_interface.axle` | a rough boundary between two media seen from the lighter one: a lake from the air, ice, wet ground. |
| `lux_medium.axle` | what light does in a participating medium and at its boundary: Beer-Lambert, single scattering, Snell, Fresnel. |
| `lux_water_debug.axle` | colours that show what the water's rendering computes, instead of how it looks. |

## `src/render/environment/water`

The FFT ocean and its caustics.

Read more: [the water surface](../handbook/render/14-water-surface.md).

| File | What it does |
|---|---|
| `lux_caustic.axle` | the sun's light focused by the waves onto what lies under them, computed from the waves themselves. |
| `lux_fft.axle` | the fast Fourier transform of a square grid, for the ocean's waves. |
| `lux_ocean.axle` | a wind-driven water surface without a visible pattern: Tessendorf's spectral ocean in three cascades. |

## `src/render/graph`

The render graph: declaration, validation, culling, ordering, lifetimes and memory aliasing, and a report.

Read more: [the rendering specification](../spec/rendering.md).

| File | What it does |
|---|---|
| `graph_graph.axle` | the declaration side of the render graph: resources, passes, and who reads and writes what. |
| `graph_plan.axle` | compiling a render graph: validation, culling, ordering, lifetimes and memory aliasing. |
| `graph_report.axle` | a graph and its plan as text a person can read (design rule 8: observable). |
| `graph_types.axle` | the vocabulary of the render graph: resource kinds, formats, pass kinds, and the issues found. |

## `src/render/image/pixels`

Reading and writing float pictures, and measuring how two differ.

| File | What it does |
|---|---|
| `frame_stats.axle` | what the measuring modes of a renderer say about two pictures: how much one changed from the other, and a fingerprint of a whole picture. |
| `pathlight_pixels.axle` | reading and writing the interleaved float pictures the frame keeps. |

## `src/render/image/post`

From radiance to the display: bloom, exposure, tone, shafts and sprites drawn into the finished picture.

Read more: [sparse light](../handbook/render/04-sparse-light.md); [shading](../handbook/render/05-shading.md); [the sky](../handbook/render/06-sky.md); [accumulation](../handbook/render/07-accumulation.md); [display](../handbook/render/08-display.md); [the face cache](../handbook/render/11-face-cache.md); [view layers](../handbook/render/15-view-layers.md); [temporal super-resolution](../handbook/render/16-upscale.md).

| File | What it does |
|---|---|
| `lux_sprites.axle` | particles drawn into a finished picture as square pixel-art sprites, hidden behind nearer surfaces. |
| `pathlight_bloom.axle` | the bloom pyramid's arithmetic: halving a picture, blurring it, folding a level into the next. |
| `pathlight_post.axle` | from radiance to pixels: exposure, bloom, vignette, tone curve, sRGB, upscale, dither. |
| `pathlight_post_bloom.axle` | the order of the bloom's steps: which level is made from which, and where each is folded. |
| `pathlight_post_buffers.axle` | the arrays the display stage owns: the bloom levels, the exposure meter's logarithms, the display picture. |
| `pathlight_post_consts.axle` | the numbers of the display stage: exposure, sharpening, bloom, tone and dither. |
| `pathlight_post_meter.axle` | the exposure meter's sampling: which pixels it reads, their logarithms, and their sum. |
| `pathlight_post_pass.axle` | the parts of the display stage that run on the pool. |
| `pathlight_post_words.axle` | the arithmetic of the last step of the display: sharpening a channel, the word table, the dither and the pack. |
| `pathlight_shaft.axle` | the sun's light shafts as a screen-space scatter of the sky's silhouette. |

## `src/render/image/reuse`

The picture kept from frame to frame and cleaned: the spatial filter, the history clip and the temporal upscaler.

Read more: [sparse light](../handbook/render/04-sparse-light.md); [shading](../handbook/render/05-shading.md); [the sky](../handbook/render/06-sky.md); [accumulation](../handbook/render/07-accumulation.md); [display](../handbook/render/08-display.md); [the face cache](../handbook/render/11-face-cache.md); [temporal super-resolution](../handbook/render/16-upscale.md).

| File | What it does |
|---|---|
| `lux_clip.axle` | how far a pixel's history may be trusted: the colour box of its neighbourhood this frame. |
| `lux_upscale.axle` | temporal super-resolution: a picture computed small, rebuilt at the window's size from frame to frame. |
| `pathlight_filter.axle` | the edge-avoiding spatial filter, one pixel at a time. |

## `src/render/image/settings`

The knobs of the picture and the parts that can be switched off.

Read more: [sparse light](../handbook/render/04-sparse-light.md); [shading](../handbook/render/05-shading.md); [the sky](../handbook/render/06-sky.md); [accumulation](../handbook/render/07-accumulation.md); [display](../handbook/render/08-display.md); [the face cache](../handbook/render/11-face-cache.md).

| File | What it does |
|---|---|
| `pathlight_features.axle` | the parts of the picture a program may switch off, chosen by name. |
| `pathlight_settings.axle` | the knobs of the picture, and the random numbers a pixel draws. |

## `src/render/light`

The lighting library: units, sources, irradiance closed forms, SH9, the analytic sky, tone and sRGB, the shading of a light, and the explain path (doc/spec/lighting.md).

Read more: [the lighting contract](../spec/lighting.md); [the lighting mathematics](../spec/lighting-math.md); [shading](../handbook/render/05-shading.md).

| File | What it does |
|---|---|
| `lamp_spec.axle` | one lamp of a world as data: everything that makes it different from the lamp next to it. |
| `light_color.axle` | exposure, the tone curve and the sRGB transfer function (doc/spec/lighting-math.md §8). |
| `light_explain.axle` | why a pixel has its colour (doc/spec/lighting.md §9). |
| `light_irradiance.axle` | how much light a source puts on a surface point, exactly (doc/spec/lighting-math.md §2). |
| `light_math.axle` | the exp2, log2 and pow of the lighting, and the rules of the shading subset. |
| `light_sh.axle` | second-order spherical harmonics (SH9) of an environment, and irradiance from them. |
| `light_shade.axle` | shading one surface point: one light's contribution, the ambient term, and their separable sum. |
| `light_source.axle` | the kinds of light and the data of one light. |
| `light_units.axle` | the one place the scale of the scene is defined, and the exposure that leaves it. |

## `src/render/light/bake`

Light worked out ahead of time by casting rays through the cells: the fans, the tracer, the baker and the faces it writes to.

Read more: [visibility](../handbook/render/02-visibility.md); [baked shadows](../handbook/render/09-baked-shadows.md).

| File | What it does |
|---|---|
| `light_baker.axle` | the ray bakes: sun visibility, sky access and bounce tint, as jobs. |
| `light_surface.axle` | where the ray bakes keep their answers: only in the shell of cells next to blocks that stop light. |
| `ray_pattern.axle` | the fixed fans of rays the bakes cast: a disc for the sun, a hemisphere for the sky. |
| `ray_tracer.axle` | one ray through the grid: how much light survives it, and what colour it picked up. |

## `src/render/light/brdf`

The material and its response: GGX, the DFG table, visible-normal sampling and quadrature.

Read more: [the lighting contract](../spec/lighting.md); [the lighting mathematics](../spec/lighting-math.md); [shading](../handbook/render/05-shading.md).

| File | What it does |
|---|---|
| `light_brdf.axle` | GGX, Smith, Schlick, multiple scattering and diffuse (doc/spec/lighting-math.md §3), f32 with f64 twins. |
| `light_dfg.axle` | the directional albedo of the specular lobe, tabulated by quadrature (not Monte Carlo). |
| `light_material.axle` | a glTF metallic-roughness material and the surface point it is shaded at. |
| `light_quadrature.axle` | Gauss-Legendre nodes and weights, computed, never typed in. |
| `light_vndf.axle` | sampling the distribution of VISIBLE GGX normals (Heitz 2018, doc/spec/lighting-math.md §3). |

## `src/render/light/cells`

The light of a world of cells put together: what a cell or a corner receives, the lit window of a streamed world, and the stock blocks' table.

Read more: [problems: the cell world and its light](../handbook/problems/data-voxel.md).

| File | What it does |
|---|---|
| `cell_light.axle` | the light engine of one voxel grid, and the read seam over it. |
| `cell_sample.axle` | what a reader of the light gets back: one record, and the ambient-occlusion neighbour rule. |
| `light_bridge.axle` | the loaded window of the world, lit by the voxel light library. |
| `stock_light.axle` | how the stock blocks take light: the ready-made table for the stock terrain. |

## `src/render/light/flood`

Light that spreads from cell to cell: how blocks take light, the falloff, the queue, the exact incremental flood, and one value per cell to hold it.

Read more: [problems: the cell world and its light](../handbook/problems/data-voxel.md).

| File | What it does |
|---|---|
| `block_light.axle` | what the light engine needs to know about a block, and nothing else. |
| `light_curve.axle` | how block light fades with distance: the calibrated inverse-square table. |
| `light_flood.axle` | block light (red, green, blue at 8 bits and beyond) and sky light, edited incrementally. |
| `light_plane.axle` | one 32-bit value per voxel cell, laid out like the grid (slot * 4096 + local). |
| `light_queue.axle` | the work list of a flood: a FIFO of 64-bit entries that grows when it fills. |

## `src/render/light/layers`

The framework of the layered light: layers, keys, the layer graph, two-copy caches, the scheduler, the resolution governor, tiles and the frame's view.

Read more: [the layers of light](../handbook/render/12-lux-layers.md).

| File | What it does |
|---|---|
| `lux_budget.axle` | what each layer of light costs, and the resolution that keeps a frame inside its time. |
| `lux_cache.axle` | a cache of light kept from frame to frame, read from one copy while the next is written into the other. |
| `lux_graph.axle` | the layers of light and the buffers between them: who depends on whom, what runs, what runs together. |
| `lux_key.axle` | what a cached light computation was made from, as plain integers a layer can compare. |
| `lux_layer.axle` | what a layer of light declares about itself: where it lives, how often it must be redone, at what cost. |
| `lux_scheduler.axle` | which layers of light run this frame, which slice of a long refresh each does, and when a cache becomes visible. |
| `lux_tiles.axle` | the picture cut into tiles, the unit a fused group of screen layers is run over. |
| `lux_view.axle` | the frozen inputs of one frame: what every light layer reads instead of live state. |

## `src/render/light/reuse`

Few light samples for many pixels: sparse light given back to every pixel, and the cache kept on the faces.

Read more: [sparse light](../handbook/render/04-sparse-light.md); [the face cache](../handbook/render/11-face-cache.md).

| File | What it does |
|---|---|
| `pathlight_facecache.axle` | the light of a surface kept where the surface is, not where the camera looks. |
| `pathlight_sparse.axle` | light sampled every few pixels and given back to every pixel. |

## `src/render/light/shading`

A surface point, the baked light at it, and what it sends back.

Read more: [sparse light](../handbook/render/04-sparse-light.md); [shading](../handbook/render/05-shading.md); [the sky](../handbook/render/06-sky.md); [accumulation](../handbook/render/07-accumulation.md); [display](../handbook/render/08-display.md); [the face cache](../handbook/render/11-face-cache.md).

| File | What it does |
|---|---|
| `pathlight_point.axle` | the shading inputs of one surface point: position, normals, albedo, roughness, emission. |
| `pathlight_sample.axle` | the baked light at a point, as the shader reads it. |
| `pathlight_shade.axle` | the light that arrives at a surface point and what the surface sends back. |

## `src/render/light/sky`

What the sky sends: the analytic model, and the sky of one moment (radiance map, clouds, sun, moon and stars).

Read more: [sparse light](../handbook/render/04-sparse-light.md); [shading](../handbook/render/05-shading.md); [the sky](../handbook/render/06-sky.md); [accumulation](../handbook/render/07-accumulation.md); [display](../handbook/render/08-display.md); [the face cache](../handbook/render/11-face-cache.md).

| File | What it does |
|---|---|
| `light_sky.axle` | an analytic clear sky by single scattering with exact optical depth (doc/spec/lighting-math.md §5). |
| `pathlight_celestial.axle` | what hangs in the sky: the sun's and the moon's discs and the stars. |
| `pathlight_cloud.axle` | the cloud deck: where it is, how much of it covers a point, and how it is lit. |
| `pathlight_sky.axle` | the sky of one moment: a radiance map, the sun and the moon as lights, the dome's SH9 and the stars. |
| `pathlight_skygrid.axle` | a latitude-longitude grid of sky radiance: the one picture the sky is looked up in. |

## `src/render/scene`

From the world to something renderable: the scene snapshot, extraction and ordering, camera, meshes, materials, lights and procedural shapes; and its recording into a command stream, pass by pass.

Read more: [the rendering specification](../spec/rendering.md).

| File | What it does |
|---|---|
| `pathlight_camera.axle` | a pinhole camera: a position, two angles and a field of view, turned into one ray per pixel. |
| `scene_assets.axle` | the meshes, materials and textures a frame refers to by number. |
| `scene_camera.axle` | the eye: perspective or orthographic, placed in f64, projected camera-relative in f32. |
| `scene_extract.axle` | from the world to a `RenderScene`: components in, culled and ordered instances out. |
| `scene_frame.axle` | the snapshot of a world that one frame is drawn from. |
| `scene_light.axle` | a light as a component: physical units, no position of its own. |
| `scene_material.axle` | a glTF metallic-roughness material as the renderer sees it. |
| `scene_mesh.axle` | triangles in the flat layout a GPU takes: parallel arrays of floats, an index list, and bounds. |
| `scene_record.axle` | a compiled graph and a scene become a command stream. |
| `scene_shapes.axle` | procedural meshes: box, uv-sphere, plane, cylinder. |

## `src/render/scene/cells`

The triangles of a chunk.

Read more: [the rendering specification](../spec/rendering.md).

| File | What it does |
|---|---|
| `voxel_mesh.axle` | the triangles of one chunk as plain arrays. |
| `voxel_mesher.axle` | turns the blocks of one chunk into a `VoxMesh`, looking across the borders into its neighbours. |

## `src/render/surface/look`

How a surface responds to fields (the look stack), and thin perforated surfaces.

Read more: [view layers](../handbook/render/15-view-layers.md); [media and interfaces](../handbook/render/17-media-and-interfaces.md).

| File | What it does |
|---|---|
| `lux_look.axle` | how a surface responds to fields: colour, glow, tilt, roughness, and how it bends what is seen through it. |
| `lux_thin.axle` | crossing a thin, perforated surface: a portal's sheet, a stained pane, a curtain of leaves, a grate. |

## `src/render/surface/material`

What each block looks like: colour, roughness, glow and what passes through.

| File | What it does |
|---|---|
| `material_table.axle` | what every block id looks like to a ray tracer, as flat arrays so a lookup is one load. |

## `src/render/surface/texture`

Textures in linear light with mip chains, and atlases of small tiles.

| File | What it does |
|---|---|
| `texture.axle` | an image prepared for sampling: linear light, a mip chain, filtered reads. |
| `tile_atlas.axle` | many small square tiles, each with its mip chain, read nearest or bilinear at a level of detail. |

## `src/render/ui`

The 2D interface: fonts, painting and pack-driven sprites.

| File | What it does |
|---|---|
| `ui_font.axle` | a font read from a glyph sheet: sixteen columns of equal cells, the glyph of code `c` at row c / 16, column c % 16. |
| `ui_paint.axle` | 2D drawing into a plain pixel array: fills, stretched and tiled pictures, nine-slice frames. |
| `ui_sprites.axle` | the pictures of an interface, read by name from a pack, each with the way it grows. |
