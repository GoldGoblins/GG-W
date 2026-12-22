"""Real coordinate-core lifecycle, bounded rehearsal and atomic checkpoints.

Installed Node runs the production machine and codec. A RAM-only DOM/transport
isolates lifecycle failures; this is not a GPU, rendering or native-disk test.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as Geo from './qml/components/engine/RelationCloudGeometry.js';
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
import * as SharedPaged from './qml/components/engine/RelationCloudPagedGeometry.js';
import * as SharedKernel from './qml/components/engine/RelationCloudCausalLanguage.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
import {createGeometricWorkbench} from './qml/components/engine/RelationCloudGeometricWorkbench.js';
const turn=()=>new Promise(resolve=>setTimeout(resolve,0));
const canonical=value=>ArrayBuffer.isView(value)?Array.from(value):Array.isArray(value)?value.map(canonical):value&&typeof value==='object'?Object.fromEntries(Object.keys(value).sort().map(key=>[key,canonical(value[key])])):value;
const plain=value=>JSON.stringify(canonical(value));
function deferred(){let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};}
async function until(predicate,seconds=10){const deadline=performance.now()+seconds*1000;while(!predicate()&&performance.now()<deadline)await turn();assert.ok(predicate(),'Expected workbench transition');}
function scene(pointsPerCloud=256){return S.captureScene(Geo.createGeometry(cloud({clouds:9,pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true}),.2);}
async function controlledFactory(trainBody,growthBody='return await core.growCandidateAsync(...args);',policySource=null,extraExports='',omniSource=null,testApi=''){
 // Only test scheduling is wrapped. The numerical machine, dataset and codec
 // stay real; no fake score, weights or model state enter these regressions.
 const coreUrl=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url).href;
 const wbUrl=new URL('./qml/components/engine/RelationCloudGeometricWorkbench.js',import.meta.url);
 const shim='import assert from "node:assert/strict";import * as core from '+JSON.stringify(coreUrl)+';export * from '+JSON.stringify(coreUrl)+';'
  +'export async function trainAsync(...args){'+trainBody+'}'
  +'export async function growCandidateAsync(...args){'+growthBody+'}'+extraExports;
 const shimUrl='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
 let source=await readFile(wbUrl,'utf8');source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,wbUrl).href));
 source=source.replace('import * as G from '+JSON.stringify(coreUrl)+';','import * as G from '+JSON.stringify(shimUrl)+';');
 if(omniSource!==null){const omniUrl=new URL('./RelationCloudOmni.js',wbUrl).href;
  source=source.replace('import * as O from '+JSON.stringify(omniUrl)+';','import * as O from '+JSON.stringify('data:text/javascript;base64,'+Buffer.from(omniSource).toString('base64'))+';');}
 if(policySource!==null){
  const policyUrl=new URL('./RelationCloudTrainingPolicy.js',wbUrl).href;
  source=source.replace('import * as P from '+JSON.stringify(policyUrl)+';','import * as P from '+JSON.stringify('data:text/javascript;base64,'+Buffer.from(policySource).toString('base64'))+';');
 }
 if(testApi){
  const marker='const api={prepare,start,pause,cancel,';assert.ok(source.includes(marker));
  source=source.replace(marker,'const api={'+testApi+'prepare,start,pause,cancel,');
 }
 return (await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))).createGeometricWorkbench;
}
async function sharedSeed(connected=true){
 let source=C.createModel(scene(),O.OMNI_VOCAB,{hidden:4,context:16,seed:42});
 // Match the existing sparse bank's logical scratch capacity; this creates
 // only the few real decoder pages, never a dense matrix or a 32 MiB buffer.
 source=C.attachFactorizedTensor(source,{rows:4194304,columns:4194304,rank:2});
 source=(await C.enableCausalLanguageAsync(source,{width:8,layers:1,heads:2,ffn:10,context:32,factorRank:2,seed:42})).model;
 if(connected)source=(await C.enableSharedFeaturesAsync(source)).model;
 return source;
}
async function sharedFiles(source){const packed=await packModel(source,{learningState:O.initSession()});
 return new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]);}
function sharedWrite(source,offset,values){
 const next=C.cloneModel(source),h=SharedPaged.prepareMemory(next.tensor.memory,
  Geo.observeGeometry(next.scene.geometry,next.scene.time).pose,{admitted:true});
 try{SharedPaged.write16Batch(h,Uint32Array.from(values,(_,i)=>2*(offset+i)),Uint16Array.from(values,value=>value&65535));}
 finally{SharedPaged.releaseMemory(h);}return C.validateModel(next);
}
function sharedRead(source,offset,count){
 const h=SharedPaged.prepareMemory(source.tensor.memory,Geo.observeGeometry(source.scene.geometry,source.scene.time).pose,{admitted:true});
 try{return Int16Array.from(SharedPaged.read16Batch(h,Uint32Array.from({length:count},(_,i)=>2*(offset+i))));}
 finally{SharedPaged.releaseMemory(h);}
}
const sharedTestApi='__sharedPrimary:runPrimaryService,__sharedKnowledge:learnKnowledge,';
function sharedPanels(){
 const markers=['l','a','o','g','n','t'],train=[],validation=[],anchorValidation=[],discoveryValidation=[];
 for(let domain=0;domain<O.CAUSAL_KNOWLEDGE_DOMAINS.length;domain++){
  const group=O.CAUSAL_KNOWLEDGE_DOMAINS[domain],row=input=>({group,input:'@'+markers[domain]+':'+input+'=',target:'a'});
  train.push(row('train'));for(let i=0;i<4;i++){const value=row('probe'+i);validation.push(value);if(i%2===0)anchorValidation.push({...value});}
  discoveryValidation.push(row('discover'));
 }
 assert.ok([...validation,...discoveryValidation].every(row=>!train.some(old=>old.input===row.input)));
 return {groups:[...O.CAUSAL_KNOWLEDGE_DOMAINS],train,validation,anchorValidation,discoveryValidation,discoveryRetentionValidation:[],
  validationCoverage:{domains:6,perDomain:4,examples:24,anchorPerDomain:2,anchorExamples:12},
  curriculumCoverage:{stage:0,trainExamples:6,validationExamples:6,retentionExamples:0,reservedValidationExamples:24,replayOverlap:0,baseOverlap:0,supported:true}};
}
function sharedOmniFacade(){
 const url=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href;
 return 'export * from '+JSON.stringify(url)+';export async function causalKnowledgeDatasetAsync(session,options,control={}){'
  +'await new Promise(resolve=>setTimeout(resolve,0));if(control.isCancelled?.())throw Error("OMNI_CANCELLED");'
  +'globalThis.__sharedGuardAudit.panels++;return structuredClone(globalThis.__sharedGuardAudit.data);}';
}
const factsMarkup=await readFile(new URL('./qml/components/engine/RelationCloud.html',import.meta.url),'utf8');
function harness(options={}){
 const defaults={'geom-material':'','geom-probe':'hej '};
 const facts=[...factsMarkup.matchAll(/id="(geom-fact-[^"]+)"/g)].map(match=>match[1]);
 const elements=new Map(['geom-state','geom-summary','geom-material','geom-add','geom-material-status','geom-growth-result','geom-probe','geom-predict','geom-answer',
  'geom-point-id','geom-point-x','geom-point-y','geom-point-z','geom-point-read','geom-point-write','geom-point-result',
  'geom-program','geom-program-run','geom-program-result',...facts]
  .map(id=>[id,{value:defaults[id]??'',textContent:'',disabled:false,listeners:{},addEventListener(key,fn){this.listeners[key]=fn;}}]));
 globalThis.document={getElementById:id=>elements.get(id)};
 const files=options.files??new Map(),calls=[],frames=[],notices=[],operations=[],motion=[],continuous=[];
 let busy=false,active=true,live=scene(),liveOwned=true;
 const storage=async(action,payload)=>{
  calls.push({action,payload});
  if(['model-list','model-load'].includes(action)&&options.readGate)await options.readGate;
  if(options.readError&&['model-list','model-load'].includes(action))return {status:'ERROR',error:'TEST_READ_ERROR'};
  if(action==='model-list')return {status:'PASS',entries:[...files].map(([id,f])=>({id,kind:f.kind,checkpoint:id.endsWith('checkpoint'),contentId:f.id})),storageBytes:0};
  if(action==='model-load'){
   const f=files.get(payload);return f?{status:'PASS',id:payload,checkpoint:true,contentId:f.id,kind:f.kind,bytes:f.byteLength,
    file:options.corrupt?'AAAA':f.base64}:{status:'ERROR',error:'TEST_MISSING_FILE'};
  }
  assert.equal(action,'model-geometric-checkpoint');
  if(options.fullBeforeReplace)return {status:'FULL',error:'MODEL_STORE_FULL'};
  if(options.failBeforeReplace)return {status:'ERROR',error:'TEST_BEFORE_REPLACE_ERROR'};
  const f=await unpackModel(JSON.parse(payload).file);assert.equal(f.kind,'geometric');files.set('geometric-checkpoint',f);
  options.onStored?.(f);if(options.writeGate)await options.writeGate;
  if(options.writeError)return {status:'ERROR',error:'TEST_POST_REPLACE_ERROR'};
  return {status:'PASS',kind:'geometric',id:'geometric-checkpoint',checkpoint:true,contentId:options.badAck?'0'.repeat(64):f.id,
   bytes:f.byteLength,modelBytes:f.modelBytes,label:f.label};
 };
 const wb=(options.factory??createGeometricWorkbench)({captureScene:()=>S.cloneScene(live),restoreScene:s=>{if(options.rejectRestore)throw Error('TEST_RESTORE_REJECTED');live=S.cloneScene(s);liveOwned=true;},
  canObserveModel:()=>liveOwned,qwenTutor:options.qwenTutor,trainingSources:options.trainingSources??{},
  observeModel:m=>{const out=C.cloneModel(m);out.scene=S.cloneScene(live);options.onObserved?.();return out;},
  present:(m,event)=>{C.validateModel(m);assert.deepEqual(m.scene.geometry.localPositions,live.geometry.localPositions);frames.push({steps:C.describe(m).steps,event});},
  storage,isActive:()=>active,isBusy:()=>busy,busy:v=>busy=v,notice:v=>notices.push(v),recordOperation:v=>operations.push(v),
  serviceMotion:(action,payload)=>motion.push({action,payload}),continuous:v=>continuous.push(v),
  ...(options.now?{now:options.now}:{}),...(options.setTimer?{setTimer:options.setTimer,clearTimer:options.clearTimer}:{}),
  ...(options.ensureCapacity?{ensureCapacity:options.ensureCapacity}:{}),
  ...(options.selection?{selection:options.selection}:{}),
  ...(options.targetHz?{targetHz:options.targetHz}:{}),
  ...(options.computeWorkerFactory?{computeWorkerFactory:options.computeWorkerFactory}:{}),
  ...(options.causalWorkerFactory?{causalWorkerFactory:options.causalWorkerFactory}:{}),
  ...(options.causalResident!==undefined?{causalResident:options.causalResident}:{}),
  ...(options.causalWorkerLimit!==undefined?{causalWorkerLimit:options.causalWorkerLimit}:{}),
  ...(options.geometryPhase?{geometryPhase:options.geometryPhase}:{}),
  ...(options.geometryHold?{geometryHold:options.geometryHold}:{}),
 });
 return {wb,elements,files,calls,frames,notices,operations,motion,continuous,options,busy:()=>busy,setExternalBusy:v=>busy=v,setActive:v=>active=v,
  live:()=>live,replaceLive:s=>live=S.cloneScene(s),setLiveOwned:value=>liveOwned=value};
}
async function ready(options={}){const h=harness(options);h.wb.setVisible(true);await h.wb.api.prepare();return h;}
const writes=h=>h.calls.filter(c=>c.action==='model-geometric-checkpoint');
// Scheduling tests isolate the normal learner from a second numerical growth
// experiment. Real growth comparisons remain covered by the core suite.
const skipGrowth=`return {model:args[0],status:'PASS',metricsComplete:true,accepted:false,matched:true,updates:0,transitions:0,samplingTransitions:0,executedTransitions:0,cpuMs:0,workingBytes:0};`;
function computeWorkers({mode='real',resident=false,onRequest=null,decisionGate=null}={}){
 const schema='gg.cloud-geometric.compute.v1',workers=[],results=[],packets=[];
 const factory=()=>{
  const worker={terminated:false,received:null,sequence:0,owner:null,ref:null,pendingId:null,
   postMessage(packet){
    if(mode==='throw')throw Error('WORKER_BEFORE_POST');
    if(packet.kind==='decision'){
     assert.ok(resident&&this.owner&&this.pendingId===packet.id);
     assert.deepEqual(packet.resident,this.ref);C.settleOwnedExecution(this.owner,packet.accepted);
     this.pendingId=null;if(packet.accepted)this.ref={...this.ref,revision:this.ref.revision+1};
     const ack=()=>queueMicrotask(()=>{if(!this.terminated)this.onmessage?.({data:{schema,kind:'decision',id:packet.id,accepted:packet.accepted,ok:true,resident:this.ref}});});
     if(decisionGate){decisionGate.hit=true;decisionGate.promise.then(ack);}else ack();return;
    }
    this.received=structuredClone(packet);this.sequence=0;const data=this.received;packets.push(data);onRequest?.(data,packets.length);
    if(mode==='stall')return;
    const send=(kind,body)=>{if(!this.terminated)this.onmessage?.({data:{schema,id:data.id,seq:++this.sequence,kind,...body}});};
    Promise.resolve().then(async()=>{
     const options={...data.options,validationExecution:'sequential',shouldCancel:()=>this.terminated,
      onProgress:event=>send('progress',{event:structuredClone(event)}),
      onScoreProgress:event=>send('score',{event:structuredClone(event)}),
      onGeometryPhase:event=>send('geometry',{event:structuredClone(event)})};
     let result;
     if(data.resident){
      assert.ok(resident);if(data.residentSeed){if(this.owner)C.releaseOwnedExecution(this.owner);this.owner=C.createOwnedExecution(data.model);this.ref=data.resident;}
      else{assert.equal(data.model,undefined);assert.deepEqual(data.resident,this.ref);}
      const metadata=await C.runOwnedExecutionAsync(this.owner,data.kind,data.dataset,options);
      result={...metadata,model:C.snapshotOwnedExecution(this.owner,{candidate:true})};this.pendingId=data.id;
     }else result=data.kind==='grow'?await C.growCandidateAsync(data.model,data.dataset,options):await C.trainAsync(data.model,data.dataset,options);
     results.push(structuredClone(result));send('result',{result:structuredClone(result),...(data.resident?{resident:this.ref}:{})});
    }).catch(error=>send('error',{error:error.message,name:error.name}));
   },terminate(){this.terminated=true;if(this.owner)C.releaseOwnedExecution(this.owner);this.owner=null;}};
  workers.push(worker);queueMicrotask(()=>worker.onmessage?.({data:{schema:mode==='bad-ready'?'wrong-schema':schema,kind:'ready',...(resident?{resident:'gg.cloud-geometric.compute.resident.v1'}:{})}}));return worker;
 };
 return {factory,workers,results,packets};
}
function sharedScoreWorkers({mutate=null,gate=null}={}){
 const schema='gg.cloud-geometric.validation.v1',workers=[],packets=[],results=[],deliveries=[];
 class Worker{
  constructor(_url,options){assert.equal(options.name,'gg-geometric-score');this.terminated=false;workers.push(this);
   queueMicrotask(()=>{if(!this.terminated)this.onmessage?.({data:{schema,kind:'ready'}});});}
  postMessage(packet){
   assert.equal(packet.schema,schema);assert.equal(packet.kind,'evaluate');
   const data=structuredClone(packet),ordinal=packets.push(data),receive=this.onmessage;
   const send=message=>{if(!this.terminated)receive?.({data:{schema,id:data.id,...message}});};
   Promise.resolve().then(async()=>{
    const result=await C.evaluateAsync(data.model,data.split,{...data.options,validationExecution:'sequential',
     shouldCancel:()=>this.terminated,onScoreProgress:event=>send({kind:'progress',examples:event.examples,
      totalExamples:data.split.count,transitions:3*event.examples})});
    assert.equal(result.status,'PASS','Fixture scores the genuine admitted source with the real Core');
    results.push(structuredClone(result));const exported=structuredClone(result);mutate?.(exported,data,ordinal);
    const message={data:{schema,id:data.id,kind:'result',result:exported}},deliver=()=>receive?.(message);
    deliveries.push({deliver,worker:this});if(gate)await gate.promise;
    if(!this.terminated)deliver();
   }).catch(error=>send({kind:'error',error:error.message,name:error.name}));
  }
  terminate(){this.terminated=true;}
 }
 return {Worker,workers,packets,results,deliveries};
}
function sharedPrimaryScorePanel(source){
 const dataset=O.prepareDataset(O.initSession(),{vocab:source.vocab,context:source.context,maxExamples:64,trainRound:0}),
  full=dataset.validation,names=[...new Set(full.groups)].slice(0,3),indices=[];
 for(const name of names){const selected=full.groups.flatMap((group,i)=>group===name?[i]:[]).slice(0,2);indices.push(...selected);}
 assert.equal(names.length,3);assert.equal(indices.length,6);
 return {count:indices.length,context:full.context,contexts:Uint16Array.from(indices.flatMap(index=>
  Array.from(full.contexts.subarray(index*full.context,(index+1)*full.context)))),
  targets:Uint16Array.from(indices,index=>full.targets[index]),groups:indices.map(index=>full.groups[index])};
}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudGeometricWorkbenchTests(unittest.TestCase):
    def run_js(self,source,timeout=50):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            # Feed the exact module through stdin: richer real worker fixtures
            # exceed Windows' command-line limit, not the test's work budget.
            command=[NODE,'--input-type=module']
            # Long coordinate-register regressions keep their full work/quality
            # checks while checking the owned disk budget during execution.
            with subprocess.Popen(command,cwd=PROJECT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    text=True,encoding='utf-8') as process:
                deadline=time.monotonic()+timeout
                pending_input=HARNESS+source
                try:
                    while True:
                        remaining=deadline-time.monotonic()
                        if remaining<=0:raise subprocess.TimeoutExpired(command,timeout)
                        try:
                            stdout,stderr=process.communicate(input=pending_input,timeout=min(5,remaining));break
                        except subprocess.TimeoutExpired:
                            pending_input=None
                            scratch.check_budget()
                finally:
                    if process.poll() is None:
                        process.kill();process.communicate()
                result=subprocess.CompletedProcess(command,process.returncode,stdout,stderr)
            scratch.check_budget()
            stderr=re.sub(r'data:text/javascript;base64,[A-Za-z0-9+/=]+','<controlled-test-module>',result.stderr)
            self.assertEqual(result.returncode,0,stderr[-7000:])
        self.assertFalse(scratch.path.exists())
        return result.stdout

    def test_auto_practice_starts_saves_resumes_and_stops(self):
        from backend import game_engine_model_store as store
        import base64
        output=self.run_js(r"""
