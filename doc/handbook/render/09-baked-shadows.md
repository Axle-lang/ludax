# 3.9 Baked shadows

[Handbook](../README.md) · previous: [3.8 Display](08-display.md) · next: [3.10 Water](10-water.md)

## 1. Contract

`McBake` (`games/blockland/src/render/render_bake.axle`) holds, for every air or water cell beside a solid block
(the *shell*), what the shading reads instead of tracing rays: the share of the sky the cell sees, the colour its sky
rays met, the share of the sun's and the moon's disc it sees, the colour of the block light.

- **In**: the view (sections around the player), the sun's and the moon's directions each frame (`setBodies`).
- **Out**: `sample(p)`: the eight cells around a world point blended trilinearly.
- **Guarantees**
  1. A shadow moves because the sun moves, and for no other reason: not with the camera, not with the frame, not
     with the order in which sections are baked.
  2. The share a cell shows is a continuous function of the sun's phase, across bakes and under a late bake.
  3. Light under foliage is a smooth function of the sun's direction (no pattern drawn again at each bake).

## 2. What is stored

One 32-bit word a cell:

| Bits | Field | Unit |
|---|---|---|
| 0..7 | access: share of the upper hemisphere open to the sky | 1/255 |
| 8..15 | sun, *then*: share of the sun's disc seen at the phase `sunFrom` | 1/255 |
| 16..23 | moon, *then*: the same for the moon | 1/255 |
| 30 | shell flag | |

plus a 16-bit tint, a 16-bit glow and a 16-bit `next` (sun in the low byte, moon in the high byte: the shares at the phase
`sunTo`). For each pool entry (a section): `sunFrom` and `sunTo` (two f64) and `fade` (one f32).

## 3. Mathematics

### 3.1 A cell's share of the sun

Eight rays toward points of the disc, spread by the golden angle, each from its own point of the cell:

```
r_k = sqrt((k + 0.5) / 8),   a_k = 2.39996 k              k = 0..7
toward_k = normalize(dir + spread (r_k cos a_k) A + spread (r_k sin a_k) B)      A, B perpendicular to dir
from_k   = centre + 0.9 (frac(0.5 + (a1, a2, a3) (k + 1)) - 0.5)                 a = 0.8192, 0.6710, 0.5497
share = (1/8) sum_k T_k                                    T_k the transmittance of ray k (0 if blocked)
```

So a share is a multiple of an eighth, times what glass and foliage let through. The origins are the first points of the
R3 low-discrepancy sequence (the three steps are the inverses of the powers of the plastic number), so the share is the
part of the cell's own volume the sun sees and not only the centre's: a shadow edge crossing a cell gives it a share
between 0 and 1 where one ray from the centre gave 0 or 1, and the staircase of a diagonal edge is a row of greys. The
origins lie inside the cell (0.9 of its side), so no ray starts in the block it is next to.

### 3.2 The sun's phase

The sun goes round a fixed axis (`LightSky.atDayTime`: `(cos a, sin a, tilt)` normalised, `a` turning with the clock), so
its azimuth `a = atan2(y, x)`, carried past a turn, is its phase, and its place at any other phase is the same vector
turned about that axis. A phase that moved by more than 0.1 rad (6 degrees) since the last `setBodies` is a jump (the
time of day was set): every entry is voided and baked again for the sun where it is, shown at once.

### 3.3 The glide

Each entry holds two shares of each body, *then* (at phase `sunFrom`) and *next* (at `sunTo`, a little ahead of the sun
when it was baked), and `sample` reads

```
shown = then + (next - then) * fade
fade  = clamp((phase - sunFrom) / (sunTo - sunFrom), 0, 1)
```

with `phase` the sun's live phase: a function of where the sun is, no clock in it; the sun stopped, the shadow stops.

When the sun passes `sunTo` the entry is *due*. Its bake keeps what it shows: `next` becomes `then` (no ray is traced for
it) and a new `next` is baked for the sun at `phase + lead`, the entry's `sunFrom` being the phase it was baked at.
`shown` is continuous across the bake by construction (`fade` was 1, it is now 0, and `then` is the old `next`).

```
lead = width * (1 + h(entry)),   width = max(2 degrees, phase - sunTo)           h in [0, 1), a hash of the section
```

- A section baked in time has a ramp of 2 to 4 degrees of sun: each cell's share crosses its eighths linearly, and the
  trilinear read over eight cells that each cross at their own phase is a continuous piecewise linear function of the
  phase, without a step.
- `h` spreads the sections of a window over the ramp, so they do not fall due on one frame.
- A section that is late (the bake has more to do than a frame holds: `MCBR_BATCHES` batches of one section a worker) is
  baked for a phase as far ahead as it is late, so it catches up on its lag at most twice as fast as the sun moves and
  never in one step. The lag of the whole window is the backlog, not a staircase.
