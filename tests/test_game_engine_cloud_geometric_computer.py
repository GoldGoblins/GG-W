"""Finite learning transitions whose sole mutable state is actual coordinates.

Installed Node runs the production modules. Fixtures and numerical references
exist only in RAM; no retained model, corpus, screenshots or process are made.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import re
import json

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
import * as Paged from './qml/components/engine/RelationCloudPagedGeometry.js';
function installation(points=16,time=.5){return S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:points,layout:'central',distribution:'volume'}),{normalize:true}),time);}
const vocab=['\ufffd','a','b'];
const plain=value=>JSON.stringify(value,(_,v)=>ArrayBuffer.isView(v)?Array.from(v):v);
function assertCaptureSlots(times,hz){
 const period=1000/hz,origin=times[0],slots=times.map(time=>Math.floor((time-origin)/period+1e-8));
 for(let i=1;i<slots.length;i++)assert.ok(slots[i]>slots[i-1],'At most one actual capture belongs to each nominal rate slot; missed slots are not replayed');
}
function makeSplit(rows){return {count:rows.length,context:4,contexts:Uint16Array.from(rows.flatMap(r=>r[0])),targets:Uint16Array.from(rows.map(r=>r[1]))};}
function data(){return {vocab,context:4,
 train:makeSplit([[[0,0,0,1],1],[[0,0,0,2],2],[[1,0,0,1],1],[[2,0,0,2],2]]),
 validation:makeSplit([[[0,1,0,1],1],[[0,2,0,2],2]]),
 test:makeSplit([[[1,2,0,1],1],[[2,1,0,2],2]])};}
function archiveModel(core=C){
 const base=core.createModel(installation(32),vocab,{hidden:4,seed:42}),
  guest=core.attachGuest(base,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
  memory=Paged.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
 try{
  for(let page=0;page<14;page++)Paged.write32(memory,core.FILE_MEMORY_START+page*4096,page||0x31534647);
  Paged.write32(memory,core.FILE_MEMORY_START+4,1);
 }finally{Paged.releaseMemory(memory);}
 const model=core.detachGuest(guest);assert.equal(model.files.pages.length,14);return model;
}
async function inScoreWorker(body,model,split,moduleURL=null){
 const {Worker}=await import('node:worker_threads'),url=moduleURL?new URL(moduleURL):new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
  bootstrap=`import assert from 'node:assert/strict';import {parentPort,workerData} from 'node:worker_threads';
let tick=0,nativeTurns=0,timerTurns=0;const actualTimer=globalThis.setTimeout;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>tick}});
globalThis.self=globalThis;globalThis.name='gg-geometric-score';globalThis.postMessage=value=>parentPort.postMessage(value);
// Node supplies the real dedicated thread/event loop. This explicit shim
// models the browser-only realm identity checked by the production module.
const DedicatedScope=class{static [Symbol.hasInstance](value){return value===globalThis;}};
globalThis.DedicatedWorkerGlobalScope=DedicatedScope;
globalThis.scheduler={yield:()=>{nativeTurns++;return new Promise(resolve=>setImmediate(resolve));}};
globalThis.setTimeout=(callback,ms,...args)=>{if(ms===0)timerTurns++;return actualTimer(callback,ms,...args);};
const C=await import(${JSON.stringify(url.href)}),m=workerData.model,s=workerData.split,
 reset=()=>{nativeTurns=timerTurns=0;tick+=100;};
${body}
parentPort.postMessage({ok:true});parentPort.close();`,
  worker=new Worker(new URL('data:text/javascript;base64,'+Buffer.from(bootstrap).toString('base64')),{workerData:{model,split}});
 try{return await new Promise((resolve,reject)=>{
  worker.once('message',resolve);worker.once('error',reject);worker.once('exit',code=>{if(code)reject(new Error('SCORE_FIXTURE_EXIT_'+code));});
 });}finally{await worker.terminate();}
}
async function countedScoreModule(){
 const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
  fileAnchor='export function validateFiles(files,{pose,full=true}={}){',readAnchor='function read(m,wantLayout=false,fullAdmission=false,details=true,freshSnapshot=null){';
 let source=await readFile(url,'utf8');assert.ok(source.includes(fileAnchor)&&source.includes(readAnchor));
 source=source.replace(fileAnchor,fileAnchor+'if(full)globalThis.__scoreAdmissions++;')
  .replace(readAnchor,readAnchor+'if(fullAdmission)globalThis.__scorePrimaryChecks++;')
  .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
 return 'data:text/javascript;base64,'+Buffer.from(source).toString('base64');
}
async function countedSnapshotModule({countPlans=false,countAddresses=false}={}){
 const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
  pagedURL=new URL('./RelationCloudPagedGeometry.js',url).href,
  shim='import * as actual from '+JSON.stringify(pagedURL)+';export * from '+JSON.stringify(pagedURL)+';'
   +'export async function cloneMemoryAsync(...args){globalThis.__snapshotArchiveChecks++;return actual.cloneMemoryAsync(...args);}',
  shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
 let source=await readFile(url,'utf8');source=source.replace("import * as Paged from './RelationCloudPagedGeometry.js';",'import * as Paged from '+JSON.stringify(shimURL)+';')
  .replace('function read(m,wantLayout=false,fullAdmission=false,details=true,freshSnapshot=null){',
   'function read(m,wantLayout=false,fullAdmission=false,details=true,freshSnapshot=null){if(fullAdmission)globalThis.__snapshotPrimaryChecks++;')
  .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
 if(countPlans||countAddresses){
  const volumeURL=new URL('./RelationCloudVolumeGeometry.js',url).href,
   wrapper='import * as actual from '+JSON.stringify(volumeURL)+';export * from '+JSON.stringify(volumeURL)+';'
    +(countPlans?'export function prepareOwnedOperation(...args){globalThis.__ownedPreparedPlans++;return actual.prepareOwnedOperation(...args);}':'')
    +(countAddresses?'export function prepareWordScope(handle,indices){if(Array.isArray(indices)||ArrayBuffer.isView(indices))globalThis.__rawAddressScopes++;else globalThis.__reusedAddressScopes++;return actual.prepareWordScope(handle,indices);}'
     +'export function retainWordScopeAddresses(scope){const token=actual.retainWordScopeAddresses(scope);globalThis.__retainedAddresses.add(token);return token;}':''),
   wrapperURL='data:text/javascript;base64,'+Buffer.from(wrapper).toString('base64');
  source=source.replace('import * as V from '+JSON.stringify(volumeURL)+';','import * as V from '+JSON.stringify(wrapperURL)+';');
 }
 return import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
}
function alter(m,segment,index,value){
 if(m.schema===C.MODEL_SCHEMA){const s=C.inspect(m),words=s.words,slot=s.layout.segments[segment].offset+index;
  words[slot]=Math.round(value*1024)&65535;const source=V.read(G.observeGeometry(m.scene.geometry,m.scene.time),{wordCount:words.length});
  m.scene.geometry.localPositions=V.projectLocal(words,source.layout,m.scene.geometry.localPositions);return;}
 const s=C.inspect(m),slot=s.layout.segments[segment].offset+index,id=s.pointIds[slot],at=id*3,p=m.scene.geometry.localPositions,r=Math.hypot(p[at],p[at+1]),angle=((Math.round(value*1024)+(Math.imul(slot,40503)+7919))&65535)*Math.PI*2/65536;
 p[at]=r*Math.cos(angle);p[at+1]=r*Math.sin(angle);
}
function rebuilt(m){const geometry={...m.scene.geometry};for(const key of S.GEOMETRY_ARRAY_FIELDS)geometry[key]=Float32Array.from(geometry[key]);
 return {schema:m.schema,vocab:[...m.vocab],context:4,hidden:m.hidden,bits:16,scale:1024,...(m.axisBits?{axisBits:m.axisBits}:{}),scene:{schema:S.SCENE_SCHEMA,time:m.scene.time,geometry}};}
function numericParameters(m){const x=C.inspect(m);return Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(x[k])]));}
async function primaryUpdateFixture({bound=false,hidden=4,context=4,archive=false}={}){
 let source=archive?archiveModel():C.createModel(installation(64),vocab,{hidden,seed:42});
 if(context!==4)source=C.resizeContext(source,context);
 source=C.attachFactorizedTensor(source,{rows:bound?8192:65536,columns:34,rank:bound?129:2});
 source=C.writeTensorFactorTile(source,'left',{row:0,column:bound?128:0,rows:1,columns:1},Int16Array.of(71));
 if(bound)source=C.enableFactorLearning(source);
 source=(await C.enableCausalLanguageAsync(source,{width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2,seed:7})).model;
 source.language.knowledgeAnchors=Object.fromEntries(['language','arithmetic','logic','geometry','science','state'].map(name=>[name,10]));
 return source;
}
async function primaryUpdateHead(source){
 let head=(await C.growCausalLanguageAsync(source,{kind:'ffn',add:1,seed:9})).model;
 for(let i=0;i<2;i++)head=(await C.trainCausalKnowledgeAsync(head,[{group:'language',input:'a',target:'b'}],
  {trialSteps:4,learningRate:.1,budgetMs:15000})).model;
 head.language.knowledgeAnchors.language=9;return head;
}
const q=x=>Math.max(-32768,Math.min(32767,Math.round(x*1024)))/1024||0;
function numerical(p,ids,h,v){
 const x=ids.flatMap(t=>[q(Math.sin(2*Math.PI*17*t/64)),q(Math.cos(2*Math.PI*17*t/64))]);
 const hidden=Array.from({length:h},(_,i)=>q(Math.tanh(p.hiddenBias[i]+x.reduce((sum,z,d)=>sum+p.inputW[i*8+d]*z,0))));
 const logits=Array.from({length:v},(_,j)=>q(p.outputBias[j]+hidden.reduce((sum,z,i)=>sum+p.outputW[j*h+i]*z,0)));
 const max=Math.max(...logits),exps=logits.map(z=>Math.exp(z-max)),sum=exps.reduce((a,b)=>a+b,0),probabilities=exps.map(z=>q(z/sum));
 return {x,hidden,logits,probabilities,answer:logits.indexOf(max)};
}
function numericalSGD(p,f,target,rate,h,v){
 const next=structuredClone(p),dh=Array(h).fill(0),clip=x=>Math.max(-16,Math.min(16,x));
 for(let j=0;j<v;j++){const error=f.probabilities[j]-(j===target?1:0);
  for(let i=0;i<h;i++){dh[i]+=p.outputW[j*h+i]*error;next.outputW[j*h+i]=q(clip(p.outputW[j*h+i]-rate*error*f.hidden[i]));}
  next.outputBias[j]=q(clip(p.outputBias[j]-rate*error));}
 for(let i=0;i<h;i++){const error=dh[i]*(1-f.hidden[i]*f.hidden[i]);
  for(let d=0;d<8;d++)next.inputW[i*8+d]=q(clip(p.inputW[i*8+d]-rate*error*f.x[d]));
  next.hiddenBias[i]=q(clip(p.hiddenBias[i]-rate*error));}
 return next;
}
"""


