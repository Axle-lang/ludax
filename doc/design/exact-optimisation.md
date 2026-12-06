# Exact optimisation — the same picture, bit for bit, for less work (2026-11-24)

Status: partly applied: the changes marked "Applied" below are in the code (handbook 3.12 to 3.17 and the November log record them); the rest is research. Request: "how do we reproduce the same result, really the same, with fewer
instructions and computation and better memory?" Read for it: `AXLE_COMPILER_FINDINGS.md`, handbook 1.4, 2.1, 3.8,
3.12 to 3.16, the November log, and the hot code of `examples/rendering/dusk`, `src/render/pathlight`,
`src/render/lux`. Every gain below is an **estimate** from the measured unit costs (dusk `--prof`, Ryzen 9 9900X) and
from counting operations, to be replaced by a measurement before and after, as handbook 1.3 §4 asks.

Conversions used: the computed picture is 640 x 352 = 225 280 pixels and the trace scales about 11 times on 23
threads (486 ns a pixel, 10 ms a frame), so **10 ns a computed pixel is about 0.2 ms a frame**. The output is
1920 x 1056 = 2 027 520 pixels and the output passes were quoted at 23 times (35 ns, 3 ms), so **1 ns an output pixel
is about 0.09 ms a frame**.

## 0. What "identical" means here, and three corrections to the premises

**Bit-exact** means the same IEEE operations on the same values in the same order: a hoist, a removed
recomputation, a table holding the very values the code computed, a memo of a pure function, another memory layout of
the same values. Three things can still break it and each item says whether it applies:

1. **F2 (contraction).** On the default target (portable x86-64, SSE2, no FMA: F1) `contract` cannot fuse anything, so
   a hoist is bit-exact. With `--target-cpu native`, LLVM may fuse `a * b + c` into one `vfmadd`; hoisting the product
   `a * b` into a table removes that choice and can change the result by half an ulp per op, the same latitude F2
   already gives between two targets. Rule: hoist whole sub-expressions, or hoist *factors* (`cos(angle)`, `drift`)
   and leave the product where it was. The golden fingerprints are per target anyway.
2. **F3 (division traps).** Never hoist a division above the branch that makes its divisor non-zero.
3. **The sign of zero.** `a + (b - a) * 0` is `a` except that `-0` may become `+0`; a separable `min` may pick `-0` or
   `+0`. Where an item can only differ in the sign of a zero it says so: the displayed words cannot differ (every
   path to a word clamps at `+0`), the HDR hash can.

Corrections to what was assumed:

- **The two `FrameSet` histories are not unused when upscaling.** `accumulateUpscaled` sets `limit = 1`, and
  `frameFold` blends with `alpha = 1 / (min(count, limit) + 1) = 1/2`: the computed picture is an exponential average
  that gives each new sample half the weight, and its older samples were taken at other Halton offsets. Dropping the
  sets changes every pixel. It also contradicts handbook 3.16 §3 ("the computed picture keeps no history of its own"): either the doc or
  `limit = 1` is wrong. That is an owner's decision and it is in §3 (V1), not in the exact list.
- **`--golden` never runs the upscaled path.** It renders at scale 1, so `LuxUpscale`, the `!half` branch of
  `composeWords`, `bloomFrom` and the meter at output size are not covered. Nor is an eye under the water, nor a running
  clock. Those checks come first (§4).
- **Fusing the upscale into the composition cannot be exact.** The composition needs this frame's exposure, which the
  meter takes from the whole upscaled picture *after* the particles are splatted into it, and the sharpen reads the
  rows above and below. Any fusion uses last frame's exposure (§3, V7).

Where the trace's 486 ns a pixel go (viewpoint 1, one thread; 3.13 §5 and the prompt's numbers):

| Part | ns a pixel, averaged over all pixels |
|---|---|
| water branch (28 % of pixels) | 207: mirror call 95, ray to the bed 28, the bed's shading 67, wave normal 17 |
| primary walk | 43 (7.5 ns a step) |
| everything else: surface shading, sky pixels, fog | about 236 |

The walk is a tenth of the trace and 3.13 §6 shows it cannot be shortened under the bit-exact rule; everything below
is shading, sky and post.

## Applied (2026-11-24), each kept under the pinned fingerprints (dusk selftest: picture, underwater, upscaled; the 78 `regress_*` checks)

| # | Change | Measured |
|---|---|---|
| 6 | water: prefiltered sky and its roughness only where read | pins unchanged |
| 7 | no mirror traced at depth 1 | mirror rays 0.129 → 0.063 a pixel; trace 10.0 → 9.0 ms (one run, before the machine got noisy) |
| 8 | no cloud shade or caustic in the baked shadow (reflections, the bed) | pins unchanged, underwater pin checked against a build without the change |
| 9 | split-sum terms prepared once (`lumenShadeCorePrepared`) | pins unchanged |
| 2 | upscaler: fields in locals, the kernel's two common radii once | regress and pins unchanged |

## 1. The exact list, ranked

