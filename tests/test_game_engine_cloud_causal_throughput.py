"""Avoid duplicate causal forwards while preserving the complete quality gate.

Tiny deterministic Node/RAM cases count actual production calls and compare
exact metrics and coefficients. They do not assert a timing ratio or claim GPU
or loaded-window throughput. Shared fixtures own and clean ArtifactBudget data.
"""
import unittest

from tests import test_game_engine_cloud_geometric_computer as fixture


def probe_native_causal_transport_floor(checkpoint_path, *, rounds=40):
    """Opt-in real BoundedWorker pipe cost, not a causal execution benchmark.

    Seeds one persistent, normally imported Node decoder with the frozen source.
    Repeated requests carry the actual24 TRAIN+12heldout rows; replies carry
    either metadata or the actual packed tensor pages. No arithmetic, changed
    weights, Qt/WebChannel, candidate admission or checkpoint is timed here.
    """
    import base64
    import json
    import os
    from pathlib import Path
    import statistics
    import tempfile
    import time
    from backend.game_engine_adapter_transport import BoundedWorker
    from backend.test_artifact_budget import ArtifactBudget

    if not fixture.NODE or type(rounds) is not int or not 8 <= rounds <= 128:
        raise ValueError('NATIVE_PIPE_PROBE_OPTIONS_INVALID')
    raw=Path(checkpoint_path).read_bytes()
    if not 0 < len(raw) <= 16*1024**2:
        raise ValueError('NATIVE_PIPE_PROBE_SOURCE_INVALID')
    root=fixture.PROJECT/'qml/components/engine'
    program=r"""
import {createInterface} from 'node:readline';
import {unpackModel} from '__CODEC__';
import * as O from '__OMNI__';
let loaded=null,rows=null,pages=null;
for await(const line of createInterface({input:process.stdin,crlfDelay:Infinity})){
 try{
  const p=JSON.parse(line);let result;
  if(p.op==='seed'){
   if(loaded)throw Error('ALREADY_SEEDED');
   loaded=await unpackModel(new Uint8Array(Buffer.from(p.file,'base64')));
   rows=O.causalKnowledgeDataset(loaded.learningState,{context:loaded.model.language.context,examplesPerDomain:4});
   pages=loaded.model.tensor.memory.pages.map(page=>({index:page.index,cells:Buffer.from(page.cells.buffer,page.cells.byteOffset,page.cells.byteLength).toString('base64')}));
   result={rows,bytes:pages.reduce((n,page)=>n+Buffer.from(page.cells,'base64').byteLength,0),pages};
  }else{
   if(!loaded||!['metadata','pages'].includes(p.op)||JSON.stringify(p.rows)!==JSON.stringify(rows))throw Error('REQUEST_INVALID');
   result={sequence:p.sequence,ffn:loaded.model.language.ffn,examples:rows.train.length,heldout:rows.validation.length,
    ...(p.op==='pages'?{pages}:{}),scope:'Read-only transport floor; no causal computation.'};
  }
  process.stdout.write(JSON.stringify({ok:true,result})+'\n');
 }catch(error){process.stdout.write(JSON.stringify({ok:false,error:String(error.message)})+'\n');}
}
""".replace('__CODEC__',(root/'RelationCloudModelCodec.js').as_uri()).replace(
        '__OMNI__',(root/'RelationCloudOmni.js').as_uri())
    class Worker(BoundedWorker):
        def __init__(self,env):
            self._start_worker([fixture.NODE,'--input-type=module','-e',program],env)
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        worker=None
        try:
            began=time.perf_counter()
            worker=Worker(dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path)))
            seeded=worker.request('seed',file=base64.b64encode(raw).decode('ascii'),timeout=10)
            seed_ms=(time.perf_counter()-began)*1000
            assert len(seeded['rows']['train'])==24 and len(seeded['rows']['validation'])==12
            expected=[base64.b64decode(p['cells'],validate=True) for p in seeded['pages']]
            assert sum(map(len,expected))==seeded['bytes']
            result={}
            for mode in ('metadata','pages'):
                values=[]
                for n in range(rounds+4):
                    began=time.perf_counter()
                    packet=worker.request(mode,rows=seeded['rows'],sequence=n,timeout=2)
                    assert packet['sequence']==n and packet['examples']==24 and packet['heldout']==12
                    if mode=='pages':
                        assert [p['index'] for p in packet['pages']]==[p['index'] for p in seeded['pages']]
                        assert [base64.b64decode(p['cells'],validate=True) for p in packet['pages']]==expected
                    elapsed=(time.perf_counter()-began)*1000
                    if n>=4:values.append(elapsed)
                    if n%8==0:scratch.check_budget()
                ordered=sorted(values)
                result[mode]={'count':len(values),'medianMs':statistics.median(values),
                    'p95Ms':ordered[int((len(values)-1)*.95)],'maxMs':max(values)}
            return {'status':'PASS','sourceUnchanged':Path(checkpoint_path).read_bytes()==raw,
                'sourceBytes':len(raw),'tensorReplyBytes':seeded['bytes'],'coldStartAndAdmissionMs':seed_ms,
                'steadyPipe':result,'scope':'Existing persistent BoundedWorker, actual source/row/page bytes, JSON/base64 and parent checks; excludes Qt/WebChannel, arithmetic, full candidate admission, geometry work and saving. No runtime daemon, model changes or raw artifacts retained.'}
        finally:
            if worker is not None:worker.close()
            scratch.check_budget()


