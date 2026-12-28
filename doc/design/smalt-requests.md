# What ludax asks of smalt

Two parts. **Part A** (sections 1 to 5) is about memory access in hot loops. **Part B** (sections 6 to 15) is what the platform library
lacks for an engine and its games, checked against smalt `7a07a50` (13 December 2026; `b826d11`, pinned on 28 December, answers none of them yet) by reading its sources, its `LIMITATIONS.md`, and what
ludax and its programs wrote for themselves in its absence.

# Part A: checked, typed memory

Found while reading the compiler's own account of a hot loop (`axle build --emit checks`, `--emit decisions`, `--emit llvm`) in
blockland's ray walk. Each request says what is missing, the evidence, and the shape that would fill it. None of them changes a
picture: they remove work the program proves true and the compiler cannot.

## 1. A typed, sized, sealed container between `T[]` and `Mem`

**What is missing.** smalt has two ends and nothing between them. `T[]` is checked on every access, which is right for most
code and costs a compare and a branch in a loop that runs billions of times. `Mem` (`kernel/mem.axle`) is unchecked, but it is an
`i64` address with no type and no length: its own header says the block's length "is the caller's knowledge". A renderer that
has proved an index therefore has two bad choices: pay the guard, or drop to untyped addresses and lose the element type and the
length for good.

**Evidence.** `--emit checks` on blockland at `-O 3` lists 2769 guards kept, 1295 of them in loops. In `McTracer.trace` the ones
that matter are the reads of the per-section caches, written
`cache[base + (((cy & 15) << 8) | ((cz & 15) << 4) | (cx & 15))]`. The analysis refuses each with `NoRecognisedLengthAccessor` /
`NoUpperRelation`: it cannot relate `base` to the array's length, although `base` is always a whole section's slice of it and the
masked part is always below 4096. We now write `unsafe { getUnchecked(...) }` by hand at three sites, with the argument in a
comment. That argument belongs in a type, once, not at every call.

**Shape.** A class `Cells<T>` (or per element width, if generic classes keep hitting the trait limits) that owns `n × S`
elements, `S` a power of two fixed at construction:

- `slice(i : i32) : CellSlice` checks `0 <= i < n` once and returns a small copied struct holding the base offset. Only `Cells`
  can build one.
- `at(s : CellSlice, packed : i32) : T` reads element `s.base + (packed & (S - 1))` with `getUnchecked` inside the class. Base is a
  multiple of `S` and the index is masked, so the read is in range by construction.
- `put(...)` the same, `mut self`.
- No `unsafe` in the caller. `unsafe` appears in one file, next to tests that hit the first and last cell of the first and last
  slice, and a debug build flag that re-checks every access.

The same type serves the section caches (`cache`, `gap`, `edge`), the light arrays and the chunk palettes.

## 2. Table ids that are in range because only the table can make them

**What is missing.** Registry tables (`kinds`, `faceTex`, `overlay`, `emission`, `boxStart`) are indexed by a block state taken
from the world, a cache or a palette. Every read pays a guard for an index that is a valid state by construction, because the
only producer of a state is the registry that sized the table.

**Evidence.** The same `--emit checks` output keeps 27 guards in `render_trace.axle` alone, a dozen of them of this kind
(`kinds[s]`, `self.table.faceTex[s * 6 + face]`, `self.view.light.emission[s]`).

**Shape.** An id type that is a one-field `struct` with a private constructor, and a `Table<T>` sized by the same owner that hands
out the ids, with `get(id)` reading unchecked inside. smalt already has the pattern in spirit with `Blob`'s checked lifetime; this
is the same idea for an index.

## 3. The bounds analysis should understand masks and slices

If a library type is the wrong place, the compiler could do it, and smalt's tests are the place to pin it. Today the analysis
gives up on two forms that are everywhere in voxel and image code:

- A masked index: `x & 15` is in `[0, 15]`, `(a & 15) << 8 | (b & 15) << 4 | (c & 15)` is in `[0, 4095]`. A range analysis on
  bitwise and shift forms would prove the second term of `base + masked`.
- A length written as a product: an array allocated `new T[(n * 4096) as i64]` has a length `n * 4096` the analysis does not
  carry to a `base` known to be `k * 4096` with `k < n`.

This belongs to the compiler (the refusals name `field_len`, `range`, `bounds_dom`, `relational`), not to smalt, but smalt is
where the consumer is, so its benchmark kernels (`gap_dda` already has an IR floor) are the natural regression test.

## 4. A debug mode that makes every unchecked access checked again

For any of the above to be safe to adopt, `getUnchecked` / the sealed accessors need a switch that turns each into the ordinary
checked read, so the whole test suite can run once with all of them armed. Without that, a wrong invariant is silent memory
corruption, and the argument for the sealed type is only a comment. A single compile-time constant (or the existing profile
table) read by the accessors is enough.

## 5. Smaller gaps seen on the way

- `Mem` has no element-typed views of its own blocks (`u8`, `u16`, `i32`, `f32` of a given length); every renderer writes its
  `wordOf` / `floatOf` casts again.
