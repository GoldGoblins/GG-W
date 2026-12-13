/* Fixed local transport for the existing learner. No model writer, scheduler,
 * network or external code path is accepted from a request. One serial host
 * owns the bounded native row pool and source-bound independent trials. */
import {createRequire} from 'node:module';
import {createNativeSession} from './bridge.js';
import {unpackModel} from '../../qml/components/engine/RelationCloudModelCodec.js';
import {encodeCausalWire,decodeCausalWire} from '../../qml/components/engine/RelationCloudNativeClient.js';
import {CAUSAL_QUALIFICATION_SCHEMA} from '../../qml/components/engine/RelationCloudTrainingPolicy.js';

const MAX_BYTES=16*1024*1024,MAX_SOURCES=9,MAX_SOURCE_BYTES=24*1024*1024,
    NATIVE_SCHEMA='gg.cloud-geometric.causal.native.v1',DELTA_SCHEMA='gg.cloud-geometric.causal.delta.v1',
    kinds=['causal-train','causal-grow-train'],sessions=new Map(),binary=process.argv[2];
const need=(ok,code)=>{if(!ok)throw Error(code);},plain=x=>x&&Object.getPrototypeOf(x)===Object.prototype,
    exact=(x,keys)=>plain(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k)),
    id=x=>typeof x==='string'&&/^[A-Za-z0-9:_-]{1,96}$/.test(x);
const ref=x=>exact(x,['schema','generation','sourceId','revision'])&&x.schema==='gg.cloud-geometric.compute.resident.v1'
    &&Number.isSafeInteger(x.generation)&&x.generation>0&&Number.isSafeInteger(x.sourceId)&&x.sourceId>0&&x.revision===0;
const sameRef=(a,b)=>ref(a)&&ref(b)&&a.generation===b.generation&&a.sourceId===b.sourceId&&a.revision===b.revision;
function arrayBytes(value,buffers=new Set()){
    if(ArrayBuffer.isView(value)){buffers.add(value.buffer);return;}
    if(value&&typeof value==='object')for(const v of Object.values(value))arrayBytes(v,buffers);
    return [...buffers].reduce((n,b)=>n+b.byteLength,0);
}
let retained=0;
function release(lane,dropPool=false){const old=sessions.get(lane);if(old){sessions.delete(lane);retained-=old.bytes;old.session.close();}
    if(dropPool&&sessions.size===0&&typeof native.close==='function')native.close();}
const native=createRequire(import.meta.url)(binary);
need(native?.abiVersion===2&&typeof native.batchV2==='function','CAUSAL_NATIVE_ABI_INVALID');
if(typeof native.scoreV2==='function')kinds.push('causal-score');