def probe_primary_predictor_scope(checkpoint_path=None, *, decisions=16):
    """One read-only actual source, matched independent/scoped decision work.

    The source is frozen once in owned scratch. Only bounded numeric summaries
    leave the child process; source/model/SDK copies are never retained.
    """
    from backend.application_paths import STATE_ROOT
    if type(decisions) is not int or not 1 <= decisions <= 64:
        raise ValueError('GEOMETRIC_PREDICTOR_PROBE_OPTIONS_INVALID')
    path=Path(checkpoint_path) if checkpoint_path else STATE_ROOT/'relation-clouds-models'/'geometric-checkpoint.ggmodel'
    before=path.stat()
    if not 0 < before.st_size <= 64*1024**2:
        raise ValueError('GEOMETRIC_PREDICTOR_PROBE_SOURCE_BUDGET')
    with path.open('rb') as stream:
        raw=stream.read(before.st_size+1)
    after=path.stat()
    if len(raw)!=before.st_size or (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
        raise RuntimeError('GEOMETRIC_PREDICTOR_PROBE_SOURCE_CHANGED')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        frozen=scratch.path/'frozen-predictor.ggmodel';frozen.write_bytes(raw)
        program=PRIMARY_PREDICTOR_PROBE.replace('__FILE__',json.dumps(str(frozen))).replace('__DECISIONS__',str(decisions))
        result=subprocess.run([NODE,'--max-old-space-size=512','--input-type=module'],input=program,
            cwd=PROJECT,capture_output=True,text=True,encoding='utf-8',timeout=120)
        scratch.check_budget()
        if result.returncode:
            raise RuntimeError(result.stderr[-5000:])
        if len(result.stdout.encode('utf-8'))>16*1024:
            raise RuntimeError('GEOMETRIC_PREDICTOR_PROBE_SUMMARY_BUDGET')
        return json.loads(result.stdout)


PRIMARY_PREDICTOR_PROBE = r"""
import assert from'node:assert/strict';import{readFile}from'node:fs/promises';import{isDeepStrictEqual}from'node:util';
import*as C from'./qml/components/engine/RelationCloudGeometricComputer.js';
import{unpackModel}from'./qml/components/engine/RelationCloudModelCodec.js';
const source=(await unpackModel(new Uint8Array(await readFile(__FILE__)))).model,
 view=source.schema===C.GUEST_MODEL_SCHEMA?await C.createGuestLearningViewAsync(source):C.cloneModel(source),
 original=structuredClone(view),description=C.describe(view),samples=[],decisions=__DECISIONS__,
 keys=['answer','next','answerIndex','probabilities','hidden','logits'];
const seedInput=index=>['d','o','l','9','5','a','4','1',...Array.from({length:8},(_,i)=>String((index+i)%10))].slice(-view.context),
 nextInput=(values,result,index)=>{const copy=[...values];copy[1]='a';
  const allowed=['m','n','p'].filter(c=>view.vocab.includes(c));let sensor=allowed[0],best=-1;
  for(const candidate of allowed){const value=result.probabilities[view.vocab.indexOf(candidate)];if(value>best){best=value;sensor=candidate;}}
  for(let i=8;i<copy.length;i++)copy[i]=String((index+i+(sensor==='m'?1:sensor==='n'?3:7))%10);return copy;};
async function independent(index,count=2){
 const results=[];let input=seedInput(index);
 for(let at=0;at<count;at++){const result=await C.predictAsync(view,input,{budgetMs:15000});assert.equal(result.status,'PASS');
  results.push(result);input=nextInput(input,result,index+at);if(count===3&&at===0)input[1]='o';}
 return results;
}
async function scoped(index){
 return C.withPrimaryPredictorAsync(view,async predict=>{const input=seedInput(index),first=await predict(input),
  second=await predict(nextInput(input,first,index));assert.equal(first.status,'PASS');assert.equal(second.status,'PASS');return [first,second];},
 {budgetMs:15000,maxPredictions:2});
}
const statistics=values=>{const sorted=[...values].sort((a,b)=>a-b);return {medianMs:sorted[Math.floor(sorted.length/2)],
 p95Ms:sorted[Math.min(sorted.length-1,Math.floor(sorted.length*.95))],meanMs:values.reduce((sum,value)=>sum+value,0)/values.length};};
try{
 for(let index=0;index<3;index++){
  const old=await independent(index),current=await scoped(index);
  for(let at=0;at<2;at++)for(const key of keys)assert.deepEqual(current[at][key],old[at][key],key);
 }
 // ABBA compares exactly the same two dependent forwards. The separate old
 // three-forward workload is context only; it has different sensing semantics.
 for(const [arm,mode]of ['independent2','scoped2','scoped2','independent2'].entries()){
  const values=[];
  for(let index=0;index<decisions;index++){
   const began=performance.now();if(mode==='independent2')await independent(index);else await scoped(index);
   values.push(performance.now()-began);
  }samples.push({arm,mode,decisions,...statistics(values)});
 }
 const oldThree=[];for(let index=0;index<decisions;index++){const began=performance.now();await independent(index,3);oldThree.push(performance.now()-began);}
 assert.ok(isDeepStrictEqual(view,original),'The actual source view must remain byte/coordinate unchanged');
 const average=mode=>samples.filter(row=>row.mode===mode).reduce((sum,row)=>sum+row.meanMs,0)/2;
 console.log(JSON.stringify({status:'PASS',source:{hidden:view.hidden,context:view.context,primarySteps:description.steps,
  causalSteps:view.language?.steps??null,causalParameters:description.language?.parameterCount??null,
  shared:!!view.sharedFeatures,sharedConnected:description.sharedNetwork?.connected??false,guestSource:source.schema===C.GUEST_MODEL_SCHEMA},
  samples,matchedTwoForwardMeanRatio:average('independent2')/average('scoped2'),oldThreeForward:{decisions,...statistics(oldThree)},
  parityCases:6,sourceUnchanged:true,adopted:false,
  scope:'One frozen actual head. Exact numerical answer/probability/hidden/logit parity, two dependent forwards in ABBA. Old three-forward timing has different sensing semantics and is not a numerical parity comparison. Includes source clone/admission/prepared read/projection/readback/outputs; excludes Doom, rendering, checkpoint and model training. Main may continue; no universal speed/FPS or gameplay-quality claim.'}));
}finally{C.releaseGuestLearningView(view);}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudGeometricComputerTests(unittest.TestCase):
    def run_js(self,source,timeout=60):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
                capture_output=True,text=True,encoding='utf-8',timeout=timeout,check=False)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        diagnostic=re.sub(r'data:text/javascript;base64,[A-Za-z0-9+/=]+','<RAM module>',result.stderr)
        self.assertEqual(result.returncode,0,diagnostic[-7000:])
        return result.stdout

    def test_primary_predictor_scope_matches_independent_dependent_predictions_exactly(self):
        self.run_js(r"""
async function sharedSource(bound){
 let model=C.attachFactorizedTensor(C.createModel(installation(128),vocab,{hidden:5,seed:42}),{rows:8192,columns:64,rank:bound?129:2});
 if(bound)model=C.enableFactorLearning(model);
 return (await C.enableSharedFeaturesAsync((await C.enableCausalLanguageAsync(model,{width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2,seed:42})).model)).model;
}
const plainHead=C.createModel(installation(128),vocab,{hidden:5,seed:42}),legacy=C.createLegacyModel(installation(32),vocab,{hidden:4,seed:42}),
 shared=await sharedSource(false),bound=await sharedSource(true),
 connected=(await C.trainAsync(shared,data(),{steps:24,learningRate:1,preserveWindow:true,validationExecution:'sequential'})).model,
 fields=['answer','next','answerIndex','probabilities','hidden','logits'];
assert.equal(C.describe(connected).sharedNetwork.connected,true,'The test includes actual nonzero B/E coupling');
for(const source of [plainHead,legacy,shared,bound,connected]){
 const original=plain(source),expected=[],actual=[];
 let prior=0;
 for(let index=0;index<3;index++){
  const input=[0,index%3,prior,(index+1)%3],result=await C.predictAsync(source,input);
  assert.equal(result.status,'PASS');expected.push(result);prior=result.answerIndex;
 }
 const returned=await C.withPrimaryPredictorAsync(source,async predict=>{
  let prior=0;
  for(let index=0;index<3;index++){
   const result=await predict([0,index%3,prior,(index+1)%3]);actual.push(result);prior=result.answerIndex;
   assert.equal(Object.hasOwn(result,'model'),false,'No result leaks the prepared mutable owner');
  }return 'decision complete';
 },{budgetMs:15000,maxPredictions:3});
 assert.equal(returned,'decision complete');
 for(let index=0;index<3;index++){
  assert.equal(actual[index].status,'PASS');assert.equal(actual[index].metricsComplete,true);
  assert.equal(actual[index].transitions,3);assert.equal(actual[index].executedTransitions,3);
  for(const key of fields)assert.deepEqual(actual[index][key],expected[index][key],source.schema+' '+key);
 }
 actual[0].probabilities.fill(0);assert.deepEqual(actual[1].probabilities,expected[1].probabilities);
 assert.equal(plain(source),original,'Neither repeated decision predictions nor output mutation change the source');
}
""",timeout=90)

    def test_primary_predictor_scope_bounds_lifetime_concurrency_cancellation_and_budget(self):
        self.run_js(r"""
const source=C.createModel(installation(128),vocab,{hidden:5,seed:42}),original=plain(source);let escaped;
await C.withPrimaryPredictorAsync(source,async predict=>{
 escaped=predict;const first=predict([0,0,1,1]);
 assert.throws(()=>predict([0,0,2,2]),/PREDICTOR_BUSY/);await first;
 await predict([0,0,2,2]);assert.throws(()=>predict([0,0,1,1]),/PREDICTOR_LIMIT_INVALID/);
},{maxPredictions:2});
assert.throws(()=>escaped([0,0,1,1]),/PREDICTOR_CLOSED/);
let pending;
await C.withPrimaryPredictorAsync(source,predict=>{pending=predict([0,0,1,1]);return 'unawaited';});
assert.equal((await pending).status,'PASS','The owner drains an already started call before releasing its plan');
assert.throws(()=>escaped([0,0,1,1]),/PREDICTOR_CLOSED/);
let cancel=false;
await assert.rejects(C.withPrimaryPredictorAsync(source,async predict=>{
 const first=predict([0,0,1,1]);cancel=true;await first;
},{shouldCancel:()=>cancel,yieldEvery:1}),/CANCELLED/);
await assert.rejects(C.withPrimaryPredictorAsync(source,predict=>{predict([0,0,1,1]);throw Error('callback failed');}),/callback failed/);
let time=0;
const budget=await C.withPrimaryPredictorAsync(source,async predict=>{const task=predict([0,0,1,1]);time=10;return await task;},
 {budgetMs:10,now:()=>time});
assert.equal(budget.status,'BUDGET');assert.equal(budget.metricsComplete,false);assert.equal(budget.probabilities,null);
assert.ok(budget.executedTransitions>=1&&budget.executedTransitions<3);assert.equal(budget.transitions,0);
assert.equal(plain(source),original);
await C.withPrimaryPredictorAsync(source,predict=>predict([0,0,1,1]));
const guest=C.attachGuest(source,Uint8Array.of(0x73,0,0x10,0),{entry:0});
await assert.rejects(C.withPrimaryPredictorAsync(guest,()=>{}),/GUEST_LEARNING_VIEW_REQUIRED/);
for(const opts of [{maxPredictions:0},{maxPredictions:33},{budgetMs:0},{budgetMs:15001},{onPhase:()=>{}},{shouldCancel:1}])
 await assert.rejects(C.withPrimaryPredictorAsync(source,()=>{},opts),/PREDICTOR_|CALLBACK_INVALID/);
""")

    def test_primary_predictor_scope_owns_inputs_and_prepares_one_coordinate_operation(self):
        self.run_js(r"""
const core=await countedSnapshotModule({countPlans:true}),source=C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 before=C.cloneModel(source),ids=[0,0,1,1],expected=await C.predictAsync(source,ids);
globalThis.__snapshotArchiveChecks=globalThis.__snapshotPrimaryChecks=globalThis.__ownedPreparedPlans=0;
for(let index=0;index<3;index++)await core.predictAsync(source,ids);
const oldPlans=globalThis.__ownedPreparedPlans,oldAdmissions=globalThis.__snapshotPrimaryChecks;
assert.equal(oldPlans,3);
globalThis.__snapshotPrimaryChecks=globalThis.__ownedPreparedPlans=0;
await core.withPrimaryPredictorAsync(source,async predict=>{
 const first=predict(ids);ids.fill(2);alter(source,'outputBias',0,10);
 const result=await first;for(const key of ['answerIndex','probabilities','hidden','logits'])assert.deepEqual(result[key],expected[key]);
 const second=await predict([0,0,1,1]);assert.deepEqual(second.probabilities,expected.probabilities);
 const third=await predict([0,0,1,1]);assert.deepEqual(third.probabilities,expected.probabilities);
});
assert.equal(globalThis.__ownedPreparedPlans,1,'One prepared operation serves the dependent prediction chain');
assert.ok(globalThis.__snapshotPrimaryChecks<oldAdmissions,'Scope entry removes repeated full admissions/descriptions');
assert.notDeepEqual((await C.predictAsync(source,[0,0,1,1])).probabilities,expected.probabilities,'A separate call sees the actual changed source');
assert.deepEqual(C.inspect(before).inputW,C.inspect(source).inputW);
""")

    def test_primary_predictor_admitted_copy_observes_tensor_once_and_owns_captured_matrix(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);let text=await readFile(url,'utf8');
for(const [name,file]of [['FactorizedTensor','RelationCloudFactorizedGeometry.js'],['Tensor','RelationCloudTensorGeometry.js']]){
 const actual=new URL('./'+file,url).href,wrapper='import * as actual from '+JSON.stringify(actual)+';export * from '+JSON.stringify(actual)+';'
  +'export function validateMatrix(matrix,options){if(options?.full!==false)globalThis.__predictionAdmission.full++;return actual.validateMatrix(matrix,options);}'
  +'export function cloneMatrix(...args){globalThis.__predictionAdmission.clone++;return actual.cloneMatrix(...args);}',
  address='data:text/javascript;base64,'+Buffer.from(wrapper).toString('base64');
 text=text.replace("import * as "+name+" from './"+file+"';",'import * as '+name+' from '+JSON.stringify(address)+';');
}text=text.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const core=await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64')),
 base=C.createModel(installation(128),vocab,{hidden:5,seed:42});
let dense=C.attachTensor(base,{rows:3,columns:3});dense=C.writeTensorTile(dense,{row:0,column:0,rows:1,columns:1},Int16Array.of(71));
let connected=C.attachFactorizedTensor(base,{rows:8192,columns:64,rank:2});
connected=(await C.enableSharedFeaturesAsync((await C.enableCausalLanguageAsync(connected,
 {width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2,seed:42})).model)).model;
connected=(await C.trainAsync(connected,data(),{steps:24,learningRate:1,preserveWindow:true,validationExecution:'sequential'})).model;
assert.equal(C.describe(connected).sharedNetwork.connected,true);
for(const fixture of [dense,connected]){
 const source=C.cloneModel(fixture),original=plain(fixture),first=await C.predictAsync(fixture,[0,0,1,1]),
  second=await C.predictAsync(fixture,[0,0,first.answerIndex,2]);let mutated=false;
 globalThis.__predictionAdmission={full:0,clone:0};
 await core.withPrimaryPredictorAsync(source,async predict=>{
  assert.ok(mutated,'The caller callback runs after independent admission/capture');
  const actual=await predict([0,0,1,1]),next=await predict([0,0,actual.answerIndex,2]);
  for(const key of ['answerIndex','probabilities','hidden','logits']){
   assert.deepEqual(actual[key],first[key]);assert.deepEqual(next[key],second[key]);
  }
 },{maxPredictions:2,shouldCancel:()=>{
  if(!mutated){mutated=true;source.tensor.rows=1;source.tensor.memory.pages[0].cells.fill(0xffffffff);source.scene.geometry.localPositions.fill(NaN);}
  return false;
 }});
 assert.deepEqual(globalThis.__predictionAdmission,{full:1,clone:0},'One complete tensor admission, followed only by an independent admitted byte-copy');
 assert.equal(plain(fixture),original);assert.equal(mutated,true);
}
delete globalThis.__predictionAdmission;
""",timeout=90)

    def test_primary_predictor_admitted_copy_keeps_padding_alias_and_coordinate_rejections(self):
        self.run_js(r"""
const base=C.createModel(installation(128),vocab,{hidden:5,seed:42}),invalid=[];
for(const source of [C.attachTensor(base,{rows:3,columns:3}),C.attachFactorizedTensor(base,{rows:5,columns:4,rank:1})]){
 const bad=C.cloneModel(source),handle=Paged.prepareMemory(bad.tensor.memory,G.observeGeometry(bad.scene.geometry,bad.scene.time).pose,{admitted:true});
 try{Paged.write16(handle,bad.tensor.memory.byteLength-2,1);}finally{Paged.releaseMemory(handle);}
 invalid.push([bad,/PADDING_INVALID/]);
}
const shared=await primaryUpdateFixture(),alias=C.cloneModel(shared);assert.ok(alias.tensor.memory.pages.length>=2);
alias.tensor.memory.pages[1].cells=alias.tensor.memory.pages[0].cells;invalid.push([alias,/PAGED_PAGE_ALIAS/]);
const primary=C.cloneModel(shared);primary.scene.geometry.localPositions.fill(0,primary.scene.geometry.localPositions.length-3);
invalid.push([primary,/READ_MARGIN_UNSAFE/]);
for(const [source,expected]of invalid){const original=plain(source);let callbacks=0;
 await assert.rejects(C.withPrimaryPredictorAsync(source,()=>{callbacks++;}),expected);
 assert.equal(callbacks,0,'A malformed source never reaches the decision callback');assert.equal(plain(source),original);
}
""")

    def test_primary_predictor_admitted_copy_retains_old_observer_for_custom_scene_copy(self):
        self.run_js(r"""
let source=C.attachTensor(C.createModel(installation(32),vocab,{hidden:4,seed:42}),{rows:3,columns:3});
source=C.writeTensorTile(source,{row:0,column:0,rows:1,columns:1},Int16Array.of(1));C.validateModel(source);
let copyCalls=0,callbacks=0;
Object.defineProperty(source.scene.geometry.pointSpin,'slice',{configurable:true,value:function(...args){
 copyCalls++;const handle=Paged.prepareMemory(source.tensor.memory,G.observeGeometry(source.scene.geometry,source.scene.time).pose,{admitted:true});
 try{Paged.write16(handle,18,1);}finally{Paged.releaseMemory(handle);}
 return Float32Array.prototype.slice.apply(this,args);
}});
await assert.rejects(C.withPrimaryPredictorAsync(source,()=>{callbacks++;}),/TENSOR_PADDING_INVALID/);
assert.equal(copyCalls,1);assert.equal(callbacks,0,'A custom copy hook cannot turn a prior admission into authority for changed padding');
assert.throws(()=>C.validateModel(source),/TENSOR_PADDING_INVALID/,'The exact hostile scene-copy mutation really occurred');
let ordinary=C.attachTensor(C.createModel(installation(32),vocab,{hidden:4,seed:42}),{rows:3,columns:3});
ordinary=C.writeTensorTile(ordinary,{row:0,column:0,rows:1,columns:1},Int16Array.of(1));let everyCalls=0;
Object.defineProperty(ordinary.tensor.memory.pages,'every',{value:()=>{everyCalls++;throw Error('Caller array.every is not a guard intrinsic');}});
await C.withPrimaryPredictorAsync(ordinary,predict=>predict([0,0,1,1]));
assert.equal(everyCalls,0,'Admission eligibility never calls a caller-provided pages.every method');C.validateModel(ordinary);
""")

    def test_guest_learning_view_updates_shared_coordinates_and_preserves_current_cpu_ram_files(self):
        self.run_js(r"""
const core=await countedSnapshotModule(),config={width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2},
 primary=C.createModel(installation(128),vocab,{hidden:8,seed:42}),source=(await C.enableSharedFeaturesAsync((await C.enableCausalLanguageAsync(
 C.attachFactorizedTensor(primary,{rows:2048,columns:64,rank:2}),config)).model)).model,
 image=new Uint8Array(Uint32Array.of(0x00700513,0x02a02023,0x00100073).buffer),guest=C.attachGuest(source,image,{entry:0}),
 original=plain(guest),read=(m,offset,n)=>{const h=Paged.prepareMemory(m.tensor.memory,G.observeGeometry(m.scene.geometry,m.scene.time).pose,{admitted:true});
  try{return Paged.read16Batch(h,Uint32Array.from({length:n},(_,i)=>2*(offset+i)));}finally{Paged.releaseMemory(h);}};
globalThis.__snapshotArchiveChecks=0;
const view=await core.createGuestLearningViewAsync(guest);
assert.equal(globalThis.__snapshotArchiveChecks,0,'Inference/training views must not clone guest RAM or archives');
for(const field of ['memory','machine','files'])assert.equal(Object.hasOwn(view,field),false);
assert.equal(view.schema,C.MODEL_SCHEMA);assert.deepEqual(C.inspect(view).words,C.inspect(source).words);
assert.deepEqual(view.tensor,source.tensor);assert.deepEqual(view.language,source.language);
await C.predictAsync(view,[0,0,1,1]);
const trained=await C.trainAsync(view,data(),{steps:24,learningRate:1,sampleRound:3,preserveWindow:true,validationExecution:'sequential'});
assert.equal(trained.status,'PASS');assert.ok(read(trained.model,view.sharedFeatures.offset,16).some(value=>value!==0));
assert.notDeepEqual(read(trained.model,view.language.offset,258*8),read(view,view.language.offset,258*8),'Real primary SGD reaches the same shared E coordinates');
const current=(await C.runProcessorAsync(guest,{instructions:3,execution:'reference',guestNow:()=>0})).model,
 h=Paged.prepareMemory(current.memory,G.observeGeometry(current.scene.geometry,current.scene.time).pose,{admitted:true});
try{Paged.write32(h,C.FILE_MEMORY_START,0x31534647);Paged.write32(h,C.FILE_MEMORY_START+4,1);Paged.write32(h,C.FILE_MEMORY_START+8,0xa1234567);}finally{Paged.releaseMemory(h);}
current.machine.assetBytes=4;current.machine.assetHash='a'.repeat(64);current.scene.time+=.125;C.validateModel(current);
const before=C.inspect(current),cpuBefore=C.inspectProcessor(current),ramBefore=structuredClone(current.memory),filesBefore=C.detachGuest(current).files,
 snapshot=plain(current),merged=await core.applyGuestLearningUpdateAsync(current,view,trained.model),after=C.inspect(merged.model);
assert.equal(merged.model.scene.time,current.scene.time);assert.deepEqual(C.inspectProcessor(merged.model),cpuBefore);
assert.deepEqual(after.words.slice(after.layout.neuralCells),before.words.slice(before.layout.neuralCells));
assert.deepEqual(merged.model.memory,ramBefore);assert.deepEqual(C.detachGuest(merged.model).files,filesBefore);
assert.deepEqual(merged.model.machine,current.machine);assert.deepEqual(merged.model.tensor,trained.model.tensor);assert.deepEqual(merged.model.language,current.language);
for(const name of ['inputW','hiddenBias','outputW','outputBias'])assert.deepEqual(after[name],C.inspect(trained.model)[name]);
assert.equal(after.steps,C.inspect(trained.model).steps);assert.equal(after.transitions,before.transitions+C.inspect(trained.model).transitions-C.inspect(view).transitions);
assert.deepEqual(merged.description,C.describe(merged.model));assert.equal(plain(current),snapshot);assert.equal(plain(guest),original);
assert.notEqual(merged.model.memory.pages[0].positions.buffer,current.memory.pages[0].positions.buffer);
await assert.rejects(core.applyGuestLearningUpdateAsync(current,view,trained.model),/GUEST_LEARNING_VIEW_INVALID/);
""",timeout=90)

    def test_guest_learning_merge_rejects_stale_forged_replayed_and_revoked_views(self):
        self.run_js(r"""
const base=C.createModel(installation(128),vocab,{hidden:5,seed:42}),factors=C.enableFactorLearning(C.attachFactorizedTensor(base,{rows:128,columns:36,rank:128})),
 source=(await C.enableSharedFeaturesAsync((await C.enableCausalLanguageAsync(factors,{width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2})).model)).model,
 guest=C.attachGuest(source,Uint8Array.of(0x73,0,0x10,0),{entry:0}),view=await C.createGuestLearningViewAsync(guest),
 trained=(await C.trainAsync(view,data(),{steps:3,preserveWindow:true,validationExecution:'sequential'})).model,
 original=[guest,view,trained].map(plain),reject=p=>assert.rejects(C.applyGuestLearningUpdateAsync(guest,view,p),/PRIMARY_UPDATE_STALE|GUEST_LEARNING_STALE|SHARED_PRIMARY_CHANGED/);
await assert.rejects(C.applyGuestLearningUpdateAsync(guest,C.cloneModel(view),trained),/GUEST_LEARNING_VIEW_INVALID/);
const forged=C.cloneModel(trained);forged.language.seed++;await reject(forged);
const foreign=C.cloneModel(trained),handle=Paged.prepareMemory(foreign.tensor.memory,G.observeGeometry(foreign.scene.geometry,foreign.scene.time).pose,{admitted:true});
try{Paged.write16(handle,2*(view.language.offset+258*8),77);}finally{Paged.releaseMemory(handle);}await reject(foreign);
const filler=C.editPoint(trained,trained.scene.geometry.count-1,[.3,.3,.3]);await reject(filler);
const stale=(await C.trainAsync(guest,data(),{steps:1,validationExecution:'sequential'})).model;
await assert.rejects(C.applyGuestLearningUpdateAsync(stale,view,trained),/GUEST_LEARNING_STALE/);
let checks=0;await assert.rejects(C.applyGuestLearningUpdateAsync(guest,view,trained,{shouldCancel:()=>++checks>2}),/CANCELLED/);
assert.deepEqual([guest,view,trained].map(plain),original);
const merged=await C.applyGuestLearningUpdateAsync(guest,view,trained);assert.equal(C.inspect(merged.model).steps,3);
assert.deepEqual(C.inspectProcessor(merged.model),C.inspectProcessor(guest));assert.deepEqual(merged.model.tensor,trained.tensor);
const revoked=await C.createGuestLearningViewAsync(guest);assert.equal(C.releaseGuestLearningView(revoked),true);assert.equal(C.releaseGuestLearningView(revoked),false);
await assert.rejects(C.applyGuestLearningUpdateAsync(guest,revoked,trained),/GUEST_LEARNING_VIEW_INVALID/);
const modified=await C.createGuestLearningViewAsync(guest);modified.language.seed++;
await assert.rejects(C.applyGuestLearningUpdateAsync(guest,modified,trained),/GUEST_LEARNING_STALE/);C.releaseGuestLearningView(modified);
""",timeout=90)

    def test_guest_decision_callbacks_validate_and_interpreted_execution_rejects_before_work(self):
        self.run_js(r"""
const guest=C.attachGuest(C.createModel(installation(32),vocab,{hidden:4,seed:42}),Uint8Array.of(0x73,0,0x10,0),{entry:0}),original=plain(guest);
for(const onDecision of [true,1,{},'yes'])await assert.rejects(C.runProcessorAsync(guest,{onDecision}),/CALLBACK_INVALID/);
let checks=0;await assert.rejects(C.runProcessorAsync(guest,{execution:'reference',onDecision:()=>{},shouldCancel:()=>{checks++;return false;}}),/GUEST_DECISION_UNSUPPORTED/);
assert.equal(checks,0);assert.throws(()=>C.stepProcessor(guest,{onDecision:()=>{}}),/GUEST_DECISION_UNSUPPORTED/);assert.equal(plain(guest),original);
""")

    def test_primary_update_preserves_newer_generic_decoder_growth_anchors_and_independent_inputs(self):
        self.run_js(r"""
const base=await primaryUpdateFixture(),primary=(await C.trainAsync(base,data(),{steps:2,preserveWindow:true,validationExecution:'sequential'})).model,
 current=await primaryUpdateHead(base),inputs=[base,primary,current],original=inputs.map(plain),
 actual=await C.applyPrimaryUpdateAsync(base,primary,current);
assert.equal(current.language.steps,8);assert.equal(current.language.ffn,base.language.ffn+1);
assert.deepEqual(C.inspect(actual.model).words,C.inspect(primary).words);
assert.deepEqual(actual.model.tensor,current.tensor);assert.deepEqual(actual.model.language,current.language);
assert.deepEqual(actual.description,C.describe(actual.model));assert.notDeepEqual(actual.model.tensor,base.tensor);
assert.notEqual(actual.model.scene.geometry.localPositions.buffer,primary.scene.geometry.localPositions.buffer);
assert.notEqual(actual.model.tensor.memory.pages[0].cells.buffer,current.tensor.memory.pages[0].cells.buffer);
actual.model.scene.geometry.localPositions.fill(NaN);actual.model.tensor.memory.pages[0].cells.fill(0);
assert.deepEqual(inputs.map(plain),original,'a public composed snapshot owns its arrays');
""")

    def test_primary_update_projects_bound_coefficients_without_overwriting_shared_halfword_or_latest_ai(self):
        self.run_js(r"""
const base=await primaryUpdateFixture({bound:true,hidden:5}),
 primary=(await C.trainAsync(base,data(),{steps:3,preserveWindow:true,validationExecution:'sequential'})).model,
 current=await primaryUpdateHead(base),before=[base,primary,current].map(plain),
 actual=await C.applyPrimaryUpdateAsync(base,primary,current),neighbor={row:0,column:128,rows:1,columns:1};
assert.deepEqual(C.inspect(actual.model).words,C.inspect(primary).words);
assert.deepEqual(actual.model.language,current.language);assert.deepEqual(actual.description,C.describe(actual.model));
assert.equal(C.assertTensorLearningDelta(current,actual.model),true);
assert.deepEqual(C.readTensorFactorTile(actual.model,'left',neighbor),Int16Array.of(71));
assert.notDeepEqual(C.readTensorFactorTile(primary,'left',{row:1,column:0,rows:1,columns:1}),
 C.readTensorFactorTile(base,'left',{row:1,column:0,rows:1,columns:1}),'the other half of the same packed word really learned');
const latestLanguage=await C.generateCausalLanguageAsync(current,'a',{maxTokens:3}),
 composedLanguage=await C.generateCausalLanguageAsync(actual.model,'a',{maxTokens:3});
assert.deepEqual(composedLanguage.tokens,latestLanguage.tokens);
assert.deepEqual([base,primary,current].map(plain),before);
""")

    def test_primary_update_supports_real_matched_primary_growth_and_same_pose_larger_scene(self):
        self.run_js(r"""
for(const bound of [false,true]){
 const base=await primaryUpdateFixture({bound,context:16}),d=data(),
  adapt=s=>({...s,context:16,contexts:Uint16Array.from(Array.from({length:s.count},(_,i)=>[...Array(12).fill(0),...s.contexts.slice(i*4,(i+1)*4)]).flat())});
 d.context=16;for(const name of ['train','validation','test'])d[name]=adapt(d[name]);
 const larger=installation(96,base.scene.time);
 for(const name of ['centers','frames','orientations','cloudSpin','cloudOrbit'])larger.geometry[name]=base.scene.geometry[name].slice();
 for(const name of ['centerCloud','normalizationScale','phaseBits','epoch'])larger.geometry[name]=base.scene.geometry[name];
 const trained=await C.growCandidateAsync(base,d,{steps:32,add:1,learningRate:.1,preserveWindow:true,scene:larger,validationExecution:'sequential'});
 assert.equal(trained.status,'PASS');assert.equal(trained.matched,true);assert.equal(trained.accepted,true);
 assert.equal(trained.model.hidden,5);assert.ok(trained.model.scene.geometry.count>base.scene.geometry.count);
 const current=await primaryUpdateHead(base),actual=await C.applyPrimaryUpdateAsync(base,trained.model,current);
 assert.equal(actual.model.hidden,5);assert.equal(actual.model.scene.geometry.count,larger.geometry.count);
 assert.deepEqual(C.inspect(actual.model).words,C.inspect(trained.model).words);assert.deepEqual(actual.model.language,current.language);
 if(bound)assert.equal(C.assertTensorLearningDelta(current,actual.model,{growthWidth:5}),true);
 else assert.deepEqual(actual.model.tensor,current.tensor);
 assert.deepEqual(actual.description,C.describe(actual.model));
}
""",timeout=90)

    def test_primary_update_rejects_stale_primary_frames_files_configuration_and_foreign_payloads(self):
        self.run_js(r"""
const base=await primaryUpdateFixture({archive:true}),primary=(await C.trainAsync(base,data(),{steps:1,validationExecution:'sequential'})).model,
 current=await primaryUpdateHead(base),original=[base,primary,current].map(plain),
 stale=async(p,h)=>assert.rejects(C.applyPrimaryUpdateAsync(base,p,h),/GEOMETRIC_PRIMARY_UPDATE_STALE/);
await stale(primary,(await C.trainAsync(current,data(),{steps:1,validationExecution:'sequential'})).model);
const frame=C.cloneModel(current);frame.scene.time+=.1;await stale(primary,frame);
const files=C.cloneModel(current),memory=Paged.prepareMemory(files.files,G.observeGeometry(files.scene.geometry,files.scene.time).pose,{admitted:true});
try{Paged.write32(memory,C.FILE_MEMORY_START+8,17);}finally{Paged.releaseMemory(memory);}
await stale(primary,files);
const config=C.cloneModel(current);config.language.seed++;await stale(primary,config);
const payload=C.cloneModel(primary);payload.language.knowledgeAnchors.language=8;await stale(payload,current);
const unrelated=C.writeTensorFactorTile(primary,'left',{row:0,column:0,rows:1,columns:1},Int16Array.of(99));await stale(unrelated,current);
const foreignHead=C.writeTensorFactorTile(current,'left',{row:0,column:0,rows:1,columns:1},Int16Array.of(99));await stale(primary,foreignHead);
const shrunk=C.createModel(base.scene,vocab,{hidden:4,seed:42});await stale(shrunk,current);
const bound=await primaryUpdateFixture({bound:true,hidden:5}),boundTrial=(await C.trainAsync(bound,data(),{steps:1,validationExecution:'sequential'})).model,
 boundHead=C.writeTensorFactorTile(bound,'left',{row:1,column:0,rows:1,columns:1},Int16Array.of(99));
await assert.rejects(C.applyPrimaryUpdateAsync(bound,boundTrial,boundHead),/GEOMETRIC_PRIMARY_UPDATE_STALE/);
assert.deepEqual([base,primary,current].map(plain),original);
""",timeout=90)

    def test_primary_update_captures_before_callbacks_rejects_aliases_and_cancels_without_effect(self):
        self.run_js(r"""
const base=await primaryUpdateFixture({archive:true}),primary=(await C.trainAsync(base,data(),{steps:1,validationExecution:'sequential'})).model,
 current=await primaryUpdateHead(base),expected=await C.applyPrimaryUpdateAsync(base,primary,current);
let callbacks=0;
const actual=await C.applyPrimaryUpdateAsync(base,primary,current,{shouldCancel(){if(++callbacks===1){
 for(const value of [base,primary,current]){value.scene.geometry.localPositions.fill(NaN);value.files.pages[0].positions.fill(NaN);
  value.tensor.memory.pages[0].cells.fill(0);value.language.seed=0;}}
 return false;}});
assert.ok(callbacks>1);assert.deepEqual(actual,expected,'all source bytes precede the first callback');
const fresh=await primaryUpdateFixture({bound:true}),trial=(await C.trainAsync(fresh,data(),{steps:1,validationExecution:'sequential'})).model,
 original=[fresh,trial].map(plain);let checks=0;
await assert.rejects(C.applyPrimaryUpdateAsync(fresh,trial,fresh,{shouldCancel:()=>++checks>4}),/GEOMETRIC_CANCELLED/);
assert.deepEqual([fresh,trial].map(plain),original);
const same=await C.applyPrimaryUpdateAsync(fresh,trial,fresh);assert.deepEqual(C.inspect(same.model).words,C.inspect(trial).words);
const alias=C.cloneModel(trial);alias.scene.geometry.pointSpin=alias.scene.geometry.localPositions;
await assert.rejects(C.applyPrimaryUpdateAsync(fresh,alias,fresh),/ALIAS/);
await assert.rejects(C.applyPrimaryUpdateAsync(fresh,trial,fresh,{shouldCancel:1}),/GEOMETRIC_CALLBACK_INVALID/);
""",timeout=90)

    def test_async_train_owner_captures_before_callbacks_exports_independent_buffers_and_reports_validated_updates(self):
        self.run_js(r"""
const tensor=C.attachFactorizedTensor(archiveModel(),{rows:8192,columns:34,rank:2}),
 original=(await C.enableCausalLanguageAsync(tensor,{width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2})).model,
 expected=C.cloneModel(original);let mutated=false;
const owner=await C.createOwnedExecutionAsync(original,{shouldCancel(){if(!mutated){mutated=true;
 original.scene.geometry.localPositions.fill(NaN);original.files.pages[0].positions.fill(NaN);
 original.tensor.memory.pages[0].cells.fill(0);original.language.seed=0;}return false;}});
try{
 assert.deepEqual(C.snapshotOwnedExecution(owner),expected);assert.deepEqual(C.describeOwnedExecution(owner),C.describe(expected));
 const leaked=C.snapshotOwnedExecution(owner),report=C.describeOwnedExecution(owner);
 leaked.tensor.memory.pages[0].cells.fill(0);leaked.files.pages[0].positions.fill(NaN);leaked.scene.geometry.localPositions.fill(NaN);
 report.language.steps=999;report.memoryUsage.usedWords=999;
 assert.deepEqual(C.snapshotOwnedExecution(owner),expected);assert.deepEqual(C.describeOwnedExecution(owner),C.describe(expected));
 const work=C.runOwnedExecutionAsync(owner,'train',data(),{steps:2,validationExecution:'sequential'});
 assert.throws(()=>C.describeOwnedExecution(owner),/BUSY/);await work;
 const candidate=C.snapshotOwnedExecution(owner,{candidate:true}),pending=C.describeOwnedExecution(owner,{candidate:true});
 assert.deepEqual(pending,C.describe(candidate));assert.equal(pending.steps,2);assert.equal(C.describeOwnedExecution(owner).steps,0);
 C.settleOwnedExecution(owner,true);assert.deepEqual(C.describeOwnedExecution(owner),pending);
 assert.deepEqual(C.snapshotOwnedExecution(owner),candidate);
}finally{C.releaseOwnedExecution(owner);}
assert.throws(()=>C.describeOwnedExecution(owner),/OWNED_EXECUTION_INVALID/);
await assert.rejects(C.createOwnedExecutionAsync(expected,{shouldCancel:()=>true}),/CANCELLED/);
const alias=C.cloneModel(expected);alias.scene.geometry.pointSpin=alias.scene.geometry.localPositions;
await assert.rejects(C.createOwnedExecutionAsync(alias),/ALIAS/);
""")

    def test_generic_tensor_witness_matches_all_bytes_pose_and_metadata_then_falls_back_on_changed_or_invalid_data(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 factorURL=new URL('./RelationCloudFactorizedGeometry.js',url).href,
 shim='import * as actual from '+JSON.stringify(factorURL)+';export * from '+JSON.stringify(factorURL)+';'
  +'export async function cloneMatrixAsync(...args){globalThis.__tensorAdmissionClones++;return actual.cloneMatrixAsync(...args);}',
 shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
let code=await readFile(url,'utf8');code=code.replace("import * as FactorizedTensor from './RelationCloudFactorizedGeometry.js';",'import * as FactorizedTensor from '+JSON.stringify(shimURL)+';')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const owned=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64')),
 source=(await C.enableCausalLanguageAsync(C.attachFactorizedTensor(archiveModel(),{rows:8192,columns:34,rank:2}),
  {width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2})).model;
globalThis.__tensorAdmissionClones=0;let handle=null;
try{
 handle=await owned.createOwnedExecutionAsync(source);assert.equal(__tensorAdmissionClones,1);
 const baseline=owned.snapshotOwnedExecution(handle),report=owned.describeOwnedExecution(handle);
 assert.equal(__tensorAdmissionClones,1,'proven private exports/reports do not repeat tensor admission');
 assert.deepEqual(baseline,source);assert.deepEqual(report,C.describe(source));
 const trained=await C.trainAsync(source,data(),{steps:2,validationExecution:'sequential'}),
  admitted=await owned.admitOwnedSnapshotAsync(handle,trained.model);
 assert.equal(__tensorAdmissionClones,1);assert.deepEqual(admitted.model,trained.model);assert.deepEqual(admitted.description,C.describe(trained.model));
 const updated=C.writeTensorFactorTile(trained.model,'left',{row:64,column:0,rows:1,columns:1},Int16Array.of(71));
 await owned.admitOwnedSnapshotAsync(handle,updated);assert.equal(__tensorAdmissionClones,2,'a newer decoder cannot borrow an old archive witness');
 const moved=C.cloneModel(trained.model);moved.scene.time+=.1;
 await owned.admitOwnedSnapshotAsync(handle,moved);assert.equal(__tensorAdmissionClones,3,'changed pose requires the full tensor observer');
 const language=C.cloneModel(trained.model);language.language.seed++;
 const languageAdmitted=await owned.admitOwnedSnapshotAsync(handle,language);
 assert.equal(languageAdmitted.description.language.seed,language.language.seed);assert.equal(owned.describeOwnedExecution(handle).language.seed,source.language.seed);
 const late=C.cloneModel(trained.model),expectedLate=C.cloneModel(late);let calls=0;
 const captured=await owned.admitOwnedSnapshotAsync(handle,late,{shouldCancel:()=>{
  if(++calls===4){late.tensor.memory.pages[0].cells.fill(0);late.files.pages[0].positions.fill(NaN);
   late.scene.geometry.localPositions.fill(NaN);late.language.seed=0;}return false;}});
 assert.ok(calls>=4);assert.deepEqual(captured.model,expectedLate,'all incoming immutable bytes are owned before the admission yield');
 let checks=0;
 await assert.rejects(owned.admitOwnedSnapshotAsync(handle,trained.model,{shouldCancel:()=>++checks>3}),/CANCELLED/);
 assert.deepEqual(owned.snapshotOwnedExecution(handle),source);
}finally{if(handle)owned.releaseOwnedExecution(handle);delete globalThis.__tensorAdmissionClones;}
const small=C.attachFactorizedTensor(archiveModel(),{rows:65,columns:34,rank:1}),witness=await C.createOwnedExecutionAsync(small),bad=C.cloneModel(small),
 memory=Paged.prepareMemory(bad.tensor.memory,G.observeGeometry(bad.scene.geometry,bad.scene.time).pose,{admitted:true});
try{Paged.write16(memory,bad.tensor.memory.byteLength-2,7);}finally{Paged.releaseMemory(memory);}
try{
 const failure=async fn=>{try{await fn();return null;}catch(error){return error.message;}},
  ordinary=await failure(()=>C.admitModelAsync(bad)),reused=await failure(()=>C.admitOwnedSnapshotAsync(witness,bad));
 assert.ok(ordinary?.includes('PADDING_INVALID'));assert.equal(reused,ordinary,'failed reuse preserves the full admission failure');
}finally{C.releaseOwnedExecution(witness);}
""")

    def test_owned_execution_preserves_fourteen_page_model_rollback_growth_and_mutable_callers(self):
        self.run_js(r"""
const source=archiveModel(),owner=C.createOwnedExecution(source),base=C.snapshotOwnedExecution(owner),d=data(),
 opts={steps:2,learningRate:.1,sampleRound:2,preserveWindow:true,validationExecution:'sequential'},
 compare=(actual,expected)=>{
  for(const key of ['status','metricsComplete','updates','before','after','history','trainingFeedback','transitions','evaluationTransitions','executedTransitions'])assert.deepEqual(actual[key],expected[key],key);
 };
try{
 // The caller and every exported buffer remain independent of private state.
 source.scene.geometry.localPositions.fill(NaN);source.files.pages[13].positions.fill(NaN);source.vocab.reverse();
 const expected=await C.trainAsync(base,d,opts),receipt=await C.runOwnedExecutionAsync(owner,'train',d,opts),candidate=C.snapshotOwnedExecution(owner,{candidate:true});
 assert.equal(Object.hasOwn(receipt,'model'),false);compare(receipt,expected);assert.deepEqual(candidate,expected.model);
 await assert.rejects(C.runOwnedExecutionAsync(owner,'train',d,opts),/OWNED_EXECUTION_BUSY/);
 candidate.files.pages[0].positions.fill(NaN);candidate.scene.geometry.localPositions.fill(NaN);receipt.before.loss=999;
 C.settleOwnedExecution(owner,false);assert.deepEqual(C.snapshotOwnedExecution(owner),base);
 compare(await C.runOwnedExecutionAsync(owner,'train',d,opts),expected);C.settleOwnedExecution(owner,true);
 assert.deepEqual(C.snapshotOwnedExecution(owner),expected.model);assert.throws(()=>C.snapshotOwnedExecution(owner,{candidate:true}),/CANDIDATE_MISSING/);
 const growOpts={...opts,steps:1,add:4,scene:installation(64,1.75)},
  wanted=await C.growCandidateAsync(expected.model,d,growOpts),grown=await C.runOwnedExecutionAsync(owner,'grow',d,growOpts);
 compare(grown,wanted);assert.deepEqual(C.snapshotOwnedExecution(owner,{candidate:true}),wanted.model);
 C.settleOwnedExecution(owner,false);assert.deepEqual(C.snapshotOwnedExecution(owner),expected.model);
 const continuation=await C.trainAsync(expected.model,d,opts);
 compare(await C.runOwnedExecutionAsync(owner,'train',d,opts),continuation);C.settleOwnedExecution(owner,true);
 assert.deepEqual(C.snapshotOwnedExecution(owner),continuation.model);
 // Independent checkpoint validation still covers every archive coordinate.
 const exported=C.snapshotOwnedExecution(owner);C.validateModel(exported);exported.files.pages[13].positions[0]=NaN;
 assert.throws(()=>C.validateModel(exported),/PAGED_PAGE_POSITION_INVALID/);C.validateModel(C.snapshotOwnedExecution(owner));
}finally{assert.equal(C.releaseOwnedExecution(owner),true);}
assert.equal(C.releaseOwnedExecution(owner),false);assert.throws(()=>C.snapshotOwnedExecution(owner),/OWNED_EXECUTION_INVALID/);
""")

    def test_owned_archive_admission_and_copy_lifetime_are_private_and_pose_bound(self):
        self.run_js(r"""
// Count full archive admission/copies in an otherwise identical production
// module loaded only in RAM. This verifies removed work without CPU timing.
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);
let source=await readFile(url,'utf8');const anchor='export function validateFiles(files,{pose,full=true}={}){';
assert.ok(source.includes(anchor));source=source.replace(anchor,anchor+'if(full)globalThis.__ggOwnedAdmissions++;');
source=source.replaceAll('Paged.cloneMemory(','countArchiveClone(');
source+='\nfunction countArchiveClone(memory,opts){if(memory.byteLength===FILE_MEMORY_START+FILE_MEMORY_BYTES)globalThis.__ggOwnedClones++;return Paged.cloneMemory(memory,opts);}\n';
source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
globalThis.__ggOwnedAdmissions=0;globalThis.__ggOwnedClones=0;
const core=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),base=archiveModel(core),owner=core.createOwnedExecution(base),
 opts={steps:1,preserveWindow:true,validationExecution:'sequential'};
