/* Bounded real WebGPU SHA-256 over exact supplied bytes. FIPS 180-4, sections
 * 5.1.1 and 6.2: https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.180-4.pdf
 * This implementation is independently checked, not NIST/FIPS validated.
 * One invocation hashes one message. Host padding/upload and full digest
 * readback are explicit costs; retained cloud program state is never changed.
 */
(async()=>{
    'use strict';
    const REQUEST='gg.cloud-gpu.hash-request.v1',RESULT='gg.cloud-gpu.hash-result.v1';
    const report={schema:RESULT,status:'ERROR',energy:'NOT_MEASURED',stage:'CONFIG'};
    const started=performance.now(),owned=[];
    let device=null,scopePushed=false,borrowed=false,hashSession=null;
    function requireValue(ok,code){if(!ok)throw new Error(code);}
    function decodeMessage(encoded){
        requireValue(typeof encoded==='string'&&encoded.length<=4*Math.ceil(131072/3)
            &&/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded),
            'HASH_MESSAGE_ENCODING_INVALID');
        let text;try{text=atob(encoded);}catch{throw new Error('HASH_MESSAGE_ENCODING_INVALID');}
        requireValue(text.length<=131072&&btoa(text)===encoded,'HASH_MESSAGE_ENCODING_INVALID');
        return Uint8Array.from(text,c=>c.charCodeAt(0));
    }
    function validateRequest(raw){
        requireValue(raw&&typeof raw==='object'&&!Array.isArray(raw)
            &&Object.keys(raw).sort().join('|')==='messages|schema','HASH_REQUEST_FIELDS_INVALID');
        requireValue(raw.schema===REQUEST,'HASH_REQUEST_SCHEMA_INVALID');
        requireValue(Array.isArray(raw.messages)&&raw.messages.length>=1&&raw.messages.length<=17,
            'HASH_MESSAGE_COUNT_INVALID');
        const messages=raw.messages.map(decodeMessage);
        const totalBytes=messages.reduce((n,value)=>n+value.length,0);
        requireValue(totalBytes<=524288,'HASH_TOTAL_BYTE_BUDGET_EXCEEDED');
        return {messages,totalBytes,messageCount:messages.length};
    }
    function padMessages(messages){
        requireValue(Array.isArray(messages)&&messages.length>=1&&messages.length<=17
            &&messages.every(value=>value instanceof Uint8Array&&value.length<=131072),
            'HASH_RAW_MESSAGES_INVALID');
        requireValue(messages.reduce((n,value)=>n+value.length,0)<=524288,'HASH_TOTAL_BYTE_BUDGET_EXCEEDED');
        const lengths=messages.map(value=>Math.ceil((value.length+9)/64)*64);
        const paddedBytes=lengths.reduce((sum,n)=>sum+n,0),words=new Uint32Array(paddedBytes/4);
        const descriptors=new Uint32Array(messages.length*2);
        let offset=0;
        for(let i=0;i<messages.length;i++){
            const input=messages[i],length=lengths[i],padded=new Uint8Array(length);
            padded.set(input);padded[input.length]=0x80;
            const view=new DataView(padded.buffer);
            view.setBigUint64(length-8,BigInt(input.length)*8n,false);
            descriptors[i*2]=offset;descriptors[i*2+1]=length/64;
            for(let j=0;j<length/4;j++)words[offset+j]=view.getUint32(j*4,false);
            offset+=length/4;
        }
        return {words,descriptors,paddedBytes};
    }
    function littleEndianBytes(words){
        requireValue(words instanceof Uint32Array,'HASH_WORDS_INVALID');
        const bytes=new Uint8Array(words.length*4),view=new DataView(bytes.buffer);
        for(let i=0;i<words.length;i++)view.setUint32(i*4,words[i],true);
        return bytes;
    }
    function digestHex(view,count){
        requireValue(view instanceof DataView&&Number.isInteger(count)&&count>=1&&count<=17
            &&view.byteLength===count*32,'HASH_DIGEST_LENGTH_INVALID');
        return Array.from({length:count},(_,i)=>{
            let result='';for(let j=0;j<8;j++)result+=view.getUint32(i*32+j*4,true).toString(16).padStart(8,'0');
            return result;
        });
    }
    function shader(messageCount){
        requireValue(Number.isInteger(messageCount)&&messageCount>=1&&messageCount<=17,'HASH_MESSAGE_COUNT_INVALID');
        return `
@group(0) @binding(0) var<storage, read> inputWords:array<u32>;
@group(0) @binding(1) var<storage, read> descriptors:array<u32>;
@group(0) @binding(2) var<storage, read_write> digests:array<u32>;
${sha256WGSL()}
@compute @workgroup_size(1)
fn main(@builtin(global_invocation_id) id:vec3<u32>){
    let message=id.x;let count=arrayLength(&descriptors)/2u;if(message>=count){return;}
    let offset=descriptors[message*2u];let blocks=descriptors[message*2u+1u];
    var H=initialHash;
    var W:array<u32,16>;
    for(var block=0u;block<blocks;block++){
        for(var t=0u;t<16u;t++){W[t]=inputWords[offset+block*16u+t];}
        H=compress256(H,W);
    }
    for(var t=0u;t<8u;t++){digests[message*8u+t]=H[t];}
}`;
    }
    // Standard SHA-256 compression is shared by the archive and the bounded
    // Logiklabb block-header kernel. Neither caller skips any digest round.
    function sha256WGSL(){
        return `const K=array<u32,64>(
0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u);
fn rotr(x:u32,n:u32)->u32{return (x>>n)|(x<<(32u-n));}
    const initialHash=array<u32,8>(0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,
        0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u);

fn compress256(previous:array<u32,8>, words:array<u32,16>)->array<u32,8>{
    var H=previous;
    var W:array<u32,64>;
    for(var t=0u;t<16u;t++){W[t]=words[t];}
        for(var t=16u;t<64u;t++){
            let x=W[t-15u];let y=W[t-2u];
            let s0=rotr(x,7u)^rotr(x,18u)^(x>>3u);
            let s1=rotr(y,17u)^rotr(y,19u)^(y>>10u);
            W[t]=W[t-16u]+s0+W[t-7u]+s1;
        }
        var a=H[0];var b=H[1];var c=H[2];var d=H[3];
        var e=H[4];var f=H[5];var g=H[6];var h=H[7];
        for(var t=0u;t<64u;t++){
            let S1=rotr(e,6u)^rotr(e,11u)^rotr(e,25u);
            let choose=(e&f)^((~e)&g);let T1=h+S1+choose+K[t]+W[t];
            let S0=rotr(a,2u)^rotr(a,13u)^rotr(a,22u);
            let majority=(a&b)^(a&c)^(b&c);let T2=S0+majority;
            h=g;g=f;f=e;e=d+T1;d=c;c=b;b=a;a=T1+T2;
        }
        H[0]+=a;H[1]+=b;H[2]+=c;H[3]+=d;H[4]+=e;H[5]+=f;H[6]+=g;H[7]+=h;
    return H;
}`;
    }
    window.ggCloudGPUHashHelpers=Object.freeze({validateRequest,padMessages,digestHex,littleEndianBytes,shader,sha256WGSL});
    function disposeHashSession(session){
        if(!session)return;
        try{session.device.destroy();}catch{}
        if(window.ggCloudGPUHashSession===session)delete window.ggCloudGPUHashSession;
    }
    try{
        const settings=validateRequest(window.ggLogicLabConfig);
        report.configuration={messageCount:settings.messageCount,totalBytes:settings.totalBytes};
        report.messageCount=settings.messageCount;report.inputBytes=settings.totalBytes;
        requireValue(globalThis.crypto?.subtle,'HASH_WEBCRYPTO_UNAVAILABLE');
        report.stage='REFERENCE';
        const referenceStart=performance.now(),expected=[];
        for(const bytes of settings.messages){
            const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
            expected.push(Array.from(digest,x=>x.toString(16).padStart(2,'0')).join(''));
        }
        const cpuReferenceMs=performance.now()-referenceStart;
        const paddingStart=performance.now(),padded=padMessages(settings.messages);
        const paddingMs=performance.now()-paddingStart;
        const computeSession=window.ggCloudGPUSession||null;
        let errors=[],adapterMs=0;
        report.stage='ADAPTER';
        if(computeSession){
            requireValue(computeSession.device&&computeSession.adapter
                &&Array.isArray(computeSession.errors)&&!computeSession.errors.length,'HASH_COMPUTE_DEVICE_UNAVAILABLE');
            const obsolete=window.ggCloudGPUHashSession;
            if(obsolete&&obsolete.device!==computeSession.device)disposeHashSession(obsolete);
            device=computeSession.device;borrowed=true;report.adapter=computeSession.adapter;
            errors=computeSession.errors;
        }else{
            hashSession=window.ggCloudGPUHashSession||null;
            if(hashSession){
                requireValue(!hashSession.errors.length,'HASH_DEVICE_UNAVAILABLE');
                device=hashSession.device;errors=hashSession.errors;report.adapter=hashSession.adapter;
            }else{
                if(!navigator.gpu){report.status='UNAVAILABLE';report.error='WEBGPU_UNAVAILABLE';return;}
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
                adapterMs=performance.now()-adapterStart;
                device.addEventListener('uncapturederror',()=>errors.push('UNCAPTURED_GPU_ERROR'));
                device.lost.then(info=>{if(info.reason!=='destroyed')errors.push('GPU_DEVICE_LOST');});
                hashSession={device,errors,adapter:report.adapter};
            }
        }
        requireValue(report.adapter.fallback!==true,'HASH_SOFTWARE_ADAPTER');
        device.pushErrorScope('validation');scopePushed=true;
        const timestamp=device.features.has('timestamp-query');
        function buffer(size,usage){const value=device.createBuffer({size,usage});owned.push(value);return value;}
        const outputBytes=settings.messageCount*32,descriptorBytes=padded.descriptors.byteLength;
        report.stage='ALLOCATE';const allocationStart=performance.now();
        const input=buffer(padded.paddedBytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
        const descriptors=buffer(descriptorBytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST);
        const output=buffer(outputBytes,GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC);
        const staging=buffer(outputBytes,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ);
        const querySet=timestamp?device.createQuerySet({type:'timestamp',count:2}):null;
        if(querySet)owned.push(querySet);
        const queryResolve=timestamp?buffer(16,GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC):null;
        const queryRead=timestamp?buffer(16,GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ):null;
        const allocationMs=performance.now()-allocationStart;
        report.hashBufferBytes=padded.paddedBytes+descriptorBytes+outputBytes*2+(timestamp?32:0);
        report.explicitGpuBufferBytes=report.hashBufferBytes;
        report.buffers={inputBytes:padded.paddedBytes,descriptorBytes,outputBytes,stagingBytes:outputBytes,
            queryBufferBytes:timestamp?32:0,allocatedBytes:report.hashBufferBytes,
            scope:'Transient hash buffers only; retained cloud buffers, driver/browser allocations, pipelines, CPU bytes and reference are additional.'};
        report.paddedBytes=padded.paddedBytes;
        report.stage='COMPILE';const compileStart=performance.now();
        const module=device.createShaderModule({code:shader(settings.messageCount)});
        const compilation=await module.getCompilationInfo();
        requireValue(!compilation.messages.some(message=>message.type==='error'),'HASH_SHADER_COMPILATION_FAILED');
        const pipeline=await device.createComputePipelineAsync({layout:'auto',compute:{module,entryPoint:'main'}});
        const bind=device.createBindGroup({layout:pipeline.getBindGroupLayout(0),entries:[
            {binding:0,resource:{buffer:input}},{binding:1,resource:{buffer:descriptors}},
            {binding:2,resource:{buffer:output}}]});
        const compileMs=performance.now()-compileStart;
        report.stage='UPLOAD';const uploadStart=performance.now();
        device.queue.writeBuffer(input,0,littleEndianBytes(padded.words));
        device.queue.writeBuffer(descriptors,0,littleEndianBytes(padded.descriptors));
        await device.queue.onSubmittedWorkDone();const uploadMs=performance.now()-uploadStart;
        report.stage='COMPUTE';const computeStart=performance.now(),encoder=device.createCommandEncoder();
        const pass=encoder.beginComputePass(timestamp?{timestampWrites:{querySet,
            beginningOfPassWriteIndex:0,endOfPassWriteIndex:1}}:{});
        pass.setPipeline(pipeline);pass.setBindGroup(0,bind);pass.dispatchWorkgroups(settings.messageCount);pass.end();
        if(timestamp){encoder.resolveQuerySet(querySet,0,2,queryResolve,0);
            encoder.copyBufferToBuffer(queryResolve,0,queryRead,0,16);}
        device.queue.submit([encoder.finish()]);await device.queue.onSubmittedWorkDone();
        const computeWallMs=performance.now()-computeStart;
        let gpuMs=null,queryReadbackMs=0;
        if(timestamp){
            const began=performance.now();await queryRead.mapAsync(GPUMapMode.READ);
            try{const values=new DataView(queryRead.getMappedRange());
                gpuMs=Number(values.getBigUint64(8,true)-values.getBigUint64(0,true))/1e6;
                requireValue(Number.isFinite(gpuMs)&&gpuMs>=0,'HASH_TIMESTAMP_INVALID');
            }finally{queryRead.unmap();}
            queryReadbackMs=performance.now()-began;
        }
        report.stage='READBACK';const readStart=performance.now(),copy=device.createCommandEncoder();
        copy.copyBufferToBuffer(output,0,staging,0,outputBytes);device.queue.submit([copy.finish()]);
        await staging.mapAsync(GPUMapMode.READ);let digests;
        try{digests=digestHex(new DataView(staging.getMappedRange()),settings.messageCount);}finally{staging.unmap();}
        const readbackMs=performance.now()-readStart;
        report.stage='VERIFY';
        const mismatches=digests.reduce((count,hash,i)=>count+Number(hash!==expected[i]),0);
        requireValue(!mismatches,'HASH_GPU_DIGEST_MISMATCH');
        const validation=await device.popErrorScope();scopePushed=false;
        requireValue(!validation&&!errors.length,'HASH_GPU_VALIDATION_FAILED');
        if(hashSession)window.ggCloudGPUHashSession=hashSession;
        report.digests=digests;report.correctness={mismatches,checkedMessages:settings.messageCount};
        report.timings={adapterMs,allocationMs,compileMs,uploadMs,computeWallMs,readbackMs,gpuMs,
            cpuReferenceMs,paddingMs,queryReadbackMs};
        report.gpuTimingResolved=timestamp&&gpuMs>=1;
        report.timing=timestamp?'GPU_TIMESTAMP_AND_COMPLETED_WALL':'COMPLETED_WALL_ONLY';
        report.uploadCount=2;report.readbackCount=1;report.timestampReadbackCount=timestamp?1:0;
        report.hostTransferBytes={inputUpload:padded.paddedBytes,descriptorUpload:descriptorBytes,
            digestReadback:outputBytes,timestampReadback:timestamp?16:0};
        report.persistentSession=true;report.residentAfterJob=true;
        report.gpuStateBytes=computeSession?computeSession.clouds*computeSession.pointsPerCloud*4:0;
        report.borrowedComputeDevice=borrowed;report.hashBuffersRetained=false;
        report.limitations=[
            'Real GPU SHA-256 over uploaded exact bytes; canonical serialization and padding remain CPU work.',
            'Every digest is read back and checked with independent WebCrypto; no GPU-only archive commit.',
            'One invocation per message, not a steady-state throughput or speedup benchmark.',
            'Transient hash buffers are destroyed after this job; the owned runtime/device can serve the next explicit batch.',
            'Explicit buffer counts exclude retained cloud state, driver allocations, pipelines and browser/CPU copies.',
            'Compute timestamps below one millisecond are unresolved for speed ratios. Energy was not measured.'
        ];
        report.status='PASS';report.stage='COMPLETE';
    }catch(error){
        const code=String(error?.message||'');
        report.status='ERROR';report.error=/^[A-Z][A-Z0-9_]{0,80}$/.test(code)?code:'HASH_GPU_EXECUTION_FAILED';
        delete report.digests;
    }finally{
        if(device&&scopePushed){try{await device.popErrorScope();}catch{}}
        for(const object of owned.slice().reverse()){try{object.destroy();}catch{}}
        if(report.status!=='PASS'){
            if(hashSession)disposeHashSession(hashSession);
            // A borrowed compute device belongs to the cloud program session.
            // Only the owning native runtime may discard that session.
            report.residentAfterJob=false;
        }
        report.hashBuffersRetained=false;report.kernelWallMs=performance.now()-started;
        window.ggLogicLabResult=report;
    }
})();
