"""Bounded implicit geometric matrix, checked against independent dense math.

All subprocess payloads stay in memory; no test artifacts or GPU evidence are
created here. Actual hardware execution belongs to the matrix GPU checks.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import random
import shutil
import struct
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS="import assert from 'node:assert/strict';import * as M from './qml/components/engine/RelationCloudMatrix.js';\n"


def f32(value):
    return struct.unpack('<f',struct.pack('<f',value))[0]


def dense(positions,stimulus):
    """Independent Python row-by-row product; no three-moment factorization."""
    return [sum(sum(positions[3*i+a]*positions[3*j+a] for a in range(3))*stimulus[j]
                for j in range(len(stimulus))) for i in range(len(stimulus))]


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudMatrixTests(unittest.TestCase):
    def run_js(self,source,payload=None):
        result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            input=json.dumps(payload) if payload is not None else '',capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_independent_dense_products_match_factored_operator(self):
        rng=random.Random(65239)
        cases=[]
        for count in (1,2,7,32,128,256):
            cases.append(dict(positions=[f32(rng.uniform(-8,8)) for _ in range(count*3)],
                              input=[f32(rng.uniform(-1,1)) for _ in range(count)]))
        actual=self.run_js(r"""
let text='';for await(const chunk of process.stdin)text+=chunk;
console.log(JSON.stringify(JSON.parse(text).map(source=>{
 const request=M.createRequest(source),result=M.referenceMatrix(request),audit=M.compareDense(request);
 assert.equal(audit.status,'PASS');assert.equal(audit.checkedEntries,result.count**2);
 assert.equal(audit.denseBytes,result.count**2*8);assert.ok(audit.maxAbsError<=audit.tolerance);
 return {output:[...result.output],moments:[...result.moments],auditError:audit.maxAbsError};
})));
""",cases)
        for case,result in zip(cases,actual):
            expected=dense(case['positions'],case['input'])
            for value,observed in zip(expected,result['output']):
                self.assertAlmostEqual(observed,value,delta=2e-6*max(1,abs(value)))
            for axis,moment in enumerate(result['moments']):
                expected_moment=sum(case['positions'][3*j+axis]*case['input'][j]
                                    for j in range(len(case['input'])))
                self.assertAlmostEqual(moment,expected_moment,delta=1e-12*max(1,abs(expected_moment)))

    def test_cell_symmetry_rank_constraint_and_cancellation(self):
        self.run_js(r"""
const r=M.createRequest({positions:[1,0,0,0,1,0,0,0,1,1,1,1],input:[1,-1,.5,-.5]});
for(let i=0;i<4;i++)for(let j=0;j<4;j++)assert.equal(M.cell(r,i,j),M.cell(r,j,i));
for(let j=0;j<4;j++)assert.equal(M.cell(r,3,j),M.cell(r,0,j)+M.cell(r,1,j)+M.cell(r,2,j));
assert.deepEqual([...M.referenceMatrix(r).output],[.5,-1.5,0,-1]);
assert.equal(M.describe(4).rankUpperBound,3);
const cancel=M.createRequest({positions:[16,16,16,16,16,16,-16,-16,-16,-16,-16,-16],input:[1,-1,1,-1]});
assert.ok(M.referenceMatrix(cancel).output.every(v=>v===0));assert.equal(M.compareDense(cancel).status,'PASS');
""")

    def test_moving_one_point_changes_its_cross_cloud_relations_only(self):
        self.run_js(r"""
const before=M.createRequest({positions:[1,0,0,0,1,0,1,1,0,1,0,1],input:[1,1,1,1]});
const after=M.createRequest(before);after.positions.splice(0,3,2,1,1);
for(let i=1;i<4;i++){
 assert.notEqual(M.cell(before,0,i),M.cell(after,0,i));
 for(let j=1;j<4;j++)assert.equal(M.cell(before,i,j),M.cell(after,i,j));
}
assert.notDeepEqual([...M.referenceMatrix(before).output],[...M.referenceMatrix(after).output]);
assert.equal(M.compareDense(after).status,'PASS');
""")

    def test_rigid_cloud_rotation_preserves_internal_gram_but_changes_cross_cloud(self):
        self.run_js(r"""
