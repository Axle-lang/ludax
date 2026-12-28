# `src/core`

Layer 1. Maths, SIMD lanes, noise and fields, memory, containers (packed and paletted ones, the pinned LRU pool), byte buffers and text, hashes (MD5, SHA-256), ids, random numbers, time, log, jobs, profiler, process, test harness.

54 files in 20 sub-areas. Generated from the file headers by `tools/gen_module_docs.py`: edit the header, not this page.

Read more: [the determinism chapter](../handbook/concepts/02-determinism.md); [hot-loop rules](../handbook/standards/01-hot-loop-rules.md); [problems: core, world, runtime](../handbook/problems/core-world-runtime.md).

## `src/core/bytes`

The growable byte buffer with its checksums, and IEEE 754 bits.

| File | What it does |
|---|---|
| `byte_buf.axle` | a growable run of bytes, and the checksums file formats put on them. |
| `ieee.axle` | IEEE 754 single-precision numbers to and from their 32 bits. |

## `src/core/collections`

Containers whose growth, cost and aborts are stated: dynamic vectors, hash maps, rings, sparse sets, heaps, bit sets, class sets, numbered slots and the pinned LRU pool.

| File | What it does |
|---|---|
| `bitset.axle` | a growable set of small non-negative integers, one bit each. |
| `class_set.axle` | a set of up to 32 classes, one bit each, that a game names however it likes. |
| `heap.axle` | a binary min-heap: the element with the smallest key comes out first. |
| `lru_slots.axle` | a bounded pool of equal-sized arrays, handed out by index, with pinning and a least-recently-used eviction. |
| `map.axle` | a hash map whose iteration order is the order the keys were first inserted. |
| `ring.axle` | a fixed-capacity FIFO queue over a circular buffer. |
| `slots.axle` | numbered storage for class values: loaded assets, the parts of a model. |
| `sparse_set.axle` | a map from small whole-number keys to values, stored packed for fast iteration. |
| `vec.axle` | a growable array of values, the engine's workhorse container. |

## `src/core/collections/packed`

Bit-packed and paletted cell stores.

| File | What it does |
|---|---|
| `packed_cells.axle` | fixed-width entries packed into 64-bit words, never spanning two words. |
| `paletted_pool.axle` | many paletted containers of equal size, stored side by side in two pools. |

## `src/core/field`

Fields: functions of a point and the time with exact gradients, as tapes of operations, read by looks and effects.

Read more: [view layers](../handbook/render/15-view-layers.md).

| File | What it does |
|---|---|
| `field.axle` | fields: functions of a point and the time, built as a graph of a few ops, evaluated flat with their gradient. |

## `src/core/hash`

The engine's hash functions and the `MapKey` trait, and the MD5 and SHA-256 digests.

| File | What it does |
|---|---|
| `hash.axle` | the engine's hash functions and the trait that lets a type key a `Map`. |
| `md5.axle` | the MD5 digest (RFC 1321) of a byte range, for reproducing numbers that were fixed by it. |
| `sha256.axle` | the SHA-256 digest (FIPS 180-4) of a byte range. |

## `src/core/id`

Entity ids with generations and their allocator, interned strings, and the containers keyed by them (slab, string map).

| File | What it does |
|---|---|
| `entity_id.axle` | a generational reference to a slot: an index plus the slot's generation. |
| `id_allocator.axle` | issues and retires `EntityId`s, recycling slots with a new generation. |
| `slab.axle` | a pool of values addressed by generational ids. |
| `string_id.axle` | interned strings: each distinct text gets a small number, handed out in first-seen order. |
| `string_map.axle` | `Map` for string keys: insertion-ordered, deterministic, values of any plain type. |

## `src/core/jobs`

The fixed worker pool and the range kernels it runs: loops cut into chunks over all cores, with a result that does not depend on the number of threads.

Read more: [the job pool](../handbook/engine/01-job-pool.md).

