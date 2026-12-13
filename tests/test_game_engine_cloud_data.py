"""Actual framed bytes and reversible cross-cloud programs, without rendering.

The installed Node executes the browser module. Independent byte and coordinate
oracles use RAM only; no fixture profiles or source copies are retained.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT = Path(__file__).resolve().parents[1]
MODULE = PROJECT / 'qml/components/engine/RelationCloudData.js'
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Installed Node required for actual cloud data checks')
class RelationCloudDataTests(unittest.TestCase):
    def run_js(self, body):
        script = """
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const mathSource=readFileSync(process.argv[2],'utf8');
const mathURL='data:text/javascript;base64,'+Buffer.from(mathSource).toString('base64');
const C=await import(mathURL);
const source=readFileSync(process.argv[1],'utf8').replace("'./RelationCloudMath.js'",JSON.stringify(mathURL));
const D=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const modelBytes=m=>Object.fromEntries(Object.entries(m).filter(([k,v])=>ArrayBuffer.isView(v))
  .map(([k,v])=>[k,Buffer.from(v.buffer).toString('hex')]));
""" + body
        result = subprocess.run(
            [NODE,'--input-type=module','-e',script,str(MODULE),str(MODULE.with_name('RelationCloudMath.js'))],
            cwd=PROJECT,capture_output=True,text=True,timeout=30,check=False,
        )
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_literal_frame_layout_and_crc_known_vector(self):
        self.run_js("""
assert.equal(D.crc32(new TextEncoder().encode('123456789')),0xcbf43926);
assert.equal(D.crc32(new Uint8Array()),0);
const m=C.createModel({clouds:1,pointsPerCloud:32,phaseBits:6});
const result=D.writePayload(m,0,new TextEncoder().encode('123456789'));
// 8bits/point means each combined phase/rate value is literally one byte.
const expected=[0x47,0x47,0x43,0x31,9,0,0,0,0x26,0x39,0xf4,0xcb,
  ...new TextEncoder().encode('123456789'),...new Array(11).fill(0)];
assert.deepEqual(Array.from(m.phaseSymbols,(p,i)=>p+m.rateSymbols[i]*64),expected);
assert.equal(result.usedPoints,21); assert.equal(result.capacityBytes,32);
assert.equal(result.maxPayloadBytes,20);
""")

    def test_cpu_workbench_rejects_changed_geometry_before_forward_or_inverse_mutation(self):
        self.run_js(r"""
const {createWorkbench}=await import('./qml/components/engine/RelationCloudWorkbench.js');
const elements=new Map();
globalThis.document={getElementById(id){if(!elements.has(id))elements.set(id,{value:'0',disabled:false,textContent:'',
  addEventListener(){},replaceChildren(){},add(){}});return elements.get(id);}};
globalThis.Option=function(text,value){return {text,value};};
const model=C.createModel({clouds:2,pointsPerCloud:32,phaseBits:6});
let canonical=null,mutations=0;
const hooks={model:()=>model,time:()=>0,isBusy:()=>false,isActive:()=>true,busy(){},notice(){},
  gpu:async()=>({status:'IDLE',resident:false}),mutated(){mutations++;}};
const work=createWorkbench({...hooks,observe:(_model,t)=>C.positionsAt(canonical||model,t)});
const plan=[{operation:'ADD',source:0,target:1}],initial=modelBytes(model);
const externalEdit=()=>{canonical={...model};for(const [key,value] of Object.entries(model))
  if(ArrayBuffer.isView(value))canonical[key]=value.slice();
  C.editSymbol(canonical,0,(model.phaseSymbols[0]+1)%64,model.rateSymbols[0]);};
function rejected(action,depth){
  const before=modelBytes(model),world=modelBytes(canonical),calls=mutations;
  assert.throws(action,/Programmet startades inte; molnets data är oförändrade/);
  assert.deepEqual(modelBytes(model),before);assert.deepEqual(modelBytes(canonical),world);
  assert.equal(mutations,calls);assert.equal(work.status().historyDepth,depth);
}
externalEdit();rejected(()=>work.api.executeProgram(plan),0);
canonical=null;assert.equal(work.api.executeProgram(plan).status,'PASS');assert.equal(work.status().historyDepth,1);
externalEdit();rejected(()=>work.api.undoProgram(),1);
canonical=null;assert.equal(work.api.undoProgram().status,'PASS');assert.deepEqual(modelBytes(model),initial);
// Standalone callers without a shared-observation hook retain the normal path.
const standalone=createWorkbench(hooks);
assert.equal(standalone.api.executeProgram(plan).status,'PASS');
assert.equal(standalone.api.undoProgram().status,'PASS');assert.deepEqual(modelBytes(model),initial);
""")

    def test_every_phase_width_bytes_unicode_and_exact_capacity(self):
        self.run_js("""
