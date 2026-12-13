"""One decoder, the existing coordinate bank, and the same live checkpoint.

Tiny deterministic models only; no downloaded weights or permanent fixtures.
The shared fixtures own TemporaryDirectory/ArtifactBudget and clean on failure.
"""
import unittest

from tests import test_game_engine_cloud_geometric_computer as core_fixture
from tests import test_game_engine_cloud_geometric_workbench as wb_fixture
from tests.test_game_engine_cloud_causal_language import FULL_HEAD_REFERENCE


@unittest.skipUnless(core_fixture.NODE, 'Installed Node required')
class RelationCloudCausalMachineTests(unittest.TestCase):
    def run_js(self, source):
        return core_fixture.RelationCloudGeometricComputerTests.run_js(self,
            "const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js');\n"+source)

    def test_domain_balancing_uses_real_registers_and_exact_ordered_shards(self):
        self.run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),
 {packModel,unpackModel}=await import('./qml/components/engine/RelationCloudModelCodec.js'),
 source=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
  {width:8,layers:2,heads:2,ffn:12,context:32,factorRank:2,seed:42})).model,
 samples=O.causalKnowledgeDataset(O.initSession(),{round:1,examplesPerDomain:2}),before=plain(source),
 options={gradientStrategy:'domain-minnorm',validationExamples:samples.validation};
let frames=0;
const direct=await C.trainCausalKnowledgeAsync(source,samples.train,{...options,onGeometryPhase:event=>{
 frames++;
 assert.equal(event.verified,true);assert.equal(event.source,'geometric-registers');
}}),shards=[];
for(const example of samples.train){const row=await C.gradientCausalKnowledgeAsync(source,example);
 const {gradients,loss,answerLoss,accuracy,group}=row;shards.push({example,gradients,loss,answerLoss,accuracy,group});}
const reduced=await C.applyCausalKnowledgeGradientsAsync(source,samples.train,shards,options);
for(const key of ['model','before','after','gradNorm','validation','updates'])assert.deepEqual(reduced[key],direct[key],key);
assert.ok(direct.virtualTransitions>reduced.virtualTransitions&&reduced.virtualTransitions>0,'remote derivative phases belong to their own leaves');
// Published frames are rate limited, so a tiny job need not publish every
// phase. The separate register/renderer test observes DOMAIN/BALANCE directly.
assert.ok(frames>0,'the real coordinate bridge supplies verified work samples');
assert.equal(direct.model.language.steps,source.language.steps+1);assert.equal(plain(source),before);
const packed=await packModel(direct.model),restored=(await unpackModel(packed.bytes)).model;
assert.deepEqual(restored,direct.model);const reloadedScore=await C.scoreCausalKnowledgeAsync(restored,samples.validation),
 directScore=await C.scoreCausalKnowledgeAsync(direct.model,samples.validation);
for(const key of ['loss','accuracy','examples','groups','virtualTransitions'])assert.deepEqual(reloadedScore[key],directScore[key],key);
let calls=0;await assert.rejects(C.trainCausalKnowledgeAsync(source,samples.train,{gradientStrategy:'wrong',shouldCancel:()=>{calls++;return false;}}),/GRADIENT_STRATEGY_INVALID/);
assert.equal(calls,0);assert.equal(plain(source),before);
""")

    def test_selected_answer_projection_matches_retired_full_score_and_keeps_real_coordinate_work(self):
        self.run_js(r"""
globalThis.__selectedOutputAudit={compact:[],full:[]};
async function scoringCore(mode){
 const coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
  languageURL=new URL('./RelationCloudCausalLanguage.js',coreURL).href,
  registerURL=new URL('./RelationCloudGeometricRegisters.js',coreURL).href,
  asURL=source=>'data:text/javascript;base64,'+Buffer.from(source).toString('base64');
 const registerShim='import {createRegisterBridge as actual} from '+JSON.stringify(registerURL)+';'
  +'export function createRegisterBridge(options){const bridge=actual(options),entry={outputs:[],stats:null};'
  +'globalThis.__selectedOutputAudit['+JSON.stringify(mode)+'].push(entry);return Object.freeze({...bridge,'
  +'*transition(...args){const value=yield* bridge.transition(...args);if(args[0]==="OUTPUT"&&args[1]==="leave")entry.outputs.push(value.logits.length);return value;},'
  +'close(){const result=bridge.close();entry.stats=bridge.stats();return result;}});}';
 let source=await readFile(coreURL,'utf8');
 source=source.replace("import {createRegisterBridge} from './RelationCloudGeometricRegisters.js';",'import {createRegisterBridge} from '+JSON.stringify(asURL(registerShim))+';');
 if(mode==='full'){
  // Independent retired path: perform the complete former forward and its
  // real full OUTPUT coordinate round trip before selecting consumed rows.
  const fullShim='import * as actual from '+JSON.stringify(languageURL)+';export * from '+JSON.stringify(languageURL)+';'
   +'export async function forwardSelectedAsync(c,w,tokens,opts={}){const {targetStart=0,targetCount=tokens.length-targetStart,...options}=opts;'
   +'const result=await actual.forwardAsync(c,w,tokens,options);return {...result,positions:targetCount,'
   +'logits:result.logits===null?null:result.logits.slice(targetStart*258,(targetStart+targetCount)*258)};}';
  source=source.replace("import * as CausalLanguage from './RelationCloudCausalLanguage.js';",'import * as CausalLanguage from '+JSON.stringify(asURL(fullShim))+';');
 }
 source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,coreURL).href));
 return import(asURL(source));
}
try{
 const compact=await scoringCore('compact'),full=await scoringCore('full'),
  examples=[{group:'language',input:'abcdef',target:'gh'},{group:'arithmetic',input:'1+1=',target:'2'},
   {group:'language',input:'xyz',target:'å'}],
  heldout=[{group:'geometry',input:'tri',target:'3'},{group:'language',input:'hej',target:'!'}];
 for(const factorRank of [undefined,2]){
  let base=C.createModel(installation(128),vocab,{hidden:5,seed:42});
  if(factorRank!==undefined)base=C.attachFactorizedTensor(base,{rows:4194304,columns:4194304,rank:2});
  const source=(await C.enableCausalLanguageAsync(base,{width:8,layers:2,heads:2,ffn:12,context:16,seed:42,
   ...(factorRank===undefined?{}:{factorRank})})).model,original=plain(source);
  globalThis.__selectedOutputAudit={compact:[],full:[]};
  const score=await compact.scoreCausalKnowledgeAsync(source,examples),reference=await full.scoreCausalKnowledgeAsync(source,examples);
  for(const key of ['status','loss','accuracy','examples','groups','scope','virtualTransitions'])assert.deepEqual(score[key],reference[key],key);
  const audit=globalThis.__selectedOutputAudit,
   sum=(entries,key)=>entries.reduce((total,entry)=>total+entry.stats[key],0),
   outputCount=entries=>entries.flatMap(entry=>entry.outputs).reduce((total,n)=>total+n,0),
   selectedBytes=examples.reduce((n,row)=>n+new TextEncoder().encode(row.target).length,0);
  assert.equal(outputCount(audit.compact),selectedBytes*258);
  assert.ok(outputCount(audit.full)>outputCount(audit.compact));
  assert.equal(sum(audit.compact,'phaseCount'),sum(audit.full,'phaseCount'),'actual instruction boundaries remain counted');
  assert.ok(sum(audit.compact,'writtenHalfwords')<sum(audit.full,'writtenHalfwords'),'fewer real geometric output stores');
  assert.ok(sum(audit.compact,'observedScalars')<sum(audit.full,'observedScalars'),'fewer real output observations');
  assert.ok([...audit.compact,...audit.full].every(entry=>entry.stats.closed&&entry.stats.registerBytes===0&&entry.stats.cacheBytes===0));
  const options={learningRate:.25,validationExamples:heldout},trained=await compact.trainCausalKnowledgeAsync(source,examples,options),
   expected=await full.trainCausalKnowledgeAsync(source,examples,options);
  for(const key of ['status','model','before','after','beforeLoss','afterLoss','validation','updates','examples','groups','gradNorm','virtualTransitions'])
   assert.deepEqual(trained[key],expected[key],key+' after one real coordinate update');
  assert.equal(trained.updates,1);assert.equal(trained.model.language.steps,source.language.steps+1);
  assert.equal(await C.assertCausalWorkDeltaAsync(source,trained.model),true);assert.equal(plain(source),original);
  const afterScore=await compact.scoreCausalKnowledgeAsync(trained.model,heldout),afterReference=await full.scoreCausalKnowledgeAsync(expected.model,heldout);
  for(const key of ['status','loss','accuracy','examples','groups','scope','virtualTransitions'])assert.deepEqual(afterScore[key],afterReference[key]);
 }
}finally{delete globalThis.__selectedOutputAudit;}
""")

    def test_unchanged_quantized_update_reuses_only_exact_training_metrics_and_still_writes_and_validates(self):
        self.run_js(r"""
