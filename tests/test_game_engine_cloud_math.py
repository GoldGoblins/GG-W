"""Independent coordinate oracles for the bounded local relational cloud codebook.

Node runs the actual browser ES-module without a renderer or dependency install.
Fixtures stay in RAM; no test profiles, caches or scratch files are retained.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest


PROJECT = Path(__file__).resolve().parents[1]
MODULE = PROJECT / "qml/components/engine/RelationCloudMath.js"
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Installed Node required for actual cloud ES-module checks")
class RelationCloudMathTests(unittest.TestCase):
    def run_js(self, body):
        script = """
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const source=readFileSync(process.argv[1], 'utf8');
const C=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
""" + body
        result = subprocess.run(
            [NODE, "--input-type=module", "-e", script, str(MODULE)],
            cwd=PROJECT, capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-5000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_literal_coordinates_decode_known_phase_and_rate_without_model(self):
        self.run_js("""
// Hand-built observations independent of createModel/positionsAt. The cloud
// carrier advances, all point planes have a known nonzero height, and the
// relative phases/rates are literal truth values used only for the assertion.
const phases=[0,1,2,3,7,9,13,15], rates=[0,1,2,3,3,2,1,0];
function snapshot(t) {
  const carrier=0.4+0.7*t, origin=[3,-2,0.5];
  const positions=new Float32Array(24), references=new Float32Array(9);
  references.set(origin);
  references.set([origin[0]+Math.cos(carrier),origin[1]+Math.sin(carrier),origin[2]],3);
  references.set([origin[0],origin[1],origin[2]+1],6);
  for(let i=0;i<8;i++) {
    const theta=carrier+phases[i]*2*Math.PI/16+[-1.5,-.5,.5,1.5][rates[i]]*t;
    positions.set([origin[0]+.7*Math.cos(theta),origin[1]+.7*Math.sin(theta),origin[2]+.3],i*3);
  }
  return {positions,references,time:t,clouds:1,pointsPerCloud:8,phaseBits:4};
}
const actual=C.decodeSnapshots(snapshot(2),snapshot(2.25));
assert.deepEqual(Array.from(actual.phaseSymbols),phases);
assert.deepEqual(Array.from(actual.rateSymbols),rates);
assert.ok(actual.valid.every(x=>x===1));
""")

    def test_all_supported_phase_widths_exact_float32_readback_and_edits(self):
        self.run_js("""
for(let bits=2;bits<=12;bits++) {
  const m=C.createModel({clouds:4,pointsPerCloud:96,phaseBits:bits,seed:729});
  C.editSymbol(m,0,2**bits-1,3);
  C.editSymbol(m,m.count-1,0,0);
  for(const time of [0,.9,59.7,3599.5]) {
    const r=C.measureReadback(m,{time,dt:.25});
    assert.equal(r.bitErrors,0,`phase width ${bits}, time ${time}`);
    assert.equal(r.correctSymbols,m.count);
    assert.equal(r.payloadBits,m.count*(bits+2));
  }
}
const m=C.createModel({clouds:1,pointsPerCloud:8,phaseBits:4});
const before=C.positionsAt(m,0), same=C.positionsAt(m,1,before);
assert.equal(before,same); assert.equal(same.time,1);
""")

    def test_common_rigid_pose_preserves_decoding_even_when_pose_changes(self):
        self.run_js("""
const m=C.createModel({clouds:8,pointsPerCloud:128,phaseBits:12,seed:18});
const angle=.71;
const rot=[Math.cos(angle),Math.sin(angle),0,-Math.sin(angle),Math.cos(angle),0,0,0,1];
const first=C.transformSnapshot(C.positionsAt(m,12),{rotation:rot,translation:[11,-7,4]});
const second=C.transformSnapshot(C.positionsAt(m,12.25),{
  rotation:[1,0,0,0,0,1,0,-1,0],translation:[-4,9,-2]});
const r=C.decodeSnapshots(first,second);
assert.deepEqual(Array.from(r.phaseSymbols),Array.from(m.phaseSymbols));
assert.deepEqual(Array.from(r.rateSymbols),Array.from(m.rateSymbols));
assert.ok(r.valid.every(Boolean));
""")

    def test_cloud_phase_shift_is_bijective_and_byte_exactly_reversible(self):
        self.run_js("""
