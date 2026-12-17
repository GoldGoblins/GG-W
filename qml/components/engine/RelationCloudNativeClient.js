/* Optional native execution transport for the existing causal worker lane.
 * Source admission, result admission, selection and checkpoint authority stay
 * in the existing client/workbench. This adapter only changes the executor.
 */
import {batchParameterMask,config as causalConfig,layout as causalLayout} from './RelationCloudCausalLanguage.js';
import {SINGLE_CLOUD_MEMORY_SCHEMA} from './RelationCloudPagedGeometry.js';
import {CAUSAL_QUALIFICATION_SCHEMA} from './RelationCloudTrainingPolicy.js';

export const CAUSAL_NATIVE_SCHEMA='gg.cloud-geometric.causal.native.v1';
export const CAUSAL_NATIVE_DELTA_SCHEMA='gg.cloud-geometric.causal.delta.v1';
export const NATIVE_CAUSAL_LIMITS=Object.freeze({width:64,layers:5,ffn:256,factorRank:64,context:32,
    parameterCount:100000,prefixWords:1000000,scratchBytes:4*1024*1024});
const SCHEMA='gg.cloud-geometric.causal.compute.v1',CAPABILITY='gg.cloud-geometric.causal.worker.v1',
    RESIDENT_SCHEMA='gg.cloud-geometric.compute.resident.v1',KINDS=['causal-train','causal-grow-train','causal-score'],
    RESOURCE_SCOPE='Owned request source and returned candidate typed-array buffers; latest published register pages/cache. Excludes in-flight core model/operand/scene clones, JS/runtime/GPU.',
    RESIDENT_RESOURCE_SCOPE=RESOURCE_SCOPE+' Resident source-owner buffers are reported separately.',
    MAX_BYTES=32*1024*1024,MAX_SEED_PACKET_BYTES=16*1024*1024,MAX_NODES=131072,PAGE_BYTES=4096,WORDS_PER_PAGE=1024,
    TYPES=new Map([Int8Array,Uint8Array,Int16Array,Uint16Array,Int32Array,Uint32Array,Float32Array,Float64Array].map(Type=>[Type.name,Type])),
    LITTLE_ENDIAN=new Uint8Array(Uint16Array.of(1).buffer)[0]===1,WIRE_ENCODER=new TextEncoder();
let laneSequence=0;
const need=(ok,code='GEOMETRIC_CAUSAL_NATIVE_PROTOCOL_INVALID')=>{if(!ok)throw nativeError(code);},
    exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)
        &&Object.keys(value).length===keys.length&&Object.keys(value).every(key=>keys.includes(key)),
    integer=(value,min,max)=>Number.isSafeInteger(value)&&value>=min&&value<=max;
