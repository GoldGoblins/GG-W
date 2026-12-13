"""Bounded real CPU language workbench, atomic previews and compact model I/O.

Installed Node runs the production learner/codec with a RAM-only DOM and storage
transport. This is not a GPU, browser-rendering or disk-store benchmark.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as C from './qml/components/engine/RelationCloudLearning.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as N from './qml/components/engine/RelationCloudNeural.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
import {createLanguageWorkbench} from './qml/components/engine/RelationCloudLanguageWorkbench.js';
function harness(options={}){
 const defaults={'lang-neurons':'16','lang-updates':'1500','lang-rate':'.35','lang-budget':'10','lang-prompt':'solen ',
  'lang-length':'32','lang-model-name':'Språknät <test>','lang-service-budget':'60','lang-service-add':'16','lang-curriculum':'text'};
 Object.assign(defaults,{'omni-material':'','omni-add':'','omni-status':'','omni-model':''});
 const ids=[...Object.keys(defaults),'lang-state','lang-train-text','lang-validation-text','lang-test-text','lang-build','lang-preset',
  'lang-auto-grow','lang-train','lang-grow','lang-evaluate','lang-cancel','lang-generate','lang-output','lang-result','lang-metrics',
  'lang-save','lang-list','lang-saved','lang-load','lang-storage','lang-exercises','lang-load-curriculum','lang-service-start','lang-service-pause','lang-service-status'];
 function element(){return {value:'',checked:false,textContent:'',disabled:false,children:[],listeners:{},
  addEventListener(k,v){this.listeners[k]=v;},appendChild(v){this.children.push(v);},replaceChildren(...v){this.children=v;}};}
 const elements=new Map(ids.map(id=>[id,Object.assign(element(),{value:defaults[id]||''})]));
 for(const size of [8,16,32,64]){const e=element();e.value=String(size);elements.get('lang-neurons').children.push(e);}
 globalThis.document={getElementById:id=>elements.get(id),createElement:()=>element()};
 let busy=false,active=true,shown=null,work=null;
 const frames=[],notices=[],operations=[],live=[],storageCalls=[],files=options.files??new Map(),sceneCaptures=[],sceneRestores=[];
 const checkpointMeta=(id,value)=>id==='continuous-checkpoint'?{checkpoint:true,contentId:value.id}:{};
 const present=(model,sample)=>{
  shown={hidden:model.hidden,positions:[...model.positions],activations:[...sample.activations]};frames.push(structuredClone(shown));
  const positions=model.positions.slice(),activations=sample.activations.slice();
  if(options.badWorldNext){options.badWorldNext=false;positions[0]+=.01;}
  if(options.badActivationNext){options.badActivationNext=false;activations[0]+=.01;}
  options.onPresent?.(model,sample);return {positions,activations};
 };
 const storage=async(action,payload)=>{
  storageCalls.push({action,payload});if(options.storageGate)await options.storageGate;
  if(options.storageError)return{status:'ERROR',error:'TEST_STORE_UNAVAILABLE'};
  if(options.storageFull&&['model-save','model-checkpoint'].includes(action))return{status:'FULL',error:'MODEL_STORE_FULL'};
  if(action==='model-save'||action==='model-checkpoint'){
   const value=await unpackModel(JSON.parse(payload).file),id=action==='model-checkpoint'?'continuous-checkpoint':value.id;
   files.set(id,value);options.onStored?.(action,value);
   return{status:'PASS',id,label:value.label,kind:value.kind,bytes:value.byteLength,modelBytes:value.modelBytes,...checkpointMeta(id,value)};
  }
  if(action==='model-list')return{status:'PASS',entries:[...files].map(([id,v])=>({id,label:v.label,kind:v.kind,bytes:v.byteLength,modelBytes:v.modelBytes,...checkpointMeta(id,v)})),storageBytes:[...files.values()].reduce((s,v)=>s+v.byteLength,0)};
  if(action==='model-load'){
   const value=files.get(payload);if(!value)return{status:'ERROR',error:'TEST_MODEL_MISSING'};
   return{status:'PASS',id:payload,file:options.badFile?'AAAA':value.base64,kind:value.kind,label:value.label,bytes:value.byteLength,modelBytes:value.modelBytes,...checkpointMeta(payload,value)};
  }
  throw Error('TEST_STORAGE_ACTION_'+action);
 };
 work=createLanguageWorkbench({omni:options.omni===true,isActive:()=>active,isBusy:()=>busy,busy:v=>busy=v,present,
  clearView:()=>shown=null,notice:v=>notices.push(v),recordOperation:v=>operations.push(v),continuous:v=>live.push(v),storage,
  now:()=>options.clock?options.clock():performance.now(),
  ...(options.serviceMotion?{serviceMotion:options.serviceMotion}:{}),
  setTimer:(fn,ms)=>options.setTimer?options.setTimer(fn,ms):setTimeout(fn,ms),
  clearTimer:id=>options.clearTimer?options.clearTimer(id):clearTimeout(id),...(options.scene?{
   captureScene:()=>{options.onCapture?.();const value=S.cloneScene(options.scene);sceneCaptures.push(value.time);return value;},
   restoreScene:scene=>{if(options.rejectRestore)throw Error('TEST_SCENE_INCOMPATIBLE');options.scene=S.cloneScene(scene);sceneRestores.push(scene.time);}
  }:{})});
 const set=(id,value)=>{elements.get(id).value=String(value);};
 return{work,elements,set,options,frames,notices,operations,live,storageCalls,files,sceneCaptures,sceneRestores,busy:()=>busy,shown:()=>shown,setActive:v=>active=v};
}
const plain=m=>JSON.stringify(m);
const turn=()=>new Promise(r=>setTimeout(r,0));
const until=async predicate=>{for(let i=0;i<2000&&!predicate();i++)await turn();assert.ok(predicate(),'Expected workbench transition');};
function virtualServiceTime(){
 let clock=0,next=0;const timers=new Map();
 return{clock:()=>clock,setTimer:(fn,ms)=>{if(ms===0)return setTimeout(fn,0);const id=++next;timers.set(id,{fn,due:clock+ms});return id;},
  clearTimer:id=>{if(!timers.delete(id))clearTimeout(id);},pending:()=>timers.size,
  advance:ms=>{clock+=ms;for(const [id,t]of [...timers])if(t.due<=clock){timers.delete(id);t.fn();}}};
}
const small=async(options={})=>{const h=harness(options);h.work.setVisible(true);await h.work.api.configureLanguage({hidden:8});return h;};
const sharedScene=()=>S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),{normalize:true}),.2);
const omniScene=()=>S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2);
const readyOmni=async(options={})=>{const h=harness({omni:true,scene:omniScene(),...options});h.work.setVisible(true);await h.work.api.prepareOmni();return h;};
const writes=h=>h.storageCalls.filter(v=>v.action==='model-save'||v.action==='model-checkpoint');
const jsonState=value=>JSON.parse(JSON.stringify(value,(_,item)=>ArrayBuffer.isView(item)?Array.from(item):item));
const modelState=h=>jsonState(h.work.api.languageModel());
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudLanguageWorkbenchTests(unittest.TestCase):
    def run_js(self,source):
        value=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            capture_output=True,text=True,timeout=35)
        self.assertEqual(value.returncode,0,value.stderr[-7000:])

    def test_idle_constructs_small_fixed_context_network_without_training_or_storage(self):
        self.run_js(r"""
const h=harness(),s=h.work.status();assert.equal(s.hidden,16);assert.equal(s.context,4);assert.equal(s.steps,0);
assert.equal(h.frames.length,0);assert.equal(h.operations.length,0);assert.equal(h.storageCalls.length,0);
h.work.setVisible(true);assert.equal(h.shown().positions.length,48);assert.equal(h.shown().activations.length,16);
await new Promise(r=>setTimeout(r,10));assert.equal(h.work.status().steps,0);assert.equal(h.operations.length,0);
h.work.setVisible(false);assert.equal(h.shown(),null);assert.equal(h.work.status().hidden,16);
""")

    def test_actual_text_training_reduces_heldout_loss_and_reads_world_state(self):
        self.run_js(r"""
