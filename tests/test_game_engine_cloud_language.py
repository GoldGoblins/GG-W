"""Small geometric next-character learner: independent math and held-out tasks.

Installed Node executes production JS in RAM. No model dumps, corpus copies,
profiles, downloads or other retained artifacts are made by this harness.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS="""
import assert from 'node:assert/strict';
import * as L from './qml/components/engine/RelationCloudLanguage.js';
const cycle=()=>L.prepareDataset({train:'abcddcba '.repeat(60),validation:'abcddcba '.repeat(13),test:'abcddcba '.repeat(9)},{context:4,maxExamples:1024});
const same=(a,b)=>{for(const k of L.ARRAY_FIELDS)assert.deepEqual(a[k],b[k],k);assert.equal(a.rng,b.rng);assert.equal(a.steps,b.steps);};
const rateOptions={updates:800,learningRate:.4,budgetMs:30000,yieldControl:async()=>{}};
"""


@unittest.skipUnless(NODE,'Installed Node required for actual character learner')
class RelationCloudLanguageTests(unittest.TestCase):
    def run_js(self,source):
        value=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=50)
        self.assertEqual(value.returncode,0,value.stderr[-7000:])
        return json.loads(value.stdout) if value.stdout.strip() else None

    def test_strict_model_shapes_unit_geometry_and_fixed_training_vocabulary(self):
        self.run_js(r"""
const d=L.prepareDataset({train:'å ä ö a å ä ö a å ä ö a',validation:'å ä ö a ! å ä ö a !',test:'ö a ? å ä ö a ? å ä'});
assert.ok(!d.vocab.includes('!')&&!d.vocab.includes('?'));assert.equal(d.vocab[0],'�');
assert.ok(d.validation.targets.includes(0));
const m=L.createModel(d.vocab,{hidden:16});L.validateModel(m);
assert.equal(L.describe(m).parameters,16*4*8+16+d.vocab.length*16+d.vocab.length+8);
assert.equal(L.describe(m).modelBytes,L.ARRAY_FIELDS.reduce((n,k)=>n+m[k].byteLength,0));
assert.equal(L.MAX_HIDDEN,1024);
assert.equal(L.describe(L.createModel(['�',...Array.from({length:63},(_,i)=>String.fromCodePoint(65+i))],{hidden:1024,context:8})).modelBytes,553248);
const continued=L.prepareDataset({train:'nya bokstäver visas här flera gånger',validation:'ytterligare nya bokstäver här',test:''},{vocab:m.vocab,context:m.context});
assert.deepEqual(continued.vocab,m.vocab);assert.ok(continued.train.targets.includes(0));
for(const patch of [{hidden:1025},{context:0},{rng:-1},{steps:2**32},{vocab:['�','a','a']},{schema:'wrong'},{extra:1}])assert.throws(()=>L.validateModel({...m,...patch}),/LANGUAGE_/);
for(const key of L.ARRAY_FIELDS){const bad=L.cloneModel(m);bad[key][0]=NaN;assert.throws(()=>L.validateModel(bad),/LANGUAGE_/);}
assert.throws(()=>L.createModel(['�','\ud800']),/VOCAB/);
const p=L.cloneModel(m);p.positions.set([1,1,1],0);assert.throws(()=>L.validateModel(p),/GEOMETRY/);
assert.throws(()=>L.prepareDataset({train:'abc '.repeat(10),validation:'abc '.repeat(10),test:''}),/SPLIT_LEAK/);
""")

    def test_staged_swedish_material_has_fixed_alphabet_and_separate_final_test(self):
        self.run_js(r"""