| File | What it does |
|---|---|
| `fan_out.axle` | a parallel-for over a component store, on the job pool. |
| `kernel.axle` | the unit of parallel work, and the rules that make its results deterministic. |
| `pool.axle` | worker threads that run a kernel over index ranges. |

## `src/core/log`

Levelled logging to sinks, with records and an in-memory sink for tests.

| File | What it does |
|---|---|
| `level.axle` | how serious a log record is. |
| `logger.axle` | leveled logging with a pluggable sink. |
| `memory.axle` | a sink that remembers the most recent records. |
| `record.axle` | one line of the log, and how it is printed. |
| `sink.axle` | where log records go: the trait, a console sink, and a combinator. |

## `src/core/math`

Scalar helpers, ray and shape intersection tests, the guarded square root and arc functions, and the narrowing between f64 world and f32 renderer. The vectors, matrices, quaternions, transforms and shapes are calx's (`doc/guide/calx.md`).

| File | What it does |
|---|---|
| `convert.axle` | between the f64 world and the f32 renderer. |
| `dintersect.axle` | rays and shapes against each other. |
| `intersect.axle` | rays and shapes against each other. |
| `scalar.axle` | constants and one-number helpers, in f32 and f64. |
| `trig.axle` | what calx's trigonometry does not do: the guarded square root, the clamped inverse functions and the quick pair. |

## `src/core/mem`

A bump arena for scratch memory freed all at once.

| File | What it does |
|---|---|
| `arena.axle` | a bump allocator over one block of raw memory, freed all at once. |

## `src/core/noise`

Value noise from integer hashes, plain and with its exact gradient.

| File | What it does |
|---|---|
| `value_noise.axle` | integer hashes and smooth value noise: the only source of variety in the worlds and textures built on it. |
| `value_noise_gradient.axle` | value noise with its exact gradient, in the core so that rendering and simulation share one noise. |

## `src/core/process`

What the operating system says of this process: its memory.

| File | What it does |
|---|---|
| `process_memory.axle` | how much memory the operating system says this process holds. |

## `src/core/process/posix`

The Linux side of the process seam.

| File | What it does |
|---|---|
| `sys_process.axle` | the platform seam that reads the process's memory counters, on Linux. |

## `src/core/process/win32`

The Windows side of the process seam.

| File | What it does |
|---|---|
| `sys_process.axle` | the platform seam that reads the process's memory counters, on Windows. |
| `win32_process.axle` | the process's memory counters with `K32GetProcessMemoryInfo`, Windows only. |

## `src/core/profile`

Named scoped timers collected per frame.

| File | What it does |
|---|---|
| `entry.axle` | one line of the per-frame profile. |
| `names.axle` | interned profiler scope names. |
| `profiler.axle` | scoped CPU timing, recorded into a preallocated ring of frames. |

## `src/core/rng`

The Pcg32 generator: explicit, seedable, deterministic random numbers.

| File | What it does |
|---|---|
| `pcg32.axle` | a small, fast, explicitly seeded random number generator. |

## `src/core/simd`

Eight-lane helpers for per-pixel loops.

| File | What it does |
|---|---|
| `lanes.axle` | eight pixels at a time: the lane helpers the light layers are written with. |

## `src/core/test`

The check harness every test suite uses.

| File | What it does |
|---|---|
| `checks.axle` | the tiny harness every suite of the engine reports to. |

## `src/core/text`

UTF-8, base64, and the line, word and number scanner of the text formats.

| File | What it does |
|---|---|
| `base64.axle` | RFC 4648 base64, and the `data:` URIs that carry it. |
| `text_scan.axle` | the small text tools the runtime's file formats share: lines, words, numbers and error reports. |
| `utf8.axle` | strings and UTF-8 bytes: the conversions the file formats need. |

## `src/core/time`

The monotonic clock, the fixed-step accumulator and timers.

| File | What it does |
|---|---|
| `clock.axle` | the monotonic clock, unit conversions and the Stopwatch. |
| `fixedstep.axle` | the accumulator that turns uneven frames into even simulation ticks. |
| `timer.axle` | a countdown driven by simulation time, one-shot or repeating. |
