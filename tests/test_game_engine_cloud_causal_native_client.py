"""Optional native executor keeps the existing causal source/result authority.

Transport replies use real Core updates and the actual compact wire format.
Installed Node and existing bounded RAM/worker fixtures own all test resources.
One Windows-only class compiles the existing C fixture in ArtifactBudget scratch;
no app state, user checkpoint or timing claim is involved.
"""
import os
import unittest

from tests import test_game_engine_cloud_validation as fixture
from tests import test_game_engine_cloud_causal_native as native_fixture


SETUP = r"""
import {createCausalComputeLane} from './qml/components/engine/RelationCloudValidationClient.js';
import * as Q from './qml/components/engine/RelationCloudTrainingPolicy.js';
import {createNativeCausalWorker,supportsNativeCausalRequest,nativeBatchCapacity,encodeCausalWire,encodeCausalWireAsync,decodeCausalWire,CAUSAL_NATIVE_SCHEMA,CAUSAL_NATIVE_DELTA_SCHEMA}
 from './qml/components/engine/RelationCloudNativeClient.js';
const causalSchema='gg.cloud-geometric.causal.compute.v1',residentSchema='gg.cloud-geometric.compute.resident.v1',
 rows=[{group:'language',input:'a',target:'bc'},{group:'arithmetic',input:'1',target:'2'}],
 config={width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2},
 data=()=>({examples:structuredClone(rows),validationExamples:structuredClone(rows)}),
 options={learningRate:.1,budgetMs:15000,gradientStrategy:'domain-minnorm'},
 stripTime=result=>{const {cpuMs,workerResources,...rest}=result;return rest;},
 bytes=value=>{const seen=new Set(),buffers=new Set(),visit=next=>{if(!next||typeof next!=='object'||seen.has(next))return;seen.add(next);
  if(ArrayBuffer.isView(next)){buffers.add(next.buffer);return;}for(const child of Object.values(next))visit(child);};visit(value);
  return [...buffers].reduce((sum,buffer)=>sum+buffer.byteLength,0);},
 pause=()=>new Promise(resolve=>setImmediate(resolve)),
 until=async predicate=>{for(let turn=0;turn<10000&&!predicate();turn++)await pause();assert.ok(predicate(),'Test event never arrived');};
async function source(){const base=C.createModel(S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:128,
 layout:'central',distribution:'volume'}),{normalize:true}),.2),['\ufffd','a','b'],{hidden:5,seed:42});
 return (await C.enableCausalLanguageAsync(base,{...config,seed:42})).model;}
function nativeFixture({capabilityError=null,seedError=null,runError=null,holdSeed=false,holdRun=false,corrupt=null,compactPreview=true,typedSeed=false,corruptSeed=null,scoreCapability=true,qualification=false,rejectedCandidate=false,deferredGuards=false}={}){
 const sessions=new Map(),history=[],seedFormats=[],cancelled=new Set(),waits={};let seeds=0,runs=0;
 const gate=async name=>{if(name==='seed'&&!holdSeed||name==='run'&&!holdRun)return;
  await new Promise(resolve=>{waits[name]=resolve;});};
 const envelope=result=>JSON.parse(JSON.stringify({status:'PASS',result}));
 const transport={cancel(lane){history.push({op:'cancel',lane});cancelled.add(lane);},
  async request(op,input){const p=JSON.parse(JSON.stringify(input));history.push({op,lane:p.lane});
   assert.match(p.lane,/^[A-Za-z0-9:_-]{1,96}$/);
   if(op==='capability')return capabilityError?{status:'UNAVAILABLE',error:capabilityError}:
    envelope({schema:CAUSAL_NATIVE_SCHEMA,kinds:['causal-train','causal-grow-train',...(scoreCapability?['causal-score']:[])],...(typedSeed?{seedFormat:'typed-model.v1'}:{}),
     ...(qualification?{qualification:Q.CAUSAL_QUALIFICATION_SCHEMA}:{}),...(rejectedCandidate?{rejectedCandidate:true}:{}),...(deferredGuards?{deferredGuards:true}:{})});
   if(op==='release'){const old=sessions.get(p.lane);if(old){sessions.delete(p.lane);C.releaseOwnedExecution(old.owner);}return envelope({released:true});}
   if(op==='seed'){
    seeds++;await gate('seed');if(cancelled.has(p.lane))return {status:'ERROR',error:'GEOMETRIC_CANCELLED'};
    if(seedError)return {status:'ERROR',error:seedError};
    assert.equal(Object.hasOwn(p,'model'),typedSeed);assert.equal(Object.hasOwn(p,'file'),!typedSeed);
    seedFormats.push(typedSeed?'typed-model.v1':'file');
    const seed=typedSeed?decodeCausalWire(p.model):(await unpackModel(p.file)).model;corruptSeed?.(seed);
    const admitted=C.cloneModel(seed),old=sessions.get(p.lane);if(old)C.releaseOwnedExecution(old.owner);
    const entry={model:admitted,owner:C.createOwnedCausalExecution(admitted),resident:{...p.resident},bytes:bytes(admitted)};sessions.set(p.lane,entry);
    return envelope({resident:entry.resident,sourceArrayBytes:entry.bytes,residentArrayBytes:C.ownedExecutionArrayBytes(entry.owner)});
   }
   assert.equal(op,'run');runs++;await gate('run');if(cancelled.has(p.lane))return {status:'ERROR',error:'GEOMETRIC_CANCELLED'};
   if(runError)return {status:'UNAVAILABLE',error:runError};
   const entry=sessions.get(p.lane);assert.ok(entry);assert.deepEqual(p.resident,entry.resident);
   const inputData=decodeCausalWire(p.data),events=[],metadata=await C.runOwnedExecutionAsync(entry.owner,p.kind,inputData,
    {...p.options,onGeometryPhase:event=>events.push(structuredClone(event))}),
    candidate=metadata.status==='PASS'&&p.kind!=='causal-score'?C.snapshotOwnedExecution(entry.owner,{candidate:true}):null;
   if(candidate)C.settleOwnedExecution(entry.owner,false);
   if(candidate&&inputData.qualification&&qualification){
    const plan=inputData.qualification,values=[];
    for(const row of inputData.validationExamples){const score=await C.scoreCausalKnowledgeAsync(candidate,[row]);values.push(score.loss,score.accuracy);}
    const q={schema:Q.CAUSAL_QUALIFICATION_SCHEMA,validationRows:Float64Array.from(values),anchor:null,discovery:null,retention:null,stoppedAt:null,
     ...(plan.deferGuards?{deferGuards:true}:{})};
    let stage;while(!plan.deferGuards&&['ANCHOR','DISCOVERY','RETENTION'].includes(stage=Q.causalQualificationStage(plan,metadata,q))){
     const name=stage.toLowerCase(),panel=name==='anchor'?plan.anchorIndices.map(index=>inputData.validationExamples[index]):plan[name+'Examples'];
     q[name]=name==='anchor'?Q.causalQualificationScore(panel,Float64Array.from(plan.anchorIndices.flatMap(index=>[values[index*2],values[index*2+1]])),metadata.validation.scope)
      :await C.scoreCausalKnowledgeAsync(candidate,panel);
    }
    q.stoppedAt=Q.causalQualificationStage(plan,metadata,q);if(plan.deferGuards&&q.stoppedAt==='ANCHOR')q.stoppedAt='DEFERRED';metadata.qualification=q;
   }
   const discarded=p.omitRejectedCandidate&&metadata.qualification&&!['QUALIFIED','DEFERRED'].includes(metadata.qualification.stoppedAt);
   if(discarded)metadata.candidateDiscarded=true;
   let delta=null;if(candidate&&!discarded){const original=new Map(entry.model.tensor.memory.pages.map(page=>[page.index,page.cells]));
    delta={schema:CAUSAL_NATIVE_DELTA_SCHEMA,language:structuredClone(candidate.language),pages:candidate.tensor.memory.pages
     .filter(page=>!original.has(page.index)||page.cells.some((value,i)=>value!==original.get(page.index)[i]))
     .map(page=>({index:page.index,cells:page.cells.slice()}))};}
   const preview=events.filter(event=>event.registerSample.storedPoints>0).at(-1)??events.at(-1),resources={sourceArrayBytes:entry.bytes,residentArrayBytes:C.ownedExecutionArrayBytes(entry.owner),
    registerBytes:preview?.registerBytes??0,registerCacheBytes:preview?.registerCacheBytes??0};
   if(preview&&compactPreview)delete preview.scene;
   const response={resident:{...entry.resident},result:metadata,delta,previews:preview?[preview]:[],resources};
   corrupt?.(response,entry);return envelope(encodeCausalWire(response));
  }};
 return {transport,history,sessions,waits,seedFormats,get seeds(){return seeds;},get runs(){return runs;},
  release(name){const resolve=waits[name];assert.ok(resolve);delete waits[name];resolve();},
  close(){for(const old of sessions.values())C.releaseOwnedExecution(old.owner);sessions.clear();}};
}
"""


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudCausalNativeClientTests(unittest.TestCase):
    def run_js(self, source, timeout=50):
        return fixture.RelationCloudValidationTests.run_js(self, SETUP + '\n{\n' + source + '\n}\n', timeout=timeout)

    def test_rejected_candidate_body_is_omitted_only_after_bound_rejection_with_real_geometry(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),groups=['language','arithmetic','logic','geometry','science','state'],
 examples=groups.map(group=>({group,input:'ab',target:'a'})),validationExamples=groups.map(group=>({group,input:'b',target:'a'})),
 baseline=loss=>({loss,accuracy:0,examples:6,groups:Object.fromEntries(groups.map(group=>[group,{loss,accuracy:0,examples:1}]))}),
 plan={schema:Q.CAUSAL_QUALIFICATION_SCHEMA,before:baseline(0),beforeAnchor:baseline(999),
  anchors:Object.fromEntries(groups.map(group=>[group,999])),anchorIndices:groups.map((_,index)=>index),discoveryExamples:[],beforeDiscovery:null,retentionExamples:[]},
 input=()=>({examples,validationExamples,qualification:structuredClone(plan)}),opts={...options,learningRate:1},events=[],
 f=nativeFixture({typedSeed:true,qualification:true,rejectedCandidate:true}),lane=createCausalComputeLane({resident:true,nativeTransport:f.transport});
