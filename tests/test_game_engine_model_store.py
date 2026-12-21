"""Independent binary fixtures and explicit owned learned-model storage."""
from __future__ import annotations

import base64
from contextlib import ExitStack
import copy
import hashlib
import json
import math
import os
import random
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import game_engine_model_store as M
from backend.game_engine_cloud_store import CloudStore
from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')


def binary_fixture(kind='ternary',*,n=8,p=3,h=4,k=2,vocab=None,label='Provmodell',change=None):
    """Literal writer, independent of production admission/serialization."""
    if kind=='ternary':
        model={'schema':'gg.cloud-neural.model.v1','neurons':n,'factorCount':p}
        arrays={'factors':[i%3 for i in range(n*p)],'states':[(i+1)%3 for i in range(n)]}
        encoding='trit2'
    else:
        vocab=vocab or ['�','a','b','å']
        model={'schema':'gg.cloud-language.model.v1','vocab':vocab,'context':k,'hidden':h,
               'seed':17,'rng':123,'steps':23}
        counts=(h*k*8,h,len(vocab)*h,len(vocab),8,h*3,h*3)
        names=('input','hiddenBias','output','outputBias','generator','positions','velocities')
        arrays={name:[-.125 if i%2 else .25 for i in range(count)] for name,count in zip(names,counts)}
        arrays['positions']=[.125,.25,-.375]*h
        arrays['velocities']=[0,.0625,-.125]*h
        encoding='f32le'
    sections=[]
    payload=bytearray()
    for name,values in arrays.items():
        if encoding=='trit2':
            wire=bytearray((len(values)+3)//4)
            for i,value in enumerate(values):
                wire[i//4]|=value<<((i%4)*2)
            wire=bytes(wire)
        else:
            wire=struct.pack('<'+str(len(values))+'f',*values)
        sections.append(dict(name=name,encoding=encoding,count=len(values),offset=len(payload),bytes=len(wire)))
        payload.extend(wire)
    manifest={'schema':'gg.model-file.manifest.v1','kind':kind,'label':label,'model':model,'sections':sections}
    if change:
        change(manifest,payload)
    return assemble(manifest,payload)


def assemble(manifest,payload,metadata=None):
    meta=metadata if metadata is not None else json.dumps(manifest,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
    header=b'GGMDL001'+struct.pack('<HHIIHHII',1,32,len(meta),len(payload),len(manifest['sections']),0,32+len(meta)+len(payload)+32,0)
    prefix=header+meta+payload
    return prefix+hashlib.sha256(prefix).digest()


def parsed(raw):
    count=struct.unpack_from('<I',raw,12)[0]
    return json.loads(raw[32:32+count]),bytearray(raw[32+count:-32])


def scene_fixture(*,h=4,k=2,vocab=None,clouds=9,points=8,time=.375,scale=1):
    """Independent v2 wire fixture: no production geometry/codec is imported."""
    manifest,payload=parsed(binary_fixture('language',h=h,k=k,vocab=vocab))
    count=clouds*points
    g=dict(schema='gg.cloud.geometry.v1',count=count,clouds=clouds,pointsPerCloud=points,
           phaseBits=6,centerCloud=clouds-1,epoch=0,normalizationScale=scale)
    manifest['model'].update(schema='gg.cloud-language.model.v2',
        scene=dict(schema='gg.cloud-language.scene.v1',time=time,geometry=g))
    arrays=dict(localPositions=[.125,.25,-.375]*count,pointSpin=[.125,-.25,.375]*count,
        centers=[value for c in range(clouds) for value in ([0,0,0] if c==clouds-1 else [.25*c,.125*c,-.0625*c])],
        frames=[1,0,0,0,1,0,0,0,1]*clouds,orientations=[0,0,0]*clouds,
        cloudSpin=[.125,-.25,.375]*clouds,
        cloudOrbit=[value for c in range(clouds) for value in ([0,0,0] if c==clouds-1 else [.125,-.25,.375])])
    for name,values in arrays.items():
        wire=struct.pack('<'+str(len(values))+'f',*values)
        manifest['sections'].append(dict(name='scene.'+name,encoding='f32le',count=len(values),offset=len(payload),bytes=len(wire)))
        payload.extend(wire)
    return assemble(manifest,payload)


def learning_state_fixture():
    return {'schema':'gg.cloud-omni.session.v1','revision':7,'materials':[
        {'kind':'text','value':'solen lyser. vi lär samma modell.'},
        {'kind':'rows','value':json.dumps({'input':['f','1','2','_'],'target':'2'},separators=(',',':'))}]}


def geometric_fixture(*,h=4,vocab=None,clouds=9,points=32,time=.375,cells=None,label='Geometrisk dator'):
    """Independent coordinate-only machine; each literal word is an xy phase."""
    vocab=vocab or ['�','a','b','å'];count=clouds*points
    g=dict(schema='gg.cloud.geometry.v1',count=count,clouds=clouds,pointsPerCloud=points,
           phaseBits=6,centerCloud=clouds-1,epoch=0,normalizationScale=1)
    local=[.75,0,0]*count
    for slot in range(count):
        word=((cells or {}).get(slot,0)+((slot*40503+7919)&65535))&65535
        at=((slot%clouds)*points+slot//clouds)*3;angle=word*2*math.pi/65536
        local[at:at+3]=[.75*math.cos(angle),.75*math.sin(angle),0]
    arrays=dict(localPositions=local,pointSpin=[0,0,0]*count,
        centers=[value for c in range(clouds) for value in ([0,0,0] if c==clouds-1 else [.25*c,.125*c,-.0625*c])],
        frames=[1,0,0,0,1,0,0,0,1]*clouds,orientations=[0,0,0]*clouds,
        cloudSpin=[0,0,0]*clouds,cloudOrbit=[0,0,0]*clouds)
    payload=bytearray();sections=[]
    for name,values in arrays.items():
        wire=struct.pack('<'+str(len(values))+'f',*values)
        sections.append(dict(name='scene.'+name,encoding='f32le',count=len(values),offset=len(payload),bytes=len(wire)))
        payload.extend(wire)
    model=dict(schema='gg.cloud-geometric-computer.model.v1',vocab=vocab,context=4,hidden=h,bits=16,scale=1024,
               scene=dict(schema='gg.cloud-language.scene.v1',time=time,geometry=g))
    return assemble(dict(schema='gg.model-file.manifest.v1',kind='geometric',label=label,model=model,sections=sections),payload)


def volume_fixture(*,h=4,k=4,vocab=None,clouds=9,points=8,time=.375,cells=None,axis_overrides=None,label='XYZ-dator',machine=None):
    """Independent v2 literal encoder using a Python arbitrary-width bitstream."""
    manifest,_=parsed(geometric_fixture(h=h,vocab=vocab,clouds=clouds,points=points,time=time,label=label))
    model=manifest['model'];model.update(schema='gg.cloud-geometric-computer.model.v2',axisBits=12,context=k)
    count=clouds*points;word_count=h*(len(model['vocab'])+2*k+2)+3*len(model['vocab'])+k+13
    if machine is not None:
        model.update(schema='gg.cloud-geometric-computer.model.v3',machine=copy.deepcopy(machine))
        word_count+=72+machine['ramBytes']//2
    stream=int.from_bytes(b''.join(struct.pack('<H',(cells or {}).get(index,0)) for index in range(word_count)),'little')
    axes=[(stream>>(12*axis))&4095 for axis in range(count*3)]
    for axis,value in (axis_overrides or {}).items():
        axes[axis]=value
    def offset(address):
        # Literal unsigned mixer, independent of production's helper.
        value=((address+1)*0x9e3779b1)&0xffffffff;value^=value>>16
        value=(value*0x7feb352d)&0xffffffff;value^=value>>15
        value=(value*0x846ca68b)&0xffffffff;value^=value>>16
        return value&4095
    local=[0.0]*(count*3)
    for point in range(count):
        cube=[(2*((axes[point*3+axis]+offset(point*3+axis))&4095)+1)/4096-1 for axis in range(3)]
        radius=math.hypot(*cube);maximum=max(abs(value) for value in cube)
        at=((point%clouds)*points+point//clouds)*3
        local[at:at+3]=[value*maximum/radius for value in cube]
    arrays=dict(localPositions=local,pointSpin=[0,0,0]*count,
        centers=[value for c in range(clouds) for value in ([0,0,0] if c==clouds-1 else [.25*c,.125*c,-.0625*c])],
        frames=[1,0,0,0,1,0,0,0,1]*clouds,orientations=[0,0,0]*clouds,
        cloudSpin=[0,0,0]*clouds,cloudOrbit=[0,0,0]*clouds)
    payload=bytearray();sections=[]
    for name,values in arrays.items():
        wire=struct.pack('<'+str(len(values))+'f',*values)
        sections.append(dict(name='scene.'+name,encoding='f32le',count=len(values),offset=len(payload),bytes=len(wire)))
        payload.extend(wire)
    manifest['sections']=sections
    return assemble(manifest,payload)


def machine_fixture(*,ram_bytes=256,points=32,**kwargs):
    """Independent v3 CPU words and RAM share the same XYZ bitstream."""
    return volume_fixture(points=points,machine={'schema':'gg.cloud-geometric-cpu.rv32i.v1','ramBytes':ram_bytes},**kwargs)


def shared_features_fixture(*,width=16,ffn=32,layers=1,rank=2,rows=8192,columns=50,binding=False,shared=True):
    """Independent sparse wire; shared adapters occupy only right-factor row32+."""
    from tests.test_game_engine_cloud_tensor_codec import tensor_fixture
    language_offset=64*rank;adapter_offset=(rows+32)*rank
    pages=tuple(sorted({language_offset//2048,adapter_offset//2048}))
    raw=tensor_fixture(rows=rows,columns=columns,rank=rank,pages=pages,binding=binding,
        values={language_offset//2:0x1234abcd,adapter_offset//2:0x8001ffff})
    manifest,payload=parsed(raw)
    manifest['model']['language']=dict(schema=M.CAUSAL_LANGUAGE,width=width,layers=layers,heads=2,
        ffn=ffn,context=32,offset=language_offset,seed=17,steps=7)
    if shared:
        manifest['model']['sharedFeatures']=dict(schema=M.SHARED_FEATURES,offset=adapter_offset,width=width)
    return assemble(manifest,payload)


class SharedFeaturesMetadataTests(unittest.TestCase):
    def test_exact_sparse_shared_family_storage_legacy_binding_and_growth_safe_metadata(self):
        raw=shared_features_fixture();manifest,payload=parsed(raw)
        expected=M.validate_model_file(raw)
        self.assertTrue(expected['sharedFeatures'])
        self.assertEqual(expected['sharedFeatureParameters'],32)
        self.assertEqual(expected['sharedFeatureWidth'],16)
        self.assertEqual(len(manifest['sections']),9,'Adapter reuses existing tensor sections')
        self.assertEqual(raw[:8],M.MAGIC)
        for updates in ({'ffn':33},{'layers':2},{'ffn':33,'layers':2}):
            grown=copy.deepcopy(manifest);grown['model']['language'].update(updates)
            admitted=M.validate_model_file(assemble(grown,payload))
            self.assertEqual(admitted['sharedFeatureParameters'],32)
            self.assertGreater(admitted['languageParameters'],expected['languageParameters'])
            self.assertEqual(grown['model']['sharedFeatures'],manifest['model']['sharedFeatures'])
        for legacy in (shared_features_fixture(shared=False),
                       shared_features_fixture(rank=128,rows=128,columns=35,binding=True,shared=False)):
            admitted=M.validate_model_file(legacy)
            self.assertNotIn('sharedFeatures',admitted)
        bound=shared_features_fixture(rank=128,rows=128,columns=35,binding=True)
        self.assertTrue(M.validate_model_file(bound)['factorLearning'])
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            store=M.ModelStore(scratch.path/'models')
            saved=store.request('model-save',json.dumps({'file':base64.b64encode(raw).decode('ascii')}))
            self.assertEqual(saved['status'],'PASS',saved)
            loaded=store.request('model-load',saved['id'])
            self.assertEqual(base64.b64decode(loaded['file']),raw)
            self.assertEqual(loaded['sharedFeatureParameters'],32)
            inspected=store.request('model-inspect',base64.b64encode(raw).decode('ascii'))
            self.assertEqual(inspected['sharedFeatureWidth'],16)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_rehashed_shared_descriptor_tampering_missing_dependencies_and_reserved_overlap_rejected(self):
        raw=shared_features_fixture();manifest,payload=parsed(raw)
        descriptors=[None,[],{},True,{'schema':M.SHARED_FEATURES,'offset':16448,'width':16,'extra':0}]
        descriptors.extend({**manifest['model']['sharedFeatures'],**change} for change in (
            {'schema':'unknown'},{'offset':False},{'width':True},{'width':8},{'offset':16449},
            {'offset':128},{'offset':2**53},{'width':1025}))
        for value in descriptors:
            bad=copy.deepcopy(manifest);bad['model']['sharedFeatures']=value
            with self.subTest(descriptor=value),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(bad,payload))
        for dependency in ('language','tensor'):
            bad=copy.deepcopy(manifest);del bad['model'][dependency]
            with self.subTest(missing=dependency),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(bad,payload))
        # The adapter's final row cannot touch either of the two MLP bias rows.
        for rank,columns in ((2,49),(128,34)):
            with self.subTest(rank=rank,columns=columns),self.assertRaisesRegex(M.ModelStoreError,'MODEL_SHARED_FEATURES_INVALID'):
                M.validate_model_file(shared_features_fixture(rank=rank,rows=8192 if rank==2 else 128,columns=columns))
        dense=copy.deepcopy(manifest);tensor=dense['model']['tensor'];tensor.pop('rank');tensor['schema']=M.TENSOR
        tensor['memory']['byteLength']=4*((tensor['rows']*tensor['columns']+1)//2)
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_SHARED_FEATURES_INVALID'):
            M.validate_model_file(assemble(dense,payload))


class ModelStoreTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.root=self.budget.path/'state'/'models'
        self.store=M.ModelStore(self.root)

    def tearDown(self):
        self.budget.check_budget()

    def save(self,raw,store=None):
        return (store or self.store).request('model-save',json.dumps({'file':base64.b64encode(raw).decode('ascii')}))

    def checkpoint(self,raw,store=None):
        return (store or self.store).request('model-checkpoint',json.dumps({'file':base64.b64encode(raw).decode('ascii')}))

    def geometric_checkpoint(self,raw,store=None):
        return (store or self.store).request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode('ascii')}))

    def test_checkpoint_reuses_only_current_inventory_admission_after_exact_raw_and_identity_reread(self):
        first=binary_fixture('language',label='Previous')
        second=binary_fixture('language',label='Current')
        self.assertEqual(self.checkpoint(first)['status'],'PASS')
        with patch.object(M,'validate_model_file',wraps=M.validate_model_file) as admit:
            saved=self.checkpoint(second)
            self.assertEqual(saved['status'],'PASS',saved)
            self.assertEqual(admit.call_count,2,'New file and old inventory are fully admitted once each')
        target=self.root/(M.CHECKPOINT_ID+'.ggmodel')
        self.assertEqual(target.read_bytes(),second)
        self.assertEqual(saved['contentId'],second[-32:].hex())
        with patch.object(M,'validate_model_file',wraps=M.validate_model_file) as admit:
            repeated=self.checkpoint(second)
            self.assertEqual(repeated['status'],'PASS',repeated)
            self.assertTrue(repeated['deduplicated'])
            self.assertEqual(admit.call_count,2,'A later request obtains a fresh inventory admission')
        self.assertFalse(any('capture' in key or 'receipt' in key for key in vars(self.store)))

    def test_checkpoint_inventory_receipt_cannot_hide_a_later_same_size_raw_mutation(self):
        first=binary_fixture('language',label='Previous')
        second=binary_fixture('language',label='Current')
        self.assertEqual(self.checkpoint(first)['status'],'PASS')
        target=self.root/(M.CHECKPOINT_ID+'.ggmodel')
        inventory=self.store._inventory;observed=target.stat();corrupt=bytearray(first);corrupt[-1]^=1
        def mutate(**kwargs):
            result=inventory(**kwargs)
            target.write_bytes(corrupt)
            os.utime(target,ns=(observed.st_atime_ns,observed.st_mtime_ns))
            return result
        with patch.object(self.store,'_inventory',side_effect=mutate):
            rejected=self.checkpoint(second)
        self.assertEqual(rejected,{'status':'ERROR','error':'MODEL_INTEGRITY_MISMATCH'})
        self.assertEqual(target.read_bytes(),corrupt,'A changed old checkpoint is not overwritten using an earlier witness')
        self.assertEqual(list(self.root.glob('.model-save-*.tmp')),[])

    def test_checkpoint_replacement_with_equal_raw_and_new_identity_gets_full_fresh_admission(self):
        first=binary_fixture('language',label='Previous')
        second=binary_fixture('language',label='Current')
        self.assertEqual(self.checkpoint(first)['status'],'PASS')
        target=self.root/(M.CHECKPOINT_ID+'.ggmodel');inventory=self.store._inventory
        def replace(**kwargs):
            result=inventory(**kwargs)
            replacement=self.budget.path/'replacement.ggmodel';replacement.write_bytes(first)
            os.replace(replacement,target)
            return result
        with patch.object(self.store,'_inventory',side_effect=replace),patch.object(M,'validate_model_file',wraps=M.validate_model_file) as admit:
            saved=self.checkpoint(second)
            self.assertEqual(saved['status'],'PASS',saved)
            self.assertEqual(admit.call_count,3,'Changed file identity revokes the request-local inventory witness')
        self.assertEqual(target.read_bytes(),second)

    def test_missing_reads_inspection_and_invalid_save_do_not_create_storage(self):
        self.assertEqual(self.store.request('model-list')['entries'],[])
        self.assertEqual(self.store.request('model-load','a'*64)['status'],'ERROR')
        raw=binary_fixture()
        self.assertEqual(self.store.request('model-inspect',base64.b64encode(raw).decode())['status'],'PASS')
        for value in ('{}','null','not json',json.dumps({'file':'!!!!'}),'{"file":"","file":""}'):
            self.assertEqual(self.store.request('model-save',value)['status'],'ERROR')
        self.assertFalse(self.root.exists())

    def test_binary_save_roundtrip_dedup_and_fresh_instance(self):
        raw=binary_fixture(n=2048,p=12,label='Svenskt minne')
        saved=self.save(raw)
        self.assertEqual(saved['status'],'PASS',saved)
        self.assertEqual(saved['modelBytes'],26624)
        self.assertLess(saved['bytes'],7500)
        path=self.root/(saved['id']+'.ggmodel')
        self.assertEqual(path.read_bytes(),raw)
        self.assertEqual(len(list(self.root.glob('*.ggmodel'))),1)
        repeated=self.save(raw)
        self.assertTrue(repeated['deduplicated'])
        loaded=M.ModelStore(self.root).request('model-load',saved['id'])
        self.assertEqual(base64.b64decode(loaded['file']),raw)
        listed=self.store.request('model-list')
        self.assertEqual(listed['entries'][0]['label'],'Svenskt minne')
        self.assertEqual(listed['storageBytes'],len(raw))
        self.assertEqual({p.suffix for p in self.root.iterdir()},{'.ggmodel','.lock'})

    def test_language_exact_finite_arrays_bounds_and_model_size(self):
        raw=binary_fixture('language',h=128,k=8,vocab=['�']+[chr(33+i) for i in range(63)])
        saved=self.save(raw)
        self.assertEqual(saved['status'],'PASS',saved)
        self.assertEqual(saved['modelBytes'],69408)
        self.assertLess(saved['bytes'],72000)
        loaded=self.store.request('model-load',saved['id'])
        self.assertEqual(base64.b64decode(loaded['file']),raw)
        self.assertEqual(loaded['hidden'],128)
        self.assertEqual(loaded['steps'],23)
        self.assertNotIn('corpus',loaded)

    def test_optional_omni_learning_state_roundtrips_with_one_rolling_checkpoint(self):
        manifest,payload=parsed(binary_fixture('language'))
        before=copy.deepcopy(manifest['model']);state=learning_state_fixture()
        manifest['learningState']=state
        raw=assemble(manifest,payload);summary=M.validate_model_file(raw)
        self.assertTrue(summary['hasLearningState'])
        self.assertEqual(summary['learningStateBytes'],len(M._canonical(state)))
        manual=self.save(raw);self.assertEqual(manual['status'],'PASS',manual)
        for revision in range(8,20):
            state['revision']=revision
            manifest['learningState']=copy.deepcopy(state)
            checkpoint=self.checkpoint(assemble(manifest,payload))
            self.assertEqual(checkpoint['status'],'PASS',checkpoint)
        loaded=M.ModelStore(self.root).request('model-load',M.CHECKPOINT_ID)
        decoded,loaded_payload=parsed(base64.b64decode(loaded['file']))
        self.assertEqual(decoded['learningState'],state)
        self.assertEqual(decoded['model'],before)
        self.assertEqual(loaded_payload,payload)
        self.assertEqual(len(list(self.root.glob('*.ggmodel'))),2)
        self.assertEqual(base64.b64decode(self.store.request('model-load',manual['id'])['file']),raw)

    def test_optional_rehearsal_state_is_literal_bounded_and_independently_validated(self):
        manifest,payload=parsed(binary_fixture('language'))
        valid=learning_state_fixture()
        invalid=[None,{},dict(valid,revision=True),dict(valid,revision=2**32),dict(valid,extra='no'),
            dict(valid,materials=[{'kind':'script','value':'literal'}]),
            dict(valid,materials=[{'kind':'text','value':''}]),
            dict(valid,materials=[{'kind':'text','value':'\ufeff'}]),
            dict(valid,materials=[{'kind':'text','value':'\x00'}]),
            dict(valid,materials=[{'kind':'text','value':'å'*2049}]),
            dict(valid,materials=[{'kind':'text','value':'x'}]*17),
            dict(valid,materials=[{'kind':'text','value':'x'*3000}]*3),
            dict(valid,materials=[{'kind':'rows','value':'not json'}])]
        for row in ({'input':['a']*3,'target':'b'}, {'input':['a']*4,'target':'long'},
                    {'input':['a']*4,'target':'�'}, {'input':['a']*4,'target':'\ue103'},
                    {'input':['a']*4,'target':'b','extra':1}):
            invalid.append(dict(valid,materials=[{'kind':'rows','value':json.dumps(row,separators=(',',':'))}]))
        row=json.dumps({'input':['a']*4,'target':'b'},separators=(',',':'))
        invalid.append(dict(valid,materials=[{'kind':'rows','value':'\n'.join([row]*65)}]))
        for state in invalid:
            bad=copy.deepcopy(manifest);bad['learningState']=state
            with self.subTest(state=state),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(bad,payload))
        bad,ternary_payload=parsed(binary_fixture());bad['learningState']=valid
        with self.assertRaisesRegex(M.ModelStoreError,'LEARNING_STATE_KIND'):
            M.validate_model_file(assemble(bad,ternary_payload))
        self.assertFalse(self.root.exists())

    def test_rsi_policy_roundtrip_and_rejection_of_invalid_rules(self):
        manifest,payload=parsed(geometric_fixture())
        rule=[1,4,3]+[128,512]*7
        state=dict(learning_state_fixture(),rsi=rule)
        manifest['learningState']=state
        raw=assemble(manifest,payload)
        self.assertEqual(self.geometric_checkpoint(raw)['status'],'PASS')
        for index,value in [(0,2),(1,True),(1,2**32),(2,8),(3,127),(16,513),(10,256.5)]:
            state['rsi']=rule.copy()
            state['rsi'][index]=value
            with self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(manifest,payload))
        for bad in (None, {}, rule[:-1], rule+[128]):
            state['rsi']=bad
            with self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(manifest,payload))
        loaded=self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
        self.assertEqual(base64.b64decode(loaded['file']),raw)

    def test_motion_policy_in_shared_checkpoint_and_invalid_bins(self):
        manifest,payload=parsed(geometric_fixture())
        state=dict(learning_state_fixture(),motion=[0,1,2,3,4]*3,coast=[0]*9+[1]*9)
        manifest['learningState']=state
        raw=assemble(manifest,payload)
        self.assertEqual(self.geometric_checkpoint(raw)['status'],'PASS')
        for bad in (None,[1]*14,[1]*16,[0]*14+[True],[1]*14+[5],[1]*14+[-1],[1.25]*15):
            state['motion']=bad
            with self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(manifest,payload))
        loaded=self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
        self.assertEqual(base64.b64decode(loaded['file']),raw)

    def test_coast_policy_roundtrips_in_geometric_checkpoint_and_rejects_bad_deltas(self):
        manifest,payload=parsed(geometric_fixture())
        state=learning_state_fixture()
        policy=[-48,48]+[0]*7+[8,-8]+[1]*7
        manifest['learningState']=dict(state,coast=policy)
        raw=assemble(manifest,payload)
        self.assertEqual(self.geometric_checkpoint(raw)['status'],'PASS')
        for invalid in [None,policy[:-1],[0]*18,[49]+policy[1:],policy[:-1]+[9],policy[:-1]+[True]]:
            manifest['learningState']['coast']=invalid
            with self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(manifest,payload))
        loaded=self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
        self.assertEqual(base64.b64decode(loaded['file']),raw)

    def test_owned_doom_replay_roundtrips_with_returns_without_mutating_user_materials(self):
        manifest,payload=parsed(geometric_fixture())
        user=learning_state_fixture()
        rows=[{'input':['d','o',*('a'*14)],'target':'m'},
              {'input':['d','a',*('b'*14)],'target':'k'}]
        owned={'kind':'rows','owner':'doom-policy-v1','returns':[.25,1000000],
               'value':'\n'.join(json.dumps(row,separators=(',',':')) for row in rows)}
        state=copy.deepcopy(user);state['materials'].append(owned)
        snapshot=copy.deepcopy(state);manifest['learningState']=state
        raw=assemble(manifest,payload)
        admitted=M.validate_model_file(raw)
        self.assertEqual(admitted['learningStateBytes'],len(M._canonical(state)))
        self.assertTrue(state==snapshot)
        saved=self.geometric_checkpoint(raw);self.assertEqual(saved['status'],'PASS',saved)
        loaded=self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
        restored,restored_payload=parsed(base64.b64decode(loaded['file']))
        self.assertEqual(restored['learningState'],snapshot)
        self.assertEqual(restored['learningState']['materials'][:-1],user['materials'])
        self.assertEqual(restored_payload,payload)
        restored['learningState']['materials'][-1]['returns'][0]=99
        state['materials'][-1]['returns'][1]=1
        reopened=M.ModelStore(self.root).request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
        reread=parsed(base64.b64decode(reopened['file']))[0]['learningState']
        self.assertEqual(reread,snapshot,'loaded return arrays and caller arrays cannot alias the committed model')
        self.assertEqual(len(list(self.root.glob('*.ggmodel'))),1)

    def test_owned_doom_replay_rejects_forged_owners_counts_returns_and_policy_rows(self):
        manifest,payload=parsed(geometric_fixture())
        row={'input':['d','o',*('a'*14)],'target':'m'}
        owned={'kind':'rows','owner':'doom-policy-v1','returns':[1],
               'value':json.dumps(row,separators=(',',':'))}
        invalid=[]
        for change in ({'owner':'other-owner'},{'owner':None},{'kind':'text'},{'returns':[]},{'returns':[True]},
                       {'returns':[0]},{'returns':[-1]},{'returns':[1000000.1]},{'returns':['1']},
                       {'returns':[float('inf')]},{'returns':[float('nan')]},{'returns':[1,2]},
                       {'returns':(1,)},{'extra':1}):
            invalid.append([{**owned,**change}])
        for missing in ('owner','returns'):
            malformed=copy.deepcopy(owned);del malformed[missing];invalid.append([malformed])
        invalid.append([copy.deepcopy(owned),copy.deepcopy(owned)])
        invalid.append([{'kind':'rows','value':owned['value'],'returns':[1]}])
        for input_value,target in [(['d','o',*('a'*13)],'m'),(['x','o',*('a'*14)],'m'),
                                  (['d','x',*('a'*14)],'m'),(['d','o',*('a'*14)],'a'),
                                  (['d','a',*('a'*14)],'m'),(['d','a',*('a'*14)],'l')]:
            invalid.append([{**owned,'value':json.dumps({'input':input_value,'target':target},separators=(',',':'))}])
        duplicate='\n'.join([owned['value'],owned['value']])
        invalid.append([{**owned,'value':duplicate,'returns':[1,2]}])
        seventeen=[{'input':['d','o',str(i//10),str(i%10),*('a'*12)],'target':'n'} for i in range(17)]
        invalid.append([{**owned,'value':'\n'.join(json.dumps(value,separators=(',',':')) for value in seventeen),'returns':[1]*17}])
        for materials in invalid:
            # Direct admission preserves non-JSON types such as tuple/bool
            # instead of silently normalizing them through our wire fixture.
            with self.subTest(materials=materials),self.assertRaises(M.ModelStoreError):
                M._learning_state({'schema':'gg.cloud-omni.session.v1','revision':0,'materials':materials})
        for input_kind,targets in [('o','mnp'),('a','abcdefghijk')]:
            for target in targets:
                candidate=copy.deepcopy(owned)
                candidate['value']=json.dumps({'input':['d',input_kind,*('a'*14)],'target':target},separators=(',',':'))
                self.assertGreater(M._learning_state({'schema':'gg.cloud-omni.session.v1','revision':0,'materials':[candidate]}),0)
        # Sixteen owned examples remain inside the unchanged4KiB material and
        # 8KiB session limits; user material capacity remains the original16.
        material={**owned,'value':'\n'.join(json.dumps(value,separators=(',',':')) for value in seventeen[:16]),'returns':[1]*16}
        valid={'schema':'gg.cloud-omni.session.v1','revision':0,'materials':[material]}
        self.assertLess(M._learning_state(valid),8192)
        valid['materials'] += [{'kind':'text','value':'x'}]*15
        self.assertLess(M._learning_state(valid),8192)
        valid['materials'].append({'kind':'text','value':'x'})
        with self.assertRaises(M.ModelStoreError):M._learning_state(valid)
        self.assertEqual(M.MAX_LEARNING_STATE_BYTES,8192)
        self.assertFalse(self.root.exists())

    def test_optional_stable_role_bank_metadata_preserves_legacy_scene_capacity_contract(self):
        manifest,payload=parsed(scene_fixture(vocab=['�','a','b','c','d','e'],points=256))
        roles={'schema':'gg.cloud-language.roles.v1','baseVocab':4,'hiddenBank':1024}
        manifest['model']['scene']['roles']=roles
        admitted=M.validate_model_file(assemble(manifest,payload))
        self.assertTrue(admitted['boundGeometry'])
        self.assertEqual(admitted['vocabularySize'],6)
        for change in ({'extra':0},{'schema':'unknown'},{'baseVocab':7},{'baseVocab':True},
                       {'baseVocab':1},{'hiddenBank':1023},{'hiddenBank':1025}):
            bad=copy.deepcopy(manifest);bad['model']['scene']['roles'].update(change)
            with self.subTest(change=change),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(bad,payload))
        small,small_payload=parsed(scene_fixture(vocab=['�','a','b','c','d','e']))
        small['model']['scene']['roles']={'schema':'gg.cloud-language.roles.v1','baseVocab':4,'hiddenBank':60}
        with self.assertRaisesRegex(M.ModelStoreError,'CAPACITY'):
            M.validate_model_file(assemble(small,small_payload))

    def test_larger_language_model_remains_exact_and_below_one_mebibyte(self):
        raw=binary_fixture('language',h=1024,k=8,vocab=['�']+[chr(33+i) for i in range(63)])
        saved=self.save(raw)
        self.assertEqual(saved['status'],'PASS',saved)
        self.assertEqual(saved['hidden'],1024)
        self.assertEqual(saved['modelBytes'],553248)
        self.assertLess(saved['bytes'],1024**2)
        loaded=M.ModelStore(self.root).request('model-load',saved['id'])
        self.assertEqual(base64.b64decode(loaded['file']),raw)
        self.assertEqual(self.save(binary_fixture('language',h=1025))['status'],'ERROR')

    def test_shared_language_scene_native_admission_roundtrip_and_maximum_size(self):
        raw=scene_fixture(h=1024,k=8,vocab=['�']+[chr(33+i) for i in range(63)],clouds=16,points=512)
        saved=self.save(raw)
        self.assertEqual(saved['status'],'PASS',saved)
        self.assertTrue(saved['boundGeometry'])
        self.assertEqual(saved['clouds'],16)
        self.assertEqual(saved['sceneTime'],.375)
        self.assertEqual(saved['modelBytes'],553248+8192*6*4+16*21*4)
        self.assertLess(saved['bytes'],1024**2)
        self.assertEqual(base64.b64decode(self.store.request('model-load',saved['id'])['file']),raw)

    def test_shared_scene_scalars_capacity_unknown_fields_and_sections_are_rejected(self):
        manifest,payload=parsed(scene_fixture())
        changes=[
            lambda m:m['model']['scene'].update(time=-1),
            lambda m:m['model']['scene'].update(time=M.MAX_SCENE_TIME+.001),
            lambda m:m['model']['scene'].update(time=True),
            lambda m:m['model']['scene'].update(callback='forbidden'),
            lambda m:m['model']['scene']['geometry'].update(count=73),
            lambda m:m['model']['scene']['geometry'].update(pointsPerCloud=2049),
            lambda m:m['model']['scene']['geometry'].update(centerCloud=9),
            lambda m:m['model']['scene']['geometry'].update(epoch=1),
            lambda m:m['model']['scene']['geometry'].update(phaseBits=13),
            lambda m:m['model']['scene']['geometry'].update(normalizationScale=0),
            lambda m:m['model']['scene']['geometry'].update(script='forbidden'),
            lambda m:m['sections'][7].update(name='scene.positions'),
            lambda m:m['sections'][8].update(offset=m['sections'][7]['offset']),
        ]
        for change in changes:
            bad=copy.deepcopy(manifest);change(bad)
            with self.subTest(change=change),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(bad,payload))
        with self.assertRaisesRegex(M.ModelStoreError,'CAPACITY'):
            M.validate_model_file(scene_fixture(h=64))
        self.assertFalse(self.root.exists())

    def test_shared_scene_time_boundary_accepts_clock_endpoint_only(self):
        summary=M.validate_model_file(scene_fixture(time=M.MAX_SCENE_TIME))
        self.assertEqual(summary['sceneTime'],M.MAX_SCENE_TIME)
        for time in (M.MAX_SCENE_TIME+.001,M.MAX_SCENE_TIME+1):
            with self.subTest(time=time),self.assertRaisesRegex(M.ModelStoreError,'SCENE_TIME_INVALID'):
                M.validate_model_file(scene_fixture(time=time))
        self.assertFalse(self.root.exists())

    def test_multi_hour_scene_time_is_saved_and_loaded_without_wrapping(self):
        for time in (3599.000001,3600,12*3600+.125,7*24*3600+.25,M.MAX_SCENE_TIME):
            with self.subTest(time=time):
                raw=scene_fixture(time=time)
                saved=self.save(raw)
                self.assertEqual(saved['status'],'PASS',saved)
                self.assertEqual(saved['sceneTime'],time)
                loaded=M.ModelStore(self.root).request('model-load',saved['id'])
                self.assertEqual(loaded['sceneTime'],time)
                self.assertEqual(base64.b64decode(loaded['file']),raw)

    def test_continuous_checkpoint_replaces_one_slot_preserving_explicit_saves(self):
        manual=binary_fixture('language',label='Manual model')
        saved=self.save(manual)
        manual_path=self.root/(saved['id']+'.ggmodel')
        for i in range(24):
            raw=scene_fixture(time=i*3600+.125)
            checkpoint=self.checkpoint(raw)
            self.assertEqual(checkpoint['status'],'PASS',checkpoint)
            self.assertEqual(checkpoint['id'],M.CHECKPOINT_ID)
            self.assertEqual(checkpoint['contentId'],M.validate_model_file(raw)['id'])
            self.assertTrue(checkpoint['checkpoint'])
            self.assertEqual(len(list(self.root.glob('*.ggmodel'))),2)
            self.assertEqual(manual_path.read_bytes(),manual)
            listing=M.ModelStore(self.root).request('model-list')
            self.assertEqual(len(listing['entries']),2)
            self.assertEqual(listing['storageBytes'],len(manual)+len(raw))
            loaded=self.store.request('model-load',M.CHECKPOINT_ID)
            self.assertEqual(base64.b64decode(loaded['file']),raw)
            self.assertEqual(loaded['contentId'],checkpoint['contentId'])
        self.assertTrue(self.checkpoint(raw)['deduplicated'])
        # A manual save of the same bytes is a separate immutable entry.
        explicit=self.save(raw)
        self.assertNotEqual(explicit['id'],M.CHECKPOINT_ID)
        self.assertEqual(len(list(self.root.glob('*.ggmodel'))),3)
        self.assertEqual(self.checkpoint(scene_fixture(time=25*3600))['status'],'PASS')
        self.assertEqual(base64.b64decode(self.store.request('model-load',explicit['id'])['file']),raw)

    def test_checkpoint_admission_and_invalid_payload_never_mutate_storage(self):
        for value in ('{}','null','not json',json.dumps({'file':'!!!!'}),
                      '{"file":"","file":""}',json.dumps({'file':'','label':'bad'})):
            self.assertEqual(self.store.request('model-checkpoint',value)['status'],'ERROR')
        self.assertFalse(self.root.exists())
        original=scene_fixture()
        self.assertEqual(self.checkpoint(original)['status'],'PASS')
        before={p.name:p.read_bytes() for p in self.root.iterdir()}
        bad=bytearray(original);bad[-33]^=1
        self.assertEqual(self.checkpoint(bytes(bad))['error'],'MODEL_INTEGRITY_MISMATCH')
        self.assertEqual({p.name:p.read_bytes() for p in self.root.iterdir()},before)

    def test_checkpoint_full_entry_and_byte_quotas_replace_without_eviction(self):
        raw=scene_fixture()
        with patch.object(M,'MAX_ENTRIES',2):
            self.assertEqual(self.save(binary_fixture(label='Manual'))['status'],'PASS')
            self.assertEqual(self.checkpoint(raw)['status'],'PASS')
            replacement=scene_fixture(time=7200)
            self.assertEqual(self.checkpoint(replacement)['status'],'PASS')
            self.assertEqual(self.save(binary_fixture(label='New manual'))['status'],'FULL')
            self.assertEqual(len(list(self.root.glob('*.ggmodel'))),2)
        listing=self.store.request('model-list')
        with patch.object(M,'STORE_LIMIT',listing['storageBytes']):
            smaller=scene_fixture(time=0)
            self.assertLessEqual(len(smaller),len(replacement))
            self.assertEqual(self.checkpoint(smaller)['status'],'PASS')
            too_large=scene_fixture(h=8,time=0)
            self.assertEqual(self.checkpoint(too_large)['status'],'FULL')
            self.assertEqual(base64.b64decode(self.store.request('model-load',M.CHECKPOINT_ID)['file']),smaller)
        full=M.ModelStore(self.budget.path/'no-slot')
        with patch.object(M,'MAX_ENTRIES',2):
            for i in range(2):
                self.assertEqual(self.save(binary_fixture(label='Manual '+str(i)),full)['status'],'PASS')
            self.assertEqual(self.checkpoint(raw,full)['status'],'FULL')
            self.assertEqual(len(list(full.root.glob('*.ggmodel'))),2)

    def test_checkpoint_atomic_failure_and_crash_recovery_preserve_previous_model(self):
        before=scene_fixture(time=12*3600)
        self.assertEqual(self.checkpoint(before)['status'],'PASS')
        partial=self.root/('.model-save-'+'a'*24+'.tmp')
        partial.write_bytes(b'partial')
        failed=scene_fixture(time=13*3600)
        with patch.object(M,'atomic_replace',side_effect=OSError('injected failure')):
            self.assertEqual(self.checkpoint(failed)['status'],'ERROR')
        self.assertFalse(partial.exists())
        self.assertEqual({p.suffix for p in self.root.iterdir()},{'.ggmodel','.lock'})
        self.assertEqual(base64.b64decode(self.store.request('model-load',M.CHECKPOINT_ID)['file']),before)
        self.assertEqual(self.checkpoint(failed)['status'],'PASS')
        self.assertEqual(base64.b64decode(self.store.request('model-load',M.CHECKPOINT_ID)['file']),failed)

    def test_checkpoint_rejects_hardlinks_directory_and_unrecognized_aliases(self):
        manual=binary_fixture()
        saved=self.save(manual)
        path=self.root/(M.CHECKPOINT_ID+'.ggmodel')
        os.link(self.root/(saved['id']+'.ggmodel'),path)
        try:
            self.assertEqual(self.checkpoint(scene_fixture())['error'],'MODEL_LINK_OR_TYPE_INVALID')
            self.assertEqual(self.store.request('model-load',M.CHECKPOINT_ID)['error'],'MODEL_LINK_OR_TYPE_INVALID')
            self.assertEqual(path.read_bytes(),manual)
        finally:
            path.unlink()
        path.mkdir()
        try:
            self.assertEqual(self.checkpoint(scene_fixture())['error'],'MODEL_LINK_OR_TYPE_INVALID')
        finally:
            path.rmdir()
        for address in ('../'+M.CHECKPOINT_ID,M.CHECKPOINT_ID.upper(),M.CHECKPOINT_ID+'.ggmodel'):
            self.assertEqual(self.store.request('model-load',address)['error'],'MODEL_ID_INVALID')
        self.assertEqual(self.checkpoint(scene_fixture())['status'],'PASS')
        self.assertEqual(base64.b64decode(self.store.request('model-load',saved['id'])['file']),manual)

    def test_independent_checkpoint_writers_and_legacy_bridge_share_one_slot(self):
        raws=[scene_fixture(time=i*3600) for i in range(8)]
        self.assertEqual(self.checkpoint(raws[0])['status'],'PASS')
        results=[]
        def write(raw):
            results.append(self.checkpoint(raw,M.ModelStore(self.root)))
        threads=[threading.Thread(target=write,args=(raw,)) for raw in raws]
        for thread in threads:thread.start()
        for thread in threads:
            thread.join(10);self.assertFalse(thread.is_alive())
        self.assertEqual(len(results),len(raws))
        self.assertTrue(all(result['status']=='PASS' for result in results),results)
        self.assertEqual(len(list(self.root.glob('*.ggmodel'))),1)
        self.assertIn(base64.b64decode(self.store.request('model-load',M.CHECKPOINT_ID)['file']),raws)
        legacy=CloudStore(self.budget.path/'clouds')
        self.assertEqual(self.checkpoint(raws[1],legacy)['status'],'PASS')
        listed=legacy.request('model-list')
        self.assertEqual(listed['entries'][0]['id'],M.CHECKPOINT_ID)
        self.assertEqual(base64.b64decode(legacy.request('model-load',M.CHECKPOINT_ID)['file']),raws[1])
        self.assertFalse(legacy.root.exists())

    def test_checkpoint_symlink_is_rejected_without_touching_its_target(self):
        self.assertEqual(self.save(binary_fixture())['status'],'PASS')
        target=self.budget.path/'outside-model-store.ggmodel'
        original=scene_fixture(time=12*3600)
        target.write_bytes(original)
        alias=self.root/(M.CHECKPOINT_ID+'.ggmodel')
        try:
            alias.symlink_to(target)
        except OSError as error:
            self.skipTest('Platform cannot create the owned symlink fixture: '+type(error).__name__)
        try:
            self.assertEqual(self.checkpoint(scene_fixture())['error'],'MODEL_LINK_OR_TYPE_INVALID')
            self.assertEqual(self.store.request('model-load',M.CHECKPOINT_ID)['status'],'ERROR')
            self.assertTrue(alias.is_symlink())
            self.assertEqual(target.read_bytes(),original)
        finally:
            alias.unlink()

    def test_shared_scene_payload_bounds_frames_and_fixed_center_are_independent(self):
        original,payload=parsed(scene_fixture())
        cases=[('localPositions',0,1.1),('localPositions',1,1),('pointSpin',0,6.1),
               ('centers',0,8.1),('frames',0,.5),('frames',0,-1),
               ('orientations',0,181),('cloudSpin',0,2.1),('cloudOrbit',0,2.1),
               ('centers',8*3,.1),('cloudOrbit',8*3,.1),('pointSpin',0,math.nan)]
        for field,index,value in cases:
            changed=bytearray(payload)
            section=next(s for s in original['sections'] if s['name']=='scene.'+field)
            struct.pack_into('<f',changed,section['offset']+index*4,value)
            with self.subTest(field=field,index=index,value=value),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(original,changed))
        self.assertFalse(self.root.exists())

    def test_corruption_unknown_header_version_and_truncation_are_atomic(self):
        first=self.save(binary_fixture())
        original={p.name:p.read_bytes() for p in self.root.iterdir()}
        raw=binary_fixture('language')
        mutations=[b'',raw[:-1],raw+b'x',b'INVALID!'+raw[8:],raw[:8]+b'\x02\x00'+raw[10:],raw[:22]+b'\x01\x00'+raw[24:]]
        changed=bytearray(raw);changed[-33]^=1;mutations.append(bytes(changed))
        mutations.append(bytes(M.MAX_MODEL_FILE_BYTES+1))
        for bad in mutations:
            with self.subTest(length=len(bad)):
                self.assertEqual(self.save(bad)['status'],'ERROR')
        self.assertEqual({p.name:p.read_bytes() for p in self.root.iterdir()},original)
        self.assertEqual(self.store.request('model-load',first['id'])['status'],'PASS')

    def test_metadata_sections_duplicate_json_and_forbidden_fields_rejected(self):
        raw=binary_fixture('language')
        manifest,payload=parsed(raw)
        cases=[]
        for change in (
            lambda m:m.update(kind='python-pickle'),
            lambda m:m['model'].update(hidden=True),
            lambda m:m['model'].update(hidden=1025),
            lambda m:m['model'].update(steps=2**32),
            lambda m:m['model'].update(corpus='not retained'),
            lambda m:m['model'].update(vocab=['�','a','a','b']),
            lambda m:m['model'].update(vocab=['?','a','b','c']),
            lambda m:m['sections'][0].update(offset=1),
            lambda m:m['sections'][0].update(count=2**32),
            lambda m:m['sections'][1].update(name='input'),
            lambda m:m.update(label='bad\nname'),
        ):
            case=copy.deepcopy(manifest);change(case);cases.append(assemble(case,payload))
        encoded=json.dumps(manifest,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        cases.append(assemble(manifest,payload,b'{"kind":"language",'+encoded[1:]))
        cases.append(assemble(manifest,payload,b' '+encoded))
        for bad in cases:
            with self.assertRaises((M.ModelStoreError,ValueError)):
                M.validate_model_file(bad)
        self.assertFalse(self.root.exists())

    def test_ternary_unused_code_and_padding_and_float_nan_fail_even_with_valid_digest(self):
        manifest,payload=parsed(binary_fixture(n=5,p=0))
        payload[0]|=3
        with self.assertRaisesRegex(M.ModelStoreError,'TERNARY_CODE'):
            M.validate_model_file(assemble(manifest,payload))
        manifest,payload=parsed(binary_fixture(n=5,p=0))
        payload[-1]|=0x40
        with self.assertRaisesRegex(M.ModelStoreError,'PADDING'):
            M.validate_model_file(assemble(manifest,payload))
        for field,value,error in [('input',math.nan,'FLOAT'),('generator',65,'PARAMETER'),('positions',1.5,'GEOMETRY'),('velocities',1.5,'GEOMETRY')]:
            manifest,payload=parsed(binary_fixture('language'))
            section=next(s for s in manifest['sections'] if s['name']==field)
            struct.pack_into('<f',payload,section['offset'],value)
            with self.assertRaisesRegex(M.ModelStoreError,error):
                M.validate_model_file(assemble(manifest,payload))

    def test_entry_budget_dedup_and_total_budget_preserve_existing_models(self):
        records=[binary_fixture(label='Model '+str(i)) for i in range(33)]
        for raw in records[:32]:
            self.assertEqual(self.save(raw)['status'],'PASS')
        self.assertEqual(self.save(records[32]),{'status':'FULL','error':'MODEL_STORE_FULL'})
        self.assertTrue(self.save(records[0])['deduplicated'])
        self.assertEqual(len(list(self.root.glob('*.ggmodel'))),32)
        other=M.ModelStore(self.budget.path/'total-models')
        self.assertEqual(self.save(records[0],other)['status'],'PASS')
        with patch.object(M,'STORE_LIMIT',len(records[0])+len(records[1])-1):
            self.assertEqual(self.save(records[1],other)['status'],'FULL')
        self.assertEqual(len(list(other.root.glob('*.ggmodel'))),1)

    def test_atomic_write_failure_cleans_only_owned_temporary(self):
        with patch.object(M,'atomic_replace',side_effect=OSError('injected failure')):
            self.assertEqual(self.save(binary_fixture())['status'],'ERROR')
        self.assertEqual([p.name for p in self.root.iterdir()],['.store.lock'])
        self.assertEqual(self.save(binary_fixture())['status'],'PASS')

    def test_crash_leftovers_are_counted_without_read_mutation_and_recovered_only_on_save(self):
        raw=binary_fixture()
        saved=self.save(raw)
        retained=self.root/(saved['id']+'.ggmodel')
        partial=self.root/('.model-save-'+'a'*24+'.tmp')
        empty=self.root/('.model-save-'+'b'*24+'.tmp')
        # A terminated process can leave any prefix, including an empty file;
        # this deterministic fixture needs no process or retained crash dump.
        partial.write_bytes(raw[:73]);empty.write_bytes(b'')
        before={p.name:p.read_bytes() for p in self.root.iterdir()}
        listed=M.ModelStore(self.root).request('model-list')
        self.assertEqual(listed['status'],'PASS',listed)
        self.assertEqual([row['id'] for row in listed['entries']],[saved['id']])
        self.assertEqual(listed['temporaryBytes'],73)
        self.assertEqual(listed['storageBytes'],len(raw)+73)
        self.assertEqual(self.store.request('model-load',saved['id'])['status'],'PASS')
        self.assertEqual({p.name:p.read_bytes() for p in self.root.iterdir()},before)
        recovered=self.save(raw)
        self.assertEqual(recovered['status'],'PASS',recovered)
        self.assertTrue(recovered['deduplicated'])
        self.assertEqual(recovered['recoveredTemporaryBytes'],73)
        self.assertEqual(recovered['recoveredTemporaryFiles'],2)
        self.assertFalse(partial.exists());self.assertFalse(empty.exists())
        self.assertEqual(retained.read_bytes(),raw)
        self.assertEqual(self.store.request('model-list')['storageBytes'],len(raw))

    def test_crash_leftover_quota_is_counted_and_failed_save_preserves_the_model(self):
        raw=binary_fixture()
        saved=self.save(raw)
        partial=self.root/('.model-save-'+'a'*24+'.tmp')
        partial.write_bytes(raw[:73])
        with patch.object(M,'STORE_LIMIT',len(raw)+72):
            self.assertEqual(self.store.request('model-list'),{'status':'FULL','error':'MODEL_STORE_FULL'})
            self.assertTrue(partial.exists())
            # Explicit save recovers scratch before admission. This byte limit
            # still cannot fit two model files.
            result=self.save(binary_fixture(label='Other'))
            self.assertEqual(result['status'],'FULL')
        self.assertFalse(partial.exists())
        self.assertEqual(base64.b64decode(self.store.request('model-load',saved['id'])['file']),raw)
        self.assertEqual(len(list(self.root.glob('*.ggmodel'))),1)
        partial.write_bytes(raw[:73])
        with patch.object(M,'atomic_replace',side_effect=OSError('injected failure')):
            self.assertEqual(self.save(binary_fixture(label='Other'))['status'],'ERROR')
        self.assertFalse(partial.exists())
        self.assertEqual(base64.b64decode(self.store.request('model-load',saved['id'])['file']),raw)
        self.assertEqual({p.suffix for p in self.root.iterdir()},{'.ggmodel','.lock'})

    def test_crash_recovery_rejects_unknown_oversized_and_hardlinked_files_without_deletion(self):
        saved=self.save(binary_fixture())
        model_path=self.root/(saved['id']+'.ggmodel')
        partial=self.root/('.model-save-'+'a'*24+'.tmp')
        partial.write_bytes(b'partial')
        for name in ('.model-save-'+'C'*24+'.tmp','.model-save-'+'b'*23+'.tmp','readme.txt'):
            with self.subTest(name=name):
                unknown=self.root/name;unknown.write_bytes(b'user fixture')
                try:
                    self.assertEqual(self.store.request('model-list')['error'],'MODEL_UNEXPECTED_ENTRY')
                    self.assertEqual(self.save(binary_fixture())['error'],'MODEL_UNEXPECTED_ENTRY')
                    self.assertEqual(unknown.read_bytes(),b'user fixture')
                    self.assertEqual(partial.read_bytes(),b'partial')
                finally:
                    unknown.unlink()
        hostile=self.root/('.model-save-'+'b'*24+'.tmp')
        os.link(model_path,hostile)
        try:
            self.assertEqual(self.store.request('model-list')['error'],'MODEL_LINK_OR_TYPE_INVALID')
            self.assertEqual(self.save(binary_fixture())['error'],'MODEL_LINK_OR_TYPE_INVALID')
            self.assertTrue(hostile.exists());self.assertEqual(partial.read_bytes(),b'partial')
        finally:
            hostile.unlink()
        hostile.write_bytes(bytes(M.MAX_MODEL_FILE_BYTES+1))
        self.assertEqual(self.store.request('model-list')['error'],'MODEL_FILE_SIZE_INVALID')
        self.assertEqual(self.save(binary_fixture())['error'],'MODEL_FILE_SIZE_INVALID')
        self.assertEqual(hostile.stat().st_size,M.MAX_MODEL_FILE_BYTES+1)
        self.assertEqual(partial.read_bytes(),b'partial')

    def test_wrong_address_traversal_hardlink_and_unexpected_entry_rejected(self):
        saved=self.save(binary_fixture())
        for address in ('../escape','A'*64,saved['id']+'.ggmodel','../'+saved['id']):
            self.assertEqual(self.store.request('model-load',address)['status'],'ERROR')
        path=self.root/(saved['id']+'.ggmodel')
        other=self.root/('b'*64+'.ggmodel')
        other.write_bytes(path.read_bytes())
        self.assertEqual(self.store.request('model-load','b'*64)['error'],'MODEL_STORED_ID_MISMATCH')
        other.unlink()
        alias=self.root/('c'*64+'.ggmodel')
        os.link(path,alias)
        self.assertEqual(self.store.request('model-load',saved['id'])['status'],'ERROR')
        alias.unlink()
        rogue=self.root/'readme.txt';rogue.write_text('owned fixture')
        self.assertEqual(self.store.request('model-list')['error'],'MODEL_UNEXPECTED_ENTRY')

    def test_separate_instances_serialize_deduplicated_saves_and_legacy_bridge(self):
        raw=binary_fixture()
        stores=[M.ModelStore(self.root) for _ in range(4)]
        # Create the private lock once, then independent instances race on one
        # content address. The file lock protects atomic entry accounting.
        self.assertEqual(self.save(raw)['status'],'PASS')
        results=[]
        threads=[threading.Thread(target=lambda store:results.append(self.save(raw,store)),args=(s,)) for s in stores]
        for t in threads:t.start()
        for t in threads:t.join(5);self.assertFalse(t.is_alive())
        self.assertTrue(all(v['status']=='PASS' and v['deduplicated'] for v in results),results)
        legacy=CloudStore(self.budget.path/'clouds')
        saved=self.save(raw,legacy)
        self.assertEqual(saved['status'],'PASS',saved)
        self.assertEqual(legacy.request('list')['entries'],[])
        self.assertEqual(legacy.request('model-list')['entries'][0]['id'],saved['id'])
        self.assertEqual(legacy.request('model-load',saved['id'])['status'],'PASS')
        self.assertFalse(legacy.root.exists())


    def test_geometric_coordinate_only_fixture_and_independently_decoded_counters(self):
        # h=4,v=4 puts the little-endian uint48 counters at cells 79 and 82.
        raw=geometric_fixture(cells={79:65535,80:65534,81:65533,82:17,83:2,84:1})
        manifest,_=parsed(raw)
        self.assertEqual(set(manifest['model']),{'schema','vocab','context','hidden','bits','scale','scene'})
        self.assertEqual([s['name'] for s in manifest['sections']],['scene.'+name for name in M._SCENE_ARRAYS])
        admitted=M.validate_model_file(raw)
        self.assertEqual(admitted['kind'],'geometric');self.assertEqual(admitted['cells'],85)
        self.assertEqual(admitted['steps'],65535+65534*65536+65533*65536**2)
        self.assertEqual(admitted['transitions'],17+2*65536+65536**2)
        saved=self.save(raw);self.assertEqual(saved['status'],'PASS',saved)
        self.assertEqual(base64.b64decode(self.store.request('model-load',saved['id'])['file']),raw)
        self.assertEqual(M.validate_model_file(geometric_fixture(clouds=1,points=85))['cells'],85)
        large=M.validate_model_file(geometric_fixture(h=64,vocab=['�']+[chr(65+i) for i in range(63)],points=550))
        self.assertEqual(large['cells'],4945);self.assertLess(large['bytes'],150*1024)

    def test_geometric_admission_rejects_shadow_parameters_capacity_and_unsafe_phases(self):
        for field in ('input','output','hiddenBias','seed','rng','steps','transitions'):
            manifest,payload=parsed(geometric_fixture());manifest['model'][field]=[] if field=='input' else 1
            with self.subTest(field=field),self.assertRaisesRegex(M.ModelStoreError,'MODEL_FIELDS_INVALID'):
                M.validate_model_file(assemble(manifest,payload))
        for field,value in [('context',3),('bits',15),('scale',2048),('hidden',65),('hidden',True),('vocab',['a','\x00'])]:
            manifest,payload=parsed(geometric_fixture());manifest['model'][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(manifest,payload))
        manifest,payload=parsed(geometric_fixture());manifest['model']['scene']['roles']={}
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_FIELDS_INVALID'):
            M.validate_model_file(assemble(manifest,payload))
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_SCENE_CAPACITY_INVALID'):
            M.validate_model_file(geometric_fixture(clouds=1,points=84))
        for offset,values,error in [(0,[0,0,.5],'RADIUS'),(0,[.75*math.cos(math.pi/65536),.75*math.sin(math.pi/65536),0],'MARGIN')]:
            manifest,payload=parsed(geometric_fixture());struct.pack_into('<fff',payload,offset,*values)
            with self.subTest(error=error),self.assertRaisesRegex(M.ModelStoreError,'MODEL_GEOMETRIC_'+error+'_INVALID'):
                M.validate_model_file(assemble(manifest,payload))
        manifest,payload=parsed(geometric_fixture());spin=next(s for s in manifest['sections'] if s['name']=='scene.pointSpin')
        struct.pack_into('<f',payload,spin['offset'],.01)
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_GEOMETRIC_POINT_SPIN_INVALID'):
            M.validate_model_file(assemble(manifest,payload))
        for slot,word,error in [(56,4,'INPUT'),(60,1025,'HIDDEN'),(68,1025,'PROBABILITY'),(72,4,'CONTROL'),(73,4,'CONTROL'),(74,5,'CONTROL')]:
            with self.subTest(slot=slot),self.assertRaisesRegex(M.ModelStoreError,'MODEL_GEOMETRIC_'+error+'_INVALID'):
                M.validate_model_file(geometric_fixture(cells={slot:word}))
        self.assertEqual(M.validate_model_file(geometric_fixture(cells={60:65535,73:65535,74:4}))['kind'],'geometric')

    def test_geometric_rehearsal_material_shares_the_coordinate_file_integrity_envelope(self):
        manifest,payload=parsed(geometric_fixture());manifest['learningState']=learning_state_fixture()
        raw=assemble(manifest,payload);summary=M.validate_model_file(raw)
        self.assertTrue(summary['hasLearningState']);self.assertLess(summary['learningStateBytes'],8192)
        result=self.geometric_checkpoint(raw);self.assertEqual(result['status'],'PASS',result)
        loaded=self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
        self.assertEqual(base64.b64decode(loaded['file']),raw)
        invalid=copy.deepcopy(manifest);invalid['learningState']['model']={}
        self.assertEqual(self.geometric_checkpoint(assemble(invalid,payload))['status'],'ERROR')
        self.assertEqual(base64.b64decode(self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)['file']),raw)

    def test_geometric_checkpoint_replaces_only_its_own_slot_with_shared_quotas(self):
        old=scene_fixture();self.assertEqual(self.checkpoint(old)['status'],'PASS')
        manual=geometric_fixture(label='Manuellt sparad');saved=self.save(manual)
        self.assertEqual(saved['status'],'PASS');legacy_path=self.root/(M.CHECKPOINT_ID+'.ggmodel')
        old_path=self.root/(saved['id']+'.ggmodel')
        with patch.object(M,'MAX_ENTRIES',3):
            for step in range(5):
                current=geometric_fixture(cells={79:step},label='Samma geometriska dator')
                response=self.geometric_checkpoint(current)
                self.assertEqual(response['status'],'PASS',response);self.assertTrue(response['checkpoint'])
                self.assertEqual(response['id'],M.GEOMETRIC_CHECKPOINT_ID)
                self.assertEqual(response['contentId'],M.validate_model_file(current)['id'])
                self.assertEqual(response['steps'],step);self.assertEqual(len(list(self.root.glob('*.ggmodel'))),3)
                self.assertEqual(legacy_path.read_bytes(),old);self.assertEqual(old_path.read_bytes(),manual)
                loaded=M.ModelStore(self.root).request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
                self.assertEqual(base64.b64decode(loaded['file']),current)
            self.assertTrue(self.geometric_checkpoint(current)['deduplicated'])
            self.assertEqual(self.save(geometric_fixture(label='Fjärde fil'))['status'],'FULL')
        listed=self.store.request('model-list');self.assertEqual(listed['status'],'PASS',listed)
        self.assertEqual({e['id'] for e in listed['entries']},{M.CHECKPOINT_ID,M.GEOMETRIC_CHECKPOINT_ID,saved['id']})
        self.assertEqual(listed['storageBytes'],len(old)+len(manual)+len(current))
        with patch.object(M,'STORE_LIMIT',listed['storageBytes']):
            larger=geometric_fixture(label='Mycket större etikett för att överskrida den fastställda kvoten')
            self.assertEqual(self.geometric_checkpoint(larger)['status'],'FULL')
            self.assertEqual(base64.b64decode(self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)['file']),current)

    def test_geometric_checkpoint_atomic_failure_and_kind_mixups_preserve_both_engines(self):
        old=scene_fixture();before=geometric_fixture(cells={79:1});after=geometric_fixture(cells={79:2})
        self.assertEqual(self.checkpoint(old)['status'],'PASS');self.assertEqual(self.geometric_checkpoint(before)['status'],'PASS')
        self.assertEqual(self.checkpoint(after)['error'],'MODEL_CHECKPOINT_KIND_INVALID')
        self.assertEqual(self.geometric_checkpoint(old)['error'],'MODEL_CHECKPOINT_KIND_INVALID')
        with patch.object(M,'atomic_replace',side_effect=OSError('owned fixture failure')):
            self.assertEqual(self.geometric_checkpoint(after)['status'],'ERROR')
        self.assertEqual((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),before)
        self.assertEqual((self.root/(M.CHECKPOINT_ID+'.ggmodel')).read_bytes(),old)
        self.assertFalse(any(M._TEMPORARY.fullmatch(p.name) for p in self.root.iterdir()))
        self.assertEqual(self.geometric_checkpoint(after)['status'],'PASS')
        for address in ('geometric-checkpoint/','../geometric-checkpoint','GEOMETRIC-CHECKPOINT'):
            self.assertEqual(self.store.request('model-load',address)['error'],'MODEL_ID_INVALID')


    def test_xyz_volume_admission_crosses_36_bit_points_and_preserves_high_counters(self):
        raw=volume_fixture(cells={0:65535,1:43690,2:21845,3:32769,79:65535,80:65534,81:65533,82:17,83:2,84:1})
        manifest,_=parsed(raw);self.assertEqual(manifest['model']['axisBits'],12)
        self.assertEqual(len(manifest['sections']),7)
        result=M.validate_model_file(raw)
        self.assertEqual(result['memoryPoints'],38);self.assertEqual(result['cells'],85)
        self.assertEqual(result['steps'],65535+65534*65536+65533*65536**2)
        self.assertEqual(result['transitions'],17+2*65536+65536**2)
        saved=self.save(raw);self.assertEqual(saved['status'],'PASS',saved)
        self.assertEqual(base64.b64decode(self.store.request('model-load',saved['id'])['file']),raw)
        self.assertEqual(M.validate_model_file(volume_fixture(clouds=1,points=38))['memoryPoints'],38)
        large=M.validate_model_file(volume_fixture(h=64,vocab=['�']+[chr(65+i) for i in range(63)],points=256))
        self.assertEqual(large['memoryPoints'],2198);self.assertEqual(large['cells'],4945)
        self.assertLess(large['bytes'],64*1024)

    def test_xyz_volume_rejects_unsafe_edges_and_checks_semantic_words_after_unwhitening(self):
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_SCENE_CAPACITY_INVALID'):
            M.validate_model_file(volume_fixture(clouds=1,points=37))
        for field,value in [('axisBits',11),('axisBits',True),('bits',12),('context',3),('scale',2048),('rng',1),('weights',[])]:
            manifest,payload=parsed(volume_fixture());manifest['model'][field]=value
            with self.subTest(field=field),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(manifest,payload))
        for position,error in [([0,0,0],'MARGIN'),([1,0,0],'BOUNDS')]:
            manifest,payload=parsed(volume_fixture());struct.pack_into('<fff',payload,0,*position)
            with self.subTest(position=position),self.assertRaisesRegex(M.ModelStoreError,'MODEL_GEOMETRIC_VOLUME_'+error+'_INVALID'):
                M.validate_model_file(assemble(manifest,payload))
        cube=[0,.250244140625,-.499755859375];maximum=max(map(abs,cube));radius=math.hypot(*cube)
        manifest,payload=parsed(volume_fixture());struct.pack_into('<fff',payload,0,*(value*maximum/radius for value in cube))
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_GEOMETRIC_VOLUME_MARGIN_INVALID'):
            M.validate_model_file(assemble(manifest,payload))
        for slot,word,error in [(56,4,'INPUT'),(60,1025,'HIDDEN'),(68,1025,'PROBABILITY'),(72,4,'CONTROL'),(73,4,'CONTROL'),(74,5,'CONTROL')]:
            with self.subTest(slot=slot),self.assertRaisesRegex(M.ModelStoreError,'MODEL_GEOMETRIC_'+error+'_INVALID'):
                M.validate_model_file(volume_fixture(cells={slot:word}))
        self.assertEqual(M.validate_model_file(volume_fixture(cells={60:65535,73:65535,74:4}))['kind'],'geometric')

    def test_xyz_volume_small_coordinate_noise_and_unused_bits_do_not_change_registers(self):
        raw=volume_fixture(cells={79:123,82:456},axis_overrides={113:4080,114:4095,215:1733})
        before=M.validate_model_file(raw);manifest,payload=parsed(raw)
        section=manifest['sections'][0]
        for index in range(section['count']):
            value=struct.unpack_from('<f',payload,index*4)[0]
            struct.pack_into('<f',payload,index*4,value+((index%3)-1)*1e-8)
        after=M.validate_model_file(assemble(manifest,payload))
        self.assertEqual((after['steps'],after['transitions']),(123,456))
        self.assertEqual(after['memoryPoints'],before['memoryPoints'])
        legacy=geometric_fixture(cells={79:123,82:456});legacy_before=M.validate_model_file(legacy)
        self.assertNotIn('axisBits',legacy_before);self.assertNotIn('memoryPoints',legacy_before)
        self.assertEqual((legacy_before['steps'],legacy_before['transitions']),(123,456))

    def test_first_xyz_checkpoint_replacement_preserves_exact_legacy_backup_and_other_files(self):
        legacy=geometric_fixture(cells={79:7},label='Gammal fasmaskin');old_id=M.validate_model_file(legacy)['id']
        previous=scene_fixture();manual=volume_fixture(label='Manuellt XYZ-minne')
        self.assertEqual(self.checkpoint(previous)['status'],'PASS');saved=self.save(manual)
        self.assertEqual(self.geometric_checkpoint(legacy)['status'],'PASS')
        paths_before={path.name:path.read_bytes() for path in self.root.glob('*.ggmodel')}
        self.assertEqual(M.ModelStore(self.root).request('model-load',M.GEOMETRIC_CHECKPOINT_ID)['status'],'PASS')
        self.assertEqual(M.ModelStore(self.root).request('model-list')['status'],'PASS')
        self.assertEqual({path.name:path.read_bytes() for path in self.root.glob('*.ggmodel')},paths_before)
        current=volume_fixture(cells={79:8});result=self.geometric_checkpoint(current)
        self.assertEqual(result['status'],'PASS',result);self.assertTrue(result['preservedPreviousModel'])
        self.assertFalse(result['backupDeduplicated']);self.assertEqual(result['backupBytes'],len(legacy))
        self.assertEqual((self.root/(old_id+'.ggmodel')).read_bytes(),legacy)
        self.assertEqual((self.root/(M.CHECKPOINT_ID+'.ggmodel')).read_bytes(),previous)
        self.assertEqual((self.root/(saved['id']+'.ggmodel')).read_bytes(),manual)
        self.assertEqual((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),current)
        for step in (9,10):
            self.assertEqual(self.geometric_checkpoint(volume_fixture(cells={79:step}))['status'],'PASS')
            self.assertEqual(len(list(self.root.glob('*.ggmodel'))),4)
            self.assertEqual((self.root/(old_id+'.ggmodel')).read_bytes(),legacy)

    def test_xyz_backup_reuses_identical_content_address_under_the_same_entry_quota(self):
        legacy=geometric_fixture(cells={79:11});saved=self.save(legacy)
        self.assertEqual(self.geometric_checkpoint(legacy)['status'],'PASS')
        with patch.object(M,'MAX_ENTRIES',2):
            result=self.geometric_checkpoint(volume_fixture(cells={79:12}))
        self.assertEqual(result['status'],'PASS',result);self.assertTrue(result['backupDeduplicated'])
        self.assertEqual(len(list(self.root.glob('*.ggmodel'))),2)
        self.assertEqual((self.root/(saved['id']+'.ggmodel')).read_bytes(),legacy)

    def test_xyz_backup_preflights_entry_peak_byte_and_free_space_budgets_without_replacement(self):
        legacy=geometric_fixture();current=volume_fixture();old_id=M.validate_model_file(legacy)['id']
        self.assertEqual(self.geometric_checkpoint(legacy)['status'],'PASS')
        peak=len(legacy)*2+len(current)
        for target,replacement in [('MAX_ENTRIES',1),('STORE_LIMIT',peak-1)]:
            with self.subTest(target=target),patch.object(M,target,replacement):
                self.assertEqual(self.geometric_checkpoint(current)['status'],'FULL')
            self.assertEqual((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),legacy)
            self.assertFalse((self.root/(old_id+'.ggmodel')).exists())
        disk=type('DiskUsage',(),{'free':len(legacy)+len(current)-1})()
        with patch.object(M.shutil,'disk_usage',return_value=disk):
            self.assertEqual(self.geometric_checkpoint(current)['status'],'FULL')
        self.assertEqual((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),legacy)
        self.assertFalse((self.root/(old_id+'.ggmodel')).exists())
        with patch.object(M,'STORE_LIMIT',peak):
            self.assertEqual(self.geometric_checkpoint(current)['status'],'PASS')

    def test_xyz_backup_failure_and_replacement_failure_leave_legacy_slot_byte_exact(self):
        legacy=geometric_fixture(cells={79:17});current=volume_fixture(cells={79:18});old_id=M.validate_model_file(legacy)['id']
        self.assertEqual(self.geometric_checkpoint(legacy)['status'],'PASS');replace=M.atomic_replace
        def fail_backup(source,target):
            if target.name==old_id+'.ggmodel':raise OSError('owned backup failure')
            return replace(source,target)
        with patch.object(M,'atomic_replace',side_effect=fail_backup):
            self.assertEqual(self.geometric_checkpoint(current)['status'],'ERROR')
        self.assertEqual((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),legacy)
        self.assertFalse((self.root/(old_id+'.ggmodel')).exists())
        # A durability error after committing the backup also aborts before
        # the mutable slot is touched. A later retry can reuse that exact file.
        with patch.object(M,'sync_directory',side_effect=OSError('owned backup durability failure')):
            self.assertEqual(self.geometric_checkpoint(current)['status'],'ERROR')
        self.assertEqual((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),legacy)
        self.assertEqual((self.root/(old_id+'.ggmodel')).read_bytes(),legacy)
        def fail_replacement(source,target):
            if target.name==M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel':raise OSError('owned replacement failure')
            return replace(source,target)
        with patch.object(M,'atomic_replace',side_effect=fail_replacement):
            self.assertEqual(self.geometric_checkpoint(current)['status'],'ERROR')
        self.assertEqual((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),legacy)
        self.assertEqual((self.root/(old_id+'.ggmodel')).read_bytes(),legacy)
        self.assertFalse(any(M._TEMPORARY.fullmatch(path.name) for path in self.root.iterdir()))
        retried=self.geometric_checkpoint(current)
        self.assertEqual(retried['status'],'PASS',retried);self.assertTrue(retried['backupDeduplicated'])

    def test_xyz_first_replacement_writers_serialize_one_exact_legacy_backup(self):
        legacy=geometric_fixture(cells={79:21});old_id=M.validate_model_file(legacy)['id']
        self.assertEqual(self.geometric_checkpoint(legacy)['status'],'PASS')
        candidates=[volume_fixture(cells={79:step}) for step in (22,23)];results=[]
        def write(raw):
            results.append(self.geometric_checkpoint(raw,M.ModelStore(self.root)))
        threads=[threading.Thread(target=write,args=(raw,)) for raw in candidates]
        for thread in threads:thread.start()
        for thread in threads:thread.join(5);self.assertFalse(thread.is_alive())
        self.assertEqual(len(results),2);self.assertTrue(all(result['status']=='PASS' for result in results),results)
        self.assertEqual(sum(bool(result.get('preservedPreviousModel')) for result in results),1)
        self.assertEqual((self.root/(old_id+'.ggmodel')).read_bytes(),legacy)
        self.assertIn((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),candidates)
        self.assertEqual(len(list(self.root.glob('*.ggmodel'))),2)
        self.assertFalse(any(M._TEMPORARY.fullmatch(path.name) for path in self.root.iterdir()))

    def test_xyz_processor_snapshot_decodes_full_little_endian_state_without_executing_ram(self):
        base=85;retired=65533+65534*65536+65535*65536**2
        raw=machine_fixture(cells={79:17,82:68,base+2:0xcdef,base+3:0x89ab,
            base+64:65532,base+65:65535,base+66:4,base+67:65535,base+68:65535,
            base+69:65533,base+70:65534,base+71:65535,base+72:65535,base+73:65535})
        summary=M.validate_model_file(raw);manifest,payload=parsed(raw)
        self.assertEqual(len(manifest['sections']),7)
        self.assertEqual(summary['cells'],285);self.assertEqual(summary['memoryPoints'],127)
        self.assertEqual((summary['steps'],summary['transitions']),(17,68))
        self.assertEqual(summary['processor'],{'ramBytes':256,'pc':2**32-4,'trapCode':4,'retired':retired})
        saved=self.geometric_checkpoint(raw);self.assertEqual(saved['status'],'PASS',saved)
        self.assertEqual(saved['processor'],summary['processor'])
        loaded=M.ModelStore(self.root).request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
        self.assertEqual(base64.b64decode(loaded['file']),raw)
        self.assertEqual(loaded['processor'],summary['processor'])
        # RAM's unsupported all-ones opcode is admitted as literal data. The
        # store does not execute it, increment counters or infer machine output.
        self.assertEqual(self.store.request('model-list')['entries'][0]['processor'],summary['processor'])

    def test_xyz_processor_descriptor_capacity_and_control_cells_are_checked_independently(self):
        raw=machine_fixture();manifest,payload=parsed(raw)
        for descriptor in [None,{},[],{'schema':M.PROCESSOR,'ramBytes':True},
                           {'schema':M.PROCESSOR,'ramBytes':255},{'schema':M.PROCESSOR,'ramBytes':258},
                           {'schema':M.PROCESSOR,'ramBytes':8196},{'schema':'unknown','ramBytes':256},
                           {'schema':M.PROCESSOR,'ramBytes':256,'registers':[]}]:
            invalid=copy.deepcopy(manifest);invalid['model']['machine']=descriptor
            with self.subTest(descriptor=descriptor),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(invalid,payload))
        for field,value in [('axisBits',11),('registers',[]),('pc',0),('ram',[]),('schema',M.GEOMETRIC_VOLUME)]:
            invalid=copy.deepcopy(manifest);invalid['model'][field]=value
            with self.subTest(field=field),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(invalid,payload))
        for slot,value,error in [(85,1,'X0'),(86,1,'X0'),(151,10,'TRAP')]:
            with self.subTest(slot=slot),self.assertRaisesRegex(M.ModelStoreError,'MODEL_PROCESSOR_'+error+'_INVALID'):
                M.validate_model_file(machine_fixture(cells={slot:value}))
        # PC can encode a faulting address before FETCH or after a trap; file
        # admission must not execute it or reject those architectural states.
        self.assertEqual(M.validate_model_file(machine_fixture(cells={149:2}))['processor']['pc'],2)
        self.assertEqual(M.validate_model_file(machine_fixture(cells={149:2,151:3}))['processor']['pc'],2)
        self.assertEqual(M.validate_model_file(machine_fixture(cells={150:1,151:4}))['processor']['pc'],65536)
        self.assertEqual(M.validate_model_file(machine_fixture(clouds=1,points=127))['memoryPoints'],127)
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_SCENE_CAPACITY_INVALID'):
            M.validate_model_file(machine_fixture(clouds=1,points=126))
        large=M.validate_model_file(machine_fixture(h=64,vocab=['�']+[chr(65+i) for i in range(63)],ram_bytes=8192,points=480))
        self.assertEqual(large['cells'],4945+72+4096);self.assertEqual(large['processor']['ramBytes'],8192)
        self.assertLess(large['bytes'],M.MAX_MODEL_FILE_BYTES)

    def test_first_processor_checkpoint_archives_prior_phase_or_volume_model_once(self):
        for old in (geometric_fixture(cells={79:23}),volume_fixture(cells={79:23})):
            with self.subTest(schema=parsed(old)[0]['model']['schema']):
                target=M.ModelStore(self.budget.path/('cpu-'+str(len(old))))
                self.assertEqual(self.geometric_checkpoint(old,target)['status'],'PASS')
                old_id=M.validate_model_file(old)['id'];raw=machine_fixture(cells={79:23})
                before={p.name:p.read_bytes() for p in target.root.glob('*.ggmodel')}
                self.assertEqual(target.request('model-list')['status'],'PASS')
                self.assertEqual({p.name:p.read_bytes() for p in target.root.glob('*.ggmodel')},before)
                saved=self.geometric_checkpoint(raw,target);self.assertEqual(saved['status'],'PASS',saved)
                self.assertTrue(saved['preservedPreviousModel']);self.assertEqual(saved['backupBytes'],len(old))
                self.assertEqual((target.root/(old_id+'.ggmodel')).read_bytes(),old)
                self.assertEqual((target.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),raw)
                for retired in (1,2):
                    result=self.geometric_checkpoint(machine_fixture(cells={79:23,154:retired}),target)
                    self.assertEqual(result['status'],'PASS');self.assertNotIn('preservedPreviousModel',result)
                    self.assertEqual((target.root/(old_id+'.ggmodel')).read_bytes(),old)
                    self.assertEqual(len(list(target.root.glob('*.ggmodel'))),2)

    def test_processor_upgrade_preflight_and_atomic_failure_preserve_previous_model(self):
        previous=volume_fixture(cells={79:29});current=machine_fixture(cells={79:29})
        self.assertEqual(self.geometric_checkpoint(previous)['status'],'PASS');old_id=M.validate_model_file(previous)['id']
        with patch.object(M,'MAX_ENTRIES',1):
            self.assertEqual(self.geometric_checkpoint(current)['status'],'FULL')
        self.assertEqual((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),previous)
        self.assertFalse((self.root/(old_id+'.ggmodel')).exists())
        replace=M.atomic_replace
        def fail_replacement(source,target):
            if target.name==M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel':raise OSError('owned v3 replacement failure')
            return replace(source,target)
        with patch.object(M,'atomic_replace',side_effect=fail_replacement):
            self.assertEqual(self.geometric_checkpoint(current)['status'],'ERROR')
        self.assertEqual((self.root/(old_id+'.ggmodel')).read_bytes(),previous)
        self.assertEqual((self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes(),previous)
        self.assertFalse(any(M._TEMPORARY.fullmatch(p.name) for p in self.root.iterdir()))
        result=self.geometric_checkpoint(current);self.assertEqual(result['status'],'PASS',result)
        self.assertTrue(result['backupDeduplicated'])

    def test_dynamic_context_observes_last_input_hidden_counters_and_processor_at_real_offsets(self):
        for k in (4,8,16):
            h=8;v=4;input_start=h*(2*k)+h+v*h+v
            neural=h*(v+2*k+2)+3*v+k+13
            cells={input_start+k-1:3,input_start+k:65536-1024,neural-6:17,neural-3:68,
                   neural+20:7,neural+64:4,neural+69:23,neural+72:0xffff}
            raw=machine_fixture(h=h,k=k,points=128,cells=cells)
            summary=M.validate_model_file(raw)
            self.assertEqual((summary['context'],summary['hidden'],summary['cells']),(k,h,neural+200))
            self.assertEqual((summary['steps'],summary['transitions']),(17,68))
            self.assertEqual(summary['processor'],{'ramBytes':256,'pc':4,'trapCode':0,'retired':23})
            model,arrays=PrimaryVolumeVectorTests.parts(raw)
            self.assertEqual(M._geometric_volume_cells_scalar(model,arrays),M._geometric_volume_cells_vector(model,arrays))
            for slot,value,error in ((input_start+k-1,4,'INPUT'),(input_start+k,1025,'HIDDEN'),
                                     (input_start+k+h+v,1025,'PROBABILITY'),(neural+1,1,'PROCESSOR_X0')):
                with self.subTest(context=k,slot=slot),self.assertRaisesRegex(M.ModelStoreError,error):
                    M.validate_model_file(machine_fixture(h=h,k=k,points=128,cells={slot:value}))
            saved=self.geometric_checkpoint(raw);self.assertEqual(saved['status'],'PASS',saved)
            self.assertEqual(base64.b64decode(self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)['file']),raw)

    def test_dynamic_layout_capacity_maximums_and_legacy_language_guards_remain_bounded(self):
        # k16/h4/v4 has193 words and needs86 XYZ points. The previous k4
        # fixture still has85 words and needs38 points.
        self.assertEqual(M.validate_model_file(volume_fixture(clouds=1,points=38))['cells'],85)
        self.assertEqual(M.validate_model_file(volume_fixture(k=16,clouds=1,points=86))['cells'],193)
        with self.assertRaisesRegex(M.ModelStoreError,'CAPACITY'):
            M.validate_model_file(volume_fixture(k=16,clouds=1,points=85))
        vocab=['�']+[chr(65+i) for i in range(63)]
        largest=machine_fixture(h=128,k=16,vocab=vocab,ram_bytes=8192,points=837)
        summary=M.validate_model_file(largest)
        self.assertEqual((summary['cells'],summary['memoryPoints']),(16933,7526))
        self.assertLess(summary['bytes'],M.MAX_LEGACY_MODEL_FILE_BYTES)
        with self.assertRaisesRegex(M.ModelStoreError,'CAPACITY'):
            M.validate_model_file(machine_fixture(h=128,k=16,vocab=vocab,ram_bytes=8192,points=836))
        for field,value in (('context',3),('context',17),('context',True),('hidden',129),('hidden',True),
                            ('features',32),('optimizer',{})):
            manifest,payload=parsed(largest);manifest['model'][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(manifest,payload))
        with self.assertRaisesRegex(M.ModelStoreError,'INTEGER'):
            M.validate_model_file(volume_fixture(k=16,points=911))
        for field,value in (('context',5),('hidden',65)):
            manifest,payload=parsed(geometric_fixture());manifest['model'][field]=value
            with self.subTest(legacy_field=field),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(assemble(manifest,payload))
        self.assertEqual(M.validate_model_file(binary_fixture('language',h=1024,k=8))['hidden'],1024)
        with self.assertRaises(M.ModelStoreError):
            M.validate_model_file(binary_fixture('language',k=9))

    def test_variable_rehearsal_rows_keep_legacy_state_and_exact_eight_kibibyte_budget(self):
        manifest,payload=parsed(volume_fixture(k=16,points=32));old=learning_state_fixture()
        state=copy.deepcopy(old)
        for k in (8,16):
            state['materials'].append({'kind':'rows','value':json.dumps({'input':['a']*k,'target':'b'},separators=(',',':'))})
        manifest['learningState']=state;raw=assemble(manifest,payload)
        saved=self.geometric_checkpoint(raw);self.assertEqual(saved['status'],'PASS',saved)
        loaded=base64.b64decode(M.ModelStore(self.root).request('model-load',M.GEOMETRIC_CHECKPOINT_ID)['file'])
        self.assertEqual(parsed(loaded)[0]['learningState'],state)
        self.assertEqual(state['materials'][:len(old['materials'])],old['materials'])
        for size in (3,17):
            invalid=copy.deepcopy(state)
            invalid['materials']=[{'kind':'rows','value':json.dumps({'input':['a']*size,'target':'b'})}]
            manifest['learningState']=invalid
            with self.subTest(size=size),self.assertRaisesRegex(M.ModelStoreError,'ROW_INVALID'):
                M.validate_model_file(assemble(manifest,payload))
        bounded={'schema':'gg.cloud-omni.session.v1','revision':0,'materials':[
            {'kind':'text','value':'x'*4096},{'kind':'text','value':'y'}]}
        bounded['materials'][1]['value']+='y'*(8192-len(M._canonical(bounded)))
        manifest['learningState']=bounded
        self.assertEqual(M.validate_model_file(assemble(manifest,payload))['learningStateBytes'],8192)
        bounded['materials'][1]['value']+='y'
        with self.assertRaisesRegex(M.ModelStoreError,'LEARNING_STATE_TOO_LARGE'):
            M.validate_model_file(assemble(manifest,payload))
        self.assertEqual(M.MAX_LEARNING_STATE_BYTES,8192)


