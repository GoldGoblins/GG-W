"""Isolated generic phase-flow GPU protocol and optional real-hardware proof.

Default tests mock resource/submission behavior and explicitly do not establish
WGSL execution. run_hardware_check() uses installed Chromium and real GPU xyz
readback, with the CPU adder oracle consulted only after geometric decoding.
No application module, UI, defaults or patch version is changed.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
MODULE=PROJECT/'tests/fixtures/RelationPhaseDynamicsProbe.js'
NODE=shutil.which('node')
REQUEST='gg.phase-dynamics.probe.v1'


def gpu_request(experiment, *, ticks=None):
    """An explicit allowlist keeps task labels and expected answers off GPU."""
    return {'schema':REQUEST,**{name:experiment[name] for name in (
        'nodeCount','caseCount','links','pinned','inputPhases','dt')},
        'ticks':experiment['ticks'] if ticks is None else ticks}


def decode_position_bytes(text, count):
    if type(text) is not str or type(count) is not int or not 1<=count<=16384:
        raise ValueError('PHASE_POSITION_ENCODING_INVALID')
    try:
        raw=base64.b64decode(text,validate=True)
    except (ValueError,binascii.Error):
        raise ValueError('PHASE_POSITION_ENCODING_INVALID') from None
    if len(raw)!=count*12 or base64.b64encode(raw).decode('ascii')!=text:
        raise ValueError('PHASE_POSITION_LENGTH_INVALID')
    values=struct.unpack('<'+'f'*(count*3),raw)
    if not all(math.isfinite(value) for value in values):
        raise ValueError('PHASE_POSITION_NONFINITE')
    return values


@unittest.skipUnless(NODE,'Installed Node required for phase browser-script checks')
class RelationPhaseGpuTests(unittest.TestCase):
    def run_js(self,body):
        source=r"""
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const script=readFileSync(process.argv[1],'utf8');
const request=()=>({schema:'gg.phase-dynamics.probe.v1',nodeCount:4,caseCount:4,
 links:[0,0,0,1,1,1,2,2,2,1,2,0],pinned:[1,1,1,0],dt:.025,ticks:256,
 inputPhases:[0,0,0,Math.PI/2,0,0,Math.PI,Math.PI/2,
              0,Math.PI,0,Math.PI/2,0,Math.PI,Math.PI,Math.PI/2]});
