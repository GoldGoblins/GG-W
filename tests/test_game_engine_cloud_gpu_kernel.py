"""Resident GPU protocol/oracles and resource lifecycle, without claiming GPU speed.

Installed Node runs the actual classic browser script in RAM. Mock device tests
check submission/readback/cleanup and failure handling, not WGSL execution.
The separate real Chromium run supplies actual shader/hardware evidence.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest


PROJECT=Path(__file__).resolve().parents[1]
MODULE=PROJECT/'qml/components/engine/RelationCloudGPUKernel.js'
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Installed Node required for actual cloud GPU script checks')
class RelationCloudGPUKernelTests(unittest.TestCase):
    def run_js(self,body):
        script=r"""
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const source=readFileSync(process.argv[1],'utf8');
const pack=words=>{const b=Buffer.alloc(words.length*4);words.forEach((v,i)=>b.writeUInt32LE(v>>>0,i*4));return b.toString('base64');};
const unpack=text=>{const b=Buffer.from(text,'base64');return Array.from({length:b.length/4},(_,i)=>b.readUInt32LE(i*4));};
const initial=[0,1,2,3,4,5,6,7,5,4,3,2,1,0,15,14];
const config=(changes={})=>({schema:'gg.cloud-gpu.request.v1',clouds:2,pointsPerCloud:8,phaseBits:2,
  words:pack(initial),steps:[{operation:'ADD',source:0,target:1}],inverse:false,...changes});