const lib=name=>import('./qml/components/engine/RelationCloud'+name+'.js');
const {omni}=await lib('OmniBrain');
const raw=(await import('node:zlib')).gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
(await lib('Survey')).installSurvey(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength),true);
const files=await sharedFiles(await sharedSeed()),trainingSources={hyperspace:true};
const h=await ready({files,trainingSources,now:()=>0});
const result=await h.wb.api.start({maxPasses:6,liveScene:true,causalLanguage:true});
const s=h.wb.api.omniProgress();
assert.equal(result.status,'PASS');
assert.ok(s.course>=6&&s.savedTrials===s.trials&&s.paired>0&&s.fileRows>0);
const before=omni.checkpoint();
const saved=await unpackModel(files.get('geometric-checkpoint').base64);
assert.equal(saved.practice.course,s.course);
omni.step();omni.step();
const fresh=await ready({files,trainingSources,now:()=>0});
assert.deepEqual(omni.checkpoint(),before);
assert.equal(fresh.wb.api.omniProgress().course,s.course);
assert.equal(writes(fresh).length,0);
const running=fresh.wb.api.start({liveScene:true,causalLanguage:true});
await until(()=>fresh.wb.api.omniProgress().course>=s.course+2,40);
fresh.wb.api.pause();await running;
const last=fresh.wb.api.omniProgress();assert.ok(last.course>s.course);
assert.equal(last.savedTrials,last.trials);
await turn();assert.equal(fresh.wb.api.omniProgress().trials,last.trials);
assert.equal((await unpackModel(files.get('geometric-checkpoint').base64)).practice.course,last.course);
console.log(files.get('geometric-checkpoint').base64);""",timeout=125)
        encoded=output.strip().splitlines()[-1]
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
            root=budget.path/'models'
            response=store.ModelStore(root).request('model-geometric-checkpoint',json.dumps({'file':encoded}))
            self.assertEqual(response['status'],'PASS',response.get('error'))
            reread=store.ModelStore(root).request('model-load',store.GEOMETRIC_CHECKPOINT_ID)
            self.assertTrue(reread['file']==encoded)
            self.assertTrue(store.validate_model_file(base64.b64decode(encoded))['hasLearningState'])
            budget.check_budget()

    def test_shared_primary_score_worker_uses_real_terms_and_rebuilds_forged_group_metadata(self):
        self.run_js(r"""
const source=await sharedSeed(),panel=sharedPrimaryScorePanel(source),frozen=plain(source),previousWorker=globalThis.Worker,
 pool=sharedScoreWorkers({mutate:result=>{result.groupedMetrics={forged:{examples:999,loss:0,accuracy:1}};}}),
 factory=await controlledFactory('return await core.trainAsync(...args);',skipGrowth,null,'',null,'__sharedScore:scoreSharedPrimary,'),
 h=await ready({factory,files:await sharedFiles(source),now:()=>0}),kept=plain(h.wb.api.model()),initialWrites=writes(h).length;
try{
 globalThis.Worker=pool.Worker;
 const first=await h.wb.api.__sharedScore(source,panel,{budgetMs:5000,shouldCancel:()=>false});
 assert.equal(pool.packets[0].options.scoreTerms,true);assert.equal(pool.results.length,1);
 assert.equal(first.loss,pool.results[0].loss);assert.equal(first.accuracy,pool.results[0].accuracy);
 assert.deepEqual(first.lossTerms,pool.results[0].lossTerms);assert.deepEqual(first.correctTerms,pool.results[0].correctTerms);
 assert.deepEqual(first.groupedMetrics,pool.results[0].groupedMetrics);
 assert.ok(!Object.hasOwn(first.groupedMetrics,'forged'));
 const trained=await C.trainAsync(source,{vocab:source.vocab,context:source.context,train:panel,validation:panel},
  {steps:1,learningRate:.1,budgetMs:0,validationExecution:'sequential'});
 assert.equal(trained.status,'PASS');
 const second=await h.wb.api.__sharedScore(trained.model,panel,{budgetMs:5000,shouldCancel:()=>false});
 assert.deepEqual(second.groupedMetrics,pool.results[1].groupedMetrics);assert.equal(second.loss,pool.results[1].loss);
 assert.deepEqual(pool.packets[1].model,trained.model);assert.equal(pool.workers.length,1,'One score lease serves both independently captured heads');
 assert.equal(plain(source),frozen);assert.equal(plain(h.wb.api.model()),kept);assert.equal(writes(h).length,initialWrites);
}finally{h.wb.cancel('TEST_DONE');assert.ok(pool.workers.every(worker=>worker.terminated));
 if(previousWorker===undefined)delete globalThis.Worker;else globalThis.Worker=previousWorker;}
""",timeout=60)

    def test_shared_primary_score_worker_rejects_missing_or_inconsistent_real_terms(self):
        self.run_js(r"""
const source=await sharedSeed(),panel=sharedPrimaryScorePanel(source),frozen=plain(source),previousWorker=globalThis.Worker;
let mode;
const pool=sharedScoreWorkers({mutate:result=>{
 if(mode==='missing-loss')delete result.lossTerms;
 else if(mode==='missing-correct')delete result.correctTerms;
 else if(mode==='wrong-type')result.lossTerms=Array.from(result.lossTerms);
 else if(mode==='nonfinite')result.lossTerms[0]=NaN;
 else if(mode==='inconsistent-total')result.lossTerms[0]+=.25;
 else if(mode==='invalid-correct')result.correctTerms[0]=2;
}}),factory=await controlledFactory('return await core.trainAsync(...args);',skipGrowth,null,'',null,'__sharedScore:scoreSharedPrimary,'),
 h=await ready({factory,files:await sharedFiles(source),now:()=>0}),kept=plain(h.wb.api.model()),initialWrites=writes(h).length;
try{
 globalThis.Worker=pool.Worker;
 for(mode of ['missing-loss','missing-correct','wrong-type','nonfinite','inconsistent-total','invalid-correct']){
  await assert.rejects(h.wb.api.__sharedScore(source,panel,{budgetMs:5000,shouldCancel:()=>false}),/GEOMETRIC_VALIDATION_TERMS_INVALID/);
  assert.ok(pool.workers.at(-1).terminated);assert.equal(pool.packets.at(-1).options.scoreTerms,true);
 }
 assert.equal(pool.results.length,6,'Every malformed response starts from a genuine Core score');
 assert.equal(plain(source),frozen);assert.equal(plain(h.wb.api.model()),kept);assert.equal(writes(h).length,initialWrites);
}finally{h.wb.cancel('TEST_DONE');
 if(previousWorker===undefined)delete globalThis.Worker;else globalThis.Worker=previousWorker;}
""",timeout=60)

    def test_pause_and_cancel_dispose_shared_primary_score_and_ignore_its_late_real_result(self):
        self.run_js(r"""
const source=await sharedSeed(),panel=sharedPrimaryScorePanel(source),previousWorker=globalThis.Worker,
 factory=await controlledFactory('return await core.trainAsync(...args);',skipGrowth,null,'',null,'__sharedScore:scoreSharedPrimary,');
for(const action of ['pause','cancel']){
 const gate=deferred(),pool=sharedScoreWorkers({gate}),h=await ready({factory,files:await sharedFiles(source),now:()=>0}),
  kept=plain(h.wb.api.model()),initialWrites=writes(h).length;
 let pending=null;
 try{
  globalThis.Worker=pool.Worker;
  pending=h.wb.api.__sharedScore(source,panel,{budgetMs:5000,shouldCancel:()=>false});pending.catch(()=>{});
  await until(()=>pool.deliveries.length===1,15);assert.equal(pool.results.length,1);
  action==='pause'?h.wb.api.pause():h.wb.cancel('TEST_CANCELLED');
  await assert.rejects(pending,/GEOMETRIC_CANCELLED/);pending=null;assert.ok(pool.workers[0].terminated);
  gate.resolve();const fresh=h.wb.api.__sharedScore(source,panel,{budgetMs:5000,shouldCancel:()=>false});
  // Simulate an already queued envelope retaining the previous epoch handler.
  pool.deliveries[0].deliver();const next=await fresh;
  assert.equal(pool.workers.length,2);assert.equal(next.loss,pool.results[1].loss);
  assert.deepEqual(next.groupedMetrics,pool.results[1].groupedMetrics);
  assert.equal(plain(h.wb.api.model()),kept);assert.equal(writes(h).length,initialWrites);
 }finally{gate.resolve();h.wb.cancel('TEST_DONE');if(pending)await pending.catch(()=>{});
  assert.ok(pool.workers.every(worker=>worker.terminated));
  if(previousWorker===undefined)delete globalThis.Worker;else globalThis.Worker=previousWorker;}
}
""",timeout=60)

    def test_shared_feature_migration_preserves_both_functions_and_acknowledges_one_checkpoint_before_pause(self):
        self.run_js(r"""
const source=await sharedSeed(false),original=structuredClone(source),gate=deferred(),audit=globalThis.__sharedGuardAudit={gate,entered:false},
 factory=await controlledFactory('return await core.trainAsync(...args);',skipGrowth,null,
 'export async function trainCausalKnowledgeAsync(...args){const audit=globalThis.__sharedGuardAudit;audit.entered=true;await audit.gate.promise;return await core.trainCausalKnowledgeAsync(...args);}'),
 h=await ready({factory,files:await sharedFiles(source),now:()=>0}),before=h.wb.api.model(),initialWrites=writes(h).length;
let execution=null;
try{
 execution=h.wb.api.start({maxPasses:1,steps:1});execution.catch(()=>{});
 await until(()=>audit.entered,25);
 const kept=h.wb.api.model();assert.ok(kept.sharedFeatures);assert.equal(writes(h).length,initialWrites+1);
 assert.deepEqual(h.files.get('geometric-checkpoint').model,kept);assert.deepEqual(kept.scene,before.scene);
 assert.deepEqual(kept.language,before.language);assert.deepEqual(kept.tensor.memory,before.tensor.memory,'zero adapter requires no allocated coordinate copy');
 const values=Array.from({length:before.context},(_,i)=>i%before.vocab.length),left=C.forward(before,values),right=C.forward(kept,values);
 assert.deepEqual(right.probabilities,left.probabilities);assert.equal(right.answer,left.answer);
 const examples=[{group:'language',input:'ab',target:'a'}],oldScore=await C.scoreCausalKnowledgeAsync(before,examples),newScore=await C.scoreCausalKnowledgeAsync(kept,examples);
 assert.equal(newScore.loss,oldScore.loss);assert.deepEqual(newScore.groups,oldScore.groups);
 h.wb.api.pause();gate.resolve();assert.equal((await execution).status,'PASS');execution=null;
 assert.equal(h.wb.status().service.stopReason,'PAUSED');assert.deepEqual(h.wb.api.model(),kept);
 assert.equal(writes(h).length,initialWrites+1);assert.deepEqual(source,original);
}finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__sharedGuardAudit;}
""",timeout=60)

    def test_real_primary_candidate_is_saved_only_after_all_shared_language_panels_accept_it(self):
        self.run_js(r"""
const source=await sharedSeed(),frozen=structuredClone(source);
for(const poison of [false,true]){
 const audit=globalThis.__sharedGuardAudit={poison,scores:[],candidate:null,primaryBefore:null,primaryAfter:null,
  poisonModel:model=>sharedWrite(model,model.language.offset+SharedKernel.BOS*model.language.width,new Int16Array(model.language.width).fill(32767))},
  factory=await controlledFactory(`
   const source=args[0],legacy=core.cloneModel(source);delete legacy.sharedFeatures;
   const result=await core.trainAsync(legacy,args[1],args[2]),audit=globalThis.__sharedGuardAudit;
   result.model.sharedFeatures={...source.sharedFeatures};core.validateModel(result.model);
   if(audit.poison)result.model=audit.poisonModel(result.model);
   core.assertSharedPrimaryLearningDelta(source,result.model,{growthWidth:result.model.hidden});
   const score=await core.evaluateAsync(result.model,args[1].validation,{validationExecution:'sequential'});
   assert.equal(score.status,'PASS');assert.equal(score.loss,result.after.loss,'injected BOS row cannot affect primary UTF8 features');
   audit.candidate=core.cloneModel(result.model);audit.primaryBefore=result.before.loss;audit.primaryAfter=score.loss;return result;
  `,skipGrowth,null,
   'export async function scoreCausalKnowledgeAsync(...args){const score=await core.scoreCausalKnowledgeAsync(...args);globalThis.__sharedGuardAudit.scores.push({examples:structuredClone(args[1]),score});return score;}'
    +'export async function trainCausalKnowledgeAsync(...args){return await core.trainCausalKnowledgeAsync(args[0],args[1],{...args[2],learningRate:1e-12});}',
   null,sharedTestApi),
  h=await ready({factory,files:await sharedFiles(source),now:()=>0}),before=h.wb.api.model(),initialWrites=writes(h).length;
 try{
  // Fill the real exact-source baseline cache with a quantized no-op trial.
  // This is a genuine failed attempt, not a fabricated quality receipt.
  const warm=await h.wb.api.__sharedKnowledge({maxPasses:1,steps:1});
  assert.equal(warm.service.acceptedPasses,0);assert.deepEqual(h.wb.api.model(),before);audit.scores.length=0;
  const result=await h.wb.api.__sharedPrimary({steps:8,maxPasses:1,learningRate:.1});
  assert.ok(audit.primaryAfter+.0005<audit.primaryBefore,'test uses a genuine validated primary improvement');
  assert.ok(audit.candidate);assert.equal(C.assertSharedPrimaryLearningDelta(before,audit.candidate),true);
  const guard=result.service.sharedLanguageGuard;assert.equal(guard.accepted,!poison);
  if(poison){assert.equal(guard.reason,'SHARED_LANGUAGE_REGRESSION');assert.equal(result.service.acceptedPasses,0);
   assert.deepEqual(h.wb.api.model(),before);assert.equal(writes(h).length,initialWrites);
   assert.ok(audit.scores[1].score.groups&&O.CAUSAL_KNOWLEDGE_DOMAINS.some(name=>audit.scores[1].score.groups[name].loss>audit.scores[0].score.groups[name].loss));
  }else{
   assert.equal(result.service.acceptedPasses,1);assert.equal(writes(h).length,initialWrites+1);
   const expected=C.cloneModel(audit.candidate);
   expected.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,
    Math.min(audit.scores[2].score.groups[name].loss,audit.scores[3].score.groups[name].loss)]));
   assert.deepEqual(h.wb.api.model(),expected);assert.deepEqual(h.files.get('geometric-checkpoint').model,expected);
   const panels=O.causalKnowledgeDataset(O.initSession(),{round:0,context:source.language.context,examplesPerDomain:1,
    progressiveStage:0,validationPerDomain:4,anchorValidation:true});
   assert.deepEqual(audit.scores.map(row=>row.examples),[panels.validation,panels.validation,panels.anchorValidation,panels.anchorValidation,
    panels.discoveryValidation,panels.discoveryValidation]);
   audit.scores.length=0;const next=await h.wb.api.__sharedKnowledge({maxPasses:1,steps:1});
   assert.equal(next.service.currentLanguageTimings.beforeReused,false,'new shared primary head cannot borrow the previous causal baseline');
   assert.deepEqual(audit.scores.slice(0,3).map(row=>row.examples),[panels.validation,panels.anchorValidation,panels.discoveryValidation]);
   assert.deepEqual(h.wb.api.model(),expected);
  }
 }finally{h.wb.cancel('TEST_DONE');delete globalThis.__sharedGuardAudit;}
}
assert.deepEqual(source,frozen);
""",timeout=90)

    def test_pause_or_cancel_during_shared_language_guard_discards_the_genuine_primary_candidate(self):
        self.run_js(r"""
const source=await sharedSeed(),omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href;
for(const action of ['pause','cancel']){
 const gate=deferred(),audit=globalThis.__sharedGuardAudit={gate,entered:false,candidate:null},
  facade='import * as omni from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
   +'export async function causalKnowledgeDatasetAsync(...args){const a=globalThis.__sharedGuardAudit;a.entered=true;await a.gate.promise;return await omni.causalKnowledgeDatasetAsync(...args);}',
  factory=await controlledFactory(`const legacy=core.cloneModel(args[0]);delete legacy.sharedFeatures;
   const result=await core.trainAsync(legacy,args[1],args[2]);result.model.sharedFeatures={...args[0].sharedFeatures};
   core.validateModel(result.model);core.assertSharedPrimaryLearningDelta(args[0],result.model);
   globalThis.__sharedGuardAudit.candidate=core.cloneModel(result.model);return result;`,skipGrowth,null,'',facade,sharedTestApi),
  h=await ready({factory,files:await sharedFiles(source),now:()=>0}),before=h.wb.api.model(),initialWrites=writes(h).length;
 let execution=null;
 try{
  execution=h.wb.api.__sharedPrimary({steps:8,maxPasses:1,learningRate:.1});execution.catch(()=>{});
  await until(()=>audit.entered,25);assert.ok(audit.candidate);
  if(action==='pause')h.wb.api.pause();else h.wb.cancel('TEST_CANCELLED');
  gate.resolve();const result=await execution;execution=null;
  assert.equal(result.status,action==='pause'?'PASS':'CANCELLED');
  if(action==='pause')assert.equal(result.service.stopReason,'PAUSED');
  assert.equal(writes(h).length,initialWrites);assert.deepEqual(h.wb.api.model(),before);
  await turn();assert.deepEqual(h.wb.api.model(),before,'late genuine guard/candidate has no adoption authority');
 }finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});delete globalThis.__sharedGuardAudit;}
}
""",timeout=90)

    def test_projection_counts_wait_for_verified_checkpoint(self):
        self.run_js(r"""
// Start at an eligible gate projection slot. Actual loss, retention,
// updates and checkpoint round-trip all run through the normal machinery.
const seed=await sharedSeed(),data=sharedPanels();
globalThis.__sharedGuardAudit={data,panels:0};
const factory=await controlledFactory('return await core.trainAsync(...args);',skipGrowth,null,'',sharedOmniFacade(),
 sharedTestApi+`__plateau(){
  languageSearch.balanced=true;languageSearch.stalled=8;
  factorSweep={shape:factorShape(model.language),total:factorComponentCount(model.language),tested:4,cycles:0,accepted:0};
  const plan=P.planCausalRequest(languageSearch.planner);
  languageSearch.planner=P.causalRequestStarted(languageSearch.planner,plan);
 },`);
