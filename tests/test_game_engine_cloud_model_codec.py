"""Lossless production JS model codec, independently admitted by Python."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from backend.game_engine_model_store import validate_model_file
from tests.test_game_engine_model_store import binary_fixture, geometric_fixture, volume_fixture, machine_fixture, shared_features_fixture, parsed, assemble

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Installed Node required for actual model codec checks')
class ModelCodecTests(unittest.TestCase):
    def run_js(self,body):
        script="""
import assert from 'node:assert/strict';
import * as C from './qml/components/engine/RelationCloudModelCodec.js';
import * as N from './qml/components/engine/RelationCloudNeural.js';
const same=(a,b)=>assert.deepEqual(new Uint8Array(a.buffer,a.byteOffset,a.byteLength),new Uint8Array(b.buffer,b.byteOffset,b.byteLength));
"""+body
        # Literal independent fixtures can exceed Windows' command-line cap.
        # Feed the trusted test module over stdin; no scratch/model dump exists.
        result=subprocess.run([NODE,'--input-type=module'],input=script,cwd=PROJECT,capture_output=True,text=True,encoding='utf-8',timeout=30)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_shared_byte_features_exact_checkpoint_ownership_growth_and_legacy_binding(self):
        raw=shared_features_fixture()
        legacy=shared_features_fixture(rank=128,rows=128,columns=35,binding=True,shared=False)
        value=self.run_js(r"""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as P from './qml/components/engine/RelationCloudPagedGeometry.js';
import {observeGeometry} from './qml/components/engine/RelationCloudGeometry.js';
const source=(await C.unpackModel(__SOURCE__)).model,expected=K.cloneModel(source),descriptor={...source.sharedFeatures};
const adapter=model=>{const h=P.prepareMemory(model.tensor.memory,observeGeometry(model.scene.geometry,model.scene.time).pose,{admitted:true});
 try{return P.read16Batch(h,Uint32Array.from({length:2*model.sharedFeatures.width},(_,i)=>2*(model.sharedFeatures.offset+i)));}
 finally{P.releaseMemory(h);}};
const before=adapter(expected),pending=C.packModel(source,{label:'Delade byteegenskaper'});
source.sharedFeatures.schema='changed';source.sharedFeatures.offset++;source.sharedFeatures.width=8;
source.tensor.memory.pages.at(-1).cells.fill(0);source.sharedFeatures={schema:'replacement'};
const packed=await pending,restored=(await C.unpackModel(packed.bytes)).model;
assert.deepEqual(restored,expected);assert.notEqual(restored.sharedFeatures,expected.sharedFeatures);
assert.deepEqual(adapter(restored),before);assert.equal(before.length,32);assert.ok(before.some(value=>value!==0));
assert.equal((await C.packModel(restored,{label:packed.label})).base64,packed.base64);
const view=new DataView(packed.bytes.buffer),manifest=JSON.parse(new TextDecoder().decode(packed.bytes.subarray(32,32+view.getUint32(12,true))));
assert.deepEqual(manifest.model.sharedFeatures,descriptor);assert.equal(manifest.sections.length,9);
assert.ok(manifest.sections.every(section=>!section.name.includes('shared')),'No new payload or shadow parameter section');
for(const growth of [{kind:'ffn',add:1,seed:7},{kind:'layer',add:1,seed:9}]){
 const grown=await K.growCausalLanguageAsync(expected,growth,{budgetMs:0});assert.equal(grown.status,'PASS');
 assert.deepEqual(grown.model.sharedFeatures,descriptor);assert.deepEqual(adapter(grown.model),before);
 const wire=await C.packModel(grown.model),read=(await C.unpackModel(wire.bytes)).model;
 assert.deepEqual(read,grown.model);assert.deepEqual(adapter(read),before);
}
const old=await C.unpackModel(__LEGACY__);assert.equal(old.model.tensorBinding,K.TENSOR_BINDING_SCHEMA);
assert.ok(!Object.hasOwn(old.model,'sharedFeatures'));assert.equal((await C.packModel(old.model,{label:old.label})).base64,old.base64);
console.log(JSON.stringify({file:packed.base64,bytes:packed.byteLength}));
""".replace('__SOURCE__',json.dumps(base64.b64encode(raw).decode('ascii')))
   .replace('__LEGACY__',json.dumps(base64.b64encode(legacy).decode('ascii'))))
        admitted=validate_model_file(base64.b64decode(value['file']))
        self.assertEqual(admitted['sharedFeatureParameters'],32)
        self.assertEqual(admitted['sharedFeatureWidth'],16)
        self.assertEqual(admitted['bytes'],value['bytes'])

    def test_shared_byte_features_rehashed_metadata_tampering_is_rejected_before_use(self):
        raw=shared_features_fixture()
        self.run_js(r"""
const original=(await C.unpackModel(__SOURCE__)).model,packed=await C.packModel(original),view=new DataView(packed.bytes.buffer),
 end=32+view.getUint32(12,true),manifest=JSON.parse(new TextDecoder().decode(packed.bytes.subarray(32,end))),payload=packed.bytes.slice(end,-32);
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
async function rebuild(meta){const text=new TextEncoder().encode(canonical(meta)),bytes=new Uint8Array(32+text.length+payload.length+32),header=new DataView(bytes.buffer);
 bytes.set(packed.bytes.subarray(0,32));header.setUint32(12,text.length,true);header.setUint32(24,bytes.length,true);
 bytes.set(text,32);bytes.set(payload,32+text.length);bytes.set(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes.subarray(0,-32))),bytes.length-32);return bytes;}
const valid=manifest.model.sharedFeatures,descriptors=[null,[],{},true,{...valid,extra:0},
 {...valid,schema:'unknown'},{...valid,width:8},{...valid,width:16.5},{...valid,offset:valid.offset+1},
 {...valid,offset:original.language.offset},{...valid,offset:Number.MAX_SAFE_INTEGER+1}];
for(const descriptor of descriptors){const bad=structuredClone(manifest);bad.model.sharedFeatures=descriptor;
 await assert.rejects(C.unpackModel(await rebuild(bad)),/MODEL_|GEOMETRIC_/);
 const model=structuredClone(original);model.sharedFeatures=descriptor;await assert.rejects(C.packModel(model),/MODEL_|GEOMETRIC_/);}
for(const name of ['language','tensor']){const bad=structuredClone(manifest);delete bad.model[name];
 await assert.rejects(C.unpackModel(await rebuild(bad)),/MODEL_|GEOMETRIC_/);}
const occupied=structuredClone(manifest);occupied.model.tensor.columns=49;
occupied.model.tensor.memory.byteLength=4*Math.ceil((occupied.model.tensor.rows+49)*occupied.model.tensor.rank/2);
await assert.rejects(C.unpackModel(await rebuild(occupied)),/MODEL_SHARED_FEATURES_INVALID/);
assert.deepEqual((await C.unpackModel(packed.bytes)).model,original);
""".replace('__SOURCE__',json.dumps(base64.b64encode(raw).decode('ascii'))))

    def test_native_base64_paths_match_binary_wire_and_honor_async_cancel(self):
        self.run_js(r"""
import{readFile}from'node:fs/promises';
const text=await readFile('./qml/components/engine/RelationCloudModelCodec.js','utf8'),
 start=text.indexOf('async function bytesToBase64Async('),end=text.indexOf('async function base64ToBytesAsync(',start);
