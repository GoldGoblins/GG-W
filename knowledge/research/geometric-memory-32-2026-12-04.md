# 32 patterns: recall, conventional comparison and stability

**Date:** 2026-12-04. **Scope:** current associative memory, 32 stored patterns
of 512 symbols, eight sequential recall sweeps. The new character-language
experiment is evaluated separately below.

**Result:** geometry correctly encodes and reads the neural state, but gives no
measured recall, memory or speed advantage over the same ordinary factorized
network in these tests. Factorization reduces storage/work relative to a dense
matrix. The additional geometry costs time and arrays. These findings do not
establish data-center-equivalent capacity or a physical computing shortcut.

All aggregates, timing ranges, source versions and exact reproduction commands
are retained in [the compact evidence record](geometric-memory-32-2026-12-04.json).
Raw vectors, output states, frames and browser profiles are not retained.

## 1. Learning and recall

Four predefined families were tested: orthogonal binary Walsh patterns,
orthogonal ternary patterns with 25% shared zero positions, random binary
patterns, and random ternary patterns with independently placed zeros.
Each family has 32 distinct memories. Each condition uses two seeded stimuli
per memory, hence 64 inputs per table row. There are 1,792 inputs overall.

Three implementations receive the same learned matrix, input, thresholds and
update order:

1. An independent dense **Int8** matrix, with zero diagonal.
2. The production ordinary factorized recall, without geometry.
3. Factorized recall with all trained factor rows decoded from real 3D
   coordinates, and every query input/output encoded and inversely read through
   the moving production geometry.

No expected pattern is supplied to recall or used for answer lookup. It is used
only to score completed results. The dense implementation independently forms
the Hebbian matrix; 64 spread weights per family are also checked directly.

**All three paths produced exactly the same outputs on all 1,792 inputs.**
There were zero geometric readback rejections. Thus the following primary
results apply identically to dense, ordinary-factor and geometric-factor recall.

| Corruption | Binary: exact patterns | Binary: correct symbols | Ternary shared-zero: exact patterns | Ternary: correct symbols |
|---|---:|---:|---:|---:|
| None | 64/64 | 100% | 64/64 | 100% |
| 5% symbol noise | 64/64 | 100% | 64/64 | 100% |
| 10% symbol noise | 64/64 | 100% | 64/64 | 100% |
| 20% symbol noise | 54/64 | 99.512% | 39/64 | 98.975% |
| 30% symbol noise | 6/64 | 95.215% | 7/64 | 94.983% |
| 25% positions zeroed | 64/64 | 100% | 64/64 | 100% |
| 50% positions zeroed | 63/64 | 99.951% | 63/64 | 99.963% |

Zeroing a selected ternary position that already contains zero does not change
that symbol. Selected and actually changed positions are recorded separately.
These are finite seeded trials, not a guarantee for every corruption seed.

Important counterexamples are preserved:

- The random-binary family recovered all 64 inputs in every tested condition.
- Random ternary memories with independent zero locations recovered **0/64
  whole patterns even without input noise**, with about **62.94% correct
  symbols**, under the preselected threshold 64. The current association rule
  does not support arbitrary ternary memories reliably. All three paths fail
  in the same way; this is not a geometric decoding failure.
- A separate structured-ternary regression, pattern 18 and noise seed
  `20261222`, produces **12 wrong symbols at 10% noise**. All three paths agree.
  The stability sample therefore has 63/64 exact results across its 32 noisy
  and 32 masked inputs, despite the perfect 10% row in the main seed protocol.

## 2. Memory and execution cost

### Comparable CPU recall

The following warmed medians are from the same Node/V8 process and the same
eight-sweep task, with 17 recall samples. Production factor timing includes
request preparation, validation and packing/decoding. Rendering/GPU work is
absent from this comparison.

| Implementation | Recall median | Model/factor and state array bytes |
|---|---:|---:|
| Dense Int8 | 2.1543 ms | 262,656 B = 256.5 KiB |
| Ordinary factorized | 1.3737 ms | 16,896 B = 16.5 KiB |
| Geometric + factorized | 1.7626 ms | Same 16,896 B, plus geometry/readback arrays |

Geometry adds about **0.389 ms** to total median recall in this run. The
separately measured geometry-only component has a median of **0.366 ms**;
component medians need not sum to the median total. Relative to ordinary
factorization the geometric path is about **28% slower** here.