@unittest.skipUnless(NODE,'Installed Node required for cross-runtime checkpoints')
class DynamicContextCodecTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)

    def tearDown(self):
        self.budget.check_budget()

    def run_js(self,source):
        harness=r"""
import assert from 'node:assert/strict';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as Codec from './qml/components/engine/RelationCloudModelCodec.js';
import * as Geo from './qml/components/engine/RelationCloudGeometry.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
function installation(){return S.captureScene(Geo.createGeometry(cloud({clouds:9,pointsPerCloud:64,layout:'central',distribution:'volume'}),{normalize:true}),.2);}
const split={count:2,context:16,contexts:Uint16Array.from({length:32},(_,i)=>i%4),targets:Uint16Array.of(0,1)};
const data={vocab:['a','b','c','d'],context:16,train:split,validation:split};
const options={steps:2,budgetMs:15000,validationExecution:'sequential'};
"""
        env=dict(os.environ,TEMP=str(self.budget.path),TMP=str(self.budget.path))
        result=subprocess.run([NODE,'--input-type=module'],input=harness+source,cwd=PROJECT,env=env,
            capture_output=True,text=True,encoding='utf-8',timeout=50)
        self.budget.check_budget();self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_owned_doom_returns_are_copied_before_async_codec_and_survive_native_admission(self):
        state=learning_state_fixture()
        owned={'kind':'rows','owner':'doom-policy-v1','returns':[.5,1000000],
               'value':'\n'.join(json.dumps(row,separators=(',',':')) for row in [
                   {'input':['d','o',*('a'*14)],'target':'p'},
                   {'input':['d','a',*('b'*14)],'target':'j'}])}
        state['materials'].append(owned)
        manifest,payload=parsed(volume_fixture(k=16,points=64))
        manifest['learningState']=copy.deepcopy(state)
        raw=assemble(manifest,payload)
        M.validate_model_file(raw)
        result=self.run_js(r"""
const wire=WIRE,loaded=await Codec.unpackModel(wire),expected=structuredClone(loaded.learningState),
 promise=Codec.packModel(loaded.model,{label:loaded.label,learningState:loaded.learningState});
loaded.learningState.materials.at(-1).returns[0]=999;
const packed=await promise;
assert.deepEqual(packed.learningState,expected,'packing owns nested returns before its first await');
assert.equal(packed.base64,wire);
const restored=await Codec.unpackModel(packed.base64);packed.learningState.materials.at(-1).returns[1]=1;
assert.deepEqual(restored.learningState,expected,'unpacking owns independent return arrays');
console.log(JSON.stringify({file:packed.base64,state:restored.learningState}));
""".replace('WIRE',json.dumps(base64.b64encode(raw).decode('ascii'))))
        self.assertEqual(result['state'],state)
        restored=base64.b64decode(result['file'])
        self.assertEqual(M.validate_model_file(restored)['learningStateBytes'],len(M._canonical(state)))
        self.assertEqual(restored,raw)

    def test_literal_old_and_maximum_dynamic_files_reencode_byte_exact_in_js(self):
        from tests.test_game_engine_cloud_guest_codec import guest_fixture
        vocab=['�']+[chr(65+i) for i in range(63)]
        fixtures=[geometric_fixture(cells={79:19}),volume_fixture(cells={79:23}),
                  machine_fixture(cells={79:29,85+69:7}),guest_fixture(cells={79:31}),
                  volume_fixture(h=128,k=16,vocab=vocab,points=631),
                  machine_fixture(h=128,k=16,vocab=vocab,ram_bytes=8192,points=837)]
        state=learning_state_fixture()
        state['materials'].append({'kind':'rows','value':json.dumps({'input':['a']*16,'target':'b'},separators=(',',':'))})
        for index in (0,4):
            manifest,payload=parsed(fixtures[index]);manifest['learningState']=copy.deepcopy(state)
            fixtures[index]=assemble(manifest,payload)
        wires=[base64.b64encode(raw).decode() for raw in fixtures]
        for raw in fixtures:
            M.validate_model_file(raw)
        result=self.run_js(r"""
const files=WIRES,results=[];
for(const wire of files){
 const loaded=await Codec.unpackModel(wire),state=C.inspect(loaded.model);
 const packed=await Codec.packModel(loaded.model,{label:loaded.label,learningState:loaded.learningState});
 assert.equal(packed.base64,wire,'literal native file must retain every old/new coordinate and metadata byte');
 if(loaded.learningState){assert.equal(loaded.learningState.materials.at(-1).kind,'rows');assert.equal(JSON.parse(loaded.learningState.materials.at(-1).value).input.length,16);}
 results.push({context:loaded.model.context,hidden:loaded.model.hidden,steps:state.steps,cells:state.words.length});
}
console.log(JSON.stringify(results));
""".replace('WIRES',json.dumps(wires)))
        self.assertEqual([row['steps'] for row in result[:4]],[19,23,29,31])
        self.assertEqual([row['cells'] for row in result],[85,85,285,285,12765,16933])
        self.assertEqual([(row['context'],row['hidden']) for row in result[-2:]],[(16,128),(16,128)])

    def test_real_learning_and_processor_state_survive_js_native_js_resume(self):
        state=learning_state_fixture()
        state['materials'].append({'kind':'rows','value':json.dumps({'input':['a']*16,'target':'b'},separators=(',',':'))})
        results=self.run_js(r"""
const learningState=STATE,base=C.createModel(installation(),data.vocab,{hidden:8,context:16,seed:42});
const trained=await C.trainAsync(base,data,options);assert.equal(trained.status,'PASS');assert.equal(trained.updates,2);
const program=Uint32Array.of(0x00700513,0x00150593,0x00100073),
 cpu=await C.runProcessorAsync(C.attachProgram(trained.model,program,{ramBytes:256}),{instructions:1,budgetMs:15000}),
 guest=await C.runProcessorAsync(C.attachGuest(trained.model,new Uint8Array(program.buffer.slice(0)),{ramBytes:8192,entry:4096}),{instructions:1,budgetMs:15000});
const results=[];
for(const [name,model] of [['xyz',trained.model],['cpu',cpu.model],['guest',guest.model]]){
 if(name!=='xyz'){assert.equal(C.inspectProcessor(model).retired,1);assert.equal(C.inspectProcessor(model).registers[10],7);}
 const packed=await Codec.packModel(model,{label:name,learningState});
 const continued=await C.trainAsync(model,data,options);assert.equal(continued.status,'PASS');assert.equal(continued.updates,2);
 const final=name==='xyz'?continued.model:(await C.runProcessorAsync(continued.model,{instructions:8,budgetMs:15000})).model;
 if(name!=='xyz'){assert.equal(C.inspectProcessor(final).registers[11],8);assert.equal(C.inspectProcessor(final).trapCode,1);}
 const expected=await Codec.packModel(final,{label:name,learningState});
 results.push({name,file:packed.base64,expected:expected.base64,steps:C.inspect(model).steps,cells:C.inspect(model).words.length});
}
console.log(JSON.stringify(results));
""".replace('STATE',json.dumps(state,ensure_ascii=True)))
        for result in results:
            store=M.ModelStore(self.budget.path/result['name']);raw=base64.b64decode(result['file'])
            summary=M.validate_model_file(raw)
            self.assertEqual((summary['context'],summary['hidden'],summary['steps']),(16,8,2))
            self.assertEqual(summary['cells'],result['cells'])
            self.assertTrue(summary['hasLearningState'])
            if result['name']!='xyz':
                self.assertEqual(summary['processor']['retired'],1)
                self.assertEqual(summary['processor']['trapCode'],0)
            saved=store.request('model-geometric-checkpoint',json.dumps({'file':result['file']}))
            self.assertEqual(saved['status'],'PASS',saved)
            loaded=M.ModelStore(store.root).request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(loaded['file'],result['file'])
            self.assertEqual(parsed(base64.b64decode(loaded['file']))[0]['learningState'],state)
            result['file']=loaded['file']
        self.run_js(r"""
for(const row of ROWS){
 const loaded=await Codec.unpackModel(row.file),original=await Codec.packModel(loaded.model,{label:loaded.label,learningState:loaded.learningState});
 assert.equal(original.base64,row.file);
 const continued=await C.trainAsync(loaded.model,data,options);assert.equal(continued.status,'PASS');assert.equal(continued.updates,2);
 const final=row.name==='xyz'?continued.model:(await C.runProcessorAsync(continued.model,{instructions:8,budgetMs:15000})).model;
 const packed=await Codec.packModel(final,{label:loaded.label,learningState:loaded.learningState});
 assert.equal(packed.base64,row.expected,'native reload must resume learning/CPU with identical state and RAM');
 assert.equal(C.inspect(final).steps,4);
}
""".replace('ROWS',json.dumps(results)))

    def test_native_and_js_both_reject_extended_layout_and_learning_state_corruption(self):
        cases=[volume_fixture(k=16,clouds=1,points=85),volume_fixture(k=16,points=32,cells={167:4}),
               machine_fixture(k=16,points=64,cells={193:1}),volume_fixture(k=16,points=911)]
        for field,value in (('context',17),('context',True),('hidden',129),('features',32)):
            manifest,payload=parsed(volume_fixture(k=16,points=32));manifest['model'][field]=value
            cases.append(assemble(manifest,payload))
        for field,value in (('context',5),('hidden',65)):
            manifest,payload=parsed(geometric_fixture());manifest['model'][field]=value
            cases.append(assemble(manifest,payload))
        manifest,payload=parsed(volume_fixture(k=16,points=32))
        manifest['learningState']={'schema':'gg.cloud-omni.session.v1','revision':0,'materials':[
            {'kind':'rows','value':json.dumps({'input':['a']*17,'target':'b'})}]}
        cases.append(assemble(manifest,payload))
        for raw in cases:
            with self.assertRaises(M.ModelStoreError):
                M.validate_model_file(raw)
        self.run_js(r"""
for(const wire of WIRES)await assert.rejects(Codec.unpackModel(wire));
""".replace('WIRES',json.dumps([base64.b64encode(raw).decode() for raw in cases])))