globalThis.__zeroQuantAudit={current:{writes:0,labels:[]},retired:{writes:0,labels:[]}};
async function quantizationCore(mode){
 const coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
  languageURL=new URL('./RelationCloudCausalLanguage.js',coreURL).href,
  asURL=source=>'data:text/javascript;base64,'+Buffer.from(source).toString('base64');
 let source=await readFile(coreURL,'utf8');
 const write='async function languageWrite(m,weights,op){',registers='function causalRegisters(m,op,opts,{scoring=false,scoringLabel=null}={}){';
 assert.ok(source.includes(write)&&source.includes(registers));
 source=source.replace(write,write+'globalThis.__zeroQuantAudit['+JSON.stringify(mode)+'].writes++;');
 source=source.replace(registers,registers+'globalThis.__zeroQuantAudit['+JSON.stringify(mode)+'].labels.push(scoringLabel);');
 if(mode==='retired'){
  // The multistep trainer resets this flag inside each step.
  assert.equal(source.split('unchanged=true;').length,2);source=source.replace('unchanged=true;','unchanged=false;');
  const shim='import * as actual from '+JSON.stringify(languageURL)+';export * from '+JSON.stringify(languageURL)+';'
   +'export async function forwardSelectedAsync(c,w,tokens,opts={}){const {targetStart=0,targetCount=tokens.length-targetStart,...options}=opts;'
   +'const result=await actual.forwardAsync(c,w,tokens,options);return {...result,positions:targetCount,'
   +'logits:result.logits===null?null:result.logits.slice(targetStart*258,(targetStart+targetCount)*258)};}';
  source=source.replace("import * as CausalLanguage from './RelationCloudCausalLanguage.js';",'import * as CausalLanguage from '+JSON.stringify(asURL(shim))+';');
 }
 source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,coreURL).href));
 return import(asURL(source));
}
try{
 const current=await quantizationCore('current'),retired=await quantizationCore('retired'),
  rows=[{group:'language',input:'abcdef',target:'gh'},{group:'arithmetic',input:'1+',target:'2'},
   {group:'language',input:'xyz',target:'å'}],validation=[{group:'state',input:'on',target:'off'}];
 for(const factorRank of [undefined,2]){
  const source=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
   {width:8,layers:1,heads:2,ffn:12,context:16,seed:42,...(factorRank===undefined?{}:{factorRank})})).model,
   original=plain(source),options={learningRate:1e-12,validationExamples:validation};
  globalThis.__zeroQuantAudit={current:{writes:0,labels:[]},retired:{writes:0,labels:[]}};
  const actual=await current.trainCausalKnowledgeAsync(source,rows,options),reference=await retired.trainCausalKnowledgeAsync(source,rows,options);
  for(const key of ['status','model','before','after','beforeLoss','afterLoss','validation','updates','examples','groups','gradNorm'])
   assert.deepEqual(actual[key],reference[key],key+' after a real update below the Int16 resolution');
  assert.equal(actual.updates,1);assert.equal(actual.model.language.steps,source.language.steps+1);assert.ok(actual.gradNorm>0);
  assert.deepEqual(actual.model.tensor,source.tensor,'all actual coefficient coordinates remain equal');
  assert.deepEqual(actual.after,actual.before);assert.equal(await C.assertCausalWorkDeltaAsync(source,actual.model),true);
  const audit=globalThis.__zeroQuantAudit;
  assert.equal(audit.current.writes,1,'unchanged coefficients are still written and verified geometrically');assert.equal(audit.retired.writes,1);
  assert.equal(audit.current.labels.filter(v=>v==='train-after').length,0);assert.equal(audit.retired.labels.filter(v=>v==='train-after').length,1);
  assert.equal(audit.current.labels.filter(v=>v==='validation-after').length,1,'held-out validation is never inferred from train equality');
  const unchangedScore=await C.scoreCausalKnowledgeAsync(source,rows);
  assert.ok(unchangedScore.virtualTransitions>0);
  assert.equal(reference.virtualTransitions-actual.virtualTransitions,unchangedScore.virtualTransitions,'skipped phases are not counted as performed work');
  const afterLoss=actual.after.groups.language.loss;actual.before.groups.language.loss+=1;
  assert.equal(actual.after.groups.language.loss,afterLoss,'reused public metrics have independent group records');
  audit.current.writes=0;
  await assert.rejects(current.trainCausalKnowledgeAsync(source,rows,{...options,shouldCancel:()=>audit.current.writes>0}),/GEOMETRIC_CANCELLED/);
  assert.equal(audit.current.writes,1);assert.equal(plain(source),original,'cancellation during verified coefficient writing cannot publish a private candidate');
 }
}finally{delete globalThis.__zeroQuantAudit;}
""")

    def test_selected_training_head_reduces_actual_output_and_loss_registers_without_changing_full_backward(self):
        self.run_js(FULL_HEAD_REFERENCE+r"""
