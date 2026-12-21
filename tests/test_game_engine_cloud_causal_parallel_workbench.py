"""Real causal threads, one retained Workbench head and bounded delivery.

Reuses the existing RAM DOM/storage fixture and native-worker bootstrap. Each
invocation owns its ArtifactBudget directory and terminates all worker threads.
No user's checkpoint, disk save, rendering result or timing claim is involved.
"""
import unittest

from tests import test_game_engine_cloud_geometric_workbench as wb_fixture
from tests import test_game_engine_cloud_validation as validation_fixture


# Keep one canonical worker bootstrap in the existing validation harness.
WORKERS = validation_fixture.HARNESS[
    validation_fixture.HARNESS.index("const schema="):
    validation_fixture.HARNESS.index("function model(){")
]
HELPERS = r"""
import * as CausalPolicy from './qml/components/engine/RelationCloudTrainingPolicy.js';
import * as CausalKernel from './qml/components/engine/RelationCloudCausalLanguage.js';
import * as PrimaryPaged from './qml/components/engine/RelationCloudPagedGeometry.js';
import {causalKnowledgeRetention} from './qml/components/engine/RelationCloudGeometricWorkbench.js';
function causalWorkers({holdResults=false,failAfterPost=false,capturePackets=false,onPacket=null,workerURL=null}={}){
 const workers=[],held=[],events=[],samples=[],resources=[],activeJobs=new Set(),activeGradients=new Set();let peakActive=0,peakGradients=0;
 const sample=()=>samples.push({active:activeJobs.size,gradients:activeGradients.size});
 const factory=index=>{
  const worker=new BrowserWorker(workerURL??new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),
   {name:'gg-geometric-causal',dedicatedScope:true});
  worker.lane=index;worker.startedThreadId=worker.native.threadId;worker.credits=new Set();worker.peakCredits=0;worker.requests=[];
  worker.packets=[];worker.results=[];worker.requestKinds=new Map();worker.activeRequests=new Set();worker.peakRequests=0;let listener=null;
  const requestKey=id=>index+':'+id,creditKey=(id,seq)=>id+':'+seq;
  Object.defineProperty(worker,'onmessage',{configurable:true,
   set(fn){listener=fn;if(typeof fn==='function')worker.lastListener=fn;},
   get(){return envelope=>{
    const packet=envelope.data;onPacket?.(packet,worker);
    if(packet.kind==='geometry')resources.push({lane:index,kind:worker.requestKinds.get(packet.id),...structuredClone(packet.workerResources)});
    events.push({lane:index,threadId:worker.startedThreadId,direction:'in',kind:packet.kind,id:packet.id,seq:packet.seq,time:performance.now(),
     requestKind:worker.requestKinds.get(packet.id),aiSteps:packet.event?.aiSteps,phase:packet.event?.phase});
    if(packet.kind==='geometry'){worker.credits.add(creditKey(packet.id,packet.seq));worker.peakCredits=Math.max(worker.peakCredits,worker.credits.size);}
    if(packet.kind==='result'||packet.kind==='error'){
     activeJobs.delete(requestKey(packet.id));activeGradients.delete(requestKey(packet.id));worker.activeRequests.delete(packet.id);sample();
     for(const key of worker.credits)if(key.startsWith(packet.id+':'))worker.credits.delete(key);
     if(capturePackets&&packet.kind==='result')worker.results.push(structuredClone(packet));
    }
    if(packet.kind==='result'&&(typeof holdResults==='function'?holdResults(packet,worker):holdResults)){held.push({worker,packet});return;}
    listener?.(envelope);
   };}});
  const post=worker.postMessage.bind(worker);worker.postMessage=packet=>{
   events.push({lane:index,threadId:worker.startedThreadId,direction:'out',kind:packet.kind,id:packet.id,seq:packet.seq,time:performance.now()});
   if(packet.kind==='ack')worker.credits.delete(creditKey(packet.id,packet.seq));
   if(packet.kind.startsWith('causal-')){worker.requests.push(packet.kind);worker.requestKinds.set(packet.id,packet.kind);
    if(capturePackets)worker.packets.push(structuredClone(packet));
    activeJobs.add(requestKey(packet.id));if(packet.kind==='causal-gradient')activeGradients.add(requestKey(packet.id));
    worker.activeRequests.add(packet.id);worker.peakRequests=Math.max(worker.peakRequests,worker.activeRequests.size);
    peakActive=Math.max(peakActive,activeJobs.size);peakGradients=Math.max(peakGradients,activeGradients.size);sample();}
   post(packet);
   if(failAfterPost&&packet.kind.startsWith('causal-'))queueMicrotask(()=>worker.onerror?.({preventDefault(){}}));
  };
  const terminate=worker.terminate.bind(worker);worker.terminate=()=>{
   for(const id of worker.activeRequests){activeJobs.delete(requestKey(id));activeGradients.delete(requestKey(id));}
   worker.activeRequests.clear();worker.credits.clear();sample();return terminate();
  };
  workers.push(worker);return worker;
 };
 return {factory,workers,held,events,samples,resources,get peakActive(){return peakActive;},get peakGradients(){return peakGradients;},
  get activeJobs(){return activeJobs.size;},get activeGradients(){return activeGradients.size;}};
}
async function gradientObserverWorker(){
 // A bounded real observer takes one display interval inside its worker.
 // This ensures a later nonempty register sample is observable even when
 // numerical work is faster than 60 Hz. No timing or throughput is claimed.
 const workerURL=new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),
  coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url).href,
  shim='import * as core from '+JSON.stringify(coreURL)+';export * from '+JSON.stringify(coreURL)+';'
   +'export async function gradientCausalKnowledgeAsync(model,example,options={}){return await core.gradientCausalKnowledgeAsync(model,example,{...options,'
   +'...(options.onGeometryPhase?{onGeometryPhase:event=>{const began=performance.now();while(performance.now()-began<20){}options.onGeometryPhase(event);}}:{})});}',
  shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
 let source=await readFile(workerURL,'utf8');source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,workerURL).href));
 const marker='import * as CausalCore from '+JSON.stringify(coreURL)+';';assert.ok(source.includes(marker));
 source=source.replace(marker,'import * as CausalCore from '+JSON.stringify(shimURL)+';');
 return new URL('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
}
async function seedCausal({factors=true,replay=null,carrierPoints=null,shared=true}={}){
 const h=await ready();
 try{await h.wb.api.enableLanguage({seed:20261204});if(replay!==null)await h.wb.api.addMaterial(replay);
  let source=h.wb.api.model();source.language.steps=115;
  if(factors)source=(await C.activateCausalFactorsAsync(source)).model;
  if(carrierPoints!==null)source=C.resizeScene(source,scene(carrierPoints));
  // These worker/cadence fixtures begin at an acknowledged migrated head.
  // Public automatic migration and its held ACK are covered independently.
  if(shared)source=(await C.enableSharedFeaturesAsync(source)).model;
  const packed=await packModel(source,{learningState:h.wb.api.session()});
  return new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]);
 }finally{h.wb.cancel('TEST_SEED_DONE');}
}
async function protectedCausalSeed(options={}){
 const files=await seedCausal(options),entry=files.get('geometric-checkpoint'),source=C.cloneModel(entry.model);
 source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,0]));
 const packed=await packModel(source,{learningState:entry.learningState});
 return new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]);
}
async function primaryMaintenanceSeed({protectedDecoder=true,smallDecoder=true}={}){
 // A zero embedding in this owned lifecycle fixture has a genuine zero
 // tied-decoder derivative. With B=0, primary derivatives cannot change it
 // either. Real MLP learning/growth and all unchanged cross-task guards run;
 // active nonzero shared learning is covered by the Core/Workbench tests.
 let source=C.createModel(scene(),O.OMNI_VOCAB,{hidden:4,context:16,seed:42});
 source=C.enableFactorLearning(source);
 source=(await C.enableCausalLanguageAsync(source,smallDecoder
  ?{width:8,layers:1,heads:2,ffn:10,context:32,factorRank:2,seed:42}:{seed:20261204})).model;
 if(!smallDecoder)source=(await C.activateCausalFactorsAsync(source)).model;
 source.language.steps=115;
 source=(await C.enableSharedFeaturesAsync(source)).model;
 if(protectedDecoder){
  const width=source.language.width,h=PrimaryPaged.prepareMemory(source.tensor.memory,
   Geo.observeGeometry(source.scene.geometry,source.scene.time).pose,{admitted:true});
  try{PrimaryPaged.write16Batch(h,Uint32Array.from({length:258*width},(_,i)=>2*(source.language.offset+i)),new Uint16Array(258*width));}
  finally{PrimaryPaged.releaseMemory(h);}
  const panel=O.causalKnowledgeDataset(O.initSession(),{context:source.language.context,validationPerDomain:4,anchorValidation:true}).anchorValidation,
   score=await C.scoreCausalKnowledgeAsync(source,panel);
  assert.equal(score.status,'PASS');
  source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,score.groups[name].loss]));
 }
 const packed=await packModel(source,{learningState:O.initSession()});
 return new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]);
}
function exactDecoderState(model){
 const config=Object.fromEntries(['width','layers','heads','ffn','context','factorRank']
  .filter(key=>Object.hasOwn(model.language,key)).map(key=>[key,model.language[key]])),
  count=CausalKernel.layout(config).parameterCount,
  handle=PrimaryPaged.prepareMemory(model.tensor.memory,Geo.observeGeometry(model.scene.geometry,model.scene.time).pose,{admitted:true});
 try{return {language:structuredClone(model.language),weights:PrimaryPaged.read16Batch(handle,
  Uint32Array.from({length:count},(_,index)=>2*(model.language.offset+index)))};}
 finally{PrimaryPaged.releaseMemory(handle);}
}
async function workersClosed(){
 C.releaseValidationWorker();
 for(let i=0;i<200&&activeWorkers.size;i++)await new Promise(resolve=>setTimeout(resolve,5));
 assert.equal(activeWorkers.size,0,'causal worker thread leaked');
}
function causalResult(pool,packet){
 const worker=pool.workers.find(worker=>worker.packets.includes(packet)),
  result=worker?.results.find(value=>value.id===packet.id)?.result;
 assert.ok(result,'Every inspected request has its actual returned worker receipt');return result;
}
function currentRejections(before,after){
 return O.CAUSAL_KNOWLEDGE_DOMAINS.filter(name=>after.groups[name].loss>before.groups[name].loss+1e-10);
}
function orderedPackets(pool,kinds){
 return pool.events.filter(event=>event.direction==='out'&&kinds.includes(event.kind))
  .map(event=>pool.workers.find(worker=>worker.lane===event.lane).packets.find(packet=>packet.id===event.id));
}
function bindCausalControls(pool,source,learningState,passes){
 const controls=orderedPackets(pool,['causal-train','causal-apply']),rounds=[];let planner=CausalPolicy.initialCausalSearch(),component=0;
 for(let index=0;index<passes;index++){
  const balanced=index>=4,plan=CausalPolicy.planCausalRequest(planner,{balanced,factorized:source.language.factorRank!==undefined,stalled:index}),
   data=O.causalKnowledgeDataset(learningState,{round:index+1,context:source.language.context,examplesPerDomain:balanced?4:1,
    validationPerDomain:4,anchorValidation:true,trainingSelection:balanced?'spread':'sequential',progressiveStage:0}),
   matching=controls.filter(packet=>plain(packet.data.examples)===plain(data.train));
  assert.ok(matching.length>=1&&matching.length<=2,'one scheduled control and at most one same-batch retry');
  const [primary,retry]=matching;
  assert.deepEqual(primary.data.validationExamples,data.validation);assert.equal(primary.options.trialSteps??1,plan.trialSteps);
  assert.equal(primary.options.gradientStrategy,balanced?'domain-minnorm':undefined);
  const rotate=index>=8&&index%4!==0&&plan.phase%2===1&&plan.gradientMask==='norm';
  assert.equal(primary.options.gradientMask,rotate?'factor-'+component++:balanced&&plan.gradientMask==='norm'?'norm':undefined);
  if(rotate){assert.equal(primary.options.learningRate,.1);assert.equal(retry,undefined);}
  if(retry){assert.equal(primary.options.gradientMask,'norm');assert.equal(retry.kind,'causal-train');
   assert.equal(retry.options.gradientMask,undefined);assert.equal(retry.options.gradientStrategy,'domain-minnorm');
   assert.equal(retry.options.learningRate,primary.options.learningRate);assert.equal(retry.options.trialSteps,primary.options.trialSteps);
   assert.deepEqual(retry.data,primary.data);assert.deepEqual(retry.model,primary.model,'retry starts at the same exact source');}
  rounds.push({primary,retry,data,plan});planner=CausalPolicy.causalRequestStarted(planner,plan);
 }
 assert.equal(rounds.reduce((sum,row)=>sum+1+Number(!!row.retry),0),controls.length,'no unmatched or duplicate control work');
 return rounds;
}
function verifyScoreBindings(pool,source,{baselinePairs=1}={}){
 const packets=pool.workers.flatMap(worker=>worker.packets),scores=packets.filter(packet=>packet.kind==='causal-score'),
  sourceKey=plain(source),sourceScores=scores.filter(packet=>plain(packet.model)===sourceKey),
  panels=O.causalKnowledgeDataset(O.initSession(),{context:source.language.context,validationPerDomain:4,anchorValidation:true,progressiveStage:0}),
  fixed=[panels.validation,panels.anchorValidation,...(panels.discoveryValidation.length?[panels.discoveryValidation]:[])];
 assert.equal(sourceScores.length,fixed.length*baselinePairs,'Every source baseline owns exact wide, historical and supported discovery panels');
 for(const examples of fixed){
  const matching=sourceScores.filter(packet=>plain(packet.data.examples)===plain(examples));
  assert.equal(matching.length,baselinePairs);
  for(const packet of matching)assert.deepEqual(packet.data,{examples},'Each fixed panel is scored on the exact retained source');
 }
 const wide=causalResult(pool,sourceScores.find(packet=>packet.data.examples.length===24)),
  candidates=packets.filter(packet=>['causal-train','causal-grow-train','causal-apply'].includes(packet.kind))
   .map(packet=>({packet,result:causalResult(pool,packet)})).filter(({result})=>result.status==='PASS'&&result.afterLoss<result.beforeLoss
    &&result.validation.loss<=wide.loss+1e-10&&currentRejections(wide,result.validation).length===0),
  pending=[...candidates],confirmations=scores.filter(packet=>plain(packet.model)!==sourceKey),
  anchorConfirmations=confirmations.filter(packet=>plain(packet.data.examples)===plain(panels.anchorValidation)),
  discoveryConfirmations=confirmations.filter(packet=>plain(packet.data.examples)===plain(panels.discoveryValidation)),discoveryCandidates=[],
  anchorBefore=causalResult(pool,sourceScores.find(packet=>plain(packet.data.examples)===plain(panels.anchorValidation))),
  anchors=source.language.knowledgeAnchors??Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,anchorBefore.groups[name].loss]));
 assert.equal(anchorConfirmations.length,candidates.length,'Every wide-prequalified trial receives one independent historical confirmation');
 for(const packet of anchorConfirmations){
  const at=pending.findIndex(({result})=>plain(result.model)===plain(packet.model));
  assert.ok(at>=0,'A historical confirmation must use an actual returned private candidate, never an unrelated head');
  const [{result}]=pending.splice(at,1),score=causalResult(pool,packet);
  if(panels.discoveryValidation.length&&score.status==='PASS'&&causalKnowledgeRetention(anchorBefore,score,anchors).accepted)
   discoveryCandidates.push(result);
 }
 assert.equal(pending.length,0);assert.equal(discoveryConfirmations.length,discoveryCandidates.length,
  'Only historically protected candidates receive the exact reserved discovery panel');
 for(const packet of discoveryConfirmations){
  assert.deepEqual(packet.data,{examples:panels.discoveryValidation});
  const at=discoveryCandidates.findIndex(result=>plain(result.model)===plain(packet.model));
  assert.ok(at>=0,'Discovery must score the exact historically qualified candidate');discoveryCandidates.splice(at,1);
 }
 assert.equal(discoveryCandidates.length,0);assert.equal(confirmations.length,anchorConfirmations.length+discoveryConfirmations.length);
 return {wide,sourceScores,confirmations,anchorConfirmations,discoveryConfirmations,panels};
}
"""


