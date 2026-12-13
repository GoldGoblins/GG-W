"""Canonical-coordinate phase codec: bounded RAM, physical margins, no renderer."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as R from './qml/components/engine/RelationCloudRotorGeometry.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
const near=(a,b,t=2e-6)=>assert.ok(Math.abs(a-b)<=t,`${a} != ${b}`);
function fixture({clouds=1,points=8,bits=8,radius=.6,center=[8,-8,8],frame=[1,0,0,0,1,0,0,0,1]}={}){
 const count=clouds*points,pose={centers:new Float32Array(clouds*3),frames:new Float32Array(clouds*9)},positions=new Float32Array(count*3),words=new Uint32Array(count);
 for(let c=0;c<clouds;c++){pose.centers.set(center,c*3);pose.frames.set(frame,c*9);}
 for(let id=0;id<count;id++){
  words[id]=(id*37)%(2**bits);const angle=words[id]*2*Math.PI/(2**bits),x=radius*Math.cos(angle),y=radius*Math.sin(angle),z=.125;
  for(let axis=0;axis<3;axis++)positions[id*3+axis]=center[axis]+frame[axis]*x+frame[3+axis]*y+frame[6+axis]*z;
 }
 return {snapshot:{count,clouds,pointsPerCloud:points,positions,pose},words};
}
function withPositions(snapshot,positions){return {...snapshot,positions};}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudRotorGeometryTests(unittest.TestCase):
    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
                capture_output=True,text=True,encoding='utf-8',timeout=30,check=False)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_literal_rotated_cloud_frames_and_world_only_intervention(self):
        self.run_js(r"""
const snapshot={clouds:2,pointsPerCloud:4,pose:{centers:Float32Array.of(8,-8,3,0,0,0),
 frames:Float32Array.from([0,1,0,-1,0,0,0,0,1,1,0,0,0,0,1,0,-1,0])},
 positions:Float32Array.from([8,-7.5,3.25,7.5,-8,3.25,8,-8.5,3.25,8.5,-8,3.25,
 .5,-.25,0,0,-.25,.5,-.5,-.25,0,0,-.25,-.5])};
Object.defineProperty(snapshot,'words',{get(){throw Error('retained word access');}});
assert.deepEqual(R.read(snapshot,{bits:4}).words,Uint32Array.of(0,4,8,12,0,4,8,12));
const captured=R.capture(snapshot,{bits:4});
for(const radius of captured.layout.radii)near(radius,.5,1e-12);
for(const height of captured.layout.heights)near(height,.25,1e-12);
const a=2*Math.PI/16;snapshot.positions.set([8-.5*Math.sin(a),-8+.5*Math.cos(a),3.25],0);
const changed=R.read(snapshot,{bits:4}).words;assert.equal(changed[0],1);assert.deepEqual(changed.slice(1),captured.words.slice(1));
assert.deepEqual(captured.layout.pointIds,Uint32Array.from({length:8},(_,i)=>i));
""")

    def test_all_word_values_roundtrip_in_float32_world_coordinates(self):
        self.run_js(r"""
const {snapshot}=fixture({points:256}),base=R.capture(snapshot,{bits:8});
let cases=0;
for(const bits of R.CANDIDATE_BITS){
 const modulus=2**bits;
 for(let first=0;first<modulus;first+=256){
  const words=Uint32Array.from({length:256},(_,i)=>(first+i)%modulus);
  const out=R.roundTrip(words,base.layout,snapshot.pose,bits);
  assert.deepEqual(out.words,words);assert.ok(out.diagnostics.minMargin>=4);
  for(const time of Object.values(out.timings))assert.ok(Number.isFinite(time)&&time>=0);
  cases+=Math.min(256,modulus-first);
 }
}
assert.equal(cases,R.CANDIDATE_BITS.reduce((n,b)=>n+2**b,0));
""")

    def test_canonical_local_publish_preserves_volume_pose_radius_height_and_ids(self):
        self.run_js(r"""