const h=await small(),before=plain(h.work.api.languageModel());
const result=await h.work.api.trainLanguage({updates:300,learningRate:.25,autoGrow:false});
assert.equal(result.running,false);assert.equal(result.lastReceipt.status,'PASS');assert.equal(result.steps,300);
assert.ok(result.lastReceipt.afterLoss<result.lastReceipt.beforeLoss);assert.notEqual(plain(h.work.api.languageModel()),before);
assert.equal(result.context,4);assert.equal(result.hidden,8);assert.ok(result.lastReceipt.workingBytes>0);
assert.ok(h.frames.length>2);assert.equal(h.shown().activations.length,8);assert.equal(h.busy(),false);
assert.equal(h.live.at(-1),false);assert.equal(h.operations.at(-1).kind,'language-train');assert.ok(h.operations.at(-1).cpuMs>0);
assert.equal(h.storageCalls.length,0);assert.equal(h.work.status().fileBytes,0);
""")

    def test_default_training_can_select_measured_growth_without_extending_context(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);h.elements.get('lang-auto-grow').checked=true;
const result=await h.work.api.trainLanguage({updates:1500,learningRate:.35});
assert.equal(result.running,false);assert.equal(result.context,4);assert.equal(result.vocabulary,27);
assert.ok(result.lastReceipt.afterLoss<result.lastReceipt.beforeLoss);assert.ok(result.lastReceipt.growth);
assert.equal(result.lastReceipt.growth.accepted,true);assert.equal(result.hidden,32);
assert.ok(result.lastReceipt.growth.candidateLoss+.002<result.lastReceipt.growth.controlLoss);
assert.equal(h.shown().activations.length,32);assert.ok(h.operations.at(-1).units>1500*16);
""")

    def test_hidden_limit_retains_model_and_reports_rejected_growth(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.configureLanguage({hidden:1024});
assert.equal(h.elements.get('lang-neurons').value,'1024');const before=plain(h.work.api.languageModel());
const result=await h.work.api.growLanguage({updates:1});
assert.equal(result.hidden,1024);assert.equal(result.lastReceipt.status,'LIMIT');assert.equal(result.lastReceipt.growth.accepted,false);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(result.context,4);assert.equal(h.busy(),false);
""")

    def test_generation_is_from_model_distribution_and_updates_only_rng(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainLanguage({updates:60,autoGrow:false});
const before=h.work.api.languageModel(),result=await h.work.api.generateLanguage({prompt:'solen ',length:24,seed:123});
assert.equal(result.generated.length,24);assert.equal(result.text,'solen '+result.generated);assert.equal(h.elements.get('lang-output').value,result.text);
assert.equal(result.lastReceipt.generatedTokens,24);assert.equal(result.steps,60);assert.equal(result.running,false);
const after=h.work.api.languageModel();assert.notEqual(after.rng,before.rng);after.rng=before.rng;assert.deepEqual(after,before);
assert.equal(h.shown().activations.length,8);assert.ok(h.frames.length>3);
""")

    def test_separate_test_evaluation_does_not_mutate_training_state(self):
        self.run_js(r"""
const h=await small(),before=plain(h.work.api.languageModel());
const result=await h.work.api.evaluateLanguage();assert.equal(result.status,'PASS');assert.ok(result.examples>8);
assert.ok(Number.isFinite(result.loss));assert.equal(plain(h.work.api.languageModel()),before);
assert.equal(h.work.status().lastReceipt.operation,'SLUTPROV');assert.equal(h.operations.length,0);
""")

    def test_full_test_scoring_yields_and_hidden_cancel_retains_checkpoint(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.configureLanguage({hidden:128});
const before=plain(h.work.api.languageModel()),test=L.builtinCorpus().test.repeat(100);
const pending=h.work.api.evaluateLanguage({test,budgetSeconds:10});assert.equal(h.busy(),true);
await turn();h.work.setVisible(false);const result=await pending;
assert.equal(result.status,'CANCELLED');assert.equal(plain(h.work.api.languageModel()),before);
assert.equal(h.work.status().lastReceipt,null);assert.equal(h.shown(),null);assert.equal(h.busy(),false);
""")

    def test_cancelled_work_and_hidden_preview_restore_the_prior_checkpoint(self):
        self.run_js(r"""
const h=await small(),before=plain(h.work.api.languageModel());
const pending=h.work.api.trainLanguage({updates:2000,autoGrow:false});await turn();
h.work.setVisible(false);const result=await pending;
assert.equal(result.status,'CANCELLED');assert.equal(plain(h.work.api.languageModel()),before);
assert.equal(h.shown(),null);assert.equal(h.busy(),false);assert.equal(h.live.at(-1),false);
h.work.setVisible(true);assert.equal(h.shown().activations.length,8);
""")

    def test_bad_position_or_activation_readback_never_commits_a_candidate(self):
        self.run_js(r"""
for(const flag of ['badWorldNext','badActivationNext']){
 const h=await small(),before=plain(h.work.api.languageModel());h.options[flag]=true;
 await assert.rejects(h.work.api.trainLanguage({updates:10,autoGrow:false}),/LANGUAGE_WORLD_.*MISMATCH/);
 assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.busy(),false);assert.equal(h.shown().activations.length,8);
}
""")

    def test_invalid_budget_data_or_duplicated_splits_leave_model_intact(self):
        self.run_js(r"""