SETUP = r"""
const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js'),
 small=L.config({width:8,layers:1,heads:2,ffn:8,context:8});
async function tiny(){return (await C.enableCausalLanguageAsync(
 C.createModel(installation(128),vocab,{hidden:5,seed:42}),{...small,seed:42})).model;}
const trainingRows=()=>[
 {group:'language',input:'a',target:'bc'},
 {group:'language',input:'z',target:'\u00e9'},
 {group:'arithmetic',input:'1',target:'2'},
 {group:'replay',input:'r',target:'xy'}];
const validationRows=()=>[
 {group:'language',input:'b',target:'cd'},
 {group:'arithmetic',input:'2',target:'3'},
 {group:'replay',input:'x',target:'\u00e9'}];
const kernelRows=rows=>rows.map(row=>{const prefix=L.encode(row.input),answer=L.encode(row.target);
 return {group:row.group,tokens:Uint16Array.from([L.BOS,...prefix,...answer]),targetStart:prefix.length,targetCount:answer.length};});
const metrics=score=>Object.fromEntries(['loss','accuracy','examples','groups','scope'].map(key=>[key,score[key]]));
const tile=model=>({row:0,column:model.language.offset,rows:1,columns:L.layout(small).parameterCount});
async function countedCore({retiredFullScoring=false}={}){
 // Transparent import wrappers count the real exported scoring forward and
 // batch entrypoints. Internal batch evaluate/backward, Paged observation and
 // returned values are untouched. No synthetic arithmetic/score is supplied.
 const coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
  languageURL=new URL('./RelationCloudCausalLanguage.js',coreURL).href,
  registersURL=new URL('./RelationCloudGeometricRegisters.js',coreURL).href,
  languageShim='import * as actual from '+JSON.stringify(languageURL)+';export * from '+JSON.stringify(languageURL)+';'
   +'export async function forwardAsync(...args){globalThis.__causalWork.forward.push({kind:"full",tokens:args[2].slice(),geometric:!!args[3]?.geometryBridge});return actual.forwardAsync(...args);}'
   +'export async function forwardSelectedAsync(input,weights,tokens,options){const {targetStart,targetCount,...rest}=options;'
    +'globalThis.__causalWork.forward.push({kind:"selected",tokens:tokens.slice(),targetStart,targetCount,geometric:!!options.geometryBridge});'
    +(retiredFullScoring
     ?'const result=await actual.forwardAsync(input,weights,tokens,rest);return {...result,positions:targetCount,logits:result.logits?.slice(targetStart*actual.VOCABULARY,(targetStart+targetCount)*actual.VOCABULARY)??null};'
     :'return actual.forwardSelectedAsync(input,weights,tokens,options);')+'}'
   +'export async function trainBatchAsync(...args){globalThis.__causalWork.batch.push(args[2].map(row=>({group:row.group,tokens:row.tokens.slice()})));return actual.trainBatchAsync(...args);}',
  registerShim='import {createRegisterBridge as actual} from '+JSON.stringify(registersURL)+';'
   +'export function createRegisterBridge(options){const index=globalThis.__causalWork.bridges++,bridge=actual(options);'
    +'return {...bridge,transition(phase,mode,value){const iterator=bridge.transition(phase,mode,value);'
     +'if(!globalThis.__causalWork.outputs||phase!=="OUTPUT"||mode!=="leave")return iterator;'
     +'return(function*(){const before=bridge.stats(),result=yield*iterator,after=bridge.stats();'
      +'globalThis.__causalWork.outputs.push({bridge:index,scalars:result.logits.length,writtenHalfwords:after.writtenHalfwords-before.writtenHalfwords,'
       +'observedScalars:after.observedScalars-before.observedScalars});return result;})();}};}',
  asURL=source=>'data:text/javascript;base64,'+Buffer.from(source).toString('base64');
 let source=await readFile(coreURL,'utf8');
 for(const [anchor,replacement] of [
  ["import * as CausalLanguage from './RelationCloudCausalLanguage.js';",'import * as CausalLanguage from '+JSON.stringify(asURL(languageShim))+';'],
  ["import {createRegisterBridge} from './RelationCloudGeometricRegisters.js';",'import {createRegisterBridge} from '+JSON.stringify(asURL(registerShim))+';'],
  ['export async function cloneModelAsync(m,{shouldCancel}={}){','export async function cloneModelAsync(m,{shouldCancel}={}){globalThis.__causalWork.admissions++;']]){
  assert.ok(source.includes(anchor));source=source.replace(anchor,replacement);
 }
 source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,coreURL).href));
 return import(asURL(source));
}
"""


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudCausalThroughputTests(unittest.TestCase):
    def run_js(self, source):
        return fixture.RelationCloudGeometricComputerTests.run_js(
            self, SETUP+source, timeout=50)

    def test_scoring_omits_reverse_tape_but_preserves_every_forward_phase_and_training_state(self):
        self.run_js(r"""
const R=await import('./qml/components/engine/RelationCloudGeometricRegisters.js'),
 url=new URL('./qml/components/engine/RelationCloudCausalLanguage.js',import.meta.url);
let literal=await readFile(url,'utf8');
// Reconstruct only the prior full-tape observer contract in RAM. Regular
// forwardAsync leaves outputSelection null, so both sides still calculate
// every output position with the current exact arithmetic and coordinate rule.
assert.match(literal,/function\* evaluate\([^\n]*outputSelection=null,documentRead=null\)/);
for(const [phase,retained,consumed] of [
 ['ATTENTION','h1,n1,att','h1'],['FFN','next,n2,gate,up,product','next'],['OUTPUT','logits,final','logits']]){
 const full="({"+retained+"}=yield* geometricState(bridge,'"+phase+"','leave',{"+retained+"}));",
  lean="({"+consumed+"}=yield* geometricState(bridge,'"+phase+"','leave',{"+consumed+"}));",
  escape=value=>value.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),
  boundary=new RegExp('if\\(training\\)'+escape(full)+'\\s*else\\s*'+escape(lean),'g');
 assert.equal([...literal.matchAll(boundary)].length,1,'one explicit '+phase+' scoring boundary');
 literal=literal.replace(boundary,full);
}
literal=literal.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const full=await import('data:text/javascript;base64,'+Buffer.from(literal).toString('base64')),
 config={...small,layers:2},weights=L.initialize(config,42),count=weights.length,
 original=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),{...config,seed:42})).model,
 source=plain(original);
async function observe(module,tokens,{train=false}={}){
 const owned=C.cloneModel(original),before=owned.tensor.memory.pages.map(page=>page.cells.slice()),events=[],
  bridge=R.createRegisterBridge({memory:owned.tensor.memory,pose:G.observeGeometry(owned.scene.geometry,owned.scene.time).pose,
   weightOffset:0,weightCount:count,onPhase:event=>events.push(event.phase)});
 try{
  const result=train?await module.trainStepAsync(config,weights,tokens,{geometryBridge:bridge}):
   await module.forwardAsync(config,weights,tokens,{geometryBridge:bridge});
  return {result,stats:bridge.stats(),events};
 }finally{bridge.close();assert.deepEqual(owned.tensor.memory.pages.map(page=>page.cells),before);}
}
for(const tokens of [Uint16Array.of(L.BOS,97,98),Uint16Array.of(L.BOS,49,43,49,61,50,L.EOS)]){
 const previous=await observe(full,tokens),lean=await observe(L,tokens);
 assert.deepEqual(lean.result,previous.result);assert.deepEqual(lean.events,previous.events);
 assert.equal(lean.stats.phaseCount,previous.stats.phaseCount);
 assert.ok(lean.stats.writtenHalfwords<previous.stats.writtenHalfwords);
 assert.ok(lean.stats.peakRegisterBytes<previous.stats.peakRegisterBytes);
 assert.deepEqual(lean.result.logits,L.forward(config,weights,tokens).logits);
}
const tokens=Uint16Array.of(L.BOS,97,98,L.EOS),training=await observe(L,tokens,{train:true}),priorTraining=await observe(full,tokens,{train:true});
assert.deepEqual(training.result,priorTraining.result);assert.equal(training.stats.writtenHalfwords,priorTraining.stats.writtenHalfwords);
assert.deepEqual(training.events,priorTraining.events);assert.equal(plain(original),source);
""")

    def test_existing_batch_forward_supplies_exact_before_metrics_for_unequal_groups_utf8_and_replay(self):
        self.run_js(r"""
const model=await tiny(),source=plain(model),rows=trainingRows(),weights=C.readTensorTile(model,tile(model)),
 expected=await C.scoreCausalKnowledgeAsync(model,rows),sync=L.trainBatch(small,weights,kernelRows(rows),{learningRate:.1}),
 asynchronous=await L.trainBatchAsync(small,weights,kernelRows(rows),{learningRate:.1}),
 geometric=await C.trainCausalKnowledgeAsync(model,rows,{learningRate:.1});
assert.equal(geometric.status,'PASS');assert.deepEqual(sync,asynchronous);
for(const result of [sync,asynchronous,geometric])assert.deepEqual(result.before,metrics(expected));
assert.equal(geometric.beforeLoss,expected.loss);assert.equal(expected.groups.language.examples,2);
assert.equal(expected.groups.arithmetic.examples,1);assert.equal(expected.groups.replay.examples,1);
assert.deepEqual(C.readTensorTile(geometric.model,tile(model)),sync.weights);
assert.equal(geometric.model.language.steps,model.language.steps+1);assert.equal(plain(model),source);
// Every zero logit ties at byte0. Keep the scorer's first-maximum tie rule,
// including exact whole-answer accuracy for a null byte and a normal byte.
const zero=C.writeTensorTile(model,tile(model),new Int16Array(weights.length)),ties=[
 {group:'state',input:'s',target:'\u0000'},{group:'logic',input:'l',target:'a'}],
 tieScore=await C.scoreCausalKnowledgeAsync(zero,ties),tieTrain=await C.trainCausalKnowledgeAsync(zero,ties);
assert.equal(tieScore.groups.state.accuracy,1);assert.equal(tieScore.groups.logic.accuracy,0);
assert.deepEqual(tieTrain.before,metrics(tieScore));
""")

    def test_contiguous_coefficient_io_preserves_odd_neighbours_and_page_edges(self):
        self.run_js(r"""
const original=await tiny(),weights=C.readTensorTile(original,tile(original)),rows=trainingRows(),
 reference=L.trainBatch(small,weights,kernelRows(rows),{learningRate:.1}),count=weights.length;
for(const offset of [1,1023,2047]){
 let source=C.cloneModel(original);source.language.offset=offset;
 const payload=new Int16Array(offset+count+1);payload[offset-1]=31;payload.set(weights,offset);payload[offset+count]=-27;
 source=C.writeTensorTile(source,{row:0,column:0,rows:1,columns:payload.length},payload);
 const before=plain(source),trained=await C.trainCausalKnowledgeAsync(source,rows,{learningRate:.1});
 assert.equal(trained.status,'PASS');assert.deepEqual(C.readTensorTile(trained.model,{row:0,column:offset,rows:1,columns:count}),reference.weights);
 assert.equal(C.readTensorTile(trained.model,{row:0,column:offset-1,rows:1,columns:1})[0],31);
 assert.equal(C.readTensorTile(trained.model,{row:0,column:offset+count,rows:1,columns:1})[0],-27);
 assert.deepEqual(trained.before,reference.before);assert.equal(trained.gradNorm,reference.gradNorm);assert.equal(plain(source),before);
 // Growth owns a wider active span but still must preserve its leading halfword.
 const growable=C.writeTensorTile(source,{row:0,column:offset+count,rows:1,columns:1},Int16Array.of(0)),
  expected=L.grow(small,weights,{kind:'ffn',add:1,seed:7}),grown=await C.growCausalLanguageAsync(growable,{kind:'ffn',add:1,seed:7});
 assert.equal(grown.status,'PASS');assert.deepEqual(C.readTensorTile(grown.model,{row:0,column:offset,rows:1,columns:expected.weights.length}),expected.weights);
 assert.equal(C.readTensorTile(grown.model,{row:0,column:offset-1,rows:1,columns:1})[0],31);
}
""")

    def test_fused_heldout_score_matches_independent_scoring_and_owns_inputs_before_callbacks(self):
        self.run_js(r"""
const model=await tiny(),source=plain(model),rows=trainingRows(),validation=validationRows(),
 ownedRows=structuredClone(rows),ownedValidation=structuredClone(validation),
 reference=L.trainBatch(small,C.readTensorTile(model,tile(model)),kernelRows(ownedRows),{learningRate:.1}),
 before=await C.scoreCausalKnowledgeAsync(model,ownedRows);let changed=false,phaseCount=0;
const fused=await C.trainCausalKnowledgeAsync(model,rows,{learningRate:.1,validationExamples:validation,geometryHz:120,
 onGeometryPhase:event=>{
  phaseCount++;assert.equal(event.source,'geometric-registers');assert.equal(event.verified,true);
  assert.ok(event.registerSample.positions instanceof Float32Array);assert.ok(event.registerSample.positions.length<=256*3);
  assert.notEqual(event.scoringLabel,'train-before','Do not invent a phase for the removed duplicate forward');
  if(!changed){changed=true;rows[0].target='overwritten after ownership';validation[0].target='also overwritten after ownership';}
 }}),after=await C.scoreCausalKnowledgeAsync(fused.model,ownedValidation),
 trainingAfter=await C.scoreCausalKnowledgeAsync(fused.model,ownedRows),
 unfused=await C.trainCausalKnowledgeAsync(model,ownedRows,{learningRate:.1});
assert.ok(changed&&phaseCount>0);assert.equal(fused.status,'PASS');assert.equal(fused.updates,1);
assert.deepEqual(fused.before,metrics(before));assert.deepEqual(fused.after,metrics(trainingAfter));
assert.deepEqual(fused.validation,{status:'PASS',...metrics(after)});
assert.deepEqual(C.readTensorTile(fused.model,tile(model)),reference.weights);
assert.deepEqual(fused.model,unfused.model);assert.equal(fused.afterLoss,unfused.afterLoss);
assert.equal(fused.model.scene.geometry.clouds,9);C.validateModel(fused.model);
assert.equal(plain(model),source);
""")

    def test_real_scoring_forwards_are_not_repeated_and_fused_validation_keeps_final_admission(self):
        self.run_js(r"""
globalThis.__causalWork={forward:[],batch:[],bridges:0,admissions:0};
try{
 const actual=await countedCore(),model=await tiny(),source=plain(model),rows=trainingRows(),validation=validationRows(),
  expectedTokens=value=>kernelRows(value).map(row=>row.tokens.subarray(0,row.tokens.length-1));
 const plainTrial=await actual.trainCausalKnowledgeAsync(model,rows);
 assert.equal(plainTrial.status,'PASS');assert.equal(globalThis.__causalWork.batch.length,1);
 assert.equal(globalThis.__causalWork.batch[0].length,rows.length);
 assert.equal(globalThis.__causalWork.forward.length,rows.length,
  'Only the required post-update training score uses exported scoring forwards');
 assert.deepEqual(globalThis.__causalWork.forward.map(call=>call.tokens),expectedTokens(rows));
 assert.ok(globalThis.__causalWork.forward.every(call=>call.geometric));
 assert.ok(globalThis.__causalWork.forward.every(call=>call.kind==='selected'));
 assert.deepEqual(globalThis.__causalWork.forward.map(({targetStart,targetCount})=>({targetStart,targetCount})),
  kernelRows(rows).map(({targetStart,targetCount})=>({targetStart,targetCount})));
 assert.equal(globalThis.__causalWork.bridges,2,'Batch and training-after each own a real register bridge');
 assert.equal(globalThis.__causalWork.admissions,2,'Own input plus fully admitted candidate output');
 globalThis.__causalWork={forward:[],batch:[],bridges:0,admissions:0};
 const fused=await actual.trainCausalKnowledgeAsync(model,rows,{validationExamples:validation});
 assert.equal(fused.status,'PASS');assert.equal(fused.validation.status,'PASS');
 assert.equal(globalThis.__causalWork.batch.length,1);assert.equal(globalThis.__causalWork.forward.length,rows.length+validation.length);
 assert.deepEqual(globalThis.__causalWork.forward.map(call=>call.tokens),[...expectedTokens(rows),...expectedTokens(validation)]);
 assert.ok(globalThis.__causalWork.forward.every(call=>call.geometric));
 assert.ok(globalThis.__causalWork.forward.every(call=>call.kind==='selected'));
 assert.equal(globalThis.__causalWork.bridges,3,'Held-out validation gets its own fresh coordinate bridge');
 assert.equal(globalThis.__causalWork.admissions,2,'Fusing validation does not remove final full admission');
 assert.deepEqual(fused.model,plainTrial.model);assert.equal(fused.updates,1);assert.equal(fused.validation.examples,validation.length);
 assert.equal(plain(model),source);
}finally{delete globalThis.__causalWork;}
""")

    def test_selected_answer_scores_match_real_full_forward_coordinates_with_less_output_work(self):
        self.run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),
 selectedCore=await countedCore(),retiredCore=await countedCore({retiredFullScoring:true}),
 datasets=O.causalKnowledgeDataset(O.initSession(),{context:32}),
 rows=[...datasets.train,{group:'replay',input:'@r:abcdefghijklmnop',target:'\u00e9'}],validation=datasets.validation,
 configs=[{...small,layers:2,context:32},{width:16,layers:1,heads:2,ffn:32,context:32,factorRank:16}];
