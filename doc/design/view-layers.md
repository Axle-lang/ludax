# View layers: fields, looks, media and bindings (design, 2026-11-24)

Status: built, as handbook 3.15 (fields, looks, particles), 3.16 (temporal super-resolution) and 3.17 (media, interfaces, immersion, thin surfaces); this document is the design it followed and differs from it where the handbook says so. Names in the text below that changed: `lux_water_optics` became `lux_medium` (`src/render/lux/medium`), `lux/water` became `lux/fluid`, `Sheet` became `Thin` (`LuxInterface::Thin`, `LuxLookBank.thin`). The wind is not built (see `particles-wind.md`). It answers the owner's request: one proven, modular, deeply nestable system for
everything that wobbles, glows, bends or blurs (water, a nether portal, waving leaves, heat haze, lava, particles that
follow the same motion). A new effect should be data written in ten to thirty lines, and a missing building block an
afternoon's work at most, never a new hand-written shading path.

Companion documents: `doc/design/effect-layers-research.md` (prior art and patents; superseded by this document)
and `doc/design/particles-wind.md` (particles and wind, partly built). This one defines the seams they plug into:
the wind is a **field**, and a particle emitter is a **binding hook**. Numbers marked *est.* are estimates for scalar
code on the reference machine (Ryzen 9 9900X, one thread). Numbers marked *measured* come from handbook 3.12 to 3.14.

---

## 1. The idea in one page

Every effect the owner listed is the same three questions asked at a ray hit:

1. **What varies, and how?** A function of space and time: noise, an FFT ocean, a flow, a gust. This is a **field**.
2. **How does this surface respond to it?** It tilts its normal, shifts its texels, glows, bends what is seen through
   it, keeps a shorter history. This is a **look**: a short, fixed-order stack of **ops**, each driven by a field.
3. **Which blocks have which response?** A table from block id to look, trace kind, medium and particle emitter. This
   is a **binding**. Minecraft shader packs work exactly this way: `block.properties` maps ids to material numbers,
   and the shader branches on the number. Ours is a table, not a branch.

Along a ray segment rather than at a surface, the same fields drive a **medium**: absorption, scattering, emission,
and bending (heat haze). When to compute what (bake a field into a table each frame, run a post pass) stays the job of
the existing **`LuxGraph`** layers.

Precedent for the evaluator: Blender Cycles' SVM (Shader Virtual Machine) compiles a node graph into flat bytecode
over a float stack and interprets it per shading point, on CPU and GPU, with no virtual call per node. Axle has no JIT
and no closures that capture objects, and the trait rules (E0605, E0709) forbid a tree of trait objects anyway. So
ludax uses the same design: **a closed `enum` of ops, compiled once into a flat tape of integers and floats, evaluated
per hit by one `match` loop over a register file in `f32[]`.** No allocation, no struct per op (F14), no dispatch through a trait.

| Concept | Type | Layer | One sentence |
|---|---|---|---|
| Field | `LuxField` (handle), `LuxFieldOp`, `LuxFieldTape` | 1 `src/core/field` | A function of a point, the time and a footprint, written as a DAG of ops. |
| Coordinates | `LuxSpace` | 1 | What a field is a function of: the face plane, the ground, the world, the screen. |
| Footprint | `LuxFootprint` (moved from `lux_ocean`) | 1 | The patch a pixel covers, which every op fades by. |
| Table | `LuxTablePool`, `LuxTable` | 1 | Baked, tileable, mip-mapped field values, one `f32[]` arena. |
| Wind | `LuxWindField` | 4 `src/sim/wind` | The world's wind as fields, read by physics, particles, leaves and the ocean. |
| Look | `LuxLook` (handle), `LuxLookOp`, `LuxLookBank` | 5 `src/render/lux/look` | How a surface responds: fixed stages of ops, compiled to one tape. |
| Surface result | `LuxSurface` | 5 | What a look made of a hit: normal, albedo, emission, roughness, bend, history cap. |
| Interface | `LuxInterface`, `LuxInterfacePlan` | 5 | What rays a surface spawns (mirror, refraction, see-through thin surface), planned by the library, traced by the program. |
| Medium | `LuxMedium`, `LuxMediumBank` | 5 `src/render/lux/volume` | What a segment of ray crosses: water, fog, hot air. |
| Temporal policy | `LuxTemporal`, `LuxTemporalMode` | 5 | How long the history may be, and whether neighbours may filter it. |
| Binding | `LuxBinding`, `LuxTrace` | 5, data | Block id to look, trace kind, medium, emitter. |
| Bundle | `LuxFx` | 5 | The fields, tables, looks, media and bindings of one world, handed to workers. |

---

## 2. Fields

### 2.1 Coordinates

```axle
/** What a field is a function of. Every hit face of a voxel world is axis-aligned, so a surface field needs two axes only. */
pub enum LuxSpace : i8 {
    /** The two world axes of the face struck, metres: continuous across a wall of cells in one plane (portal, lava fall). */
    Plane = 0,
    /** World x and z, metres: horizontal surfaces (water, lava pools), whatever the face. */
    Ground = 1,
    /** World x, y and z, metres: media, wind, particles. */
    World = 2,
    /** The picture, in heights of the picture: screen layers (the overlay when standing inside a portal). */
    Screen = 3,
}
```

`Plane` is the voxel version of triplanar mapping: a field in `World` restricted to a face is a 2D field of the face's
two tangent axes, so a 2D noise is enough for every surface. That halves the cost of the common case (a 2D value-noise
octave is 4 hashes, a 3D one is 8).

### 2.2 The ops

```axle
/** The operations a node of a field can be. Numbered for the tape; a new op is one value, one arm, one builder, one test. */
pub enum LuxFieldOp : i8 {
    /** A number. */
    Const = 0,
    /** One octave of value noise in [0, 1), with its gradient when a consumer needs it. */
    Value = 1,
    /** Octaves of value noise; octaves finer than the footprint are replaced by their mean (`lnFbm2Soft`'s rule). */
    Fbm = 2,
    /** A bilinear read of a baked table (trilinear across its mips when the footprint asks for it). */
    Table = 3,
    /** The domain multiplied by a frequency: the footprint is multiplied by it too. */
    Scale = 4,
    /** The domain moved by a velocity times the time; the offset is a per-frame constant, wrapped to the child's period. */
    Scroll = 5,
    /** The domain moved by `amount * (a, b)`, two other fields: domain warping (Quilez). */
    Warp = 6,
    /** The domain snapped to a grid of `cells` a unit: the 16-texel pixel-art look of Minecraft. */
    Pixelate = 7,
    /** a + b. */
    Add = 8,
    /** a * b. */
    Mul = 9,
    /** `lo + (hi - lo) * a`, clamped or not. */
    Remap = 10,
    /** A sway: `sin(2 pi (f t + phase))`, phase hashed per cell, read from a per-frame table of 64 phases (no sin per hit). */
    Sway = 11,
    /** The ocean's slopes (render only, section 6): an external source with its own anisotropic taps. */
    Ocean = 12,
}
```

A node holds its op, up to three children (handles to earlier nodes), its space, a few constants, and two numbers
computed once at build time: its **Lipschitz bound** (how fast it can change per unit of its domain) and its **variance
per octave** (what fading it out loses). A handle can only point to a node built before it, so **the graph is a DAG by
construction**: no cycle check is needed, ever.

