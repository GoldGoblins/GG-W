"""The own byte decoder receives all six existing authored knowledge splits.

Production JavaScript runs in the established ArtifactBudget-owned Node
fixture. No model or corpus copies are retained on disk.
"""
import unittest

from tests import test_game_engine_cloud_omni as fixture


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudCausalKnowledgeTests(unittest.TestCase):
    def run_js(self, source):
        return fixture.RelationCloudOmniTests.run_js(self, source)

    def test_six_domains_use_exact_authored_training_and_heldout_targets(self):
        self.run_js(r"""
const session=O.initSession(),source=O.prepareDataset(session,{context:16,maxExamples:2048}),
 markers={language:'l',arithmetic:'a',logic:'o',geometry:'g',science:'n',state:'t'},
 rendered=(name,dataset=source)=>Array.from({length:dataset[name].count},(_,i)=>{
  const group=dataset[name].groups[i],input=Array.from(dataset[name].contexts.subarray(i*16,(i+1)*16),id=>dataset.vocab[id]).join(''),
   target=dataset.vocab[dataset[name].targets[i]];
  return {group,input:'@'+markers[group]+':'+(group==='language'?input:input.trimStart())+'=',target};
 }),training=new Set(),validation=new Set(rendered('validation').map(JSON.stringify)),
 test=new Set(rendered('test').map(JSON.stringify)),
 protectedInputs=new Set([...rendered('validation'),...rendered('test')].map(row=>row.group+'|'+row.input));
// Reconstruct the authored TRAIN source through the public rotating legacy
// sampler. Its largest gaps are 27 rows; these 32 offsets cover every source
// row without borrowing any validation/test answers.
for(let trainRound=0;trainRound<32;trainRound++){
 const rotating=O.prepareDataset(session,{context:16,maxExamples:2048,trainRound});
 for(const row of rendered('train',rotating))training.add(JSON.stringify(row));
}
assert.equal(training.size,source.stats.trainCoverage.available);assert.equal(training.size,1718);
for(let round=0;round<24;round++){
 const d=O.causalKnowledgeDataset(session,{round});
 assert.deepEqual(d.groups,['language','arithmetic','logic','geometry','science','state']);assert.equal(d.train.length,6);assert.equal(d.validation.length,12);
 for(const group of d.groups){assert.equal(d.train.filter(row=>row.group===group).length,1);assert.equal(d.validation.filter(row=>row.group===group).length,2);}
 for(const row of d.train){assert.ok(training.has(JSON.stringify(row)));assert.ok(!validation.has(JSON.stringify(row)));assert.ok(!test.has(JSON.stringify(row)));
  assert.ok(!protectedInputs.has(row.group+'|'+row.input));}
 for(const row of d.validation)assert.ok(validation.has(JSON.stringify(row)));
 const heldoutInputs=new Set(d.validation.map(row=>row.group+'|'+row.input));
 for(const row of d.train)assert.ok(!heldoutInputs.has(row.group+'|'+row.input));
 for(const row of [...d.train,...d.validation]){assert.ok(new TextEncoder().encode(row.input+row.target).length+1<=32);assert.ok(!row.input.includes('�')&&!row.target.includes('�'));}
}
assert.notDeepEqual(O.causalKnowledgeDataset(session,{round:0}).train,O.causalKnowledgeDataset(session,{round:1}).train);
assert.deepEqual(O.causalKnowledgeDataset(session,{round:0}).validation,O.causalKnowledgeDataset(session,{round:0xffffffff}).validation);
""")

    def test_unicode_replay_keeps_literal_codepoints_without_unknown_placeholders(self):
        self.run_js(r"""
const text='日本語の文章と数学の関係を学びます。🌱',session=O.addMaterial(O.initSession(),text).session,before=plain(session),seen=new Set();
for(let round=0;round<40;round++){
 const d=O.causalKnowledgeDataset(session,{round}),replay=d.train.find(row=>row.group==='replay');
 assert.ok(replay);assert.ok(replay.input.startsWith('@r:'));assert.ok(text.includes(replay.input.slice(3)+replay.target));
 assert.equal(Array.from(replay.target).length,1);assert.ok(!replay.input.includes('�')&&!replay.target.includes('�'));
 assert.ok(new TextEncoder().encode(replay.input+replay.target).length+1<=32);seen.add(replay.target);
 assert.equal(d.train.filter(row=>row.group!=='replay').length,6);
 assert.deepEqual(d.validation,O.causalKnowledgeDataset(O.initSession()).validation);
}
assert.ok(seen.size>8);assert.ok(seen.has('🌱'));assert.equal(plain(session),before);
const literal={...O.initSession(),revision:1,materials:[{kind:'text',value:'日\ue103字🌱'}]},
 preserved=O.causalKnowledgeDataset(literal,{round:0}).train.at(-1);
assert.equal(preserved.target,'\ue103');assert.equal(preserved.input,'@r:日');
""")

    def test_consecutive_workbench_rounds_cover_every_authored_training_row_without_touching_heldout(self):
        self.run_js(r"""
const session=O.initSession(),groups=O.CAUSAL_KNOWLEDGE_DOMAINS,
 sets=()=>Object.fromEntries(groups.map(group=>[group,new Set()])),
 expected=sets(),consecutive=sets(),skipped=sets(),heldout=O.causalKnowledgeDataset(session).validation,
 sizes={language:1101,arithmetic:93,logic:42,geometry:158,science:170,state:154};
// The Workbench's first completed attempt requests round1. Its production
// request seam is tested separately with real train/apply worker packets.
// Every authored row must remain reachable, including all 1,101 language
// examples rather than the legacy batch's 42 representatives.
for(let pass=1;pass<=sizes.language;pass++){
 const base=O.causalKnowledgeDataset(session,{round:pass-1}),
  actual=O.causalKnowledgeDataset(session,{round:pass}),
  old=O.causalKnowledgeDataset(session,{round:2*pass-1});
 for(const row of base.train)expected[row.group].add(plain(row));
 for(const row of actual.train)consecutive[row.group].add(plain(row));
 for(const row of old.train)skipped[row.group].add(plain(row));
 assert.deepEqual(actual.validation,heldout);
 const protectedInputs=new Set(heldout.map(row=>row.group+'|'+row.input));
 for(const row of actual.train)assert.ok(!protectedInputs.has(row.group+'|'+row.input));
}
for(const group of groups){
 assert.equal(expected[group].size,sizes[group]);
 assert.deepEqual(consecutive[group],expected[group],group+' must receive the entire authored cycle');
 assert.equal(skipped[group].size,sizes[group]%2?sizes[group]:sizes[group]/2,
  'double-counted rounds omit half of each even-sized authored pool');
}
const language=[...expected.language].map(JSON.parse),histogram={};
for(const row of language)histogram[row.target]=(histogram[row.target]??0)+1;
assert.equal(histogram.d,41);assert.equal(histogram.m,25);assert.equal(histogram['å'],26);
assert.equal(histogram['ä'],23);assert.equal(histogram['ö'],23);
for(const row of language)assert.ok(new TextEncoder().encode(row.input+row.target).length+1<=32);
// A 24-row balanced batch still contains four examples per domain. Offset
// rotation covers complete domain pools without enlarging a work item.
const balanced=sets();
for(let round=0;round<Math.ceil(sizes.language/4);round++){
 const d=O.causalKnowledgeDataset(session,{round,examplesPerDomain:4});assert.equal(d.train.length,24);
 for(const row of d.train)balanced[row.group].add(plain(row));assert.deepEqual(d.validation,heldout);
}
for(const group of groups)assert.deepEqual(balanced[group],expected[group]);
""")

    def test_structured_material_stays_exact_and_fixed_heldout_inputs_are_excluded(self):
        self.run_js(r"""
const session={...O.initSession(),revision:2,materials:[{kind:'rows',value:JSON.stringify({input:['q','7','2','_'],target:'φ'})}]},
 result=O.causalKnowledgeDataset(session),replay=result.train.find(row=>row.group==='replay');
assert.deepEqual(replay,{group:'replay',input:'@r:q72_=',target:'φ'});
const base=O.prepareDataset(O.initSession(),{context:16,maxExamples:2048}),
 heldout=Array.from(base.validation.contexts.subarray(16,32),id=>base.vocab[id]),target=base.vocab[base.validation.targets[1]],
 protectedSession={...O.initSession(),revision:1,materials:[{kind:'rows',value:JSON.stringify({input:heldout,target})}]};
assert.equal(O.causalKnowledgeDataset(protectedSession).train.length,6);
// Reusing heldout answer text as a raw next-character window is filtered too.
const i=base.validation.groups.findIndex(group=>group==='language'),rawInput=Array.from(base.validation.contexts.subarray(i*16,(i+1)*16),id=>base.vocab[id]).join(''),
 rawTarget=base.vocab[base.validation.targets[i]],rawSession={...O.initSession(),revision:1,materials:[{kind:'text',value:rawInput+rawTarget}]};
for(let round=0;round<20;round++){
 const row=O.causalKnowledgeDataset(rawSession,{round}).train.find(row=>row.group==='replay');
 if(row)assert.ok(!(row.input.slice(3)+row.target).includes(rawInput));
}
""")

    def test_qwen4_training_rows_rotate_with_existing_material_and_preserve_every_panel(self):
        self.run_js(r"""
import {readFileSync} from 'node:fs';
const seed=JSON.parse(readFileSync('knowledge/datasets/geometric-teacher-seed.json','utf8')),
 teacher=seed.train.filter(row=>row.teacher==='Qwen/Qwen4-35B-A3B-FP8').sort((a,b)=>a.taskIndex-b.taskIndex),
 material=teacher.map(row=>JSON.stringify({input:[...row.studentPrefix],target:row.target})).join('\n'),
 opts={context:32,examplesPerDomain:2,trainingSelection:'spread',progressiveStage:0,validationPerDomain:4,anchorValidation:true};
assert.equal(teacher.length,12);assert.ok(teacher.every((r,i)=>r.taskIndex===2*i));
for(const n of [2,3,4]){
 let source=O.initSession();
 for(let i=1;i<n;i++)source=O.addMaterial(source,'material '+i+' innehåller '+i+' tecken',{context:16}).session;
 const {admission,session}=O.addMaterial(source,material,{context:16});
 assert.equal(admission.acceptedExamples,12);assert.ok(admission.representable);assert.equal(admission.evictedMaterials,0);
 assert.deepEqual(session.materials.slice(0,-1),source.materials);
 for(let round=0;round<12*n;round++){
  const options={...opts,round},d=O.causalKnowledgeDataset(session,options),base=O.causalKnowledgeDataset(O.initSession(),options);
  assert.deepEqual(await O.causalKnowledgeDatasetAsync(session,options),d);
  const replay=d.train.filter(row=>row.group==='replay');assert.equal(replay.length,1);
  assert.deepEqual({...d,train:d.train.filter(row=>row.group!=='replay')},base);
  if(round%n===n-1){
   const expected=teacher[Math.floor(round/n)];
   assert.deepEqual(replay[0],{group:'replay',input:expected.input,target:expected.target});
  }else assert.ok(!seed.holdout.some(row=>row.input===replay[0].input));
 }
}
""")

    def test_optional_qwen4_stream_includes_only_train_and_preserves_user_replay(self):
        self.run_js(r"""
import {readFileSync} from 'node:fs';
const seed=JSON.parse(readFileSync('knowledge/datasets/geometric-teacher-seed.json','utf8')),
 teacher=seed.train.filter(row=>row.teacher==='Qwen/Qwen4-35B-A3B-FP8').sort((a,b)=>a.taskIndex-b.taskIndex),
 session=O.addMaterial(O.initSession(),corpus,{context:16}).session,initial=O.serializeSession(session),
 settings={context:32,examplesPerDomain:4,trainingSelection:'spread',validationPerDomain:4,anchorValidation:true};
for(let round=0;round<48;round++){
 const options={...settings,round,progressiveStage:Math.floor(round/12)},request={...options,qwen4:'one'},
  baseline=O.causalKnowledgeDataset(session,options),next=O.causalKnowledgeDataset(session,request),
  expected=teacher[round%12],asyncData=O.causalKnowledgeDatasetAsync(session,request);
 delete request.qwen4;
 assert.deepEqual(await asyncData,next);assert.deepEqual(O.causalKnowledgeDataset(session,request),baseline);
 assert.equal(next.train.length,32);assert.ok(next.train.every(row=>!seed.holdout.some(h=>h.input===row.input)));
 const added=next.train.pop();assert.deepEqual(added,{group:'replay',input:expected.input,target:expected.target});
 assert.deepEqual(baseline.teacherCounts,{qwen4:0,chatgpt:0});
 assert.deepEqual(next,{...baseline,teacherCounts:{qwen4:1,chatgpt:0}});added.input='changed';
}
assert.equal(O.serializeSession(session),initial);
const custom=O.addMaterial(session,JSON.stringify({input:[...teacher[0].studentPrefix],target:'x'}),{context:16}).session;
for(const round of [0,1,12]){
 const options={...settings,round},d=O.causalKnowledgeDataset(custom,{...options,qwen4:'one'});
 assert.ok(!d.train.some(row=>row.input===teacher[0].input&&row.target===teacher[0].target));
 if(round===1)assert.ok(d.train.some(row=>row.target==='x'&&row.input===teacher[0].input));
 else assert.deepEqual(d,O.causalKnowledgeDataset(custom,options));
}
const sweep={...settings,round:0,examplesPerDomain:2,progressiveStage:0},full={...sweep,qwen4:'all'},
 baseline=O.causalKnowledgeDataset(session,sweep),next=await O.causalKnowledgeDatasetAsync(session,full),
 teacherRows=teacher.map(row=>({group:'replay',input:row.input,target:row.target}));
assert.deepEqual(next,{...baseline,teacherCounts:{qwen4:12,chatgpt:0},train:[...baseline.train,...teacherRows]});assert.equal(next.train.length,31);
assert.deepEqual(O.causalKnowledgeDataset(custom,full).train.slice(-11),teacherRows.slice(1));
assert.throws(()=>O.causalKnowledgeDataset(session,{...settings,qwen4:'all'}),/OMNI_CAUSAL_EXAMPLES_INVALID/);
assert.throws(()=>O.causalKnowledgeDataset(session,{qwen4:1}),/OMNI_CAUSAL_OPTIONS_INVALID/);
""")

    def test_chatgpt_training_rotates_six_domains_without_displacing_replay_or_controls(self):
        self.run_js(r"""
const session=O.addMaterial(O.initSession(),corpus,{context:16}).session,before=O.serializeSession(session),
 settings={context:32,anchorValidation:true,validationPerDomain:4,progressiveStage:0};
assert.equal(O.CHATGPT_CONTEXT,29);
for(const [examplesPerDomain,qwen4] of [[4,'one'],[2,undefined],[1,undefined]]){
 const seen=new Set();
 for(let round=0;round<17;round++){
  const opt={...settings,examplesPerDomain,qwen4,round,trainingSelection:qwen4?'spread':'sequential',progressiveStage:round%4},
   normal=O.causalKnowledgeDataset(session,opt),request={...opt,chatgpt:true},
   joint=O.causalKnowledgeDataset(session,request),pending=O.causalKnowledgeDatasetAsync(session,request);
  request.chatgpt=false;
  assert.deepEqual(await pending,joint);assert.deepEqual(O.causalKnowledgeDataset(session,request),normal);
  const {train,...checks}=joint,{train:original,...prior}=normal;
  assert.deepEqual(checks,{...prior,teacherCounts:{qwen4:qwen4?1:0,chatgpt:6}});assert.ok(train.length<=32);
  const width=Math.max(2,examplesPerDomain);
  assert.deepEqual(train.slice(6*width),original.slice(6*examplesPerDomain));
  assert.equal(new Set(train.map(r=>r.input)).size,train.length);
  for(const [i,group] of joint.groups.entries()){
   const answer=train[(i+1)*width-1];
   assert.equal(answer.group,group);assert.equal(train[i*width].group,group);
   assert.ok(Buffer.byteLength(answer.input+answer.target)+1<=O.CHATGPT_CONTEXT);
   assert.ok(![...original,...checks.validation,...checks.discoveryValidation,...checks.discoveryRetentionValidation]
    .some(r=>r.input===answer.input));
   seen.add(answer.input);
  }
 }
 assert.equal(seen.size,102);
}
const sweep={...settings,examplesPerDomain:2,qwen4:'all',trainingSelection:'spread'},
 baseline=O.causalKnowledgeDataset(session,sweep),rotated=new Set();
for(let chatgptRound=0;chatgptRound<102;chatgptRound++){
 const data=O.causalKnowledgeDataset(session,{...sweep,chatgpt:true,chatgptRound});
 assert.equal(data.train.length,32);
 const [answer]=data.train.splice(12,1);
 assert.deepEqual(data,{...baseline,teacherCounts:{qwen4:12,chatgpt:1}});
 assert.equal(answer.group,data.groups[chatgptRound%6]);
 rotated.add(answer.input);
}
assert.equal(rotated.size,102);
assert.equal(O.serializeSession(session),before);
const custom=O.addMaterial(O.initSession(),JSON.stringify({input:[...'plural:katt'],target:'z'}),{context:16}).session,
 corrected=O.causalKnowledgeDataset(custom,{...settings,examplesPerDomain:4,chatgpt:true});
assert.ok(!corrected.train.some(r=>r.input==='@l:plural:katt='));
assert.ok(corrected.train.some(r=>r.input==='@r:plural:katt='&&r.target==='z'));
assert.deepEqual(O.causalKnowledgeDataset(custom,{...sweep,chatgpt:true}),O.causalKnowledgeDataset(custom,sweep));
const small={context:O.CHATGPT_CONTEXT-1};
assert.deepEqual(O.causalKnowledgeDataset(session,{...small,chatgpt:true}),O.causalKnowledgeDataset(session,small));
assert.throws(()=>O.causalKnowledgeDataset(session,{chatgpt:1}),/OMNI_CAUSAL_OPTIONS_INVALID/);
assert.throws(()=>O.causalKnowledgeDataset(session,{chatgpt:true,chatgptRound:-1}),/OMNI_CAUSAL_ROUND_INVALID/);
""")

    def test_ownership_options_bounds_and_context_failure_are_explicit(self):
        self.run_js(r"""
const s=O.initSession(),a=O.causalKnowledgeDataset(s),expected=plain(a);
a.groups.fill('poison');a.train[0].input='poison';a.validation[0].target='poison';
assert.equal(plain(O.causalKnowledgeDataset(s)),expected);
const wider=O.causalKnowledgeDataset(s,{context:64,examplesPerDomain:4,validationPerDomain:4});
assert.equal(wider.train.length,24);assert.equal(wider.validation.length,24);
for(const options of [{round:-1},{round:0x100000000},{round:NaN},{context:1},{context:257},{examplesPerDomain:0},{validationPerDomain:5},{secret:true}])
 assert.throws(()=>O.causalKnowledgeDataset(s,options),/OMNI_CAUSAL_/);
assert.throws(()=>O.causalKnowledgeDataset(s,{context:8}),/OMNI_CAUSAL_CONTEXT_TOO_SMALL/);
""")

    def test_async_matches_sync_and_captures_material_before_yield(self):
        self.run_js(r"""
const session=O.addMaterial(O.initSession(),'日本語の文章と数学の関係を学びます。').session,options={round:5,context:32},expected=O.causalKnowledgeDataset(session,options);let calls=0;
const result=await O.causalKnowledgeDatasetAsync(session,options,{sliceMs:0,yieldControl:()=>{calls++;session.materials[0].value='changed';options.round=99;return Promise.resolve();}});
assert.ok(calls>0);assert.deepEqual(result,expected);
await assert.rejects(O.causalKnowledgeDatasetAsync(O.initSession(),{}, {isCancelled:()=>true}),/OMNI_CANCELLED/);
""")

    def test_full_training_pool_preserves_golden_heldout_and_returned_ownership(self):
        self.run_js(r"""
const {createHash}=await import('node:crypto'),digest=value=>createHash('sha256').update(plain(value)).digest('hex'),
 a='92343f05f7d28ebbced5573c8f39a5bdb91d03fac28e7b1adce7a9a5f1b63453',
 b='00a27ac3b7a9703919b6eef29249bf2899c93917ce775281b9e11f250c37d532',
 short='52800e360e61d4c9fd3b76a39060191b89eac9addba3ef74e6cbbb43cdec54b4',
 // Frozen pre-repair validation only. TRAIN deliberately expands to the
 // complete authored pool; heldout rows and targets must remain identical.
 expected=[a,short,short,a,b,b,a,b,b,a,b,b],
 session={...O.initSession(),revision:2,materials:[{kind:'text',value:'日本語の文章と数学の関係を学びます。🌱'},
  {kind:'rows',value:JSON.stringify({input:['q','7','2','_'],target:'φ'})}]};
let index=0;
for(const context of [24,32,64,256])for(const round of [0,7,0xffffffff]){
 const options={context,round,examplesPerDomain:round%3+1,validationPerDomain:round%4+1},
  actual=O.causalKnowledgeDataset(session,options),wanted=expected[index++];
 assert.equal(digest(actual.validation),wanted);const owned=digest(actual);
 actual.groups.fill('poison');actual.train[0].input='poison';actual.validation[0].target='poison';
 assert.equal(digest(O.causalKnowledgeDataset(session,options)),owned);
 let yields=0;const asynchronous=await O.causalKnowledgeDatasetAsync(session,options,
  {sliceMs:0,yieldControl:()=>{yields++;return Promise.resolve();}});
 assert.equal(digest(asynchronous),owned);assert.equal(digest(asynchronous.validation),wanted);assert.ok(yields>0);
 const noReplay=O.causalKnowledgeDataset(O.initSession(),options);
 assert.ok(noReplay.train.every(row=>row.group!=='replay'));
 assert.deepEqual(noReplay.validation,asynchronous.validation);
}
""")

    def test_single_private_context_cache_preserves_async_validation_and_cancel_boundaries(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url);