- `getUnchecked` is reserved at both ends, so a library cannot wrap it as a plain function with another name for use in
  expressions; it needs a statement (`var x = 0; unsafe { x = getUnchecked(a, i); }`). A sealed accessor would hide this, but an
  expression form of `unsafe` would remove the clutter for the few sites that stay.

## Measured value of part A, and what ludax does meanwhile

Tried by hand: `getUnchecked` on the three hottest reads of the walk (`gaps`, `cache`, `kinds`). The pinned self-test picture stayed
bit for bit, and the walk did not get faster: primary visibility 775-790 ns a pixel before and after, inside the run-to-run noise
(about 5 %). The guards are well predicted, so they cost little on this loop. The edit was reverted; `render_trace.axle` has no
`unsafe`.

So requests 1 to 3 are not a speed-up for this loop today. They are worth having for two reasons that do not depend on speed: the
invariant lives in one tested place instead of in comments, and a loop that does become bound by its guards (a vectorised one, where
a guard blocks the transform) can use the sealed access without a new `unsafe` argument. Request 4 is the precondition for any of
them.

# Part B: what the platform library lacks

**What belongs in smalt.** Anything that talks to the operating system, a device or a driver, and the plain blocks of memory those calls need.
Formats (PNG, zlib, JSON, archives) stay in ludax, and mathematics goes to calx (`calx-requests.md`).

**One obstacle first.** ludax's library depends on calx only, not on smalt: it runs headless, and its tests need no window. So a seam that
moves to smalt either brings that dependency into `src/`, or smalt offers its files and process part as something that can be imported without
the window, the sound and the GPU. The second is worth deciding before any move of sections 7 and 8.

## 6. In what order

| | Entry | Why |
|---|---|---|
| 1 | Sound from memory (§9) | two games write a WAV file to disk and delete it to play a sound they have just computed |
| 2 | List the files of a folder, on both systems (§7) | ludax's own Linux side is a stub that answers nothing |
| 3 | A pull-style sound stream, stereo (§9) | ludax's mixer cannot be heard without going through a file |
| 4 | Gamepads (§10) | the engine's `InputState` has pad buttons and axes, and nothing feeds them |
| 5 | Offscreen targets on the GPU (§12) | `doc/roadmap.md` names it as what blocks the Vulkan backend |
| 6 | Positional files past 2 GiB with any name (§7) | two known test failures |

## 7. Files and folders

| Missing | Today | Shape |
|---|---|---|
| **Files of a folder.** `Folder::folders` lists sub-folders only | ludax's `data/io/dirs`: `FindFirstFileA` on Windows, which leaves out every name with a byte above 127; on Linux a stub that always answers an empty list | `Folder::files(path)`, or one `Folder::entries(path)` giving name, kind, size and time. smalt already calls the `W` form and `readdir`: it is the same loop with the other branch |
| **Positional reads and writes** on an open file | ludax's `data/io/random_file` over C `fseek` and `ftell`, limited to 2 GiB because `long` is 32 bits on Windows | `RandomFile`: `openRead`, `openUpdate`, `create`, `readAt(i64)`, `writeAt`, `flush`, `length`, over the system's 64-bit calls |
| **Names outside ASCII** | `fopen` with the program's bytes fails or makes another name; the two tests of `random file` that fail today are this | every path through the wide form on Windows, as `Folder` does |
| **Memory-mapped files**, read-only | nowhere | `MappedFile` with `at(offset)` over `Mem`, closed like a `Blob`. Large packs and region files |
| **Where to put things**: the user's data, configuration, cache and temporary folders, and the program's own folder | nowhere: programs write beside themselves or where they are told | `UserFolders::data(app)` … following Known Folders and XDG |
| **Replace a file whole**: write beside, flush to disk, rename over | nowhere as one call | `AssetFile::replace(path, bytes)`. A save interrupted halfway must not lose the old one |
| **Watch a folder** for changes | nowhere | `FolderWatch.poll()`; reloading assets while a game runs |
| **Create, delete, rename, copy** with a value for an answer | std, by exceptions | the same style as `AssetFile` |
| **Asynchronous reads** | a thread for each reader | a queue of reads answered in order of completion, for streaming |

## 8. The process and the machine

- **Memory of the process**: working set, peak, private bytes. *Today:* ludax's `core/process`, with `K32GetProcessMemoryInfo` on Windows and a stub that answers 0 on
  Linux, where `/proc/self/statm` would serve.
- **What the processor is**: core and thread counts, efficiency cores apart, cache sizes, instruction sets. std gives the thread count alone.
- **Thread name, priority and affinity.** *Today:* builds and benches are lowered from outside by `tools/lowprio.sh`; worker threads are nameless in a profiler.
- **Battery and power mode, keep the screen awake.** Nowhere.
- **A crash handler** that leaves a trace beside the save. Nowhere.
- **Wall-clock time and time zone**, apart from the monotonic clock, for file dates and screenshots' names.

## 9. Sound

`Mixer` and ludax's `AudioEngine` are two designs, and neither should absorb the other: smalt's is 32 fixed voices of mono 16-bit; ludax's has buses, stereo, filters, pitch, looping music and
is reproducible offline. What ludax needs is the device under a mixer.