assert.ok(start>0&&end>start);
class Bytes extends Uint8Array{}Object.defineProperty(Bytes.prototype,'toBase64',{value:undefined});
const build=environment=>new Function('Uint8Array','globalThis','FileReader','Blob',
 'const MAX_GUEST_MODEL_FILE_BYTES=64*1024*1024,need=(ok,code)=>{if(!ok)throw Error(code);};'+text.slice(start,end)+';return bytesToBase64Async;')
 (Bytes,environment,environment.FileReader,Blob);
let mode='ok',aborted=0,cancelled=false;
class Reader{readAsDataURL(blob){if(mode==='throw')throw Error('READ_FAILED');
 blob.arrayBuffer().then(buffer=>{if(mode==='progress-cancel'){cancelled=true;this.onprogress?.();return;}
  if(mode==='error'){this.onerror?.();return;}
  this.result=mode==='malformed'?'bad':'data:application/octet-stream;base64,'+Buffer.from(buffer).toString('base64');
  if(mode==='load-cancel')cancelled=true;this.onload?.();});}
 abort(){aborted++;this.onabort?.();}}
const browser=build({FileReader:Reader,Blob}),node=build({process:{release:{name:'node'}},Buffer}),fallback=build({}),
 task={check(){if(cancelled)throw Error('GEOMETRIC_CANCELLED');},async tick(){this.check();}};
for(const length of [0,1,2,3,24575,24576,24577,65537,1048577]){
 const bytes=Bytes.from({length},(_,i)=>(i*31+17)&255),before=bytes.slice(),expected=Buffer.from(bytes).toString('base64');
 for(const encode of [browser,node,fallback])assert.equal(await encode(bytes,task),expected);
 assert.deepEqual(bytes,before);
}
for(const value of ['progress-cancel','load-cancel']){mode=value;cancelled=false;await assert.rejects(browser(Bytes.of(1,2,3),task),/GEOMETRIC_CANCELLED/);}
assert.equal(aborted,1);cancelled=false;
for(const value of ['malformed','error','throw']){mode=value;await assert.rejects(browser(Bytes.of(1),task),/MODEL_BASE64|READ_FAILED/);}
""")

    def test_ternary_exact_bitpacking_sizes_and_independent_native_admission(self):
        value=self.run_js("""
const model=N.createModel(2048);model.factorCount=12;model.factors=new Uint8Array(2048*12);
for(let i=0;i<model.factors.length;i++)model.factors[i]=(i%3)*90;
for(let i=0;i<model.states.length;i++)model.states[i]=((i+1)%3)*90;
const packed=await C.packModel(model,{label:'Svenskt minne'}),loaded=await C.unpackModel(packed.base64);
same(model.factors,loaded.model.factors);same(model.states,loaded.model.states);
assert.equal(packed.modelBytes,26624);assert.ok(packed.byteLength<7500);
assert.equal(loaded.id,packed.id);assert.equal(loaded.label,'Svenskt minne');
assert.equal((await C.packModel(loaded.model,{label:loaded.label})).base64,packed.base64);
console.log(JSON.stringify({base64:packed.base64,bytes:packed.byteLength,id:packed.id}));
""")
        summary=validate_model_file(base64.b64decode(value['base64']))
        self.assertEqual(summary['id'],value['id'])
        self.assertEqual(summary['bytes'],value['bytes'])
        self.assertEqual(summary['modelBytes'],26624)

    def test_independent_native_fixture_decodes_partial_bytes_and_maximum_factor_count(self):
        raw=base64.b64encode(binary_fixture(n=5,p=1,label='Five')).decode()
        self.run_js("""
const loaded=await C.unpackModel(%s);
assert.deepEqual(Array.from(loaded.model.factors),[0,90,180,0,90]);
assert.deepEqual(Array.from(loaded.model.states),[90,180,0,90,180]);
const maximum=N.createModel(2048);maximum.factorCount=32;maximum.factors=new Uint8Array(65536).fill(180);
const p=await C.packModel(maximum);assert.ok(p.byteLength<17500);
same((await C.unpackModel(p.bytes)).model.factors,maximum.factors);
"""%json.dumps(raw))

    def test_async_pack_and_unpack_snapshot_borrowed_arrays_before_hash_wait(self):
        self.run_js("""
const model=N.createModel(16);model.states.fill(180);
const pending=C.packModel(model);model.states.fill(0);
const packed=await pending,wire=packed.bytes.slice(),read=C.unpackModel(wire);wire.fill(0);
const loaded=await read;assert.ok(loaded.model.states.every(v=>v===180));
model.states[0]=255;await assert.rejects(C.packModel(model),/NEURAL/);
""")

    def test_optional_learning_state_snapshots_and_restores_with_exact_same_model(self):
        value=self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
const dataset=L.prepareDataset(L.builtinCorpus(),{context:4,maxExamples:128});
const original=(await L.trainAsync(L.createModel(dataset.vocab,{hidden:8,context:4,seed:123}),dataset,
 {updates:20,budgetMs:5000,learningRate:.04})).model,expected=L.cloneModel(original);
const state={schema:'gg.cloud-omni.session.v1',revision:7,materials:[
 {kind:'text',value:'solen lyser. vi lär samma modell.'},
 {kind:'rows',value:JSON.stringify({input:['f','1','2','_'],target:'2'})}]};
const stateBefore=structuredClone(state),plain=await C.packModel(expected,{label:'Ett nät'});
const pending=C.packModel(original,{label:'Ett nät',learningState:state});
state.revision=8;state.materials[0].value='ändrad text';original.input.fill(0);
const packed=await pending,loaded=await C.unpackModel(packed.bytes);
assert.deepEqual(loaded.learningState,stateBefore);assert.deepEqual(loaded.model,expected);
assert.equal(loaded.learningStateBytes,new TextEncoder().encode(JSON.stringify(stateBefore)).byteLength);
const repeated=await C.packModel(loaded.model,{label:loaded.label,learningState:loaded.learningState});
assert.equal(repeated.base64,packed.base64);assert.ok(packed.byteLength<65536);
const noState=await C.packModel(expected,{label:'Ett nät'});
assert.equal(noState.base64,plain.base64);assert.ok(!Object.hasOwn(await C.unpackModel(plain.bytes),'learningState'));
const a=await L.trainAsync(expected,dataset,{updates:6,budgetMs:5000,learningRate:.04});
const b=await L.trainAsync(loaded.model,dataset,{updates:6,budgetMs:5000,learningRate:.04});
assert.equal(a.model.steps,b.model.steps);assert.equal(a.model.rng,b.model.rng);
for(const name of L.ARRAY_FIELDS)same(a.model[name],b.model[name]);
loaded.learningState.materials[0].value='lokal ändring';
assert.deepEqual((await C.unpackModel(packed.bytes)).learningState,stateBefore);
console.log(JSON.stringify({file:packed.base64,bytes:packed.byteLength,stateBytes:packed.learningStateBytes}));
""")
        native=validate_model_file(base64.b64decode(value['file']))
        self.assertTrue(native['hasLearningState'])
        self.assertEqual(native['learningStateBytes'],value['stateBytes'])
        self.assertEqual(native['bytes'],value['bytes'])

    def test_rehearsal_metadata_is_bounded_and_invalid_fields_fail_before_model_commit(self):
        self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