try{
 for(const config of configs){
  const model=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),{...config,seed:42})).model,
   before=plain(model),observe=async core=>{
    globalThis.__causalWork={forward:[],batch:[],bridges:0,admissions:0,outputs:[]};
    const began=performance.now(),result=await core.trainCausalKnowledgeAsync(model,rows,{validationExamples:validation}),
     elapsed=performance.now()-began,work=globalThis.__causalWork;return {result,elapsed,work};
   },full=await observe(retiredCore),selected=await observe(selectedCore);
  // The retired scorer actually runs the full geometric forward and observes
  // all its logits before slicing them. No synthetic loss or tensor is used.
  for(const key of ['status','model','updates','examples','groups','before','after','validation','beforeLoss','afterLoss','gradNorm','virtualTransitions'])
   assert.deepEqual(selected.result[key],full.result[key],key+' must remain exact');
  assert.equal(selected.result.status,'PASS');assert.equal(selected.result.model.language.steps,model.language.steps+1);
  assert.deepEqual(selected.work.forward,full.work.forward);assert.equal(selected.work.bridges,full.work.bridges);
  assert.equal(selected.work.admissions,full.work.admissions);assert.equal(selected.work.batch.length,1);
  const scored=work=>work.outputs.filter(output=>output.bridge>0),sum=(values,key)=>values.reduce((total,row)=>total+row[key],0),
   expectedScalars=[...rows,...validation].reduce((total,row)=>total+L.encode(row.target).length*L.VOCABULARY,0);
  assert.equal(sum(scored(selected.work),'scalars'),expectedScalars);
  for(const key of ['scalars','writtenHalfwords','observedScalars'])
   assert.ok(sum(scored(selected.work),key)<sum(scored(full.work),key),'fewer actual OUTPUT '+key);
  assert.deepEqual(selected.work.outputs.filter(output=>output.bridge===0),full.work.outputs.filter(output=>output.bridge===0),
   'the actual training forward, backward and one update remain unchanged');
  assert.equal(plain(model),before);C.validateModel(selected.result.model);
  console.log(JSON.stringify({scope:'Paired owned Node/RAM Core pass; no timing threshold or Main/GPU claim',
   config,fullMs:full.elapsed,selectedMs:selected.elapsed,fullOutputScalars:sum(scored(full.work),'scalars'),
   selectedOutputScalars:sum(scored(selected.work),'scalars')}));
 }
}finally{delete globalThis.__causalWork;}
""")

def probe_causal_checkpoint_phases(checkpoint_path, *, rounds=3):
    """Opt-in bounded codec/store phase audit on an owned frozen file.

    Store replacements alter only the label and integrity envelope. They time
    the real checkpoint path without claiming a training gain or touching the
    user's store. Nested phases overlap and must not be added together.
    """
    import base64
    from contextlib import ExitStack
    import hashlib
    import json
    import os
    from pathlib import Path
    import statistics
    import struct
    import subprocess
    import tempfile
    import time
    from unittest.mock import patch
    from backend import game_engine_model_store as store_module
    from backend.test_artifact_budget import ArtifactBudget

    if not fixture.NODE or type(rounds) is not int or not 1 <= rounds <= 5:
        raise ValueError('CHECKPOINT_PHASE_OPTIONS_INVALID')
    source_path=Path(checkpoint_path)
    raw=source_path.read_bytes()
    if not 0 < len(raw) <= 16*1024**2:
        raise ValueError('CHECKPOINT_PHASE_SOURCE_INVALID')
    root=fixture.PROJECT/'qml/components/engine'
    program=r"""