let source=await readFile(url,'utf8');
for(const [signature,count] of [
 ['function causalSeed(source,context){','built'],
 ['function* datasetSteps(session,vocab,context,maxExamples,trainRound,focus){','prepared']]){
 assert.ok(source.includes(signature));source=source.replace(signature,signature+'globalThis.__causalSeedProbe.'+count+'++;');
}
source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
globalThis.__causalSeedProbe={built:0,prepared:0};
try{
 const Cached=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),session=Cached.initSession();
 let cancelled=false,yields=0;
 await assert.rejects(Cached.causalKnowledgeDatasetAsync(session,{},
  {yieldControl:()=>{cancelled=true;return Promise.resolve();},isCancelled:()=>cancelled}),/OMNI_CANCELLED/);
 assert.deepEqual(globalThis.__causalSeedProbe,{built:0,prepared:0});
 const wanted=Cached.causalKnowledgeDataset(session,{context:32,round:7});
 assert.deepEqual(globalThis.__causalSeedProbe,{built:1,prepared:1});
 for(const control of [{yieldControl:1},{isCancelled:1},{sliceMs:-1},{sliceMs:17},{sliceMs:NaN}])
  await assert.rejects(Cached.causalKnowledgeDatasetAsync(session,{},control),/OMNI_ASYNC_OPTIONS_INVALID/);
 cancelled=false;
 await assert.rejects(Cached.causalKnowledgeDatasetAsync(session,{},
  {yieldControl:()=>{yields++;cancelled=true;return Promise.resolve();},isCancelled:()=>cancelled}),/OMNI_CANCELLED/);
 assert.equal(yields,1);assert.deepEqual(globalThis.__causalSeedProbe,{built:1,prepared:1});
 // A handoff can replace the one cached context. The in-flight caller still
 // owns its immutable source and must finish the originally captured job.
 const actual=await Cached.causalKnowledgeDatasetAsync(session,{context:32,round:7},
  {yieldControl:()=>{Cached.causalKnowledgeDataset(session,{context:64});return Promise.resolve();}});
 assert.deepEqual(actual,wanted);assert.deepEqual(globalThis.__causalSeedProbe,{built:2,prepared:2});
 assert.deepEqual(Cached.causalKnowledgeDataset(session,{context:32,round:7}),wanted);
 assert.deepEqual(globalThis.__causalSeedProbe,{built:3,prepared:3});
 for(let round=0;round<12;round++)Cached.causalKnowledgeDataset(session,{context:32,round,examplesPerDomain:4});
 assert.deepEqual(globalThis.__causalSeedProbe,{built:3,prepared:3});
 // The cache contains immutable authored POOLS, not a selected panel. Plan
 // changes must select fresh results without retaining/reusing another plan.
 const original=Cached.causalKnowledgeDataset(session,{context:32}).validation;
 for(const validationPerDomain of [2,3,4]){
  const plan={context:32,validationPerDomain,anchorValidation:true},data=Cached.causalKnowledgeDataset(session,plan);
  assert.equal(data.validation.length,6*validationPerDomain);assert.deepEqual(data.anchorValidation,original);
  assert.deepEqual(await Cached.causalKnowledgeDatasetAsync(session,plan,{yieldControl:()=>Promise.resolve()}),data);
 }
 assert.deepEqual(Object.keys(Cached.causalKnowledgeDataset(session,{context:32,validationPerDomain:1})),['groups','train','validation']);
 assert.deepEqual(globalThis.__causalSeedProbe,{built:3,prepared:3});
}finally{delete globalThis.__causalSeedProbe;}
""")

    def test_explicit_broader_panel_keeps_the_original_anchor_rows_nested_and_independent(self):
        self.run_js(r"""
