"""One-sphere sparse tensor checkpoints, independent literal XYZ fixtures.

Large logical shape tests allocate only a handful of pages. They prove address
and checkpoint continuity, not dense training or all144million learned values.
Only an owned ArtifactBudget store is written; no user model is read or changed.
"""
from __future__ import annotations

import base64
import copy
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backend import game_engine_model_store as M
from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_model_store import assemble, parsed, volume_fixture
from tests.test_game_engine_cloud_guest_codec import guest_fixture, page_position

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
TENSOR='gg.cloud-geometric-tensor.matrix.v1'
FACTORIZED='gg.cloud-geometric-tensor.factorized.v1'
SINGLE='gg.cloud-paged-geometry.single-cloud-memory.v1'
BINDING='gg.cloud-geometric-tensor.mlp-binding.v1'


def tensor_fixture(*,rows=12000,columns=12000,cloud=7,pages=(0,16384,70312),values=None,guest=False,rank=None,binding=False,primary_cells=None):
    manifest,payload=parsed(guest_fixture(pages=(),cells=primary_cells) if guest else volume_fixture(points=32,cells=primary_cells))
    parameters=rows*columns if rank is None else (rows+columns)*rank
    byte_length=4*((parameters+1)//2)
    manifest['model']['tensor']=dict(schema=TENSOR if rank is None else FACTORIZED,rows=rows,columns=columns,bits=16,scale=1024,
        memory=dict(schema=SINGLE,byteLength=byte_length,fixedCloud=cloud,pageCount=len(pages)))
    if rank is not None:manifest['model']['tensor']['rank']=rank
    if binding:manifest['model']['tensorBinding']=BINDING
    cells=[]
    for page in pages:
        for offset in range(1024):
            word=page*1024+offset
            position=page_position((values or {}).get(word,0),word)
            q=[int((value+.5)*width) for value,width in zip(position,(2048,2048,1024))]
            cells.append(q[0]|(q[1]<<11)|(q[2]<<22))
    for name,array,encoding,code in [('tensor.memory.pageIndices',pages,'f32le','f'),('tensor.memory.pageCells',cells,'u32le','I')]:
        wire=struct.pack('<'+str(len(array))+code,*array)
        manifest['sections'].append(dict(name=name,encoding=encoding,count=len(array),offset=len(payload),bytes=len(wire)))
        payload.extend(wire)
    return assemble(manifest,payload)


def changed(raw,callback):
    manifest,payload=parsed(raw);callback(manifest,payload);return assemble(manifest,payload)


class TensorNativeCodecTests(unittest.TestCase):
    @unittest.skipUnless(M.np is not None,'Optional NumPy required')
    def test_one_packed_page_uses_exact_vector_observation_and_keeps_scalar_oracle_fallback(self):
        raw=tensor_fixture(pages=(70312,))
        with patch.object(M,'_guest_page_coordinates',M._guest_page_coordinates_scalar):
            expected=M.validate_model_file(raw)
        with patch.object(M,'_guest_page_coordinates_vector',wraps=M._guest_page_coordinates_vector) as vector:
            self.assertEqual(M.validate_model_file(raw),expected)
            self.assertEqual(vector.call_count,1)
        with patch.object(M,'np',None),patch.object(M,'_guest_page_coordinates_vector',side_effect=AssertionError('Unavailable vector called')):
            self.assertEqual(M.validate_model_file(raw),expected)
        with (patch.object(M,'_guest_page_coordinates_vector',side_effect=M.ModelStoreError('MODEL_PAGED_MARGIN_INVALID')),
                patch.object(M,'_guest_page_coordinates_scalar',wraps=M._guest_page_coordinates_scalar) as oracle):
            self.assertEqual(M.validate_model_file(raw),expected)
            self.assertEqual(oracle.call_count,1,'A conservative vector rejection retains the unchanged scalar margin oracle')
        bad=tensor_fixture(rows=1,columns=1,pages=(0,),values={0:1<<16})
        with (patch.object(M,'_guest_page_coordinates_vector',wraps=M._guest_page_coordinates_vector) as vector,
                patch.object(M,'_guest_page_coordinates_scalar',wraps=M._guest_page_coordinates_scalar) as oracle):
            with self.assertRaisesRegex(M.ModelStoreError,'MODEL_TENSOR_PADDING_INVALID'):
                M.validate_model_file(bad)
            self.assertEqual(vector.call_count,1)
            self.assertEqual(oracle.call_count,1,'Malformed padding preserves the literal first-error diagnostic')

    def test_bound_learning_has_one_factor_authority_and_preserves_same_checkpoint(self):
        fixtures=[tensor_fixture(rows=65536,columns=65536,rank=128,pages=(0,4096,8191),binding=True,
                                 values={0:0xffff8000,4194304:0x1234abcd,8388607:0x7fff8001}),
                  tensor_fixture(rows=65536,columns=65536,rank=128,pages=(),binding=True,guest=True)]
        for raw in fixtures:
            summary=M.validate_model_file(raw)
            self.assertTrue(summary['factorLearning'])
            self.assertEqual(summary['tensorRank'],128)
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            store=M.ModelStore(scratch.path/'models')
            for raw in fixtures:
                result=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode()}))
                self.assertEqual(result['status'],'PASS',result)
                loaded=store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
                self.assertEqual(base64.b64decode(loaded['file']),raw)
                self.assertTrue(loaded['factorLearning'])
            self.assertEqual(len(store.request('model-list')['entries']),1)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_bound_learning_rejects_missing_incompatible_tensor_and_competing_primary_weights(self):
        raw=tensor_fixture(rows=65536,columns=65536,rank=128,pages=(),binding=True)
        for value in ('other',None,True,{},[]):
            with self.subTest(binding=value),self.assertRaisesRegex(M.ModelStoreError,'MODEL_TENSOR_BINDING_INVALID'):
                M.validate_model_file(changed(raw,lambda m,p,value=value:m['model'].__setitem__('tensorBinding',value)))
        invalid=[tensor_fixture(rows=12000,columns=12000,binding=True,pages=()),
                 tensor_fixture(rows=65536,columns=65536,rank=127,binding=True,pages=()),
                 tensor_fixture(rows=63,columns=34,rank=128,binding=True,pages=()),
                 tensor_fixture(rows=64,columns=33,rank=128,binding=True,pages=())]
        for i,wire in enumerate(invalid):
            with self.subTest(case=i),self.assertRaisesRegex(M.ModelStoreError,'MODEL_TENSOR_BINDING_INVALID'):
                M.validate_model_file(wire)
        manifest,payload=parsed(raw);del manifest['model']['tensor'];manifest['sections']=manifest['sections'][:-2]
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_TENSOR_BINDING_INVALID'):
            M.validate_model_file(assemble(manifest,payload))
        # Exercise the first and final source weight words, including biases,
        # in both independent scalar and vector primary observation paths.
        model=parsed(raw)[0]['model'];last=model['hidden']*(2*model['context']+1+len(model['vocab']))+len(model['vocab'])-1
        for index in (0,last):
            bad=tensor_fixture(rows=65536,columns=65536,rank=128,pages=(),binding=True,primary_cells={index:1})
            with self.subTest(primary_word=index),self.assertRaisesRegex(M.ModelStoreError,'MODEL_TENSOR_PRIMARY_WEIGHTS_NOT_ZERO'):
                M.validate_model_file(bad)

    def test_bound_learning_reserves_inactive_neuron_cells_but_preserves_generic_data(self):
        rows=columns=65536;rank=128;hidden=4;vocab=4;features=8;right=rows*rank
        inactive=[hidden,hidden+1,vocab*rank,
                  right+hidden,right+features*rank,
                  right+(columns-2)*rank+hidden,
                  right+(columns-1)*rank+vocab]
        for index in inactive:
            word=index//2;value=65535<<((index%2)*16)
            raw=tensor_fixture(rows=rows,columns=columns,rank=rank,pages=(word//1024,),binding=True,values={word:value})
            with self.subTest(factor_index=index),self.assertRaisesRegex(M.ModelStoreError,'MODEL_TENSOR_RESERVED_NONZERO'):
                M.validate_model_file(raw)
            manifest,payload=parsed(raw);arrays={section['name'][6:]:struct.unpack_from('<'+str(section['count'])+'f',payload,section['offset'])
                for section in manifest['sections'] if section['name'].startswith('scene.')}
            section=manifest['sections'][-1];at=32+len(M._canonical(manifest))+section['offset']
            args=(manifest['model'],arrays,raw,[word//1024],(at,section['count']))
            options=dict(byte_length=33554432,fixed_cloud=7,tensor_weights=16777216,packed_cells=True)
            with self.assertRaisesRegex(M.ModelStoreError,'MODEL_TENSOR_RESERVED_NONZERO'):
                M._guest_page_coordinates_scalar(*args,**options)
            if M.np is not None:
                with self.assertRaisesRegex(M.ModelStoreError,'MODEL_TENSOR_RESERVED_NONZERO'):
                    M._guest_page_coordinates_vector(*args,**options)
        # Active coefficients and addresses outside the fixed future-neuron
        # reservation remain legal independent general matrix data.
        for index in (0,right,right+(columns-2)*rank,right+(columns-1)*rank,64*rank,right+32*rank):
            word=index//2;value=65535<<((index%2)*16)
            self.assertTrue(M.validate_model_file(tensor_fixture(rows=rows,columns=columns,rank=rank,
                pages=(word//1024,),binding=True,values={word:value}))['factorLearning'])

    def test_factorized_capacity_is_generated_from_bounded_independent_factors_in_same_store(self):
        empty=M.validate_model_file(tensor_fixture(rows=65536,columns=65536,rank=128,pages=()))
        self.assertEqual(empty['tensorGeneratedPositions'],4294967296)
        self.assertEqual(empty['tensorIndependentParameters'],16777216)
        self.assertEqual(empty['tensorLogicalBytes'],33554432)
        self.assertEqual(empty['tensorCoordinateBytes'],0)
        self.assertEqual(empty['allocatedTensorPages'],0)
        self.assertEqual(empty['tensorRepresentation'],'factorized')
        raw=tensor_fixture(rows=65536,columns=65536,rank=128,pages=(0,4096,8191),
                           values={0:0xffff8000,4194304:0x1234abcd,8388607:0x7fff8001})
        summary=M.validate_model_file(raw)
        self.assertEqual(summary['tensorRank'],128)
        self.assertEqual(summary['tensorCoordinateBytes'],12288)
        self.assertLess(len(raw),65536)
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            store=M.ModelStore(scratch.path/'models')
            for checkpoint in (tensor_fixture(pages=()),raw):
                result=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(checkpoint).decode()}))
                self.assertEqual(result['status'],'PASS',result)
            loaded=store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(base64.b64decode(loaded['file']),raw)
            self.assertEqual(len(store.request('model-list')['entries']),1)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_seventeen_trillion_generated_entries_keep_two_real_factor_pages_and_same_checkpoint(self):
        side=4194304
        raw=tensor_fixture(rows=side,columns=side,rank=2,pages=(4095,8191),
            values={4194302:0xfffb0003,4194303:0x000b0007,8388606:0x0011000d,8388607:0xffe90013})
        summary=M.validate_model_file(raw)
        self.assertEqual(summary['tensorGeneratedPositions'],17592186044416)
        self.assertEqual(summary['tensorAddressCapacity'],17592186044416)
        self.assertEqual(summary['tensorIndependentParameters'],16777216)
        self.assertEqual(summary['tensorLogicalBytes'],33554432)
        self.assertEqual(summary['tensorCoordinateBytes'],8192)
        self.assertEqual(summary['allocatedTensorPages'],2)
        self.assertEqual(summary['tensorFixedCloud'],7)
        self.assertLess(len(raw),65536)
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            store=M.ModelStore(scratch.path/'models')
            saved=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode()}))
            self.assertEqual(saved['status'],'PASS',saved)
            loaded=store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(base64.b64decode(loaded['file']),raw)
            self.assertEqual(loaded['tensorGeneratedPositions'],17592186044416)
            self.assertEqual(len(store.request('model-list')['entries']),1)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_factorized_metadata_and_padding_use_independent_factor_count(self):
        raw=tensor_fixture(rows=65536,columns=65536,rank=128,pages=())
        cases=[]
        for field,value in [('rows',4194305),('columns',0),('rank',0),('rank',513),('rank',True),('rank',1.5)]:
            cases.append(changed(raw,lambda m,p,field=field,value=value:m['model']['tensor'].__setitem__(field,value)))
        cases.append(changed(raw,lambda m,p:m['model']['tensor']['memory'].__setitem__('byteLength',33554428)))
        cases.append(changed(raw,lambda m,p:m['model']['tensor'].__setitem__('schema',TENSOR)))
        cases.append(tensor_fixture(rows=1048576,columns=1048576,rank=512,pages=()))
        cases.append(tensor_fixture(rows=3,columns=4,rank=1,pages=(0,),values={3:0xffff0000}))
        cases.append(tensor_fixture(rows=3,columns=4,rank=1,pages=(0,),values={4:1}))
        for i,case in enumerate(cases):
            with self.subTest(case=i),self.assertRaises(M.ModelStoreError):M.validate_model_file(case)
        # Nine generated positions are odd, but six factor values have no
        # high-half padding; native validation must use the factor count.
        result=M.validate_model_file(tensor_fixture(rows=3,columns=3,rank=1,pages=(0,),values={2:0xffff8000}))
        self.assertEqual(result['tensorIndependentParameters'],6)
        self.assertEqual(result['tensorGeneratedPositions'],9)

    def test_large_address_capacity_uses_only_allocated_pages_and_same_checkpoint(self):
        raw=tensor_fixture(values={0:0xffff8000,16384*1024:0x1234abcd,71999999:0x7fff8001})
        summary=M.validate_model_file(raw)
        self.assertEqual(summary['tensorAddressCapacity'],144000000)
        self.assertEqual(summary['tensorLogicalBytes'],288000000)
        self.assertEqual(summary['tensorFixedCloud'],7)
        self.assertEqual(summary['allocatedTensorPages'],3)
        self.assertEqual(summary['tensorCoordinateBytes'],12288)
        self.assertEqual(summary['tensorAllocatedLogicalBytes'],4096*2+2048)
        self.assertLess(len(raw),65536)
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            store=M.ModelStore(scratch.path/'models')
            saved=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode()}))
            self.assertEqual(saved['status'],'PASS',saved)
            loaded=M.ModelStore(scratch.path/'models').request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(base64.b64decode(loaded['file']),raw)
            self.assertEqual(len(store.request('model-list')['entries']),1)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        guest_summary=M.validate_model_file(tensor_fixture(guest=True))
        self.assertEqual(guest_summary['tensorAddressCapacity'],144000000)
        self.assertTrue(guest_summary['pagedMemory'])

    def test_tensor_scalar_vector_admission_agree_at_high_addresses_and_tail(self):
        fixtures=[(tensor_fixture(pages=(0,16384,65536,70312),values={67108864:0xffffffff,71999999:0x80007fff}),
                   [0,16384,65536,70312],288000000,144000000),
                  (tensor_fixture(rows=65536,columns=65535,rank=1,pages=(0,16,32,63),values={65535:0x8001}),
                   [0,16,32,63],262144,131071)]
        for raw,indices,byte_length,parameters in fixtures:
            manifest,payload=parsed(raw);arrays={}
            for section in manifest['sections']:
                if section['name'].startswith('scene.'):
                    arrays[section['name'][6:]]=struct.unpack_from('<'+str(section['count'])+'f',payload,section['offset'])
            section=manifest['sections'][-1];at=32+len(M._canonical(manifest))+section['offset']
            args=(manifest['model'],arrays,raw,indices,(at,section['count']))
            opts=dict(byte_length=byte_length,fixed_cloud=7,tensor_weights=parameters,packed_cells=True)
            M._guest_page_coordinates_scalar(*args,**opts)
            if M.np is not None:
                M._guest_page_coordinates_vector(*args,**opts)
            self.assertEqual(M.validate_model_file(raw)['allocatedTensorPages'],4)

    def test_tensor_descriptor_sections_padding_and_margin_reject_malformed_files(self):
        raw=tensor_fixture();manifest,payload=parsed(raw)
        cases=[]
        for name,value in [('schema','other'),('rows',12001),('rows',True),('columns',0),('bits',32),('scale',1)]:
            cases.append(changed(raw,lambda m,p,name=name,value=value:m['model']['tensor'].__setitem__(name,value)))
        for name,value in [('schema','gg.cloud-paged-geometry.memory.v1'),('byteLength',16*1024**2),
                           ('fixedCloud',9),('fixedCloud',True),('pageCount',70314),('pageCount',True)]:
            cases.append(changed(raw,lambda m,p,name=name,value=value:m['model']['tensor']['memory'].__setitem__(name,value)))
        cases.append(changed(raw,lambda m,p:m['model']['tensor'].__setitem__('cache',[])))
        cases.append(changed(raw,lambda m,p:m['sections'][-1].__setitem__('name','memory.pagePositions')))
        cases.append(changed(raw,lambda m,p:m['sections'][-1].__setitem__('encoding','f32le')))
        coordinate=manifest['sections'][-1]['offset'];indices=manifest['sections'][-2]['offset']
        # Packed cell centers are finite by construction. Unsafe fractional
        # positions cannot enter this encoding; primary scene observations
        # still reject their established finite/bounds/margin violations.
        primary=manifest['sections'][0]['offset']
        for value in (float('nan'),float('inf'),2):
            cases.append(changed(raw,lambda m,p,value=value:struct.pack_into('<f',p,primary,value)))
        cases.append(changed(raw,lambda m,p:struct.pack_into('<fff',p,primary,0,0,0)))
        for value in (-1,70313,16384.5):
            cases.append(changed(raw,lambda m,p,value=value:struct.pack_into('<f',p,indices,value)))
        cases.append(tensor_fixture(rows=3,columns=3,pages=(0,),values={4:0xffff0000}))
        cases.append(tensor_fixture(rows=3,columns=3,pages=(0,),values={5:1}))
        for i,case in enumerate(cases):
            with self.subTest(case=i),self.assertRaises(M.ModelStoreError):M.validate_model_file(case)
        self.assertEqual(M.validate_model_file(tensor_fixture(rows=3,columns=3,pages=(0,),values={4:32767}))['tensorAddressCapacity'],9)

    def test_checkpoint_budget_and_legacy_memory_limits_remain_explicit(self):
        manifest,payload=parsed(tensor_fixture(pages=()))
        manifest['model']['tensor']['memory']['pageCount']=70313
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_FILE_TOO_LARGE'):
            M.validate_model_file(assemble(manifest,payload))
        self.assertEqual(M.MAX_MODEL_FILE_BYTES,64*1024**2)
        self.assertEqual(M.STORE_LIMIT,256*1024**2)
        bad_guest=changed(guest_fixture(pages=()),lambda m,p:m['model']['machine'].__setitem__('ramBytes',32*1024**2))
        with self.assertRaises(M.ModelStoreError):M.validate_model_file(bad_guest)
        self.assertNotIn('tensorAddressCapacity',M.validate_model_file(volume_fixture(points=32)))