const before=M.createRequest({positions:[1,0,0,1,1,0,1,0,1,0,1,1],input:[1,-1,1,-1]});
const after=M.createRequest(before);
for(let i=0;i<2;i++){const at=i*3,x=after.positions[at],y=after.positions[at+1];after.positions[at]=-y;after.positions[at+1]=x;}
for(let i=0;i<2;i++)for(let j=0;j<2;j++)assert.equal(M.cell(before,i,j),M.cell(after,i,j));
assert.notEqual(M.cell(before,0,2),M.cell(after,0,2));
assert.notDeepEqual([...M.referenceMatrix(before).output],[...M.referenceMatrix(after).output]);
assert.equal(M.compareDense(after).status,'PASS');
""")

    def test_reference_centering_removes_global_translation(self):
        self.run_js(r"""
const positions=[1,0,0,0,2,0,0,0,3],input=[1,-1,1],offset=[4,-2,3];
const translated=positions.map((v,i)=>v+offset[i%3]);
const original=M.createRequest({positions,input});
const raw=M.createRequest({positions:translated,input});
assert.notDeepEqual([...M.referenceMatrix(original).output],[...M.referenceMatrix(raw).output]);
const recentered=M.createRequest({positions:translated.map((v,i)=>v-offset[i%3]),input});
assert.deepEqual(M.referenceMatrix(original).output,M.referenceMatrix(recentered).output);
""")

    def test_constructor_canonicalizes_clones_without_mutation(self):
        self.run_js(r"""
const positions=[.1,.2,.3,-.4,-.5,-.6],input=[.7,-.8],copy=JSON.stringify({positions,input});
const r=M.createRequest({positions,input});
assert.equal(JSON.stringify({positions,input}),copy);assert.equal(r.positions[0],Math.fround(.1));
assert.equal(r.input[0],Math.fround(.7));assert.equal(M.validateRequest(r),r);
positions[0]=10;input[0]=0;assert.equal(r.positions[0],Math.fround(.1));assert.equal(r.input[0],Math.fround(.7));
const t=M.createRequest({positions:new Float32Array([1,2,3]),input:new Float32Array([1])});
assert.ok(Array.isArray(t.positions)&&Array.isArray(t.input));
assert.equal(M.referenceMatrix(t).count,1);assert.deepEqual([...M.referenceMatrix(t).output],[14]);
""")

    def test_strict_request_admission_and_bounded_dense_allocation(self):
        self.run_js(r"""
const r=()=>M.createRequest({positions:[1,2,3],input:[1]});
for(const bad of [null,[],{}, {...r(),schema:'bad'}, {...r(),extra:1}, {...r(),input:[]},
 {...r(),input:[true]}, {...r(),input:['1']}, {...r(),input:[NaN]}, {...r(),input:[Infinity]},
 {...r(),input:[1.1]}, {...r(),input:[.1]}, {...r(),positions:[1,2]},
 {...r(),positions:[1,2,16.01]}, {...r(),positions:[1,2,NaN]}, {...r(),positions:[1,2,Infinity]},
 {...r(),positions:new Float32Array([1,2,3])}, {...r(),positions:new Array(3)}])
 assert.throws(()=>M.validateRequest(bad),RangeError);
for(const bad of [{positions:[1,2,3],input:[]}, {positions:[1,2,3],input:[true]},
 {positions:[1,2,3],input:[NaN]}, {positions:[17,2,3],input:[1]},
 {positions:[1,2,3],input:new Float64Array([1])},
 {positions:new Array(8193*3).fill(0),input:new Array(8193).fill(0)}])
 assert.throws(()=>M.createRequest(bad),RangeError);