try{
 const job=lane.start('causal-train',model,input(),{...opts,onGeometryPhase:event=>events.push(event)}),result=await job.promise;
 assert.equal(result.candidateDiscarded,true);assert.equal(result.model,null);assert.equal(result.qualification.stoppedAt,'WIDE_REJECTED');
 assert.equal(job.workerResources.candidateArrayBytes,0);assert.equal(job.admittedDescriptionFor(model),null);
 assert.equal(events.length,1);assert.equal(events[0].verified,true);assert.equal(events[0].aiSteps,model.language.steps+1);
 assert.deepEqual(events[0].scene,initial.scene);assert.deepEqual(model,initial);
 plan.before=baseline(999);const next=lane.start('causal-train',model,input(),opts),qualified=await next.promise;
 assert.equal(qualified.qualification.stoppedAt,'QUALIFIED');assert.ok(qualified.model);assert.ok(next.admittedDescriptionFor(qualified.model));
 assert.equal(next.sourceReused,true);assert.equal(f.seeds,1);
}finally{lane.dispose();f.close();}
plan.before=baseline(0);
for(const corrupt of [response=>response.result.candidateDiscarded=false,
 response=>response.result.qualification.stoppedAt='QUALIFIED',response=>response.delta={schema:CAUSAL_NATIVE_DELTA_SCHEMA,language:{},pages:[]}]){
 const fake=nativeFixture({typedSeed:true,qualification:true,rejectedCandidate:true,corrupt}),tested=createCausalComputeLane({resident:true,nativeTransport:fake.transport});
 try{await assert.rejects(tested.start('causal-train',model,input(),opts).promise,/QUALIFICATION|PROTOCOL/);}
 finally{tested.dispose();fake.close();}
}
// Native eligibility survives a before-work fallback; its browser result
// still cannot claim the native-only omission contract.
const fallback=nativeFixture({capabilityError:'CAUSAL_NATIVE_UNAVAILABLE'}),workers=[],browser=createCausalComputeLane({resident:true,nativeTransport:fallback.transport,
 workerFactory:(url,opts)=>{
  const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});let callback=null;
  Object.defineProperty(worker,'onmessage',{configurable:true,get:()=>callback,set:handler=>{callback=envelope=>{
   const packet=envelope.data;if(packet.kind==='result'&&packet.result.status==='PASS'){
    const result=packet.result,values=Float64Array.from(validationExamples.flatMap(row=>[result.validation.groups[row.group].loss,result.validation.groups[row.group].accuracy]));
    result.model=null;result.candidateDiscarded=true;result.workerResources.candidateArrayBytes=0;
    result.qualification={schema:Q.CAUSAL_QUALIFICATION_SCHEMA,validationRows:values,anchor:null,discovery:null,retention:null,stoppedAt:'WIDE_REJECTED'};
   }handler?.(envelope);
  };}});workers.push(worker);return worker;
 }});
try{await assert.rejects(browser.start('causal-train',model,input(),opts).promise,/QUALIFICATION/);assert.equal(workers.length,1);}
finally{browser.dispose();fallback.close();await closed();}
""",timeout=40)

    def test_deferred_growth_requires_full_proof_or_a_bound_wide_rejection(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),groups=['language','arithmetic','logic','geometry','science','state'],
 examples=groups.map(group=>({group,input:'ab',target:'a'})),validationExamples=groups.map(group=>({group,input:'b',target:'a'})),
 baseline=loss=>({loss,accuracy:0,examples:6,groups:Object.fromEntries(groups.map(group=>[group,{loss,accuracy:0,examples:1}]))}),
 plan={schema:Q.CAUSAL_QUALIFICATION_SCHEMA,deferGuards:true,before:baseline(999),beforeAnchor:baseline(999),
  anchors:Object.fromEntries(groups.map(group=>[group,999])),anchorIndices:groups.map((_,index)=>index),
  discoveryExamples:validationExamples,beforeDiscovery:baseline(999),retentionExamples:validationExamples},
 input=()=>({examples,validationExamples,qualification:structuredClone(plan)}),
 opts={...options,learningRate:1,growth:{kind:'ffn',add:1,seed:1234}},
 config={typedSeed:true,qualification:true,rejectedCandidate:true,deferredGuards:true};
for(const rejected of [false,true]){
 plan.before=baseline(rejected?0:999);const f=nativeFixture(config),events=[],lane=createCausalComputeLane({resident:true,nativeTransport:f.transport});
 try{
  const job=lane.start('causal-grow-train',model,input(),{...opts,onGeometryPhase:event=>events.push(event)}),actual=await job.promise;
  assert.equal(actual.qualification.stoppedAt,rejected?'WIDE_REJECTED':'DEFERRED');assert.equal(actual.qualification.deferGuards,true);
  assert.equal(actual.qualification.anchor,null);assert.equal(actual.qualification.discovery,null);assert.equal(actual.qualification.retention,null);
  assert.equal(f.runs,1);assert.equal(events.length,1);assert.deepEqual(model,initial);
  if(rejected){assert.equal(actual.model,null);assert.equal(actual.candidateDiscarded,true);assert.equal(job.admittedDescriptionFor(model),null);
   assert.ok(actual.growth.afterParameters>actual.growth.beforeParameters);
  }else{assert.ok(actual.model);assert.equal(Object.hasOwn(actual,'candidateDiscarded'),false);assert.ok(job.admittedDescriptionFor(actual.model));}
 }finally{lane.dispose();f.close();}
}
plan.before=baseline(999);
for(const corrupt of [response=>{response.result.candidateDiscarded=true;response.delta=null;},
 response=>response.result.qualification.anchor={status:'BUDGET',loss:null,groups:null},
 response=>response.result.qualification.stoppedAt='WIDE_REJECTED']){
 const f=nativeFixture({...config,corrupt}),lane=createCausalComputeLane({resident:true,nativeTransport:f.transport});
 try{await assert.rejects(lane.start('causal-grow-train',model,input(),opts).promise,/QUALIFICATION|PROTOCOL/);}
 finally{lane.dispose();f.close();}
}
plan.before=baseline(0);const bad=nativeFixture({...config,corrupt:response=>response.result.growth.afterParameters++}),badLane=createCausalComputeLane({resident:true,nativeTransport:bad.transport});
try{await assert.rejects(badLane.start('causal-grow-train',model,input(),opts).promise,/GROWTH_RESULT_INVALID/);}
finally{badLane.dispose();bad.close();}
const old=nativeFixture({...config,deferredGuards:false}),legacy=createCausalComputeLane({resident:true,nativeTransport:old.transport});
try{const job=legacy.start('causal-grow-train',model,input(),opts),actual=await job.promise;
 assert.equal(Object.hasOwn(actual,'qualification'),false);assert.ok(actual.model);assert.ok(job.admittedDescriptionFor(actual.model));
}finally{legacy.dispose();old.close();}
""",timeout=50)

    def test_negotiated_qualification_receipts_are_bound_reduced_and_never_omitted(self):
        self.run_js(r"""
const model=await source(),groups=['language','arithmetic','logic','geometry','science','state'],
 examples=groups.map(group=>({group,input:'ab',target:'a'})),validationExamples=groups.flatMap(group=>[{group,input:'b',target:'a'},{group,input:'b',target:'a'}]),
 baseline=rows=>({loss:999,accuracy:0,examples:rows.length,groups:Object.fromEntries(groups.map(group=>[group,{loss:999,accuracy:0,examples:rows.filter(row=>row.group===group).length}]))}),
 plan={schema:Q.CAUSAL_QUALIFICATION_SCHEMA,before:baseline(validationExamples),beforeAnchor:baseline(validationExamples),
  anchors:Object.fromEntries(groups.map(group=>[group,999])),anchorIndices:validationExamples.map((_,index)=>index),
  discoveryExamples:[],beforeDiscovery:null,retentionExamples:[]},
 input=()=>({examples:structuredClone(examples),validationExamples:structuredClone(validationExamples),qualification:structuredClone(plan)}),
 opts={...options,learningRate:1},f=nativeFixture({typedSeed:true,qualification:true}),lane=createCausalComputeLane({resident:true,nativeTransport:f.transport});
try{
 const job=lane.start('causal-train',model,input(),opts),actual=await job.promise;
 assert.equal(actual.qualification.stoppedAt,'QUALIFIED');assert.ok(job.admittedDescriptionFor(actual.model));
 assert.equal(f.seeds,1);assert.equal(f.runs,1);assert.deepEqual(actual.qualification.anchor.groups,actual.validation.groups);
}finally{lane.dispose();f.close();}
for(const corrupt of [
 response=>delete response.result.qualification,
 response=>response.result.qualification.validationRows[0]++,
 response=>response.result.qualification.stoppedAt='ANCHOR_REJECTED',
 response=>response.result.qualification.anchor.groups.language.loss++,
 response=>response.result.qualification.retention=structuredClone(response.result.qualification.anchor),
 response=>response.result.qualification.extra=true,
 response=>response.result.qualification.anchor.model=structuredClone(model),
]){
 const fake=nativeFixture({typedSeed:true,qualification:true,corrupt}),tested=createCausalComputeLane({resident:true,nativeTransport:fake.transport});
 try{const job=tested.start('causal-train',model,input(),opts);await assert.rejects(job.promise,/QUALIFICATION|PROTOCOL|SCORE_INVALID/);
  assert.equal(job.admittedDescriptionFor(model),null);
 }finally{tested.dispose();fake.close();}
}
const old=nativeFixture({typedSeed:true}),legacy=createCausalComputeLane({resident:true,nativeTransport:old.transport});
try{const result=await legacy.start('causal-train',model,input(),opts).promise;
 assert.equal(Object.hasOwn(result,'qualification'),false,'Legacy capability selects ordinary execution before work');
}finally{legacy.dispose();old.close();}
""",timeout=60)

    def test_native_forward_only_score_reuses_the_source_and_multi_step_training_binds_the_frozen_count(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),f=nativeFixture({typedSeed:true}),
 lane=createCausalComputeLane({resident:true,nativeTransport:f.transport}),scoreOptions={budgetMs:15000},
 expectedScore=await C.scoreCausalKnowledgeAsync(initial,rows);