The dense matrix uses one byte per weight, enough for this exact weight range;
it is not inflated to Float32. A symmetry-packed conventional matrix could
roughly halve its weight storage; that alternative is listed but not timed.
Factor values share information, so this is not a comparison of millions of
independent learned weights against a few KiB of unrestricted capacity.

Training costs are separate: seven-sample warmed medians are **1.0962 ms** for
the factor append operation, **11.9850 ms** to materialize the dense weights,
and an additional **6.9373 ms** for the geometric roundtrip of all 32 factor
rows. Geometry setup is excluded from warmed per-query recall, and disclosed
as a separate allocation/setup cost.

### Actual production UI allocations and process memory

The owned Chrome production-page probe independently measured these live CPU
arrays at N512/P32. They remain the same size in the measured training/recall
checkpoints and through 1,000 moving updates:

| Component | Exact bytes |
|---|---:|
| Retained neural factors and states | 16,896 |
| View's separate model copy | 16,896 |
| Neural render attributes | 15,408 |
| Observer, references, layout and scratch | 63,744 |
| Carrier snapshot | 28,404 |
| **Neural state plus its view** | **141,348 B = 138.0 KiB** |
| Existing legacy data arrays | 44,496 |
| Shared underlying geometry | 56,052 |
| Existing legacy render attributes | 148,092 |
| **Known CPU arrays including those shared/legacy parts** | **389,988 B = 380.8 KiB** |

These are actual typed-array payload counts, not a total browser/driver RAM
measurement. Training/recall also allocate temporary arrays and JS objects;
the detailed record lists enumerated transients separately. The Node geometric
codec experiment has a different, explicitly stated allocation scope and is
not added to the Chrome figures.

The owned browser tree had about **200 MiB unique resident memory (USS)**
before the component/native tests and **247 MiB afterward**, with a sampled
whole-test peak of **321 MiB** during native GPU work. Summed RSS was roughly
624–776 MiB and can count shared pages more than once. This includes browser,
renderer/GPU processes, JIT, modules and other overhead, not just the model.
No GPU VRAM quantity is inferred from process RSS.

A focused fast sampler measured an actual training RSS point of 664,526,848 B
and a recall point of 665,808,896 B. However, only one sample landed in each
14.5/12.7 ms phase. **The OS-memory peaks of those short individual actions
remain unresolved.** Even the fast scan did not justify claiming exact peaks.
Before/after JS heap checkpoints and exact component payloads are available.

### Geometry, rendering and native GPU work

These measurements have different work units/clocks and must not be summed as
one job or compared directly to the Node process above:

| Component | Measured median | Scope |
|---|---:|---|
| CPU neural recall | 0.70 ms | Chrome production reference, eight sweeps |
| Geometry update | 0.40 ms | One 512-node frame, plus carrier positions |
| Coordinate inverse | 0.10 ms | One frame |
| WebGL CPU render submission | Below about 0.1 ms resolution | One frame; not zero work |
| WebGL GPU rendering | 0.03332 ms | Actual hardware timer; p95 2.36533 ms |
| Native neural GPU computation | 25.56 ms | Production sequential first kernel |
| Native unit-vector projection/copy | 3.05 ms | Separate projection phase |
| Native GPU readback | 2.20 ms | Readback phase |
| Independent native CPU audit | 64.34 ms | Full verification, additional cost |

The renderer is an actual production NeuralView/Three.js component at matching
size, with the old Root UI paused. Its 1,000 frames run in a burst, **not as a
display-FPS test**. GPU rendering uses the hardware timer extension. Native
compute used the actual AMD RDNA-2 adapter; no matched dense-GPU baseline was
run, so no dense-versus-factor GPU speedup is claimed. At this small workload
the current sequential GPU path is much slower than CPU recall and auditing
adds further cost. Kernel optimization is a separate future task.

## 3. Training and geometric stability

Both memory families were trained incrementally from one to 32 factors. Model
arrays grew linearly from **1,024 to 16,896 B**. Eight-sweep recall traces for
the stability sample had **zero energy increases and zero nontrivial cycles**;
all reached a fixed point by the second sweep. The ternary counterexample
remained a **wrong fixed point**: stable dynamics do not imply correct recall.

Each family underwent 1,000 moving updates covering 60 simulation seconds,
with **544,768 symbols decoded per family and zero readback errors**. Maximum
radius drift was approximately **2.77e-7**; minimum frame determinant was
**0.999999855**. The Node geometry/reference/observer arrays remained at
**67,304 B**, with the same buffers reused. This lane has no renderer, so its
bytes are not combined with the production UI table.

