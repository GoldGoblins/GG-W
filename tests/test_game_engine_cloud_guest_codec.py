"""Paged guest checkpoints: independent native fixtures and real JS codec."""
from __future__ import annotations

import base64
import copy
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backend import game_engine_model_store as M
from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_model_store import assemble, geometric_fixture, machine_fixture, parsed, volume_fixture

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
GUEST='gg.cloud-geometric-computer.model.v4'
PROCESSOR='gg.cloud-geometric-cpu.rv32im-paged.v1'
MEMORY='gg.cloud-paged-geometry.memory.v1'


def page_position(value,word):
    """Independent integer address mixer and literal binary cell centers."""
    result=[]
    for axis,(width,shift) in enumerate(zip((2048,2048,1024),(0,11,22))):
        salt=(word+((axis+1)*0x9e3779b1&0xffffffff))&0xffffffff
        salt^=salt>>16;salt=salt*0x7feb352d&0xffffffff
        salt^=salt>>15;salt=salt*0x846ca68b&0xffffffff;salt^=salt>>16
        q=(((value>>shift)&(width-1))+(salt&(width-1)))&(width-1)
        result.append((q+.5)/width-.5)
    return result


def guest_fixture(*,ram_bytes=8192,pages=(0,1),values=None,devices=None,asset_bytes=0,asset_hash='',cells=None):
    # A v3 256-byte literal RAM layout has exactly200 appended words: the
    # same72 CPU words plus128 literal guest-device words used by v4.
    h=4;v=4;neural=h*(v+10)+3*v+17
    cells={**(cells or {}),**{neural+72+index:value for index,value in (devices or {}).items()}}
    manifest,payload=parsed(machine_fixture(ram_bytes=256,points=32,cells=cells))
    manifest['label']='Paged guest fixture';model=manifest['model'];model['schema']=GUEST
    model['machine']={'schema':PROCESSOR,'ramBytes':ram_bytes,'clockHz':1000000,
                      'assetBytes':asset_bytes,'assetHash':asset_hash}
    model['memory']={'schema':MEMORY,'byteLength':ram_bytes,'pageCount':len(pages)}
    coordinates=[]
    for page in pages:
        for offset in range(1024):
            word=page*1024+offset
            coordinates.extend(page_position((values or {}).get(word,0),word))
    for name,array in [('memory.pageIndices',pages),('memory.pagePositions',coordinates)]:
        wire=struct.pack('<'+str(len(array))+'f',*array)
        manifest['sections'].append(dict(name=name,encoding='f32le',count=len(array),offset=len(payload),bytes=len(wire)))
        payload.extend(wire)
    return assemble(manifest,payload)


def mutate_fixture(raw,callback):
    manifest,payload=parsed(raw);callback(manifest,payload);return assemble(manifest,payload)


def files_fixture(*,pages=(3584,4095),values=None,machine=False):
    """Independent closed learner with only the fixed filesystem tail pages."""
    manifest,payload=parsed(machine_fixture() if machine else volume_fixture(points=32))
    manifest['model']['files']={'schema':MEMORY,'byteLength':16*1024*1024,'pageCount':len(pages)}
    values={3584*1024:0x31534647,3584*1024+1:1,**(values or {})}
    coordinates=[]
    for page in pages:
        for offset in range(1024):
            word=page*1024+offset
            coordinates.extend(page_position(values.get(word,0),word))
    for name,array in [('files.pageIndices',pages),('files.pagePositions',coordinates)]:
        wire=struct.pack('<'+str(len(array))+'f',*array)
        manifest['sections'].append(dict(name=name,encoding='f32le',count=len(array),offset=len(payload),bytes=len(wire)))
        payload.extend(wire)
    return assemble(manifest,payload)