const old=L.builtinCorpus(),p=L.swedishPracticeCorpus();assert.equal(p.stages.length,3);
assert.equal(L.builtinCorpus().train,old.train);assert.ok(p.train.length>old.train.length*3);
const full=L.prepareDataset(p,{context:4});assert.ok(full.vocab.length<=64);
for(const stage of p.stages){
 assert.notEqual(stage.train,stage.validation);assert.notEqual(stage.test,stage.train);assert.notEqual(stage.test,stage.validation);
 const d=L.prepareDataset({...stage,test:''},{vocab:full.vocab,context:4});
 assert.deepEqual(d.vocab,full.vocab);assert.ok(d.train.targets.every(t=>t!==0));assert.ok(d.validation.targets.every(t=>t!==0));
}
assert.ok(full.test.targets.every(t=>t!==0));
""")

    def test_shared_scene_uses_canonical_input_hidden_output_positions_and_motion(self):
        self.run_js(r"""
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const geometry=G.createGeometry(cloud({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),{normalize:true});
const scene=S.captureScene(geometry,.3),legacy=L.createModel(['�','a','b',' '],{hidden:8,context:2,seed:123});legacy.steps=1200;
const original=L.cloneModel(legacy),bound=S.installModelGeometry(legacy,scene);L.validateModel(bound);
assert.equal(bound.schema,L.SCENE_MODEL_SCHEMA);assert.equal(bound.steps,1200);assert.equal(bound.rng,legacy.rng);
for(const name of L.ARRAY_FIELDS.slice(0,5))assert.deepEqual(bound[name],original[name]);same(legacy,original);
const observed=S.captureOperands(scene,bound);assert.deepEqual(bound.positions,observed.hiddenPositions);
const baseline=L.forward(bound,'ab'),changed=S.cloneScene(scene),id=observed.inputIds[1];
changed.geometry.localPositions[id*3]*=.9;changed.geometry.localPositions[id*3+1]*=.9;
const moved=S.installModelGeometry(bound,changed),after=L.forward(moved,'ab');
assert.deepEqual(moved.positions,bound.positions);assert.ok(after.logits.some((x,i)=>Math.abs(x-baseline.logits[i])>1e-10));
const later=S.installModelGeometry(bound,S.captureScene(geometry,.8));
assert.ok(L.forward(later,'ab').logits.some((x,i)=>Math.abs(x-baseline.logits[i])>1e-10));
const invalid=L.cloneModel(bound);invalid.positions[0]+=.001;assert.throws(()=>L.validateModel(invalid),/SHARED_GEOMETRY_MISMATCH/);
const clone=L.cloneModel(bound);clone.scene.geometry.localPositions[0]*=.9;assert.notEqual(clone.scene.geometry.localPositions[0],bound.scene.geometry.localPositions[0]);
assert.equal(L.describe(bound).modelBytes,L.describe(legacy).modelBytes+S.sceneBytes(scene));
""")

    def test_shared_scene_growth_preserves_existing_function_ids_and_capacity(self):
        self.run_js(r"""
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:8,layout:'central',distribution:'volume'}),{normalize:true}),.2);
const vocab=['�','a','b',' '],m=S.installModelGeometry(L.createModel(vocab,{hidden:8,context:2}),scene);
const a=S.captureOperands(scene,m),larger=L.expandModel(m,16),b=S.captureOperands(larger.scene,larger);
assert.deepEqual(a.inputIds,b.inputIds);assert.deepEqual(a.outputIds,b.outputIds);assert.deepEqual(a.hiddenIds,b.hiddenIds.subarray(0,8));
assert.deepEqual(L.forward(m,'ab').probabilities,L.forward(larger,'ab').probabilities);assert.equal(larger.scene.time,m.scene.time);
assert.notEqual(larger.scene.geometry.localPositions.buffer,m.scene.geometry.localPositions.buffer);
const full=L.expandModel(m,a.capacity-m.hidden),d=L.prepareDataset({train:'ab ba '.repeat(5),validation:'ba ab '.repeat(3),test:''},{vocab,context:2});
const result=await L.growCandidateAsync(full,d);assert.equal(result.status,'LIMIT');assert.equal(result.reason,'SHARED_SCENE_CAPACITY');
assert.throws(()=>L.expandModel(full,1),/CAPACITY/);same(m,S.installModelGeometry(L.createModel(vocab,{hidden:8,context:2}),scene));
""")

    def test_bound_training_copies_scene_once_and_keeps_comparisons_at_one_time(self):
        self.run_js(r"""
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const d=cycle(),scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),{normalize:true}),.4);
const m=S.installModelGeometry(L.createModel(d.vocab,{hidden:8,context:4}),scene),held=L.cloneModel(m),times=[];
const a=await L.trainAsync(m,d,{updates:5,budgetMs:30000,yieldControl:async()=>{},onProgress:e=>{times.push(e.model.scene.time);scene.time+=.1;}});
const b=await L.trainAsync(held,d,{updates:5,budgetMs:30000,yieldControl:async()=>{}});
assert.equal(a.status,'PASS');assert.equal(b.status,'PASS');same(a.model,b.model);assert.ok(times.every(t=>t===.4));
assert.equal(a.model.scene.time,.4);assert.deepEqual(a.model.scene.geometry.localPositions,held.scene.geometry.localPositions);
""")

    def test_forward_matches_independent_literal_pair_fields_and_dense_sums(self):
        self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:4}),tokens=new Uint16Array([1,2,3,4]);
function node(t,s,V,K){const z=K===0?.12*Math.sin(t*1.7):-.8+1.6*(s+.5)/K,a=(t+1)*Math.PI*(3-Math.sqrt(5))+(s+1)*.719,r=(.3+.65*(t+.5)/V)*Math.sqrt(1-z*z);
 return{p:[r*Math.cos(a),r*Math.sin(a),z],v:[.09*Math.sin(t+s),.08*Math.cos(2*t-s),.03*(s-1.5)]};}
function phi(p,v,q,u){const delta=p.map((x,j)=>x-q[j]),dv=v.map((x,j)=>x-u[j]);return [1,...delta,delta.reduce((a,x)=>a+x*x,0)/4,p.reduce((a,x,j)=>a+x*q[j],0),dv.reduce((a,x,j)=>a+x*delta[j],0),v.reduce((a,x,j)=>a+x*u[j],0)];}
const V=m.vocab.length,H=m.hidden,K=m.context,hs=[];
for(let i=0;i<H;i++){let x=m.hiddenBias[i];for(let k=0;k<K;k++){const n=node(tokens[k],k,V,K),f=phi(Array.from(m.positions.slice(i*3,i*3+3)),Array.from(m.velocities.slice(i*3,i*3+3)),n.p,n.v);x+=f.reduce((a,v,j)=>a+v*m.input[(i*K+k)*8+j]/K,0);}hs.push(Math.tanh(x));}
const logits=[];for(let v=0;v<V;v++){let x=m.outputBias[v];const n=node(v,-1,V,0);for(let i=0;i<H;i++){const f=phi(Array.from(m.positions.slice(i*3,i*3+3)),Array.from(m.velocities.slice(i*3,i*3+3)),n.p,n.v),z=f.reduce((a,x,j)=>a+x*m.generator[j],0);x+=m.output[v*H+i]*hs[i]*(1+.25*Math.tanh(z));}logits.push(x);}
const actual=L.forward(m,tokens);actual.logits.forEach((v,j)=>assert.ok(Math.abs(v-logits[j])<1e-12));actual.hidden.forEach((v,j)=>assert.ok(Math.abs(v-hs[j])<1e-12));
assert.ok(Math.abs(actual.probabilities.reduce((a,b)=>a+b,0)-1)<1e-12);
""")

    def test_geometry_and_relative_velocity_change_actual_predictions_and_snapshot_edges(self):
        self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:16}),context='abcd',base=L.forward(m,context);