globalThis.__trainingHeadAudit={compact:[],retired:[]};
async function tracedTrainingCore(mode,kernelURL=null){
 const coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
  registerURL=new URL('./RelationCloudGeometricRegisters.js',coreURL).href,
  asURL=source=>'data:text/javascript;base64,'+Buffer.from(source).toString('base64'),
  shim='import {createRegisterBridge as actual} from '+JSON.stringify(registerURL)+';'
   +'export function createRegisterBridge(options){const bridge=actual(options),entry={phases:[],stats:null};'
   +'globalThis.__trainingHeadAudit['+JSON.stringify(mode)+'].push(entry);return Object.freeze({...bridge,'
   +'*transition(phase,mode,state){const value=yield* bridge.transition(phase,mode,state);entry.phases.push({phase,mode,'
   +'logits:value.logits?.length,dy:value.dy?.length,finalRows:value.cache?.final?.y?.length});return value;},'
   +'close(){const result=bridge.close();entry.stats=bridge.stats();return result;}});}';
 let source=await readFile(coreURL,'utf8');
 source=source.replace("import {createRegisterBridge} from './RelationCloudGeometricRegisters.js';",'import {createRegisterBridge} from '+JSON.stringify(asURL(shim))+';');
 if(kernelURL)source=source.replace("import * as CausalLanguage from './RelationCloudCausalLanguage.js';",'import * as CausalLanguage from '+JSON.stringify(kernelURL)+';');
 source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,coreURL).href));
 return import(asURL(source));
}
try{
 const {moduleURL}=await retiredFullHeadKernel(),compact=await tracedTrainingCore('compact'),retired=await tracedTrainingCore('retired',moduleURL),
  examples=[{group:'language',input:'hej ',target:'å!'},{group:'arithmetic',input:'1+1=',target:'2'},
   {group:'logic',input:'and(1,0)=',target:'0'},{group:'geometry',input:'tri=',target:'3'},
   {group:'science',input:'H2O=',target:'vatten'},{group:'state',input:'on=',target:'off'}],
  validation=[{group:'language',input:'hej',target:'!'}];
 for(const shape of [{width:8},{width:8,factorRank:2},{width:16,factorRank:16}]){
  const source=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
   {layers:2,heads:2,ffn:24,context:16,seed:42,...shape})).model,original=plain(source);
  globalThis.__trainingHeadAudit={compact:[],retired:[]};
  const options={learningRate:.25,validationExamples:validation},actual=await compact.trainCausalKnowledgeAsync(source,examples,options),
   expected=await retired.trainCausalKnowledgeAsync(source,examples,options);
  for(const key of ['status','model','before','after','beforeLoss','afterLoss','validation','updates','examples','groups','gradNorm','virtualTransitions'])
   assert.deepEqual(actual[key],expected[key],key);
  const training=entries=>entries.find(entry=>entry.phases.some(p=>p.phase==='LOSS')),
   a=training(globalThis.__trainingHeadAudit.compact),b=training(globalThis.__trainingHeadAudit.retired),
   total=(entry,phase,mode,key)=>entry.phases.filter(p=>p.phase===phase&&p.mode===mode).reduce((sum,p)=>sum+(p[key]??0),0),
   bytes=text=>new TextEncoder().encode(text).length,selected=examples.reduce((n,row)=>n+bytes(row.target),0)*258,
   full=examples.reduce((n,row)=>n+bytes(row.input+row.target),0)*258;
  assert.ok(a&&b);assert.ok(selected<full);
  for(const [phase,mode,key] of [['OUTPUT','leave','logits'],['LOSS','enter','logits'],['LOSS','leave','dy']]){
   assert.equal(total(a,phase,mode,key),selected);assert.equal(total(b,phase,mode,key),full);
  }
  assert.deepEqual(a.phases.filter(p=>p.phase==='BACKWARD'&&p.mode==='enter').map(p=>p.finalRows),
   examples.map(row=>bytes(row.input+row.target)*shape.width),'full final RMS/backward tape preserves prefix derivatives');
  assert.deepEqual(a.phases.map(p=>[p.phase,p.mode]),b.phases.map(p=>[p.phase,p.mode]));
  assert.equal(a.stats.phaseCount,b.stats.phaseCount);assert.ok(a.stats.writtenHalfwords<b.stats.writtenHalfwords);
  assert.ok(a.stats.observedScalars<b.stats.observedScalars);
  assert.ok([...globalThis.__trainingHeadAudit.compact,...globalThis.__trainingHeadAudit.retired].every(entry=>
   entry.stats.closed&&entry.stats.registerBytes===0&&entry.stats.cacheBytes===0));
  assert.equal(actual.updates,1);assert.equal(await C.assertCausalWorkDeltaAsync(source,actual.model),true);assert.equal(plain(source),original);
 }
}finally{delete globalThis.__trainingHeadAudit;}
""")

    def test_factor_activation_preserves_answers_state_and_makes_both_factor_operands_trainable(self):
        self.run_js(r"""
const config={width:16,layers:2,heads:2,ffn:33,context:32},
 rows=[{group:'language',input:'hej',target:'!'}, {group:'arithmetic',input:'1+1=',target:'2'}];
let seed=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),{...config,seed:42})).model;
seed=(await C.trainCausalKnowledgeAsync(seed,rows)).model;
seed=(await C.upgradeCausalTensorAsync(seed)).model;
seed.language.knowledgeAnchors=Object.fromEntries(['language','arithmetic','logic','geometry','science','state'].map(name=>[name,9]));
const guest=C.attachGuest(seed,Uint8Array.of(0x73,0,0x10,0),{entry:0}),before=plain(guest),
 prior=await C.scoreCausalKnowledgeAsync(guest,rows),text=await C.generateCausalLanguageAsync(guest,'h',{maxTokens:2}),
 converted=await C.activateCausalFactorsAsync(guest),m=converted.model,info=C.describe(m),
 c={...config,factorRank:16},map=L.layout(c);
assert.equal(converted.status,'PASS');assert.equal(converted.beforeParameters,9424);assert.equal(converted.afterParameters,13008);
assert.equal(info.language.factorParameterCount,8800);assert.equal(info.language.effectiveParameterCount,9424);
assert.equal(info.language.factorRank,16);assert.equal(m.tensor.rank,2,'container rank is not the active projection rank');
assert.equal(info.tensor.reservedWeights,4194304**2);assert.equal(m.language.steps,guest.language.steps);
assert.deepEqual(m.language.knowledgeAnchors,guest.language.knowledgeAnchors);assert.equal(m.language.seed,guest.language.seed);
assert.deepEqual(C.inspect(m).words,C.inspect(guest).words);assert.deepEqual(m.memory,guest.memory);
const score=await C.scoreCausalKnowledgeAsync(m,rows),answer=await C.generateCausalLanguageAsync(m,'h',{maxTokens:2});
for(const key of ['loss','accuracy','examples','groups'])assert.deepEqual(score[key],prior[key]);
assert.deepEqual(answer.tokens,text.tokens);assert.equal(answer.text,text.text);
function weights(model){const h=Paged.prepareMemory(model.tensor.memory,G.observeGeometry(model.scene.geometry,model.scene.time).pose,{admitted:true});
 try{return Int16Array.from(Paged.read16Batch(h,Uint32Array.from({length:map.parameterCount},(_,i)=>2*(model.language.offset+i))));}
 finally{Paged.releaseMemory(h);}}
const old=weights(m),trained=await C.trainCausalKnowledgeAsync(m,rows,{learningRate:.5}),next=weights(trained.model),
 parts=map.blocks.flatMap(block=>['q','k','v','o','gate','up','down'].map(name=>block[name]));
