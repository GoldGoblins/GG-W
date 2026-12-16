"""One geometric model receives bounded mixed knowledge without reinitializing.

Installed Node executes production modules in RAM. No corpus/model dumps,
profiles, downloads or other retained artifacts are made by this harness.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as C from './qml/components/engine/RelationCloudLearning.js';
const plain=value=>JSON.stringify(value,(_,v)=>ArrayBuffer.isView(v)?Array.from(v):v);
const rows=split=>Array.from({length:split.count},(_,i)=>({input:Array.from(split.contexts.subarray(i*split.context,i*split.context+split.context)),target:split.targets[i]}));
const raw=(entry,vocab)=>({input:entry.input.map(i=>vocab[i]),target:vocab[entry.target]});
const corpus='ny kunskap växer i samma geometriska nät. vi lär logik, rörelse och språk tillsammans.';
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudOmniTests(unittest.TestCase):
    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir())) as artifacts:
            environment={**os.environ,'TEMP':str(artifacts.path),'TMP':str(artifacts.path)}
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,env=environment,
                capture_output=True,text=True,encoding='utf-8',timeout=40)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return result.stdout

    def test_aquarius_supplement_never_replaces_controls_user_material_or_a_full_panel(self):
        self.run_js(r"""
const session=O.initSession(),before=plain(session),context=32,
    panel=O.causalKnowledgeDataset(session,{context,anchorValidation:true,progressiveStage:0,examplesPerDomain:4}),
    original=plain(panel),text='Optical depth determines how far light travels in a medium.';
assert.equal(O.includeAquariusExample(panel,context,{text:panel.discoveryValidation[0].input,tour:0}),false);
assert.equal(O.includeAquariusExample(panel,context,{text,tour:0}),true);
const first=panel.train.at(-1);
assert.equal(first.group,'replay');
assert.equal(O.includeAquariusExample(panel,context,{text,tour:0}),false);
assert.equal(O.includeAquariusExample(panel,context,{text,tour:1}),true);
assert.notEqual(first.input,panel.train.at(-1).input);
assert.equal(panel.train.length,32);
assert.equal(O.includeAquariusExample(panel,context,{text,tour:2}),false);
panel.train.length-=2;
assert.deepEqual(plain(panel),original);
assert.deepEqual(plain(session),before);
""")

    def test_game_replay_training_rotates_actual_rows_and_balances_roles(self):
        self.run_js(r"""
const row=(index,role='a',score=.095)=>({input:['d',role,'l','9','1','a','4','1',String(index%10),String(Math.floor(index/10)),...'000000'],
 target:role==='a'?'b':'n',score});
const user={kind:'text',value:'User material is not a game training target.'},initial={...O.initSession(),materials:[user]},
 session=O.updateDoomReplay(initial,[...Array.from({length:3},(_,i)=>row(i)),...Array.from({length:10},(_,i)=>row(i+3,'o'))]).session,
 original=plain(session),seen={action:new Set(),sensor:new Set()},roles=[];
for(let attempt=0;attempt<20;attempt++){
 const plan=O.doomReplayTraining(session,attempt);assert.equal(plan.rows.length,13);roles.push(plan.role);
 assert.deepEqual(plan,O.doomReplayTraining(session,attempt));
 assert.equal(plan.rows[plan.selectedIndex].input[1],plan.role==='action'?'a':'o');
 seen[plan.role].add(plan.selectedIndex);
 plan.rows[0].input[0]='x';plan.rows[0].score=999;
 assert.equal(plain(session),original,'No plan or caller mutation may alter retained replay');
}
assert.deepEqual(roles,Array.from({length:20},(_,i)=>i%2?'sensor':'action'));
assert.equal(seen.action.size,3);assert.equal(seen.sensor.size,10);
assert.deepEqual(O.doomReplayTraining(initial,0),{rows:[],selectedIndex:null,role:null});
for(const role of ['a','o']){
 const only=O.updateDoomReplay(O.initSession(),Array.from({length:4},(_,i)=>row(i,role))).session;
 assert.deepEqual(Array.from({length:8},(_,i)=>O.doomReplayTraining(only,i).selectedIndex),[0,1,2,3,0,1,2,3]);
}
for(const attempt of [-1,.5,NaN,0x100000000])assert.throws(()=>O.doomReplayTraining(session,attempt),/TRAINING_INVALID/);
assert.throws(()=>O.doomReplayTraining(session,0,{context:8}),/TRAINING_INVALID/);
assert.throws(()=>O.doomReplayTraining(session,0,{vocab:[...O.OMNI_VOCAB].filter(c=>c!=='b')}),/VOCABULARY_INVALID/);
assert.deepEqual(session.materials[0],user);assert.ok(O.sessionBytes(session)<=O.MAX_SESSION_BYTES);
""")

    def test_game_replay_keeps_rare_better_returns_without_evicting_user_rows(self):
        self.run_js(r"""