@unittest.skipUnless(wb_fixture.NODE, 'Installed Node required')
class RelationCloudCausalParallelWorkbenchTests(unittest.TestCase):
    def run_js(self, source, timeout=50):
        return wb_fixture.RelationCloudGeometricWorkbenchTests.run_js(self,
            "import {Worker as NativeWorker} from 'node:worker_threads';\n" +
            WORKERS + HELPERS + source, timeout=timeout)

    def test_late_causal_receipt_resumes_next_pass_without_replaying(self):
        self.run_js(r"""
let h;
const files=await protectedCausalSeed(),pool=causalWorkers({capturePackets:true,
 holdResults:()=>h?.wb.api.status().service?.passes===1});
h=await ready({files,causalWorkerFactory:pool.factory,causalWorkerLimit:2,causalResident:true});
try{
 const original=h.wb.api.model(),s=await h.wb.api.start({maxPasses:2,steps:1});
 assert.ok(pool.held.length>0);
 assert.equal(s.service.interruptedPasses,1);
 assert.equal(s.service.passes,2);
 assert.equal(s.service.lastLanguageTimings.completion,'RETAINED');
 assert.equal(s.service.lastLanguageDecision.trialSteps,1);
 assert.equal(s.service.acceptedPasses,0);
 assert.deepEqual(h.wb.api.model(),original);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""",timeout=42)

    def test_late_causal_receipt_in_answer_allows_next_query(self):
        self.run_js(r"""
let hold=true;
const files=await protectedCausalSeed(),pool=causalWorkers({holdResults:()=>hold}),
 h=await ready({files,causalWorkerFactory:pool.factory,causalWorkerLimit:2,causalResident:true});
try{
 const original=h.wb.api.model(),s=await h.wb.api.predict('hej');
 assert.ok(pool.held.length>0);
 assert.equal(s.status,'BUDGET');
 assert.deepEqual(h.wb.api.model(),original);
 hold=false;
 assert.equal((await h.wb.api.predict('hej')).status,'PASS');
 assert.deepEqual(h.wb.api.model(),original);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""",timeout=42)

    def test_late_causal_receipt_discards_private_trial_and_keeps_model(self):
        self.run_js(r"""
const files=await protectedCausalSeed(),pool=causalWorkers({holdResults:true}),
 h=await ready({files,causalWorkerFactory:pool.factory,causalWorkerLimit:2,causalResident:true});
try{
 const original=h.wb.api.model(),s=await h.wb.api.start({maxPasses:1,steps:1});
 assert.ok(pool.held.length>0);
 assert.equal(s.service.interruptedPasses,1);
 assert.equal(s.service.lastLanguageTimings.completion,'BUDGET');
 assert.equal(s.service.acceptedPasses,0);
 assert.deepEqual(h.wb.api.model(),original);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""",timeout=42)

    def test_stalled_recovery_keeps_fine_rates_full_weight_probes_and_live_single_feature_trials(self):
        self.run_js(r"""
// This same-head causal-search fixture still executes primary maintenance,
// but gives that independent real Core trial a deliberately exhausted budget.
// Composite primary adoption and continuation are tested separately below.
const factory=await controlledFactory(`const result=await core.trainAsync(args[0],args[1],{...args[2],budgetMs:.000001});
 if(result.status!=='BUDGET')throw Error('EXPECTED_REAL_PRIMARY_BUDGET');return result;`);
const seed=await protectedCausalSeed(),original=structuredClone(seed),pool=causalWorkers({capturePackets:true}),
 h=await ready({factory,files:seed,causalWorkerFactory:pool.factory,causalWorkerLimit:9,causalResident:true});
try{
 const source=h.wb.api.model(),s=await h.wb.api.start({maxPasses:18,steps:1}),
  packets=pool.workers.flatMap(w=>w.packets),controls=packets.filter(p=>p.kind==='causal-train'||p.kind==='causal-apply'),
  recovery=controls.filter(p=>p.options.gradientMask==='norm'),growth=packets.filter(p=>p.kind==='causal-grow-train'&&p.options.gradientMask==='norm-growth');
 assert.equal(s.service.passes,18);assert.equal(s.service.acceptedPasses,0);assert.deepEqual(h.wb.api.model(),source);
 assert.equal(s.service.primary.passes,2);assert.equal(s.service.primary.acceptedPasses,0);assert.equal(s.service.primary.attemptedUpdates,0);
 assert.ok(recovery.some(p=>p.options.learningRate===.1));assert.ok(recovery.some(p=>p.options.learningRate<.1),
  'quantized feature recovery must not impose a minimum learning rate');
 assert.ok(controls.filter(p=>!p.options.gradientMask&&p.options.gradientStrategy==='domain-minnorm').length>=2,
  'recovery does not permanently freeze the old weight projections');
 const actualGrowth=orderedPackets(pool,['causal-grow-train']);let planner=CausalPolicy.initialCausalSearch();
 assert.ok(actualGrowth.length>=5,'the stalled cadence must reach every actual growth type');
 for(const packet of actualGrowth){const capacity=CausalPolicy.CAUSAL_GROWTH_CYCLE.map(choice=>C.planCausalGrowth(source,choice)),
  plan=CausalPolicy.planCausalGrowth(planner,{feasible:capacity.map(value=>value.status==='PASS'),ffn:source.language.ffn});
  assert.equal(packet.options.growth.kind,plan.kind);assert.equal(packet.options.growth.add,plan.add);
  if(packet.options.gradientMask==='norm-growth'&&plan.kind==='ffn')assert.equal(packet.options.growth.featureRow,plan.featureRow);
  planner=CausalPolicy.causalGrowthStarted(planner,plan);}
 assert.equal(s.service.languageGrowthAttempts,actualGrowth.length);
 const bindings=bindCausalControls(pool,source,seed.get('geometric-checkpoint').learningState,18);
 const componentTrials=bindings.filter(row=>row.primary.options.gradientMask?.startsWith('factor-'));
 assert.ok(componentTrials.length>1);assert.equal(s.factorSweep.tested,componentTrials.length);
 assert.equal(s.factorSweep.accepted,0);assert.equal(s.factorSweep.total,CausalKernel.factorComponentCount(source.language));
 assert.equal(h.elements.get('geom-fact-factor-kept').textContent,'0');
 assert.equal(h.elements.get('geom-fact-factor-changes').textContent,'—');
 assert.ok(bindings.some(binding=>binding.retry),'a real promising rejected norm trial receives the bounded same-source full retry');
 assert.ok(controls.some(p=>p.options.trialSteps===2));assert.ok(controls.some(p=>p.options.trialSteps===4),
  'A stalled search occasionally tests bounded real update sequences without publishing an intermediate head');
 assert.ok(packets.some(p=>p.residentSeed===false&&p.model===null),'the same rejected head is reused by an actual resident worker');
 assert.deepEqual(seed,original);assert.equal(h.files.size,1);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""",timeout=90)

    def test_factor_sweep_continues_if_no_larger_projection_fits(self):
        self.run_js(r"""
const factory=await controlledFactory(`return core.trainAsync(args[0],args[1],{...args[2],budgetMs:.000001});`);
const seed=await ready(),config={layers:2,factorRank:16},rank=128,
 rows=64+Math.ceil(CausalKernel.layout(config).parameterCount/rank);
let files;
try{
 let source=C.enableFactorLearning(C.attachFactorizedTensor(seed.wb.api.model(),{rank,rows,columns:65536}));
 source=(await C.enableCausalLanguageAsync(source,config)).model;
 source=(await C.enableSharedFeaturesAsync(source)).model;
 source.language.steps=115;
 source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,0]));
 for(const choice of CausalPolicy.CAUSAL_GROWTH_CYCLE)assert.equal(C.planCausalGrowth(source,choice).status,'NO_CAPACITY');
 const packed=await packModel(source,{learningState:seed.wb.api.session()});
 files=new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]);
}finally{seed.wb.cancel('SEED_DONE');}
const pool=causalWorkers({capturePackets:true}),h=await ready({factory,files,causalWorkerFactory:pool.factory,causalResident:true});
try{
 const source=h.wb.api.model(),s=await h.wb.api.start({maxPasses:12,steps:1});
 assert.equal(s.service.passes,12);assert.ok(s.service.growthBudgetDeferrals>=8);
 assert.equal(orderedPackets(pool,['causal-grow-train']).length,0);
 const masks=orderedPackets(pool,['causal-train','causal-apply']).map(p=>p.options.gradientMask).filter(m=>m?.startsWith('factor-'));
 assert.deepEqual(masks,['factor-0','factor-1']);assert.equal(s.factorSweep.tested,2);
 assert.equal(s.factorSweep.accepted,0);assert.deepEqual(h.wb.api.model(),source);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
const next=causalWorkers({capturePackets:true}),teacher=await ready({factory,files,causalWorkerFactory:next.factory,causalResident:true,
 trainingSources:{qwen4:true,chatgpt:true}});
try{
 const source=teacher.wb.api.model(),s=await teacher.wb.api.start({maxPasses:12,steps:1}),
  packets=orderedPackets(next,['causal-train','causal-apply']).filter(p=>p.options.gradientMask?.startsWith('factor-')),
  panel=chatgptRound=>O.causalKnowledgeDataset(teacher.wb.api.session(),{round:0,chatgptRound,context:source.language.context,examplesPerDomain:2,
   qwen4:'all',chatgpt:true,trainingSelection:'spread',progressiveStage:0,anchorValidation:true,validationPerDomain:4});
 assert.equal(s.service.passes,12);assert.deepEqual(packets.map(p=>p.options.gradientMask),['factor-0','factor-1']);
 assert.equal(panel(0).train.filter(r=>r.group==='replay').length,12);
 assert.deepEqual(packets.map(p=>p.data.examples[12].target),['katter','15']);
 for(const [index,p] of packets.entries()){
  const expected=panel(index);
  assert.deepEqual(expected.train.slice(0,12),panel(0).train.slice(0,12));
  assert.deepEqual(expected.train.slice(13),panel(0).train.slice(13));
  assert.deepEqual(p.data.examples,expected.train);assert.deepEqual(p.data.validationExamples,expected.validation);
 }
 assert.equal(s.factorSweep.accepted,0);assert.deepEqual(teacher.wb.api.model(),source);
}finally{teacher.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_same_source_full_retry_is_once_only_and_pause_discards_its_genuine_late_receipt(self):
        self.run_js(r"""
// Rejected norm/full trials must keep one source for this late-receipt proof.
// The independent primary trial still runs, with a real exhausted Core budget.
const factory=await controlledFactory(`const result=await core.trainAsync(args[0],args[1],{...args[2],budgetMs:.000001});
 if(result.status!=='BUDGET')throw Error('EXPECTED_REAL_PRIMARY_BUDGET');return result;`);
let pool;const normFor=request=>pool.workers.flatMap(worker=>worker.packets).find(packet=>packet.kind==='causal-train'
 &&packet.options.gradientMask==='norm'&&plain(packet.data)===plain(request.data)),
 seed=await protectedCausalSeed();
pool=causalWorkers({capturePackets:true,holdResults:(packet,worker)=>{
 const request=worker.packets.find(value=>value.id===packet.id);
 return request?.kind==='causal-train'&&!request.options.gradientMask&&!!normFor(request);
}});
const h=await ready({factory,files:seed,causalWorkerFactory:pool.factory,causalWorkerLimit:9}),source=h.wb.api.model(),initialWrites=writes(h).length;
let execution=null,settled=false;
try{
 execution=h.wb.api.start({maxPasses:18,steps:1});execution.then(()=>settled=true,()=>settled=true);
 await until(()=>pool.held.length>0||settled,40);assert.ok(pool.held.length>0,'the real source must exercise promising norm recovery');
 const {worker,packet}=pool.held[0],retry=worker.packets.find(value=>value.id===packet.id),primary=normFor(retry),
  norm=causalResult(pool,primary),baseline=orderedPackets(pool,['causal-score']).find(value=>value.data.examples.length===24),
  before=causalResult(pool,baseline),sameBatch=orderedPackets(pool,['causal-train','causal-apply'])
   .filter(value=>plain(value.data)===plain(retry.data));
 assert.deepEqual(sameBatch,[primary,retry],'one primary and exactly one full retry share this TRAIN batch');
 assert.deepEqual(primary.model,source);assert.deepEqual(retry.model,source,'retry must not use the rejected norm candidate');
 assert.notDeepEqual(retry.model,norm.model);assert.deepEqual(retry.data,primary.data);
 assert.equal(retry.options.trialSteps,primary.options.trialSteps);assert.equal(retry.options.learningRate,primary.options.learningRate);
 assert.equal(retry.options.gradientStrategy,'domain-minnorm');assert.equal(retry.options.gradientMask,undefined);
 assert.ok(norm.afterLoss<norm.beforeLoss);assert.ok(norm.validation.loss<before.loss);
 assert.ok(currentRejections(before,norm.validation).length>0,'the retry is triggered by actual protected-domain conflict');
 assert.equal(packet.result.status,'PASS');assert.equal(packet.result.updates,retry.options.trialSteps);
 assert.deepEqual(h.wb.api.model(),source,'a held full retry has no adoption authority');
 assert.equal(writes(h).length,initialWrites);assert.deepEqual(h.files.get('geometric-checkpoint').model,source);
 if(h.wb.status().service.primary){assert.equal(h.wb.status().service.primary.acceptedPasses,0);
  assert.equal(h.wb.status().service.primary.attemptedUpdates,0);}
 h.wb.api.pause();assert.equal((await execution).status,'PASS');execution=null;
 worker.lastListener?.({data:packet});await turn();
 assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
 assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});await workersClosed();}
""",timeout=90)

    def test_two_gradient_lanes_follow_measured_direct_trials_and_keep_one_checkpoint_head(self):
        self.run_js(r"""
