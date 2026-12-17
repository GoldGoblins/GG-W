# Logiklabb · Desktop 165

## Try the same scene under different conditions

In Game Engine, open the 3D relation cloud and type one command at a time.

| Start | What to look for |
| --- | --- |
| `@druvor`, then `@vingård` | Approach a bunch and retreat along the row. Inspect the skin, droplets, leaf edges and changes between the three mesh resolutions. |
| `@strand`, then `@regn`, `@dimma`, `@klart` | Compare wet sand as waves recede, surface ripples and the visibility of the offshore islands. Hold Ctrl to dive and Space to surface. |
| `@delfin` | Wait for the next leap. Spray leaves the moving body and falls under gravity. |
| `@skog`, `@rom`, `@biomer` | Compare grazing light on fur with brass, stone and cloth. The biome list covers 15 destinations. |
| `@rymd`, `@sol`, `@jorden`, `@saturnus` | List destinations or fly up from the beach. Use WASD, right drag and Shift. Check the current distance with `@avstånd`. Press R to return. |
| `@orion`, `@andromeda`, `@sgr`, `@m87`, `@kvasar` | Explore illustrative nebulae, galaxies, black holes and a quasar. |
| `@universum`, `@horisont` | Inspect the distribution and gaps in a sample of catalogued active galactic nuclei. |
| `@cmb`, `@ir`, `@uv`, `@synligt` | Compare the three surveys and switch back to visible light. The surveys describe directions as observed near Earth. Moving to a star does not give a new observation from that star. |

## Light and geometry

On compatible WebGL 2 devices the renderer keeps scene light in RGBA16F until display mapping. The lighting pass combines direct light, approximate screen-space indirect light, shafts and highlight bloom. A byte-buffer fallback has less highlight range. Static geometry supplies a local reflection probe in selected settlements and the vineyard. The mesh generators bake a local sky-access estimate. These techniques approximate light transport in RGB. There is no spectral path tracer or full-scene Cycles bake.

Meshes, volumetric fields and selected Gaussian splats coexist. Near animals use a bounded pool of coat detail. A coat does not model every hair. Wet sand samples recent waves, and spray and rain use particles. The renderer does not solve pore flow or track every water molecule. In Desktop 165 the fictional home world had a 4,096 m radius, 1.8 million km from the model Earth. At that version's 30 km boundary flight switched to an orbital representation. [Desktop 168](LOGIKLABB-168.md) changed the radius and the flight boundary. Distant bodies have no playable ground layer.

## What the sky data means

- Planet positions use a fixed J2000 snapshot from [JPL approximate elements, table 1](https://ssd.jpl.nasa.gov/planets/approx_pos.html). Earth uses the Earth–Moon barycentre approximation with a separate approximate lunar offset. The Earth surface uses [Blue Marble, Reto Stöckli, NASA GSFC](https://science.nasa.gov/svs/blue-marble-a-seamless-image-mosaic-of-the-earth-wms/). The Moon uses the [NASA GSFC and Arizona State University LROC colour map](https://svs.gsfc.nasa.gov/4720/). Weather on other planets is procedural.
- The adapted star dataset in `RelationCloudStarData.js` is derived from [HYG v4.1 by David Nash, Astronexus](https://github.com/astronexus/HYG-Database) and remains under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). It keeps 6,805 stars with known distances within 10 pc or apparent V magnitude at most 6.25, excluding the Sun. Records store XYZ in parsecs, absolute visual magnitude and B−V in float32. Missing colour indices use 0.6.
- The outer markers use 33,661 entries from [Véron-Cetty & Véron, 13th edition, via HEASARC](https://heasarc.gsfc.nasa.gov/W3Browse/all/veroncat.html), sampling every fifth row and retaining redshifts between 0.00001 and 9. Their positions use [line-of-sight comoving distance](https://ned.ipac.caltech.edu/level5/Hogg/Hogg4.html) with a flat matter and cosmological constant model, H₀ = 67.4 km/s/Mpc and Ωₘ = 0.315. Gaps reflect survey coverage and sampling. Dot brightness is for navigation. The 46.5 billion light-year travel radius represents an approximate observable scale. It is a navigation limit, with no claim about the full extent of space.
- Galaxies and nebulae use rounded bearings and distances and generated density fields. The quasar shortcut represents [3C 273](https://science.nasa.gov/image-detail/amf-8fbf463b-8c81-4722-8107-24b014bff697/). Black hole radii use 2GM/c² for fixed mass estimates. Discs, jets and light bending are illustrations. No relativistic evolution is simulated.
- The [WMAP nine-year ILC v5 map](https://lambda.gsfc.nasa.gov/product/wmap/dr5/ilc_map_get.html) shows microwave temperature differences in Galactic coordinates. HEALPix NESTED 512 was averaged to 256 and sampled onto 1,024 × 512 pixels, with 2 µK per code step about 128.
- [IRAS ISSA 100 µm from NASA/IPAC via LAMBDA](https://lambda.gsfc.nasa.gov/product/iras/iras_issa_tp_get.html) uses Galactic coordinates. [GALEX GR6 AIS near-UV from NASA via CDS HiPS](https://doi.org/10.26093/cds/aladin/317r-yke) uses equatorial coordinates. Both 512 × 256 views use an asinh display stretch between percentiles 1 and 99.93. Black can mean a mask or missing signal. These are false-colour previews with independent scales. Use the original FITS data for quantitative analysis. Each packaged data module records the source URL.

## Verification

Run the following from the source root in PowerShell with the existing Windows runtime.

```powershell
$env:GG_TEST_AQUARIUS='1'
& .\.venv-windows\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_ -k test_island_ -k test_gg_field_camera -k test_world_parallel_fire tests.test_game_engine_cloud_causal_language
& .\.venv-windows\Scripts\python.exe -B -X utf8 -m unittest tests.test_app_patch
```

The 19 engine tests passed on the Desktop 165 working tree. A flight test initially expected the same coordinate origin throughout the trip. It now checks continuity of position and heading across the change of origin. A separate Radeon WebGL 2 check mapped input intensities 2, 4, 8 and 16 to four distinct output levels, 244, 250, 253 and 254. The saved engine views are 1,280 × 720 stills from the display worker. Revisit the commands above to inspect motion. Still captures do not establish frame rate or exact agreement with a photographic reference.