const h=await small(),before=plain(h.work.api.languageModel());
for(const options of [{updates:0},{updates:2001},{budgetSeconds:0},{budgetSeconds:31},{learningRate:0},{train:'abcabcabcabc',validation:'abcabcabcabc'}]){
 await assert.rejects(h.work.api.trainLanguage({...options,autoGrow:false}),/LANGUAGE_/);
 assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.busy(),false);
}
""")

    def test_compact_save_reset_reload_preserves_model_and_next_generated_text(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainLanguage({updates:100,autoGrow:false});
const original=h.work.api.languageModel(),saved=await h.work.api.saveLanguage('Språknät <test>');
assert.equal(saved.status,'PASS');assert.ok(saved.bytes<65536);assert.equal(h.work.status().modelFile.matchesModel,true);
const first=await h.work.api.generateLanguage({prompt:'solen ',length:20});assert.equal(h.work.status().modelFile.matchesModel,false);
await h.work.api.configureLanguage({hidden:16});assert.equal(h.work.status().hidden,16);
const listed=await h.work.api.listLanguageModels();assert.equal(listed.entries.length,1);
assert.ok(h.elements.get('lang-saved').children[0].textContent.includes('<test>'));
const restored=await h.work.api.loadLanguage(saved.id);assert.equal(restored.running,false);assert.equal(restored.hidden,8);
assert.deepEqual(h.work.api.languageModel(),original);assert.equal(h.work.status().modelFile.matchesModel,true);
const repeated=await h.work.api.generateLanguage({prompt:'solen ',length:20});assert.equal(repeated.text,first.text);
assert.equal(h.storageCalls.filter(v=>v.action==='model-save').length,1);assert.equal(h.files.size,1);
""")

    def test_shared_checkpoint_adopts_legacy_weights_without_retraining_or_overwriting_file(self):
        self.run_js(r"""
const old=await small();await old.work.api.trainLanguage({updates:20,autoGrow:false});
const legacy=old.work.api.languageModel(),saved=await old.work.api.saveLanguage('Tidigare modell');
const h=harness({scene:sharedScene()});h.work.setVisible(true);h.files.set(saved.id,old.files.get(saved.id));
const loaded=await h.work.api.loadLanguage(saved.id),bound=h.work.api.languageModel();
assert.equal(bound.schema,L.SCENE_MODEL_SCHEMA);assert.equal(bound.steps,legacy.steps);assert.equal(bound.rng,legacy.rng);assert.equal(bound.hidden,8);
for(const name of L.ARRAY_FIELDS.slice(0,5))assert.deepEqual(bound[name],legacy[name]);
assert.equal(loaded.geometryBound,true);assert.equal(loaded.modelFile.matchesModel,false);
assert.equal(h.files.get(saved.id).model.schema,L.MODEL_SCHEMA);assert.equal(h.storageCalls.filter(v=>v.action==='model-save').length,0);
const before=plain(bound),captures=h.sceneCaptures.length;h.work.setVisible(false);h.options.scene.time=.9;h.work.setVisible(true);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.sceneCaptures.length,captures);
""")

    def test_shared_operations_capture_one_frame_and_restore_bound_file_world_exactly(self):
        self.run_js(r"""
const h=await small({scene:sharedScene()}),beforeCaptures=h.sceneCaptures.length;
h.options.onPresent=()=>{h.options.scene.time+=.01;};const result=await h.work.api.trainLanguage({updates:30,autoGrow:false});
assert.equal(h.sceneCaptures.length,beforeCaptures+1);assert.equal(result.geometryBound,true);
const retained=h.work.api.languageModel(),saved=await h.work.api.saveLanguage('Samma nio klot');
assert.equal(h.sceneCaptures.length,beforeCaptures+1);assert.ok(saved.bytes<1048576);assert.ok(retained.scene.time<h.options.scene.time);
h.options.onPresent=null;h.options.scene.time=2;await h.work.api.generateLanguage({length:5});
assert.equal(h.work.api.languageModel().scene.time,2);await h.work.api.loadLanguage(saved.id);
assert.deepEqual(h.work.api.languageModel(),retained);assert.equal(h.options.scene.time,retained.scene.time);
assert.equal(h.sceneRestores.at(-1),retained.scene.time);assert.equal(h.work.status().modelFile.matchesModel,true);
""")

    def test_shared_capacity_or_incompatible_restore_rejects_without_losing_retained_model(self):
        self.run_js(r"""
const h=await small({scene:sharedScene()}),saved=await h.work.api.saveLanguage('Behåll'),before=plain(h.work.api.languageModel());
h.options.scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:8,layout:'central',distribution:'volume'}),{normalize:true}),0);
await assert.rejects(h.work.api.trainLanguage({updates:1,autoGrow:false}),/CAPACITY/);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.busy(),false);
h.options.scene=sharedScene();h.options.rejectRestore=true;
await assert.rejects(h.work.api.loadLanguage(saved.id),/TEST_SCENE_INCOMPATIBLE/);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.busy(),false);
""")

    def test_shared_service_uses_one_scene_for_all_matched_passes(self):
        self.run_js(r"""
const h=await small({scene:sharedScene()}),count=h.sceneCaptures.length;
h.options.onPresent=()=>{h.options.scene.time+=.005;};
const result=await h.work.api.startLanguageService({maxPasses:2,updates:20,minDelta:0,budgetSeconds:10});
assert.equal(h.sceneCaptures.length,count+1);assert.ok(result.service.acceptedPasses>0);assert.equal(result.geometryBound,true);
const time=h.work.api.languageModel().scene.time;assert.ok(time<h.options.scene.time);
for(const value of h.files.values())assert.equal(value.model.scene.time,time);
assert.ok(result.service.checkpoints<=2);assert.equal(h.busy(),false);
""")

    def test_swedish_service_learns_real_weights_saves_and_resumes_exactly(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);await h.work.api.configureLanguage({exerciseCorpus:true,hidden:8});
