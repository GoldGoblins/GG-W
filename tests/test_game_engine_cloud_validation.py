"""Frozen geometric score snapshots, worker ownership and exact parallel joins.

Installed Node runs the production modules. Workers and fixtures are owned by
the individual invocation; ArtifactBudget scratch is cleaned even on failure.
"""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import {Worker as NativeWorker} from 'node:worker_threads';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
import {createValidationLane,createComputeLane} from './qml/components/engine/RelationCloudValidationClient.js';
const schema='gg.cloud-geometric.validation.v1',activeWorkers=new Set(),nestedHeartbeats=new Int32Array(new SharedArrayBuffer(4096));let started=0;
function workerBootstrap(url,options={}){
 return `import{Worker as NativeWorker,parentPort,workerData}from'node:worker_threads';
const bootstrap=${workerBootstrap.toString()},heartbeats=new Int32Array(workerData.heartbeats),depth=workerData.depth;
if(workerData.childSlot){Atomics.add(heartbeats,workerData.childSlot,1);setInterval(()=>Atomics.add(heartbeats,workerData.childSlot,1),2).unref();}
const lifecycle=(kind,details)=>parentPort.postMessage({__ggNestedLifecycle:true,kind,depth:depth+1,...details});
globalThis.Worker=class{
 constructor(url,options={}){
  if(workerData.nestedFactoryFailure)throw Error('TEST_NESTED_WORKER_UNAVAILABLE');
  const slot=Atomics.add(heartbeats,0,1)+1;if(slot>=heartbeats.length)throw Error('TEST_NESTED_WORKER_LIMIT');
  this.native=new NativeWorker(new URL('data:text/javascript;base64,'+Buffer.from(bootstrap(url.href,{...options,dedicatedScope:true})).toString('base64')),
   {workerData:{...workerData,depth:depth+1,childSlot:slot}});
  const childThread=this.native.threadId;lifecycle('start',{slot,threadId:childThread});
  this.native.on('exit',()=>lifecycle('exit',{slot,threadId:childThread}));
  this.native.on('message',data=>{if(data?.__ggNestedLifecycle){parentPort.postMessage(data);return;}
   if(workerData.nestedWithholdResults&&data?.kind==='result')return;this.onmessage?.({data});});
  this.native.on('error',error=>this.onerror?.(error));this.native.on('messageerror',error=>this.onmessageerror?.(error));
 }
 postMessage(...args){this.native.postMessage(...args);}terminate(){return this.native.terminate();}
};
globalThis.self=globalThis;globalThis.name=${JSON.stringify(options.name??'')};globalThis.postMessage=data=>parentPort.postMessage(data);
${options.dedicatedScope?"globalThis.DedicatedWorkerGlobalScope=class{static [Symbol.hasInstance](value){return value===globalThis;}};":""}
${options.nestedIdleMs!==undefined?`const timer=setTimeout;globalThis.setTimeout=(fn,ms,...args)=>timer(fn,ms===15000?${options.nestedIdleMs}:ms,...args);`:''}
parentPort.on('message',data=>globalThis.onmessage?.({data}));await import(${JSON.stringify(url)});`;
}
class BrowserWorker {
 constructor(url,options={}){
  this.traffic=[];this.nestedTraffic=[];
  started++;const code=workerBootstrap(url.href,options);
  this.native=new NativeWorker(new URL('data:text/javascript;base64,'+Buffer.from(code).toString('base64')),
   {workerData:{heartbeats:nestedHeartbeats.buffer,depth:0,childSlot:0,nestedFactoryFailure:options.nestedFactoryFailure===true,nestedWithholdResults:options.nestedWithholdResults===true}});
  activeWorkers.add(this.native);this.native.on('exit',()=>activeWorkers.delete(this.native));
  this.native.on('message',data=>{if(data?.__ggNestedLifecycle){this.nestedTraffic.push(data);return;}this.traffic.push({direction:'in',kind:data.kind,id:data.id,seq:data.seq,flowControl:data.flowControl});this.onmessage?.({data});});this.native.on('error',error=>this.onerror?.(error));
 }
 postMessage(...args){const data=args[0];this.traffic.push({direction:'out',kind:data.kind,id:data.id,seq:data.seq,flowControl:data.flowControl,
  hasModel:Object.hasOwn(data,'model'),residentSeed:data.residentSeed,resident:data.resident?{...data.resident}:null});this.native.postMessage(...args);}
 terminate(){return this.native.terminate();}
}
function model(){return C.createModel(S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2),O.OMNI_VOCAB,{hidden:20,seed:42});}
function dataset(){return O.prepareDataset(O.initSession(),{maxExamples:64});}
async function archivedModel(){
 const P=await import('./qml/components/engine/RelationCloudPagedGeometry.js'),guest=C.attachGuest(model(),Uint8Array.of(0x73,0,0x10,0),{entry:0}),
  memory=P.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
 try{P.write32(memory,C.FILE_MEMORY_START,0x31534647);P.write32(memory,C.FILE_MEMORY_START+4,1);}finally{P.releaseMemory(memory);}
 const source=C.detachGuest(guest),first=source.files.pages[0];source.files.pages=Array.from({length:14},(_,index)=>({index:first.index+index,positions:first.positions.slice()}));return source;
}
const canonical=x=>ArrayBuffer.isView(x)?Array.from(x):Array.isArray(x)?x.map(canonical):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x;
const plain=x=>JSON.stringify(canonical(x));
async function auditedParentArchiveLane(){
 const {readFile}=await import('node:fs/promises'),clientURL=new URL('./qml/components/engine/RelationCloudValidationClient.js',import.meta.url),
  coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url).href,
  audit=globalThis.__ggParentArchiveAudit={created:0,syncCreated:0,asyncCreated:0,described:0,released:0,admitted:0,waiting:0,creating:0,live:new Set(),gate:null,creationGate:null};
 const shim='import * as core from '+JSON.stringify(coreURL)+';export * from '+JSON.stringify(coreURL)+';'
  +'export function createOwnedExecution(...args){const h=core.createOwnedExecution(...args),a=globalThis.__ggParentArchiveAudit;a.created++;a.syncCreated++;a.live.add(h);return h;}'
  +'export async function createOwnedExecutionAsync(...args){const h=await core.createOwnedExecutionAsync(...args),a=globalThis.__ggParentArchiveAudit;a.created++;a.asyncCreated++;a.live.add(h);if(a.creationGate){a.creating++;await a.creationGate;}return h;}'
  +'export function describeOwnedExecution(...args){globalThis.__ggParentArchiveAudit.described++;return core.describeOwnedExecution(...args);}'
  +'export function releaseOwnedExecution(h){const a=globalThis.__ggParentArchiveAudit;if(a.live.delete(h))a.released++;return core.releaseOwnedExecution(h);}'
  +'export async function admitOwnedSnapshotAsync(...args){const a=globalThis.__ggParentArchiveAudit;a.admitted++;const p=core.admitOwnedSnapshotAsync(...args);p.catch(()=>{});if(a.gate){a.waiting++;await a.gate;}return await p;}';
 const shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
 let source=await readFile(clientURL,'utf8');source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,clientURL).href));
 source=source.replace('import * as C from '+JSON.stringify(coreURL)+';','import * as C from '+JSON.stringify(shimURL)+';');
 const module=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));return {create:module.createComputeLane,audit};
}
async function auditedPrimaryPreviewClient(){
 const {readFile}=await import('node:fs/promises'),clientURL=new URL('./qml/components/engine/RelationCloudValidationClient.js',import.meta.url),
  coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url).href,
  audit=globalThis.__ggPrimaryPreviewAudit={calls:[]};
 const shim='import * as core from '+JSON.stringify(coreURL)+';export * from '+JSON.stringify(coreURL)+';'
  +'export function describe(model,options){const result=core.describe(model,options);globalThis.__ggPrimaryPreviewAudit.calls.push('
  +'{preview:options?.includeObservation===true,tensor:Object.hasOwn(model,"tensor"),language:Object.hasOwn(model,"language"),'
  +'files:Object.hasOwn(model,"files"),binding:Object.hasOwn(model,"tensorBinding")});return result;}';
 let source=await readFile(clientURL,'utf8');source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,clientURL).href));
 source=source.replace('import * as C from '+JSON.stringify(coreURL)+';','import * as C from '+JSON.stringify('data:text/javascript;base64,'+Buffer.from(shim).toString('base64'))+';');
 // Test-only visibility of the existing private admission function, without
 // changing the production API or supplying any runtime trust option.
 source+='\nexport {boundCandidate as testBoundCandidate};';
 const module=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));return {module,audit};
}
async function closed(){C.releaseValidationWorker();for(let i=0;i<100&&activeWorkers.size;i++)await new Promise(r=>setTimeout(r,10));assert.equal(activeWorkers.size,0,'worker thread leaked');
 const children=nestedHeartbeats.slice();await new Promise(resolve=>setTimeout(resolve,30));assert.deepEqual(nestedHeartbeats,children,'descendant worker survived owner termination');}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudValidationTests(unittest.TestCase):
    def test_shared_primary_worker_observes_owned_coupled_geometry_and_rejects_foreign_tensor_delta(self):
        self.run_js(r"""
const language=(await C.enableCausalLanguageAsync(C.attachFactorizedTensor(model(),{rows:8192,columns:8192,rank:2}),
 {width:8,layers:1,heads:2,ffn:10,context:32,factorRank:2,seed:42})).model,
 source=(await C.enableSharedFeaturesAsync(language)).model,original=C.cloneModel(source),d=dataset(),
 opts={steps:3,sampleRound:7,preserveWindow:true,yieldEvery:1,budgetMs:15000,validationExecution:'sequential'},
 expected=await C.trainAsync(source,d,opts);let worker,previews=0,forge=false;
const lane=createComputeLane({cooperativePreparation:true,resident:true,workerFactory:()=>{
 worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});
 worker.native.prependListener('message',packet=>{if(forge&&packet.kind==='result')packet.result.model.tensor.memory.pages[0].cells[0]^=1;});return worker;
}});
try{
 const task=lane.start('train',source,d,{...opts,onGeometryPhase:event=>{
  previews++;assert.deepEqual(event.sharedFeatures,source.sharedFeatures);assert.ok(event.tensor);
  assert.notEqual(event.tensor.memory.pages[0].cells.buffer,source.tensor.memory.pages[0].cells.buffer);
  assert.ok(event.admittedObservation.positions.length>0);
  event.tensor.memory.pages[0].cells.fill(0);
 }}),result=await task.promise;
 assert.ok(previews>0);for(const field of ['model','before','after','history','updates','transitions','executedTransitions'])assert.deepEqual(result[field],expected[field],field);
 assert.deepEqual(source,original);assert.equal(await task.discard(),true);
 forge=true;const bad=lane.start('train',source,d,opts);await assert.rejects(bad.promise,/SHARED_|TENSOR_CHANGED|GEOMETRIC_/);
 assert.deepEqual(source,original);
}finally{lane.dispose();await closed();}
""",timeout=90)

    def test_primary_observation_demand_preserves_training_growth_legacy_and_final_admission(self):
        self.run_js(r"""
const source=model(),original=structuredClone(source),d=dataset(),
 opts={steps:3,add:1,sampleRound:7,preserveWindow:true,yieldEvery:1,budgetMs:15000,validationExecution:'sequential'},
 fields=['model','before','after','history','updates','transitions','evaluationTransitions','executedTransitions','samplingTransitions','windowRestored','trainingFeedback'];
let worker,wire,legacy=false,forge=false,geometry=0,progress=0,scores=0;
const lane=createComputeLane({cooperativePreparation:true,resident:true,workerFactory:()=>{
 worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});
 const post=worker.postMessage.bind(worker);worker.postMessage=(packet,...rest)=>{
  if(packet.options){wire=structuredClone(packet);if(legacy)delete packet.options.observeGeometry;}
  return post(packet,...rest);
 };
 worker.native.prependListener('message',packet=>{if(forge&&packet.kind==='result')packet.result.model.scene.geometry.localPositions[0]=NaN;});
 return worker;
}});
try{
 for(const [kind,observe,old] of [['train',false,false],['train',true,false],['grow',false,false],['train',false,true]]){
  legacy=old;const start=worker?.traffic.length??0,priorGeometry=geometry,
   callbacks={onProgress:()=>progress++,onScoreProgress:()=>scores++,...(observe?{onGeometryPhase:event=>{assert.equal(event.verified,true);geometry++;}}:{})},
   expected=await (kind==='grow'?C.growCandidateAsync:C.trainAsync)(source,d,opts),
   task=lane.start(kind,source,d,{...opts,observeGeometry:true,...callbacks}),result=await task.promise;
  assert.equal(wire.options.observeGeometry,observe,'caller flags cannot create an absent observer');
  assert.equal(wire.options.geometryHz,60,'existing default cadence');
  for(const field of fields)assert.deepEqual(result[field],expected[field],kind+'/'+observe+'/'+old+'/'+field);
  const events=worker.traffic.slice(start).filter(event=>event.direction==='in'&&event.kind==='geometry');
  assert.equal(events.length>0,observe||old,'only requested or legacy previews are built and sent');
  if(observe){assert.ok(geometry>priorGeometry);assert.ok(worker.traffic.slice(start).some(event=>event.direction==='out'&&event.kind==='ack'));}
  assert.equal(await task.discard(),true);
 }
 assert.ok(progress>0);assert.ok(scores>0);assert.deepEqual(source,original);
 legacy=false;forge=true;const bad=lane.start('train',source,d,opts);await assert.rejects(bad.promise,/GEOMETRIC_|GEOMETRY_/);
 const {checkComputeRequest}=await import('./qml/components/engine/RelationCloudValidationClient.js'),
  complete={...opts,geometryHz:60,execution:'prepared'};
 for(const value of [0,1,null,'false'])assert.throws(()=>checkComputeRequest('train',source,d,{...complete,observeGeometry:value}),/REQUEST/);
}finally{lane.dispose();await closed();}
""",timeout=90)

    def test_existing_score_worker_runs_one_owned_sequential_control_without_nested_workers(self):
        self.run_js(r"""
const source=model(),d=dataset(),original=C.cloneModel(source),owned=structuredClone(d),opts={steps:3,sampleRound:7,preserveWindow:true,budgetMs:15000},
 expected=await C.trainAsync(original,owned,{...opts,validationExecution:'sequential'});let worker;
const lane=createValidationLane({workerFactory:()=>worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-score',dedicatedScope:true})});
try{
 const task=lane.startControl(source,d,opts);assert.ok(task);assert.equal(lane.startControl(original,owned,opts),null,'one exclusive existing lease');
 source.scene.geometry.localPositions.fill(99);d.train.contexts.fill(65000);d.validation.targets.fill(65000);
 const result=await task.promise;for(const key of ['model','before','after','history','updates','transitions','evaluationTransitions','executedTransitions','samplingTransitions','windowRestored','trainingFeedback'])assert.deepEqual(result[key],expected[key],key);
 assert.equal(result.validationExecution,'sequential');assert.ok(worker.traffic.some(e=>e.direction==='out'&&e.kind==='train-control'));
 assert.equal(worker.nestedTraffic.length,0,'control may not recursively spawn a scoring worker');
 const reused=await lane.start(original,owned.validation).promise;assert.equal(reused.loss,C.evaluate(original,owned.validation).loss);
 assert.equal(worker.traffic.filter(e=>e.direction==='out'&&e.kind==='evaluate').length,1);
}finally{lane.dispose();await closed();}
""")

    def test_parallel_growth_reuses_two_workers_and_preserves_resident_control_adoption(self):
        self.run_js(r"""
let worker;const source=model(),d=dataset(),opts={steps:3,add:1,learningRate:1e-8,sampleRound:7,preserveWindow:true,budgetMs:15000,validationExecution:'auto'},
 expected=await C.growCandidateAsync(source,d,{...opts,validationExecution:'sequential'}),
 lane=createComputeLane({cooperativePreparation:true,resident:true,workerFactory:()=>worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true})});
try{
 const task=lane.start('grow',source,d,opts),result=await task.promise;
 assert.equal(expected.accepted,false,'fixture selects the remote control branch');
 assert.equal(result.growthExecution,'parallel');assert.equal(result.validationExecution,'sequential');
 for(const key of ['model','before','after','history','updates','transitions','evaluationTransitions','executedTransitions','control','candidate','accepted','matched','controlLoss','candidateLoss','trainingFeedback'])assert.deepEqual(result[key],expected[key],key);
 const children=worker.nestedTraffic.filter(e=>e.kind==='start');assert.equal(children.length,1);assert.equal(children[0].depth,1,'only existing compute plus score worker');
 await task.accept(result.model);
 const continued=await lane.start('train',result.model,d,{steps:1,budgetMs:15000}).promise,
  direct=await C.trainAsync(expected.model,d,{steps:1,validationExecution:'sequential'});
 assert.deepEqual(continued.model,direct.model,'a selected remote control must regain the resident owner');
}finally{lane.dispose();await closed();}
""")

    def test_control_result_admission_rejects_coordinate_archive_counter_and_processor_drift(self):
        self.run_js(r"""
const V=await import('./qml/components/engine/RelationCloudVolumeGeometry.js'),source=C.attachProgram(await archivedModel(),Uint32Array.of(0x00100073),{ramBytes:256}),d=dataset(),
 opts={steps:2,sampleRound:7,preserveWindow:true,budgetMs:15000},genuine=await C.trainAsync(source,d,{...opts,validationExecution:'sequential'}),spans=C.inspect(genuine.model).layout.segments;
let worker;
class Fake{constructor(){this.requests=[];queueMicrotask(()=>this.emit({kind:'ready'}));}postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema,...value}});}}
const lane=createValidationLane({workerFactory:()=>worker=new Fake()}),word=(result,name,index=0)=>{
 const model=result.model,g=model.scene.geometry,read=V.read(G.observeGeometry(g,model.scene.time),{wordCount:C.requiredWords(model.hidden,model.vocab.length,model.machine,model.context)});
 read.words[spans[name].offset+index]^=1;g.localPositions=V.projectLocal(read.words,read.layout,g.localPositions,{preserveUnchanged:true});
};
try{
 const corrupt=[r=>r.model.scene.geometry.localPositions[0]=NaN,
  r=>{r.model.scene.geometry.localPositions[r.model.scene.geometry.localPositions.length-1]=NaN;},r=>r.model.scene.geometry.cloudSpin[0]+=.01,
  r=>r.model.files.pages[0].positions[0]+=.01,r=>r.executedTransitions++,r=>r.updates++,r=>word(r,'seed'),r=>word(r,'rng'),r=>word(r,'steps'),
  r=>word(r,'cpuRegisters',2),r=>word(r,'cpuPC'),r=>r.model.hidden++,r=>r.validationExecution='parallel'];
 for(const name of ['coordinateReadMs','coordinateWriteVerifyMs','neuralMs','unclassifiedMs','phaseMs','validationMs']){
  for(const value of [undefined,'1',NaN,Infinity,-1,16001])corrupt.push(r=>{r.timings[name]=value;});
 }
 for(const value of [undefined,'1',NaN,Infinity,-1,1.5,128*1024*1024+1])corrupt.push(r=>{r.workingBytes=value;});
 for(const value of [undefined,0,'true',false])corrupt.push(r=>{r.workCountersComplete=value;});
 for(const name of ['samplingTransitions','executedSamplingTransitions'])for(const value of [undefined,'1',NaN,Infinity,-1,2,0])corrupt.push(r=>{r[name]=value;});
 for(const value of [undefined,'7',NaN,0,8])corrupt.push(r=>{r.sampleRound=value;});
 for(const value of [undefined,'true',0,1])corrupt.push(r=>{r.windowRestored=value;});
 corrupt.push(r=>{r.evaluationTransitions=6*d.validation.count+1;},r=>{r.executedTransitions=1000000;});
 for(const value of [NaN,Infinity,-1,16001])corrupt.push(r=>{r.cpuMs=value;});
 corrupt.push(r=>{delete r.timings;},r=>{r.timings.scope='';},r=>{r.timings.scope='x'.repeat(513);},r=>{r.timings.extra=1;});
 for(const change of corrupt){
  const task=lane.startControl(source,d,opts);await Promise.resolve();const result=structuredClone(genuine);change(result);
  worker.emit({kind:'result',id:worker.requests[0].id,result});await assert.rejects(task.promise);assert.equal(worker.stopped,true);assert.equal(worker.requests.length,1);
 }
 let tick=0;const early=await C.trainAsync(source,d,{...opts,budgetMs:1,now:()=>tick++,validationExecution:'sequential'});
 assert.equal(early.status,'BUDGET');assert.equal(early.executedTransitions,0);assert.equal(early.timings,undefined);
 const interrupted=lane.startControl(source,d,opts);await Promise.resolve();worker.emit({kind:'result',id:worker.requests[0].id,result:early});
 const admitted=await interrupted.promise;assert.equal(admitted.workCountersComplete,false);assert.equal(admitted.workingBytes,0);
 assert.ok(admitted.timings.scope.includes('Unmeasured'));assert.ok(admitted.workingBytesScope.includes('Unknown'));
 for(const name of ['coordinateReadMs','coordinateWriteVerifyMs','neuralMs','unclassifiedMs','phaseMs','validationMs'])assert.equal(admitted.timings[name],0);
 tick=0;const rolledBack=await C.trainAsync(source,d,{...opts,budgetMs:1,now:()=>tick,validationExecution:'sequential',
  onPhase:event=>{if(event.phase==='SAMPLE_ROUND')tick=2;}});
 assert.equal(rolledBack.status,'BUDGET');assert.equal(rolledBack.updates,0);assert.equal(rolledBack.samplingTransitions,0);assert.equal(rolledBack.executedSamplingTransitions,1);
 const sampled=lane.startControl(source,d,opts);await Promise.resolve();worker.emit({kind:'result',id:worker.requests.at(-1).id,result:rolledBack});
 const rollbackReceipt=await sampled.promise;assert.equal(rollbackReceipt.samplingTransitions,0);assert.equal(rollbackReceipt.executedSamplingTransitions,1);
 const sent=worker.requests.length,task=lane.startControl(source,d,opts);await Promise.resolve();worker.emit({kind:'error',id:worker.requests.at(-1).id,error:'CONTROL_WORK_FAILED',name:'Error'});
 await assert.rejects(task.promise,/CONTROL_WORK_FAILED/);assert.equal(worker.requests.length,sent+1,'active work errors cannot replay');
}finally{lane.dispose();await closed();}
""")


    def test_score_geometry_uses_one_owned_request_checks_before_callback_and_releases_only_live_credit(self):
        self.run_js(r"""
const m=model(),d=dataset(),frames=[];let tick=0;
const expected=await C.evaluateAsync(m,d.validation,{yieldEvery:1,geometryHz:120,now:()=>tick,onScoreProgress:()=>{tick+=10;},
 onGeometryPhase:event=>frames.push(structuredClone(event))});
assert.ok(frames.length>=3);const geometry=frames[0],initialTransitions=C.describe(m).transitions;
let worker,wanted=false,gateCalls=0,callbacks=[],job,mode='normal';
class Fake{
 constructor(){this.commands=[];this.requests=[];queueMicrotask(()=>this.emit({kind:'ready'}));}
 postMessage(value){if(value.kind==='observe')this.commands.push(value);else this.requests.push(value);}
 terminate(){this.stopped=true;}emit(value){this.onmessage?.({data:{schema,...value}});}
}
const lane=createValidationLane({workerFactory:()=>worker=new Fake()}),
 emit=(seq,event=geometry)=>{const completed=(event.transitions-initialTransitions-{INPUT:1,HIDDEN:2,OUTPUT:3}[event.phase])/3;
  assert.ok(Number.isInteger(completed));worker.emit({kind:'progress',id:worker.requests.at(-1).id,examples:completed,totalExamples:d.validation.count,
   transitions:completed*3,geometrySeq:seq,geometry:structuredClone(event)});};
function begin(){return lane.start(structuredClone(m),structuredClone(d.validation),{geometryHz:120,
 shouldPublishGeometry:()=>{gateCalls++;if(mode==='gateCancel')job.cancel();return wanted;},
 onProgress:event=>{callbacks.push(event);if(event.geometry){assert.deepEqual(event.geometry,frames.find(frame=>frame.transitions===event.geometry.transitions));
  if(mode==='throw')throw Error('TEST_GEOMETRY_CALLBACK_REJECTED');
  if(mode==='cancel')job.cancel();
  event.geometry.scene.geometry.localPositions.fill(NaN);
 }}});}
try{
 const caller=structuredClone(m),split=structuredClone(d.validation);
 job=lane.start(caller,split,{geometryHz:120,shouldPublishGeometry:()=>{gateCalls++;return wanted;},onProgress:event=>callbacks.push(event)});
 assert.equal(job.setGeometryActive(true),true,'tail activation before worker ready must be retained');
 caller.scene.geometry.localPositions.fill(NaN);split.contexts.fill(63);split.targets.fill(63);await Promise.resolve();
 assert.equal(worker.requests[0].options.geometryHz,120);assert.deepEqual(worker.commands,[{schema,kind:'observe',id:worker.requests[0].id,enabled:true}]);
 const unsafe=structuredClone(geometry);unsafe.scene.geometry.localPositions[0]=NaN;emit(1,unsafe);
 assert.equal(gateCalls,1);assert.equal(callbacks.length,1);assert.equal(callbacks[0].geometry,undefined,'unwanted coordinates must never reach an observer');
 assert.deepEqual(worker.commands.at(-1),{schema,kind:'observe',id:worker.requests[0].id,enabled:true,ack:1});
 wanted=true;emit(2,frames[1]);assert.deepEqual(callbacks.at(-1).geometry,frames[1],'request buffers must be owned before caller mutation');
 assert.notEqual(callbacks.at(-1).geometry.scene.geometry.localPositions,geometry.scene.geometry.localPositions);
 assert.equal(job.setGeometryActive(false),true);const calls=gateCalls,unsafeLater=structuredClone(frames[2]);unsafeLater.scene.geometry.localPositions[0]=NaN;emit(3,unsafeLater);
 assert.equal(gateCalls,calls,'disabled tail must not call its publication predicate');assert.equal(callbacks.at(-1).geometry,undefined);
 assert.equal(worker.commands.at(-1).enabled,false);assert.equal(worker.commands.at(-1).ack,3);
 worker.emit({kind:'result',id:worker.requests[0].id,result:expected});assert.deepEqual(await job.promise,expected);
 const controls=worker.commands.length;assert.equal(job.setGeometryActive(true),false);assert.equal(worker.commands.length,controls);
 callbacks=[];job=begin();job.setGeometryActive(true);await Promise.resolve();emit(1);emit(2,frames[1]);
 assert.equal(callbacks.length,2,'mutating an exported scene must not change the protected source or next admission');
 assert.equal(worker.commands.at(-1).ack,2);job.cancel();await assert.rejects(job.promise,/CANCELLED/);
 for(const damage of ['sequence','stale','invalid','cancel','throw','gateCancel']){
  callbacks=[];mode=damage;job=begin();job.setGeometryActive(true);await Promise.resolve();const current=worker;
  if(damage==='sequence')emit(2);else if(damage==='stale'){emit(1);emit(2);}else emit(1,damage==='invalid'?unsafe:geometry);
  await assert.rejects(job.promise);assert.equal(current.stopped,true);
  assert.equal(current.commands.filter(command=>Object.hasOwn(command,'ack')).length,damage==='stale'?1:0,'failed/cancelled callbacks must not return credit');
  if(damage==='sequence'||damage==='invalid'||damage==='gateCancel')assert.deepEqual(callbacks,[]);
  assert.equal(job.setGeometryActive(true),false);
 }
 mode='normal';callbacks=[];job=lane.start(m,d.validation,{onProgress:event=>callbacks.push(event)});await Promise.resolve();
 assert.equal(Object.hasOwn(worker.requests[0].options,'geometryHz'),false,'ordinary scoring must not request coordinate traffic');
 assert.equal(job.setGeometryActive(true),false);emit(1);await assert.rejects(job.promise,/GEOMETRY_SEQUENCE_INVALID/);assert.deepEqual(callbacks,[]);
}finally{lane.dispose();}
""",timeout=60)
    def test_maximum_file_archive_fits_bounded_compute_transport_with_two_owned_input_copies(self):
        self.run_js(r"""
const P=await import('./qml/components/engine/RelationCloudPagedGeometry.js'),guest=C.attachGuest(model(),Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 handle=P.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
try{P.write32(handle,C.FILE_MEMORY_START,0x31534647);P.write32(handle,C.FILE_MEMORY_START+4,1);}finally{P.releaseMemory(handle);}
const source=C.detachGuest(guest),first=source.files.pages[0],count=C.FILE_MEMORY_BYTES/4096;
source.files.pages=Array.from({length:count},(_,i)=>({index:first.index+i,positions:first.positions.slice()}));
const priorDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),priorScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 computeSchema='gg.cloud-geometric.compute.v1';let queued=0;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{postTask(fn){queued++;return Promise.resolve().then(fn);}}});
class Fake{constructor(){queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
 postMessage(request){queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'result',id:request.id,seq:1,
  result:{model:structuredClone(request.model),status:'BUDGET',metricsComplete:false,updates:0,cpuMs:1,
   transitions:0,evaluationTransitions:0,executedTransitions:0,after:null}}}));}
 terminate(){}}
const lane=createComputeLane({workerFactory:()=>new Fake()});
try{
 const task=lane.start('train',source,dataset(),{steps:1});
 assert.ok(task.inputArrayBytes>=2*count*3072*4,'both six MiB coordinate archives must be counted');
 const result=await task.promise;assert.equal(result.status,'BUDGET');assert.equal(result.model.files.pages.length,512);assert.ok(queued>0);
 assert.deepEqual(result.model.files,source.files);assert.notEqual(result.model.files.pages[0].positions.buffer,source.files.pages[0].positions.buffer);
}finally{
 lane.dispose();
 if(priorDocument)Object.defineProperty(globalThis,'document',priorDocument);else delete globalThis.document;
 if(priorScheduler)Object.defineProperty(globalThis,'scheduler',priorScheduler);else delete globalThis.scheduler;
}
""",timeout=60)

    def test_compute_worker_preserves_owned_file_coordinates_and_rejects_archive_replacement(self):
        self.run_js(r"""
const P=await import('./qml/components/engine/RelationCloudPagedGeometry.js'),guest=C.attachGuest(model(),Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 memory=P.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
try{P.write32(memory,C.FILE_MEMORY_START,0x31534647);P.write32(memory,C.FILE_MEMORY_START+4,1);P.write32(memory,C.FILE_MEMORY_START+8,0x12345678);}
finally{P.releaseMemory(memory);}
const source=C.detachGuest(guest),archive=structuredClone(source.files),d=dataset(),original=C.cloneModel(source),
 lane=createComputeLane({workerFactory:()=>new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute'})});
try{
 const task=lane.start('train',source,d,{steps:2});source.files.pages[0].positions.fill(.1);
 const trained=await task.promise;assert.equal(trained.status,'PASS');assert.deepEqual(trained.model.files,archive);
 const grown=await lane.start('grow',trained.model,d,{steps:1,add:1}).promise;
 assert.deepEqual(grown.model.files,archive);assert.notEqual(grown.model.files.pages[0].positions.buffer,trained.model.files.pages[0].positions.buffer);
 const reopened=C.attachGuest(grown.model,Uint8Array.of(0x73,0,0x10,0),{entry:0});
 assert.deepEqual(C.readGuestMemory(reopened,C.FILE_MEMORY_START+8,4),Uint8Array.of(0x78,0x56,0x34,0x12));
}finally{lane.dispose();await closed();}
const genuine=await C.trainAsync(original,d,{steps:1,validationExecution:'sequential'}),computeSchema='gg.cloud-geometric.compute.v1';
for(const alter of [r=>delete r.model.files,r=>r.model.files.pages[0].positions[8]+=.00001,
 r=>r.model.files.pages.push({index:4095,positions:r.model.files.pages[0].positions.slice()})]){
 let worker;class Fake{constructor(){queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
  postMessage(value){const result=structuredClone(genuine);alter(result);queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'result',id:value.id,seq:1,result}}));}
  terminate(){this.stopped=true;}}
 const forged=createComputeLane({workerFactory:()=>worker=new Fake()});
 try{const task=forged.start('train',original,d,{steps:1});await assert.rejects(task.promise,/GEOMETRIC_COMPUTE_FILES_CHANGED/);assert.equal(worker.stopped,true);}
 finally{forged.dispose();}
}
assert.deepEqual(original.files,archive);
globalThis.Worker=BrowserWorker;
try{const parallel=await C.trainAsync(original,d,{steps:1,validationExecution:'parallel'});
 assert.deepEqual(parallel.model.files,archive);assert.equal(parallel.validationExecution,'parallel');
 const noFiles=C.cloneModel(original);delete noFiles.files;
 const comparison=await C.trainAsync(noFiles,d,{steps:1,validationExecution:'parallel'});
 assert.equal(parallel.workingBytes-comparison.workingBytes,7*archive.pages[0].positions.byteLength);
}finally{await closed();delete globalThis.Worker;}
""",timeout=60)

    def test_long_context_worker_above_64_preserves_window_groups_and_exact_resume(self):
        self.run_js(r"""
globalThis.Worker=BrowserWorker;const lane=createComputeLane();
try{
 const base=C.createModel(S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:512,layout:'central',distribution:'volume'}),{normalize:true}),.2),O.OMNI_VOCAB,{hidden:65,context:16,seed:42}),
  observed=(await C.observeAsync(base,Uint16Array.of(2,3,4))).model,
  d=O.prepareDataset(O.initSession(),{context:16,maxExamples:8}),events=[],
  options={steps:2,learningRate:.1,sampleRound:1,yieldEvery:1,geometryHz:120,budgetMs:15000,preserveWindow:true},
  inline=await C.trainAsync(observed,d,{...options,validationExecution:'sequential'}),
  job=lane.start('train',observed,d,{...options,onGeometryPhase:event=>events.push(event)}),result=await job.promise;
 assert.equal(result.status,'PASS');assert.equal(result.windowRestored,true);assert.equal(result.transitions,10);
 assert.ok(events.length>0);assert.ok(events.every(event=>event.hidden===65&&event.verified));
 for(const field of ['model','before','after','history','trainingFeedback'])assert.deepEqual(result[field],inline[field],field);
 assert.deepEqual(C.inspect(result.model).input,C.inspect(observed).input);
 const loaded=(await unpackModel((await packModel(result.model)).bytes)).model,
  next=await C.observeAsync(loaded,Uint16Array.of(5)),expected=await C.observeAsync(result.model,Uint16Array.of(5));
 assert.deepEqual(next.model,expected.model);
 const invalid=structuredClone(d);invalid.validation.groups.pop();
 assert.throws(()=>lane.start('train',observed,invalid,options),/REQUEST/);
}finally{lane.dispose();await closed();delete globalThis.Worker;}
""",timeout=60)

    def run_js(self,source,timeout=45,expose_gc=False):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,*(['--expose-gc'] if expose_gc else []),'--input-type=module','-e',HARNESS+source],cwd=PROJECT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=timeout)
            scratch.check_budget()
            stderr=re.sub(r'data:text/javascript;base64,[A-Za-z0-9+/=]+','<owned RAM module>',result.stderr)
            self.assertEqual(result.returncode,0,stderr[-7000:])
        self.assertFalse(scratch.path.exists())
        return result.stdout

    def test_transport_snapshots_terms_ownership_cancel_stale_protocol_and_core_errors(self):
        self.run_js(r"""
const timers=new Map();let sequence=0,workers=[];
class Fake {
 constructor(){this.requests=[];this.stopped=false;workers.push(this);queueMicrotask(()=>this.onmessage?.({data:{schema,kind:'ready'}}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema,...value}});}
}
const lane=createValidationLane({workerFactory:()=>new Fake(),setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
try{
 const original={snapshot:Float32Array.of(7)},split={count:2},a=lane.start(original,split,{scoreTerms:true});original.snapshot[0]=99;
 assert.equal(lane.start(original,split),null);await Promise.resolve();const w=workers[0],req=w.requests[0];assert.equal(req.model.snapshot[0],7);
 w.emit({kind:'progress',id:req.id,examples:1,totalExamples:2,transitions:3});assert.equal(a.progress.examples,1);
 const result={status:'PASS',metricsComplete:true,examples:2,totalExamples:2,transitions:6,cpuMs:1,loss:.375,accuracy:.5,
  lossTerms:Float64Array.of(.25,.5),correctTerms:Uint8Array.of(0,1)};
 w.emit({kind:'result',id:req.id,result});assert.deepEqual(await a.promise,result);assert.equal(a.settled,true);assert.equal(a.result,result);
 const b=lane.start(original,split),oldHandler=w.onmessage,oldId=w.requests.at(-1).id;b.cancel();await assert.rejects(b.promise,/GEOMETRIC_CANCELLED/);assert.equal(w.stopped,true);
 const c=lane.start(original,split);await Promise.resolve();oldHandler({data:{schema,kind:'result',id:oldId,result}});assert.equal(c.settled,false);
 const current=workers[1];current.emit({kind:'error',id:current.requests[0].id,error:'GEOMETRIC_DATASET_INVALID',name:'RangeError'});
 await assert.rejects(c.promise,e=>e instanceof RangeError&&e.message==='GEOMETRIC_DATASET_INVALID'&&!e.validationTransport);
 const malformed=lane.start(original,split);await Promise.resolve();const badWorker=workers[2];
 badWorker.emit({kind:'progress',id:badWorker.requests[0].id,examples:2,totalExamples:2,transitions:1});await assert.rejects(malformed.promise,/PROGRESS_INVALID/);
 const terms=lane.start(original,split,{scoreTerms:true});await Promise.resolve();const tw=workers[3];
 tw.emit({kind:'result',id:tw.requests[0].id,result:{...result,lossTerms:Float64Array.of(.25,NaN)}});await assert.rejects(terms.promise,/TERMS_INVALID/);
 const timeout=lane.start(original,split);await Promise.resolve();assert.equal(timers.size,1);const watchdog=[...timers.values()][0];watchdog.fn();
 await assert.rejects(timeout.promise,/WORKER_TIMEOUT/);
}finally{lane.dispose();assert.equal(timers.size,0);}
const broken=createValidationLane({workerFactory:()=>{throw Error('factory');}});
try{await assert.rejects(broken.start({}, {count:1}).promise,e=>e.validationTransport&&e.code==='GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE');}finally{broken.dispose();}
""")

    def test_compute_cooperative_preparation_separates_owned_snapshot_clone_admission_and_post(self):
        self.run_js(r"""
const m=model(),d=dataset(),original=C.cloneModel(m),data=structuredClone(d),scene=structuredClone(m.scene),
 expected=await C.trainAsync(original,data,{steps:1,validationExecution:'sequential'}),
 oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),
 clone=globalThis.structuredClone,turns=[],clones=[],computeSchema='gg.cloud-geometric.compute.v1';let worker;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>0}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{yield:()=>new Promise(resolve=>turns.push(resolve))}});
globalThis.structuredClone=(value,...args)=>{clones.push(value);return clone(value,...args);};
class Fake{constructor(){this.requests=[];queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),cooperativePreparation:true});
async function advance(){assert.equal(turns.length,1);turns.shift()();await Promise.resolve();await Promise.resolve();}
try{
 const opts={steps:1,scene},h=lane.start('train',m,d,opts);
 assert.equal(clones.length,1,'only the caller snapshot belongs to the initial task');assert.equal(worker,undefined);
 assert.equal(h.started,false);assert.equal(lane.busy,true);assert.ok(h.inputArrayBytes>50000);
 assert.equal(lane.start('train',m,d,opts),null);
 m.scene.geometry.localPositions.fill(NaN);d.train.contexts.fill(63);d.validation.targets.fill(63);opts.steps=64;scene.geometry.localPositions.fill(NaN);
 await advance();assert.equal(clones.length,3,'independent model and scene copies belong to the next task');assert.equal(worker,undefined);
 await advance();assert.equal(worker,undefined,'independent numerical admission must yield before posting');assert.equal(h.started,false);
 await advance();assert.equal(h.started,true);assert.equal(worker.requests.length,1);
 const request=worker.requests[0];assert.deepEqual(request.model,original);
 for(const name of ['train','validation'])for(const field of ['count','context','contexts','targets','groups'])assert.deepEqual(request.dataset[name][field],data[name][field]);
 assert.equal(request.options.steps,1);assert.deepEqual(request.options.scene,original.scene);
 assert.notEqual(request.model.scene.geometry.localPositions.buffer,original.scene.geometry.localPositions.buffer);
 // A transport implementation sees only the packet snapshot. Corrupting
 // that packet must leave the parent's independent comparison source valid.
 request.model.scene.geometry.localPositions.fill(NaN);
 worker.emit({kind:'result',id:request.id,seq:1,result:expected});
 assert.deepEqual((await h.promise).model,expected.model);assert.equal(h.settled,true);assert.equal(lane.busy,false);
}finally{
 lane.dispose();globalThis.structuredClone=clone;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""")

    def test_compute_cooperative_preparation_cancellation_supersession_and_deadlines_never_post_stale_work(self):
        self.run_js(r"""
const m=model(),d=dataset(),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),turns=[],timers=new Map(),workers=[],
 computeSchema='gg.cloud-geometric.compute.v1';let time=0,sequence=0,cancel=false;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>0}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{yield:()=>new Promise(resolve=>turns.push(resolve))}});
class Fake{constructor(){this.requests=[];workers.push(this);}postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 ready(){this.onmessage?.({data:{schema:computeSchema,kind:'ready'}});}}
const lane=createComputeLane({workerFactory:()=>new Fake(),cooperativePreparation:true,now:()=>time,
 setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
async function advance(){assert.equal(turns.length,1);turns.shift()();await Promise.resolve();await Promise.resolve();}
try{
 for(let stage=0;stage<3;stage++){
  const h=lane.start('train',m,d,{steps:1});for(let i=0;i<stage;i++)await advance();
  h.cancel();await assert.rejects(h.promise,/GEOMETRIC_CANCELLED/);assert.equal(timers.size,0);
  // Start the replacement before releasing the abandoned continuation.
  const replacement=lane.start('train',m,d,{steps:1}),stale=turns.shift();stale();await Promise.resolve();await Promise.resolve();
  assert.equal(replacement.settled,false);assert.equal(workers.length,0);assert.equal(turns.length,1);
  replacement.cancel();await assert.rejects(replacement.promise,/GEOMETRIC_CANCELLED/);await advance();
 }
 let h=lane.start('train',m,d,{steps:1,shouldCancel:()=>cancel});await advance();cancel=true;await advance();
 await assert.rejects(h.promise,/GEOMETRIC_CANCELLED/);assert.equal(workers.length,0);cancel=false;
 for(let stage=0;stage<3;stage++){
  time=0;h=lane.start('train',m,d,{steps:1,budgetMs:7});for(let i=0;i<stage;i++)await advance();
  // The due timeout task has deliberately not run. A resumed preparation
  // continuation must still reject before allocating/posting worker work.
  time=7;await advance();await assert.rejects(h.promise,/GEOMETRIC_COMPUTE_WORKER_TIMEOUT/);
  assert.equal(workers.length,0);assert.equal(timers.size,0);
 }
 time=0;h=lane.start('train',m,d,{steps:1,budgetMs:7});await advance();await advance();await advance();
 assert.equal(workers.length,1);assert.equal(h.started,false);time=7;workers[0].ready();
 await assert.rejects(h.promise,/GEOMETRIC_COMPUTE_WORKER_TIMEOUT/);assert.equal(workers[0].requests.length,0);assert.equal(workers[0].stopped,true);
 assert.equal(timers.size,0);
}finally{
 lane.dispose();for(const resolve of turns.splice(0))resolve();
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""")

    def test_compute_cooperative_preparation_preserves_admission_errors_and_worker_failure_boundary(self):
        self.run_js(r"""
const m=model(),d=dataset(),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),turns=[],computeSchema='gg.cloud-geometric.compute.v1';let worker,failFactory=false;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>0}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{yield:()=>new Promise(resolve=>turns.push(resolve))}});
class Fake{constructor(){this.requests=[];}postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 ready(){this.onmessage?.({data:{schema:computeSchema,kind:'ready'}});}}
const lane=createComputeLane({workerFactory:()=>{if(failFactory)throw Error('UNAVAILABLE');return worker=new Fake();},cooperativePreparation:true});
async function advance(){assert.equal(turns.length,1);turns.shift()();await Promise.resolve();await Promise.resolve();}
async function prepared(){await advance();await advance();await advance();}
try{
 const invalid=C.cloneModel(m);invalid.scene.geometry.localPositions[0]=NaN;
 let h=lane.start('train',invalid,d,{steps:1});await advance();await advance();
 await assert.rejects(h.promise,error=>/GEOMETRIC_|GEOMETRY_|LANGUAGE_/.test(error.message)&&!error.computeTransport);
 assert.equal(worker,undefined);assert.equal(h.started,false);
 failFactory=true;h=lane.start('train',m,d,{steps:1});await prepared();
 await assert.rejects(h.promise,error=>error.computeBeforeWork===true&&error.code==='GEOMETRIC_COMPUTE_WORKER_UNAVAILABLE');assert.equal(h.started,false);
 failFactory=false;h=lane.start('train',m,d,{steps:1});await prepared();worker.onerror({preventDefault(){}});
 await assert.rejects(h.promise,error=>error.computeBeforeWork===true&&error.code==='GEOMETRIC_COMPUTE_WORKER_UNAVAILABLE');assert.equal(h.started,false);
 h=lane.start('train',m,d,{steps:1});await prepared();worker.ready();assert.equal(h.started,true);worker.onerror({preventDefault(){}});
 await assert.rejects(h.promise,error=>error.computeBeforeWork===false&&error.code==='GEOMETRIC_COMPUTE_WORKER_FAILED');assert.equal(worker.stopped,true);
}finally{
 lane.dispose();for(const resolve of turns.splice(0))resolve();
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""")

    def test_resident_worker_reuses_exact_14_page_sources_only_after_bound_decisions(self):
        self.run_js(r"""
const P=await import('./qml/components/engine/RelationCloudPagedGeometry.js'),base=C.createModel(S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:576,layout:'central',distribution:'volume'}),{normalize:true}),.2),O.OMNI_VOCAB,{hidden:84,context:16,seed:42}),
 guest=C.attachGuest(base,Uint8Array.of(0x73,0,0x10,0),{entry:0}),memory=P.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
try{P.write32(memory,C.FILE_MEMORY_START,0x31534647);P.write32(memory,C.FILE_MEMORY_START+4,1);}finally{P.releaseMemory(memory);}
const source=C.detachGuest(guest),first=source.files.pages[0];source.files.pages=Array.from({length:14},(_,index)=>({index:first.index+index,positions:first.positions.slice()}));
const d=O.prepareDataset(O.initSession(),{context:16,maxExamples:8}),opts={steps:2,budgetMs:15000,preserveWindow:true,sampleRound:1,validationExecution:'auto'},
 direct=await C.trainAsync(source,d,{...opts,validationExecution:'sequential'}),witness=C.createOwnedExecution(source),witnessBytes=C.ownedExecutionArrayBytes(witness),
 bindingBytes=source.files.pages.reduce((sum,page)=>sum+page.positions.byteLength,0)+['centers','frames','orientations','cloudSpin','cloudOrbit'].reduce((sum,key)=>sum+source.scene.geometry[key].byteLength,0);
C.releaseOwnedExecution(witness);let worker;
const lane=createComputeLane({workerFactory:()=>worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true}),cooperativePreparation:true,resident:true});
try{
 const seed=lane.start('train',source,d,opts);assert.ok(lane.retainedInputArrayBytes>0);
 const a=await seed.promise;assert.equal(lane.retainedInputArrayBytes,2*seed.sourceArrayBytes+witnessBytes,'pending source, independent candidate and opaque witness must all count');
 assert.equal(seed.resident,true);assert.equal(seed.sourceReused,false);assert.equal(a.validationExecution,'parallel');
 for(const field of ['model','history','before','after','updates','executedTransitions'])assert.deepEqual(a[field],direct[field],field);
 assert.throws(()=>lane.start('train',source,d,opts),/RESIDENT_DECISION_REQUIRED/);
 const corrupted=structuredClone(a.model);corrupted.files.pages[0].positions[3]+=.00001;
 assert.throws(()=>seed.accept(corrupted),/RESIDENT_CANDIDATE_MISMATCH/);
 assert.equal(await seed.accept(a.model),true);assert.equal(lane.busy,false);assert.equal(lane.retainedInputArrayBytes,seed.sourceArrayBytes+witnessBytes+bindingBytes);
 const nextSource=structuredClone(a.model),nextData=structuredClone(d),nextOpts={...opts},oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler');let prepTurns=0,next;
 Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{yield(){prepTurns++;return Promise.resolve();}}});
 try{next=lane.start('train',nextSource,nextData,nextOpts);assert.equal(next.started,true);assert.equal(prepTurns,0,'exact warm reuse must not schedule preparation turns');}
 finally{if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;}
 assert.equal(lane.retainedInputArrayBytes,next.sourceArrayBytes+witnessBytes+bindingBytes,'already-posted reuse retains source, witness and its exact archive/pose binding');
 nextSource.scene.geometry.localPositions.fill(NaN);for(const page of nextSource.files.pages)page.positions.fill(NaN);
 nextData.train.contexts.fill(63);nextOpts.steps=64;
 const b=await next.promise,
  expected=await C.trainAsync(direct.model,d,{...opts,validationExecution:'sequential'});
 assert.equal(next.sourceReused,true);assert.equal(seed.inputArrayBytes-next.inputArrayBytes,seed.sourceArrayBytes);
 assert.deepEqual(b.model,expected.model);assert.deepEqual(b.history,expected.history);
 assert.equal(await next.discard(),true);assert.equal(lane.retainedInputArrayBytes,next.sourceArrayBytes+witnessBytes+bindingBytes);
 const growthScene=structuredClone(a.model.scene),growthOriginal=structuredClone(growthScene),post=worker.postMessage.bind(worker);let growthPacket;
 worker.postMessage=(packet,...rest)=>{if(packet.options?.scene)growthPacket=packet.options.scene;return post(packet,...rest);};
 const retry=lane.start('train',a.model,d,{...opts,scene:growthScene});assert.equal(retry.started,true);growthScene.geometry.localPositions.fill(NaN);
 assert.deepEqual(growthPacket,growthOriginal,'growth options must be owned before immediate posting');
 const repeated=await retry.promise;assert.equal(retry.sourceReused,true);
 assert.deepEqual(repeated.model,b.model);assert.equal(await retry.discard(),true);
 const changed=structuredClone(a.model);changed.scene.time+=.1;
 const reseed=lane.start('train',changed,d,opts);await reseed.promise;assert.equal(reseed.sourceReused,false);assert.equal(await reseed.discard(),true);
 const wire=worker.traffic.filter(event=>event.direction==='out'&&event.kind==='train');
 assert.deepEqual(wire.map(event=>event.hasModel),[true,false,false,true]);assert.deepEqual(wire.map(event=>event.residentSeed),[true,false,false,true]);
 assert.equal(wire[1].resident.sourceId,wire[0].id);assert.equal(wire[1].resident.revision,1);assert.equal(wire[2].resident.revision,1);
 assert.equal(worker.nestedTraffic.filter(event=>event.kind==='start').length,1);assert.ok(worker.nestedTraffic.every(event=>event.depth===1));
 lane.dispose();assert.equal(lane.retainedInputArrayBytes,0);assert.equal(await reseed.accept(a.model),false);
}finally{lane.dispose();await closed();}
""",timeout=90)

    def test_parent_archive_witness_reuses_only_exact_private_source_bindings_and_releases_on_forgery(self):
        self.run_js(r"""
const source=await archivedModel(),original=C.cloneModel(source),d=dataset(),opts={steps:1,budgetMs:15000,validationExecution:'sequential'},
 instrument=await auditedParentArchiveLane(),audit=instrument.audit;let worker,forge=false;
const lane=instrument.create({resident:true,cooperativePreparation:true,workerFactory:()=>{
 worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});
 worker.native.prependListener('message',data=>{if(forge&&data.kind==='result')data.result.model.files.pages[0].positions[8]+=.00001;});return worker;
}});
try{
 const first=lane.start('train',source,d,opts);source.files.pages[0].positions.fill(.1);
 const a=await first.promise,expected=await C.trainAsync(original,d,opts);
 assert.deepEqual(a.model,expected.model);assert.equal(audit.created,1);assert.equal(audit.admitted,1);assert.equal(audit.live.size,1);
 assert.equal(await first.discard(),true);
 const second=lane.start('train',original,d,opts),b=await second.promise;
 assert.equal(second.sourceReused,true);assert.equal(audit.created,1,'unchanged source/pose reuses the same private witness');
 assert.equal(audit.admitted,2);assert.deepEqual(b.model,expected.model);assert.notEqual(b.model.files.pages[0].positions.buffer,a.model.files.pages[0].positions.buffer);
 assert.equal(await second.discard(),true);
 const moved=C.cloneModel(original);moved.scene.time+=.1;C.validateModel(moved);
 const third=lane.start('train',moved,d,opts),c=await third.promise;
 assert.equal(third.sourceReused,false);assert.equal(audit.created,2);assert.equal(audit.released,1);assert.equal(audit.live.size,1);
 assert.equal(audit.admitted,3);assert.deepEqual(c.model,(await C.trainAsync(moved,d,opts)).model);assert.equal(await third.discard(),true);
 const oldHandler=worker.onmessage,admissions=audit.admitted;forge=true;
 const bad=lane.start('train',moved,d,opts);await assert.rejects(bad.promise,/GEOMETRIC_COMPUTE_FILES_CHANGED/);
 assert.equal(audit.admitted,admissions,'forged archive bytes fail binding before any witness use');assert.equal(audit.live.size,0);assert.equal(lane.retainedInputArrayBytes,0);
 forge=false;const replacement=lane.start('train',moved,d,opts);
 oldHandler({data:{schema:'gg.cloud-geometric.compute.v1',kind:'error',id:1,seq:1,error:'STALE_WITNESS'}});
 const fresh=await replacement.promise;assert.deepEqual(fresh.model,c.model);assert.equal(audit.created,3);assert.equal(audit.live.size,1);
 assert.equal(await replacement.discard(),true);lane.dispose();assert.equal(audit.live.size,0);assert.equal(audit.released,3);assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();await closed();delete globalThis.__ggParentArchiveAudit;}
""",timeout=90)

    def test_parent_archive_witness_cancelled_admission_cannot_release_or_adopt_a_new_epoch(self):
        self.run_js(r"""
const source=await archivedModel(),d=dataset(),opts={steps:1,budgetMs:15000,validationExecution:'sequential'},instrument=await auditedParentArchiveLane(),audit=instrument.audit;
let release;const gate=new Promise(resolve=>release=resolve);audit.gate=gate;
const lane=instrument.create({resident:true,cooperativePreparation:true,workerFactory:()=>new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true})});
async function until(predicate){const end=performance.now()+10000;while(!predicate()&&performance.now()<end)await new Promise(resolve=>setTimeout(resolve,2));assert.ok(predicate());}
try{
 const first=lane.start('train',source,d,opts);await until(()=>audit.waiting===1);assert.equal(first.settled,false);assert.equal(audit.live.size,1);
 first.cancel();await assert.rejects(first.promise,/GEOMETRIC_CANCELLED/);assert.equal(audit.live.size,0);assert.equal(lane.retainedInputArrayBytes,0);
 audit.gate=null;const replacement=lane.start('train',source,d,opts);release();first.cancel();
 const result=await replacement.promise;assert.equal(audit.created,2);assert.equal(audit.live.size,1);
 assert.deepEqual(result.model,(await C.trainAsync(source,d,opts)).model);assert.equal(await replacement.discard(),true);
 lane.dispose();assert.equal(audit.live.size,0);assert.equal(audit.released,2);assert.equal(lane.retainedInputArrayBytes,0);
}finally{release();lane.dispose();await closed();delete globalThis.__ggParentArchiveAudit;}
""",timeout=90)

    def test_cooperative_primary_source_uses_one_async_owner_and_rebinds_new_decoder_exactly(self):
        self.run_js(r"""
const source=(await C.enableCausalLanguageAsync(C.attachFactorizedTensor(await archivedModel(),{rows:8192,columns:8192,rank:2}),
 {width:8,layers:1,heads:2,ffn:10,context:32,factorRank:2,seed:42})).model,
 original=C.cloneModel(source),d=dataset(),opts={steps:1,budgetMs:15000,validationExecution:'sequential'},
 instrument=await auditedParentArchiveLane(),audit=instrument.audit,workers=[],
 lane=instrument.create({resident:true,cooperativePreparation:true,workerFactory:()=>{
  const worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});workers.push(worker);return worker;
 }});
try{
 const first=lane.start('train',source,d,opts),a=await first.promise;
 assert.deepEqual(a.model,(await C.trainAsync(source,d,opts)).model);
 assert.equal(audit.asyncCreated,1);assert.equal(audit.syncCreated,0);assert.equal(audit.described,1);
 assert.equal(audit.admitted,1,'terminal must still independently admit the complete candidate');assert.equal(await first.discard(),true);
 const repeat=lane.start('train',source,d,opts);await repeat.promise;
 assert.equal(repeat.sourceReused,true);assert.equal(audit.asyncCreated,1);assert.equal(await repeat.discard(),true);
 const grown=(await C.growCausalLanguageAsync(source,{kind:'ffn',add:1,seed:7,featureRow:0})).model;
 assert.deepEqual(grown.files,source.files);assert.equal(grown.scene.time,source.scene.time);
 assert.notDeepEqual(grown.language,source.language);
 const next=lane.start('train',grown,d,opts),b=await next.promise;
 assert.equal(next.sourceReused,false);assert.equal(audit.asyncCreated,2);assert.equal(audit.syncCreated,0);assert.equal(audit.released,1);
 assert.equal(audit.described,2);assert.deepEqual(b.model,(await C.trainAsync(grown,d,opts)).model);
 assert.deepEqual(b.model.language,grown.language);assert.deepEqual(b.model.tensor,grown.tensor);
 assert.equal(workers.length,1,'a changed decoder reseeds the same healthy worker, never the old source witness');
 assert.equal(await next.discard(),true);assert.deepEqual(source,original);
 lane.dispose();assert.equal(audit.live.size,0);assert.equal(audit.released,2);assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();await closed();delete globalThis.__ggParentArchiveAudit;}
""",timeout=90)

    def test_cancelled_async_primary_source_owner_cannot_escape_or_release_a_new_epoch(self):
        self.run_js(r"""
const source=C.attachFactorizedTensor(model(),{rows:8192,columns:8192,rank:2}),d=dataset(),
 instrument=await auditedParentArchiveLane(),audit=instrument.audit;let release;
audit.creationGate=new Promise(resolve=>release=resolve);
const workers=[],lane=instrument.create({resident:true,cooperativePreparation:true,workerFactory:()=>{
 const worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});workers.push(worker);return worker;
}}),until=async predicate=>{const end=performance.now()+10000;while(!predicate()&&performance.now()<end)await new Promise(resolve=>setTimeout(resolve,2));assert.ok(predicate());};
try{
 const first=lane.start('train',source,d,{steps:1,budgetMs:15000});await until(()=>audit.creating===1);
 assert.equal(first.started,false);assert.equal(workers.length,0);assert.equal(audit.live.size,1);
 first.cancel();await assert.rejects(first.promise,/GEOMETRIC_CANCELLED/);assert.equal(lane.retainedInputArrayBytes,0);
 audit.creationGate=null;const second=lane.start('train',source,d,{steps:1,budgetMs:15000});await until(()=>second.started);
 assert.equal(audit.live.size,2);release();await until(()=>audit.released===1);
 assert.equal(audit.live.size,1,'late owner creation must release only its own old handle');
 const result=await second.promise;assert.deepEqual(result.model,(await C.trainAsync(source,d,{steps:1})).model);
 assert.equal(await second.discard(),true);lane.dispose();assert.equal(audit.live.size,0);assert.equal(audit.released,2);
 assert.equal(lane.retainedInputArrayBytes,0);assert.equal(audit.syncCreated,0);
}finally{release();lane.dispose();await closed();delete globalThis.__ggParentArchiveAudit;}
""",timeout=60)

    def test_accepted_resident_primary_growth_refreshes_resized_source_witness_without_worker_restart(self):
        self.run_js(r"""
const vocab=['\ufffd','a','b'],scene=points=>S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:points,layout:'central',distribution:'volume'}),{normalize:true}),.5),
 source=C.attachFactorizedTensor(C.resizeContext(C.createModel(scene(128),vocab,{hidden:4,seed:42}),16),{rows:8192,columns:8192,rank:2}),
 make=rows=>({count:rows.length,context:16,contexts:Uint16Array.from(rows.flatMap(r=>[...Array(12).fill(0),...r[0]])),targets:Uint16Array.from(rows.map(r=>r[1]))}),
 d={vocab,context:16,train:make([[[0,0,0,1],1],[[0,0,0,2],2],[[1,0,0,1],1],[[2,0,0,2],2]]),
 validation:make([[[0,1,0,1],1],[[0,2,0,2],2]])},
 opts={steps:32,add:1,learningRate:.1,preserveWindow:true,scene:scene(256),budgetMs:15000,validationExecution:'sequential'},
 expected=await C.growCandidateAsync(source,d,opts),instrument=await auditedParentArchiveLane(),audit=instrument.audit,workers=[],
 lane=instrument.create({resident:true,cooperativePreparation:true,workerFactory:()=>{
  const worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});workers.push(worker);return worker;
 }});
assert.equal(expected.accepted,true,'real matched 32-update fixture must retain the additional primary neuron');
assert.equal(expected.model.hidden,5);assert.equal(expected.model.scene.geometry.count,2304);
try{
 const growth=lane.start('grow',source,d,opts),result=await growth.promise;
 assert.deepEqual(result.model,expected.model);assert.equal(result.accepted,true);assert.equal(audit.asyncCreated,1);
 assert.equal(await growth.accept(result.model),true);
 const continued=lane.start('train',result.model,d,{steps:1,budgetMs:15000}),next=await continued.promise;
 assert.equal(continued.sourceReused,true);assert.equal(workers.length,1);
 assert.equal(audit.asyncCreated,2,'new scene topology needs a fresh private witness, not a stale source binding');
 assert.equal(audit.released,1);assert.deepEqual(next.model,(await C.trainAsync(expected.model,d,{steps:1})).model);
 assert.equal(await continued.discard(),true);lane.dispose();assert.equal(audit.live.size,0);assert.equal(audit.released,2);
 assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();await closed();delete globalThis.__ggParentArchiveAudit;}
""",timeout=90)

    def test_false_returning_reentrant_cancel_hook_cannot_transfer_old_source_owner_to_replacement(self):
        self.run_js(r"""
const source=C.attachFactorizedTensor(model(),{rows:8192,columns:8192,rank:2}),d=dataset(),
 instrument=await auditedParentArchiveLane(),audit=instrument.audit,workers=[];let replacement=null,armed=true;
const lane=instrument.create({resident:true,cooperativePreparation:true,workerFactory:()=>{
 const worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});workers.push(worker);return worker;
}});
try{
 const first=lane.start('train',source,d,{steps:1,budgetMs:15000,shouldCancel:()=>{
  if(armed&&audit.described===1){armed=false;lane.dispose();replacement=lane.start('train',source,d,{steps:1,budgetMs:15000});}
  return false;
 }});
 await assert.rejects(first.promise,/GEOMETRIC_CANCELLED/);assert.ok(replacement);
 const result=await replacement.promise;
 assert.deepEqual(result.model,(await C.trainAsync(source,d,{steps:1})).model);
 assert.equal(first.started,false,'the disposed request must never post after a false-returning callback');
 assert.equal(workers.length,1);assert.equal(audit.asyncCreated,2);assert.equal(audit.released,1);assert.equal(audit.live.size,1);
 assert.equal(await replacement.discard(),true);lane.dispose();assert.equal(audit.released,2);assert.equal(audit.live.size,0);
 assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();await closed();delete globalThis.__ggParentArchiveAudit;}
""",timeout=60)

    def test_exact_resident_reuse_posts_without_preparation_turns_and_keeps_guards(self):
        self.run_js(r"""
const m=model(),d=dataset(),expected=await C.trainAsync(m,d,{steps:1,validationExecution:'sequential'}),
 computeSchema='gg.cloud-geometric.compute.v1',residentSchema='gg.cloud-geometric.compute.resident.v1',timers=new Map();let sequence=0,time=0,hold=false,worker;
class Fake{constructor(){this.requests=[];queueMicrotask(()=>this.emit({kind:'ready',resident:residentSchema}));}
 postMessage(value){
  if(value.kind==='decision')queueMicrotask(()=>this.emit({kind:'decision',id:value.id,accepted:value.accepted,ok:true,
   resident:{...value.resident,revision:value.resident.revision+(value.accepted?1:0)}}));
  else{this.requests.push(structuredClone(value));if(!hold)queueMicrotask(()=>this.emit({kind:'result',id:value.id,seq:1,resident:value.resident,result:expected}));}
 }
 terminate(){this.stopped=true;}emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),cooperativePreparation:true,resident:true,now:()=>time,
 setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
async function warm(){hold=false;const h=lane.start('train',m,d,{steps:1});await h.promise;assert.equal(await h.discard(),true);hold=true;}
try{
 await warm();const previous=worker.requests.length,copy=structuredClone(m),data=structuredClone(d),opts={steps:1},
  oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler');let turns=0,h;
 Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{yield(){turns++;return Promise.resolve();}}});
 try{h=lane.start('train',copy,data,opts);assert.equal(h.started,true);assert.equal(h.sourceReused,true);assert.equal(turns,0);}
 finally{if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;}
 copy.scene.geometry.localPositions.fill(NaN);data.train.contexts.fill(63);opts.steps=64;
 assert.equal(worker.requests.length,previous+1);const request=worker.requests.at(-1);assert.equal(Object.hasOwn(request,'model'),false);
 assert.deepEqual(request.dataset.train.contexts,d.train.contexts);assert.equal(request.options.steps,1);
 h.cancel();await assert.rejects(h.promise,/CANCELLED/);assert.equal(worker.stopped,true);
 await warm();const count=worker.requests.length,denied=lane.start('train',m,d,{steps:1,shouldCancel:()=>true});
 assert.equal(denied.started,false);await assert.rejects(denied.promise,/CANCELLED/);assert.equal(worker.requests.length,count);
 await warm();const clockDenied=lane.start('train',m,d,{steps:1,budgetMs:7,shouldCancel:()=>{time=7;return false;}});
 assert.equal(clockDenied.started,false);await assert.rejects(clockDenied.promise,/WORKER_TIMEOUT/);assert.equal(timers.size,0);
 time=0;await warm();const changed=structuredClone(m);changed.scene.time+=.1;
 const reseed=lane.start('train',changed,d,{steps:1});assert.equal(reseed.started,false,'changed source must retain cooperative reseed preparation');
 reseed.cancel();await assert.rejects(reseed.promise,/CANCELLED/);
}finally{lane.dispose();}
""")

    def test_resident_cancel_generation_and_decision_timeout_never_adopt_stale_state(self):
        self.run_js(r"""
const m=model(),d=dataset(),original=plain(m);let worker;
const lane=createComputeLane({workerFactory:()=>worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true}),cooperativePreparation:true,resident:true});
try{
 const h=lane.start('train',m,d,{steps:1}),result=await h.promise;assert.equal(await h.discard(),true);
 const stale=lane.start('train',m,d,{steps:64,validationExecution:'auto',budgetMs:15000});h.cancel();assert.equal(stale.settled,false);
 stale.cancel();await assert.rejects(stale.promise,/CANCELLED/);
 assert.equal(await h.accept(result.model),false);assert.equal(plain(m),original);
 const fresh=lane.start('train',m,d,{steps:1});await fresh.promise;assert.equal(fresh.sourceReused,false);
 const wire=worker.traffic.filter(event=>event.direction==='out'&&event.kind==='train').at(-1);
 worker.postMessage({schema:'gg.cloud-geometric.compute.v1',kind:'decision',id:wire.id+999,accepted:true,resident:wire.resident});
 assert.equal(await fresh.discard(),true,'a stale decision must not settle or adopt the current candidate');
 const abandoned=lane.start('train',m,d,{steps:1}),candidate=await abandoned.promise;abandoned.cancel();
 assert.equal(await abandoned.accept(candidate.model),false);assert.equal(lane.busy,false);
}finally{lane.dispose();await closed();}
const computeSchema='gg.cloud-geometric.compute.v1',residentSchema='gg.cloud-geometric.compute.resident.v1',timers=new Map();let sequence=0;
class Fake{constructor(){this.requests=[];queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready',resident:residentSchema}}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const expected=await C.trainAsync(m,d,{steps:1,validationExecution:'sequential'}),fake=createComputeLane({workerFactory:()=>worker=new Fake(),resident:true,
 setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
try{
 const h=fake.start('train',m,d,{steps:1});await Promise.resolve();const request=worker.requests[0];
 worker.emit({kind:'result',id:request.id,seq:1,resident:request.resident,result:expected});await h.promise;
 const decided=h.accept(expected.model),changed=structuredClone(expected.model);changed.scene.time+=1;
 assert.throws(()=>h.accept(changed),/CANDIDATE_MISMATCH/);
 const [timerId,timer]=[...timers.entries()].find(([,timer])=>timer.ms===1000);
 timers.delete(timerId);timer.fn();assert.equal(await decided,false);assert.equal(worker.stopped,true);assert.equal(timers.size,0);
}finally{fake.dispose();}
""")

    def test_parallel_score_metadata_is_validated_without_observers_and_bound_to_requested_mode(self):
        self.run_js(r"""
const m=model(),d=dataset(),computeSchema='gg.cloud-geometric.compute.v1';let worker;
class Fake{constructor(){this.requests=[];queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake()}),base={phase:'before',examples:1,totalExamples:d.validation.count},
 genuine=await C.trainAsync(m,d,{steps:1,validationExecution:'sequential'});
try{
 const events=[],h=lane.start('train',m,d,{steps:1,validationExecution:'auto',onScoreProgress:event=>events.push(event)});await Promise.resolve();
 const valid=[base,{...base,parallel:false},{...base,parallel:true,concurrent:true},{...base,parallel:true,concurrent:false},{...base,phase:'after',parallel:true}];
 valid.forEach((event,index)=>worker.emit({kind:'score',id:worker.requests[0].id,seq:index+1,event}));assert.deepEqual(events,valid);
 h.cancel();await assert.rejects(h.promise,/CANCELLED/);
 for(const event of [{...base,parallel:1},{...base,parallel:true},{...base,concurrent:true},{...base,parallel:false,concurrent:false},
  {...base,phase:'after',parallel:true,concurrent:false},{...base,parallel:true,concurrent:true,extra:true}]){
  const bad=lane.start('train',m,d,{steps:1,validationExecution:'auto'});await Promise.resolve();worker.emit({kind:'score',id:worker.requests[0].id,seq:1,event});
  await assert.rejects(bad.promise,/SCORE_INVALID/);
 }
 for(const [opts,mode] of [[{},'invented'],[{},'parallel'],[{},'sequential-fallback'],[{},undefined],
  [{validationExecution:'auto',execution:'reference'},'parallel'],[{validationExecution:'parallel'},'sequential-fallback']]){
  const bad=lane.start('train',m,d,{steps:1,...opts});await Promise.resolve();worker.emit({kind:'result',id:worker.requests[0].id,seq:1,result:{...genuine,validationExecution:mode}});
  await assert.rejects(bad.promise,/RESULT_MODE_INVALID/);
 }
}finally{lane.dispose();}
""")

    def test_nested_score_fallback_budget_and_descendant_lifetimes_remain_bounded(self):
        self.run_js(r"""
const source=model(),d=dataset(),expected=await C.trainAsync(source,d,{steps:1,validationExecution:'sequential'});let worker;
for(const mode of ['auto','parallel']){
 const lane=createComputeLane({workerFactory:()=>worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),
  {name:'gg-geometric-compute',dedicatedScope:true,nestedFactoryFailure:true}),cooperativePreparation:true,resident:true});
 try{
  const h=lane.start('train',source,d,{steps:1,validationExecution:mode,budgetMs:15000});
  if(mode==='auto'){const result=await h.promise;assert.equal(result.validationExecution,'sequential-fallback');assert.deepEqual(result.model,expected.model);
   assert.deepEqual(result.history,expected.history);assert.equal(await h.discard(),true);}
  else await assert.rejects(h.promise,/GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE/);
  assert.equal(worker.nestedTraffic.length,0);
 }finally{lane.dispose();await closed();}
}
async function until(predicate){const end=performance.now()+5000;while(!predicate()&&performance.now()<end)await new Promise(resolve=>setTimeout(resolve,5));assert.ok(predicate());}
const lane=createComputeLane({workerFactory:()=>worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),
 {name:'gg-geometric-compute',dedicatedScope:true,nestedWithholdResults:true}),cooperativePreparation:true,resident:true});
try{
 const h=lane.start('train',source,d,{steps:1,validationExecution:'auto',budgetMs:1500});
 await until(()=>worker?.nestedTraffic.some(event=>event.kind==='start'&&Atomics.load(nestedHeartbeats,event.slot)>0));
 const result=await h.promise;assert.equal(result.status,'BUDGET');assert.equal(result.metricsComplete,false);assert.equal(result.after,null);
 assert.equal(result.workCountersComplete,false);assert.throws(()=>h.accept(result.model),/CANDIDATE_MISMATCH/);
 await until(()=>worker.nestedTraffic.some(event=>event.kind==='exit'));assert.equal(await h.discard(),true);
 assert.equal(activeWorkers.size,1,'score timeout must preserve the reusable compute worker');
}finally{lane.dispose();await closed();}
// Requesting10s leaves the15s idle timeout distinct; only this fixture
// compresses that idle timeout to exercise the real nested release path.
const idle=createComputeLane({workerFactory:()=>worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),
 {name:'gg-geometric-compute',dedicatedScope:true,nestedIdleMs:100}),resident:true});
try{
 const h=idle.start('train',source,d,{steps:1,validationExecution:'auto',budgetMs:10000});await h.promise;assert.equal(await h.discard(),true);
 await until(()=>worker.nestedTraffic.some(event=>event.kind==='exit'));assert.equal(activeWorkers.size,1);
 assert.equal(worker.nestedTraffic.filter(event=>event.kind==='start').length,1);
}finally{idle.dispose();await closed();}
""",timeout=60)

    def test_one_retained_source_trial_runs_during_14_page_admission_and_parks_without_chaining(self):
        self.run_js(r"""
const source=await archivedModel(),d=dataset(),nextData=structuredClone(d),aOpts={steps:2,budgetMs:15000,validationExecution:'auto'},
 bOpts={steps:2,learningRate:.05,sampleRound:1,budgetMs:15000,validationExecution:'auto'},
 expectedA=await C.trainAsync(source,d,{...aOpts,validationExecution:'sequential'}),
 expectedB=await C.trainAsync(source,nextData,{...bOpts,validationExecution:'sequential'}),
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),realPerformance=globalThis.performance,held=[],progress=[];
let hold=false,marked=false,perf=0,worker,child,launch,earlyChain;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>marked?perf+=.25:realPerformance.now()}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{
 postTask(callback,options){return new Promise((resolve,reject)=>setTimeout(()=>{if(options.signal.aborted){reject(Error('TEST_ABORTED'));return;}try{callback();resolve();}catch(error){reject(error);}},0));},
 yield:()=>hold?new Promise(resolve=>held.push(resolve)):new Promise(resolve=>setTimeout(resolve,0))}});
const lane=createComputeLane({workerFactory:()=>{
 worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});
 worker.native.prependListener('message',data=>{if(data.kind==='result'&&!marked){marked=true;hold=true;perf=realPerformance.now();}});return worker;
},resident:true,cooperativePreparation:true});
async function until(predicate){const end=realPerformance.now()+10000;while(!predicate()&&realPerformance.now()<end)await new Promise(resolve=>setTimeout(resolve,5));assert.ok(predicate());}
try{
 const first=lane.start('train',source,d,{...aOpts,onCandidateReady:async(metadata,startNext)=>{
  metadata.before.loss=999;
  launch=startNext(nextData,{...bOpts,onProgress:event=>progress.push(event.updates),onCandidateReady:async(meta,next)=>{earlyChain=await next(d,bOpts);}});
  nextData.train.contexts.fill(63);child=await launch;
 }});
 await until(()=>child&&progress.includes(2)&&worker.traffic.filter(event=>event.direction==='in'&&event.kind==='result').length===2);
 assert.equal(first.settled,false,'A admission is deliberately held');assert.equal(child.settled,false,'B raw terminal must park behind A bulk admission');
 assert.equal(worker.traffic.filter(event=>event.direction==='out'&&event.kind==='train').length,2);assert.equal(earlyChain,undefined);
 hold=false;for(const resolve of held.splice(0))resolve();
 const a=await first.promise;assert.deepEqual(a.model,expectedA.model);assert.deepEqual(a.before,expectedA.before);
 assert.equal(first.admittedDescriptionFor(a.model).steps,2,'A protected artifact survives the technical discard');
 const b=await child.promise;assert.deepEqual(b.model,expectedB.model);assert.deepEqual(b.history,expectedB.history);
 await child.candidateReady;assert.equal(earlyChain,null,'B cannot start C before A final rejection');
 assert.throws(()=>child.accept(b.model),/PARENT_PENDING/);
 assert.equal(await first.discard(),true);first.cancel();assert.equal(child.admittedDescriptionFor(b.model).steps,2,'stale A cancel cannot affect promoted B');
 assert.equal(await child.discard(),true);assert.equal(lane.busy,false);assert.equal(worker.nestedTraffic.filter(event=>event.kind==='start').length,1);
}finally{
 hold=false;for(const resolve of held.splice(0))resolve();lane.dispose();await closed();
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""",timeout=90)

    def test_admission_overlap_accept_invalid_cancel_deadline_and_stale_lifetimes(self):
        self.run_js(r"""
const source=await archivedModel(),d=dataset(),expected=await C.trainAsync(source,d,{steps:1,validationExecution:'sequential'}),
 oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),
 computeSchema='gg.cloud-geometric.compute.v1',residentSchema='gg.cloud-geometric.compute.resident.v1',flow='gg.cloud-geometric.compute.credit.v1';
let perf=0;Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>perf+=.25}});
try{
 for(const scenario of ['accept','invalid','cancel','deadline']){
  const held=[],timers=new Map(),workers=[];let first,child,worker,time=0,sequence=0,holdA=true,holdB=true,fault=true;
  Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{yield:()=>
   (first?.settled?holdB:holdA)?new Promise(resolve=>held.push(resolve)):new Promise(resolve=>setTimeout(resolve,0))}});
  class Fake{constructor(){this.requests=[];this.results=0;workers.push(this);queueMicrotask(()=>this.emit({kind:'ready',resident:residentSchema,flowControl:flow}));}
   postMessage(value){
    if(value.kind==='ack')return;
    if(value.kind==='decision'){queueMicrotask(()=>this.emit({kind:'decision',id:value.id,accepted:value.accepted,ok:true,
     resident:{...value.resident,revision:value.resident.revision+(value.accepted?1:0)}}));return;}
    this.requests.push(structuredClone(value));const index=this.requests.length;
    queueMicrotask(()=>{this.emit({kind:'progress',id:value.id,seq:1,event:{updates:1,steps:1,transitions:4}});
     const result=structuredClone(expected);if(fault&&scenario==='invalid'&&index===1)result.updates=0;
     this.results++;this.emit({kind:'result',id:value.id,seq:2,resident:value.resident,result});});
   }
   terminate(){this.stopped=true;}emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
  const lane=createComputeLane({workerFactory:()=>worker=new Fake(),resident:true,now:()=>time,
   setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
  async function until(predicate){for(let i=0;i<2000&&!predicate();i++)await new Promise(resolve=>setTimeout(resolve,0));assert.ok(predicate());}
  try{
   first=lane.start('train',source,d,{steps:1,onCandidateReady:async(metadata,startNext)=>{child=await startNext(d,{steps:1});child?.promise.catch(()=>{});}});
   await until(()=>child&&worker.results===2&&held.length>0);assert.equal(first.settled,false);assert.equal(child.settled,false);
   const originalWorker=worker;
   if(scenario==='accept'){
    holdA=false;for(const resolve of held.splice(0))resolve();const a=await first.promise;
    const changed=structuredClone(a.model);changed.scene.time+=1;assert.throws(()=>first.accept(changed),/CANDIDATE_MISMATCH/);
    assert.equal(child.settled,false,'forged A acceptance must not silently settle B');
    assert.equal(await first.accept(a.model),false,'rewound A uses the existing confirmed-save/reseed path');
    await assert.rejects(child.promise,/CANCELLED/);assert.deepEqual(a.model,expected.model);assert.equal(first.error,null);
   }else if(scenario==='cancel'){
    first.cancel();await assert.rejects(first.promise,/CANCELLED/);await assert.rejects(child.promise,/CANCELLED/);
   }else{
    if(scenario==='deadline')time=16000;
    holdA=false;for(const resolve of held.splice(0))resolve();
    const failure=scenario==='invalid'?/RESULT_COUNTERS_INVALID/:/WORKER_TIMEOUT/;
    await assert.rejects(first.promise,failure);await assert.rejects(child.promise,failure);
   }
   assert.equal(originalWorker.stopped,true);assert.equal(lane.retainedInputArrayBytes,0);assert.equal(timers.size,0);
   fault=false;holdA=holdB=false;time=0;
   const replacement=lane.start('train',source,d,{steps:1});first.cancel();for(const resolve of held.splice(0))resolve();
   const fresh=await replacement.promise;assert.deepEqual(fresh.model,expected.model);assert.equal(worker.stopped,undefined);
   assert.equal(await replacement.discard(),true);assert.equal(lane.busy,false);
  }finally{holdA=holdB=false;for(const resolve of held.splice(0))resolve();lane.dispose();}
 }
}finally{
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""",timeout=90)

    def test_promoted_child_does_not_retain_released_ancestor_result_or_handle(self):
        self.run_js(r"""
assert.equal(typeof globalThis.gc,'function');
const source=await archivedModel(),d=dataset(),expected=await C.trainAsync(source,d,{steps:1,validationExecution:'sequential'}),
 computeSchema='gg.cloud-geometric.compute.v1',residentSchema='gg.cloud-geometric.compute.resident.v1';let worker,spawned;
class Fake{constructor(){this.requests=[];queueMicrotask(()=>this.emit({kind:'ready',resident:residentSchema}));}
 postMessage(value){
  if(value.kind==='decision'){queueMicrotask(()=>this.emit({kind:'decision',id:value.id,accepted:value.accepted,ok:true,
   resident:{...value.resident,revision:value.resident.revision+(value.accepted?1:0)}}));return;}
  this.requests.push(structuredClone(value));
  if(this.requests.length===1)queueMicrotask(()=>this.emit({kind:'result',id:value.id,seq:1,resident:value.resident,result:expected}));
 }
 terminate(){this.stopped=true;}emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),resident:true,cooperativePreparation:true});
async function ready(metadata,startNext){spawned=await startNext(d,{steps:1});}
async function releaseParent(){
 const parent=lane.start('train',source,d,{steps:1,onCandidateReady:ready}),result=await parent.promise;
 await parent.candidateReady;assert.ok(spawned);assert.equal(await parent.discard(),true);
 return {child:spawned,resultRef:new WeakRef(result),handleRef:new WeakRef(parent)};
}
try{
 const {child,resultRef,handleRef}=await releaseParent();spawned=null;assert.equal(child.settled,false);
 let released=false;
 for(let i=0;i<30;i++){
  await new Promise(resolve=>setTimeout(resolve,0));globalThis.gc();
  if(resultRef.deref()===undefined&&handleRef.deref()===undefined){released=true;break;}
 }
 assert.equal(released,true,'the live child must not root prior full results/handles through a parent chain');
 assert.ok(lane.retainedInputArrayBytes>0);child.cancel();await assert.rejects(child.promise,/CANCELLED/);assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();}
""",expose_gc=True)

    def test_async_terminal_admission_owns_all_metadata_and_pages_and_keeps_one_dispatch_owner(self):
        self.run_js(r"""
const source=await archivedModel(),d=dataset(),expected=await C.trainAsync(source,d,{steps:1,validationExecution:'sequential'}),frozen=structuredClone(expected),
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),tasks=[],yields=[],timers=new Map(),events=[],
 computeSchema='gg.cloud-geometric.compute.v1',residentSchema='gg.cloud-geometric.compute.resident.v1',flow='gg.cloud-geometric.compute.credit.v1';let perf=0,sequence=0,worker;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>perf+=.25}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{
 postTask(callback,options){tasks.push({callback,signal:options.signal,done:false});return new Promise(()=>{});},
 yield:()=>new Promise(resolve=>yields.push(resolve))}});
class Fake{constructor(){this.requests=[];this.acks=[];queueMicrotask(()=>this.emit({kind:'ready',resident:residentSchema,flowControl:flow}));}
 postMessage(value){if(value.kind==='ack')this.acks.push(value);else if(value.kind==='decision')queueMicrotask(()=>this.emit({kind:'decision',id:value.id,accepted:value.accepted,ok:true,
  resident:{...value.resident,revision:value.resident.revision+(value.accepted?1:0)}}));else this.requests.push(value);}
 terminate(){this.stopped=true;}emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),resident:true,now:()=>0,
 setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
async function dispatch(){const task=tasks.find(task=>!task.done&&!task.signal.aborted);assert.ok(task);task.done=true;task.callback();await Promise.resolve();await Promise.resolve();}
try{
 const h=lane.start('train',source,d,{steps:1,onProgress:()=>events.push('progress')});await Promise.resolve();const request=worker.requests[0];
 worker.emit({kind:'progress',id:request.id,seq:1,event:{updates:1,steps:1,transitions:4}});
 expected.description={hidden:-777};worker.emit({kind:'result',id:request.id,seq:2,resident:request.resident,result:expected});
 assert.equal(tasks.length,1);await dispatch();assert.deepEqual(events,['progress']);assert.equal(worker.acks.length,1);
 await dispatch();assert.equal(h.settled,false);assert.ok(yields.length,'14-page admission must provide cooperative task opportunities');
 worker.emit({kind:'progress',id:request.id,seq:3,event:{updates:1,steps:1,transitions:4}});
 assert.equal(tasks.length,2,'async admission must retain the sole ordered dispatcher');
 expected.model.scene.geometry.localPositions.fill(NaN);for(const page of expected.model.files.pages)page.positions.fill(NaN);
 expected.updates=64;expected.executedTransitions=0;expected.before.loss=999;expected.after.examples=0;expected.history.length=0;
 for(let i=0;i<500&&!h.settled;i++){if(yields.length)yields.shift()();await Promise.resolve();await Promise.resolve();if(i%4===0)await new Promise(resolve=>setTimeout(resolve,0));}
 assert.equal(h.settled,true);const result=await h.promise;
 for(const field of ['model','before','after','history','updates','executedTransitions'])assert.deepEqual(result[field],frozen[field],field);
 const report=h.admittedDescriptionFor(result.model);assert.equal(report.hidden,source.hidden);assert.equal(report.steps,1);report.hidden=-1;
 assert.equal(h.admittedDescriptionFor(result.model).hidden,source.hidden,'report callers must not mutate the protected cache');
 const changed=structuredClone(result.model);changed.scene.time+=1;assert.throws(()=>h.admittedDescriptionFor(changed),/CANDIDATE_MISMATCH/);
 assert.deepEqual(events,['progress']);assert.equal(worker.acks.length,1,'terminal delivery never grants observer credit');assert.equal(await h.discard(),true);
 assert.equal(h.admittedDescriptionFor(result.model),null);
}finally{
 lane.dispose();for(const resolve of yields.splice(0))resolve();
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""")

    def test_async_terminal_cancel_epoch_and_due_deadline_cannot_settle_or_clear_replacement_job(self):
        self.run_js(r"""
const source=await archivedModel(),d=dataset(),result=await C.trainAsync(source,d,{steps:1,validationExecution:'sequential'}),
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),tasks=[],yields=[],timers=new Map(),workers=[],
 computeSchema='gg.cloud-geometric.compute.v1',flow='gg.cloud-geometric.compute.credit.v1';let perf=0,time=0,sequence=0;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>perf+=.25}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{postTask(callback,options){tasks.push({callback,signal:options.signal,done:false});return new Promise(()=>{});},
 yield:()=>new Promise(resolve=>yields.push(resolve))}});
class Fake{constructor(){this.requests=[];workers.push(this);queueMicrotask(()=>this.emit({kind:'ready',flowControl:flow}));}
 postMessage(value){if(value.kind!=='ack')this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>new Fake(),now:()=>time,setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
async function dispatch(){const task=tasks.find(task=>!task.done&&!task.signal.aborted);assert.ok(task);task.done=true;task.callback();for(let i=0;i<4;i++)await Promise.resolve();return task;}
try{
 const first=lane.start('train',source,d,{steps:1});await Promise.resolve();workers[0].emit({kind:'result',id:workers[0].requests[0].id,seq:1,result});
 await dispatch();assert.ok(yields.length);first.cancel();await assert.rejects(first.promise,/CANCELLED/);
 const observed=[],replacement=lane.start('train',source,d,{steps:1,onProgress:()=>observed.push('replacement')});await Promise.resolve();
 workers[1].emit({kind:'progress',id:workers[1].requests[0].id,seq:1,event:{updates:1,steps:1,transitions:4}});
 const next=tasks.find(task=>!task.done&&!task.signal.aborted);assert.ok(next);
 for(const resolve of yields.splice(0))resolve();for(let i=0;i<12;i++)await Promise.resolve();
 assert.equal(replacement.settled,false);assert.equal(next.signal.aborted,false,'old admission must not clear the new dispatcher');
 await dispatch();assert.deepEqual(observed,['replacement']);assert.equal(workers[1].stopped,undefined);replacement.cancel();await assert.rejects(replacement.promise,/CANCELLED/);
 const timed=lane.start('train',source,d,{steps:1});await Promise.resolve();const worker=workers[2];
 worker.emit({kind:'result',id:worker.requests[0].id,seq:1,result});await dispatch();assert.ok(yields.length);
 time=16000;for(const resolve of yields.splice(0))resolve();
 await assert.rejects(timed.promise,/GEOMETRIC_COMPUTE_WORKER_TIMEOUT/);assert.equal(timed.result,null);assert.equal(worker.stopped,true);assert.equal(timers.size,0);
}finally{
 lane.dispose();for(const resolve of yields.splice(0))resolve();
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""")

    def test_async_terminal_keeps_inherited_native_scheduler_signal_alive_until_settled(self):
        self.run_js(r"""
const source=await archivedModel(),d=dataset(),expected=await C.trainAsync(source,d,{steps:1,validationExecution:'sequential'}),
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),computeSchema='gg.cloud-geometric.compute.v1';let perf=0,worker,inheritedSignal,yields=0;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>perf+=.25}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{
 postTask(callback,options){return new Promise((resolve,reject)=>queueMicrotask(()=>{
  inheritedSignal=options.signal;try{callback();resolve();}catch(error){reject(error);}
 }));},
 yield(){
  yields++;const signal=inheritedSignal;
  if(signal?.aborted)return Promise.reject(Error('TEST_INHERITED_TASK_ABORTED'));
  return new Promise((resolve,reject)=>{
   const cancel=()=>reject(Error('TEST_INHERITED_TASK_ABORTED'));signal?.addEventListener('abort',cancel,{once:true});
   setTimeout(()=>{signal?.removeEventListener('abort',cancel);if(signal?.aborted)cancel();else resolve();},0);
  });
 }
}});
class Fake{constructor(){this.requests=[];queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake()});
try{
 const h=lane.start('train',source,d,{steps:1});await Promise.resolve();
 worker.emit({kind:'result',id:worker.requests[0].id,seq:1,result:expected});
 const result=await h.promise;assert.deepEqual(result.model,expected.model);assert.ok(yields>0,'must exercise inherited scheduler continuations');
 assert.equal(inheritedSignal.aborted,true,'the dispatch signal is released only after full admission settles');
}finally{
 lane.dispose();
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""")

    def test_fallback_admission_handoff_aborts_only_its_unused_scheduler_task(self):
        self.run_js(r"""
const source=await archivedModel(),d=dataset(),expected=await C.trainAsync(source,d,{steps:1,validationExecution:'sequential'}),
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),tasks=[],held=[],timers=new Map(),computeSchema='gg.cloud-geometric.compute.v1',residentSchema='gg.cloud-geometric.compute.resident.v1';
let perf=0,sequence=0,worker,child;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>perf+=.25}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{postTask(callback,options){assert.equal(callback.name,'run');tasks.push({callback,signal:options.signal});return new Promise(()=>{});},
 yield:()=>new Promise(resolve=>held.push(resolve))}});
class Fake{constructor(){this.requests=[];queueMicrotask(()=>this.emit({kind:'ready',resident:residentSchema}));}
 postMessage(value){
  if(value.kind==='decision')queueMicrotask(()=>this.emit({kind:'decision',id:value.id,accepted:value.accepted,ok:true,resident:value.resident}));
  else{this.requests.push(value);if(this.requests.length===1)queueMicrotask(()=>this.emit({kind:'result',id:value.id,seq:1,resident:value.resident,result:expected}));}
 }
 terminate(){this.stopped=true;}emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),resident:true,now:()=>0,setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
try{
 const first=lane.start('train',source,d,{steps:1,onCandidateReady:async(metadata,startNext)=>{child=await startNext(d,{steps:1});child?.promise.catch(()=>{});}});
 first.promise.catch(()=>{});for(let i=0;i<8;i++)await Promise.resolve();assert.equal(tasks.length,1);
 const [id,fallback]=[...timers.entries()].find(([,timer])=>timer.ms===8);assert.equal(fallback.fn.name,'run');timers.delete(id);fallback.fn();
 assert.equal(tasks[0].signal.aborted,true,'fallback must cancel the unused queued postTask immediately');
 for(let i=0;i<30&&!child;i++)await Promise.resolve();assert.ok(child);assert.equal(first.settled,false);assert.equal(child.started,true);
 tasks[0].callback();assert.equal(worker.requests.length,2,'a late obsolete scheduler callback must not replay admission or launch');
 first.cancel();await assert.rejects(first.promise,/CANCELLED/);await assert.rejects(child.promise,/CANCELLED/);assert.equal(lane.retainedInputArrayBytes,0);
}finally{
 lane.dispose();for(const resolve of held.splice(0))resolve();
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""")

    def test_worker_geometry_gate_skips_replacement_capture_without_starving_pending_geometry(self):
        self.run_js(r"""
const {readFileSync}=await import('node:fs'),source=readFileSync('./qml/components/engine/RelationCloudValidationWorker.js','utf8'),
 begin=source.indexOf('function computeDelivery('),end=source.indexOf('self.onmessage=',begin);
assert.ok(begin>=0&&end>begin);const sent=[],make=new Function('self','MAX_IN_FLIGHT','COMPUTE_SCHEMA',source.slice(begin,end)+';return computeDelivery;'),
 delivery=make({postMessage:value=>sent.push(value)},4,'gg.cloud-geometric.compute.v1')(1,true);
for(let i=0;i<4;i++)delivery.event({kind:'progress',event:{updates:i}});
assert.equal(sent.length,4);assert.equal(delivery.canPublishGeometry(),true,'one unsent geometry may be captured under full credits');
delivery.event({kind:'geometry',event:{frame:1}});
for(let i=0;i<100;i++)assert.equal(delivery.canPublishGeometry(),false,'blocked observer must not cause repeated capture/verification');
delivery.event({kind:'progress',event:{updates:64}});delivery.event({kind:'score',event:{examples:64}});
assert.equal(sent.length,4);delivery.ack({schema:'gg.cloud-geometric.compute.v1',kind:'ack',id:1,seq:1});
assert.equal(sent.length,5);assert.equal(sent[4].kind,'geometry','queued geometry must not be starved by newer scalar updates');
assert.equal(delivery.canPublishGeometry(),true);delivery.event({kind:'geometry',event:{frame:2}});assert.equal(delivery.canPublishGeometry(),false);
delivery.finish({kind:'result',result:{updates:64}});assert.equal(sent.length,6);assert.equal(sent.at(-1).kind,'result');assert.equal(delivery.canPublishGeometry(),false);
delivery.ack({schema:'gg.cloud-geometric.compute.v1',kind:'ack',id:1,seq:2});delivery.event({kind:'geometry',event:{frame:3}});assert.equal(sent.length,6);
""")

    def test_real_worker_matches_serial_all_coordinates_v2_v3_and_checkpoint_continuation(self):
        self.run_js(r"""
globalThis.Worker=BrowserWorker;
try{
 const base=model(),d=dataset(),original=plain(base),beforeScores=[],afterScores=[];
 const serial=await C.trainAsync(base,d,{steps:64,yieldEvery:4,validationExecution:'sequential'}),
  parallelJob=C.trainAsync(base,d,{steps:64,yieldEvery:4,validationExecution:'parallel',
   onScoreProgress:e=>(e.phase==='before'?beforeScores:afterScores).push(e.examples)});
 // Another owner leaving its idle view must not terminate this active job.
 assert.equal(C.releaseValidationWorker({idleOnly:true}),false);
 const parallel=await parallelJob;
 assert.equal(parallel.validationExecution,'parallel');assert.equal(parallel.metricsComplete,true);assert.equal(parallel.workCountersComplete,true);
 assert.equal(parallel.updates,64);assert.equal(parallel.executedTransitions,640);assert.equal(parallel.evaluationTransitions,384);
 assert.deepEqual(parallel.model,serial.model);assert.deepEqual(parallel.history,serial.history);assert.deepEqual(parallel.before,serial.before);assert.deepEqual(parallel.after,serial.after);
 assert.deepEqual(beforeScores,Array.from({length:64},(_,i)=>i+1));assert.deepEqual(afterScores,Array.from({length:64},(_,i)=>i+1));
 assert.equal(plain(base),original);assert.equal(started,1,'warm after shard should reuse worker');
 const loaded=(await unpackModel((await packModel(parallel.model)).bytes)).model,
  resumed=await C.trainAsync(loaded,d,{steps:3,validationExecution:'parallel'}),
  expected=await C.trainAsync(serial.model,d,{steps:3,validationExecution:'sequential'});
 assert.deepEqual(resumed.model,expected.model);assert.deepEqual(resumed.history,expected.history);
 // Uneven shards expose accidental averaging/reordering of Float64 partial sums.
 const odd={...d,validation:{count:65,context:4,contexts:new Uint16Array(65*4),targets:new Uint16Array(65)}};
 odd.validation.contexts.set(d.validation.contexts);odd.validation.contexts.set(d.validation.contexts.subarray(0,4),256);
 odd.validation.targets.set(d.validation.targets);odd.validation.targets[64]=d.validation.targets[0];
 let machine=C.attachProgram(base,Uint32Array.of(0x00100093,0x00100073),{ramBytes:256});machine=C.stepProcessor(machine).model;
 const cpu=C.inspectProcessor(machine),a=await C.trainAsync(machine,odd,{steps:8,validationExecution:'sequential'}),
  b=await C.trainAsync(machine,odd,{steps:8,validationExecution:'parallel'});
 assert.deepEqual(b.model,a.model);assert.deepEqual(b.history,a.history);assert.deepEqual(C.inspectProcessor(b.model),cpu);
 assert.equal(b.executedTransitions,422);assert.equal(b.evaluationTransitions,390);
}finally{await closed();delete globalThis.Worker;}
""")

    def test_noncloneable_snapshot_preserves_the_idle_worker_shutdown_timer(self):
        self.run_js(r"""
const timers=new Map();let sequence=0,worker;
class Fake {
 constructor(){this.stopped=false;queueMicrotask(()=>this.onmessage?.({data:{schema,kind:'ready'}}));}
 postMessage(request){queueMicrotask(()=>this.onmessage?.({data:{schema,kind:'result',id:request.id,
  result:{status:'PASS',metricsComplete:true,examples:1,totalExamples:1,transitions:3,cpuMs:1,loss:0,accuracy:1}}}));}
 terminate(){this.stopped=true;}
}
const lane=createValidationLane({workerFactory:()=>worker=new Fake(),
 setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
try{
 const first=lane.start({coordinates:Float32Array.of(7)},{count:1});await first.promise;
 assert.equal(lane.ready,true);assert.equal(timers.size,1);const [idleId,idle]=[...timers.entries()][0];
 assert.throws(()=>lane.start({notCloneable:()=>{}},{count:1}),/SNAPSHOT_INVALID/);
 assert.equal(timers.size,1);assert.equal(timers.get(idleId),idle,'snapshot failure removed the only shutdown timer');
 timers.delete(idleId);idle.fn();assert.equal(worker.stopped,true);assert.equal(lane.ready,false);
}finally{lane.dispose();assert.equal(timers.size,0);}
""")

    def test_score_terms_are_exact_original_order_and_snapshot_mutations_cannot_change_worker_scores(self):
        self.run_js(r"""
globalThis.Worker=BrowserWorker;const lane=createValidationLane();
try{
 const m=model(),d=dataset(),expected=await C.evaluateAsync(m,d.validation,{scoreTerms:true});
 let total=0,right=0;for(let i=0;i<d.validation.count;i++){
  const observed=C.forward(m,d.validation.contexts.subarray(i*4,i*4+4)),
   term=-Math.log(Math.max(1/1024,observed.probabilities[d.validation.targets[i]]));
  assert.equal(expected.lossTerms[i],term);assert.equal(expected.correctTerms[i],Number(observed.answerIndex===d.validation.targets[i]));
  total+=term;right+=expected.correctTerms[i];
 }
 assert.equal(expected.loss,total/64);assert.equal(expected.accuracy,right/64);
 const snapshot=lane.start(m,d.validation,{scoreTerms:true});m.scene.geometry.localPositions.fill(0);d.validation.contexts.fill(63);d.validation.targets.fill(63);
 const result=await snapshot.promise;assert.deepEqual(result.lossTerms,expected.lossTerms);assert.deepEqual(result.correctTerms,expected.correctTerms);
 assert.equal(result.loss,expected.loss);assert.equal(result.accuracy,expected.accuracy);
}finally{lane.dispose();await closed();delete globalThis.Worker;}
""")

    def test_missing_or_unavailable_workers_fall_back_while_core_errors_and_partial_scores_do_not_commit(self):
        self.run_js(r"""
const base=model(),d=dataset(),original=plain(base),expected=await C.trainAsync(base,d,{steps:4,validationExecution:'sequential'});
delete globalThis.Worker;
const missing=await C.trainAsync(base,d,{steps:4,validationExecution:'parallel'});assert.deepEqual(missing.model,expected.model);assert.equal(missing.validationExecution,'sequential');
try{
 globalThis.Worker=class{constructor(){throw Error('unsupported constructor');}};
 const fallback=await C.trainAsync(base,d,{steps:4,validationExecution:'auto'});
 assert.equal(fallback.validationExecution,'sequential-fallback');assert.equal(fallback.executedTransitions,400);assert.equal(fallback.evaluationTransitions,384);
 assert.deepEqual(fallback.model,expected.model);assert.deepEqual(fallback.history,expected.history);C.releaseValidationWorker();
 globalThis.Worker=BrowserWorker;
 let cancel=false;await assert.rejects(C.trainAsync(base,d,{steps:100,validationExecution:'parallel',shouldCancel:()=>cancel,
  onProgress:()=>{cancel=true;}}),/CANCELLED/);assert.equal(plain(base),original);
 const budget=await C.trainAsync(base,d,{steps:1000,validationExecution:'parallel',budgetMs:20});
 assert.equal(budget.status,'BUDGET');assert.equal(budget.metricsComplete,false);assert.equal(budget.after,null);
 assert.equal(C.inspect(budget.model).steps,budget.updates);assert.equal(plain(base),original);C.releaseValidationWorker();
 globalThis.Worker=class{
  constructor(){queueMicrotask(()=>this.onmessage?.({data:{schema,kind:'ready'}}));}
  postMessage(data){queueMicrotask(()=>this.onmessage?.({data:{schema,kind:'error',id:data.id,error:'GEOMETRIC_DATASET_INVALID',name:'RangeError'}}));}
  terminate(){}
 };
 await assert.rejects(C.trainAsync(base,d,{steps:1,validationExecution:'auto'}),e=>e instanceof RangeError&&e.message==='GEOMETRIC_DATASET_INVALID');
 assert.equal(plain(base),original);
}finally{await closed();delete globalThis.Worker;}
""")


    def test_compute_transport_owns_snapshots_and_streams_only_the_matching_candidate(self):
        self.run_js(r"""
const computeSchema='gg.cloud-geometric.compute.v1',workers=[],timers=new Map();let sequence=0;
class Fake {
 constructor(){workers.push(this);this.requests=[];this.stopped=false;queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:structuredClone({schema:computeSchema,...value})});}
}
const lane=createComputeLane({workerFactory:()=>new Fake(),setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
try{
 const m=model(),d=dataset(),original=C.cloneModel(m),data=structuredClone(d),seen=[];
 const expected=await C.trainAsync(original,data,{steps:2,validationExecution:'sequential'}),
  first=lane.start('train',m,d,{steps:2,onProgress:e=>seen.push(e.updates),onGeometryPhase:e=>{
   const observation=G.observeGeometry(e.scene.geometry,e.scene.time);
   assert.deepEqual(e.admittedObservation,observation,'parent world observation must match the admitted fresh coordinates');
   assert.notEqual(e.admittedObservation.positions.buffer,e.scene.geometry.localPositions.buffer);
   e.admittedObservation.positions.fill(NaN);e.admittedObservation.references.fill(NaN);
   e.admittedObservation.pose.centers.fill(NaN);e.admittedObservation.pose.frames.fill(NaN);
   e.scene.geometry.localPositions.fill(NaN);
  }});
 assert.equal(first.started,false);assert.ok(first.inputArrayBytes>50000);assert.equal(lane.start('train',m,d,{steps:1}),null);
 m.scene.geometry.localPositions.fill(99);d.train.contexts.fill(63);await Promise.resolve();
 const w=workers[0],request=w.requests[0];assert.equal(first.started,true);assert.equal(request.kind,'train');
 assert.deepEqual(request.model,original);assert.deepEqual(request.dataset.train.contexts,data.train.contexts);
 assert.deepEqual(request.dataset.train.targets,data.train.targets);assert.equal(request.options.validationExecution,'sequential');
 w.emit({kind:'progress',id:request.id,seq:1,event:{updates:1,steps:1,transitions:4}});
 w.emit({kind:'geometry',id:request.id,seq:2,event:{verified:true,scoring:false,scoringLabel:null,time:expected.model.scene.time,
  phase:'SGD',hidden:original.hidden,updates:2,transitions:8,scene:expected.model.scene}});
 assert.deepEqual(seen,[1]);assert.equal(plain(request.model),plain(original),'callback arrays must not alias the request');
 w.emit({kind:'result',id:request.id,seq:3,result:expected});const result=await first.promise;
 assert.deepEqual(result.model,expected.model);assert.equal(first.settled,true);assert.equal(lane.busy,false);assert.equal(timers.size,1);
 const second=lane.start('train',original,data,{steps:2});const currentId=w.requests.at(-1).id;
 w.emit({kind:'progress',id:request.id,seq:100,event:{updates:999}});assert.equal(second.settled,false,'stale job must be ignored');
 const oldHandler=w.onmessage;second.cancel();await assert.rejects(second.promise,/GEOMETRIC_CANCELLED/);assert.equal(w.stopped,true);
 const third=lane.start('train',original,data,{steps:2});await Promise.resolve();
 oldHandler({data:{schema:computeSchema,kind:'result',id:currentId,seq:1,result:expected}});assert.equal(third.settled,false,'stale worker epoch must be ignored');
 const next=workers[1];next.emit({kind:'error',id:next.requests[0].id,seq:1,error:'GEOMETRIC_DATASET_INVALID',name:'RangeError'});
 await assert.rejects(third.promise,e=>e instanceof RangeError&&e.message==='GEOMETRIC_DATASET_INVALID'&&!e.computeTransport);
}finally{lane.dispose();assert.equal(timers.size,0);}
""")

    def test_generic_tensor_preview_admits_fresh_primary_words_without_reobserving_private_tensor(self):
        self.run_js(r"""
const source=(await C.enableCausalLanguageAsync(C.attachFactorizedTensor(await archivedModel(),{rows:8192,columns:8192,rank:2}),
 {width:8,layers:1,heads:2,ffn:10,context:32,factorRank:2,seed:42})).model,
 original=C.cloneModel(source),{module:client,audit}=await auditedPrimaryPreviewClient(),
 current={source,kind:'train',vocab:source.vocab.join('\0')},
 preview={...source,scene:structuredClone(source.scene)},reference=C.describe(preview,{includeObservation:true}),
 admitted=client.testBoundCandidate(preview,current,source.hidden,{includeObservation:true});
assert.equal(admitted.model,preview,'preview must keep the actual full candidate, not the temporary descriptor');
assert.deepEqual(audit.calls.at(-1),{preview:true,tensor:false,language:false,files:false,binding:false});
for(const key of ['steps','transitions','seed','rng','requiredWords','requiredPoints','parameterCount','observation'])
 assert.deepEqual(admitted.observed[key],reference[key],key+' must remain a fresh exact primary observation');
assert.notEqual(admitted.observed.observation.positions.buffer,preview.scene.geometry.localPositions.buffer);
admitted.observed.observation.positions.fill(NaN);assert.deepEqual(source,original,'observations must never alias the private source');
// Even byte-identical public tensor copies retain full validation. Only the
// already admitted private tensor reference qualifies for a preview omission.
const copied={...source,tensor:structuredClone(source.tensor)};
client.testBoundCandidate(copied,current,source.hidden,{includeObservation:true});
assert.equal(audit.calls.at(-1).tensor,true);assert.equal(audit.calls.at(-1).language,true);
const terminal=client.testBoundCandidate(preview,current,source.hidden);
assert.ok(terminal.observed.tensor);assert.ok(terminal.observed.language);assert.ok(terminal.observed.files);
assert.deepEqual(audit.calls.at(-1),{preview:false,tensor:true,language:true,files:true,binding:false});
// Mapped primary parameters live in tensor geometry and must always retain
// the complete tensor path, including during scene previews.
const bound=C.enableFactorLearning(model()),boundCurrent={source:bound,kind:'train',vocab:bound.vocab.join('\0')},
 boundPreview={...bound,scene:structuredClone(bound.scene)},expected=C.describe(boundPreview,{includeObservation:true}),
 observed=client.testBoundCandidate(boundPreview,boundCurrent,bound.hidden,{includeObservation:true}).observed;
assert.equal(audit.calls.at(-1).tensor,true);assert.equal(audit.calls.at(-1).binding,true);
assert.deepEqual(observed,expected);assert.deepEqual(source,original);
""",timeout=60)

    def test_generic_tensor_preview_keeps_all_source_pose_counter_and_generation_guards(self):
        self.run_js(r"""
const source=(await C.enableCausalLanguageAsync(C.attachFactorizedTensor(model(),{rows:8192,columns:8192,rank:2}),
 {width:8,layers:1,heads:2,ffn:10,context:32,factorRank:2,seed:42})).model,
 original=C.cloneModel(source),{module:client,audit}=await auditedPrimaryPreviewClient(),
 current={source,kind:'train',vocab:source.vocab.join('\0')};
for(const [damage,error] of [
 [candidate=>{candidate.tensor.memory.pages[0].cells[0]^=1;},/GEOMETRIC_COMPUTE_TENSOR_CHANGED/],
 [candidate=>{candidate.language.steps++;},/GEOMETRIC_COMPUTE_LANGUAGE_CHANGED/],
 [candidate=>{candidate.scene.time+=.01;},/GEOMETRIC_COMPUTE_SCENE_BINDING_INVALID/],
 [candidate=>{candidate.scene.geometry.centers[0]+=.001;},/GEOMETRIC_COMPUTE_SCENE_BINDING_INVALID/],
 [candidate=>{candidate.scene.geometry.localPositions[0]=NaN;},/GEOMETRY_POINT_POSITION_INVALID/]]){
 const candidate=structuredClone(source),before=audit.calls.length;damage(candidate);
 assert.throws(()=>client.testBoundCandidate(candidate,current,source.hidden,{includeObservation:true}),error);
 assert.equal(audit.calls.length,before,'binding failure must precede any observation or callback');
}
const V=await import('./qml/components/engine/RelationCloudVolumeGeometry.js'),invalidPrimary={...source,scene:structuredClone(source.scene)},
 g=invalidPrimary.scene.geometry,read=V.read(G.observeGeometry(g,source.scene.time),{wordCount:C.requiredWords(source.hidden,source.vocab.length,source.machine,source.context)});
read.words[C.inspect(source).layout.segments.stage.offset]=5;
g.localPositions=V.projectLocal(read.words,read.layout,g.localPositions,{preserveUnchanged:true});
assert.throws(()=>client.testBoundCandidate(invalidPrimary,current,source.hidden,{includeObservation:true}),/GEOMETRIC_STAGE_INVALID/,
 'the exact private tensor witness never bypasses fresh primary word/control admission');
const computeSchema='gg.cloud-geometric.compute.v1',d=dataset(),workers=[];let callbacks=0;
class Fake{constructor(){this.requests=[];workers.push(this);queueMicrotask(()=>this.emit({kind:'ready'}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=client.createComputeLane({workerFactory:()=>new Fake()}),event=()=>({phase:'INPUT',hidden:source.hidden,scoring:true,scoringLabel:'before',
 updates:0,transitions:0,time:source.scene.time,scene:structuredClone(source.scene),verified:true});
try{
 for(const [damage,error] of [
  [value=>{value.updates=1;value.transitions=4;},/GEOMETRIC_COMPUTE_GEOMETRY_COUNTERS_INVALID/],
  [value=>{value.tensor=source.tensor;},/GEOMETRIC_COMPUTE_GEOMETRY_INVALID/],
  [value=>{value.language=source.language;},/GEOMETRIC_COMPUTE_GEOMETRY_INVALID/],
  [value=>{value.scene.geometry.frames[0]+=.001;},/GEOMETRIC_COMPUTE_SCENE_BINDING_INVALID/]]){
  const task=lane.start('train',source,d,{steps:1,onGeometryPhase:()=>{callbacks++;}});await Promise.resolve();
  const worker=workers.at(-1),value=event();damage(value);worker.emit({kind:'geometry',id:worker.requests[0].id,seq:1,event:value});
  await assert.rejects(task.promise,error);assert.equal(worker.stopped,true);assert.equal(callbacks,0);
 }
 const first=lane.start('train',source,d,{steps:1,onGeometryPhase:()=>{callbacks++;}});await Promise.resolve();
 const staleWorker=workers.at(-1),oldHandler=staleWorker.onmessage,oldId=staleWorker.requests[0].id;
 first.cancel();await assert.rejects(first.promise,/GEOMETRIC_CANCELLED/);
 const second=lane.start('train',source,d,{steps:1,onGeometryPhase:()=>{callbacks++;}});await Promise.resolve();
 oldHandler({data:{schema:computeSchema,kind:'geometry',id:oldId,seq:1,event:event()}});
 assert.equal(second.settled,false);assert.equal(callbacks,0,'a stale worker epoch cannot publish an admitted preview');
 second.cancel();await assert.rejects(second.promise,/GEOMETRIC_CANCELLED/);
 assert.deepEqual(source,original);
}finally{lane.dispose();}
""",timeout=60)

    def test_compute_transport_protocol_callback_failures_and_deadlines_never_silently_retry_work(self):
        self.run_js(r"""
const computeSchema='gg.cloud-geometric.compute.v1',timers=new Map();let sequence=0,worker;
class Fake {
 constructor(){this.requests=[];this.stopped=false;}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}
}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)}),m=model(),d=dataset();
try{
 let h=lane.start('train',m,d,{steps:1});const [bootId,boot]=[...timers.entries()].find(([,t])=>t.ms===4000);timers.delete(bootId);boot.fn();
 await assert.rejects(h.promise,e=>e.computeTransport&&e.computeBeforeWork&&!h.started&&e.code==='GEOMETRIC_COMPUTE_WORKER_UNAVAILABLE');
 h=lane.start('train',m,d,{steps:1});worker.emit({kind:'ready'});const id=worker.requests[0].id;
 worker.emit({kind:'progress',id,seq:1,event:{updates:1,steps:1,transitions:4}});
 worker.emit({kind:'progress',id,seq:1,event:{updates:1,steps:1,transitions:4}});
 await assert.rejects(h.promise,e=>e.computeTransport&&!e.computeBeforeWork&&h.started&&/SEQUENCE_INVALID/.test(e.message));
 const callbackError=Error('CALLBACK_FAILED');h=lane.start('train',m,d,{steps:1,onProgress:()=>{throw callbackError;}});worker.emit({kind:'ready'});
 worker.emit({kind:'progress',id:worker.requests[0].id,seq:1,event:{updates:1,steps:1,transitions:4}});
 await assert.rejects(h.promise,e=>e===callbackError);assert.equal(worker.stopped,true);
 h=lane.start('train',m,d,{steps:1});worker.emit({kind:'ready'});const timeout=[...timers.values()].find(t=>t.ms>14000&&t.ms<=15000);assert.ok(timeout);timeout.fn();
 await assert.rejects(h.promise,e=>e.computeTransport&&!e.computeBeforeWork&&h.started&&/WORKER_TIMEOUT/.test(e.message));
 h=lane.start('train',m,d,{steps:1});worker.onmessage({data:{schema:'wrong',kind:'ready'}});
 await assert.rejects(h.promise,e=>e.computeTransport&&!e.computeBeforeWork&&!h.started&&/PROTOCOL_INVALID/.test(e.message));
}finally{lane.dispose();assert.equal(timers.size,0);}
const unsupported=createComputeLane({workerFactory:()=>{throw Error('not supported');}});
try{const h=unsupported.start('train',m,d,{steps:1});await assert.rejects(h.promise,e=>e.computeBeforeWork&&!h.started);}finally{unsupported.dispose();}
""")

    def test_compute_transport_bound_checks_preserve_idle_cleanup_and_original_buffers(self):
        self.run_js(r"""
const computeSchema='gg.cloud-geometric.compute.v1',timers=new Map();let sequence=0,worker;
const m=model(),d=dataset(),result=await C.trainAsync(m,d,{steps:1,validationExecution:'sequential'});
class Fake {constructor(){this.stopped=false;queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
 postMessage(request){queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'result',id:request.id,seq:1,result}}));}
 terminate(){this.stopped=true;}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
try{
 await lane.start('train',m,d,{steps:1}).promise;assert.equal(timers.size,1);const [idleId,idle]=[...timers.entries()][0];
 const original=plain(m);for(const opts of [{steps:65},{steps:0},{geometryHz:121},{budgetMs:15001},{onProgress:3}])
  assert.throws(()=>lane.start('train',m,d,opts),/GEOMETRIC_COMPUTE_/);
 assert.throws(()=>lane.start('train',{...m,extra:new Uint8Array(1)},d,{steps:1}),/GEOMETRIC_COMPUTE_/);
 const tooLarge={...m,scene:{...m.scene,geometry:{...m.scene.geometry,count:8193}}};assert.throws(()=>lane.start('train',tooLarge,d,{steps:1}),/GEOMETRIC_COMPUTE_/);
 const functionValue={...m,scene:{...m.scene,geometry:{...m.scene.geometry,localPositions:()=>{}}}};
 assert.throws(()=>lane.start('train',functionValue,d,{steps:1}),/GEOMETRIC_COMPUTE_/);
 const invalid=C.cloneModel(m);invalid.scene.geometry.localPositions[0]=NaN;
 assert.throws(()=>lane.start('train',invalid,d,{steps:1}),/GEOMETRIC_|GEOMETRY_|LANGUAGE_/);
 assert.equal(plain(m),original);assert.equal(timers.size,1);assert.equal(timers.get(idleId),idle);
 timers.delete(idleId);idle.fn();assert.equal(worker.stopped,true);assert.equal(lane.ready,false);
}finally{lane.dispose();assert.equal(timers.size,0);}
""")

    def test_real_compute_worker_matches_inline_training_growth_and_exact_checkpoint_continuation(self):
        self.run_js(r"""
globalThis.Worker=BrowserWorker;const lane=createComputeLane({cooperativePreparation:true});
try{
 const source=model(),d=dataset(),initial=plain(source),events={progress:0,score:0,geometry:0};
 const options={steps:4,yieldEvery:4,validationExecution:'sequential'},expected=await C.trainAsync(source,d,options),
  task=lane.start('train',source,d,{...options,onProgress:e=>{events.progress++;assert.ok(Number.isInteger(e.updates)&&e.updates>=1&&e.updates<=4);assert.equal(e.steps,e.updates);assert.equal(e.transitions,e.updates*4);},
   onScoreProgress:e=>{events.score++;assert.equal(e.totalExamples,64);assert.ok(Number.isInteger(e.examples)&&e.examples>=1&&e.examples<=64);assert.ok(['before','after'].includes(e.phase));},onGeometryPhase:e=>{events.geometry++;assert.equal(e.verified,true);C.validateModel({...source,scene:e.scene});}}),
  result=await task.promise;
 assert.equal(task.started,true);assert.deepEqual(result.model,expected.model);assert.deepEqual(result.history,expected.history);
 assert.equal(result.executedTransitions,expected.executedTransitions);assert.equal(result.updates,4);assert.equal(result.before.examples,64);assert.equal(result.after.examples,64);
 // Credited delivery may replace unsent absolute presentation updates. The
 // final model, numerical counters and scored examples remain exact above.
 assert.ok(events.progress<=4);assert.ok(events.score<=128);assert.ok(events.geometry>0);
 const loaded=(await unpackModel((await packModel(result.model)).bytes)).model,
  continued=await lane.start('train',loaded,d,{steps:2}).promise,direct=await C.trainAsync(expected.model,d,{steps:2,validationExecution:'sequential'});
 assert.deepEqual(continued.model,direct.model);assert.deepEqual(continued.history,direct.history);
 const growth=await lane.start('grow',source,d,{steps:2,add:1}).promise,
  reference=await C.growCandidateAsync(source,d,{steps:2,add:1,validationExecution:'sequential'});
 for(const field of ['model','history','accepted','matched','controlLoss','candidateLoss','updates','executedTransitions'])assert.deepEqual(growth[field],reference[field],field);
 assert.equal(plain(source),initial);assert.equal(started,1,'owned compute worker should be reused while warm');
}finally{lane.dispose();await closed();delete globalThis.Worker;}
""")


    def test_compute_transport_rejects_unbound_candidate_headers_counters_and_unadmitted_geometry(self):
        self.run_js(r"""
const computeSchema='gg.cloud-geometric.compute.v1',m=model(),d=dataset(),genuine=await C.trainAsync(m,d,{steps:1,validationExecution:'sequential'});
let worker,callbacks=0;
class Fake {constructor(){this.requests=[];this.stopped=false;queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake()});
async function malformed(mutate,kind='train',options={}){
 const handle=lane.start(kind,m,d,{steps:1,...options});await Promise.resolve();const result=structuredClone(genuine);mutate(result);
 worker.emit({kind:'result',id:worker.requests[0].id,seq:1,result});await assert.rejects(handle.promise);
 assert.equal(worker.stopped,true);assert.equal(handle.started,true);assert.notEqual(handle.error.computeBeforeWork,true);
}
try{
 await malformed(r=>{r.model.hidden++;});
 await malformed(r=>{r.model.schema='gg.cloud-geometric-computer.model.v1';delete r.model.axisBits;});
 await malformed(r=>{r.model.scene.geometry.centers[0]+=.001;});
 await malformed(r=>{r.updates=0;r.transitions=0;});
 await malformed(r=>{delete r.before.examples;});
 await malformed(r=>{r.matched=true;r.accepted=true;r.updates=2;r.transitions=8;r.samplingTransitions=0;r.evaluationTransitions=768;r.executedTransitions=776;},'grow',{add:1});
 for(const damage of [scene=>{scene.geometry.localPositions[0]=NaN;},scene=>{scene.geometry.pointSpin=scene.geometry.localPositions;},
  scene=>{scene.geometry.frames[0]+=.001;}]){
  const h=lane.start('train',m,d,{steps:1,onGeometryPhase:()=>{callbacks++;}});await Promise.resolve();
  const scene=structuredClone(m.scene);damage(scene);
  worker.emit({kind:'geometry',id:worker.requests[0].id,seq:1,event:{phase:'INPUT',hidden:m.hidden,scoring:true,scoringLabel:'before',updates:0,transitions:0,time:scene.time,scene,verified:true}});
  await assert.rejects(h.promise);assert.equal(callbacks,0,'malformed coordinates reached the view');
 }
 const injected=lane.start('train',m,d,{steps:1,onGeometryPhase:()=>{callbacks++;}});await Promise.resolve();
 worker.emit({kind:'geometry',id:worker.requests[0].id,seq:1,event:{phase:'INPUT',hidden:m.hidden,scoring:true,scoringLabel:'before',
  updates:0,transitions:0,time:m.scene.time,scene:structuredClone(m.scene),verified:true,
  admittedObservation:G.observeGeometry(m.scene.geometry,m.scene.time)}});
 await assert.rejects(injected.promise,/GEOMETRIC_COMPUTE_GEOMETRY_INVALID/);
 assert.equal(callbacks,0,'worker-supplied admission observations must never be accepted');
}finally{lane.dispose();}
""")


    def test_real_compute_credit_window_stays_bounded_at_65_neurons_with_stalled_dispatch(self):
        self.run_js(r"""
const computeSchema='gg.cloud-geometric.compute.v1',flow='gg.cloud-geometric.compute.credit.v1',
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 timers=new Map(),tasks=[],workers=[],ackProofs=[];let timerSequence=0,callbacks=[];
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{postTask(callback,options){
 if(options.priority==='background')return Promise.resolve().then(callback); // Inline reference learner, not the held display dispatcher.
 assert.equal(options.priority,'user-visible');tasks.push({callback,signal:options.signal,done:false});return new Promise(()=>{});
}}});
const pending=()=>tasks.filter(task=>!task.done&&!task.signal.aborted),turn=()=>new Promise(resolve=>setTimeout(resolve,0));
async function until(predicate){const deadline=performance.now()+15000;while(!predicate()&&performance.now()<deadline)await turn();assert.ok(predicate(),'Expected credited worker boundary');}
async function drainOne(){const task=pending()[0];assert.ok(task);task.done=true;task.callback();await turn();}
const lane=createComputeLane({workerFactory:()=>{
 const worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute'}),post=worker.postMessage.bind(worker);
 worker.postMessage=(data,...rest)=>{if(data.kind==='ack')ackProofs.push({id:data.id,seq:data.seq,callbacks:callbacks.length});post(data,...rest);};
 workers.push(worker);return worker;
},setTimer:(fn,ms)=>{const id=++timerSequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
try{
 const base=C.createModel(S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:448,layout:'central',distribution:'volume'}),{normalize:true}),.2),O.OMNI_VOCAB,{hidden:65,context:16,seed:42}),
  source=(await C.observeAsync(base,Uint16Array.of(2,3,4))).model,original=plain(source),
  d=O.prepareDataset(O.initSession(),{context:16,maxExamples:8}),
  options={steps:2,learningRate:.1,sampleRound:1,yieldEvery:1,geometryHz:120,budgetMs:15000,preserveWindow:true};
 for(const kind of ['train','grow']){
  callbacks=[];const opts={...options,...(kind==='grow'?{add:1}:{})},direct=await (kind==='train'?C.trainAsync:C.growCandidateAsync)(source,d,{...opts,validationExecution:'sequential'}),
   callback=(kind,event)=>{callbacks.push(kind);if(kind==='geometry'){
    assert.equal(event.verified,true);assert.equal(event.scene.geometry.count,4032);assert.ok(event.admittedObservation);
    assert.deepEqual(event.admittedObservation.positions,G.observeGeometry(event.scene.geometry,event.scene.time).positions);
   }},job=lane.start(kind,source,d,{...opts,onProgress:event=>callback('progress',event),onScoreProgress:event=>callback('score',event),onGeometryPhase:event=>callback('geometry',event)});
  await until(()=>workers.length>0&&workers.at(-1).traffic.some(event=>event.direction==='out'&&event.kind===kind));
  const worker=workers.at(-1),request=worker.traffic.filter(event=>event.direction==='out'&&event.kind===kind).at(-1),id=request.id,
   wire=()=>worker.traffic.filter(event=>event.direction==='in'&&event.id===id&&['progress','score','geometry'].includes(event.kind)),
   acks=()=>worker.traffic.filter(event=>event.direction==='out'&&event.id===id&&event.kind==='ack');
  assert.equal(request.flowControl,flow);assert.equal(worker.traffic.find(event=>event.kind==='ready').flowControl,flow);
  await until(()=>wire().length>=4||job.settled);await turn();
  // Numerical work must finish even while the parent withholds every credit.
  // Its mandatory terminal packet has one reserved slot beyond the window.
  await until(()=>worker.traffic.some(event=>event.direction==='in'&&event.id===id&&['result','error'].includes(event.kind)));
  assert.equal(job.settled,false);assert.equal(wire().length,4,'a stalled visible dispatcher grants only four unacknowledged packets');
  const held=worker.traffic.filter(event=>event.direction==='in'&&event.id===id);
  assert.equal(held.length,5,'four nonterminal packets plus the mandatory terminal');assert.equal(held.at(-1).kind,'result');
  assert.equal(acks().length,0);assert.equal(callbacks.length,0);assert.equal(pending().length,1);
  const deadline=performance.now()+15000;
  while(!job.settled&&performance.now()<deadline){assert.ok(pending().length<=1,'one dispatch owner');if(pending().length)await drainOne();else await turn();}
  assert.equal(job.settled,true);const result=await job.promise;
  assert.equal(result.status,'PASS');assert.equal(result.windowRestored,true);assert.ok(callbacks.includes('geometry'));
  for(const field of ['model','before','after','history','trainingFeedback','updates','transitions','executedTransitions','samplingTransitions','windowRestored'])assert.deepEqual(result[field],direct[field],field);
  if(kind==='grow'){assert.equal(result.matched,true);assert.equal(result.controlLoss,direct.controlLoss);assert.equal(result.candidateLoss,direct.candidateLoss);}
  assert.deepEqual(C.inspect(result.model).input,C.inspect(source).input);assert.equal(plain(source),original);
  const incoming=worker.traffic.filter(event=>event.direction==='in'&&event.id===id),outstanding=new Set();let maximum=0;
  assert.deepEqual(incoming.map(event=>event.seq),incoming.map((_,index)=>index+1));assert.equal(incoming.at(-1).kind,'result');
  for(const event of worker.traffic.filter(event=>event.id===id)){
   if(event.direction==='in'&&['progress','score','geometry'].includes(event.kind)){outstanding.add(event.seq);maximum=Math.max(maximum,outstanding.size);}
   if(event.direction==='out'&&event.kind==='ack'){assert.ok(outstanding.delete(event.seq),'only a received nonterminal packet may be acknowledged');}
  }
  assert.equal(maximum,4);assert.equal(outstanding.size,0);assert.equal(acks().length,incoming.length-1,'terminal result requires no ACK');
  assert.ok(ackProofs.filter(event=>event.id===id).every(event=>event.seq===event.callbacks),'each ACK follows its successful ordered callback');
 }
 callbacks=[];const worker=workers.at(-1),cancelled=lane.start('train',source,d,{...options,onProgress:()=>callbacks.push('late'),onScoreProgress:()=>callbacks.push('late'),onGeometryPhase:()=>callbacks.push('late')});
 await until(()=>worker.traffic.filter(event=>event.direction==='out'&&event.kind==='train').length===2);
 const id=worker.traffic.filter(event=>event.direction==='out'&&event.kind==='train').at(-1).id;
 await until(()=>worker.traffic.filter(event=>event.direction==='in'&&event.id===id).length>=4||cancelled.settled);
 assert.equal(cancelled.settled,false);const stale=pending()[0];assert.ok(stale);
 cancelled.cancel();await assert.rejects(cancelled.promise,/GEOMETRIC_CANCELLED/);assert.equal(stale.signal.aborted,true);
 stale.callback();await turn();assert.deepEqual(callbacks,[]);assert.equal(worker.traffic.filter(event=>event.direction==='out'&&event.id===id&&event.kind==='ack').length,0);
 assert.equal(timers.size,0);assert.equal(pending().length,0);
}finally{
 lane.dispose();await closed();
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
}
""",timeout=60)

    def test_dedicated_compute_worker_services_credits_during_one_numerical_job(self):
        self.run_js(r"""
const source=C.createModel(S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:448,layout:'central',distribution:'volume'}),{normalize:true}),.2),O.OMNI_VOCAB,{hidden:65,context:16,seed:42}),
 d=O.prepareDataset(O.initSession(),{context:16,maxExamples:64}),options={steps:64,learningRate:.1,sampleRound:1,yieldEvery:1,geometryHz:120,budgetMs:15000,preserveWindow:true,validationExecution:'auto'};
let worker,geometry=0,updates=0;const scores=[];
const lane=createComputeLane({workerFactory:()=>worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true})});
try{
 const result=await lane.start('train',source,d,{...options,onGeometryPhase:()=>geometry++,onProgress:event=>updates=event.updates,
  onScoreProgress:event=>scores.push({...event,updatesSeen:updates})}).promise;
 assert.equal(result.status,'PASS');assert.equal(result.updates,64);assert.equal(result.validationExecution,'parallel');
 assert.ok(scores.some(event=>event.phase==='before'&&event.concurrent===true&&event.updatesSeen>0&&event.updatesSeen<64),
  'real score-worker progress must overlap the still-running training operation');
 assert.equal(worker.nestedTraffic.filter(event=>event.kind==='start').length,1);assert.ok(worker.nestedTraffic.every(event=>event.depth===1));
 const wire=worker.traffic.filter(event=>event.direction==='in'&&event.kind!=='ready'),terminal=wire.findIndex(event=>event.kind==='result');
 assert.ok(terminal>4,'Dedicated-worker microtasks starved credit ACKs until the whole job ended');
 assert.ok(geometry>1,'Fresh verified phases must continue inside one job');
 assert.deepEqual(wire.map(event=>event.seq),wire.map((_,index)=>index+1));
 const direct=await C.trainAsync(source,d,{...options,validationExecution:'sequential'});
 for(const field of ['model','before','after','history','trainingFeedback','updates','transitions','executedTransitions','samplingTransitions','windowRestored'])assert.deepEqual(result[field],direct[field],field);
}finally{lane.dispose();await closed();}
""",timeout=60)

    def test_compute_credit_ack_requires_admission_successful_callback_and_active_dispatch(self):
        self.run_js(r"""
const computeSchema='gg.cloud-geometric.compute.v1',flow='gg.cloud-geometric.compute.credit.v1',m=model(),d=dataset(),
 result=await C.trainAsync(m,d,{steps:1,validationExecution:'sequential'}),
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 timers=new Map(),tasks=[],events=[];let sequence=0,worker;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{postTask(callback,options){const task={callback,signal:options.signal,done:false};tasks.push(task);return new Promise(()=>{});}}});
class Fake{
 constructor(){this.requests=[];this.acks=[];this.stopped=false;queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready',flowControl:flow}}));}
 postMessage(value){if(value.kind==='ack')this.acks.push(value);else this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}
}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)}),
 progress={updates:1,steps:1,transitions:4},geometry={phase:'SGD',hidden:m.hidden,scoring:false,scoringLabel:null,updates:1,transitions:4,time:m.scene.time,scene:result.model.scene,verified:true};
async function drain(){const task=tasks.find(task=>!task.done&&!task.signal.aborted);assert.ok(task);task.done=true;task.callback();await Promise.resolve();return task;}
try{
 let h=lane.start('train',m,d,{steps:1,onProgress:()=>{assert.equal(worker.acks.length,0);events.push('progress');},onGeometryPhase:event=>{assert.equal(worker.acks.length,1);assert.ok(event.admittedObservation);events.push('geometry');}});
 await Promise.resolve();let id=worker.requests[0].id;assert.equal(worker.requests[0].flowControl,flow);
 assert.equal(worker.requests[0].options.budgetMs,0);assert.deepEqual([...timers.values()].map(timer=>timer.ms),[16000],'negotiated delivery adds a separate1000ms admission margin');
 worker.emit({kind:'progress',id,seq:1,event:progress});worker.emit({kind:'geometry',id,seq:2,event:geometry});worker.emit({kind:'result',id,seq:3,result});
 assert.deepEqual(worker.acks,[]);assert.deepEqual(events,[]);assert.equal(tasks.length,1);
 await drain();assert.deepEqual(worker.acks,[{schema:computeSchema,kind:'ack',id,seq:1}]);
 await drain();assert.deepEqual(worker.acks,[{schema:computeSchema,kind:'ack',id,seq:1},{schema:computeSchema,kind:'ack',id,seq:2}]);
 await drain();assert.deepEqual((await h.promise).model,result.model);assert.equal(worker.acks.length,2,'no terminal ACK');assert.deepEqual(events,['progress','geometry']);
 const goodWorker=worker;h=lane.start('train',m,d,{steps:1,onGeometryPhase:()=>events.push('bad')});id=worker.requests.at(-1).id;
 const broken=structuredClone(geometry);broken.scene.geometry.localPositions[0]=NaN;
 worker.emit({kind:'geometry',id,seq:1,event:broken});worker.emit({kind:'result',id,seq:2,result});
 assert.equal(worker.acks.length,2);await drain();await assert.rejects(h.promise);assert.equal(goodWorker.acks.length,2);
 assert.equal(h.result,null);assert.equal(goodWorker.stopped,true);assert.deepEqual(events,['progress','geometry']);
 h=lane.start('train',m,d,{steps:1,onProgress:()=>{throw Error('TEST_CALLBACK_REJECTED');}});await Promise.resolve();id=worker.requests[0].id;
 worker.emit({kind:'progress',id,seq:1,event:progress});await drain();await assert.rejects(h.promise,/TEST_CALLBACK_REJECTED/);assert.deepEqual(worker.acks,[]);
 h=lane.start('train',m,d,{steps:1,onProgress:()=>events.push('late')});await Promise.resolve();id=worker.requests[0].id;
 worker.emit({kind:'progress',id,seq:1,event:progress});const stale=tasks.at(-1),cancelledWorker=worker;
 h.cancel();await assert.rejects(h.promise,/GEOMETRIC_CANCELLED/);assert.equal(stale.signal.aborted,true);stale.callback();
 assert.deepEqual(cancelledWorker.acks,[]);assert.equal(h.result,null);assert.deepEqual(events,['progress','geometry']);assert.equal(timers.size,0);
 h=lane.start('train',m,d,{steps:1,budgetMs:7});await Promise.resolve();assert.equal(worker.requests[0].options.budgetMs,7,'delivery allowance must not expand the numerical budget');
 const [timeoutId,timeout]=[...timers.entries()].find(([,timer])=>timer.ms===1007);timers.delete(timeoutId);timeout.fn();
 await assert.rejects(h.promise,/GEOMETRIC_COMPUTE_WORKER_TIMEOUT/);assert.equal(worker.stopped,true);assert.equal(h.result,null);assert.deepEqual(worker.acks,[]);assert.equal(timers.size,0);
}finally{
 lane.dispose();
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
}
""")

    def test_compute_scalar_dispatch_drains_in_order_with_four_ms_slices_and_geometry_terminal_boundaries(self):
        self.run_js(r"""
const computeSchema='gg.cloud-geometric.compute.v1',flow='gg.cloud-geometric.compute.credit.v1',m=model(),d=dataset(),
 result=await C.trainAsync(m,d,{steps:1,validationExecution:'sequential'}),
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 oldPerformance=Object.getOwnPropertyDescriptor(globalThis,'performance'),tasks=[],timers=new Map(),events=[];let wall=0,sequence=0,worker;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>wall}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{postTask(callback,options){
 tasks.push({callback,signal:options.signal,done:false});return new Promise(()=>{});
}}});
class Fake{
 constructor(){this.requests=[];this.acks=[];queueMicrotask(()=>this.emit({kind:'ready',flowControl:flow}));}
 postMessage(value){if(value.kind==='ack')this.acks.push({...value,callbacks:events.length});else this.requests.push(value);}
 terminate(){this.stopped=true;}emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}
}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),now:()=>0,
 setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)}),
 pending=()=>tasks.filter(task=>!task.done&&!task.signal.aborted),
 geometry={phase:'SGD',hidden:m.hidden,scoring:false,scoringLabel:null,updates:1,transitions:4,time:m.scene.time,scene:result.model.scene,verified:true};
async function drain(){const task=pending()[0];assert.ok(task);task.done=true;task.callback();for(let n=0;n<6;n++)await Promise.resolve();return task;}
function score(id,seq,examples,phase='before'){worker.emit({kind:'score',id,seq,event:{phase,examples,totalExamples:d.validation.count}});}
try{
 let h=lane.start('train',m,d,{steps:1,onProgress:()=>{events.push('progress');wall+=.5;},
  onScoreProgress:event=>{events.push(event.phase+event.examples);wall+=.5;},onGeometryPhase:event=>{assert.ok(event.admittedObservation);events.push('geometry');}});
 await Promise.resolve();let id=worker.requests[0].id;
 score(id,1,1);score(id,2,2);worker.emit({kind:'progress',id,seq:3,event:{updates:1,steps:1,transitions:4}});
 worker.emit({kind:'geometry',id,seq:4,event:geometry});score(id,5,1,'after');worker.emit({kind:'result',id,seq:6,result});
 assert.equal(pending().length,1);await drain();
 assert.deepEqual(events,['before1','before2','progress']);assert.deepEqual(worker.acks.map(a=>[a.seq,a.callbacks]),[[1,1],[2,2],[3,3]]);
 assert.equal(pending().length,1);assert.equal(h.settled,false);
 await drain();assert.deepEqual(events,['before1','before2','progress','geometry']);assert.equal(worker.acks.at(-1).seq,4);
 assert.equal(h.settled,false,'geometry must leave terminal admission a separate task');
 await drain();assert.equal(events.at(-1),'after1');assert.equal(worker.acks.at(-1).seq,5);assert.equal(h.settled,false);
 await drain();assert.deepEqual((await h.promise).model,result.model);assert.equal(worker.acks.length,5,'terminal has no credit ACK');
 events.length=0;wall=0;
 h=lane.start('train',m,d,{steps:1,onScoreProgress:event=>{events.push(event.examples);wall+=2;}});id=worker.requests.at(-1).id;
 for(let n=1;n<=4;n++)score(id,n,n);
 await drain();assert.deepEqual(events,[1,2]);assert.equal(pending().length,1,'four milliseconds must end the scalar slice');
 await drain();assert.deepEqual(events,[1,2,3,4]);assert.deepEqual(worker.acks.slice(-4).map(a=>a.seq),[1,2,3,4]);
 h.cancel();await assert.rejects(h.promise,/CANCELLED/);
 events.length=0;
 h=lane.start('train',m,d,{steps:1,onScoreProgress:()=>{events.push('cancel');h.cancel();}});await Promise.resolve();id=worker.requests[0].id;
 score(id,1,1);score(id,2,2);worker.emit({kind:'geometry',id,seq:3,event:geometry});const stale=pending()[0];
 await drain();await assert.rejects(h.promise,/CANCELLED/);assert.deepEqual(events,['cancel']);assert.deepEqual(worker.acks,[]);
 assert.equal(pending().length,0);assert.equal(timers.size,0);stale.callback();assert.deepEqual(events,['cancel']);
 events.length=0;h=lane.start('train',m,d,{steps:1,onScoreProgress:event=>events.push(event.examples)});await Promise.resolve();id=worker.requests[0].id;
 score(id,1,1);score(id,2,2);const scheduled=pending()[0],[timerId,fallback]=[...timers.entries()].find(([,timer])=>timer.ms===8);
 timers.delete(timerId);fallback.fn();assert.deepEqual(events,[1,2]);assert.equal(scheduled.signal.aborted,true);
 scheduled.callback();assert.deepEqual(events,[1,2],'stalled native task must not replay a fallback scalar batch');
 h.cancel();await assert.rejects(h.promise,/CANCELLED/);
}finally{
 lane.dispose();assert.equal(timers.size,0);
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
 if(oldPerformance)Object.defineProperty(globalThis,'performance',oldPerformance);else delete globalThis.performance;
}
""")

    def test_compute_background_dispatch_orders_admission_and_cancels_stalled_or_invalid_packets(self):
        self.run_js(r"""
const computeSchema='gg.cloud-geometric.compute.v1',m=model(),d=dataset(),result=await C.trainAsync(m,d,{steps:1,validationExecution:'sequential'}),
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 timers=new Map(),tasks=[],events=[];let sequence=0,worker;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{postTask(callback,options){
 assert.equal(options.priority,'user-visible');const task={callback,options,aborted:false,done:false};tasks.push(task);
 return new Promise((resolve,reject)=>{task.resolve=resolve;options.signal.addEventListener('abort',()=>{task.aborted=true;reject(Error('TEST_ABORTED'));});});
}}});
class Fake {constructor(){this.requests=[];this.stopped=false;queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
const progress={updates:1,steps:1,transitions:4},geometry={phase:'SGD',hidden:m.hidden,scoring:false,scoringLabel:null,updates:1,transitions:4,time:m.scene.time,scene:result.model.scene,verified:true};
async function drain(){const task=tasks.find(t=>!t.done&&!t.aborted);assert.ok(task);task.done=true;task.callback();task.resolve();await Promise.resolve();return task;}
try{
 let h=lane.start('train',m,d,{steps:1,onProgress:()=>events.push('progress'),onGeometryPhase:()=>events.push('geometry')});await Promise.resolve();
 let id=worker.requests[0].id;worker.emit({kind:'progress',id,seq:1,event:progress});worker.emit({kind:'geometry',id,seq:2,event:geometry});worker.emit({kind:'result',id,seq:3,result});
 assert.equal(tasks.length,1,'only one dispatcher task may be outstanding');assert.deepEqual(events,[]);assert.equal(h.settled,false);
 await drain();assert.deepEqual(events,['progress']);assert.equal(h.settled,false);
 await drain();assert.deepEqual(events,['progress','geometry']);assert.equal(h.settled,false);
 await drain();assert.deepEqual((await h.promise).model,result.model);assert.equal(timers.size,1,'only idle cleanup may remain');
 h=lane.start('train',m,d,{steps:1,onProgress:()=>events.push('late')});id=worker.requests.at(-1).id;
 worker.emit({kind:'progress',id,seq:1,event:progress});const stale=tasks.at(-1);h.cancel();
 await assert.rejects(h.promise,/GEOMETRIC_CANCELLED/);assert.equal(stale.aborted,true);stale.callback();assert.deepEqual(events,['progress','geometry']);
 h=lane.start('train',m,d,{steps:1,onGeometryPhase:()=>events.push('bad')});await Promise.resolve();id=worker.requests[0].id;
 const broken=structuredClone(geometry);broken.scene.geometry.localPositions[0]=NaN;
 worker.emit({kind:'geometry',id,seq:1,event:broken});worker.emit({kind:'result',id,seq:2,result});
 await drain();await assert.rejects(h.promise);assert.equal(worker.stopped,true);assert.deepEqual(events,['progress','geometry']);
 h=lane.start('train',m,d,{steps:1,onProgress:()=>events.push('fallback')});await Promise.resolve();id=worker.requests[0].id;
 worker.emit({kind:'progress',id,seq:1,event:progress});const stalled=tasks.at(-1),[timerId,timer]=[...timers.entries()].find(([,v])=>v.ms===8);
 timers.delete(timerId);timer.fn();await Promise.resolve();assert.equal(stalled.aborted,true);assert.equal(events.at(-1),'fallback');
 stalled.callback();assert.equal(events.filter(v=>v==='fallback').length,1,'stalled scheduled task replayed its fallback packet');
 h.cancel();await assert.rejects(h.promise,/GEOMETRIC_CANCELLED/);
}finally{
 lane.dispose();assert.equal(timers.size,0);
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
}
""")

    def test_compute_background_dispatch_bounds_queue_bytes_and_message_count_without_adoption(self):
        self.run_js(r"""
const computeSchema='gg.cloud-geometric.compute.v1',m=model(),d=dataset(),
 oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document'),oldScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),
 timers=new Map(),tasks=[];let sequence=0,worker,callbacks=0;
Object.defineProperty(globalThis,'document',{configurable:true,value:{hidden:false}});
Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{postTask(callback,options){tasks.push({callback,signal:options.signal});return new Promise(()=>{});}}});
class Fake {constructor(){this.requests=[];this.stopped=false;queueMicrotask(()=>this.onmessage?.({data:{schema:computeSchema,kind:'ready'}}));}
 postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
 emit(value){this.onmessage?.({data:{schema:computeSchema,...value}});}}
const lane=createComputeLane({workerFactory:()=>worker=new Fake(),setTimer:(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},clearTimer:id=>timers.delete(id)});
try{
 let h=lane.start('train',m,d,{steps:1,onProgress:()=>callbacks++});await Promise.resolve();let id=worker.requests[0].id;
 for(let seq=1;seq<=2049&&!h.settled;seq++)worker.emit({kind:'progress',id,seq,event:{updates:1,steps:1,transitions:4}});
 await assert.rejects(h.promise,/GEOMETRIC_COMPUTE_QUEUE_OVERFLOW/);assert.equal(callbacks,0);assert.equal(worker.stopped,true);
 assert.equal(tasks[0].signal.aborted,true);tasks[0].callback();assert.equal(callbacks,0);assert.equal(timers.size,0);
 h=lane.start('train',m,d,{steps:1,onProgress:()=>callbacks++});await Promise.resolve();id=worker.requests[0].id;
 worker.emit({kind:'progress',id,seq:1,event:{updates:1,steps:1,transitions:4,padding:new Uint8Array(16*1024*1024)}});
 await assert.rejects(h.promise,/GEOMETRIC_COMPUTE_QUEUE_OVERFLOW/);assert.equal(callbacks,0);assert.equal(worker.stopped,true);assert.equal(timers.size,0);
}finally{
 lane.dispose();
 if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else delete globalThis.document;
 if(oldScheduler)Object.defineProperty(globalThis,'scheduler',oldScheduler);else delete globalThis.scheduler;
}
""")
