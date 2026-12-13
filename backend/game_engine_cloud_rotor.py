"""Bounded exact phase-register programs and independent whole-state GPU audit.

Large SHIFT-only endpoints use modular multiplication, not literal execution of
the represented ticks. ADD/CSWAP and observations retain their ordering. This
module neither executes a browser nor consults the JavaScript compiler.
"""
from __future__ import annotations

import base64
import binascii
import copy
import math
from pathlib import Path
import re
import struct
import time

ROTOR_SCHEMA = 'gg.cloud-gpu.rotor-request.v1'
ROTOR_RESULT = 'gg.cloud-gpu.rotor-result.v1'
ROTOR_KERNEL = Path(__file__).resolve().parents[1] / 'qml/components/engine/RelationCloudRotorGPUKernel.js'
MAX_WORK = 20_000_000


class RotorError(ValueError):
    pass


def require(ok, code):
    if not ok:
        raise RotorError(code)


def integer(value, low, high):
    require(type(value) is int and low <= value <= high, 'ROTOR_INTEGER_INVALID')
    return value


def decode_words(encoded, count):
    require(type(encoded) is str and len(encoded) == 4 * ((count * 4 + 2) // 3), 'ROTOR_WORDS_INVALID')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise RotorError('ROTOR_WORDS_INVALID') from None
    require(len(raw) == count * 4 and base64.b64encode(raw).decode('ascii') == encoded, 'ROTOR_WORDS_INVALID')
    return list(struct.unpack('<' + str(count) + 'I', raw))


def encode_words(words):
    return base64.b64encode(struct.pack('<' + str(len(words)) + 'I', *words)).decode('ascii')


def validate_request(r):
    require(type(r) is dict and set(r) == {'schema', 'clouds', 'pointsPerCloud', 'bits', 'ticks',
        'mode', 'program', 'words', 'resume'}, 'ROTOR_REQUEST_FIELDS_INVALID')
    require(r['schema'] == ROTOR_SCHEMA, 'ROTOR_REQUEST_SCHEMA_INVALID')
    c = integer(r['clouds'], 1, 16); p = integer(r['pointsPerCloud'], 1, 2048)
    require(c * p <= 8192, 'ROTOR_POINT_BUDGET_EXCEEDED')
    integer(r['bits'], 4, 16)
    require(type(r['ticks']) is str and re.fullmatch(r'[1-9][0-9]{0,15}', r['ticks']) is not None
        and int(r['ticks']) <= 10**15, 'ROTOR_TICKS_INVALID')
    require(type(r['mode']) is str and r['mode'] in ('literal', 'contracted'), 'ROTOR_MODE_INVALID')
    require(type(r['resume']) is bool, 'ROTOR_RESUME_INVALID')
    require(type(r['program']) is list and 1 <= len(r['program']) <= 64, 'ROTOR_PROGRAM_INVALID')
    work = snapshots = 0
    for op in r['program']:
        require(type(op) is dict and type(op.get('op')) is str, 'ROTOR_OPERATION_INVALID')
        kind = op['op']
        fields = {'SHIFT': {'op', 'target', 'delta'}, 'ADD': {'op', 'source', 'target', 'coefficient'},
            'CSWAP': {'op', 'control', 'left', 'right'}, 'OBSERVE': {'op'}}
        require(kind in fields and set(op) == fields[kind], 'ROTOR_OPERATION_FIELDS_INVALID')
        for name in ('target', 'source', 'control', 'left', 'right'):
            if name in op:
                integer(op[name], 0, c - 1)
        if kind == 'SHIFT':
            integer(op['delta'], -(2**31), 2**31 - 1); work += p
        elif kind == 'ADD':
            integer(op['coefficient'], -8, 8)
            require(op['source'] != op['target'], 'ROTOR_CLOUD_ALIAS_INVALID'); work += p
        elif kind == 'CSWAP':
            require(len({op['control'], op['left'], op['right']}) == 3, 'ROTOR_CLOUD_ALIAS_INVALID'); work += 2 * p
        else:
            snapshots += 1; work += c * p
    ticks = int(r['ticks'])
    require(snapshots * ticks <= 8, 'ROTOR_OBSERVATION_BUDGET_EXCEEDED')
    pure = all(op['op'] == 'SHIFT' for op in r['program']) and r['mode'] == 'contracted'
    if r['mode'] == 'contracted' and not pure:
        # Admission counts executed normal-form work, not cancelled shifts.
        pending = [0] * c; work = 0; modulus = 1 << r['bits']
        for op in r['program'] + [{'op': 'FLUSH'}]:
            if op['op'] == 'SHIFT':
                pending[op['target']] = (pending[op['target']] + op['delta']) % modulus
            else:
                work += sum(d != 0 for d in pending) * p; pending = [0] * c
                work += c*p if op['op'] == 'OBSERVE' else 2*p if op['op'] == 'CSWAP' else p if op['op'] == 'ADD' else 0
    require(pure or ticks <= 4096 and work * ticks <= MAX_WORK, 'ROTOR_WORK_BUDGET_EXCEEDED')
    require(all(v < 1 << r['bits'] for v in decode_words(r['words'], c * p)), 'ROTOR_WORD_RANGE_INVALID')
    return r


def compile_plan(r):
    """Independent Python normal form; original literal reference is separate."""
    validate_request(r)
    c, p, ticks, modulus = r['clouds'], r['pointsPerCloud'], int(r['ticks']), 1 << r['bits']
    structural_shift = all(op['op'] == 'SHIFT' for op in r['program'])
    pure = r['mode'] == 'contracted' and structural_shift
    program, stages, pending = [], [], [0] * c

    def flush():
        nonlocal pending
        if any(pending):
            stages.append({'op': 'SHIFT', 'deltas': pending.copy()})
            program.extend({'op': 'SHIFT', 'target': i, 'delta': d} for i, d in enumerate(pending) if d)
        pending = [0] * c

    for op in r['program']:
        if r['mode'] == 'contracted' and op['op'] == 'SHIFT':
            pending[op['target']] = (pending[op['target']] + op['delta'] * (ticks if pure else 1)) % modulus
        else:
            flush(); program.append(copy.deepcopy(op)); stages.append(copy.deepcopy(op))
    flush()
    repeats = (1 if program else 0) if pure else ticks
    instructions = len(program) * repeats
    updates = sum((2 if op['op'] == 'CSWAP' else 1) * p for op in program if op['op'] != 'OBSERVE') * repeats
    observations = sum(op['op'] == 'OBSERVE' for op in program) * repeats
    logical = sum((2 if op['op'] == 'CSWAP' else 1) * p for op in r['program'] if op['op'] != 'OBSERVE') * ticks
    stats = dict(representedTicks=r['ticks'], executedSweeps=sum(op['op'] != 'OBSERVE' for op in stages) * repeats,
        instructionCount=instructions, logicalPointUpdates=str(logical), executedPointUpdates=updates,
        materializedSnapshots=observations, observationWordCopies=observations * c * p,
        totalWork=updates + observations * c * p, sourceInstructionCount=len(r['program']),
        compiledInstructionCount=len(program), repetitions=repeats, pureShift=structural_shift,
        mode=r['mode'], count=c*p, bits=r['bits'])
    require(stats['totalWork'] <= MAX_WORK, 'ROTOR_WORK_BUDGET_EXCEEDED')
    return dict(program=program, stages=stages, repetitions=repeats, pureShift=structural_shift, count=c*p,
        modulus=modulus, mask=modulus-1, stats=stats)


def segments(plan):
    """GPU dispatch/copy schedule; a point invocation owns all its cloud slots."""
    program, repeats = plan['program'], plan['repetitions']
    if not any(op['op'] == 'OBSERVE' for op in program):
        return [{'program': program, 'repetitions': repeats}] if program else []
    out, current = [], []
    for _ in range(repeats):
        for op in program:
            if op['op'] == 'OBSERVE':
                if current:
                    out.append({'program': current, 'repetitions': 1}); current = []
                out.append({'observe': True})
            else:
                current.append(op)
    if current:
        out.append({'program': current, 'repetitions': 1})
    return out


def reference(r):
    """Whole words + observation stream. Bounded general path is literal."""
    validate_request(r)
    p, mask, ticks = r['pointsPerCloud'], (1 << r['bits']) - 1, int(r['ticks'])
    words = decode_words(r['words'], r['clouds'] * p); observations = []
    if r['mode'] == 'contracted' and all(op['op'] == 'SHIFT' for op in r['program']):
        shifts = [0] * r['clouds']
        for op in r['program']:
            shifts[op['target']] += op['delta']
        return [(v + shifts[i // p] * ticks) & mask for i, v in enumerate(words)], observations
    for _ in range(ticks):
        pending = [0] * r['clouds']
        for op in r['program']:
            kind = op['op']
            if r['mode'] == 'contracted':
                if kind == 'SHIFT':
                    pending[op['target']] = (pending[op['target']] + op['delta']) & mask
                    continue
                for cloud, delta in enumerate(pending):
                    if delta:
                        for i in range(cloud*p, (cloud+1)*p):
                            words[i] = (words[i] + delta) & mask
                pending = [0] * r['clouds']
            if kind == 'OBSERVE':
                observations.append(words.copy()); continue
            for i in range(p):
                if kind == 'SHIFT':
                    dst = op['target'] * p + i; words[dst] = (words[dst] + op['delta']) & mask
                elif kind == 'ADD':
                    dst = op['target'] * p + i
                    words[dst] = (words[dst] + op['coefficient'] * words[op['source'] * p + i]) & mask
                elif words[op['control'] * p + i] & (1 << (r['bits'] - 1)):
                    a, b = op['left'] * p + i, op['right'] * p + i
                    words[a], words[b] = words[b], words[a]
        for cloud, delta in enumerate(pending):
            if delta:
                for i in range(cloud*p, (cloud+1)*p):
                    words[i] = (words[i] + delta) & mask
    return words, observations


def checkpoint(r, words=None):
    return (r['clouds'], r['pointsPerCloud'], r['bits'], r['words'] if words is None else words)


def verify_result(r, value):
    began = time.perf_counter(); plan = compile_plan(r)
    require(type(value) is dict and value.get('status') in ('PASS', 'ERROR', 'CANCELLED', 'UNAVAILABLE', 'SOFTWARE_ONLY'), 'ROTOR_RESULT_INVALID')
    out = copy.deepcopy(value)
    if out['status'] != 'PASS':
        out.pop('words', None); out.pop('observations', None); return out
    require(out.get('schema') == ROTOR_RESULT, 'ROTOR_RESULT_SCHEMA_INVALID')
    expected, observations = reference(r)
    require(decode_words(out.get('words'), plan['count']) == expected, 'ROTOR_STATE_MISMATCH')
    require(type(out.get('observations')) is list and len(out['observations']) == len(observations), 'ROTOR_OBSERVATIONS_INVALID')
    require(all(decode_words(got, plan['count']) == want for got, want in zip(out['observations'], observations)), 'ROTOR_OBSERVATION_MISMATCH')
    require(type(out.get('stats')) is dict and set(out['stats']) == set(plan['stats'])
        and all(type(out['stats'][k]) is type(v) and out['stats'][k] == v
                and type(out.get(k)) is type(v) and out[k] == v for k, v in plan['stats'].items()), 'ROTOR_STATS_INVALID')
    compute = [s for s in segments(plan) if 'program' in s]
    state_bytes = plan['count'] * 4
    program_bytes = max(32, sum(len(s['program']) for s in compute) * 32)
    params_bytes = max(1, len(compute)) * 32
    capture_bytes = state_bytes * (len(observations) + 1)
    query = out.get('timestampSupported')
    require(type(query) is bool, 'ROTOR_TIMING_INVALID')
    transient = program_bytes + params_bytes + 2 * capture_bytes + (32 if query and compute else 0)
    require(out.get('gpuStateBytes') == state_bytes and out.get('gpuBufferBytes') == state_bytes + transient and out.get('rotorResidentStateBytes') == state_bytes
        and out.get('rotorAllocatedBytes') == state_bytes and out.get('gpuTransientBytes') == transient, 'ROTOR_BUFFER_ACCOUNTING_INVALID')
    require(out.get('computeDispatchCount') == len(compute) and out.get('hostTransfersBetweenSteps') == 0
        and out.get('readbackCount') == 1 and out.get('readbackBytes') == capture_bytes, 'ROTOR_TRANSFER_ACCOUNTING_INVALID')
    require(out.get('stateUploadCount') == int(not r['resume']) and out.get('stateUploadBytes') == (0 if r['resume'] else state_bytes)
        and out.get('stateReused') is r['resume'] and out.get('cumulativeStateUploads') == 1, 'ROTOR_UPLOAD_ACCOUNTING_INVALID')
    for key in ('gpuStateBytes', 'gpuBufferBytes', 'rotorResidentStateBytes', 'rotorAllocatedBytes', 'gpuTransientBytes',
                'computeDispatchCount', 'hostTransfersBetweenSteps', 'readbackCount', 'readbackBytes',
                'stateUploadCount', 'stateUploadBytes', 'cumulativeStateUploads'):
        require(type(out.get(key)) is int, 'ROTOR_ACCOUNTING_TYPE_INVALID')
    if 'programUploadBytes' in out:
        require(type(out['programUploadBytes']) is int and out['programUploadBytes'] == program_bytes + len(compute)*32,
                'ROTOR_UPLOAD_ACCOUNTING_INVALID')
    for key in ('persistentSession', 'residentAfterJob', 'rotorStateRetained', 'temporaryBuffersReleased'):
        require(out.get(key) is True, 'ROTOR_LIFETIME_UNVERIFIED')
    require(out.get('deviceReleased') is False and type(out.get('sessionRuns')) is int and out['sessionRuns'] >= 1, 'ROTOR_LIFETIME_UNVERIFIED')
    require(type(out.get('adapter')) is dict and out['adapter'].get('fallback') is False, 'ROTOR_HARDWARE_UNVERIFIED')
    times = out.get('timings'); require(type(times) is dict, 'ROTOR_TIMING_INVALID')
    for key in ('adapterMs', 'allocationMs', 'compileMs', 'uploadMs', 'computeWallMs', 'readbackMs', 'cpuReferenceMs'):
        require(type(times.get(key)) in (int, float) and math.isfinite(times[key]) and times[key] >= 0, 'ROTOR_TIMING_INVALID')
    require(times['cpuReferenceMs'] == 0, 'ROTOR_TIMING_INVALID')
    gpu = times.get('gpuMs')
    require(gpu is None or type(gpu) in (int, float) and math.isfinite(gpu) and gpu >= 0, 'ROTOR_TIMING_INVALID')
    require(out.get('gpuTimingResolved') is (gpu is not None and gpu >= 1), 'ROTOR_TIMING_INVALID')
    require(type(out.get('kernelWallMs')) in (int,float) and math.isfinite(out['kernelWallMs']) and out['kernelWallMs'] >= 0,
            'ROTOR_TIMING_INVALID')
    if r['resume']:
        require(times['adapterMs'] == 0 and times['compileMs'] == 0, 'ROTOR_RESIDENT_PIPELINE_REBUILT')
    out.update(backendVerified=True, backendMismatches=0, backendVerifyMs=(time.perf_counter()-began)*1000,
        auditScope='Every final phase word and every ordered observation; native reference time is separate from GPU time.')
    return out