const large=M.createRequest({positions:new Float32Array(257*3),input:new Float32Array(257)});
assert.throws(()=>M.compareDense(large),/MATRIX_DENSE_BUDGET_EXCEEDED/);
for(const v of [-1,.5,1,NaN]){assert.throws(()=>M.cell(r(),v,0),RangeError);assert.throws(()=>M.cell(r(),0,v),RangeError);}
""")

    def test_maximum_size_uses_linear_model_and_output_not_dense_matrix(self):
        actual=self.run_js(r"""
const n=8192,positions=Float32Array.from({length:n*3},(_,i)=>(i%11-5)/8),input=Float32Array.from({length:n},(_,i)=>i%2?1:-1);
const r=M.createRequest({positions,input}),result=M.referenceMatrix(r),d=M.describe(n);
assert.equal(result.output.length,n);assert.equal(result.moments.length,3);assert.equal(result.output.byteLength,n*4);
assert.equal(d.fp32DenseBytes,268435456);assert.equal(d.modelPositionBytes,98304);
assert.equal(r.positions.length,3*n);assert.equal(r.input.length,n);
assert.equal(Object.keys(result).sort().join('|'),'count|cpuMs|moments|output');
M.verifyOutput(r,result.output,result.moments);
console.log(JSON.stringify({cpuMs:result.cpuMs,count:result.count,pairCount:d.unorderedPairs}));
""")
        self.assertEqual(actual['count'],8192)
        self.assertEqual(actual['pairCount'],33550336)

    def test_capacity_accounting_keeps_derived_entries_separate_from_independent_states(self):
        actual=self.run_js(r"""
const small=M.describe(2048),next=M.describe(2049),fixed=M.describe(2048,{rotors:0,statesPerRotor:360});
assert.equal(small.derivedEntries,4194304);assert.equal(small.unorderedPairs,2096128);
assert.equal(next.unorderedPairs-small.unorderedPairs,small.newPairsWithOne);
assert.equal(small.modelPositionBytes,24576);assert.equal(small.fp32DenseBytes,16777216);
assert.equal(small.rankUpperBound,3);assert.equal(fixed.rotorIndependentStateBits,0);assert.equal(fixed.log10Configurations,0);
assert.equal(M.describe(1).rankUpperBound,1);
assert.throws(()=>M.describe(8193),/MATRIX_POINT_COUNT_INVALID/);
assert.throws(()=>M.describe(2,{statesPerRotor:0}),/MATRIX_ROTOR_RESOLUTION_INVALID/);
assert.throws(()=>M.describe(2,{rotors:-1}),/MATRIX_ROTOR_COUNT_INVALID/);
console.log(JSON.stringify(small));
""")
        self.assertAlmostEqual(actual['rotorIndependentStateBits'],2048*math.log2(360))
        self.assertAlmostEqual(actual['log10Configurations'],2048*math.log10(360))
        self.assertLess(actual['rotorIndependentStateBits'],actual['unorderedPairs'])

    def test_gpu_bound_verifier_accepts_float_rounding_and_rejects_tampering(self):
        self.run_js(r"""
const request=M.createRequest({positions:[1,.5,2,-2,1,.25,.5,-1,1],input:[.25,-.5,1]}),result=M.referenceMatrix(request);
const moments=Float32Array.from(result.moments),output=Float32Array.from(result.output),before=JSON.stringify(request);
assert.equal(M.verifyOutput(request,output,moments).status,'PASS');
const bounds=M.errorBounds(request);assert.equal(bounds.moments.length,3);assert.equal(bounds.output.length,3);
assert.ok(bounds.output.every(v=>Number.isFinite(v)&&v>0));assert.equal(JSON.stringify(request),before);
const badM=Float32Array.from(moments);badM[0]+=.01;assert.throws(()=>M.verifyOutput(request,output,badM),/MATRIX_GPU_MOMENTS_MISMATCH/);
const badO=Float32Array.from(output);badO[0]+=.01;assert.throws(()=>M.verifyOutput(request,badO,moments),/MATRIX_GPU_OUTPUT_MISMATCH/);
badO[0]=NaN;assert.throws(()=>M.verifyOutput(request,badO,moments),/MATRIX_GPU_OUTPUT_INVALID/);
assert.throws(()=>M.verifyOutput(request,[],moments),/MATRIX_GPU_OUTPUT_INVALID/);
assert.throws(()=>M.verifyOutput(request,output,[true,0,0]),/MATRIX_GPU_MOMENTS_INVALID/);
const zero=M.createRequest({positions:[0,0,0],input:[0]});assert.equal(M.verifyOutput(zero,[0],[0,0,0]).status,'PASS');
""")


    def test_feature_matrix_has_more_than_three_independent_channels(self):
        self.run_js(r"""
