"""SHA-256 input/padding, actual browser script protocol and resource checks.

Mock GPU tests exercise host buffer/codec/lifecycle behavior, not WGSL execution.
run_hardware_check() separately executes actual WGSL on installed Chromium and
compares every digest against Python hashlib; it is deliberately not auto-run.
"""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
MODULE=PROJECT/'qml/components/engine/RelationCloudGPUHashKernel.js'
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Installed Node required for actual hash browser script checks')
class RelationCloudGPUHashKernelTests(unittest.TestCase):
    def run_js(self,body):
        script=r"""
import {readFileSync} from 'node:fs';
import {createHash,webcrypto} from 'node:crypto';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const source=readFileSync(process.argv[1],'utf8');
const bytes=(length)=>Uint8Array.from({length},(_,i)=>(i*73+19)&255);
const base64=value=>Buffer.from(value).toString('base64');
const request=messages=>({schema:'gg.cloud-gpu.hash-request.v1',messages:messages.map(base64)});
const sha=value=>createHash('sha256').update(value).digest('hex');
function runtime(gpu,computeSession){
 const sandbox={window:{},navigator:gpu===undefined?{}:{gpu},crypto:webcrypto,
  performance,atob,btoa,Uint32Array,Uint8Array,DataView,ArrayBuffer,BigInt,
  GPUBufferUsage:{STORAGE:1,COPY_DST:2,COPY_SRC:4,MAP_READ:8,QUERY_RESOLVE:16},GPUMapMode:{READ:1},
  console:{log(){throw Error('kernel must not log payload/results');},info(){throw Error('kernel must not log payload/results');}}};
 if(computeSession)sandbox.window.ggCloudGPUSession=computeSession;
 vm.createContext(sandbox);
 return{sandbox,async evaluate(value){sandbox.window.ggLogicLabConfig=value;
  await vm.runInContext(source,sandbox,{timeout:10000});
  return{result:sandbox.window.ggLogicLabResult,helpers:sandbox.window.ggCloudGPUHashHelpers};
 },dispose(){sandbox.window.ggCloudGPUHashSession?.device.destroy();}};
}
function mockGPU({timestamp=false,wrong=false,compileError=false,validationError=false,fallback=false,mapError=false}={}){
 const calls={adapters:0,writes:0,passes:0,destroyed:0,scopes:0,dispatches:[],buffers:[],queries:[]};
 const device={features:new Set(timestamp?['timestamp-query']:[]),lost:new Promise(()=>{}),
  addEventListener(){},pushErrorScope(){calls.scopes++;},
  async popErrorScope(){calls.scopes--;return validationError?{message:'test-validation'}:null;},
  createBuffer({size,usage}){
   const value={data:new ArrayBuffer(size),usage,destroyed:false,mapped:false,
    async mapAsync(){if(mapError)throw Error('injected map failure');assert.equal(this.mapped,false);this.mapped=true;},
    getMappedRange(){assert.equal(this.mapped,true);return this.data;},
    unmap(){assert.equal(this.mapped,true);this.mapped=false;},destroy(){this.destroyed=true;}};
   calls.buffers.push(value);return value;
  },
  createQuerySet(){const q={destroyed:false,destroy(){this.destroyed=true;}};calls.queries.push(q);return q;},
  createShaderModule({code}){return{code,async getCompilationInfo(){return{messages:compileError?[{type:'error'}]:[]};}};},
  async createComputePipelineAsync({compute}){return{code:compute.module.code,getBindGroupLayout(){return{};}};},
  createBindGroup({entries}){return{entries};},
  createCommandEncoder(){const commands=[];return{
   beginComputePass(){let pipeline,bind;return{setPipeline(value){pipeline=value;},setBindGroup(_i,value){bind=value;},
    dispatchWorkgroups(n){calls.dispatches.push(n);},end(){commands.push({type:'compute',pipeline,bind});}};},
   resolveQuerySet(_q,_offset,_count,target){commands.push({type:'resolve',target});},
   copyBufferToBuffer(from,fo,to,offset,size){commands.push({type:'copy',from,fo,to,offset,size});},
   finish(){return commands;}
  };},
  queue:{writeBuffer(target,offset,data){calls.writes++;new Uint8Array(target.data).set(data,offset);},
   submit(batches){for(const commands of batches)for(const command of commands){
    if(command.type==='compute'){
     calls.passes++;
     // Independent host fixture reconstructs raw bytes from the transferred
     // padding/descriptor buffers. It does NOT pretend to execute the WGSL.
     const [input,desc,out]=command.bind.entries.map(e=>e.resource.buffer);
     const words=new DataView(input.data),descriptors=new DataView(desc.data),output=new DataView(out.data);
     const n=desc.data.byteLength/8;
     assert.ok(command.pipeline.code.includes('arrayLength(&descriptors)/2u'));
     for(let i=0;i<n;i++){
      const start=descriptors.getUint32(i*8,true),blocks=descriptors.getUint32(i*8+4,true);
      const padded=new Uint8Array(blocks*64),view=new DataView(padded.buffer);
      for(let j=0;j<padded.length/4;j++)view.setUint32(j*4,words.getUint32((start+j)*4,true),false);
      const length=Number(view.getBigUint64(padded.length-8,false)/8n);
      const digest=createHash('sha256').update(padded.subarray(0,length)).digest();
      for(let j=0;j<8;j++)output.setUint32(i*32+j*4,digest.readUInt32BE(j*4),true);
     }
     if(wrong)output.setUint32(0,output.getUint32(0,true)^1,true);
    }else if(command.type==='resolve'){
     const view=new DataView(command.target.data);view.setBigUint64(0,1000000n,true);view.setBigUint64(8,3000000n,true);
    }else new Uint8Array(command.to.data,command.offset,command.size).set(new Uint8Array(command.from.data,command.fo,command.size));
   }},async onSubmittedWorkDone(){}
  },destroy(){calls.destroyed++;}
 };
 const adapter={features:device.features,info:{vendor:'protocol-fixture',architecture:'no-WGSL-execution',isFallbackAdapter:fallback},
  async requestDevice(){return device;}};
 return{device,calls,gpu:{async requestAdapter(){calls.adapters++;return adapter;}}};
}
"""+body
        completed=subprocess.run([NODE,'--input-type=module','-e',script,str(MODULE)],cwd=PROJECT,
            capture_output=True,text=True,timeout=30,check=False)
        self.assertEqual(completed.returncode,0,completed.stderr[-7000:])
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def test_strict_request_limits_before_gpu_admission(self):
        self.run_js(r"""
const f=mockGPU(),rt=runtime(f.gpu),valid=request([new Uint8Array()]);
const malformed=[null,[],{}, {...valid,schema:'wrong'},{...valid,extra:1},
 {schema:valid.schema,messages:[]},{schema:valid.schema,messages:new Array(18).fill('')},
 {schema:valid.schema,messages:[1]},{schema:valid.schema,messages:['!!!!']},
 {schema:valid.schema,messages:['AAAAAA=']},{schema:valid.schema,messages:['AAAAAB==']},
 {schema:valid.schema,messages:['AAAAAA==\n']},request([bytes(131073)]),
 request([bytes(131072),bytes(131072),bytes(131072),bytes(131072),bytes(1)])];
for(const bad of malformed){const{result}=await rt.evaluate(bad);
 assert.equal(result.status,'ERROR');assert.equal(result.stage,'CONFIG');assert.equal(result.digests,undefined);
 assert.match(result.error,/^[A-Z_]+$/);
}
assert.equal(f.calls.adapters,0);assert.equal(f.calls.buffers.length,0);assert.equal(f.calls.writes,0);
const {result}=await runtime().evaluate(valid);assert.equal(result.status,'UNAVAILABLE');
assert.equal(result.error,'WEBGPU_UNAVAILABLE');assert.equal(result.digests,undefined);
""")

    def test_nist_padding_boundaries_and_full_64_bit_length_encoding(self):
        self.run_js(r"""
const {helpers:H}=await runtime().evaluate(request([new Uint8Array()]));
const inputs=[new Uint8Array(),new TextEncoder().encode('abc'),...[55,56,63,64,65,257,131072].map(bytes)];
const checked=H.validateRequest(request(inputs));assert.equal(checked.messageCount,9);
const padded=H.padMessages(checked.messages);let offset=0;
for(let i=0;i<inputs.length;i++){
 const n=inputs[i].length,size=Math.ceil((n+9)/64)*64;
 assert.equal(padded.descriptors[i*2],offset);assert.equal(padded.descriptors[i*2+1],size/64);
 const raw=Buffer.alloc(size);
 for(let j=0;j<size/4;j++)raw.writeUInt32BE(padded.words[offset+j],j*4);
 assert.deepEqual(raw.subarray(0,n),Buffer.from(inputs[i]));assert.equal(raw[n],0x80);
 assert.ok(raw.subarray(n+1,size-8).every(x=>x===0));
 assert.equal(raw.readBigUInt64BE(size-8),BigInt(n)*8n);offset+=size/4;
}
assert.equal(offset*4,padded.paddedBytes);
assert.equal(padded.words[16],0x61626380,'abc is parsed as big-endian message words');
const max=H.padMessages([bytes(131072),bytes(131072),bytes(131072),bytes(131072),...new Array(13).fill(new Uint8Array())]);
assert.equal(max.descriptors.length,34);assert.equal(max.paddedBytes,525376);
assert.throws(()=>H.padMessages([new Uint16Array(8)]));
""")

    def test_digest_byte_order_and_published_known_answers(self):
        result=self.run_js(r"""
const f=mockGPU(),rt=runtime(f.gpu),inputs=[new Uint8Array(),new TextEncoder().encode('abc')];
const {result,helpers:H}=await rt.evaluate(request(inputs));
assert.equal(result.status,'PASS');assert.equal(result.correctness.checkedMessages,2);
assert.deepEqual(Array.from(result.digests),inputs.map(sha));
const raw=new ArrayBuffer(32),view=new DataView(raw);
for(let i=0;i<8;i++)view.setUint32(i*4,0x01020304+i,true);
assert.equal(H.digestHex(view,1)[0],'0102030401020305010203060102030701020308010203090102030a0102030b');
assert.throws(()=>H.digestHex(new DataView(new ArrayBuffer(31)),1));
console.log(JSON.stringify({digests:Array.from(result.digests)}));rt.dispose();
""")
        self.assertEqual(result['digests'],[
            'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
            'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'])

    def test_transient_hash_buffers_and_device_reuse_across_batches(self):
        self.run_js(r"""
const f=mockGPU(),rt=runtime(f.gpu),messages=[bytes(55),bytes(56),bytes(65),bytes(257)];
const first=(await rt.evaluate(request(messages))).result;
assert.equal(first.status,'PASS');assert.equal(first.borrowedComputeDevice,false);
assert.equal(first.hashBuffersRetained,false);assert.equal(first.gpuStateBytes,0);
assert.equal(first.persistentSession,true);assert.equal(first.residentAfterJob,true);
assert.deepEqual(Array.from(first.digests),messages.map(sha));
assert.equal(first.uploadCount,2);assert.equal(first.readbackCount,1);
assert.equal(first.buffers.allocatedBytes,first.paddedBytes+messages.length*8+messages.length*64);
assert.equal(f.calls.writes,2);assert.equal(f.calls.passes,1);assert.deepEqual(f.calls.dispatches,[4]);
assert.ok(f.calls.buffers.every(b=>b.destroyed&&!b.mapped));assert.equal(f.calls.destroyed,0);assert.equal(f.calls.scopes,0);
const second=(await rt.evaluate(request([bytes(31)]))).result;
assert.equal(second.status,'PASS');assert.equal(second.timings.adapterMs,0);
assert.equal(f.calls.adapters,1);assert.equal(f.calls.writes,4);assert.equal(f.calls.passes,2);
assert.ok(f.calls.buffers.every(b=>b.destroyed&&!b.mapped));
rt.dispose();assert.equal(f.calls.destroyed,1);
""")

    def test_borrowing_compute_device_preserves_cloud_state_and_ownership(self):
        self.run_js(r"""
const f=mockGPU(),state=new Uint32Array([1,2,3]),shadow=new Uint32Array([4,5,6]),errors=[];
const compute={device:f.device,adapter:{vendor:'protocol-fixture',fallback:false},errors,clouds:3,pointsPerCloud:129,state,shadow};
const rt=runtime(f.gpu,compute),result=(await rt.evaluate(request([bytes(128)]))).result;
assert.equal(result.status,'PASS');assert.equal(result.borrowedComputeDevice,true);assert.equal(result.gpuStateBytes,1548);
assert.equal(f.calls.adapters,0);assert.equal(f.calls.destroyed,0);assert.equal(f.calls.scopes,0);
assert.equal(rt.sandbox.window.ggCloudGPUSession,compute);assert.equal(compute.state,state);assert.equal(compute.shadow,shadow);
assert.deepEqual(Array.from(state),[1,2,3]);assert.deepEqual(Array.from(shadow),[4,5,6]);assert.deepEqual(errors,[]);
assert.equal(rt.sandbox.window.ggCloudGPUHashSession,undefined);
const bad=mockGPU({wrong:true}),borrow={...compute,device:bad.device},badRuntime=runtime(bad.gpu,borrow);
const failed=(await badRuntime.evaluate(request([bytes(128)]))).result;
assert.equal(failed.status,'ERROR');assert.equal(failed.digests,undefined);
assert.equal(failed.error,'HASH_GPU_DIGEST_MISMATCH');assert.equal(bad.calls.destroyed,0);
assert.equal(badRuntime.sandbox.window.ggCloudGPUSession,borrow);
assert.ok(bad.calls.buffers.every(b=>b.destroyed&&!b.mapped));
""")

    def test_compute_device_replaces_obsolete_hash_only_device_without_changing_clouds(self):
        self.run_js(r"""
const hash=mockGPU(),rt=runtime(hash.gpu);
assert.equal((await rt.evaluate(request([bytes(65)]))).result.status,'PASS');
assert.ok(rt.sandbox.window.ggCloudGPUHashSession);assert.equal(hash.calls.destroyed,0);
const compute=mockGPU(),state=new Uint32Array([11,22]);
const session={device:compute.device,adapter:{vendor:'protocol-fixture',fallback:false},errors:[],clouds:2,pointsPerCloud:8,state};
rt.sandbox.window.ggCloudGPUSession=session;
const result=(await rt.evaluate(request([bytes(1)]))).result;
assert.equal(result.status,'PASS');assert.equal(result.borrowedComputeDevice,true);
assert.equal(hash.calls.destroyed,1);assert.equal(compute.calls.destroyed,0);
assert.equal(rt.sandbox.window.ggCloudGPUHashSession,undefined);
assert.equal(rt.sandbox.window.ggCloudGPUSession,session);assert.deepEqual(Array.from(state),[11,22]);
""")

    def test_timestamp_scope_and_gpu_memory_exclude_cloud_buffers(self):
        self.run_js(r"""
const f=mockGPU({timestamp:true}),rt=runtime(f.gpu),result=(await rt.evaluate(request([bytes(64)]))).result;
assert.equal(result.status,'PASS');assert.equal(result.timings.gpuMs,2);assert.equal(result.gpuTimingResolved,true);
assert.equal(result.timestampReadbackCount,1);assert.equal(result.hostTransferBytes.timestampReadback,16);
assert.equal(result.buffers.queryBufferBytes,32);assert.equal(result.hashBufferBytes,128+8+64+32);
assert.equal(result.hostTransferBytes.inputUpload,128);assert.equal(result.hostTransferBytes.descriptorUpload,8);
assert.equal(result.hostTransferBytes.digestReadback,32);assert.ok(result.timings.cpuReferenceMs>=0);
assert.ok(f.calls.buffers.every(b=>b.destroyed&&!b.mapped));assert.ok(f.calls.queries.every(q=>q.destroyed));rt.dispose();
""")

    def test_failed_output_compilation_scope_and_mapping_never_return_digests(self):
        self.run_js(r"""
for(const settings of [{wrong:true},{compileError:true},{validationError:true},{mapError:true}]){
 const f=mockGPU(settings),rt=runtime(f.gpu),result=(await rt.evaluate(request([bytes(65)]))).result;
 assert.equal(result.status,'ERROR');assert.equal(result.digests,undefined);assert.equal(result.residentAfterJob,false);
 assert.equal(result.hashBuffersRetained,false);assert.equal(rt.sandbox.window.ggCloudGPUHashSession,undefined);
 assert.equal(f.calls.destroyed,1);assert.equal(f.calls.scopes,0);
 assert.ok(f.calls.buffers.every(b=>b.destroyed&&!b.mapped));
}
const f=mockGPU({fallback:true}),result=(await runtime(f.gpu).evaluate(request([bytes(1)]))).result;
assert.equal(result.status,'SOFTWARE_ONLY');assert.equal(result.error,'SOFTWARE_ADAPTER');assert.equal(f.calls.buffers.length,0);
const unavailable=(await runtime({async requestAdapter(){return null;}}).evaluate(request([bytes(1)]))).result;
assert.equal(unavailable.status,'UNAVAILABLE');assert.equal(unavailable.error,'WEBGPU_ADAPTER_UNAVAILABLE');
""")


