# CLAUDE.md — ludax

**Ludax** is a game engine written in **Axle**: worlds and entities, physics, animation, audio, an asset pipeline and a renderer
whose lighting is meant to be provably right, on top of the platform library [smalt](https://github.com/Axle-lang/smalt).
Source is `src/**.axle`, configuration `axle.toml`.

## Read before you write

| You are about to… | Read first |
|---|---|
| move or add a file | `doc/guide/architecture.md` |
| write a file | `doc/guide/style.md` |
| use vectors, matrices, quaternions | `doc/guide/calx.md` |
| touch a ray walk, the sky, shading or the display | its chapter of `doc/handbook/README.md` |
| write a loop that runs for every pixel | `doc/handbook/standards/01-hot-loop-rules.md` |

A folder that has its own `CLAUDE.md` (`mc/`, `games/<name>/`) adds rules for that folder: read it before working there.

## Where code goes

Layers, bottom to top. A module imports from its own layer or below: never above, never a sibling feature layer.

| Layer | Directory | Holds |
|---|---|---|
| 1 | `src/core` | maths, the lane exponential, fields, memory, containers, bytes and text, hashes, ids, time, log, jobs, profiler, process, the test harness |
| 2 | `src/data` | files and folders, codecs, archives, images, audio, models, serialisation, the virtual file system and packs, the asset database |
| 3 | `src/world` | ECS, scenes, spatial queries (grid, neighbours, cell walk, ground height), cell streaming, worlds made of cells (`cells`: chunks, grid, streamed world) and a stock terrain |
| 4 | `src/sim` | physics (`kinetic`), water (`fluid`), animation, audio, navigation, particles, vehicles, missions, time of day and weather (`environment`) |
| 5 | `src/render` | scene extraction, commands, render graph, everything about light (`light`), environment (water, media), surfaces, image, CPU backend, 2D interface |
| 6 | `src/runtime` | main loop, game modules, settings |

Above the library are programs, each its own package depending on `ludax` by path: `examples/<theme>/<name>` (what the engine can do)
and `games/<name>`. The engine imports no example, no game and no package outside `src/`; nothing specific to one game lives in `src/`,
and no game is named in its code, comments, tests or guides: a format is described by what it is.

Platform seams are ports: `src/<area>/<feature>/<port>/sys_*.axle` holds one platform's side (`win32`, `posix`), declared in
`axle.toml`; the face a program sees sits one folder up and is the only importer.

## The language, Axle 0.25

**Declarations**
- Visibility is part of the design: private until something outside the file needs it, then `pub(crate)`, `pub` only for what a game may
  call. Every `pub` item has a `/** … */` comment saying what it is for, not how it works.
- A file starts with `// name — one line` and a paragraph on what it owns and why. Past ~700 lines it is doing two jobs: split it.
- Pick the construct by what the thing is: `struct` plain copied data, `class` identity and changing state, `enum` + `match` a closed
  set (never an `if` ladder over a tag), `trait` a seam with several implementers, free `fn` a stateless computation, `pub const` a
  named number. An enum gets a companion class of `static fn`s: there are no `impl` blocks.
- Top-level names are global to the package (E0003): prefix free functions and constants with their area (`jobsDrain`) or make them
  `static fn`s of a class. A struct declared after a class in the same file is not seen: structs get their own file.
- A trait needs one implementor in the library (E0605); a class cannot be stored in a trait-typed field (E0709).
- Reserved, so never names: `type of own drop class var use spawn impl is`. There is no `if` expression: use the ternary.
- An enum payload is a scalar, `string`, enum, class or `Shared`; a struct (`Vec3f`) is not allowed (E0001): put it in a struct
  next to a payload-free enum kind.

**Numbers**
- Nothing converts implicitly when it loses something: `i64`→`i32`, `f64`→`f32`, integer→float all need `as`. A bare `let x = 0.5`
  is `f64`; a literal beside an `f32` takes its width. Float division by zero traps: guard every divide.
- `f32` on hot paths, `f64` for positions in the world. No libm `sin`/`cos` where results must be deterministic (calx's `Trig32`, `Pure64`).
- Determinism is a feature: no wall clock in a simulation, no order that depends on a hash or a thread, random numbers from an
  explicit `Pcg32` (calx's).

**Ownership and mutability**
- `var` only where the body reassigns the binding (`x = …`, `x += …`, `x[i] = …`, `x.field = …`); anything else is `let`.
- A call passes a variable to a `mut` parameter as `mut x`, gives a value to an `own` parameter as `own x`, and reads a partly changed
  struct out with `copy`. A parameter is never reassigned or shadowed. A `mut` parameter that is never mutated is E0281; a temporary
  cannot be passed `mut` (E0795); a class parameter is mutated only if declared `mut`, and a `self` method may not call a `mut self`
  one (E0283).
- A borrowed parameter cannot be stored in a field or returned (E0513): take `own` or `Shared<T>`.
- No fixed-size array as a value (`T[N]`): bulk data is `T[]` or one of our containers; vectors and matrices are scalar fields.
- No operator overloading: operations are named methods (`a.plus(b)`); updating in place is a `mut self` method named `…In`. Return
  values instead of writing through parameters.

**Containers and strings**
- Strings read out of a list are only borrowed from it: copy before the list goes.
- No `string` elements in our generic containers: use `StringInterner`, `StringMap` or std `ArrayList<string>`. A std `ArrayList` of
  classes does not work (E0604): use ludax's `Vec<T>`, which cannot be a function parameter, so hold it in a field.
- A container contract violation (bad index, `pop` on empty) aborts: ask first with `has`, `isEmpty`, `getOr`. `substring` can abort too.

**Style**
- Method chains break at the dots, one call per line; `tools/fmt.sh` keeps the layout canonical and the formatter rewraps long
  strings, so re-read a line before replacing text in it.
- Comments say why, never what or what changed. No commented-out code; no `TODO` without a name and a reason.
- Source files are UTF-8 with `\n` endings.

## Vectors and matrices: calx

Vectors, matrices, rotations, transforms and shapes are calx's (`use calx::{Vec3f, Vec3d, Mat4f, Quatf, Aabb3f, Ray3f}`); ludax
re-exports none. `Vec3d` for positions in the world, `Vec3f` on render paths. Operations are named (`plus`, `scaled`, `lerp`, `dot`,
`normalizedOrZero`): look in calx before writing a helper, and add a missing general one to calx or `src/core/math`, not to a game.
Projections are the `Zo` forms (`perspectiveZoFlipY`, `Frustumf::fromViewProjectionZo`); the bare ones are OpenGL.

## Working agreements

- **Never commit**, nor let an agent, unless asked. No `Co-Authored-By` trailer. At most three agents at once, each in its own folder.
- **Never a bare `axle fmt`**: it rewrites `vendor/smalt`. Use `tools/fmt.sh` (or `axle fmt` on explicit, non-empty paths).
- **Build with `-O 3`**; a package sets `[profile.dev] opt-level = 3` so a plain `axle build` is the fast one. The code needs Axle 0.25.0
  or newer (`axle = ">=0.25"` in each manifest). Run builds through `tools/lowprio.sh`.
- **Stop only processes you started**, and never write to the user's own data folders or saves.
- **A bug fixed gets the check that failed before it.** Test against the specification, not against what the code happens to give.
- **A number that gates the build moves only on purpose**, and is said aloud. A change meant to be invisible leaves pictures equal byte
  for byte (`cmp` a build made before against one made after).
- **Layout is part of the job**: folders by responsibility, nesting where a folder passes ~10 files, one class or closed group a file.

## Performance

Measure before and after, on a quiet machine (a running build or agent makes timings swing ±50 %), alternating the old and the new
executable and keeping the best of each. A micro-benchmark does not decide: confirm in the real loop. Prefer what is provably equal
(compute a shared term once, look a section up once for eight cells, stop a walk where nothing can be) before what changes bits
(an `f32` approximation). The cost model and the history are in the handbook.

## Checks

```sh
tools/fmt.sh --check                                  # formatting
cd tests && axle build -O 3 && ./target/tests         # every engine suite; exit status = number of failures
tools/suites.sh                                       # every `pub class *Suite` is run by the main.axle of its test project
tools/examples.sh                                     # builds every example and runs those that check themselves
```

Tests are Axle programs: one suite per area under `tests/src`, a `pub class <Area>Suite` with `static fn run(c : Checks)`, called
from `main.axle`.