try{
 const first=lane.start('causal-score',model,{examples:rows},scoreOptions),score=await first.promise;
 assert.equal(first.executionBackend,'native');assert.equal(Object.hasOwn(score,'model'),false);
 assert.deepEqual(stripTime(score),stripTime(expectedScore));assert.equal(first.admittedDescriptionFor(initial),null);
 const opts={...options,trialSteps:4,gradientMask:'norm'},expected=await C.trainCausalKnowledgeAsync(initial,rows,
  {...opts,validationExamples:rows}),job=lane.start('causal-train',model,data(),opts);
 opts.trialSteps=1;const actual=await job.promise;
 assert.equal(actual.updates,4);assert.deepEqual(actual.model,expected.model);
 assert.deepEqual(actual.before,expected.before);assert.deepEqual(actual.after,expected.after);
 assert.deepEqual(actual.validation,expected.validation);assert.equal(job.sourceReused,true);
 const last=lane.start('causal-score',initial,{examples:rows},scoreOptions),again=await last.promise;
 assert.deepEqual(stripTime(again),stripTime(expectedScore));assert.equal(last.sourceReused,true);
 assert.equal(f.seeds,1);assert.equal(f.runs,3);assert.deepEqual([...f.sessions.values()][0].model,initial);
 assert.deepEqual(model,initial);
}finally{lane.dispose();f.close();}
""")

    def test_multi_step_worker_parent_rejects_counter_forgery_and_native_score_never_carries_a_delta(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model);
for(const corrupt of [
 response=>{response.result.updates=1;},
 response=>{response.delta.language.steps-=1;},
 response=>{response.result.status='BUDGET';response.result.updates=1;response.delta=null;}
]){
 const f=nativeFixture({corrupt}),lane=createCausalComputeLane({resident:true,nativeTransport:f.transport});
 try{const job=lane.start('causal-train',model,data(),{...options,trialSteps:2});
  await assert.rejects(job.promise,/CAUSAL_RESULT_INVALID|CAUSAL_WORK_CHANGED/);assert.equal(job.started,true);
 }finally{lane.dispose();f.close();}
}
for(const corrupt of [
 response=>{response.delta={schema:CAUSAL_NATIVE_DELTA_SCHEMA,language:structuredClone(model.language),pages:[]};},
 response=>{response.result.model=null;},
 response=>{response.result.groups.language.examples++;},
 response=>{response.result.loss=-1;}
]){
 const f=nativeFixture({corrupt}),lane=createCausalComputeLane({resident:true,nativeTransport:f.transport});
 try{const job=lane.start('causal-score',model,{examples:rows},{budgetMs:15000});
  await assert.rejects(job.promise,/CAUSAL_|GEOMETRIC_/);assert.equal(job.started,true);
 }finally{lane.dispose();f.close();}
}
assert.deepEqual(model,initial);
""")

    def test_trial_bounds_and_legacy_native_capability_use_existing_browser_fallback_before_dispatch(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),f=nativeFixture(),lane=createCausalComputeLane({resident:true,nativeTransport:f.transport});
try{
 for(const trialSteps of [0,5,1.5,null,NaN,'2',undefined])
  assert.throws(()=>lane.start('causal-train',model,data(),{...options,trialSteps}),/CAUSAL_OPTIONS_INVALID/);
 for(const kind of ['causal-score','causal-gradient','causal-generate','causal-apply'])
  assert.throws(()=>lane.start(kind,model,data(),{...options,trialSteps:2}),/CAUSAL_OPTIONS_INVALID/);
 assert.equal(f.history.length,0);
}finally{lane.dispose();f.close();}
const old=nativeFixture({scoreCapability:false}),workers=[],browserLane=createCausalComputeLane({resident:true,
 nativeTransport:old.transport,workerFactory:(url,opts)=>{
  const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});workers.push(worker);return worker;
 }});