async function dispatch(p){
    need(plain(p)&&id(p.lane),'CAUSAL_NATIVE_REQUEST_INVALID');
    if(p.op==='capability'){
        need(exact(p,['op','lane']),'CAUSAL_NATIVE_REQUEST_INVALID');
        return {schema:NATIVE_SCHEMA,kinds,seedFormat:'typed-model.v1',
            ...(native.validationRowsAvailable===1?{qualification:CAUSAL_QUALIFICATION_SCHEMA,rejectedCandidate:true,deferredGuards:true}:{})};
    }
    if(p.op==='release'){
        need(exact(p,['op','lane']),'CAUSAL_NATIVE_REQUEST_INVALID');release(p.lane,true);return {released:true};
    }
    if(p.op==='seed'){
        const typed=Object.hasOwn(p,'model');
        need(exact(p,['op','lane','resident',typed?'model':'file'])&&ref(p.resident)
            &&(typed||typeof p.file==='string'&&p.file.length<MAX_BYTES),
            'CAUSAL_NATIVE_SEED_INVALID');
        // The negotiated in-memory model follows the browser worker's source
        // contract. Strict wire decoding bounds/owns buffers; createNativeSession
        // independently admits the WHOLE geometry before any execution. A
        // portable file remains supported for older adapters/test fixtures.
        const model=typed?decodeCausalWire(p.model):(await unpackModel(p.file)).model,
            bytes=arrayBytes(model),old=sessions.get(p.lane);
        need((old||sessions.size<MAX_SOURCES)&&retained-(old?.bytes??0)+bytes<=MAX_SOURCE_BYTES,'CAUSAL_NATIVE_SOURCE_CAPACITY');
        const session=createNativeSession(binary,model,{directMath:true}),entry={session,model,bytes,resident:{...p.resident}};
        release(p.lane);sessions.set(p.lane,entry);retained+=bytes;
        return {resident:{...entry.resident},sourceArrayBytes:bytes,residentArrayBytes:session.stats().retainedArrayBytes??bytes};
    }
    need(p.op==='run'&&exact(p,['op','lane','resident','kind','data','options',...(Object.hasOwn(p,'observe')?['observe']:[]),
        ...(Object.hasOwn(p,'omitRejectedCandidate')?['omitRejectedCandidate']:[])])
        &&(p.observe===undefined||typeof p.observe==='boolean')&&(p.omitRejectedCandidate===undefined||typeof p.omitRejectedCandidate==='boolean')&&kinds.includes(p.kind),
        'CAUSAL_NATIVE_REQUEST_INVALID');
    const entry=sessions.get(p.lane);
    need(entry&&sameRef(p.resident,entry.resident),'GEOMETRIC_COMPUTE_RESIDENT_STALE');
    const data=decodeCausalWire(p.data),result=await entry.session.run(p.kind,data,p.options,{observe:p.observe??true}),model=result.model;
    need(result.status==='PASS'||result.status==='BUDGET','CAUSAL_NATIVE_RESULT_INVALID');
    const candidateDiscarded=p.omitRejectedCandidate===true&&['causal-train','causal-grow-train'].includes(p.kind)&&result.status==='PASS'
        &&result.qualification&&!['QUALIFIED','DEFERRED'].includes(result.qualification.stoppedAt);
    let delta=null;
    if(result.status==='PASS'&&p.kind!=='causal-score'&&!candidateDiscarded){
        need(model?.tensor?.memory?.schema===entry.model.tensor.memory.schema,'CAUSAL_NATIVE_RESULT_INVALID');
        const original=new Map(entry.model.tensor.memory.pages.map(page=>[page.index,page.cells])),pages=[];
        for(const page of model.tensor.memory.pages){const old=original.get(page.index);
            if(!old||page.cells.some((v,i)=>v!==old[i]))pages.push({index:page.index,cells:encodeCausalWire(page.cells)});}
        delta={schema:DELTA_SCHEMA,language:structuredClone(model.language),pages};
    }
    const {model:discarded,workerResources:discardedResources,nativeResources:discardedNative,
        native:work,registerSample:sample,nativeKernelMs:discardedTiming,previews:discardedEvents,...metadata}=result;
    // Trials remain independent. The parent chooses/adopts/saves; next seed
    // explicitly binds any adopted source. No optimistic backend advancement.
    if(typeof entry.session.settle==='function')entry.session.settle(false);
    const stats=entry.session.stats(),previews=[];
    if(sample&&(model||p.kind==='causal-score')){
        need(sample.addressSpace==='tensor-packed-scratch'&&sample.verified===true,'CAUSAL_NATIVE_PREVIEW_INVALID');
        const phase=sample.phase.split('/').at(-1),scoring=p.kind==='causal-score'||sample.phase.startsWith('VALIDATION/')||sample.phase.startsWith('SCORE/'),
            registerSample={positions:sample.positions,addresses:sample.addresses,clouds:sample.clouds,
                totalPoints:sample.totalPoints,storedPoints:sample.storedPoints};
        // C observed these cells before releasing its transient arena. This
        // is the final real coordinate snapshot, not an animation driver.
        // The adapter restores its exact independently owned source scene;
        // immutable carrier arrays need not cross the pipe on every pass.
        previews.push({source:'geometric-registers',phase,time:entry.model.scene.time,
            verified:true,scoring,scoringLabel:p.kind==='causal-score'?'native knowledge':scoring?'native validation':null,hidden:entry.model.hidden,updates:0,
            aiSteps:(model??entry.model).language.steps,transitions:metadata.virtualTransitions,virtualTransitions:metadata.virtualTransitions,
            registerSample,registerBytes:0,registerCacheBytes:0,observedScalars:Math.floor(work.packedReads/2)});
    }
    return {resident:{...entry.resident},result:encodeCausalWire({...metadata,...(candidateDiscarded?{candidateDiscarded:true}:{})}),delta,
        ...(previews.length?{previews:previews.map(event=>encodeCausalWire(event))}:{}),
        resources:{sourceArrayBytes:entry.bytes,residentArrayBytes:stats.retainedArrayBytes??entry.bytes,
            registerBytes:0,registerCacheBytes:0}};
}

async function line(raw){
    try{
        const result=await dispatch(JSON.parse(raw)),answer=JSON.stringify({ok:true,result});
        need(Buffer.byteLength(answer)<=MAX_BYTES,'CAUSAL_NATIVE_RESPONSE_CAPACITY');process.stdout.write(answer+'\n');
    }catch(error){
        const code=typeof error?.message==='string'&&/^[A-Z][A-Z0-9_]{2,100}$/.test(error.message)?error.message:'CAUSAL_NATIVE_FAILED';
        process.stdout.write(JSON.stringify({ok:false,error:code})+'\n');
    }
}
try{
    let pending=Buffer.alloc(0);
    for await(const chunk of process.stdin){
        pending=Buffer.concat([pending,chunk]);need(pending.length<=MAX_BYTES,'CAUSAL_NATIVE_REQUEST_CAPACITY');
        let at;
        while((at=pending.indexOf(10))>=0){const raw=pending.subarray(0,at).toString('utf8');
            pending=at+1===pending.length?Buffer.alloc(0):pending.subarray(at+1);await line(raw);}
    }
}finally{for(const lane of [...sessions.keys()])release(lane,true);}