assert.equal(trained.status,'PASS');assert.equal(trained.model.language.steps,m.language.steps+1);
assert.ok(parts.some(p=>next.subarray(p.leftOffset,p.rightOffset).some((value,i)=>value!==old[p.leftOffset+i])),'left factor is trained');
assert.ok(parts.some(p=>next.subarray(p.rightOffset,p.offset+p.length).some((value,i)=>value!==old[p.rightOffset+i])),'right factor is trained');
const part=map.blocks[0].up,index=m.language.offset+part.rightOffset,
 changed=C.writeTensorFactorTile(m,'left',{row:Math.floor(index/m.tensor.rank),column:index%m.tensor.rank,rows:1,columns:1},Int16Array.of(1536)),
 changedScore=await C.scoreCausalKnowledgeAsync(changed,rows);
assert.notEqual(changedScore.loss,score.loss,'actual factor coordinates affect the answer distribution');
const same=await C.activateCausalFactorsAsync(m);assert.equal(same.alreadyEnabled,true);assert.equal(plain(same.model),plain(m));
assert.equal(plain(guest),before);C.validateModel(trained.model);
""")

    def test_factor_activation_preserves_unrelated_tail_and_has_safe_capacity_cancel_budget_boundaries(self):
        self.run_js(r"""
const config={width:8,layers:1,heads:2,ffn:8,context:8},
 dense=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),config)).model,
 count=L.layout(config).parameterCount;
for(const source of [dense,(await C.upgradeCausalTensorAsync(dense)).model]){
 const broken=C.cloneModel(source),h=Paged.prepareMemory(broken.tensor.memory,G.observeGeometry(broken.scene.geometry,broken.scene.time).pose,{admitted:true});
 try{Paged.write16Batch(h,Uint32Array.of(2*(broken.language.offset+count)),Uint16Array.of(71));}finally{Paged.releaseMemory(h);}
 const before=plain(broken);await assert.rejects(C.activateCausalFactorsAsync(broken),/GEOMETRIC_LANGUAGE_FACTOR_OCCUPIED/);assert.equal(plain(broken),before);
 const original=plain(source);await assert.rejects(C.activateCausalFactorsAsync(source,{}, {shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
 await assert.rejects(C.activateCausalFactorsAsync(source,{rank:2}),/CAUSAL_FACTOR_EXACT_RANK_REQUIRED/);assert.equal(plain(source),original);
 const tiny=C.cloneModel(source);tiny.language.offset=tiny.tensor.rows*(tiny.tensor.rank??tiny.tensor.columns)-count;
 C.validateModel(tiny);await assert.rejects(C.activateCausalFactorsAsync(tiny),/GEOMETRIC_LANGUAGE_FACTOR_CAPACITY/);
}
const original=plain(dense),performanceBefore=globalThis.performance;let tick=0;
const wide=C.cloneModel(dense);Object.assign(wide.language,{width:512,heads:8,ffn:512});C.validateModel(wide);
const wideBefore=plain(wide);await assert.rejects(C.activateCausalFactorsAsync(wide),/GEOMETRIC_LANGUAGE_FACTOR_CAPACITY/);
assert.equal(plain(wide),wideBefore);
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{const result=await C.activateCausalFactorsAsync(dense,{}, {budgetMs:1});assert.equal(result.status,'BUDGET');assert.equal(result.model,null);}
finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:performanceBefore});}
assert.equal(plain(dense),original);
""")

    def test_compact_tensor_upgrade_preserves_real_decoder_and_guest_archive_state_exactly(self):
        self.run_js(r"""
const config={width:16,layers:2,heads:2,ffn:33,context:32},
 rows=[{group:'language',input:'hej',target:'!'}, {group:'arithmetic',input:'1+1=',target:'2'}];
