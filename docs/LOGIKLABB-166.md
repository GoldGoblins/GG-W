# Logiklabb · Desktop 166

## Inspect the lighting

The aim was to retain the readable lagoon reflections while giving the other environments more depth, natural light and detail between the camera and the horizon.

| Camera | Look for | Remaining limitation |
| --- | --- | --- |
| `@rom`, `@grekland`, `@amazonas` | Follow the stone approach from a low angle. Look for sun on the stone and soft colour under the canopy. | Small props are placed in local patches. Distant trees still use simpler crowns. |
| `@skog`, `@norden`, `@äng` | Walk into shade. Compare skylight on upper leaves with the darker underside, grasses and gaps along paths. | Repeated trees, animal silhouettes and some transitions in detail remain visible. |
| `@öken`, `@aggraba`, `@nordpolen` | Compare exposed stone, sand, dry grass and sparse frost. | The landforms are procedural. The distant peaks can look too regular. |
| `@druvor`, `@vingård` | Move from the grapes to the rows behind them. Observe how the focus plane moves. | Focus is estimated from the centre of the frame. Fast focus changes can still occur. |
| `@strand`, `@dimma`, `@klart`, `@stim` | Compare flame highlights, reflections, the horizon and submerged light. | Image-space diffusion can cross silhouettes. Only the camera contributes to shutter blur. |

## How a surface receives light

1. The planet shaders separate direct sunlight from sky and ground fill. Material coordinates follow the dominant face or the circumference of shafts. The vegetation shadow pass also writes an estimate of reflected colour. A separate 512 × 512 orthographic view caches the static coast in sunlight.
2. At half width and half height the light pass reconstructs position and a local normal from depth. It sends four cosine-weighted rays per sample, taking up to six steps per ray. Each step compares the ray with camera depth and, where available, depth from the sun. A ray can gather a colour outside the camera view if the sun sees that surface. The test for crossing a sunlit surface rejects rays approaching its unlit side.
3. A depth-weighted 3 × 3 gather suppresses noise across edges. Contact occlusion, diffuse colour transfer and light through foliage are combined in linear space. The receiver colour is estimated from the shaded surface. The maximum reach of a ray is 4.4 scene metres. The effect fades between 65 and 105 metres of camera depth.
4. With floating-point colour targets, highlight diffusion uses five scales. A median of nine central depth samples drives focus. The previous camera projection contributes to a short shutter while moving. Pauses, teleports and large camera cuts reset it. The display curve compresses highlights. Survey views omit focus and shutter.
5. The ground cover and eleven new instanced models add grass, rushes, straw, shrubs, rubble, pebbles, frost, masonry fragments, jars, paving and obelisks. Placement depends on habitat, slope, paths and local structures. Paving samples the slope across each slab. A continuous stone bed covers the joints. The approach test includes the width of the grass clumps. The wave solver keeps its fixed step and conservative fluxes. Quiet cells avoid expensive foam operations, and only the displayed pose generates dolphin runoff.

This is single-bounce software ray marching over two depth projections in WebGL 2. A hidden surface can be absent from both. Thin objects, water that does not write depth and near-grazing intersections can produce misses. There is no full-scene acceleration structure, hardware ray-tracing requirement, spectral transport or convergence to a path-traced reference.

## Evidence and reproduction

Run from the root of the Desktop 166 source with the installed Windows environment. The rendering probe requires Qt WebEngine, WebGL 2 and half-float colour support.

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1'; & $py -B -X utf8 -m unittest -k test_planet_ -k test_island_ -k test_gg_field_camera -k test_world_parallel_fire -k test_self_adapting_coast_ -k test_coast_transfer_ tests.test_game_engine_cloud_causal_language
$env:GG_TEST_AQUARIUS_HD='1'; & $py -B -X utf8 -m unittest tests.test_game_engine_diffuse_gpu
& $py -B -X utf8 -m unittest tests.test_app_patch
```

The 22 selected engine tests passed. The added coverage checks the camera shutter, buffer selection, model triangles, placement on five approaches and the packed wake field. The independent WebGL test measures a 24 × 108 region on a neutral wall at 320 × 180. The first implementation incorrectly picked up green from the wrong side of an emitter. Adding a depth-crossing test corrected this case.

| Source in the controlled scene | Mean linear RGB in the indirect buffer | Mean displayed RGB, 0–255 |
| --- | --- | --- |
| Red wall | 0.1003, 0.0010, 0.0010 | 103.4, 89.1, 91.3 |
| Blue wall | 0.0010, 0.0010, 0.1003 | 85.9, 88.8, 108.7 |
| Wall removed | 0, 0, 0 | 90, 92, 95 |
| Green panel facing away from the traced rays | 0, 0, 0 | 90, 92, 95 |
| Green panel supplied by the sun view alone | 0, 0.1886, 0 | 87.1, 111.3, 89.5 |

All 20 pairs loaded and the split controls passed in a local Qt check. The hidden page timed out waiting for image decode promises on the first attempt. The repeat used image load events, source dimensions and canvas drawing. The comparison uses the same home program, destination frames, 16:9 camera and frozen time of 3.55 seconds on both versions. It covers the 15 biome destinations and five views of the island, weather, underwater scene and grapes. JPEGs are local review material. A separate motion sample on AMD Radeon Graphics with ANGLE D3D11 at 1280 × 720 rotated yaw by 0.005 radians per frame and synchronously read a centre pixel. The medians for the last 17 of 30 samples were 34.4 ms at the beach, 32.7 ms in Rome, 44.3 ms in the forest, 34.2 ms at the grapes and 31.9 ms back at the beach. The first beach sample before the foam fix took a median of 1034.9 ms during repeated simulation catch-up. The timing run preceded the final paving adjustment. These timings include readback stalls and exclude the rest of the desktop and training workload. They cannot establish a live frame rate.

## Design references

The [earlier guide index](../knowledge/research/logiklabb-fotorealism-2026-12-16-guider.md) and [technical review](../knowledge/research/logiklabb-fotorealism-2026-12-16.md) informed the material and light checks. The visual comparisons used [Rockstar’s environment images](https://www.rockstargames.com/VI/media/screenshots) for foreground density and [Digital Foundry’s lighting analysis](https://www.youtube.com/watch?v=9zVIy_La7nk&t=427s) for warm and cool light in shade. The Skyrim references were [Skylighting](https://www.nexusmods.com/skyrimspecialedition/mods/139352), [Community Shaders screen-space GI](https://github.com/community-shaders/skyrim-community-shaders/blob/dev/src/Features/ScreenSpaceGI.h) and [Cabbage ENB](https://www.nexusmods.com/skyrimspecialedition/mods/103042?tab=description).

The implementation draws on [McGuire and Mara’s screen-space ray tracing](https://jcgt.org/published/0003/04/04/), [LearnOpenGL on bloom](https://learnopengl.com/Guest-Articles/2022/Phys.-Based-Bloom) and [Epic’s camera guidance](https://dev.epicgames.com/documentation/en-us/unreal-engine/cinematic-depth-of-field-in-unreal-engine). The scene, meshes and shaders run locally. No game assets or mod files were imported.
