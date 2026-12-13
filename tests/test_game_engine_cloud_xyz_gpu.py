"""Opt-in real-GPU reproducer for the XYZ backend's unresolved Float32 contract.

Run explicitly:
  .\\.venv-windows\\Scripts\\python.exe -X utf8 -B -m tests.test_game_engine_cloud_xyz_gpu --gpu-probe -v

Ordinary unittest discovery skips this hardware probe unless
GG_RUN_XYZ_GPU_PROBE=1 is explicitly supplied. This is a storage primitive,
not an integrated GPU processor: no RV32 fetch, branch, trap or neural training.

Production Geometry/VolumeGeometry provide admission and an independent CPU
endpoint oracle. The shader must match every logical word, axis and padding
field; XYZ bytes are compared and reported, not assumed identical. This minimal
reproducer exists because WGSL f32 and JavaScript Float64 projection can differ.
The shader checks bounds and dirty-point roundtrips; it does not yet implement
the CPU reader's conservative per-read error intervals. CPU endpoint admission
does not prove every intermediate GPU margin. Timing is feasibility evidence,
not an equal-validation CPU/GPU performance claim.
Only owned ArtifactBudget scratch is written; browser/profile/script cleanup
runs on every exit. No model, source tree, screenshot, log or binary is retained.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import os
import tempfile
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget
from backend.game_engine_logic_lab import BrowserGpuRuntime
import backend.game_engine_logic_lab as lab

PROJECT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
CLI_PROBE = "--gpu-probe" in sys.argv
if CLI_PROBE:
    sys.argv.remove("--gpu-probe")
RUN_GPU = CLI_PROBE or os.environ.get("GG_RUN_XYZ_GPU_PROBE") == "1"


FIXTURE_SOURCE = r"""
import assert from 'node:assert/strict';
import * as M from './qml/components/engine/RelationCloudMath.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
assert.equal(V.AXIS_BITS,12);assert.equal(V.BITS_PER_POINT,36);
const cases=[];
for(const [ci,time,steps,near] of [[0,.2,2048,false],[1,17.4,4096,false],[2,99.5,8192,false],[3,24.75,2048,true]]){
 const geometry=G.createGeometry(M.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true});
 geometry.pointSpin.fill(0);
 for(let c=0;c<geometry.clouds;c++)for(let a=0;a<3;a++){
  geometry.cloudSpin[c*3+a]=(.09+.03*a)*(c%2?-1:1);
  geometry.cloudOrbit[c*3+a]=c===geometry.centerCloud?0:(.017+.011*a)*(c%3-1);
 }
 geometry.localPositions=V.createLocalPositions(geometry);
 const wordCount=Math.floor(geometry.count*36/16)-1,words=Uint32Array.from({length:wordCount},(_,i)=>(Math.imul(i,40503)+7919)&65535),
 targets=[0,1,2,3,7,8,9,16,17,35,36,37,127,255,500,1023,2047,wordCount-2];
 for(let j=0;j<targets.length;j++){words[targets[j]]=[0,65535,0,65535,32768,32767][j%6];words[targets[j]+1]=[0,0,65535,65535,32767,32768][j%6];}
 let start=V.read(G.observeGeometry(geometry,time),{wordCount});
 // Nonzero padding catches a shader that accidentally clears fields outside
 // the last written word; zero-only padding would miss that defect.
 const usedBits=wordCount*16,lastAxis=Math.floor(usedBits/12),usedInAxis=usedBits%12;
 if(usedInAxis)start.layout.axisWords[lastAxis]=(start.layout.axisWords[lastAxis]&((1<<usedInAxis)-1))|(0xa5a&~((1<<usedInAxis)-1));
 for(let axis=lastAxis+(usedInAxis?1:0);axis<geometry.count*3;axis++)start.layout.axisWords[axis]=(173+axis)&4095;
 geometry.localPositions=V.projectLocal(words,start.layout,geometry.localPositions);
 if(near){
  for(let id=0;id<geometry.count;id++){
   const off=id*3,cube=V.ballToCube(geometry.localPositions.subarray(off,off+3));
   cube[0]+=.00014;
   if(cube[0]<1&&Math.abs(cube[0])<.99999)geometry.localPositions.set(V.cubeToBall(cube),off);
  }
 }
 const snap=G.observeGeometry(geometry,time),admitted=V.read(snap,{wordCount}),F=snap.pose.frames,inverse=[];
 for(let c=0;c<9;c++){
  const f=c*9,a=F[f],b=F[f+3],cc=F[f+6],d=F[f+1],e=F[f+4],gg=F[f+7],h=F[f+2],i=F[f+5],j=F[f+8];
  const co=[e*j-gg*i,cc*i-b*j,b*gg-cc*e,gg*h-d*j,a*j-cc*h,cc*d-a*gg,d*i-e*h,b*h-a*i,a*e-b*d],det=a*co[0]+b*co[3]+cc*co[6];
  for(const x of co)inverse.push(x/det);
 }
 cases.push({name:'pose-'+ci+(near?'-near-cell-boundary':''),time,steps,wordCount,targets,
  geometry:Object.fromEntries(Object.entries(geometry).map(([k,v])=>[k,ArrayBuffer.isView(v)?Array.from(v):v])),
  initialWords:Array.from(admitted.words),initialMargin:admitted.diagnostics.minMargin,
  pose:[...snap.pose.centers,...snap.pose.frames,...inverse]});
}
console.log(JSON.stringify({cases}));
"""

SHADER = r"""
struct Params { points:u32, clouds:u32, words:u32, steps:u32, targets:u32, pad0:u32,pad1:u32,pad2:u32 }
@group(0) @binding(0) var<storage,read_write> positions:array<f32>;
@group(0) @binding(1) var<storage,read> pose:array<f32>;
@group(0) @binding(2) var<storage,read> targets:array<u32>;
@group(0) @binding(3) var<storage,read_write> stats:array<u32>;
@group(0) @binding(4) var<uniform> p:Params;
fn offset(point:u32,axis:u32)->u32{
 let address=point*3u+axis;
 var x=(address+1u)*0x9e3779b1u;x=x^(x>>16u);
 x=x*0x7feb352du;x=x^(x>>15u);x=x*0x846ca68bu;x=x^(x>>16u);
 return x&4095u;
}
fn readPoint(point:u32)->vec3<u32>{
 let id=(point%p.clouds)*p.points+point/p.clouds;
 let at=id*3u;let cloud=id/p.points;let c=cloud*3u;let f=p.clouds*3u+cloud*9u;
 let inv=p.clouds*12u+cloud*9u;
 let x=positions[at];let y=positions[at+1u];let z=positions[at+2u];
 let wx=((pose[c]+pose[f]*x)+pose[f+3u]*y)+pose[f+6u]*z;
 let wy=((pose[c+1u]+pose[f+1u]*x)+pose[f+4u]*y)+pose[f+7u]*z;
 let wz=((pose[c+2u]+pose[f+2u]*x)+pose[f+5u]*y)+pose[f+8u]*z;
 let d=vec3<f32>(wx-pose[c],wy-pose[c+1u],wz-pose[c+2u]);
 let l=vec3<f32>((pose[inv]*d.x+pose[inv+1u]*d.y)+pose[inv+2u]*d.z,
                (pose[inv+3u]*d.x+pose[inv+4u]*d.y)+pose[inv+5u]*d.z,
                (pose[inv+6u]*d.x+pose[inv+7u]*d.y)+pose[inv+8u]*d.z);
 let maximum=max(max(abs(l.x),abs(l.y)),abs(l.z));var cube=vec3<f32>(0.0);
 if(maximum!=0.0){cube=(l*length(l))/maximum;}
 let q=vec3<i32>(floor((cube+vec3<f32>(1.0))*2048.0));
 if(any(q<vec3<i32>(0))||any(q>vec3<i32>(4095))){stats[0]=stats[0]+1u;}
 stats[2]=stats[2]+1u;
 return vec3<u32>((u32(q.x)-offset(point,0u))&4095u,(u32(q.y)-offset(point,1u))&4095u,(u32(q.z)-offset(point,2u))&4095u);
}
fn writePoint(point:u32,axes:vec3<u32>){
 let id=(point%p.clouds)*p.points+point/p.clouds;let at=id*3u;
 let q=vec3<u32>((axes.x+offset(point,0u))&4095u,(axes.y+offset(point,1u))&4095u,(axes.z+offset(point,2u))&4095u);
 let cube=(vec3<f32>(q)*2.0+vec3<f32>(1.0))/4096.0-vec3<f32>(1.0);
 let radius=length(cube);let maximum=max(max(abs(cube.x),abs(cube.y)),abs(cube.z));
 var next=vec3<f32>(0.0);if(radius!=0.0){next=(cube*maximum)/radius;}
 positions[at]=next.x;positions[at+1u]=next.y;positions[at+2u]=next.z;
 stats[3]=stats[3]+1u;
 let back=readPoint(point);
 if(any(back!=axes)){stats[0]=stats[0]+1u;}
}
fn readWord(index:u32)->u32{
 var bit=index*16u;var written=0u;var value=0u;
 loop{
  if(written>=16u){break;}
  let axis=bit/12u;let shift=bit%12u;let take=min(16u-written,12u-shift);let mask=(1u<<take)-1u;
  let axes=readPoint(axis/3u);
  value=value|(((axes[axis%3u]>>shift)&mask)<<written);
  bit=bit+take;written=written+take;
 }
 return value;
}
fn writeWord(index:u32,value:u32){
 let first=index*16u;let last=first+16u;
 for(var point=first/36u;point<=(last-1u)/36u;point=point+1u){
  let old=readPoint(point);var axes=old;
  for(var axis=0u;axis<3u;axis=axis+1u){
   let cell=point*36u+axis*12u;let lo=max(first,cell);let hi=min(last,cell+12u);
   if(lo<hi){
    let n=hi-lo;let shift=lo-cell;let mask=((1u<<n)-1u)<<shift;
    axes[axis]=(axes[axis]&~mask)|(((value>>(lo-first))&((1u<<n)-1u))<<shift);
   }
  }
  if(any(axes!=old)){writePoint(point,axes);}
 }
}
@compute @workgroup_size(1)
fn run(){
 for(var step=0u;step<p.steps;step=step+1u){
  let at=targets[step%p.targets];
  let low=readWord(at);let high=readWord(at+1u);let old=low|(high<<16u);
  let delta=((step+1u)*0x9e3779b9u)^(step<<16u);
  let next=old+delta;
  writeWord(at,next&65535u);writeWord(at+1u,next>>16u);
  if((readWord(at)|(readWord(at+1u)<<16u))!=next){stats[0]=stats[0]+1u;}
  stats[1]=stats[1]+1u;
  if(stats[0]!=0u){break;}
 }
}
"""

BROWSER_SCRIPT = r"""
(async()=>{
 const r=window.ggLogicLabConfig,result={status:'ERROR'},buffers=[];let device;
 const encode=bytes=>{let s='';for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));return btoa(s);};
 try{
  if(!navigator.gpu){result.status='UNAVAILABLE';return;}
  const adapter=await navigator.gpu.requestAdapter({powerPreference:'high-performance'});
  if(!adapter){result.status='UNAVAILABLE';return;}
  const info=adapter.info||{};
  result.adapter={vendor:String(info.vendor||''),architecture:String(info.architecture||''),description:String(info.description||''),fallback:info.isFallbackAdapter??adapter.isFallbackAdapter??null};
  if(result.adapter.fallback!==false){result.status='HARDWARE_UNVERIFIED';return;}
  const timestamp=adapter.features.has('timestamp-query');
  device=await adapter.requestDevice({requiredFeatures:timestamp?['timestamp-query']:[]});
  device.pushErrorScope('validation');
  const at=performance.now(),module=device.createShaderModule({code:r.shader}),messages=await module.getCompilationInfo();
  if(messages.messages.some(x=>x.type==='error')){result.error='COMPILE';result.messages=messages.messages.map(x=>({type:x.type,line:x.lineNum,message:x.message}));return;}
  const pipeline=await device.createComputePipelineAsync({layout:'auto',compute:{module,entryPoint:'run'}});
  result.compileMs=performance.now()-at;result.cases=[];
  const storage=GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST|GPUBufferUsage.COPY_SRC;
  const make=(size,usage)=>{const b=device.createBuffer({size,usage});buffers.push(b);return b;};
  for(const c of r.cases){
   const initial=Float32Array.from(c.geometry.localPositions),xyz=make(initial.byteLength,storage),
    pose=make(c.pose.length*4,storage),targets=make(c.targets.length*4,storage),
    stats=make(16,storage),params=make(32,GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST),
    xyzRead=make(initial.byteLength,GPUBufferUsage.MAP_READ|GPUBufferUsage.COPY_DST),
    statsRead=make(16,GPUBufferUsage.MAP_READ|GPUBufferUsage.COPY_DST);
   device.queue.writeBuffer(xyz,0,initial);device.queue.writeBuffer(pose,0,Float32Array.from(c.pose));
   device.queue.writeBuffer(targets,0,Uint32Array.from(c.targets));device.queue.writeBuffer(stats,0,new Uint32Array(4));
   device.queue.writeBuffer(params,0,Uint32Array.of(256,9,c.wordCount,c.steps,c.targets.length,0,0,0));
   await device.queue.onSubmittedWorkDone();
   const bind=device.createBindGroup({layout:pipeline.getBindGroupLayout(0),entries:[xyz,pose,targets,stats,params].map((buffer,binding)=>({binding,resource:{buffer}}))});
   let queries=null,resolved=null,timeRead=null;
   if(timestamp){queries=device.createQuerySet({type:'timestamp',count:2});resolved=make(16,GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC);timeRead=make(16,GPUBufferUsage.MAP_READ|GPUBufferUsage.COPY_DST);}
   const began=performance.now(),encoder=device.createCommandEncoder();
   const pass=encoder.beginComputePass(queries?{timestampWrites:{querySet:queries,beginningOfPassWriteIndex:0,endOfPassWriteIndex:1}}:{});
   pass.setPipeline(pipeline);pass.setBindGroup(0,bind);pass.dispatchWorkgroups(1);pass.end();
   encoder.copyBufferToBuffer(xyz,0,xyzRead,0,initial.byteLength);encoder.copyBufferToBuffer(stats,0,statsRead,0,16);
   if(queries){encoder.resolveQuerySet(queries,0,2,resolved,0);encoder.copyBufferToBuffer(resolved,0,timeRead,0,16);}
   device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();const wall=performance.now()-began;
   await xyzRead.mapAsync(GPUMapMode.READ);let raw;
   try{raw=new Uint8Array(xyzRead.getMappedRange()).slice();}finally{xyzRead.unmap();}
   await statsRead.mapAsync(GPUMapMode.READ);let counters;
   try{counters=Array.from(new Uint32Array(statsRead.getMappedRange()));}finally{statsRead.unmap();}
   let gpuMs=null;
   if(timeRead){await timeRead.mapAsync(GPUMapMode.READ);try{const dv=new DataView(timeRead.getMappedRange());gpuMs=Number(dv.getBigUint64(8,true)-dv.getBigUint64(0,true))/1e6;}finally{timeRead.unmap();}}
   if(queries)queries.destroy();
   result.cases.push({name:c.name,steps:c.steps,wallMs:wall,gpuMs,positions:encode(raw),counters,
    actualCoordinateUpdatesPerSecond:gpuMs>0?counters[1]*1000/gpuMs:null});
  }
  const error=await device.popErrorScope();
  if(error){result.error='VALIDATION';result.message=String(error.message).slice(0,1000);return;}
  result.status='PASS';result.gpuBufferBytes=buffers.reduce((n,b)=>n+b.size,0);
 }catch(e){result.error=String(e.message).slice(0,1000);}
 finally{
  for(const b of buffers.reverse())try{b.destroy();}catch{}
  try{device?.destroy();}catch{}
  result.released=true;window.ggLogicLabResult=result;
 }
})();
"""

VERIFY_SOURCE = r"""
import assert from 'node:assert/strict';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
let input='';for await(const s of process.stdin)input+=s;
const {fixtures,result}=JSON.parse(input),out=[];
for(let n=0;n<fixtures.cases.length;n++){
 const c=fixtures.cases[n],r=result.cases[n],geometry={...c.geometry};
 for(const [k,v]of Object.entries(geometry))if(Array.isArray(v))geometry[k]=Float32Array.from(v);
 const initial=G.observeGeometry(geometry,c.time),admitted=V.read(initial,{wordCount:c.wordCount});
 const expected=Uint32Array.from(c.initialWords);
 assert.equal(r.counters[0],0,c.name+' shader read/write errors');
 assert.equal(r.counters[1],c.steps,c.name+' incomplete GPU work');
 for(let step=0;step<c.steps;step++){
  const at=c.targets[step%c.targets.length],before=(expected[at]|(expected[at+1]<<16))>>>0,
   delta=(Math.imul(step+1,0x9e3779b9)^(step<<16))>>>0,next=(before+delta)>>>0;
  expected[at]=next&65535;expected[at+1]=next>>>16;
 }
 const cpuPositions=V.projectLocal(expected,admitted.layout,geometry.localPositions,{preserveUnchanged:true}),
  bytes=Buffer.from(r.positions,'base64'),gpuPositions=new Float32Array(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
 geometry.localPositions=gpuPositions;
 const observed=V.read(G.observeGeometry(geometry,c.time),{wordCount:c.wordCount});
 assert.deepEqual(observed.words,expected,c.name+' CPU endpoint words');
 const cpuGeometry={...geometry,localPositions:cpuPositions},reference=V.read(G.observeGeometry(cpuGeometry,c.time),{wordCount:c.wordCount});
 assert.deepEqual(observed.axisWords,reference.axisWords,c.name+' all axis fields including padding');
 let differences=0,maxAbsolute=0,maxUlp=0;
 const a=new Uint32Array(cpuPositions.buffer),b=new Uint32Array(gpuPositions.buffer);
 for(let i=0;i<gpuPositions.length;i++)if(a[i]!==b[i]){differences++;maxAbsolute=Math.max(maxAbsolute,Math.abs(cpuPositions[i]-gpuPositions[i]));maxUlp=Math.max(maxUlp,Math.abs(a[i]-b[i]));}
 out.push({name:c.name,actualUpdates:c.steps,shaderObservedPointReads:r.counters[2],shaderDirtyPointWrites:r.counters[3],
  endpointWordsEqual:true,allAxisFieldsAndPaddingEqual:true,initialMargin:c.initialMargin,
  endpointMargin:observed.diagnostics.minMargin,xyzFloat32ComponentsDifferent:differences,maxAbsPositionDifference:maxAbsolute,maxUlp,
  gpuMs:r.gpuMs,dispatchAndCopyWallMs:r.wallMs,actualCoordinateAddsPerSecond:r.actualCoordinateUpdatesPerSecond});
}
console.log(JSON.stringify({status:'PASS',cases:out}));
"""

CPU_SOURCE = r"""
import assert from 'node:assert/strict';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
let input='';for await(const s of process.stdin)input+=s;
const {fixture}=JSON.parse(input);
function scene(){return Object.fromEntries(Object.entries(fixture.geometry).map(([k,v])=>[k,Array.isArray(v)?Float32Array.from(v):v]));}
function run(steps){
 const geometry=scene(),began=performance.now(),plan=V.prepareOwnedOperation(geometry,fixture.time,{wordCount:fixture.wordCount});
 let prepareMs,workMs;
 try{
  const scopes=new Map(fixture.targets.map(at=>[at,V.prepareWordScope(plan,[at,at+1])]));
  prepareMs=performance.now()-began;const workBegan=performance.now();
  for(let step=0;step<steps;step++){
   const at=fixture.targets[step%fixture.targets.length],scope=scopes.get(at),source=V.readPrepared(plan,scope),
    old=(source.words[at]|(source.words[at+1]<<16))>>>0,
    delta=(Math.imul(step+1,0x9e3779b9)^(step<<16))>>>0,next=(old+delta)>>>0;
   source.words[at]=next&65535;source.words[at+1]=next>>>16;
   geometry.localPositions=V.projectPrepared(plan,source,scope);
  }
  workMs=performance.now()-workBegan;
 }finally{V.releasePreparedOperation(plan);}
 const fullMs=performance.now()-began,observed=V.read(G.observeGeometry(geometry,fixture.time),{wordCount:fixture.wordCount}),
  expected=Uint32Array.from(fixture.initialWords);
 for(let step=0;step<steps;step++){
  const at=fixture.targets[step%fixture.targets.length],
   next=(((expected[at]|(expected[at+1]<<16))>>>0)+((Math.imul(step+1,0x9e3779b9)^(step<<16))>>>0))>>>0;
  expected[at]=next&65535;expected[at+1]=next>>>16;
 }
 assert.deepEqual(observed.words,expected);
 return {actualUpdates:steps,prepareMs,workMs,prepareAndWorkMs:fullMs,
  actualCoordinateAddsPerSecond:steps*1000/workMs,endpointWordsEqual:true,endpointMargin:observed.diagnostics.minMargin};
}
run(128);
console.log(JSON.stringify({scope:'Same pose0, addresses,32bit additions and delta stream; CPU prepared currentXYZ reads, projected dirtypoint verification;128 warmup on separate scene',...run(fixture.steps)}));
"""


def _run_node(source, payload=None):
    process = subprocess.run(
        [NODE, "--input-type=module", "-e", source], cwd=PROJECT,
        input=None if payload is None else json.dumps(payload),
        capture_output=True, text=True, encoding="utf-8", timeout=20,
    )
    if process.returncode:
        raise AssertionError(process.stderr[-4000:])
    return json.loads(process.stdout)


@unittest.skipUnless(RUN_GPU and NODE, "Opt-in --gpu-probe / GG_RUN_XYZ_GPU_PROBE=1 and installed Node required")
class CoordinateMemoryGpuProbeTests(unittest.TestCase):
    def test_resident_xyz_additions_preserve_words_and_report_float32_differences(self):
        result = proof = cpu = None
        cleanup = {}
        original_popen = subprocess.Popen

        def launch_high_performance(args, *arguments, **keywords):
            # Applied only to this owned probe browser. On hybrid Windows,
            # requestAdapter's preference alone may choose the integrated GPU.
            if isinstance(args, list) and "--headless=new" in args:
                args = [args[0], "--force-high-performance-gpu", *args[1:]]
            return original_popen(args, *arguments, **keywords)

        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            runtime = None
            try:
                fixtures = _run_node(FIXTURE_SOURCE)
                cpu = _run_node(CPU_SOURCE, {"fixture": fixtures["cases"][0]})
                script = scratch.path / "resident-xyz-probe.js"
                script.write_text(BROWSER_SCRIPT, encoding="utf-8")
                with patch.object(lab.subprocess, "Popen", launch_high_performance):
                    try:
                        runtime = BrowserGpuRuntime(timeout_s=45, script_path=script)
                        runtime.open()
                        result = runtime.evaluate({**fixtures, "shader": SHADER})
                    finally:
                        if runtime:
                            runtime.close()
                            cleanup = dict(runtime._cleanup)
                if result.get("status") in ("UNAVAILABLE", "HARDWARE_UNVERIFIED"):
                    self.skipTest("Real WebGPU hardware is unavailable or unverified")
                self.assertEqual(result.get("status"), "PASS",
                                 {key: value for key, value in result.items() if key != "cases"})
                self.assertIs(result["adapter"]["fallback"], False)
                proof = _run_node(VERIFY_SOURCE, {"fixtures": fixtures, "result": result})
                self.assertEqual(proof["status"], "PASS")
                self.assertEqual(sum(row["actualUpdates"] for row in proof["cases"]), 16384)
                self.assertTrue(all(row["endpointWordsEqual"] and row["allAxisFieldsAndPaddingEqual"]
                                    for row in proof["cases"]))
                self.assertTrue(cpu["endpointWordsEqual"])
                self.assertEqual(cpu["actualUpdates"], fixtures["cases"][0]["steps"])
                self.assertTrue(result["released"])
            finally:
                if runtime and not cleanup:
                    runtime.close()
                    cleanup = dict(runtime._cleanup)
                reclaimed = scratch.check_budget()["artifact_bytes"]
                # Short cleanup evidence is also emitted on assertion/error paths.
                print("GG_CLOUD_XYZ_GPU_CLEANUP:" + json.dumps(
                    {"runtimeCleanup": cleanup, "outerScratchBytesBeforeCleanup": reclaimed}))
        self.assertFalse(scratch.path.exists())
        self.assertTrue(cleanup.get("scratch_cleaned"))
        self.assertTrue(cleanup.get("browser_stopped"))
        print("GG_CLOUD_XYZ_GPU:" + json.dumps({
            **proof, "cpuSamePrimitive": cpu, "adapter": result["adapter"],
            "compileMs": result["compileMs"], "gpuBufferBytes": result["gpuBufferBytes"],
            "runtime": result.get("runtime"), "cleanup": cleanup, "outerScratchCleaned": True,
            "outerScratchBytesReclaimed": reclaimed,
            "sourceScope": "Installed Geometry/VolumeGeometry V12bit/36bit format and prepared API; no copied production source",
            "scope": "Four poses, 16384 addressed32bit addition updates; shader re-decodes/project-verifies currentXYZ everyoperation; no persistentdecodedregisters; no fullRV32/Doom/training claim",
            "timingScope": "GPU timestamps exclude compilation/upload; dispatch+copy wall separate; CPU sameprimitive work and preparation separate; not end-to-end application throughput",
            "verificationLimit": "GPU bounds and dirty roundtrips plus independent CPU endpoint admission; conservative per-read GPU error intervals not implemented; timing is not equal-validation CPU/GPU speedup",
        }))


if __name__ == "__main__":
    unittest.main()