const K=await import('./qml/components/engine/RelationCloudModelCodec.js');
let seed=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),{...config,seed:42})).model;
seed=(await C.trainCausalKnowledgeAsync(seed,rows)).model;
seed.language.knowledgeAnchors=Object.fromEntries(['language','arithmetic','logic','geometry','science','state'].map(name=>[name,9]));
const fileGuest=C.attachGuest(seed,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 fileWriter=Paged.prepareMemory(fileGuest.memory,G.observeGeometry(fileGuest.scene.geometry,fileGuest.scene.time).pose,{admitted:true});
try{Paged.write32(fileWriter,C.FILE_MEMORY_START,0x31534647);Paged.write32(fileWriter,C.FILE_MEMORY_START+4,1);
 Paged.write32(fileWriter,C.FILE_MEMORY_START+8196,0xdeadbeef);}finally{Paged.releaseMemory(fileWriter);}
const archived=C.detachGuest(fileGuest),guest=C.attachGuest(archived,Uint8Array.of(0x73,0,0x10,0),{entry:0});
function weights(m){const count=L.layout(config).parameterCount,
 h=Paged.prepareMemory(m.tensor.memory,G.observeGeometry(m.scene.geometry,m.scene.time).pose,{admitted:true});
 try{return Int16Array.from(Paged.read16Batch(h,Uint32Array.from({length:count},(_,i)=>2*(m.language.offset+i))));}
 finally{Paged.releaseMemory(h);}}
for(const source of [archived,guest]){
 const before=plain(source),originalWeights=weights(source),primary=C.inspect(source).words,
  priorScore=await C.scoreCausalKnowledgeAsync(source,rows),priorText=await C.generateCausalLanguageAsync(source,'h',{maxTokens:2}),
  priorTrain=await C.trainCausalKnowledgeAsync(source,rows),upgraded=await C.upgradeCausalTensorAsync(source),m=upgraded.model;
 assert.equal(upgraded.status,'PASS');assert.equal(upgraded.alreadyEnabled,false);assert.equal(upgraded.parameterCount,9424);
 assert.equal(upgraded.generatedEntries,17592186044416);assert.equal(upgraded.independentFactorWeights,16777216);
 assert.equal(m.tensor.memory.fixedCloud,source.tensor.memory.fixedCloud);assert.equal(m.language.offset,128);
 assert.equal(upgraded.afterCoordinateBytes,upgraded.beforeCoordinateBytes+4096);
 assert.deepEqual(weights(m),originalWeights);assert.deepEqual(C.inspect(m).words,primary);
 const unrelated=model=>{const out={...model};delete out.tensor;delete out.language;return out;},
  language=model=>{const out={...model.language};delete out.offset;return out;};
 assert.deepEqual(unrelated(m),unrelated(source));assert.deepEqual(language(m),language(source));
 const score=await C.scoreCausalKnowledgeAsync(m,rows),text=await C.generateCausalLanguageAsync(m,'h',{maxTokens:2}),
  trained=await C.trainCausalKnowledgeAsync(m,rows);
 for(const key of ['loss','accuracy','examples','groups'])assert.deepEqual(score[key],priorScore[key]);
 assert.deepEqual(text.tokens,priorText.tokens);assert.equal(text.text,priorText.text);
 for(const key of ['before','after','gradNorm','beforeLoss','afterLoss'])assert.deepEqual(trained[key],priorTrain[key]);
 assert.deepEqual(weights(trained.model),weights(priorTrain.model));assert.equal(m.language.steps,source.language.steps);
 // The sparse right basis makes actual decoder coefficients visible in W,
 // rather than displaying a large all-zero logical matrix as learned values.
 const generated=C.readTensorTile(m,{row:64,column:0,rows:originalWeights.length/2,columns:2});
 assert.deepEqual(generated,Float64Array.from(originalWeights,value=>value*1024));
 assert.equal(C.readTensorTile(m,{row:64,column:4194303,rows:1,columns:1})[0],0);
 const beforePacked=await K.packModel(source,{label:'Owned exact compact upgrade'}),
  packed=await K.packModel(m,{label:'Owned exact compact upgrade'}),loaded=await K.unpackModel(packed.bytes);
 assert.deepEqual(loaded.model,m);assert.ok(packed.modelBytes<=beforePacked.modelBytes+8192);
 assert.ok(packed.byteLength<=beforePacked.byteLength+8192);
 assert.equal(plain(source),before);C.validateModel(m);
}
""")

    def test_compact_upgrade_rejects_occupied_general_data_including_odd_boundary_neighbours(self):
        self.run_js(r"""
const config={width:8,layers:1,heads:2,ffn:8,context:8},base=(await C.enableCausalLanguageAsync(
 C.createModel(installation(128),vocab,{hidden:5,seed:42}),{...config,seed:42})).model,
 count=L.layout(config).parameterCount,weights=C.readTensorTile(base,{row:0,column:0,rows:1,columns:count}),cases=[];
cases.push(C.writeTensorTile(base,{row:0,column:count+3,rows:1,columns:1},Int16Array.of(71)));
cases.push(C.writeTensorTile(base,{row:100,column:99,rows:1,columns:1},Int16Array.of(-79)));
for(const side of ['left','right']){
 const shifted=C.cloneModel(base);shifted.language.offset=1;
 const payload=new Int16Array(count+2);payload.set(weights,1);payload[side==='left'?0:count+1]=81;
 cases.push(C.writeTensorTile(shifted,{row:0,column:0,rows:1,columns:payload.length},payload));
}
for(const source of cases){const before=plain(source);
 await assert.rejects(C.upgradeCausalTensorAsync(source),/GEOMETRIC_TENSOR_REGION_OCCUPIED/);
 assert.equal(plain(source),before);C.validateModel(source);
}
""")

    def test_compact_upgrade_is_owned_idempotent_and_cancellable_without_parameter_inflation(self):
        self.run_js(r"""
const base=(await C.enableCausalLanguageAsync(C.attachTensor(C.createModel(installation(128),vocab,{hidden:5,seed:42}),{cloud:7}),
 {width:8,layers:1,heads:2,ffn:8,context:8,seed:42})).model,before=plain(base),upgraded=await C.upgradeCausalTensorAsync(base),
 model=upgraded.model,same=await C.upgradeCausalTensorAsync(model);
assert.equal(model.tensor.memory.fixedCloud,7);assert.equal(same.alreadyEnabled,true);assert.equal(plain(same.model),plain(model));
assert.notEqual(same.model.tensor.memory.pages[0].cells.buffer,model.tensor.memory.pages[0].cells.buffer);
assert.equal(model.language.steps,base.language.steps);assert.equal(model.language.seed,base.language.seed);
for(const settings of [{rank:0},{rows:4194305},{rank:33},{rows:1},{columns:1},{cloud:4}])
 await assert.rejects(C.upgradeCausalTensorAsync(model,settings));
await assert.rejects(C.upgradeCausalTensorAsync(base,{}, {shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
let calls=0;await assert.rejects(C.upgradeCausalTensorAsync(base,{}, {shouldCancel:()=>++calls>10}),/GEOMETRIC_CANCELLED/);
const originalPerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{const result=await C.upgradeCausalTensorAsync(base,{}, {budgetMs:1});
 assert.equal(result.status,'BUDGET');assert.equal(result.model,null);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:originalPerformance});}
assert.equal(plain(base),before);C.validateModel(base);
""")

    def test_geometric_training_matches_kernel_and_preserves_existing_neural_words(self):
        self.run_js(r"""
const source=C.createModel(installation(128),vocab,{hidden:5,seed:42}),before=plain(source),
 enabled=await C.enableCausalLanguageAsync(source),m=enabled.model,info=C.describe(m),
 config=Object.fromEntries(['width','layers','heads','ffn','context'].map(key=>[key,m.language[key]])),
 tile={row:0,column:0,rows:1,columns:enabled.parameterCount},w=C.readTensorTile(m,tile),
 text='hej',ids=Uint16Array.of(L.BOS,104,101,106,L.EOS),expected=L.trainStep(config,w,ids,{learningRate:.1}),
 trained=await C.trainCausalLanguageAsync(m,text,{steps:1,learningRate:.1});
assert.equal(plain(source),before);assert.equal(enabled.status,'PASS');assert.equal(enabled.parameterCount,6736);
assert.equal(info.tensor.reservedWeights,144000000);assert.equal(info.language.trained,false);
assert.equal(trained.status,'PASS');assert.deepEqual(C.readTensorTile(trained.model,tile),expected.weights);
assert.equal(trained.beforeLoss,expected.loss);assert.ok(trained.afterLoss<trained.beforeLoss);
assert.equal(trained.model.language.steps,1);assert.equal(m.language.steps,0);
assert.deepEqual(C.inspect(trained.model).words,C.inspect(source).words);
const generated=await C.generateCausalLanguageAsync(trained.model,'h',{maxTokens:3});
assert.equal(generated.status,'PASS');assert.ok(generated.generatedTokens<=3);
const a=await C.scoreCausalLanguageAsync(m,'annan separat text'),b=await C.scoreCausalLanguageAsync(m,'annan separat text');
assert.equal(a.loss,b.loss);assert.ok(Number.isFinite(a.loss));
const multi=await C.trainCausalLanguageAsync(m,'hej hej hej hej hej hej hej hej hej hej',{steps:2});
assert.equal(multi.model.language.steps,2);assert.ok(Number.isFinite(multi.beforeLoss)&&Number.isFinite(multi.afterLoss));
""")

    def test_gradient_leaves_reduce_to_the_exact_serial_update_for_dense_and_factor_coordinates(self):
        self.run_js(r"""
const config={width:8,layers:1,heads:2,ffn:8,context:16},
 rows=[{group:'language',input:'a',target:'bc'},{group:'arithmetic',input:'1+',target:'2'},
  {group:'language',input:'x',target:'yz'}],validation=[{group:'state',input:'on',target:'off'}];
const dense=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),{...config,seed:42})).model,
 factored=(await C.activateCausalFactorsAsync((await C.upgradeCausalTensorAsync(dense)).model)).model;
