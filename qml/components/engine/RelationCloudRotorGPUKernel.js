/* Persistent finite phase registers, running on the physical WebGPU device.
 * One invocation owns one aligned point in ALL clouds, making sequential
 * SHIFT/ADD/CSWAP safe in-place without cross-invocation dependencies.
 * OBSERVE forces an ordered GPU copy and segment boundary. A large SHIFT-only
 * endpoint is algebraically contracted; represented ticks are not executed ops.
 */
(async()=>{
    'use strict';
    const REQUEST='gg.cloud-gpu.rotor-request.v1',RESULT='gg.cloud-gpu.rotor-result.v1';
    const report={schema:RESULT,status:'ERROR',energy:'NOT_MEASURED',path:'PHYSICAL_GPU_PHASE_REGISTERS'};
    const began=performance.now();
    let session=window.ggCloudRotorSession||null,scope=false;
    const temporary=[];
    function requireValue(ok,code){if(!ok)throw new Error(code);}
    function integer(v,a,b){requireValue(Number.isInteger(v)&&v>=a&&v<=b,'ROTOR_INTEGER_INVALID');return v;}
    function exact(v,fields,code){requireValue(v&&typeof v==='object'&&!Array.isArray(v)
        &&Object.keys(v).sort().join('|')===fields.slice().sort().join('|'),code);}
    function decode(text,n){
        requireValue(typeof text==='string'&&text.length===4*Math.ceil(n*4/3),'ROTOR_WORDS_INVALID');
        let raw;try{raw=atob(text);}catch{throw new Error('ROTOR_WORDS_INVALID');}
        requireValue(raw.length===n*4&&btoa(raw)===text,'ROTOR_WORDS_INVALID');
        const out=new Uint32Array(n);
        for(let i=0;i<n;i++)out[i]=(raw.charCodeAt(i*4)|raw.charCodeAt(i*4+1)<<8|raw.charCodeAt(i*4+2)<<16|raw.charCodeAt(i*4+3)<<24)>>>0;
        return out;
    }
    function encode(raw){let text='';for(let i=0;i<raw.length;i+=16384)text+=String.fromCharCode(...raw.subarray(i,i+16384));return btoa(text);}
    function le(values){const b=new Uint8Array(values.length*4),v=new DataView(b.buffer);values.forEach((x,i)=>v.setUint32(i*4,x>>>0,true));return b;}
    function validateRequest(r){
        exact(r,['schema','clouds','pointsPerCloud','bits','ticks','mode','program','words','resume'],'ROTOR_REQUEST_FIELDS_INVALID');
        requireValue(r.schema===REQUEST,'ROTOR_REQUEST_SCHEMA_INVALID');
        const c=integer(r.clouds,1,16),p=integer(r.pointsPerCloud,1,2048),n=c*p;
        requireValue(n<=8192,'ROTOR_POINT_BUDGET_EXCEEDED');integer(r.bits,4,16);
        requireValue(typeof r.ticks==='string'&&/^[1-9][0-9]{0,15}$/.test(r.ticks)&&BigInt(r.ticks)<=1000000000000000n,'ROTOR_TICKS_INVALID');
        requireValue(['literal','contracted'].includes(r.mode),'ROTOR_MODE_INVALID');
        requireValue(typeof r.resume==='boolean','ROTOR_RESUME_INVALID');
        requireValue(Array.isArray(r.program)&&r.program.length>=1&&r.program.length<=64,'ROTOR_PROGRAM_INVALID');
        let work=0,observations=0;
        for(const op of r.program){
            const fields={SHIFT:['op','target','delta'],ADD:['op','source','target','coefficient'],CSWAP:['op','control','left','right'],OBSERVE:['op']};
            requireValue(op&&typeof op.op==='string'&&Object.hasOwn(fields,op.op),'ROTOR_OPERATION_INVALID');exact(op,fields[op.op],'ROTOR_OPERATION_FIELDS_INVALID');
            for(const name of ['source','target','control','left','right'])if(name in op)integer(op[name],0,c-1);
            if(op.op==='SHIFT'){integer(op.delta,-2147483648,2147483647);work+=p;}
            else if(op.op==='ADD'){integer(op.coefficient,-8,8);requireValue(op.source!==op.target,'ROTOR_CLOUD_ALIAS_INVALID');work+=p;}
            else if(op.op==='CSWAP'){requireValue(new Set([op.control,op.left,op.right]).size===3,'ROTOR_CLOUD_ALIAS_INVALID');work+=2*p;}
            else{observations++;work+=n;}
        }
        const ticks=BigInt(r.ticks),pure=r.mode==='contracted'&&r.program.every(op=>op.op==='SHIFT');
        requireValue(BigInt(observations)*ticks<=8n,'ROTOR_OBSERVATION_BUDGET_EXCEEDED');
        if(r.mode==='contracted'&&!pure){
            let pending=new Array(c).fill(0);work=0;const mod=1<<r.bits;
            for(const op of [...r.program,{op:'FLUSH'}]){
                if(op.op==='SHIFT')pending[op.target]=((pending[op.target]+op.delta)%mod+mod)%mod;
                else{work+=pending.filter(v=>v!==0).length*p;pending=new Array(c).fill(0);
                    work+=op.op==='OBSERVE'?n:op.op==='CSWAP'?2*p:op.op==='ADD'?p:0;}
            }
        }
        requireValue(pure||ticks<=4096n&&BigInt(work)*ticks<=20000000n,'ROTOR_WORK_BUDGET_EXCEEDED');
        const words=decode(r.words,n);requireValue(words.every(v=>v<(1<<r.bits)),'ROTOR_WORD_RANGE_INVALID');
        return {...r,count:n,decoded:words};
    }
    function compile(r){
        const c=r.clouds,p=r.pointsPerCloud,mod=1n<<BigInt(r.bits),ticks=BigInt(r.ticks);
        const structuralShift=r.program.every(op=>op.op==='SHIFT'),pure=r.mode==='contracted'&&structuralShift;
        let pending=new Array(c).fill(0n);const program=[],stages=[];
        function flush(){
            if(pending.some(v=>v!==0n)){
                stages.push({op:'SHIFT',deltas:pending.map(Number)});
                pending.forEach((v,target)=>{if(v!==0n)program.push({op:'SHIFT',target,delta:Number(v)});});
            }pending=new Array(c).fill(0n);
        }
        for(const op of r.program){
            if(r.mode==='contracted'&&op.op==='SHIFT')pending[op.target]=((pending[op.target]+BigInt(op.delta)*(pure?ticks:1n))%mod+mod)%mod;
            else{flush();program.push({...op});stages.push({...op});}
        }flush();
        const repetitions=pure?(program.length?1:0):Number(ticks),updates=program.reduce((s,op)=>s+(op.op==='OBSERVE'?0:op.op==='CSWAP'?2*p:p),0)*repetitions;
        const snapshots=program.filter(op=>op.op==='OBSERVE').length*repetitions;
        const logical=r.program.reduce((s,op)=>s+BigInt(op.op==='OBSERVE'?0:op.op==='CSWAP'?2*p:p),0n)*ticks;
        const stats={representedTicks:r.ticks,executedSweeps:stages.filter(op=>op.op!=='OBSERVE').length*repetitions,
            instructionCount:program.length*repetitions,logicalPointUpdates:String(logical),executedPointUpdates:updates,
            materializedSnapshots:snapshots,observationWordCopies:snapshots*r.count,totalWork:updates+snapshots*r.count,
            sourceInstructionCount:r.program.length,compiledInstructionCount:program.length,repetitions,pureShift:structuralShift,
            mode:r.mode,count:r.count,bits:r.bits};
        requireValue(stats.totalWork<=20000000,'ROTOR_WORK_BUDGET_EXCEEDED');
        const schedule=[];let current=[];
        if(!snapshots){if(program.length)schedule.push({program,repetitions});}
        else{
            for(let t=0;t<repetitions;t++)for(const op of program){
                if(op.op==='OBSERVE'){if(current.length){schedule.push({program:current,repetitions:1});current=[];}schedule.push({observe:true});}
                else current.push(op);
            }if(current.length)schedule.push({program:current,repetitions:1});
        }
        return {program,stages,repetitions,pureShift:structuralShift,stats,schedule};
    }
    const shader=`
struct Params { points:u32, clouds:u32, mask:u32, high:u32, first:u32, length:u32, repeats:u32, pad:u32 }
struct Op { kind:u32, a:u32, b:u32, c:u32, value:u32, pad0:u32, pad1:u32, pad2:u32 }
@group(0) @binding(0) var<storage,read_write> state:array<u32>;
@group(0) @binding(1) var<storage,read> program:array<Op>;
@group(0) @binding(2) var<uniform> p:Params;
@compute @workgroup_size(64)
fn execute(@builtin(global_invocation_id) id:vec3<u32>){
    let i=id.x;if(i>=p.points){return;}
    for(var t=0u;t<p.repeats;t++){
        for(var j=0u;j<p.length;j++){
            let op=program[p.first+j];
            if(op.kind==0u){let dst=op.a*p.points+i;state[dst]=(state[dst]+op.value)&p.mask;}
            else if(op.kind==1u){let dst=op.b*p.points+i;state[dst]=(state[dst]+op.value*state[op.a*p.points+i])&p.mask;}
            else if((state[op.a*p.points+i]&p.high)!=0u){
                let left=op.b*p.points+i;let right=op.c*p.points+i;let saved=state[left];state[left]=state[right];state[right]=saved;
            }
        }
    }
}`;
    window.ggCloudRotorHelpers=Object.freeze({validateRequest,compile,shader,decode,encode});
    function destroy(s){
        if(!s)return;for(const b of s.buffers.slice().reverse())try{b.destroy();}catch{}
        try{s.device.destroy();}catch{}
        if(window.ggCloudRotorSession===s)delete window.ggCloudRotorSession;
    }
    try{
        const r=validateRequest(window.ggLogicLabConfig),plan=compile(r),stateBytes=r.count*4;
        const identity=[r.clouds,r.pointsPerCloud,r.bits].join('/');
        let adapterMs=0,compileMs=0,allocationMs=0,uploadMs=0;
        if(r.resume){
            requireValue(session&&!session.lost&&!session.errors.length&&session.identity===identity&&session.shadow===r.words,'ROTOR_RESIDENT_STATE_MISMATCH');
        }else{
            destroy(session);session=null;
            if(!navigator.gpu){report.status='UNAVAILABLE';report.error='WEBGPU_UNAVAILABLE';return;}
            const start=performance.now(),adapter=await navigator.gpu.requestAdapter({powerPreference:'high-performance'});
            requireValue(adapter,'WEBGPU_ADAPTER_UNAVAILABLE');const info=adapter.info||{};
            const fallback=info.isFallbackAdapter===true||adapter.isFallbackAdapter===true?true:
                info.isFallbackAdapter===false||adapter.isFallbackAdapter===false?false:null;
            if(fallback!==false){report.status=fallback?'SOFTWARE_ONLY':'UNAVAILABLE';report.error='ROTOR_HARDWARE_UNVERIFIED';return;}
            const timestamp=adapter.features.has('timestamp-query');
            const device=await adapter.requestDevice({requiredFeatures:timestamp?['timestamp-query']:[]});adapterMs=performance.now()-start;
            session={device,identity,shadow:r.words,buffers:[],errors:[],lost:false,runs:0,timestamp,
                adapter:{vendor:String(info.vendor||''),architecture:String(info.architecture||''),fallback}};
            const owned=session;
            device.addEventListener('uncapturederror',()=>owned.errors.push('ROTOR_GPU_ERROR'));
            device.lost.then(value=>{if(value.reason!=='destroyed'){owned.lost=true;owned.errors.push('ROTOR_DEVICE_LOST');destroy(owned);}});
            device.pushErrorScope('validation');scope=true;
            const alloc=performance.now();session.state=device.createBuffer({size:stateBytes,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST|GPUBufferUsage.COPY_SRC});
            session.buffers.push(session.state);allocationMs=performance.now()-alloc;
            const compileStart=performance.now(),module=device.createShaderModule({code:shader});
            requireValue(!(await module.getCompilationInfo()).messages.some(v=>v.type==='error'),'ROTOR_SHADER_INVALID');
            session.pipeline=await device.createComputePipelineAsync({layout:'auto',compute:{module,entryPoint:'execute'}});compileMs=performance.now()-compileStart;
        }
        const {device}=session;
        if(!scope){device.pushErrorScope('validation');scope=true;}
        const allocStart=performance.now();let tempBytes=0;
        function temp(size,usage){const b=device.createBuffer({size,usage});temporary.push(b);tempBytes+=size;return b;}
        const computes=plan.schedule.filter(s=>s.program),flat=computes.flatMap(s=>s.program),packed=[];
        for(const op of flat)packed.push(op.op==='SHIFT'?0:op.op==='ADD'?1:2,
            op.op==='SHIFT'?op.target:op.op==='ADD'?op.source:op.control,
            op.op==='ADD'?op.target:op.op==='CSWAP'?op.left:0,op.op==='CSWAP'?op.right:0,
            (op.op==='SHIFT'?op.delta:op.op==='ADD'?op.coefficient:0)>>>0,0,0,0);
        const programBytes=Math.max(32,packed.length*4),ops=temp(programBytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
        const params=Array.from({length:Math.max(1,computes.length)},()=>temp(32,GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST));
        const captureBytes=stateBytes*(plan.stats.materializedSnapshots+1);
        const capture=temp(captureBytes,GPUBufferUsage.COPY_DST|GPUBufferUsage.COPY_SRC),read=temp(captureBytes,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
        const query=session.timestamp&&computes.length?device.createQuerySet({type:'timestamp',count:2}):null;
        if(query)temporary.push(query);
        const resolved=query?temp(16,GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC):null;
        const queryRead=query?temp(16,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ):null;
        allocationMs+=performance.now()-allocStart;
        const uploadStart=performance.now();
        if(!r.resume)device.queue.writeBuffer(session.state,0,le(Array.from(r.decoded)));
        device.queue.writeBuffer(ops,0,le(packed.length?packed:new Array(8).fill(0)));
        let offset=0;
        const bindings=computes.map((segment,k)=>{
            device.queue.writeBuffer(params[k],0,le([r.pointsPerCloud,r.clouds,(1<<r.bits)-1,1<<(r.bits-1),offset,segment.program.length,segment.repetitions,0]));offset+=segment.program.length;
            return device.createBindGroup({layout:session.pipeline.getBindGroupLayout(0),entries:[session.state,ops,params[k]].map((buffer,binding)=>({binding,resource:{buffer}}))});
        });
        await device.queue.onSubmittedWorkDone();uploadMs=performance.now()-uploadStart;
        const computeStart=performance.now(),encoder=device.createCommandEncoder();let ci=0,oi=0;
        for(const segment of plan.schedule){
            if(segment.observe){encoder.copyBufferToBuffer(session.state,0,capture,oi++*stateBytes,stateBytes);continue;}
            const stamps=query?{querySet:query,...(ci===0?{beginningOfPassWriteIndex:0}:{}),...(ci===computes.length-1?{endOfPassWriteIndex:1}:{})}:null;
            const pass=encoder.beginComputePass(stamps&&Object.keys(stamps).length>1?{timestampWrites:stamps}:{});
            pass.setPipeline(session.pipeline);pass.setBindGroup(0,bindings[ci++]);pass.dispatchWorkgroups(Math.ceil(r.pointsPerCloud/64));pass.end();
        }
        encoder.copyBufferToBuffer(session.state,0,capture,oi*stateBytes,stateBytes);
        encoder.copyBufferToBuffer(capture,0,read,0,captureBytes);
        if(query){encoder.resolveQuerySet(query,0,2,resolved,0);encoder.copyBufferToBuffer(resolved,0,queryRead,0,16);}
        device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();const computeWallMs=performance.now()-computeStart;
        const readStart=performance.now();await read.mapAsync(GPUMapMode.READ);let raw;
        try{raw=new Uint8Array(read.getMappedRange()).slice();}finally{read.unmap();}
        let gpuMs=null;
        if(query){await queryRead.mapAsync(GPUMapMode.READ);try{const v=new DataView(queryRead.getMappedRange());gpuMs=Number(v.getBigUint64(8,true)-v.getBigUint64(0,true))/1e6;}finally{queryRead.unmap();}}
        const readbackMs=performance.now()-readStart;
        const error=await device.popErrorScope();scope=false;requireValue(!error&&!session.errors.length&&!session.lost,'ROTOR_VALIDATION_FAILED');
        report.words=encode(raw.subarray(oi*stateBytes,(oi+1)*stateBytes));
        report.observations=Array.from({length:oi},(_,i)=>encode(raw.subarray(i*stateBytes,(i+1)*stateBytes)));
        session.shadow=report.words;session.runs++;window.ggCloudRotorSession=session;
        Object.assign(report,plan.stats);report.stats={...plan.stats};
        report.adapter={...session.adapter};report.timings={adapterMs,allocationMs,compileMs,uploadMs,computeWallMs,readbackMs,gpuMs,cpuReferenceMs:0};
        report.timestampSupported=session.timestamp;report.gpuTimingResolved=gpuMs!==null&&gpuMs>=1;
        report.gpuBufferBytes=stateBytes+tempBytes;report.rotorResidentStateBytes=stateBytes;report.rotorAllocatedBytes=stateBytes;report.gpuTransientBytes=tempBytes;
        report.gpuStateBytes=stateBytes;
        report.computeDispatchCount=computes.length;report.hostTransfersBetweenSteps=0;report.readbackCount=1;report.readbackBytes=captureBytes;
        report.stateUploadCount=r.resume?0:1;report.stateUploadBytes=r.resume?0:stateBytes;report.programUploadBytes=programBytes+computes.length*32;
        report.stateReused=r.resume;report.cumulativeStateUploads=1;report.sessionRuns=session.runs;
        report.persistentSession=true;report.residentAfterJob=true;report.rotorStateRetained=true;report.deviceReleased=false;report.status='PASS';
    }catch(error){
        const code=String(error?.message||'');report.status='ERROR';report.error=/^[A-Z][A-Z0-9_]{0,80}$/.test(code)?code:'ROTOR_GPU_EXECUTION_FAILED';
        delete report.words;delete report.observations;
    }finally{
        if(scope&&session)try{await session.device.popErrorScope();}catch{}
        for(const b of temporary.slice().reverse())try{b.destroy();}catch{}
        report.temporaryBuffersReleased=true;
        if(report.status!=='PASS'){destroy(session);report.rotorStateRetained=false;report.deviceReleased=true;}
        report.kernelWallMs=performance.now()-began;window.ggLogicLabResult=report;
    }
})();