- **A clip from samples in memory.** `Clip` loads a WAV file and nothing else. `games/bastion` and `games/stardrift` compute their effects, write each to a short-lived file, load it and delete it. `Clip::fromSamples(i16[], rate)` ends
  that.
- **An output stream the program fills**: `AudioStream { rate, channels, frames }` with `needed()` and `submit(f32[], n)`, or a pump like `mixerLoop` that asks for a block. With the latency it obtained, and the frames it ran short.
- **Stereo and float**, and the device's own rate reported. Everything is mono today.
- **Better resampling than nearest neighbour**, which `LIMITATIONS.md` calls audible on music.
- **Device choice, and a device unplugged or changed** while playing.
- **Capture** from a microphone. **MIDI** in. Both are nowhere.
- **WASAPI** behind the same seam: the `winmm` path has the latency of its time.

## 10. Input

- **Gamepads**: buttons, sticks, triggers, rumble, plugging and unplugging. *Today:* none; `runtime/input_state` already has `padButton` codes and axes to receive them.
- **Raw mouse movement** at the device's resolution, without the pointer's acceleration, and relative movement on Wayland.
- **Typed text through an input method**, and dead keys, with the composition to display. On Wayland no text at all arrives today.
- **The physical key and the character it bears** on the current layout, both: bindings use the first, the screen shows the second. `Scancode` is the first.
- **Touch and pen**, with pressure.
- **Time of each event**, for input between two frames.

## 11. Windows and displays

- **Full screen as a change of an open window**, and back. `borderless` is fixed when the window is made.
- **Every monitor**, with its position, scale and refresh rate; today the primary one. **High-DPI**: the size in pixels, the scale, and an event when it changes.
- **Position, minimum size, maximise, icon, attention** (flashing in the task bar).
- **File dialogs, message boxes, dropping files on the window, images on the clipboard.** For tools and level editors.
- **Several windows** with their input told apart; a renderer that can draw to more than one.
- **Presenting in step with the display** and knowing when the last picture was shown: `FramePacer` paces against the clock.
- **macOS.** Not written; stated as a scope decision.

## 12. The GPU

From `LIMITATIONS.md` and the roadmap's phase 5 (a Vulkan backend for ludax's command stream and render graph, lighting v2, shadow maps):

- **Render targets of the program's own**, colour and depth, read by a later pass. This is the one that blocks the phase.
- **Shadow maps**: depth-only passes, comparison samplers, depth bias.
- **Compute passes and storage buffers.** The light layers, the filters and the spectral sea are loops over a grid.
- **Instances and indirect draws**, for chunks, foliage and particles.
- **Buffers in device-only memory with staged uploads**; every mesh is in host-visible memory today.
- **Uploads that do not wait**, mip chains included.
- **Timestamps by pass**, for the budget of the light layers.
- **HDR output**, 16-bit float or HDR10; the window is 8-bit.
- **BC4 to BC7**; BC1 to BC3 exist.
- **More than eight point lights**, or the raw means for the engine to do its own.
- **Recovery of a lost device**, permanent today.
- **A run under the validation layer in the tests**, on the paths `LIMITATIONS.md` says have never been under it.

The question behind the list: ludax's render graph wants a *device* (buffers, images, pipelines, barriers), while smalt's `Renderer` is a scene renderer with its own shaders. Exposing the layer below `Renderer` answers most of it.

## 13. Drawing in two dimensions

- **Lines, filled triangles and additive blending** on `Frame`. *Today:* `games/stardrift/src/gfx/draw.axle` builds them from `plot`, one pixel at a time.
- **`blit` with transparency, scaling and a tint.** `Frame.blit` copies opaque pixels; ludax's `render/ui` (`UiPaint`, `UiSprites`) is a second painter for that reason.
- **A baked face with accents.** `BitmapFont` draws nothing above 127, so no French text. Latin-1 and Latin Extended-A would cover most of Europe.
- **A font loader and rasteriser.** A project of its own, and `LIMITATIONS.md` says so. Whether it belongs here or in ludax's `data` is open.

`Frame`, `Surface`, `Color` and `Bmp` are the most used parts of smalt across ludax's programs (30, 28, 26 and 23 imports), so this section reaches every example. smalt's own 3-D software layer (`SoftDevice`, `Mesh`, `Camera`) has one
user there, `games/bastion`, although `LIMITATIONS.md` says it has none.

## 14. Memory

- **An arena** with a mark and a reset, over `Mem`, for the scratch of one frame. *Today:* ludax's `core/mem/arena` does this over its own `calloc`, with
  checked typed accessors and a choice of alignment inside the block. One of the two should hold it.
- **Blocks whose address is aligned** to 32 or 64 bytes, for lanes and for uploads.
- **Large pages.** Nowhere.
- **Views of a block by element type**: see section 5.

## 15. Not for smalt

PNG, JPEG, zlib and OGG (formats: ludax's `data`; smalt excludes them on purpose); the audio engine; actions and bindings (`runtime/action_map`); the world, physics and water; vectors and noise (calx). Networking is in neither library:
sockets would belong here, the protocol of a game above.