function runtime(gpu){
 const sandbox={window:{},navigator:gpu?{gpu}:{},performance,atob,btoa,
  Float32Array,Uint32Array,Uint8Array,DataView,ArrayBuffer,BigInt,
  GPUBufferUsage:{STORAGE:1,COPY_DST:2,COPY_SRC:4,MAP_READ:8,QUERY_RESOLVE:16,UNIFORM:32},
  GPUMapMode:{READ:1},console:{log(){throw Error('must not log inputs or results');},info(){throw Error('must not log inputs or results');}}};
 vm.createContext(sandbox);
 return{sandbox,async evaluate(config){sandbox.window.ggLogicLabConfig=config;
  await vm.runInContext(script,sandbox,{timeout:10000});
  return{result:sandbox.window.ggLogicLabResult,helpers:sandbox.window.ggPhaseDynamicsHelpers};}};
}
function mockGPU({timestamp=false,compileError=false,validationError=false,mapError=false,fallback=false}={}){
 const calls={adapters:0,writes:0,passes:0,projections:0,destroyed:0,scopes:0,buffers:[],queries:[],dispatches:[]};
 const device={lost:new Promise(()=>{}),addEventListener(){},pushErrorScope(){calls.scopes++;},
  async popErrorScope(){calls.scopes--;return validationError?{message:'injected validation failure'}:null;},
  createBuffer({size,usage}){const b={data:new ArrayBuffer(size),usage,destroyed:false,mapped:false,
   async mapAsync(){if(mapError)throw Error('injected map failure');assert.equal(this.mapped,false);this.mapped=true;},
   getMappedRange(){assert.equal(this.mapped,true);return this.data;},
   unmap(){assert.equal(this.mapped,true);this.mapped=false;},destroy(){this.destroyed=true;}};
   calls.buffers.push(b);return b;},
  createQuerySet(){const q={values:[0n,0n],destroyed:false,destroy(){this.destroyed=true;}};calls.queries.push(q);return q;},
  createShaderModule({code}){return{code,async getCompilationInfo(){return{messages:compileError?[{type:'error'}]:[]};}};},
  async createComputePipelineAsync({compute}){return{code:compute.module.code,entryPoint:compute.entryPoint,getBindGroupLayout(){return{};}};},
  createBindGroup({entries}){return{buffers:entries.map(value=>value.resource.buffer)};},
  createCommandEncoder(){const commands=[];return{
   beginComputePass(options){let pipeline,bind;return{setPipeline(value){pipeline=value;},setBindGroup(_i,value){bind=value;},
    dispatchWorkgroups(value){calls.dispatches.push(value);},end(){commands.push({type:'compute',pipeline,bind,options});}};},
   resolveQuerySet(q,_a,_n,target){commands.push({type:'resolve',q,target});},
   copyBufferToBuffer(from,fo,to,offset,size){commands.push({type:'copy',from,fo,to,offset,size});},
   finish(){return commands;}};},
  queue:{writeBuffer(target,offset,bytes){calls.writes++;new Uint8Array(target.data).set(bytes,offset);},
   submit(batches){for(const commands of batches)for(const command of commands){
    if(command.type==='compute'){
     const buffers=command.bind.buffers;
     if(command.pipeline.entryPoint==='advance'){
      const [input,output,links,pins,params]=buffers,src=new DataView(input.data),dst=new DataView(output.data);
      const l=new DataView(links.data),p=new DataView(pins.data),u=new DataView(params.data);
      const n=u.getUint32(0,true),cases=u.getUint32(4,true),dt=u.getFloat32(8,true);
      const writes=command.options?.timestampWrites;
      if(writes?.beginningOfPassWriteIndex!==undefined)writes.querySet.values[0]=1000000n;
      for(let index=0;index<n*cases;index++){
       const node=index%n,angle=src.getFloat32(index*4,true),base=index-node;
       let value=angle;
       if(!p.getUint32(node*4,true)){
        let sum=0;for(let k=0;k<3;k++)sum+=Math.sin(src.getFloat32((base+l.getUint32((node*3+k)*4,true))*4,true)-angle);
        value=angle-dt*sum;
       }
       dst.setFloat32(index*4,value,true);
      }
      calls.passes++;
      if(writes?.endOfPassWriteIndex!==undefined)writes.querySet.values[1]=1000000n+BigInt(calls.passes)*10000n;
     }else{
      assert.equal(command.pipeline.entryPoint,'project');calls.projections++;
      const [input,output,params]=buffers,src=new DataView(input.data),dst=new DataView(output.data),u=new DataView(params.data);
      const n=u.getUint32(0,true),cases=u.getUint32(4,true);
      for(let i=0;i<n*cases;i++){const angle=src.getFloat32(i*4,true);
       dst.setFloat32(i*12,Math.cos(angle),true);dst.setFloat32(i*12+4,Math.sin(angle),true);dst.setFloat32(i*12+8,(i%n)/n,true);}
     }
    }else if(command.type==='resolve'){
     const view=new DataView(command.target.data);view.setBigUint64(0,command.q.values[0],true);view.setBigUint64(8,command.q.values[1],true);
    }else new Uint8Array(command.to.data,command.offset,command.size).set(new Uint8Array(command.from.data,command.fo,command.size));
   }},async onSubmittedWorkDone(){}
  },destroy(){calls.destroyed++;}
 };
 const features=new Set(timestamp?['timestamp-query']:[]);
 const adapter={features,info:{vendor:'protocol-fixture',architecture:'CPU mock, not WGSL',isFallbackAdapter:fallback},
  async requestDevice(){return device;}};
 return{calls,gpu:{async requestAdapter(){calls.adapters++;return adapter;}}};
}
function positions(result){const b=Buffer.from(result.positions,'base64');
 return Array.from({length:b.length/4},(_,i)=>b.readFloatLE(i*4));}
"""+body
        result=subprocess.run([NODE,'--input-type=module','-e',source,str(MODULE)],cwd=PROJECT,
            capture_output=True,text=True,timeout=30,check=False)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_strict_protocol_rejects_answer_fields_and_bounds_before_gpu(self):
        self.run_js(r"""
const f=mockGPU(),rt=runtime(f.gpu),good=request();
const bad=[null,[],{}, {...good,schema:'wrong'},{...good,expected:12},
 {...good,nodeCount:65},{...good,caseCount:257},{...good,ticks:0},{...good,ticks:4097},
 {...good,dt:0},{...good,dt:.051},{...good,dt:NaN},{...good,links:[0]},
 {...good,links:new Array(12).fill(4)},{...good,pinned:[1,1,1,true]},
 {...good,inputPhases:[0]},{...good,inputPhases:new Array(16).fill(Infinity)}];
for(const config of bad){const {result}=await rt.evaluate(config);assert.equal(result.status,'ERROR');assert.equal(result.positions,undefined);}
assert.equal(f.calls.adapters,0);assert.equal(f.calls.buffers.length,0);
""")

    def test_one_fixed_shader_moves_points_without_task_answers_or_opcodes(self):
        self.run_js(r"""