const row=(index,target='b',score=.095)=>({input:['d','a','l','9','1','a','4','1',String(index%10),String(Math.floor(index/10)),...'000000'],target,score});
const user={kind:'text',value:'Existing material survives.'},session=O.updateDoomReplay({...O.initSession(),materials:[user]},
 [row(0,'f',10),row(1,'g',100),...Array.from({length:14},(_,i)=>row(i+2))]).session,
 replaced=O.updateDoomReplay(session,Array.from({length:16},(_,i)=>row(i+16))).session,
 material=replaced.materials.find(entry=>entry.owner===O.DOOM_REPLAY_OWNER),retainedRows=material.value.split('\n').map(line=>JSON.parse(line));
assert.equal(retainedRows.length,16);assert.equal(material.returns.length,16);assert.deepEqual(replaced.materials[0],user);
assert.equal(retainedRows[0].target,'f');assert.equal(retainedRows[1].target,'g');assert.deepEqual(material.returns.slice(0,2),[10,100]);
assert.ok(retainedRows.some(entry=>plain(entry.input)===plain(row(31).input)),'Equal-return rows still rotate by recency');
const allHigh=O.updateDoomReplay(O.initSession(),Array.from({length:16},(_,i)=>row(i,'b',10))).session,
 refused=O.updateDoomReplay(allHigh,[row(31,'e',.095)]);
assert.equal(refused.status,'UNCHANGED');assert.deepEqual(refused.session,allHigh);
const better=O.updateDoomReplay(allHigh,[row(0,'f',11)]),newMaterial=better.session.materials[0];
assert.equal(better.status,'PASS');assert.equal(newMaterial.returns.at(-1),11);assert.equal(JSON.parse(newMaterial.value.split('\n').at(-1)).target,'f');
const lower=O.updateDoomReplay(better.session,[row(0,'b',10)]);assert.equal(lower.status,'UNCHANGED');assert.deepEqual(lower.session,better.session);
assert.ok(O.sessionBytes(replaced)<=O.MAX_SESSION_BYTES);O.validateSession(replaced);
""")

    def test_seed_reuse_preserves_original_outputs_across_context_vocab_focus_and_round(self):
        self.run_js(r"""
import {createHash} from 'node:crypto';
// Captured from the synchronous implementation before seed reuse was added.
// These cover replay, both alphabets, nonintegral focus and rotating selection.
const expected=[
 'c7dfe1cd2eb27db1155ac661a5ed421d038b7ac289944485c6376ab9905b244f',
 'd8e55a07ae9d2d83cdc6e4133f4602fdeeb6dc7624dc253e08e1df39a98c9b33',
 '0f7c6376c7d5d70b3c26b49382967a1c7bf9e32f131b886d314a296847ab327f',
 '14725249dee8bbe311a9da1958d948becaa31d1f96fd7f02db8b186b90d4becf',
 'bf11fe768d7c756239eb8d433ee68b995c9675e606d73e41b049e2a88f51f208',
 '29b3bd461440eaa95f478147c5da083575a41f644a4c996c2b80798b59e049f9',
 'b0c1efb75c4945282f2503ba13f64a3bdac78a3252bed10e8a947b790bc14f76',
 'f2fb5ce9404f2bc4efbfb90933d063c505414958a6869770b690891452fdbb8b',
 'c34b87c73f91492b85f181d5fbaa1209572c00cf0d58200286dae02575773cf7',
 '926c6a3ce1b35968e21c35c5e52cc7bdc08e47c2ca13c8bf4186655ca7df75a7',
 '388c46f3e895ae7196ffc9aa6bb117d18763412cdf15e67e857336a31b71ff53',
 '61d33bc1dd2dd87722275651ec961fa7afe92418719cd5b4486a3c2acf3e258a'];
const session={...O.initSession(),revision:7,materials:[
 {kind:'text',value:'ny kunskap v?xer tillsammans. abcdefghijklmnop.'},
 {kind:'rows',value:JSON.stringify({input:['q','2','3','_'],target:'?'})}]};
