# dusk

A harbour at sunset, ray traced on the CPU: the showcase of `ludax`'s layered light (`src/render/{layers,environment,surface,image}`). A city of
towers with mirror and glass curtain walls on the west shore, a suspension bridge across the bay, a pier with warm
lanterns on the east shore, palms along both quays. The sun goes down in the west-south-west, so from the pier the
skyline stands in silhouette against the glow and the water between mirrors it.

It started as a fork of `examples/rendering/lumen` (same session, frame and picture, a new world in `src/world/bay_*`)
so that every layer of `lux` can be measured against a known baseline as it replaces a part of that frame:
atmosphere, grading, shadows, fog, water, light through objects (see `doc/handbook/render/12-lux-layers.md`).

```sh
cd examples/rendering/dusk
axle build -O 3
./target/dusk.exe                                        # the window: fly with WASD, mouse to look, F11 whole screen, F3 the frame-rate target
./target/dusk.exe --fullscreen                           # start over the whole screen
./target/dusk.exe --fps 60 --fov 80                      # hold 60 frames a second (default 30), a wider view (default 70)
./target/dusk.exe --no-upscale                           # show the computed picture stretched (--upscale forces it on for --frame and --bench)
./target/dusk.exe --frame out.bmp --size 1280x720 --samples 32 --shot 1   # the pier at sunset, no window
./target/dusk.exe --features waves,reflection           # keep only these parts of the picture; -reflection,-fog drops some (lamps, bounce, shafts, bloom, fog, waves, reflection, transmission)
./target/dusk.exe --selftest                             # about 45 checks: walker, bake, lamps, sunset, threads, resize
./target/dusk.exe --bench --shot 1                       # stage times still and moving
./target/dusk.exe --settle --shot 1                      # how much each frame changes after the camera stops
```

Water (`--wind M/S`, `--wind-dir RADIANS`): a fetch-limited JONSWAP sea in three FFT cascades, scaled to Cox and
Munk's slope for the wind, no repeating pattern (handbook 3.14).

The window is resizable. The picture is computed at the share of the window's resolution that holds the frame-rate target
(the resolution governor, handbook 3.12 §3.4 and 3.13 §3.9: 30 frames a second by default, `--fps N`; F3 cycles 30, 40 and 60 while
playing) and rebuilt at the window's size from jittered frames (handbook 3.16; `--no-upscale` turns it off). The heads-up
display shows the size it chose. F11 toggles the whole screen (`--fullscreen` starts there) and the mouse wheel changes
the field of view (`--fov DEG`, 20 to 100). Fly under the water to
see Snell's window and the bed lit by the refracted sun (handbook 3.14 §3.8-3.9).

Viewpoints (`--shot`): 1 the pier at sunset, facing the sun across the bay (the default), 2 low over the open water
toward downtown, 3 the bridge from the east shore, looking west along its deck into the sun, 4 a street downtown after
sunset, 5 the portal on the pier, from the pier's landward end.

The portal is a purple sheet in an obsidian frame at the pier, with motes that spiral into it (handbook 3.15). Beside it
are small things of a few boxes each (handbook 3.18): a torch on each side on the deck, which lights it, a button and a
lever on the frame's face, and flowers on the beaches.

## Measured (2026-11-23, Ryzen 9 9900X)

| What | Value |
|---|---|
| World | 320 x 96 x 320 cells, built in 0.04 s, light baked in 2 s on 23 threads |
| Frame, moving, 640x360 shown at 1280x720, 23 threads | 17.3 ms (trace 11.4, temporal 1.3, resolve 2.3, display 2.3) |
| Same, one thread | 228 ms (trace 168: about 730 ns a pixel) |
| Peak memory, 1280x720 headless | 741 MB |
| Shimmer after a stop (`--settle`, 40 frames) | sum of mean differences 20.3 -> 13.2; visible changes 29.5 % -> 15.5 % |
| Trace, one thread, after the column ceilings (2026-11-24) | 163 -> 112 ms; primary walk 241 -> 96 ns a pixel |
| Frame, 23 threads, moving | 63 -> 75 fps |
| Memory while rendering, 1280x720 | 741 -> 222 MB (flood released, light volumes bricked: 118 -> 28 MB) |

The shimmer after a stop came from pixels whose jittered samples hit a different surface each frame (a lit window on
a mirror facade), whose history was thrown away every frame, and from edges whose history was pulled down to their
sample every frame. Both are fixed for a still camera only; the moving picture is byte-identical to the inherited one
(a first fix that also changed the motion blurred it and lost the reflections, and was withdrawn). The derivations,
measurements and every experiment are in `doc/handbook/render/13-dusk.md`.