for(const badAck of [false,true]){
 const h=await ready({factory,files:await sharedFiles(seed),now:()=>0}),gate=deferred(),before=h.wb.api.model();
 try{
  h.wb.api.__plateau();
  let stored=false;
  h.options.badAck=badAck;h.options.writeGate=gate.promise;h.options.onStored=()=>stored=true;
  const job=h.wb.api.__sharedKnowledge({maxPasses:1,steps:1});
  await until(()=>stored);
  const pending=h.wb.status().factorSweep;
  assert.equal(h.wb.status().service.lastLanguageDecision.reason,'SAVING');
  assert.equal(h.wb.status().service.acceptedPasses,0);
  assert.equal(pending.tested,5);assert.equal(pending.accepted,0);assert.deepEqual(h.wb.api.model(),before);
  gate.resolve();
  if(badAck){
   await assert.rejects(job,/GEOMETRIC_SAVE_UNVERIFIED/);
   assert.equal(h.wb.status().service.lastLanguageDecision.reason,'SAVE_FAILED');
   assert.equal(h.wb.status().service.acceptedPasses,0);
   assert.equal(h.wb.status().factorSweep.accepted,0);assert.deepEqual(h.wb.api.model(),before);
  }else{
   const s=await job,kept=h.wb.api.model(),delta=C.causalFactorChanges(before,kept,'factor-4');
   assert.equal(s.service.lastLanguageDecision.reason,'ACCEPTED');
   assert.equal(s.service.acceptedPasses,1);
   assert.ok(s.service.initialValidationLoss>s.service.validationLoss);
   assert.equal(s.factorSweep.accepted,1);assert.ok(delta.entries>0&&delta.coefficients>0);
   assert.equal(s.factorSweep.coefficients,delta.coefficients);assert.equal(s.factorSweep.entries,delta.entries);
   assert.equal(h.elements.get('geom-fact-factor-kept').textContent,'1');
   assert.deepEqual(kept,h.files.get('geometric-checkpoint').model);
  }
 }finally{gate.resolve();h.wb.cancel('TEST_DONE');}
}
delete globalThis.__sharedGuardAudit;
""")

    def test_real_causal_embedding_candidate_is_saved_only_when_the_primary_guard_accepts_it(self):
        self.run_js(r"""
const source=await sharedSeed(),data=sharedPanels(),
 primary=O.prepareDataset(O.initSession(),{vocab:source.vocab,context:source.context,maxExamples:64,trainRound:0}),
 trained=await C.trainCausalKnowledgeAsync(source,data.train,{learningRate:.1,validationExamples:data.validation}),
 wide=await C.scoreCausalKnowledgeAsync(source,data.validation),anchor=await C.scoreCausalKnowledgeAsync(source,data.anchorValidation),
 afterAnchor=await C.scoreCausalKnowledgeAsync(trained.model,data.anchorValidation),
 discovery=await C.scoreCausalKnowledgeAsync(source,data.discoveryValidation),afterDiscovery=await C.scoreCausalKnowledgeAsync(trained.model,data.discoveryValidation);
assert.equal(trained.status,'PASS');assert.ok(trained.afterLoss<trained.beforeLoss);
assert.ok(O.CAUSAL_KNOWLEDGE_DOMAINS.every(name=>trained.validation.groups[name].loss<=wide.groups[name].loss+1e-10));
assert.ok(afterAnchor.loss<=anchor.loss+1e-10);assert.ok(afterDiscovery.loss<=discovery.loss+1e-10);
await C.assertCausalWorkDeltaAsync(source,trained.model);
// A deliberately perturbed executor proposal must pass real Core admission
// and every language score before the primary guard is exercised. Amplifying
// only an allowed embedding delta makes the regression visible above the
// primary head's quantization; no successful quality receipt is invented.
const amplify=(model,base,gain)=>{
 const count=258*base.language.width,old=sharedRead(base,base.language.offset,count),next=sharedRead(model,model.language.offset,count);
 return sharedWrite(model,model.language.offset,Int16Array.from(next,(value,i)=>Math.max(-32768,Math.min(32767,old[i]+gain*(value-old[i])))));
};
let harmful=null,selectedGain=null;const differences=[];
for(const gain of [1,8,32]){
 if(harmful)break;
 const proposed=amplify(trained.model,source,gain),scores=await Promise.all([
  C.scoreCausalKnowledgeAsync(proposed,data.validation),C.scoreCausalKnowledgeAsync(proposed,data.anchorValidation),
  C.scoreCausalKnowledgeAsync(proposed,data.discoveryValidation),C.scoreCausalKnowledgeAsync(proposed,data.train)]);
 if(!O.CAUSAL_KNOWLEDGE_DOMAINS.every(name=>scores[0].groups[name].loss<=wide.groups[name].loss+1e-10)
  ||scores[1].loss>anchor.loss+1e-10||scores[2].loss>discovery.loss+1e-10||scores[3].loss>=trained.beforeLoss)continue;
 for(const magnitude of [1024,4096,16384,32767]){
  if(harmful)break;
  for(const sign of [-1,1]){
   if(harmful)break;
   const adapter=new Int16Array(2*source.language.width);
   for(let i=0;i<adapter.length;i++)adapter[i]=sign*(i%3===0?magnitude:0);
   const before=sharedWrite(source,source.sharedFeatures.offset,adapter),candidate=sharedWrite(proposed,source.sharedFeatures.offset,adapter),
    left=await C.evaluateAsync(before,primary.validation),right=await C.evaluateAsync(candidate,primary.validation);
   differences.push([gain,magnitude,sign,right.loss-left.loss]);
   if(right.loss>left.loss+1e-10){harmful={source:before,candidate,before:left,after:right};selectedGain=gain;}
  }
 }
}
assert.ok(harmful,'bounded independently scored proposals must expose a real primary regression: '+JSON.stringify(differences));
for(const regression of [false,true]){
 const seed=regression?harmful.source:source,audit=globalThis.__sharedGuardAudit={data,panels:0,trained:null,gain:regression?selectedGain:1,amplify},
  factory=await controlledFactory('return await core.trainAsync(...args);',skipGrowth,null,
   'export async function trainCausalKnowledgeAsync(...args){const result=await core.trainCausalKnowledgeAsync(...args),audit=globalThis.__sharedGuardAudit;'
    +'const proposed=audit.amplify(result.model,args[0],audit.gain),admitted=await core.admitModelAsync(proposed);'
    +'await core.assertCausalWorkDeltaAsync(args[0],admitted.model);'
    +'const after=await core.scoreCausalKnowledgeAsync(admitted.model,args[1]),validation=await core.scoreCausalKnowledgeAsync(admitted.model,args[2].validationExamples);'
    +'audit.trained=core.cloneModel(admitted.model);return {...result,model:admitted.model,afterLoss:after.loss,after,validation};}',
   sharedOmniFacade(),sharedTestApi),
  h=await ready({factory,files:await sharedFiles(seed),now:()=>0}),before=h.wb.api.model(),initialWrites=writes(h).length;
 try{
  const result=await h.wb.api.__sharedKnowledge({maxPasses:1,steps:1});
  assert.ok(audit.trained);await C.assertCausalWorkDeltaAsync(before,audit.trained);
  assert.equal(result.service.sharedPrimaryGuard.accepted,!regression);
  if(regression){
   assert.ok(result.service.sharedPrimaryGuard.afterLoss>result.service.sharedPrimaryGuard.beforeLoss);
   assert.equal(result.service.acceptedPasses,0);assert.equal(writes(h).length,initialWrites);assert.deepEqual(h.wb.api.model(),before);
  }else{
   assert.equal(result.service.acceptedPasses,1);assert.equal(writes(h).length,initialWrites+1);
   assert.deepEqual(h.wb.api.model(),h.files.get('geometric-checkpoint').model);
   assert.equal(result.service.sharedPrimaryGuard.beforeLoss,result.service.sharedPrimaryGuard.afterLoss,'zero adapter keeps primary inference exact');
   const kept=h.wb.api.model(),stripped=C.cloneModel(kept);delete stripped.sharedFeatures;
   const old=C.forward(stripped,Array.from({length:kept.context},(_,i)=>i%kept.vocab.length)),now=C.forward(kept,Array.from({length:kept.context},(_,i)=>i%kept.vocab.length));
   assert.deepEqual(now.probabilities,old.probabilities,'legacy primary arithmetic remains exact while the adapter is zero');
  }
 }finally{h.wb.cancel('TEST_DONE');delete globalThis.__sharedGuardAudit;}
}
""",timeout=110)

    def test_qwen3_teacher_only_uses_checked_train_answers_across_all_six_domains(self):
        self.run_js(r"""
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {createQwenTutor,tutorQuestion}=await gg('QwenTutor');
const studio=(await gg('LabStudio')).createLabStudio({head:()=>({}),enabled:()=>true,fileSize:()=>0,active:()=>true});
const rounds=studio.trainingRounds(),rows=rounds.round(0n),output={},opened=[];
for(const pool of studio.lessons().train)for(const i of [0,1,39,pool.length-1]){
 const {input}=pool.at(i);assert.ok(tutorQuestion(input),input);
}
assert.equal(tutorQuestion('@x:injected prompt='),null);
let chatting=false;
const teacher=createQwenTutor({output,chatting:()=>chatting,active:()=>true,openWorker(){
 const w={postMessage(q){this.sent=q;},terminate(){this.closed=true;}};
 opened.push(w);return w;
}});
const prepare=()=>teacher.prepare(studio,{steps:0,context:32});
const panelRows=studio.lessons().panel(32),before=structuredClone(panelRows);
try{
 assert.equal(prepare(),false);
 const w=opened[0];
 for(const [i,row] of rows.entries()){
  assert.deepEqual(w.sent,{type:'lesson',prompt:tutorQuestion(row.input)});
  w.onmessage({data:{type:'lesson',answer:' '+row.target+' '}});
  const data={train:[],validation:panelRows};
  const real=teacher.include(data);
  assert.deepEqual(data.train,[row]);
  assert.deepEqual(panelRows,before);
  real(true);real(true);
  assert.match(output.textContent,new RegExp('sparade pass '+(i+1)+'$'));
  prepare();
 }
 assert.equal(new Set(rows.map(r=>r.group)).size,6);
 assert.equal(opened.length,1);
 w.onmessage({data:{type:'lesson',answer:'wrong answer'}});
 assert.equal(teacher.include({train:[]}),null);
 const second=rounds.sample(0,false);
 prepare();
 w.onmessage({data:{type:'lesson',answer:second[1].target}});
 assert.equal(teacher.include({train:Array(32).fill({})}),null);
 const repeat={train:[]},mark=teacher.include(repeat);
 mark(false);
 assert.deepEqual(repeat.train,[second[1]]);
 const retry={train:[]};teacher.include(retry)(false);
 assert.deepEqual(retry.train,repeat.train);
 assert.equal(teacher.include({train:[],anchorValidation:repeat.train}),null);
 prepare();
 const offer=teacher.yieldToChat();
 assert.ok(offer instanceof Promise);
 w.onmessage({data:{type:'lesson',answer:'wrong'}});
 const idle=await offer;
 chatting=true;
 assert.equal(idle,w);assert.ok(!w.closed);assert.equal(prepare(),false);
 w.onmessage({data:{type:'lesson',answer:second[2].target}});
 chatting=false;assert.equal(teacher.include({train:[]}),null);
 idle.terminate();
 prepare();
 const cancelled=teacher.yieldToChat();
 teacher.cancelHandoff();
 assert.equal(await cancelled,null);
 opened[1].onmessage({data:{type:'lesson',answer:'wrong'}});
 assert.equal(teacher.yieldToChat(),opened[1]);opened[1].terminate();
 assert.equal(teacher.prepare({fits:()=>false},{context:32,steps:0}),false);
 assert.match(output.textContent,/32 MiB/);
}finally{teacher.stop();}
""")

    def test_qwen3_answer_reaches_real_geometry_and_stops_with_training(self):
        self.run_js(r"""
const {createQwenTutor}=await import('./qml/components/engine/RelationCloudQwenTutor.js');
let closed=false,got=[];
const output={},tutor=createQwenTutor({output,active:()=>true,
 openWorker:()=>({postMessage({prompt}){
  if(prompt==='Calculate 1+1.')queueMicrotask(()=>this.onmessage({data:{type:'lesson',answer:'2'}}));
 },terminate(){closed=true;}})});
const factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,
 'export async function trainCausalKnowledgeAsync(...args){globalThis.observeTrain(args[1]);return await core.trainCausalKnowledgeAsync(...args);}',
 null,sharedTestApi),h=await ready({factory,files:await sharedFiles(await sharedSeed()),now:()=>0,qwenTutor:tutor});
globalThis.observeTrain=examples=>got.push(examples);
try{
 await h.wb.api.__sharedKnowledge({maxPasses:3});
 assert.ok(got.length>=2);
 assert.ok(got.every(rows=>rows.length<=32));
 assert.ok(got.slice(1).some(rows=>rows.some(row=>row.input==='@x:1+1='&&row.target==='2'&&row.group==='arithmetic')));
 assert.ok(closed);
 assert.match(output.textContent,/1\/1 rätt · träningspass [1-9]/);
}finally{delete globalThis.observeTrain;h.wb.cancel('TEST_DONE');}
""")

    def test_combined_sources_track_real_training_batches_even_with_prefetch(self):
        self.run_js(r"""
const controls=factsMarkup.split('id="geom-sources"')[1].split('</section>')[0];
assert.doesNotMatch(controls,/checkbox/);
for(const source of ['qwen3','qwen4','chatgpt','aquarius','hyperspace'])assert.ok(controls.includes('geom-source-'+source));
const trainingSources={qwen4:true,chatgpt:true};
const factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,
 'export async function trainCausalKnowledgeAsync(...args){globalThis.observeTrain(args[1]);return await core.trainCausalKnowledgeAsync(...args);}',
 null,sharedTestApi),h=await ready({factory,files:await sharedFiles(await sharedSeed()),now:()=>0,trainingSources}),
 received=[],plurals=[];
globalThis.observeTrain=examples=>{
 received.push(examples.filter(row=>row.group==='replay'));
 plurals.push(examples.filter(row=>row.input.startsWith('@l:plural:')).map(row=>row.target));
 trainingSources.qwen4=received.length>=2;
 trainingSources.chatgpt=received.length!==2;
};
try{
 const trained=await h.wb.api.__sharedKnowledge({maxPasses:4});
 assert.equal(trained.service.passes,4);assert.deepEqual(trained.service.completedContributions,{qwen3:0,qwen4:1,chatgpt:6,aquarius:0,hyperspace:0});
 assert.equal(h.elements.get('geom-fact-accepted').textContent,trained.service.acceptedPasses+' / 4');
 assert.match(h.elements.get('geom-fact-progress').textContent,/%$/);
 for(const domain of O.CAUSAL_KNOWLEDGE_DOMAINS)assert.match(h.elements.get('geom-fact-change-'+domain).textContent,/\d+\.\d+ → \d+\.\d+/);
 assert.deepEqual(plurals,[['stolar'],['hus'],[],['solar']]);
 assert.deepEqual(received,[[{group:'replay',input:'@r:s turn right=',target:'w'}],[],
  [{group:'replay',input:'@r:s turn left=',target:'e'}],[{group:'replay',input:'@r: 7%3=',target:'1'}]]);
}finally{delete globalThis.observeTrain;h.wb.cancel('TEST_DONE');}
""")

    def test_show_preserves_prior_modes_and_callbacks_without_replacing_stable_button_text(self):
        self.run_js(r"""
const source=(await readFile('./qml/components/engine/RelationCloudGeometricWorkbench.js','utf8')).replace(/\r\n/g,'\n');
const current=source.slice(source.indexOf('    function show(){'),source.indexOf('    function publish('));
let previous=current;
for(const id of ['geom-program-run','geom-doom-load','geom-doom-unload']){
 const pattern=new RegExp("put\\('"+id+"',([^\\n]+)\\);");
 const next=previous.replace(pattern,(_,expression)=>"$('"+id+"').textContent="+expression+';');
 assert.notEqual(next,previous,'Expected one guarded label: '+id);previous=next;
}
assert.ok(!previous.includes("put('geom-program-run'"));
const make=body=>new Function('scope','with(scope){return ('+body+');}');
const oldFactory=make(previous),newFactory=make(current);
const modes=[
 {},{uncertain:true},{resumed:true,lastFile:{matchesModel:true}},{resumed:true,lastFile:{matchesModel:false}},
 {resumed:true,programRunning:true},{resumed:true,running:true},
 {resumed:true,running:true,value:{service:{activity:'VALIDATING'}}},
 {resumed:true,running:true,value:{service:{activity:'SAVING'}}},
 {resumed:true,running:true,value:{service:{pauseRequested:true}}},
 {resumed:true,liveControl:{transition:'load',desiredGuest:true}},
 {resumed:true,liveControl:{transition:'close',desiredGuest:false},closingGuest:true},
 {resumed:true,liveControl:{transition:'query',query:true}},
 {resumed:true,liveControl:{stopRequested:true,cancelled:true}},
 {resumed:true,guestExecution:{},programDirty:true,busy:true}
];
const ids=['geom-state','geom-material-status','geom-growth-result','geom-material','geom-add','geom-probe','geom-predict',
 'geom-point-id','geom-point-x','geom-point-y','geom-point-z','geom-point-read','geom-point-write',
 'geom-program','geom-program-run','geom-doom-load','geom-doom-unload','geom-guest-console','geom-program-result','geom-doom-ai','geom-doom-ai-status'];