import assert from'node:assert/strict';import{readFile}from'node:fs/promises';
import * as actual from'__CORE__';import * as codec from'__CODEC__';
const frozen=new Uint8Array(await readFile(new URL('__SOURCE__'))),source=(await codec.unpackModel(frozen)).model,
 original=structuredClone(source),url=new URL('__CODEC__'),coreURL='__CORE__',
 asURL=s=>'data:text/javascript;base64,'+Buffer.from(s).toString('base64');
globalThis.__codecPhase={};
const shim='import*as core from '+JSON.stringify(coreURL)+';export*from '+JSON.stringify(coreURL)+';'
 +'export async function cloneModelAsync(...args){const start=performance.now();try{return await core.cloneModelAsync(...args);}finally{globalThis.__codecPhase.coreCloneMs=(globalThis.__codecPhase.coreCloneMs??0)+performance.now()-start;}}';
let text=await readFile(url,'utf8');
text=text.replace(/from '(\.\/[^']+)'/g,(_,p)=>'from '+JSON.stringify(new URL(p,url).href))
 .replace("await import('./RelationCloudGeometricComputer.js')",'await import('+JSON.stringify(asURL(shim))+')')
 .replace("await import('./RelationCloudLanguage.js')",'await import('+JSON.stringify(new URL('./RelationCloudLanguage.js',url).href)+')');
