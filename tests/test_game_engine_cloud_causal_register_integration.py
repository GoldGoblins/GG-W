"""Real packed-coordinate registers drive the causal kernel and live workbench.

Tiny Node/RAM cases reuse the existing owned ArtifactBudget fixtures. These
checks exercise actual Paged observation and arithmetic, not GPU rendering or
the loaded application. Diagnostic coordinate mutation is confined to a private
operation snapshot and is never applied to a retained/user model.
"""
import unittest

from tests import test_game_engine_cloud_geometric_computer as core_fixture
from tests import test_game_engine_cloud_geometric_workbench as wb_fixture


CORE = r"""
const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js'),
 R=await import('./qml/components/engine/RelationCloudGeometricRegisters.js');
const small=L.config({width:8,layers:1,heads:2,ffn:8,context:8}),
 sequence=Uint16Array.of(L.BOS,97,98,L.EOS),
 examples=[{group:'language',input:'a',target:'b'},
  {group:'arithmetic',input:'1',target:'2'}];
const run=iterator=>{let next;do{next=iterator.next();}while(!next.done);return next.value;};
async function tiny(){return (await C.enableCausalLanguageAsync(
 C.createModel(installation(128),vocab,{hidden:5,seed:42}),{...small,seed:42})).model;}
function weightTile(model){return {row:0,column:model.language.offset,rows:1,columns:L.layout(small).parameterCount};}
function registers(model,onPhase=undefined){
 const owned=C.cloneModel(model),memory=owned.tensor.memory,initial=memory.pages,
  original=initial.map(page=>page.cells.slice()),pose=G.observeGeometry(owned.scene.geometry,owned.scene.time).pose,
  bridge=R.createRegisterBridge({memory,pose,weightOffset:owned.language.offset,
   weightCount:L.layout(small).parameterCount,onPhase});
 return {owned,memory,initial,original,pose,bridge,
  close(){bridge.close();assert.equal(memory.pages,initial);assert.equal(bridge.stats().registerBytes,0);
   assert.equal(bridge.stats().cacheBytes,0);assert.equal(bridge.stats().borrowedPages,0);
   assert.deepEqual(memory.pages.map(page=>page.cells),original);}};
}
function checkedSample(event,source){
 assert.equal(event.verified,true);assert.equal(event.source,'geometric-registers');
 assert.ok(['EMBED','ATTENTION','FFN','OUTPUT','LOSS','BACKWARD','ACCUMULATE','DOMAIN','BALANCE','UPDATE'].includes(event.phase));
 const sample=event.registerSample,n=sample.addresses.length;
 assert.ok(n>=0&&n<=256);assert.ok(sample.positions instanceof Float32Array);
 assert.ok(sample.addresses instanceof Uint32Array&&sample.clouds instanceof Uint8Array);
 assert.equal(sample.positions.length,n*3);assert.equal(sample.clouds.length,n);
 for(const array of [sample.positions,sample.addresses,sample.clouds]){
  assert.equal(array.byteOffset,0);assert.equal(array.buffer.byteLength,array.byteLength);
  assert.ok(array.buffer instanceof ArrayBuffer);
 }
 assert.ok(sample.positions.every(Number.isFinite));
 for(let i=0;i<n;i++){
  const page=Math.floor(sample.addresses[i]/Paged.PAGE_BYTES);
  assert.equal(sample.clouds[i],page%9);
  assert.ok(!source.tensor.memory.pages.some(original=>original.index===page));
 }
 assert.ok(sample.addresses.every(address=>address%4===0));
 assert.ok(Number.isSafeInteger(event.registerBytes)&&event.registerBytes>=0);
 assert.ok(Number.isSafeInteger(event.observedScalars)&&event.observedScalars>0);
 assert.ok(Number.isSafeInteger(event.virtualTransitions)&&event.virtualTransitions>0);
 assert.equal(event.scene.time,source.scene.time);assert.notEqual(event.scene,source.scene);
 assert.equal(event.scene.geometry.clouds,9);
 assert.deepEqual(event.scene.geometry.localPositions,source.scene.geometry.localPositions);
 assert.equal(event.updates,0,'A register observation is a trial until checkpoint acknowledgement');
}
async function trackedCore(){
 // Import the real Core with a transparent constructor witness. The actual
 // register bridge, coordinate decoder and every transition remain unchanged.
 const url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
  registerURL=new URL('./RelationCloudGeometricRegisters.js',url).href,
  shim='import {createRegisterBridge as actual} from '+JSON.stringify(registerURL)+';'
   +'export function createRegisterBridge(options){const initial=options.memory.pages,'
   +'pages=initial.map(page=>page.cells.slice()),bridge=actual(options);'
   +'globalThis.__causalRegisterBridges.push({bridge,memory:options.memory,initial,pages});return bridge;}',
  shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64');
 let source=await readFile(url,'utf8');
 const anchor="import {createRegisterBridge} from './RelationCloudGeometricRegisters.js';";
 assert.ok(source.includes(anchor));source=source.replace(anchor,'import {createRegisterBridge} from '+JSON.stringify(shimURL)+';')
  .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
 return import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
}
"""