const m=L.createModel(['�','a','b'],{hidden:4,context:4}),valid={schema:'gg.cloud-omni.session.v1',revision:0,materials:[]};
for(const state of [null,{}, {...valid,extra:1},{...valid,revision:NaN},
 {...valid,materials:[{kind:'text',value:'å'.repeat(2049)}]},
 {...valid,materials:Array.from({length:17},()=>({kind:'text',value:'a'}))},
 {...valid,materials:Array.from({length:3},()=>({kind:'text',value:'a'.repeat(3000)}))},
 {...valid,materials:[{kind:'rows',value:'{"input":["a"],"target":"b"}'}]}])
 await assert.rejects(C.packModel(m,{learningState:state}),/OMNI_|MODEL_/);
await assert.rejects(C.packModel(N.createModel(4),{learningState:valid}),/MODEL_LEARNING_STATE_KIND_INVALID/);
const packed=await C.packModel(m,{learningState:valid}),h=new DataView(packed.bytes.buffer),at=32+h.getUint32(12,true),
 manifest=JSON.parse(new TextDecoder().decode(packed.bytes.subarray(32,at))),payload=packed.bytes.slice(at,-32);
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
const rebuild=async meta=>{
 const encoded=new TextEncoder().encode(canonical(meta)),out=new Uint8Array(32+encoded.length+payload.length+32),view=new DataView(out.buffer);
 out.set(packed.bytes.subarray(0,32));view.setUint32(12,encoded.length,true);view.setUint32(24,out.length,true);
 out.set(encoded,32);out.set(payload,32+encoded.length);
 out.set(new Uint8Array(await crypto.subtle.digest('SHA-256',out.subarray(0,-32))),out.length-32);return out;
};
const bad=structuredClone(manifest);bad.learningState.materials=[{kind:'script',value:'data'}];
await assert.rejects(C.unpackModel(await rebuild(bad)),/OMNI_|MODEL_/);
bad.learningState=structuredClone(valid);bad.learningState.revision=-1;
await assert.rejects(C.unpackModel(await rebuild(bad)),/OMNI_|MODEL_/);
""")

    def test_expanded_legacy_role_banks_and_rehearsal_roundtrip_preserve_old_logits(self):
        value=self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as carrier} from './qml/components/engine/RelationCloudMath.js';
const g=G.createGeometry(carrier({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true});
const original=S.installModelGeometry(L.createModel(['�','a','b'],{hidden:8,context:4,seed:123}),S.captureScene(g,.25));
const before=L.forward(original,'abba'),grown=L.extendVocabulary(original,['f','1','2','_']),expected=L.cloneModel(grown);
assert.deepEqual(Array.from(L.forward(grown,'abba').logits.subarray(0,3)),Array.from(before.logits));
const state={schema:'gg.cloud-omni.session.v1',revision:1,materials:[
 {kind:'rows',value:JSON.stringify({input:['f','1','2','_'],target:'2'})}]};
const pending=C.packModel(grown,{label:'Fortsatt geometriskt nät',learningState:state});
grown.scene.roles.hiddenBank=4;grown.output.fill(7);
const packed=await pending,loaded=await C.unpackModel(packed.bytes);
assert.deepEqual(loaded.model,expected);assert.deepEqual(loaded.learningState,state);
assert.deepEqual(Array.from(L.forward(loaded.model,'abba').logits.subarray(0,3)),Array.from(before.logits));
assert.deepEqual(loaded.model.scene.roles,{schema:'gg.cloud-language.roles.v1',baseVocab:3,hiddenBank:1024});
assert.ok(packed.byteLength<1048576);
const invalid=L.cloneModel(expected);invalid.scene.roles.hiddenBank=1023;
await assert.rejects(C.packModel(invalid),/LANGUAGE_|MODEL_/);
console.log(JSON.stringify({file:packed.base64,bytes:packed.byteLength}));
""")
        native=validate_model_file(base64.b64decode(value['file']))
        self.assertTrue(native['hasLearningState'])
        self.assertTrue(native['boundGeometry'])
        self.assertEqual(native['vocabularySize'],7)
        self.assertEqual(native['bytes'],value['bytes'])

    def test_tampering_base64_unknown_versions_and_oversized_input_rejected(self):
        self.run_js(r"""
const p=await C.packModel(N.createModel(16));
for(const bad of ['',p.base64+'\n','!!!!',p.base64.slice(0,-1),'AAAAAB=='])await assert.rejects(C.unpackModel(bad),/MODEL/);
for(const bad of [new Uint8Array(0),p.bytes.subarray(0,p.bytes.length-1),new Uint8Array(C.MAX_MODEL_FILE_BYTES+1)])await assert.rejects(C.unpackModel(bad),/MODEL/);
let b=p.bytes.slice();b[8]=2;await assert.rejects(C.unpackModel(b),/VERSION/);
b=p.bytes.slice();b[b.length-33]^=1;await assert.rejects(C.unpackModel(b),/INTEGRITY/);
await assert.rejects(C.packModel(N.createModel(16),{label:'bad\nlabel'}),/LABEL/);
""")

    def test_validly_hashed_invalid_codes_padding_duplicate_fields_and_sections_fail(self):
        self.run_js("""
const hash=async b=>new Uint8Array(await crypto.subtle.digest('SHA-256',b));
const p=await C.packModel(N.createModel(5)),original=p.bytes;
const resign=async b=>{b.set(await hash(b.subarray(0,b.length-32)),b.length-32);return b;};
let b=original.slice(),v=new DataView(b.buffer),at=32+v.getUint32(12,true);b[at]|=3;
await assert.rejects(C.unpackModel(await resign(b)),/TERNARY_CODE/);
b=original.slice();b[b.length-33]|=0x40;await assert.rejects(C.unpackModel(await resign(b)),/PADDING/);
const meta=JSON.parse(new TextDecoder().decode(original.subarray(32,at)));
meta.sections[1].offset=1;
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
const rebuild=async text=>{const m=new TextEncoder().encode(text),out=new Uint8Array(32+m.length+(original.length-at-32)+32);
out.set(original.subarray(0,32));const d=new DataView(out.buffer);d.setUint32(12,m.length,true);d.setUint32(24,out.length,true);
out.set(m,32);out.set(original.subarray(at,original.length-32),32+m.length);return resign(out);};
await assert.rejects(C.unpackModel(await rebuild(canonical(meta))),/SECTION/);
meta.sections[1].offset=0;
await assert.rejects(C.unpackModel(await rebuild('{"kind":"ternary",'+canonical(meta).slice(1))),/NONCANONICAL/);
""")

    @unittest.skipUnless((PROJECT/'qml/components/engine/RelationCloudLanguage.js').is_file(),'Language core not yet installed')
    def test_language_float32_bits_unicode_and_next_prediction_roundtrip(self):
        raw=base64.b64encode(binary_fixture('language',label='Språk 🧠')).decode()
        value=self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
