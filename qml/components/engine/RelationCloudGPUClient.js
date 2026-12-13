/* Explicit finite programs through an owned, time-limited local GPU session.
 * Verified output synchronizes the CPU display copy after every program. The
 * next program can reuse resident state; inspection never starts computation.
 */
const TERMINAL=new Set(['PASS','ERROR','UNAVAILABLE','SOFTWARE_ONLY','CANCELLED','BUSY']);
// Rotate only after a completed native job. This leaves room for the maximum
// 110 s native operation, a 60 s idle gap and the bounded bridge/control wait.
const ROTATE_BELOW_LIFETIME_MS=185000;
export function hashRequest(messages) {
    if(!Array.isArray(messages)||messages.length<1||messages.length>17)
        throw new Error('GPU_HASH_MESSAGE_COUNT_INVALID');
    let total=0;
    const encoded=messages.map(bytes=>{
        if(!(bytes instanceof Uint8Array)||bytes.length>131072)throw new Error('GPU_HASH_MESSAGE_INVALID');
        total+=bytes.length;if(total>524288)throw new Error('GPU_HASH_BYTE_BUDGET_EXCEEDED');
        let value='';for(let i=0;i<bytes.length;i+=16384)value+=String.fromCharCode(...bytes.subarray(i,i+16384));
        return btoa(value);
    });
    return {schema:'gg.cloud-gpu.hash-request.v1',messages:encoded};
}
export function encodeWords(words) {
    if(!(words instanceof Uint32Array)||words.length>8192)throw new Error('GPU_WORDS_INVALID');
    const bytes=new Uint8Array(words.length*4), view=new DataView(bytes.buffer);
    for(let i=0;i<words.length;i++)view.setUint32(i*4,words[i],true);
    let text='';for(let i=0;i<bytes.length;i+=16384)text+=String.fromCharCode(...bytes.subarray(i,i+16384));
    return btoa(text);
}
export function decodeWords(text,count,mask) {
    if(!Number.isInteger(count)||count<1||count>8192||typeof text!=='string'
        ||!Number.isInteger(mask)||mask<15||mask>16383||((mask+1)&mask)!==0
        ||text.length!==4*Math.ceil(count*4/3)||!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(text))
        throw new Error('GPU_OUTPUT_ENCODING_INVALID');
    const binary=atob(text);
    if(binary.length!==count*4||btoa(binary)!==text)throw new Error('GPU_OUTPUT_LENGTH_INVALID');
    const bytes=Uint8Array.from(binary,c=>c.charCodeAt(0)), view=new DataView(bytes.buffer),out=new Uint32Array(count);
    for(let i=0;i<count;i++){
        out[i]=view.getUint32(i*4,true);if(out[i]>mask)throw new Error('GPU_OUTPUT_OUTSIDE_CODEBOOK');
    }
    return out;
}
export function normalizeProgram(steps,clouds) {
    if(!Number.isInteger(clouds)||clouds<1||clouds>16)throw new Error('GPU_CLOUD_COUNT_INVALID');
    if(!Array.isArray(steps)||!steps.length||steps.length>64)throw new Error('GPU_PROGRAM_LENGTH_INVALID');
    return steps.map(step=>{
        if(!step||!['ADD','SUB','XOR'].includes(step.operation)||!Number.isInteger(step.source)
            ||!Number.isInteger(step.target)||step.source<0||step.target<0||step.source>=clouds
            ||step.target>=clouds||step.source===step.target)throw new Error('GPU_INSTRUCTION_INVALID');
        return {operation:step.operation,source:step.source,target:step.target};
    });
}
export function inverseProgram(steps) {
    return [...steps].reverse().map(step=>({...step,
        operation:step.operation==='ADD'?'SUB':step.operation==='SUB'?'ADD':'XOR'}));
}
/* All workbenches share one native runtime. Register an outgoing cleanup before
 * calling the bridge so another client cannot start while that cleanup is in
 * flight. Failed cleanup remains a barrier until an explicit successful retry;
 * observing residency never retries cleanup or starts a program. */
