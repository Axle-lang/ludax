# Particles and wind — design (2026-11-24)

Status: partly built. The particles exist (`src/sim/particles/particles.axle`: `PtcEffect`, `PtcClock`; drawn by `src/render/lux/sprite/lux_sprites.axle`; handbook 3.15). The wind is not built: there is no `src/sim/wind`, and the water's `LuxWind` is still in `src/render/lux/fluid/lux_ocean.axle`. The `ptc_*`, `wind_*` and `sprite_*` file names below are the design's; the real ones are those named here. Request: "mega-stylish Minecraft-like particles" (square pixel-art sprites: portal motes
spiralling into a nether portal, embers, splashes, dust, fireflies, falling leaves) and **one wind** that the water
(already wind-driven), waving leaves, particles and later cloth and rigid bodies all read. It must be modular, so that a
new effect takes minutes, and it must stay inside hard budgets on a CPU-only renderer. Numbers marked "est." are
estimates for scalar code on the machine of the handbook (Ryzen 9 9900X, one thread unless stated), to be replaced by
measurements at the step of the plan that builds the thing. Sibling documents: `view-layers.md` (where an effect layer
sits in the frame) and `effect-layers-research.md` (what other engines do); this one does not depend on them.

## 0. Main findings

1. **The wind is simulation state, so it lives in `src/sim/wind` (layer 4)**: physics, particles and foliage (layer 4)
   and the water (layer 5, `lux_ocean`) all read it, and nothing below needs it. The atmospheric half of `LuxWind`
   (speed, angle) moves there; the water's answer to it (spread, against, shelter, fetch) stays in `lux`.
2. **The wind is three tables and a clock**: the 128² gust table the ocean already bakes (moved, not duplicated), a 32³
   curl-noise table for turbulence, a 1-D height profile; a sample is one or two bilinear reads plus one trilinear read,
   about 18 ns est., and 450 KB in all. It is a pure function of (seed, tick, position): no state is written by a sample.
3. **Particles are one structure-of-arrays pool per effect**, `f32[]` per attribute, fixed capacity, swap-remove done
   serially after the parallel update. The behaviour is a **stack of modules**: a closed `enum PtcOp` plus scalar
   parameters, each module one flat loop over a range of the pool. Loops over planar `f32[]` are vectorised by the
   compiler as well as hand-written `f32x8` (`lux_simd` header: 0.32 ns a pixel either way), so modules are plain loops
   and `f32x8` is kept for the few the vectoriser refuses.
4. **Render by splatting after the resolve (option a), not in the ray walk.** Splats write the `hdr` picture after
   `Resolve` and `Rays`, depth-tested against the frame's `pos` buffer, before `Display`. They never enter the history,
   so a moving particle cannot ghost, the scene under it keeps converging, and bloom picks up emissive sprites for free.
   Cost est.: 15 ns a particle to project and bin, 3 ns a covered pixel; 10k particles in about 0.05 ms of wall time
   on 23 threads. Tracing particles in the walk would cost each tracer about 10-20 % of its walk and would put the
   particles into the temporal history, where moving things smear.
5. **Determinism holds by construction.** Spawning is serial, with one `Pcg32` per emitter reseeded from
   (effect seed, emitter key, tick). Parallel modules read only their own particle and read-only tables. Removal is
   serial in index order. The splat writes each pixel from exactly one row band, in pool order, and breaks depth ties
   by index. Results are the same bytes on 1 or 23 threads.

## 1. The wind field

### 1.1 Where it lives

| Consumer | Layer | Reads |
|---|---|---|
| `src/sim/particles` (new) | 4 | `sample` per particle per tick |
| `src/sim/kinetic` (later: drag on bodies, cloth nodes) | 4 | `sample` per body or node per tick |
| foliage sway (`src/sim/wind/wind_sway.axle`) | 4 | `gust`, once per cell of a small table per frame |
| `src/render/lux/water/lux_ocean` | 5 | `mean` for the spectrum, `gust` per water sample (as today) |
| `src/openworld/weather` | 7 | writes the target weather (`WeatherState.wind()` becomes `WindWeather.speed`) |

`src/sim/wind/` therefore has three files:

| File | Owns |
|---|---|
| `wind_field.axle` | `WindWeather`, `WindFrame`, `WindField`: the tables, the clock, `step`, `frame`, `sample`, `gust` |
| `wind_tables.axle` | the bakes: gust table (the code of `luxoGustTable`, moved), curl table, height profile, sine table |
| `wind_sway.axle` | `WindSway`: the per-frame table of leaf displacements around the camera |

**A prerequisite move.** The gust table is built from `lnFbm2` in `src/render/pathlight/pathlight_noise.axle`, which is
layer 5. Move `lnHash`, `lnUnit`, `lnFloor`, `lnValue2`, `lnFbm2` and `lnFbm2Soft` to `src/core/math/noise.axle`. Keep
their names: top-level names are global to the package, so only `use` lines change and no bit of any picture changes.
That one file then serves pathlight, lux and the wind. The `vn*` noise of `src/voxel/world/noise.axle` and the `FluidNoise`
hashes stay where they are, because their outputs are pinned by worldgen and fluid tests.

### 1.2 Form

A velocity at a point and a time is the sum of three parts:

```
mean       U(t) ŵ(t)                         the weather: speed U at the reference height, direction ŵ in xz
gust       g(x, z, t) = 1 + G · (T_g(x - o_g(t), z) - 1)     T_g: 128² table of 8 m cells, values ~0.45..1.55,
                                                              drifting downwind at 0.35 U (as the ocean does today)
veer       θ(x, z, t) = V · (T_g(x - o_g(t) + 517 m, z + 263 m) - 1)   same table read at a far offset: a lateral
                                                              wobble of the direction, decorrelated from g
profile    h(y) = P(y - base)                 1-D table, 1 m entries, 0 to 64 m: a 1/7 power law, 0.35 at the base,
                                              1 at 10 m, 1.27 at 64 m (baked once: no pow in a sample)
turbulence C(p · s - o_c(t))                  32³ table of 1 m cells, period 32 m, the curl of a periodic vector
                                              potential: divergence-free, so it swirls and never piles up
v(p, t) = U h g · rot(ŵ, θ)  +  K U h g · C(...)
```