const state=G.createGeometry(M.createModel({clouds:9,pointsPerCloud:16,layout:'central',distribution:'volume'}),{normalize:true});
for(let c=0;c<9;c++)G.editCloud(state,c,{orientation:[21+c,-37+c,43-c],spin:[.13,-.17,.23]});
for(let i=0;i<state.count;i++)G.editPoint(state,i,{position:[.25+(i%5)*.03,-.31+(i%7)*.02,-.2+(i%9)*.04],spin:[.4,-.3,.7]});
const time=.73,snapshot=G.observeGeometry(state,time),before=snapshot.positions.slice(),captured=R.capture(snapshot,{bits:12});
const words=Uint32Array.from(captured.words,x=>(x+731)%4096),local=R.projectLocal(words,captured.layout,12),world=R.project(words,captured.layout,snapshot.pose,12);
const candidate={...state};for(const key of ['localPositions','pointSpin','centers','frames','orientations','cloudSpin','cloudOrbit'])candidate[key]=state[key].slice();
candidate.localPositions=local;candidate.pointSpin.fill(0);
const published=G.observeGeometry(candidate,time),read=R.read(published,{bits:12});assert.deepEqual(read.words,words);
for(let i=0;i<local.length;i++)near(published.positions[i],world[i],8e-7);
for(let i=0;i<state.count;i++){
 near(Math.hypot(local[i*3],local[i*3+1]),captured.layout.radii[i],5e-8);
 near(local[i*3+2],captured.layout.heights[i],2e-8);assert.ok(Math.hypot(...local.subarray(i*3,i*3+3))<=1+2e-7);
 assert.equal(captured.layout.pointIds[i],i);
}
assert.deepEqual(snapshot.positions,before);assert.deepEqual(published.pose,snapshot.pose);
assert.notEqual(local.buffer,state.localPositions.buffer);assert.notEqual(captured.layout.pose.frames.buffer,snapshot.pose.frames.buffer);
""")

    def test_highest_safe_precision_declared_noise_and_near_origin_resolution(self):
        self.run_js(r"""
const {snapshot}=fixture();
assert.equal(R.chooseBits(snapshot).bits,16);
for(const [noise,bits] of [[1e-6,14],[1e-5,12],[1e-4,8]]){
 const selected=R.chooseBits(snapshot,{noise});assert.equal(selected.bits,bits);assert.ok(selected.diagnostics.minMargin>=4);
 assert.equal(selected.diagnostics.roundtripExact,true);
 assert.ok(selected.diagnostics.trials.filter(x=>x.bits>bits).every(x=>!x.passed));
 const positions=R.project(selected.words,selected.layout,snapshot.pose,bits);
 for(let seed=0;seed<12;seed++)assert.deepEqual(R.read(withPositions(snapshot,positions),{bits,noise,injectNoise:true,seed}).words,selected.words);
 const shifted=positions.slice();for(let i=0;i<shifted.length;i++)shifted[i]+=(i%2?1:-1)*R.NOISE_SIGMAS*noise;
 assert.deepEqual(R.read(withPositions(snapshot,shifted),{bits,noise}).words,selected.words);
}
assert.throws(()=>R.chooseBits(snapshot,{noise:.01}),/NO_SAFE_BITS/);
const small=fixture({radius:.0005});assert.equal(R.chooseBits(small.snapshot).bits,8);
const fine=R.capture(snapshot,{bits:8}),noisy=R.project(fine.words,fine.layout,snapshot.pose,8);
const options={bits:8,noise:.001,injectNoise:true,seed:123};
assert.deepEqual(R.read(withPositions(snapshot,noisy),options),R.read(withPositions(snapshot,noisy),options));
""")

    def test_common_translation_and_cell_edge_margins_do_not_hide_geometry(self):
        self.run_js(r"""
