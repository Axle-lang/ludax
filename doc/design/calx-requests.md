# What ludax still asks of calx

The first list (checked against calx `5de5fe7`, 5 December 2026) named what a game engine needs and calx did not have. calx `a107225`, pinned on
28 December 2026, delivers nearly all of it: noise with gradients and footprints, contact manifolds, GJK and EPA, mass properties, visible-normal
sampling, exact sphere and disc light, the shallow-water face, inverse kinematics, springs, sound, union-find and more (its `CHANGELOG.md`, "Generic
functions asked for by an engine"). What ludax took from it, and what it left, with the reason, is in `doc/guide/calx.md`.

This page holds what is left. **[bits]** marks code that feeds pinned pictures or saved worlds: a replacement must give the same bits, or the move is
a visible change.

## 1. Speed where ludax now calls calx

| Function | What was measured | Wanted |
|---|---|---|
| `LatticeNoise32::value2Xz`, `value2`, `value3` | they compute the gradient and drop it: `value2Xz` 14.6 against 14.2, `value3` 25.9 against 24.7 for the form without it (same bits) | a body of their own, without the slopes |
| `LatticeNoise32::value2Grad` | 16.1 against 14.3 for ludax's former form | the same bits at the former speed |
| `Vec3f.normalizedOr` | 3.23 against 3.01 | the test on the squared length, before the division, not on the three components after it |
| `Vec3f.maxComponent` | 1.40 against 0.87 for two comparisons | a form that does not promise anything for a NaN (`maxComponentFast`); ludax keeps `vec3MaxComponent` for this alone |

The figures are milliseconds for one loop of the comparison program, one thread. In the real loop (`dusk --bench`, 8 threads, alternated) the whole move to
calx costs 2 to 3.5 % of the trace, and the noise is about half of it.

## 2. Same formula, other last bits

ludax keeps its copy of each of these, because the pinned pictures would move. They can be settled only by calx offering the other form, or by ludax
accepting new pins.

| ludax | calx | Difference | Seen in |
|---|---|---|---|
| `luxExpNeg8`, `luxExp2Neg8` | `Pure32::expNegSaturatedX8`, `exp2NegSaturatedX8` | up to 1.2e-7 | the view from under the water, which is frozen |
| `lightSphereIlluminance` | `AreaLight32::sphere` | up to 3.7e-6 | the pinned HDR pictures of `dusk` |
| `luxToYCoCg`, `luxFromYCoCg` | `ColorSpace32` | up to 1.2e-7 | the history clip |
| `remap`, `remapD` | `F32::remap`, `F64::remap` | last bit (calx goes through `lerp`) | not tried |

## 3. Containers that grow

`BitSet` has a size fixed at construction. ludax's grows on insertion. A `growTo(n)` that keeps the content, as calx's `SparseSet` has, would let ludax
drop its own. ludax's `SparseSet<T>` stays: it carries a value beside each index, calx's the index alone.

## 4. Contracts

1. **`Mat4f::perspective` is OpenGL's.** `perspectiveGl` and `perspectiveZo` now exist; the bare name still compiles and draws a wrong picture under
   Vulkan or Direct3D. Deprecate it.
2. **`Noise32` and `Noise64` disagree**, one hashing, the other reading a table, so a world cannot move from f32 to f64. `LatticeNoise32` has no f64 twin.

## 5. Not compared yet

calx has these and ludax still has its own. Nobody has checked the answers against each other; that comes first, then the swap.

| ludax | calx | What to compare |
|---|---|---|
| `render/light/brdf/light_vndf`, the multiple scattering of `light_brdf` | `Vndf32`, `MultiScatter32` | last bits **[bits]**; these files keep to the subset the GLSL translator reads |
| `sim/kinetic/contact/narrow_basic`, `narrow_box`, `sim/kinetic/shape/clip_poly` | `Manifold3d`, `ClipPoly3d` | order of the points, which the solver depends on **[bits]** |
| `sim/kinetic/shape/kinetic_geometry`, inertia in `shape` | `Nearest3d`, `SegmentBox3d`, `MassProps3d` | the threshold for a segment of no length; last bits **[bits]** |
| `sim/kinetic/physics_query` `rayCapsule` | `rayCapsule` of `geometry/query/rayround3d` | a ray that starts inside |
| `kinetic/contact/broad_phase`, `kinetic_sort` | `SweepAndPrune`, `SortKey64` | order of the pairs **[bits]** |
| `sim/navigation/grid/flow_field`, `grid_pathfinder`, `mesh/funnel` | `FlowField`, `AStar`, `Funnel` | order among equal costs |
| `world/spatial/neighbor_grid`, `spatial_grid` | `NeighborGrid`, `BoxGrid` | order of the answers, dense bound |
| `render/cpu/cpu_bvh` | `Bvh` | speed |
| `render/light/bake/ray_pattern` | `RotatedFan` | the directions **[bits]** |
| `sim/audio/audio_math`, `audio_spatial`, the filters of `synth` | `Pure64`, `AudioGain32`, `Biquad` | last bits of rendered clips **[bits]** |
| `luxPlaneFootprint` | `Footprint32` | the footprint at grazing angles |
| the constants, densities and phase functions of `light_sky` | `EarthAir64`, `Scattering64` | the values themselves **[bits]** |

`sim/kinetic` is meant to leave for its own repository; its rows are best settled then.

## 6. Not for calx

Named so that nobody files them again: `Vec<T>`, `Map`, `Ring`, `Heap` and the slab (language-level containers, a candidate for Axle's
`std::collections`); MD5 and SHA-256; base64, UTF-8 and text scanning; image, audio and archive codecs; anything that takes a `Skeleton`, a `BodyStore`,
a chunk or a render graph. The shading functions written in the restricted subset the GLSL translator reads (`light_math` and its users) keep their
own spelling even where calx has the same formula; they are compared against calx in `tests/src/calx_oracle.axle`.

## 7. What the compiler blocks

Tried with Axle 0.25.0:

- a trait-typed field is refused, `Shared<Trait>` included (E0709), so a class cannot *hold* a noise, a hash or a support function chosen by its user;
- in a class generic over `T : Trait` that holds a `Shared<T>`, the trait's methods are not found (E0015), and a generic method with a bound does not see
  its type parameter (E0014);
- so "a function as a parameter" means a trait-typed *argument*, or a closed `enum`.