class PrimaryVolumeVectorTests(unittest.TestCase):
    @staticmethod
    def parts(raw):
        manifest,payload=parsed(raw)
        arrays={section['name'][6:]:list(struct.unpack_from('<'+str(section['count'])+'f',payload,section['offset']))
                for section in manifest['sections'] if section['name'].startswith('scene.')}
        return manifest['model'],arrays

    @staticmethod
    def outcome(function,model,arrays):
        try:
            return ('PASS',function(model,arrays))
        except M.ModelStoreError as error:
            return ('ERROR',str(error))

    def test_primary_vector_matches_every_word_under_rotations_noise_and_logical_remapping(self):
        rng=random.Random(827311);f32=lambda value:struct.unpack('<f',struct.pack('<f',value))[0]
        for sample in range(24):
            clouds,points=[(1,64),(2,48),(9,16)][sample%3]
            cells={index:rng.randrange(65536) for index in range(56)}
            cells.update({index:rng.randrange(65536) for index in range(75,85)})
            model,arrays=self.parts(volume_fixture(clouds=clouds,points=points,cells=cells,time=[0,.375,1031.25][sample%3]))
            for cloud in range(clouds):
                x,y,z=[rng.uniform(-math.pi,math.pi) for _ in range(3)]
                cx,sx,cy,sy,cz,sz=math.cos(x),math.sin(x),math.cos(y),math.sin(y),math.cos(z),math.sin(z)
                arrays['frames'][cloud*9:cloud*9+9]=list(map(f32,[cz*cy,sz*cy,-sy,cz*sy*sx-sz*cx,sz*sy*sx+cz*cx,cy*sx,
                    cz*sy*cx+sz*sx,sz*sy*cx-cz*sx,cy*cx]))
                arrays['cloudSpin'][cloud*3:cloud*3+3]=[f32(rng.uniform(-.4,.4)) for _ in range(3)]
                if cloud!=clouds-1:
                    arrays['centers'][cloud*3:cloud*3+3]=[f32(rng.uniform(-.75,.75)) for _ in range(3)]
                    arrays['cloudOrbit'][cloud*3:cloud*3+3]=[f32(rng.uniform(-.3,.3)) for _ in range(3)]
            arrays['localPositions']=[f32(value+rng.uniform(-1e-8,1e-8)) for value in arrays['localPositions']]
            before=copy.deepcopy(arrays)
            with patch.object(M,'_geometric_volume_summary',side_effect=lambda m,words:words):
                scalar=M._geometric_volume_cells_scalar(model,arrays)
                vector=M._geometric_volume_cells_vector(model,arrays)
            self.assertEqual(vector,scalar);self.assertEqual(vector,[cells.get(index,0) for index in range(85)])
            self.assertTrue(all(type(word) is int for word in vector));self.assertEqual(arrays,before)

    def test_primary_vector_preserves_semantics_cpu_guest_descriptors_and_error_order(self):
        from tests.test_game_engine_cloud_guest_codec import guest_fixture
        raw_cases=[volume_fixture(points=32,cells={79:65535,80:65534,81:65533,82:17,83:2,84:1}),
            machine_fixture(points=32,cells={85+64:65535,85+65:65535,85+69:65535,85+70:65535,85+71:65535}),
            guest_fixture(devices={68:1,70:4096,72:4,73:2,74:4,76:1,80:8192-768})]
        raw_cases.extend(volume_fixture(points=32,cells={index:value}) for index,value in [(56,4),(60,1025),(68,1025),(72,4),(74,5)])
        raw_cases.extend([machine_fixture(points=32,cells={85:1}),machine_fixture(points=32,cells={85+66:10}),
                          guest_fixture(devices={68:1,72:4,73:2,74:4,76:1,80:8192-767})])
        for raw in raw_cases:
            model,arrays=self.parts(raw)
            scalar=self.outcome(M._geometric_volume_cells_scalar,model,arrays)
            self.assertEqual(self.outcome(M._geometric_volume_cells,model,arrays),scalar)
            if scalar[0]=='PASS':json.dumps(scalar[1])
        model,arrays=self.parts(volume_fixture(points=32));arrays['localPositions'][:3]=[0,0,0]
        arrays['frames'][9:18]=[0]*9
        self.assertEqual(self.outcome(M._geometric_volume_cells,model,arrays),
                         self.outcome(M._geometric_volume_cells_scalar,model,arrays))

    def test_primary_vector_boundary_guard_falls_back_without_rejecting_scalar_admissible_cells(self):
        model,arrays=self.parts(volume_fixture(clouds=1,points=64))
        f32=lambda value:struct.unpack('<f',struct.pack('<f',value))[0]
        def place(value):
            cube=[value,.250244140625,-.499755859375];radius=math.hypot(*cube);maximum=max(map(abs,cube))
            arrays['localPositions'][:3]=[f32(part*maximum/radius) for part in cube]
        low=0.;high=.00001
        for _ in range(64):
            middle=(low+high)/2;place(middle)
            if self.outcome(M._geometric_volume_cells_scalar,model,arrays)[0]=='PASS':high=middle
            else:low=middle
        place(high);expected=M._geometric_volume_cells_scalar(model,arrays)
        with patch.object(M,'_geometric_volume_cells_scalar',wraps=M._geometric_volume_cells_scalar) as oracle:
            self.assertEqual(M._geometric_volume_cells(model,arrays),expected);self.assertGreater(oracle.call_count,0)
        for value in [0,-1e-8,1e-8,-1e-6,1e-6,high]:
            place(value);self.assertEqual(self.outcome(M._geometric_volume_cells,model,arrays),
                                         self.outcome(M._geometric_volume_cells_scalar,model,arrays))

    def test_primary_vector_has_owned_numpy_policy_and_literal_tiny_or_unavailable_fallback(self):
        model,arrays=self.parts(volume_fixture(points=32));expected=M._geometric_volume_cells_scalar(model,arrays)
        with M.np.errstate(all='raise'):
            self.assertEqual(M._geometric_volume_cells(model,arrays),expected)
        with patch.object(M,'np',None):
            self.assertEqual(M._geometric_volume_cells(model,arrays),expected)
        tiny,tiny_arrays=self.parts(volume_fixture(clouds=1,points=38))
        with patch.object(M,'_geometric_volume_cells_vector',side_effect=AssertionError('Tiny fixture used vector path')):
            self.assertEqual(M._geometric_volume_cells(tiny,tiny_arrays),M._geometric_volume_cells_scalar(tiny,tiny_arrays))


