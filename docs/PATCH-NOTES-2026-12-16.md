# GG AI Desktop 160

16 December 2026 · Changes since Desktop 143

## Try the beach

After updating the desktop, restart it and check for **160** in the title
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

## Reading the performance numbers

The window readout measures completed scene frames. The lower graph tracks
the model view. The [desktop screenshot](gg-logiklabb-strand-160.png) shows
60.0 frames/s and 9.19 ms of GPU time for one moment in the enlarged view.
Frame rate changes with the scene, hardware and other work.

On Windows, 13 targeted tests passed. The full HD test exceeded its
11-second startup limit. A separate run with more startup time passed
the camera, preview, pause, resume and scene-switch checks. During training,
the preview averaged 17.4 frames/s in that run. The enlarged window showed
33.5 frames/s in one sample. See the [test notes](../knowledge/research/aquarius-project-audit-2026-12-04.md)
for the measurement conditions and reproduction commands.