Stability is partly by construction: the carrier uses analytical rotation
from a base state and known indexed points/reference frames. This does not
test real sensors, physical water, arbitrary positional noise or an autonomous
physical processor. No extra stabilization was introduced to make this probe
pass.

### Separate language-training trajectory

The new geometric character model had validation loss **3.30235 → 2.52055**
after 1,500 SGD updates. A matched growth trial accepted 16 → 32 hidden neurons:
control loss **2.48651**, enlarged candidate **2.48397**. The separate final-test
loss was **2.51144**. These are small next-character experiments, not LLM-level
capability or a language-model advantage over a matched conventional baseline.

Minibatch loss increased in **26/60** sampled transitions; full validation had
one temporary rise. Thus stochastic loss oscillation is present, while the
overall validation trend improved. All inspected parameters/activations stayed
finite, maximum coefficient magnitude was about **2.726**, and activations did
not saturate. Minimum hidden-node separation changed from **0.2358 to 0.05585**
after growth, remaining nonzero.

Model arrays grew **4,364 → 8,588 B**. Enumerated training/growth work arrays
were **49,432 / 98,584 B**, excluding model copies, text datasets, JS/runtime and
view memory. Existing gradient-norm clipping at 5 and parameter clipping at ±16
are explicitly part of the implementation; no ablation without them was run.

## Reproduction and retained evidence

Run from the GG source root with installed tools:

```powershell
.\.venv-windows\Scripts\python.exe -B -m unittest tests.test_game_engine_cloud_memory_benchmark tests.test_game_engine_cloud_stability_probe
.\.venv-windows\Scripts\python.exe -B -c "from tests.test_game_engine_cloud_memory_benchmark import run_memory_benchmark; print(run_memory_benchmark('correctness'))"
.\.venv-windows\Scripts\python.exe -B -c "from tests.test_game_engine_cloud_memory_benchmark import run_memory_benchmark; print(run_memory_benchmark('timing'))"
.\.venv-windows\Scripts\python.exe -B tests/test_game_engine_cloud_runtime_probe.py --hardware
```

Timing should use a quiet owned measurement window. All tests/hardware probes
use bounded, owned scratch with cleanup; no main-app restart was performed.
Three browser profiles reclaimed **43,722,652 B** in this runtime lane. Only
this concise report, compact aggregate JSON and reusable source remain.

## Larger workloads — 2026-12-04 follow-up

The requested scale-up tests separate the existing associative memory from a
new restricted rigid-group operator. They do not enlarge the published recall
result into a million-neuron language-model claim. Aggregate evidence and source
versions are retained in
[existing-memory scaling](geometric-scaling-existing-2026-12-04.json) and
[rigid-group operator scaling](geometric-scaling-rigid-2026-12-04.json).

The current memory was tested at N=128, 256, 512, 1,024 and 2,048, always with
32 stored patterns and eight sweeps. N remains the state-vector length. All
40 quality inputs and 85 timed paired recalls had identical outputs across
dense Int8, ordinary factors and geometry-decoded factors. With seeded 10%
noise, exact recall on eight quality inputs was respectively 0, 5, 8, 8, 8;
this is a small finite quality sample. Warm medians exclude setup/rendering:

| State length | Dense Int8, ms | Ordinary factors, ms | Geometry + factors, ms |
|---|---:|---:|---:|
| 128 | 0.1634 | 0.3555 | 0.4969 |
| 256 | 0.5838 | 0.5858 | 0.8289 |
| 512 | 2.1730 | 1.3189 | 1.8607 |
| 1,024 | 8.8632 | 2.7108 | 3.6049 |
| 2,048 | 37.8308 | 5.9962 | 7.1473 |

Geometry's relative overhead fell from about 40% to 19%; it did not reverse
into a benefit against the same factorization. Geometry-only absolute work
increased with N. Startup cost therefore does not explain away this result.

The separate operator computes every output of y=W x for
W(i,j)=p(i)·p(j), with points moving in nine rigid groups. Group moments reuse
each group's shared transform. Generic factorization, geometric group reuse
and an independently implemented conventional affine-group control use the
same Float64 data and return all N outputs. The largest N=1,048,576 case gave:

| Input workload | Generic factors, ms | Geometric group reuse, ms | Conventional grouped, ms |
|---|---:|---:|---:|
| Fixed x, new moving pose | 9.9063 | 2.5555 | 2.5106 |
| Fresh x, cache rebuilt inside call | 10.3472 | 5.3452 | 4.9536 |

The first row excludes a separately measured 2.2822 ms initial moment build.
Geometric reuse was 3.88× faster than generic factorization on fixed inputs,
and 1.94× with fresh inputs. A conventional implementation given the same
group structure obtained the same benefit. This is evidence for useful shared
geometric/affine structure, without a geometry-exclusive acceleration claim.
With one group per point, reuse ceased to help in the control workload.

The matrix has rank at most three. Its 1,099,511,627,776 derived entries are
correlated values, not independently learned weights. A materialized Float64
matrix would occupy 8 TiB, but was never allocated. One calculated grouped
path's selected payload is 40.001 MiB; the actual multi-path harness enumerated
80.002 MiB, sampled 92.16 MiB process ArrayBuffers and 138.71 MiB RSS.
These are different scopes, not a measured application or GPU-memory peak.

All outputs were compared using tolerances fixed before timing. Maximum
large-case absolute disagreement was 2.30e-10. A small literal dense oracle
also checked 43,008 scalars. Pose generation is common and outside operator
timing; applying the pose and fresh-input cache rebuild are included where
specified. The first N=1,024 row still showed JIT tiering despite warmup;
its later group-count controls are warmer. No timing was rerun to conceal
that limitation. Rigid grouping is a restriction: arbitrary independent point
motion in the application would invalidate these caches and require rebuilding.

Reproduce the two separately bounded reports with installed Node and Python:

```powershell
.\.venv-windows\Scripts\python.exe -B -c "from tests.test_game_engine_cloud_memory_benchmark import write_scaling_report; print(write_scaling_report())"
.\.venv-windows\Scripts\python.exe -B -c "from tests.test_game_engine_cloud_rigid_operator import write_rigid_report; print(write_rigid_report())"
```

Six affected memory-scaling tests and four rigid-operator tests passed. Only
the small aggregate reports and reusable sources are retained; large arrays
remained in RAM, owned scratch was cleaned, and no main-app restart occurred.

## Continuous Swedish exercise learning — delivery follow-up

The language workbench now supports explicitly started continuous CPU training
and validation-selected growth, with compact verified native checkpoints.
[The service evidence](geometric-language-service-2026-12-04.json) records the
source versions, reproduction command, scope and remaining limitations.

In the real Qt page, four attempted passes of 100 updates per control/candidate
retained two improvements: **16 → 48 hidden neurons**, validation loss
**3.76300 → 2.97960**, and separate final-test loss **3.76242 → 2.98087**.
Two later attempts on the next Swedish curriculum stage gave no useful
validation gain, so the service stopped. Those attempts are not counted as
new learned information. Latest retained arrays were **15,948 B**, with an
actual native checkpoint file of **16,964 B**. Enumerated work arrays were
**303,512 B**, excluding model copies, datasets and view/runtime overhead.

The probe completed in about 4.69 seconds, with 2.09 seconds reported active
CPU work; it is not a GPU or energy measurement. Pause completed one admitted
pass. Destroying/recreating the actual page and loading its binary checkpoint
restored parameters, RNG and steps exactly; hiding during another pass discarded
the unfinished candidate and restored the retained observed geometry.

All 64 affected learner/workbench/codec/native-store/view unit checks passed,
followed by 22 workbench checks after the final small UI/state reset changes.
All 17 real Qt UI scenarios passed. The wider H1,024/K8/V64 shape round-tripped
exactly in JS/native storage at 553,248 array bytes, below the 1 MiB file limit;
this bounds admission/storage, without showing useful learning at that size.

Default service budget is 60 seconds, maximum 600, with 64 passes and eight
checkpoint files per run. Existing models continue without reset. An explicit
Swedish exercise-network button initializes the three-stage original corpus.
An already admitted native write may finish after cancellation; its late reply
cannot commit a model and no uncertain write is automatically retried.

Language prediction currently samples its geometry at epoch zero. A learned
predictor of the engine's own evolving geometric state remains a future
experiment; neither the smooth view nor the continuous training loop proves
that capability. The separate DYNAMIK execution path already computes coupled
rotor transitions, but is not yet a learned language-motion architecture.