const files=await protectedCausalSeed({replay:'hej hej hej hej hej hej',carrierPoints:96}),
 pool=causalWorkers({capturePackets:true,workerURL:await gradientObserverWorker()}),resources=[],stagger=[],gate=deferred(),
 audit=globalThis.__boundedPipelineInline={parameterCount:C.describe(files.get('geometric-checkpoint').model).language.parameterCount,controls:[]},
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
export async function trainCausalKnowledgeAsync(...args){
 const result=await core.trainCausalKnowledgeAsync(...args),audit=globalThis.__boundedPipelineInline;
 if(core.describe(args[0]).language.parameterCount===audit.parameterCount)
  audit.controls.push({source:args[0],examples:structuredClone(args[1]),rate:args[2].learningRate,result});
 return result;
}`);
const inline=await ready({files:structuredClone(files),factory});let parallel,stored=false,execution=null,settled=false;
parallel=await ready({files:structuredClone(files),causalWorkerFactory:pool.factory,causalWorkerLimit:9,
 setTimer:(fn,ms)=>{if(ms>0&&ms<1000)stagger.push(ms);return setTimeout(fn,ms);},clearTimer:clearTimeout,
 writeGate:gate.promise,onStored:()=>stored=true,geometryPhase:event=>{if(!event)return;
  const s=parallel.wb.status().service;resources.push({active:s.causalActiveWorkers,parent:s.workerInputArrayBytes,
   worker:s.causalWorkerArrayBytes,gradients:s.causalGradientArrayBytes});
 }});
try{
 const source=parallel.wb.api.model(),initialWrites=writes(parallel).length,a=await inline.wb.api.start({maxPasses:4,steps:1});
 execution=parallel.wb.api.start({maxPasses:4,steps:1});execution.then(()=>settled=true,()=>settled=true);
 await until(()=>stored||settled,25);
 if(stored){assert.deepEqual(parallel.wb.api.model(),source,'a reduced candidate is not the head until its checkpoint ACK');
  assert.deepEqual(parallel.files.get('geometric-checkpoint').model,inline.wb.api.model());
  assert.equal(parallel.wb.status().service.lastLanguageTimings,null,'pending ACK is not a completed pass');}
 gate.resolve();const b=await execution;execution=null;
 assert.equal(a.status,'PASS');assert.equal(b.status,'PASS');
 assert.deepEqual(parallel.wb.api.model(),inline.wb.api.model());assert.deepEqual(parallel.wb.api.session(),inline.wb.api.session());
 const s=parallel.wb.status().service,t=s.lastLanguageTimings,serial=inline.wb.status().service,
  packets=pool.workers.flatMap(w=>w.packets),gradients=packets.filter(p=>p.kind==='causal-gradient'),apply=packets.filter(p=>p.kind==='causal-apply'),
  results=pool.workers.flatMap(w=>w.results.map(p=>({worker:w,packet:p,request:w.packets.find(q=>q.id===p.id)})));
 const expectedBatch=O.causalKnowledgeDataset(files.get('geometric-checkpoint').learningState,{round:4,context:source.language.context,
  examplesPerDomain:1,validationPerDomain:4,anchorValidation:true,progressiveStage:0});
 assert.equal(expectedBatch.train.length,13,'six authored, six procedural and one replay row');
 assert.equal(gradients.length,expectedBatch.train.length,'the complete TRAIN batch shares the source head');
 assert.equal(apply.length,1);assert.equal(apply[0].data.shards.length,expectedBatch.train.length);
 const scoreAudit=verifyScoreBindings(pool,source);
 assert.equal(packets.filter(p=>p.kind==='causal-grow-train').length,1);
 assert.equal(packets.filter(p=>p.kind==='causal-train').length,3,'growth and the first two measured trials use the direct route');
 const controls=pool.events.filter(e=>e.direction==='out'&&['causal-train','causal-apply'].includes(e.kind))
  .map(e=>pool.workers.find(worker=>worker.lane===e.lane).packets.find(packet=>packet.id===e.id));
 assert.deepEqual(controls.map(packet=>packet.kind),['causal-train','causal-train','causal-train','causal-apply']);
 assert.equal(audit.controls.length,4);
 for(const [index,packet] of controls.entries()){
  assert.deepEqual(packet.model,audit.controls[index].source,'all four real inline controls use the same head');
  assert.deepEqual(packet.data.examples,audit.controls[index].examples);
  assert.equal(packet.options.learningRate,audit.controls[index].rate);
 }
 for(const packet of packets)if(packet.kind!=='causal-score'||scoreAudit.sourceScores.includes(packet))
  assert.deepEqual(packet.model,source,'every leaf, baseline score, growth trial and reducer uses one immutable source');
 const reduced=results.find(v=>v.request.kind==='causal-apply').packet.result;
 assert.equal(reduced.updates,1);assert.equal(reduced.model.language.steps,source.language.steps+1);
 for(const key of ['model','before','after','beforeLoss','afterLoss','gradNorm','validation','updates','examples','groups'])
  assert.deepEqual(reduced[key],audit.controls[3].result[key],'final ordered reduction matches the fourth actual inline update: '+key);
 for(const [index,shard] of apply[0].data.shards.entries()){
  assert.deepEqual(shard.example,apply[0].data.examples[index]);
  const raw=results.find(v=>v.request.kind==='causal-gradient'&&plain(v.request.data.example)===plain(shard.example)).packet.result;
  for(const key of ['example','gradients','loss','answerLoss','accuracy','group'])assert.deepEqual(shard[key],raw[key],key);
 }
 assert.deepEqual(s.languageGroupedMetrics,serial.languageGroupedMetrics);assert.deepEqual(s.lastLanguageGrowth,serial.lastLanguageGrowth);
 assert.equal(s.languageAttemptedUpdates,serial.languageAttemptedUpdates);assert.equal(s.acceptedPasses,serial.acceptedPasses);
 assert.equal(s.registerTransitions,results.reduce((sum,v)=>sum+(v.packet.result.virtualTransitions??0),0),'actual worker transitions are counted once');
 assert.equal(s.pipelineTrainPasses,1);assert.equal(s.pipelineCompletedShards,expectedBatch.train.length);assert.equal(t.gradientJobs,expectedBatch.train.length);
 assert.equal(t.controlExecutionLane,'worker-pipeline');assert.equal(t.gradientStaggerMs,7);assert.ok(t.gradientApplyWorkerElapsedMs>=0);
 assert.deepEqual(stagger,[7],'only the second gradient lane has a real initial offset');
 assert.ok(pool.events.some(e=>e.direction==='in'&&e.requestKind==='causal-apply'&&e.kind==='geometry'&&e.aiSteps===source.language.steps+1),
  'real after-update geometry at N+1 passes the same causal admission as training');
 const gradientWorkers=pool.workers.filter(worker=>worker.requests.includes('causal-gradient'));
 assert.equal(gradientWorkers.length,2);assert.equal(new Set(gradientWorkers.map(worker=>worker.startedThreadId)).size,2);
 assert.ok(pool.workers.length<=4);assert.equal(new Set(pool.workers.map(w=>w.startedThreadId)).size,pool.workers.length);
 assert.ok(pool.peakActive>=2&&pool.peakActive<=4);assert.equal(pool.peakGradients,2);assert.equal(pool.activeJobs,0);assert.equal(pool.activeGradients,0);
 assert.ok(pool.samples.some(value=>value.gradients===2));assert.ok(pool.samples.every(value=>value.gradients<=2&&value.active<=4));
 for(const worker of pool.workers){assert.equal(worker.peakRequests,1);assert.ok(worker.peakCredits<=1);assert.equal(worker.nestedTraffic.length,0);
  assert.equal(worker.activeRequests.size,0);assert.equal(worker.credits.size,0);}
 assert.ok(resources.some(v=>v.active>=2&&v.parent>0&&v.worker>0));
 assert.ok(resources.every(v=>Number.isSafeInteger(v.parent)&&v.parent>=0&&v.parent<=8*16*1024*1024
  &&Number.isSafeInteger(v.worker)&&v.worker>=0&&v.worker<=4*3*16*1024*1024
  &&Number.isSafeInteger(v.gradients)&&v.gradients>=0&&v.gradients<=expectedBatch.train.length*audit.parameterCount*8&&v.active>=0&&v.active<=4));
 assert.ok(pool.resources.some(value=>value.kind==='causal-gradient'&&value.registerBytes>0));
 assert.ok(pool.resources.every(value=>Number.isSafeInteger(value.sourceArrayBytes)&&value.sourceArrayBytes>0
  &&value.candidateArrayBytes===0&&Number.isSafeInteger(value.registerBytes)&&value.registerBytes>=0
  &&Number.isSafeInteger(value.registerCacheBytes)&&value.registerCacheBytes>=0
  &&value.registerBytes+value.registerCacheBytes<=16*1024*1024),'raw worker resource packets stay inside the actual register budget');
 assert.equal(s.causalActiveWorkers,0);assert.equal(s.causalGradientArrayBytes,0);assert.equal(s.workerInputArrayBytes,0);
 assert.equal(s.causalSchedule.directSamples,2);assert.equal(s.causalSchedule.pipelineSamples,1);
 assert.deepEqual(parallel.wb.api.model(),source);assert.equal(s.acceptedPasses,0);
 assert.equal(writes(parallel).length,initialWrites);assert.equal(parallel.files.size,1);
 assert.equal(parallel.wb.status().omni.saveUncertain,false);
}finally{gate.resolve();inline.wb.cancel('TEST_DONE');parallel.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});
 delete globalThis.__boundedPipelineInline;await workersClosed();}
""", timeout=90)

    def test_two_gradient_lane_pause_discards_genuine_receipts_and_never_starts_the_reducer(self):
        self.run_js(r"""
const pool=causalWorkers({capturePackets:true,holdResults:(packet,worker)=>worker.requestKinds.get(packet.id)==='causal-gradient'}),
 h=await ready({files:await protectedCausalSeed({replay:'hej hej hej hej hej hej',carrierPoints:96}),causalWorkerFactory:pool.factory,causalWorkerLimit:9,geometryPhase:()=>{}}),
 source=h.wb.api.model(),initialWrites=writes(h).length;
let execution=null;
try{
 execution=h.wb.api.start({maxPasses:4,steps:1});execution.catch(()=>{});
 await until(()=>pool.held.length===2,25);assert.ok(pool.workers.length<=4);
 assert.equal(pool.workers.flatMap(worker=>worker.requests).filter(kind=>kind==='causal-train').length,3);
 assert.equal(pool.peakGradients,2);assert.ok(pool.samples.every(value=>value.gradients<=2&&value.active<=4));
 assert.ok(pool.held.every(v=>v.packet.result.status==='PASS'&&v.packet.result.gradients instanceof Float64Array));
 h.wb.api.pause();assert.equal((await execution).status,'PASS');execution=null;
 assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
 assert.equal(pool.workers.flatMap(w=>w.requests).filter(k=>k==='causal-apply').length,0);
 const posts=pool.events.filter(e=>e.direction==='out'&&e.kind.startsWith('causal-')).length;
 for(const {worker,packet} of pool.held)worker.lastListener?.({data:packet});
 await turn();await turn();assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
 assert.equal(pool.events.filter(e=>e.direction==='out'&&e.kind.startsWith('causal-')).length,posts,'late results cannot resume a paused pipeline');
 const s=h.wb.status().service;assert.equal(s.causalActiveWorkers,0);assert.equal(s.causalGradientArrayBytes,0);assert.equal(s.workerInputArrayBytes,0);
 assert.equal(pool.activeJobs,0);assert.equal(pool.activeGradients,0);
 for(const worker of pool.workers){assert.equal(worker.activeRequests.size,0);assert.equal(worker.credits.size,0);}
 assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});await workersClosed();}
""")

    def test_pipeline_reuses_only_an_unchanged_head_score_prefetches_next_rows_and_invalidates_on_material_change(self):
        self.run_js(r"""
const files=await seedCausal({replay:'hej hej hej hej hej hej',carrierPoints:96}),entry=files.get('geometric-checkpoint'),source=C.cloneModel(entry.model);
// These real historical anchors deliberately reject every proposed update.
// Three direct trials and one real pipeline trial keep the same retained head.
source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,0]));
const packed=await packModel(source,{learningState:entry.learningState}),pool=causalWorkers({capturePackets:true}),
 h=await ready({files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]),causalWorkerFactory:pool.factory,causalWorkerLimit:9});
try{
 const initialWrites=writes(h).length;assert.equal((await h.wb.api.start({maxPasses:4,steps:1})).status,'PASS');
 let s=h.wb.status().service,packets=pool.workers.flatMap(w=>w.packets);
 assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);assert.equal(s.acceptedPasses,0);
 assert.equal(s.pipelineTrainPasses,1);assert.equal(s.pipelineGradientJobs,13);assert.equal(s.sourceScoreComputations,1);assert.equal(s.sourceScoreReuses,3);
 assert.equal(s.datasetPrefetchHits,3);assert.equal(s.lastLanguageTimings.beforeReused,true);assert.equal(s.lastLanguageTimings.prefetchedDataset,true);
 assert.equal(s.lastLanguageTimings.beforeExecutionLane,'exact-head-cache');
 const scoreAudit=verifyScoreBindings(pool,source);assert.equal(packets.filter(p=>p.kind==='causal-apply').length,1);
 const oldRevision=h.wb.api.session().revision,oldCount=packets.filter(p=>p.kind==='causal-score').length;
 assert.equal((await h.wb.api.addMaterial('nytt material om geometri och logik')).status,'PASS');
 assert.ok(h.wb.api.session().revision>oldRevision);const afterMaterialWrites=writes(h).length;
 assert.equal((await h.wb.api.start({maxPasses:1,steps:1})).status,'PASS');
 s=h.wb.status().service;packets=pool.workers.flatMap(w=>w.packets);
 const refreshed=verifyScoreBindings(pool,source,{baselinePairs:2});
 assert.equal(refreshed.sourceScores.length,6,'a new material revision requires exact wide, historical and discovery baseline scores');
 assert.equal(packets.filter(p=>p.kind==='causal-score').length,
  oldCount+refreshed.panels.discoveryValidation.length/6+2+refreshed.confirmations.length-scoreAudit.confirmations.length);
 assert.equal(s.lastLanguageTimings.beforeReused,false);assert.equal(s.lastLanguageTimings.prefetchedDataset,false);
 assert.equal(s.acceptedPasses,0);assert.equal(writes(h).length,afterMaterialWrites);assert.deepEqual(h.wb.api.model(),source);
 assert.equal(s.causalActiveWorkers,0);assert.equal(s.causalGradientArrayBytes,0);assert.equal(s.workerInputArrayBytes,0);
 assert.equal(h.files.size,1);assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_pipeline_rejects_an_out_of_range_apply_geometry_step_before_model_or_checkpoint_adoption(self):
        self.run_js(r"""
let tampered=false;
const pool=causalWorkers({capturePackets:true,onPacket:(packet,worker)=>{
 if(packet.kind==='geometry'&&worker.requestKinds.get(packet.id)==='causal-apply'){
  const source=worker.packets.find(p=>p.id===packet.id).model;packet.event.aiSteps=source.language.steps+2;tampered=true;
 }
}}),h=await ready({files:await protectedCausalSeed({replay:'hej hej hej hej hej hej',carrierPoints:96}),causalWorkerFactory:pool.factory,causalWorkerLimit:9,geometryPhase:()=>{}}),
 source=h.wb.api.model(),initialWrites=writes(h).length;
try{
 await assert.rejects(h.wb.api.start({maxPasses:4,steps:1}),/GEOMETRIC_CAUSAL_GEOMETRY_INVALID/);
 assert.equal(tampered,true);assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
 assert.equal(h.wb.status().omni.saveUncertain,false);const s=h.wb.status().service;
 assert.equal(s.causalActiveWorkers,0);assert.equal(s.causalGradientArrayBytes,0);assert.equal(s.workerInputArrayBytes,0);assert.equal(pool.activeJobs,0);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_adaptive_routes_measure_small_batches_and_keep_large_batches_inside_the_copy_budget(self):
        # Compare eight real Main and worker trials, including the 25-row
        # domain-balanced plan after four rejected narrow trials. The request
        # copy budget changes scheduling while preserving the complete batch,
        # numerical parity and held-out protection. This case has a 180s bound.
        self.run_js(r"""
// Hold the primary head fixed with a real BUDGET outcome so this test can
// compare every causal packet against one exact source on both route plans.
const factory=await controlledFactory(`const result=await core.trainAsync(args[0],args[1],{...args[2],budgetMs:.000001});
 if(result.status!=='BUDGET')throw Error('EXPECTED_REAL_PRIMARY_BUDGET');return result;`);
const files=await seedCausal({replay:'hej hej hej hej hej hej',carrierPoints:96}),entry=files.get('geometric-checkpoint'),source=C.cloneModel(entry.model);
source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,0]));
const packed=await packModel(source,{learningState:entry.learningState}),seed=new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]),
 pool=causalWorkers({capturePackets:true}),inline=await ready({factory,files:structuredClone(seed)});
let parallel;
parallel=await ready({factory,files:structuredClone(seed),causalWorkerFactory:pool.factory,causalWorkerLimit:9,geometryPhase:()=>{}});
try{
 const initialWrites=writes(parallel).length,a=await inline.wb.api.start({maxPasses:8,steps:1}),
  b=await parallel.wb.api.start({maxPasses:8,steps:1});
 assert.equal(a.status,'PASS');assert.equal(b.status,'PASS');
 const s=parallel.wb.status().service,serial=inline.wb.status().service,
  packets=pool.workers.flatMap(w=>w.packets),results=pool.workers.flatMap(w=>w.results),
  direct=packets.filter(p=>p.kind==='causal-train'),apply=packets.filter(p=>p.kind==='causal-apply'),
  gradients=packets.filter(p=>p.kind==='causal-gradient'),growth=packets.filter(p=>p.kind==='causal-grow-train'),
  jobs=parallel.operations.filter(op=>/^geometric-knowledge-/.test(op.kind)),schedule=s.causalSchedule;
 const buffers=new Set(),pending=[source];while(pending.length){const value=pending.pop();
  if(ArrayBuffer.isView(value))buffers.add(value.buffer);else if(value&&typeof value==='object')pending.push(...Object.values(value));}
 const sourceBytes=[...buffers].reduce((sum,buffer)=>sum+buffer.byteLength,0),
  copyBytes=rows=>rows*2*(sourceBytes+C.describe(source).language.parameterCount*8);
 assert.ok(copyBytes(13)<=4*1024*1024,'the complete authored/procedural/replay narrow request fits the owned-copy budget');
 assert.ok(copyBytes(31)>4*1024*1024,'the actual broadened request exceeds that same budget');
 assert.equal(s.passes,8);assert.equal(s.languageTrials,8);assert.equal(jobs.length,8);
 assert.equal(s.primary.passes,1);assert.equal(s.primary.acceptedPasses,0);assert.equal(s.primary.attemptedUpdates,0);
 const bindings=bindCausalControls(pool,source,entry.learningState,8),retryPackets=bindings.flatMap(binding=>binding.retry?[binding.retry]:[]);
 assert.equal(direct.length,7+retryPackets.length);assert.equal(apply.length,1,'an over-budget batch keeps all training on the direct route');
 assert.equal(direct.length+apply.length,8+retryPackets.length,'only the separately bound optional retries add control work');
 assert.equal(s.pipelineTrainPasses,apply.length);assert.equal(s.pipelineGradientJobs,gradients.length);
 assert.equal(gradients.length,apply.reduce((sum,packet)=>sum+packet.data.examples.length,0),'each real batch row produces one raw gradient');
 for(const packet of gradients)assert.equal(packet.options.gradientStrategy,undefined,'leaves never balance one area in isolation');
 const controlEvents=pool.events.filter(e=>e.direction==='out'&&['causal-train','causal-apply'].includes(e.kind)),
  controls=bindings.map(binding=>binding.primary);
 assert.deepEqual(controls.map(packet=>packet.kind),[
  'causal-train','causal-train','causal-train','causal-apply',
  'causal-train','causal-train','causal-train','causal-train'],
  'matched growth does not earn timing samples, and the broadened shape stays below the parallel copy limit');
 for(const packet of apply)assert.ok(copyBytes(packet.data.examples.length)<=4*1024*1024);
 for(const [index,packet] of controls.entries()){
  const {data:expected,plan}=bindings[index];
  assert.deepEqual(packet.data.examples,expected.train,'each completed Workbench trial advances the actual training row by one');
  assert.deepEqual(packet.data.validationExamples,expected.validation,'sampling never changes the held-out guard');
  assert.equal(packet.options.gradientStrategy,index<4?undefined:'domain-minnorm');
  assert.equal(packet.options.gradientMask,index>=4&&plan.gradientMask==='norm'?'norm':undefined,
   'the actual executed-strategy cursor chooses recovery and full-weight probes');
  assert.equal(packet.options.learningRate,index<4?[.1,.05,.2,.025][index]:.1,
   'the balanced search gives one rate several different real batches instead of locking rows to rate positions');
  assert.equal(packet.data.examples.length,index<4?13:31,'a stalled learner broadens its complete authored/procedural/replay TRAIN batch');
  assert.deepEqual(packet.model,source,'balanced work still uses the one retained checkpoint head');
 }
 assert.equal(new Set(controls.map(packet=>plain(packet.data.examples))).size,8);
 assert.equal(growth.length,2,'existing growth policy still compares its two separate real candidates');
 for(const [index,packet] of growth.entries()){
  const control=controls[index===0?0:4];
  assert.deepEqual(packet.data.examples,control.data.examples,'growth and control receive the same training rows');
  assert.deepEqual(packet.data.validationExamples,control.data.validationExamples,'growth and control receive the same held-out guard');
  assert.equal(packet.options.learningRate,control.options.learningRate);
  assert.equal(packet.options.gradientStrategy,control.options.gradientStrategy,'growth uses the matched gradient policy');
  assert.equal(packet.options.gradientMask,control.options.gradientMask==='norm'?'norm-growth':undefined);
 }
 assert.equal(s.languageAttemptedUpdates,[...controls,...growth,...retryPackets].reduce((sum,p)=>sum+(p.options.trialSteps??1),0));
 assert.equal(s.attemptedUpdates,s.languageAttemptedUpdates);
 assert.equal(s.languageAttemptedUpdates,serial.languageAttemptedUpdates);
 assert.equal(results.reduce((sum,p)=>sum+(p.result.updates??0),0),s.languageAttemptedUpdates);
 assert.equal(jobs.reduce((sum,job)=>sum+job.units,0),s.languageAttemptedUpdates);
 assert.equal(s.registerTransitions,results.reduce((sum,p)=>sum+(p.result.virtualTransitions??0),0));
 assert.equal(s.sourceScoreComputations,1);assert.equal(s.sourceScoreReuses,7);assert.equal(s.datasetPrefetchHits,6,'the old narrow prefetch is invalid at the balanced-plan boundary');
 const scoreAudit=verifyScoreBindings(pool,source);assert.equal(s.lastLanguageTimings.beforeReused,true);
 assert.equal(s.lastLanguageTimings.prefetchedDataset,true);
 assert.equal(schedule.directSamples,0);assert.equal(schedule.pipelineSamples,0);
 assert.equal(schedule.mode,'direct');assert.equal(schedule.directUnitMs,null);assert.equal(schedule.pipelineUnitMs,null);
 assert.equal(s.lastLanguageTimings.controlExecutionLane,'worker');
 schedule.directSamples=999;assert.notEqual(parallel.wb.status().service.causalSchedule.directSamples,999);
 assert.deepEqual(parallel.wb.api.model(),source);assert.deepEqual(parallel.wb.api.model(),inline.wb.api.model());
 assert.deepEqual(parallel.wb.api.session(),inline.wb.api.session());assert.equal(s.acceptedPasses,0);
 assert.deepEqual(s.languageGroupedMetrics,serial.languageGroupedMetrics);assert.deepEqual(s.lastLanguageGrowth,serial.lastLanguageGrowth);
 assert.equal(s.languageTrainingLoss,serial.languageTrainingLoss);assert.equal(s.languageValidationLoss,serial.languageValidationLoss);
 assert.deepEqual(s.lastLanguageDecision,serial.lastLanguageDecision);
 const lastEvent=controlEvents.at(-1),lastWorker=pool.workers.find(worker=>worker.lane===lastEvent.lane),
  lastControl=lastWorker.results.find(packet=>packet.id===lastEvent.id).result,decision=s.lastLanguageDecision;
 const rejected=currentRejections(scoreAudit.wide,lastControl.validation);
 const prequalified=lastControl.afterLoss<lastControl.beforeLoss&&lastControl.validation.loss<=scoreAudit.wide.loss+1e-10&&!rejected.length;
 assert.equal(decision.reason,lastControl.afterLoss<lastControl.beforeLoss
  ?rejected.length?'DOMAIN_REGRESSION':prequalified?'ANCHOR_REGRESSION':'VALIDATION_REGRESSION':'NO_TRAIN_GAIN');
 assert.deepEqual(decision.rejectedGroups,rejected,'Current-panel diagnostics identify the actual regressing areas');
 assert.deepEqual(decision.anchorRejectedGroups,prequalified?O.CAUSAL_KNOWLEDGE_DOMAINS:[],
  'The independently confirmed historical panel keeps its original six best-loss anchors');
 assert.equal(decision.round,8);assert.equal(decision.examples,31);assert.equal(decision.gradientStrategy,'domain-minnorm');
 const decisionCopy=structuredClone(decision);decision.rejectedGroups.push('poison');decision.round=999;
 assert.deepEqual(parallel.wb.status().service.lastLanguageDecision,decisionCopy,'published diagnostics own their nested group list');
 assert.equal(writes(parallel).length,initialWrites);assert.equal(parallel.files.size,1);
 assert.ok(pool.workers.length<=4&&pool.peakActive<=4);assert.equal(pool.peakGradients,2);
 assert.ok(pool.samples.some(value=>value.gradients===2));assert.ok(pool.samples.every(value=>value.gradients<=2&&value.active<=4));
 assert.equal(pool.activeJobs,0);assert.equal(pool.activeGradients,0);
 assert.ok(pool.resources.some(value=>value.kind==='causal-gradient'&&value.registerBytes>0));
 assert.ok(pool.resources.every(value=>Number.isSafeInteger(value.registerBytes)&&value.registerBytes>=0
  &&Number.isSafeInteger(value.registerCacheBytes)&&value.registerCacheBytes>=0
  &&value.registerBytes+value.registerCacheBytes<=16*1024*1024));
 for(const worker of pool.workers){assert.equal(worker.peakRequests,1);assert.ok(worker.peakCredits<=1);assert.equal(worker.nestedTraffic.length,0);
  assert.equal(worker.activeRequests.size,0);assert.equal(worker.credits.size,0);}
 assert.equal(s.causalActiveWorkers,0);assert.equal(s.causalGradientArrayBytes,0);assert.equal(s.workerInputArrayBytes,0);
 assert.equal(parallel.wb.status().omni.saveUncertain,false);
}finally{inline.wb.cancel('TEST_DONE');parallel.wb.cancel('TEST_DONE');await workersClosed();}
""", timeout=180)

    def test_optional_balancing_capacity_failure_keeps_the_head_and_continues_small_mean_trials(self):
        self.run_js(r"""
const files=await seedCausal({replay:'hej hej hej hej hej hej',carrierPoints:96}),entry=files.get('geometric-checkpoint'),source=C.cloneModel(entry.model);
source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,0]));
const packed=await packModel(source,{learningState:entry.learningState}),audit={thrown:false,calls:[],capacity:null,onNext:null,
 parameterCount:C.describe(source).language.parameterCount,lastControl:null},
 before=await C.scoreCausalKnowledgeAsync(source,O.causalKnowledgeDataset(entry.learningState,
  {context:source.language.context,validationPerDomain:4,anchorValidation:true}).validation);
globalThis.__balanceCapacityAudit=audit;
const factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
export async function trainCausalKnowledgeAsync(...args){
 const audit=globalThis.__balanceCapacityAudit,options=args[2]??{};
 audit.calls.push({strategy:options.gradientStrategy??'mean',examples:args[1].length});
 if(options.gradientStrategy==='domain-minnorm'&&!audit.thrown){audit.thrown=true;throw new RangeError('REGISTERS_BUDGET_EXCEEDED');}
 if(audit.thrown&&audit.capacity===null)audit.onNext();
 const result=await core.trainCausalKnowledgeAsync(...args);
 if(core.describe(args[0]).language.parameterCount===audit.parameterCount)audit.lastControl=result;
 return result;
}`),h=await ready({factory,files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]])});
try{
 const initialWrites=writes(h).length;
 audit.onNext=()=>{
  const state=h.wb.status(),decision=state.service.lastLanguageDecision;
  assert.equal(decision.reason,'BALANCE_CAPACITY');assert.equal(decision.gradientStrategy,'domain-minnorm');
  assert.equal(decision.round,5);assert.equal(decision.examples,31);assert.deepEqual(decision.rejectedGroups,[]);
  assert.ok(Number.isFinite(state.service.lastLanguageTimings.computeAndSelectionMs),'a recovered capacity result is renderable');
  assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
  audit.capacity=structuredClone(decision);decision.rejectedGroups.push('poison');
  assert.deepEqual(h.wb.status().service.lastLanguageDecision,audit.capacity,'capacity diagnostics are independently owned');
 };
 assert.equal((await h.wb.api.start({maxPasses:6,steps:1})).status,'PASS');
 const s=h.wb.status().service;
 assert.equal(audit.thrown,true);assert.ok(audit.capacity);
 const failed=audit.calls.findIndex(call=>call.strategy==='domain-minnorm');
 assert.ok(failed>=0);assert.equal(audit.calls[failed].examples,31);
 assert.deepEqual(audit.calls[failed+1],{strategy:'mean',examples:13},'a capacity error resumes the ordinary smaller plan');
 assert.equal(audit.calls.filter(call=>call.strategy==='domain-minnorm').length,1,'unchanged capacity is not retried on every pass');
 assert.equal(s.passes,6);assert.equal(s.languageTrials,5);assert.equal(s.acceptedPasses,0);
 assert.equal(s.lastLanguageDecision.round,6);assert.equal(s.lastLanguageDecision.gradientStrategy,'mean');
 assert.equal(s.lastLanguageDecision.examples,13);
 assert.deepEqual(s.lastLanguageDecision.rejectedGroups,currentRejections(before,audit.lastControl.validation),
  'Current wide-panel regressions are reported separately from the six historical zero anchors');
 assert.equal(h.operations.filter(operation=>operation.kind==='geometric-knowledge-capacity').length,1);
 assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
 assert.equal(h.files.size,1);assert.equal(s.causalActiveWorkers,0);assert.equal(s.causalGradientArrayBytes,0);
 assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{h.wb.cancel('TEST_DONE');delete globalThis.__balanceCapacityAudit;await workersClosed();}
""")

    def test_small_occupied_bank_keeps_its_valid_dense_decoder_running_when_factors_do_not_fit(self):
        self.run_js(r"""
const seed=await ready();let source,replay;
try{source=(await C.enableCausalLanguageAsync(C.attachFactorizedTensor(seed.wb.api.model(),{rows:3500,columns:1048576,rank:2}))).model;
 // The decoder's left-factor span is small, but the same bank has ample
 // genuine scratch space for a fully executable legacy training pass.
 source=C.writeTensorFactorTile(source,'left',{row:3460,column:0,rows:1,columns:1},Int16Array.of(77));replay=seed.wb.api.session();
}finally{seed.wb.cancel('SEED_DONE');}
const packed=await packModel(source,{learningState:replay}),h=await ready({files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]])});
try{assert.equal((await h.wb.api.start({maxPasses:1,steps:1})).status,'PASS');
 assert.equal(h.wb.status().language.factorRank,undefined);assert.equal(h.wb.status().language.parameterCount,6736);
 assert.equal(h.wb.status().service.languageTrials,1);assert.equal(h.wb.status().omni.saveUncertain,false);
 assert.deepEqual(C.readTensorFactorTile(h.wb.api.model(),'left',{row:3460,column:0,rows:1,columns:1}),Int16Array.of(77));
 assert.equal(h.files.size,1);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_factor_activation_is_held_until_checkpoint_ack_without_counting_a_learning_step(self):
        self.run_js(r"""
for(const badAck of [false,true]){
 const seed=await seedCausal({factors:false}),pool=causalWorkers(),gate=deferred();let stored=false;
 const h=await ready({files:structuredClone(seed),causalWorkerFactory:pool.factory}),source=h.wb.api.model(),before=plain(source),
  originalSteps=source.language.steps;
 let execution=null;
 try{
  h.options.writeGate=gate.promise;h.options.badAck=badAck;h.options.onStored=()=>stored=true;
  execution=h.wb.api.start({maxPasses:1,steps:1});execution.catch(()=>{});
  await until(()=>stored,20);
  assert.equal(plain(h.wb.api.model()),before,'conversion is unretained until the real checkpoint ACK');
  assert.equal(h.files.get('geometric-checkpoint').model.language.factorRank,16);
  assert.equal(h.files.get('geometric-checkpoint').model.language.steps,originalSteps);
  assert.equal(pool.workers.length,0,'no training starts from an unacknowledged factor head');
  assert.ok(!h.operations.some(op=>/^geometric-knowledge/.test(op.kind)));
  h.wb.api.pause();gate.resolve();
  if(badAck){await assert.rejects(execution,/GEOMETRIC_SAVE_UNVERIFIED/);assert.equal(plain(h.wb.api.model()),before);
   assert.equal(h.wb.status().omni.saveUncertain,true);
  }else{assert.equal((await execution).status,'PASS');assert.equal(h.wb.status().language.factorRank,16);
   assert.equal(h.wb.status().language.parameterCount,8528);assert.equal(h.wb.status().language.steps,originalSteps);
   assert.equal(h.wb.status().omni.saveUncertain,false);
  }
  execution=null;assert.equal(h.files.size,1);
 }finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});await workersClosed();}
}
""")

    def test_existing_dense_decoder_upgrades_at_start_without_a_training_step_or_losing_its_model(self):
        self.run_js(r"""
const seed=await ready();let source,session;
try{source=(await C.enableCausalLanguageAsync(seed.wb.api.model())).model;source.language.steps=115;session=seed.wb.api.session();}
finally{seed.wb.cancel('SEED_DONE');}
const original=C.inspect(source).words.slice(),weights=C.readTensorTile(source,{row:0,column:source.language.offset,rows:1,columns:C.describe(source).language.parameterCount}),
 packed=await packModel(source,{learningState:session}),files=new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]);
let h,stored=false;h=await ready({files,onStored:file=>{
 if(file.model.tensor.schema==='gg.cloud-geometric-tensor.factorized.v1'){stored=true;h.wb.api.pause();}
}});
try{
 const result=await h.wb.api.start({maxPasses:1,steps:1}),model=h.wb.api.model(),info=C.describe(model);
 assert.equal(result.status,'PASS');assert.equal(stored,true);assert.equal(model.language.steps,115);
 assert.equal(info.language.parameterCount,weights.length);assert.equal(info.tensor.reservedWeights,4194304**2);
 assert.equal(model.tensor.memory.fixedCloud,source.tensor.memory.fixedCloud);
 assert.deepEqual(C.inspect(model).words,original);
 assert.deepEqual(C.readTensorFactorTile(model,'left',{row:64,column:0,rows:weights.length/2,columns:2}),weights);
 assert.deepEqual(h.wb.api.session(),session);assert.equal(files.size,1);
 assert.ok(!h.operations.some(op=>/^geometric-knowledge/.test(op.kind)),'Storage growth is not a trained AI step');
 assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_existing_unrelated_dense_values_survive_enable_and_prevent_automatic_repacking(self):
        self.run_js(r"""
const seed=await ready(),slot={row:10,column:50,rows:1,columns:1};let source,replay;
try{source=C.writeTensorTile(C.attachTensor(seed.wb.api.model()),slot,Int16Array.of(77));replay=seed.wb.api.session();}
finally{seed.wb.cancel('SEED_DONE');}
const packed=await packModel(source,{learningState:replay}),files=new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]),h=await ready({files});
try{
 assert.equal((await h.wb.api.enableLanguage()).status,'PASS');
 assert.equal(h.wb.api.model().tensor.schema,source.tensor.schema);
 assert.deepEqual(C.readTensorTile(h.wb.api.model(),slot),Int16Array.of(77));
 assert.equal((await h.wb.api.start({maxPasses:1,steps:1})).status,'PASS');
 assert.equal(h.wb.api.model().tensor.schema,source.tensor.schema);
 assert.deepEqual(C.readTensorTile(h.wb.api.model(),slot),Int16Array.of(77));
 assert.equal(h.wb.api.model().sharedFeatures,undefined);
 assert.deepEqual(h.wb.status().service.sharedConnection,{status:'DEFERRED',reason:'BANK_LAYOUT'});
 assert.equal(h.wb.status().omni.saveUncertain,false);assert.equal(files.size,1);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_occupied_shared_adapter_region_defers_connection_without_overwriting_existing_matrix_values(self):
        self.run_js(r"""
const seed=await protectedCausalSeed({shared:false}),entry=seed.get('geometric-checkpoint'),
 source=C.writeTensorFactorTile(entry.model,'right',{row:32,column:0,rows:1,columns:1},Int16Array.of(77)),
 packed=await packModel(source,{learningState:entry.learningState}),
 h=await ready({files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]])}),before=h.wb.api.model(),count=writes(h).length;
try{
 const result=await h.wb.api.start({maxPasses:1,steps:1});
 assert.equal(result.status,'PASS');assert.equal(result.service.languageTrials,1);
 assert.equal(h.wb.api.model().sharedFeatures,undefined);
 assert.deepEqual(result.service.sharedConnection,{status:'DEFERRED',reason:'REGION_OCCUPIED'});
 assert.deepEqual(C.readTensorFactorTile(h.wb.api.model(),'right',{row:32,column:0,rows:1,columns:1}),Int16Array.of(77));
 assert.deepEqual(h.wb.api.model(),before);assert.equal(writes(h).length,count);
 result.service.sharedConnection.reason='poison';
 assert.equal(h.wb.status().service.sharedConnection.reason,'REGION_OCCUPIED');
 assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_two_real_lanes_overlap_and_keep_the_exact_finite_inline_result(self):
        self.run_js(r"""
const files=await seedCausal(),pool=causalWorkers(),geometry=[],resources=[],inline=await ready({files:structuredClone(files)});
let parallel;parallel=await ready({files:structuredClone(files),causalWorkerFactory:pool.factory,geometryPhase:event=>{
 if(event){geometry.push(event);const value=parallel.wb.status().service;
  resources.push({active:value.causalActiveWorkers,parent:value.workerInputArrayBytes,worker:value.causalWorkerArrayBytes});}
}});
try{
 const a=await inline.wb.api.start({maxPasses:1,steps:1}),b=await parallel.wb.api.start({maxPasses:1,steps:1});
 assert.equal(a.status,'PASS');assert.equal(b.status,'PASS');
 assert.deepEqual(parallel.wb.api.model(),inline.wb.api.model());assert.deepEqual(parallel.wb.api.session(),inline.wb.api.session());
 assert.deepEqual(parallel.wb.status().service.languageGroupedMetrics,inline.wb.status().service.languageGroupedMetrics);
 assert.deepEqual(parallel.wb.status().language.knowledgeAnchors,parallel.wb.api.model().language.knowledgeAnchors);
 assert.equal(parallel.wb.status().service.lastLanguageGrowth.candidateParameters,8576);
 assert.equal(pool.workers.length,2);assert.equal(new Set(pool.workers.map(worker=>worker.startedThreadId)).size,2);
 assert.equal(pool.peakActive,2,'two independent real threads must have overlapping dispatched jobs');
 assert.ok(geometry.length>0&&geometry.every(event=>event.verified&&event.source==='geometric-registers'));
 assert.ok(resources.some(value=>value.active===2&&value.parent>0&&value.worker>0));
 assert.ok(resources.every(value=>value.active>=0&&value.active<=2&&Number.isSafeInteger(value.parent)&&Number.isSafeInteger(value.worker)));
 for(const worker of pool.workers){assert.ok(worker.requests.length>0);assert.ok(worker.peakCredits>0&&worker.peakCredits<=4);}
 assert.ok(pool.events.some(event=>event.direction==='out'&&event.kind==='ack'));
 assert.equal(parallel.files.size,1);
}finally{inline.wb.cancel('TEST_DONE');parallel.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_pause_cancels_both_lanes_and_ignores_genuine_late_results(self):
        self.run_js(r"""
const pool=causalWorkers({holdResults:true}),h=await ready({files:await seedCausal(),causalWorkerFactory:pool.factory,
 geometryPhase:()=>{}}),original=plain(h.wb.api.model()),initialWrites=writes(h).length;
try{
 const execution=h.wb.api.start({maxPasses:1,steps:1});execution.catch(()=>{});
 await until(()=>pool.held.length>=2,20);assert.equal(pool.peakActive,2);
 h.wb.api.pause();const result=await execution;assert.equal(result.status,'PASS');
 assert.equal(plain(h.wb.api.model()),original);assert.equal(writes(h).length,initialWrites);
 for(const {worker,packet} of pool.held)worker.lastListener?.({data:packet});
 await turn();assert.equal(plain(h.wb.api.model()),original);assert.equal(writes(h).length,initialWrites);
 assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_save_ack_controls_adoption_and_bad_ack_keeps_the_old_head(self):
        self.run_js(r"""
// Lifecycle-only fixture: keep its frozen, real authored TRAIN rows and all
// actual24+old12 checks. Separate provenance tests exercise procedural panels;
// this fixed tuple is not a claim about production curriculum learning.
const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
 {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
 {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)
 +',discoveryValidation:[],discoveryRetentionValidation:[],curriculumCoverage:{...data.curriculumCoverage,supported:false,trainExamples:0,validationExamples:0,skipReason:"LIFECYCLE_TRAIN_FIXTURE"}};}',
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',shim),seed=await seedCausal();
for(const badAck of [false,true]){
 const pool=causalWorkers(),gate=deferred();let stored=false;
 const h=await ready({factory,files:structuredClone(seed),causalWorkerFactory:pool.factory,writeGate:gate.promise,badAck,onStored:()=>stored=true}),
  original=plain(h.wb.api.model());
 const completed=()=>h.operations.filter(operation=>/^geometric-knowledge-/.test(operation.kind));
 try{
  const execution=h.wb.api.start({maxPasses:1,steps:1});execution.catch(()=>{});
  await until(()=>stored,20);assert.equal(plain(h.wb.api.model()),original,'candidate may not become the head before its save acknowledgement');
  const heldAt=performance.now(),pending=h.wb.status().service;
  assert.equal(completed().length,0,'a trial waiting for save ACK is not a completed graph job');
  assert.equal(pending.currentLanguageTimings.phase,'CHECKPOINT');assert.equal(pending.lastLanguageTimings,null);
  pending.currentLanguageTimings.checkpointMs=900000;
  assert.notEqual(h.wb.status().service.currentLanguageTimings.checkpointMs,900000,'timing snapshots are not mutable service state');
  await new Promise(resolve=>setTimeout(resolve,20));assert.equal(completed().length,0);
  const heldMs=performance.now()-heldAt;
  h.wb.api.pause();gate.resolve();
  if(badAck){await assert.rejects(execution);assert.equal(plain(h.wb.api.model()),original);assert.equal(h.wb.status().omni.saveUncertain,true);
   assert.equal(completed().length,0,'an invalid save ACK never publishes a completed pass sample');assert.equal(h.wb.status().service.lastLanguageTimings,null);}
  else{assert.equal((await execution).status,'PASS');assert.equal(h.wb.status().language.steps,116);assert.equal(h.wb.status().omni.saveUncertain,false);
   assert.deepEqual(h.wb.api.model(),h.files.get('geometric-checkpoint').model);
   const service=h.wb.status().service,timing=service.lastLanguageTimings,jobs=completed();
   assert.equal(jobs.length,1);assert.equal(timing.completion,'PASS');assert.equal(timing.totalMs,service.lastTrialMs);assert.equal(jobs[0].cpuMs,timing.totalMs);
   assert.ok(timing.checkpointMs>=heldMs,'full pass timing includes the held ACK');
   assert.ok(timing.totalMs+1e-6>=timing.preparationMs+timing.computeAndSelectionMs+timing.checkpointMs+timing.cleanupMs);
   assert.ok(timing.roundTripOverlapMs>0,'overlapping branch intervals are recorded separately');
   for(const role of ['before','control','candidate']){
    assert.equal(timing[role+'ExecutionLane'],'worker');assert.ok(timing[role+'WorkerElapsedMs']>=0);
    assert.ok(Math.abs(timing[role+'RoundTripMs']-(timing[role+'FinishedMs']-timing[role+'StartedMs']))<1e-6);
   }
   timing.totalMs=-1;assert.ok(h.wb.status().service.lastLanguageTimings.totalMs>=0);
  }
 }finally{gate.resolve();h.wb.cancel('TEST_DONE');await workersClosed();}
}
""")

    def test_live_student_waits_for_checkpoint_ack_and_resumes_without_claiming_joint_gain(self):
        self.run_js(r"""
const files=await protectedCausalSeed(),h=await ready({files}),gate=deferred();
try{
 const before=h.wb.api.model().language.steps;
 let stored=false;
 h.options.writeGate=gate.promise;h.options.onStored=f=>{if(f.learningState.rsi)stored=true;};
 const run=h.wb.api.start({liveScene:true,maxPasses:6,steps:1});
 await until(()=>stored,35);
 const s=h.wb.status().rsi;
 assert.ok(s.attempts>=2&&s.accepted>0&&s.pending);
 assert.equal(s.saved,0);assert.equal(h.wb.api.session().rsi,undefined);
 gate.resolve();assert.equal((await run).status,'PASS');
 assert.equal(h.wb.status().rsi.saved,s.accepted);
 assert.equal(h.wb.status().service.acceptedPasses,0);
 assert.equal(h.wb.api.model().language.steps,before);
 const resumed=await ready({files});
 try{
  assert.deepEqual(resumed.wb.api.session().rsi,h.wb.api.session().rsi);
  assert.equal(resumed.wb.status().rsi.saved,s.accepted);
  assert.equal(resumed.wb.status().rsi.attempts,0);
 }finally{resumed.wb.cancel('TEST_DONE');}
}finally{gate.resolve();h.wb.cancel('TEST_DONE');await workersClosed();}
""",timeout=100)

    def test_retained_trial_records_one_complete_wall_time_without_a_checkpoint(self):
        self.run_js(r"""
const seed=await seedCausal(),entry=seed.get('geometric-checkpoint'),source=C.cloneModel(entry.model);
source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,0]));
const packed=await packModel(source,{learningState:entry.learningState}),pool=causalWorkers(),
 h=await ready({files:new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]),causalWorkerFactory:pool.factory}),
 before=plain(h.wb.api.model()),initialWrites=writes(h).length;