const {result,helpers:H}=await runtime().evaluate(request());assert.equal(result.status,'UNAVAILABLE');
assert.ok(H.phaseShader.includes('sin(source[base+links[node*3u+k]]-angle)'));
assert.ok(H.phaseShader.includes('destination[index]=angle-params.dt*coupling'));
for(const word of ['expected','NAND','ADD','SUB','XOR','caseInputs','outputIndices'])assert.ok(!H.phaseShader.includes(word),word);
assert.ok(H.projectionShader.includes('cos(angle)'));assert.ok(H.projectionShader.includes('sin(angle)'));
const literal=new Float32Array([0,-0,Math.PI,.025]);
assert.equal(Buffer.from(H.leBytes(literal)).toString('hex'),'0000000000000080db0f4940cdcccc3c');
""")

    def test_submission_parity_geometry_readback_and_resource_cleanup(self):
        self.run_js(r"""
for(const ticks of [255,256]){
 const f=mockGPU(),{result}=await runtime(f.gpu).evaluate({...request(),ticks});
 assert.equal(result.status,'PASS');assert.equal(result.positionStride,3);
 assert.equal(result.hostTransfersBetweenTicks,0);assert.equal(result.uploadCount,4);
 assert.equal(f.calls.passes,ticks);assert.equal(f.calls.projections,1);
 const xyz=positions(result),expected=[-1,-1,-1,1];
 for(let c=0;c<4;c++){assert.ok(Math.abs(xyz[(c*4+3)*3]-expected[c])<.001);assert.equal(xyz[(c*4+3)*3+2],.75);}
 assert.equal(result.timings.gpuSequenceMs,null);assert.equal(result.gpuTimingResolved,false);
 assert.equal(f.calls.scopes,0);assert.equal(f.calls.destroyed,1);
 assert.ok(f.calls.buffers.every(value=>value.destroyed&&!value.mapped));assert.equal(result.buffersReleased,true);
 assert.equal(result.buffers.explicitBytes,16*4*2+4*3*4+4*4+16+16*12*2);
}
""")

    def test_no_coupling_leaves_output_unsettled_in_same_generic_rule(self):
        self.run_js(r"""
const config=request();config.links.splice(9,3,3,3,3);
const f=mockGPU(),{result}=await runtime(f.gpu).evaluate(config);assert.equal(result.status,'PASS');
const xyz=positions(result);for(let c=0;c<4;c++)assert.ok(Math.abs(xyz[(c*4+3)*3])<1e-6);
assert.equal(f.calls.passes,config.ticks);
""")

    def test_tick_sequence_timestamps_are_distinct_from_projection_and_wall(self):
        self.run_js(r"""
const f=mockGPU({timestamp:true}),{result}=await runtime(f.gpu).evaluate(request());
assert.equal(result.status,'PASS');assert.equal(result.timings.gpuSequenceMs,2.56);assert.equal(result.gpuTimingResolved,true);
assert.equal(result.buffers.queryBufferBytes,32);assert.equal(result.timing,'GPU_TICK_SEQUENCE_TIMESTAMP_AND_COMPLETED_WALL');
assert.equal(f.calls.projections,1);assert.ok(f.calls.queries.every(value=>value.destroyed));
""")

    def test_failures_never_return_coordinates_and_release_buffers(self):
        self.run_js(r"""
