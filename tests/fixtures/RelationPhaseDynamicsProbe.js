/* Isolated phase-flow experiment, never loaded by the application.
 * One generic local rule evolves every nonpinned point from three observed
 * neighbor phases. Circuit topology and pinned phases are input data; no
 * arithmetic task, expected answer or per-gate opcode reaches the shader.
 * This finite-precision relaxation model makes no reversibility, energy or
 * general acceleration claim. The readback contains GPU-projected xyz only.
 */
(async()=>{
    'use strict';
    const REQUEST='gg.phase-dynamics.probe.v1',RESULT='gg.phase-dynamics.result.v1';
    const started=performance.now();
    const report={schema:RESULT,status:'ERROR',stage:'CONFIG',energy:'NOT_MEASURED',reversibility:'NOT_PROVED'};
    const owned=[],errors=[];let device=null,scope=false;
    function requireValue(ok,code){if(!ok)throw new Error(code);}
    function integer(value,lo,hi,code){requireValue(Number.isInteger(value)&&value>=lo&&value<=hi,code);return value;}
    function validateRequest(raw){
        requireValue(raw&&typeof raw==='object'&&!Array.isArray(raw)
            &&Object.keys(raw).sort().join('|')==='caseCount|dt|inputPhases|links|nodeCount|pinned|schema|ticks',
            'PHASE_REQUEST_FIELDS_INVALID');
        requireValue(raw.schema===REQUEST,'PHASE_REQUEST_SCHEMA_INVALID');
        const nodeCount=integer(raw.nodeCount,1,64,'PHASE_NODE_COUNT_INVALID');
        const caseCount=integer(raw.caseCount,1,256,'PHASE_CASE_COUNT_INVALID'),count=nodeCount*caseCount;
        requireValue(count<=16384,'PHASE_POINT_BUDGET_EXCEEDED');
        const ticks=integer(raw.ticks,1,4096,'PHASE_TICK_BUDGET_INVALID');
        requireValue(typeof raw.dt==='number'&&Number.isFinite(raw.dt)&&raw.dt>0&&raw.dt<=.05,
            'PHASE_TIME_STEP_INVALID');
        requireValue(Array.isArray(raw.links)&&raw.links.length===nodeCount*3
            &&raw.links.every(value=>Number.isInteger(value)&&value>=0&&value<nodeCount),'PHASE_LINKS_INVALID');
        requireValue(Array.isArray(raw.pinned)&&raw.pinned.length===nodeCount
            &&raw.pinned.every(value=>value===0||value===1),'PHASE_PIN_FLAGS_INVALID');
        requireValue(Array.isArray(raw.inputPhases)&&raw.inputPhases.length===count
            &&raw.inputPhases.every(value=>typeof value==='number'&&Number.isFinite(value)&&Math.abs(value)<=100),
            'PHASE_INPUT_INVALID');
        return {nodeCount,caseCount,count,ticks,dt:Math.fround(raw.dt),
            links:Uint32Array.from(raw.links),pinned:Uint32Array.from(raw.pinned),
            inputPhases:Float32Array.from(raw.inputPhases)};
    }
    function leBytes(array){
        const bytes=new Uint8Array(array.length*4),view=new DataView(bytes.buffer);
        const floats=array instanceof Float32Array;
        requireValue(floats||array instanceof Uint32Array,'PHASE_TYPED_ARRAY_INVALID');
        for(let i=0;i<array.length;i++){
            if(floats)view.setFloat32(i*4,array[i],true);else view.setUint32(i*4,array[i],true);
        }
        return bytes;
    }
    function encodeBytes(bytes){
        let value='';for(let i=0;i<bytes.length;i+=16384)value+=String.fromCharCode(...bytes.subarray(i,i+16384));
        return btoa(value);
    }
    // Both shader strings are invariant across circuits, operands and cases.
    const phaseShader=`
struct Params { nodes:u32, cases:u32, dt:f32, padding:u32 }
@group(0) @binding(0) var<storage, read> source:array<f32>;
@group(0) @binding(1) var<storage, read_write> destination:array<f32>;
@group(0) @binding(2) var<storage, read> links:array<u32>;
@group(0) @binding(3) var<storage, read> pinned:array<u32>;
@group(0) @binding(4) var<uniform> params:Params;
@compute @workgroup_size(64)
fn advance(@builtin(global_invocation_id) id:vec3<u32>){
    let index=id.x;if(index>=params.nodes*params.cases){return;}
    let node=index%params.nodes;let base=index-node;let angle=source[index];
    if(pinned[node]!=0u){destination[index]=angle;return;}
    var coupling=0.0;
    for(var k=0u;k<3u;k++){
        coupling+=sin(source[base+links[node*3u+k]]-angle);
    }
    destination[index]=angle-params.dt*coupling;
}`;
    const projectionShader=`
struct Params { nodes:u32, cases:u32, dt:f32, padding:u32 }
@group(0) @binding(0) var<storage, read> phases:array<f32>;
@group(0) @binding(1) var<storage, read_write> positions:array<f32>;
@group(0) @binding(2) var<uniform> params:Params;
@compute @workgroup_size(64)
fn project(@builtin(global_invocation_id) id:vec3<u32>){
    let index=id.x;if(index>=params.nodes*params.cases){return;}
    let angle=phases[index];let at=index*3u;
    positions[at]=cos(angle);positions[at+1u]=sin(angle);
    positions[at+2u]=f32(index%params.nodes)/f32(params.nodes);
}`;
    window.ggPhaseDynamicsHelpers=Object.freeze({validateRequest,leBytes,phaseShader,projectionShader});
    try{
        const config=validateRequest(window.ggLogicLabConfig);
        report.configuration={nodeCount:config.nodeCount,caseCount:config.caseCount,count:config.count,
            ticks:config.ticks,dt:config.dt};
        if(!navigator.gpu){report.status='UNAVAILABLE';report.error='WEBGPU_UNAVAILABLE';return;}
        report.stage='ADAPTER';const adapterStart=performance.now();
        const adapter=await navigator.gpu.requestAdapter({powerPreference:'high-performance'});
        if(!adapter){report.status='UNAVAILABLE';report.error='WEBGPU_ADAPTER_UNAVAILABLE';return;}
        const info=adapter.info||{};
        const fallback=info.isFallbackAdapter===true||adapter.isFallbackAdapter===true?true
            :info.isFallbackAdapter===false||adapter.isFallbackAdapter===false?false:null;
        report.adapter={vendor:String(info.vendor||''),architecture:String(info.architecture||''),
            device:String(info.device||''),description:String(info.description||''),fallback};
        if(fallback===true){report.status='SOFTWARE_ONLY';report.error='SOFTWARE_ADAPTER';return;}
        const timestamp=adapter.features.has('timestamp-query');
        device=await adapter.requestDevice({requiredFeatures:timestamp?['timestamp-query']:[]});
        const adapterMs=performance.now()-adapterStart;
        device.addEventListener('uncapturederror',()=>errors.push('PHASE_UNCAPTURED_GPU_ERROR'));
        device.lost.then(info=>{if(info.reason!=='destroyed')errors.push('PHASE_GPU_DEVICE_LOST');});
        device.pushErrorScope('validation');scope=true;
        function buffer(size,usage){const value=device.createBuffer({size,usage});owned.push(value);return value;}
        report.stage='ALLOCATE';const allocationStart=performance.now();
        const stateBytes=config.count*4,positionBytes=config.count*12;
        const first=buffer(stateBytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
        const second=buffer(stateBytes,GPUBufferUsage.STORAGE);
        const links=buffer(config.links.byteLength,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
        const pins=buffer(config.pinned.byteLength,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
        const params=buffer(16,GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST);
        const positions=buffer(positionBytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC);
        const staging=buffer(positionBytes,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
        const queries=timestamp?device.createQuerySet({type:'timestamp',count:2}):null;
        if(queries)owned.push(queries);
        const resolved=timestamp?buffer(16,GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC):null;
        const queryRead=timestamp?buffer(16,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ):null;
        const allocationMs=performance.now()-allocationStart;
        report.buffers={stateBytes:stateBytes*2,linksBytes:config.links.byteLength,pinnedBytes:config.pinned.byteLength,
            uniformBytes:16,positionBytes,stagingBytes:positionBytes,queryBufferBytes:timestamp?32:0,
            explicitBytes:stateBytes*2+config.links.byteLength+config.pinned.byteLength+16+positionBytes*2+(timestamp?32:0),
            scope:'Explicit experiment buffers only; CPU inputs/readback, driver allocations, compiled pipelines and browser memory are additional.'};
        report.stage='COMPILE';const compileStart=performance.now();
        async function pipeline(code,entryPoint){
            const module=device.createShaderModule({code});const info=await module.getCompilationInfo();
            requireValue(!info.messages.some(value=>value.type==='error'),'PHASE_SHADER_COMPILATION_FAILED');
            return device.createComputePipelineAsync({layout:'auto',compute:{module,entryPoint}});
        }
        const evolve=await pipeline(phaseShader,'advance'),project=await pipeline(projectionShader,'project');
        const phaseBind=(a,b)=>device.createBindGroup({layout:evolve.getBindGroupLayout(0),entries:[
            {binding:0,resource:{buffer:a}},{binding:1,resource:{buffer:b}},
            {binding:2,resource:{buffer:links}},{binding:3,resource:{buffer:pins}},
            {binding:4,resource:{buffer:params}}]});
        const phases=[phaseBind(first,second),phaseBind(second,first)];
        const finalState=config.ticks%2?second:first;
        const projection=device.createBindGroup({layout:project.getBindGroupLayout(0),entries:[
            {binding:0,resource:{buffer:finalState}},{binding:1,resource:{buffer:positions}},
            {binding:2,resource:{buffer:params}}]});
        const compileMs=performance.now()-compileStart;
        report.stage='UPLOAD';const uploadStart=performance.now();
        const parameterBytes=new Uint8Array(16),parameterView=new DataView(parameterBytes.buffer);
        parameterView.setUint32(0,config.nodeCount,true);parameterView.setUint32(4,config.caseCount,true);
        parameterView.setFloat32(8,config.dt,true);
        device.queue.writeBuffer(first,0,leBytes(config.inputPhases));
        device.queue.writeBuffer(links,0,leBytes(config.links));
        device.queue.writeBuffer(pins,0,leBytes(config.pinned));
        device.queue.writeBuffer(params,0,parameterBytes);
        await device.queue.onSubmittedWorkDone();const uploadMs=performance.now()-uploadStart;
        report.stage='MOTION';const integrationStart=performance.now(),encoder=device.createCommandEncoder();
        for(let tick=0;tick<config.ticks;tick++){
            const timestampWrites=timestamp&&(tick===0||tick===config.ticks-1)
                ?{querySet:queries,...(tick===0?{beginningOfPassWriteIndex:0}:{}),
                    ...(tick===config.ticks-1?{endOfPassWriteIndex:1}:{})}:null;
            const pass=encoder.beginComputePass(timestampWrites?{timestampWrites}:{});
            pass.setPipeline(evolve);pass.setBindGroup(0,phases[tick%2]);
            pass.dispatchWorkgroups(Math.ceil(config.count/64));pass.end();
        }
        if(timestamp){encoder.resolveQuerySet(queries,0,2,resolved,0);
            encoder.copyBufferToBuffer(resolved,0,queryRead,0,16);}
        device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();
        const integrationWallMs=performance.now()-integrationStart;
        let gpuSequenceMs=null,queryReadbackMs=0;
        if(timestamp){
            const began=performance.now();await queryRead.mapAsync(GPUMapMode.READ);
            try{const values=new DataView(queryRead.getMappedRange());
                gpuSequenceMs=Number(values.getBigUint64(8,true)-values.getBigUint64(0,true))/1e6;
                requireValue(Number.isFinite(gpuSequenceMs)&&gpuSequenceMs>=0,'PHASE_TIMESTAMP_INVALID');
            }finally{queryRead.unmap();}
            queryReadbackMs=performance.now()-began;
        }
        report.stage='PROJECTION';const projectionStart=performance.now(),projectionEncoder=device.createCommandEncoder();
        const projectionPass=projectionEncoder.beginComputePass();projectionPass.setPipeline(project);
        projectionPass.setBindGroup(0,projection);projectionPass.dispatchWorkgroups(Math.ceil(config.count/64));projectionPass.end();
        projectionEncoder.copyBufferToBuffer(positions,0,staging,0,positionBytes);
        device.queue.submit([projectionEncoder.finish()]);await device.queue.onSubmittedWorkDone();
        const projectionWallMs=performance.now()-projectionStart;
        report.stage='READBACK';const readStart=performance.now();await staging.mapAsync(GPUMapMode.READ);
        let bytes;
        try{bytes=new Uint8Array(staging.getMappedRange()).slice();
            const view=new DataView(bytes.buffer);
            for(let i=0;i<config.count*3;i++)requireValue(Number.isFinite(view.getFloat32(i*4,true)),'PHASE_NONFINITE_POSITION');
        }finally{staging.unmap();}
        const readbackMs=performance.now()-readStart;
        const validation=await device.popErrorScope();scope=false;
        requireValue(!validation&&!errors.length,'PHASE_GPU_VALIDATION_FAILED');
        report.positions=encodeBytes(bytes);report.positionStride=3;
        report.timings={adapterMs,allocationMs,compileMs,uploadMs,integrationWallMs,projectionWallMs,readbackMs,
            gpuSequenceMs,queryReadbackMs};
        report.gpuTimingResolved=timestamp&&gpuSequenceMs>=1;
        report.timing=timestamp?'GPU_TICK_SEQUENCE_TIMESTAMP_AND_COMPLETED_WALL':'COMPLETED_WALL_ONLY';
        report.uploadCount=4;report.positionReadbackCount=1;report.hostTransfersBetweenTicks=0;
        report.tickCount=config.ticks;report.workgroupSize=64;
        report.limitations=[
            'An isolated directed phase-relaxation model, not an installed cloud-engine feature or a physical optical device.',
            'Generic local phase coupling evolves the state. Topology and pinned initial phases are inputs; expected sums and arithmetic opcodes are absent.',
            'GPU timestamps cover the whole tick sequence and inter-pass gaps, excluding projection; not one arithmetic operation or a speedup benchmark.',
            'Finite Float32 relaxation and geometry thresholding are not proved reversible. Energy was not measured.'
        ];
        report.status='PASS';report.stage='COMPLETE';
    }catch(error){
        const code=String(error?.message||'');report.status='ERROR';
        report.error=/^[A-Z][A-Z0-9_]{0,80}$/.test(code)?code:'PHASE_GPU_EXECUTION_FAILED';
        delete report.positions;
    }finally{
        if(device&&scope){try{await device.popErrorScope();}catch{}}
        for(const value of owned.slice().reverse()){try{value.destroy();}catch{}}
        if(device){try{device.destroy();}catch{}}
        report.buffersReleased=true;report.kernelWallMs=performance.now()-started;
        window.ggLogicLabResult=report;
    }
})();