let index=0;
for(const context of [4,8,16])for(const old of [false,true])for(const trainRound of [0,127]){
 const options={context,maxExamples:64,trainRound,focus:{arithmetic:4,science:1.75},vocab:old?C.curriculum('mixed').vocab:O.OMNI_VOCAB};
 const before=plain(session),dataset=O.prepareDataset(session,options),wanted=expected[index++];
 const digest=value=>createHash('sha256').update(plain(value)).digest('hex');
 assert.equal(digest(dataset),wanted);assert.equal(digest(O.prepareDataset(session,options)),wanted);
 // No returned mutable structure aliases a cached seed or another result.
 for(const name of ['train','validation','test']){
  dataset[name].contexts.fill(0);dataset[name].targets.fill(0);dataset[name].groups.fill('replay');dataset[name].vocab.fill('?');
 }
 dataset.vocab.fill('?');dataset.stats.domains.counts.train.language=999;
 dataset.stats.trainCoverage.availableBySource.text=999;dataset.stats.requiredSymbols.push('poison');
 assert.equal(digest(O.prepareDataset(session,options)),wanted);assert.equal(plain(session),before);
}
// Symbol inspection must also work for alphabets that cannot compile a dataset.
assert.ok(O.requiredSymbols(O.initSession(),{vocab:[O.OMNI_VOCAB[0],'x']}).length>20);
""")

    def test_cooperative_preparation_matches_every_context_and_ordered_vocab_changes(self):
        self.run_js(r"""
const immediate=()=>new Promise(resolve=>setImmediate(resolve)),session={...O.initSession(),revision:2,materials:[
 {kind:'text',value:'kunskap kommer stegvis. abcdefghijklmnopqrstuvwxyz.'},
 {kind:'rows',value:JSON.stringify({input:['q','2','3','_'],target:'\u03c6'})}]};
for(let context=4;context<=16;context++){
 const options={context,maxExamples:64,trainRound:0xffffffff,focus:{state:2.5,language:4}};let yields=0;
 const actual=await O.prepareDatasetAsync(session,options,{sliceMs:0,yieldControl:()=>{yields++;return immediate();}});
 assert.deepEqual(actual,O.prepareDataset(session,options));assert.ok(yields>3);
}
const vocab=[...O.OMNI_VOCAB],options={vocab,context:16,maxExamples:64,trainRound:100};
const before=O.prepareDataset(session,options);[vocab[3],vocab[4]]=[vocab[4],vocab[3]];
const swapped=await O.prepareDatasetAsync(session,options,{yieldControl:immediate});
assert.deepEqual(swapped,O.prepareDataset(session,options));assert.notDeepEqual(swapped.train.contexts,before.train.contexts);
[vocab[3],vocab[4]]=[vocab[4],vocab[3]];
assert.deepEqual(await O.prepareDatasetAsync(session,options,{yieldControl:immediate}),before);
// The default handoff must let timers run, rather than only settling microtasks.
let timerRan=false;setTimeout(()=>{timerRan=true;},0);
await O.prepareDatasetAsync(O.initSession(),{context:16,maxExamples:64});assert.equal(timerRan,true);
""")

    def test_cooperative_preparation_snapshots_all_inputs_before_first_handoff(self):
        self.run_js(r"""
const session={...O.initSession(),revision:12,materials:[{kind:'text',value:'q'.repeat(4096)}]},
 vocab=[...O.OMNI_VOCAB],focus={arithmetic:4},options={vocab,focus,context:16,maxExamples:64,trainRound:123},
 expected=O.prepareDataset(O.cloneSession(session),{...options,vocab:[...vocab],focus:{...focus}});
let handoffs=0;
const pending=O.prepareDatasetAsync(session,options,{sliceMs:0,yieldControl:()=>{
 if(++handoffs===1){
  session.revision=13;session.materials[0].value='changed material';session.materials.push({kind:'text',value:'later material'});
  vocab.reverse();focus.arithmetic=1;focus.state=4;options.context=4;options.maxExamples=8;options.trainRound=0;
 }
 return new Promise(resolve=>setImmediate(resolve));
}});
assert.equal(handoffs,1);const actual=await pending;assert.ok(handoffs>3);assert.deepEqual(actual,expected);
assert.equal(actual.stats.revision,12);assert.equal(actual.stats.materialCount,1);assert.equal(actual.stats.trainRound,123);
""")

    def test_cooperative_preparation_cancel_and_invalid_inputs_preserve_sync_errors(self):
        self.run_js(r"""
const session=O.initSession(),immediate=()=>new Promise(resolve=>setImmediate(resolve));
for(const options of [{context:3},{maxExamples:7},{trainRound:-1},{focus:{state:5}},{vocab:['bad']}]){
 let expected;try{O.prepareDataset(session,options);}catch(error){expected=error;}
 assert.ok(expected);let yields=0;
 await assert.rejects(O.prepareDatasetAsync(session,options,{yieldControl:()=>{yields++;return immediate();}}),
  error=>error.constructor===expected.constructor&&error.message===expected.message);
 assert.equal(yields,0);
}
let initialYields=0;
await assert.rejects(O.prepareDatasetAsync(session,{context:16},{isCancelled:()=>true,yieldControl:()=>{initialYields++;return immediate();}}),/OMNI_CANCELLED/);
assert.equal(initialYields,0);
let yields=0;await assert.rejects(O.prepareDatasetAsync(session,{context:15,maxExamples:64},{sliceMs:0,
 yieldControl:()=>{yields++;return immediate();},isCancelled:()=>yields>=3}),/OMNI_CANCELLED/);
