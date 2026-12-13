"""Isolated motion-based logic proof, with no product or UI changes.

Each non-pinned point follows one generic first-order phase rule:
    d theta_i / dt = -sum(sin(theta_j - theta_i), j in its three neighbours).
Two neighbours are signal inputs and the third is a pinned phase-zero bias.
For settled inputs in phases 0/pi, the repulsive field implements NAND: it
settles opposite the majority of the two inputs and zero bias. Nine such
couplings form a full adder, and the same fixed topology handles every input.

This is a directed phase-relaxation experiment, not an electron/light model,
proof of reversible computation, energy measurement, or acceleration claim.
Only geometry is decoded; ordinary integer addition appears in verification
after readout, never in the dynamics. Synthetic state remains in RAM.
"""
from __future__ import annotations

import base64
import binascii
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import unittest


PROJECT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')
DEFAULT_TICKS = 2048
DEFAULT_DT = struct.unpack('<f', struct.pack('<f', .025))[0]
MAX_MATERIALIZED_NODES = 16_384


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(label + ' outside supported bounds')
    return value


def _f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def build_experiment(width=4, offset=0., seed=20261203, disconnected=False):
    """Return a fixed coupling graph plus independent phase-encoded cases.

    caseInputs/outputIndices are verifier metadata, not updater instructions.
    GPU callers must select only the generic dynamics fields for their request.
    """
    _integer(width, 1, 4, 'width')
    _integer(seed, 0, 0xffffffff, 'seed')
    if type(offset) not in (int, float) or not math.isfinite(offset) or not 0 <= offset <= math.tau:
        raise ValueError('offset outside supported bounds')
    if type(disconnected) is not bool:
        raise ValueError('disconnected must be boolean')
    links = [[0, 0, 0] for _ in range(1 + 2 * width)]
    pinned = [1] * len(links)

    def nand(first, second):
        node = len(links)
        links.append([first, second, 0])
        pinned.append(0)
        return node

    carry = 0
    output_indices = []
    for bit in range(width):
        first, second = 1 + bit, 1 + width + bit
        common = nand(first, second)
        left, right = nand(first, common), nand(second, common)
        either = nand(left, right)
        combined = nand(either, carry)
        low, high = nand(either, combined), nand(carry, combined)
        output_indices.append(nand(low, high))
        carry = nand(common, combined)
    output_indices.append(carry)
    count = len(links)
    if count > 64:
        raise ValueError('template node budget exceeded')
    if disconnected:
        # With self-links, every sine difference is exactly zero. The same
        # update rule therefore leaves undecided initial phases motionless.
        links = [[node, node, node] if not pinned[node] else row
                 for node, row in enumerate(links)]
    cases = [[first, second] for first in range(1 << width)
             for second in range(1 << width)]
    if count * len(cases) > MAX_MATERIALIZED_NODES:
        raise ValueError('materialized state budget exceeded')
    phases = []
    jitter_offset = (seed & 0xffff) * .0001
    for case, (first, second) in enumerate(cases):
        for node in range(count):
            if pinned[node]:
                if node == 0:
                    angle = offset
                elif node <= width:
                    angle = offset + math.pi * ((first >> (node - 1)) & 1)
                else:
                    angle = offset + math.pi * ((second >> (node - width - 1)) & 1)
            else:
                angle = offset + math.pi / 2 + .11 * math.sin(
                    (node + 1) * 1.71 + jitter_offset)
            phases.append(_f32(angle))
    return {'width': width, 'offset': float(offset), 'seed': seed,
            'nodeCount': count, 'caseCount': len(cases),
            'links': [value for row in links for value in row],
            'pinned': pinned, 'inputPhases': phases,
            'caseInputs': cases, 'outputIndices': output_indices,
            'referenceIndex': 0, 'ticks': DEFAULT_TICKS, 'dt': DEFAULT_DT}