function typedBytes(model) {
  return Object.entries(model).filter(([,v])=>ArrayBuffer.isView(v)).map(([key,v])=>
    [key,Buffer.from(v.buffer,v.byteOffset,v.byteLength).toString('hex')]);
}
for(let phaseBits=2;phaseBits<=12;phaseBits++) {
  const m=C.createModel({clouds:3,pointsPerCloud:24,phaseBits,seed:49});
  const before=typedBytes(m), original=Array.from(m.phaseSymbols);
  for(const steps of [-4096,-4095,-1,0,1,4095,4096]) {
    assert.equal(C.shiftCloud(m,1,steps),m);
    const levels=2**phaseBits;
    for(let i=0;i<m.count;i++) {
      const expected=i>=24 && i<48 ? ((original[i]+steps)%levels+levels)%levels : original[i];
      assert.equal(m.phaseSymbols[i],expected);
    }
    assert.equal(C.measureReadback(m).bitErrors,0);
    C.shiftCloud(m,1,-steps);
    assert.deepEqual(typedBytes(m),before);
  }
}
const m=C.createModel({clouds:1,pointsPerCloud:8,phaseBits:2});
for(let i=0;i<8;i++) C.editSymbol(m,i,i%4,i%4);
C.shiftCloud(m,0,-1);
assert.deepEqual(Array.from(m.phaseSymbols),[3,0,1,2,3,0,1,2]);
assert.throws(()=>C.shiftCloud(m,1,1),RangeError);
assert.throws(()=>C.shiftCloud(m,0,4097),RangeError);
assert.throws(()=>C.shiftCloud(m,0,.5),RangeError);
""")

    def test_noise_reports_errors_and_density_reliability_tradeoff(self):
        result = self.run_js("""
const outputs=[];
for(const phaseBits of [2,6,12]) {
  const m=C.createModel({clouds:4,pointsPerCloud:256,phaseBits,seed:123});
  const r=C.measureReadback(m,{noise:.01,time:0,seed:97});
  assert.ok(r.bitErrorRate>=0 && r.bitErrorRate<1);
  assert.equal(r.correctBits+r.bitErrors,r.payloadBits);
  outputs.push({phaseBits,bitErrors:r.bitErrors,symbolErrors:r.symbolErrors,
    bitErrorRate:r.bitErrorRate,symbolAccuracy:r.symbolAccuracy});
}
assert.ok(outputs[2].symbolErrors>outputs[0].symbolErrors);
assert.ok(outputs[2].bitErrors>0);
const high=C.measureReadback(C.createModel(),{noise:.15});
assert.ok(high.bitErrors>0 && high.rateErrors>0);
console.log(JSON.stringify(outputs));
""")
        self.assertEqual([x["phaseBits"] for x in result], [2, 6, 12])

    def test_byte_accounting_includes_truth_and_references_not_derived_pairs(self):
        self.run_js("""
const m=C.createModel({clouds:4,pointsPerCloud:128,phaseBits:6});
const b=C.storageBytes(m);
assert.equal(b.payloadBits,512*8);
assert.equal(b.packedPayloadBytes,512);
assert.equal(b.stateBytes,512*16);
assert.equal(b.truthBytes,512*3);
assert.equal(b.referenceBytes,4*56);
assert.equal(b.typedArrayBytes,512*19+4*56);
assert.equal(b.totalBytes,b.typedArrayBytes);
assert.equal(b.snapshotBytes,512*12+4*36);
let actual=0;
for(const v of Object.values(m)) if(ArrayBuffer.isView(v)) actual+=v.byteLength;
assert.equal(b.typedArrayBytes,actual);
assert.ok(b.packedPayloadBytes<b.typedArrayBytes);
""")

    def test_volume_has_interior_points_and_centered_ninth_reference(self):
        self.run_js("""
const m=C.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'});
assert.equal(m.motion.centerCloud,8);
assert.deepEqual(Array.from(m.centers.subarray(24)),[0,0,0]);
for(let c=0;c<8;c++) {
  assert.equal(Math.abs(m.centers[c*3]),Math.fround(2.2));
  assert.equal(Math.abs(m.centers[c*3+1]),Math.fround(2.2));
  assert.equal(Math.abs(m.centers[c*3+2]),Math.fround(2.2));
}
for(let c=0;c<9;c++) {
  let inner=0,outer=0;
  for(let j=0;j<256;j++) {
    const i=c*256+j, r=Math.hypot(m.radii[i],m.heights[i]);
    assert.ok(r<1 && m.radii[i]>=.01);
    if(r<.5)inner++; if(r>.9)outer++;
  }
  assert.ok(inner>=25 && outer>=50,'interior and outer volume represented');
}
const legacy=C.createModel();
assert.equal(legacy.motion,undefined);
assert.throws(()=>C.createModel({layout:'unknown'}),RangeError);
assert.throws(()=>C.createModel({distribution:'unknown'}),RangeError);
""")

    def test_xyz_pose_orbit_invariants_and_known_axis_rotation(self):
        self.run_js("""