try{
 globalThis.__ggOwnedAdmissions=0;globalThis.__ggOwnedClones=0;
 await core.runOwnedExecutionAsync(owner,'train',data(),opts);
 assert.equal(globalThis.__ggOwnedAdmissions,0,'Unchanged private pages were readmitted');
 assert.equal(globalThis.__ggOwnedClones,0,'Private training/evaluation copied the unchanged archive');
 const candidate=core.snapshotOwnedExecution(owner,{candidate:true});assert.equal(globalThis.__ggOwnedClones,1,'Transport must own an independent archive copy');
 assert.equal(globalThis.__ggOwnedAdmissions,0);core.settleOwnedExecution(owner,true);
 core.validateModel(candidate);assert.equal(globalThis.__ggOwnedAdmissions,1,'Public snapshots must receive full admission');
 globalThis.__ggOwnedAdmissions=0;globalThis.__ggOwnedClones=0;
 await core.runOwnedExecutionAsync(owner,'grow',data(),{...opts,add:4,scene:installation(64,1.75)});
 assert.ok(globalThis.__ggOwnedAdmissions>0,'A changed archive pose must receive full admission');
 assert.equal(globalThis.__ggOwnedClones,0);core.settleOwnedExecution(owner,false);
 globalThis.__ggOwnedAdmissions=0;
 await core.runOwnedExecutionAsync(owner,'train',data(),opts);core.settleOwnedExecution(owner,false);
 assert.equal(globalThis.__ggOwnedAdmissions,0,'Rejected growth must preserve the base pose certificate');
 // Marker-shaped caller options do not grant ownership to mutable models.
 globalThis.__ggOwnedAdmissions=0;await core.trainAsync(base,data(),{...opts,ownedExecution:owner,admitted:true});
 assert.ok(globalThis.__ggOwnedAdmissions>0);assert.ok(globalThis.__ggOwnedClones>0);
}finally{core.releaseOwnedExecution(owner);delete globalThis.__ggOwnedAdmissions;delete globalThis.__ggOwnedClones;}
""")

    def test_owned_execution_guard_budget_cancel_and_entry_dataset_snapshot_are_atomic(self):
        self.run_js(r"""
const owner=C.createOwnedExecution(archiveModel()),base=C.snapshotOwnedExecution(owner),opts={steps:2,validationExecution:'sequential'};
try{
 let cancel=false;await assert.rejects(C.runOwnedExecutionAsync(owner,'train',data(),{...opts,
  shouldCancel:()=>cancel,onProgress:()=>{cancel=true;}}),/GEOMETRIC_CANCELLED/);
 assert.deepEqual(C.snapshotOwnedExecution(owner),base);
 let time=0;const partial=await C.runOwnedExecutionAsync(owner,'train',data(),{...opts,budgetMs:10,now:()=>time,
  onScoreProgress:event=>{if(event.phase==='after')time=10;}});
 assert.equal(partial.status,'BUDGET');assert.equal(partial.metricsComplete,false);
 assert.throws(()=>C.settleOwnedExecution(owner,true),/CANDIDATE_INCOMPLETE/);C.settleOwnedExecution(owner,false);
 assert.deepEqual(C.snapshotOwnedExecution(owner),base);
 await assert.rejects(C.runOwnedExecutionAsync(owner,'train',data(),{...opts,shouldCancel:1}),/CALLBACK_INVALID/);
 const mutable=data(),expected=await C.trainAsync(base,data(),opts);let changed=false;
 const pending=C.runOwnedExecutionAsync(owner,'train',mutable,{...opts,onScoreProgress:()=>{
  if(!changed){changed=true;mutable.train.contexts.fill(65000);mutable.validation.targets.fill(65000);}
 }});
 assert.throws(()=>C.snapshotOwnedExecution(owner),/EXECUTION_BUSY/);
 await assert.rejects(C.runOwnedExecutionAsync(owner,'train',data(),opts),/EXECUTION_BUSY/);
 await pending;assert.deepEqual(C.snapshotOwnedExecution(owner,{candidate:true}),expected.model);C.settleOwnedExecution(owner,true);
 const running=C.runOwnedExecutionAsync(owner,'train',data(),opts);C.releaseOwnedExecution(owner);
 await assert.rejects(running,/GEOMETRIC_CANCELLED/);assert.throws(()=>C.snapshotOwnedExecution(owner),/EXECUTION_INVALID/);
}finally{C.releaseOwnedExecution(owner);}
""")

    def test_async_admission_description_matches_strict_public_description_for_all_model_kinds(self):
        self.run_js(r"""
const plainModel=C.createModel(installation(32),vocab,{hidden:4,seed:42}),archive=archiveModel(),
 guest=C.attachGuest(archive,Uint8Array.of(0x73,0,0x10,0),{entry:0});
for(const source of [plainModel,C.createLegacyModel(installation(32),vocab,{hidden:4,seed:42}),
 C.attachProgram(plainModel,Uint32Array.of(0x00100073),{ramBytes:256}),archive,guest]){
 const before=plain(source),expected=C.describe(source),admitted=await C.admitModelAsync(source);
 assert.deepEqual(admitted.model,source);assert.deepEqual(admitted.description,expected);assert.equal(plain(source),before);
 assert.notEqual(admitted.model,source);assert.notEqual(admitted.model.scene.geometry.localPositions,source.scene.geometry.localPositions);
 if(source.files)for(let i=0;i<14;i++)assert.notEqual(admitted.model.files.pages[i].positions,source.files.pages[i].positions);
 if(source.memory)for(let i=0;i<source.memory.pages.length;i++)assert.notEqual(admitted.model.memory.pages[i].positions,source.memory.pages[i].positions);
 admitted.description.memoryUsage.usedBits=0;assert.deepEqual(C.describe(admitted.model),expected);
 assert.deepEqual(await C.cloneModelAsync(source),source);
}
""")

    def test_scoped_publication_reads_checked_registers_but_exports_exact_complete_scenes_and_cpu_counters(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),anchor="readPhase(m,'PUBLICATION',registers)";
let text=await readFile(url,'utf8');assert.ok(text.includes(anchor));
text=text.replace('function readPhase(m,key,reads,writes=[]){',"function readPhase(m,key,reads,writes=[]){if(key==='PUBLICATION')globalThis.__publicationWords.push(reads.reduce((sum,key)=>sum+layout(m).segments[key].length,0));")
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const load=body=>import('data:text/javascript;base64,'+Buffer.from(body).toString('base64')),
 current=await load(text),previous=await load(text.replace(anchor,"readPhase(m,'PUBLICATION',Object.keys(owner.layout.segments))")),
 wide=Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),base=C.createModel(installation(576),wide,{hidden:64,seed:42}),
 program=Uint32Array.from('00100093 00d00113 00000513 10000193 00150533 00a1a023 0001a203 00108093 fe20c8e3 00100073'.split(' '),x=>parseInt(x,16)),
 machine=C.attachProgram(base,program,{ramBytes:4096}),d={...data(),vocab:wide};
async function run(core,model,processor=false,execution='prepared'){
 let time=0;const frames=[];globalThis.__publicationWords=[];
 const opts={yieldEvery:1,execution,now:()=>time,onGeometryPhase:event=>{
  const observed={...model,scene:event.scene};C.validateModel(observed);
  if(event.processor){const cpu=C.inspectProcessor(observed);for(const [key,value]of Object.entries(event.processor))assert.deepEqual(value,cpu[key]);}
  frames.push(structuredClone(event));for(const key of S.GEOMETRY_ARRAY_FIELDS)event.scene.geometry[key].fill(NaN);
 }};
 const result=processor?await core.runProcessorAsync(model,{...opts,instructions:64,onProgress:()=>{time+=10;}})
  :await core.trainAsync(model,d,{...opts,steps:3,preserveWindow:true,validationExecution:'sequential',onPhase:()=>{time+=10;},onScoreProgress:()=>{time+=10;}});
 return {result,frames,reads:[...globalThis.__publicationWords]};
}
try{
 for(const [model,processor]of [[base,false],[machine,false],[machine,true]]){
  const before=plain(model),a=await run(current,model,processor),b=await run(previous,model,processor);
  assert.ok(a.frames.length>0);assert.deepEqual(a.frames,b.frames,'The entire coordinate scene and every reported counter must match the full publication reader');
  assert.ok(a.reads.every(value=>value<C.requiredWords(model.hidden,model.vocab.length,model.machine,model.context)/10),'Large models should observe the checked registers rather than decode weights/RAM again');
  assert.ok(b.reads.every(value=>value===C.requiredWords(model.hidden,model.vocab.length,model.machine,model.context)));
  for(const key of processor?['model','status','stopReason','processor','retiredInstructions','attemptedInstructions']:['model','status','updates','history','before','after','transitions','evaluationTransitions','executedTransitions'])assert.deepEqual(a.result[key],b.result[key],key);
  assert.equal(plain(model),before);
 }
 const reference=await run(current,base,false,'reference');assert.equal(reference.reads.length,0,'Public reference publication keeps its unscoped full observer');
 assert.deepEqual(reference.result.model,(await run(previous,base,false,'reference')).result.model);
}finally{delete globalThis.__publicationWords;}
""")

    def test_owned_address_templates_reuse_only_two_shapes_with_fresh_pose_and_exact_models(self):
        self.run_js(r"""
globalThis.__snapshotArchiveChecks=globalThis.__snapshotPrimaryChecks=globalThis.__rawAddressScopes=globalThis.__reusedAddressScopes=0;globalThis.__retainedAddresses=new Set();
const core=await countedSnapshotModule({countAddresses:true}),source=archiveModel(core),owner=core.createOwnedExecution(source),base=core.snapshotOwnedExecution(owner),d=data(),
 opts={steps:1,preserveWindow:true,sampleRound:2,validationExecution:'sequential'},baseBytes=core.ownedExecutionArrayBytes(owner),reset=()=>{globalThis.__rawAddressScopes=globalThis.__reusedAddressScopes=0;};
try{
 const expected=await C.trainAsync(base,d,opts);reset();await core.runOwnedExecutionAsync(owner,'train',d,opts);
 assert.deepEqual(core.snapshotOwnedExecution(owner,{candidate:true}),expected.model);core.settleOwnedExecution(owner,false);
 assert.ok(globalThis.__rawAddressScopes>0&&globalThis.__retainedAddresses.size>0);
 const retainedBytes=[...globalThis.__retainedAddresses].reduce((sum,token)=>sum+V.wordScopeAddressBytes(token),0),warmBytes=core.ownedExecutionArrayBytes(owner);
 assert.equal(warmBytes,baseBytes+retainedBytes,'Every retained typed address buffer must be included exactly once');
 reset();await core.runOwnedExecutionAsync(owner,'train',d,opts);core.settleOwnedExecution(owner,false);
 assert.equal(globalThis.__rawAddressScopes,0,'A warm owner must reuse indices and address compilation');assert.ok(globalThis.__reusedAddressScopes>0);
 assert.equal(core.ownedExecutionArrayBytes(owner),warmBytes);
 async function grow(add,extra={}){
  const wanted=await C.growCandidateAsync(base,d,{...opts,add,...extra});reset();const receipt=await core.runOwnedExecutionAsync(owner,'grow',d,{...opts,add,...extra});
  assert.deepEqual(core.snapshotOwnedExecution(owner,{candidate:true}),wanted.model);
  for(const key of ['updates','before','after','history','transitions','evaluationTransitions','executedTransitions','candidate','control','matched','accepted'])assert.deepEqual(receipt[key],wanted[key],key);
  core.settleOwnedExecution(owner,false);return {raw:globalThis.__rawAddressScopes,reused:globalThis.__reusedAddressScopes,bytes:core.ownedExecutionArrayBytes(owner)};
 }
 assert.ok((await grow(1)).raw>0);const two=await grow(2);assert.ok(two.raw>0);
 const evicted=await grow(1);assert.ok(evicted.raw>0,'The third shape must have evicted the older candidate metadata');
 const warm=await grow(1);assert.equal(warm.raw,0);assert.equal(warm.bytes,evicted.bytes);
 const moved=await grow(1,{scene:installation(32,1.75)});
 assert.equal(moved.raw,0,'Address-only templates may cross pose while each fresh plan independently admits the new inverse');assert.ok(moved.reused>0);
 reset();await core.trainAsync(base,d,{...opts,ownedExecution:owner,admitted:true});
 assert.ok(globalThis.__rawAddressScopes>0);assert.equal(globalThis.__reusedAddressScopes,0,'Caller flags cannot borrow a private owner cache');
 assert.deepEqual(core.snapshotOwnedExecution(owner),base);
}finally{core.releaseOwnedExecution(owner);}
const replacement=core.createOwnedExecution(base);reset();
try{await core.runOwnedExecutionAsync(replacement,'train',d,opts);assert.ok(globalThis.__rawAddressScopes>0,'A new owner cannot inherit released metadata');core.settleOwnedExecution(replacement,false);}
finally{core.releaseOwnedExecution(replacement);delete globalThis.__snapshotArchiveChecks;delete globalThis.__snapshotPrimaryChecks;delete globalThis.__rawAddressScopes;delete globalThis.__reusedAddressScopes;delete globalThis.__retainedAddresses;}
assert.throws(()=>core.ownedExecutionArrayBytes(owner),/EXECUTION_INVALID/);
""")

    def test_owned_prepared_source_and_validated_terminal_skip_only_duplicate_reads_and_keep_public_checks(self):
        self.run_js(r"""
globalThis.__snapshotArchiveChecks=0;globalThis.__snapshotPrimaryChecks=0;globalThis.__ownedPreparedPlans=0;
const core=await countedSnapshotModule({countPlans:true}),source=archiveModel(core),owner=core.createOwnedExecution(source),base=core.snapshotOwnedExecution(owner),d=data(),
 opts={steps:3,preserveWindow:true,sampleRound:2,validationExecution:'sequential'},expected=await C.trainAsync(base,d,opts);
try{
 globalThis.__snapshotPrimaryChecks=globalThis.__ownedPreparedPlans=0;
 const receipt=await core.runOwnedExecutionAsync(owner,'train',d,{...opts,onGeometryPhase:event=>{
  event.scene.geometry.localPositions.fill(NaN);source.scene.geometry.localPositions.fill(NaN);source.files.pages[13].positions.fill(NaN);
 }});
 assert.equal(globalThis.__snapshotPrimaryChecks,1,'Prepared private source needs the full terminal check, not an extra source clone decode');
 assert.equal(globalThis.__ownedPreparedPlans,3,'Train and both local score copies still freshly admit their complete geometric plans');
 globalThis.__snapshotPrimaryChecks=0;const actual=core.snapshotOwnedExecution(owner,{candidate:true});
 assert.equal(globalThis.__snapshotPrimaryChecks,0,'The private validated pending model must not be decoded a second time for export');
 assert.deepEqual(actual,expected.model);
 for(const key of ['status','metricsComplete','updates','history','before','after','trainingFeedback','transitions','evaluationTransitions','executedTransitions'])assert.deepEqual(receipt[key],expected[key],key);
 receipt.history[0].loss=999;actual.scene.geometry.localPositions.fill(NaN);actual.files.pages[13].positions.fill(NaN);
 assert.deepEqual(core.snapshotOwnedExecution(owner,{candidate:true}),expected.model,'Mutable exports must not invalidate or change the protected candidate');
 globalThis.__snapshotPrimaryChecks=0;const publicExport=core.snapshotOwnedExecution(owner,{candidate:true});core.validateModel(publicExport);
 assert.equal(globalThis.__snapshotPrimaryChecks,1,'Public validation stays full');
 publicExport.files.pages[13].positions[0]=NaN;assert.throws(()=>core.validateModel(publicExport),/PAGED_PAGE_POSITION_INVALID/);
 core.settleOwnedExecution(owner,false);assert.throws(()=>core.snapshotOwnedExecution(owner,{candidate:true}),/CANDIDATE_MISSING/);
 assert.deepEqual(core.snapshotOwnedExecution(owner),base);
 globalThis.__snapshotPrimaryChecks=0;await core.trainAsync(base,d,{...opts,ownedExecution:owner,admitted:true});
 assert.ok(globalThis.__snapshotPrimaryChecks>0,'An owner-shaped public option grants no source bypass');
 globalThis.__snapshotPrimaryChecks=0;const reference=await core.runOwnedExecutionAsync(owner,'train',d,{...opts,execution:'reference'});
 assert.ok(globalThis.__snapshotPrimaryChecks>=2,'Reference execution retains its previous full source/terminal reads');
 assert.deepEqual(core.snapshotOwnedExecution(owner,{candidate:true}),expected.model);core.settleOwnedExecution(owner,true);
 const next=await C.trainAsync(expected.model,d,opts);await core.runOwnedExecutionAsync(owner,'train',d,opts);
 assert.deepEqual(core.snapshotOwnedExecution(owner,{candidate:true}),next.model);core.settleOwnedExecution(owner,false);
}finally{core.releaseOwnedExecution(owner);delete globalThis.__snapshotArchiveChecks;delete globalThis.__snapshotPrimaryChecks;delete globalThis.__ownedPreparedPlans;}
""")

    def test_owned_snapshot_admission_reuses_exact_archive_but_owns_all_exports_and_observes_fresh_primary(self):
        self.run_js(r"""
globalThis.__snapshotArchiveChecks=0;globalThis.__snapshotPrimaryChecks=0;
const core=await countedSnapshotModule(),source=archiveModel(core),owner=core.createOwnedExecution(source),base=core.snapshotOwnedExecution(owner),
 candidate=(await core.trainAsync(source,data(),{steps:2,validationExecution:'sequential'})).model,
 expected=core.cloneModel(candidate),wanted=core.describe(expected),size=S.sceneBytes(base.scene)+base.files.pages.reduce((sum,page)=>sum+page.positions.byteLength,0)+432;
try{
 assert.deepEqual(Object.keys(owner),[]);assert.equal(core.ownedExecutionArrayBytes(owner),size);
 globalThis.__snapshotArchiveChecks=0;globalThis.__snapshotPrimaryChecks=0;
 const pending=core.admitOwnedSnapshotAsync(owner,candidate);
 assert.throws(()=>core.snapshotOwnedExecution(owner),/EXECUTION_BUSY/);
 await assert.rejects(core.admitOwnedSnapshotAsync(owner,source),/EXECUTION_BUSY/);
 candidate.scene.geometry.localPositions.fill(NaN);candidate.files.pages[13].positions.fill(NaN);candidate.vocab.reverse();
 const admitted=await pending;
 assert.deepEqual(admitted.model,expected);assert.deepEqual(admitted.description,wanted);
 assert.equal(globalThis.__snapshotArchiveChecks,0,'Matching archive must not repeat full page admission');
 assert.equal(globalThis.__snapshotPrimaryChecks,1,'Report must use the same fresh primary admission');
 assert.equal(core.ownedExecutionArrayBytes(owner),size);assert.deepEqual(core.snapshotOwnedExecution(owner),base);
 for(let i=0;i<base.files.pages.length;i++)assert.notEqual(admitted.model.files.pages[i].positions,base.files.pages[i].positions);
 admitted.model.files.pages[0].positions.fill(NaN);admitted.model.scene.geometry.localPositions.fill(NaN);admitted.description.memoryUsage.usedBits=0;
 assert.deepEqual((await core.admitOwnedSnapshotAsync(owner,expected)).description,wanted);assert.deepEqual(core.snapshotOwnedExecution(owner),base);
 globalThis.__snapshotArchiveChecks=0;
 await core.admitModelAsync(expected,{ownedExecution:owner,admitted:true});assert.equal(globalThis.__snapshotArchiveChecks,1);
 assert.deepEqual(core.describe(expected),wanted);
 await core.runOwnedExecutionAsync(owner,'train',data(),{steps:1,validationExecution:'sequential'});
 const retainedCandidate=core.snapshotOwnedExecution(owner,{candidate:true});
 await core.admitOwnedSnapshotAsync(owner,expected);assert.deepEqual(core.snapshotOwnedExecution(owner,{candidate:true}),retainedCandidate);
 core.settleOwnedExecution(owner,false);
}finally{core.releaseOwnedExecution(owner);delete globalThis.__snapshotArchiveChecks;delete globalThis.__snapshotPrimaryChecks;}
await assert.rejects(core.admitOwnedSnapshotAsync(owner,expected),/EXECUTION_INVALID/);
assert.throws(()=>core.ownedExecutionArrayBytes(owner),/EXECUTION_INVALID/);
""")

    def test_owned_snapshot_admission_requires_exact_archive_pose_and_strict_cancellation_budget(self):
        self.run_js(r"""
globalThis.__snapshotArchiveChecks=0;globalThis.__snapshotPrimaryChecks=0;
const core=await countedSnapshotModule(),source=archiveModel(core),owner=core.createOwnedExecution(source),base=core.snapshotOwnedExecution(owner);
try{
 const changed=structuredClone(source);changed.files.pages[13].positions[0]+=2**-22;core.validateModel(changed);
 globalThis.__snapshotArchiveChecks=0;assert.deepEqual((await core.admitOwnedSnapshotAsync(owner,changed)).model,changed);
 assert.equal(globalThis.__snapshotArchiveChecks,1,'Even same-word coordinate changes lose the witness');
 const moved=structuredClone(source);moved.files.pages[13].index++;core.validateModel(moved);
 globalThis.__snapshotArchiveChecks=0;await core.admitOwnedSnapshotAsync(owner,moved);assert.equal(globalThis.__snapshotArchiveChecks,1);
 const posed=structuredClone(source);posed.scene.time=1.75;core.validateModel(posed);
 globalThis.__snapshotArchiveChecks=0;await core.admitOwnedSnapshotAsync(owner,posed);assert.equal(globalThis.__snapshotArchiveChecks,1);
 for(const mutate of [m=>{m.files.pages[13].positions[0]=NaN;},m=>{m.files.pages[13].positions[0]=-0;},
  m=>{m.files.pages[13].positions=new Float64Array(m.files.pages[13].positions);},m=>{m.files.schema='forged';},
  m=>{m.files.byteLength-=4;},m=>{m.files.pages[13].index=m.files.pages[12].index;},
  m=>{m.files.pages[13].positions=m.files.pages[12].positions;},m=>{m.scene.geometry.localPositions.fill(NaN);},
  m=>{const v=m.files.pages[0].positions[0];m.files.pages[0].positions[0]+=v<0?1/2048:-1/2048;}]){
  const bad=structuredClone(source);mutate(bad);let failure;try{core.validateModel(bad);}catch(error){failure=error;}
  assert.ok(failure);await assert.rejects(core.admitOwnedSnapshotAsync(owner,bad),error=>error.message===failure.message);
 }
 globalThis.__snapshotArchiveChecks=0;await core.admitOwnedSnapshotAsync(owner,source);assert.equal(globalThis.__snapshotArchiveChecks,0);
 await assert.rejects(core.admitOwnedSnapshotAsync({},source),/EXECUTION_INVALID/);
 await assert.rejects(core.admitOwnedSnapshotAsync(owner,source,{shouldCancel:1}),/CALLBACK_INVALID/);
 await assert.rejects(core.admitOwnedSnapshotAsync(owner,source,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
 let cancel=false;const pending=core.admitOwnedSnapshotAsync(owner,source,{shouldCancel:()=>cancel});cancel=true;await assert.rejects(pending,/GEOMETRIC_CANCELLED/);
 let time=0;const expired=core.admitOwnedSnapshotAsync(owner,source,{budgetMs:10,now:()=>time});time=10;
 await assert.rejects(expired,/GEOMETRIC_BUDGET_EXCEEDED/);assert.deepEqual(core.snapshotOwnedExecution(owner),base);
 const running=core.runOwnedExecutionAsync(owner,'train',data(),{steps:1,validationExecution:'sequential'});
 await assert.rejects(core.admitOwnedSnapshotAsync(owner,source),/EXECUTION_BUSY/);await running;core.settleOwnedExecution(owner,false);
 const closed=core.admitOwnedSnapshotAsync(owner,source);core.releaseOwnedExecution(owner);await assert.rejects(closed,/GEOMETRIC_CANCELLED/);
}finally{core.releaseOwnedExecution(owner);delete globalThis.__snapshotArchiveChecks;delete globalThis.__snapshotPrimaryChecks;}
""")

    def test_owned_growth_setup_matches_the_retired_full_read_path_and_keeps_enlarged_admission(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);let text=await readFile(url,'utf8');