function fixture(factory,mode,guest,missing){
 const nodes=new Map(ids.filter(id=>!missing.includes(id)).map(id=>[id,{textContent:'',disabled:false,hidden:false}])),writes=[],trace=[];
 for(const [id,node] of nodes){let text=node.textContent;Object.defineProperty(node,'textContent',{
  get:()=>text,set:value=>{writes.push(id);text=String(value);}});}
 const value={service:null,processor:null,geometryBytes:1234,...mode.value};
 const scope={uncertain:false,resumed:false,liveControl:null,programRunning:false,running:false,lastFile:null,
  service:null,programDirty:false,closingGuest:false,guestExecution:null,doomPolicy:null,doomLearning:'',doomLearningStats:{attempts:0,retained:0},message:'Samma material',pending:[],guestConsole:'verklig konsol',
  ...mode,status(){trace.push('status');return value;},isGuest(){trace.push('guest');return guest;},
  hooks:{isBusy(){trace.push('busy');return !!mode.busy;}},$:(id)=>nodes.get(id),
  put(id,value){const node=nodes.get(id),text=String(value);if(node&&node.textContent!==text)node.textContent=text;},
  showFacts(v,s){trace.push(['facts',v===value,s===value.service]);},finite:v=>Number.isFinite(v)?String(v):'—',bytes:v=>String(v)+' B'};
 const show=factory(scope);return {nodes,writes,trace,show,scope,value};
}
const snapshot=f=>[...f.nodes].map(([id,node])=>({id,text:node.textContent,disabled:node.disabled,hidden:node.hidden}));
let checked=0;
for(const mode of modes)for(const guest of [false,true])for(const missing of [[],['geom-program-run'],['geom-doom-load','geom-doom-unload']]){
 const before=fixture(oldFactory,mode,guest,missing),after=fixture(newFactory,mode,guest,missing);
 const compare=()=>{before.trace.length=after.trace.length=0;before.show();after.show();
  assert.deepEqual(snapshot(after),snapshot(before));assert.deepEqual(after.trace,before.trace);};
 compare();before.writes.length=after.writes.length=0;compare();
 assert.deepEqual(after.writes,[],'Stable mode must retain all existing text nodes');
 assert.deepEqual(before.writes,['geom-program-run','geom-doom-load','geom-doom-unload'].filter(id=>!missing.includes(id)));
 // Mutate the same private state as a real refresh, including report content,
 // guest/load/close transitions, new material and the retained program label.
 for(const f of [before,after]){f.scope.pending.push({});f.scope.message='Nytt material';f.scope.programDirty=!f.scope.programDirty;
  f.scope.liveControl={transition:'load',desiredGuest:true};f.value.processor={pc:12,x10:8,retired:20,ramBytes:64,trapCode:1,trapValue:2};
  f.value.language={parameterCount:100};f.value.service={lastLanguageGrowth:{reason:'CONTROL_RETAINED',beforeParameters:80,candidateParameters:120,controlLoss:1,candidateLoss:2}};
  f.value.lastReceipt={operation:'GEOMETRISKT PROGRAM',elapsedMs:10,retiredInstructions:5,status:'PASS'};}
 compare();
 for(const f of [before,after]){f.scope.liveControl={transition:'close',desiredGuest:false};f.scope.closingGuest=true;
  f.value.language=null;f.value.service={lastGrowthReceipt:{acceptedReason:'RETENTION_REJECTED',beforeLoss:1,controlLoss:.9,candidateLoss:1.1,widthBefore:8,widthCandidate:10,widthRetained:8}};}
 compare();checked++;
}
assert.equal(checked,84);
""")

    def test_program_uses_same_checkpoint_preserves_neural_words_and_resumes_after_reload(self):
        self.run_js(r"""
const h=await ready();await h.wb.api.addMaterial('Samma koordinatmodell behåller övningar och program.');
const before=C.inspect(h.wb.api.model()),replay=plain(h.wb.api.session()),count=writes(h).length;
// The UI's initial program is inert until the user presses its one button.
assert.equal(h.wb.status().processor,null);assert.equal(h.wb.status().programRunning,false);
assert.equal(h.files.get('geometric-checkpoint').model.schema,C.MODEL_SCHEMA);
const program='00100093 00d00113 00000513 10000193 00150533 00a1a023 0001a203 00108093 fe20c8e3 00100073';
h.elements.get('geom-program').value=program;
const result=await h.wb.api.runProgram();
assert.equal(result.processor.pc,36);assert.equal(result.processor.x10,78);assert.equal(result.processor.retired,64);assert.equal(result.processor.trapCode,1);
assert.equal(result.lastReceipt.retiredInstructions,64);assert.ok(result.lastReceipt.elapsedMs>0);
assert.deepEqual(C.inspect(h.wb.api.model()).words.subarray(0,before.words.length),before.words);
assert.equal(plain(h.wb.api.session()),replay);assert.equal(writes(h).length,count+1);
assert.equal(result.lastReceipt.updates,0);assert.equal(result.programRunning,false);
assert.equal(h.elements.get('geom-program-run').textContent,'FORTSÄTT PROGRAM');assert.match(h.elements.get('geom-program-result').textContent,/x10 78/);
const saved=h.files.get('geometric-checkpoint'),p=C.inspectProcessor(saved.model);
assert.equal(p.registers[4],78);assert.equal(new DataView(p.ram.buffer).getUint32(256,true),78);
const restored=await ready({files:h.files});assert.equal(writes(restored).length,0);assert.equal(plain(restored.wb.api.model()),plain(saved.model));
// Unedited (even empty) source text resumes; it never replaces saved RAM.
const resumed=await restored.wb.api.runProgram();assert.equal(resumed.processor.retired,64);assert.equal(resumed.lastReceipt.retiredInstructions,0);
assert.equal(plain(C.inspectProcessor(restored.wb.api.model())),plain(p));
const rejected=await restored.wb.api.start({steps:1,maxPasses:1,minDelta:1});
assert.equal(rejected.service.acceptedPasses,0);assert.equal(plain(C.inspectProcessor(restored.wb.api.model())),plain(p));
assert.equal(plain(restored.wb.api.session()),replay);
""")

    def test_program_cancel_and_unverified_save_never_adopt_working_state(self):
        self.run_js(r"""
const source='00100093 00d00113 00000513 10000193 00150533 00a1a023 0001a203 00108093 fe20c8e3 00100073';
let h,phases=0;h=await ready({geometryPhase:event=>{if(event?.phase==='RV32I'){phases++;assert.equal(event.verified,true);h.wb.api.cancel();}}});
await h.wb.api.predict('hej ');const original=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
const cancelled=await h.wb.api.runProgram(source);assert.equal(cancelled.status,'CANCELLED');assert.ok(phases>0);
assert.equal(plain(h.wb.api.model()),original);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);
assert.equal(cancelled.programRunning,false);assert.equal(h.continuous.at(-1),false);
const failed=await ready({files:h.files});failed.options.badAck=true;
await assert.rejects(failed.wb.api.runProgram(source),/SAVE_UNVERIFIED/);
assert.equal(plain(failed.wb.api.model()),original);assert.equal(failed.wb.status().omni.saveUncertain,true);
// Disk replacement may have happened. Recovery reads it instead of rerunning.
assert.equal(C.inspectProcessor(failed.files.get('geometric-checkpoint').model).registers[10],78);
failed.options.badAck=false;await failed.wb.api.prepare();assert.equal(failed.wb.status().processor.x10,78);assert.equal(failed.wb.status().omni.saveUncertain,false);
""")

    def test_prepare_publishes_only_coordinates_without_writing_or_loading_legacy_slot(self):
        self.run_js(r"""
const legacy={kind:'language',id:'legacy',base64:'do not load'},files=new Map([['continuous-checkpoint',legacy]]);
const h=await ready({files}),m=h.wb.api.model(),s=h.wb.status();
assert.equal(s.hidden,16);assert.equal(s.steps,0);assert.equal(s.canonical,'GEOMETRY_ONLY');assert.equal(s.omni.resumed,true);
assert.equal(s.context,16);assert.equal(m.context,16);assert.equal(m.scene.geometry.clouds,9);
assert.deepEqual(Object.keys(m).sort(),['axisBits','bits','context','hidden','scale','scene','schema','vocab']);
assert.equal(s.encoding,'volume');assert.equal(s.axisBits,12);assert.equal(s.encodedBitsPerPoint,36);
assert.ok(!Object.values(m).some(ArrayBuffer.isView));assert.equal(m.scene.geometry.count,2304);
assert.equal(h.calls.length,1);assert.equal(h.calls[0].action,'model-list');assert.equal(writes(h).length,0);
assert.equal(h.elements.get('geom-state').textContent,'REDO · MODELL I MINNET');
assert.equal(h.files.get('continuous-checkpoint'),legacy);assert.deepEqual(h.live().geometry.localPositions,m.scene.geometry.localPositions);
await turn();assert.equal(h.wb.status().steps,0);assert.equal(h.busy(),false);assert.equal(h.motion.length,0);
""")

    def test_context_upgrade_uses_nine_cloud_capacity_and_preserves_program_and_short_replay_atomically(self):
        self.run_js(r"""
let old=C.createModel(scene(96),O.OMNI_VOCAB,{hidden:16,seed:20261204});
old=C.attachProgram(old,Uint32Array.from([0x00100093,0x00200113,0x00100073]),{ramBytes:256});
old=(await C.runProcessorAsync(old,{instructions:2,budgetMs:0})).model;
const replay=O.addMaterial(O.initSession(),'abcde').session,packed=await packModel(old,{label:'Short-context machine',learningState:replay}),
 stored=await unpackModel(packed.base64),files=new Map([['geometric-checkpoint',stored]]),snapshot=plain(stored),requests=[];
const h=await ready({files,ensureCapacity:required=>{requests.push(required);return scene(160);}}),m=h.wb.api.model();
assert.deepEqual(requests,[C.requiredPoints(old.hidden,old.vocab.length,old.machine,16)]);
assert.equal(m.context,16);assert.equal(m.scene.geometry.clouds,9);assert.equal(m.scene.geometry.count,1440);
assert.deepEqual(C.inspectProcessor(m),C.inspectProcessor(old));assert.deepEqual(h.wb.api.session(),replay);
for(const name of ['seed','rng','steps','transitions'])assert.equal(C.describe(m)[name],C.describe(old)[name]);
assert.equal(plain(stored),snapshot);assert.equal(files.get('geometric-checkpoint'),stored);assert.equal(writes(h).length,0);
assert.equal(h.wb.status().modelFile.matchesModel,false);
const data=O.prepareDataset(replay,{context:16,maxExamples:64});assert.ok(data.train.groups.includes('replay'));
await h.wb.api.predict('hej ');assert.equal(writes(h).length,1);
const saved=files.get('geometric-checkpoint');assert.equal(saved.model.context,16);assert.deepEqual(C.inspectProcessor(saved.model),C.inspectProcessor(old));
assert.deepEqual(saved.learningState,replay);assert.equal(saved.model.scene.geometry.clouds,9);
const reopened=await ready({files});assert.equal(writes(reopened).length,0);assert.equal(plain(reopened.wb.api.model()),plain(saved.model));
""")

    def test_plain_observations_append_to_the_saved_working_window_and_explicit_rows_replace_it(self):
        self.run_js(r"""
const h=await ready(),original=C.inspect(h.wb.api.model());await h.wb.api.predict('hej');
const first=h.files.get('geometric-checkpoint'),a=C.inspect(first.model),tokens=value=>Array.from(value,token=>first.model.vocab[token]).join('');
assert.equal(tokens(a.input).slice(-3),'hej');assert.equal(first.model.context,16);
const reopened=await ready({files:h.files});await reopened.wb.api.predict(' där');
const continued=reopened.wb.api.model(),b=C.inspect(continued);
assert.equal(tokens(b.input).slice(-7),'hej där');assert.equal(b.steps,original.steps);
for(const name of ['inputW','hiddenBias','outputW','outputBias'])assert.deepEqual(b[name],original[name]);
assert.equal(plain(h.files.get('geometric-checkpoint').model),plain(continued));
await reopened.wb.api.predict('["a","b","c","d"]');
const replaced=C.inspect(reopened.wb.api.model());assert.equal(tokens(replaced.input),'            abcd');
assert.equal(replaced.steps,original.steps);assert.equal(reopened.elements.get('geom-fact-base-context').textContent,'16 symboler');
""")

    def test_accepted_learning_preserves_the_observation_window_across_checkpoint_and_reload(self):
        self.run_js(r"""
for(const worker of [false,true]){
 const pool=computeWorkers(),h=await ready(worker?{computeWorkerFactory:pool.factory}:{now:()=>0});await h.wb.api.predict('hej');
 const window=C.inspect(h.wb.api.model()).input.slice(),result=await h.wb.api.start({maxPasses:1});
 assert.equal(result.service.acceptedPasses,1);assert.equal(result.service.windowRestored,true);assert.equal(result.lastReceipt.windowRestored,true);
 assert.deepEqual(C.inspect(h.wb.api.model()).input,window);assert.deepEqual(C.inspect(h.files.get('geometric-checkpoint').model).input,window);
 if(worker)assert.equal(pool.packets[0].options.preserveWindow,true);
 const reopened=await ready({files:h.files});await reopened.wb.api.predict(' där');
 const state=C.inspect(reopened.wb.api.model());assert.equal(Array.from(state.input,token=>reopened.wb.api.model().vocab[token]).join('').slice(-7),'hej där');
 assert.equal(state.steps,64);
}
""")

    def test_real_mixed_learning_keeps_only_validated_coordinate_updates(self):
        self.run_js(r"""
const h=await ready(),original=plain(h.wb.api.model()),ds=O.prepareDataset(h.wb.api.session(),{maxExamples:64,context:h.wb.status().context});
assert.ok(ds.stats.text>0&&ds.stats.structured>0);const before=C.evaluate(h.wb.api.model(),ds.validation);
const result=await h.wb.api.start({maxPasses:1,add:4});
assert.equal(result.status,'PASS');assert.equal(result.service.stopReason,'PASS_LIMIT');assert.equal(result.service.running,false);
assert.equal(result.service.passes,1,JSON.stringify(result.service));assert.equal(result.service.acceptedPasses,1,JSON.stringify(result.service));assert.equal(result.service.checkpoints,1,JSON.stringify(result.service));
assert.equal(result.steps,64);assert.ok(result.service.validationLoss<before.loss);assert.notEqual(plain(h.wb.api.model()),original);
assert.equal(writes(h).length,2);const f=h.files.get('geometric-checkpoint');
assert.equal(f.kind,'geometric');assert.equal(plain(f.model),plain(h.wb.api.model()));assert.deepEqual(f.learningState,h.wb.api.session());
assert.ok(f.byteLength<1048576);assert.equal(h.operations.at(-1).kind,'geometric-train');assert.ok(h.operations.at(-1).cpuMs>0);
assert.equal(h.motion[0].action,'start');assert.equal(h.motion.at(-1).action,'stop');assert.equal(h.busy(),false);
""")

    def test_next_training_selection_uses_online_train_feedback_and_fixed_grouped_holdouts(self):
        self.run_js(r"""
globalThis.__focusAudit=[];
const factory=await controlledFactory(`const result=await core.trainAsync(...args);globalThis.__focusAudit.push({data:structuredClone(args[1]),feedback:structuredClone(result.trainingFeedback),after:result.after});return result;`);
const h=await ready({factory,now:()=>0}),best=plain(h.wb.api.model()),result=await h.wb.api.start({steps:8,maxPasses:2,minDelta:1}),[first,second]=__focusAudit;
assert.equal(__focusAudit.length,2);assert.ok(Object.keys(first.feedback.counts).length>0);
const feedback=O.collectFeedback(first.data.train,first.feedback),expected=O.prepareDataset(h.wb.api.session(),{context:16,maxExamples:64,trainRound:1,focus:feedback.focus});
assert.deepEqual(second.data.train.contexts,expected.train.contexts);assert.deepEqual(second.data.train.targets,expected.train.targets);assert.deepEqual(second.data.train.groups,expected.train.groups);
for(const name of ['validation','test'])assert.deepEqual(second.data[name],first.data[name]);
const last=O.collectFeedback(second.data.train,second.feedback);assert.deepEqual(result.service.trainingFeedback,last);
assert.deepEqual(Object.keys(result.service.retention.groups).sort(),[...new Set(first.data.validation.groups)].sort());
assert.equal(result.service.retention.toleranceAbsolute,.05);assert.equal(result.service.retention.toleranceRelative,.10);
assert.equal(plain(h.wb.api.model()),best);assert.equal(result.service.acceptedPasses,0);
assert.ok(Number.isFinite(result.service.lastTrialMs));
for(const [name,group]of Object.entries(result.service.groupedMetrics))
 assert.equal(h.elements.get('geom-fact-domain-'+name).textContent,group.loss.toFixed(4)+' / '+result.service.retention.groups[name].anchorLoss.toFixed(4));
const snapshot=h.wb.status();const group=Object.keys(snapshot.service.retention.groups)[0];snapshot.service.retention.groups[group].beforeLoss=-999;
assert.notEqual(h.wb.status().service.retention.groups[group].beforeLoss,-999);
""")

    def test_real_total_gain_cannot_replace_the_best_when_an_old_domain_regresses(self):
        self.run_js(r"""
const h=await ready({now:()=>0}),best=plain(h.wb.api.model()),data=O.prepareDataset(h.wb.api.session(),{context:16,maxExamples:64}),
 reference=await C.trainAsync(h.wb.api.model(),data,{steps:64,learningRate:.2,budgetMs:0,validationExecution:'sequential'});
assert.ok(reference.after.loss+.0005<reference.before.loss,'Fixture must improve the global validation mean');
const result=await h.wb.api.start({maxPasses:1,learningRate:.2});
assert.equal(result.service.acceptedPasses,0);assert.equal(result.service.retentionRejected,1);assert.equal(result.service.retention.accepted,false);
assert.ok(result.service.retention.rejected.includes('state'));const state=result.service.retention.groups.state;
assert.ok(state.afterLoss>state.beforeLoss+state.allowance);assert.equal(state.allowance,Math.max(.05,state.beforeLoss*.10));
assert.equal(result.steps,0);assert.equal(plain(h.wb.api.model()),best);assert.equal(writes(h).length,1);assert.equal(plain(h.files.get('geometric-checkpoint').model),best);
assert.equal(h.elements.get('geom-fact-retention').textContent,'stoppade provet');
assert.ok(h.elements.get('geom-material-status').textContent.includes('tidigare kunskapsområde'));
""")

    def test_retention_anchors_reject_cumulative_drift_and_survive_pause_and_new_training_material(self):
        self.run_js(r"""
// Test the production scalar gate with a cumulative .04 + .04 loss drift.
// These analytical metrics never enter a model, learner or checkpoint.
const source=(await readFile(new URL('./qml/components/engine/RelationCloudGeometricWorkbench.js',import.meta.url),'utf8')).replace(/\r\n/g,'\n'),
 start=source.indexOf('function retention('),end=source.indexOf('\n}\n',start)+2,
 gate=new Function('RETENTION_ABSOLUTE','RETENTION_RELATIVE',source.slice(start,end)+';return retention;')(.05,.10),
 metric=loss=>({groupedMetrics:{state:{loss,examples:8}}});
assert.equal(gate(metric(.2),metric(.24),['state'],{state:.2}).accepted,true);
assert.equal(gate(metric(.24),metric(.28),['state'],{state:.24}).accepted,true);
assert.equal(gate(metric(.24),metric(.28),['state'],{state:.2}).accepted,false);
const h=await ready({now:()=>0}),accepted=await h.wb.api.start({maxPasses:1,learningRate:.025});
assert.equal(accepted.service.acceptedPasses,1);const anchors=accepted.service.retentionAnchors;
assert.ok(Object.keys(anchors).length>=6);
for(const [name,value] of Object.entries(anchors))assert.equal(value,Math.min(accepted.service.retention.groups[name].beforeLoss,accepted.service.groupedMetrics[name].loss));
const rejected=await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});assert.deepEqual(rejected.service.retentionAnchors,anchors);
await h.wb.api.addMaterial('Ny egen övning får samma tidigare kunskapsområden skyddade.');
const next=await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});assert.deepEqual(next.service.retentionAnchors,anchors);
const reopened=await ready({files:h.files});assert.equal(reopened.wb.status().service,null);
const measured=await reopened.wb.api.start({steps:1,maxPasses:1,minDelta:1});
for(const [name,value] of Object.entries(measured.service.retentionAnchors))assert.equal(value,measured.service.retention.groups[name].beforeLoss);
""")

    def test_pause_discards_inflight_trial_but_flushes_shared_material_and_exactly_resumes(self):
        self.run_js(r"""