for(let phaseBits=2;phaseBits<=12;phaseBits++) {
  const m=C.createModel({clouds:2,pointsPerCloud:256,phaseBits,seed:27});
  const before=modelBytes(m), cap=D.capacity(m);
  const payloads=[new Uint8Array(),new TextEncoder().encode('Hej åäö 🌀 雲'),
    Uint8Array.from({length:cap.maxPayloadBytes},(_,i)=>(i*31+17)&255)];
  for(const payload of payloads) {
    D.writePayload(m,1,payload);
    const result=D.readPayload(m,1,{time:27.5});
    assert.equal(result.status,'PASS',`bits ${phaseBits}: ${result.error}`);
    assert.deepEqual(result.bytes,payload);
    assert.equal(result.usedPoints,Math.ceil((12+payload.length)*8/(phaseBits+2)));
  }
  for(const key of ['phases','rates','phaseSymbols','rateSymbols']) {
    const beforeArray=Buffer.from(before[key],'hex');
    const now=m[key];
    assert.deepEqual(Buffer.from(now.buffer,0,256*now.BYTES_PER_ELEMENT),
      beforeArray.subarray(0,256*now.BYTES_PER_ELEMENT));
  }
}
""")

    def test_cross_byte_symbol_layout_matches_big_integer_oracle(self):
        self.run_js("""
// 23 five-bit points contain 14 complete bytes plus 3 padding bits. The oracle
// treats the entire literal frame as one LE integer, independent of byte loops.
const m=C.createModel({clouds:1,pointsPerCloud:23,phaseBits:3});
const frame=[0x47,0x47,0x43,0x31,1,0,0,0,0x8b,0x9e,0xd9,0xd3,0x41,0];
let whole=BigInt('0x'+frame.slice().reverse().map(v=>v.toString(16).padStart(2,'0')).join(''));
D.writePayload(m,0,Uint8Array.of(65));
for(let i=0;i<23;i++) {
  const expected=Number(whole%32n);whole/=32n;
  assert.equal(m.phaseSymbols[i]+m.rateSymbols[i]*8,expected);
}
assert.equal(whole,0n);
const r=D.readPayload(m,0,{time:3});assert.equal(r.status,'PASS',r.error);
assert.deepEqual(Array.from(r.bytes),[65]);
assert.equal(r.capacityBytes,14);assert.equal(r.maxPayloadBytes,2);
""")

    def test_independent_coordinates_decode_payload_without_any_model(self):
        self.run_js("""
// Handwritten frame for ASCII A with independently known IEEE CRC32 d3d99e8b.
const frame=[0x47,0x47,0x43,0x31,1,0,0,0,0x8b,0x9e,0xd9,0xd3,0x41,...new Array(19).fill(0)];
function snapshot(t) {
  const positions=new Float32Array(32*3),references=new Float32Array(9);
  const carrier=.3+.8*t, center=[3,-1,2];
  references.set(center);references.set([3+Math.cos(carrier),-1+Math.sin(carrier),2],3);
  references.set([3,-1,3],6);
  for(let i=0;i<32;i++) {
    const phase=frame[i]&63,rate=frame[i]>>>6;
    const angle=carrier+phase*Math.PI*2/64+[-1.5,-.5,.5,1.5][rate]*t;
    positions.set([3+.8*Math.cos(angle),-1+.8*Math.sin(angle),2+.1],i*3);
  }
  return {positions,references,time:t,clouds:1,pointsPerCloud:32,phaseBits:6};
}
const r=D.decodePayloadFromSnapshots(snapshot(4),snapshot(4.25),0);
assert.equal(r.status,'PASS',r.error);assert.deepEqual(Array.from(r.bytes),[65]);
""")

    def test_readback_ignores_verification_labels_and_rejects_bad_geometry(self):
        self.run_js("""
