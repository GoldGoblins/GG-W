"""Shared installation operands and portable, independent scene snapshots.

Installed Node checks actual production modules without a renderer or GPU.
Only RAM fixtures are created; the owned scratch directory is always removed.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudLanguageSceneTests(unittest.TestCase):
    def run_js(self,body):
        script="""
import assert from 'node:assert/strict';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import {createModel,MAX_SCENE_TIME} from './qml/components/engine/RelationCloudMath.js';
import {createGeometry} from './qml/components/engine/RelationCloudGeometry.js';
function installation(clouds=9,points=256){return createGeometry(createModel({clouds,pointsPerCloud:points,layout:'central',distribution:'volume'}),{normalize:true});}
function model(hidden=16,context=2,size=3){
 const vocab=Array.from({length:size},(_,i)=>i===0?'\\ufffd':String.fromCodePoint(96+i));
 const m={schema:'gg.cloud-language.model.v1',vocab,hidden,context,seed:1,rng:119,steps:57};
 const shapes={input:hidden*context*8,hiddenBias:hidden,output:size*hidden,outputBias:size,generator:8,positions:hidden*3,velocities:hidden*3};
 for(const [key,n] of Object.entries(shapes)){m[key]=new Float32Array(n);if(!['positions','velocities'].includes(key))for(let i=0;i<n;i++)m[key][i]=i===0?-0:Math.fround((i%17-8)/31);}
 return m;
}
function sameBits(a,b){assert.deepEqual(new Uint8Array(a.buffer,a.byteOffset,a.byteLength),new Uint8Array(b.buffer,b.byteOffset,b.byteLength));}
function near(a,b,tolerance=1e-6){assert.equal(a.length,b.length);for(let i=0;i<a.length;i++)assert.ok(Math.abs(a[i]-b[i])<=tolerance,`${i}: ${a[i]} vs ${b[i]}`);}
"""+body
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--input-type=module','-e',script],cwd=PROJECT,
                capture_output=True,text=True,encoding='utf-8',timeout=30,check=False)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_strict_scene_schema_geometry_bounds_and_no_aliasing(self):
        self.run_js("""
const scene=S.captureScene(installation(),.5);assert.equal(S.validateScene(scene),scene);
for(const patch of [{extra:1},{schema:'other'},{time:NaN},{time:Infinity},{time:-1},{time:MAX_SCENE_TIME+1}])assert.throws(()=>S.validateScene({...scene,...patch}));
for(const patch of [{extra:1},{phaseBits:13},{epoch:1},{normalizationScale:0},{normalizationScale:NaN},{count:1},{centerCloud:9}])assert.throws(()=>S.validateScene({...scene,geometry:{...scene.geometry,...patch}}));
const changed=S.cloneScene(scene);changed.geometry.localPositions[0]=2;assert.throws(()=>S.validateScene(changed),/POINT_POSITION/);
const frame=S.cloneScene(scene);frame.geometry.frames[0]=.5;assert.throws(()=>S.validateScene(frame),/FRAME/);
const alias={...scene,geometry:{...scene.geometry,pointSpin:scene.geometry.localPositions}};assert.throws(()=>S.validateScene(alias),/ALIAS/);
if(typeof SharedArrayBuffer==='function'){
 const shared={...scene,geometry:{...scene.geometry,localPositions:new Float32Array(new SharedArrayBuffer(scene.geometry.localPositions.byteLength))}};
 assert.throws(()=>S.validateScene(shared),/ARRAY_INVALID/);
}
""")

    def test_scene_time_boundary_matches_the_canonical_geometry_clock(self):
        self.run_js("""
import {createGeometryClock} from './qml/components/engine/RelationCloudClock.js';
const geometry=installation(),clock=createGeometryClock({now:()=>0});
for(const time of [0,3599,12*3600,MAX_SCENE_TIME]){
 const scene=S.captureScene(geometry,time);assert.equal(S.captureOperands(scene,{hidden:4,context:1,vocab:2}).time,time);
 assert.equal(clock.reset(time).time,time);
}
for(const time of [MAX_SCENE_TIME+.000001,MAX_SCENE_TIME+1]){
 assert.throws(()=>S.captureScene(geometry,time),/SCENE_TIME_INVALID/);
 assert.throws(()=>clock.reset(time),/CLOCK_TIME_INVALID/);
}
""")

    def test_fused_scene_observation_preserves_full_admission_and_fresh_float_bits(self):
        self.run_js("""
