/* Explicit WebGPU programs over retained packed relation-cloud symbols.
 * One invocation owns one local point across every cloud. All instructions for
 * that point execute in order in the same resident storage buffer; invocations
 * never access one another's point indices. No inter-instruction host copy.
 * Full main/inverse readbacks verify each click; a GPU-only backup restores
 * the main output after the audit so a subsequent click can reuse it.
 * This is ordinary GPU work, not extra capacity from virtual logical depth.
 */
(async () => {
    'use strict';
    const REQUEST='gg.cloud-gpu.request.v1';
    const RESULT='gg.cloud-gpu.result.v1';
    const OP=new Set(['ADD','SUB','XOR']);
    const report={schema:RESULT,status:'ERROR',energy:'NOT_MEASURED',stage:'CONFIG'};
    let device=null,scopePushed=false;
    let owned=[],errors=[],session=window.ggCloudGPUSession||null;
    const started=performance.now();
    function requireValue(ok,code) {if(!ok)throw new Error(code);}
    function integer(value,low,high,code) {
        requireValue(Number.isInteger(value)&&value>=low&&value<=high,code);return value;
    }
    function exactFields(value,names,code) {
        requireValue(value&&typeof value==='object'&&!Array.isArray(value)
            &&Object.keys(value).sort().join('|')===[...names].sort().join('|'),code);
    }
    function encodeWords(words) {
        requireValue(words instanceof Uint32Array&&words.length<=8192,'OUTPUT_WORDS_INVALID');
        const bytes=new Uint8Array(words.length*4),view=new DataView(bytes.buffer);
        for(let i=0;i<words.length;i++)view.setUint32(i*4,words[i],true);
        let text='';
        for(let i=0;i<bytes.length;i+=16384)text+=String.fromCharCode(...bytes.subarray(i,i+16384));
        return btoa(text);
    }
    function decodeWords(encoded,count) {
        integer(count,1,8192,'WORD_COUNT_INVALID');
        const byteCount=count*4;
        requireValue(typeof encoded==='string'&&encoded.length===4*Math.ceil(byteCount/3)
            &&/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded),
            'WORDS_ENCODING_INVALID');
        let text;
        try{text=atob(encoded);}catch{throw new Error('WORDS_ENCODING_INVALID');}
        requireValue(text.length===byteCount&&btoa(text)===encoded,'WORDS_ENCODING_INVALID');
        const bytes=Uint8Array.from(text,c=>c.charCodeAt(0)),view=new DataView(bytes.buffer);
        const words=new Uint32Array(count);
        for(let i=0;i<count;i++)words[i]=view.getUint32(i*4,true);
        return words;
    }
    function validateRequest(raw) {
        exactFields(raw,['schema','clouds','pointsPerCloud','phaseBits','words','steps','inverse'],'REQUEST_FIELDS_INVALID');
        requireValue(raw.schema===REQUEST,'REQUEST_SCHEMA_INVALID');
        const clouds=integer(raw.clouds,1,16,'CLOUD_COUNT_INVALID');
        const pointsPerCloud=integer(raw.pointsPerCloud,8,2048,'POINT_COUNT_INVALID');
        const phaseBits=integer(raw.phaseBits,2,12,'PHASE_WIDTH_INVALID');
        const count=clouds*pointsPerCloud;
        requireValue(count<=8192,'POINT_BUDGET_EXCEEDED');
        requireValue(typeof raw.inverse==='boolean','INVERSE_INVALID');
        requireValue(Array.isArray(raw.steps)&&raw.steps.length>=1&&raw.steps.length<=64,'PROGRAM_LENGTH_INVALID');
        const steps=raw.steps.map(step=>{
            exactFields(step,['operation','source','target'],'INSTRUCTION_FIELDS_INVALID');
            requireValue(OP.has(step.operation),'OPERATION_INVALID');
            const source=integer(step.source,0,clouds-1,'SOURCE_INVALID');
            const target=integer(step.target,0,clouds-1,'TARGET_INVALID');
            requireValue(source!==target,'SOURCE_TARGET_ALIAS');
            return {operation:step.operation,source,target};
        });
        const words=decodeWords(raw.words,count),mask=2**(phaseBits+2)-1;
        requireValue(words.every(word=>word<=mask),'WORD_OUTSIDE_CODEBOOK');
        return {clouds,pointsPerCloud,phaseBits,count,mask,steps,inverse:raw.inverse,words};
    }
    function inverseSchedule(steps) {
        return steps.slice().reverse().map(step=>({...step,
            operation:step.operation==='ADD'?'SUB':step.operation==='SUB'?'ADD':'XOR'}));
    }
    function reference(words,settings,steps) {
        // Independent packed integer reference. Uses arithmetic modulo rather
        // than the shader's power-of-two mask for ADD/SUB.
        const out=new Uint32Array(words),modulus=settings.mask+1,n=settings.pointsPerCloud;
        for(const step of steps)for(let point=0;point<n;point++) {
            const source=out[step.source*n+point],at=step.target*n+point,target=out[at];
            out[at]=step.operation==='XOR'?target^source
                :step.operation==='ADD'?(target+source)%modulus
                :(target-source+modulus)%modulus;
        }
        return out;
    }
    function shader(settings,steps) {
        const n=settings.pointsPerCloud,mask=settings.mask;
        const body=steps.map((step,i)=>{
            const a=`${step.source*n}u+j`,b=`${step.target*n}u+j`;
            const expression=step.operation==='XOR'?`b${i} ^ a${i}`
                :step.operation==='ADD'?`b${i} + a${i}`:`b${i} + ${mask+1}u - a${i}`;
            return `let a${i}=state[${a}]; let b${i}=state[${b}]; state[${b}]=(${expression}) & ${mask}u;`;
        }).join('\n');
        return `@group(0) @binding(0) var<storage, read_write> state:array<u32>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) id:vec3<u32>) {
    let j=id.x; if(j>=${n}u){return;}
    ${body}
}`;
    }
    // Testable pure protocol/CPU-oracle helpers. They never start a GPU job.
    window.ggCloudGPUHelpers=Object.freeze({validateRequest,encodeWords,decodeWords,
        inverseSchedule,reference,shader});
    function mismatchCount(actual,expected) {
        requireValue(actual.length===expected.length,'OUTPUT_LENGTH_INVALID');
        let count=0;for(let i=0;i<expected.length;i++)if(actual[i]!==expected[i])count++;
        return count;
    }
    function disposeSession(value) {
        if(!value)return;
        for(const object of value.owned.slice().reverse()){try{object.destroy();}catch{}}
        try{value.device.destroy();}catch{}
        if(window.ggCloudGPUSession===value)delete window.ggCloudGPUSession;
    }
    try {
        const settings=validateRequest(window.ggLogicLabConfig);
        const schedule=settings.inverse?inverseSchedule(settings.steps):settings.steps;
        const auditSchedule=inverseSchedule(schedule),bytes=settings.count*4;
        const referenceStart=performance.now();
        const expected=reference(settings.words,settings,schedule);
        const cpuReferenceMs=performance.now()-referenceStart;
        report.configuration={clouds:settings.clouds,pointsPerCloud:settings.pointsPerCloud,
            phaseBits:settings.phaseBits,count:settings.count,steps:schedule.length,inverse:settings.inverse};
        report.symbolUpdates=settings.pointsPerCloud*schedule.length;
        let adapterMs=0,allocationMs=0;
        if(session&&(session.clouds!==settings.clouds||session.pointsPerCloud!==settings.pointsPerCloud
            ||session.phaseBits!==settings.phaseBits)){
            disposeSession(session);session=null;
        }
        if(!session){
            if(!navigator.gpu){report.status='UNAVAILABLE';report.error='WEBGPU_UNAVAILABLE';return;}
            report.stage='ADAPTER';
            const adapterStart=performance.now();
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
            // A hash-only session may predate the first cloud program. Its
            // device is no longer needed once this program owns a new one.
            const obsoleteHash=window.ggCloudGPUHashSession;
            if(obsoleteHash&&obsoleteHash.device!==device){
                try{obsoleteHash.device.destroy();}catch{}
                if(window.ggCloudGPUHashSession===obsoleteHash)delete window.ggCloudGPUHashSession;
            }
            adapterMs=performance.now()-adapterStart;
            device.addEventListener('uncapturederror',()=>errors.push('UNCAPTURED_GPU_ERROR'));
            device.lost.then(info=>{if(info.reason!=='destroyed')errors.push('GPU_DEVICE_LOST');});
            device.pushErrorScope('validation');scopePushed=true;
            function buffer(size,usage) {
                const value=device.createBuffer({size,usage});owned.push(value);return value;
            }
            report.stage='ALLOCATE';
            const allocationStart=performance.now();
            const state=buffer(bytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST|GPUBufferUsage.COPY_SRC);
            const staging=buffer(bytes,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
            const backup=buffer(bytes,GPUBufferUsage.COPY_DST|GPUBufferUsage.COPY_SRC);
            const queries=timestamp?device.createQuerySet({type:'timestamp',count:2}):null;
            if(queries)owned.push(queries);
            const queryResolve=timestamp?buffer(16,GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC):null;
            const queryRead=timestamp?buffer(16,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ):null;
            allocationMs=performance.now()-allocationStart;
            session={device,owned,errors,state,staging,backup,queries,queryResolve,queryRead,timestamp,
                clouds:settings.clouds,pointsPerCloud:settings.pointsPerCloud,phaseBits:settings.phaseBits,
                adapter:report.adapter,shadow:null,runs:window.ggCloudGPUCounters?.runs||0,
                uploads:window.ggCloudGPUCounters?.uploads||0};
        }else{
            device=session.device;owned=session.owned;errors=session.errors;
            requireValue(!errors.length,'GPU_DEVICE_UNAVAILABLE');
            report.adapter=session.adapter;
            device.pushErrorScope('validation');scopePushed=true;
        }
        const {state,staging,backup,queries,queryResolve,queryRead,timestamp}=session;
        const stateReused=!!session.shadow&&!mismatchCount(settings.words,session.shadow);
        report.buffers={stateBytes:bytes,stagingBytes:bytes,backupBytes:bytes,queryBufferBytes:timestamp?32:0,
            allocatedBytes:bytes*3+(timestamp?32:0),queryCount:timestamp?2:0,
            scope:'Explicit WebGPU buffers only; driver allocations, compiled pipelines, CPU input/reference/output and UI memory are additional.'};
        report.gpuStateBytes=bytes;report.explicitGpuBufferBytes=report.buffers.allocatedBytes;
        report.stage='COMPILE';
        const compileStart=performance.now();
        async function pipeline(steps) {
            const module=device.createShaderModule({code:shader(settings,steps)});
            const compilation=await module.getCompilationInfo();
            requireValue(!compilation.messages.some(message=>message.type==='error'),'GPU_SHADER_COMPILATION_FAILED');
            const value=await device.createComputePipelineAsync({layout:'auto',compute:{module,entryPoint:'main'}});
            const bind=device.createBindGroup({layout:value.getBindGroupLayout(0),entries:[
                {binding:0,resource:{buffer:state}}]});
            return {pipeline:value,bind};
        }
        const main=await pipeline(schedule),audit=await pipeline(auditSchedule);
        const compileMs=performance.now()-compileStart;
        report.stage='UPLOAD';
        let uploadMs=0;
        if(!stateReused){
            const uploadStart=performance.now();
            const upload=new Uint8Array(bytes),uploadView=new DataView(upload.buffer);
            for(let i=0;i<settings.count;i++)uploadView.setUint32(i*4,settings.words[i],true);
            device.queue.writeBuffer(state,0,upload);
            await device.queue.onSubmittedWorkDone();
            uploadMs=performance.now()-uploadStart;session.uploads++;
        }
        async function copyState(from,to) {
            const began=performance.now(),encoder=device.createCommandEncoder();
            encoder.copyBufferToBuffer(from,0,to,0,bytes);
            device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();
            return performance.now()-began;
        }
        async function execute(compiled) {
            const start=performance.now(),encoder=device.createCommandEncoder();
            const pass=encoder.beginComputePass(timestamp?{timestampWrites:{querySet:queries,
                beginningOfPassWriteIndex:0,endOfPassWriteIndex:1}}:{});
            pass.setPipeline(compiled.pipeline);pass.setBindGroup(0,compiled.bind);
            pass.dispatchWorkgroups(Math.ceil(settings.pointsPerCloud/64));pass.end();
            if(timestamp){encoder.resolveQuerySet(queries,0,2,queryResolve,0);
                encoder.copyBufferToBuffer(queryResolve,0,queryRead,0,16);}
            device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();
            const computeWallMs=performance.now()-start;
            let gpuMs=null,queryReadbackMs=0;
            if(timestamp) {
                const began=performance.now();await queryRead.mapAsync(GPUMapMode.READ);
                try {const ticks=new DataView(queryRead.getMappedRange());
                    gpuMs=Number(ticks.getBigUint64(8,true)-ticks.getBigUint64(0,true))/1e6;
                    requireValue(Number.isFinite(gpuMs)&&gpuMs>=0,'GPU_TIMESTAMP_INVALID');
                } finally {queryRead.unmap();}
                queryReadbackMs=performance.now()-began;
            }
            return {computeWallMs,gpuMs,queryReadbackMs};
        }
        async function readState() {
            const began=performance.now(),encoder=device.createCommandEncoder();
            encoder.copyBufferToBuffer(state,0,staging,0,bytes);
            device.queue.submit([encoder.finish()]);await staging.mapAsync(GPUMapMode.READ);
            let out;
            try {const view=new DataView(staging.getMappedRange());out=new Uint32Array(settings.count);
                for(let i=0;i<out.length;i++)out[i]=view.getUint32(i*4,true);
            } finally {staging.unmap();}
            return {words:out,ms:performance.now()-began};
        }
        report.stage='COMPUTE';const execution=await execute(main);
        report.stage='READBACK';const output=await readState();
        report.stage='VERIFY';
        const mismatches=mismatchCount(output.words,expected);
        const targets=new Set(schedule.map(step=>step.target));
        let untouchedCloudMismatches=0;
        for(let i=0;i<settings.count;i++)if(!targets.has(Math.floor(i/settings.pointsPerCloud))
            &&output.words[i]!==settings.words[i])untouchedCloudMismatches++;
        requireValue(!mismatches&&!untouchedCloudMismatches,'GPU_RESULT_MISMATCH');
        // Audit executes the exact inverse on the SAME resident state. Reading
        // output above does not upload data or reset that device buffer.
        let preservationMs=await copyState(state,backup);
        report.stage='INVERSE_AUDIT';const inverseExecution=await execute(audit);
        const inverseOutput=await readState();
        const inverseMismatches=mismatchCount(inverseOutput.words,settings.words);
        requireValue(!inverseMismatches,'GPU_INVERSE_AUDIT_MISMATCH');
        preservationMs+=await copyState(backup,state);
        const validation=await device.popErrorScope();scopePushed=false;
        requireValue(!validation&&!errors.length,'GPU_VALIDATION_FAILED');
        report.timing=timestamp?'GPU_TIMESTAMP_AND_COMPLETED_WALL':'COMPLETED_WALL_ONLY';
        report.timings={adapterMs,allocationMs,compileMs,uploadMs,
            computeWallMs:execution.computeWallMs,readbackMs:output.ms,gpuMs:execution.gpuMs,
            queryReadbackMs:execution.queryReadbackMs,cpuReferenceMs,preservationMs,
            auditComputeWallMs:inverseExecution.computeWallMs,auditReadbackMs:inverseOutput.ms,
            auditGpuMs:inverseExecution.gpuMs,auditQueryReadbackMs:inverseExecution.queryReadbackMs};
        report.gpuTimingResolved=timestamp&&execution.gpuMs>=1;
        report.correctness={mismatches,inverseMismatches,untouchedCloudMismatches,
            checkedWords:settings.count,inverseCheckedWords:settings.count};
        report.residentDuringProgram=true;report.hostTransfersBetweenSteps=0;
        session.shadow=new Uint32Array(output.words);session.runs++;
        window.ggCloudGPUSession=session;
        window.ggCloudGPUCounters={runs:session.runs,uploads:session.uploads};
        report.persistentSession=true;report.residentAfterProgram=true;report.stateReused=stateReused;
        report.sessionRuns=session.runs;report.cumulativeUploads=session.uploads;
        report.uploadCount=stateReused?0:1;report.readbackCount=2;report.deviceStateCopies=2;
        report.timestampReadbackCount=timestamp?2:0;
        report.hostTransferBytes={stateUpload:stateReused?0:bytes,stateReadback:bytes*2,
            timestampReadback:timestamp?32:0};
        report.words=encodeWords(output.words);
        report.limitations=[
            'One bounded program execution, not a steady-state throughput benchmark or generic acceleration claim.',
            'Packed working symbols reside on the GPU during the program and inverse audit; CPU input/reference and readback copies remain for verification.',
            'The main output and inverse audit each read all words once. No host transfer occurs between program instructions.',
            'GPU timestamps cover the compute pass only; completed wall time includes recording, submission, synchronization and timestamp resolve/copy.',
            'Readback time includes the staging copy, map and CPU decoding. Compilation, initial upload and inverse audit are separate.',
            'The verified main output remains in the device buffer for the next explicit job. Changed input is uploaded; every job still reads back and verifies all output. GPU SHA-256 is not implemented.',
            'A GPU-only backup preserves main output during the inverse audit. Session release, cancellation, idle expiry or hiding the lab closes the owning runtime.',
            'Timestamp samples below one millisecond are unresolved for speed ratios. Energy and generated ISA were not measured.'
        ];
        report.stage='COMPLETE';report.status='PASS';
    } catch(error) {
        report.status='ERROR';
        // Messages from protocol checks contain codes only; arbitrary runtime
        // exceptions and device strings never include the supplied data.
        const code=String(error?.message||'');
        report.error=/^[A-Z][A-Z0-9_]{0,80}$/.test(code)?code:'GPU_EXECUTION_FAILED';
        delete report.words;
    } finally {
        if(device&&scopePushed){try{await device.popErrorScope();}catch{}}
        if(report.status!=='PASS'){
            if(session)disposeSession(session);
            else{
                for(const object of owned.slice().reverse()){try{object.destroy();}catch{}}
                if(device){try{device.destroy();}catch{}}
            }
            report.residentAfterProgram=false;
        }
        report.kernelWallMs=performance.now()-started;
        window.ggLogicLabResult=report;
        // The owned CDP runner reads the structured value directly. Never log
        // packed payloads or full results into console/chat/runtime logs.
    }
})();