text=text.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const retired=text.replace('const base=growthBase(original),fallback=base.model;', 'const base={model:cloneModel(original),primary:null},fallback=base.model;');
assert.notEqual(retired,text);const reference=await import('data:text/javascript;base64,'+Buffer.from(retired).toString('base64'));
const anchor='primary=read(model,true,true,false);checkWords(model,primary.words);',
 audit=text.replace(anchor,"primary=read(model,true,true,false);need(primary.observed.localPositions===null&&primary.observed.cubePositions===null&&primary.observed.physicalGrid===null&&primary.observed.layout.axisWords===primary.observed.axisWords&&primary.observed.diagnostics.fullAdmission===true&&primary.observed.layout.observedPoints===model.scene.geometry.count&&primary.observed.layout.count===model.scene.geometry.count,'TEST_GROWTH_LAYOUT_ALLOCATION');globalThis.__growthLeanReads++;checkWords(model,primary.words);");
assert.notEqual(audit,text);globalThis.__growthLeanReads=0;const audited=await import('data:text/javascript;base64,'+Buffer.from(audit).toString('base64'));
for(const original of [archiveModel(),C.createModel(installation(64),vocab,{hidden:4,seed:42}),C.createLegacyModel(installation(32),vocab,{hidden:4,seed:42}),
 C.attachProgram(C.createModel(installation(64),vocab,{hidden:4,seed:42}),Uint32Array.of(0x00100073),{ramBytes:256})]){
 const before=plain(original);
 for(const extra of [{},{scene:installation(128,1.75)}]){
  const opts={steps:2,add:4,sampleRound:2,preserveWindow:true,validationExecution:'sequential',...extra},a=await audited.growCandidateAsync(original,data(),opts),b=await reference.growCandidateAsync(original,data(),opts);
  for(const key of ['model','status','metricsComplete','updates','before','after','history','trainingFeedback','transitions','evaluationTransitions','executedTransitions','candidate','control','matched','accepted'])assert.deepEqual(a[key],b[key],key);
  C.validateModel(a.model);assert.equal(plain(original),before);
 }
}
assert.equal(globalThis.__growthLeanReads,6);delete globalThis.__growthLeanReads;
const unused=C.createModel(installation(64),vocab,{hidden:4,seed:42}),needed=C.requiredPoints(unused.hidden,vocab.length,null,unused.context),g=unused.scene.geometry,
 id=(needed%g.clouds)*g.pointsPerCloud+Math.floor(needed/g.clouds);
unused.scene.geometry.localPositions.set([0,0,0],id*3);
await assert.rejects(C.growCandidateAsync(unused,data(),{steps:0,add:4}),/VOLUME_/);
""")

    def test_phase_aligned_capture_uses_actual_eight_ms_opportunities_without_drift_or_catchup(self):
        self.run_js(r"""
const source=C.createModel(installation(32),vocab,{hidden:4,seed:42}),before=plain(source);
async function run({publish=true,stall=false,deny=false}={}){
 let time=0,phase=0,decisions=0;const captures=[];
 const result=await C.trainAsync(source,data(),{steps:20,yieldEvery:1,validationExecution:'sequential',geometryHz:60,now:()=>time,
  onPhase:()=>{phase++;time+=8;if(stall&&phase===20)time+=500;},
  ...(publish?{onGeometryPhase:event=>captures.push({at:time,event}),shouldPublishGeometry:()=>{decisions++;return !deny||decisions%3===0;}}:{})});
 return {result,captures,decisions,time};
}
const ordinary=await run(),noCapture=await run({publish:false}),limited=await run({deny:true}),stalled=await run({stall:true});
assert.ok(ordinary.captures.length>=38&&ordinary.captures.length<=40,'Eight-ms opportunities should approach60Hz, not reset to24-ms spacing');
const intervals=ordinary.captures.slice(1).map((value,i)=>value.at-ordinary.captures[i].at);
assert.ok(intervals.every(value=>value===16||value===24));
assert.equal(ordinary.captures.length,new Set(ordinary.captures.map(value=>value.at)).size);
assert.ok(limited.decisions>limited.captures.length&&limited.captures.length>0);
assert.ok(stalled.captures.length<=ordinary.captures.length+1,'A long stall must skip missing slots rather than replay them');
for(const sample of [ordinary,limited,stalled]){
 for(const key of ['model','status','updates','before','after','history','transitions','evaluationTransitions','executedTransitions'])assert.deepEqual(sample.result[key],noCapture.result[key],key);
 for(const {event} of sample.captures){assert.equal(event.verified,true);C.validateModel({...source,scene:event.scene});}
}
assert.equal(plain(source),before);
""")

    def test_async_admission_owns_fourteen_pages_before_yield_and_rejects_cancel_or_corruption(self):
        self.run_js(r"""
const source=archiveModel(),expected=C.cloneModel(source),wanted=C.describe(expected),pending=C.admitModelAsync(source);
source.scene.geometry.localPositions.fill(NaN);source.scene.time=31;source.files.pages[13].positions.fill(NaN);source.vocab.reverse();
const admitted=await pending;assert.deepEqual(admitted.model,expected);assert.deepEqual(admitted.description,wanted);
const before=plain(expected);
await assert.rejects(C.admitModelAsync(expected,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
let checks=0;await assert.rejects(C.admitModelAsync(expected,{shouldCancel:()=>++checks>=4}),/GEOMETRIC_CANCELLED/);
assert.ok(checks>=4);assert.equal(plain(expected),before);
const invalid=C.cloneModel(expected);invalid.files.pages[13].positions[0]=NaN;
await assert.rejects(C.admitModelAsync(invalid,{admitted:true}),/PAGED_PAGE_POSITION_INVALID/);
await assert.rejects(C.cloneModelAsync(invalid),/PAGED_PAGE_POSITION_INVALID/);
await assert.rejects(C.admitModelAsync(expected,{shouldCancel:1}),/GEOMETRIC_CALLBACK_INVALID/);
assert.deepEqual((await C.admitModelAsync(expected)).description,wanted);
""")

    def test_async_admission_reuses_its_primary_observation_without_sync_archive_readmission(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);
let source=await readFile(url,'utf8');const readAnchor='function read(m,wantLayout=false,fullAdmission=false,details=true,freshSnapshot=null){',
 fileAnchor='export function validateFiles(files,{pose,full=true}={}){';
assert.ok(source.includes(readAnchor)&&source.includes(fileAnchor));
source=source.replace(readAnchor,readAnchor+'if(fullAdmission)globalThis.__ggPrimaryAdmissions++;')
 .replace(fileAnchor,fileAnchor+'if(full)globalThis.__ggSyncArchiveAdmissions++;')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
globalThis.__ggPrimaryAdmissions=0;globalThis.__ggSyncArchiveAdmissions=0;
try{
 const core=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),model=archiveModel(core),wanted=core.describe(model);
 globalThis.__ggPrimaryAdmissions=0;globalThis.__ggSyncArchiveAdmissions=0;
 const admitted=await core.admitModelAsync(model);assert.deepEqual(admitted.description,wanted);
 assert.equal(globalThis.__ggPrimaryAdmissions,1,'Description repeated the full primary observation');
 assert.equal(globalThis.__ggSyncArchiveAdmissions,0,'Description synchronously decoded the admitted archive');
 core.describe(admitted.model);assert.equal(globalThis.__ggSyncArchiveAdmissions,1,'Returned mutable models must retain strict public admission');
 admitted.model.files.pages[13].positions[0]=NaN;assert.throws(()=>core.describe(admitted.model),/PAGED_PAGE_POSITION_INVALID/);
}finally{delete globalThis.__ggPrimaryAdmissions;delete globalThis.__ggSyncArchiveAdmissions;}
""")

    def test_async_admission_rejects_guest_with_separate_files_before_any_paged_clone(self):
        self.run_js(r"""
const archive=archiveModel(),guest=C.attachGuest(archive,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 hybrid={...guest,files:archive.files};
assert.equal(guest.memory.pages.filter(page=>page.index>=C.FILE_MEMORY_START/Paged.PAGE_BYTES).length,14);
assert.equal(guest.memory.pages.length,15);assert.equal(Object.hasOwn(guest,'files'),false);
assert.throws(()=>C.validateModel(hybrid),/GEOMETRIC_FILES_MODEL_INVALID/);
for(const admit of [C.admitModelAsync,C.cloneModelAsync]){
 let checks=0;const pending=admit(hybrid,{shouldCancel:()=>{checks++;return false;}});
 // Only the entry check ran: Paged.cloneMemoryAsync calls shouldCancel again
 // before it owns or validates any page. No page-clone promise was started.
 assert.equal(checks,1);await assert.rejects(pending,/GEOMETRIC_FILES_MODEL_INVALID/);assert.equal(checks,1);
}
const accepted=await C.admitModelAsync(guest);assert.deepEqual(accepted.model,guest);assert.deepEqual(accepted.description,C.describe(guest));
""")

    def test_publication_gate_skips_only_observation_work_and_validates_every_decision(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);
let source=await readFile(url,'utf8');const anchor='function readPhase(m,key,reads,writes=[]){';assert.ok(source.includes(anchor));
source=source.replace(anchor,anchor+"if(key==='PUBLICATION')globalThis.__ggPublicationReads++;")
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
globalThis.__ggPublicationReads=0;
try{
 const core=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),m=core.createModel(installation(32),vocab,{hidden:4,seed:42}),before=plain(m);
 async function run(gate){let time=0,published=0,decisions=0;globalThis.__ggPublicationReads=0;
  const result=await core.trainAsync(m,data(),{steps:3,sampleRound:2,preserveWindow:true,validationExecution:'sequential',yieldEvery:1,now:()=>time,
   onPhase:()=>{time+=10;},onScoreProgress:()=>{time+=10;},onGeometryPhase:()=>{published++;},
   ...(gate?{shouldPublishGeometry:()=>{decisions++;return gate(decisions);}}:{})});
  return {result:{...result,timings:null},published,decisions,reads:globalThis.__ggPublicationReads};
 }
 const normal=await run(),skipped=await run(()=>false),limited=await run(n=>n%3===0);
 assert.ok(normal.published>0);assert.ok(skipped.decisions>0);assert.equal(skipped.published,0);assert.equal(skipped.reads,0);
 assert.equal(normal.reads,normal.published);assert.equal(limited.reads,limited.published);assert.ok(limited.published>0&&limited.published<normal.published);
 assert.deepEqual(skipped.result,normal.result);assert.deepEqual(limited.result,normal.result);assert.equal(plain(m),before);
 for(const value of [false,1,'yes',{}])await assert.rejects(core.trainAsync(m,data(),{steps:1,shouldPublishGeometry:value}),/GEOMETRIC_CALLBACK_INVALID/);
 for(const value of [undefined,null,1,'yes',{},Promise.resolve(true)])await assert.rejects(core.trainAsync(m,data(),{steps:1,yieldEvery:1,
  onGeometryPhase:()=>{},shouldPublishGeometry:()=>value}),/GEOMETRIC_GEOMETRY_GATE_INVALID/);
 let cancel=false,observed=0;await assert.rejects(core.trainAsync(m,data(),{steps:1,yieldEvery:1,shouldCancel:()=>cancel,
  onGeometryPhase:()=>{observed++;},shouldPublishGeometry:()=>{cancel=true;return false;}}),/GEOMETRIC_CANCELLED/);
 assert.equal(observed,0);assert.equal(plain(m),before);
}finally{delete globalThis.__ggPublicationReads;}
""")

    def test_inspection_reuses_admitted_layout_without_stale_spans_or_public_aliases(self):
        self.run_js(r"""
const ordinary=C.createModel(installation(),vocab,{hidden:4}),legacy=C.createLegacyModel(installation(),vocab,{hidden:4}),
 large=C.createModel(installation(256),Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:64}),
 machine=C.attachProgram(ordinary,Uint32Array.of(0x00100073),{ramBytes:256});
for(const m of [ordinary,large,legacy,machine,ordinary]){
 const state=C.inspect(m),expected=plain(state);
 assert.deepEqual(state.wordSpans,Array.from({length:state.words.length},(_,i)=>C.wordSpan(m,i)));
 for(const index of [-1,state.words.length,.5,NaN])assert.throws(()=>C.wordSpan(m,index),/MEMORY_INDEX/);
 // Diagnostic layouts and spans remain caller-owned; neither is a resident
 // plan capable of changing a subsequent read or a different model shape.
 state.layout.requiredCells=0;state.layout.neuralCells=0;state.layout.segments.inputW.offset=99999;
 state.layout.segments.inputW.length=0;state.words.fill(0);state.pointIds.fill(8191);state.worldPositions.fill(99);
 state.wordSpans[0].startPoint=8191;state.wordSpans.length=0;
 assert.ok(plain(C.inspect(m))===expected,'diagnostic metadata became authority');
 const moved=C.cloneModel(m);moved.scene.time=31.25;
 const current=C.inspect(moved),observed=G.observeGeometry(moved.scene.geometry,moved.scene.time);
 assert.deepEqual(current.worldPositions,observed.positions,'inspection reused old coordinates');
 if(m.axisBits)assert.deepEqual(current.words,V.read(observed,{wordCount:current.layout.requiredCells}).words);
}
""")

    def test_prepared_inspection_benchmark_matches_the_previous_public_span_path(self):
        output=self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);
let source=await readFile(url,'utf8');source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const hot='Array.from({length:words.length},(_,i)=>memorySpan(m,i))';assert.ok(source.includes(hot));
const previous=source.replace(hot,'Array.from({length:words.length},(_,i)=>wordSpan(m,i))');
const load=text=>import('data:text/javascript;base64,'+Buffer.from(text).toString('base64'));
const [old,current]=await Promise.all([load(previous),load(source)]),results=[],median=x=>[...x].sort((a,b)=>a-b)[Math.floor(x.length/2)];
for(const hidden of [16,64]){
 const m=current.createModel(installation(256),Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),{hidden,seed:42});
 const original=plain(m);assert.deepEqual(current.inspect(m),old.inspect(m));
 for(let i=0;i<8;i++){old.inspect(m);current.inspect(m);}
 const before=[],after=[],paired=[];
 function time(core){const start=performance.now();for(let i=0;i<3;i++)core.inspect(m);return (performance.now()-start)/3;}
 for(let pair=0;pair<11;pair++){
  let a,b;if(pair%2){b=time(current);a=time(old);}else{a=time(old);b=time(current);}
  before.push(a);after.push(b);paired.push(a/b);
 }
 assert.deepEqual(current.inspect(m),old.inspect(m));assert.ok(plain(m)===original,'inspection modified the model');
 results.push({hidden,words:current.requiredWords(hidden,64),beforeMedianMs:median(before),afterMedianMs:median(after),pairedMedianSpeedup:median(paired)});
}
console.log(JSON.stringify({scope:'Node; eleven alternating warm pairs, three full inspections per sample; exact retired span path in RAM; no renderer/storage',
 extraPersistentTypedBytes:0,results}));
""")
        print(output.strip())

    def test_prepared_execution_matches_reference_phases_coordinates_and_exact_resume(self):
        self.run_js(r"""
const {packModel,unpackModel}=await import('./qml/components/engine/RelationCloudModelCodec.js');
const base=C.createModel(installation(32),vocab,{hidden:8,seed:42});
for(const m of [base,C.attachProgram(base,Uint32Array.of(0x00100073),{ramBytes:256})]){
 const original=plain(m),traces=[];let reference;
 for(const execution of ['reference','prepared']){
  const phases=[],result=await C.trainAsync(m,data(),{steps:3,sampleRound:2,execution,yieldEvery:1,onPhase:r=>{
   phases.push({phase:r.phase,words:r.state.words.slice(),world:r.state.worldPositions.slice()});
  }});
  assert.equal(result.status,'PASS');assert.equal(result.updates,3);assert.equal(result.metricsComplete,true);
  if(reference){assert.deepEqual(result.model,reference.model);assert.deepEqual(result.history,reference.history);assert.deepEqual(phases,traces[0]);}
  else{reference=result;traces.push(phases);}
  assert.ok(plain(m)===original);
 }
 const saved=(await unpackModel((await packModel(reference.model)).bytes)).model,
  resumed=await C.trainAsync(saved,data(),{steps:2,execution:'prepared'}),
  expected=await C.trainAsync(reference.model,data(),{steps:2,execution:'reference'});
 assert.deepEqual(resumed.model,expected.model);assert.deepEqual(resumed.after,expected.after);
}
for(const execution of ['prepared','reference']){
 let time=0;const stopped=await C.trainAsync(base,data(),{steps:2,execution,budgetMs:10,now:()=>time,
  onPhase:r=>{if(r.phase==='HIDDEN')time=10;}});
 assert.equal(stopped.status,'BUDGET');assert.equal(stopped.updates,0);assert.deepEqual(stopped.model,base);
 let cancel=false;await assert.rejects(C.trainAsync(base,data(),{steps:2,execution,shouldCancel:()=>cancel,
  onPhase:r=>{if(r.phase==='HIDDEN')cancel=true;}}),/CANCELLED/);
}
await assert.rejects(C.trainAsync(base,data(),{execution:'unknown'}),/EXECUTION/);
""")

    def test_private_word_workspace_keeps_exact_eight_step_full_panel_training_growth_score_and_public_observers(self):
        output=self.run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 volumeURL=new URL('./RelationCloudVolumeGeometry.js',url).href,
 shim='import * as actual from '+JSON.stringify(volumeURL)+';export * from '+JSON.stringify(volumeURL)+';'
  +'export function readPrepared(handle,indices,options={}){const result=actual.readPrepared(handle,indices,options);'
  +'globalThis.__wordWorkspaceAudit?.push({target:options.wordTarget?.buffer??null,words:result.words.buffer});return result;}',
 shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
let code=await readFile(url,'utf8');
assert.ok(code.includes('wordTarget:context.wordWorkspace'));
code=code.replace("import * as V from './RelationCloudVolumeGeometry.js';",'import * as V from '+JSON.stringify(shimURL)+';')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const load=source=>import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),
 fresh=await load(code.replace('wordTarget:context.wordWorkspace','wordTarget:null')
  .replace('prepareRun(copy,o,context.timings,true,s.count<=64)','prepareRun(copy,o,context.timings,true,false)')),
 reused=await load(code),source=C.resizeContext(C.createModel(installation(576),O.OMNI_VOCAB,{hidden:97,seed:42}),16),
 dataset=O.prepareDataset(O.initSession(),{vocab:source.vocab,context:source.context,maxExamples:64}),original=plain(source),
 options={steps:8,learningRate:.00625,sampleRound:1,preserveWindow:true,validationExecution:'sequential'},allocation=[];