const n=32,features=new Float32Array(n*n),input=Float32Array.from({length:n},(_,i)=>(i-16)/16);
for(let i=0;i<n;i++)features[i*n+i]=1;
const req=M.createFeatureRequest({features,input,channels:n}),r=M.referenceMatrix(req);
assert.deepEqual(M.requestShape(req),{count:n,channels:n});assert.deepEqual([...r.output],[...input]);
for(let i=0;i<n;i++)for(let j=0;j<n;j++)assert.equal(M.cell(req,i,j),i===j?1:0);
assert.equal(M.describe(n,{channels:n}).rankUpperBound,32);assert.equal(M.compareDense(req).status,'PASS');
assert.deepEqual([...M.featureArray(req)],[...features]);assert.deepEqual([...M.inputArray(req)],[...input]);
const changed=features.slice();changed[3]=.5;
const next=M.createFeatureRequest({features:changed,input,channels:n});
assert.notEqual(M.cell(next,0,3),M.cell(req,0,3));assert.deepEqual([...changed.slice(0,3)],[...features.slice(0,3)]);
""")

    def test_packed_feature_operator_matches_independent_dense_python(self):
        rng=random.Random(93844);cases=[]
        for n,d in ((1,1),(7,8),(32,32),(128,24)):
            cases.append(dict(n=n,d=d,features=[f32(rng.uniform(-2,2)) for _ in range(n*d)],input=[f32(rng.uniform(-1,1)) for _ in range(n)]))
        actual=self.run_js(r"""
let text='';for await(const chunk of process.stdin)text+=chunk;
console.log(JSON.stringify(JSON.parse(text).map(c=>{const q=M.createFeatureRequest({features:Float32Array.from(c.features),input:Float32Array.from(c.input),channels:c.d});const r=M.referenceMatrix(q);return {output:[...r.output],dense:M.compareDense(q).status,audit:M.verifyOutput(q,r.output,r.moments).status};})));
""",cases)
        for c,result in zip(cases,actual):
            self.assertEqual(result['dense'],'PASS');self.assertEqual(result['audit'],'PASS')
            for i,got in enumerate(result['output']):
                expected=math.fsum(math.fsum(c['features'][i*c['d']+a]*c['features'][j*c['d']+a] for a in range(c['d']))*c['input'][j] for j in range(c['n']))
                self.assertAlmostEqual(got,expected,delta=2e-6*max(1,abs(expected)))

    def test_feature_shape_encoding_and_values_are_bounded(self):
        self.run_js(r"""