class GeometricCheckpointWitnessTests(unittest.TestCase):
    setUp=ModelStoreTests.setUp
    tearDown=ModelStoreTests.tearDown
    geometric_checkpoint=ModelStoreTests.geometric_checkpoint

    @staticmethod
    def wire(*,steps=1,ffn=8,label='Current',pages=(0,1),values=None,files_values=None):
        # Compose existing independent literal sections; no production writer
        # or validator constructs these data or their geometric coefficients.
        from tests.test_game_engine_cloud_tensor_codec import tensor_fixture
        from tests.test_game_engine_cloud_guest_codec import files_fixture
        manifest,payload=parsed(tensor_fixture(rows=1,columns=4001,pages=pages,values=values))
        files,file_payload=parsed(files_fixture(pages=(3584,),values=files_values))
        original={section['name']:(section,payload[section['offset']:section['offset']+section['bytes']])
                  for section in manifest['sections']}
        original.update({section['name']:(section,file_payload[section['offset']:section['offset']+section['bytes']])
                         for section in files['sections'] if section['name'].startswith('files.')})
        names=[section['name'] for section in manifest['sections'] if section['name'].startswith('scene.')]
        names+=['files.pageIndices','files.pagePositions','tensor.memory.pageIndices','tensor.memory.pageCells']
        manifest['model']['files']=files['model']['files']
        manifest['model']['language']=dict(schema=M.CAUSAL_LANGUAGE,width=8,layers=1,heads=2,ffn=ffn,
                                         context=8,offset=128,seed=42,steps=steps,
                                         knowledgeAnchors={name:3.1 for name in M.CAUSAL_KNOWLEDGE_DOMAINS})
        manifest['label']=label
        payload=bytearray();manifest['sections']=[]
        for name in names:
            section,part=original[name]
            manifest['sections'].append({**section,'offset':len(payload)})
            payload.extend(part)
        return assemble(manifest,payload)

    def target(self):
        return self.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')

    @staticmethod
    def tracked_reads(observer):
        original=M.os.fdopen
        class TrackedStream:
            def __init__(self,stream):self.stream=stream
            def __enter__(self):self.stream.__enter__();return self
            def __exit__(self,*args):return self.stream.__exit__(*args)
            def fileno(self):return self.stream.fileno()
            def read(self,size):return observer(self.stream,size)
        return patch.object(M.os,'fdopen',side_effect=lambda *args,**kwargs:TrackedStream(original(*args,**kwargs)))

    def test_stored_read_bounds_allocation_by_full_file_extent_and_keeps_the_hard_cap_sentinel(self):
        raw=self.wire();self.assertEqual(self.geometric_checkpoint(raw)['status'],'PASS')
        sizes=[]
        def observe(stream,size):sizes.append(size);return stream.read(size)
        with self.tracked_reads(observe):
            retained,_=self.store._read_raw(M.GEOMETRIC_CHECKPOINT_ID)
        self.assertEqual(retained,raw);self.assertEqual(sizes,[len(raw)+1])
        sizes.clear()
        with patch.object(M,'MAX_GUEST_MODEL_FILE_BYTES',128),self.tracked_reads(observe):
            retained,_=self.store._read_raw(M.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(retained,raw[:129])
            self.assertEqual(self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID),
                             {'status':'ERROR','error':'MODEL_FILE_SIZE_INVALID'})
        self.assertEqual(sizes,[129,129],'Oversized files retain the original limit plus one-byte rejection sentinel')
        self.target().write_bytes(b'');sizes.clear()
        with self.tracked_reads(observe):
            self.assertEqual(self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID),
                             {'status':'ERROR','error':'MODEL_FILE_SIZE_INVALID'})
        self.assertEqual(sizes,[1],'A malformed empty file keeps its original size diagnostic')

    def test_short_reads_and_inaccurate_size_reports_never_hide_unread_file_bytes(self):
        raw=self.wire();self.assertEqual(self.geometric_checkpoint(raw)['status'],'PASS')
        with self.tracked_reads(lambda stream,size:stream.read(size)[:-1]):
            with self.assertRaisesRegex(M.ModelStoreError,'MODEL_STORED_FILE_CHANGED'):
                self.store._read_raw(M.GEOMETRIC_CHECKPOINT_ID)
        original=M.os.fstat
        for reported in (len(raw)-8,len(raw)+8):
            def observed(fd):
                actual=original(fd)
                return SimpleNamespace(**{key:getattr(actual,key) for key in
                    ('st_mode','st_dev','st_ino','st_nlink','st_mtime_ns','st_ctime_ns')},
                    st_file_attributes=getattr(actual,'st_file_attributes',0),st_size=reported)
            with self.subTest(reported=reported),patch.object(M.os,'fstat',side_effect=observed):
                with self.assertRaisesRegex(M.ModelStoreError,'MODEL_STORED_FILE_CHANGED'):
                    self.store._read_raw(M.GEOMETRIC_CHECKPOINT_ID)
        self.assertEqual(self.target().read_bytes(),raw)

    def test_growth_or_truncation_during_a_bounded_read_retains_fd_identity_rejection(self):
        raw=self.wire();self.assertEqual(self.geometric_checkpoint(raw)['status'],'PASS')
        for changed in (raw+b'growth',raw[:-7]):
            self.target().write_bytes(raw)
            def mutate(stream,size):
                self.target().write_bytes(changed)
                return stream.read(size)
            with self.subTest(length=len(changed)),self.tracked_reads(mutate):
                with self.assertRaisesRegex(M.ModelStoreError,'MODEL_STORED_FILE_CHANGED'):
                    self.store._read_raw(M.GEOMETRIC_CHECKPOINT_ID)
        self.assertEqual(list(self.root.glob('.model-save-*.tmp')),[])

    def test_new_causal_metadata_reuses_exact_scene_archive_and_observes_every_new_tensor_page(self):
        first=self.wire();second=self.wire(steps=300,ffn=10,label='Longer changed label',values={64:0x1234,1024:0x8001})
        expected=M.validate_model_file(second)
        self.assertNotEqual(struct.unpack_from('<I',first,12)[0],struct.unpack_from('<I',second,12)[0])
        self.assertEqual(self.geometric_checkpoint(first)['status'],'PASS')
        with (patch.object(M,'validate_model_file',wraps=M.validate_model_file) as full,
              patch.object(M,'_geometric_volume_cells',side_effect=AssertionError('Unchanged primary was observed again')),
              patch.object(M,'_guest_page_coordinates',wraps=M._guest_page_coordinates) as coordinates,
              patch.object(self.store,'_read_raw',wraps=self.store._read_raw) as reads):
            saved=self.geometric_checkpoint(second)
        self.assertEqual(saved,{'status':'PASS',**{**expected,'id':M.GEOMETRIC_CHECKPOINT_ID},
                               'contentId':expected['id'],'checkpoint':True,'deduplicated':False,
                               'recoveredTemporaryBytes':0,'recoveredTemporaryFiles':0})
        self.assertEqual(full.call_count,0,'New envelope and tensor admission reuse exact proven unchanged sections')
        self.assertEqual(coordinates.call_count,1)
        args,kwargs=coordinates.call_args
        self.assertEqual(args[3],[0,1]);self.assertTrue(kwargs['packed_cells'])
        self.assertEqual(set(args[1]),{'centers','frames','cloudSpin','cloudOrbit'})
        self.assertEqual(reads.call_count,3,'Inventory, precommit full reread and postcommit confirmation remain')
        self.assertEqual(self.target().read_bytes(),second)
        self.assertEqual(self.store._checkpoint_witness[0],second)
        self.assertEqual(saved['languageSteps'],300);self.assertEqual(saved['languageParameters'],expected['languageParameters'])

    def test_equal_checkpoint_and_public_load_return_detached_summaries_after_fresh_reads(self):
        raw=self.wire();self.assertEqual(self.geometric_checkpoint(raw)['status'],'PASS')
        with (patch.object(M,'validate_model_file',side_effect=AssertionError('Equal admitted bytes revalidated')),
              patch.object(self.store,'_read_raw',wraps=self.store._read_raw) as reads):
            saved=self.geometric_checkpoint(raw)
            self.assertTrue(saved['deduplicated']);self.assertEqual(reads.call_count,2)
            saved['label']='Caller mutation'
            loaded=self.store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(loaded['label'],'Current')
            self.assertEqual(base64.b64decode(loaded['file']),raw)
        # Inspect is deliberately the full independent public validator even
        # when this store owns an exact current-file witness.
        with patch.object(M,'_geometric_volume_cells',wraps=M._geometric_volume_cells) as primary:
            inspected=self.store.request('model-inspect',base64.b64encode(raw).decode('ascii'))
        self.assertEqual(inspected['status'],'PASS');self.assertEqual(primary.call_count,1)

    def test_tensor_page_growth_keeps_new_indices_and_scalar_padding_oracle(self):
        first=self.wire(pages=(0,));second=self.wire(steps=2,pages=(0,1),values={2000:0xffff})
        self.assertEqual(self.geometric_checkpoint(first)['status'],'PASS')
        with patch.object(M,'validate_model_file',wraps=M.validate_model_file) as full:
            self.assertEqual(self.geometric_checkpoint(second)['status'],'PASS')
        self.assertEqual(full.call_count,0)
        if M.np is not None:
            third=self.wire(steps=4,values={64:2})
            with (patch.object(M,'_guest_page_coordinates_vector',side_effect=M.ModelStoreError('MODEL_PAGED_MARGIN_INVALID')),
                  patch.object(M,'_guest_page_coordinates_scalar',wraps=M._guest_page_coordinates_scalar) as oracle):
                self.assertEqual(self.geometric_checkpoint(third)['status'],'PASS')
            self.assertEqual(oracle.call_count,1,'Fast admission retains the literal observer after conservative vector rejection')
            second=third
        malformed=self.wire(steps=3,values={2000:0x10000})
        for numpy in (M.np,None):
            with self.subTest(numpy=numpy is not None),patch.object(M,'np',numpy):
                with self.assertRaisesRegex(M.ModelStoreError,'MODEL_TENSOR_PADDING_INVALID'):
                    M.validate_model_file(malformed)
                self.assertEqual(self.geometric_checkpoint(malformed),{'status':'ERROR','error':'MODEL_TENSOR_PADDING_INVALID'})
        self.assertEqual(self.target().read_bytes(),second)

    def test_scene_archive_layout_mismatches_use_full_admission_without_new_rejections(self):
        first=self.wire();self.assertEqual(self.geometric_checkpoint(first)['status'],'PASS')
        manifest,payload=parsed(self.wire(steps=2));manifest['model']['scene']['time']=.5
        cases=[assemble(manifest,payload),self.wire(steps=3,files_values={3584*1024+2:0x12345678})]
        for candidate in cases:
            expected=M.validate_model_file(candidate)
            with patch.object(M,'validate_model_file',wraps=M.validate_model_file) as full:
                actual=self.geometric_checkpoint(candidate)
            self.assertEqual(actual['status'],'PASS',actual);self.assertEqual(actual['contentId'],expected['id'])
            self.assertGreaterEqual(full.call_count,1)
            self.assertEqual(self.target().read_bytes(),candidate)

    def test_malformed_fallbacks_preserve_literal_first_error_order_and_do_not_advance_the_witness(self):
        first=self.wire();self.assertEqual(self.geometric_checkpoint(first)['status'],'PASS')
        candidates=[]
        for spin in (False,True):
            manifest,payload=parsed(self.wire(steps=2))
            sections={section['name']:section for section in manifest['sections']}
            struct.pack_into('<f',payload,sections['scene.pointSpin' if spin else 'scene.localPositions']['offset'],
                             .125 if spin else float('nan'))
            struct.pack_into('<f',payload,sections['tensor.memory.pageIndices']['offset']+4,0)
            candidates.append(assemble(manifest,payload))
        candidates.append(self.wire(steps=2,files_values={3584*1024:0},values={2000:0x10000}))
        for candidate,error in zip(candidates,('MODEL_FLOAT_INVALID','MODEL_PAGED_ORDER_INVALID','MODEL_FILES_HEADER_INVALID')):
            with self.subTest(error=error):
                with self.assertRaisesRegex(M.ModelStoreError,error):M.validate_model_file(candidate)
                self.assertEqual(self.geometric_checkpoint(candidate),{'status':'ERROR','error':error})
                self.assertEqual(self.target().read_bytes(),first)
                self.assertEqual(self.store._checkpoint_witness[0],first)
        malformed=bytearray(first);malformed[-1]^=1
        self.assertEqual(self.geometric_checkpoint(bytes(malformed)),{'status':'ERROR','error':'MODEL_INTEGRITY_MISMATCH'})

    def test_same_size_raw_mutation_with_restored_mtime_revokes_cross_request_witness(self):
        first=self.wire();self.assertEqual(self.geometric_checkpoint(first)['status'],'PASS')
        target=self.target();before=target.stat();bad=bytearray(first);bad[-1]^=1
        target.write_bytes(bad);os.utime(target,ns=(before.st_atime_ns,before.st_mtime_ns))
        self.assertEqual(self.geometric_checkpoint(self.wire(steps=2)),{'status':'ERROR','error':'MODEL_INTEGRITY_MISMATCH'})
        self.assertEqual(target.read_bytes(),bad)
        manifest,payload=parsed(self.wire(steps=3));local=manifest['sections'][0]
        struct.pack_into('<f',payload,local['offset'],float('nan'))
        self.assertEqual(self.geometric_checkpoint(assemble(manifest,payload)),
                         {'status':'ERROR','error':'MODEL_FLOAT_INVALID'},
                         'Incoming first-error policy still precedes corrupted old-file admission')
        self.assertEqual(list(self.root.glob('.model-save-*.tmp')),[])

    def test_equal_bytes_replaced_inode_and_mid_inventory_mutation_get_full_admission(self):
        first=self.wire();self.assertEqual(self.geometric_checkpoint(first)['status'],'PASS')
        replacement=self.budget.path/'replacement.ggmodel';replacement.write_bytes(first);os.replace(replacement,self.target())
        with patch.object(M,'validate_model_file',wraps=M.validate_model_file) as full:
            self.assertEqual(self.geometric_checkpoint(self.wire(steps=2))['status'],'PASS')
        self.assertEqual(full.call_count,1,'A different identity revokes actual disk-file reuse; immutable source facts remain valid')
        current=self.target().read_bytes();inventory=self.store._inventory
        def replace(**kwargs):
            result=inventory(**kwargs)
            replacement=self.budget.path/'replacement.ggmodel';replacement.write_bytes(current);os.replace(replacement,self.target())
            return result
        with patch.object(self.store,'_inventory',side_effect=replace):
            self.assertTrue(self.geometric_checkpoint(current)['deduplicated'])
        self.assertEqual(self.store._checkpoint_witness[1],self.store._read_raw(M.GEOMETRIC_CHECKPOINT_ID)[1],
                         'A dedup replacement binds raw and identity from the same final full observation')
        bad=bytearray(current);bad[-1]^=1
        def mutate(**kwargs):
            result=inventory(**kwargs);self.target().write_bytes(bad);return result
        with patch.object(self.store,'_inventory',side_effect=mutate):
            self.assertEqual(self.geometric_checkpoint(self.wire(steps=3)),{'status':'ERROR','error':'MODEL_INTEGRITY_MISMATCH'})
        self.assertEqual(self.target().read_bytes(),bad)

    def test_failed_commit_keeps_old_witness_and_postcommit_cache_failure_never_replays_the_write(self):
        first=self.wire();second=self.wire(steps=2);self.assertEqual(self.geometric_checkpoint(first)['status'],'PASS')
        with patch.object(M,'atomic_replace',side_effect=OSError('Owned failed replace')):
            self.assertEqual(self.geometric_checkpoint(second)['status'],'ERROR')
        self.assertEqual(self.target().read_bytes(),first);self.assertEqual(self.store._checkpoint_witness[0],first)
        committed=False;write=self.store._write_atomic;read=self.store._read_raw
        def atomic(*args):
            nonlocal committed
            write(*args);committed=True
        def checked_read(*args):
            if committed:raise OSError('Owned postcommit cache failure')
            return read(*args)
        with (patch.object(self.store,'_write_atomic',side_effect=atomic) as writes,
              patch.object(self.store,'_read_raw',side_effect=checked_read)):
            self.assertEqual(self.geometric_checkpoint(second)['status'],'PASS')
        self.assertEqual(writes.call_count,1);self.assertEqual(self.target().read_bytes(),second)
        self.assertIsNone(self.store._checkpoint_witness)

    def test_single_witness_cap_and_non_v2_models_keep_the_full_uncached_route(self):
        raw=self.wire();self.assertEqual(M._CHECKPOINT_WITNESS_LIMIT,512*1024)
        with patch.object(M,'_CHECKPOINT_WITNESS_LIMIT',len(raw)-1):
            self.assertEqual(self.geometric_checkpoint(raw)['status'],'PASS')
            self.assertIsNone(self.store._checkpoint_witness)
            with patch.object(M,'validate_model_file',wraps=M.validate_model_file) as full:
                self.assertEqual(self.geometric_checkpoint(self.wire(steps=2))['status'],'PASS')
            self.assertGreaterEqual(full.call_count,2)
            self.assertIsNone(self.store._checkpoint_witness)
        legacy=geometric_fixture()
        self.assertEqual(self.geometric_checkpoint(legacy)['status'],'PASS')
        self.assertIsNone(self.store._checkpoint_witness)