Ranked by expected milliseconds saved a frame at 1080p upscaled, then by risk. "ns/px" is per computed pixel, one
thread, unless said otherwise.

| # | Change | Expected gain | Risk |
|---|---|---|---|
| 1 | Cloud noise: a lattice memo per worker | −30 to −50 ns/px (≈ −0.6 to −1.0 ms) | low-medium |
| 2 | Upscaler: fields in locals, column and row terms once, radius once | −0.7 to −1.0 ms | low |
| 3 | Light volume read: bricks once, weights once, sums in locals | −20 to −30 ns/px (≈ −0.5 ms) | low |
| 4 | Composition at output: column tables, choices without branches | −0.5 to −0.7 ms (to measure) | medium (R10) |
| 5 | Exposure meter's logarithms on the pool | −0.4 to −0.7 ms of serial time | low |
| 6 | Water: the prefiltered sky asked for and thrown away | −20 to −25 ns/px (≈ −0.45 ms) | none |
| 7 | A mirror ray traced and thrown away at depth 1 | −10 to −30 ns/px (≈ −0.4 ms) | none |
| 8 | No cloud shade or caustic where the baked sun is zero | −5 to −20 ns/px | none |
| 9 | The split-sum terms prepared once, not twice | −12 to −15 ns/px | none |
| 10 | Light under the water: per-frame constants, one exponential once | −10 to −15 ns/px | low |
| 11 | Sun and moon as lights: three sines and a root per point, once | −8 to −12 ns/px | low |
| 12 | The ocean's sample: per-frame trig, divisions, fades once | −6 to −9 ns/px | low |
| 13 | Memory: the display buffer the upscaled path never reads | −24 MB | low |
| 14 | Memory: the upscaler's distances read from the computed picture | −16 MB | medium |
| 15 | Memory: bloom levels sized to their source | −12.6 MB | low |
| 16 | Memory: the shell index bricked, the block grid trimmed | about −36 MB | medium |
| 17 | Memory: account by owner, then order the start-up | up to −300 MB (hypothesis) | low |
| 18 | One pass for temporal, resolve and shafts when the filter is off | −0.1 to −0.2 ms | low-medium |
| 19 | Camera rays: column and row terms once, no random draws at zero jitter | −3 to −6 ns/px | low |
| 20 | Cloud deck's light: per-frame terms | −0.05 ms | none |
| 21 | Shafts per pixel: row and column terms once | −0.05 to −0.1 ms | none |
| 22 | Upscale boxes: integer clamps | −0.05 ms | none |
| 23 | Atlas: a texel read and thrown away | −1 to −2 ns a hit | none |
| 24 | Investigate: reference counts on per-call bindings of shared classes | unknown | none |

If the estimates hold, the trace goes from 486 to about 340-370 ns a pixel (10 to about 7.3 ms), the upscale from 3 to
about 2.1 ms, the display from 5.2 to about 4 ms: a 1080p frame from about 18 to about 13.5 ms, and about 90 MB less
memory, every displayed bit unchanged.

---

### 1. Cloud noise: a lattice memo per worker

- **Where:** `src/render/pathlight/pathlight_noise.axle:lnValue2`, as called by `lnFbm2` and `lnFbm2Soft` from
  `pathlight_cloud.axle:lumenCloudCover` / `lumenCloudCoverOver`; reached by `pathlight_shade.axle:lumenCloudShade`
  (from `lumenBody`, dusk `shade.axle:lumenSimpleSurface`, `lumenImmersedSurface`) and by
  `pathlight_sky.axle:LumenSky.veil` (sky pixels and every mirror ray that misses: cover, then thickness toward the sun).
- **What changes.** A 5-octave call hashes 4 lattice corners an octave: 20 SplitMix finalisations (`lnHash`: four
  64-bit multiplies, then `hashMix`). Shading points of neighbouring pixels map to deck points less than a lattice cell
  apart (the cell is 91 world cells at octave 0, 5.3 at octave 4; at dusk a step of 0.1 cell in height moves the deck
  point by about 2 cells along the sun). Add a class `LnLatticeMemo` owned by each `LumenWorker`: one slot an octave
  holding `(ix, iz, seed)` and the four corner values; `lnValue2Memo` compares the key and reuses the four floats, or
  hashes and stores them. The fade and the two lerps run as before. Slots are scalar fields or one `f32[]`/`i32[]`
  made once (no `T[N]`); the memo lives in the worker, which is made inside `runRange`, so it never crosses a thread.
- **Why identical.** Bit-exact: the corners are a pure function of `(ix, iz, seed)`; a hit returns the floats a miss
  would compute, and everything after is the same arithmetic. The inputs never change, so the memo needs no reset (R7).
- **Gain.** 51 to 54 ns a call; the hashes are most of it, and octaves 0 to 2 hit nearly always: expected 15 to 25 ns.
  About 1.5 calls a pixel (lit surfaces' sun, surfaces in reflections, the bed, sky pixels' cover and thickness,
  mirror misses): −30 to −50 ns/px, −0.6 to −1.0 ms a frame. The cloud cover of the gust table and the portal's
  fields (`src/core/field/lux_noise`) can take the same memo.
