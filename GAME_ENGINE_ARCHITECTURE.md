# GG GAME ENGINE · shared geometric model and computation

## Whole-job profiling and fewer coordinate transfers — patch 120

The full Workbench clock still covers preparation, overlapping training/growth
and scoring branches, strict selection, native checkpoint ACK/publication and
cleanup. The same complete examples, numerical order and admission gates are
used. Scratch registers of32/64-bit types now begin on whole packed cells;
at most two padding bytes are charged to the existing arena and scope. Only
physically adjacent pages coalesce inside the existing8KiB logical chunk.
Every crossed write page remains borrowed and Paged's128-cell cancellation
fences remain. Original/weight pages and noncontiguous gaps stay protected.

A verified write records each committed cell span before another callback or
yield. Reuse requires a fresh complete pose/page/cell witness immediately before
the independent operand copy. Changed cells, odd starts and entries outside the
existing cache caps use fresh decoding. Only exact factory-created weight-reader
closures omit a redundant numeric scan; custom/bound/Proxy readers retain it.
The trusted closure is called directly, including when its `.bind` is replaced.
An invariant group count is hoisted without changing division/summation order.

Warm alternating whole-Core trials on the same13,872-parameter frozen model
gave median694.1→527.3ms; all14 jobs including warmups had exact whole models
and metrics,24 training rows,12 held-out rows and438 phases. Physical reads
fell85.5%, with the same1,015,808B register peak. Paired native AMD Qt windows
show lower median whole jobs but still2–2.6s tails. The opt-in real Qt-worker
trace found113.6ms cooperative waiting in a1,400.7ms median training job;
background postTask waiting was29.3ms and overlaps that figure. Remaining
work is mainly in the kernel/coordinate boundaries, not an idle scheduler.
261 functional cases pass. This does not claim6–15ms jobs or60Hz.

Profiling and119-reference modules exist only in bounded owned test scratch.
Private scalar traces are intercepted before the production protocol client,
including late arrivals. V8 samples stay in RAM; only curated aggregates leave
the harness. Reference and candidate must use the same renderer and workload;
Node and Qt, cold and warm runs, and overlapping stage times remain distinct.

## Bounded temporary workspaces and transfer cost — patch 119

118's broader domain-balanced learner is retained, including all training
rows, strict per-area checks and matched growth. Temporary geometric registers
now have opaque LIFO scopes. The mean and domain vectors live outside each row
scope; the derivative tape/current gradient retires after accumulation. Scoring
also scopes each forward. Rewinding reuses borrowed high-water pages until close,
keeps original/weight pages and witness checks intact, rejects retired arrays
and delayed generators, and unwinds on cancellation. It changes memory lifetime,
not the mathematical update or the definition of a completed pass.

Register I/O uses 8 KiB logical spans with Paged's inner cancellation fences;
unchanged-value comparison keeps its original 2 KiB cadence. The controller
starts with measured direct trials, caps simultaneous gradient leaves at two
and bounds their estimated copying cost to 4 MiB. Broad batches over this bound
still execute their complete domain-balanced update directly in a worker. Slow
probes are not immediately repeated. Timing records no longer retain gradients;
one-shot admitted receipts hand over their already independent private copy.

On the frozen actual 13,872-parameter head, both the ordinary update and an
FFN growth candidate were byte-exact against unscoped Core models/metrics.
Peak register pages were 1,024,000 versus 4,894,720 bytes. Final Qt/native windows
show substantially lower reported worker-array peaks and smoother fresh frames,
but still contain long complete jobs; this is not a 60 Hz or millisecond-pass
claim. A private source-admission cache and a higher-priority scheduler trial
were tested and removed when whole-job/tail results did not justify retention.

## Escaping repeated rejected AI trials — patch 118

The causal Workbench advances its dataset round once per pass. Adding the
completed-trial counter previously produced rounds 1,3,5,...: only 21 of the
42 authored training rows in each area could be reached. Prefetch now advances
by one and binds context, replay revision and examples per area to its plan.

After four rejected narrow attempts, the same learner tries four training
examples per area and a training-only minimum-norm convex combination of the
domain-mean gradients. The existing causal kernel performs this bounded search
with at most 2,048 Frank-Wolfe iterations on a matrix of at most seven domains.
Domain vectors, Gram matrix, coefficients and final update are stored/read in
the geometric register bridge; their observed values actually drive the update.
There is no persistent optimizer mirror or new model/checkpoint schema. Ordinary
batch APIs keep the original mean strategy unless the new option is requested.

Balanced rates get nine different rejected batches before advancing, preventing
the former per-pass row/rate lockstep from starving promising combinations.
A retained update resets that retry count. Direct reduction and ordered worker
shards use identical per-area means and balancing arithmetic. Larger candidates
and controls receive the same rows, rate and strategy. Held-out data never
enters the optimizer: the existing strict per-current-area gate, historical
anchors, training-gain test and single acknowledged checkpoint remain decisive.

The optional plan checks its domain-vector budget before use. If a privately
owned balanced trial hits a register capacity limit, all its branches settle,
the admitted head remains unchanged and that shape resumes the smaller ordinary
plan. Cancellation and unrelated errors remain errors. Main and worker renderer
validators explicitly admit DOMAIN/BALANCE and continue rejecting unknown or
unverified events. The panel reports the last actual rejection cause and areas.

A read-only copy of the user's 13,008-parameter checkpoint completed 24 real
Workbench trials in 18.56 s, retaining three updates: held-out macro loss
4.4011139 → 4.0834214, with all six domains improving. Five growth comparisons
retained no larger model; parameter count stayed 13,008. This bounded RAM-store
experiment demonstrates resumed learning, not broad knowledge or a faster-job
claim. Exact codec reload passed. Reproduce with the opt-in
`frozen_checkpoint_learning_probe` in the existing causal growth test module.

## Selected answer outputs and unchanged quantized trials — patch 117

Knowledge scoring still evaluates the entire causal prefix through every
attention/FFN block and observes the full final hidden state at OUTPUT enter.
It now projects final RMS/embedding logits only for the target answer rows.
Those row-local operations have the same arithmetic order as the corresponding
full-forward rows. Compact logits are stored and observed in the real geometric
registers before scoring, with UTF-8 byte ranges and the existing tie rule.
All questions, targets, per-area gates and held-out examples remain the same.
Ordinary full forward, generation and all-position training retain their path.

Masked-answer training also projects only selected head rows and stores compact
OUTPUT logits and LOSS derivatives. It keeps the full final RMS/cache and
full RMS backward: selected head derivatives are scattered into the same full
positive-zero buffer before the existing reverse pass. That retains exact
prefix signed-zero behaviour, every attention/FFN gradient and the order of
selected contributions to tied embedding weights. Prefix and future answer
context remain present; only output terms with provably zero supervision are
omitted. Full masks keep the original arrays and path. The frozen previous
derivative implementation is an independent bit-exact test oracle, including
middle/end masks, UTF-8 groups, negative norms and both factor halves.

If the updated Int16 vector exactly equals the initially observed coefficient
vector, the just-computed training metrics are still exact for those same
training rows. The core reuses them with independent public group records.
It still performs the geometric coefficient write/verification and independently
evaluates held-out validation. Skipped train-after phases add no transitions or
display events. A genuinely changed vector still receives a fresh train-after
score. Bounded comparison checks preserve cancellation and budget handling;
the same worker admission and checkpoint ACK govern any retained model.

Bulk coordinate stores no longer encode canonical zero into a new private
page's span immediately before replacing it with already verified proposals.
Untouched cells and padding still receive canonical zero; the checked proposals
fill the skipped span before the existing identity fence publishes that page.
Proposal observation, margins, callback/cancellation order and atomic rollback
remain intact. This removes duplicate projection, never actual coordinate
storage or subsequent decoding. Other scalar/load paths retain full zero init.

The actual dedicated causal-worker realm uses owned MessageChannel turns and
periodically a background scheduler task (or native yield fallback), avoiding
the display-timer clamp inside nested Core/kernel operations. Different task
sources still admit geometry ACKs and ordinary messages. Missing capabilities,
Main and other worker roles retain their original fairness escape. A pure
channel experiment was rejected because it reduced live ACK cadence. Main
cancellation still terminates the worker independently of its message turns.

Verification covers 330 unique affected functional cases across the full and
focused runs. The final paired Qt/native copy windows measured 597.2 ms whole-
pass median for the retired Core/Kernel waits/full heads/recompute reference
and 492.0 ms for the new two-lane path (about17.6% shorter); adaptive up-to-nine
measured537.6 ms. Both retain current Paged foundation/clone helpers, so this
is not a whole old116 build comparison. The first Blob reference failed boot
and was rejected; bounded owned file-origin fixtures verified actual ready and
terminal delivery. Exact native reload and pause pass. No new candidate was
retained, rendered fresh-state rates remained below60Hz, and6–15ms whole passes
remain unachieved. Details, reproduction and failed/diagnostic scopes are in
the canonical Aquarius audit. Main and its checkpoint were not modified by the
experiments; the next loaded marker still needs ordinary restart observation.

## Bounded parallel derivatives and measured scheduling — patch 116

The same causal trial can distribute independent example gradients over up to
nine lazy worker lanes, bounded by reported logical threads minus two for the
UI. The initial lane fill has 7 ms offsets; ready lanes replenish immediately.
Results are never delayed or replayed to manufacture a cadence. A single
ordered reducer preserves equal-domain weighting, the exact floating-point
accumulation order, one global clip and one quantized update. Both derivative
loss and answer-score loss are transported because their rounding differs.
Dense and factored models retain their serial numerical result.

Every leaf reads the exact same private source head and owns its register
arena. Main consumes a private, single-use source/result witness before the
gradient enters reduction. Full wire capacity is checked before fan-out:
4 MiB per gradient, 16 MiB combined gradients, and the complete 16 MiB packet
limit including the source and metadata. Oversized work uses the existing
whole-train path. Cancellation drains real jobs and initial-delay timers;
generation ownership prevents old cleanup from affecting a later run.
Candidate selection, each current knowledge-area guard, full parent admission
and the canonical checkpoint ACK still govern the sole retained model.

An exact private-head/revision/context/held-out-row cache eliminates unchanged
source scoring. A hit contributes zero new transitions or scoring work. A
selected after-score seeds this cache only after acknowledged adoption. One
bounded next-round dataset can be prepared during workers; round, session and
context must still match when consumed. Commands, pause and changed material
cancel or invalidate preparation through the existing machine lifetime.

More lanes are not automatically faster. The controller measures actual
ordinary control trials through transport and admission, compares normalized
byte-sequence work, and chooses the faster whole-train or derivative path.
Growth trials do not train this timing policy. Two samples per route establish
the choice, shape changes reset it, and every twelfth eligible trial rechecks
the alternative. These are normal guarded learning trials, not additional
probe updates. The pool capacity is an upper bound, not a physical-core claim.

Register comparisons use exact word spans plus odd-byte tails, with unchanged
chunk/cancellation boundaries. Peak committed scratch pages use Paged's actual
allocation receipts instead of rescanning all pages for each store. Cache hits
still inspect every current coordinate cell and page identity. A model without
intervening guest/archive admission also avoids one preliminary tensor copy;
the existing observer captures owned pages before the next callback. Models
with an archive retain their required earlier capture.

Whole JOBBTID includes dataset, workers, after-probes, admission, save ACK and
cleanup. The bounded Qt probe separately reports gradient-terminal ingress,
whole passes, lane overlap, cache/prefetch counters and dropped samples. A
gradient receipt is not an SGD update or a completed learning pass. Nine
400 ms whole jobs can at best sustain about one result per 44 ms, so a 7 ms
initial offset is not a promise of sustained 7 ms whole passes. Current
execution/address/memory bounds remain in force; virtual capacity creates no
unmeasured compute throughput.

Verification: 284 affected functional cases and three patch/title cases PASS.
Real native-worker tests retain exact dense/factored numerical results and one
checkpoint, including paused and genuinely late leaves. Four isolated Qt/native
copy probes verified pause and exact words/files/tensor/language reload. In the
final paired 18 s windows, two lanes completed 31 passes at 585.6 ms median;
adaptive up-to-nine completed 28 at 625.5 ms median and selected direct. Neither
retained a new candidate. Source-score reuse and dataset preparation worked,
but no end-to-end speedup or millisecond whole-pass target was demonstrated.
Detailed source, limits and reproduction are in the canonical Aquarius audit.
Fresh import loads disk marker 116; Main was not restarted by this task, so
the loaded marker still needs ordinary restart observation.

## Directly trained AI projection factors — patch 115

The causal decoder now accepts optional `factorRank`. Its attention q/k/v/o and
SwiGLU gate/up/down projections directly compute L(R^T x); backward propagation
computes gradients for both L and R, without constructing a dense generated W.
Embeddings and normalization remain in their existing dense coefficient spans.
Factors are observed from the same authoritative coordinate bank and consumed
by the same register-bound instructions, workers and shared checkpoint.

Global factorRank is bounded by width, and each projection uses
min(factorRank, rows, columns). Legacy configurations without the field retain
their exact old shape and numerical path. Stored trainable coefficients and
dense-equivalent counts are distinct. The 4M-square tensor descriptor is still
reserved address capacity, not 17.592T active or independently trained weights.
The 2M execution bound and existing memory/work caps remain in place.

Normal learning startup can exactly convert an existing dense decoder using
identity-side factors at factorRank=width. Tall and wide projections choose the
appropriate identity side, retaining all initial logits and learned state.
The 16-wide, two-block, FFN33 fixture changes from 9,424 dense coefficients to
13,008 stored trainable coefficients: 8,800 projection-factor values plus 4,208
embedding/normalization values. Its initial function remains the same; storage
conversion is not credited as training or new knowledge. Already active factor
models are not reinitialized. Lower-rank lossy conversion is refused.

Activation captures owned input, preflights execution/address capacity, freshly
checks every newly claimed tail halfword, independently admits the result, and
requires the existing native canonical ACK before adoption. Occupied or too
small coefficient views keep their valid dense learner; other faults do not
silently fall back. Seed, RNG, AI steps, anchors, primary state, guest/files and
material remain intact. JS/native codecs preserve the optional field, while
worker preflight, growth receipts and protected scratch bands use actual stored
factor counts. No additional mode, model store or retained weight mirror exists.

Factor SGD changes the optimization geometry even when initial logits match.
An unchanged 32-trial quality test exposed a language regression despite a
better macro score. Factor candidates must now avoid regression in every
current knowledge area (within 1e-10), alongside the existing training/macro
improvement and historical-anchor checks. Historical anchors retain their
explicit allowance, so earlier valid checkpoints are not frozen at impossible
componentwise bests. Control, growth selection and reported rejection use the
same rule. The same six datasets and quality assertions remain unchanged.
With this protection the tiny 32-trial fixture improves all six validation
areas, retaining one update; attempted work is not reported as retained learning.

Final verification covers 612 functional PASS and two explicit optional SKIP
across the broad run and corrected affected runs. The final affected 101-case
suite passed in 144.800 s; six changed JS modules and native Python syntax pass.
Independent read reviews found no remaining blocker. Test fixture seeds for
positive growth/ACK cases explicitly satisfy the stronger real domain guard;
metrics, datasets, trial counts and quality thresholds were not weakened.

A read-only current-checkpoint copy ran in real Qt/ANGLE for 12.0498 s with no
competing owned test. It converted 9,424 dense values into 13,008 trainables at
factorRank 16, retaining the original 289 AI steps. Its tensor had eight pages /
32 KiB and its checkpoint was 332,715 B. All primary words, files, tensor cells
and language metadata round-tripped exactly. Sixteen complete jobs recorded a
709.9 ms median and 980.6 ms p95; 20 actual update attempts qualified no retained
candidate in that window. All measured jobs skipped saving, so the 0 ms save
median is not a storage-speed result. Rendering was 35.85 draws/s and 32.20
fresh states/s. Main continued running; the starting checkpoint had advanced
since patch 113's probe. This is neither a matched speedup comparison nor live
Main telemetry. No 6–15 ms, GPU AI acceleration or GPT-like knowledge is shown.
Full-rank conversion preserves knowledge at extra current work/storage cost;
lower-rank models can reduce projection work but cannot replace this trained
head lossily without an independent quality decision. Owned scratch was cleaned.
Three final patch/title metadata cases PASS, and a fresh separate import reads
disk marker 115. Main was not restarted; loaded 115 remains to be observed after
normal restart. The catalog is refreshed after the canonical final note.

## Cloud-coloured work glow — patch 114

Verified register samples now use their admitted `clouds` IDs for the same
palette as the retained clouds. Their existing PointsMaterial draws a radial
halo and a bright centre in one pass. Primary points are smaller, softly round
and consistently dimmer, rather than changing opacity at each work boundary.
Held observations dim; cleared/cancelled/adopted work disappears as before.
No new scene points, compute cells, geometry motion, textures, animation clocks
or postprocessing passes are introduced. The bounded sample colour attribute
is included by the existing render-byte accounting.

The coloured primary points and the temporary tensor-register cells are
different logical address sets. Primary scene coordinates can remain fixed
while causal training updates tensor coefficients and borrowed register pages.
Wire circles are bounds guides. Arbitrarily overwriting primary points would
corrupt retained model/control data; unified address reuse needs an explicit
mapping and is not implemented by this visual change.

Seven affected register/held-preview/checkpoint-bridge checks PASS, plus syntax
and a separate six-second real Qt/ANGLE draw/native-roundtrip fixture. The
active canvas was visually inspected in owned scratch; both capture versions
and their native stores were cleaned. Main and its checkpoint were not changed
by the probes. No training-latency improvement is claimed for the glow.
Three final patch/title checks also PASS; a fresh separate import reads disk
marker 114. Loaded 114 remains to be observed after normal Main restart.

Capacity audit: the causal decoder still reads a flat coefficient span from
factor storage. It does not execute the full 4M-square `L(R^T x)` operator;
the migration's sparse right identity leaves almost all generated columns zero.
The next substantive AI change is factorized forward/backward operators in
the existing decoder, not a larger parameter counter. At maximum square extent
and rank 2, full factors contain 16,777,216 signed16 slots / 32 MiB, plus vectors,
gradients and execution state. The 17.592T extent is not that many independent
trained parameters; dense independent signed16 storage alone would be 32 TiB.

## Measured whole passes and compact generated matrices — patch 113

The user's running patch 112 model has 9,424 active decoder parameters, two
16-wide blocks, FFN 33/context 32, with 5,184 primary points and 14 retained
file pages. The earlier 95 ms result used a smaller 6,736-parameter one-block
Node Core fixture and is not an estimate of this Main workload. A readable
live observation confirmed patch 112 and 535.40 ms JOBBTID. The running Main
was not restarted or instrumented internally.

Causal JOBBTID now records one completed PASS/RETAINED only after the entire
trial returns, including source preparation, overlapping workers, independent
parent admission/selection, any checkpoint ACK/publication and cleanup. It no
longer records before saving. Failed/cancelled/BUDGET trials are not completed
samples. Flat copied currentLanguageTimings/lastLanguageTimings report sequential
stages and per-role roundtrip/worker elapsed separately. Overlap is not additive;
worker elapsed includes cooperative waits and is not physical CPU utilization.

The actual retained file pages caused repeated full Float32 world decoding.
Value-only legacy reads can now reuse the existing conservative all-canonical-cell
pose proof separately for each used cloud, after checking CURRENT positions are
exact 11/11/10 cell centres. Noncanonical or unsafe cells retain the complete
observer, and APIs reporting actual margins/world points keep that full path.
Proofs contain no decoded values, are private to the immutable owned pose and
are bounded to nine clouds. Ownership, mutation and cancellation guards remain.

The stored model remains in its one fixed tensor cloud. Only initially absent
scratch pages outside the full weight-page band route to pageIndex%9 during
causal work. Original pages and the weight band keep fixedCloud. RegisterBridge
opts into this operation-local Paged handle; direct callers keep the old default.
The same owned handle freshly reads, writes and samples actual carrier poses.
Client verifies the exact route and excludes original/current-or-grown weight
pages. Working cells therefore participate across all nine clouds and disappear
before admission/checkpointing. No decorative relocation, new memory bank or
extra storage format is used. Routing is not itself a speed/capacity claim.

The existing factorized descriptor now allows 4,194,304 × 4,194,304, or
17,592,186,044,416 generated entries, under unchanged rank 512 / 512 MiB
factor-address and tile/work bounds. At rank 2 there are 16,777,216 independent
factor slots and 33,554,432 logical factor bytes. These counts describe capacity,
not independently trained values.

upgradeCausalTensorAsync can repackage a decoder-owned dense bank into this
structure in the same cloud. Full input admission and a fresh scan reject ANY
nonzero allocated halfword outside the current decoder span. Exact coefficients
move to 64*rank; a sparse right identity basis exposes them in generated tiles.
Primary/oldMLP/guest/files, seed/RNG, anchors, configuration and counters remain.
The Workbench uses the existing canonical ACK before adoption, at new decoder
enable or the next normal learning start. Occupied general-matrix data leaves
the dense bank intact; already factorized/bound models are not silently replaced.
No training step is credited for storage conversion. The active decoder still
has its existing parameters and unchanged 2M execution bound.

An isolated 12 s Qt run from a read-only checkpoint copy, after all changes and
automatic conversion, completed 35 timed passes: whole-pass median 311.2 ms,
p95 565.1 ms, maximum 702.6 ms. Controller source/control roundtrip medians were
82.9/306.5 ms; control worker elapsed 276.4 ms. One accepted checkpoint took
324.6 ms including packing/ACK/publication (native start→ACK 268.2 ms). These
are overlapping/different scopes. Rendering used reported AMD ANGLE/D3D11 and
measured 40.43 draws/s, 36.27 fresh states/s. Main continued running during the
experiment; this is not its measured latency or isolated-hardware performance.

The converted fixture retained 9,424 active parameters, one tensor cloud, six
allocated tensor pages / 24,576 B and a 324,498 B checkpoint. Exact primary words,
files, tensor cells and language metadata round-tripped. A preceding dense-bank
run measured 323.6 ms median full passes; the difference is not a demonstrated
conversion speedup. Whole-pass 6–15 ms and GPT-like general ability remain unmet.

The final affected suite selected 594 functional cases: 592 PASS, two explicit
SKIP in 213.740 s. Skips are the optional pinned original-C renderer SDK/header
audit and Windows' unavailable owned symlink fixture. Seven changed JavaScript
modules passed syntax checks. The separate Qt fixture passed with exact native
roundtrip and cleaned its owned 324,498 B scratch. Its source checkpoint was read
only; no raw model, video, profile or stdout archive is retained. The canonical
report records commands, source scope, corrected failures and limitations.
Three final patch/title metadata tests also passed; a fresh separate process
read disk marker 113. Main was not restarted. Its loaded marker remains frozen
until normal restart, when the same checkpoint can upgrade without resetting
learned weights or counters. The file catalog is refreshed after the final note.

## Lower per-trial coordinate and dataset overhead — patch 112

The requested6–15ms whole-trial target remains a target. The user's111 Main
observation was600–1500ms. A tiny6736-parameter Node Core trial with all six
training rows and held-out-after scoring took about178ms median with200µs
Inspector sampling. Coordinate range reads/writes, redundant weight conversion
and reverse-only state stored during scoring were measurable costs.

Paged ranges now walk page spans and select the existing conservative packed
pose certificate once per synchronous call. They still decode CURRENT cells.
Certified proposals calculate immutable address salts once for packing and an
explicit inverse check. Uncertified poses keep the full observer. Writes retain
input capture, cancellation callbacks every128 global words, a final callback,
touched-page identity checks and one callback-free typed-span commit. Publication
merges staged pages in order and updates only their private identity entries;
an unrelated stale replacement cannot become trusted through later publication.
The proof, margins,4096-word range bound and cell format are unchanged.

Decoder scoring emits the same ATTENTION/FFN/OUTPUT phase boundaries and reads
the required h1/next/logits from geometry. It no longer stores unused reverse
tapes n1/att/n2/gate/up/product/final. Training keeps that entire tape and the
same backward dependencies. Typed coefficient ownership uses indexed copies,
and Core coefficient I/O uses bounded aligned32-bit ranges instead of per-halfword
address arrays and Maps. Odd boundary words preserve their freshly observed
neighbour without an intervening callback; faults affect only the private trial.

One private frozen authored-row cache avoids rebuilding invariant teacher splits
each pass. Context replacement bounds it to one completed entry. Round selection,
counts, replay, leakage protection, cancellation and returned ownership remain
per-call; user material and in-flight promises are never cached. Growth receipt
counts use already admitted configuration/presentation metadata rather than
another full coordinate decode. No numerical outcome or acceptance gate is cached.

An independent review found no blocker. Exact tests reconstruct the previous
full-tape scoring observer in RAM and compare real-coordinate logits, phases,
training updates and cleanup; odd coefficient starts at1/1023/2047 halfwords
preserve neighbours through training and growth. Paged tests compare literal
Float32 observation, all formats, unaligned page starts, cancellation at the
terminal fence and stale page identities. Authored-data tests retain exact
split/round/context/replay results and ownership.

On the tiny Node Core fixture, five sequential-source observations decreased
291.64/178.33/168.82/176.02/184.47ms to185.05/96.05/92.01/94.26/94.87ms
(median178.33→94.87ms). A12-trial two-worker RAM Workbench with geometry hooks
completed in1954.83ms,13 attempted updates and unchanged retained counter124.
Recorded compute spans ranged76.60–443.16ms including cold startup. These are
distinct scopes, not6–15ms whole-pass acceptance, a Main measurement or a claim
of free virtual processing. The canonical report records reproduction/limits.
Final functional selection:428 unique PASS in199.545s, no skips. All six changed
JavaScript modules pass syntax checks. The user model and running Main were
untouched; ordinary restart is needed to load112, after which live latency
still needs observation.

## Concurrent causal work in the same machine — patch 111

110's own decoder still executed its causal trials on the presentation thread;
the existing numerical-worker path served the older learner. The same worker
client/module now supports explicit causal score, train, grow/train and text
generation roles. Workbench leases at most two physical module workers, bounded
by reported hardware concurrency while leaving room for presentation. Each
worker handles one job; no nested pool or new model/UI mode is introduced.

Held-out source evaluation overlaps control training from the same frozen
source. When growth is due, the freed score lane can grow/train the equally
trained candidate while control finishes. Main deterministically joins results,
keeps all six area guards and remains the only checkpoint writer/adopter after
save ACK. Ordinary per-example gradients inside each trial remain sequential;
this is explicit branch parallelism, not multiplied optimizer-step accounting.

The protocol preflights existing transport bounds before cloning. Unsupported
transport can use the fully validated inline path only before dispatch; a
started worker failure never replays automatically. Parent admission validates
the complete candidate and then binds every unrelated field and coordinate
word to the source. Only requested decoder growth and its active coefficient
span may differ. Pauses and live commands cancel both leases; stale results
cannot save/adopt. Workers stay warm between trials and release on cancellation,
machine completion or bounded idle timeout. Text queries reuse the same pool.

One geometry preview may be posted and one latest preview pending per worker;
terminal results do not wait for display credit. A shared presentation gate
bounds the combined previews to the requested display rate. These are actual
observed coordinate samples; the protocol does not animate invented computation.

Actual causal worker realms fully validate and return their private final
snapshot without a redundant final clone. Other realms retain cooperative
cloning; parent independent admission and source-delta checks remain. The
coordinate-witness cache is capped at1MiB per register frame, under the existing
16MiB workspace limit. Small/full32-row probes distinguish the reduced cache
workspace from noisy or sometimes slower timings. No constant RAM claim follows.

RAM labels include known parent requests/candidates and worker-reported source,
candidate and latest register/cache buffers exactly once. They exclude hidden
Core copies, numerical operands, JS/runtime and delayed GC; this is selected
typed-buffer accounting, not whole-process heap telemetry. The readout also
shows actual active worker leases. It does not smooth the numeric RAM value.

Bounded Node/RAM comparisons established two distinct overlapping threads and
exact inline/parallel model, session and grouped metrics. A matched12-trial pair
after the clone reduction measured4390.4ms inline versus4071.7ms parallel;
2ms heartbeat maximum gap28.28→19.38ms. An earlier pair was slower in parallel.
Thus response/real concurrency are demonstrated, a major general throughput
gain and hundreds/thousands of updates/s are not. These are not Main/Qt, real
disk or GPU measurements. The canonical report records reproduction and limits.
Final functional selection:404 unique PASS in195.912s, no skips; five changed
JavaScript modules pass syntax checks. No Main restart or user-state write was
performed. Ordinary restart is required to load111; live Main timing is pending.

## Faster geometric register execution — patch 110

109 added genuine coordinate register dependencies but made every typed value
pass through scalar proposal observation, repeated ownership checks and small
temporary address/value arrays. A standard six-domain trial also ran42 forward
evaluations plus6 backwards. The user's approximately0.1 attempted AI-step/s
was a throughput regression, not evidence that more simulated motion was needed.

The existing Paged memory now has bounded aligned `read32Range`/`write32Range`
operations (at most4096 words). Writes capture operands before callbacks,
verify proposals, recheck touched page/pose/handle ownership, then commit with
no intervening callback/yield. Existing page buffers retain their identity;
failed proposals publish no partial store. Register chunks use at most512
words, split noncontiguous pages, copy exact IEEE bytes on little-endian hosts
and retain a tested portable fallback. Odd edge halfwords preserve the fresh
neighbouring register in one bounded interval. Register authority and the
atomic coordinate-witness cache from109 remain; this is not CPU-only fallback.

For packed canonical11/11/10 cell centers, a prepared fixed pose can compile
a conservative all-cell proof. Outward binary64 intervals bound the actual
stored inverse/frame residual H*F-I, forward/Float32 rounding, subtraction,
inverse dot products and the existing noise/margin formula. The lower cell-edge
distance must exceed the upper requested margin cost on every axis. Only then
can decoding unsalt the CURRENT packed coordinates without repeating the same
world/inverse arithmetic at every address. Uncertified poses, noise or margin
requests use the full scalar observer. The proof holds no decoded values and
never follows a mutable caller pose; existing source-pose guards remain.
Visual samples still use actual Float32 world positions. Compilation proves
the existing rule for these cells; it does not invent memory or processor work.

The gradient forward now also reports its already observed answer metrics.
It preserves the independent score's token-sum/group-average order and exact
argmax ties while leaving gradient/loss arithmetic unchanged. This removes six
duplicate training-before forwards. Training-after and held-out-after remain
separate datasets but execute inside the same candidate owner before final
full admission, saving one clone/weight read per candidate. Normal trials now
use36 forwards +6 backwards, four register frames and three full admissions;
growth comparisons retain equally trained control/candidate and all area guards.
Save ACK, checkpoints, data splits, counters, live commands and START/PAUSE
retain their meanings. No new UI mode, model or persistent weight copy exists.

The canonical report records bounded timing, exact correctness tests and
independent proof review. Source109 timings are historical measured evidence;
no retained old-source tree is asserted. Node/RAM throughput is distinct from
Main, real disk, GPU or broad model capacity. Hundreds/thousands of balanced
AI updates per second have not been established.

Final functional verification110:337 unique PASS in203.158s, no skips, across
the affected numerical/kernel/growth/knowledge/register/pose-proof/view/Core/
Workbench/tensor/factor/codec and small RV32IM-guest cases. The unchanged32-
trial six-area quality regression passes. Three historical Core timing
benchmarks are outside the selection. In the same tiny seed42 Node Core
fixture with1ms Inspector instrumentation, median training-call time decreased
1824.9768→146.0618ms (~12.5×); an entire four-pass Node/RAM Workbench measured
2.28294 attempted updates/s including validation and codec/ACK. Neither number
measures Main, physical disk or GPU. Hundreds of updates/s remain unproved.

## Coordinate work registers for the shared decoder — patch 109

The108 decoder stored its retained weights in geometric cells, but executed
forward/backward phases in ordinary CPU arrays. The legacy nine-cloud scene
was not its computational state and it published no decoder geometry frames.
A frozen scene was therefore a real integration gap. Rotation did not execute
the transformer, and this update makes no such claim.

`RelationCloudGeometricRegisters.js` borrows initially absent, non-weight pages
from the same owned `tensor.memory`. Typed operands are encoded exactly into
coordinate cells, including Float64 bit patterns. INPUT/supervision enters the
bank, and embedding, attention, FFN, output, loss, backward gradients, batch
accumulation and the quantized update have explicit state boundaries. Each
next instruction consumes the observed register values and current weights.
BACKWARD is still one coarse CPU instruction internally. Matrix products,
normalization and transition rules still cost physical CPU work. This is a
software geometric-state machine, not autonomous or free physical computation.

One exclusive prepared pose/handle owns a register frame. It closes before
weight commit, model admission or serialization, and on fault/cancel/budget.
Only borrowed pages are removed; existing weights, primary coordinates,
unrelated tensor pages, material and guest/file state remain authoritative.
No workspace registers or execution cache become a new checkpoint field.
The temporary pages and private observation cache share a16MiB per-frame
typed-buffer cap; CPU operands, metadata and runtime cost additional RAM.
The existing2M parameter execution ceiling is only an upper admission bound;
workspace and elapsed-time limits can reject a smaller configuration too.

The cache retains a private observation plus an exact witness of every packed
coordinate cell and page identity. A reuse checks every current cell; any
change runs the normal geometric decoder again. It cannot trust a caller's
decoded array or survive frame close. Each cache entry is at most256KiB; its
final witness check and operand copy have no callbacks/yields between them.
Larger operands use ordinary fresh, chunked decoder reads. It is a physical CPU cache,
not extra information compressed into an unlimited virtual address space.

The existing point overlay renders up to256 freshly observed register cells
at their actual world coordinates. It does not rotate the carrier clouds or
magnify displacements to impersonate calculation. Samples identify their
addresses/clouds and are bounded by the requested display rate; missed phases
are not replayed. They are labelled CPU work trials, cleared on pause, cancel,
adoption, view changes and completion. A changing sampled point set is not a
particle trajectory. One active tensor cloud need not move all nine carriers.
Training, validation and text generation use this path without another mode,
model or start control. Geometry transition counts are coarse phases, not CPU
instructions, optimizer steps, clock frequency or a capacity multiplier.

RAM labels include the latest observed work-page/cache sizes and the view
sample, with the remaining exclusions stated. No throughput gain is claimed:
coordinate projection/observation itself has a physical cost. Tests distinguish
numerical equivalence from coordinate-causality: changing a saved geometric
operand must alter a subsequent result while its old CPU copy stays unchanged.
Main/GPU motion has not been observed for109. The in-app capture timed out;
a bounded full-screen fallback was covered by another application. Eyes code
was not changed. The canonical research record contains bounded test evidence.

Verification109:218 unique functional PASS across the affected runs;45 targeted
cases passed after the final atomic-cache fix, including actual coordinate
perturbation, callback/generator cache changes, source ownership, cancellation,
six-area training, growth/capacity rejection, save ACK and view clearing. The
unchanged32-trial quality test completed and improved all six held-out groups.
It now has an explicit240s harness timeout and periodic scratch-budget checks;
its work and quality assertions are unchanged. This greater test-time allowance
is not a speed improvement. Main observation remains pending ordinary restart.

## Automatic growth and six areas in the same AI — patch 108

Patch107 trained a fixed6736-parameter decoder. Its language step counter
could increase indefinitely without changing that topology.108 supplies actual
function-preserving growth: FFN expansion remaps the existing gate/up rows and
down columns exactly, seeds new internal coefficients and starts their output
columns at zero. Appended blocks start as identity residual mappings. Existing
logits remain exact before training; added coefficients receive real gradients.
One FFN unit in the default block adds48 parameters (6736→6784). Width is not
silently changed. Layout/execution limits remain144M/2M parameters.

When a decoder is present, it now owns the regular learning loop. The old MLP
coefficients remain intact for checkpoint/processor compatibility; the runtime
does not spend four duplicate MLP passes before one decoder update. No extra
model, knowledge selector, task mode or start control is introduced. Existing
START/PAUSE, live input/material, Doom transitions and save ACK keep one owner.

`Omni.causalKnowledgeDataset[Async]` reuses the already separated authored
splits for language, arithmetic, logic, geometry, science and state. Short
tagged prefixes preserve entire operands. Invalid/unknown legacy tokens are
excluded rather than promoted into byte-decoder answers. Each batch contains
one example per area, with an optional literal-material replay example. All
examples compute answer-only gradients from the same starting coefficients;
gradients are averaged equally by area, clipped and applied once. That is one
real optimizer update and one retained AI step, not six inflated step counts.

The fixed validation probe has two authored examples per area. Loss scores only
target bytes conditioned on their full prefix; the reported accuracy is teacher-
forced exact-byte accuracy, not a broad reasoning or autoregressive benchmark.
Training prefixes/answers rotate, validation stays fixed, and generated model
text never becomes an authoritative target. The optional material replay remains
in the same session and parameter pool; no validation/test labels enter replay.

Adoption requires lower training loss, non-increasing macro validation loss and
a guard for every area. `language.knowledgeAnchors` optionally persists each
area's best admitted validation loss in the same checkpoint. The explicit local
allowance is max(0.05,5% of that best loss), with1e-10 comparison tolerance.
Small temporary area regressions are possible, but allowances cannot accumulate
after repeated steps or restart. Anchors are min(old anchor, source, selected)
and only become authoritative with the acknowledged selected checkpoint. JS,
native and worker validation check their exact six-key shape; all clone paths
own the nested record. This remains a small probe, not proof of all knowledge.

Growth is tried after16 retained decoder updates or four rejected trials; an
existing115-step model is therefore eligible immediately. The increments reuse
1/2/4/8 from the existing policy, with an identity-block attempt every fifth
growth trial. A candidate and control receive the same balanced batch, rate
and initial source. The larger candidate must pass all source-area guards and
beat the equally trained control's macro validation loss by1e-8. A qualified
control can be retained when growth fails. Failed attempts continue rotating
samples/rates; a step counter alone never fabricates parameter growth.

Newly claimed geometric tail cells must be zero; occupied data, bank boundaries,
execution limits, cancellation and budget faults preserve the retained model.
Source weights are captured before changing the layout. Growth is reported as
pending until the same save ACK; pausing during an invoked save drains it.
Ordinary cards/header now report the active AI parameters/steps and architecture,
and show candidate/control/growth reasons rather than frozen legacy counters.

Bounded evidence: a tiny115-counter scheduling fixture retained6736→6784 and
115→116, preserved unrelated factor cells/legacy words, then reloaded exactly.
The counter fixture is not the user's model or115 historical training steps.
A separate actual32-trial shared run retained22 updates: macro held-out loss
5.793874861→4.960071107, with every one of the six sampled area losses lower.
It used one small RAM checkpoint; no Main/GPU performance or broad generalization
is inferred. Exact commands/results and remaining limits are in the canonical
research report. Old107 checkpoints remain readable, including those without
anchors. Ordinary restart loads108; editing disk does not change Main's title.

Final verification108:360 unique functional PASS across the final affected
runs, plus3 patch/title cases (363 total). The360-case run had one source-slice
test-fixture parsing failure; its corrected isolated gate and ten integration
cases then passed together. Production acceptance criteria were unchanged.
No case was skipped. Seven JS syntax checks pass; catalog refresh/verification
follows the final report note. The canonical report records exact commands,
scope, the test-fixture failure and its resolution.

## Own causal language decoder in the same machine — patch 107

`RelationCloudCausalLanguage.js` supplies an own byte-level Transformer:
causally masked multihead attention, RoPE, RMSNorm, SwiGLU, tied embeddings
and analytic backpropagation through every parameter section. UTF-8 bytes
plus BOS/EOS use258 token IDs; this is a decoder architecture, not imported
Qwen weights or pretrained language knowledge. No dependency was installed.

An optional strict `language` descriptor gives width/layers/heads/ffn/context,
one signed16 address offset, initialization seed and completed update count.
Its coefficients live only in the machine's existing `tensor.memory` packed
geometric cells. Numerical operands/gradients are temporary during one bounded
call; no decoded weight mirror is retained between calls. A factor bank uses
only its left tail beyond the full future MLP reservation, protecting both
existing MLP learning and unrelated matrix data. Occupied target cells reject
initialization. Existing learned MLP state, Doom/file memory and material are
preserved. JS, native admission and worker candidate checks agree on ownership
and metadata; checkpoint sections remain the existing tensor page sections.

Normal UI START initializes the small decoder once, using the same machine,
command slot, checkpoint and verified save acknowledgment. Every fourth MLP
pass (including the first) can try one bounded language update. A speculative
MLP trial is discarded before that shared tensor head changes. Existing
material feeds the byte decoder, while symbols the old MLP cannot represent
are omitted from its training inputs rather than silently converted to UNK.
The existing text probe generates a completion when the decoder is present;
queries/material/pause remain admitted during the same machine lifetime.
No additional model selector, start control or downloaded runtime is added.

Training uses authored training splits and admitted material. Four fixed,
possibly overlapping held-out byte windows guard adoption: training loss must
improve and held-out mean loss must not increase. This is a small validation
probe, not a general language benchmark or a guarantee against forgetting.
Rejected trials rotate training windows instead of retrying one window forever.
The next accepted step and generation are reproducible after exact reload.
Cancellation or budget exhaustion discards the whole uncommitted candidate;
finite machine deadlines stop normally. Async numerical generators yield in
bounded chunks; initialization/dequantization retain bounded synchronous work,
so this is not a hard latency guarantee or a speedup claim.

Default actual topology16-wide/1block/2heads/FFN32 has6736 parameters and
32-byte context. The same layout arithmetic admits1024-wide/12blocks/16heads/
FFN2496 with142633984 independent parameters inside144000000 addresses.
That larger layout was not allocated or trained. The current numerical
execution cap is2000000 parameters, checkpoint cap64MiB and legacy worker
transport cap16MiB; fully storing the large signed16 profile requires
285267968 payload bytes and exceeds the checkpoint cap. Streaming/compiled
execution, larger persistence and substantial training data remain necessary.
Generated address count, actual independent coefficients and learned quality
are distinct. Current defaults do not have Qwen's language capabilities.

Public integration: `window.ggRelationCloud.enableGeometricLanguage(settings)`
uses the existing live command slot; normal START needs no separate command.
Core exposes enable/train/score/generateCausalLanguageAsync. A training call
accepts1–8 updates; all writes are exact page observations and are adopted only
after the same checkpoint ACK. Geometry remains finite-precision software
storage executed on the physical CPU; virtual address capacity is not free
physical memory or computation.

Verification107:274 unique functional cases pass in one coherent176.957s run,
including22 new kernel/codec/machine cases, followed by3 patch/title cases
(277 total). The small actual START probe retained one real language update.
No case was skipped. Syntax checks pass for all seven affected JS modules.
Source107 is not an observation of Main's loaded version or physical UI speed;
normal restart loads it. Reproduction and bounded evidence are recorded in
`knowledge/research/aquarius-project-audit-2026-12-04.md`.

## The learner uses its geometric factors — patch 106

An explicit `tensorBinding = gg.cloud-geometric-tensor.mlp-binding.v1`
migrates the current MLP's actual W1/W2/bias coefficients into the existing
one-sphere factor stream. R[feature,hidden] carries W1; L[token,hidden]
carries W2. The last two R rows hold hidden/output bias. The fixed128-neuron,
64-token,32-feature address reservation protects later context/growth from
overwriting general matrix data. Occupied reserved cells reject migration.
Already learned weights, RNG, counters and the nonlinear MLP function remain
exact; no second network, LoRA adapter or alternate optimization rule is added.

Primary weight slots become canonical zeros. Fresh factor reads compose the
logical operand stream without altering the raw primary observation used by
projection. SGD writes stage touched factor pages and primary registers as
one verified transition; failed transitions restore both. Inactive reserved
coefficients remain zero and are checked independently by native admission.
Worker results may change only the active mapped coefficients; other cells
and immutable halves stay equal. The final partial page respects actual extent.

The existing command slot can activate this mapping while the machine runs.
START activates a newly reserved empty factor matrix; general nonempty matrix
data requires explicit activation so that allocation cannot silently consume
stored values. New commands arriving during migration remain in the same
machine loop. Save acknowledgement precedes adoption. Models without tensors
keep the earlier path; source/checkpoint compatibility is retained.

Packed-coordinate observation now reconstructs scalar local/world components
and preserves the literal Float32 rounding, arithmetic order and margin.
Proposed writes still use the independent vector decoder.3200 seeded cells
across4 margin thresholds, rotation, translation and noise match that decoder.
One warm paired20H/context16 fixture (1SGD,64 holdouts before/after) measured
512->165ms for old-vector versus new-scalar observation on the same bound
model, exact coordinates/metrics. A separate97->191ms unbound/bound pair
shows that binding is still slower than the original small model. No Main,
GPU speedup or total RAM reduction is inferred. Bound factor pages added
24–28KiB in that fixture while the primary zero reserve remains allocated.

The generated linear view L*R^T and the existing nonlinear learner
L*tanh(R^T*x+b)+bout are two defined uses of the same coefficients. Neither
the linear view nor its billions of addresses count as independently trained
parameters. The current H<=128 topology and GPU integration gap remain.

`RelationCloudReplay.js` adds the first own replay kernel using that same
coordinate processor. It owns one initial checkpoint and one committed current
state, no per-step state or frame tape. Forward seeks continue from current;
backward seeks recompute the deterministic program from its anchor in128-
instruction chunks. Tests at1000,513,128,999,0,301 instructions match direct
CPU execution byte-for-byte, including every coordinate, register, RAM word
and counter. At most two committed snapshots are retained; bytes stay constant
after1000 loop instructions. In-flight core temporaries and caller snapshots
are explicitly outside that retained-array counter. Failed, cancelled, expired
or early-halted seeks preserve the previous committed state.

This replay kernel accepts resident non-guest RV32I only. Backward work grows
with the distance replayed; it is not an instantaneous inverse or0B total
memory. Doom clocks/assets, live input, network, agent sampling and arbitrary
training histories are not covered, and no UI rewind control is claimed.
Those need a deterministic input/clock contract before the same state can be
reproduced. No imported Aquarius runtime or second model is introduced.

Verification for106:234 unique functional cases pass across the final affected
runs, followed by3 patch/title tests;237 total. The full227-case pre-replay
suite passed in132.912s, the final41-case targeted group in11.275s. Repeated
cases/benchmark samples are not counted twice. The loaded Main title was not
advanced or observed by editing these sources; disk106 loads on normal restart.

## Addressed matrices in one sphere — patch 105

`RelationCloudFactorizedGeometry.js` also defines a structured matrix
W=L*R^T in that same single-cloud page stream: left coefficients first,
right coefficients second. The starting65536x65536/rank128 descriptor has
4294967296 generated matrix positions but16777216 independently stored16-bit
factors. Fully populated factor coordinates occupy33554432B (32MiB), versus
8589934592B for a hypothetical dense16-bit value at every position. This is a
rank128 function class, not lossless compression of arbitrary4.29B independent
values or a claim that the existing learner acquired4.29B parameters.

Factor reads return exact integer dot numerators with scale1024^2. The
matrix-vector kernel evaluates R^T*x followed by L*inner without allocating W.
First sums fit exact Float64 integers under declared dimensions. Second sums
use BigInt because they can exceed2^53; `exactNumerators` retain the exact
rational answer with scale1024^3, while the convenient Float64 `output` is
explicitly a rounded conversion of those numerators. Sparse pages alone are
visited, logical generated size is never an executed-operation counter, and
cancel/budget returns no partial answer. No resident GPU speed is claimed.

Factorized rows/columns support up to1048576 each and rank up to512, subject
to512MiB of factor address space. Larger combinations reject before array
allocation. Empty descriptors allocate no value pages. Dense transport/file
limits still apply to allocated bytes. The existing Workbench command
`reserveGeometricMatrix()` defaults to65536 squared/rank128 and uses its
ordinary live command slot, next work boundary, save acknowledgement and
START/PAUSE owner. No new tab/machine/control mode is introduced. This reserves
matrix storage; it does not activate a new neural topology or factor training.

Final bounded verification:153 functional tests PASS in79.554s, followed by
3 patch/title metadata tests PASS. Fresh separate import reads disk patch105;
the agent did not restart or observe a new version in the user's Main process.

`RelationCloudTensorGeometry.js` reuses the existing paged geometric observer,
shared nine-sphere pose and exclusive handles. One optional `model.tensor`
reserves a signed16 row-major matrix up to12000x12000 in a single fixed sphere.
It belongs to the same model/checkpoint and survives scene/context resize,
training, matched growth and guest open/close. Existing models remain unchanged;
this is an explicit kernel API, not an automatically activated144M learner.

The new memory schema retains salted11/11/10 geometric cell coordinates in
one Uint32 per point. Each point encodes two independent16-bit values; reads
reconstruct canonical local Float32 XYZ, round through the real shared pose,
inverse-project and enforce the existing margin. Old Float32 page formats and
the guest's16MiB RAM limit remain exact. This packs new tensor coordinate pages
from12288 to4096B; it does not compress arbitrary old subcell positions or all
application RAM. Logical zero pages allocate no arrays. A fully populated
144M matrix needs288000000B payload or288002048B rounded coordinate pages,
plus metadata, clones, training/runtime and checkpoint transport. Sparse probes
are not evidence that the full dense model was allocated, trained or timed.

Tiles are limited to65536 values. Public writes own their buffers; private
handles clone once and stage touched pages atomically. Callback reentrancy,
released owners, changed poses, async pose laundering and partial publication
are rejected. An optional exact CPU matvec skips absent zero pages, uses fresh
geometric reads and signed16 products with exact Float64 integer accumulation;
12000 terms fit safely below2^53. It reports visited weights separately from
logical capacity, returns no partial output on budget expiry, and supports
cancellation. This is not a GPU SGD backend or a throughput claim.

The existing codec stores only allocated packed pages inside the same file,
with independent native pose/margin/padding admission. Checkpoint size stays
64MiB and total store256MiB; physical preflight rejects dense144M checkpoints
before large snapshots. The compute transport retains its existing16MiB queue
bound. The current learner remains H<=128 with input/output matrices, without
an HxH layer. Its workers must preserve this general matrix exactly; forged
matrix changes fail admission. No parameters or hardware speed are invented
by reserving addresses. Streaming large checkpoints, a resident GPU tensor
executor and an explicitly validated large-network topology remain separate
implementation work.

## Faster exact coordinate passes — patch 104

Profiling a frozen96-neuron/context16 checkpoint (5184 points,14 file pages)
identified coordinate decoding and projection/verification as the dominant
cost, ahead of the neural arithmetic. Existing volume scopes now compile pure
point offsets/cloud IDs, word masks and direct word-slot addressing. Each
operation freshly binds inverse/absolute-inverse coefficients and cloud center
maxima. All physical observations, Float32 world rounding, uncertainty/margin
checks, unchanged-word comparisons and independent dirty-point verification
remain; only invariant address work and repeated scalar expressions disappear.
Retained templates contain no poses, decoded words or learned values, and all
new typed metadata enters the existing owner byte accounting.

A private three-finite-number norm follows the exact scaled/compensated V8
expression, gated to the inspected Node V8 and Chromium140 build, including
the verified Qt6.11.2/reduced-Chrome140 UA pair. Other runtimes use Math.hypot.
It preserves the native operation order, not a naive sqrt approximation.
The current Node100000-triple differential has zero bit mismatches; frozen
reader tests retain exact words and diagnostics. SGD also encodes bounded
signed16 values with a mask and decodes each old output weight once, preserving
every gradient accumulation and quantization boundary.

Five alternating warm resident pairs on one frozen97-neuron checkpoint ran
the same64 SGD updates,64 holdouts before/after and641 geometric transitions.
Old/core median860.166ms ->674.078ms (~22% shorter); paired median speedup1.304x,
range1.214–1.381x. All candidate coordinates, metrics and codec roundtrip were
exact. Explicit retained owner arrays increased618536 ->1218277B (~0.57MiB),
address metadata rather than model knowledge. A separate current real Node
compute/score/parent-admission probe measured826ms cold, then449/393/419ms;
this excludes rendering and native disk save. These are bounded measurements,
not evidence of a few-ms whole UI pass or a general multiplier.

The user's new seven-link post was followed against the previous research.
Six targets were readable (large Aquarius homepage partial); Ordinals returned
403. The newly examined MCT21 source uses exact additive factorization and
suffix lower-bound pruning, with an explicit restricted predicate. Its domain
coverage counters cannot be relabelled as literal SGD/guest instructions.
No mining kernel, extra model layer or weakened score gate was added.

42 bounded function tests pass; independent native validation accepts a fresh
64-update candidate in RAM. Ordinary restarted Main timing remains separate.
See the canonical research ledger for commands, source revisions and limits.

## Three-second frame window — patch 103

At the user's request, frame-rate and JS-duration charts show3s instead of5s.
91 bins retain the same33.33ms bucket duration and1200 raw frames. Job duration
keeps its independent10s window. Labels, timeline checks, gap mapping and
scale-release timing match3s. Graph buffers decrease1980B to33515B. The12
headless dashboard checks pass; same model/checkpoint and presentation behavior.

## Wider horizontal spacing for frame charts — patch 102

Frame-rate and JS-duration charts now show5s instead of10s, doubling the
horizontal separation and scrolling speed of the same observations. Their
151 reusable bins preserve the exact previous33.33ms bucket duration; the
1200 raw frames, real values, gap handling, spring scale and1s counters remain.
Completed jobs keep their independent10s viewport, including collection cutoff,
path coordinates, endpoint marker and window metadata. No extra smoothing or
render/measurement loop is added. Typed graph buffers decrease4950B to35495B.
All12 headless dashboard checks pass, including the2x spatial mapping, ordinary
scroll translation and jobs older than5s remaining visible. Actual Main
appearance follows normal restart; horizontal display speed is not extra
computational throughput.

## Readable adaptive charts and TMOG core projection — patch 101

The100 view-lifetime scale could retain an old500FPS/50ms maximum and make
ordinary44FPS/0.6ms activity nearly invisible. The same measured10s window now
sets a target with20% headroom. TMOG's exact critically damped spring (omega12
rising/9 falling, step capped50ms) follows that target, allowing expired peaks
to release. Immediate containment keeps every currently visible peak in range.
Normalized arithmetic supports all admitted finite durations without poisoning
SVG/scale state. FPS retains the target-Hz floor; JS can scale below1ms.
Axis text shares the existing4Hz numerical-label cadence, while the actual
scale/curves follow the existing display callback without a new timer.

Rounded2px cubic strokes pass through each retained real observation. Handles
stay between each pair's endpoints, so visual hills add no extrema or samples.
Subtle12% area fill closes separately across every explicit gap and precedes
the stroke. Responsive graph-row height uses available viewport height while
retaining compact short-view rules. Same raw history, model and checkpoint;
this is presentation, not simulated extra work.

The user also reported a regression in TMOG's own responsiveness. Its per-core
delegate previously requested all core histories independently, repeating
O(C²H) projection work per shared publication. TmogSurface.coreHistory now
projects that core's own raw records, O(CH) overall, with unchanged fallback,
timestamps, zeroes, missing-state gaps and observation selection. This fixes a
proven repeated transformation; raw sensor cadence (~100ms) and index-based
TMOG scrolling remain, so full live smoothness is not inferred from that fix.

Sixteen combined bounded checks pass:12 dashboard and4 TMOG, including one
actual offscreen/software Qt consumer. A small RAM-only QtSvg preview inspected
actual production paths/fill, not browser layout or hardware frame pacing.
Ordinary restarted Main acceptance remains separate; no model-throughput or
physical60Hz claim. Exact reproduction and limitations are in the research
ledger.

## Stable graph geometry and connected job durations — patch 100

After the user observed099 running, chart flicker was traced to moving
reduction-bucket boundaries, per-paint visible-maximum rescaling, missing-bin
pen resets and per-frame numeric labels. The existing display callback still
drives the graphs up to nominal60Hz. Reduction now uses fixed33.33ms time
buckets (301 slots including partial edges) within the same10s viewport.
Scrolling alone translates history without changing its y values or selected
representatives. The slowest frame / highest JS submission time in each bucket
is retained. Empty buckets do not split an event series; visibility breaks and
draw intervals over250ms do. A resumed run replaces any pre-hide representative
in its bucket, preserving the break even across a very short hidden interval.

Each live chart retains its scale for the view lifetime, expanding in coarse
steps only for a new high; peaks leaving the viewport cannot collapse it.
Visible scale labels are omitted in narrow headers. FPS/JS numeric labels use
recent measured intervals/frames ending within1s, refreshed at most4Hz and
explicitly labelled as averages. A long first interval retains its actual
duration. Raw curve values remain unsmoothed. Orange connects actual job
completion timestamps, with no synthetic jobs or CPU-utilization claim.
The raw1200-frame/32-job histories remain bounded; typed graph storage is now
40445B (33B more than099). No model, worker, scheduler or checkpoint change.

Twelve resource-bounded headless dashboard checks pass, including translation
invariance, peak expiry, sparse observations, real completion times and short
hide/resume boundaries. Physical live smoothness of100 requires ordinary
restart and observation; no60Hz or model-throughput gain is claimed.

## Display-paced charts and concurrent matched growth — patch 099

Status and memory labels sum the current lengths of private, already admitted
geometry arrays. Reporting no longer invokes full scene admission merely to
count bytes. Restore, edits, worker observation, numerical readback and public
mutable inputs keep their original full checks; no byte or coordinate cache
is retained. Repeated status polling cannot add thousands of redundant point
validations to the rendering workload.

Telemetry charts use the existing view requestAnimationFrame before model
pacing/dirty gates. Only actual renderer draws enter the bounded raw history
(1200 typed slots); at most300 reused bins cover a10s timestamp-based viewport.
The chart deadline is nominal60Hz with0.5ms quantization tolerance, skips missed
slots and never replays them. Job markers use actual completed-operation times;
chart movement adds no model frames, jobs or learning steps. One-Hz housekeeping
still refreshes slow status/pack/tool data, without reading full status on each
chart tick. Empty measured frame windows clear current FPS/time; visibility
changes cannot resurrect stale counters. Added typed graph buffers:40412 bytes.

Eligible v2/v3 matched growth can lease the existing score worker for the
control while the existing compute worker trains the wider candidate. Each
branch owns the same entry dataset and an independent model. Both use sequential
validation internally, so this creates no recursive or third worker. Only the
candidate publishes live geometry/progress; control progress cannot roll it
back. One outer deadline/cancellation lifetime governs both, and the original
control-first reducer/retention gate runs only after both complete. Ordinary
training keeps its existing parallel validation.

The control terminal receives full source/model/processor/archive/RNG admission
and bounded validation of all consumed timing, memory, completeness, sampling
and restore metadata. Its protected archive is privately rebound only after
exact equality; external/checkpoint exports remain independent. Missing control
cannot make a completed candidate eligible. Pre-dispatch unavailability may
compute only the missing control; the candidate is not replayed. Partial work
accounting explicitly reports incompleteness.

After a real Windows0x50 bugcheck interrupted work, verification was limited to
resource-bounded headless functional checks and software-only title metadata.
The native checkpoint was independently verified; hardware/Qt rendering,
throughput improvements and physical60Hz remain unmeasured for099. The crash
cause is not inferred from the stop code; reading its OS-protected dump was
denied. See the canonical research ledger for exact evidence and limitations.

## Fresh admission without repeated preparation — patch 098

The same model, nine spheres, retained head and checkpoint remain authoritative.
Parent preview admission now shares one canonical full scene observation with
model shape checking. The private synchronous read consumes that fresh result
immediately; no certificate, caller bypass, coordinate cache or mutable borrowed
output is retained. Every primary point, including unused filler, is checked.
Report construction uses the already admitted array lengths and one call-local
word layout instead of validating and rebuilding them again.

The volume core uses compact phase scopes and verification buffers. An opaque
owner retains at most two shapes of pure address metadata; each operation still
freshly admits coordinates and constructs its own inverse pose. Publication
decodes every semantic field it consumes and independently verifies changed
points; full parent and terminal admission remain. Warm private model cloning
and pending export reuse only validation established in that same private
operation. Public/reference paths and changed archives/poses retain full checks.

One private archive witness in the existing validation lane avoids re-decoding
bit-identical protected pages. Workbench next-trial reuse compares immutable
copies of all deterministic dataset inputs against the final feedback, keeping
source, session, focus, sampling, rate, policy and lifetime guards. It does not
build the same dataset a second time solely to prove identical inputs.

Geometry capture uses nominal presentation slots without catch-up replay; only
actual computed phases generate fresh frames. Fixed shell-circle numbers and
validation descriptors are immutable runtime metadata. Poses, coordinates and
decoded operands stay fresh. Shell rendering preserves exact Float32 vertices
while avoiding thousands of temporary arrays and repeated trigonometry per draw.
The widening path's full projection also uses bit-exact scalar cube-to-ball
arithmetic instead of per-point temporary arrays. Its full-coverage admission
retains only the fresh axes/minimal projection layout, omitting unused XYZ/grid
diagnostic copies (311040 bytes at5184 points); subsequent write readback and
quality ordering remain unchanged.

After-score evaluation previously published geometry only from the local half.
When that half finished first, the remote half kept computing but supplied only
scalar progress. During this actual join tail, the existing score worker may
now send its real forward-phase coordinates for volume v2/v3 models. Legacy
phase scoring retains its existing path. An additive `observe` control
enables/disables one snapshot credit on that score request; progress carries
the optional snapshot and monotonic geometry sequence. Scoring never waits for
the observer. Before-score observation stays disabled, and an already completed
remote job creates no synthetic final snapshot or extra evaluation.

The score lane freshly reads the protected source and candidate geometry,
checks the actual phase/input/counters, all immutable words, packed boundary
bits and unchanged filler positions. It returns an independent snapshot only
while that same request remains live and wanted. The compute core then applies
the existing shared cadence and four-credit publication gate, with captured
branch updates and the `after` label. The parent still independently admits
the complete preview. Metrics, ordered heldout terms and retained state are
unchanged. This reuses the same workers and numerical work; additional full
preview checks can have a cost, which measurements must report separately.

Consecutive small score/progress envelopes share a four-millisecond cooperative
dispatcher budget in order, checked between envelopes; an individual callback
can exceed that budget. Each gets its own checks, callback and ACK; geometry
and asynchronous terminal admission retain separate task boundaries. A bound
result report also avoids a redundant completion yield; the fallback second
admission still yields and rechecks cancellation.

The canonical research ledger distinguishes short throughput windows, the full
minute observation and the optional bounded RAM-only renderer CPU profile.
Residual frame gaps and 60Hz acceptance must be judged from the actual measured
fresh-state flow, not a held image or nominal display frequency.

## Retained-state overlap and score archive ownership — patch 097

The same nine-sphere machine retains one authoritative head S and checkpoint.
Once ordinary trial A has exported its complete result, one source-bound next
trial B may start while A undergoes read-only parent admission. A technical
worker discard rewinds the sole numerical owner to S; it is not A's final
learning verdict. The Client separately owns one producer, one bulk admission
and at most one parked raw terminal. A's protected artifact/report remains
independent. Earlier A observations are already admitted/acknowledged before
B starts, so B uses the existing four delivery credits. No new wire kind,
worker, UI mode, model format or decoded-weight cache is introduced.

Workbench proposes B only after tentative scalar loss rules out A acceptance.
Prospective feedback/focus/sampling remain local. After full A admission and
the unchanged retention gate, it regenerates and exactly compares the complete
next dataset and checks the actual source, session, train round and policy.
Only final rejection promotes B. Acceptance, commands/material, pause, shape
changes, finite limits, deadline expiry or mismatches discard it. B cannot
start C or accept while A's verdict remains pending. Completed B may park;
A completion cannot overwrite B's live verified preview or progress. Reported
speculative progress and consumed updates have separate scalar counters.

Final decisions sever parent/child links, avoiding an unbounded chain of old
full result models. Timer-origin dispatch aborts its unused queued postTask;
scheduler-origin signals stay alive through inherited asynchronous admission.
Weak-reference, stalled-scheduler and native-signal regressions exercise these
specific resource and cancellation boundaries.

The existing named dedicated score worker has one opaque role-separated
owner. Every request freshly admits the primary coordinates/words and owns
its split. Archive reuse requires exact schema/size/page order, indices,
Float32 bits and observed pose; changed bytes or pose receive full admission.
Public/window/reference/large/unbounded paths keep their existing behavior.
No examples, geometric transitions or retention/save checks are removed.

In matched12s94-neuron/context16/5184-point/14-page Qt probes, fresh rendered
states increased30.40→33.29/34.32Hz, with maximum fresh gaps266.7→233.3/233.4ms.
Completed attempted updates remained256 in all windows. Mean ordinary-job
wall times varied2168→1945/2329ms; sustained training acceleration is not
demonstrated. Three next trials were consumed during each candidate window;
their before-score work started under A's gate, but no SGD progress arrived
within that short gate. A deliberately held real-worker admission test proves
B can actually execute checked SGD and park during A admission. These are
distinct evidence scopes. Remaining after-validation tails and ordered SGD
dependencies still prevent wholly continuous work and stable60Hz. See the
canonical research ledger for commands, failures, bounds and verification.

## Shorter observer and resident handoffs — patch 096

Loaded095 still exhibited gaps. The same retained84-neuron/context16 model
with5184 primary points and14 real file pages is now an opt-in cadence fixture;
its source is read-only and every test write stays in owned scratch.

Terminal/source admission now owns the full model and result metadata before
yielding, validates pages cooperatively, and returns a report from that same
primary observation. Ordered dispatch remains reserved throughout admission.
The private Workbench report cache avoids a new synchronous archive decode in
status/publication. A mutable result cannot borrow that report unless its
coordinates/metadata exactly match the protected admitted candidate.

The producer checks observation demand before expensive read/capture: four
in-flight envelopes and at most one unsent geometry remain bounded. Capture
honors selected Hz. A privately admitted, small, bounded named score worker
gets the same8ms task policy as compute; public/window/reference/large or
unbounded work retains ordinary scheduling. Warm exact resident continuations
post directly with owned inputs; cold/changed sources still admit fully.
Small Workbench metadata steps share a4ms cooperative slice instead of forcing
successive timer/presentation turns. All active/epoch/budget/source checks,
retention, exact checkpoints and pause/command handoffs remain.

In matched12s windows from the same trained checkpoint, completed attempted
updates increased256→448, and sampled maximum fresh-state gaps decreased
250→150/200ms. Final observer-queue p95 was12ms versus99.5ms. Actual draws
averaged39.45 versus40.66/41.97Hz; fresh rendering35.47 versus36.42/37.23Hz.
Both windows retained the same best model: more completed trials are not more
learned knowledge. Remaining gaps and ordered learning/adoption stages are
explicit; this is neither continuous parallel execution of every operation
nor stable60Hz. The research ledger records the native-scheduler abort caught
and corrected in browser integration, timings, bounds and verification.

## Resident learning and bounded checkpoint overlap — patch 095

The whole-machine review is now applied to the existing learner lifecycle.
There is one retained coordinate model, one mutable numerical owner, and one
existing checkpoint. A private execution lifetime reuses its unchanged file
archive and admitted source across accepted/discarded train/grow decisions.
Continuations omit model coordinates only after exact source, pose, archive
and worker-generation binding. Every phase still reads live coordinates;
there is no retained decoded-weight cache. Public mutable inputs and exported
snapshots retain independent full admission and buffer ownership.

One read-only score worker can validate while training advances; after-score
branches join deterministically. The optional automatic fallback remains
bounded. The parent admits the complete candidate and applies the same
retention/growth gate before a verified native save. Once an ordinary head A
passes that gate, at most one next trial B may run while A is packed/saved.
B remains unadopted until A's exact save acknowledgment. There is no ahead
chain. Pause cancels/discards B, drains A and then saves queued material.
Commands, structural growth and new material preserve the existing ownership
handoffs. Unknown save outcomes stop execution and require verified reread.
Working previews are bound to their actual trial; they never become input or
count as fresh computation while held. Resident parent buffer accounting
includes held transport sources, with explicit exclusions for worker/runtime
and temporary checkpoint allocations.

The matched84-neuron/context16/5184-point/14-file-page Qt probe completed
two64-update jobs and one exact checkpoint in each six-second window.
Mean job wall time was2333ms in094 versus1692/2029ms in the two candidate
probes; sampled maximum fresh-render gaps were883ms versus367/333ms.
Average actual draw rates varied33.72 versus32.24/37.54Hz. This is shorter
observed jobs and smaller long gaps, not stable60Hz or a proven sustained
throughput multiplier. Actual independent scoring overlap was observed; the
final probe also delivered one training update and five score events during
the previous head's checkpoint commit. The source ledger records commands,
scope, failures and coherent functional/native checks.

## Whole-machine review — 2026-12-06

The user requires understanding the complete geometric machine before further
subsystem optimization. The current review follows its common coordinate state,
learning, growth, addressed programs, sparse RAM/files, GPU routes, Laser/Merkle,
checkpoint lifetime and rendering against the connected Aquarius/Softspace/
Particleaccelerator/Frac/Jolt/Minefield stack. The canonical findings and source
links are at the start of
[the existing research ledger](knowledge/research/aquarius-project-audit-2026-12-04.md).
The next design must begin with one state and its transition/read/write/
observation dependencies, rather than assigning separate models to the spheres.

This is a research/design update, not a new loaded program patch. An unfinished
parallel-scoring candidate was withdrawn and production sources restored
exactly to094. The bounded cadence instrumentation is retained. The actual
76-neuron checkpoint also contains14 file pages; the earlier no-file fixture
does not represent the complete live workload. Future acceptance must include
the retained files and the complete learning/program/save/resume path.

## Cooperative learner pass boundaries — patch 094

Ordinary trial completion and preparation keep the last independently admitted
working scene on screen. It is explicitly labeled as the last trial while the
next pass is prepared or completed; holding it advances neither geometry nor
fresh-render counters. It never becomes canonical model input. Pause clears
it immediately; errors, cancellation and scene publication also clear it.
The same nine spheres, retained model, learner and checkpoint remain in use.

The existing dataset compiler now shares its exact generator between the
synchronous API and cooperative preparation. Async preparation owns session,
vocabulary and focus before yielding and targets4ms slices checked in small
row batches. One private immutable seed base is keyed by context and ordered
vocabulary. Replay, curriculum selection and returned buffers stay fresh and
independent. Fixed holdouts and validation rules are unchanged.

Production compute preparation opts into real task turns between its owned
snapshot, independent source clone, full admission and worker posting. The
synchronous caller contract remains available. Cancellation, elapsed deadlines
and stale handles are checked before posting. Completion yields before the
learner's additional full validation and before checkpoint preparation. All
admission, retention, four-credit flow and save-uncertainty safeguards remain.

With Main paused, the same short76-neuron/context16/4032-point Qt fixture
gave a sampled maximum fresh-render gap of300ms before versus216.6/216.7ms
after. Average fresh-render rates were44.32 versus43.88/41.21Hz; actual draw
rates were47.47 versus46.69/45.20Hz. Thus the longest observed fresh-state gap
shortened in these trials, while average rendering did not improve. Maximum
actual draw gaps were90.6 versus97.4/89.5ms. This is no stable60Hz, neural
throughput or loaded-Main performance claim. Every run completed128 attempted
updates, two passes, one accepted checkpoint, exact native words/files and
owned scratch cleanup. The canonical research note records reproduction and
the functional checks, including paused preparation and failed acknowledgments.

## Lower admission allocation during learning — patch 093

Full coordinate admission can now omit unused inspection outputs while
retaining the complete point traversal, pose/alias checks, uncertainty math,
word decoding and margins. Validation, asynchronous cloning, description
and initial prepared admission use that mode. Public inspection/projection
defaults retain their complete layouts and diagnostic arrays. At4032 points,
this avoids241920 bytes of typed-buffer allocation per full admission.
Prepared phases with no writes also omit the rollback word copy; their fresh
read-only sources cannot project. No decoded cache, buffer pool, different
numerical rule, model or checkpoint format was introduced.

The existing isolated Qt cadence probe now accepts a fixed-topology numeric
neuron count and reports bounded raw/fresh-render gaps and observer cost.
With76 neurons/context16/4032 points and Main paused, one before and two after
windows gave40.2→45.9/44.7 fresh rendered states/s. Fresh maximum gaps fell
317→233/267ms; geometry callback p95 fell19.6→10.6/13.2ms. Exact native words
and checkpoint files passed. Short isolated trials show an improvement but
retain gaps and remain below60Hz with fresh states.

ARRAYER RAM keeps the same unsmoothed total and now explains retained arrays
and current working copies separately. It is not process-heap measurement.
The operation graph is labeled JOBBTID: it retains measured whole-job elapsed
times, including validation and waits, rather than representing frame stalls.

## Raster accounting in the same bounded transition — patch 092

The compiled coordinate CPU now composes its48-bit pixel and raster-command
counters within one bounded run, alongside its existing register/control
transitions. The first raster reads current XYZ values; each successful
command advances private invocation-local operands only after its RAM writes
succeed. Every nonfatal return commits pixels first, then commands, using
fresh neighboring bits. No decoded state survives the invocation and no
model, RAM-page, file or checkpoint format changes.

Exact per-command fragment XOR masks are ORed across the run. This retains
the literal normalization of noisy coordinates even when a low fragment
returns to its initial value, while a jump of16 pixels does not normalize
an unchanged four-bit fragment. Neighboring counter, palette and clock bits
are preserved. Predictable request rejections flush only prior raster-counter
writes before latching the same error; unrelated deferred CPU state remains
uncommitted. Unexpected coordinate faults retain the invalid-instance/discard
contract, with no fatal-latch reset or recovery path.

The final kernel passed31 architectural cases, including225 alignment,
carry and noisy-coordinate profiles and14 predictable error variants with
independent prefix assertions. Repeated deterministic180-frame Doom trials
matched all image/instruction/pixel/command endpoints. In the final injected-
time old/new/new/old sequence, summed kernel time fell about4% and steady
callbacks rose about5.6%; full elapsed time fell only about1%. Real-time paced
Chromium trials averaged39.41 versus39.97FPS with overlapping ranges: no
repeatable browser FPS benefit was established. These short isolated results
do not establish60Hz, full-Qt game performance or a general machine speedup.
The simpler raster data-cache candidate showed no repeatable benefit and
was reverted before this change. Probe fixtures now support Main's actual
72-neuron/context16/4032-point shape and separate canvas/publication costs.

## Live credit service and immutable archive reuse — patch 091

Actual090 observation showed choppy working geometry at about8–13 drawn
frames/s. The dedicated browser worker's prepared phases used only microtask
yields, based on the former assumption that it had no mid-job input. Credit
ACKs introduced in090 are task messages; they could not run until the whole
numerical job ended. The worker now reuses the existing fair task turn at
approximately8ms intervals, keeping cheap microtasks between those turns.
Its existing compulsory timer turn still prevents sustained message priority
from starving other task sources. Deadlines, phase verification and parent
termination are unchanged. Display dispatch uses one user-visible task with
an owned8ms fallback; the four-credit bound and terminal slot are unchanged.

A closed model's retained archive is also expensive to decode repeatedly.
Preview packets contain only scenes, not file pages. Their private source
archive was separately owned and fully admitted before posting. Preview
admission requires that exact archive identity and unchanged source pose/time;
it freshly admits every primary coordinate using a transient primary-only
model. Different-pose growth templates retain full archive admission. No
public admission bypass is exposed. Final worker results still compare all
file coordinates and independently decode the complete archive. No model or
file data is dropped, altered or duplicated into a new persistent cache.

The existing isolated Qt cadence probe now supports an owned65-neuron,
16-symbol,4032-point fixture and an optional14-page archive. It measures actual
GL clears, fresh verified rendered phases, raw rAF, queue delay and parent
admission/callback costs separately. Before/after trials improved draw cadence
from9.32 to33.02Hz with archive pages and10.96 to46.86Hz without them. These
short isolated measurements remain below60Hz and retain some long frame gaps;
they do not certify loaded-Main performance or higher neural throughput.

## Bounded compute previews — patch 090

The 65-neuron stop with GEOMETRIC_COMPUTE_QUEUE_OVERFLOW was a presentation
backlog. The compute worker could send full scenes at up to120Hz while the
visible parent admitted only one envelope per background task, with a64ms
fallback. At4032 points, the two point arrays alone occupy96768 bytes per
preview; retaining old previews could exhaust the16MiB transport queue.

The same worker now negotiates credit-based delivery with the existing
compute lane. At most four nonterminal envelopes await parent acknowledgement.
Only the latest unsent progress, score and geometry snapshot are retained,
in capture order; replacements receive no wire sequence number. Numerical
training continues while the view is behind. Parent acknowledgement follows
ordered independent admission and successful callback delivery. Received
malformed packets still fail closed; no parent-side invalid packet is hidden
by coalescing. A reserved terminal slot sends the complete result/error
immediately, dropping only unsent previews. The final candidate still passes
the existing independent checks and Workbench retention/checkpoint rules.

Cancellation terminates the worker and clears dispatch; stale acknowledgements
release no credit. Negotiated jobs retain their unchanged numerical budget,
up to15s, with a separate bounded1000ms delivery/admission margin after posting;
cold startup retains the4s boot bound. Legacy non-credit transports retain
their existing queue limits and timers. No model layout, checkpoint, guest
binary, neural rule, resource cap or measured speed claim changes here.

## Durable Doom slots and automatic memory reserve — patch 089

The guest's previous file callbacks admitted only `doom1.wad` reads; writes
returned zero. The pinned engine nevertheless announced a saved game because
its save routine ignored `M_WriteFile` failure. Named slots were never files.
The corrected platform implements the six `doomsav0.dsg`–`doomsav5.dsg` slots
in the existing guest's final2MiB, at0xE00000. Heap and stack stay below that
region. A checked copy-on-write extent is published by one aligned descriptor
word after its contents are complete; failed writes keep the preceding slot.
The original engine now reports SAVE FAILED instead of claiming success.

Service12 is a committed-write notification, not host filesystem access.
Both executors retire it once and return FILE_COMMIT. Workbench writes the
same canonical model checkpoint, waits for its verified acknowledgement, then
continues within the same owner/deadline. An uncertain write stops without
retry. Save/load, full VM pause/reload and closing the game have distinct
purposes: closing now retains only recognized file-volume coordinate pages.

An optional `files` section on closed v2/v3 models reuses existing paged XYZ
memory and the same model container/integrity envelope. v4 uses guest RAM as
the sole live authority. Native/JS codecs independently admit the bounded
tail and GFS1/version header; files survive cloning, learning and reattachment.
Archive-bearing closed files have an8MiB limit; ordinary files retain their
prior limit. No SDK, host-selected save path or separate savefile database is
retained. A still-executing older VM image needs close/reopen to load the new
guest code; application restart alone preserves its old executable bytes.

Primary point memory now grows with reserve at safe work boundaries: at90%
occupancy it requests a scene targeting75%, keeping the same nine clouds,
logical words, learned state, sampling policy, files and CPU/RAM. A pure
allocation is saved independently of neural-trial acceptance. Startup
preparation stays in RAM until normal use. Nine equal clouds can allocate up
to8190 points within the8192-point implementation bound; refusal retains the
existing model and reports the limit. Sparse guest RAM already allocates
pages as written. CPU quanta remain measurement-driven; this update does not
introduce a GPU learning kernel or physically unlimited virtual resources.

## Continuous mixed learning in the same machine — patch 088

The existing learner now supports context4–16 and4–128 hidden neurons in
volume models v2/v3/v4. Legacy phase v1 remains context4/hidden≤64. The exact
word count is `h*(v+2*k+2)+3*v+k+13`, plus the unchanged processor words.
Codecs, native admission, compute transport and live geometry events use the
same dimensions. Primary memory is still bounded to8192 points; the existing
capacity hook expands points inside the same nine spheres when required.

Workbench prepares a16-symbol window without changing the saved source file.
Context expansion moves old input weights to the suffix, zeros the added
weights and preserves counters, predictions, CPU and RAM. It is checkpointed
on use through the existing atomic writer. A loaded active guest keeps its
current layout until learning resumes. Ordinary probe text appends to the
coordinate-backed input window; explicit structured input replaces it.
Production learning explicitly restores that window through one verified
`RESTORE_WINDOW` coordinate transition per completed branch. Thus an accepted
training pass cannot replace user observations with a random exercise row.

One deterministic stream mixes language, arithmetic, logic, geometry, simple
physical relations, and bounded machine-state transition exercises. Longer
tasks include relevant operands before an identical four-symbol suffix.
Measured online training errors adjust domain sampling within weights1–4;
existing replay and material limits remain. Validation and final test inputs
are fixed and disjoint, and user replay cannot enter those reserved inputs.
The curriculum is a finite authored exercise set, not autonomous discovery of
outside knowledge or automatic learning from Doom execution.

Growth still tries1/2/4/8 and compares equal training budgets. Acceptance also
checks each validation domain against the prior model and its best loss in
this learning lifetime, with allowance `max(.05,.10*loss)`. Anchors survive
pause and guest operation; reload or changed validation identity establishes
a fresh measured baseline. They are small runtime metrics, not learned weights
or a persistent second model. Replay has no independent held-out domain;
protection is measured on the six fixed seed domains.

Prepared coordinate reads omit unused diagnostic allocations and repeated
radius evaluation; private result extraction freshly reads the actual output
scope instead of constructing a full public inspector twice. Every write and
dirty-point readback remains checked. Phase timings separate coordinate reads,
write/verification and neural work; validation time overlaps those totals.
Timing scope excludes transport, renderer, admission and remote score work.
These are modest CPU optimizations, not a new GPU backend or a Doom FPS claim.

## Resident guest execution until pause — patch 087

Live guest runs explicitly use `untilPause:true`. They keep the same admitted
Wasm instance, coordinate RAM, registers, input stream, active clock and
governor alive across the former one-billion-instruction stop. The existing
bounded per-call instruction/pixel quanta and task yields remain. No model
export, native checkpoint or instance replacement occurs at that total count.

The opt-in requires a guest, `continuous:true` and a pause callback. Explicit
pause, budget deadline, pending material, live close, cancellation and real
architectural halt/trap remain boundaries. Finite diagnostics still honor their
exact instruction count; synchronous stepping rejects the live-only option.
Live receipts have `requestedInstructions:null` and `untilPause:true`; actual
retirement remains checked against the unchanged48-bit architectural ceiling.
No C/Wasm/image/schema or model data migration is needed. A saved game from086
can continue after an ordinary application restart without reinstalling Doom.

## Signed controls and active-time game logic — patch 086

The Doom guest explicitly compiles with `-fsigned-char` and refuses compilation
without signed plain `char`. Its movement commands use that type: a backward
walk command must promote as-25, not231. The diagnostic build exercises actual
`G_BuildTiccmd`, volatile signed-byte RV32 loads and loop/ticker command transfer.

Presentation count no longer drives game time. ECALL11 opts into a48-bit active
millisecond device in reserved XYZ words88–90, with enabled flag91. An invocation
samples monotonic active time during execution, I/O, task yields and pacing;
it excludes admission, save/export and paused/offline gaps. A new invocation
starts a new host anchor while retaining the geometric elapsed counter. Old
guests never requesting11 leave these words unchanged. The model/file schemas,
learner, nine spheres, shared owner and checkpoint stay the same.

The guest processes up to four overdue35Hz logic/wipe ticks per presentation,
retains remaining time debt and draws once after catch-up. The pinned header
defers intermediate `D_DoomLoop` display calls. Its `NetUpdate` returns before
building commands in the synchronous single-tic path, preserving `maketic` and
`gametic` ring ownership. Normal nonsynchronous/legacy header paths remain.

The presentation ECALL carries actual `gametic` in a6. Enabled executors expose
that as `frame.gameTic`; older frames omit it. The existing display reports
recent2-second image deliveries and actual game ticks, expires stalled rates
and reuses fixed-size canvas storage. Neither callback nor canvas-write rate
claims to count screen/compositor presentations. Deterministic image proofs
inject time explicitly; physical gameplay tests measure actual ticks/wall time
separately. A larger frame counter is not evidence of faster game simulation.

## Bounded coordinate processor composition and proper Doom clock — patch 085

One private bounded `run()` now composes register, PC and retirement changes,
then commits their exact coordinate endpoints before every nonfatal return.
Touched points are normalized even when a value changes and returns to its
initial value. Negative fatal instances remain discard-only. Two256-entry
exact-tag instruction/data observation tables use4KiB invocation-local scratch;
neither survives the call. First observations decode actual XYZ. Every scalar
RAM write immediately projects, verifies and publishes XYZ, refreshes the data
observation and invalidates fetched code. Self-modifying code, host edits
between calls and unaligned two-word stores retain their original semantics.

The existing raster device packs adjacent destination bytes only when its
destination range is provably disjoint from the source and colormap ranges.
Aliasing retains literal sequential byte execution. There is no new machine,
ordinary persistent RAM mirror, display-only execution counter or checkpoint
format. Full JS/native coordinate admission still follows execution.

The pinned guest build has an explicit `--present60` option: after one initial
engine update, checkpointed guest RAM supplies a35Hz simulation clock over60
presentation steps. No-tic non-wipe steps render through the actual engine.
The Workbench paces genuine completed frames to a60Hz ceiling, with cooperative
pause/cancel checks. This ceiling alone does not establish60 actual frames/s.
An old saved program retains its original clock/code until explicitly closed
and reopened; no saved learner or program is silently rewritten.

Measurements and exact image/checkpoint proofs are in the canonical Aquarius
audit. Headless Node timing, installed Chromium capacity with320x200canvas
upload, Qt interface responsiveness and actual Qt composition are distinct
scopes. None establishes unbounded virtual capacity or hardware-free work.

## Cooperative large-guest pause and checkpoint admission — patch 084

Large guest pauses no longer perform full coordinate-RAM observation and
checkpoint serialization in uninterrupted browser tasks. The existing strict
paged decoder has an asynchronous owned-clone entry: page/pose ownership is
taken before yielding, finite/cube validation precedes inverse/margin/padding
checks, and the same mathematical observer runs in approximately4ms chunks.
It shares the guest's cooperative task/fairness scheduler. Cancellation is
checked around yields; no completion token certifies mutable caller data.

Compiled execution snapshots coordinates and immutable I/O before module
loading, then fully admits the private model cooperatively before executing.
Finalization exports only XYZ pages, reports that the guest has stopped, and
fully admits the returned snapshot. Checkpoint pack/unpack cooperatively
process page sections and canonical base64 while preserving exact wire bytes,
SHA-256, bounds and snapshot ownership. Native background admission and atomic
replacement remain unchanged. The workbench independently admits a publication
after the acknowledged write, with generation guards and conservative uncertain
write recovery. Normal PAUSE still drains a real saved game; it does not claim
that the file is saved before acknowledgement.

The shared view hook captures primary scene state; the workbench owns and
admits that boundary asynchronously. Display restoration strictly observes
primary state and the addressed frame/palette cells rather than rescanning
unrelated RAM. Guest close fully admits its owned model asynchronously before
retaining the learner and explicitly dropping game RAM. Existing synchronous
validation APIs and finite reference execution remain available. Some advanced
inspector/probe paths still use synchronous full validation; this update does
not establish that every large-guest operation is nonblocking.

The isolated Qt regression allocates1229 genuine coordinate pages with real
RV32IM stores and checks heartbeat gaps during PAUSE, full native admission,
exact codec identity/reload, retained learning/material and resumed execution.
Its strict maximum-gap criterion is250ms. Full pause/save duration is measured
separately: responsiveness is not a claim of faster serialization or Doom FPS.
All game state still uses one checkpoint and the existing nine poses; no new
worker/model/file format or decoded RAM mirror is introduced.

## Full archive must not block a runtime guest — patch 083

Opening Doom from an XYZ v2/v3 learner replaces the existing geometric
checkpoint, without creating an immutable archive of every pre-game learning
state. Closing drops guest RAM and keeps that learner in the same slot. True
legacy representation upgrades retain their previous backup policy. Entry,
byte and file limits remain unchanged; existing archives are never evicted.

The exact native FULL/MODEL_STORE_FULL pair rejects a save before checkpoint
replacement. The workbench keeps the old model/checkpoint and may resume an
already running machine after the failed guest command. Unknown errors,
malformed success acknowledgements, timeouts and post-replacement failures
remain uncertain and require verified recovery. A successful guest install
clears the previous notice. No instruction/raster/model format changed.

The isolated Qt/native lifecycle now starts with exactly32 entries, opens and
closes a compiled guest, performs learning and reopens it under the same owner.
All31 other model files remain byte-identical and the count stays32. This
reproduces the user's full-archive condition; it is not a new Doom FPS result.

## Geometric raster work and demand-grown backing — patch 082

The same v4 guest machine has bounded column/span primitives (ECALL9/10),
operating on its authoritative XYZ RAM. Doom's two pinned normal texture loops
submit descriptors rather than interpreting every scalar pixel instruction.
Texture, palette and destination observations remain geometric. Descriptor
words are captured before writes; source/destination aliases retain sequential
pixel order. Bounds,200/320-pixel caps and48-bit counter overflow are checked.
One primitive retires one real ECALL, with processed pixels and calls separately
encoded in device82..87. No scalar-equivalent instruction count is invented.
This is a software virtual raster device, not physical GPU execution.

An adaptive governor sizes CPU and pixel blocks from actual completed work and
measured kernel time, targeting8ms cooperative slices. A slice boundary occurs
after a complete instruction/primitive. Pause, input, work changes and save
ownership keep the existing single-machine lifecycle. Both the compiled core
and JS reference publish real per-run raster deltas; the workbench accumulates
them across material boundaries. Existing telemetry shows separate instruction,
game-frame and raster rates without adding a tab or resource selector.

WASM starts with4MiB and allocates12KiB coordinate backing per touched4KiB
logical page, growing in64KiB increments up to128MiB. Allocation offsets are
address metadata; there is no persistent decoded RAM/register shadow. Logical
RAM remains16MiB, and the checkpoint format is unchanged. Current array views
are reacquired after growth. Reconfigure reuses page storage. This adapts real
backing to demand; possible geometric states do not count as allocated RAM.

The matched headless60-frame/menu/E1M1/movement trial retained exact first,
final and movement pixels. The59-frame continuation fell from36.634s to24.947s
(1.47x throughput); total startup/export/admission-inclusive time fell from
71.915s to59.852s (1.20x). WASM arena fell from64MiB to16.5625MiB with identical
1229 allocated pages. These are one sequential pair with user Main still
running, not an isolated repeated benchmark or a60Hz result. Most script
frames involve menu/melt; steady E1M1-only FPS was not separately measured.
An additional same-state RV32IM fixture executes the exact original pinned C
renderer and the bulk path and compares every output byte. It passed, as did
the literal RAM/JS coordinate/native primitive and lifecycle checks.

An existing saved Doom program continues with its original instructions.
After loading082, explicitly close and reopen Doom to use the new image;
learned parameters remain. No saved game code or user checkpoint is silently
rewritten. Full evidence, limitations and commands are in the canonical audit.

## Live work in one geometric-machine lifetime — patch 081

One outer geometric-workbench start promise spans the existing learning,
guest and query operations. The common controller retains its owner pin,
elapsed time and original deadline across those operations. Work changes no
longer require the user to pause, install a guest, start again, close and
manually restart learning. A single Doom gesture from idle uses an explicitly
continuous controller action; finite legacy diagnostic actions keep their
existing ownership and cancellation rules.

Live open/close commands coalesce to one desired guest state. Material is
admitted to the existing bounded queue; a private numeric trial yields
promptly to admitted work. The guest observes a finite cooperative boundary,
checkpoints its latest CPU coordinates and pending rehearsal together, then
continues that program. A text probe owns only four encoded token IDs and
runs at the same serialized boundary before the interrupted workload resumes.
It uses the existing predictor and adds no language capability or independent
model. Learning pass history survives work switches; guest counters accumulate
across material boundaries. All retained learning and game state use the same
existing model/checkpoint formats and nine shared poses.

Pause revokes pending starts/queries and aborts read-only asset work. Intent
and deadline are checked after packing and immediately before native storage
invocation. Invoked writes drain normally or remain uncertain after forced
cancellation; they are never retried automatically. Material already admitted
during a read/query is flushed before normal pause completes. New commands are
sealed during that final flush; hide/cancel do not cause new cleanup writes.
Close remains available during a normal save drain. A halted guest or explicit
finite trial limit terminates normally rather than spinning on zero work.

Native Qt/WebChannel tests exercise one-click launch, opening from a live
learner, durable material during guest execution, a live text probe, keyboard
pixels, exact checkpoint reload, close-to-learning and reopening without
releasing the controller owner. This is continuity/interface verification,
not a new Doom throughput or sixty-hertz result. Raw coordinate edits and
finite diagnostic controls remain in Advanced with their mutation guards.

## Responsive geometric learning and verified background saves — patch 080

The existing learner runs bounded train/grow calls in one owned module worker,
using the same coordinate core, rehearsal dataset, validation rule and single
checkpoint. Each job has at most64 updates per branch and a positive15s bound.
The parent independently admits streamed coordinates and terminal results before
display or retention. Pause terminates the owned computation; stale messages
cannot change the scene. The legacy score worker remains compatible. Inline
fallback is allowed only before work was posted. No persistent decoded weights
or architectural RAM mirror is introduced.

Verified observations from that admission are copied into render-owned buffers,
avoiding duplicate projection. Geometry publication follows the selected display
rate; numeric progress remains complete while inspector text updates at10Hz.
One bounded background-dispatch queue keeps input/render work ahead of admissions.
Frame pacing reserves presentation slots while learning and never lets a skipped
slow activity pulse postpone fresh geometry. Actual draws, fresh publications,
fresh states drawn and SGD updates are measured separately; no extra learning or
new state is credited to camera motion, activity pulses or repeated frames.

Geometric checkpoint start/poll requests now schedule one native writer without
holding the GUI thread during admission or fsync. The existing ModelStore still
owns full validation, quotas, locking and atomic replacement. There is one live
write, one consumable result and no write retry. Wrong/old receipts cannot be
adopted. The frontend keeps the30s deadline, fences late callbacks and treats an
unconfirmed invoked write as uncertain. An old host can use the synchronous path
only after explicitly rejecting the new start action before any effect.
Shutdown stops further job admission without pretending to undo an atomic write.

Primary XYZ file admission uses ordered NumPy operations with the original
Float32 observation, salt/unpack policy and4x uncertainty margin. Tiny inputs,
missing NumPy, ambiguous boundaries and errors use the literal scalar observer.
Five alternating warm pairs for a2304-point file gave30.20ms scalar versus5.39ms
vector median; these are complete native admission times, not training or FPS.

The60Hz target remains unachieved in the isolated Qt fixture. See the canonical
audit for actual draw/fresh-state rates, failed strict acceptance, scope and
rerun commands. This update does not establish60 game pictures/s. A separate
instruction-local guest optimization was rejected after the real Doom probe
did not establish a game speedup; the079 kernel and guest format are retained.

## Faster coordinate execution and recoverable game close — patch 079

The same v4 machine/checkpoint now supports an indexed8 display descriptor:
ECALL2 uses a4=1, a5=768-byte RGB palette address, and one byte per pixel.
Device80/81 retains the palette pointer; exit status remains device77/78.
Format0 RGBA checkpoints and programs remain supported. Both indices and
palette are read from actual coordinate RAM. Host palette expansion is a
display operation only; Doom simulation and rasterization still execute in
the geometric guest. The guest presents upstream `screens[0]` and current
`screen_palette`, avoiding the old64KiB copy and RGBA conversion. Optional
crosshair presentation retains upstream's copy path. A diagnostic-only
`GG_VERIFY_INDEXED_PRESENT` build compared every output pixel against the
real upstream RGBA function from the same rendered state, and passed.

The coordinate kernel avoids duplicate observations of shared36-bit points
through contiguous16/32/48-bit transactions, writes only changed retirement
limbs and observes actual ISA operands. Its interval shortcut still reads
fresh local XYZ on every access. Validated immutable poses provide bounds
for Float32 world projection, inverse residual and strict admission error;
cells with sufficient margin have the same decoded value as strict world
observation. Near-boundary/out-of-domain cases fall back to the original
strict decoder. Pose arrays must stay fixed after configure, as with the
original cached inverse. There is no decoded architectural RAM/register cache.
Final JS/native checkpoint admission remains independent and complete.

Live publication verifies the mutable200 CPU words through the existing
prepared reader, with independent callback arrays. Cooperative task yields
keep pause/input serviced while avoiding a timer after every tiny I/O event.
The UI reports actual guest pictures/s separately from3D rendering Hz.

Closing during execution drains the current instruction stream and saves the
retained learner directly, without serializing discarded game RAM. Closing
after an uncertain save first rereads and verifies the durable checkpoint.
The button remains available under those conditions. Common PAUSE permits a
bounded60s guest checkpoint drain, including its existing30s native reply
bound; other adapters retain5s. No unbounded timeout was introduced.

Actual E1M1/movement/checkpoint QA:60 frames,41,367,064 retired instructions,
zero traps and the same final pixels as078 and the ordinary-RAM diagnostic.
Total71.857s includes first/final checkpoint QA. The59-frame continuation
took24.209s (~2.44 pictures/s), versus400.364s in078 (~16.5x less wall time
for that scripted segment). This remains far short of60 game pictures/s.
Timing is a headless measurement, not a loaded-Main or equal-hardware
Aquarius comparison. Final checkpoint15,164,867B; paged XYZ15,101,952B,
payload5,033,984B, compiled arena64MiB. Exact file/continuation/native-store
checks passed. See the canonical Aquarius audit for commands and limits.

## Addressed guest computer and actual Doom — patch 078, 2026-12-05

The existing machine now has a v4 RV32IM guest profile, sparse addressed RAM,
image loading and bounded frame/key/clock/console/asset devices. Its learned
parameters, rehearsal session, nine cloud poses, primary START/PAUSE owner and
single mutable checkpoint are preserved. Installing Doom replaces the CPU
program, not the learned network. Explicitly closing the game releases guest
RAM and resumes learning with those same weights and materials.

Primary registers, PC, traps, retirement count and device queue remain in the
original 12-bit-per-axis coordinate pool. Guest RAM is a page table owned by
that same model: 4 KiB payload per page, 1,024 Float32 XYZ points, distributed
over the same nine poses. Independent 11/11/10-bit cube cells inside the unit
ball encode each 32-bit word. Absent pages mean architectural zero memory.
Reads observe actual Float32 world positions and invert the shared pose;
writes project proposed positions and verify them before committing. No
persistent decoded RAM or register mirror supplies computation.

`RelationCloudRiscV.js` is the stateless interpreted instruction decoder. The
guest supports the M extension and defines invisible unaligned data access;
legacy v3 keeps its strict RV32I behavior. One synchronous instruction commits
paged RAM and primary PC/register/device coordinates together. Deadlines stop
on instruction boundaries. ECALL services cannot select host files or access
the network; only the registered immutable game asset can be read.

The compiled `guest/geometry_cpu.c` backend executes the same coordinate
machine in an owned WebAssembly arena. Registers and RAM are still read from
XYZ coordinates on every instruction. It imports no host functions and has no
decoded architectural cache. Pose/address/allocation metadata and transient
I/O scratch are separate from computer data. Source coordinates and assets
are owned before asynchronous compilation. Checked logical results match the
interpreted path; radial Float32 projections may differ in rounding, so raw
coordinate equality is not claimed. Full independent JS/native admission
precedes checkpoint adoption and continuation. The interpreter remains the
reference and is used when per-instruction audits are requested.

The bundled freestanding PureDOOM program is a real pinned-source RV32IM
image, with in-guest allocator and file offsets. Its code executes in the
guest CPU; the host only presents the framebuffer, supplies queued keys and
reads the registered WAD. A deterministic force-update-per-present loop
removes wall-clock catch-up. The optional shareware WAD is installed per user,
with integrity verification and no startup download. Build source, pinned
upstream/license information and reproduction are in `tools/build_geometric_doom.py`,
`config/dependencies.json` and `guest/`.

Actual coordinate execution produced two nonuniform 320×200 frames, consumed
input, preserved all learned words and matched an ordinary-RAM diagnostic
oracle's first frame exactly. The initial headless run retired 17,600,650
instructions in 135.165 s, including admission; this is not a playable-FPS or
Aquarius-parity result. A further actual E1M1 run produced 60 frames with
menu selection and movement: 114,328,540 retired instructions, zero traps,
and final pixels exactly matching the diagnostic reference. It took 518.86 s
including first/final checkpoint QA; steady presentation remained about .15
frames/s. Full 14,255,259 B and 16,086,767 B checkpoints independently admitted,
saved, reloaded and continued exactly. The evidence image is
`docs/geometric-doom-078.png`, captured from actual guest coordinate RAM,
not a Qt compositor screenshot. Details are in the canonical Aquarius audit.
Interface fixtures additionally
verify Qt/WebChannel, compiled execution, canvas pixels, real Qt key events,
primary pause and native checkpoint reload. A QQuick compositor screenshot
probe remains separately opt-in/unverified on the test backend.

Capacity is finite and accounted for. The guest admits 16 MiB addressable RAM;
fully materialized coordinates cost 48 MiB. The compiled arena has a 64 MiB
linear address range, not a measured OS RSS claim. The first real run used
1,161 pages / 14,266,368 coordinate bytes for 4,755,456 payload bytes. Runtime
frames/ROM/working copies have additional costs. Legacy model files retain
their 1 MiB cap; v4 files admit up to 64 MiB under a bounded 256 MiB store.
Large arbitrary guest state is not represented as a few-KiB learned model.

## Continuing fine-step search and modular growth — patch 077, 2026-12-05

The single Workbench now uses `RelationCloudTrainingPolicy.js` for bounded
search metadata. This helper retains no learned values, coordinate copy,
candidate history or new checkpoint. The existing model, nine spheres,
START/PAUSE owner and coordinate-authoritative learning core remain in use.

Automatic learning first tries the existing rates .1, .05, .2 and .025. When
those fail it tries .0125, .00625, .003125, .0015625 and .00078125, rotating
the training sample stream on each fine rejection. The fine sequence repeats
until pause or an explicit run bound; plateau does not terminate the search.
A verified fine-step improvement keeps that rate for the next trial. New
material or an external memory edit restarts coarse search. Explicit custom
rates retain their existing .001 admission floor. Counter exhaustion fails
explicitly rather than silently wrapping. No acceptance threshold is lowered.

Scheduled growth now tries +1, +2, +4 and +8 neurons in sequence within a run,
instead of always +4. The existing `start({add:...})` API also admits any fixed
integer increment from 1 through 8. A new Start restarts that growth sequence
at +1. One matched candidate/control comparison owns each growth iteration;
the effective increment clamps to the unchanged 64-neuron implementation
limit and available geometric capacity. Four completed rejected normal trials
or four accepted normal improvements still schedule a comparison.

A larger candidate must beat its equally trained smaller control by the
core's existing strict 1e-8 comparison. Whichever branch is selected must also
improve the saved model's complete fixed validation loss by more than .0005
under the default policy, before verified atomic checkpoint adoption. More
neurons are therefore an available experiment, not forced capacity growth.

A read-only experiment on a frozen 20-neuron / 2,176-step checkpoint exercised
the actual Workbench/core/codec with RAM-only checkpoint transport. In 20
passes the old policy retained no improvements; the updated policy retained
three, reaching 2,368 steps and validation loss 2.596071392 → 2.593212652.
Its +1 and +2 growth candidates were rejected. A separate test evaluated after
validation selection improved 2.820631110 → 2.812094324; accuracy stayed
18.75%. These small measured gains establish useful continued learning, not
retained growth, faster throughput or a new geometric learning rule. The
64-case holdouts and repeated validation tuning limit generalization claims.
See the canonical Aquarius audit and the opt-in read-only `--checkpoint-probe`
in `tests/test_game_engine_cloud_training_policy.py` for reproduction.

## Hybrid scoring and native ternary observation — patch 076, 2026-12-05

The user's running 075 screenshot confirms continued learning work, not new
retained improvements. Its 38 passes / 2,880 attempted updates are consistent
with seven matched growth comparisons, not zero attempts. The old summary
counted retained growth only. The existing summary now shows attempts and
retained growth separately; the existing growth receipt is above capacity
details. The scheduler/acceptance rules are unchanged.

Training can now overlap before-validation on a frozen starting snapshot in
one same-origin module Worker. After the last committed SGD, final holdouts
split between main and worker lanes; individual loss/correctness terms are
recombined in original example order. Both complete scores remain mandatory
before adoption/save. A 64-SGD / 64-holdout job still executes exactly 640
coordinate phases, including 384 evaluation phases. Parallelism changes the
schedule, not the work count or resulting model. Main work keeps its short
cooperative slices. Sequential fallback preserves missing-worker, reference,
custom-clock and phase-audit contracts. The normal Workbench opts into auto
with its real monotonic clock; no new UI mode is added.

The single score-only worker receives structured-cloned model/split snapshots
and returns scores/progress only. It never adopts a model. Jobs bind IDs and
worker epochs, share the owner's outer deadline/cancellation checks, and have
bounded startup/job/idle lifetimes. Cancellation uses owned job handles;
idle-only release cannot kill another caller's active validation. Failed
snapshot cloning preserves the existing idle-release timer. Partial scores
cannot pass acceptance; interrupted worker counts are explicitly marked
incomplete when only a lower bound is known. Typed scratch estimates reserve
additional snapshot copies; worker/runtime heap is not measured RSS.

Actual visible QML paired medians were 2.057× in the first run and 1.369× in
the final run. The latter included a slower parallel pair and slower cold
startup. These are bounded-fixture results, not guaranteed application-wide
or astronomical gains. Models, scores, CPU state and exact continuation match.

The clarified ternary geometry idea differs from the active learner's numeric
token features/tanh/softmax/SGD. A genuine native read component now exists in
the same Geometry/Core/Workbench APIs: `readTernaryRelation(s)` and
`readGeometricRelation(s)`, plus Workbench `readRelation(s)`. For observed
point P, origin O and reference R it reads

`s = -dot(P-O, R-O) / dot(R-O, R-O)`.

Three regions give -1, 0 and +1. Directed interval arithmetic includes
Float32 observation uncertainty and a declared six-sigma noise envelope;
ambiguous boundaries return UNSETTLED/null, distinct from neutral/0.
Degenerate references reject. Optional motion uses two actual snapshots,
both observed references and outward-rounded elapsed-time bounds. No token,
stored expected label or volume-word lookup supplies the ternary value.
Batch reads admit each unique stable non-shared snapshot once and read up to
2,048 relations without repeating full scans. All returned data is owned.

These are read-only native observations of the existing nine-sphere pool.
Tests edit unused shared points, preserve every allocated learned word and
save/reload through the same checkpoint. The new reader does not convert the
learned numeric model, assign new CPU/GPU/cache roles or replace its learning
rule. Native mutable cells need explicit checked reservation before writing
over allocated memory. Primary scene time is frozen during word execution;
it must not be used to invent a motion interval between those phases.

## Addressed instruction dependencies — patch 075, 2026-12-05

The processor now uses the existing prepared coordinate operations as well as
the neural engine. Each instruction first reads its eight control words. A
valid PC admits the current instruction pair and CPU register/control words;
loads/stores then add only the aligned in-range RAM words they actually touch.
That final union is read afresh before the unchanged RV32I semantics runs.
Invalid PC/trap paths need only the controls. No instruction or register value
is retained between instructions. Up to 64 cached fetch scopes contain only
addresses, so code written by a store is fetched from its new XYZ coordinates.

Every changed point retains the existing independent 36-bit verification;
neighboring neural words, unused coordinates and padding remain intact. Step
and async execution release preparation on all exit paths. Public snapshots
and checkpoints still receive full admission. Receipt projection/verification
time is explicitly combined for prepared writes; its unavailable split fields
are null. The same checkpoint, nine spheres, Computer owner and UI are used.

An alternating matched Node test disables only CPU preparation in a RAM-loaded
copy of the module. Both sides retain the current fair scheduler. The initial
five short pairs gave 7.97× at 64 retired instructions; three longer pairs gave
8.77× at 5,004 retired instructions (5,296.35→601.13 ms medians, about 8,324
instructions/s). Every final coordinate/word/counter matched, with sum 500,500.
These are measured instruction rates for this integer/RAM loop, not general
Doom throughput or a cycle count comparable to a different microarchitecture.
The final paired rerun gave 9.50× for the longer loop, medians
6,902.36→718.23 ms (about 6,967 instructions/s); runtime windows vary.

The screenshot's 29.2 million RV32IMA cycles/s and 5.16 trillion cell firings/s
are different units from the learner's SGD/s. The latter expanded count is
approximately cycles/s × 176,429 firings/cycle. Public Aquarius code offers a
concrete next architectural mechanism: addressed coordinate state remains on
GPU through many cycles per dispatch, with bounded adaptive host batches.
The exact Dense-Aquarius/Doom backend remains unidentified. Existing GG rotor
and neural GPU kernels retain ordinary words/factors, so substituting them
would not implement the primary XYZ authority contract. A resident XYZ path
requires its own precision proof and independent endpoint admission; normal
WGSL f32 arithmetic cannot be assumed byte-identical to JS Float64 projection.

An opt-in minimal GPU reproducer now executes 16,384 real addressed 32-bit
additions across four poses using resident XYZ only. Every write is projected
and checked, and independent CPU endpoint decoding matches all words/axes and
nonzero padding. NVIDIA Lovelace kernel timings give about 170,000 additions/s,
excluding compilation/upload/host verification. CPU and GPU validation policies
are not yet equal: the shader lacks conservative per-read interval margins.
XYZ components also differ by up to one ULP in this fixture; intermediate
projection/off-centre canonicalization and f32 arithmetic are distinct causes
to resolve. This test is a minimal reproducer for the open precision contract,
not an integrated GPU processor. It adds no runtime backend or primary UI mode.
See `tests/test_game_engine_cloud_xyz_gpu.py --gpu-probe` and the audit for
the exact command, cold costs, independent review and cleanup scope.

## Read only a phase's coordinate dependencies — patch 074, 2026-12-05

The requested target was ten times more completed work with the same results,
within the existing nine-sphere machine. The neural async path now prepares
pose and address metadata for one exclusively owned cloned operation. A full
admission precedes preparation. INPUT/HIDDEN/OUTPUT/SGD, scoring and RNG/counter
reads declare their word dependencies; compiled scopes contain only addresses.
Every phase decodes its operands from the current Float32 world coordinates.
Decoded values are phase-local scratch and never become a shadow model.

Projection packs only declared writes into a copied position buffer. Every
changed point is independently observed and decoded before the atomic swap;
all 36 bits are compared, including adjacent words and final-point padding.
Untouched points retain their existing bytes. Packed subset observations avoid
allocating a complete world-position buffer for a small read. The scalar
inverse preserves the original arithmetic/Float32 boundaries and conservative
noise margin. Public full read, validation, inspection, geometry publication
and checkpoint admission remain full checks. Operation plans are released in
finally on success, budget expiry and cancellation. Static topology/pose data
is guarded; the API requires exclusive ownership against in-place external
mutation between a read and its projection. It is not a concurrent scene API.

Cooperative message tasks replace a timer for every small phase. Work yields
at the requested cadence or after a four-millisecond phase slice; a real timer
is forced after 24 ms of message-driven work. These are scheduling policies,
not hard latency bounds on an individual phase or the browser. The existing
verified geometry callback remains throttled. RV32I uses the new scheduler
but retains its complete instruction read/write path. No new controller,
selector, GPU state cache, model field or checkpoint format was introduced.

The reproducible Node comparison uses 20 hidden neurons, the real Omni
64-example training and validation windows, 64 SGD updates, all 64 holdouts
before and after, and exactly 640 coordinate transitions. Five alternating
pairs gave medians 2,237.09 ms reference and 202.00 ms prepared; the median
paired speedup was **11.34×**. Reference means the current literal full-memory
path plus the old timer scheduling, not a byte-frozen build of patch 073.
Every final coordinate, parameter, RNG/counter and score/history matched.

The same kernel workload inside the actual visible QML/QtWebEngine fixture,
with normal progress/score/verified geometry callbacks, gave **2.99×** in the
last three paired samples. An earlier run gave 1.66×. Rendering/JIT/timer costs
remain material; these measurements do not establish tenfold application
throughput. The latest fixture serviced cancellation in 1 ms after its
52.7 ms request; its combined reference/prepared maximum heartbeat gap was
105.2 ms. Separate real Qt/native scenarios passed exact save/reload,
coordinate-driven visual state, CPU execution and continued learning 64→128.

The canonical Aquarius audit records all paired samples, reproduction commands,
failed probe fixtures and limits. Neither the neural speedup nor its units
establish parity with Aquarius's separately claimed film-rendering benchmark.

## Reuse admitted inspection metadata — patch 073, 2026-12-05

The user authorized LaserFocus or its logic where it helps, without requiring
an additional dependency. The existing Python compiled/incremental-focus
modules establish the prepare-once, direct-reuse and relevant-change principle.
Their runtime was not duplicated or bridged into JavaScript.

A bounded RAM experiment rejected a persistent address table: it retained
23,040 bytes at the default point count while its whole-program speed change
was inconsistent. A private layout cache also offered little measured change
to CPU execution. The smaller useful application is within `inspect()`:
validate/read the model and admit its word range once, then derive each span
without rebuilding the same segment layout for every word. Public `wordSpan`
retains its bounds check and calls the same private mapping helper. Every
inspection still allocates caller-owned diagnostic layout/spans and reads
current coordinates. There is no persistent metadata/value cache, new typed
buffer, schema/file change, UI control or extra service.

The reproducible test restores the previous inspection path in a RAM module
and compares it with the installed code, using eleven alternating warm pairs
of three full inspections at each size. All output fields/models match. With
1,393 words, median time was 1.9354→1.5028 ms; with 4,945 words,
3.9644→2.3963 ms. This is roughly 22–40% less inspection time in that test.
No meaningful improvement in full program or SGD time was established. The
canonical audit records commands, rejected experiments and verification scope.

## Addressed program execution in the same model — patch 072, 2026-12-05

The reuse inventory found an existing finite SIMD rotor program machine,
CPU/GPU transport, shared START/PAUSE ownership, verified XYZ word storage and
atomic model checkpoints. Rotor's phase encoding cannot overwrite the primary
volume encoding without replacing its learned state. The missing general
processor primitive was instruction fetch and control flow over addressed
memory. It now lives inside the existing `RelationCloudGeometricComputer`;
no new workbench, scene, primary task selector or execution controller was added.

Model v3 retains the neural prefix and all seven scene arrays. A fixed
descriptor (`gg.cloud-geometric-cpu.rv32i.v1`, finite `ramBytes`) appends 72
16-bit words for 32 registers, PC, trap/code value and a 48-bit retired counter,
followed by byte-addressed RAM packed into the same XYZ word stream. A uint32
uses two little-endian uint16 words. RAM is 256–8,192 bytes, aligned to four
bytes; the Advanced example uses 1 KiB. Capacity admission includes both
neural and processor words. Growth relocates/copies the entire CPU segment;
training, prediction and scene resizing preserve it exactly.

Each instruction independently observes actual Float32 world coordinates,
fetches the encoded instruction, applies RV32I integer semantics and projects
and verifies the complete required word stream. PC/register/RAM inspection
arrays are disposable copies. There is no retained ordinary CPU register cache
that becomes authority between instructions. An unchanged field may retain its
actual XYZ bytes: only the core's fresh source observation opts into this
optimization, while public `projectLocal` keeps full projection by default.
Readback and rollback remain mandatory. Margin-safe off-centre coordinates,
padding and unused points are covered by explicit tests.

The bounded single-hart profile supports integer ALU/immediates, LUI/AUIPC,
JAL/JALR, six branches, byte/halfword/word loads/stores and FENCE as a no-op.
Misalignment, bounds, illegal opcodes and ECALL/EBREAK trap without retiring the
faulting instruction or applying its register/store/PC effects. Trap codes
0–9 are this prototype's status encoding, not privileged RISC-V CSR values.
M/A/CSR/privileged execution, guest devices, an OS and Doom are not implemented.
Neural execution is still the existing fixed coordinate kernel, not an RV32
instruction translation. See the [RV32I base specification](https://docs.riscv.org/reference/isa/v20260120/unpriv/rv32.html).

Advanced → Program i samma modell installs inert hexadecimal instruction
words only on an explicit run. The existing Computer's `program` action owns
admission, pause/cancel and cleanup. Each press executes at most 4,096 attempts
or 15 seconds; a verified partial result may be saved and resumed. Editing the
source explicitly installs a fresh program; ordinary reload/unchanged text
continues the encoded PC. The normal learner's START/PAUSE remains unchanged.
CPU counters are distinct from learning steps/RNG/learning-transition counters.
The dashboard folds CPU RAM and control words into the existing exact pool
meter, and shows completed instructions/s separately from SGD/s.

V3 uses the same model kind, seven binary sections, rehearsal state and
`geometric-checkpoint` slot. Native admission independently decodes CPU words
from XYZ. First replacement of v1/v2 archives the exact old file with existing
quota, lock and atomic-write safeguards; repeated v3 writes replace the same
slot. No program is executed on file admission or page opening.

The matched sum-1–12 example executes 64 retired instructions plus one EBREAK
attempt, yielding x10=x4=RAM[256]=78 and PC=36. All 65 steps match an independent
packed CPU reference. Tests cover signedness/overflow, self-modifying fetch,
fault atomicity, pause, exact reload and preservation of learned parameters.
Five warm Node runs took median 122.5032 ms including coordinate work/yields
(522.44 retired instructions/s), versus 0.0202 ms for the small packed
reference. This is a functional bridge, not a geometric speed advantage or a
matched measurement of Aquarius's reported cycle rate. Full measurements and
verification scope are in the canonical Aquarius audit.

**LaserFocus finding, not an implemented CPU cache:** existing
`compiled_focus`, `incremental_focus`, `merkle_propagation` and
`resident_information_state` already support prepared resident lookup and
targeted invalidation. The user's name remains LaserFocus / lasern. Reusing
that mechanism for stable address/geometry plans is a candidate for subsequent
measured optimization. An O(1) hit replaces an already prepared lookup; it does
not establish an end-to-end speedup or create new learned information. Current
CPU values still come from geometry. No duplicate LaserFocus runtime was added.

## Capacity accounting and scheduled growth — patch 071, 2026-12-05

The primary dashboard now shows three virtual measurements separately from
three physical costs. The retained model's neurons/parameters, finite coded
word pool and actually executed SGD/s appear above counted RAM arrays, file
size and CPU rendering buffers. A segmented capacity meter divides the coded
pool into weights, working values, control words and unused bits. At h=16/v=64
this is 1,232 + 148 + 13 = 1,393 used 16-bit words: 2,786 bytes in a
2,304-point/82,944-bit pool (10,368 coded bytes). Physical scene arrays still
occupy 56,052 bytes; runtime, temporary objects and GPU copies have their own
costs. Those different scopes must not be added as independent virtual gains.

The meter follows the retained model, so an unaccepted preview is not counted
as growth. It reports allocatable code space, not knowledge, complete process
RAM, total system memory or a claim that every bit pattern is a valid neural
state. File labels distinguish a saved file's actual disk size from unsaved
scene-array bytes. SGD/s counts actual completed trial updates, including
matched branches, divided by their measured kernel elapsed time including
validation/yields. A speed advantage against a conventional implementation,
power use and actual VRAM remain explicitly unmeasured.

Dataset `trainRound` rotates the existing stratified training selections while
keeping round zero backward compatible. All validation/test bytes stay fixed
and disjoint from the complete training pool. It adds no synthetic knowledge,
download, new vocabulary or replay/model schema. The same 64-example limit
per split remains; only which available training examples receive attention
changes. Each matched comparison owns a single selected dataset.

The one-model service schedules a dedicated growth iteration after four saved
normal improvements or a complete four-rate rejected round. That iteration
uses the existing matched control/candidate kernel directly, without running
an extra duplicated normal trial first. Larger width is retained only after
complete validation beats both the matched control and the prior best with
the existing threshold. An improved control may be retained as ordinary
learning; it does not increment growth. Budgets/cancellation/save uncertainty
preserve the previous best. Scalar receipts expose the attempted widths,
losses, retained result and reason. Existing limits (64 hidden neurons,
8,192 points overall, finite 12-bit XYZ codebook) stay unchanged.

Matched tests did not establish that the proposed neuron-splitting initializer
improves validation, so it was not installed. Merely lifting the limit to 128
would not address the observed 16-neuron plateau, and was not done. This update
uses and measures the existing reserve before claiming more capacity. Research
toward a useful larger geometric machine continues within those facts.

## Verified working trajectories and useful training — patch 070, 2026-12-05

The user's intended machine resembles a three-dimensional readable code: its
relative geometric state holds information, and actual work determines its
state transitions and trajectories. More visible carrier rotation is not
evidence of more learning. The 069 primary service advanced an independent
carrier clock even while repeatedly rejecting identical neural trials. That
made the activity view misleading, although coordinate memory and numerical
readback themselves were real. The primary service now freezes carrier time
and displays bounded snapshots of actual verified working coordinates instead.

An optional `onGeometryPhase` callback publishes an owned seven-array scene
only at cooperative yields, throttled before copying (30 Hz default, 60 maximum).
The core fully decodes/validates the current coordinates before publication.
Events identify the operation phase, training or validation, actual completed
SGD in the working branch and actual transition counters. Hooks cannot mutate
the kernel through those copied arrays. No hook means no scene-copy overhead.

The renderer's working preview never replaces the canonical shared state used
by `observeModel`, capture or checkpointing. Phase labels distinguish the trial
from retained learning. Reject/budget/cancel/operation-end paths clear the
preview; only a fully validated improvement may replace the best checkpoint.
Selected-point trails contain at most seven observed positions, without
interpolating fabricated movement or extrapolating carrier orbits. Camera
navigation and the separate diagnostic operators retain their normal behavior.
The existing model file and topology need no new format or independent weights.

Profiling also identified repeated full geometric source reads inside each
synchronous phase and many temporary per-point arrays. A phase now reuses only
its own fresh source observation for the subsequent write, with geometry,
positions-reference and time checks. Every write still performs a new readback,
and the next phase independently observes coordinates again. Scalar decoding
preserves the prior reader's exact words, geometry and conservative error
bounds; admission/save still validate the full point pool.

The service trains 64 rather than 32 SGD steps between the same full 64-example
validation checks. On rejection it tries the four existing learning rates, then
advances a deterministic `sampleRound` rather than repeating an identical RNG
sequence forever. A nonzero round adds an invertible uint32 offset to RNG inside
the owned trial's geometric memory through a verified transition. Default zero
preserves prior exact numerical behavior. Matched growth branches use the same
round. Rejection leaves the retained weights and RNG unchanged; accepted best
or changed replay resets the service's search schedule. The schedule is bounded
control bookkeeping, not a separately trained parameter store.

These are real implementation changes to a finite CPU-emulated coordinate
machine. The fixed CPU kernel still executes the neural rule, geometry
projection and readback. A faster geometric processor, independent virtual
CPU/GPU/cache, unlimited memory and general language ability are not established
by these changes. The canonical audit contains measurements and reproduction.

## Independent XYZ volume memory — patch 069, 2026-12-05

This supersedes the phase-only memory layout described in the historical 068
section. The spiral was a consequence of fixed point radii/heights and a
correlated phase address layout. Changing its appearance alone would leave that
restriction intact. The new primary model v2 stores its logical word stream in
three independent 12-bit coordinates per point, using a reversible cube-to-ball
map. Points can occupy volume cells throughout their own sphere; radius and
height are now information-bearing. The same nine spheres retain the learned
model, computation registers and shared reference poses.

For cube coordinates u, F(u)=u·||u||∞/||u||₂, with inverse
H(p)=p·||p||₂/||p||∞; both map zero to zero. A 4,096-cell grid per cube axis
gives 36 coded bits per point. Address-specific axis offsets scatter zero words
through the volume without imposing a spiral. This is a finite codebook, not
uniform volume sampling or infinite positional precision. Exact origin and
boundary are represented by their nearest grid centres. The logical network,
16-bit coefficients and 64-neuron limit are unchanged; register semantics also
restrict which code combinations are valid machine states.

Every computation phase reads actual Float32 world positions through the
inverse cloud pose, checks propagated rounding/noise error against cell
boundaries, updates coordinates and verifies the result. The inverse radial
map uses a global Lipschitz bound, including near the origin and cube-face ties.
Internal phases decode only the active point prefix of a fully admitted owned
model; public validation, point inspection and native file admission still
check the entire point pool. Padding and unused coordinates are preserved.
No decoded weight/register cache becomes an alternative source of truth.

The optional, initially closed “Punktens XYZ-läge” control reads a selected
point and saves a snapped XYZ edit through the normal checkpoint path while
paused. Other points stay unchanged. Invalid machine registers or edits to
seed/RNG/training counters are rejected atomically; manual edits do not count
as learning. A coefficient-point edit has been verified to change inference.

An existing v1 checkpoint is upgraded in RAM without startup writes or loss of
any logical word. On its first v2 rolling replacement, the native store first
preserves the exact v1 bytes as an ordinary archived model, under the same lock
and bounded storage checks. Previous manual and continuous checkpoints remain
available. A read-only test on the user's actual 256-step/1,024-transition
model preserved every word, prediction and next SGD update; its encoded file
changed from 57,525 to 57,539 bytes. The user file was not replaced by this test.

For 16 hidden neurons and 64 symbols, 1,393 logical words now occupy 620 points;
64 hidden neurons need 2,198 points, fitting the existing 2,304-point pool. This
is denser geometric coding, not additional independent learned weights or a
demonstrated learning/speed advantage over conventional storage. A real mixed
32-SGD pass with 64 examples per split completed within the unchanged 15 s
budget after removing repeated reserve decoding. Exact results, migration,
native backup and isolated Qt/visual checks are recorded in the existing audit
report. Main remains on its previously loaded patch until a normal restart.

## Coordinate-authoritative learning computer — patch 068, 2026-12-04

The primary START/PAUSE path now uses `RelationCloudGeometricComputer.js` and
`RelationCloudGeometricWorkbench.js` in the same nine-sphere point store. This
is the first bounded implementation of the clarified architecture below, not
an upgrade claim about general language ability or unbounded virtual memory.
The previous language/associative/phase/matrix tools remain explicit diagnostics;
their model files and the old rolling checkpoint are preserved. Their learned
parameters are not silently reinterpreted as this different network architecture.

The new model has only immutable topology/codebook metadata and `scene`. Its
seven canonical Float32 scene arrays hold the installation; phases in
`scene.geometry.localPositions` are the sole retained source for learned weights,
biases, four input tokens, hidden activations, logits, probabilities, answer,
target, stage, PRNG and update/transition counters. There is no retained weight,
activation, integer-register or PRNG array outside those coordinates. Inspection
returns disposable decoded copies. The status panel caches only derived scalar
presentation numbers; inference and learning never use that cache as memory.

The fixed CPU kernel executes INPUT → HIDDEN → OUTPUT → SGD. Every phase observes
the actual Float32 world coordinates through the inverse cloud frame, decodes
the local phases, applies the numerical rule, projects new local coordinates,
then reads them back with a minimum code-cell margin of four. The next phase
consumes that verified coordinate state. Prediction also publishes and saves its
resulting registers. Cancelled or incomplete candidates do not replace the
retained model. Camera motion does not execute learning. A common carrier pose
can move toward the 60 Hz display target while logical memory remains invariant;
the memory-bearing phase changes are the actual machine transitions.

The declared first kernel is a quantized two-layer tanh/softmax classifier with
four categorical inputs and eight fixed sinusoidal input features. Signed
coefficients have 16-bit phase codes at scale 1,024. Logical cell `s` has physical
phase word `(logicalWord + (s*40503+7919)) mod 65536`; this fixed address reference
spreads even zero-valued registers through the volume. It is not extra learned
information. All mutable cells are mapped round-robin across the existing klot.
Radii/heights and reference poses define the carrier layout; independent point
spin is disabled for memory cells. Training changes the phase coordinates using
bounded SGD and keeps full validation improvements only.

The primary stream reuses the bounded Omni mixture and material queue, with up
to 64 examples per split in this more expensive coordinate kernel. Width starts
at 16 and automatically tries four more neurons when direct updates fail to
improve validation. A candidate is compared with an equally trained control;
only a matched, complete validation gain may retain the larger network. A larger
point pool is a detached proposal until accepted and saved. Limits are 64 hidden
neurons, 8,192 carrier points overall, 64 symbols and a four-token context. Memory
needs `h*(v+10)+3*v+17` phase cells. Capacity failure preserves the previous model.

The existing codec stores kind `geometric` with only the seven scene sections
plus bounded replay metadata. Native admission independently checks geometry,
code-cell margin, phase-address decoding, registers, counters and cell capacity.
`model-geometric-checkpoint` replaces only `geometric-checkpoint`; the legacy
`continuous-checkpoint` remains untouched. Opening reads the new slot without
training or creating a file. START and accepted material create/update it. An
invoked write error is uncertain even if it reports FULL/ERROR, because a failure
after atomic replacement may have changed disk. Further mutation then requires
verified recovery; queued material is rebased onto that recovered replay.

Returning from another operator reinstalls the retained geometric computer.
Ordinary live coordinate changes owned by this computer are observed instead of
being replaced by a hidden parameter copy. A geometry rebuild explicitly clears
its old owner, even while the point store is temporarily absent. This prevents
a smaller diagnostic pool from being mistaken for the retained computer's RAM.

A real 100-SGD mixed exercise run lowered validation loss 4.15288 → 3.58712 and
accuracy rose 3.125% → 12.5%; its separate test accuracy was also 12.5%. All 1,232
parameters matched an independent quantized numerical reference exactly. The
file was 57,576 bytes including replay, actual scene arrays 56,052 bytes, and
the conservative explicit working-buffer estimate 519,102 bytes. This shows
functional coordinate memory and learning, not a geometric speed or capacity
advantage. Runtime/browser/rendering costs still apply. Exact commands, actual
Qt persistence/re-entry checks, failures and limitations are in
`knowledge/research/aquarius-project-audit-2026-12-04.md`.

Main 068 was subsequently observed after the user's restart on 2026-12-05.
Actual mouse START/PAUSE ran six improved passes in 67.7 s, retaining 192 SGD
steps/768 phase transitions and validation loss 4.1529 → 3.5150. Native readback
verified those counters in the 57,526-byte checkpoint. The user model was left
paused; no restart was performed by the agent. One running display window showed
24.8 frames/s against the 60 Hz target, so 60 Hz performance is not certified.

## User's clarified target: authoritative geometric state — 2026-12-04

This is the requested architecture, not a claim that patch 067 already implements
it. The user's model is the geometric state of the same nine spheres: positions,
orientations, phases and relative motion. That state must hold learned memory.
Its specified transitions must execute the computation, with answers read from
the resulting state. The user calls this virtual state space "hyperspace" and
wants physical CPU/GPU work concentrated in a common underlying state-update
kernel. A separate conventional learner whose answers are only displayed as
moving points does not satisfy this target.

The current programmable phase machine has a geometry/transition/readout chain.
The current AI is only partway there: shared coordinates and velocities enter
the learned pair features, but SGD still updates separate input/output/bias/
generator arrays. Carrier animation alone does not update those learned arrays.
Sharing its interface and saved file does not remove that architectural gap.
Encoding unchanged weight arrays as coordinates, without changing how transitions
execute the algorithm, is not evidence that the gap has been solved either.

A future implementation must demonstrate that saved authoritative geometric
state plus fixed rules reconstructs learned behavior without a second independent
weight store, that input drives state transitions whose readout gives the answer,
and that training changes retained geometric memory. Perturbing a memory-bearing
coordinate must affect the computation according to its defined codebook; merely
rotating the camera must not. The existing trained model must remain recoverable
during any migration. These are acceptance requirements, not completed tests.

The physical kernel still performs every simulated transition that cannot be
reused or reduced analytically. A compact geometric state may define many
correlated relations without storing a dense pair table. The existence of those
relations does not establish additional independent memory or free execution of
all their queries. Any claimed benefit must include state-update, readout,
training and storage costs against an equally optimized conventional control.

## One persistent growing model — patch 067, 2026-12-04

The normal workspace now opens one model in the existing nine-sphere geometry.
START resumes learning until PAUSE, with a 60 Hz display target. There is no
required task, curriculum, motor, neuron-count or network-build selection in
this path. MODELL, DATA and AVANCERAT inspect the same installation. Older
phase-machine, associative-memory and matrix operators remain explicit
diagnostics in Advanced; they are not additional independently growing models
behind the primary learning button.

`RelationCloudOmni.js` gives the learner one alphabet and one mixed dataset:
Swedish text windows, geometric relations, logic, arithmetic and small physics
exercises. The default has 262 training, 86 validation and 86 final-test examples,
with disjoint inputs across all three splits. START automatically prepares the
initial model or restores its verified rolling checkpoint. It does not retrain
on opening the workspace. Its initial 16 hidden neurons can grow after a
comparison against an equally trained control; only validated gains are retained.
Prediction reads learned parameters, never an exercise answer oracle.

The single material field accepts text or four-token categorical JSONL rows.
Material added during a run is admitted at a pass boundary, without replacing
the network or its retained parameters. Pause also flushes accepted queued
material before completing; cancel/hide prevents new writes. The editor keeps
unacknowledged input in the current page; QUEUED is RAM-only until confirmed and
can be lost on unload. Replay retains up to 16 materials, at most 4,096 UTF-8 bytes
per material and 8 KiB serialized in total. Eviction removes the oldest replay
material and reports it in the admission result; it does not erase the existing learned coefficients.
This bounded replay is not a promise against forgetting. Pending input occupies
separate measured RAM and has its own 16-item admission limit.

The optional `learningState` in the existing model codec preserves that bounded
replay, revision and interpretation together with exact weights, learned geometry,
RNG and training state. Native storage independently validates it. The one
rolling checkpoint replaces itself atomically; manual model saves stay separate.
Opening restores that file before accepting new material or training, and a
failed, cancelled, unsupported or uncertain recovery cannot silently overwrite
it. Explicit manual recovery is respected. Legacy model files remain readable;
adopting an older model appends necessary symbols while preserving old parameter
bits and neuron/token point addresses. Its archived diagnostic generation remains
unchanged until it is explicitly adopted for continued primary learning.

The default alphabet has 64 symbols and context is four tokens. Learned pair
fields use the existing shared geometric positions and velocities. Legacy symbol
growth uses versioned `scene.roles` metadata to keep old input/output point IDs
stable. Hidden width remains at most 1,024 and a model file at most 1 MiB; geometry
address capacity and the file limit can impose a smaller width. Replay metadata
is at most 8 KiB within the existing 16 KiB metadata limit. These limits are
explicit real storage and work budgets, not independent memory supplied by the
number of possible geometric positions. Runtime arrays, replay, pending material
and render buffers remain separate reported costs. Carrier animation alone is
not a gradient update or a demonstrated computational speedup.

Actual Qt/native integration accepted both text and coded material while the
same model ran, retained validation-selected growth 16 → 64, destroyed browser
RAM, restored the exact model and replay, and continued to 80 neurons and from
600 to 800 accepted steps. One checkpoint occupied 84,875 bytes in that run.
All 23 Qt scenarios pass across the complete run and targeted corrections;
48 Workbench regressions cover recovery, queueing, pause and persistence. Four
viewport sizes and a separate rendered 1,000×720 inspection retain one stage,
the nine spheres and charts. Commands, evidence and limits are recorded in
`knowledge/research/aquarius-project-audit-2026-12-04.md`. Main was not restarted.

The remaining sections describe the earlier foundations. Their explicit build,
curriculum-selection and corpus-exclusion descriptions apply to those historical
diagnostic paths; the primary learning workflow above supersedes them.

## Continuous bounded learning and typed exercises — 2026-12-04

Budget **0 seconds** means run until pause, with no service wall deadline or
finite block/pass-count stop. Positive budgets retain their existing limits.
Each CPU/GPU job and training pass is still bounded, yields to the UI and can
be cancelled. Leaving or hiding the actual workspace cancels work; changing
between Work and Data keeps the admitted owner. This is a foreground service,
not an OS background daemon. There is no agent or provider call inside it.

The learning task accepts both text windows and structured categorical
examples. `RelationCloudLearning.js` produces bounded JSONL exercises in
geometric relations, logic and small arithmetic, or validates user-supplied
four-token input/answer rows. The existing geometric learner receives typed
arrays; prediction uses its learned parameters, never the exercise oracle.
Each input belongs to exactly one of train, validation or final test. An
explicit build loads a curriculum; selecting a dropdown alone preserves the
current model. A dedicated vocabulary marker lets the compact saved model
restore the exercise format without a second model-file schema.

Continuous training compares bounded updates/growth on separate validation
data. In the zero-budget mode it keeps making real gradient attempts after
stagnation: one bounded RNG cursor varies minibatches, learning-rate scales
cycle within bounds, and direct updates alternate with eligible growth trials.
Only full validation gains replace the retained best model/checkpoint. Trial
updates, examples and CPU work are counted separately from accepted model
steps. Invalid input or an unavailable/uncertain store can still enter WAITING;
a changed valid training/validation pair can wake it. The final test never
selects or wakes training. This is supervised learning, not autonomous knowledge discovery or a
demonstration of general intelligence, science or philosophy mastery. Model
width remains capped at 1,024 and a file at 1 MiB. Fixed width bounds memory
but does not guarantee that all old knowledge survives later updates.

`model-checkpoint` atomically replaces one dedicated rolling checkpoint and
never overwrites explicit content-addressed user saves. The retained store
is bounded to 32 entries/32 MiB; replacement needs at most one additional
1 MiB temporary file. Uncertain writes are reported without automatic retry.
The compact model retains weights, learned geometry, RNG and training state;
corpora, render buffers and derived dense matrices are excluded. They still
consume real runtime memory when used.

The training service owns a separate carrier-motion clock across its passes
and admissible waits, stopped by pause/cancel/hide/finally. It renders to the
selected display target independently of gradient throughput. The immutable
training frame and retained best model do not change just because its carrier
pose moves. Pure evaluation also keeps the saved model's frame. Structured
preview activations decode the same four typed tokens as explicit prediction.

GPU clients rotate only after verified job completion before the native
ten-minute lifetime expires; the next job uploads the caller's verified state.
Idle expiry is checked before resuming retained native work. This preserves
native job/idle/lifetime bounds without replaying an uncertain computation.
The common geometry clock uses monotonic seconds through 2^32−1, shared by
observers and model codecs; it does not wrap at an hour or replace noncommuting
XYZ rotations with a different epoch. Long-duration tests use virtual clocks;
short actual Qt/native checks establish integration, not unattended endurance.

## One execution controller and three primary views — 2026-12-04

The requested interface is now one START/PAUSE toolbar with task, engine,
budget and retained status. Work, Data and Advanced replace the seven primary
experiment tabs. The existing diagnostic tabs and engine-specific controls
remain inside Advanced. The shared nine spheres, original point/DOM identities,
camera, metrics and charts are retained; changing an inspector does not start
computation or quantize the points again.

`RelationCloudComputer.js` owns one admitted operation across the existing
rotor, neural memory, CPU learning and relation-analysis workbenches. It handles
their different start contracts: some return an immediate listening status,
others a promise that settles only after the service. Pause drains the
owned work; cancel invalidates it and waits for both adapter cleanup and busy
state to settle. Generation checks discard late callbacks. Positive budgets
have finite deadlines; zero has no overall service deadline. In either mode,
uncertain cleanup retains the pin, exposes a blocked state and requires an
explicit successful cleanup retry before another task is admitted. Verification
errors remain errors even when an underlying service catches its own rejection.

Auto is an explicit workload heuristic, not GPU capability detection or a
performance guarantee: CPU through 4,096 positions, GPU above that when the
task supports it. The categorical/text training task uses CPU. Explicit unsupported GPU selection fails
before starting work. No GPU failure or uncertain checkpoint is silently retried.
Training is an explicit action; starting an untrained pattern memory does not
invent learned weights. Primary text growth, evaluation and generation use the
same controller and CPU capability rules.

`RelationCloudComputerView.js` separates inspection from admission. It moves
the original Data, archive and point panels into the Data view without cloning
nodes/listeners or adding another scene. Read-only inspection during a managed
run retains its engine pin. Data writes, incompatible work and geometry changes
remain guarded during the whole run, including gaps between blocks. View-owned
inert controls preserve native disabled states, such as the central sphere's
fixed orbit, and clear their locks when panels move. Hiding/deactivating the
actual workspace still cancels work and prevents late publication. The legacy
explicit APIs remain diagnostic routes through Advanced.

Data packing remains a bounded one-shot action through the existing guarded
archive workbench and common motor selection. It shares the global busy/GPU
transport barriers with managed execution. Content archives save data fields;
trained model files remain in their corresponding work view. The controller
organizes existing numerical operators; it does not fuse every operator into
one learned model or introduce a new training algorithm.

Verification: 149 distinct affected engine/workbench/controller checks and all
20 Qt scenarios pass after targeted fixture/regression fixes; one additional
Qt-to-native GPU scenario verifies hardware output and drained cleanup. Four
viewport sizes and Work/Data/Advanced visual inspection retain the stage and
charts. Exact commands, disclosed failures, native scope, text checkpoint and
cleanup are recorded in `knowledge/research/aquarius-project-audit-2026-12-04.md`.

## Programmable phase kernel in the shared installation — 2026-12-04

**DYNAMIK → Programmerbar rörelsekärna** adds all four agreed foundations:
noise-adaptive phase resolution, explicit geometry/transition/readout,
eligible exact composition, and resident GPU phase state. It uses the existing
point IDs, nine cloud poses, clock, camera and Three.js buffers. Opening the
tool does not replace the scene or initialize the older coupled-motion test.
That test remains available through the adjacent motor selector.

`RelationCloudRotorGeometry.js` captures actual Float32 world positions through
the true inverse of each observed cloud frame. Capture explicitly quantizes
local XY phase; radius, local Z and cloud membership remain operands. Auto
tests 4/6/8/10/12/14/16-bit codebooks and selects the highest whose projected
cell centres read back exactly with at least four times the declared error
envelope. The envelope includes Float32 rounding, inverse arithmetic and six
sigma per world axis. Gaussian noise is not absolutely bounded; operational
capture does not inject synthetic noise. Ambiguous reads fail closed. Candidate
local positions are validated and decoded before atomic scene publication.
Common XYZ cloud spin/orbit may continue while an immutable job is computed;
its output is installed in the current pose only if the scene revision agrees.

`RelationCloudRotor.js` defines exact Uint32 phase registers modulo 2^bits and
typed SHIFT, ADD, controlled swap and OBSERVE instructions. ADD connects aligned
local point IDs across two clouds; CSWAP uses a third cloud's phase high bit.
This is a programmable reversible phase machine, not an arbitrary all-pair
neural weight generator. Inverse execution restores phase words. A geometric
literal reference projects and reads actual coordinates after every mutating
instruction and feeds those decoded words into the next transition. The normal
CPU/GPU path reduces the same encoded state to exact registers within a job,
then verifies and publishes its endpoint into the authoritative geometry.

The compiler fuses SHIFT runs, retaining ADD/CSWAP ordering and every observation
boundary. Only a SHIFT-only program can fold as many as 10^15 represented ticks
into a modular endpoint. This is not execution of 10^15 physical operations.
General jobs have at most 4,096 ticks, 64 source instructions, eight complete
observations and 20 million executed word-update/copy units. The dashboard
separates represented ticks, actual sweeps, typed instructions, word updates
and GPU dispatches. Literal/contracted CPU comparisons preserve all endpoints
and ordered observations and include an equally optimized packed control.

`RelationCloudRotorGPUKernel.js` and `backend/game_engine_cloud_rotor.py` reuse
the existing finite, shared native GPU transport. One invocation owns an
aligned point across all clouds, allowing a segment without OBSERVE to execute
without inter-invocation races or host transfers. OBSERVE materializes a full
copy. Resident phase words and pipeline are reused after exact checkpoint,
shape and bit-depth checks; lease expiry is checked before resumption. There
is still one full endpoint readback per job plus requested observations, new
program upload and independent full Python/frontend audits. Resident state
does not imply zero transfer, zero CPU cost or zero physical GPU computation.

The register buffer is 4N bytes (9 KiB for 9×256 points), with 20N bytes of
owned radius/Z/ID layout and a 4N-byte CPU checkpoint while GPU state is owned.
Canonical geometry, legacy payload, transient work, rendering and process
memory are accounted separately. No retained initial phase answers or second
pose copy are needed by the workbench. A bounded service runs on request for
1–60 seconds / at most 128 blocks and cancels on hidden/deactivated views.
Its 60 Hz carrier clock is separate from completed program blocks. Finite
neural/matrix clocks also stop free play when taking ownership.

Reproduction, actual results and limitations are appended to
`knowledge/research/aquarius-project-audit-2026-12-04.md`. The language model's
existing learned weights and files are retained; this update adds no new text
training rule or datacenter-capacity claim.

## Aquarius source audit and the next shared-kernel experiment — 2026-12-04

The requested research is recorded in
[Aquarius mechanism, evidence and GG reuse](knowledge/research/aquarius-project-audit-2026-12-04.md)
and the accompanying link-coverage JSON. It covers the research ledger's 13
entries and inventories 38 distinct direct research links; retrieval, semantic
review, aliases and unreviewed depth are separate fields. The main repository
is pinned to ef8d250; historical ledger links retain their own revisions.

The concrete reuse is a verified encoding/transition/readout contract, explicit
composition eligibility and persistent GPU state. Geometry can be the machine's
authoritative encoded state. Its exact reduced representation may avoid
intermediate work when the observation and dependency contract permits it.
That does not establish a general native throughput multiplier, independent
weight capacity or zero physical simulation cost. The next scoped comparison
should use the same nine-sphere state with a literal path and an eligible
contracted path, plus an equally optimized conventional baseline and a required
observation boundary. Language motion-law learning remains a further step.

An owned source-bound modular-shift port was actually run through QIP/WASM
and statically decompiled by installed Ghidra: 57 integer-oracle cases and 16
small literal-step comparisons passed. No upstream executable, general CPU,
LLM or GPU-energy benchmark was run. Its compact source/result are retained
for reproduction; owned DLL/Wasm/Ghidra scratch was cleaned. Main 061 was
visually observed; this research did not change app functionality or restart it.

## One shared cloud installation — 2026-12-04

Original intent: one virtual computer in the same eight outer spheres and
central sphere. AI, matrix operations, motion and memory are tools inspecting
and changing that installation, rather than alternative geometric worlds.
The earlier implementation did not satisfy this: language had independent
XYZ, other modes projected separate node sets, and changing tools changed the
camera, geometry source and sometimes clock.

`RelationCloud.js` now owns one canonical Geometry state, point IDs, revision,
clock and base point buffer. Every inspector keeps the nine sphere shells and
that buffer. Tool changes do not refit the camera or replace the installation.
Payload observation and matrix capture consume the same canonical coordinates;
data writes synchronize only touched or changed points. Shared Dynamics and
ternary results publish validated world-coordinate writes atomically into that
same point store, and subsequent steps can read edited codes from it. Old
standalone mathematical fixtures retain their explicit reference modes.

`RelationCloudLanguageScene.js` reserves unique canonical point IDs for hidden
neurons, the full context/token bank and output symbols. Hidden growth keeps
existing IDs and banks stable, with capacity checked before mutation. The
default 9×256 installation accommodates the maximum 1,024+512+64 roles. World
positions are normalized by one common factor 16 around the central origin;
observed finite-difference velocities use scale 128 and interval 1/120 s.
There is no per-sphere recentering that would remove inter-sphere relations.

Language v2 uses these observed points as actual numerical operands for input
and output pair fields. A pass, its equally trained growth control/candidate
and validation share one frozen scene capture; rendering may continue at the
60 Hz target and labels distinguish capture time from current time. Local
point edits change both language logits and matrix values with learned weights
held fixed. Activation markers are decoded visual observations, not additional
independent neurons or storage. Marker-only edits do not create useful compute.

Existing v1 language checkpoints remain readable and unchanged. Binding them
preserves learned coefficient arrays, RNG and training steps, while changing
the geometric operands; the old prediction function is therefore not claimed
unchanged under arbitrary relocation. Validate before retaining adapted
training. V2 stores the complete canonical Geometry state and capture time
alongside the model, with strict JS and independent native validation. Exact
scene/parameter reload and continued prediction/SGD are verified. The maximum
tested payload is 751,200 bytes; the actual container remains below 1 MiB.

The Merkle data archive remains the versioned payload archive. A language v2
model file restores the canonical installation and language parameters.
It also reconciles the data controls' codebook and fixed-center metadata.
The saved scene time is bounded at 3,599 s, matching the runtime clock. Public
legacy carrier phase/rate reference labels are not part of this scene format;
this is not a full checkpoint of every tool's encoded payload and history.
Operators writing the same live points can change a previously encoded data
frame; tests now verify that effect and explicitly restore its retained data
archive before expecting the earlier bytes. This is shared writable state,
not an assertion that independent role encodings coexist at no storage cost.

Current language training learns coefficients from captured geometry; it does
not yet learn its own motion laws or rewrite its program. Matrix Gram values
and learned AI weights are distinct numerical operators over shared points.
The common coordinates alone do not multiply independent information capacity.

The requested three-way 32-pattern demonstration is documented separately in
[recall, baseline, memory and stability results](knowledge/research/geometric-memory-32-2026-12-04.md).
All 1,792 stimuli produced identical dense/factor/geometric recall outputs.
The observed performance benefit belongs to factorization; the 3D coding and
readback layer adds work. Failure cases and unresolved short-phase RAM peaks
are explicitly retained rather than hidden by the visualization.

## Text learning, geometric growth and compact model files — 2026-12-04

The next authorized stage is a small language-learning experiment in the
virtual engine, with measured generalization, adaptive internal capacity and
portable model files bounded at 1 MiB. This implements that first experiment;
ChatGPT-level capability and astronomical useful capacity remain research goals.
The new **AI → Geometriskt språknät** choice preserves both earlier AI modes.

### A learned geometric character predictor

`RelationCloudLanguage.js` separates a fixed vocabulary/context interface from
4–1,024 internal hidden neurons. The vocabulary contains an unknown-character
symbol and at most 64 Unicode characters, inferred from training text only.
Context is 1–8 characters, default four; the first model has 16 hidden neurons.
Training, validation and optional final-test texts are separate fields. Final
test data do not participate in training or growth selection. A small,
self-authored Swedish corpus ships in the module; no pretrained model,
teacher service, dataset download or private-file scan is involved.

Input pair fields use eight geometric features of a hidden node and an active
input character/context node, including relative position and velocity. Learned
coefficients generate actual input weights. Tanh hidden activations feed a
softmax next-character predictor. Learned readout coefficients are modulated
by a shared learned geometric generator. Analytic gradients update both pair
coefficients and that generator through bounded minibatch SGD. XYZ and velocity
changes affect the numerical prediction, rather than only the visualization.
The original v1 standalone model sampled its own geometry at epoch zero.
The current integrated v2 model instead captures the shared installation at
the operation's clock time, as specified above. Camera motion does not change
numerical operands. Model operations use a frozen capture while the view can
continue moving; growth reserves additional points in that same capture.

This fixed-context predictor follows the general neural probability-model
approach of [Bengio et al.](https://www.jmlr.org/papers/v3/bengio03a.html).
Geometry-driven placement and connectivity are also motivated by
[ES-HyperNEAT](https://pubmed.ncbi.nlm.nih.gov/22938563/). This implementation
does not claim to reproduce either complete research system or modern LLM
architecture. Generated text can remain incoherent despite a lower prediction
loss. Float32 learned parameters are distinct from the earlier ternary memory.

### Growth is an evaluated candidate

Standalone v1 positions are proposed from hard contexts in training data;
integrated v2 expansion uses unused canonical point addresses. Expansion
preserves old parameters and logits exactly by initializing the new readout
columns at zero. The existing-size control and enlarged candidate then receive
the same number/order of training updates from the same minibatch RNG state.
The candidate is accepted only when its full validation loss improves over
both the old model and the equally trained control by the configured margin.
Unequal/incomplete comparisons cannot admit growth. This matches training
updates, not FLOPs: the larger candidate performs more work per update.

The UI can try growth automatically after training or run an explicit growth
trial. The default experiment uses 1,500 training updates at learning rate 0.35,
then up to 500 matched updates per growth/control branch at rate at most 0.25,
proposing 16 new nodes within the remaining time. More neurons alone are not
counted as more knowledge. Parameter limits and the 1–30 second action budget
bound work; cooperative evaluation/training yields for input, paint and cancel.
Partial scores are marked unavailable rather than presented as full metrics.

Each operation trains a candidate copy. Preview geometry is labelled as a trial
and does not replace the retained checkpoint. Cancellation, tab hide or page
deactivation discards unfinished work. Reactivation explicitly re-presents the
retained model, preventing a cancelled preview from surviving on screen.

`RelationCloudLanguageView.js` overlays the common point buffer with active
context/output markers and at most 64 actual sampled weights. Separate local
markers encode hidden activations. An inverse reader recovers activations
from those marker/base coordinates; both node positions and hidden values are
checked before model commits. The capture time and current view time are
reported separately; rendering does not silently rebind an admitted operation.

### Continuous Swedish learning and the motion-computer objective

The requested continuation starts with original Swedish exercise texts in
three stages: everyday descriptions, ordering/causes/comparisons, and
information/control/memory. Training prefixes advance while one complete
validation split stays fixed; separate final-test sentences never select a
weight, placement or neuron count. The earlier miniature corpus remains
unchanged for reproducibility. An explicit exercise-network button builds
the new alphabet; starting or resuming training preserves the current model.

The CPU language learner now admits 4–1,024 hidden neurons, independent of the
context interface. The ternary associative memory retains its own 2,048-neuron
limit. Automatic training uses bounded passes and matched growth/control
updates, retains only full-validation improvements and checkpoints exact
parameters through the existing native model store. A larger state space is
not counted as learned knowledge. File bytes and physical runtime memory
remain separate measurements.

Default service budget is 60 seconds, configurable from 1 to 600 seconds;
each run is capped at 64 passes, 200 updates per branch/pass and eight saved
checkpoints. Growth proposals are bounded at 64 new neurons per pass, default
16. The service stops after two passes without useful validation gain, its
budget, file limits, explicit pause or view deactivation. Pause finishes an
admitted pass; cancellation discards an unfinished candidate. Store contents
are never automatically pruned. Resuming from a compact model continues its
actual parameters, RNG and training steps using the visible text fields.

The user's wider intent is that evolving relative geometry implement the
virtual processor, memory and cache, eventually with a model that predicts
its own behavior. Existing DYNAMIK already executes coupled rotor updates and
reads logic results from observed coordinates; the language learner currently
uses geometric pair fields from an operation's captured scene. These remain
distinct numerical operators over the same writable geometry. Neither
continuous animation nor starting the language service turns
the language learner into an autonomous optical processor. CPU/GPU executes
the simulated state transitions. A future self-model must predict held-out
executed motion and pass interventions with frozen/shuffled-observation
controls before learned understanding of that motion is claimed.

The larger measured operator study in
[the scaling follow-up](knowledge/research/geometric-memory-32-2026-12-04.md)
shows useful reuse across rigid group motion through 1,048,576 positions. A
conventional group-aware implementation shares the gain; the rank-three
operator is a separate research workload, not an enlarged language model.

### Compact actual files

`RelationCloudModelCodec.js` writes a versioned `.ggmodel` binary envelope with
a 32-byte header, canonical UTF-8 metadata, bounded named array sections and a
32-byte SHA-256 integrity digest. Ternary states/factors use two bits per angle
code. Language arrays retain exact little-endian Float32 bits, plus vocabulary,
context, hidden count, seed, RNG and training-step counter. Stateless SGD needs
no optimizer-moment arrays. Network positions/velocities are included; corpus,
derived weight matrices, temporary work arrays and render buffers are omitted.

Historical v1 examples from real codec/store tests: the initial H16/K4/V27
language model uses 4,364 array bytes and a 5,288-byte file; H32 uses a 9,512-byte
file. The current N2048/P12 ternary memory uses 26,624 raw array bytes and a
7,041-byte file. Labels/metadata can slightly change file size. The maximum
H1,024/K8/V64 standalone language shape uses 553,248 array bytes. V2 additionally
retains its complete canonical scene; the largest codec fixture has a 751,200
byte payload, with the container still below 1 MiB. A small file is an
encoding of this restricted learned model, not proof of data-center-equivalent
capacity. Runtime/browser code is shared and not copied into every model file.

`backend/game_engine_model_store.py` independently validates versions, shapes,
finite values, section sizes and integrity before saving/loading. The existing
CloudStore bridge routes `model-save/list/load/inspect` to a sibling model
directory (default user-state `relation-clouds-models`), separate from legacy
Merkle cloud archives. Files are atomically saved and content-addressed. Limits
are 32 model files, 32 MiB retained storage and 1 MiB per file; arbitrary paths,
unrecognized files, links and malformed data are rejected. Explicit saves and
the explicitly started training service create files. Recognizable crash leftovers count toward disk quota and remain
untouched during reads. An explicit save can recover only verified owned
temporary files under the exclusive store lock; unknown files remain protected.
Binary reload restores predictions, seeded generation and further
SGD updates exactly; the model file does not depend on a hidden external corpus.
Continuing training uses the currently selected text fields, shown separately.

Model array bytes, file bytes, enumerated training arrays, copied candidates,
dataset arrays, view/observer buffers and browser/driver memory are separate
scopes. Reported working-array bytes are not a measured total process peak.
This stage runs language learning/generation on CPU; existing ternary GPU
training/recall and all older GPU modes remain available in their own modes.

## Scalable geometric neural memory — 2026-12-04

The user's next objective is a learned model in the virtual computer, with more
neurons, learned connections and geometrically distinguishable states. More
possible positions are distinct from faster animation or independent stored
weights. The **AI** tab now defaults to a ternary associative memory with
64, 256, 1,024 or 2,048 neurons. **Klassiskt minne · 16 neuroner** retains the first
binary implementation and its resident GPU model.

`RelationCloudNeural.js` defines angle codes 0°, 90°, 180° for values −1, 0, +1.
Training appends up to 32 learned factor rows. For factors `a[μ,i]`, the rule is
`W[i,j] = Σμ a[μ,i] a[μ,j]` off the diagonal and `W[i,i] = 0`. Recall computes
the weighted field using maintained factor overlaps and subtracts each neuron's
self-contribution. It sequentially updates actual neuron states for 1–16 sweeps.
There is no expected-answer lookup in recall. A configurable integer threshold
0–64 gives a zero activation when the field lies within the threshold interval.
The specified doubled network energy does not increase during these updates.
These threshold updates are not reversible computation merely because their
stored alphabet is ternary.

At 2,048 neurons there are 4,194,304 derived matrix entries including the zero
diagonal, or 4,192,256 directed off-diagonal connections. Three learned factors
and neuron states occupy 8,192 typed-array bytes; 32 factors occupy 67,584 bytes.
These are correlated derived connections, not millions of independent weights.
The factor Gram matrix has rank at most the factor count; removing its diagonal
can make the full weight matrix full rank. Geometric configuration counts are
not counted as additional stored information, learned parameters or operations.

`RelationCloudNeuralView.js` distributes the actual neuron points through unit
volumes in the existing moving cloud hierarchy. Each point has an observable
origin and two reference directions. Its selected angle layer moves the point
relative to those references. An inverse reader recovers the angle from the
actual world coordinates, without reading expected angles or neuron states.
Training and recall replace the held model only after the selected layer passes
that geometric readback. The viewer shows one complete N-point layer at a time:
neuron activations or one learned factor. It draws at most 64 sampled learned
connections, with actual sign and weight, rather than materializing an N² scene.
The total stored angle count and the visible layer count remain separate.

Model storage, borrowed carrier geometry, copied view model, reference/layout
and scratch arrays, render attributes and per-job GPU buffers are distinct
accounting scopes. At N=2,048/P=3 the view's render arrays occupy 52,272 bytes;
its retained observer/layout/topology/scratch arrays occupy 254,208 bytes,
including 98,304 bytes of scratch. Its additional model copy occupies 8,192
bytes. Carrier snapshots and JavaScript/browser/driver storage are additional.
Frame buffers are reused; changing a layer reuses the N-point geometry.

`RelationCloudNeuralWorkbench.js` provides bounded previews of 64 editable input
cells, full-length text input, CPU/GPU training and recall, a factor-layer picker,
an individual weight inspector and reset. Training twice appends the examples
twice and doubles their contribution; it does not invent new training data.
**STARTA AI** processes the initial input and then a queue of at most eight new
inputs. An empty queue waits without extra neural jobs or response increments.
The learned model survives pause and tool switches in this page. Its carrier
can continue moving at the selected display target, default 60 Hz, while waiting;
carrier movement does not increment inference or learning counters. The service
budget is 1–60 seconds, default 10, and pause/hide freezes its motion clock.
Changing tools or models cancels pending work. Clock ownership prevents an
inactive matrix/AI controller from stopping another controller's clock.
Configuration reserves busy state before asynchronous cleanup and checks its
generation/visibility again before committing. A shared GPU transport waits
for outgoing cleanup and cancelled-worker completion before another workbench
can start; stale cancellation is coalesced per admitted job. Failed cleanup
does not silently retry a computation or admit another one.

`RelationCloudNeuralGPUKernel.js` and `backend/game_engine_cloud_neural.py`
implement and independently audit the strict v2 request/result contract. N is
bounded at 2,048, factors at 32 and `N × max(P,1) × sweeps` at 1,048,576. The
current GPU path uploads factors/states per job and releases its model device
and buffers afterward; only the shared owned browser runtime remains leased.
The legacy arithmetic/dynamics/AI/matrix states coexist unchanged. The frontend
fully checks factors, states, normalized coordinates, counters and energies,
then performs the separate world-coordinate readback. Cooperative references
yield to input/paint events. Timings distinguish whole-job time, active frontend
CPU work, GPU sequence/timestamps and independent native audit time.

This is a trained associative memory, not yet a language model. The geometric
state and its evolution are implemented by CPU/GPU work on the host. No free
physical computation, energy advantage, unlimited memory or RTX 4060 utilization
claim follows from the virtual representation. Models remain session-local;
durable learned-model archives are not part of this update.

### Doom reference inspected during this iteration

The user's [Merlin video](https://x.com/merlin_numa/status/2128612571221553653)
was inspected visually across the full 10.316-second clip at 25 sampled frames
per second (258 frames, RAM only; audio not analyzed). It shows Doom menus,
movement and firing alongside particles. The overlay names **DENSE-AQUARIUS**,
an **RV32IMA core of controlled-swap cells**, and explicitly assumes memory,
screen and keypad. These are useful architecture clues and evidence of a richer
program demonstration than addition. The overlay's cycle/cell-firing rates are
screen labels, not independently verified hardware throughput. The Doom binary,
exact Dense-Aquarius implementation and its backend were not linked by the post
or found in the author's public repository listing during this scoped check.

The separate Aquarius project contains a real
[WebGPU RV32 driver](https://github.com/aquariuslab/aquarius/blob/main/engine/runtime/src/browser/webgpuRv32Driver.ts)
and [particle gate kernel](https://github.com/aquariuslab/aquarius/blob/main/engine/runtime/kernels/wgsl/rv32_particle_pass_h.wgsl).
Its [runtime adapter](https://github.com/aquariuslab/aquarius/blob/main/engine/runtime/src/browser/browserRuntimeAdapter.ts)
distinguishes GPU execution, CPU particle execution, reference execution and
visual rendering. That code is a relevant reference for a virtual ISA, but this
check did not establish that it is the code running the linked Doom video.
Neither the video nor a universal execution model alone establishes extra
physical throughput from simulation. Public media/source inspection changed
no remote account or service; all captured frames were released from RAM.

## Real-time motion, display cadence and cooperative audits — 2026-12-03

User observation: the hierarchy moved slowly and jerkily despite a 60 Hz display
target. In patch 056 each finished matrix job advanced only 1/60 simulation
second. A 300 ms job therefore produced roughly 1/18 real-time motion and only
a few pose changes per second. Increasing neuron/point counts would normally
increase computation cost, rather than fix that clock coupling.

**MATRIS → Rörelseklocka → Realtid · mjuk vy** now gives the actual analytical
geometry a separate wall-time clock. Renderer frames sample the authoritative
geometry time and recompute actual point/reference coordinates, with the selected
display target (60 Hz by default). This is not interpolation of unverified
matrix answers. Matrix jobs capture an immutable feature state at a recorded
time and may finish after the visible geometry has moved further. Results show
their capture time separately from the current geometry time. Display frames,
clock observations and completed verified matrix jobs remain distinct counters.

**Tempo ×** controls simulation seconds per real second, from 0.1 to 16, default
1. It changes geometric motion speed, rather than processor throughput. **Ett
steg per matrisjobb** retains the old explicit 1/60-step behavior for controlled
comparisons. The finite clock clamps at the wall-time budget or simulation time
3599; pause/cancel/hide freezes it immediately, then accepts or discards the
admitted job according to the existing pause/cancel contract. Resume starts a
new wall-time interval from the preserved geometry. No hidden elapsed-time debt
is replayed. Clock status reads do not advance state. Matrix admission stops
when the geometry time limit is reached, even before the wall budget ends.

`RelationCloudClock.js` owns only constant-size scalar state and has no timer,
RAF or compute scheduler. Root samples `performance.now()` consistently, rather
than mixing an earlier RAF timestamp with later capture timestamps. Camera,
hidden-view and explicit-step behavior remain bounded. Frequent matrix busy
changes preserve the next display deadline: a scoped probe caught the previous
reset bypassing the 60 Hz cap, which is now fixed and regression-tested at both
30 and 60 Hz targets.

The frontend matrix reference and full numerical audit now have cooperative
asynchronous paths. A request is snapshotted, v2 decoded once, then validation,
moment accumulation and every output check proceed in bounded chunks (default
4 ms target) that yield input/paint events. No sampled audit or weakened error
bound replaces the full check. Cancellation stops unfinished work. GPU jobs no
longer calculate an unnecessary frontend reference before submission. Active
CPU time excludes awaited yields, while whole-job timing includes synchronous
capture/preparation, transport, waiting and validation. Native GPU kernels and
the independent native audit are unchanged. Capture/encoding and native/browser
work can still cause frame drops; 60 Hz is a target rather than a universal
real-time guarantee.

Scoped evidence: an owned 1,000×660 Chrome view with 2,304 points, 32 channels
and actual CPU matrix jobs rendered 118 motion frames in two seconds. Its
second measured window was 59.81 images/s while 62 matrix jobs completed over
the run. An isolated Qt software-rendered view with actual native GPU matrix
execution observed 41 motion frames in 769.8 ms of moving time while three
continuous jobs completed; four GPU jobs including the initial check. A
deliberately delayed protocol fixture separately confirms eight coordinate
changes/frames while one captured job is pending, exact analytical point motion,
historical result acceptance and immediate pause/hidden freeze. The fixture is
not evidence of GPU performance. Both real-time behavior and chosen display
limits were verified independently.

The current motion is analytical and does not depend on the previous matrix
answer. A future result-dependent neural dynamics rule must integrate its own
state updates; smooth display alone does not establish a faster neural model or
more useful computation. The learned 16-neuron model and session-local geometry
storage remain unchanged. Exact commands, affected checks, scoped measurements,
review fixes, source versions and cleanup are under `realtimeGeometryUpdate` in
the existing `knowledge/research/game-engine-cloud-gpu-2026-12-03.json` receipt.

## Hierarchical positions and motion channels — 2026-12-03

Original intent: a point has a position inside a three-dimensional cloud, each
cloud has its own position/orientation around a reference cloud, and their
relative motion should determine the computation. A single world-XYZ dot
product represented only part of that idea. This stage therefore adds an
executing hierarchical geometry state and a richer operator over observations
of that state. It does not claim that state combinations are independent neural
weights or that the simulated computation bypasses physical processor work.

**MATRIS → Lägen + rörelse · 32 kanaler** is the default. Each point has a
Float32 local position anywhere in the unit-ball volume and its own three-axis
angular-velocity vector. Each cloud has a base center, base orientation, spin
vector and orbit vector. The central cloud's position/orbit stays fixed; its
orientation can rotate. Rodrigues rotations, rather than sequential Euler-rate
updates, transform the actual points and frames. Rotation preserves a point's
chosen radius; the local XYZ editor can select another radius within the volume.
Point/cloud edits refer explicitly to the base state at epoch zero. Displayed
orientation inputs are Euler angles for setting the base frame, while rotation
rate inputs are angular-velocity vectors in radians/second.

The engine initializes a separate working state from the legacy model's
observed geometry. It preserves legacy data and packages, and ordinary legacy
data/motion edits no longer discard this separate state. Rebuilding the model
or restoring a package creates a new geometry state. The geometry state and
clock survive pause and tool switches in the current page; they are not yet a
durable geometry archive across full application reloads. The existing Merkle
package continues to represent the legacy data model. For valid older geometry
outside the unit-ball/center bounds, the view explicitly creates a uniformly
scaled copy and labels its factor. The source archive and coordinates remain
unchanged. Camera bounds and unit-volume guides follow the selected view.

Both the displayed points and matrix capture use the same Float32 snapshot
arrays. Motion channels are measured from two observations 1/120 s apart,
including inverse-frame reconstruction of local positions; no expected output
or stored symbolic answer supplies the features. The fixed feature definition
is:

| Channels | Observed quantities |
|---|---|
| 0–2 | Local XYZ |
| 3–5 | Reference-relative world XYZ / 8 |
| 6–8 | World velocity / 32 |
| 9–11 | Cloud center / 8 |
| 12–20 | Cloud orientation frame, nine components |
| 21–23 | Local velocity / 8 |
| 24–29 | Local coordinate squares and XY/XZ/YZ products |
| 30–31 | Normalized world speed squared and local/world dot product |

The operator is `W[i,j]=phi[i]·phi[j]`, and `W x=F(Fᵀ x)`. It now admits
relations beyond rank three, with rank at most min(N,32). This is still a
structured rule with correlated entries, rather than an arbitrary independently
trained N×N matrix. The existing 16-neuron learned AI remains separate; no LLM
or pretrained model was added. Precision/noise calibration for arbitrary new
volume configurations is a further task; a Float32 state count is not a measured
independent information capacity.

**RÖRELSESTEG + CPU** advances the geometry clock and calculates the resulting
operator. **STARTA DATOR · CPU/GPU** repeatedly advances by 1/60 simulation second
and executes one verified matrix-vector job before admitting another. The MAX
loop yields input events without imposing the display's 60 Hz target as a work
limit. Its explicit wall-time budget is 1–60 s (default 10); pause finishes the
admitted job, while hidden/deactivated views and cancel stop admission and
discard late results. Steps count actual geometric advances, batches count
completed verified jobs; a cancelled step need not yield an accepted result.
There is no queued history or idle computation after pause/budget expiry.

Matrix-v2 packs canonical finite Float32 features/input as bounded base64.
Admission allows up to 8,192 points × 32 channels and a 2 MiB v2 request. Older
protocol size limits remain. Three GPU dispatches reduce each feature channel,
finalize shared moments, then compute the N outputs, using O(ND) work/storage.
Independent native Float64/tree audits and frontend checks cover every output;
the 128-point dense UI check remains separately scoped. Generic full-rank32
fixtures and real geometric fixtures with rank above three verify that this is
more expressive than the previous world-only rule.

An actual AMD RDNA2 test at 8,192×32 used 1,151,280 explicitly requested GPU
buffer bytes. Submission/completion took 3.7 ms, native verification 442.16 ms,
and controller total 613.87 ms. These single-case measurements expose the audit
cost; they do not establish an optimized-native speedup, energy gain or RTX4060
utilization target. Pure GPU timestamps remained unresolved. The native Qt
2,304-point test also exercised repeated GPU jobs, movement, pause, renderer
identity, equal positions with different motion, legacy-data preservation and
large-archive copy normalization. Sparse selected-point trails observe actual
past positions without retaining particle history. Camera-only frames reuse the
current geometry, and auxiliary bounds cannot hide edited cloud trajectories.

All 128 affected geometry/operator/backend/workbench/dashboard/Qt checks pass;
patch-marker checks and explicit hardware/visual probes are additional. Scoped
measurements, reproduction commands, exact source versions, review fixes and
owned scratch cleanup are recorded under `hierarchicalGeometryUpdate` in the
existing `knowledge/research/game-engine-cloud-gpu-2026-12-03.json` receipt.

## Implicit all-point relation operator — 2026-12-03

Original intent: positions and motion inside and between the nine clouds should
carry information and implement computation, eventually supporting AI inside
the virtual computer. This iteration implements an explicit mathematical
operator over those same observed positions, rather than allocating a weight
for every pair. It is a foundation for further learning work; the existing
trained 16-neuron AI remains available separately.

**MATRIS** captures the Float32 world positions that feed the Three.js point
attribute and subtracts the central cloud's observed center (first cloud for
the grid layout). A capture pauses display motion and records its simulation
time and source. No phase labels, expected answer or trained prototype supplies
the matrix values. Every point participates within and across clouds:

`W[i,j] = p[i] · p[j]`, including the diagonal, and `W x = P (Pᵀ x)`.

The operator supports 1–8,192 points. Cell queries read individual entries;
CPU and actual WebGPU paths return all N outputs without a dense allocation.
The GPU performs three dispatches: workgroup partial reductions, one final
three-moment reduction, then one output dot product per point. State and work
are linear in N for this rule. A moving point can change its row and column;
rotating one cloud changes cross-cloud relations. A shared rigid rotation of
the complete centered installation preserves this Gram matrix. Geometry motion
does not guarantee a distinct value in every individual relation.

The N² entries are derived, correlated values: rank is at most three. They are
not N² independently learned parameters. A finite state space with S choices
contains at most log₂(S) independent bits; counting possible configurations or
pair combinations does not multiply usable memory or LLM capability. The UI
reports existing symbol-code bits and their corresponding combination exponent
separately from matrix entries. Conditional rotor-state counting remains a pure
helper, not a measured capacity claim about captured Float32 positions.

Requests require canonical finite Float32 coordinates (absolute value ≤16) and
inputs (absolute value ≤1). The CPU uses Float64 accumulation. The GPU uses a
bounded Float32 reduction; independent native and frontend audits check every
output against magnitude-aware absolute forward-error bounds. The native audit
also reproduces the reduction tree and checks the final dot product against
the returned moments. Cancellation, subnormal handling and large opposing
terms are covered. Unresolved GPU timestamps are null, never zero-cost claims.
**KONTROLLERA DELMATRIS** separately materializes at most the first 128 points;
its displayed source/time and scope do not imply a dense audit of the full N²
matrix. Recapture/invalidation clears old cell labels; retained completed
outputs identify their earlier capture.

An 8,192-point hardware case represents 67,108,864 derived entries using 197,064
explicit GPU buffer bytes, including staging, partials and timing buffers. The
scoped AMD RDNA2 run measured 2.9 ms submission/completion and 187.7 ms controller
total including independent verification; pure GPU time was unresolved. These
are single-case observations, not a speedup over an optimized native operator.
The Qt/native integration's 2,304-point all-ones case measured 2,233.6 ms whole
job time including cold runtime/bridge, versus 19 ms submission/completion and
71.9 ms native audit. The distinction matters for end-to-end usefulness.
Packed XYZ/input/output byte measures exclude JS/JSON containers, browser and
scene memory. Matrix jobs release their own device/buffers and preserve the
other resident arithmetic, dynamics and learned AI sessions. No idle matrix
jobs run and no full application restart is performed by this update.

Reproduction commands, exact source versions, numerical errors, affected tests
and owned-profile cleanup are recorded under `implicitMatrixUpdate` in the
existing `knowledge/research/game-engine-cloud-gpu-2026-12-03.json` receipt.

## Bounded work-motion presentation — 2026-12-03

The user requested visible point/pattern changes while computation runs, with
low presentation cost. The new **Arbetsrörelse** checkbox controls a separate
sparse marker overlay. The canonical positions, learned weights, geometric
reader and GPU requests remain unchanged. Pending work pulses at up to six
canonical points; it never invents changed state values. After verified recall,
the overlay interpolates prior neuron state → submitted stimulus → verified
result. Training shows verified old/new weight endpoints; it does not claim that
the CPU reference's per-example updates were measured GPU intermediate states.
The short replay is labelled in the scene and distinguished from busy work.

`RelationCloudWorkMotion.js` keeps fixed buffers and one replaceable transition,
with at most 64 markers and 480 ms duration. There is no replay queue, own timer,
extra forward pass or GPU-compute request. Working pulses draw at most 12 Hz;
transition-only frames at most 30 Hz, respecting lower display targets. Those
frames bypass legacy geometry/shell updates and full dashboard refresh. Label
properties change only when their visible value changes. The overlay adds at
most one graphics draw call. It stops on idle expiry, explicit cancel/reset,
disabled/reduced-motion, tool exit, hidden window or deactivation.

The fixed helper buffers use 1,152 bytes, marker vertices 768 bytes, and the one
active direction table 2,880 bytes: 4,800 explicit typed-array bytes. GPU graphics
copies, renderer/browser objects and full-scene drawing add cost. The isolated
Qt probe measured 42 overlay advances at about 1.0 ms total JavaScript update
time; mixed full-frame averages were approximately 6.45 and 2.67 ms and include
other rendering/submission work. These are scoped observations, not GPU-energy
measurements. The same probe observes actual marker displacement, no canonical
model/readout/counter/root changes, two motion-only frames without geometry
updates, unchanged buffers after repeated jobs, and zero extra AI-compute jobs.
Actual GPU/native continuous/AI integration also passes. Compact commands,
source versions, sample scope and cleanup live under `workMotionUpdate` in the
existing `knowledge/research/game-engine-cloud-gpu-2026-12-03.json` receipt.

The user also clarified scaling beyond the initial 16×16 test. Current AI has
272 geometric slots: 256 stored weight entries plus 16 neurons. If 2,048 rotors
represent neurons, an all-pair matrix has 4,194,304 ordered entries, not a
million-by-million collection of independently stored weights. An implicit rule
`W[i,j]=f(i,j,rotor_state)` can define a much larger matrix without storing every
entry; its trainable degrees of freedom remain those of the stored rule/state.
For example `cos(theta_i-theta_j)=c_i*c_j+s_i*s_j` gives a large matrix from two
vectors, with rank at most two and a cheap factored matrix-vector operation.
Other rules can have different expressive properties; large entry count alone
does not establish the capability of a trained language model. Factorization
is relevant research, including [LoRA's low-rank weight updates](https://arxiv.org/abs/2106.09685),
whose frozen base model is additional. No large-matrix learning implementation
is claimed by this visualization update.

## Continuous virtual execution and learned neural memory — 2026-12-03

User intent for this stage: run the virtual computer continuously and develop
AI inside that computer. The user explicitly rejected connecting a separate
local language model behind the visualization. This stage therefore adds an
executing, trainable associative network whose learned parameters and neuron
states are geometric codewords. No model provider, pretrained weights or model
download participates. A large language model and datacenter-scale capacity
remain development goals; the implemented first AI is a small neural memory.

### Continuous execution

**DYNAMIK → KONTINUERLIG · CPU/GPU** continues from the latest verified state.
Each finite block advances at most 128 real logical ticks, independently of
the display clock. A separate bounded head retains the latest audited block;
the world-coordinate view publishes at most ten snapshots per second and
always publishes the final admitted state on pause or budget completion.
Reported ticks/point updates are executed transitions, including transitions
in a stable state. They are not independent useful answers or rendered frames.
The 60 Hz target remains a display limit. The renderer can publish new geometry
while computation holds the edit lock.

Dynamics-v2 adds `resume:boolean` to the finite rotor request. A separate GPU
device, ping-pong buffers, compiled pipelines and parity survive between blocks.
The first request uploads seven input arrays; matching resumed blocks upload
none and report zero adapter/allocation/compile/upload time. Both native and
frontend checks audit every block. The native owner independently checks the
last checkpoint, static rule, run/upload counters and cumulative ticks. A lost
or mismatched checkpoint fails explicitly rather than restarting from initial
conditions. Existing stateless v1 comparisons and arithmetic/hash behavior stay
available.

PAUSE finishes the admitted block and retains its verified state. Cancel, hidden
tool/window, app deactivation and page exit stop scheduling, reject late output
and release owned resources. The visible drift budget is 1–600 seconds, default
300. Existing native limits remain: 60 seconds idle and 600 seconds total per
owned runtime. A dynamic resume after expired residency stops clearly with the
verified CPU checkpoint preserved. A subsequent explicit start can upload that
checkpoint into a new owned runtime. No unattended background loop is added.

### First 16-neuron AI inside the cloud state (retained legacy model)

The first model follows [Hopfield's associative neural-memory principle](https://pmc.ncbi.nlm.nih.gov/articles/PMC346238/).
Its 272 angle slots contain a 16×16 weight matrix and sixteen neuron states.
There are 120 independent symmetric off-diagonal connections: the two matrix
halves are retained explicitly and the sixteen diagonal entries stay zero.
The matrix is not 256 independent relationships or an additional memory gain.
A weight `w` is encoded by angle `180+w`; neuron bits use angles 0/180.

Training examples update weights through signed Hebbian outer products, with
at most 32 accumulated examples. Training rotates the weight codewords. Recall
receives only those learned geometric weights and a sixteen-bit stimulus;
no training examples or expected prototype are included in a recall request.
Each asynchronous sweep updates the sixteen neuron states sequentially from
their weighted relationships, preserving the previous bit on a tied field.
The displayed output is read from the same world coordinates sent to WebGL.
Every weight angle and neuron bit must also survive the existing reference-frame
projection/readout before the held model copy is replaced.

`RelationCloudAI.js`, `RelationCloudAIGPUKernel.js` and the independent native
`backend/game_engine_cloud_ai.py` specify/audit the same finite learning and
recall rules. GPU learning and recall retain a separate model device/buffer;
arithmetic, dynamics and AI checkpoints coexist without overwriting each other.
The resident model is 1,088 bytes and its lookup table 2,880 bytes, 3,968 explicit
resident bytes total. Per-job training/stimulus/projection/readback buffers add
7,936 bytes for three-example training or 7,748 bytes for recall, then are
released. CPU geometry copies, browser/driver/pipeline storage and other cloud
buffers are additional.

The **AI** tab provides editable examples, input/output 4×4 grids, CPU/GPU
training/recall, model reset and an explicit **STARTA AI · GPU** service. The
service retains the learned model and consumes a queue of at most eight new
stimuli. An empty queue waits without extra inference, sweeps or response-count
increments. Pause retains learned weights; leaving the tool cancels pending
work. If native admission explicitly reports an expired AI state, the service
can reload the exact verified model once, reporting that new upload. Other
errors are not silently retried. Service elapsed time freezes on pause/cancel.

### Verification and limits

The default three orthogonal patterns recover all 408 unseen one-/two-bit
corruptions in both JS and independent Python checks. An untrained model fails
the same task, and a tested spurious attractor demonstrates that arbitrary
inputs or larger memories are not guaranteed. Learned weights are not replaced
by a nearest-example lookup. Actual AMD RDNA2 / Chrome 158 audits verify GPU
training, six corrupted inputs, incremental learning, zero resumed model-state
uploads, stale/missing-state rejection and coexistence with hashes and exact
arithmetic inverse. GPU timestamps for these tiny AI jobs are below the
reporting threshold; no acceleration or energy ratio is claimed.

Resident dynamics hardware checks cover odd blocks 3+5+7 and exact equality to
15 uninterrupted ticks, with uploads 7/0/0. Actual Qt/native integration also
verifies rendering while busy, pause/resume, hidden cancellation, learned
world-coordinate readout, waiting-service behavior and unchanged legacy
payload/root. Desktop/narrow visual QA preserves the full workspace. Compact
commands, source versions, actual outcomes, cleanup and remaining scope are
under `continuousAIUpdate` in the existing
`knowledge/research/game-engine-cloud-gpu-2026-12-03.json` receipt. Main was not
restarted during this coherent update; loaded-patch acceptance follows the
user's next normal restart.

## Executed coupled motion in the dashboard — 2026-12-03

The original goal remains computation through relative geometric state and
motion. The new **DYNAMIK** tool connects an explicit interacting rotor engine
to the existing flat relation-cloud dashboard. This replaces independent
analytic animation with neighbor-dependent updates for this experiment; the
stored data-cloud tools keep their existing behavior and contents.

`RelationCloudDynamics.js` specifies one bounded discrete model. State consists
of integer angles, 0–359 degrees. A canonical integer sine/cosine lookup table
provides a rotor's direction. Each executed tick computes a signed cross-product
torque from other rotors and advances the angle by whole degrees. The step
count is independent of seconds and of the 60 Hz display target. CPU work yields
between bounded chunks for cancellation; GPU work executes all ticks with no
host transfer between them. There is no claim of light-speed propagation.

The logic example uses 45 rotors: pinned input/reference directions and a
directed graph of three-neighbor couplings. The repulsive torque rule implements
a programmed NAND network, including a four-bit ripple adder. No ADD opcode,
operand pair, truth table or expected answer is sent to the updater. Decoding
uses only relative observed directions and public output wiring. Ordinary
addition is consulted afterwards as an external correctness oracle. This
model is not claimed to be reversible or erasure-free.

The field example uses the configured clouds and point counts: by default nine
groups of 256 rotors, 2,304 total. Every group has a signed nonzero coupling to
every group. A direct path sums every ordered point pair. The grouped path sums
each group's integer direction vectors once per tick, then applies the same
weighted torque from those aggregates. Distributivity makes these paths exactly
equivalent for this cloud-block-constant coupling rule. Both execute every
logical tick; the contraction reduces work per tick from quadratic pair sums
to group sums. It is not a result for arbitrary spatial forces or arbitrary
programs. Couplings currently act on rotor directions, not on all XYZ body
degrees of freedom. Existing cloud spin/orbit poses serve as frozen coordinate
frames while this experiment runs.

`RelationCloudDynamicsView.js` projects executed rotor coordinates into the
existing volumetric slots. Logic uses 45 actual points distributed over the
clouds; fields use all configured rotor points. WebGL and coordinate readout
share the same world-position buffers. The reader reconstructs local directions
from those positions and three observed markers per cloud; it does not read
retained angles, layout radii or answers. Graph lines represent actual logic
dependencies, while field lines show aggregate direction vectors. Changes are
published only after validation. The separate payload, Merkle root, archive
format and inverse symbol-program history are preserved.

Coordinate scales are restricted to 90, 180 and 360 because coarser rounded
lookup vectors alias distinct integer angles. Projection also rejects layouts
whose Float32 precision cannot distinguish the supported directions. A very
small imported radius near a very large world-coordinate origin must fail
explicitly rather than silently hide a logical degree of freedom. Readout noise
is synthetic noise in the reconstructed normalized local plane, followed by
cell rounding; it is not measured physical noise or a whole-volume memory test.

`RelationCloudDynamicsGPUKernel.js` runs the same integer rule in WGSL. The
strict native protocol allows only dimensions, initial geometric state, links,
pins, rates, weights and bounded step settings. Python independently checks
every returned angle and projected coordinate; the frontend checks again
before publishing. Temporary dynamics buffers/device are released after a job.
The owned Chromium runtime can persist, and existing arithmetic state on a
separate retained device survives a dynamics/hash/inverse sequence.

Timing distinguishes GPU timestamps, completed GPU sequence wall time, browser
job/transport, independent backend/frontend audits, and the complete frontend
job through world projection and observed readout. The later WebGL frame has
its own telemetry. Typed state, retained data and renderer attributes are
component byte counts, not a process-wide memory measurement. No energy or
RTX 4060 utilization result is claimed.

The isolated hardware audit on AMD RDNA2 / Chrome 158 verified all 256 four-bit
operand pairs in two 128-case batches, with 45 rotors and 2,048 actual steps.
GPU sequence timestamps were 3.867 and 2.753 ms; the separate Python audits
took approximately 5.2–5.5 seconds and dominated total cost. These results prove
the tested motion/readout behavior, not faster ordinary addition. Full dashboard
and default-field integration results, exact commands, current source versions
and scoped cleanup totals are recorded under `dynamicsEngineUpdate` in the
existing `knowledge/research/game-engine-cloud-gpu-2026-12-03.json` receipt.
Earlier sections below describe the preceding stages and their limitations.

Final actual dashboard integration uses 2,304 rotors and 128 ticks on that
adapter. All angles/coordinates match the independent native audit, and direct
and grouped final world readouts agree exactly. In the last single comparison:

| Scope | Direct pairs | Grouped fields |
| --- | ---: | ---: |
| GPU sequence timestamp | 38.207 ms | 2.228 ms |
| Completed sequence wall time | 55.0 ms | 5.2 ms |
| Client job including native audit/transport | 1,156.5 ms | 288.5 ms |

The direct job had a colder adapter than the grouped job. These client times
therefore do not establish an algorithm-only end-to-end ratio. Both temporary
GPU allocations were 104,720 bytes, including staging/projection/metadata; no
quadratic pair table is retained. The field contraction cuts evaluated pair
work, rather than adding independent state capacity. Earlier comparable
timestamps varied (49.218 / 0.524 ms, the latter below the reporting threshold),
so these are scoped run observations, not a statistical benchmark. The final
199 distinct cloud checks pass, with affected modules rerun after review fixes;
desktop/narrow visual QA and actual native dashboard integration also pass.

Normal Main restart acceptance is verified on 2026-12-03 (19:41 UTC). The user
restarted the application and the loaded title marker reports 052. Visible
pointer input in that Main process ran the 45-rotor GPU logic example for 2,048
steps: geometric readout 12, margin 1.0000, GPU PASS. The default 2,304-rotor,
128-step GPU comparison also reports exactly matching final angles and GPU
coordinates. Its displayed timestamps were 40.174 / 0.721 ms; the second was
below the reporting threshold, so no ratio was reported. This confirms the
loaded workflow through its existing validation/display path; it is not a new
independent raw-buffer audit or statistical benchmark. The result remains
visible. Only timestamped RAM screenshots were inspected; no images were saved.

## Session alignment and primary-source audit — 2026-12-03

Original user intent: the virtual geometry should be the computational state,
and the evolution of relationships among cloud/point positions should carry out
the computation. This includes relationships within and across all nine volume
clouds, configurable spatial precision tested against noise, integer-degree
angular resolution, and a headless engine whose throughput is independent of
the display refresh rate. The user explicitly rejected interpreting one degree
of resolution as one degree per second. They also proposed multiple compilation
layers that turn large virtual transformations into compact physical GPU work.
The 10–15% RTX 4060 load target and datacenter-equivalent capacity are hypotheses
to measure, not established properties or an implemented execution budget.

What we discovered before the integrated dynamics update above: product geometry, payload storage and interaction computation
must be distinguished. `RelationCloudMath.positionsAt()` still evaluates each
point's independent analytic phase trajectory. `RelationCloudData` still performs
explicit integer ADD/SUB/XOR. The isolated 45-node phase proof contains genuine
neighbor-dependent evolution and geometry-only answer readout, but is not yet
the product engine. We built more geometry, persistence and measurement than
integration of that core. No new claim of a completed relations computer follows
from additional moving spheres or finer cell labels.

`RelationCloudCells.js` is now a separate, renderer-free calibration codec for
actual integer cell-center codewords q/R inside the unit ball. It stores only
materialized sample points and supports public logical step indices and integer
degree increments. Its reader uses observed positions/reference markers, not
retained labels, and its noise probe compares the recovered cell triples. The
eight tests pass, including 27,648 moving-pose cell readouts. This module is not
loaded by the product view and is not an interacting computation engine or a
persistent arbitrary-cell payload format. Closed-form access to a large step
index does not establish that skipped transitions executed. At R=360, a direct
cube index spans 721^3 addresses (29 bits); the earlier 28-bit sphere figure
requires a compact ranking that has not been implemented. Cell counts from
4*pi*R^3/3 are estimates with boundary effects.

Primary research reviewed for the original goal:

- [Fredkin and Toffoli, Conservative Logic](https://www.cs.princeton.edu/courses/archive/fall06/cos576/papers/fredkin_toffoli82.pdf): positions, paths and collisions implement logic in the idealized billiard-ball model.
- [Menon and Sinha, coupled relaxation oscillator logic](https://arxiv.org/abs/1405.2789): coupled spatiotemporal evolution can realize NAND in a model.
- [Li et al., coupled VO2 devices](https://www.nature.com/articles/s41467-024-49925-3): physical thermally coupled oscillators demonstrate logic; these device results are not GPU simulation results.
- [Böhle, Kuehn and Thalhammer, efficient Kuramoto integration](https://arxiv.org/abs/2102.07167): common and localized order parameters reduce work for structured all-to-all/community interactions.
- [Greengard and Rokhlin, particle interactions](https://statistics.uchicago.edu/~lekheng/courses/302/classics/greengard-rokhlin.pdf): hierarchical multipole fields reduce specified long-range interaction work at controlled accuracy.
- [Lin et al., diffractive optical networks](https://arxiv.org/abs/1804.08711): designed geometry and real wave propagation implement selected learned functions; not simulated-light hardware acceleration.

The shared-field direction is particularly relevant to the user's intuition.
For sinusoidal phase interactions with uniform or cloud-block-constant weights,
the aggregate effect of all points can be evaluated from per-cloud sine/cosine
sums without storing a pair table. A RAM-only check for 9x256 phases agrees with
explicit evaluation of 5,308,416 ordered terms to below 8e-16 absolute error in
two one-step double-precision cases. Moving one phase changes every computed
node response in those cases. This is a limited algebraic identity check, not
a long-trajectory, arbitrary-3D-interaction, GPU or universal-computation result.

Aquarius was inspected through its [research ledger](https://aquariuslab.org/research),
[repository](https://github.com/aquariuslab/aquarius),
[CUDA kernel](https://github.com/aquariuslab/aquarius/blob/main/engine/runtime/kernels/cuda/stacked_capacity_resident.cuh),
[STACKED receipt](https://github.com/aquariuslab/aquarius/blob/main/engine/runtime/receipts/STACKED-CUDA-V2-023.json)
and [capacity receipt](https://github.com/aquariuslab/aquarius/blob/main/engine/runtime/receipts/FIXED-COST-CAPACITY-020.json).
Its literal path uses decoded geometric channels in the data dependency; its
fused path directly updates a contracted representation and optionally
materializes/audits coordinates. Effective modular deltas and precomputed
composition can represent a very deep transformation with little kernel work.
It was too categorical to imply that every virtual intermediate step must
always be simulated separately: exact composition can preserve an endpoint
without visiting each intermediate state. Such skipped logical depth is not
the number of executed general-purpose operations.

The project's own published STACKED fused row for 1,048,576 T4 elements is
0.4902 ms, versus 2.0445 ms bit-sliced native and 0.2641 ms algebraic native.
It explicitly distinguishes logical depth from hardware speedup. These are
source-reported kernel timings, not independently rerun evidence. The capacity
receipt likewise limits its matched-native advantage and separates modeled
memory ceilings from observed concurrency. No RTX 4060 target result follows.
No Aquarius code was installed or executed, and the Lean proofs were not rebuilt.

Using gg-live-eyes, the public 74.071-second X video was visually sampled at
0–2, 24–26, 50–52 and 68–70 seconds (50 frames/interval at 25 fps), plus a detail
frame near 68.4 seconds. The observed moving loops, cavity assemblies and
changing camera views are consistent with the displayed geometry. No audio or
full-video coverage was claimed, and footage alone does not establish the
underlying computational dependency or throughput. Images remained in RAM.

Proposed acceptance for the next implementation, not a new agreement about a
specific physical law: encode inputs as observable relations; use one specified
coupling rule; show that changed relations alter subsequent evolution and its
answer; decode only from geometry; compare literal and contracted paths where
equivalence is established; measure useful answers, error, memory and complete
cost against a similarly optimized native baseline. Render the same state that
the engine reads. Hashes/Merkle DAGs can identify/reuse that state but do not
create extra computation or replace its retained information. Arbitrary
all-pair comparisons do not yet define an all-pair interaction law.

This audit and isolated calibration do not change loaded patch 051 or restart
Main. Curated source versions, commands, scoped probes and visual intervals are
under `sessionAlignmentReview` in the existing research receipt.

## Nine volumetric clouds with relative motion — 2026-12-03

The user extended the original model: eight clouds around a ninth reference,
points throughout each volume, and both clouds and points moving relative to
one another. They also identified readout noise as a limit on useful resolution.
The desktop view now defaults to nine 256-point volume clouds. Legacy grid/shell
geometry remains selectable; the core's legacy defaults and v1 roots are stable.

Each cloud has independent X/Y/Z Euler-angle rates for body rotation and orbit
around the central cloud. The central position stays fixed, but its body and
points can rotate. Each point also keeps its own phase and codebook rate; its
local cylindrical radius/height specify a position inside the unit ball. These
are bounded analytic trajectories, not unrestricted point motion or a physical
force simulation. The new view does not integrate the earlier coupled arithmetic
proof: existing ADD/SUB/XOR still use the existing explicit program backend.

`posesAt()` supplies one consistent pose to points, all reference markers,
shell guides, center links and trail samples. A selected pair can span any two
clouds. Displacement and distance are derived from a shared coordinate snapshot;
no all-pair table is stored. Revision-aware snapshot reuse prevents stale pair
readouts immediately after edits. Duplicating imported geometry rebuilds shell
radii and conservative orbital/culling bounds as well as point buffers.

At 2,304 points the model has 2,653,056 unordered pairs: 293,760 within clouds and
2,359,296 between clouds. One point participates in 2,303 pairs. A rigid cloud
rotation preserves its internal distances; independent point motion can change
them. Pair counts are derived relationships, not independent stored bits. If
each point had P independent discrete positions, the upper bound would be
P^2304 point configurations, not the pair count raised to a position count.
Cloud/local coordinates and global poses must be counted without redundancy.

Motion is authenticated by `gg.relation-cloud.manifest.v2`, retaining exact
Float32 spin/orbit arrays and the central-cloud index. Legacy manifests, content,
bundle and compact archive formats remain accepted. CPU/GPU hash diagnostics
recognize either manifest. Full/compact restore and the Python local store
retain the same future geometry and data; motion edits change the root.

Default model typed arrays occupy 44,496 bytes, including 216 motion bytes and
6,912 verification-label bytes. One coordinate snapshot plus its pose cache is
28,404 bytes. Renderer buffers, bounded trail-pose caches, JavaScript objects,
driver/browser memory and saved bundles are additional. A descriptive warmed
Node probe measured 0.09218 ms median per position update over 32 batches of
60 frames. It excludes drawing, decoding, hashing and all-pair enumeration and
does not establish a GPU/native-computation speedup.

A finite synthetic noise probe uses points AND frame markers with IID Gaussian
coordinate noise, two snapshots 0.25 s apart, two times and four seeds per row.
At sigma 0.0001, phase6 (64 phase levels, eight coded bits/point including rate)
has zero bit errors in 8/8 trials; phase12 (4,096 levels, 14 coded bits/point)
has errors in all eight trials, totalling 1,912/258,048 checked bits. At sigma
0.001, phase6 has three bit errors and six clean trials; phase12 has 32,663 bit
errors and no clean trial. Both pass without added noise. Interior points with
small perpendicular radius have less angular margin for the same absolute
coordinate noise. These results concern this decoder and finite trials, not
physical channel capacity, extra radial/height payload, or an error-free guarantee.

The coherent regression passes 122 checks, followed by 26 backend/lifecycle
checks and three loaded-patch/context checks (151 distinct tests). A final
focused real-Qt volume scenario verifies the additional copied
geometry bounds regression, visible XYZ editing, cross-cloud pair observations,
data readback during motion and save/browser destruction/reload. The independent
review's stale-observation and copied-bounds findings are fixed. Installed Chrome
158 visually renders the complete local dashboard and central volume model;
the initial offscreen Qt window capture did not capture its embedded texture
and was not accepted as visual evidence. Screenshots/profiles were removed.

Current commands, source versions, synthetic-noise probe source, scoped timings
and cleanup results are under `volumeMotionUpdate` in
`knowledge/research/game-engine-cloud-gpu-2026-12-03.json`. This is one coherent
program update. Main was not restarted; loading patch 051 in the user's normal
Main remains acceptance after a normal restart. Earlier sections below record
their respective source versions and do not describe the new view as frozen.

## Motion as computation: isolated phase-network proof — 2026-12-03

The user clarified the original goal: information is carried by relationships
between cloud points, and changes in those relationships perform the computation.
The earlier storage/hash load tests did not establish this. In the existing app,
point motion is analytic and independent, while ADD/SUB/XOR are explicit integer
instructions. That product implementation remains unchanged in this experiment.

The chosen test model is a programmed, sparse, directed phase network. Each
unpinned point follows one generic rule over its three linked neighbours:

`dtheta_i/dt = -sum(sin(theta_j - theta_i))`.

Bits are phase 0 or pi relative to an observed reference point. Two signal links
and a pinned zero bias give a repulsive NAND relation. Nine such relations form
a full adder; a fixed four-bit ripple graph has 45 points, including 36 evolving
points and nine pinned input/reference points. The topology encodes the program.
This is an experimental design choice, not an agreed final architecture or an
all-pairs cloud finding its own program. The test uses binary phase states;
ternary encoding and reversible dynamics have not been implemented here.

Every operand pair uses the same graph, generic shader, nonbinary gate seeds,
dt and 2,048 ticks. Seeds depend only on node index and a fixed experiment seed,
not on operands or expected answers. Exactly binary wrong starts can remain
stationary, so initialization and finite settling are part of the tested model.
Inputs are pinned; changing inputs during a run was not tested.

The GPU receives only links, pinned flags, initial phases, dimensions, dt and
tick count. It receives no arithmetic opcode, expected result or output wiring.
After integration, a separate GPU pass projects phases to xyz positions. A CPU
reader decodes the observed relative xy directions with a confidence threshold;
only then does an independent CPU addition check the result. Stored phase labels
are not used as a readout shortcut. CPU state is Float32 with JavaScript double
intermediates; WGSL uses f32. Equal decoded answers do not establish identical
trajectories.

The final actual-GPU check uses installed Chrome 158 and AMD RDNA2, with fallback
adapters rejected. All 256 pairs from 0..15 produce the correct five-bit sum,
including carry, at each tested global phase offset (0 and 0.37 radians):
512 connected cases, zero mismatches, zero unsettled outputs. In particular,
7 + 5 is read as 12 from the final positions. Two negative controls each have
all 1,280 output points unsettled: replacing the couplings by self-links, and
reading the connected graph after only one tick. These establish dependence on
coupling and evolution for these cases, not robustness to arbitrary noise,
initial states, rotations or larger programs. The affected 25 tests pass; a
fresh independent review found no material correctness issue.

The 256 simultaneous cases materialize 11,520 point states. Each connected run
contains 23,592,960 node update slots and 56,623,104 neighbour sine evaluations.
GPU integration timestamps were 4.063232 and 3.801088 ms in this run; projection,
startup, compilation, upload, readback and host verification cost extra. There
is no matched native-addition benchmark, throughput advantage or energy result.
Explicit GPU buffers total 369,408 bytes, excluding driver/runtime allocations;
there are no host transfers between ticks. All buffers and the owned browser
profile are released. The final proof reclaimed 10,275,989 logical scratch bytes.

This validates a bounded model in which relationships encode logic and their
motion produces a readable answer. Its numerical updates are still physical
GPU work. Relationships derived from stored states do not add independent free
memory, and the dissipative finite-precision rule is not bit-exact reversible.
No datacenter-equivalent capacity or physical optical/water device is established.

The proof is in `tests/test_game_engine_cloud_phase_dynamics.py`,
`tests/test_game_engine_cloud_phase_gpu.py` and
`tests/fixtures/RelationPhaseDynamicsProbe.js`. Exact reproduction commands,
source versions, controls, timing boundaries and curated results are under
`phaseDynamicsProof` in `knowledge/research/game-engine-cloud-gpu-2026-12-03.json`.
No coordinate dumps or browser profiles are retained. The isolated test has a
16,384-state cap; the product's 8,192-point cap is unchanged. All 1,055 backend/QML
product files match the prior catalog. Main, the existing 3D view and patch 050
were not changed or restarted; this proof is not yet a feature of that view.

Primary background: [Menon and Sinha, coupled relaxation oscillator logic
(2014)](https://arxiv.org/abs/1405.2789) and [Li et al., coupled VO2 oscillator
elements (2024)](https://www.nature.com/articles/s41467-024-49925-3).
They motivate investigating coupled dynamics; our phase rule is a separate
test model and does not inherit their physical-device performance claims.

## Load investigation with product code frozen — 2026-12-03

The user stopped the sequence of small releases/restart requests and requested
load testing of the existing engine. This investigation changes only optional
test reproducers, this documentation and the curated verification receipt.
All 1,055 backend/QML product files match the prior catalog. Main was not
restarted; defaults, limits, UI and on-disk patch metadata (050) are unchanged.

Four RAM-only capacity cases fill every cloud with deterministic payload bytes
that did not benefit from deflate compression. Five trials after warmup check
exact bytes/CRC and coded states at time 0 and 37.125. The read candidate shares
the same two Float32 observations and passes one cloud's observed coordinates
to the existing independent decoder. It never uses retained symbol labels.
The candidate is not integrated into the product.

| Existing configuration | Payload bytes | Model-array bytes | Read all, median ms | Shared-observation candidate, ms |
| --- | ---: | ---: | ---: | ---: |
| 8 x 256, phase6 | 1,952 | 39,360 | 6.06 | 0.91 |
| 4 x 2048, phase6 | 8,144 | 155,872 | 11.95 | 3.18 |
| 4 x 2048, phase12 | 14,288 | 155,872 | 11.52 | 3.47 |
| 8 x 1024, phase12 | 14,240 | 156,096 | 22.81 | 3.32 |

These are Node wall-time samples at time 37.125, with no rendering, GPU work,
archive packing or fixture creation inside the operation timers. Original and
candidate each check 240 noiseless payload reads with zero byte/CRC errors.
The candidate has identical seeded noise outcomes. Phase6 passes all 12 tested
frames at each sigma 0, 0.0001 and 0.001; phase12 passes 12/12 without noise,
4/12 at 0.0001 and 0/12 at 0.001. This is a finite synthetic noise probe, not a
physical channel-capacity result. More payload uses more memory; model arrays
remain about 10.9-19.2 times larger than packed coded bytes.

An optional actual-GPU Qt load test fills and reads the same full-capacity
payloads. It uses QEventLoop.exec to release the GIL as the real desktop does.
Both CPU and GPU timers have identical outer boundaries around complete awaited
packing calls. Records are uncached; the GPU device is warm for the reported
medians. Every decoded byte and root matches the fixture/CPU reference.

| Configuration | CPU full pack, median ms | GPU full pack, median ms |
| --- | ---: | ---: |
| 8 x 256, phase6 | 36.4 | 353.4 |
| 4 x 2048, phase6 | 89.4 | 402.1 |
| 4 x 2048, phase12 | 73.3 | 417.4 |

Three trials per case are descriptive. Cache-hot GPU-selected packs perform
zero actual GPU jobs. Qt rendering is SwiftShader; computation is actual AMD
RDNA2 in installed Chrome. Earlier QTest/GIL wait-loop measurements remain
historical fixture results and must not be used as a production baseline.
Changing the test wait primitive is not a product performance improvement.

The native profile isolates nine prebuilt canonical records (81,323 bytes) in
one GPU batch: about 1,085 ms cold and 43.15 ms warm median. A complete scratch
directory check takes 21.74 ms of that warm path; a normal QCoreApplication.exec
sample takes 40.46 ms total. Nested profile stages overlap and cannot be summed.
The current frontend also waits 150 ms before polling each hash job, and manual
edits release the GPU runtime. These are concrete future optimization targets,
along with redundant all-cloud readback; no control requirement was relaxed.

Exact commands and source versions are under `loadInvestigation` in
`knowledge/research/game-engine-cloud-gpu-2026-12-03.json`. The 24 affected
regression tests pass. Payload-identity and timing-boundary review findings were
corrected before the final hardware run. Only curated results remain; the final
native and corrected Qt profiles reclaimed at least 19,705,485 logical bytes.
Other owned test profiles were cleaned as well. No restart is required for this
measurement-only delivery.

## Incremental packing of verified cloud records — 2026-12-03

The user's Main screenshot confirms GPU packing working with the accepted flat
dashboard. The next step reduces repeated work on the same information. One
private record cache is shared by ordinary packing, GPU packing and package
preparation for local saves. Cache keys compare the complete canonical record,
including exact typed bits; they do not depend on a model identity or an edit
counter. Unchanged verified content and manifests therefore avoid new SHA jobs,
while edits remain visible even if a revision notification were missed.

`createPackCache()` in `RelationCloudMerkle.js` retains at most 64 records and
2 MiB of serialized canonical keys plus addresses by default. LRU eviction and
clear-generation fencing are bounded. The cache's frozen public handle exposes
only status and clearing; records cannot be injected into it. Identical cloud
records are deduplicated before hashing, even on a cold pack. Misses still use
the existing independent digest checks. Touches and new entries commit only
after the complete Merkle bundle is valid. Invalid callbacks or an interrupted
hash batch leave that transaction's retention unchanged.

For unchanged data, the compact archive can also reuse the last verified
package. This separate one-package memo compares the complete generated bundle
JSON and retains private source/archive strings within a 512 KiB serialized
limit. Every reuse parses a fresh copy. A different root rebuilds and validates
the compact archive through the existing path; returning to an older root can
therefore avoid GPU hashing while still performing CPU archive verification.
Local storage continues to validate its input before writing. Legacy addresses,
archive format, payload readback and program inverse history are unchanged.

**TÖM ÅTERBRUK** removes only these caches. It preserves current cloud data,
the displayed package, saved files, inverse history and retained GPU program
state. It is unavailable during work. The Merkle panel shows current serialized
cache bytes, new/reused node counts and actual GPU job counts. A separate chart
retains at most 32 completed pack wall times, including asynchronous waiting and
archive work. These durations do not enter the CPU-work graph. CPU/save and GPU
packing identify their selected backend; a fully reused GPU request is labelled
as reuse with zero new GPU jobs, including when a GPU is unavailable.

This trades bounded additional RAM for avoided hashing and transfers. Serialized
cache sizes exclude JavaScript object/string representation overhead; the model,
displayed package and GPU buffers remain additional memory. Warm packing still
serializes and validates current model fields, so no additional independent
storage capacity or general GPU throughput is implied.

The affected coherent regression passes 167 tests. Actual GPU integration covers
cold/warm packing, a point edit, a pose edit, reversion and program/inverse
interleaving, with the same roots, node addresses and recovered payload. Exact
current-source commands, stage counts, wall times and scratch cleanup are
appended as patch 050 in
`knowledge/research/game-engine-cloud-gpu-2026-12-03.json`. These measurements
compare different reuse states of the same packer, not GPU versus CPU arithmetic
throughput. Normal restarted Main acceptance of this update remains separate.

The final current-source hardware fixture uses two 128-point clouds on AMD
RDNA2. Its GPU hash-batch counts are 2, 0, 2, 1, 0, 2, 0 for cold, warm,
point edit, pose edit, reversion, changed program state and inverse-restored
state. Warm pack elapsed time was 2.4 ms versus 2,943.4 ms cold, including Qt and
native lifecycle waits; this is avoided work on retained data. Point/pose wall
times did not improve in that run despite fewer inputs. Nine retained records
occupied 28,110 serialized bytes plus a 12,881-byte compact memo, excluding JS
overhead. The final owned profile reclaimed 12,019,769 logical bytes; other
owned Qt profiles were also cleaned. Only the curated versioned receipt remains.

## Verified GPU SHA-256 for the same cloud addresses — patch 049, historical

The next step in the user's relational-cloud/Merkle direction connects real GPU
SHA-256 to the existing data format. **MERKLE → PACKA · GPU** hashes the current
cloud content records in one batch, then the manifest in a second batch. The
canonical sorted JSON, exact floating-point bit strings and domain prefix are
unchanged. CPU and GPU packing therefore produce the same node addresses, root,
deduplication and reconstructible archive. Ordinary packing and local storage
remain available through their existing controls.

`RelationCloudGPUHashKernel.js` implements SHA-256 in WGSL following
[FIPS 180-4, sections 5.1.1 and 6.2](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.180-4.pdf).
One invocation processes one message's padded blocks. A fixed shader reads the
batch length from the descriptor buffer, so content and manifest can reuse the
driver's compiled shader. The implementation is independently checked; this is
not a claim of NIST validation. The kernel reads actual GPU-produced digests and
compares every one with WebCrypto. The native controller independently compares
them with Python hashlib, and the Merkle packer rejects any digest that differs
from its existing domain-separated WebCrypto reference.

The new bounded request accepts 1–17 byte messages, at most 128 KiB per message,
512 KiB total and 1 MiB JSON IPC. The original program request remains limited
to 64 KiB. SHA preprocessing, canonical serialization and padding happen on the
CPU; inputs are uploaded and all digests read back. Two explicit input uploads
and one digest readback per hash batch are counted separately from cloud-program
transfers. Hash buffers are transient and destroyed after each batch. Their
reported bytes exclude retained program buffers, driver/compiler allocations,
browser memory and CPU copies.

The same bounded Chromium/controller session handles hash and program requests.
Hashing borrows a retained compute device when available and preserves its
working buffer, verified reuse signature and program counters. A hash-only
session reports a ready runtime with zero retained cloud-state bytes. Starting
a later cloud program retires the obsolete hash-only device. Idle/lifetime,
cancel, hide, unload and shutdown cleanup limits remain unchanged.

The packer snapshots every record before awaiting a backend and passes isolated
copies to it. Only a fully verified content batch, manifest and compact archive
can replace the displayed bundle. Wrong digests, cancellation between batches,
hidden views and changed models leave the previous bundle and inverse history
intact. GPU hashing and cancellation are explicit actions; no hash loop runs to
populate a chart. The existing flat 3D/dashboard layout remains intact.

Real AMD RDNA2 checks cover empty input, published short vectors, padding
boundaries, a 128 KiB message and a full 512 KiB/17-message batch. An actual
Qt/WebChannel/GPU integration interleaves program, content/manifest hashing,
inverse program and hashing again; CPU/GPU roots and every node address match,
the original Unicode payload returns, and the inverse program still needs no
new state upload. Exact commands, current-source identities, measured scopes,
cleanup and limitations are appended as the patch-049 update in
`knowledge/research/game-engine-cloud-gpu-2026-12-03.json`.

This establishes hash correctness and integration, not acceleration. Small
batches retain serialization, transfer, compilation and verification costs;
WebCrypto was faster than the GPU pass in the explicit long-message kernel
probe. Actual stage times and GPU timestamps are displayed separately. Energy
and steady-state throughput have not been measured. Normal restarted Main
acceptance remains separate from the isolated Qt integration checks.

The final coherent regression passes 158 checks. All three current-source
hardware probes pass with zero mismatches: kernel vectors, full-capacity native
interleaving and Qt end-to-end packing. The 512 KiB native batch preserved all
8,192 program words through hashing and inversion, with program uploads 1 then
0. The Qt test recovered every node address, original root and Unicode payload.
Only the compact versioned receipt is retained; the three final owned hardware
profiles reclaimed 31,525,143 logical bytes, and regular Qt scratch was cleaned.

## Retained GPU cloud state between programs — patch 048, historical

The next step toward the user's local relational-compute engine keeps the
verified main output in the actual GPU buffer between explicit program runs.
The flat dashboard and its 60 Hz display target remain intact. **KÖR · GPU +
SYNK** still reads back and verifies every output before updating the CPU copy
used by the scene, payload readback and Merkle archives. **FRIGÖR GPU** releases
the retained runtime without changing that copy or its inverse history.

`BrowserGpuRuntime` reuses the existing installed Chromium path and owns its
temporary profile, local compute page, loopback CDP connection and process tree.
The controller admits one operation at a time. It releases resources on cancel,
hide, unload, shutdown, error, 60 seconds without a program, or a ten-minute
session limit; an active operation also has a 110-second watchdog. Timers bind
to their operation/runtime so an old callback cannot close a new session.
There is no background compute loop. Lightweight residency polling does not
execute a program or return the stored words.

The kernel compares the complete requested words and dimensions with its last
verified state. Matching state needs neither a new device nor a GPU upload.
Changed words are uploaded before use. Manual CPU edits release the frontend's
cached session; every request is independently checked by the native scalar
reference and frontend geometric decoder. The inverse audit uses the same
state buffer, while a GPU-only backup preserves and restores the main output
for the next program. Two full readbacks remain per job. The backup increases
explicit buffer allocation to three times the state bytes, plus 32 bytes when
timestamp queries are supported; CPU and driver memory remain additional.

The UI reports actual retained bytes and whether the last run uploaded or
reused data. A small status probe clears residency after expiry. Failed cleanup
is reported as unverified and blocks admission of a new runtime. Cancellation
discards late output. Existing single-job circuit and relation experiments use
the same runtime through a wrapper that closes it after their finite job.

In a direct real-hardware controller check, four 2,048-point clouds (8,192 words)
passed forward and inverse programs with zero output, inverse and backend
reference errors on AMD RDNA2. Upload counts were 1 then 0, with one retained
32,768-byte state buffer and 98,336 explicit buffer bytes. The inverse recovered
every original word. These are bounded correctness and reuse checks; their cold
and warm elapsed times are not a general throughput or energy benchmark. SHA-256
and Merkle packing still use the host/WebCrypto path.

A current-source Qt/WebChannel/native/GPU integration check also passed: two
128-point clouds ran forward and inverse with upload counts 1 then 0, recovered
the exact Merkle root and Unicode payload, and preserved both after explicit
release. Adapter startup was 107.9 ms then zero; upload was 1.8 ms then zero.
Full client-job times, including Qt polling, were 2,140.4 and 491.1 ms. The
compute timestamps were below the one-millisecond comparison threshold.
The complete CPU request still crosses the local bridge/CDP on every run for
reuse validation; avoiding a GPU upload does not eliminate host transfers.

The affected scope contains 136 passing checks: a coherent 135-test run followed
by all 15 changed client/Qt tests after adding the final cancellation-recovery
case. Independent review's cleanup-retry findings were corrected. The first
isolated hardware UI attempts timed out because the test's QTest wait loop held
the Python GIL; a documented 2 ms test yield fixed scheduling without changing
the acceptance deadline. No production workaround was added. At least
37,559,344 logical bytes were reclaimed in four distinct measured hardware and
interrupt runs; regular Qt scratch was also cleaned. Only the compact versioned
receipt remains. Main acceptance of patch 048 follows normal restart.

The versioned resident-session verification is appended to the existing
`knowledge/research/game-engine-cloud-gpu-2026-12-03.json` receipt. Earlier
measurements below describe patch 047 and its former finite-worker behavior.

## Finite GPU programs on actual cloud data — patch 047, historical

After the user approved the flat dashboard, the next step moves the current
phase/rate words into actual WebGPU storage for ADD/SUB/XOR. Qt WebEngine's
secure local/HTTPS probes expose navigator.gpu but return no adapter on this
machine. The existing installed-Chromium compute runtime is therefore reused;
no package, browser, provider or persistent GPU daemon is installed.

The Program tool keeps the CPU action and adds **KÖR · GPU + SYNK**. The current
model, not a separate synthetic world, supplies up to 8,192 u32 coded values
and a validated 1–64-instruction schedule. One invocation owns one local point
index across all clouds, so dependent instructions remain ordered without
cross-invocation writes. One upload supplies one resident working buffer for
the complete program. Main output and a separate inverse audit are each read
once; there are no host transfers between instructions. Compilation may fuse
instructions; semantic update counts are not new physical compute capacity.

`RelationCloudGPUKernel.js` performs the real WebGPU work. The native finite
controller in `backend/game_engine_cloud_gpu.py` reuses the installed browser
runner, owns the outer temporary root, rejects overlapping starts and checks
every returned word against a separate scalar reference. Cancellation,
timeout, hide, unload and shutdown terminate the finite worker and discard
late output. Requests use a bounded owned temporary file and captured IPC;
payloads are not logged and temporary request/profile files are removed.

The frontend validates the requested input against geometric readback. On
success it checks all output words and a prospective geometric display copy
before committing anything. GPU inverse history preserves exact state,
including negative-zero Float32 exceptions. Incorrect, late and cancelled
outputs leave the model/history unchanged. The synchronized CPU copy remains
for rendering, readback and archives; the GPU buffer is released at job end.
This is GPU residence **during one finite job**, not persistence across clicks.
SHA-256 remains on the existing host/WebCrypto path; GPU hashing is not added.

The UI separates adapter/startup, compilation, upload, compute-pass timestamp,
completed compute wall time, readback, inverse audit and full client-job time.
Only actual synchronous CPU verification/synchronization enters the existing
CPU work chart. GPU timestamps below 1 ms do not support speed ratios. Explicit
WebGPU buffer bytes exclude driver allocations, pipelines, CPU reference/copies,
browser/IPC and application memory; no energy measurement is claimed.

Actual Chrome 158 execution on AMD RDNA2 (fallback=false) passed four dependent
instructions across four 2,048-point clouds: 8,192 checked words, zero output,
untouched-cloud and inverse errors. State occupied 32,768 GPU-buffer bytes.
The single GPU timestamp was 0.065536 ms (unresolved), while completed compute
wall time was 20.2 ms and readback 4.1 ms; startup and transfer dominate this
small cold job. A separate 3x129-point, 12-phase-bit hardware case passed the
tail workgroup and mixed dependencies. These are correctness/cold-job checks,
not evidence of general acceleration.

An optional full integration check also passed through actual Qt/WebChannel,
native controller, installed Chrome GPU and frontend commit. Two 128-point
clouds recovered the original Merkle root and Unicode payload after forward
and GPU-inverse jobs, with zero output/audit errors. Regular automated UI tests
use an explicit scalar protocol fixture, not pretend GPU hardware.
Run the bounded real check with
`.venv-windows/Scripts/python.exe -B -c "from tests.test_game_engine_cloud_ui import RelationCloudUiTests; RelationCloudUiTests().run_qt_check('gpu-real')"`.
The compact source-bound scope/results are retained in
`knowledge/research/game-engine-cloud-gpu-2026-12-03.json`; raw words, profiles
and temporary fixture files are removed. Restarted Main acceptance remains
separate from these isolated integration checks.
The coherent regression run passes 118 tests; the final affected UI checks
also pass after the global busy indicator update. At least 30,562,708 logical
bytes of measured owned browser profiles were reclaimed across the capability
and two kernel probes; actual Qt integration scratch was also cleaned.

## Flat cloud dashboard — 2026-12-03

The user confirmed the functioning cloud/data layout in Main and requested a
compact dashboard using the whole GAME ENGINE work area, taking visual cues
from DAGoblin, OSINT and TMOG. The lab now uses one compact navigation row;
its Workspace, LogicLab and WebEngine surfaces add no nested borders or inset
margins. The application frame remains the outer boundary. The 3D scene stays
visible beside Punkt/Data/Program/Merkle tools; only the active tool's
contents scroll. Narrow screens retain a bounded visible scene above the tool
panel, including while its lower controls are used; the document never scrolls.
Model component sizes and three SVG charts share the same work area.

The embedded view receives the actual GGTheme neutral/semantic palette and
curated cloud colors on startup and theme changes, including 3D materials.
The default requested display rate is 60 Hz, with 30/60/120 targets. Actual
requestAnimationFrame opportunities are paced to that target. Paused scenes
render only on changes; they do not manufacture a 60 FPS measurement.

`RelationCloudDashboard.js` retains at most 60 one-second measurement windows
and 32 completed operation samples. Charts show actual rendered frames per
second, mean measured JS/update/WebGL-submission elapsed milliseconds per
rendered frame, and explicit synchronous operation elapsed times (or a labelled
benchmark median). These are not GPU timestamps, whole-system CPU usage or
VRAM measurements. Missing durations remain absent, and curves break across
hidden periods. Hiding stops the sampler and renderer; resuming starts a new
measurement window. Unload disposes timers/listeners. No compute, hash, save
or noisy readback job starts merely to populate a graph.

Meaningful pure telemetry tests cover interval/count oracles, absent/idle
data, bounded retention, hidden gaps, tab/keyboard navigation, colors and
cleanup. Actual QtWebEngine checks preserve payload/program/archive/storage
behavior while exercising the flat viewport, visible tabs, real frame/work
samples, palette changes and hidden lifecycle. Independent visual inspection
covered 960x600, 960x460, 760x600 and 360x800 layouts with the scene, tools and charts.
The final coherent run passes 98 targeted checks, including load-error recovery.
Owned browser profiles and screenshots were removed (101,105,067 logical bytes).
Only a short source-bound dashboard verification record is retained at
`knowledge/research/game-engine-cloud-dashboard-2026-12-03.json`.
Normal restarted Main acceptance of this update remains separate.

## Cloud data, programs and durable reconstruction — 2026-12-03

The user's screenshot confirms patch 044 loaded in Main and the cloud view
rendering there. Their next approved direction is to make the same clouds
function as actual information containers and interacting computational state.
That extends the original local-compute goal without changing the representation
into a separate website or claiming virtual datacenter throughput.

`RelationCloudData.js` stores arbitrary bytes in the combined phase/rate code.
A point carries `phase + rate * 2^phaseBits`; bit packing crosses point/byte
boundaries. Each cloud frame holds a four-byte marker, u32 length, CRC32 and
payload. At the default 256 points and 6 phase bits, one cloud holds 244 payload
bytes plus its 12-byte frame. Metadata is encoded in the same points; no
plaintext sidecar supplies successful reads. Two observed coordinate snapshots
are decoded before the frame and checksum are read. Failure returns no payload.
CRC32 detects accidental corruption; it is not an authenticity mechanism.

The data/program controls operate on the existing displayed model. Users can
write UTF-8 or hex, read actual geometry, and enter up to 64 ADD/SUB/XOR steps
with one-based cloud numbers. Each step connects corresponding points in two
different clouds; sampled connections are drawn in the 3D view. Arithmetic is
modulo the full finite symbol alphabet, including carry into rate symbols.
All instructions and touched states validate before any mutation. A bounded
32-run inverse schedule reverses actual programs in reverse order; manual writes
clear that schedule. Geometric outputs are checked against an independent
packed-integer reference outside computation timing. The explicit 7+5 example
reads 12 from geometry and restores 5 with the inverse.

The user's Leech-lattice projection reference prompted lossless factorization
of this model's existing geometry. `RelationCloudArchive.js` stores packed
phase/rate symbols and a versioned rule for the repeated shell coordinates,
instead of serializing every cached Float32 value. Custom geometry retains
exact original bytes. If a valid legacy Float32 state cannot be regenerated
bit for bit (including signed zero), its full content node is retained. The
reconstructed original records must hash to the same original v1 addresses;
existing full bundles remain loadable. The default pack/save path emits the
compact archive, and explicit save can atomically replace a larger equivalent
file at the same address. No representation is accepted merely because its
projected points look similar.

Measured fixture: four clouds sharing one 244-byte payload retain a full
11,436-byte Merkle bundle; the compact archive uses 2,012 bytes and restores
every model byte and the same root. This is serialized package/disk reduction,
not a reduction in the working model arrays or arbitrary payload entropy.
The Leech shell's 196,560 vectors do have a structured construction from three
families and Golay codewords ([primary description, section 2](https://arxiv.org/pdf/2102.08163)).
Our implementation reuses the principle of regenerable coordinates; it does
not implement that lattice, a 24D memory medium, or Golay error correction.
An orthogonal 24D-to-3D projection has a 21D kernel for general vectors; a finite
known codebook needs separate analysis of distinguishability and precision.

Programs operate on raw cloud registers, including the payload frame. An
intermediate result can therefore fail text framing/CRC even when its arithmetic
is correct; the reverse program restores both the exact original payload and
the complete Merkle root. Arbitrary writes are not claimed to be reversible.
Rendering pauses during finite jobs; hiding/unloading cancels CPU benchmarks.

`backend/game_engine_cloud_store.py` supplies explicit save/list/load through
the lazy desktop slot and local WebChannel. It retains entire validated Merkle
bundles under the user's private app state, never in the application sources.
SHA-256 identities, schemas, all references, Float32 codebooks and reference
frames validate on save/load. Fixed content-addressed paths, link checks,
private atomic writes and shared/exclusive locks protect the store. Limits are
32 bundles, 2 MiB per bundle and 64 MiB total; full storage reports refusal
without deleting versions. Listing a missing store creates nothing. No
automatic save, wallet, network or background runtime is attached.

`RelationCloudBench.js` measures the real JavaScript ADD/SUB implementation
against packed Uint16 arithmetic with matched values, width and update counts.
Construction, checks, observations and event-loop yields are separate. The
cloud's validation and geometric cache writes are included in its compute time.
The bounded local run retained four 2,048-point clouds, operated on two clouds,
and performed 131,072 symbol updates per trial across five trials. Median
compute time was 13.075 ms for the cloud model versus 0.300 ms for packed data;
geometric readback and all intermediate/final checks had zero errors. This
first implementation is slower, not an established acceleration. Optimizing
shared patterns and actual local-AI work remains a further research step.

Reproduce the new data, benchmark, store and actual embedded UI checks with
`.venv-windows/Scripts/python.exe -B -m unittest tests.test_game_engine_cloud_data tests.test_game_engine_cloud_bench tests.test_game_engine_cloud_store tests.test_game_engine_cloud_ui`.
The compact source-bound report is
`knowledge/research/game-engine-cloud-data-2026-12-03.json` (about 10 KB).
The previous patch-044 report is explicitly historical where its UI sources
have changed. Test profiles, temporary stores and visual fixtures are removed;
normal restarted Main acceptance of this new update remains separate.
Eighty-nine targeted regression checks pass, including compact archive identity, legacy
compatibility, signed-zero preservation and real JS/Python disk interoperability.
The actual local HTML was
inspected at 360/960 px, including data/program and storage controls. The final
visual-check profile and screenshots were removed (7,097,893 logical bytes).

## 3D relational clouds and Merkle contents — 2026-12-03

Original intent: encode information in relative voxel/point geometry and motion,
reuse repeated patterns in layers on an existing GPU, and investigate both local
assistant compute tools and local AI. The user confirmed building editable 3D
clouds in LOGIKLABB, then connected their identities and reconstruction to
DAGoblin/laser-Merkle. The swirling interiors of the Aquarius reference, rather
than fabrication of its physical apparatus, informed the motion-trail view.

LOGIKLABB now initially selects **3D RELATIONSMOLN**, a separately loaded local
QtWebEngine view using the existing bundled Three.js. SPEL remains behind the
outer chooser. No SITE, WEB tab, download or external compute service is used.
The view builds 1–16 clouds and at most 8,192 points, with drag/zoom, point
selection, editable phase/rate, cloud-carrier rotation, and shared-content copy.
Short analytic arcs show motion in the selected cloud; these are display
geometry, not electromagnetic or fluid dynamics. Only changed/animated frames
render; hiding the pane pauses animation, and switching experiments unloads it.
Unavailable WebGL produces an explicit error and preserves benchmark navigation.

Implementation choices: each point has a 2–12-bit phase codebook and a 2-bit
relative-rate codebook. Two Float32 coordinate observations, 0.25 seconds apart,
include carrier and normal reference markers. The decoder uses only observed
positions, public topology/codebooks and known timestamps. Verification labels
are used afterwards to score phase/rate symbols and bits. Common rigid movement
cancels in the local reference frame. Noise affects points **and** references;
larger phase alphabets trade resolution for reliability. This is a bounded,
single-trial CPU readback experiment, not a measured channel capacity or GPU
acceleration result. Time is bounded to 3,599 seconds in the view.

The exact modular phase shift `shiftCloud(+k)` has inverse `shiftCloud(-k)`.
The +1/−1 buttons exercise that operation on every point in the selected cloud.
This logical bijection is separate from the energy cost of running the host
and from finite-precision continuous animation. Arbitrary writes overwrite
information; their reversibility is not claimed.

`RelationCloudMerkle.js` reuses canonical sorted records, SHA-256 and explicit
hash domains from the existing in-memory Merkle/DAG design. Content nodes retain
the exact Float32 bit patterns and verification symbols. A manifest stores
content addresses and separate instance poses. Identical contents share a node
across different placements. Restore validates every hash, reference, codebook
and frame before replacing the current model, rejecting missing, changed and
unreferenced nodes. The bounded JSON bundle can be copied from the view; it is
otherwise held only in RAM. The root alone cannot reconstruct missing contents.
No consensus, wallet, network or persistent knowledge store is attached.

The UI reports nominal encoded symbol bits, actual model typed-array bytes
(including labels/references), a packed-symbol baseline, and CPU geometry
attributes separately. Shared/derived relations are not new independent bits.
JS heap, WebEngine, transient decoder arrays and GPU copies add further memory.
Merkle bundle sizes include content, manifest, addresses and metadata.

Deterministic fixture: four clouds × 256 points, seed 123, observation-noise
seed 97, t=0. At phase widths 2/6/12, nominal payload is 4,096/8,192/14,336 bits;
all three retain 19,680 model-array bytes. With no added noise all bits recover.
At coordinate noise σ=0.01, symbol errors are 0/25/996 respectively. These
results show the density/reliability tradeoff; this representation does not yet
save memory over packed symbols or demonstrate local AI acceleration.

Aquarius research was inspected separately: its published Metal receipt labels
logical depth as not hardware speedup. At 1,048,576 elements it reports 1.0101 ms
for Aquarius, 0.9466 ms for algebraic native code and 2.5223 ms for bitsliced
native code. Its engine-opt report contains modest matched-kernel improvements
as well as gate-equivalent contraction accounting. Lean source/axiom records
describe formal claims under hypotheses; the Lean project was not rebuilt here.
Sapphire throughput remains a simulated physical-design prediction. Neither
the reference images nor these sources establish 10^15 times universal host
capacity. Sources: [Metal receipt](https://raw.githubusercontent.com/aquariuslab/aquarius/main/engine/runtime/receipts/STACKED-METAL-A0-CONTRACTED-023.json),
[engine report](https://raw.githubusercontent.com/aquariuslab/aquarius/main/bench/engine-opt/REPORT.md),
[prototype report](https://raw.githubusercontent.com/aquariuslab/aquarius/main/prototype/REPORT.md),
[Lean model](https://raw.githubusercontent.com/aquariuslab/aquarius/main/paper/lean/Aquarius/Program.lean).

Reproduce the math, packaging and local renderer checks with
`.venv-windows/Scripts/python.exe -B -m unittest tests.test_game_engine_cloud_math tests.test_game_engine_cloud_merkle tests.test_game_engine_cloud_ui`.
UI verification uses SwiftShader for function/render checks, not hardware GPU
timing. Compact source-bound measurements are in
`knowledge/research/game-engine-relation-cloud-2026-12-03.json`.
Fifty-one targeted checks pass across the cloud, previous worker/voxel layers,
chooser/unload lifecycle, deferred surfaces and patch marker. Actual HTML was
visually inspected at 360/960 px; all clouds fit the viewport. Owned temporary
browser profiles and screenshots were removed (about 12.7 MB for the two
successful visual checks); only the roughly 7.5 KB measurement report remains.
Normal restarted Main acceptance remains separate from isolated verification.

## Virtual circuits and relations — 2026-12-03

GAME ENGINE first opens a lightweight chooser with SPEL and LOGIKLABB.
Only the selected URL-based surface is instantiated. The lab has no game
scene, HUD, shortcuts or world initialization. Returning to the choices pauses
and unloads a game surface, or cancels an active finite lab worker. Hidden
workbench tabs retain the selected surface with its paneLive lifecycle.
The standalone game continues to use GameEngineSurface directly.
Release signals complete teardown before the next surface is activated;
rapid back navigation can cancel a pending selection without initializing it.
The chooser/lab were visually checked at 360 and 960 pixels. Regression:
`.venv-windows/Scripts/python.exe -B -m unittest tests.test_game_engine_workspace tests.test_game_engine_logic_lab tests.test_deferred_surface tests.test_app_patch`.
All 17 checks passed. Test fixtures were removed and raster checks stayed in
RAM; no new test artifacts were retained. Main acceptance follows restart.

LOGIKLABB explicitly starts one bounded compute worker and shows the actual
adapter, correct-result checks, GPU timestamps and upload/readback wall time.
SITE and WEB are not prerequisites.

The first experiment compares a 32-bit ripple-carry gate chain, established
parallel-prefix carry relations and native unsigned addition, plus a copy
floor. All three calculate the same exact sum modulo 2^32. The compute shader
uses WebGPU without rendering; the existing renderer and local Three.js
illustration stay separate. The installed Qt WebEngine exposed no adapter in
the measured Windows probe, so an installed Chromium runs the same local
shader in an owned temporary profile. No browser or compute package is
downloaded. Shutdown cancels the finite worker and its process tree.

Run `.venv-windows/Scripts/python.exe -B -m backend.game_engine_logic_lab`.
The curated scope, source version, results and limitations are recorded in
`knowledge/research/game-engine-logic-lab-2026-12-03.json`. This measurement
uses the integrated AMD RDNA2 adapter, not the available RTX 4060. It tests
virtual arithmetic, not fabricated semiconductors or accelerated AI inference.

The user's broader goal includes both assistant compute tools and local AI.
LOGIKLABB also offers RELATIONSLAGER. The separate
`backend/game_engine_relations.py` arena shares exact 4x4x4 bit bricks and
octree substructures, applies AND/XOR directly with memoized node pairs,
counts occupied cells and performs local copy-on-write edits. Its 750,000-node
limit reports a budget stop instead of changing the acceptance criterion.
The Python memory estimate includes retained nodes, indexes and memo caches;
the fixed u32x10 GPU payload is reported separately from this estimate.

`backend/game_engine_relations_lab.py` compares the same 128-cubed binary
layers with owning NumPy uint64 bit arrays, including a whole-result-cache
baseline. Construction, first CPU work, cached repetition, coordinate lookup
and copying/edits have separate timing scopes. Pattern controls add 0.1% and
1% independent changes and include fully independent random data. Full
bitwise checks, scalar coordinate checks and original preservation checks run
outside operation timing. The standard six trials balance execution order.

The structured XOR field is also queried on WebGPU using the shared hierarchy,
the explicit bitpacked field and direct evaluation of the known generation
rules. All three use identical coordinates, dispatch counts and result checks.
These are GPU queries, not GPU Boolean layer-Apply or AI inference. The GPU
table includes the whole arena; the flat/rule payloads describe one queried
field, so these payload sizes are not a one-layer memory comparison.

Reproduce: `.venv-windows/Scripts/python.exe -B -m backend.game_engine_relations_lab --depth 5 --trials 6 --queries 65536 --edits 128`.
The source-bound, curated result is
`knowledge/research/game-engine-relations-lab-2026-12-03.json` (about 20 KiB).
The local run passed exact checks on all four data controls and the actual
AMD RDNA2 WebGPU adapter. Regular data used about 160 KB of retained Python
arena versus 1.31 MB of bitpacked buffers/cache for five versions; random data
used about 27.5 MB. No general speed advantage was established: cold Python
AND/XOR and GPU hierarchy queries were slower than the explicit baseline in
this run. Generated-rule queries also produced exact outputs. These synthetic
results identify representation tradeoffs, not arbitrary compression gains.

The surviving lab controller now owns the worker's temporary root, so a
cancelled child cannot bypass scratch cleanup. The actual run removed about
10.2 MB of logical temporary browser files; voxel arrays stayed in RAM and
only the short report was retained. A real cancelled child-process regression
checks this cleanup path. Thirty-seven targeted tests pass; main-app behavior
after a normal restart remains separate acceptance.
Relevant precedents are [Sparse Voxel DAGs](https://research.chalmers.se/en/publication/240766)
and [symmetry-aware DAGs](https://jcgt.org/published/0006/02/01/): shared
hierarchies allow direct queries without materializing every logical voxel.
The next research question is when a shared hierarchy, a direct generation
rule or a bitpacked block should be selected for each region. Local model
inference remains a distinct, unmeasured part of the wider goal.

## Native 3D physics — 2026-10-13

The engine now owns a general Box3D physics scene with static, kinematic and
dynamic bodies, eight collider families, nine joint families, continuous
collision, queries, contact/sensor events, sleep and native recording
verification. The complete pinned C17 core is attributed and unmodified;
GG's C ABI and Python adapter handle validation, lifetime and bounded output.

The existing 60 Hz runtime advances configured physics once per tick, clears
it on reset and releases it on shutdown. Native positions/quaternions reach
explicitly registered Qt physics nodes through the render stream. The finite
desktop command interface supplies geometry and controls without selecting
game content. Build receipts verify the native source and binary before load.
See [GAME_ENGINE_PHYSICS.md](docs/GAME_ENGINE_PHYSICS.md) for the API, build,
tested capabilities, limits and recording semantics.

## Authored caricature variants — 2026-10-05

The approved bent palm, scooped cottage roof and grass-capped rock establish
`GG_PS2_CARICATURE_R1`. Google Images study captures for Jak, Ratchet, Crash,
WildStar, Conker, Spyro and Rayman are saved under
`docs/style-research-google-2026-10-05/caricature-assets`. Remakes, unrelated
asset packs and fan art are excluded from original-game comparisons. Study
boards are visible in the EXT review scene and excluded from game exports.

The rock library has 36 individually composed silhouettes: ledges, crooked
stacks, wedges, broken slabs, clusters and open stone spans. Each has a named
construction; the six related families no longer repeat six small distortions
of one model. Seven tree families have four branch/crown layouts each. Eleven
flora families have four editable near meshes and matching simpler meshes.
Twelve settlement prop families have four near models; the active actor,
equipment, weapon and nature catalogue contains 74 base assets and 296 GLBs.
Four cascade sheets decorate six saved steep river segments while retaining
the authoritative river level and slope. Existing lakes and roads retain their
eight distinct lake outlines and 52 saved road routes.

Shape changes are compiled offline. Persistent object identities choose model
variants, independently of camera heading, loading order and simulation time.
Near and middle-distance tree/settlement buffers partition saved instance
transforms between four meshes; distant sectors keep one shared simple family
mesh and the existing two-upload-per-tick cap. This avoids multiplying all
horizon batches by four. The starting island also shares the four palm and
mangrove variants, with its 23 instance transforms and top heights preserved.

`tools/world/verify_caricature_assets.py` compares protected binary streams
against the original art checkpoints: rigs, weights, clips, sockets, indices,
UVs and colours remain unchanged; all local texture references exist. Positions
and normals alone are deformed. Existing movement, harvest, combat and enchant
tests cover the gameplay seams. The editable review library is
`qml/assets/authored/variants/gg-caricature-variations.blend`; viewport captures
and real client measurements are in
`docs/style-development-2026-10-05/asset-library` and
`caricature-variants-native` / `caricature-variants-coastal`. Static client
measurements are bounded samples, not a guarantee for every region or machine.
The older `test_game_engine_assets.py` still hardcodes a retired 90-joint,
four-clip character and predates the current 25-joint, eleven-clip crew; it is
not the regression contract for these protected-stream changes.

## Real enchanting scrolls and colored weapon effects — 2026-10-05

`backend/game_engine_enchants.py` is the authoritative catalog: twelve single
color/effect presets, six paired presets and three level-60 artifact presets.
The three families are OFFENSIVE (elemental hits, burn, poison), DEFENSIVE
(ward, weaken, slow, snare, attack interval) and RECOVERY (healing, regeneration,
lifesteal). Tier 1 has one effect, tier 2 has two, and tier 3 requires all three
families and maximum character level. Six separate gear enchants boost actual
health, stamina, armor, critical chance, attack speed or spell power.

At the deterministic enchanting-table position near the starting camp, the
inventory's ENCHANTING panel creates persistent, individually identified
scrolls. Players can choose presets or compose one to three single effects;
custom IDs are canonicalized, and three-effect recipes require one effect from
each family. Crafting requires physical proximity and consumes fiber, runic oil
and moon shards. Artifact scrolls require level 60 both to craft and apply.
Applying a new enchant requires its owned inventory scroll, compatible gear and
one of the existing two enchant slots. Validation precedes both mutations;
failed applications retain the scroll and successful ones consume exactly one.
Existing saved legacy enchant IDs remain compatible.

Equipped weapon IDs resolve trusted on-hit rules in combat. Failed attacks do
not apply effects. Timed statuses refresh without delaying damage/healing ticks;
slow and snare affect real NPC velocity without changing positions or routes.
Ward absorbs actual incoming damage, regeneration/healing restore health and
lifesteal uses health damage actually dealt. Periodic damage defeats use the
same loot, XP, quest and memory hooks as direct kills, exactly once. Respawn
clears statuses. Item scroll IDs, gear metadata and combat status times survive
save/load. Starter effect values are initial balance data, not finished tuning.

The table and scroll have editable original Blender sources in
`qml/assets/authored/items/gg-enchanting-kit.blend`, textured GLBs, and a rendered
inventory icon. `GameEnchantingControls.qml` is shared by the real standalone
bag and workbench; the former's ENCHANTING button expands the recipe controls.
The generated WorldFx catalog comes from `tools/world/sync_enchant_catalog.py`.
Custom and artifact clouds cycle their exact two or three colors along the same
blade sockets at fourteen puffs per enchant; gear stat enchants use no blade FX.
Weapon-cloud diameter and radial spread are now twice the original size, with
25% stronger opacity for visibility. Particle counts and blade anchors are unchanged.

Validation: `tests/test_game_engine_enchant_scrolls.py` checks all presets,
visual/catalog parity, actual hits/statuses, scroll atomicity, category/level
checks, custom recipes, rewards, gear-derived stats and isolated save/load.
`tools/world/verify_enchant_scrolls.py` exercises real scroll APIs in the rendered
client, reviews all twenty-one palettes, checks the standalone controls and
captures the authored table. Artifacts are in
`docs/style-development-2026-10-05/enchant-scrolls/`.

## Painted V4, saved decorative foliage and bounded effects — 2026-10-05

V4 corrects the earlier noisy image pass with broad, simplified painted forms,
individual repeat scales/detail strengths, vertical wood grain and a separate
quiet turf correction. Original sources and exact built-in image-generation
prompts live in `qml/assets/authored/world/textures/clay-v4/`. The 131 GLB
wrappers retain their original position/normal/rig/animation data. Cottage
geometry is now deliberately revised as well: curved asymmetric roofs, carved
thick framing and round windows, with matching roof collision queries and
unchanged saved placement transforms.

The separate saved cosmetic layer in `world/ground-cover/` contains 434,030
noninteractive grass, fern, flower and leaf cards across the world. Four shared
cutout materials billboard around stationary roots. 128 m sectors stream with
paced uploads and profile ranges of 64–224 m (PS2_CLASSIC: 128 m), without
collision, gameplay entities or shadow maps. The existing long-range trees
and architecture retain their own range policy. Camera rotation reuses saved
instance tables instead of changing plant positions.

Equipped weapon enchants use fourteen soft, camera-facing colored clouds per
enchant along the actual mesh's blade base-to-tip region. The Iron Saber has
explicit authored/native regions and a wider equipped blade silhouette; other
weapon regions remain a content-authoring follow-up. UV radial falloff and
subtle edge movement retain the metal silhouette. These differ from the
separate free fire/lightning ability previews. Vanilla WoW image reference and
limits are recorded in `docs/style-research-google-2026-10-05/weapon-enchants/RESEARCH.md`.

Fire, magic and XP wisps use a shared HDR additive batch; smoke/foam use a
separate alpha batch. Total visible particles remain capped at 256. Positions
follow actual equipment scene nodes and the planet's render curvature. Ability
auras and defeat XP visuals consume existing authoritative snapshot events.
Bloom is restrained and disabled for POTATO. Lamp surfaces emit light, with at
most four nearby warm PointLights; emissive models remain visible farther away.

The editable EXT workspace retains all five original scenes and a new four-card
foliage scene. A reproducible Blender library-write crash for the new scene is
avoided with a regular background save. Existing authored scenes and 2197
world/landscape/route transforms were recovered, verified and saved intact.
The current review, exact prompts, validation evidence and remaining art gap
are recorded in `docs/style-development-2026-10-05/ten-pass-review/REVIEW.md`.
The V3 section below describes the preceding pass rather than current assets.

## Painted image materials — 2026-10-05

The next pass wraps the existing authored models with sixteen original image
materials, generated with the built-in image generator. The source atlas,
production tiles and exact prompt live in
`qml/assets/authored/world/textures/clay-v3/`. The generated source is
1254 × 1254; runtime tiles are 256 square, with periodic edge conditioning and
eight-pixel gutters in a shared 1088-square native atlas. Wood grain, bark,
rounded roof tiles, plaster, stone, foliage, soil, snow, water, cloth, leather,
metal and soft clay skin now have painted image detail.

`wrap_gg_clay_textures.py` adds ordinary UVs and image materials to 131 existing
GLB assets, retaining original position, normal, skin and animation bytes.
Palette-only character meshes recover material roles from their authored crew
palettes: skin stays distinct from similarly colored cloth, and eyes retain
their original material. Recompilation replaces appended data instead of
accumulating it. Color-neutral companion images retain authored vertex/faction
tints in Blender/glTF; native batches sample the colored shared atlas with
object-local projection and smooth foliage/rock blending. Explicit derivatives
and material-specific distant averages prevent atlas bleed and repeat-grid
mip artifacts. No new instances, lights or geometry were introduced.

The open EXT workspace retains all five scenes, including the original study
scene. Four authored world scenes preserve 2197 object transforms. Editable
flora, nature, village, terrain, item and nine crew source files are saved with
image nodes and UVs. Use `wrap_gg_clay_sources.py` for background source updates;
library appends into the large live workspace proved too slow. Blender was
recovered from its current autosave after an interrupted import, and its five
scenes were verified and saved back to the normal EXT workspace.

Texture binding/geometry/rig invariants, repeat compilation, world placement,
population/route, landscape and tree regressions pass. Real-client rotation
checks retain the same GPU tables and forest pixels, including the culling-off
and range-return cases on the final isolated run. The final Ashbell preview
measures 59.38–60.06 display-capped FPS, zero pending batches and zero rendering
warnings. This validates these views rather than every device or cold-load
case. Two older asset/QML tests still expect the superseded character binding
and fail; those expectations were not rewritten as part of this art task.
Evidence is in `docs/style-development-2026-10-05/painted-v3/` and
`docs/gameplay-performance-2026-10-04/tree-rotation/`.

## First visual style slice — 2026-10-05

The Google image research now feeds an implemented first art pass in Ashbell
Crossing. The 640 m fixed ground footprint adds broad colour washes, smaller
brush variation, walked margins and static contact shading. It uses one
2048-square texture and world-anchored UVs on the existing Westreach terrain
primitive. Terrain positions, normals and indices remain exact; the added UV
buffer is 887,544 bytes. `deform_world_surface.py` reapplies the art pass after
its normal topology bake. The original textures and shapes from the reference
games are not imported.

The shared cottage kit has a bowed, thick roof, timber framing, window frames
and a stone footing. The doorway stays open and the roof query uses the same
profile as the mesh. Near-road shoulders blend through vertex colours rather
than transparent decals. A shared architecture material supplies restrained
surface variation. The classic lighting profile has a warmer key and lower
cool fill. Flora uses smooth normals on organic volumes while retaining the
same vertex positions, indices and triangle counts; the distant tree meshes
remain at or below 40 triangles.

The open Blender EXT kit was updated through its sidecar, preserving all 1,871
scene object transforms. Its saved GLB and native kit pass the existing parity
and traversal checks. World placements and NPC routes are unchanged.

`tools/world/verify_style_slice.py` records two fixed real-client views and a
camera-return check. The final run is around 60 FPS on this machine with zero
pending batches, zero rendering warnings and unchanged resident GPU tables
after rotation. This is a display-capped PS2_CLASSIC view check, not a benchmark
of cold loading or every graphics profile. Evidence and before/after images
are in `docs/style-development-2026-10-05/`. The world places/population and
world tree regression checks pass. Mountain ridges, rock outcrops, shore forms
and distinct regional architectural art remain subsequent work.

This document records the implementation direction for the MMO playground:
PS2-era discipline (fixed budgets, small data, baked work, deterministic
simulation) combined with modern Qt RHI/temporal rendering where it earns its
cost.

## Original intent

An over-the-shoulder MMO with the simple readability of WoW, Jak and Sly:
ground, swimming, flight, sea travel and underwater movement share one easy
input language. The world should feel like a globe at orbital scale and like a
playable flat landscape near the character. Visible places are intended to be
reachable, while the player and developer can author content in the world.

GAME ENGINE and EXT are the authoring tools. Their saved scene, game rules and
Blender-exported runtime assets feed a separate player client. The player has
its own window, HUD, action bar, settings and addon/interface menus; editor
navigation, diagnostics and authoring controls stay in the workbench.

## Ten implementation layers

1. **Movement and camera** — fixed-step input, WoW-style character-facing
   movement (`W/S` move, `A/D` turn, `Q/E` strafe), independent right-mouse
   orbit camera, yaw/pitch/distance and camera-relative world fields.
2. **Seamless traversal** — `GROUND`, `SWIM` and `FLY` share movement grammar;
   constraints change without a zone transition.
3. **Planet and streaming** — stable cell keys, deterministic interest cells,
   projected-error LOD metadata and a local tangent frame mapped to a
   double-precision planet frame. The current slice now also emits a
   deterministic analytic heightfield, biome, water-depth, cell-edge and
   visibility contract for every loaded cell.
4. **Abilities and combat** — data-driven Surge, Undertow and Sky Leap with
   resource, cooldown, impulse and pooled FX, plus bounded actor health,
   deterministic attacks, retaliation, defeat loot and respawn; edge-triggered
   input prevents held-key event spam.
5. **RPG economy** — deterministic affix loot, enchant slots, recipes,
   inventory counts, races, classes, specs, talents, XP, ascension and paragon
   state.
6. **In-game editor** — bounded versioned scene document, live primitive
   placement and undo; developer and user commands share the same document
   operations. Terrain authoring now adds bounded per-cell height, biome and
   water overrides with its own undo history and memory persistence.
7. **Low-cost renderer** — QtQuick3D through Qt RHI, bounded render lists,
   per-entity cell/LOD metadata, allowlisted glTF 2.0 RuntimeLoader assets,
   SceneEnvironment NoAA/MSAA/SSAA and measured host snapshot timing.
8. **MMO seam** — sequence-numbered local-loopback network contract, cell
   interest, quantized-cell replication plan and memory-only persistence.
9. **Cinematic diorama** — over-shoulder/diorama/orbit presets, baked-key
   lighting, sparse dynamic contact effects, filmic tone mapping and a visible
   orbit representation.
10. **Optional modern GPU layers** — explicit POTATO/BALANCED/MODERN/CINEMATIC
    policy profiles. DLSS, FSR and XeSS remain extension points. Native flora
    instancing is implemented; Qt GPU timestamps are enabled in the isolated
    rendering probe, with unavailable values kept explicit in normal use.

## Facts and findings

- The first standalone Linux client now mounts the same `GameEngineSurface`
  renderer in player mode, so it uses the current playable island and asset
  bindings without carrying the desktop workbench host. Its small Qt bridge
  exposes only simulation, input and render geometry. The standalone window
  owns its pause/settings/addon screens and player HUD.
- The launcher has a local development mode that reads the checkout directly.
  Installed packages check the stable GitHub Release feed and accept only the
  versioned Linux game archive after verifying its published SHA-256 digest.
  Updates are installed in a version directory and selected by an atomic
  pointer, leaving the source checkout and previous installed version intact.
  A release package must be published before another computer can download
  the project’s changes.

- The current desktop has Qt 6.11/PySide6 and QtQuick3D available, so the
  first renderer can use the existing native Qt RHI without importing a large
  engine or proprietary assets.
- The current Qt surface successfully loads and renders the built-in primitive
  scene offscreen. Qt's `View3D.renderStats` is separate from the host's CPU
  snapshot timing.
- Loaded terrain cells now carry a compact LOD-sized height grid. A lazy
  QtQuick3D geometry cache turns those grids into indexed position/normal/UV
  meshes (`5x5` near, `3x3` mid, `2x2` horizon), while retaining the same
  analytic height query used by movement and water.
- Terrain patches add a shallow edge skirt to the native mesh. It hides only
  cross-LOD T-junction cracks; the shared analytic heights, normals and
  physics samples remain the source of truth.
- Terrain patches keep their seabed geometry in shallow/deep cells instead of
  deleting every water-cell mesh. The shared sea-level surface hides the
  submerged part, while the continuous heightfield prevents rectangular holes
  at shoreline transitions. Normals are sampled from the global field so
  different LOD densities do not introduce a lighting seam at a cell edge.
- World scale is now explicit: one gameplay unit is one game metre, the
  authored character fixture is about `1.5 m` tall, and the default third-
  person camera starts at `18 m`. The default gameplay interest set is still
  `7x7` cells (`49` cells / `112 m` coverage), while presentation streams a
  separate `21x21` render set (`441` cells / `336 m` coverage). The outer
  render-only `ORBIT` cells use thin HLOD tiles instead of disappearing;
  physics, NPC navigation and network interest remain on the smaller set.
- Character-like actors use one active visual model. The player uses the
  original `GG_Codex_Original` Blender character; NPCs and ambient actors use
  deterministic variants of the rigged GG Codex Blender characters. A shared
  low-poly humanoid geometry remains the fallback while an authored loader is
  unavailable or exceeds its eight-instance budget. The existing fixed-step
  root pose and Blender `Idle/Walk/Sprint/Air` clips drive the same characters.
- Authored character import now has a bounded local glTF 2.0 seam. The backend
  validates source, buffer, mesh, vertex, joint and animation budgets once at
  runtime start, then publishes an asset binding beside the unchanged
  animation state/phase contract. QML uses `RuntimeLoader` for at most eight
  character instances and takes over when the imported scene has a real
  visual child. A missing clip is reported as `ROOT_POSE_ONLY` and keeps that
  same authored model visible; there is never a second character body.
- The item layer now separates authored definitions from runtime instances.
  One definition can be represented as a ground drop, container content,
  inventory stack, equipped item or NPC pocket item, with an explicit rarity,
  context visual and bounded state transition. This is the contract needed for
  loot tables, equipment and future modular attachments without duplicating
  item rules in QML.
- The first item catalogue carries the full rarity ladder (`TRASH` through
  `ARTIFACT`), weighted deterministic coastal/goblin loot tables, a supply
  crate with contents, a visible saber/shard/boot drop, and player/NPC item
  ownership. Item and world-prop rows now resolve through the native clay
  asset kit: one indexed, vertex-colored mesh per bounded asset family. The
  old shared 12-segment/6-ring sphere remains only as an explicit compatibility
  fallback for a host that has not exposed the asset-geometry slots; the
  current host never uses it for a known item or prop.
- The official [Khronos glTF 2.0 specification](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)
  confirms that skins bind joints and inverse bind matrices to a mesh, while
  animations store node keyframes; it intentionally leaves playback order,
  looping and runtime selection to the client. The engine therefore keeps
  `IDLE/WALK/SPRINT/AIR` selection and root-pose blending in the game-side
  contract instead of hiding it in a file format.
- Qt's [RuntimeLoader documentation](https://doc.qt.io/qt-6/qml-qtquick3d-assetutils-runtimeloader.html)
  confirms local glTF 2.0/GLB loading and explicitly warns that the loader does
  not sandbox or validate asset contents. Qt's [asset introduction](https://doc.qt.io/qt-6/quick3d-asset-intro.html)
  also notes that runtime loading is significantly less efficient than the
  offline Balsam path. The current importer consequently stays allowlisted,
  validates before QML, and reserves RuntimeLoader for the bounded authored
  seam rather than the eventual high-volume item path.
- The official [Unreal World Partition overview](https://dev.epicgames.com/documentation/en-us/unreal-engine/world-partition-in-unreal-engine)
  and [MassGameplay overview](https://dev.epicgames.com/documentation/en-us/unreal-engine/overview-of-mass-gameplay-in-unreal-engine)
  reinforce the same scalable shape: distance-based cell streaming, data
  layers, representation LODs, instanced low-cost representations and object
  pooling. The local engine applies the principles as compact cell/LOD/item
  budgets without importing Unreal code or claiming its runtime.
- The official [EQS documentation](https://dev.epicgames.com/documentation/en-us/unreal-engine/environment-query-system-in-unreal-engine)
  and [AI Perception documentation](https://dev.epicgames.com/documentation/en-us/unreal-engine/ai-perception-in-unreal-engine)
  support a later living-world layer where bounded perception/events feed
  decisions. The current NPC state machine remains intentionally smaller, but
  item interaction already emits inspectable events that can become stimuli.
- The GAME ENGINE stage now fills the body and places the navigation and
  inspector cards above it as translucent overlays, following the OSINT
  surface's information-dense composition instead of reserving two opaque
  columns beside the render view.
- The input contract now keeps camera orbit separate from ground locomotion:
  the character's yaw is authoritative for W/S and Q/E, while A/D changes
  that yaw in place. Primary and alternate keys are bounded data, so a replay,
  native client or future editor can consume the same action IDs. The project
  pins the classic mapping intentionally even if a current live WoW update
  changes its defaults.
- The addon seam borrows the useful architecture of WoW unit-frame systems:
  state producers publish small named elements and layouts decide how to show
  them. The local registry is event-driven, explicitly budgeted and native
  data-only; it does not execute arbitrary third-party scripts. The first
  `UNIT_FRAMES` view is a compact player/resource/cell/target overlay. The
  keybinding and addon profiles travel through the existing memory-only save
  seam, so a world reset does not unexpectedly erase the user's layout.
- Research of the requested PS2 material, including the
  [Renkai Games retrospective](https://www.youtube.com/watch?v=QUBrrCTKOmQ),
  reinforces three engineering rules: prototype low-resolution gameplay and
  animation before final assets, use shared LOD/instancing paths for vistas,
  and treat texture/streaming memory as a live budget. Those rules are more
  valuable to this project than copying any one engine's surface API. The
  source-by-source review and application plan are in
  [PS2 action-adventure research](docs/PS2_ACTION_ADVENTURE_RESEARCH.md).
- The physics slice now exposes a bounded TSEU-inspired energy ledger for the
  player: tagged rest and kinetic energy are summed into an explicit
  game-mass equivalent with `E / c_game²`. Charge is kept as a separate
  gameplay channel, and no gravity or electromagnetism solver is claimed.
- The same module contains guarded real n-th roots, logarithm-based powers and
  arbitrary small-dimensional L-p norms. The fixed p=2 path remains a direct
  `sqrt` fast path because the identity is a tool for generality, not a reason
  to make the 60 Hz loop slower.
- The first NPC slice uses three deterministic archetypes (`WANDERER`,
  `GUARDIAN`, `CRITTER`) in the same entity pool as the player and props. A
  small state machine (`WANDER`, `FOLLOW`, `ALERT`, `FLEE`, `DEAD`) samples
  bounded sight perception at 20 Hz while movement remains at 60 Hz.
- NPCs expose their state, target, home cell, perception radius and reason in
  a compact inspector contract. Their movement is bounded by an authored home
  radius; line-of-sight uses a cheap static-circle segment test, and each
  decision may attach a short heightfield A* route with direct steering fallback.
- The first tiled navigation seam is now present: a `4 m` tile grid is built
  from the same terrain heightfield, with slope/step checks and bounded
  four-connected A*. The runtime caches tiles until the loaded cell set,
  movement mode or terrain authoring revision changes. NPC queries use the same
  cache, so pathfinding does not create a second terrain representation.
- Player locomotion has a small deterministic controller contract: W/S moves
  along character-facing, A/D always turns, Q/E remains an independent
  strafe, and diagonal input is normalized. Ground
  jumps use a short input buffer, coyote window and hold-sensitive height.
  The camera follows player heading with a separate right-mouse orbit offset,
  keeping its default view behind the avatar without steering movement.
  Distance and pitch remain in the shared camera snapshot.
- A small last-seen stimulus memory makes occlusion readable without a heavy
  behavior tree. The player can interact with or attack the nearest in-range
  NPC after bounded line-of-sight validation, producing a real content hook,
  combat transition or explicit occlusion result and an inspectable event.
- A large-world representation must keep global/planet coordinates away from
  the GPU and render camera-relative local coordinates. Cell keys are therefore
  part of the shared world contract, not merely a loading-screen concept.
- A continuous height function is a useful first terrain primitive: it gives
  land, shoreline, deep water and air-column data without an asset import or a
  giant vertex buffer. Cell LOD can sample the same function at different
  densities, so neighboring cells do not need a hidden seam fix.
- Water is a shared sea-level contract in this preview. The renderer can show a
  cheap local surface while the snapshot still describes the same cells below
  and above it; this keeps land, water and air from becoming separate worlds.
- Authoring deltas are stored per cell instead of baking a second terrain copy.
  Each delta is evaluated as a smooth cell-centred brush with zero strength at
  its support edge. That preserves the deterministic base world, keeps edits
  continuous across streamed cell boundaries, makes undo cheap, and gives a
  future server or content compiler a small patch list to validate.
- Sub-cell height authoring is now a second bounded patch list, separate from
  cell metadata overrides. Each stamp stores a cell anchor, world-space point,
  radius, signed strength and one of four deterministic falloffs
  (`SMOOTH`, `LINEAR`, `SHARP`, `GAUSSIAN`). The heightfield evaluates the
  stamps as one global function, so a brush can cross a cell boundary without
  duplicating vertices or introducing a seam.
- The terrain evaluator builds a small touched-cell index for the current
  snapshot. Height samples only visit stamps whose radius can reach that cell;
  this keeps the 128-stamp authoring budget cheap enough for the local
  snapshot path instead of turning every sample into a full-list scan.
- The in-game terrain target is selected from the rendered View3D when possible
  and falls back to the projected centers of the current interest cells. The
  backend revalidates the target against the loaded set, so mouse/brush input
  cannot author an unloaded or arbitrary far-away cell.
- Vendor upscalers and a custom `QQuick3DInstancing` subclass require a native
  plugin/runtime integration; a policy label alone is not evidence that they
  are active.

## Decisions

- Keep simulation data-oriented and bounded before adding visual complexity.
- Keep content, world, editor, render and network contracts as importable
  Python data layers so they can later be consumed by a native runtime,
  server, editor or QML surface.
- Use invisible cell streaming and HLOD/point-detail ideas for far data, not
  visible loading zones.
- Keep terrain cells compact: four corner samples plus a center sample are
  enough for the first renderer pass; detail geometry remains a replaceable
  representation selected by projected-error LOD.
- Let editor commands modify bounded cell patches and keep the analytic base
  immutable. Player/developer authoring can then share the same command path
  without turning the local preview into an unbounded voxel store.
- Keep geometry generation separate from simulation: Python produces the
  compact cell contract, while a bounded QtQuick3D cache owns native mesh
  objects and replaces only a cell whose height grid changed. This gives the
  preview real slopes without making the runtime depend on a large asset
  importer.
- Keep target selection bounded to loaded cells, but let the brush point be
  sub-cell: Shift-click/drag chooses a loaded cell and projects a world-space
  point inside it. Brush mode emits distance-gated stamps as the pointer moves,
  with radius and falloff controlled in the SCENE inspector. The backend clamps
  all values and owns the undo/persistence contract.
- Keep the brush representation analytic and stamp-based for now. It is a
  compact authoring layer that can later be compiled into a native patch mesh,
  tiled height texture or server-approved delta stream without changing the
  editor gesture or gameplay query API.
- Treat TSEU as an explicit energy-accounting interface, not as a new gravity
  theory. The game ledger must label its unit system and keep charge separate;
  a real GR mass, curvature solver and vacuum treatment belong to a different
  validated physics layer.
- Keep NPC decision logic small and deterministic: lower-frequency perception,
  fixed state transitions, bounded sight stimuli, authored daily schedules and
  local steering are enough to make the world feel inhabited before adding a
  larger dialogue system. The current tiled A* backend replaces the
  target/steering seam while preserving the bounded fallback; crowd avoidance
  remains deliberately disconnected.
- Spend the budget on composition, lighting, silhouette, animation and
  interaction before expensive material graphs, motion blur or dense geometry.
- Keep camera orbit and character-facing movement separate. The default action
  map is deliberately familiar (`W/S`, `A/D`, `Q/E`) but every action can be
  rebound through one bounded registry; this prevents a future UI layout from
  inventing a second control language.
- Keep UI information in small overlay addons rather than growing a permanent
  opaque side wall. Unit frames, action state, NPC state and loot/craft data
  should be independently visible, disableable and measurable.
- Keep the current figure representation as a shared low-poly body geometry
  plus one skin-colored head. Use eight cached phase variants for the current
  readable limb motion; authored rigs enter through the allowlisted asset seam
  and keep the same animation state/phase vocabulary. Do not let asset loading
  change movement, camera or the fixed render budget.
- Keep item definitions, instances, contexts and visuals separate. Inventory
  counts remain compatible with the old RPG contract, while instance state is
  the source of truth for ownership, placement, equipment and containers.
  Ground item rendering is visual-only and does not consume physics/NPC pool
  slots; all interaction commands revalidate proximity and use bounded
  deterministic transitions.
- Use one item asset identity across contexts. The native asset kit maps that
  identity to a cached low-poly sword, axe, bow, shield, wearable, compass,
  plant, crystal, consumable, lantern, totem or chest silhouette while rarity
  colors, bob/spin and equipped attachment remain data-driven. Later authored
  static meshes can take the same binding without changing loot, inventory or
  camera code.
- Keep all MMO/account/filesystem and vendor-GPU connections disabled in this
  local slice.

## Patch notes · 2026-09-13 · stable 3D models and overlay rails

The QtQuick3D surface now keeps bounded `ListModel` identities for terrain,
entities and particles. Snapshot rows are updated in place, so a 60 Hz status
update no longer destroys and recreates every `Repeater3D` delegate. This
removes the observed asset flicker/disappearance when PLAY starts or movement
changes the snapshot.

The left navigation is now a finite menu ending at `UI`, with a separate
`ENGINE` rail at the bottom. Its hamburger collapses only that navigation
menu. The right inspector has an independent arrow that folds the whole
inspector into a narrow bar and restores it without covering the stage with a
second opaque wall. The OSINT-style transparent overlays remain the default.

The QML input boundary now compensates for QtQuick3D's positive Y rotation so
the classic mapping is visually correct: `A` turns left, `D` turns right,
`Q/E` strafe, and the right mouse button only orbits the camera.

## Research ledger · 2026-09-13 · video and math follow-up

The accessible index/mirror evidence adds several useful implementation
patterns:

- Tsoding's [One Formula That Demystifies 3D Graphics](https://www.youtube.com/watch?v=qjWkNZ0SXfo)
  is a compact perspective-projection exercise. The visible chapters are
  `HTML Canvas`, `Screen Coordinates`, `3D projection`, `Z Translation`, `XZ
  Rotation`, `Wireframe` and `Why does it even work?`; the project uses the
  same inverse-depth principle in projected-error LOD decisions while leaving
  final projection to Qt RHI.
- The visible video [Y19Mw5YsgjI](https://www.youtube.com/watch?v=Y19Mw5YsgjI),
  `How One Guy FIXED Procedural Generation` by Game Dev Buddies, names the
  Oskar Stålberg/Townscaper path directly. Its visible chapters are `Oskar`,
  `Regular Grid`, `First Issue`, `Dual Grid`, `New Pieces`, `Grid Deformation`
  and `Stalberg Grid`. The transferable lesson is a small topological grammar
  that turns simple user placements into varied roofs, bridges and façades; it
  is a better fit for a future in-game authoring layer than storing millions
  of unique meshes.
- [A simple procedural animation technique](https://www.youtube.com/watch?v=qlfh_rv6khY)
  is mirrored with a chapter summary and source code in
  [animal-proc-anim](https://github.com/argonautcode/animal-proc-anim):
  distance/angle constraints, parameterized silhouettes and FABRIK are cheap
  ingredients for fish, snake, lizard and creature-like motion. Our next
  authored-rig seam can use the same fixed-step pose contract.
- The indexed [Make systems not games](https://www.youtube.com/watch?v=QPuIysZxXwM)
  material reinforces reusable, independently tested modules. That matches
  the current content/addon/editor contracts and keeps a large MMO idea from
  becoming one untestable scene.
- [XpG3YqUkCTY](https://www.youtube.com/watch?v=XpG3YqUkCTY), `How I Learned
  Procedural Generation` by Lejynn, describes a complete procedural low-poly
  terrain generator with a skybox, terrain and stylized water shader. Its
  visible chapters are `Terrain Generation`, `Coloring the Terrain`, `Diving
  into Shaders`, `Creating Vegetation` and `Exploring the Island`. The engine
  keeps the same seed/cell principle but validates every streamed cell and
  authoring delta locally.
- [J1sFBDQt8J0](https://www.youtube.com/watch?v=J1sFBDQt8J0) is indexed as
  Pixel Overload's pixel-animation tutorial. Its useful abstraction for this
  project is readable silhouettes, anticipation/overshoot and carefully chosen
  frame timing—not a literal pixel-art renderer.

- [U0a-IE5xawo](https://www.youtube.com/watch?v=U0a-IE5xawo), `The Trick To
  Instantly Make Your Game FUN` by Thomas Brush, and
  [Dtu1cozxL-Y](https://www.youtube.com/watch?v=Dtu1cozxL-Y), `I Turned a Boring
  Platformer Into an Addicting One` by Coding Quests, are game-feel references.
  The visible pages confirm their titles and context, but no complete
  transcript was exposed; therefore the implementation takeaway is limited
  to a testable `game feel` pass for movement, feedback, sound and world
  activity rather than attributing a specific recipe to either creator.

- [GXh0Vxg7AnQ](https://www.youtube.com/watch?v=GXh0Vxg7AnQ), `Simulating soft
  body animals` by argonaut, extends the same author's procedural-animation
  direction toward softer bodies. Together with `animal-proc-anim`, it
  supports keeping pose/constraint evaluation in a bounded fixed-step layer
  and letting the renderer consume a compact pose result.

- [nXrEX6j-Mws](https://www.youtube.com/watch?v=nXrEX6j-Mws), `Coding a Physics
  Engine from scratch!` by Zanzlanz, and
  [OSAOh4L41Wg](https://www.youtube.com/watch?v=OSAOh4L41Wg), `Simulating Atoms
  in C++` by kavan, reinforce a clean split between local simulation state and
  presentation. That is useful for the engine's deterministic physics seam,
  but neither video is treated as a specification for the MMO's physics.

- [VjgEOoCZ3Ys](https://www.youtube.com/watch?v=VjgEOoCZ3Ys), `I Simulated a
  Galaxy in Python` by DevPotato, is a recent small-scale physics/math
  experiment. It is relevant to a later orbital/space sandbox and to the
  project's globe-versus-local-coordinate distinction, not to the hot path of
  ground movement.

- [Nu8wLR4QqSE](https://www.youtube.com/watch?v=Nu8wLR4QqSE), `Crazy Computer
  Science Concepts (#1)` by Lattice, was resolved by title only in the visible
  pass. It remains an inspiration pointer, not evidence for a particular
  engine design.

- The visible pages did not expose complete spoken transcripts for these
  links. When YouTube exposes only title/chapters/description, the research
  process records those fields and refuses to turn comments, recommendations
  or search snippets into quotations from the video. This is the current
  answer to the transcript problem: use visible-page metadata now, and accept
  a supplied subtitle/audio file when exact wording or full coverage matters.

The visible-browser pass also resolved `b3cuul06hJc` as Absolute Terry
Davis's [451 - Exploring The Flight Simulator And First Person Shooter's Code
(TempleOS) [2015]](https://www.youtube.com/watch?v=b3cuul06hJc). The visible
chapter list is `Intro`, `Eagle Dive`, `Making The Map`, `How It Works` and
`Castle Frankenstein`. The transferable lesson is inspectable, direct data
ownership and a small map/scene pipeline—not a claim that the video supplies
the project's exact implementation.

The visible pass resolved the exact title for every supplied video, but did
not expose a complete spoken transcript for most of them. The pages provide
enough metadata to record these as bounded findings: `The Trick To Instantly
Make Your Game FUN`, `Simulating soft body animals`, `I Simulated a Galaxy in
Python`, `Coding a Physics Engine from scratch!`, `Crazy Computer Science
Concepts (#1)`, `I Turned a Boring Platformer Into an Addicting One` and
`Simulating Atoms in C++`. Comments, recommendations and search snippets are
not treated as quotations from any of those videos. Exact transcript work
still requires an exposed YouTube transcript or a subtitle/audio file; the
engine contracts do not depend on that missing text.

The TSEU note remains deliberately modest: `E/c_game²` is a tagged gameplay
energy ledger, not a new theory, a derivation of `G`, or a replacement for GR.
The log/exp identities are validated numerically for positive domains and
bounded dimensions; `sqrt` stays on the p=2 hot path.

## Assumptions and unresolved work

The planet radius is a provisional test value; a fully native C++ terrain
compiler/streamer, vertex-buffer or height-texture export, boats, richer NPC
dialogue, crowd avoidance, authoritative server reconciliation, production
asset compilation, animation clip playback/retargeting, native instancing,
GPU timestamp plumbing, vendor upscaler plugins and a sandboxed third-party
addon ABI still belong to later implementation phases. The TSEU-inspired ledger is a local
bookkeeping view;
it does not derive `G`, solve Einstein's equations or include vacuum energy by
default. The current analytic brush and shared low-poly figure are intentionally
compact authoring/render layers, not a production MMO globe renderer or final
character art pipeline.

## Patch notes · 2026-09-14 · pose geometry lifetime

The observed `IDLE → WALK/SPRINT` disappearance was isolated to the native
custom-geometry boundary, not to entity simulation or movement input. QML still
had the player/NPC row and the head primitive, but an unparented
`QQuick3DGeometry` pose variant could lose its lifetime when a `Model.geometry`
binding changed.

The surface host still owns terrain geometry through `QObject` and
`QQmlEngine.CppOwnership`. The former character pose-geometry path remains
available only to backend geometry diagnostics; it is no longer instantiated
by the live QML scene. The character regression now cycles `IDLE`, `WALK` and
`SPRINT` and checks that one rectangle model remains visible with the fixed-
step pose accents.

The same pass keeps the LOD seam curtains but gives their normals an
upward-biased lighting normal. They still cover T-junctions, but no longer
render as unlit black diagonal cracks under the inexpensive directional light.
Terrain cache eviction now schedules old native patches for deletion through a
QObject-owned cache, preserving the fixed geometry budget while QML finishes a
delegate handoff.

## Patch notes · 2026-09-14 · authored/skinned asset seam

The next render layer is now wired without changing the simulation, camera or
performance contracts. `backend/game_engine_assets.py` admits only local
allowlisted glTF 2.0/GLB sources, checks bounded source and referenced-buffer
sizes plus mesh, primitive, vertex, joint and animation counts, and publishes
an explicit `AUTHORED_SKINNED` or preview-fallback binding. The runtime reads
that manifest once, while each character row carries only its asset id, source,
instance rank, clip mapping and root-pose phase.

`GameEngineSurface.qml` uses QtQuick3D `RuntimeLoader` for the bounded authored
character slots. Each character has one active visual model: the imported
authored rectangle when it has real visual children, otherwise one primitive
rectangle while loading or after failure. There is no separate preview head,
limb mesh or live pose-geometry replacement. The loader receives the existing
entity scale, root offset, bob, lean, sway and squash, so movement, camera
orbit, terrain physics and render cadence remain untouched. A bundled
eight-vertex hero fixture proves that a real skin, two-joint skeleton and an
`Idle` clip cross the seam.

The current fixture intentionally exposes only `Idle`: `WALK`, `SPRINT` and
`AIR` still report `ROOT_POSE_ONLY` until authored clips and a proper animation
controller/retargeting layer are added. The authored rectangle remains visible
in that state because the root pose is valid and no second body is needed.
This pass proves asset admission, one-model rendering and safe fallback; it is
not yet a production content compiler or clip-blending system.

## Patch notes · 2026-09-14 · living item/world-state slice

Follow-up: BAG now selects individual inventory/equipment instances. A bounded
equipment repeater displays all equipped slots, with separate hand, chest and
head offsets. Explicit stale item IDs fail without selecting another item.
Backend and offscreen QML tests cover simultaneous four-slot equipment and
dropping the selected crown. Attachments currently follow the actor root and
bob; bone sockets and authored item meshes remain future work. The later
render-continuity pass below closes the intermittent preview-body issue by
keeping loader identity and pose transport separate and retaining a real
preview until imported visual children exist.

The GAME ENGINE now has a bounded item graph beside the existing character and
NPC graph. `game_engine_items.py` provides ten item definitions, one supply
container, seven rarity levels, two weighted loot tables and explicit visual
states for ground/container/inventory/equipped/pocket contexts. Instances keep
their own owner, quantity, condition, position, container and equipment slot.

The reset scene now shows an uncommon saber, epic moon shard, trash boot and a
lootable supply crate. The player starts with an equipped saber and compass;
the crate contains a rare jacket and legendary crown; a wandering NPC carries
an artifact totem in a pocket. The same native QtQuick3D entity repeater renders
ground items, while an equipped model attaches to the player. Item visuals
float/spin deterministically and use the rarity color ladder.

The PLAY surface now exposes `INTERACT`, `PICKUP`, `EQUIP`, `OPEN CACHE`,
`LOOT CACHE` and `DROP`. Proximity is checked in the backend; opening preserves
container contents, looting transfers them to inventory, equipping replaces a
slot, and dropping creates a new visible ground state. The item graph is part
of memory-only save/load, so the state survives a local session round trip.

Four deterministic ambient-life proxies now follow authored routes through the
same pose contract as real actors. A separate `game_engine_life.py` contract
assigns roles (fisher, traveler, scout, carrier), a 120-second world clock,
day/night schedules and a bounded `PLAYER_NEAR` stimulus. They are render-only
for this slice and therefore do not consume the fixed physics/NPC pool; the
future schedule, perception and promotion layer can turn selected proxies into
full NPCs without changing the QML row shape.

This is a vertical slice of the requested rich world, not a claim that final
AAA assets, combat AI, dialogue or an MMO server already exist. The next
layers are real clip playback/retargeting, richer quest/dialogue content,
population-scale scheduling and offline asset compilation for high-volume
streaming.

## Patch notes · 2026-09-14 · authored static item takeover

The item graph now crosses the authored/static asset seam for two bounded
fixtures. `gg-authored-saber.gltf` and `gg-authored-crate.gltf` are admitted by
the same local glTF 2.0 validator, but are classified as `AUTHORED_STATIC` and
kept separate from the skinned character budget. Item render bindings carry
their source, unit scale, instance rank and item-loader budget; the existing
ground/container/equipped context state remains authoritative.

QtQuick3D `RuntimeLoader` replaces the primitive only after success. The
primitive remains visible during an empty/error loader state, and the loader is
bounded to 24 authored item instances. The first pass therefore shows a real
imported saber in the world and equipment path plus an imported crate, while
unassigned armor, materials and creature items continue through explicit
primitive fallback. The character regression also checks that every
character-like row has exactly one active visual path.

## Patch notes · 2026-09-14 · gear tables and individual world use

The item graph now has a separate `game_engine_gear.py` table contract. It
contains 15 equipment slots, four starter gear specs, six runes, six gems,
three exact-order runewords, six gear enchantments, ten resource/material
definitions, five world stations, seven station recipes and five profession
rows. Runes and gems are item definitions with their own context-specific 3D
states, so a material can later receive an authored mesh without changing
socketing or inventory rules.

Gear instances retain slot, base type, socket capacity, ordered socket rows,
runeword match, enchantment rows, quality, base stats and derived modifiers.
Socketing validates the owned insertable and exact capacity; a runeword only
activates when its complete authored sequence and base type match. The starter
player can therefore build `Tir → Ort → Tal` into the saber and see
`Tideguard` plus its derived bonuses. Enchantments are a separate two-slot
layer, and station recipes consume bounded materials, award deterministic
quality and advance the profession row. Memory-only persistence includes the
gear and profession state.

`game_engine_npc_identity.py` adds seven named individuals across the three
physics NPCs and four ambient proxies. Each carries an occupation, personality,
needs, goals, inventory/equipment references, relationship value and an
eight-entry memory. At 2 Hz an individual can observe the player, seek food or
water, inspect a ground item, haul a cache, visit a station, gather, craft,
explore or rest. Calm physics NPCs may use that bounded target as their next
navigation target; player perception and the existing home-radius safety rule
still take precedence. Ambient people keep their render-only pool and now
expose the same individual row.

The architecture follows three useful external patterns: Diablo II's
socket/base/order validation, World of Warcraft's separated profession,
optional-reagent and quality layers, and data-oriented/batched NPC query
principles documented by Epic. These are design patterns, not imported game
content: [Arreat Summit runewords](https://classic.battle.net/Diablo2exp/items/runewords.shtml),
[Arreat Summit socketed items](https://classic.battle.net/Diablo2exp/items/socketeditems.shtml),
[WoW Dragonflight professions](https://worldofwarcraft.blizzard.com/en-us/news/23826545),
[WoW crafting quality](https://worldofwarcraft.blizzard.com/en-us/news/23827585),
[Mass Entity](https://dev.epicgames.com/documentation/en-us/unreal-engine/overview-of-mass-entity-in-unreal-engine)
and [EQS](https://dev.epicgames.com/documentation/en-us/unreal-engine/environment-query-system-in-unreal-engine).

This is still a rich vertical slice, not a finished MMO content compiler. The
next safe promotion is authored meshes for the high-value gear/material rows,
then richer dialogue, crowd simulation and population-scale policies while
keeping the identity and asset tables stable.

## Patch notes · 2026-09-14 · presentation-only DOS failover

The render contract now exposes two presentation stages: `RICH_3D` and
`DOS_2D`. Both consume the same fixed-step entity, terrain, item and NPC
snapshot. `game_engine_fallback.py` builds a bounded terminal map with glyphs
for the player, NPCs, loot, caches, props and terrain, plus a compact status
ledger. It is a renderer contract, not a second simulation.

The QML surface can hide View3D and show the DOS canvas without resetting the
world, changing the camera contract, dropping inventory, rebuilding NPC
identity or altering the fixed-step clock. A graphics-failure report records a
bounded reason and switches presentation only; `RETRY 3D` restores the rich
stage. The fallback is intentionally local and deterministic, so future
native graphics watchdogs can call the same seam after a driver/context loss.

The current implementation proves in-process failover. A total QtQuick3D
plugin or desktop-process failure would require a small outer native watchdog
or a separate fallback process; that is a later platform layer. The fallback
now has a bounded command grammar, while combat/quest actions and a
process-level watchdog remain later promotions.

## Patch notes · 2026-09-14 · canonical DOS command input

`game_engine_dos.py` now validates a small terminal grammar with bounded
lengths, argument counts, directions, movement modes and target IDs. `MOVE`
and `TURN` are finite input impulses through the normal 60 Hz tick path;
`PICKUP`, `OPEN`, `LOOT`, `EQUIP`, `DROP`, `NPC`, `TRADE`, `BUY`, `SELL`, crafting, SAVE/LOAD and the
presentation switches dispatch to the existing runtime methods. Unknown,
oversized or shell-like text is rejected and never evaluated. The last command
and bounded history are shown by the DOS renderer, while gameplay mutations
remain owned by the same canonical world state.

## Patch notes · 2026-09-14 · authoritative event journal

`game_engine_events.py` now provides the versioned `gg.game-engine.events.v1`
journal. State-changing operations append bounded records with a monotonic
sequence, fixed-step tick/time, actor, subject, target, human-readable text
and a sanitized JSON payload. Retention is capped at 256 events and payload
depth, keys, list sizes and text are capped before a record can reach QML or
memory persistence.

The host keeps the older compact event stream for existing panels, but the
structured journal is the authoritative audit trail. Loot rolls, content and
station crafting, socket insertion, enchanting, item pickup/open/loot/equip/
drop, NPC interactions, NPC world-intent changes and SAVE/LOAD boundaries now
carry their real IDs and outcome data. The DOS renderer receives the latest
journal rows as terminal lines from the same snapshot; it does not generate
or mutate gameplay state. The journal is included in the memory-only save
payload and restored before the LOAD transition is recorded.

This is an audit trail, not full event sourcing: canonical inventory, gear,
identity and world structures remain the source of truth. The next promotion
is to extend the same seam with bounded combat/quest transitions and then add
an outer process watchdog for failures that cannot be handled inside the
QtQuick3D process.

## Patch notes · 2026-09-14 · committed NPC world actions

Selected NPC identities now execute a bounded world-use pass at 2 Hz after
their decision pass. `GATHER` and `HAUL` move an existing canonical item
instance into the person's pocket and remove the real child reference from a
container. `SEEK_FOOD` consumes a real food instance, `SEEK_WATER` uses a real
water/cooking target, `CRAFT` consumes the person's actual recipe inputs and
adds the actual recipe outputs, while `REST`, `OBSERVE_PLAYER`, `INSPECT_LOOT`
and `EXPLORE` commit their durable memory/need/relationship consequences.

Every attempt is distance-, capacity-, cooldown- and resource-bounded. A
missing or invalid target does not mutate state; a rejected transition is
recorded as `BLOCKED` with the concrete reason. The durable person row exposes
`world_action` (`last_action`, target, outcome, time and count), the PLAY NPC
tracker renders it, and `NPC_WORLD_ACTION` journal rows preserve actor and
target IDs. This is the first real NPC-to-world transaction layer; combat,
quest schedules and fully materialized carried gear remain later promotions.

## Patch notes · 2026-09-15 · materialized NPC inventory and atomic trade

Every valid NPC identity inventory/equipment reference now has a corresponding
canonical item instance in `POCKET` or `EQUIPPED`. Reconciliation removes only
unreferenced carried rows for that identity, so a restored save or an editor
change cannot leave a textual item table disconnected from the actual object
state. NPC crafting preflights and mutates those same instances.

`game_engine_trade.py` adds a versioned item-for-item contract. `trade_items`
requires a live physical NPC inside the interaction radius with bounded LOS,
an exact player `INVENTORY` instance and an exact NPC `POCKET` instance. Quest,
container, soulbound and explicitly bound definitions are rejected. The two
whole instances, the player's legacy counts and the NPC's durable inventory
reference are committed under one lock; a bounded rollback restores all of
them if any transition fails. The NPC receives a `TRADE` memory, the event
journal receives `NPC_TRADE` with the real IDs, and the latest trade survives
the memory-only SAVE/LOAD payload.

The same operation is reachable from rich QML and the DOS grammar:
`TRADE [npc-id] give-instance receive-instance`. This first pass deliberately
keeps item-for-item exchange separate from the vendor gold ledger; it remains
the general NPC ownership transaction that the economy layer can reuse.

## Patch notes · 2026-09-15 · physical vendor economy

`game_engine_economy.py` adds a bounded authored vendor table and a memory-only
gold ledger. The starter `vendor.mira` row points at the existing living NPC
`npc-wanderer-01`, uses explicit buy/sell prices and keeps vendor account gold
separate from the player's wallet. Stock is discovered from the NPC's real
`POCKET` instances; the economy contract never duplicates stock as presentation
data.

`BUY` transfers one complete physical instance from the vendor to the player's
`INVENTORY`, while `SELL` transfers one complete player inventory instance to
the vendor's `POCKET`. Both operations enforce proximity, LOS, ownership,
tradeability, capacity and sufficient gold. Item transition, legacy counts,
NPC identity references, wallet/vendor balances, NPC memory and the event
journal are committed together, with bounded rollback on failure. The economy
view exposes only real offer instance IDs, prices and vendor presence, so QML
and DOS can address the same state. SAVE/LOAD persists the wallet, vendor
accounts, latest transaction and bounded history; external accounts, vendors
and database persistence remain future platform layers.

## Patch notes · 2026-09-15 · deterministic vendor restock and market pressure

The first vendor now has an authored restock policy: `loot.goblin_pocket`, a
12-second fixed-step interval, a six-instance tradeable stock limit and one
bounded roll per due pass. The runtime resolves only live vendor NPCs, checks
the normal world/item budgets, rolls the existing loot-table contract with a
portable seed and creates a real NPC `POCKET` instance. The instance retains
`origin`, `base_item_id`, `roll_table_id`, `seed`, `roll` and deterministic
affixes, so stock provenance survives the same SAVE/LOAD path as every other
item.

Quotes are now derived from the authored base row plus two bounded signals:
the number of matching physical vendor instances and the vendor's per-item
market memory. Player `BUY` increments demand, `SELL` and successful
`RESTOCK` decrement it, and buy/sell multipliers are clamped before explicit
half-up rounding. The current quote, base quote, demand and stock count are
returned in the offer and transaction rows; no separate price or stock cache
can become authoritative. Failed restock attempts also persist a concrete
status and audit event, while a cooldown prevents repeated mutation every
frame.

QML exposes the actual stock limit and successful restock count next to the
wallet and real offer buttons. DOS continues to consume the same economy
snapshot, and the account's market memory, restock counters, last restock and
transaction history are bounded in the memory-only persistence payload.

## Patch notes · 2026-09-15 · vendor needs and preference decisions

The vendor catalog now contains a bounded need profile and per-definition
preferences: target stock, preference priority, a buy-price bias and a
sell-to-vendor premium. These are authored decision inputs, not an alternate
inventory. Quotes expose the same preference data, so a wanted item can become
slightly cheaper for the player to buy and more valuable for the player to
sell while the vendor is below its target.

At each due restock boundary the live vendor NPC's actual identity needs are
read. An urgent hunger, thirst or fatigue need produces a persisted `HOLD`
decision and advances the restock clock once; otherwise the vendor evaluates
its target-stock gaps and selects only among bounded valid rolls from the
configured loot table. A selected result is materialized as the same physical
NPC `POCKET` instance as before, with the selected seed and provenance. The
decision, need snapshot, selected definition, account counters and event audit
survive SAVE/LOAD and are exposed to both 3D and DOS views.

## Patch notes · 2026-09-15 · NPC progression, gear pursuit and ascension

NPC identities now carry a versioned progression state next to their needs,
goals, memory, inventory and equipment. The state uses the same bounded XP
curve as the player and stores level, XP, base stats, deterministic spec/talent
allocation, paragon, ascension, profession levels and derived combat/travel/
crafting values. Level, profession and ascension changes are simulation data,
not UI badges, and survive the existing memory-only SAVE/LOAD path.

NPC power is recalculated only from canonical `EQUIPPED` item instances. The
score includes authored rarity/quality/level, real gear stats, sockets,
runewords, enchants and rolled instance affixes. A SCAVENGER/SCOUT therefore
targets actual ground or container gear, opens/loots the real instance, compares
it against the same slot and equips it only when the score is higher. The old
item is returned to the NPC pocket as a real instance; failed transitions roll
back. Item-for-item trade and vendor `SELL` use the same comparison seam, so a
NPC can become stronger through an actual exchange as well.

Crafting reads the NPC's actual profession level, produces the corresponding
quality through the existing gear recipe contract, grants profession XP and
can equip a crafted upgrade. Successful world actions grant bounded XP once
per committed action journal count. At level 60, real paragon accumulation
can trigger a bounded ascension gate that resets the level while preserving
the persistent ascension stat bonus. `NPC_PROGRESSION` and
`NPC_POWER_CHANGED` journal rows expose the reason and before/after values.

Rich QML and the DOS fallback consume the same identity progression rows; the
fallback labels NPCs with level/power while remaining presentation-only. The
current implementation is a durable vertical slice for individual growth,
loot pursuit and gear power. Combat outcomes, quest rewards, faction/economy
strategies and daily schedules now extend the same canonical contracts;
authored population-scale progression policies remain future work.

## Patch notes · 2026-09-15 · authoritative living-world loop

The next simulation layer is now real rather than a presentation stub.
`game_engine_combat.py` owns bounded actor health, armor, damage, cooldown,
engagement, defeat counts and respawn timestamps. The host resolves a physical
close-range attack only against a live NPC inside the existing distance/LOS
contract. NPCs retaliate from the same fixed-step state; defeat freezes the
physical actor, creates a real `GROUND` item instance from the existing loot
table, grants player XP, changes that individual's faction disposition and
records memory plus an event-journal payload.

`game_engine_quests.py` adds a data-driven catalog with giver proximity,
objective events and explicit reward claiming. Defeat, pickup, equip and craft
events advance real quest state. Claiming is atomic across quest progress,
inventory instances, gold, XP and faction reputation, with rollback on a
capacity or definition failure. `game_engine_factions.py` keeps player
standing and per-person disposition durable, while
`game_engine_schedules.py` gives each identity an authored occupation day;
critical needs and actionable world targets can override a calendar slot.

The combat, quest, faction and simulation-clock state is included in the
memory-only SAVE/LOAD payload. A restored defeated NPC is represented as
`DEAD` in the same physical NPC row, and respawn remains governed by the
fixed-step clock. Rich QML and the DOS fallback receive the same actor,
objective and reputation views; DOS adds compact HP/quest/reputation lines but
does not simulate a second world. The new regression covers the complete
accept → attack → defeat → loot/XP/reputation → claim → SAVE/LOAD/fallback
path.

## Patch notes · 2026-09-16 · dialogue, social encounters and living population

`game_engine_dialogue.py` now supplies bounded authored choice graphs. The
player's `INTERACT` action opens a real tree for the nearby identity, while
`TALK npc-id choice-id` continues it from the saved node. Choices are applied
by the host to the canonical quest, faction, relationship and memory stores;
an invalid quest effect rolls those stores back together with the dialogue
state. Every successful choice also emits a `TALK` objective event, so later
quest chains can bind to conversation without UI-specific logic.

`game_engine_social.py` adds deterministic nearby-pair selection with a
cooldown, affinity, trust, meeting count and bounded history. The 2 Hz social
pass writes both participants' memories. A hostile authored pairing can enter
the existing combat resolver; a defeat creates the same physical ground loot,
NPC XP/progression and `DEAD` actor state as a player encounter. Thus NPC
combat is an event in the world ledger, not an animation-only interaction.
Negative remembered affinity is also a real input to future pair selection, so
a repeated meeting can remain tense after its first encounter rather than
resetting to a renderer-only greeting.

The living-world boundary now promotes one nearby ambient proxy every twelve
simulation seconds, up to a small explicit budget. Promotion removes the
proxy and creates a pooled physical NPC at its deterministic live position,
retaining the same identity, needs, inventory, gear, progression and memory.
The render row count therefore stays bounded while the authoritative actor
population becomes more detailed over time. The promotion set, dialogue,
social relations and simulation clock are all persisted in the same
memory-only payload and restored before the next snapshot.

Rich 3D and DOS consume the resulting `dialogue`, `social` and `living_world`
views. The terminal can start and choose conversations with the same command
grammar, while both surfaces continue to receive one authoritative snapshot.
This is the next durable seam for authored quest chains, faction-driven
encounters and eventually larger population batches; no renderer owns a
second NPC state.

## Patch notes · 2026-09-16 · authored frontier content packs and world events

`game_engine_content_packs.py` now provides a bounded, atomically activatable
content-pack seam. The first `pack.tidefall-frontier` pack adds twenty real
item definitions with explicit GROUND/CONTAINER/INVENTORY/EQUIPPED/POCKET
visual states, three loot tables, four gear recipes, materials, stations,
socketables, runes, gems, runewords, enchants, authored asset bindings, named
NPC identities, physical and ambient population rows, dialogue trees, quest
chains and scheduled faction events. The pack is data merged into the same
catalogs; it is not a second rules engine or a UI-only showcase.

Activation rebinds item, gear, NPC, dialogue, quest, vendor, asset and event
catalogs under one rollback boundary. Its initial world rows are materialized
as canonical `GROUND` item instances, and every authored asset is inspected
through the existing local glTF validation seam with a bounded primitive
fallback. The selected pack IDs, generated instances and world-event state
are included in the existing SAVE/LOAD payload, so a restored DOS session and
the rich renderer observe the same content selection and item ownership.

`game_engine_world_events.py` advances four deterministic Tidefall events on
the fixed-step clock. A start produces a real reward or loot-table roll,
updates player faction standing and writes participant memories; completion
is recorded in the bounded world ledger. `PACK` and `EVENTS` are terminal
commands, while the QML surface exposes the same activation and event summary.
The result is a larger authored world layer on top of the durable simulation
contracts, with rendering, camera, animation and DOS failover budgets left
unchanged.

## Patch notes · 2026-09-17 · render continuity and movement transport

The movement hitch had two independent causes. The QML entity signature was
including the authored asset's fixed-step animation phase, so every moving
character replaced its static `entityRow` and could re-evaluate its
`RuntimeLoader`, materials and equipment tree. Static loader identity now
contains only the stable asset/source/budget fields; pose, transform and item
bobbing travel through `entityDynamic`. Stable `renderKey` rows therefore keep
their delegate identity across movement and cell changes.

The loader handoff also checks the actual imported child scene. A successful
`RuntimeLoader` status alone no longer hides the fallback; the one primitive
rectangle remains until a visible imported model/geometry child exists. Once
the child exists, the authored rectangle is the only active character model.
The authoritative asset binding still decides eligibility and QtQuick3D owns
decoding.

Finally, the keyboard movement path now applies input to the same locked
runtime state but returns `gg.game-engine.render-snapshot.v1` directly. Full
inspector snapshots remain available for commands and UI cadence, while a key
transition no longer parses the complete inventory/NPC document. In the
pack-world offscreen regression, render updates fell from roughly 48 ms to
roughly 23 ms and 360 fixed-step movement frames retained all 18 character
visual paths with zero body gaps.

The desktop follow-up exposed the remaining visual edge case: the bundled
hero intentionally contains only `Idle`, while NPCs enter `WALK` as soon as
the simulation starts. A compact render refresh now recomputes the asset
binding for the current fixed-step motion state, so `ROOT_POSE_ONLY` reaches
QML instead of leaving a stale `READY` value from the initial snapshot. The
authored rectangle remains the single active character model in root-only
motion; the primitive rectangle is created only while the authored loader has
no usable visual child. QML still matches a ready clip name to the current
motion state, so a reconnect cannot turn an old `Idle` binding into a false
takeover. Ambient actors use the same bounded authored slots, keeping the
whole visible population on one rectangle contract instead of mixing it with
the retired detailed preview body.

## Patch notes · 2026-09-17 · authored low-poly crowd pilot

The visual fallback is now an actual shared low-poly humanoid geometry rather
than a semantic cube/rectangle label. It contains one head, torso, limbs and
feet inside one cached `QQuick3DGeometry` object (280 vertex records and 356 indexed
triangles), so a missing or not-yet-loaded authored asset cannot leave a head,
body or alternate pose object behind. The QML fallback uses the same object
for every character delegate; the simulation, camera and fixed-step budgets do
not change. The older Qt helper path is a 12-segment/6-ring shared sphere only
for non-character rounded props, never the dense built-in sphere.

The first real crowd asset is Kenney's official Blocky Characters 2.0 pilot,
copied locally with its CC0 license and texture. The validator reports it as
`AUTHORED_NODE_ANIMATED` / `GLTF_NODE_TIMELINE`: it has 27 named clips and
separate node-transform animation, but no skin. The host therefore selects it
only for NPC/ACTOR roles and a small shared instance budget; the timeline
adapter disables every imported clip and enables exactly the clip named by
the fixed-step `IDLE/WALK/SPRINT/AIR` binding. The player keeps the existing
skinned fixture until a proper retargeted hero/gear path is introduced.

Google image search is treated as a style/reference tool, not an asset
provenance source. Future hero and modular equipment work is reserved for
official CC0, rigged/retargetable packs such as Quaternius Universal Base
Characters and its animation/outfit packs; those are not silently bundled in
this patch. RenderWare/OpenGL projects were likewise not copied into the
engine: their useful ideas are VFS/manifest boundaries, cell streaming, LOD,
instancing, object pools and offline asset compilation, while the current
renderer remains original fixed-step Python plus Qt Quick 3D/RHI.

## Patch notes · 2026-09-18 · original clay low-poly crowd style

The live NPC/ambient visual no longer uses the blocky imported pilot. The
catalog now names the replacement honestly as `PROCEDURAL_GEOMETRY` with
`QQUICK3D_GEOMETRY` format and `FIXED_STEP_POSE_BUCKETS` animation. It is a
real runtime-generated 3D asset: one indexed mesh, 550 vertex records, 744
triangles and a 40-byte position/normal/RGBA-color stride. The fixed-step
state still has 32 deterministic phase buckets, but the live crowd reuses one
stable neutral geometry object and expresses those buckets through node
transforms instead of swapping meshes. The seven visible NPC/ambient crowd
slots therefore reuse geometry instead of loading seven textured scenes; the
player keeps the separate authored/skinned seam.

The new silhouette uses a rounded torso and pelvis, faceted head, hair cap,
eyes, nose, ears, hands, shoulders, trousers and rounded boots. Its material
is one matte dielectric `PrincipledMaterial` with vertex colors enabled; no
texture lookup, dense sphere or second character model is involved. Skin,
cloth, hair, boots and accent colors are therefore part of the mesh's actual
render contract, while QML still applies the same root bob/lean/sway/squash
and the backend still owns the fixed-step state.

## Patch notes · 2026-09-18 · authored clay hero promotion

The player slot now selects the canonical Blender-generated
`authored/gg-clay-hero-a.glb` through the existing local glTF admission seam.
It is a real skinned asset with 18 joints, 32 skinned primitives, six named
equipment sockets and the complete `Idle/Walk/Sprint/Air` clip contract. The
simulation still publishes the same fixed-step motion state, phase, root
offset and bounded authored-instance rank; only the visual implementation of
the player slot changes.

The Blender generator also emits a separate-glTF compatibility alias at the
historical hero URI for an already-running desktop process. `RELOAD` can then
rebind the QML RuntimeLoader without terminating the application. A narrow
source migration in `GameEngineSurface.qml` maps that old URI to the canonical
GLB; new processes use the canonical backend binding directly. No kill/restart
is part of the asset takeover path, and no second character body is created.

## Patch notes · 2026-09-26 · Blender character assets in GAME ENGINE

The player now selects the original `GG_Codex_Original` model from the visible
Blender scene. WANDERER, GUARDIAN and CRITTER use `CharacterFlow`, `Riftclaw`
and `Mossjaw`. The regular crowd cycles deterministically through seven more
GG Codex models, replacing the separate procedural crowd silhouette wherever
an authored instance is admitted.

`tools/blender/export_gg_codex_characters.py` duplicates each source mesh and
90-bone rig into a temporary Blender collection, maps the source rig's spine,
neck and shin names to the shared Blender `Idle`, `Walk`, `Sprint` and `Air`
clips, adds equipment socket nodes, and writes self-contained GLBs under
`qml/assets/authored/characters/`. The editable Sandover scene and its source
character rigs remain untouched. The existing eight-character RuntimeLoader
budget and single-model fallback still govern the live viewport.

The Kenney CC0 GLB remains locally validated as a reference/import regression
asset, but it is no longer selected for the live crowd. Google image results
and commercial game screenshots remain style references only; they are not
copied into the project and do not provide asset provenance. The style
contract is intentionally broad: readable exaggerated silhouettes, soft
faceting, muted matte colors and a small triangle budget inspired by the
user's Sly/Jak/Ratchet/WoW/Diablo direction without reproducing a protected
character or texture.

## Patch notes · 2026-09-18 · native clay asset kit

The next visual layer is now live for items and ordinary world props. The
asset table and render binding use `GG_CLAY_ASSET_KIT` with
`PROCEDURAL_GEOMETRY`, `QQUICK3D_GEOMETRY`, a 40-byte position/normal/RGBA
vertex stride and a bounded cache of 96 families. The runtime generates real
indexed meshes for weapons, armor, shields, chests, tools, trinkets, quest
objects, plants, crystals, food, consumables, lanterns and totems. World
props, ramps, houses and lights use the same native geometry seam. The mesh
builders are original runtime geometry; references remain style inspiration
only and no third-party model or texture is copied.

All five item contexts (`GROUND`, `CONTAINER`, `INVENTORY`, `EQUIPPED`,
`POCKET`) retain the same asset identity and state data. Ground instances keep
their deterministic bob/spin, while equipped instances attach to the player
without a second body or a loader per frame. The QML bridge applies a cached
geometry object at the host-ready event boundary because QtQuick3D can resolve
`Model.source` before the desktop host is attached. This closes the actual
initialization race that left a primitive source or an empty model behind;
normal current-host rendering contains no item/prop primitive fallback.

The runtime snapshot now reports `QTQUICK3D_NATIVE_GEOMETRY`, separate
procedural/authored item counts and a world-asset budget. Offscreen tests cover
native item, equipped, prop and material bindings, while the existing DOS
presentation continues to consume the same canonical item/NPC/world state.
No movement, camera, fixed-step or DOS contract was changed.

The world side now uses the same explicit seam rather than asking QML to
guess a primitive from an entity id. Each non-character world row carries a
native asset binding for a stable family: rock, mangrove, shrine, barrel,
ramp, Tidefall house or lantern. The current starter scene has 32 such rows,
all within the 96-family cache budget. The item binding reports runtime
resolution and indexed topology explicitly; it no longer publishes zero
geometry counts for meshes that are created lazily by the cache. That keeps
the snapshot honest while preserving lazy loading and the DOS presentation
fallback.

## Patch notes · 2026-09-17 · world-scale visibility calibration

The first-island view no longer treats a small 5x5 interest set as the whole
visible world. The authoritative world contract now keeps a bounded 7x7
gameplay set and publishes a separate 21x21 render set, both with explicit
coverage diameters and camera clip values. QML sizes its floor/water coverage
from the render contract and renders `ORBIT` cells as real low-cost HLOD
tiles. The character rectangle remains at authored metre scale;
the camera starts farther away and can still zoom from 6 m to 48 m, so scale
and visibility are corrected at their actual contracts rather than by shrinking
characters or adding a second visual path.

## Patch notes · 2026-09-18 · native asset metre-scale binding

The native clay asset kit now has an explicit scale boundary. Runtime-generated
world props and item meshes are built in gameplay metres, while QtQuick3D's
built-in `#Cube`/`#Sphere` compatibility meshes remain in their 100-unit
primitive space and alone use the `sceneScale` conversion. QML binds the scale
factor directly to the actual geometry object (`worldPropGeometry` or
`itemGeometry`) instead of a secondary boolean that may evaluate before an
asynchronous host geometry callback arrives.

This matters because a valid custom mesh can otherwise be present, indexed and
material-bound while still being rendered at approximately one percent of its
intended size. The QML regression now asserts native prop, ground-item and
equipped-item scales in addition to checking source-free geometry and vertex
colors. The single-model rule remains intact: no hidden duplicate body or
per-frame loader was added to repair the binding.

## Patch notes · 2026-09-18 · stable character geometry during motion

The live character fallback now keeps one native clay body mesh for the full
life of each QML entity delegate. The fixed-step animation snapshot still
publishes `IDLE`, `WALK`, `SPRINT` and `AIR`, phase, bob, lean, sway and squash;
those values are applied as deterministic node transforms. The render seam no
longer swaps a `QQuick3DGeometry` object whenever a pose bucket changes.

That swap was the actual PLAY regression: the backend and QML visibility
state remained valid, but QtQuick3D could detach the changing vertex buffer
during a render pass, leaving only a head/other prop or an empty body. The
offscreen asset regression now verifies that all visible procedural characters
share the same geometry object after the moving snapshot. Authored RuntimeLoader
assets remain a separate, bounded import path and are not duplicated to repair
the procedural crowd.

## Patch notes · 2026-09-25 · authored cove village and island surface

### What the user wanted

Make the island's actual landforms and assets read more like a cohesive
PlayStation-era coastal adventure village, using Sandover Village as a broad
reference. Camera distance and editor visibility are separate controls; this
pass changes neither camera behavior nor the Game Engine inspector buttons.
No game screenshot or image asset is part of the patch.

### Findings

- The playable island comes from one analytic height field shared by rendered
  terrain, player movement, navigation and water depth. Replacing it with a
  render-only sculpt would make those systems disagree.
- The starter village previously spent its 32-prop budget on seven repeated
  huts, eleven palms, a few landmarks and six straight path pieces. The
  existing family cache and authored static GLB seam could support more
  distinct silhouettes without growing that budget.
- One material per terrain cell made each 16 m patch read as a color tile.
  Near terrain already had continuous shared heights, so color belongs on the
  sampled vertices; distant HLOD cubes still need their own small biome
  palette because built-in cubes have no authored vertex colors.

### Decisions and implementation

- The shared height field now has an open low village green, separate raised
  windmill and northern headlands, an uneven shore and a cut-in southern cove.
  It remains deterministic and analytic, so physics and navigation follow the
  visible land.
- Terrain patches use a 48-byte position/normal/UV/RGBA vertex record and one
  shared vertex-color material. Sand, grass variation and exposed rock blend
  across cell edges. Far HLOD tiles keep reusable per-biome materials.
- The same 32 starter slots now hold seven enterable huts with four roof
  variants, four palms, three mangroves, two rock clusters, the existing
  shrine and barrel families, a windmill, market stall, fish rack, skiff,
  connected steps/paths/boardwalk and a pier.
  Existing mangrove and lantern GLBs use the authored asset path; native
  geometry remains the bounded fallback. House deck, doorway, collision and
  NPC spawn contracts stay unchanged.
- Pier and boardwalk supports now extend below their decks at the shallow
  cove. The dock sits at the cove's beach/water transition rather than far out
  over deep seabed.

### Research behind the choices

The official [Naughty Dog retrospective on Jak and Daxter](https://blog.playstation.com/archive/2017/08/24/extended-play-how-naughty-dog-went-from-crash-to-jak-daxter/)
describes a continuous explorable world and the use of LOD to protect that
experience. PlayStation's [20-year reflection](https://blog.playstation.com/2021/12/03/jak-and-daxter-turns-20-reflections-from-playstation-studios-and-friends/)
emphasizes reachable places and buildings whose interiors agree with their
exteriors. The implementation applies those principles to original GG shapes;
it does not recreate Sandover's layout or copy its models.

Epic's documentation on [landscape materials](https://dev.epicgames.com/documentation/unreal-engine/landscape-materials?application_version=4.27)
and [HLOD](https://dev.epicgames.com/documentation/unreal-engine/world-partition---hierarchical-level-of-detail-in-unreal-engine)
supports the separation used here: blend terrain layers on detailed geometry,
then retain a cheaper far-field representation. Qt Quick 3D documents the
[custom geometry color attribute](https://doc.qt.io/qt-6/qquick3dgeometry.html)
and [vertex-color material switch](https://doc.qt.io/qt-6/qml-qtquick3d-principledmaterial.html)
that carry that blend without adding texture files.

No tests were run for this patch.

## Patch notes · 2026-09-27 · Planet horizon, sky and distant island

### Research findings

- Qt Quick 3D can draw a `SceneEnvironment.SkyBox` from a generated cubemap.
  `ProceduralSkyTextureData` exposes separate top/horizon/ground colors and a
  512×512 low setting; Qt warns that generating the texture can take time on
  embedded hardware. This renderer creates one fixed low-resolution sky at
  load, rather than regenerating or animating it per frame. See the official
  [SceneEnvironment](https://doc.qt.io/qt-6/qml-qtquick3d-sceneenvironment.html)
  and
  [ProceduralSkyTextureData](https://doc.qt.io/qt-6/qml-qtquick3d-helpers-proceduralskytexturedata.html)
  references.
- Qt's depth fog is evaluated in the fragment shader of supported materials,
  not as a separate full-screen pass. It can fade distant meshes to the same
  color as the sky/water seam. See the official
  [Fog type](https://doc.qt.io/qt-6/qml-qtquick3d-fog.html).
- Epic's Sky Atmosphere uses lookup tables to approximate planetary
  scattering and aerial perspective; its docs call out those low-resolution
  lookups as a performance optimization. HLOD groups static meshes into proxy
  geometry/materials to cut far-field work. Those are the appropriate
  production patterns; importing an entire second renderer is unnecessary
  for this one-island test map. See Epic's
  [Sky Atmosphere](https://dev.epicgames.com/documentation/unreal-engine/sky-atmosphere-component-in-unreal-engine)
  and
  [HLOD overview](https://dev.epicgames.com/documentation/unreal-engine/hierarchical-level-of-detail-overview-in-unreal-engine).

### Changes in this slice

- The old far-water cube had a finite square edge, the scene cleared to a
  single flat blue color, and the normal camera clipped at 240 m. Together
  these produced the visible rectangular seam and abrupt island disappearance.
- Replaced the far cube with one shared curved-ocean cap aligned to the
  existing 1,000 km planet-radius contract. The mesh has 24,577 vertices and
  49,024 triangles, is generated once, and uses a radial color transition
  whose outer tint matches the procedural sky's ground-horizon color. It
  costs one static geometry draw instead of a moving water wall.
- The camera's far clip now follows the geometric horizon estimate and the
  island's distance, with depth fog blending the island and water before the
  clip boundary. The existing Blender island terrain/environment GLBs remain
  the far landmark; at about 33,700 triangles combined they are a bounded
  cost for this single test island, so no extra billboard asset was added.
- Camera, dynamic actor and local wave positions now use the same curved
  tangent-frame height mapping. The near analytic wave mesh was already in
  metres but had been scaled by 0.01, shrinking its 144 m span to 1.44 m. It
  now keeps metre scale and conforms to the local ocean curvature.
- The simulation, navigation and collision heightfield remain unchanged.

### Limits and next tier

This makes the visible ocean curved and allows the camera to rise far enough
to see the island against a planetary water surface. The gameplay simulation
still uses a local tangent plane: it does not yet wrap movement around to the
planet's far side or rotate gravity/navigation with latitude. The island also
still uses its ordinary Blender GLBs at distance; a Blender-authored lower
triangle HLOD/impostor is the next step if more islands or many far landmarks
are added. Qt's GPU timing counter is not connected, so the renderer budget
here is geometric/accounting evidence, not a measured frame-time claim. The
procedural sky texture's startup generation and the new live appearance have
not been timed or visually verified in a relaunched client. No tests were run.

## Patch notes · 2026-09-26 · OpenGL/RenderWare comparison and console render path

### Facts

- [TheCherno/OpenGL](https://github.com/TheCherno/OpenGL) describes itself as
  an OpenGL-Core work in progress and learning/sandbox project. It is not a
  finished game engine and does not provide this game's player controller,
  platformer movement or spell simulation.
- [aap/librw](https://github.com/aap/librw) is an MIT-licensed, cross-platform
  reimplementation of much of RenderWare Graphics. Its scene/frame hierarchy,
  geometry/material organization and separated renderer/device interfaces are
  useful references. Its README calls PS2 rendering a test path; its own
  architecture notes list renderer and animation gaps.
- [sigmaco/rwsrc-v3.7.0.2](https://github.com/sigmaco/rwsrc-v3.7.0.2) labels
  itself RenderWare 3.7 source but states that EA/Criterion copyrights are
  reserved and gives no open-source license. It is not treated as reusable
  source material.
- GAME ENGINE is currently a deterministic 60 Hz Python simulation with a
  Qt Quick 3D scene using Qt's RHI selection. Neither linked graphics project
  is a drop-in source for the movement, grapple, water physics or abilities.

### Decisions and implementation

- Keep the existing simulation and Qt RHI boundary. Adopt applicable
  RenderWare-era renderer discipline: bounded geometry, material reuse,
  explicit quality budgets and effects grouped into fewer render objects.
- Add `PS2_CLASSIC` as the default render policy. It renders at a controlled
  internal scale, disables temporal AA, ambient occlusion, filmic tonemapping,
  point lighting and dynamic shadow maps, and keeps the existing fixed-step
  gameplay contract untouched.
- Replace one cube Model/material per particle with one indexed,
  vertex-colored geometry batch of crossed sprites. The batch is capped at
  256 visible particles; it makes one scene geometry/material binding rather
  than creating a QML Model for each particle.
- Use a 33×33 visible water grid under `PS2_CLASSIC` and retain the shared
  analytic wave function used by swimming and vehicles. Other profiles retain
  the 49×49 mesh. This lowers render sampling without changing the wave
  simulation or collision query.
- Stop reporting a guessed GPU draw-call count. The inspector now says the
  GPU counter is unavailable until a native renderer query is connected.
- No source, proprietary assets, character skeletons or animation data were
  copied from those repositories. Open-source code reuse can be assessed
  separately if the engine later moves to a native RenderWare-compatible
  renderer; the restricted RenderWare source is excluded.

### Assumptions and remaining work

The console profile is a renderer policy, not a full PS2 emulator and not a
substitute for authored animation, level design or gameplay physics. The
current water renderer still updates on its existing timer; GPU frame pacing
and actual draw counts still need a native Qt RHI profiling bridge. No tests
or live application restart were performed for this change.

## Patch notes · 2026-09-27 · Sandover ambient life groups

### Facts

- The starter island now has twenty deterministic ambient resident proxies;
  the Tidefall pack contributes four additional rows, with a shared cap of
  twenty-four. These are render and schedule proxies, not twenty-four extra
  full physics/AI actors. The existing promotion seam can convert up to four
  nearby residents into pooled NPCs, one every twelve simulation seconds.
- `tools/blender/build_gg_sandover_living_world.py` authors the fauna and
  cloud meshes in the existing `GG Sandover Village` Blender scene and exports
  three grouped GLBs. The bird group has 18 birds, 54 joints and 3,240
  triangles; the fish group has 24 fish, 48 joints and 3,456 triangles; one
  cloud bank has 480 triangles. The combined geometry is 7,176 triangles
  across 15 material primitives and about 0.9 MB of GLB data.
- The flock and school each use a single skinned GLB and one `RuntimeLoader`,
  with per-member Blender bones and the `SandoverBirdFly` / `SandoverFishSwim`
  loop. The cloud bank uses one static GLB and a cheap game-side drift path.
  This avoids one QML object or physics body per bird/fish, but a grouped GLB
  still has multiple material primitives and is not claimed to be one GPU draw.
- The extra residents reuse the existing shared crowd geometry and bounded
  authored-character path. Population schedules and deterministic movement
  stay in Python; the existing renderer owns their visuals. The existing
  authored-character RuntimeLoader cap is still eight, so excess residents
  currently use the shared procedural crowd fallback. That fallback is a
  known gap against the requirement that character animation come from Blender.

### Decisions and limits

- Keep the ambient, physical NPC and wildlife-group budgets separate. A future
  AI-controlled resident can be promoted into the existing actor pool without
  making every visible bird, fish or villager run full AI each frame.
- Do not simply raise the eight-character loader cap to twenty-four. The next
  crowd step needs a Blender-authored, low-joint/LOD representation or a
  measured instanced animation path so the increased population does not bring
  back the movement-time lag.
- The authored wildlife paths are an initial island-scale pass. The bird flock
  and fish school follow bounded group loops; resident routes remain small
  deterministic schedules. These are not yet collision-aware flocking,
  migration, navmesh paths, or a complete boat-and-wildlife ecosystem.
- The QML pane lifecycle has one `onPaneLiveChanged` owner; it resumes the
  existing runtime and retries the two Blender animation bindings there.
  Menus, camera and island terrain are unchanged by this work.

The Blender exports and source scene were updated locally through the visible
EXT Blender sidecar. The currently open GAME ENGINE process may need its normal
reload/reopen to pick up the Python population change. No tests were run, no
GitHub push or release was made, and the GPU frame-time impact has not yet been
measured in a relaunched client.

## Patch notes · 2026-09-27 · Blender crowd animation LOD

### Original intent and source review

The current island is a compact playable world for proving movement, water,
vehicles, interaction, animation and many visible residents before expanding
the map. GAME ENGINE and EXT remain creation tools; the standalone game is the
player client. The editor menus and camera controls have their own role and
were not changed here.

The earlier game research was reviewed against the open primary sources again:
Naughty Dog's Jak postmortem describes separate LOD schemes for creatures and
backgrounds, Insomniac's Ratchet postmortem describes shared LOD/instancing and
early gameplay prototypes, and Rare's Sea of Thieves technical art talk
describes a much more expensive FFT/GPU water system. RenderWare's `librw` is
an MIT graphics reimplementation with a limited PS2 path; TheCherno/OpenGL is
an educational OpenGL project. Neither is a drop-in physics, animation or
world engine for this Qt Quick 3D application. The archived RenderWare source
has no open license and was not imported. The supplied YouTube pages were
throttled during this review, so no new claim here depends on their transcripts.
The detailed game-by-game notes remain in `docs/PS2_ACTION_ADVENTURE_RESEARCH.md`.

### Findings and implementation

- The live Blender scene contains the original GG character meshes, a 90-bone
  source rig and the project's own eleven locomotion actions. Before this
  change only eight full-rig `RuntimeLoader` characters could be active. The
  default render snapshot contains 27 characters: one player, six pooled NPCs
  and twenty ambient proxies. Nineteen of those figures previously used the
  shared procedural fallback.
- `tools/blender/export_gg_codex_crowd_lod.py` creates temporary copies of
  three GG character meshes in EXT. Small facial, finger and toe weights are
  transferred to retained ancestor joints, leaving a 23-joint rig while
  preserving the eleven authored action clips. The original .blend stays
  editable and unchanged. Original flat material colors are baked into a
  per-corner vertex-color layer so each GLB has one material primitive rather
  than 18–22. The three exports are 624 KB, 631 KB and 823 KB; all were
  admitted by the existing asset inspector as skinned GLTF with eleven clips.
- The asset catalog retains the first eight full-rig slots. Later crowd ranks
  select the lighter Blender exports, up to a total authored crowd budget of
  32. If a LOD export is absent or invalid, that rank stays on the existing
  fallback rather than loading an extra full rig. The GAME ENGINE asset panel
  now reports the total crowd budget and the separate full-rig cap.
- A local read of 200 idle compact render snapshots averaged about 2.0 ms
  with 68 render entities. This is only Python snapshot time in a separate
  process. It is not a GPU measurement or proof that the live game runs faster.

### Remaining work

The new figures have not been timed in the visible Qt renderer or played in a
fresh game window. `RuntimeLoader` still has per-instance node and material
cost, and 23-joint assets are not GPU instancing. If the crowd becomes a frame
bottleneck, the next step is a measured Blender-authored pose LOD or native
instanced crowd renderer with per-figure phase data. The sea, boats, gameplay
systems, editor panels and original source scene were not changed by this pass.

## Patch notes · 2026-09-27 · World scale, equal double jump, sea-wide life

### Research read again

Session 62's sources were read again before this change. Naughty Dog's Jak and
Daxter postmortem (Stephen White, 2002) was re-read in full for the parts that
decide scale and life: physics is integrated in seconds, not frames; creatures
and backgrounds use different LOD schemes; distant shapes stay visible as
simplified flats so a landmark can be seen and then walked to. The practical
rule taken from that, and from the already recorded Ratchet postmortem, is
that jump height is measured before the art is locked. Insomniac's note that
early one-bone prototypes were used to test height, speed and timing is why
the roof line below is a jump result, not a guess in Blender. Rare's Sea of
Thieves technical art talk stays the reason the water simulator was not
replaced: their FFT sea and raymarch-free clouds are a heavier system than
this playground should copy. What transfers is the cheap part: clouds and
creatures are repeated, art-directed groups, not a unique simulation per
animal. No proprietary meshes, skeletons or levels were imported.

### What changed

- The authored island, its terrain and its props expand together by
  `WORLD_FEEL_SCALE` (1.85) around the origin. Slopes stay the same because
  horizontal distance and height scale together. Sea level stays 0. The
  render radius, horizon clip and water shader are unchanged.
- Hut roofs in the island environment are raised to the palm-crown clearance
  (4.10 m in authored space, 7.59 m after the scale). A full-hold single jump
  is about half of a perfectly timed double jump: both hops add about the
  same height when the second press is at the apex. An 80% timing, taken
  while still rising at about 20% of jump speed, reaches that roof and crown.
  The roof is walkable once the body is up there; the walls do not shove a
  character who is standing on it.
- Birds, fish and clouds are the existing Blender groups, drawn as a fixed
  budget (3 flocks, 3 schools, 5 cloud banks). Each copy is anchored to a
  world cell with its own phase and size, and fish are pushed off the island
  onto the sea. Moving reveals different groups; returning to a cell shows
  the same ones. They are not physics actors.

### Limits

The 80% and perfect hop heights are fixed-step measurements with the jump
held, then released for one frame so the second press has an edge. They are
not a recording from the live Qt window. The GPU cost of the extra eleven
group loaders was not framed. The original `.blend` was not reopened; the
roof change is in the exported environment GLB and in the gameplay scale.

## Patch notes · 2026-09-27 · Lively analytic sea and a boardable skiff

### What the sea reference actually supports

The Sea of Thieves technical art talk, and the short explainers of that
water, describe vertex displacement from layered wave formulas, crest foam,
and shore wash, with one surface shared by the picture and the hull. Their
full FFT ocean is a large GPU cost. This pass keeps the existing one-mesh
analytic sea and makes that formula do the readable part: five directional
swells, a slow tide, a small Gerstner sideways shift, and posterized vertex
foam on crests, steep faces and the beach. Swimming and the skiff sample the
same height. The far curved cap and the render distance are unchanged.

Blender's geometry-node tools were not available on the live bridge in this
pass, so no node graph was built or exported. The sea stays in the engine
because that is what has to move every frame with the hull.

### Skiff

The hull scale is now an absolute size a person can stand in, about 7.4 m
long, instead of the old toy scale times the island expansion. E boards and
leaves it when you are beside it. B still does the same. The old disembark
point was the pre-scale dock coordinate; leaving the boat now steps toward
the island.

## Patch notes · 2026-09-27 · One painted sea, PS2 tiles on the island

The moving water had split into two materials. The near grid was a pale,
high-specular square. The horizon ring was a darker matte sea. Posterized
crest colors turned the swells into stripes. That square is gone.

The near water is a disk centered on the player. The horizon ring uses the
same waves, the same shade and the same scrolling tile, and its inner lip
sits just under the disk so the join is a circle. Render distance is still
the outer ring. Short chop that the disk cannot draw cleanly was lengthened;
the ripples live in a painted 128² sea tile instead. Swimming and the skiff
still sample that same surface. The tile is original, not a copy of another
game's water.

The island GLBs were flat material colors. PS2 worlds were painted textures
on low meshes, so each material now multiplies a repeating original tile:
planks, roof courses, plaster, bark, leaves, grass, sand, stone, cloth,
rope, feathers, scales. The authored color stays the tint. Eyes and glow
stay flat. Hut roof scales were not rebuilt. The procedural skiff is still
vertex-colored; it is not one of those GLBs. Reload the game engine to see
the Python, QML and GLB changes. No GPU frame time was measured.

The near sea mesh was parented to the player, so its tile slid with them
between the 80 ms updates. It now sits in world coordinates, same as the
horizon ring. Shallow water is blended: the beach mesh already continues
under the surface, and the opacity rises over about 5.5 m so the open sea
does not turn into a hole. The repeating grids were the old high-contrast
tiles plus nearest filtering. The replacements are soft painted blotches
with bilinear filtering. Fire, lasers and lightning were not added.

The shaded sea material did not draw in the game view, so the picture is
the textured mesh again. Its vertices use the same swell as the body and
refresh at 80 ms, the rate that did not hitch. The board's pitch and roll
follow the slope in the direction it faces. The sideways crest shift stays
at zero. The horizon radius is unchanged.

## Patch notes · 2026-09-27 · Circular schools and elemental FX

### Original intent

Continue the shared analytic sea and the Blender authored wildlife. Birds and
fish should read as circular groups, the sky should hold only a few soft,
translucent clouds, and the game should have a reusable visual language for
enchants, fire, smoke, gas, lightning, arcane, shadow and laser effects.

### Facts and findings

- The existing bird and fish GLBs were grouped, but their member positions and
  world paths were slightly elliptical. Five repeated cloud banks made the sky
  busier than requested. Their glTF material was opaque.
- The particle geometry already used world metres while its QML Model still
  applied the 0.01 primitive conversion. That shrank visible particles and
  their positions by a factor of 100.
- The near and far water meshes already share the analytic wave sample. The
  new swimmer foam reads the water height from that same player sample; fish
  groups now sample the same wave at their own world positions. Both water
  meshes still use one material, now with a restrained sun glint.

### Decisions and implementation

- The authored bird and fish groups were rebuilt as circular rings. The world
  roots follow circular cell anchored orbits. Fish stay just below the moving
  surface. The fixed cloud budget is two banks, with glTF BLEND materials at
  0.22–0.35 alpha.
- One bounded Qt Quick 3D geometry batch draws faded cards and narrow crossed
  beams. It has seven preview styles, water foam, school wakes, ability bursts
  and two persistent equipped enchant auras. The BAG enchant action can apply
  the style selected in PLAY. These are original GG effects and assets.
- Gameplay particles retain their existing pool and simulation. The new
  cards are render only and capped at 80 additional rows inside the existing
  256 card geometry capacity.

### Assumptions and unresolved questions

"AAA" is treated here as a coherent moving sea, shoreline readability and
responsive local FX within the current Qt/PS2 style budget. This pass does not
claim cinematic reflection quality or GPU performance. The rebuilt GLBs and
QML/Python changes need a fresh game process before they appear. Live visual
quality and GPU frame time have not yet been measured.

## Patch notes · 2026-09-27 · Free birds and one visible water surface

### Original intent

Birds should spread through the sky and move freely. Fish may remain in
schools. The boat and hoverboard must rise and tip with the visible waves;
the sea and the rider should not appear as separate layers. Keep the sparse,
soft clouds and the colorful PS2 era effects.

### Findings

- Moving an entire bird GLB around a cell made its 18 members travel as one
  rigid clump, despite their independent wing phases.
- The near sea disk used transparent blending and low density triangles. Its
  far ring refreshed later than the disk, making large pale facets and a
  moving boundary visible in the screenshots.
- The physics and mesh already used the same analytic wave sample. The visual
  split came from water compositing and mesh timing, rather than a second
  gameplay wave formula. The painted sea tile was almost a flat teal color.
- The skiff sampled the wave for height but applied pitch in world Z instead
  of its own heading. Its rider did not inherit the hull orientation.

### Decisions and implementation

- Each bird body now has an independent broad closed path in the same skinned
  GLB, with varied altitude and faster independent wingbeats. Its world cell
  anchor stays fixed. Fish schools retain their orbit motion, with their
  dorsal shapes skimming the water surface.
- Near and far sea meshes now update on the same simulation time. They meet at
  one radius with matching wave positions and shared color shading. The far
  sea also excludes land near the island. The first pass used an alpha mask
  and depth writes, which made the water too opaque. The follow-up restores
  alpha blending with one shared 0.28–0.72 clarity curve for both meshes.
- The near disk has denser shoreline geometry, and the tile has broken light
  ribbons over dark and pale pools. Crest color follows the same wave sample.
- The skiff uses heading-aware wave pitch and roll; the rider shares the hull
  tilt. The hoverboard continues to use the sampled water height and slope.

### Assumptions and unresolved questions

This is a PS2 style visual pass within the existing CPU mesh and authored asset
budget. The exported bird GLB contains independent translation channels. The
new result still needs a fresh desktop game process and live visual inspection.

The translucent follow-up also softens the water material's sharp specular
highlights. The birds, fish schools, boat wave contact and sparse clouds remain
as authored above.

## Patch notes · 2026-09-27 · Fish that move as a school

### Original intent

Keep the accepted birds and translucent water. Fish should form a living,
coherent shoal with visibly different individual sizes, rather than a round
ring of fish travelling as a single rigid object.

### Findings and decisions

- The earlier fish mesh placed all 24 bodies on four concentric rings. Only
  tails had animation; the world root itself orbited in a circle.
- The rebuilt fish GLB fills an irregular elongated school. Size varies from
  small juveniles to larger leaders. Every fish body has its own looping
  translation and turn, while tails beat at independent rates.
- The school root now follows a bounded, gently turning harmonic path. Its
  yaw follows travel direction, and its height still samples the shared sea.

### Remaining uncertainty

The GLB export contains independent fish animation channels. Its final scale,
water visibility and motion need inspection in a fresh desktop game process.

## Patch notes · 2026-09-27 · Fish across the sea column

### Original intent and finding

The varied fish looked more alive, but the screenshot showed one conspicuous
surface patch. The three repeated groups did not cover enough ocean, and all
members sat near the same wave height.

### Decision and implementation

- Each authored ecology tile now holds 12 fish: three small shoals plus three
  independent cruisers. Their local positions spread across the cell, and the
  shoals occupy shallow, middle and deeper water levels.
- Eight bounded world-cell loaders replace three larger surface groups. Each
  tile retains independent body and tail animation; the slow cell root still
  samples the shared water surface. This places fish throughout the nearby
  traversable sea as the player moves without creating a physics body for
  every fish.
- The total visible budget is 96 fish across eight GLBs, compared with 72
  fish across three GLBs before this change. The authored triangle budget per
  group falls from 3,456 to 1,728.

### Remaining uncertainty

Individual deep fish are offset from one water sample per tile. Their precise
visibility and relation to the seabed need a live view after the game process
loads the new asset.


## Patch notes · 2026-10-02 · Native flora, culling and tab targeting

The [implementation report](docs/world-development-2026-10-02/README.md)
records GgEngine-derived streaming windows and spatial residency, paced seeded
64 m flora cells, 22 shared native geometry/instance tables, eight biome kits,
and authoritative tab targeting connected to existing attacks. This stage
adds 11 original Blender-authored flora species with near/far geometry.
The standalone package includes the compiled meshes and GgEngine MIT notice.

Camera frustum culling is now enabled. In the actual static Westreach view,
draw calls drop from 553 (culling off) to 80 (on); 640 selected flora instances
add six draw calls. Qt View3D RenderStats and DebugView expose the actual
client counters. GPU timestamps are enabled by QQuickGraphicsConfiguration
in the isolated probe; they cover the window, and absent values remain absent.
This supersedes the earlier assumption that counters require a custom RHI
bridge. Host timing remains distinct from client render/GPU timing.

The full 2,158,648-triangle planet GLB and 5.3 km atlas remain. Camera culling
and streamed decorative flora do not establish terrain geometry streaming,
a traversable globe, colliding vegetation, distant forest HLOD or land fauna.
The report links scene measurements, movement-stream CPU samples and test
results, including three older tests blocked by stale content counts.

## Patch notes · 2026-10-05 · Curated botanical banks and bounded EXT review

`game_engine_botanical_designs.py` defines three primary 36-slot rosters:
trees, flowers and foliage. Slots represent selected species or deliberate
second designs, rather than six base shapes with six small distortions. The
Blender constructors use separate cups, bells, rosettes, perforated leaves,
segmented bamboo, fronds, climbing stems and species-specific tree silhouettes.
Related render-family aliases reuse these 108 designs and are not additional
unique botanical artwork. Painted GLBs and native geometry are built offline;
the native exporter now respects authored smooth/flat corner normals.

Tree compilation, terrain-edit buffers, canopy support and produce anchors
share the same climate-appropriate variant selection from saved tree IDs.
The 12,551 saved placements remain unchanged. Foliage choices likewise use
biome and stable identity, while the existing nearby activation distance and
instance limits remain. Detailed tree pages are local; distant instances keep
the shared simplified family geometry and therefore do not preserve every
individual species silhouette at the horizon.

The actual hosted EXT viewport was used to inspect all 36 slots in each of
the three banks alongside botanical photographs and PS2 gameplay boards.
Findings and remaining art scope are in
`docs/style-development-2026-10-05/biodiversity/review/visual-review.json`.
Full-library review preparation stalled Blender; it was stopped and recovered
from saved assets. Review preparation now defaults to one bank and skips
library reads once all requested collections are present. The saved EXT desk
opens the complete flower bank, with 36 models and 36 labels. Older creature,
weapon and prop banks still require their own type curation and visual review.

Botanical geometry/binding checks, ecology residency, saved tree pages, gear
crafting and enchant/sword checks pass. The isolated real client also passed
the rotation/buffer-reuse check with no QML warnings; measured views were
about 56–60 FPS on this desktop. These measurements cover that fixture, not
every biome or the entire world. Evidence is in
`docs/style-development-2026-10-05/botanical-species-r2/scene.json`.

## Patch notes · 2026-10-05 · Curated shields, axes and scythes

Two new 36-slot curated rosters replace the older six-by-six shield and axe
constructors. Shields include bucklers, kite/heater/tower forms, curved timber,
hide, woven, shell, bone, leaf and fantasy constructions. Axe designs include
bearded heads, double bits, polearms, picks and material-specific fantasy heads.
Slots 30–32 are three one-handed scythe designs and 33–35 three two-handed
designs, with different blade curves, fittings and physical shaft lengths.
These hand classifications describe the art; new two-handed combat animations,
off-hand restrictions and separate balance/recipes are not part of this pass.

The exported GLBs have painted image materials, closed bevelled profiles,
curved shafts, actual shield rear grips and raised decoration. Paint scale is
an opt-in object property, preserving existing world/character UV mapping.
The hosted EXT desk was used to inspect all 72 slots, including enlarged
oblique groups and all six scythes together. The initial scythe attachment gap,
collapsed circular fittings and obscured shield relief were corrected during
inspection. Review evidence is in
`docs/style-development-2026-10-05/biodiversity/review/equipment-visual-review.json`.

Runtime selection retains stable item identities and the 24-instance limit.
A small compiled sidecar supplies each axe's local cutting-edge path. The
actual client revealed that a host-supplied QML sequence was rejected by
`Array.isArray`; enchant frames now accept indexed sequences and map the
curved path through the actual equipped loader and planetary render transform.
The icon builder also supplies the weapon asset-ID filenames expected by the
inventory. The new geometry/binding test verifies all 72 shipped meshes,
painted UVs, finite unit normals, noncollapsed triangles, physical size
differences, six connected scythe roots and the unchanged instance limit.

Sword, gear and enchant-scroll regressions pass. The isolated real-client
fixture equips the actual scythe and shield, verifies successful authored
loaders and all 25 curved scythe points, and retains rotation buffer reuse.
It passed without QML warnings at approximately 55–60 FPS in its three views.
This is fixture evidence, not a claim about every location or combat workload;
see `docs/style-development-2026-10-05/shields-axes-r1/scene.json`.
