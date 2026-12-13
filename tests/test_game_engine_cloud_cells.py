"""Sparse volumetric-center write/read checks with independent geometry oracles.

Installed Node runs real browser modules in RAM. No scratch, browser profile,
dependency download or coordinate dump is retained.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Installed Node required for actual volume-cell module checks')
class RelationCloudCellTests(unittest.TestCase):
    def run_js(self,body):
        script="""
import assert from 'node:assert/strict';
import * as C from './qml/components/engine/RelationCloudCells.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
const identity=clouds=>({centers:new Float32Array(clouds*3),
 frames:Float32Array.from(Array.from({length:clouds},()=>[1,0,0,0,1,0,0,0,1]).flat())});
"""+body
        result=subprocess.run([NODE,'--input-type=module','-e',script],cwd=PROJECT,
            capture_output=True,text=True,timeout=30,check=False)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_literal_observations_decode_three_axes_and_known_logical_rotation(self):
        self.run_js("""
const expected=[[4,0,0],[0,4,0],[0,0,4],[-3,2,1],[1,-3,-2],[2,1,-1],[-1,-1,-1],[0,0,0]];
const r=8,positions=new Float32Array(24),references=Float32Array.from([2,-3,4,3.3,-3,4,2,-3,5.3]);
// step90, one degree per logical step: even points rotate +90, odd -90.
for(let i=0;i<8;i++){
 const [x,y,z]=expected[i].map(v=>v/r),sign=i%2?-1:1;
 positions.set([2-sign*y,-3+sign*x,4+z],i*3);
}
const observation={clouds:1,pointsPerCloud:8,stepIndex:90,positions,references};
const decoded=C.decodeCellObservation(observation,{stepsPerRadius:r,angleStepDegrees:1});
assert.deepEqual(Array.from(decoded.coordinates),expected.flat());assert.ok(decoded.valid.every(Boolean));
for(let i=0;i<8;i++)assert.equal(decoded.addresses[i],C.cellAddress(r,...expected[i]));
// No retained truth labels or model may enter the decoder.
const guarded=new Proxy(observation,{get(o,k){if(['phaseSymbols','rateSymbols','coordinates','sample','model'].includes(k))throw Error('truth accessed');return o[k];}});
assert.ok(C.decodeCellObservation(guarded,{stepsPerRadius:r}).valid.every(Boolean));
""")

    def test_forward_writer_matches_literal_quarter_turn_and_releases_no_alias(self):
        self.run_js("""
const s=C.createCellSample({clouds:1,pointsPerCloud:8,stepsPerRadius:10,seed:9});
s.coordinates.set([5,0,0,5,0,0],0);
const pose=identity(1),before=Array.from(s.coordinates);
const a=C.buildCellObservation(s,pose,90,{angleStepDegrees:1});
assert.ok(Math.abs(a.positions[0])<1e-6);assert.ok(Math.abs(a.positions[1]-.5)<1e-6);
assert.ok(Math.abs(a.positions[3])<1e-6);assert.ok(Math.abs(a.positions[4]+.5)<1e-6);
assert.equal(a.stepIndex,90);assert.equal(a.time,0);
const decoded=C.decodeCellObservation(a,{stepsPerRadius:10});
assert.deepEqual(Array.from(decoded.coordinates),before);
a.positions.fill(0);decoded.coordinates.fill(0);pose.centers.fill(7);
assert.deepEqual(Array.from(s.coordinates),before);
""")

    def test_independent_moving_xyz_poses_preserve_center_codewords(self):
        self.run_js("""
const m=M.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'});
for(const r of [1,30,360,720]){
 const s=C.createCellSample({clouds:9,pointsPerCloud:256,stepsPerRadius:r,seed:41});
 for(const [time,index,angleStepDegrees] of [[0,0,1],[17.25,1337,-17],[3599.5,1e9,359]]){
  const pose=M.posesAt(m,time),obs=C.buildCellObservation(s,pose,index,{angleStepDegrees});
  const decoded=C.decodeCellObservation(obs,{stepsPerRadius:r,angleStepDegrees});
  assert.ok(decoded.valid.every(Boolean),`R${r}/index${index}`);
  assert.deepEqual(Array.from(decoded.coordinates),Array.from(s.coordinates));
 }
}
""")

    def test_lattice_counts_sparse_memory_and_deterministic_rejection(self):
        self.run_js("""
const s=C.createCellSample({clouds:4,pointsPerCloud:2048,stepsPerRadius:720,seed:42});
assert.equal(s.count,8192);assert.equal(s.coordinates.byteLength,8192*3*2);
assert.equal(Object.values(s).filter(ArrayBuffer.isView).reduce((n,a)=>n+a.byteLength,0),49152);
assert.deepEqual(s,C.createCellSample({clouds:4,pointsPerCloud:2048,stepsPerRadius:720,seed:42}));
const d=C.cellCountEstimate(360);
assert.ok(Math.abs(d.estimatedSphereCells-195432195.7945)<.001);
assert.equal(d.cubeAddressCount,721**3);assert.equal(d.addressBits,29);assert.equal(d.cellSide,1/360);
assert.ok(C.cellCountEstimate(720).cubeAddressCount<2**32-1);
for(let i=0;i<s.count;i++){const q=Array.from(s.coordinates.subarray(i*3,i*3+3));assert.ok(q.reduce((n,x)=>n+x*x,0)<=720**2);assert.ok(C.cellAddress(720,...q)<2**32-1);}
assert.notEqual(C.cellAddress(10,0,0,0),C.cellAddress(10,1,0,0));
""")

    def test_outside_degenerate_and_exact_face_observations_fail_closed(self):
        self.run_js("""