try{
 assert.equal((await h.wb.api.start({maxPasses:1,steps:1})).status,'PASS');
 const s=h.wb.status().service,t=s.lastLanguageTimings,jobs=h.operations.filter(op=>/^geometric-knowledge-/.test(op.kind));
 assert.equal(s.acceptedPasses,0);assert.equal(writes(h).length,initialWrites);assert.equal(plain(h.wb.api.model()),before);
 assert.equal(jobs.length,1);assert.equal(t.completion,'RETAINED');assert.equal(t.checkpointMs,0);
 assert.equal(jobs[0].cpuMs,t.totalMs);assert.equal(t.totalMs,s.lastTrialMs);
 assert.ok(t.totalMs+1e-6>=t.preparationMs+t.computeAndSelectionMs+t.cleanupMs);
 assert.ok(t.beforeRoundTripMs>0&&t.controlRoundTripMs>0&&t.roundTripOverlapMs>0);
 assert.equal(h.wb.status().omni.saveUncertain,false);assert.equal(h.wb.status().service.causalActiveWorkers,0);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""")

    def test_fallback_is_before_dispatch_only_and_started_failure_is_not_replayed(self):
        self.run_js(r"""
const seed=await seedCausal(),reference=await ready({files:structuredClone(seed)});let boots=0;
const unavailable=await ready({files:structuredClone(seed),causalWorkerFactory:()=>{boots++;throw Error('TEST_BOOT_UNAVAILABLE');}});
try{
 assert.equal((await reference.wb.api.start({maxPasses:1,steps:1})).status,'PASS');
 assert.equal((await unavailable.wb.api.start({maxPasses:1,steps:1})).status,'PASS');assert.ok(boots>0);
 assert.deepEqual(unavailable.wb.api.model(),reference.wb.api.model());
}finally{reference.wb.cancel('TEST_DONE');unavailable.wb.cancel('TEST_DONE');await workersClosed();}
const pool=causalWorkers({failAfterPost:true}),failed=await ready({files:structuredClone(seed),causalWorkerFactory:pool.factory}),
 original=plain(failed.wb.api.model()),initialWrites=writes(failed).length;
try{
 await assert.rejects(failed.wb.api.start({maxPasses:1,steps:1}),/CAUSAL|WORKER/);
 assert.ok(pool.workers.some(worker=>worker.requests.length>0));assert.equal(plain(failed.wb.api.model()),original);
 assert.equal(writes(failed).length,initialWrites);assert.equal(failed.wb.status().omni.saveUncertain,false);
}finally{failed.wb.cancel('TEST_DONE');await workersClosed();}
""")


    def test_live_text_query_uses_the_same_worker_pool_then_learning_resumes(self):
        self.run_js(r"""
const pool=causalWorkers(),h=await ready({files:await seedCausal(),causalWorkerFactory:pool.factory,geometryPhase:()=>{}});
let execution=null;
try{
 execution=h.wb.api.start();execution.catch(()=>{});await until(()=>pool.peakActive===2,20);
 assert.equal((await h.wb.api.predict('hej')).status,'QUEUED');
 await until(()=>h.operations.some(op=>op.kind==='geometric-language-generate'),25);
 assert.ok(pool.workers.some(worker=>worker.requests.includes('causal-generate')));
 await until(()=>pool.workers.reduce((sum,worker)=>sum+worker.requests.filter(kind=>kind==='causal-train').length,0)>=2,20);
 assert.equal(h.wb.status().machine.live,true);assert.equal(h.wb.status().machine.queryPending,false);
 assert.equal(h.wb.status().omni.saveUncertain,false);
 h.wb.api.pause();await execution;execution=null;assert.equal(h.wb.status().machine.live,false);
 assert.equal(h.wb.status().service.causalActiveWorkers,0);
}finally{h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});await workersClosed();}
""")

    def test_primary_computation_can_stay_held_while_causal_trials_finish_and_only_saves_at_their_boundary(self):
        self.run_js(r"""
