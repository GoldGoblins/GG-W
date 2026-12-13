"""Finite ternary geometric memory, checked by independent dense integer math.

Node payloads stay in memory; no browser, GPU claim or scratch files here.
Actual GPU execution belongs to the separate neural GPU tests.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path
import random
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS="import assert from 'node:assert/strict';import * as N from './qml/components/engine/RelationCloudNeural.js';\n"


def encoded(values):
    return base64.b64encode(bytes(values)).decode('ascii')


def request(n,patterns,input_values,*,sweeps=4,threshold=0):
    return dict(schema='gg.cloud-gpu.ai-request.v2',operation='recall',neurons=n,
        factorCount=len(patterns),factors=encoded([a for p in patterns for a in p]),
        states=encoded([90]*n),patterns=[],input=encoded(input_values),sweeps=sweeps,threshold=threshold)


def dense_reference(source):
    """Materialized W and ordinary row sums; no overlap factorization."""
    n=source['neurons'];p=source['factorCount'];threshold=source['threshold']
    raw=base64.b64decode(source['factors'],validate=True)
    factors=[[raw[mu*n+i]//90-1 for i in range(n)] for mu in range(p)]
    weights=[[0 if i==j else sum(f[i]*f[j] for f in factors) for j in range(n)] for i in range(n)]
    state=[a//90-1 for a in base64.b64decode(source['input'],validate=True)]

    def energy(values):
        return -sum(weights[i][j]*values[i]*values[j] for i in range(n) for j in range(n))+2*threshold*sum(v*v for v in values)

    before=energy(state);trace=[before];changes=0
    for _ in range(source['sweeps']):
        for i in range(n):
            field=sum(weights[i][j]*state[j] for j in range(n))
            value=1 if field>threshold else -1 if field<-threshold else 0
            changes+=value!=state[i];state[i]=value;trace.append(energy(state))
    return dict(states=[(v+1)*90 for v in state],energyBefore=before,energyAfter=energy(state),
                changes=changes,neuronUpdates=n*source['sweeps'],trace=trace,weights=weights)


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudNeuralTests(unittest.TestCase):
    def run_js(self,source,payload=None):
        result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            input=json.dumps(payload) if payload is not None else '',capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_exact_factorized_recall_matches_independent_dense_integer_updates(self):
        rng=random.Random(65279);cases=[]
        for n in (1,3,7,16,31):
            for p in (0,1,3,6):
                patterns=[[rng.choice((0,90,180)) for _ in range(n)] for _ in range(p)]
                cases.append(request(n,patterns,[rng.choice((0,90,180)) for _ in range(n)],
                                     sweeps=rng.randint(1,5),threshold=rng.randint(0,3)))
        actual=self.run_js(r"""
let text='';for await(const chunk of process.stdin)text+=chunk;
console.log(JSON.stringify(JSON.parse(text).map(source=>{
 const r=N.referenceNeural(source);
 return {...r,states:[...r.states],factors:[...r.factors]};
})));
""",cases)
        for source,result in zip(cases,actual):
            expected=dense_reference(source)
            for key in ('states','energyBefore','energyAfter','changes','neuronUpdates'):
                self.assertEqual(result[key],expected[key],(source,key))
            self.assertTrue(all(b<=a for a,b in zip(expected['trace'],expected['trace'][1:])))
            self.assertEqual(result['factors'],list(base64.b64decode(source['factors'])))
            self.assertEqual(result['factorWrites'],0)

    def test_training_is_exact_legacy_binary_hebbian_weight_addition(self):
        self.run_js(r"""
