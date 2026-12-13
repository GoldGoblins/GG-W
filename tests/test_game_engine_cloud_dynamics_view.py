"""World-coordinate projection/readback checks without Three.js or a renderer.

Installed Node executes the production pure exports in RAM. Literal frames and
sequential axis rotations provide independent coordinate oracles. No captures,
scratch files, hidden-state dumps or additional runtimes are retained.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Installed Node required for actual world readback checks')
class RelationCloudDynamicsViewTests(unittest.TestCase):
    def test_shared_canonical_point_projection_commit_flags_and_readback(self):
        from tests import test_game_engine_cloud_neural_view as fixture
        fixture.RelationCloudNeuralViewTests.run_js(self,"""
import * as DV from './qml/components/engine/RelationCloudDynamicsView.js';
import * as D from './qml/components/engine/RelationCloudDynamics.js';
Geometry.prototype.computeBoundingSphere=function(){};
THREE.Mesh=class extends Object3D{constructor(g,m){super(g,m);this.position={fromArray:()=>this.position};}};
THREE.IcosahedronGeometry=Geometry;THREE.MeshBasicMaterial=Material;
const model=createModel({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),source=G.createGeometry(model,{normalize:true});
source.pointSpin.fill(0);source.cloudSpin.fill(0);source.cloudOrbit.fill(0);
const group={children:[],add(x){this.children.push(x);},remove(x){this.children.splice(this.children.indexOf(x),1);}},writes=[];let revision=0;
const sharedSnapshot=()=>({...G.observeGeometry(source,0),revision});
function publishShared(value){
 const s=sharedSnapshot(),updates=[];value.pointIds.forEach((id,i)=>{
  const c=Math.floor(id/32),f=c*9,b=c*3,local=[0,1,2].map(axis=>[0,1,2].reduce((sum,a)=>sum+s.pose.frames[f+axis*3+a]*(value.positions[i*3+a]-s.pose.centers[b+a]),0));
  assert.ok(Math.hypot(...local)<=1+2e-7);updates.push([id,local]);
 });for(const [id,p] of updates)source.localPositions.set(p,id*3);writes.push(value.role);return {revision:++revision};
}
const view=DV.createDynamicsView({THREE,group,model:()=>model,time:()=>0,theme:()=>({clouds:['#cccccc'],warning:'#ffff00',cyan:'#00ffff',orange:'#ffaa00'}),sharedSnapshot,publishShared});
const plan=D.createLogicRequest({a:7,b:5,ticks:32,scale:360,stepDegrees:1}),result=D.evolve(plan.request),sample={request:plan.request,degrees:result.degrees,positions:result.positions,completedTicks:32};
view.setVisible(true);const before=JSON.stringify(source);view.present(sample);assert.equal(writes.length,0);assert.equal(JSON.stringify(source),before);
view.present(sample,{sharedCommit:true});assert.deepEqual(writes,['dynamics']);assert.deepEqual(view.readCodes(),result.degrees);
const state=view.worldState(),canonical=sharedSnapshot();assert.equal(new Set(state.pointIds).size,state.pointIds.length);
state.pointIds.forEach((id,i)=>{assert.equal(id,(i%9)*32+Math.floor(i/9));near(state.positions.subarray(i*3,i*3+3),canonical.positions.subarray(id*3,id*3+3),1e-6);});
const id=state.pointIds[0],local=source.localPositions.subarray(id*3,id*3+3),r=Math.hypot(local[0],local[1]);source.localPositions.set([0,r,local[2]],id*3);
view.updateShared();assert.equal(view.readCodes()[0],90);assert.equal(view.select(0).pointId,id);
view.retheme();view.setVisible(false);view.setVisible(true);const mesh=view.mesh(),array=mesh.geometry.attributes.position.array;for(let i=0;i<20;i++)view.updateShared();
assert.equal(writes.length,1);assert.equal(view.mesh().geometry.attributes.position.array,array);
const saved=JSON.stringify(source),shown=view.worldState(),bad={...sample,request:{...sample.request,nodeCount:289},positions:new Float32Array(289*3)};
assert.throws(()=>view.present(bad,{sharedCommit:true}),/CAPACITY/);assert.equal(JSON.stringify(source),saved);assert.deepEqual(view.worldState(),shown);
// Every integer LUT direction still fits a nearly unit-radius source cloud.
const field=D.createFieldRequest({clouds:9,pointsPerCloud:32,scale:90,ticks:1,stepDegrees:1}),degrees=new Uint32Array(288).fill(45);
for(let i=0;i<288;i++)source.localPositions.set([.999999,0,0],i*3);
const projected=DV.projectSceneSample(model,{request:field,positions:D.projectDegrees(field,degrees)},0,{sharedSnapshot:sharedSnapshot(),sharedCommit:true});
for(let i=0;i<288;i++){const c=projected.clouds[i],p=i*3;assert.ok(Math.hypot(...[0,1,2].map(a=>projected.positions[p+a]-projected.pose.centers[c*3+a]))<=1+2e-7);}
revision++;const fieldSample={request:field,degrees,positions:D.projectDegrees(field,degrees),completedTicks:1};
view.present(fieldSample,{sharedCommit:true});const once=view.worldState().positions;
view.present(fieldSample,{sharedCommit:true});assert.deepEqual(view.worldState().positions,once,'own sequential commits retain the same source radius/height');
source.localPositions.set([.2,.3,.1],0);revision++;
view.present(fieldSample,{sharedCommit:true});assert.notDeepEqual(view.worldState().positions.subarray(0,3),once.subarray(0,3),'external geometry revision invalidates the retained layout');
""")

    def run_js(self, body):
        script = """
import assert from 'node:assert/strict';
import * as D from './qml/components/engine/RelationCloudDynamics.js';
import * as V from './qml/components/engine/RelationCloudDynamicsView.js';
import {createModel} from './qml/components/engine/RelationCloudMath.js';
const near=(actual,expected,tolerance=3e-6)=>{
 assert.equal(actual.length,expected.length);
 for(let i=0;i<actual.length;i++)assert.ok(Math.abs(actual[i]-expected[i])<=tolerance,
  `coordinate ${i}: ${actual[i]} versus ${expected[i]}`);
};
// Deliberately simple public layout, independent of production model creation.
function layout(clouds=9,pointsPerCloud=256){
 const count=clouds*pointsPerCloud;
 const model={clouds,pointsPerCloud,centers:new Float32Array(clouds*3),
  frames:new Float32Array(clouds*9),radii:new Float32Array(count),heights:new Float32Array(count)};
 for(let c=0;c<clouds;c++){
  model.centers.set([c*2-8,3-c,.25*c],c*3);
  model.frames.set([1,0,0,0,1,0,0,0,1],c*9);
  for(let j=0;j<pointsPerCloud;j++){
   model.radii[c*pointsPerCloud+j]=.25+c*.01+j*.0005;
   model.heights[c*pointsPerCloud+j]=-.3+j*.002;
  }
 }
 return model;
}
const cards=[[1,0],[0,1],[-1,0],[0,-1]];
function cardinalSample(request){
 const positions=new Float32Array(request.nodeCount*request.caseCount*3);
 for(let i=0;i<positions.length/3;i++)positions.set([...cards[i%4],i+123],i*3);
 return {request,positions};
}
function observedOnly(snapshot){
 const clean={positions:snapshot.positions,references:snapshot.references,
  clouds:snapshot.clouds,count:snapshot.count,cloudCount:snapshot.cloudCount};
 for(const name of ['degrees','inputDegrees','radii','heights','pose','request','readout'])
  Object.defineProperty(clean,name,{get(){throw Error('Hidden state read: '+name);}});
 return clean;
}
""" + body
        result = subprocess.run([NODE, '--input-type=module', '-e', script],
                                cwd=PROJECT, capture_output=True, text=True,
                                timeout=45, check=False)
        self.assertEqual(result.returncode, 0, result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_literal_positive_quarter_turn_frames_and_coordinate_only_reader(self):
        self.run_js("""
assert.equal(globalThis.THREE,undefined);
// Positive 90-degree rotation about world Z: local X points +Y and local Y -X.
// Axial heights vary independently and must not alter recovered radial phases.
const snapshot={count:4,cloudCount:1,clouds:new Uint16Array(4),
 references:Float32Array.from([10,20,30,10,21.3,30,10,20,31.3]),
 positions:Float32Array.from([10,20.4,30.1,9.6,20,29.8,10,19.6,30.3,10.4,20,29.6])};
const before=new Float32Array(snapshot.positions),refs=new Float32Array(snapshot.references);
near(V.observeScenePhases(observedOnly(snapshot)),[1,0,0,0,1,0,-1,0,0,0,-1,0]);
assert.deepEqual(snapshot.positions,before);assert.deepEqual(snapshot.references,refs);
// Positive 90-degree rotation about X: local Y points +Z and local Z -Y.
const aboutX={count:1,cloudCount:1,clouds:new Uint16Array([0]),
 references:Float32Array.from([0,4,0,1.3,4,0,0,2.7,0]),
 positions:Float32Array.from([0,3.8,.5])};
near(V.observeScenePhases(observedOnly(aboutX)),[0,1,0]);
""")

    def test_nine_cloud_logic_round_robin_and_literal_identity_world_mapping(self):
        self.run_js("""
const model=layout(),request={mode:'logic',nodeCount:45,caseCount:1,groupCount:1,scale:360};
const sample=cardinalSample(request),before=new Float32Array(sample.positions);
const modelBefore=JSON.stringify(model),requestBefore=JSON.stringify(request);
const scene=V.projectSceneSample(model,sample,0);
assert.equal(scene.count,45);assert.equal(scene.cloudCount,9);
for(let c=0;c<9;c++){
 const origin=Array.from(model.centers.subarray(c*3,c*3+3));
 near(scene.references.subarray(c*9,c*9+9),[...origin,origin[0]+1.3,origin[1],origin[2],
  origin[0],origin[1],origin[2]+1.3]);
 assert.equal(Array.from(scene.clouds).filter(v=>v===c).length,5);
}
// Five logic nodes occupy each cloud; their sampled public layout indices are literal.
const slots=[25,76,128,179,230];
for(let i=0;i<45;i++){
 const cloud=i%9,slot=slots[Math.floor(i/9)],at=cloud*256+slot;
 assert.equal(scene.clouds[i],cloud);assert.equal(scene.radii[i],model.radii[at]);
 assert.equal(scene.heights[i],model.heights[at]);
 const [x,y]=cards[i%4],c=cloud*3;
 near(scene.positions.subarray(i*3,i*3+3),[model.centers[c]+model.radii[at]*x,
  model.centers[c+1]+model.radii[at]*y,model.centers[c+2]+model.heights[at]]);
}
const observed=V.observeScenePhases(observedOnly(scene));
for(let i=0;i<45;i++)near(observed.subarray(i*3,i*3+3),[...cards[i%4],0]);
assert.deepEqual(sample.positions,before);assert.equal(JSON.stringify(model),modelBefore);
assert.equal(JSON.stringify(request),requestBefore);
""")

    def test_2304_field_points_stay_in_their_nine_contiguous_cloud_groups(self):
        self.run_js("""
const model=layout(),request={mode:'field-grouped',nodeCount:2304,caseCount:1,groupCount:9,scale:360};
const sample=cardinalSample(request),scene=V.projectSceneSample(model,sample,0);
assert.equal(scene.positions.length,2304*3);assert.equal(scene.references.length,9*9);
for(let i=0;i<2304;i++){
 const cloud=Math.floor(i/256),slot=i%256,at=cloud*256+slot,c=cloud*3,[x,y]=cards[i%4];
 assert.equal(scene.clouds[i],cloud);assert.equal(scene.radii[i],model.radii[at]);
 near(scene.positions.subarray(i*3,i*3+3),[model.centers[c]+model.radii[at]*x,
  model.centers[c+1]+model.radii[at]*y,model.centers[c+2]+model.heights[at]]);
}
const observed=V.observeScenePhases(observedOnly(scene));
for(let i=0;i<2304;i++)near(observed.subarray(i*3,i*3+3),[...cards[i%4],0]);
""")

    def test_nonzero_time_so3_and_orbits_match_independent_sequential_rotations(self):
        self.run_js("""
// Apply X, then Y, then Z as three vector operations, separately from posesAt's matrix formula.
function rotate(v,rates,time){
 let [x,y,z]=v,angle=rates[0]*time,c=Math.cos(angle),s=Math.sin(angle);
 [y,z]=[c*y-s*z,s*y+c*z];angle=rates[1]*time;c=Math.cos(angle);s=Math.sin(angle);
 [x,z]=[c*x+s*z,-s*x+c*z];angle=rates[2]*time;c=Math.cos(angle);s=Math.sin(angle);
 return [c*x-s*y,s*x+c*y,z];
}
const model=layout(),time=17.25;
model.motion={schema:'gg.relation-cloud.motion.v1',centerCloud:8,
 spin:new Float32Array(27),orbit:new Float32Array(27)};
for(let c=0;c<9;c++){
 model.motion.spin.set([.17+c*.001,-.11+c*.002,.23-c*.003],c*3);
 if(c!==8)model.motion.orbit.set([.03,-.05+c*.001,.07],c*3);
}
const request={mode:'logic',nodeCount:45,caseCount:1,groupCount:1,scale:360},sample=cardinalSample(request);
const modelBefore=JSON.stringify(model),rawBefore=new Float32Array(sample.positions);
const scene=V.projectSceneSample(model,sample,time),atZero=V.projectSceneSample(model,sample,0);
assert.notDeepEqual(scene.positions,atZero.positions);
const center=Array.from(model.centers.subarray(24,27));
for(let i=0;i<45;i++){
 const cloud=i%9,k=cloud*3;
 const base=Array.from(model.centers.subarray(k,k+3));
 const relative=base.map((v,a)=>v-center[a]);
 const orbit=rotate(relative,model.motion.orbit.subarray(k,k+3),time);
 const origin=center.map((v,a)=>v+orbit[a]);
 const local=[scene.radii[i]*sample.positions[i*3],scene.radii[i]*sample.positions[i*3+1],scene.heights[i]];
 const spin=rotate(local,model.motion.spin.subarray(k,k+3),time);
 near(scene.positions.subarray(i*3,i*3+3),origin.map((v,a)=>v+spin[a]),8e-6);
 if(i<9){
  const axisX=rotate([1.3,0,0],model.motion.spin.subarray(k,k+3),time);
  const axisZ=rotate([0,0,1.3],model.motion.spin.subarray(k,k+3),time);
  near(scene.references.subarray(cloud*9,cloud*9+9),[...origin,
   ...origin.map((v,a)=>v+axisX[a]),...origin.map((v,a)=>v+axisZ[a])],8e-6);
 }
}
const observed=V.observeScenePhases(observedOnly(scene));
for(let i=0;i<45;i++)near(observed.subarray(i*3,i*3+3),[...cards[i%4],0],8e-6);
assert.equal(JSON.stringify(model),modelBefore);assert.deepEqual(sample.positions,rawBefore);
""")

    def test_all_four_bit_answers_decode_from_actual_moving_world_readback(self):
        result = self.run_js("""
const model=layout();model.motion={schema:'gg.relation-cloud.motion.v1',centerCloud:8,
 spin:new Float32Array(27),orbit:new Float32Array(27)};
for(let c=0;c<9;c++){
 model.motion.spin.set([.12,-.07+c*.003,.19],c*3);
 if(c!==8)model.motion.orbit.set([.02,-.04,.03],c*3);
}
const pairs=[];for(let a=0;a<16;a++)for(let b=0;b<16;b++)pairs.push([a,b]);
let cases=0,margin=1;
for(let start=0;start<256;start+=128){
 const batch=pairs.slice(start,start+128),plan=D.createLogicBatch(batch),run=D.evolve(plan.request);
 const before=new Float32Array(run.positions),scene=V.projectSceneSample(model,{...run,request:plan.request},18.75);
 const positions=V.observeScenePhases(observedOnly(scene));
 const request={schema:D.DYNAMICS_SCHEMA,mode:'logic',nodeCount:plan.request.nodeCount,caseCount:batch.length};
 for(const name of ['inputDegrees','rates','links','weights','pinned'])
  Object.defineProperty(request,name,{get(){throw Error('Answer reader used retained '+name);}});
 const decoded=D.decodeLogicPositions(positions,request,plan.readout);
 assert.equal(decoded.unsettledNodes,0);margin=Math.min(margin,decoded.minMargin);
 for(let i=0;i<batch.length;i++)assert.equal(decoded.values[i],batch[i][0]+batch[i][1]);
 assert.deepEqual(run.positions,before);cases+=batch.length;
}
console.log(JSON.stringify({cases,margin}));
""")
        self.assertEqual(result['cases'], 256)
        self.assertGreater(result['margin'], .99)

    def test_changing_only_world_coordinates_changes_the_recovered_phase(self):
        self.run_js("""
const snapshot={count:1,cloudCount:1,clouds:new Uint16Array([0]),
 references:Float32Array.from([2,-3,4,3.3,-3,4,2,-3,5.3]),
 positions:Float32Array.from([2.5,-3,4.2])};
near(V.observeScenePhases(observedOnly(snapshot)),[1,0,0]);
snapshot.positions.set([2,-2.5,4.2]);
near(V.observeScenePhases(observedOnly(snapshot)),[0,1,0]);
snapshot.positions.set([2,-2.5,8]); // axial position is not the radial phase
near(V.observeScenePhases(observedOnly(snapshot)),[0,1,0]);
// Translate every measured point and marker; the relative radial phase remains +90 degrees.
for(const a of [snapshot.positions,snapshot.references])for(let i=0;i<a.length;i+=3){
 a[i]+=7;a[i+1]-=11;a[i+2]+=.5;
}
near(V.observeScenePhases(observedOnly(snapshot)),[0,1,0]);
""")

    def test_projector_rejects_bad_point_shapes_layout_and_cloud_mapping(self):
        self.run_js("""
const model=layout(1,8),request={mode:'field-grouped',nodeCount:8,caseCount:1,groupCount:1,scale:360};
const sample=cardinalSample(request),before=new Float32Array(sample.positions);
assert.throws(()=>V.projectSceneSample(model,{...sample,positions:Array.from(sample.positions)}),/GEOMETRY_SHAPE/);
assert.throws(()=>V.projectSceneSample(model,{...sample,positions:new Float32Array(21)}),/GEOMETRY_SHAPE/);
for(const [name,value] of [['radii',0],['radii',NaN],['heights',Infinity]]){
 const bad={...model,[name]:new Float32Array(model[name])};bad[name][0]=value;
 assert.throws(()=>V.projectSceneSample(bad,sample),/POINT_LAYOUT/);
}
assert.throws(()=>V.projectSceneSample(model,{...sample,request:{...request,groupCount:2}}),/CLOUD_MAPPING/);
assert.throws(()=>V.projectSceneSample(model,sample,-1));
const nonfinite=new Float32Array(sample.positions);nonfinite[0]=NaN;
assert.throws(()=>V.observeScenePhases(V.projectSceneSample(model,{...sample,positions:nonfinite})),/RADIAL_OBSERVATION/);
assert.deepEqual(sample.positions,before);
""")

    def test_observer_rejects_malformed_and_degenerate_observed_frames(self):
        self.run_js("""
const valid={count:1,cloudCount:1,positions:Float32Array.from([1,0,.2]),
 references:Float32Array.from([0,0,0,1.3,0,0,0,0,1.3]),clouds:new Uint16Array([0])};
for(const change of [{positions:[1,0,.2]},{positions:new Float32Array(6)},
 {references:new Float64Array(9)},{references:new Float32Array(6)},
 {clouds:new Uint32Array([0])},{clouds:new Uint16Array(2)},{count:2},{cloudCount:2}])
 assert.throws(()=>V.observeScenePhases({...valid,...change}),/OBSERVATION_SHAPE/);
assert.throws(()=>V.observeScenePhases({...valid,clouds:new Uint16Array([1])}),/CLOUD_MAPPING/);
for(const refs of [[0,0,0,1,0,0,0,0,0],[0,0,0,0,0,1,0,0,2],
 [0,0,0,NaN,0,0,0,0,1]])
 assert.throws(()=>V.observeScenePhases({...valid,references:Float32Array.from(refs)}),/REFERENCE_INVALID/);
for(const point of [[0,0,1],[NaN,0,0],[Infinity,0,0]])
 assert.throws(()=>V.observeScenePhases({...valid,positions:Float32Array.from(point)}),/RADIAL_OBSERVATION/);
near(V.observeScenePhases(valid),[1,0,0]);
""")

    def test_default_volume_precision_accepts_three_scales_at_multiple_pose_times(self):
        result = self.run_js("""
const model=createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'});
const before=JSON.stringify(model);let layouts=0,states=0,maxAngularError=0;
for(const scale of [90,180,360])for(const time of [0,18.75,3599]){
 const request=D.createFieldRequest({clouds:9,pointsPerCloud:256,scale,ticks:1});
 const positions=D.projectDegrees(request,new Uint32Array(request.inputDegrees));
 const scene=V.projectSceneSample(model,{request,positions},time);
 const read=V.observeScenePhases(observedOnly(scene));
 for(let i=0;i<2304;i++)assert.ok(Number.isFinite(read[i*3])&&Number.isFinite(read[i*3+1]));
 layouts++;
 // Independently enumerate all angles at each cloud's most demanding small
 // radius. Repeat that public layout across the cloud; the original is untouched.
 const smallest={...model,radii:new Float32Array(model.radii),heights:new Float32Array(model.heights)};
 for(let c=0;c<9;c++){
  let at=c*256;for(let j=1;j<256;j++)if(model.radii[c*256+j]<model.radii[at])at=c*256+j;
  smallest.radii.fill(model.radii[at],c*256,(c+1)*256);
  smallest.heights.fill(model.heights[at],c*256,(c+1)*256);
 }
 const allRequest=D.createFieldRequest({clouds:9,pointsPerCloud:360,scale,ticks:1});
 const degrees=Uint32Array.from({length:3240},(_,i)=>i%360),raw=D.projectDegrees(allRequest,degrees);
 const allScene=V.projectSceneSample(smallest,{request:allRequest,positions:raw},time);
 const allRead=V.observeScenePhases(observedOnly(allScene));
 for(let c=0;c<9;c++){
  const worldKeys=new Set(),readKeys=new Set();
  for(let a=0;a<360;a++){
   const i=(c*360+a)*3;worldKeys.add(Array.from(allScene.positions.subarray(i,i+3)).join(','));
   readKeys.add(Array.from(allRead.subarray(i,i+2)).join(','));
   const angularError=Math.abs(Math.atan2(raw[i]*allRead[i+1]-raw[i+1]*allRead[i],
    raw[i]*allRead[i]+raw[i+1]*allRead[i+1]));
   maxAngularError=Math.max(maxAngularError,angularError);states++;
  }
  assert.equal(worldKeys.size,360);assert.equal(readKeys.size,360);
 }
}
assert.equal(JSON.stringify(model),before);
console.log(JSON.stringify({layouts,states,maxAngularError}));
""")
        self.assertEqual(result['layouts'], 9)
        self.assertEqual(result['states'], 29160)
        self.assertLess(result['maxAngularError'], .0001)

    def test_aliasing_and_tiny_imported_layouts_fail_independent_of_current_angle(self):
        self.run_js("""
for(const scale of [90,180,360]){
 const model=layout(1,8);model.centers.fill(10000);model.radii.fill(.01);model.heights.fill(0);
 const request=D.createFieldRequest({clouds:1,pointsPerCloud:8,scale,ticks:1});
 const lut=D.rotorLut(scale);
 // Independent literal evidence: distinct source states 0/1 collapse to the same
 // stored world coordinates even though the current sample is a cardinal state.
 const projected=a=>[Math.fround(10000+model.radii[0]*Math.fround(lut.x[a]/scale)),
  Math.fround(10000+model.radii[0]*Math.fround(lut.y[a]/scale)),10000];
 assert.deepEqual(projected(0),[10000.009765625,10000,10000]);assert.deepEqual(projected(1),projected(0));
 const sample=cardinalSample(request),before=new Float32Array(sample.positions),layoutBefore=JSON.stringify(model);
 assert.throws(()=>V.projectSceneSample(model,sample),/^Error: DYNAMIC_LAYOUT_PRECISION$/);
 assert.deepEqual(sample.positions,before);assert.equal(JSON.stringify(model),layoutBefore);
 const tiny=layout(1,8);tiny.centers.fill(0);tiny.radii.fill(1e-12);tiny.heights.fill(0);
 assert.throws(()=>V.projectSceneSample(tiny,sample),/^Error: DYNAMIC_LAYOUT_PRECISION$/);
 const overflow=layout(1,8);overflow.radii=new Array(8).fill(1e40);
 assert.throws(()=>V.projectSceneSample(overflow,sample),/^Error: DYNAMIC_LAYOUT_PRECISION$/);
}
// Unsupported aliased low-scale alphabets cannot reach a displayed scene.
const model=layout(1,8),sample=cardinalSample({mode:'logic',nodeCount:8,caseCount:1,groupCount:1,scale:30});
assert.throws(()=>V.projectSceneSample(model,sample),/^Error: DYNAMIC_LAYOUT_PRECISION$/);
""")

    def test_precision_failure_keeps_the_previous_displayed_state(self):
        self.run_js("""
// Minimal Three.js-shaped objects exercise publication order without WebGL.
class Geometry{
 constructor(){this.attributes={};this.index=null;this.disposed=false;}
 setAttribute(name,value){this.attributes[name]=value;return this;}
 computeBoundingSphere(){}dispose(){this.disposed=true;}
}
class Attribute{constructor(array,itemSize){this.array=array;this.itemSize=itemSize;}}
class Material{dispose(){this.disposed=true;}}
class Object3D{constructor(geometry,material){this.geometry=geometry;this.material=material;
 this.position={fromArray(){}};this.visible=false;}}
class Color{set(){return this;}toArray(array,at){array.set([.3,.5,.7],at);}}
const THREE={BufferGeometry:Geometry,BufferAttribute:Attribute,Points:Object3D,PointsMaterial:Material,
 LineSegments:Object3D,LineBasicMaterial:Material,Mesh:Object3D,IcosahedronGeometry:Geometry,
 MeshBasicMaterial:Material,Color};
const children=[],group={add(mesh){children.push(mesh);},remove(mesh){children.splice(children.indexOf(mesh),1);}};
let model=layout();const theme=()=>({warning:'#ff0',cyan:'#0ff',orange:'#f80',clouds:['#ccc']});
const view=V.createDynamicsView({THREE,group,model:()=>model,time:()=>0,theme});
const plan=D.createLogicRequest(),run=D.evolve(plan.request),sample={...run,request:plan.request,completedTicks:2048};
view.present(sample);view.setVisible(true);
const mesh=view.mesh(),shown=Array.from(view.observe()),beforeChildren=[...children],beforeStatus=view.status();
model=layout();model.centers.fill(10000);model.radii.fill(.01);model.heights.fill(0);
assert.throws(()=>view.present(sample),/^Error: DYNAMIC_LAYOUT_PRECISION$/);
assert.equal(view.mesh(),mesh);assert.deepEqual(Array.from(view.observe()),shown);
assert.deepEqual(children,beforeChildren);assert.deepEqual(view.status(),beforeStatus);
assert.equal(mesh.geometry.disposed,false);view.dispose();assert.equal(children.length,0);
""")


if __name__ == '__main__':
    unittest.main()