for(const model of [dense,factored]){
 const original=plain(model),leaves=await Promise.all(rows.map(row=>C.gradientCausalKnowledgeAsync(model,row))),
  shards=leaves.map(({example,gradients,loss,answerLoss,accuracy,group})=>({example,gradients,loss,answerLoss,accuracy,group})),
  options={learningRate:.25,validationExamples:validation},serial=await C.trainCausalKnowledgeAsync(model,rows,options),
  applied=await C.applyCausalKnowledgeGradientsAsync(model,rows,shards,options);
 for(let index=0;index<leaves.length;index++){
  const leaf=leaves[index];assert.deepEqual(Object.keys(leaf).sort(),
   ['status','gradients','loss','answerLoss','accuracy','group','example','virtualTransitions','cpuMs'].sort());
  assert.equal(leaf.status,'PASS');assert.equal(Object.hasOwn(leaf,'model'),false);
  assert.deepEqual(leaf.example,rows[index]);assert.notEqual(leaf.example,rows[index]);assert.ok(leaf.gradients instanceof Float64Array);
  assert.ok(leaf.virtualTransitions>0);assert.ok(Number.isFinite(leaf.cpuMs));
 }
 assert.equal(applied.status,'PASS');assert.equal(applied.updates,1);assert.equal(applied.model.language.steps,model.language.steps+1);
 for(const key of ['model','updates','examples','groups','beforeLoss','afterLoss','before','after','validation','gradNorm'])
  assert.deepEqual(applied[key],serial[key],key+' must match the one serial macro-balanced update exactly');
 assert.ok(applied.virtualTransitions>0);assert.ok(applied.virtualTransitions<serial.virtualTransitions,
  'apply skips the already performed derivative phases rather than repeating them');
 assert.equal(plain(model),original);assert.deepEqual(C.inspect(applied.model).words,C.inspect(model).words);
 C.validateModel(applied.model);
}
""")

    def test_gradient_packets_capture_rows_arrays_and_validation_before_the_first_callback(self):
        self.run_js(r"""
const model=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 {width:8,layers:1,heads:2,ffn:8,context:16})).model,original=plain(model),
 row={group:'language',input:'a',target:'bc'},expected=await C.gradientCausalKnowledgeAsync(model,row);
const input={...row};let leafCalls=0;
const owned=await C.gradientCausalKnowledgeAsync(model,input,{shouldCancel:()=>{
 leafCalls++;input.input='changed';input.target='z';return false;}});
assert.ok(leafCalls>0);assert.deepEqual(owned.example,row);assert.deepEqual(owned.gradients,expected.gradients);
const rows=[{...row}],validation=[{group:'state',input:'on',target:'off'}],
 shard={example:{...row},gradients:expected.gradients.slice(),loss:expected.loss,answerLoss:expected.answerLoss,
  accuracy:expected.accuracy,group:expected.group},
 serial=await C.trainCausalKnowledgeAsync(model,[row],{validationExamples:validation});let applyCalls=0;
const result=await C.applyCausalKnowledgeGradientsAsync(model,rows,[shard],{validationExamples:validation,shouldCancel:()=>{
 applyCalls++;rows[0].target='bad';shard.example.input='bad';shard.gradients.fill(NaN);shard.loss=NaN;validation[0].target='bad';return false;}});
assert.ok(applyCalls>0);assert.deepEqual(result.model,serial.model);assert.deepEqual(result.before,serial.before);
assert.deepEqual(result.after,serial.after);assert.deepEqual(result.validation,serial.validation);assert.equal(plain(model),original);
""")

    def test_gradient_packets_reject_wrong_rows_shapes_and_total_bytes_before_callbacks(self):
        self.run_js(r"""
const model=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 {width:8,layers:1,heads:2,ffn:8,context:16})).model,
 rows=[{group:'language',input:'a',target:'bc'},{group:'language',input:'x',target:'yz'}],original=plain(model),
 leaves=await Promise.all(rows.map(row=>C.gradientCausalKnowledgeAsync(model,row))),
 fresh=()=>leaves.map(({example,gradients,loss,answerLoss,accuracy,group})=>
  ({example:{...example},gradients:gradients.slice(),loss,answerLoss,accuracy,group}));
const bad=[];let values=fresh();bad.push(values.reverse());values=fresh();values[1].example.target='other';bad.push(values);
values=fresh();values[0].group='state';bad.push(values);values=fresh();values[0].status='PASS';bad.push(values);
values=fresh();delete values[0].answerLoss;bad.push(values);values=fresh();values[0].loss=NaN;bad.push(values);
values=fresh();values[0].answerLoss=-1;bad.push(values);values=fresh();values[0].accuracy=.5;bad.push(values);
values=fresh();values[0].gradients[0]=NaN;bad.push(values);
values=fresh();values[0].gradients=new Float32Array(values[0].gradients.length);bad.push(values);
values=fresh();values[0].gradients=new Float64Array(values[0].gradients.length+1).subarray(1);bad.push(values);
if(typeof SharedArrayBuffer==='function'){
 values=fresh();values[0].gradients=new Float64Array(new SharedArrayBuffer(values[0].gradients.byteLength));bad.push(values);
}
for(const packet of bad){let calls=0;
 await assert.rejects(C.applyCausalKnowledgeGradientsAsync(model,rows,packet,{shouldCancel:()=>{calls++;return false;}}),
  /GEOMETRIC_KNOWLEDGE_GRADIENT/);assert.equal(calls,0,'invalid receipt rejected before callbacks');
}
await assert.rejects(C.applyCausalKnowledgeGradientsAsync(model,rows,undefined),/GEOMETRIC_KNOWLEDGE_GRADIENTS_INVALID/);
const wide=C.cloneModel(model);Object.assign(wide.language,{width:128,heads:8,ffn:128});C.validateModel(wide);
const count=L.layout({width:128,layers:1,heads:8,ffn:128,context:16}).parameterCount,
 gradient=new Float64Array(count),wideRows=Array.from({length:32},()=>({...rows[0]})),
 wideShards=wideRows.map(example=>({example,gradients:gradient,loss:1,answerLoss:1,accuracy:0,group:example.group}));
assert.ok(gradient.byteLength*32>C.MAX_CAUSAL_GRADIENT_BYTES);let calls=0;
await assert.rejects(C.applyCausalKnowledgeGradientsAsync(wide,wideRows,wideShards,{shouldCancel:()=>{calls++;return false;}}),
 /GEOMETRIC_KNOWLEDGE_GRADIENT_BUDGET/);assert.equal(calls,0);assert.equal(plain(model),original);
""")

    def test_gradient_work_reads_actual_coordinate_weights_and_preserves_source_on_cancel_or_budget(self):
        self.run_js(r"""
const config={width:8,layers:1,heads:2,ffn:8,context:16},
 model=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),config)).model,
 row={group:'language',input:'a',target:'bc'},original=plain(model),map=L.layout(config),
 base=await C.gradientCausalKnowledgeAsync(model,row),changed=C.writeTensorTile(model,
  {row:0,column:model.language.offset+map.embedding.offset+98*config.width,rows:1,columns:1},Int16Array.of(1536)),
 next=await C.gradientCausalKnowledgeAsync(changed,row);