try{
 const expected=await C.trainCausalKnowledgeAsync(initial,rows,{...options,trialSteps:2,validationExamples:rows}),
  job=browserLane.start('causal-train',model,data(),{...options,trialSteps:2}),actual=await job.promise;
 assert.equal(job.executionBackend,'worker');assert.deepEqual(actual.model,expected.model);assert.equal(actual.updates,2);
 assert.equal(old.seeds,0);assert.equal(old.runs,0);assert.equal(workers.length,1);assert.deepEqual(model,initial);
}finally{browserLane.dispose();old.close();await closed();}
""")

    def test_nonresident_browser_grows_once_and_performs_each_requested_private_update(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),workers=[],
 lane=createCausalComputeLane({workerFactory:(url,opts)=>{
  const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});workers.push(worker);return worker;
 }}),growth={kind:'ffn',add:1,seed:7,featureRow:0},
 opts={...options,gradientMask:'norm-growth',trialSteps:2,growth},
 grown=await C.growCausalLanguageAsync(initial,growth),expected=await C.trainCausalKnowledgeAsync(grown.model,rows,
  {...options,gradientMask:'norm-growth',trialSteps:2,growthBase:{ffn:model.language.ffn,layers:model.language.layers},validationExamples:rows});
try{
 const job=lane.start('causal-grow-train',model,data(),opts),actual=await job.promise;
 assert.equal(job.resident,false);assert.equal(job.executionBackend,'worker');assert.equal(actual.updates,2);
 assert.deepEqual(actual.model,expected.model);assert.deepEqual(actual.before,expected.before);
 assert.deepEqual(actual.after,expected.after);assert.deepEqual(actual.validation,expected.validation);
 assert.equal(actual.activatedGrowthOutputs,expected.activatedGrowthOutputs);assert.equal(workers.length,1);
 assert.ok(job.admittedDescriptionFor(actual.model));assert.deepEqual(model,initial);
}finally{lane.dispose();await closed();}
""")

    def test_wire_has_exact_owned_little_endian_float_bits_and_rejects_malformed_values(self):
        self.run_js(r"""
const arrays=[Int8Array.of(-128,0,127),Uint8Array.of(0,255),Int16Array.of(-32768,32767),Uint16Array.of(0,65535),
 Int32Array.of(-2147483648,2147483647),Uint32Array.of(0,0xffffffff),Float32Array.of(-0,0,2**-149,1/3),
 Float64Array.of(-0,0,Number.MIN_VALUE,Number.MAX_VALUE,1/3)],
 original={arrays,text:'å漢字',nested:[true,null,{count:3}]},encoded=encodeCausalWire(original),
 decoded=decodeCausalWire(JSON.parse(JSON.stringify(encoded)));
assert.deepEqual(decoded,original);
for(let i=0;i<arrays.length;i++){
 assert.deepEqual(new Uint8Array(decoded.arrays[i].buffer),new Uint8Array(arrays[i].buffer));
 assert.notEqual(decoded.arrays[i].buffer,arrays[i].buffer);
}
assert.deepEqual(encodeCausalWire(Uint16Array.of(0x1234)),{$typed:'Uint16Array',length:1,data:'NBI='});
const view=new Uint32Array(Uint32Array.of(7,8,9).buffer,4,1),copy=decodeCausalWire(encodeCausalWire(view));
assert.deepEqual(copy,Uint32Array.of(8));assert.equal(copy.buffer.byteLength,4);
let reads=0;const getter={get value(){reads++;return 1;}},typedGetter={length:1,data:'AA=='};
Object.defineProperty(typedGetter,'$typed',{enumerable:true,get(){reads++;return 'Uint8Array';}});
for(const bad of [getter,Infinity,Float64Array.of(NaN),new DataView(new ArrayBuffer(4)),new Date(),[,1]])
 assert.throws(()=>encodeCausalWire(bad),/NATIVE/);
for(const bad of [typedGetter,{$typed:'Uint16Array',length:2,data:'AAA='},{$typed:'Uint8Array',length:1,data:'AB=='},
 {$typed:'Uint8Array',length:1,data:'AA==',extra:0},{$typed:'BigInt64Array',length:0,data:''},
 {$typed:'Float64Array',length:1,data:Buffer.from(Float64Array.of(NaN).buffer).toString('base64')},
 {$typed:'Uint8Array',length:32*1024*1024+1,data:''}])assert.throws(()=>decodeCausalWire(bad),/NATIVE/);
assert.equal(reads,0,'Wire validation never invokes a supplied accessor');
const cyclic={};cyclic.self=cyclic;assert.throws(()=>encodeCausalWire(cyclic),/NATIVE/);
let deep={};for(let i=0;i<26;i++)deep={deep};assert.throws(()=>encodeCausalWire(deep),/WIRE_BUDGET/);
""")

    def test_browser_wire_decoder_is_canonical_owned_constant_stack_and_normalizes_decode_errors(self):
        self.run_js(r"""
const NativeBuffer=globalThis.Buffer,nativeAtob=globalThis.atob,nativeBtoa=globalThis.btoa,
 large=new Uint8Array(1024*1024);for(let i=0;i<large.length;i++)large[i]=(i*137+31)&255;
const input={pages:[Uint32Array.of(0,0xffffffff,0x80000000,0x1234abcd)],
 floats:Float64Array.of(-0,0,Number.MIN_VALUE,Number.MAX_VALUE,-1/3),large},
 encoded=JSON.parse(JSON.stringify(encodeCausalWire(input))),expected=decodeCausalWire(encoded);
try{
 globalThis.Buffer=undefined;const actual=decodeCausalWire(encoded);assert.deepEqual(actual,expected);
 assert.deepEqual(new Uint8Array(actual.floats.buffer),new Uint8Array(input.floats.buffer));
 assert.notEqual(actual.large.buffer,input.large.buffer);assert.equal(actual.large.byteOffset,0);
 assert.equal(actual.large.buffer.byteLength,large.length);
 for(const data of ['AB==','A A=','AA=A','====','AA==\n','AA-=', 'AA_=', 'AAA'])
  assert.throws(()=>decodeCausalWire({$typed:'Uint8Array',length:1,data}),
   error=>error.code==='GEOMETRIC_CAUSAL_NATIVE_PROTOCOL_INVALID');
 globalThis.atob=()=>{throw Error('Host decoder exception');};
 assert.throws(()=>decodeCausalWire({$typed:'Uint8Array',length:1,data:'AA=='}),
  error=>error.code==='GEOMETRIC_CAUSAL_NATIVE_PROTOCOL_INVALID');
 globalThis.atob=nativeAtob;globalThis.btoa=()=>{throw Error('Host encoder exception');};
 assert.throws(()=>decodeCausalWire({$typed:'Uint8Array',length:1,data:'AA=='}),
  error=>error.code==='GEOMETRIC_CAUSAL_NATIVE_PROTOCOL_INVALID');
}finally{globalThis.Buffer=NativeBuffer;globalThis.atob=nativeAtob;globalThis.btoa=nativeBtoa;}
""")

    def test_async_browser_wire_owns_before_callbacks_and_batches_canonical_typed_arrays(self):
        self.run_js(r"""
const NativeBuffer=globalThis.Buffer,NativeReader=globalThis.FileReader,nativeToBase64=Uint8Array.prototype.toBase64,
 prefix='data:application/octet-stream;base64,';let readers=0,mode='ok',aborts=0;
class BrowserReader {
 readAsDataURL(blob){readers++;if(mode==='throw')throw Error('Reader threw');
  blob.arrayBuffer().then(buffer=>{if(mode==='error'){this.onerror?.();return;}if(mode==='abort'){this.onabort?.();return;}
   this.onprogress?.();this.result=mode==='prefix'?'invalid':prefix+NativeBuffer.from(buffer).toString('base64')+(mode==='length'?'A':'');
   this.onload?.();});}
 abort(){aborts++;this.onabort?.();}
}
const large=Uint8Array.from({length:1024*1024+1},(_,i)=>(i*137+31)&255),
 arrays=[Uint8Array.of(),Uint8Array.of(1),Uint8Array.of(2,3),Uint8Array.of(4,5,6),
  Int8Array.of(-128,127),Int16Array.of(-32768,32767),Uint16Array.of(1,65535),
  Int32Array.of(-2147483648,2147483647),Uint32Array.of(0xffffffff,0x1234abcd),
  Float32Array.of(-0,2**-149,1/3),Float64Array.of(-0,Number.MIN_VALUE,Number.MAX_VALUE,-1/3),large],
 input={arrays,text:'å漢字',nested:[{answer:42},true,null]},expected=encodeCausalWire(input);
assert.deepEqual(await encodeCausalWireAsync(input),expected,'Native Node wire remains exact');
try{
 globalThis.Buffer=undefined;globalThis.FileReader=BrowserReader;Uint8Array.prototype.toBase64=undefined;
 const owned=structuredClone(input),pending=encodeCausalWireAsync(owned,{shouldCancel(){
  owned.text='mutated';owned.nested[0].answer=99;for(const array of owned.arrays)array.fill(0);return false;}});
 assert.deepEqual(await pending,expected);assert.equal(readers,1,'One reader for the entire typed source');
 assert.deepEqual(decodeCausalWire(expected),input);assert.deepEqual(await encodeCausalWireAsync({empty:Uint8Array.of()}),encodeCausalWire({empty:Uint8Array.of()}));
 let getterReads=0;const bad={get value(){getterReads++;return 1;}};
 await assert.rejects(encodeCausalWireAsync(bad),/NATIVE/);assert.equal(getterReads,0);
 for(const malformed of [NaN,Float64Array.of(Infinity),new Date(),[,0],{$typed:'bad'}])
  await assert.rejects(encodeCausalWireAsync(malformed),/NATIVE/);
 await assert.rejects(encodeCausalWireAsync(input,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
 let checks=0;await assert.rejects(encodeCausalWireAsync(input,{shouldCancel:()=>++checks>1}),/GEOMETRIC_CANCELLED/);
 assert.equal(aborts,1);
 for(const failure of ['error','abort','throw','prefix','length']){mode=failure;await assert.rejects(encodeCausalWireAsync(input));}
 mode='ok';Uint8Array.prototype.toBase64=function(){return NativeBuffer.from(this.buffer,this.byteOffset,this.byteLength).toString('base64');};
 assert.deepEqual(await encodeCausalWireAsync(input),expected,'Native Uint8Array branch remains exact');
}finally{globalThis.Buffer=NativeBuffer;globalThis.FileReader=NativeReader;
 if(nativeToBase64===undefined)delete Uint8Array.prototype.toBase64;else Uint8Array.prototype.toBase64=nativeToBase64;}
""")

    def test_real_native_delta_reuses_exact_source_and_preview_scene_without_adopting_trials(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),f=nativeFixture(),events=[],
 lane=createCausalComputeLane({resident:true,nativeTransport:f.transport}),
 expected=await C.trainCausalKnowledgeAsync(initial,rows,{...options,validationExamples:rows});
