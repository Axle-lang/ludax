# lightlab

Two small scenes whose light has a known answer, drawn to pictures and measured **in the pictures**.

- **sphere**: a Lambert sphere lit by a sun, over a sweep of elevations and azimuths. The image of the sphere at the
  sun's elevation `e` holds `E_n cos(theta)` at the pixel whose normal makes `theta` with the sun; turning the sun by a
  quarter turn turns the image; at the terminator the irradiance falls to zero over the sun's own angular radius, not
  before (`ludax`'s `lightIncidence`, Snyder's sphere formula).
- **post**: a post on a plane, seen from above, with the sun at a sweep of elevations and azimuths. The shadow on the
  plane is as long as `h / tan(elevation)` and points away from the sun; the plane's brightness outside it is
  `E_n sin(elevation)`.

```
lightlab                 # the checks, printed; exit status = failures
lightlab --sheet F.bmp   # also the contact sheet of both sweeps
```

The pictures are the evidence: open the sheet and look. Every number is also checked.