for(const options of [{compileError:true},{validationError:true},{mapError:true},{fallback:true}]){
 const f=mockGPU(options),{result}=await runtime(f.gpu).evaluate(request());
 assert.notEqual(result.status,'PASS');assert.equal(result.positions,undefined);
 assert.ok(f.calls.buffers.every(value=>value.destroyed&&!value.mapped));assert.equal(f.calls.scopes,0);
 assert.equal(f.calls.destroyed,options.fallback?0:1);
}
""")

    def test_position_codec_rejects_noncanonical_nonfinite_or_wrong_sized_readback(self):
        literal=base64.b64encode(struct.pack('<fff',1,0,0)).decode('ascii')
        self.assertEqual(decode_position_bytes(literal,1),(1,0,0))
        for value in [literal+'\n',literal[:-1],'',base64.b64encode(struct.pack('<fff',float('nan'),0,0)).decode('ascii')]:
            with self.assertRaises(ValueError):decode_position_bytes(value,1)
        with self.assertRaises(ValueError):decode_position_bytes(literal,2)


def run_hardware_check():
    """Explicit actual-GPU proof; returns only curated verified observations."""
    from backend.game_engine_logic_lab import BrowserGpuRuntime
    from tests.test_game_engine_cloud_phase_dynamics import build_experiment,decode_positions
    rows=[]
    runtime=BrowserGpuRuntime(script_path=MODULE)
    try:
        runtime.open()
        for offset,disconnected,tick_override in [(0.0,False,None),(.37,False,None),
                                                   (.37,True,None),(.37,False,1)]:
            experiment=build_experiment(width=4,offset=offset,disconnected=disconnected)
            request=gpu_request(experiment,ticks=tick_override)
            assert not {'caseInputs','outputIndices','expected','width'}.intersection(request)
            value=runtime.evaluate(request)
            assert value.get('status')=='PASS',{key:value.get(key) for key in ('status','stage','error')}
            assert value['adapter']['fallback'] is False,value['adapter']
            assert value['adapter']['vendor'],value['adapter']
            assert value.get('configuration')=={key:request[key] for key in (
                'nodeCount','caseCount','ticks','dt')}|{'count':request['nodeCount']*request['caseCount']}
            assert value.get('positionStride')==3 and value.get('tickCount')==request['ticks']
            assert value.get('hostTransfersBetweenTicks')==0 and value.get('buffersReleased') is True
            xyz=decode_position_bytes(value['positions'],experiment['nodeCount']*experiment['caseCount'])
            maximum_radius_error=maximum_pin_error=0.
            for case in range(experiment['caseCount']):
                for node in range(experiment['nodeCount']):
                    index=case*experiment['nodeCount']+node
                    x,y,z=xyz[index*3:index*3+3]
                    maximum_radius_error=max(maximum_radius_error,abs(math.hypot(x,y)-1))
                    assert abs(z-node/experiment['nodeCount'])<1e-6,'PHASE_LAYOUT_POSITION_MISMATCH'
                    if experiment['pinned'][node]:
                        angle=experiment['inputPhases'][index]
                        maximum_pin_error=max(maximum_pin_error,math.hypot(x-math.cos(angle),y-math.sin(angle)))
            assert maximum_radius_error<1e-4 and maximum_pin_error<1e-4,{
                'maximumRadiusError':maximum_radius_error,'maximumPinnedError':maximum_pin_error}
            decoded=decode_positions(xyz,node_count=experiment['nodeCount'],case_count=experiment['caseCount'],
                output_indices=experiment['outputIndices'],reference_index=experiment['referenceIndex'],min_margin=.9)
            values=decoded['values']
            expected=[a+b for a,b in experiment['caseInputs']]
            mismatches=sum(actual!=wanted for actual,wanted in zip(values,expected))
            control=disconnected or tick_override is not None
            if control:
                assert all(actual is None for actual in values),decoded
            else:
                assert mismatches==0 and decoded['unsettledNodes']==0,{
                    'mismatches':mismatches,'unsettledNodes':decoded['unsettledNodes']}
            sample=experiment['caseInputs'].index([7,5])
            rows.append({'offset':offset,'disconnected':disconnected,'earlyTimeControl':tick_override is not None,
                'caseCount':experiment['caseCount'],
                'nodeCount':experiment['nodeCount'],'pointStates':experiment['nodeCount']*experiment['caseCount'],
                'ticks':request['ticks'],'dt':request['dt'],'outputBits':len(experiment['outputIndices']),
                'evolvedNodesPerCase':sum(flag==0 for flag in experiment['pinned']),
                'pinnedNodesPerCase':sum(experiment['pinned']),
                'mismatches':mismatches if not control else None,
                'unsettledNodes':decoded['unsettledNodes'],'minMargin':decoded['minMargin'],
                'maximumRadiusError':maximum_radius_error,'maximumPinnedError':maximum_pin_error,
                'sample7plus5':values[sample],'adapter':value['adapter'],'runtime':value['runtime'],
                'timings':value['timings'],'gpuTimingResolved':value['gpuTimingResolved'],
                'buffers':value['buffers'],'hostTransfersBetweenTicks':value['hostTransfersBetweenTicks'],
                'kernelWallMs':value['kernelWallMs'],'buffersReleased':value['buffersReleased']})
    finally:
        cleanup=runtime.close()
    assert cleanup['browser_stopped'] and cleanup['scratch_cleaned'],cleanup
    sources=[MODULE,PROJECT/'tests/test_game_engine_cloud_phase_dynamics.py',Path(__file__),
             PROJECT/'backend/game_engine_logic_lab.py']
    return {'status':'PASS','rows':rows,'cleanup':cleanup,
        'source_sha256':{str(path.relative_to(PROJECT)).replace('\\','/'):hashlib.sha256(path.read_bytes()).hexdigest() for path in sources},
        'scope':'Same fixed local phase-flow and GPU xyz projection for every operand pair. Geometry readout is compared to CPU addition only after GPU completion. Disconnected topology and a connected one-tick run are negative controls. Not a physical optical device, reversible-computing proof or acceleration benchmark.'}


if __name__=='__main__':
    unittest.main()
