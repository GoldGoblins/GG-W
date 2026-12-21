"""Logiklabb CPU reference and independent engine checks on abstract trits.

Run from the application root with Python 3.12+ and psutil installed:
    python -B -m unittest tests.test_logiklabb_core -v

The fixture chooses the field schedule. Production code executes the program,
its inverse and the ternary projection. The RSS limit applies to a fresh CPU
worker including its interpreter. The separate Node parity check uses the
actual JS engine modules, without loading the desktop, a GPU or a model file.
"""
from __future__ import annotations

import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024**2
MAX_RAM_BYTES = 32 * MIB
TRIT_DIMENSIONS = 2048
CLOUDS = 16
WIDTH = TRIT_DIMENSIONS // CLOUDS
WORDS = WIDTH // 4
NODE = shutil.which("node")

# Four little-endian lanes per byte. A lane containing 3 is invalid.
PACK = {
    row: sum((trit + 1) << (2 * j) for j, trit in enumerate(row))
    for row in itertools.product((-1, 0, 1), repeat=4)
}
UNPACK = {word: row for row, word in PACK.items()}


def _initial() -> list[int]:
    return [i % 3 - 1 for i in range(TRIT_DIMENSIONS)]


def _pairs(x: int, y: int) -> list[tuple[int, int]]:
    """Select eight disjoint exchanges, then one overlapping exchange."""
    selector = (31 * x + 17 * y) % TRIT_DIMENSIONS
    right = list(range(CLOUDS // 2, CLOUDS))
    pairs = []
    for left in range(CLOUDS // 2):
        selector, index = divmod(selector, len(right))
        pairs.append((left, right.pop(index)))
    # The order matters. Repeating the forward program is not its inverse.
    return pairs + [(0, 1)]


def _request(state, x, y, inverse):
    from backend import game_engine_cloud_gpu as cloud

    if len(state) != TRIT_DIMENSIONS:
        raise ValueError("Expected 2,048 trits")
    try:
        words = [PACK[row] for row in itertools.batched(state, 4)]
    except KeyError:
        raise ValueError("Expected trits in {-1, 0, 1}") from None
    # Three in-place XORs exchange a pair of clouds. The inverse schedule
    # is produced by the backend, never by replaying a saved input.
    steps = [{"operation": "XOR", "source": a, "target": b}
             for left, right in _pairs(x, y)
             for a, b in ((left, right), (right, left), (left, right))]
    return dict(schema=cloud.SCHEMA, clouds=CLOUDS, pointsPerCloud=WORDS,
                phaseBits=6, steps=steps, words=cloud.encode_words(words), inverse=inverse)


def _step(state, x, y, inverse):
    from backend.game_engine_cloud_gpu import reference_words

    words = reference_words(_request(state, x, y, inverse))
    return list(itertools.chain.from_iterable(map(UNPACK.__getitem__, words)))


def _positions(state):
    from backend.game_engine_cloud_neural import project_angles

    return project_angles([(trit + 1) * 90 for trit in state])


def forward_step(state: list[int], field_x: int, field_y: int) -> tuple[list[int], tuple[int, int, int]]:
    """Return all trits and the first XYZ triple of the complete projection."""
    result = _step(state, field_x, field_y, False)
    xyz = _positions(result)
    return result, (xyz[0], xyz[1], xyz[2])


def inverse_step(state: list[int], field_x: int, field_y: int) -> list[int]:
    return _step(state, field_x, field_y, True)


def get_process_memory_bytes() -> tuple[int, int]:
    import psutil

    info = psutil.Process().memory_info()
    if sys.platform == "win32":
        peak = info.peak_wset
    else:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform != "darwin":
            peak *= 1024
    return info.rss, peak


def _cpu_worker(timed):
    # Lazy backend imports keep the initial RSS separate. The absolute
    # high-water mark still includes interpreter startup and imports.
    before, initial_peak = get_process_memory_bytes()
    state = _initial()
    iterations = 10_000 if timed else 500
    started = time.perf_counter()
    for i in range(iterations):
        y = 42 if timed else i + 1
        moved, _ = forward_step(state, i, y)
        restored = inverse_step(moved, i, y)
        if restored != state:
            raise AssertionError(f"CPU workload failed at round {i}")
        state = restored
    elapsed = time.perf_counter() - started
    after, peak = get_process_memory_bytes()
    print(json.dumps(dict(before=before, initial_peak=initial_peak, after=after,
                          peak=peak, iterations=iterations, elapsed=elapsed)))


def _child(command, payload=""):
    from backend.test_artifact_budget import ArtifactBudget

    with tempfile.TemporaryDirectory() as tmp, ArtifactBudget(Path(tmp)) as budget:
        env = dict(os.environ, TEMP=str(budget.path), TMP=str(budget.path),
                   TMPDIR=str(budget.path), PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run(command, cwd=ROOT, env=env, input=payload, timeout=60,
                                text=True, encoding="utf-8", capture_output=True)
        budget.check_budget()
        if result.returncode:
            raise AssertionError(result.stderr[-1800:])
        return json.loads(result.stdout)


class TestLogiklabbCore(unittest.TestCase):
    def test_01_strict_reversibility_roundtrip(self):
        """Check each forward result against unpacked block exchanges and undo the chain."""
        state = _initial()
        fields = [(7*i, 13*i) for i in range(1000)]
        self.assertEqual(len({tuple(_pairs(x, y)) for x, y in fields}), len(fields))
        for x, y in fields:
            original = state.copy()
            blocks = [original[i:i+WIDTH] for i in range(0, len(original), WIDTH)]
            for a, b in _pairs(x, y):
                blocks[a], blocks[b] = blocks[b], blocks[a]
            moved, _ = forward_step(state, x, y)
            self.assertEqual(state, original)
            self.assertEqual(moved, list(itertools.chain.from_iterable(blocks)), (x, y))
            self.assertEqual(inverse_step(moved.copy(), x, y), original, (x, y))
            state = moved
        for x, y in reversed(fields):
            state = inverse_step(state, x, y)
        self.assertEqual(state, _initial())

    def test_02_coordinate_determinism_and_stability(self):
        """Compare every XYZ component and reject constant or field-insensitive output."""
        state = _initial()
        first, point = forward_step(state, 97, 4096)
        second, again = forward_step(state.copy(), 97, 4096)
        self.assertEqual((first, point), (second, again))
        self.assertNotEqual(first, state)
        self.assertNotEqual(point, forward_step(state, 98, 4096)[1])
        self.assertNotEqual(point, forward_step(state, 97, 4097)[1])
        xyz = _positions(first)
        self.assertEqual(xyz, _positions(second))
        self.assertEqual(point, tuple(xyz[:3]))
        self.assertEqual(xyz, [v for t in first for v in (-t, int(t == 0), 0)])

    def _measure(self, mode, iterations):
        data = _child([sys.executable, "-I", "-B", str(Path(__file__).resolve()), mode])
        self.assertEqual(data["iterations"], iterations)
        before, after, peak = data["before"], data["after"], data["peak"]
        print(f"\n[CPU] RSS {before/MIB:.3f} -> {after/MIB:.3f} MiB, "
              f"delta {(after-before)/MIB:+.3f} MiB, peak {peak/MIB:.3f} MiB "
              f"({peak} bytes), limit < 32 MiB", flush=True)
        self.assertGreater(before, 0)
        self.assertGreater(after, 0)
        self.assertGreaterEqual(peak, max(before, after, data["initial_peak"]))
        self.assertLess(peak, MAX_RAM_BYTES)
        return data["elapsed"]

    def test_03_memory_ceiling_under_32mib(self):
        """Strict absolute peak of a fresh CPU process over 500 round trips."""
        self._measure("--rss-worker", 500)

    def test_04_throughput_benchmark(self):
        """Measure speed and absolute peak RSS together in a fresh process."""
        iterations = 10_000
        elapsed = self._measure("--timed-worker", iterations)
        rate = 2 * iterations / elapsed
        print(f"[CPU] {rate:,.1f} steps/s, {iterations} round trips in {elapsed:.4f} s", flush=True)
        self.assertGreater(rate, 1000)

    def test_05_all_four_trit_codes_and_invalid_inputs(self):
        self.assertEqual(len(UNPACK), 3**4)
        for row, word in PACK.items():
            self.assertEqual(UNPACK[word], row)
        with self.assertRaises(ValueError):
            forward_step([0] * (TRIT_DIMENSIONS - 1), 0, 0)
        with self.assertRaises(ValueError):
            inverse_step([0] * (TRIT_DIMENSIONS - 1) + [2], 0, 0)

    @unittest.skipUnless(NODE, "Node required for the cross-runtime check")
    def test_06_engine_parity(self):
        """Use the production JS program and projection on all 81 packed patterns."""
        from backend import game_engine_cloud_gpu as cloud

        state = list(itertools.islice(itertools.cycle(itertools.chain.from_iterable(PACK)), TRIT_DIMENSIONS))
        request = cloud.parse_request(json.dumps(_request(state, 97, 4096, False)))
        expected, _ = forward_step(state, 97, 4096)
        data = _child([NODE, "--input-type=module", "-e", JS_PARITY], json.dumps(request))
        self.assertEqual(data["positions"], _positions(expected))
        self.assertEqual(data["restored"], state)


JS_PARITY = r"""
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createModel,editSymbol} from './qml/components/engine/RelationCloudMath.js';
import {runProgram} from './qml/components/engine/RelationCloudData.js';
import {projectAngles,readDirections} from './qml/components/engine/RelationCloudNeural.js';
const request = JSON.parse(fs.readFileSync(0,'utf8'));
const model = createModel(request);
const raw = Buffer.from(request.words,'base64');
for(let i=0;i<model.count;i++){
    const word=raw.readUInt32LE(4*i);
    editSymbol(model,i,word%64,word>>6);
}
function trits(){
    const out=[];
    for(let i=0;i<model.count;i++){
        const word=model.phaseSymbols[i]+64*model.rateSymbols[i];
        for(let shift=0;shift<8;shift+=2)out.push(((word>>shift)&3)-1);
    }
    return out;
}
runProgram(model,request.steps);
const angles=Uint8Array.from(trits(),t=>(t+1)*90);
const positions=projectAngles(angles);
assert.deepEqual(readDirections(positions),angles);
runProgram(model,request.steps,{inverse:true});
console.log(JSON.stringify({positions:[...positions],restored:trits()}));
"""


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if sys.argv[1:] in (["--rss-worker"], ["--timed-worker"]):
        _cpu_worker(timed=sys.argv[1] == "--timed-worker")
    else:
        unittest.main(verbosity=2)