@unittest.skipUnless(NODE,'Installed Node required')
class TensorJsCodecTests(unittest.TestCase):
    def run_js(self,body,files):
        code=r'''
import assert from 'node:assert/strict';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as K from './qml/components/engine/RelationCloudModelCodec.js';
import * as T from './qml/components/engine/RelationCloudTensorGeometry.js';
import * as P from './qml/components/engine/RelationCloudPagedGeometry.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
let text='';for await(const part of process.stdin)text+=part;
const files=JSON.parse(text),plain=value=>JSON.stringify(value,(_,v)=>ArrayBuffer.isView(v)?Array.from(v):v);
'''+body
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            process=subprocess.run([NODE,'--max-old-space-size=128','--input-type=module','-e',code],
                input=json.dumps([base64.b64encode(raw).decode() for raw in files]),cwd=PROJECT,
                text=True,encoding='utf-8',capture_output=True,timeout=40)
            scratch.check_budget()
        self.assertEqual(process.returncode,0,process.stderr[-6000:])
        return json.loads(process.stdout) if process.stdout else None

    def test_literal_sparse_and_legacy_files_reencode_exact_and_preserve_owned_caller_state(self):
        rows=self.run_js(r'''
const result=[];
for(const wire of files){
 const decoded=await K.unpackModel(wire),packed=await K.packModel(decoded.model,{label:decoded.label});
 assert.equal(packed.base64,wire);
 if(decoded.model.tensor){
  assert.equal(decoded.model.tensor.memory.fixedCloud,7);
  const pose=G.observeGeometry(decoded.model.scene.geometry,decoded.model.scene.time).pose;
  if(decoded.model.tensor.rows===12000){
   assert.deepEqual([...T.readTile(decoded.model.tensor,pose,{row:11999,column:11998,rows:1,columns:2})],[-32767,32767]);
  }
  const before=plain(decoded.model),promise=K.packModel(decoded.model,{label:decoded.label});
  decoded.model.tensor.rows=1;decoded.model.tensor.memory.fixedCloud=0;
  decoded.model.tensor.memory.pages[0].cells.fill(0);
  const captured=await K.unpackModel((await promise).bytes);assert.equal(plain(captured.model),before);
 }
 result.push({bytes:packed.byteLength,tensor:!!decoded.model.tensor});
}
process.stdout.write(JSON.stringify(result));
''',[tensor_fixture(values={71999999:0x7fff8001}),tensor_fixture(rows=3,columns=3,pages=(0,),values={4:32767}),
     volume_fixture(points=32),guest_fixture(pages=()),tensor_fixture(guest=True,values={71999999:0x7fff8001})])
        self.assertEqual(len(rows),5)
        self.assertTrue(all(row['bytes']<65536 for row in rows))

    def test_bound_learning_literal_wire_and_binding_metadata_reencode_exact_in_js(self):
        raw=tensor_fixture(rows=65536,columns=65536,rank=128,pages=(0,4096,8191),binding=True,
                           values={0:0xffff8000,4194304:0x1234abcd,8388607:0x7fff8001})
        invalid=[changed(raw,lambda m,p:m['model'].__setitem__('tensorBinding','other')),
                 tensor_fixture(rows=12000,columns=12000,binding=True,pages=()),
                 tensor_fixture(rows=65536,columns=65536,rank=127,binding=True,pages=()),
                 tensor_fixture(rows=65536,columns=65536,rank=128,binding=True,pages=(),primary_cells={0:1}),
                 tensor_fixture(rows=65536,columns=65536,rank=128,binding=True,pages=(0,),values={2:1})]
        self.run_js(r'''
const decoded=await K.unpackModel(files[0]),model=decoded.model;
assert.equal(model.tensorBinding,'gg.cloud-geometric-tensor.mlp-binding.v1');
assert.equal(C.describe(model).factorLearning,true);
const packed=await K.packModel(model,{label:decoded.label});assert.equal(packed.base64,files[0]);
const before=plain(model),pending=K.packModel(model,{label:decoded.label});
model.tensorBinding='other';model.tensor.memory.pages[0].cells.fill(0);
const owned=await K.unpackModel((await pending).bytes);assert.equal(plain(owned.model),before);
for(const wire of files.slice(1))await assert.rejects(K.unpackModel(wire));
''',[raw,*invalid])

    def test_actual_bound_learning_checkpoint_resumes_exact_next_sgd_and_native_admission(self):
        results=self.run_js(r'''
const seed=(await K.unpackModel(files[0])).model,
 original=C.createModel(seed.scene,seed.vocab,{hidden:4,seed:42}),bound=C.enableFactorLearning(original),
 packed=await K.packModel(bound,{label:'Bound actual SGD'}),restored=(await K.unpackModel(packed.bytes)).model;
assert.deepEqual(restored,bound);assert.equal(restored.tensorBinding,'gg.cloud-geometric-tensor.mlp-binding.v1');
const split=targets=>({count:targets.length,context:4,
 contexts:Uint16Array.from(targets.flatMap(t=>[0,0,t,t])),targets:Uint16Array.from(targets)}),
 data={vocab:seed.vocab,context:4,train:split([1,2]),validation:split([1]),test:split([2])},
 options={steps:2,learningRate:.1,budgetMs:15000,validationExecution:'sequential'},
 a=await C.trainAsync(bound,data,options),b=await C.trainAsync(restored,data,options);
assert.equal(a.status,'PASS');assert.deepEqual(a.model,b.model);assert.deepEqual(a.history,b.history);
assert.notEqual(plain(a.model.tensor),plain(bound.tensor));
const final=await K.packModel(a.model,{label:'Bound next SGD'});
process.stdout.write(JSON.stringify([packed.base64,final.base64]));
''',[volume_fixture(points=32)])
        before,after=[M.validate_model_file(base64.b64decode(wire)) for wire in results]
        self.assertTrue(before['factorLearning']);self.assertTrue(after['factorLearning'])
        self.assertEqual(after['steps'],before['steps']+2)
        self.assertGreater(after['tensorCoordinateBytes'],0)
        self.assertEqual(after['tensorRepresentation'],'factorized')

    def test_js_rejects_malformed_tensor_and_preflights_full_physical_shape_before_iteration(self):
        invalid=[changed(tensor_fixture(),lambda m,p:m['model']['tensor']['memory'].__setitem__('fixedCloud',9)),
                 tensor_fixture(rows=3,columns=3,pages=(0,),values={4:0xffff0000}),
                 tensor_fixture(rows=3,columns=3,pages=(0,),values={5:1})]
        self.run_js(r'''
for(let i=1;i<files.length;i++)await assert.rejects(K.unpackModel(files[i]));
const decoded=await K.unpackModel(files[0]),model=decoded.model;
const pages=new Array(70313);
Object.defineProperty(pages,0,{get(){throw Error('MUST_NOT_CLONE_TENSOR_PAGES');}});
model.tensor.memory.pages=pages;
await assert.rejects(K.packModel(model),/MODEL_FILE_TOO_LARGE/);
''',[tensor_fixture(pages=()),*invalid])

    def test_factorized_high_factor_addresses_and_generated_shape_reencode_exact_in_js(self):
        empty=tensor_fixture(rows=65536,columns=65536,rank=128,pages=())
        invalid=[changed(empty,lambda m,p:m['model']['tensor'].__setitem__('rank',513)),
                 changed(empty,lambda m,p:m['model']['tensor']['memory'].__setitem__('byteLength',33554428)),
                 tensor_fixture(rows=3,columns=4,rank=1,pages=(0,),values={3:0xffff0000})]
        results=self.run_js(r'''
const results=[];
for(let i=0;i<3;i++){
 const decoded=await K.unpackModel(files[i]),model=decoded.model;
 assert.equal(model.tensor.schema,'gg.cloud-geometric-tensor.factorized.v1');
 const packed=await K.packModel(model,{label:decoded.label});assert.equal(packed.base64,files[i]);
 if(model.tensor.memory.pages.length&&model.tensor.rows===65536){
  const pose=G.observeGeometry(model.scene.geometry,model.scene.time).pose,handle=P.prepareMemory(model.tensor.memory,pose);
  try{
   assert.equal(P.read32(handle,33554428),0x7fff8001);
   assert.equal(P.read16(handle,33554428),0x8001);
   assert.equal(P.read16(handle,33554430),0x7fff);
  }finally{P.releaseMemory(handle);}
 }
 results.push({rows:model.tensor.rows,rank:model.tensor.rank,bytes:packed.byteLength,pages:model.tensor.memory.pages.length});
}
for(const wire of files.slice(3))await assert.rejects(K.unpackModel(wire));
process.stdout.write(JSON.stringify(results));
''',[tensor_fixture(rows=65536,columns=65536,rank=128,pages=()),
     tensor_fixture(rows=65536,columns=65536,rank=128,pages=(0,4096,8191),values={8388607:0x7fff8001}),
     tensor_fixture(rows=3,columns=3,rank=1,pages=(0,),values={2:0xffff8000}),*invalid])
        self.assertEqual([row['pages'] for row in results],[0,3,1])
        self.assertTrue(all(row['bytes']<65536 for row in results))

    def test_seventeen_trillion_shape_observes_nonzero_far_factors_and_roundtrips_in_js_and_native(self):
        raw=tensor_fixture(rows=4194304,columns=4194304,rank=2,pages=(4095,8191),
            values={4194302:0xfffb0003,4194303:0x000b0007,8388606:0x0011000d,8388607:0xffe90013})
        invalid=[tensor_fixture(rows=4194305,columns=1,rank=1,pages=()),
                 tensor_fixture(rows=4194304,columns=4194304,rank=33,pages=())]
        result=self.run_js(r'''
const F=await import('./qml/components/engine/RelationCloudFactorizedGeometry.js'),
 decoded=await K.unpackModel(files[0]),model=decoded.model,side=4194304,
 pose=G.observeGeometry(model.scene.geometry,model.scene.time).pose,stats=F.stats(model.tensor);
assert.equal(model.tensor.rows,side);assert.equal(model.tensor.columns,side);assert.equal(model.tensor.memory.fixedCloud,7);
assert.deepEqual(F.readTile(model.tensor,pose,{row:side-2,column:side-2,rows:2,columns:2}),Float64Array.of(-46,172,278,-120));
assert.deepEqual(F.readFactorTile(model.tensor,pose,'left',{row:side-2,column:0,rows:2,columns:2}),Int16Array.of(3,-5,7,11));
assert.deepEqual(F.readFactorTile(model.tensor,pose,'right',{row:side-2,column:0,rows:2,columns:2}),Int16Array.of(13,17,19,-23));
assert.equal(stats.logicalWeights,17592186044416);assert.equal(stats.independentFactorWeights,16777216);
assert.equal(stats.coordinateBytes,8192);assert.equal(stats.allocatedPages,2);
const packed=await K.packModel(model,{label:decoded.label});assert.equal(packed.base64,files[0]);
for(const wire of files.slice(1))await assert.rejects(K.unpackModel(wire));
process.stdout.write(JSON.stringify({wire:packed.base64,logical:stats.logicalWeights,independent:stats.independentFactorWeights,
 coordinateBytes:stats.coordinateBytes,fileBytes:packed.byteLength}));
''',[raw,*invalid])
        native=M.validate_model_file(base64.b64decode(result['wire']))
        self.assertEqual(native['tensorGeneratedPositions'],result['logical'])
        self.assertEqual(native['tensorIndependentParameters'],result['independent'])
        self.assertEqual(native['tensorCoordinateBytes'],result['coordinateBytes'])
        self.assertLess(result['fileBytes'],65536)


if __name__=='__main__':unittest.main()