- `o_g(t)` and `o_c(t)` are integrated per tick in `f64`: `o += U ŵ dt · drift`, wrapped by whole periods. Wrapping
  works because both tables tile. So the offsets stay small even after hours, and `f32` sampling stays exact to the
  texel. `o_c` also scrolls slowly upward (0.15 m/s), so the eddies "boil" as they pass and are not a frozen pattern
  carried by the wind (frozen turbulence, Taylor's hypothesis, plus a slow evolution).
- `rot(ŵ, θ)` is taken to first order, `(ŵx - θ ŵz, ŵz + θ ŵx)`. With `|θ| ≤ 0.3` that is within 4.5 % of the exact
  rotation and needs no sine.
- **Weather changes are eased.** `setWeather(target, seconds)` moves `U`, `ŵ`, `G`, `V`, `K` toward the target, one
  step per tick. The direction is eased as a vector and renormalised, so it never spins the long way round.
- The curl table: three periodic value-noise potentials ψx, ψy, ψz on the 32³ lattice (from `lnHash` with the
  lattice coordinate masked by 31). The table is `C = ∇ × ψ` by central differences, normalised to RMS 1. It is
  interleaved xyz per cell, so a trilinear read touches eight neighbouring triples. Memory: 32³ × 3 × 4 B = 384 KB,
  which fits in the 1 MB L2.

### 1.3 API

```axle
/** What the weather asks of the wind; the game or `openworld::weather` sets it, the field eases toward it. */
pub struct WindWeather {
    /** Mean speed at the reference height (10 m above `base`), metres a second. */
    pub speed : f32 = 6.0;
    /** The direction the wind blows toward, radians in xz: 0 is +x, a quarter turn is +z (as `LuxWind.angle`). */
    pub angle : f32 = 0.6;
    /** How deep the gusts are: 0 a steady wind, 1 the table's full swing (0.45 to 1.55 of the mean). */
    pub gustiness : f32 = 1.0;
    /** The lateral wobble at full swing, radians. */
    pub veer : f32 = 0.2;
    /** The turbulent speed as a share of the local mean speed. */
    pub turbulence : f32 = 0.25;
    /** The height the profile is measured from (the ground or sea level of the area), metres. */
    pub base : f32 = 0.0;
}

/** The wind at one instant, plain data: copied into a kernel, read by every thread, written by none. */
pub struct WindFrame {
    pub dirX : f32 = 1.0;     pub dirZ : f32 = 0.0;    pub speed : f32 = 0.0;
    pub gustiness : f32 = 0.0; pub veer : f32 = 0.0;   pub turbulence : f32 = 0.0;   pub base : f32 = 0.0;
    pub gustU : f32 = 0.0;     pub gustV : f32 = 0.0;                     // table offset, cells, wrapped
    pub curlU : f32 = 0.0;     pub curlV : f32 = 0.0;  pub curlW : f32 = 0.0;   // ditto
    pub seconds : f32 = 0.0;   // seconds since the start, wrapped to the sway table's period
}

/** The one wind of a world: a mean that follows the weather, gusts, and turbulence, sampled anywhere. */
pub class WindField {
    constructor(weather : WindWeather, seed : i64)
    /** Eases toward `target` over `seconds` of simulation time. */
    pub fn setWeather(mut self, target : WindWeather, seconds : f32) : void
    /** Advances one simulation tick of `dt` seconds; the only method that changes the field. */
    pub fn step(mut self, dt : f32) : void
    /** The wind `alpha` of the way from the last tick to the next, for a picture drawn between ticks. */
    pub fn frame(self, alpha : f32) : WindFrame
    /** The same frame seen from a pool whose coordinates are relative to `origin` (offsets folded in once). */
    pub fn frameFrom(self, alpha : f32, origin : DVec3) : WindFrame
    /** The air's velocity at (x, y, z), metres a second. */
    pub fn sample(self, f : WindFrame, x : f32, y : f32, z : f32) : Vec3
    /** As `sample`, with only `gusts` (0 to 1) of the gust swing felt: a heavy particle shrugs gusts off. */
    pub fn sampleScaled(self, f : WindFrame, x : f32, y : f32, z : f32, gusts : f32) : Vec3
    /** The gust factor alone at (x, z), around 1: what the water and the foliage modulate by. */
    pub fn gust(self, f : WindFrame, x : f32, z : f32) : f32
    /** The mean wind at the reference height, for the water's spectrum. */
    pub fn mean(self, f : WindFrame) : Vec3
}
```

A `WindFrame` is a value, so a kernel holds a copy and a reference to the read-only `WindField`. Nothing is `Shared`
beyond what the kernel already is. `sample` returns a `Vec3`. If F14 shows in the particle loop, the loop calls
`pub(crate)` scalar helpers (`windGustAt`, `windCurlAt` returning one component from a shared base index) instead;
measure before choosing.

### 1.4 Cost, memory, determinism

| Part | Work | ns est. |
|---|---|---|
| gust + veer | 2 bilinear reads of a 64 KB table | 5 |
| profile | 1 linear read of 65 floats | 1.5 |
| turbulence | 1 trilinear read, 24 floats from a 384 KB table | 10 |
| `sample` total | | ≈ 18 |
| `gust` alone (water, sway) | 1 bilinear read, same cost as `LuxOcean.gust` today | 3 |

| Table | Size |
|---|---|
| gust, 128² `f32` (moved out of `LuxOcean`, so no net cost) | 64 KB |
| curl, 32³ × 3 `f32` | 384 KB |
| profile, 65 `f32`; sine, 257 `f32` | 1.3 KB |
| `WindSway` around the camera, 64² × 2 `f32` | 32 KB |

The tables are baked once from the seed with integer hashes and `+`/`*` only, with no libm. The clock is advanced by
`step` alone, so a sample is a function of (seed, ticks, position) and of nothing a thread or the wall clock decides.
A display frame between ticks (`frame(alpha)`) is for drawing only and is never fed back into the simulation.

### 1.5 The consumers

- **Water.** `LuxOcean(wind : LuxWind, seed)` becomes `LuxOcean(response : LuxWaterResponse, seed)`, with
  `update(field : WindField, f : WindFrame)`. The spectrum is built from `field.mean(f)`. The gusts of the finest
  cascade call `field.gust(f, x, z)`, which reads the very table that was `self.gusts`. The cat's-paws on the bay and
  the gusts that bend the trees and throw the embers are then the same gusts, which is the point of a shared wind.
  The spectrum depends on the mean, so a change of weather rebuilds the cascades when the speed moves by more than
  0.5 m/s or the angle by more than 3° (in a later step the two spectra are crossfaded over 2 s). The gust drift was
  `time · U · 0.35` per sample in `f32` and becomes an `f64` offset integrated per tick. The two agree to rounding,
  but dusk's `--golden` images must be re-recorded once.
- **Foliage.** Waving leaves in a voxel ray tracer cannot move vertices. A leaf pixel instead offsets its texture
  lookup by at most one texel, which gives a pixel-art wobble. `WindSway.build(field, f, centre)` fills, once a frame, a
  64 × 64 table of 1 m cells around the camera with
  `d = A · (g - 1 + 0.5 sin(2π (0.4 + 0.3 g) t + φ(cell)))` along ŵ and a quarter of that across. That is 4 096 gust
  reads and table sines, about 25 µs. A leaf pixel pays one table read (2 ns est.).
- **Bodies and cloth (later).** Drag on a body, `F = ½ ρ C_d A |w - v| (w - v)`, needs one `sample` per body per tick.
  A cloth node takes the component along its normal. Both are a few lines in `kinetic` once the field exists.

## 2. Particles

### 2.1 Files and the unit of composition

`src/sim/particles/` (layer 4):

| File | Owns |
|---|---|
| `ptc_pool.axle` | `PtcPool`: the attribute arrays, `add`, swap-remove `compact`, `rebase` |
| `ptc_module.axle` | `PtcOp`, `PtcModule` and its constructors, `PtcRamp`, `PtcCurve`: what an author writes |
| `ptc_ops.axle` | one flat loop per op (`ptcOpGravity`, `ptcOpWind`, ...): the only hot code |
| `ptc_birth.axle` | `PtcBirth`, `PtcShape`, the serial spawner and the `Pcg32` reseed per emitter |
| `ptc_effect.axle` | `PtcEffect`: one pool, its emitters, its sorted module stack, events; the tick of one effect |
| `ptc_solids.axle` | `PtcSolids`: a toroidal 64 × 32 × 64 window of cell kinds (air, solid, water) for collisions |
| `ptc_world.axle` | `PtcWorld : RangeKernel`: every effect of a world, the parallel update, the tick order |

The unit is the **effect**: one pool, one stack of modules, many emitters. Every torch's embers live in the one
"embers" pool, so the update is a few long flat loops and not many short ones. A module that needs something per
emitter (the portal's centre and axis) reads it from the effect's emitter table through the particle's `emitter`
slot, which is a gather per particle and cheap.

### 2.2 The pool

```axle
/** One effect's particles in structure-of-arrays form; positions are metres from `origin`. */
pub(crate) class PtcPool {
    pub(crate) origin : DVec3;                    // f64: the world position the f32 coordinates are relative to
    pub(crate) px : f32[]; pub(crate) py : f32[]; pub(crate) pz : f32[];   // now
    pub(crate) qx : f32[]; pub(crate) qy : f32[]; pub(crate) qz : f32[];   // last tick: the display interpolates q → p
    pub(crate) vx : f32[]; pub(crate) vy : f32[]; pub(crate) vz : f32[];
    pub(crate) age : f32[];                       // seconds since birth
    pub(crate) invLife : f32[];                   // 1 / lifetime: t = age * invLife, no divide in a loop
    pub(crate) size : f32[];                      // edge of the square, metres
    pub(crate) cr : f32[]; pub(crate) cg : f32[]; pub(crate) cb : f32[];   // linear colour, > 1 when it glows
    pub(crate) ca : f32[];                        // coverage 0..1 (fade, dither threshold)
    pub(crate) sprite : i32[];                    // atlas index of the frame shown
    pub(crate) seed : i32[];                      // the particle's own random key (hashed, never drawn from)
    pub(crate) emitter : i32[];                   // slot in the effect's emitter table
    pub(crate) fate : i32[];                      // PTC_FATE_*: written by the parallel ops, acted on serially
    pub(crate) u0 : f32[]; pub(crate) u1 : f32[]; // module-private (sway phase, settle height): allocated on demand
    pub(crate) used : i32 = 0;
    pub(crate) capacity : i32;
}
```

- **Fixed capacity, allocated once**, at `capacity` (no doubling). The effect's builder knows its worst case, and a
  full pool refuses a birth and counts it in `refused`. No tick allocates.
- **80 B a particle**, or 88 with `u0`/`u1`: 16 `f32` and 4 `i32`. The `u` arrays exist only if a module in the
  stack declares `PTC_NEEDS_USER`.
- **Positions relative to `origin`** satisfy both rules: f64 for the world, f32 on the hot path. `rebase(newOrigin)`
  shifts `p` and `q` and the emitter centres in one serial pass. It is triggered from simulation state (the player's
  cell crossing a 256 m boundary on a tick), never from the camera of a frame, so two runs rebase on the same tick.
- **Removal is swap-remove, serial, after the parallel ops**, as in `fluid_pool` (where it is an order-preserving
  compaction):

```axle
/** Removes every particle whose fate is not `PTC_FATE_LIVE`, moving the last live one into each hole. */
pub(crate) fn compact(mut self) : void {
    let mut i : i32 = 0;
    while (i < self.used) {
        if (self.fate[i as i64] == PTC_FATE_LIVE) {
            i = i + 1;
            continue;
        }
        self.used = self.used - 1;
        self.moveSlot(self.used, i);   // i is examined again: the particle moved in may be dead too
    }
}
```

  The order that results depends only on the fates, which depend only on the data, so it is the same on any number of
  threads. 10k particles are scanned in about 10 µs est., plus about 25 ns for each death (20 arrays moved).

### 2.3 The module stack

The behaviour of an effect is a list of modules. A module is a closed `enum` case plus named scalars. Axle enums carry
no payload, and `T[N]` is banned, so the parameters are fields of one struct. Each case is built by a `static fn`
that names the scalars, so an author never sees the slots:

```axle
/** What a module does; a closed set, matched once per range, never once per particle. */
pub enum PtcOp : i8 {
    Gravity, Buoyancy, Wind, Curl, Attract, Spiral, Sway,                 // forces: change v
    Collide, Settle, DieOnContact, KillInside,                            // constraints: after integration
    Colour, Size, SpriteCycle, Flicker,                                   // looks: write colour, size, frame
}

/** One step of an effect's behaviour; build it with the static functions, which name the parameters. */
pub struct PtcModule {
    pub op : PtcOp;
    pub a : f32 = 0.0;  pub b : f32 = 0.0;  pub c : f32 = 0.0;  pub d : f32 = 0.0;
    pub ramp : i32 = -1;          // index of a `PtcRamp`/`PtcCurve` baked by the effect

    /** Falls at `g` metres a second squared (negative rises). */
    pub static fn gravity(g : f32) : PtcModule
    /** Carried by the air: velocity relaxes toward the wind at `rate` per second; `gusts` of the gusts are felt. */
    pub static fn wind(rate : f32, gusts : f32) : PtcModule
    /** Spirals toward the emitter's axis: inward m/s, swirl m²/s, pull to the emitter's plane per s, blend per s. */
    pub static fn spiral(inward : f32, swirl : f32, pull : f32, blend : f32) : PtcModule
    // ... one per case, each with its `/** */`
}
```

| Op | Phase | Per-particle work | Parameters (as the constructor names them) | ns est. |
|---|---|---|---|---|
| (age, remember) | always first | `q = p`, `age += dt`, dead when `age·invLife ≥ 1` | none | 0.6 |
| Gravity | force | `vy -= g dt` | g | 0.1 |
| Buoyancy | force | `vy += lift (1 - t) dt` (hot rises, cooling stops) | lift | 0.3 |
| Wind | force | `v += (w - v) k`, `k = 1 - e^{-rate dt}` baked | rate, gusts | 6 |
| Curl | force | `v += K C(p s) dt` from the wind's curl table | strength, scale | 12 |
| Attract | force | `v += (c - p)/max(r, r0) · k dt` | strength, radius | 2 |
| Spiral | force | relax `v` toward inward + swirl/r + pull to plane | inward, swirl, pull, blend | 2.5 |
| Sway | force | lateral `A sin(2π f t + φ)` across the wind, table sine | amplitude, hertz | 2 |
| (integrate) | always | `p += v dt` | none | 0.5 |
| Collide | constraint | per axis: cell kind at new p; solid → back to q on that axis, `v ← -e v`, friction | restitution, friction | 6 |
| Settle | constraint | on solid contact: `v = 0`, lift to `size/2`, keep the fade | none | 1 |
| DieOnContact | constraint | cell kind solid or water → fate `HIT_SOLID`/`HIT_WATER` | mask | 3 |
| KillInside | constraint | `|p - c|² < r²` → dead | radius | 1 |
| Colour | look | 16-entry RGBA ramp at `t`, × gain | ramp | 2.5 |
| Size | look | 16-entry curve at `t` × birth size (kept in `u1`) | curve | 1 |
| SpriteCycle | look | `first + ((age · fps) & (n - 1))`, n a power of two | first, count, fps | 0.8 |
| Flicker | look | `ca *= 1 - depth · hash(seed, tick / period)` | depth, hertz | 2 |

Rules that keep the stack composable:

- **Phases are fixed by the op**, not by the author. `PtcEffect.add` inserts a module after the last one of its
  phase. The run is then age, forces in authoring order, integrate, constraints, looks. An author cannot forget to
  integrate or colour before moving, and the order within a phase stays theirs (a wind after a gravity is not a
  gravity after a wind when both relax `v`).
- **Every exponential and divide that depends only on parameters is baked when the effect is built**: `dt` is the
  game's fixed step and known. `1 - e^{-rate dt}` uses `lightExp2` once. Loops then hold only `+ - *`, guarded
  divides, `sqrt`, and table reads (hot-loop rules R1, R2, R12).
- **A module reads only its own particle, its emitter's row, and read-only tables.** No module may read another
  particle. That one rule is what makes any range split give the same bytes.
- **Randomness inside a module is a hash, never a generator**: `ptcHash(seed[i], tick, opSlot)`, as `FluidNoise`
  does. A shared `Pcg32` in a parallel loop would hand numbers out by thread.
- **A loop is a free function over the pool's arrays bound to locals** (R4). It has no branch where a select will do
  and is written for the vectoriser; `f32x8` is used only where measurement shows the scalar loop did not vectorise:

```axle
// The relaxation toward the air: v += (w - v) k. The gust read is a gather, so this loop stays scalar.
fn ptcOpWind(mut pool : PtcPool, wind : WindField, f : WindFrame, m : PtcModule, begin : i32, end : i32) : void {
    let k : f32 = m.c;                         // 1 - e^{-rate dt}, baked by `PtcEffect.add`
    let gusts : f32 = m.b;
    let px : f32[] = pool.px;  let py : f32[] = pool.py;  let pz : f32[] = pool.pz;
    let mut vx : f32[] = pool.vx;  let mut vy : f32[] = pool.vy;  let mut vz : f32[] = pool.vz;

    for (i of (begin as i64)..(end as i64)) {
        let w : Vec3 = wind.sampleScaled(f, px[i], py[i], pz[i], gusts);
        vx[i] = vx[i] + (w.x - vx[i]) * k;
        vy[i] = vy[i] + (w.y - vy[i]) * k;
        vz[i] = vz[i] + (w.z - vz[i]) * k;
    }
}
```

The dispatch costs one `match` per module per range, not per particle:

```axle
// Runs the stack over particles [begin, end) of one effect; called by `PtcWorld.runRange` for each chunk.
fn ptcRunStack(mut fx : PtcEffect, w : PtcWorldTick, begin : i32, end : i32) : void {
    ptcOpAge(fx.pool, w.dt, begin, end);
    for (k of 0..fx.modules.len()) {
        let m : PtcModule = fx.modules.get(k);
        if (m.op == PtcOp::Collide) {             // the first constraint: integrate before it
            ptcOpIntegrate(fx.pool, w.dt, begin, end);
        }
        match m.op {
            PtcOp::Gravity => ptcOpGravity(fx.pool, m.a * w.dt, begin, end),
            PtcOp::Wind => ptcOpWind(fx.pool, w.wind, w.windFrame, m, begin, end),
            PtcOp::Spiral => ptcOpSpiral(fx.pool, fx.emitters, m, w.dt, begin, end),
            // ... one arm per case
        }
    }
}
```

(The real version stores the index of the first constraint, so the integrate is placed once, even in a stack that
has no constraint at all.)

**Adding an op** takes one enum case, one constructor with its doc, one loop function, one `match` arm and one check
in `ParticleSuite`: about an hour. **Adding an effect** composes existing modules into a function of 15 to 30 lines
(§4), plus an 8 × 8 sprite drawn in text (§3.4): minutes.

### 2.4 Emitters and deterministic spawning

```axle
/** Where and how particles are born; a plain value an author fills in. */
pub struct PtcBirth {
    pub shape : PtcShape;                  // Point, Box, Disc, Shell, Line: always written (F9: enum default)
    pub hx : f32 = 0.0;  pub hy : f32 = 0.0;  pub hz : f32 = 0.0;   // box half extents, disc radius in hx, depth hy
    pub dirX : f32 = 0.0; pub dirY : f32 = 1.0; pub dirZ : f32 = 0.0;   // launch direction
    pub cone : f32 = 0.0;                  // half-angle of the launch cone, radians
    pub speed : f32 = 0.0;  pub speedSpread : f32 = 0.0;
    pub life : f32 = 1.0;   pub lifeSpread : f32 = 0.0;
    pub size : f32 = 0.1;   pub sizeSpread : f32 = 0.0;
    pub rate : f32 = 0.0;                  // births a second per emitter; 0 for bursts only
}
```

- **Emitters are keyed by a stable `i64` chosen by the game**: the hash of a portal block's cell, a lamp's id. The
  key is never an allocation index. Their rows (centre, axis, rate scale, active) sit in stable slots, and an
  `order` array of slots sorted by key is maintained on insert and remove. Births walk `order`, never a hash map.
- **One `Pcg32` per emitter, reseeded each tick**: `rng.reseed(hashCombine(fx.seed, key), tick as u64)`. That needs a
  `reseed(mut self, seed, stream)` on `Pcg32`, which is a small addition to `core/rng` with its own check. Because
  of the reseed, what an emitter emits at tick T does not depend on what it did before, nor on which other emitters
  exist, and a test can ask for tick 9000 directly.
- **The count of births is a function of the tick**: `n = ⌊r (T+1) dt⌋ - ⌊r T dt⌋` in `f64`. It has no carried
  remainder, so pausing and resuming an emitter never makes a double birth.
- **Bursts** (`fx.burst(key, at, count)`) come from gameplay, which is serial and deterministic. They are queued in
  call order and born at the start of the next tick, after the emitters, in that order.
- Each newborn gets `seed = hashMix(hashCombine(key, T) + k)`, so later modules can hash per-particle variety (sway
  phase, flicker) without a generator.

### 2.5 Events: one effect feeding another

Constraint ops write a fate (`PTC_FATE_HIT_WATER`, `PTC_FATE_HIT_SOLID`, `PTC_FATE_DEAD`). Before `compact`, a serial
pass in index order turns the fates of effects that have a link (`rain.onContact(PTC_HIT_WATER, splash, 4)`) into
bursts of the linked effect, at the contact point, with key `hashCombine(fx.seed, i)`. The links form a fixed list
in authoring order, and a burst is born on the next tick, so no effect ever sees particles born this tick by another.

### 2.6 Threads, ticks and display

- `PtcWorld : RangeKernel` holds the effects (a `Vec<PtcEffect>`, concrete type, no trait field, so E0709 does not
  apply). One parallel loop covers every effect: the global index range is the concatenation of the effects' pools,
  cut in chunks of `PTC_GRAIN = 1024`. A chunk that straddles two effects runs the tail of one stack and then the head
  of the next. Each particle is written only by its own chunk.
- The tick of a world: (1) the wind `step`, serial; (2) births of every effect, serial, in effect order; (3) the
  parallel update; (4) events then `compact`, serial, effect by effect.
- **Below about 4 000 live particles the update runs on the calling thread** (`runSerial`). Waking the pool costs
  tens of microseconds, which is more than 4k particles cost to update. The result is identical either way: that is
  the kernel contract of `core/jobs/kernel`.
- The kernel reaches worker threads as a `Shared<RangeKernel>`. Until F10 is fixed, `ptc_world.axle` carries the
  never-called launch of `Shared<PtcWorld>` that `games/blockland/src/app/mc_env.axle` uses, so the refcounts of what
  it holds are atomic.
- **Fixed tick with interpolation.** The simulation runs at the game's `FixedStep` (60 Hz in dusk, 20 or 60 in
  blockland). The renderer draws `q + (p - q) α` with `α = FixedStep.alpha()`, so sprites move smoothly at any frame
  rate and the simulation never sees a frame time.

## 3. Rendering particles in the CPU ray tracer

### 3.1 The two options

| | (a) splat after the trace | (b) intersect in the ray walk |
|---|---|---|
| Where | a frame stage after `Resolve` and `Rays`, before `Display` | inside every tracer's DDA (`dusk`, `blockland`, `lumen`: three walks) |
| Extra structure | a list of projected squares, binned by row band | a particle grid rebuilt each frame (10k inserts, ~50 µs) |
| Primary cost | 15 ns a particle + 3 ns a covered pixel | +0.5 to 1 ns a DDA step for the grid test (13-20 steps a primary ray in dusk) plus ~10 ns a candidate: +10-20 % of the 96 ns walk, about 3.5 ms of CPU a frame at 640 × 360 |
| Secondary rays | none (reflection is a mirrored splat, §3.5) | the same again for every mirror and water ray |
| Temporal history | untouched: sprites are drawn over the resolved picture each frame | the particle is in the sample and is accumulated; a moving one smears over 8+ frames unless it gets a special id and no history, and then it is noisy |
| Exact | occlusion against the scene to the pixel; no particle in mirrors or refraction | reflections, refraction, mirrors |
| Coupling | one stage any program adds | every tracer and every one of its specialised walks changes |

**Recommendation: (a).** Its cost scales with what is drawn, not with every ray of the frame. It leaves the tracers
alone. It sidesteps the temporal problem entirely, and the "pixel-art over a soft path-traced world" contrast is
exactly the look asked for. (b) would be reconsidered only for emissive particles seen in mirrors, if that ever
matters.

### 3.2 Files and stages

`src/render/sprites/` (layer 5):

| File | Owns |
|---|---|
| `sprite_atlas.axle` | `SpriteAtlas`: 8 × 8 RGBA sprites, their 4/2/1 levels, painted from text |
| `sprite_view.axle` | `SpriteView`: the frame's projected squares (SoA) and the row-band bins |
| `sprite_splat.axle` | the per-band splat: cutout, dither and additive, plus the water mirror |

In dusk's `LumenStage` list, two stages are added after `Rays` (or after `Resolve` when the shafts are off):

```
Trace → Temporal → Filter ×3 → Resolve → RaySky → RayMarch → Rays → SpriteProject → [bin, serial] → Sprites → Display
```

- **SpriteProject**, parallel over particle ranges (`rows()` answers ⌈n / 256⌉). For each particle it interpolates
  the position, then calls `LumenCamera.project` (depth along the view axis, as the frame uses). It culls anything
  behind the eye or off-screen, sets the edge `s = size / (z · 2 halfH) · h` pixels, and snaps the centre to the
  pixel grid. It picks the sprite level (8, 4, 2 or 1 texels, the largest with no more texels than `s`), so a
  far sprite shows its mean colour instead of flickering between texels. It applies the fog of the frame's
  depth-only aerial perspective (one value a particle), and for lit effects reads the program's light at the centre
  (one sample, ~30 ns est.). Below one pixel, the sprite becomes one pixel with its coverage scaled by `s²`. Additive
  sprites keep their energy that way; cutout ones turn into dither.
- **bin**, serial counting sort: band = `y / 8`, 45 bands at 360 rows. Each band lists, in pool order, the sprites
  whose rectangle touches it. That takes 3 ns a sprite plus 4 B an entry.
- **Sprites**, parallel over bands. Each band first clears its rows of `spriteDepth` (one `f32` a pixel), then for each
  of its sprites, for each pixel of the rectangle inside the band:

```axle
let zScene : f32 = (pos[3i] - ex) * fx + (pos[3i+1] - ey) * fy + (pos[3i+2] - ez) * fz;   // view-axis depth
if (zs - bias >= zScene) { continue; }                     // behind the world (bias: half the sprite's size)
let tex : i32 = level.texel(u, v);                         // nearest: crisp pixel art
if (blend == Cutout || blend == Dither) {
    if (alpha(tex) * ca < cutFor(blend, x, y, seed)) { continue; }   // Dither: 4 × 4 Bayer threshold
    if (zs > spriteDepth[i] || (zs == spriteDepth[i] && id > spriteId[i])) { continue; }  // nearest wins, ties by index
    spriteDepth[i] = zs;   spriteId[i] = id;
    put(hdr, i, rgb(tex) * colour);                        // replaces the scene
} else {                                                   // Additive: glowing things
    if (zs > spriteDepth[i]) { continue; }                 // hidden by an opaque sprite in front
    add(hdr, i, rgb(tex) * colour * alpha(tex) * ca);      // summed in pool order: same bits every run
}
```

  Cutouts are drawn before additives in each band, so a glow behind a leaf is hidden and a glow in front of it adds.
  Each pixel belongs to one band, and the band visits its sprites in pool order, so the result is the same on any
  number of threads. Depth ties are broken by particle index, so for cutouts it does not even depend on the order.

### 3.3 Interaction with the temporal accumulation

The history sets (`FrameSet even/odd`) are written by `Temporal` from `cur`, and `hdr` is rebuilt from them by
`Resolve` every frame. Writing sprites into `hdr` afterwards therefore leaves the history untouched:

- **No ghosting.** A sprite is exactly where it is this frame, and the scene behind it keeps converging, so when the
  sprite moves on the background is already clean.
- **No temporal antialiasing on sprites.** Their edges are hard pixel steps. For pixel art that is the style, not a
  defect. Sub-pixel sprites become coverage (§3.2) instead of popping in and out.
- **A settled picture with live particles.** Today `pass()` stops drawing once the camera is still and the history
  is full. With particles alive, dusk takes a copy `base` of `hdr` after `Rays` on the frame the picture settles.
  Each later frame restores the bands touched by the previous frame's sprites from `base`, then runs only
  `SpriteProject`, `Sprites` and `Display`. That is about 1.5 ms of wall time instead of a full frame of tracing.
  The copy costs 2.7 MB at 640 × 360.

### 3.4 Bloom, exposure, pixel art

- **Bloom.** `Display`'s `Bright` pass reads `hdr`. An ember of radiance 20-60 (lit ground is about 1) therefore
  blooms like a lamp, capped by `BLOOM_CEILING`. Nothing new is needed. The ramp's `gain` is the knob that sets how
  much an effect glows.
- **Exposure.** `adapt` meters `hdr` with the sprites in it, so a screen full of embers dims the picture slightly.
  That is what an eye does, and it is kept.
- **The atlas** stores each sprite as 8 × 8 texels plus box-averaged 4 × 4, 2 × 2 and 1 × 1 levels: 85 texels of
  linear premultiplied RGBA `f32`, 1.4 KB a sprite, 87 KB for 64 sprites. A sprite is painted from one string of
  eight rows separated by `/`, with a palette of up to 7 sRGB colours. The string is read once at load, never in a
  loop (R3). One string, not a `string[]`, keeps clear of the generic-container rule.

```axle
atlas.paint(SPR_EMBER, "......../...11.../..1221../.123321./.123321./..1221../...11.../........",
            SpritePalette { c1: 0x601008, c2: 0xFF7020, c3: 0xFFF0A0 });
```

### 3.5 Reflections in water

An effect may set `reflect` on its look. Only additive effects (embers, portal, fireflies) have a reflection worth
drawing: a lit cutout's reflection is 2-6 % of a dim colour, and is skipped. For each reflecting sprite above the
water plane `y = h`, `SpriteProject` also projects its mirror point `(x, 2h - y, z)`:

- the mirrored sprite writes only to pixels whose surface id is the program's water id (`WORKER_WATER` in dusk);
- it is weighted by Schlick's Fresnel for the angle of the view ray to the mirror point (one value a sprite);
- it is stretched vertically by `1 + 4 σ_slope` and dimmed by the same factor, where `σ_slope` comes from the wind's
  mean speed (Cox and Munk, as `LuxOcean` uses). Rough water draws a glow as a column, which is the classic look of
  lights over a harbour.

It costs the same per pixel as a direct sprite, and only reflecting effects over visible water pay it. Particles
under the water surface are hidden by the depth test (the water pixel's `pos` is the surface). Drawing them through
the surface is not done.

### 3.6 Light on lit particles

A lit (non-emissive) sprite takes the light at its centre once a frame: in dusk, the light volume the shading reads
plus the sun's visibility if a shadow cache is at hand; in blockland, the block and sky light of its cell, which is
the light Minecraft gives a particle. The program fills `SpriteView.light` (3 floats a sprite) in a loop of its own
after `SpriteProject`. The library defines no trait for it, so no trait needs an implementor here. Particles do not
light the world: a fire's light is a lamp.

## 4. Worked examples

Each is the whole of what a game author writes for the effect. `atlas`, the `SPR_*` and `FX_*` constants are the
game's.

**Nether portal motes**: purple specks drawn in from a disc around the portal and spiralling into its plane, fading.

```axle
// Portal motes: born on a disc 2.2 m round, up to 1.2 m before and behind the portal, pulled to its centre line
// with the angular momentum of a drain, swallowed at the centre.
fn fxPortal(atlas : SpriteAtlas) : PtcEffect {
    let fx : PtcEffect = new PtcEffect(PtcLook::glow(atlas.find(SPR_MOTE)), 4096, FX_PORTAL_SEED);
    fx.birth(PtcBirth {
        shape: PtcShape::Disc,          // about the emitter's axis: the portal's normal
        hx: 2.2, hy: 1.2,               // radius, depth either side
        life: 1.8, lifeSpread: 0.6,
        size: 0.09, sizeSpread: 0.03,
        rate: 45.0,
    });
    fx.add(PtcModule::spiral(0.8, 1.6, 2.5, 5.0));   // inward m/s, swirl m²/s, pull to the plane /s, blend /s
    fx.add(PtcModule::curl(0.5, 1.5));               // restless, never a perfect spiral
    fx.add(PtcModule::killInside(0.12));
    fx.add(PtcModule::colour(fx.ramp(PtcRamp::three(0xF0C8FF, 0xA040F0, 0x3A0A80, 5.0))));
    fx.add(PtcModule::size(fx.curve(PtcCurve::shrink(1.0, 0.25))));
    fx.add(PtcModule::flicker(0.3, 8.0));
    fx.look.reflect = true;
    return fx;
}
// Per portal block, once, when the chunk loads:
//     portals.emitter(mcCellKey(cell), PtcPlace::facing(centre, normal));
```

The spiral relaxes the velocity toward `-r̂ · inward + t̂ · swirl / max(r, r0) - n̂ (n̂·d) · pull`. The swirl term goes
as `1/r`, so the motes speed up as they close in, as water does in a drain. `r0 = killInside` keeps the divide
guarded.

**Embers**: rising from a fire on their own heat, then carried off by the wind and fluttering.

```axle
fn fxEmbers(atlas : SpriteAtlas) : PtcEffect {
    let fx : PtcEffect = new PtcEffect(PtcLook::glow(atlas.find(SPR_EMBER)), 2048, FX_EMBER_SEED);
    fx.birth(PtcBirth {
        shape: PtcShape::Box, hx: 0.3, hy: 0.1, hz: 0.3,
        dirY: 1.0, cone: 0.35, speed: 1.2, speedSpread: 0.5,
        life: 2.5, lifeSpread: 1.0,
        size: 0.06, sizeSpread: 0.02,
        rate: 12.0,
    });
    fx.add(PtcModule::buoyancy(2.4));          // hot air lifts, less as it cools
    fx.add(PtcModule::wind(1.4, 1.0));         // the air takes them within a second, gusts and all
    fx.add(PtcModule::curl(1.5, 2.0));         // the flutter of small eddies, 0.5 m across
    fx.add(PtcModule::gravity(0.5));           // the cold ash sinks a little
    fx.add(PtcModule::collide(0.2, 0.6));
    fx.add(PtcModule::colour(fx.ramp(PtcRamp::three(0xFFF0A0, 0xFF7020, 0x601008, 9.0))));
    fx.add(PtcModule::size(fx.curve(PtcCurve::shrink(1.0, 0.4))));
    fx.add(PtcModule::flicker(0.45, 6.0));
    fx.look.reflect = true;
    return fx;
}
```

**Falling leaves**: from a canopy, slowly, going where the air goes, zigzagging, then lying on the ground.

```axle
fn fxLeaves(atlas : SpriteAtlas, tint : i32) : PtcEffect {
    let fx : PtcEffect = new PtcEffect(PtcLook::lit(atlas.find(SPR_LEAF_0)), 1024, FX_LEAF_SEED);
    fx.birth(PtcBirth {
        shape: PtcShape::Box, hx: 2.0, hy: 1.0, hz: 2.0,      // the crown
        life: 9.0, lifeSpread: 3.0,
        size: 0.14, sizeSpread: 0.03,
        rate: 0.6,
    });
    fx.add(PtcModule::gravity(1.2));
    fx.add(PtcModule::wind(2.5, 1.0));         // strong coupling: terminal fall 1.2 / 2.5 = 0.5 m/s
    fx.add(PtcModule::sway(0.7, 0.6));         // the side-to-side of a falling leaf, its own phase
    fx.add(PtcModule::collide(0.0, 1.0));
    fx.add(PtcModule::settle());               // on the ground it stays until its life is out
    fx.add(PtcModule::colour(fx.ramp(PtcRamp::solid(tint, 1.0).fadingOut(0.1))));
    fx.add(PtcModule::spriteCycle(SPR_LEAF_0, 4, 3.0));   // four tumbling frames, three a second
    return fx;
}
```

The wind's coupling and gravity make a terminal velocity `g / rate` relative to the air. With these numbers a leaf
falls at half a metre a second and drifts at the speed of the wind. No extra "leaf physics" is needed.

**Splashes on water**: droplets thrown up where something meets the water, falling back, gone on touching it.

```axle
fn fxSplash(atlas : SpriteAtlas) : PtcEffect {
    let fx : PtcEffect = new PtcEffect(PtcLook::dither(atlas.find(SPR_DROP)), 4096, FX_SPLASH_SEED);
    fx.birth(PtcBirth {
        shape: PtcShape::Point,
        dirY: 1.0, cone: 0.6, speed: 2.6, speedSpread: 1.0,
        life: 1.2, lifeSpread: 0.3,
        size: 0.07, sizeSpread: 0.02,
        rate: 0.0,                              // bursts only
    });
    fx.add(PtcModule::gravity(9.81));
    fx.add(PtcModule::wind(0.3, 0.5));
    fx.add(PtcModule::dieOnContact(PTC_HIT_WATER | PTC_HIT_SOLID));
    fx.add(PtcModule::colour(fx.ramp(PtcRamp::two(0xE0F0FF, 0xA8C8E8, 1.0).fadingOut(0.3))));
    return fx;
}
// Gameplay: a block dropped in the lake.        splash.burst(blockKey, at, 10);
// Or rain feeding it:                            rain.onContact(PTC_HIT_WATER, splash, 3);
```

## 5. Budget

The frame of reference is dusk at 640 × 360 internal, 23 threads, about 13 ms a frame (75 fps, handbook 3.13).
**Target: particles and wind together under 0.3 ms of wall time a frame and 3 MB.** All numbers est., for 10k live
particles with every op of §2.3 enabled on all of them, which is more than any real stack.

| Work | ns a particle | 10k, one thread | 23 threads (wall) |
|---|---|---|---|
| births (serial, ~85 a tick at 2 s lives) | 40 a birth | 3.4 µs | 3.4 µs |
| age + remember | 0.6 | 6 µs | |
| gravity / buoyancy | 0.1 / 0.3 | 4 µs | |
| wind (gust, veer, profile) | 6 | 60 µs | |
| curl turbulence | 12 | 120 µs | |
| attract / spiral / sway | 2 / 2.5 / 2 | 65 µs | |
| integrate | 0.5 | 5 µs | |
| collide (3 window reads) / settle / die on contact / kill inside | 6 / 1 / 3 / 1 | 110 µs | |
| colour / size / sprite / flicker | 2.5 / 1 / 0.8 / 2 | 63 µs | |
| **update, all ops** | **≈ 44** | **≈ 0.44 ms** | **≈ 0.03 ms** (10 chunks) + dispatch |
| events + compact (serial, ~85 deaths) | 1 scanned + 25 a death | 12 µs | 12 µs |
| `WindSway` table | | 25 µs | 25 µs |
| **SpriteProject** (+30 for lit) | 15 (45) | 0.15 (0.45) ms | 0.02 ms |
| bin (serial) | 3 | 30 µs | 30 µs |
| **Sprites**, 12 covered px a particle est. | 3 a pixel | 0.36 ms | 0.03 ms (45 bands) |
| sprite depth clear | 0.1 a pixel | 23 µs | 2 µs |
| **total** | | **≈ 1.5 ms of CPU** | **≈ 0.15 ms** |

A typical stack (embers: 8 ops) costs about 26 ns a particle, not 44. Dispatching the pool costs about 5 µs a worker
message (`core/jobs/pool` header), which is why updates under 4k particles stay on one thread.

| Memory | |
|---|---|
| pools, 10k × 88 B | 0.86 MB |
| projected sprites, 10k × 36 B (rect, depth, colour, level, flags) + bin entries | 0.40 MB |
| `spriteDepth` + `spriteId`, w × h × 8 B at 640 × 360 | 1.84 MB (7.4 MB at 1280 × 720) |
| atlas, 64 sprites | 87 KB |
| wind: gust (moved), curl, profile, sine, sway | 64 + 384 + 1 + 32 KB |
| `PtcSolids`, 64 × 32 × 64 `i8` | 128 KB |
| **total** | **≈ 3.8 MB** (+2.7 MB for the settled-picture `base` copy, §3.3) |

`spriteId` can be dropped (and the total falls to 2.9 MB) if ties are broken by pool order instead. Pool order is
deterministic too, but then a cutout's result depends on the order of the bins. Keep it until it is measured.

## 6. Tests

Three suites, each a `pub class <Area>Suite` with `static fn run(mut c : Checks)`, called from `tests/src/main.axle`:
`WindSuite` (`tests/src/sim_wind.axle`), `ParticleSuite` (`tests/src/sim_particles.axle`) and `SpriteSuite`
(`tests/src/render_sprites.axle`). Free helpers are prefixed `wnd*`, `ptc*` and `spr*` per the top-level name rule.

| Suite | Check | How |
|---|---|---|
| Wind | same seed, same tables; other seed, other tables | FNV-1a of the table bytes |
| Wind | gust table is the ocean's | the moved bake against a copy of `luxoGustTable` kept in the test, bit for bit |
| Wind | continuity in space | 10 000 samples 1 cm apart on a random line, `|Δv| ≤ L · 1 cm` with `L` the tables' Lipschitz bound |
| Wind | no seam | samples at `period - ε` and `period + ε` (gust 1 024 m, curl 32 m) agree within 1e-5 |
| Wind | continuity in time | `frame(1)` of tick T equals `frame(0)` of tick T+1; `|v(t+dt) - v(t)|` bounded |
| Wind | divergence-free turbulence | central-difference divergence of the curl table, RMS under 5 % of RMS `|∇C|` |
| Wind | eased weather | after `setWeather(target, 2 s)` and 120 ticks at 60 Hz, mean = target; direction never turns more than the shorter arc |
| Wind | offsets stay small | after 10⁶ ticks the wrapped offsets are inside one period, and a sample matches a fresh field stepped the same way |
| Particle | determinism across threads | 600 ticks of the four §4 effects, FNV of every array, on 1, 3 and 8 workers and `runSerial`: equal |
| Particle | swap-remove order | 8 particles, kill {1, 2, 7}: expect slots `[0, 6, 5, 3, 4]` exactly, and the same twice |
| Particle | no particle lost | sum of `seed` over live ones = sum born - sum killed, after a random kill pattern |
| Particle | reseed independence | emitter A's births at tick T are identical with or without emitter B, and with ticks 0..T-1 skipped |
| Particle | exact rate | births over N ticks = `⌊r N dt⌋`, also across a pause and resume |
| Particle | capacity | births past capacity are refused and counted; array lengths never change |
| Particle | gravity | `vy` after n ticks = `-g n dt`; position equals the semi-implicit Euler sum |
| Particle | wind coupling | in a steady wind, `|v - w|` falls by `(1 - k)` a tick; terminal fall `g / rate` within 1 % |
| Particle | spiral | with `inward > 0`, the distance to the axis decreases every tick; motes reach `killInside` |
| Particle | collide | dropped on a solid floor from 10 heights, never inside a solid cell; `settle` leaves `v = 0` |
| Particle | ramps | colour at `t = 0` and `t → 1` equals the ramp's ends; size curve likewise |
| Particle | events | a raindrop on water makes exactly `n` splash births at its contact point, next tick |
| Particle | rebase | rebasing at a tick changes no world position by more than one `f32` rounding |
| Particle | interpolation | display position at `α = 0` is `q`, at `α = 1` is `p` |
| Particle | solids window | after a recentre by +3 cells, every cell equals a full refill from the source |
| Sprite | depth test | a sprite behind a synthetic wall changes no `hdr` byte; in front, it writes its rectangle |
| Sprite | determinism across threads | a 1 000-sprite scene on synthetic buffers, `hdr` FNV equal on 1, 3 and 8 workers |
| Sprite | cutout ties | two sprites at equal depth: the lower index wins, whatever the bin order |
| Sprite | coverage | a sprite of edge `s` pixels covers exactly `s²` pixels; a sub-pixel additive one adds `s²` of its energy |
| Sprite | level choice | a far sprite shows its 1 × 1 mean; the four levels average to the same mean |
| Sprite | water mirror | writes only to pixels with the water id; zero when the sprite is below the water |
| Sprite | history untouched | after `Sprites`, the frame's history sets are bit-identical to before |

A bug fixed gets a check that failed before the fix (CLAUDE.md). Bench numbers go in the handbook chapter, not in the
suites.

## 7. Implementation plan

Each step builds, passes `tools/fmt.sh --check`, the engine suites and `tools/examples.sh`, and records its measured
cost against §5.

1. **Noise to core.** Move the `ln*` functions to `src/core/math/noise.axle` and update the `use` lines. Dusk's,
   lumen's and blockland's goldens must be unchanged.
2. **`Pcg32.reseed`.** Add it with a check that `reseed(s, t)` gives the same sequence as `new Pcg32(s, t)`.
3. **Wind, without turbulence.** `src/sim/wind/wind_field.axle` and `wind_tables.axle`: weather, ease, clock, gust,
   veer, profile, `sample`, `gust`, `mean`, `frameFrom`. Add `WindSuite` (all but divergence) and export from
   `src/lib.axle`.
4. **Turbulence.** The curl table, its divergence check and the cost of `sample`, measured.
5. **Water on the shared wind.** Split `LuxWind` into `WindWeather` and `LuxWaterResponse`. `LuxOcean` reads
   `WindField.gust` and `mean`, and dusk's `LumenEnv` owns a `WindField` stepped by the clock. `lux_ocean` checks
   must pass, dusk's goldens are re-recorded once, and the water's cost a pixel is re-measured (expect no change).
6. **Pool and births.** `ptc_pool`, `ptc_birth`, `ptc_effect` with age, integrate and compact only. Add the
   `ParticleSuite` checks for swap-remove, rate, reseed, capacity and interpolation.
7. **Forces and looks.** `ptc_module` and `ptc_ops` for Gravity, Buoyancy, Wind, Curl, Attract, Spiral, Sway,
   Colour, Size, SpriteCycle and Flicker, with one check each. Then `PtcWorld : RangeKernel` with the F10 launch and
   the determinism check across thread counts, timed per op.
8. **Collisions and events.** `ptc_solids` (with `PtcSolidSource`, a trait taken as a parameter only, and its library
   implementor `PtcFlatSolids`: a floor and a water level, used by the tests), then Collide, Settle, DieOnContact,
   KillInside and `onContact` links, with their checks.
9. **Sprites.** `src/render/sprites`: the atlas with text painting, `SpriteProject`, bin, and `Sprites` for cutout,
   dither and additive. `SpriteSuite` runs on synthetic `hdr`/`pos`/`sid` buffers, so no tracer is needed.
10. **Dusk.** Add the two stages after `Rays`, embers on the harbour lamps, leaves from a tree, splashes when the
    camera's bench drops a stone. Measure `--bench` before and after, and write handbook chapter
    `render/15-particles.md` with its complexity entries.
11. **Mirror in the water** for reflecting effects (§3.5); check it in `SpriteSuite`.
12. **Settled-picture frames** (§3.3): `base`, band restore, sprites-only frames, measured.
13. **Blockland.** Portal motes on portal blocks, the leaf sway table read by the leaf shader, falling leaves, a
    `PtcSolidSource` over the chunk store, light at the cell; check it on the game's suites.
14. **Later, separately:** drag on `kinetic` bodies, cloth nodes, flat ripple sprites (a square lying on the water,
    inverse-mapped per pixel), crossfaded ocean spectra when the weather turns.

Each step is a few hundred lines at most, and no step leaves the tree broken. Steps 1-5 are useful even if the
particles wait: the water and the coming foliage share one wind from step 5 on.