assert.equal(yields,3);assert.deepEqual(session,O.initSession());
const recovered=await O.prepareDatasetAsync(session,{context:15,maxExamples:64},{yieldControl:immediate});
assert.deepEqual(recovered,O.prepareDataset(session,{context:15,maxExamples:64}));
""")

    def test_one_fixed_alphabet_dataset_contains_all_seed_kinds_and_disjoint_holdouts(self):
        self.run_js(r"""
const session=O.initSession(),d=O.prepareDataset(session);
assert.equal(d.schema,L.DATASET_SCHEMA);assert.equal(d.context,4);assert.deepEqual(d.vocab,O.OMNI_VOCAB);
assert.equal(d.vocab.length,64);assert.equal(new Set(d.vocab).size,64);
assert.ok(d.train.count>=128&&d.validation.count>=64&&d.test.count>=64);
assert.equal(d.stats.unknownInputs,0);assert.equal(d.stats.unknownTargets,0);
assert.ok(d.stats.text>0&&d.stats.structured>0);assert.equal(d.stats.replay,0);
const seen=new Set();for(const key of ['train','validation','test']){
 const split=d[key];assert.ok(split.contexts instanceof Uint16Array&&split.targets instanceof Uint16Array);
 const own=new Set(rows(split).map(row=>row.input.join(',')));
 for(const identity of own){assert.ok(!seen.has(identity),key+' input leaked');seen.add(identity);}
}
const examples=rows(d.train).map(entry=>raw(entry,d.vocab));
for(const op of ['c','p','x','a','o','m','n','r','+','-','f'])assert.ok(examples.some(e=>e.input[0]===op&&/\d/.test(e.input[1])),'missing '+op);
assert.ok(examples.some(e=>e.input.join('').includes(' ')),'missing natural text');
const model=L.createModel(d.vocab,{hidden:8,context:d.context});assert.equal(O.isOmniModel(model),true);
assert.deepEqual(O.prepareDataset(O.cloneSession(session)),d);
""")

    def test_append_text_and_coded_material_preserves_seed_replay_holdouts_and_model(self):
        self.run_js(r"""
const empty=O.initSession(),base=O.prepareDataset(empty),model=L.createModel(base.vocab,{context:4,hidden:16}),before=plain(model);
const first=O.addMaterial(empty,corpus),second=O.addMaterial(first.session,'{"input":["Q","2","3","_"],"target":"5"}');
assert.equal(first.admission.kind,'text');assert.equal(second.admission.kind,'rows');
assert.equal(second.session.revision,2);assert.equal(second.session.materials.length,2);
assert.equal(second.session.materials[1].value,'{"input":["q","2","3","_"],"target":"5"}');
assert.equal(empty.revision,0);assert.equal(empty.materials.length,0);assert.equal(first.session.materials.length,1);
assert.ok(first.admission.acceptedExamples>0);assert.equal(first.admission.representable,true);
assert.equal(second.admission.trainingExamples,1);assert.equal(second.admission.acceptedExamples,1);
const next=O.prepareDataset(second.session);assert.deepEqual(next.validation,base.validation);assert.deepEqual(next.test,base.test);
assert.ok(next.train.count>base.train.count);assert.equal(next.stats.materialCount,2);
const previous=new Set(rows(base.train).map(e=>JSON.stringify(e)));for(const entry of rows(next.train))previous.delete(JSON.stringify(entry));
assert.equal(previous.size,0,'adding small material dropped seed rehearsal');assert.equal(plain(model),before);
const cloned=O.cloneSession(second.session);cloned.materials[0].value='another valid material';assert.notEqual(cloned.materials[0].value,second.session.materials[0].value);
const saved=O.serializeSession(second.session);assert.deepEqual(JSON.parse(saved),second.session);assert.ok(O.sessionBytes(second.session)<=8192);
const duplicate=O.addMaterial(second.session,corpus);assert.equal(duplicate.admission.accepted,false);assert.equal(duplicate.admission.reason,'ALREADY_PRESENT');assert.equal(duplicate.session.revision,2);
""")

    def test_colon_data_roundtrips_but_duplicate_keys_are_rejected(self):
        self.run_js(r"""