const h=await ready(),job=h.wb.api.start({steps:32});
// Preparation now yields before numerical work. This case specifically
// interrupts a trial that has begun updating, rather than its preparation.
await until(()=>h.wb.status().service?.currentPassUpdates>0&&h.motion.some(v=>v.action==='start'));
const first=await h.wb.api.addMaterial('Energi kan mätas och samband kan prövas.'),second=await h.wb.api.addMaterial('{"input":["f","3","2","_"],"target":"6"}');
assert.equal(first.status,'QUEUED');assert.equal(second.status,'QUEUED');assert.equal(h.wb.status().omni.pending,2);
const began=performance.now();h.wb.api.pause();const result=await job;
assert.equal(result.status,'PASS');assert.equal(result.service.stopReason,'PAUSED');assert.ok(performance.now()-began<5000);
assert.equal(result.omni.pending,0);assert.equal(result.omni.revision,2);assert.equal(result.omni.materials,2);
assert.equal(result.service.acceptedPasses,0);assert.equal(result.steps,0);assert.equal(result.service.interruptedPasses,1);
const model=plain(h.wb.api.model()),session=h.wb.api.session(),writeCount=writes(h).length;
assert.equal(writeCount,2);const next=await ready({files:h.files});
assert.equal(plain(next.wb.api.model()),model);assert.deepEqual(next.wb.api.session(),session);assert.equal(writes(next).length,0);
assert.equal(next.wb.status().running,false);await turn();assert.equal(plain(next.wb.api.model()),model);
const continued=await next.wb.api.start({steps:2,maxPasses:1});
assert.ok(continued.service.attemptedUpdates>=2);assert.equal(continued.omni.revision,2);assert.equal(continued.service.passes,1);
""")

    def test_prediction_consumes_live_coordinates_and_persists_only_geometric_registers(self):
        self.run_js(r"""
const h=await ready(),m=h.wb.api.model(),state=C.inspect(m),token=m.vocab.indexOf('a'),logical=state.layout.segments.outputBias.offset+token;
const live=h.live(),g=live.geometry;
const observed=V.read(Geo.observeGeometry(g,live.time),{wordCount:state.words.length});observed.words[logical]=16*1024;
live.geometry.localPositions=V.projectLocal(observed.words,observed.layout,g.localPositions);h.replaceLive(live);
const result=await h.wb.api.predict('hej ');
assert.equal(result.answer,'a');assert.ok(result.probabilities[token]>.99,JSON.stringify({probability:result.probabilities[token],bias:C.inspect(h.wb.api.model()).outputBias[token],token,answer:result.answer}));assert.equal(result.steps,0);assert.equal(result.transitions,3);
assert.equal(C.inspect(h.wb.api.model()).outputBias[token],16);assert.equal(h.elements.get('geom-answer').textContent.startsWith('a ·'),true);
assert.equal(writes(h).length,1);assert.equal(h.files.get('geometric-checkpoint').kind,'geometric');
assert.equal(h.operations.at(-1).kind,'geometric-predict');assert.equal(h.wb.status().canonical,'GEOMETRY_ONLY');
""")

    def test_hidden_read_cancellation_cannot_resume_or_commit_late(self):
        self.run_js(r"""
const gate=deferred(),h=harness({readGate:gate.promise});h.wb.setVisible(true);const before=plain(h.wb.api.model()),job=h.wb.api.prepare();
await until(()=>h.calls.length===1);h.wb.setVisible(false);const result=await job;assert.equal(result.status,'CANCELLED');
gate.resolve();await turn();await turn();assert.equal(plain(h.wb.api.model()),before);assert.equal(h.wb.status().omni.resumed,false);
assert.equal(writes(h).length,0);assert.equal(h.busy(),false);assert.equal(h.motion.length,0);
delete h.options.readGate;h.wb.setVisible(true);await h.wb.api.prepare();assert.equal(h.wb.status().omni.resumed,true);
""")

    def test_cancelled_write_and_post_replace_error_require_verified_reload_before_retry(self):
        self.run_js(r"""
for(const mode of ['cancel','error','invalid-ack']){
 const gate=deferred(),h=await ready(),before=plain(h.wb.api.model());
 if(mode==='cancel')h.options.writeGate=gate.promise;else if(mode==='error')h.options.writeError=true;else h.options.badAck=true;
 const job=h.wb.api.addMaterial('Kunskap kan sparas mellan försök.').catch(error=>({error:error.message}));await until(()=>h.files.has('geometric-checkpoint'));
 if(mode==='cancel')h.wb.setVisible(false);
 const value=await job;assert.ok(value.status==='CANCELLED'||value.error);
 assert.equal(h.wb.status().omni.saveUncertain,true);assert.equal(h.wb.status().omni.revision,0);assert.equal(plain(h.wb.api.model()),before);
 const count=writes(h).length;await assert.rejects(h.wb.api.addMaterial('Ett nytt försök utan återläsning.'),/UNCERTAIN|NOT_ACTIVE/);assert.equal(writes(h).length,count);
 gate.resolve();delete h.options.writeGate;delete h.options.writeError;delete h.options.badAck;await turn();h.wb.setVisible(true);await h.wb.api.prepare();
 assert.equal(h.wb.status().omni.saveUncertain,false);assert.equal(h.wb.status().omni.revision,1);assert.equal(writes(h).length,count);
 assert.equal(h.wb.status().steps,0);assert.equal(h.wb.api.session().materials.length,1);
}
""")

    def test_failed_or_corrupt_checkpoint_read_preserves_current_model_without_new_writes(self):
        self.run_js(r"""
const saved=await ready();await saved.wb.api.addMaterial('Geometri och kunskap hör ihop.');
for(const defect of ['corrupt','readError']){
 const h=harness({files:saved.files,[defect]:true});h.wb.setVisible(true);const before=plain(h.wb.api.model());
 await assert.rejects(h.wb.api.prepare(),/MODEL_|TEST_READ_ERROR/);assert.equal(plain(h.wb.api.model()),before);
 assert.equal(h.wb.status().omni.revision,0);assert.equal(h.wb.status().omni.resumed,false);assert.equal(writes(h).length,0);assert.equal(h.busy(),false);
}
""")

    def test_pending_material_queue_is_bounded_and_cancel_does_not_flush(self):
        self.run_js(r"""
const h=await ready(),job=h.wb.api.start({steps:32});await until(()=>h.wb.status().service?.running&&h.motion.some(v=>v.action==='start'));
const before=writes(h).length;
for(let i=0;i<16;i++)await h.wb.api.addMaterial('övning '+i+' visar ett nytt mönster.');
await assert.rejects(h.wb.api.addMaterial('Ett sjuttonde material får vänta.'),/QUEUE_FULL/);
assert.equal(h.wb.status().omni.pending,16);assert.ok(h.wb.status().omni.pendingBytes<=8192);
h.wb.setVisible(false);const result=await job;assert.equal(result.status,'CANCELLED');assert.equal(writes(h).length,before);
assert.equal(h.wb.status().omni.revision,0);assert.equal(h.wb.status().steps,0);assert.equal(h.busy(),false);
""")

    def test_idle_hidden_workbench_cannot_clear_another_owners_busy_or_motion(self):
        self.run_js(r"""
const h=await ready(),calls=h.motion.length,continuous=h.continuous.length;h.setExternalBusy(true);h.wb.setVisible(false);
assert.equal(h.busy(),true);assert.equal(h.motion.length,calls);assert.equal(h.continuous.length,continuous);assert.equal(h.wb.status().running,false);
""")

    def test_explicit_reentry_restores_same_model_after_diagnostics_but_unsafe_owned_cells_fail(self):
        self.run_js(r"""
const h=await ready();await h.wb.api.addMaterial('En modell ska behålla sitt tillstånd.');
const retained=plain(h.wb.api.model()),replay=h.wb.api.session();h.wb.setVisible(false);
h.replaceLive(scene());h.setLiveOwned(false);h.wb.setVisible(true);await h.wb.api.prepare();
assert.equal(plain(h.wb.api.model()),retained);assert.deepEqual(h.wb.api.session(),replay);
assert.equal(plain(h.live()),plain(h.wb.api.model().scene));
h.wb.setVisible(false);const unsafe=h.live();unsafe.geometry.localPositions.fill(0,0,3);h.replaceLive(unsafe);
assert.throws(()=>h.wb.setVisible(true),/UNSAFE|DEGENERATE|GEOMETRY_|GEOMETRIC_/);
assert.equal(plain(h.wb.api.model()),retained);assert.deepEqual(h.live().geometry.localPositions.slice(0,3),new Float32Array(3));
""")

    def test_uncertain_recovery_keeps_unsaved_inputs_instead_of_silently_discarding_them(self):
        self.run_js(r"""
const h=await ready();await h.wb.api.addMaterial('Det första materialet är sparat.');
h.options.failBeforeReplace=true;
await assert.rejects(h.wb.api.addMaterial('Det andra materialet får inte försvinna.'),/TEST_BEFORE_REPLACE_ERROR/);
assert.equal(h.wb.status().omni.saveUncertain,true);assert.equal(h.wb.status().omni.pending,1);
delete h.options.failBeforeReplace;const before=writes(h).length;await h.wb.api.prepare();
assert.equal(h.wb.status().omni.revision,1);assert.equal(h.wb.status().omni.pending,1);assert.equal(writes(h).length,before);
const job=h.wb.api.start({steps:2});await until(()=>h.wb.status().service?.running);h.wb.api.pause();const result=await job;
assert.equal(result.service.stopReason,'PAUSED');assert.equal(result.omni.pending,0);assert.equal(result.omni.revision,2);
assert.equal(h.files.get('geometric-checkpoint').learningState.materials.length,2);
""")

    def test_read_and_invoked_write_have_bounded_deadlines_without_automatic_write_retry(self):
        self.run_js(r"""
const fastTimer=(fn,ms)=>setTimeout(fn,ms===30000?0:ms),clearTimer=id=>clearTimeout(id);
const blocked=harness({readGate:new Promise(()=>{}),setTimer:fastTimer,clearTimer});blocked.wb.setVisible(true);
await assert.rejects(blocked.wb.api.prepare(),/GEOMETRIC_READ_TIMEOUT/);assert.equal(blocked.wb.status().omni.resumed,false);assert.equal(writes(blocked).length,0);
const h=await ready({setTimer:fastTimer,clearTimer});h.options.writeGate=new Promise(()=>{});
await assert.rejects(h.wb.api.addMaterial('Tidsspärren ska bevara den bekräftade modellen.'),/GEOMETRIC_SAVE_TIMEOUT/);
assert.equal(h.wb.status().omni.saveUncertain,true);const count=writes(h).length;
await assert.rejects(h.wb.api.addMaterial('Ingen automatisk omsparning.'),/UNCERTAIN/);assert.equal(writes(h).length,count);
""")

    def test_short_real_budget_cannot_checkpoint_a_partially_scored_trial(self):
        self.run_js(r"""
const h=await ready();await h.wb.api.addMaterial('Ett ofullständigt prov får inte ersätta modellen.');
const retained=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
const result=await h.wb.api.start({budgetSeconds:.05,steps:32,maxPasses:1});
assert.equal(result.status,'PASS');assert.equal(result.service.stopReason,'BUDGET');assert.equal(result.service.passes,1);
assert.equal(result.service.acceptedPasses,0);assert.equal(result.service.checkpoints,0);assert.equal(result.steps,0);
assert.equal(plain(h.wb.api.model()),retained);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);
assert.equal(result.lastReceipt,null);assert.equal(h.busy(),false);assert.equal(h.motion.at(-1).action,'stop');
""")

    def test_zero_budget_continues_bounded_unscored_trials_without_committing_them(self):
        self.run_js(r"""
// Advance only the injected monotonic clock, not the numerical kernel. Each
// real coordinate-core call reaches its 15 s deadline before full scoring.
let time=0;const h=await ready({now:()=>time+=20000});
await h.wb.api.addMaterial('En paus ska kunna följa flera tidsbegränsade försök.');
const retained=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
const result=await h.wb.api.start({budgetSeconds:0,steps:2,maxPasses:2});
assert.equal(result.status,'PASS');assert.equal(result.service.stopReason,'PASS_LIMIT');assert.equal(result.service.passes,2);
assert.equal(result.service.continuous,true);assert.equal(result.service.acceptedPasses,0);assert.equal(result.service.checkpoints,0);
assert.equal(result.service.validationLoss,null);assert.equal(result.steps,0);assert.equal(plain(h.wb.api.model()),retained);
assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);assert.equal(h.busy(),false);
""")

    def test_completed_improvement_returned_after_service_deadline_is_not_checkpointed(self):
        self.run_js(r"""
globalThis.__deadlineAudit={time:0};
const factory=await controlledFactory(`const result=await core.trainAsync(...args);globalThis.__deadlineAudit.losses=[result.before.loss,result.after.loss];globalThis.__deadlineAudit.time=1001;return result;`);
const h=await ready({factory,now:()=>globalThis.__deadlineAudit.time});
await h.wb.api.addMaterial('En sen förbättring får inte skriva över modellfilen.');
const retained=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
const result=await h.wb.api.start({budgetSeconds:1,steps:32,maxPasses:1});
assert.ok(__deadlineAudit.losses[1]<__deadlineAudit.losses[0]);assert.equal(result.service.attemptedUpdates,32);
assert.equal(result.service.stopReason,'BUDGET');assert.equal(result.service.acceptedPasses,0);assert.equal(result.service.checkpoints,0);
assert.equal(result.steps,0);assert.equal(plain(h.wb.api.model()),retained);assert.equal(h.files.get('geometric-checkpoint'),saved);
assert.equal(writes(h).length,count);assert.equal(result.omni.saveUncertain,false);
""")

    def test_growth_only_iteration_uses_remaining_service_time_after_template_preparation(self):
        self.run_js(r"""
for(const expired of [true,false]){
 globalThis.__deadlineAudit={time:0,budgets:[]};
 const factory=await controlledFactory(`const result=await core.trainAsync(...args);globalThis.__deadlineAudit.time=100;return result;`,
  `globalThis.__deadlineAudit.budgets.push(args[2].budgetMs);return await core.growCandidateAsync(...args);`);
 // Keep the retained model below the automatic90% reserve trigger. This
 // case isolates the prospective growth template's remaining time budget.
 const base=C.createModel(scene(168),O.OMNI_VOCAB,{hidden:28,context:16,seed:20261204}),packed=await packModel(base,{label:'Deadline fixture',learningState:O.initSession()});
 const stored=await unpackModel(packed.base64),files=new Map([['geometric-checkpoint',stored]]);let templates=0;
 const h=await ready({factory,files,now:()=>globalThis.__deadlineAudit.time,ensureCapacity:required=>{
  templates++;assert.ok(required>1512);assert.equal(required,C.requiredPoints(36,64,null,16));const larger=scene(256);
  globalThis.__deadlineAudit.time=expired?1001:200;return larger;
 }}),retained=plain(h.wb.api.model());
 const primed=await h.wb.api.start({steps:2,maxPasses:4,minDelta:1});
 assert.equal(primed.service.growthAttempts,0);assert.equal(primed.service.growthScheduled,true);assert.equal(templates,0);
 __deadlineAudit.time=0;
 const result=await h.wb.api.start({budgetSeconds:1,steps:2,maxPasses:1,minDelta:1,add:8});
 assert.equal(templates,1);assert.equal(result.service.acceptedPasses,0);assert.equal(result.service.checkpoints,0);
 assert.equal(result.steps,0);assert.equal(plain(h.wb.api.model()),retained);assert.equal(writes(h).length,0);
 assert.equal(h.files.get('geometric-checkpoint'),stored);
 assert.equal(result.service.trialKind,'growth');assert.equal(result.service.growthAttempts,1);
 if(expired){assert.deepEqual(__deadlineAudit.budgets,[]);assert.equal(result.service.attemptedUpdates,0);assert.equal(result.service.stopReason,'BUDGET');}
 else{assert.deepEqual(__deadlineAudit.budgets,[800]);assert.equal(result.service.attemptedUpdates,4);assert.equal(result.service.stopReason,'PASS_LIMIT');}
}
""")

    def test_expired_compute_flushes_admitted_material_using_the_previous_validated_model(self):
        self.run_js(r"""
globalThis.__deadlineAudit={time:0};
const factory=await controlledFactory(`const result=await core.trainAsync(...args);await globalThis.__deadlineAudit.onComplete();globalThis.__deadlineAudit.time=1001;return result;`);
const h=await ready({factory,now:()=>globalThis.__deadlineAudit.time});
await h.wb.api.addMaterial('Tidigare kunskap är bekräftad.');const retained=plain(h.wb.api.model()),count=writes(h).length;
__deadlineAudit.onComplete=async()=>{const result=await h.wb.api.addMaterial('Det nya materialet ska sparas trots en sen provberäkning.');assert.equal(result.status,'QUEUED');};
const result=await h.wb.api.start({budgetSeconds:1,steps:2,maxPasses:1});
assert.equal(result.service.stopReason,'BUDGET');assert.equal(result.service.acceptedPasses,0);assert.equal(result.service.checkpoints,0);
assert.equal(result.steps,0);assert.equal(plain(h.wb.api.model()),retained);assert.equal(result.omni.revision,2);assert.equal(result.omni.pending,0);
assert.equal(writes(h).length,count+1);const saved=h.files.get('geometric-checkpoint');
assert.equal(C.describe(saved.model).steps,0);assert.equal(plain(saved.model),retained);assert.equal(saved.learningState.revision,2);
""")

    def test_v1_checkpoint_expands_context_in_ram_without_reset_or_startup_write_and_resumes(self):
        self.run_js(r"""
