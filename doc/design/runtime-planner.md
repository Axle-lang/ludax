# Runtime compute planner — design (milestone M10 of the lux plan)

Status: design, not implemented. Written 2026-11-23 from a research pass (sources below) for the request: "at runtime,
according to the computing capacity and the measured latency of sub-tasks, give coefficients and allocate compute to
groups, so that non-priority checks run less often without degrading their tick".

## Principle: two clocks, one mechanism

The fixed tick (60 Hz, `GameLoop`/`FixedStep`) is never lowered. Every group splits into:

- **integrate** — cheap, every tick (move along the current plan, timers, physics integration);
- **evaluate** — costly, at a planned period (perception, line of sight, re-planning, a lux refresh).

An evaluation yields a result with a validity horizon; the per-tick integration consumes it, so motion and timing
keep 60 Hz fidelity. Presentation interpolates between evaluations (Unreal URO and Animation Budget Allocator).

| | Sim domain | Present domain |
|---|---|---|
| unit | ticks | frames |
| decides from | counters and declared work units, never the wall clock | measured nanoseconds |
| controls | AI think, perception, pathing, far physics islands, audio occlusion | lux layer `every`/`slices`, render scale, animation evaluation rate |
| determinism | bit-identical on replay, any machine, any thread count | adaptive; `hold()` for reference runs (as `LuxBudget.holdScale`) |

Optional taped mode: a coarse `simQuality` (0-3) decided only at 256-tick epochs and written to `InputTape` as an
input event, so a replay reproduces it. The only path from the wall clock into the simulation.

## Data model (`src/core/plan`, layer 1; glue in `src/runtime/frame_plan.axle`)

- **Group**: criticality `Every` (period 1, never degraded) / `Firm` (`maxPeriod` guaranteed) / `Soft` (target);
  `minPeriod`, `maxPeriod` (powers of two; `maxPeriod` is the staleness bound); `weight` (significance, hundredths);
  `unitCost` (declared work units an item, sim domain).
- **Item**: an entity of a group: significance tier 0-3 (computed in the sim from sim positions, deterministic),
  `lastRun`, `woken`. Item period = group period << tier, clamped to `maxPeriod`.
- **Cost estimate** (present): ns an item, EWMA mean (1/8) + EWMA |deviation| (1/4), estimate = mean + 2 dev
  (Jacobson/Karels, RFC 6298); samples clamped to [mean/4, 4 mean] before the EWMA; a 64-sample ring for p95.
- **The coefficient** is the planned period of each group: an integer.

## Allocation: greedy multiple-choice knapsack

Loss of a group = weight × mean staleness = `w P / 2`. Halving P gains `w P / 4` for `c / P` more cost: ratio
`w P² / (4 c)`. Convex, so greedy is optimal on harmonic periods; continuous optimum `P ∝ sqrt(c / w)`.
Compared in i64 as `w_a P_a² c_b` vs `w_b P_b² c_a`, ties to the lowest id (deterministic).

```
allocate(budget):
  P[g] = Every ? 1 : maxPeriod[g]               // floor: nobody starves
  spend = sum c[g] / P[g]
  if spend > budget: report overrun, keep the floor
  loop: pick g with P[g] > minPeriod[g] maximising w P² / c whose extra c / P fits
        P[g] /= 2; spend += c[g] / P[g]
```

Per item:

```
due(item) = woken or (tick + phase(item)) & (P_item - 1) == 0 or tick - lastRun >= maxPeriod
phase(item) = (id * 0x9E3779B1) >> (32 - log2 maxPeriod)     // golden-ratio stagger: flat cost
```

Over quota, items run in deadline order (`lastRun + maxPeriod`: aging); overdue ones always run (booked as overrun).
An evaluation gets `ticksSince * stepSeconds` (Unreal Mass). Conservative horizon: `nextCheck = min(tick + P,
tick + safeTicks)`, `safeTicks = floor((gap - reach) / (vmaxRel dt))`. `wake(group, item)` from damage, sounds, contact
begin, a player crossing a radius forces the item due next tick.

## Per frame

1. Measure wall time around each `pool.run` per group (it blocks, so parallel efficiency is included).
2. Estimate: EWMA, deviation, p95; pressure `p = estFrame / (0.9 T)` (10 % headroom).
3. Allocate: present budget = 0.9 T − fixed stages − sim time; sim re-allocated only at 64-tick epochs against a
   declared work-unit budget.
4. Schedule: lux `(layer, slice)` run lists as today; sim groups produce index lists of due items, dispatched by mode.
5. Publish: period changes take effect between frames/ticks; a lux refresh in progress keeps its slice count
   (lux guarantee 3).

## Guarantees

- **No starvation**: floor at `maxPeriod`; any item whose age reaches `maxPeriod` is forced; staleness ≤ `maxPeriod`
  (+ `slices` for a lux refresh); overload shows as reported overrun, never as silence.