def decode_position_bytes(text, count):
    """Decode only canonical little-endian Float32 observed coordinates."""
    _integer(count, 1, MAX_MATERIALIZED_NODES * 3, 'coordinate count')
    if type(text) is not str or len(text) != 4 * ((count * 4 + 2) // 3):
        raise ValueError('coordinate encoding length invalid')
    try:
        raw = base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('coordinate encoding invalid') from None
    if len(raw) != count * 4 or base64.b64encode(raw).decode('ascii') != text:
        raise ValueError('coordinate encoding invalid')
    return list(struct.unpack('<' + 'f' * count, raw))


def decode_positions(positions, *, node_count, case_count, output_indices,
                     reference_index=0, min_margin=.9):
    """Read binary relative phase from geometry, with no input/oracle access.

    All points move in planes normal to the public z axis. The normalized dot
    product of observed radial xy vectors measures cos(relative phase). A
    value near zero is unsettled and never accepted as a binary output.
    """
    _integer(node_count, 1, 64, 'node count')
    _integer(case_count, 1, 256, 'case count')
    _integer(reference_index, 0, node_count - 1, 'reference index')
    if node_count * case_count > MAX_MATERIALIZED_NODES:
        raise ValueError('observed state budget exceeded')
    if (not isinstance(output_indices, (list, tuple)) or not 1 <= len(output_indices) <= 5
            or any(type(index) is not int or not 0 <= index < node_count for index in output_indices)
            or len(set(output_indices)) != len(output_indices)):
        raise ValueError('output indices invalid')
    if type(min_margin) not in (float, int) or not math.isfinite(min_margin) or not 0 < min_margin < 1:
        raise ValueError('phase margin invalid')
    if not isinstance(positions, (list, tuple)) or len(positions) != node_count * case_count * 3:
        raise ValueError('observed position shape invalid')
    if not all(type(value) in (float, int) and math.isfinite(value) for value in positions):
        raise ValueError('observed coordinate invalid')
    values, margins, unsettled = [], [], 0
    minimum = 1.
    for case in range(case_count):
        base = case * node_count * 3
        ref = base + reference_index * 3
        rx, ry = positions[ref], positions[ref + 1]
        length = math.hypot(rx, ry)
        value, valid, case_margin = 0, length > 1e-8, 1.
        for bit, node in enumerate(output_indices):
            at = base + node * 3
            x, y = positions[at], positions[at + 1]
            norm = length * math.hypot(x, y)
            score = (rx * x + ry * y) / norm if norm > 1e-16 else 0.
            magnitude = min(1., abs(score))
            minimum = min(minimum, magnitude)
            case_margin = min(case_margin, magnitude)
            if magnitude < min_margin:
                valid = False
                unsettled += 1
            if score < 0:
                value |= 1 << bit
        values.append(value if valid else None)
        margins.append(case_margin)
    return {'values': values, 'minMargin': minimum, 'caseMargins': margins,
            'unsettledNodes': unsettled}


CPU_SCRIPT = r"""
const fs=require('node:fs');
const cfg=JSON.parse(fs.readFileSync(0,'utf8'));
const n=cfg.nodeCount,cases=cfg.caseCount,total=n*cases,dt=Math.fround(cfg.dt);
if(!Number.isInteger(n)||n<1||n>64||!Number.isInteger(cases)||cases<1||cases>256
 ||total>16384||!Number.isInteger(cfg.ticks)||cfg.ticks<1||cfg.ticks>4096
 ||!Number.isFinite(dt)||dt<=0||dt>.05||cfg.links.length!==n*3
 ||cfg.pinned.length!==n||cfg.inputPhases.length!==total)throw Error('BOUNDED_CONFIG_INVALID');
let state=Float32Array.from(cfg.inputPhases),next=new Float32Array(total);
const links=Uint32Array.from(cfg.links),pinned=Uint32Array.from(cfg.pinned);
if(!state.every(Number.isFinite)||!links.every(x=>x<n)||!pinned.every(x=>x===0||x===1))
 throw Error('BOUNDED_STATE_INVALID');
const started=performance.now();
for(let tick=0;tick<cfg.ticks;tick++){
 for(let c=0;c<cases;c++){
  const base=c*n;
  for(let i=0;i<n;i++){
   const at=base+i,theta=state[at];
   if(pinned[i]){next[at]=theta;continue;}
   const edge=i*3;
   const speed=-Math.sin(state[base+links[edge]]-theta)
       -Math.sin(state[base+links[edge+1]]-theta)
       -Math.sin(state[base+links[edge+2]]-theta);
   next[at]=Math.fround(theta+dt*speed);
  }
 }
 const temporary=state;state=next;next=temporary;
}
const integrateMs=performance.now()-started;
const bytes=Buffer.alloc(total*3*4);
for(let c=0;c<cases;c++)for(let node=0;node<n;node++){
 const at=c*n+node,offset=at*12,angle=state[at];
 bytes.writeFloatLE(Math.fround(Math.cos(angle)),offset);
 bytes.writeFloatLE(Math.fround(Math.sin(angle)),offset+4);
 bytes.writeFloatLE(Math.fround((node/(n-1||1)-.5)*2),offset+8);
}
console.log(JSON.stringify({positions:bytes.toString('base64'),integrateMs,
 stateBytes:state.byteLength,snapshotBytes:bytes.length,ticks:cfg.ticks,dt}));
"""


def run_cpu_relaxation(experiment, ticks=None):
    """Run the generic phase rule in installed Node; keep no fixture files."""
    if NODE is None:
        raise RuntimeError('Installed Node required for phase dynamics proof')
    selected_ticks = experiment['ticks'] if ticks is None else ticks
    _integer(selected_ticks, 1, 4096, 'ticks')
    # Verifier labels and output wiring are deliberately excluded from the
    # updater's input. The dynamics receives only points, links, pins and time.
    request = {key: experiment[key] for key in (
        'nodeCount', 'caseCount', 'links', 'pinned', 'inputPhases', 'dt')}
    request['ticks'] = selected_ticks
    result = subprocess.run([NODE, '-e', CPU_SCRIPT], input=json.dumps(request),
                            cwd=PROJECT, capture_output=True, text=True, timeout=30, check=False)
    if result.returncode:
        raise AssertionError(result.stderr[-4000:])
    if len(result.stdout.encode('utf-8')) > 1024 * 1024:
        raise AssertionError('Phase CPU result exceeded bounded output')
    observed = json.loads(result.stdout)
    positions = decode_position_bytes(observed.pop('positions'), experiment['nodeCount'] * experiment['caseCount'] * 3)
    readout = decode_positions(positions, node_count=experiment['nodeCount'],
        case_count=experiment['caseCount'], output_indices=experiment['outputIndices'],
        reference_index=experiment['referenceIndex'])
    return {**observed, 'positions': positions, 'readout': readout}


def summarize_case(experiment, observed):
    values = observed['readout']['values']
    # This is the independent after-readout oracle. No expected result was
    # supplied to the phase updater or coordinate projection.
    wrong = sum(value is not None and value != first + second
                for value, (first, second) in zip(values, experiment['caseInputs']))
    undecided = sum(value is None for value in values)
    example = next((values[index] for index, pair in enumerate(experiment['caseInputs'])
                    if pair == [7, 5]), None)
    return {'nodeCount': experiment['nodeCount'], 'caseCount': experiment['caseCount'],
            'materializedNodes': experiment['nodeCount'] * experiment['caseCount'],
            'ticks': observed['ticks'], 'dt': observed['dt'], 'offset': experiment['offset'],
            'wrongSettledResults': wrong, 'unsettledCases': undecided,
            'unsettledNodes': observed['readout']['unsettledNodes'],
            'minMargin': observed['readout']['minMargin'], 'example7plus5': example,
            'integrateMs': observed['integrateMs'], 'stateBytes': observed['stateBytes'],
            'snapshotBytes': observed['snapshotBytes']}


def run_cpu_check():
    """Optional bounded exhaustive proof; returns curated metadata only."""
    rows = []
    for offset in (0., .37):
        model = build_experiment(offset=offset)
        observed = run_cpu_relaxation(model)
        summary = summarize_case(model, observed)
        assert summary['wrongSettledResults'] == 0 and summary['unsettledCases'] == 0, summary
        assert summary['example7plus5'] == 12, summary
        rows.append(summary)
    model = build_experiment(disconnected=True)
    disconnected = summarize_case(model, run_cpu_relaxation(model))
    assert disconnected['unsettledCases'] == model['caseCount'], disconnected
    return {'status': 'PASS', 'rule': 'repulsive three-neighbour sine phase relaxation',
            'connected': rows, 'disconnected': disconnected,
            'productChanged': False, 'retainedArtifactsBytes': 0,
            'scope': 'Fixed topology and tick budget. Geometry-only readout; CPU addition is an after-readout oracle. No physical particle, reversibility, energy or speedup claim.'}


@unittest.skipUnless(NODE, 'Installed Node required for actual phase-rule checks')
class RelationPhaseDynamicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = build_experiment()
        cls.observed = run_cpu_relaxation(cls.model)

    def test_all_four_bit_inputs_compute_through_motion_and_geometry(self):
        summary = summarize_case(self.model, self.observed)
        self.assertEqual(summary['caseCount'], 256)
        self.assertEqual(summary['nodeCount'], 45)
        self.assertEqual(summary['wrongSettledResults'], 0)
        self.assertEqual(summary['unsettledCases'], 0)
        self.assertEqual(summary['example7plus5'], 12)
        self.assertGreater(summary['minMargin'], .999)

    def test_global_phase_rotation_preserves_relative_results(self):
        rotated = build_experiment(offset=.37)
        result = run_cpu_relaxation(rotated)
        self.assertEqual(result['readout']['values'], self.observed['readout']['values'])
        self.assertGreater(result['readout']['minMargin'], .999)

    def test_supported_smaller_topologies_preserve_carry(self):
        for width in (1, 2, 3):
            with self.subTest(width=width):
                model = build_experiment(width=width)
                summary = summarize_case(model, run_cpu_relaxation(model))
                self.assertEqual(summary['wrongSettledResults'], 0)
                self.assertEqual(summary['unsettledCases'], 0)
                self.assertEqual(summary['caseCount'], 1 << (width * 2))

    def test_disconnecting_relations_does_not_compute_an_answer(self):
        model = build_experiment(disconnected=True)
        result = run_cpu_relaxation(model)
        self.assertEqual(result['readout']['values'], [None] * 256)
        self.assertEqual(result['readout']['unsettledNodes'], 256 * 5)

    def test_early_observation_remains_unsettled(self):
        early = run_cpu_relaxation(self.model, ticks=256)
        self.assertGreater(sum(value is None for value in early['readout']['values']), 0)

    def test_readout_depends_on_observed_relative_geometry(self):
        points = list(self.observed['positions'])
        node = self.model['outputIndices'][0]
        # Reverse one observed output radial vector. No input/oracle/phase label
        # enters the readout, so its decoded low bit must change accordingly.
        points[node * 3] *= -1
        points[node * 3 + 1] *= -1
        decoded = decode_positions(points, node_count=45, case_count=256,
                                   output_indices=self.model['outputIndices'])
        self.assertEqual(decoded['values'][0], self.observed['readout']['values'][0] ^ 1)

    def test_topology_is_fixed_and_builder_bounds_are_explicit(self):
        other = build_experiment(seed=5, offset=.37)
        for field in ('nodeCount', 'caseCount', 'links', 'pinned', 'outputIndices'):
            self.assertEqual(other[field], self.model[field])
        self.assertNotEqual(other['inputPhases'], self.model['inputPhases'])
        # Only input pins encode operands. Every non-pinned point begins at
        # the same node/seed-dependent phase in every operand case.
        n = self.model['nodeCount']
        for node, pin in enumerate(self.model['pinned']):
            if not pin:
                self.assertEqual(len({self.model['inputPhases'][case*n+node]
                                      for case in range(self.model['caseCount'])}), 1)
        for kwargs in ({'width': 0}, {'width': 5}, {'width': True},
                       {'seed': -1}, {'seed': 2**32}, {'offset': float('nan')},
                       {'offset': -1}, {'offset': math.tau + 1}, {'disconnected': 1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                build_experiment(**kwargs)
        for ticks in (0, 4097, True):
            with self.assertRaises(ValueError):
                run_cpu_relaxation(self.model, ticks=ticks)


if __name__ == '__main__':
    unittest.main()