const session=O.initSession(),groups=O.CAUSAL_KNOWLEDGE_DOMAINS;
for(const context of [24,32,64,256]){
 const original=O.causalKnowledgeDataset(session,{context,validationPerDomain:2}),baseline=plain(original.validation),
  legacy=O.causalKnowledgeDataset(session,{context,examplesPerDomain:4,validationPerDomain:4});
 for(const round of [0,7,0xffffffff]){
  let previous=new Set();
  for(const validationPerDomain of [2,3,4]){
   const data=O.causalKnowledgeDataset(session,{context,round,examplesPerDomain:4,validationPerDomain,anchorValidation:true}),
    selected=new Set(data.validation.map(plain));
   assert.equal(plain(data.anchorValidation),baseline,'historical anchors must remain the original EXACT two authored rows per domain');
   assert.equal(data.train.length,24);assert.equal(data.validation.length,6*validationPerDomain);
   assert.deepEqual(data.validationCoverage,{domains:6,perDomain:validationPerDomain,examples:6*validationPerDomain,anchorPerDomain:2,anchorExamples:12});
   for(const row of previous)assert.ok(selected.has(row),'a broader explicit panel must retain the smaller panel');previous=selected;
   for(const group of groups){assert.equal(data.validation.filter(row=>row.group===group).length,validationPerDomain);
    assert.equal(data.anchorValidation.filter(row=>row.group===group).length,2);}
   for(const row of data.anchorValidation){const match=data.validation.find(value=>plain(value)===plain(row));assert.ok(match);assert.notEqual(match,row);}
   for(const row of data.train)assert.ok(!selected.has(plain(row)),'training cannot receive a broader heldout row');
   if(validationPerDomain===4){assert.deepEqual(data.validation,legacy.validation,'the existing four-row fixed selection stays exact');
    const sameRound=O.causalKnowledgeDataset(session,{context,round,examplesPerDomain:4,validationPerDomain:4});assert.deepEqual(data.train,sameRound.train);}
   const wanted=plain(data),anchors=plain(data.anchorValidation),broader=plain(data.validation);
   data.validation[0].target='poison';assert.equal(plain(data.anchorValidation),anchors);
   data.anchorValidation[1].input='poison';assert.equal(plain(data.validation.slice(1)),plain(JSON.parse(broader).slice(1)));
   data.validationCoverage.perDomain=99;data.groups.fill('poison');
   assert.equal(plain(O.causalKnowledgeDataset(session,{context,round,examplesPerDomain:4,validationPerDomain,anchorValidation:true})),wanted);
  }
 }
 const absent=O.causalKnowledgeDataset(session,{context}),disabled=O.causalKnowledgeDataset(session,{context,anchorValidation:false});
 assert.deepEqual(disabled,absent);assert.deepEqual(Object.keys(absent),['groups','train','validation']);
}
for(const anchorValidation of [null,0,1,'true',[],{}])assert.throws(()=>O.causalKnowledgeDataset(session,{anchorValidation}),/OMNI_CAUSAL_OPTIONS_INVALID/);
assert.throws(()=>O.causalKnowledgeDataset(session,{anchorValidation:true,validationPerDomain:1}),/OMNI_CAUSAL_EXAMPLES_INVALID/);
""")

    def test_broader_panel_replay_exclusion_covers_extra_heldout_and_async_capture(self):
        self.run_js(r"""
