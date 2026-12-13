"""Geometry-owned decoder growth, six-area updates and live adoption.

All fixtures are tiny, RAM-only or owned ArtifactBudget temporary data. The
115-step counter fixture exercises scheduling, not a user's actual model.
"""
import unittest

from tests import test_game_engine_cloud_geometric_computer as core_fixture
from tests import test_game_engine_cloud_geometric_workbench as wb_fixture
from tests import test_game_engine_cloud_validation as validation_fixture


PRIMARY97_FIXTURE = r"""
async function primary97Fixture(bound){
 const session=O.initSession(),
  dataset=await O.prepareDatasetAsync(session,{vocab:O.OMNI_VOCAB,context:16,maxExamples:24,trainRound:0}),
  primary=C.resizeContext(C.createModel(installation(576),O.OMNI_VOCAB,{hidden:97,seed:42}),16),
  guest=C.attachGuest(primary,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
  memory=Paged.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
 try{
  for(let page=0;page<14;page++)Paged.write32(memory,C.FILE_MEMORY_START+page*4096,page||0x31534647);
  Paged.write32(memory,C.FILE_MEMORY_START+4,1);
 }finally{Paged.releaseMemory(memory);}
 const closed=C.detachGuest(guest),machine=C.attachProgram(closed,Uint32Array.of(0x00700513,0x00100073),{ramBytes:256}),
  factors=C.attachFactorizedTensor(machine,bound?{rows:128,columns:34,rank:128}:{rows:16384,columns:34,rank:2}),
  mapped=bound?C.enableFactorLearning(factors):factors,
  sentinel=C.writeTensorFactorTile(mapped,'left',{row:mapped.tensor.rows-1,column:mapped.tensor.rank-1,rows:1,columns:1},Int16Array.of(-88)),
  source=(await C.enableCausalLanguageAsync(sentinel,{width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2,seed:42})).model,
  rows=[['language','a','b'],['arithmetic','1+1=','2'],['logic','1&0=','0'],['geometry','x','y'],['science','H','O'],['state','a','b']]
   .map(([group,input,target])=>({group,input,target})),
  config=Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].map(key=>[key,source.language[key]])),
  count=L.layout(config).parameterCount,
  coefficients=model=>C.readTensorFactorTile(model,'left',{row:model.language.offset/model.tensor.rank,column:0,
   rows:Math.ceil(count/model.tensor.rank),columns:model.tensor.rank}).slice(0,count),
  logits=model=>L.forward(config,coefficients(model),Uint16Array.of(L.BOS,...L.encode('a'))),
  initial=plain(source),dataBefore=plain(dataset),processor=C.inspectProcessor(source),
  weights=coefficients(source),beforeLogits=logits(source),beforeScore=await C.scoreCausalKnowledgeAsync(source,rows);
 assert.equal(source.hidden,97);assert.equal(source.files.pages.length,14);
 for(const split of ['train','validation','test'])assert.deepEqual(new Set(dataset[split].groups),new Set(O.CAUSAL_KNOWLEDGE_DOMAINS));
 async function preserved(model){
  assert.deepEqual(model.language,source.language);assert.deepEqual(model.files,source.files);
  assert.deepEqual(model.machine,source.machine);assert.deepEqual(C.inspectProcessor(model),processor);
  assert.equal(model.scene.time,source.scene.time);assert.equal(model.scene.schema,source.scene.schema);
  for(const key of Object.keys(source.scene.geometry))if(key!=='localPositions')assert.deepEqual(model.scene.geometry[key],source.scene.geometry[key],key);
  if(bound)assert.equal(C.assertTensorLearningDelta(source,model,{growthWidth:model.hidden}),true);
  else assert.deepEqual(model.tensor,source.tensor);
  assert.deepEqual(coefficients(model),weights);assert.deepEqual(logits(model),beforeLogits);
  const score=await C.scoreCausalKnowledgeAsync(model,rows);
  for(const key of ['status','loss','accuracy','examples','groups','scope'])assert.deepEqual(score[key],beforeScore[key],key);
  assert.deepEqual(C.inspect(model).input,C.inspect(source).input);
  assert.equal(plain(source),initial);assert.equal(plain(dataset),dataBefore);
 }
 return {source,dataset,preserved};
}
async function provePrimary97TrainingAndGrowth(bound){
 const {source,dataset,preserved}=await primary97Fixture(bound),
  common={learningRate:.1,sampleRound:1,preserveWindow:true,validationExecution:'sequential'},
  trained=await C.trainAsync(source,dataset,{...common,steps:8});
 assert.equal(trained.status,'PASS');assert.equal(trained.metricsComplete,true);assert.equal(trained.updates,8);
 assert.equal(trained.model.hidden,97);assert.equal(C.describe(trained.model).steps,8);
 assert.ok(trained.after.loss<trained.before.loss);assert.equal(C.retentionCheck(trained.before,trained.after).accepted,true);
 await preserved(trained.model);
 const grown=await C.growCandidateAsync(source,dataset,{...common,steps:4,add:1});
 assert.equal(grown.status,'PASS');assert.equal(grown.metricsComplete,true);assert.equal(grown.matched,true);assert.equal(grown.accepted,true);
 assert.equal(grown.model.hidden,98);assert.equal(grown.updates,8);assert.equal(C.describe(grown.model).steps,4);
 assert.ok(grown.candidateLoss+1e-8<grown.controlLoss);assert.ok(grown.after.loss<grown.before.loss);
 assert.equal(grown.candidateRetention.accepted,true);assert.equal(grown.matchedRetention.accepted,true);
 assert.ok(C.inspect(grown.model).outputW.some((value,index)=>index%98===97&&value!==0),'new primary unit has learned nonzero output weights');
 assert.ok(C.describe(grown.model).parameterCount>C.describe(source).parameterCount);
 await preserved(grown.model);
 console.log(JSON.stringify({scope:'Synthetic actual Core primary97, authored six-domain24 TRAIN/24 validation, unchanged compact causal decoder/files/CPU',
  tensorBinding:bound,hiddenBefore:97,hiddenAfter:grown.model.hidden,primaryTrainSteps:8,
  beforeLoss:trained.before.loss,trainedLoss:trained.after.loss,matchedGrowthSteps:4,controlLoss:grown.controlLoss,candidateLoss:grown.candidateLoss}));
}
"""