class GuestNativeAdmissionTests(unittest.TestCase):
    def test_closed_files_tail_is_bounded_and_survives_exact_native_storage_roundtrip(self):
        for machine in (False,True):
            raw=files_fixture(machine=machine,values={3584*1024+2:0x12345678,4096*1024-1:0xffffffff})
            summary=M.validate_model_file(raw)
            self.assertTrue(summary['savedFiles']);self.assertEqual(summary['allocatedFilePages'],2)
            self.assertEqual(summary['coordinateFileBytes'],24576)
            self.assertNotIn('pagedMemory',summary)
            with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
                store=M.ModelStore(scratch.path/'models')
                result=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode()}))
                self.assertEqual(result['status'],'PASS',result)
                loaded=store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
                self.assertEqual(base64.b64decode(loaded['file']),raw)
                self.assertEqual(len(store.request('model-list')['entries']),1)
                scratch.check_budget()
            self.assertFalse(scratch.path.exists())
        large=files_fixture(pages=tuple(range(3584,3670)))
        self.assertGreater(len(large),M.MAX_LEGACY_MODEL_FILE_BYTES)
        self.assertEqual(M.validate_model_file(large)['allocatedFilePages'],86)
        self.assertEqual(M.MAX_FILES_MODEL_FILE_BYTES,8*1024*1024)
        self.assertEqual(M.validate_model_file(files_fixture(pages=()))['allocatedFilePages'],0)

    def test_closed_files_descriptor_tail_indices_and_coordinates_reject_corruption(self):
        raw=files_fixture();manifest,payload=parsed(raw)
        indices=manifest['sections'][-2]['offset'];coordinates=manifest['sections'][-1]['offset']
        cases=[]
        for index,value in [(0,3583),(0,-1),(0,3584.5),(1,3584),(1,4096),(0,float('nan'))]:
            cases.append(mutate_fixture(raw,lambda m,p,index=index,value=value:struct.pack_into('<f',p,indices+index*4,value)))
        for value in (float('nan'),float('inf'),-.5,.5,.25):
            cases.append(mutate_fixture(raw,lambda m,p,value=value:struct.pack_into('<f',p,coordinates,value)))
        for field,value in [('schema','other'),('byteLength',1024*1024),('byteLength',True),('pageCount',513),('pageCount',True)]:
            cases.append(mutate_fixture(raw,lambda m,p,field=field,value=value:m['model']['files'].__setitem__(field,value)))
        cases.append(mutate_fixture(raw,lambda m,p:m['model']['files'].__setitem__('directory',[])))
        cases.append(mutate_fixture(raw,lambda m,p:m['sections'][-1].__setitem__('count',6143)))
        cases.append(mutate_fixture(raw,lambda m,p:m['model'].__setitem__('schema','gg.cloud-geometric-computer.model.v1')))
        cases.extend([files_fixture(pages=(3585,)),files_fixture(values={3584*1024:0}),
                      files_fixture(values={3584*1024+1:2})])
        def duplicate_authority(m,p):m['model']['files']={'schema':MEMORY,'byteLength':16*1024*1024,'pageCount':0}
        cases.append(mutate_fixture(guest_fixture(),duplicate_authority))
        for case in cases:
            with self.assertRaises(M.ModelStoreError):M.validate_model_file(case)

    def test_closed_files_reuses_scalar_vector_admission_and_explicit_tail_padding_limit(self):
        raw=files_fixture(pages=(3584,3585,3586,4095))
        parts=GuestNativeVectorAdmissionTests.parts(raw)
        for function in (M._guest_page_coordinates_scalar,M._guest_page_coordinates_vector,M._guest_page_coordinates):
            function(*parts,byte_length=16*1024*1024)
            function(*parts,byte_length=0xe00008)
        bad=files_fixture(pages=(3584,3585,3586,4095),values={3584*1024+2:1})
        for function in (M._guest_page_coordinates_scalar,M._guest_page_coordinates_vector,M._guest_page_coordinates):
            with self.assertRaisesRegex(M.ModelStoreError,'MODEL_PAGED_PADDING_INVALID'):
                function(*GuestNativeVectorAdmissionTests.parts(bad),byte_length=0xe00008)

    def test_literal_page_vectors_sparse_end_address_and_empty_memory(self):
        self.assertEqual(page_position(0x12345678,0),[.191650390625,.058349609375,.21728515625])
        self.assertEqual(page_position(0xffffffff,1024),[.392333984375,.457763671875,.32177734375])
        self.assertEqual(page_position(0x80000000,4194303),[-.117919921875,.368408203125,.30224609375])
        for raw,pages in [(guest_fixture(),2),(guest_fixture(pages=()),0),
                          (guest_fixture(ram_bytes=16*1024*1024,pages=(0,4095),values={0:0x12345678,4194303:0x80000000}),2)]:
            value=M.validate_model_file(raw)
            self.assertTrue(value['pagedMemory']);self.assertEqual(value['allocatedPages'],pages)
            self.assertEqual(value['coordinatePageBytes'],pages*12288)
            self.assertEqual(value['processor']['isa'],'rv32im');self.assertEqual(value['cells'],285)

    def test_page_order_bounds_shape_and_independently_observed_margins_reject(self):
        raw=guest_fixture();manifest,payload=parsed(raw)
        indices=next(s for s in manifest['sections'] if s['name']=='memory.pageIndices')['offset']
        coordinates=next(s for s in manifest['sections'] if s['name']=='memory.pagePositions')['offset']
        cases=[]
        for index,value in [(0,-1),(0,.5),(1,0),(1,2),(0,float('nan'))]:
            def change(m,p,index=index,value=value):struct.pack_into('<f',p,indices+index*4,value)
            cases.append(mutate_fixture(raw,change))
        x=struct.unpack_from('<f',payload,coordinates)[0]
        boundary=int((x+.5)*2048)/2048-.5
        for value in [float('nan'),float('inf'),-.5,.5,boundary]:
            def change(m,p,value=value):struct.pack_into('<f',p,coordinates,value)
            cases.append(mutate_fixture(raw,change))
        def extra(m,p):m['model']['memory']['unexpected']=0
        cases.append(mutate_fixture(raw,extra))
        def malformed(m,p):m['sections'][-1]['count']-=1
        cases.append(mutate_fixture(raw,malformed))
        for case in cases:
            with self.assertRaises(M.ModelStoreError):M.validate_model_file(case)

    def test_machine_memory_assets_and_device_fields_remain_strict(self):
        raw=guest_fixture()
        for field,value in [('ramBytes',0),('ramBytes',4097),('ramBytes',16*1024*1024+4096),
                            ('clockHz',999),('clockHz',1e9+1),('assetBytes',-1),('assetBytes',True),
                            ('assetBytes',32*1024*1024+1),('assetHash','a'*64)]:
            with self.subTest(field=field,value=value):
                bad=mutate_fixture(raw,lambda m,p:m['model']['machine'].__setitem__(field,value))
                with self.assertRaises(M.ModelStoreError):M.validate_model_file(bad)
        M.validate_model_file(guest_fixture(asset_bytes=42,asset_hash='a'*64))
        for size,digest in [(1,''),(1,'A'*64),(1,'0'*63),(0,'0'*64)]:
            with self.assertRaises(M.ModelStoreError):M.validate_model_file(guest_fixture(asset_bytes=size,asset_hash=digest))
        for devices in [{2:32},{3:33},{68:1},{68:1,72:4,73:2,74:15},{68:1,70:8190,72:4,73:2,74:16},
                        {68:1,72:4,73:2,74:16,76:2},
                        {68:1,72:4,73:2,74:3,76:1},{68:1,72:4,73:2,74:4,76:1,80:8192-767}]:
            with self.assertRaises(M.ModelStoreError):M.validate_model_file(guest_fixture(devices=devices))
        valid=M.validate_model_file(guest_fixture(devices={2:31,3:32,68:1,70:4096,72:4,73:2,74:16}))
        self.assertEqual(valid['processor']['frames'],1)
        indexed=M.validate_model_file(guest_fixture(devices={68:1,70:4096,72:4,73:2,74:4,76:1,80:8192-768}))
        self.assertEqual(indexed['processor']['frames'],1)

    def test_guest_workload_replaces_the_same_full_checkpoint_slot_without_archiving_each_learning_state(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            root=scratch.path/'models';store=M.ModelStore(root)
            self.assertEqual(store.request('model-list')['entries'],[]);self.assertFalse(root.exists())
            def save(raw,action='model-geometric-checkpoint'):
                return store.request(action,json.dumps({'file':base64.b64encode(raw).decode()}))
            immutable={}
            for index in range(2):
                raw=volume_fixture(points=32,cells={79:100+index},label='Explicit archive '+str(index))
                result=save(raw,'model-save');self.assertEqual(result['status'],'PASS',result)
                immutable[result['id']+'.ggmodel']=raw
            previous=volume_fixture(points=32)
            self.assertEqual(save(previous)['status'],'PASS')
            # A small entry cap exercises the exact same full-store branch as
            #32 real entries without creating needless test files.
            with patch.object(M,'MAX_ENTRIES',3):
                for step in (1,2,3):
                    cells={0:1000+step,79:step}
                    learned=volume_fixture(points=32,cells=cells)
                    self.assertEqual(save(learned)['status'],'PASS')
                    guest=guest_fixture(cells=cells)
                    before={path.name:path.read_bytes() for path in root.glob('*.ggmodel')}
                    total=sum(map(len,before.values()))
                    with patch.object(M,'STORE_LIMIT',total-len(learned)+len(guest)-1):
                        failed=save(guest);self.assertEqual(failed['status'],'FULL',failed)
                    self.assertEqual({path.name:path.read_bytes() for path in root.glob('*.ggmodel')},before)
                    installed=save(guest);self.assertEqual(installed['status'],'PASS',installed)
                    self.assertNotIn('preservedPreviousModel',installed)
                    self.assertEqual(installed['steps'],step)
                    self.assertEqual(base64.b64decode(store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)['file']),guest)
                    self.assertEqual(save(learned)['status'],'PASS','explicit close retains the learned checkpoint')
                    self.assertEqual(base64.b64decode(store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)['file']),learned)
                    listed=store.request('model-list');self.assertEqual(listed['status'],'PASS',listed)
                    self.assertEqual(len(listed['entries']),3)
                    self.assertEqual({path.name:path.read_bytes() for path in root.glob('*.ggmodel')
                                      if path.name!=M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel'},immutable)
                # Installing a guest explicitly replaces an ordinary v3 CPU
                # workload too, retaining the learner in the same slot.
                machine=machine_fixture(ram_bytes=256,points=32,cells={0:2000,79:7,87:1234})
                cpu_root=scratch.path/'cpu-models';cpu_store=M.ModelStore(cpu_root)
                def cpu_save(raw,action='model-geometric-checkpoint'):
                    return cpu_store.request(action,json.dumps({'file':base64.b64encode(raw).decode()}))
                self.assertEqual(cpu_save(machine)['status'],'PASS')
                for raw in immutable.values():
                    self.assertEqual(cpu_save(raw,'model-save')['status'],'PASS')
                guest=guest_fixture(cells={0:2000,79:7});installed=cpu_save(guest)
                self.assertEqual(installed['status'],'PASS',installed);self.assertEqual(installed['steps'],7)
                self.assertNotIn('preservedPreviousModel',installed)
                self.assertEqual(len(list(cpu_root.glob('*.ggmodel'))),3)
                self.assertEqual(base64.b64decode(cpu_store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)['file']),guest)
                self.assertEqual({path.name:path.read_bytes() for path in cpu_root.glob('*.ggmodel')
                                  if path.name!=M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel'},immutable)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_true_legacy_phase_to_guest_migration_still_preserves_the_previous_representation(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            root=scratch.path/'models';store=M.ModelStore(root)
            previous=geometric_fixture();guest=guest_fixture()
            def save(raw):
                return store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode()}))
            self.assertEqual(save(previous)['status'],'PASS')
            old_id=M.validate_model_file(previous)['id']
            with patch.object(M,'MAX_ENTRIES',1):
                failed=save(guest);self.assertEqual(failed['status'],'FULL',failed)
            self.assertEqual((root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),previous)
            self.assertFalse((root/(old_id+'.ggmodel')).exists())
            saved=save(guest);self.assertEqual(saved['status'],'PASS',saved)
            self.assertTrue(saved['preservedPreviousModel'])
            self.assertEqual((root/(old_id+'.ggmodel')).read_bytes(),previous)
            self.assertEqual(base64.b64decode(store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)['file']),guest)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_v4_can_exceed_one_mib_without_loosening_legacy_or_metadata_caps(self):
        raw=guest_fixture(ram_bytes=128*4096,pages=tuple(range(86)))
        self.assertGreater(len(raw),M.MAX_LEGACY_MODEL_FILE_BYTES)
        self.assertLess(len(raw),M.MAX_GUEST_MODEL_FILE_BYTES)
        self.assertEqual(M.validate_model_file(raw)['allocatedPages'],86)
        # A legacy schema cannot reinterpret the page sections or claim the
        # v4 transport limit, even with a recomputed valid integrity digest.
        def downgrade(m,p):m['model']['schema']='gg.cloud-geometric-computer.model.v3'
        with self.assertRaises(M.ModelStoreError):M.validate_model_file(mutate_fixture(raw,downgrade))
        legacy,payload=parsed(volume_fixture(points=32));payload.extend(bytes(M.MAX_LEGACY_MODEL_FILE_BYTES))
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_FILE_SIZE_INVALID'):
            M.validate_model_file(assemble(legacy,payload))
        self.assertEqual(M.MAX_LEGACY_MODEL_FILE_BYTES,1024*1024)
        self.assertEqual(M.MAX_GUEST_MODEL_FILE_BYTES,64*1024*1024)
        self.assertEqual(M.STORE_LIMIT,256*1024*1024)