const base=O.initSession(),source=O.prepareDataset(base,{context:16,maxExamples:2048}),
 markers={language:'l',arithmetic:'a',logic:'o',geometry:'g',science:'n',state:'t'},
 old=O.causalKnowledgeDataset(base),options={round:5,context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true},
 broad=O.causalKnowledgeDataset(base,options),oldRows=new Set(old.validation.map(plain)),
 extra=broad.validation.find(row=>!oldRows.has(plain(row))&&row.group!=='language');assert.ok(extra);
let protectedMaterial=null;
for(let index=0;index<source.validation.count;index++){
 const group=source.validation.groups[index],input=Array.from(source.validation.contexts.subarray(index*16,(index+1)*16),id=>source.vocab[id]),
  target=source.vocab[source.validation.targets[index]],row={group,input:'@'+markers[group]+':'+(group==='language'?input.join(''):input.join('').trimStart())+'=',target};
 if(plain(row)===plain(extra)){protectedMaterial={kind:'rows',value:JSON.stringify({input,target})};break;}
}
assert.ok(protectedMaterial);const protectedSession={...base,revision:1,materials:[protectedMaterial]};
for(let round=0;round<12;round++){
 const data=O.causalKnowledgeDataset(protectedSession,{...options,round});assert.equal(data.train.length,24,'a newly checked heldout cannot leak through replay');
 assert.deepEqual(data.validation,broad.validation);assert.deepEqual(data.anchorValidation,old.validation);
}
const session=O.addMaterial(base,'Literal independent replay material.').session,wanted=O.causalKnowledgeDataset(session,options);let calls=0;
const result=await O.causalKnowledgeDatasetAsync(session,options,{sliceMs:0,yieldControl:()=>{
 calls++;session.materials[0].value='changed';options.anchorValidation=false;options.validationPerDomain=1;options.round=99;return Promise.resolve();}});