const seed=await primaryMaintenanceSeed(),gate=deferred(),audit=globalThis.__backgroundPrimary={gate,raw:null,source:null},
 factory=await controlledFactory(`const result=await core.trainAsync(...args),audit=globalThis.__backgroundPrimary;
  audit.raw=structuredClone(result);audit.source=structuredClone(args[0]);await audit.gate.promise;return result;`);
let holdCausal=false;
const pool=causalWorkers({capturePackets:true,holdResults:()=>holdCausal}),
 h=await ready({factory,files:seed,causalWorkerFactory:pool.factory}),source=h.wb.api.model(),initialWrites=writes(h).length;
let execution=null;
try{
 execution=h.wb.api.start({steps:8});execution.catch(()=>{});
 await until(()=>audit.raw&&h.operations.filter(op=>/^geometric-knowledge/.test(op.kind)).length>=12,40);
 assert.equal(audit.raw.status,'PASS');assert.equal(audit.raw.metricsComplete,true);assert.equal(audit.raw.updates,8);
 assert.equal(audit.raw.evaluationTransitions,384,'all64 before and64 after examples execute all three phases');
 assert.ok(audit.raw.after.loss+.0005<audit.raw.before.loss);assert.deepEqual(audit.source,source);
 assert.ok(h.wb.status().service.passes>=12,'four further causal attempts finish while the genuine primary result is held');
 assert.equal(h.wb.status().service.primary.acceptedPasses,0);assert.equal(writes(h).length,initialWrites);
 holdCausal=true;await until(()=>pool.held.length>0,20);
 const completions=h.operations.filter(op=>/^geometric-knowledge/.test(op.kind)).length;
 gate.resolve();await turn();await turn();
 assert.equal(writes(h).length,initialWrites,'a ready primary result cannot write during the held causal trial');
 assert.equal(h.operations.filter(op=>/^geometric-knowledge/.test(op.kind)).length,completions);
 holdCausal=false;for(const {worker,packet} of pool.held.splice(0))worker.lastListener?.({data:packet});
 await until(()=>h.wb.status().service.primary.acceptedPasses===1,20);
 h.wb.api.pause();assert.equal((await execution).status,'PASS');execution=null;
 assert.deepEqual(h.wb.api.model(),audit.raw.model);assert.deepEqual(h.wb.api.model(),h.files.get('geometric-checkpoint').model);
 assert.deepEqual(exactDecoderState(h.wb.api.model()),exactDecoderState(source));
 assert.equal(h.wb.status().service.kind,'knowledge');assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{gate.resolve();holdCausal=false;h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});
 delete globalThis.__backgroundPrimary;await workersClosed();}