const loaded=await C.unpackModel(%s),m=loaded.model;
m.input[0]=-0;m.output[0]=Math.fround(1e-40);
const packed=await C.packModel(m,{label:'Språk 🧠'}),again=await C.unpackModel(packed.bytes);
for(const name of ['input','hiddenBias','output','outputBias','generator','positions','velocities'])same(m[name],again.model[name]);
assert.deepEqual(m.vocab,again.model.vocab);assert.equal(again.model.steps,23);
assert.deepEqual(L.forward(m,'ab'),L.forward(again.model,'ab'));
console.log(JSON.stringify({file:packed.base64,id:packed.id}));
"""%json.dumps(raw))
        self.assertEqual(validate_model_file(base64.b64decode(value['file']))['id'],value['id'])

    def test_v1_language_native_wire_remains_byte_exact_when_repacked(self):
        raw=base64.b64encode(binary_fixture('language',label='Tidigare modell')).decode()
        self.run_js("""
const original=%s,loaded=await C.unpackModel(original);
assert.equal(loaded.model.schema,'gg.cloud-language.model.v1');assert.equal('scene' in loaded.model,false);
assert.equal((await C.packModel(loaded.model,{label:loaded.label})).base64,original);
"""%json.dumps(raw))

    def test_shared_language_scene_exact_roundtrip_predictions_and_native_admission(self):
        value=self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as carrier} from './qml/components/engine/RelationCloudMath.js';
const geometry=G.createGeometry(carrier({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true});
geometry.localPositions[0]=-0;geometry.pointSpin[0]=Math.fround(1e-40);
const scene=S.captureScene(geometry,.375),ds=L.prepareDataset(L.builtinCorpus(),{context:4,maxExamples:32});
const bound=S.installModelGeometry(L.createModel(ds.vocab,{hidden:16,context:4,seed:123}),scene);
const trained=await L.trainAsync(bound,ds,{updates:3,budgetMs:5000});assert.equal(trained.status,'PASS');const model=trained.model;
const packed=await C.packModel(model,{label:'Gemensamma nio klot'}),loaded=await C.unpackModel(packed.bytes);
assert.equal(loaded.model.schema,'gg.cloud-language.model.v2');
for(const name of L.ARRAY_FIELDS)same(model[name],loaded.model[name]);
for(const name of S.GEOMETRY_ARRAY_FIELDS)same(model.scene.geometry[name],loaded.model.scene.geometry[name]);
assert.deepEqual(model.scene,loaded.model.scene);assert.deepEqual(L.forward(model,'solen'),L.forward(loaded.model,'solen'));
assert.equal((await C.packModel(loaded.model,{label:loaded.label})).base64,packed.base64);
const a=await L.trainAsync(model,ds,{updates:2,budgetMs:5000}),b=await L.trainAsync(loaded.model,ds,{updates:2,budgetMs:5000});
assert.equal(a.status,'PASS');assert.equal(b.status,'PASS');assert.equal(a.model.rng,b.model.rng);
for(const name of L.ARRAY_FIELDS)same(a.model[name],b.model[name]);
console.log(JSON.stringify({file:packed.base64,id:packed.id,bytes:packed.byteLength,modelBytes:packed.modelBytes}));
""")
        native=validate_model_file(base64.b64decode(value['file']))
        self.assertEqual(native['id'],value['id'])
        self.assertEqual(native['bytes'],value['bytes'])
        self.assertEqual(native['modelBytes'],value['modelBytes'])
        self.assertEqual(native['clouds'],9)
        self.assertEqual(native['sceneTime'],.375)
        self.assertTrue(native['boundGeometry'])

    def test_shared_scene_snapshot_precedes_await_and_aliases_are_rejected(self):
        self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as carrier} from './qml/components/engine/RelationCloudMath.js';
const g=G.createGeometry(carrier({clouds:9,pointsPerCloud:16,layout:'central',distribution:'volume'}),{normalize:true});
const model=S.installModelGeometry(L.createModel(['�','a','b'],{hidden:8,context:2}),S.captureScene(g,.25)),expected=L.cloneModel(model);
const pending=C.packModel(model);model.scene.time=2;model.scene.geometry.localPositions.fill(0);model.input.fill(0);
const packed=await pending,wire=packed.bytes.slice(),read=C.unpackModel(wire);wire.fill(0);
const loaded=(await read).model;
assert.deepEqual(loaded,expected);assert.deepEqual(L.forward(loaded,'ab'),L.forward(expected,'ab'));
const alias=L.cloneModel(expected);alias.scene.geometry.pointSpin=alias.scene.geometry.localPositions;
await assert.rejects(C.packModel(alias),/ALIAS/);
const cross=L.cloneModel(expected);cross.positions=cross.scene.geometry.localPositions.subarray(0,cross.hidden*3);
await assert.rejects(C.packModel(cross),/ALIAS/);
const shared=L.cloneModel(expected);shared.scene.geometry.localPositions=new Float32Array(new SharedArrayBuffer(shared.scene.geometry.localPositions.byteLength));
await assert.rejects(C.packModel(shared),/ARRAY_INVALID/);
""")

    def test_shared_scene_codec_roundtrip_replays_at_canonical_clock_endpoint(self):
        value=self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createGeometryClock} from './qml/components/engine/RelationCloudClock.js';
import {createModel as carrier} from './qml/components/engine/RelationCloudMath.js';
const g=G.createGeometry(carrier({clouds:9,pointsPerCloud:16,layout:'central',distribution:'volume'}),{normalize:true});
const model=S.installModelGeometry(L.createModel(['�','a','b'],{hidden:8,context:2}),S.captureScene(g,12*3600));
const packed=await C.packModel(model),loaded=(await C.unpackModel(packed.bytes)).model;
assert.equal(loaded.scene.time,12*3600);assert.equal(createGeometryClock({now:()=>0}).reset(loaded.scene.time).time,12*3600);
assert.deepEqual(L.forward(model,'ab'),L.forward(loaded,'ab'));
console.log(JSON.stringify({file:packed.base64}));
""")
        self.assertEqual(validate_model_file(base64.b64decode(value['file']))['sceneTime'],12*3600)

    def test_shared_maximum_shape_and_small_scalar_spelling_stay_below_file_cap(self):
        value=self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as carrier} from './qml/components/engine/RelationCloudMath.js';