const p=L.swedishPracticeCorpus(),before=h.work.api.languageModel();
assert.equal(h.elements.get('lang-train-text').value,p.train);assert.equal(h.elements.get('lang-test-text').value,p.test);
const result=await h.work.api.startLanguageService({maxPasses:1,updates:40,budgetSeconds:10,minDelta:0,add:16});
assert.equal(result.running,false);assert.equal(result.service.running,false);assert.equal(result.service.stopReason,'PASS_LIMIT');
assert.equal(result.service.passes,1);assert.equal(result.service.acceptedPasses,1);assert.equal(result.service.checkpoints,1);
assert.equal(result.service.stage,p.stages[0].name);assert.ok(result.service.validationDelta>0);assert.ok(result.service.cpuMs>0);
assert.equal(result.context,before.context);assert.equal(result.vocabulary,before.vocab.length);assert.equal(result.steps,40);
assert.equal(h.storageCalls.filter(v=>v.action==='model-save').length,1);assert.ok(result.fileBytes<1048576);
assert.equal(result.modelFile.matchesModel,true);const retained=h.work.api.languageModel(),saved=result.modelFile.id;
await h.work.api.trainLanguage({updates:10,autoGrow:false});const continued=h.work.api.languageModel();
await h.work.api.loadLanguage(saved);assert.deepEqual(h.work.api.languageModel(),retained);
await h.work.api.trainLanguage({updates:10,autoGrow:false});assert.deepEqual(h.work.api.languageModel(),continued);
assert.ok(h.operations.some(v=>v.kind==='language-service'&&v.units>0));assert.equal(h.live.at(-1),false);
""")

    def test_service_pause_finishes_admitted_pass_and_never_resets_existing_model(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainLanguage({updates:10,autoGrow:false});const before=h.work.api.languageModel();
const pending=h.work.api.startLanguageService({updates:40,budgetSeconds:10,minDelta:0});
assert.equal(h.busy(),true);assert.equal(h.elements.get('lang-service-start').disabled,true);
const pause=h.work.api.pauseLanguageService();assert.equal(pause.service.pauseRequested,true);
const result=await pending;assert.equal(result.service.stopReason,'PAUSED');assert.equal(result.service.passes,1);
assert.equal(result.service.checkpoints,1);assert.equal(result.steps,before.steps+40);assert.equal(result.context,before.context);
assert.deepEqual(h.work.api.languageModel().vocab,before.vocab);assert.equal(result.modelFile.matchesModel,true);
assert.equal(h.busy(),false);assert.equal(h.elements.get('lang-service-pause').disabled,true);
""")

    def test_service_rejects_nonuseful_candidates_and_stops_after_two_stalls(self):
        self.run_js(r"""
const h=await small(),before=plain(h.work.api.languageModel());
const result=await h.work.api.startLanguageService({updates:20,budgetSeconds:10,minDelta:1,maxPasses:64});
assert.equal(result.service.stopReason,'NO_VALIDATION_GAIN');assert.equal(result.service.passes,2);
assert.equal(result.service.stalls,2);assert.equal(result.service.acceptedPasses,0);assert.equal(result.service.checkpoints,0);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.storageCalls.length,0);assert.equal(h.busy(),false);
""")

    def test_service_stops_at_finite_checkpoint_limit_without_deleting_files(self):
        self.run_js(r"""
const h=await small();const result=await h.work.api.startLanguageService({updates:10,budgetSeconds:30,minDelta:0,maxPasses:64,learningRate:.04});
assert.equal(result.service.stopReason,'CHECKPOINT_LIMIT');assert.equal(result.service.checkpoints,8);
assert.equal(result.service.acceptedPasses,8);assert.ok(result.service.passes<=64);assert.equal(h.files.size,8);
assert.ok(h.storageCalls.every(v=>v.action==='model-save'));assert.equal(result.modelFile.matchesModel,true);
""")

    def test_continuous_service_runs_past_old_time_pass_and_file_caps_in_one_rolling_slot(self):
        self.run_js(r"""
const h=harness();h.work.setVisible(true);
await h.work.api.configureLanguage({hidden:4,context:1,train:'aaaaaaaaaaaaaaaaaaaaaaaaaaaabbbb',
 validation:'aaaaabaaaaabaaaaabaaaaab',test:'ababbbbbbabbbbbbabbbbb'});
const manual=await h.work.api.saveLanguage('Behåll denna fil'),manualFile=h.files.get(manual.id);
let clock=0,saves=0;h.options.clock=()=>clock;
h.options.setTimer=(fn,ms)=>setTimeout(()=>{if(ms===0)clock+=3600000;fn();},ms);
h.options.onStored=action=>{assert.equal(action,'model-checkpoint');if(++saves===70)h.work.api.pauseLanguageService();};
// Ensure a regression fails promptly instead of leaving a continuous promise.
h.options.onPresent=()=>{if(h.work.status().service?.state==='WAITING')h.work.api.pauseLanguageService();};
const result=await h.work.api.startLanguageService({budgetSeconds:0,maxPasses:1,updates:1,minDelta:0,add:1,learningRate:.001});
assert.equal(result.service.stopReason,'PAUSED');assert.equal(result.service.continuous,true);
assert.equal(result.service.passes,70);assert.equal(result.service.checkpoints,70);assert.equal(result.service.acceptedPasses,70);
assert.ok(result.service.elapsedMs>=69*3600000);assert.equal(result.service.maxPasses,null);
assert.equal(result.service.updatesPerPass,1);assert.equal(result.service.passBudgetMs,30000);
assert.equal(result.service.checkpointStorage,'rolling');assert.equal(result.service.checkpointFileLimit,1);
assert.equal(h.files.size,2);assert.equal(h.files.get(manual.id),manualFile);assert.ok(result.fileBytes<1048576);
assert.equal(h.storageCalls.filter(v=>v.action==='model-checkpoint').length,70);
assert.equal(h.storageCalls.filter(v=>v.action==='model-save').length,1);assert.equal(result.modelFile.matchesModel,true);
assert.equal(result.steps,70);assert.ok(result.hidden<=74);assert.ok(result.service.workingBytes<1048576);
assert.equal(h.busy(),false);assert.equal(h.live.at(-1),false);
const exact=h.work.api.languageModel();h.options.onStored=null;h.options.onPresent=null;
await h.work.api.loadLanguage(result.modelFile.id);assert.deepEqual(h.work.api.languageModel(),exact);
""")

    def test_continuous_stalls_keep_training_varied_trials_and_only_invalid_input_waits(self):
        self.run_js(r"""
const time=virtualServiceTime(),motion=[],seeds=new Set(),rates=new Set(),options={...time,scene:sharedScene(),
 serviceMotion:(action,value)=>{motion.push([action,value]);if(action==='start')options.scene.time=12;}};
const h=await small(options),before=plain(h.work.api.languageModel());
h.options.onPresent=()=>{const s=h.work.status().service;if(s?.running){seeds.add(s.trialRng);rates.add(s.trialLearningRate);}};
const pending=h.work.api.startLanguageService({budgetSeconds:0,updates:1,minDelta:1,add:1});
await until(()=>h.work.status().service.state==='EXPLORING'&&h.work.status().service.passes>=8);
let state=h.work.status();assert.equal(state.running,true);assert.equal(state.service.running,true);
assert.equal(state.service.waitReason,'');assert.ok(state.service.passes>=8);
assert.ok(state.service.stalls>=2);assert.ok(state.service.attemptedUpdates>=state.service.passes);
assert.ok(state.service.trainedExamples>0);assert.ok(state.service.cpuMs>0);
assert.ok(state.service.explorationAttempts>=4);assert.ok(seeds.size>=4);assert.ok(rates.size>=2);
assert.equal(time.pending(),0);assert.equal(h.live.at(-1),true);
assert.deepEqual(motion,[['start',{budgetSeconds:0}]]);
assert.equal(h.elements.get('lang-train-text').disabled,false);assert.equal(h.elements.get('lang-validation-text').disabled,false);
assert.equal(h.elements.get('lang-test-text').disabled,true);
const passes=state.service.passes,updates=state.service.attemptedUpdates;
time.advance(7*3600000);await until(()=>h.work.status().service.passes>passes+2);state=h.work.status();
assert.equal(state.service.running,true);assert.ok(state.service.elapsedMs>=7*3600000);assert.ok(state.service.attemptedUpdates>updates);
assert.equal(h.storageCalls.length,0);assert.equal(plain(h.work.api.languageModel()),before);
assert.equal(h.work.api.languageModel().scene.time,.2);
// Test-only changes never reset or select continued learning.
h.set('lang-test-text','helt annan slutprovstext');time.advance(3600000);await turn();
assert.equal(h.work.status().service.sourceRevisions,0);
h.set('lang-train-text',L.builtinCorpus().train+'\nsolen lyser över huset.');
h.elements.get('lang-train-text').listeners.input();
await until(()=>h.work.status().service.sourceRevisions===1&&h.work.status().service.epochPasses>=3);
assert.equal(plain(h.work.api.languageModel()),before);
const trained=h.elements.get('lang-train-text').value;
h.set('lang-train-text',h.elements.get('lang-validation-text').value);h.elements.get('lang-train-text').listeners.input();
await until(()=>h.work.status().service.waitReason==='INVALID_TEXT');
assert.equal(h.work.status().service.state,'WAITING');assert.equal(h.work.status().service.inputError,'LANGUAGE_SPLIT_LEAK');
const held=h.work.status().service,operations=h.operations.length;
time.advance(7*3600000);await turn();await turn();
assert.equal(h.work.status().service.passes,held.passes);assert.equal(h.operations.length,operations);
assert.equal(time.pending(),1);assert.deepEqual(motion,[['start',{budgetSeconds:0}]]);
h.set('lang-train-text',trained+'\nkatten ser barnet.');h.elements.get('lang-train-text').listeners.input();
await until(()=>h.work.status().service.sourceRevisions===2&&h.work.status().service.epochPasses>=3);
assert.equal(time.pending(),0);assert.deepEqual(motion,[['start',{budgetSeconds:0}]]);
h.work.api.pauseLanguageService();const result=await pending;
assert.equal(result.service.stopReason,'PAUSED');assert.equal(result.service.running,false);assert.equal(result.running,false);
assert.equal(h.busy(),false);assert.equal(time.pending(),0);assert.equal(h.storageCalls.length,0);
assert.equal(plain(h.work.api.languageModel()),before);assert.deepEqual(motion,[['start',{budgetSeconds:0}],['stop',undefined]]);
""")

    def test_continuous_exploration_cancel_hidden_and_inactive_stop_motion_without_late_writes(self):
        self.run_js(r"""
for(const mode of ['cancel','hidden','inactive']){
 const time=virtualServiceTime(),motion=[],h=await small({...time,serviceMotion:action=>motion.push(action)}),before=plain(h.work.api.languageModel());
 const pending=h.work.api.startLanguageService({budgetSeconds:0,updates:1,minDelta:1,add:1});
 await until(()=>h.work.status().service.state==='EXPLORING'&&h.work.status().service.passes>=3);assert.equal(time.pending(),0);
 if(mode==='cancel')h.work.api.cancelLanguage();else if(mode==='hidden')h.work.setVisible(false);
 else{h.setActive(false);time.advance(1000);}
 const result=await pending;assert.equal(result.status,'CANCELLED');assert.equal(h.busy(),false);
 assert.equal(h.work.status().service.running,false);assert.equal(time.pending(),0);assert.equal(h.storageCalls.length,0);
 assert.deepEqual(motion,['start','stop']);
 const count=h.operations.length;time.advance(10*3600000);await turn();
 assert.equal(h.operations.length,count);assert.equal(plain(h.work.api.languageModel()),before);
 if(mode!=='cancel')assert.equal(h.shown(),null);
}
""")

    def test_continuous_full_store_waits_and_storage_error_never_falls_back_to_new_files(self):
        self.run_js(r"""
const time=virtualServiceTime(),h=await small(time),before=plain(h.work.api.languageModel());
h.options.storageFull=true;const pending=h.work.api.startLanguageService({budgetSeconds:0,updates:20,minDelta:0});
await until(()=>h.work.status().service.state==='WAITING');
assert.equal(h.work.status().service.waitReason,'STORE_FULL');assert.equal(h.storageCalls.length,1);
assert.equal(h.storageCalls[0].action,'model-checkpoint');assert.equal(plain(h.work.api.languageModel()),before);
time.advance(5*3600000);await turn();assert.equal(h.storageCalls.length,1);assert.equal(h.files.size,0);
h.work.api.pauseLanguageService();assert.equal((await pending).service.stopReason,'PAUSED');assert.equal(time.pending(),0);
const bad=await small();bad.options.storageError=true;
await assert.rejects(bad.work.api.startLanguageService({budgetSeconds:0,updates:20,minDelta:0}),/TEST_STORE_UNAVAILABLE/);
assert.equal(bad.storageCalls.length,1);assert.equal(bad.storageCalls[0].action,'model-checkpoint');
assert.equal(bad.files.size,0);assert.equal(bad.busy(),false);assert.equal(bad.work.status().service.stopReason,'ERROR');
""")

    def test_continuous_uncertain_checkpoint_waits_without_retry_or_late_model_commit(self):
        self.run_js(r"""
const time=virtualServiceTime(),h=await small(time),before=plain(h.work.api.languageModel());let release;
h.options.storageGate=new Promise(r=>release=r);
const pending=h.work.api.startLanguageService({budgetSeconds:0,updates:20,minDelta:0});
await until(()=>h.storageCalls.some(v=>v.action==='model-checkpoint'));assert.equal(time.pending(),1);
time.advance(30001);await until(()=>h.work.status().service.state==='WAITING');
assert.equal(h.work.status().service.waitReason,'CHECKPOINT_TIMEOUT');assert.equal(h.work.status().service.running,true);
assert.equal(h.work.status().service.checkpointUncertain,true);assert.equal(h.work.status().service.checkpoints,0);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.work.status().modelFile,null);
h.set('lang-train-text',L.builtinCorpus().train+'\nkatten sover nära huset.');h.elements.get('lang-train-text').listeners.input();
await turn();time.advance(2*3600000);await turn();assert.equal(h.storageCalls.length,1);
release();await turn();await turn();assert.equal(h.files.size,1);assert.equal(plain(h.work.api.languageModel()),before);
assert.equal(h.work.status().modelFile,null);assert.equal(h.storageCalls.length,1);
h.work.api.pauseLanguageService();const result=await pending;
assert.equal(result.service.stopReason,'PAUSED');assert.equal(h.busy(),false);assert.equal(time.pending(),0);
""")

    def test_curriculum_selection_is_inert_and_explicit_load_build_restores_compact_models(self):
        self.run_js(r"""
const h=await small();await h.work.api.trainLanguage({updates:10,autoGrow:false});
const original=plain(h.work.api.languageModel());h.set('lang-curriculum','logic');
assert.equal(h.work.status().curriculum,'text');assert.equal(plain(h.work.api.languageModel()),original);
h.elements.get('lang-load-curriculum').listeners.click();await until(()=>!h.busy());
assert.equal(h.work.status().curriculum,'logic');assert.equal(h.work.status().steps,0);
assert.deepEqual(JSON.parse(h.elements.get('lang-train-text').value.split('\n')[0]).input.length,4);
assert.equal(h.elements.get('lang-generate').textContent,'LÖS UPPGIFT');assert.equal(h.elements.get('lang-length').disabled,true);
const result=await h.work.api.trainLanguage({updates:300,learningRate:.2,autoGrow:false});
assert.equal(result.curriculum,'logic');assert.equal(result.steps,300);assert.ok(result.lastReceipt.afterLoss<result.lastReceipt.beforeLoss);
const retained=h.work.api.languageModel(),saved=await h.work.api.saveLanguage('Logik');assert.ok(saved.bytes<65536);
await h.work.api.loadLanguageCurriculum('text');assert.equal(h.work.status().curriculum,'text');
const loaded=await h.work.api.loadLanguage(saved.id);assert.equal(loaded.curriculum,'logic');
assert.deepEqual(h.work.api.languageModel(),retained);assert.equal(h.elements.get('lang-curriculum').value,'logic');
assert.equal(h.elements.get('lang-train-text').value,C.curriculum('logic').train);
assert.equal(Object.hasOwn(retained,'curriculum'),false);
const test=await h.work.api.evaluateLanguage();assert.equal(test.examples,9);assert.ok(Number.isFinite(test.loss));
assert.deepEqual(h.work.api.languageModel(),retained);
for(const mode of ['relations','mixed']){
 const configured=await h.work.api.loadLanguageCurriculum(mode);assert.equal(configured.curriculum,mode);
 assert.equal(configured.steps,0);assert.equal(configured.context,4);assert.ok(configured.vocabulary<=64);
}
""")

    def test_structured_single_answer_uses_actual_forward_distribution_and_keeps_model_unchanged(self):
        self.run_js(r"""
const h=await small();await h.work.api.loadLanguageCurriculum('logic');
await h.work.api.trainLanguage({updates:100,autoGrow:false});
const saved=await h.work.api.saveLanguage('Behåll'),before=plain(h.work.api.languageModel()),input=['X','0','1','1'];
const model=h.work.api.languageModel();for(const name of L.ARRAY_FIELDS)model[name]=Float32Array.from(model[name]);
const expected=L.forward(model,C.encodeInput(input,model));
const predicted=await h.work.api.predictLearning(input);assert.equal(predicted.answer,expected.next);
assert.equal(predicted.confidence,expected.probabilities[model.vocab.indexOf(expected.next)]);
assert.equal(predicted.status,'PASS');assert.deepEqual(predicted.input,input);assert.equal(predicted.lastReceipt.operation,'UPPGIFT');
assert.equal(JSON.parse(h.elements.get('lang-output').value).target,predicted.answer);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.work.status().modelFile.id,saved.id);
assert.equal(h.work.status().modelFile.matchesModel,true);
const generated=await h.work.api.generateLanguage({prompt:JSON.stringify(input)});assert.equal(generated.answer,predicted.answer);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.operations.at(-1).kind,'language-predict');
for(const value of ['not JSON',' '.repeat(4097),['X','0','1'],['X','0','1','Ж']]){
 await assert.rejects(h.work.api.predictLearning(value),/LEARNING_/);assert.equal(plain(h.work.api.languageModel()),before);
}
""")

    def test_structured_continuous_rows_keep_learning_and_accept_new_examples_without_rebuild(self):
        self.run_js(r"""
const time=virtualServiceTime(),h=await small(time);await h.work.api.loadLanguageCurriculum('logic');
await h.work.api.trainLanguage({updates:20,autoGrow:false});const before=plain(h.work.api.languageModel());
const pending=h.work.api.startLanguageService({budgetSeconds:0,updates:1,minDelta:1,add:1});
await until(()=>h.work.status().service.state==='EXPLORING'&&h.work.status().service.passes>=4);assert.equal(h.work.status().curriculum,'logic');
assert.equal(h.work.status().service.stage,'Logik');const lines=h.elements.get('lang-train-text').value.split('\n');
const first=JSON.parse(lines[0]);first.target=first.target==='0'?'1':'0';lines[0]=JSON.stringify(first);
h.set('lang-train-text',lines.join('\n'));h.elements.get('lang-train-text').listeners.input();
await until(()=>h.work.status().service.sourceRevisions===1&&h.work.status().service.epochPasses>=3);
assert.equal(h.work.status().service.sourceRevisions,1);assert.equal(plain(h.work.api.languageModel()),before);
h.work.api.pauseLanguageService();assert.equal((await pending).service.stopReason,'PAUSED');assert.equal(time.pending(),0);
""")

    def test_service_full_store_retains_prior_checkpoint_and_never_retries(self):
        self.run_js(r"""
const h=await small(),saved=await h.work.api.saveLanguage('Tidigare'),before=plain(h.work.api.languageModel());
h.options.storageFull=true;const result=await h.work.api.startLanguageService({updates:20,budgetSeconds:10,minDelta:0});
assert.equal(result.service.stopReason,'STORE_FULL');assert.equal(result.service.checkpoints,0);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(result.modelFile.id,saved.id);
assert.equal(h.storageCalls.filter(v=>v.action==='model-save').length,2);assert.equal(h.files.size,1);
assert.equal(h.busy(),false);
""")

    def test_service_cancel_hidden_or_inactive_drops_only_working_candidate(self):
        self.run_js(r"""
for(const mode of ['cancel','hidden','inactive']){
 const h=await small(),before=plain(h.work.api.languageModel());
 const pending=h.work.api.startLanguageService({updates:200,budgetSeconds:10});await turn();
 if(mode==='cancel')h.work.api.cancelLanguage();else if(mode==='hidden')h.work.setVisible(false);else h.setActive(false);
 assert.equal((await pending).status,'CANCELLED');assert.equal(plain(h.work.api.languageModel()),before);
 assert.equal(h.storageCalls.length,0);assert.equal(h.busy(),false);assert.equal(h.work.status().service.running,false);
 if(mode!=='cancel')assert.equal(h.shown(),null);
}
""")

    def test_service_deadline_and_options_bounds_preserve_previous_model(self):
        self.run_js(r"""
const h=await small(),before=plain(h.work.api.languageModel());
for(const options of [{budgetSeconds:-1},{budgetSeconds:601},{maxPasses:65},{updates:201},{add:65},{minDelta:-1}]){
 await assert.rejects(h.work.api.startLanguageService(options),/LANGUAGE_/);assert.equal(h.busy(),false);
}
let clock=0;h.options.clock=()=>{clock+=600;return clock;};
const result=await h.work.api.startLanguageService({budgetSeconds:1});
assert.equal(result.service.stopReason,'BUDGET');assert.equal(result.service.passes,0);assert.equal(result.service.checkpoints,0);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.storageCalls.length,0);
""")

    def test_service_withheld_storage_reply_cancel_releases_busy_and_ignores_late_write(self):
        self.run_js(r"""
const h=await small(),before=plain(h.work.api.languageModel());let release;h.options.storageGate=new Promise(r=>release=r);
const pending=h.work.api.startLanguageService({updates:20,budgetSeconds:10,minDelta:0});
while(!h.storageCalls.some(v=>v.action==='model-save'))await turn();h.work.api.cancelLanguage();
const result=await pending;assert.equal(result.status,'CANCELLED');assert.equal(h.busy(),false);
assert.equal(h.work.status().service.checkpointUncertain,true);assert.equal(plain(h.work.api.languageModel()),before);
release();await turn();await turn();assert.equal(plain(h.work.api.languageModel()),before);
assert.equal(h.work.status().modelFile,null);assert.equal(h.files.size,1);assert.equal(h.storageCalls.length,1);
""")

    def test_service_late_storage_reply_cannot_commit_beyond_its_deadline(self):
        self.run_js(r"""
const h=await small(),before=plain(h.work.api.languageModel());let clock=0,release;
h.options.clock=()=>clock;h.options.storageGate=new Promise(r=>release=r);
const pending=h.work.api.startLanguageService({updates:20,budgetSeconds:1,minDelta:0});
while(!h.storageCalls.some(v=>v.action==='model-save'))await turn();clock=1001;release();
const result=await pending;assert.equal(result.service.stopReason,'CHECKPOINT_TIMEOUT');assert.equal(result.service.checkpoints,0);
assert.equal(result.service.checkpointUncertain,true);assert.equal(plain(h.work.api.languageModel()),before);
assert.equal(h.work.status().modelFile,null);assert.equal(h.busy(),false);assert.equal(h.storageCalls.length,1);
""")

    def test_missing_optional_new_controls_preserve_cached_page_boot(self):
        self.run_js(r"""
const h=harness(),original=document.getElementById;
document.getElementById=id=>id.startsWith('lang-service-')||id==='lang-exercises'?null:original(id);
const cached=createLanguageWorkbench({isActive:()=>true,isBusy:()=>false,busy:()=>{},
 present:(m,s)=>({positions:m.positions.slice(),activations:s.activations.slice()}),clearView:()=>{}});
cached.setVisible(true);assert.equal(cached.status().hidden,16);assert.equal(cached.status().running,false);
""")

    def test_failed_or_hidden_load_and_save_reserve_busy_and_preserve_model(self):
        self.run_js(r"""
const h=await small(),saved=await h.work.api.saveLanguage('A'),before=plain(h.work.api.languageModel());
h.options.badFile=true;await assert.rejects(h.work.api.loadLanguage(saved.id),/MODEL_/);
assert.equal(plain(h.work.api.languageModel()),before);h.options.badFile=false;
let release;h.options.storageGate=new Promise(r=>release=r);
const pending=h.work.api.loadLanguage(saved.id);assert.equal(h.busy(),true);assert.equal(h.elements.get('lang-train').disabled,true);
await assert.rejects(h.work.api.configureLanguage({hidden:32}),/LANGUAGE_WORK_ALREADY_RUNNING/);
h.work.setVisible(false);release();assert.equal((await pending).status,'CANCELLED');
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.busy(),false);assert.equal(h.shown(),null);
""")
    def test_service_motion_cleanup_covers_finite_failure_and_cancel_before_admission(self):
        self.run_js(r"""
const motion=[],h=await small({serviceMotion:(action,value)=>motion.push([action,value])});
await h.work.api.startLanguageService({budgetSeconds:10,maxPasses:1,updates:1,minDelta:1});
assert.deepEqual(motion,[['start',{budgetSeconds:10}],['stop',undefined]]);
const failedMotion=[],bad=await small({serviceMotion:action=>{failedMotion.push(action);if(action==='start')throw Error('TEST_MOTION_START_FAILED');}});
await assert.rejects(bad.work.api.startLanguageService({budgetSeconds:0,updates:1}),/TEST_MOTION_START_FAILED/);
assert.deepEqual(failedMotion,['start','stop']);assert.equal(bad.busy(),false);assert.equal(bad.work.status().service.stopReason,'ERROR');
const storageMotion=[],storage=await small({serviceMotion:action=>storageMotion.push(action)});storage.options.storageError=true;
await assert.rejects(storage.work.api.startLanguageService({budgetSeconds:0,updates:20,minDelta:0}),/TEST_STORE_UNAVAILABLE/);
assert.deepEqual(storageMotion,['start','stop']);assert.equal(storage.busy(),false);
const lateMotion=[],late=await small({scene:sharedScene(),serviceMotion:action=>lateMotion.push(action)});
late.options.onCapture=()=>late.work.api.cancelLanguage();
const result=await late.work.api.startLanguageService({budgetSeconds:0,updates:1});
assert.equal(result.status,'CANCELLED');assert.deepEqual(lateMotion,[]);assert.equal(late.busy(),false);
""")

    def test_continuous_partial_pass_budget_keeps_attempting_real_updates_until_pause(self):
        self.run_js(r"""
const h=await small(),before=plain(h.work.api.languageModel()),nativePerformance=globalThis.performance;let stamp=0;
try{
 globalThis.performance={now:()=>stamp};
 // Let the actual gradient update finish, then expire that pass's score
 // budget. The clock is a deterministic fixture, not a timing measurement.
 h.options.onPresent=(candidate)=>{if(h.work.status().service?.running&&candidate.steps>0)stamp+=30001;};
 const pending=h.work.api.startLanguageService({budgetSeconds:0,updates:1,minDelta:1,add:1});
 await until(()=>h.work.status().service.passes>=5);
 const state=h.work.status().service;
 assert.equal(state.running,true);assert.equal(state.state,'EXPLORING');assert.equal(state.waitReason,'');
 assert.ok(state.attemptedUpdates>=5);assert.ok(state.trainedExamples>0);assert.equal(state.checkpoints,0);
 assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.storageCalls.length,0);
 h.work.api.pauseLanguageService();const result=await pending;
 assert.equal(result.service.stopReason,'PAUSED');assert.equal(h.busy(),false);
}finally{globalThis.performance=nativePerformance;}
""")

    def test_structured_preview_uses_typed_input_and_evaluation_preserves_moving_scene_checkpoint(self):
        self.run_js(r"""
const h=await small({scene:sharedScene()});await h.work.api.loadLanguageCurriculum('logic');
const typed=()=>{const m=h.work.api.languageModel();for(const key of L.ARRAY_FIELDS)m[key]=Float32Array.from(m[key]);
 for(const key of S.GEOMETRY_ARRAY_FIELDS)m.scene.geometry[key]=Float32Array.from(m.scene.geometry[key]);return m;};
const input=['X','0','1','1'];h.set('lang-prompt',JSON.stringify(input));h.work.setVisible(true);
assert.deepEqual(h.shown().activations,Array.from(L.snapshot(typed(),C.encodeInput(input,typed())).activations));
await h.work.api.trainLanguage({updates:10,autoGrow:false});
assert.deepEqual(h.shown().activations,Array.from(L.snapshot(typed(),C.encodeInput(input,typed())).activations));
await h.work.api.saveLanguage('Behåll provramen');const before=plain(h.work.api.languageModel()),captures=h.sceneCaptures.length;
h.options.scene.time=12;h.options.scene.geometry.cloudSpin[0]+=.01;
const tested=await h.work.api.evaluateLanguage();assert.equal(tested.status,'PASS');
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.sceneCaptures.length,captures);
assert.equal(h.work.status().modelFile.matchesModel,true);
h.set('lang-prompt','incomplete JSON');h.work.setVisible(false);h.work.setVisible(true);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.shown().activations.length,typed().hidden);
await assert.rejects(h.work.api.predictLearning(),/LEARNING_INPUT_JSON/);
assert.equal(plain(h.work.api.languageModel()),before);
""")


    def test_one_omni_model_accumulates_material_and_reloads_exact_parameters_and_replay(self):
        self.run_js(r"""
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2);
const h=harness({omni:true,scene});h.work.setVisible(true);await h.work.api.prepareOmni();
const first=plain(h.work.api.languageModel());assert.equal(h.work.status().curriculum,'omni');
assert.equal(h.work.status().omni.revision,0);assert.equal(h.files.size,1);
await h.work.api.addOmniMaterial('kobolt leder ström. mars har två månar.');
assert.equal(plain(h.work.api.languageModel()),first,'adding data must not replace the learned network');
assert.equal(h.work.status().omni.revision,1);
const learned=await h.work.api.startLanguageService({budgetSeconds:5,updates:20,maxPasses:2,minDelta:0,add:4});
assert.ok(learned.steps>0);assert.ok(learned.hidden>=16);assert.equal(h.files.size,1);
const model=plain(h.work.api.languageModel()),session=plain(h.work.api.omniSession());
assert.equal(h.files.get('continuous-checkpoint').learningState.revision,1);
const fresh=harness({omni:true,scene,files:h.files});fresh.work.setVisible(true);await fresh.work.api.resumeOmni();
assert.deepEqual(JSON.parse(plain(fresh.work.api.languageModel())),JSON.parse(model));assert.deepEqual(fresh.work.api.omniSession(),JSON.parse(session));
assert.equal(fresh.work.status().omni.resumed,true);
const steps=fresh.work.status().steps;
await fresh.work.api.startLanguageService({budgetSeconds:5,updates:10,maxPasses:1,minDelta:0,add:4});
assert.ok(fresh.work.status().steps>=steps);assert.equal(fresh.work.status().omni.revision,1);
""")

    def test_omni_feed_queues_at_pass_boundary_without_resetting_running_model(self):
        self.run_js(r"""
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),0);
const h=harness({omni:true,scene});h.work.setVisible(true);await h.work.api.prepareOmni();
const pending=h.work.api.startLanguageService({budgetSeconds:0,updates:2,minDelta:1,add:1});
await until(()=>h.work.status().service?.passes>=2);
const before=plain(h.work.api.languageModel());
const queued=await h.work.api.addOmniMaterial('{"input":["f","3","2","_"],"target":"6"}');
assert.equal(queued.status,'QUEUED');await until(()=>h.work.status().omni.revision===1);
assert.equal(plain(h.work.api.languageModel()),before);assert.equal(h.work.status().service.running,true);
h.work.api.pauseLanguageService();await pending;
assert.equal(h.work.api.omniSession().materials.length,1);assert.equal(h.files.size,1);
assert.equal(h.files.get('continuous-checkpoint').learningState.revision,1);
""")

    def test_existing_trained_network_is_adopted_with_symbol_growth_without_parameter_reset(self):
        self.run_js(r"""
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2);
const old=harness({scene});old.work.setVisible(true);await old.work.api.configureLanguage({curriculum:'mixed',hidden:16});
await old.work.api.trainLanguage({updates:20,budgetSeconds:5,autoGrow:false});
const saved=await old.work.api.saveLanguage('Tidigare nät'),entry=old.files.get(saved.id),before=L.cloneModel(entry.model);
old.files.set('continuous-checkpoint',entry);
const fresh=harness({omni:true,scene,files:old.files});fresh.work.setVisible(true);await fresh.work.api.prepareOmni();
const packed=fresh.files.get('continuous-checkpoint'),after=packed.model;
assert.equal(after.steps,before.steps);assert.equal(after.rng,before.rng);assert.equal(after.hidden,before.hidden);
assert.ok(after.vocab.length>before.vocab.length);assert.equal(after.scene.roles.baseVocab,before.vocab.length);
for(const key of ['input','hiddenBias','generator','positions','velocities'])assert.deepEqual(after[key],before[key]);
assert.deepEqual(after.output.slice(0,before.output.length),before.output);assert.deepEqual(after.outputBias.slice(0,before.outputBias.length),before.outputBias);
assert.deepEqual(L.forward(after,'X011').logits.slice(0,before.vocab.length),L.forward(before,'X011').logits);
assert.equal(packed.learningState.revision,0);assert.ok(fresh.files.has(saved.id),'manual original is retained');
""")


    def test_omni_add_requires_verified_recovery_before_replacing_a_saved_checkpoint(self):
        self.run_js(r"""
const seed=await readyOmni();await seed.work.api.addOmniMaterial('kobolt leder ström.');
const checkpoint=seed.files.get('continuous-checkpoint').base64,savedModel=modelState(seed);
const h=harness({omni:true,scene:omniScene(),files:seed.files,storageError:true});h.work.setVisible(true);
await assert.rejects(h.work.api.resumeOmni(),/TEST_STORE_UNAVAILABLE/);
await assert.rejects(h.work.api.addOmniMaterial('mars har två månar.'),/TEST_STORE_UNAVAILABLE/);
assert.equal(h.work.status().omni.resumed,false);assert.equal(h.busy(),false);assert.equal(writes(h).length,0);
assert.equal(h.files.get('continuous-checkpoint').base64,checkpoint);
h.options.storageError=false;await h.work.api.addOmniMaterial('mars har två månar.');
assert.equal(h.work.status().omni.resumed,true);assert.equal(h.work.status().omni.revision,2);
assert.deepEqual(modelState(h),savedModel,'recovery and feed preserve the learned parameters');
assert.equal(writes(h).length,1);assert.deepEqual(h.files.get('continuous-checkpoint').learningState,h.work.api.omniSession());
""")

    def test_cancelled_omni_startup_reads_release_busy_and_late_responses_cannot_commit(self):
        self.run_js(r"""
const seed=await readyOmni(),file=seed.files.get('continuous-checkpoint').base64;
const h=harness({omni:true,scene:omniScene(),files:seed.files});h.work.setVisible(true);
const before=modelState(h);let release;h.options.storageGate=new Promise(r=>release=r);
const resume=h.work.api.resumeOmni();await until(()=>h.storageCalls.some(v=>v.action==='model-list'));
assert.equal(h.busy(),true);h.work.api.cancelLanguage();await resume;
assert.equal(h.busy(),false);assert.equal(h.work.status().omni.resumed,false);assert.equal(h.work.status().omni.saveUncertain,false);
assert.deepEqual(modelState(h),before);
// Add must retry a verified read, rather than treating cancelled discovery as an empty store.
const adding=h.work.api.addOmniMaterial('vatten fryser vid kyla.');
const rejected=assert.rejects(adding,/LANGUAGE_CANCELLED/);
await until(()=>h.storageCalls.filter(v=>v.action==='model-list').length===2);
assert.equal(writes(h).length,0);h.work.api.cancelLanguage();await rejected;
assert.equal(h.busy(),false);release();await turn();await turn();
assert.equal(h.work.status().omni.resumed,false);assert.equal(h.work.status().omni.saveUncertain,false);
assert.deepEqual(modelState(h),before);assert.equal(h.files.get('continuous-checkpoint').base64,file);assert.equal(writes(h).length,0);
h.options.storageGate=null;await h.work.api.addOmniMaterial('vatten fryser vid kyla.');
assert.equal(h.work.status().omni.resumed,true);assert.equal(h.work.status().omni.revision,1);assert.equal(writes(h).length,1);
""")

    def test_omni_startup_read_timeout_preserves_checkpoint_without_write_uncertainty(self):
        self.run_js(r"""
const seed=await readyOmni(),file=seed.files.get('continuous-checkpoint').base64,t=virtualServiceTime();
const h=harness({omni:true,scene:omniScene(),files:seed.files,...t});h.work.setVisible(true);
let release;h.options.storageGate=new Promise(r=>release=r);
const pending=h.work.api.resumeOmni(),rejected=assert.rejects(pending,/LANGUAGE_MODEL_STORAGE_TIMEOUT/);
await until(()=>h.storageCalls.some(v=>v.action==='model-list'));t.advance(30000);await rejected;
assert.equal(h.busy(),false);assert.equal(h.work.status().omni.resumed,false);assert.equal(h.work.status().omni.saveUncertain,false);
assert.equal(writes(h).length,0);release();await turn();await turn();
assert.equal(h.work.status().omni.resumed,false);assert.equal(h.files.get('continuous-checkpoint').base64,file);
""")

    def test_partial_json_preview_does_not_split_persisted_omni_replay_from_the_live_model(self):
        self.run_js(r"""
const h=await readyOmni(),before=modelState(h);h.set('lang-prompt','["x",');
h.set('omni-material','järn är en metall.');
const result=await h.work.api.addOmniMaterial();assert.equal(result.status,'PASS');
assert.deepEqual(modelState(h),before);assert.equal(h.elements.get('omni-material').value,'');
const file=h.files.get('continuous-checkpoint');assert.deepEqual(file.learningState,h.work.api.omniSession());
assert.deepEqual(jsonState(file.model),modelState(h));assert.equal(file.learningState.revision,1);
// A presentation mismatch is rejected before any replacement is admitted.
const previousFile=file.base64,previousSession=h.work.api.omniSession(),writeCount=writes(h).length;
h.options.badWorldNext=true;
await assert.rejects(h.work.api.addOmniMaterial('syre finns i luften.'),/LANGUAGE_/);
assert.equal(writes(h).length,writeCount);assert.equal(h.files.get('continuous-checkpoint').base64,previousFile);
assert.deepEqual(h.work.api.omniSession(),previousSession);assert.deepEqual(modelState(h),before);
""")

    def test_unsupported_ternary_checkpoint_is_preserved_instead_of_silently_replaced(self):
        self.run_js(r"""
const packed=await packModel(N.createModel(8),{label:'Tidigare ternärt minne'}),entry=await unpackModel(packed.bytes);
const h=harness({omni:true,scene:omniScene(),files:new Map([['continuous-checkpoint',entry]])});h.work.setVisible(true);
const before=modelState(h);
for(const attempt of [()=>h.work.api.resumeOmni(),()=>h.work.api.prepareOmni(),()=>h.work.api.addOmniMaterial('ny kunskap.')]){
 await assert.rejects(attempt(),/OMNI_UNSUPPORTED_CHECKPOINT_PRESERVED/);
 assert.equal(h.work.status().omni.resumed,false);assert.equal(h.busy(),false);
 assert.equal(writes(h).length,0);assert.equal(h.files.get('continuous-checkpoint').base64,entry.base64);
 assert.deepEqual(modelState(h),before);
}
""")

    def test_cancelled_omni_queue_is_folded_once_by_idle_add_and_not_replayed_on_restart(self):
        self.run_js(r"""
const held=new Map();let serial=0;
const h=await readyOmni({setTimer:(fn,ms)=>{if(ms===0){const id='held-'+ ++serial;held.set(id,fn);return id;}return setTimeout(fn,ms);},
 clearTimer:id=>{if(!held.delete(id))clearTimeout(id);}}),before=modelState(h);
const service=h.work.api.startLanguageService({budgetSeconds:0,updates:1,minDelta:1,add:1});
await until(()=>held.size===1);
h.set('omni-material','kobolt leder ström.');const queued=h.work.api.addOmniMaterial();h.work.api.cancelLanguage();
assert.equal((await queued).status,'QUEUED');assert.equal((await service).status,'CANCELLED');
assert.equal(h.work.status().omni.pending,1);assert.equal(h.work.status().omni.revision,0);
assert.equal(h.elements.get('omni-material').value,'kobolt leder ström.');
await h.work.api.addOmniMaterial('mars har två månar.');
assert.equal(h.work.status().omni.pending,0);assert.equal(h.work.status().omni.revision,2);
assert.deepEqual(h.work.api.omniSession().materials.map(v=>v.value),['kobolt leder ström.','mars har två månar.']);
assert.deepEqual(modelState(h),before);const session=h.work.api.omniSession(),count=writes(h).length;
const restarted=h.work.api.startLanguageService({budgetSeconds:0,updates:1,minDelta:1,add:1});
await until(()=>held.size===1);h.work.api.pauseLanguageService();await restarted;
assert.deepEqual(h.work.api.omniSession(),session);assert.equal(writes(h).length,count);
assert.deepEqual(h.files.get('continuous-checkpoint').learningState,session);assert.equal(h.work.status().omni.pending,0);
""")

    def test_manual_omni_pause_flushes_visible_queued_material_before_service_completion(self):
        self.run_js(r"""
const held=new Map();let serial=0;
const h=await readyOmni({setTimer:(fn,ms)=>{if(ms===0){const id='held-'+ ++serial;held.set(id,fn);return id;}return setTimeout(fn,ms);},
 clearTimer:id=>{if(!held.delete(id))clearTimeout(id);}}),before=modelState(h);
const service=h.work.api.startLanguageService({budgetSeconds:0,updates:1,minDelta:1,add:1});await until(()=>held.size===1);
let release;h.options.storageGate=new Promise(r=>release=r);const count=writes(h).length;
h.set('omni-material','månen kretsar kring jorden.');const queued=h.work.api.addOmniMaterial();h.work.api.pauseLanguageService();
assert.equal((await queued).status,'QUEUED');
try{
 await until(()=>writes(h).length===count+1);
 assert.equal(h.work.status().service.running,true);assert.equal(h.busy(),true);assert.equal(h.work.status().omni.revision,0);
 assert.equal(h.elements.get('omni-material').value,'månen kretsar kring jorden.');
 release();const result=await service;assert.equal(result.service.stopReason,'PAUSED');
 assert.equal(h.busy(),false);assert.equal(h.work.status().omni.pending,0);assert.equal(h.work.status().omni.revision,1);
 assert.equal(h.elements.get('omni-material').value,'');assert.deepEqual(modelState(h),before);
 assert.deepEqual(h.files.get('continuous-checkpoint').learningState,h.work.api.omniSession());
}finally{release();h.work.api.cancelLanguage();await service;}
""")

    def test_verified_manual_recovery_remains_selected_when_omni_prepares_next_start(self):
        self.run_js(r"""
const seed=await readyOmni(),old=seed.files.get('continuous-checkpoint');
await seed.work.api.trainLanguage({updates:20,budgetSeconds:5,autoGrow:false});
const manual=await seed.work.api.saveLanguage('Manuell återställningspunkt'),wanted=modelState(seed);
assert.ok(wanted.steps>old.model.steps);
const h=harness({omni:true,scene:omniScene(),files:seed.files,storageError:true});h.work.setVisible(true);
await assert.rejects(h.work.api.resumeOmni(),/TEST_STORE_UNAVAILABLE/);h.options.storageError=false;
const loaded=await h.work.api.loadLanguage(manual.id);assert.equal(loaded.status,'PASS');
assert.equal(h.work.status().omni.resumed,true);assert.deepEqual(modelState(h),wanted);
const calls=h.storageCalls.length;await h.work.api.prepareOmni();
assert.deepEqual(modelState(h),wanted);assert.equal(h.storageCalls.slice(calls).filter(v=>v.action==='model-load'||v.action==='model-list').length,0);
assert.deepEqual(jsonState(h.files.get('continuous-checkpoint').model),wanted);
assert.ok(h.files.has(manual.id),'manual recovery file is retained');
""")


if __name__=='__main__':unittest.main()