""",timeout=90)

    def test_background_primary_rejects_stale_shared_derivative_after_newer_acknowledged_decoder_update(self):
        self.run_js(r"""
// The authored lifecycle TRAIN rows and real24+12 language gates remain
// unchanged. A shared derivative cannot be merged into a newer embedding.
const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
 {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
 {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)
 +',discoveryValidation:[],discoveryRetentionValidation:[],curriculumCoverage:{...data.curriculumCoverage,supported:false,trainExamples:0,validationExamples:0,skipReason:"LIFECYCLE_TRAIN_FIXTURE"}};}',
 oldGate=deferred(),freshGate=deferred(),audit=globalThis.__backgroundPrimary={oldGate,freshGate,calls:0,raw:null,source:null,freshSource:null},
 factory=await controlledFactory(`const a=globalThis.__backgroundPrimary,ordinal=++a.calls,source=core.cloneModel(args[0]),result=await core.trainAsync(...args);
  if(ordinal===1){a.raw=structuredClone(result);a.source=source;await a.oldGate.promise;}
  else{a.freshSource=source;await a.freshGate.promise;}return result;`,undefined,null,'',shim),
 pool=causalWorkers({capturePackets:true}),primarySaves=[],
 h=await ready({factory,files:await primaryMaintenanceSeed({protectedDecoder:false,smallDecoder:false}),causalWorkerFactory:pool.factory,
  onStored:file=>{if(audit.source&&C.describe(file.model).steps>C.describe(audit.source).steps)primarySaves.push(C.cloneModel(file.model));}});
let execution=null;
try{
 execution=h.wb.api.start({steps:8});execution.catch(()=>{});
 await until(()=>audit.raw,35);assert.equal(audit.raw.status,'PASS');assert.ok(audit.raw.after.loss+.0005<audit.raw.before.loss);
 await until(()=>h.wb.api.model().language.steps>audit.source.language.steps,25);
 const advanced=h.wb.api.model();assert.equal(C.describe(advanced).steps,C.describe(audit.source).steps);
 assert.notDeepEqual(exactDecoderState(advanced),exactDecoderState(audit.source));
 oldGate.resolve();await until(()=>audit.freshSource,25);
 const current=h.wb.api.model();assert.equal(h.wb.status().service.primary.acceptedPasses,0);
 assert.equal(primarySaves.length,0,'a stale shared primary result must never request a checkpoint');
 assert.equal(C.describe(current).steps,C.describe(audit.source).steps);
 assert.ok(audit.freshSource.language.steps>audit.source.language.steps,'the replacement trial captures a newer acknowledged source');
 await assert.rejects(C.applyPrimaryUpdateAsync(audit.source,audit.raw.model,current),/GEOMETRIC_PRIMARY_UPDATE_STALE/);
 assert.deepEqual(current,h.files.get('geometric-checkpoint').model);
 h.wb.api.pause();freshGate.resolve();assert.equal((await execution).status,'PASS');execution=null;
 assert.equal(h.wb.status().service.primary.acceptedPasses,0);assert.equal(primarySaves.length,0);
 assert.deepEqual(h.wb.api.model(),current);assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{oldGate.resolve();freshGate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});
 delete globalThis.__backgroundPrimary;await workersClosed();}
""",timeout=120)

    def test_ready_background_primary_is_discarded_before_pause_query_or_material_drain(self):
        self.run_js(r"""
const seed=await primaryMaintenanceSeed();
for(const command of ['pause','query','material']){
 const gate=deferred(),audit=globalThis.__backgroundPrimary={gate,raw:null},
  factory=await controlledFactory(`const result=await core.trainAsync(...args),audit=globalThis.__backgroundPrimary;
   audit.raw=structuredClone(result);await audit.gate.promise;return result;`);
 let holdCausal=false;
 const pool=causalWorkers({holdResults:()=>holdCausal}),h=await ready({factory,files:structuredClone(seed),causalWorkerFactory:pool.factory}),
  source=h.wb.api.model(),initialWrites=writes(h).length;
 let execution=null;
 try{
  execution=h.wb.api.start({steps:8});execution.catch(()=>{});
  await until(()=>audit.raw&&h.wb.status().service.passes>=10,35);
  holdCausal=true;await until(()=>pool.held.length>0,20);
  gate.resolve();await turn();await turn();
  assert.equal(writes(h).length,initialWrites);assert.equal(h.wb.status().service.primary.acceptedPasses,0);
  holdCausal=false;
  if(command==='pause')h.wb.api.pause();
  else if(command==='query'){
   assert.equal((await h.wb.api.predict('hej')).status,'QUEUED');
   await until(()=>h.operations.some(op=>op.kind==='geometric-language-generate'),25);h.wb.api.pause();
  }else{
   h.options.onStored=file=>{if(file.learningState.materials.length)h.wb.api.pause();};
   assert.equal((await h.wb.api.addMaterial('egen kunskap om logik')).status,'QUEUED');
  }
  assert.equal((await execution).status,'PASS');execution=null;
  assert.equal(h.wb.status().service.primary.acceptedPasses,0);assert.equal(C.describe(h.wb.api.model()).steps,C.describe(source).steps);
  assert.deepEqual(exactDecoderState(h.wb.api.model()),exactDecoderState(source));
  assert.equal(h.wb.status().omni.saveUncertain,false);assert.equal(h.wb.status().machine.live,false);
  if(command==='material'){
   assert.equal(h.wb.api.session().materials.length,1);assert.equal(writes(h).length,initialWrites+1);
   assert.deepEqual(h.files.get('geometric-checkpoint').learningState,h.wb.api.session());
  }else assert.equal(writes(h).length,initialWrites);
  for(const {worker,packet} of pool.held)worker.lastListener?.({data:packet});
  await turn();assert.equal(C.describe(h.wb.api.model()).steps,C.describe(source).steps);
 }finally{gate.resolve();holdCausal=false;h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});
  delete globalThis.__backgroundPrimary;await workersClosed();}
}
""",timeout=120)

    def test_cancelled_primary_preparation_cannot_restore_old_cadence_on_immediate_restart(self):
        self.run_js(r"""
const gate=deferred(),audit=globalThis.__backgroundPrimary={gate,calls:0,entered:false},
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function prepareDatasetAsync(...args){const result=await actual.prepareDatasetAsync(...args),audit=globalThis.__backgroundPrimary;'
 +'if(++audit.calls===1){audit.entered=true;await audit.gate.promise;}return result;}',
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',shim),
 primary=computeWorkers({resident:true}),pool=causalWorkers(),h=await ready({factory,files:await primaryMaintenanceSeed(),
  computeWorkerFactory:primary.factory,causalWorkerFactory:pool.factory}),source=h.wb.api.model();
let execution=null;
try{
 execution=h.wb.api.start({steps:8});execution.catch(()=>{});await until(()=>audit.entered,30);
 h.wb.cancel('TEST_RESTART');
 await assert.rejects(h.wb.api.start({maxPasses:1,steps:8}),/GEOMETRIC_BUSY/,
  'an immediate restart cannot bypass the old controller cleanup');
 gate.resolve();assert.equal((await execution).status,'CANCELLED');execution=null;
 assert.deepEqual(h.wb.api.model(),source);assert.equal(primary.packets.length,0);
 assert.equal((await h.wb.api.start({maxPasses:1,steps:8})).status,'PASS');
 assert.equal(primary.packets.length,0,'old-generation cleanup cannot restore its consumed cadence in the new START');
 const next=await h.wb.api.start({maxPasses:7,steps:8});assert.equal(next.status,'PASS');
 assert.equal(primary.packets.length,1);assert.equal(primary.results[0].updates,8);
 assert.ok(primary.workers.every(worker=>worker.terminated&&worker.owner===null));
 assert.equal(next.omni.saveUncertain,false);assert.equal(next.service.causalActiveWorkers,0);
}finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});
 delete globalThis.__backgroundPrimary;await workersClosed();}
""",timeout=90)

    def test_background_primary_retains_real_matched_growth_after_four_genuine_improvements(self):
        self.run_js(r"""
const primary=computeWorkers({resident:true}),pool=causalWorkers(),h=await ready({files:await primaryMaintenanceSeed(),
 computeWorkerFactory:primary.factory,causalWorkerFactory:pool.factory}),source=h.wb.api.model(),initialWrites=writes(h).length;
try{
 const state=await h.wb.api.start({maxPasses:41,steps:8}),p=state.service.primary,
  growth=primary.results.find(result=>result.matched===true);
 assert.deepEqual(primary.packets.map(packet=>packet.kind),['train','train','train','train','grow']);
 assert.ok(primary.packets.every(packet=>packet.options.steps===8&&packet.dataset.train.count===64&&packet.dataset.validation.count===64));
 assert.ok(primary.results.slice(0,4).every(result=>result.status==='PASS'&&result.metricsComplete&&result.updates===8
  &&result.evaluationTransitions===384&&result.after.loss+.0005<result.before.loss));
 assert.ok(growth&&growth.status==='PASS'&&growth.accepted&&growth.matched&&growth.metricsComplete);
 assert.equal(growth.updates,16);assert.equal(growth.evaluationTransitions,768,'both matched branches retain all64 before/after controls');
 assert.ok(growth.candidateLoss<growth.controlLoss);assert.equal(growth.model.hidden,source.hidden+1);
 assert.equal(p.passes,5);assert.equal(p.acceptedPasses,5);assert.equal(p.attemptedUpdates,48);
 assert.deepEqual(state.learningTotals,{primary:5,causal:0,game:0,total:5});
 assert.equal(p.growthAttempts,1);assert.equal(p.growths,1);assert.equal(p.lastGrowthReceipt.acceptedReason,'GROWTH_RETAINED');
 assert.equal(p.lastGrowthReceipt.widthRetained,source.hidden+1);assert.equal(p.hidden,source.hidden+1);
 assert.equal(p.steps,C.describe(source).steps+40);assert.ok(p.retention.accepted);
 assert.deepEqual(h.wb.api.model(),growth.model);assert.deepEqual(h.wb.api.model(),h.files.get('geometric-checkpoint').model);
 assert.deepEqual(exactDecoderState(h.wb.api.model()),exactDecoderState(source));
 assert.equal(writes(h).length,initialWrites+5);assert.equal(state.omni.saveUncertain,false);
 assert.ok(primary.workers.every(worker=>worker.terminated&&worker.owner===null));
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""",timeout=120)

    def test_stale_shared_primary_discards_resident_artifact_and_reseeds_from_the_current_head(self):
        self.run_js(r"""
const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
 {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
 {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)
 +',discoveryValidation:[],discoveryRetentionValidation:[],curriculumCoverage:{...data.curriculumCoverage,supported:false,trainExamples:0,validationExamples:0,skipReason:"LIFECYCLE_TRAIN_FIXTURE"}};}',
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',shim),
 audit={source:null,raw:null,release:null,reseed:null,decisions:[],primarySaves:[]};let h,held=false;
const pool=causalWorkers({capturePackets:true}),primary=computeWorkers({resident:true,onRequest:(packet,n)=>{
 if(n===1)audit.source=C.cloneModel(packet.model);
 if(n===2){audit.reseed={packet:structuredClone(packet),current:h.wb.api.model()};setTimeout(()=>h.wb.api.pause(),0);}
}}),computeFactory=()=>{
 const worker=primary.factory(),post=worker.postMessage.bind(worker);let listener=null;
 worker.postMessage=packet=>{if(packet.kind==='decision')audit.decisions.push(structuredClone(packet));post(packet);};
 Object.defineProperty(worker,'onmessage',{configurable:true,set(fn){listener=fn;},get(){return envelope=>{
  if(envelope.data.kind==='result'&&!held){held=true;audit.raw=structuredClone(envelope.data.result);
   const destination=listener;audit.release=()=>destination?.(envelope);return;}
  listener?.(envelope);
 };}});return worker;
};
h=await ready({factory,files:await primaryMaintenanceSeed({protectedDecoder:false,smallDecoder:false}),
 causalWorkerFactory:pool.factory,computeWorkerFactory:computeFactory,onStored:file=>{
  if(audit.source&&C.describe(file.model).steps>C.describe(audit.source).steps)audit.primarySaves.push(C.cloneModel(file.model));
 }});
let execution=null;
try{
 execution=h.wb.api.start({steps:8});execution.catch(()=>{});
 await until(()=>audit.raw&&h.operations.filter(op=>/^geometric-knowledge/.test(op.kind)).length>=16,40);
 assert.equal(primary.packets.length,1);assert.equal(audit.raw.status,'PASS');assert.equal(audit.raw.metricsComplete,true);
 assert.equal(audit.raw.updates,8);assert.equal(audit.raw.evaluationTransitions,384);assert.ok(audit.raw.after.loss+.0005<audit.raw.before.loss);
 assert.ok(h.wb.api.model().language.steps>audit.source.language.steps);
 assert.equal(audit.decisions.length,0);assert.equal(h.wb.status().service.primary.acceptedPasses,0);
 audit.release();await until(()=>audit.reseed,25);
 assert.equal((await execution).status,'PASS');execution=null;
 assert.equal(audit.primarySaves.length,0,'the stale result cannot be composed or saved');
 assert.equal(audit.decisions.length,1);assert.equal(audit.decisions[0].accepted,false,'the old resident artifact must be explicitly discarded');
 assert.equal(primary.workers.length,1,'fresh source admission reuses the settled worker');
 assert.equal(audit.reseed.packet.residentSeed,true);assert.equal(audit.reseed.packet.kind,'train');
 assert.deepEqual(audit.reseed.packet.model,audit.reseed.current);
 assert.ok(audit.reseed.current.language.steps>audit.source.language.steps);
 assert.equal(C.describe(audit.reseed.current).steps,C.describe(audit.source).steps);
 assert.deepEqual(h.wb.api.model(),audit.reseed.current);assert.deepEqual(h.files.get('geometric-checkpoint').model,audit.reseed.current);
 assert.equal(h.wb.status().service.primary.acceptedPasses,0);assert.equal(h.wb.status().omni.saveUncertain,false);
 assert.ok(primary.workers.every(worker=>worker.terminated&&worker.owner===null));assert.equal(h.wb.status().service.causalActiveWorkers,0);
}finally{audit.release?.();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});await workersClosed();}
""",timeout=120)

    def test_primary_worker_stays_warm_reuses_acknowledged_sources_and_preserves_next_causal_prefetch(self):
        self.run_js(r"""
const seed=await primaryMaintenanceSeed(),original=structuredClone(seed),causal=causalWorkers({capturePackets:true}),entries=[],savedHeads=[];let h;
const primary=computeWorkers({resident:true,onRequest:packet=>{
 const state=h.wb.status(),head=h.wb.api.model();
 assert.equal(state.service.kind,'knowledge');assert.equal(state.machine.live,true);
 assert.ok(state.service.passes>=(entries.length?16:8));assert.equal(packet.kind,'train');
 assert.equal(packet.options.steps,8);assert.equal(packet.dataset.train.count,64);assert.equal(packet.dataset.validation.count,64);
 if(entries.length){assert.equal(primary.workers.length,1);assert.equal(packet.residentSeed,true);
  assert.equal(Object.hasOwn(packet,'model'),true);assert.deepEqual(packet.model,head,
   'shared guard metadata is admitted as the exact newly ACKed source in the warm worker');}
 else{assert.equal(packet.residentSeed,true);assert.deepEqual(packet.model,head);}
 entries.push({head,packet:structuredClone(packet)});
}});
h=await ready({files:structuredClone(seed),causalWorkerFactory:causal.factory,causalResident:true,causalWorkerLimit:9,
 computeWorkerFactory:primary.factory,onStored:file=>savedHeads.push(C.cloneModel(file.model))});