- **No oscillation**: dead band (shed above 1.0, add below 0.85); one change a group per 30 frames; at most 4 groups a
  frame; AIMD (panic after 3 frames over budget doubles every Soft period, rise one halving per hold); the planner
  acts every ≥ 8 frames, the governor rises every 30.
- **One arbiter** over every knob (two controllers on one frame time fight): shed Soft lux periods, then Soft
  evaluation rates, then the render scale; restore the render scale first. The render scale is one more knob in the
  same greedy (cost = ns/px × Δpixels, high weight).
- **Determinism**: sim decisions are a pure function of tape, tick and declarations; present decisions of
  measurements, frozen by `hold()`/`holdScale`; in held mode run lists are identical across thread counts.

## Plugging in

- `LuxScheduler.setPace(l, every, slices)`, applied at `consider` only when the layer is not refreshing; `isStale`
  keeps its integer form; `LuxLayerDesc.every/budget` stay nominal, `minEvery/maxEvery` live in the planner group.
- `LuxBudget` becomes the meter of lux groups; its 3/30 governor becomes the arbiter's scale knob.
- `JobPool` unchanged: budgets are enforced by how many items a loop gets (chunk grain of a few hundred µs).
- `runtime/Scheduler` keeps ordering systems; `runSystem` returns a cost fed to `record`.

## Tests (`tests/src/plan_*.axle`, synthetic clock: cost = items × unit + Pcg32 noise)

1. Budget: converged spend within budget in ≤ 60 frames; greedy equals brute force over power-of-two periods (4 groups).
2. Starvation: at 10× overload every item's max age ≤ `maxPeriod`; overrun reported; Every groups every tick.
3. Wake: a woken deepest-tier item runs next tick; a horizon shorter than P is honoured.
4. Flatness: N items over P ticks, max due in a tick ≤ ceil(N/P) + 1; a period change 8 → 4 never pushes an item past
   its old deadline.
5. Oscillation: load at the budget → < 1 change a group per 30 frames; a 7-frame square wave not followed; ±20 % noise
   → no change; a step to half load shed within 3 frames.
6. Determinism: same tape with injected wall-clock noise → identical kinetic `state_hash` and run lists; held mode 1 vs
   12 workers `cmp`-identical frames; taped mode identical on replay.
7. Regression: a `slices > 1` refresh survives `setPace` mid-refresh.

Report per group: declared and measured cost (mean, p95), planned period, effective rate, max/mean staleness, wakes,
deadline-forced runs, overrun; per frame: p50/p95/p99, share over 16.67 ms, render scale, plan changes a minute, planner
overhead (target < 20 µs), variance of per-tick sim cost.

## Sources

- Unreal: actor ticking https://dev.epicgames.com/documentation/en-us/unreal-engine/actor-ticking-in-unreal-engine ·
  Significance Manager https://dev.epicgames.com/documentation/en-us/unreal-engine/significance-manager-in-unreal-engine ·
  Animation Budget Allocator https://dev.epicgames.com/documentation/en-us/unreal-engine/animation-budget-allocator-in-unreal-engine ·
  URO `FAnimUpdateRateParameters` https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/FAnimUpdateRateParameters ·
  Mass LOD variable tick https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Plugins/MassLOD/FMassSimulationVariableTickParam- ·
  dynamic resolution https://dev.epicgames.com/documentation/en-us/unreal-engine/dynamic-resolution-in-unreal-engine ·
  Lumen performance guide https://dev.epicgames.com/documentation/unreal-engine/lumen-performance-guide-for-unreal-engine
- Unity rate managers https://docs.unity3d.com/Packages/com.unity.entities@1.3/api/Unity.Entities.RateUtils.VariableRateManager.html
- GDC: Naughty Dog fibers https://gdcvault.com/play/1022187 · Destiny multithreading https://gdcvault.com/play/1022164 ·
  AC Unity crowds https://www.gdcvault.com/play/1022141 · Frostbite FrameGraph https://www.gdcvault.com/play/1024612 ·
  Sunshine-Hill timeslicing https://gdcvault.com/play/1024202
- Theory: Liu & Layland 1973 (RM/EDF); elastic task model (Buttazzo, Lipari, Abeni 1998)
  https://www.academia.edu/5654104/Elastic_Task_Model_for_Adaptive_Rate_Control and Chantem et al.
  https://www3.nd.edu/~lemmon/projects/NSF-07-504/Publications/2009/tchantem-tc-2007.pdf; imprecise computation and
  anytime algorithms https://arxiv.org/pdf/1007.0683; FC-EDF https://www.cis.upenn.edu/~lee/04cis700/papers/LSTS02.pdf;
  mixed criticality https://eprints.whiterose.ac.uk/125823/1/CSURreviewMCS.pdf; Funkhouser & Séquin 1993
  https://www.cs.princeton.edu/~funk/sig93.pdf; RFC 6298 https://www.rfc-editor.org/rfc/rfc6298; AIMD (Chiu & Jain 1989).

Not found: Unreal ABA allocation internals, dynamic-resolution defaults, Decima streaming priorities, Frostbite/id
job budgeting, anything official on RAGE AI LOD rates.