assert.equal(dataset.train.count,64);assert.equal(dataset.validation.count,64);
try{
 for(const kind of ['train','grow','score']){
  let expected=null,expectedPhases=null;
  for(const [name,core] of [['fresh',fresh],['reused',reused]]){
   globalThis.__wordWorkspaceAudit=[];const phases=[],opts={...options,onPhase:event=>phases.push({phase:event.phase,words:event.state.words})},
    result=await(kind==='score'?core.evaluateAsync(source,dataset.validation,opts)
     :kind==='grow'?core.growCandidateAsync(source,dataset,{...opts,add:1}):core.trainAsync(source,dataset,opts)),
    {cpuMs,timings,...actual}=result,reads=__wordWorkspaceAudit,
    targets=new Set(reads.map(row=>row.target).filter(Boolean)),outputs=new Set(reads.map(row=>row.words));
   assert.equal(result.status,'PASS');assert.equal(result.metricsComplete,true);
   if(expected){assert.deepEqual(actual,expected,kind);assert.deepEqual(phases,expectedPhases,kind+' phase observations');}
   else{expected=actual;expectedPhases=phases;}
   if(kind==='train'){assert.equal(result.updates,8);assert.equal(result.evaluationTransitions,384);assert.equal(result.executedTransitions,418);}
   if(kind==='grow'){assert.equal(result.updates,16);assert.equal(result.evaluationTransitions,768);assert.equal(result.executedTransitions,836);}
   if(kind==='score')assert.equal(result.transitions,192);
   assert.ok(phases.every(event=>!targets.has(event.words.buffer)),'public phase observations expose no reusable private words');
   assert.equal(new Set(phases.map(event=>event.words.buffer)).size,phases.length,'retained public snapshots remain independently owned');
   if(name==='fresh')assert.equal(targets.size,0);
   else{assert.ok(targets.size>0&&targets.size<=6);assert.ok(reads.every(row=>row.words===row.target));assert.equal(outputs.size,targets.size);}
   allocation.push({kind,path:name,actualReads:reads.length,fullWordOutputs:outputs.size,outputBytes:[...outputs].reduce((sum,buffer)=>sum+buffer.byteLength,0)});
  }
  assert.equal(plain(source),original);
 }
 for(const core of [fresh,reused]){
  let cancelled=false;
  await assert.rejects(core.trainAsync(source,dataset,{...options,shouldCancel:()=>cancelled,
   onPhase:event=>{if(event.phase==='HIDDEN')cancelled=true;}}),/CANCELLED/);
  assert.equal(plain(source),original);
 }
 console.log(JSON.stringify({scope:'Structural full-word output construction audit; real primary97 N8,64-row panels, exact results/phases; no wall-time/RSS/total-allocation claim',allocation}));
}finally{delete globalThis.__wordWorkspaceAudit;}
""",timeout=90)
        print(output.strip())

    def test_primary_workspace_does_not_lease_abandoned_processor_guest_clock_or_empty_input_reads(self):
        self.run_js(r"""
const base=C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 cpuProgram=Uint32Array.of(0x00100093,0x00108093,0x00700513,0x00100073),
 guestProgram=Uint32Array.of(0x00b00893,0x00000073,0x00900513,0x00100073),
 image=words=>{const out=new Uint8Array(words.length*4),view=new DataView(out.buffer);words.forEach((value,i)=>view.setUint32(i*4,value,true));return out;},
 fixtures=[C.attachProgram(base,cpuProgram,{ramBytes:256}),
  C.attachGuest(base,image(cpuProgram),{ramBytes:4096,entry:0}),
  C.attachGuest(base,image(guestProgram),{ramBytes:4096,entry:0})];
for(const source of fixtures){
 const before=plain(source),options={instructions:20,guestNow:()=>0,inputEvents:()=>[]},
  reference=await C.runProcessorAsync(source,{...options,execution:'reference'}),
  prepared=await C.runProcessorAsync(source,{...options,execution:'prepared'});
 assert.equal(prepared.status,'PASS');assert.equal(prepared.stopReason,'HALTED');
 assert.equal(prepared.processor.retired,3);assert.ok(prepared.processor.registers[10]===7||prepared.processor.registers[10]===9);
 assert.deepEqual(prepared.model,reference.model);assert.deepEqual(prepared.processor,reference.processor);
 assert.equal(plain(source),before);
}
""")

    def test_private_immutable_score_panels_match_every_phase_position_at_63_64_and_65_rows(self):
        self.run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);
let code=await readFile(url,'utf8');const marker='action();const elapsed=clock()-started;';
assert.ok(code.includes(marker));
code=code.replace(marker,'action();globalThis.__scorePanelTrace?.push({phase:name,scoring,positions:m.scene.geometry.localPositions.slice()});const elapsed=clock()-started;')
 .replace('if(scorePanel){const observed=read(m).words;','if(scorePanel){globalThis.__scorePanels++;const observed=read(m).words;')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const load=source=>import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),
 current=await load(code),fresh=await load(code.replace('prepareRun(copy,o,context.timings,true,s.count<=64)','prepareRun(copy,o,context.timings,true,false)')),
 base=C.createModel(installation(64),O.OMNI_VOCAB,{hidden:8,context:16,seed:42}),
 dataset=O.prepareDataset(O.initSession(),{vocab:base.vocab,context:16,maxExamples:64});
try{
 const bound=C.enableFactorLearning(base),
  language=await C.enableCausalLanguageAsync(bound,{width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2,seed:42}),
  shared=await C.enableSharedFeaturesAsync(language.model),
  trained=await C.trainAsync(shared.model,dataset,{steps:2,validationExecution:'sequential'});
 assert.ok(C.describe(trained.model).sharedNetwork.connected);
 for(const model of [base,bound,trained.model])for(const count of [63,64,65]){
  const before=plain(model),split={count,context:16,contexts:new Uint16Array(count*16),targets:new Uint16Array(count),groups:[]};
  for(let i=0;i<count;i++){const j=i%64;split.contexts.set(dataset.validation.contexts.subarray(j*16,(j+1)*16),i*16);
   split.targets[i]=dataset.validation.targets[j];split.groups.push(dataset.validation.groups[j]);}
  let expected=null,expectedTrace=null;
  for(const [name,core] of [['fresh',fresh],['current',current]]){
   globalThis.__scorePanelTrace=[];globalThis.__scorePanels=0;
   const result=await core.evaluateAsync(model,split,{validationExecution:'sequential'}),{cpuMs,timings,...score}=result;
   assert.equal(result.status,'PASS');assert.equal(result.examples,count);assert.equal(result.transitions,count*3);
   if(expected){assert.deepEqual(score,expected);assert.deepEqual(__scorePanelTrace,expectedTrace,'all actual INPUT/HIDDEN/OUTPUT positions and order');}
   else{expected=score;expectedTrace=__scorePanelTrace;}
   assert.equal(__scorePanels,name==='current'&&count<=64?1:0,'only bounded private panels extend the operand lifetime');
  }
  let cancelled=false;
  await assert.rejects(current.evaluateAsync(model,split,{shouldCancel:()=>cancelled,onScoreProgress:event=>{if(event.examples===3)cancelled=true;}}),/CANCELLED/);
  assert.equal(plain(model),before,'cancelled scoring cannot modify or retain a replacement source');
 }
}finally{delete globalThis.__scorePanelTrace;delete globalThis.__scorePanels;}
""",timeout=90)

    def test_prepared_full_training_benchmark_keeps_work_metrics_and_every_coordinate(self):
        output=self.run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),
 m=C.createModel(installation(256),O.OMNI_VOCAB,{hidden:20,seed:42}),
 d=O.prepareDataset(O.initSession(),{maxExamples:64}),pairs=[],original=plain(m);
assert.equal(d.train.count,64);assert.equal(d.validation.count,64);
await C.trainAsync(m,d,{steps:64,learningRate:.1,yieldEvery:4,execution:'prepared'});
let expected;
for(let pair=0;pair<5;pair++){
 const row={};for(const execution of pair%2?['prepared','reference']:['reference','prepared']){
  const t=performance.now(),r=await C.trainAsync(m,d,{steps:64,learningRate:.1,yieldEvery:4,execution});
  row[execution]=performance.now()-t;
  assert.equal(r.status,'PASS');assert.equal(r.updates,64);assert.equal(r.executedTransitions,640);assert.equal(r.evaluationTransitions,384);
  assert.equal(r.before.examples,64);assert.equal(r.after.examples,64);
  if(expected){assert.deepEqual(r.model,expected.model);assert.deepEqual(r.history,expected.history);}else expected=r;
 }row.speedup=row.reference/row.prepared;pairs.push(row);
}
assert.ok(plain(m)===original);const median=x=>[...x].sort((a,b)=>a-b)[Math.floor(x.length/2)],speedup=median(pairs.map(p=>p.speedup));
console.log(JSON.stringify({scope:'Node; five alternating warm pairs; 20 neurons, 64 SGD plus 64 holdouts before and after; 640 identical coordinate phases; requested yieldEvery4',
 reference:'Current literal full-memory path with old timer scheduling',preparedMedianMs:median(pairs.map(p=>p.prepared)),
 referenceMedianMs:median(pairs.map(p=>p.reference)),pairedMedianSpeedup:speedup,tenXMeasured:speedup>=10,pairs}));
""",timeout=90)
        print(output.strip())

    def test_exact_coordinate_only_contract_reconstruction_and_no_shadow_authority(self):
        self.run_js(r"""
const scene=installation(),before=plain(scene),m=C.createModel(scene,vocab,{hidden:8,seed:123});
assert.equal(plain(scene),before);assert.deepEqual(Object.keys(m).sort(),['axisBits','bits','context','hidden','scale','scene','schema','vocab']);
assert.equal(C.validateModel(m),m);assert.equal(C.describe(m).requiredCells,C.requiredCells(8,3));
assert.equal(C.requiredCells(16,64),1393);assert.equal(C.requiredPoints(16,64),620);assert.equal(C.inspect(m).steps,0);
let state=C.forward(m,[0,1,2,1]).model;const expected=C.forward(state,[2,0,1,2]);
// Rebuild using only the schema, fixed layout metadata and seven carrier arrays.
state=rebuilt(state);assert.deepEqual(C.forward(state,[2,0,1,2]).probabilities,expected.probabilities);
const s=C.inspect(state);s.inputW.fill(31);s.outputW.fill(-31);s.hidden.fill(1);s.input.fill(2);
assert.deepEqual(C.forward(state,[2,0,1,2]).probabilities,expected.probabilities,'diagnostic copies became authority');
let touched=false;const shadow={...state};Object.defineProperty(shadow,'outputW',{enumerable:true,get(){touched=true;throw Error('shadow used');}});
assert.throws(()=>C.forward(shadow,[2,0,1,2]),/FIELDS_INVALID/);assert.equal(touched,false);
const spun=C.cloneModel(state);spun.scene.geometry.pointSpin[0]=1;assert.throws(()=>C.validateModel(spun),/MEMORY_SPIN/);
const roles=C.cloneModel(state);roles.scene.roles={schema:'gg.cloud-language.roles.v1',baseVocab:3,hiddenBank:4};assert.throws(()=>C.validateModel(roles),/ROLES/);
""")

    def test_changing_only_a_coordinate_memory_cell_changes_the_answer(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4,seed:1}),ids=[0,1,2,0],first=C.forward(m,ids),changed=C.cloneModel(m);
const chosen=(first.answerIndex+1)%3;alter(changed,'outputBias',chosen,10);
assert.equal(C.validateModel(changed),changed);const second=C.forward(changed,ids);
assert.equal(second.answerIndex,chosen);assert.ok(second.probabilities[chosen]>.99);
assert.notDeepEqual(second.probabilities,first.probabilities);assert.equal(C.inspect(m).outputBias[chosen],0);
""")

    def test_each_phase_and_sgd_match_an_independent_quantized_reference(self):
        self.run_js(r"""
for(const [width,vocabulary,rate]of [[4,vocab,.125],[20,Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),.1],
 [96,Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),2]]){
const m=C.createModel(installation(576),vocabulary,{hidden:width,seed:42}),p=numericParameters(m),ids=[0,1,2,1],f=numerical(p,ids,width,vocabulary.length),phases=[];
const forward=C.forward(m,ids,{onPhase:r=>phases.push(r)});
assert.deepEqual(phases.map(p=>p.phase),['INPUT','HIDDEN','OUTPUT']);
assert.deepEqual(Array.from(phases[0].state.input),ids);assert.equal(phases[0].state.stage,1);
assert.deepEqual(Array.from(phases[1].state.hidden),f.hidden);assert.equal(phases[1].state.stage,2);
assert.deepEqual(Array.from(phases[2].state.logits),f.logits);assert.deepEqual(Array.from(phases[2].state.probabilities),f.probabilities);
assert.equal(forward.answerIndex,f.answer);assert.equal(C.inspect(forward.model).transitions,3);
const rows=makeSplit([[ids,2]]),d={vocab:vocabulary,context:4,train:rows,validation:rows,test:rows},training=[];
const trained=await C.trainAsync(m,d,{steps:1,learningRate:rate,onPhase:r=>training.push(r)});
assert.deepEqual(training.map(p=>p.phase),['INPUT','HIDDEN','OUTPUT','SGD']);
const expected=numericalSGD(p,f,2,rate,width,vocabulary.length),actual=C.inspect(trained.model);
for(const name of Object.keys(expected))assert.deepEqual(Array.from(actual[name]),expected[name],name);
assert.equal(actual.stage,4);assert.equal(actual.steps,1);assert.equal(actual.transitions,4);assert.equal(actual.target,2);
assert.equal(trained.updates,1);assert.equal(trained.executedTransitions,10);
assert.ok(training.every(r=>r.state.minMargin>=4));assert.equal(C.inspect(m).transitions,0);
}
""")

    def test_small_heldout_learning_noise_and_exact_continuation_after_rebuild(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:8,seed:71}),d=data(),saved=plain(m),before=C.evaluate(m,d.validation);
const half=await C.trainAsync(m,d,{steps:80,learningRate:.15}),loaded=rebuilt(half.model),continued=await C.trainAsync(loaded,d,{steps:80,learningRate:.15});
const uninterrupted=await C.trainAsync(m,d,{steps:160,learningRate:.15});
assert.equal(plain(m),saved);assert.equal(C.inspect(continued.model).steps,160);assert.equal(C.inspect(continued.model).transitions,640);
assert.equal(plain(continued.model),plain(uninterrupted.model),'reload lost hidden PRNG/training state');
assert.ok(continued.after.loss<before.loss*.6,`${continued.after.loss} vs ${before.loss}`);
assert.equal(continued.after.accuracy,1);assert.equal(C.evaluate(continued.model,d.test).accuracy,1);
const noisy=C.cloneModel(continued.model),positions=noisy.scene.geometry.localPositions;
for(let i=0;i<positions.length;i++)positions[i]+=((i%3)-1)*1e-8;
C.validateModel(noisy);assert.equal(C.evaluate(noisy,d.test).accuracy,1);
assert.deepEqual(C.forward(noisy,[1,2,0,1]).probabilities,C.forward(continued.model,[1,2,0,1]).probabilities);
console.log(JSON.stringify({before:before.loss,after:continued.after.loss,testAccuracy:C.evaluate(continued.model,d.test).accuracy}));
""",timeout=90)

    def test_pose_invariance_real_world_readout_and_snapshot_ownership(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4,seed:9}),moved=C.cloneModel(m);moved.scene.time=31.25;
const a=C.forward(m,[1,2,1,2]),b=C.forward(moved,[1,2,1,2]);
assert.deepEqual(a.probabilities,b.probabilities);assert.deepEqual(numericParameters(a.model),numericParameters(b.model));
const sa=C.snapshot(a.model),sb=C.snapshot(b.model);assert.notDeepEqual(sa.positions,sb.positions);assert.deepEqual(sa.activations,sb.activations);
assert.equal(sa.pointIds.length,4);sa.positions.fill(99);sa.activations.fill(99);assert.notDeepEqual(C.snapshot(a.model).positions,sa.positions);
const original=plain(a.model);C.inspect(a.model);C.describe(a.model);C.snapshot(a.model);C.evaluate(a.model,data().validation);assert.equal(plain(a.model),original,'read-only observation changed counters');
""")

    def test_cancel_budget_and_callbacks_leave_original_model_atomic(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4}),original=plain(m);let stop=false;
await assert.rejects(C.predictAsync(m,[0,0,1,2],{shouldCancel:()=>stop,onPhase:r=>{if(r.phase==='INPUT')stop=true;}}),/CANCELLED/);
assert.equal(plain(m),original);stop=false;
await assert.rejects(C.trainAsync(m,data(),{steps:10,shouldCancel:()=>stop,onPhase:r=>{if(r.phase==='HIDDEN')stop=true;}}),/CANCELLED/);
assert.equal(plain(m),original);
let time=0;const stopped=await C.trainAsync(m,data(),{steps:10,budgetMs:1,now:()=>time++});
assert.equal(stopped.status,'BUDGET');assert.equal(stopped.updates,0);assert.equal(plain(stopped.model),original);
await assert.rejects(C.predictAsync(m,[0,0,1,2],{onPhase:()=>{throw Error('observer failed');}}),/observer failed/);assert.equal(plain(m),original);
const mutable=data();let changed=false;await C.trainAsync(m,mutable,{steps:2,yieldEvery:1,onProgress:()=>{if(!changed){mutable.train.contexts.fill(65000);changed=true;}}});
assert.equal(plain(m),original,'external dataset mutation modified source model');
""")

    def test_capacity_resize_and_validation_selected_growth_preserve_old_machine(self):
        self.run_js(r"""
assert.throws(()=>C.createModel(installation(),Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:4}),/CAPACITY/);
assert.throws(()=>C.createModel(installation(),Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:64}),/CAPACITY/);
const m=C.forward(C.createModel(installation(),vocab,{hidden:4}),[0,1,2,1]).model,original=plain(m),state=C.inspect(m),large=C.resizeScene(m,installation(32,2));
assert.equal(large.scene.geometry.count,288);assert.deepEqual(numericParameters(m),numericParameters(large));
for(const key of ['seed','rng','steps','transitions','answer','target','stage'])assert.equal(C.inspect(large)[key],state[key]);
assert.deepEqual(C.forward(m,[0,1,2,1]).probabilities,C.forward(large,[0,1,2,1]).probabilities);
await assert.rejects(C.growCandidateAsync(m,data(),{add:60,steps:0}),/CAPACITY/);assert.equal(plain(m),original);
const growth=await C.growCandidateAsync(m,data(),{add:4,steps:0,scene:installation(32)});
assert.equal(growth.accepted,false);assert.equal(growth.model.hidden,4);assert.equal(growth.candidate.before.loss,growth.control.before.loss);
assert.equal(C.inspect(growth.model).rng,state.rng);assert.equal(plain(m),original);
const trained=await C.growCandidateAsync(m,data(),{add:4,steps:3,scene:installation(32)});
assert.equal(trained.updates,6);assert.equal(trained.accepted,trained.candidateLoss+1e-8<trained.controlLoss);C.validateModel(trained.model);
const mutable=data();let changed=false;const concurrent=await C.growCandidateAsync(m,mutable,{add:4,steps:3,scene:installation(32),yieldEvery:1,onProgress:()=>{
 if(!changed){mutable.train.contexts.fill(65000);mutable.validation.targets.fill(2);changed=true;}}});
assert.equal(concurrent.matched,true);assert.equal(plain(concurrent.model),plain(trained.model),'growth branches observed different mutable caller datasets');
""")

    def test_deadline_during_before_and_after_validation_never_publishes_partial_scores(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4}),original=plain(m),d=data();let time=0;
const initial=await C.trainAsync(m,d,{steps:2,budgetMs:10,now:()=>time,onScoreProgress:r=>{
 if(r.phase==='before'&&r.examples===1)time=10;
}});
assert.equal(initial.status,'BUDGET');assert.equal(initial.metricsComplete,false);assert.equal(initial.updates,0);
assert.equal(initial.before,null);assert.equal(initial.after,null);assert.deepEqual(initial.history,[]);
assert.equal(initial.scoreProgress.before.examples,1);assert.equal(initial.scoreProgress.before.complete,false);
assert.equal(initial.evaluationTransitions,3);assert.equal(plain(initial.model),original);assert.equal(plain(m),original);
time=0;const final=await C.trainAsync(m,d,{steps:2,budgetMs:10,now:()=>time,onScoreProgress:r=>{
 if(r.phase==='after'&&r.examples===1)time=10;
}});
assert.equal(final.status,'BUDGET');assert.equal(final.metricsComplete,false);assert.equal(final.updates,2);
assert.ok(Number.isFinite(final.before.loss));assert.equal(final.after,null);assert.equal(final.history.length,1);
assert.equal(final.scoreProgress.before.complete,true);assert.equal(final.scoreProgress.after.complete,false);
assert.equal(final.scoreProgress.after.examples,1);assert.equal(C.inspect(final.model).steps,2);
const reference=await C.trainAsync(m,d,{steps:2});assert.equal(plain(final.model),plain(reference.model),'budget exposed an incomplete SGD transaction');
assert.equal(plain(m),original);
let stop=false;await assert.rejects(C.trainAsync(m,d,{steps:1,shouldCancel:()=>stop,onScoreProgress:r=>{
 if(r.phase==='before')stop=true;
}}),/CANCELLED/);assert.equal(plain(m),original);
""")

    def test_phase_deadlines_predict_evaluate_and_training_roll_back_incomplete_transitions(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4}),original=plain(m);let time=0;
const training=await C.trainAsync(m,data(),{steps:2,budgetMs:10,now:()=>time,onPhase:r=>{if(r.phase==='HIDDEN')time=10;}});
assert.equal(training.status,'BUDGET');assert.equal(training.updates,0);assert.equal(training.after,null);
assert.equal(training.executedTransitions,8);assert.equal(plain(training.model),original);
time=0;const predicted=await C.predictAsync(m,[0,0,1,2],{budgetMs:10,now:()=>time,onPhase:r=>{if(r.phase==='HIDDEN')time=10;}});
assert.equal(predicted.status,'BUDGET');assert.equal(predicted.metricsComplete,false);assert.equal(predicted.probabilities,null);
assert.equal(predicted.executedTransitions,2);assert.equal(predicted.transitions,0);assert.equal(plain(predicted.model),original);
let reads=0;const evaluated=await C.evaluateAsync(m,data().validation,{budgetMs:7,now:()=>reads++});
assert.equal(evaluated.status,'BUDGET');assert.equal(evaluated.metricsComplete,false);assert.equal(evaluated.loss,null);assert.equal(evaluated.accuracy,null);
assert.equal(evaluated.examples,0);assert.ok(evaluated.transitions>0&&evaluated.transitions<3,'deadline ignored inside one scoring example');
time=0;const partial=await C.evaluateAsync(m,data().validation,{budgetMs:10,now:()=>time,onScoreProgress:r=>{if(r.examples===1)time=10;}});
assert.equal(partial.status,'BUDGET');assert.equal(partial.examples,1);assert.equal(partial.totalExamples,2);assert.equal(partial.loss,null);
assert.equal(plain(m),original);const complete=await C.evaluateAsync(m,data().validation);assert.equal(complete.metricsComplete,true);assert.equal(complete.status,'PASS');
assert.equal(complete.loss,C.evaluate(m,data().validation).loss);
""")

    def test_growth_has_one_outer_deadline_and_requires_two_complete_matched_scores(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4}),original=plain(m);let time=0,beforeStarts=0;
const growth=await C.growCandidateAsync(m,data(),{add:4,steps:2,scene:installation(32),budgetMs:10,now:()=>time,onScoreProgress:r=>{
 if(r.phase==='before'&&r.examples===1){beforeStarts++;if(beforeStarts===2)time=11;}
 if(r.phase==='after'&&r.examples===2&&beforeStarts===1)time=6;
}});
assert.equal(beforeStarts,2);assert.equal(growth.status,'BUDGET');assert.equal(growth.metricsComplete,false);
assert.equal(growth.accepted,false);assert.equal(growth.matched,false);assert.equal(growth.after,null);
assert.equal(growth.controlLoss,null);assert.equal(growth.candidateLoss,null);assert.equal(growth.updates,2);
assert.equal(growth.model.hidden,4);assert.ok(Number.isFinite(growth.control.after.loss));assert.equal(growth.candidate.after,null);
assert.equal(plain(m),original,'a rejected/incomplete growth trial mutated the source');
const valid=await C.growCandidateAsync(m,data(),{add:4,steps:2,scene:installation(32)});
assert.equal(valid.status,'PASS');assert.equal(valid.metricsComplete,true);assert.equal(valid.matched,true);
assert.equal(valid.updates,4);assert.equal(valid.accepted,valid.candidateLoss+1e-8<valid.controlLoss);
""")

    def test_parallel_growth_reduces_both_orders_without_progress_rollback_or_unmatched_adoption(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 shim='export function createValidationLane(){return globalThis.__growthControlLane;}',shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
let text=await readFile(url,'utf8');text=text.replace("import {createValidationLane} from './RelationCloudValidationClient.js';",'import {createValidationLane} from '+JSON.stringify(shimURL)+';')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const core=await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64')),
 original=archiveModel(),d=data(),opts={steps:3,add:1,sampleRound:7,preserveWindow:true,budgetMs:15000},source=plain(original),
 control=await C.trainAsync(original,d,{...opts,validationExecution:'sequential'}),expected=await C.growCandidateAsync(original,d,{...opts,validationExecution:'sequential'});
let deadline=0;const partialControl=await C.trainAsync(original,d,{...opts,budgetMs:10,now:()=>deadline,validationExecution:'sequential',onProgress:()=>{deadline=11;}});
assert.equal(partialControl.status,'BUDGET');assert.equal(partialControl.updates,1);
const priorWorker=globalThis.Worker,priorPerformance=globalThis.performance;globalThis.Worker=function Available(){};
let mode='control-first',job,finish,stop=false,tick=0;
globalThis.__growthControlLane={startControl(model,dataset,options){
 assert.equal(options.steps,opts.steps);assert.deepEqual(dataset.train,d.train);let resolve,reject,done=false;
 const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});promise.catch(()=>{});
 job={promise,result:null,error:null,started:true,cancelled:0,get settled(){return done;},
  cancel(message){if(!done){this.cancelled++;done=true;this.error=Error(message);reject(this.error);}}};
 finish=()=>{if(!done){done=true;job.result=structuredClone(control);resolve(job.result);}};
 if(mode==='control-first')finish();else if(mode==='budget'){done=true;job.result=structuredClone(partialControl);resolve(job.result);}
 else if(mode==='unavailable'){done=true;job.started=false;job.error=Object.assign(Error('GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE'),{validationTransport:true,code:'GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE'});reject(job.error);}
 else if(mode==='error'){done=true;job.error=Error('CONTROL_WORK_FAILED');reject(job.error);}
 return job;
},dispose(){}};
try{
 for(mode of ['control-first','candidate-first']){
  const live=[];const result=await core.growCandidateAsync(original,d,{...opts,validationExecution:'parallel',
   onProgress:event=>live.push(event.updates),onGeometryPhase:event=>assert.equal(event.hidden,original.hidden+1),
   onScoreProgress:event=>{if(mode==='candidate-first'&&event.phase==='after'&&event.examples===d.validation.count)setTimeout(finish,5);}});
  assert.equal(result.growthExecution,'parallel');assert.deepEqual(live,[1,2,3]);
  for(const key of ['model','before','after','history','updates','transitions','evaluationTransitions','executedTransitions','samplingTransitions','control','candidate','accepted','matched','trainingFeedback'])assert.deepEqual(result[key],expected[key],key+' '+mode);
  assert.equal(job.cancelled,0);
 }
 mode='budget';const incomplete=await core.growCandidateAsync(original,d,{...opts,validationExecution:'parallel'});
 assert.equal(incomplete.status,'BUDGET');assert.equal(incomplete.matched,false);assert.equal(incomplete.after,null);assert.equal(incomplete.model.hidden,original.hidden);assert.equal(C.describe(incomplete.model).steps,1);
 mode='unavailable';const missing=await core.growCandidateAsync(original,d,{...opts,validationExecution:'auto'});
 assert.equal(missing.growthExecution,'sequential-fallback');assert.deepEqual(missing.model,expected.model);assert.equal(missing.updates,opts.steps*2);
 core.releaseValidationWorker();
 mode='error';await assert.rejects(core.growCandidateAsync(original,d,{...opts,validationExecution:'parallel'}),/CONTROL_WORK_FAILED/);
 mode='cancel';await assert.rejects(core.growCandidateAsync(original,d,{...opts,validationExecution:'parallel',shouldCancel:()=>stop,
  onProgress:event=>{if(event.updates===1)stop=true;}}),/GEOMETRIC_CANCELLED/);assert.equal(job.cancelled,1);stop=false;
 mode='deadline';Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>tick}});
 const budget=await core.growCandidateAsync(original,d,{...opts,budgetMs:10,validationExecution:'parallel',onProgress:event=>{if(event.updates===1)tick=11;}});
 assert.equal(budget.status,'BUDGET');assert.equal(budget.accepted,false);assert.equal(budget.matched,false);assert.equal(budget.after,null);
 assert.equal(budget.model.hidden,original.hidden);assert.equal(budget.workCountersComplete,false);assert.equal(job.cancelled,1);
 assert.equal(plain(original),source);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:priorPerformance});core.releaseValidationWorker();globalThis.Worker=priorWorker;delete globalThis.__growthControlLane;}