const m=C.createModel({clouds:9,pointsPerCloud:8,layout:'central'});
for(let c=0;c<9;c++)C.setMotion(m,c,{spin:[0,0,0],orbit:[0,0,0]});
// Literal right-handed quarter turn about Z maps (-a,-a,-a) to (a,-a,-a).
C.setMotion(m,0,{spin:[0,0,1],orbit:[0,0,1]});
m.frames.set([1,0,0,0,1,0,0,0,1],0);
const quarter=C.posesAt(m,Math.PI/2), a=m.centers[0];
assert.ok(Math.abs(quarter.centers[0]+a)<1e-6);
assert.ok(Math.abs(quarter.centers[1]-a)<1e-6);
assert.ok(Math.abs(quarter.frames[0])<1e-6);
assert.ok(Math.abs(quarter.frames[1]-1)<1e-6);
C.setMotion(m,0,{spin:[.13,.27,-.11],orbit:[0,0,0]});
const xyz=C.posesAt(m,1);
function independentlyRotate(v) {
  let [x,y,z]=v;
  [y,z]=[y*Math.cos(.13)-z*Math.sin(.13),y*Math.sin(.13)+z*Math.cos(.13)];
  [x,z]=[x*Math.cos(.27)+z*Math.sin(.27),-x*Math.sin(.27)+z*Math.cos(.27)];
  [x,y]=[x*Math.cos(-.11)-y*Math.sin(-.11),x*Math.sin(-.11)+y*Math.cos(-.11)];
  return [x,y,z];
}
for(let col=0;col<3;col++) {
  const expected=independentlyRotate([Number(col===0),Number(col===1),Number(col===2)]);
  for(let axis=0;axis<3;axis++)assert.ok(Math.abs(xyz.frames[col*3+axis]-expected[axis])<1e-7);
}
C.setMotion(m,2,{spin:[.31,-.27,.13],orbit:[-.21,.17,.23]});
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
for(const t of [0,.5,39.75,3600]) {
  const pose=C.posesAt(m,t);
  assert.deepEqual(Array.from(pose.centers.subarray(24)),[0,0,0]);
  for(let c=0;c<9;c++) {
    assert.ok(Math.abs(Math.hypot(...pose.centers.subarray(c*3,c*3+3))
      -Math.hypot(...m.centers.subarray(c*3,c*3+3)))<1e-6);
    const cols=[0,1,2].map(j=>Array.from(pose.frames.subarray(c*9+j*3,c*9+j*3+3)));
    for(let i=0;i<3;i++)for(let j=0;j<3;j++)assert.ok(Math.abs(dot(cols[i],cols[j])-(i===j?1:0))<3e-7);
    const [u,v,w]=cols, cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
    assert.ok(dot(cross,w)>.999999);
  }
}
""")

    def test_moving_volumes_decode_from_independent_observed_frames(self):
        self.run_js("""
for(const phaseBits of [6,12]) {
  const m=C.createModel({clouds:9,pointsPerCloud:256,phaseBits,layout:'central',distribution:'volume',seed:749});
  for(let c=0;c<8;c++)C.setMotion(m,c,{spin:[-.14+c*.031,.21-c*.017,.12],orbit:[.12,-.07+c*.013,.04]});
  for(const time of [0,17,3599.5]) {
    const a=C.positionsAt(m,time), b=C.positionsAt(m,time+.25);
    // The decoder receives coordinate snapshots, not the pose cache or model.
    const observation=s=>({positions:s.positions,references:s.references,time:s.time,
      clouds:s.clouds,pointsPerCloud:s.pointsPerCloud,phaseBits:s.phaseBits});
    const result=C.decodeSnapshots(observation(a),observation(b));
    assert.ok(result.valid.every(Boolean));
    assert.deepEqual(Array.from(result.phaseSymbols),Array.from(m.phaseSymbols));
    assert.deepEqual(Array.from(result.rateSymbols),Array.from(m.rateSymbols));
  }
}
""")

    def test_motion_changes_only_selected_cloud_and_relation_is_observed(self):
        self.run_js("""