import * as A from './qml/components/engine/RelationCloudAI.js';
const patterns=A.DEFAULT_PATTERNS.map(p=>Uint8Array.from(p,v=>v*180));
let m=N.createModel(16);const original=N.createModel(16);
const request=N.createRequest(m,{operation:'train',patterns});const learned=N.referenceNeural(request);
m={schema:N.MODEL_SCHEMA,neurons:16,factorCount:learned.factorCount,factors:learned.factors,states:learned.states};
const old=A.referenceAI(A.createTrainRequest());
for(let i=0;i<16;i++)for(let j=0;j<16;j++)assert.equal(N.weightAt(m,i,j),old.degrees[i*16+j]-180);
assert.equal(learned.factorWrites,48);assert.equal(learned.neuronUpdates,0);assert.equal(learned.factorCount,3);
assert.equal(N.describe(m).learnedFactorSlots,48);assert.equal(N.describe(m).derivedEntries,256);
assert.deepEqual(original,N.createModel(16));
const twice=N.referenceNeural(N.createRequest(m,{operation:'train',patterns}));
const duplicate={schema:N.MODEL_SCHEMA,neurons:16,factorCount:twice.factorCount,factors:twice.factors,states:twice.states};
for(let i=0;i<16;i++)for(let j=0;j<16;j++)assert.equal(N.weightAt(duplicate,i,j),2*N.weightAt(m,i,j));
assert.equal(twice.factorWrites,48);assert.equal(twice.factorCount,6);
""")

    def test_ternary_defaults_are_orthogonal_and_noise_is_unseen_input(self):
        self.run_js(r"""
for(const size of [64,256,1024,2048]){
 const patterns=N.defaultPatterns(size);for(const p of patterns)assert.equal([...p].filter(v=>v===90).length,size/4);
 for(let i=0;i<3;i++)for(let j=i+1;j<3;j++)assert.equal(patterns[i].reduce((s,a,k)=>s+(a/90-1)*(patterns[j][k]/90-1),0),0);
 const learned=N.referenceNeural(N.createRequest(N.createModel(size),{operation:'train',patterns}));
 const model={schema:N.MODEL_SCHEMA,neurons:size,factorCount:3,factors:learned.factors,states:learned.states};
 for(let mu=0;mu<3;mu++)for(const seed of [1,17,937,20261204]){
  const noisy=N.makeNoisyInput(patterns[mu],.1,seed);assert.notDeepEqual(noisy,patterns[mu]);
  assert.equal(noisy.reduce((s,v,i)=>s+(v!==patterns[mu][i]),0),Math.floor(size*.1));
  const request=N.createRequest(model,{operation:'recall',input:noisy,sweeps:4});
  assert.deepEqual(request.patterns,[]);const result=N.referenceNeural(request);
  assert.deepEqual(result.states,patterns[mu]);assert.equal(result.neuronUpdates,size*4);
  assert.ok(result.energyAfter<=result.energyBefore);
 }
}
""")

    def test_zero_model_cannot_recall_and_high_noise_has_documented_limits(self):
        self.run_js(r"""
const n=64,patterns=N.defaultPatterns(n),noisy=N.makeNoisyInput(patterns[0],.1,91);
const zero=N.referenceNeural(N.createRequest(N.createModel(n),{operation:'recall',input:noisy}));
assert.ok(zero.states.every(v=>v===90));assert.notDeepEqual(zero.states,patterns[0]);
const trained=N.referenceNeural(N.createRequest(N.createModel(n),{operation:'train',patterns}));
const model={schema:N.MODEL_SCHEMA,neurons:n,factorCount:3,factors:trained.factors,states:trained.states};
// Opposite learned signs have symmetric competing attractors. An all-zero
// stimulus is also a stable zero state; no nearest-saved-pattern oracle fills it.
const empty=new Uint8Array(n).fill(90);
const undecided=N.referenceNeural(N.createRequest(model,{operation:'recall',input:empty}));
assert.deepEqual(undecided.states,empty);assert.notDeepEqual(undecided.states,patterns[0]);
const opposite=Uint8Array.from(patterns[0],v=>180-v);
const other=N.referenceNeural(N.createRequest(model,{operation:'recall',input:opposite}));
assert.deepEqual(other.states,opposite);assert.notDeepEqual(other.states,patterns[0]);
""")

    def test_strict_wire_and_model_admission_rejects_bad_values_and_unknown_fields(self):
        self.run_js(r"""