@unittest.skipUnless(core_fixture.NODE, 'Installed Node required')
class RelationCloudCausalRegisterIntegrationCoreTests(unittest.TestCase):
    def run_js(self, source):
        return core_fixture.RelationCloudGeometricComputerTests.run_js(
            self, CORE+source, timeout=50)

    def test_renderer_accepts_real_domain_balance_samples_and_rejects_unknown_phases(self):
        self.run_js(r"""
const text=await readFile('./qml/components/engine/RelationCloud.js','utf8'),
 start=text.indexOf('        function geometricMemorySample('),
 end=text.indexOf('        function installGeometricScene(',start);
assert.ok(start>0&&end>start);
const validate=new Function(text.slice(start,end)+';return geometricMemorySample;')(),
 model=await tiny(),source=plain(model),events=[],performanceBefore=globalThis.performance;
let publicationOffset=0;
// Advance only the functional publication clock after each observed phase so
// this tiny fixture exercises every real phase, regardless of machine speed.
// This controlled clock is never used as performance evidence.
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>performanceBefore.now()+publicationOffset}});
try{
 const result=await C.trainCausalKnowledgeAsync(model,examples,{learningRate:.1,gradientStrategy:'domain-minnorm',budgetMs:0,geometryHz:120,
  onGeometryPhase:event=>{publicationOffset+=20;checkedSample(event,model);events.push(event);}});
 assert.equal(result.status,'PASS');
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:performanceBefore});}
for(const phase of ['DOMAIN','BALANCE']){
 const event=events.find(value=>value.phase===phase);assert.ok(event,'The real coordinate bridge must publish '+phase);
 const sample=validate(event);assert.equal(sample.source,'geometric-registers');
 for(const name of ['positions','addresses','clouds']){
  assert.deepEqual(sample[name],event.registerSample[name]);assert.notEqual(sample[name],event.registerSample[name]);
  assert.notEqual(sample[name].buffer,event.registerSample[name].buffer);
 }
 assert.throws(()=>validate({...event,phase:'UNRECOGNIZED_PHASE'}),/GEOMETRIC_REGISTER_SAMPLE_INVALID/);
 assert.throws(()=>validate({...event,verified:false}),/GEOMETRIC_REGISTER_SAMPLE_INVALID/);
 assert.throws(()=>validate({...event,source:'unverified-source'}),/GEOMETRIC_REGISTER_SAMPLE_INVALID/);
 assert.throws(()=>validate({...event,registerBytes:-1}),/GEOMETRIC_REGISTER_EVENT_INVALID/);
 event.registerSample.positions.fill(NaN);assert.ok(sample.positions.every(Number.isFinite));
}
assert.equal(plain(model),source);
""")

    def test_real_coordinate_forward_and_balanced_update_match_numerical_reference(self):
        self.run_js(r"""
const model=await tiny(),source=plain(model),weights=C.readTensorTile(model,weightTile(model)),events=[],
 expected=L.forward(small,weights,sequence),state=registers(model,event=>events.push(event));
try{
 const result=await L.forwardAsync(small,weights,sequence,{geometryBridge:state.bridge});
 assert.equal(result.status,'PASS');assert.deepEqual(result.logits,expected.logits);
 assert.deepEqual(events.map(event=>event.phase),['EMBED','ATTENTION','FFN','OUTPUT']);
 for(const event of events){assert.equal(event.verified,true);assert.ok(event.registerSample.positions.length>0);
  assert.ok(event.registerSample.positions.length<=256*3);}
 assert.ok(state.bridge.stats().writtenHalfwords>0&&state.bridge.stats().observedScalars>weights.length);
}finally{state.close();}
const rows=examples.map(row=>({group:row.group,tokens:Uint16Array.from([L.BOS,...L.encode(row.input),...L.encode(row.target)]),targetStart:1,targetCount:1})),
 reference=L.trainBatch(small,weights,rows,{learningRate:.1}),training=registers(model);
try{
 const result=await L.trainBatchAsync(small,weights,rows,{learningRate:.1,geometryBridge:training.bridge});
 assert.deepEqual(result,reference);
}finally{training.close();}
assert.equal(plain(model),source);assert.deepEqual(weights,C.readTensorTile(model,weightTile(model)));
""")

    def test_saved_embed_coordinates_drive_next_attention_instead_of_stale_cpu_operands(self):
        self.run_js(r"""
const model=await tiny(),weights=C.readTensorTile(model,weightTile(model)),initialWeights=weights.slice(),
 reference=L.forward(small,weights,sequence),state=registers(model),trace=[];
let staleCPU=null,replaced=false,readBack=false;
const bridge={weights:state.bridge.weights,
 *transition(phase,mode,tree){
  const observed=yield* state.bridge.transition(phase,mode,tree);trace.push([phase,mode]);
  if(phase==='EMBED'&&mode==='leave'){
   staleCPU=observed.x.slice();assert.ok(staleCPU.some(value=>value!==0));
   // INPUT occupies sequence.byteLength bytes in the first absent page.
   // This diagnostic aliases actual packed-coordinate cells, then uses the
   // real decoder/encoder to set every Float64 EMBED halfword to valid zero.
   // No CPU operand or source coefficient array is edited.
   const page=state.memory.pages.find(candidate=>!state.initial.some(old=>old.index===candidate.index)),
    first=page.index*Paged.PAGE_BYTES+sequence.byteLength,
    alias={...state.memory,pages:state.memory.pages},handle=Paged.prepareMemory(alias,state.pose,{admitted:true});
   try{for(let offset=0;offset<observed.x.byteLength;offset+=2)Paged.write16(handle,first+offset,0);}
   finally{Paged.releaseMemory(handle);}
   assert.deepEqual(observed.x,staleCPU);replaced=true;
  }
  if(phase==='ATTENTION'&&mode==='enter'){
   assert.ok(replaced);assert.deepEqual(observed.x,new Float64Array(staleCPU.length));
   assert.notDeepEqual(observed.x,staleCPU);readBack=true;
  }
  return observed;
 }};
try{
 const actual=await L.forwardAsync(small,weights,sequence,{geometryBridge:bridge});
 assert.equal(actual.status,'PASS');assert.ok(readBack);assert.notDeepEqual(actual.logits,reference.logits);
 assert.ok(actual.logits.every(value=>value===0));assert.deepEqual(weights,initialWeights);
 assert.ok(state.bridge.stats().cacheMisses>0,'Changed coordinates invalidate the exact operand witness');
 assert.ok(trace.some(([phase,mode])=>phase==='ATTENTION'&&mode==='leave'));
}finally{state.close();}
assert.deepEqual(C.readTensorTile(model,weightTile(model)),initialWeights);
""")

    def test_core_score_train_generate_publish_owned_samples_without_retaining_work_pages(self):
        self.run_js(r"""
const model=await tiny(),source=plain(model),weights=C.readTensorTile(model,weightTile(model)),phases=[],
 opts={geometryHz:120,onGeometryPhase:event=>{checkedSample(event,model);phases.push(event);}},
 score=await C.scoreCausalKnowledgeAsync(model,examples,opts),
 trained=await C.trainCausalKnowledgeAsync(model,examples,{...opts,learningRate:.1}),
 generated=await C.generateCausalLanguageAsync(model,'a',{...opts,maxTokens:2});
assert.equal(score.status,'PASS');assert.equal(trained.status,'PASS');assert.equal(generated.status,'PASS');
assert.ok(phases.some(event=>event.scoringLabel==='knowledge'));
assert.ok(phases.some(event=>event.scoring===false));
assert.ok(!phases.some(event=>event.scoringLabel==='train-before'),'The batch forward supplies the real before score without a duplicate or invented validation phase');
assert.ok(phases.some(event=>event.scoringLabel==='generate'));
assert.ok(phases.some(event=>event.registerSample.addresses.length>0));
assert.ok(score.virtualTransitions>=4&&trained.virtualTransitions>score.virtualTransitions&&generated.virtualTransitions>=4);
assert.equal(trained.updates,1);assert.equal(trained.model.language.steps,1);
assert.ok(trained.model.tensor.memory.pages.length<=model.tensor.memory.pages.length+1);
C.validateModel(trained.model);assert.equal(plain(model),source);
assert.deepEqual(C.readTensorTile(model,weightTile(model)),weights);
// Published evidence owns its arrays and scene. Corrupting it after the
// operation cannot touch the retained machine or a later fresh execution.
phases[0].registerSample.positions.fill(NaN);phases[0].scene.geometry.localPositions.fill(NaN);
assert.equal((await C.scoreCausalKnowledgeAsync(model,examples)).loss,score.loss);assert.equal(plain(model),source);
""")

    def test_callback_fault_and_cancel_close_actual_core_bridges_and_keep_source_exact(self):
        self.run_js(r"""
globalThis.__causalRegisterBridges=[];
try{
 const actual=await trackedCore(),model=await tiny(),source=plain(model),
  actions=[opts=>actual.scoreCausalKnowledgeAsync(model,examples,opts),
   opts=>actual.trainCausalKnowledgeAsync(model,examples,opts),
   opts=>actual.generateCausalLanguageAsync(model,'a',{...opts,maxTokens:2})];
 for(const action of actions)for(const mode of ['fault','cancel']){
  let published=0,cancelled=false;const first=globalThis.__causalRegisterBridges.length,
   options={geometryHz:120,shouldCancel:()=>cancelled,onGeometryPhase:event=>{
    checkedSample(event,model);published++;
    if(mode==='fault')throw Error('TEST_REGISTER_CALLBACK_FAULT');cancelled=true;
   }};
  await assert.rejects(action(options),mode==='fault'?/TEST_REGISTER_CALLBACK_FAULT/:/GEOMETRIC_CANCELLED/);
  assert.equal(published,1);assert.equal(plain(model),source);
  const records=globalThis.__causalRegisterBridges.slice(first);assert.ok(records.length>0);
  for(const record of records){assert.equal(record.bridge.stats().closed,true);
   assert.equal(record.memory.pages,record.initial);assert.equal(record.bridge.stats().registerBytes,0);
   assert.equal(record.bridge.stats().cacheBytes,0);assert.deepEqual(record.memory.pages.map(page=>page.cells),record.pages);}
 }
 assert.equal((await actual.scoreCausalKnowledgeAsync(model,examples)).status,'PASS');assert.equal(plain(model),source);
}finally{delete globalThis.__causalRegisterBridges;}
""")