for(const [before,after] of [
 ['model=await validate(snapshot,shouldCancel);task.check();labelValue(label);',
  'globalThis.__codecPhase.captureMs=performance.now()-globalThis.__codecPhase.began;const validateBegan=performance.now();model=await validate(snapshot,shouldCancel);globalThis.__codecPhase.validationMs=performance.now()-validateBegan;globalThis.__codecPhase.serialBegan=performance.now();task.check();labelValue(label);'],
 ['const digest=await hash(bytes.subarray(0,size-DIGEST));task.check();bytes.set(digest,size-DIGEST);',
  'globalThis.__codecPhase.serializationMs=performance.now()-globalThis.__codecPhase.serialBegan;const hashBegan=performance.now();const digest=await hash(bytes.subarray(0,size-DIGEST));globalThis.__codecPhase.hashMs=performance.now()-hashBegan;task.check();bytes.set(digest,size-DIGEST);globalThis.__codecPhase.base64Began=performance.now();'],
 ['const base64=await bytesToBase64Async(bytes,task);task.check();',
  'const base64=await bytesToBase64Async(bytes,task);globalThis.__codecPhase.base64Ms=performance.now()-globalThis.__codecPhase.base64Began;task.check();']
]){assert.ok(text.includes(before));text=text.replace(before,after);}
const instrumented=await import(asURL(text)),expected=await codec.packModel(source),samples=[];
for(let i=0;i<__ROUNDS__;i++){
 globalThis.__codecPhase={began:performance.now()};const value=await instrumented.packModel(source),elapsed=performance.now()-__codecPhase.began;
 assert.deepEqual(value.bytes,expected.bytes);assert.equal(value.id,expected.id);assert.equal(value.base64,expected.base64);
 const {began,serialBegan,base64Began,...phases}=__codecPhase;samples.push({wholeMs:elapsed,...phases});
}
assert.deepEqual(source,original);assert.deepEqual((await codec.unpackModel(expected.bytes)).model,source);
process.stdout.write(JSON.stringify({exactBytes:true,sourceUnchanged:true,samples}));
""".replace('__CORE__',(root/'RelationCloudGeometricComputer.js').as_uri()).replace(
        '__CODEC__',(root/'RelationCloudModelCodec.js').as_uri()).replace('__ROUNDS__',str(rounds))
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        frozen=scratch.path/'frozen.ggmodel';frozen.write_bytes(raw)
        completed=subprocess.run([fixture.NODE,'--input-type=module'],
            input=program.replace('__SOURCE__',frozen.as_uri()),cwd=fixture.PROJECT,
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path)),
            capture_output=True,text=True,encoding='utf-8',timeout=40)
        scratch.check_budget()
        if completed.returncode:
            raise RuntimeError(completed.stderr[-4000:])
        if len(completed.stdout.encode('utf-8'))>65536:
            raise RuntimeError('CHECKPOINT_PHASE_SUMMARY_BUDGET')
        node=json.loads(completed.stdout)
        expected=store_module.validate_model_file(raw)
        meta_size=struct.unpack_from('<I',raw,12)[0]
        manifest=json.loads(raw[32:32+meta_size])
        payload=raw[32+meta_size:-32]
        crossover=[]
        if store_module.np is not None and 'tensor' in manifest['model']:
            sections={section['name']:section for section in manifest['sections']}
            arrays={name[6:]:struct.unpack_from('<'+str(section['count'])+'f',payload,section['offset'])
                for name,section in sections.items() if name.startswith('scene.')}
            indices_section=sections['tensor.memory.pageIndices'];cells_section=sections['tensor.memory.pageCells']
            indices=[int(value) for value in struct.unpack_from('<'+str(indices_section['count'])+'f',payload,indices_section['offset'])]
            tensor=manifest['model']['tensor'];memory=tensor['memory']
            tensor_weights=(tensor['rows']+tensor['columns'])*tensor['rank'] if tensor['schema']==store_module.FACTORIZED_TENSOR else tensor['rows']*tensor['columns']
            for count in sorted(set(min(value,len(indices)) for value in (1,2,4,9) if indices)):
                args=(manifest['model'],arrays,raw,indices[:count],(32+meta_size+cells_section['offset'],count*1024))
                kwargs=dict(byte_length=memory['byteLength'],fixed_cloud=memory['fixedCloud'],tensor_weights=tensor_weights,packed_cells=True)
                timings={}
                for name in ('scalar','vector'):
                    fn=getattr(store_module,'_guest_page_coordinates_'+name);samples=[]
                    for _ in range(rounds):
                        began=time.perf_counter();assert fn(*args,**kwargs) is None;samples.append((time.perf_counter()-began)*1000)
                    timings[name+'MedianMs']=statistics.median(samples)
                crossover.append({'pages':count,**timings})

        def replacement(index):
            value=dict(manifest,label='Owned checkpoint phase probe '+str(index))
            metadata=store_module._canonical(value);header=bytearray(raw[:32]);size=64+len(metadata)+len(payload)
            struct.pack_into('<I',header,12,len(metadata));struct.pack_into('<I',header,24,size)
            prefix=bytes(header)+metadata+payload
            return prefix+hashlib.sha256(prefix).digest()

        modes={};names=('_scene_arrays','_geometric_volume_cells','_guest_page_coordinates',
            '_guest_page_coordinates_scalar','_guest_page_coordinates_vector','validate_model_file','decode_file')
        for mode in ('current','force-vector') if store_module.np is not None else ('current',):
            events=[]
            original_functions={name:getattr(store_module,name) for name in names}
            def timed(name,function):
                def call(*args,**kwargs):
                    began=time.perf_counter()
                    try:return function(*args,**kwargs)
                    finally:
                        detail={}
                        if name.startswith('_guest_page_coordinates'):
                            detail={'pages':len(args[3]),'packed':kwargs.get('packed_cells',False)}
                        events.append({'name':name,'ms':(time.perf_counter()-began)*1000,**detail})
                return call
            with ExitStack() as stack:
                if mode=='force-vector':
                    vector=original_functions['_guest_page_coordinates_vector']
                    scalar=original_functions['_guest_page_coordinates_scalar']
                    def forced(*args,**kwargs):
                        try:return vector(*args,**kwargs)
                        except store_module.ModelStoreError:return scalar(*args,**kwargs)
                    stack.enter_context(patch.object(store_module,'_guest_page_coordinates',forced))
                for name in names:
                    stack.enter_context(patch.object(store_module,name,timed(name,getattr(store_module,name))))
                assert store_module.validate_model_file(raw)==expected
                store=store_module.ModelStore(scratch.path/mode)
                reply=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode('ascii')}))
                assert reply['status']=='PASS',reply
                samples=[]
                for index in range(rounds):
                    new=replacement(index);events.clear();began=time.perf_counter()
                    reply=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(new).decode('ascii')}))
                    elapsed=(time.perf_counter()-began)*1000
                    assert reply['status']=='PASS' and not reply['deduplicated'],reply
                    assert (store.root/'geometric-checkpoint.ggmodel').read_bytes()==new
                    samples.append({'wholeMs':elapsed,'events':list(events)})
                    scratch.check_budget()
                modes[mode]={'medianMs':statistics.median(value['wholeMs'] for value in samples),'samples':samples}
        assert source_path.read_bytes()==raw
        return {'status':'PASS','sourceUnchanged':True,'sourceBytes':len(raw),'nodeCodec':node,
            'pythonStore':modes,'packedObserverCrossover':crossover,
            'scope':'Bounded frozen-source Node codec exact-byte control and real Python scratch rolling replacement. Replacements change only label/integrity metadata, not learner coordinates. All original validation and atomic sync remain in current mode; force-vector is a RAM-only experiment using existing vector observer with scalar rejection fallback. Packed crossover observes actual allocated tensor page prefixes, not whole files. Nested phase times overlap. Excludes Qt/WebChannel/quality selection/Main publish; not full-pass or live-app timing. No user store write or raw artifacts retained.'}


def probe_causal_wire_decode(checkpoint_path, *, rounds=5, iterations=10):
    """Paired browser-branch decode on one real full24+12 Core delta in RAM.

    Uses Node's installed atob/btoa with Buffer hidden during each synchronous
    decode. Both variants retain exact canonical and ownership checks. This
    isolates browser-branch decode; it cannot substitute for measured Qt jobs.
    """
    import json
    import os
    from pathlib import Path
    import subprocess
    import tempfile
    from backend.test_artifact_budget import ArtifactBudget

    if (not fixture.NODE or type(rounds) is not int or not 2 <= rounds <= 8
            or type(iterations) is not int or not 1 <= iterations <= 20):
        raise ValueError('CAUSAL_WIRE_PROBE_OPTIONS_INVALID')
    original=Path(checkpoint_path).read_bytes()
    if not 0 < len(original) <= 16*1024**2:
        raise ValueError('CAUSAL_WIRE_PROBE_SOURCE_INVALID')
    program=r"""