const m=N.createModel(64),patterns=N.defaultPatterns(64),r=N.createRequest(m,{operation:'train',patterns});
for(const mutate of [v=>v.extra=1,v=>v.schema='other',v=>v.neurons=2049,v=>v.factorCount=33,
 v=>v.factors='AA==',v=>v.states='?',v=>v.threshold=-1,v=>v.threshold=true,v=>v.sweeps=17,
 v=>v.patterns=[N.encodeAngles(new Uint8Array(64).fill(45))]]){
 const bad=structuredClone(r);assert.throws(()=>{mutate(bad);N.validateRequest(bad);},/NEURAL_/);
}
const recall=N.createRequest(m,{operation:'recall',input:new Uint8Array(64).fill(90)});
assert.throws(()=>N.validateRequest({...recall,patterns:r.patterns}),/NEURAL_RECALL_PATTERNS_FORBIDDEN/);
assert.throws(()=>N.validateRequest({...r,input:recall.input}),/NEURAL_TRAINING_BUDGET_INVALID/);
assert.throws(()=>N.createRequest(m,{operation:'train',patterns:Array(33).fill(patterns[0])}),/NEURAL_/);
assert.throws(()=>N.validateModel({...m,extra:true}),/NEURAL_MODEL_FIELDS_INVALID/);
assert.throws(()=>N.validateModel({...m,states:new Uint8Array(64).fill(89)}),/NEURAL_ANGLE_INVALID/);
const buffer=new ArrayBuffer(64);assert.throws(()=>N.validateModel({...m,factors:new Uint8Array(buffer,0,0),states:new Uint8Array(buffer)}),/NEURAL_MODEL_ALIAS_INVALID/);
""")

    def test_canonical_angle_transport_and_parser_roundtrip(self):
        self.run_js(r"""
const values=Uint8Array.from([0,90,180,90,0]);assert.deepEqual(N.decodeAngles(N.encodeAngles(values),5),values);
assert.equal(N.encodeAngles(new Uint8Array(0)),'');assert.equal(N.decodeAngles('',0).length,0);
assert.deepEqual(N.parsePattern('-0+ 0 -',5),values);assert.equal(N.formatPattern(values),'-0+0-');
assert.equal(N.parsePatterns('-0+; +0-\n000',3).length,3);
for(const [text,count] of [['AB==',1],['AA',1],['?===',1],['AA==',2],['////',3],['',1]])assert.throws(()=>N.decodeAngles(text,count),/NEURAL_/);
assert.throws(()=>N.encodeAngles([0,90,256]),/NEURAL_/);assert.throws(()=>N.decodeAngles('',65537),/NEURAL_/);
assert.throws(()=>N.parsePattern('010',3),/NEURAL_PATTERN_INVALID/);assert.throws(()=>N.defaultPatterns(63),/NEURAL_PRESET_SHAPE_INVALID/);
""")

    def test_coordinate_only_readout_rejects_unsettled_or_corrupted_directions(self):
        self.run_js(r"""
const states=Uint8Array.from([0,90,180,180,0,90]),positions=N.projectAngles(states);
assert.deepEqual(N.readDirections(positions),states);
// Reader is given directions only; no model, factor array or expected output.
const changed=positions.slice();changed[15]=1;changed[16]=0;
assert.equal(N.readDirections(changed)[5],0);assert.equal(states[5],90);
for(const point of [[0,0,0],[1,1,0],[0,-1,0],[1,0,1],[NaN,0,0],[1,Infinity,0]])
 assert.throws(()=>N.readDirections(Float32Array.from(point)),/NEURAL_GEOMETRY_/);
assert.throws(()=>N.projectAngles([0,45]),/NEURAL_/);
""")

    def test_model_budget_accounts_actual_bytes_and_derived_not_independent_weights(self):
        self.run_js(r"""