const row={input:[...'f:m2,a3'],target:'6'},added=O.addMaterial(O.initSession(),JSON.stringify(row),{context:16});
assert.equal(added.admission.acceptedExamples,1);
assert.deepEqual(JSON.parse(O.cloneSession(added.session).materials[0].value),row);
for(const key of ['target','targ\\u0065t']){
 const invalid='{"input":["f",":","m","2"],"target":"a","'+key+'":"b"}';
 assert.throws(()=>O.addMaterial(O.initSession(),invalid),/OMNI_ROW_INVALID/);
}
""")

    def test_training_round_rotates_existing_balanced_rows_without_changing_or_leaking_fixed_holdouts(self):
        self.run_js(r"""
const session=O.addMaterial(O.initSession(),corpus).session,base=O.prepareDataset(session,{maxExamples:64}),full=O.prepareDataset(session),
 fixed=new Set([...rows(full.validation),...rows(full.test)].map(row=>row.input.join(','))),seen=new Set();
assert.deepEqual(O.prepareDataset(session,{maxExamples:64,trainRound:0}),base);
assert.equal(base.train.count,64);assert.equal(base.validation.count,64);assert.equal(base.test.count,64);
const first=new Set(rows(base.train).map(row=>plain(row)));
for(let trainRound=0;trainRound<32;trainRound++){
 const next=O.prepareDataset(session,{maxExamples:64,trainRound});
 assert.deepEqual(next.validation,base.validation);assert.deepEqual(next.test,base.test);
 assert.deepEqual(next.vocab,base.vocab);assert.equal(next.train.count,64);assert.equal(next.stats.trainRound,trainRound);
 const coverage=next.stats.trainCoverage;
 assert.equal(coverage.selected,64);assert.equal(coverage.available,next.stats.text+next.stats.structured+next.stats.replay);
 assert.equal(Object.values(coverage.selectedBySource).reduce((a,b)=>a+b,0),64);
 const groupCounts=Object.values(next.stats.domains.counts.train);assert.ok(Math.max(...groupCounts)-Math.min(...groupCounts)<=1);
 assert.deepEqual(coverage.availableBySource,{text:next.stats.text,structured:next.stats.structured,replay:next.stats.replay});
 for(const row of rows(next.train)){assert.ok(!fixed.has(row.input.join(',')),'rotated train leaked heldout input');seen.add(plain(row));}
 assert.deepEqual(O.prepareDataset(O.cloneSession(session),{maxExamples:64,trainRound}),next);
}
assert.ok(seen.size>first.size*8,'rotation did not expose substantially more existing cases');
assert.notDeepEqual(O.prepareDataset(session,{maxExamples:64,trainRound:1}).train,base.train);
assert.deepEqual(O.prepareDataset(session,{maxExamples:64,trainRound:0xffffffff}).validation,base.validation);
for(const trainRound of [-1,1.5,NaN,Infinity,2**32,'1'])assert.throws(()=>O.prepareDataset(session,{trainRound}),/OMNI_TRAIN_ROUND_INVALID/);
assert.equal(session.revision,1);assert.equal(session.materials.length,1);
""")

    def test_training_additions_cannot_use_fixed_holdout_answers_or_grow_from_them(self):
        self.run_js(r"""
const session=O.initSession(),base=O.prepareDataset(session),held=raw(rows(base.test)[0],base.vocab);
assert.throws(()=>O.addMaterial(session,JSON.stringify(held)),/OMNI_MATERIAL_HELDOUT_ONLY/);
const candidate={...session,revision:1,materials:[{kind:'rows',value:JSON.stringify({...held,target:'φ'})+'\n'+JSON.stringify({input:['q','2','3','_'],target:'5'})}]};
O.validateSession(candidate);assert.ok(!O.requiredSymbols(candidate).includes('φ'),'heldout label grew alphabet');
const next=O.prepareDataset(candidate);assert.deepEqual(next.validation,base.validation);assert.deepEqual(next.test,base.test);
assert.equal(next.stats.skippedHeldoutExamples,1);assert.equal(next.stats.replay,1);assert.equal(next.stats.unknownTargets,0);
assert.equal(plain(session),plain(O.initSession()));
""")

    def test_bounded_replay_evicts_only_old_material_and_stays_portable(self):
        self.run_js(r"""
let session=O.initSession(),evicted=0;for(let i=0;i<32;i++){
 const added=O.addMaterial(session,'kunskap '+i+' '+String.fromCharCode(97+i%26).repeat(600));
 evicted+=added.admission.evictedMaterials;session=added.session;
 assert.ok(O.sessionBytes(session)<=8192&&session.materials.length<=16);
}
assert.equal(session.revision,32);assert.ok(evicted>0);assert.ok(session.materials.at(-1).value.startsWith('kunskap 31 '));
assert.ok(!session.materials[0].value.startsWith('kunskap 0 '));
const restored=O.cloneSession(JSON.parse(O.serializeSession(session)));assert.deepEqual(restored,session);
assert.deepEqual(O.prepareDataset(restored),O.prepareDataset(session));
""")

    def test_invalid_state_material_rows_and_silent_unknown_claims_are_rejected_or_reported(self):
        self.run_js(r"""