""")

    def test_dataset_and_public_model_bounds_reject_ambiguous_or_unsafe_state(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4});
for(const patch of [{bits:8},{scale:512},{context:3},{hidden:3},{hidden:65},{extra:1},{vocab:['a','a']}])assert.throws(()=>C.validateModel({...m,...patch}));
assert.throws(()=>C.forward(m,[1,2,1]),/INPUT/);assert.throws(()=>C.forward(m,[1,2,1,99]),/INPUT/);
const invalid=data();invalid.train.targets[0]=65000;await assert.rejects(C.trainAsync(m,invalid),/DATASET_TOKEN/);
const changed=C.cloneModel(m);alter(changed,'probabilities',0,2);assert.throws(()=>C.validateModel(changed),/PROBABILITY/);
const unsafe=C.cloneModel(m);unsafe.scene.geometry.localPositions.set([0,0,0],0);assert.throws(()=>C.validateModel(unsafe),/DEGENERATE|MARGIN/);
const halfcell=C.cloneModel(m),at=C.inspect(halfcell).pointIds[0]*3;halfcell.scene.geometry.localPositions.set(V.cubeToBall([0,.25,.5]),at);
assert.throws(()=>C.validateModel(halfcell),/MARGIN/);
""")

    def test_xyz_point_edit_changes_actual_learned_memory_and_preserves_every_other_point(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4,seed:91}),source=plain(m),before=C.inspect(m),point=C.inspectPoint(m,0),ids=[0,1,2,1],prediction=C.forward(m,ids);
const moved=C.editPoint(m,0,[.61,-.23,.37]),observed=C.inspectPoint(moved,0),after=C.inspect(moved);
assert.equal(plain(m),source);assert.notDeepEqual(after.words,before.words);assert.notDeepEqual(C.forward(moved,ids).probabilities,prediction.probabilities);
for(let axis=0;axis<3;axis++)assert.notEqual(observed.localPosition[axis],point.localPosition[axis]);
assert.notEqual(Math.hypot(...observed.localPosition),Math.hypot(...point.localPosition));assert.notEqual(observed.localPosition[2],point.localPosition[2]);
assert.deepEqual(moved.scene.geometry.localPositions.subarray(3),m.scene.geometry.localPositions.subarray(3),'another physical point moved');
for(const name of ['seed','rng','steps','transitions'])assert.equal(after[name],before[name]);
const zero=C.editPoint(m,0,[0,0,0]);assert.ok(Math.hypot(...C.inspectPoint(zero,0).localPosition)>0);
assert.throws(()=>C.editPoint(m,0,[2,0,0]),/OUTSIDE/);assert.equal(plain(m),source);
// An invalid token edit is rejected atomically; points storing parameters are
// writable, but token/register domains still belong to the computer contract.
const words=before.words.slice(),token=before.layout.segments.input.offset+1;words[token]=65535;
const decoded=V.read(G.observeGeometry(m.scene.geometry,m.scene.time),{wordCount:words.length}),positions=V.projectLocal(words,decoded.layout,m.scene.geometry.localPositions),span=C.wordSpan(m,token);
assert.equal(span.startPoint,span.endPoint);assert.throws(()=>C.editPoint(m,span.startPoint,positions.subarray(span.startPoint*3,span.startPoint*3+3)),/INPUT_INVALID/);
assert.equal(plain(m),source);
""")

    def test_v1_migration_preserves_all_words_rng_counters_and_exact_next_sgd(self):
        self.run_js(r"""
const legacy=C.createLegacyModel(installation(),vocab,{hidden:4,seed:42});assert.equal(legacy.schema,C.LEGACY_MODEL_SCHEMA);assert.ok(!Object.hasOwn(legacy,'axisBits'));
const trained=await C.trainAsync(legacy,data(),{steps:3}),old=trained.model,oldSource=plain(old),migrated=C.migrateModel(old);
assert.equal(migrated.schema,C.MODEL_SCHEMA);assert.equal(migrated.axisBits,12);assert.equal(C.describe(old).encoding,'phase');assert.equal(C.describe(migrated).encoding,'volume');
assert.deepEqual(C.inspect(migrated).words,C.inspect(old).words);assert.equal(plain(old),oldSource);assert.notEqual(migrated.scene.geometry.localPositions.buffer,old.scene.geometry.localPositions.buffer);
assert.deepEqual(C.forward(migrated,[0,1,2,1]).probabilities,C.forward(old,[0,1,2,1]).probabilities);
const a=await C.trainAsync(old,data(),{steps:1}),b=await C.trainAsync(rebuilt(migrated),data(),{steps:1});
assert.deepEqual(C.inspect(a.model).words,C.inspect(b.model).words);assert.equal(plain(old),oldSource);
assert.equal(plain(C.migrateModel(migrated)),plain(migrated));assert.throws(()=>C.editPoint(old,0,[.1,.2,.3]),/VOLUME_REQUIRED/);
""")

    def test_volume_capacity_word_spans_and_unused_tail_remain_real_geometry(self):
        self.run_js(r"""
const vocabulary=Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),large=C.createModel(installation(256),vocabulary,{hidden:64}),description=C.describe(large);
assert.equal(description.requiredCells,4945);assert.equal(description.requiredPoints,2198);assert.equal(description.encodedBitsPerPoint,36);assert.equal(description.capacity,2304);
assert.throws(()=>C.createLegacyModel(installation(256),vocabulary,{hidden:64}),/CAPACITY/);
const m=C.createModel(installation(),vocab,{hidden:4}),original=C.inspect(m),g=m.scene.geometry;
for(const index of [0,1,2,3,4,8,9,10]){
 const span=C.wordSpan(m,index),bit=index*16;assert.equal(span.startBit,bit%12);assert.equal(span.startAxis,Math.floor((bit%36)/12));
 assert.equal(span.startPoint,original.pointIds[index]);assert.equal(span.bitLength,16);if(bit%36>20)assert.notEqual(span.startPoint,span.endPoint);
}
const snapshot=C.snapshot(m);assert.equal(snapshot.wordSpans.length,4);assert.deepEqual(snapshot.wordSpans,original.wordSpans.slice(original.layout.segments.hidden.offset,original.layout.segments.hidden.offset+4));
const captured=V.read(G.observeGeometry(g,m.scene.time),{wordCount:original.words.length}),lastPoint=C.requiredPoints(4,3)-1,axis=lastPoint*3+2;
captured.layout.axisWords[axis]^=0x800;g.localPositions=V.projectLocal(original.words,captured.layout,g.localPositions);
const before=V.read(G.observeGeometry(g,m.scene.time),{wordCount:original.words.length}),next=C.forward(m,[0,1,2,1]).model,after=V.read(G.observeGeometry(next.scene.geometry,next.scene.time),{wordCount:original.words.length});
assert.equal(after.axisWords[axis]&0xf00,before.axisWords[axis]&0xf00);
for(let p=C.requiredPoints(4,3);p<g.count;p++){const id=(p%g.clouds)*g.pointsPerCloud+Math.floor(p/g.clouds);
 assert.deepEqual(next.scene.geometry.localPositions.subarray(id*3,id*3+3),g.localPositions.subarray(id*3,id*3+3));}
const unusedId=g.count-1,edited=C.editPoint(m,unusedId,[.51,-.17,.23]),transported=C.resizeScene(edited,installation(16,3));
assert.deepEqual(transported.scene.geometry.localPositions,edited.scene.geometry.localPositions,'same-pool carrier transport reset unused XYZ memory');
assert.deepEqual(C.inspect(transported).words,C.inspect(edited).words);
const invalidUnused=C.cloneModel(m);invalidUnused.scene.geometry.localPositions.set([0,0,0],unusedId*3);
assert.throws(()=>C.validateModel(invalidUnused),/MARGIN/);assert.throws(()=>C.forward(invalidUnused,[0,1,2,1]),/MARGIN/,'public instruction skipped full admission');
""")

    def test_active_and_last_unused_point_inspection_always_observes_full_xyz(self):
        self.run_js(r"""
const vocabulary=Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),m=C.createModel(installation(256),vocabulary,{hidden:16}),original=plain(m);
assert.equal(C.describe(m).requiredPoints,620);
for(const id of [0,2303]){
 const point=C.inspectPoint(m,id);assert.equal(point.pointId,id);
 for(const name of ['localPosition','worldPosition','cubePosition','physicalGrid','logicalGrid']){
  assert.equal(point[name].length,3);assert.ok(point[name].every(Number.isFinite),name+' missing actual unused XYZ');}
 assert.deepEqual(point.localPosition,Array.from(m.scene.geometry.localPositions.subarray(id*3,id*3+3)));
}
const moved=C.editPoint(m,2303,[.4,-.3,.2]);assert.notDeepEqual(C.inspectPoint(moved,2303).localPosition,C.inspectPoint(m,2303).localPosition);
assert.deepEqual(C.inspect(moved).words,C.inspect(m).words,'unused point edit changed active words');assert.equal(plain(m),original);
""")

    def test_same_phase_source_reuse_keeps_fresh_verification_and_rejects_stale_observation(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),originalSource=await readFile(url,'utf8');
let source=originalSource.replace(/from '(\.\/[^']+)'/g,(_,p)=>'from '+JSON.stringify(new URL(p,url).href));
source=source.replace('if(observation)need(','if(observation){globalThis.__proof.sources++;if(globalThis.__proof.stale)m.scene.time+=.01;}if(observation)need(');
source=source.replace('const verified=read(m);','globalThis.__proof.verifies++;if(globalThis.__proof.corrupt)m.scene.geometry.localPositions.set(V.snapPosition([.61,-.23,.37]).position,0);const verified=read(m);');
globalThis.__proof={sources:0,verifies:0,stale:false,corrupt:false};
const instrumented=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const m=C.createModel(installation(),vocab,{hidden:4}),original=plain(m),expected=C.forward(m,[0,1,2,1]);
const actual=instrumented.forward(m,[0,1,2,1]);assert.equal(globalThis.__proof.sources,3);assert.equal(globalThis.__proof.verifies,3);
assert.deepEqual(C.inspect(actual.model).words,C.inspect(expected.model).words);assert.equal(plain(actual.model),plain(expected.model));
globalThis.__proof.stale=true;assert.throws(()=>instrumented.forward(m,[0,1,2,1]),/STALE_OBSERVATION/);assert.equal(plain(m),original);
globalThis.__proof.stale=false;globalThis.__proof.corrupt=true;assert.throws(()=>instrumented.forward(m,[0,1,2,1]),/WRITE_MISMATCH/);assert.equal(plain(m),original);
delete globalThis.__proof;
""")

    def test_sampling_round_is_owned_coordinate_state_and_matches_independent_rng_and_sgd(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4,seed:42}),original=plain(m),d=data(),initial=C.inspect(m),round=7;
const zero=await C.trainAsync(m,d,{steps:6,sampleRound:0}),defaulted=await C.trainAsync(m,d,{steps:6});
assert.equal(plain(zero.model),plain(defaulted.model));assert.equal(zero.samplingTransitions,0);
let params=numericParameters(m),rng=(initial.rng+Math.imul(round,0x9e3779b1))>>>0;
const mixed=rng,random=()=>{rng=(rng+0x6d2b79f5)>>>0;let x=Math.imul(rng^(rng>>>15),1|rng);x^=x+Math.imul(x^(x>>>7),61|x);return ((x^(x>>>14))>>>0)/4294967296;};
for(let step=0;step<6;step++){const row=Math.floor(random()*d.train.count),ids=Array.from(d.train.contexts.subarray(row*4,row*4+4));params=numericalSGD(params,numerical(params,ids,4,3),d.train.targets[row],.1,4,3);}
const phases=[],trained=await C.trainAsync(m,d,{steps:6,sampleRound:round,onPhase:r=>phases.push(r)}),actual=C.inspect(trained.model);
assert.equal(phases[0].phase,'SAMPLE_ROUND');assert.equal(phases[0].state.rng,mixed);assert.equal(phases[0].state.steps,0);
for(const name of Object.keys(params))assert.deepEqual(Array.from(actual[name]),params[name]);
assert.equal(actual.rng,rng);assert.equal(actual.steps,6);assert.equal(actual.transitions,25);assert.equal(trained.updates,6);assert.equal(trained.samplingTransitions,1);
assert.equal(trained.executedSamplingTransitions,1);assert.deepEqual(trained.before,zero.before);assert.equal(plain(m),original);
const next=await C.trainAsync(m,d,{steps:6,sampleRound:round+1});assert.notEqual(C.inspect(next.model).rng,actual.rng);
const observed=[],grown=await C.growCandidateAsync(m,d,{steps:2,add:4,sampleRound:round,scene:installation(32),onPhase:r=>{if(r.phase==='SAMPLE_ROUND')observed.push(r.state.rng);}});
assert.deepEqual(observed,[mixed,mixed]);assert.equal(grown.samplingTransitions,2);assert.equal(grown.updates,4);assert.equal(plain(m),original);
for(const value of [-1,1.5,NaN,2**32])await assert.rejects(C.trainAsync(m,d,{steps:1,sampleRound:value}),/SAMPLE_ROUND/);
""")

    def test_sampling_round_budget_and_cancel_never_publish_an_untrained_rng_change(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4}),original=plain(m);let time=0,stop=false;
const budget=await C.trainAsync(m,data(),{steps:2,sampleRound:9,budgetMs:10,now:()=>time,onPhase:r=>{if(r.phase==='SAMPLE_ROUND')time=10;}});
assert.equal(budget.status,'BUDGET');assert.equal(budget.updates,0);assert.equal(budget.samplingTransitions,0);assert.equal(budget.executedSamplingTransitions,1);
assert.equal(plain(budget.model),original);assert.equal(plain(m),original);assert.equal(budget.after,null);
await assert.rejects(C.trainAsync(m,data(),{steps:2,sampleRound:9,shouldCancel:()=>stop,onPhase:r=>{if(r.phase==='SAMPLE_ROUND')stop=true;}}),/CANCELLED/);
assert.equal(plain(m),original);const noUpdates=await C.trainAsync(m,data(),{steps:0,sampleRound:9});assert.equal(plain(noUpdates.model),original);assert.equal(noUpdates.samplingTransitions,0);
time=0;const trained=await C.trainAsync(m,data(),{steps:1,sampleRound:9,budgetMs:10,now:()=>time,onScoreProgress:r=>{if(r.phase==='after')time=10;}});
assert.equal(trained.status,'BUDGET');assert.equal(trained.updates,1);assert.equal(trained.samplingTransitions,1);assert.equal(C.inspect(trained.model).steps,1);assert.equal(plain(m),original);
""")

    def test_geometry_publications_are_verified_throttled_disposable_actual_scenes(self):
        self.run_js(r"""
const m=C.createModel(installation(),vocab,{hidden:4}),original=plain(m),events=[];let time=0;
const trained=await C.trainAsync(m,data(),{steps:2,yieldEvery:1,geometryHz:30,now:()=>time,
 onPhase:()=>{time+=40;},onScoreProgress:()=>{time+=40;},onGeometryPhase:event=>{
  assert.equal(event.verified,true);assert.equal(event.time,event.scene.time);assert.ok(event.phase&&typeof event.scoring==='boolean');
  assert.equal(event.scoring,event.scoringLabel!==null);if(event.scoring)assert.ok(['before','after'].includes(event.scoringLabel));
  const sample={...m,scene:S.cloneScene(event.scene)},observed=C.inspect(sample);
  assert.equal(event.transitions,observed.transitions);assert.equal(event.updates,observed.steps);
  for(const key of S.GEOMETRY_ARRAY_FIELDS)assert.notEqual(event.scene.geometry[key].buffer,m.scene.geometry[key].buffer);
  events.push({phase:event.phase,scoring:event.scoring,label:event.scoringLabel,time});
  for(const key of S.GEOMETRY_ARRAY_FIELDS)event.scene.geometry[key].fill(99);
 }});
assert.ok(events.some(e=>e.scoring)&&events.some(e=>!e.scoring));assert.ok(events.some(e=>e.label==='before')&&events.some(e=>e.label==='after'));
assertCaptureSlots(events.map(event=>event.time),30);
const reference=await C.trainAsync(m,data(),{steps:2,yieldEvery:1});assert.equal(plain(trained.model),plain(reference.model));assert.equal(plain(m),original);
let stop=false;await assert.rejects(C.trainAsync(m,data(),{steps:1,yieldEvery:1,shouldCancel:()=>stop,onGeometryPhase:()=>{stop=true;}}),/CANCELLED/);assert.equal(plain(m),original);
time=0;const budget=await C.trainAsync(m,data(),{steps:1,yieldEvery:1,budgetMs:10,now:()=>time,onGeometryPhase:()=>{time=10;}});
assert.equal(budget.status,'BUDGET');assert.equal(budget.after,null);assert.equal(plain(m),original);
for(const geometryHz of [0,121])await assert.rejects(C.trainAsync(m,data(),{steps:1,geometryHz}),/GEOMETRY_RATE/);
""")

    def test_remote_score_scene_admission_binds_all_words_pose_padding_and_live_input(self):
        self.run_js(r"""
const base=C.createModel(installation(32),vocab,{hidden:4,seed:42});
for(const m of [base,C.attachProgram(base,Uint32Array.of(0x00100073),{ramBytes:256}),archiveModel()]){
 const s=data().validation,source=plain(m),events=[];let tick=0,examples=0;
 const scored=await C.evaluateAsync(m,s,{yieldEvery:1,geometryHz:120,now:()=>tick+=10,
  onScoreProgress:event=>{examples=event.examples;},onGeometryPhase:event=>{
   const admitted=C.admitScoreGeometry(m,s,event,examples);assert.deepEqual(admitted,event);
   for(const name of S.GEOMETRY_ARRAY_FIELDS){assert.notEqual(admitted.scene.geometry[name].buffer,event.scene.geometry[name].buffer);assert.notEqual(admitted.scene.geometry[name].buffer,m.scene.geometry[name].buffer);}
   events.push({event:structuredClone(event),examples});admitted.scene.geometry.localPositions.fill(99);
  }});
 assert.equal(scored.status,'PASS');assert.ok(events.length>=3);assert.equal(plain(m),source);
 const {event,examples:completed}=events[0],bad=change=>{const altered=structuredClone(event);change(altered);assert.throws(()=>C.admitScoreGeometry(m,s,altered,completed));};
 for(const change of [e=>e.hidden++,e=>e.scoring=false,e=>e.scoringLabel='after',e=>e.updates=1,e=>e.transitions++,e=>e.phase='SGD',
  e=>e.time+=.1,e=>e.scene.time+=.1,e=>e.scene.geometry.cloudSpin[0]+=.01,e=>e.scene.geometry.localPositions[e.scene.geometry.localPositions.length-1]=NaN])bad(change);
 assert.throws(()=>C.admitScoreGeometry(m,s,event,completed+1));
 {
  const replace=(event,name,change,index=0)=>{const copy={...m,scene:event.scene},observed=C.inspect(copy),part=observed.layout.segments[name];
   observed.words[part.offset+index]=change(observed.words[part.offset+index]);
   const capture=V.read(G.observeGeometry(copy.scene.geometry,copy.scene.time),{wordCount:observed.words.length});
   event.scene.geometry.localPositions=V.projectLocal(observed.words,capture.layout,copy.scene.geometry.localPositions,{preserveUnchanged:true});};
  for(const name of ['inputW','hiddenBias','outputW','outputBias','seed','rng','steps'])bad(e=>replace(e,name,x=>x^1));
  if(m.machine){for(const name of ['cpuPC','cpuTrapValue','cpuRetired','cpuRAM'])bad(e=>replace(e,name,x=>x^1));bad(e=>replace(e,'cpuRegisters',x=>x^1,2));}
  bad(e=>replace(e,'input',x=>(x+1)%vocab.length));bad(e=>replace(e,'target',()=>0));bad(e=>replace(e,'stage',()=>0));
  bad(e=>{const g=e.scene.geometry,logical=g.count-1,id=(logical%g.clouds)*g.pointsPerCloud+Math.floor(logical/g.clouds);g.localPositions.set(V.snapPosition([.2,.3,.4]).position,id*3);});
  const words=C.inspect(m).words.length,bits=words*16,logical=Math.floor(bits/36),offset=bits%36;
  if(offset){
   bad(e=>{const g=e.scene.geometry,id=(logical%g.clouds)*g.pointsPerCloud+Math.floor(logical/g.clouds),axis=Math.floor(offset/12),bit=offset%12,
    capture=V.read(G.observeGeometry(g,e.scene.time),{wordCount:words}),q=Array.from(V.ballToCube(g.localPositions.subarray(id*3,id*3+3)),x=>Math.floor((x+1)*V.GRID/2));
    q[axis]=((capture.axisWords[logical*3+axis]^(1<<bit))+V.addressOffset(logical,axis))&4095;
    g.localPositions.set(V.cubeToBall(q.map(x=>(2*x+1)/V.GRID-1)),id*3);
    assert.deepEqual(C.inspect({...m,scene:e.scene}).words,C.inspect({...m,scene:event.scene}).words,'padding-only modification leaves model words unchanged');
   });
  }
 }
}
""")

    def test_parallel_after_tail_relays_only_fresh_actual_score_phases_through_shared_cadence(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 shim='export function createValidationLane(){return globalThis.__actualTailLane;}',shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
let source=await readFile(url,'utf8');source=source.replace("import {createValidationLane} from './RelationCloudValidationClient.js';",'import {createValidationLane} from '+JSON.stringify(shimURL)+';')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const core=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),
 m=C.createModel(installation(32),vocab,{hidden:4,seed:42}),d=data(),captures=[],jobs=[];let time=0;
const priorWorker=globalThis.Worker;globalThis.Worker=function PresentWorker(){};
globalThis.__actualTailLane={start(model,split,options){
 let resolve,reject,running=false,done=false,examples=0;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});promise.catch(()=>{});
 const task={promise,result:null,error:null,enabled:false,requested:!!options.shouldPublishGeometry,events:0,get settled(){return done;},
  cancel(message){if(!done){done=true;reject(Error(message));}},
  setGeometryActive(enabled){this.enabled=enabled;if(enabled&&!running)run();return !done;}};
 jobs.push(task);
 async function run(){if(running)return;running=true;
  try{const result=await C.evaluateAsync(model,split,{scoreTerms:options.scoreTerms,yieldEvery:1,geometryHz:120,now:()=>time+=10,
   onScoreProgress:event=>{examples=event.examples;options.onProgress({examples,totalExamples:split.count,transitions:examples*3});},
   ...(options.shouldPublishGeometry?{onGeometryPhase:event=>{
    assert.ok(task.enabled,'No remote capture is requested before local scoring finishes');
    if(options.shouldPublishGeometry()){const geometry=C.admitScoreGeometry(model,split,event,examples);task.events++;
     options.onProgress({examples,totalExamples:split.count,transitions:examples*3,geometry});}
   }}:{})});
   if(!done){done=true;task.result=result;resolve(result);}
  }catch(error){done=true;task.error=error;reject(error);}
 }
 if(!options.shouldPublishGeometry)run();return task;
},dispose(){}};
try{
 const result=await core.trainAsync(m,d,{steps:2,geometryHz:60,yieldEvery:1,validationExecution:'parallel',now:()=>time+=3,
  onGeometryPhase:event=>{
   const observed=C.inspect({...m,scene:event.scene});assert.equal(observed.transitions,event.transitions);assert.equal(observed.steps,event.updates);
   if(jobs[1]?.enabled){assert.equal(event.scoringLabel,'after');assert.equal(event.updates,2);}
   captures.push({time,event:structuredClone(event)});
  }});
 const wanted=await C.trainAsync(m,d,{steps:2,validationExecution:'sequential'});
 assert.deepEqual(result.model,wanted.model);for(const field of ['updates','before','after','history','transitions','evaluationTransitions','executedTransitions'])assert.deepEqual(result[field],wanted[field],field);
 assert.equal(jobs.length,2);assert.ok(jobs[1].events>0);assert.equal(jobs[0].events,0);assert.equal(jobs[1].enabled,false);
 assertCaptureSlots(captures.map(x=>x.time),60);
 // Legacy phase projection and paged guests retain their established scalar
 // score lane; neither requests a volume-only proof it cannot satisfy.
 for(const model of [C.createLegacyModel(installation(32),vocab,{hidden:4,seed:42}),C.attachGuest(m,Uint8Array.of(0x73,0,0x10,0),{entry:0})]){
  const first=jobs.length,result=await core.trainAsync(model,d,{steps:1,yieldEvery:1,validationExecution:'parallel',now:()=>time+=3,onGeometryPhase:()=>{}});
  assert.equal(result.status,'PASS');assert.ok(jobs.slice(first).every(job=>!job.requested&&job.events===0));
 }
}finally{core.releaseValidationWorker();globalThis.Worker=priorWorker;delete globalThis.__actualTailLane;}
""")

    def test_memory_usage_counts_exact_encoded_categories_and_is_reconstructed_not_cached(self):
        self.run_js(r"""