import {observeGeometry} from './qml/components/engine/RelationCloudGeometry.js';
for(const [clouds,points,time] of [[1,16,0],[9,576,1.3],[16,512,MAX_SCENE_TIME]]){
 const scene=S.captureScene(installation(clouds,points),time);
 const expected=observeGeometry(scene.geometry,time),actual=S.observeScene(scene),next=S.observeScene(scene);
 for(const name of ['positions','references']){sameBits(actual[name],expected[name]);assert.notEqual(actual[name].buffer,next[name].buffer);}
 for(const name of ['centers','frames'])sameBits(actual.pose[name],expected.pose[name]);
 assert.equal(actual.time,time);assert.equal(actual.clouds,clouds);
 const unchanged=S.observeScene(scene);scene.geometry.localPositions[scene.geometry.localPositions.length-1]=NaN;
 assert.throws(()=>S.observeScene(scene),/POINT_POSITION/);
 assert.ok(Number.isFinite(unchanged.positions[unchanged.positions.length-1]));
}
const scene=S.captureScene(installation(),.5);
const rejects=[{...scene,time:NaN},{...scene,extra:1},
 {...scene,geometry:{...scene.geometry,pointSpin:scene.geometry.localPositions}},
 {...scene,roles:{schema:'wrong',baseVocab:3,hiddenBank:16}}];
for(const value of rejects){let expected;try{S.validateScene(value);}catch(error){expected=error.message;}
 assert.ok(expected);assert.throws(()=>S.observeScene(value),error=>error.message===expected);}
const before=S.observeScene(scene);scene.geometry.localPositions[0]*=.5;
const after=S.observeScene(scene);assert.notDeepEqual(after.positions,before.positions);
""")

    def test_scene_capture_and_clone_own_every_array_without_source_mutation(self):
        self.run_js("""
const source=installation(),before=JSON.stringify(source),scene=S.captureScene(source,1.3),clone=S.cloneScene(scene);
assert.equal(JSON.stringify(source),before);assert.equal(scene.time,1.3);
let bytes=0;for(const key of S.GEOMETRY_ARRAY_FIELDS){
 sameBits(scene.geometry[key],source[key]);sameBits(clone.geometry[key],scene.geometry[key]);
 assert.notEqual(scene.geometry[key].buffer,source[key].buffer);assert.notEqual(clone.geometry[key].buffer,scene.geometry[key].buffer);bytes+=source[key].byteLength;
}
assert.equal(bytes,56052);assert.equal(S.sceneBytes(scene),bytes);
source.localPositions[0]=.75;assert.notEqual(source.localPositions[0],scene.geometry.localPositions[0]);
clone.geometry.pointSpin[0]+=.25;assert.notEqual(clone.geometry.pointSpin[0],scene.geometry.pointSpin[0]);
clone.time=2;assert.equal(scene.time,1.3);
""")

    def test_role_banks_share_canonical_ids_and_stay_fixed_when_hidden_grows(self):
        self.run_js("""