def frozen_primary_growth_probe(source_file):
    """Eight predeclared matched primary trials on one owned source snapshot.

    No Workbench run, native service, checkpoint adoption or source write is
    performed. Causal scores are preservation checks, never primary TRAIN.
    """
    import json
    import os
    from pathlib import Path
    import subprocess
    import tempfile
    from backend.test_artifact_budget import ArtifactBudget

    source_path = Path(source_file).resolve(strict=True)
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        source_bytes = source_path.read_bytes()
        snapshot = scratch.path / 'frozen.ggmodel'
        snapshot.write_bytes(source_bytes)
        env = dict(os.environ, GG_PRIMARY_PROBE=str(snapshot),
                   TEMP=str(scratch.path), TMP=str(scratch.path))
        program = wb_fixture.HARNESS + r"""
import * as L from './qml/components/engine/RelationCloudCausalLanguage.js';
import * as Paged from './qml/components/engine/RelationCloudPagedGeometry.js';
const entry=await unpackModel(new Uint8Array(await readFile(process.env.GG_PRIMARY_PROBE))),source=C.cloneModel(entry.model),
 initial=plain(source),description=C.describe(source),session={...entry.learningState,
  materials:entry.learningState.materials.filter(material=>O.requiredSymbols({...entry.learningState,materials:[material]},
   {vocab:source.vocab,context:source.context}).length===0)},
 data=await O.prepareDatasetAsync(session,{vocab:source.vocab,context:source.context,maxExamples:64,trainRound:0}),
 dataBefore=plain(data),samples=O.causalKnowledgeDataset(session,{context:source.language.context}),
 config=Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].filter(key=>Object.hasOwn(source.language,key))
  .map(key=>[key,source.language[key]])),count=L.layout(config).parameterCount,
 coefficients=model=>{
  const pose=Geo.observeGeometry(model.scene.geometry,model.scene.time).pose,
   memory=Paged.prepareMemory(model.tensor.memory,pose,{admitted:true});
  try{return Int16Array.from(Paged.read16Batch(memory,Uint32Array.from({length:count},(_,i)=>2*(model.language.offset+i))),
   value=>value>=32768?value-65536:value);}
  finally{Paged.releaseMemory(memory);}
 },
 coefficientsBefore=coefficients(source),tokens=Uint16Array.of(L.BOS,...L.encode('a')),
 logitsBefore=L.forward(config,coefficientsBefore,tokens),causalBefore=await C.scoreCausalKnowledgeAsync(source,samples.validation),
 processor=source.machine?C.inspectProcessor(source):null,rows=[],
 plans=[1,4].flatMap(round=>[.1,.05,.025,.00625].map((rate,index)=>({round,rate,add:[1,2,4,8][index]})));
assert.ok(O.CAUSAL_KNOWLEDGE_DOMAINS.every(name=>data.train.groups.includes(name)&&data.validation.groups.includes(name)));
async function preserve(candidate){
 assert.deepEqual(candidate.language,source.language);assert.deepEqual(candidate.files,source.files);
 assert.deepEqual(candidate.machine,source.machine);
 if(processor)assert.deepEqual(C.inspectProcessor(candidate),processor);
 assert.equal(candidate.scene.schema,source.scene.schema);assert.equal(candidate.scene.time,source.scene.time);
 for(const key of Object.keys(source.scene.geometry))if(key!=='localPositions')assert.deepEqual(candidate.scene.geometry[key],source.scene.geometry[key],key);
 if(source.tensorBinding)assert.equal(C.assertTensorLearningDelta(source,candidate,{growthWidth:candidate.hidden}),true);
 else assert.deepEqual(candidate.tensor,source.tensor);
 const next=coefficients(candidate);assert.deepEqual(next,coefficientsBefore);assert.deepEqual(L.forward(config,next,tokens),logitsBefore);
 const score=await C.scoreCausalKnowledgeAsync(candidate,samples.validation);
 for(const key of ['status','loss','accuracy','examples','groups','scope'])assert.deepEqual(score[key],causalBefore[key],key);
 assert.equal(plain(source),initial);assert.equal(plain(data),dataBefore);
}
for(const plan of plans){
 if(source.hidden+plan.add>C.MAX_HIDDEN||C.requiredPoints(source.hidden+plan.add,source.vocab.length,source.machine,source.context)>source.scene.geometry.count){
  rows.push({...plan,status:'NO_CAPACITY',completed:false});continue;
 }
 const result=await C.growCandidateAsync(source,data,{steps:8,add:plan.add,learningRate:plan.rate,sampleRound:plan.round,
  preserveWindow:true,validationExecution:'sequential',budgetMs:8000}),
  complete=result.status==='PASS'&&result.metricsComplete===true&&result.matched===true;
 if(result.model)await preserve(result.model);
 if(!complete){rows.push({...plan,status:result.status,completed:false,updates:result.updates??0});continue;}
 const baseline=result.control.before,control=result.control.after,candidate=result.candidate.after,
  controlGate=C.retentionCheck(baseline,control),candidateGate=C.retentionCheck(baseline,candidate),
  controlQualified=controlGate.accepted&&control.loss+.0005<baseline.loss,
  growthQualified=result.accepted&&candidateGate.accepted&&candidate.loss+.0005<baseline.loss;
 assert.equal(C.describe(result.model).steps,description.steps+8);assert.equal(result.updates,16);
 assert.deepEqual(result.candidate.before,result.control.before,'each wider candidate starts function-identically from the same frozen source');
 rows.push({...plan,status:result.status,completed:true,beforeLoss:baseline.loss,controlLoss:control.loss,candidateLoss:candidate.loss,
  controlQualified,growthQualified,coreAcceptedGrowth:result.accepted,selectedHidden:result.model.hidden,
  actualSelectedPrimarySteps:C.describe(result.model).steps,actualAttemptedUpdates:result.updates,
  controlRejectedGroups:controlGate.rejected,candidateRejectedGroups:candidateGate.rejected,
  matchedRejectedGroups:result.matchedRetention.rejected,
  groups:Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,{before:baseline.groupedMetrics[name].loss,
   control:control.groupedMetrics[name].loss,candidate:candidate.groupedMetrics[name].loss}]))});
}
assert.equal(plain(source),initial);assert.equal(plain(data),dataBefore);
console.log(JSON.stringify({status:'PASS',scope:'Eight same-frozen-source real Core primary comparisons; no retained adoption, Main/native/checkpoint ACK or speed claim',
 sourceHidden:source.hidden,sourceSteps:description.steps,primaryContext:source.context,vocabulary:source.vocab.length,
 sourceGeometryPoints:source.scene.geometry.count,sourceAIParameters:description.language.parameterCount,sourceAISteps:source.language.steps,
 tensorBinding:!!source.tensorBinding,trainExamples:data.train.count,validationExamples:data.validation.count,
 domains:data.stats.domains.counts,completed:rows.filter(row=>row.completed).length,
 usefulControls:rows.filter(row=>row.controlQualified).length,usefulGrowths:rows.filter(row=>row.growthQualified).length,
 preservation:{source:true,dataset:true,language:true,causalCoefficients:true,causalLogits:true,causalScores:true,files:true,processor:true,pose:true},rows}));
"""
        try:
            result = subprocess.run([wb_fixture.NODE, '--input-type=module'], input=program,
                                    env=env, cwd=wb_fixture.PROJECT, capture_output=True,
                                    text=True, encoding='utf-8', timeout=90)
        except subprocess.TimeoutExpired:
            scratch.check_budget()
            return {'status': 'TIMEOUT', 'timeoutSeconds': 90,
                    'scope': 'Primary-only frozen-source probe; no adoption or source write',
                    'ownedSourceBytes': len(source_bytes),
                    'ownedSnapshotUnchanged': snapshot.read_bytes() == source_bytes}
        if result.returncode:
            raise AssertionError(result.stderr[-4000:])
        summary = json.loads(result.stdout)
        summary['ownedSourceBytes'] = len(source_bytes)
        summary['ownedSnapshotUnchanged'] = snapshot.read_bytes() == source_bytes
        summary['externalSourceStillMatchesSnapshot'] = source_path.read_bytes() == source_bytes
        scratch.check_budget()
        return summary