@unittest.skipUnless(NODE,'Installed Node required')
class GuestCodecTests(unittest.TestCase):
    def run_js(self,source):
        harness=r"""
import assert from 'node:assert/strict';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as Codec from './qml/components/engine/RelationCloudModelCodec.js';
import * as P from './qml/components/engine/RelationCloudPagedGeometry.js';
import * as Geo from './qml/components/engine/RelationCloudGeometry.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
const same=(a,b)=>assert.deepEqual(new Uint8Array(a.buffer,a.byteOffset,a.byteLength),new Uint8Array(b.buffer,b.byteOffset,b.byteLength));
function installation(){return S.captureScene(Geo.createGeometry(cloud({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2);}
function guest(){const base=C.createModel(installation(),['a','b','c','d'],{hidden:4,seed:42});return C.attachGuest(base,Uint8Array.of(0x13,0x05,0x70,0,0x73,0,0x10,0),{ramBytes:8192,entry:4096});}
"""
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--input-type=module'],input=harness+source,cwd=PROJECT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=40)
            scratch.check_budget();self.assertEqual(result.returncode,0,result.stderr[-7000:])
            value=json.loads(result.stdout) if result.stdout.strip() else None
        self.assertFalse(scratch.path.exists());return value

    def test_closed_files_exact_wire_ownership_and_native_resume_after_guest_detach(self):
        raw=files_fixture(values={3584*1024+2:0x12345678,4096*1024-1:0x80000000})
        wire=base64.b64encode(raw).decode()
        result=self.run_js(r"""
const wire=__WIRE__,loaded=await Codec.unpackModel(wire),closed=loaded.model;
assert.equal(closed.schema,C.MODEL_SCHEMA);assert.ok(closed.files);assert.equal(closed.memory,undefined);
assert.equal((await Codec.packModel(closed,{label:loaded.label})).base64,wire);
const pending=Codec.packModel(closed,{label:loaded.label});
closed.files.pages[0].positions.fill(0);closed.files.pages[1].index=3585;
assert.equal((await pending).base64,wire,'pack owns files before validation yields');
const restored=(await Codec.unpackModel(wire)).model;
const program=Uint8Array.of(0x13,0x05,0x70,0,0x73,0,0x10,0);
const attached=C.attachGuest(restored,program,{entry:4096});
assert.equal(attached.files,undefined,'v4 RAM is the single file authority');
assert.equal(new DataView(C.readGuestMemory(attached,0xe00008,4).buffer).getUint32(0,true),0x12345678);
assert.equal(new DataView(C.readGuestMemory(attached,0xfffffc,4).buffer).getUint32(0,true),0x80000000);
const executed=await C.runProcessorAsync(attached,{instructions:1,budgetMs:15000});
assert.equal(C.inspectProcessor(executed.model).registers[10],7);
const detached=await C.detachGuestAsync(executed.model);
assert.equal(detached.schema,C.MODEL_SCHEMA);assert.equal(detached.memory,undefined);assert.equal(detached.machine,undefined);
assert.deepEqual(detached.files.pages.map(page=>page.index),[3584,4095]);
const packed=await Codec.packModel(detached,{label:'Closed files'}),reopened=(await Codec.unpackModel(packed.bytes)).model;
const again=C.attachGuest(reopened,program,{entry:4096});
assert.equal(new DataView(C.readGuestMemory(again,0xe00008,4).buffer).getUint32(0,true),0x12345678);
assert.equal(new DataView(C.readGuestMemory(again,0xfffffc,4).buffer).getUint32(0,true),0x80000000);
const next=await C.runProcessorAsync(again,{instructions:1,budgetMs:15000});
assert.equal(C.inspectProcessor(next.model).registers[10],7);
console.log(JSON.stringify({file:packed.base64}));
""".replace('__WIRE__',json.dumps(wire)))
        native=M.validate_model_file(base64.b64decode(result['file']))
        self.assertTrue(native['savedFiles']);self.assertEqual(native['allocatedFilePages'],2)

    def test_closed_files_malformed_pages_duplicate_authority_and_aliases_fail_js(self):
        raw=files_fixture();manifest,_=parsed(raw)
        indices=manifest['sections'][-2]['offset'];coordinates=manifest['sections'][-1]['offset']
        bad=[]
        for offset,value in [(indices,3583),(indices+4,3584),(indices,3584.5),(coordinates,.25),(coordinates,.5),(coordinates,float('nan'))]:
            bad.append(base64.b64encode(mutate_fixture(raw,lambda m,p,offset=offset,value=value:struct.pack_into('<f',p,offset,value))).decode())
        bad.extend(base64.b64encode(value).decode() for value in [files_fixture(pages=(3585,)),
            files_fixture(values={3584*1024:0}),files_fixture(values={3584*1024+1:2})])
        self.run_js(r"""
for(const wire of __BAD__)await assert.rejects(Codec.unpackModel(wire),/MODEL_|PAGED_|GEOMETRIC_/);
const closed=(await Codec.unpackModel(__WIRE__)).model;
closed.files.pages[1].positions=closed.files.pages[0].positions;
await assert.rejects(Codec.packModel(closed),/ALIAS/);
const live=guest();live.files={schema:P.MEMORY_SCHEMA,byteLength:16777216,pages:[]};
await assert.rejects(Codec.packModel(live),/MODEL_FILES_KIND_INVALID/);
""".replace('__BAD__',json.dumps(bad)).replace('__WIRE__',json.dumps(base64.b64encode(raw).decode())))

    def test_large_closed_files_codec_preserves_exact_wire_and_keeps_legacy_size_cap(self):
        raw=files_fixture(pages=tuple(range(3584,3670)))
        self.assertGreater(len(raw),M.MAX_LEGACY_MODEL_FILE_BYTES)
        self.run_js(r"""
const wire=__WIRE__,loaded=await Codec.unpackModel(wire);
assert.ok(loaded.byteLength>Codec.MAX_LEGACY_MODEL_FILE_BYTES);
assert.ok(loaded.byteLength<Codec.MAX_FILES_MODEL_FILE_BYTES);
assert.equal(loaded.model.files.pages.length,86);
assert.equal((await Codec.packModel(loaded.model,{label:loaded.label})).base64,wire);
assert.equal(Codec.MAX_LEGACY_MODEL_FILE_BYTES,1048576);
""".replace('__WIRE__',json.dumps(base64.b64encode(raw).decode())))

    def test_large_guest_codec_yields_and_preserves_owned_snapshot_and_exact_wire(self):
        raw=guest_fixture(ram_bytes=16*1024*1024,pages=tuple(range(86)),
                          values={0:0x12345678,86*1024-1:0x80000000})
        result=self.run_js(r"""
const wire=FIXTURE,bytes=Codec.base64ToBytes(wire);let ticks=0;
const timer=setInterval(()=>ticks++,5);
try{
 const reading=Codec.unpackModel(bytes);bytes.fill(0);
 const loaded=await reading;assert.equal(loaded.base64,wire);
 assert.equal(loaded.model.memory.pages.length,86);
 const packing=Codec.packModel(loaded.model,{label:loaded.label});
 loaded.model.memory.pages.at(-1).positions.fill(0);loaded.model.machine.clockHz=1234;
 const packed=await packing;assert.equal(packed.base64,wire,'async packing owns coordinates and machine before its first await');
 const repeated=await Codec.unpackModel(packed.base64);
 assert.equal(repeated.model.machine.clockHz,1000000);assert.equal(repeated.base64,wire);
 assert.ok(ticks>5,'timers must continue during full page admission and large codec work');
 console.log(JSON.stringify({ticks,bytes:packed.byteLength}));
}finally{clearInterval(timer);}
""".replace('FIXTURE',json.dumps(base64.b64encode(raw).decode())))
        self.assertGreater(result['bytes'],1024*1024)
        self.assertGreater(result['ticks'],5)

    def test_large_guest_codec_cancellation_and_late_corruption_never_return_partial_results(self):
        raw=guest_fixture(ram_bytes=16*1024*1024,pages=tuple(range(86)))
        def late(manifest,payload):
            section=manifest['sections'][-1]
            struct.pack_into('<f',payload,section['offset']+(section['count']-1)*4,.5)
        bad=mutate_fixture(raw,late)
        self.run_js(r"""
const wire=FIXTURE,bad=BAD_FIXTURE,loaded=await Codec.unpackModel(wire);
await assert.rejects(Codec.unpackModel(bad),/PAGED_PAGE_POSITION_INVALID/);
for(const kind of ['pack','unpack']){
 let cancelled=false,checks=0,returned=false;
 const timer=setTimeout(()=>cancelled=true,0),shouldCancel=()=>{checks++;return cancelled;};
 try{
  const task=kind==='pack'?Codec.packModel(loaded.model,{label:loaded.label,shouldCancel}):Codec.unpackModel(wire,{shouldCancel});
  await assert.rejects(task.then(value=>{returned=true;return value;}),/GEOMETRIC_CANCELLED/);
  assert.equal(returned,false);assert.ok(checks>1,'cancellation must be observed across cooperative work');
 }finally{clearTimeout(timer);}
}
// Padding at a chunk seam must not turn an invalid whole stream into two
// individually valid chunks. Canonical low-bit checks remain strict too.
for(const value of ['AAAA'.repeat(8191)+'AA=='+'AAAA','AB==','AAB='])
 await assert.rejects(Codec.unpackModel(value),/MODEL_BASE64_INVALID/);
""".replace('BAD_FIXTURE',json.dumps(base64.b64encode(bad).decode())).replace('FIXTURE',json.dumps(base64.b64encode(raw).decode())))

    def test_independent_native_fixture_reloads_exact_pages_and_reencodes_same_file(self):
        raw=guest_fixture(ram_bytes=16*1024*1024,pages=(0,4095),values={0:0x12345678,4194303:0x80000000})
        self.run_js(r"""
const wire=FIXTURE,loaded=await Codec.unpackModel(wire),model=loaded.model;
assert.equal(model.schema,C.GUEST_MODEL_SCHEMA);assert.deepEqual(model.memory.pages.map(p=>p.index),[0,4095]);
assert.equal(model.memory.byteLength,16*1024*1024);assert.equal(C.inspectProcessor(model).pc,0);
const h=P.prepareMemory(model.memory,Geo.observeGeometry(model.scene.geometry,model.scene.time).pose);
try{assert.equal(P.read32(h,0),0x12345678);assert.equal(P.read32(h,16*1024*1024-4),0x80000000);assert.equal(P.read32(h,4096),0);}finally{P.releaseMemory(h);}
const repeated=await Codec.packModel(model,{label:loaded.label});assert.equal(repeated.base64,wire);
assert.equal(model.memory.pages[0].positions.buffer.byteLength,12288);assert.notEqual(model.memory.pages[0].positions.buffer,model.memory.pages[1].positions.buffer);
""".replace('FIXTURE',json.dumps(base64.b64encode(raw).decode())))

    def test_real_guest_roundtrip_native_admission_and_machine_continuation(self):
        result=self.run_js(r"""
const original=guest(),partial=await C.runProcessorAsync(original,{instructions:1}),packed=await Codec.packModel(partial.model,{label:'Actual guest'}),loaded=await Codec.unpackModel(packed.base64);
assert.deepEqual(loaded.model,partial.model);assert.equal(C.inspectProcessor(loaded.model).registers[10],7);
assert.equal(C.inspectProcessor(original).retired,0);assert.equal(loaded.model.scene.geometry.clouds,9);
const resumed=await C.runProcessorAsync(loaded.model,{instructions:8}),full=await C.runProcessorAsync(original,{instructions:8});
assert.deepEqual(resumed.model,full.model);assert.equal(resumed.trapCode,1);
const manifest=JSON.parse(new TextDecoder().decode(packed.bytes.subarray(32,32+new DataView(packed.bytes.buffer).getUint32(12,true))));
assert.equal(manifest.sections.length,9);assert.deepEqual(manifest.model.memory,{schema:P.MEMORY_SCHEMA,byteLength:8192,pageCount:1});
assert.deepEqual(manifest.sections.slice(-2).map(s=>s.name),['memory.pageIndices','memory.pagePositions']);
console.log(JSON.stringify({file:packed.base64,bytes:packed.byteLength}));
""")
        native=M.validate_model_file(base64.b64decode(result['file']))
        self.assertEqual(native['bytes'],result['bytes']);self.assertEqual(native['processor']['retired'],1)
        self.assertEqual(native['allocatedPages'],1)

    def test_page_arrays_and_metadata_are_owned_before_hash_wait_and_aliases_reject(self):
        self.run_js(r"""
const original=guest(),expected=C.cloneModel(original),pending=Codec.packModel(original,{label:'Snapshot'});
original.machine.clockHz=1234;original.memory.pages[0].index=0;original.memory.pages[0].positions.fill(0);
const packed=await pending,wire=packed.bytes.slice(),reading=Codec.unpackModel(wire);wire.fill(0);
const loaded=await reading;assert.deepEqual(loaded.model,expected);
const alias=guest();alias.memory.pages.push({index:0,positions:alias.memory.pages[0].positions});alias.memory.pages.sort((a,b)=>a.index-b.index);
await assert.rejects(Codec.packModel(alias),/ALIAS/);
const bad=guest();bad.memory.pages[0].positions=new Float32Array(new ArrayBuffer(12292),4,3072);
await assert.rejects(Codec.packModel(bad),/POSITIONS/);
if(typeof SharedArrayBuffer==='function'){
 const shared=guest();shared.memory.pages[0].positions=new Float32Array(new SharedArrayBuffer(12288));
 await assert.rejects(Codec.packModel(shared),/POSITIONS/);
}
""")

    def test_native_malformed_coordinate_files_also_fail_js_admission(self):
        raw=guest_fixture();manifest,_=parsed(raw)
        indices=manifest['sections'][-2]['offset'];coordinates=manifest['sections'][-1]['offset']
        bad=[]
        for offset,value in [(indices+4,0),(indices,-1),(indices,.5),(coordinates,0),(coordinates,.5),(coordinates,float('nan'))]:
            def change(m,p,offset=offset,value=value):struct.pack_into('<f',p,offset,value)
            bad.append(base64.b64encode(mutate_fixture(raw,change)).decode())
        self.run_js('for(const wire of '+json.dumps(bad)+')await assert.rejects(Codec.unpackModel(wire),/MODEL_|PAGED_/);')

    def test_rotating_shared_pose_safe_offcenter_cells_and_large_v4_keep_native_js_agreement(self):
        def perturb(manifest,payload):
            manifest['model']['scene']['time']=1.25
            spin=next(s for s in manifest['sections'] if s['name']=='scene.cloudSpin')['offset']
            struct.pack_into('<27f',payload,spin,*([.25,.125,-.0625]*9))
            at=manifest['sections'][-1]['offset'];value=struct.unpack_from('<f',payload,at)[0]
            struct.pack_into('<f',payload,at,value+2**-20)
        raw=mutate_fixture(guest_fixture(values={0:0x12345678}),perturb)
        self.assertEqual(M.validate_model_file(raw)['allocatedPages'],2)
        large=guest_fixture(ram_bytes=128*4096,pages=tuple(range(86)))
        legacy,payload=parsed(volume_fixture(points=32));payload.extend(bytes(M.MAX_LEGACY_MODEL_FILE_BYTES))
        legacy=assemble(legacy,payload)
        self.run_js(r"""
const loaded=await Codec.unpackModel(__SAFE__),original=loaded.model;
assert.equal(new DataView(C.readGuestMemory(original,0,4).buffer).getUint32(0,true),0x12345678);
assert.equal((await Codec.packModel(original,{label:loaded.label})).base64,__SAFE__);
const large=await Codec.unpackModel(__LARGE__);assert.ok(large.byteLength>Codec.MAX_LEGACY_MODEL_FILE_BYTES);
assert.equal(large.model.memory.pages.length,86);assert.equal((await Codec.packModel(large.model,{label:large.label})).base64,__LARGE__);
await assert.rejects(Codec.unpackModel(__LEGACY_WIRE__),/MODEL_FILE_SIZE_INVALID/);
""".replace('__SAFE__',json.dumps(base64.b64encode(raw).decode()))
       .replace('__LARGE__',json.dumps(base64.b64encode(large).decode()))
       .replace('__LEGACY_WIRE__',json.dumps(base64.b64encode(legacy).decode())))


