"""Exact shared voxel layers: retained memory, direct operations and GPU queries.

Construction, cold work, memoized repeats, queries and edits are measured
separately. The explicit baseline is bitpacked NumPy, never one Python object
per voxel. A world is 4 * 2**depth cells on each axis (128 by default).
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import statistics
import sys
import time

import numpy as np

from backend.game_engine_relations import VoxelDAG, RelationBudgetError

SEED = 20261203
PROJECT = Path(__file__).resolve().parents[1]


def timed(call):
    start = time.perf_counter_ns()
    result = call()
    return result, (time.perf_counter_ns() - start) / 1e6


def summary(values):
    return dict(median=statistics.median(values), min=min(values), max=max(values))


def templates():
    rng = np.random.default_rng(SEED)
    return [rng.integers(0, 2**64, 8, dtype=np.uint64) for _ in range(2)]


def explicit_layer(depth, kind, tile):
    """Independent Morton-brick baseline from the declared generation rule."""
    index = np.arange(8**depth, dtype=np.uint64)
    state = np.zeros(len(index), dtype=np.uint64)
    for level in range(depth, 0, -1):
        child = (index >> np.uint64(3 * (level - 1))) & np.uint64(7)
        state = (state ^ child) if kind == 0 else ((state + child + level) & np.uint64(7))
    return tile[state.astype(np.intp)].copy()


def shared_layer(arena, depth, kind, tile):
    """Build only eight shared states per level, without enumerating the world."""
    states = [arena.leaf(int(word)) for word in tile]
    for level in range(1, depth + 1):
        states = [arena.branch(level, tuple(states[(state ^ child) if kind == 0
            else ((state + child + level) & 7)] for child in range(8))) for state in range(8)]
    return states[0]


def noisy(words, fraction, rng):
    if fraction == 1:
        return rng.integers(0, 2**64, len(words), dtype=np.uint64)
    result = words.copy()
    flips = round(len(words) * 64 * fraction)
    if flips:
        positions = rng.choice(len(words) * 64, flips, replace=False)
        np.bitwise_xor.at(result, positions // 64,
            np.left_shift(np.uint64(1), (positions % 64).astype(np.uint64)))
    return result


def query_addresses(coords, depth):
    coords = np.asarray(coords, dtype=np.uint32)
    x, y, z = coords[:, 0], coords[:, 1], coords[:, 2]
    word_index = np.zeros(len(coords), dtype=np.uint32)
    for bit in range(depth):
        octant = ((x >> (bit + 2)) & 1) | (((y >> (bit + 2)) & 1) << 1) | (((z >> (bit + 2)) & 1) << 2)
        word_index |= octant << (3 * bit)
    local_bit = ((z & 3) * 16 + (y & 3) * 4 + (x & 3)).astype(np.uint64)
    return word_index, local_bit


def packed_queries(words, addresses):
    index, bit = addresses
    return ((words[index] >> bit) & np.uint64(1)).astype(np.uint32)


def packed_count(words):
    if hasattr(np, 'bitwise_count'):
        return int(np.bitwise_count(words).sum(dtype=np.uint64))
    table = np.array([i.bit_count() for i in range(256)], dtype=np.uint8)
    return int(table[words.view(np.uint8)].sum(dtype=np.uint64))


def retained_bytes(*objects):
    """Estimate unique owning buffers and their actual result-cache bookkeeping."""
    seen = set()
    def size(value):
        if id(value) in seen:
            return 0
        seen.add(id(value))
        total = sys.getsizeof(value)
        if isinstance(value, dict):
            total += sum(size(k) + size(v) for k, v in value.items())
        elif isinstance(value, (tuple, list)):
            total += sum(size(v) for v in value)
        return total
    return sum(size(value) for value in objects)


def check_words(arena, root, depth, expected):
    actual = np.asarray(arena.to_words(root, depth), dtype=np.uint64)
    if not np.array_equal(actual, expected):
        raise AssertionError('Shared layer differs from bitpacked reference')
    return len(expected) * 64


def run_case(depth, fraction, trials, query_count, edits):
    tile_a, tile_b = templates()
    rng = np.random.default_rng(SEED + round(fraction * 10000))
    (a, b), explicit_ms = timed(lambda: (explicit_layer(depth, 0, tile_a), explicit_layer(depth, 1, tile_b)))
    if fraction:
        (a, b), noise_ms = timed(lambda: (noisy(a, fraction, rng), noisy(b, fraction, rng)))
    else:
        noise_ms = 0
    arena = VoxelDAG(max_nodes=750_000)
    if fraction == 0:
        (ra, rb), construction_ms = timed(lambda: (shared_layer(arena, depth, 0, tile_a),
            shared_layer(arena, depth, 1, tile_b)))
        construction = 'direct shared generation rules'
    else:
        (ra, rb), construction_ms = timed(lambda: (arena.from_words(a, depth), arena.from_words(b, depth)))
        construction = 'encode independent bitpacked input'
    verified = check_words(arena, ra, depth, a) + check_words(arena, rb, depth, b)
    input_stats = arena.stats()
    (r_and, r_xor), cold_dag_ms = timed(lambda: (arena.apply('AND', ra, rb, depth), arena.apply('XOR', ra, rb, depth)))
    (packed_and, packed_xor), cold_flat_ms = timed(lambda: (np.bitwise_and(a, b), np.bitwise_xor(a, b)))
    verified += check_words(arena, r_and, depth, packed_and) + check_words(arena, r_xor, depth, packed_xor)
    dag_warm, flat_warm, flat_cached = [], [], []
    cache = {('AND', 0, 1): packed_and, ('XOR', 0, 1): packed_xor}
    for trial in range(trials):
        calls = [
            ('dag', lambda: (arena.apply('AND', ra, rb, depth), arena.apply('XOR', ra, rb, depth))),
            ('flat', lambda: (np.bitwise_and(a, b), np.bitwise_xor(a, b))),
            ('cached', lambda: (cache[('AND', 0, 1)], cache[('XOR', 0, 1)])),
        ]
        for name, call in calls[trial % 3:] + calls[:trial % 3]:
            _, elapsed = timed(call)
            {'dag': dag_warm, 'flat': flat_warm, 'cached': flat_cached}[name].append(elapsed)
    dag_count, count_dag_ms = timed(lambda: arena.count(r_xor, depth))
    flat_count, count_flat_ms = timed(lambda: packed_count(packed_xor))
    if dag_count != flat_count:
        raise AssertionError('Region count mismatch')
    side = 4 << depth
    coords = rng.integers(0, side, (query_count, 3), dtype=np.uint32)
    for i, point in enumerate([(0, 0, 0), (side - 1,) * 3, (3, 4, 7), (4, 3, 0)]):
        coords[i] = point
    queries_dag, queries_dag_ms = timed(lambda: np.array([arena.get(r_xor, depth,
        int(x), int(y), int(z)) for x, y, z in coords], dtype=np.uint32))
    queries_flat, queries_flat_ms = timed(lambda: packed_queries(packed_xor, query_addresses(coords, depth)))
    if not np.array_equal(queries_dag, queries_flat):
        raise AssertionError('Coordinate query mismatch')
    before_edits = arena.stats()
    changed = r_xor
    edit_coords = rng.integers(0, side, (edits, 3), dtype=np.uint32)
    expected_edit = None
    def dag_edits():
        nonlocal changed
        for i, (x, y, z) in enumerate(edit_coords):
            changed = arena.set(changed, depth, int(x), int(y), int(z), i & 1)
    _, edits_dag_ms = timed(dag_edits)
    def flat_edits():
        nonlocal expected_edit
        expected_edit = packed_xor.copy() if edits else packed_xor
        for i, (word, bit) in enumerate(zip(*query_addresses(edit_coords, depth))):
            mask = np.uint64(1) << bit
            expected_edit[word] = (expected_edit[word] | mask) if i & 1 else (expected_edit[word] & ~mask)
    _, edits_flat_ms = timed(flat_edits)
    verified += check_words(arena, changed, depth, expected_edit)
    verified += check_words(arena, r_xor, depth, packed_xor)  # originals survive copy-on-write
    final_stats = arena.stats()
    # Five materialized layers retained to match A, B, AND, XOR and the edited XOR.
    packed_bytes = retained_bytes(a, b, packed_and, packed_xor, expected_edit, cache)
    record = dict(status='PASS', noise_fraction=fraction, side=side, positions_per_layer=side**3,
        construction=construction, explicit_input_ms=explicit_ms, noise_generation_ms=noise_ms,
        construction_ms=construction_ms, input_storage=input_stats, pre_edit_storage=before_edits,
        storage=final_stats, bitpacked_retained_bytes=packed_bytes,
        cold_boolean_ms=dict(dag=cold_dag_ms, bitpacked=cold_flat_ms),
        warm_boolean_ms=dict(dag=summary(dag_warm), bitpacked=summary(flat_warm),
            bitpacked_whole_result_cache=summary(flat_cached)),
        count_ms=dict(dag=count_dag_ms, bitpacked=count_flat_ms), occupied_in_xor=dag_count,
        cpu_query_ms=dict(dag_scalar=queries_dag_ms, bitpacked_vectorized=queries_flat_ms),
        edits_ms=dict(dag=edits_dag_ms, bitpacked=edits_flat_ms), edits=edits,
        queries_checked=query_count, voxel_bits_checked=verified, mismatches=0)
    return record, (arena, r_xor, packed_xor, coords, queries_flat)


def gpu_queries(payload, depth, trials):
    from backend.game_engine_logic_lab import run_browser_gpu
    arena, root, flat, coords, expected = payload
    nodes = arena.export_nodes()
    if sys.byteorder != 'little':
        nodes.byteswap()
    padded = np.zeros((len(coords), 4), dtype='<u4')
    padded[:, :3] = coords
    encode = lambda data: base64.b64encode(data).decode('ascii')
    return run_browser_gpu(dict(depth=depth, root=root, count=len(coords), trials=trials, rounds=256,
        nodes=encode(nodes.tobytes()), flat=encode(flat.astype('<u8').tobytes()),
        rules=encode(np.concatenate(templates()).astype('<u8').tobytes()),
        queries=encode(padded.tobytes()), expected=encode(expected.astype('<u4').tobytes())),
        script_path=PROJECT / 'qml/components/engine/RelationsLab.js')


def run(depth=5, trials=6, queries=65536, edits=128, gpu=True):
    if type(depth) is not int or not 1 <= depth <= 6 or type(trials) is not int or not 3 <= trials <= 9:
        raise ValueError('depth must be 1..6 and trials 3..9')
    if type(queries) is not int or not 256 <= queries <= 65536 or queries % 256:
        raise ValueError('queries must be a multiple of 256 in 256..65536')
    if type(edits) is not int or not 0 <= edits <= 1024:
        raise ValueError('edits must be 0..1024')
    start = time.perf_counter()
    report = dict(schema='gg.game-engine.relations-lab.v1', status='PASS', source_version=1,
        seed=SEED, side=4 << depth, depth=depth, trials=trials, cases=[],
        cpu_backend='Python DAG and NumPy uint64 bitpacked arrays', energy='NOT_MEASURED')
    gpu_payload = None
    for fraction in (0, .001, .01, 1):
        try:
            record, payload = run_case(depth, fraction, trials, queries, edits)
            report['cases'].append(record)
            if fraction == 0:
                gpu_payload = payload
        except RelationBudgetError as exc:
            report['status'] = 'PARTIAL'
            report['cases'].append(dict(status='BUDGET_STOP', noise_fraction=fraction, error=str(exc)))
    if gpu and gpu_payload is not None:
        report['gpu_queries'] = gpu_queries(gpu_payload, depth, trials)
        if report['gpu_queries']['status'] != 'PASS':
            report['status'] = 'PARTIAL'
    report['elapsed_ms'] = (time.perf_counter() - start) * 1000
    report['limitations'] = [
        'CPU layer operations and GPU coordinate queries are separate measurements.',
        'retained_bytes estimates the Python arena including indexes and memo caches, not process peak RAM.',
        'wire_bytes is a separate fixed node encoding and excludes runtime index/cache overhead.',
        'Scalar Python and vectorized NumPy CPU query times also reflect implementation-language overhead.',
        'Warm identical requests use caching; an equivalent whole-result cache baseline is included.',
        'No GPU layer-Apply, AI inference, arbitrary data compression or energy improvement is established.',
        'GPU queries also compare direct evaluation of the known generation rules, which can avoid the hierarchy entirely.',
        'Full bitwise output checks and original preservation checks are outside measured operation times.',
    ]
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--depth', type=int, default=5)
    parser.add_argument('--trials', type=int, default=6)
    parser.add_argument('--queries', type=int, default=65536)
    parser.add_argument('--edits', type=int, default=128)
    parser.add_argument('--no-gpu', action='store_true')
    args = parser.parse_args(argv)
    try:
        report = run(args.depth, args.trials, args.queries, args.edits, not args.no_gpu)
    except Exception as exc:
        report = dict(status='ERROR', error=str(exc))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report['status'] in {'PASS', 'PARTIAL'} else 2


if __name__ == '__main__':
    raise SystemExit(main())