try{
 for(let attempt=0;attempt<2;attempt++){
  const job=lane.start('causal-train',model,data(),{...options,onGeometryPhase:event=>events.push(event)}),actual=await job.promise;
  assert.equal(job.started,true);assert.equal(job.executionBackend,'native');assert.equal(job.sourceReused,attempt>0);
  assert.deepEqual(stripTime(actual),stripTime(expected));assert.deepEqual(actual.model,expected.model);
  assert.deepEqual(job.admittedDescriptionFor(actual.model),C.describe(actual.model));assert.equal(job.admittedDescriptionFor(actual.model),null);
  assert.ok(job.workerResources.sourceArrayBytes>0);assert.ok(job.workerResources.residentArrayBytes>0);
  assert.ok(lane.retainedInputArrayBytes>=2*bytes(model));assert.deepEqual(model,initial);
  actual.model.scene.geometry.localPositions.fill(NaN);actual.model.tensor.memory.pages[0].cells.fill(0);
 }
 assert.equal(f.seeds,1);assert.equal(f.runs,2);assert.equal(f.sessions.size,1);
 // Tiny jobs may complete inside one preview slot, leaving a valid empty
 // boundary sample. The production guard still checks every supplied point.
 assert.equal(events.length,2);assert.ok(events.every(event=>event.verified&&event.registerSample.positions instanceof Float32Array));
 assert.deepEqual(events[0].scene,initial.scene);assert.notEqual(events[0].scene.geometry.localPositions.buffer,model.scene.geometry.localPositions.buffer);
 events[0].scene.geometry.localPositions.fill(NaN);assert.deepEqual(events[1].scene,initial.scene);
 const adopted=C.cloneModel(expected.model);adopted.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(group=>[group,10]));
 const third=lane.start('causal-train',adopted,data(),options);await third.promise;
 assert.equal(third.sourceReused,false);assert.equal(f.seeds,2,'A changed adopted head/anchor requires a fresh native source');
 assert.deepEqual(model,initial);
}finally{lane.dispose();f.close();}
assert.equal(lane.retainedInputArrayBytes,0);assert.equal(lane.workerResources,null);
assert.ok(f.history.some(event=>event.op==='cancel'));assert.ok(f.history.some(event=>event.op==='release'));
""")

    def test_typed_source_seed_is_negotiated_independently_admitted_and_reused_without_file_pack(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),f=nativeFixture({typedSeed:true,holdSeed:true}),
 lane=createCausalComputeLane({resident:true,nativeTransport:f.transport}),
 expected=await C.trainCausalKnowledgeAsync(initial,rows,{...options,validationExamples:rows});
try{
 const job=lane.start('causal-train',model,data(),options);await until(()=>!!f.waits.seed);
 model.scene.geometry.localPositions.fill(NaN);model.tensor.memory.pages[0].cells.fill(0);assert.equal(job.started,false);
 f.release('seed');const actual=await job.promise;assert.deepEqual(stripTime(actual),stripTime(expected));
 assert.deepEqual(f.seedFormats,['typed-model.v1']);assert.deepEqual([...f.sessions.values()][0].model,initial);
 const next=lane.start('causal-train',initial,data(),options);const repeated=await next.promise;
 assert.equal(next.sourceReused,true);assert.equal(f.seeds,1);assert.deepEqual(repeated.model,expected.model);
 assert.ok(next.admittedDescriptionFor(repeated.model));assert.ok(lane.retainedInputArrayBytes>=2*bytes(initial));
}finally{lane.dispose();f.close();}
assert.equal(lane.retainedInputArrayBytes,0);
""")

    def test_typed_source_seed_rejects_forged_coordinates_and_early_original_aliases_before_running(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),f=nativeFixture({typedSeed:true,corruptSeed:seed=>seed.scene.geometry.localPositions.fill(NaN)}),
 lane=createCausalComputeLane({resident:true,nativeTransport:f.transport});
try{const job=lane.start('causal-train',model,data(),options);await assert.rejects(job.promise,/NATIVE|GEOMETRIC/);
 assert.equal(job.started,false);assert.equal(f.runs,0);assert.equal(lane.retainedInputArrayBytes,0);assert.deepEqual(model,initial);
}finally{lane.dispose();f.close();}
const alias=C.cloneModel(initial);alias.scene.geometry.pointSpin=alias.scene.geometry.localPositions;
const untouched=nativeFixture({typedSeed:true}),aliasedLane=createCausalComputeLane({resident:true,nativeTransport:untouched.transport});
try{const job=aliasedLane.start('causal-train',alias,data(),options);await assert.rejects(job.promise,/ALIAS/);
 assert.equal(job.started,false);assert.equal(untouched.history.length,0);assert.equal(aliasedLane.retainedInputArrayBytes,0);
}finally{aliasedLane.dispose();untouched.close();}
""")

    def test_native_growth_reconstructs_new_pages_and_parent_binds_effective_output_receipt(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),growth={kind:'ffn',add:1,seed:7,featureRow:0},
 opts={...options,learningRate:1,gradientMask:'norm-growth',growth},f=nativeFixture(),
 lane=createCausalComputeLane({resident:true,nativeTransport:f.transport}),
 grown=await C.growCausalLanguageAsync(initial,growth),expected=await C.trainCausalKnowledgeAsync(grown.model,rows,
 {...options,learningRate:1,gradientMask:'norm-growth',growthBase:{ffn:model.language.ffn,layers:model.language.layers},validationExamples:rows});
try{const job=lane.start('causal-grow-train',model,data(),opts),actual=await job.promise;
 assert.deepEqual(actual.model,expected.model);assert.equal(actual.model.language.ffn,model.language.ffn+1);
 assert.ok(Number.isInteger(actual.activatedGrowthOutputs));assert.equal(await C.assertCausalWorkDeltaAsync(initial,actual.model,
  {growth,activatedGrowthOutputs:actual.activatedGrowthOutputs}),true);
 assert.deepEqual(actual.validation,expected.validation);assert.deepEqual(model,initial);
 assert.ok(job.admittedDescriptionFor(actual.model));
}finally{lane.dispose();f.close();}
""")

    def test_before_work_native_failures_use_real_browser_worker_but_started_run_never_replays(self):
        self.run_js(r"""
const model=await source(),expected=await C.trainCausalKnowledgeAsync(model,rows,{...options,validationExamples:rows});
for(const failure of [{capabilityError:'CAUSAL_NATIVE_UNAVAILABLE'},{seedError:'NATIVE_CAUSAL_SHAPE_UNSUPPORTED'},
 {seedError:'CAUSAL_NATIVE_SOURCE_CAPACITY'},{seedError:'CAUSAL_NATIVE_REQUEST_CAPACITY'}]){
 const f=nativeFixture(failure),workers=[],lane=createCausalComputeLane({resident:true,nativeTransport:f.transport,
  workerFactory:(url,opts)=>{const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});workers.push(worker);return worker;}});
 try{const job=lane.start('causal-train',model,data(),options),actual=await job.promise;
  assert.deepEqual(stripTime(actual),stripTime(expected));assert.equal(job.executionBackend,'worker');assert.equal(job.started,true);
  assert.equal(workers.length,1);assert.equal(f.runs,0);assert.ok(f.history.some(event=>event.op==='release'));
 }finally{lane.dispose();f.close();await closed();}
}
const f=nativeFixture({runError:'CAUSAL_NATIVE_UNAVAILABLE'});let fallbacks=0;
const lane=createCausalComputeLane({resident:true,nativeTransport:f.transport,workerFactory:()=>{fallbacks++;throw Error('REPLAY');}});
try{const job=lane.start('causal-train',model,data(),options);await assert.rejects(job.promise,/CAUSAL_NATIVE_UNAVAILABLE/);
 assert.equal(job.started,true);assert.notEqual(job.error.computeBeforeWork,true);assert.equal(fallbacks,0);assert.equal(f.runs,1);
}finally{lane.dispose();f.close();}
""")

    def test_unsupported_growth_routes_before_seed_and_never_reuses_a_native_reference_in_fresh_browser(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),f=nativeFixture(),workers=[],
 lane=createCausalComputeLane({resident:true,nativeTransport:f.transport,workerFactory:(url,opts)=>{
  const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});workers.push(worker);return worker;}}),
 growth={kind:'layer',add:5,seed:7};
