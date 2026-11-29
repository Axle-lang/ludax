# CLAUDE.md — ludax

**Ludax** is a game engine written in **Axle**: entities and worlds, physics, animation, audio, an asset pipeline
and a renderer whose lighting is meant to be provably right, on top of the platform library
[smalt](https://github.com/Axle-lang/smalt). Source is `src/**.axle`, config `axle.toml`. Read
`doc/guide/architecture.md` before moving or adding a file, and `doc/guide/style.md` before writing one. `doc/handbook/README.md`
is the handbook of the heavy mechanisms (mathematics, algorithms, costs, history): read its chapter before touching
a ray walk, the sky, the shading or the display, and its `standards/01-hot-loop-rules.md` before writing a loop that
runs for every pixel.

## Where code goes

Layers, bottom to top. A module imports from its own layer or below — never above, never a sibling feature layer.

| Layer | Directory | Holds |
|---|---|---|
| 1 | `src/core` | maths, memory, containers, ids, random, time, log, jobs, profiler, the test harness |
| 2 | `src/data` | assets, importers, serialisation |
| 3 | `src/world` | ECS, scenes, transforms, spatial indices |
| 4 | `src/sim` | physics (`kinetic`), animation, audio, navigation, gameplay |
| 5 | `src/render` | scene extraction, render graph, backends, lighting |
| 6 | `src/runtime` | main loop, game modules, settings |
| 7 | `src/voxel`, `src/openworld` | content modules; they never import each other |

Above the library are programs, each its own package that depends on `ludax` by path: `examples/<theme>/<name>` (what
the engine can do: `engine`, `water`, `rendering`) and `games/<name>` (`bastion`, `stardrift`, and `blockland`, the
Minecraft-format game: a library `src/lib.axle` with its own tests in `games/blockland/tests`, and the program
`src/main.axle` + `src/app`). The engine never imports a game or an example; nothing Minecraft-specific lives in `src/`.
The path-lit picture (sky, shading, bloom, tone) is `src/render/pathlight`, shared by `examples/rendering/lumen` and
`blockland`.

## Rules of the code

- **Visibility is part of the design.** A declaration is private until something outside its file needs it; then
  `pub(crate)` for the library's own use; `pub` only for what a game may call. Every `pub` item has a `/** … */`
  comment that says what it is for, not how it works.
- **A file starts with a header** `// name — one line`, then a paragraph on what it owns and why. A file past about
  700 lines is doing two jobs: split it along the jobs.
- **No fixed-size array as a value** (`T[N]`): Axle 0.18.3 miscompiles writes through them. Vectors and matrices
  are scalar fields; bulk data is `T[]` from `malloc` or a container of ours.
- **Structures for what they are**: `struct` for plain data, copied; `class` for identity and state that changes;
  `enum` + `match` for a closed set of cases (never an `if` ladder over a tag); `trait` for a seam with several
  implementers; free `fn` for a computation with no state; `pub const` for a named number.
- **f32 on hot paths, f64 for positions in the world.** A float literal next to an `f32` is an `f64` in `let`: use the
  typed constants of `core/math/scalar` or `as f32`. No `sin`/`cos` from libm in code that must be deterministic.
- **Determinism is a feature**: no wall clock in the simulation, no iteration order that depends on a hash or a
  thread, random numbers from an explicit `Pcg32`.
- **No operator overloading in Axle**: operations are named methods (`a.plus(b)`). The forms that update a value
  in place are `mut self` methods named `…In` (`a.addIn(b)`). A `mut` struct parameter is the caller's own value (since 0.19), but we still
  return values instead of writing through parameters. the vectors, matrices, rotations, transforms and shapes are **calx's**
  (`Vec3f`, `Vec3d`, `Mat4f`, `Quatf`, `Aabb3f`, …; `doc/guide/calx.md`): `use calx::{…}` directly, ludax re-exports none. Projections
  are the `Zo` forms (`perspectiveZoFlipY`, `Frustumf::fromViewProjectionZo`); the bare ones are OpenGL.
- **Float literals next to `f32` are `f64`** (`x * 0.5`, `1.0 / x` fail in `let`): write `(0.5 as f32)`. Float
  division by zero traps, so every divide is guarded.
- **Method chains break at the dots**, one call per line; `axle fmt` keeps the layout canonical, so it is run
  on every source file.
- **Comments say why**, not what. No commented-out code. No `TODO` without a name and a reason.
- **Strings read out of a list are only borrowed from it**: copy before the list goes (`fresh`).
- **Top-level names are global to the package** (Axle 0.18.3): two files may not both declare `fn helper` or
  `const LIMIT`, whatever their directory (E0003). Give free functions and constants an area prefix
  (`jobsDrain`), or make them `static fn`s of a class.
- **A trait needs one implementor inside the library** (else E0605 when it is a parameter type), and a class
  cannot be stored in a trait-typed field (E0709): hold a concrete type or make the owner generic over it.
- **No `string` elements in our generic containers** (a generic `T[]` of strings double-frees on growth in
  0.18.3): use `StringInterner`/`StringMap`, or std `ArrayList<string>`. Contract violations on a container
  (bad index, `pop` on empty) abort; ask first with `has`/`isEmpty`/`getOr`.
- **Build for speed with `-O 3`**: `-O 1` is 3-4× slower. The game, lumen and the test packages set `[profile.dev] opt-level = 3`, so a plain `axle build` there is the fast one; a new package must do the same. Pin the compiler (`axle --version`; the code builds with 0.19.0-dev 93b6b5e).
- **`let mut` only where the compiler asks for it**: a binding that is itself assigned (`x = …`, `x += …`, `x[i] = …`,
  `x.field = …`: E0004). A plain `let` is enough to call a `mut self` method of a class or struct, or to pass a struct to a
  `mut` parameter: the callee's `mut` is the permission. A `self` method may not call a `mut self` one (E0283).

## Checks

```sh
tools/fmt.sh --check              # formatting (never a bare `axle fmt`: it rewrites vendor/smalt)
cd tests && axle build -O 3 && ./target/tests    # every engine suite; exit status = number of failures
cd games/blockland/tests && axle build -O 3 && ./target/blockland_tests   # the game's suites (Minecraft formats, worldgen, play)
tools/suites.sh                   # every `pub class *Suite` is called from the main.axle of its test project
tools/examples.sh                 # builds every example and runs the ones that check themselves
```

Tests are Axle programs: one suite per area under `tests/src`, each a `pub class <Area>Suite` with
`static fn run(c : Checks)`; `main.axle` runs them all. A bug fixed gets a check that failed before the fix.