const p=L.cloneModel(m);p.positions[0]+=.05;const moved=L.forward(p,context);
assert.ok(base.logits.some((x,j)=>Math.abs(x-moved.logits[j])>1e-6));
const v=L.cloneModel(m);v.velocities[0]+=.25;const changed=L.forward(v,context);
assert.ok(base.logits.some((x,j)=>Math.abs(x-changed.logits[j])>1e-6));
const s=L.snapshot(m,context);assert.equal(s.epoch,0);assert.deepEqual(s.positions,m.positions);
assert.equal(s.activations.length,m.hidden);assert.equal(s.inputPositions.length,m.context*3);assert.equal(s.outputPositions.length,m.vocab.length*3);
assert.equal(s.edges.length,32);assert.ok(s.edges.every(e=>Number.isFinite(e.weight)&&e.from.length===3&&e.to.length===3));
for(const e of s.edges.filter(e=>e.kind==='output')){
 const i=e.source,t=e.target,p=Array.from(m.positions.slice(i*3,i*3+3)),v=Array.from(m.velocities.slice(i*3,i*3+3));
 const q=e.to,z=.12*Math.sin(t*1.7),u=[.09*Math.sin(t-1),.08*Math.cos(2*t+1),-.075],dx=p.map((x,k)=>x-q[k]),dv=v.map((x,k)=>x-u[k]);
 const f=[1,...dx,dx.reduce((a,x)=>a+x*x,0)/4,p.reduce((a,x,k)=>a+x*q[k],0),dv.reduce((a,x,k)=>a+x*dx[k],0),v.reduce((a,x,k)=>a+x*u[k],0)];
 const gate=1+.25*Math.tanh(f.reduce((a,x,k)=>a+x*m.generator[k],0));assert.ok(Math.abs(e.weight-m.output[t*m.hidden+i]*gate)<1e-12);
}
const copy=L.snapshot(m,context);copy.positions[0]=42;assert.notEqual(m.positions[0],42);
""")

    def test_all_learned_parameter_gradients_match_finite_differences(self):
        self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:4}),check=L.lossAndGradient(m,d.train,3),eps=.001;
for(const key of ['input','hiddenBias','output','outputBias','generator']){
 const indices=[0,Math.floor(m[key].length/2),m[key].length-1];
 for(const at of indices){const plus=L.cloneModel(m),minus=L.cloneModel(m);plus[key][at]+=eps;minus[key][at]-=eps;
  const numeric=(L.lossAndGradient(plus,d.train,3).loss-L.lossAndGradient(minus,d.train,3).loss)/(plus[key][at]-minus[key][at]);
  assert.ok(Math.abs(numeric-check.gradients[key][at])<1e-6+Math.abs(numeric)*.0001,key+' '+at+' '+numeric+' '+check.gradients[key][at]);
 }
}
""")

    def test_real_character_training_beats_unigram_on_held_out_sequence(self):
        result=self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:16}),original=L.cloneModel(m);