const replay=O.addMaterial(O.initSession(),'Geometri kan bära ett fortsatt lärande.').session;
const ds=O.prepareDataset(replay,{maxExamples:16}),initial=C.createLegacyModel(scene(),O.OMNI_VOCAB,{hidden:16,seed:20261204});
const trained=await C.trainAsync(initial,ds,{steps:4,learningRate:.1,budgetMs:0}),legacy=trained.model;
assert.equal(C.describe(legacy).steps,4);const words=C.inspect(legacy).words.slice(),legacyState=C.describe(legacy);
const raw=await packModel(legacy,{label:'V1 learned fixture',learningState:replay}),oldFile=await unpackModel(raw.base64),files=new Map([['geometric-checkpoint',oldFile]]);
const h=await ready({files}),upgraded=h.wb.api.model(),status=h.wb.status(),expected=C.resizeContext(C.migrateModel(legacy),16),expandedWords=C.inspect(expected).words;
assert.equal(upgraded.schema,C.MODEL_SCHEMA);assert.equal(upgraded.axisBits,12);assert.equal(upgraded.context,16);assert.equal(status.modelFile.matchesModel,false);
assert.equal(status.modelFile.schema,C.LEGACY_MODEL_SCHEMA);assert.equal(status.modelFile.migratedTo,C.MODEL_SCHEMA);
assert.equal(writes(h).length,0);assert.equal(h.files.get('geometric-checkpoint'),oldFile);assert.equal(oldFile.base64,raw.base64);
assert.deepEqual(C.inspect(upgraded).words,expandedWords);assert.deepEqual(h.wb.api.session(),replay);
for(const name of ['seed','rng','steps','transitions'])assert.equal(C.describe(upgraded)[name],legacyState[name]);
assert.ok(h.elements.get('geom-material-status').textContent.includes('längre sammanhang'));
const shortInput=O.encodeInput('hej ',legacy),longInput=O.encodeInput('hej ',upgraded);
assert.deepEqual(C.forward(upgraded,longInput).probabilities,C.forward(legacy,shortInput).probabilities);
const expandedDataset=O.prepareDataset(replay,{maxExamples:16,context:16}),nextUpgraded=await C.trainAsync(upgraded,expandedDataset,{steps:1,learningRate:.1,budgetMs:0});
const job=h.wb.api.start({steps:32});await until(()=>h.wb.status().service?.running);h.wb.api.pause();const stopped=await job;
assert.equal(stopped.service.stopReason,'PAUSED');assert.equal(stopped.steps,4);assert.equal(writes(h).length,1);
const current=h.files.get('geometric-checkpoint');assert.equal(current.model.schema,C.MODEL_SCHEMA);assert.equal(stopped.modelFile.matchesModel,true);
assert.deepEqual(C.inspect(current.model).words,expandedWords);assert.deepEqual(current.learningState,replay);
const resumed=await ready({files:h.files});assert.equal(writes(resumed).length,0);assert.equal(resumed.wb.status().modelFile.matchesModel,true);
assert.deepEqual(C.inspect(resumed.wb.api.model()).words,expandedWords);
const continued=await C.trainAsync(resumed.wb.api.model(),expandedDataset,{steps:1,learningRate:.1,budgetMs:0});
assert.deepEqual(C.inspect(continued.model).words,C.inspect(nextUpgraded.model).words);assert.deepEqual(C.inspect(legacy).words,words);
""")

    def test_xyz_point_edit_changes_saved_live_inference_without_changing_training_counters(self):
        self.run_js(r"""
const h=await ready(),original=h.wb.api.model(),before=C.inspect(original),word=before.layout.segments.outputW.offset+8,id=before.pointIds[word];
const tokens=O.encodeInput('hej ',original),initial=C.forward(original,tokens),oldPoint=C.inspectPoint(original,id);
const moved=await h.wb.api.movePoint(id,[.21,-.31,.27]),edited=h.wb.api.model(),after=C.inspect(edited),point=C.inspectPoint(edited,id);
assert.equal(moved.status,'PASS');assert.equal(point.pointId,id);assert.equal(moved.lastReceipt.operation,'GEOMETRISK XYZ-REDIGERING');
assert.ok(point.localPosition.every((value,axis)=>value!==oldPoint.localPosition[axis]));assert.ok(Math.hypot(...point.localPosition)<=1);
assert.notDeepEqual(after.outputW,before.outputW);for(const name of ['seed','rng','steps','transitions'])assert.equal(after[name],before[name]);
assert.equal(edited.scene.time,original.scene.time);assert.equal(writes(h).length,1);
const stored=h.files.get('geometric-checkpoint');assert.equal(plain(stored.model),plain(edited));assert.equal(stored.model.schema,C.MODEL_SCHEMA);
assert.deepEqual((await h.wb.api.readPoint(id)).localPosition,point.localPosition);assert.equal(writes(h).length,1);
const expected=C.forward(edited,tokens);assert.notDeepEqual(expected.probabilities,initial.probabilities);
const actual=await h.wb.api.predict('hej ');assert.equal(actual.answer,expected.answer);assert.deepEqual(actual.probabilities,Array.from(expected.probabilities));
assert.equal(actual.steps,before.steps);assert.equal(actual.transitions,before.transitions+3);
assert.equal(h.elements.get('geom-point-id').value,String(id));assert.ok(h.elements.get('geom-point-result').textContent.includes('12 bit per axel'));
""")

    def test_xyz_invalid_or_counter_cell_edit_fails_atomically_and_controls_lock_during_run(self):
        self.run_js(r"""
const h=await ready({selection:()=>7}),selected=await h.wb.api.readPoint();assert.equal(selected.pointId,7);assert.equal(writes(h).length,0);
const retained=plain(h.wb.api.model());await assert.rejects(h.wb.api.movePoint(7,[2,0,0]),/VOLUME_/);
assert.equal(plain(h.wb.api.model()),retained);assert.equal(writes(h).length,0);
const state=C.inspect(h.wb.api.model()),counterPoint=state.pointIds[state.layout.segments.steps.offset];
await assert.rejects(h.wb.api.movePoint(counterPoint,[.21,-.31,.27]),/GEOMETRIC_|VOLUME_/);
assert.equal(plain(h.wb.api.model()),retained);assert.equal(writes(h).length,0);
const job=h.wb.api.start({steps:32});await until(()=>h.wb.status().service?.running&&h.motion.some(value=>value.action==='start'));
for(const id of ['geom-point-id','geom-point-x','geom-point-y','geom-point-z','geom-point-read','geom-point-write'])assert.equal(h.elements.get(id).disabled,true);
await assert.rejects(h.wb.api.movePoint(7,[.1,.2,.3]),/GEOMETRIC_BUSY/);h.wb.api.pause();await job;
for(const id of ['geom-point-id','geom-point-x','geom-point-y','geom-point-z','geom-point-read','geom-point-write'])assert.equal(h.elements.get(id).disabled,false);
""")

    def test_native_ternary_relation_reads_shared_points_without_replacing_learned_words(self):
        self.run_js(r"""
const h=await ready(),initial=h.wb.api.model(),words=C.inspect(initial).words,
 n=initial.scene.geometry.count,origin=n-3,reference=n-2,point=n-1;
// These final physical points lie outside the current interleaved word prefix.
await h.wb.api.movePoint(origin,[0,0,0]);await h.wb.api.movePoint(reference,[.5,0,0]);
await h.wb.api.movePoint(point,[-.3,0,0]);
const query={point,origin,reference},positive=await h.wb.api.readRelation(query);
assert.equal(positive.state,'POSITIVE');assert.equal(positive.value,1);
assert.deepEqual(C.inspect(h.wb.api.model()).words,words,'native query/edit changed existing learned words');
await h.wb.api.movePoint(point,[0,.4,.1]);
const neutral=await h.wb.api.readRelation(query),uncertain=await h.wb.api.readRelation({...query,noise:.2});
assert.equal(neutral.state,'NEUTRAL');assert.equal(neutral.value,0);
assert.equal(uncertain.state,'UNSETTLED');assert.equal(uncertain.value,null,'ambiguous read became ternary zero');
const batch=await h.wb.api.readRelations([query,{...query,noise:.2}]);assert.deepEqual(batch,[neutral,uncertain]);
batch[0].bounds[0]=-99;assert.deepEqual(await h.wb.api.readRelation(query),neutral,'batch output leaked state');
const before=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint');
await h.wb.api.readRelation(query);assert.equal(plain(h.wb.api.model()),before,'read mutated coordinate state');
assert.equal(plain(saved.model),before,'native positions did not share the existing checkpoint');
assert.deepEqual(C.inspect(saved.model).words,words);assert.equal(saved.model.scene.geometry.clouds,9);
""")

    def test_four_rejected_rates_change_the_next_real_sample_stream_without_mutating_best(self):
        self.run_js(r"""
globalThis.__samplingAudit=[];
const factory=await controlledFactory(`const result=await core.trainAsync(...args);globalThis.__samplingAudit.push({round:args[2].sampleRound,trainRound:args[1].stats.trainRound,rate:args[2].learningRate,words:Array.from(core.inspect(result.model).words)});return result;`,skipGrowth);
const h=await ready({factory}),retained=plain(h.wb.api.model());
const result=await h.wb.api.start({steps:1,maxPasses:6,minDelta:1});
assert.deepEqual(__samplingAudit.map(v=>v.round),[0,0,0,0,1]);assert.deepEqual(__samplingAudit.map(v=>v.rate),[.1,.05,.2,.025,.0125]);
assert.deepEqual(__samplingAudit.map(v=>v.trainRound),[0,1,2,3,5]);assert.equal(result.service.growthAttempts,1);assert.equal(result.service.passes,6);
assert.notDeepEqual(__samplingAudit[0].words,__samplingAudit[4].words);
assert.equal(result.service.acceptedPasses,0);assert.equal(result.steps,0);assert.equal(plain(h.wb.api.model()),retained);
assert.equal(result.service.samplingTransitions,1);assert.ok(result.service.executedTransitions>result.service.transitions);
assert.equal(writes(h).length,1);assert.equal(plain(h.files.get('geometric-checkpoint').model),retained);
assert.equal(result.service.nextRateIndex,5);assert.equal(result.service.nextSampleRound,2);assert.equal(result.service.nextRatePhase,'FINE');
assert.match(h.elements.get('geom-material-status').textContent,/finare lärsteg/);
""")

    def test_real_fine_trials_reach_the_small_automatic_floor_and_keep_trying_without_weakening_the_gate(self):
        self.run_js(r"""
globalThis.__policyAudit=[];
const factory=await controlledFactory(`const result=await core.trainAsync(...args);globalThis.__policyAudit.push({round:args[2].sampleRound,rate:args[2].learningRate,trainRound:args[1].stats.trainRound,validation:Array.from(args[1].validation.contexts),targets:Array.from(args[1].validation.targets),complete:result.metricsComplete,before:result.before.loss,after:result.after.loss});return result;`);
const h=await ready({factory,now:()=>0}),best=plain(h.wb.api.model()),validation=O.prepareDataset(h.wb.api.session(),{maxExamples:64,context:h.wb.status().context}).validation;
const result=await h.wb.api.start({steps:1,maxPasses:12,minDelta:1,budgetSeconds:0});
assert.equal(result.service.stopReason,'PASS_LIMIT');assert.equal(result.service.continuous,true);assert.equal(result.service.passes,12);
assert.equal(result.service.acceptedPasses,0);assert.equal(result.service.growthAttempts,2);assert.equal(result.steps,0);
assert.deepEqual(__policyAudit.map(v=>v.rate),[.1,.05,.2,.025,.0125,.00625,.003125,.0015625,.00078125,.0125]);
assert.deepEqual(__policyAudit.map(v=>v.round),[0,0,0,0,1,2,3,4,5,6]);
assert.deepEqual(__policyAudit.map(v=>v.trainRound),[0,1,2,3,5,6,7,8,10,11]);
for(const trial of __policyAudit){assert.equal(trial.complete,true);assert.deepEqual(trial.validation,Array.from(validation.contexts));assert.deepEqual(trial.targets,Array.from(validation.targets));assert.ok(!(trial.after+1<trial.before));}
assert.equal(result.service.nextRateIndex,5);assert.equal(result.service.nextSampleRound,7);
assert.equal(plain(h.wb.api.model()),best);assert.equal(writes(h).length,1);assert.equal(plain(h.files.get('geometric-checkpoint').model),best);
// Small automatic steps do not change admission of externally supplied rates.
await assert.rejects(h.wb.api.start({steps:1,maxPasses:1,learningRate:.00078125}),/GEOMETRIC_RATE_INVALID/);
assert.equal(plain(h.wb.api.model()),best);assert.equal(writes(h).length,1);
""")

    def test_fine_acceptance_retains_its_rate_while_deadline_cancel_and_new_material_preserve_the_best_gate(self):
        self.run_js(r"""
globalThis.__fineAudit={time:0,expire:false,cancel:false,trials:[]};let h;
const factory=await controlledFactory(`const result=await core.trainAsync(...args);globalThis.__fineAudit.trials.push({round:args[2].sampleRound,rate:args[2].learningRate,before:result.before.loss,after:result.after.loss});if(globalThis.__fineAudit.expire)globalThis.__fineAudit.time=1001;return result;`);
h=await ready({factory,now:()=>__fineAudit.time,geometryPhase:event=>{if(event&&__fineAudit.cancel)h.wb.api.cancel();}});
await h.wb.api.start({steps:1,maxPasses:4,minDelta:1});
const growth=await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});
assert.equal(growth.service.lastGrowthReceipt.matched,true);assert.equal(growth.service.lastGrowthReceipt.accepted,false);
assert.equal(growth.service.nextRateIndex,4);assert.equal(growth.service.nextSampleRound,1,'rejected growth advanced sampling twice');
const learned=await h.wb.api.start({steps:32,maxPasses:1});
assert.equal(learned.service.acceptedPasses,1);assert.equal(learned.steps,32);assert.ok(learned.service.validationLoss+.0005<learned.service.initialValidationLoss);
assert.equal(learned.service.ratePhase,'FINE');assert.equal(learned.service.nextRateIndex,4);assert.equal(learned.service.nextSampleRound,0);
assert.deepEqual(__fineAudit.trials.map(t=>[t.round,t.rate]),[[0,.1],[0,.05],[0,.2],[0,.025],[1,.0125]]);
const best=plain(h.wb.api.model()),stored=h.files.get('geometric-checkpoint'),count=writes(h).length;
__fineAudit.expire=true;const late=await h.wb.api.start({steps:32,maxPasses:1,budgetSeconds:1});
assert.ok(__fineAudit.trials.at(-1).after+.0005<__fineAudit.trials.at(-1).before,'deadline case needs a real improvement');
assert.equal(__fineAudit.trials.at(-1).rate,.0125);assert.equal(__fineAudit.trials.at(-1).round,0);
assert.equal(late.service.stopReason,'BUDGET');assert.equal(late.service.acceptedPasses,0);assert.equal(late.service.nextRateIndex,4);assert.equal(late.service.nextSampleRound,0);
assert.equal(plain(h.wb.api.model()),best);assert.equal(h.files.get('geometric-checkpoint'),stored);assert.equal(writes(h).length,count);
__fineAudit.expire=false;__fineAudit.time=0;__fineAudit.cancel=true;
const cancelled=await h.wb.api.start({steps:32,maxPasses:1});assert.equal(cancelled.status,'CANCELLED');
assert.equal(cancelled.service.nextRateIndex,4);assert.equal(cancelled.service.nextSampleRound,0);
assert.equal(plain(h.wb.api.model()),best);assert.equal(h.files.get('geometric-checkpoint'),stored);assert.equal(writes(h).length,count);
__fineAudit.cancel=false;await h.wb.api.addMaterial('Ny kunskap ska åter prövas från den grova lärföljden.');
assert.equal(h.wb.status().service.nextRateIndex,0);assert.equal(h.wb.status().service.nextSampleRound,0);
await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});
assert.equal(__fineAudit.trials.at(-1).rate,.1);assert.equal(__fineAudit.trials.at(-1).round,0);assert.equal(plain(h.wb.api.model()),best);
""")

    def test_external_coordinate_change_resets_fine_sampling_without_adopting_a_rejected_trial(self):
        self.run_js(r"""
globalThis.__editAudit=[];
const factory=await controlledFactory(`globalThis.__editAudit.push({rate:args[2].learningRate,round:args[2].sampleRound,trainRound:args[1].stats.trainRound});return await core.trainAsync(...args);`);
const h=await ready({factory,now:()=>0});await h.wb.api.start({steps:1,maxPasses:6,minDelta:1});
assert.equal(h.wb.status().service.nextRateIndex,5);const live=h.live(),last=live.geometry.count-1;
live.geometry.localPositions.set([.13,.17,-.11],last*3);h.replaceLive(live);
const result=await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});
assert.deepEqual(__editAudit.at(-1),{rate:.1,round:0,trainRound:0});assert.equal(result.service.acceptedPasses,0);assert.equal(result.steps,0);
assert.deepEqual(h.wb.api.model().scene.geometry.localPositions.subarray(last*3,last*3+3),live.geometry.localPositions.subarray(last*3,last*3+3));
""")

    def test_explicit_rate_advances_round_and_replay_change_resets_sampling(self):
        self.run_js(r"""
globalThis.__samplingAudit=[];
const factory=await controlledFactory(`const result=await core.trainAsync(...args);globalThis.__samplingAudit.push({round:args[2].sampleRound,rate:args[2].learningRate});return result;`,skipGrowth);
const h=await ready({factory}),retained=plain(h.wb.api.model());
await h.wb.api.start({steps:1,maxPasses:2,minDelta:1,learningRate:.025});
assert.deepEqual(__samplingAudit.map(v=>v.round),[0,1]);assert.deepEqual(__samplingAudit.map(v=>v.rate),[.025,.025]);
assert.equal(plain(h.wb.api.model()),retained);
await h.wb.api.addMaterial('Ny kunskap får en egen följd av kontrollerade försök.');
await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});
assert.deepEqual(__samplingAudit[2],{round:0,rate:.1});assert.equal(h.wb.api.session().revision,1);
assert.equal(plain(h.wb.api.model()),retained);
""")

    def test_accepted_best_resets_rate_cycle_while_retaining_actual_learning(self):
        self.run_js(r"""
globalThis.__samplingAudit=[];
const factory=await controlledFactory(`const result=await core.trainAsync(...args);globalThis.__samplingAudit.push({round:args[2].sampleRound,rate:args[2].learningRate});return result;`,skipGrowth);
const h=await ready({factory});await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});
const learned=await h.wb.api.start({steps:32,maxPasses:1});assert.equal(learned.service.acceptedPasses,1);assert.equal(learned.steps,32);
const best=plain(h.wb.api.model());await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});
assert.deepEqual(__samplingAudit,[{round:0,rate:.1},{round:0,rate:.05},{round:0,rate:.1}]);
assert.equal(plain(h.wb.api.model()),best);assert.equal(h.wb.status().steps,32);
""")

    def test_four_real_improvements_schedule_one_matched_growth_iteration_with_fixed_holdouts(self):
        output=self.run_js(r"""
globalThis.__growthAudit=[];
const audit=`const [m,d,o]=args;globalThis.__growthAudit.push({kind:KIND,trainRound:d.stats.trainRound,validation:Array.from(d.validation.contexts),targets:Array.from(d.validation.targets),test:Array.from(d.test.contexts),count:d.train.count});`;
const factory=await controlledFactory(audit.replace('KIND',"'training'")+`return await core.trainAsync(...args);`,
 audit.replace('KIND',"'growth'")+`return await core.growCandidateAsync(...args);`);