assert.ok(calls>0);assert.deepEqual(result,wanted);
await assert.rejects(O.causalKnowledgeDatasetAsync(base,{validationPerDomain:4,anchorValidation:true},{isCancelled:()=>true}),/OMNI_CANCELLED/);
""")

    def test_opt_in_spread_batches_visit_every_train_row_without_changing_counts_or_panels(self):
        self.run_js(r"""
const session=O.initSession(),groups=O.CAUSAL_KNOWLEDGE_DOMAINS,
 sizes={language:1101,arithmetic:93,logic:42,geometry:158,science:170,state:154},
 pool=Object.fromEntries(groups.map(group=>[group,new Set()])),visited=Object.fromEntries(groups.map(group=>[group,new Set()])),
 plan={context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true},
 fixed=O.causalKnowledgeDataset(session,plan);
for(let round=0;round<sizes.language;round++)for(const row of O.causalKnowledgeDataset(session,{round}).train)pool[row.group].add(plain(row));
for(const group of groups)assert.equal(pool[group].size,sizes[group]);
let sawConditionalLanguage=false;
for(let round=0;round<sizes.language;round++){
 const data=O.causalKnowledgeDataset(session,{...plan,round,trainingSelection:'spread'});
 assert.equal(data.train.length,24);assert.deepEqual(data.validation,fixed.validation);assert.deepEqual(data.anchorValidation,fixed.anchorValidation);
 for(const group of groups){const rows=data.train.filter(row=>row.group===group);assert.equal(rows.length,4);
  assert.equal(new Set(rows.map(plain)).size,4,'a spread batch cannot duplicate a TRAIN row');
  for(const row of rows){const key=plain(row);assert.ok(pool[group].has(key),'only original authored TRAIN rows may be selected');visited[group].add(key);
   if(round<32&&group==='language'&&row.input.endsWith('?out='))sawConditionalLanguage=true;}
 }
}
for(const group of groups)assert.deepEqual(visited[group],pool[group],group+' must retain every TRAIN row, including even-sized pool positions');
assert.ok(sawConditionalLanguage,'the early spread rotation must reach the conditional-language tail as well as natural text');
for(const round of [0,7,0xffffffff])for(const examplesPerDomain of [1,2,3,4]){
 const options={...plan,round,examplesPerDomain},sequential=O.causalKnowledgeDataset(session,options),
  explicit=O.causalKnowledgeDataset(session,{...options,trainingSelection:'sequential'}),
  spread=O.causalKnowledgeDataset(session,{...options,trainingSelection:'spread'});
 assert.deepEqual(explicit,sequential,'default TRAIN selection/return shape stays exact');
 assert.deepEqual(Object.keys(spread),Object.keys(sequential));assert.deepEqual(spread.validation,sequential.validation);
 assert.deepEqual(spread.anchorValidation,sequential.anchorValidation);assert.deepEqual(spread.validationCoverage,sequential.validationCoverage);
 for(const group of groups){const rows=spread.train.filter(row=>row.group===group);assert.equal(rows.length,examplesPerDomain);assert.equal(new Set(rows.map(plain)).size,examplesPerDomain);}
}
for(const group of groups){const first=O.causalKnowledgeDataset(session,{...plan,round:7,trainingSelection:'spread'}).train.filter(row=>row.group===group),
 repeat=O.causalKnowledgeDataset(session,{...plan,round:7+sizes[group],trainingSelection:'spread'}).train.filter(row=>row.group===group);
 assert.deepEqual(repeat,first,'one complete phase period is deterministic for each independent pool');}