const g=G.createGeometry(carrier({clouds:16,pointsPerCloud:512,layout:'central',distribution:'volume'}),{normalize:true});
g.normalizationScale=1e-7;
const model=S.installModelGeometry(L.createModel(['�',...Array.from({length:63},(_,i)=>String.fromCodePoint(65+i))],{hidden:1024,context:8}),S.captureScene(g,1e-7));
const packed=await C.packModel(model),loaded=await C.unpackModel(packed.bytes);
assert.ok(packed.byteLength<1048576);assert.equal(packed.modelBytes,553248+8192*6*4+16*21*4);
for(const name of L.ARRAY_FIELDS)same(model[name],loaded.model[name]);
for(const name of S.GEOMETRY_ARRAY_FIELDS)same(model.scene.geometry[name],loaded.model.scene.geometry[name]);
assert.deepEqual(L.forward(model,'ABCD'),L.forward(loaded.model,'ABCD'));
console.log(JSON.stringify({file:packed.base64,id:packed.id,bytes:packed.byteLength}));
""")
        native=validate_model_file(base64.b64decode(value['file']))
        self.assertTrue(native['boundGeometry'])
        self.assertEqual(native['id'],value['id'])
        self.assertEqual(native['sceneTime'],1e-7)

    def test_validly_hashed_invalid_scene_metadata_payload_and_alias_sections_fail(self):
        self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as carrier} from './qml/components/engine/RelationCloudMath.js';
const g=G.createGeometry(carrier({clouds:9,pointsPerCloud:16,layout:'central',distribution:'volume'}),{normalize:true});
const model=S.installModelGeometry(L.createModel(['�','a','b'],{hidden:8,context:2}),S.captureScene(g,.25));
const packed=await C.packModel(model),head=new DataView(packed.bytes.buffer),at=32+head.getUint32(12,true);
const manifest=JSON.parse(new TextDecoder().decode(packed.bytes.subarray(32,at))),payload=packed.bytes.slice(at,-32);
const canonical=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(canonical).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
const rebuild=async(meta,data=payload)=>{
 const text=new TextEncoder().encode(canonical(meta)),out=new Uint8Array(32+text.length+data.length+32);
 out.set(packed.bytes.subarray(0,32));const view=new DataView(out.buffer);view.setUint32(12,text.length,true);view.setUint32(24,out.length,true);
 out.set(text,32);out.set(data,32+text.length);out.set(new Uint8Array(await crypto.subtle.digest('SHA-256',out.subarray(0,-32))),out.length-32);return out;
};
for(const change of [m=>m.model.scene.time=-1,m=>m.model.scene.time=2**32,m=>m.model.scene.time=Infinity,
 m=>m.model.scene.geometry.count++,m=>m.model.scene.geometry.script='forbidden',
 m=>m.sections[7].name='scene.positions',m=>m.sections[8].offset=m.sections[7].offset]){
 const bad=structuredClone(manifest);change(bad);await assert.rejects(C.unpackModel(await rebuild(bad)),/MODEL_/);
}
for(const [name,index,value] of [['pointSpin',0,6.1],['frames',0,.5],['centers',g.centerCloud*3,.1],['localPositions',0,NaN]]){
 const data=payload.slice(),section=manifest.sections.find(s=>s.name==='scene.'+name);
 new DataView(data.buffer).setFloat32(section.offset+index*4,value,true);
 await assert.rejects(C.unpackModel(await rebuild(manifest,data)),/GEOMETRY|MODEL_|LANGUAGE_SCENE/);
}
// A valid scene paired with hidden coordinates from a different frame is not
// an acceptable v2 model, even though each individual vector is in bounds.
const changed=payload.slice(),position=manifest.sections.find(s=>s.name==='positions');
const view=new DataView(changed.buffer);view.setFloat32(position.offset,view.getFloat32(position.offset,true)+.001,true);
await assert.rejects(C.unpackModel(await rebuild(manifest,changed)),/LANGUAGE/);
""")

    def test_larger_language_model_maximum_shape_and_native_reader_roundtrip(self):
        value=self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
const m=L.createModel(['�',...Array.from({length:63},(_,i)=>String.fromCodePoint(65+i))],{hidden:1024,context:8,seed:123});
const packed=await C.packModel(m,{label:'Stor svensk modell'}),again=await C.unpackModel(packed.bytes);
assert.equal(packed.modelBytes,553248);assert.ok(packed.byteLength<1048576);assert.equal(again.model.hidden,1024);
for(const name of L.ARRAY_FIELDS)same(m[name],again.model[name]);
assert.deepEqual(L.forward(m,'ABCD'),L.forward(again.model,'ABCD'));
await assert.rejects(C.packModel({...m,hidden:1025}),/LANGUAGE_HIDDEN/);
console.log(JSON.stringify({file:packed.base64,bytes:packed.byteLength,id:packed.id}));
""")
        native=validate_model_file(base64.b64decode(value['file']))
        self.assertEqual(native['hidden'],1024)
        self.assertEqual(native['id'],value['id'])
        self.assertEqual(native['modelBytes'],553248)
        self.assertEqual(native['bytes'],value['bytes'])

    @unittest.skipUnless((PROJECT/'qml/components/engine/RelationCloudLanguage.js').is_file(),'Language core not yet installed')
    def test_trained_language_checkpoint_continues_sgd_and_generation_exactly(self):
        value=self.run_js("""
import * as L from './qml/components/engine/RelationCloudLanguage.js';
const dataset=L.prepareDataset(L.builtinCorpus(),{context:4,maxExamples:256});
const initial=L.createModel(dataset.vocab,{context:4,hidden:16,seed:123});
const trained=await L.trainAsync(initial,dataset,{updates:120,budgetMs:5000,learningRate:.04});
const original=trained.model||trained,packed=await C.packModel(original,{label:'Fortsatt träning'});
const loaded=(await C.unpackModel(packed.base64)).model;
assert.deepEqual(L.forward(original,'solen'),L.forward(loaded,'solen'));
const a=await L.trainAsync(original,dataset,{updates:40,budgetMs:5000,learningRate:.04});
const b=await L.trainAsync(loaded,dataset,{updates:40,budgetMs:5000,learningRate:.04});
const ma=a.model||a,mb=b.model||b;
assert.equal(ma.steps,mb.steps);assert.equal(ma.rng,mb.rng);
for(const name of L.ARRAY_FIELDS)same(ma[name],mb[name]);
const ga=await L.generateAsync(ma,'solen',{length:24,temperature:.7,seed:555,budgetMs:5000});
const gb=await L.generateAsync(mb,'solen',{length:24,temperature:.7,seed:555,budgetMs:5000});
// Wall/CPU measurements vary between executions; every model, output, RNG
// value and geometric sample must remain exactly reproducible.
const {elapsedMs:ta,cpuMs:ca,...ra}=ga,{elapsedMs:tb,cpuMs:cb,...rb}=gb;assert.deepEqual(ra,rb);
for(const duration of [ta,tb,ca,cb])assert.ok(Number.isFinite(duration)&&duration>=0);
console.log(JSON.stringify({bytes:packed.byteLength,modelBytes:packed.modelBytes,trainedSteps:original.steps}));
""")
        self.assertLess(value['bytes'],8000)
        self.assertEqual(value['trainedSteps'],120)


    def test_geometric_coordinate_only_checkpoint_owns_async_scene_and_rehearsal_data(self):
        value=self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),{normalize:true}),.375);
const model=K.createLegacyModel(scene,['�','a','b','å'],{hidden:8,seed:123});
model.scene.geometry.localPositions[model.scene.geometry.count*3-1]=-0;
const expected=K.cloneModel(model),state={schema:'gg.cloud-omni.session.v1',revision:2,materials:[{kind:'text',value:'solen lyser.'}]},replay=structuredClone(state);
const pending=C.packModel(model,{label:'Koordinatdator',learningState:state});
model.scene.geometry.localPositions.fill(0);model.scene.time=23;model.vocab[1]='x';state.materials[0].value='ändrad text';
const packed=await pending,loaded=await C.unpackModel(packed.bytes);
assert.equal(packed.kind,'geometric');assert.deepEqual(loaded.learningState,replay);assert.deepEqual(loaded.model,expected);
for(const name of S.GEOMETRY_ARRAY_FIELDS)same(expected.scene.geometry[name],loaded.model.scene.geometry[name]);
const view=new DataView(packed.bytes.buffer),manifest=JSON.parse(new TextDecoder().decode(packed.bytes.subarray(32,32+view.getUint32(12,true))));
assert.deepEqual(Object.keys(manifest.model).sort(),['bits','context','hidden','scale','scene','schema','vocab']);
assert.deepEqual(manifest.sections.map(s=>s.name),S.GEOMETRY_ARRAY_FIELDS.map(name=>'scene.'+name));
assert.equal(packed.modelBytes,S.sceneBytes(expected.scene));assert.equal(manifest.sections.length,7);
assert.equal((await C.packModel(loaded.model,{label:loaded.label,learningState:loaded.learningState})).base64,packed.base64);
assert.ok(!Object.hasOwn(await C.unpackModel((await C.packModel(expected)).bytes),'learningState'));
console.log(JSON.stringify({file:packed.base64,bytes:packed.byteLength,modelBytes:packed.modelBytes,cells:K.requiredCells(8,4)}));
""")
        summary=validate_model_file(base64.b64decode(value['file']))
        self.assertEqual(summary['kind'],'geometric');self.assertEqual(summary['cells'],value['cells'])
        self.assertEqual(summary['modelBytes'],value['modelBytes']);self.assertEqual(summary['bytes'],value['bytes'])
        self.assertTrue(summary['hasLearningState']);self.assertEqual(summary['steps'],0)

    def test_geometric_machine_continues_training_and_inference_from_coordinates_bit_exactly(self):
        value=self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),{normalize:true}),.375);