def checkpoint_witness_probe(checkpoint_path,*,rounds=5,profile=False):
    """Paired real atomic checkpoints in owned stores; no user-state writes.

    The control disables only the new private witness population, retaining
    all existing request-local admission reuse. Both sides write identical
    fresh language-step/label and packed tensor-cell changes, then verify every
    resulting file byte and a final independent full native admission.
    """
    import statistics
    if type(rounds) is not int or not 3<=rounds<=9 or type(profile) is not bool:
        raise ValueError('CHECKPOINT_WITNESS_PROBE_OPTIONS_INVALID')
    source_path=Path(checkpoint_path);raw=source_path.read_bytes()
    if not 0<len(raw)<=M._CHECKPOINT_WITNESS_LIMIT:
        raise ValueError('CHECKPOINT_WITNESS_PROBE_SOURCE_INVALID')
    source_manifest,source_payload=parsed(raw)
    if source_manifest['model']['schema']!=M.GEOMETRIC_VOLUME or 'language' not in source_manifest['model']:
        raise ValueError('CHECKPOINT_WITNESS_PROBE_SOURCE_INVALID')
    sections={section['name']:section for section in source_manifest['sections']}
    page_section=sections['tensor.memory.pageIndices'];cell_section=sections['tensor.memory.pageCells']
    indices=struct.unpack_from('<'+str(page_section['count'])+'f',source_payload,page_section['offset'])
    word=source_manifest['model']['language']['offset']//2
    page=indices.index(word//1024);cell_at=cell_section['offset']+(page*1024+word%1024)*4
    candidates=[]
    for index in range(rounds):
        manifest=copy.deepcopy(source_manifest);payload=bytearray(source_payload)
        manifest['label']='Owned checkpoint witness '+str(index)
        manifest['model']['language']['steps']+=index+1
        cell=struct.unpack_from('<I',payload,cell_at)[0]
        struct.pack_into('<I',payload,cell_at,cell^((index+1)&2047))
        candidate=assemble(manifest,payload,metadata=M._canonical(manifest))
        candidates.append((candidate,M.validate_model_file(candidate)))
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        stores={name:M.ModelStore(scratch.path/name) for name in ('full','witness')}
        stores['full']._remember_checkpoint=lambda *_,**__:None
        def save(store,content):
            return store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(content).decode('ascii')}))
        for store in stores.values():
            assert save(store,raw)['status']=='PASS'
        pairs=[]
        for index,(candidate,expected) in enumerate(candidates):
            row={};packet=json.dumps({'file':base64.b64encode(candidate).decode('ascii')})
            for name in (('full','witness') if index%2==0 else ('witness','full')):
                store=stores[name];phases={}
                def timed(key,function):
                    def invoke(*args,**kwargs):
                        began=time.perf_counter()
                        try:return function(*args,**kwargs)
                        finally:
                            entry=phases.setdefault(key,{'calls':0,'ms':0})
                            entry['calls']+=1;entry['ms']+=(time.perf_counter()-began)*1000
                    return invoke
                with ExitStack() as stack:
                    if profile:
                        for key in ('_directory','secure_open','_checkpoint_sections','_guest_page_coordinates','validate_model_file'):
                            stack.enter_context(patch.object(M,key,timed(key,getattr(M,key))))
                        for key in ('_read_raw','_inventory','_write_atomic','_remember_checkpoint'):
                            stack.enter_context(patch.object(M.ModelStore,key,timed(key,getattr(M.ModelStore,key))))
                        for key in ('lstat','fstat'):
                            stack.enter_context(patch.object(M.os,key,timed(key,getattr(M.os,key))))
                    began=time.perf_counter();reply=store.request('model-geometric-checkpoint',packet)
                    row[name+'Ms']=(time.perf_counter()-began)*1000
                if profile:row[name+'Phases']=phases
                assert reply['status']=='PASS' and not reply['deduplicated'],reply
                assert reply['contentId']==expected['id'] and reply['languageSteps']==expected['languageSteps']
                assert (store.root/(M.GEOMETRIC_CHECKPOINT_ID+'.ggmodel')).read_bytes()==candidate
            pairs.append(row);scratch.check_budget()
        for store in stores.values():
            loaded=M.ModelStore(store.root).request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
            assert loaded['status']=='PASS' and base64.b64decode(loaded['file'])==candidates[-1][0]
        assert source_path.read_bytes()==raw
        reclaimed=scratch.check_budget()['artifact_bytes']
    return {'status':'PASS','sourceUnchanged':True,'sourceBytes':len(raw),'rounds':rounds,'pairs':pairs,
            'fullMedianMs':statistics.median(row['fullMs'] for row in pairs),
            'witnessMedianMs':statistics.median(row['witnessMs'] for row in pairs),
            'ownedScratchCleaned':not scratch.path.exists(),'ownedScratchBytesReclaimed':reclaimed,
            'scope':'Alternating identical actual atomic file replacements in two owned stores, including JSON/base64 decode, full-byte rereads, ordered admission, fsync/replace/directory sync and best-effort witness population. Full control disables only cross-request witness population; existing request-local inventory reuse remains. Optional wrapped phase times overlap and must not be added; instrumentation changes timing. Frozen input is read only. Excludes JS packing, Qt transport, learner/quality gates and Main adoption; not whole-pass timing or a durable latency guarantee.'}