try{
 const decoder=exactDecoderState(h.wb.api.model()),result=await h.wb.api.start({maxPasses:17,steps:8}),s=result.service;
 assert.equal(result.status,'PASS');assert.equal(s.passes,17);assert.equal(s.primary.passes,2);
 assert.equal(primary.workers.length,1,'ordinary maintenance must not reboot its worker every eight AI trials');
 assert.equal(primary.packets.length,2);assert.equal(primary.results.length,2);assert.equal(s.primary.attemptedUpdates,16);
 assert.equal(s.primary.growthAttempts,0);assert.equal(s.primary.growths,0);
 assert.ok(savedHeads.length>0,'the fixture exercises an actual acknowledged primary change');
 assert.equal(s.primary.acceptedPasses,savedHeads.length);assert.equal(writes(h).length,savedHeads.length);
 for(const head of savedHeads){const actual=primary.results.find(value=>plain(value.model)===plain(head));
  assert.ok(actual,'every stored head comes from a real complete primary result');assert.ok(actual.after.loss+.0005<actual.before.loss);}
 const packets=causal.workers.flatMap(worker=>worker.packets),freshAfterPrimary=packets.filter(packet=>packet.residentSeed===true
  &&packet.model&&C.describe(packet.model).steps>C.describe(entries[0].head).steps);
 assert.ok(freshAfterPrimary.length>0,'a changed whole source is freshly seeded in the warm causal runtime');
 const training=packets.filter(packet=>['causal-train','causal-apply'].includes(packet.kind));
 const boundSource=packet=>{
  if(packet.model)return packet.model;
  const worker=causal.workers.find(worker=>worker.packets.includes(packet)),ref=packet.resident,
   seed=worker.packets.find(value=>value.residentSeed===true&&value.resident?.generation===ref?.generation
    &&value.resident?.sourceId===ref?.sourceId&&value.resident?.revision===ref?.revision);
  assert.ok(seed?.model,'every resident continuation binds an actual exact-source seed');return seed.model;
 };
 assert.ok(training.some(packet=>savedHeads.some(head=>plain(boundSource(packet))===plain(head))),
  'training uses the exact changed acknowledged head, including when its fresh baseline seeded the lane first');
 for(const packet of freshAfterPrimary){
  if(savedHeads.some(head=>plain(head)===plain(packet.model)))assert.deepEqual(exactDecoderState(packet.model),decoder);
  else{assert.equal(packet.kind,'causal-score','only independent candidate confirmations may seed a nonretained head');
   assert.ok(causal.workers.some(worker=>worker.results.some(value=>value.result?.model&&plain(value.result.model)===plain(packet.model))),
    'candidate confirmation must bind an actual returned private causal result');}
 }
 assert.equal(s.datasetPrefetchHits,15,'only initial fill and the narrow-to-balanced transition miss; maintenance preserves passes9 and17');
 assert.equal(s.lastLanguageTimings.prefetchedDataset,true);assert.equal(s.acceptedPasses,0);
 const trainedHeads=new Set(training.map(packet=>plain(boundSource(packet))));
 assert.equal(s.sourceScoreComputations,trainedHeads.size,'every actual trained source head gets its own fresh language baseline');
 assert.equal(s.sourceScoreReuses,s.passes-trainedHeads.size,'only unchanged admitted heads reuse their fixed-panel baselines');
 assert.deepEqual(exactDecoderState(h.wb.api.model()),decoder);assert.deepEqual(seed,original);
 assert.ok(primary.workers.every(worker=>worker.terminated&&worker.owner===null),'final START cleanup closes the retained primary owner');
 assert.equal(s.workerInputArrayBytes,0);assert.equal(s.causalActiveWorkers,0);assert.equal(result.machine.live,false);
 assert.deepEqual(h.continuous,[true,false]);assert.equal(result.omni.saveUncertain,false);
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""",timeout=90)

    def test_expired_genuine_primary_result_cannot_leave_an_unsettled_warm_owner_or_replay_on_restart(self):
        self.run_js(r"""
const seed=await primaryMaintenanceSeed(),primary=computeWorkers({resident:true}),causal=causalWorkers(),actualNow=performance.now.bind(performance);
let offset=0,expire=true,late=null,lateListener=null;
performance.now=()=>actualNow()+offset;
const factory=()=>{const worker=primary.factory();let listener=null;
 Object.defineProperty(worker,'onmessage',{configurable:true,set(fn){listener=fn;},get(){return envelope=>{
  if(expire&&envelope.data.kind==='result'){
   expire=false;late=structuredClone(envelope);lateListener=listener;
   assert.equal(envelope.data.result.status,'PASS');assert.equal(envelope.data.result.updates,8);
   // Only the controller clock expires, after genuine numerical work. This
   // is a deadline/ownership fixture, never a throughput or learning result.
   offset=200000;
  }
  listener?.(envelope);
 };}});return worker;};
const h=await ready({files:seed,causalWorkerFactory:causal.factory,computeWorkerFactory:factory}),source=h.wb.api.model(),initialWrites=writes(h).length;
try{
 await assert.rejects(h.wb.api.start({maxPasses:8,steps:8}),/GEOMETRIC_COMPUTE_WORKER_TIMEOUT|GEOMETRIC_CANCELLED/);
 offset=0;assert.ok(late);assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
 assert.ok(primary.workers.every(worker=>worker.terminated&&worker.owner===null));
 assert.equal(h.wb.status().service.workerInputArrayBytes,0);assert.equal(h.wb.status().machine.live,false);
 lateListener?.(late);await turn();assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
 assert.equal((await h.wb.api.start({maxPasses:1,steps:8})).status,'PASS');
 assert.equal(primary.workers.length,2,'a later START uses a fresh healthy owner after the expired attempt');
 assert.ok(primary.workers.every(worker=>worker.terminated&&worker.owner===null));
 assert.equal(h.wb.status().service.workerInputArrayBytes,0);assert.equal(h.wb.status().omni.saveUncertain,false);
}finally{offset=0;performance.now=actualNow;h.wb.cancel('TEST_DONE');await workersClosed();}
""",timeout=90)

    def test_primary_maintenance_runs_after_eight_causal_passes_and_waits_for_exact_composite_ack(self):
        self.run_js(r"""
const seed=await primaryMaintenanceSeed(),frozen=structuredClone(seed);
for(const badAck of [false,true]){
 const causal=causalWorkers({capturePackets:true}),gate=deferred();let h,stored=false,dispatch=null;
 const primary=computeWorkers({onRequest:packet=>{
  const state=h.wb.status();assert.equal(state.machine.live,true);assert.equal(state.service.kind,'knowledge');
  assert.ok(state.service.passes>=8);assert.equal(packet.kind,'train');
  dispatch={state,packet:structuredClone(packet),causalRequests:causal.events.filter(event=>event.direction==='out'&&event.kind.startsWith('causal-')).length};
 }});
 h=await ready({files:structuredClone(seed),causalWorkerFactory:causal.factory,computeWorkerFactory:primary.factory,
  writeGate:gate.promise,badAck,onStored:()=>stored=true});
 const source=h.wb.api.model(),initialWrites=writes(h).length,decoder=exactDecoderState(source),initialSteps=C.describe(source).steps;
 let execution=null,settled=false;
 try{
  execution=h.wb.api.start({maxPasses:badAck?8:0,steps:8});execution.then(()=>settled=true,()=>settled=true);
  await until(()=>stored||settled,35);assert.ok(stored,'the real eight-update primary trial must earn a save');
  assert.ok(dispatch);assert.equal(primary.packets.length,1);assert.equal(primary.results.length,1);
  const result=primary.results[0],pending=h.wb.status();
  assert.equal(result.status,'PASS');assert.equal(result.metricsComplete,true);assert.equal(result.updates,8);
  assert.ok(result.after.loss+.0005<result.before.loss,'primary acceptance uses actual independent validation');
  assert.deepEqual(dispatch.packet.model,source);assert.deepEqual(h.wb.api.model(),source,'a pending primary ACK has no head authority');
  assert.deepEqual(exactDecoderState(result.model),decoder,'primary learning cannot change decoder fields or any decoded coefficient');
  assert.equal(C.assertSharedPrimaryLearningDelta(source,result.model,{growthWidth:result.model.hidden}),true);
  assert.deepEqual(result.model.files,source.files);assert.equal(pending.machine.live,true);
  assert.equal(pending.service.primary.acceptedPasses,0);assert.equal(pending.service.primary.growths,0);
  assert.equal(pending.learningTotals.total,0,'a pending primary ACK cannot count as a retained shared win');
  assert.deepEqual(h.continuous,[true],'primary maintenance keeps the same running service lifetime');
  assert.deepEqual(h.files.get('geometric-checkpoint').model,result.model,'the pending file is the complete combined candidate');
  gate.resolve();
  if(badAck){
   await assert.rejects(execution,/GEOMETRIC_SAVE_UNVERIFIED/);execution=null;
   assert.deepEqual(h.wb.api.model(),source);assert.equal(h.wb.status().omni.saveUncertain,true);
   assert.equal(h.wb.status().service.primary.acceptedPasses,0);
   assert.equal(h.wb.status().learningTotals.total,0);
  }else{
   await until(()=>causal.workers.some(worker=>worker.packets.some(packet=>
    ['causal-train','causal-apply'].includes(packet.kind)&&plain(packet.model)===plain(result.model))),25);
   h.wb.api.pause();
   assert.equal((await execution).status,'PASS');execution=null;
   const state=h.wb.status(),kept=h.wb.api.model(),p=state.service.primary;
   assert.ok(state.service.passes>=9);assert.equal(state.service.kind,'knowledge');
   assert.equal(p.passes,1);assert.equal(p.acceptedPasses,1);assert.equal(p.attemptedUpdates,result.updates);
   assert.equal(p.hidden,kept.hidden);assert.equal(p.steps,initialSteps+result.updates);
   assert.equal(p.growthAttempts,0);assert.equal(p.growths,0);assert.ok(p.retention.accepted);
   assert.equal(p.validationLoss,result.after.loss);assert.equal(p.initialValidationLoss,result.before.loss);
   assert.equal(state.service.acceptedPasses,0,'primary acceptance is not relabelled as a decoder improvement');
   assert.deepEqual(state.learningTotals,{primary:1,causal:0,game:0,total:1});
   assert.deepEqual(kept,result.model);assert.deepEqual(kept,h.files.get('geometric-checkpoint').model);
   assert.deepEqual(exactDecoderState(kept),decoder);assert.equal(writes(h).length,initialWrites+1);
   const afterPrimary=causal.events.filter(event=>event.direction==='out'&&event.kind.startsWith('causal-')).slice(dispatch.causalRequests);
   assert.ok(afterPrimary.length,'causal work resumes after the primary ACK in the same machine');
   // Candidate-confirmation scores correctly observe their private trial.
   // Numerical proposals and the first fresh baseline use the retained head.
   assert.ok(afterPrimary.some(event=>['causal-train','causal-apply'].includes(event.kind)));
   assert.ok(causal.workers.some(worker=>worker.packets.some(packet=>['causal-train','causal-apply'].includes(packet.kind)
    &&plain(packet.model)===plain(kept))),'the next causal jobs use the exact ACKed composite head');
   const copy=state.service.primary;copy.passes=999;copy.retention.rejected.push('poison');
   assert.equal(h.wb.status().service.primary.passes,1);assert.deepEqual(h.wb.status().service.primary.retention.rejected,[]);
   assert.deepEqual(h.continuous,[true,false]);assert.equal(state.machine.live,false);
  }
 }finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});await workersClosed();}
}
assert.deepEqual(seed,frozen,'controller regression never changes its owned source fixture');
""",timeout=90)

    def test_winning_primary_shared_guard_leaves_causal_trials_running_until_its_ack(self):
        self.run_js(r"""
// This zero-E/B lifecycle fixture still executes eight real primary SGD
// updates and every real language panel. It isolates scheduling; it makes no
// claim that this deliberately inactive adapter proves shared learning.
const gate=deferred(),ack=deferred(),audit=globalThis.__heldSharedGuard={gate,entered:false,finished:false,scores:[]},
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
  export async function scoreCausalKnowledgeAsync(...args){
   const audit=globalThis.__heldSharedGuard;
   if(!audit.entered){audit.entered=true;audit.atEntry=audit.completed();await audit.gate.promise;}
   try{const result=await core.scoreCausalKnowledgeAsync(...args);
    audit.scores.push({examples:args[1].length,primarySteps:core.describe(args[0]).steps,status:result.status,loss:result.loss});return result;}
   finally{audit.finished=true;}
  }`),pool=causalWorkers({capturePackets:true}),primary=computeWorkers({resident:true});let stored=false;
const h=await ready({factory,files:await primaryMaintenanceSeed(),causalWorkerLimit:3,causalWorkerFactory:pool.factory,
 computeWorkerFactory:primary.factory,writeGate:ack.promise,onStored:()=>stored=true}),
 source=h.wb.api.model(),initialWrites=writes(h).length;
audit.completed=()=>h.operations.filter(event=>/^geometric-knowledge-/.test(event.kind)).length;
const push=h.operations.push.bind(h.operations);
h.operations.push=function(event){const result=push(event);
 if(event.kind==='geometric-train')h.wb.api.pause();return result;};
let execution=null;
try{
 execution=h.wb.api.start({steps:8});execution.catch(()=>{});
 await until(()=>audit.entered,25);
 assert.equal(primary.results.length,1);const actual=primary.results[0];
 assert.equal(actual.status,'PASS');assert.equal(actual.metricsComplete,true);assert.equal(actual.updates,8);
 assert.ok(actual.after.loss+.0005<actual.before.loss,'the held guard protects a genuine independently scored primary gain');
 assert.equal(C.assertSharedPrimaryLearningDelta(source,actual.model,{growthWidth:actual.model.hidden}),true);
 await until(()=>audit.completed()>=audit.atEntry+3,15);
 assert.ok(audit.completed()-audit.atEntry>=3,'several complete causal trials must finish while the real guard is held');
 assert.equal(audit.scores.length,0,'only the first real score delivery is held; no scores are invented');
 assert.equal(audit.finished,false);assert.equal(primary.packets.length,1,'one cadence consumes exactly one primary numerical attempt');
 assert.equal(writes(h).length,initialWrites);assert.deepEqual(h.wb.api.model(),source);
 assert.equal(h.wb.status().service.primary.acceptedPasses,0);
 const completions=h.operations.filter(event=>/^geometric-knowledge-/.test(event.kind));
 assert.ok(completions.length>=11);assert.ok(completions.every(event=>event.units>=1));
 assert.ok(pool.workers.some(worker=>worker.requests.includes('causal-grow-train')),'real private causal growth also runs during this cadence');
 gate.resolve();await until(()=>stored,15);
 assert.deepEqual(audit.scores.map(row=>row.examples),[24,24,12,12,6,6]);
 assert.ok(audit.scores.every(row=>row.status==='PASS'&&Number.isFinite(row.loss)));
 assert.deepEqual(audit.scores.map(row=>row.primarySteps),[0,8,0,8,0,8]);
 assert.deepEqual(h.wb.api.model(),source,'a fully qualified primary still has no authority before checkpoint ACK');
 assert.equal(h.wb.status().service.primary.acceptedPasses,0);assert.equal(writes(h).length,initialWrites+1);
 ack.resolve();const state=await execution;execution=null;
 assert.equal(state.status,'PASS');assert.ok(state.service.passes>=11);assert.equal(state.service.primary.acceptedPasses,1);
 assert.equal(state.service.primary.attemptedUpdates,8);assert.equal(primary.packets.length,1);
 assert.equal(state.service.primary.sharedLanguageGuard.accepted,true);
 assert.deepEqual(h.wb.api.model(),actual.model);assert.deepEqual(h.wb.api.model(),h.files.get('geometric-checkpoint').model);
 assert.equal(state.omni.saveUncertain,false);assert.equal(state.machine.live,false);
}finally{gate.resolve();ack.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});
 delete globalThis.__heldSharedGuard;await workersClosed();}
""",timeout=90)

    def test_pause_and_cancel_discard_a_winning_primary_while_its_shared_guard_is_held(self):
        self.run_js(r"""
const seed=await primaryMaintenanceSeed();
for(const command of ['pause','cancel']){
 const gate=deferred(),audit=globalThis.__heldSharedGuard={gate,entered:false,attempted:0,returned:0},
  factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
   export async function scoreCausalKnowledgeAsync(...args){
    const audit=globalThis.__heldSharedGuard;
    if(!audit.entered){audit.entered=true;audit.atEntry=audit.completed();await audit.gate.promise;}
    audit.attempted++;const result=await core.scoreCausalKnowledgeAsync(...args);audit.returned++;return result;
   }`),pool=causalWorkers(),primary=computeWorkers({resident:true}),
  h=await ready({factory,files:structuredClone(seed),causalWorkerLimit:3,causalWorkerFactory:pool.factory,computeWorkerFactory:primary.factory}),
  source=h.wb.api.model(),initialWrites=writes(h).length;
 audit.completed=()=>h.operations.filter(event=>/^geometric-knowledge-/.test(event.kind)).length;
 let execution=null;
 try{
  execution=h.wb.api.start({steps:8});execution.catch(()=>{});await until(()=>audit.entered,25);
  assert.equal(primary.results.length,1);assert.equal(primary.results[0].updates,8);
  assert.ok(primary.results[0].after.loss+.0005<primary.results[0].before.loss);
  await until(()=>audit.completed()>=audit.atEntry+3,15);
  assert.equal(writes(h).length,initialWrites);assert.equal(primary.packets.length,1);
  if(command==='pause')h.wb.api.pause();else h.wb.cancel('TEST_CANCEL_HELD_GUARD');
  gate.resolve();
  const result=await execution;execution=null;assert.equal(result.status,command==='pause'?'PASS':'CANCELLED');
  assert.equal(audit.attempted,1);assert.equal(audit.returned,0,'late genuine scoring observes cancellation instead of producing an admissible guard');
  assert.equal(h.wb.status().service.primary.acceptedPasses,0);assert.equal(writes(h).length,initialWrites);
  assert.deepEqual(h.wb.api.model(),source);assert.deepEqual(h.files.get('geometric-checkpoint').model,source);
  const stopped=plain(h.wb.api.model());await turn();await turn();assert.equal(plain(h.wb.api.model()),stopped);
  assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().omni.saveUncertain,false);
  assert.ok(primary.workers.every(worker=>worker.terminated&&worker.owner===null));
 }finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});
  delete globalThis.__heldSharedGuard;await workersClosed();}
}
""",timeout=120)

    def test_primary_shared_guard_scores_in_the_existing_spare_lane_with_four_real_workers(self):
        self.run_js(r"""