- **Risk.** Plumbing through functions blockland shares: add `…Memo` variants and keep the old ones (they become the
  reference of the check). `--prof` cannot see the gain: its inputs wander on purpose.
- **Test.** `PathlightNoiseSuite`: 100 000 points on random walks with random jumps (negative coordinates, points
  exactly on lattice lines, every seed in use), `lnFbm2Soft` with and without memo at 0, 3 and 5 octaves and several
  `finest`: equal bit patterns (FNV-1a over the words, as `goldenHash`). A new `--prof` line "cloud shade, row walk"
  measures the hit rate. Golden fingerprints unchanged.

### 2. Upscaler: fields in locals, column and row terms once, the kernel's radius once

- **Where:** `src/render/lux/temporal/lux_upscale.axle:LuxUpscale.rows`.
- **What changes.**
  - R4: `self.ow`, `self.oh`, `self.box` and `self.fresh` are read inside a loop that stores through `out` and
    `outState`, so they are loaded again for every pixel. Bind them to locals, as `composeWords` does.
  - Per column (for the frame's `jx`): `rx`, `ci` (the float clamp and the conversion), `fi`, `i0`, `su`, and
    `(ox + ½) · invOw`; per row the same in y. Filled once a frame into `ow` and `oh` entries before the pass (one
    thread, a few microseconds).
  - `narrow` is a frame constant. `invReach = 1 / reach` is a division a pixel, but it takes two values for most
    pixels: `trust = 1` once `count >= 8` (a converged or moving-but-held history), and `reach = 1` when `count = 0`.
    Precompute both with the same expression; divide only for `0 < count < 8`.
  - `dx = i - fi` takes two values a column, `dy` two a row.
- **Why identical.** Bit-exact on the default target: the same expressions, computed once. On an FMA target,
  `(ox + ½) · invOw + motion[m]` and `dx · dx + dy · dy` may be fused in the original and not with a stored product
  (F2): store the whole sub-expression or accept the target's latitude.
- **Gain.** From about 35 to 24-27 ns an output pixel: −0.7 to −1.0 ms at 1080p.
- **Risk.** Low. The tables are sized by the output width and only grow, like every buffer of `fit`.
- **Test.** `LuxTemporalSuite`: the old `rows` kept as a reference; random `low`, `motion` and past pictures, sizes
  that are not multiples (333 x 187 into 1000 x 563), all 16 Halton offsets, `fresh` and not, `count` straddling 0 and
  8: output and state bitwise equal over 32 frames.

### 3. Light volume read: bricks once, weights once, sums in locals

- **Where:** dusk `src/light/lightvol.axle:LumenLight.sample`, `cellAt`, `lvCornerWeight`, `LvSum`.
- **What changes.** Each of the 8 corners recomputes its brick (`brickAt`: two 64-bit multiply-adds), loads its slot
  (bounds-checked), branches twice for its weight and once more for each word. Compute `ix >> 3`, `(ix + 1) >> 3` and the
  same in y and z once; when the three pairs agree (two reads in three: `(7/8)^3`), one slot serves all corners. The
  local offsets per axis once. The weights per axis `{1 - t.x, t.x}`, then the eight `(wx · wy) · wz` in that
  association (what `lvCornerWeight` does: `w = wx; w = w · wy; w = w · wz`). `LvSum`'s twelve fields become twelve
  local `f32` (F14: a struct mutated through a method every iteration is not kept in registers). The corners stay in
  the order k = 0..7 and every sum is added in that order; the `whole` and `inside` rules stay.
- **Why identical.** Bit-exact: the same words for each corner, the same weights by the same operations, the same sums
  in the same order. The removed branches only chose which array the same word came from.
- **Gain.** 42 ns to about 28-30. About 2.3 reads a pixel (the probe of every shaded primary point, of every surface
  seen in a reflection, three for every bed point): −20 to −30 ns/px, about −0.5 ms.
- **Risk.** Low. F13: declare any helper struct above `LumenLight`.
- **Test.** A dusk selftest (it owns the class): 200 000 points, random and on brick boundaries (`8k ± 0.5` exactly),
  outside the world, next to solid cells, in triplet and pooled bricks: every field of the sample bitwise equal to the
  old read. Golden unchanged.

### 4. Composition at the output: column tables, choices without branches

- **Where:** `src/render/pathlight/pathlight_post.axle:LumenPost.composeWords`, the `!half` branch (the bloom comes from
  the computed picture, a sixth of the output: every upscaled frame takes it).
- **What changes.**
  - The bloom's column (`fx`, `x0`, `tx`, two `pkClamp`, the `* 3`) depends on `x` only: a table of `ka`, `kc`, `1 - tx`,
    `tx` filled once a frame. The four weights keep their form `((1 - tx) · (1 - ty)) · kb`.
  - The vignette's `dx` depends on `x` only: a table of `dx · dx` (F2 caveat: `dx · dx + dy2`).
  - `pkWordIndex` branches on `c < 1/16` for each channel and the roll-off on `peak > knee`: both depend on the data
    (a sunset sky crosses them all the time). Compute both sides and select: the select returns the value the branch
    would. R10 says measure: keep it only where it wins.
  - Split the row into `x = 0`, the interior and `x = w - 1`, so the sharpen's test leaves the loop.
- **Why identical.** Bit-exact (with the F2 caveat for `dx · dx`): the same values, chosen instead of branched to.
- **Gain.** From about 46 to 38-40 ns an output pixel: −0.5 to −0.7 ms. Uncertain: time each change alone.
- **Risk.** Medium: R10, selects lengthen chains.
- **Test.** The old loop kept as a reference; random HDR pictures with 0, −0, denormals, `1/16` and `40` plus and minus
  one ulp, peaks at the knee: the same words. The upscaled golden's displayed hash (§4).

### 5. The exposure meter's logarithms on the pool

- **Where:** `pathlight_post.axle:LumenPost.adapt`, called by dusk `session.show` on the main thread while the pool
  waits.
- **What changes.** At 1920 x 1056 the meter reads every sixth pixel each way (56 320 samples) of a 24 MB picture and
  takes an f64 logarithm (`lightLog2`) of each, serially. A pool pass `Meter` (rows of the sample grid) writes each
  sample's `lightLog2(max(lum, floor))` into a 56 320-float array; the main thread adds the array in the same row-major
  order, then the same `exp2`, `pow` and easing.
- **Why identical.** Bit-exact: each term is the same function of the same pixel; the sum is the same sequence of f32
  additions. (Partial sums per row would change the order: not exact.)
- **Gain.** The serial part from about 56 000 x (logarithm 8-12 ns + a strided load) = 0.5-0.8 ms to 56 000 additions
  = 0.05 ms: −0.4 to −0.7 ms of wall time a frame. First time `adapt` alone to confirm.
- **Risk.** It must run after `splat` (the meter reads the sprites too) and needs a `LumenPass` of its own.
- **Test.** `adapt` against the new pass on random pictures and sizes: the same `exposure` bits; the upscaled golden
  prints the exposure's bits.

### 6. Water: the prefiltered sky asked for and thrown away

- **Where:** dusk `src/render/worker.axle:LumenWorker.water`, `waterSurface`.
- **What changes.** `let mut mirror = env.sky.prefiltered(r, rough)` runs for every water hit, then `if (depth < 3)`
  overwrites it with the traced mirror, and the `missed` branch asks for the same `prefiltered(r, rough)` again. Ask
  for it once, only where it is used (depth 3, or a mirror that reached the sky). `waterSurface` computes
  `roughness = lightPow(lost, 0.25)` (an f64 log and exp) for every hit; only those two cases read it: compute it there.
  Optional: when `blur == 0` skip the lerp (exact except that a `-0` channel of the traced mirror could become `+0`).
- **Why identical.** Bit-exact without the option: a pure function evaluated once instead of twice, and not at all
  where its answer was overwritten.
- **Gain.** 47 ns (sharp; near water `rough < 0.18`) to 68 ns, plus the power, about 20 ns: 70-90 ns a water hit at
  depth below 3, about 0.3 a pixel: −20 to −25 ns/px, about −0.45 ms.
- **Risk.** None.
- **Test.** Golden (shot 2 is open water).

### 7. A mirror ray traced and thrown away at depth 1

- **Where:** dusk `worker.axle:LumenWorker.surface`.
- **What changes.** The mirror is traced when `pt.rough < 0.3 && depth < WORKER_MIRROR_DEPTH` (2), then
  `if (depth > 0) return lumenSimpleSurface(...)`, which never reads it. A glass or mirror facade seen in the water or in
  another facade (depth 1) traces a full ray, walks it, shades or sky-reads what it meets, and drops it. Trace only at
  depth 0 (move the `depth > 0` return above the trace).
- **Why identical.** Bit-exact for every pixel: the dropped call only writes `missed` (the caller's `radiance` sets it
  to false right after `surface` returns), `passing` (already 0), `kind` and the ray counters.
- **Gain.** Each dropped ray is a walk (32 steps at 7.5 ns, 3.13 §5) and the shading of its end, 250-450 ns. Part of the
  0.08 smooth-surface mirror rays a pixel are these: −10 to −30 ns/px. Count mirror rays by depth first.
- **Risk.** The `--bench` mirror-ray counts drop (they counted thrown-away rays). `sheet` calls `radiance` without
  setting `self.kind`, so its rays are counted as whatever kind ran last: set it there too.
- **Test.** Golden unchanged; a selftest that a smooth surface met at depth 1 starts no ray of depth 2.

### 8. No cloud shade or caustic where the baked sun is zero

- **Where:** dusk `src/light/shade.axle:lumenSimpleSurface` (surfaces seen in reflections) and
  `lumenImmersedSurface` (the bed). `lumenBody` already returns early on `baked <= 0`; these two do not.
- **What changes.** Call `lumenCloudShade` and `lumenCaustic` (four f64 sines), and under the water the transmittance
  of the sun's path, only when `probe.sun > 0` (`lit.sun > 0`).
- **Why identical.** Bit-exact: with the share `+0` the product `0 · cloud · cos / π · caustic` is `+0` (every factor
  is finite and positive), `sunIrr · +0` is `+0`, and `light + (+0)` is `light` because `light` can no longer hold `-0`
  there: it already holds `block · 0.3`, a sum from integer words.
- **Gain.** About 85 ns (cloud 54, sines about 25, one lane exponential) for every reflected or underwater point in the
  baked shadow, which at sunset is most streets and the bed under the pier and the bridge: −5 to −20 ns/px.
- **Risk.** None.
- **Test.** Golden; a `--bench` counter "points in baked shadow" to see the share.

### 9. The split-sum terms prepared once, not twice

- **Where:** dusk `shade.axle:lumenShade` and `pathlight_shade.axle:lumenShadeCore`.
- **What changes.** `lumenShadeCore` calls `lumenPrepare(dfg, pt, view)` (a DFG table read and `lightPrepare`), and
  `lumenShade` calls it again with the same arguments for the lamps. Return it in `LumenLit` (or take it as an argument
  in a `lumenShadeCoreWith`); blockland keeps its call.
- **Why identical.** Bit-exact: a pure function of the same arguments.
- **Gain.** DFG 12 ns plus about 8: 20 ns for each shaded primary point with lamps on: −12 to −15 ns/px.
- **Risk.** None.
- **Test.** Golden.

### 10. Light under the water: per-frame constants, one exponential once

- **Where:** dusk `shade.axle:lumenImmersedSurface`; `worker.axle:belowSurface`, `immersedView`, `waterSource`;
  `src/render/lux/medium/lux_medium.axle:luxMediumGlow`.
- **What changes.**
  - Per frame (set in `LumenEnv` at the start of `pass`, never during it): the sun refracted into the water,
    `luxRefract(sky.sunDir.negated(), up, 1, 1.333)` (a root, a normalisation, Schlick), its `toSun`,
    `max(toSun.y, 0.05)` and `1 - fresnel`, inside the same `sunDir.y > SHADE_HORIZON` test; `sky.dome.irradiance(up)`
    (nine SH bands); `waterSource(medium, sky.deep)` (three divisions); the medium's `σs / max(σt, ε)` per channel;
    `luxWaterGlow(medium, WATER_UNDER_REACH, source)` (with the eye's depth).
  - `luxWaterGlow(m, d, light)` computes `luxWaterTransmit(m, d)` and every caller computes it again for the same `d`
    (`belowSurface` for `through`, `immersedView` for `hit.t` and `surfaceAt`): a `luxWaterGlowFrom(keep, light)` that
    takes the transmittance.
  - `immersedView` at depth 0 computes `under = luxWaterGlow(REACH)` and always overwrites it (`depth < 1`).
  - The bed's two transmittances (`depth` and `path`) in one `f32x8` call, lanes 0-2 and 3-5.
- **Why identical.** Bit-exact: the same function of the same inputs evaluated once; `f32x8` lanes are independent,
  so a value's lane does not change it; the divisions stay behind their guards.
- **Gain.** About 40-50 ns a bed point (refraction about 12, SH about 8, divisions about 10, duplicate exponentials
  about 12): −10 to −15 ns/px at viewpoint 1, all pixels when the eye is under the water.
- **Risk.** Low: the constants must follow the sky (`glide` moves the sun every frame under a running clock).
- **Test.** Golden; an underwater golden viewpoint (none exists).

### 11. Sun and moon as lights: three sines and a root per point, once

- **Where:** `src/render/light/light_irradiance.axle:lightIncidence` → `lirrSinSq` (`sin(half) * sin(half)` for a
  directional light: two calls), `lirrGeometric` → `lightDirectionalIrradiance` (`sin(angularRadius)` and the division by
  `PI · s2`), `lirrBehind` (`sqrt(min(sinSq, 1))`); called by `pathlight_shade.axle:lumenBody` for every point the sun
  reaches.
- **What changes.** These depend only on `light.angularDiameter`: compute `sinHalf`, `sinHalf · sinHalf`, the root and
  `PI · s2` once a frame where the sky derives its lights (`LumenSky.deriveLights`), and give them to a
  `lightIncidenceWith(light, constants, ...)`. The division `normalE · L / (PI · s2)` keeps its form with the stored
  denominator.
- **Why identical.** Bit-exact: `sin` is deterministic; the same floats enter the same arithmetic.
- **Gain.** Three f64 sines with range reduction, a root: about 20-25 ns a sun incidence, for the lit half of the
  shaded points: −8 to −12 ns/px; blockland gains the same.
- **Risk.** Low: a library change; keep `lightIncidence` for other callers.
- **Test.** `LightIrradianceSuite`: old and new over 100 000 random normals and geometric normals for the sun, the
  moon, point and spot lights: every field of `LightIncident` bitwise equal.

### 12. The ocean's sample: per-frame trig, divisions, fades once

- **Where:** `src/render/lux/fluid/lux_ocean.axle:LuxOcean.gust`, `LuxOceanCascade.spacing`, `LuxOcean.sample`,
  `sampleFootprint`, `meanSquareSlope`; dusk `worker.axle:waterSurface`.
- **What changes.**
  - `gust` computes `cos(wind.angle)`, `sin(wind.angle)` (two f64 trig) and `drift` a sample: store the two factors at
    construction and `drift` in `update`, and keep `(x - cosA · drift) / CELL` as written (factors, not products, are
    stored: no F2 caveat). `/ 8.0` may become `· 0.125`: exact, a power of two.
  - `spacing()` divides `size / n` three times a sample: a field.
  - `sampleFootprint` calls `sample(…, fade)` once a tap with the same `fade`: the three keeps (`footprint / spacing` and
    a `smoothstep` each) and the coarse and middle `lost` terms are the same for every tap. Compute them once; per tap
    `lost = ((0 + a) + b) + c_k`, the order `luxoAdd` uses.
  - `meanSquareSlope()` a water pixel: a field.
  - The tap loop rebuilds `sum = LuxWaterSample {...}` each iteration (F14): three locals.
- **Why identical.** Bit-exact: the same expressions computed fewer times, the adds of a tap in their order.
- **Gain.** About 46 to 30 ns a sample; grazing water with 4 taps about 190 to 110 ns: −6 to −9 ns/px at viewpoint 1,
  more over open water.
- **Risk.** Low.
- **Test.** `LuxOceanSuite`: `sampleFootprint` new and old over 50 000 random points, footprints, directions and three
  times: bitwise equal; the determinism checks stay.

### 13. Memory: the display buffer the upscaled path never reads

- **Where:** `pathlight_post.axle:LumenPost.fit` (`disp` of `ow · oh · 3` floats).
- **What changes.** At scale 1 without the raw view `composeWords` writes words directly; `disp` is read only by
  `compose` and `pack` (another scale, or the raw view). Allocate it when one of those is first asked, between frames
  (in `show`, never in a worker), and decouple its size test from the bloom levels'.
- **Why identical.** Bit-exact: the buffer is not read in this path.
- **Gain.** −24.3 MB at 1920 x 1056.
- **Test.** Selftest: an upscaled session toggles the raw view and back: the same words as before.

### 14. Memory: the upscaler's distances read from the computed picture

- **Where:** `lux_upscale.axle` (`stateA`, `stateB`: count and distance per output pixel).
- **What changes.** The distance stored per output pixel is `motion[m + 3]` of its nearest computed sample, a function
  of that sample and the frame's jitter. Keep the previous frame's distance plane at the computed size (`w · h`
  floats) with the previous `jx`, `jy`, `w`, `h`; the read `pastState[near + 1]` becomes the plane at
  `(cjPrev(near), ciPrev(near))`, computed with the previous frame's expression. The count stays per output pixel (it is
  a sum of weights).
- **Why identical.** Bit-exact: the same float, read where it was copied from.
- **Gain.** −16.2 MB for +0.9 MB, and 8 MB fewer bytes written a frame.
- **Risk.** Medium: a computed-size change keeps the output history, so the previous sizes must be the ones that
  wrote the plane. The motion's fifth float (the cap) is also derivable from `sid` and two frame constants (−0.9 MB).
- **Test.** `LuxTemporalSuite`: 32 frames with a computed-size change between frames 10 and 11: output and counts
  bitwise equal to the old upscaler.

### 15. Memory: bloom levels sized to their source

- **Where:** `LumenPost.fit`, `bloomFrom`.
- **What changes.** `fit` sizes `lv1`-`lv4` and `tmp` for the output; `bloomFrom` then uses `bw/2 x bh/2` of them.
  Size them to the source when `bloomFrom` is set.
- **Why identical.** Bit-exact: the used part is the same memory layout.
- **Gain.** −12.6 MB at 1080p (1.6 MB used of 14.2).
- **Test.** As 13.

### 16. Memory: the shell index bricked, the block grid trimmed

- **Where:** `src/voxel/light/surface.axle` (`index`, one `i32` a cell: 39 MB on the bay) and
  `src/voxel/light/grid.axle` (room for 4 096 chunks, 2 400 used).
- **What changes.** Store the shell index by bricks as `LumenLight` does (a brick with no shell cell keeps nothing and
  answers −1); trim the grid's room to its chunks once the world is built.
- **Why identical.** Bit-exact: `ordinalOf` answers the same ordinal for every cell; chunk data unchanged.
- **Gain.** The volumes show that 24 % of bricks own a block, and owning one is implied by holding a shell cell: the
  index to about 10 MB (−29 MB); the grid about −7 MB.
- **Risk.** Medium, engine layer: the sun re-bake reads `ordinalOf` in its loop: time a bake slice.
- **Test.** The voxel light suites: `ordinalOf` of every cell equal before and after; a bake slice writes the same
  words; dusk golden.

### 17. Memory: account by owner, then order the start-up

- **What the buffers explain.** At 1920 x 1056 out and 640 x 352 computed: upscaler 81 MB plus boxes 5.4; display
  `disp` 24.3 and levels 14.2; frame 17 plus histories 18; window surface 8; volumes 28, shell index 39, grid 16.8,
  flat world 9.8: about 260 MB, plus the runtime. The working set is about 650 MB.
- **Hypothesis.** The gap is the start-up peak (561 MB with the flood and the volumes alive together, 3.13 §5) kept by
  the allocator after `releaseFlood`, and buffers held at the largest size ever asked (`fit` only grows: a fullscreen
  toggle leaves them).
- **What changes.** A `bytes()` report per owner (as `LumenLight.bytes`) printed by `--bench`, with private bytes;
  allocate the frame, display and upscaler buffers after `releaseFlood`; return freed pages after start-up if the
  runtime allows.
- **Why identical.** Memory only.
- **Gain.** Unknown until measured; up to about 300 MB if the hypothesis holds.

### 18. One pass for temporal, resolve and shafts when the filter is off

- **Where:** dusk `src/render/frame.axle:temporal`, `resolve`, `shafts`; the stage order of `session.pass`.
- **What changes.** With `denoise` off (the default), `resolve` of pixel `i` reads only what `temporal` wrote for `i`,
  and the shafts' add reads `hdr[i]` and the marches, which `RaySky` and `RayMarch` compute from `sid` and `pos` (known
  after the trace). Run the two march stages after the trace, then one pass: blend, resolve, add the shaft. `history`
  builds `FrameHistory::empty()` before it knows it needs it (F14): build it on the paths that return it.