const {snapshot}=fixture({center:[0,0,0]}),captured=R.capture(snapshot,{bits:10});
const moved={...snapshot,positions:snapshot.positions.slice(),pose:{centers:snapshot.pose.centers.slice(),frames:snapshot.pose.frames.slice()}};
for(let axis=0;axis<3;axis++)moved.pose.centers[axis]+=[4,-3,2][axis];
for(let i=0;i<moved.positions.length;i++)moved.positions[i]+=[4,-3,2][i%3];
const translated=R.read(moved,{bits:10});assert.deepEqual(translated.words,captured.words);
assert.ok(translated.diagnostics.minMargin<captured.diagnostics.minMargin,'world-coordinate float precision is not hidden by local recentering');
const a=Math.PI/256,edge=fixture({center:[0,0,0]}).snapshot;edge.positions.set([.6*Math.cos(a),.6*Math.sin(a),.125],0);
assert.ok(R.read(edge,{bits:8}).diagnostics.minMargin<1);
""")

    def test_bad_words_degenerate_radii_pose_and_alias_inputs_are_rejected(self):
        self.run_js(r"""
const {snapshot}=fixture(),captured=R.capture(snapshot,{bits:4}),bad=captured.words.slice();bad[0]=16;
assert.throws(()=>R.project(bad,captured.layout,snapshot.pose,4),/WORD_INVALID/);
assert.throws(()=>R.projectLocal(new Uint8Array(8),captured.layout,4),/WORDS_INVALID/);
assert.throws(()=>R.project(captured.words,captured.layout,snapshot.pose,3),/BITS_INVALID/);
assert.throws(()=>R.project(captured.layout.pointIds,captured.layout,snapshot.pose,4),/ALIAS/);
assert.throws(()=>R.capture({...snapshot,count:9},{bits:8}),/COUNT_INVALID/);
const zero=fixture({center:[0,0,0],radius:R.MIN_RADIUS/2}).snapshot;assert.throws(()=>R.read(zero),/DEGENERATE_RADIUS/);
const nan=fixture().snapshot;nan.positions[0]=NaN;assert.throws(()=>R.read(nan),/POSITION_BOUNDS/);
const frame=fixture().snapshot;frame.pose.frames[0]=-1;assert.throws(()=>R.read(frame),/FRAME_INVALID/);
const centre=fixture().snapshot;centre.pose.centers[0]=9;assert.throws(()=>R.read(centre),/CENTER_BOUNDS/);
const aliases=fixture({center:[0,0,0]}).snapshot,alias={...aliases,pose:{...aliases.pose,centers:new Float32Array(aliases.positions.buffer,0,3)}};
assert.throws(()=>R.read(alias),/ALIAS/);
assert.throws(()=>R.read(snapshot,{noise:-1}),/NOISE_INVALID/);assert.throws(()=>R.read(snapshot,{seed:-1}),/SEED_INVALID/);
assert.throws(()=>R.chooseBits(snapshot,{minMargin:3}),/MARGIN_INVALID/);
""")

    def test_maximum_canonical_point_budget_is_full_output_and_owns_capture(self):
        self.run_js(r"""
const {snapshot}=fixture({clouds:16,points:512,bits:16,radius:.7,center:[0,0,0]}),captured=R.capture(snapshot,{bits:16});
assert.equal(captured.words.length,8192);assert.equal(captured.layout.radii.length,8192);
const out=R.roundTrip(captured.words,captured.layout,snapshot.pose,16);assert.equal(out.positions.length,8192*3);assert.deepEqual(out.words,captured.words);
snapshot.positions.fill(0);assert.ok(captured.layout.radii.every(r=>r>0));assert.equal(captured.layout.pointIds[8191],8191);
const overflow={clouds:16,pointsPerCloud:513,positions:new Float32Array(8208*3),pose:snapshot.pose};assert.throws(()=>R.capture(overflow),/COUNT_INVALID/);
""")


if __name__=='__main__':
    unittest.main()