const s=O.initSession();for(const bad of [{...s,extra:1},{...s,revision:-1},{...s,revision:2**32},
 {...s,materials:Array(17).fill({kind:'text',value:'valid material'})},
 {...s,materials:[{kind:'other',value:'valid material'}]},
 {...s,materials:[{kind:'text',value:'\0'}]}, {...s,materials:[{kind:'text',value:'\ud800'}]},
 {...s,materials:[{kind:'text',value:'x'.repeat(4097)}]}, {...s,materials:[{kind:'rows',value:'{"input":["x","0","1","1"],"target":"\\u0000"}'}]},
 {...s,materials:[{kind:'rows',value:'{"input":["x","0","1","1"],"target":"0","target":"1"}'}]},
 {...s,materials:[{kind:'rows',value:'{"input":["x","0","1","1"],"target":"0","\\u0074arget":"1"}'}]}])
 assert.throws(()=>O.validateSession(bad),/OMNI_/);
for(const text of ['', ' ', 'abcd','x'.repeat(4097),'{"input":["x","0"],"target":"1"}',
 '{"input":["x","0","1","1"],"target":"long"}', '{"input":["x","0","1","1"],"target":"\ue103"}'])
 assert.throws(()=>O.addMaterial(s,text),/OMNI_/);
const pending=O.addMaterial(s,'φφφφφφ');assert.equal(pending.admission.representable,false);assert.equal(pending.admission.acceptedExamples,0);
assert.ok(pending.admission.requiredSymbols.includes('φ'));assert.equal(pending.admission.trainingExamples,1);
assert.equal(O.prepareDataset(pending.session).stats.unknownTargets,1);
""")

    def test_legacy_symbols_keep_ids_and_new_alphabet_requirements_ignore_holdouts(self):
        self.run_js(r"""
const old=C.curriculum('mixed').vocab,oldCopy=[...old],session=O.addMaterial(O.initSession(),corpus,{vocab:old}).session;
const missing=O.requiredSymbols(session,{vocab:old});assert.ok(missing.length>0);assert.ok(!missing.includes('x')&&!missing.includes('f'),'existing upper-case alias ignored');
const expanded=[...old,...missing];assert.ok(expanded.length<=64);assert.deepEqual(expanded.slice(0,old.length),oldCopy);
const d=O.prepareDataset(session,{vocab:expanded});assert.equal(d.stats.unknownTargets,0);assert.equal(d.stats.unknownInputs,0);
assert.deepEqual(old,oldCopy);assert.equal(O.isOmniModel({vocab:old}),false);
assert.deepEqual(Array.from(O.encodeInput(['X','0','1','1'],{vocab:old,context:4})),['X','0','1','1'].map(c=>old.indexOf(c)));
""")

    def test_automatic_input_decoding_is_bounded_and_never_uses_an_answer_oracle(self):
        self.run_js(r"""
const model={vocab:[...O.OMNI_VOCAB],context:4};
const expected=['x','0','1','1'].map(c=>model.vocab.indexOf(c));
for(const value of [['X','0','1','1'],'["X","0","1","1"]',{input:['x','0','1','1']}])assert.deepEqual(Array.from(O.encodeInput(value,model)),expected);
assert.deepEqual(Array.from(O.encodeInput('hej',model)),Array.from(' hej').map(c=>model.vocab.indexOf(c)));
assert.deepEqual(Array.from(O.encodeInput('F=m·a',model)),Array.from('=m*a').map(c=>model.vocab.indexOf(c)));
for(const value of ['', 'φφφφ', '["x","0"]', {input:['x','0','1','1'],target:'0'},'x'.repeat(4097)])
 assert.throws(()=>O.encodeInput(value,model),/OMNI_/);
""")

    def test_six_domains_stay_balanced_and_disjoint_for_every_supported_context(self):
        self.run_js(r"""
for(let context=4;context<=16;context++){
 const session=O.initSession(),d=O.prepareDataset(session,{context,maxExamples:64}),seen=new Set();
 assert.deepEqual(O.prepareDataset(session,{context,maxExamples:64}),d);
 for(const name of ['train','validation','test']){
  const split=d[name],counts=d.stats.domains.counts[name];
  assert.equal(split.count,64);assert.equal(split.groups.length,split.count);
  assert.equal(Object.values(counts).reduce((a,b)=>a+b,0),split.count);assert.equal(counts.replay,0);
  const authored=O.DOMAINS.filter(group=>group!=='replay').map(group=>counts[group]);
  assert.ok(Math.max(...authored)-Math.min(...authored)<=1);
  rows(split).forEach((row,i)=>{const key=row.input.join(',');assert.ok(!seen.has(key),name+' duplicate/conflict');seen.add(key);
   assert.ok(O.DOMAINS.includes(split.groups[i]));assert.equal(row.input.length,context);});
 }
 assert.equal(O.sessionBytes(session),O.sessionBytes(O.initSession()));
}
for(const context of [0,3,17,1.5,NaN,'16'])assert.throws(()=>O.prepareDataset(O.initSession(),{context}),/OMNI_CONTEXT_INVALID/);
""")

    def test_long_tasks_require_earlier_operands_and_have_verifiable_science_and_state_answers(self):
        self.run_js(r"""