def frozen_checkpoint_learning_probe(source_file, passes=24):
    """Opt-in measurement on a read-only source; all model writes stay in RAM.

    Not a default unit case or a broad AI benchmark. Return curated numerical
    results only; the owned source copy and workers are closed even on failure.
    """
    import json
    import os
    from pathlib import Path
    import subprocess
    import tempfile
    from backend.test_artifact_budget import ArtifactBudget
    from tests.test_game_engine_cloud_causal_parallel_workbench import WORKERS, HELPERS
    if type(passes) is not int or not 1 <= passes <= 64:
        raise ValueError('BOUNDED_PASS_COUNT_REQUIRED')
    source_path = Path(source_file).resolve(strict=True)
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        source = source_path.read_bytes()
        snapshot = scratch.path / 'frozen.ggmodel'
        snapshot.write_bytes(source)
        env = dict(os.environ, GG_LEARNING_PROBE=str(snapshot), GG_LEARNING_PASSES=str(passes),
                   TEMP=str(scratch.path), TMP=str(scratch.path))
        script = wb_fixture.HARNESS + "import {Worker as NativeWorker} from 'node:worker_threads';\n" + WORKERS + HELPERS + r"""
const entry=await unpackModel(new Uint8Array(await readFile(process.env.GG_LEARNING_PROBE))),source=C.cloneModel(entry.model),
 primaryBefore=C.describe(source),primaryOperations=[],
 data=O.causalKnowledgeDataset(entry.learningState,{context:source.language.context,validationPerDomain:4,anchorValidation:true,progressiveStage:0}),
 before=await C.scoreCausalKnowledgeAsync(source,data.validation),beforeAnchor=await C.scoreCausalKnowledgeAsync(source,data.anchorValidation),
 beforeDiscovery=data.discoveryValidation.length?await C.scoreCausalKnowledgeAsync(source,data.discoveryValidation):null,
 anchors=source.language.knowledgeAnchors??Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,beforeAnchor.groups[name].loss])),
 pool=causalWorkers(),history=[],trials=[],h=await ready({files:new Map([['geometric-checkpoint',entry]]),causalWorkerFactory:pool.factory,causalWorkerLimit:9,causalResident:true,
 onStored:file=>history.push({pass:h.wb.status().service?.passes??null,steps:file.model.language.steps,parameters:C.describe(file.model).language.parameterCount})});
const recordOperation=h.operations.push.bind(h.operations);
h.operations.push=function(event){
 if(/^geometric-(?:train|growth)$/.test(event.kind))primaryOperations.push({kind:event.kind,cpuMs:event.cpuMs??null,units:event.units??null,errors:event.errors??null});
 if(/^geometric-knowledge-/.test(event.kind)){
  const service=h.wb.status().service,timing=service.lastLanguageTimings,decision=service.lastLanguageDecision;
  trials.push({pass:service.passes,kind:event.kind,accepted:service.languageAccepted,trialSteps:decision?.trialSteps??null,
   gradientStrategy:decision?.gradientStrategy??null,gradientMask:decision?.gradientMask??null,
   curriculum:service.languageCurriculum?{...service.languageCurriculum}:null,
   discoveryLoss:service.languageDiscoveryLoss??null,discoveryAccuracy:service.languageDiscoveryAccuracy??null,
   retry:service.lastLanguageRetry?{...service.lastLanguageRetry}:null,
   rejectedGroups:decision?.rejectedGroups??[],anchorRejectedGroups:decision?.anchorRejectedGroups??[],
   timings:timing?Object.fromEntries(['totalMs','preparationMs','computeAndSelectionMs','checkpointMs','cleanupMs',
    'beforeRoundTripMs','beforeWorkerElapsedMs','controlRoundTripMs','controlWorkerElapsedMs','candidateRoundTripMs','candidateWorkerElapsedMs']
     .map(key=>[key,timing[key]??null])):null});
 }
 return recordOperation(event);
};
const began=performance.now();
try{
 await h.wb.api.start({maxPasses:Number(process.env.GG_LEARNING_PASSES),steps:1});
 const retained=h.wb.api.model(),s=h.wb.status().service,after=await C.scoreCausalKnowledgeAsync(retained,data.validation),
  afterAnchor=await C.scoreCausalKnowledgeAsync(retained,data.anchorValidation),
  afterDiscovery=data.discoveryValidation.length?await C.scoreCausalKnowledgeAsync(retained,data.discoveryValidation):null,
  raw=await packModel(retained,{learningState:h.wb.api.session()}),restored=await unpackModel(raw.bytes),restoredScore=await C.scoreCausalKnowledgeAsync(restored.model,data.validation);
 assert.deepEqual(restored.model,retained);assert.equal(restoredScore.loss,after.loss);assert.equal(h.files.size,1);
 const {causalKnowledgeRetention:gate}=await import('./qml/components/engine/RelationCloudGeometricWorkbench.js');
 assert.ok(gate(before,after,null,{requireNonRegression:true}).accepted,'the broader24 panel must not regress in any area');
 assert.ok(gate(beforeAnchor,afterAnchor,anchors).accepted,'original12 historical anchors retain their exact prior meaning/margins');
 assert.equal(trials.length,s.passes);
 console.log(JSON.stringify({scope:'Frozen source copy, production Workbench/Core/threads, RAM storage ACK; no Main/native-disk claim',
  elapsedMs:performance.now()-began,passes:s.passes,accepted:s.acceptedPasses,growths:s.languageGrowths??0,growthAttempts:s.languageGrowthAttempts??0,
  beforeSteps:source.language.steps,afterSteps:retained.language.steps,beforeParameters:C.describe(source).language.parameterCount,
  afterParameters:C.describe(retained).language.parameterCount,beforeLoss:before.loss,afterLoss:after.loss,
  primary:{beforeHidden:source.hidden,afterHidden:retained.hidden,beforeSteps:primaryBefore.steps,afterSteps:C.describe(retained).steps,
   service:s.primary?Object.fromEntries(['passes','acceptedPasses','attemptedUpdates','growthAttempts','growths','hidden','steps',
    'validationLoss','retention','lastGrowthReceipt','lastTrialMs'].map(key=>[key,structuredClone(s.primary[key]??null)])):null,
   operations:primaryOperations,timingScope:'Operation cpuMs is the existing numerical Core receipt; lastTrialMs includes its Workbench round trip. Neither is whole-loop latency.'},
  groups:Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,{before:before.groups[name].loss,after:after.groups[name].loss}])),
  anchorBeforeLoss:beforeAnchor.loss,anchorAfterLoss:afterAnchor.loss,
  anchorGroups:Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,{before:beforeAnchor.groups[name].loss,after:afterAnchor.groups[name].loss,
   historical:anchors[name],historicalAllowance:Math.max(.05,anchors[name]*.05)}])),
  validationCoverage:data.validationCoverage,
  discovery:{scope:'Before/final scores on the same initial level0 six procedural probes; exact accuracy is a bounded task check, not broad generalization.',
   examples:data.discoveryValidation.length,beforeLoss:beforeDiscovery?.loss??null,afterLoss:afterDiscovery?.loss??null,
   beforeAccuracy:beforeDiscovery?.accuracy??null,afterAccuracy:afterDiscovery?.accuracy??null,
   groups:Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,{before:beforeDiscovery?.groups[name]?.loss??null,
    after:afterDiscovery?.groups[name]?.loss??null,beforeAccuracy:beforeDiscovery?.groups[name]?.accuracy??null,afterAccuracy:afterDiscovery?.groups[name]?.accuracy??null}]))},
  curriculum:s.languageCurriculum??null,retries:s.languageRetries??0,budgetDeferrals:s.growthBudgetDeferrals??0,
  lastDecision:s.lastLanguageDecision,lastGrowth:s.lastLanguageGrowth,lastJobMs:s.lastTrialMs,history,trials,bytes:raw.byteLength}));
}finally{h.wb.cancel('PROBE_DONE');await workersClosed();}
"""
        result = subprocess.run([wb_fixture.NODE, '--input-type=module'], input=script,
                                env=env, cwd=wb_fixture.PROJECT, capture_output=True,
                                text=True, encoding='utf-8', timeout=240)
        if result.returncode:
            raise AssertionError(result.stderr[-4000:])
        summary = json.loads(result.stdout)
        summary['sourceUnchanged'] = source_path.read_bytes() == source
        summary['ownedSourceBytes'] = len(source)
        scratch.check_budget()
        return summary


@unittest.skipUnless(core_fixture.NODE, 'Installed Node required')
class RelationCloudCausalOmniGrowthCoreTests(unittest.TestCase):
    def run_js(self, source):
        return core_fixture.RelationCloudGeometricComputerTests.run_js(self,
            "const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js');"
            "const O=await import('./qml/components/engine/RelationCloudOmni.js');\n"+source)

    def test_primary_97_trains_and_grows_with_generic_compact_causal_tensor_unchanged(self):
        self.run_js(PRIMARY97_FIXTURE + "await provePrimary97TrainingAndGrowth(false);")

    def test_primary_97_trains_and_grows_in_disjoint_factor_binding_with_causal_decoder_unchanged(self):
        self.run_js(PRIMARY97_FIXTURE + "await provePrimary97TrainingAndGrowth(true);")

    def test_geometric_growth_preserves_old_function_and_unrelated_factor_cells(self):
        self.run_js(r"""
const base=C.enableFactorLearning(C.createModel(installation(128),vocab,{hidden:5,seed:42})),
 general=C.writeTensorFactorTile(base,'left',{row:300,column:17,rows:1,columns:1},Int16Array.of(71)),
 model=(await C.enableCausalLanguageAsync(general)).model,before=plain(model),
 samples=O.causalKnowledgeDataset(O.initSession()),score=await C.scoreCausalKnowledgeAsync(model,samples.validation),
 grown=await C.growCausalLanguageAsync(model,{kind:'ffn',add:1,seed:42}),after=await C.scoreCausalKnowledgeAsync(grown.model,samples.validation);
assert.equal(grown.status,'PASS');assert.equal(grown.beforeParameters,6736);assert.equal(grown.afterParameters,6784);
assert.equal(grown.model.language.ffn,33);assert.equal(grown.model.language.steps,model.language.steps);
assert.equal(after.loss,score.loss);assert.deepEqual(after.groups,score.groups);assert.equal(plain(model),before);
assert.deepEqual(C.inspect(grown.model).words,C.inspect(model).words);
assert.deepEqual(C.readTensorFactorTile(grown.model,'left',{row:300,column:17,rows:1,columns:1}),Int16Array.of(71));
const layered=await C.growCausalLanguageAsync(grown.model,{kind:'layer',add:1,seed:7}),layerScore=await C.scoreCausalKnowledgeAsync(layered.model,samples.validation);
assert.equal(layered.model.language.layers,2);assert.equal(layerScore.loss,score.loss);assert.deepEqual(layerScore.groups,score.groups);
""")

    def test_six_areas_share_one_exact_mean_gradient_and_one_geometric_update(self):
        self.run_js(r"""
const base=C.createModel(installation(128),vocab,{hidden:5,seed:42}),model=(await C.enableCausalLanguageAsync(base)).model,
 samples=O.causalKnowledgeDataset(O.initSession(),{round:1}),c=L.config(),map=L.layout(c),
 tile={row:0,column:0,rows:1,columns:map.parameterCount},weights=C.readTensorTile(model,tile),
 examples=samples.train.map(row=>{const input=L.encode(row.input),answer=L.encode(row.target);
  return {group:row.group,tokens:Uint16Array.from([L.BOS,...input,...answer]),targetStart:input.length,targetCount:answer.length};}),
 expected=L.trainBatch(c,weights,examples,{learningRate:.1}),trained=await C.trainCausalKnowledgeAsync(model,samples.train,{learningRate:.1});
assert.equal(trained.status,'PASS');assert.equal(trained.updates,1);assert.equal(trained.model.language.steps,1);
assert.equal(trained.examples,6);assert.deepEqual(new Set(trained.groups),new Set(O.CAUSAL_KNOWLEDGE_DOMAINS));
assert.deepEqual(C.readTensorTile(trained.model,tile),expected.weights);assert.ok(Math.abs(trained.beforeLoss-expected.loss)<1e-12);
assert.ok(trained.afterLoss<trained.beforeLoss);assert.deepEqual(C.inspect(trained.model).words,C.inspect(base).words);
assert.deepEqual(C.readTensorTile(model,tile),weights);
const score=await C.scoreCausalKnowledgeAsync(trained.model,samples.validation);
assert.deepEqual(Object.keys(score.groups),O.CAUSAL_KNOWLEDGE_DOMAINS);for(const group of Object.values(score.groups))assert.equal(group.examples,2);
assert.ok(score.scope.includes('Teacher-forced'));
""")

    def test_occupied_capacity_cancel_and_budget_do_not_damage_the_retained_model(self):
        self.run_js(r"""
const model=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}))).model,
 occupied=C.writeTensorTile(model,{row:0,column:6737,rows:1,columns:1},Int16Array.of(77)),before=plain(occupied);
await assert.rejects(C.growCausalLanguageAsync(occupied,{add:1}),/GROWTH_OCCUPIED/);assert.equal(plain(occupied),before);
await assert.rejects(C.growCausalLanguageAsync(model,{add:1,unknown:true}),/GROWTH_OPTIONS/);
let calls=0;await assert.rejects(C.growCausalLanguageAsync(model,{add:1},{shouldCancel:()=>++calls>30}),/GEOMETRIC_CANCELLED/);
const samples=O.causalKnowledgeDataset(O.initSession()),source=plain(model);calls=0;
await assert.rejects(C.trainCausalKnowledgeAsync(model,samples.train,{shouldCancel:()=>++calls>30}),/GEOMETRIC_CANCELLED/);
assert.equal(plain(model),source);
const nativePerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{const grown=await C.growCausalLanguageAsync(model,{add:1},{budgetMs:1}),trained=await C.trainCausalKnowledgeAsync(model,samples.train,{budgetMs:1});
 assert.equal(grown.status,'BUDGET');assert.equal(grown.model,null);assert.equal(trained.status,'BUDGET');assert.equal(trained.model,null);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:nativePerformance});}
assert.equal(plain(model),source);
await assert.rejects(C.scoreCausalKnowledgeAsync(model,[{group:'language',input:'x'.repeat(32),target:'a'}]),/CONTEXT_REQUIRED/);
""")

    def test_grown_checkpoint_keeps_anchors_and_exact_next_shared_update(self):
        self.run_js(r"""
const {packModel,unpackModel}=await import('./qml/components/engine/RelationCloudModelCodec.js'),
 base=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}))).model,
 samples=O.causalKnowledgeDataset(O.initSession()),grown=(await C.growCausalLanguageAsync(base,{add:1})).model,
 score=await C.scoreCausalKnowledgeAsync(grown,samples.validation);
grown.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,score.groups[name].loss]));
const restored=(await unpackModel((await packModel(grown)).bytes)).model;
assert.deepEqual(restored,grown);
const a=await C.trainCausalKnowledgeAsync(grown,samples.train),b=await C.trainCausalKnowledgeAsync(restored,samples.train);
assert.deepEqual(a.model,b.model);assert.equal(a.afterLoss,b.afterLoss);
for(const copied of [C.cloneModel(grown),await C.cloneModelAsync(grown),C.resizeScene(grown,installation(144,.7)),
 C.detachGuest(C.attachGuest(grown,Uint8Array.of(0x73,0,0x10,0),{entry:0}))]){
 copied.language.knowledgeAnchors.logic=999;assert.equal(grown.language.knowledgeAnchors.logic,score.groups.logic.loss);
}
""")