assert.notDeepEqual(next.gradients,base.gradients,'actual learned coordinate cells determine derivative values');
assert.notEqual(next.loss,base.loss);assert.equal(plain(model),original);
const shard={example:base.example,gradients:base.gradients,loss:base.loss,answerLoss:base.answerLoss,accuracy:base.accuracy,group:base.group};
for(const action of [options=>C.gradientCausalKnowledgeAsync(model,row,options),
 options=>C.applyCausalKnowledgeGradientsAsync(model,[row],[shard],options)]){
 await assert.rejects(action({shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
 let calls=0;await assert.rejects(action({shouldCancel:()=>++calls>40}),/GEOMETRIC_CANCELLED/);
 const previousPerformance=globalThis.performance;let tick=0;
 Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
 try{const budget=await action({budgetMs:1});assert.equal(budget.status,'BUDGET');
  if(Object.hasOwn(budget,'gradients'))assert.deepEqual(budget,{status:'BUDGET',gradients:null});
  else{assert.equal(budget.model,null);assert.equal(budget.updates,0);}
 }finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:previousPerformance});}
 assert.equal(plain(model),original);C.validateModel(model);
}
""")

    def test_causal_clone_captures_tensor_once_before_callbacks_without_changing_snapshot_or_cancel_contract(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 pagedURL=new URL('./RelationCloudPagedGeometry.js',url).href,
 shim='import * as actual from '+JSON.stringify(pagedURL)+';export * from '+JSON.stringify(pagedURL)+';'
  +'export function cloneMemory(...args){globalThis.__causalEarlyCopies++;return actual.cloneMemory(...args);}',
 shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
let text=await readFile(url,'utf8');text=text.replace("import * as Paged from './RelationCloudPagedGeometry.js';",'import * as Paged from '+JSON.stringify(shimURL)+';')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const actual=await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64'));
globalThis.__causalEarlyCopies=0;
try{
 for(const factorRank of [undefined,2]){
  const source=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
   {width:8,layers:1,heads:2,ffn:8,context:16,...(factorRank===undefined?{}:{factorRank})})).model,
   expected=structuredClone(source);let calls=0;
  globalThis.__causalEarlyCopies=0;
  const copied=await actual.cloneModelAsync(source,{shouldCancel:()=>{
   if(++calls===2){source.tensor.memory.pages[0].cells.fill(0);source.scene.geometry.centers.fill(0);source.language.steps=99;}
   return false;
  }});
  assert.ok(calls>=2);assert.equal(globalThis.__causalEarlyCopies,0,'the matrix observer already captures this complete owned snapshot');
  assert.deepEqual(copied,expected);assert.notEqual(copied.tensor.memory.pages[0].cells.buffer,source.tensor.memory.pages[0].cells.buffer);
  C.validateModel(copied);const before=plain(copied);
  await assert.rejects(actual.cloneModelAsync(copied,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
  let mid=0;await assert.rejects(actual.cloneModelAsync(copied,{shouldCancel:()=>++mid>2}),/GEOMETRIC_CANCELLED/);
  assert.equal(plain(copied),before);
 }
}finally{delete globalThis.__causalEarlyCopies;}
""")

    def test_causal_clone_keeps_early_tensor_ownership_when_guest_or_archive_admission_intervenes(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 pagedURL=new URL('./RelationCloudPagedGeometry.js',url).href,
 shim='import * as actual from '+JSON.stringify(pagedURL)+';export * from '+JSON.stringify(pagedURL)+';'
  +'export function cloneMemory(...args){globalThis.__causalEarlyCopies++;return actual.cloneMemory(...args);}',
 shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
let text=await readFile(url,'utf8');text=text.replace("import * as Paged from './RelationCloudPagedGeometry.js';",'import * as Paged from '+JSON.stringify(shimURL)+';')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const actual=await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64')),
 base=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
  {width:8,layers:1,heads:2,ffn:8,context:16,factorRank:2})).model,
 guest=C.attachGuest(base,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 h=Paged.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
try{Paged.write32(h,C.FILE_MEMORY_START,0x31534647);Paged.write32(h,C.FILE_MEMORY_START+4,1);}finally{Paged.releaseMemory(h);}
const archive=C.detachGuest(guest);globalThis.__causalEarlyCopies=0;
try{
 for(const source of [guest,archive]){
  const expected=structuredClone(source);let calls=0;globalThis.__causalEarlyCopies=0;
  const copied=await actual.cloneModelAsync(source,{shouldCancel:()=>{
   if(++calls===2)source.tensor.memory.pages[0].cells.fill(0);return false;
  }});
  assert.ok(calls>=2);assert.equal(globalThis.__causalEarlyCopies,1,'other admission can yield, so the first tensor capture remains compulsory');
  assert.deepEqual(copied,expected);C.validateModel(copied);
 }
}finally{delete globalThis.__causalEarlyCopies;}
""")

    def test_factor_bank_coexists_without_overwriting_other_weights_or_guest_state(self):
        self.run_js(r"""
const base=C.enableFactorLearning(C.createModel(installation(128),vocab,{hidden:5,seed:42})),
 existing=C.writeTensorFactorTile(base,'left',{row:400,column:0,rows:1,columns:1},Int16Array.of(71)),
 enabled=(await C.enableCausalLanguageAsync(existing)).model;
assert.equal(enabled.language.offset,8192);
assert.deepEqual(C.inspect(existing).words,C.inspect(enabled).words);
assert.deepEqual(C.readTensorFactorTile(enabled,'left',{row:400,column:0,rows:1,columns:1}),Int16Array.of(71));
const languageTensor=plain(enabled.tensor),mlp=await C.trainAsync(enabled,data(),{steps:1,validationExecution:'sequential'});
assert.equal(C.assertTensorLearningDelta(enabled,mlp.model),true);assert.deepEqual(mlp.model.language,enabled.language);
assert.notEqual(plain(mlp.model.tensor),languageTensor);
const generatedBefore=await C.generateCausalLanguageAsync(enabled,'a',{maxTokens:3}),
 generatedAfter=await C.generateCausalLanguageAsync(mlp.model,'a',{maxTokens:3});
assert.deepEqual(generatedBefore.tokens,generatedAfter.tokens);
const guest=C.attachGuest(enabled,Uint8Array.of(0x73,0,0x10,0),{entry:0}),closed=C.detachGuest(guest);
closed.language.steps++;assert.equal(guest.language.steps,0);assert.equal(enabled.language.steps,0);
const resized=C.resizeScene(enabled,installation(144,.7));resized.language.steps++;assert.equal(enabled.language.steps,0);
""")

    def test_cancel_budget_and_region_rejection_leave_the_source_whole(self):
        self.run_js(r"""
const base=C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 occupied=C.writeTensorTile(C.attachTensor(base),{row:0,column:17,rows:1,columns:1},Int16Array.of(71)),occupiedBefore=plain(occupied);
await assert.rejects(C.enableCausalLanguageAsync(occupied),/REGION_OCCUPIED/);assert.equal(plain(occupied),occupiedBefore);
await assert.rejects(C.enableCausalLanguageAsync(base,{width:1024,layers:12,heads:16,ffn:2496,context:256}),/EXECUTION_LIMIT/);
const model=(await C.enableCausalLanguageAsync(base)).model,before=plain(model);let calls=0;
await assert.rejects(C.trainCausalLanguageAsync(model,'hej hej hej',{shouldCancel:()=>++calls>40}),/GEOMETRIC_CANCELLED/);
assert.equal(plain(model),before);
const actualPerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{const result=await C.trainCausalLanguageAsync(model,'hej',{budgetMs:1});
 assert.equal(result.status,'BUDGET');assert.equal(result.model,null);assert.equal(result.updates,0);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:actualPerformance});}