function nativeError(code){const error=new Error(code);error.code=code;return error;}
function base64(bytes){
    if(typeof Uint8Array.prototype.toBase64==='function')return Uint8Array.prototype.toBase64.call(bytes);
    if(typeof Buffer==='function')return Buffer.from(bytes.buffer,bytes.byteOffset,bytes.byteLength).toString('base64');
    let value='';for(let first=0;first<bytes.length;first+=32768)value+=String.fromCharCode(...bytes.subarray(first,first+32768));
    return btoa(value);
}
function unbase64(value,length){
    need(typeof value==='string'&&value.length===4*Math.ceil(length/3));
    const padding=value.endsWith('==')?2:value.endsWith('=')?1:0,end=value.length-padding;
    // Scan with constant stack even for a legitimate large typed payload.
    // Canonical re-encoding below also checks unused final padding bits.
    for(let i=0;i<end;i++){const c=value.charCodeAt(i);need(c>=65&&c<=90||c>=97&&c<=122||c>=48&&c<=57||c===43||c===47);}
    try{
        if(typeof Buffer==='function'){
            const decoded=Buffer.from(value,'base64');need(decoded.length===length&&decoded.toString('base64')===value);
            const bytes=new Uint8Array(length);bytes.set(decoded);return bytes;
        }
        const decoded=atob(value);need(decoded.length===length&&btoa(decoded)===value);
        const bytes=new Uint8Array(length);for(let i=0;i<length;i++)bytes[i]=decoded.charCodeAt(i);return bytes;
    }catch{throw nativeError('GEOMETRIC_CAUSAL_NATIVE_PROTOCOL_INVALID');}
}
function endian(bytes,size){
    if(LITTLE_ENDIAN||size===1)return bytes;
    const result=new Uint8Array(bytes.length);
    for(let first=0;first<bytes.length;first+=size)for(let i=0;i<size;i++)result[first+i]=bytes[first+size-1-i];
    return result;
}
function wire(value,decode,encodeTyped=(type,length,bytes)=>({$typed:type,length,data:base64(bytes)})){
    let nodes=0,bytes=0;const active=new Set(),charge=n=>{bytes+=n;need(bytes<=MAX_BYTES,'GEOMETRIC_CAUSAL_NATIVE_WIRE_BUDGET');};
    function visit(next,depth){
        need(++nodes<=MAX_NODES&&depth<=24,'GEOMETRIC_CAUSAL_NATIVE_WIRE_BUDGET');
        if(next===null||typeof next==='boolean')return next;
        if(typeof next==='number'){need(Number.isFinite(next));return next;}
        if(typeof next==='string'){charge(WIRE_ENCODER.encode(next).length);return next;}
        need(next&&typeof next==='object'&&!active.has(next));
        if(decode&&Object.hasOwn(next,'$typed')){
            const prototype=Object.getPrototypeOf(next),descriptors=Object.getOwnPropertyDescriptors(next);
            need((prototype===Object.prototype||prototype===null)&&exact(next,['$typed','length','data'])
                &&Object.values(descriptors).every(descriptor=>Object.hasOwn(descriptor,'value'))&&TYPES.has(next.$typed));const Type=TYPES.get(next.$typed);
            need(integer(next.length,0,Math.floor(MAX_BYTES/Type.BYTES_PER_ELEMENT)));const size=next.length*Type.BYTES_PER_ELEMENT;charge(size);
            const raw=endian(unbase64(next.data,size),Type.BYTES_PER_ELEMENT),result=new Type(raw.buffer);
            if(Type===Float32Array||Type===Float64Array)need(result.every(Number.isFinite));return result;
        }
        if(!decode&&ArrayBuffer.isView(next)){
            const Type=TYPES.get(next.constructor?.name);need(Type&&Object.getPrototypeOf(next)===Type.prototype&&next.buffer instanceof ArrayBuffer);
            if(Type===Float32Array||Type===Float64Array)need(next.every(Number.isFinite));charge(next.byteLength);
            return encodeTyped(Type.name,next.length,endian(new Uint8Array(next.buffer,next.byteOffset,next.byteLength),Type.BYTES_PER_ELEMENT));
        }
        const array=Array.isArray(next),prototype=Object.getPrototypeOf(next);need(array||prototype===Object.prototype||prototype===null);
        const keys=Object.keys(next);if(array)need(keys.length===next.length&&keys.every((key,index)=>key===String(index)));
        const result=array?[]:{};active.add(next);
        for(const key of keys){need(!['__proto__','prototype','constructor','$typed'].includes(key));
            const descriptor=Object.getOwnPropertyDescriptor(next,key);need(descriptor&&Object.hasOwn(descriptor,'value'));charge(32+key.length*2);
            result[key]=visit(descriptor.value,depth+1);
        }
        active.delete(next);return result;
    }
    return visit(value,0);
}
export const encodeCausalWire=value=>wire(value,false);
export const decodeCausalWire=value=>wire(value,true);
export async function encodeCausalWireAsync(value,{shouldCancel}={}){
    need(shouldCancel===undefined||typeof shouldCancel==='function');
    const check=()=>need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');
    if(typeof Uint8Array.prototype.toBase64==='function'||typeof Buffer==='function'
        ||typeof globalThis.FileReader!=='function'||typeof globalThis.Blob!=='function'){
        const result=encodeCausalWire(value);check();return result;
    }
    // Capture every scalar and byte before external callbacks or an await.
    // One native Blob encoding replaces per-page JS spreads. Three-byte
    // alignment gives each typed array an independent canonical base64 slice.
    const slots=[],parts=[];let total=0;
    const result=wire(value,false,(type,length,raw)=>{
        const entry={$typed:type,length,data:''},bytes=raw.slice(),padding=(3-bytes.length%3)%3;
        slots.push({entry,first:total/3*4,length:bytes.length,padding});parts.push(bytes);
        if(padding)parts.push(new Uint8Array(padding));total+=bytes.length+padding;return entry;
    });
    const blob=new Blob(parts,{type:'application/octet-stream'});parts.length=0;check();
    if(!total)return result;
    const encoded=await new Promise((resolve,reject)=>{
        const reader=new FileReader(),prefix='data:application/octet-stream;base64,';
        const clear=()=>{reader.onload=reader.onerror=reader.onabort=reader.onprogress=null;};
        const fail=error=>{clear();reject(error);};
        reader.onload=()=>{try{check();const text=reader.result;
            need(typeof text==='string'&&text.startsWith(prefix)&&text.length===prefix.length+total/3*4,
                'GEOMETRIC_CAUSAL_NATIVE_PROTOCOL_INVALID');clear();resolve(text.slice(prefix.length));
        }catch(error){fail(error);}};
        reader.onerror=()=>fail(nativeError('GEOMETRIC_CAUSAL_NATIVE_ENCODING_FAILED'));
        reader.onabort=()=>fail(nativeError('GEOMETRIC_CANCELLED'));
        reader.onprogress=()=>{try{check();}catch(error){clear();reader.abort();reject(error);}};
        try{reader.readAsDataURL(blob);}catch(error){fail(error);}
    });
    check();
    for(const {entry,first,length,padding}of slots){
        const size=4*Math.ceil(length/3),text=encoded.slice(first,first+size);
        entry.data=padding?text.slice(0,-padding)+'='.repeat(padding):text;
    }
    return result;
}
export const supportsNativeCausalKind=kind=>KINDS.includes(kind);
function wellFormedUtf16(text){
    if(typeof text!=='string')return false;
    for(let i=0;i<text.length;i++){
        const code=text.charCodeAt(i);
        if(code>=0xd800&&code<=0xdbff){const next=text.charCodeAt(++i);if(!(next>=0xdc00&&next<=0xdfff))return false;}
        else if(code>=0xdc00&&code<=0xdfff)return false;
    }
    return true;
}
// Match causal.c's current maximum live register span and persistent encoded
// domain means. Every geo span is observed before its slot is overwritten.
// As in causal.c, only the K selected gradients occupy domain and row
// registers. Weights, packed prefix and operand buffers still use the full N.
// These are capacity bounds, not decoded weights or source/result authority.
export function nativeBatchCapacity(inputConfig,examples,validationExamples=[],gradientStrategy='mean',mask=null){
    const config=causalConfig(inputConfig),N=causalLayout(config).parameterCount;
    let K=N;
    if(mask!==null){
        need(mask instanceof Uint8Array&&mask.length===N,'CAUSAL_BATCH_GRADIENT_MASK_INVALID');
        K=0;
        for(let i=0;i<N;i++){
            if(mask[i]>1)throw nativeError('CAUSAL_BATCH_GRADIENT_MASK_INVALID');
            K+=mask[i];
        }
    }
    const {width:D,ffn:F,heads:H,layers:L,context}=config,
        span=(T,A)=>{
            const Q=L>1?T:A;
            return 2*Math.max(T*D,258*A,Q*F,H*Q*T);
        };
    need(['mean','domain-minnorm'].includes(gradientStrategy),'CAUSAL_BATCH_GRADIENT_STRATEGY_INVALID');
    let groups=7,maxActivation=span(context,context);
    if(examples!==undefined){
        need(Array.isArray(examples)&&examples.length>=1&&examples.length<=32
            &&Array.isArray(validationExamples)&&validationExamples.length<=32,'NATIVE_CAUSAL_EXAMPLES_INVALID');
        const names=new Set(),encoder=new TextEncoder(),allowed=['language','arithmetic','logic','geometry','science','state','replay'];
        maxActivation=0;
        for(const row of [...examples,...validationExamples]){
            need(row&&typeof row==='object'&&allowed.includes(row.group)&&typeof row.input==='string'
                &&row.input.length<=8192&&typeof row.target==='string'&&row.target.length>=1&&row.target.length<=256,
                'NATIVE_CAUSAL_EXAMPLE_INVALID');
            const A=encoder.encode(row.target).length,T=encoder.encode(row.input).length+A;
            need(T<=context&&T>=1,'GEOMETRIC_KNOWLEDGE_CONTEXT_REQUIRED');names.add(row.group);
            maxActivation=Math.max(maxActivation,span(T,A));
        }
        groups=names.size;
    }
    const domainWords=2*K*(gradientStrategy==='domain-minnorm'?groups:1),arenaWords=NATIVE_CAUSAL_LIMITS.scratchBytes/4,
        // Match GG_GRADIENT_TILE. Only the transient gradient is tiled.
        spanK=domainWords+2*K>arenaWords?Math.min(K,8192):K,
        rowWords=Math.max(maxActivation,2*spanK),workspaceWords=Math.max(rowWords,2*groups*groups),
        requiredWords=domainWords+workspaceWords;
    return Object.freeze({supported:requiredWords<=arenaWords,requiredWords,arenaWords,domainWords,workspaceWords,rowWords,
        rowSlots:Math.max(0,Math.min(6,Math.floor((arenaWords-domainWords)/(Math.ceil(rowWords/1024)*1024))))});
}
// Executor eligibility is a routing hint, never source/result authority. Core
// still admits both requests and replies, and the native bridge independently
// checks its ABI limits. In particular growth must fit before a run is sent.
export function supportsNativeCausalRequest(kind,source,options={},data){
    if(!supportsNativeCausalKind(kind)||source?.tensor?.memory?.schema!==SINGLE_CLOUD_MEMORY_SCHEMA||!source.language)return false;
    try{
        if(Object.hasOwn(options,'trialSteps')&&(!['causal-train','causal-grow-train'].includes(kind)||!integer(options.trialSteps,1,4)))return false;
        // JS TextEncoder accepts lone surrogates as U+FFFD, but the Python
        // pipe's strict UTF8 JSON encoding cannot carry them. Keep that exact
        // text on the browser route before a native seed/run is dispatched.
        for(const rows of [data?.examples,data?.validationExamples??options.validationExamples,
            data?.qualification?.discoveryExamples,data?.qualification?.retentionExamples]){
            if(rows!==undefined&&(!Array.isArray(rows)||rows.some(row=>!wellFormedUtf16(row?.input)||!wellFormedUtf16(row?.target))))return false;
        }
        const config=Object.fromEntries(['width','layers','heads','ffn','context','factorRank']
            .filter(key=>Object.hasOwn(source.language,key)).map(key=>[key,source.language[key]]));
        if(kind==='causal-grow-train'){
            if(!['ffn','layer'].includes(options.growth?.kind)||!integer(options.growth.add,1,128))return false;
            config[options.growth.kind==='ffn'?'ffn':'layers']+=options.growth.add;
        }
        if(['width','layers','ffn','context'].some(key=>!integer(config[key],1,NATIVE_CAUSAL_LIMITS[key]))
            ||config.factorRank!==undefined&&!integer(config.factorRank,1,NATIVE_CAUSAL_LIMITS.factorRank))return false;
        const count=causalLayout(config).parameterCount,offset=source.language.offset,memory=source.tensor.memory;
        if(count>NATIVE_CAUSAL_LIMITS.parameterCount||!integer(offset,0,Number.MAX_SAFE_INTEGER)
            ||Math.ceil((offset+count)/2)>NATIVE_CAUSAL_LIMITS.prefixWords||!Array.isArray(memory.pages))return false;
        const validation=data?.validationExamples??options.validationExamples??[],strategy=options.gradientStrategy??'mean';
        // Avoid allocating a mask on the UI thread when even a full update fits.
        if(!nativeBatchCapacity(config,data?.examples,validation,strategy).supported){
            if(kind==='causal-score'||!options.gradientMask||options.gradientMask==='all')return false;
            const projection={gradientMask:options.gradientMask};
            if(kind==='causal-grow-train'&&options.gradientMask==='norm-growth')
                projection.growthBase={ffn:source.language.ffn,layers:source.language.layers};
            const mask=batchParameterMask(config,projection);
            if(!nativeBatchCapacity(config,data?.examples,validation,strategy,mask).supported)return false;
        }
        for(const rows of [data?.qualification?.discoveryExamples,data?.qualification?.retentionExamples])
            if(rows?.length&&!nativeBatchCapacity(config,rows,[],'mean').supported)return false;
        const fullPages=Math.floor(memory.byteLength/PAGE_BYTES),needed=NATIVE_CAUSAL_LIMITS.scratchBytes/PAGE_BYTES,
            weightStart=Math.floor(2*offset/PAGE_BYTES),weightEnd=Math.floor((2*(offset+count)-1)/PAGE_BYTES),
            reserved=memory.pages.map(page=>page.index);
        if(fullPages<needed||reserved.some(page=>!integer(page,0,fullPages-1)))return false;
        for(let page=weightStart;page<=weightEnd;page++)reserved.push(page);
        reserved.sort((a,b)=>a-b);let first=0;
        for(const page of reserved){if(page-first>=needed)return true;first=Math.max(first,page+1);}
        return fullPages-first>=needed;
    }catch{return false;}
}
function refValid(ref){return exact(ref,['schema','generation','sourceId','revision'])&&ref.schema===RESIDENT_SCHEMA
    &&integer(ref.generation,1,Number.MAX_SAFE_INTEGER)&&integer(ref.sourceId,1,Number.MAX_SAFE_INTEGER)&&integer(ref.revision,0,Number.MAX_SAFE_INTEGER);}