function createRuntime(request,gpu) {
  const sandbox={window:{ggLogicLabConfig:request},navigator:gpu===undefined?{}:{gpu},
    performance,atob,btoa,Uint32Array,Uint8Array,DataView,ArrayBuffer,BigInt,
    GPUBufferUsage:{STORAGE:1,COPY_DST:2,COPY_SRC:4,MAP_READ:8,QUERY_RESOLVE:16},GPUMapMode:{READ:1},
    console:{info(){throw new Error('kernel must not log payload/results');},log(){throw new Error('kernel must not log payload/results');}}};
  vm.createContext(sandbox);
  return {sandbox,async evaluate(request){
    sandbox.window.ggLogicLabConfig=request;
    await vm.runInContext(source,sandbox,{timeout:10000});
    return {result:sandbox.window.ggLogicLabResult,helpers:sandbox.window.ggCloudGPUHelpers};
  },dispose(){const s=sandbox.window.ggCloudGPUSession;if(!s)return;
    for(const o of s.owned)o.destroy();s.device.destroy();delete sandbox.window.ggCloudGPUSession;}};
}
async function run(request,gpu) {
  const runtime=createRuntime(request,gpu),value=await runtime.evaluate(request);
  runtime.dispose();return value;
}
function mockGPU({timestamp=false,wrongMain=false,wrongAudit=false,compileError=false,validationError=false}={}) {
  const calls={writes:0,passes:0,stateCopies:0,backupCopies:0,timestampCopies:0,destroyed:false,buffers:[],queries:[],dispatches:[],adapters:0};
  const writeWords=(buffer,words)=>{const v=new DataView(buffer.data);words.forEach((x,i)=>v.setUint32(i*4,x,true));};
  const expected=[...initial.slice(0,8),...new Array(8).fill(5)];
  let state;
  const device={
    lost:new Promise(()=>{}),addEventListener(){},pushErrorScope(){},
    async popErrorScope(){return validationError?{message:'test validation error'}:null;},
    createBuffer({size,usage}){const b={data:new ArrayBuffer(size),usage,mapped:false,destroyed:false,
      async mapAsync(){assert.equal(this.mapped,false);this.mapped=true;},
      getMappedRange(){assert.equal(this.mapped,true);return this.data;},
      unmap(){assert.equal(this.mapped,true);this.mapped=false;},destroy(){this.destroyed=true;}};
      calls.buffers.push(b);if(usage&1)state=b;return b;},
    createQuerySet(){const q={destroyed:false,destroy(){this.destroyed=true;}};calls.queries.push(q);return q;},
    createShaderModule({code}){return {code,async getCompilationInfo(){return {messages:compileError?[{type:'error'}]:[]};}};},
    async createComputePipelineAsync({compute}){return {code:compute.module.code,getBindGroupLayout(){return {};}};},
    createBindGroup({entries}){assert.equal(entries.length,1);assert.equal(entries[0].resource.buffer,state);return {state};},
    createCommandEncoder(){const commands=[];return {
      beginComputePass(){let pipeline,bind;return {setPipeline(p){pipeline=p;},setBindGroup(_i,b){bind=b;},
        dispatchWorkgroups(n){calls.dispatches.push(n);},end(){commands.push({type:'compute',pipeline,bind});}};},
      resolveQuerySet(_q,_first,_count,target){commands.push({type:'resolve',target});},
      copyBufferToBuffer(from,fromOffset,to,toOffset,size){commands.push({type:'copy',from,fromOffset,to,toOffset,size});},
      finish(){return commands;}};},
    queue:{
      writeBuffer(target,offset,bytes){calls.writes++;new Uint8Array(target.data).set(bytes,offset);},
      submit(batches){for(const commands of batches)for(const command of commands){
        if(command.type==='compute'){
          calls.passes++;const target=command.bind.state,view=new DataView(target.data);
          const code=command.pipeline.code,n=Number(code.match(/if\(j>=(\d+)u\)/)[1]);
          const instructions=[...code.matchAll(/let a(\d+)=state\[(\d+)u\+j\]; let b\d+=state\[(\d+)u\+j\]; state\[[^\]]+\]=\(([^)]+)\) & (\d+)u;/g)];
          assert.ok(instructions.length);
          for(const [,index,source,dest,expression,maskText]of instructions)for(let j=0;j<n;j++){
            const a=view.getUint32((Number(source)+j)*4,true),at=(Number(dest)+j)*4,b=view.getUint32(at,true);
            const mask=Number(maskText),value=expression.includes(' ^ ')?b^a:expression.includes(' - ')?b+mask+1-a:b+a;
            view.setUint32(at,value&mask,true);
          }
          if(calls.passes===1&&wrongMain)view.setUint32(32,view.getUint32(32,true)^1,true);
          if(calls.passes===2&&wrongAudit)view.setUint32(0,view.getUint32(0,true)^1,true);
        }else if(command.type==='resolve'){
          const v=new DataView(command.target.data),start=1000000n;
          v.setBigUint64(0,start,true);v.setBigUint64(8,start+(calls.passes===1?2000000n:3000000n),true);
        }else if(command.type==='copy'){
          new Uint8Array(command.to.data,command.toOffset,command.size).set(new Uint8Array(command.from.data,command.fromOffset,command.size));
          if(command.size===16&&command.from.usage&16)calls.timestampCopies++;
          else if(command.to.usage&8)calls.stateCopies++;
          else calls.backupCopies++;
        }
      }},async onSubmittedWorkDone(){}
    },destroy(){calls.destroyed=true;}
  };
  const adapter={info:{vendor:'test-vendor',architecture:'test-arch',isFallbackAdapter:false},
    features:new Set(timestamp?['timestamp-query']:[]),async requestDevice(){return device;}};
  return {gpu:{async requestAdapter(){calls.adapters++;return adapter;}},calls,expected,getState:()=>Array.from({length:state.data.byteLength/4},(_,i)=>new DataView(state.data).getUint32(i*4,true))};
}
"""+body
        completed=subprocess.run([NODE,'--input-type=module','-e',script,str(MODULE)],cwd=PROJECT,
            capture_output=True,text=True,timeout=30,check=False)
        self.assertEqual(completed.returncode,0,completed.stderr[-7000:])
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def test_exact_little_endian_codec_and_canonical_input(self):
        self.run_js(r"""
const {result,helpers:H}=await run(config());
assert.equal(result.status,'UNAVAILABLE');assert.equal(result.error,'WEBGPU_UNAVAILABLE');
assert.equal(result.words,undefined);
const values=new Uint32Array([0,1,255,256,16383,0x12345678,0xffffffff]);
assert.equal(H.encodeWords(values),pack(Array.from(values)));
assert.deepEqual(Array.from(H.decodeWords(pack(Array.from(values)),values.length)),Array.from(values));
assert.throws(()=>H.decodeWords(pack(initial)+' ',16));
assert.throws(()=>H.decodeWords(pack(initial).replace(/=$/,''),16));
const cfg=H.validateRequest(config());assert.deepEqual(Array.from(cfg.words),initial);
assert.equal(cfg.mask,15);assert.equal(cfg.count,16);
""")

    def test_protocol_bounds_reject_before_adapter_or_allocation(self):
        self.run_js(r"""