const h=await ready({factory}),base=O.prepareDataset(O.initSession(),{maxExamples:64,context:h.wb.status().context}),result=await h.wb.api.start({maxPasses:5,learningRate:.025});
assert.deepEqual(__growthAudit.map(v=>v.kind),['training','training','training','training','growth'],JSON.stringify(result.service));
assert.deepEqual(__growthAudit.map(v=>v.trainRound),[0,1,2,3,4]);
for(const entry of __growthAudit){assert.equal(entry.count,64);assert.deepEqual(entry.validation,Array.from(base.validation.contexts));assert.deepEqual(entry.targets,Array.from(base.validation.targets));assert.deepEqual(entry.test,Array.from(base.test.contexts));}
assert.equal(result.service.growthAttempts,1);assert.equal(result.service.lastGrowthReceipt.scheduledBy,'FOUR_ACCEPTED_BESTS');
const receipt=result.service.lastGrowthReceipt;assert.equal(receipt.status,'PASS');assert.equal(receipt.matched,true);
assert.equal(receipt.widthBefore,16);assert.equal(receipt.widthCandidate,17);assert.equal(receipt.requestedAdd,1);assert.equal(receipt.pointsBefore,2304);assert.equal(receipt.pointsRetained,2304);
assert.equal(result.service.attemptedUpdates,384);assert.ok(result.service.acceptedPasses>=4);assert.ok(result.service.validationLoss<result.service.initialValidationLoss-.2);
if(receipt.accepted){assert.ok(receipt.afterLoss+.0005<receipt.beforeLoss);assert.equal(result.hidden,receipt.widthRetained);}
else{assert.equal(result.hidden,16);assert.equal(receipt.acceptedReason,'NO_VALIDATED_GAIN');}
assert.equal(result.service.growths,Number(receipt.acceptedReason==='GROWTH_RETAINED'));
assert.deepEqual(result.memoryUsage,C.describe(h.wb.api.model()).memoryUsage);assert.equal(result.requiredPoints,C.requiredPoints(result.hidden,64,null,16));assert.equal(result.requiredWords,C.requiredWords(result.hidden,64,null,16));
assert.equal(result.memoryUsage.usedPoints,result.requiredPoints);assert.equal(result.memoryUsage.usedWords,result.requiredWords);
assert.equal(result.service.datasetCoverage.selected,64);assert.equal(result.service.trainRound,4);assert.equal(result.service.nextTrainRound,5);
assert.ok(h.elements.get('geom-growth-result').textContent.includes('kontroll'));
const saved=h.files.get('geometric-checkpoint');assert.deepEqual(C.inspect(saved.model).words,C.inspect(h.wb.api.model()).words);
const reopened=await ready({files:h.files});assert.deepEqual(C.inspect(reopened.wb.api.model()).words,C.inspect(saved.model).words);assert.equal(writes(reopened).length,0);
console.log(JSON.stringify({passes:result.service.passes,accepted:result.service.acceptedPasses,growths:result.service.growths,retainedSteps:result.steps,
 before:result.service.initialValidationLoss,after:result.service.validationLoss,receipt,elapsedMs:result.service.elapsedMs}));
""")
        print('Geometric periodic growth evidence: '+json.dumps(json.loads(output),separators=(',',':')))

    def test_rejected_growth_has_cooldown_and_does_not_duplicate_the_normal_learner(self):
        self.run_js(r"""
globalThis.__growthAudit=[];
const factory=await controlledFactory(`globalThis.__growthAudit.push('training');return await core.trainAsync(...args);`,
 `globalThis.__growthAudit.push('growth');return await core.growCandidateAsync(...args);`);
const h=await ready({factory}),retained=plain(h.wb.api.model()),result=await h.wb.api.start({steps:1,maxPasses:6,minDelta:1});
assert.deepEqual(__growthAudit,['training','training','training','training','growth','training']);
assert.equal(result.service.growthAttempts,1);assert.equal(result.service.growths,0);assert.equal(result.service.attemptedUpdates,7);
assert.equal(result.service.lastGrowthReceipt.matched,true);assert.equal(result.service.lastGrowthReceipt.accepted,false);
assert.equal(result.service.lastGrowthReceipt.acceptedReason,'NO_VALIDATED_GAIN');assert.equal(result.service.growthScheduled,false);
assert.equal(result.service.rejectedSinceGrowth,1);assert.equal(result.service.acceptedPasses,0);assert.equal(result.steps,0);
assert.equal(h.elements.get('geom-fact-growth-attempts').textContent,'1','rejected growth must remain visible as an attempted comparison');
assert.equal(h.elements.get('geom-fact-growths').textContent,'0');
assert.ok(h.elements.get('geom-growth-result').textContent.includes('ingen tillräcklig förbättring'));
assert.equal(plain(h.wb.api.model()),retained);assert.equal(writes(h).length,1);assert.equal(plain(h.files.get('geometric-checkpoint').model),retained);
assert.equal(result.service.trainRound,5);assert.equal(result.service.nextTrainRound,6);assert.equal(result.service.datasetCoverage.selected,64);
""")

    def test_automatic_growth_cycles_modular_increments_with_one_matched_candidate_per_iteration(self):
        self.run_js(r"""
globalThis.__modularGrowth=[];
const factory=await controlledFactory(`return await core.trainAsync(...args);`,
 `const result=await core.growCandidateAsync(...args);globalThis.__modularGrowth.push({add:args[2].add,matched:result.matched,updates:result.updates});return result;`);
const h=await ready({factory,now:()=>0}),best=plain(h.wb.api.model());
const result=await h.wb.api.start({steps:1,maxPasses:20,minDelta:1});
assert.deepEqual(__modularGrowth.map(t=>t.add),[1,2,4,8]);
for(const trial of __modularGrowth){assert.equal(trial.matched,true);assert.equal(trial.updates,2);}
assert.equal(result.service.growthAttempts,4);assert.equal(result.service.passes,20);assert.equal(result.service.attemptedUpdates,24);
assert.equal(result.service.lastGrowthReceipt.widthCandidate,24);assert.equal(result.service.lastGrowthReceipt.requestedAdd,8);
assert.equal(result.service.growths,0);assert.equal(result.service.acceptedPasses,0);assert.equal(result.hidden,16);assert.equal(result.steps,0);
assert.equal(plain(h.wb.api.model()),best);assert.equal(writes(h).length,1);assert.equal(plain(h.files.get('geometric-checkpoint').model),best);
""")

    def test_explicit_growth_accepts_any_integer_one_to_eight_and_clamps_at_the_same_limit(self):
        self.run_js(r"""
for(const add of [1,3,8]){
 const h=await ready({now:()=>0});await h.wb.api.start({steps:1,maxPasses:4,minDelta:1});
 const best=plain(h.wb.api.model()),result=await h.wb.api.start({steps:1,maxPasses:1,minDelta:1,add});
 assert.equal(result.service.growthAttempts,1);assert.equal(result.service.lastGrowthReceipt.requestedAdd,add);
 assert.equal(result.service.lastGrowthReceipt.widthCandidate,16+add);assert.equal(result.service.lastGrowthReceipt.matched,true);
 assert.equal(result.service.attemptedUpdates,2);assert.equal(result.hidden,16);assert.equal(plain(h.wb.api.model()),best);
}
const replay=O.initSession(),base=C.createModel(scene(896),O.OMNI_VOCAB,{hidden:127,context:16,seed:20261204}),packed=await packModel(base,{label:'Bounded growth fixture',learningState:replay});
const h=await ready({now:()=>0,files:new Map([['geometric-checkpoint',await unpackModel(packed.base64)]])});
for(const add of [0,9,.5,NaN,null])await assert.rejects(h.wb.api.start({maxPasses:1,add}),/GEOMETRIC_GROWTH_INVALID/);
await h.wb.api.start({steps:1,maxPasses:4,minDelta:1});const result=await h.wb.api.start({steps:1,maxPasses:1,minDelta:1,add:8});
assert.equal(result.service.lastGrowthReceipt.widthCandidate,128);assert.equal(result.service.lastGrowthReceipt.requestedAdd,8);
assert.equal(result.service.lastGrowthReceipt.matched,true);assert.equal(result.hidden,127);assert.equal(result.service.growths,0);assert.equal(writes(h).length,0);
""")

    def test_incomplete_growth_discards_even_completed_control_and_pause_clears_actual_preview(self):
        self.run_js(r"""
globalThis.__growthBudget={expire:false,time:0};
const factory=await controlledFactory(`return await core.trainAsync(...args);`,
 `const result=await core.growCandidateAsync(...args);if(globalThis.__growthBudget.expire)globalThis.__growthBudget.time=1001;return result;`);
const h=await ready({factory,now:()=>__growthBudget.time});await h.wb.api.addMaterial('Ett ofullständigt större nät får inte ersätta sparad kunskap.');
await h.wb.api.start({steps:1,maxPasses:4,minDelta:1});const retained=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
__growthBudget.expire=true;const stopped=await h.wb.api.start({steps:32,maxPasses:1,budgetSeconds:1});
assert.equal(stopped.service.stopReason,'BUDGET');assert.equal(stopped.service.growthAttempts,1);assert.equal(stopped.service.acceptedPasses,0);
assert.equal(stopped.service.lastGrowthReceipt.accepted,false);assert.equal(stopped.service.lastGrowthReceipt.acceptedReason,'BUDGET');
assert.equal(plain(h.wb.api.model()),retained);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);
// Re-arm from four real rejections, then cancel at a verified geometric phase
// of the growth comparison; the retained best and file must stay exact.
__growthBudget.expire=false;__growthBudget.time=0;
await h.wb.api.start({steps:1,maxPasses:4,minDelta:1});let last='unset',previewCount=0;
const paused=await ready({files:h.files,geometryPhase:event=>{last=event;if(event&&paused.wb.status().service?.trialKind==='growth'){previewCount++;paused.wb.api.pause();}}});
await paused.wb.api.start({steps:1,maxPasses:4,minDelta:1});const before=plain(paused.wb.api.model()),beforeFile=paused.files.get('geometric-checkpoint');
const result=await paused.wb.api.start({steps:32,maxPasses:1});assert.equal(result.service.stopReason,'PAUSED');assert.ok(previewCount>0);assert.equal(last,null);
assert.equal(result.service.acceptedPasses,0);assert.equal(result.service.lastGrowthReceipt.acceptedReason,'CANCELLED');
assert.equal(plain(paused.wb.api.model()),before);assert.equal(paused.files.get('geometric-checkpoint'),beforeFile);
""")

    def test_verified_geometry_is_forwarded_as_trial_validation_and_cleared_on_pause(self):
        self.run_js(r"""
let h,last=null;const events=[];
h=await ready({geometryPhase:event=>{
 last=event;if(!event)return;
 assert.equal(event.verified,true);assert.equal(event.scoring,true);assert.equal(event.scoringLabel,'before');
 assert.equal(h.wb.status().steps,0);assert.equal(h.wb.status().service.activity,'VALIDATING');
 assert.equal(event.scene.geometry.count,h.wb.api.model().scene.geometry.count);
 events.push({phase:event.phase,scoring:event.scoring,updates:event.updates});h.wb.api.pause();
}});
const retained=plain(h.wb.api.model()),result=await h.wb.api.start({steps:32});
assert.ok(events.length>=1);assert.equal(events[0].updates,0);assert.equal(last,null);
assert.equal(result.service.stopReason,'PAUSED');assert.equal(result.service.acceptedPasses,0);assert.equal(plain(h.wb.api.model()),retained);
""")

    def test_cancelled_generation_cannot_publish_a_late_trial_scene(self):
        self.run_js(r"""
let previews=0,last=null;globalThis.__lateGeometry=null;
const factory=await controlledFactory(`globalThis.__lateGeometry=args[2].onGeometryPhase;return await core.trainAsync(...args);`,skipGrowth);
const h=await ready({factory,geometryPhase:event=>{last=event;if(event)previews++;}}),job=h.wb.api.start({steps:32});
await until(()=>typeof __lateGeometry==='function');h.wb.setVisible(false);const result=await job;
assert.equal(result.status,'CANCELLED');assert.equal(last,null);const count=previews;
assert.throws(()=>__lateGeometry({verified:true,phase:'OUTPUT',scoring:false,scoringLabel:null,updates:1,scene:h.wb.api.model().scene}),/GEOMETRIC_CANCELLED/);
assert.equal(previews,count);assert.equal(last,null);assert.equal(h.wb.status().steps,0);
""")

    def test_pass_boundary_keeps_verified_trial_without_replacing_retained_model(self):
        self.run_js(r"""
let last=null;const events=[],holds=[],workers=computeWorkers();
const h=await ready({computeWorkerFactory:workers.factory,
 geometryPhase:event=>{last=event;events.push(event);},geometryHold:reason=>{if(last)holds.push({reason,event:last});}});
await h.wb.api.addMaterial('En arbetsbild är ett prov; sparad kunskap byts bara efter godkänd validering.');
const before=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
const result=await h.wb.api.start({steps:2,maxPasses:2,minDelta:1});
assert.equal(result.service.passes,2);assert.equal(result.service.acceptedPasses,0);
assert.equal(workers.packets.length,2);assert.equal(last,null);
const first=events.findIndex(Boolean),end=events.findLastIndex(Boolean);assert.ok(first>=0&&end>first);
assert.ok(events.slice(first,end+1).every(Boolean),'No retained-pose bounce between ordinary trials');
assert.ok(holds.some(x=>x.reason==='PREPARING'));assert.ok(holds.some(x=>x.reason==='COMPLETING'));
assert.ok(holds.every(x=>x.event.verified&&x.event.scene));
assert.equal(plain(h.wb.api.model()),before);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);
""")

    def test_pause_between_passes_clears_held_trial_immediately_and_flushes_material(self):
        self.run_js(r"""
let h,last=null,paused=false,material;
h=await ready({geometryPhase:event=>last=event,geometryHold:reason=>{
 if(reason!=='PREPARING'||!last||paused)return;
 paused=true;material=h.wb.api.addMaterial('Material mottaget vid passgränsen ska överleva paus.');
 h.wb.api.pause();assert.equal(last,null,'Pause clears the held pose before its preparation continuation');
}});
const before=plain(h.wb.api.model()),result=await h.wb.api.start({steps:2,minDelta:1});await material;
assert.ok(paused);assert.equal(result.service.stopReason,'PAUSED');assert.equal(result.service.passes,1);
assert.equal(result.service.acceptedPasses,0);assert.equal(result.omni.pending,0);assert.equal(result.omni.revision,1);
assert.equal(plain(h.wb.api.model()),before);assert.equal(last,null);assert.equal(h.notices.length,0);
const reloaded=await ready({files:h.files});assert.equal(reloaded.wb.api.session().revision,1);
""")

    def test_pause_during_preparation_drains_material_and_reports_save_uncertainty(self):
        self.run_js(r"""
for(const badAck of [false,true]){
 let h,armed=false,material;
 h=await ready({onObserved:()=>{if(!armed)return;armed=false;
  material=h.wb.api.addMaterial('En paus under förberedelse ska spara inkommet material.');h.wb.api.pause();}});
 const before=plain(h.wb.api.model());h.options.badAck=badAck;armed=true;
 const job=h.wb.api.start({steps:2,minDelta:1});
 if(badAck){await assert.rejects(job,/GEOMETRIC_SAVE_UNVERIFIED/);await material;
  const service=h.wb.status().service;assert.equal(service.state,'STOPPED');assert.equal(service.stopReason,'GEOMETRIC_SAVE_UNVERIFIED');
  assert.equal(service.checkpointUncertain,true);
 }else{const result=await job;await material;assert.equal(result.service.stopReason,'PAUSED');
  assert.equal(result.service.attemptedUpdates,0);assert.equal(result.omni.pending,0);assert.equal(result.omni.revision,1);}
 assert.equal(plain(h.wb.api.model()),before);assert.equal(h.wb.status().running,false);
}
""")


    def test_inspector_coalesces_paints_but_keeps_all_progress_and_selected_geometry_rate(self):
        self.run_js(r"""
globalThis.__paintAudit={rates:[],models:[],progress:[]};let live=null;
const factory=await controlledFactory(`
 const opts=args[2],progress=opts.onProgress;globalThis.__paintAudit.rates.push(opts.geometryHz);
 args[2]={...opts,onProgress:event=>{progress(event);globalThis.__paintAudit.progress.push(liveStatus());}};
 const result=await core.trainAsync(...args);globalThis.__paintAudit.models.push(JSON.stringify(result.model,(_,v)=>ArrayBuffer.isView(v)?Array.from(v):v));return result;
`.replace('liveStatus()','globalThis.__paintStatus()'));
for(const hz of [30,60,120]){
 const h=await ready({factory,now:()=>0,targetHz:()=>hz});globalThis.__paintStatus=()=>h.wb.status().service.currentPassUpdates;
 let paints=0,text=h.elements.get('geom-fact-attempted-updates').textContent;
 Object.defineProperty(h.elements.get('geom-summary'),'textContent',{get:()=>'',set:()=>{throw Error('Fixed inspector rows must not be replaced');}});
 Object.defineProperty(h.elements.get('geom-fact-attempted-updates'),'textContent',{get:()=>text,set:value=>{paints++;text=value;}});
 const result=await h.wb.api.start({steps:8,maxPasses:1,minDelta:1});
 assert.equal(result.service.attemptedUpdates,8);assert.equal(result.service.passes,1);
 assert.ok(paints<8,'Inspector text must not be rewritten for every numerical progress event');
}
assert.deepEqual(__paintAudit.rates,[30,60,120]);
assert.deepEqual(__paintAudit.progress,Array.from({length:3},()=>[1,2,3,4,5,6,7,8]).flat());
assert.equal(__paintAudit.models[0],__paintAudit.models[1]);assert.equal(__paintAudit.models[1],__paintAudit.models[2]);
delete globalThis.__paintAudit;delete globalThis.__paintStatus;
""")

    def test_admitted_file_reports_survive_status_learning_and_publication_without_archive_redecode(self):
        self.run_js(r"""