const scene=S.captureScene(installation(),.3),a=S.captureOperands(scene,{hidden:16,context:2,vocab:['x','y','z']}),b=S.captureOperands(scene,{hidden:1024,context:2,vocab:3});
assert.equal(a.capacity,1024);assert.deepEqual(a.inputIds,b.inputIds);assert.deepEqual(a.outputIds,b.outputIds);
sameBits(a.hiddenPositions,b.hiddenPositions.subarray(0,48));sameBits(a.hiddenVelocities,b.hiddenVelocities.subarray(0,48));
const expected=s=>(s%9)*256+Math.floor(s/9),all=[...b.hiddenIds,...b.inputIds,...b.outputIds];
assert.equal(new Set(all).size,all.length);assert.ok(all.every(x=>x>=0&&x<2304));
b.hiddenIds.forEach((id,i)=>assert.equal(id,expected(i)));b.inputIds.forEach((id,i)=>assert.equal(id,expected(1024+i)));b.outputIds.forEach((id,i)=>assert.equal(id,expected(1030+i)));
for(let i=0;i<b.input.length;i++){assert.equal(b.input[i].pointId,b.inputIds[i]);assert.equal(b.input[i].p[0],Math.fround(b.worldSnapshot.positions[b.inputIds[i]*3]/16));}
assert.equal(a.inputs,a.input);assert.equal(a.outputs,a.output);assert.deepEqual(a.origin,[0,0,0]);assert.equal(a.scale,16);assert.equal(a.velocityScale,128);
const limited=S.captureScene(installation(9,128),0),c=S.captureOperands(limited,{hidden:576,context:8,vocab:64});assert.equal(c.capacity,576);
assert.throws(()=>S.captureOperands(limited,{hidden:577,context:8,vocab:64}),/CAPACITY/);
assert.throws(()=>S.captureOperands(S.captureScene(installation(9,64),0),{hidden:4,context:8,vocab:64}),/CAPACITY/);
for(const value of [{hidden:3,context:2,vocab:3},{hidden:16,context:9,vocab:3},{hidden:16,context:2,vocab:65}])assert.throws(()=>S.captureOperands(scene,value));
""")

    def test_literal_stationary_world_positions_are_the_only_role_coordinate_source(self):
        self.run_js("""
const g=installation(9,128);g.frames.fill(0);g.orientations.fill(0);g.pointSpin.fill(0);g.cloudSpin.fill(0);g.cloudOrbit.fill(0);
for(let cloud=0;cloud<9;cloud++){
 g.frames.set([1,0,0,0,1,0,0,0,1],cloud*9);g.centers.set(cloud===8?[0,0,0]:[cloud/7,-cloud/9,.2],cloud*3);
 for(let local=0;local<128;local++)g.localPositions.set([.1+(local%5)*.03,-.2+(local%7)*.02,.15],(cloud*128+local)*3);
}
const scene=S.captureScene(g,0),o=S.captureOperands(scene,{hidden:32,context:2,vocab:3});
function expected(id){const cloud=Math.floor(id/128);return Array.from({length:3},(_,axis)=>Math.fround(Math.fround(g.centers[cloud*3+axis]+g.localPositions[id*3+axis])/16));}
o.hiddenIds.forEach((id,i)=>assert.deepEqual(Array.from(o.hiddenPositions.subarray(i*3,i*3+3)),expected(id)));
for(const role of [...o.input,...o.output]){assert.deepEqual(role.p,expected(role.pointId));assert.deepEqual(role.v,[0,0,0]);}
assert.ok(o.hiddenVelocities.every(x=>x===0));
const changed=S.cloneScene(scene),id=o.inputIds[2];changed.geometry.localPositions[id*3]+=.1;
const after=S.captureOperands(changed,{hidden:32,context:2,vocab:3});assert.notEqual(after.input[2].p[0],o.input[2].p[0]);
assert.deepEqual(after.inputIds,o.inputIds);sameBits(after.hiddenPositions,o.hiddenPositions);
const fromWorld=o.worldSnapshot.positions.slice();after.worldSnapshot.positions[0]+=1;sameBits(o.worldSnapshot.positions,fromWorld);
""")

    def test_velocity_is_observed_finite_difference_with_fixed_scaling(self):
        self.run_js("""
const g=installation(1,32);g.frames.set([1,0,0,0,1,0,0,0,1]);g.orientations.fill(0);g.cloudSpin.fill(0);g.cloudOrbit.fill(0);g.pointSpin.fill(0);
for(let i=0;i<32;i++){g.localPositions.set([.3,.4,.2],i*3);g.pointSpin[i*3+2]=1;}
const t=.7,dt=1/120,scene=S.captureScene(g,t),o=S.captureOperands(scene,{hidden:4,context:1,vocab:2});
const literal=time=>[Math.fround(.3*Math.cos(time)-.4*Math.sin(time)),Math.fround(.4*Math.cos(time)+.3*Math.sin(time)),Math.fround(.2)];
// Account only for the literal Float32 source coordinates stored by the fixture.
const p=literal(t),q=literal(t+dt),position=p.map(x=>Math.fround(x/16)),velocity=p.map((x,a)=>Math.fround((q[a]-x)/dt/128));
near(o.hiddenPositions.subarray(0,3),position,2e-9);near(o.hiddenVelocities.subarray(0,3),velocity,1e-7);
assert.ok(o.hiddenVelocities.some(x=>x!==0));
const later=S.captureOperands(S.captureScene(g,t+.1),{hidden:4,context:1,vocab:2});assert.notDeepEqual(later.hiddenPositions,o.hiddenPositions);assert.deepEqual(later.hiddenIds,o.hiddenIds);
""")

    def test_install_is_pure_preserves_learned_bits_and_installs_observed_geometry(self):
        self.run_js("""