```axle
/** A field: a handle into the `LuxFieldTape` that defines it. -1 is no field and reads as 0. */
pub struct LuxField {
    /** The node index in its tape. */
    pub id : i32 = -1;
}

/** The parameters of a noise node, written whole (a partial literal is unsafe, F9). */
pub struct LuxNoise {
    /** Cycles per unit of the domain. */
    pub freq : f32 = 1.0;
    /** Octaves, 1 to 8. */
    pub octaves : i32 = 1;
    /** Amplitude ratio between octaves. */
    pub gain : f32 = 0.5;
    /** The seed: the same seed, the same field, on every machine and thread. */
    pub seed : i32 = 0;
}
```

The builder is the tape itself; each method appends one node and returns its handle:

```axle
pub class LuxFieldTape {
    op       : Vec<i32>;   // LuxFieldOp code of node i
    childA   : Vec<i32>;   // first child, -1 when none
    childB   : Vec<i32>;
    childC   : Vec<i32>;
    space    : Vec<i32>;   // LuxSpace code
    konst    : Vec<f32>;   // LUXF_K floats per node: freq, gain, amount, velocity...
    lipschitz: Vec<f32>;   // bound of |grad| over the node's domain, at build time
    frame    : f32[];      // per-frame constants written by `prepare`: wrapped scroll offsets, the sway table

    /** A noise field of `n` over `space`. */
    pub fn fbm(mut self, space : LuxSpace, n : LuxNoise) : LuxField { ... }
    /** `f` read at a domain moving at (vx, vy, vz) units a second. */
    pub fn scroll(mut self, f : LuxField, vx : f32, vy : f32, vz : f32) : LuxField { ... }
    /** `f` read at its point moved by `amount * (byA, byB)`. */
    pub fn warp(mut self, f : LuxField, byA : LuxField, byB : LuxField, amount : f32) : LuxField { ... }
    /** `f` with its domain multiplied by `freq`. */
    pub fn scale(mut self, f : LuxField, freq : f32) : LuxField { ... }
    /** `f` snapped to `cells` cells a unit. */
    pub fn pixelate(mut self, f : LuxField, cells : f32) : LuxField { ... }
    /** a + b, a * b, lo + (hi - lo) a. */
    pub fn add(mut self, a : LuxField, b : LuxField) : LuxField { ... }
    pub fn mul(mut self, a : LuxField, b : LuxField) : LuxField { ... }
    pub fn remap(mut self, a : LuxField, lo : f32, hi : f32) : LuxField { ... }

    /** Writes the per-frame constants for animation time `seconds` (f64, wrapped per node: no precision lost after hours). */
    pub fn prepare(mut self, seconds : f64) : void { ... }
}
```

The tape lives in `src/core` and knows nothing of rendering: `prepare` takes seconds, not a `LuxView` (layer 5). The
render side calls `prepare(view.animSeconds)` once a frame; the simulation calls it with its own tick time.

**Time.** `Scroll` and `Sway` never compute `v * t` per hit. `prepare` computes the offset in f64 and wraps it by the
child's period (a table's size, or 2^16 for analytic noise, whose lattice hash is periodic there anyway), then stores it
as f32. Per hit the op adds a constant. This removes two problems at once: an f32 clock loses a millisecond of
precision after an hour, and the lane `floor` (magic-number rounding, `lux_simd`) only works below 2^22.

### 2.3 Footprint: the anti-aliasing every op inherits