for(const trainingSelection of [null,true,0,'Spread','random',[],{}])assert.throws(()=>O.causalKnowledgeDataset(session,{trainingSelection}),/OMNI_CAUSAL_OPTIONS_INVALID/);
""")

    def test_spread_selection_keeps_replay_owned_and_captures_options_before_async_yield(self):
        self.run_js(r"""
const session=O.addMaterial(O.initSession(),'Independent literal replay text.').session,
 options={round:17,context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true,trainingSelection:'spread'},
 wanted=O.causalKnowledgeDataset(session,options),sequential=O.causalKnowledgeDataset(session,{...options,trainingSelection:'sequential'});
assert.deepEqual(wanted.train.filter(row=>row.group==='replay'),sequential.train.filter(row=>row.group==='replay'));
assert.equal(wanted.train.filter(row=>row.group==='replay').length,1);let calls=0;
const result=await O.causalKnowledgeDatasetAsync(session,options,{sliceMs:0,yieldControl:()=>{
 calls++;options.trainingSelection='sequential';options.round=99;session.materials[0].value='changed';return Promise.resolve();}});
assert.ok(calls>0);assert.deepEqual(result,wanted);
const saved=plain(result),sessionCopy=O.addMaterial(O.initSession(),'Independent literal replay text.').session;
result.train[0].input='poison';result.validation[0].target='poison';result.anchorValidation[1].target='poison';
assert.equal(plain(O.causalKnowledgeDataset(sessionCopy,{round:17,context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true,trainingSelection:'spread'})),saved);
""")

    def test_progressive_rows_have_independently_verified_targets_and_bounded_fixed_splits(self):
        self.run_js(r"""
const session=O.initSession(),groups=O.CAUSAL_KNOWLEDGE_DOMAINS,
 plan={context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true,trainingSelection:'spread'},
 original=O.causalKnowledgeDataset(session,plan),panels=[],reserved=new Set();