@unittest.skipUnless(wb_fixture.NODE, 'Installed Node required')
class RelationCloudCausalOmniGrowthWorkbenchTests(unittest.TestCase):
    def run_js(self, source, timeout=50):
        return wb_fixture.RelationCloudGeometricWorkbenchTests.run_js(self, source, timeout=timeout)

    def test_curriculum_advances_only_after_every_area_is_exact_and_both_overlap_counts_are_zero(self):
        self.run_js(r"""
// Only reported accuracy is controlled to test the private state machine.
// TRAIN, weights, validation rows and model admission use the real decoder.
for(const mode of ['mastered','one-imperfect','replay-overlap','base-overlap','forgot-previous']){
 globalThis.__curriculumPolicy={mode,stages:[],retainedInputs:new Set(),scores:[]};
 const omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
  shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
   +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args),audit=globalThis.__curriculumPolicy;'
   +'audit.retainedInputs=new Set((data.discoveryRetentionValidation??[]).map(row=>row.input));'
   +'return {...data,curriculumCoverage:{...data.curriculumCoverage,replayOverlap:Number(audit.mode==="replay-overlap"),baseOverlap:Number(audit.mode==="base-overlap")}};}',
  extra=[
   'export async function scoreCausalKnowledgeAsync(...args){',
   ' const result=await core.scoreCausalKnowledgeAsync(...args),audit=globalThis.__curriculumPolicy;',
   ' if(args[1].length&&args[1].every(row=>/^@[laognt]:(?:copy|calc|bits|phase|force|step):/.test(row.input))){',
   '  const forgotten=audit.mode==="forgot-previous"&&audit.retainedInputs.size&&args[1].every(row=>audit.retainedInputs.has(row.input));',
   '  const groups=Object.fromEntries(Object.entries(result.groups).map(([name,value])=>[name,{...value,accuracy:Number(!((audit.mode==="one-imperfect"||forgotten)&&name==="language"))}]));',
   '  audit.scores.push({rows:structuredClone(args[1]),retained:args[1].every(row=>audit.retainedInputs.has(row.input))});',
   '  return {...result,groups,accuracy:Object.values(groups).reduce((sum,value)=>sum+value.accuracy,0)/Object.keys(groups).length};',
   ' }return result;',
   '}'].join('\n'),factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,extra,shim),
  h=await ready({factory});
 try{
  await h.wb.api.enableLanguage({width:8,layers:1,heads:2,ffn:8,context:32});
  const source=(await C.enableSharedFeaturesAsync((await C.activateCausalFactorsAsync(h.wb.api.model())).model)).model;
  source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,0]));
  h.files.set('geometric-checkpoint',await unpackModel((await packModel(source,{learningState:h.wb.api.session()})).bytes));h.wb.cancel('TRANSFER');
  const next=await ready({factory,files:h.files}),initial=C.cloneModel(next.wb.api.model()),audit=globalThis.__curriculumPolicy,push=next.operations.push.bind(next.operations);
  next.operations.push=function(event){if(/^geometric-knowledge-/.test(event.kind)){const decision=next.wb.status().service.lastLanguageDecision;
   audit.stages.push(decision.reason==='CURRICULUM_RECHECK'?'recheck':decision.progressiveStage);}return push(event);};
  try{
   await next.wb.api.start({maxPasses:mode==='forgot-previous'?3:2,steps:1});
   assert.deepEqual(audit.stages,mode==='mastered'?[0,1]:mode==='forgot-previous'?[0,'recheck',0]:[0,0],mode);
   assert.ok(plain(next.wb.api.model())===plain(initial),'Accuracy-policy fixtures never claim newly learned model weights');
   assert.equal(next.wb.status().service.acceptedPasses,0);assert.equal(next.wb.status().omni.saveUncertain,false);
   if(mode==='mastered')assert.ok(audit.scores.some(row=>row.retained&&row.rows.length===6),
    'The next level independently rechecks the six previously mastered answers');
  }finally{next.wb.cancel('TEST_DONE');}
 }finally{h.wb.cancel('TEST_DONE');delete globalThis.__curriculumPolicy;}
}
""",timeout=90)

    def test_candidate_cannot_forget_a_previous_exact_discovery_stage_after_safe_old_panel_gains(self):
        self.run_js(r"""
// Controlled policy accuracy tests prior/current-stage retention. Real TRAIN updates
// and model publication remain in Core; this is not a learning-score claim.
for(const mode of ['previous-stage','mastered-terminal']){
globalThis.__previousStagePolicy={mode,retained:new Set(),scores:[]};
const omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
  +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);'
  +'globalThis.__previousStagePolicy.retained=new Set((data.discoveryRetentionValidation??[]).map(row=>row.input));return data;}',
 extra=[
  'function metric(actual,loss,forgotten=false){const groups=Object.fromEntries(Object.entries(actual.groups).map(([name,value])=>[name,{...value,loss,accuracy:Number(!forgotten||name!=="language")}]));',
  ' return {...actual,groups,loss:Object.values(groups).reduce((sum,value)=>sum+value.loss,0)/Object.keys(groups).length,accuracy:Object.values(groups).reduce((sum,value)=>sum+value.accuracy,0)/Object.keys(groups).length};}',
  'export async function trainCausalKnowledgeAsync(...args){const result=await core.trainCausalKnowledgeAsync(...args);',
  ' return result.status==="PASS"?{...result,validation:metric(result.validation,.8)}:result;}',
  'export async function scoreCausalKnowledgeAsync(...args){const result=await core.scoreCausalKnowledgeAsync(...args),audit=globalThis.__previousStagePolicy,',
  '  procedural=args[1].every(row=>/^@[laognt]:(?:copy|calc|bits|phase|force|step):/.test(row.input)),',
  '  prior=audit.retained.size>0&&args[1].every(row=>audit.retained.has(row.input)),',
  '  forgotten=audit.mode==="previous-stage"?prior&&args[0].language.steps>=2:procedural&&!prior&&args[0].language.steps>=4,',
  '  loss=forgotten&&audit.mode==="mastered-terminal"?.5:1;',
  ' if(procedural)audit.scores.push({steps:args[0].language.steps,forgotten,prior,loss,rows:structuredClone(args[1])});return metric(result,loss,forgotten);',
  '}'].join('\n'),factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,extra,shim),h=await ready({factory});
try{
 await h.wb.api.enableLanguage({seed:20261204});
 const passes=mode==='previous-stage'?2:4,source=h.wb.api.model(),result=await h.wb.api.start({maxPasses:passes,steps:1}),
  status=h.wb.status(),audit=globalThis.__previousStagePolicy;
 assert.equal(result.status,'PASS');assert.equal(status.service.passes,passes);assert.equal(status.service.acceptedPasses,passes-1);
 assert.equal(status.language.steps,passes-1,'The otherwise qualified forgetting candidate is discarded');
 assert.equal(status.service.lastLanguageDecision.reason,'DISCOVERY_RETENTION');
 assert.equal(status.service.languageDiscoveryRetentionAccuracy,1,'The retained source still masters its earlier six answers');
 if(mode==='previous-stage'){
  assert.ok(audit.scores.some(row=>row.steps===1&&row.prior&&!row.forgotten&&row.rows.length===6));
  assert.ok(audit.scores.some(row=>row.steps===2&&row.prior&&row.forgotten&&row.rows.length===6));
 }else{
  assert.equal(status.service.languageCurriculum.stage,3,'The real private curriculum reaches its terminal level');
  assert.ok(audit.scores.some(row=>row.steps===3&&!row.prior&&!row.forgotten&&row.loss===1&&row.rows.length===6),
   'The source masters all six current terminal answers');
  assert.ok(audit.scores.some(row=>row.steps===4&&!row.prior&&row.forgotten&&row.loss===.5&&row.rows.length===6),
   'A lower mean loss cannot compensate for losing an already exact current answer');
  assert.equal(status.service.languageDiscoveryAccuracy,1,'The retained terminal panel remains exact');
 }
 assert.deepEqual(C.inspect(h.wb.api.model()).words,C.inspect(source).words);
 assert.equal(status.omni.saveUncertain,false);assert.equal(h.files.size,1);
}finally{h.wb.cancel('TEST_DONE');delete globalThis.__previousStagePolicy;}
}
""",timeout=90)

    def test_generated_ability_ranks_larger_growth_only_after_current_historical_and_discovery_guards(self):
        self.run_js(r"""
// Deliberate score-policy fixture; it proves selection logic, not learning.
// Every returned weight update, grown layout and saved model is still real.
for(const mode of ['new-ability-wins','current-language-regresses','historical-language-regresses','new-ability-regresses']){
 globalThis.__qualityPolicy={mode};
 const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
  {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
  {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
  omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
  shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
   +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)+'};}',
  extra=[
   'function metric(actual,loss,languageLoss=loss){const groups=Object.fromEntries(Object.entries(actual.groups).map(([name,value])=>[name,{...value,loss:name==="language"?languageLoss:loss,accuracy:0}]));',
   ' return {...actual,groups,loss:Object.values(groups).reduce((sum,value)=>sum+value.loss,0)/Object.keys(groups).length,accuracy:0};}',
   'export async function trainCausalKnowledgeAsync(...args){const result=await core.trainCausalKnowledgeAsync(...args),candidate=args[0].language.ffn>32,mode=globalThis.__qualityPolicy.mode;',
   ' if(result.status!=="PASS")return result;return {...result,validation:metric(result.validation,candidate?.9:.8,candidate&&mode==="current-language-regresses"?1.01:candidate?.9:.8)};}',
   'export async function scoreCausalKnowledgeAsync(...args){const result=await core.scoreCausalKnowledgeAsync(...args),candidate=args[0].language.ffn>32,changed=args[0].language.steps>115,mode=globalThis.__qualityPolicy.mode;',
   ' if(args[1].length===24)return metric(result,1);',
   ' if(args[1].every(row=>/^@[laognt]:(?:copy|calc|bits|phase|force|step):/.test(row.input)))return metric(result,!changed?1:candidate?(mode==="new-ability-regresses"?1.01:.1):.9);',
   ' return metric(result,1,candidate&&mode==="historical-language-regresses"?1.2:1);',
   '}'].join('\n'),factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,extra,shim),
  h=await ready({factory});
 try{
  await h.wb.api.enableLanguage({seed:20261204});const source=h.wb.api.model();source.language.steps=115;
  source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,1]));
  h.files.set('geometric-checkpoint',await unpackModel((await packModel(source,{learningState:h.wb.api.session()})).bytes));h.wb.cancel('TRANSFER');
  const next=await ready({factory,files:h.files});
  try{
   await next.wb.api.start({maxPasses:1,steps:1});const status=next.wb.status(),growth=status.service.lastLanguageGrowth;
   assert.equal(status.language.steps,116);assert.equal(status.omni.saveUncertain,false);
   if(mode==='new-ability-wins'){
    assert.equal(growth.accepted,true);assert.equal(status.language.ffn,33);
    assert.ok(growth.candidateLoss>growth.controlLoss,'The old panel alone prefers the smaller control');
    assert.ok(Math.abs(growth.controlQuality-.82)<1e-12);assert.ok(Math.abs(growth.candidateQuality-.74)<1e-12);
    assert.ok(growth.candidateQuality<growth.controlQuality,'The independent six new abilities decide between otherwise safe candidates');
   }else{
    assert.equal(growth.accepted,false);assert.equal(status.language.ffn,32,'A new-ability score never bypasses an old gate');
    if(mode==='current-language-regresses')assert.deepEqual(growth.rejectedGroups,['language']);
    if(mode==='historical-language-regresses')assert.deepEqual(growth.anchorRejectedGroups,['language']);
    if(mode==='new-ability-regresses')assert.equal(growth.reason,'NYTT FÖRMÅGEPROV SKYDDAT');
   }
   assert.deepEqual(C.inspect(next.wb.api.model()).words,C.inspect(source).words);
  }finally{next.wb.cancel('TEST_DONE');}
 }finally{h.wb.cancel('TEST_DONE');delete globalThis.__qualityPolicy;}
}
""",timeout=90)

    def test_working_budget_defers_growth_without_stopping_or_consuming_its_first_real_attempt(self):
        self.run_js(r"""
globalThis.__workingBudgetPolicy={blocked:true,growths:[],snapshots:[]};
const extra=[
 'export function planCausalGrowth(model,growth,options){return core.planCausalGrowth(model,growth,globalThis.__workingBudgetPolicy.blocked?{maxEstimatedArrayBytes:1}:options);}',
 'export async function growCausalLanguageAsync(...args){globalThis.__workingBudgetPolicy.growths.push({...args[1]});return core.growCausalLanguageAsync(...args);}'
].join('\n'),factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,extra),h=await ready({factory});
try{
 await h.wb.api.enableLanguage({width:8,layers:1,heads:2,ffn:8,context:32});
 const source=(await C.enableSharedFeaturesAsync((await C.activateCausalFactorsAsync(h.wb.api.model())).model)).model;source.language.steps=115;
 source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,0]));
 h.files.set('geometric-checkpoint',await unpackModel((await packModel(source,{learningState:h.wb.api.session()})).bytes));h.wb.cancel('TRANSFER');
 const next=await ready({factory,files:h.files}),initial=C.cloneModel(next.wb.api.model()),audit=globalThis.__workingBudgetPolicy,push=next.operations.push.bind(next.operations);
 next.operations.push=function(event){if(/^geometric-knowledge-/.test(event.kind)){
  const service=next.wb.status().service;audit.snapshots.push({passes:service.passes,attempts:service.languageGrowthAttempts??0,deferrals:service.growthBudgetDeferrals??0});
  if(audit.snapshots.length===2)audit.blocked=false;
 }return push(event);};
 try{
  await next.wb.api.start({maxPasses:3,steps:1});const status=next.wb.status();
  assert.deepEqual(audit.snapshots.slice(0,2).map(row=>[row.attempts,row.deferrals]),[[0,1],[0,2]]);
  assert.equal(status.service.passes,3);assert.equal(status.service.languageGrowthAttempts,1);assert.equal(audit.growths.length,1);
  assert.equal(audit.growths[0].kind,'ffn');assert.equal(audit.growths[0].add,1);
  assert.equal(audit.growths[0].seed,(initial.language.seed^initial.language.steps)>>>0,'Two deferred plans never advance the first real growth seed/cursor');
  assert.ok(plain(next.wb.api.model())===plain(initial));assert.equal(status.service.acceptedPasses,0);assert.equal(status.omni.saveUncertain,false);
  const baseline=structuredClone({budget:status.service.languageWorkingBudget,curriculum:status.service.languageCurriculum,discovery:status.service.languageDiscoveryGroups});
  status.service.languageWorkingBudget.estimate.parameterWorkspaceBytes=0;status.service.languageWorkingBudget.limits.maxEstimatedArrayBytes=0;
  status.service.languageCurriculum.stage=99;status.service.languageDiscoveryGroups.language.loss=999;
  const fresh=next.wb.status().service;
  assert.deepEqual({budget:fresh.languageWorkingBudget,curriculum:fresh.languageCurriculum,discovery:fresh.languageDiscoveryGroups},baseline,
   'UI budget, curriculum and discovery metadata own every nested mutable value');
  assert.equal(next.elements.get('geom-fact-ai-units').textContent,String(status.language.layers*status.language.ffn));
  assert.ok(next.elements.get('geom-fact-working-budget').textContent.includes('/'));
 }finally{next.wb.cancel('TEST_DONE');}
}finally{h.wb.cancel('TEST_DONE');delete globalThis.__workingBudgetPolicy;}
""",timeout=90)

    def test_growth_from_existing_115_step_checkpoint_uses_all_six_and_persists(self):
        self.run_js(r"""
// Freeze one real authored TRAIN row per area for this lifecycle fixture.
// Current24 and historical12 remain real. Generated tasks are explicitly
// disabled only in this frozen-TRAIN lifecycle fixture; separate tests below
// exercise production generated learning and its independent guards.
const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
 {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
 {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)+',discoveryValidation:[],discoveryRetentionValidation:[],curriculumCoverage:{...data.curriculumCoverage,supported:false,trainExamples:0,validationExamples:0,skipReason:"LIFECYCLE_TRAIN_FIXTURE"}};}',
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',shim);
const h=await ready({factory});await h.wb.api.enableLanguage({seed:20261204});const source=h.wb.api.model();source.language.steps=115;
const packed=await packModel(source,{learningState:h.wb.api.session()});h.files.set('geometric-checkpoint',{...packed,model:source});h.wb.cancel('TRANSFER');
const next=await ready({factory,files:h.files}),result=await next.wb.api.start({maxPasses:1,steps:1}),status=next.wb.status();
assert.equal(result.status,'PASS');assert.equal(status.service.kind,'knowledge');assert.equal(status.language.steps,116);
assert.equal(status.language.parameterCount,8576);assert.equal(status.language.ffn,33);assert.equal(status.service.languageGrowths,1);
assert.equal(status.service.languageAttemptedUpdates,2);assert.equal(status.service.lastLanguageGrowth.accepted,true);
assert.ok(status.service.lastLanguageGrowth.candidateLoss<status.service.lastLanguageGrowth.controlLoss);
assert.deepEqual(Object.keys(status.service.languageGroupedMetrics),O.CAUSAL_KNOWLEDGE_DOMAINS);
assert.deepEqual(C.inspect(next.wb.api.model()).words,C.inspect(source).words);
assert.equal(next.elements.get('geom-fact-model').textContent,'Gemensam AI');
assert.equal(next.elements.get('geom-fact-ai-units').textContent,String(status.language.layers*status.language.ffn));
assert.equal(status.hidden,source.hidden,'Actual AI growth never manufactures legacy primary neurons');
const reopened=await ready({files:h.files});assert.deepEqual(reopened.wb.api.model(),next.wb.api.model());assert.equal(h.files.size,1);
console.log(JSON.stringify({scope:'tiny Node RAM checkpoint fixture; counter115 tests scheduling, not115 genuine historicalupdates or usermodel',
 before:6736,after:status.language.parameterCount,steps:status.language.steps,growth:status.service.lastLanguageGrowth,groups:status.service.languageGroupedMetrics}));
next.wb.cancel('TEST_DONE');reopened.wb.cancel('TEST_DONE');
""")

    def test_growth_is_not_adopted_until_save_ack_even_when_pause_arrives(self):
        self.run_js(r"""
const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
 {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
 {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)+',discoveryValidation:[],discoveryRetentionValidation:[],curriculumCoverage:{...data.curriculumCoverage,supported:false,trainExamples:0,validationExamples:0,skipReason:"LIFECYCLE_TRAIN_FIXTURE"}};}',
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',shim);
const h=await ready({factory});await h.wb.api.enableLanguage({seed:20261204});
const source=(await C.enableSharedFeaturesAsync((await C.activateCausalFactorsAsync(h.wb.api.model())).model)).model;source.language.steps=115;
const packed=await packModel(source,{learningState:h.wb.api.session()});h.files.set('geometric-checkpoint',{...packed,model:source});h.wb.cancel('TRANSFER');
const gate=deferred(),next=await ready({factory,files:h.files});let stored=false;next.options.writeGate=gate.promise;next.options.onStored=()=>stored=true;
const execution=next.wb.api.start({steps:1,maxPasses:1});await until(()=>stored);
assert.equal(next.wb.status().language.parameterCount,8528);assert.equal(next.wb.status().service.lastLanguageGrowth.accepted,false);
next.wb.api.pause();gate.resolve();await execution;
assert.equal(next.wb.status().language.parameterCount,8576);assert.equal(next.wb.status().language.steps,116);
assert.equal(next.wb.status().service.lastLanguageGrowth.accepted,true);assert.equal(next.wb.status().omni.saveUncertain,false);
assert.equal(next.wb.status().machine.live,false);next.wb.cancel('TEST_DONE');
""")

    def test_candidate_register_capacity_rejects_growth_and_keeps_qualified_control(self):
        self.run_js(r"""
globalThis.__capacityTrainCalls=0;
const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
 {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
 {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)+',discoveryValidation:[],discoveryRetentionValidation:[],curriculumCoverage:{...data.curriculumCoverage,supported:false,trainExamples:0,validationExamples:0,skipReason:"LIFECYCLE_TRAIN_FIXTURE"}};}';
const factory=await controlledFactory('throw Error("LEGACY_LEARNER_MUST_NOT_RUN");',skipGrowth,null,
 `export async function trainCausalKnowledgeAsync(...args){
  if(++globalThis.__capacityTrainCalls===2)throw new RangeError('REGISTERS_BUDGET_EXCEEDED');
  return await core.trainCausalKnowledgeAsync(...args);
 }` ,shim),h=await ready({factory});
try{
 await h.wb.api.enableLanguage({seed:20261204});const source=h.wb.api.model();source.language.steps=115;
 h.files.set('geometric-checkpoint',await unpackModel((await packModel(source,{learningState:h.wb.api.session()})).bytes));
 h.wb.cancel('TRANSFER');const next=await ready({factory,files:h.files});
 const result=await next.wb.api.start({maxPasses:1,steps:1}),status=next.wb.status();
 assert.equal(result.status,'PASS');assert.equal(globalThis.__capacityTrainCalls,2);
 assert.equal(status.service.lastLanguageGrowth.reason,'KAPACITETSGRÄNS');
 assert.equal(status.service.lastLanguageGrowth.accepted,false);assert.equal(status.service.languageGrowths??0,0);
 assert.equal(status.language.parameterCount,8528);assert.equal(status.language.steps,116);
 assert.equal(status.omni.saveUncertain,false);assert.equal(h.files.size,1);
 const reopened=await ready({files:h.files});assert.deepEqual(reopened.wb.api.model(),next.wb.api.model());
 next.wb.cancel('TEST_DONE');reopened.wb.cancel('TEST_DONE');
}finally{h.wb.cancel('TEST_DONE');delete globalThis.__capacityTrainCalls;}
""")

    def test_occupied_growth_tail_keeps_valid_control_and_machine_state(self):
        self.run_js(r"""
// Reuse the authored TRAIN-only lifecycle fixture that qualifies on the real
// broader24 panel. The occupied tail and every current/historical gate remain.
const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
 {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
 {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)+',discoveryValidation:[],discoveryRetentionValidation:[],curriculumCoverage:{...data.curriculumCoverage,supported:false,trainExamples:0,validationExamples:0,skipReason:"LIFECYCLE_TRAIN_FIXTURE"}};}',
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',shim);
const h=await ready({factory});await h.wb.api.enableLanguage({seed:20261204});let source=h.wb.api.model();source.language.steps=115;
const occupied=source.language.offset+6737,rank=source.tensor.rank,
 tile={row:Math.floor(occupied/rank),column:occupied%rank,rows:1,columns:1};
source=C.writeTensorFactorTile(source,'left',tile,Int16Array.of(77));
const packed=await packModel(source,{learningState:h.wb.api.session()});h.files.set('geometric-checkpoint',{...packed,model:source});h.wb.cancel('TRANSFER');
const next=await ready({factory,files:h.files}),result=await next.wb.api.start({maxPasses:1,steps:1});
assert.equal(result.status,'PASS');assert.equal(next.wb.status().language.parameterCount,6736);assert.equal(next.wb.status().language.steps,116);
assert.equal(next.wb.status().service.lastLanguageGrowth.reason,'VIKTUTRYMMET ÄR UPPTAGET');
assert.deepEqual(C.readTensorFactorTile(next.wb.api.model(),'left',tile),Int16Array.of(77));
assert.equal(next.wb.status().omni.saveUncertain,false);next.wb.cancel('TEST_DONE');
""")

    def test_domain_anchor_cannot_be_bypassed_by_average_gain_or_repeated_allowance(self):
        self.run_js(r"""
const {causalKnowledgeRetention:gate}=await import('./qml/components/engine/RelationCloudGeometricWorkbench.js'),
 groups=O.CAUSAL_KNOWLEDGE_DOMAINS,before={groups:Object.fromEntries(groups.map(name=>[name,{loss:1,examples:2}]))},
 anchors=Object.fromEntries(groups.map(name=>[name,1])),after={groups:Object.fromEntries(groups.map(name=>[name,{loss:.7,examples:2}]))};
after.groups.language.loss=1.06;assert.ok(Object.values(after.groups).reduce((sum,g)=>sum+g.loss,0)/6<1);
assert.equal(gate(before,after,anchors).accepted,false);assert.deepEqual(gate(before,after,anchors).rejected,['language']);
after.groups.language.loss=1.04;assert.equal(gate(before,after,anchors).accepted,true);
const strict=gate(before,after,anchors,{requireNonRegression:true});assert.equal(strict.accepted,false);
assert.deepEqual(strict.rejected,['language']);assert.equal(strict.groups.language.allowance,0);
assert.equal(strict.groups.language.anchorAllowance,.05);
const older=structuredClone(before);older.groups.language.loss=1.04;
after.groups.language.loss=1.03;assert.equal(gate(older,after,anchors,{requireNonRegression:true}).accepted,true,
 'current loss improves without requiring an impossible exact historical best');
after.groups.language.loss=1.04;
const next=structuredClone(after);next.groups.language.loss=1.08;
assert.equal(gate(after,next,anchors).accepted,false,'A second small change cannot reset the persisted anchor');
delete next.groups.logic;assert.equal(gate(before,next,anchors).accepted,false);
""")

    def test_factor_macro_gain_cannot_trade_away_language_knowledge(self):
        self.run_js(r"""
// Freeze the authored TRAIN inputs that exercise this specific regression;
// the complete current24-row validation and strict area gate are real.
const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
 {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
 {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)+',discoveryValidation:[],discoveryRetentionValidation:[],curriculumCoverage:{...data.curriculumCoverage,supported:false,trainExamples:0,validationExamples:0,skipReason:"LIFECYCLE_TRAIN_FIXTURE"}};}',
 factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',shim);
const h=await ready({factory});await h.wb.api.enableLanguage();
const source=(await C.enableSharedFeaturesAsync((await C.activateCausalFactorsAsync(h.wb.api.model())).model)).model,
 samples={...O.causalKnowledgeDataset(h.wb.api.session(),{round:1,validationPerDomain:4,anchorValidation:true}),train},before=await C.scoreCausalKnowledgeAsync(source,samples.validation),
 attempted=await C.trainCausalKnowledgeAsync(source,samples.train,{validationExamples:samples.validation});
assert.ok(attempted.validation.loss<before.loss);assert.ok(attempted.validation.groups.language.loss>before.groups.language.loss);
assert.equal(samples.validation.length,24);assert.equal(samples.anchorValidation.length,12);
h.files.set('geometric-checkpoint',await unpackModel((await packModel(source,{learningState:h.wb.api.session()})).bytes));h.wb.cancel('TRANSFER');
const next=await ready({factory,files:h.files});
try{
 assert.equal((await next.wb.api.start({maxPasses:1,steps:1})).status,'PASS');
 assert.equal(next.wb.status().service.languageAccepted,false);assert.equal(next.wb.status().service.languageRetention.accepted,false);
 assert.ok(next.wb.status().service.languageRetention.rejected.includes('language'));
 assert.equal(next.wb.status().service.languageRetention.requireNonRegression,true);
 assert.equal(next.wb.status().language.steps,source.language.steps);assert.deepEqual(next.wb.api.model(),source);
 assert.equal(next.wb.status().service.languageTrials,1);assert.equal(next.files.size,1);
}finally{next.wb.cancel('TEST_DONE');}
""")

    def test_growth_compares_against_a_qualified_control_or_the_actual_retained_head(self):
        self.run_js(r"""
const {causalGrowthHasAdvantage:advantage}=await import('./qml/components/engine/RelationCloudGeometricWorkbench.js');
assert.equal(advantage(3,2.7,false,2.9),true,'an unqualified control is not a model that can be retained');
assert.equal(advantage(3,3.3,false,3.1),false,'growth must still beat the actual retained model');
assert.equal(advantage(3,2.7,true,2.9),false,'a qualified matched control must be beaten');
assert.equal(advantage(3,2.7,true,2.6),true);
assert.equal(advantage(3,2.7,false,3),false);assert.equal(advantage(3,2.7,true,2.7),false);
assert.equal(advantage(3,2.7,true,2.7-1e-9),false,'sub-threshold float noise cannot manufacture measurable growth');
for(const args of [[3,NaN,false,2.9],[3,2.7,1,2.9],[3,2.7,true,-1],[Infinity,2.7,false,2.9]])
 assert.throws(()=>advantage(...args),/GEOMETRIC_KNOWLEDGE_COMPARISON_INVALID/);
""")

    def test_one_shared_model_improves_all_six_heldout_groups_in_a_bounded_run(self):
        self.run_js(r"""
globalThis.__actualDiscoveryProof={train:[],scores:[],primary:[],stored:[]};
const factory=await controlledFactory(
 'const sourceWords=core.inspect(args[0]).words.slice(),result=await core.trainAsync(...args);globalThis.__actualDiscoveryProof.primary.push({kind:"train",source:args[0],sourceWords,result});return result;',
 'const sourceWords=core.inspect(args[0]).words.slice(),result=await core.growCandidateAsync(...args);globalThis.__actualDiscoveryProof.primary.push({kind:"grow",source:args[0],sourceWords,result});return result;',null,[
 'export async function trainCausalKnowledgeAsync(...args){',
 ' const primaryWords=core.inspect(args[0]).words.slice();',
 ' const result=await core.trainCausalKnowledgeAsync(...args);',
 ' if(result.model)assert.deepEqual(core.inspect(result.model).words,primaryWords,"A causal job alone cannot modify the primary learner");',
 ' globalThis.__actualDiscoveryProof.train.push({source:args[0],rows:structuredClone(args[1]),validation:structuredClone(args[2].validationExamples),result});return result;',
 '}',
 'export async function scoreCausalKnowledgeAsync(...args){',
 ' const result=await core.scoreCausalKnowledgeAsync(...args);',
 ' globalThis.__actualDiscoveryProof.scores.push({source:args[0],rows:structuredClone(args[1]),result});return result;',
 '}'].join('\n')),setup=await ready({factory});await setup.wb.api.enableLanguage();
// Freeze the already connected, function-preserving source before recording
// learning checkpoints, so migration is not counted as a learned update.
const connected=(await C.enableSharedFeaturesAsync((await C.activateCausalFactorsAsync(setup.wb.api.model())).model)).model;
setup.files.set('geometric-checkpoint',await unpackModel((await packModel(connected,{learningState:setup.wb.api.session()})).bytes));setup.wb.cancel('TRANSFER');
const h=await ready({factory,files:setup.files,onStored:file=>globalThis.__actualDiscoveryProof.stored.push(C.cloneModel(file.model))});
try{
const source=h.wb.api.model(),samples=O.causalKnowledgeDataset(h.wb.api.session()),
 broader=O.causalKnowledgeDataset(h.wb.api.session(),{validationPerDomain:4,anchorValidation:true}),
 progressive=O.causalKnowledgeDataset(h.wb.api.session(),{progressiveStage:0}),
 before=await C.scoreCausalKnowledgeAsync(source,samples.validation),beforeBroad=await C.scoreCausalKnowledgeAsync(source,broader.validation),
 beforeDiscovery=await C.scoreCausalKnowledgeAsync(source,progressive.discoveryValidation);
assert.deepEqual(broader.anchorValidation,samples.validation);
globalThis.__actualDiscoveryProof.stored.length=0;
await h.wb.api.start({maxPasses:32,steps:1});
const retained=h.wb.api.model(),after=await C.scoreCausalKnowledgeAsync(retained,samples.validation),
 afterBroad=await C.scoreCausalKnowledgeAsync(retained,broader.validation),
 afterDiscovery=await C.scoreCausalKnowledgeAsync(retained,progressive.discoveryValidation);
assert.equal(h.wb.status().service.kind,'knowledge');assert.equal(h.wb.status().service.passes,32);
assert.ok(retained.language.steps>0);assert.ok(after.loss<before.loss);
assert.ok(afterBroad.loss<beforeBroad.loss);
for(const name of O.CAUSAL_KNOWLEDGE_DOMAINS){assert.equal(after.groups[name].examples,2);
 assert.ok(after.groups[name].loss<before.groups[name].loss,`Heldout ${name}: ${before.groups[name].loss} -> ${after.groups[name].loss}`);
 assert.ok(retained.language.knowledgeAnchors[name]<=before.groups[name].loss);
 assert.equal(afterBroad.groups[name].examples,4);
 assert.ok(afterBroad.groups[name].loss<beforeBroad.groups[name].loss,`Broader heldout ${name}: ${beforeBroad.groups[name].loss} -> ${afterBroad.groups[name].loss}`);
}
assert.deepEqual(h.wb.status().service.languageValidationCoverage,{domains:6,perDomain:4,examples:24,anchorPerDomain:2,anchorExamples:12});
assert.equal(h.files.size,1);
const proof=globalThis.__actualDiscoveryProof,
 known=new Set([source,...[...proof.train,...proof.primary].flatMap(row=>[row.source,row.result.model])].filter(Boolean)),
 generated=rows=>rows.length>0&&rows.every(row=>/^@[laognt]:(?:copy|calc|bits|phase|force|step):/.test(row.input)),
 discoveryScores=proof.scores.filter(row=>generated(row.rows)),trainInputs=new Set(proof.train.flatMap(row=>row.rows.map(example=>example.input)));
let previousPrimary=C.inspect(source).words,retainedPrimaryUpdates=0,retainedPrimaryOperations=0;
for(const checkpoint of proof.stored){
 const words=C.inspect(checkpoint).words;
 if(plain(words)!==plain(previousPrimary)){
  const operation=proof.primary.find(row=>plain(row.sourceWords)===plain(previousPrimary)
   &&row.result.status==='PASS'&&row.result.metricsComplete===true&&plain(C.inspect(row.result.model).words)===plain(words));
  assert.ok(operation,'Every stored primary change is explained by an actual source-bound primary numerical result');
  const updates=C.describe(checkpoint).steps-C.describe(operation.source).steps;
  assert.ok(updates>0);retainedPrimaryUpdates+=updates;retainedPrimaryOperations++;
 }
 previousPrimary=words;
}
assert.deepEqual(C.inspect(retained).words,previousPrimary,'Only acknowledged checkpoints may become the final primary head');
assert.equal(C.describe(retained).steps,C.describe(source).steps+retainedPrimaryUpdates);
assert.ok(discoveryScores.length>0,'The production path independently scores actual procedural probes');
for(const row of proof.train){assert.equal(row.validation.length,24);
 assert.ok(row.rows.some(example=>generated([example])),'Generated TRAIN rows reach the same real decoder update');
}
for(const row of discoveryScores){
 assert.ok(known.has(row.source),'Every discovery source is a retained head or an actual causal/primary numerical candidate');
 assert.ok(row.rows.every(example=>!trainInputs.has(example.input)),'No procedural score probe ever becomes a TRAIN input');
 assert.equal(row.result.status,'PASS');
}
assert.ok(discoveryScores.some(row=>proof.train.some(train=>train.result.model===row.source)),
 'At least one actual trained candidate receives the independent discovery check');
const status=h.wb.status(),copy=structuredClone(status.service.languageDiscoveryGroups);
assert.ok(proof.primary.length>0,'The shared knowledge loop executes the existing primary numerical learner');
assert.equal(status.service.primary.passes,proof.primary.length);
assert.equal(status.service.primary.steps,C.describe(retained).steps);
if(status.service.languageDiscoveryGroups?.language){status.service.languageDiscoveryGroups.language.loss=999;
 assert.deepEqual(h.wb.status().service.languageDiscoveryGroups,copy);}
assert.equal(h.elements.get('geom-fact-ai-units').textContent,String(status.language.layers*status.language.ffn));
assert.notEqual(h.elements.get('geom-fact-curriculum').textContent,'—');
assert.notEqual(h.elements.get('geom-fact-discovery').textContent,'—');
if((status.service.languageCurriculum?.stage??0)===0)assert.ok(afterDiscovery.loss<=beforeDiscovery.loss+1e-10);
else assert.equal(afterDiscovery.accuracy,1,'A mastered initial stage remains exact after advancing');
console.log(JSON.stringify({scope:'tiny Node RAM model;32 real trials;original two plus broader four fixed authored heldouts per area;no external generalization/Main/GPU claim',
 steps:retained.language.steps,parameters:h.wb.status().language.parameterCount,before:before.loss,after:after.loss,
 broaderBefore:beforeBroad.loss,broaderAfter:afterBroad.loss,
 discoveryChecks:discoveryScores.length,curriculum:h.wb.status().service.languageCurriculum,
 discoveryBefore:beforeDiscovery.loss,discoveryAfter:afterDiscovery.loss,
 discoveryAccuracyBefore:beforeDiscovery.accuracy,discoveryAccuracyAfter:afterDiscovery.accuracy,
 growths:status.service.languageGrowths??0,growthAttempts:status.service.languageGrowthAttempts??0,
 primary:{attempts:proof.primary.length,retainedOperations:retainedPrimaryOperations,retainedUpdates:retainedPrimaryUpdates,
  beforeHidden:source.hidden,afterHidden:retained.hidden,beforeSteps:C.describe(source).steps,afterSteps:C.describe(retained).steps,
  service:status.service.primary?structuredClone(status.service.primary):null},
 groups:Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,{before:before.groups[name].loss,after:after.groups[name].loss,
 broaderBefore:beforeBroad.groups[name].loss,broaderAfter:afterBroad.groups[name].loss}]))}));
}finally{h.wb.cancel('TEST_DONE');delete globalThis.__actualDiscoveryProof;}
""", timeout=240)  # Same32 trials/quality gates, explicit bound for real register IO.

    def test_real_plateau_trials_try_two_and_four_private_steps_without_adopting_rejected_state(self):
        self.run_js(r"""
globalThis.__realPlateauTrials=[];globalThis.__plateauPrimaryTrials=0;
// This case isolates rejected causal sequences. Maintenance still executes
// real primary geometry/SGD, at an explicit sub-quantization fixture rate;
// its unchanged loss cannot qualify a primary checkpoint. Separate cases
// above verify useful ordinary-rate primary training and accepted growth.
const factory=await controlledFactory(
 `const result=await core.trainAsync(args[0],args[1],{...args[2],learningRate:Number.MIN_VALUE});
  if(result.status!=='PASS'||result.after.loss!==result.before.loss)throw Error('PRIMARY_QUANTIZATION_FIXTURE_CHANGED');
  globalThis.__plateauPrimaryTrials++;return result;`,undefined,null,
 `export async function trainCausalKnowledgeAsync(...args){
  const result=await core.trainCausalKnowledgeAsync(...args);
  if(result.status==='PASS')globalThis.__realPlateauTrials.push({requested:args[2]?.trialSteps??1,updates:result.updates,
   advanced:result.model.language.steps-args[0].language.steps});
  return result;
 }`),h=await ready({factory});
try{
 await h.wb.api.enableLanguage({width:8,layers:1,heads:2,ffn:8,context:32,seed:20261204});
 const seed=(await C.enableSharedFeaturesAsync((await C.activateCausalFactorsAsync(h.wb.api.model())).model)).model;
 seed.language.steps=115;seed.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,0]));
 h.files.set('geometric-checkpoint',await unpackModel((await packModel(seed,{learningState:h.wb.api.session()})).bytes));
 h.wb.cancel('TRANSFER');const next=await ready({factory,files:h.files}),before=C.cloneModel(next.wb.api.model());
 try{
  await next.wb.api.start({maxPasses:16,steps:1});const service=next.wb.status().service,seen=globalThis.__realPlateauTrials;
  assert.equal(service.passes,16);assert.equal(service.acceptedPasses,0);
  assert.ok(seen.some(row=>row.requested===2),'the actual Workbench must attempt a two-step private sequence after a plateau');
  assert.ok(seen.some(row=>row.requested===4),'the actual Workbench must attempt a four-step private sequence after a longer plateau');
  for(const row of seen){assert.equal(row.updates,row.requested);assert.equal(row.advanced,row.requested);}
  assert.deepEqual(next.wb.api.model(),before,'every rejected private sequence leaves the retained checkpoint exact');
  assert.equal(globalThis.__plateauPrimaryTrials,2,'primary maintenance genuinely runs without creating a false quantized gain');
  assert.equal(service.languageValidationCoverage.examples,24);assert.equal(service.languageValidationCoverage.anchorExamples,12);
  assert.equal(next.files.size,1);assert.equal(next.wb.status().omni.saveUncertain,false);
 }finally{next.wb.cancel('TEST_DONE');}
}finally{h.wb.cancel('TEST_DONE');delete globalThis.__realPlateauTrials;delete globalThis.__plateauPrimaryTrials;}
""",timeout=90)


