# glint

One patch of sea, one light and a camera: the smallest scene that shows what water does to a picture, drawn through the
engine's own water path (`LuxOcean`, `lux_interface`) and its temporal super-resolution (`LuxUpscale`), with no world
behind it. Every number is a flag, and a debug colouring paints what the water computes instead of how it looks.

```sh
axle build -O 3
./target/glint --frame sea.bmp                          # one picture, after 80 still frames
./target/glint --frame sea.bmp --lamps 30               # a row of small lights, as windows seen from far
./target/glint --series out --strafe 0.06 --lamps 30    # a sideways move of 6 cm a frame, measured (writes out_move.bmp, out_settled.bmp)
./target/glint --frame sea.bmp --debug unresolved       # waves too small for the pixel: blue none, red all
./target/glint --waves                                  # the speed and direction of the waves at each scale, at three places
./target/glint --check                                  # the demo's own checks; exit status is the number of failures
```

## What the series prints

The same camera path (still, a straight move, still again) is run under the engine's policy and under no history. Three
numbers are read off the water: **edge** (detail: less when blurred), **grain** (speckle: more when noisy), **flicker**
(change of a settled view from frame to frame). The settled picture is the truth the moving ones are held to: a ratio
near 1 is a moving picture that looks like the settled one.

## Flags

| Flag | Meaning |
|---|---|
| `--wind`, `--wind-angle`, `--shelter` | the sea: speed m/s, direction, share of the open sea's slope |
| `--light-azimuth`, `--light-elevation`, `--light-radius`, `--light-power` | the big light |
| `--lamps`, `--lamp-power`, `--lamp-radius` | a row of small lights across the horizon |
| `--eye`, `--pitch`, `--fov` | the camera: height m, pitch and field of view in radians |
| `--width`, `--height`, `--out-width`, `--out-height` | the computed and the shown picture |
| `--strafe`, `--forward`, `--move-frames`, `--still-frames` | the path: metres a frame, frames |
| `--cap-moving`, `--cap-still`, `--cap-restless`, `--cap-restless-moving` | the upscaler's memories (default: the engine's) |
| `--history 0` | no history at all |
| `--prefilter` | how much of the lights' reflection is read from the prefiltered sky: 0 none, 1 all |
| `--mirror-follow 0` | a reflecting pixel follows the surface instead of the image it reflects |
| `--debug` | `normal`, `unresolved`, `fresnel`, `blocked`, `span`, `cascades`, `checker`, `change`, `hash` (a random colour for each half metre of the water: it must stay on its patch as the eye moves), `echo` (a random colour for each direction a flat mirror sends the view to: the parallax of a mirror image) |
| `--sky-distance` | where the sky is recorded for the reprojection, metres (default: the engine's `LUX_MOTION_FAR`) |
| `--posts`, `--post-distance`, `--post-spacing`, `--post-radius`, `--post-height` | a row of dark posts across the view, a shore's palm trunks |
| `--cap-struck` | the memory of a moving pixel that shows a reflection of something solid |
| `--widen` | the most the waves are filtered wider than the pixel while the eye moves |