function verified(row,stage){
 let match,answer;const bound=[8,16,32,64][stage];
 if(row.group==='language'){
  match=/^@l:copy:([a-h]+):(\d+),(\d+)=$/.exec(row.input);assert.ok(match);
  const [text,start,count]=[match[1],Number(match[2]),Number(match[3])];
  assert.equal(text.length,[3,4,6,8][stage]);assert.equal(count,[1,2,2,3][stage]);
  assert.ok(start>=0&&start+count<=text.length);answer=Array.from(text).filter((_,index)=>index>=start&&index<start+count).join('');
 }else if(row.group==='arithmetic'){
  match=/^@a:calc:([+*-])(\d+),(\d+)=$/.exec(row.input);assert.ok(match);
  const a=Number(match[2]),b=Number(match[3]);assert.ok(a<bound&&b<bound);
  if(match[1]==='+')answer=a+b;else if(match[1]==='-')answer=a>=b?a-b:b-a;
  else{answer=0;for(let repeat=0;repeat<b;repeat++)answer+=a;}
  answer=String(answer);
 }else if(row.group==='logic'){
  match=/^@o:bits:([xaomnr]):([01]+)=$/.exec(row.input);assert.ok(match);
  const bits=Array.from(match[2],Number);assert.equal(bits.length,[3,5,7,9][stage]);
  const total=bits.filter(Boolean).length,op=match[1];answer=String(Number(op==='x'?Boolean(total%2):op==='a'?bits.every(Boolean):
   op==='o'?bits.some(Boolean):op==='m'?bits.filter(Boolean).length>bits.filter(bit=>!bit).length:op==='n'?!bits.every(Boolean):!bits.some(Boolean)));
 }else if(row.group==='geometry'){
  match=/^@g:phase:(\d+):(\d+),(\d+),(\d+)=$/.exec(row.input);assert.ok(match);
  const [ring,a,b,origin]=match.slice(1).map(Number);assert.equal(ring,bound);assert.ok(a<ring&&b<ring&&origin<ring);
  const distance=point=>point>=origin?point-origin:ring-origin+point,left=distance(a),right=distance(b);
  answer=left===right?'e':left<right?'l':'g';
 }else if(row.group==='science'){
  match=/^@n:force:(\d+),(\d+)=$/.exec(row.input);assert.ok(match);
  const [mass,acceleration]=match.slice(1).map(Number);assert.ok(mass<bound&&acceleration<bound);
  let force=0;for(let tick=0;tick<acceleration;tick++)force+=mass;answer=String(force);
 }else{
  assert.equal(row.group,'state');match=/^@t:step:(\d+):(\d+):([0-7]+):([01]+)=$/.exec(row.input);assert.ok(match);
  const ring=Number(match[1]),deltas=Array.from(match[3],Number),committed=Array.from(match[4],Number);let state=Number(match[2]);
  assert.equal(ring,bound);assert.ok(state<ring);assert.equal(deltas.length,stage+1);assert.equal(committed.length,deltas.length);
  for(let index=0;index<deltas.length;index++)if(committed[index]){state+=deltas[index];while(state>=ring)state-=ring;}
  answer=String(state);
 }
 assert.equal(row.target,answer,'the target must come from the stated task, not a model answer');
 assert.ok(new TextEncoder().encode(row.input+row.target).length+1<=32);
 assert.deepEqual(Object.keys(row).sort(),['group','input','target']);
}
for(let stage=0;stage<4;stage++){
 const data=O.causalKnowledgeDataset(session,{...plan,progressiveStage:stage});assert.equal(data.discoveryValidation.length,6);
 assert.deepEqual(data.discoveryValidation.map(row=>row.group),groups);panels.push(structuredClone(data.discoveryValidation));
 for(const row of data.discoveryValidation){verified(row,stage);assert.ok(!reserved.has(row.input),'all stages reserve different INPUTS');reserved.add(row.input);}
 assert.deepEqual(data.validation,original.validation);assert.deepEqual(data.anchorValidation,original.anchorValidation);
 assert.deepEqual(data.curriculumCoverage,{stage,trainExamples:6,validationExamples:6,retentionExamples:stage*6,reservedValidationExamples:24,
  replayOverlap:0,skippedReplayMaterials:0,baseOverlap:0,supported:true,skipReason:null});
}
assert.equal(reserved.size,24);
// Exhaust the complete authored TRAIN cycle independently of progressive
// generation; none of those inputs can be a new discovery probe.
for(let round=0;round<1101;round++)for(const row of O.causalKnowledgeDataset(session,{round}).train)assert.ok(!reserved.has(row.input));
const legacy=O.prepareDataset(session,{context:16,maxExamples:2048}),markers={language:'l',arithmetic:'a',logic:'o',geometry:'g',science:'n',state:'t'},heldoutInputs=new Set();
for(const name of ['validation','test'])for(let index=0;index<legacy[name].count;index++){
 const group=legacy[name].groups[index],raw=Array.from(legacy[name].contexts.subarray(index*16,(index+1)*16),id=>legacy.vocab[id]).join('');
 heldoutInputs.add('@'+markers[group]+':'+(group==='language'?raw:raw.trimStart())+'=');
}
for(const input of reserved)assert.ok(!heldoutInputs.has(input));
for(let stage=0;stage<4;stage++)for(const round of [...Array.from({length:64},(_,i)=>i),0xffffffff]){
 const data=O.causalKnowledgeDataset(session,{...plan,round,progressiveStage:stage}),base=O.causalKnowledgeDataset(session,{...plan,round});
 assert.equal(data.train.length,30);assert.deepEqual(data.train.slice(0,24),base.train);
 assert.deepEqual(data.discoveryValidation,panels[stage],'discovery panel is fixed per stage, not selected each pass');
 assert.deepEqual(data.discoveryRetentionValidation,panels.slice(0,stage).flat(),'earlier exact abilities retain their original ordered probe inputs/targets');
 assert.equal(data.discoveryRetentionValidation.length,stage*6);
 for(let index=0;index<data.discoveryRetentionValidation.length;index++)verified(data.discoveryRetentionValidation[index],Math.floor(index/6));
 assert.ok(data.discoveryRetentionValidation.every(row=>!data.discoveryValidation.some(current=>current.input===row.input)));
 assert.deepEqual(data.validation,base.validation);assert.deepEqual(data.anchorValidation,base.anchorValidation);
 for(const row of data.train.slice(24)){verified(row,stage);assert.ok(!reserved.has(row.input));assert.ok(!heldoutInputs.has(row.input));}
 for(const group of groups)assert.equal(data.train.filter(row=>row.group===group).length,5);
}
""")

    def test_progressive_replay_reserves_every_stage_input_and_reports_existing_overlap(self):
        self.run_js(r"""
const base=O.initSession(),plan={context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true,trainingSelection:'spread'},
 first=O.causalKnowledgeDataset(base,{...plan,progressiveStage:0}).discoveryValidation[0],
 future=O.causalKnowledgeDataset(base,{...plan,progressiveStage:3}).discoveryValidation[0],
 material='Source text '+first.input+'wrong answer; future '+future.input+'different answer; tail.',
 session=O.addMaterial(base,material).session,before=plain(session),legacy=O.causalKnowledgeDataset(session,plan);
assert.equal(legacy.train.length,25,'the original plan still admits its literal replay');
for(let progressiveStage=0;progressiveStage<4;progressiveStage++){
 const data=O.causalKnowledgeDataset(session,{...plan,progressiveStage});assert.equal(data.train.length,30);
 assert.equal(data.curriculumCoverage.replayOverlap,2,'overlap is by input, including future stages and a different supplied target');
 assert.equal(data.curriculumCoverage.skippedReplayMaterials,1);assert.ok(data.train.every(row=>row.group!=='replay'));
}
assert.equal(plain(session),before,'overlap never deletes or rewrites admitted user material');
const withClean=O.addMaterial(session,'Clean independent literal replay material.').session,
 clean=O.causalKnowledgeDataset(withClean,{...plan,progressiveStage:0});