const vocab=['�','a','b','å'],split={count:2,context:4,contexts:Uint16Array.from([1,2,1,2,2,1,2,1]),targets:Uint16Array.from([1,2])};
const data={vocab,context:4,train:split,validation:split};
const trained=await K.trainAsync(K.createLegacyModel(scene,vocab,{hidden:8,seed:123}),data,{steps:5,learningRate:.25});
assert.equal(trained.status,'PASS');assert.equal(K.describe(trained.model).steps,5);
const packed=await C.packModel(trained.model,{label:'Fortsatt geometrisk träning'}),loaded=(await C.unpackModel(packed.bytes)).model;
assert.deepEqual(K.inspect(loaded),K.inspect(trained.model));
const a=await K.trainAsync(trained.model,data,{steps:4,learningRate:.25}),b=await K.trainAsync(loaded,data,{steps:4,learningRate:.25});
assert.deepEqual(K.inspect(a.model),K.inspect(b.model));assert.deepEqual(a.after,b.after);
for(const name of S.GEOMETRY_ARRAY_FIELDS)same(a.model.scene.geometry[name],b.model.scene.geometry[name]);
const fa=K.forward(a.model,[1,2,1,2]),fb=K.forward(b.model,[1,2,1,2]);
assert.equal(fa.answer,fb.answer);assert.deepEqual(fa.probabilities,fb.probabilities);
for(const name of S.GEOMETRY_ARRAY_FIELDS)same(fa.model.scene.geometry[name],fb.model.scene.geometry[name]);
assert.equal(K.describe(fa.model).steps,9);assert.equal(K.describe(fa.model).transitions,39);
assert.deepEqual(Object.keys(fa.model).sort(),['bits','context','hidden','scale','scene','schema','vocab']);
const continued=await C.packModel(fa.model,{label:'Koordinatfortsättning'});
console.log(JSON.stringify({file:continued.base64,steps:K.describe(fa.model).steps,transitions:K.describe(fa.model).transitions}));
""")
        summary=validate_model_file(base64.b64decode(value['file']))
        self.assertEqual(summary['steps'],value['steps']);self.assertEqual(summary['transitions'],value['transitions'])
        self.assertEqual(summary['steps'],9);self.assertEqual(summary['transitions'],39)

    def test_independent_geometric_fixture_decodes_and_rejects_shadow_fields_or_insufficient_cells(self):
        raw=base64.b64encode(geometric_fixture()).decode('ascii')
        self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
const loaded=await C.unpackModel(%s),m=loaded.model;assert.equal(loaded.kind,'geometric');
assert.equal(K.describe(m).requiredCells,85);assert.equal(K.inspect(m).steps,0);
assert.equal((await C.packModel(m,{label:loaded.label})).base64,loaded.base64);
for(const [field,value] of [['input',new Float32Array(4)],['seed',17],['rng',1],['steps',3],['bits',15],['scale',512],['context',3],['hidden',65]]){
 await assert.rejects(C.packModel({...m,[field]:value}),/GEOMETRIC|MODEL_/);
}
const roles=K.cloneModel(m);roles.scene.roles={schema:'gg.cloud-language.roles.v1',baseVocab:4,hiddenBank:4};
await assert.rejects(C.packModel(roles),/GEOMETRIC|MODEL_|LANGUAGE_SCENE/);
const spinning=K.cloneModel(m);spinning.scene.geometry.pointSpin[0]=.01;
await assert.rejects(C.packModel(spinning),/GEOMETRIC/);
const tooSmall=K.cloneModel(m);tooSmall.hidden=64;
await assert.rejects(C.packModel(tooSmall),/GEOMETRIC_CAPACITY/);
await assert.rejects(C.packModel(m,{learningState:{schema:'gg.cloud-omni.session.v1',revision:0,materials:[],input:[]}}),/OMNI|MODEL_/);
"""%json.dumps(raw))


    def test_xyz_volume_codec_owns_scene_snapshot_and_uses_only_v2_axis_metadata(self):
        value=self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:8,layout:'central',distribution:'volume'}),{normalize:true}),.375);