const s=C.createCellSample({clouds:1,pointsPerCloud:8,stepsPerRadius:10});
const a=C.buildCellObservation(s,identity(1),0);
a.positions.set([1.2,0,0],0);a.positions.set([NaN,0,0],3);a.positions.set([.05,0,0],6);
const d=C.decodeCellObservation(a,{stepsPerRadius:10});
assert.equal(d.valid[0],0);assert.equal(d.valid[1],0);
// Float32 .05 is not an exact real .05; choose binary-exact face atR8.
const b=C.buildCellObservation(s,identity(1),0);b.positions.set([.0625,0,0],0);
const face=C.decodeCellObservation(b,{stepsPerRadius:8});
assert.equal(face.valid[0],0);assert.equal(face.ambiguous[0],1);assert.equal(face.faceMargins[0],0);
a.references.fill(0);assert.ok(C.decodeCellObservation(a,{stepsPerRadius:10}).valid.every(x=>x===0));
""")

    def test_invalid_inputs_rejected_before_bounded_work(self):
        self.run_js("""
for(const opt of [{clouds:0},{clouds:17},{pointsPerCloud:7},{clouds:16,pointsPerCloud:2048},
 {stepsPerRadius:0},{stepsPerRadius:721},{stepsPerRadius:1.5},{seed:-1}])assert.throws(()=>C.createCellSample(opt),RangeError);
const s=C.createCellSample({clouds:1,pointsPerCloud:8}),pose=identity(1);
for(const index of [-1,1.5,1e9+1,NaN])assert.throws(()=>C.buildCellObservation(s,pose,index),RangeError);
for(const angleStepDegrees of [-360,360,.5,Infinity])assert.throws(()=>C.buildCellObservation(s,pose,0,{angleStepDegrees}),RangeError);
const bad=identity(1);bad.frames[0]=2;assert.throws(()=>C.buildCellObservation(s,bad,0),RangeError);
const left=identity(1);left.frames[8]=-1;assert.throws(()=>C.buildCellObservation(s,left,0),RangeError);
assert.throws(()=>C.cellAddress(10,10,10,0),RangeError);
assert.throws(()=>C.cellAddress(10,.5,0,0),RangeError);
s.coordinates.set([360,360,360]);assert.throws(()=>C.buildCellObservation(s,pose,0),RangeError);
""")

    def test_modular_step_lookup_is_exact_without_claiming_skipped_work(self):
        self.run_js("""
const s=C.createCellSample({clouds:1,pointsPerCloud:64,stepsPerRadius:360,seed:83});
for(const a of [-359,-90,0,1,90,359])for(const index of [0,1,359,360,1e9]){
 const big=C.buildCellObservation(s,identity(1),index,{angleStepDegrees:a});
 const reduced=C.buildCellObservation(s,identity(1),index%360,{angleStepDegrees:a});
 assert.deepEqual(big.positions,reduced.positions);
 assert.ok(C.decodeCellObservation(big,{stepsPerRadius:360,angleStepDegrees:a}).valid.every(Boolean));
}
""")

    def test_center_calibration_reports_actual_noise_errors_and_memory(self):
        result=self.run_js("""
const outputs=[];
for(const r of [30,360,720]){
 const s=C.createCellSample({clouds:9,pointsPerCloud:256,stepsPerRadius:r,seed:20261203});
 const pose=M.posesAt(M.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),17.25);
 const clean=C.measureCellReadout(s,pose,{stepIndex:1337,angleStepDegrees:17,noise:0});
 assert.equal(clean.wrongCells,0);assert.equal(clean.baselineErrors,0);assert.equal(clean.status,'PASS');
 assert.equal(clean.bytes.sampleCoordinates,2304*6);assert.equal(clean.bytes.snapshot,2304*12+9*36);
 const noisy=C.measureCellReadout(s,pose,{stepIndex:1337,angleStepDegrees:17,noise:.001,seed:73});
 assert.deepEqual(noisy,C.measureCellReadout(s,pose,{stepIndex:1337,angleStepDegrees:17,noise:.001,seed:73}));
 assert.equal(noisy.correctCells+noisy.wrongCells,2304);assert.ok(noisy.invalidCells<=noisy.wrongCells);
 outputs.push({r,wrongCells:noisy.wrongCells,bitErrors:noisy.bitErrors});
}
assert.ok(outputs[2].wrongCells>outputs[0].wrongCells);assert.ok(outputs[2].wrongCells>0);
console.log(JSON.stringify(outputs));
""")
        self.assertEqual([x['r'] for x in result],[30,360,720])


if __name__=='__main__':
    unittest.main()