assert.equal(supportsNativeCausalRequest('causal-train',model,options,data()),true);
assert.equal(supportsNativeCausalRequest('causal-grow-train',model,{growth},data()),false);
assert.equal(supportsNativeCausalRequest('causal-score',model,options,data()),true);
assert.equal(supportsNativeCausalRequest('causal-train',{...model,tensor:{...model.tensor,memory:{...model.tensor.memory,byteLength:4*1024*1024}}},options,data()),false);
assert.equal(supportsNativeCausalRequest('causal-train',{...model,language:{...model.language,offset:2000001}},options,data()),false);
assert.equal(supportsNativeCausalRequest('causal-train',{...model,language:{...model.language,context:33}},options,data()),false);
assert.equal(lane.backendFor('causal-train',model,options,data()),'native');
try{
 const first=lane.start('causal-train',model,data(),options);await first.promise;assert.equal(first.executionBackend,'native');
 const second=lane.start('causal-grow-train',model,data(),{...options,growth}),actual=await second.promise;
 assert.equal(second.executionBackend,'worker');assert.equal(second.sourceReused,false);assert.equal(workers.length,1);
 const sent=workers[0].traffic.find(packet=>packet.direction==='out'&&packet.kind==='causal-grow-train');
 assert.equal(sent.residentSeed,true);assert.equal(sent.hasModel,true);assert.equal(sent.resident.sourceId,sent.id);
 assert.equal(actual.model.language.layers,6);assert.equal(f.seeds,1);assert.equal(f.runs,1);assert.deepEqual(model,initial);
 assert.equal(lane.backend,'worker');assert.equal(lane.backendFor('causal-train',model,options,data()),'native',
  'A browser-only kind must not reset the learned route key for the next native full batch');
}finally{lane.dispose();f.close();await closed();}
const onlyNative=nativeFixture(),unsupported=createCausalComputeLane({resident:true,nativeTransport:onlyNative.transport});
try{assert.equal(unsupported.start('causal-grow-train',model,data(),{...options,growth}),null);
 assert.equal(onlyNative.history.length,0);assert.equal(unsupported.busy,false);assert.equal(unsupported.retainedInputArrayBytes,0);
}finally{unsupported.dispose();onlyNative.close();}
""")

    def test_native_packet_captures_source_data_and_options_before_any_async_seed_or_result(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),input=data(),opts={...options},f=nativeFixture({holdSeed:true}),
 lane=createCausalComputeLane({resident:true,nativeTransport:f.transport}),
 expected=await C.trainCausalKnowledgeAsync(initial,rows,{...options,validationExamples:rows});
try{
 const job=lane.start('causal-train',model,input,opts);
 model.scene.geometry.localPositions.fill(NaN);model.tensor.memory.pages[0].cells.fill(0);
 input.examples[0].input='altered';input.validationExamples[0].target='altered';opts.learningRate=10;
 await until(()=>!!f.waits.seed);assert.equal(job.started,false);f.release('seed');const actual=await job.promise;
 assert.deepEqual(stripTime(actual),stripTime(expected));assert.deepEqual(actual.model,expected.model);
 assert.deepEqual([...f.sessions.values()][0].model,initial);assert.equal(job.started,true);
}finally{lane.dispose();f.close();}
""")

    def test_lone_surrogate_rows_use_real_browser_with_unchanged_text_and_keep_valid_pairs_native(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),f=nativeFixture({typedSeed:true}),workers=[],sent=[],
 request={examples:[{group:'language',input:'a\ud800',target:'b'}],
  validationExamples:[{group:'language',input:'x',target:'\udc00'}]};
for(const text of ['\ud800','\udc00','\ud800x','x\udc00']){
 assert.equal(supportsNativeCausalRequest('causal-train',model,options,{examples:[{group:'language',input:text,target:'b'}]}),false);
 assert.equal(supportsNativeCausalRequest('causal-train',model,options,{examples:[{group:'language',input:'a',target:text}]}),false);
}
for(const text of ['\ud83d\ude00','字','\ufffd']){
 const legal={examples:[{group:'language',input:text,target:'b'}]};
 assert.equal(supportsNativeCausalRequest('causal-train',model,options,legal),true,'Valid supplementary/BMP Unicode stays native');
}
assert.equal(supportsNativeCausalRequest('causal-train',model,{...options,validationExamples:request.validationExamples},
 {examples:structuredClone(rows)}),false,'The alternate validation-options route is checked too');
const expected=await C.trainCausalKnowledgeAsync(initial,request.examples,{...options,validationExamples:request.validationExamples}),
 lane=createCausalComputeLane({resident:true,nativeTransport:f.transport,workerFactory:(url,opts)=>{
  const worker=new BrowserWorker(url,{...opts,dedicatedScope:true}),post=worker.postMessage.bind(worker);
  worker.postMessage=packet=>{if(packet.kind==='causal-train')sent.push(structuredClone(packet));post(packet);};
  workers.push(worker);return worker;
 }});
try{
 assert.equal(lane.backendFor('causal-train',model,options,request),'worker');
 const job=lane.start('causal-train',model,request,options),actual=await job.promise;
 assert.equal(actual.status,'PASS');assert.equal(job.executionBackend,'worker');
 assert.deepEqual(actual.model,expected.model);assert.deepEqual(actual.before,expected.before);
 assert.deepEqual(actual.after,expected.after);assert.deepEqual(actual.validation,expected.validation);
 assert.equal(f.history.length,0);assert.equal(f.seeds,0);assert.equal(f.runs,0);
 assert.equal(sent.length,1);assert.equal(sent[0].residentSeed,true);assert.ok(sent[0].model);
 assert.equal(sent[0].data.examples[0].input,'a\ud800');assert.equal(sent[0].data.validationExamples[0].target,'\udc00');
 assert.deepEqual(model,initial);assert.deepEqual(request.examples,[{group:'language',input:'a\ud800',target:'b'}]);
}finally{lane.dispose();f.close();await closed();}
""")

    def test_actual_row_workspace_capacity_routes_to_browser_before_native_seed_or_dispatch(self):
        self.run_js(r"""
const base=C.createModel(S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:128,
 layout:'central',distribution:'volume'}),{normalize:true}),.2),['\ufffd','a','b'],{hidden:5,seed:42}),
 large={width:32,layers:5,heads:4,ffn:160,context:32,factorRank:16},
 model=(await C.enableCausalLanguageAsync(base,{...large,seed:42})).model,
 examples=[...O.CAUSAL_KNOWLEDGE_DOMAINS,'replay'].map(group=>({group,input:'a',target:'b'.repeat(31)})),
 request={examples,validationExamples:structuredClone(rows)},
 bound=nativeBatchCapacity(large,examples,request.validationExamples,'domain-minnorm'),f=nativeFixture(),sent=[];
assert.equal(bound.supported,false);assert.ok(bound.requiredWords>bound.arenaWords);assert.ok(Object.isFrozen(bound));
assert.equal(supportsNativeCausalRequest('causal-train',model,options,request),false);
assert.equal(nativeBatchCapacity(large,examples.filter(row=>row.group!=='replay'),request.validationExamples,'domain-minnorm').supported,true,
 'Full encoded domain means, rather than the old append-only row sum, decide this boundary');
assert.equal(nativeBatchCapacity({...large,layers:4},examples,request.validationExamples,'domain-minnorm').supported,true,
 'The prior long-row rejection now fits the actual maximum-live register bound');