const good=M.createFeatureRequest({features:new Float32Array([1,0,0,1]),input:new Float32Array([1,-1]),channels:2});
for(const bad of [{...good,count:true},{...good,channels:33},{...good,count:8193},{...good,features:good.features+'='},{...good,extra:1},{...good,input:M.encodeFloat32(new Float32Array([NaN,0]))},{...good,features:M.encodeFloat32(new Float32Array([17,0,0,0]))}])assert.throws(()=>M.validateRequest(bad),/MATRIX_/);
assert.throws(()=>M.createFeatureRequest({features:new Float32Array(2),input:new Float32Array(8193),channels:32}),/MATRIX_/);
const n=8192,d=32,q=M.createFeatureRequest({features:new Float32Array(n*d),input:new Float32Array(n),channels:d});
assert.ok(JSON.stringify(q).length<2*1024*1024);assert.ok(JSON.stringify(q).length>1024*1024);
const r=M.referenceMatrix(q);assert.equal(r.output.length,n);assert.equal(r.moments.length,d);assert.equal(r.output.byteLength,n*4);
""")

    def test_async_reference_matches_independent_dense_and_sync_for_both_schemas(self):
        rng=random.Random(706381);cases=[]
        for n,d in ((1,1),(7,3),(32,32),(96,24)):
            cases.append(dict(n=n,d=d,features=[f32(rng.uniform(-2,2)) for _ in range(n*d)],
                              input=[f32(rng.uniform(-1,1)) for _ in range(n)]))
        actual=self.run_js(r"""
let text='';for await(const chunk of process.stdin)text+=chunk;
const results=[];
for(const c of JSON.parse(text)){
 const q=c.d===3?M.createRequest({positions:c.features,input:c.input}):M.createFeatureRequest({features:Float32Array.from(c.features),input:Float32Array.from(c.input),channels:c.d});
 const before=JSON.stringify(q),expected=M.referenceMatrix(q),result=await M.referenceMatrixAsync(q);
 assert.deepEqual(result.output,expected.output);assert.deepEqual(result.moments,expected.moments);
 assert.equal(result.channels,expected.channels);assert.equal(JSON.stringify(q),before);
 const sync=M.verifyOutput(q,result.output,result.moments),audit=await M.verifyOutputAsync(q,result.output,result.moments);
 for(const name of Object.keys(sync))assert.equal(audit[name],sync[name]);
 assert.ok(result.cpuMs>=0&&audit.cpuMs>=0);assert.ok(result.yields>=2&&audit.yields>=2);
 results.push({output:[...result.output],moments:[...result.moments]});
}
console.log(JSON.stringify(results));
""",cases)
        for case,result in zip(cases,actual):
            for i,observed in enumerate(result['output']):
                expected=math.fsum(math.fsum(case['features'][i*case['d']+a]*case['features'][j*case['d']+a]
                                           for a in range(case['d']))*case['input'][j] for j in range(case['n']))
                self.assertAlmostEqual(observed,expected,delta=2e-6*max(1,abs(expected)))

    def test_async_chunks_yield_to_input_and_exclude_waits_from_cpu_time(self):
        self.run_js(r"""
const n=8192,d=32,features=Float32Array.from({length:n*d},(_,i)=>(i%17-8)/16),input=Float32Array.from({length:n},(_,i)=>i%2?1:-1);
const q=M.createFeatureRequest({features,input,channels:d});
let virtual=0,yields=0,heartbeats=0;
const timer=setInterval(()=>heartbeats++,1);
const options={sliceMs:1,now:()=>virtual+=.25,yieldControl:async()=>{yields++;virtual+=100;await new Promise(r=>setTimeout(r,0));}};
try{
 const r=await M.referenceMatrixAsync(q,options),audit=await M.verifyOutputAsync(q,r.output,r.moments,options);
 assert.equal(audit.status,'PASS');assert.ok(heartbeats>10);assert.ok(yields>50);
 assert.equal(r.yields+audit.yields,yields);assert.ok(r.cpuMs+audit.cpuMs<virtual-yields*100+2);
 assert.ok(virtual>100*(r.cpuMs+audit.cpuMs));
 assert.equal(r.output.length,n);assert.equal(r.moments.length,d);
}finally{clearInterval(timer);}
""")

    def test_async_cancel_before_work_and_during_decode_stops_publication(self):
        self.run_js(r"""
