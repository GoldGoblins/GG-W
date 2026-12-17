# Logiklabb · Desktop 167

## Compare the wolf and the atmosphere

Open the planet in Game Engine. Enter each command separately.

| Place | What to check |
| --- | --- |
| `@varg` | Approach the animal and walk around it. Inspect the eyelids, muzzle, toes and space between the legs. The animal by the trail stays in place. The other wolf follows the herd. |
| `@äng` and `@stäpp` | Compare `@regn`, `@dimma` and `@klart` without moving the camera. Rise above the field and look for gaps in the cloud deck, shadow and haze at different distances. |
| `@strand` | Look across the hearth for smoke moving with height. Walk between the fire and the water and inspect the reflected clouds. |

The local review folder pairs seven wolf views and five sky views with earlier captures. The original wolf is shown from the new comparison cameras with the legs at rest. The weather pairs use the same camera and simulation time. The review images and the uncompressed source sheets are separate from the desktop package.

## Image reconstruction

The three generated RGBA sheets contain two profiles, front and rear views, and two close views each of the head and paws. The offline baker follows connected alpha contours, fits sections at anatomical landmarks, transfers colour from the registered projections and adds elongated guard hairs. The source views do not provide measured hidden geometry. The missing depth, limb profiles, eyelid fit and hair directions are estimates. This is a reconstruction with oriented Gaussian primitives, without camera calibration by structure from motion or gradient training.

The game loads the baked data near the animal. Each record occupies 12 bytes. Coordinates use 1/25,600 metre units. The normal uses two octahedral components. The final four bytes hold sRGB, radius, joint and fibre flags. Projected covariance ellipses are sorted in depth bins and use a recessed depth pass for focus and overlap. Detail decreases with distance. The previous mesh remains as a shadow caster and a fallback during loading. The static export stores a rest pose, with no animation or changing illumination.

To reproduce the bake from the project root, substitute the folder containing the three original PNG sheets. Python needs NumPy and Pillow. Use the same input dimensions and framing. The landmarks apply only to this wolf.

```powershell
$review = Join-Path ([Environment]::GetFolderPath('Desktop')) 'GG Logiklabb - Varg'
& .\.venv-windows\Scripts\python.exe -B -X utf8 tools/world/bake_wolf.py "$review/varg-kallvyer.png" "$review/varg-portratt.png" "$review/varg-tassar.png" --splat "$review/Gravarg.splat"
```

## Weather and light

[Fabian Bauer’s SIGGRAPH presentation for Rockstar](https://advances.realtimerendering.com/s2019/) describes sharing atmospheric information across rendering passes. Here a moving density field drives the storm deck, solar attenuation on the ground, the wolf, water and scattering between the viewer and the visible surface. The rain field uses a precomputed slice in the cloud volume. The shader estimates direct light through the lower deck with a few samples. The system does not solve multiple scattering or fluid flow. The hearth plume uses a short ray march clipped by the scene depth.

## Local checks

```powershell
$env:GG_TEST_AQUARIUS='1'
$env:GG_TEST_AQUARIUS_HD='1'
& .\.venv-windows\Scripts\python.exe -B -X utf8 -m unittest -k test_planet_ -k test_island_ -k test_gg_field_camera -k test_world_parallel_fire -k test_self_adapting_coast_ -k test_coast_transfer_ tests.test_game_engine_cloud_causal_language
& .\.venv-windows\Scripts\python.exe -B -X utf8 -m unittest tests.test_game_engine_diffuse_gpu
```

The first set passed 23 tests. The GPU diffuse-light test also passed. After the final rendering changes the nine affected checks passed again. ANGLE reported X3577 warnings on finite-value guards. Both asset formats contained 321,329 points with identical RGB bytes. The maximum measured coordinate difference was below 0.020 mm in model units.

## Rain performance

[GPU Gems 3 on low-resolution effects](https://developer.nvidia.com/gpugems/gpugems3/part-iv-image-effects/chapter-23-high-speed-screen-particles) describes the importance of depth discontinuities at a silhouette. [Epic’s cloud rendering documentation](https://dev.epicgames.com/documentation/unreal-engine/volumetric-cloud-component-in-unreal-engine) discusses trading cloud tracing resolution against cost. In this renderer the storm is traced at 384 × 216 and its mirror at 192 × 108. A 640 × 360 buffer stores air radiance and transmission for a 1280 × 720 frame. The final pass weights the four nearest samples using scene depth. Rain streaks and close smoke keep full resolution. The camera submits only vegetation batches intersecting the view, while shadow and reflection cameras keep the original scene. At the forest lookout, 133 of 400 detailed pines were inside the camera bounds.

The first short developer run at `@varg` in rain measured 27–32 ms GPU intervals. The final Qt WebEngine check used the same worker on AMD Radeon integrated graphics, five warmup frames per mode, then 5.5 seconds of gentle camera movement at 1280 × 720. Median of five reported one-second GPU medians was 22.2 ms clear and 22.6 ms rainy. Completed frames ranged from 20–25/s clear and 19.6–24.2/s rainy. These are brief samples, excluding startup. CPU work, frame pacing and actual presentation can all affect displayed rates. The JPEG comparisons are individual frames.

The final targeted set covered ten tests including a new vegetation and weather buffer check. An older assertion initially failed because it expected the composite immediately after light gathering. It now verifies the intermediate half-resolution target and its connection to the composite. The corrected test passed.