@unittest.skipUnless(validation_fixture.NODE, 'Installed Node required')
class RelationCloudCausalAnchorWorkerTests(unittest.TestCase):
    def test_old_worker_cannot_modify_shared_knowledge_anchors(self):
        validation_fixture.RelationCloudValidationTests.run_js(self, r"""
const source=(await C.enableCausalLanguageAsync(model())).model;
source.language.knowledgeAnchors=Object.fromEntries(['language','arithmetic','logic','geometry','science','state'].map(name=>[name,1]));
let change=false;
const lane=createComputeLane({workerFactory:()=>{
 const worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});
 worker.native.prependListener('message',packet=>{if(change&&packet.kind==='result')packet.result.model.language.knowledgeAnchors.logic=1.01;});return worker;
}});
try{
 const first=await lane.start('train',source,dataset(),{steps:1,validationExecution:'sequential',budgetMs:15000}).promise;
 assert.deepEqual(first.model.language,source.language);change=true;
 await assert.rejects(lane.start('train',source,dataset(),{steps:1,validationExecution:'sequential',budgetMs:15000}).promise,/GEOMETRIC_COMPUTE_LANGUAGE_CHANGED/);
 assert.equal(source.language.knowledgeAnchors.logic,1);
}finally{lane.dispose();await closed();}
""")
