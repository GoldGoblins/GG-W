# Logiklabb · Desktop 168

## Try the flight

Start at `@strand`. Use **Shift + Space** to climb. The cloud shell spans 904–2,568 m above sea level. The flight camera changes coordinate systems at 6,371 km above sea level. The same star catalogue, gas volumes and Sun remain in view. **F** in free space stops the current movement and faces the Sun at the current position. Press **Shift + Up** to approach. Try `@sol` and `@orion` directly. **R** returns to the beach.

At the beach use **Ctrl** to dive. Try `@fjord`, `@skog`, `@äng`, `@amazonas`, `@rom` and `@vingård` at ground level. Compare `@regn`, `@dimma` and `@klart` without moving the camera.

## What changed

- The home world's radius is 6,371,000 m, based on the [NASA Earth Fact Sheet](https://nssdc.gsfc.nasa.gov/planetary/factsheet/earthfact.html). Its spherical circumference is 40,030 km. A 1.7 m eye has a sea horizon about 4.65 km away, ignoring refraction. Home has fictional geography. The separate survey Earth remains a destination. The named habitats blend into the regional terrain from 1.28 to 2.60 km. Buildings, the lagoon and animal models keep their authored metre sizes.
- Ground tiles and instance matrices use nearby origins before conversion to GPU floats. The cube face lattice reaches a maximum spacing of about 0.506 m at its finest level. Large triangles no longer vanish through the ocean because their chord runs below the sphere. The signed terrain height also keeps the coast from expanding to fill coarse cells. Storm haze and sky use the same near intersection with the ocean.
- Three generated image sheets supply 17 botanical layers and derived relief, roughness and transmission. The engine draws shaped foliage cards, mipmapped silhouettes and nearby Gaussian details sampled from plant surfaces. This is a hybrid renderer. It uses neither full-scene photogrammetry nor a trained Gaussian field for every plant. A common aerial perspective prevents the distant canopy from turning into a pale disc. The Roman forum has a level foundation and continuous paving.
- Cloud displacement and wind velocity come from one clock. They drive leaf motion, rainfall and cloud motion. The weather field uses wind shear and procedural humidity. Far above the clouds a regional coverage approximation filters the same atmospheric shell. This is idealized weather. The model does not forecast real storms.
- The central 32 × 32 m of the lagoon transport air and silt through a 96 × 96 × 8 grid, down to 3 m, at 12 updates/s. Horizontal transport shares the surface solver. The reconstructed vertical flow and wet sand memory are approximations. The open ocean uses analytic waves. There is no global three-dimensional Navier–Stokes solve.
- Full-screen gas integration was the main bottleneck. Each visible volume now integrates 24 steps within its projected bounds at up to 128 × 72 samples per view, with reuse for sub-texel changes. Stars and the Sun retain separate full-resolution rendering. Close solar passes slow progressively. A stalled update contributes at most 50 ms of free-space motion.

## Encounters, prediction and the clock

Open `@varg` and press **E** near the wolf. It takes a 14-second walk toward the herd and returns. **V** switches the active route at the same instant, so the wolf can move sideways when switching mid-walk. At `@torget` walk within 3.5 m of a passer-by and press **E**. Six residents follow paths, pause, turn toward you and offer directions. The scene checks distance and terrain visibility. The text equivalents are `@möt`, `@väg`, `@bakåt` and `@framåt`.

These behaviors adapt the old GAME ENGINE routines, local population budget, perception and nearest-target interaction from [life](../backend/game_engine_life.py), [population](../backend/game_engine_world_population.py) and [NPCs](../backend/game_engine_npc.py). They run on the existing Logiklabb clock with instanced geometry. There is no second game server. Legacy content adapters, guest emulators, commerce and unrelated gameplay remain separate. The guide and townspeople use authored rules. Hunting agents use the learned lead for their prey and animals can flee the observer.

With the lab running, the active renderer samples 15 kinds of motion covering wildlife, water, wind, the player, residents and the guide. It sends fixed-size error totals through the existing frame report. Each type compares five velocity multipliers from 0 to 2. A change must improve mean normalized squared error by more than 0.002 on both the fitting intervals (at least 16) and separate control intervals (at least 8). Adjacent intervals can be correlated. The model stores 15 small indices in the existing checkpoint when it accepts a change. Selecting Aquarius teaching also admits validated prediction labels to the existing causal trainer. This does not train a model of every mesh, pixel or physical law. A better control score does not establish a higher capture rate.

