"""Production register-point rendering with real observed coordinate samples.

Installed Node runs the existing view's lexical production functions against
small render-buffer/DOM adapters. Geometry, poses, page stores and observations
are real. No WebGL, screen capture, persistent model or GPU stress is involved.
"""
from __future__ import annotations

import os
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
import {readFileSync} from 'node:fs';
import * as M from './qml/components/engine/RelationCloudMath.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as P from './qml/components/engine/RelationCloudPagedGeometry.js';
import * as THREE from './qml/knowledge-cell/vendor/three.module.js';
const source=readFileSync('qml/components/engine/RelationCloud.js','utf8'),
 slice=(start,end)=>{const a=source.indexOf(start),b=source.indexOf(end,a);assert.ok(a>=0&&b>a);return source.slice(a,b);},
 viewFunctions=slice('        function clearGeometricMemorySample(','        function geometricCapacity('),
 details=slice('        function geometricMemoryDetails(','        function renderBytes('),
 activeFunction=slice('        function setActive(value)','        function status()'),
 visibility=slice("        document.addEventListener('visibilitychange'",'        const observer=new ResizeObserver('),
 primary=S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:16,layout:'central',distribution:'volume'}),{normalize:true}),.2),
 pose=G.observeGeometry(primary.geometry,primary.time).pose;