WB = r"""
const knowledgeCore=[];
const exports=`
 function traced(options){const callback=options.onGeometryPhase;return {...options,
  ...(callback?{onGeometryPhase:event=>{globalThis.__knowledgeCore.push(event);callback(event);}}:{})};}
 export async function scoreCausalKnowledgeAsync(model,rows,options){return core.scoreCausalKnowledgeAsync(model,rows,traced(options));}
 export async function trainCausalKnowledgeAsync(model,rows,options){return core.trainCausalKnowledgeAsync(model,rows,traced(options));}
 export async function generateCausalLanguageAsync(model,text,options){return core.generateCausalLanguageAsync(model,text,traced(options));}
`;
globalThis.__knowledgeCore=knowledgeCore;
// Exercise the learning ACK on an already-connected checkpoint. Otherwise
// START's one-time adapter migration writes first and trips the wrong gate.
async function connectedFiles(model){
 const result=await C.enableSharedFeaturesAsync(model);
 assert.equal(result.status,'PASS');assert.ok(result.model.sharedFeatures);
 return sharedFiles(result.model);
}
function forwarded(event){
 assert.equal(event.verified,true);assert.equal(event.source,'geometric-registers');
 assert.ok(event.registerSample.positions.length<=256*3);assert.equal(event.updates,0);
 const coreEvent=knowledgeCore.find(value=>value.registerSample===event.registerSample);
 assert.ok(coreEvent,'Workbench must forward the actual observed register sample');
 assert.equal(event.scene,coreEvent.scene);assert.equal(event.phase,coreEvent.phase);assert.ok(event.workId);
}
"""


