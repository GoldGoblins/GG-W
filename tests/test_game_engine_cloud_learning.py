"""Structured geometric learning: bounded rows, independent oracles, heldout CPU.

Node runs installed production modules in RAM. The small deterministic tasks
measure categorical supervised learning, not general intelligence or mastery.
"""
from __future__ import annotations

from pathlib import Path
import json
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as C from './qml/components/engine/RelationCloudLearning.js';
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const rows=text=>text.split('\n').map(s=>JSON.parse(s));
const replace=(text,fn)=>rows(text).map(fn).map(r=>JSON.stringify(r)).join('\n');
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudLearningTests(unittest.TestCase):
    def run_js(self,source):
        result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            capture_output=True,text=True,timeout=35)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return result.stdout

    def test_presets_are_typed_bounded_deterministic_and_input_disjoint(self):
        self.run_js(r"""
for(const mode of ['relations','logic','mixed']){
 const p=C.curriculum(mode);assert.deepEqual(p,C.curriculum(mode));
 const ds=C.prepareDataset(p,{mode});assert.equal(ds.schema,L.DATASET_SCHEMA);
 assert.equal(ds.context,4);assert.ok(ds.vocab.length<=64);const seen=new Set();
 for(const name of ['train','validation','test']){
  assert.ok(p[name].length<=(name==='train'?32768:16384));const split=ds[name];
  assert.ok(split.contexts instanceof Uint16Array);assert.ok(split.targets instanceof Uint16Array);
  assert.equal(split.contexts.length,4*split.count);assert.equal(split.targets.length,split.count);
  assert.ok(split.count>=8&&split.count<=2048);
  for(const entry of rows(p[name])){const key=JSON.stringify(entry.input);assert.ok(!seen.has(key));seen.add(key);}
 }
 const model=L.createModel(ds.vocab,{context:ds.context,hidden:8});assert.equal(C.modeForModel(model),mode);
 const packed=await packModel(model,{label:mode}),restored=await unpackModel(packed.base64);
 assert.equal(C.modeForModel(restored.model),mode);assert.ok(packed.byteLength<1048576);
}
const text=L.prepareDataset(L.builtinCorpus());assert.equal(C.modeForModel(L.createModel(text.vocab)),'text');
const math=L.prepareDataset({train:'a ∑ b ↔ c. a ∑ b ↔ c.',validation:'b ↔ a ∑ c. b ↔ a ∑ c.'});
assert.equal(C.modeForModel(L.createModel(math.vocab,{context:4})),'text');
assert.equal(C.modeForModel(null),'text');
""")

    def test_every_preset_answer_matches_an_independent_arithmetic_logic_or_phase_oracle(self):
        self.run_js(r"""
const sizes={relations:576,logic:48,mixed:217};
for(const mode of Object.keys(sizes)){
 const p=C.curriculum(mode),all=['train','validation','test'].flatMap(name=>rows(p[name]));
 assert.equal(all.length,sizes[mode]);
 for(const {input,target}of all){
  const [op,sa,sb,sc]=input,a=Number(sa),b=Number(sb),c=Number(sc);let answer;
  if(op==='C')answer=a===b?'E':a<b?'L':'G';
  else if(op==='P'){
   // Independently enumerate the ring from the reference instead of using
   // the production modulo expression.
   const ring=Array.from({length:8},(_,i)=>(i+c)%8),left=ring.indexOf(a),right=ring.indexOf(b);
   answer=left===right?'E':left<right?'L':'G';
  }else if(op==='X')answer=String(a^b^c);
  else if(op==='A')answer=String(a&b&c);
  else if(op==='O')answer=String(a|b|c);
  else if(op==='M')answer=String(Number([a,b,c].filter(Boolean).length>1));
  else if(op==='N')answer=String(1-(a&b&c));
  else if(op==='R')answer=String(1-(a|b|c));
  else if(op==='+')answer=String(a+b);
  else if(op==='-')answer=String(a>b?a-b:b-a);
  else if(op==='F')answer=String(a*b);
  else assert.fail('Unexpected operation '+op);
  assert.equal(target,answer,JSON.stringify(input));
 }
}
""")

    def test_invalid_leaky_over_budget_or_unknown_rows_are_rejected(self):
        self.run_js(r"""
const p=C.curriculum('logic'),args={mode:'logic'};
for(const source of [
 {...p,train:p.validation},
 {...p,train:p.train+'\n'+p.train.split('\n')[0]},
 {...p,train:replace(p.train,r=>({...r,extra:true}))},
 {...p,train:replace(p.train,r=>({...r,input:['X','0','1']}))},
 {...p,train:replace(p.train,r=>({...r,target:'long'}))},
 {...p,validation:'no JSON\n'.repeat(9)},
 {...p,train:' '.repeat(32769)},
 {...p,train:p.train.split('\n').slice(0,7).join('\n')}
])assert.throws(()=>C.prepareDataset(source,args),/LEARNING_/);
for(const options of [{mode:'unknown'},{...args,context:9},{...args,maxExamples:2049},{...args,vocab:{}},
 {...args,vocab:[...p.vocab,...p.vocab]}])assert.throws(()=>C.prepareDataset(p,options),/LEARNING_/);
const unseen={...p,validation:replace(p.validation,r=>({...r,target:'Ж'}))};
assert.throws(()=>C.prepareDataset(unseen,{...args,vocab:p.vocab}),/LEARNING_UNKNOWN_SYMBOL/);
""")

    def test_custom_categorical_subject_rows_reuse_model_format_without_preset_oracles(self):
        self.run_js(r"""
const material={train:[],validation:[],test:[]};let i=0;
for(const subject of ['S','F'])for(let a=0;a<4;a++)for(let b=0;b<8;b++){
 const key=i%5===3?'validation':i%5===4?'test':'train';i++;
 material[key].push(JSON.stringify({input:[subject,'Q',String(a),String(b)],target:a===b%4?'Y':'N'}));
}
for(const key of Object.keys(material))material[key]=material[key].join('\n');
const ds=C.prepareDataset(material,{mode:'mixed'}),model=L.createModel(ds.vocab,{context:4,hidden:8});
assert.equal(C.modeForModel(model),'mixed');assert.ok(ds.vocab.includes('S')&&ds.vocab.includes('F'));
assert.ok(Number.isFinite(L.evaluate(model,ds.test).loss));
const packed=await packModel(model,{label:'Egna kategoriska exempel'});assert.ok(packed.byteLength<65536);
""")

    def test_typed_prediction_input_is_exact_bounded_and_never_uses_an_oracle(self):
        self.run_js(r"""
const p=C.curriculum('logic'),ds=C.prepareDataset(p,{mode:'logic'}),model=L.createModel(ds.vocab,{context:4,hidden:8});
for(const input of [['X','0','1','1'],'["X","0","1","1"]',{input:['X','0','1','1']}]){
 const encoded=C.encodeInput(input,model);assert.ok(encoded instanceof Uint16Array);assert.equal(encoded.length,4);
 assert.deepEqual(Array.from(encoded,i=>model.vocab[i]),['X','0','1','1']);
}
for(const input of ['bad JSON',' '.repeat(4097),[],['X','0','1','1','0'],['X','0','1','Ж'],['X','0','1',1],
 {input:['X','0','1','1'],target:'1'}])assert.throws(()=>C.encodeInput(input,model),/LEARNING_/);
const text=L.prepareDataset(L.builtinCorpus());assert.throws(()=>C.encodeInput(['X','0','1','1'],L.createModel(text.vocab)),/LEARNING_MODEL_MODE/);
""")

    def test_real_cpu_learning_improves_heldout_metrics_over_untrained_models(self):
        output=self.run_js(r"""
const metrics=[];
for(const mode of ['relations','logic','mixed']){
 const p=C.curriculum(mode),ds=C.prepareDataset(p,{mode}),model=L.createModel(ds.vocab,{context:4,hidden:16,seed:20261204});
 const before=L.evaluate(model,ds.test),original=Array.from(model.output);
 const result=await L.trainAsync(model,ds,{updates:1500,learningRate:.2,budgetMs:30000});
 assert.equal(result.status,'PASS');assert.equal(result.updates,1500);assert.notDeepEqual(Array.from(result.model.output),original);
 const after=L.evaluate(result.model,ds.test),packed=await packModel(result.model,{label:mode});
 assert.ok(after.loss+.5<before.loss);assert.ok(after.accuracy>before.accuracy);assert.equal(after.examples,ds.test.count);
 assert.equal(result.model.steps,1500);assert.ok(packed.byteLength<65536);
 const counts=new Map(),byOperation=new Map();
 for(const entry of rows(p.train)){
  counts.set(entry.target,(counts.get(entry.target)||0)+1);
  const op=entry.input[0];if(!byOperation.has(op))byOperation.set(op,new Map());
  const group=byOperation.get(op);group.set(entry.target,(group.get(entry.target)||0)+1);
 }
 const majority=group=>[...group].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]))[0][0];
 const fixed=majority(counts),prior=new Map([...byOperation].map(([op,group])=>[op,majority(group)])),test=rows(p.test);
 metrics.push({mode,train:ds.train.count,validation:ds.validation.count,test:ds.test.count,
  majorityAccuracy:test.filter(r=>r.target===fixed).length/test.length,
  operationPriorAccuracy:test.filter(r=>r.target===prior.get(r.input[0])).length/test.length,
  untrainedLoss:before.loss,trainedLoss:after.loss,untrainedAccuracy:before.accuracy,trainedAccuracy:after.accuracy,fileBytes:packed.byteLength});
}
console.log(JSON.stringify(metrics));
""")
        metrics=json.loads(output)
        self.assertEqual(len(metrics),3)
        print('Categorical heldout CPU evidence: '+json.dumps(metrics,separators=(',',':')))


if __name__=='__main__':unittest.main()