const m=C.createModel({clouds:2,pointsPerCloud:128,phaseBits:6});
const payload=new TextEncoder().encode('actual data comes from observed geometry');
D.writePayload(m,0,payload);
// Removing all labels must not affect observation-only readback.
delete m.phaseSymbols;delete m.rateSymbols;
const r=D.readPayload(m,0,{time:2});
assert.equal(r.status,'PASS',r.error);assert.deepEqual(r.bytes,payload);
// Change a payload coordinate parameter while keeping the observed header.
m.phases[12]=(m.phases[12]+Math.PI/32)%(2*Math.PI);
const damaged=D.readPayload(m,0,{time:0});
assert.equal(damaged.status,'ERROR');assert.equal(damaged.error,'CRC_MISMATCH');
assert.ok(!Object.hasOwn(damaged,'bytes'));
const a=C.positionsAt(m,0),b=C.positionsAt(m,.25);a.references.fill(0,0,9);
const invalid=D.decodePayloadFromSnapshots(a,b,0);
assert.equal(invalid.status,'ERROR');assert.ok(!Object.hasOwn(invalid,'bytes'));
""")

    def test_noise_and_invalid_headers_return_error_without_plaintext_fallback(self):
        self.run_js("""
const m=C.createModel({clouds:1,pointsPerCloud:256,phaseBits:12});
const payload=Uint8Array.from({length:100},(_,i)=>i);
D.writePayload(m,0,payload);
assert.equal(D.readPayload(m,0,{noise:0}).status,'PASS');
for(const seed of [1,2,97]) {
  const noisy=D.readPayload(m,0,{noise:.05,seed});
  assert.equal(noisy.status,'ERROR');assert.ok(!Object.hasOwn(noisy,'bytes'));
}
C.editSymbol(m,0,0,0);
const bad=D.readPayload(m,0);assert.equal(bad.status,'ERROR');
assert.equal(bad.error,'FRAME_MAGIC_MISMATCH');assert.ok(!Object.hasOwn(bad,'bytes'));
const short=C.createModel({clouds:1,pointsPerCloud:32,phaseBits:6});
D.writePayload(short,0,Uint8Array.of(65));
// In the byte-per-point format, point4 is the low length byte. A declared
// length of255 exceeds the20-byte capacity and must be rejected before use.
C.editSymbol(short,4,63,3);
const badLength=D.readPayload(short,0);assert.equal(badLength.status,'ERROR');
assert.equal(badLength.error,'FRAME_LENGTH_INVALID');assert.ok(!Object.hasOwn(badLength,'bytes'));
""")

    def test_capacity_bounds_reject_before_mutation(self):
        self.run_js("""
const tiny=C.createModel({clouds:1,pointsPerCloud:8,phaseBits:2});
assert.equal(D.capacity(tiny).canFrame,false);
const tinyBefore=modelBytes(tiny);
assert.throws(()=>D.writePayload(tiny,0,new Uint8Array()),RangeError);
assert.deepEqual(modelBytes(tiny),tinyBefore);
const m=C.createModel({clouds:2,pointsPerCloud:32,phaseBits:6}),before=modelBytes(m);
for(const action of [()=>D.writePayload(m,0,new Uint8Array(21)),
  ()=>D.writePayload(m,-1,new Uint8Array()),()=>D.writePayload(m,2,new Uint8Array()),
  ()=>D.writePayload(m,0,[1,2])]) assert.throws(action);
assert.deepEqual(modelBytes(m),before);
m.phases[2]=NaN;const invalidBefore=modelBytes(m);
assert.throws(()=>D.writePayload(m,0,new Uint8Array()),RangeError);
assert.deepEqual(modelBytes(m),invalidBefore);
""")

    def test_pair_operations_match_scalar_oracle_carry_and_exact_inverse(self):
        self.run_js("""
