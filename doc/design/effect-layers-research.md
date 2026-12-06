# Effect layers: research for a composable, budgeted system of view and surface effects (2026-11-24)

Status: superseded by `view-layers.md`, which was built (handbook 3.15 to 3.17). Kept for the prior art and the patents. The request: a **proven, modular, deeply composable** system of view and effect
layers. With it, rippling water, a Minecraft nether portal whose content wobbles like the water, heat haze and blur,
glowing surfaces, leaves waving in the wind and Minecraft-style particles should take minutes to add, by composing
pieces that already exist. It has to scale from simple to AAA under the CPU budget of chapter 1.3 (about 100 ns a pixel
on one thread, 60 fps, 1280 x 720).

Numbers marked **est.** are estimates for scalar code on the reference machine (Ryzen 9 9900X, one thread), to be
replaced by ludax's own measurements. Numbers marked **measured** come from ludax's handbook. Every other number gives
its source.

Read with: [3.12 Lux layers](../handbook/render/12-lux-layers.md) (the graph, fusion, keys, two-copy caches, the
governor), [3.14 The water surface](../handbook/render/14-water-surface.md) (FFT cascades, gust table, footprint),
[3.2 Visibility](../handbook/render/02-visibility.md) §3 (the closed set of cell kinds the ray walk dispatches on),
[3.7 Accumulation](../handbook/render/07-accumulation.md), [2.1 Hot-loop rules](../handbook/standards/01-hot-loop-rules.md).

---

## 0. Main findings

1. **Every engine that composes effects cheaply flattens the composition before the hot loop runs.** Unreal compiles
   material functions, layers and Substrate operator trees into one shader. When the tree goes over budget, Substrate
   merges slabs by *parameter blending*: 108 to 28 bytes a pixel in Epic's example. Niagara compiles each stage of a
   module stack into one script for its vector VM. Decima runs "all graphs as generated native code". Gears of War 4
   cooks dozens of layers into a few textures. None of them dispatch per layer per pixel.
2. **On a CPU without code generation, the proven substitute is batch interpretation.** Dispatch once per op per
   *tile*, never per pixel, over planar buffers. MonetDB/X100 measured this at 0.60 s against 0.22 s for hand-written
   C and 26.6 s for tuple-at-a-time interpretation. Lux already has the pieces: 64 x 16 tiles, planar `f32[]`, fused
   groups, and a scalar loop the compiler vectorises at 0.29 ns/px (measured). An op switch per tile costs about
   10 ns / 1024 px, which is 0.01 ns/px.
3. **Inside the ray walk, nothing can be batched.** There the effects must be a **closed set of modifiers keyed on
   the cell kind**, chosen once per hit, as `McRenderTable.kind` already does (cube, cut-out, glass, model, fluid).
   This is the place for wobbling portals and waving leaves.
4. **Almost every effect requested is one of three operations on one shared field.**
   - The field is noise, wind, ocean slope or a flow map.
   - The three operations are: offset a lookup (the UV of a texel, the direction of a ray, the screen coordinate of
     a re-read); scale a term (emission, alpha, normal); or move a particle.

   Build the fields once per frame as small tiling tables. Then the consumers cost a bilinear read each: 2-4 ns
   (est.). Ludax measured the switch from analytic noise to a table at 59 to 46 ns per ocean sample.
5. **Temporal stability decides where each effect goes in the frame, more than its cost does.**
   - Pure screen re-reads (heat haze, blur, distortion) go **after** accumulation, so they never touch history.
   - Particles go into an overlay with no history.
   - Animated surfaces (portal, leaves, water) keep a short, clipped history, reprojected with an analytic motion
     vector: the field evaluated at `t` and `t - dt`.

---

## 1. Composable material and effect systems

### 1.1 What the engines do

