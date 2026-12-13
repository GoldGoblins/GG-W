"""Bounded real CPU benchmark checks; no timing-speed assertion or GPU needed.

Actual ES modules run through installed Node. Fixtures remain in RAM, with no
browser profiles, dependency installations or retained benchmark stdout dumps.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT = Path(__file__).resolve().parents[1]
MODULE = PROJECT / 'qml/components/engine/RelationCloudBench.js'
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Installed Node required for actual cloud benchmark module checks')
class RelationCloudBenchmarkTests(unittest.TestCase):
    def run_js(self, body):
        script = """
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const root=process.argv[1];
const moduleURL=source=>'data:text/javascript;base64,'+Buffer.from(source).toString('base64');
const mathURL=moduleURL(readFileSync(root+'/RelationCloudMath.js','utf8'));
const dataSource=readFileSync(root+'/RelationCloudData.js','utf8').replaceAll("'./RelationCloudMath.js'",JSON.stringify(mathURL));
const dataURL=moduleURL(dataSource);
const benchSource=readFileSync(root+'/RelationCloudBench.js','utf8')
 .replaceAll("'./RelationCloudMath.js'",JSON.stringify(mathURL))
 .replaceAll("'./RelationCloudData.js'",JSON.stringify(dataURL));
const B=await import(moduleURL(benchSource));
""" + body
        result = subprocess.run(
            [NODE, '--input-type=module', '-e', script, str(MODULE.parent)],
            cwd=PROJECT, capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-5000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_matched_actual_operation_and_geometry_readback_all_widths(self):
        result = self.run_js("""
const rows=[];
for(const phaseBits of [2,6,12]) {
 const r=await B.benchmark({clouds:3,pointsPerCloud:32,phaseBits,iterations:3,trials:3,yieldControl:()=>Promise.resolve()});
 assert.equal(r.status,'PASS');assert.equal(r.completedTrials,3);
 assert.equal(r.pointUpdatesPerTrial,2*32*3);
 assert.equal(r.config.activeClouds,2);
 assert.equal(r.cloud.samples.length,3);assert.equal(r.packed.samples.length,3);
 for(const name of ['intermediateCloudMismatches','intermediatePackedMismatches',
   'finalCloudMismatches','finalPackedMismatches','geometryBitErrors','geometryInvalid'])
   assert.equal(r.correctness[name],0,name);
 assert.equal(r.correctness.unchangedSource,true);
 assert.equal(r.correctness.geometryCheckedBits,96*(phaseBits+2));
 assert.equal(r.storageBytes.modelTypedArrays,96*19+3*56);
 assert.equal(r.storageBytes.packedUint16,96*2);
 assert.equal(r.storageBytes.packedBitPayload,Math.ceil(96*(phaseBits+2)/8));
 for(const name of ['cloud','packed']) {
   assert.ok(r[name].median>=r[name].min && r[name].median<=r[name].max);
   assert.ok(r[name].min>=0 && Number.isFinite(r[name].max));
 }
 if(!r.ratioResolved)assert.equal(r.cloudToPackedTimeRatio,null);
 assert.match(r.scopes.processor,/CPU/);assert.match(r.scopes.compute,/Excludes/);
 assert.match(r.scopes.baseline,/no geometric cache/);
 rows.push({phaseBits,pointUpdatesPerTrial:r.pointUpdatesPerTrial,
   cloudMismatches:r.correctness.finalCloudMismatches,
   packedMismatches:r.correctness.finalPackedMismatches});
}
console.log(JSON.stringify(rows));
""")
        self.assertEqual([row['phaseBits'] for row in result], [2, 6, 12])

    def test_bounds_rejected_before_yield_or_allocation_work(self):
        self.run_js("""
for(const options of [{clouds:1},{clouds:17},{clouds:16,pointsPerCloud:1024},
 {pointsPerCloud:7},{pointsPerCloud:2049},{phaseBits:1},{phaseBits:13},
 {iterations:0},{iterations:129},{iterations:1.5},{trials:2},{trials:8}]) {
 let called=false;
 await assert.rejects(B.benchmark({...options,yieldControl:()=>{called=true;return Promise.resolve();}}),RangeError);
 assert.equal(called,false);
}
await assert.rejects(B.benchmark({signal:{}}),TypeError);
await assert.rejects(B.benchmark({yieldControl:true}),TypeError);
assert.equal(B.config().plannedPointUpdates,2*2*256*32*6);
""")

    def test_cancellation_before_and_between_batches_without_extra_work(self):
        self.run_js("""
const pre=new AbortController();pre.abort();let calls=0;
const before=await B.benchmark({signal:pre.signal,yieldControl:()=>{calls++;return Promise.resolve();}});
assert.equal(before.status,'CANCELLED');assert.equal(before.completedTrials,0);assert.equal(calls,0);
const during=new AbortController();calls=0;
const stopped=await B.benchmark({pointsPerCloud:32,iterations:17,trials:3,signal:during.signal,
 yieldControl:()=>{calls++;if(calls===2)during.abort();return Promise.resolve();}});
assert.equal(stopped.status,'CANCELLED');assert.equal(stopped.completedTrials,0);assert.equal(calls,2);
await new Promise(r=>setTimeout(r,15));assert.equal(calls,2,'work continued after cancellation');
""")

    def test_order_and_yields_do_not_change_operation_count_or_outputs(self):
        self.run_js("""
let yields=0;
const r=await B.benchmark({clouds:2,pointsPerCloud:8,phaseBits:4,iterations:9,trials:4,
 yieldControl:()=>{yields++;return Promise.resolve();}});
assert.equal(r.status,'PASS');assert.equal(r.completedTrials,4);
assert.equal(yields,2*2*(4+1)); // 2 algorithms, 2 batches, warm-up + trials
assert.equal(r.pointUpdatesPerTrial,144);
assert.equal(r.config.plannedPointUpdates,2*144*5);
assert.equal(r.correctness.finalCloudMismatches,0);
assert.equal(r.correctness.finalPackedMismatches,0);
""")


if __name__ == '__main__':
    unittest.main()