const r=await L.trainAsync(m,d,rateOptions);same(m,original);
assert.equal(r.status,'PASS');assert.equal(r.updates,800);assert.equal(r.trainedExamples,12800);assert.equal(r.model.steps,800);
const counts=Array(d.vocab.length).fill(1);for(const t of d.train.targets)counts[t]++;const total=counts.reduce((a,b)=>a+b,0);
const unigram=Array.from(d.validation.targets).reduce((a,t)=>a-Math.log(counts[t]/total),0)/d.validation.count;
assert.ok(r.after.validation.loss<.1&&r.after.validation.loss<unigram*.1);assert.equal(r.after.validation.accuracy,1);
assert.ok(r.model.generator.some((x,j)=>x!==m.generator[j]));assert.ok(r.model.input.some((x,j)=>x!==m.input[j]));
const generated=await L.generateAsync(r.model,'abc',{length:24,temperature:0});assert.equal(generated.text,'abcddcba abcddcba abcddcba ');
const test=L.evaluate(r.model,d.test);assert.equal(test.accuracy,1);
console.log(JSON.stringify({initial:r.before.validation.loss,heldOut:r.after.validation.loss,unigram,test:test.loss}));
""")
        self.assertLess(result['heldOut'],result['initial'])

    def test_expansion_preserves_logits_parameters_vocabulary_and_minibatch_rng(self):
        self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:8}),old=L.cloneModel(m),next=L.expandModel(m,8,{contextTokens:d.train.contexts.slice(0,4)});
same(m,old);assert.equal(next.hidden,16);assert.equal(next.context,m.context);assert.deepEqual(next.vocab,m.vocab);assert.equal(next.rng,m.rng);
assert.deepEqual(next.positions.slice(0,24),m.positions);assert.deepEqual(next.input.slice(0,m.input.length),m.input);
for(let v=0;v<m.vocab.length;v++){assert.deepEqual(next.output.slice(v*16,v*16+8),m.output.slice(v*8,(v+1)*8));assert.ok(next.output.slice(v*16+8,(v+1)*16).every(x=>x===0));}
for(const prompt of ['abcd','dcba','a cd'])assert.deepEqual(L.forward(next,prompt).logits,L.forward(m,prompt).logits);
assert.equal(next.positions.length,48);assert.throws(()=>L.expandModel(m,1025),/GROWTH/);
""")

    def test_growth_uses_real_train_only_proposal_and_matched_validation_control(self):
        result=self.run_js(r"""
const d=L.prepareDataset(L.builtinCorpus(),{maxExamples:1024}),m=L.createModel(d.vocab,{hidden:16});
Object.defineProperty(d,'test',{get(){throw Error('test split must stay unseen');}});
const trained=await L.trainAsync(m,d,{updates:1500,learningRate:.35,budgetMs:30000,yieldControl:async()=>{}});
const held=L.cloneModel(trained.model),g=await L.growCandidateAsync(trained.model,d,{updates:500,learningRate:.25,budgetMs:30000,add:16,minDelta:.002,yieldControl:async()=>{}});
same(trained.model,held);assert.equal(g.status,'PASS');assert.equal(g.accepted,true);assert.equal(g.added,16);assert.equal(g.model.hidden,32);
assert.equal(g.trainingOrderMatched,true);assert.equal(g.updates,1000);assert.ok(g.candidate.loss+.002<g.control.loss&&g.candidate.loss+.002<g.before.loss);
assert.ok(trained.after.validation.loss<trained.before.validation.loss-.5);
console.log(JSON.stringify({initial:trained.before.validation.loss,trained:trained.after.validation.loss,control:g.control.loss,candidate:g.candidate.loss,newHidden:g.model.hidden}));
""")
        self.assertLess(result['candidate'],result['control'])

    def test_redundant_growth_is_rejected_and_work_limits_do_not_fake_capacity(self):
        self.run_js(r"""
const d=L.prepareDataset({train:'a'.repeat(160),validation:'a'.repeat(60),test:'a'.repeat(30)}),m=L.createModel(d.vocab,{hidden:4});
const r=await L.trainAsync(m,d,{updates:500,learningRate:.5,budgetMs:30000,yieldControl:async()=>{}});
const growth=await L.growCandidateAsync(r.model,d,{add:8,updates:100,learningRate:.3,minDelta:.01,budgetMs:30000,yieldControl:async()=>{}});
assert.equal(growth.accepted,false);assert.equal(growth.reason,'NO_VALIDATION_GAIN');assert.equal(growth.model.hidden,4);assert.equal(growth.added,0);
const full=L.createModel(d.vocab,{hidden:1024}),limit=await L.growCandidateAsync(full,d);assert.equal(limit.status,'LIMIT');assert.equal(limit.updates,0);same(limit.model,full);
let clock=0;const short=await L.growCandidateAsync(m,d,{budgetMs:1,now:()=>clock+=10,yieldControl:async()=>{}});
assert.equal(short.status,'BUDGET');assert.equal(short.accepted,false);same(short.model,m);
""")

    def test_cancelled_training_generation_and_growth_never_commit_partial_state(self):
        self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:16}),held=L.cloneModel(m);let stop=false;