@unittest.skipUnless(wb_fixture.NODE, 'Installed Node required')
class RelationCloudCausalRegisterIntegrationWorkbenchTests(unittest.TestCase):
    def run_js(self, source):
        return wb_fixture.RelationCloudGeometricWorkbenchTests.run_js(self, WB+source)

    def test_generation_and_training_forward_real_samples_then_pause_clears_work_immediately(self):
        self.run_js(r"""
const factory=await controlledFactory('throw Error("LEGACY_LEARNER_MUST_NOT_RUN");',skipGrowth,null,exports),
 phases=[],h=await ready({factory,geometryPhase:event=>{phases.push(event);if(event)forwarded(event);}});
try{
 await h.wb.api.enableLanguage({width:8,layers:1,heads:2,ffn:8,context:32,factorRank:8,seed:42});
 const source=plain(h.wb.api.model()),initialWrites=writes(h).length;phases.length=0;
 const generated=await h.wb.api.predict('a');assert.equal(generated.status,'PASS');
 assert.ok(phases.some(event=>event?.scoringLabel==='generate'));assert.equal(phases.at(-1),null);
 assert.equal(plain(h.wb.api.model()),source);assert.equal(writes(h).length,initialWrites);
 let paused=false,pausedAt=-1;
 // A fresh factory hook pauses from inside the first actual knowledge phase.
 const secondPhases=[],next=await ready({factory,files:await connectedFiles(h.wb.api.model()),geometryPhase:event=>{
  secondPhases.push(event);if(event){forwarded(event);if(!paused){paused=true;next.wb.api.pause();pausedAt=secondPhases.length-1;
   assert.equal(secondPhases.at(-1),null,'PAUSA clears an active register sample synchronously');}}
 }});
 try{
  const before=plain(next.wb.api.model()),saved=writes(next).length,result=await next.wb.api.start({maxPasses:1});
  assert.equal(result.status,'PASS');assert.ok(paused&&pausedAt>=0);assert.equal(secondPhases.at(-1),null);
  assert.equal(next.wb.status().service.stopReason,'PAUSED');assert.equal(plain(next.wb.api.model()),before);
  assert.equal(writes(next).length,saved);
 }finally{next.wb.cancel('TEST_DONE');}
}finally{h.wb.cancel('TEST_DONE');delete globalThis.__knowledgeCore;}
""")

    def test_knowledge_register_trial_remains_unretained_until_checkpoint_ack_and_is_cleared_after_adoption(self):
        self.run_js(r"""
const train=[{group:'language',input:'@l:r vid bordet. en=',target:' '},{group:'arithmetic',input:'@a:+03_=',target:'3'},
 {group:'logic',input:'@o:a001=',target:'0'},{group:'geometry',input:'@g:c06_=',target:'l'},
 {group:'science',input:'@n:f01_=',target:'0'},{group:'state',input:'@t:s021=',target:'0'}],
 omniURL=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url).href,
 shim='import * as actual from '+JSON.stringify(omniURL)+';export * from '+JSON.stringify(omniURL)+';'
 +'export async function causalKnowledgeDatasetAsync(...args){const data=await actual.causalKnowledgeDatasetAsync(...args);return {...data,train:'+JSON.stringify(train)+'};}',
 factory=await controlledFactory('throw Error("LEGACY_LEARNER_MUST_NOT_RUN");',skipGrowth,null,exports,shim),phases=[],holds=[],
 initial=await ready({factory});
let files;
try{
 await initial.wb.api.enableLanguage({width:8,layers:1,heads:2,ffn:8,context:32,factorRank:8,seed:1});
 files=await connectedFiles(initial.wb.api.model());
}finally{initial.wb.cancel('TEST_DONE');}
const h=await ready({factory,files,geometryPhase:event=>{phases.push(event);if(event)forwarded(event);},geometryHold:value=>holds.push(value)});
let execution=null,gate=deferred();
try{
 // The authored six-domain curriculum requires context32. Other dimensions
 // remain the smallest production configuration; seed1's real update also
 // passes every stronger current-area guard on the fixed authored TRAIN rows,
 // with the current twelve held-out rows, so this tests the training ACK.
 const source=plain(h.wb.api.model()),before=h.wb.status().language.steps;
 let stored=false;h.options.writeGate=gate.promise;h.options.onStored=()=>stored=true;phases.length=0;
 execution=h.wb.api.start({maxPasses:1});await until(()=>stored||!h.wb.status().machine.live,30);
 assert.ok(stored,'This real one-step fixture must qualify for an acknowledged checkpoint');
 assert.ok(holds.includes('AWAITING_SAVE'));assert.equal(plain(h.wb.api.model()),source);
 assert.ok(phases.at(-1)?.registerSample);assert.equal(phases.at(-1).updates,0);
 assert.ok(phases.some(event=>event?.scoringLabel==='before'));
 assert.ok(phases.some(event=>event?.scoringLabel==='control'));
 const saved=h.files.get('geometric-checkpoint');assert.equal(saved.model.language.steps,before+1);
 assert.equal(h.wb.status().language.steps,before);
 h.wb.api.pause();assert.equal(phases.at(-1),null);gate.resolve();await execution;execution=null;
 assert.equal(h.wb.status().language.steps,before+1);assert.equal(phases.at(-1),null);
 assert.equal(h.wb.status().omni.saveUncertain,false);assert.equal(h.files.size,1);
}finally{gate.resolve();h.wb.cancel('TEST_DONE');if(execution)await execution;delete globalThis.__knowledgeCore;}
""")
