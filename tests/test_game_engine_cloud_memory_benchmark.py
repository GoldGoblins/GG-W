"""Bounded reproducible 32-pattern dense/factor/geometric CPU comparison.

Installed Node executes production modules and an independent dense baseline.
All vectors and outputs remain in RAM; only compact aggregates are returned.
The caller may retain those aggregates in the existing research ledger. No
browser or GPU performance claim is made by this lane.
"""
from __future__ import annotations

import json
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=PROJECT/'tests/fixtures/cloud_memory_benchmark.js'


def run_memory_benchmark(mode='correctness'):
    if mode not in ('correctness','timing','known-attractor','scaling-correctness','scaling'):
        raise ValueError('BENCHMARK_MODE_INVALID')
    if not NODE:
        raise RuntimeError('Installed Node required')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        completed=subprocess.run([NODE,'--expose-gc',str(HARNESS),'--mode='+mode],cwd=PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=150,check=False)
        if completed.returncode:
            raise AssertionError(completed.stderr[-6000:])
        if len(completed.stdout.encode('utf-8'))>1024*1024:
            raise AssertionError('BENCHMARK_SUMMARY_TOO_LARGE')
        result=json.loads(completed.stdout)
        check=scratch.check_budget()
    result['scratchCleaned']=not scratch.path.exists()
    result['scratchBytesReclaimed']=check['artifact_bytes']
    return result


def write_scaling_report(destination=None):
    """Explicit measured scaling record; invoke only in a quiet CPU window."""
    destination=Path(destination) if destination else PROJECT/'knowledge/research/geometric-scaling-existing-2026-12-04.json'
    measured=run_memory_benchmark('scaling')
    sources=[HARNESS,Path(__file__),*[PROJECT/'qml/components/engine'/name for name in (
        'RelationCloudNeural.js','RelationCloudNeuralView.js','RelationCloudGeometry.js','RelationCloudMath.js')]]
    report={'schema':'gg.cloud-memory-existing-scaling.v1','date':'2026-12-04',
        'purpose':'Test whether warmed existing factor/geometric overhead disappears across current supported pattern lengths, without enlarging application limits.',
        'command':'.\\.venv-windows\\Scripts\\python.exe -B -c "from tests.test_game_engine_cloud_memory_benchmark import write_scaling_report; print(write_scaling_report())"',
        'measurements':measured,
        'sourceVersion':{str(path.resolve().relative_to(PROJECT)).replace('\\','/'):hashlib.sha256(path.read_bytes()).hexdigest() for path in sources},
        'retention':'Only compact aggregates and reusable source remain. Vectors/results were RAM-only and owned scratch was cleaned.'}
    encoded=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    if len(encoded.encode('utf-8'))>65536:raise AssertionError('CURATED_SCALING_REPORT_TOO_LARGE')
    destination.write_text(encoded,encoding='utf-8')
    return {'status':'PASS','path':str(destination),'bytes':destination.stat().st_size,
        'rows':[{'neurons':r['neurons'],'denseMs':r['timings']['dense']['medianMs'],'factorMs':r['timings']['factor']['medianMs'],
            'geometryMs':r['timings']['geometry']['medianMs'],'geometryOnlyMs':r['timings']['geometryOnly']['medianMs'],
            'geometryToFactorRatio':r['geometryToFactorRatio'],'quality':r['quality']} for r in measured['rows']],
        'scratchCleaned':measured['scratchCleaned'],'scratchBytesReclaimed':measured['scratchBytesReclaimed']}


def write_memory_report(destination=None):
    """Explicit compact research record, with no vectors or stdout dumps."""
    destination=Path(destination) if destination else PROJECT/'knowledge/research/geometric-memory-recall-32-2026-12-04.json'
    correctness=run_memory_benchmark('correctness')
    timing=run_memory_benchmark('timing')
    sources=[HARNESS,Path(__file__),*[PROJECT/'qml/components/engine'/name for name in (
        'RelationCloudNeural.js','RelationCloudNeuralView.js','RelationCloudGeometry.js','RelationCloudMath.js')]]
    report={'schema':'gg.cloud-memory-comparison.v1','date':'2026-12-04',
        'purpose':'Compare exact 32-pattern recall, independent dense storage and ordinary factors with an extra moving-coordinate representation.',
        'command':'.\\.venv-windows\\Scripts\\python.exe -B -c "from tests.test_game_engine_cloud_memory_benchmark import write_memory_report; print(write_memory_report())"',
        'correctness':correctness,'timing':timing,'knownWrongAttractor':run_memory_benchmark('known-attractor'),
        'sourceVersionKind':'SHA-256 of exact installed source bytes; this workspace has no git checkout.',
        'sourceVersion':{str(path.resolve().relative_to(PROJECT)).replace('\\','/'):hashlib.sha256(path.read_bytes()).hexdigest() for path in sources},
        'retention':'Only this compact summary and reusable test source remain. All stimuli, vectors and individual output states were held in RAM; owned scratch was cleaned.',
        'limitations':['Correctness cases are seeded finite trials, not a guarantee for every corruption seed.',
            'Other independently tested seeds can produce wrong attractors at ten percent corruption; report such probes separately.',
            'The same Hebbian learned matrix is evaluated in all paths. Factorized storage/work gains are not evidence of an advantage from 3D geometry.',
            'Geometry encodes/reads learned factors and per-query states. Renderer/GPU costs are measured by the separate browser/runtime probe.',
            'Process memory snapshots are not model-specific peak RAM. Exact typed-array counts omit JavaScript objects and allocator/runtime overhead.',
            'A conventional symmetry-packed matrix could halve the materialized Int8 weight storage; that alternative is listed but not implemented/timed.']}
    encoded=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    if len(encoded.encode('utf-8'))>65536:
        encoded=json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n'
    if len(encoded.encode('utf-8'))>65536:
        raise AssertionError('CURATED_MEMORY_REPORT_TOO_LARGE')
    destination.write_text(encoded,encoding='utf-8')
    return {'status':'PASS','path':str(destination),'bytes':destination.stat().st_size,
            'inputs':correctness['totalInputs'],'algorithmMismatches':correctness['algorithmMismatches'],
            'geometryRejected':correctness['geometryRejected'],'denseMs':timing['dense']['medianMs'],
            'factorMs':timing['factor']['medianMs'],'geometryMs':timing['geometry']['medianMs']}