function renderEnvironment(){
 const env={active:true,geoVisible:true,document:{hidden:false,listeners:new Map(),addEventListener(key,fn){this.listeners.set(key,fn);}},
  model:{count:primary.geometry.count,clouds:9,pointsPerCloud:16},geometricPreview:null,geometricPreviewHold:null,geometricTrail:[],
  geometricPreviewFrames:0,lastGeometryState:null,geometryTime:primary.time,sharedOwner:'geometric',languagePresented:false,
  invalidations:0,cancellations:0,restoreCalls:0,lastTick:0,raf:1,ready:false,bridge:null,
  light:{held:false,hold(){this.held=true;}},
  framePacer:{reset(){}},syncPlay(){},cancelAnimationFrame(){},resumeWhenConnected(){},
  computer:null,workbench:null,qwen:{suspend(){}},dynamics:null,ai:null,neural:null,language:null,matrix:null,rotor:null,
  dashboard:{setActive(){}},languageView:{setVisible(){}},dynamicsView:{cancelWorkMotion(){}},
  guestPointMesh:{visible:false,material:{size:8,opacity:.86}},pointMesh:{material:{opacity:.88}},
  theme:{orange:'#d7af87'},cloudColor:cloud=>['#eeeeee','#87afaf','#af87d7','#d78787','#d7af87','#87af87','#d7d787','#d787af','#87afd7'][cloud],
  guestPointGeometry:{attributes:{position:{array:new Float32Array(0),count:0}},drawRange:{start:0,count:0},boundsCalls:0,
   setAttribute(key,value){this.attributes[key]=value;},setDrawRange(start,count){this.drawRange={start,count};},computeBoundingSphere(){this.boundsCalls++;}},
  THREE};
 env.invalidate=()=>env.invalidations++;env.isGeometricView=()=>env.geoVisible;env.isLanguageView=()=>false;
 env.geometric={cancel(){env.cancellations++;},setVisible(){}};
 env.restoreSharedScene=value=>{env.restored=S.cloneScene(value);env.restoreCalls++;};env.syncSceneSource=()=>{};
 const api=new Function('env',`with(env){${viewFunctions}${details}${activeFunction}${visibility};return {showGeometricPhase,installGeometricScene,holdGeometricPhase,geometricMemoryDetails,setActive};}`)(env);
 return {env,api};
}
function memory(){
 const value=P.createMemory({byteLength:32,fixedCloud:0}),h=P.prepareMemory(value,pose);
 try{for(let i=0;i<8;i++)P.write32(h,i*4,(Math.imul(i+1,0x1f123bb5)^0x18425678)>>>0);}finally{P.releaseMemory(h);}return value;
}
function observedEvent(mem,{phase='ATTENTION',updates=0,transitions=3}={}){
 return {verified:true,source:'geometric-registers',phase,scene:S.cloneScene(primary),time:primary.time,
  scoring:false,scoringLabel:null,updates,virtualTransitions:transitions,registerBytes:32,registerCacheBytes:16,observedScalars:16,aiSteps:115,
  registerSample:P.sample(mem,{limit:8,pose})};
}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudRegisterViewTests(unittest.TestCase):
    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
                env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path)),capture_output=True,text=True,encoding='utf-8',timeout=40)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())
        return result.stdout

    def test_draw_buffer_is_the_real_observed_register_coordinates_without_pose_animation(self):
        self.run_js(r"""
const {env,api}=renderEnvironment(),mem=memory(),initial=S.cloneScene(primary),event=observedEvent(mem),positions=event.registerSample.positions.slice();
api.showGeometricPhase(event);
assert.equal(env.guestPointMesh.visible,true);assert.equal(env.guestPointMesh.material.size,13);
assert.deepEqual(env.guestPointGeometry.attributes.position.array,positions);assert.notEqual(env.guestPointGeometry.attributes.position.array,event.registerSample.positions);
assert.equal(env.geometricPreview.registerSample.positions,env.guestPointGeometry.attributes.position.array);
assert.deepEqual(env.geometricPreview.registerSample.addresses,event.registerSample.addresses);
assert.deepEqual(env.geometricPreview.registerSample.clouds,event.registerSample.clouds);assert.ok(env.geometricPreview.registerSample.clouds.every(cloud=>cloud===0));
assert.deepEqual(env.guestPointGeometry.drawRange,{start:0,count:8});assert.deepEqual(primary,initial);assert.equal(env.geometryTime,primary.time);
event.registerSample.positions.fill(99);event.registerSample.addresses.fill(700);event.registerSample.clouds.fill(8);
assert.deepEqual(env.guestPointGeometry.attributes.position.array,positions);assert.notEqual(env.geometricPreview.registerSample.addresses[0],700);
const h=P.prepareMemory(mem,pose);try{P.write32(h,0,0x12345678);}finally{P.releaseMemory(h);}
const next=observedEvent(mem,{phase:'UPDATE',updates:1,transitions:4}),attribute=env.guestPointGeometry.attributes.position;
api.showGeometricPhase(next);
assert.equal(env.guestPointGeometry.attributes.position,attribute,'A same-sized sample reuses the bounded draw buffer');
assert.equal(env.geometricPreview.registerSample.positions,attribute.array);
assert.notEqual(attribute.array,next.registerSample.positions);
assert.deepEqual(attribute.array,next.registerSample.positions);assert.notDeepEqual(attribute.array,positions);
assert.deepEqual(env.geometricPreview.registerSample.addresses,Uint32Array.from({length:8},(_,i)=>i*4));assert.deepEqual(primary,initial);
const info=api.geometricMemoryDetails();assert.equal(info.executor,'CPU');assert.equal(info.stage,'UPDATE');assert.equal(info.points,8);
assert.equal(info.trial,true);assert.equal(info.retained,false);assert.equal(info.virtualTransitions,4);assert.equal(info.registerBytes,32);
assert.equal(info.registerCacheBytes,16);
assert.ok(info.description.includes('ARBETSPROV · CPU · UPDATE'));assert.equal(env.geometricPreviewFrames,2);
""")

    def test_missing_null_hidden_and_other_view_clear_samples_and_cannot_replay_stale_work(self):
        self.run_js(r"""
for(const clear of [h=>h.api.showGeometricPhase(null),h=>h.api.showGeometricPhase({verified:true,phase:'OUTPUT',scene:S.cloneScene(primary),updates:0}),
 h=>{h.env.document.hidden=true;h.env.document.listeners.get('visibilitychange')();},h=>h.api.setActive(false),
 h=>{h.env.geoVisible=false;h.api.showGeometricPhase(observedEvent(memory()));}]){
 const h=renderEnvironment();h.api.showGeometricPhase(observedEvent(memory()));assert.equal(h.env.guestPointMesh.visible,true);
 clear(h);assert.equal(h.env.light.held,!h.env.active||h.env.document.hidden);
 assert.equal(h.env.guestPointMesh.visible,false);assert.equal(h.env.guestPointGeometry.drawRange.count,0);
 assert.ok(h.env.guestPointGeometry.attributes.position.array.every(value=>value===0));assert.equal(h.api.geometricMemoryDetails(),null);
 const before=h.env.geometricPreviewFrames;
 if(!h.env.active||h.env.document.hidden||!h.env.geoVisible){h.api.showGeometricPhase(observedEvent(memory()));assert.equal(h.env.geometricPreviewFrames,before);}
 assert.equal(h.env.guestPointMesh.visible,false);
}
""")

    def test_adoption_clears_closed_work_registers_and_preserves_old_bound_primary_preview(self):
        self.run_js(r"""
const {env,api}=renderEnvironment(),event=observedEvent(memory());event.workId='owned-next-trial';
api.showGeometricPhase(event);api.holdGeometricPhase('AWAITING_SAVE');assert.equal(env.geometricPreviewHold,'AWAITING_SAVE');
api.installGeometricScene(primary,{preserveWorkingPreview:'owned-next-trial'});
assert.equal(env.guestPointMesh.visible,false);assert.equal(env.geometricPreview,null,'Closed register snapshots cannot survive retained adoption');
const primaryTrial={verified:true,phase:'OUTPUT',updates:1,scene:S.cloneScene(primary),workId:'owned-primary-trial'};
api.showGeometricPhase(primaryTrial);api.installGeometricScene(primary,{preserveWorkingPreview:'owned-primary-trial'});
assert.equal(env.geometricPreview.workId,'owned-primary-trial');assert.equal(env.guestPointMesh.visible,false);
api.installGeometricScene(primary);
assert.equal(env.guestPointMesh.visible,false);assert.equal(env.guestPointGeometry.drawRange.count,0);assert.equal(env.geometricPreview,null);
assert.equal(api.geometricMemoryDetails(),null);assert.equal(env.restoreCalls,3);assert.deepEqual(env.restored,primary);
""")

    def test_guest_sample_retains_its_distinct_style_and_does_not_leave_register_points(self):
        self.run_js(r"""
const {env,api}=renderEnvironment(),sample=P.sample(memory(),{limit:8,pose}),guest={verified:true,scene:S.cloneScene(primary),phase:'RV32I',updates:16,pagedSample:sample};
api.showGeometricPhase(guest);assert.equal(env.guestPointMesh.material.size,8);assert.deepEqual(env.guestPointGeometry.attributes.position.array,sample.positions);
assert.equal(api.geometricMemoryDetails(),null);api.showGeometricPhase(observedEvent(memory()));assert.equal(env.guestPointMesh.material.size,13);
api.showGeometricPhase(guest);assert.equal(env.guestPointMesh.material.size,8);assert.equal(api.geometricMemoryDetails(),null);
api.showGeometricPhase({verified:true,scene:S.cloneScene(primary),phase:'OUTPUT',updates:1});
assert.equal(env.guestPointMesh.visible,false);assert.equal(env.guestPointGeometry.drawRange.count,0);
""")

    def test_invalid_or_unverified_register_samples_fail_before_render_publication(self):
        self.run_js(r"""
const invalid=[e=>e.registerSample.positions[1]=NaN,e=>e.registerSample.positions=new Float32Array(769),
 e=>e.registerSample.positions=new Float64Array(24),e=>e.registerSample.positions=new Float32Array(new ArrayBuffer(100),4,24),
 e=>e.registerSample.addresses=new Uint32Array(7),e=>e.registerSample.clouds[2]=9,e=>e.source='decorative-spin',
 e=>e.phase='FAKE_ROTATION',e=>e.registerSample=null,e=>{delete e.registerSample;},e=>e.virtualTransitions=NaN,e=>e.observedScalars=-1,e=>e.registerCacheBytes=-1];
if(typeof SharedArrayBuffer==='function')invalid.push(e=>e.registerSample.positions=new Float32Array(new SharedArrayBuffer(96)));
for(const corrupt of invalid){const {env,api}=renderEnvironment();api.showGeometricPhase(observedEvent(memory()));const before=env.geometricPreviewFrames,
 event=observedEvent(memory());corrupt(event);assert.throws(()=>api.showGeometricPhase(event),/GEOMETRIC_REGISTER_/);
 assert.equal(env.geometricPreviewFrames,before);assert.equal(env.geometricPreview,null);assert.equal(env.guestPointMesh.visible,false);assert.equal(env.guestPointGeometry.drawRange.count,0);
}
const {env,api}=renderEnvironment(),event=observedEvent(memory());event.verified=false;
assert.throws(()=>api.showGeometricPhase(event),/GEOMETRIC_PREVIEW_UNVERIFIED/);assert.equal(env.guestPointMesh.visible,false);
""")


if __name__=='__main__':
    unittest.main()