import assert from'node:assert/strict';import{readFile}from'node:fs/promises';
import * as C from'./qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from'./qml/components/engine/RelationCloudOmni.js';
import * as N from'./qml/components/engine/RelationCloudNativeClient.js';
import{unpackModel}from'./qml/components/engine/RelationCloudModelCodec.js';
const raw=new Uint8Array(await readFile(__FILE__)),loaded=await unpackModel(raw),source=loaded.model,initial=structuredClone(source),
 packet=O.causalKnowledgeDataset(loaded.learningState,{round:1,context:source.language.context,examplesPerDomain:4}),
 owner=C.createOwnedCausalExecution(source),options={learningRate:.1,gradientStrategy:'domain-minnorm',budgetMs:15000},events=[];
function arrayBytes(root){const buffers=new Set(),seen=new Set(),visit=value=>{if(!value||typeof value!=='object'||seen.has(value))return;
 seen.add(value);if(ArrayBuffer.isView(value)){buffers.add(value.buffer);return;}for(const child of Object.values(value))visit(child);};visit(root);
 return [...buffers].reduce((sum,buffer)=>sum+buffer.byteLength,0);}
let dto;
try{
 const result=await C.runOwnedExecutionAsync(owner,'causal-train',{examples:packet.train,validationExamples:packet.validation},
  {...options,onGeometryPhase:event=>events.push(structuredClone(event))}),candidate=C.snapshotOwnedExecution(owner,{candidate:true}),
  old=new Map(source.tensor.memory.pages.map(page=>[page.index,page.cells])),
  pages=candidate.tensor.memory.pages.filter(page=>!old.has(page.index)||page.cells.some((value,i)=>value!==old.get(page.index)[i]))
   .map(page=>({index:page.index,cells:page.cells.slice()}));
 C.settleOwnedExecution(owner,false);const preview=events.filter(event=>event.registerSample.storedPoints>0).at(-1)??events.at(-1);
 if(preview)delete preview.scene;
 dto={resident:{schema:'gg.cloud-geometric.compute.resident.v1',generation:1,sourceId:1,revision:0},result,
  delta:{schema:N.CAUSAL_NATIVE_DELTA_SCHEMA,language:structuredClone(candidate.language),pages},
  previews:preview?[preview]:[],resources:{sourceArrayBytes:arrayBytes(source),residentArrayBytes:C.ownedExecutionArrayBytes(owner),
   registerBytes:preview?.registerBytes??0,registerCacheBytes:preview?.registerCacheBytes??0}};
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);assert.deepEqual(source,initial);
}finally{C.releaseOwnedExecution(owner);}
const url=new URL('./qml/components/engine/RelationCloudNativeClient.js',import.meta.url),
 retired=r=>r.slice(0,r.indexOf('function unbase64('))+`function unbase64(value,length){
 need(typeof value==='string'&&value.length===4*Math.ceil(length/3)
  &&/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(value));
 const bytes=typeof Buffer==='function'?Uint8Array.from(Buffer.from(value,'base64')):Uint8Array.from(atob(value),char=>char.charCodeAt(0));
 need(bytes.length===length&&base64(bytes)===value);return bytes;
}
`+r.slice(r.indexOf('function endian(')),
 referenceSource=retired(await readFile(url,'utf8')).replace(/from '(\.\/[^']+)'/g,(_,p)=>'from '+JSON.stringify(new URL(p,url).href)),
 reference=await import('data:text/javascript;base64,'+Buffer.from(referenceSource).toString('base64')),
 wire=JSON.parse(JSON.stringify(N.encodeCausalWire(dto))),expected=N.decodeCausalWire(wire),NativeBuffer=globalThis.Buffer,
 bytes=dto.delta.pages.reduce((sum,page)=>sum+page.cells.byteLength,0),pairs=[];