| System | Unit of composition | How it composes | What runs per pixel | Cost and limits | Source |
|---|---|---|---|---|---|
| Unreal material functions | a node subgraph with inputs and outputs | inlined into the material graph at compile time | one generated HLSL shader | one shader per material x permutation; a static switch doubles the permutations (4 switches = 16 shaders) | [UE permutations KB](https://forums.unrealengine.com/t/knowledge-base-understanding-shader-permutations/264928) |
| Unreal material layers (legacy) | a *layer* (a material function) and a *blend* (a mask function) | a stack, blended horizontally only | all layers evaluated, then lerped: cost grows linearly with the layer count | | [Substrate overview](https://dev.epicgames.com/documentation/en-us/unreal-engine/overview-of-substrate-materials-in-unreal-engine) |
| Unreal **Substrate** | the *slab* (matter: interface, medium, fuzz, SSS) and *operators*: Horizontal Blend, Vertical Layer, Add, Coverage Weight, Select | a tree: the front material is the root, BSDFs are the leaves, operators sit between them | up to N closures per pixel (a project setting), each lit separately: "two BSDFs take about twice as long to light as one" | default budget `r.Substrate.BytesPerPixel = 80`. Over budget, slabs merge by **parameter blending** into one slab with one lighting evaluation (4 slabs: 108 → 28 B/px). A classification pass after the base pass sends each tile to the right lighting path | [Substrate overview](https://dev.epicgames.com/documentation/en-us/unreal-engine/overview-of-substrate-materials-in-unreal-engine), [SIGGRAPH 2023 deck](https://advances.realtimerendering.com/s2023/2023%20Siggraph%20-%20Substrate.pdf) |
| Frostbite (2007) | graph-authored *surface shaders* | a high-level, platform-independent shading layer generates the permutations: lights, shadows, skinning, instancing | one compiled permutation | permutation explosion is managed by the back-end | [Andersson GDC 2007](https://www.ea.com/frostbite/news/frostbite-rendering-architecture-and-real-time-procedural-shading-texturing-techniques), [terrain shader splatting](https://www.ea.com/frostbite/news/terrain-rendering-in-frostbite-using-procedural-shader-splatting) |
| Frostbite PBR (2014) | layered materials kept "coherent" with the base BRDF | layering sits at the complex end of the material range | the base BRDF plus layer terms | | [Lagarde & de Rousiers 2014](https://blog.selfshadow.com/publications/s2014-shading-course/frostbite/s2014_pbs_frostbite_slides.pdf) |
| Gears of War 4 | a library material, stacked with blend modes and masks (Substance-style) | **cooked offline**: dozens of layers baked into the run-time textures | one ordinary material | the stated goal: reuse without the run-time cost of layering | [Penty & Wong, SIGGRAPH 2017](https://history.siggraph.org/wp-content/uploads/2022/09/2017-Talks-Penty_Gears-of-War-4-Creating-a-Layered-Material-System-for-60fps.pdf) |
| Call of Duty IW | physically layered BRDF (coat over base, geometric opacity for thin layers) | analytic layering in one shader | one evaluation with layer terms | | [Drobot, SIGGRAPH 2017](https://www.activision.com/cdn/research/s2017_pbs_multilayered_slides_final.pdf) |
| **Decima** | NodeGraph: animation, logic, audio, shaders, effects | one graph framework for everything | "all graphs run as generated native code" | | [Guerrilla Decima page](https://www.guerrilla-games.com/decima) |
| RAGE (GTA V) | the *timecycle*: per weather, a set of keyframes in the day, each a few hundred named scalars (fog, bloom, tone, sky, light). *Timecycle modifiers* are named partial overrides with a strength, attached to boxes, interiors and scripts | blend two weathers x two keyframes, then apply the active modifiers by strength | shaders read the blended constants: **zero cost per pixel for the composition** | a parameter-space layering, not a code-space one | community docs only: [timecycle editor](https://www.gta5-mods.com/tools/advanced-timecycle-editor); rendering: [Courrèges GTA V study](https://www.adriancourreges.com/blog/2015/11/02/gta-v-graphics-study/) |
| Godot visual shaders | a node graph; an Expression node holds raw shader code | converted to a text shader "behind the scene" | one compiled shader | not every shader feature is exposed | [Godot docs](https://docs.godotengine.org/en/stable/tutorials/shaders/visual_shaders.html) |
| Niagara | a *module* (an HLSL node graph) in a *stack* of groups: System / Emitter / Particle x Spawn / Update | modules read and write named attributes in namespaces (`Particle.Velocity`); the stack runs top to bottom | each group is translated to one script (`FNiagaraHlslTranslator`), run on the CPU vector VM or the GPU | an attribute is optional and paid only when some module writes it | [Niagara key concepts](https://dev.epicgames.com/documentation/en-us/unreal-engine/key-concepts-in-niagara-effects-for-unreal-engine), [VectorVM API](https://dev.epicgames.com/documentation/unreal-engine/API/Developer/ShaderFormatVectorVM) |
| Halide | the *algorithm* (pure stages) apart from the *schedule* (tile, fuse, vectorise, recompute or store) | the compiler builds one loop nest for the whole pipeline | fused stages over tiles | stencils need recompute-versus-store trade-offs | [Ragan-Kelley et al., PLDI 2013](https://people.csail.mit.edu/jrk/halide-pldi13.pdf) |

Two lessons hold across the table:

- **Two kinds of layering**:
  - *parameter layering*: blend the inputs, evaluate once. Examples: the RAGE timecycle, Substrate parameter
    blending, Gears' cooking.
  - *evaluation layering*: evaluate each layer, blend the outputs. Examples: Substrate closures, legacy material
    layers.

  The first costs O(1) per pixel whatever the depth of the stack. The second costs O(layers). Substrate does
  evaluation layering only up to a budget and falls back to parameter layering beyond it. Ludax should take that rule
  as it is.
- **Specialise by tile, not by pixel.** Substrate's classification pass and Split/Second's 4 x 4 tiles with a 7-bit
  class (one minimal lighting shader per class) both answer the same question: how to run a short program for most
  tiles and the long one only where it is needed. [Split/Second, GEG](https://www.mcvuk.com/development-news/tutorial-deferred-shading/)

### 1.2 Node graph or closed set of operations

| | Open node graph | Closed set of ops (enum + `match`) |
|---|---|---|
| Who adds a new effect | anyone, by wiring nodes | anyone, by *composing* existing ops; a new *op* needs a programmer |
| Hot-loop cost without code generation | one dispatch per node per pixel: an indirect call each, which kills vectorisation | one `match` per op per tile (batch interpretation); each op's body is a tight planar loop |
| With code generation (Unreal, Godot, Decima, Niagara) | fused into one kernel; registers and occupancy are the limit | n/a |
| Proof of correctness | hard: arbitrary graphs | each op is tested once; a program is a list, checked by the graph compiler (ordering, liveness, `readsAround`) |
| Determinism | depends on the nodes | guaranteed op by op (no libm, `Pcg32`, fixed order) |
| Ludax fit | Axle has no JIT; a trait object per node breaks E0605 and E0709 (`CLAUDE.md`) | `enum` + `match` is the house rule for a closed set; lux already fuses tiles |

**Why engines compile graphs into fused kernels.** Every intermediate a graph passes between nodes is a buffer
round-trip if the nodes run separately. Fused, it stays in a register. Halide formalises this: fusion trades locality
against recomputation, and the schedule chooses. Lux's `readsAround` rule makes the same cut. A group of screen layers
stays fused while no layer reads its neighbours' pixels.

**How to layer without per-layer virtual dispatch: four proven patterns.**

| Pattern | Dispatch | Where it is used | Ludax mapping |
|---|---|---|---|
| Compile time (generate or monomorphise) | none at run time | Unreal, Godot, Decima, Niagara GPU | Axle generics over a concrete stack type: possible, at a compile-time cost |
| **Batch interpretation** | one per op per batch (1 024 pixels, or 1 024 particles) | MonetDB/X100 vectors, Niagara VectorVM batches, Blender's multi-function fields | `LuxTiles`: a fused group runs `for op in program: match op.kind { ... loop over tile }` |
| Bake to parameters | none: the stack becomes constants or textures | RAGE timecycle, Gears cooking, Substrate parameter blending | blend `LuxView` constants per frame; bake noise and flow into tables |
| Tile classification | one per tile, to pick a specialised kernel | Substrate classification, Split/Second | a feature bitmask per tile (has water, has portal, has particles) skips ops that have nothing to do in the tile |

Batch interpretation has evidence behind it. MonetDB/X100 kept a Volcano-style interpreter but ran each operator on
cache-sized vectors of a column. On TPC-H Q1 it measured 0.60 s, against 0.22 s for hand-written C and 26.6 s for
MySQL's tuple-at-a-time interpreter, which spent under 10 % of its time on useful work.
[Boncz et al., CIDR 2005](https://cs.brown.edu/courses/cs227/archives/2008/Papers/ColumnStores/MonetDB.pdf).
Light ops (a lerp, a scale) see the largest relative overhead. A per-tile `match` on 1 024 pixels makes it negligible.

---

## 2. Procedural animation of surfaces, cheap on a CPU

### 2.1 Noise: costs

Measured by FastNoise2's authors on an Intel 7820X at 4.9 GHz, clang `/O2`, in millions of points a second
([FastNoise2 README](https://github.com/Auburn/FastNoise2)). The ns column is the reciprocal.

| Noise | 2D scalar (FastNoise Lite) | 2D AVX2 (FastNoise2) | 3D scalar | 3D AVX2 | Notes |
|---|---|---|---|---|---|
| Value | 114 M/s = **8.8 ns** | 776 M/s = 1.3 ns | 64 M/s = 15.6 ns | 494 M/s = 2.0 ns | 4 (2D) or 8 (3D) hashes, lerps; axis-aligned look |
| Gradient (Perlin) | 93 M/s = **10.8 ns** | 624 M/s = 1.6 ns | 48 M/s = 20.9 ns | 261 M/s = 3.8 ns | 2^d corners, dot products |
| Simplex / OpenSimplex2 | 71 M/s = **14.0 ns** | 466 M/s = 2.1 ns | 37 M/s = 27.2 ns | 268 M/s = 3.7 ns | d+1 corners; the gain shows from 3D up; analytic gradient is cheap |
| Cellular | 39 M/s = 25.5 ns | 194 M/s = 5.1 ns | 12.5 M/s = 80 ns | 52 M/s = 19 ns | for caustic or cell looks |
| **Bilinear table read**, 64² or 128² f32, in L1 or L2 | — | — | — | — | **2-4 ns est.** (4 loads, 3 lerps, a wrap by mask); ludax: 13 ns saved per ocean sample, **measured** |

Operation counts, from a terrain paper: Perlin 2D takes 6 additions and 7 multiplications; an efficient simplex 2D
takes 6 additions and 10 multiplications. In 2D the choice between them is about the look, not the cost
([arXiv 1610.03525](https://arxiv.org/pdf/1610.03525); [Gustavson, *Simplex noise demystified*](https://cgvr.cs.uni-bremen.de/teaching/cg_literatur/simplexnoise.pdf)).
An fBm of `o` octaves costs `o` times the base. Domain warping multiplies the evaluations (§2.2).

**Tables or analytic noise.**

| | Analytic per pixel | Baked tiling table |
|---|---|---|
| Cost per read | 9-27 ns scalar, times the octaves | 2-4 ns est., whatever the octaves baked in |
| Memory | 0 | 16 KB (64² f32), 64 KB (128²), 256 KB (64² x 16 time slices) |
| Animation | free: add `t` to a coordinate | scroll (free), two-table crossfade, a third axis for time, or two-phase flow (§2.3) |
| Repetition | none | the period of the table; hide it with incommensurate scales and turns (Dupuy & Bruneton, as `LuxOcean` does) or with hex-tiling blends ([Mikkelsen 2022](https://jcgt.org/published/0011/03/05/paper.pdf)) |
| Determinism | yes, with ludax hashes | yes, baked once from the same hashes |
| Seamless tiling | n/a | ludax already bakes seamless tables (the corner blend of `luxoGustTable`); tiling simplex: [Gustavson & McEwan, JCGT 2022](https://jcgt.org/published/0011/01/02/paper-lowres.pdf) |

### 2.2 Domain warping, flow noise, curl noise

| Technique | Formula | Evaluations | Cost with tables (est.) | Look | Source |
|---|---|---|---|---|---|
| Domain warp, one level | `f(p + A · (n1(p), n2(p)))` | 3 | 6-12 ns | marbled, flowing | [Quilez, *warp*](https://iquilezles.org/articles/warp/) |
| Domain warp, two levels | `q = (fbm(p), fbm(p+c1))`, `r = (fbm(p+4q+c2), fbm(p+4q+c3))`, `f(p + 4r)` | 5 fBm | 10-20 ns | smoke, nebula, the portal "swirl" | Quilez, same |
| Time in the warp | put `t` into one of the offsets (`c2 = c2 + 0.15 t`) | — | — | the pattern flows instead of scrolling | Quilez, same |
| Flow noise | rotate the gradient vectors of the lattice by `θ(t)`, and advect the small scales by the large scales | 1 per octave + advection | analytic only (rotated gradients cannot be pre-baked in one table) | swirling, billowing; rotation alone only "rolls" | [Perlin & Neyret 2001](https://evasion.inrialpes.fr/~Fabrice.Neyret/flownoise/index.gb.html), [tiling 3D flow noise, JCGT 2022](https://jcgt.org/published/0011/01/02/paper-lowres.pdf) |
| Curl noise 2D | `v = (∂ψ/∂y, -∂ψ/∂x)` of one potential `ψ` | 1 read of a 2-channel table holding `∇ψ` | **3 ns** | divergence-free swirl: particles that orbit without bunching | [Bridson et al. 2007](https://www.dneg.com/wp-content/uploads/2022/11/2007.pdf) |
| Curl noise 3D | `v = ∇ x (ψ1, ψ2, ψ3)` | 3 potentials with gradients | 3 reads of 3D tables, 10-15 ns | 3D swirl; ramping `ψ` to 0 near a solid keeps the flow out of it | Bridson et al., same |

### 2.3 UV distortion: "refraction" through a wobbling field

They are one mechanism: **read a source at a coordinate offset by a field**. Only the source, the field and the mask
change from one effect to the next.

| Effect | Source read | Offset field | Mask | Extra |
|---|---|---|---|---|
| Heat haze | the lit picture (screen) | scrolled noise, 2 octaves, signed | height above a hot surface, a distance fade near the camera | the colour is never changed, only re-read ([gamedev.net heat haze](https://gamedev.net/shaderlab/38-heat-haze-distortion/)) |
| Water refraction | the bed, or the picture under the water | the surface slope `2 · slope · min(depth, dmax)` | water pixels | ludax: `belowSurface` traces the refracted ray instead |
| Portal | the portal's own texture or a view through it | domain-warped noise + time | portal cells | the swirl is in the texture (§2.4), the wobble is the offset |
| Water flow (Valve) | a normal or colour map | an authored flow map `F(uv)`; two layers half a phase apart, `uv + F · frac(t + φ)`, crossfaded by a triangle wave | flowing water | noise added to the phase hides the pulsing ([Vlachos, SIGGRAPH 2010](https://www.slideshare.net/slideshow/siggraph-2010-water-flow-in-portal-2/4899875)) |
| Glass or droplets | the scene behind | a static or dripping offset map | the window | Nintendo's indirect texturing, US 8,972,230 (§5) |

Cost: 1 field read (2-4 ns) + 1 source re-read (1-2 ns for a screen buffer, nearest or bilinear). Applied over a
mask, so 0 ns/px where the mask is empty, once the tile is classified.

### 2.4 How Minecraft's nether portal works

**The vanilla texture** is procedural (Java Edition, `TexturePortalFX`). At start-up it bakes **32 frames of 16 x 16**,
seeded with 100, so the result is the same every run.
[Minecraft wiki, *Procedural animated texture generation / Nether portals*](https://wiki.ronlab.site/content/minecraftwiki_en_all_maxi_2025-11/Procedural_animated_texture_generation/Nether_portals)

```
for each frame t in [0, 1) and texel (x, y) mapped to [-1, 1]², wrapped by ±2 so it tiles:
  for spiral s in {0, 1}:          spiral 1 is centred half a texture away (top right)
    mag  = dx² + dy²               a squared distance
    dir  = atan2(dy, dx)
    a    = (t · 2π - mag · 10 + dir · 2) · (s · 2 - 1)      s · 2 - 1 turns the second spiral the other way
    n   += (sin(a) · 0.5 + 0.5) / (mag + 1) · 0.5
  n += rand(0, 0.1)                                         the shimmer
  r = n² · 200 + 55,  g = n⁴ · 255,  b = n · 100 + 155,  alpha = b
```

It is two counter-rotating log-like spirals, a palette curve and noise: a 32-frame flipbook that loops in time. In
ludax terms it is a baked field (32 x 256 texels = 8 K texels, 32 KB as RGBA8) read with `frame = floor(t · 32)`.

**Shader packs** add depth and glow on top of the texture. From the source of Complementary Reimagined:

- `netherPortal.glsl` takes **8 parallax samples** of the portal texture, stepping along the view direction
  (`0.4 / (-view.z · 8)` per step, dithered start). It sums them and squares the colour for contrast. The glow
  (*emission*) is the maximum red channel raised to the eighth power. The edge glow comes from neighbouring voxels.
  [source](https://raw.githubusercontent.com/ComplementaryDevelopment/ComplementaryReimagined/main/shaders/lib/materials/specificMaterials/translucents/netherPortal.glsl)
- `endPortalEffect.glsl` has 8 layers of planar projection. Each layer is turned slightly and scrolled at its own
  speed. It takes 32 texture reads with TAA (4 jittered repeats) and 64 without.
  [source](https://raw.githubusercontent.com/ComplementaryDevelopment/ComplementaryReimagined/main/shaders/lib/materials/specificMaterials/others/endPortalEffect.glsl)

The lesson for a CPU: with temporal accumulation, the packs cut their samples by the TAA factor and let history do the
rest. On a CPU, 8 parallax reads take about 20-30 ns est. per portal pixel. A portal covers a few percent of the
screen, so the cost averages under 1 ns/px.

**The "wobble like water" request** composes to one line: portal texel at `uv + A · warp(uv, t)`, where `warp` is the
one-level domain warp of §2.2, read from the same tiling table as the haze. The parallax of the packs is optional on
top.

---

## 3. Wind

### 3.1 Minecraft shader packs: displacement keyed by block id, time and position

OptiFine and Iris give the vertex shader the block id and the time:

- `mc_Entity.x`: the block id, assigned through `block.properties` (`block.<id>=<block1> <block2> ...`);
- `mc_midTexCoord`: the centre of the sprite in UV;
- `frameTimeCounter`: seconds, reset after 3600.

[OptiFine shaders.txt](https://raw.githubusercontent.com/sp614x/optifine/master/OptiFineDoc/doc/shaders.txt).

The packs move the vertex in world space. Complementary Reimagined (`wavingBlocks.glsl`) works as follows:

| Part | What it does |
|---|---|
| Time | `wind = frameTimeCounter · waveSpeed · WAVING_SPEED` |
| Shape (`GetRawWave`) | **sums of sines**, no noise texture. Magnitude `sin(wind · 0.0027 + x + y) · 0.04 + 0.04`, three slow sines `d0, d1, d2` as phase offsets, one sine per axis from `wind` + position |
| Rain | a second wave at another speed, mixed by `rainFactor`; the amplitude is raised in rain |
| Leaves | `pos *= (0.75, 0.375, 0.75)`, `wave *= (4, 3, 8)`; no wave under snow |
| Grounded foliage | only the **top vertices** move: `gl_MultiTexCoord0.t < mc_midTexCoord.t` (V above the sprite centre) or a world-height fraction test |
| Shelter | `wave *= clamp(skyLight - 0.87, 0, 0.1)`: no wind indoors |
| Dispatch | by material id: 10005 grounded foliage, 10021 upper foliage, 10009 leaves, 11009 vines (0.75), 10068 lava, 32000 water |

[source](https://raw.githubusercontent.com/ComplementaryDevelopment/ComplementaryReimagined/main/shaders/lib/materials/materialMethods/wavingBlocks.glsl).

The displacement is a function of **world position**, so the shared vertices of neighbouring blocks move together: a
continuous field, and no cracks. BSL and SEUS use the same scheme (block id, `frameTimeCounter`, sines). Their source
is not public on GitHub and was not checked.

### 3.2 Shipped games

| Game | Wind model | Consumers | Cost noted | Source |
|---|---|---|---|---|
| **Ghost of Tsushima** (GDC 2021, Rockenbeck) | one authored global vector (the weather sets it); its magnitude modulated over the map by time-varying Perlin noise, seen as gusts crossing the fields. The Guiding Wind is a vector from the hero to the goal. **Vorticles**: invisible sphere emitters (position, orientation, radius, direction) for vortices, gusts and blasts, appended to one global array that consumers loop over brute force ("hundreds" is fine). No fluid simulation: "volume over accuracy" | grass and foliage, particles (opt in, and add curl noise), gameplay (candles, wildlife) | "a small fraction of the PS4" | [Game Developer summary](https://gamedeveloper.com/design/using-vorticles-to-simulate-wind-in-i-ghost-of-tsushima-i-), [GDC Vault](https://gdcvault.com/play/1027350/Blowing-from-the-West-Simulating) |
| Ghost of Tsushima grass (GDC 2021, Wohllaib) | blades as curves; the wind is a scrolled 2D Perlin noise texture (per a secondary summary) | grass | | [GDC Vault](https://gdcvault.com/play/1027214/contactUs) |
| **Horizon Zero Dawn** (GDC 2018, Sanders) | a global wind force field + local force fields ("wind boxes") mostly for particles. Three scales of motion: whole bend, branches, leaves | vegetation, particles | | [GDC Vault](https://www.gdcvault.com/play/1025530), [transcript notes](https://wiki.kwonsh.duckdns.org/Between-Tech-and-Art--The-Vegetation-of-/Between-Tech-and-Art--The-Vegetation-of-.html) |
| **God of War** (GDC 2019) | a sparse 3D GPU fluid simulation of wind with *motors* (sources) and *receivers* | trees (no bones), ground vegetation, character interaction | | [Feeley, GDC Vault](https://gdcvault.com/play/1026036/Interactive-Wind-and-Vegetation-in), [Renard, GDC Vault](https://gdcvault.com/play/1025972/Wind-Simulation-in-God-of) |
| **Crysis** (GPU Gems 3 ch. 16) | a per-instance wind vector, summed on the CPU from the wind sources. *Main bending*: xy moved along the wind, scaled by the normalised height (`bf = (y·k + 1)², bf = bf² - bf`), length preserved. *Detail bending*: smoothed triangle waves with per-object, per-branch and per-vertex phases from vertex colours | all vegetation | a few ALU per vertex | [GPU Gems 3 ch. 16](https://developer.nvidia.com/gpugems/GPUGems3/gpugems3_ch16.html) |
| GPU Gems 3 ch. 6 | a 2D force field over the terrain + turbulence against synchronised motion | trees | | [GPU Gems 3 ch. 6](https://developer.nvidia.com/gpugems/GPUGems3/gpugems3_ch06.html) |

### 3.3 One shared wind field for foliage, particles, water and cloth

The shipped games share one pattern: **a cheap global field everyone samples, plus a short list of local sources
for those who opt in**. Nobody runs a fluid simulation at large scale except God of War, and it does so on the GPU.

Proposed for ludax, from parts that already exist:

```
W(x, z, t) = U · ŵ · gust(x - ŵ · 0.35 U t, z - ...)        the global wind: LuxWind + the gust table of LuxOcean
           + Σ_k vorticle_k(x, t)                            opt-in local sources (blast, campfire), brute force
           + c · curl(ψ)(x, t)                               opt-in swirl for particles only
```

- The **water** already reads `U`, `ŵ` and the gust table (handbook 3.14 §3.5).
- **Foliage** reads `W` at the cell, times a per-kind stiffness and phase. This is Crysis main bending, on cells
  instead of vertices (§3.4).
- **Particles** add `W` (and the curl term) to their acceleration. **Cloth**, if it ever exists, reads `W` at its
  nodes.

The cost is one bilinear read (2-4 ns est.) per consumer, plus `O(V)` per particle for `V` vorticles. The field is a
pure function of `(x, z, t, seed)`, so it is deterministic and fits a `LuxKey` (frame or step input).

### 3.4 Waving leaves in a voxel ray tracer, which has no vertices

What there is to work with: the walk dispatches on the cell kind (`cut-out`: hit if the texel's alpha `>= 128`, else
continue; handbook 3.2 §3). Shadow rays read foliage at the coarsest level. The face cache and the sparse light hold
the light.

The tricks, from cheapest to most faithful:

| # | Trick | What moves | Cost per leaf hit (est.) | Silhouette | Temporal | Prior art |
|---|---|---|---|---|---|---|
| L1 | **Shading-only rustle**: modulate the leaf texel's brightness and normal by `W` and a per-texel phase | light on the leaves | 2-4 ns (1 table read) | static | needs short history or none; the light flickers if the period is short | the "detail bending" phase idea, Crysis |
| L2 | **Texel slide**: in a leaf cell, read the alpha and colour at `(u, v) + s · W_face(cell, t)`, `|s · W| ≤ 1-2 texels` | the holes of the leaf texture, inside a fixed cube | 3-5 ns (1 wind read per cell, reused for the alpha test of the walk) | the inner pattern moves; the block outline stays | reprojectable: `Δuv = s (W(t) - W(t-dt))` | UV distortion of §2.3; Sega's moving grass layers, US 7,460,118 |
| L3 | **Per-cell rigid sway**: translate the cell's content by a small `d(cell, t)` (≤ 1/16 block) by testing the ray from `o - d` (inverse transform); where the shifted point leaves the cell, read the neighbour's texel (leaves tile, air reads as air) | the whole leaf block, a texel or so | 4-8 ns (one wind read per cell + a shifted texel lookup) | edges shift by one or two texels; neighbours differ little because `W` is smooth, so cracks stay under a tenth of a texel | reprojectable, motion vector `d(t) - d(t-dt)` | Barr 1986: intersect the undeformed object with the inversely deformed ray. Kurzion & Yagel 1995: *ray deflectors* deform anything ray-traceable |
| L4 | **Affine shear for plants** (grass, flowers, crosses): `x' = x + k(y) · W` with `k` linear in the height inside the cell. An affine map sends a ray to a ray, so intersect the inverse-sheared ray with the straight quads exactly | tops of plants, bottoms pinned (the `mc_midTexCoord` rule) | 5-10 ns (2 quads per cross) | exact | exact motion vectors | Barr 1986; the packs' top-vertex rule |
| L5 | **Bent ray march** in leaf cells: step 1/16 block, sample occupancy at `p - W(p, t)` | everything, continuously | 16 steps x 4 ns ≈ 60 ns per leaf cell crossed | exact for small `W` | yes | Kurzion & Yagel; hypertexture |
| L6 | **Moving dappled light**: under foliage, offset the shadow term's lookup by the canopy's `W`, or modulate it by a scrolled noise of the canopy's coarse shadow level | the shadow on the ground | 2 ns per lit sample (in the sparse light, not per pixel) | n/a | the baked shadow stays static; only a modulation moves | Ghost of Tsushima and most games fake the shadow of swaying grass as noise |

References: Barr, *Ray tracing deformed surfaces*, SIGGRAPH 1986, doi:10.1145/15886.15918
([record](https://history.siggraph.org/?p=116049)). Kurzion & Yagel, *Space deformation using ray deflectors*,
Rendering Techniques '95, doi:10.1007/978-3-7091-9430-0_3. Habel et al. 2007 animate *ray-traced* grass with a texture
that combines global wind and local turbulence
([paper](https://www.cg.tuwien.ac.at/research/publications/2007/Habel_2007_IAG/Habel_2007_IAG-Preprint.pdf)).

**Not found:** a published description of waving leaves in a pure voxel ray tracer. Hybrid Minecraft path tracers (SEUS
PTGI, Rethinking Voxels) rasterise the waving geometry for primary visibility and trace light against static voxels.
That is an inference from their structure, not from documentation.

**Recommended for ludax:** L2 + L4 as the default, L3 at high quality, L6 as a free extra.

- L2 changes one line of the cut-out test: the `(u, v)` of the entry point gets an offset.
- L4 only touches plant models.
- Both give exact analytic motion vectors.
- The face cache and the baked shadows stay valid, because the geometry they key on does not change.

---

## 4. Particles

### 4.1 Composability reference: Niagara's stack

| Group | When | Typical modules |
|---|---|---|
| System Spawn / Update | once / every frame, per system | shared values computed once and read by every emitter |
| Emitter Spawn / Update | once / every frame, per emitter, **on the CPU** | `Spawn Rate`, `Spawn Burst`, emitter state |
| Particle Spawn | once per new particle | `Initialize Particle` (first by convention), shape location, initial velocity |
| Particle Update | every frame, per particle | `Gravity Force`, `Drag`, `Curl Noise Force`, `Scale Color`, `Solve Forces and Velocity` (last) |
| Render | per renderer | sprite, mesh, ribbon, light |

The rules that make it composable:

1. A module reads and writes **named attributes**. It writes only its own namespace and reads the namespaces above.
2. An attribute exists only if some module needs it.
3. The stack runs **top to bottom**.
4. Each group compiles into one script that runs over batches of particles.
5. *Force* modules accumulate into `Physics.Force`, and one solver at the end integrates. That last module is what
   lets forces compose in any order.

[Niagara key concepts](https://dev.epicgames.com/documentation/en-us/unreal-engine/key-concepts-in-niagara-effects-for-unreal-engine),
[emitter update](https://dev.epicgames.com/documentation/en-us/unreal-engine/emitter-update-group-reference-for-niagara-effects-in-unreal-engine),
[particle update](https://dev.epicgames.com/documentation/en-us/unreal-engine/particle-update-group-reference-for-niagara-effects-in-unreal-engine).

### 4.2 CPU particle pools

| Choice | Rule | Why | Source |
|---|---|---|---|
| Layout | **SoA**: `px[], py[], pz[], vx[], ..., age[], life[], kind[]` as planar `f32[]` | the compiler vectorises planar loops (lux: 0.29 ns/px, **measured**); an attribute is added without touching the others | [Blender particle architecture](https://developer.blender.org/docs/features/nodes/proposals/particle_system_code_architecture/), [SoA vs hybrid benchmark](https://github.com/suVrik/particle_system_benchmark) (pure SoA about 10 % faster) |
| Death | swap-remove with the last element, in index order | O(1), and deterministic because the order is fixed | |
| Update | one planar pass per module, over the whole pool | batch interpretation (§1.2) | Niagara VectorVM |
| Emitters | spawn count from an accumulator `acc += rate · dt; n = floor(acc)`, positions from a `Pcg32` seeded by `(emitter id, frame)` | deterministic, independent of the thread count | `CLAUDE.md` determinism rules |
| Cost | update: 3-6 ns per particle per module chain, wind read included (est.); 4 000 particles ≈ 20 µs a frame | | |

Ludax already has a physics particle pool (`src/sim/fluid`, `FluidPool`, `FluidPopulation`) for water. Visual
particles need no neighbours or solver: they want a separate, lighter pool with the same SoA discipline.

### 4.3 The Minecraft particle look

| Feature | Vanilla behaviour | Source |
|---|---|---|
| Shape | camera-facing quads (`SpriteBillboardParticle`), sprite from an atlas; some kinds pick the frame by age (`setSpriteForAge`), others at random | [Yarn docs](https://maven.fabricmc.net/docs/yarn-1.21.4+build.5/net/minecraft/client/particle/SpriteBillboardParticle.html) |
| Texture | pixel art at low resolution (the classic sheet was a 16 x 16 grid of 8 x 8 sprites); nearest filter; mostly **cut-out alpha**, so no sorting | [console-edition notes](https://coah80.github.io/lce-docs/client/particles) (console codebase) |
| Block-break particles | a random sub-square of the block's own texture (a random UV offset) | same |
| Portal particles | spawned around the portal block with a random offset `(xd, yd, zd)`; position `start + offset · g(age/life)` with `g` going from 1 to 0 along an eased curve, plus a vertical drift that falls to 0, so the particle **converges on its spawn point along a curve** (it does not spiral); purple, `r = f·0.9, g = f·0.3, b = f` with `f ∈ [0.4, 1]`; brightens with age; life about 40-50 ticks | recalled from the decompiled client (`PortalParticle.tick`, fields `xStart/yStart/zStart`, [javadoc](https://nekoyue.github.io/ForgeJavaDocs-NG/javadoc/1.19.3/net/minecraft/client/particle/PortalParticle.html)); **check the exact curve against a sources jar** |
| Light | lit by the light level at the particle's position, or full bright for emissive kinds | |

### 4.4 Drawing particles in a CPU ray tracer

| Method | Algorithm | Cost | Gets | Misses |
|---|---|---|---|---|
| **P1. Splat after the primary trace** | project each live particle; for its screen rectangle (`s x s` px, `s ∝ size / t`), compare with the primary hit distance buffer, alpha-test the sprite texel, write colour. Bin by tile for threads | `O(N)` projection (~20 ns each) + `O(Σ coverage)` pixel tests (~1.5 ns each). 4 000 particles x 64 px = 256 K tests ≈ 0.4 ms on one thread ≈ **0.4 ns/px** averaged (est.) | exact occlusion by the world; cut-out sprites need no sorting; lit once per particle from the light grid at its centre | reflections, refraction, shadows cast by particles |
| P2. **In the ray walk** | bin particles into coarse cells (4 m) with a bit per cell, folded into the walk's empty-space skip; on a set bit, test the cell's list (ray–plane, ~5 ns each) | +1-2 ns per coarse cell for **every** ray, + candidates. At 30 coarse cells a ray: 30-60 ns/px. Too dear for primary rays | particles in mirrors, water and portals | — |
| P3. Hybrid | P1 for the primary picture; P2 only for mirror and refraction rays, only for large or emissive particles (portal, fire) | P1 + a few ns per water pixel | the portal particles reflected in the water | small particles in reflections |
| P4. Particles as light | emissive particles add a point light to the sparse light at its own resolution | `O(N · samples hit)` at the light stride | the purple glow of a portal on the ground | — |

The billboard-in-a-ray-tracer convention (NVIDIA's ray-traced splats): intersect the ray with the plane through the
particle centre facing the camera; a narrow bounding box can miss valid hits of anisotropic particles
([nvpro billboard ray tracing](https://nvpro-samples.github.io/vk_gaussian_splatting/deep-dives/billboard_ray_tracing/)).
For semi-transparent particles in a ray tracer: collect, sort per ray, composite
([3D Gaussian Ray Tracing](https://arxiv.org/pdf/2407.07090)). Minecraft's cut-out look avoids all of that.

**Recommended:** P1 as a post-accumulation overlay (§6), plus P4 for emissive kinds. P3 later, for the portal
reflected in the water.

---

## 5. Patents

Statuses are Google Patents' assumptions, not legal conclusions. This is not a freedom-to-operate review.

| Number | Holder | Priority | Status | One line | Relevance to ludax |
|---|---|---|---|---|---|
| US 8,972,230 | Nintendo | 2001-11-15 | expired 2022-12-29 | indirect texturing: one texture stores offsets that distort the lookup of a second (the scene), the distortion map may change over time (dripping) | the UV-distortion layer (§2.3); expired |
| US 5,325,480 | Hughes Training (now L3) | 1992-09-16 | expired | fluid effects by stamping small graphics into a tiled texture at wrapping offsets, instead of storing frames | scrolled tiling tables; expired |
| US 9,177,419 | Pixar | 2012-06-27 | check | advection of UV texture maps in fluid flows: two displacements per mesh point, advected over offset frame durations and blended | the two-phase flow-map idea (Vlachos 2010 is earlier public prior art); avoid copying the claims' mesh-advection form |
| US 7,460,118 | Sega | 2004-08-31 | expired (fee) | grass and fur as stacked semi-transparent layers, some layers moved in a direction at intervals to suggest motion | texel slide and shell offsets for foliage (L2) |
| US 8,684,845 | Nintendo | 2006-05-02 | check | wind *objects* generated in the virtual space by player input; moving objects (windmills) react on collision | prior art for vorticles; ludax's opt-in sources are fields, not colliding objects |
| US 7,441,206 | Medical Simulation Corp (now Mentice) | 2004-06-14 | expired 2026-07-12 | a 3D visual-effect editor: a node hierarchy (base, emitter, display) with modifiers over time, live preview | the emitter/module stack (§4.1) |
| US 7,808,501 | Luxology (now The Foundry) | 2005-08-01 | active (reinstated), est. to 2028 | shading data kept in a *sample vector* of packets; operations in sequence each touch only some packets, then one lighting pass | close to "layers write named attributes, one lighting evaluation at the end"; ludax's planar tile buffers are standard SoA, but do not claim a packetised sample vector |
| US 11,704,860 (family: 11,830,123; 11,853,764; 11,875,444; 11,908,064; 12,159,344) | NVIDIA | 2021-05-14 | active, to 2041 | a material graph compiled to **byte code** executed by the rendering engine's cores to shade ray hits, instead of many shader programs | close to an interpreted material graph; ludax's per-tile `match` over a closed op enum is the X100 (2005) pattern; keep it a fixed op set, not a compiled graph byte code |
| US 11,783,455 (family: 11,216,916; 11,232,544; 12,299,855) | NVIDIA | 2020-10-09 | active | history clamping for ray-traced denoising: a *fast* history with a much higher blend weight sets the clamping window of the full history | ludax's `lux_clip` uses the public neighbourhood clip (Karis 2014, Salvi 2016); do not add a fast-history clamp without review |
| US 11,823,321 (family: 11,508,113; 12,182,927) | NVIDIA | 2020-03-17 | active, to 2041 | recurrent-blur denoising: the blur shrinks as a pixel's history grows; after a rejection, fill with lower-resolution samples | near ludax's sparse light and history; check before a "coarser after rejection" rule |
| US 9,355,475 | Autodesk | 2015-02-27 | check | temporal reprojection of reflections through the reflected point's own motion vector, not the surface's | the water mirror's history (§6) |
| US 12,020,442 | Arm | 2019-06-25 | active, to 2039 | frame extrapolation from motion vectors of primitives rather than from image analysis | analytic motion vectors (§6) are older practice; note only |

Not found: a patent on block-id-keyed vertex waving (the Minecraft packs, public since around 2011) or on Niagara's
stack itself.

---

## 6. Temporal stability of animated content in an accumulating renderer

### 6.1 The problem

Ludax integrates over the pixel by accumulating jittered frames (handbook 3.7), up to 8-12 frames. Animated content
breaks the two assumptions of accumulation:

1. the shading of a point is constant (an animated texture is not);
2. the point is where the camera's motion vector says (a waving leaf is not).

Unreal's TSR and AMD's FSR say it plainly. Texture animation, scrolling UVs and particles "do not leave a footprint
in the depth buffer or include motion vectors". The application must flag them:

- a *reactive mask* lowers the history weight;
- a *transparency and composition mask* only weakens the locks and the clamp.

[FSR 3.1 upscaler](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-upscaler/).
Shadows and reflections also do not move with the surface's motion vector
([NVIDIA ATAA](https://research.nvidia.com/sites/default/files/pubs/2018-08_Adaptive-Temporal-Antialiasing/adaptive-temporal-antialiasing-preprint.pdf)).
Zeng et al. compute *separate* motion vectors per effect (shadows, glossy reflections)
([EG 2021](https://sites.cs.ucsb.edu/~lingqi/publications/paper_trmv.pdf)).

### 6.2 Motion vectors for animated content

| Content | Motion vector | Cost |
|---|---|---|
| Waving leaves (L2-L4) and plants | `p(t-dt) = p(t) - (d(t) - d(t-dt))`: evaluate the wind displacement at the previous time. The field is a pure function of `(x, t)`, so this is exact. Unreal does the same with "accurate velocities from vertex deformation", which evaluates WPO a second time with the previous frame's parameters (only time-driven changes are captured) | 1 more field read per leaf pixel, 2-4 ns |
| Scrolled or flowed texture | texture-space velocity `du/dt`, carried into screen space by the face's tangent frame. The history is read at the reprojected point, and the colour at `uv - Δuv` | 1 read |
| Flipbook (vanilla portal, 32 frames) | none exists: frame `k` is not a moved frame `k-1`. Treat as reactive | — |
| Water | the surface moves along its normal; the mirror image moves by the reflected point (Autodesk US 9,355,475's idea, also standard practice) | as today |
| Particles | per-particle velocity, but in an overlay they need none (§6.3) | 0 |

### 6.3 History rules per layer

| Layer | Position in the frame | History | Why |
|---|---|---|---|
| Static world | primary trace → accumulation | long (8-12), exact while still; YCoCg clip while moving (`lux_clip`) | as today |
| Glowing surfaces (steady emission) | in the shading | long | constant shading |
| Pulsing emission (portal glow, lava) | in the shading | long for the albedo; the emission term is added **after** accumulation from this frame's value, or with a reactive limit of 2-4 | the albedo is still anti-aliased, the pulse does not smear |
| Animated surface (portal swirl, flowing water) | in the shading | **short**: limit 2-4, or reprojected in texture space; the clip box catches the rest | FSR's reactive mask, as a per-pixel `limit` |
| Waving leaves | primary trace | normal limit, reprojected with the analytic motion vector of §6.2, clipped | exact vectors keep the leaf edges anti-aliased while they move |
| Water | as today | 3-16 frames by the unresolved share (handbook 3.14, history table) | |
| Heat haze, blur, screen distortion | **after accumulation** | none needed: it re-reads the accumulated picture | the source is stable, so the warp cannot ghost; it costs one field read + one re-read per masked pixel |
| Particles | **overlay after accumulation**, depth-tested against the primary hit distance | none; each frame is drawn exactly | crisp pixel-art sprites, no trails; jitter is unnecessary for cut-out sprites at 8 texels |
| Bloom and tone | display (handbook 3.8) | none | as today |

Reverse reprojection caching sets the general rule: cache what is expensive and slow-changing, refresh on a schedule,
and reject on mismatch
([Nehab et al. 2007](https://gfx.cs.princeton.edu/pubs/Nehab_2007_ARS/NehEtAl07.pdf)). Lux already expresses it:
`readsPrevious` marks history, `LuxKey` marks what invalidates it, and the step and blend of continuous inputs
(handbook 3.12 §3.2) avoid pops. An effect layer declares one more thing: **its history rule**, an enum `{ Long,
Short(n), Reprojected(field), None }`, from which the accumulation takes the per-pixel `limit`.

---

## 7. A sketch of how the pieces compose

This is not a design; it shows that the requested effects need nothing beyond the parts above.

**Fields** (built once per frame or per step, each a small table, keyed in `LuxKey`):

- `noise2(seed, scale)`: a tiling fBm table;
- `warp(seed)`: the domain-warp table of §2.2;
- `wind`: §3.3;
- `oceanSlope`: `LuxOcean`;
- `flow(map)`;
- `spiral32`: the vanilla portal frames.

**Ops** come in three closed sets, one per hook point.

| Hook | Runs | Ops (an `enum`) |
|---|---|---|
| Surface (at a hit, by cell kind or material id, once per hit) | in the walk and the shading | `UvOffset(field, amp)`, `NormalOffset(field, amp)`, `Emission(scale, field?)`, `AlphaFrom(field)`, `Flipbook(frames, rate)` |
| Ray (in the walk) | in the walk | `Deflect(field, amp)` (portal view, haze as true refraction), `RigidSway(field)` (L3), `Shear(field)` (L4) |
| Screen (a fused tile group, after accumulation) | per tile, batch-interpreted | `Reread(field, amp, mask)`, `Blur(radius, mask)`, `Overlay(particles)`, `Bloom`, `Tone` |

**Requested effects as compositions:**

| Effect | Composition | Expected cost (est.) |
|---|---|---|
| Water that ripples | `LuxOcean` (built) + a local ring-ripple table added to the slope for interactions | +2-4 ns per water pixel |
| Nether portal that wobbles | surface: `Flipbook(spiral32)` ∘ `UvOffset(warp, 1.5 texels)` + `Emission(×k)`; particles: portal emitter (§4.3) + P4 glow | 10-30 ns per portal pixel; < 1 ns/px averaged |
| Heat haze | screen: `Reread(noise2 scrolled, amp, mask = above hot cells)` | 4-6 ns per masked pixel; 0 elsewhere |
| Blur (depth of field, a menu) | screen: `Blur` separable in planar buffers, or the bloom pyramid's levels | 1-3 ns/px |
| Glowing surfaces | surface: `Emission` (LabPBR convention: specular alpha 0-254 linear, 255 none, [LabPBR](https://shaderlabs.org/wiki/LabPBR_Material_Standard)) + bloom (built) + the emissive cells in the sparse light | ~0 extra per pixel; the light is already sampled sparsely |
| Waving leaves | surface: `UvOffset(wind, ≤ 2 texels)` on cut-out leaves (L2); ray: `Shear(wind)` on plants (L4) | 3-10 ns per leaf or plant hit |
| Minecraft particles | pool + modules (spawn, wind force, drag, curl, colour over life) + `Overlay` (P1) | ~0.5 ns/px averaged at 4 000 particles |

---

## 8. What ludax should take

Ranked by value for the cost. Costs are est. unless marked measured, per affected pixel, with the averaged cost over the
frame in brackets.

| Rank | Technique | What it buys | Expected cost | Memory | Evidence |
|---|---|---|---|---|---|
| 1 | **Closed op sets per hook (surface, ray, screen), interpreted once per tile, on planar buffers**, in the existing lux fused groups; tile feature bits skip empty ops | composition without virtual dispatch; a new effect is a list of existing ops | dispatch ≈ 0.01 ns/px; op bodies vectorised (0.29 ns/px measured for a 3-op chain) | none new | MonetDB/X100, Niagara VectorVM, Substrate classification, lux fusion |
| 2 | **Fields as small tiling tables built once per frame** (noise fBm, domain warp, curl gradient, wind, flipbooks), read by bilinear lookup | every animated effect shares one cheap source; deterministic, keyed | 2-4 ns per read (measured gain: 59 → 46 ns per ocean sample) | 16-64 KB per field | ludax gust table; FastNoise2 numbers |
| 3 | **One shared wind field**: `LuxWind` + gust table + opt-in vorticles + opt-in curl, read by water, foliage, particles | leaves, particles and waves agree in direction and gusts | 2-4 ns per consumer read; `O(V)` per particle for vorticles | 0 new (the gust table exists) | Ghost of Tsushima, Horizon, Crysis |
| 4 | **Post-accumulation screen re-read** (`Reread`) for heat haze, portal-view wobble, underwater wobble | distortion with no ghosting and no history rules | 4-6 ns per masked pixel (< 0.5 ns/px) | 0 | heat-haze practice; the accumulation model of 3.7 |
| 5 | **Leaves by texel slide (L2) and plants by affine shear (L4)**; rigid per-cell sway (L3) at high quality | Minecraft-shader-pack waving with no vertices; face cache and baked shadows stay valid | 3-5 ns per leaf hit (L2), 5-10 ns per plant (L4), 4-8 ns (L3) [~1-2 ns/px in a forest] | 0 | Barr 1986, Kurzion & Yagel 1995, Complementary `wavingBlocks.glsl` |
| 6 | **Analytic motion vectors from the field at `t - dt`** + a per-layer history rule enum (`Long`, `Short(n)`, `Reprojected`, `None`) feeding the accumulation `limit` | moving content stays anti-aliased and does not smear; the rules are declared, not hand-coded | 1 extra field read per animated pixel | 0 | Unreal WPO velocities, FSR reactive mask, Zeng et al. 2021 |
| 7 | **SoA visual particle pool with a Niagara-style module stack** (spawn, force modules accumulating into one force, one solver last, colour or size over life), deterministic emitters from `Pcg32(emitter, frame)` | Minecraft particles in minutes; forces compose in any order | 3-6 ns per particle per frame; 4 000 particles ≈ 20 µs | ~40 B per particle; 4 000 = 160 KB | Niagara docs; SoA benchmarks |
| 8 | **Particles splatted as a depth-tested, cut-out overlay after accumulation** (P1), + emissive particles as point lights in the sparse light (P4) | crisp pixel-art particles, exact occlusion, no sorting, glow on the ground | ~0.4 ns/px at 4 000 particles of 64 px; P4 at the light stride | a sprite atlas, a few KB | Minecraft's cut-out sprites; ray-tracing billboard practice |
| 9 | **Portal = vanilla spiral flipbook (baked, 32 x 16²) ∘ domain-warp UV offset + emission**; optional 4-8-sample parallax at high quality | the exact Minecraft look, with the requested water-like wobble | 10-30 ns per portal pixel (< 1 ns/px) | 32 KB | `TexturePortalFX`, Complementary `netherPortal.glsl` |
| 10 | **Evaluation layering under a budget, parameter layering beyond it** (Substrate's rule) for surface stacks: at most `k` evaluated layers per hit; extra layers merged into the parameters of the last | an artist can stack freely; the cost per hit is bounded by construction | bounded: `k` x (one layer's cost) | 0 | Substrate parameter blending (108 → 28 B/px) |
| 11 | **Two-phase flow maps** (Vlachos) for rivers and lava, and flow-noise-like motion via a two-table crossfade | flowing surfaces without visible scrolling or pulsing | 2 reads, 4-8 ns per pixel | the flow map, 16-64 KB | Vlachos 2010; mind Pixar US 9,177,419's form |
| 12 | **Hybrid particles in reflections** (P3) for large or emissive kinds only | the portal's particles mirrored in the water | a few ns per water pixel | a coarse particle grid | billboard ray tracing |

**Order of work suggested by the ranking.** Ranks 1-2 are the frame of the whole system. Ranks 3-6 deliver waving
leaves, haze and stable history. Ranks 7-9 deliver the portal and the particles. Ranks 10-12 are the AAA rungs.

**Not found:** published CPU per-pixel costs for any of these effects, the exact vanilla portal-particle curve (check
against a sources jar), BSL and SEUS source, and any description of foliage animation in a pure voxel ray tracer.