const model=K.createModel(scene,['�','a','b','å'],{hidden:8,seed:123});model.scene.geometry.pointSpin[0]=-0;
assert.equal(model.schema,'gg.cloud-geometric-computer.model.v2');assert.equal(K.describe(model).requiredPoints,63);
assert.throws(()=>K.createLegacyModel(scene,model.vocab,{hidden:8}),/CAPACITY/);
const expected=K.cloneModel(model),state={schema:'gg.cloud-omni.session.v1',revision:3,materials:[{kind:'text',value:'solen lyser.'}]},before=structuredClone(state);
const pending=C.packModel(model,{label:'XYZ-volym',learningState:state});
model.scene.geometry.localPositions.fill(0);model.scene.time=90;model.vocab[1]='x';state.revision=99;
const packed=await pending,loaded=await C.unpackModel(packed.bytes);
assert.deepEqual(loaded.model,expected);assert.deepEqual(loaded.learningState,before);
for(const name of S.GEOMETRY_ARRAY_FIELDS)same(expected.scene.geometry[name],loaded.model.scene.geometry[name]);
const view=new DataView(packed.bytes.buffer),manifest=JSON.parse(new TextDecoder().decode(packed.bytes.subarray(32,32+view.getUint32(12,true))));
assert.deepEqual(Object.keys(manifest.model).sort(),['axisBits','bits','context','hidden','scale','scene','schema','vocab']);
assert.equal(manifest.model.axisBits,12);assert.equal(manifest.sections.length,7);
assert.deepEqual(manifest.sections.map(x=>x.name),S.GEOMETRY_ARRAY_FIELDS.map(x=>'scene.'+x));
assert.equal((await C.packModel(loaded.model,{label:loaded.label,learningState:loaded.learningState})).base64,packed.base64);
for(const patch of [{axisBits:11},{axisBits:undefined},{input:new Float32Array(2)},{rng:1},{steps:2}])await assert.rejects(C.packModel({...expected,...patch}),/GEOMETRIC|MODEL_/);
console.log(JSON.stringify({file:packed.base64,bytes:packed.byteLength,modelBytes:packed.modelBytes}));
""")
        summary=validate_model_file(base64.b64decode(value['file']))
        self.assertEqual(summary['axisBits'],12);self.assertEqual(summary['memoryPoints'],63)
        self.assertEqual(summary['bytes'],value['bytes']);self.assertEqual(summary['modelBytes'],value['modelBytes'])

    def test_xyz_migration_preserves_every_logical_word_and_next_sgd_after_reopen(self):
        value=self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),{normalize:true}),.375);
const vocab=['�','a','b','å'],split={count:2,context:4,contexts:Uint16Array.from([1,2,1,2,2,1,2,1]),targets:Uint16Array.from([1,2])},data={vocab,context:4,train:split,validation:split};
const trained=await K.trainAsync(K.createLegacyModel(scene,vocab,{hidden:8,seed:0xfedcba98}),data,{steps:5,learningRate:.25});
const state={schema:'gg.cloud-omni.session.v1',revision:4,materials:[{kind:'text',value:'samma inlärda modell.'}]};
const oldFile=await C.packModel(trained.model,{label:'V1 bevaras',learningState:state}),oldLoaded=await C.unpackModel(oldFile.bytes);
const oldCoordinates=oldLoaded.model.scene.geometry.localPositions.slice(),oldWords=K.inspect(oldLoaded.model).words;
const migrated=K.migrateModel(oldLoaded.model);assert.equal(migrated.schema,K.MODEL_SCHEMA);assert.equal(migrated.axisBits,12);
same(oldLoaded.model.scene.geometry.localPositions,oldCoordinates);assert.deepEqual(K.inspect(migrated).words,oldWords);
assert.equal((await C.packModel(oldLoaded.model,{label:oldLoaded.label,learningState:oldLoaded.learningState})).base64,oldFile.base64);
const newFile=await C.packModel(migrated,{label:'V2 fortsätter',learningState:oldLoaded.learningState}),restored=await C.unpackModel(newFile.bytes);
assert.deepEqual(restored.learningState,state);assert.deepEqual(K.inspect(restored.model).words,oldWords);
const a=await K.trainAsync(oldLoaded.model,data,{steps:3,learningRate:.125}),b=await K.trainAsync(restored.model,data,{steps:3,learningRate:.125});
assert.deepEqual(K.inspect(a.model).words,K.inspect(b.model).words);assert.deepEqual(a.after,b.after);
const fa=K.forward(a.model,[1,2,1,2]),fb=K.forward(b.model,[1,2,1,2]);assert.equal(fa.answer,fb.answer);assert.deepEqual(fa.probabilities,fb.probabilities);
assert.deepEqual(K.inspect(fa.model).words,K.inspect(fb.model).words);
console.log(JSON.stringify({legacy:oldFile.base64,volume:newFile.base64,steps:K.describe(restored.model).steps,words:oldWords.length,points:K.describe(restored.model).requiredPoints}));
""")
        old=validate_model_file(base64.b64decode(value['legacy']));new=validate_model_file(base64.b64decode(value['volume']))
        self.assertNotIn('axisBits',old);self.assertEqual(new['axisBits'],12)
        self.assertEqual((old['steps'],old['transitions']),(new['steps'],new['transitions']))
        self.assertEqual(new['steps'],value['steps']);self.assertEqual(new['cells'],value['words'])
        self.assertEqual(new['memoryPoints'],value['points'])

    def test_independent_xyz_wire_decodes_high_36_bit_chunks_and_preserves_padding(self):
        raw=base64.b64encode(volume_fixture(cells={0:65535,1:43690,2:21845,3:32769,79:65535,80:65534,81:65533},
            axis_overrides={113:4080,114:4095,215:1733})).decode('ascii')
        self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
import {observeGeometry} from './qml/components/engine/RelationCloudGeometry.js';
const loaded=await C.unpackModel(%s),m=loaded.model,state=K.inspect(m);
assert.equal(m.schema,K.MODEL_SCHEMA);assert.equal(m.axisBits,12);assert.equal(K.describe(m).requiredPoints,38);
assert.deepEqual(Array.from(state.words.subarray(0,4)),[65535,43690,21845,32769]);
assert.equal(state.steps,65535+65534*65536+65533*65536**2);
assert.equal((await C.packModel(m,{label:loaded.label})).base64,loaded.base64);
const original=V.read(observeGeometry(m.scene.geometry,m.scene.time),{wordCount:state.words.length}),advanced=K.forward(m,[1,2,1,2]).model;
const current=V.read(observeGeometry(advanced.scene.geometry,advanced.scene.time),{wordCount:state.words.length});
assert.equal(original.axisWords[113]&4080,4080);assert.equal(current.axisWords[113]&4080,4080);
assert.equal(current.axisWords[114],4095);assert.equal(current.axisWords[215],1733);
for(let point=38;point<m.scene.geometry.count;point++){
 const id=(point%%m.scene.geometry.clouds)*m.scene.geometry.pointsPerCloud+Math.floor(point/m.scene.geometry.clouds),at=id*3;
 same(m.scene.geometry.localPositions.subarray(at,at+3),advanced.scene.geometry.localPositions.subarray(at,at+3));
}
"""%json.dumps(raw))

    def test_xyz_codec_minimum_capacity_and_v1_metadata_remain_distinct(self):
        volume=base64.b64encode(volume_fixture(clouds=1,points=38)).decode('ascii')
        legacy=base64.b64encode(geometric_fixture(clouds=1,points=85)).decode('ascii')
        self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
const v=await C.unpackModel(%s),p=await C.unpackModel(%s);
assert.equal(K.describe(v.model).requiredPoints,38);assert.equal(K.describe(p.model).requiredPoints,85);
assert.equal((await C.packModel(p.model,{label:p.label})).base64,p.base64);
assert.equal((await C.packModel(v.model,{label:v.label})).base64,v.base64);
assert.ok(!Object.hasOwn(p.model,'axisBits'));
await assert.rejects(C.packModel({...p.model,axisBits:12}),/FIELDS|SCHEMA/);
const missing={...v.model};delete missing.axisBits;await assert.rejects(C.packModel(missing),/FIELDS|SCHEMA/);
"""%(json.dumps(volume),json.dumps(legacy)))

    def test_xyz_processor_codec_owns_descriptor_scene_and_rehearsal_without_shadow_sections(self):
        value=self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),{normalize:true}),.375);