class GuestNativeVectorAdmissionTests(unittest.TestCase):
    @staticmethod
    def parts(raw):
        manifest,_=parsed(raw);start=32+struct.unpack_from('<I',raw,12)[0]
        arrays={s['name'][6:]:struct.unpack_from('<'+str(s['count'])+'f',raw,start+s['offset'])
                for s in manifest['sections'] if s['name'].startswith('scene.')}
        section=manifest['sections'][-2]
        indices=list(map(int,struct.unpack_from('<'+str(section['count'])+'f',raw,start+section['offset'])))
        section=manifest['sections'][-1]
        return manifest['model'],arrays,raw,indices,(start+section['offset'],section['count'])

    @staticmethod
    def outcome(function,parts):
        try:
            function(*parts)
            return True
        except M.ModelStoreError:
            return False

    def same_admission(self,raw,expected):
        parts=self.parts(raw)
        scalar=self.outcome(M._guest_page_coordinates_scalar,parts)
        vector=self.outcome(M._guest_page_coordinates_vector,parts)
        self.assertEqual(scalar,expected);self.assertEqual(vector,scalar)
        self.assertEqual(self.outcome(M._guest_page_coordinates,parts),scalar)

    def test_ordered_vector_operations_match_scalar_on_random_words_rotating_pose_and_offcenter_cells(self):
        import random
        rng=random.Random(8181703)
        values={i:rng.getrandbits(32) for i in range(4096)}
        original=guest_fixture(ram_bytes=16384,pages=(0,1,2,3),values=values)
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            for attempt in range(8):
                def change(manifest,payload):
                    manifest['model']['scene']['time']=attempt*.375 if attempt else 0
                    spin=next(s for s in manifest['sections'] if s['name']=='scene.cloudSpin')['offset']
                    struct.pack_into('<27f',payload,spin,*[rng.uniform(-.375,.375) for _ in range(27)])
                    positions=manifest['sections'][-1]['offset']
                    for _ in range(64):
                        index=rng.randrange(4096*3);at=positions+index*4;value=struct.unpack_from('<f',payload,at)[0]
                        struct.pack_into('<f',payload,at,value+rng.uniform(-2**-18,2**-18))
                raw=mutate_fixture(original,change)
                self.same_admission(raw,True)
                self.assertEqual(M.validate_model_file(raw)['allocatedPages'],4)
                scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_threshold_four_is_unchanged_at_adjacent_float32_positions_and_grid_boundaries(self):
        raw=guest_fixture(ram_bytes=16384,pages=(0,1,2,3))
        # Word0 belongs to cloud0, with its identity frame and zero center.
        # At x=.25, two Float32 ULPs above the boundary give a margin just
        # below4 after the declared rounding envelope; three are admissible.
        for value,expected in [(.25,False),(.25+2*2**-25,False),(.25+3*2**-25,True),
                               (.5,False),(-.5,False),(float('nan'),False),(float('inf'),False)]:
            def change(manifest,payload):
                struct.pack_into('<f',payload,manifest['sections'][-1]['offset'],value)
            with self.subTest(value=value):
                self.same_admission(mutate_fixture(raw,change),expected)
        # Preserve scalar first-error diagnostics even when a vector chunk
        # discovers a later NaN before an earlier unsafe margin.
        def mixed(manifest,payload):
            at=manifest['sections'][-1]['offset'];struct.pack_into('<f',payload,at,.25)
            struct.pack_into('<f',payload,at+36,float('nan'))
        parts=self.parts(mutate_fixture(raw,mixed))
        for function in (M._guest_page_coordinates_scalar,M._guest_page_coordinates):
            with self.assertRaisesRegex(M.ModelStoreError,'MODEL_PAGED_MARGIN_INVALID'):
                function(*parts)

    def test_sparse_indices_cross_chunk_boundary_and_padding_checks_match_the_scalar_oracle(self):
        pages=tuple(range(32))+tuple(range(99,133))
        raw=guest_fixture(ram_bytes=16*1024*1024,pages=pages,values={0:0x12345678,132*1024+1023:0xffffffff})
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            self.same_admission(raw,True);scratch.check_budget()
            # The public v4 descriptor requires4KiB multiples. Exercise the
            # shared observation helper's stricter zero-tail rule as well.
            parts=list(self.parts(guest_fixture(ram_bytes=16384,pages=(0,1,2,3))))
            parts[0]=copy.deepcopy(parts[0]);parts[0]['machine']['ramBytes']=4
            for function in (M._guest_page_coordinates_scalar,M._guest_page_coordinates_vector):
                function(*parts)
            wrong=guest_fixture(ram_bytes=16384,pages=(0,1,2,3),values={1:1})
            bad=list(self.parts(wrong));bad[0]=copy.deepcopy(bad[0]);bad[0]['machine']['ramBytes']=4
            for function in (M._guest_page_coordinates_scalar,M._guest_page_coordinates_vector):
                with self.assertRaisesRegex(M.ModelStoreError,'MODEL_PAGED_PADDING_INVALID'):
                    function(*bad)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_malformed_pose_and_late_page_corruption_never_gain_admission(self):
        original=guest_fixture(ram_bytes=16384,pages=(0,1,2,3))
        for value in (0,float('nan'),float('inf'),1.1):
            def change(manifest,payload):
                frame=next(s for s in manifest['sections'] if s['name']=='scene.frames')['offset']
                struct.pack_into('<f',payload,frame,value)
            malformed=mutate_fixture(original,change)
            self.same_admission(malformed,False)
            with self.assertRaises(M.ModelStoreError):M.validate_model_file(malformed)
        def late(manifest,payload):
            section=manifest['sections'][-1]
            struct.pack_into('<f',payload,section['offset']+(section['count']-1)*4,.5)
        self.same_admission(mutate_fixture(original,late),False)
        def subnormal(manifest,payload):
            at=manifest['sections'][-1]['offset'];struct.pack_into('<3f',payload,at,*([2**-149]*3))
            spin=next(s for s in manifest['sections'] if s['name']=='scene.cloudSpin')['offset']
            struct.pack_into('<3f',payload,spin,.5,.25,.125)
        import numpy as np
        with np.errstate(all='raise'):
            self.same_admission(mutate_fixture(original,subnormal),False)