function sameRef(a,b){return refValid(a)&&refValid(b)&&a.generation===b.generation&&a.sourceId===b.sourceId&&a.revision===b.revision;}
function arrayBytes(value){const seen=new Set(),buffers=new Set(),visit=next=>{
    if(!next||typeof next!=='object'||seen.has(next))return;seen.add(next);
    if(ArrayBuffer.isView(next)){buffers.add(next.buffer);return;}
    for(const child of Object.values(next))visit(child);
};visit(value);return [...buffers].reduce((sum,buffer)=>sum+buffer.byteLength,0);}
function resourceNumbers(value){need(exact(value,['sourceArrayBytes','residentArrayBytes','registerBytes','registerCacheBytes']));
    for(const number of Object.values(value))need(integer(number,0,MAX_BYTES));return value;}

export function createNativeCausalWorker({nativeTransport,fallbackFactory,setTimer=(fn,ms)=>setTimeout(fn,ms),clearTimer=id=>clearTimeout(id)}={}){
    need(nativeTransport&&typeof nativeTransport.request==='function','GEOMETRIC_CAUSAL_NATIVE_UNAVAILABLE');
    need(nativeTransport.cancel===undefined||typeof nativeTransport.cancel==='function');
    const lane='causal:'+(globalThis.crypto?.randomUUID?.()??Date.now().toString(36)+':'+(++laneSequence).toString(36));
    let stopped=false,mode='native',fallback=null,fallbackPending=null,readyEmitted=false,capTimer=null,pending=null,
        seedModel=null,resident=null,sourceBytes=0,executionStarted=false,seedFormat=null,qualificationAvailable=false,rejectedCandidateAvailable=false,deferredGuardsAvailable=false;
    const worker={onmessage:null,onerror:null,onmessageerror:null,
        get executionStarted(){return executionStarted;},
        get executionBackend(){return mode==='fallback'?'worker':'native';},
        get retainedInputArrayBytes(){return arrayBytes({seedModel,pending,fallbackPending});},
        postMessage(packet){
            need(!stopped,'GEOMETRIC_CANCELLED');
            if(mode==='fallback'){executionStarted=true;fallback.postMessage(packet);return;}
            if(packet?.schema===SCHEMA&&packet.kind==='ack')return;
            need(!pending&&packet?.schema===SCHEMA&&KINDS.includes(packet.kind)&&refValid(packet.resident)
                &&typeof packet.residentSeed==='boolean'&&integer(packet.id,1,Number.MAX_SAFE_INTEGER));
            const captured=structuredClone(packet);executionStarted=false;pending=captured;
            execute(captured).catch(error=>fail(error,captured));
        },
        terminate(){if(stopped)return;stopped=true;if(capTimer!==null)clearTimer(capTimer);capTimer=null;
            pending=fallbackPending=null;seedModel=resident=null;sourceBytes=0;try{fallback?.terminate();}catch{}cancelNative();},
    };
    function emit(packet){if(!stopped)worker.onmessage?.({data:packet});}
    function cancelNative(){try{nativeTransport.cancel?.(lane);}catch{}
        try{Promise.resolve(nativeTransport.request('release',{lane})).catch(()=>{});}catch{}}
    async function request(op,data){
        const reply=await nativeTransport.request(op,{lane,...data});
        if(reply?.status==='PASS')return reply.result;
        const error=nativeError(typeof reply?.error==='string'&&/^[A-Z][A-Z0-9_]{0,95}$/.test(reply.error)
            ?reply.error:'GEOMETRIC_CAUSAL_NATIVE_UNAVAILABLE');error.unavailable=reply?.status==='UNAVAILABLE'
                ||op==='seed'&&['NATIVE_CAUSAL_SHAPE_UNSUPPORTED','NATIVE_CAUSAL_POSE_UNSAFE','NATIVE_CAUSAL_SCRATCH_CAPACITY',
                    'NATIVE_CAUSAL_PACKED_MEMORY_REQUIRED','NATIVE_CAUSAL_SOURCE_BUDGET','CAUSAL_NATIVE_SOURCE_CAPACITY',
                    'CAUSAL_NATIVE_REQUEST_CAPACITY'].includes(error.code);throw error;
    }
    function startFallback(packet=null){
        if(stopped||mode==='fallback')return;
        need(!executionStarted,'GEOMETRIC_CAUSAL_NATIVE_REPLAY_FORBIDDEN');
        need(typeof fallbackFactory==='function','GEOMETRIC_CAUSAL_NATIVE_UNAVAILABLE');
        if(capTimer!==null)clearTimer(capTimer);capTimer=null;mode='fallback';cancelNative();
        seedModel=resident=null;sourceBytes=0;pending=null;fallbackPending=packet;packet=null;fallback=fallbackFactory();
        need(fallback&&typeof fallback.postMessage==='function'&&typeof fallback.terminate==='function');
        fallback.onmessage=envelope=>{
            if(stopped)return;
            if(envelope.data?.kind==='ready'&&fallbackPending){const captured=fallbackPending;fallbackPending=null;executionStarted=true;fallback.postMessage(captured);return;}
            if(envelope.data?.kind==='ready')readyEmitted=true;
            worker.onmessage?.(envelope);
        };
        fallback.onerror=event=>{if(!stopped)worker.onerror?.(event);};fallback.onmessageerror=event=>{if(!stopped)worker.onmessageerror?.(event);};
    }
    function fail(error,packet=null){
        if(stopped||packet&&pending!==packet)return;
        if(!executionStarted&&error?.unavailable&&packet?.residentSeed!==false&&typeof fallbackFactory==='function'){try{startFallback(packet);return;}catch(caught){error=caught;}}
        pending=null;
        if(!readyEmitted){worker.onerror?.({error,preventDefault(){}});return;}
        const code=typeof error?.code==='string'&&/^[A-Z][A-Z0-9_]{0,95}$/.test(error.code)?error.code:'GEOMETRIC_CAUSAL_NATIVE_ERROR';
        emit({schema:SCHEMA,kind:'error',id:packet?.id,error:code,name:'Error'});
    }
    async function execute(packet){
        if(packet.residentSeed){
            need(packet.model&&packet.resident.sourceId===packet.id&&packet.resident.revision===0);
            let seedPayload;
            if(seedFormat==='typed-model.v1')seedPayload={model:await encodeCausalWireAsync(packet.model,{shouldCancel:()=>stopped||pending!==packet})};
            else{
                const {packModel}=await import('./RelationCloudModelCodec.js');
                const packed=await packModel(packet.model,{shouldCancel:()=>stopped||pending!==packet});
                seedPayload={file:packed.base64};
            }
            need(!stopped&&pending===packet,'GEOMETRIC_CANCELLED');
            const seed={resident:packet.resident,...seedPayload};
            // The browser worker can carry decoded arrays that expand beyond
            // the host's16MiB JSON line limit after base64. Count the actual
            // owned seed plus the largest legal ASCII request ID, before any
            // native source/execution is submitted. The fresh browser fallback
            // still receives this packet's complete captured source.
            if(WIRE_ENCODER.encode(JSON.stringify({id:'x'.repeat(96),op:'seed',data:{lane,...seed}})).length>MAX_SEED_PACKET_BYTES){
                const error=nativeError('CAUSAL_NATIVE_REQUEST_CAPACITY');error.unavailable=true;throw error;
            }
            const seeded=await request('seed',seed);
            need(!stopped&&pending===packet,'GEOMETRIC_CANCELLED');
            need(sameRef(seeded?.resident,packet.resident)&&integer(seeded.sourceArrayBytes,0,MAX_BYTES)
                &&integer(seeded.residentArrayBytes,0,MAX_BYTES)&&seeded.sourceArrayBytes===arrayBytes(packet.model));
            seedModel=packet.model;resident={...packet.resident};sourceBytes=seeded.sourceArrayBytes;
        }else need(packet.model===null&&seedModel&&sameRef(packet.resident,resident),'GEOMETRIC_COMPUTE_RESIDENT_STALE');
        if(!supportsNativeCausalRequest(packet.kind,seedModel,packet.options,packet.data)){
            const error=nativeError('NATIVE_CAUSAL_REQUEST_CAPACITY');error.unavailable=true;throw error;
        }
        need(!stopped&&pending===packet,'GEOMETRIC_CANCELLED');executionStarted=true;
        // Legacy binaries/browser fallback keep the independent Main panels.
        // A negotiated fused request must return its complete bound receipt.
        const fused=Object.hasOwn(packet.data,'qualification')&&qualificationAvailable&&(!packet.data.qualification.deferGuards||deferredGuardsAvailable),
            {qualification:discardedPlan,...ordinaryData}=packet.data,
            response=decodeCausalWire(await request('run',{resident:packet.resident,kind:packet.kind,
                data:encodeCausalWire(fused?packet.data:ordinaryData),options:packet.options,observe:packet.observe,
                ...(fused&&rejectedCandidateAvailable&&['causal-train','causal-grow-train'].includes(packet.kind)?{omitRejectedCandidate:true}:{})}));
        if(stopped||pending!==packet)return;
        need(response&&sameRef(response.resident,resident)&&response.result&&typeof response.result==='object'
            &&!Object.hasOwn(response.result,'model')&&['PASS','BUDGET'].includes(response.result.status));
        need(response.result.status!=='PASS'||fused===Object.hasOwn(response.result,'qualification'));
        const discarded=Object.hasOwn(response.result,'candidateDiscarded');
        need(!discarded||response.result.status==='PASS'&&response.result.candidateDiscarded===true&&fused&&rejectedCandidateAvailable
            &&['causal-train','causal-grow-train'].includes(packet.kind)&&!['QUALIFIED','DEFERRED'].includes(response.result.qualification?.stoppedAt));
        const resources=resourceNumbers(response.resources);need(resources.sourceArrayBytes===sourceBytes);
        let model=null;
        if(response.result.status==='PASS'&&packet.kind!=='causal-score'&&!discarded){
            const delta=response.delta;need(exact(delta,['schema','language','pages'])&&delta.schema===CAUSAL_NATIVE_DELTA_SCHEMA
                &&delta.language&&Array.isArray(delta.pages));
            const config=Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].filter(key=>Object.hasOwn(seedModel.language,key)).map(key=>[key,seedModel.language[key]]));
            if(packet.kind==='causal-grow-train')config[packet.options.growth.kind==='ffn'?'ffn':'layers']+=packet.options.growth.add;
            const first=Math.floor(2*seedModel.language.offset/PAGE_BYTES),last=Math.floor((2*(seedModel.language.offset+causalLayout(config).parameterCount)-1)/PAGE_BYTES);
            model=structuredClone(seedModel);model.language=structuredClone(delta.language);
            const pages=new Map(model.tensor.memory.pages.map(page=>[page.index,page]));let previous=-1;
            for(const page of delta.pages){need(exact(page,['index','cells'])&&integer(page.index,first,last)&&page.index>previous
                &&page.cells instanceof Uint32Array&&page.cells.byteOffset===0&&page.cells.length===WORDS_PER_PAGE&&page.cells.buffer.byteLength===PAGE_BYTES);
                previous=page.index;pages.set(page.index,{index:page.index,cells:page.cells});}
            model.tensor.memory.pages=[...pages.values()].sort((a,b)=>a.index-b.index);
        }else need(response.delta===undefined||response.delta===null);
        const workerResources={sourceArrayBytes:sourceBytes,residentArrayBytes:resources.residentArrayBytes,
            candidateArrayBytes:model?arrayBytes(model):0,registerBytes:0,registerCacheBytes:0,scope:RESIDENT_RESOURCE_SCOPE};
        need(response.previews===undefined||Array.isArray(response.previews)&&response.previews.length<=1);
        if(packet.observe&&response.previews?.length){const preview=response.previews[0];
            need(preview&&typeof preview==='object'&&!Array.isArray(preview));
            // The immutable native source never changes its scene. Transport
            // may omit those unchanged bytes; Main still receives and checks
            // a complete independent scene through its usual preview guard.
            const event=Object.hasOwn(preview,'scene')?preview:{...preview,scene:structuredClone(seedModel.scene)};
            emit({schema:SCHEMA,kind:'geometry',id:packet.id,seq:1,event,workerResources:{...workerResources,candidateArrayBytes:0,
                registerBytes:resources.registerBytes,registerCacheBytes:resources.registerCacheBytes}});
        }
        if(stopped||pending!==packet)return;pending=null;
        emit({schema:SCHEMA,kind:'result',id:packet.id,resident:{...resident},result:{...response.result,
            ...(packet.kind==='causal-score'?{}:{model}),workerResources}});
    }
    capTimer=setTimer(()=>{capTimer=null;if(stopped||readyEmitted)return;
        try{startFallback();}catch(error){error.unavailable=true;fail(error);}},10000);
    Promise.resolve().then(()=>request('capability',{})).then(capability=>{
        if(stopped||mode!=='native')return;
        need(capability?.schema===CAUSAL_NATIVE_SCHEMA&&Array.isArray(capability.kinds)&&KINDS.every(kind=>capability.kinds.includes(kind)));
        need(capability.seedFormat===undefined||capability.seedFormat==='typed-model.v1');seedFormat=capability.seedFormat??null;
        need(capability.qualification===undefined||capability.qualification===CAUSAL_QUALIFICATION_SCHEMA);
        qualificationAvailable=capability.qualification===CAUSAL_QUALIFICATION_SCHEMA;
        need(capability.rejectedCandidate===undefined||capability.rejectedCandidate===true&&qualificationAvailable);
        rejectedCandidateAvailable=capability.rejectedCandidate===true;
        need(capability.deferredGuards===undefined||capability.deferredGuards===true&&qualificationAvailable);
        deferredGuardsAvailable=capability.deferredGuards===true;
        if(capTimer!==null)clearTimer(capTimer);capTimer=null;readyEmitted=true;emit({schema:SCHEMA,kind:'ready',capability:CAPABILITY});
    }).catch(error=>{if(stopped||mode!=='native')return;error.unavailable=true;fail(error);});
    return worker;
}