const vocabulary=Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i));
for(const factory of [C.createModel,C.createLegacyModel]){
 const m=factory(installation(256),vocabulary,{hidden:16}),source=plain(m),description=C.describe(m),usage=description.memoryUsage;
 assert.deepEqual([usage.weightsWords,usage.workWords,usage.controlWords,usage.usedWords],[1232,148,13,1393]);
 assert.deepEqual([usage.weightsBytes,usage.workBytes,usage.controlBytes,usage.usedBytes],[2464,296,26,2786]);
 assert.equal(usage.weightsWords+usage.workWords+usage.controlWords,usage.usedWords);
 assert.equal(usage.weightsBytes+usage.workBytes+usage.controlBytes,usage.usedBytes);assert.equal(usage.usedBits,22288);
 assert.equal(usage.capacityPoints,2304);assert.equal(usage.wordBits,16);
 const volume=m.schema===C.MODEL_SCHEMA,bits=volume?36:16;
 assert.equal(usage.encodedBitsPerPoint,bits);assert.equal(usage.capacityBits,2304*bits);
 assert.equal(usage.capacityWords,Math.floor(2304*bits/16));assert.equal(usage.freeBits,2304*bits-22288);
 assert.equal(usage.usedPoints,volume?620:1393);assert.equal(description.geometryBytes,56052);
 assert.equal(description.parameterCount,usage.weightsWords);assert.equal(description.requiredWords,usage.usedWords);
 assert.ok(usage.scope.includes('not a knowledge measure'));assert.ok(!Object.hasOwn(m,'memoryUsage'));
 const reconstructed=rebuilt(m);assert.deepEqual(C.describe(reconstructed).memoryUsage,usage);
 usage.weightsWords=0;usage.usedBits=0;assert.equal(C.describe(m).memoryUsage.weightsWords,1232);assert.equal(plain(m),source);
}
const small=C.describe(C.createModel(installation(),vocab,{hidden:4})).memoryUsage;
assert.deepEqual([small.weightsWords,small.workWords,small.controlWords,small.usedWords],[51,14,13,78]);
const large=C.describe(C.createModel(installation(256),vocabulary,{hidden:64})).memoryUsage;
assert.deepEqual([large.weightsWords,large.workWords,large.controlWords,large.usedWords],[4736,196,13,4945]);
assert.equal(large.usedPoints,2198);assert.equal(large.usedBits,79120);assert.equal(large.freeBits,3824);
""")


    def test_selected_phase_publication_rate_preserves_every_numerical_result(self):
        self.run_js(r"""
const m=C.createModel(installation(32),vocab,{hidden:4,seed:42}),original=plain(m),runs=[];
for(const geometryHz of [30,60,120]){
 let time=0;const times=[];
 const result=await C.trainAsync(m,data(),{steps:4,yieldEvery:1,geometryHz,now:()=>time,
  validationExecution:'sequential',onPhase:()=>{time+=10;},onScoreProgress:()=>{time+=10;},
  onGeometryPhase:event=>{assert.equal(event.verified,true);C.validateModel({...m,scene:event.scene});times.push(time);}});
 assert.equal(result.status,'PASS');assert.equal(result.updates,4);
 // Selected Hz defines nominal slots rather than a minimum quiet interval
 // after each late callback. Numerical quality and source ownership remain.
 assertCaptureSlots(times,geometryHz);
 runs.push({times,model:plain(result.model),history:plain(result.history)});
}
assert.ok(runs[1].times.length>runs[0].times.length);assert.ok(runs[2].times.length>runs[1].times.length);
assert.equal(runs[0].model,runs[1].model);assert.equal(runs[1].model,runs[2].model);
assert.equal(runs[0].history,runs[1].history);assert.equal(runs[1].history,runs[2].history);
assert.equal(plain(m),original);
""")

    def test_native_and_channel_turns_service_pause_timers_without_changing_the_source(self):
        self.run_js(r"""
const m=C.createModel(installation(32),vocab,{hidden:4,seed:42}),before=plain(m),
 realPerformance=globalThis.performance,realScheduler=Object.getOwnPropertyDescriptor(globalThis,'scheduler'),realTimeout=globalThis.setTimeout;
let tick=10000;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>tick}});
try{
 for(const native of [true,false]){
  let pause=false,turns=0,timers=0,updates=0;
  Object.defineProperty(globalThis,'scheduler',{configurable:true,value:native?{yield:()=>{turns++;return Promise.resolve();}}:undefined});
  globalThis.setTimeout=(callback,delay)=>{timers++;return realTimeout(callback,delay);};
  await assert.rejects(C.trainAsync(m,data(),{steps:1000,yieldEvery:1,shouldCancel:()=>pause,
   onScoreProgress:()=>{tick+=10;},onProgress:event=>{updates=event.updates;tick+=10;if(updates===2)realTimeout(()=>{pause=true;},0);}
  }),/GEOMETRIC_CANCELLED/);
  assert.ok(timers>0,'An explicit timer must service input even with priority native continuations');
  if(native)assert.ok(turns>0);assert.ok(updates>=2&&updates<1000);assert.equal(plain(m),before);
  tick+=100;
 }
}finally{
 Object.defineProperty(globalThis,'performance',{configurable:true,value:realPerformance});globalThis.setTimeout=realTimeout;
 if(realScheduler)Object.defineProperty(globalThis,'scheduler',realScheduler);else delete globalThis.scheduler;
}
""")

    def test_publication_interval_does_not_add_its_own_verification_and_callback_cost(self):
        self.run_js(r"""
const m=C.createModel(installation(32),vocab,{hidden:4,seed:42});let time=0;const times=[];
const result=await C.trainAsync(m,data(),{steps:8,yieldEvery:1,geometryHz:60,now:()=>time,
 onPhase:()=>{time+=5;},onScoreProgress:()=>{time+=5;},onGeometryPhase:()=>{times.push(time);time+=12;}});
assert.equal(result.status,'PASS');assert.ok(times.length>4);
const gaps=times.slice(1).map((value,i)=>value-times[i]);
assertCaptureSlots(times,60);
assert.ok(Math.min(...gaps)<1000/60+12,'Publication cost must not be added to the requested interval');
""")

    def test_visible_frame_turn_services_pause_and_bounded_missing_frame_fallback(self):
        self.run_js(r"""
const m=C.createModel(installation(32),vocab,{hidden:4,seed:42}),before=plain(m),
 original={performance:globalThis.performance,document:globalThis.document,raf:globalThis.requestAnimationFrame,
  cancel:globalThis.cancelAnimationFrame,scheduler:Object.getOwnPropertyDescriptor(globalThis,'scheduler')};
let tick=20000;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>tick}});
globalThis.document={hidden:false};Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{yield:()=>Promise.resolve()}});
try{
 for(const delivered of [true,false]){
  let pause=false,frames=0,cancels=0,updates=0;
  globalThis.requestAnimationFrame=callback=>{frames++;if(delivered)setTimeout(callback,0);return frames;};
  globalThis.cancelAnimationFrame=()=>{cancels++;};
  await assert.rejects(C.trainAsync(m,data(),{steps:1000,yieldEvery:1,shouldCancel:()=>pause,
   onScoreProgress:()=>{tick+=10;},onProgress:event=>{updates=event.updates;tick+=10;if(updates===2)setTimeout(()=>{pause=true;},0);}
  }),/GEOMETRIC_CANCELLED/);
  assert.ok(frames>0);assert.ok(cancels>0);assert.ok(updates>=2&&updates<1000);assert.equal(plain(m),before);tick+=100;
 }
}finally{
 Object.defineProperty(globalThis,'performance',{configurable:true,value:original.performance});globalThis.document=original.document;
 globalThis.requestAnimationFrame=original.raf;globalThis.cancelAnimationFrame=original.cancel;
 if(original.scheduler)Object.defineProperty(globalThis,'scheduler',original.scheduler);else delete globalThis.scheduler;
}
""")

    def test_visible_background_tasks_are_bounded_cancelled_and_preserve_the_source(self):
        self.run_js(r"""
const m=C.createModel(installation(32),vocab,{hidden:4,seed:42}),before=plain(m),
 original={document:globalThis.document,scheduler:Object.getOwnPropertyDescriptor(globalThis,'scheduler')};
globalThis.document={hidden:false};
try{
 for(const delivered of [true,false]){
  let pause=false,calls=0,updates=0;const signals=[];
  Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{postTask:(callback,options)=>{
   calls++;assert.equal(options.priority,'background');signals.push(options.signal);
   return new Promise((resolve,reject)=>{
    options.signal.addEventListener('abort',()=>{reject(new Error('ABORTED_OWNED_TASK'));},{once:true});
    if(delivered)setTimeout(()=>{if(!options.signal.aborted){callback();resolve();}},0);
   });
  }}});
  const timer=delivered?null:setTimeout(()=>{pause=true;},5);
  try{await assert.rejects(C.trainAsync(m,data(),{steps:1000,yieldEvery:1,shouldCancel:()=>pause,
   onProgress:event=>{updates=event.updates;if(updates===2)setTimeout(()=>{pause=true;},0);}
  }),/GEOMETRIC_CANCELLED/);}finally{if(timer!==null)clearTimeout(timer);}
  assert.ok(calls>0);assert.ok(signals.every(signal=>signal.aborted),'No scheduled continuation survives operation cancellation');
  assert.equal(plain(m),before);assert.ok(updates<1000);
 }
}finally{
 globalThis.document=original.document;
 if(original.scheduler)Object.defineProperty(globalThis,'scheduler',original.scheduler);else delete globalThis.scheduler;
}
""")

    def test_score_owner_reuses_only_private_archive_and_observes_every_fresh_primary_snapshot(self):
        self.run_js(r"""
const m=archiveModel(),s=makeSplit(Array.from({length:8},(_,i)=>[[0,i%2+1,0,i%2+1],i%2+1]));
s.groups=Array.from({length:8},(_,i)=>i%2?'even':'odd');
assert.equal((await inScoreWorker(String.raw`
globalThis.__scoreAdmissions=0;globalThis.__scorePrimaryChecks=0;
const owner=C.createOwnedScoreExecution(),opts={budgetMs:1000,execution:'prepared',yieldEvery:1,scoreTerms:true},before=structuredClone(m),
 compare=(actual,expected)=>{assert.equal(actual.status,'PASS');assert.equal(actual.transitions,s.count*3);
  for(const key of ['loss','accuracy','examples','groupedMetrics','perExampleLosses'])assert.deepEqual(actual[key],expected[key],key);};
try{
 const expected=C.evaluate(m,s);globalThis.__scoreAdmissions=0;globalThis.__scorePrimaryChecks=0;
 compare(await C.evaluateOwnedScoreAsync(owner,m,s,opts),expected);
 assert.equal(globalThis.__scoreAdmissions,1);assert.equal(globalThis.__scorePrimaryChecks,1);
 const fresh=(await C.trainAsync(m,{vocab:m.vocab,context:m.context,train:s,validation:s},
  {steps:2,learningRate:.25,validationExecution:'sequential'})).model,wanted=C.evaluate(fresh,s);
 assert.notEqual(wanted.loss,expected.loss,'The fixture must exercise changed learned coordinates');
 globalThis.__scoreAdmissions=0;globalThis.__scorePrimaryChecks=0;
 const rows=structuredClone(s),pending=C.evaluateOwnedScoreAsync(owner,fresh,rows,opts);
 await assert.rejects(C.evaluateOwnedScoreAsync(owner,m,s,opts),/EXECUTION_BUSY/);
 fresh.files.pages[13].positions.fill(NaN);fresh.scene.geometry.localPositions.fill(NaN);rows.contexts.fill(65000);rows.targets.fill(65000);
 compare(await pending,wanted);assert.equal(globalThis.__scoreAdmissions,0);assert.equal(globalThis.__scorePrimaryChecks,1);
 globalThis.__scoreAdmissions=0;compare(await C.evaluateOwnedScoreAsync(owner,m,s,opts),expected);
 assert.equal(globalThis.__scoreAdmissions,0,'Caller mutation escaped into the protected archive');assert.deepEqual(m,before);
 assert.throws(()=>C.snapshotOwnedExecution(owner),/OWNED_EXECUTION_INVALID/);
 await assert.rejects(C.runOwnedExecutionAsync(owner,'train',{},opts),/OWNED_EXECUTION_INVALID/);
 const trainOwner=C.createOwnedExecution(m);
 try{
  await C.runOwnedExecutionAsync(trainOwner,'train',{vocab:m.vocab,context:m.context,train:s,validation:s},
   {steps:1,validationExecution:'sequential'});
  const pendingTrain=C.snapshotOwnedExecution(trainOwner,{candidate:true});
  await assert.rejects(C.evaluateOwnedScoreAsync(trainOwner,m,s,opts),/OWNED_EXECUTION_INVALID/);
  assert.deepEqual(C.snapshotOwnedExecution(trainOwner,{candidate:true}),pendingTrain);C.settleOwnedExecution(trainOwner,false);
 }finally{C.releaseOwnedExecution(trainOwner);}
 await assert.rejects(C.evaluateOwnedScoreAsync({},m,s,opts),/OWNED_EXECUTION_INVALID/);
 const clockError=Error('OWNED_SCORE_CLOCK');await assert.rejects(C.evaluateOwnedScoreAsync(owner,m,s,{...opts,now:()=>{throw clockError;}}),error=>error===clockError);
 compare(await C.evaluateOwnedScoreAsync(owner,m,s,opts),expected);
}finally{C.releaseOwnedExecution(owner);}
await assert.rejects(C.evaluateOwnedScoreAsync(owner,m,s,opts),/OWNED_EXECUTION_INVALID/);
const replacement=C.createOwnedScoreExecution();globalThis.__scoreAdmissions=0;
try{await C.evaluateOwnedScoreAsync(replacement,m,s,opts);assert.equal(globalThis.__scoreAdmissions,1,'A new source lifetime must not inherit another owner admission');}
finally{C.releaseOwnedExecution(replacement);}
`,m,s,await countedScoreModule())).ok,true);
assert.throws(()=>C.createOwnedScoreExecution(),/SCORE_OWNER_SCOPE_INVALID/);
""")

    def test_score_owner_rechecks_archive_forgeries_pose_and_ineligible_requests_and_cancels_cleanly(self):
        self.run_js(r"""
const m=archiveModel(),s=makeSplit([[[0,1,0,1],1],[[0,2,0,2],2]]);
assert.equal((await inScoreWorker(String.raw`
globalThis.__scoreAdmissions=0;globalThis.__scorePrimaryChecks=0;
const owner=C.createOwnedScoreExecution(),opts={budgetMs:1000,execution:'prepared',yieldEvery:1,admitted:true,filesAdmitted:true};
try{
 await C.evaluateOwnedScoreAsync(owner,m,s,opts);
 const changed=structuredClone(m);changed.files.pages[13].positions[0]+=2**-22;C.validateModel(changed);
 assert.notEqual(changed.files.pages[13].positions[0],m.files.pages[13].positions[0]);
 globalThis.__scoreAdmissions=0;await C.evaluateOwnedScoreAsync(owner,changed,s,opts);
 assert.equal(globalThis.__scoreAdmissions,1,'Even same-word coordinate changes require full archive admission');
 const badHeader=structuredClone(changed),v=badHeader.files.pages[0].positions[0];badHeader.files.pages[0].positions[0]+=v<0?1/2048:-1/2048;
 await assert.rejects(C.evaluateOwnedScoreAsync(owner,badHeader,s,opts),/GEOMETRIC_FILES_HEADER_INVALID/);
 const malformed=[];
 for(const mutate of [x=>{x.files.pages[13].positions[0]=NaN;},x=>{x.files.pages[13].positions[0]=-0;},
  x=>{x.files.pages[13].positions=new Float64Array(x.files.pages[13].positions);},x=>{x.files.pages[13].extra=1;},
  x=>{x.files.schema='forged';},x=>{x.files.byteLength-=4;},
  x=>{x.files.pages[13].index=x.files.pages[12].index;},x=>{x.files.pages[13].positions=x.files.pages[12].positions;},
  x=>{x.scene.geometry.localPositions.fill(NaN);}]){const value=structuredClone(changed);mutate(value);malformed.push(value);}
 for(const value of malformed){let expected;try{C.evaluate(value,s);}catch(error){expected=error;}
  assert.ok(expected);await assert.rejects(C.evaluateOwnedScoreAsync(owner,value,s,opts),error=>error.constructor===expected.constructor&&error.message===expected.message);}
 globalThis.__scoreAdmissions=0;await C.evaluateOwnedScoreAsync(owner,changed,s,opts);
 assert.equal(globalThis.__scoreAdmissions,0,'Rejected forgeries invalidated the protected valid source');
 const moved=structuredClone(changed);moved.files.pages[13].index++;C.validateModel(moved);globalThis.__scoreAdmissions=0;
 await C.evaluateOwnedScoreAsync(owner,moved,s,opts);assert.equal(globalThis.__scoreAdmissions,1,'Changed page indices cannot reuse coordinate admission');
 const posed=structuredClone(moved);posed.scene.time=1.75;C.validateModel(posed);globalThis.__scoreAdmissions=0;
 await C.evaluateOwnedScoreAsync(owner,posed,s,opts);assert.equal(globalThis.__scoreAdmissions,1,'Changed actual pose must receive full archive admission');
 for(const override of [{budgetMs:0},{budgetMs:15001},{execution:'reference'}]){
  globalThis.__scoreAdmissions=0;await C.evaluateOwnedScoreAsync(owner,posed,s,{...opts,...override});assert.ok(globalThis.__scoreAdmissions>0);}
 const large={count:65,context:m.context,contexts:new Uint16Array(65*m.context),targets:new Uint16Array(65)};
 globalThis.__scoreAdmissions=0;await C.evaluateOwnedScoreAsync(owner,posed,large,opts);assert.ok(globalThis.__scoreAdmissions>0);
 globalThis.name='another-score';assert.throws(()=>C.createOwnedScoreExecution(),/SCORE_OWNER_SCOPE_INVALID/);
 globalThis.__scoreAdmissions=0;await C.evaluateOwnedScoreAsync(owner,posed,s,opts);assert.ok(globalThis.__scoreAdmissions>0);globalThis.name='gg-geometric-score';
 let cancel=false;await assert.rejects(C.evaluateOwnedScoreAsync(owner,posed,s,{...opts,shouldCancel:()=>cancel,onScoreProgress:()=>{cancel=true;}}),/GEOMETRIC_CANCELLED/);
 await C.evaluateOwnedScoreAsync(owner,posed,s,opts);
 let time=0;const stopped=await C.evaluateOwnedScoreAsync(owner,posed,s,{...opts,budgetMs:10,now:()=>time,onScoreProgress:()=>{time=10;}});
 assert.equal(stopped.status,'BUDGET');assert.equal(stopped.metricsComplete,false);assert.equal(stopped.loss,null);
 const pending=C.evaluateOwnedScoreAsync(owner,posed,s,opts);C.releaseOwnedExecution(owner);await assert.rejects(pending,/GEOMETRIC_CANCELLED/);
}finally{C.releaseOwnedExecution(owner);}
const releasedByCallback=C.createOwnedScoreExecution();let checks=0;
await assert.rejects(C.evaluateOwnedScoreAsync(releasedByCallback,m,s,{...opts,shouldCancel:()=>{
 if(++checks===3)C.releaseOwnedExecution(releasedByCallback);return false;
}}),error=>error.constructor===Error&&error.message==='GEOMETRIC_CANCELLED');assert.equal(checks,3);
`,m,s,await countedScoreModule())).ok,true);
""")

    def test_bounded_score_worker_preserves_exact_scores_owned_inputs_and_real_task_cancellation(self):
        self.run_js(r"""
const m=archiveModel(),s=makeSplit(Array.from({length:64},(_,i)=>[[0,i%2+1,0,i%2+1],i%2+1]));
s.groups=Array.from({length:64},(_,i)=>i%2?'even':'odd');
assert.equal((await inScoreWorker(String.raw`
const before=structuredClone(m),expected=C.evaluate(m,s),options={budgetMs:1000,execution:'prepared',yieldEvery:1,scoreTerms:true};
const result=await C.evaluateAsync(m,s,{...options,onScoreProgress:()=>{tick+=3;}});
assert.equal(result.status,'PASS');assert.equal(result.metricsComplete,true);assert.equal(result.transitions,192);
for(const key of ['loss','accuracy','examples','groupedMetrics','perExampleLosses'])assert.deepEqual(result[key],expected[key]);
assert.deepEqual(m,before);assert.ok(nativeTurns>0&&timerTurns>0,'Both native task turns and the fairness timer must run');
assert.ok(nativeTurns+timerTurns<40,'A bounded score worker must batch short coordinate phases');
// Every caller-owned buffer was captured before the first score callback.
reset();const input=structuredClone(m),rows=structuredClone(s);let changed=false;
const captured=await C.evaluateAsync(input,rows,{...options,onScoreProgress:()=>{
 tick+=3;if(!changed){changed=true;input.files.pages[13].positions.fill(NaN);input.scene.geometry.localPositions.fill(NaN);rows.contexts.fill(65000);rows.targets.fill(65000);}
}});
assert.equal(captured.loss,expected.loss);assert.deepEqual(captured.perExampleLosses,expected.perExampleLosses);
// A queued real timer must interrupt even though intermediate phase awaits
// can resolve as microtasks. The compulsory fairness turn services that timer.
reset();let pause=false,examples=0,pauseTimer=null;
try{await assert.rejects(C.evaluateAsync(m,s,{...options,shouldCancel:()=>pause,onScoreProgress:event=>{
 examples=event.examples;tick+=3;if(examples===1)pauseTimer=actualTimer(()=>{pause=true;},0);
}}),/GEOMETRIC_CANCELLED/);}
finally{if(pauseTimer!==null)clearTimeout(pauseTimer);}
assert.ok(pause&&examples>0&&examples<64);assert.ok(timerTurns>0);assert.deepEqual(m,before);
reset();let budgetClock=0;
const stopped=await C.evaluateAsync(m,s,{...options,budgetMs:10,now:()=>budgetClock,onScoreProgress:()=>{budgetClock=10;}});
assert.equal(stopped.status,'BUDGET');assert.equal(stopped.metricsComplete,false);assert.equal(stopped.loss,null);assert.equal(stopped.examples,1);
assert.deepEqual(m,before);
`,m,s)).ok,true);
""")

    def test_score_worker_batching_requires_private_admission_role_realm_and_finite_small_split(self):
        self.run_js(r"""
const m=C.createModel(installation(32),vocab,{hidden:4,seed:42}),s=makeSplit([[[0,1,0,1],1]]);
assert.equal((await inScoreWorker(String.raw`
const before=structuredClone(m),base={budgetMs:1000,execution:'prepared',yieldEvery:1,admitted:true,ownedScore:true};
async function ordinary(split=s,options={}){
 reset();const result=await C.evaluateAsync(m,split,{...base,...options});assert.equal(result.status,'PASS');
 assert.equal(nativeTurns+timerTurns,3*split.count,'An ineligible score operation must retain the ordinary phase turns');
 assert.deepEqual(m,before);
}
globalThis.name='another-score';await ordinary();globalThis.name='gg-geometric-score';
globalThis.DedicatedWorkerGlobalScope=class NotThisRealm{};await ordinary();globalThis.DedicatedWorkerGlobalScope=DedicatedScope;
globalThis.document={hidden:true};await ordinary();delete globalThis.document;
await ordinary(s,{execution:'reference'});await ordinary(s,{budgetMs:0});await ordinary(s,{budgetMs:15001});
const large={count:65,context:m.context,contexts:new Uint16Array(65*m.context),targets:new Uint16Array(65)};await ordinary(large);
// A caller flag cannot grant the private evaluateAsync mark to input/window
// operations in the very same otherwise eligible dedicated worker realm.
for(const operation of [()=>C.predictAsync(m,[0,1,0,1],base),()=>C.observeAsync(m,[1],base)]){
 reset();assert.equal((await operation()).status,'PASS');assert.equal(nativeTurns+timerTurns,3);assert.deepEqual(m,before);
}
reset();const invalid={...s,targets:Uint16Array.of(65000)};
await assert.rejects(C.evaluateAsync(m,invalid,base),/DATASET_TOKEN_INVALID/);assert.equal(nativeTurns+timerTurns,0);
reset();assert.equal((await C.predictAsync(m,[0,1,0,1],base)).status,'PASS');assert.equal(nativeTurns+timerTurns,3);
`,m,s)).ok,true);
""")

    def test_worker_name_alone_cannot_disable_main_realm_fairness(self):
        self.run_js(r"""
