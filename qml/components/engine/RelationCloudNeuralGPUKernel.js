/* Exact finite ternary Hebbian factor learning and sequential associative
 * recall. The learned factor basis is explicit model storage, not a dense N²
 * allocation or free computation. This device belongs to one admitted job. */
(async()=>{
    'use strict';
    const report={schema:'gg.cloud-gpu.ai-result.v2',status:'ERROR',energy:'INTEGER_MODEL_NOT_PHYSICAL_ENERGY'};
    const began=performance.now(),buffers=[];let device=null,scope=false,queries=null;
    const need=(ok,code)=>{if(!ok)throw new Error(code);};
    function decode(text,count){
        need(typeof text==='string'&&text.length===4*Math.ceil(count/3)&&/^[A-Za-z0-9+/]*={0,2}$/.test(text),'NEURAL_ANGLE_ENCODING_INVALID');
        let raw;try{raw=atob(text);}catch{throw new Error('NEURAL_ANGLE_ENCODING_INVALID');}
        need(raw.length===count&&btoa(raw)===text,'NEURAL_ANGLE_ENCODING_INVALID');
        const out=Uint32Array.from(raw,c=>c.charCodeAt(0));
        need(out.every(v=>v===0||v===90||v===180),'NEURAL_ANGLE_VALUE_INVALID');return out;
    }
    function encode(array){let s='';for(let i=0;i<array.length;i+=16384)s+=String.fromCharCode(...array.subarray(i,i+16384));return btoa(s);}
    function validate(r){
        need(r&&typeof r==='object'&&!Array.isArray(r)&&Object.keys(r).sort().join('|')==='factorCount|factors|input|neurons|operation|patterns|schema|states|sweeps|threshold','NEURAL_REQUEST_FIELDS_INVALID');
        need(r.schema==='gg.cloud-gpu.ai-request.v2'&&['train','recall'].includes(r.operation),'NEURAL_REQUEST_SCHEMA_INVALID');
        const n=r.neurons,p=r.factorCount;
        need(Number.isInteger(n)&&n>=1&&n<=2048&&Number.isInteger(p)&&p>=0&&p<=32,'NEURAL_SHAPE_INVALID');
        need(Number.isInteger(r.sweeps)&&r.sweeps>=1&&r.sweeps<=16&&Number.isInteger(r.threshold)&&r.threshold>=0&&r.threshold<=64,'NEURAL_PARAMETER_INVALID');
        need(n*Math.max(p,1)*r.sweeps<=1048576&&Array.isArray(r.patterns),'NEURAL_WORK_BUDGET_EXCEEDED');
        const factors=decode(r.factors,n*p),states=decode(r.states,n);
        let patterns,input;
        if(r.operation==='train'){
            need(r.sweeps===1&&r.input===''&&r.patterns.length>=1&&r.patterns.length<=32-p,'NEURAL_TRAINING_INVALID');
            patterns=new Uint32Array(r.patterns.length*n);r.patterns.forEach((value,i)=>patterns.set(decode(value,n),i*n));input=new Uint32Array(1);
        }else{need(r.patterns.length===0,'NEURAL_RECALL_PATTERNS_FORBIDDEN');patterns=new Uint32Array(1);input=decode(r.input,n);}
        return {r,n,p,q:p+(r.operation==='train'?r.patterns.length:0),factors,states,patterns,input};
    }
    const shader=`
struct Params {count:u32,oldFactors:u32,newFactors:u32,sweeps:u32,threshold:i32,operation:u32,pad0:u32,pad1:u32}
@group(0) @binding(0) var<storage,read_write> factors:array<u32>;
@group(0) @binding(1) var<storage,read_write> state:array<u32>;
@group(0) @binding(2) var<storage,read> patterns:array<u32>;
@group(0) @binding(3) var<storage,read> stimulus:array<u32>;
@group(0) @binding(4) var<uniform> p:Params;
@group(0) @binding(5) var<storage,read_write> stats:array<i32>;
@group(0) @binding(6) var<storage,read_write> positions:array<f32>;
fn value(angle:u32)->i32{return i32(angle/90u)-1;}
fn energy(count:u32)->i32{
    var e=0i;
    for(var a=0u;a<count;a++){
        var s=0i;for(var i=0u;i<p.count;i++){s=s+value(factors[a*p.count+i])*value(state[i]);}e=e-s*s;
    }
    for(var i=0u;i<p.count;i++){
        var diagonal=0i;for(var a=0u;a<count;a++){let v=value(factors[a*p.count+i]);diagonal=diagonal+v*v;}
        let s=value(state[i]);e=e+(diagonal+2i*p.threshold)*s*s;
    }return e;
}
@compute @workgroup_size(1)
fn run(){
    if(p.operation==0u){
        stats[0]=energy(p.oldFactors);
        for(var i=0u;i<(p.newFactors-p.oldFactors)*p.count;i++){factors[p.oldFactors*p.count+i]=patterns[i];}
        stats[1]=energy(p.newFactors);stats[2]=0;stats[3]=0;stats[4]=i32((p.newFactors-p.oldFactors)*p.count);
    }else{
        var overlaps:array<i32,32>;
        for(var i=0u;i<p.count;i++){state[i]=stimulus[i];}
        for(var a=0u;a<p.oldFactors;a++){
            var sum=0i;for(var i=0u;i<p.count;i++){sum=sum+value(factors[a*p.count+i])*value(state[i]);}overlaps[a]=sum;
        }
        stats[0]=energy(p.oldFactors);var changed=0i;
        for(var sweep=0u;sweep<p.sweeps;sweep++){
            for(var i=0u;i<p.count;i++){
                let old=value(state[i]);var field=0i;var diagonal=0i;
                for(var a=0u;a<p.oldFactors;a++){let v=value(factors[a*p.count+i]);field=field+v*overlaps[a];diagonal=diagonal+v*v;}
                field=field-diagonal*old;
                var next=0i;if(field>p.threshold){next=1i;}else if(field < -p.threshold){next=-1i;}
                if(next!=old){
                    state[i]=u32((next+1i)*90i);changed=changed+1i;
                    for(var a=0u;a<p.oldFactors;a++){overlaps[a]=overlaps[a]+value(factors[a*p.count+i])*(next-old);}
                }
            }
        }
        stats[1]=energy(p.oldFactors);stats[2]=changed;stats[3]=i32(p.count*p.sweeps);stats[4]=0;
    }
}
@compute @workgroup_size(64)
fn project(@builtin(global_invocation_id) id:vec3<u32>){
    let i=id.x;if(i>=p.count){return;}let a=state[i];
    positions[3u*i]=select(select(0.0,1.0,a==0u),-1.0,a==180u);
    positions[3u*i+1u]=select(0.0,1.0,a==90u);positions[3u*i+2u]=0.0;
}`;
    window.ggCloudNeuralHelpers=Object.freeze({validate,shader});
    try{
        const d=validate(window.ggLogicLabConfig),{r,n,p,q}=d;report.neurons=n;report.factorCount=q;
        if(!navigator.gpu){report.status='UNAVAILABLE';report.error='WEBGPU_UNAVAILABLE';return;}
        const at=performance.now(),adapter=await navigator.gpu.requestAdapter({powerPreference:'high-performance'});
        need(adapter,'NEURAL_GPU_ADAPTER_UNAVAILABLE');const info=adapter.info||{};
        const fallback=info.isFallbackAdapter===true||adapter.isFallbackAdapter===true?true:
            info.isFallbackAdapter===false||adapter.isFallbackAdapter===false?false:null;
        report.adapter={vendor:info.vendor||'',architecture:info.architecture||'',fallback};
        if(fallback!==false){report.status=fallback?'SOFTWARE_ONLY':'UNAVAILABLE';report.error='NEURAL_HARDWARE_UNVERIFIED';return;}
        const timestamp=adapter.features.has('timestamp-query');device=await adapter.requestDevice({requiredFeatures:timestamp?['timestamp-query']:[]});
        const failures=[];device.addEventListener('uncapturederror',event=>failures.push(event.error?.message||'GPU_ERROR'));
        device.lost.then(info=>{if(info.reason!=='destroyed')failures.push('NEURAL_DEVICE_LOST');});
        device.pushErrorScope('validation');scope=true;report.timings={adapterMs:performance.now()-at};
        const allocationAt=performance.now();let bytes=0;
        const make=(size,usage)=>{const b=device.createBuffer({size,usage});buffers.push(b);bytes+=size;return b;};
        const storage=GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST|GPUBufferUsage.COPY_SRC;
        const factorBytes=Math.max(4,q*n*4),stateBytes=n*4;
        const factor=make(factorBytes,storage),states=make(stateBytes,storage),patterns=make(d.patterns.byteLength,storage),input=make(d.input.byteLength,storage);
        const params=make(32,GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST),stats=make(32,storage),positions=make(n*12,storage);
        const readUsage=GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ;
        const factorRead=make(factorBytes,readUsage),stateRead=make(stateBytes,readUsage),statsRead=make(32,readUsage),positionRead=make(n*12,readUsage);
        const resolved=make(16,timestamp?GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC:GPUBufferUsage.COPY_SRC),queryRead=make(16,readUsage);
        queries=timestamp?device.createQuerySet({type:'timestamp',count:2}):null;
        report.neuralAllocatedBytes=bytes;report.timings.allocationMs=performance.now()-allocationAt;
        const compileAt=performance.now(),module=device.createShaderModule({code:shader});
        need(!(await module.getCompilationInfo()).messages.some(v=>v.type==='error'),'NEURAL_SHADER_INVALID');
        const layout=device.createBindGroupLayout({entries:[0,1,2,3,4,5,6].map(binding=>({binding,visibility:GPUShaderStage.COMPUTE,
            buffer:{type:binding===4?'uniform':binding===2||binding===3?'read-only-storage':'storage'}}))});
        const pipelineLayout=device.createPipelineLayout({bindGroupLayouts:[layout]});
        const run=await device.createComputePipelineAsync({layout:pipelineLayout,compute:{module,entryPoint:'run'}}),project=await device.createComputePipelineAsync({layout:pipelineLayout,compute:{module,entryPoint:'project'}});
        const bind=device.createBindGroup({layout,entries:[factor,states,patterns,input,params,stats,positions].map((buffer,binding)=>({binding,resource:{buffer}}))});
        report.timings.compileMs=performance.now()-compileAt;
        const uploadAt=performance.now();device.queue.writeBuffer(factor,0,d.factors.length?d.factors:new Uint32Array(1));device.queue.writeBuffer(states,0,d.states);
        device.queue.writeBuffer(patterns,0,d.patterns);device.queue.writeBuffer(input,0,d.input);
        device.queue.writeBuffer(params,0,Uint32Array.from([n,p,q,r.sweeps,r.threshold,r.operation==='train'?0:1,0,0]));
        await device.queue.onSubmittedWorkDone();report.timings.uploadMs=performance.now()-uploadAt;
        const computeAt=performance.now(),encoder=device.createCommandEncoder();
        const pass=encoder.beginComputePass(queries?{timestampWrites:{querySet:queries,beginningOfPassWriteIndex:0,endOfPassWriteIndex:1}}:{});
        pass.setPipeline(run);pass.setBindGroup(0,bind);pass.dispatchWorkgroups(1);pass.end();
        if(queries){encoder.resolveQuerySet(queries,0,2,resolved,0);encoder.copyBufferToBuffer(resolved,0,queryRead,0,16);}
        device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();report.timings.computeWallMs=performance.now()-computeAt;
        let gpuMs=null;if(queries){await queryRead.mapAsync(GPUMapMode.READ);try{const v=new DataView(queryRead.getMappedRange());gpuMs=Number(v.getBigUint64(8,true)-v.getBigUint64(0,true))/1e6;}finally{queryRead.unmap();}}
        report.gpuTimingResolved=gpuMs!==null&&gpuMs>=1;report.timings.gpuMs=report.gpuTimingResolved?gpuMs:null;
        const projectionAt=performance.now(),end=device.createCommandEncoder(),projection=end.beginComputePass();projection.setPipeline(project);projection.setBindGroup(0,bind);projection.dispatchWorkgroups(Math.ceil(n/64));projection.end();
        for(const [a,b,size] of [[factor,factorRead,factorBytes],[states,stateRead,stateBytes],[stats,statsRead,32],[positions,positionRead,n*12]])end.copyBufferToBuffer(a,0,b,0,size);
        device.queue.submit([end.finish()]);await device.queue.onSubmittedWorkDone();report.timings.projectionMs=performance.now()-projectionAt;
        const readAt=performance.now();await Promise.all([factorRead,stateRead,statsRead,positionRead].map(b=>b.mapAsync(GPUMapMode.READ)));
        try{
            const fs=new Uint32Array(factorRead.getMappedRange()),ss=new Uint32Array(stateRead.getMappedRange()),cs=new Int32Array(statsRead.getMappedRange());
            need(Array.from(fs.subarray(0,n*q)).every(v=>v===0||v===90||v===180)&&ss.every(v=>v===0||v===90||v===180),'NEURAL_GPU_ANGLE_INVALID');
            report.factors=encode(Uint8Array.from(fs.subarray(0,n*q)));report.states=encode(Uint8Array.from(ss));report.positions=encode(new Uint8Array(positionRead.getMappedRange()).slice());
            [report.energyBefore,report.energyAfter,report.changes,report.neuronUpdates,report.factorWrites]=Array.from(cs.subarray(0,5));
        }finally{for(const b of [factorRead,stateRead,statsRead,positionRead])b.unmap();}
        report.timings.readbackMs=performance.now()-readAt;
        const validation=await device.popErrorScope();scope=false;need(!validation&&!failures.length,'NEURAL_GPU_VALIDATION_FAILED');
        Object.assign(report,{stateUploadCount:1,factorUploadCount:1,uploadCount:5,computeDispatchCount:2,
            stateReused:false,neuralStateRetained:false,neuralResidentStateBytes:0,persistentSession:true,residentAfterJob:true,
            gpuStateBytes:window.ggCloudGPUSession?window.ggCloudGPUSession.clouds*window.ggCloudGPUSession.pointsPerCloud*4:0,status:'PASS'});
    }catch(error){const code=String(error?.message||'');report.status='ERROR';report.error=/^[A-Z][A-Z0-9_]{0,80}$/.test(code)?code:'NEURAL_GPU_EXECUTION_FAILED';}
    finally{
        if(scope&&device)try{await device.popErrorScope();}catch{}
        let released=true;for(const b of buffers.slice().reverse())try{b.destroy();}catch{released=false;}
        if(queries)try{queries.destroy();}catch{released=false;}
        try{device?.destroy();report.deviceReleased=true;}catch{report.deviceReleased=false;}
        report.buffersReleased=released;if(report.status!=='PASS')for(const key of ['factors','states','positions'])delete report[key];
        report.kernelWallMs=performance.now()-began;window.ggLogicLabResult=report;
    }
})();
