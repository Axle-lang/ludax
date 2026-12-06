# Water quality ladder — research and design (2026-11-24)

Status: research done, first rung built (`LuxOcean`, handbook 3.14); the rest is the plan. Request: water that is
noisy, answers the wind, never repeats, does not sparkle, and goes from low to ultra quality **without extra CPU at the
top**, using the cheats games use. All numbers marked "est." are estimates for scalar code at ~4.5 GHz, to be replaced
by ludax's own measurements.

## Main finding

Building the surface is a per-frame cost and is small (three 64² FFTs: 0.25 ms measured). What a water pixel pays for
is (1) how many tables it reads and (2) how many rays it traces. Ultra can cost what medium costs if higher resolution
and more cascades are paid once per frame in table space, and if the reflection is split into a flat-mirror image of
the world (rays, slow to change, amortised over frames) and a wave distortion (a lookup offset).

## What shipped games and papers do

- **FFT in cascades**: Atlas (GDC 2019) uses 4 small bands, "large FFTs are expensive, small FFTs produce visible
  tiles", JONSWAP fetch-limited dual spectrum (wind sea + swell), stores slopes, foam/Jacobian and second moments
  per band, fades bands with distance; 0.5 ms GPU at max. Unity HDRP: 3 bands (ocean), 64/128/256². Crest: power-of-two
  LOD rings, simulation 60 Hz, foam 30 Hz. Sea of Thieves: Tessendorf FFT, area-light sun, Snell's window.
  https://gpuopen.com/gdc-presentations/2019/gdc-2019-agtd6-interactive-water-simulation-in-atlas.pdf ·
  https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@17.0/manual/water-quality-and-performance-decisions.html ·
  https://crest.readthedocs.io/en/4.23.0/user/system-notes.html
- **Spectra**: JONSWAP (γ 3.3, σ 0.07/0.09), Pierson-Moskowitz (γ = 1), TMA (JONSWAP × Kitaigorodskii depth factor);
  spreading Donelan-Banner (sech²), Hasselmann/Mitsuyasu cos^2s(θ/2), Horvath 2015. https://rtryan98.github.io/2025/10/04/ocean-rendering-part-1.html
- **No repetition**: sizes with no common factor (Dupuy & Bruneton 2012: n periodic patterns repeat at the lcm of
  their periods; n = 4 is enough); hex tiling with histogram-preserving blend (Heitz & Neyret 2018; Mikkelsen 2022,
  three fetches, no LUT). https://liris.cnrs.fr/Documents/Liris-5812.pdf · https://jcgt.org/published/0011/03/05/paper.pdf
- **Choppiness and foam**: horizontal displacement `D = IFFT(-i k̂ h)`, Jacobian `J` marks breaking; filterable foam
  coverage `W = ½ + ½ erf((J₀ - μ)/(√2 σ))` from mips of J and J² (Dupuy & Bruneton 2012).
- **Anti-aliasing**: Bruneton, Neyret & Holzschuch 2010 hand waves from geometry to normals to BRDF by
  `smoothstep(N_min, N_max, λ/L)`; unresolved slopes are Gaussian with variance `Σ k² S(k)` (central limit theorem);
  sun through an analytic Gaussian-slope BRDF, sky prefiltered by the slope covariance, averaged Fresnel. LEAN/LEADR
  store first and second moments, filterable by mip; Toksvig from the filtered normal's length; Kaplanyan 2016 adds
  the footprint's slope covariance to the roughness (roughness² += 2C, clamped).
  https://developer.download.nvidia.com/gameworks/events/GDC2016/akaplanyan_specular_aa.pdf
- **Reflections**: GTA V draws the scene upside down at 240×120 and offsets the lookup by the bump normal; stochastic
  SSR (Frostbite) traces at half resolution and reuses neighbours' hits; sky-only or probe reflections are a few
  fetches. https://www.adriancourreges.com/blog/2015/11/02/gta-v-graphics-study-part-2/
- **Refraction and caustics**: depth-tinted refraction map, Beer-Lambert from the thickness; caustics as the ratio of
  areas `1/|det(∂x'/∂x)|`, to first order `1 - d(1 - 1/η)∇²h` with `∇²h = IFFT(-k² h)` (one more transform); Snell's
  window at 48.6°. https://medium.com/@evanwallace/rendering-realtime-caustics-in-webgl-2a99a29a0b2c
- **Amortisation**: one cascade updated per frame (GodotOceanWaves), 4-16 time slices (UE community), foam at 30 Hz
  (Crest), a looping spectrum (Tessendorf: ω rounded to multiples of 2π/T, the surface repeats after T and can be baked
  into Nt frames played back with no FFT).

## The ladder for ludax

| Tier | Surface | Reflection | Refraction and extras | Rays a water pixel | ns a pixel (est.) |
|---|---|---|---|---|---|
| Low | 2 cascades 64², Toksvig variance, analytic sun | prefiltered sky, horizon fade | Beer-Lambert from a depth map, deep colour | 0 | ~60 |
| Medium | 3 cascades 64² + gust table (built), moment mips | planar reflection image at ¼ resolution, offset by the slope, mip by the variance | heightfield bed, shore foam, Snell | 1/16 | ~150 |
| High | 3 cascades 128², choppiness, erf foam | planar image at ½, refreshed ¼ a frame with reprojection | caustic table from ∇²h | 1/16 | ~170 |
| Ultra | 4 cascades 128-256², one cascade updated a frame | planar image at full resolution, refreshed 1/16 a frame | traced bed rays at block samples, foam advection | 1/16 | ~180-190 |

Why ultra costs about medium: the same ray budget (1/16 ray a pixel, the flat-mirror image changes only when the world
or the sun does); the extra resolution is paid per frame in tables; the extra cascade is read only near the camera.
The traced mirror ray of today (most of the ~740 ns of a water pixel) stays as the reference mode, and for pixels
within ~10 m where the flat-mirror approximation fails.

## Order of work

1. Built: `LuxOcean` (FFT, JONSWAP with fetch, Cox-Munk, three turned cascades, baked gusts, footprint fade).
2. Use `lost`: widen the sun's highlight (analytic Beckmann lobe with the total variance) and choose the sky's
   prefiltered level for distant water; Bruneton's averaged Fresnel.
3. The planar reflection image (the world mirrored in the sea plane, radiance and hit distance, mips), offset per
   pixel by `2 · slope · min(hitDist, dmax)`; refreshed by slices with reprojection.
4. Heightfield refraction: a per-column water map (bed height, bed radiance from above), analytic Beer-Lambert.
5. Second moments per cascade with mips (LEADR) replacing the hard fade; choppiness and erf foam; caustics from ∇²h.

Not found: Sea of Thieves and AC IV cascade numbers, Atlas band sizes, RDR2/Horizon water talks, any published CPU
per-pixel water costs.