// Pool size four has foreground lanes0/1/2 and one existing spare lease.
// Every worker executes the ordinary production Core; no score is replaced.
const pool=causalWorkers({capturePackets:true}),primary=computeWorkers({resident:true}),
 h=await ready({files:await primaryMaintenanceSeed(),causalWorkerLimit:4,causalWorkerFactory:pool.factory,computeWorkerFactory:primary.factory}),
 source=h.wb.api.model(),initialWrites=writes(h).length;
try{
 const state=await h.wb.api.start({maxPasses:12,steps:8}),spare=pool.workers.find(worker=>worker.lane===3);
 assert.equal(state.status,'PASS');assert.equal(state.service.passes,12);assert.equal(primary.results.length,1);
 const actual=primary.results[0];assert.equal(actual.updates,8);assert.ok(actual.after.loss+.0005<actual.before.loss);
 assert.ok(spare,'maintenance must use the existing fourth lane instead of competing for the foreground three');
 assert.equal(pool.workers.length,4);assert.ok(pool.workers.every(worker=>worker.lane>=0&&worker.lane<4));
 assert.equal(spare.peakRequests,1);assert.deepEqual(spare.requests,new Array(6).fill('causal-score'));
 assert.deepEqual(spare.packets.map(packet=>packet.data.examples.length),[24,24,12,12,6,6]);
 assert.deepEqual(spare.packets.map(packet=>C.describe(packet.model).steps),[0,8,0,8,0,8]);
 for(const packet of spare.packets){const result=causalResult(pool,packet);
  assert.equal(result.status,'PASS');assert.equal(result.examples,packet.data.examples.length);assert.ok(Number.isFinite(result.loss));}
 assert.ok(pool.workers.some(worker=>worker.lane<3&&worker.requests.includes('causal-grow-train')));
 assert.equal(state.service.primary.acceptedPasses,1);assert.equal(state.service.primary.sharedLanguageGuard.accepted,true);
 assert.equal(writes(h).length,initialWrites+1);assert.deepEqual(h.wb.api.model(),actual.model);
 assert.deepEqual(exactDecoderState(h.wb.api.model()),exactDecoderState(source));
 assert.equal(state.omni.saveUncertain,false);assert.equal(state.machine.live,false);
 assert.ok(primary.workers.every(worker=>worker.terminated&&worker.owner===null));
}finally{h.wb.cancel('TEST_DONE');await workersClosed();}
""",timeout=90)

    def test_primary_shared_guard_rejects_same_head_curriculum_drift_and_retries_the_new_stage(self):
        self.run_js(r"""
// Force only the policy-stage transition in this RAM Workbench factory.
// Zero-E/B gives a real primary gain and real unchanged language scores; it
// does not claim mastery of the next procedural stage or fabricate metrics.
const oldGuard=deferred(),freshGuard=deferred(),byteGate=deferred(),scoreGate=deferred(),
 audit=globalThis.__curriculumGuardDrift={oldGuard,freshGuard,byteGate,scoreGate,guardCalls:0,guardScores:[],panels:[],
  oldEntered:false,freshEntered:false,blockByte:false,byteEntered:false,blockForegroundScores:false,foregroundHeld:false,stale:null},
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 omniShim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
  +'export async function causalKnowledgeDatasetAsync(...args){const result=await actual.causalKnowledgeDatasetAsync(...args);'
  +'if(args[1]?.round===0)globalThis.__curriculumGuardDrift.panels.push({stage:args[1].progressiveStage,'
  +'discovery:structuredClone(result.discoveryValidation),retention:structuredClone(result.discoveryRetentionValidation)});return result;}',
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,`
  export async function trainCausalKnowledgeAsync(...args){
   const a=globalThis.__curriculumGuardDrift;
   if(a.blockByte&&args[0].language.ffn===a.ffn){a.byteEntered=true;await a.byteGate.promise;}
   return await core.trainCausalKnowledgeAsync(...args);
  }
  export async function scoreCausalKnowledgeAsync(...args){
   const a=globalThis.__curriculumGuardDrift;
   if(typeof args[2]?.onGeometryPhase==='function'){
    if(a.blockForegroundScores){a.foregroundHeld=true;await a.scoreGate.promise;}
    return await core.scoreCausalKnowledgeAsync(...args);
   }
   const ordinal=a.guardCalls++;
   if(ordinal===0){a.oldEntered=true;await a.oldGuard.promise;}
   if(ordinal===6){a.freshEntered=true;a.freshSource=core.cloneModel(args[0]);await a.freshGuard.promise;}
   const result=await core.scoreCausalKnowledgeAsync(...args);
   a.guardScores.push({examples:args[1].length,status:result.status,loss:result.loss});return result;
  }`,omniShim,'__setCurriculumForTest:stage=>{if(!Number.isInteger(stage)||stage<0||stage>3)throw Error("TEST_STAGE_INVALID");languageSearch.curriculumStage=stage;},'),
 primary=computeWorkers({resident:true}),h=await ready({factory,files:await primaryMaintenanceSeed(),
  computeWorkerFactory:primary.factory,geometryPhase:()=>{}}),source=h.wb.api.model(),initialWrites=writes(h).length;
audit.ffn=source.language.ffn;
const push=h.operations.push.bind(h.operations);
h.operations.push=function(event){const result=push(event);
 if(event.kind==='geometric-train'&&!audit.stale)audit.stale=structuredClone(h.wb.status().service.primary.sharedLanguageGuard);
 return result;};
let execution=null;
try{
 execution=h.wb.api.start({steps:8});execution.catch(()=>{});await until(()=>audit.oldEntered,25);
 assert.equal(primary.results.length,1);assert.equal(primary.results[0].updates,8);
 assert.ok(primary.results[0].after.loss+.0005<primary.results[0].before.loss);
 audit.blockByte=true;await until(()=>audit.byteEntered,15);
 oldGuard.resolve();await until(()=>audit.guardScores.length===6,15);
 assert.deepEqual(audit.guardScores.map(row=>row.examples),[24,24,12,12,6,6]);
 assert.ok(audit.guardScores.every(row=>row.status==='PASS'&&Number.isFinite(row.loss)));
 // The old stage0 byte trial is held before its real numerical call. Freeze
 // the next foreground score so an intentionally unmastered zero-E fixture
 // cannot immediately recheck/reset our explicitly forced policy transition.
 audit.blockForegroundScores=true;h.wb.api.__setCurriculumForTest(1);byteGate.resolve();
 await until(()=>audit.freshEntered,25);
 assert.equal(audit.stale?.accepted,false);assert.equal(audit.stale?.reason,'STALE_CURRICULUM');
 assert.equal(audit.foregroundHeld,true,'the next real stage1 baseline is still private and has not reset the policy');
 assert.deepEqual(audit.panels.map(row=>row.stage),[0,1]);
 const expected=O.causalKnowledgeDataset(h.wb.api.session(),{round:0,context:source.language.context,examplesPerDomain:1,
  progressiveStage:1,validationPerDomain:4,anchorValidation:true});
 assert.deepEqual(audit.panels[1].discovery,expected.discoveryValidation);
 assert.deepEqual(audit.panels[1].retention,expected.discoveryRetentionValidation);assert.equal(audit.panels[1].retention.length,6);
 assert.equal(primary.results.length,2);assert.equal(primary.results[1].status,'PASS');assert.equal(primary.results[1].updates,8);
 assert.ok(primary.results[1].after.loss+.0005<primary.results[1].before.loss,'the replacement guard again protects a real numerical gain');
 assert.deepEqual(audit.freshSource,source,'same-head policy drift requires a fresh attempt even though the retained bytes did not change');
 assert.equal(h.wb.status().service.primary.acceptedPasses,0);assert.equal(writes(h).length,initialWrites);
 assert.deepEqual(h.wb.api.model(),source);assert.deepEqual(h.files.get('geometric-checkpoint').model,source);
 h.wb.api.pause();freshGuard.resolve();scoreGate.resolve();
 assert.equal((await execution).status,'PASS');execution=null;
 assert.equal(writes(h).length,initialWrites);assert.deepEqual(h.wb.api.model(),source);
 assert.equal(h.wb.status().omni.saveUncertain,false);assert.equal(h.wb.status().machine.live,false);
 assert.ok(primary.workers.every(worker=>worker.terminated&&worker.owner===null));
}finally{oldGuard.resolve();freshGuard.resolve();byteGate.resolve();scoreGate.resolve();h.wb.cancel('TEST_DONE');
 if(execution)await execution.catch(()=>{});delete globalThis.__curriculumGuardDrift;await workersClosed();}
""",timeout=90)

    def test_primary_maintenance_rejects_real_unchanged_and_budget_trials_without_adoption(self):
        self.run_js(r"""
const seed=await primaryMaintenanceSeed();
for(const mode of ['unchanged','budget']){
 const audit=globalThis.__primaryMaintenance={calls:[],mode},factory=await controlledFactory(`
  const audit=globalThis.__primaryMaintenance,result=await core.trainAsync(args[0],args[1],
   {...args[2],...(audit.mode==='budget'?{budgetMs:.000001}:{learningRate:1e-12})});
  audit.calls.push({source:structuredClone(args[0]),data:structuredClone(args[1]),result:structuredClone(result)});return result;`),
  h=await ready({factory,files:structuredClone(seed)}),source=h.wb.api.model(),initialWrites=writes(h).length;
 try{
  const state=await h.wb.api.start({maxPasses:8,steps:8}),p=state.service.primary;
  assert.equal(state.status,'PASS');assert.equal(state.service.passes,8);assert.equal(audit.calls.length,1);
  const actual=audit.calls[0];assert.deepEqual(actual.source,source);
  assert.equal(actual.result.status,mode==='budget'?'BUDGET':'PASS');
  if(mode==='unchanged')assert.equal(actual.result.before.loss,actual.result.after.loss,'sub-quantum updates give a genuine no-gain trial');
  else assert.equal(actual.result.metricsComplete,false);
  assert.equal(p.passes,1);assert.equal(p.attemptedUpdates,actual.result.updates);assert.equal(p.acceptedPasses,0);
  assert.equal(p.growths,0);assert.equal(p.hidden,source.hidden);assert.equal(p.steps,C.describe(source).steps);
  assert.equal(actual.data.train.count,64);assert.equal(actual.data.validation.count,64);assert.equal(actual.data.test.count,64);
  assert.deepEqual(new Set(actual.data.train.groups),new Set(O.CAUSAL_KNOWLEDGE_DOMAINS));
  assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
  assert.deepEqual(h.files.get('geometric-checkpoint').model,source);assert.equal(h.wb.status().omni.saveUncertain,false);
  assert.deepEqual(h.continuous,[true,false]);
 }finally{h.wb.cancel('TEST_DONE');delete globalThis.__primaryMaintenance;await workersClosed();}
}
""",timeout=90)

    def test_primary_maintenance_pause_and_live_query_cancel_its_private_trial_and_keep_the_same_machine(self):
        self.run_js(r"""
const seed=await primaryMaintenanceSeed();
for(const command of ['pause','query']){
 const audit=globalThis.__primaryMaintenance={entered:0,records:[],progress:[],issue:null,commandResult:null},
  factory=await controlledFactory(`
   const audit=globalThis.__primaryMaintenance;audit.entered++;
   const options={...args[2],onProgress:event=>{args[2].onProgress?.(event);audit.progress.push({...event});
    if(audit.entered===1&&event.updates===1)audit.issue();}};
   try{const result=await core.trainAsync(args[0],args[1],options);audit.records.push({status:result.status});return result;}
   catch(error){audit.records.push({error:error.message});throw error;}`),
  pool=causalWorkers(),h=await ready({factory,files:structuredClone(seed),causalWorkerFactory:pool.factory}),
  source=h.wb.api.model(),initialWrites=writes(h).length;
 let execution=null;
 try{
  audit.issue=()=>{
   assert.equal(h.wb.status().machine.live,true);assert.equal(h.wb.status().service.kind,'knowledge');
   assert.ok(h.wb.status().service.passes>=8);assert.deepEqual(h.wb.api.model(),source);
   audit.commandResult=command==='pause'?h.wb.api.pause():h.wb.api.predict('hej');
  };
  execution=h.wb.api.start({steps:8});execution.catch(()=>{});
  await until(()=>audit.progress.length>0,35);assert.equal(audit.progress[0].updates,1,
   'cancellation happens after one actual private primary update, not before numerical work');
  if(command==='query'){
   assert.equal((await audit.commandResult).status,'QUEUED');
   await until(()=>h.operations.some(operation=>operation.kind==='geometric-language-generate'),25);
   assert.equal(h.wb.status().machine.live,true);assert.equal(h.wb.status().machine.queryPending,false);
   assert.ok(pool.workers.some(worker=>worker.requests.includes('causal-generate')));
   assert.deepEqual(h.wb.api.model(),source,'a read-only decoder query cannot adopt the cancelled primary trial');
   h.wb.api.pause();
  }
  assert.equal((await execution).status,'PASS');execution=null;
  assert.ok(audit.records.some(record=>record.error==='GEOMETRIC_CANCELLED'));
  assert.equal(h.wb.status().service.primary.acceptedPasses,0);assert.equal(h.wb.status().service.primary.growths,0);
  assert.deepEqual(h.wb.api.model(),source);assert.equal(writes(h).length,initialWrites);
  assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().omni.saveUncertain,false);
 }finally{h.wb.cancel('TEST_DONE');if(execution)await execution.catch(()=>{});
  delete globalThis.__primaryMaintenance;await workersClosed();}
}
""",timeout=90)

    def test_valid_core_model_outside_worker_transport_falls_back_before_boot(self):
        self.run_js(r"""
const files=await seedCausal(),original=files.get('geometric-checkpoint'),
 resized=C.resizeScene(original.model,scene(512)),source=C.attachGuest(resized,Uint8Array.of(0x73,0,0x10,0),{ramBytes:16384,entry:0});
C.validateModel(source);assert.equal(source.machine.ramBytes,16384);
const packed=await packModel(source,{learningState:original.learningState}),seed=new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]);
let boots=0;const inline=await ready({files:structuredClone(seed)}),fallback=await ready({files:structuredClone(seed),causalWorkerLimit:9,
 causalWorkerFactory:()=>{boots++;throw Error('TRANSPORT_SHOULD_PREFLIGHT_FIRST');}});
try{
 assert.equal((await inline.wb.api.start({maxPasses:1,steps:1})).status,'PASS');
 assert.equal((await fallback.wb.api.start({maxPasses:1,steps:1})).status,'PASS');assert.equal(boots,0);
 assert.deepEqual(fallback.wb.api.model(),inline.wb.api.model());assert.equal(fallback.wb.status().service.causalActiveWorkers,0);
 assert.equal(fallback.wb.status().service.pipelineTrainPasses??0,0,'a valid Core machine outside transport bounds never begins a partial fanout');
 assert.equal(fallback.wb.status().omni.saveUncertain,false);
}finally{inline.wb.cancel('TEST_DONE');fallback.wb.cancel('TEST_DONE');await workersClosed();}
""")


if __name__ == '__main__':
    unittest.main()