let adapterCalls=0;const gpu={requestAdapter(){adapterCalls++;throw new Error('unexpected adapter');}};
const invalid=[config({schema:'wrong'}),config({clouds:0}),config({clouds:17}),
 config({pointsPerCloud:7}),config({clouds:16,pointsPerCloud:2048}),config({phaseBits:1}),config({phaseBits:13}),
 config({inverse:'yes'}),config({steps:[]}),config({steps:new Array(65).fill({operation:'ADD',source:0,target:1})}),
 config({steps:[{operation:'BAD',source:0,target:1}]}),config({steps:[{operation:'ADD',source:0,target:0}]}),
 config({steps:[{operation:'ADD',source:2,target:1}]}),config({steps:[{operation:'ADD',source:0,target:1,extra:1}]}),
 config({words:pack([...initial.slice(0,15),16])}),config({words:'abcd'}),{...config(),extra:true}];
for(const request of invalid){const {result}=await run(request,gpu);assert.equal(result.status,'ERROR');
 assert.equal(result.words,undefined);assert.equal(result.stage,'CONFIG');assert.match(result.error,/^[A-Z_]+$/);}
assert.equal(adapterCalls,0);
""")

    def test_independent_bigint_reference_and_exact_inverse_all_phase_widths(self):
        self.run_js(r"""
const {helpers:H}=await run(config());
const steps=[{operation:'ADD',source:0,target:1},{operation:'XOR',source:1,target:2},
 {operation:'SUB',source:2,target:0},{operation:'ADD',source:2,target:1}];
for(let bits=2;bits<=12;bits++){
 const modulus=2**(bits+2),initial=Array.from({length:24},(_,i)=>(i*197+modulus-1)%modulus);
 const expected=initial.map(BigInt),n=8,big=BigInt(modulus);
 for(const s of steps)for(let j=0;j<n;j++){
  const a=expected[s.source*n+j],at=s.target*n+j,b=expected[at];
  expected[at]=s.operation==='XOR'?b^a:s.operation==='ADD'?(b+a)%big:(b-a+big)%big;
 }
 const settings=H.validateRequest(config({clouds:3,phaseBits:bits,words:pack(initial),steps}));
 const actual=H.reference(settings.words,settings,steps);
 assert.deepEqual(Array.from(actual),expected.map(Number));
 const reversed=H.reference(actual,settings,H.inverseSchedule(steps));
 assert.deepEqual(Array.from(reversed),initial);
}
""")

    def test_single_resident_upload_main_output_inverse_audit_and_cleanup(self):
        result=self.run_js(r"""
const fixture=mockGPU(),{result}=await run(config(),fixture.gpu),calls=fixture.calls;
assert.equal(result.status,'PASS');assert.deepEqual(unpack(result.words),fixture.expected);
assert.equal(result.correctness.mismatches,0);assert.equal(result.correctness.inverseMismatches,0);
assert.equal(result.correctness.checkedWords,16);assert.equal(result.correctness.untouchedCloudMismatches,0);
assert.equal(calls.writes,1);assert.equal(calls.passes,2);assert.equal(calls.stateCopies,2);assert.equal(calls.backupCopies,2);
assert.deepEqual(calls.dispatches,[1,1]);assert.equal(result.uploadCount,1);assert.equal(result.readbackCount,2);
assert.equal(result.hostTransfersBetweenSteps,0);assert.equal(result.residentDuringProgram,true);
assert.equal(result.buffers.stateBytes,64);assert.equal(result.buffers.allocatedBytes,192);
assert.equal(result.timings.gpuMs,null);assert.equal(result.gpuTimingResolved,false);
assert.ok(calls.destroyed&&calls.buffers.every(x=>x.destroyed&&!x.mapped));
for(const key of ['compileMs','uploadMs','computeWallMs','readbackMs','cpuReferenceMs'])
 assert.ok(Number.isFinite(result.timings[key])&&result.timings[key]>=0,key);
console.log(JSON.stringify({status:result.status,checkedWords:result.correctness.checkedWords}));
""")
        self.assertEqual(result,{'status':'PASS','checkedWords':16})

    def test_timestamp_scope_and_query_memory_are_separate_from_data_readback(self):
        self.run_js(r"""
const fixture=mockGPU({timestamp:true}),{result}=await run(config(),fixture.gpu),calls=fixture.calls;
assert.equal(result.status,'PASS');assert.equal(result.timings.gpuMs,2);
assert.equal(result.timings.auditGpuMs,3);assert.equal(result.gpuTimingResolved,true);
assert.equal(result.timestampReadbackCount,2);assert.equal(result.hostTransferBytes.stateReadback,128);
assert.equal(result.hostTransferBytes.timestampReadback,32);assert.equal(result.buffers.queryBufferBytes,32);
assert.equal(result.buffers.allocatedBytes,224);assert.equal(calls.timestampCopies,2);
assert.ok(calls.buffers.every(x=>x.destroyed&&!x.mapped)&&calls.queries.every(x=>x.destroyed));
""")

    def test_first_cloud_program_releases_preceding_hash_only_device(self):
        self.run_js(r"""