@unittest.skipUnless(NODE,'Installed Node required')
class CloudMemoryBenchmarkTests(unittest.TestCase):
    def run_js(self,source):
        script="import assert from 'node:assert/strict'; import * as B from './tests/fixtures/cloud_memory_benchmark.js';\n"+source
        completed=subprocess.run([NODE,'--input-type=module','-e',script],cwd=PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=30,check=False)
        self.assertEqual(completed.returncode,0,completed.stderr[-6000:])

    def test_literal_independent_dense_weights_and_tied_zero_field(self):
        self.run_js("""
const patterns=[Uint8Array.from([180,180,0,0]),Uint8Array.from([180,0,180,0])];
const w=B.denseTrain(patterns);
assert.deepEqual(Array.from(w),[0,0,0,-2,0,0,-2,0,0,-2,0,0,-2,0,0,0]);
const r=B.denseRecall(w,Uint8Array.from([180,180,0,0]),{sweeps:1,threshold:0});
assert.deepEqual(Array.from(r.states),Array.from(patterns[0]));assert.equal(r.changes,0);
const zero=B.denseRecall(new Int8Array(16),patterns[0],{sweeps:2});
assert.deepEqual(Array.from(zero.states),[90,90,90,90]);
assert.equal(B.denseEnergyTwice(w,patterns[0]),-8);
""")

    def test_32_primary_patterns_are_distinct_and_orthogonal(self):
        self.run_js("""
for(const kind of ['binary-orthogonal','ternary-common-zero-orthogonal']){
 const p=B.makePatterns(kind);assert.equal(p.length,32);assert.equal(p[0].length,512);
 for(let i=0;i<32;i++)for(let j=0;j<32;j++){
  let dot=0;for(let k=0;k<512;k++)dot+=(p[i][k]/90-1)*(p[j][k]/90-1);
  assert.equal(dot,i===j?(kind.startsWith('binary')?512:384):0);
 }
}
""")

    def test_corruption_and_erasure_are_seeded_and_counted_without_target_lookup(self):
        self.run_js("""
const p=B.makePatterns('ternary-common-zero-orthogonal')[7];
const a=B.corrupt(p,{fraction:.1,seed:19}),b=B.corrupt(p,{fraction:.1,seed:19});
assert.deepEqual(a,b);assert.equal(a.selectedPositions,51);assert.equal(a.changedPositions,51);
const e=B.corrupt(p,{kind:'erase',fraction:.5,seed:17});assert.equal(e.selectedPositions,256);
assert.ok(e.changedPositions>0&&e.changedPositions<=256);assert.ok(e.input.every(x=>x===0||x===90||x===180));
assert.equal(p.filter(x=>x===90).length,128);
""")

    def test_known_ten_percent_wrong_attractor_is_preserved_in_all_three_paths(self):
        self.run_js("""
const probe=B.probeKnownWrongAttractor();
assert.equal(probe.exact,31);assert.equal(probe.failures.length,1);
assert.equal(probe.failures[0].incorrectSymbols,12);assert.equal(probe.algorithmMismatches,0);
""")

    def test_scaling_families_are_orthogonal_at_every_supported_size(self):
        self.run_js("""
for(const neurons of [128,256,512,1024,2048]){
 const p=B.makePatterns('ternary-common-zero-orthogonal',{neurons,patterns:32,seed:20261204});
 for(let i=0;i<32;i++)for(let j=i;j<32;j++){
  let dot=0;for(let k=0;k<neurons;k++)dot+=(p[i][k]/90-1)*(p[j][k]/90-1);
  assert.equal(dot,i===j?neurons*.75:0);
 }
}
""")

    def test_scaling_correctness_and_explicit_current_limit_without_timing(self):
        self.run_js("""
const result=B.runScaling({sizes:[128,256],inputCount:2,measure:false});
assert.equal(result.status,'PASS');assert.equal(result.rows.length,2);
assert.equal(result.configuration.currentApplicationMaximumNeurons,2048);
assert.equal(result.descriptiveFits,null);assert.ok(result.enumeratedHarnessResidentBytes<128*1024*1024);
for(const row of result.rows){
 assert.equal(row.patterns,32);assert.equal(row.sweeps,8);assert.equal(row.quality.algorithmMismatches,0);
 assert.equal(row.quality.geometricFactorCodesDecoded,row.neurons*32);
 assert.equal(row.resident.factorModelAndStateBytes,row.neurons*33);
 assert.equal(row.resident.denseInt8WeightsAndStateBytes,row.neurons*row.neurons+row.neurons);
 assert.equal(row.timings,undefined);
}
for(const sizes of [[4096],[64],[128,128],[]])assert.throws(()=>B.runScaling({sizes,measure:false}),/SCALING|assert|Assertion|false|true/i);
""")


if __name__=='__main__':
    unittest.main()
