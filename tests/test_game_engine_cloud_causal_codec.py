"""Own byte decoder metadata in the existing geometric checkpoint.

Literal geometry fixtures are independently admitted in Python and JavaScript.
Large profiles reserve addresses only: no 144M weight allocation or language
quality is claimed. Only an owned temporary store receives actual writes.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path
import tempfile
import unittest

from backend import game_engine_model_store as M
from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_model_store import assemble, parsed, volume_fixture
from tests import test_game_engine_cloud_tensor_codec as tensor_codec_fixture


SCHEMA='gg.cloud-geometric-language.decoder.v1'
DEFAULT_LANGUAGE=object()
NODE=tensor_codec_fixture.NODE
tensor_fixture=tensor_codec_fixture.tensor_fixture


def descriptor(**changes):
    result=dict(schema=SCHEMA,width=16,layers=1,heads=2,ffn=32,context=32,
                offset=0,seed=20261206,steps=0)
    result.update(changes)
    return result


def parameter_count(value):
    width=value['width']
    ffn=value['ffn']
    projection=(8*value['factorRank']*width+3*min(value['factorRank'],ffn)*(width+ffn)
                if 'factorRank' in value else 4*width*width+3*width*ffn)
    return 258*width+value['layers']*(projection+2*width)+width


def language_fixture(*,language=DEFAULT_LANGUAGE,rows=12000,columns=12000,rank=None,binding=False,guest=False,pages=(),values=None):
    manifest,payload=parsed(tensor_fixture(rows=rows,columns=columns,rank=rank,binding=binding,guest=guest,pages=pages,values=values))
    manifest['model']['language']=descriptor() if language is DEFAULT_LANGUAGE else language
    return assemble(manifest,payload)


def invalid_descriptors():
    return [descriptor(**{name:value}) for name,value in (
        ('schema','other'),('width',True),('width',7),('width',1025),('width',16.5),
        ('layers',0),('layers',25),('heads',0),('heads',33),('heads',3),('heads',16),
        ('ffn',7),('ffn',4097),('context',1),('context',257),('offset',-1),
        ('offset',144000001),('seed',-1),('seed',2**32),('steps',-1),('steps',2**48),('steps',False),
        ('factorRank',0),('factorRank',17),('factorRank',True),('factorRank',False),('factorRank',None),
        ('factorRank',1.5),('factorRank','2'),('factorRank',{}),('factorRank',[])
    )]+[{**descriptor(),'unexpected':1},None,[],descriptor(width=1024,layers=24,heads=16,ffn=4096),
        descriptor(width=1024,layers=24,heads=16,ffn=4096,factorRank=1024)]


def knowledge_anchors():
    return dict(language=0,arithmetic=.125,logic=10**9,geometry=1.5,science=2.25,state=3)


def invalid_knowledge_anchors():
    valid=knowledge_anchors()
    return [None,False,[],{}, {name:value for name,value in valid.items() if name!='state'},
            {**valid,'other':1}, *({**valid,'language':value}
            for value in (True,False,None,'1',[],{},-1,10**9+1,10**400,-10**400,float('nan'),float('inf'),float('-inf')))]


class CausalNativeCodecTests(unittest.TestCase):
    def test_factor_metadata_counts_real_coefficients_and_preserves_nonzero_pages_and_anchors(self):
        language=descriptor(layers=2,ffn=33,factorRank=16,offset=128,steps=115,knowledgeAnchors=knowledge_anchors())
        count=parameter_count(language)
        self.assertEqual(count,13008)
        first=language['offset']//2;last=(language['offset']+count)//2-1
        raw=language_fixture(language=language,rows=4194304,columns=4194304,rank=2,pages=(0,6),
                             values={first:0x7fff8001,last:0xffff1234})
        summary=M.validate_model_file(raw)
        self.assertEqual(summary['languageParameters'],13008)
        self.assertEqual(summary['languageFactorParameters'],8800)
        self.assertEqual(summary['languageFactorRank'],16)
        self.assertEqual(summary['languageEffectiveParameters'],9424)
        self.assertEqual(summary['languageSteps'],115)
        self.assertEqual(summary['tensorCoordinateBytes'],8192)
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            store=M.ModelStore(scratch.path/'models')
            saved=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode()}))
            self.assertEqual(saved['status'],'PASS',saved)
            loaded=store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(base64.b64decode(loaded['file']),raw)
            self.assertEqual(parsed(raw)[0]['model']['language'],language)
            self.assertEqual(loaded['languageFactorParameters'],8800)
            self.assertEqual(len(store.request('model-list')['entries']),1)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_factor_rank_caps_ffn_rank_and_admits_only_actual_coefficient_span(self):
        capped=descriptor(ffn=8,factorRank=16)
        summary=M.validate_model_file(language_fixture(language=capped))
        self.assertEqual(summary['languageParameters'],6800)
        self.assertEqual(summary['languageEffectiveParameters'],5584)
        full=descriptor(factorRank=16)
        self.assertEqual(parameter_count(full),8528)
        self.assertEqual(M.validate_model_file(language_fixture(language=full,rows=1,columns=8528))['languageParameters'],8528)
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_CAUSAL_LANGUAGE_MEMORY_INVALID'):
            M.validate_model_file(language_fixture(language=full,rows=1,columns=8527))
        # A tensor's R factor is not spare language capacity: the same reserved
        # left tail that protects the existing MLP must fit the actual factors.
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_CAUSAL_LANGUAGE_BINDING_OVERLAP'):
            M.validate_model_file(language_fixture(language=descriptor(factorRank=16,offset=8192),
                                                 rows=128,columns=128,rank=128))
        self.assertEqual(M.validate_model_file(language_fixture(language=descriptor(factorRank=8,offset=8192),
                                                              rows=128,columns=128,rank=128))['languageParameters'],6352)

    def test_factor_capacity_bound_applies_to_independent_coefficients_not_generated_connections(self):
        profile=descriptor(width=1024,layers=24,heads=16,ffn=4096,context=256,factorRank=2)
        summary=M.validate_model_file(language_fixture(language=profile))
        self.assertEqual(summary['languageParameters'],1444864)
        self.assertEqual(summary['languageEffectiveParameters'],402967552)
        self.assertEqual(summary['tensorCoordinateBytes'],0)
        self.assertNotIn('factorRank',parsed(language_fixture())[0]['model']['language'])
        self.assertNotIn('languageFactorRank',M.validate_model_file(language_fixture()))

    def test_own_decoder_uses_same_checkpoint_and_packed_parameter_sections(self):
        raw=language_fixture(pages=(0,3))
        summary=M.validate_model_file(raw)
        self.assertTrue(summary['ownLanguage'])
        self.assertEqual(summary['languageParameters'],6736)
        self.assertEqual(summary['languageContext'],32)
        self.assertEqual(summary['languageSteps'],0)
        self.assertEqual(summary['tensorAddressCapacity'],144000000)
        self.assertEqual(summary['allocatedTensorPages'],2)
        self.assertEqual(summary['tensorCoordinateBytes'],8192)
        self.assertEqual(len(parsed(raw)[0]['sections']),9)
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            store=M.ModelStore(scratch.path/'models')
            for value in (volume_fixture(points=32),raw):
                result=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(value).decode()}))
                self.assertEqual(result['status'],'PASS',result)
            loaded=store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(base64.b64decode(loaded['file']),raw)
            self.assertTrue(loaded['ownLanguage'])
            self.assertEqual(len(store.request('model-list')['entries']),1)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        self.assertNotIn('ownLanguage',M.validate_model_file(volume_fixture(points=32)))

    def test_descriptor_bounds_and_parameter_capacity_are_independently_rejected(self):
        for value in invalid_descriptors():
            with self.subTest(value=value),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(language_fixture(language=value))
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_CAUSAL_LANGUAGE_MEMORY_INVALID'):
            M.validate_model_file(language_fixture(language=descriptor(offset=144000000-6735)))
        # A packed trailing half-cell is padding, never an additional weight.
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_CAUSAL_LANGUAGE_MEMORY_INVALID'):
            M.validate_model_file(language_fixture(rows=449,columns=15,language=descriptor()))
        manifest,payload=parsed(language_fixture())
        del manifest['model']['tensor'];manifest['sections']=manifest['sections'][:-2]
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_CAUSAL_LANGUAGE_KIND_INVALID'):
            M.validate_model_file(assemble(manifest,payload))

    def test_factor_binding_can_share_only_disjoint_left_tail(self):
        for offset in (8192,16384-6736):
            summary=M.validate_model_file(language_fixture(rows=128,columns=128,rank=128,binding=True,
                language=descriptor(offset=offset)))
            self.assertTrue(summary['factorLearning'])
            self.assertTrue(summary['ownLanguage'])
        for offset in (0,8191,16384-6736+1,16384):
            with self.subTest(offset=offset),self.assertRaisesRegex(M.ModelStoreError,'MODEL_CAUSAL_LANGUAGE_BINDING_OVERLAP'):
                M.validate_model_file(language_fixture(rows=128,columns=128,rank=128,binding=True,
                    language=descriptor(offset=offset)))
        # An unbound factor bank keeps the same reservation, so binding the
        # existing MLP later cannot collide with language parameters.
        summary=M.validate_model_file(language_fixture(rows=128,columns=128,rank=128,
            language=descriptor(offset=8192)))
        self.assertTrue(summary['ownLanguage'])
        self.assertEqual(summary['tensorIndependentParameters'],32768)
        with self.assertRaisesRegex(M.ModelStoreError,'MODEL_CAUSAL_LANGUAGE_BINDING_OVERLAP'):
            M.validate_model_file(language_fixture(rows=128,columns=128,rank=128,
                language=descriptor(offset=16384)))

    def test_144m_profile_reserves_capacity_without_allocating_or_training_it(self):
        profile=descriptor(width=1024,layers=12,heads=16,ffn=2496,context=256)
        parameters=parameter_count(profile)
        self.assertEqual(parameters,142633984)
        summary=M.validate_model_file(language_fixture(language=profile))
        self.assertEqual(summary['languageParameters'],parameters)
        self.assertEqual(summary['languageSteps'],0)
        self.assertEqual(summary['tensorCoordinateBytes'],0)
        self.assertEqual(summary['allocatedTensorPages'],0)
        self.assertEqual(M.MAX_MODEL_FILE_BYTES,64*1024**2)

    def test_optional_knowledge_anchors_preserve_old_wire_and_reject_invalid_domain_records(self):
        old=language_fixture()
        anchored=language_fixture(language=descriptor(knowledgeAnchors=knowledge_anchors()))
        self.assertTrue(M.validate_model_file(old)['ownLanguage'])
        self.assertTrue(M.validate_model_file(anchored)['ownLanguage'])
        self.assertNotIn('knowledgeAnchors',parsed(old)[0]['model']['language'])
        self.assertEqual(parsed(anchored)[0]['model']['language']['knowledgeAnchors'],knowledge_anchors())
        self.assertEqual(parsed(anchored)[0]['sections'],parsed(old)[0]['sections'])
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            store=M.ModelStore(scratch.path/'models')
            for value in (old,anchored):
                result=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(value).decode()}))
                self.assertEqual(result['status'],'PASS',result)
            loaded=store.request('model-load',M.GEOMETRIC_CHECKPOINT_ID)
            self.assertEqual(base64.b64decode(loaded['file']),anchored)
            self.assertEqual(len(store.request('model-list')['entries']),1)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        tensor=parsed(old)[0]['model']['tensor']
        for value in invalid_knowledge_anchors():
            with self.subTest(value=value),self.assertRaises(M.ModelStoreError):
                M.validate_model_file(language_fixture(language=descriptor(knowledgeAnchors=value)))
            # Directly exercise finite/type admission even for NaN/Inf, which
            # the strict wire JSON parser independently rejects earlier.
            with self.subTest(native=value),self.assertRaises(M.ModelStoreError):
                M._causal_language_metadata(descriptor(knowledgeAnchors=value),tensor,False)


@unittest.skipUnless(NODE,'Installed Node required')
class CausalJsCodecTests(unittest.TestCase):
    def run_js(self,body,files):
        return tensor_codec_fixture.TensorJsCodecTests.run_js(self,body,files)

    def test_factor_weights_and_anchors_roundtrip_exactly_and_own_the_optional_rank(self):
        language=descriptor(layers=2,ffn=33,factorRank=16,offset=128,steps=115,knowledgeAnchors=knowledge_anchors())
        count=parameter_count(language);first=language['offset']//2;last=(language['offset']+count)//2-1
        self.run_js(r'''
for(const wire of files){
 const decoded=await K.unpackModel(wire),model=decoded.model,before=plain(model),
  packed=await K.packModel(model,{label:decoded.label});
 assert.equal(packed.base64,wire);
 const pending=K.packModel(model,{label:decoded.label});
 model.language.factorRank=1;model.language.steps=999;
 if(model.language.knowledgeAnchors)model.language.knowledgeAnchors.language=999;
 for(const page of model.tensor.memory.pages)page.cells.fill(0);
 const owned=await K.unpackModel((await pending).bytes);
 assert.equal(plain(owned.model),before);
 assert.notEqual(owned.model.language,model.language);
 assert.deepEqual(owned.model.language.factorRank,JSON.parse(before).language.factorRank);
}
''',[language_fixture(language=language,rows=4194304,columns=4194304,rank=2,pages=(0,6),
                      values={first:0x7fff8001,last:0xffff1234}),
     language_fixture(language=descriptor(ffn=8,factorRank=16)),
     language_fixture(language=descriptor(factorRank=8,offset=8192),rows=128,columns=128,rank=128,binding=True)])

    def test_real_factor_training_checkpoint_updates_both_operands_and_resumes_exactly(self):
        rows=self.run_js(r'''
const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js'),
 seed=(await K.unpackModel(files[0])).model,
 source=C.createModel(seed.scene,seed.vocab,{hidden:4,seed:42}),
 config={width:8,layers:1,heads:1,ffn:16,context:8,factorRank:4},
 initialized=await C.enableCausalLanguageAsync(source,{...config,seed:42});
assert.equal(initialized.status,'PASS');assert.equal(initialized.model.language.factorRank,4);
const map=L.layout(config),pose=m=>G.observeGeometry(m.scene.geometry,m.scene.time).pose;
function coefficients(m){
 const values=new Int16Array(map.parameterCount),h=P.prepareMemory(m.tensor.memory,pose(m));
 try{for(let i=0;i<values.length;i++)values[i]=P.read16(h,2*(m.language.offset+i));}finally{P.releaseMemory(h);}
 return values;
}
const initial=coefficients(initialized.model),options={steps:1,learningRate:.5,budgetMs:15000},
 trained=await C.trainCausalLanguageAsync(initialized.model,'abcdefghabcdefgh',options);
assert.equal(trained.status,'PASS');assert.equal(trained.model.language.steps,1);
const updated=coefficients(trained.model);let leftChanged=0,rightChanged=0;
for(const block of map.blocks)for(const name of ['q','k','v','o','gate','up','down']){
 const part=block[name];
 for(let i=part.leftOffset;i<part.rightOffset;i++)leftChanged+=Number(initial[i]!==updated[i]);
 for(let i=part.rightOffset;i<part.offset+part.length;i++)rightChanged+=Number(initial[i]!==updated[i]);
}
assert.ok(leftChanged>0&&rightChanged>0,'Both real factor operands must learn, not just embeddings or counters');
assert.deepEqual(C.inspect(trained.model).words,C.inspect(source).words);
const before=await K.packModel(initialized.model,{label:'Real factor decoder'}),
 checkpoint=await K.packModel(trained.model,{label:'Both trained factors'}),
 restored=(await K.unpackModel(checkpoint.bytes)).model;
assert.deepEqual(restored,trained.model);assert.deepEqual(coefficients(restored),updated);
const continued=await C.trainCausalLanguageAsync(trained.model,'abcdefghabcdefgh',options),
 resumed=await C.trainCausalLanguageAsync(restored,'abcdefghabcdefgh',options);
assert.equal(continued.status,'PASS');assert.equal(resumed.status,'PASS');
assert.deepEqual(resumed.model,continued.model);assert.equal(resumed.model.language.steps,2);
assert.equal(resumed.beforeLoss,continued.beforeLoss);assert.equal(resumed.afterLoss,continued.afterLoss);
process.stdout.write(JSON.stringify([before.base64,checkpoint.base64,(await K.packModel(resumed.model)).base64]));
''',[volume_fixture(points=32)])
        before,trained,resumed=[M.validate_model_file(base64.b64decode(wire)) for wire in rows]
        for summary in (before,trained,resumed):
            self.assertEqual(summary['languageParameters'],2632)
            self.assertEqual(summary['languageFactorParameters'],544)
            self.assertEqual(summary['languageEffectiveParameters'],2728)
            self.assertEqual(summary['languageFactorRank'],4)
            self.assertGreater(summary['tensorCoordinateBytes'],0)
        self.assertEqual([before['languageSteps'],trained['languageSteps'],resumed['languageSteps']],[0,1,2])

    def test_literal_decoder_roundtrip_owns_mutable_metadata_before_async_hash(self):
        self.run_js(r'''
for(const wire of files){
 const decoded=await K.unpackModel(wire),model=decoded.model;
 assert.equal(model.language.schema,'gg.cloud-geometric-language.decoder.v1');
 const packed=await K.packModel(model,{label:decoded.label});assert.equal(packed.base64,wire);
 const before=plain(model),pending=K.packModel(model,{label:decoded.label});
 model.language.width=8;model.language.steps=42;
 if(model.tensor.memory.pages.length)model.tensor.memory.pages[0].cells.fill(0);
 const owned=await K.unpackModel((await pending).bytes);assert.equal(plain(owned.model),before);
 assert.notEqual(owned.model.language,model.language);
}
''',[language_fixture(pages=(0,3)),language_fixture(guest=True),
     language_fixture(rows=128,columns=128,rank=128,binding=True,language=descriptor(offset=8192))])

    def test_js_and_native_reject_the_same_invalid_descriptor_and_binding_ranges(self):
        cases=[language_fixture(language=value) for value in invalid_descriptors()]
        cases.extend(language_fixture(rows=128,columns=128,rank=128,binding=True,language=descriptor(offset=offset))
                     for offset in (0,8191,9649))
        self.run_js(r'''
for(const wire of files)await assert.rejects(K.unpackModel(wire));
''',cases)

    def test_actual_coordinate_initialization_and_next_language_step_survive_checkpoint(self):
        results=self.run_js(r'''
const seed=(await K.unpackModel(files[0])).model,
 source=C.createModel(seed.scene,seed.vocab,{hidden:4,seed:42}),
 initialized=await C.enableCausalLanguageAsync(source,{width:8,layers:1,heads:1,ffn:16,context:8,seed:42});
assert.equal(initialized.status,'PASS');assert.equal(initialized.model.language.steps,0);
const packed=await K.packModel(initialized.model,{label:'Own coordinate decoder'}),
 restored=(await K.unpackModel(packed.bytes)).model;
assert.deepEqual(restored,initialized.model);
const options={steps:1,learningRate:.1,budgetMs:15000},
 a=await C.trainCausalLanguageAsync(initialized.model,'abababab',options),
 b=await C.trainCausalLanguageAsync(restored,'abababab',options);
assert.equal(a.status,'PASS');assert.equal(b.status,'PASS');
assert.deepEqual(a.model,b.model);assert.equal(a.beforeLoss,b.beforeLoss);assert.equal(a.afterLoss,b.afterLoss);
assert.equal(a.model.language.steps,1);assert.notEqual(plain(a.model.tensor),plain(initialized.model.tensor));
assert.deepEqual(C.inspect(a.model).words,C.inspect(source).words);
const final=await K.packModel(a.model,{label:'Own decoder next step'});
process.stdout.write(JSON.stringify([packed.base64,final.base64]));
''',[volume_fixture(points=32)])
        before,after=[M.validate_model_file(base64.b64decode(wire)) for wire in results]
        self.assertEqual(before['languageParameters'],2728)
        self.assertEqual(before['languageSteps'],0)
        self.assertEqual(after['languageSteps'],1)
        self.assertGreater(after['tensorCoordinateBytes'],0)
        self.assertEqual(after['steps'],before['steps'])

    def test_knowledge_anchors_roundtrip_and_async_snapshot_own_each_domain_value(self):
        self.run_js(r'''
for(const wire of files){
 const decoded=await K.unpackModel(wire),model=decoded.model;
 const packed=await K.packModel(model,{label:decoded.label});assert.equal(packed.base64,wire);
 const before=plain(model),pending=K.packModel(model,{label:decoded.label});
 if(model.language.knowledgeAnchors){
  model.language.knowledgeAnchors.language=999;
  delete model.language.knowledgeAnchors.state;
  model.language.knowledgeAnchors.extra=42;
 }
 const owned=await K.unpackModel((await pending).bytes);assert.equal(plain(owned.model),before);
 if(owned.model.language.knowledgeAnchors)assert.notEqual(owned.model.language.knowledgeAnchors,model.language.knowledgeAnchors);
}
''',[language_fixture(),language_fixture(language=descriptor(knowledgeAnchors=knowledge_anchors())),
     language_fixture(guest=True,language=descriptor(knowledgeAnchors=knowledge_anchors())),
     language_fixture(rows=128,columns=128,rank=128,binding=True,
         language=descriptor(offset=8192,knowledgeAnchors=knowledge_anchors()))])

    def test_js_rejects_bad_anchor_wire_and_bad_mutable_record_before_packing(self):
        self.run_js(r'''
const seed=(await K.unpackModel(files[0])).model,
 valid={language:0,arithmetic:.125,logic:1e9,geometry:1.5,science:2.25,state:3},
 missing={...valid};delete missing.state;
const invalid=[null,false,[],{},missing,{...valid,extra:1},
 ...[true,false,null,'1',[],{},-1,1e9+1,NaN,Infinity,-Infinity].map(value=>({...valid,language:value}))];
for(const anchors of invalid){
 const candidate=C.cloneModel(seed);candidate.language.knowledgeAnchors=anchors;
 await assert.rejects(K.packModel(candidate));
}
for(const wire of files.slice(1))await assert.rejects(K.unpackModel(wire));
''',[language_fixture(),*(language_fixture(language=descriptor(knowledgeAnchors=value))
                         for value in invalid_knowledge_anchors())])


if __name__=='__main__':unittest.main()
