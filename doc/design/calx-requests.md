# What calx lacks

A list, taken from ludax, of the mathematics a game engine needs and calx (`vendor/smalt/vendor/calx`, commit `5de5fe7`, 5 December
2026) does not give. It was made by reading what the engine computes for itself and searching calx's sources for the same thing.

**How to read an entry.** *Today* is where ludax has the code, or "nowhere" when neither library has it. *Shape* is a proposal, in
calx's own conventions (a class of `static fn`s, an f32 and an f64 twin, named operations). "Absent" means that a search of
calx's declarations by name found nothing; a kernel hidden under an unexpected name could have been missed. Speeds are quoted only
where they have been measured. Every entry marked **[bits]** feeds pinned pictures or saved worlds: its results must be the same bits as
ludax's, or the move is a visible change.

**What belongs in calx.** A function of numbers with no engine type in its signature, that a second program could want. What fails that
test is in [Not for calx](#13-not-for-calx).

Sections: [1 Order](#1-in-what-order) · [2 Scalars and vectors](#2-scalars-vectors-and-matrices) · [3 Lanes](#3-lanes) ·
[4 Noise and fields](#4-noise-and-fields) · [5 Random](#5-random-numbers-and-sampling) · [6 Geometry](#6-geometry-and-queries) ·
[7 Collision](#7-collision-and-rigid-bodies) · [8 Rotations, animation](#8-rotations-curves-and-animation) ·
[9 Light and colour](#9-light-colour-and-images) · [10 Water](#10-water-and-media) · [11 Sound](#11-sound) ·
[12 Bits, containers, graphs](#12-bits-containers-and-graphs) · [13 Not for calx](#13-not-for-calx) ·
[14 Contracts to change](#14-contracts-to-change-in-what-exists) · [15 ludax's own duplicates](#15-the-other-way-round-calx-has-it-ludax-keeps-a-copy) ·
[16 Compiler](#16-what-the-compiler-blocks)

## 1. In what order

| | Entry | Why first |
|---|---|---|
| 1 | Range forms of `Crc32`, `Adler32`, `Hash64` (§14.1) | a few lines each; removes a copy ludax pays on every PNG chunk and region |
| 2 | Domain-safe `sqrt`, `acos`, `asin`; `normalizedOr(fallback)` (§2) | every renderer and solver rewrites them; ludax keeps two files alive for them |
| 3 | Value noise with its gradient, and noise faded by footprint (§4) | the lattice hash is written out in four files of ludax and two of its programs |
| 4 | `Pcg32` helpers and seeded permutation (§5) | the only reason ludax has its own `Pcg32` |
| 5 | Convex contact: box manifold, polygon clip, mass properties (§7) | needed the day the rigid-body code leaves for its own repository |
| 6 | Visible-normal sampling, multiple scattering, exact solid-angle light (§9) | the lighting ludax claims to prove, and calx's `Brdf32` stops short of it |
| 7 | A voxel walk as fast as the hand-written one (§14.2) | calx's is measured 2.2 to 2.6 times slower, so nobody can adopt it |

## 2. Scalars, vectors and matrices

| Missing | Why it matters | Today | Shape |
|---|---|---|---|
| `sqrt` that answers 0 for a negative or NaN input | shading takes the root of `1 - x*x`, which is -1e-8 now and then; NaN then spreads over the picture | `core/math/trig` `sqrt`, `sqrtD` | `F32::sqrtOrZero`, `F64::sqrtOrZero` |
| `acos`, `asin` clamped to -1..1 | the dot product of two unit vectors leaves the domain by an ulp; `PureTrig32::acos` answers NaN there | `core/math/trig` `acos`, `asin`, `acosD`, `asinD` | `PureTrig32::acosClamped`, `asinClamped`, and the f64 twins |
| `atan2`, `asin` coarser and cheaper than `atan2Fast` | a table looked up by direction needs 1e-3, not 1.2e-5 rad | `atan2Quick`, `asinQuick` | `FastMath32::atan2Coarse`, with its bound stated |
| `normalizedOr(fallback)` on vectors | calx has `normalizedOrZero`, and `normalizedOrIdentity` for rotations; most callers want *their* axis, not zero | `vec2NormalizedOr`, `vec3NormalizedOr`, `normalizedOrD` | `Vec3f.normalizedOr(fallback)` on every vector |
| largest component, signed | `maxAbs` is the largest magnitude, a different thing | `vec3MaxComponent` | `Vec3f.maxComponent()`, `minComponent()`, `sum()` |
| integer vectors | cells, tiles, texels and chunk coordinates are three loose `i32`s in every signature; the limitations page says `IVec`/`UVec` are not written | nowhere as a type: `VoxHit`, `VoxChunkAt`, `SpatialCells`, `TerrainPoint` each invent one | `Vec2i`, `Vec3i`: plus, minus, `floorOf(Vec3d)`, `chunkSplit`, `toVec3f` |
| an integer box | `IRect` covers two dimensions, nothing covers a range of cells | loops written out in the grids and walks | `IBox3`: contains, intersect, union, `count`, cell order `indexOf` / `cellOf` |
| `remap` from one range to another | calx has `inverseLerp` and `nearRel`, not their usual companion | `core/math/scalar` `remap`, `remapD` | `F32::remap`, `F64::remap` |

## 3. Lanes

- **min, max, clamp and mix as methods with a stated NaN rule.** `LaneMath32` has the pieces. ludax's `luxClamp8` promises that a NaN lane
  comes out as the upper bound, never as NaN; a tone curve depends on it. The rule should be part of the contract, per function.
- **A decay clamped at both ends.** `Pure32::expNegX8` leaves lanes above zero undefined. ludax's `luxExp2Neg8` answers 1 there and 0 below the
  range, so a fog never needs a test before the call. Either a `…Saturated` form, or the documented recipe. **[bits]**
- **A row driver.** Every caller writes the same loop: eight lanes at a time, then a scalar tail that must give the same bits as the lanes. A tail
  that runs the lane kernel on a padded block would settle it once.

## 4. Noise and fields

calx has Perlin and value noise, fractal sums, 8 and 16 lanes, a warp, and simplex in f64. Missing:

- **Value noise with its exact derivative**, `(value, d/dx, d/dz)` in one evaluation. *Today:* `core/noise/value_noise_gradient`. *Use:* a normal
  from a height without three samples, and curl noise. The same for Perlin and for the fractal sums. **[bits]**
- **Fractal noise faded by footprint.** A layer whose wavelength is below what the reader can resolve is replaced by its mean, so a distant
  surface neither flickers nor costs its octaves. *Today:* `lnFbm2Soft`. *Shape:* `fbm2Filtered(x, z, octaves, seed, finest)` on every noise. **[bits]**
- **Value noise in three dimensions.** `Noise32` stops at `value2`. *Today:* `lnValue3`, which carves the stock terrain's caves. **[bits]**
- **A lattice hash as a parameter.** ludax's noise mixes with SplitMix64, `Noise32` with its own hash, so moving to calx changes every world.
  A noise that takes its hash (or a documented second family) would let old worlds stay. This is what stands between ludax and deleting
  `core/noise`.
- **Cellular (Worley) noise**: nearest and second-nearest distance, and the id of the nearest cell. *Today:* nowhere. Stone, scales, cracks, foam.
- **Tileable noise**: a period on each axis. *Today:* nowhere. Every baked texture wants it.
- **Curl noise**: a divergence-free field from the derivatives above. *Today:* nowhere. Particles and wind.
- **Ridged and billowed sums, domain warp in f32.** `Warp2` and `Warp3` are f64 only.
- **A noise volume baker**: fill a 2-D or 3-D array from any of these with lanes, with the row order stated.
- **A small expression tape over fields.** `core/field/field` evaluates a graph of noise, warp and arithmetic with its gradient and a Lipschitz bound.
  The tape itself is engine code. What it rests on is not: dual numbers (value and gradient propagated together), absent from calx, which has
  intervals and tracked error but no `Dual2f` / `Dual3f`.

## 5. Random numbers and sampling

- **`Pcg32` helpers.** calx's has `next32`, `nextF32`, `nextBounded`. ludax's adds `nextU64`, `nextF64`, `nextBool`, `range(lo, hi)`,
  `rangeF32(lo, hi)`, `shuffle`, `permutation`. Both start from the reference `(seed, stream)`, so the raw sequence should agree; the bounded draw uses
  Lemire's rejection in calx, and must be compared draw for draw before a swap. **[bits]**
- **State save and restore, and jump ahead.** A replay or a saved game must store a generator. *Today:* nowhere in calx's `Pcg32`; the state is private.
- **Weighted choice**: an alias table built once, a draw in constant time. *Today:* nowhere. Loot, spawn tables, light selection.
- **Poisson-disc points** in a rectangle and over a lattice, as a pure function of the cell. *Today:* nowhere; the stock terrain spaces its trees with a hash
  per cell. Vegetation and stippling.
- **Fans with per-place rotation.** `Sampling::goldenSpiral` gives the fan. The other half, a set of copies turned by a fraction of a turn and picked by a hash of the
  place so that neighbours do not band together, is in `render/light/bake/ray_pattern`.
- **Blue-noise masks**, a tile and its temporal offsets. *Today:* nowhere.
- **Points on a triangle, in a sphere, in a cone.** `Sampling` has the hemisphere, the sphere and the disc.
- **Reservoir sampling** with its weight kept, for choosing one light among many. *Today:* nowhere.

## 6. Geometry and queries

- **Rays against a capsule, a cylinder and a cone.** calx has the shapes and their distances, not the rays. *Today:* `rayCapsule` in
  `sim/kinetic/physics_query`, private.
- **Rays against a height field**, with a pyramid of maxima to skip by. *Today:* a grid of heights in the water programs, not in the engine.
- **Sweeps other than box against box.** `Swept3f` covers axis-aligned boxes. Missing: sphere and capsule against a triangle, a plane and a box, and a generic time of
  impact by conservative advancement. A character controller needs them.
- **A bounding hierarchy that takes insertions and removals.** `Bvh` builds and refits; the limitations page says no dynamic refit. *Today:* ludax rebuilds.
- **Overlap grid for boxes of any size.** `NeighborGrid` and `HashGrid3` hold points. `world/spatial/spatial_grid` holds boxes, keeps the oversized ones on a list and
  answers each once, in a stable order.
- **Bounding sphere of points, and of spheres.** `Sphere3f::boundingBox` starts from a box.
- **Convex hull**, in the plane and in space. *Today:* nowhere (`hull` in calx is that of two intervals). Colliders and mass properties from a mesh.
- **Triangulation and clipping of polygons.** Ear clipping with holes, Sutherland-Hodgman by a plane, convex decomposition. *Today:* clipping by a plane in the box contact
  code; the rest nowhere.
- **A flow field**: distances to one or more goals over a cost grid, for many agents. *Today:* `sim/navigation/grid/flow_field`. calx has A*, the funnel and steering.
- **Navigation mesh from triangles or a grid.** *Today:* `sim/navigation/mesh/navmesh_grid`, from a grid of cells.

## 7. Collision and rigid bodies

calx answers yes or no (`obbObb`, `capsuleCapsule`) and gives closest points between segments. A solver needs points, a normal and a depth.

- **Contact manifolds**: box against box by separating axes with face clipping, box against sphere and capsule, everything against a plane, with a stable feature id
  for each point so that a solver can start from the last step's answer. *Today:* `sim/kinetic/contact/narrow_basic`, `narrow_box`.
- **A clip polygon** of a fixed small capacity. *Today:* `sim/kinetic/shape/clip_poly`.
- **Closest point of a segment and a box.** *Today:* `sim/kinetic/shape/kinetic_geometry`.
- **GJK and EPA** for any two convex shapes given a support function. *Today:* nowhere. It is what would let kinetic accept a hull.
- **Mass properties**: volume, centre and inertia of a box, sphere, capsule, cylinder and closed mesh; the parallel-axis shift; the principal axes. *Today:* `boxInertia` and its
  neighbours in `sim/kinetic/shape/shape`.
- **Constraint rows**: effective mass of a contact, a point joint, a hinge, a cone limit. *Today:* inside
  `sim/kinetic/solve`; pure functions once taken out. Soft-constraint coefficients from a frequency and a damping ratio: nowhere.
- **For active characters** (balance and muscle-driven bodies, planned beside kinetic, not begun): stable proportional-derivative control, the centre of pressure and the support
  polygon, the inverted-pendulum capture point, joint limits as swing and twist. *Today:* nowhere.

## 8. Rotations, curves and animation

- **Swing and twist** of a rotation about an axis, and the rotation clamped to a cone. *Today:* nowhere as a function. Joint limits, shoulder rigs.
- **Two-bone and chain inverse kinematics** over positions alone: law of cosines with a soft limit near full reach, a pole direction, FABRIK. *Today:*
  `sim/animation/ik`, of which `ikBendFor` and `ikPlaceFrom` are already free of skeletons.
- **Critically damped following**: a spring by half-life, exact for any step, on scalars, vectors and rotations. *Today:* nowhere. Cameras, interfaces, recoil; the
  step-dependent `lerp(a, b, dt * k)` is what gets written in its absence.
- **Average of several rotations with weights**, beyond two at a time. *Today:* pairwise.
- **Cubic interpolation of rotations** (tangents as in glTF, and squad). *Today:* `quat_track.hermiteBetween`.
- **Curves by arc length**: length, parameter at a distance, closest parameter, a frame carried along without twisting. *Today:* nowhere. Roads, rails, camera paths.
- **Keyframe search with a remembered position**, the sampling loop of every track. *Today:* `sim/animation/clip`.

## 9. Light, colour and images

`Brdf32` has GGX, Smith, Schlick, Burley, a table of the directional albedo and its lookup; `Light32` has distance and cone falloff; `Sh9` projects and evaluates.

- **Sampling the visible normals** (Heitz 2018): sample, density, and the two masking functions. *Today:* `render/light/brdf/light_vndf`.
- **Multiple scattering between microfacets**: the energy a single bounce loses at high roughness, given back. *Today:* in `lightPrepare`, `lightBrdf`.
- **The albedo table by quadrature.** `dfgTable` averages samples; `light_dfg` integrates with Gauss-Legendre nodes (calx's own `GaussRule` would serve), converges
  faster and has no noise. **[bits]**
- **Irradiance of a sphere and of a disc, exactly**, including when the horizon cuts it. *Today:* `render/light/light_irradiance`: `lightSphereIlluminance`,
  `lightDiscIrradiance`. calx treats every light as a point.
- **Rectangles and tubes** by linearly transformed cosines. *Today:* nowhere.
- **More lobes**: anisotropic GGX, clear coat, cloth. *Today:* nowhere.
- **Spherical harmonics beyond nine terms' evaluation**: rotation, product, windowing against ringing, projection of a sun disc. *Today:* the projection of an environment is in `light_sh`.
- **Photometric units and exposure**: EV100, luminance and illuminance, aperture and shutter. *Today:* `light_units`.
- **Colour spaces**: XYZ, Rec. 2020, Display P3, OkLab, YCoCg; the colour of a black body at a temperature; chromatic adaptation. *Today:* `luxToYCoCg`, `luxFromYCoCg`. calx has sRGB,
  luminance and the YCbCr of its block codec.
- **More tone curves with their inverse**, needed to blend an interface in linear light.
- **Percentiles of a histogram**, for an exposure that ignores the sun in a corner. calx's `ExposureMeter` works from the mean of logarithms.
- **Reconstruction filters as functions**: an edge-stopping wavelet pass, a neighbourhood box in YCoCg and the clip of a history sample towards it, a jittered
  upscale. *Today:* `render/image/reuse`. calx has a blur of five taps, a box, bilateral weights and Catmull-Rom.
- **A mip chain in linear light** with a choice of box or Kaiser filter, for sizes that are not powers of two. *Today:* `render/surface/texture/texture`.
- **Anisotropic footprint** of a pixel on a plane. *Today:* `luxPlaneFootprint`.

## 10. Water and media

calx has the wave spectra, dispersion, Gerstner waves, row kernels for the spectral sea, HLL and Rusanov fluxes, the hydrostatic depth, SPH kernels and Beer-Lambert.

- **The assembled shallow-water face**: limited reconstruction of surface and velocity, hydrostatic correction, HLL with Davis speeds and Toro's dry side, a transverse velocity carried
  along. calx has the parts one by one; what is hard is that they keep a lake at rest *exactly* flat when put together. *Today:* `sim/fluid/shallow/grid/hydro_flux`. *Shape:* one
  function from two cells to one flux, in lanes, with the lake-at-rest case as its test. **[bits]**
- **The outflow limiter** that keeps depths positive: the factor by which a cell's outgoing fluxes are scaled. *Today:* in `hydro_passes`.
- **Caustic density** from the curvature of the surface. *Today:* `render/environment/water/lux_caustic`, tied to the ocean class.
- **Scattering phase functions**: Rayleigh, Henyey-Greenstein, Cornette-Shanks, with their sampling. *Today:* private to `render/light/sky/light_sky`.
- **One segment of a medium**: what is transmitted and what is added by a uniform source over a length, stable when the extinction tends to zero. *Today:* `luxMediumSegment`.
- **The atmosphere's constants and densities** (Rayleigh, Mie, ozone) as a small class next to `Chapman64`. *Today:* `light_sky`.
- **The sun's place in the sky** from a latitude and a date, and the moon's phase. *Today:* nowhere; `sky_clock` turns a tilted circle.

## 11. Sound

calx has nothing for sound. ludax's mixer is engine code, but this below it is plain mathematics:

- one-pole and biquad filters with the usual designs (low, high, band, shelf, peak); *today* the one-pole ones in `sim/audio/synth`;
- resampling with a windowed kernel; *today* `AudioClip.resampled` is linear between neighbouring frames;
- decibels and gains, equal-power panning, distance laws, the Doppler ratio; *today* `sim/audio/audio_spatial`;
- a soft limiter's curve; *today* in the mixer;
- band-limited oscillators; *today* the plain ones of `synth`;
- window functions (Hann, Blackman, Kaiser), also wanted by `Rfft32`, which has none.

## 12. Bits, containers and graphs

- **Runs of small integers packed in words**: bits per value, values per word, pack, unpack, read and write in place. *Today:* `core/collections/packed/packed_cells`. The paletted pool above it stays in
  ludax.
- **A bit reader and writer** over bytes, in both bit orders. *Today:* one inside each codec.
- **Union-find** with path halving. *Today:* private to `sim/kinetic/solve/sleeper`, where the lower root wins so that the islands do not depend on the order of calls.
- **Topological order** of a small graph with a stable tie-break. *Today:* private to `render/graph/graph_plan`.
- **A sparse set**. *Today:* `core/collections/sparse_set`, in ludax's own container family.

## 13. Not for calx

Named so that nobody files them again: `Vec<T>`, `Map`, `Ring`, `Heap` and the slab (language-level containers, a candidate for Axle's `std::collections`); MD5 and SHA-256 (cryptography, and calx says it has none by choice);
base64, UTF-8 and text scanning; image, audio and archive codecs; anything that takes a `Skeleton`, a `BodyStore`, a chunk or a render graph. The shading functions written in the
restricted subset the GLSL translator reads (`light_math` and its users) keep their own spelling even where calx has the same formula; they are compared against calx in
`tests/src/calx_oracle.axle`.

## 14. Contracts to change in what exists

1. **Checksums take only a prefix.** `Crc32.crcSlice8(bytes, len)` and `Adler32::update(adler, bytes, len)` start at 0, so a range in the middle of a buffer is copied out first. Wanted: `(bytes, from, to)`, and for the CRC a
   running form as Adler has. ludax's `adler32` stays its own for this reason alone.
2. **`VoxelWalker32` is 2.2 to 2.6 times slower than a hand-written walk** (calx's own measurement, and ludax's). `VoxelDda`, over the same algorithm in f64, is what the light, the pointing ray and the tests use. Wanted: a walk
   as fast as the loop a caller would write, reporting the entry face and distance of each cell.
3. **`Fft32` depends on the target and on parity.** At `x86-64-v2`, ludax's default, the fused form loses to scalar code and an even number of stages is about three times slower. The plan should choose; today the caller must know.
4. **`Mat4f::perspective` is OpenGL's.** The name without a suffix gives depth -1..1, compiles, and draws a wrong picture under Vulkan or Direct3D. A suffix on both (`perspectiveGl`, `perspectiveZo`) would make the choice visible.
5. **No field defaults** on `Frustumf`, `Plane3f`, `Ray3f`, `Aabb3f`, `Transformf`, so none can be a default field of another struct. An identity transform and the empty box are natural defaults.
6. **`Sphere3f` squares its radii without scaling**: `contains` answers yes for every point from a radius of 2^64. The patch is known and written in calx's own limitations, and not applied.
7. **Hit results as `T | null`.** `Intersect3f` answers nullable objects. ludax keeps `core/math/intersect` with a flat `RayHit { hit, t, normal }`, chosen for the hot path; whether the nullable form costs anything there has *not* been
   measured, and should be before either side changes.
8. **`Noise32` and `Noise64` disagree**, one hashing, the other reading a table, so a world cannot move from f32 to f64.
9. **`constructor(...)`** is refused by the newest development compilers seen on this machine, and `axle check` on 0.25.0 reports E0281 (a `mut` never used) in `anglebatch32`, `entropyscan` and `maskkernels`. The second also stops `--emit llvm` on any
   program that depends on calx.

## 15. The other way round: calx has it, ludax keeps a copy

Found while making this list. These are ludax's to settle, not calx's.

| ludax | calx | Before switching |
|---|---|---|
| `luxExp2Neg8`, `luxExpNeg8` | `Pure32::exp2X8`, `expNegX8` | the clamp of §3; last bits **[bits]** |
| `core/bytes/ieee` | `scalar/bits` `Bits32` | none seen |
| `core/math/convert` | `Relative::narrowVec3`, `narrowMat4`, … | none seen |
| `floorDiv` in the stock terrain, `floorI` in `texture` and `cpu_tris`, `luxFloorI64` | `IntMath::floorDiv32`, `floorToInt32`, `floorToInt64` | rounding of large values |
| `core/collections/bitset` | `BitSet` | index type, `i32` against `i64` |
| `render/light/brdf/light_quadrature` | `GaussRule` | last bits of the pinned tables **[bits]** |
| `render/cpu/cpu_bvh` | `Bvh` (`closestHit`, `occluded`, eight at a time) | measure |
| `sim/navigation/mesh/funnel`, `grid_pathfinder` | `Funnel`, `AStar` | order among equal costs |
| `world/spatial/neighbor_grid` | `NeighborGrid` | order of answers, dense bound |
| `kinetic/contact/broad_phase` | `SweepAndPrune` | order of pairs, which the solver depends on **[bits]** |
| `sim/kinetic/contact/kinetic_sort` | `SortKey64`, a stable radix sort that answers the permutation | speed on short lists **[bits]** |
| `sim/audio/audio_math` | `Pure64` | last bits of rendered clips **[bits]** |

## 16. What the compiler blocks

Not calx's to fix, but they shape what can be asked of it. Tried with Axle 0.25.0:

- a trait-typed field is refused, `Shared<Trait>` included (E0709), so a class cannot *hold* a noise, a hash or a support function chosen by its user;
- in a class generic over `T : Trait` that holds a `Shared<T>`, the trait's methods are not found (E0015), and a generic method with a bound does not see its type parameter (E0014);
- so "a function as a parameter" means a trait-typed *argument*, or a closed `enum`. GJK's support function, a noise's hash and a field's source must be designed for that.
