/* W = F F^T from bounded XYZ or up to 32 geometry/motion channels. Three
 * dispatches, O(N*channels) storage/work. No dense independent weights.
 * This device belongs to this job; other resident cloud devices are untouched. */
(async()=>{
    'use strict';
    const report={schema:'gg.cloud-gpu.matrix-result.v1',status:'ERROR',energy:'NOT_MEASURED'};
    const start=performance.now(),buffers=[];let device=null,scope=false,queries=null;
    const need=(ok,code)=>{if(!ok)throw new Error(code);};
    function decode(text,count,bound){
        need(typeof text==='string'&&text.length===4*Math.ceil(count*4/3)&&/^[A-Za-z0-9+/]*={0,2}$/.test(text),'MATRIX_ENCODING_INVALID');
        let raw;try{raw=atob(text);}catch{throw new Error('MATRIX_ENCODING_INVALID');}
        need(raw.length===count*4&&btoa(raw)===text,'MATRIX_ENCODING_INVALID');
        const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0)),view=new DataView(bytes.buffer),out=new Float32Array(count);
        for(let i=0;i<count;i++){const v=view.getFloat32(i*4,true);need(Number.isFinite(v)&&Math.abs(v)<=bound,'MATRIX_PACKED_VALUE_INVALID');out[i]=v;}return out;
    }
    function validate(r){
        need(r&&typeof r==='object'&&!Array.isArray(r),'MATRIX_REQUEST_FIELDS_INVALID');
        if(r.schema==='gg.cloud-gpu.matrix-request.v2'){
            need(Object.keys(r).sort().join('|')==='channels|count|features|input|schema','MATRIX_REQUEST_FIELDS_INVALID');
            need(Number.isInteger(r.count)&&r.count>=1&&r.count<=8192,'MATRIX_COUNT_INVALID');
            need(Number.isInteger(r.channels)&&r.channels>=1&&r.channels<=32,'MATRIX_CHANNEL_COUNT_INVALID');
            return {positions:decode(r.features,r.count*r.channels,16),input:decode(r.input,r.count,1),channels:r.channels,v2:true};
        }
        need(Object.keys(r).sort().join('|')==='input|positions|schema','MATRIX_REQUEST_FIELDS_INVALID');
        need(r.schema==='gg.cloud-gpu.matrix-request.v1','MATRIX_REQUEST_SCHEMA_INVALID');
        need(Array.isArray(r.input)&&r.input.length>=1&&r.input.length<=8192,'MATRIX_COUNT_INVALID');
        need(Array.isArray(r.positions)&&r.positions.length===r.input.length*3,'MATRIX_POSITIONS_INVALID');
        const valid=(v,limit)=>typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=limit&&Math.fround(v)===v;
        need(r.positions.every(v=>valid(v,16)),'MATRIX_POSITION_INVALID');need(r.input.every(v=>valid(v,1)),'MATRIX_INPUT_INVALID');return {...r,channels:3,v2:false};
    }
    function encode(array){let s='';for(let i=0;i<array.length;i+=16384)s+=String.fromCharCode(...array.subarray(i,i+16384));return btoa(s);}
    const shader=`
struct Params {count:u32,groups:u32,channels:u32,pad1:u32}
@group(0) @binding(0) var<storage,read> positions:array<f32>;
@group(0) @binding(1) var<storage,read> stimulus:array<f32>;
@group(0) @binding(2) var<storage,read_write> partial:array<f32>;
@group(0) @binding(3) var<storage,read_write> output:array<f32>;
@group(0) @binding(4) var<storage,read_write> moments:array<f32>;
@group(0) @binding(5) var<uniform> p:Params;
var<workgroup> scratch:array<f32,256>;
@compute @workgroup_size(256)
fn reduce(@builtin(local_invocation_index) lane:u32,@builtin(workgroup_id) group:vec3<u32>){
    let i=group.x*256u+lane;let a=group.y;
    scratch[lane]=0.0;
    if(i<p.count){scratch[lane]=positions[p.channels*i+a]*stimulus[i];}
    workgroupBarrier();
    for(var stride=128u;stride>0u;stride=stride/2u){
        if(lane<stride){scratch[lane]=scratch[lane]+scratch[lane+stride];}
        workgroupBarrier();
    }
    if(lane==0u){partial[p.channels*group.x+a]=scratch[0];}
}
@compute @workgroup_size(1)
fn finalize(@builtin(workgroup_id) group:vec3<u32>){
    let a=group.x;var sum=0.0;
    for(var g=0u;g<p.groups;g++){sum=sum+partial[p.channels*g+a];}
    moments[a]=sum;
}
@compute @workgroup_size(64)
fn multiply(@builtin(global_invocation_id) id:vec3<u32>){
    let i=id.x;if(i>=p.count){return;}
    var sum=0.0;for(var a=0u;a<p.channels;a++){sum=sum+positions[p.channels*i+a]*moments[a];}output[i]=sum;
}`;
    window.ggCloudMatrixHelpers=Object.freeze({validate,shader});
    try{
        const r=validate(window.ggLogicLabConfig),n=r.input.length,d=r.channels,groups=Math.ceil(n/256);report.count=n;
        if(r.v2){report.schema='gg.cloud-gpu.matrix-result.v2';report.channels=d;}
        if(!navigator.gpu){report.status='UNAVAILABLE';report.error='WEBGPU_UNAVAILABLE';return;}
        const adapterAt=performance.now(),adapter=await navigator.gpu.requestAdapter({powerPreference:'high-performance'});
        if(!adapter){report.status='UNAVAILABLE';report.error='WEBGPU_ADAPTER_UNAVAILABLE';return;}
        const info=adapter.info||{},fallback=info.isFallbackAdapter===true||adapter.isFallbackAdapter===true?true:
            info.isFallbackAdapter===false||adapter.isFallbackAdapter===false?false:null;
        if(fallback!==false){report.status=fallback?'SOFTWARE_ONLY':'UNAVAILABLE';report.error='MATRIX_HARDWARE_UNVERIFIED';return;}
        const timestamp=adapter.features.has('timestamp-query');device=await adapter.requestDevice({requiredFeatures:timestamp?['timestamp-query']:[]});
        report.adapter={vendor:String(info.vendor||''),architecture:String(info.architecture||''),fallback};
        report.timings={adapterMs:performance.now()-adapterAt};const failures=[];
        device.addEventListener('uncapturederror',()=>failures.push('MATRIX_GPU_ERROR'));
        device.lost.then(info=>{if(info.reason!=='destroyed')failures.push('MATRIX_DEVICE_LOST');});
        device.pushErrorScope('validation');scope=true;
        const allocationAt=performance.now();let bytes=0;
        const make=(size,usage)=>{const b=device.createBuffer({size,usage});buffers.push(b);bytes+=size;return b;};
        const pos=make(n*d*4,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST),input=make(n*4,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
        const partial=make(groups*d*4,GPUBufferUsage.STORAGE),output=make(n*4,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC);
        const moments=make(d*4,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC),params=make(16,GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST);
        const outputRead=make(n*4,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ),momentRead=make(d*4,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
        const resolved=make(16,timestamp?GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC:GPUBufferUsage.COPY_SRC);
        const queryRead=make(16,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
        queries=timestamp?device.createQuerySet({type:'timestamp',count:2}):null;
        report.matrixAllocatedBytes=bytes;report.timings.allocationMs=performance.now()-allocationAt;
        const compileAt=performance.now(),module=device.createShaderModule({code:shader});
        need(!(await module.getCompilationInfo()).messages.some(v=>v.type==='error'),'MATRIX_SHADER_INVALID');
        const layout=device.createBindGroupLayout({entries:[0,1,2,3,4,5].map(binding=>({binding,visibility:GPUShaderStage.COMPUTE,
            buffer:{type:binding===5?'uniform':binding<2?'read-only-storage':'storage'}}))});
        const pipelineLayout=device.createPipelineLayout({bindGroupLayouts:[layout]});
        const reduce=await device.createComputePipelineAsync({layout:pipelineLayout,compute:{module,entryPoint:'reduce'}});
        const finalize=await device.createComputePipelineAsync({layout:pipelineLayout,compute:{module,entryPoint:'finalize'}});
        const multiply=await device.createComputePipelineAsync({layout:pipelineLayout,compute:{module,entryPoint:'multiply'}});
        const bind=device.createBindGroup({layout,entries:[pos,input,partial,output,moments,params].map((buffer,binding)=>({binding,resource:{buffer}}))});
        report.timings.compileMs=performance.now()-compileAt;
        const uploadAt=performance.now();device.queue.writeBuffer(pos,0,Float32Array.from(r.positions));
        device.queue.writeBuffer(input,0,Float32Array.from(r.input));device.queue.writeBuffer(params,0,Uint32Array.from([n,groups,d,0]));
        await device.queue.onSubmittedWorkDone();report.timings.uploadMs=performance.now()-uploadAt;
        const computeAt=performance.now(),encoder=device.createCommandEncoder();
        const pass=encoder.beginComputePass(queries?{timestampWrites:{querySet:queries,beginningOfPassWriteIndex:0,endOfPassWriteIndex:1}}:{});
        pass.setBindGroup(0,bind);pass.setPipeline(reduce);pass.dispatchWorkgroups(groups,d);
        pass.setPipeline(finalize);pass.dispatchWorkgroups(d);
        pass.setPipeline(multiply);pass.dispatchWorkgroups(Math.ceil(n/64));pass.end();
        encoder.copyBufferToBuffer(output,0,outputRead,0,n*4);encoder.copyBufferToBuffer(moments,0,momentRead,0,d*4);
        if(queries){encoder.resolveQuerySet(queries,0,2,resolved,0);encoder.copyBufferToBuffer(resolved,0,queryRead,0,16);}
        device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();report.timings.computeWallMs=performance.now()-computeAt;
        const readAt=performance.now();await outputRead.mapAsync(GPUMapMode.READ);await momentRead.mapAsync(GPUMapMode.READ);
        try{report.output=encode(new Uint8Array(outputRead.getMappedRange()).slice());report.moments=Array.from(new Float32Array(momentRead.getMappedRange()));}
        finally{outputRead.unmap();momentRead.unmap();}
        let gpuMs=null;if(queries){await queryRead.mapAsync(GPUMapMode.READ);try{const v=new DataView(queryRead.getMappedRange());gpuMs=Number(v.getBigUint64(8,true)-v.getBigUint64(0,true))/1e6;}finally{queryRead.unmap();}}
        // Match the workbench's conservative one-millisecond resolved-time
        // threshold. Zero/coarsely quantized short timestamps are unknown,
        // never evidence that the computation cost zero GPU time.
        report.gpuTimingResolved=gpuMs!==null&&gpuMs>=1;
        report.timings.readbackMs=performance.now()-readAt;report.timings.gpuMs=report.gpuTimingResolved?gpuMs:null;report.timings.cpuReferenceMs=0;
        const validation=await device.popErrorScope();scope=false;need(!validation&&!failures.length,'MATRIX_GPU_VALIDATION_FAILED');
        report.computeDispatchCount=3;report.gpuStateBytes=window.ggCloudGPUSession?window.ggCloudGPUSession.clouds*window.ggCloudGPUSession.pointsPerCloud*4:0;
        report.persistentSession=true;report.residentAfterJob=true;report.status='PASS';
    }catch(error){const code=String(error?.message||'');report.status='ERROR';report.error=/^[A-Z][A-Z0-9_]{0,80}$/.test(code)?code:'MATRIX_GPU_EXECUTION_FAILED';}
    finally{
        if(scope&&device)try{await device.popErrorScope();}catch{}
        let released=true;for(const b of buffers.slice().reverse())try{b.destroy();}catch{released=false;}
        if(queries)try{queries.destroy();}catch{released=false;}
        try{device?.destroy();report.deviceReleased=true;}catch{report.deviceReleased=false;}
        report.buffersReleased=released;if(report.status!=='PASS'){delete report.output;delete report.moments;}
        report.kernelWallMs=performance.now()-start;window.ggLogicLabResult=report;
    }
})();