const lane=createCausalComputeLane({resident:true,nativeTransport:f.transport,workerFactory:()=>{
 const worker={postMessage:packet=>sent.push(structuredClone(packet)),terminate(){this.stopped=true;}};
 queueMicrotask(()=>worker.onmessage?.({data:{schema:causalSchema,kind:'ready',capability:'gg.cloud-geometric.causal.worker.v1'}}));return worker;}});
try{assert.equal(lane.backendFor('causal-train',model,options,request),'worker');
 const job=lane.start('causal-train',model,request,options);await until(()=>sent.length>0);
 assert.equal(f.history.length,0);assert.equal(sent[0].residentSeed,true);assert.ok(sent[0].model);assert.equal(job.started,true);
 job.cancel();await assert.rejects(job.promise,/CANCELLED/);assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();f.close();}
const onlyNative=nativeFixture(),nativeLane=createCausalComputeLane({resident:true,nativeTransport:onlyNative.transport});
try{assert.equal(nativeLane.start('causal-train',model,request,options),null);assert.equal(onlyNative.history.length,0);}
finally{nativeLane.dispose();onlyNative.close();}
""")

    def test_reused_adapter_rejection_before_run_does_not_send_null_source_to_a_fresh_browser(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),f=nativeFixture(),packets=[];let fallbacks=0;
const worker=createNativeCausalWorker({nativeTransport:f.transport,fallbackFactory:()=>{fallbacks++;throw Error('STALE_BROWSER_SEED');}}),
 resident={schema:residentSchema,generation:1,sourceId:1,revision:0},opts={...options,geometryHz:60};
worker.onmessage=envelope=>packets.push(envelope.data);
try{await until(()=>packets.some(packet=>packet.kind==='ready'));
 worker.postMessage({schema:causalSchema,kind:'causal-train',id:1,resident,residentSeed:true,model,data:data(),options:opts,observe:false});
 await until(()=>packets.some(packet=>packet.kind==='result'&&packet.id===1));assert.equal(worker.executionStarted,true);
 const unsupported={examples:[{group:'language',input:'a'.repeat(8),target:'b'}]};
 worker.postMessage({schema:causalSchema,kind:'causal-train',id:2,resident,residentSeed:false,model:null,data:unsupported,options:opts,observe:false});
 await until(()=>packets.some(packet=>packet.kind==='error'&&packet.id===2));
 assert.equal(worker.executionStarted,false);assert.equal(fallbacks,0);assert.equal(f.seeds,1);assert.equal(f.runs,1);
 assert.equal(packets.find(packet=>packet.kind==='error').error,'NATIVE_CAUSAL_REQUEST_CAPACITY');
 assert.deepEqual([...f.sessions.values()][0].model,initial);assert.deepEqual(model,initial);
}finally{worker.terminate();f.close();}
""")

    def test_base64_seed_capacity_falls_back_before_native_submission_with_a_complete_owned_source(self):
        self.run_js(r"""
const P=await import('./qml/components/engine/RelationCloudPagedGeometry.js'),
 {checkCausalComputeRequest}=await import('./qml/components/engine/RelationCloudValidationClient.js'),
 model=await source(),pose=G.observeGeometry(model.scene.geometry,model.scene.time).pose,
 memory=P.prepareMemory(model.tensor.memory,pose,{admitted:true});
try{
 // Legitimate unrelated sparse matrix pages leave the small active decoder
 // and its4MiB native workspace available, while expanding the typed seed.
 for(let page=2048;page<5120;page++)P.write32(memory,page*4096,1);
}finally{P.releaseMemory(memory);}
const input=data(),opts={...options,geometryHz:60},f=nativeFixture({typedSeed:true}),sent=[],events=[];
assert.equal(supportsNativeCausalRequest('causal-train',model,opts,input),true);
assert.equal(checkCausalComputeRequest('causal-train',model,input,opts),true,'Decoded source fits the existing browser packet budget');
const worker=createNativeCausalWorker({nativeTransport:f.transport,fallbackFactory:()=>{
 const browser={postMessage:packet=>sent.push(structuredClone(packet)),terminate(){this.stopped=true;}};
 queueMicrotask(()=>browser.onmessage?.({data:{schema:causalSchema,kind:'ready',capability:'gg.cloud-geometric.causal.worker.v1'}}));
 return browser;
}}),resident={schema:residentSchema,generation:1,sourceId:1,revision:0};
worker.onmessage=envelope=>events.push(envelope.data);
try{
 await until(()=>events.some(packet=>packet.kind==='ready'));
 worker.postMessage({schema:causalSchema,kind:'causal-train',id:1,resident,residentSeed:true,model,data:input,options:opts,observe:false});
 model.scene.geometry.localPositions.fill(NaN);model.tensor.memory.pages[0].cells.fill(0);
 model.language.ffn=9;input.examples[0].target='mutated';opts.learningRate=10;
 await until(()=>sent.length===1);
 assert.equal(f.seeds,0);assert.equal(f.runs,0,'Native execution never started, so this is not a replay');
 assert.equal(worker.executionBackend,'worker');assert.equal(sent[0].residentSeed,true);assert.ok(sent[0].model);
 assert.equal(sent[0].resident.sourceId,sent[0].id);assert.deepEqual(sent[0].resident,resident);
 assert.equal(sent[0].model.language.ffn,8);assert.equal(sent[0].options.learningRate,.1);
 assert.deepEqual(sent[0].data.examples,rows);C.validateModel(sent[0].model);
 assert.ok(bytes(sent[0].model)<16*1024*1024);
 const encoded=encodeCausalWire(sent[0].model),envelope={id:'x'.repeat(96),op:'seed',data:{lane:'causal:test',resident,model:encoded}};
 assert.ok(new TextEncoder().encode(JSON.stringify(envelope)).length>16*1024*1024,
  'Actual canonical JSON/base64, not a decoded-byte estimate, exceeds the native limit');
 assert.ok(!events.some(packet=>packet.kind==='error'));
}finally{worker.terminate();f.close();}
""",timeout=60)

    def test_seed_failure_and_cancel_keep_actual_started_state_and_ignore_late_result(self):
        self.run_js(r"""
const model=await source();
{
 const f=nativeFixture({seedError:'NATIVE_CAUSAL_SHAPE_UNSUPPORTED'}),lane=createCausalComputeLane({resident:true,nativeTransport:f.transport});
 try{const job=lane.start('causal-train',model,data(),options);await assert.rejects(job.promise,/SHAPE_UNSUPPORTED/);
  assert.equal(job.started,false);assert.equal(job.error.computeBeforeWork,true);assert.equal(f.runs,0);
 }finally{lane.dispose();f.close();}
}
for(const stage of ['seed','run']){
 const f=nativeFixture({holdSeed:stage==='seed',holdRun:stage==='run'}),events=[],
  lane=createCausalComputeLane({resident:true,nativeTransport:f.transport}),initial=C.cloneModel(model),
  job=lane.start('causal-train',model,data(),{...options,onGeometryPhase:event=>events.push(event)});
 await until(()=>!!f.waits[stage]);assert.equal(job.started,stage==='run');job.cancel();await assert.rejects(job.promise,/CANCELLED/);
 assert.equal(job.started,stage==='run','Execution evidence survives cancellation and adapter disposal');
 assert.equal(lane.retainedInputArrayBytes,0);f.release(stage);for(let turn=0;turn<20;turn++)await pause();
 assert.equal(events.length,0);assert.deepEqual(model,initial);assert.equal(lane.workerResources,null);lane.dispose();f.close();
}
""")

    def test_invalid_native_delta_and_forged_receipt_are_rejected_after_dispatch_without_fallback(self):
        self.run_js(r"""
const model=await source(),initial=C.cloneModel(model),mutators=[
 response=>{response.delta.pages.push({...response.delta.pages[0]});},
 response=>{response.delta.pages[0].index=1000000;},
 response=>{response.delta.language.steps++;},
 response=>{response.result.updates=2;},
 response=>{response.resources.sourceArrayBytes++;},
 response=>{response.delta.language.knowledgeAnchors={language:0};}
];
for(const corrupt of mutators){const f=nativeFixture({corrupt});let fallbacks=0;
 const lane=createCausalComputeLane({resident:true,nativeTransport:f.transport,workerFactory:()=>{fallbacks++;throw Error('REPLAY');}});
 try{const job=lane.start('causal-train',model,data(),options);await assert.rejects(job.promise,/GEOMETRIC_/);
  assert.equal(job.started,true);assert.equal(fallbacks,0);assert.equal(lane.retainedInputArrayBytes,0);assert.deepEqual(model,initial);
 }finally{lane.dispose();f.close();}
}
""")


