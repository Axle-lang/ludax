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
| CRC-32 of PNG chunks, regions, the command stream | `Crc32::crcSlice8` behind `core/bytes/byte_buf` `Crc32` (`ByteBuf` stores `u8[]`, the type calx takes) | 1.19 µs a KiB before, 0.35 after on 4 MiB, same sums; a range not starting at 0 is copied out (calx takes a prefix) |
| FNV-1a of an asset's bytes | `Hash64::fnv1a64` through `ByteBuf::hash` | same function, same values |

What stays in `core/math/trig.axle`, and why: `sqrt` / `sqrtD` (zero for a negative or not-a-number input: the shading takes the root of
`1 - x*x`, which is -1e-8 now and then), `acos` / `asin` (+ D: the argument is clamped to -1..1, as a dot product of two unit vectors
needs; calx's answer NaN outside the domain), and the quick pair `atan2Quick` / `asinQuick`.

## Cross-checked (ludax keeps its own; `tests/src/calx_oracle.axle`)

Fresnel against `Optics32::fresnelUnpolarised`, Snell against `refractedCosine` and `criticalAngle`, Beer-Lambert against
`beerLambert`, sRGB against `Srgb64`, sin/cos against `Trig64` at 1e6 to 4e8 rad, the upscaler's Halton offsets against `Halton`.
They stay in ludax because they are written in the restricted subset the GLSL translator reads (`light_math.axle`).

## Left alone

- `Fft32`'s fused form: loses to the scalar transform at the default target; `LuxFft` uses the one-stage form (see above).
- `Adler32`: its batching is what `core/bytes/byte_buf` does, over `i32` sums in blocks of 2048 bytes; calx's takes a `u8[]` prefix, so the range copy of a non-zero start would be paid for nothing. The plain two-modulo loop it replaced cost 1.6 ns a byte, the batched one 0.18.
- `VoxelWalker32`: 2.2 to 2.6 times slower than the hand-written walk; the renderer's walk is the hot loop.
- The scalar `Fast` functions: slower than the hardware on the target the engine builds for.
- ludax's `atan2Quick` / `asinQuick`: a coarser, cheaper point than calx's `atan2Fast` (1.2e-5 rad, for table lookups by direction).

## Importing

ludax re-exports **nothing** of calx. A program that uses a vector says `use calx::{Vec3f, Mat4f};` and its `axle.toml` carries
`calx = { path = ".../vendor/smalt/vendor/calx" }` next to the `ludax` line. Inside `src/` the same `use calx::{…}` is written. A
helper that calx lacks lives in `core/math/scalar` and is exported by `lib.axle`: `vec3NormalizedOr`, `vec2NormalizedOr`,
`vec3MaxComponent` (the largest of x, y, z; calx's `maxAbs` is the largest absolute value, a different thing).

## Where calx's contract differs from the one ludax had

| Was (ludax) | Is (calx) | Rule |
|---|---|---|
| `Mat4::perspective`, `ortho`, `perspectiveReversed`, `perspectiveInfiniteReversed`: Vulkan, depth 0..1, Y flipped | `Mat4f::perspective` and `orthographic` are **OpenGL** (depth -1..1) | write `perspectiveZoFlipY`, `orthographicZoFlipY`, `perspectiveZoFlipYReversed`, `perspectiveReverseZInfiniteFlipY`. A bare `perspective` compiles and draws a wrong picture |
| `Frustum::fromViewProjection` for a depth 0..1 matrix | `Frustumf::fromViewProjection` is OpenGL | `fromViewProjectionZo`, and `fromViewProjectionReversedZo` for reversed depth |
| `Mat4::inverse`, `lookAt`, `perspective` of degenerate input answer the identity | NaN or infinity; the `…Checked` forms answer `null` | where the input is a user's (`SceneCamera`), use `perspectiveZoFlipYChecked` and fall back to the identity |
| `normalized` of a tiny vector (below 1e-20) is zero | `normalizedOrZero` normalises it | the zero answer is for an exactly zero vector |
| `Vec3::maxComponent` | none | `vec3MaxComponent` |
| `Mat3::normalMatrix` | `inverseTransposed` | |
| `Quat::fromEuler(yaw, pitch, roll)`, `Ry * Rx * Rz` | `Quatf::fromEulerYxz` (`fromEulerXyz` is another order) | |
| `Quat::toMat3`, `toMat4` | `Mat3f::fromQuat(q)`, `Mat4f::fromQuat(q)`; a `Transformf` keeps `toMat4()` | |
| `Aabb::halfSize`, `expandedToPoint`, `merged`, `inflated`, `containsBox`, `fromCenterHalfSize` | `extents`, `expandedToInclude`, `unionWith`, `expandedBy`, `containsAabb`, `fromCenterExtents` | an empty box counts as contained by `containsAabb` |
| `Ray::at`, `Ray::between`, `Sphere::bounds`, `Plane::fromTriangle`, `Mat4::isInvertible` | `pointAt`, `fromPoints`, `boundingAabb`, `fromThreePointsChecked` (`null` when the points are in line), `inverseChecked` (`null` when singular) | |
| `Sphere::enclosing` two spheres, in-place `set`, `mulAddIn`, `negateIn`, `crossIn`, `normalizeIn` | none | written out at the few call sites |
| `Frustum {}`, `Plane {}`, `Ray {}`, `Aabb {}`, `Transform {}` default | no field defaults for these (a `Mat4f`, `Mat3f`, `Quatf` default is the identity) | give the fields, or hold a `Frustumf | null` |

## Speed

`dusk --bench` before and after the move of the f32 types, binaries alternated in one command (640x360 shown at 1280x720, 23 threads):
ticking trace 11.7 and 12.3 ms before, 11.4 and 11.8 ms after (about 3 %); paced median 15.5 ms before and 15.4 and 16.0 after; the
ray walk alone 63 to 68 ns a pixel before and 44 ns after on a loaded machine, but 41 ns in a quiet run of the earlier binary: the
walk is noise-bound. Not shown to be faster; the hot loops use scalar fields, not the vector methods. The 8-bit pictures (a surface
view and the view from under the water) are bit for bit the same; the HDR hashes of the pinned pictures moved in the last bit and
were refreshed.

What calx does not have yet, and what ludax still duplicates: `doc/design/calx-requests.md`.