const d=O.prepareDataset(O.initSession(),{context:16}),byGroup=Object.fromEntries(O.DOMAINS.map(group=>[group,[]]));
for(const name of ['train','validation','test'])rows(d[name]).forEach((row,i)=>byGroup[d[name].groups[i]].push(raw(row,d.vocab)));
for(const group of O.DOMAINS.filter(group=>group!=='replay')){
 const tasks=byGroup[group].filter(row=>row.input.slice(-4).join('')==='?out');
 assert.ok(tasks.length>=2,'missing long '+group);
 assert.ok(tasks.some((row,i)=>tasks.slice(i+1).some(other=>other.target!==row.target&&other.input.slice(-4).join('')===row.input.slice(-4).join(''))),group+' ignores early operands');
}
for(const row of byGroup.science){
 const tokens=row.input[0]==='h'?row.input:row.input.slice(-4);
 if(tokens[0]==='h')assert.equal(row.target,String(Number(tokens[3]==='1'&&Number(tokens[1])>Number(tokens[2]))));
 if(tokens[0]==='v'||tokens[0]==='f')assert.equal(row.target,String(Number(tokens[1])*Number(tokens[2])));
}
for(const row of byGroup.state){
 const tokens=row.input[0]==='s'?row.input:row.input.slice(-4);
 if(row.input[0]==='s')assert.equal(row.target,String(tokens.slice(1,-4).reduce((sum,x)=>sum+Number(x),0)%8));
 else assert.equal(row.target,String(tokens[3]==='1'?Number(tokens[1]):(Number(tokens[1])+Number(tokens[2]))%8));
}
""")

    def test_focus_changes_only_training_and_feedback_uses_measured_group_losses(self):
        self.run_js(r"""
const session=O.initSession(),base=O.prepareDataset(session,{context:16,maxExamples:64}),before=O.serializeSession(session),
 focused=O.prepareDataset(session,{context:16,maxExamples:64,focus:{arithmetic:4}});
assert.deepEqual(focused.validation,base.validation);assert.deepEqual(focused.test,base.test);
assert.ok(focused.stats.domains.counts.train.arithmetic>base.stats.domains.counts.train.arithmetic*2);
assert.equal(O.serializeSession(session),before);assert.equal(O.SESSION_SCHEMA,'gg.cloud-omni.session.v1');
const measured=base.train.groups.map(group=>group==='science'?8:1),feedback=O.collectFeedback(base.train,measured);
assert.equal(feedback.losses.science,8);assert.ok(feedback.focus.science>feedback.focus.language);
assert.deepEqual(O.collectFeedback(base.train,{counts:feedback.counts,losses:feedback.losses}),feedback);
assert.deepEqual(O.collectFeedback(base.train,measured.map(()=>null)),{counts:{},losses:{},focus:{}});
assert.deepEqual(O.collectFeedback(base.train,{counts:{},losses:{}}),{counts:{},losses:{},focus:{}});
for(const focus of [null,[],{unknown:2},{logic:0},{logic:4.01},{logic:NaN},{logic:'2'}])
 assert.throws(()=>O.prepareDataset(session,{focus}),/OMNI_FOCUS_INVALID/);
for(const bad of [[],measured.map(()=>-1),{counts:{science:1},losses:{science:Infinity}},
 {counts:{other:1},losses:{other:1}},{counts:{science:0},losses:{science:1}},
 {counts:{science:1},losses:{logic:1}}])assert.throws(()=>O.collectFeedback(base.train,bad),/OMNI_FEEDBACK_INVALID/);
""")

    def test_extended_rows_and_legacy_short_text_replay_without_holdout_or_label_leaks(self):
        self.run_js(r"""
const initial=O.initSession(),base=O.prepareDataset(initial,{context:16}),held=raw(rows(base.test)[0],base.vocab);
assert.throws(()=>O.addMaterial(initial,JSON.stringify(held),{context:16}),/OMNI_MATERIAL_HELDOUT_ONLY/);
const safe={input:['q','2','3','_'],target:'5'},conflict={...safe,target:'6'},
 candidate={...initial,revision:1,materials:[{kind:'rows',value:[{...held,target:'φ'},safe,conflict,safe].map(row=>JSON.stringify(row)).join('\n')}]};