const original=model(),scene=S.captureScene(installation(),1.7),before=JSON.stringify(original),sceneBefore=JSON.stringify(scene),installed=S.installModelGeometry(original,scene),observed=S.captureOperands(scene,original);
assert.equal(JSON.stringify(original),before);assert.equal(JSON.stringify(scene),sceneBefore);assert.equal(installed.schema,'gg.cloud-language.model.v2');
assert.equal(installed.rng,original.rng);assert.equal(installed.seed,original.seed);assert.equal(installed.steps,original.steps);assert.deepEqual(installed.vocab,original.vocab);assert.notEqual(installed.vocab,original.vocab);
for(const key of ['input','hiddenBias','output','outputBias','generator']){sameBits(installed[key],original[key]);assert.notEqual(installed[key].buffer,original[key].buffer);}
sameBits(installed.positions,observed.hiddenPositions);sameBits(installed.velocities,observed.hiddenVelocities);
for(const key of S.GEOMETRY_ARRAY_FIELDS){sameBits(installed.scene.geometry[key],scene.geometry[key]);assert.notEqual(installed.scene.geometry[key].buffer,scene.geometry[key].buffer);}
const rebound=S.installModelGeometry(installed,S.captureScene(scene.geometry,2));sameBits(rebound.input,installed.input);assert.notDeepEqual(rebound.positions,installed.positions);
installed.input[0]=1;assert.ok(Object.is(original.input[0],-0));scene.geometry.localPositions[0]=.5;assert.notEqual(installed.scene.geometry.localPositions[0],scene.geometry.localPositions[0]);
const bad=model();bad.positions=bad.velocities;assert.throws(()=>S.installModelGeometry(bad,scene),/ALIAS/);
assert.throws(()=>S.installModelGeometry({...model(),extra:1},scene),/MODEL_FIELDS/);
const nan=model();nan.generator[0]=NaN;assert.throws(()=>S.installModelGeometry(nan,scene),/PARAMETER/);
""")


    def test_symbol_growth_preserves_old_parameters_operand_ids_and_logits(self):
        self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
const original=S.installModelGeometry(L.createModel(['�','a','b'],{hidden:16,context:4}),S.captureScene(installation(),.3));
original.steps=231;const prior=L.cloneModel(original),a=S.captureOperands(original.scene,original),prediction=L.forward(original,'abba');
const grown=L.extendVocabulary(original,['c','d','a']),b=S.captureOperands(grown.scene,grown);
assert.equal(grown.steps,231);assert.equal(grown.rng,prior.rng);assert.deepEqual(original,prior);
for(const key of ['input','hiddenBias','generator','positions','velocities'])sameBits(grown[key],prior[key]);
sameBits(grown.output.subarray(0,prior.output.length),prior.output);sameBits(grown.outputBias.subarray(0,3),prior.outputBias);
assert.deepEqual(b.hiddenIds,a.hiddenIds);assert.deepEqual(b.outputIds.slice(0,3),a.outputIds);
for(let slot=0;slot<4;slot++)assert.deepEqual(b.inputIds.slice(slot*5,slot*5+3),a.inputIds.slice(slot*3,slot*3+3));
const next=L.forward(grown,'abba');assert.deepEqual(Array.from(next.logits.slice(0,3)),Array.from(prediction.logits));
assert.equal(new Set([...b.hiddenIds,...b.inputIds,...b.outputIds]).size,b.hiddenIds.length+b.inputIds.length+b.outputIds.length);
const again=L.extendVocabulary(grown,['e']);assert.equal(again.scene.roles.baseVocab,3);assert.equal(again.steps,231);
assert.throws(()=>L.extendVocabulary(original,Array.from({length:64},(_,i)=>String.fromCodePoint(0x400+i))),/VOCAB/);
""")


if __name__=='__main__':
    unittest.main()