- **Why identical.** Bit-exact: each pixel's operations are the same and in the same order; rows still cannot change a
  bit whatever thread runs them.
- **Gain.** Two pool dispatches and barriers fewer and one re-read of 24 bytes a pixel: −0.1 to −0.2 ms.
- **Risk.** Low-medium (the session's stage timing slots).
- **Test.** Golden, on 1, 3 and 23 threads.

### 19. Camera rays: column and row terms once, no random draws at zero jitter

- **Where:** dusk `frame.axle:LumenFrame.trace`; `pathlight_camera.axle:LumenCamera.ray`.
- **What changes.** Upscaling sets `jitter = 0`, so `(rng.next() - ½) · 0` adds `±0` to `½ + jitX`, which lies in
  (0, 1): skip `rng.seed` and both draws then. `a` depends on the column only, `b` on the row only: `fwd + right · a`
  per column, `up · b` per row, the sum and the normalisation per pixel.
- **Why identical.** Bit-exact (`x + ±0 = x` for `x ≠ 0`); the F2 caveat for the stored `right · a`.
- **Gain.** −3 to −6 ns/px.
- **Test.** Upscaled golden.

### 20. The cloud deck's light: per-frame terms

- **Where:** `pathlight_cloud.axle:lumenCloudLayerOver`.
- **What changes.** `sunIrr.scale(saturate(sunDir.y · RISE) / PI)` and all of `moonLit` are frame constants: store
  them in `CloudLight` (`deriveGroundTerms`). The final `sunLit + moonLit + zenith` keeps its order (no pre-added
  constant: that would re-associate).
- **Why identical.** Bit-exact.
- **Gain.** A few ns for each sky or mirror lookup that meets a cloud: about −0.05 ms.

### 21. Shafts per pixel: row and column terms once

- **Where:** dusk `frame.axle:shaftAt`, `shafts`.
- **What changes.** `across`, `down`, `inv`, the column's `x0`, `x1`, `tx` and the row's `y0`, `rowA`, `rowB`, `ty` are
  recomputed per pixel, and `self.ray`, `self.w` are reloaded after each store into `hdr` (R4). Hoist them.
- **Why identical.** Bit-exact.
- **Gain.** −0.05 to −0.1 ms.

### 22. Upscale boxes: integer clamps

- **Where:** `lux_upscale.axle:boxRows`.
- **What changes.** Each of nine neighbours clamps its index through floats
  (`min(max((j + dj) as f32, 0), (h - 1) as f32) as i32`): clamp the integers, once a row and once a column.
  Optionally share each column's three-row min and max between three pixels: exact except that a `-0` and a `+0` met in
  another order can swap (displayed words identical).
- **Gain.** About −0.05 ms (225 000 boxes).

### 23. Atlas: a texel read and thrown away

- **Where:** dusk `src/world/texture.axle:LumenAtlas.sample`.
- **What changes.** For `level > 0`, `nearest` is read and overwritten by `bilinear`: read it only at level 0.
- **Gain.** −1 to −2 ns a hit. **Test.** Golden.

### 24. Investigate: reference counts on per-call bindings of shared classes

- **Where:** dusk `shade.axle` (`let sky : LumenSky = env.sky;` in `lumenSimpleSurface` and `lumenImmersedSurface`),
  `worker.axle`, `frame.axle:trace` (`worker.radiance(self.env, …)`).
- **What to check.** Every worker binds the same `LumenSky` and passes the same `Shared<LumenEnv>`. If a binding
  retains and releases, and the count is atomic because the object reaches the pool (the F10 workaround makes it so in
  blockland), each call does two atomic read-modify-writes on one cache line shared by 23 threads. Count `atomicrmw`
  in `axle build -O 3 --emit llvm` for these functions; if any, read the fields directly or take the class as a
  parameter.
- **Why identical.** No arithmetic changes.
- **Gain.** Zero if the compiler elides them; tens of ns an operation under contention if not. The trace scales 10.9
  times on 12 cores, so it is not catastrophic now.

## 2. Already done, or not worth doing (checked)

- The lamp query is already a memo per block of 27 buckets (`LumenLampScratch`); `composeWords` already binds its
  fields; the shaft eases already answer 1 without their division (3.13 §3.4).
- The walk: bounds checks (`getUnchecked`, no gain), branch-free axis (slower), the ceiling in a local (no gain);
  every shorter walk changes which formula of 3.13 §3.1 gives the hit time.
- `pos` stored as a depth (12 to 4 bytes a computed pixel, 1.8 MB) needs the primary ray recomputed in four stages.
- A sparse layout of the volumes' shell cells: 28 to about 12 MB for one more indirection a corner on the hottest read.
- SIMD (`f32x8`) in the composition and the upscaler: the composition is table lookups (`tone`, `word` three times,
  `grain`) and Axle's lanes have no gather and no float-to-integer conversion; the upscaler gathers its history at a
  reprojected position. The arithmetic part would vectorise by itself over planar buffers (3.12 §6) but both read
  interleaved RGB. The meter (item 5) is the case where lanes would pay, and the parallel scalar form is exact; a lane
  logarithm would be exact only if it repeated `lmathLog2D`'s f64 operations one by one.

## 3. Visually identical, not exact (owner's decision; kept apart)

| # | Change | Bound | Gain |
|---|---|---|---|
| V1 | No low-res history when upscaling (handbook 3.16's stated intent): skip temporal and resolve, `hdr = cur` | changes every pixel: removes the blend of two Halton offsets (likely sharper) | −0.3 to −0.5 ms; −21 MB (two `FrameSet`, `alb`) |
| V2 | Multiply by reciprocals of constant divisors (`gridPlace`'s `/ TAU`, `/ PI`; the ocean's `/ size`; `smoothstep`'s `/ (b - a)`) | 1 ulp an op | a few ns a lookup |
| V3 | Bloom read separably at the output (each bloom column blended down once a row) | a few ulp of the bloom term; a display code may flip where the dither sits on a boundary | −3 to −5 ns an output pixel |
| V4 | A volume corner set that is one triplet brick: `v · Σw` instead of `Σ w · v` | ≤ 8 ulp relative | −10 ns a read in open air |
| V5 | The cloud cover baked once a frame into a deck table (a lux layer keyed on the time step) | interpolation of the fbm: to be measured against the exact cover | −40 ns a call (more than item 1) |
| V6 | `pow(lost, 1/4)` as `sqrt(sqrt(lost))` | 1-2 ulp | −15 ns a water hit |
| V7 | Upscale and composition fused, with last frame's exposure | one frame of exposure lag | −24 MB of traffic, about −0.5 ms |
| V8 | The haze as a table over directions | interpolation | −40 ns a fogged hit |

## 4. Plan

**Checks first** (before any change, each printing fingerprints that the following steps must reproduce):

1. `--golden --upscale`: the four viewpoints and the turn computed at 480 x 272 and shown at 2 x and at 3 x (3 x takes
   the `!half` bloom), hashing `frame.hdr`, both `FrameSet`s, the upscaler's colour and state, the exposure's bits and
   the displayed words.
2. `--golden` with a running clock (the turn with the time advancing: water, gusts, clouds, caustics), and an
   underwater viewpoint.
3. Reference checks in `tests/src` that keep the old function next to the new one and compare bit patterns over random
   and adversarial inputs: `lnFbm2Soft` (1), `LuxUpscale.rows` (2, 14), `LumenLight.sample` (3), `composeWords` (4),
   `adapt` (5), `lightIncidence` (11), `sampleFootprint` (12).
4. Every golden on 1, 3 and 23 threads; once with `--target-cpu native` to record that those fingerprints are another
   target's (F2), not a regression.
5. `--bench` counters: mirror rays by depth (7), points in baked shadow (8), the cloud memo's hit rate (1).

**Order**, cheapest proof first; one change, one golden run, one measure:

1. Pure removals: 7, 6, 9, 8, 23, the wasted glow of 10. No new state.
2. Per-frame constants: 11, 10, 12, 20, 19. Refreshed at the start of `pass`.
3. The hot reads: 3, then 1 (the memo needs the reference check written first).
4. Post: 2, 5, then 4 one sub-change at a time (R10), then 18, 21, 22.
5. Memory: 17 (measure), 13, 15, 14, 16.
6. Owner's decisions: V1 first (it is a doc-versus-code question as much as a speed one), then V5 and V7.

Each kept change gets a row in the history of its chapter (3.8, 3.13, 3.14, 3.16) and in the complexity ledger, with
the measurement before and after and the golden lines.
