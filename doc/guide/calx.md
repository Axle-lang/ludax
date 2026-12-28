# calx — what ludax takes from it, and why

calx is the maths library of the Axle ecosystem. It is smalt's submodule (`vendor/smalt/vendor/calx`), and ludax depends on that same
checkout (`axle.toml`): one pin, one package identity, so a calx type passed between smalt and ludax is one type. A clone needs
`git submodule update --init --recursive`. The rule for what ludax takes is **by context**, not by name: calx replaces ludax's own
code where it is right and not slower in the place it is used, answers as an independent check where ludax keeps its own, and is left
alone where it loses.

## Taken (ludax's own code removed)

| Need | calx | Measured / why |
|---|---|---|
| f64 vectors, matrices, rotations, transforms | `Vec2d` `Vec3d` `Vec4d`, `Mat3d` `Mat4d`, `Quatd`, `Transformd` | `dvec*`, `dmat*`, `dquat`, `dtransform` deleted, with the generator that wrote them from the f32 files. `normalized` is `normalizedOrZero` (calx's `normalized` of a zero vector is NaN) |
| f32 vectors, matrices, rotations, transforms | `Vec2f` `Vec3f` `Vec4f`, `Mat3f` `Mat4f`, `Quatf`, `Transformf` | `vec2/3/4`, `mat3/4`, `quat`, `transform` deleted; 332 files renamed by a compile-guided script. The speed of the ray walker did not change (see below) |
| boxes, rays, planes, spheres, frusta | `Aabb3f` `Ray3f` `Plane3f` `Sphere3f` `Frustumf` and `Aabb3d` `Ray3d` `Plane3d` `Sphere3d`, `Containment` | `geom`, `frustum`, `dgeom` deleted. The intersection functions (`rayAabb`, `raySphere`, `rayTriangle`, …, with their own `RayHit` / `DRayHit`) stay in `core/math/intersect` and `dintersect`, written over the calx types |
| sine, cosine, tangent, arctangent, atan2, angle wrapping | `Trig32` / `Trig64` (sin, cos, tan), `PureTrig32` / `PureTrig64` (atan, atan2), `Angle64::wrap`, called directly at every use (about 600) | same fdlibm kernels; exact to 1 ulp for every finite angle (`wrapAngleD` was 0 beyond 1e15 and `-PI` for a half turn). They answer NaN for NaN, as IEEE says; ludax's functions of these names are gone |
| exp2, log2, pow of the lighting, the sky's exp2 | `Pure64` | 16 to 2 ns for exp2, 52 to 17 for pow, sRGB encode 51 to 19 (through pow); accuracy 1 to 3 ulp; the f32 results are rounded once from f64, so the pinned pictures did not move |
| Chapman function (optical depth of the sky) | `Chapman64` | 1 500 ns to 42 ns a call, same value to 7e-9 |
| dispersion of the waves | `Waves32::omega(k, depth, g)` | the sea's frequencies follow `tanh(k depth)`: the long waves of a bay 7 m deep are slower than deep water makes them |
| `java.util.Random` (blockland) | `JavaRandom` | call-for-call; the game's 1 614 Minecraft vectors pass |
| Fourier transform of the ocean's grids | `Fft32` / `FftPlan` (`LuxFft` keeps its interface and owns the plan and scratch) | planar `f32`, blocked transposition for the columns; the one-stage form, which wins at `x86-64-v2` |
| the ocean's time step (`h0 e^{iwt} + conj(h0(-k)) e^{-iwt}`) | `OceanRows32::heightRowsSinCos` on `SinCosPure::sincosX8` | `LuxOcean::update` 286 to about 145 µs for the three 64x64 cascades with the transform; the slopes moved by one ulp at most, three pinned hashes of `regress_water` refreshed |
| CRC-32 and Adler-32 of PNG chunks, zlib streams, regions, the command stream | `Crc32::crcRange`, `Adler32::updateRange` on `ByteBuf::raw()` | same sums; no copy of the range |
| FNV-1a of an asset's bytes | `Hash64::fnv1a64` through `ByteBuf::hash` | same function, same values |
| square root that answers 0 below 0, arc functions clamped to -1..1, the coarse arctangent | `F32::sqrtOrZero`, `F64::sqrtOrZero`, `PureTrig32` / `PureTrig64` `acosClamped` `asinClamped`, `FastMath32::atan2Coarse` | same bits; the shading takes the root of `1 - x*x`, which is -1e-8 now and then |
| value noise, its gradient, its sums, the sums faded by footprint | `LatticeNoise32`, `HashX4::lattice24Gamma`, `Dual2f` | same bits; a few per cent slower (see Speed) |
| random numbers | `Pcg32` | same raw sequence. `range`, `shuffle` and `permutation` draw by Lemire's method, so a seed gives other integers than ludax's old ones; `nextBoundedReference` gives the old ones |
| bits of a float, floor to an integer, floored division | `Bits32`, `IntMath` | same bits |
| f64 world to f32 render | `Relative` (`core/math/convert` keeps the rotations) | same bits |
| the unit vector or a fallback | `normalizedOr` on every vector | same bits |
| integers packed in 64-bit words | `PackedInts` (`packed_cells` keeps the runs of `u16`) | same bits |
| walk through the cells a ray crosses | `VoxelStride64` | same cells and distances, 5 % faster; differs for a null direction only |
| albedo of the specular lobe, Gauss-Legendre rules | `DfgQuad`, `Dfg2`, `GaussRule` | same table. The nodes come in rising order: the sky and the harmonics read them from the last down, which keeps the pinned pictures |
| flux of a shallow-water face | `ShallowFace32::flux` | same bits, same time |
| reach and density of caustics | `Caustic32` | same bits |
| islands of sleeping bodies, order of the render graph | `UnionFind`, `TopoOrder` | same rule: the lowest index first |
| key search and cubic keys of an animation | `KeySearch32`, `QuatCurvef::hermite`, `Curve3f::hermite` | the positions of cubic tracks move in the last bit |

## Cross-checked (ludax keeps its own; `tests/src/calx_oracle.axle`)

Fresnel against `Optics32::fresnelUnpolarised`, Snell against `refractedCosine` and `criticalAngle`, Beer-Lambert against
`beerLambert`, sRGB against `Srgb64`, sin/cos against `Trig64` at 1e6 to 4e8 rad, the upscaler's Halton offsets against `Halton`.
They stay in ludax because they are written in the restricted subset the GLSL translator reads (`light_math.axle`).

## Left alone

- `Fft32`'s fused form: loses to the scalar transform at the default target; `LuxFft` uses the one-stage form (see above).
- `VoxelWalker32`: 2.2 to 2.6 times slower than the hand-written walk; the renderer's walk is the hot loop.
- The scalar `Fast` functions: slower than the hardware on the target the engine builds for.
- `Pure32::expNegSaturatedX8`: 1.2e-7 from `luxExpNeg8`, which the pinned view from under the water would show. `core/simd/lanes` stays.
- `AreaLight32::sphere`: up to 3.7e-6 from `lightSphereIlluminance`, which moves the pinned pictures. The f64 form is the reference of the suite.
- `ColorSpace32` (YCoCg), `F32::remap`: another form of the same formula, so other last bits.
- `maxComponent`: 60 % slower than `vec3MaxComponent`, because it carries a NaN through.
- `BitSet`: of a fixed size, where ludax's grows. `SparseSet`: indices alone, where ludax's carries a value. `BoxGrid`, `ClipPoly`, `FlowField`: another order of answers, which the simulation depends on. `RotatedFan`: not compared.
- `TwoBone3f`, `Fabrik3f`: over points, where `sim/animation/ik` works on a pose.

## Importing

ludax re-exports **nothing** of calx. A program that uses a vector says `use calx::{Vec3f, Mat4f};` and its `axle.toml` carries
`calx = { path = ".../vendor/smalt/vendor/calx" }` next to the `ludax` line. Inside `src/` the same `use calx::{…}` is written. A
helper that calx lacks lives in `core/math/scalar` and is exported by `lib.axle`: `vec3MaxComponent` (the largest of x, y, z).

## Where calx's contract differs from the one ludax had

| Was (ludax) | Is (calx) | Rule |
|---|---|---|
| `Mat4::perspective`, `ortho`, `perspectiveReversed`, `perspectiveInfiniteReversed`: Vulkan, depth 0..1, Y flipped | `Mat4f::perspective` and `orthographic` are **OpenGL** (depth -1..1) | write `perspectiveZoFlipY`, `orthographicZoFlipY`, `perspectiveZoFlipYReversed`, `perspectiveReverseZInfiniteFlipY`. A bare `perspective` compiles and draws a wrong picture |
| `Frustum::fromViewProjection` for a depth 0..1 matrix | `Frustumf::fromViewProjection` is OpenGL | `fromViewProjectionZo`, and `fromViewProjectionReversedZo` for reversed depth |
| `Mat4::inverse`, `lookAt`, `perspective` of degenerate input answer the identity | NaN or infinity; the `…Checked` forms answer `null` | where the input is a user's (`SceneCamera`), use `perspectiveZoFlipYChecked` and fall back to the identity |
| `normalized` of a tiny vector (below 1e-20) is zero | `normalizedOrZero` normalises it | the zero answer is for an exactly zero vector |
| `Vec3::maxComponent` | `maxComponent`, slower and NaN for a NaN | `vec3MaxComponent` |
| `Mat3::normalMatrix` | `inverseTransposed` | |
| `Quat::fromEuler(yaw, pitch, roll)`, `Ry * Rx * Rz` | `Quatf::fromEulerYxz` (`fromEulerXyz` is another order) | |
| `Quat::toMat3`, `toMat4` | `Mat3f::fromQuat(q)`, `Mat4f::fromQuat(q)`; a `Transformf` keeps `toMat4()` | |
| `Aabb::halfSize`, `expandedToPoint`, `merged`, `inflated`, `containsBox`, `fromCenterHalfSize` | `extents`, `expandedToInclude`, `unionWith`, `expandedBy`, `containsAabb`, `fromCenterExtents` | an empty box counts as contained by `containsAabb` |
| `Ray::at`, `Ray::between`, `Sphere::bounds`, `Plane::fromTriangle`, `Mat4::isInvertible` | `pointAt`, `fromPoints`, `boundingAabb`, `fromThreePointsChecked` (`null` when the points are in line), `inverseChecked` (`null` when singular) | |
| `Sphere::enclosing` two spheres, in-place `set`, `mulAddIn`, `negateIn`, `crossIn`, `normalizeIn` | none | written out at the few call sites |
| `Plane {}`, `Aabb {}`, `Transform {}` default | the plane y = 0, the empty box, the identity | |

## Speed

The move of December 2026 (noise, roots, random numbers, albedo table, water flux, 28 December): `dusk --bench --threads 8`, six runs of each binary,
alternated. Trace of a ticking frame 29.5 ms before and 30.1 after (best), 29.6 and 30.7 (median); moving 20.6 and 21.4, 20.9 and 21.6. That is 2 to
3.5 %, about half of it the noise, whose value form computes a gradient and drops it. A step of the shallow water costs the same.
The pinned pictures of `dusk`, `lumen`, `river` and `geyser` are the same byte for byte.

The move of the vectors:

`dusk --bench` before and after the move of the f32 types, binaries alternated in one command (640x360 shown at 1280x720, 23 threads):
ticking trace 11.7 and 12.3 ms before, 11.4 and 11.8 ms after (about 3 %); paced median 15.5 ms before and 15.4 and 16.0 after; the
ray walk alone 63 to 68 ns a pixel before and 44 ns after on a loaded machine, but 41 ns in a quiet run of the earlier binary: the
walk is noise-bound. Not shown to be faster; the hot loops use scalar fields, not the vector methods. The 8-bit pictures (a surface
view and the view from under the water) are bit for bit the same; the HDR hashes of the pinned pictures moved in the last bit and
were refreshed.

What calx does not have yet, and what ludax still duplicates: `doc/design/calx-requests.md`.