const q=M.createFeatureRequest({features:new Float32Array(8192*32),input:new Float32Array(8192),channels:32});
await assert.rejects(M.referenceMatrixAsync(q,{isCancelled:()=>true}),/MATRIX_CANCELLED/);
let cancelled=false,yields=0,clock=0;
const options={sliceMs:.5,now:()=>++clock,isCancelled:()=>cancelled,yieldControl:async()=>{if(++yields===3)cancelled=true;}};
await assert.rejects(M.referenceMatrixAsync(q,options),/MATRIX_CANCELLED/);assert.equal(yields,3);
cancelled=false;yields=0;
await assert.rejects(M.verifyOutputAsync(q,new Float32Array(8192),new Float32Array(32),options),/MATRIX_CANCELLED/);assert.equal(yields,3);
""")

    def test_async_admission_remains_strict_and_snapshots_before_yield(self):
        self.run_js(r"""
const q=M.createRequest({positions:[1,2,3,-2,1,.5],input:[.5,-1]}),expected=M.referenceMatrix(q);
let changed=false;
const options={sliceMs:.001,now:(()=>{let t=0;return()=>++t;})(),yieldControl:async()=>{if(!changed){changed=true;q.positions.fill(16);q.input.fill(0);}}};
const actual=await M.referenceMatrixAsync(q,options);assert.deepEqual(actual.output,expected.output);
const good=M.createFeatureRequest({features:new Float32Array([1,0,0,1]),input:new Float32Array([1,-1]),channels:2});
for(const bad of [null,{},[],{...good,extra:1},{...good,count:true},{...good,channels:33},{...good,features:good.features+'='},
 {...good,input:M.encodeFloat32(new Float32Array([NaN,0]))},{...good,features:M.encodeFloat32(new Float32Array([17,0,0,0]))},
 {schema:M.MATRIX_SCHEMA,positions:[.1,0,0],input:[1]}]){
 await assert.rejects(M.referenceMatrixAsync(bad),/MATRIX_/);
}
for(const options of [{sliceMs:0},{sliceMs:17},{sliceMs:NaN},{now:3},{yieldControl:1},{isCancelled:false}])
 await assert.rejects(M.referenceMatrixAsync(good,options),/MATRIX_ASYNC_OPTIONS_INVALID/);
await assert.rejects(M.referenceMatrixAsync(good,{now:()=>NaN}),/MATRIX_ASYNC_CLOCK_INVALID/);
""")

    def test_async_full_audit_rejects_last_component_and_cancellation_adversaries(self):
        self.run_js(r"""
const n=1024,d=32,features=Float32Array.from({length:n*d},(_,i)=>(i%9-4)/8),input=Float32Array.from({length:n},(_,i)=>i%2?1:-1);
const q=M.createFeatureRequest({features,input,channels:d}),r=M.referenceMatrix(q),bad=r.output.slice();bad[n-1]+=100;
await assert.rejects(M.verifyOutputAsync(q,bad,r.moments),/MATRIX_GPU_OUTPUT_MISMATCH/);
const badM=r.moments.slice();badM[d-1]+=100;
await assert.rejects(M.verifyOutputAsync(q,r.output,badM),/MATRIX_GPU_MOMENTS_MISMATCH/);
const invalid=r.output.slice();invalid[n-1]=NaN;
await assert.rejects(M.verifyOutputAsync(q,invalid,r.moments),/MATRIX_GPU_OUTPUT_INVALID/);
const cancel=M.createRequest({positions:[16,16,16,16,16,16,-16,-16,-16,-16,-16,-16],input:[1,-1,1,-1]});
const exact=await M.referenceMatrixAsync(cancel);assert.ok(exact.output.every(v=>v===0));
assert.equal((await M.verifyOutputAsync(cancel,exact.output,exact.moments)).status,'PASS');
await assert.rejects(M.verifyOutputAsync(q,[],r.moments),/MATRIX_GPU_OUTPUT_INVALID/);
await assert.rejects(M.verifyOutputAsync(q,r.output,[true]),/MATRIX_GPU_MOMENTS_INVALID/);
""")


if __name__=='__main__':
    unittest.main()
