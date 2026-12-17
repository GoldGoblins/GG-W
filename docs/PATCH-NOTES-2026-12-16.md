# GG AI Desktop 164

16 December 2026 · Changes since Desktop 143

## Try the beach

After updating the desktop, restart it and check for **164** in the title
bar. The beach uses the optional local [Aquarius](https://github.com/aquariuslab/computer)
runtime. With Git and Node.js 24 installed, run this once from the project root.

```sh
node packaging/build_aquarius.mjs --fetch
```

The builder fetches the source revision listed in
[config/dependencies.json](../config/dependencies.json), checks the source
and builds the browser modules under `.runtime`. To rebuild from an existing
checkout, omit `--fetch`. See the upstream license for the component terms.

Open **GAME ENGINE → LOGIKLABB → 3D RELATIONSMOLN → MODELL**. Under
**Textminne**, select **LADDA AQUARIUS · PLATO**. Press **STARTA** and
enter `@strand` in the scene chat. Click the preview to enlarge it.

| Action | Control |
| --- | --- |
| Move and steer | WASD, hold the right mouse button and drag |
| Look around | Drag with the left mouse button |
| Rise, descend or reset | Space, Ctrl or R |
| Dive, swim and surface | Hold Ctrl through the surface, swim with WASD, rise with Space |
| Visit the forum or forest | `@rom` or `@skog` |
| Inspect Gaussian splats | `@växt`, `@snäcka` or `@byst` |
| List destinations or visit the school of fish | `@biomer` or `@stim` |
| Move four times faster, including on ascent and descent | Hold Shift in an island scene |
| Visit a reef or try a different layout | `@lagun`, `@atoll`, `@ny ö` or `@ö 42` |
| Change the light | `@skymning` or `@natt` |
| Switch scenes | `@landskap` or `@eld` |

## What changed

**144–150 · Workbench and local simulation.** The model fills the workbench,
with controls over the scene and graphs along the bottom. Focus hides the
overlays. The model and the scene can open in separate windows. Text memory
can test next-byte predictions and inspect the local Aquarius sources.
Landscape and fire scenes support local 720p playback.

**151–154 · Water and wildlife.** The first five islands added a pier, a
rocking sailboat, gulls, fish and leaping dolphins. Wind, shallow water and
the coastline shape the waves. The enlarged view and preview share a camera
and one active renderer. Hidden previews stop drawing. Logiklabb reports
its own model, work and graphics buffers separately from desktop memory.

**155–157 · Exploring new coasts.** Two lighthouse reefs and ten outer
islands extend the area to 128 × 128 metres. Moving animals and floating
objects disturb the water. GG tests small changes to nine sectors of a
coastline and checks path height and slope before keeping an adjustment.
Later layouts can use those adjustments. The active coast stays fixed.
Aquarius, Qwen4 and ChatGPT now have individual controls under **Lär modellen**.

**158–160 · Light and materials.** The pier has weathered planks and coiled
rope. Granite outcrops, palm fronds, curved leaves and grass have finer
surface detail. The sky and the reflected sky trace separate paths through
the same cloud volume. Reopening the same coast reuses its seabed and wave
data when the full coastal profile matches.

**161 · From beach to space.** Hold Space to leave the pier and climb
through a cloud layer 113–321 m above sea level. Right-drag down to look
back at the islands. Move with WASD to follow the curve of the planet.
Travel speeds up above 6 m and levels off in deep space. Press R to return.
The planet has a radius of 4,096 m. Remote continents have their own
terrain, rocks and plants. Detailed water interactions and wildlife are
concentrated in the original archipelago. The sky uses an approximate
atmosphere and directional sun, moon and stars.

Look at the deck, palm roots and shutters up close. The wood grain follows
the surface, thin leaves transmit sunlight, and feathers and wet skin
respond differently to the sun. The geometry and materials are procedural.
The reference photos guided their design.

**162 · Terrain, wildlife and diving.** The planet subdivides the terrain
near the camera. Soil moisture, altitude and slope influence where plants
grow. Try the following destinations from the scene chat.

| Environment | Commands |
| --- | --- |
| Dunes, pyramids, oasis and rainforest | `@öken`, `@aggraba`, `@amazonas` |
| Northern valleys, fjord, mountains and polar ice | `@norden`, `@fjord`, `@berg`, `@nordpolen`, `@sydpolen` |
| Forest, steppe, meadow and oat field | `@skog`, `@stäpp`, `@äng`, `@åker` |
| Classical landmarks and vineyard | `@grekland`, `@rom`, `@vingård` |

Local flocks react to nearby predators. Enter `@stim` to see three tuna
chase 20,000 sardines. Groups of 100 fish share a guide, with individual
placement and motion. Schools in more distant waters are smaller.
Surface swells move the boat and buoys. You can swim below sea level
down to the seabed. The scenery and wildlife are procedural. The
[research notes](../knowledge/research/aquarius-project-audit-2026-12-04.md)
describe the visual references, tradeoffs and gaps in coverage.

**163 · Close views and the Roman forum.** Walk around the shell or the
plant to see a photo capture from different angles. The bust uses a
converted 3D mesh. The three objects load locally near their pedestals.
[Credits and visual review](../knowledge/research/aquarius-project-audit-2026-12-04.md)
include the original creators, license and modifications.

Wolves, roe deer and birds use animated meshes. A layer of procedural
Gaussian fibres follows up to four animals within six metres. The new
forum has a temple, baths, arcades, homes and an amphitheatre. Offshore
wave crests no longer draw rows of foam across deep water. A shared 3D
texture adds fine detail to the sea, terrain and building materials.

**164 · Light, terrain and materials.** The [six rendered views](gg-logiklabb-material-164.jpg)
show the beach and forest, a wolf and the fjord, then the forum and the
market. New local shading uses depth and sky visibility. Sunlight filters
through branches and mountain mist varies in three dimensions. Four
AI-generated samples add detail to stone, forest soil and sand. Near
the forest floor, procedural Gaussian splats follow the terrain.
[Visual review and technical sources](../knowledge/research/aquarius-project-audit-2026-12-04.md).

## Reading the performance numbers

The window readout measures completed scene frames. The lower graph tracks
the model view. The [desktop screenshot](gg-logiklabb-strand-160.png) shows
60.0 frames/s and 9.19 ms of GPU time for one moment in the enlarged view.
Frame rate changes with the scene, hardware and other work.

Desktop 164 passed 19 targeted tests. Two HD attempts missed the
11-second limit. Matching the shader inputs to the geometry removed
redundant linking. The full Windows HD test then passed. The first
beach frame took 6.26 seconds. The preview averaged 54.32 frames/s
over seven subsequent intervals with a median GPU time of 12.39 ms.
The enlarged view reported 40.6 frames/s at one moment. These figures
do not measure the forest or market.

For Desktop 163, all 18 targeted tests passed after two corrections.
Two Windows HD runs exceeded the 11-second beach startup limit. After
moving shader compilation earlier, the test passed at 10.51 seconds.
The beach averaged 50.13 frames per second after startup in the preview.
The enlarged view reported 39.5 frames per second at the sampled moment.
These figures cover one run of the beach scene.

For Desktop 162, 16 targeted tests and both Windows HD runs passed. In
the final run, the beach preview took 9.40 seconds to show its first
frame and averaged 56.59 frames/s over seven subsequent intervals with
model training active. The median GPU time was 11.15 ms. The enlarged
window showed 44 frames/s in one sample. These timings cover the beach.
Travel between distant sites can briefly interrupt smooth motion.

For Desktop 161, 15 targeted tests passed. The Windows HD test with
native model computation passed with the standard time limits. After
startup the preview averaged 57.9 frames/s over a short run. One sample
in the enlarged window showed 43.0 frames/s. The test notes also cover
two startup timeouts in a different Qt test configuration.

For Desktop 160 on Windows, 13 targeted tests passed. The full HD test exceeded its
11-second startup limit. A separate run with more startup time passed
the camera, preview, pause, resume and scene-switch checks. During training,
the preview averaged 17.4 frames/s in that run. The enlarged window showed
33.5 frames/s in one sample. See the [test notes](../knowledge/research/aquarius-project-audit-2026-12-04.md)
for the measurement conditions and reproduction commands.