def run_hardware_check():
    """Explicit finite actual-GPU check; keeps only the returned curated summary."""
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    messages=[b'',b'abc']+[bytes((i*73+19)&255 for i in range(n))
                            for n in (55,56,63,64,65,257,131072)]
    req={'schema':'gg.cloud-gpu.hash-request.v1',
         'messages':[base64.b64encode(m).decode('ascii') for m in messages]}
    runtime=BrowserGpuRuntime(script_path=MODULE)
    try:
        runtime.open()
        first=runtime.evaluate(req)
        assert first.get('status')=='PASS', {key:first.get(key) for key in ('status','stage','error')}
        assert first['digests']==[hashlib.sha256(m).hexdigest() for m in messages]
        assert first['adapter']['fallback'] is False
        second=runtime.evaluate({'schema':req['schema'],'messages':[base64.b64encode(b'GG manifest second batch').decode('ascii')]})
        assert second.get('status')=='PASS', {key:second.get(key) for key in ('status','stage','error')}
        assert second['digests']==[hashlib.sha256(b'GG manifest second batch').hexdigest()]
        assert second['timings']['adapterMs']==0
        summary={'status':'PASS','messages':len(messages),'totalBytes':sum(map(len,messages)),
            'lengths':list(map(len,messages)),'messageBatches':2,'mismatches':0,'adapter':first['adapter'],
            'firstTimings':first['timings'],'secondTimings':second['timings'],
            'gpuTimingResolved':first['gpuTimingResolved'],'hashBufferBytes':first['hashBufferBytes'],
            'transientBuffersRetained':first['hashBuffersRetained'],'runtime':first['runtime']}
    finally:
        cleanup=runtime.close()
    assert cleanup['browser_stopped'] and cleanup['scratch_cleaned'], cleanup
    return {**summary,'cleanup':cleanup}


if __name__=='__main__':
    unittest.main()