const m=C.createModel({clouds:9,pointsPerCloud:8,layout:'central',distribution:'volume'});
for(let c=0;c<9;c++)C.setMotion(m,c,{spin:[0,0,0],orbit:[0,0,0]});
// Freeze the independent point motion to isolate a rigid cloud rotation.
m.rates.fill(0);m.carrierRates.fill(0);
const before=C.positionsAt(m,0);
C.setMotion(m,0,{spin:[.17,-.23,.14]});
const after=C.positionsAt(m,1);
const length=(s,a,b)=>C.observeRelation(s,a,b).distance;
assert.ok(Math.abs(length(before,0,8)-length(after,0,8))>.001);
assert.ok(Math.abs(length(before,0,1)-length(after,0,1))<2e-6,'rigid rotation preserves own distances');
assert.equal(length(before,8,16),length(after,8,16),'untouched pairs unchanged');
C.setMotion(m,0,{spin:[0,0,0]});
C.editSymbol(m,0,0,1);C.editSymbol(m,1,16,3);
assert.ok(Math.abs(length(C.positionsAt(m,0),0,1)-length(C.positionsAt(m,1),0,1))>.001,
  'independent point rates can change a relation inside a static cloud');
const literal={clouds:1,pointsPerCloud:2,positions:new Float32Array([1,2,3,4,6,3])};
assert.deepEqual(C.observeRelation(literal,0,1),{source:0,target:1,displacement:[3,4,0],distance:5});
assert.throws(()=>C.observeRelation(literal,0,2),RangeError);
literal.positions[0]=NaN;
assert.throws(()=>C.observeRelation(literal,0,1),RangeError);
""")

    def test_motion_validation_is_atomic_and_storage_counts_reused_pose(self):
        self.run_js("""
const m=C.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'});
const before=Array.from(m.motion.spin), orbit=Array.from(m.motion.orbit);
for(const request of [{spin:[.1,.2,.3],orbit:[0,NaN,0]},{spin:[0,3,0]},{orbit:[0,Infinity,0]},
  {spin:[0,0]},{spin:['0',0,0]}])assert.throws(()=>C.setMotion(m,0,request),RangeError);
assert.deepEqual(Array.from(m.motion.spin),before);assert.deepEqual(Array.from(m.motion.orbit),orbit);
assert.throws(()=>C.setMotion(m,8,{spin:[.1,.2,.3],orbit:[1,0,0]}),RangeError);
assert.deepEqual(Array.from(m.motion.spin),before);
assert.throws(()=>C.setMotion(C.createModel(),0,{spin:[0,0,0]}),RangeError);
const a=C.positionsAt(m), arrays=[a.positions,a.references,a.pose.centers,a.pose.frames];
assert.equal(C.positionsAt(m,1,a),a);
assert.deepEqual([a.positions,a.references,a.pose.centers,a.pose.frames],arrays);
const b=C.storageBytes(m);
let actual=0;
for(const value of Object.values(m))if(ArrayBuffer.isView(value))actual+=value.byteLength;
for(const value of Object.values(m.motion))if(ArrayBuffer.isView(value))actual+=value.byteLength;
assert.equal(b.typedArrayBytes,actual);assert.equal(b.motionBytes,9*6*4);
assert.equal(b.snapshotBytes,arrays.reduce((sum,value)=>sum+value.byteLength,0));
assert.equal(b.snapshotPoseBytes,9*12*4);
assert.throws(()=>C.posesAt(m,0,{centers:m.centers,frames:m.frames}),RangeError);
assert.throws(()=>C.posesAt(m,-1),RangeError);
""")

    def test_bounds_aliasing_and_degenerate_observations(self):
        self.run_js("""
for(const options of [{clouds:17},{clouds:16,pointsPerCloud:1024},
  {pointsPerCloud:7},{phaseBits:1},{phaseBits:13},{seed:-1}])
  assert.throws(()=>C.createModel(options),RangeError);
const m=C.createModel({clouds:1,pointsPerCloud:8});
assert.throws(()=>C.editSymbol(m,8,1,1),RangeError);
assert.throws(()=>C.editSymbol(m,0,64,1),RangeError);
assert.throws(()=>C.editSymbol(m,0,1,4),RangeError);
assert.throws(()=>C.measureReadback(m,{dt:3}),RangeError);
assert.throws(()=>C.measureReadback(m,{noise:-1}),RangeError);
assert.throws(()=>C.measureReadback(m,{time:C.MAX_SCENE_TIME}),RangeError);
assert.throws(()=>C.transformSnapshot(C.positionsAt(m),{rotation:[2,0,0,0,1,0,0,0,1]}),RangeError);
const a=C.positionsAt(m,0), b=C.positionsAt(m,.25);
a.references.fill(0);
const invalid=C.decodeSnapshots(a,b);
assert.ok(invalid.valid.every(x=>x===0));
const wrong={...b,positions:new Float32Array(0)};
assert.throws(()=>C.decodeSnapshots(a,wrong),RangeError);
""")


if __name__ == "__main__":
    unittest.main()