- A stopped clock (`setRunning(false)`) bakes exactly: `then = next =` the share at the sun where it stands, for any
  section not baked so.
- A section baked for the first time under a running clock traces both ends (twice the rays, once).

### 3.4 Foliage

A shadow ray through a leaf block used to test the leaf texture's alpha texel by texel: each of the eight rays
passed or not through a hole one sixteenth of a block wide. A sun 0.44 degrees further sends the rays through other
holes, so every generation drew the light under a tree again, at random.

A shadow ray now reads the texture at its coarsest level, whose alpha is the block's mean cover `c`:

```
T <- T * (1 - c)            for each leaf block crossed
```

The share is then a smooth function of the direction (it changes when a ray enters or leaves a whole block), and the
light under a tree is an even, stable shade. What is lost is the dapple at texel scale, which eight rays a cell could
not represent in the first place.

## 4. Complexity

| | Work | Cost |
|---|---|---|
| Bake of a cell | 12 sky rays (structure, once) + 8 + 8 body rays when it rolls (each 2 to 4 degrees of sun) | off the frame: up to three batches of sections a frame on the pool |
| `setBodies` | one atan2 and a divide for each pool entry | about 1500 entries: microseconds |
| `sample` | 8 cells, one more 16-bit read and a multiply-add each | unchanged to the precision of the measurement |
| Memory | 2 bytes a cell for `next` (11.9 MB for the 1452 entries of the pool), 20 bytes an entry | +12 MB |

Measured on a generated world (seed 7, radius 8, 12 workers, 40 ticks at 16:30): at day speed 10, 647 sections baked
in 104 ms of streaming (0.16 ms a section) against 666 in 88 ms with the generations of 0.44 degrees; the old scheme was
behind at the end of 37 of 40 ticks with up to 417 sections waiting, the new one at 0 of 40.

## 5. Observations

- The symptom ("shadows change when I move") pointed at the camera. The measurement did not: two consecutive frames
  of a camera that is flagged as moving but turns by 0.00002 rad a second differed on 0.06 to 0.08 % of their bytes
  under a sun 20 times faster than the game's, and on none after the glide. What moved was the sun; a still picture
  hid it by being redrawn only every 0.75 s through a 12-frame history.
- An attempt to give every pixel its own share of the sun, read at its own place (one trilinear lookup a pixel),
  cost 40 ms a frame on one thread and changed 0.5 % of the bytes: the light shared across a block of pixels was
  already the world's, because the bake is smooth at the scale of a block. Withdrawn (log, X10).

## 6. History

| Date | Change | Effect |
|---|---|---|
| 2026-11-11 | the glide (§3.3) | consecutive moving frames under a fast sun: 0.06-0.08 % of bytes over 8 levels apart, to 0.00-0.01 % |
| 2026-11-11 | shadow rays read foliage at its coarsest level (§3.4) | a frame at 15:00 against 15:02: 8.7 % of bytes over 8 levels apart, to 3.9 %; 15:02 against 15:04: 10.0 % to 2.2 % |
| 2026-11-11 | a jump of the sun snaps | the bake's tests (`stv_bake`) read a shadow right after moving the sun |
| 2026-11-29 | the glide by phase (§3.2, §3.3): two shares an entry, a bake ahead of the sun, no generations | built scene (`--glide`, 16:30, day speed 10): the most a ground point's share moves in a tick 0.123 to 0.040, ticks of a crossing at a standstill 20.4 % to 1.2 %; at speed 60 the worst tick 1.0 to 0.43 |
| 2026-11-29 | each ray of a share starts at its own point of the cell (§3.1) | edges of block shadows anti-aliased; the self-test picture (no shadow in it) unchanged |
| 2026-11-30 | the sun's phase moves every frame (`McSession.advanceClock(dt)`, an f64 accumulator), not in game ticks | the picture of a still camera changed in a beat of three frames (73 % of the variance of its frame-to-frame change at one period of 3, noon, day speed 10); now no period of 2 to 32 frames explains more than 8 % (`blockland --selftest`, "periodic share"); see RENDERER.md, "Does the light flow?" |

## 7. Source

`games/blockland/src/render/render_bake.axle` (`setBodies`, `section`, `bakeCell`, `sunOf`, `shadow`, `sample`),
`render_bake_run.axle` (the batches), tests in `games/blockland/tests/src/stv_bake.axle` (`glide`), the measurement and its
self-test check in `games/blockland/src/app/mc_glide.axle` (`blockland --glide [--dump PREFIX]`).