**B** and **N** pause and step one second at 60 ticks/s. Use Play to resume. The analytic actors can be evaluated directly at a tick from the clock, route and current command. No per-frame pose log is allocated. Changing the route takes constant storage and still costs processing time. Only the current command and the six walk-clock offsets are retained. Earlier interactions cannot be recovered after replacement. Dynamic flocks hold while stepping. A discarded renderer rebuilds its local simulation. Camera input, learned weights and the full history of water transport are outside this rewind. The [Aquarius memory implementation](https://github.com/aquariuslab/computer/blob/bc56ff973c1120af27e7dec31812d28b4ac985a3/engine/runtime/src/memory.ts) has a distinct undo-log mode. The precise conditions of the quoted Merlin demonstration remain unverified.

## Local verification

Source version Desktop 168 on Windows, Qt WebEngine, WebGL 2, 1280 × 720, optional pinned Aquarius assets installed. Run in PowerShell at the source root.

```powershell
$env:GG_TEST_AQUARIUS_FLIGHT='1'
$env:GG_TEST_AQUARIUS='1'
$env:GG_TEST_AQUARIUS_HD='1'
& .\.venv-windows\Scripts\python.exe -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet -k island -k colour_transfer
```

All 27 selected checks passed in 78.210 s. The flight probe first confirmed actor motion at the wolf and market destinations. The shader compiler issued warnings about redundant NaN checks. The flight test dispatches actual key events to scene navigation. It runs the display loop in the same WebEngine context with 12 ms timer callbacks in place of hidden-window animation frames. It measures GPU queries around presentation and the completion rate after warmup. It requires a working GPU timer and checks each steady interval's median against 5 ms. It excludes cold compilation, app UI load, and physical input-to-monitor latency.

| Route | One-second intervals | GPU median range (ms) | Highest interval p95 (ms) | Completed frames/s |
| --- | ---: | ---: | ---: | ---: |
| Crossing the coordinate boundary | 1 | 2.208 | 4.166 | 59.44 |
| Outbound after crossing | 4 | 0.676–0.983 | 2.374 | 60 |
| Near the Sun | 4 | 1.216–1.727 | 3.038 | 60–61 |
| Orion | 4 | 1.350–2.240 | 4.117 | 60–61 |

Before the gas rewrite a local moving probe at `@sol` produced 340–375 ms GPU readings. In an earlier run after the rewrite, one Orion interval had a 5.019 ms p95. Individual frames can exceed 5 ms. A fast GPU pass does not imply a 5 ms display interval.

A separate local 1280 × 720 clear weather probe at fixed camera positions measured 11.10 ms above the lagoon (224 m), 15.13 ms at the beach and 19.48 ms in the forest (2.4 m above ground). Each figure is the median of five one-second GPU medians following two warmup intervals. These manual measurements are report-only and predate the final interaction changes. The scripted 5 ms budget is specific to the steady space measurements.

The local comparison gallery was captured before adding the interactive characters. It contains 42 engine JPEGs across 28 views. Twelve pairs compare 167 with 168 at corresponding local offsets. Geography and atmospheric scale changed between builds. Two more pairs sample 2 m on either side of the coordinate boundary in 168. The mean absolute channel differences were 0.00008 and 0.112 out of 255 toward the Sun and back toward home, respectively. This checks two specific poses. It cannot certify every heading or all graphics drivers. Early checks found a missing shader uniform, excessive tile counts near cube corners, bright dots from unresolved clouds and rain haze ending at the lagoon edge. These were corrected before the final run. Temporary WebEngine profiles were scoped to the test and removed.

## Simulation and training checks

```powershell
& .\.venv-windows\Scripts\python.exe -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_model_store -k planet_rewind -k planet_motion -k motion_policy -k coast_policy -k self_adapting_coast
& .\.venv-windows\Scripts\python.exe -B -X utf8 -m unittest tests.test_game_engine_cloud_omni tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_show_preserves_prior_modes_and_callbacks_without_replacing_stable_button_text
$env:GG_TEST_AQUARIUS='1'
& .\.venv-windows\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -p 'test_game_engine_cloud*.py' -k inverse -k revers -k rewind -k biject
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS='1'
& .\.venv-windows\Scripts\python.exe -B -X utf8 -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
```

The inverse, reverse, rewind and bijection selection passed all 28 checks in 35.092 s. One source assertion still expected a signature from before the optional document reader. The isolated rerun and the full selection passed with the current signature. The full-tape and reduced forward computations are still compared. The first Roman contact test also expected an empty square. The check now requires six citizens, six finite contact shadows and no deer there.

Five focused checks included fitting, failure cases, the store, coast policy and rewind. The test oracle compares every state back to the start of a 14-second trajectory using 841 samples. After one million forward tick increments and one million inverse increments, all 264 bytes sampled at tick 215 matched. This includes poses of a wolf, walker, dolphin, fish, gull, hull and wind. Choosing either route and evaluating 100,000 guide poses took 19.98 ms in the final flight suite. The test alone records reference samples. This is a bounded test of specific state, without a claim of free evaluation or full game rollback.

All 23 shared training and workbench checks passed. The full HD run with native training passed in 141.921 s. The real Qt key bridge moved the camera, selected the wolf branch and stepped 60 ticks. The GPU completed the visit to the market before returning home. A resident responded. The test read the saved model after pause and confirmed that the 15 motion indices matched memory, with two different from the starting values. The test's outer scratch directory was cleaned up (214,888 bytes reclaimed).

| HD scene | Cold first frame (ms) | Average frames/s after startup | Median interval GPU (ms) |
| --- | ---: | ---: | ---: |
| Landscape | 2,450 | 59.87 | 4.27 |
| Beach | 11,604 | 45.23 | 15.71 |
| Fire | 384 | 59.44 | 0.76 |

The fire simulation used interpolation and reported 0.45× real time in the final popup sample. An initial HD attempt without the native training setting reached the harness timeout. The old 11-second cold island deadline was missed. The test now uses the display's 22-second cold deadline and retains the measured first-frame time. Fast scene changes initially hit the 5-second steady watchdog. On a new landmark, the display now uses a cold window until GPU completion confirms the current visit. One later HD attempt hit a causal worker timeout during the fire scene. It did not repeat in the isolated run. The training timeout was not changed.

The tests used isolated temporary models. The user's own checkpoint was left untouched.

## Design references

- [ProceduralPlanets](https://github.com/ZyFou/ProceduralPlanets) and [Ray Tracing a Tiny Procedural Planet](https://casual-effects.com/research/McGuire2019ProcGen/McGuire2019ProcGen.pdf) informed the review of cube-sphere subdivision, atmospheric shells and analytic intersections.
- [Terrain3D Scatter](https://github.com/aL1-robot/terrain3d_scatter), [ProcThreeTree](https://github.com/SamG-Coder/ProcThreeTree) and its [2.9 release](https://github.com/SamG-Coder/ProcThreeTree/releases/tag/v2.9.0) informed streaming, placement filters and distant plant representations. The interactive tree demo was unavailable to the research browser.
- [The 80 Level environment breakdown](https://80.lv/articles/building-an-overgrown-futuristic-city-in-unreal-engine-5) describes authoring at real scale with global wind and individual leaf variation. [Supercell](https://patch.gg/blendi/supercell) illustrates wind, pressure and humidity in an idealized vortex. The project description was available, its file view was not.
- [Watershed](https://github.com/Leonxlnx/watershed), [GPU Gems on 3D fluids](https://developer.nvidia.com/gpugems/gpugems3/part-v-physics-simulation/chapter-30-real-time-simulation-and-rendering-3d-fluids) and selected excerpts from [Day at the Beach](https://www.youtube.com/watch?v=8AB-Yu6yB_w&t=337s) informed shoreline interaction, light and suspended matter. The video was used as a visual reference only.
- [LightweightVK examples](https://github.com/corporateshark/lightweightvk_ai) target a separate graphics API. No external runtime, Vulkan port, third-party model pack or cloud service was added.