@unittest.skipUnless(os.name == 'nt' and fixture.NODE, 'Installed Windows MSVC and Node required')
class RelationCloudCausalNativeCapacityTests(unittest.TestCase):
    """Independent client-bound proof against the actual default C executor."""
    reuse_registers=True
    setUpClass=classmethod(native_fixture.RelationCloudCausalNativeTests.setUpClass.__func__)
    tearDownClass=classmethod(native_fixture.RelationCloudCausalNativeTests.tearDownClass.__func__)
    run_js=native_fixture.RelationCloudCausalNativeTests.run_js

    def test_projected_and_tiled_fifth_layer_match_core_in_seven_domains(self):
        self.run_js(r"""
const {nativeBatchCapacity,supportsNativeCausalRequest}=await import('./qml/components/engine/RelationCloudNativeClient.js'),
 config={width:16,layers:5,heads:2,ffn:197,context:32,factorRank:16},
 source=await nativeSource({...config,layers:4}),original=structuredClone(source),
 groups=['language','arithmetic','logic','geometry','science','state','replay'],
 examples=Array.from({length:32},(_,i)=>({group:groups[i%7],input:'a',target:'b'})),
 validationExamples=groups.map(group=>({group,input:'b',target:'a'})),request={examples,validationExamples},
 growth={kind:'layer',add:1,seed:7},growthBase={ffn:197,layers:4},
 options={gradientMask:'norm-growth',gradientStrategy:'domain-minnorm',learningRate:.1,budgetMs:15000},
 full={...options,gradientMask:'all'},
 capacity=mask=>nativeBatchCapacity(config,examples,validationExamples,options.gradientStrategy,mask),
 mask=L.batchParameterMask(config,{gradientMask:'norm-growth',growthBase}),
 bound=capacity(mask),unmasked=capacity(null);
assert.equal(mask.length,65664);
assert.equal(16*mask.length-unmasked.arenaWords,2048,'The old full span overflowed by 8 KiB');
assert.equal(unmasked.domainWords,14*mask.length);
assert.equal(unmasked.rowWords,2*8192);
assert.equal(unmasked.supported,true);
assert.equal(bound.domainWords,14*mask.reduce((sum,v)=>sum+v,0));
assert.equal(bound.supported,true);
assert.throws(()=>capacity(mask.subarray(1)),/GRADIENT_MASK_INVALID/);
assert.throws(()=>capacity(mask.slice().fill(2,0,1)),/GRADIENT_MASK_INVALID/);
const grown=await C.growCausalLanguageAsync(source,growth);
for(const params of [options,{...full,trialSteps:4}]){
 assert.equal(supportsNativeCausalRequest('causal-grow-train',source,{...params,growth},request),true);
 const expected=await C.trainCausalKnowledgeAsync(grown.model,examples,{...params,validationExamples,
  ...(params.gradientMask==='norm-growth'?{growthBase}:{})});
 for(const directMath of [false,true]){
  const session=createNativeSession(NATIVE_BINARY,source,{directMath});
  try{
   const actual=await session.run('causal-grow-train',request,{...params,growth});
   sameNativeResult(actual,expected);
   assert.equal(actual.native.trainedRows,32*(params.trialSteps??1));assert.equal(actual.native.heldoutRows,7);
   assert.ok(actual.native.coordinateUsedPeakBytes<=4*1024*1024);
   assert.deepEqual(session.snapshot(),original);assert.deepEqual(source,original);
  }finally{session.close();}
 }
}
native.close();assert.equal(native.retainedBytes(),0);
""",timeout=90)

    def test_client_bounds_match_c_at_full_context_and_unchanged_capacity_limits(self):
        self.run_js(r"""
const {nativeBatchCapacity,NATIVE_CAUSAL_LIMITS}=await import('./qml/components/engine/RelationCloudNativeClient.js'),
 groups=['language','arithmetic','logic','geometry','science','state','replay'];
assert.deepEqual(NATIVE_CAUSAL_LIMITS,{width:64,layers:5,ffn:256,factorRank:64,context:32,
 parameterCount:100000,prefixWords:1000000,scratchBytes:4*1024*1024});
assert.equal(native.testRegisterReuse,1);
for(const config of [{width:16,layers:4,heads:2,ffn:166,context:32,factorRank:16},
 {width:16,layers:5,heads:2,ffn:166,context:32,factorRank:16},
 {width:64,layers:1,heads:32,ffn:256,context:32},
 {width:64,layers:1,heads:32,ffn:8,context:32,factorRank:64}]){
 const N=L.layout(config).parameterCount;assert.ok(N<=100000);
 for(const [T,A]of [[1,1],[32,1],[32,32]])for(const gradientStrategy of ['mean','domain-minnorm'])for(const count of [1,6,7]){
  const examples=groups.slice(0,count).map(group=>({group,input:'a'.repeat(T-A),target:'b'.repeat(A)})),
   bound=nativeBatchCapacity(config,examples,[],gradientStrategy),
   domain=2*N*(gradientStrategy==='mean'?1:count),spanK=domain+2*N>1048576?Math.min(8192,N):N,
   train=native.boundProbe(Int32Array.of(T,config.width,config.ffn,config.heads,config.layers,N,spanK,A,0))[0],
   score=native.boundProbe(Int32Array.of(T,config.width,config.ffn,config.heads,config.layers,N,N,A,1))[0],
   balance=2*Math.max(count*count,count,spanK);
  assert.equal(bound.rowWords,Math.max(train,score));assert.equal(bound.domainWords,domain);
  assert.equal(bound.workspaceWords,Math.max(train,score,balance));
  assert.equal(bound.requiredWords,domain+Math.max(train,score,balance));
  assert.equal(bound.supported,bound.requiredWords<=1048576);assert.ok(Object.isFrozen(bound));
 }
}
// At FFN 128 the full gradient now fits in tiles. At 160 even the domain means overflow.
const large={width:32,layers:5,heads:4,ffn:160,context:32,factorRank:16},
 rows=groups.map(group=>({group,input:'a',target:'b'.repeat(31)}));
assert.equal(nativeBatchCapacity({...large,ffn:128},rows,[],'domain-minnorm').supported,true);
assert.equal(nativeBatchCapacity(large,rows,[],'domain-minnorm').supported,false);
assert.equal(nativeBatchCapacity(large,rows.slice(0,6),[],'domain-minnorm').supported,true);
native.close();assert.equal(native.retainedBytes(),0);
""")

    def test_previously_rejected_full_context_five_layer_batch_is_accepted_by_real_c_and_matches_core(self):
        self.run_js(r"""
const {nativeBatchCapacity,supportsNativeCausalRequest}=await import('./qml/components/engine/RelationCloudNativeClient.js'),
 config={width:16,layers:5,heads:2,ffn:166,context:32,factorRank:16},N=L.layout(config).parameterCount,
 source=await nativeSource(config),original=structuredClone(source),
 groups=['language','arithmetic','logic','geometry','science','state','replay'],
 examples=groups.map(group=>({group,input:'a',target:'b'.repeat(31)})),
 validationExamples=groups.map(group=>({group,input:'b',target:'a'})),
 options={gradientMask:'all',gradientStrategy:'domain-minnorm',learningRate:.1,budgetMs:15000},
 bound=nativeBatchCapacity(config,examples,validationExamples,options.gradientStrategy),
 T=32,A=31,D=config.width,F=config.ffn,H=config.heads,Lc=config.layers,
 oldRow=2*(2*T*D+T+516*A+Lc*(12*T*D+3*T*F+2*T+H*T*T)
  +A*D+T*D+Lc*(T*F+11*T*D)+N);
assert.equal(N,58224);assert.equal(bound.requiredWords,16*N);assert.equal(bound.supported,true);
assert.ok(14*N+oldRow>bound.arenaWords,'The obsolete append-all gate rejected this real batch');
assert.equal(supportsNativeCausalRequest('causal-train',source,options,{examples,validationExamples}),true);
const expected=await C.trainCausalKnowledgeAsync(source,examples,{...options,validationExamples});
for(const directMath of [false,true]){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath});
 try{const actual=await session.run('causal-train',{examples,validationExamples},options);
  sameNativeResult(actual,expected);assert.ok(actual.native.coordinateUsedPeakBytes<=4*1024*1024);
  assert.equal(actual.native.trainedRows,examples.length);assert.equal(actual.native.heldoutRows,validationExamples.length);
  assert.deepEqual(session.snapshot(),original);assert.deepEqual(source,original);
 }finally{session.close();}
}
native.close();assert.equal(native.retainedBytes(),0);
""",timeout=90)


if __name__ == '__main__':
    unittest.main()