assert.ok(!O.requiredSymbols(candidate,{context:16}).includes('φ'));
const d=O.prepareDataset(candidate,{context:16});assert.deepEqual(d.validation,base.validation);assert.deepEqual(d.test,base.test);
assert.equal(d.stats.skippedHeldoutExamples,1);assert.equal(d.stats.skippedConflictExamples,1);assert.equal(d.stats.skippedDuplicateExamples,1);
assert.equal(d.stats.replay,1);assert.equal(d.stats.unknownTargets,0);
for(const width of [4,8,16]){
 const input=Array(width).fill('q');input[width-1]='2';const added=O.addMaterial(initial,JSON.stringify({input,target:'5'}),{context:16});
 assert.equal(JSON.parse(added.session.materials[0].value).input.length,width);
 const next=O.prepareDataset(JSON.parse(O.serializeSession(added.session)),{context:16}),at=next.train.groups.indexOf('replay');
 assert.ok(at>=0);assert.deepEqual(raw(rows(next.train)[at],next.vocab).input,[...Array(16-width).fill(' '),...input]);
 assert.ok(O.sessionBytes(added.session)<=8192);
}
const old=O.addMaterial(initial,'abcde').session,restored=O.prepareDataset(old,{context:16});
assert.equal(restored.stats.replay,1);assert.equal(old.materials[0].value,'abcde');
assert.equal(O.addMaterial(initial,'abcde',{context:16}).admission.trainingExamples,1);
for(const width of [3,17])assert.throws(()=>O.addMaterial(initial,JSON.stringify({input:Array(width).fill('q'),target:'5'}),{context:16}),/OMNI_ROW_INVALID/);
""")

    def test_observations_append_unpadded_text_and_keep_explicit_input_independent(self):
        self.run_js(r"""
const model={vocab:[...O.OMNI_VOCAB],context:16},decode=input=>Array.from(input,i=>model.vocab[i]).join('');
const observed=O.encodeObservation('Hej',model);assert.equal(observed.append,true);assert.equal(decode(observed.input),'hej');
assert.equal(decode(O.encodeInput('Hej',model)),'             hej');
for(const value of [['x','0','1','1'],{input:['x','0','1','1']},'["x","0","1","1"]']){
 const out=O.encodeObservation(value,model);assert.equal(out.append,false);assert.equal(decode(out.input),'            x011');
}
const long=O.encodeObservation('abcdefghijklmnopqr',model);assert.equal(long.input.length,16);assert.equal(decode(long.input),'cdefghijklmnopqr');
for(const bad of ['', 'φφφ', {input:['x','0']},Array(17).fill('x')])assert.throws(()=>O.encodeObservation(bad,model),/OMNI_/);
""")

    def test_actual_mixed_learning_and_new_material_continue_one_existing_model(self):
        output=self.run_js(r"""
const initial=O.initSession(),first=O.prepareDataset(initial),model=L.createModel(first.vocab,{context:4,hidden:16,seed:20261204});
const before=L.evaluate(model,first.validation),original=plain(model);
const trained=await L.trainAsync(model,first,{updates:600,learningRate:.25,budgetMs:30000});
assert.equal(trained.status,'PASS');assert.equal(trained.model.steps,600);assert.equal(plain(model),original);
const after=L.evaluate(trained.model,first.validation);assert.ok(after.loss<before.loss-.2);
const checkpoint=plain(trained.model),added=O.addMaterial(initial,corpus),next=O.prepareDataset(added.session);
assert.equal(plain(trained.model),checkpoint);assert.deepEqual(next.vocab,trained.model.vocab);
const continued=await L.trainAsync(trained.model,next,{updates:100,learningRate:.2,budgetMs:30000});
assert.equal(continued.status,'PASS');assert.equal(continued.model.steps,700);assert.equal(continued.model.hidden,16);
assert.equal(continued.model.seed,model.seed);assert.notDeepEqual(continued.model.output,trained.model.output);
console.log(JSON.stringify({train:first.train.count,validation:first.validation.count,test:first.test.count,
 validationLossBefore:before.loss,validationLossAfter:after.loss,stepsBefore:trained.model.steps,stepsAfter:continued.model.steps,
 appendedExamples:added.admission.acceptedExamples,sessionBytes:O.sessionBytes(added.session),neurons:continued.model.hidden}));
""")
        metrics=json.loads(output)
        self.assertEqual(metrics['stepsAfter'],700)
        print('Unified mixed CPU evidence: '+json.dumps(metrics,separators=(',',':')))


if __name__=='__main__':unittest.main()