const f=mockGPU(),runtime=createRuntime(config(),f.gpu);let retired=0;
runtime.sandbox.window.ggCloudGPUHashSession={device:{destroy(){retired++;}}};
try{
 const first=(await runtime.evaluate(config())).result;
 assert.equal(first.status,'PASS');assert.equal(retired,1);
 assert.equal(runtime.sandbox.window.ggCloudGPUHashSession,undefined);
 assert.equal(f.calls.destroyed,false,'the new compute device remains live');
 assert.deepEqual(f.getState(),unpack(first.words));
}finally{runtime.dispose();}
""")

    def test_following_click_reuses_actual_main_output_without_adapter_or_upload(self):
        self.run_js(r"""
const f=mockGPU(),runtime=createRuntime(config(),f.gpu);
try{
 const first=(await runtime.evaluate(config())).result;
 assert.equal(first.status,'PASS');assert.equal(first.stateReused,false);
 assert.equal(first.residentAfterProgram,true);assert.equal(first.sessionRuns,1);
 assert.deepEqual(f.getState(),unpack(first.words)); // Audit restored MAIN output, not original.
 const second=(await runtime.evaluate(config({words:first.words,inverse:true}))).result;
 assert.equal(second.status,'PASS');assert.equal(second.stateReused,true);
 assert.equal(second.sessionRuns,2);assert.equal(second.cumulativeUploads,1);
 assert.equal(second.uploadCount,0);assert.equal(second.timings.uploadMs,0);
 assert.equal(second.timings.adapterMs,0);assert.equal(second.timings.allocationMs,0);
 assert.equal(second.hostTransferBytes.stateUpload,0);assert.deepEqual(unpack(second.words),initial);
 assert.deepEqual(f.getState(),initial);assert.equal(f.calls.writes,1);assert.equal(f.calls.adapters,1);
 assert.equal(f.calls.destroyed,false);assert.equal(f.calls.buffers.length,3);
}finally{runtime.dispose();}
assert.ok(f.calls.destroyed&&f.calls.buffers.every(b=>b.destroyed&&!b.mapped));
""")

    def test_changed_cpu_input_and_dimensions_reupload_without_silent_stale_reuse(self):
        self.run_js(r"""
const f=mockGPU(),runtime=createRuntime(config(),f.gpu);
try{
 const first=(await runtime.evaluate(config())).result;assert.equal(first.status,'PASS');
 const changed=[...initial];changed[0]=13;
 const second=(await runtime.evaluate(config({words:pack(changed)}))).result;
 assert.equal(second.status,'PASS');assert.equal(second.stateReused,false);
 assert.equal(second.sessionRuns,2);assert.equal(second.cumulativeUploads,2);assert.equal(f.calls.writes,2);
 const third=(await runtime.evaluate(config({phaseBits:3,words:second.words}))).result;
 assert.equal(third.status,'PASS');assert.equal(third.stateReused,false);
 assert.equal(third.sessionRuns,3);assert.equal(third.cumulativeUploads,3);assert.equal(f.calls.adapters,2);
 assert.ok(f.calls.buffers.slice(0,3).every(b=>b.destroyed));
 // A rejected request must also discard the retained device state.
 const bad=(await runtime.evaluate(config({words:'invalid'}))).result;
 assert.equal(bad.status,'ERROR');assert.equal(bad.residentAfterProgram,false);
 assert.equal(runtime.sandbox.window.ggCloudGPUSession,undefined);
 assert.ok(f.calls.buffers.every(b=>b.destroyed));
}finally{runtime.dispose();}
""")

    def test_software_adapter_and_bad_output_fail_without_exposing_or_committing_words(self):
        self.run_js(r"""
let devices=0;const software={async requestAdapter(){return {info:{isFallbackAdapter:true},
 async requestDevice(){devices++;throw new Error('not hardware');}};}};
const unsupported=await run(config(),software);assert.equal(unsupported.result.status,'SOFTWARE_ONLY');
assert.equal(unsupported.result.words,undefined);assert.equal(devices,0);
for(const options of [{wrongMain:true},{wrongAudit:true},{compileError:true},{validationError:true}]){
 const f=mockGPU(options),{result}=await run(config(),f.gpu);
 assert.equal(result.status,'ERROR');assert.equal(result.words,undefined);assert.match(result.error,/^[A-Z_]+$/);
 assert.ok(f.calls.destroyed&&f.calls.buffers.every(x=>x.destroyed&&!x.mapped));
}
""")


if __name__=='__main__':
    unittest.main()