class LargeGuestTransportTests(unittest.TestCase):
    @unittest.skipUnless(NODE,'Installed Node required')
    def test_multi_megabyte_base64_has_bounded_stack_and_strict_canonical_bits(self):
        source=r"""
import assert from 'node:assert/strict';
import {bytesToBase64,base64ToBytes} from './qml/components/engine/RelationCloudModelCodec.js';
const bytes=Uint8Array.from({length:16*1024*1024+1},(_,i)=>(i*31+17)&255),wire=bytesToBase64(bytes);
assert.deepEqual(base64ToBytes(wire),bytes);
for(const bad of [wire.slice(0,100)+'!'+wire.slice(101),wire.slice(0,100)+'='+wire.slice(101),'AB==','AAB=','AAAA=','====','AA==\n'])
 assert.throws(()=>base64ToBytes(bad),/MODEL_BASE64_INVALID/);
"""
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--input-type=module'],input=source,cwd=PROJECT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=30)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())


def native_admission_probe():
    """Fixed, RAM-only scalar/vector comparison; never reads a user model."""
    import time
    import numpy as np

    rows=[]
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        for pages in (86,1161):
            manifest,payload=parsed(guest_fixture(ram_bytes=16*1024*1024,pages=()))
            manifest['model']['memory']['pageCount']=pages
            words=np.arange(pages*1024,dtype=np.uint32)
            coordinates=np.empty((pages*1024,3),dtype='<f4')
            for axis,width in enumerate((2048,2048,1024)):
                value=words+np.uint32(((axis+1)*0x9e3779b1)&0xffffffff)
                value^=value>>np.uint32(16);value*=np.uint32(0x7feb352d)
                value^=value>>np.uint32(15);value*=np.uint32(0x846ca68b);value^=value>>np.uint32(16)
                coordinates[:,axis]=((value&np.uint32(width-1)).astype(np.float64)+.5)/width-.5
            manifest['sections']=manifest['sections'][:-2]
            for name,array in [('memory.pageIndices',np.arange(pages,dtype='<f4')),
                               ('memory.pagePositions',coordinates.ravel())]:
                wire=array.tobytes()
                manifest['sections'].append(dict(name=name,encoding='f32le',count=array.size,offset=len(payload),bytes=len(wire)))
                payload.extend(wire)
            raw=assemble(manifest,payload)
            with patch.object(M,'_guest_page_coordinates',M._guest_page_coordinates_scalar):
                began=time.perf_counter();scalar=M.validate_model_file(raw);scalar_seconds=time.perf_counter()-began
            began=time.perf_counter();vector=M.validate_model_file(raw);vector_seconds=time.perf_counter()-began
            if scalar!=vector:
                raise RuntimeError('Native scalar/vector admission summaries differ')
            rows.append({'pages':pages,'points':pages*1024,'bytes':len(raw),
                         'scalarSeconds':scalar_seconds,'vectorSeconds':vector_seconds,
                         'sameAdmission':True})
            scratch.check_budget()
        reclaimed=scratch.check_budget()['artifact_bytes']
    print(json.dumps({'status':'PASS','rows':rows,'maxChunkPoints':65536,'ownedScratchCleaned':not scratch.path.exists(),
                      'ownedScratchBytesReclaimed':reclaimed,'userModelsRead':0,'nativeModelWrites':0,
                      'scope':'Independent literal RAM fixtures, full native file admission; NumPy already imported for fixture generation. No UI, RSS, GPU or whole-save speed claim.'},separators=(',',':')))


if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--admission-probe']:
        native_admission_probe()
    else:
        unittest.main()
