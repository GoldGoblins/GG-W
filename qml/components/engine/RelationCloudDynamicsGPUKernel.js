/* Coupled geometric rotors. The same integer transition acts on every point.
 * No operands, expected answers or arithmetic-task opcodes reach this kernel.
 * Degrees are logical state, not seconds. Every requested step is executed.
 * Grouped field sums are an exact integer factorization of the direct rule.
 * V1 uses transient buffers. V2 explicitly retains a separate device/state
 * between bounded audited chunks; no autonomous browser compute loop exists.
 */
(async()=>{
    'use strict';
    const REQUEST='gg.cloud-gpu.dynamics-request.v1',RESIDENT='gg.cloud-gpu.dynamics-request.v2';
    const retained=window.ggLogicLabConfig?.schema===RESIDENT;
    const report={schema:'gg.cloud-gpu.dynamics-result.v'+(retained?'2':'1'),status:'ERROR',energy:'NOT_MEASURED',reversibility:'NOT_PROVED'};
    let owned=[],errors=[],device=null,scope=false,session=null;
    const wallStart=performance.now();
    function requireValue(ok,code){if(!ok)throw new Error(code);}
    function integer(v,a,b){requireValue(Number.isInteger(v)&&v>=a&&v<=b,'GPU_DYNAMICS_INTEGER_INVALID');return v;}
    function validateRequest(raw){
        const retained=raw?.schema===RESIDENT;
        const fields='caseCount|groupCount|inputDegrees|links|mode|nodeCount|pinned|rates|scale|schema|stepDegrees|ticks|weights'.split('|');
        if(retained)fields.push('resume');
        requireValue(raw&&typeof raw==='object'&&!Array.isArray(raw)&&Object.keys(raw).sort().join('|')===fields.sort().join('|'),
            'GPU_DYNAMICS_FIELDS_INVALID');
        requireValue([REQUEST,RESIDENT].includes(raw.schema),'GPU_DYNAMICS_SCHEMA_INVALID');
        if(retained)requireValue(typeof raw.resume==='boolean','GPU_DYNAMICS_RESUME_INVALID');
        requireValue(['logic','field-direct','field-grouped'].includes(raw.mode),'GPU_DYNAMICS_MODE_INVALID');
        const n=integer(raw.nodeCount,1,8192),cases=integer(raw.caseCount,1,256),groups=integer(raw.groupCount,1,16);
        requireValue(n*cases<=8192&&n%groups===0,'GPU_DYNAMICS_POINT_BUDGET_INVALID');
        requireValue([90,180,360].includes(raw.scale),'GPU_DYNAMICS_SCALE_INVALID');
        integer(raw.stepDegrees,1,15);integer(raw.ticks,1,4096);
        requireValue(2*n*raw.scale*raw.scale<2147483648,'GPU_DYNAMICS_INTEGER_RANGE_INVALID');
        for(const [name,size,lo,hi] of [['inputDegrees',n*cases,0,359],['rates',n,-15,15],['pinned',n,0,1]])
            requireValue(Array.isArray(raw[name])&&raw[name].length===size&&raw[name].every(v=>Number.isInteger(v)&&v>=lo&&v<=hi),
                'GPU_DYNAMICS_ARRAY_INVALID');
        requireValue(Array.isArray(raw.links)&&Array.isArray(raw.weights),'GPU_DYNAMICS_TOPOLOGY_INVALID');
        if(raw.mode==='logic')requireValue(n<=64&&groups===1&&raw.weights.length===0&&raw.rates.every(v=>v===0)
            &&raw.links.length===n*3&&raw.links.every(v=>Number.isInteger(v)&&v>=0&&v<n),'GPU_DYNAMICS_LOGIC_INVALID');
        else{
            requireValue(cases===1&&raw.links.length===0&&raw.weights.length===groups*groups
                &&raw.weights.every(v=>Number.isInteger(v)&&v>=-1&&v<=1),'GPU_DYNAMICS_FIELD_INVALID');
            requireValue(n*(raw.mode==='field-direct'?n:groups)*raw.ticks<=
                (raw.mode==='field-direct'?1e9:2e8),'GPU_DYNAMICS_WORK_BUDGET_EXCEEDED');
        }
        return {...raw,count:n*cases};
    }
    function lut(scale){
        const quarter=Array.from({length:90},(_,k)=>[Math.floor(scale*Math.cos(k*Math.PI/180)+.5),Math.floor(scale*Math.sin(k*Math.PI/180)+.5)]);
        return Int32Array.from(Array.from({length:360},(_,a)=>{
            const [x,y]=quarter[a%90];return [[x,y],[-y,x],[-x,-y],[y,-x]][Math.floor(a/90)];}).flat());
    }
    function bytes(array){
        const out=new Uint8Array(array.length*4),v=new DataView(out.buffer);
        for(let i=0;i<array.length;i++)array instanceof Int32Array?v.setInt32(i*4,array[i],true):v.setUint32(i*4,array[i],true);
        return out;
    }
    function encode(array){let s='';for(let i=0;i<array.length;i+=16384)s+=String.fromCharCode(...array.subarray(i,i+16384));return btoa(s);}
    const shader=`
struct Params { nodes:u32, cases:u32, groups:u32, scale:u32, step:i32, mode:u32, pad0:u32, pad1:u32 }
@group(0) @binding(0) var<storage,read> source:array<u32>;
@group(0) @binding(1) var<storage,read_write> destination:array<u32>;
@group(0) @binding(2) var<storage,read> vectors:array<vec2<i32>>;
@group(0) @binding(3) var<storage,read> rates:array<i32>;
@group(0) @binding(4) var<storage,read> pins:array<u32>;
@group(0) @binding(5) var<storage,read> links:array<u32>;
@group(0) @binding(6) var<storage,read> weights:array<i32>;
@group(0) @binding(7) var<storage,read_write> fields:array<vec2<i32>>;
@group(0) @binding(8) var<uniform> p:Params;
var<workgroup> partial:array<vec2<i32>,64>;
@compute @workgroup_size(64)
fn reduce(@builtin(workgroup_id) group:vec3<u32>,@builtin(local_invocation_id) local:vec3<u32>){
    let size=p.nodes/p.groups;var total=vec2<i32>(0,0);
    for(var j=local.x;j<size;j+=64u){total+=vectors[source[group.x*size+j]];}
    partial[local.x]=total;workgroupBarrier();
    for(var stride=32u;stride>0u;stride/=2u){
        if(local.x<stride){partial[local.x]+=partial[local.x+stride];}workgroupBarrier();
    }
    if(local.x==0u){fields[group.x]=partial[0];}
}
@compute @workgroup_size(64)
fn advance(@builtin(global_invocation_id) id:vec3<u32>){
    let i=id.x;if(i>=p.nodes*p.cases){return;}
    let node=i%p.nodes;let angle=source[i];
    if(pins[node]!=0u){destination[i]=angle;return;}
    let v=vectors[angle];var torque=0;
    if(p.mode==0u){
        let base=i-node;
        for(var j=0u;j<3u;j++){let other=vectors[source[base+links[node*3u+j]]];torque+=v.x*other.y-v.y*other.x;}
        torque=-torque;
    }else if(p.mode==1u){
        let size=p.nodes/p.groups;let group=node/size;
        for(var j=0u;j<p.nodes;j++){
            let other=vectors[source[j]];torque+=weights[group*p.groups+j/size]*(v.x*other.y-v.y*other.x);
        }
    }else{
        let group=node/(p.nodes/p.groups);var total=vec2<i32>(0,0);
        for(var j=0u;j<p.groups;j++){total+=weights[group*p.groups+j]*fields[j];}
        torque=v.x*total.y-v.y*total.x;
    }
    let direction=select(select(0,-1,torque<0),1,torque>0);
    destination[i]=u32((i32(angle)+rates[node]+direction*p.step+360)%360);
}`;
    const projectionShader=`
struct Params { nodes:u32, cases:u32, groups:u32, scale:u32, step:i32, mode:u32, pad0:u32, pad1:u32 }
@group(0) @binding(0) var<storage,read> degrees:array<u32>;
@group(0) @binding(1) var<storage,read> vectors:array<vec2<i32>>;
@group(0) @binding(2) var<storage,read_write> positions:array<f32>;
@group(0) @binding(3) var<uniform> p:Params;
@compute @workgroup_size(64)
fn project(@builtin(global_invocation_id) id:vec3<u32>){
    let i=id.x;if(i>=p.nodes*p.cases){return;}let v=vectors[degrees[i]];
    positions[i*3u]=f32(v.x)/f32(p.scale);positions[i*3u+1u]=f32(v.y)/f32(p.scale);
    positions[i*3u+2u]=f32(i%p.nodes)/f32(p.nodes);
}`;
    window.ggCloudDynamicsHelpers=Object.freeze({validateRequest,lut,shader,projectionShader});
    function signature(config){
        return JSON.stringify(['mode','nodeCount','caseCount','groupCount','scale','stepDegrees','rates','pinned','links','weights'].map(k=>config[k]));
    }
    function dispose(value){
        if(!value)return;
        for(const resource of value.owned.slice().reverse()){try{resource.destroy();}catch{}}
        try{value.device.destroy();}catch{}
        if(window.ggCloudDynamicsSession===value)delete window.ggCloudDynamicsSession;
    }
    try{
        const config=validateRequest(window.ggLogicLabConfig),n=config.nodeCount,groups=config.groupCount,count=config.count;
        report.configuration=Object.fromEntries(['mode','nodeCount','caseCount','groupCount','scale','stepDegrees','ticks','count'].map(k=>[k,config[k]]));
        let adapterMs=0,allocationMs=0,compileMs=0,uploadMs=0;
        if(retained&&config.resume){
            session=window.ggCloudDynamicsSession||null;
            requireValue(session&&session.signature===signature(config)&&session.shadow?.length===count
                &&config.inputDegrees.every((angle,i)=>angle===session.shadow[i]),'GPU_DYNAMICS_STATE_LOST');
            requireValue(!session.errors.length,'GPU_DYNAMICS_DEVICE_LOST');
            device=session.device;owned=session.owned;errors=session.errors;
            device.pushErrorScope('validation');scope=true;
        }else{
            if(retained)dispose(window.ggCloudDynamicsSession);
            if(!navigator.gpu){report.status='UNAVAILABLE';report.error='WEBGPU_UNAVAILABLE';return;}
            const adapterStart=performance.now(),adapter=await navigator.gpu.requestAdapter({powerPreference:'high-performance'});
            if(!adapter){report.status='UNAVAILABLE';report.error='WEBGPU_ADAPTER_UNAVAILABLE';return;}
            const info=adapter.info||{},fallback=info.isFallbackAdapter===true||adapter.isFallbackAdapter===true?true:
                info.isFallbackAdapter===false||adapter.isFallbackAdapter===false?false:null;
            const adapterInfo={vendor:String(info.vendor||''),architecture:String(info.architecture||''),fallback};
            report.adapter=adapterInfo;
            if(fallback===true){report.status='SOFTWARE_ONLY';report.error='SOFTWARE_ADAPTER';return;}
            const timestamp=adapter.features.has('timestamp-query');
            device=await adapter.requestDevice({requiredFeatures:timestamp?['timestamp-query']:[]});
            adapterMs=performance.now()-adapterStart;
            device.addEventListener('uncapturederror',()=>errors.push('DYNAMICS_GPU_ERROR'));
            device.lost.then(info=>{if(info.reason!=='destroyed')errors.push('DYNAMICS_DEVICE_LOST');});
            device.pushErrorScope('validation');scope=true;
            let allocated=0;
            function buffer(size,usage){size=Math.max(4,size);const b=device.createBuffer({size,usage});owned.push(b);allocated+=size;return b;}
            const allocationStart=performance.now(),stateBytes=count*4,positionBytes=count*12;
            const states=[buffer(stateBytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST|GPUBufferUsage.COPY_SRC),
                buffer(stateBytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC)];
            const vectorBuffer=buffer(2880,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
            const rateBuffer=buffer(n*4,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
            const pinBuffer=buffer(n*4,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
            const linkBuffer=buffer(config.links.length*4,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
            const weightBuffer=buffer(config.weights.length*4,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
            const fieldBuffer=buffer(groups*8,GPUBufferUsage.STORAGE);
            const params=buffer(32,GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST);
            const positions=buffer(positionBytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC);
            const positionRead=buffer(positionBytes,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
            const degreesRead=buffer(stateBytes,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
            const queries=timestamp?device.createQuerySet({type:'timestamp',count:2}):null;if(queries)owned.push(queries);
            const resolved=timestamp?buffer(16,GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC):null;
            const queryRead=timestamp?buffer(16,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ):null;
            allocationMs=performance.now()-allocationStart;
            const compileStart=performance.now();
            const entries=Array.from({length:9},(_,binding)=>({binding,visibility:GPUShaderStage.COMPUTE,
                buffer:{type:binding===8?'uniform':[1,7].includes(binding)?'storage':'read-only-storage'}}));
            const layout=device.createBindGroupLayout({entries}),pipelineLayout=device.createPipelineLayout({bindGroupLayouts:[layout]});
            async function pipeline(code,entryPoint,layout='auto'){
                const module=device.createShaderModule({code});const info=await module.getCompilationInfo();
                requireValue(!info.messages.some(v=>v.type==='error'),'GPU_DYNAMICS_SHADER_INVALID');
                return device.createComputePipelineAsync({layout,compute:{module,entryPoint}});
            }
            const advance=await pipeline(shader,'advance',pipelineLayout);
            const reduce=config.mode==='field-grouped'?await pipeline(shader,'reduce',pipelineLayout):null;
            const project=await pipeline(projectionShader,'project');
            const bind=(a,b)=>device.createBindGroup({layout,entries:[a,b,vectorBuffer,rateBuffer,pinBuffer,linkBuffer,weightBuffer,fieldBuffer,params].map((buffer,binding)=>({binding,resource:{buffer}}))});
            const bindings=[bind(states[0],states[1]),bind(states[1],states[0])];
            const projections=states.map(state=>device.createBindGroup({layout:project.getBindGroupLayout(0),entries:[state,vectorBuffer,positions,params].map((buffer,binding)=>({binding,resource:{buffer}}))}));
            compileMs=performance.now()-compileStart;
            const uploadStart=performance.now();
            const paramValues=Uint32Array.from([n,config.caseCount,groups,config.scale,config.stepDegrees,
                config.mode==='logic'?0:config.mode==='field-direct'?1:2,0,0]);
            const writes=[[states[0],Uint32Array.from(config.inputDegrees)],[vectorBuffer,lut(config.scale)],
                [rateBuffer,Int32Array.from(config.rates)],[pinBuffer,Uint32Array.from(config.pinned)],
                [linkBuffer,Uint32Array.from(config.links.length?config.links:[0])],
                [weightBuffer,Int32Array.from(config.weights.length?config.weights:[0])],[params,paramValues]];
            for(const [target,array] of writes)device.queue.writeBuffer(target,0,bytes(array));
            await device.queue.onSubmittedWorkDone();uploadMs=performance.now()-uploadStart;
            session={device,owned,errors,signature:signature(config),adapter:adapterInfo,timestamp,
                states,positions,positionRead,degreesRead,queries,resolved,queryRead,advance,reduce,project,
                bindings,projections,stateBytes,positionBytes,allocated,parity:0,runs:0,ticks:0,shadow:null};
        }
        const {states,positions,positionRead,degreesRead,queries,resolved,queryRead,timestamp,
            advance,reduce,project,bindings,projections,stateBytes,positionBytes,allocated,parity}=session;
        report.adapter=session.adapter;report.explicitGpuBufferBytes=allocated;report.dynamicsStateBytes=stateBytes*2;
        report.buffers={allocatedBytes:allocated,stateBytes:stateBytes*2,positionBytes,stagingBytes:positionBytes+stateBytes,
            scope:retained?'Retained dynamics buffers; legacy arithmetic, AI, driver and CPU memory are additional.':
                'This job explicit buffers; other resident devices, CPU/driver/pipeline/browser allocations are additional.'};
        const finalParity=(parity+config.ticks)%2,finalState=states[finalParity];
        const computeStart=performance.now(),encoder=device.createCommandEncoder();
        for(let tick=0;tick<config.ticks;tick++){
            const binding=bindings[(parity+tick)%2];
            if(reduce){
                const options=timestamp&&tick===0?{timestampWrites:{querySet:queries,beginningOfPassWriteIndex:0}}:{};
                const pass=encoder.beginComputePass(options);pass.setPipeline(reduce);pass.setBindGroup(0,binding);pass.dispatchWorkgroups(groups);pass.end();
            }
            const stamps=timestamp?{querySet:queries,...(!reduce&&tick===0?{beginningOfPassWriteIndex:0}:{}),
                ...(tick===config.ticks-1?{endOfPassWriteIndex:1}:{})}:null;
            const pass=encoder.beginComputePass(stamps&&Object.keys(stamps).length>1?{timestampWrites:stamps}:{});
            pass.setPipeline(advance);pass.setBindGroup(0,binding);pass.dispatchWorkgroups(Math.ceil(count/64));pass.end();
        }
        if(timestamp){encoder.resolveQuerySet(queries,0,2,resolved,0);encoder.copyBufferToBuffer(resolved,0,queryRead,0,16);}
        device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();const computeWallMs=performance.now()-computeStart;
        let gpuMs=null;if(timestamp){await queryRead.mapAsync(GPUMapMode.READ);try{const v=new DataView(queryRead.getMappedRange());gpuMs=Number(v.getBigUint64(8,true)-v.getBigUint64(0,true))/1e6;}finally{queryRead.unmap();}}
        const projectionStart=performance.now(),readEncoder=device.createCommandEncoder(),pass=readEncoder.beginComputePass();
        pass.setPipeline(project);pass.setBindGroup(0,projections[finalParity]);pass.dispatchWorkgroups(Math.ceil(count/64));pass.end();
        readEncoder.copyBufferToBuffer(positions,0,positionRead,0,positionBytes);readEncoder.copyBufferToBuffer(finalState,0,degreesRead,0,stateBytes);
        device.queue.submit([readEncoder.finish()]);await device.queue.onSubmittedWorkDone();const projectionMs=performance.now()-projectionStart;
        const readStart=performance.now();
        for(const b of [positionRead,degreesRead])await b.mapAsync(GPUMapMode.READ);
        let positionData,degreeData;try{positionData=new Uint8Array(positionRead.getMappedRange()).slice();degreeData=new Uint8Array(degreesRead.getMappedRange()).slice();}
        finally{positionRead.unmap();degreesRead.unmap();}
        const readbackMs=performance.now()-readStart;
        const validation=await device.popErrorScope();scope=false;requireValue(!validation&&!errors.length,'GPU_DYNAMICS_VALIDATION_FAILED');
        const previous=window.ggCloudGPUSession;
        report.gpuStateBytes=previous?previous.clouds*previous.pointsPerCloud*4:0;
        report.positions=encode(positionData);report.degrees=encode(degreeData);
        report.timings={adapterMs,allocationMs,compileMs,uploadMs,computeWallMs,projectionMs,readbackMs,gpuMs,cpuReferenceMs:0};
        report.gpuTimingResolved=timestamp&&gpuMs>=1;report.timing=timestamp?'GPU_SEQUENCE_TIMESTAMP_AND_COMPLETED_WALL':'COMPLETED_WALL_ONLY';
        report.hostTransfersBetweenSteps=0;report.tickCount=config.ticks;report.uploadCount=retained&&config.resume?0:7;report.readbackCount=2;
        report.computeDispatchCount=config.ticks*(config.mode==='field-grouped'?2:1);report.projectionDispatchCount=1;
        report.persistentSession=true;report.residentAfterJob=true;report.dynamicsBuffersRetained=retained;
        if(retained){
            requireValue(Number.isSafeInteger(session.ticks+config.ticks),'GPU_DYNAMICS_TICK_COUNTER_LIMIT');
            session.parity=finalParity;session.ticks+=config.ticks;session.runs++;
            const view=new DataView(degreeData.buffer);session.shadow=Array.from({length:count},(_,i)=>view.getUint32(i*4,true));
            window.ggCloudDynamicsSession=session;
            report.stateReused=config.resume;report.sessionRuns=session.runs;report.cumulativeUploads=7;
            report.completedTicks=session.ticks;report.dynamicsResidentStateBytes=stateBytes*2;report.dynamicsAllocatedBytes=allocated;
        }
        report.status='PASS';
    }catch(error){
        const code=String(error?.message||'');report.status='ERROR';report.error=/^[A-Z][A-Z0-9_]{0,80}$/.test(code)?code:'GPU_DYNAMICS_EXECUTION_FAILED';
        delete report.positions;delete report.degrees;
    }finally{
        if(device&&scope){try{await device.popErrorScope();}catch{}}
        const keep=retained&&report.status==='PASS';
        if(!keep){
            if(session)dispose(session);
            else{
                for(const value of owned.slice().reverse()){try{value.destroy();}catch{}}
                if(device){try{device.destroy();}catch{}}
            }
        }
        report.buffersReleased=!keep;report.deviceReleased=!keep;report.kernelWallMs=performance.now()-wallStart;
        window.ggLogicLabResult=report;
    }
})();