assert.equal(clean.train.length,31);assert.equal(clean.train.filter(row=>row.group==='replay').length,1);
assert.equal(clean.curriculumCoverage.replayOverlap,2);assert.equal(clean.curriculumCoverage.skippedReplayMaterials,1);
const structured={...base,revision:1,materials:[{kind:'rows',value:'{"input":['+
 Array.from(first.input,token=>token===':'?'"\\u003a"':JSON.stringify(token)).join(',')+'],"target":"z"}'}]},
 exact=O.causalKnowledgeDataset(structured,{...plan,progressiveStage:2});
assert.equal(exact.curriculumCoverage.replayOverlap,1);assert.equal(exact.curriculumCoverage.skippedReplayMaterials,1);assert.equal(exact.train.length,30);
const ordinary=O.addMaterial(base,'Clean independent literal replay material.').session,
 old=O.causalKnowledgeDataset(ordinary,plan),next=O.causalKnowledgeDataset(ordinary,{...plan,progressiveStage:1});
assert.deepEqual(next.train.slice(0,old.train.length),old.train);assert.equal(next.train.length,31);
assert.equal(next.curriculumCoverage.replayOverlap,0);assert.equal(next.curriculumCoverage.skippedReplayMaterials,0);
""")

    def test_progressive_context_capture_bounds_and_returned_ownership_preserve_old_plans(self):
        self.run_js(r"""
const base=O.initSession(),options={round:37,context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true,trainingSelection:'spread',progressiveStage:2},
 session=O.addMaterial(base,'Independent literal curriculum replay.').session,wanted=O.causalKnowledgeDataset(session,options),saved=plain(wanted);let calls=0;
const result=await O.causalKnowledgeDatasetAsync(session,options,{sliceMs:0,yieldControl:()=>{
 calls++;options.progressiveStage=0;options.round=99;session.materials[0].value='changed';return Promise.resolve();}});
assert.ok(calls>0);assert.deepEqual(result,wanted);
result.train.at(-1).target='poison';result.discoveryValidation[0].input='poison';result.discoveryRetentionValidation[0].target='poison';
result.curriculumCoverage.stage=99;result.validation[0].target='poison';
const fresh=O.addMaterial(base,'Independent literal curriculum replay.').session;
assert.equal(plain(O.causalKnowledgeDataset(fresh,{round:37,context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true,trainingSelection:'spread',progressiveStage:2})),saved);
const ownershipPlan={context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true},
 lower=O.causalKnowledgeDataset(base,{...ownershipPlan,progressiveStage:0}),
 higher=O.causalKnowledgeDataset(base,{...ownershipPlan,progressiveStage:3}),retained=plain(higher.discoveryRetentionValidation),
 current=plain(higher.discoveryValidation),lowerOriginal=plain(lower.discoveryValidation);
lower.discoveryValidation[0].target='poison';assert.equal(plain(higher.discoveryRetentionValidation),retained);
higher.discoveryRetentionValidation[0].input='poison';assert.equal(plain(higher.discoveryValidation),current);
assert.equal(plain(O.causalKnowledgeDataset(base,{...ownershipPlan,progressiveStage:0}).discoveryValidation),lowerOriginal);
for(const progressiveStage of [-1,4,1.5,NaN,null,true,'0',{}])assert.throws(()=>O.causalKnowledgeDataset(base,{progressiveStage}),/OMNI_CAUSAL_PROGRESSIVE_STAGE_INVALID/);
const plainPlan={context:24,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true,trainingSelection:'spread'},
 old=O.causalKnowledgeDataset(fresh,plainPlan),small=O.causalKnowledgeDataset(fresh,{...plainPlan,progressiveStage:3});
assert.deepEqual(small.train,old.train);assert.deepEqual(small.validation,old.validation);assert.deepEqual(small.anchorValidation,old.anchorValidation);
assert.deepEqual(small.discoveryValidation,[]);assert.equal(small.curriculumCoverage.supported,false);
assert.deepEqual(small.discoveryRetentionValidation,[]);assert.equal(small.curriculumCoverage.retentionExamples,0);
assert.equal(small.curriculumCoverage.skipReason,'CONTEXT_TOO_SMALL');assert.equal(small.curriculumCoverage.trainExamples,0);assert.equal(small.curriculumCoverage.validationExamples,0);
assert.deepEqual(O.causalKnowledgeDataset(base,{progressiveStage:undefined}),O.causalKnowledgeDataset(base));
await assert.rejects(O.causalKnowledgeDatasetAsync(base,{progressiveStage:0},{isCancelled:()=>true}),/OMNI_CANCELLED/);
""")

    def test_progressive_base_training_overlap_fails_closed_without_replacing_the_old_dataset(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudOmni.js',import.meta.url),
 signature='function causalProgressivePlan(source,session,stage,round){';let source=await readFile(url,'utf8');
assert.equal(source.split(signature).length,2);
source=source.replace(signature,signature+`source={...source,pools:{...source.pools,train:{...source.pools.train,
 language:[...source.pools.train.language,{group:'language',input:causalProceduralRow(0,0,0).input,target:'z'}]}}};`)
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const Guarded=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),session=Guarded.initSession(),
 plan={context:32,examplesPerDomain:4,validationPerDomain:4,anchorValidation:true},
 old=Guarded.causalKnowledgeDataset(session,plan),blocked=Guarded.causalKnowledgeDataset(session,{...plan,progressiveStage:0});
assert.deepEqual(blocked.train,old.train);assert.deepEqual(blocked.validation,old.validation);assert.deepEqual(blocked.anchorValidation,old.anchorValidation);
assert.deepEqual(blocked.discoveryValidation,[]);assert.equal(blocked.curriculumCoverage.baseOverlap,1);
assert.deepEqual(blocked.discoveryRetentionValidation,[]);assert.equal(blocked.curriculumCoverage.retentionExamples,0);
assert.equal(blocked.curriculumCoverage.supported,false);assert.equal(blocked.curriculumCoverage.skipReason,'SPLIT_OVERLAP');
""")


if __name__=='__main__':
    unittest.main()
