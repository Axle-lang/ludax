<div align="center">

<img src="doc/img/banner.png" alt="ludax: a game engine built from small, reusable bricks, written in Axle" width="100%">

<br>

<p>
  <a href="https://axle-lang.dev"><img alt="Axle 0.25 or newer" src="https://img.shields.io/badge/axle-0.25%2B-5B4BE1?style=flat-square&labelColor=1b1b2b"></a>
  <img alt="Rendering: on the CPU" src="https://img.shields.io/badge/rendering-CPU-FF7A45?style=flat-square&labelColor=1b1b2b">
  <a href="https://github.com/Axle-lang/calx"><img alt="Dependency: calx, the maths" src="https://img.shields.io/badge/dependency-calx%20(maths)-2E7D32?style=flat-square&labelColor=1b1b2b"></a>
  <a href="#status"><img alt="Status: early" src="https://img.shields.io/badge/status-early-1D6FB8?style=flat-square&labelColor=1b1b2b"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-555555?style=flat-square&labelColor=1b1b2b"></a>
</p>

[Quick start](#quick-start) · [What's inside](#whats-inside) · [Examples](#examples) · [Architecture](#architecture) · [Physics](#physics-is-moving-out) · [Status](#status) · [Documentation](#documentation)

</div>

---

ludax is a game engine written in [Axle](https://axle-lang.dev). It is a set of bricks: take the entity store without the renderer,
the renderer without the audio, or all of it. Nothing in it belongs to one kind of game.

<table>
<tr>
<td width="33%"><img alt="A suspension bridge at sunset over a rough sea, the lit city behind it" src="doc/img/dusk-bridge.jpg"></td>
<td width="33%"><img alt="A glowing purple portal at the end of a wooden pier, between two lanterns" src="doc/img/dusk-portal.jpg"></td>
<td width="33%"><img alt="Red plastic and gold spheres, from smooth to rough, on a tiled floor with their shadows" src="doc/img/prism-materials.jpg"></td>
</tr>
<tr>
<td align="center"><em><code>dusk</code><br>sea, sky and lamps</em></td>
<td align="center"><em><code>dusk</code><br>glow, particles, lanterns</em></td>
<td align="center"><em><code>prism</code><br>materials, from smooth to rough</em></td>
</tr>
</table>

<div align="center"><em>Computed on the CPU by the engine. No GPU, no retouching.</em></div>

## Why ludax

- **Light you can check.** The lighting follows a written [contract](doc/spec/lighting.md), and its [formulas](doc/spec/lighting-math.md)
  are tested against independent mathematics, not against yesterday's picture.
- **Same input, same bits.** A simulation or a frame gives the same result on every run, whatever the number of threads. A replay is
  a list of inputs. [How →](doc/handbook/concepts/02-determinism.md)
- **Bricks, not a framework.** Six layers, and imports only go down. The main loop never reads a clock: you give it the time.
- **Costs are written down.** Each heavy mechanism has a [handbook](doc/handbook/README.md) chapter with its algorithm, its measured
  cost, and [what was tried and dropped](doc/handbook/history/techniques.md).

> *Ludus* is Latin for a game.

## Quick start

You need **Axle 0.25 or newer** (`axle --version`). The libraries come as git submodules, so clone with them:

```sh
git clone --recursive https://github.com/Axle-lang/ludax
```

In a clone that is already there: `git submodule update --init --recursive`.

**See it first.** `dusk` opens a window on a harbour at sunset. Fly with WASD and the mouse.

```sh
cd ludax/examples/rendering/dusk
axle build -O 3
./target/dusk
```

**Then write your own**, in a folder beside `ludax`:

```toml
# your-game/axle.toml
[package]
name = "your-game"
version = "0.1.0"

[dependencies]
ludax = { path = "../ludax" }
calx = { path = "../ludax/vendor/smalt/vendor/calx" }

[profile.dev]
opt-level = 3
```

```rs
// your-game/src/main.axle
use calx::Vec3d;
use ludax::{ComponentStore, EntityId, Join2, World};

/** One step of the simulation: 1/64 of a second. */
const STEP : f64 = 0.015625;

fn main() : i32 {
    let world : World = new World();
    let places : ComponentStore<Vec3d> = new ComponentStore<Vec3d>();
    let speeds : ComponentStore<Vec3d> = new ComponentStore<Vec3d>();

    let ship : EntityId = world.create();
    places.add(world, ship, Vec3d::zero());
    speeds.add(world, ship, Vec3d::make(2.0, 0.0, 0.0));

    for (tick of 0..64) {
        // Every entity that has both a place and a speed.
        let moving : Join2<Vec3d, Vec3d> = new Join2<Vec3d, Vec3d>(places.len(), speeds.len());
        while (moving.next(world, places, speeds)) {
            let id : EntityId = moving.entity();
            places.set(world, id, places.get(id).plus(speeds.get(id).scaled(STEP)));
        }
    }

    println("after one second the ship is at x = ${places.get(ship).x}");
    return 0;
}
```

```text
after one second the ship is at x = 2
```

ludax opens no window by itself: a program that wants one also depends on [smalt](https://github.com/Axle-lang/smalt)
(`../ludax/vendor/smalt`), as `dusk` does.

## What's inside

| Area | What you get |
|---|---|
| **Worlds** | entities with generations, component stores and joins, a scene tree saved to JSON, spatial grids, cell streaming, chunked worlds that can be edited and saved |
| **Light** | physical sky, sun and moon, soft shadows, area lights, GGX materials, one traced bounce, light flooded through cells, exposure, bloom and tone curve |
| **Sea and air** | an FFT ocean with reflection, refraction and caustics, the view from under the water, fog and light shafts |
| **Rendering** | scene extraction, a command stream you can serialise, a render graph, a deterministic CPU backend, temporal upscaling, a 2D interface |
| **Animation** | skeletons, clips, blending and crossfades, root motion, events, inverse kinematics, skinning |
| **Audio** | a software mixer with buses, 3D sound, Doppler, music crossfades and a synthesiser |
| **Navigation** | grid A*, flow fields, navigation meshes, steering |
| **Game systems** | particles, arcade vehicles, missions, time of day and weather |
| **Assets** | glTF and `.bbmodel` import, PNG, WAV, JSON, NBT, zip, deflate and LZ4, a virtual file system, an asset database with hot reload |
| **Runtime** | a fixed-step main loop, input you can record and replay, action maps, typed settings |
| **Core** | containers, a job pool, hashes, stable ids, a profiler, a test harness |

Vectors, matrices, noise and random numbers are [calx](https://github.com/Axle-lang/calx)'s. The complete list of names is
[`src/lib.axle`](src/lib.axle), and [`doc/modules`](doc/modules/README.md) says what each file does.

## Examples

`cd` into one, `axle build -O 3`, then run `./target/<name>`. Those of `engine/` and `rendering/` have a README with their options.

| To see | Run | What it shows |
|---|---|---|
| **Light** | [`rendering/dusk`](examples/rendering/dusk) | a harbour at sunset: city, bridge, sea, lanterns |
| | [`rendering/lumen`](examples/rendering/lumen) | a voxel valley with a lake, a forest and a crystal cave, by day and by night |
| | [`rendering/glint`](examples/rendering/glint) | one patch of sea and one light |
| | [`rendering/lightlab`](examples/rendering/lightlab) | scenes whose light has a known answer, measured in the picture |
| **Worlds** | [`engine/orrery`](examples/engine/orrery) | entities, a scene tree and a fixed step |
| | [`engine/voxelwalk`](examples/engine/voxelwalk) | a streamed voxel world, edited, saved and reloaded |
| | [`engine/frontier`](examples/engine/frontier) | an open-world drive with a mission |
| **Characters and sound** | [`engine/wayfarer`](examples/engine/wayfarer) | path finding, crowds and animation |
| | [`engine/chimes`](examples/engine/chimes) | a 3D sound scene made in code |
| **Assets and pictures** | [`engine/assetdb`](examples/engine/assetdb) | virtual files, glTF and hot reload |
| | [`engine/texlab`](examples/engine/texlab) | images, PNG and mip-mapped textures |
| | [`engine/prism`](examples/engine/prism) | the render graph and the CPU backend |
| **Small games** | [`games/bastion`](games/bastion), [`games/stardrift`](games/stardrift) | a tower defence, and a space shooter |

The `engine/` examples need no window, and check their own results.

## Architecture

<p align="center"><img src="doc/img/architecture.png" alt="The six layers of ludax, from core at the bottom to runtime at the top, above calx and smalt" width="820"></p>

A module imports from its own layer or below, never above. The operating system stays behind ports (`win32`, `posix`), one folder for
each platform. The rules, and where a new file goes: [`doc/guide/architecture.md`](doc/guide/architecture.md).

## Physics is moving out

Physics will get its own repository. Until then it is still here, it works and it is tested:

| Today | What it is | Shown by |
|---|---|---|
| `src/sim/kinetic` | rigid bodies: contacts, solver, joints, sleeping, ray and overlap queries | [`engine/kinetic`](examples/engine/kinetic) |
| `src/sim/fluid` | simulated water: columns, shallow water, spray | [`water/`](examples/water): `river`, `geyser`, `intermittent`, `cascade` |

Both import only `core` and calx, and no other part of the engine imports them, so the rest of ludax does not change when they leave.
If you use them, expect their import paths to change. The sea in the pictures above is not concerned: it belongs to the renderer.

## Status

ludax is early: names and formats still change.

| | |
|---|---|
| **Works today** | everything under [What's inside](#whats-inside), on Windows, with tests |
| **Linux** | a declared target with its own port; not verified for this version |
| **GPU** | not started: pictures are computed on the CPU |
| **Audio output** | sound is rendered to a buffer or a WAV file; nothing drives a sound card yet |
| **Editor** | not started |

`dusk` in motion takes 17.3 ms a frame, computed at 640x360 and shown at 1280x720, on 23 threads of a Ryzen 9 9900X (measured on
2026-11-23). The limits of each part are in the [roadmap](doc/roadmap.md).

## Tests

```sh
cd tests && axle build -O 3 && ./target/tests    # every engine suite; the exit status is the number of failures
tools/examples.sh                                # builds the examples and runs those that check themselves
tools/fmt.sh --check                             # formatting
```

On 2026-12-28, with Axle 0.25.0 on Windows: 5,770 checks, 2 failures. Both are about files whose name is not ASCII.

## Documentation

| Document | What you find there |
|---|---|
| [`doc/README.md`](doc/README.md) | where to look, by question |
| [`doc/modules/`](doc/modules/README.md) | what every file does |
| [`doc/handbook/`](doc/handbook/README.md) | how the mechanisms work, and what they cost |
| [`doc/spec/`](doc/spec/) | the contracts: rendering, lighting, fluids |
| [`doc/roadmap.md`](doc/roadmap.md) | what is done, partial, not started |
| [`CLAUDE.md`](CLAUDE.md), [`doc/guide/style.md`](doc/guide/style.md) | the rules to follow before contributing |

## License

[MIT](LICENSE).