def primary_admission_probe():
    """Paired warm2304-point admission comparison; no user model is read."""
    import statistics
    raw=volume_fixture(h=20,vocab=['�']+[chr(65+i) for i in range(63)],points=256)
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        expected=M.validate_model_file(raw)
        with patch.object(M,'_geometric_volume_cells',M._geometric_volume_cells_scalar):M.validate_model_file(raw)
        rows=[]
        for pair in range(5):
            row={}
            for kind in (('scalar','vector') if pair%2==0 else ('vector','scalar')):
                function=M._geometric_volume_cells_scalar if kind=='scalar' else M._geometric_volume_cells
                with patch.object(M,'_geometric_volume_cells',function):
                    began=time.perf_counter();result=M.validate_model_file(raw);row[kind+'Ms']=(time.perf_counter()-began)*1000
                if result!=expected:raise AssertionError('Scalar/vector file summaries differ')
            rows.append(row)
        reclaimed=scratch.check_budget()['artifact_bytes']
    print(json.dumps({'scope':'Five alternating warm pairs, complete native admission, independent2304-point fixture; no Main/user model',
        'points':2304,'fileBytes':len(raw),'scalarMedianMs':statistics.median(row['scalarMs'] for row in rows),
        'vectorMedianMs':statistics.median(row['vectorMs'] for row in rows),'pairs':rows,
        'ownedScratchCleaned':not scratch.path.exists(),'ownedScratchBytesReclaimed':reclaimed}))


if __name__=='__main__':
    unittest.main()