const original=K.createModel(scene,['�','a','b','å'],{hidden:8,seed:123}),words=K.inspect(original).words.slice();
const program=Uint32Array.from([0x00700093,0x00500113,0x002081b3,0x08302023,0x00100073]);
const model=K.attachProgram(original,program,{ramBytes:256});model.scene.geometry.pointSpin[0]=-0;
assert.equal(model.schema,K.MACHINE_MODEL_SCHEMA);assert.deepEqual(K.inspect(model).words.subarray(0,words.length),words);
assert.equal(K.inspectProcessor(model).pc,0);assert.equal(K.inspectProcessor(model).retired,0);
const expected=structuredClone(model),replay={schema:'gg.cloud-omni.session.v1',revision:7,materials:[{kind:'text',value:'samma modell fortsätter.'}]},state=structuredClone(replay);
const pending=C.packModel(model,{label:'Samma geometriska processor',learningState:replay});
model.machine.ramBytes=512;model.machine.schema='changed';model.scene.geometry.localPositions.fill(0);model.scene.time=29;model.vocab[1]='x';replay.revision=8;
const packed=await pending,loaded=await C.unpackModel(packed.bytes);
assert.deepEqual(loaded.model,expected);assert.deepEqual(loaded.learningState,state);assert.equal(loaded.kind,'geometric');
for(const name of S.GEOMETRY_ARRAY_FIELDS)same(expected.scene.geometry[name],loaded.model.scene.geometry[name]);
assert.deepEqual(K.inspectProcessor(loaded.model),K.inspectProcessor(expected));assert.deepEqual(K.inspect(original).words,words);
const view=new DataView(packed.bytes.buffer),manifest=JSON.parse(new TextDecoder().decode(packed.bytes.subarray(32,32+view.getUint32(12,true))));
assert.deepEqual(Object.keys(manifest.model).sort(),['axisBits','bits','context','hidden','machine','scale','scene','schema','vocab']);
assert.deepEqual(manifest.model.machine,{ramBytes:256,schema:K.PROCESSOR_SCHEMA});assert.equal(manifest.sections.length,7);
assert.deepEqual(manifest.sections.map(s=>s.name),S.GEOMETRY_ARRAY_FIELDS.map(name=>'scene.'+name));
assert.equal((await C.packModel(loaded.model,{label:loaded.label,learningState:loaded.learningState})).base64,packed.base64);
const cpu=K.inspectProcessor(loaded.model);assert.equal(cpu.retired,0);assert.equal(cpu.registers[3],0);assert.equal(cpu.ram[128],0);
console.log(JSON.stringify({file:packed.base64,bytes:packed.byteLength,cells:K.inspect(loaded.model).words.length,processor:{ramBytes:cpu.ramBytes,pc:cpu.pc,trapCode:cpu.trapCode,retired:cpu.retired}}));
""")
        summary=validate_model_file(base64.b64decode(value['file']))
        self.assertEqual(summary['processor'],value['processor']);self.assertEqual(summary['cells'],value['cells'])
        self.assertEqual(summary['bytes'],value['bytes']);self.assertTrue(summary['hasLearningState'])

    def test_independent_xyz_processor_wire_preserves_faulting_pc_ram_and_rejects_bad_cpu_fields(self):
        raw=machine_fixture(cells={87:0xcdef,88:0x89ab,149:2,154:23,157:65535,158:65535})
        invalid=[]
        for descriptor in [None,{},[],{'schema':'unknown','ramBytes':256},{'schema':'gg.cloud-geometric-cpu.rv32i.v1','ramBytes':True},
                           {'schema':'gg.cloud-geometric-cpu.rv32i.v1','ramBytes':258},
                           {'schema':'gg.cloud-geometric-cpu.rv32i.v1','ramBytes':256,'registers':[]}]:
            manifest,payload=parsed(raw);manifest['model']['machine']=descriptor;invalid.append(assemble(manifest,payload))
        invalid.extend([machine_fixture(cells={85:1}),machine_fixture(cells={86:1}),machine_fixture(cells={151:10}),machine_fixture(clouds=1,points=126)])
        self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
const loaded=await C.unpackModel(%s),cpu=K.inspectProcessor(loaded.model);
assert.equal(loaded.model.schema,K.MACHINE_MODEL_SCHEMA);assert.equal(cpu.pc,2);assert.equal(cpu.trapCode,0);assert.equal(cpu.retired,23);
assert.equal(cpu.registers[1],0x89abcdef);assert.deepEqual(Array.from(cpu.ram.subarray(0,4)),[255,255,255,255]);
assert.equal((await C.packModel(loaded.model,{label:loaded.label})).base64,loaded.base64);
assert.equal(K.inspectProcessor(loaded.model).retired,23,'read-only load ran guest instructions');
for(const source of %s)await assert.rejects(C.unpackModel(source),/MODEL_|GEOMETRIC_|CPU_|RV32/);
"""%(json.dumps(base64.b64encode(raw).decode('ascii')),json.dumps([base64.b64encode(value).decode('ascii') for value in invalid])))

    def test_xyz_processor_resumes_exact_next_instruction_and_neural_memory_after_reload(self):
        value=self.run_js("""
import * as K from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),{normalize:true}),.375),vocab=['�','a','b','å'];
const split={count:2,context:4,contexts:Uint16Array.from([1,2,1,2,2,1,2,1]),targets:Uint16Array.from([1,2])},data={vocab,context:4,train:split,validation:split};
const trained=await K.trainAsync(K.createModel(scene,vocab,{hidden:8,seed:123}),data,{steps:5,learningRate:.125,budgetMs:0});
assert.equal(trained.status,'PASS');const neuralWords=K.inspect(trained.model).words.slice();
const program=Uint32Array.from([0x00700093,0x00500113,0x002081b3,0x08302023,0x00100073]),attached=K.attachProgram(trained.model,program,{ramBytes:256});
const partial=await K.runProcessorAsync(attached,{instructions:2,budgetMs:0,yieldEvery:1});
assert.equal(partial.status,'PASS');assert.equal(partial.processor.pc,8);assert.equal(partial.processor.retired,2);
assert.deepEqual(K.inspect(partial.model).words.subarray(0,neuralWords.length),neuralWords);
const packed=await C.packModel(partial.model,{label:'CPU fortsätter samma modell'}),restored=(await C.unpackModel(packed.bytes)).model;
assert.deepEqual(K.inspectProcessor(restored),K.inspectProcessor(partial.model));
assert.deepEqual(K.inspect(restored).words,K.inspect(partial.model).words);
const expectedNext=K.stepProcessor(partial.model),actualNext=K.stepProcessor(restored);
assert.deepEqual(K.inspect(expectedNext.model).words,K.inspect(actualNext.model).words);
assert.equal(actualNext.processor.registers[3],12);assert.equal(actualNext.processor.retired,3);
const a=await K.runProcessorAsync(expectedNext.model,{instructions:8,budgetMs:0}),b=await K.runProcessorAsync(actualNext.model,{instructions:8,budgetMs:0});
assert.equal(a.stopReason,'HALTED');assert.equal(b.stopReason,'HALTED');assert.deepEqual(a.processor,b.processor);
assert.deepEqual(Array.from(b.processor.ram.subarray(128,132)),[12,0,0,0]);assert.equal(b.processor.registers[3],12);
assert.deepEqual(K.inspect(a.model).words,K.inspect(b.model).words);
assert.deepEqual(K.inspect(b.model).words.subarray(0,neuralWords.length),neuralWords);
for(const name of S.GEOMETRY_ARRAY_FIELDS)same(a.model.scene.geometry[name],b.model.scene.geometry[name]);
const final=await C.packModel(b.model,{label:'CPU klart · samma neurala minne'});
console.log(JSON.stringify({file:final.base64,processor:{ramBytes:b.processor.ramBytes,pc:b.processor.pc,trapCode:b.processor.trapCode,retired:b.processor.retired},steps:K.describe(b.model).steps}));
""")
        summary=validate_model_file(base64.b64decode(value['file']))
        self.assertEqual(summary['processor'],value['processor']);self.assertEqual(summary['steps'],5)


if __name__=='__main__':
    unittest.main()