await assert.rejects(L.trainAsync(m,d,{updates:100,isCancelled:()=>stop,onProgress:()=>{stop=true;},yieldControl:async()=>{}}),/LANGUAGE_CANCELLED/);same(m,held);
stop=false;await assert.rejects(L.growCandidateAsync(m,d,{updates:100,isCancelled:()=>stop,onProgress:()=>{stop=true;},yieldControl:async()=>{}}),/LANGUAGE_CANCELLED/);same(m,held);
stop=false;await assert.rejects(L.generateAsync(m,'abc',{length:32,isCancelled:()=>stop,onProgress:()=>{stop=true;},yieldControl:async()=>{}}),/LANGUAGE_CANCELLED/);same(m,held);
""")

    def test_continuation_and_sampling_are_deterministic_without_storing_corpus(self):
        self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:8}),a=await L.trainAsync(m,d,{updates:40,budgetMs:30000,yieldControl:async()=>{}});
const restored={...a.model,vocab:[...a.model.vocab]};for(const key of L.ARRAY_FIELDS)restored[key]=new Float32Array(a.model[key]);L.validateModel(restored);
const b=await L.trainAsync(a.model,d,{updates:40,budgetMs:30000,yieldControl:async()=>{}}),c=await L.trainAsync(restored,d,{updates:40,budgetMs:30000,yieldControl:async()=>{}});same(b.model,c.model);
const first=await L.generateAsync(b.model,'abc',{length:32,seed:123}),second=await L.generateAsync(b.model,'abc',{length:32,seed:123});
assert.equal(first.generated,second.generated);assert.equal(first.model.rng,second.model.rng);assert.equal(first.model.steps,b.model.steps);same(first.model,second.model);
assert.ok(!Object.keys(b.model).some(k=>/^(text|corpus|example|validation)$/i.test(k)));assert.ok(L.describe(b.model).modelBytes<1048576);
""")

    def test_step_counter_refuses_overflow_and_active_time_excludes_yield_waits(self):
        self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:4});m.steps=0xffffffff;const held=L.cloneModel(m);