const m=C.createModel(installation(32),vocab,{hidden:4,seed:42}),before=plain(m),
 names=['name','postMessage','DedicatedWorkerGlobalScope','scheduler','performance','document'],saved=new Map(names.map(key=>[key,Object.getOwnPropertyDescriptor(globalThis,key)]));
let tick=30000,pause=false,turns=0;
try{
 Object.defineProperty(globalThis,'name',{configurable:true,value:'gg-geometric-compute'});
 Object.defineProperty(globalThis,'document',{configurable:true,value:undefined});
 Object.defineProperty(globalThis,'postMessage',{configurable:true,value:()=>{}});
 Object.defineProperty(globalThis,'DedicatedWorkerGlobalScope',{configurable:true,value:class NotThisRealm{}});
 Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>tick}});
 Object.defineProperty(globalThis,'scheduler',{configurable:true,value:{yield:()=>{turns++;return Promise.resolve();}}});
 await assert.rejects(C.trainAsync(m,data(),{steps:64,budgetMs:1000,yieldEvery:1,shouldCancel:()=>pause,
  onScoreProgress:()=>{tick+=10;},onProgress:event=>{tick+=10;if(event.updates===2)setTimeout(()=>{pause=true;},0);}
 }),/GEOMETRIC_CANCELLED/);
 assert.ok(turns>0,'An ordinary realm with the worker name must still yield fairly');assert.equal(plain(m),before);
 Object.defineProperty(globalThis,'name',{configurable:true,value:'gg-geometric-score'});tick+=100;pause=false;turns=0;
 const score=makeSplit(Array.from({length:64},()=>[[0,1,0,1],1]));
 await assert.rejects(C.evaluateAsync(m,score,{budgetMs:1000,yieldEvery:1,shouldCancel:()=>pause,
  onScoreProgress:event=>{tick+=10;if(event.examples===2)setTimeout(()=>{pause=true;},0);}
 }),/GEOMETRIC_CANCELLED/);
 assert.ok(turns>0,'A main realm cannot gain score batching by adopting the worker name');assert.equal(plain(m),before);
}finally{for(const key of names){const descriptor=saved.get(key);if(descriptor)Object.defineProperty(globalThis,key,descriptor);else delete globalThis[key];}}
""")

    def test_description_observation_reuses_the_same_admitted_world_snapshot_without_changing_default(self):
        self.run_js(r"""
for(const factory of [C.createModel,C.createLegacyModel]){
 const m=factory(installation(32),vocab,{hidden:4,seed:42}),before=plain(m),normal=C.describe(m),
  explicit=C.describe(m,{includeObservation:false}),included=C.describe(m,{includeObservation:true}),
  {observation,...metadata}=included;
 assert.deepEqual(normal,explicit);assert.equal(Object.hasOwn(normal,'observation'),false);
 assert.deepEqual(metadata,normal);assert.deepEqual(observation,G.observeGeometry(m.scene.geometry,m.scene.time));
 assert.equal(plain(m),before);
}
""")

    def test_description_observation_never_aliases_authoritative_arrays_and_keeps_full_admission(self):
        self.run_js(r"""
const m=C.createModel(installation(32),vocab,{hidden:4,seed:42}),before=plain(m),
 first=C.describe(m,{includeObservation:true}).observation,second=C.describe(m,{includeObservation:true}).observation,
 arrays=snapshot=>[snapshot.positions,snapshot.references,snapshot.pose.centers,snapshot.pose.frames],
 sourceBuffers=new Set(S.GEOMETRY_ARRAY_FIELDS.map(key=>m.scene.geometry[key].buffer)),seen=new Set();
for(const array of [...arrays(first),...arrays(second)]){
 assert.equal(sourceBuffers.has(array.buffer),false);assert.equal(seen.has(array.buffer),false);seen.add(array.buffer);
}
for(const array of arrays(first))array.fill(NaN);
assert.deepEqual(second,G.observeGeometry(m.scene.geometry,m.scene.time));assert.equal(plain(m),before);C.validateModel(m);
const corrupt=C.cloneModel(m);corrupt.scene.geometry.localPositions.set([0,0,0],0);let normalError=null,observedError=null;
try{C.describe(corrupt);}catch(error){normalError=error.message;}
try{C.describe(corrupt,{includeObservation:true});}catch(error){observedError=error.message;}
assert.ok(normalError);assert.equal(observedError,normalError);
assert.throws(()=>C.describe(m,{includeObservation:1}),/GEOMETRIC_OPTIONS_INVALID/);
""")

    def test_description_fuses_full_scene_observation_reuses_local_layout_and_preserves_reports_and_failures(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),current=await readFile(url,'utf8'),
 oldSegment="function segment(m,words,name){const l=(preparedRuns.get(m)?.layout??layout(m)).segments[name];return words.subarray(l.offset,l.offset+l.length);}",
 oldCounter="function counter(m,words,name){let n=0,factor=1;for(const value of segment(m,words,name)){n+=value*factor;factor*=MODULUS;}return n;}",
 capture='const snapshot=capture?S.observeScene(m.scene):(S.validateScene(m.scene),null);',
 byteSum='S.GEOMETRY_ARRAY_FIELDS.reduce((sum,key)=>sum+m.scene.geometry[key].byteLength,0)';
assert.ok(current.includes(capture)&&current.includes(byteSum));
// Restore only the retired descriptor/validation hot path in RAM. All other
// current kernels remain identical; this is a semantic oracle, not a timing
// reconstruction of an entire historical application revision.
let retired=current.replace(/^function segment\(m,words,name,knownLayout=null\)\{[^\n]*\}/m,oldSegment)
 .replace(/^function counter\(m,words,name,knownLayout=null\)\{[^\n]*\}/m,oldCounter)
 .replace(capture,'S.validateScene(m.scene);const snapshot=null;').replace(byteSum,'S.sceneBytes(m.scene)');
assert.notEqual(retired,current);retired=retired.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const previous=await import('data:text/javascript;base64,'+Buffer.from(retired).toString('base64')),
 base=C.createModel(installation(64),vocab,{hidden:4,seed:42}),legacy=C.createLegacyModel(installation(64),vocab,{hidden:4,seed:42}),
 symbols=['�',...Array.from({length:63},(_,i)=>String.fromCodePoint(0x100+i))],
 large=C.createModel(installation(576),symbols,{hidden:94,context:16,seed:42}),
 cpu=C.attachProgram(base,Uint32Array.of(0x00100073),{ramBytes:256}),guest=C.attachGuest(base,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 archive=archiveModel(),models=[base,legacy,large,cpu,guest,archive];
for(const model of models){
 const before=plain(model);
 for(const includeObservation of [false,true])assert.deepEqual(C.describe(model,{includeObservation}),previous.describe(model,{includeObservation}));
 assert.equal(plain(model),before,'readonly reporting mutated admitted coordinates');
}
assert.deepEqual((await C.admitModelAsync(base)).description,previous.describe(base));
const owner=C.createOwnedExecution(archive);
try{assert.deepEqual((await C.admitOwnedSnapshotAsync(owner,archive)).description,previous.describe(archive));}
finally{C.releaseOwnedExecution(owner);}
const invalid=[];
for(const mutate of [m=>m.scene.geometry.localPositions.fill(0,m.scene.geometry.localPositions.length-3),
 m=>m.scene.geometry.localPositions[m.scene.geometry.localPositions.length-1]=NaN,
 m=>m.scene.geometry.localPositions.set([1,1,1],m.scene.geometry.localPositions.length-3),
 m=>m.scene.geometry.pointSpin[m.scene.geometry.pointSpin.length-1]=1,
 m=>m.scene.geometry.frames[0]=.5,m=>m.scene.geometry.pointSpin=m.scene.geometry.localPositions,
 m=>m.scene.geometry.localPositions=Float64Array.from(m.scene.geometry.localPositions),
 m=>m.scene.roles={schema:'gg.cloud-language.roles.v1',baseVocab:3,hiddenBank:4}]){
 const model=structuredClone(base);mutate(model);invalid.push(model);
}
function setWord(model,name,index,value){
 const state=C.inspect(model),raw=V.read(G.observeGeometry(model.scene.geometry,model.scene.time),{wordCount:state.words.length});
 state.words[state.layout.segments[name].offset+index]=value;model.scene.geometry.localPositions=V.projectLocal(state.words,raw.layout,model.scene.geometry.localPositions);
}
for(const [name,value] of [['input',4],['answer',4],['target',4],['stage',5],['hidden',2048],['probabilities',2048]]){
 const model=structuredClone(base);setWord(model,name,0,value);invalid.push(model);
}
for(const [valid,name,index,value] of [[cpu,'cpuRegisters',0,1],[cpu,'cpuTrapCode',0,10],[guest,'cpuDevices',2,32]]){
 const model=structuredClone(valid);setWord(model,name,index,value);invalid.push(model);
}
const badArchive=structuredClone(archive);badArchive.files.pages[13].positions[0]=NaN;invalid.push(badArchive);
for(const model of invalid)for(const includeObservation of [false,true]){
 let oldError,newError;try{previous.describe(model,{includeObservation});}catch(error){oldError=error;}
 try{C.describe(model,{includeObservation});}catch(error){newError=error;}
 assert.ok(oldError&&newError,'fresh full primary/filler admission was skipped');
 assert.equal(newError.constructor,oldError.constructor);assert.equal(newError.message,oldError.message);
}
const sceneURL=new URL('./RelationCloudLanguageScene.js',url).href,
 shim='import * as actual from '+JSON.stringify(sceneURL)+';export * from '+JSON.stringify(sceneURL)+';'
  +'export function observeScene(...args){globalThis.__descriptionAudit.observations++;return actual.observeScene(...args);}'
  +'export function sceneBytes(...args){globalThis.__descriptionAudit.sizeValidations++;return actual.sceneBytes(...args);}',
 shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
let counted=current.replace("import * as S from './RelationCloudLanguageScene.js';",'import * as S from '+JSON.stringify(shimURL)+';')
 .replace('function layout(m){','function layout(m){globalThis.__descriptionAudit.layouts++;')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
globalThis.__descriptionAudit={layouts:0,observations:0,sizeValidations:0};
try{
 const measured=await import('data:text/javascript;base64,'+Buffer.from(counted).toString('base64'));
 for(const model of models){
  __descriptionAudit.layouts=__descriptionAudit.observations=__descriptionAudit.sizeValidations=0;
  assert.deepEqual(measured.describe(model,{includeObservation:true}),C.describe(model,{includeObservation:true}));
  assert.equal(__descriptionAudit.observations,1,'fresh full scene observation must run once');
  assert.equal(__descriptionAudit.sizeValidations,0,'byte reporting repeated full scene validation');
  assert.ok(__descriptionAudit.layouts<=3,'one synchronous report rebuilt its layout for every segment/counter');
 }
}finally{delete globalThis.__descriptionAudit;}
""",timeout=90)

    def test_lean_admission_preserves_long_context_inspection_clone_and_unused_cell_rejection(self):
        self.run_js(r"""
const symbols=Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),
 m=C.createModel(installation(448),symbols,{hidden:76,context:16,seed:42}),original=plain(m),
 inspected=C.inspect(m),described=C.describe(m,{includeObservation:true}),
 full=V.read(described.observation,{wordCount:inspected.words.length});
assert.deepEqual(inspected.words,full.words);assert.equal(full.diagnostics.fullAdmission,true);
assert.deepEqual(described.observation,G.observeGeometry(m.scene.geometry,m.scene.time));
assert.equal(C.validateModel(m),m);const cloned=await C.cloneModelAsync(m);assert.deepEqual(cloned,m);
for(const name of S.GEOMETRY_ARRAY_FIELDS)assert.notEqual(cloned.scene.geometry[name].buffer,m.scene.geometry[name].buffer);
for(const id of [0,m.scene.geometry.count-1]){
 const point=C.inspectPoint(m,id),g=m.scene.geometry,logical=(id%g.pointsPerCloud)*g.clouds+Math.floor(id/g.pointsPerCloud);
 assert.deepEqual(point.cubePosition,Array.from(full.cubePositions.subarray(id*3,id*3+3)));
 assert.deepEqual(point.physicalGrid,Array.from(full.physicalGrid.subarray(logical*3,logical*3+3)));
}
assert.equal(plain(m),original);
const corrupt=C.cloneModel(m);corrupt.scene.geometry.localPositions.fill(0,corrupt.scene.geometry.localPositions.length-3);
assert.throws(()=>C.validateModel(corrupt),/READ_MARGIN_UNSAFE/);
assert.throws(()=>C.describe(corrupt,{includeObservation:true}),/READ_MARGIN_UNSAFE/);
await assert.rejects(C.cloneModelAsync(corrupt),/READ_MARGIN_UNSAFE/);
await assert.rejects(C.cloneModelAsync(m,{shouldCancel:()=>true}),/CANCELLED/);
""")

    def test_coordinate_read_optimization_matches_retired_allocations_and_reports_timing(self):
        output=self.run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),
 vurl=new URL('./qml/components/engine/RelationCloudVolumeGeometry.js',import.meta.url),
 curl=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 currentVolume=await readFile(vurl,'utf8'),core=await readFile(curl,'utf8');
// Selectively restore retired prepared-reader allocations on the current
// learner in RAM. Other current admission/read-only optimizations stay active;
// this is not a reconstruction of the complete historical pre-088 source.
for(const marker of ['physicalGrid=subset?null:','const radius=radialRadius;','layout:subset?null:'])assert.ok(currentVolume.includes(marker));
const previousVolume=currentVolume.replace('physicalGrid=subset?null:','physicalGrid=subset?.verifyOnly?null:')
 .replace('const radius=radialRadius;','const radius=Math.hypot(lx,ly,lz);').replace('layout:subset?null:','layout:subset?.verifyOnly?null:'),
 previousCore=core.replace(/function outcome\(m\)\{[\s\S]*?\n\}\nfunction options/,
  "function outcome(m){const s=inspect(m);return {answer:m.vocab[s.answer],next:m.vocab[s.answer],answerIndex:s.answer,probabilities:s.probabilities,hidden:s.hidden,logits:s.logits};}\nfunction options"),
 moduleURL=(source,url,overrides={})=>'data:text/javascript;base64,'+Buffer.from(source.replace(/from '([^']+)'/g,(_,p)=>'from '+JSON.stringify(overrides[p]??new URL(p,url).href))).toString('base64'),
 previous=await import(moduleURL(previousCore,curl,{'./RelationCloudVolumeGeometry.js':moduleURL(previousVolume,vurl)})),
 current=await import(moduleURL(core,curl,{'./RelationCloudVolumeGeometry.js':moduleURL(currentVolume,vurl)})),
 median=a=>[...a].sort((a,b)=>a-b)[Math.floor(a.length/2)],results=[];
for(const context of [4,16]){
 const model=current.createModel(installation(256),O.OMNI_VOCAB,{hidden:20,context,seed:42}),d=O.prepareDataset(O.initSession(),{context,maxExamples:64}),
  opts={steps:32,learningRate:.1,yieldEvery:64,validationExecution:'sequential'},pairs=[];let oracle=null;
 for(const engine of [previous,current])await engine.trainAsync(model,d,opts);
 for(let pair=0;pair<7;pair++){
  const row={};for(const [label,engine] of pair%2?[['current',current],['previous',previous]]:[['previous',previous],['current',current]]){
   const started=performance.now(),result=await engine.trainAsync(model,d,opts);row[label]=performance.now()-started;
   assert.equal(result.status,'PASS');if(oracle){assert.deepEqual(result.model,oracle.model);assert.deepEqual(result.history,oracle.history);assert.deepEqual(result.trainingFeedback,oracle.trainingFeedback);}else oracle=result;
  }row.ratio=row.previous/row.current;pairs.push(row);
 }
 results.push({context,hidden:20,steps:32,holdouts:d.validation.count,previousMedianMs:median(pairs.map(p=>p.previous)),currentMedianMs:median(pairs.map(p=>p.current)),medianPairedSpeedup:median(pairs.map(p=>p.ratio)),exactModels:true,exactMetrics:true});
}
console.log(JSON.stringify({scope:'Node; seven alternating warm pairs; same current learner, coordinate I/O and private outcome read differ; no renderer/storage; no speed assertion',results}));
""",timeout=90)
        print(output.strip())

    def test_longer_context_migration_preserves_function_cpu_and_exact_checkpoint(self):
        self.run_js(r"""
const {packModel,unpackModel}=await import('./qml/components/engine/RelationCloudModelCodec.js');
let old=C.createModel(installation(128),vocab,{hidden:8,seed:42});
old=C.attachProgram(old,Uint32Array.of(0x00100093,0x00100073),{ramBytes:256});
old=(await C.runProcessorAsync(old,{instructions:1})).model;
const source=plain(old),state=C.inspect(old),expanded=C.resizeContext(old,16),next=C.inspect(expanded);
assert.equal(expanded.context,16);assert.equal(C.describe(expanded).features,32);
assert.deepEqual(C.inspectProcessor(expanded),C.inspectProcessor(old));
for(const name of Object.keys(state.layout.segments))if(!['inputW','input'].includes(name)){
 const a=state.layout.segments[name],b=next.layout.segments[name];
 assert.deepEqual(next.words.subarray(b.offset,b.offset+b.length),state.words.subarray(a.offset,a.offset+a.length),name);
}
for(const ids of [[0,0,1,2],[2,1,2,1],[1,1,0,2]]){
 const a=C.forward(old,ids),b=C.forward(expanded,[...Array(12).fill(2),...ids]);
 assert.deepEqual(b.hidden,a.hidden);assert.deepEqual(b.logits,a.logits);assert.deepEqual(b.probabilities,a.probabilities);
}
const loaded=(await unpackModel((await packModel(expanded)).bytes)).model;
assert.deepEqual(loaded,expanded);assert.equal(plain(old),source);
assert.throws(()=>C.resizeContext(expanded,4),/SHRINK/);
assert.throws(()=>C.createModel(installation(16),vocab,{context:17}),/CONTEXT/);
assert.throws(()=>C.createLegacyModel(installation(128),vocab,{context:16}),/SCHEMA/);
const largest=C.createModel(installation(768),Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:128,context:16});
assert.equal(C.inspect(largest).words.length,C.requiredWords(128,64,null,16));C.validateModel(largest);
""")

    def test_long_context_learns_early_symbols_and_reports_real_group_losses(self):
        output=self.run_js(r"""
const rows=(offset)=>[1,2,1,2].map((target,i)=>{const input=Array(16).fill(1);input[0]=target;input[offset]=i%3;return [input,target];}),
 make=rows=>({count:rows.length,context:16,contexts:Uint16Array.from(rows.flatMap(r=>r[0])),targets:Uint16Array.from(rows.map(r=>r[1])),groups:['logic','state','logic','state']}),
 d={vocab,context:16,train:make(rows(2)),validation:make(rows(4)),test:make(rows(6))},
 m=C.createModel(installation(128),vocab,{hidden:8,context:16,seed:42}),source=plain(m);
assert.equal(new Set(rows(2).map(row=>row[0].slice(-4).join(','))).size,1,'task must require more than the old window');
const before=C.evaluate(m,d.test),trained=await C.trainAsync(m,d,{steps:128,learningRate:.2,yieldEvery:64}),after=C.evaluate(trained.model,d.test);
assert.equal(trained.status,'PASS');assert.equal(trained.updates,128);assert.ok(after.loss<before.loss*.5);assert.equal(after.accuracy,1);
assert.equal(Object.values(trained.trainingFeedback.counts).reduce((a,b)=>a+b,0),128);
assert.equal(trained.after.perExampleLosses.length,d.validation.count);
let total=0;for(const [group,metric] of Object.entries(trained.after.groupedMetrics)){
 const indices=d.validation.groups.flatMap((name,i)=>name===group?[i]:[]),mean=indices.reduce((sum,i)=>sum+trained.after.perExampleLosses[i],0)/indices.length;
 assert.equal(metric.loss,mean);assert.equal(metric.examples,indices.length);total+=metric.loss*metric.examples;
}assert.ok(Math.abs(total/d.validation.count-trained.after.loss)<1e-12);
assert.equal(plain(m),source);assert.ok(trained.timings.coordinateReadMs>0);assert.ok(trained.timings.coordinateWriteVerifyMs>0);
assert.ok(trained.timings.phaseMs>0&&trained.timings.validationMs>0);
const a={groupedMetrics:{logic:{loss:1,examples:4}}},bad={groupedMetrics:{logic:{loss:1.2,examples:4}}};
assert.equal(C.retentionCheck(a,bad).accepted,false);assert.equal(C.retentionCheck(a,a).accepted,true);
console.log(JSON.stringify({scope:'independent early-symbol task; identical last four inputs; held-out distractor positions',beforeLoss:before.loss,afterLoss:after.loss,accuracy:after.accuracy,steps:trained.updates}));
""")
        print(output.strip())

    def test_production_capacity_hook_preserves_nine_clouds_at_reserve_and_final_boundary(self):
        self.run_js(r"""
const source=await readFile(new URL('./qml/components/engine/RelationCloud.js',import.meta.url),'utf8'),
 start=source.indexOf('function geometricCapacity(required){'),end=source.indexOf('function publishShared(',start);
assert.ok(start>0&&end>start);
const scene=installation(256),carrier=M.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),
 hook=Function('sceneModule','geometryModule','math','ensureGeometry','geometryTime','model','return ('+source.slice(start,end).trim()+');')
 (S,G,M,()=>scene.geometry,scene.time,carrier),m=C.createModel(scene,vocab,{hidden:8,context:16,seed:42});
for(const [request,count] of [[3675,3744],[8065,8190],[8190,8190],[8192,8190]]){
 const next=hook(request);assert.equal(next.geometry.count,count);assert.equal(next.geometry.clouds,9);assert.equal(next.time,scene.time);
 for(const name of ['centers','frames','orientations','cloudSpin','cloudOrbit'])assert.deepEqual(next.geometry[name],scene.geometry[name],name);
 const resized=C.resizeScene(m,next);assert.deepEqual(C.inspect(resized).words,C.inspect(m).words);
}
for(const invalid of [0,8193,NaN,1.5])assert.throws(()=>hook(invalid),/CAPACITY/);
""")

    def test_one_neuron_growth_is_retained_only_after_a_real_matched_gain(self):
        output=self.run_js(r"""
const m=C.resizeContext(C.createModel(installation(128),vocab,{hidden:4,seed:42}),16),original=plain(m),d=data();
const adapt=s=>({...s,context:16,contexts:Uint16Array.from(Array.from({length:s.count},(_,i)=>[...Array(12).fill(0),...s.contexts.slice(i*4,(i+1)*4)]).flat())});
d.context=16;for(const name of ['train','validation','test'])d[name]=adapt(d[name]);
const result=await C.growCandidateAsync(m,d,{steps:32,add:1,learningRate:.1,preserveWindow:true});
assert.equal(result.status,'PASS');assert.equal(result.matched,true);assert.equal(result.accepted,true);assert.equal(result.model.hidden,5);
assert.equal(C.describe(result.model).steps,32);assert.equal(result.updates,64);assert.ok(result.candidateLoss+1e-8<result.controlLoss);
assert.ok(result.after.loss<result.before.loss);assert.equal(plain(m),original);assert.deepEqual(C.inspect(result.model).input,C.inspect(m).input);
console.log(JSON.stringify({scope:'geometric context16, one-neuron candidate and equal 32-update control',hiddenBefore:4,hiddenAfter:result.model.hidden,beforeLoss:result.before.loss,controlLoss:result.controlLoss,candidateLoss:result.candidateLoss}));
""")
        print(output.strip())

    def test_rolling_window_survives_training_growth_and_checkpoint_continuation(self):
        self.run_js(r"""
const {packModel,unpackModel}=await import('./qml/components/engine/RelationCloudModelCodec.js');
let m=C.resizeContext(C.createModel(installation(128),vocab,{hidden:8,seed:42}),16);
m=(await C.observeAsync(m,[1,2,2,1])).model;
const window=C.inspect(m).input.slice(),make=rows=>({count:rows.length,context:16,contexts:Uint16Array.from(rows.flatMap(r=>r[0])),targets:Uint16Array.from(rows.map(r=>r[1])),groups:rows.map(()=> 'logic')}),
 rows=[[Array(16).fill(1),1],[Array(16).fill(2),2]],d={vocab,context:16,train:make(rows),validation:make(rows)};
const result=await C.trainAsync(m,d,{steps:3,preserveWindow:true});
assert.equal(result.windowRestored,true);assert.equal(result.transitions,13);assert.deepEqual(C.inspect(result.model).input,window);
const grown=await C.growCandidateAsync(result.model,d,{steps:2,add:1,preserveWindow:true});
assert.equal(grown.status,'PASS');assert.equal(grown.transitions,18);assert.deepEqual(C.inspect(grown.model).input,window);
const loaded=(await unpackModel((await packModel(grown.model)).bytes)).model,
 a=await C.observeAsync(loaded,[2,1]),b=await C.observeAsync(grown.model,[2,1]);
assert.deepEqual(a.model,b.model);assert.deepEqual(C.inspect(a.model).input,Uint16Array.from([...window,2,1].slice(-16)));
assert.throws(()=>C.retentionCheck({}, {},{absolute:NaN}),/OPTIONS/);
""")

if __name__=='__main__':
    unittest.main()