assert.equal(plain(model),before);
const overlap=C.cloneModel(model);overlap.language.offset=144000000-6735;
assert.throws(()=>C.validateModel(overlap),/GEOMETRIC_LANGUAGE_INVALID/);
""")


@unittest.skipUnless(wb_fixture.NODE, 'Installed Node required')
class RelationCloudCausalWorkbenchTests(unittest.TestCase):
    def run_js(self, source):
        return wb_fixture.RelationCloudGeometricWorkbenchTests.run_js(self, source)

    def test_decoder_uses_same_checkpoint_material_and_existing_text_probe(self):
        self.run_js(r"""
const h=await ready(),original=C.inspect(h.wb.api.model()).words;
const enabled=await h.wb.api.enableLanguage();assert.equal(enabled.status,'PASS');
assert.equal(h.wb.status().language.parameterCount,6736);assert.equal(h.files.size,1);
assert.deepEqual(C.inspect(h.wb.api.model()).words,original);
await h.wb.api.addMaterial('Hej. Solen värmer jorden och vatten kan frysa.');
const answer=await h.wb.api.predict('hej');assert.equal(answer.status,'PASS');assert.equal(typeof answer.answer,'string');
assert.ok(h.elements.get('geom-answer').textContent.includes('egen transformer'));
assert.equal(h.files.size,1);const saved=h.wb.api.model(),reopened=await ready({files:h.files});
assert.deepEqual(reopened.wb.api.model(),saved);assert.equal(reopened.wb.api.session().materials.length,1);
assert.equal(reopened.wb.status().language.steps,0);h.wb.cancel('TEST_DONE');reopened.wb.cancel('TEST_DONE');
""")

    def test_start_initializes_decoder_without_a_new_mode_and_trains_with_holdout(self):
        self.run_js(r"""
const h=await ready();await h.wb.api.addMaterial('En katt är ett djur. Två plus två är fyra.');
const result=await h.wb.api.start({causalLanguage:true,steps:1,maxPasses:1});
assert.equal(result.status,'PASS');assert.equal(h.wb.status().language.parameterCount,8528);assert.equal(h.wb.status().language.factorRank,16);
assert.equal(h.wb.status().service.languageTrials,1);
assert.ok(Number.isFinite(h.wb.status().service.languageValidationLoss));
assert.equal(h.files.size,1);assert.equal(h.wb.status().machine.live,false);
assert.equal(h.wb.status().omni.saveUncertain,false);
const O2=await import('./qml/components/engine/RelationCloudOmni.js'),session=h.wb.api.session(),
 train=O2.languageCorpus(session),validation=O2.languageCorpus(session,{split:'validation'});
assert.ok(train.includes('en katt är ett djur.'));assert.ok(!validation.includes('en katt är ett djur.'));
assert.ok(new TextEncoder().encode(train).length<=8192);assert.notEqual(train,validation);
console.log(JSON.stringify({scope:'Node RAM-only same-checkpoint lifecycle, one bounded decoder trial; no Main/GPU or general-language benchmark',
 language:h.wb.status().language,validation:h.wb.status().service.languageValidationLoss,accepted:h.wb.status().service.languageAccepted}));
h.wb.cancel('TEST_DONE');
""")

    def test_live_text_query_and_unicode_material_keep_the_same_machine_running(self):
        self.run_js(r"""
globalThis.__knowledgeBatches=[];
const factory=await controlledFactory('throw Error("LEGACY_LEARNER_MUST_NOT_RUN");',skipGrowth,null,
 `export async function trainCausalKnowledgeAsync(...args){
  globalThis.__knowledgeBatches.push(structuredClone(args[1]));
  await new Promise(resolve=>{const check=()=>args[2].shouldCancel()?resolve():setTimeout(check,0);check();});
  throw Error('GEOMETRIC_CANCELLED');
 }`),h=await ready({factory});
await h.wb.api.enableLanguage();
await h.wb.api.addMaterial('日本語の文章と数学の関係を学びます。');
assert.ok(h.wb.api.session().materials.at(-1).value.includes('日本語'));
const execution=h.wb.api.start({steps:1});
await until(()=>globalThis.__knowledgeBatches.length===1);
assert.deepEqual(new Set(globalThis.__knowledgeBatches[0].map(row=>row.group)),new Set([...O.CAUSAL_KNOWLEDGE_DOMAINS,'replay']));
assert.ok(globalThis.__knowledgeBatches[0].some(row=>row.group==='replay'&&/[^\x00-\x7f]/u.test(row.input+row.target)));
const queued=await h.wb.api.predict('日本語');assert.equal(queued.status,'QUEUED');
await until(()=>h.operations.some(event=>event.kind==='geometric-language-generate'));
await until(()=>globalThis.__knowledgeBatches.length>=2);
assert.equal(h.wb.status().machine.live,true);assert.equal(h.wb.status().machine.queryPending,false);
assert.equal(h.wb.status().omni.saveUncertain,false);
h.wb.api.pause();await execution;assert.equal(h.wb.status().machine.live,false);
const saved=h.wb.api.model(),reopened=await ready({files:h.files});assert.deepEqual(reopened.wb.api.model(),saved);
assert.ok(reopened.wb.api.session().materials.at(-1).value.includes('日本語'));
h.wb.cancel('TEST_DONE');reopened.wb.cancel('TEST_DONE');delete globalThis.__knowledgeBatches;
""")

    def test_pause_during_decoder_training_does_not_publish_a_partial_candidate(self):
        self.run_js(r"""
let h,started=false;
const factory=await controlledFactory('return await core.trainAsync(...args);',skipGrowth,null,
 `export async function trainCausalKnowledgeAsync(...args){globalThis.__duringLanguage();return await core.trainCausalKnowledgeAsync(...args);}`);
h=await ready({factory});await h.wb.api.enableLanguage();const source=h.wb.api.model();
globalThis.__duringLanguage=()=>{started=true;h.wb.api.pause();};
try{
 const result=await h.wb.api.start({steps:1,maxPasses:1});assert.equal(result.status,'PASS');assert.equal(started,true);
 assert.equal(h.wb.status().language.steps,source.language.steps);assert.equal(h.wb.status().omni.saveUncertain,false);
 assert.equal(h.wb.status().machine.live,false);
 const reopened=await ready({files:h.files});assert.deepEqual(reopened.wb.api.model(),h.wb.api.model());reopened.wb.cancel('TEST_DONE');
}finally{delete globalThis.__duringLanguage;h.wb.cancel('TEST_DONE');}
""")

    def test_finite_budget_expires_normally_during_decoder_work(self):
        self.run_js(r"""
let time=0;
const factory=await controlledFactory('return await core.trainAsync(...args);',skipGrowth,null,
 `export async function trainCausalKnowledgeAsync(...args){globalThis.__expireLanguage();return await core.trainCausalKnowledgeAsync(...args);}`),
 h=await ready({factory,now:()=>time});await h.wb.api.enableLanguage();
globalThis.__expireLanguage=()=>{time=2000;};
try{
 const result=await h.wb.api.start({steps:1,maxPasses:1,budgetSeconds:1});
 assert.equal(result.status,'PASS');assert.equal(h.wb.status().omni.saveUncertain,false);
 assert.equal(h.wb.status().machine.live,false);assert.equal(h.wb.status().language.steps,0);
}finally{delete globalThis.__expireLanguage;h.wb.cancel('TEST_DONE');}
""")

