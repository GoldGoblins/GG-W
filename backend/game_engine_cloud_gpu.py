"""Verified relation-cloud programs in a bounded, reusable local GPU session.

Only explicit program requests perform work. The owned Chromium/device may stay
resident between requests for at most 60 idle seconds and ten minutes total.
Release, cancellation, hidden-view handling and shutdown close those resources.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import stat
import struct
import sys
import threading
import time

PROJECT = Path(__file__).resolve().parents[1]
KERNEL = PROJECT / 'qml/components/engine/RelationCloudGPUKernel.js'
HASH_KERNEL = PROJECT / 'qml/components/engine/RelationCloudGPUHashKernel.js'
DYNAMICS_KERNEL = PROJECT / 'qml/components/engine/RelationCloudDynamicsGPUKernel.js'
REQUEST_LIMIT = 65_536
HASH_REQUEST_LIMIT = 1024 * 1024
MATRIX_REQUEST_LIMIT = 2 * 1024 * 1024
HASH_MESSAGE_LIMIT = 131_072
HASH_INPUT_LIMIT = 524_288
OUTPUT_LIMIT = 256 * 1024
SCHEMA = 'gg.cloud-gpu.request.v1'
HASH_SCHEMA = 'gg.cloud-gpu.hash-request.v1'
DYNAMICS_SCHEMA = 'gg.cloud-gpu.dynamics-request.v1'
DYNAMICS_RESIDENT_SCHEMA = 'gg.cloud-gpu.dynamics-request.v2'
AI_SCHEMA = 'gg.cloud-gpu.ai-request.v1'
NEURAL_SCHEMA = 'gg.cloud-gpu.ai-request.v2'
MATRIX_SCHEMA = 'gg.cloud-gpu.matrix-request.v1'
MATRIX_FEATURE_SCHEMA = 'gg.cloud-gpu.matrix-request.v2'
ROTOR_SCHEMA = 'gg.cloud-gpu.rotor-request.v1'
TERMINAL = frozenset(('PASS', 'ERROR', 'UNAVAILABLE', 'SOFTWARE_ONLY', 'CANCELLED'))


class CloudGpuError(ValueError):
    pass


def _require(condition, code):
    if not condition:
        raise CloudGpuError(code)


def _integer(value, low, high):
    _require(type(value) is int and low <= value <= high, 'GPU_INTEGER_INVALID')


def _pairs(items):
    result = {}
    for key, value in items:
        _require(key not in result, 'GPU_DUPLICATE_JSON_KEY')
        result[key] = value
    return result


def _constant(_value):
    raise CloudGpuError('GPU_JSON_CONSTANT_INVALID')


def decode_words(encoded, count):
    _require(type(encoded) is str and len(encoded) <= REQUEST_LIMIT, 'GPU_WORDS_INVALID')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise CloudGpuError('GPU_WORDS_INVALID') from None
    _require(len(raw) == count * 4 and base64.b64encode(raw).decode('ascii') == encoded,
             'GPU_WORDS_INVALID')
    return list(struct.unpack('<' + 'I' * count, raw))


def encode_words(words):
    return base64.b64encode(struct.pack('<' + 'I' * len(words), *words)).decode('ascii')


def hash_messages(request):
    """Decode a small canonical byte batch without retaining alternate data."""
    _require(type(request) is dict and set(request) == {'schema', 'messages'},
             'GPU_HASH_REQUEST_FIELDS_INVALID')
    _require(request['schema'] == HASH_SCHEMA, 'GPU_HASH_REQUEST_SCHEMA_INVALID')
    messages = request['messages']
    _require(type(messages) is list and 1 <= len(messages) <= 17, 'GPU_HASH_MESSAGE_COUNT_INVALID')
    decoded, total = [], 0
    for encoded in messages:
        _require(type(encoded) is str and len(encoded) <= 4 * ((HASH_MESSAGE_LIMIT + 2) // 3),
                 'GPU_HASH_MESSAGE_SIZE_INVALID')
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise CloudGpuError('GPU_HASH_MESSAGE_ENCODING_INVALID') from None
        _require(len(raw) <= HASH_MESSAGE_LIMIT, 'GPU_HASH_MESSAGE_SIZE_INVALID')
        _require(base64.b64encode(raw).decode('ascii') == encoded, 'GPU_HASH_MESSAGE_ENCODING_INVALID')
        total += len(raw)
        _require(total <= HASH_INPUT_LIMIT, 'GPU_HASH_INPUT_BUDGET_EXCEEDED')
        decoded.append(raw)
    return decoded


def validate_dynamics_request(request):
    """Finite integer rotor rules, with no arithmetic-task oracle or opcodes."""
    resident = type(request) is dict and request.get('schema') == DYNAMICS_RESIDENT_SCHEMA
    fields = {
        'schema', 'mode', 'nodeCount', 'caseCount', 'groupCount', 'scale',
        'stepDegrees', 'ticks', 'inputDegrees', 'rates', 'pinned', 'links', 'weights'}
    _require(type(request) is dict and set(request) == fields | ({'resume'} if resident else set()),
        'GPU_DYNAMICS_FIELDS_INVALID')
    _require(request['schema'] in (DYNAMICS_SCHEMA, DYNAMICS_RESIDENT_SCHEMA), 'GPU_DYNAMICS_SCHEMA_INVALID')
    if resident:
        _require(type(request['resume']) is bool, 'GPU_DYNAMICS_RESUME_INVALID')
    _require(request['mode'] in ('logic', 'field-direct', 'field-grouped'), 'GPU_DYNAMICS_MODE_INVALID')
    n, cases, groups = request['nodeCount'], request['caseCount'], request['groupCount']
    _integer(n, 1, 8192); _integer(cases, 1, 256); _integer(groups, 1, 16)
    _require(n * cases <= 8192 and n % groups == 0, 'GPU_DYNAMICS_POINT_BUDGET_INVALID')
    _require(type(request['scale']) is int and request['scale'] in (90, 180, 360),
             'GPU_DYNAMICS_SCALE_INVALID')
    _integer(request['stepDegrees'], 1, 15); _integer(request['ticks'], 1, 4096)
    _require(2 * n * request['scale'] ** 2 < 2 ** 31, 'GPU_DYNAMICS_INTEGER_RANGE_INVALID')
    for name, length, low, high in [('inputDegrees', n * cases, 0, 359),
                                   ('rates', n, -15, 15), ('pinned', n, 0, 1)]:
        values = request[name]
        _require(type(values) is list and len(values) == length
                 and all(type(v) is int and low <= v <= high for v in values),
                 'GPU_DYNAMICS_ARRAY_INVALID')
    links, weights = request['links'], request['weights']
    _require(type(links) is list and type(weights) is list, 'GPU_DYNAMICS_TOPOLOGY_INVALID')
    if request['mode'] == 'logic':
        _require(n <= 64 and groups == 1 and not weights and all(v == 0 for v in request['rates'])
                 and len(links) == n * 3 and all(type(v) is int and 0 <= v < n for v in links),
                 'GPU_DYNAMICS_LOGIC_INVALID')
    else:
        _require(cases == 1 and not links and len(weights) == groups * groups
                 and all(type(v) is int and -1 <= v <= 1 for v in weights),
                 'GPU_DYNAMICS_FIELD_INVALID')
        work = n * (n if request['mode'] == 'field-direct' else groups) * request['ticks']
        _require(work <= (1_000_000_000 if request['mode'] == 'field-direct' else 200_000_000),
                 'GPU_DYNAMICS_WORK_BUDGET_EXCEEDED')
    return request


def dynamics_lut(scale):
    """Canonical first-quadrant rounding plus exact quadrant symmetry."""
    quarter = [(math.floor(scale * math.cos(k * math.pi / 180) + .5),
                math.floor(scale * math.sin(k * math.pi / 180) + .5)) for k in range(90)]
    out = []
    for angle in range(360):
        x, y = quarter[angle % 90]
        out.append(((x, y), (-y, x), (-x, -y), (y, -x))[angle // 90])
    return out


def reference_dynamics(request):
    """Exact scalar integer evolution; grouped field evaluation is algebraically identical.

    This verifies rotor state, never an arithmetic answer. It is not GPU time.
    """
    validate_dynamics_request(request)
    n, cases, groups = request['nodeCount'], request['caseCount'], request['groupCount']
    values = list(request['inputDegrees']); lut = dynamics_lut(request['scale'])
    pins, rates, step = request['pinned'], request['rates'], request['stepDegrees']
    links, weights = request['links'], request['weights']; size = n // groups
    for _ in range(request['ticks']):
        after = [0] * len(values)
        if request['mode'] == 'logic':
            for base in range(0, n * cases, n):
                for node in range(n):
                    i = base + node; angle = values[i]
                    if pins[node]: after[i] = angle; continue
                    x, y = lut[angle]; torque = 0
                    for target in links[node * 3:node * 3 + 3]:
                        tx, ty = lut[values[base + target]]; torque += x * ty - y * tx
                    after[i] = (angle - ((torque > 0) - (torque < 0)) * step) % 360
        else:
            sums = [[0, 0] for _ in range(groups)]
            for i, angle in enumerate(values):
                x, y = lut[angle]; sums[i // size][0] += x; sums[i // size][1] += y
            fields = []
            for group in range(groups):
                fields.append(tuple(sum(weights[group * groups + other] * sums[other][axis]
                                        for other in range(groups)) for axis in (0, 1)))
            for i, angle in enumerate(values):
                if pins[i]: after[i] = angle; continue
                x, y = lut[angle]; fx, fy = fields[i // size]
                torque = x * fy - y * fx
                after[i] = (angle + rates[i] + ((torque > 0) - (torque < 0)) * step) % 360
        values = after
    return values


def _decode_dynamics_array(encoded, count, kind):
    _require(type(encoded) is str and len(encoded) == 4 * ((count * 4 + 2) // 3),
             'GPU_DYNAMICS_ENCODING_INVALID')
    try: raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error): raise CloudGpuError('GPU_DYNAMICS_ENCODING_INVALID') from None
    _require(len(raw) == count * 4 and base64.b64encode(raw).decode('ascii') == encoded,
             'GPU_DYNAMICS_ENCODING_INVALID')
    values = struct.unpack('<' + kind * count, raw)
    _require(kind != 'f' or all(math.isfinite(v) for v in values), 'GPU_DYNAMICS_NONFINITE_POSITION')
    return values


def dynamics_signature(request):
    """The retained rule; tick batch length and the public checkpoint may vary."""
    fields = ('mode', 'nodeCount', 'caseCount', 'groupCount', 'scale', 'stepDegrees',
              'rates', 'pinned', 'links', 'weights')
    return json.dumps({name: request[name] for name in fields}, sort_keys=True, separators=(',', ':'))


def parse_request(raw):
    """Strictly validate the complete request before starting any worker."""
    _require(type(raw) is str and 0 < len(raw) <= MATRIX_REQUEST_LIMIT, 'GPU_REQUEST_SIZE_INVALID')
    try:
        byte_count = len(raw.encode('utf-8'))
        _require(byte_count <= MATRIX_REQUEST_LIMIT, 'GPU_REQUEST_SIZE_INVALID')
        request = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant)
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        raise CloudGpuError('GPU_REQUEST_JSON_INVALID') from None
    if not (type(request) is dict and request.get('schema') == MATRIX_FEATURE_SCHEMA):
        _require(byte_count <= HASH_REQUEST_LIMIT, 'GPU_REQUEST_SIZE_INVALID')
    if type(request) is dict and request.get('schema') == HASH_SCHEMA:
        hash_messages(request)
        return request
    if type(request) is dict and request.get('schema') == ROTOR_SCHEMA:
        from backend.game_engine_cloud_rotor import RotorError, validate_request
        try:
            return validate_request(request)
        except RotorError as error:
            raise CloudGpuError(str(error)) from None
    if type(request) is dict and request.get('schema') in (DYNAMICS_SCHEMA, DYNAMICS_RESIDENT_SCHEMA):
        return validate_dynamics_request(request)
    if type(request) is dict and request.get('schema') == AI_SCHEMA:
        from backend.game_engine_cloud_ai import AIError, validate_request
        try:
            return validate_request(request)
        except AIError as error:
            raise CloudGpuError(str(error)) from None
    if type(request) is dict and request.get('schema') == NEURAL_SCHEMA:
        from backend.game_engine_cloud_neural import NeuralError, validate_request
        try:
            return validate_request(request)
        except NeuralError as error:
            raise CloudGpuError(str(error)) from None
    if type(request) is dict and request.get('schema') in (MATRIX_SCHEMA, MATRIX_FEATURE_SCHEMA):
        from backend.game_engine_cloud_matrix import MatrixError, validate_request
        try:
            return validate_request(request)
        except MatrixError as error:
            raise CloudGpuError(str(error)) from None
    _require(byte_count <= REQUEST_LIMIT, 'GPU_REQUEST_SIZE_INVALID')
    _require(type(request) is dict and set(request) == {
        'schema', 'clouds', 'pointsPerCloud', 'phaseBits', 'words', 'steps', 'inverse'},
        'GPU_REQUEST_FIELDS_INVALID')
    _require(request['schema'] == SCHEMA, 'GPU_REQUEST_SCHEMA_INVALID')
    _integer(request['clouds'], 1, 16)
    _integer(request['pointsPerCloud'], 8, 2048)
    _integer(request['phaseBits'], 2, 12)
    count = request['clouds'] * request['pointsPerCloud']
    _require(count <= 8192, 'GPU_POINT_BUDGET_EXCEEDED')
    _require(type(request['inverse']) is bool, 'GPU_INVERSE_INVALID')
    _require(type(request['steps']) is list and 1 <= len(request['steps']) <= 64,
             'GPU_PROGRAM_SIZE_INVALID')
    for step in request['steps']:
        _require(type(step) is dict and set(step) == {'operation', 'source', 'target'},
                 'GPU_STEP_FIELDS_INVALID')
        _require(step['operation'] in ('ADD', 'SUB', 'XOR'), 'GPU_OPERATION_INVALID')
        _integer(step['source'], 0, request['clouds'] - 1)
        _integer(step['target'], 0, request['clouds'] - 1)
        _require(step['source'] != step['target'], 'GPU_CLOUD_ALIAS_INVALID')
    mask = (1 << (request['phaseBits'] + 2)) - 1
    _require(all(word <= mask for word in decode_words(request['words'], count)),
             'GPU_CODED_WORD_INVALID')
    return request


def effective_steps(request):
    steps = request['steps']
    if not request['inverse']:
        return [dict(step) for step in steps]
    opposite = {'ADD': 'SUB', 'SUB': 'ADD', 'XOR': 'XOR'}
    return [dict(step, operation=opposite[step['operation']]) for step in reversed(steps)]


def reference_words(request):
    """Independent scalar modular reference; never counted as GPU time."""
    n = request['pointsPerCloud']
    words = decode_words(request['words'], request['clouds'] * n)
    mask = (1 << (request['phaseBits'] + 2)) - 1
    for step in effective_steps(request):
        a, b = step['source'] * n, step['target'] * n
        for j in range(n):
            source, target = words[a + j], words[b + j]
            words[b + j] = ((target + source) & mask if step['operation'] == 'ADD' else
                            (target - source) & mask if step['operation'] == 'SUB' else target ^ source)
    return words


def _verify_hardware_timing(result):
    adapter = result.get('adapter')
    _require(type(adapter) is dict and adapter.get('fallback') is not True,
             'GPU_HARDWARE_ADAPTER_UNVERIFIED')
    timings = result.get('timings')
    _require(type(timings) is dict, 'GPU_TIMINGS_INVALID')
    for field in ('compileMs', 'uploadMs', 'computeWallMs', 'readbackMs', 'cpuReferenceMs'):
        number = timings.get(field)
        _require(type(number) in (float, int) and math.isfinite(number) and number >= 0,
                 'GPU_TIMINGS_INVALID')
    gpu_ms = timings.get('gpuMs')
    _require(gpu_ms is None or (type(gpu_ms) in (int, float) and math.isfinite(gpu_ms) and gpu_ms >= 0),
             'GPU_TIMINGS_INVALID')
    _require(type(result.get('gpuTimingResolved')) is bool
             and (not result['gpuTimingResolved'] or (gpu_ms is not None and gpu_ms >= 1)),
             'GPU_TIMINGS_INVALID')


def verify_result(request, value):
    _require(type(value) is dict and value.get('status') in TERMINAL, 'GPU_RESULT_INVALID')
    _require(len(json.dumps(value, ensure_ascii=True).encode('ascii')) <=
             (512 * 1024 if request.get('schema') == ROTOR_SCHEMA else OUTPUT_LIMIT),
             'GPU_RESULT_SIZE_INVALID')
    result = copy.deepcopy(value)
    if result['status'] != 'PASS':
        # Non-success must never carry an output that could accidentally commit.
        result.pop('words', None)
        result.pop('digests', None)
        result.pop('positions', None)
        result.pop('degrees', None)
        result.pop('output', None)
        result.pop('moments', None)
        result.pop('factors', None)
        result.pop('states', None)
        result.pop('observations', None)
        return result
    start = time.perf_counter()
    if request.get('schema') == ROTOR_SCHEMA:
        from backend.game_engine_cloud_rotor import RotorError, verify_result as verify_rotor_result
        try:
            return verify_rotor_result(request, result)
        except RotorError as error:
            raise CloudGpuError(str(error)) from None
    if request.get('schema') in (MATRIX_SCHEMA, MATRIX_FEATURE_SCHEMA):
        from backend.game_engine_cloud_matrix import MatrixError, verify_result as verify_matrix_result
        try:
            return verify_matrix_result(request, result)
        except MatrixError as error:
            raise CloudGpuError(str(error)) from None
    if request.get('schema') == AI_SCHEMA:
        from backend.game_engine_cloud_ai import AIError, verify_result as verify_ai_result
        try:
            return verify_ai_result(request, result)
        except AIError as error:
            raise CloudGpuError(str(error)) from None
    if request.get('schema') == NEURAL_SCHEMA:
        from backend.game_engine_cloud_neural import NeuralError, verify_result as verify_neural_result
        try:
            return verify_neural_result(request, result)
        except NeuralError as error:
            raise CloudGpuError(str(error)) from None
    if request.get('schema') in (DYNAMICS_SCHEMA, DYNAMICS_RESIDENT_SCHEMA):
        validate_dynamics_request(request)
        resident = request['schema'] == DYNAMICS_RESIDENT_SCHEMA
        _require(result.get('schema') == 'gg.cloud-gpu.dynamics-result.v' + ('2' if resident else '1'), 'GPU_DYNAMICS_RESULT_SCHEMA_INVALID')
        count = request['nodeCount'] * request['caseCount']
        expected = reference_dynamics(request)
        actual = _decode_dynamics_array(result.get('degrees'), count, 'I')
        _require(list(actual) == expected, 'GPU_DYNAMICS_STATE_MISMATCH')
        positions = _decode_dynamics_array(result.get('positions'), count * 3, 'f')
        lut = dynamics_lut(request['scale'])
        for i, angle in enumerate(expected):
            x, y = lut[angle]
            target = (x / request['scale'], y / request['scale'],
                      (i % request['nodeCount']) / request['nodeCount'])
            for axis, value in enumerate(target):
                f32 = struct.unpack('<f', struct.pack('<f', value))[0]
                # WGSL division may differ by a few ulps from host rounding.
                _require(abs(positions[i * 3 + axis] - f32) <= 3e-7,
                         'GPU_DYNAMICS_GEOMETRY_MISMATCH')
        config = {name: request[name] for name in ('mode', 'nodeCount', 'caseCount', 'groupCount',
                                                  'scale', 'stepDegrees', 'ticks')}
        _require(result.get('configuration') == dict(config, count=count), 'GPU_DYNAMICS_CONFIG_MISMATCH')
        _require(result.get('dynamicsBuffersRetained') is resident and result.get('deviceReleased') is (not resident)
                 and result.get('buffersReleased') is (not resident) and result.get('hostTransfersBetweenSteps') == 0
                 and type(result.get('hostTransfersBetweenSteps')) is int,
                 'GPU_DYNAMICS_RESOURCE_SCOPE_INVALID')
        _require(type(result.get('tickCount')) is int and result['tickCount'] == request['ticks']
                 and type(result.get('uploadCount')) is int and result['uploadCount'] == (0 if resident and request['resume'] else 7)
                 and type(result.get('readbackCount')) is int and result['readbackCount'] == 2,
                 'GPU_DYNAMICS_ACCOUNTING_INVALID')
        _verify_hardware_timing(result)
        for field in ('projectionMs', 'adapterMs', 'allocationMs'):
            value = result['timings'].get(field)
            _require(type(value) in (float, int) and math.isfinite(value) and value >= 0,
                     'GPU_TIMINGS_INVALID')
        wall = result.get('kernelWallMs')
        _require(type(wall) in (float, int) and math.isfinite(wall) and wall >= 0
                 and result['timings']['cpuReferenceMs'] == 0, 'GPU_TIMINGS_INVALID')
        state_bytes, position_bytes = count * 4, count * 12
        allocated = (3 * state_bytes + 2 * position_bytes + 2880 + request['nodeCount'] * 8
                     + max(4, len(request['links']) * 4) + max(4, len(request['weights']) * 4)
                     + request['groupCount'] * 8 + 32
                     + (32 if result['timings']['gpuMs'] is not None else 0))
        buffers = result.get('buffers')
        _require(type(result.get('explicitGpuBufferBytes')) is int
                 and result['explicitGpuBufferBytes'] == allocated
                 and type(result.get('dynamicsStateBytes')) is int
                 and result['dynamicsStateBytes'] == state_bytes * 2
                 and type(buffers) is dict
                 and all(type(buffers.get(name)) is int and buffers[name] == value for name, value in
                         [('allocatedBytes', allocated), ('stateBytes', state_bytes * 2),
                          ('positionBytes', position_bytes), ('stagingBytes', position_bytes + state_bytes)])
                 and type(result.get('computeDispatchCount')) is int
                 and result['computeDispatchCount'] == request['ticks'] * (2 if request['mode'] == 'field-grouped' else 1)
                 and type(result.get('projectionDispatchCount')) is int
                 and result['projectionDispatchCount'] == 1,
                 'GPU_DYNAMICS_BUFFER_ACCOUNTING_INVALID')
        if resident:
            _require(result.get('stateReused') is request['resume']
                     and type(result.get('dynamicsResidentStateBytes')) is int
                     and result['dynamicsResidentStateBytes'] == state_bytes * 2
                     and type(result.get('dynamicsAllocatedBytes')) is int
                     and result['dynamicsAllocatedBytes'] == allocated
                     and type(result.get('sessionRuns')) is int and result['sessionRuns'] >= 1
                     and type(result.get('cumulativeUploads')) is int and result['cumulativeUploads'] == 7
                     and type(result.get('completedTicks')) is int
                     and request['ticks'] <= result['completedTicks'] <= 2 ** 53 - 1,
                     'GPU_DYNAMICS_RESIDENCY_UNVERIFIED')
            if request['resume']:
                _require(all(result['timings'][name] == 0 for name in ('adapterMs', 'allocationMs', 'compileMs', 'uploadMs')),
                         'GPU_DYNAMICS_REUSE_TIMING_INVALID')
        result['backendVerified'] = True
        result['backendMismatches'] = 0
        result['backendVerifyMs'] = (time.perf_counter() - start) * 1000
        result['verificationScope'] = 'Every integer rotor state and GPU-projected xyz; no arithmetic-task oracle.'
        return result
    if request.get('schema') == HASH_SCHEMA:
        messages = hash_messages(request)
        _require(result.get('schema') == 'gg.cloud-gpu.hash-result.v1', 'GPU_HASH_RESULT_SCHEMA_INVALID')
        digests = result.get('digests')
        _require(type(digests) is list and len(digests) == len(messages)
                 and all(type(value) is str and re.fullmatch('[0-9a-f]{64}', value) for value in digests),
                 'GPU_HASH_DIGESTS_INVALID')
        _require(digests == [hashlib.sha256(raw).hexdigest() for raw in messages], 'GPU_HASH_OUTPUT_MISMATCH')
        correct = result.get('correctness')
        _require(type(correct) is dict and type(correct.get('mismatches')) is int
                 and correct['mismatches'] == 0 and type(correct.get('checkedMessages')) is int
                 and correct['checkedMessages'] == len(messages), 'GPU_HASH_AUDIT_FAILED')
        _require(type(result.get('messageCount')) is int and result['messageCount'] == len(messages)
                 and type(result.get('inputBytes')) is int
                 and result['inputBytes'] == sum(map(len, messages)), 'GPU_HASH_ACCOUNTING_INVALID')
        padded_bytes = sum(((len(raw) + 9 + 63) // 64) * 64 for raw in messages)
        _require(type(result.get('paddedBytes')) is int and result['paddedBytes'] == padded_bytes
                 and type(result.get('uploadCount')) is int and result['uploadCount'] == 2
                 and type(result.get('readbackCount')) is int and result['readbackCount'] == 1,
                 'GPU_HASH_TRANSFER_ACCOUNTING_INVALID')
        _require(result.get('hashBuffersRetained') is False, 'GPU_HASH_BUFFER_SCOPE_INVALID')
        _verify_hardware_timing(result)
        result['backendVerified'] = True
        result['backendMismatches'] = 0
        result['backendVerifyMs'] = (time.perf_counter() - start) * 1000
        return result
    count = request['clouds'] * request['pointsPerCloud']
    actual = decode_words(result.get('words'), count)
    expected = reference_words(request)
    _require(actual == expected, 'GPU_OUTPUT_MISMATCH')
    _require(result.get('residentDuringProgram') is True
             and type(result.get('hostTransfersBetweenSteps')) is int
             and result['hostTransfersBetweenSteps'] == 0, 'GPU_RESIDENCY_UNVERIFIED')
    correct = result.get('correctness')
    _require(type(correct) is dict and type(correct.get('mismatches')) is int
             and correct['mismatches'] == 0 and type(correct.get('inverseMismatches')) is int
             and correct['inverseMismatches'] == 0, 'GPU_AUDIT_FAILED')
    _verify_hardware_timing(result)
    result['backendVerified'] = True
    result['backendMismatches'] = 0
    result['backendVerifyMs'] = (time.perf_counter() - start) * 1000
    return result


class CloudGpuSession:
    """One serialized explicit program with a bounded reusable browser/device.

    Admission and result publication share a lock. A cancelled operation can
    never publish its late output, and a closing runtime cannot be re-admitted.
    Timer callbacks carry their runtime/job identity so old leases cannot close
    a later runtime or interrupt the next operation.
    """
    def __init__(self, *, idle_timeout=60, lifetime=600, operation_timeout=110,
                 runtime_factory=None):
        for value, maximum in ((idle_timeout, 60), (lifetime, 600), (operation_timeout, 110)):
            _require(type(value) in (float, int) and math.isfinite(value)
                     and 0 < value <= maximum, 'GPU_SESSION_BOUND_INVALID')
        self._idle_timeout = idle_timeout
        self._lifetime = lifetime
        self._operation_timeout = operation_timeout
        self._runtime_factory = runtime_factory
        self._lock = threading.Lock()
        self._thread = None
        self._cleanup_thread = None
        self._job = None
        self._runtime = None
        self._runtime_ready = False
        self._closing_runtime = None
        self._release_token = None
        self._idle_timer = None
        self._hard_timer = None
        self._watchdog = None
        self._born = 0
        self._idle_deadline = 0
        self._gpu_bytes = 0
        self._telemetry_bytes = 0
        self._retained_signature = None
        self._resident_runs = self._resident_uploads = 0
        self._dynamics_checkpoint = None
        self._dynamics_runs = self._dynamics_ticks = self._dynamics_allocated = 0
        self._ai_checkpoint = None
        self._ai_runs = self._ai_allocated = 0
        self._rotor_checkpoint = None
        self._rotor_runs = self._rotor_allocated = 0
        self._closed = False
        self._releasing = False
        self._cleanup = {}
        self._state = {'status': 'IDLE'}

    @staticmethod
    def _timer(delay, callback, *args):
        timer = threading.Timer(max(0, delay), callback, args=args)
        timer.daemon = True
        timer.start()
        return timer

    def status(self):
        with self._lock:
            return copy.deepcopy(self._state)

    def resident(self):
        """Small telemetry only: this endpoint never returns the cloud words."""
        with self._lock:
            # Closing the browser interrupts evaluation, but its worker may
            # still be unwinding. IDLE must also mean a new job can be admitted.
            releasing = self._releasing or self._job is not None and self._job['cancelled']
            resident = self._runtime is not None and self._runtime_ready and not releasing
            deadlines = [self._born + self._lifetime] if resident else []
            if resident and self._job is None and self._idle_deadline:
                deadlines.append(self._idle_deadline)
            remaining = max(0, (min(deadlines) - time.monotonic()) * 1000) if deadlines else 0
            return dict(status='RELEASING' if releasing else 'RESIDENT' if resident else 'IDLE',
                        resident=resident, gpuStateBytes=self._telemetry_bytes if resident else 0,
                        dynamicsResidentStateBytes=(len(self._dynamics_checkpoint[1]) * 8
                            if resident and self._dynamics_checkpoint else 0),
                        dynamicsAllocatedBytes=self._dynamics_allocated if resident else 0,
                        dynamicsCompletedTicks=self._dynamics_ticks if resident else 0,
                        aiResidentStateBytes=1088 if resident and self._ai_checkpoint else 0,
                        aiAllocatedBytes=self._ai_allocated if resident else 0,
                        rotorResidentStateBytes=self._rotor_allocated if resident else 0,
                        rotorAllocatedBytes=self._rotor_allocated if resident else 0,
                        leaseRemainingMs=remaining,
                        lifetimeRemainingMs=(max(0, (self._born + self._lifetime - time.monotonic()) * 1000)
                                             if resident else 0), **self._cleanup)

    def request(self, action, payload=''):
        try:
            if action in ('status', 'resident', 'cancel', 'release'):
                _require(payload == '', 'GPU_CONTROL_PAYLOAD_INVALID')
                return (self.status() if action == 'status' else self.resident() if action == 'resident'
                        else self.cancel() if action == 'cancel' else self.release())
            _require(action == 'start', 'GPU_ACTION_INVALID')
            request = parse_request(payload)
            with self._lock:
                if self._closed:
                    return {'status': 'ERROR', 'error': 'GPU_SESSION_CLOSED'}
                if self._job is not None or self._releasing:
                    return {'status': 'BUSY', 'error': 'GPU_WORK_ALREADY_RUNNING'}
                if self._closing_runtime is not None:
                    return {'status': 'ERROR', 'error': 'GPU_RELEASE_UNVERIFIED'}
                if request['schema'] == DYNAMICS_RESIDENT_SCHEMA and request['resume']:
                    _require(self._runtime_ready and self._dynamics_checkpoint ==
                             (dynamics_signature(request), tuple(request['inputDegrees'])),
                             'GPU_DYNAMICS_STATE_LOST')
                if request['schema'] == AI_SCHEMA and request['resume']:
                    _require(self._runtime_ready and self._ai_checkpoint ==
                             (tuple(request['states']), request['trainedPatterns']),
                             'GPU_AI_STATE_LOST')
                if request['schema'] == ROTOR_SCHEMA and request['resume']:
                    from backend.game_engine_cloud_rotor import checkpoint
                    _require(self._runtime_ready and self._rotor_checkpoint == checkpoint(request),
                             'ROTOR_RESIDENT_STATE_MISMATCH')
                if self._idle_timer is not None:
                    self._idle_timer.cancel()
                    self._idle_timer = None
                self._idle_deadline = 0
                job = {'cancelled': False, 'failure': None}
                self._job = job
                self._state = {'status': 'RUNNING'}
                self._thread = threading.Thread(target=self._run, args=(job, request),
                                                daemon=True, name='gg-cloud-gpu')
                self._thread.start()
                return dict(self._state)
        except CloudGpuError as error:
            return {'status': 'ERROR', 'error': str(error)}
        except (ValueError, TypeError, RecursionError):
            return {'status': 'ERROR', 'error': 'GPU_REQUEST_INVALID'}

    def _run(self, job, request):
        runtime = None
        hashing = request['schema'] == HASH_SCHEMA
        dynamics = request['schema'] in (DYNAMICS_SCHEMA, DYNAMICS_RESIDENT_SCHEMA)
        retained_dynamics = request['schema'] == DYNAMICS_RESIDENT_SCHEMA
        ai = request['schema'] == AI_SCHEMA
        neural = request['schema'] == NEURAL_SCHEMA
        matrix = request['schema'] in (MATRIX_SCHEMA, MATRIX_FEATURE_SCHEMA)
        rotor = request['schema'] == ROTOR_SCHEMA
        auxiliary = hashing or dynamics or ai or matrix or neural or rotor
        try:
            with self._lock:
                if not job['cancelled']:
                    runtime = self._runtime
                    if runtime is None:
                        if self._runtime_factory is None:
                            from backend.game_engine_logic_lab import BrowserGpuRuntime
                            runtime = BrowserGpuRuntime(timeout_s=90, script_path=KERNEL)
                        else:
                            runtime = self._runtime_factory()
                        self._runtime = runtime
                        self._runtime_ready = False
                        self._telemetry_bytes = 0
                        self._born = time.monotonic()
                        self._cleanup = {}
                        self._retained_signature = None
                        self._resident_runs = self._resident_uploads = 0
                        self._dynamics_checkpoint = self._ai_checkpoint = None
                        self._dynamics_runs = self._dynamics_ticks = self._dynamics_allocated = 0
                        self._ai_runs = self._ai_allocated = 0
                        self._rotor_checkpoint = None
                        self._rotor_runs = self._rotor_allocated = 0
                        self._hard_timer = self._timer(self._lifetime, self._expire_runtime, runtime, 'LIFETIME')
                    self._watchdog = self._timer(self._operation_timeout, self._expire_job, job)
                    expected_gpu_bytes = self._gpu_bytes
                    if retained_dynamics:
                        expected_dynamics_runs = self._dynamics_runs + 1 if request['resume'] else 1
                        expected_dynamics_ticks = (self._dynamics_ticks if request['resume'] else 0) + request['ticks']
                        _require(expected_dynamics_ticks <= 2 ** 53 - 1, 'GPU_DYNAMICS_TICK_COUNTER_LIMIT')
                    if ai:
                        expected_ai_runs = self._ai_runs + 1 if request['resume'] else 1
                    if rotor:
                        expected_rotor_runs = self._rotor_runs + 1 if request['resume'] else 1
                    if not auxiliary:
                        dimensions = tuple(request[key] for key in ('clouds', 'pointsPerCloud', 'phaseBits'))
                        expected_reuse = self._retained_signature == (dimensions, request['words'])
                        expected_runs = self._resident_runs + 1
                        expected_uploads = self._resident_uploads + int(not expected_reuse)
            if runtime is None:
                state = {'status': 'CANCELLED'}
            else:
                # The sole admitted operation chooses only our bundled script;
                # no caller-controlled path or extra page/runtime is created.
                if rotor:
                    from backend.game_engine_cloud_rotor import ROTOR_KERNEL
                    runtime.script_path = ROTOR_KERNEL
                elif neural:
                    from backend.game_engine_cloud_neural import NEURAL_KERNEL
                    runtime.script_path = NEURAL_KERNEL
                elif ai:
                    from backend.game_engine_cloud_ai import AI_KERNEL
                    runtime.script_path = AI_KERNEL
                elif matrix:
                    from backend.game_engine_cloud_matrix import MATRIX_KERNEL
                    runtime.script_path = MATRIX_KERNEL
                else:
                    runtime.script_path = DYNAMICS_KERNEL if dynamics else HASH_KERNEL if hashing else KERNEL
                runtime.open()
                value = runtime.evaluate(request)
                result = verify_result(request, value)
                if result['status'] == 'PASS':
                    _require(result.get('persistentSession') is True
                             and result.get('residentAfterJob' if auxiliary else 'residentAfterProgram') is True,
                             'GPU_PERSISTENCE_UNVERIFIED')
                    _require(type(result.get('gpuStateBytes')) is int
                             and result['gpuStateBytes'] == (request['clouds'] * request['pointsPerCloud'] * 4 if rotor else
                                                           expected_gpu_bytes if auxiliary else
                                                           request['clouds'] * request['pointsPerCloud'] * 4),
                             'GPU_STATE_BYTES_INVALID')
                    if not auxiliary:
                        _require(type(result.get('stateReused')) is bool
                                 and type(result.get('uploadCount')) is int
                                 and result['stateReused'] is expected_reuse
                                 and result['uploadCount'] == int(not expected_reuse)
                                 and (not expected_reuse or result['timings']['uploadMs'] == 0),
                                 'GPU_UPLOAD_ACCOUNTING_INVALID')
                        _require(type(result.get('sessionRuns')) is int and result['sessionRuns'] == expected_runs
                                 and type(result.get('cumulativeUploads')) is int
                                 and result['cumulativeUploads'] == expected_uploads,
                                 'GPU_SESSION_ACCOUNTING_INVALID')
                    if retained_dynamics:
                        _require(result['sessionRuns'] == expected_dynamics_runs
                                 and result['completedTicks'] == expected_dynamics_ticks,
                                 'GPU_DYNAMICS_SESSION_ACCOUNTING_INVALID')
                    if ai:
                        _require(result.get('sessionRuns') == expected_ai_runs
                                 and type(result.get('sessionRuns')) is int
                                 and result.get('cumulativeStateUploads') == 1,
                                 'GPU_AI_SESSION_ACCOUNTING_INVALID')
                    if rotor:
                        _require(result.get('sessionRuns') == expected_rotor_runs,
                                 'ROTOR_SESSION_ACCOUNTING_INVALID')
                state = {'status': result['status'], 'result': result}
                if result.get('error'):
                    state['error'] = result['error']
        except CloudGpuError as error:
            state = {'status': 'ERROR', 'error': str(error)}
        except Exception as error:
            state = ({'status': 'UNAVAILABLE', 'error': 'GPU_BROWSER_UNAVAILABLE'}
                     if type(error) is RuntimeError and str(error) == 'GPU_BROWSER_UNAVAILABLE' else
                     {'status': 'ERROR', 'error': 'GPU_EXECUTION_FAILED'})
        with self._lock:
            if self._watchdog is not None:
                self._watchdog.cancel()
                self._watchdog = None
            if job['cancelled']:
                state = {'status': 'ERROR', 'error': job['failure']} if job['failure'] else {'status': 'CANCELLED'}
            # This is the last operation the worker performs under the shared
            # lock. Polling PASS therefore observes admission as already clear.
            self._job = None
            self._state = dict(state, **self._cleanup)
            if state['status'] == 'PASS' and self._runtime is runtime and not self._releasing:
                self._runtime_ready = True
                self._telemetry_bytes = state['result']['gpuStateBytes']
                if not auxiliary:
                    self._gpu_bytes = state['result']['gpuStateBytes']
                    self._retained_signature = (dimensions, state['result']['words'])
                    self._resident_runs = expected_runs
                    self._resident_uploads = expected_uploads
                if retained_dynamics:
                    self._dynamics_checkpoint = (dynamics_signature(request),
                        _decode_dynamics_array(state['result']['degrees'], request['nodeCount'] * request['caseCount'], 'I'))
                    self._dynamics_runs, self._dynamics_ticks = expected_dynamics_runs, expected_dynamics_ticks
                    self._dynamics_allocated = state['result']['dynamicsAllocatedBytes']
                if ai:
                    self._ai_checkpoint = (_decode_dynamics_array(state['result']['degrees'], 272, 'I'),
                                           state['result']['trainedPatterns'])
                    self._ai_runs = expected_ai_runs
                    self._ai_allocated = state['result']['aiAllocatedBytes']
                if rotor:
                    from backend.game_engine_cloud_rotor import checkpoint
                    self._rotor_checkpoint = checkpoint(request, state['result']['words'])
                    self._rotor_runs = expected_rotor_runs
                    self._rotor_allocated = state['result']['rotorAllocatedBytes']
                self._idle_deadline = time.monotonic() + self._idle_timeout
                self._idle_timer = self._timer(self._idle_timeout, self._expire_runtime, runtime, 'IDLE')
                # The UI can rotate this bounded native runtime between verified
                # jobs without mistaking the renewable idle lease for lifetime.
                self._state['leaseRemainingMs'] = max(0, min(
                    self._idle_deadline, self._born + self._lifetime) - time.monotonic()) * 1000
                self._state['lifetimeRemainingMs'] = max(
                    0, self._born + self._lifetime - time.monotonic()) * 1000
            elif self._runtime is runtime and runtime is not None:
                self._begin_release_locked('ERROR')

    def _expire_job(self, job):
        with self._lock:
            if self._job is not job:
                return
            job['failure'] = 'GPU_OPERATION_TIMEOUT'
            job['cancelled'] = True
            self._state = {'status': 'ERROR', 'error': job['failure']}
            self._begin_release_locked('TIMEOUT')

    def _expire_runtime(self, runtime, reason):
        with self._lock:
            if self._runtime is not runtime or (reason == 'IDLE' and self._job is not None):
                return
            # A cancelled idle timer may already be waiting for this lock when
            # a new operation arrives. Its old deadline must not expire a new
            # idle lease of the same retained runtime.
            if reason == 'IDLE' and time.monotonic() < self._idle_deadline:
                return
            if self._job is not None:
                self._job['cancelled'] = True
                self._job['failure'] = 'GPU_SESSION_LIFETIME_EXPIRED'
                self._state = {'status': 'ERROR', 'error': self._job['failure']}
            else:
                self._state = {'status': 'IDLE'}
            self._begin_release_locked(reason)

    def _begin_release_locked(self, reason):
        if self._idle_timer is not None:
            self._idle_timer.cancel()
            self._idle_timer = None
        if self._hard_timer is not None:
            self._hard_timer.cancel()
            self._hard_timer = None
        self._idle_deadline = 0
        self._runtime_ready = False
        self._gpu_bytes = 0
        self._telemetry_bytes = 0
        self._retained_signature = None
        self._dynamics_checkpoint = self._ai_checkpoint = None
        self._dynamics_runs = self._dynamics_ticks = self._dynamics_allocated = 0
        self._ai_runs = self._ai_allocated = 0
        self._rotor_checkpoint = None
        self._rotor_runs = self._rotor_allocated = 0
        self._state['releaseReason'] = reason
        if self._releasing:
            return
        runtime = self._runtime or self._closing_runtime
        self._runtime = None
        if runtime is None:
            return
        self._closing_runtime = runtime
        self._releasing = True
        token = object()
        self._release_token = token
        self._cleanup_thread = threading.Thread(target=self._finish_release, args=(runtime, token),
                                               daemon=True, name='gg-cloud-gpu-release')
        self._cleanup_thread.start()

    def _finish_release(self, runtime, token):
        try:
            metadata = runtime.close()
            metadata = metadata if type(metadata) is dict else {}
            stopped = metadata.get('browser_stopped') is True
            cleaned = stopped and metadata.get('scratch_cleaned') is True and not metadata.get('cleanup_error')
            amount = metadata.get('scratch_bytes_before_cleanup', 0)
            amount = amount if type(amount) is int and amount >= 0 else 0
            cleanup = {'controller_browser_stopped': stopped, 'controller_scratch_cleaned': cleaned,
                       'controller_scratch_bytes_reclaimed': amount if cleaned else 0}
            if metadata.get('budget_check_failed'):
                cleanup['controller_budget_check_failed'] = True
            if not cleaned:
                cleanup['error'] = 'GPU_RELEASE_UNVERIFIED'
        except Exception:
            cleaned = False
            cleanup = {'controller_browser_stopped': False, 'controller_scratch_cleaned': False,
                       'error': 'GPU_RELEASE_FAILED'}
        with self._lock:
            if self._release_token is not token:
                return
            self._releasing = False
            self._cleanup = cleanup
            if cleaned:
                self._closing_runtime = None
            self._state.update(cleanup)

    def cancel(self):
        with self._lock:
            if self._job is not None:
                self._job['cancelled'] = True
                self._state = {'status': 'CANCELLED'}
            elif self._runtime is not None or self._closing_runtime is not None:
                self._state = {'status': 'IDLE'}
            self._begin_release_locked('CANCELLED')
            return copy.deepcopy(self._state)

    def release(self):
        self.cancel()
        with self._lock:
            if self._state.get('releaseReason') == 'CANCELLED':
                self._state['releaseReason'] = 'RELEASED'
        return self.resident()

    def close(self):
        with self._lock:
            self._closed = True
        self.cancel()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=5)
        cleanup_thread = self._cleanup_thread
        if cleanup_thread is not None:
            cleanup_thread.join(timeout=5)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request-file', required=True)
    args = parser.parse_args(argv)
    try:
        path = Path(args.request_file)
        _require(path.is_absolute() and '..' not in path.parts, 'GPU_REQUEST_PATH_INVALID')
        info = path.lstat()
        _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                 and not getattr(info, 'st_file_attributes', 0) & 0x400
                 and 0 < info.st_size <= MATRIX_REQUEST_LIMIT, 'GPU_REQUEST_FILE_INVALID')
        with path.open('rb') as stream:
            raw = stream.read(MATRIX_REQUEST_LIMIT + 1)
        _require(len(raw) <= MATRIX_REQUEST_LIMIT, 'GPU_REQUEST_SIZE_INVALID')
        request = parse_request(raw.decode('utf-8'))
        from backend.game_engine_logic_lab import run_browser_gpu
        hashing = request['schema'] == HASH_SCHEMA
        dynamics = request['schema'] in (DYNAMICS_SCHEMA, DYNAMICS_RESIDENT_SCHEMA)
        ai = request['schema'] == AI_SCHEMA
        neural = request['schema'] == NEURAL_SCHEMA
        matrix = request['schema'] in (MATRIX_SCHEMA, MATRIX_FEATURE_SCHEMA)
        rotor = request['schema'] == ROTOR_SCHEMA
        if rotor:
            from backend.game_engine_cloud_rotor import ROTOR_KERNEL
        if ai:
            from backend.game_engine_cloud_ai import AI_KERNEL
        if matrix:
            from backend.game_engine_cloud_matrix import MATRIX_KERNEL
        if neural:
            from backend.game_engine_cloud_neural import NEURAL_KERNEL
        value = run_browser_gpu(request, timeout_s=90,
                                script_path=ROTOR_KERNEL if rotor else NEURAL_KERNEL if neural else MATRIX_KERNEL if matrix else AI_KERNEL if ai else DYNAMICS_KERNEL if dynamics else HASH_KERNEL if hashing else KERNEL)
        if hashing and type(value) is dict:
            value['residentAfterJob'] = False
        result = verify_result(request, value)
    except CloudGpuError as error:
        result = {'status': 'ERROR', 'error': str(error)}
    except Exception:
        result = {'status': 'ERROR', 'error': 'GPU_EXECUTION_FAILED'}
    # Bounded captured IPC only. Parent does not forward stdout/stderr to logs.
    print(json.dumps(result, ensure_ascii=True, separators=(',', ':')))
    return 0 if result.get('status') == 'PASS' else 2


if __name__ == '__main__':
    sys.exit(main())