for(let phaseBits=2;phaseBits<=12;phaseBits++) {
  const m=C.createModel({clouds:3,pointsPerCloud:96,phaseBits,seed:29});
  const levels=2**phaseBits,modulus=levels*4;
  C.editSymbol(m,0,levels-1,3);C.editSymbol(m,96,1,0);
  const before=modelBytes(m);
  const values=Array.from(m.phaseSymbols,(p,i)=>p+m.rateSymbols[i]*levels);
  D.pairCloud(m,{operation:'ADD',source:0,target:1});
  for(let j=0;j<96;j++) assert.equal(m.phaseSymbols[96+j]+m.rateSymbols[96+j]*levels,
    (values[j]+values[96+j])%modulus);
  assert.equal(m.phaseSymbols[96],0);assert.equal(m.rateSymbols[96],0);
  D.pairCloud(m,{operation:'SUB',source:0,target:1});
  assert.deepEqual(modelBytes(m),before);
  D.pairCloud(m,{operation:'XOR',source:0,target:1});
  for(let j=0;j<96;j++) assert.equal(m.phaseSymbols[96+j]+m.rateSymbols[96+j]*levels,
    values[j]^values[96+j]);
  D.pairCloud(m,{operation:'XOR',source:0,target:1});
  assert.deepEqual(modelBytes(m),before);
}
""")

    def test_program_reverses_order_and_validates_whole_program_before_mutation(self):
        self.run_js("""
const m=C.createModel({clouds:3,pointsPerCloud:64,phaseBits:6,seed:19});
const payload=new TextEncoder().encode('reversible cloud program');D.writePayload(m,2,payload);
const before=modelBytes(m);
const program=[{operation:'ADD',source:0,target:1},{operation:'XOR',source:1,target:2},
  {operation:'SUB',source:2,target:0},{operation:'ADD',source:0,target:2}];