The water's lesson (handbook 3.14 §3.6) is general: a detail finer than the pixel's footprint must be replaced by its
mean, and the variance it would have added must be reported, never aliased. Fields carry the footprint as two
registers beside the coordinates (`across`, `along`, in units of the field's own domain) and every domain op transforms
it:

| Op | Coordinates | Footprint |
|---|---|---|
| `Scale(f, k)` | `p k` | `fp k` |
| `Scroll` | `p + c` | unchanged |
| `Warp(f, a, b, s)` | `p + s (a, b)` | `fp (1 + s L)`, `L = max(L_a, L_b)` (Lipschitz bound of the warp, build time) |
| `Pixelate(f, c)` | `(floor(p c) + 1/2) / c` | `max(fp, 1 / c)` |
| `Fbm`, `Value` | read | octave `i` of wavelength `λ_i` kept with weight `w_i = 1 - smoothstep(1, 4, fp / λ_i)`, replaced by its mean otherwise |

*Why the warp rule is safe.* `|p'(x) - p'(y)| <= (1 + s L) |x - y|` for the warp map `p' = p + s g(p)` with `g`
`L`-Lipschitz, so a footprint of radius `r` maps into one of radius at most `(1 + s L) r`. Fading by the bound can blur
a little more than needed, never less: no aliasing. The bound is a number of the node, so it costs nothing per hit.

**What is lost.** Each faded octave adds `(1 - w_i^2) σ_i^2` to a `lost` register, exactly as `luxoAdd` does for the
ocean. When the field feeds a normal, the slope variance `(a_i k_i)^2 σ_g^2` is what is lost (`σ_g^2` is the mean square
gradient of unit value noise, a constant measured once in the tests). The look turns `lost` into roughness
(Bruneton, Neyret and Holzschuch 2010; Kaplanyan 2016: `α^2 += lost`), so a far noisy surface becomes a rough surface,
not a sparkling one.

**Anisotropy.** A generic op fades by `max(across, along / 4)` only when it is wrapped in an `Aniso` node of up to
four taps along the axis (the ocean's method, §3.6.2, made reusable). Otherwise it fades by `along`, the safe and
slightly blurrier choice. The look author chooses; the default is safe.

### 2.4 Gradients

A `Normal` or `Bend` op needs the gradient of its field. The compiler marks every node under such an op for
**gradient mode**: noise ops then write three registers (value, ∂/∂u, ∂/∂v) instead of one, and domain ops apply the
chain rule on the way back up:

```
Scale:  ∇(f(k p))          = k ∇f
Warp:   ∇(f(p + s g(p)))   = J^T ∇f,   J = I + s [∇g_a ; ∇g_b]     (the warp's children run in gradient mode too)
Add/Mul: sum rule, product rule
```

The analytic gradient of value noise costs about half an octave more (the fade derivative `6 t (1 - t)`); it is exact,
needs no extra evaluation, and is what finite differences at the footprint's scale would give for the resolved octaves.

### 2.5 The tape and the register file

A look's fields are compiled into a **tape**: a flat list of instructions in evaluation order, each `LUX_TAPE_INTS = 4`
integers (op, output register, two input registers) plus an offset into a float pool. Domain ops write new coordinate
registers before their children run; value ops write their result. A node reached twice under the same coordinates is
emitted once (the compiler memoises on `(node, coordinate registers)`), so a field shared by an emission and a normal
costs one evaluation.

```axle
/** A worker's scratch for evaluating tapes: registers, allocated once per worker, never per hit. */
pub class LuxRegisters {
    /** `LUX_REGISTERS` floats; 0 to 15 are the hit's inputs (point, footprint, normal axis, time). */
    pub f : f32[];
    constructor() { self.f = new f32[LUX_REGISTERS as i64]; }
}

/** Runs instructions `from` up to `to` of the compiled tape on `r`; reads the tape, writes only `r`. */
pub fn luxRunTape(t : LuxCompiled, from : i32, to : i32, mut r : LuxRegisters) : void {
    for (pc of from..to) {
        let at : i64 = (pc as i64) * LUX_TAPE_INTS;
        let out : i64 = t.code[at + 1] as i64;
        let a : i64 = t.code[at + 2] as i64;
        let k : i64 = t.code[at + 3] as i64;
        match LuxFieldOp::fromCode(t.code[at]) {
            LuxFieldOp::Fbm => { r.f[out] = luxfFbm(r, a, t.konst, k); },
            LuxFieldOp::Warp => { luxfWarp(r, out, a, t.konst, k); },
            LuxFieldOp::Table => { r.f[out] = luxfTable(t.tables, r, a, t.konst, k); },
            // one arm per op; none allocates, none builds a struct
            _ => { r.f[out] = t.konst[k]; },
        }
    }
}
```

`LUX_REGISTERS = 64`: 16 inputs, 48 working registers, 256 bytes a worker. The compiler refuses a look that needs more
(an issue, like `LuxGraph.compile`), which no realistic look does: the portal of §8 uses 19.

---

## 3. Looks

### 3.1 Ops and stages

```axle
/** What a look does with a field at a hit. Each op names a field and a few constants. */
pub enum LuxLookOp : i8 {
    /** The lookup point (texel, cut-out hole) moves by `amount * (a, b)` within the face: waving leaves, flowing lava. */
    Shift = 0,
    /** The albedo is multiplied by `ramp(field)`. */
    Albedo = 1,
    /** A hole where the field is below a threshold, decided at the footprint's scale (a filtered step, never a coin toss). */
    Cutout = 2,
    /** The normal tilts by `strength * grad(field)`; the slopes of every `Normal` op add. */
    Normal = 3,
    /** Roughness plus `strength * field`, plus the lost slope variance of every `Normal` op. */
    Rough = 4,
    /** Emission plus `ramp(field) * strength`, scene radiance. */
    Emit = 5,
    /** The direction of the spawned rays (seen through, reflected) bends by `strength * grad(field)`: portal, haze. */
    Bend = 6,
    /** The ocean's resolved normal and unresolved variance (native, §6). */
    Ocean = 7,
}

/** A colour ramp of three stops, scalar fields only (no `T[N]`). */
pub struct LuxRamp {
    pub at0 : f32 = 0.0;
    pub c0 : Vec3 = Vec3 { x: 0.0, y: 0.0, z: 0.0 };
    pub at1 : f32 = 0.5;
    pub c1 : Vec3 = Vec3 { x: 0.5, y: 0.5, z: 0.5 };
    pub at2 : f32 = 1.0;
    pub c2 : Vec3 = Vec3 { x: 1.0, y: 1.0, z: 1.0 };
    /** The whole ramp times this. */
    pub strength : f32 = 1.0;
}
```

A look's ops run in **fixed stages**, whatever order the author added them in. Within a stage, ops run in the order
they were added.

| Stage | Ops | Combines by | Why this order |
|---|---|---|---|
| 1 Domain | `Shift` | composed offsets | Everything after reads the shifted point. |
| 2 Material | atlas texel, `Albedo`, `Cutout` | products; a hole ends the look | The texel is what the shift moved. |
| 3 Shape | `Normal`, `Ocean` | **slopes add** | ∇ is linear: summing slopes is summing height fields, exact. |
| 4 Response | `Rough`, `Emit` | sums; lost variances add | Roughness needs every lost slope of stage 3. |
| 5 Interface | `Bend`, then the look's `LuxInterface` | bends add | The rays are planned last, from the final normal. |
| 6 Time | the look's `LuxTemporal` | most restrictive | §5.3. |

Fixed stages make stacking predictable (the author never orders ops), and where physics makes ops commute (slopes,
emission, independent variances), the fixed order makes the result independent of the order of declaration, bit for
bit, because each stage sums in a fixed order.

### 3.2 Interfaces: the look plans, the program traces

**A look tape never traces a ray.** That is the one rule that makes nesting safe: the water's mirror ray can hit lava,
whose look runs on the same register file, because the water's tape has finished and copied its result out before any
ray leaves. The tape produces a `LuxSurface`; the library turns it into a `LuxInterfacePlan`; the program traces what
the plan asks and calls the library to combine.

```axle
/** What rays a surface spawns. */
pub enum LuxInterface : i8 {
    /** None: shaded where it is. */
    None = 0,
    /** A traced mirror when smooth enough (the metals and mirrors of today). */
    Mirror = 1,
    /** Fresnel between a traced mirror and a refraction into a medium (water, ice). */
    Fresnel = 2,
    /** A thin sheet seen through: the ray continues, bent and tinted (portal, stained glass). */
    Thin = 1,
}

/** What a look made of a hit, once per hit (never per op, F14). */
pub struct LuxSurface {
    pub n : Vec3 = Vec3 { x: 0.0, y: 1.0, z: 0.0 };
    pub albedo : Vec3 = Vec3 { x: 1.0, y: 1.0, z: 1.0 };
    pub emit : Vec3 = Vec3 { x: 0.0, y: 0.0, z: 0.0 };
    pub rough : f32 = 1.0;
    /** The slope variance the footprint could not resolve, and its share of the total (water's `unresolved`). */
    pub lost : f32 = 0.0;
    pub unresolved : f32 = 0.0;
    /** The bend of the spawned rays, a small vector in the face's tangent axes. */
    pub bendU : f32 = 0.0;
    pub bendV : f32 = 0.0;
    /** True when a `Cutout` made a hole here: the walker passes on. */
    pub hole : bool = false;
    /** The most frames of history this pixel may keep, and whether neighbours may filter it. */
    pub cap : f32 = 1000000.0;
    pub unfiltered : bool = false;
}

/** The rays a surface asks for and how to combine them; computed by the library from the surface and the look. */
pub struct LuxInterfacePlan {
    pub fresnel : f32 = 0.0;
    pub mirror : bool = false;
    pub mirrorDir : Vec3 = Vec3 { x: 0.0, y: 1.0, z: 0.0 };
    pub through : bool = false;
    pub throughDir : Vec3 = Vec3 { x: 0.0, y: -1.0, z: 0.0 };
    /** The medium the through ray enters, -1 for air; and the sheet's tint for `Thin`. */
    pub medium : i32 = -1;
    pub tint : Vec3 = Vec3 { x: 1.0, y: 1.0, z: 1.0 };
    /** What the prefiltered sky replaces of a mirror ray that reached the sky (the water's sky-only blur). */
    pub skyBlur : f32 = 0.0;
    pub skyRough : f32 = 0.0;
}
```

The worker of any program (dusk, blockland, lumen) then reads like this, and the maths of Fresnel, Snell, the
reflection floor and the sky blur sit in the library once:

```axle
let bind : LuxBinding = env.fx.binding(hit.block);
if (bind.look < 0) {
    return self.surface(env, o, d, hit, depth, primary);          // unbound block: today's path, bit for bit
}
let surf : LuxSurface = env.fx.shade(bind.look, luxHitIn(hit, o, d, self.pixel, depth, env.time), self.regs);
let plan : LuxInterfacePlan = env.fx.plan(bind.look, surf, d, depth);
let mut mirror : Vec3 = Vec3::zero();
if (plan.mirror) {
    mirror = self.radiance(env, luxLift(p, surf.n), plan.mirrorDir, depth + 1, false);
    mirror = luxSkyBlend(mirror, self.missed, env.sky, plan);
}
let mut through : Vec3 = Vec3::zero();
if (plan.through) {
    through = self.through(env, p, plan, hit, depth);               // a medium segment, or the continuing ray of a sheet
}
self.cap = min(self.cap, surf.cap);
return luxCombine(plan, surf, mirror, through);
```

### 3.3 Nesting looks

- **Include.** `bank.include(look, base)` copies `base`'s ops into `look` at compile time: "water with rain rings" is
  the water plus one `Normal` op. Includes are flattened, so they cost exactly their ops.
- **Mix.** `bank.mix(look, a, b, mask)` compiles both looks into one tape with two output sets and a lerp of the
  stage 2 to 4 results by the mask field. Interfaces cannot be mixed (one set of rays per hit): the mix takes `a`'s
  interface where the mask is under one half, `b`'s otherwise, decided at the footprint's scale.
- **Through.** What a `Thin` or `Fresnel` surface shows behind it is simply the next hit, shaded by its own binding:
  a portal in front of water in front of lava nests three looks with no rule beyond depth limits (mirrors 2 to 3, as
  today).

---

## 4. Media

The underwater view, the water's Beer-Lambert and glow, fog, and heat haze are one thing: what a segment of ray adds
and removes. `LuxMedium` generalises `LuxWaterMedium`:

```axle
/** What a medium does to light along a ray; any field may be absent (-1). */
pub struct LuxMedium {
    pub absorb : Vec3 = Vec3 { x: 0.0, y: 0.0, z: 0.0 };
    pub scatter : Vec3 = Vec3 { x: 0.0, y: 0.0, z: 0.0 };
    /** The refractive index against air: 1.333 for water, 1 for hot air (whose bending is `bend`, not Snell). */
    pub index : f32 = 1.0;
    /** A density field multiplying absorb and scatter (patchy fog); -1 for a uniform medium. */
    pub density : i32 = -1;
    /** A field whose gradient bends rays, radians a metre per unit of gradient: heat haze. */
    pub bend : i32 = -1;
    pub bendStrength : f32 = 0.0;
    pub temporal : LuxTemporal = LuxTemporal { mode: LuxTemporalMode::Still, near: 0.0, far: 0.0 };
}
```

**Composition along a ray.** Segments `i = 1..n` in order of distance, with transmittances `T_i` and in-scattered
glows `G_i` (`luxWaterTransmit`, `luxWaterGlow` today):

```
L_eye = G_1 + T_1 (G_2 + T_2 (... (G_n + T_n L_behind)))
```

This is exact for piecewise homogeneous media (Beer-Lambert is multiplicative: `T(a + b) = T(a) T(b)`), so nesting
media (haze inside fog inside the sea) needs no rule beyond the order of the segments. Where two media overlap, their
`σ` add. The test of §9 checks that two segments of one medium give one segment of their summed length, to f32
rounding.

**Regions.** A medium is entered through bound blocks (water cells: the medium of the `Water` binding) or through
**boxes** derived from blocks: the heat above lava is a box of `height` cells over each lava pool, rebuilt by a World
layer when `LUX_IN_WORLD` changes and binned per screen tile each frame (a few dozen boxes: microseconds). A tile with
no box pays nothing.

**Bending (haze).** A primary ray in a tile with haze boxes is traced to the first box's entry `t_in`. If it hits
before, there is no haze. Otherwise its direction is bent at the entry by `strength * ∫ ∇h ds` over the segment inside
the box (the thin-lens approximation, two to four field samples along the chord), and the trace continues from the
entry. Bending at the entry, not at the eye, keeps everything in front of the hot air still: no screen-space leak, the
usual fault of post-process haze. Things far behind shimmer more, as they do in the real world.

---

## 5. Composition rules, stated once

### 5.1 Evaluation order

1. **Fields**: post-order over the DAG, children before parents, coordinates before values; shared subfields once.
2. **Looks**: the six stages of §3.1; the tape finishes before any ray is traced.
3. **Rays**: the program traces what the plan asks; each new hit runs its own look, recursively, depth-limited.
4. **Media**: segments composed front to back along each ray.
5. **Layers**: bakes (fields into tables), the trace, then screen layers (bloom, haze overlays, grade) in the order
   `LuxGraph` compiles from their reads and writes. A look that reads a baked table declares the read; the bake is
   then ordered before the shading by the graph, never by hand.

### 5.2 Footprint propagation

The worker computes one `LuxFootprint` per hit, for any face, generalising the water's (handbook 3.14 §3.6):

```
across = t * θ_px * (1 + depth)                 θ_px the angle of a pixel, depth the bounce count
cos v  = max(|d · n_g|, 0.08)                   view against the face's geometric normal
along  = across / cos v                         its axis: d projected onto the face plane
```

It enters the tape in metres; every domain op rescales it (table in §2.3). A ray spawned from a bent or mirrored
surface multiplies its footprint by `(1 + depth)`, as today, plus the bend's spread: `across' = across + t' * σ_bend`,
where `σ_bend` is the deviation of the bend over the footprint, the same Lipschitz bound times the footprint. **Every
op fades by the footprint it receives, so no composition of ops can alias**: the rule is local and needs no knowledge
of the rest of the look.

A corollary that makes looks cheap: **an op whose amplitude is below its footprint is skipped**. The compiler emits a
guard per op (`amplitude * scale < fp * 0.25`); a leaf shift of 1.5 texels on a canopy whose footprint is a block
costs one compare.

### 5.3 Temporal policy

```axle
/** How the history of a pixel may treat what a look or medium shows. */
pub enum LuxTemporalMode : i8 {
    /** Still: the frame's own limit (32). */
    Still = 0,
    /** From `near` frames where the footprint resolves the field to `far` where it does not: today's water (3 to 16). */
    ByUnresolved = 1,
    /** From the field's speed: the history may not smear more than one footprint (below). */
    BySpeed = 2,
    /** A fixed number of frames. */
    Fixed = 3,
    /** Never filtered across neighbours, the frame's limit otherwise (emitters, mirrors, metals today). */
    Unfiltered = 4,
}

pub struct LuxTemporal {
    pub mode : LuxTemporalMode = LuxTemporalMode::Still;
    pub near : f32 = 0.0;
    pub far : f32 = 0.0;
}
```

`BySpeed` derives the cap from the field: a pattern moving at `v` units a second changes a footprint `f` in `f / v`
seconds; a history of `N` frames at `F` frames a second smears `N v / F`, which must stay under `f`:

```
cap = clamp(F f / v, near, far)          v = the largest scroll speed under the look, times the warp bound
```

Near water (small `f`) gets few frames, far water (large `f`) many: the same shape as the water's hand-tuned
3-to-16 rule, now derived. Water keeps `ByUnresolved` to stay bit-identical through the migration.

**Composition.** A pixel's cap is the **minimum over every look and medium its ray tree met**; `unfiltered` is the
**or**. The water pixel that mirrors a lava fall must keep a short history, or the reflection of the flow smears: the
worker keeps `self.cap = min(self.cap, surf.cap)` through the recursion, reset per primary ray, and the frame's
`historyLimit` reads it (generalising `gDrawn`). One `min` per hit.

---

## 6. Water, re-expressed without regression

Water is the reference effect: it is the only one with measurements, golden pictures and history. It moves in last
among the first steps, and keeps its native ops where re-expressing them would change bits.

| Today (dusk `worker.axle`, `lux_ocean`, `lux_medium`) | In the new system | Bits |
|---|---|---|
| `LuxOcean.sampleFootprint` (3 cascades, gusts, 1 to 4 taps) | `LuxLookOp::Ocean`, native: calls `sampleFootprint` unchanged | identical |
| `waterSurface`: `normalize(-s_x, 1, -s_z)`, `unresolved`, `roughness = lost^(1/4)` | stage 3 of the `Ocean` op on the `+y` face only (`faces` mask of the op) | identical (same expressions, same order) |
| footprint of `water()` and `underwaterView` | `luxFootprintOf(hit, d, pixel, depth)` (§5.2), whose `+y` case is today's expression | identical |
| Schlick, `WATER_F0`, `waterReflect`'s floor (half the flat rise, at least 0.002) | `LuxInterface::Fresnel` in `luxPlan`: `F0`, `riseShare`, `riseMin` are the look's constants | identical |
| mirror at `depth < 3`; sky blur by `unresolved` only when the mirror reached the sky | `plan.mirror`, `plan.skyBlur`, `luxSkyBlend` | identical |
| `belowSurface`: Snell, bed ray (water passed as air), `luxWaterTransmit`, `luxWaterGlow`, `waterSource` | `plan.through` into medium `water`; `luxSegment` composes transmit and glow | identical |
| `underwaterView`: eye in water, Snell's window, total reflection, one bounce | the generic "eye inside a medium" path: the medium of the eye's cell, then the interface seen from below | identical |
| `gSid = WORKER_WATER`, `gDrawn = unresolved` | `surf.cap` from `ByUnresolved { near: 3, far: 16 }`; `WORKER_WATER` stays the surface id | identical |
| `LuxWind` in `lux_ocean` | moves to `src/sim/wind`; the ocean imports it; `LuxWindField.ocean()` gives it | identical |

Why "identical" is plausible and not wishful: each row moves an expression, it does not rewrite one. The risk is F2
(FMA contraction): moving code across function boundaries can change which `a * b + c` LLVM fuses, which flips low
bits. The gate is the one handbook 3.13 §1 already uses: `dusk --golden` fingerprints identical; if a step changes
them, it must show the same cells hit and publish its pixel differences ("visually identical", the owner's rule of
2026-11-23). Water keeps its 46 ns sample, its 0.26 ms update, and its measured 207 ns a water pixel; the new
dispatch adds about 4 ops times 1.5 ns, under 3 %.

Later, and optional: the ocean's three slope grids become three `LuxTable`s in the pool (the FFT, `LuxFft`, moves to
`src/core/math`), and a `Cascade` field op replays `luxoAdd`. Then the simulation can sample the same waves: boats
bob on the water you see. That step changes no picture and is not needed for anything above.

---

## 7. Cost model

### 7.1 Per op

| Op | ns per hit | Source |
|---|---|---|
| dispatch (load the instruction, `match`, 2-3 register moves) | 1-1.5 | est. |
| `Value`, one 2D octave | 4-5 | est. from the gust table: one bilinear read replaced a 3-octave fbm and saved 13 ns (measured) |
| `Value` 2D with gradient | 6-7 | est. |
| `Value` 3D octave (media, wind) | 9-10 | est. (8 corners) |
| `Fbm` of `n` octaves | `n` times the octave, minus faded octaves | est.; far surfaces cost less |
| `Table`, bilinear / trilinear across mips | 3 / 6 | est. (L1 or L2 hit) |
| `Scale`, `Scroll`, `Add`, `Mul`, `Remap`, `Pixelate` | 0.5-1 | est. |
| `Warp` | 2 + its two children | est. |
| `Sway` (per-frame phase table) | 2 | est. |
| `Ocean` | 46 a tap, 1 to 4 taps | measured |
| `Normal` (sum slopes, normalise once per look) | 4 | est.; today's wave normal 17 ns measured includes the sample |
| `Emit`, `Albedo` with a ramp | 2 | est. |
| binding lookup for an unbound block | 1 (one `i32` load) | est. |
| rays the plan asks: water mirror, bed, bed shading | 95, 28, 67 | measured (handbook 3.13 §5) |

The budget is about 100 ns a pixel. **The rays dominate, not the ops.** A look's field work should stay under about
30 ns a hit; anything above goes into a baked table (§7.3).

### 7.2 Compile once, run flat

`LuxLookBank.compile()` runs at start-up and when a look is edited (an epoch, folded into `LUX_IN_SETTINGS`). It:

1. flattens includes and mixes;
2. walks each look's fields top-down and emits one tape in stage order, memoising shared subfields;
3. marks gradient mode under `Normal` and `Bend`;
4. folds constants (a `Scale` of a `Scale` is one), computes Lipschitz bounds and octave variances;
5. emits the per-op footprint guards (§5.2);
6. assigns registers (a linear scan: a value's register is free after its last reader);
7. validates, refusing with an issue list: more than one interface, a `Plane` field in a medium, an unknown handle,
   more than 48 working registers, a bake read with no bake declared.

Per hit there is then one `LuxHitIn` built (point, footprint, face, time: once per hit), one tape run over
`LuxRegisters.f`, and one `LuxSurface` copied out. **Nothing is allocated; no struct is built or returned inside the
op loop** (F14: a six-field struct built per walk step cost 17 %). Ops read and write registers in place.

### 7.3 Analytic or baked: the rule

A field is evaluated **analytically** per hit, or **baked** each frame (or every `k` frames) into a table by a
`LuxGraph` layer (domain `World` or `Scalar`, inputs `LUX_IN_FRAME`, `every: k`) and read with one `Table` op.

```
bake when   hits a frame × analytic ns  >  texels × analytic ns / 8 (f32x8 lanes) + hits × 6 ns
```

| Example | Analytic | Baked |
|---|---|---|
| portal, 5 % of 640 × 360 (11 500 hits), warped fbm in gradient mode, ~60 ns | 0.69 ms a frame, one thread | bake 64² × 60 ns / 8 = 0.03 ms, plus 11 500 × 6 ns = 0.07 ms: **0.10 ms** |
| lava pool, 2 % (4 600 hits), two 2-octave flows, ~25 ns | 0.12 ms | 0.06 ms with a bake every 2 frames: marginal; bake because it also filters by mips |
| leaf sway, per leaf cell entered | 6 ns | no: the shift is a per-cell value, cheaper than a table read |
| heat haze, a few thousand pixels, 2-4 3D samples | 0.1 ms | no: 3D tables cost memory, the region is small |

Baked tables tile. That is harmless on a bounded surface (a portal four blocks wide, a table of period four blocks) and
for scrolling patterns; for infinite non-repeating surfaces use incommensurate tables (the ocean's cascades, Dupuy and
Bruneton 2012) or stay analytic.

**Liveness of bakes.** A bake whose look no pixel used in the last two frames is skipped: each worker counts hits per
look, the counts are summed at `endFrame` (a sum, so independent of the threads), and the program gates the bake
layer on them. A portal behind the camera costs nothing.

### 7.4 SIMD (`f32x8`)

| Where | How | Gain |
|---|---|---|
| bakes | one row of 64 texels is eight lane groups (the width of `LuxTiles`); planar output | about 8×, est.; the loop has no branch but the octave fade |
| value noise in lanes | the 4 corners of 2 octaves in one `i32x8` hash, a 32-bit lane hash instead of the 64-bit `hashMix` | about 3× per octave, est.; new fields only (different bits from `lnValue2`) |
| octaves in lanes | `Fbm` up to 8 octaves evaluated together, one lane an octave | 2-3× for 4+ octaves, est. |
| media and screen layers | planar `f32[]` per tile, `luxExpNeg8` (Beer-Lambert fog: 14.0 → 0.53 ns a pixel, measured) | measured for fog |
| per-hit tapes | scalar: one hit at a time in a recursive tracer; the compiler's SLP pairs `Vec3` work | none by hand |

Rules from the findings: never `.fma()` in lanes (F11, 9× slower); `floor` in lanes by the magic-number trick, valid
below 2^22, which `prepare`'s wrapping guarantees (§2.2); a lane `store` through a parameter must be declared without
`mut` (F12).

### 7.5 Memory

| Item | Bytes |
|---|---|
| a tape instruction | 16 (4 `i32`) + its constants, about 16: 32 |
| a look of 10 ops, 20 field nodes | about 1 KB |
| registers, per worker | 256 (×24 threads: 6 KB) |
| binding table | 16 a block id (blockland's few thousand states: 64 KB) |
| analytic field | 0 beyond its nodes |
| table 64², one plane f32 | 16 KB; with mips 21.3 KB |
| with moments (mean and mean square per mip: variance for `lost`) | 42.7 KB |
| with gradient planes (for `Normal` from a table) | +42.7 KB |
| table 128² with mips | 85 KB |
| the ocean | 0.4 MB (measured) |
| the wind's gust table | 16-64 KB |

A rich scene (water, a portal, lava, waving leaves, haze) keeps its tables and the ocean under about 0.7 MB: inside
one core's 1 MB second-level cache.

---

## 8. Worked examples: what a game author writes

Each is the whole of the author's work for the effect, apart from the block's entry in the game's own block list.
`fx` is the world's `LuxFx`; `f` is `fx.fields`, the tape; `luxSrgb` turns `0xRRGGBB` into linear light.

### (a) The nether portal

A thin purple sheet in an obsidian frame. It glows with a swirl of domain-warped noise, pixelated to 16 texels a block
as in Minecraft; what is seen through it wobbles with the same swirl; motes drift toward it along the swirl's curl.

```axle
fn lookPortal(mut fx : LuxFx, motes : i32) : void {
    let f : LuxFieldTape = fx.fields;
    let base : LuxField = f.fbm(LuxSpace::Plane, LuxNoise { freq: 1.2, octaves: 3, gain: 0.5, seed: 71 });
    let wobA : LuxField = f.scroll(f.fbm(LuxSpace::Plane, LuxNoise { freq: 0.7, octaves: 2, gain: 0.5, seed: 72 }), 0.25, -0.15, 0.0);
    let wobB : LuxField = f.scroll(f.fbm(LuxSpace::Plane, LuxNoise { freq: 0.7, octaves: 2, gain: 0.5, seed: 73 }), -0.2, 0.3, 0.0);
    let swirl : LuxField = f.pixelate(f.warp(f.scroll(base, 0.0, 0.5, 0.0), wobA, wobB, 0.6), 16.0);
    fx.bake(swirl, LuxBake { size: 64, period: 4.0, every: 1 });

    let portal : LuxLook = fx.looks.look("portal");
    fx.looks.emit(portal, swirl, LuxRamp {
        at0: 0.2, c0: luxSrgb(0x1A0433), at1: 0.55, c1: luxSrgb(0x7A1FD6), at2: 0.9, c2: luxSrgb(0xE9B8FF), strength: 2.4,
    });
    fx.looks.bend(portal, swirl, 0.06);
    fx.looks.thin(portal, luxSrgb(0xB070FF));
    fx.looks.temporal(portal, LuxTemporal { mode: LuxTemporalMode::BySpeed, near: 2.0, far: 6.0 });
    fx.bind(BlBlock::Portal.id(), LuxBinding { look: portal, trace: LuxTrace::Thin, medium: -1, emitter: motes });
}
```

- **Trace kind `Thin`**: the walker treats the cell as a plane through its centre, along the axis the block state
  gives (the portal is a slab of 4/16 in Minecraft). A ray crossing that plane hits; others pass. It is today's
  `Glass` test with a plane instead of a texel frame.
- **Light on the surroundings**: the flood's `BlockLight::lamp` for the portal id, as lava does; static is right for
  baked light. A flicker onto nearby walls is a lamp spec, which already has one.
- **Particles**: `motes` is an emitter defined in `doc/design/particles-wind.md`. The binding's `emitter` makes the
  simulation spawn from bound cells near the camera (a World layer lists them when `LUX_IN_WORLD` or the camera's cell
  changes; the spawn draws from a `Pcg32` seeded by cell and frame). The motes may read `swirl`'s gradient from the
  same tape, `v = (∂s/∂v, -∂s/∂u)`: curl noise (Bridson 2007), divergence-free, so they swirl without bunching, in
  step with the glow. **The same field drives light and motion**; that is the reuse the owner asked for.
- **Cost**: 0.10 ms a frame on one thread for 5 % of the screen (§7.3), plus the continuing ray, which a portal
  pixel would have traced anyway as glass.
- **Standing inside**: Minecraft's purple overlay is a screen layer reading the same baked `swirl` in `Screen` space,
  enabled while the eye's cell is a portal: one more consumer of one field.

### (b) Leaves in the wind, without vertices

There are no vertices to move: a leaf block is a cube whose texels decide holes (`lumenLeafHole`). Three tricks were
weighed:

| Trick | What moves | Cost | Verdict |
|---|---|---|---|
| shading only (normal sway, brightness flicker) | light, not shape | 6 ns a hit | cheap, too subtle alone |
| **shift the texel and hole lookup inside the cell** (`Shift`) | the holes and colours slide; the canopy's inner silhouette moves | 6 ns per leaf cell entered | **chosen**, with the shading sway |
| move the cube itself (a per-cell offset of the cell's box) | the outline | the walker's cell boundaries change: every step | rejected |

```axle
fn lookLeaves(mut fx : LuxFx, wind : LuxWindField) : void {
    let leaves : LuxLook = fx.looks.look("leaves");
    // Up to 1.5 texels: the size of the waving in Minecraft shader packs (about a tenth of a block).
    fx.looks.shift(leaves, wind.swayA, wind.swayB, 0.09);
    // The canopy tilts toward the sun and away: glints come and go.
    fx.looks.normal(leaves, wind.gust, 0.25);
    fx.looks.albedo(leaves, wind.gust, LuxRamp {
        at0: 0.0, c0: Vec3::splat(0.92), at1: 0.5, c1: Vec3::splat(1.0), at2: 1.0, c2: Vec3::splat(1.06), strength: 1.0,
    });
    fx.looks.temporal(leaves, LuxTemporal { mode: LuxTemporalMode::BySpeed, near: 3.0, far: 12.0 });
    fx.bind(BlBlock::OakLeaves.id(), LuxBinding { look: leaves, trace: LuxTrace::Cutout, medium: -1, emitter: -1 });
}
```

- **Where it runs**: the shift is the one op the walker evaluates, because the hole decides whether the ray stops.
  The walker's cut-out branch calls `fx.cutoutTexel(look, face, fx, fy, fz, cx, cy, cz, regs) : i32` in place of
  `lumenTexelAt(face, fx, fy, fz)`. It returns an integer, not a struct (F14), and runs only on leaf cells, not on
  every step.
- **Rigid per cell**: the sway is sampled once at the cell's centre, so a cell's leaves move together. Neighbouring
  cells move together too, because the wind field is smooth over metres, plus a small hashed phase per cell: blocks
  that wave individually but in the same gust, as in shader packs.
- **Coverage is preserved**: the shift wraps modulo the cell, a translation of the torus, which preserves area. The
  fraction of hole texels on every face is the same at every instant, so the canopy's averaged transmittance
  (`SCENE_LEAF_PASS`) and the baked light stay valid. The test of §9 counts holes under 100 random shifts.
- **What is acceptable**: the cube's outline does not move; the holes, the colours and the light do. Near shadow rays
  use the same shift (dappled light that moves); far ones keep the averaged pass. At a distance where the shift is
  under the footprint, the guard of §5.2 skips it: the forest on the horizon costs nothing more.

### (c) Heat haze over lava and fire

```axle
fn mediumHeat(mut fx : LuxFx) : void {
    let f : LuxFieldTape = fx.fields;
    let rising : LuxField = f.scroll(f.fbm(LuxSpace::World, LuxNoise { freq: 2.5, octaves: 2, gain: 0.5, seed: 90 }), 0.0, 1.4, 0.0);
    let heat : i32 = fx.media.medium("heat", LuxMedium {
        absorb: Vec3::splat(0.0), scatter: Vec3::splat(0.0), index: 1.0, density: -1,
        bend: rising.id, bendStrength: 0.004,
        temporal: LuxTemporal { mode: LuxTemporalMode::Fixed, near: 2.0, far: 2.0 },
    });
    fx.media.above(heat, BlBlock::Lava.id(), LuxRegion { height: 2.5, fade: 1.0 });
    fx.media.above(heat, BlBlock::Fire.id(), LuxRegion { height: 1.5, fade: 0.8 });
}
```

The bend is 4 milliradians a metre per unit of gradient: about a tenth of a pixel of shimmer per metre of hot air at
640 × 360, a few pixels behind a pool. Only primary rays bend (a reflection of heat haze is invisible). The region
fades with height so the top of the box shows no edge. Cost: tiles without a box pay nothing; a pixel through haze pays
2 to 4 3D samples (20 to 40 ns) and one restart of the walk.

### (d) Glowing, flowing lava

Today's `txLava` (two noise flows drifting past each other, their product the heat, a crust below 0.42) as a look,
with three things it lacks: a filtered crust edge, a crust that stands proud, and footprint fading.

```axle
fn lookLava(mut fx : LuxFx, embers : i32) : void {
    let f : LuxFieldTape = fx.fields;
    let flowA : LuxField = f.scroll(f.fbm(LuxSpace::Plane, LuxNoise { freq: 5.6, octaves: 2, gain: 0.5, seed: 31 }), 0.35, 0.0, 0.0);
    let flowB : LuxField = f.scroll(f.fbm(LuxSpace::Plane, LuxNoise { freq: 8.0, octaves: 2, gain: 0.5, seed: 32 }), 0.0, -0.25, 0.0);
    let heat : LuxField = f.remap(f.mul(flowA, flowB), 0.0, 2.2);
    fx.bake(heat, LuxBake { size: 64, period: 4.0, every: 2 });

    let lava : LuxLook = fx.looks.look("lava");
    fx.looks.emit(lava, heat, LuxRamp {
        at0: 0.38, c0: luxSrgb(0x1E0802), at1: 0.46, c1: luxSrgb(0xC83A0A), at2: 1.6, c2: luxSrgb(0xFFD27A), strength: 1.6,
    });
    fx.looks.normal(lava, heat, -0.35);          // the cooled crust is the high ground
    fx.looks.rough(lava, heat, -0.3);            // molten rock is glossier than crust
    fx.looks.temporal(lava, LuxTemporal { mode: LuxTemporalMode::BySpeed, near: 4.0, far: 16.0 });
    fx.bind(BlBlock::Lava.id(), LuxBinding { look: lava, trace: LuxTrace::Opaque, medium: -1, emitter: embers });
}
```

The ramp's steep stretch between 0.38 and 0.46 is the crust's edge; the ramp evaluates it as a **filtered step**: its
width is widened to the footprint times the field's gradient, so the edge anti-aliases on its own and never crawls at
a distance. `embers` are the popping sparks of the particles document; the haze of (c) rises above the same blocks:
three effects, one block, no code shared by hand.

### (e) And the two-minute case

Something the library lacks, say Worley (cellular) noise for caustics or crystal facets: one value in `LuxFieldOp`,
one arm in `luxRunTape`, one builder method, its variance and Lipschitz constants, one check against a brute-force
nearest-point search. Nothing else changes: footprint, gradients through warps, bakes, stacking and temporal policy
come from the system. A new **look op** is the same four things in `src/render/lux/look`.

---

## 9. Where each piece lives

| Layer | Directory | Files (one job each, under 700 lines) | Imports |
|---|---|---|---|
| 1 core | `src/core/field` | `lux_field.axle` (fields, `LuxFootprint`, ops), `lux_noise.axle` (value noise and gradients, the lane hash) | `core/math` |
| 4 sim | `src/sim/particles` | `particles.axle` (`PtcOp`, `PtcSpawn`, `PtcEffect`, `PtcClock`) | `core/math`, `core/random` |
| 5 render | `src/render/lux/look` | `lux_look.axle` (ops, `LuxLookBank`, `LuxSurface`, `LuxInterface`), `lux_thin.axle` (crossing a thin surface) | `core/field` |
| 5 render | `src/render/lux/medium` | `lux_medium.axle` (`LuxMedium`, Beer-Lambert, Snell, Fresnel), `lux_interface.axle` (`LuxFluidQuality`, `LuxMicrosurface`), `lux_immersion.axle` (the eye inside a medium) | `core/math` |
| 5 render | `src/render/lux/fluid` | `lux_ocean.axle` (`LuxWind`, `LuxOcean`), `lux_fft.axle` (`LuxFft`) | `core/math` |
| 5 render | `src/render/lux/sprite` | `lux_sprites.axle` (`luxDrawSprites`, `LuxSpriteStyle`) | `sim/particles` |
| 5 render | `src/render/lux/temporal` | `lux_upscale.axle` (`LuxUpscale`, `LuxUpscalePolicy`), `lux_clip.axle` | `core/math` |
| programs | `examples/rendering/dusk` | the walker's thin-surface trace and the worker's use of the engine's optics; the author's looks (`src/render/looks.axle`) | `ludax` |

Not built (and not planned as written): `src/sim/wind`, `render/lux/bake`, `render/lux/volume` (regions), `lux_fx.axle`.
`games/blockland` does not use these layers yet.

Noise moves down to layer 1 because the simulation needs it (wind, particles, buoyancy) and may not import render.
`pathlight_noise`'s functions stay, implemented on top of `lux_noise` so their bits do not change, until their callers
move. Nothing Minecraft-specific enters `src/`: the portal, leaves and lava looks live in the programs. `LuxWind` moves
to `src/sim/wind`; weather (`src/openworld`, layer 7) feeds `LuxWindField` from above, never the reverse.

Ownership: the program's environment owns one `LuxFx` (as `LumenEnv` owns the ocean today); workers borrow it through
the environment they already reach. No `Shared<LuxFx>` field is introduced (F10, §11).

---

## 10. Migration, in steps that each prove something

Each step ends with every suite passing, `tools/fmt.sh --check`, `tools/suites.sh`, and for dusk steps the golden
gate. A suite per area, in the `tests/src/lux_*.axle` style: `pub class Lux<Area>Suite` with `static fn run(mut c :
Checks)`, file-private helpers prefixed (`lxf`, `lxt`, `lxl`, `lxi`, `lxw`, `lxm`), registered in `tests/src/main.axle`,
and a `measured:` line for costs.

| # | Step | Proves | Tests |
|---|---|---|---|
| 1 | Field tape in `src/core/field`: `Const`, `Value`, `Fbm`, `Scale`, `Scroll`, `Warp`, `Pixelate`, `Add`, `Mul`, `Remap`; footprint; gradients; `prepare` | the evaluator adds no rounding and allocates nothing | `lux_field.axle` `LuxFieldSuite`: `Fbm` op equals `lnFbm2Soft` bit for bit on 10 000 points; gradient against central differences (relative 1e-3); warp's measured slope under its Lipschitz bound on 10 000 pairs; the mean of 1 024 jittered samples in a footprint against the faded value (0.02); `lost` monotone in the footprint; same bits twice and with two tapes interleaved; `prepare` at 10^6 s equals `prepare` at the wrapped time; `measured:` ns an op |
| 2 | Table pool and bake, scalar then `f32x8` | baked equals analytic; tiling and filtering hold | `lux_table.axle` `LuxTableSuite`: opposite edges equal (seamless); each mip's mean equals the level below's (1e-6); variance from moments non-negative; lane bake equals scalar bake (1e-6, or bits when the same ops); `Table` op equals the bilinear formula; `measured:` bake ns a texel |
| 3 | Look bank: stages 1 to 4 and 6, compile and validation, `LuxFx` and bindings | stacking laws; zero-cost when unused | `lux_look.axle` `LuxLookSuite`: a look with no ops returns the hit's own material bit for bit; two `Normal` ops equal one `Normal` of their `Add` (1e-6); emissions add; cap is the min and `unfiltered` the or; compile refuses two interfaces, an unknown handle, a `Plane` field in a medium, 49 working registers |
| 4 | dusk: `LuxFx` built, nothing bound, binding lookup in the worker | the path for unbound blocks is untouched | golden fingerprints identical; trace ns a pixel within noise of before (best of 3 alternated) |
| 5 | dusk: lava as a look (replaces `txLava` for that id), baked every 2 frames | the first real look; filtered crust | golden: lava pixels' differences published ("visually identical"); `--settle` no worse; `measured:` lava hit ns |
| 6 | Interfaces and media: `Mirror`, `Fresnel`, `luxPlan`, `luxCombine`, `LuxMedium`, segments; water through `Ocean` op and the `water` medium; the eye in a medium | water without regression | `lux_interface.axle` `LuxInterfaceSuite`: plan and combine equal the formulas of today's worker on 10 000 random `(d, n)` exactly; Snell's window at 48.6°; total reflection outside it; two segments of one medium equal one of their length; dusk golden identical, or the visually-identical rule with published differences |
| 7 | Temporal plumbing: `surf.cap` through the ray tree into `historyLimit` | history behaves as before for old content | `--drift` pictures byte-identical; `--settle` no worse; a check that a mirror of an animated look shortens the cap |
| 8 | `Thin` trace kind, `Bend`, the portal on dusk's pier, bake liveness | the flagship example | `lux_look.axle`: a sheet with zero bend and white tint equals the plain continuing ray bit for bit; bend bounded by strength × Lipschitz; a bake skipped when its look had no hit for two frames |
| 9 | `src/sim/wind`: `LuxWindField`; `LuxWind` moved; leaves' `Shift` in the walker | wind shared by sim and render; walker cost bounded | `lux_wind.axle` `LuxWindSuite`: deterministic; `|shift| <= amplitude` everywhere; hole count on a face equal under 100 random shifts; zero wind gives the walker's hits bit for bit; `measured:` ns a leaf cell |
| 10 | Haze: regions above blocks, per-tile bins, bent restart | media with bending | `lux_volume.axle` `LuxVolumeSuite`: zero strength traces bit-identically; a ray hitting before the box is unchanged; the bend's angle within its bound |
| 11 | (optional) Ocean cascades as tables, `LuxFft` to core, `Cascade` op | sim can sample the visible sea | ocean suite unchanged; `Cascade` sum equals `sample` to 1e-6 |

Steps 1 to 4 change no picture at all and can land in any order behind the golden gate.

---

## 11. Risks and compiler limits

| Risk | Where it bites | Fallback |
|---|---|---|
| **F14**, a struct per iteration is not kept in registers | the tape loop, the walker's cut-out branch | registers in `f32[]`; ops write in place; `cutoutTexel` returns an `i32`; `LuxSurface` built once per hit. Measure the dispatch with a `measured:` line from step 1; if a look's overhead over hand code exceeds 15 %, fuse its hot op sequence into a superinstruction (the `Ocean` op is one already) |
| `match LuxFieldOp::fromCode(i)` compiles to two switches | every instruction | read the `-O 3` IR; if not folded, match on the `i32` in that one function, a documented exception to the enum rule, with the enum still naming the codes |
| bounds checks on register indices (F4) | about 20 a look | predicted branches; the walk showed unchecked loads saved nothing (handbook 3.13 §6). Leave them |
| **F13**, types must be declared before use in a file | every new file | enums and structs at the top, classes after, free functions used by early classes first; one cluster of types a file |
| **F9**, a partial literal with an enum default fails | `LuxBinding`, `LuxMedium`, `LuxTemporal` literals | every literal written whole; builder helpers (`luxBinding(look, trace)`) for the short forms |
| **E0003**, top-level names are global | helpers in many files | prefixes per file: `luxf`, `luxt`, `luxl`, `luxi`, `luxm`, `luxw`, `luxb` |
| **E0513** and **E0709**, no container of classes, no class in a trait field | sources (ocean, tables, wind) | no traits at all: the ocean is a concrete field of `LuxFx`; all tables in one `f32[]` arena with offsets; wind handles are integers |
| **F10**, a `Shared<T>` reached through a trait-typed launch argument is counted without atomics | `LuxFx` reached by workers through `LumenFrame : RangeKernel` | `LuxFx` is a plain owned field of the environment the workers already reach, read-only during frames; no `Shared` inside it; blockland keeps its `mc_env` launch workaround covering the environment |
| **F11**, `.fma()` is 9× slower | bake lanes, noise lanes | `a * b + c` only |
| **F12**, a lane store does not count as a write | bake kernels writing tables | the parameter is declared without `mut`, with a comment citing F12 |
| **F2**, FMA contraction by default | bit-identity of the water migration | the golden gate; fall back to the visually-identical rule with published differences |
| lanes have no float-to-integer conversion | noise in lanes | magic-number rounding, valid under 2^22; `prepare` wraps scrolls so coordinates stay small; positions enter camera-relative or wrapped by the period |
| animated looks keep short histories and so more noise | water, portal, leaves | `BySpeed` derives the longest safe history; emitters are bright, so their noise is relatively small; the footprint fade removes the sparkle that history would have had to hide |
| the walker's cut-out branch grows | forests in blockland | the footprint guard skips the shift at a distance; a forest on the horizon costs a compare |
| `Thin` needs the block state's axis | blockland's portal | the state is in the block id space blockland already decodes; dusk's portal is one axis |
| string names in our containers double-free (0.18.3 rule, still followed) | look and medium names | `StringInterner`; looks are found by handle at run time, by name only at build time |
| enum backed by `i8` caps the ops at 127 | `LuxFieldOp`, `LuxLookOp` | far beyond need; widening is a one-line change the compiler checks |

---

## 12. What this design deliberately does not do

- **No node editor and no file format yet.** Looks are Axle data in the game's code. A loader in `src/data` can later
  parse a neutral tree that the render layer turns into the same builder calls; the builder is the format.
- **No per-pixel virtual dispatch, no closures, no traits.** The closed enum is the extension point, and it is the one
  Axle compiles well today.
- **No moving geometry.** Leaves shift inside their cells; portals and water stay in their planes. Moving the cubes
  would change the walker's every step, which is where the frame's time goes.
- **No randomness in shading.** Every field is a pure function of its seed, its point and the frame's time, so the
  golden pictures, the thread-count checks and the replays keep holding.