assert.equal(packet.train.length,24);assert.equal(packet.validation.length,12);assert.ok(bytes>0);
function once(module){globalThis.Buffer=undefined;try{return module.decodeCausalWire(wire);}finally{globalThis.Buffer=NativeBuffer;}}
for(const module of [reference,N]){for(let i=0;i<3;i++)assert.deepEqual(once(module),expected);}
for(let pair=0;pair<__ROUNDS__;pair++){
 const values={};for(const mode of pair%2?['current','reference']:['reference','current']){
  const module=mode==='current'?N:reference;let actual;const began=performance.now();
  for(let i=0;i<__ITERATIONS__;i++)actual=once(module);
  values[mode+'Ms']=(performance.now()-began)/__ITERATIONS__;assert.deepEqual(actual,expected);
 }
 pairs.push({...values,speedup:values.referenceMs/values.currentMs});
}
assert.deepEqual(source,initial);
const median=values=>[...values].sort((a,b)=>a-b)[Math.floor(values.length/2)];
process.stdout.write(JSON.stringify({status:'PASS',sourceUnchanged:true,exactWholeDTO:true,independentTypedBuffers:true,
 sourceBytes:raw.byteLength,deltaBytes:bytes,deltaPages:dto.delta.pages.length,wireBytes:new TextEncoder().encode(JSON.stringify(wire)).length,
 train:24,heldout:12,pairs,referenceMedianMs:median(pairs.map(pair=>pair.referenceMs)),currentMedianMs:median(pairs.map(pair=>pair.currentMs)),
 scope:'Paired synchronous browser-branch typed wire decode using installed Node atob/btoa with global Buffer hidden, same real full24 TRAIN+12 heldout Core candidate delta and metrics. Old canonical callback/spread re-encode versus current owned charCodeAt loop/direct canonical re-encode. No model, source or policy change; exact complete DTO before timing. Excludes JSON parsing, Qt/WebChannel, Core arithmetic/admission, rendering and checkpoint. Not whole-job or Qt performance acceptance.'}));
""".replace('__ROUNDS__',str(rounds)).replace('__ITERATIONS__',str(iterations))
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        frozen=scratch.path/'frozen.ggmodel';frozen.write_bytes(original)
        completed=subprocess.run([fixture.NODE,'--input-type=module'],
            input=program.replace('__FILE__',json.dumps(str(frozen))),cwd=fixture.PROJECT,
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path)),
            capture_output=True,text=True,encoding='utf-8',timeout=40)
        scratch.check_budget()
        if completed.returncode:
            raise RuntimeError(completed.stderr[-4000:])
        if len(completed.stdout.encode('utf-8'))>65536:
            raise RuntimeError('CAUSAL_WIRE_PROBE_SUMMARY_BUDGET')
        result=json.loads(completed.stdout)
        assert Path(checkpoint_path).read_bytes()==original
        return result