const done=D.runProgram(m,program);assert.equal(done.symbolUpdates,256);
assert.notDeepEqual(modelBytes(m),before);
D.runProgram(m,program,{inverse:true});assert.deepEqual(modelBytes(m),before);
assert.deepEqual(D.readPayload(m,2,{time:8}).bytes,payload);
for(const bad of [[...program,{operation:'BAD',source:0,target:1}],
  [...program,{operation:'ADD',source:1,target:1}],
  [...program,{operation:'ADD',source:0,target:3}],new Array(65).fill(program[0])]) {
  assert.throws(()=>D.runProgram(m,bad));assert.deepEqual(modelBytes(m),before);
}
assert.throws(()=>D.pairCloud(m,{operation:'ADD',source:0,target:0}));
assert.deepEqual(modelBytes(m),before);
m.rates[128]=99;const corrupt=modelBytes(m);
assert.throws(()=>D.runProgram(m,program),RangeError);
assert.deepEqual(modelBytes(m),corrupt);
""")


def run_capacity_load_probe():
    """Explicit RAM-only payload/precision load probe; not part of test discovery.

    This exercises existing supported configurations without changing limits or
    model code. Times cover complete writes or reads of every cloud. Payload
    generation, comparisons, model construction and noise diagnostics are outside
    the measured operation intervals. No GPU or renderer is started.
    """
    if not NODE:
        raise RuntimeError('Installed Node required for capacity load probe')
    script = r"""
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {deflateRawSync} from 'node:zlib';
import assert from 'node:assert/strict';
const mathSource=readFileSync(process.argv[2],'utf8');
const mathURL='data:text/javascript;base64,'+Buffer.from(mathSource).toString('base64');
const C=await import(mathURL);
const dataSource=readFileSync(process.argv[1],'utf8').replace("'./RelationCloudMath.js'",JSON.stringify(mathURL));
const D=await import('data:text/javascript;base64,'+Buffer.from(dataSource).toString('base64'));
const configurations=[
 {name:'default',clouds:8,pointsPerCloud:256,phaseBits:6},
 {name:'more points, same phase precision',clouds:4,pointsPerCloud:2048,phaseBits:6},
 {name:'maximum payload, high phase precision',clouds:4,pointsPerCloud:2048,phaseBits:12},
 {name:'more cloud frames, high phase precision',clouds:8,pointsPerCloud:1024,phaseBits:12}
];
const times=[0,37.125],trials=5,seeds=[819,20261203,0xdeadbeef];
function payload(length,seed){
 let state=seed>>>0||1;const bytes=new Uint8Array(length);
 for(let i=0;i<length;i++){state^=state<<13;state^=state>>>17;state^=state<<5;bytes[i]=state>>>24;}
 return bytes;
}
function fixture(configuration,seed){
 const model=C.createModel({...configuration,seed});const cap=D.capacity(model);
 const payloads=Array.from({length:configuration.clouds},(_,c)=>payload(cap.maxPayloadBytes,(seed+c*7919)>>>0));
 return {model,cap,payloads};
}
function writeAll(model,payloads){for(let c=0;c<model.clouds;c++)D.writePayload(model,c,payloads[c]);}
function readAll(model,time,options={}){
 return Array.from({length:model.clouds},(_,c)=>D.readPayload(model,c,{time,noise:0,...options}));
}
function readSharedObservations(model,time,{noise=0,seed=819}={}){
 // Experimental composition of existing public functions, not a product-code
 // change. Each decoder sees identical Float32 data for only its own cloud.
 const first=C.transformSnapshot(C.positionsAt(model,time),{noise,seed});
 const second=C.transformSnapshot(C.positionsAt(model,time+.25),{noise,seed:(seed+1)>>>0});
 const slice=(snapshot,c)=>({...snapshot,clouds:1,
  positions:snapshot.positions.subarray(c*model.pointsPerCloud*3,(c+1)*model.pointsPerCloud*3),
  references:snapshot.references.subarray(c*9,(c+1)*9)});
 return Array.from({length:model.clouds},(_,c)=>D.decodePayloadFromSnapshots(slice(first,c),slice(second,c),0));
}
function checkAll(results,payloads,label){
 for(let c=0;c<results.length;c++){
  assert.equal(results[c].status,'PASS',label+': cloud '+c+' '+results[c].error);
  assert.deepEqual(results[c].bytes,payloads[c],label+': cloud '+c+' bytes differ');
  assert.equal(results[c].crc32,D.crc32(payloads[c]),label+': cloud '+c+' CRC differs');
 }
}
function stat(values){const sorted=[...values].sort((a,b)=>a-b);return{median:sorted[Math.floor(sorted.length/2)],min:sorted[0],max:sorted.at(-1),trials:sorted.length};}
const loads=[];
for(const configuration of configurations){
 const warm=fixture(configuration,121);writeAll(warm.model,warm.payloads);checkAll(readAll(warm.model,0),warm.payloads,'warmup');
 checkAll(readSharedObservations(warm.model,0),warm.payloads,'candidate warmup');
 const writeTimes=[],readTimes=times.map(()=>[]),sharedReadTimes=times.map(()=>[]);let last;
 for(let trial=0;trial<trials;trial++){
  const f=fixture(configuration,271+trial*17);last=f;
  let started=performance.now();writeAll(f.model,f.payloads);writeTimes.push(performance.now()-started);
  for(let t=0;t<times.length;t++){
   // Alternate ordering across trials to avoid one implementation always
   // receiving the earlier GC/JIT position. Only reads are inside timings.
   for(const candidate of trial%2?['shared','original']:['original','shared']){
    started=performance.now();
    const reads=candidate==='shared'?readSharedObservations(f.model,times[t]):readAll(f.model,times[t]);
    (candidate==='shared'?sharedReadTimes:readTimes)[t].push(performance.now()-started);
    checkAll(reads,f.payloads,configuration.name+' '+candidate+' trial '+trial+' time '+times[t]);
   }
  }
 }
 const bytes=C.storageBytes(last.model),truth=C.measureReadback(last.model,{time:37.125,noise:0});
 assert.equal(truth.bitErrors,0);assert.equal(truth.symbolErrors,0);
 const joined=Buffer.concat(last.payloads.map(value=>Buffer.from(value)));
 const compressed=deflateRawSync(joined);assert.ok(compressed.byteLength>=joined.byteLength*.98,'fixture unexpectedly compressible');
 loads.push({configuration,pointCount:last.model.count,bitsPerPoint:last.cap.bitsPerPoint,
  framedBytesPerCloud:last.cap.capacityBytes,payloadBytesPerCloud:last.cap.maxPayloadBytes,
  frameBytesTotal:last.model.clouds*last.cap.headerBytes,payloadBytesTotal:joined.byteLength,
  payloadDeflateBytes:compressed.byteLength,payloadDeflateRatio:compressed.byteLength/joined.byteLength,
  modelTypedArrayBytes:bytes.typedArrayBytes,packedCodedBytes:bytes.packedPayloadBytes,
  modelToPackedRatio:bytes.typedArrayBytes/bytes.packedPayloadBytes,
  writeAllCloudsMs:stat(writeTimes),readAllCloudsMs:times.map((time,i)=>({time,...stat(readTimes[i])})),
  candidateSharedReadAllCloudsMs:times.map((time,i)=>({time,...stat(sharedReadTimes[i]),
   originalToCandidateMedianRatio:stat(readTimes[i]).median/stat(sharedReadTimes[i]).median})),
  checkedPayloadReads:trials*times.length*last.model.clouds,byteMismatches:0,crcMismatches:0,
  checkedCodedBits:truth.payloadBits,codedBitErrors:truth.bitErrors,codedSymbolErrors:truth.symbolErrors});
}
const noiseSweep=[];
for(const phaseBits of [6,12]){
 const configuration={clouds:4,pointsPerCloud:2048,phaseBits};
 const f=fixture(configuration,423);writeAll(f.model,f.payloads);
 for(const noise of [0,0.0001,0.001]){
  const outcomes=[];
  for(const seed of seeds){
   const coded=C.measureReadback(f.model,{time:37.125,noise,seed});
   const reads=readAll(f.model,37.125,{noise,seed});
   const shared=readSharedObservations(f.model,37.125,{noise,seed});const errors={};let passed=0;
   for(let c=0;c<reads.length;c++){
    assert.equal(shared[c].status,reads[c].status,'candidate noise status differs');
    assert.equal(shared[c].error,reads[c].error,'candidate noise rejection differs');
    if(reads[c].status==='PASS')assert.deepEqual(shared[c].bytes,reads[c].bytes,'candidate noise bytes differ');
    if(reads[c].status==='PASS'){assert.deepEqual(reads[c].bytes,f.payloads[c]);passed++;}
    else{assert.equal(reads[c].bytes,undefined);errors[reads[c].error]=(errors[reads[c].error]||0)+1;}
   }
   outcomes.push({seed,checkedCodedBits:coded.payloadBits,bitErrors:coded.bitErrors,
    bitErrorRate:coded.bitErrorRate,symbolErrors:coded.symbolErrors,
    phaseErrors:coded.phaseErrors,rateErrors:coded.rateErrors,invalidObservations:coded.invalid,
    payloadFramesPassed:passed,payloadFramesFailed:reads.length-passed,frameErrors:errors});
  }
  const checkedBits=outcomes.reduce((s,r)=>s+r.checkedCodedBits,0),bitErrors=outcomes.reduce((s,r)=>s+r.bitErrors,0);
  noiseSweep.push({configuration,time:37.125,dt:0.25,coordinateNoiseStdDev:noise,trials:outcomes.length,
   checkedCodedBits:checkedBits,bitErrors,aggregateBitErrorRate:bitErrors/checkedBits,
   payloadFramesPassed:outcomes.reduce((s,r)=>s+r.payloadFramesPassed,0),
   payloadFramesFailed:outcomes.reduce((s,r)=>s+r.payloadFramesFailed,0),outcomes});
 }
}
console.log(JSON.stringify({status:'PASS',runtime:process.version,trials,warmupsPerConfiguration:1,
 sourceSha256:{'RelationCloudMath.js':createHash('sha256').update(mathSource).digest('hex'),
  'RelationCloudData.js':createHash('sha256').update(readFileSync(process.argv[1])).digest('hex')},
 loads,noiseSweep,
 scope:'Existing bounds, deterministic incompressible payloads, complete every-cloud geometry/CRC reads. Candidate uses the same public APIs and identical Float32 observations sliced to one cloud per decode; product code unchanged. No rendering, GPU, archive packing, model creation or fixture generation in operation times. Node/JIT/wall-time samples, not process CPU/heap/energy or channel capacity.'}));
"""
    result = subprocess.run(
        [NODE, '--input-type=module', '-e', script, str(MODULE),
         str(MODULE.with_name('RelationCloudMath.js'))],
        cwd=PROJECT, capture_output=True, text=True, timeout=60, check=False,
    )
    if result.returncode:
        raise AssertionError(result.stderr[-7000:])
    return json.loads(result.stdout)


if __name__ == '__main__':
    unittest.main()