export function createGpuTransport({call,now=()=>performance.now(),
                                   sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms)),
                                   pollMs=25,timeoutMs=15000}={}) {
    if(typeof call!=='function'||typeof now!=='function'||typeof sleep!=='function'
        ||!Number.isInteger(pollMs)||pollMs<10||pollMs>1000
        ||!Number.isInteger(timeoutMs)||timeoutMs<100||timeoutMs>15000)
        throw new Error('GPU_TRANSPORT_CONFIG_INVALID');
    const pending=new Set();let failure=null,failureVersion=0;
    function checkResidency(value) {
        if(!value||!['IDLE','RELEASING'].includes(value.status)||value.resident!==false
            ||value.gpuStateBytes!==0||typeof value.leaseRemainingMs!=='number'
            ||!Number.isFinite(value.leaseRemainingMs)||value.leaseRemainingMs<0)
            throw new Error('GPU_RELEASE_UNVERIFIED');
        // A retry can carry diagnostics from its previous failed cleanup until
        // native cleanup publishes its new terminal result.
        if(value.status==='IDLE'&&(value.error||value.controller_scratch_cleaned===false))
            throw new Error('GPU_RELEASE_UNVERIFIED');
        return value.status==='IDLE';
    }
    function cleanup(action,payload) {
        const record={expired:false,promise:null},retryThrough=failureVersion,began=now();
        pending.add(record);
        const checkDeadline=()=>{
            if(record.expired||now()-began>=timeoutMs)throw new Error('GPU_RELEASE_TIMEOUT');
        };
        let timer;
        const deadline=new Promise((_,reject)=>{timer=setTimeout(()=>{
            record.expired=true;reject(new Error('GPU_RELEASE_TIMEOUT'));
        },timeoutMs);});
        const operation=(async()=>{
            const response=await call(action,payload);checkDeadline();
            const transitional=response?.status==='RELEASING'||action==='cancel'&&response?.status==='CANCELLED';
            if(!response||typeof response!=='object'
                ||!transitional&&response.status!=='IDLE'&&!(action==='cancel'&&response.status==='PASS')
                ||!transitional&&(response.error||response.controller_scratch_cleaned===false))
                throw new Error('GPU_RELEASE_UNVERIFIED');
            let residency=await call('resident','');checkDeadline();
            while(!checkResidency(residency)) {
                await sleep(pollMs);checkDeadline();
                residency=await call('resident','');checkDeadline();
            }
            return action==='release'?residency:response;
        })();
        record.promise=Promise.race([operation,deadline]).then(value=>{
            if(failureVersion===retryThrough)failure=null;
            return value;
        },error=>{
            failure=error;failureVersion++;throw error;
        }).finally(()=>{record.expired=true;clearTimeout(timer);pending.delete(record);});
        return record.promise;
    }
    return async function transport(action,payload='') {
        if(action==='cancel'||action==='release')return cleanup(action,payload);
        if(action==='start') {
            while(pending.size)await Promise.allSettled([...pending].map(record=>record.promise));
            if(failure)throw failure;
        }
        return call(action,payload);
    };
}
export function createGpuClient({call,isActive=()=>true,pollMs=150,timeoutMs=120000,
                                now=()=>performance.now(),sleep=ms=>new Promise(r=>setTimeout(r,ms))}={}) {
    if(typeof call!=='function'||typeof isActive!=='function'||typeof now!=='function'||typeof sleep!=='function'
        ||!Number.isInteger(pollMs)||pollMs<10||pollMs>1000||!Number.isInteger(timeoutMs)||timeoutMs<100||timeoutMs>125000)
        throw new Error('GPU_CLIENT_CONFIG_INVALID');
    let job=null,releasing=null,generation=0,releaseUnverified=false;
    let resident={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};
    const forget=()=>{resident={status:'IDLE',resident:false,gpuStateBytes:0,leaseRemainingMs:0};};
    function acceptResidency(value) {
        if(value?.error||value?.controller_scratch_cleaned===false)
            throw new Error('GPU_RELEASE_UNVERIFIED');
        if(!value||!['RESIDENT','IDLE','RELEASING'].includes(value.status)||typeof value.resident!=='boolean'
            ||!Number.isInteger(value.gpuStateBytes)||value.gpuStateBytes<0||value.gpuStateBytes>32768
            ||typeof value.leaseRemainingMs!=='number'||!Number.isFinite(value.leaseRemainingMs)||value.leaseRemainingMs<0)
            throw new Error('GPU_RESIDENCY_STATUS_INVALID');
        if((value.status==='RESIDENT')!==value.resident||(!value.resident&&value.gpuStateBytes!==0))
            throw new Error('GPU_RESIDENCY_STATUS_INVALID');
        if(value.lifetimeRemainingMs!==undefined&&(typeof value.lifetimeRemainingMs!=='number'
            ||!Number.isFinite(value.lifetimeRemainingMs)||value.lifetimeRemainingMs<0
            ||value.lifetimeRemainingMs>600000||!value.resident&&value.lifetimeRemainingMs!==0))
            throw new Error('GPU_RESIDENCY_STATUS_INVALID');
        resident={status:value.status,resident:value.resident,gpuStateBytes:value.gpuStateBytes,
            leaseRemainingMs:value.leaseRemainingMs,
            ...(value.lifetimeRemainingMs===undefined?{}:{lifetimeRemainingMs:value.lifetimeRemainingMs})};
        return {...resident};
    }
    async function inspectResidency() {
        if(job||releasing||!resident.resident||!isActive())return {...resident};
        const observed=generation,value=await call('resident','');
        if(observed===generation)acceptResidency(value);
        return {...resident};
    }
    async function releaseOwned() {
        if(releasing)return releasing;
        if(!resident.resident&&!releaseUnverified)return {...resident};
        generation++;forget();releaseUnverified=true;
        const pending=(async()=>{
            let value=await call('release',''),began=now();
            while(value?.status==='RELEASING') {
                if(now()-began>15000)throw new Error('GPU_RELEASE_TIMEOUT');
                await sleep(pollMs);value=await call('resident','');
            }
            const result=acceptResidency(value);
            if(result.status!=='IDLE'||result.resident)throw new Error('GPU_RELEASE_UNVERIFIED');
            releaseUnverified=false;return result;
        })();
        releasing=pending;
        try{return await pending;}finally{if(releasing===pending)releasing=null;}
    }
    async function release() {
        if(job)throw new Error('GPU_CLIENT_BUSY');
        return releaseOwned();
    }
    async function cancel() {
        if(!job){if(!resident.resident&&!releaseUnverified)return false;await release();return true;}
        const owned=job;owned.cancelled=true;
        if(owned.cancelPromise)return owned.cancelPromise;
        generation++;forget();
        if(!owned.admitted)return true;
        // Native cancellation starts asynchronous cleanup. Retain the right
        // to retry our own release until that cleanup is actually verified.
        releaseUnverified=true;
        // The run loop can wake after an external cancel has already released
        // the shared runtime. Never let that stale wake cancel a later job.
        owned.cancelPromise=(async()=>{
            try{await call('cancel','');}catch{ /* A cancelled output is never applied. */ }
            return true;
        })();
        return owned.cancelPromise;
    }
    async function run(request) {
        if(job)throw new Error('GPU_CLIENT_BUSY');
        if(!isActive())throw new Error('GPU_VIEW_NOT_ACTIVE');
        const owned={cancelled:false,admitted:false},start=now();let admitted=false;job=owned;generation++;
        try {
            if(releasing)await releasing;
            else if(releaseUnverified)await releaseOwned();
            if(owned.cancelled||!isActive())return {status:'CANCELLED'};
            let state=await call('start',JSON.stringify(request));
            admitted=state?.status==='RUNNING';owned.admitted=admitted;
            while(true) {
                if(owned.cancelled||!isActive()){
                    await cancel();return {status:'CANCELLED'};
                }
                if(!state||typeof state!=='object')throw new Error('GPU_STATUS_INVALID');
                if(TERMINAL.has(state.status)){
                    if(state.status==='PASS'&&state.result?.persistentSession
                        &&(state.result?.residentAfterProgram||state.result?.residentAfterJob)) {
                        acceptResidency({status:'RESIDENT',resident:true,gpuStateBytes:state.result.gpuStateBytes,
                            leaseRemainingMs:state.leaseRemainingMs??60000,
                            ...(state.lifetimeRemainingMs===undefined?{}:{lifetimeRemainingMs:state.lifetimeRemainingMs})});
                        // The verified output belongs to the caller. Releasing
                        // only drops native residency; the next request must
                        // use that caller's retained state and normal upload.
                        if(resident.lifetimeRemainingMs!==undefined
                            &&resident.lifetimeRemainingMs<=ROTATE_BELOW_LIFETIME_MS) {
                            admitted=false;owned.admitted=false;
                            await releaseOwned();
                            if(owned.cancelled||!isActive())return {status:'CANCELLED'};
                        }
                    } else {
                        forget();
                        if(admitted&&state.status!=='PASS')releaseUnverified=true;
                        if(['GPU_RELEASE_UNVERIFIED','GPU_RELEASE_FAILED'].includes(state.error))releaseUnverified=true;
                    }
                    return {...state,clientJobMs:now()-start};
                }
                if(state.status!=='RUNNING')throw new Error('GPU_STATUS_INVALID');
                if(now()-start>timeoutMs){await cancel();throw new Error('GPU_CLIENT_TIMEOUT');}
                await sleep(pollMs);
                if(owned.cancelled||!isActive()){await cancel();return {status:'CANCELLED'};}
                state=await call('status','');
            }
        } catch(error) {
            if(admitted&&!owned.cancelled)await cancel();
            throw error;
        } finally {if(job===owned)job=null;}
    }
    return {run,cancel,release,inspectResidency,residency:()=>({...resident}),
        needsRelease:()=>resident.resident||releaseUnverified,
        status:()=>({running:!!job,cancelled:!!job?.cancelled})};
}