await assert.rejects(L.trainAsync(m,d,{updates:1}),/STEP_COUNTER_LIMIT/);same(m,held);
let clock=0,yields=0;const now=()=>++clock;const wait=async()=>{clock+=100;yields++;};
const small=L.createModel(d.vocab,{hidden:4});
const trained=await L.trainAsync(small,d,{updates:8,budgetMs:30000,sliceMs:.1,now,yieldControl:wait});
assert.ok(yields>0);assert.ok(trained.elapsedMs-trained.cpuMs>=yields*100);assert.ok(trained.cpuMs>0);
clock=0;yields=0;const generated=await L.generateAsync(small,'abc',{length:8,budgetMs:30000,sliceMs:.1,now,yieldControl:wait});
assert.ok(yields>0&&generated.cpuMs>0);assert.ok(generated.elapsedMs-generated.cpuMs>=yields*100);
""")

    def test_worst_shape_deadlines_stop_before_scoring_without_partial_metrics(self):
        self.run_js(r"""
const chars=Array.from({length:63},(_,i)=>String.fromCodePoint(65+i)).join('');
const d=L.prepareDataset({train:chars.repeat(80),validation:(chars.slice(1)+chars[0]).repeat(35),test:''},{context:8,maxExamples:2048});
assert.equal(d.vocab.length,64);assert.equal(d.train.count,2048);assert.equal(d.validation.count,2048);
for(const kind of ['train','evaluate','grow']){
 const m=L.createModel(d.vocab,{hidden:kind==='grow'?120:128,context:8}),held=L.cloneModel(m);let clock=0,yields=0,rows=0;
 const sub=d.train.contexts.subarray.bind(d.train.contexts);d.train.contexts.subarray=(...args)=>{rows++;return sub(...args);};
 const options={updates:1,batchSize:1,budgetMs:1,sliceMs:.1,now:()=>clock+=.25,yieldControl:async()=>{yields++;}};
 const r=kind==='train'?await L.trainAsync(m,d,options):kind==='grow'?await L.growCandidateAsync(m,d,options):await L.evaluateAsync(m,d.train,options);
 assert.equal(r.status,'BUDGET');assert.ok(yields>0&&yields<8);assert.equal(rows,0,'No full initial scoring may run beyond deadline');same(m,held);
 if(kind==='evaluate'){assert.equal(r.complete,false);assert.equal(r.completedExamples,0);assert.equal(r.loss,null);assert.equal(r.accuracy,null);}
 else {same(r.model,held);assert.equal(r.updates,0);assert.equal(r.selectedMetrics.train,null);assert.equal(r.selectedMetrics.validation,null);}
 delete d.train.contexts.subarray;
}
""")

    def test_cooperative_scores_match_full_reference_and_cancel_inside_score_passes(self):
        self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:8}),held=L.cloneModel(m),expected=L.evaluate(m,d.validation);
let clock=0,yields=0;const measured=await L.evaluateAsync(m,d.validation,{budgetMs:30000,sliceMs:.1,now:()=>clock+=.01,yieldControl:async()=>{clock+=.2;yields++;}});
assert.equal(measured.status,'PASS');assert.equal(measured.complete,true);assert.equal(measured.loss,expected.loss);assert.equal(measured.accuracy,expected.accuracy);
assert.equal(measured.completedExamples,d.validation.count);assert.ok(yields>0&&measured.elapsedMs>measured.cpuMs);
for(const phase of ['initial','final']){
 let afterUpdate=false,rows=0,turns=0,ticks=0;
 const sub=d.train.contexts.subarray.bind(d.train.contexts);d.train.contexts.subarray=(...args)=>{if(phase==='initial'||afterUpdate)rows++;return sub(...args);};
 await assert.rejects(L.trainAsync(m,d,{updates:1,batchSize:1,budgetMs:30000,sliceMs:.1,now:()=>ticks+=.05,
   yieldControl:async()=>{turns++;},isCancelled:()=>rows>=3,onProgress:()=>{afterUpdate=true;}}),/LANGUAGE_CANCELLED/);
 assert.equal(rows,3);assert.ok(turns>0);same(m,held);delete d.train.contexts.subarray;
}
// Hard-context selection is the training-score pass, so growth has the same
// cancellation points rather than one unbounded scan before its first yield.
let rows=0,ticks=0,turns=0;const sub=d.train.contexts.subarray.bind(d.train.contexts);
d.train.contexts.subarray=(...args)=>{rows++;return sub(...args);};
await assert.rejects(L.growCandidateAsync(m,d,{updates:1,budgetMs:30000,sliceMs:.1,now:()=>ticks+=.05,
 yieldControl:async()=>{turns++;},isCancelled:()=>rows>=3}),/LANGUAGE_CANCELLED/);
assert.equal(rows,3);assert.ok(turns>0);same(m,held);
""")

    def test_expired_final_scoring_reports_unknown_metrics_without_replaying_work(self):
        self.run_js(r"""
const d=cycle(),m=L.createModel(d.vocab,{hidden:8}),held=L.cloneModel(m);let ended=false,clock=0,lateRows=0;
const sub=d.train.contexts.subarray.bind(d.train.contexts);d.train.contexts.subarray=(...args)=>{if(ended)lateRows++;return sub(...args);};
const result=await L.trainAsync(m,d,{updates:1,batchSize:1,budgetMs:1000,now:()=>ended?100000+(clock+=.01):(clock+=.01),
 yieldControl:async()=>{},onProgress:()=>{ended=true;}});
assert.equal(result.status,'BUDGET');assert.equal(result.updates,1);assert.equal(result.model.steps,1);assert.equal(lateRows,0);
assert.ok(result.before.train&&result.before.validation);assert.equal(result.after.train,null);assert.equal(result.after.validation,null);assert.equal(result.metricsComplete,false);
same(m,held);
""")


if __name__=='__main__':unittest.main()