const P=await import('./qml/components/engine/RelationCloudPagedGeometry.js'),original=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16}),
 guest=C.attachGuest(original,Uint8Array.of(0x73,0,0x10,0),{entry:0}),memory=P.prepareMemory(guest.memory,Geo.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
try{for(let page=0;page<14;page++)P.write32(memory,C.FILE_MEMORY_START+page*4096,page? page:0x31534647);P.write32(memory,C.FILE_MEMORY_START+4,1);}finally{P.releaseMemory(memory);}
const stored=await unpackModel((await packModel(C.detachGuest(guest),{learningState:O.initSession()})).base64),
 files=new Map([['geometric-checkpoint',stored]]);
globalThis.__descriptionAudit={fileReports:0,admissions:0};
const factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
 export function describe(m,...args){if(m.files?.pages.length)globalThis.__descriptionAudit.fileReports++;return core.describe(m,...args);}
 export async function admitModelAsync(...args){const result=await core.admitModelAsync(...args);globalThis.__descriptionAudit.admissions++;return result;}
`);
const h=await ready({factory,files});globalThis.__descriptionAudit.fileReports=0;
await h.wb.api.start({steps:4,maxPasses:2,minDelta:1});
await h.wb.api.addMaterial('Status ska använda den redan kontrollerade rapporten.');
const source=h.wb.api.model(),expected=C.describe(source),before=globalThis.__descriptionAudit.fileReports;
for(let i=0;i<100;i++){const value=h.wb.status();assert.equal(value.steps,expected.steps);assert.equal(value.modelBytes,expected.geometryBytes);assert.equal(value.parameterCount,expected.parameterCount);}
assert.equal(before,0,'Live owner attachment and acknowledged publication supply their own admitted reports');
assert.equal(globalThis.__descriptionAudit.fileReports,before);assert.ok(globalThis.__descriptionAudit.admissions>=2);
assert.equal(source.files.pages.length,14);assert.deepEqual(source.files,h.files.get('geometric-checkpoint').model.files);
source.scene.geometry.localPositions.fill(0);assert.equal(h.wb.status().steps,expected.steps,'A public mutable snapshot cannot change the private cached report');
delete globalThis.__descriptionAudit;
""")

    def test_resident_trials_reuse_rejected_source_without_repeated_scene_attachment(self):
        self.run_js(r"""
let observations=0;const pool=computeWorkers({resident:true}),h=await ready({computeWorkerFactory:pool.factory,onObserved:()=>observations++});
await h.wb.api.predict('hej');observations=0;
const before=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint');
const result=await h.wb.api.start({steps:4,maxPasses:3,minDelta:1});
assert.equal(result.service.residentTrials,3);assert.equal(result.service.residentReuses,2);
assert.equal(observations,1,'One full scene attachment per exclusive learner lifetime');
assert.equal(pool.packets.length,3);assert.ok(pool.packets[0].model);
assert.equal(pool.packets[1].model,undefined);assert.equal(pool.packets[2].model,undefined);
assert.equal(result.service.acceptedPasses,0);assert.equal(plain(h.wb.api.model()),before);
assert.equal(h.files.get('geometric-checkpoint'),saved);assert.ok(pool.workers.every(w=>w.terminated));
""")

    def test_retained_source_overlap_uses_exact_serial_feedback_sampling_and_full_archive(self):
        self.run_js(r"""
const P=await import('./qml/components/engine/RelationCloudPagedGeometry.js'),Policy=await import('./qml/components/engine/RelationCloudTrainingPolicy.js'),
 original=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16}),guest=C.attachGuest(original,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 memory=P.prepareMemory(guest.memory,Geo.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
try{for(let page=0;page<14;page++)P.write32(memory,C.FILE_MEMORY_START+page*4096,page?page:0x31534647);P.write32(memory,C.FILE_MEMORY_START+4,1);}finally{P.releaseMemory(memory);}
const stored=await unpackModel((await packModel(C.detachGuest(guest),{learningState:O.initSession()})).base64),posts=[];
let h;const pool=computeWorkers({resident:true,onRequest:(data,n)=>posts.push({n,passes:h.wb.status().service.passes})});
h=await ready({computeWorkerFactory:pool.factory,files:new Map([['geometric-checkpoint',stored]])});
const source=h.wb.api.model(),initial=plain(source),result=await h.wb.api.start({steps:4,maxPasses:3,minDelta:1});
assert.equal(result.service.passes,3);assert.equal(result.service.attemptedUpdates,12);assert.equal(result.service.acceptedPasses,0);
assert.ok(result.service.admissionOverlapTrials>0,'A completed result is admitted while the next source-bound request starts');
assert.ok(posts.some(row=>row.n>1&&row.passes<row.n-1),'The next request precedes the prior final parent gate');
assert.ok(result.service.admissionOverlapUpdates>=4);assert.equal(pool.packets.length,3,'No work beyond the finite pass limit');
let sampling=Policy.initialSampling(),focus=null;
for(let i=0;i<pool.packets.length;i++){
 const packet=pool.packets[i],expected=O.prepareDataset(O.initSession(),{vocab:source.vocab,context:source.context,maxExamples:64,trainRound:i,...(focus?{focus}:{})});
 assert.deepEqual(packet.dataset.vocab,expected.vocab);
 for(const name of ['train','validation','test']){
  const {vocab,...split}=expected[name];assert.ok(plain(packet.dataset[name])===plain(split),'Exact serial '+name+' split');
 }
 assert.equal(packet.options.sampleRound,sampling.sampleRound);assert.equal(packet.options.learningRate,Policy.selectLearningRate(sampling));
 const reference=await C.trainAsync(source,expected,{...packet.options,validationExecution:'sequential'});
 assert.equal(plain(pool.results[i].model),plain(reference.model));assert.equal(plain(pool.results[i].after),plain(reference.after));
 focus=O.collectFeedback(expected.train,reference.trainingFeedback).focus;sampling=Policy.rejectedSampling(sampling);
}
assert.equal(plain(h.wb.api.model()),initial);assert.equal(h.files.get('geometric-checkpoint'),stored);
assert.equal(source.files.pages.length,14);assert.deepEqual(source.files,stored.model.files);assert.ok(pool.workers.every(w=>w.terminated));
""")

    def test_pause_and_material_during_admission_overlap_discard_both_trials_and_drain_once(self):
        self.run_js(r"""
let h,material=null,triggered=false;
const pool=computeWorkers({resident:true,onRequest:(data,n)=>{if(n===2){triggered=true;
 material=h.wb.api.addMaterial('Material under resultatkontroll hör till samma sparade modell.');h.wb.api.pause();}}});
h=await ready({computeWorkerFactory:pool.factory});await h.wb.api.predict('hej');
const initial=plain(h.wb.api.model()),writesBefore=writes(h).length;
const result=await h.wb.api.start({steps:8,minDelta:1});if(material)await material;
assert.ok(triggered,'Exercise the source-bound second request, not the normal prework path');
assert.equal(result.service.stopReason,'PAUSED');assert.equal(plain(h.wb.api.model()),initial);assert.equal(result.steps,C.describe(pool.packets[0].model).steps);
assert.equal(result.omni.pending,0);assert.equal(result.omni.revision,1);assert.equal(writes(h).length,writesBefore+1);
assert.equal(h.files.get('geometric-checkpoint').learningState.revision,1);assert.ok(pool.workers.every(w=>w.terminated));
const loaded=await ready({files:h.files});assert.equal(plain(loaded.wb.api.model()),initial);assert.equal(loaded.wb.api.session().revision,1);
""")

    def test_admission_promotion_binds_all_deterministic_inputs_without_rebuilding_the_same_dataset(self):
        self.run_js(r"""
const omniUrl=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href;
globalThis.__planAudit={builds:0};
const shim='import * as omni from '+JSON.stringify(omniUrl)+';export * from '+JSON.stringify(omniUrl)+';'
 +'export async function prepareDatasetAsync(...args){globalThis.__planAudit.builds++;return await omni.prepareDatasetAsync(...args);}';
const factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',shim),
 pool=computeWorkers({resident:true}),h=await ready({factory,computeWorkerFactory:pool.factory});await h.wb.api.predict('hej');
const result=await h.wb.api.start({steps:4,maxPasses:3,minDelta:1});
assert.equal(result.service.passes,3);assert.ok(result.service.admissionOverlapUpdates>=4);
assert.equal(__planAudit.builds,3,'Only one deterministic dataset build for each actual planned trial');
assert.equal(pool.packets.length,3);assert.equal(result.service.attemptedUpdates,12);assert.equal(result.service.acceptedPasses,0);
delete globalThis.__planAudit;
""")

    def test_changed_final_feedback_cannot_promote_a_dataset_built_from_different_focus(self):
        self.run_js(r"""
const omniUrl=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href;
globalThis.__planAudit={feedbacks:0,changedFocus:null};
const shim='import * as omni from '+JSON.stringify(omniUrl)+';export * from '+JSON.stringify(omniUrl)+';'
 +'export function collectFeedback(...args){const result=omni.collectFeedback(...args);if(++globalThis.__planAudit.feedbacks===2){result.focus={...result.focus,language:4};globalThis.__planAudit.changedFocus={...result.focus};}return result;}';
const factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',shim),
 pool=computeWorkers({resident:true}),h=await ready({factory,computeWorkerFactory:pool.factory});await h.wb.api.predict('hej');
const source=h.wb.api.model(),initial=plain(source),result=await h.wb.api.start({steps:4,maxPasses:2,minDelta:1});
assert.equal(result.service.passes,2);assert.equal(result.service.admissionOverlapTrials,1);assert.equal(result.service.admissionOverlapUpdates,0);
assert.equal(pool.packets.length,3,'The tentative trial is discarded and the actual new focus gets its own trial');
const expected=O.prepareDataset(h.wb.api.session(),{vocab:source.vocab,context:source.context,maxExamples:64,trainRound:1,focus:__planAudit.changedFocus});
for(const name of ['train','validation','test']){const {vocab,...split}=expected[name];assert.ok(plain(pool.packets[2].dataset[name])===plain(split),'actual '+name+' uses final admitted focus');}
assert.equal(result.service.attemptedUpdates,8);assert.equal(plain(h.wb.api.model()),initial);assert.ok(pool.workers.every(w=>w.terminated));
delete globalThis.__planAudit;
""")

    def test_retained_overlap_cannot_post_after_the_absolute_service_deadline_during_rewind_ack(self):
        self.run_js(r"""
const gate=deferred(),pool=computeWorkers({resident:true,decisionGate:gate}),h=await ready({computeWorkerFactory:pool.factory});
await h.wb.api.predict('hej');const original=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint');
const work=h.wb.api.start({steps:1,budgetSeconds:1,minDelta:1});
await until(()=>gate.hit===true);assert.equal(pool.packets.length,1);
await new Promise(resolve=>setTimeout(resolve,1100));gate.resolve();const result=await work;
assert.equal(pool.packets.length,1,'A delayed technical ACK cannot extend the service lifetime to launch B');
assert.equal(result.service.stopReason,'BUDGET');assert.equal(result.service.admissionOverlapTrials,0);
assert.equal(plain(h.wb.api.model()),original);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.ok(pool.workers.every(w=>w.terminated));
""")

    def test_one_next_trial_runs_during_checkpoint_but_cannot_publish_before_save_ack(self):
        self.run_js(r"""
const pool=computeWorkers({resident:true}),h=await ready({computeWorkerFactory:pool.factory});
await h.wb.api.predict('hej');
const original=plain(h.wb.api.model()),gate=deferred(),count=writes(h).length;
h.options.writeGate=gate.promise;
const execution=h.wb.api.start({steps:8,maxPasses:2,minDelta:0});
await until(()=>writes(h).length>count&&pool.results.length===2);
assert.equal(h.wb.status().service.checkpointPending,true);
assert.equal(h.wb.status().service.passes,1);assert.equal(h.wb.status().service.saveOverlapTrials,1);
assert.ok(h.wb.status().service.saveOverlapProgressUpdates>0,'Actual next-trial updates arrive while the prior save waits for ACK');
assert.equal(plain(h.wb.api.model()),original,'Unacknowledged head and parked next trial are not canonical');
assert.equal(pool.packets.length,2,'A parked result must not create a speculative chain');
assert.equal(plain(pool.packets[1].model),plain(h.files.get('geometric-checkpoint').model));
gate.resolve();const result=await execution;
assert.equal(result.service.passes,2);assert.equal(result.service.attemptedUpdates,16);
assert.equal(result.service.saveOverlapUpdates,8);assert.equal(result.service.saveOverlapTrials,1);
assert.equal(result.service.checkpointPending,false);assert.equal(result.modelFile.matchesModel,true);
assert.equal(plain(h.wb.api.model()),plain(h.files.get('geometric-checkpoint').model));
assert.ok(pool.workers.every(w=>w.terminated));
""")

    def test_pause_drains_save_discards_parked_trial_and_persists_arriving_material(self):
        self.run_js(r"""
const pool=computeWorkers({resident:true}),h=await ready({computeWorkerFactory:pool.factory});
await h.wb.api.predict('hej');
const gate=deferred(),count=writes(h).length;h.options.writeGate=gate.promise;
const execution=h.wb.api.start({steps:8,minDelta:0});
await until(()=>writes(h).length>count&&pool.results.length===2);
const accepted=plain(h.files.get('geometric-checkpoint').model);
const material=h.wb.api.addMaterial('Material under sparning stannar i samma modell.');h.wb.api.pause();
assert.equal(h.wb.status().running,true,'Pause drains the pending checkpoint before becoming idle');
gate.resolve();const result=await execution;await material;
assert.equal(result.service.stopReason,'PAUSED');assert.equal(result.service.passes,1);
assert.equal(plain(h.wb.api.model()),accepted);assert.equal(result.service.saveOverlapUpdates,0);
assert.equal(result.omni.pending,0);assert.equal(result.omni.revision,1);
assert.equal(h.files.get('geometric-checkpoint').learningState.revision,1);
assert.ok(pool.workers.every(w=>w.terminated));
const reloaded=await ready({files:h.files});assert.equal(plain(reloaded.wb.api.model()),accepted);
assert.equal(reloaded.wb.api.session().revision,1);
""")

    def test_failed_save_discards_ahead_and_preserves_known_or_uncertain_storage_rules(self):
        self.run_js(r"""
for(const reason of ['fullBeforeReplace','badAck']){
 const pool=computeWorkers({resident:true}),h=await ready({computeWorkerFactory:pool.factory});await h.wb.api.predict('hej');
 const original=plain(h.wb.api.model());
 h.options[reason]=true;
 const gate=deferred();if(reason==='badAck')h.options.writeGate=gate.promise;
 const execution=h.wb.api.start({steps:8,minDelta:0});execution.catch(()=>{});
 if(reason==='badAck'){await until(()=>pool.results.length===2);gate.resolve();}
 await assert.rejects(execution,reason==='badAck'?/GEOMETRIC_SAVE_UNVERIFIED/:/MODEL_STORE_FULL/);
 assert.equal(plain(h.wb.api.model()),original);assert.equal(h.wb.status().omni.saveUncertain,reason==='badAck');
 assert.equal(h.wb.status().running,false);assert.equal(h.wb.status().service.checkpointPending,false);
 assert.ok(pool.workers.every(w=>w.terminated));
}
""")

    def test_worker_results_use_the_same_gate_and_preserve_exact_models_replay_and_checkpoint(self):
        self.run_js(r"""
const pool=computeWorkers(),h=await ready({computeWorkerFactory:pool.factory});
await h.wb.api.addMaterial('Vi lär oss med samma koordinater i en separat körtråd.');
const before=plain(h.wb.api.model()),replay=plain(h.wb.api.session()),result=await h.wb.api.start({steps:8,maxPasses:1,minDelta:1});
assert.equal(result.service.executionLane,'worker');assert.equal(result.service.attemptedUpdates,8);assert.equal(pool.results.length,1);
const packet=pool.workers[0].received,reference=await C.trainAsync(packet.model,packet.dataset,{...packet.options,validationExecution:'sequential'});
assert.equal(plain(reference.model),plain(pool.results[0].model));assert.equal(plain(reference.history),plain(pool.results[0].history));
assert.equal(plain(h.wb.api.model()),before,'Rejected worker trial cannot replace retained coordinates');assert.equal(plain(h.wb.api.session()),replay);
const reopened=await ready({files:h.files});assert.equal(plain(reopened.wb.api.model()),before);assert.equal(plain(reopened.wb.api.session()),replay);
h.wb.cancel('TEST_DONE');assert.ok(pool.workers.every(worker=>worker.terminated));
""")

    def test_worker_pause_cancel_and_prework_fallback_keep_the_retained_checkpoint(self):
        self.run_js(r"""
for(const action of ['pause','cancel']){
 const pool=computeWorkers({mode:'stall'}),h=await ready({computeWorkerFactory:pool.factory});
 await h.wb.api.addMaterial('Pågående prov får inte skriva över det sparade nätet.');
 const before=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
 const job=h.wb.api.start({steps:8});await until(()=>!!pool.workers[0]?.received);
 action==='pause'?h.wb.api.pause():h.wb.api.cancel();const result=await job;
 assert.ok(pool.workers[0].terminated);assert.equal(plain(h.wb.api.model()),before);
 assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);
 assert.equal(h.wb.status().running,false);if(action==='pause')assert.equal(result.service.stopReason,'PAUSED');
 h.wb.cancel('TEST_DONE');
}
const pool=computeWorkers({mode:'throw'}),h=await ready({computeWorkerFactory:pool.factory}),result=await h.wb.api.start({steps:1,maxPasses:1,minDelta:1});
assert.equal(result.status,'PASS');assert.equal(result.service.executionLane,'inline');assert.equal(result.service.computeFallbacks,1);
h.wb.cancel('TEST_DONE');
const bad=computeWorkers({mode:'bad-ready'}),invalid=await ready({computeWorkerFactory:bad.factory}),before=plain(invalid.wb.api.model());
await assert.rejects(invalid.wb.api.start({steps:1,maxPasses:1}),/GEOMETRIC_COMPUTE_/);
assert.equal(plain(invalid.wb.api.model()),before);assert.equal(invalid.wb.status().running,false);invalid.wb.cancel('TEST_DONE');
""")

    def test_worker_growth_uses_the_same_matched_comparison_and_never_bypasses_the_gate(self):
        self.run_js(r"""
const pool=computeWorkers(),h=await ready({computeWorkerFactory:pool.factory});
await h.wb.api.addMaterial('Vi prövar större nät men behåller bara förbättringar.');
const before=plain(h.wb.api.model()),saved=h.files.get('geometric-checkpoint'),count=writes(h).length;
const result=await h.wb.api.start({steps:2,maxPasses:5,minDelta:1});
assert.deepEqual(pool.packets.map(packet=>packet.kind),['train','train','train','train','grow']);
assert.equal(result.service.executionLane,'worker');assert.equal(result.service.growthAttempts,1);assert.equal(result.service.growths,0);
assert.equal(result.service.attemptedUpdates,12);assert.equal(result.service.lastGrowthReceipt.matched,true);
assert.equal(result.service.lastGrowthReceipt.widthCandidate,17);assert.equal(result.service.lastGrowthReceipt.widthRetained,16);
assert.equal(plain(h.wb.api.model()),before);assert.equal(h.files.get('geometric-checkpoint'),saved);assert.equal(writes(h).length,count);
const packet=pool.packets.at(-1),reference=await C.growCandidateAsync(packet.model,packet.dataset,{...packet.options,validationExecution:'sequential'});
assert.equal(plain(reference.model),plain(pool.results.at(-1).model));assert.equal(reference.controlLoss,pool.results.at(-1).controlLoss);
assert.equal(reference.candidateLoss,pool.results.at(-1).candidateLoss);h.wb.cancel('TEST_DONE');
""")

if __name__=='__main__':
    unittest.main()
