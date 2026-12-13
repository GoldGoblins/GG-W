/* Resident learned geometric associative memory. GPU state contains only the
 * 256 learned weight angles and 16 neuron angles; training examples and recall
 * stimuli are transient inputs. No expected example reaches recall. */
(async()=>{
    'use strict';
    const REQUEST='gg.cloud-gpu.ai-request.v1',RESULT='gg.cloud-gpu.ai-result.v1';
    const report={schema:RESULT,status:'ERROR',energy:'NOT_MEASURED',model:'16-neuron geometric Hopfield memory; not an LLM'};
    const began=performance.now(),temporary=[];let session=window.ggCloudAISession||null,scope=false;
    function requireValue(ok,code){if(!ok)throw new Error(code);}
    function validateRequest(r){
        requireValue(r&&typeof r==='object'&&!Array.isArray(r)&&Object.keys(r).sort().join('|')===
            'input|neurons|operation|patterns|resume|scale|schema|states|sweeps|trainedPatterns','AI_REQUEST_FIELDS_INVALID');
        requireValue(r.schema===REQUEST&&['train','recall'].includes(r.operation)&&typeof r.resume==='boolean','AI_OPERATION_INVALID');
        requireValue(r.neurons===16&&r.scale===360,'AI_SHAPE_INVALID');
        requireValue(Number.isInteger(r.trainedPatterns)&&r.trainedPatterns>=0&&r.trainedPatterns<=32
            &&Number.isInteger(r.sweeps)&&r.sweeps>=1&&r.sweeps<=32,'AI_TRAINING_COUNT_INVALID');
        requireValue(Array.isArray(r.states)&&r.states.length===272,'AI_STATE_INVALID');
        for(let i=0;i<256;i++){
            const a=r.states[i],w=a-180;
            requireValue(Number.isInteger(a)&&a>=148&&a<=212&&Math.abs(w)<=r.trainedPatterns
                &&a===r.states[(i%16)*16+Math.floor(i/16)]&&(i%17===0?w===0:(w-r.trainedPatterns)%2===0),'AI_WEIGHT_INVALID');
        }
        requireValue(r.states.slice(256).every(a=>a===0||a===180),'AI_NEURON_INVALID');
        const bits=p=>Array.isArray(p)&&p.length===16&&p.every(v=>Number.isInteger(v)&&(v===0||v===1));
        requireValue(Array.isArray(r.patterns)&&Array.isArray(r.input),'AI_PATTERN_INVALID');
        if(r.operation==='train')requireValue(r.sweeps===1&&!r.input.length&&r.patterns.length>=1
            &&r.patterns.length+r.trainedPatterns<=32&&r.patterns.every(bits),'AI_TRAINING_BUDGET_INVALID');
        else requireValue(!r.patterns.length&&bits(r.input),'AI_RECALL_ORACLE_FORBIDDEN');
        return r;
    }
    function lut(){const q=Array.from({length:90},(_,k)=>[Math.floor(360*Math.cos(k*Math.PI/180)+.5),Math.floor(360*Math.sin(k*Math.PI/180)+.5)]);
        return Int32Array.from(Array.from({length:360},(_,a)=>{const [x,y]=q[a%90];return [[x,y],[-y,x],[-x,-y],[y,-x]][Math.floor(a/90)];}).flat());}
    function bytes(array){const out=new Uint8Array(array.length*4),v=new DataView(out.buffer);for(let i=0;i<array.length;i++)array instanceof Int32Array?v.setInt32(i*4,array[i],true):v.setUint32(i*4,array[i],true);return out;}
    function encode(array){let s='';for(let i=0;i<array.length;i+=16384)s+=String.fromCharCode(...array.subarray(i,i+16384));return btoa(s);}
    function destroy(owned){if(!owned)return;for(const b of owned.buffers||[])try{b.destroy();}catch{}try{owned.device.destroy();}catch{}}
    const shader=`
struct Params { patterns:u32,sweeps:u32,pad0:u32,pad1:u32 }
@group(0) @binding(0) var<storage,read_write> state:array<u32>;
@group(0) @binding(1) var<storage,read> examples:array<u32>;
@group(0) @binding(2) var<storage,read> stimulus:array<u32>;
@group(0) @binding(3) var<uniform> p:Params;
@compute @workgroup_size(64)
fn train(@builtin(global_invocation_id) id:vec3<u32>){
    let k=id.x;if(k>=256u){return;}let i=k/16u;let j=k%16u;
    if(i==j){state[k]=180u;return;}
    var w=i32(state[k])-180;
    for(var a=0u;a<p.patterns;a++){
        let x=select(-1,1,examples[a*16u+i]!=0u);let y=select(-1,1,examples[a*16u+j]!=0u);w+=x*y;
    }
    state[k]=u32(180+w);
}
@compute @workgroup_size(1)
fn recall(){
    for(var i=0u;i<16u;i++){state[256u+i]=stimulus[i]*180u;}
    for(var s=0u;s<p.sweeps;s++){
        for(var i=0u;i<16u;i++){
            var field=0;
            for(var j=0u;j<16u;j++){field+=(i32(state[i*16u+j])-180)*select(-1,1,state[256u+j]==180u);}
            if(field>0){state[256u+i]=180u;}else if(field<0){state[256u+i]=0u;}
        }
    }
}`;
    const projectionShader=`
@group(0) @binding(0) var<storage,read> state:array<u32>;
@group(0) @binding(1) var<storage,read> vectors:array<vec2<i32>>;
@group(0) @binding(2) var<storage,read_write> positions:array<f32>;
@compute @workgroup_size(64)
fn project(@builtin(global_invocation_id) id:vec3<u32>){
    let i=id.x;if(i>=272u){return;}let v=vectors[state[i]];
    positions[i*3u]=f32(v.x)/360.0;positions[i*3u+1u]=f32(v.y)/360.0;positions[i*3u+2u]=f32(i)/272.0;
}`;
    window.ggCloudAIHelpers=Object.freeze({validateRequest,lut,shader,projectionShader});
    try{
        const r=validateRequest(window.ggLogicLabConfig);
        report.configuration={operation:r.operation,resume:r.resume,neurons:16,scale:360,sweeps:r.sweeps,count:272,inputTrainedPatterns:r.trainedPatterns};
        if(r.resume){
            requireValue(session&&!session.lost&&!session.errors.length,'AI_RESIDENT_STATE_MISSING');
            requireValue(session.trainedPatterns===r.trainedPatterns&&session.lastDegrees.length===272
                &&session.lastDegrees.every((v,i)=>v===r.states[i]),'AI_RESIDENT_STATE_MISMATCH');
        }else{
            destroy(session);window.ggCloudAISession=null;session=null;
            if(!navigator.gpu){report.status='UNAVAILABLE';report.error='WEBGPU_UNAVAILABLE';return;}
            const adapterStart=performance.now(),adapter=await navigator.gpu.requestAdapter({powerPreference:'high-performance'});
            if(!adapter){report.status='UNAVAILABLE';report.error='WEBGPU_ADAPTER_UNAVAILABLE';return;}
            const info=adapter.info||{},fallback=info.isFallbackAdapter===true||adapter.isFallbackAdapter===true?true:
                info.isFallbackAdapter===false||adapter.isFallbackAdapter===false?false:null;
            if(fallback!==false){report.status=fallback?'SOFTWARE_ONLY':'UNAVAILABLE';report.error='AI_HARDWARE_UNVERIFIED';return;}
            const timestamp=adapter.features.has('timestamp-query'),device=await adapter.requestDevice({requiredFeatures:timestamp?['timestamp-query']:[]});
            session={device,adapter:{vendor:String(info.vendor||''),architecture:String(info.architecture||''),fallback},timestamp,buffers:[],errors:[],lost:false,runs:0,
                trainedPatterns:r.trainedPatterns,lastDegrees:[...r.states],cumulativeStateUploads:1};
            report.timings={adapterMs:performance.now()-adapterStart};
            device.addEventListener('uncapturederror',()=>session.errors.push('AI_GPU_ERROR'));
            const ownedSession=session;device.lost.then(info=>{ownedSession.lost=true;if(info.reason!=='destroyed')ownedSession.errors.push('AI_DEVICE_LOST');
                if(window.ggCloudAISession===ownedSession)window.ggCloudAISession=null;destroy(ownedSession);});
            function retained(size,usage){const b=device.createBuffer({size,usage});session.buffers.push(b);return b;}
            session.state=retained(1088,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST|GPUBufferUsage.COPY_SRC);
            session.vectors=retained(2880,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
            const compileStart=performance.now();
            session.layout=device.createBindGroupLayout({entries:[
                {binding:0,visibility:GPUShaderStage.COMPUTE,buffer:{type:'storage'}},
                {binding:1,visibility:GPUShaderStage.COMPUTE,buffer:{type:'read-only-storage'}},
                {binding:2,visibility:GPUShaderStage.COMPUTE,buffer:{type:'read-only-storage'}},
                {binding:3,visibility:GPUShaderStage.COMPUTE,buffer:{type:'uniform'}}]});
            const module=device.createShaderModule({code:shader}),projectModule=device.createShaderModule({code:projectionShader});
            for(const m of [module,projectModule])requireValue(!(await m.getCompilationInfo()).messages.some(v=>v.type==='error'),'AI_SHADER_INVALID');
            const layout=device.createPipelineLayout({bindGroupLayouts:[session.layout]});
            session.train=await device.createComputePipelineAsync({layout,compute:{module,entryPoint:'train'}});
            session.recall=await device.createComputePipelineAsync({layout,compute:{module,entryPoint:'recall'}});
            session.project=await device.createComputePipelineAsync({layout:'auto',compute:{module:projectModule,entryPoint:'project'}});
            report.timings.compileMs=performance.now()-compileStart;
        }
        const {device}=session;device.pushErrorScope('validation');scope=true;
        report.adapter={...session.adapter};report.timings??={adapterMs:0,compileMs:0};
        let tempBytes=0;const allocationStart=performance.now();
        function temp(size,usage){size=Math.max(4,size);const b=device.createBuffer({size,usage});temporary.push(b);tempBytes+=size;return b;}
        const patternBuffer=temp(r.patterns.length*64,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
        const inputBuffer=temp(64,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
        const params=temp(32,GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST);
        const positions=temp(3264,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC);
        const degreeRead=temp(1088,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
        const positionRead=temp(3264,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
        const resolved=temp(16,session.timestamp?GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC:GPUBufferUsage.COPY_SRC);
        const queryRead=temp(16,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
        const queries=session.timestamp?device.createQuerySet({type:'timestamp',count:2}):null;if(queries)temporary.push(queries);
        report.timings.allocationMs=performance.now()-allocationStart;
        const bind=device.createBindGroup({layout:session.layout,entries:[session.state,patternBuffer,inputBuffer,params].map((buffer,binding)=>({binding,resource:{buffer}}))});
        const projectBind=device.createBindGroup({layout:session.project.getBindGroupLayout(0),entries:[session.state,session.vectors,positions].map((buffer,binding)=>({binding,resource:{buffer}}))});
        const uploadStart=performance.now();
        if(!r.resume){device.queue.writeBuffer(session.state,0,bytes(Uint32Array.from(r.states)));device.queue.writeBuffer(session.vectors,0,bytes(lut()));}
        device.queue.writeBuffer(patternBuffer,0,bytes(Uint32Array.from(r.patterns.length?r.patterns.flat():[0])));
        device.queue.writeBuffer(inputBuffer,0,bytes(Uint32Array.from(r.input.length?r.input:new Array(16).fill(0))));
        device.queue.writeBuffer(params,0,bytes(Uint32Array.from([r.patterns.length,r.sweeps,0,0,0,0,0,0])));
        await device.queue.onSubmittedWorkDone();report.timings.uploadMs=performance.now()-uploadStart;
        const computeStart=performance.now(),encoder=device.createCommandEncoder();
        const pass=encoder.beginComputePass(queries?{timestampWrites:{querySet:queries,beginningOfPassWriteIndex:0,endOfPassWriteIndex:1}}:{});
        pass.setPipeline(r.operation==='train'?session.train:session.recall);pass.setBindGroup(0,bind);pass.dispatchWorkgroups(r.operation==='train'?4:1);pass.end();
        if(queries){encoder.resolveQuerySet(queries,0,2,resolved,0);encoder.copyBufferToBuffer(resolved,0,queryRead,0,16);}
        device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();report.timings.computeWallMs=performance.now()-computeStart;
        let gpuMs=null;if(queries){await queryRead.mapAsync(GPUMapMode.READ);try{const v=new DataView(queryRead.getMappedRange());gpuMs=Number(v.getBigUint64(8,true)-v.getBigUint64(0,true))/1e6;}finally{queryRead.unmap();}}
        const projectionStart=performance.now(),readEncoder=device.createCommandEncoder(),project=readEncoder.beginComputePass();
        project.setPipeline(session.project);project.setBindGroup(0,projectBind);project.dispatchWorkgroups(5);project.end();
        readEncoder.copyBufferToBuffer(session.state,0,degreeRead,0,1088);readEncoder.copyBufferToBuffer(positions,0,positionRead,0,3264);
        device.queue.submit([readEncoder.finish()]);await device.queue.onSubmittedWorkDone();report.timings.projectionMs=performance.now()-projectionStart;
        const readStart=performance.now();await degreeRead.mapAsync(GPUMapMode.READ);await positionRead.mapAsync(GPUMapMode.READ);
        let degreeData,positionData;try{degreeData=new Uint8Array(degreeRead.getMappedRange()).slice();positionData=new Uint8Array(positionRead.getMappedRange()).slice();}
        finally{degreeRead.unmap();positionRead.unmap();}report.timings.readbackMs=performance.now()-readStart;
        const validation=await device.popErrorScope();scope=false;requireValue(!validation&&!session.errors.length&&!session.lost,'AI_GPU_VALIDATION_FAILED');
        const stateView=new DataView(degreeData.buffer);session.lastDegrees=Array.from({length:272},(_,i)=>stateView.getUint32(i*4,true));
        session.trainedPatterns=r.trainedPatterns+(r.operation==='train'?r.patterns.length:0);session.runs++;
        window.ggCloudAISession=session;
        report.degrees=encode(degreeData);report.positions=encode(positionData);report.trainedPatterns=session.trainedPatterns;
        report.neuronUpdates=r.operation==='recall'?16*r.sweeps:0;report.trainingWeightUpdates=r.operation==='train'?240*r.patterns.length:0;
        report.timings.gpuMs=gpuMs;report.timings.cpuReferenceMs=0;report.gpuTimingResolved=gpuMs!==null&&gpuMs>=1;
        report.gpuStateBytes=window.ggCloudGPUSession?window.ggCloudGPUSession.clouds*window.ggCloudGPUSession.pointsPerCloud*4:0;
        report.aiResidentStateBytes=1088;report.aiAllocatedBytes=3968;report.aiTransientBufferBytes=tempBytes;
        report.stateUploadCount=r.resume?0:1;report.stateReused=r.resume;report.sessionRuns=session.runs;report.cumulativeStateUploads=session.cumulativeStateUploads;
        report.computeDispatchCount=1;report.projectionDispatchCount=1;report.hostTransfersBetweenSteps=0;
        report.persistentSession=true;report.residentAfterJob=true;report.aiStateRetained=true;report.deviceReleased=false;
        report.status='PASS';
    }catch(error){
        const code=String(error?.message||'');report.status='ERROR';report.error=/^[A-Z][A-Z0-9_]{0,80}$/.test(code)?code:'AI_GPU_EXECUTION_FAILED';
        delete report.degrees;delete report.positions;
    }finally{
        if(scope&&session)try{await session.device.popErrorScope();}catch{}
        for(const b of temporary.slice().reverse())try{b.destroy();}catch{}
        report.temporaryBuffersReleased=true;
        if(report.status!=='PASS'){destroy(session);if(window.ggCloudAISession===session)window.ggCloudAISession=null;report.aiStateRetained=false;report.deviceReleased=true;}
        report.kernelWallMs=performance.now()-began;window.ggLogicLabResult=report;
    }
})();