const model=N.createModel(2048),fullPatterns=Array.from({length:32},(_,mu)=>Uint8Array.from({length:2048},(_,i)=>[0,90,180][(i+mu)%3]));
const trained=N.referenceNeural(N.createRequest(model,{operation:'train',patterns:fullPatterns}));
const full={schema:N.MODEL_SCHEMA,neurons:2048,factorCount:32,factors:trained.factors,states:trained.states},d=N.describe(full);
assert.equal(d.modelBytes,67584);assert.equal(d.learnedFactorSlots,65536);assert.equal(d.neuronSlots,2048);
assert.equal(d.derivedEntries,4194304);assert.equal(d.derivedConnections,4192256);assert.equal(d.unorderedPairs,2096128);
assert.equal(d.denseInt8Bytes,4194304);assert.equal(d.factorPartRankUpperBound,32);assert.equal(d.diagonalCorrection,true);
assert.equal(d.neuronConfigurationBits,2048*Math.log2(3));
const r=N.createRequest(full,{operation:'recall',input:full.states,sweeps:16});assert.equal(r.sweeps,16);
const maximal=N.referenceNeural({...r,input:N.encodeAngles(new Uint8Array(2048).fill(180))});
assert.equal(maximal.neuronUpdates,32768);assert.equal(maximal.neuronUpdates*32,1048576);
assert.ok(maximal.energyAfter<=maximal.energyBefore);
assert.ok(Number.isSafeInteger(maximal.energyAfter));assert.equal(maximal.factors.byteLength,65536);
assert.throws(()=>N.createRequest(full,{operation:'train',patterns:[fullPatterns[0]]}),/NEURAL_TRAINING_BUDGET_INVALID/);
""")

    def test_diagonal_correction_can_make_full_matrix_full_rank(self):
        self.run_js(r"""
const learned=N.referenceNeural(N.createRequest(N.createModel(4),{operation:'train',patterns:[new Uint8Array(4).fill(180)]}));
const model={schema:N.MODEL_SCHEMA,neurons:4,factorCount:1,factors:learned.factors,states:learned.states};
const w=Array.from({length:4},(_,i)=>Array.from({length:4},(_,j)=>N.weightAt(model,i,j)));
// W=ones-I has eigenvalues3,-1,-1,-1, although its learned factor part isrank1.
const multiply=x=>w.map(row=>row.reduce((sum,v,j)=>sum+v*x[j],0));
assert.deepEqual(multiply([1,1,1,1]),[3,3,3,3]);
for(const x of [[1,-1,0,0],[0,1,-1,0],[0,0,1,-1]])assert.deepEqual(multiply(x),x.map(v=>-v||0));
assert.equal(N.describe(model).factorPartRankUpperBound,1);assert.equal(N.describe(model).diagonalCorrection,true);
""")

    def test_async_reference_preserves_snapshot_and_cancels_before_publication(self):
        self.run_js(r"""
const n=2048,patterns=N.defaultPatterns(n),trained=N.referenceNeural(N.createRequest(N.createModel(n),{operation:'train',patterns}));
const model={schema:N.MODEL_SCHEMA,neurons:n,factorCount:3,factors:trained.factors,states:trained.states};
const r=N.createRequest(model,{operation:'recall',input:N.makeNoisyInput(patterns[1],.1,91),sweeps:16});
const exact=N.referenceNeural(r);let counter=0,yields=0;
const async=N.referenceNeuralAsync(r,{sliceMs:.25,now:()=>++counter,yieldControl:async()=>{
 yields++;r.input=N.encodeAngles(new Uint8Array(n).fill(90));r.factors='';
}});
const actual=await async;assert.deepEqual(actual.states,exact.states);assert.deepEqual(actual.factors,exact.factors);
assert.equal(actual.energyAfter,exact.energyAfter);assert.ok(yields>0);assert.equal(actual.yields,yields);
let stop=false;const clean=N.createRequest(model,{operation:'recall',input:patterns[0],sweeps:16});
await assert.rejects(N.referenceNeuralAsync(clean,{sliceMs:.25,now:()=>++counter,yieldControl:async()=>{stop=true;},isCancelled:()=>stop}),/NEURAL_CANCELLED/);
await assert.rejects(N.referenceNeuralAsync(clean,{isCancelled:()=>true}),/NEURAL_CANCELLED/);
assert.deepEqual(model.states,trained.states);
""")


if __name__=='__main__':unittest.main()
