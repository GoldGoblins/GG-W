/* Coordinate-authoritative bounded learning machine.
 * Mutable computer state lives only in coordinate arrays: primary XYZ volume
 * cells in v2/v3, phase cells in legacy v1, and owned paged XYZ RAM in v4.
 * The seven scene arrays retain the shared carrier/reference installation; no
 * learned parameter, PRNG or register array has persistent canonical authority
 * outside coordinates. Bounded operand buffers belong only to an operation.
 * Each INPUT/HIDDEN/OUTPUT/SGD phase observes world Float32 coordinates, applies
 * one fixed kernel, projects local positions and reads them back before the
 * next phase. A private scoring panel of at most64 rows or one bounded
 * decision scope observes immutable parameters once; dynamic state still
 * uses fresh coordinate transitions.
 * This is a finite precision software machine, not free compute.
 * Input features: quantized sin/cos(2*pi*17*tokenID/64), two per context slot.
 * An admitted sharedFeatures descriptor adds the learned B projection of the
 * same causal byte embedding E; both remain in the existing coordinate bank.
 */
import * as S from './RelationCloudLanguageScene.js';
import {observeGeometry,readTernaryRelation,readTernaryRelations} from './RelationCloudGeometry.js';
import * as G from './RelationCloudRotorGeometry.js';
import * as V from './RelationCloudVolumeGeometry.js';
import {createValidationLane} from './RelationCloudValidationClient.js';
import * as Paged from './RelationCloudPagedGeometry.js';
import * as Tensor from './RelationCloudTensorGeometry.js';
import * as FactorizedTensor from './RelationCloudFactorizedGeometry.js';
import * as CausalLanguage from './RelationCloudCausalLanguage.js';
import {createRegisterBridge} from './RelationCloudGeometricRegisters.js';
import {step as riscVStep} from './RelationCloudRiscV.js';

export const LEGACY_MODEL_SCHEMA='gg.cloud-geometric-computer.model.v1';
export const MODEL_SCHEMA='gg.cloud-geometric-computer.model.v2';
export const MACHINE_MODEL_SCHEMA='gg.cloud-geometric-computer.model.v3';
export const PROCESSOR_SCHEMA='gg.cloud-geometric-cpu.rv32i.v1';
export const GUEST_MODEL_SCHEMA='gg.cloud-geometric-computer.model.v4';
export const GUEST_PROCESSOR_SCHEMA='gg.cloud-geometric-cpu.rv32im-paged.v1';
// The guest owns the directory and file bytes inside its final two MiB of RAM.
// A closed learner retains only these coordinate pages between guest runs.
export const FILE_MEMORY_START=0xe00000,FILE_MEMORY_BYTES=0x200000,FILE_MEMORY_SCHEMA=Paged.MEMORY_SCHEMA;
// Keep the default layout byte-for-byte compatible with earlier checkpoints.
// Longer windows use the same coordinate word stream, not another network.
export const BITS=16,SCALE=1024,CONTEXT=4,FEATURES=8,MAX_CONTEXT=16,MAX_HIDDEN=128;
const MODULUS=65536,MAX_COUNTER=2**48-1;
const FIELDS=['schema','vocab','context','hidden','bits','scale','scene'];
const tensorAPI=matrix=>matrix?.schema===FactorizedTensor.MATRIX_SCHEMA?FactorizedTensor:Tensor;
export function validateTensorMatrix(matrix,options){return tensorAPI(matrix).validateMatrix(matrix,options);}
export const TENSOR_BINDING_SCHEMA='gg.cloud-geometric-tensor.mlp-binding.v1';
const WEIGHT_SEGMENTS=['inputW','hiddenBias','outputW','outputBias'];
const factorLearning=m=>m.tensorBinding===TENSOR_BINDING_SCHEMA;
export const CAUSAL_LANGUAGE_SCHEMA='gg.cloud-geometric-language.decoder.v1';
export const SHARED_FEATURES_SCHEMA='gg.cloud-geometric.shared-byte-features.v1';
export const MAX_CAUSAL_GRADIENT_BYTES=16*1024*1024;
const languageConfig=m=>Object.fromEntries(['width','layers','heads','ffn','context',
    ...(Object.hasOwn(m.language,'factorRank')?['factorRank']:[])].map(key=>[key,m.language[key]]));
const cloneLanguage=value=>({...value,...(Object.hasOwn(value,'knowledgeAnchors')?{knowledgeAnchors:{...value.knowledgeAnchors}}:{})});
const cloneShared=m=>m.sharedFeatures?{sharedFeatures:{...m.sharedFeatures}}:{};
function sharedFeaturesShape(m){
    if(!Object.hasOwn(m,'sharedFeatures'))return;
    const s=m.sharedFeatures,t=m.tensor;
    need(s&&typeof s==='object'&&!Array.isArray(s)&&Object.keys(s).sort().join('|')==='offset|schema|width'
        &&s.schema===SHARED_FEATURES_SCHEMA&&m.language&&t?.schema===FactorizedTensor.MATRIX_SCHEMA
        &&Number.isInteger(s.width)&&s.width===m.language.width&&s.width>=8&&s.width<=1024
        &&Number.isSafeInteger(s.offset)&&s.offset===(t.rows+32)*t.rank
        &&32+Math.ceil(2*s.width/t.rank)<=t.columns-2,'GEOMETRIC_SHARED_FEATURES_INVALID');
}
function languageShape(m){
    if(!Object.hasOwn(m,'language'))return;
    const l=m.language;
    need(l&&typeof l==='object'&&!Array.isArray(l)&&Object.keys(l).sort().join('|')===
        ['schema','width','layers','heads','ffn','context','offset','seed','steps',
            ...(Object.hasOwn(l,'factorRank')?['factorRank']:[]),...(Object.hasOwn(l,'knowledgeAnchors')?['knowledgeAnchors']:[])].sort().join('|')
        &&l.schema===CAUSAL_LANGUAGE_SCHEMA&&volume(m)&&m.scene.geometry.clouds===9&&m.tensor,'GEOMETRIC_LANGUAGE_INVALID');
    const count=CausalLanguage.layout(languageConfig(m)).parameterCount;
    const bankCount=m.tensor.schema===FactorizedTensor.MATRIX_SCHEMA?(m.tensor.rows+m.tensor.columns)*m.tensor.rank:m.tensor.rows*m.tensor.columns;
    need(Number.isSafeInteger(l.offset)&&l.offset>=0&&l.offset+count<=bankCount
        &&Number.isSafeInteger(l.steps)&&l.steps>=0&&l.steps<=MAX_COUNTER
        &&Number.isInteger(l.seed)&&l.seed>=0&&l.seed<=0xffffffff,'GEOMETRIC_LANGUAGE_INVALID');
    if(Object.hasOwn(l,'knowledgeAnchors')){
        const anchors=l.knowledgeAnchors;
        need(anchors&&typeof anchors==='object'&&!Array.isArray(anchors)&&Object.keys(anchors).sort().join('|')===
            ['language','arithmetic','logic','geometry','science','state'].sort().join('|')
            &&Object.values(anchors).every(value=>Number.isFinite(value)&&value>=0&&value<=1e9),'GEOMETRIC_KNOWLEDGE_ANCHORS_INVALID');
    }
    // Leave every current and future MLP coefficient untouched. For a
    // factorized bank the left tail has no overlap with either bias row.
    if(m.tensor.schema===FactorizedTensor.MATRIX_SCHEMA)need(l.offset>=64*m.tensor.rank
        &&l.offset+count<=m.tensor.rows*m.tensor.rank,'GEOMETRIC_LANGUAGE_OVERLAP');
}
const clock=()=>globalThis.performance?.now?.()??Date.now();
// Message tasks avoid paying an OS timer tick for every tiny phase. A real
// timer remains compulsory after one60Hz interval of message-driven work. The separate
// four-millisecond phase slice gives other event sources regular opportunities;
// neither policy is a hard latency bound on an individual phase or browser.
const turn=(()=>{
    let channel=null,lastTimer=clock();const pending=[];
    const backgroundTurn=()=>new Promise((resolve,reject)=>{
        const abort=new AbortController();let settled=false,timer=null;
        const finish=()=>{if(settled)return;settled=true;if(timer!==null)clearTimeout(timer);
            abort.abort();lastTimer=clock();resolve();};
        const fail=error=>{if(settled)return;settled=true;if(timer!==null)clearTimeout(timer);abort.abort();reject(error);};
        timer=setTimeout(finish,64);
        try{Promise.resolve(globalThis.scheduler.postTask(finish,{priority:'background',signal:abort.signal})).catch(fail);}
        catch(error){fail(error);}
    });
    const fairTurn=()=>new Promise(resolve=>{
        // The visible renderer gets the next presentation opportunity before
        // more numerical work. A bounded fallback keeps cancellation alive
        // when an embedded WebEngine stops issuing animation callbacks.
        if(globalThis.document?.hidden===false&&typeof globalThis.requestAnimationFrame==='function'
            &&typeof globalThis.cancelAnimationFrame==='function'){
            let settled=false,frame=null,timer=null;
            const finish=()=>{if(settled)return;settled=true;if(timer!==null)clearTimeout(timer);
                if(frame!==null)cancelAnimationFrame(frame);lastTimer=clock();resolve();};
            timer=setTimeout(finish,64);frame=requestAnimationFrame(finish);return;
        }
        setTimeout(()=>{lastTimer=clock();resolve();},0);
    });
    return ()=>{
        // A visible learner uses low-priority tasks instead of boosted native
        // continuations, leaving rendering and input ahead of more phase work.
        if(globalThis.document?.hidden===false&&typeof globalThis.scheduler?.postTask==='function'
            &&typeof globalThis.AbortController==='function')return backgroundTurn();
        // Prioritized native continuations may outrun input/Qt injection just
        // like channel tasks. Both paths retain the explicit fairness timer.
        if(clock()-lastTimer>=1000/60)return fairTurn();
        if(typeof globalThis.scheduler?.yield==='function')return globalThis.scheduler.yield();
        if(typeof MessageChannel!=='function')return fairTurn();
        return new Promise(resolve=>{
            if(!channel){channel=new MessageChannel();channel.port1.onmessage=()=>{
                const ready=pending.shift();if(!pending.length)channel.port1.unref?.();ready?.();
            };channel.port1.unref?.();channel.port2.unref?.();}
            pending.push(resolve);channel.port1.ref?.();channel.port2.postMessage(null);
        });
    };
})();
const boundedComputeWorker=o=>typeof globalThis.DedicatedWorkerGlobalScope==='function'
    &&globalThis instanceof globalThis.DedicatedWorkerGlobalScope&&typeof globalThis.document==='undefined'
    &&globalThis.name==='gg-geometric-compute'&&typeof globalThis.postMessage==='function'
    &&o.execution==='prepared'&&Number.isInteger(o.steps)&&o.steps>=0&&o.steps<=64
    &&Number.isFinite(o.budgetMs)&&o.budgetMs>0&&o.budgetMs<=15000;
const ownedScoreOptions=new WeakSet(),ownedControlOptions=new WeakSet();
const scoreWorkerRealm=()=>typeof globalThis.DedicatedWorkerGlobalScope==='function'
    &&globalThis instanceof globalThis.DedicatedWorkerGlobalScope&&typeof globalThis.document==='undefined'
    &&globalThis.name==='gg-geometric-score'&&typeof globalThis.postMessage==='function';
const boundedScoreWorker=o=>scoreWorkerRealm()&&o.execution==='prepared'&&Number.isFinite(o.budgetMs)&&o.budgetMs>0&&o.budgetMs<=15000;
// Dedicated numerical workers have no UI, but ACKs/cancellation remain input.
// Microtasks alone starve that input until the whole pass is complete. Keep
// cheap phase continuations while admitting a real task turn every8ms; turn()
// already supplies a compulsory timer turn after one60Hz interval.
let lastComputeTurn=clock();
const yieldTurn=o=>{
    if(o.execution==='reference')return new Promise(resolve=>setTimeout(resolve,0));
    if(!boundedComputeWorker(o)&&!((ownedScoreOptions.has(o)||ownedControlOptions.has(o))&&boundedScoreWorker(o)))return turn();
    if(clock()-lastComputeTurn<8)return Promise.resolve();
    return turn().then(()=>{lastComputeTurn=clock();});
};
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const integer=(n,lo,hi,code)=>{need(Number.isInteger(n)&&n>=lo&&n<=hi,code);return n;};
const quantize=x=>Math.max(-32768,Math.min(32767,Math.round(x*SCALE)));
const signed=w=>(w>=32768?w-MODULUS:w)/SCALE;
// Quantization already bounds the signed16-bit integer. The mask preserves
// exactly its unsigned encoding without two divisions per learned weight.
const word=x=>quantize(x)&65535;
function vocabCheck(vocab){
    need(Array.isArray(vocab)&&vocab.length>=2&&vocab.length<=64,'GEOMETRIC_VOCAB_INVALID');
    const seen=new Set();for(const c of vocab){need(typeof c==='string'&&Array.from(c).length===1
        &&c!=='\0'&&!(c.codePointAt(0)>=0xd800&&c.codePointAt(0)<=0xdfff)&&!seen.has(c),'GEOMETRIC_VOCAB_INVALID');seen.add(c);}
}
function processorWords(machine,strict=false){
    need(machine&&typeof machine==='object'&&!Array.isArray(machine),'GEOMETRIC_PROCESSOR_LAYOUT_INVALID');
    if(machine.schema===GUEST_PROCESSOR_SCHEMA){
        need(Object.keys(machine).sort().join('|')==='assetBytes|assetHash|clockHz|ramBytes|schema','GEOMETRIC_PROCESSOR_LAYOUT_INVALID');
        integer(machine.ramBytes,4096,16*1024*1024,'GEOMETRIC_PROCESSOR_RAM_INVALID');need(machine.ramBytes%4096===0,'GEOMETRIC_PROCESSOR_RAM_INVALID');
        integer(machine.clockHz,1000,1e9,'GEOMETRIC_GUEST_CLOCK_INVALID');integer(machine.assetBytes,0,32*1024*1024,'GEOMETRIC_GUEST_ASSET_INVALID');
        need(typeof machine.assetHash==='string'&&(machine.assetBytes?/^[0-9a-f]{64}$/.test(machine.assetHash):machine.assetHash===''),'GEOMETRIC_GUEST_ASSET_INVALID');
        return 200;
    }
    const fields=Object.keys(machine).sort().join('|');need(fields==='ramBytes|schema'||(!strict&&fields==='ramBytes'),'GEOMETRIC_PROCESSOR_LAYOUT_INVALID');
    need((!strict&&machine.schema===undefined)||machine.schema===PROCESSOR_SCHEMA,'GEOMETRIC_PROCESSOR_LAYOUT_INVALID');
    integer(machine.ramBytes,256,8192,'GEOMETRIC_PROCESSOR_RAM_INVALID');need(machine.ramBytes%4===0,'GEOMETRIC_PROCESSOR_RAM_INVALID');return 72+machine.ramBytes/2;
}
export function requiredCells(hidden,vocabulary,machine=null,context=CONTEXT){
    integer(hidden,4,MAX_HIDDEN,'GEOMETRIC_HIDDEN_INVALID');integer(vocabulary,2,64,'GEOMETRIC_VOCAB_INVALID');
    integer(context,CONTEXT,MAX_CONTEXT,'GEOMETRIC_CONTEXT_INVALID');
    return hidden*(vocabulary+2*context+2)+3*vocabulary+context+13+(machine?processorWords(machine):0);
}
export const requiredWords=requiredCells;
export function requiredPoints(hidden,vocabulary,machine=null,context=CONTEXT){return V.pointsForWords(requiredWords(hidden,vocabulary,machine,context));}
const guest=m=>m.schema===GUEST_MODEL_SCHEMA;
const processor=m=>m.schema===MACHINE_MODEL_SCHEMA||guest(m);
const volume=m=>m.schema===MODEL_SCHEMA||processor(m);
function layout(m){
    let end=0;const segments={};const add=(name,length)=>{segments[name]={offset:end,length};end+=length;};
    const h=m.hidden,v=m.vocab.length;
    add('inputW',h*m.context*2);add('hiddenBias',h);add('outputW',v*h);add('outputBias',v);
    add('input',m.context);add('hidden',h);add('logits',v);add('probabilities',v);
    for(const name of ['answer','target','stage'])add(name,1);
    add('seed',2);add('rng',2);add('steps',3);add('transitions',3);
    const neuralCells=end;
    if(processor(m)){add('cpuRegisters',64);add('cpuPC',2);add('cpuTrapCode',1);add('cpuTrapValue',2);add('cpuRetired',3);
        if(guest(m))add('cpuDevices',128);else add('cpuRAM',m.machine.ramBytes/2);}
    return {segments,requiredCells:end,neuralCells};
}
function bindingShape(m){
    if(!Object.hasOwn(m,'tensorBinding'))return;
    need(factorLearning(m)&&volume(m)&&m.scene.geometry.clouds===9&&m.tensor?.schema===FactorizedTensor.MATRIX_SCHEMA
        &&m.tensor.rank>=128&&m.tensor.rows>=64&&m.tensor.columns>=34,'GEOMETRIC_TENSOR_BINDING_INVALID');
}
function bindingAddress(m,name,index){
    const t=m.tensor,r=t.rank,right=t.rows*r;
    if(name==='outputW')return 2*(Math.floor(index/m.hidden)*r+index%m.hidden);
    if(name==='inputW')return 2*(right+(index%(2*m.context))*r+Math.floor(index/(2*m.context)));
    return 2*(right+(t.columns-(name==='hiddenBias'?2:1))*r+index);
}
function bindingPlan(m,names=WEIGHT_SEGMENTS){
    const parts=['outputW','inputW','hiddenBias','outputBias'].filter(name=>names.includes(name)),l=preparedRuns.get(m)?.layout??layout(m),length=parts.reduce((sum,name)=>sum+l.segments[name].length,0),
        addresses=new Uint32Array(length),slots=new Uint16Array(length);let at=0;
    // Visit physical pages in order. The input matrix is transposed in the
    // binding, so scatter its observations back to their logical slots.
    for(const name of parts){const part=l.segments[name];for(let i=0;i<part.length;i++){
        const logical=name==='inputW'?(i%m.hidden)*(2*m.context)+Math.floor(i/m.hidden):i;
        addresses[at]=bindingAddress(m,name,logical);slots[at++]=part.offset+logical;
    }}
    return {addresses,slots};
}
function bindingReservedAddresses(m){
    const t=m.tensor,r=t.rank,right=t.rows*r,addresses=new Uint32Array(97*128+64);
    let at=0;
    for(let row=0;row<64;row++)for(let k=0;k<128;k++)addresses[at++]=2*(row*r+k);
    for(let row=0;row<32;row++)for(let k=0;k<128;k++)addresses[at++]=2*(right+row*r+k);
    for(let k=0;k<128;k++)addresses[at++]=2*(right+(t.columns-2)*r+k);
    for(let k=0;k<64;k++)addresses[at++]=2*(right+(t.columns-1)*r+k);
    return addresses;
}
function boundWords(m,source,names=WEIGHT_SEGMENTS,pose=source.snapshot?.pose){
    if(!factorLearning(m))return source;
    const plan=bindingPlan(m,names);if(!plan.addresses.length)return source;
    for(const slot of plan.slots)need(source.words[slot]===0,'GEOMETRIC_TENSOR_PRIMARY_DUPLICATE');
    const handle=Paged.prepareMemory(m.tensor.memory,pose,{admitted:true});let values;
    try{values=Paged.read16Batch(handle,plan.addresses);}finally{Paged.releaseMemory(handle);}
    // Keep the physical observer and its prepared write witness untouched.
    const words=source.words.slice();for(let i=0;i<values.length;i++)words[plan.slots[i]]=values[i];
    source.words=words;return source;
}
function zeroPhysicalWeights(m,words){
    if(!factorLearning(m))return words;
    const physical=words.slice();physical.fill(0,0,layout(m).segments.outputBias.offset+m.vocab.length);return physical;
}
function stageBoundWeights(m,words,names,pose){
    if(!names.length||!factorLearning(m))return m.tensor;
    const plan=bindingPlan(m,names);if(!plan.addresses.length)return m.tensor;
    const handle=Paged.prepareMemory(m.tensor.memory,pose,{admitted:true});let prior;
    try{prior=Paged.read16Batch(handle,plan.addresses);}finally{Paged.releaseMemory(handle);}
    const addresses=[],values=[];
    for(let i=0;i<plan.slots.length;i++)if(prior[i]!==words[plan.slots[i]]){
        addresses.push(plan.addresses[i]);values.push(words[plan.slots[i]]);
    }
    if(!addresses.length)return m.tensor;
    // This model is an exclusively owned working copy. A new page table plus
    // Paged's touched-page transaction preserves the previous tensor for exact
    // rollback without copying unrelated general matrix pages each SGD step.
    const tensor={...m.tensor,memory:{...m.tensor.memory,pages:m.tensor.memory.pages.slice()}},
        staged=Paged.prepareMemory(tensor.memory,pose,{admitted:true});
    try{Paged.write16Batch(staged,Uint32Array.from(addresses),Uint16Array.from(values));}finally{Paged.releaseMemory(staged);}
    return tensor;
}
function sharedBank(m,pose){
    sharedFeaturesShape(m);const width=m.sharedFeatures.width,embedding=Uint32Array.from({length:258*width},(_,i)=>2*(m.language.offset+i)),
        adapter=Uint32Array.from({length:2*width},(_,i)=>2*(m.sharedFeatures.offset+i)),h=Paged.prepareMemory(m.tensor.memory,pose,{admitted:true});
    try{return {embedding:Int16Array.from(Paged.read16Batch(h,embedding)),adapter:Int16Array.from(Paged.read16Batch(h,adapter))};}
    finally{Paged.releaseMemory(h);}
}
function sharedNetworkReport(m,pose){
    if(!m.sharedFeatures)return null;
    const width=m.sharedFeatures.width,h=Paged.prepareMemory(m.tensor.memory,pose,{admitted:true});
    try{
        const values=Paged.read16Batch(h,Uint32Array.from({length:2*width},(_,i)=>2*(m.sharedFeatures.offset+i))),
            nonzeroAdapterCoefficients=values.reduce((count,value)=>count+Number(value!==0),0);
        return {schema:SHARED_FEATURES_SCHEMA,adapterParameters:2*width,sharedEmbeddingParameters:258*width,
            nonzeroAdapterCoefficients,connected:nonzeroAdapterCoefficients>0};
    }finally{Paged.releaseMemory(h);}
}
function sharedInput(m,ids,legacy,source){
    if(!m.sharedFeatures)return {features:legacy};
    const pose=source.prepared?.bindingPose??source.snapshot?.pose??observeGeometry(m.scene.geometry,m.scene.time).pose,
        bank=sharedBank(m,pose),encoder=new TextEncoder(),
        tokenBytes=Array.from(ids,id=>encoder.encode(m.vocab[id]));
    return {...CausalLanguage.sharedByteInputFeatures(m.sharedFeatures.width,bank.embedding,bank.adapter,tokenBytes,legacy),bank};
}
function sharedGradientWrites(m,input,dFeatures,rate){
    if(!m.sharedFeatures)return null;
    const gradient=CausalLanguage.sharedByteInputGradients(input.cache,dFeatures),addresses=[],values=[],previous=[];
    for(const [old,delta,offset]of [[input.bank.adapter,gradient.adapter,m.sharedFeatures.offset],[input.bank.embedding,gradient.embedding,m.language.offset]]){
        need(delta instanceof Float64Array&&delta.length===old.length,'GEOMETRIC_SHARED_GRADIENT_INVALID');
        for(let i=0;i<old.length;i++){
            need(Number.isFinite(delta[i]),'GEOMETRIC_SHARED_GRADIENT_INVALID');
            const value=old[i]/SCALE-rate*delta[i];need(Number.isFinite(value),'GEOMETRIC_SHARED_GRADIENT_INVALID');
            const next=Math.max(-32768,Math.min(32767,Math.round(value*SCALE)));
            if(next!==old[i]){addresses.push(2*(offset+i));values.push(next&65535);previous.push(old[i]&65535);}
        }
    }
    return {addresses:Uint32Array.from(addresses),values:Uint16Array.from(values),previous:Uint16Array.from(previous)};
}
function stageSharedWrites(m,tensor,writes,pose){
    if(!writes?.addresses.length)return tensor;
    need(m.sharedFeatures&&writes.addresses.length===writes.values.length&&writes.values.length===writes.previous.length,'GEOMETRIC_SHARED_GRADIENT_INVALID');
    const staged={...tensor,memory:{...tensor.memory,pages:tensor.memory.pages.slice()}},h=Paged.prepareMemory(staged.memory,pose,{admitted:true});
    try{
        const prior=Paged.read16Batch(h,writes.addresses);
        for(let i=0;i<prior.length;i++)need(prior[i]===writes.previous[i],'GEOMETRIC_SHARED_FEATURES_STALE');
        Paged.write16Batch(h,writes.addresses,writes.values);
        const fresh=Paged.read16Batch(h,writes.addresses);
        for(let i=0;i<fresh.length;i++)need(fresh[i]===writes.values[i],'GEOMETRIC_WRITE_MISMATCH');
    }finally{Paged.releaseMemory(h);}
    return staged;
}
function checkInactiveBinding(m,pose){
    if(!factorLearning(m))return;
    const active=bindingPlan(m).addresses,all=bindingReservedAddresses(m),handle=Paged.prepareMemory(m.tensor.memory,pose,{admitted:true});
    try{
        const values=Paged.read16Batch(handle,all);let next=0;
        for(let i=0;i<all.length;i++){
            if(all[i]===active[next])next++;
            else need(values[i]===0,'GEOMETRIC_TENSOR_RESERVED_NONZERO');
        }
        need(next===active.length,'GEOMETRIC_TENSOR_BINDING_INVALID');
    }
    finally{Paged.releaseMemory(handle);}
}
function cellId(m,slot){const g=m.scene.geometry;return (slot%g.clouds)*g.pointsPerCloud+Math.floor(slot/g.clouds);}
export function wordSpan(m,index){
    integer(index,0,layout(m).requiredCells-1,'GEOMETRIC_MEMORY_INDEX_INVALID');
    return memorySpan(m,index);
}
function memorySpan(m,index){
    if(factorLearning(m))for(const name of WEIGHT_SEGMENTS){const part=layout(m).segments[name];
        if(index>=part.offset&&index<part.offset+part.length){const address=bindingAddress(m,name,index-part.offset),point=Math.floor(address/4);
            return {memory:'tensor',cloud:m.tensor.memory.fixedCloud,byteAddress:address,pageIndex:Math.floor(address/Paged.PAGE_BYTES),
                startPoint:point,startAxis:0,startBit:(address%4)*8,bitLength:16,endPoint:point};}}
    if(!volume(m)){const point=cellId(m,index);return {startPoint:point,startAxis:0,startBit:0,bitLength:16,endPoint:point};}
    const bit=index*16,point=Math.floor(bit/36),last=Math.floor((bit+15)/36);
    return {startPoint:cellId(m,point),startAxis:Math.floor((bit%36)/12),startBit:bit%12,bitLength:16,endPoint:cellId(m,last)};
}
const phaseOffset=slot=>(Math.imul(slot,40503)+7919)&65535;
function segment(m,words,name,knownLayout=null){const l=(knownLayout??preparedRuns.get(m)?.layout??layout(m)).segments[name];return words.subarray(l.offset,l.offset+l.length);}
function counter(m,words,name,knownLayout=null){let n=0,factor=1;for(const value of segment(m,words,name,knownLayout)){n+=value*factor;factor*=MODULUS;}return n;}
function putCounter(m,words,name,value){
    const target=segment(m,words,name);integer(value,0,target.length===2?0xffffffff:MAX_COUNTER,'GEOMETRIC_COUNTER_OVERFLOW');
    for(let i=0;i<target.length;i++){target[i]=value%MODULUS;value=Math.floor(value/MODULUS);}
}
function read(m,wantLayout=false,fullAdmission=false,details=true,freshSnapshot=null){
    return boundWords(m,readRaw(m,wantLayout,fullAdmission,details,freshSnapshot));
}
function readRaw(m,wantLayout=false,fullAdmission=false,details=true,freshSnapshot=null){
    const snapshot=freshSnapshot??observeGeometry(m.scene.geometry,m.scene.time),size=layout(m).requiredCells;
    const state={geometry:m.scene.geometry,positions:m.scene.geometry.localPositions,time:m.scene.time};
    if(volume(m)){
        const observed=V.read(snapshot,{wordCount:size,activeOnly:!fullAdmission,details});
        // Private widening needs fresh address fields, not diagnostic XYZ/grid
        // copies. These axes belong to this read; projection copies them before
        // changing words, and no caller or later operation retains this layout.
        if(wantLayout&&!details)observed.layout={schema:V.LAYOUT_SCHEMA,clouds:snapshot.clouds,pointsPerCloud:snapshot.pointsPerCloud,
            count:observed.diagnostics.count,observedPoints:observed.diagnostics.observedPoints,axisWords:observed.axisWords};
        return {words:observed.words,snapshot,observed,state};
    }
    const observed=wantLayout?G.capture(snapshot,{bits:BITS}):G.read(snapshot,{bits:BITS});
    need(observed.diagnostics.minMargin>=4,'GEOMETRIC_READ_MARGIN_UNSAFE');
    const words=new Uint32Array(size);
    for(let slot=0;slot<size;slot++)words[slot]=(observed.words[cellId(m,slot)]-phaseOffset(slot))&65535;
    return {words,snapshot,observed,state};
}
function write(m,words,{countTransition=false,stage,timings}={},observation=null){
    if(observation)need(volume(m)&&observation.state?.geometry===m.scene.geometry&&observation.state.positions===m.scene.geometry.localPositions
        &&observation.state.time===m.scene.time,'GEOMETRIC_STALE_OBSERVATION');
    const source=observation??(factorLearning(m)?readRaw(m,true):read(m,true));need(words instanceof Uint32Array&&words.length===layout(m).requiredCells,'GEOMETRIC_MEMORY_INVALID');
    if(countTransition)putCounter(m,words,'transitions',counter(m,words,'transitions')+1);
    if(stage!==undefined)segment(m,words,'stage')[0]=stage;
    let positions;const previous=m.scene.geometry.localPositions,previousTensor=m.tensor,projectionBegan=timings?clock():0,
        proposedTensor=stageSharedWrites(m,stageBoundWeights(m,words,WEIGHT_SEGMENTS,source.snapshot.pose),source.sharedWrites,source.snapshot.pose),physical=zeroPhysicalWeights(m,words);
    if(volume(m))positions=V.projectLocal(physical,source.observed.layout,previous,{preserveUnchanged:true});
    else{for(let slot=0;slot<words.length;slot++)source.observed.words[cellId(m,slot)]=(words[slot]+phaseOffset(slot))&65535;
        positions=G.projectLocal(source.observed.words,source.observed.layout,BITS);}
    if(timings)timings.projectionMs+=clock()-projectionBegan;
    m.scene.geometry.localPositions=positions;
    if(factorLearning(m)||m.sharedFeatures)m.tensor=proposedTensor;
    try{
        const verificationBegan=timings?clock():0;
        const verified=read(m);for(let i=0;i<words.length;i++)need(verified.words[i]===words[i],'GEOMETRIC_WRITE_MISMATCH');
        if(timings)timings.verificationMs+=clock()-verificationBegan;
        return verified;
    }catch(error){m.scene.geometry.localPositions=previous;if(factorLearning(m)||m.sharedFeatures)m.tensor=previousTensor;throw error;}
}
// Prepared plans retain pose/address metadata and one private output workspace.
// Every phase obtains dynamic operands from fresh coordinates. A private score
// panel observes fixed parameters at entry and drops its copy on release.
// Every changed point, including shared neighboring bits, is checked afresh.
const preparedRuns=new WeakMap();
function ownedAddressTemplates(m){
    const record=ownedArchive(m);if(!record)return null;const owner=record.owner,g=m.scene.geometry,
        key=JSON.stringify([m.schema,m.hidden,m.context,m.vocab.length,g.schema,g.count,g.clouds,g.pointsPerCloud,m.machine?.schema??null,m.machine?.ramBytes??0]);
    let templates=owner.addressTemplates.get(key);
    if(templates)owner.addressTemplates.delete(key);else templates=new Map();
    owner.addressTemplates.set(key,templates);
    while(owner.addressTemplates.size>2)owner.addressTemplates.delete(owner.addressTemplates.keys().next().value);
    return templates;
}
function prepareRun(m,o,timings=null,reuseWords=false,scorePanel=false,preserveHistory=false){
    if(o.execution==='reference'||!volume(m))return ()=>{};
    const l=layout(m),plan=V.prepareOwnedOperation(m.scene.geometry,m.scene.time,{wordCount:l.requiredCells,
        recyclePositions:scorePanel&&!preserveHistory}),
        context={plan,geometry:m.scene.geometry,time:m.scene.time,hidden:m.hidden,inputContext:m.context,vocabulary:m.vocab.length,
            schema:m.schema,ramBytes:m.machine?.ramBytes??0,layout:l,wordWorkspace:reuseWords?new Uint32Array(l.requiredCells):null,scopes:new Map(),templates:ownedAddressTemplates(m),timings,
            ...(factorLearning(m)||m.sharedFeatures?{bindingPose:observeGeometry(m.scene.geometry,m.scene.time).pose}:{})};
    try{
        // Only an exclusive scoring/decision copy enables this bounded
        // lifetime. It never runs SGD, and callbacks receive independent
        // observations. No parameter mirror survives this panel or enters
        // another training update. Every dynamic write still checks all36
        // bits of its points, including any shared parameter-neighbor bits.
        if(scorePanel){const observed=read(m).words;
            // Read fixed coefficients once per admitted panel. Each dynamic
            // register still has to be decoded and verified on every row.
            context.panelWeights={};
            for(const name of WEIGHT_SEGMENTS){
                const src=segment(m,observed,name,l),dst=new Float64Array(src.length);
                for(let i=0;i<src.length;i++)dst[i]=signed(src[i]);
                context.panelWeights[name]=dst;
            }
            context.features=new Float64Array(m.context*2);
            context.hiddenValues=new Float64Array(m.hidden);
            context.exponentials=new Float64Array(m.vocab.length);
            context.codebook=m.sharedFeatures?panelFeatureTable(m,context.bindingPose):tokenFeatures;
        }
        need(!preparedRuns.has(m),'GEOMETRIC_PREPARED_OWNER_INVALID');preparedRuns.set(m,context);
    }catch(error){V.releasePreparedOperation(plan);throw error;}
    return ()=>{V.releasePreparedOperation(plan);preparedRuns.delete(m);};
}
function readPhase(m,key,reads,writes=[]){
    const context=preparedRuns.get(m);if(!context)return read(m);
    const began=context.timings?clock():0;
    need(m.scene.geometry===context.geometry&&m.scene.time===context.time&&m.hidden===context.hidden&&m.context===context.inputContext&&m.vocab.length===context.vocabulary
        &&m.schema===context.schema&&(m.machine?.ramBytes??0)===context.ramBytes,'GEOMETRIC_STALE_OBSERVATION');
    if(context.panelWeights)need(!writes.some(name=>WEIGHT_SEGMENTS.includes(name)),'GEOMETRIC_SCORE_WEIGHT_WRITE');
    let scope=context.scopes.get(key);
    if(!scope){
        const actualReads=context.panelWeights?reads.filter(name=>!WEIGHT_SEGMENTS.includes(name)):reads;
        const addressKey=JSON.stringify([key,actualReads,writes]),retained=context.templates?.get(addressKey);
        if(retained)scope={read:V.prepareWordScope(context.plan,retained.read),write:V.prepareWordScope(context.plan,retained.write)};
        else{
            const indices=names=>{const out=[];for(const name of names){const s=context.layout.segments[name];
                for(let i=0;i<s.length;i++)out.push(s.offset+i);}return Uint16Array.from(out);};
            scope={read:V.prepareWordScope(context.plan,indices([...new Set([...actualReads,...writes])])),write:V.prepareWordScope(context.plan,indices(writes))};
            context.templates?.set(addressKey,{read:V.retainWordScopeAddresses(scope.read),write:V.retainWordScopeAddresses(scope.write)});
        }
        context.scopes.set(key,scope);
    }
    const source=V.readPrepared(context.plan,scope.read,{readOnly:writes.length===0,wordTarget:context.wordWorkspace});source.prepared=context;source.writeIndices=scope.write;
    if(context.panelWeights)source.weightWrites=[];
    else if(factorLearning(m)){source.weightWrites=writes.filter(name=>WEIGHT_SEGMENTS.includes(name));
        boundWords(m,source,[...new Set([...reads,...writes])],context.bindingPose);}
    if(context.timings)context.timings.coordinateReadMs+=clock()-began;return source;
}
function writePhase(m,source,{countTransition=false,stage}={}){
    if(!source.prepared)return write(m,source.words,{countTransition,stage},volume(m)?source:null);
    const context=source.prepared;need(preparedRuns.get(m)===context&&m.scene.geometry===context.geometry
        &&m.scene.time===context.time,'GEOMETRIC_STALE_OBSERVATION');
    const began=context.timings?clock():0;
    if(countTransition)putCounter(m,source.words,'transitions',counter(m,source.words,'transitions')+1);
    if(stage!==undefined)segment(m,source.words,'stage')[0]=stage;
    const logical=source.words,previous=m.scene.geometry.localPositions,previousTensor=m.tensor,
        proposedTensor=stageSharedWrites(m,stageBoundWeights(m,logical,source.weightWrites??[],context.bindingPose),source.sharedWrites,context.bindingPose);
    try{
        // A scoring scratch contains only registers. All physical weight
        // slots were already zeroed by the scoped read.
        source.words=context.panelWeights?logical:zeroPhysicalWeights(m,logical);
        const positions=V.projectPrepared(context.plan,source,source.writeIndices);
        m.scene.geometry.localPositions=positions;if(factorLearning(m)||m.sharedFeatures)m.tensor=proposedTensor;
        // The factor batch independently observed every changed value before
        // publication. Read back the composed logical weights too; no decoded
        // mirror is retained between phases.
        if(factorLearning(m)&&source.weightWrites?.length){
            const plan=bindingPlan(m,source.weightWrites),h=Paged.prepareMemory(m.tensor.memory,context.bindingPose,{admitted:true});
            try{const values=Paged.read16Batch(h,plan.addresses);for(let i=0;i<values.length;i++)
                need(values[i]===logical[plan.slots[i]],'GEOMETRIC_WRITE_MISMATCH');}finally{Paged.releaseMemory(h);}
        }
    }catch(error){m.scene.geometry.localPositions=previous;if(factorLearning(m)||m.sharedFeatures)m.tensor=previousTensor;throw error;}
    finally{source.words=logical;}
    if(context.timings)context.timings.coordinateWriteVerifyMs+=clock()-began;return source;
}
function shape(m,capture=false){
    need(m&&typeof m==='object'&&!Array.isArray(m)&&Object.keys(m).sort().join('|')===[...FIELDS,...(volume(m)?['axisBits']:[]),...(processor(m)?['machine']:[]),...(guest(m)?['memory']:[]),...(Object.hasOwn(m,'files')?['files']:[]),...(Object.hasOwn(m,'tensor')?['tensor']:[]),...(Object.hasOwn(m,'tensorBinding')?['tensorBinding']:[]),...(Object.hasOwn(m,'language')?['language']:[]),...(Object.hasOwn(m,'sharedFeatures')?['sharedFeatures']:[])].sort().join('|'),'GEOMETRIC_MODEL_FIELDS_INVALID');
    need((volume(m)||m.schema===LEGACY_MODEL_SCHEMA)&&Number.isInteger(m.context)&&m.context>=CONTEXT&&m.context<=MAX_CONTEXT&&m.bits===BITS&&m.scale===SCALE&&(!volume(m)||m.axisBits===12),'GEOMETRIC_MODEL_SCHEMA_INVALID');
    if(!volume(m))need(m.context===CONTEXT&&m.hidden<=64,'GEOMETRIC_MODEL_SCHEMA_INVALID');
    vocabCheck(m.vocab);integer(m.hidden,4,MAX_HIDDEN,'GEOMETRIC_HIDDEN_INVALID');
    bindingShape(m);
    languageShape(m);
    sharedFeaturesShape(m);
    const snapshot=capture?S.observeScene(m.scene):(S.validateScene(m.scene),null);
    if(processor(m)){processorWords(m.machine,true);need((m.machine.schema===GUEST_PROCESSOR_SCHEMA)===guest(m),'GEOMETRIC_PROCESSOR_LAYOUT_INVALID');}
    if(guest(m)){need(m.memory?.schema===Paged.MEMORY_SCHEMA&&m.memory.byteLength===m.machine.ramBytes&&m.scene.geometry.clouds===9,'GEOMETRIC_GUEST_MEMORY_INVALID');Paged.validateMemory(m.memory,{full:false});}
    if(Object.hasOwn(m,'files')){
        need((m.schema===MODEL_SCHEMA||m.schema===MACHINE_MODEL_SCHEMA)&&m.scene.geometry.clouds===9,'GEOMETRIC_FILES_MODEL_INVALID');
        validateFiles(m.files,{full:false});
        const buffers=new Set(Object.values(m.scene.geometry).filter(ArrayBuffer.isView).map(value=>value.buffer));
        for(const page of m.files.pages)need(!buffers.has(page.positions.buffer),'GEOMETRIC_FILES_ALIAS');
    }
    if(Object.hasOwn(m,'tensor')){
        need(volume(m)&&m.scene.geometry.clouds===9,'GEOMETRIC_TENSOR_MODEL_INVALID');
        validateTensorMatrix(m.tensor,{full:false});
        const buffers=new Set(Object.values(m.scene.geometry).filter(ArrayBuffer.isView).map(value=>value.buffer));
        for(const memory of [m.memory,m.files])for(const page of memory?.pages??[])buffers.add(page.positions.buffer);
        for(const page of m.tensor.memory.pages)need(!buffers.has(page.cells.buffer),'GEOMETRIC_TENSOR_ALIAS');
    }
    need(!m.scene.roles,'GEOMETRIC_SCENE_ROLES_FORBIDDEN');
    need((volume(m)?requiredPoints(m.hidden,m.vocab.length,m.machine,m.context):requiredCells(m.hidden,m.vocab.length,null,m.context))<=m.scene.geometry.count,'GEOMETRIC_CAPACITY_EXCEEDED');
    for(const rate of m.scene.geometry.pointSpin)need(rate===0,'GEOMETRIC_MEMORY_SPIN_INVALID');
    if(!volume(m)){const positions=m.scene.geometry.localPositions;for(let i=0;i<positions.length;i+=3)
        need(Math.hypot(positions[i],positions[i+1])>G.MIN_RADIUS,'GEOMETRIC_MEMORY_DEGENERATE_RADIUS');}
    return snapshot;
}
function checkWords(m,words){
    // Admission observes fresh words first. Only the immutable address layout
    // is shared within this synchronous check, never decoded machine state.
    const v=m.vocab.length,l=preparedRuns.get(m)?.layout??layout(m),part=name=>segment(m,words,name,l);
    for(const id of part('input'))need(id<v,'GEOMETRIC_INPUT_INVALID');
    need(part('answer')[0]<v,'GEOMETRIC_ANSWER_INVALID');
    const target=part('target')[0];need(target===65535||target<v,'GEOMETRIC_TARGET_INVALID');
    need(part('stage')[0]<=4,'GEOMETRIC_STAGE_INVALID');
    for(const x of part('hidden'))need(Math.abs(signed(x))<=1,'GEOMETRIC_ACTIVATION_INVALID');
    for(const x of part('probabilities'))need(x<=SCALE,'GEOMETRIC_PROBABILITY_INVALID');
    if(processor(m)){const registers=part('cpuRegisters');need(registers[0]===0&&registers[1]===0,'GEOMETRIC_PROCESSOR_X0_INVALID');
        need(part('cpuTrapCode')[0]<=9,'GEOMETRIC_PROCESSOR_TRAP_INVALID');
        if(guest(m)){const devices=part('cpuDevices');need(devices[2]<32&&devices[3]<=32,'GEOMETRIC_GUEST_KEY_QUEUE_INVALID');
            need(devices[91]<=1,'GEOMETRIC_GUEST_CLOCK_INVALID');
            if(unsignedPair(devices,68)){const ptr=unsignedPair(devices,70),width=devices[72],height=devices[73],stride=unsignedPair(devices,74),format=devices[76];
                need(width>=1&&width<=320&&height>=1&&height<=200&&stride>=width*(format===1?1:4)&&stride<=4096
                    &&(format===0||format===1)&&ptr<=m.machine.ramBytes-stride*height
                    &&(format===0||unsignedPair(devices,80)<=m.machine.ramBytes-768),'GEOMETRIC_GUEST_FRAME_INVALID');}}}
}
export function validateFiles(files,{pose,full=true}={}){
    need(files?.schema===FILE_MEMORY_SCHEMA&&files.byteLength===FILE_MEMORY_START+FILE_MEMORY_BYTES
        &&Array.isArray(files.pages)&&files.pages.length<=FILE_MEMORY_BYTES/Paged.PAGE_BYTES,'GEOMETRIC_FILES_INVALID');
    Paged.validateMemory(files,{pose,full});
    for(const page of files.pages)need(page.index>=FILE_MEMORY_START/Paged.PAGE_BYTES,'GEOMETRIC_FILES_PAGE_INVALID');
    if(full&&files.pages.length)need(fileHeader(files,pose),'GEOMETRIC_FILES_HEADER_INVALID');
    return files;
}
function fileHeader(memory,pose){
    if(!pose){const frames=new Float32Array(81);for(let cloud=0;cloud<9;cloud++)for(let axis=0;axis<3;axis++)frames[cloud*9+axis*4]=1;
        pose={centers:new Float32Array(27),frames};}
    const handle=Paged.prepareMemory(memory,pose,{admitted:true});
    try{return Paged.read32(handle,FILE_MEMORY_START)===0x31534647&&Paged.read32(handle,FILE_MEMORY_START+4)===1;}
    finally{Paged.releaseMemory(handle);}
}
// Only opaque execution owners can retain an archive admission. Caller models
// and exported snapshots never enter this map. The archive is private, never
// written by train/grow, and remains bound to its exact table, pages and pose.
const ownedExecutions=new WeakMap(),ownedExecutionModels=new WeakMap(),ownedCausalRegisterMemories=new WeakSet();
// Registers can inspect this private lease, but cannot create or extend one.
// An exported model/snapshot never shares any marked tensor memory.
export function isOwnedCausalRegisterMemory(memory){return ownedCausalRegisterMemories.has(memory);}
const copyPose=pose=>({centers:pose.centers.slice(),frames:pose.frames.slice()});
const samePose=(a,b)=>a.centers.length===b.centers.length&&a.frames.length===b.frames.length
    &&a.centers.every((value,i)=>value===b.centers[i])&&a.frames.every((value,i)=>value===b.frames[i]);
function ownedArchive(m){
    const record=ownedExecutionModels.get(m);if(!record)return null;const owner=record.owner;
    need(!owner.closed&&m.files===owner.files,'GEOMETRIC_OWNED_STATE_INVALID');
    if(owner.files){
        need(owner.files.pages===owner.pages&&owner.pages.length===owner.pageRefs.length,'GEOMETRIC_OWNED_ARCHIVE_INVALID');
        for(let i=0;i<owner.pageRefs.length;i++){const expected=owner.pageRefs[i],page=owner.pages[i];
            need(page===expected.page&&page.index===expected.index&&page.positions===expected.positions
                &&page.positions.buffer===expected.buffer&&page.positions.byteLength===expected.bytes,'GEOMETRIC_OWNED_ARCHIVE_INVALID');
        }
    }
    return record;
}
function inheritOwnedModel(source,target){
    const record=ownedArchive(source);if(record){need(target.files===record.owner.files&&!guest(target),'GEOMETRIC_OWNED_STATE_INVALID');
        ownedExecutionModels.set(target,{owner:record.owner,pose:record.pose});}return target;
}
function cloneFiles(m){return ownedArchive(m)?m.files:Paged.cloneMemory(m.files,{admitted:true});}
function validateArchive(m,pose){const record=ownedArchive(m);
    if(m.files&&(!record||!samePose(record.pose,pose))){validateFiles(m.files,{pose});if(record)record.pose=copyPose(pose);}}
export function validateModel(m){shape(m);const source=read(m,false,true,false);checkWords(m,source.words);if(guest(m))Paged.validateMemory(m.memory,{pose:source.snapshot.pose});
    validateArchive(m,source.snapshot.pose);
    if(m.tensor)validateTensorMatrix(m.tensor,{pose:source.snapshot.pose});
    checkInactiveBinding(m,source.snapshot.pose);
    return m;}
// copyAdmittedTensor is private to the exclusive prediction scope, immediately
// after synchronous full validateModel: no callback or yield may intervene.
function cloneUnchecked(m,retainOwned=true,copyAdmittedTensor=false){
    let capturedTensor=null;
    if(copyAdmittedTensor&&m.tensor){
        // Codec-owned data uses ordinary descriptors and intrinsic copies.
        // Exotic accessors/species/copy hooks retain the old clone observer.
        const data=value=>value&&Object.getPrototypeOf(value)===Object.prototype
                &&Object.values(Object.getOwnPropertyDescriptors(value)).every(part=>Object.hasOwn(part,'value')),
            array=value=>Array.isArray(value)&&Object.getPrototypeOf(value)===Array.prototype
                &&Object.values(Object.getOwnPropertyDescriptors(value)).every(part=>Object.hasOwn(part,'value'))
                &&!Object.hasOwn(value,'map')&&!Object.hasOwn(value,'constructor')&&!Object.hasOwn(value,Symbol.iterator),
            typed=(value,Type)=>value instanceof Type&&Object.getPrototypeOf(value)===Type.prototype
                &&['slice','constructor','buffer','byteLength','byteOffset','length'].every(key=>!Object.hasOwn(value,key)),
            t=m.tensor,g=m.scene.geometry;
        if(data(m)&&!m.files&&array(m.vocab)&&data(m.scene)&&data(g)&&S.GEOMETRY_ARRAY_FIELDS.every(key=>typed(g[key],Float32Array))
            &&[m.scene.roles,m.language,m.language?.knowledgeAnchors,m.sharedFeatures].every(value=>value===undefined||data(value))
            &&data(t)&&data(t.memory)&&array(t.memory.pages)&&Array.prototype.every.call(t.memory.pages,page=>data(page)&&typed(page.cells,Uint32Array))){
            // Capture before scene/metadata cloning; preserve cloneMatrix's
            // memory-before-descriptor order and canonical descriptor fields.
            const memory=Paged.cloneMemory(t.memory,{admitted:true}),factor=t.schema===FactorizedTensor.MATRIX_SCHEMA;
            capturedTensor={schema:factor?FactorizedTensor.MATRIX_SCHEMA:Tensor.MATRIX_SCHEMA,rows:t.rows,columns:t.columns,
                ...(factor?{rank:t.rank}:{}),bits:BITS,scale:SCALE,memory};
        }
    }
    const record=retainOwned?ownedArchive(m):null,
    next={...m,...cloneShared(m),vocab:[...m.vocab],scene:S.cloneScene(m.scene),...(m.language?{language:cloneLanguage(m.language)}:{}),...(m.machine?{machine:{...m.machine}}:{}),...(guest(m)?{memory:Paged.cloneMemory(m.memory,{admitted:true})}:{}),
        ...(m.files?{files:record?m.files:Paged.cloneMemory(m.files,{admitted:true})}:{}),
        ...(m.tensor?{tensor:capturedTensor??tensorAPI(m.tensor).cloneMatrix(m.tensor,{pose:observeGeometry(m.scene.geometry,m.scene.time).pose})}:{})};return record?inheritOwnedModel(m,next):next;}
export function cloneModel(m){validateModel(m);return cloneUnchecked(m);}

export function createOwnedExecution(original){
    return createExecutionOwner(original,'train');
}
export function createOwnedCausalExecution(original){
    return createExecutionOwner(original,'causal');
}
export async function createOwnedExecutionAsync(original,opts={}){
    need(opts&&typeof opts==='object'&&!Array.isArray(opts),'GEOMETRIC_OPTIONS_INVALID');
    shape(original);need(!guest(original),'GEOMETRIC_OWNED_GUEST_UNSUPPORTED');
    const captured=structuredClone(original),shouldCancel=opts.shouldCancel;
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    const admitted=await cloneAdmittedModel(captured,shouldCancel);
    need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');
    return adoptExecutionOwner(admitted.model,'train',admitted.primary);
}
export async function createOwnedCausalExecutionAsync(original,opts={}){
    need(opts&&typeof opts==='object'&&!Array.isArray(opts),'GEOMETRIC_OPTIONS_INVALID');
    // Validate original array/page topology before copying can hide an alias.
    // Every caller byte is captured before its cancellation callback, and the
    // existing complete admission then observes only that private capture.
    shape(original);need(!guest(original),'GEOMETRIC_OWNED_GUEST_UNSUPPORTED');executableLanguage(original);
    const captured=structuredClone(original),shouldCancel=opts.shouldCancel;
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    const {model,primary}=await cloneAdmittedModel(captured,shouldCancel);
    need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');executableLanguage(model);
    const handle=Object.freeze({}),owner={role:'causal',model:null,pending:null,pendingValidated:null,addressTemplates:new Map(),
        registerMemories:new Set(),causalReport:describePrimary(model,primary),busy:false,closed:false};
    protectOwnedSource(owner,model,primary.snapshot.pose);ownedExecutions.set(handle,owner);return handle;
}
function createExecutionOwner(original,role){
    const model=cloneModel(original);need(!guest(model),'GEOMETRIC_OWNED_GUEST_UNSUPPORTED');
    if(role==='causal')executableLanguage(model);
    const source=read(model,false,true,false);checkWords(model,source.words);
    return adoptExecutionOwner(model,role,source);
}
function adoptExecutionOwner(model,role,source){
    const handle=Object.freeze({}),owner={role,model:null,pending:null,pendingValidated:null,addressTemplates:new Map(),
        ...(role==='causal'?{registerMemories:new Set(),causalReport:describePrimary(model,source)}:{}),busy:false,closed:false};
    protectOwnedSource(owner,model,source.snapshot.pose);ownedExecutions.set(handle,owner);return handle;
}
function protectOwnedSource(owner,model,pose){
    owner.model=model;owner.files=model.files;owner.pages=model.files?.pages??null;
    owner.pageRefs=model.files?.pages.map(page=>({page,index:page.index,positions:page.positions,buffer:page.positions.buffer,bytes:page.positions.byteLength}))??[];
    if(model.files){for(const page of model.files.pages)Object.freeze(page);Object.freeze(model.files.pages);Object.freeze(model.files);}
    ownedExecutionModels.set(model,{owner,pose:copyPose(pose)});
}
function executionOwner(handle,role='train'){const owner=ownedExecutions.get(handle);need(owner&&!owner.closed
    &&(role===null?owner.role==='train'||owner.role==='causal':owner.role===role),'GEOMETRIC_OWNED_EXECUTION_INVALID');return owner;}
function clonePrivateExecutionModel(owner,model,retainArchive){
    // Neither an option nor a caller model can supply this proof. Only this
    // opaque owner's admitted head or its fully observed pending result is
    // eligible, and every exported buffer remains an independent copy.
    need((owner.role==='causal'||owner.role==='train')&&!owner.closed&&ownedArchive(model)?.owner===owner
        &&(model===owner.model||model===owner.pendingValidated),'GEOMETRIC_OWNED_STATE_INVALID');
    const next={...model,...cloneShared(model),vocab:[...model.vocab],scene:S.cloneScene(model.scene),...(model.language?{language:cloneLanguage(model.language)}:{}),
        ...(model.machine?{machine:{...model.machine}}:{}),
        ...(model.files?{files:retainArchive?model.files:Paged.cloneMemory(model.files,{admitted:true})}:{}),
        ...(model.tensor?{tensor:{...model.tensor,memory:Paged.cloneMemory(model.tensor.memory,{admitted:true})}}:{})};
    // languageWrite commits cells in place: allocated weight pages must be
    // owned before any kernel/callback runs. A shallow page-table copy would
    // corrupt the retained head on rejection or cancellation.
    return retainArchive?inheritOwnedModel(model,next):next;
}
function causalModelDraft(original,op,owner){
    if(!owner)return cloneModelAsync(original,{shouldCancel:()=>{op.check();return false;}});
    const model=clonePrivateExecutionModel(owner,original,true);op.check();return model;
}
async function runOwnedCausalExecution(owner,kind,data,opts){
    need(['causal-train','causal-grow-train','causal-score','causal-gradient','causal-apply','causal-generate'].includes(kind),'GEOMETRIC_OWNED_OPERATION_INVALID');
    need(!owner.busy&&!owner.pending,'GEOMETRIC_OWNED_EXECUTION_BUSY');
    need(opts&&typeof opts==='object'&&!Array.isArray(opts),'GEOMETRIC_OPTIONS_INVALID');
    owner.busy=true;
    try{
        const input=structuredClone(data),cancel=opts.shouldCancel,checked={...opts,
            ...(opts.growth?{growth:{...opts.growth}}:{}),
            ...(opts.validationExamples?{validationExamples:structuredClone(opts.validationExamples)}:{}),
            shouldCancel:()=>owner.closed||cancel?.()};
        need(cancel===undefined||typeof cancel==='function','GEOMETRIC_CALLBACK_INVALID');
        need(!Object.hasOwn(checked,'trialSteps')||['causal-train','causal-grow-train'].includes(kind),
            'GEOMETRIC_CAUSAL_TRIAL_STEPS_INVALID');
        if(Object.hasOwn(checked,'trialSteps'))integer(checked.trialSteps,1,4,'GEOMETRIC_CAUSAL_TRIAL_STEPS_INVALID');
        // A resident growth trial binds its mask to the retained pre-growth
        // configuration. The request cannot invent a different old extent.
        need(!Object.hasOwn(opts,'growthBase')
            &&(checked.gradientMask!=='norm-growth'||kind==='causal-grow-train'),'CAUSAL_BATCH_GROWTH_BASE_INVALID');
        if(kind==='causal-apply')need(input?.shards!==undefined,'GEOMETRIC_KNOWLEDGE_GRADIENTS_INVALID');
        let result,source=owner.model;
        if(kind==='causal-score')result=await scoreCausalKnowledgeOwnedAsync(source,input.examples,checked,owner);
        else if(kind==='causal-gradient')result=await gradientCausalKnowledgeOwnedAsync(source,input.example,checked,owner);
        else if(kind==='causal-generate')result=await generateCausalLanguageOwnedAsync(source,input.prompt,checked,owner);
        else{
            let growth=null;const began=clock(),budget=checked.budgetMs??15000;
            if(kind==='causal-grow-train'){
                const growthBase={ffn:source.language.ffn,layers:source.language.layers};
                const grown=await growCausalLanguageOwnedAsync(source,checked.growth??{},checked,owner);
                if(grown.status!=='PASS')return structuredClone(grown);
                source=grown.model;growth={...checked.growth,beforeParameters:grown.beforeParameters,afterParameters:grown.afterParameters};
                const remaining=budget?budget-(clock()-began):0;
                if(budget&&remaining<=0)return {status:'BUDGET',model:null,updates:0};
                checked.budgetMs=remaining;
                if(checked.gradientMask==='norm-growth')checked.growthBase=growthBase;
            }
            result=await trainCausalKnowledgeOwnedAsync(source,input.examples,
                {...checked,...(input.validationExamples?{validationExamples:input.validationExamples}:{})},
                kind==='causal-apply'?input.shards:undefined,owner);
            if(growth)result={...result,growth};
        }
        need(!owner.closed,'GEOMETRIC_OWNED_EXECUTION_INVALID');
        if(result.model){
            need(result.status==='PASS'&&owner.pendingValidated===result.model
                &&ownedArchive(result.model)?.owner===owner,'GEOMETRIC_OWNED_STATE_INVALID');
            owner.pending={...result,metricsComplete:true};
        }
        const {model,...receipt}=result;return structuredClone(receipt);
    }finally{if(!owner.pending)owner.pendingValidated=null;owner.busy=false;}
}
export function createOwnedScoreExecution(){
    need(scoreWorkerRealm(),'GEOMETRIC_SCORE_OWNER_SCOPE_INVALID');
    const handle=Object.freeze({});ownedExecutions.set(handle,{role:'score',model:null,pending:null,addressTemplates:new Map(),busy:false,closed:false});return handle;
}
function sameFloatBytes(a,b){
    if(!(a instanceof Float32Array)||!(b instanceof Float32Array)||a.length!==b.length)return false;
    const left=new Uint32Array(a.buffer,a.byteOffset,a.length),right=new Uint32Array(b.buffer,b.byteOffset,b.length);
    for(let i=0;i<left.length;i++)if(left[i]!==right[i])return false;return true;
}
function sameArchiveBytes(a,b){
    if(!a||!b)return a===b;
    return a.schema===b.schema&&a.byteLength===b.byteLength&&a.pages.length===b.pages.length
        &&a.pages.every((page,i)=>page.index===b.pages[i].index&&sameFloatBytes(page.positions,b.pages[i].positions));
}
function sameTensorBytes(a,b){
    if(!a||!b)return a===b;
    const header=(x,y,omit)=>{const keys=Object.keys(x).filter(key=>key!==omit);
        return keys.length===Object.keys(y).filter(key=>key!==omit).length&&keys.every(key=>Object.hasOwn(y,key)&&Object.is(x[key],y[key]));};
    if(!header(a,b,'memory')||!header(a.memory,b.memory,'pages')||a.memory.pages.length!==b.memory.pages.length)return false;
    return a.memory.pages.every((page,i)=>{const old=b.memory.pages[i];
        return page.index===old.index&&page.cells.length===old.cells.length&&page.cells.every((cell,n)=>cell===old.cells[n]);});
}
export async function evaluateOwnedScoreAsync(handle,m,s,opts={}){
    const owner=executionOwner(handle,'score');need(!owner.busy,'GEOMETRIC_OWNED_EXECUTION_BUSY');
    const checked=options(opts),cancel=checked.shouldCancel,o={...checked,shouldCancel:()=>owner.closed||cancel?.()};owner.busy=true;
    let context,progress;
    try{
        // Other public score workloads keep their existing full admission and
        // scheduling. The private owner never grants an option-based bypass.
        if(!boundedScoreWorker(o)||!Number.isInteger(s?.count)||s.count<1||s.count>64||m?.schema===GUEST_MODEL_SCHEMA)return await evaluateAsync(m,s,o);
        context=operation(o);progress={examples:0,totalExamples:s?.count??0,complete:false};
        guard(o);shape(m);const source=read(m,false,true,false);checkWords(m,source.words);
        // Own every caller buffer before the first await. Reuse requires
        // exact page bytes, order/indices, schema/size and observed pose; even
        // a different Float32 encoding of the same word loses admission.
        const model=cloneUnchecked(m,false),previous=owner.model?ownedArchive(owner.model):null,
            unchanged=previous&&sameArchiveBytes(model.files,owner.files)
                &&sameFloatBytes(previous.pose.centers,source.snapshot.pose.centers)&&sameFloatBytes(previous.pose.frames,source.snapshot.pose.frames);
        if(model.files){if(unchanged)model.files=owner.files;else validateFiles(model.files,{pose:source.snapshot.pose});}
        context.check();const owned=split(model,s);context.check();if(owner.closed)throw new Error('GEOMETRIC_CANCELLED');protectOwnedSource(owner,model,source.snapshot.pose);
        return await evaluatePreparedScore(model,owned,o,context,progress);
    }catch(error){
        if(!(error instanceof BudgetExpired))throw error;
        return {status:'BUDGET',metricsComplete:false,loss:null,accuracy:null,examples:progress.examples,totalExamples:progress.totalExamples,
            transitions:context.executedTransitions,cpuMs:context.elapsedNow()};
    }finally{ownedScoreOptions.delete(o);owner.busy=false;}
}
export async function runOwnedExecutionAsync(handle,kind,d,opts={}){
    const owner=executionOwner(handle,null);
    if(owner.role==='causal')return runOwnedCausalExecution(owner,kind,d,opts);
    need(['train','grow'].includes(kind),'GEOMETRIC_OWNED_OPERATION_INVALID');
    need(!owner.busy&&!owner.pending,'GEOMETRIC_OWNED_EXECUTION_BUSY');
    const checked=options(opts),cancel=checked.shouldCancel,o={...checked,shouldCancel:()=>owner.closed||cancel?.()};owner.busy=true;
    try{
        // The retained source is private, fully admitted on creation/accept,
        // and never exported by reference. Prepared execution still performs
        // a fresh complete geometric admission in prepareRun; it need not
        // decode that unchanged source once more merely to clone it.
        const result=await(kind==='train'&&o.execution==='prepared'&&volume(owner.model)
            ?trainOwnedPrepared(owner,d,o):(kind==='train'?trainAsync:growCandidateAsync)(owner.model,d,o));
        need(!owner.closed,'GEOMETRIC_OWNED_EXECUTION_INVALID');validateModel(result.model);
        need(ownedArchive(result.model)?.owner===owner,'GEOMETRIC_OWNED_STATE_INVALID');
        const {model,...receipt}=result,metadata=structuredClone(receipt);owner.pending=result;owner.pendingValidated=model;return metadata;
    }finally{owner.busy=false;}
}
export function snapshotOwnedExecution(handle,{candidate=false}={}){
    const owner=executionOwner(handle,null);need(typeof candidate==='boolean','GEOMETRIC_OWNED_OPTIONS_INVALID');
    need(!owner.busy,'GEOMETRIC_OWNED_EXECUTION_BUSY');const model=candidate?owner.pending?.model:owner.model;
    need(model,'GEOMETRIC_OWNED_CANDIDATE_MISSING');
    return clonePrivateExecutionModel(owner,model,false);
}
export function describeOwnedExecution(handle,{candidate=false}={}){
    const owner=executionOwner(handle,null);need(typeof candidate==='boolean','GEOMETRIC_OWNED_OPTIONS_INVALID');
    need(!owner.busy,'GEOMETRIC_OWNED_EXECUTION_BUSY');const model=candidate?owner.pending?.model:owner.model;
    need(model&&(model===owner.model||model===owner.pendingValidated)&&ownedArchive(model)?.owner===owner,'GEOMETRIC_OWNED_STATE_INVALID');
    // The opaque source/pending head was fully admitted, remains private and
    // exports no mutable aliases. Observe its current primary state for this
    // report; unchanged tensor pages need no second geometric admission.
    const primary=read(model,false,true,false);checkWords(model,primary.words);
    return structuredClone(describePrimary(model,primary));
}
export function settleOwnedExecution(handle,accept){
    const owner=executionOwner(handle,null);need(typeof accept==='boolean','GEOMETRIC_OWNED_OPTIONS_INVALID');
    need(!owner.busy&&owner.pending,'GEOMETRIC_OWNED_CANDIDATE_MISSING');
    if(accept){need(owner.pending.status==='PASS'&&owner.pending.metricsComplete===true,'GEOMETRIC_OWNED_CANDIDATE_INCOMPLETE');
        if(owner.role==='causal')need(owner.pendingValidated===owner.pending.model&&ownedArchive(owner.pending.model)?.owner===owner,'GEOMETRIC_OWNED_STATE_INVALID');
        else validateModel(owner.pending.model);
        owner.model=owner.pending.model;}
    owner.pending=null;owner.pendingValidated=null;return true;
}
export function releaseOwnedExecution(handle){
    const owner=ownedExecutions.get(handle);if(!owner)return false;owner.closed=true;
    for(const memory of owner.registerMemories??[])ownedCausalRegisterMemories.delete(memory);owner.registerMemories?.clear();
    owner.model=null;owner.pending=null;owner.pendingValidated=null;owner.addressTemplates.clear();ownedExecutions.delete(handle);return true;
}
export function ownedExecutionArrayBytes(handle){
    const owner=executionOwner(handle,null),seen=new Set(),buffers=new Set(),visit=value=>{
        if(!value||typeof value!=='object'||seen.has(value))return;seen.add(value);
        if(ArrayBuffer.isView(value)){buffers.add(value.buffer);return;}
        if(value instanceof ArrayBuffer){buffers.add(value);return;}
        for(const child of Object.values(value))visit(child);
    };
    // Explicit retained owner arrays only; in-flight operation temporaries,
    // JavaScript objects and runtime allocations are outside this scope.
    visit(owner.model);visit(owner.pending);visit(owner.causalReport);visit(ownedArchive(owner.model)?.pose);
    if(owner.pending?.model)visit(ownedArchive(owner.pending.model)?.pose);
    const templates=new Set();for(const shape of owner.addressTemplates.values())for(const pair of shape.values()){templates.add(pair.read);templates.add(pair.write);}
    return [...buffers].reduce((sum,buffer)=>sum+buffer.byteLength,0)+[...templates].reduce((sum,template)=>sum+V.wordScopeAddressBytes(template),0);
}
export async function cloneModelAsync(m,{shouldCancel}={}){
    return (await cloneAdmittedModel(m,shouldCancel)).model;
}
export async function admitModelAsync(m,{shouldCancel}={}){
    const admitted=await cloneAdmittedModel(m,shouldCancel);need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');
    return {model:admitted.model,description:describePrimary(admitted.model,admitted.primary)};
}
export async function admitOwnedSnapshotAsync(handle,m,opts={}){
    const owner=executionOwner(handle,null);
    if(owner.role==='causal')return admitOwnedCausalSnapshot(owner,m,opts);
    const checked=options(opts);need(!owner.busy,'GEOMETRIC_OWNED_EXECUTION_BUSY');
    const cancel=checked.shouldCancel,o={...checked,shouldCancel:()=>owner.closed||cancel?.()},context=operation(o);owner.busy=true;
    try{
        context.check();const witness=ownedArchive(owner.model);
        const admitted=await cloneAdmittedModel(m,o.shouldCancel,{witness,check:()=>context.check()});context.check();
        return {model:admitted.model,description:describePrimary(admitted.model,admitted.primary)};
    }finally{owner.busy=false;}
}
function describeOwnedCausalSnapshot(owner,m){
    // This is a report cache, never an executable decoded parameter mirror.
    // The bound delta below proves every primary/archive byte unchanged.
    const description=structuredClone(owner.causalReport),tensor=tensorAPI(m.tensor).stats(m.tensor),
        map=CausalLanguage.layout(languageConfig(m)),geometryBytes=description.geometryBytes-description.tensor.coordinateBytes+tensor.coordinateBytes;
    description.geometryBytes=geometryBytes;description.modelBytes=geometryBytes;description.tensor=tensor;
    description.language={...description.language,...cloneLanguage(m.language),parameterCount:map.parameterCount,trained:m.language.steps>0,
        ...(Object.hasOwn(m.language,'factorRank')?{factorParameterCount:map.factorParameterCount,effectiveParameterCount:map.effectiveParameterCount}: {})};
    if(m.sharedFeatures)description.sharedNetwork=sharedNetworkReport(m,ownedArchive(owner.model).pose);
    return description;
}
async function admitOwnedCausalSnapshot(owner,original,opts){
    need(!owner.busy,'GEOMETRIC_OWNED_EXECUTION_BUSY');owner.busy=true;
    try{
        // Own every caller buffer before its cancellation/clock callbacks.
        // This capture grants no admission: all candidate structure and bytes
        // are checked below against the opaque, fully admitted source owner.
        const model=structuredClone(original),checked=options(opts),cancel=checked.shouldCancel,
            growth=opts.growth===undefined?null:structuredClone(opts.growth),activatedGrowthOutputs=opts.activatedGrowthOutputs,
            trialSteps=Object.hasOwn(opts,'trialSteps')?opts.trialSteps:1,
            o={...checked,shouldCancel:()=>owner.closed||cancel?.()},context=operation(o);
        integer(trialSteps,1,4,'GEOMETRIC_CAUSAL_TRIAL_STEPS_INVALID');
        context.check();need(owner.role==='causal'&&ownedArchive(owner.model)?.owner===owner,'GEOMETRIC_OWNED_STATE_INVALID');
        await assertCausalWorkDelta(owner.model,model,{growth,activatedGrowthOutputs,trialSteps,factorMask:checked.factorMask,
            shouldCancel:()=>{context.check();return false;}},owner);
        context.check();return {model,description:describeOwnedCausalSnapshot(owner,model)};
    }finally{owner.busy=false;}
}
async function cloneAdmittedModel(m,shouldCancel,{witness=null,check:checkBudget}={}){
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    const check=()=>{need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');checkBudget?.();};check();
    // Own the small primary geometry and metadata before the first yield.
    // Paged.cloneMemoryAsync likewise owns every page and the pose at entry,
    // then performs the same strict observation in cooperative chunks.
    shape(m);const source=read(m,false,true,false);checkWords(m,source.words);
    const files=m.files,snapshot={...m,...cloneShared(m),vocab:[...m.vocab],scene:S.cloneScene(m.scene),...(m.language?{language:cloneLanguage(m.language)}:{}),...(m.machine?{machine:{...m.machine}}:{})};
    // Archive/guest admission can yield before the tensor observer starts, so
    // those models need an early owned capture. With no intervening admission
    // the matrix observer itself owns the pages synchronously at entry: avoid
    // making and discarding a second complete copy of those same coordinates.
    const directTensor=!guest(m)&&!files,
        tensor=m.tensor?(witness?structuredClone(m.tensor):{...m.tensor,memory:directTensor?m.tensor.memory:Paged.cloneMemory(m.tensor.memory,{admitted:true})}):null;
    if(guest(m))snapshot.memory=await Paged.cloneMemoryAsync(m.memory,{pose:source.snapshot.pose,shouldCancel});
    if(files){
        // A transport witness owns a different protected source. It can only
        // certify exact unchanged archive bits and observed pose. Returned
        // buffers remain independent, including on this fast admission path.
        const captured=witness?Paged.cloneMemory(files,{admitted:true}):files,
            unchanged=witness&&sameArchiveBytes(captured,witness.owner.files)
                &&sameFloatBytes(witness.pose.centers,source.snapshot.pose.centers)&&sameFloatBytes(witness.pose.frames,source.snapshot.pose.frames);
        if(unchanged){
            snapshot.files=captured;
            // The independently owned result is still admitted across a real
            // cancellable task boundary, without decoding certified pages.
            const task=Paged.createCooperativeTask();
            try{await task.yield();check();}finally{task.close();}
        }
        else{
            snapshot.files=await Paged.cloneMemoryAsync(captured,{pose:source.snapshot.pose,shouldCancel:()=>{check();return false;}});
            if(snapshot.files.pages.length)need(fileHeader(snapshot.files,source.snapshot.pose),'GEOMETRIC_FILES_HEADER_INVALID');
        }
    }
    if(tensor){
        // A private owner may certify only identical, already observed packed
        // bytes under the identical pose. Its archive witness can outlive a
        // decoder update, so neither object identity nor matching dimensions
        // alone grants tensor admission. The incoming copy above precedes
        // every await; changed/bound tensors keep the complete old observer.
        const unchanged=witness&&!factorLearning(snapshot)&&sameTensorBytes(tensor,witness.owner.model.tensor)
            &&sameFloatBytes(witness.pose.centers,source.snapshot.pose.centers)&&sameFloatBytes(witness.pose.frames,source.snapshot.pose.frames);
        if(unchanged){snapshot.tensor=tensor;const task=Paged.createCooperativeTask();
            try{await task.yield();check();}finally{task.close();}}
        else{
        // Factorized's observer already defers its pre-capture callback. The
        // dense observer forwards Paged's first synchronous entry check; the
        // outer check above covers that interval. Let it capture pages before
        // invoking user code again, retaining every later cooperative check.
        let entryCheck=directTensor&&tensor.schema===Tensor.MATRIX_SCHEMA;
        snapshot.tensor=await tensorAPI(tensor).cloneMatrixAsync(tensor,{pose:source.snapshot.pose,shouldCancel:()=>{
            if(entryCheck){entryCheck=false;return false;}check();return false;
        }});
        }
    }
    checkInactiveBinding(snapshot,source.snapshot.pose);
    check();return {model:snapshot,primary:source};
}
function random(state){state.value=(state.value+0x6d2b79f5)>>>0;let x=Math.imul(state.value^(state.value>>>15),1|state.value);x^=x+Math.imul(x^(x>>>7),61|x);return ((x^(x>>>14))>>>0)/4294967296;}
function template(scene,isVolume=true){
    S.validateScene(scene);need(!scene.roles,'GEOMETRIC_SCENE_ROLES_FORBIDDEN');const out=S.cloneScene(scene),g=out.geometry;
    g.pointSpin.fill(0);
    if(isVolume){g.localPositions=V.createLocalPositions(g);return out;}
    // Address-specific phase origins spread logical zero through 360 degrees.
    // Unused addresses receive the same codebook. Radius/height are fixed
    // carrier layout, not extra learned storage or decorative animation.
    for(let id=0;id<g.count;id++){
        const slot=(id%g.pointsPerCloud)*g.clouds+Math.floor(id/g.pointsPerCloud),angle=phaseOffset(slot)*2*Math.PI/MODULUS;
        const radius=.25+.6*((Math.imul(slot+1,2654435761)>>>0)/4294967296);
        const height=(2*((Math.imul(slot+1,1597334677)>>>0)/4294967296)-1)*Math.sqrt(.95*.95-radius*radius);
        g.localPositions[id*3]=radius*Math.cos(angle);g.localPositions[id*3+1]=radius*Math.sin(angle);g.localPositions[id*3+2]=height;
    }
    return out;
}
function create(scene,vocab,{hidden=16,seed=20261204,context=CONTEXT}={},legacy=false){
    vocabCheck(vocab);integer(seed,0,0xffffffff,'GEOMETRIC_SEED_INVALID');requiredCells(hidden,vocab.length,null,context);
    if(legacy)need(context===CONTEXT&&hidden<=64,'GEOMETRIC_MODEL_SCHEMA_INVALID');
    need(scene?.geometry?.count>=(legacy?requiredCells(hidden,vocab.length,null,context):requiredPoints(hidden,vocab.length,null,context)),'GEOMETRIC_CAPACITY_EXCEEDED');
    const m={schema:legacy?LEGACY_MODEL_SCHEMA:MODEL_SCHEMA,vocab:[...vocab],context,hidden,bits:BITS,scale:SCALE,...(legacy?{}:{axisBits:12}),scene:template(scene,!legacy)},words=new Uint32Array(layout(m).requiredCells),r={value:seed};
    for(const name of ['inputW','outputW']){const values=segment(m,words,name);for(let i=0;i<values.length;i++)values[i]=word((random(r)-.5)*(name==='inputW'?.8:.5/Math.sqrt(hidden)));}
    segment(m,words,'target')[0]=65535;putCounter(m,words,'seed',seed);putCounter(m,words,'rng',r.value);
    write(m,words);return validateModel(m);
}
export function createModel(scene,vocab,opts={}){return create(scene,vocab,opts,false);}
export function createLegacyModel(scene,vocab,opts={}){return create(scene,vocab,opts,true);}
// One addressed matrix belongs to this machine/checkpoint. Logical shape is
// independent of the renderer's points and of the existing learner topology.
// Reserving cells does not count them as learned parameters or executed work.
export function attachTensor(original,{rows=12000,columns=12000,cloud=0,rank}={}){
    validateModel(original);need(volume(original)&&original.scene.geometry.clouds===9,'GEOMETRIC_TENSOR_MODEL_INVALID');
    const tensor=rank===undefined?Tensor.createMatrix({rows,columns,cloud}):FactorizedTensor.createMatrix({rows,columns,cloud,rank});
    if(original.tensor){need(original.tensor.schema===tensor.schema&&original.tensor.rank===tensor.rank&&original.tensor.rows===rows&&original.tensor.columns===columns
        &&original.tensor.memory.fixedCloud===cloud,'GEOMETRIC_TENSOR_REPLACEMENT_FORBIDDEN');return cloneModel(original);}
    const model=cloneUnchecked(original);model.tensor=tensor;return validateModel(model);
}
export function attachFactorizedTensor(original,options={}){
    return attachTensor(original,{rows:65536,columns:65536,rank:128,...options});
}
// The decoder owns one contiguous range of this machine's existing tensor.
// Temporary decoded operands/gradients exist only inside a bounded call.
function languageOptions(opts){
    const budgetMs=opts.budgetMs??15000,shouldCancel=opts.shouldCancel;
    need(Number.isFinite(budgetMs)&&budgetMs>=0&&budgetMs<=3600000,'GEOMETRIC_LANGUAGE_BUDGET_INVALID');
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    need(opts.onGeometryPhase===undefined||typeof opts.onGeometryPhase==='function','GEOMETRIC_CALLBACK_INVALID');
    need(opts.shouldPublishGeometry===undefined||typeof opts.shouldPublishGeometry==='function','GEOMETRIC_CALLBACK_INVALID');
    const geometryHz=opts.geometryHz??60;need(Number.isFinite(geometryHz)&&geometryHz>=1&&geometryHz<=120,'GEOMETRIC_GEOMETRY_RATE_INVALID');
    const began=clock(),task=Paged.createCooperativeTask();let last=began;
    const check=()=>{need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');
        need(!budgetMs||clock()-began<budgetMs,'GEOMETRIC_LANGUAGE_BUDGET');};
    return {began,check,geometryHz,nextGeometryTime:0,virtualTransitions:0,remaining:()=>budgetMs?Math.max(.001,budgetMs-(clock()-began)):0,
        async tick(){check();if(clock()-last>=4){await task.yield();last=clock();check();}},close:()=>task.close()};
}
function causalRegisters(m,op,opts,{scoring=false,scoringLabel=null}={}){
    const count=CausalLanguage.layout(languageConfig(m)).parameterCount,base=op.virtualTransitions;let closed=false;
    const owner=ownedArchive(m)?.owner,memory=m.tensor.memory,
        privateDraft=owner?.role==='causal'&&owner.busy&&!owner.closed&&m!==owner.model&&memory!==owner.model?.tensor.memory,
        revoke=()=>{if(privateDraft){ownedCausalRegisterMemories.delete(memory);owner.registerMemories.delete(memory);}};
    if(privateDraft){need(!ownedCausalRegisterMemories.has(memory),'GEOMETRIC_OWNED_STATE_INVALID');
        ownedCausalRegisterMemories.add(memory);owner.registerMemories.add(memory);}
    let bridge;
    try{bridge=createRegisterBridge({memory,pose:observeGeometry(m.scene.geometry,m.scene.time).pose,
        weightOffset:m.language.offset,weightCount:count,maxBytes:16*1024*1024,maxCacheBytes:1024*1024,routeScratch:true,
        shouldCancel:()=>{op.check();return false;},
        shouldPublishPhase:()=>{
            op.check();const time=clock();if(!opts.onGeometryPhase||time<op.nextGeometryTime)return false;
            if(opts.shouldPublishGeometry){const allowed=opts.shouldPublishGeometry();need(typeof allowed==='boolean','GEOMETRIC_GEOMETRY_GATE_INVALID');if(!allowed)return false;}
            return true;
        },
        onPhase:event=>{
            op.check();op.virtualTransitions=base+event.phaseCount;const time=clock();
            const scene=S.cloneScene(m.scene);op.check();
            opts.onGeometryPhase({source:'geometric-registers',phase:event.phase,scene,time:scene.time,verified:true,
                scoring,scoringLabel,hidden:m.hidden,updates:0,aiSteps:m.language.steps,
                transitions:op.virtualTransitions,virtualTransitions:op.virtualTransitions,
                registerSample:event.registerSample,registerBytes:event.registerBytes,registerCacheBytes:bridge.stats().cacheBytes,
                observedScalars:event.observedScalars});
            op.check();op.nextGeometryTime=time+1000/op.geometryHz;
        }});}catch(error){revoke();throw error;}
    return Object.freeze({transition:bridge.transition,weights:bridge.weights,stats:bridge.stats,
        beginScope:bridge.beginScope,endScope:bridge.endScope,
        close(){if(closed)return false;closed=true;revoke();op.virtualTransitions=base+bridge.stats().phaseCount;return bridge.close();}});
}
function executableLanguage(m){
    need(m.language,'GEOMETRIC_LANGUAGE_REQUIRED');const c=languageConfig(m),count=CausalLanguage.layout(c).parameterCount;
    need(count<=CausalLanguage.MAX_EXECUTION_PARAMETERS,'GEOMETRIC_LANGUAGE_EXECUTION_LIMIT');return {c,count};
}
async function languageRead(m,op){
    const {count}=executableLanguage(m),out=new Int16Array(count),h=Paged.prepareMemory(m.tensor.memory,
        observeGeometry(m.scene.geometry,m.scene.time).pose,{admitted:true});
    try{for(let first=0;first<count;first+=1024){op.check();const n=Math.min(1024,count-first),
        address=2*(m.language.offset+first),skip=(address%4)/2,
        words=Paged.read32Range(h,address-skip*2,Math.ceil((skip+n)/2));
        for(let i=0;i<n;i++)out[first+i]=(words[(skip+i)>>>1]>>>(((skip+i)&1)*16))&65535;
        await op.tick();}return out;
    }finally{Paged.releaseMemory(h);}
}
// Capture the published model only. Training owns a different draft and may
// publish it while the reader yields. Never transfer live memory to a worker.
export async function contextSnapshot(m,check,poseOnly=false){
    check();
    const pose=observeGeometry(m.scene.geometry,m.scene.time).pose;
    if(poseOnly||!m.language)return {pose,neural:null};
    const {c,count}=executableLanguage(m);
    const first=2*m.language.offset,end=first+2*count,memory=m.tensor.memory;
    const pages=memory.pages.filter(({index})=>index*Paged.PAGE_BYTES<end&&(index+1)*Paged.PAGE_BYTES>first);
    const snapshot={language:{...m.language},scene:m.scene,
        tensor:{memory:Paged.cloneMemory({...memory,pages},{admitted:true})}};
    const weights=await languageRead(snapshot,{check,tick:()=>Promise.resolve()});
    return {pose,neural:{config:c,weights,steps:snapshot.language.steps}};
}
async function languageWrite(m,weights,op){
    const {count}=executableLanguage(m);need(weights instanceof Int16Array&&weights.length===count,'GEOMETRIC_LANGUAGE_WEIGHTS_INVALID');
    const h=Paged.prepareMemory(m.tensor.memory,observeGeometry(m.scene.geometry,m.scene.time).pose,{admitted:true});
    try{for(let first=0;first<count;first+=1024){const n=Math.min(1024,count-first);let at=first,address=2*(m.language.offset+first),remaining=n;
        // Partial words preserve the fresh adjacent coefficient. No callback
        // or yield can intervene between that read and its one-cell commit.
        if(address%4){op.check();const previous=Paged.read32(h,address-2);
            Paged.write32Range(h,address-2,Uint32Array.of(((previous&65535)|((weights[at]&65535)<<16))>>>0));
            at++;address+=2;remaining--;}
        const cells=Math.floor(remaining/2);
        if(cells){const values=new Uint32Array(cells);
            for(let i=0;i<cells;i++)values[i]=((weights[at+2*i]&65535)|((weights[at+2*i+1]&65535)<<16))>>>0;
            Paged.write32Range(h,address,values,{shouldCancel:()=>{op.check();return false;}});
            at+=cells*2;address+=cells*4;remaining-=cells*2;}
        if(remaining){op.check();const previous=Paged.read32(h,address);
            Paged.write32Range(h,address,Uint32Array.of(((previous&0xffff0000)|(weights[at]&65535))>>>0));}
        await op.tick();}
    }finally{Paged.releaseMemory(h);}
}
export async function enableCausalLanguageAsync(original,settings={},opts={}){
    const requested={...settings},c=CausalLanguage.config(Object.fromEntries(Object.entries(requested).filter(([key])=>key!=='seed'))),
        count=CausalLanguage.layout(c).parameterCount,seed=requested.seed??20261206;
    need(count<=CausalLanguage.MAX_EXECUTION_PARAMETERS,'GEOMETRIC_LANGUAGE_EXECUTION_LIMIT');integer(seed,0,0xffffffff,'GEOMETRIC_SEED_INVALID');
    const op=languageOptions(opts);
    try{const m=await cloneModelAsync(original,{shouldCancel:()=>{op.check();return false;}});op.check();
        if(m.language)return {status:'PASS',model:m,parameterCount:CausalLanguage.layout(languageConfig(m)).parameterCount,alreadyEnabled:true};
        need(volume(m)&&m.scene.geometry.clouds===9,'GEOMETRIC_LANGUAGE_INVALID');
        if(!m.tensor)m.tensor=Tensor.createMatrix({rows:12000,columns:12000,cloud:0});
        const offset=m.tensor.schema===FactorizedTensor.MATRIX_SCHEMA?64*m.tensor.rank:0;
        m.language={schema:CAUSAL_LANGUAGE_SCHEMA,...c,offset,seed,steps:0};languageShape(m);
        const previous=await languageRead(m,op);need(previous.every(value=>value===0),'GEOMETRIC_LANGUAGE_REGION_OCCUPIED');
        const weights=CausalLanguage.initialize(c,seed);op.check();await languageWrite(m,weights,op);
        const admitted=await cloneModelAsync(m,{shouldCancel:()=>{op.check();return false;}});
        return {status:'PASS',model:admitted,parameterCount:count,alreadyEnabled:false,cpuMs:clock()-op.began};
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',model:null};throw error;}
    finally{op.close();}
}
export async function enableSharedFeaturesAsync(original,opts={}){
    need(opts&&typeof opts==='object'&&!Array.isArray(opts),'GEOMETRIC_OPTIONS_INVALID');
    const op=languageOptions(opts);
    try{
        const m=await cloneModelAsync(original,{shouldCancel:()=>{op.check();return false;}});op.check();
        need(m.language&&m.tensor?.schema===FactorizedTensor.MATRIX_SCHEMA,'GEOMETRIC_SHARED_FEATURES_INVALID');
        if(m.sharedFeatures)return {status:'PASS',model:m,alreadyEnabled:true,adapterParameters:2*m.sharedFeatures.width};
        const sharedFeatures={schema:SHARED_FEATURES_SCHEMA,offset:(m.tensor.rows+32)*m.tensor.rank,width:m.language.width};
        m.sharedFeatures=sharedFeatures;sharedFeaturesShape(m);
        const pose=observeGeometry(m.scene.geometry,m.scene.time).pose,h=Paged.prepareMemory(m.tensor.memory,pose,{admitted:true});
        try{need(Paged.read16Batch(h,Uint32Array.from({length:2*sharedFeatures.width},(_,i)=>2*(sharedFeatures.offset+i))).every(value=>value===0),'GEOMETRIC_SHARED_FEATURES_OCCUPIED');}
        finally{Paged.releaseMemory(h);}
        op.check();return {status:'PASS',model:m,alreadyEnabled:false,adapterParameters:2*sharedFeatures.width};
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',model:null,alreadyEnabled:false};throw error;}
    finally{op.close();}
}
// Repack only a decoder-owned dense bank. The generated matrix remains a
// compact factor structure in the same cloud; its extent is not a trained
// parameter count. No occupied general-matrix coefficient may be discarded.
export async function upgradeCausalTensorAsync(original,settings={},opts={}){
    need(settings&&typeof settings==='object'&&!Array.isArray(settings)
        &&Object.keys(settings).every(key=>['rows','columns','rank'].includes(key)),'GEOMETRIC_TENSOR_UPGRADE_OPTIONS_INVALID');
    const requested={rows:settings.rows??4194304,columns:settings.columns??4194304,rank:settings.rank??2},op=languageOptions(opts);
    try{
        const m=await cloneModelAsync(original,{shouldCancel:()=>{op.check();return false;}}),{count}=executableLanguage(m),
            target=FactorizedTensor.createMatrix({...requested,cloud:m.tensor.memory.fixedCloud}),
            beforeCoordinateBytes=Paged.stats(m.tensor.memory).coordinateBytes,offset=64*target.rank;
        op.check();
        need(target.columns>=target.rank&&offset+count<=target.rows*target.rank,'GEOMETRIC_LANGUAGE_OVERLAP');
        const receipt=(model,alreadyEnabled)=>{const stats=FactorizedTensor.stats(model.tensor);return {
            status:'PASS',model,alreadyEnabled,parameterCount:count,generatedEntries:stats.logicalWeights,
            independentFactorWeights:stats.independentFactorWeights,beforeCoordinateBytes,afterCoordinateBytes:stats.coordinateBytes,
            scope:'Actual coordinate-page bytes for this tensor only; generated entries are not independent trained parameters.',cpuMs:clock()-op.began};};
        if(m.tensor.schema===FactorizedTensor.MATRIX_SCHEMA)return receipt(m,true);
        need(m.tensor.schema===Tensor.MATRIX_SCHEMA&&!factorLearning(m),'GEOMETRIC_TENSOR_UPGRADE_INVALID');
        const weights=await languageRead(m,op),first=m.language.offset,last=first+count,
            pose=observeGeometry(m.scene.geometry,m.scene.time).pose,h=Paged.prepareMemory(m.tensor.memory,pose,{admitted:true});
        try{
            for(const page of m.tensor.memory.pages){
                const firstWord=page.index*Paged.WORDS_PER_PAGE,words=Math.min(Paged.WORDS_PER_PAGE,m.tensor.memory.byteLength/4-firstWord);
                for(let at=0;at<words;at+=256){op.check();const n=Math.min(256,words-at),values=Paged.read32Range(h,(firstWord+at)*4,n);
                    for(let i=0;i<n;i++){
                        const half=(firstWord+at+i)*2,value=values[i];
                        if(half<first||half>=last)need((value&65535)===0,'GEOMETRIC_TENSOR_REGION_OCCUPIED');
                        if(half+1<first||half+1>=last)need((value>>>16)===0,'GEOMETRIC_TENSOR_REGION_OCCUPIED');
                    }
                    await op.tick();
                }
            }
        }finally{Paged.releaseMemory(h);}
        m.tensor=target;m.language={...m.language,offset};languageShape(m);
        await languageWrite(m,weights,op);
        const basis=Paged.prepareMemory(m.tensor.memory,pose,{admitted:true}),right=m.tensor.rows*m.tensor.rank;
        try{
            // These bounded basis rows make W[row,k] expose the actual left
            // factor at scale1024, without constructing a dense generated W.
            for(let column=0;column<m.tensor.rank;column++){
                op.check();const addresses=Uint32Array.from({length:m.tensor.rank},(_,k)=>2*(right+column*m.tensor.rank+k)),
                    values=new Uint16Array(m.tensor.rank);values[column]=SCALE;
                Paged.write16Batch(basis,addresses,values,{shouldCancel:()=>{op.check();return false;}});await op.tick();
            }
        }finally{Paged.releaseMemory(basis);}
        const admitted=await cloneModelAsync(m,{shouldCancel:()=>{op.check();return false;}});op.check();
        return receipt(admitted,false);
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',model:null,alreadyEnabled:false};throw error;}
    finally{op.close();}
}
// Activate actual per-projection factors in the decoder. This is separate
// from reserving a large generated tensor extent: both sides of each bounded
// attention/FFN projection are consumed and trained by the causal kernel.
// Identity-side conversion keeps the existing network's function and state.
export async function activateCausalFactorsAsync(original,settings={},opts={}){
    need(settings&&typeof settings==='object'&&!Array.isArray(settings)
        &&Object.keys(settings).every(key=>key==='rank'),'GEOMETRIC_LANGUAGE_FACTOR_OPTIONS_INVALID');
    const requested={...settings},op=languageOptions(opts);
    try{
        const m=await cloneModelAsync(original,{shouldCancel:()=>{op.check();return false;}}),{c,count}=executableLanguage(m);
        const receipt=(model,alreadyEnabled)=>{const map=CausalLanguage.layout(languageConfig(model));return {
            status:'PASS',model,alreadyEnabled,beforeParameters:count,afterParameters:map.parameterCount,
            factorRank:model.language.factorRank,parameterCount:map.parameterCount,
            factorParameterCount:map.factorParameterCount,effectiveParameterCount:map.effectiveParameterCount,
            cpuMs:clock()-op.began};};
        if(Object.hasOwn(c,'factorRank')){
            need(requested.rank===undefined||requested.rank===c.factorRank,'GEOMETRIC_LANGUAGE_FACTOR_RANK_CHANGED');
            return receipt(m,true);
        }
        const nextConfig=CausalLanguage.config({...c,factorRank:requested.rank??c.width}),nextMap=CausalLanguage.layout(nextConfig),
            capacity=m.tensor.schema===FactorizedTensor.MATRIX_SCHEMA?m.tensor.rows*m.tensor.rank:m.tensor.rows*m.tensor.columns;
        need(nextMap.parameterCount<=CausalLanguage.MAX_EXECUTION_PARAMETERS&&m.language.offset+nextMap.parameterCount<=capacity,
            'GEOMETRIC_LANGUAGE_FACTOR_CAPACITY');
        const weights=await languageRead(m,op),converted=await CausalLanguage.factorizeAsync(c,weights,
            {rank:requested.rank??c.width,budgetMs:op.remaining(),shouldCancel:()=>{op.check();return false;}});
        if(converted.status!=='PASS')return {status:converted.status,model:null,alreadyEnabled:false};
        const nextCount=converted.afterParameters;
        need(nextCount===nextMap.parameterCount,'GEOMETRIC_LANGUAGE_FACTOR_INVALID');
        m.language={...m.language,...converted.config};languageShape(m);
        // The new coefficient map may reuse its old owned span, but cannot
        // consume an occupied halfword belonging to another matrix/operator.
        const h=Paged.prepareMemory(m.tensor.memory,observeGeometry(m.scene.geometry,m.scene.time).pose,{admitted:true});
        try{for(let first=count;first<nextCount;first+=1024){op.check();const n=Math.min(1024,nextCount-first),
            addresses=Uint32Array.from({length:n},(_,i)=>2*(m.language.offset+first+i));
            need(Paged.read16Batch(h,addresses).every(value=>value===0),'GEOMETRIC_LANGUAGE_FACTOR_OCCUPIED');await op.tick();}
        }finally{Paged.releaseMemory(h);}
        await languageWrite(m,converted.weights,op);
        const admitted=await finishCausalOwnedAsync(m,op);op.check();return receipt(admitted,false);
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',model:null,alreadyEnabled:false};throw error;}
    finally{op.close();}
}
function languageText(text){need(typeof text==='string'&&text.length<=8192,'GEOMETRIC_LANGUAGE_TEXT_INVALID');
    const bytes=new TextEncoder().encode(text);need(bytes.length>0&&bytes.length<=8192,'GEOMETRIC_LANGUAGE_TEXT_INVALID');return bytes;}
function languageWindow(m,bytes,round=m.language.steps){
    const start=(round*Math.min(m.language.context-1,16))%bytes.length,end=Math.min(bytes.length,start+m.language.context-1),
        ids=[CausalLanguage.BOS,...bytes.subarray(start,end)];
    if(ids.length<m.language.context&&end===bytes.length)ids.push(CausalLanguage.EOS);return Uint16Array.from(ids);
}
async function languageLoss(c,weights,tokens,opts){
    const result=await CausalLanguage.forwardAsync(c,weights,tokens.subarray(0,tokens.length-1),opts);
    if(result.status==='BUDGET')throw new Error('GEOMETRIC_LANGUAGE_BUDGET');
    let loss=0;for(let t=0;t<tokens.length-1;t++){let max=-Infinity;
        for(let v=0;v<CausalLanguage.VOCABULARY;v++)max=Math.max(max,result.logits[t*CausalLanguage.VOCABULARY+v]);
        let sum=0;for(let v=0;v<CausalLanguage.VOCABULARY;v++)sum+=Math.exp(result.logits[t*CausalLanguage.VOCABULARY+v]-max);
        loss+=Math.log(sum)+max-result.logits[t*CausalLanguage.VOCABULARY+tokens[t+1]];}
    return loss/(tokens.length-1);
}
export async function trainCausalLanguageAsync(original,text,opts={}){
    const input=languageText(text),steps=opts.steps??1,rate=opts.learningRate??.1,sampleRound=opts.sampleRound;
    need(sampleRound===undefined||Number.isSafeInteger(sampleRound)&&sampleRound>=0&&sampleRound<=0xffffffff,'GEOMETRIC_LANGUAGE_SAMPLE_INVALID');
    integer(steps,1,8,'GEOMETRIC_LANGUAGE_STEPS_INVALID');need(Number.isFinite(rate)&&rate>0&&rate<=1,'GEOMETRIC_LANGUAGE_RATE_INVALID');
    const op=languageOptions(opts);let registers=null;
    try{const m=await cloneModelAsync(original,{shouldCancel:()=>{op.check();return false;}}),{c}=executableLanguage(m);
        const anchor=languageWindow(m,input,sampleRound??m.language.steps);let beforeLoss=null,afterLoss=null,gradNorm=null;
        for(let step=0;step<steps;step++){
            need(m.language.steps<MAX_COUNTER,'GEOMETRIC_COUNTER_OVERFLOW');op.check();
            const weights=await languageRead(m,op),tokens=languageWindow(m,input,sampleRound===undefined?m.language.steps:sampleRound+step);
            registers=causalRegisters(m,op,opts);
            const result=await CausalLanguage.trainStepAsync(c,weights,tokens,{learningRate:rate,budgetMs:op.remaining(),shouldCancel:()=>{op.check();return false;},geometryBridge:registers});
            if(result.status==='BUDGET')throw new Error('GEOMETRIC_LANGUAGE_BUDGET');
            if(beforeLoss===null)beforeLoss=result.loss;gradNorm=result.gradNorm;
            registers.close();registers=null;
            await languageWrite(m,result.weights,op);m.language.steps++;
            if(step===steps-1){registers=causalRegisters(m,op,opts,{scoring:true,scoringLabel:'after'});
                afterLoss=await languageLoss(c,result.weights,anchor,{budgetMs:op.remaining(),shouldCancel:()=>{op.check();return false;},geometryBridge:registers});
                registers.close();registers=null;}
        }
        const admitted=await cloneModelAsync(m,{shouldCancel:()=>{op.check();return false;}});
        return {status:'PASS',model:admitted,updates:steps,beforeLoss,afterLoss,gradNorm,virtualTransitions:op.virtualTransitions,cpuMs:clock()-op.began};
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',model:null,updates:0};throw error;}
    finally{registers?.close();op.close();}
}
const knowledgeGroups=Object.freeze(['language','arithmetic','logic','geometry','science','state','replay']);
function knowledgeRows(examples,c,ownedExamples=null){
    need(Array.isArray(examples)&&examples.length>=1&&examples.length<=32,'GEOMETRIC_KNOWLEDGE_EXAMPLES_INVALID');
    return examples.map(value=>{
        need(value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join('|')==='group|input|target','GEOMETRIC_KNOWLEDGE_EXAMPLE_INVALID');
        const {group,input,target}=value;
        need(knowledgeGroups.includes(group)&&typeof input==='string'&&input.length<=8192
            &&typeof target==='string'&&target.length>0&&target.length<=256,'GEOMETRIC_KNOWLEDGE_EXAMPLE_INVALID');
        const prefix=new TextEncoder().encode(input),answer=new TextEncoder().encode(target);
        need(answer.length>=1&&prefix.length+answer.length<=c.context,'GEOMETRIC_KNOWLEDGE_CONTEXT_REQUIRED');
        ownedExamples?.push({group,input,target});
        return {group,tokens:Uint16Array.from([CausalLanguage.BOS,...prefix,...answer]),targetStart:prefix.length,targetCount:answer.length};
    });
}
function knowledgeGradients(shards,examples,count){
    need(Array.isArray(shards)&&shards.length===examples.length,'GEOMETRIC_KNOWLEDGE_GRADIENTS_INVALID');
    let bytes=0;
    // Validate the entire packet before allocating its owned copies or calling
    // cancellation/geometry hooks. The caller binds this packet to its exact
    // owned source head; these checks bind each numeric row to that text row.
    const plan=shards.map((value,index)=>{
        need(value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join('|')===
            'accuracy|answerLoss|example|gradients|group|loss','GEOMETRIC_KNOWLEDGE_GRADIENTS_INVALID');
        const {gradients,loss,answerLoss,accuracy,group,example}=value,row=examples[index];
        need(example&&typeof example==='object'&&!Array.isArray(example)&&Object.keys(example).sort().join('|')==='group|input|target'
            &&example.group===row.group&&example.input===row.input&&example.target===row.target&&group===row.group,
            'GEOMETRIC_KNOWLEDGE_GRADIENT_ROW_INVALID');
        need(gradients instanceof Float64Array&&gradients.buffer instanceof ArrayBuffer&&gradients.length===count
            &&gradients.byteOffset===0&&gradients.byteLength===gradients.buffer.byteLength,
            'GEOMETRIC_KNOWLEDGE_GRADIENTS_INVALID');
        need(Number.isFinite(loss)&&loss>=0&&Number.isFinite(answerLoss)&&answerLoss>=0&&(accuracy===0||accuracy===1),
            'GEOMETRIC_KNOWLEDGE_GRADIENTS_INVALID');
        bytes+=gradients.byteLength;need(bytes<=MAX_CAUSAL_GRADIENT_BYTES,'GEOMETRIC_KNOWLEDGE_GRADIENT_BUDGET');
        return {gradients,loss,answerLoss,accuracy,group};
    });
    return plan.map(value=>{
        const gradients=new Float64Array(value.gradients.length);Float64Array.prototype.set.call(gradients,value.gradients);
        need(gradients.every(Number.isFinite),'GEOMETRIC_KNOWLEDGE_GRADIENTS_INVALID');
        return {...value,gradients};
    });
}
// Read-only enumeration shared by the existing JS rule and the native
// executor. This counts effective matrix outputs, including factor dot
// products; it does not admit a source or authorize a model replacement.
export function causalGrowthOutputCount(input,base,readCoefficient){
    const c=CausalLanguage.config(input);
    CausalLanguage.batchParameterMask(c,{gradientMask:'norm-growth',growthBase:base});
    need(typeof readCoefficient==='function','GEOMETRIC_CALLBACK_INVALID');
    const ownedBase={ffn:base.ffn,layers:base.layers};
    return iterateCausalGrowthOutputCount(c,ownedBase,index=>{
        const value=readCoefficient(index);
        need(Number.isInteger(value)&&value>=-32768&&value<=32767,'GEOMETRIC_LANGUAGE_COEFFICIENT_INVALID');return value;
    });
}
function* iterateCausalGrowthOutputCount(c,base,readCoefficient){
    const map=CausalLanguage.layout(c),ffnGrowth=c.ffn>base.ffn;let active=0,work=0;
    for(let b=0;b<map.blocks.length;b++){
        if(!ffnGrowth&&b<base.layers)continue;
        for(const part of ffnGrowth?[map.blocks[b].down]:[map.blocks[b].o,map.blocks[b].down]){
            const first=ffnGrowth?base.ffn:0,columns=part.columns-first;
            if(part.rank===undefined){
                for(let row=0;row<part.rows;row++)for(let column=first;column<part.columns;column++){
                    active+=Number(readCoefficient(part.offset+row*part.columns+column)!==0);
                    if((++work&255)===0)yield;
                }
            }else{
                // Observe each required factor once. A changed right factor
                // is not useful capacity when its actual left dot is zero.
                const left=new Int16Array(part.rows*part.rank),right=new Int16Array(columns*part.rank);
                for(let i=0;i<left.length;i++){left[i]=readCoefficient(part.leftOffset+i);if((++work&255)===0)yield;}
                for(let i=0;i<right.length;i++){right[i]=readCoefficient(part.rightOffset+first*part.rank+i);if((++work&255)===0)yield;}
                for(let row=0;row<part.rows;row++)for(let column=0;column<columns;column++){
                    let value=0;for(let k=0;k<part.rank;k++){
                        value+=left[row*part.rank+k]*right[column*part.rank+k];if((++work&4095)===0)yield;
                    }
                    // Signed16 products and the bounded rank sum are exact
                    // integers in Float64. No generated dense bank is saved.
                    active+=Number(value!==0);
                }
            }
        }
    }
    return active;
}
async function countCausalGrowthOutputs(c,weights,base,op){
    const iterator=causalGrowthOutputCount(c,base,index=>weights[index]);let next;
    do{op.check();next=iterator.next();if(!next.done)await op.tick();}while(!next.done);
    op.check();return next.value;
}
async function gradientCausalKnowledgeOwnedAsync(original,example,opts={},owner=null){
    shape(original);const {c}=executableLanguage(original),ownedExamples=[],rows=knowledgeRows([example],c,ownedExamples),op=languageOptions(opts);
    let registers=null;
    try{
        const m=await causalModelDraft(original,op,owner),weights=await languageRead(m,op);
        registers=causalRegisters(m,op,opts,{scoring:false});
        const result=await CausalLanguage.gradientBatchAsync(c,weights,rows,
            {budgetMs:op.remaining(),shouldCancel:()=>{op.check();return false;},geometryBridge:registers});
        if(result.status==='BUDGET')throw new Error('GEOMETRIC_LANGUAGE_BUDGET');
        registers.close();registers=null;
        const row=ownedExamples[0],metric=result.before.groups[row.group];
        return {status:'PASS',gradients:result.gradients,loss:result.loss,answerLoss:metric.loss,accuracy:metric.accuracy,
            group:row.group,example:row,virtualTransitions:op.virtualTransitions,cpuMs:clock()-op.began};
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',gradients:null};throw error;}
    finally{registers?.close();op.close();}
}
export async function gradientCausalKnowledgeAsync(original,example,opts={}){
    return gradientCausalKnowledgeOwnedAsync(original,example,opts);
}
async function knowledgeScore(c,weights,examples,op,geometryBridge=null){
    const groups={};
    for(const example of examples){op.check();const {tokens,targetStart,targetCount,group}=example,
        scope=geometryBridge?.beginScope?.();
        try{const result=await CausalLanguage.forwardSelectedAsync(c,weights,tokens.subarray(0,tokens.length-1),
            {targetStart,targetCount,budgetMs:op.remaining(),shouldCancel:()=>{op.check();return false;},...(geometryBridge?{geometryBridge}:{})});
        if(result.status==='BUDGET')throw new Error('GEOMETRIC_LANGUAGE_BUDGET');
        let loss=0,correct=true;
        for(let i=targetStart;i<targetStart+targetCount;i++){
            const base=(i-targetStart)*CausalLanguage.VOCABULARY,target=tokens[i+1];let max=-Infinity,best=0,sum=0;
            for(let token=0;token<CausalLanguage.VOCABULARY;token++)if(result.logits[base+token]>max){max=result.logits[base+token];best=token;}
            for(let token=0;token<CausalLanguage.VOCABULARY;token++)sum+=Math.exp(result.logits[base+token]-max);
            loss+=Math.log(sum)+max-result.logits[base+target];correct&&=best===target;
        }
        const metric=groups[group]??={loss:0,accuracy:0,examples:0};metric.loss+=loss/targetCount;metric.accuracy+=Number(correct);metric.examples++;
        }finally{if(scope!==undefined)geometryBridge.endScope(scope);}
        await op.tick();
    }
    for(const metric of Object.values(groups)){metric.loss/=metric.examples;metric.accuracy/=metric.examples;}
    const values=Object.values(groups);
    return {loss:values.reduce((sum,value)=>sum+value.loss,0)/values.length,
        accuracy:values.reduce((sum,value)=>sum+value.accuracy,0)/values.length,examples:examples.length,groups,
        scope:'Teacher-forced answer-byte loss and exact-byte accuracy; macro average over present knowledge groups.'};
}
async function scoreCausalKnowledgeOwnedAsync(original,examples,opts={},owner=null){
    shape(original);const {c}=executableLanguage(original),rows=knowledgeRows(examples,c),op=languageOptions(opts);
    let registers=null;
    try{const m=await causalModelDraft(original,op,owner),weights=await languageRead(m,op);
        registers=causalRegisters(m,op,opts,{scoring:true,scoringLabel:'knowledge'});
        const score=await knowledgeScore(languageConfig(m),weights,rows,op,registers);registers.close();registers=null;
        return {status:'PASS',...score,virtualTransitions:op.virtualTransitions,cpuMs:clock()-op.began};
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',loss:null,groups:null};throw error;}
    finally{registers?.close();op.close();}
}
export async function scoreCausalKnowledgeAsync(original,examples,opts={}){
    return scoreCausalKnowledgeOwnedAsync(original,examples,opts);
}
async function finishCausalOwnedAsync(m,op,owner=null){
    // This local model was privately cloned at operation entry. Phase hooks
    // received only scene/sample copies, and every register bridge is closed.
    // A dedicated causal worker can fully admit that same owned result without
    // another transient model copy. Main/fallback keeps cooperative cloning:
    // synchronous full-page observation must not block its renderer/input.
    const worker=typeof globalThis.DedicatedWorkerGlobalScope==='function'
        &&globalThis instanceof globalThis.DedicatedWorkerGlobalScope&&typeof globalThis.document==='undefined'
        &&globalThis.name==='gg-geometric-causal'&&typeof globalThis.postMessage==='function';
    op.check();
    if(owner){
        need(owner.role==='causal'&&!owner.closed&&ownedArchive(m)?.owner===owner,'GEOMETRIC_OWNED_STATE_INVALID');
        // The modified cells receive their full geometric admission once.
        // Subsequent snapshots only copy this private, unexposed result.
        validateModel(m);await op.tick();op.check();owner.pendingValidated=m;return m;
    }
    if(!worker)return cloneModelAsync(m,{shouldCancel:()=>{op.check();return false;}});
    validateModel(m);await op.tick();op.check();return m;
}
async function trainCausalKnowledgeOwnedAsync(original,examples,opts,shards,owner=null){
    shape(original);need(opts&&typeof opts==='object'&&!Array.isArray(opts),'GEOMETRIC_OPTIONS_INVALID');
    opts={...opts};
    const {c,count}=executableLanguage(original),ownedExamples=[],rows=knowledgeRows(examples,c,ownedExamples),rate=opts.learningRate??.1;
    const trialSteps=Object.hasOwn(opts,'trialSteps')?opts.trialSteps:1;
    integer(trialSteps,1,4,'GEOMETRIC_CAUSAL_TRIAL_STEPS_INVALID');
    need(shards===undefined||!Object.hasOwn(opts,'trialSteps'),'GEOMETRIC_CAUSAL_TRIAL_STEPS_INVALID');
    need(original.language.steps<=MAX_COUNTER-trialSteps,'GEOMETRIC_COUNTER_OVERFLOW');
    const gradientStrategy=opts.gradientStrategy,gradientMask=opts.gradientMask;
    need(gradientStrategy===undefined||['mean','domain-minnorm'].includes(gradientStrategy),'CAUSAL_BATCH_GRADIENT_STRATEGY_INVALID');
    need(gradientMask===undefined||['all','norm','norm-growth'].includes(gradientMask)
        ||CausalLanguage.isFactorMask(gradientMask,c),'CAUSAL_BATCH_GRADIENT_MASK_INVALID');
    const masked=gradientMask==='norm-growth',hasBase=Object.hasOwn(opts,'growthBase');
    need(masked===hasBase,'CAUSAL_BATCH_GROWTH_BASE_INVALID');
    let growthBase;
    if(masked){const base=opts.growthBase;
        need(base&&typeof base==='object'&&!Array.isArray(base)&&Object.keys(base).sort().join('|')==='ffn|layers'
            &&Number.isInteger(base.ffn)&&base.ffn>=8&&Number.isInteger(base.layers)&&base.layers>=1
            &&(base.ffn<c.ffn&&base.layers===c.layers||base.ffn===c.ffn&&base.layers<c.layers),'CAUSAL_BATCH_GROWTH_BASE_INVALID');
        CausalLanguage.config({...c,ffn:base.ffn,layers:base.layers});growthBase={ffn:base.ffn,layers:base.layers};}
    const validationRows=opts.validationExamples===undefined?null:knowledgeRows(opts.validationExamples,c);
    const gradients=shards===undefined?null:knowledgeGradients(shards,ownedExamples,count);
    need(Number.isFinite(rate)&&rate>0&&rate<=1,'GEOMETRIC_LANGUAGE_RATE_INVALID');const op=languageOptions(opts);let registers=null;
    try{const m=await causalModelDraft(original,op,owner);let weights=await languageRead(m,op),trained,before,unchanged;
        for(let step=0;step<trialSteps;step++){
            registers=causalRegisters(m,op,opts,{scoring:false});
            const options={learningRate:rate,budgetMs:op.remaining(),shouldCancel:()=>{op.check();return false;},geometryBridge:registers,
                ...(opts.clipNorm===undefined?{}:{clipNorm:opts.clipNorm}),
                ...(gradientStrategy===undefined?{}:{gradientStrategy}),
                ...(gradientMask===undefined?{}:{gradientMask}),...(growthBase?{growthBase}:{})};
            trained=gradients?await CausalLanguage.trainBatchFromGradientsAsync(c,weights,rows,gradients,options)
                :await CausalLanguage.trainBatchAsync(c,weights,rows,options);
            if(trained.status==='BUDGET')throw new Error('GEOMETRIC_LANGUAGE_BUDGET');
            if(step===0)before=trained.before;
            registers.close();registers=null;
            // Quantization can turn an update into exactly the same vector.
            // Its just-observed TRAIN scores then remain exact for this last
            // update, including when earlier private steps changed weights.
            unchanged=true;
            for(let first=0;first<weights.length&&unchanged;first+=1024){op.check();
                for(let i=first;i<Math.min(first+1024,weights.length);i++)if(weights[i]!==trained.weights[i]){unchanged=false;break;}
                await op.tick();}
            await languageWrite(m,trained.weights,op);m.language.steps++;
            // Each following derivative reads the newly committed geometric
            // coefficients, never a retained decoded training-weight mirror.
            if(step+1<trialSteps)weights=await languageRead(m,op);
        }
        const activatedGrowthOutputs=masked?await countCausalGrowthOutputs(c,trained.weights,growthBase,op):null;
        let after;
        if(unchanged)after={...trained.before,groups:Object.fromEntries(Object.entries(trained.before.groups).map(([name,value])=>[name,{...value}]))};
        else{
            registers=causalRegisters(m,op,opts,{scoring:true,scoringLabel:'train-after'});
            after=await knowledgeScore(c,trained.weights,rows,op,registers);registers.close();registers=null;
        }
        let validation=null;
        if(validationRows){registers=causalRegisters(m,op,opts,{scoring:true,scoringLabel:'validation-after'});
            validation=await knowledgeScore(c,trained.weights,validationRows,op,registers);registers.close();registers=null;}
        const admitted=await finishCausalOwnedAsync(m,op,owner);
        return {status:'PASS',model:admitted,updates:trialSteps,examples:rows.length,groups:trained.groups,
            beforeLoss:before.loss,afterLoss:after.loss,before,after,...(validation?{validation:{status:'PASS',...validation}}:{}),
            ...(masked?{activatedGrowthOutputs}:{}),
            gradNorm:trained.gradNorm,virtualTransitions:op.virtualTransitions,cpuMs:clock()-op.began};
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',model:null,updates:0};throw error;}
    finally{registers?.close();op.close();}
}
export async function trainCausalKnowledgeAsync(original,examples,opts={}){
    return trainCausalKnowledgeOwnedAsync(original,examples,opts,undefined);
}
export async function applyCausalKnowledgeGradientsAsync(original,examples,shards,opts={}){
    need(shards!==undefined,'GEOMETRIC_KNOWLEDGE_GRADIENTS_INVALID');
    return trainCausalKnowledgeOwnedAsync(original,examples,opts,shards);
}
export function planCausalGrowth(original,settings={},opts={}){
    need(settings&&typeof settings==='object'&&!Array.isArray(settings)
        &&Object.keys(settings).every(key=>['kind','add','seed','featureRow'].includes(key)),'GEOMETRIC_LANGUAGE_GROWTH_OPTIONS_INVALID');
    need(opts&&typeof opts==='object'&&!Array.isArray(opts)
        &&Object.keys(opts).every(key=>['maxGeometryBytes','maxEstimatedArrayBytes'].includes(key)),'GEOMETRIC_LANGUAGE_CAPACITY_OPTIONS_INVALID');
    const maxGeometryBytes=Object.hasOwn(opts,'maxGeometryBytes')?opts.maxGeometryBytes:16*1024**2,
        maxEstimatedArrayBytes=Object.hasOwn(opts,'maxEstimatedArrayBytes')?opts.maxEstimatedArrayBytes:64*1024**2;
    integer(maxGeometryBytes,1,16*1024**2,'GEOMETRIC_LANGUAGE_CAPACITY_OPTIONS_INVALID');
    integer(maxEstimatedArrayBytes,1,64*1024**2,'GEOMETRIC_LANGUAGE_CAPACITY_OPTIONS_INVALID');
    shape(original);need(original.language,'GEOMETRIC_LANGUAGE_REQUIRED');
    const c=languageConfig(original),before=CausalLanguage.layout(c),kind=settings.kind??'ffn',
        add=integer(settings.add??1,1,128,'CAUSAL_GROW_ADD_INVALID');
    need(kind==='ffn'||kind==='layer','CAUSAL_GROW_KIND_INVALID');
    integer(settings.seed??original.language.seed,0,0xffffffff,'CAUSAL_SEED_INVALID');
    if(Object.hasOwn(settings,'featureRow'))need(kind==='ffn'&&Number.isInteger(settings.featureRow)
        &&settings.featureRow>=0&&settings.featureRow<c.ffn,'GEOMETRIC_LANGUAGE_GROWTH_FEATURE_INVALID');
    const sourceGeometryBytes=S.GEOMETRY_ARRAY_FIELDS.reduce((sum,key)=>sum+original.scene.geometry[key].byteLength,0)
        +(guest(original)?Paged.stats(original.memory).coordinateBytes:0)
        +(original.files?Paged.stats(original.files).coordinateBytes:0)+Paged.stats(original.tensor.memory).coordinateBytes,
        limits={maxGeometryBytes,maxEstimatedArrayBytes,maxExecutionParameters:CausalLanguage.MAX_EXECUTION_PARAMETERS},
        receipt={status:'PASS',reason:null,candidateConfig:null,beforeParameters:before.parameterCount,afterParameters:null,
            beforeFfnUnits:c.layers*c.ffn,afterFfnUnits:null,packedCoefficientBytes:null,addedCoordinatePageBytesUpper:null,
            sourceGeometryBytes,candidateGeometryBytesUpper:null,estimatedArrayBytes:null,estimate:null,limits,
            scope:'Read-only metadata/page preflight, not model admission. Coordinate bounds apply to stored typed geometry. Array working/input bytes are a conservative planning estimate, not process RSS, JSON/JS heap, OS or GPU memory. Occupied cells, full geometry, final execution and checkpoint acknowledgement remain independently checked.'},
        unavailable=reason=>({...receipt,status:'NO_CAPACITY',reason});
    let next,beforeCapacity,nextCapacity;
    try{
        next=CausalLanguage.config({...c,[kind==='ffn'?'ffn':'layers']:c[kind==='ffn'?'ffn':'layers']+add});
        receipt.candidateConfig=next;
        const after=CausalLanguage.layout(next);receipt.afterParameters=after.parameterCount;receipt.afterFfnUnits=next.layers*next.ffn;
        receipt.packedCoefficientBytes=after.parameterCount*2;
        beforeCapacity=CausalLanguage.causalExecutionCapacity(c,c.context);
        nextCapacity=CausalLanguage.causalExecutionCapacity(next,next.context);
    }catch(error){
        if(['CAUSAL_FFN_INVALID','CAUSAL_LAYERS_INVALID','CAUSAL_PARAMETER_CAPACITY',
            'CAUSAL_EXECUTION_PARAMETER_LIMIT','CAUSAL_EXECUTION_MEMORY_LIMIT'].includes(error.message))return unavailable(error.message);
        throw error;
    }
    const capacity=original.tensor.schema===FactorizedTensor.MATRIX_SCHEMA
        ?original.tensor.rows*original.tensor.rank:original.tensor.rows*original.tensor.columns;
    if(original.language.offset+receipt.afterParameters>capacity)return unavailable('GEOMETRIC_LANGUAGE_OVERLAP');
    // Growth can reuse its own band, but never claims unrelated zero pages.
    // Count every extension page even if it is already allocated: the real
    // grow rule must still prove its occupied halfwords independently.
    receipt.addedCoordinatePageBytesUpper=Math.max(0,
        Math.ceil(2*(original.language.offset+receipt.afterParameters)/Paged.PAGE_BYTES)
        -Math.ceil(2*(original.language.offset+before.parameterCount)/Paged.PAGE_BYTES))*Paged.PAGE_BYTES;
    receipt.candidateGeometryBytesUpper=sourceGeometryBytes+receipt.addedCoordinatePageBytesUpper;
    if(sourceGeometryBytes>maxGeometryBytes||receipt.candidateGeometryBytesUpper>maxGeometryBytes)
        return unavailable('GEOMETRIC_LANGUAGE_COORDINATE_BUDGET');
    // Reserve snapshot/proof copies and the larger existing register bound.
    // The parameter envelope covers seven domain means, batch/update and
    // stage vectors, row receipts and marshal copies in either executor.
    // The cache allowance is calculated by the original execution guard.
    receipt.estimate={sourceSnapshotBytes:4*sourceGeometryBytes,
        candidateSnapshotBytes:4*receipt.candidateGeometryBytesUpper,
        registerReserveBytes:16*1024**2,registerCacheAllowanceBytes:1024**2,
        parameterWorkspaceBytes:24*Float64Array.BYTES_PER_ELEMENT*receipt.afterParameters,
        coefficientObservationBytes:2*Int16Array.BYTES_PER_ELEMENT*receipt.afterParameters,
        rowCacheAllowanceBytes:2*Float64Array.BYTES_PER_ELEMENT*Math.max(beforeCapacity.cachedScalars,nextCapacity.cachedScalars)};
    receipt.estimatedArrayBytes=Object.values(receipt.estimate).reduce((sum,value)=>sum+value,0);
    if(receipt.estimatedArrayBytes>maxEstimatedArrayBytes)
        return {...receipt,status:'WORKING_BUDGET',reason:'GEOMETRIC_LANGUAGE_ESTIMATED_ARRAY_BUDGET'};
    return receipt;
}
async function growCausalLanguageOwnedAsync(original,settings={},opts={},owner=null){
    need(settings&&typeof settings==='object'&&!Array.isArray(settings)&&Object.keys(settings).every(key=>['kind','add','seed','featureRow'].includes(key)),'GEOMETRIC_LANGUAGE_GROWTH_OPTIONS_INVALID');
    shape(original);const {c,count}=executableLanguage(original),hasFeature=Object.hasOwn(settings,'featureRow'),
        growth={kind:settings.kind??'ffn',add:settings.add??1,seed:settings.seed??original.language.seed,...(hasFeature?{featureRow:settings.featureRow}:{})};
    need(!hasFeature||growth.kind==='ffn'&&Number.isInteger(growth.featureRow)&&growth.featureRow>=0&&growth.featureRow<c.ffn,'GEOMETRIC_LANGUAGE_GROWTH_FEATURE_INVALID');
    const op=languageOptions(opts);
    try{const m=await causalModelDraft(original,op,owner),weights=await languageRead(m,op),
        grown=await CausalLanguage.growAsync(c,weights,{...growth,budgetMs:op.remaining(),shouldCancel:()=>{op.check();return false;}});
        if(grown.status==='BUDGET')throw new Error('GEOMETRIC_LANGUAGE_BUDGET');
        const newCount=grown.afterParameters;
        m.language={...m.language,...grown.config};languageShape(m);
        // The larger map can remap its own existing coefficients, but cannot
        // consume a single occupied cell beyond its previous address extent.
        const h=Paged.prepareMemory(m.tensor.memory,observeGeometry(m.scene.geometry,m.scene.time).pose,{admitted:true});
        try{for(let first=count;first<newCount;first+=1024){const n=Math.min(1024,newCount-first),addresses=Uint32Array.from({length:n},(_,i)=>2*(m.language.offset+first+i));
            need(Paged.read16Batch(h,addresses).every(value=>value===0),'GEOMETRIC_LANGUAGE_GROWTH_OCCUPIED');await op.tick();}
        }finally{Paged.releaseMemory(h);}
        await languageWrite(m,grown.weights,op);const admitted=await finishCausalOwnedAsync(m,op,owner);
        return {status:'PASS',model:admitted,beforeParameters:count,afterParameters:newCount,kind:grown.kind,add:grown.add,
            ...(hasFeature?{featureRow:growth.featureRow}:{}),cpuMs:clock()-op.began};
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',model:null};throw error;}
    finally{op.close();}
}
export async function growCausalLanguageAsync(original,settings={},opts={}){
    return growCausalLanguageOwnedAsync(original,settings,opts);
}
export async function growOwnedCausalSnapshotAsync(handle,settings={},opts={}){
    const owner=executionOwner(handle,'causal');
    need(!owner.busy&&!owner.pending,'GEOMETRIC_OWNED_EXECUTION_BUSY');
    need(opts&&typeof opts==='object'&&!Array.isArray(opts),'GEOMETRIC_OPTIONS_INVALID');
    owner.busy=true;
    try{
        // Settings and the admitted source are private before any caller
        // cancellation callback can run. This is an untrained snapshot only:
        // no result here can be settled/adopted through the execution owner.
        const requested=structuredClone(settings),cancel=opts.shouldCancel;
        need(cancel===undefined||typeof cancel==='function','GEOMETRIC_CALLBACK_INVALID');
        const checked={...opts,shouldCancel:()=>owner.closed||cancel?.()||owner.closed};
        need(!checked.shouldCancel(),'GEOMETRIC_CANCELLED');
        const grown=await growCausalLanguageOwnedAsync(owner.model,requested,checked,owner);
        need(!checked.shouldCancel(),'GEOMETRIC_CANCELLED');
        if(!grown.model)return structuredClone(grown);
        need(grown.status==='PASS'&&owner.pendingValidated===grown.model
            &&ownedArchive(grown.model)?.owner===owner,'GEOMETRIC_OWNED_STATE_INVALID');
        const model=clonePrivateExecutionModel(owner,grown.model,false);
        need(!checked.shouldCancel(),'GEOMETRIC_CANCELLED');
        return {...grown,model};
    }finally{owner.pendingValidated=null;owner.busy=false;}
}
export async function scoreCausalLanguageAsync(original,text,opts={}){
    const input=languageText(text),windows=opts.windows??4;integer(windows,1,8,'GEOMETRIC_LANGUAGE_SCORE_WINDOWS_INVALID');
    const op=languageOptions(opts);let registers=null;
    try{const m=await cloneModelAsync(original,{shouldCancel:()=>{op.check();return false;}}),{c}=executableLanguage(m),weights=await languageRead(m,op),
        seen=new Set();let sum=0,count=0,tokenCount=0;
        registers=causalRegisters(m,op,opts,{scoring:true,scoringLabel:'text'});
        for(let i=0;i<windows;i++){const tokens=languageWindow(m,input,i),key=Array.from(tokens).join(',');if(seen.has(key))continue;seen.add(key);
            sum+=await languageLoss(c,weights,tokens,{budgetMs:op.remaining(),shouldCancel:()=>{op.check();return false;},geometryBridge:registers});count++;tokenCount+=tokens.length-1;}
        registers.close();registers=null;
        return {status:'PASS',loss:sum/count,windows:count,tokens:tokenCount,virtualTransitions:op.virtualTransitions,cpuMs:clock()-op.began};
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',loss:null};throw error;}
    finally{registers?.close();op.close();}
}
async function generateCausalLanguageOwnedAsync(original,prompt,opts={},owner=null){
    need(typeof prompt==='string'&&prompt.length<=8192&&new TextEncoder().encode(prompt).length<=8192,'GEOMETRIC_LANGUAGE_TEXT_INVALID');
    const text=prompt,options={maxTokens:opts.maxTokens??32,temperature:opts.temperature??0,seed:opts.seed??1},op=languageOptions(opts);let registers=null;
    try{const m=await causalModelDraft(original,op,owner),{c}=executableLanguage(m),weights=await languageRead(m,op);
        registers=causalRegisters(m,op,opts,{scoring:false,scoringLabel:'generate'});
        const generated=await CausalLanguage.generateAsync(c,weights,text,{...options,budgetMs:op.remaining(),shouldCancel:()=>{op.check();return false;},geometryBridge:registers});
        registers.close();registers=null;return {...generated,virtualTransitions:op.virtualTransitions,cpuMs:clock()-op.began};
    }catch(error){if(error.message==='GEOMETRIC_LANGUAGE_BUDGET')return {status:'BUDGET',text:'',tokens:new Uint16Array(),generatedTokens:0};throw error;}
    finally{registers?.close();op.close();}
}
export async function generateCausalLanguageAsync(original,prompt,opts={}){
    return generateCausalLanguageOwnedAsync(original,prompt,opts);
}
export function enableFactorLearning(original){
    validateModel(original);need(volume(original)&&original.scene.geometry.clouds===9,'GEOMETRIC_TENSOR_MODEL_INVALID');
    if(factorLearning(original))return cloneModel(original);
    const model=cloneUnchecked(original),words=read(original).words;
    if(!model.tensor)model.tensor=FactorizedTensor.createMatrix();
    model.tensorBinding=TENSOR_BINDING_SCHEMA;bindingShape(model);
    const pose=observeGeometry(model.scene.geometry,model.scene.time).pose,addresses=bindingReservedAddresses(model),
        h=Paged.prepareMemory(model.tensor.memory,pose,{admitted:true});
    // The complete future MLP region has a declared purpose. Never overwrite
    // a user's general matrix data while opting this existing learner in.
    try{need(Paged.read16Batch(h,addresses).every(value=>value===0),'GEOMETRIC_TENSOR_RESERVED_NONZERO');}
    finally{Paged.releaseMemory(h);}
    write(model,words);return validateModel(model);
}
export function assertTensorLearningDelta(source,candidate,{growthWidth}={}){
    const code='GEOMETRIC_COMPUTE_TENSOR_CHANGED';shape(source);shape(candidate);
    need(factorLearning(source)&&candidate.tensorBinding===source.tensorBinding,code);
    need(candidate.context===source.context&&candidate.vocab.join('\0')===source.vocab.join('\0')
        &&(candidate.hidden===source.hidden||candidate.hidden===growthWidth),code);
    return assertPackedLearningDelta(source,candidate,new Set(bindingPlan(candidate).addresses),code);
}
export function assertSharedPrimaryLearningDelta(source,candidate,{growthWidth}={}){
    const code='GEOMETRIC_SHARED_PRIMARY_CHANGED';shape(source);shape(candidate);
    need(source.sharedFeatures&&candidate.sharedFeatures,code);
    for(const key of ['schema','context','bits','scale','axisBits','tensorBinding'])need(source[key]===candidate[key],code);
    need(source.vocab.join('\0')===candidate.vocab.join('\0')
        &&(candidate.hidden===source.hidden||candidate.hidden===growthWidth),code);
    for(const key of ['schema','offset','width'])need(source.sharedFeatures[key]===candidate.sharedFeatures[key],code);
    need(JSON.stringify(source.language)===JSON.stringify(candidate.language),code);
    const width=source.sharedFeatures.width,allowed=new Set();
    for(let i=0;i<258*width;i++)allowed.add(2*(source.language.offset+i));
    for(let i=0;i<2*width;i++)allowed.add(2*(source.sharedFeatures.offset+i));
    if(factorLearning(source))for(const address of bindingPlan(candidate).addresses)allowed.add(address);
    // Admission of the full model precedes this bounded delta check. Observe
    // both active shared bands independently; no decoded array is retained.
    sharedBank(source,observeGeometry(source.scene.geometry,source.scene.time).pose);
    sharedBank(candidate,observeGeometry(candidate.scene.geometry,candidate.scene.time).pose);
    return assertPackedLearningDelta(source,candidate,allowed,code);
}
export async function assertSharedPrimaryLearningDeltaAsync(source,candidate,{growthWidth,shouldCancel}={}){
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');
    const result=assertSharedPrimaryLearningDelta(source,candidate,{growthWidth});
    need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');return result;
}
function assertPackedLearningDelta(source,candidate,allowed,code){
    const a=source.tensor,b=candidate.tensor;
    for(const key of ['schema','rows','columns','rank','bits','scale'])need(a[key]===b[key],code);
    for(const key of ['schema','byteLength','fixedCloud'])need(a.memory[key]===b.memory[key],code);
    if(a.memory===b.memory)return true;
    const oldPages=new Map(a.memory.pages.map(page=>[page.index,page])),
        newPages=new Map(b.memory.pages.map(page=>[page.index,page])),indices=new Set([...oldPages.keys(),...newPages.keys()]),
        poseA=observeGeometry(source.scene.geometry,source.scene.time).pose,poseB=observeGeometry(candidate.scene.geometry,candidate.scene.time).pose,
        ha=Paged.prepareMemory(a.memory,poseA,{admitted:true}),hb=Paged.prepareMemory(b.memory,poseB,{admitted:true});
    try{for(const index of indices){
        const old=oldPages.get(index),next=newPages.get(index),immutable=[];
        if(!old||!next){let touched=false;for(let word=0;word<Paged.WORDS_PER_PAGE&&!touched;word++){
            const address=(index*Paged.WORDS_PER_PAGE+word)*4;if(address>=a.memory.byteLength)break;
            touched=allowed.has(address)||allowed.has(address+2);
        }need(touched,code);}
        for(let word=0;word<Paged.WORDS_PER_PAGE;word++){
            if((index*Paged.WORDS_PER_PAGE+word)*4>=a.memory.byteLength)break;
            if(old&&next&&old.cells[word]===next.cells[word])continue;
            const address=(index*Paged.WORDS_PER_PAGE+word)*4,low=allowed.has(address),high=allowed.has(address+2);
            // Salted11/11/10 cell packing has carries across bit boundaries.
            // When one half may change, compare the other half geometrically.
            if(!low&&!high&&old&&next)need(false,code);
            if(!low)immutable.push(address);if(!high)immutable.push(address+2);
        }
        if(immutable.length){const addresses=Uint32Array.from(immutable),left=Paged.read16Batch(ha,addresses),right=Paged.read16Batch(hb,addresses);
            for(let i=0;i<left.length;i++)need(left[i]===right[i],code);}
    }}finally{Paged.releaseMemory(ha);Paged.releaseMemory(hb);}
    return true;
}
// Transport binding for an independently admitted causal worker result. Both
// inputs belong to the caller's private operation; this helper does not grant
// an admission certificate to mutable public arrays. No decoded dense matrix
// or second retained model is constructed while checking sparse coordinate
// pages. Only the decoder's declared halfword range may have changed.
export async function assertCausalWorkDeltaAsync(source,candidate,opts={}){
    return assertCausalWorkDelta(source,candidate,opts);
}
async function assertCausalWorkDelta(source,candidate,{growth=null,activatedGrowthOutputs,trialSteps=1,factorMask,shouldCancel}={},owner=null){
    const code='GEOMETRIC_CAUSAL_WORK_CHANGED';
    integer(trialSteps,1,4,'GEOMETRIC_CAUSAL_TRIAL_STEPS_INVALID');
    if(growth!==null)growth=structuredClone(growth);
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    const check=()=>need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');check();
    if(owner){
        need(owner.role==='causal'&&!owner.closed&&owner.busy&&source===owner.model&&ownedArchive(source)?.owner===owner,'GEOMETRIC_OWNED_STATE_INVALID');
        need(candidate&&typeof candidate==='object'&&!Array.isArray(candidate),code);
        validateTensorMatrix(candidate.tensor,{full:false});
    }else{shape(source);shape(candidate);}
    const oldLanguage=executableLanguage(source),nextLanguage=executableLanguage(candidate),expectedConfig={...oldLanguage.c};
    const component=factorMask===undefined?null:CausalLanguage.factorComponent(oldLanguage.c,factorMask);
    need(!component||growth===null,code);
    need(source.language.steps<=MAX_COUNTER-trialSteps,code);
    need(activatedGrowthOutputs===undefined||growth!==null&&Number.isSafeInteger(activatedGrowthOutputs)&&activatedGrowthOutputs>=0,code);
    if(growth!==null){
        const hasFeature=Object.hasOwn(growth??{},'featureRow');
        need(growth&&typeof growth==='object'&&!Array.isArray(growth)
            &&Object.keys(growth).sort().join('|')===(hasFeature?'add|featureRow|kind|seed':'add|kind|seed'),code);
        need(growth.kind==='ffn'||growth.kind==='layer',code);
        integer(growth.add,1,128,code);integer(growth.seed,0,0xffffffff,code);
        if(hasFeature){need(growth.kind==='ffn',code);integer(growth.featureRow,0,oldLanguage.c.ffn-1,code);}
        const key=growth.kind==='ffn'?'ffn':'layers';expectedConfig[key]+=growth.add;
        // Keep the existing execution/configuration caps. The requested seed
        // initializes new rows; it never replaces the model's original seed.
        CausalLanguage.config(expectedConfig);
    }
    const expectedLanguage={...source.language,...expectedConfig,steps:source.language.steps+trialSteps},
        task=Paged.createCooperativeTask();let lastYield=clock(),ha=null,hb=null;
    function* equal(left,right){
        if(Object.is(left,right))return;
        need(left!==null&&right!==null&&typeof left==='object'&&typeof right==='object',code);
        if(ArrayBuffer.isView(left)||ArrayBuffer.isView(right)){
            need(ArrayBuffer.isView(left)&&ArrayBuffer.isView(right)&&Object.getPrototypeOf(left)===Object.getPrototypeOf(right)
                &&left.buffer instanceof ArrayBuffer&&right.buffer instanceof ArrayBuffer&&left.byteLength===right.byteLength,code);
            const a=new Uint8Array(left.buffer,left.byteOffset,left.byteLength),b=new Uint8Array(right.buffer,right.byteOffset,right.byteLength);
            for(let first=0;first<a.length;first+=4096){for(let i=first;i<Math.min(first+4096,a.length);i++)need(a[i]===b[i],code);yield;}
            return;
        }
        need(Array.isArray(left)===Array.isArray(right)&&(!Array.isArray(left)||left.length===right.length),code);
        const keys=Object.keys(left);need(keys.length===Object.keys(right).length&&keys.every(key=>Object.hasOwn(right,key)),code);
        for(const key of keys)yield* equal(left[key],right[key]);
    }
    async function consume(iterator){
        let next;do{check();next=iterator.next();
            if(!next.done&&clock()-lastYield>=4){await task.yield();lastYield=clock();check();}
        }while(!next.done);check();return next.value;
    }
    const without=(value,excluded)=>Object.fromEntries(Object.entries(value).filter(([key])=>!excluded.includes(key)));
    try{
        await consume(equal(candidate.language,expectedLanguage));
        need(nextLanguage.count>=oldLanguage.count&&nextLanguage.count===CausalLanguage.layout(expectedConfig).parameterCount,code);
        await consume(equal(without(source,['tensor','language']),without(candidate,['tensor','language'])));
        const a=source.tensor,b=candidate.tensor;
        await consume(equal(without(a,['memory']),without(b,['memory'])));
        await consume(equal(without(a.memory,['pages']),without(b.memory,['pages'])));
        if(owner){
            // Exact source bytes prove the already admitted primary/archive
            // values, but do not prove buffer independence. Reject aliases
            // even when two otherwise valid source arrays contain equal bits.
            const buffers=new Set();
            for(const field of S.GEOMETRY_ARRAY_FIELDS){const buffer=candidate.scene.geometry[field].buffer;
                need(!buffers.has(buffer),code);buffers.add(buffer);}
            if(candidate.files){validateFiles(candidate.files,{full:false});for(const page of candidate.files.pages){
                need(!buffers.has(page.positions.buffer),code);buffers.add(page.positions.buffer);}}
            for(const page of b.memory.pages)need(!buffers.has(page.cells.buffer),code);
        }
        // Independently decode/validate the preserved primary state as well
        // as comparing its literal coordinates above. Source poses cannot be
        // silently replaced by the worker's own claimed frame.
        const oldPrimary=owner?{snapshot:{pose:ownedArchive(source).pose}}:read(source,false,true,false),
            nextPrimary=owner?oldPrimary:read(candidate,false,true,false);
        if(!owner){checkWords(source,oldPrimary.words);checkWords(candidate,nextPrimary.words);
            await consume(equal(oldPrimary.words,nextPrimary.words));}
        ha=Paged.prepareMemory(a.memory,oldPrimary.snapshot.pose,{admitted:true});
        hb=a.memory===b.memory?ha:Paged.prepareMemory(b.memory,nextPrimary.snapshot.pose,{admitted:true});
        const begin=2*source.language.offset,oldEnd=begin+2*oldLanguage.count,end=begin+2*nextLanguage.count;
        let observedWeights=null;
        if(owner){
            // Independently observe the complete active coefficient band,
            // including unchanged words. Unchanged outside bytes inherit only
            // their private source admission, never an input trust flag.
            observedWeights=new Int16Array(nextLanguage.count);
            await consume((function*(){const firstWord=Math.floor(begin/4),wordEnd=Math.ceil(end/4);
                for(let first=firstWord;first<wordEnd;first+=4096){
                    const words=Paged.read32Range(hb,first*4,Math.min(4096,wordEnd-first));
                    for(let i=0;i<words.length;i++)for(let half=0;half<2;half++){
                        const index=(first+i)*2+half-source.language.offset;
                        if(index>=0&&index<observedWeights.length)observedWeights[index]=(words[i]>>>(half*16))&65535;
                    }yield;
                }
            })());
        }
        if(growth){
            // Growth may claim only previously empty coordinates. A sparse
            // absent page is architectural zero; occupied new-tail halves
            // must still be freshly observed, even when candidate bits match.
            await consume((function*(){for(let first=oldEnd;first<end;first+=2048){
                const length=Math.min(1024,(end-first)/2),addresses=Uint32Array.from({length},(_,i)=>first+2*i),values=Paged.read16Batch(ha,addresses);
                for(const value of values)need(value===0,code);yield;
            }})());
        }
        await consume((function*(){let ai=0,bi=0;
            while(ai<a.memory.pages.length||bi<b.memory.pages.length){
                const oldIndex=a.memory.pages[ai]?.index??Infinity,nextIndex=b.memory.pages[bi]?.index??Infinity,index=Math.min(oldIndex,nextIndex),
                    old=oldIndex===index?a.memory.pages[ai++]:null,next=nextIndex===index?b.memory.pages[bi++]:null,
                    pageBegin=index*Paged.PAGE_BYTES,pageEnd=owner?pageBegin+Paged.PAGE_BYTES:Math.min(pageBegin+Paged.PAGE_BYTES,a.memory.byteLength);
                if(!old||!next)need(pageBegin<end&&pageEnd>begin,code);
                if(owner&&!old&&next&&pageEnd>b.memory.byteLength)
                    Paged.validateMemory({...b.memory,pages:[next]},{pose:nextPrimary.snapshot.pose});
                for(let address=pageBegin,word=0;address<pageEnd;address+=4,word++){
                    if(old&&next&&old.cells[word]===next.cells[word]){if((word&255)===255)yield;continue;}
                    const low=component?inComponent(address):address>=begin&&address<end,
                        high=component?inComponent(address+2):address+2>=begin&&address+2<end;
                    if(low&&high){if((word&255)===255)yield;continue;}
                    // Same packed words outside the mutable range were
                    // already compared literally. Any differing shared word
                    // there is a binding violation, even if it decodes alike.
                    if(!low&&!high&&old&&next)need(false,code);
                    // A newly allocated partial last page was fully admitted
                    // above. An old partial page's physical tail was admitted
                    // with the private source. Both are architectural zero.
                    if(owner&&address>=a.memory.byteLength){if((word&255)===255)yield;continue;}
                    const left=Paged.read32(ha,address),right=Paged.read32(hb,address);
                    if(!low)need((left&65535)===(right&65535),code);
                    if(!high)need((left>>>16)===(right>>>16),code);
                    if((word&255)===255)yield;
                }
            }
        })());
        function inComponent(address){
            const {part,k}=component,index=(address-begin)/2-part.offset;
            return index>=0&&index<part.length&&index%part.rank===k;
        }
        if(activatedGrowthOutputs!==undefined){
            const base={ffn:oldLanguage.c.ffn,layers:oldLanguage.c.layers},
                observed=await consume(causalGrowthOutputCount(expectedConfig,base,index=>{
                    if(observedWeights)return observedWeights[index];
                    const value=Paged.read16(hb,2*(candidate.language.offset+index));return value>=32768?value-65536:value;
                }));
            need(observed===activatedGrowthOutputs,code);
        }
        check();return true;
    }finally{if(hb&&hb!==ha)Paged.releaseMemory(hb);if(ha)Paged.releaseMemory(ha);task.close();}
}
// Called only for a qualified single-component trial on the private head.
// The worker delta proof binds every other coefficient before this read.
export function causalFactorChanges(source,candidate,factorMask){
    const {part,k,layer,name}=CausalLanguage.factorComponent(languageConfig(source),factorMask);
    const readPair=model=>{
        const addresses=Uint32Array.from({length:part.rows+part.columns},
            (_,i)=>2*(model.language.offset+part.offset+k+i*part.rank));
        const handle=Paged.prepareMemory(model.tensor.memory,observeGeometry(model.scene.geometry,model.scene.time).pose,{admitted:true});
        try{return new Int16Array(Paged.read16Batch(handle,addresses).buffer);}
        finally{Paged.releaseMemory(handle);}
    };
    return {layer,name,k,...CausalLanguage.factorChanges(part.rows,readPair(source),readPair(candidate))};
}
// Compose one independently validated primary trial with a newer causal head.
// This operation retains no decoded state or admission authority between calls.
export async function applyPrimaryUpdateAsync(base,primary,current,{shouldCancel}={}){
    const code='GEOMETRIC_PRIMARY_UPDATE_STALE';
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    // Reject invalid caller topology before cloning can conceal buffer aliases.
    // Own all three inputs before invoking any callback or yielding.
    for(const value of [base,primary,current]){shape(value);need(!guest(value),code);}
    const sameHead=base===current,captured=[structuredClone(base),structuredClone(primary),sameHead?null:structuredClone(current)],
        task=Paged.createCooperativeTask(),check=()=>need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');
    let lastYield=clock();
    function* equal(left,right){
        if(Object.is(left,right))return;
        need(left!==null&&right!==null&&typeof left==='object'&&typeof right==='object',code);
        if(ArrayBuffer.isView(left)||ArrayBuffer.isView(right)){
            need(ArrayBuffer.isView(left)&&ArrayBuffer.isView(right)&&Object.getPrototypeOf(left)===Object.getPrototypeOf(right)
                &&left.byteLength===right.byteLength,code);
            const a=new Uint8Array(left.buffer,left.byteOffset,left.byteLength),b=new Uint8Array(right.buffer,right.byteOffset,right.byteLength);
            for(let first=0;first<a.length;first+=4096){for(let i=first;i<Math.min(first+4096,a.length);i++)need(a[i]===b[i],code);yield;}
            return;
        }
        need(Array.isArray(left)===Array.isArray(right)&&(!Array.isArray(left)||left.length===right.length),code);
        const keys=Object.keys(left);need(keys.length===Object.keys(right).length&&keys.every(key=>Object.hasOwn(right,key)),code);
        for(const key of keys)yield* equal(left[key],right[key]);
    }
    async function consume(iterator){
        let next;do{check();next=iterator.next();
            if(!next.done&&clock()-lastYield>=4){await task.yield();lastYield=clock();check();}
        }while(!next.done);check();
    }
    const without=(value,excluded)=>Object.fromEntries(Object.entries(value).filter(([key])=>!excluded.includes(key)));
    try{
        const admitted=[];
        for(let i=0;i<captured.length;i++){
            if(i===2&&sameHead){admitted.push(admitted[0]);continue;}
            admitted.push(await cloneAdmittedModel(captured[i],shouldCancel));captured[i]=null;check();
        }
        const [before,trial,head]=admitted,a=before.model,p=trial.model,h=head.model;
        // A primary trial may widen its existing layout, but cannot carry
        // foreign language, archive, processor or configuration changes.
        await consume(equal(without(a,['hidden','scene','tensor','language','files']),without(p,['hidden','scene','tensor','language','files'])));
        need(p.hidden>=a.hidden,code);
        need(counter(a,before.primary.words,'seed')===counter(p,trial.primary.words,'seed')
            &&counter(p,trial.primary.words,'steps')>=counter(a,before.primary.words,'steps')
            &&counter(p,trial.primary.words,'transitions')>=counter(a,before.primary.words,'transitions'),code);
        if(processor(a))for(const name of Object.keys(layout(a).segments).filter(name=>name.startsWith('cpu')))
            await consume(equal(segment(a,before.primary.words,name),segment(p,trial.primary.words,name)));
        await consume(equal(a.language,p.language));await consume(equal(a.files,p.files));
        need(p.scene.schema===a.scene.schema&&p.scene.time===a.scene.time,code);
        const ga=a.scene.geometry,gp=p.scene.geometry;
        await consume(equal(without(ga,['localPositions','pointSpin','count','pointsPerCloud']),
            without(gp,['localPositions','pointSpin','count','pointsPerCloud'])));
        need(gp.count>=ga.count&&gp.pointsPerCloud>=ga.pointsPerCloud
            &&(p.hidden>a.hidden||gp.count===ga.count&&gp.pointsPerCloud===ga.pointsPerCloud),code);
        need(sameFloatBytes(before.primary.snapshot.pose.centers,trial.primary.snapshot.pose.centers)
            &&sameFloatBytes(before.primary.snapshot.pose.frames,trial.primary.snapshot.pose.frames),code);
        if(a.sharedFeatures){
            try{assertSharedPrimaryLearningDelta(a,p,{growthWidth:p.hidden});}catch{need(false,code);}
            // A shared primary derivative was formed from this exact tensor
            // head. An intervening decoder update requires a fresh trial;
            // composing its old embedding delta onto a newer head is invalid.
            await consume(equal(a.language,h.language));await consume(equal(a.tensor,h.tensor));
        }else if(factorLearning(a)){
            try{assertTensorLearningDelta(a,p,{growthWidth:p.hidden});}catch{need(false,code);}
        }else await consume(equal(a.tensor,p.tensor));
        // Literal primary scene equality also protects filler cells. The
        // fresh logical comparison includes mapped tensor coefficients; zero
        // physical primary slots alone do not prove an unchanged bound MLP.
        await consume(equal(without(a,['scene','tensor','language','files']),without(h,['scene','tensor','language','files'])));
        await consume(equal(a.scene,h.scene));await consume(equal(a.files,h.files));
        await consume(equal(before.primary.words,head.primary.words));
        if(a.language){
            need(!!h.language,code);
            await consume(equal(without(a.language,['steps','ffn','layers','knowledgeAnchors']),
                without(h.language,['steps','ffn','layers','knowledgeAnchors'])));
            need(h.language.steps>=a.language.steps&&h.language.ffn>=a.language.ffn&&h.language.layers>=a.language.layers,code);
            const old=executableLanguage(a),next=executableLanguage(h);
            need(next.count>=old.count,code);
            if(a.language.knowledgeAnchors)need(h.language.knowledgeAnchors&&Object.keys(a.language.knowledgeAnchors)
                .every(key=>h.language.knowledgeAnchors[key]<=a.language.knowledgeAnchors[key]),code);
            await consume(equal(without(a.tensor,['memory']),without(h.tensor,['memory'])));
            await consume(equal(without(a.tensor.memory,['pages']),without(h.tensor.memory,['pages'])));
            if(!sameHead){
                const ha=Paged.prepareMemory(a.tensor.memory,before.primary.snapshot.pose,{admitted:true}),
                    hh=Paged.prepareMemory(h.tensor.memory,head.primary.snapshot.pose,{admitted:true}),
                    begin=2*a.language.offset,oldEnd=begin+2*old.count,end=begin+2*next.count;
                try{
                    // A grown decoder can consume only its own previously
                    // empty tail. Outside its complete current band every
                    // packed word or neighboring half remains unchanged.
                    if(end>oldEnd)await consume((function*(){for(let first=oldEnd;first<end;first+=2048){
                        const addresses=Uint32Array.from({length:Math.min(1024,(end-first)/2)},(_,i)=>first+2*i);
                        for(const value of Paged.read16Batch(ha,addresses))need(value===0,code);yield;
                    }})());
                    await consume((function*(){let ai=0,hi=0;
                        while(ai<a.tensor.memory.pages.length||hi<h.tensor.memory.pages.length){
                            const oldIndex=a.tensor.memory.pages[ai]?.index??Infinity,newIndex=h.tensor.memory.pages[hi]?.index??Infinity,
                                index=Math.min(oldIndex,newIndex),oldPage=oldIndex===index?a.tensor.memory.pages[ai++]:null,
                                newPage=newIndex===index?h.tensor.memory.pages[hi++]:null,
                                pageBegin=index*Paged.PAGE_BYTES,pageEnd=Math.min(pageBegin+Paged.PAGE_BYTES,a.tensor.memory.byteLength);
                            if(!oldPage||!newPage)need(pageBegin<end&&pageEnd>begin,code);
                            for(let address=pageBegin,word=0;address<pageEnd;address+=4,word++){
                                if(oldPage&&newPage&&oldPage.cells[word]===newPage.cells[word]){if((word&255)===255)yield;continue;}
                                const low=address>=begin&&address<end,high=address+2>=begin&&address+2<end;
                                if(!low&&!high&&oldPage&&newPage)need(false,code);
                                if(!low||!high){const left=Paged.read32(ha,address),right=Paged.read32(hh,address);
                                    if(!low)need((left&65535)===(right&65535),code);
                                    if(!high)need((left>>>16)===(right>>>16),code);}
                                if((word&255)===255)yield;
                            }
                        }
                    })());
                }finally{Paged.releaseMemory(ha);Paged.releaseMemory(hh);}
            }
        }else{need(!h.language,code);await consume(equal(a.tensor,h.tensor));}
        check();
        const result={...h,...cloneShared(h),hidden:p.hidden,scene:p.scene,...(a.sharedFeatures?{tensor:p.tensor}:{})};
        if(factorLearning(a)){
            // write stages only the declared mapped primary halfwords into
            // the newer tensor and geometrically verifies both halves.
            const observed=write(result,trial.primary.words);
            await consume(equal(observed.words,trial.primary.words));
            if(a.sharedFeatures)assertSharedPrimaryLearningDelta(h,result,{growthWidth:p.hidden});
            else assertTensorLearningDelta(h,result,{growthWidth:p.hidden});
        }
        const final=await cloneAdmittedModel(result,shouldCancel);check();
        await consume(equal(final.primary.words,trial.primary.words));
        await consume(equal(final.model.language,h.language));await consume(equal(final.model.files,h.files));
        return {model:final.model,description:describePrimary(final.model,final.primary)};
    }finally{task.close();}
}
// Invocation-local views expose this same learner without the guest's RAM or
// asset image. A lease is an exact, short-lived source witness, never a saved
// second learner. Prediction/training use the ordinary primary operations.
const guestLearningViews=new WeakMap();
function guestLearningSnapshot(original){
    shape(original);need(guest(original),'GEOMETRIC_GUEST_REQUIRED');
    const observed=read(original,false,true,false);checkWords(original,observed.words);
    const view={...original,...cloneShared(original),schema:MODEL_SCHEMA,vocab:[...original.vocab],scene:S.cloneScene(original.scene),
        ...(original.language?{language:cloneLanguage(original.language)}:{}),
        ...(original.tensor?{tensor:{...original.tensor,memory:Paged.cloneMemory(original.tensor.memory,{admitted:true})}}:{})};
    delete view.machine;delete view.memory;delete view.files;
    return view;
}
function sameGuestLearningValue(a,b){
    if(Object.is(a,b))return true;
    if(a===null||b===null||typeof a!=='object'||typeof b!=='object')return false;
    if(ArrayBuffer.isView(a)||ArrayBuffer.isView(b)){
        if(!ArrayBuffer.isView(a)||!ArrayBuffer.isView(b)||Object.getPrototypeOf(a)!==Object.getPrototypeOf(b)||a.byteLength!==b.byteLength)return false;
        const x=new Uint8Array(a.buffer,a.byteOffset,a.byteLength),y=new Uint8Array(b.buffer,b.byteOffset,b.byteLength);
        return x.every((value,i)=>value===y[i]);
    }
    if(Array.isArray(a)!==Array.isArray(b))return false;
    const keys=Object.keys(a);return keys.length===Object.keys(b).length&&keys.every(key=>Object.hasOwn(b,key)&&sameGuestLearningValue(a[key],b[key]));
}
export async function createGuestLearningViewAsync(original,{shouldCancel}={}){
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    // Capture only the small learner before callbacks; never clone/read RAM.
    const captured=guestLearningSnapshot(original),admitted=await cloneAdmittedModel(captured,shouldCancel),view=admitted.model;
    guestLearningViews.set(view,{source:cloneUnchecked(view,false),busy:false});return view;
}
export function releaseGuestLearningView(view){return guestLearningViews.delete(view);}
export async function applyGuestLearningUpdateAsync(currentGuest,sourceView,trainedView,{shouldCancel}={}){
    const code='GEOMETRIC_GUEST_LEARNING_STALE',lease=guestLearningViews.get(sourceView);
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    need(lease&&!lease.busy,'GEOMETRIC_GUEST_LEARNING_VIEW_INVALID');
    shape(sourceView);shape(trainedView);shape(currentGuest);need(guest(currentGuest),'GEOMETRIC_GUEST_REQUIRED');
    need(sameGuestLearningValue(sourceView,lease.source),code);
    // Public results own their arrays. Capture the current drained guest once
    // before callbacks, including its latest CPU/RAM; source views never do.
    const captured=structuredClone(currentGuest),trial=structuredClone(trainedView),base=lease.source;
    lease.busy=true;
    const check=()=>{need(guestLearningViews.get(sourceView)===lease,'GEOMETRIC_GUEST_LEARNING_VIEW_INVALID');need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');};
    try{
        const admitted=await cloneAdmittedModel(captured,()=>{check();return false;}),head=admitted.model;
        check();const currentView=guestLearningSnapshot(head),current=read(currentView,false,true,false),before=read(base,false,true,false);
        // Guest execution may advance time, CPU/device words and the global
        // transition counter. Its learned parameters, RNG and steps may not
        // have moved since the view's source was observed.
        for(const key of ['vocab','context','hidden','bits','scale','tensorBinding','language','sharedFeatures'])
            need(sameGuestLearningValue(base[key],currentView[key]),code);
        need(sameTensorBytes(base.tensor,currentView.tensor),code);
        for(const name of [...WEIGHT_SEGMENTS,'seed','rng','steps'])
            need(sameGuestLearningValue(segment(base,before.words,name),segment(currentView,current.words,name)),code);
        // Existing primary admission protects the decoder, shared E/B bands,
        // neighboring packed halfwords and all immutable configuration.
        const learned=await applyPrimaryUpdateAsync(base,trial,base,{shouldCancel:()=>{check();return false;}}),trained=learned.model;
        need(trained.hidden===base.hidden,code);
        const trainedPrimary=read(trained,true,true,false),basePrimary=read(base,true,true,false),
            projected=V.projectLocal(zeroPhysicalWeights(trained,trainedPrimary.words),basePrimary.observed.layout,base.scene.geometry.localPositions,{preserveUnchanged:true});
        need(sameFloatBytes(projected,trained.scene.geometry.localPositions),code);
        const observed=read(head,true,true,false),words=observed.words.slice();
        for(const name of [...WEIGHT_SEGMENTS,'rng','steps'])segment(head,words,name).set(segment(trained,trainedPrimary.words,name));
        const added=counter(trained,trainedPrimary.words,'transitions')-counter(base,before.words,'transitions');
        putCounter(head,words,'transitions',counter(head,words,'transitions')+added);
        const result={...head,scene:head.scene,...(factorLearning(head)||head.sharedFeatures?{tensor:trained.tensor}:{})};
        const verified=write(result,words,{},observed);checkWords(result,verified.words);
        for(let i=layout(head).neuralCells;i<words.length;i++)need(verified.words[i]===observed.words[i],code);
        need(result.memory===head.memory&&sameGuestLearningValue(result.machine,head.machine),code);
        if(result.sharedFeatures)assertSharedPrimaryLearningDelta(head,result);
        else if(factorLearning(result))assertTensorLearningDelta(head,result);
        check();guestLearningViews.delete(sourceView);
        return {model:result,description:describePrimary(result,verified)};
    }finally{lease.busy=false;}
}
export function readTensorTile(model,tile){
    validateModel(model);need(model.tensor,'GEOMETRIC_TENSOR_REQUIRED');
    return tensorAPI(model.tensor).readTile(model.tensor,observeGeometry(model.scene.geometry,model.scene.time).pose,tile);
}
export function writeTensorTile(original,tile,values,{shouldCancel}={}){
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    const selected={...tile},input=values instanceof Int16Array&&values.buffer instanceof ArrayBuffer?values.slice():values;
    need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');validateModel(original);need(original.tensor,'GEOMETRIC_TENSOR_REQUIRED');
    need(original.tensor.schema===Tensor.MATRIX_SCHEMA,'GEOMETRIC_TENSOR_FACTOR_REQUIRED');
    const model=cloneUnchecked(original),pose=observeGeometry(model.scene.geometry,model.scene.time).pose;
    model.tensor=Tensor.writeTile(original.tensor,pose,selected,input,{shouldCancel});
    need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');return validateModel(model);
}
export function readTensorFactorTile(model,factor,tile){
    validateModel(model);need(model.tensor?.schema===FactorizedTensor.MATRIX_SCHEMA,'GEOMETRIC_TENSOR_FACTOR_REQUIRED');
    return FactorizedTensor.readFactorTile(model.tensor,observeGeometry(model.scene.geometry,model.scene.time).pose,factor,tile);
}
export function writeTensorFactorTile(original,factor,tile,values,{shouldCancel}={}){
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    const selected={...tile},input=values instanceof Int16Array&&values.buffer instanceof ArrayBuffer?values.slice():values;
    need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');validateModel(original);
    need(original.tensor?.schema===FactorizedTensor.MATRIX_SCHEMA,'GEOMETRIC_TENSOR_FACTOR_REQUIRED');
    const model=cloneUnchecked(original),pose=observeGeometry(model.scene.geometry,model.scene.time).pose;
    model.tensor=FactorizedTensor.writeFactorTile(original.tensor,pose,factor,selected,input,{shouldCancel});
    need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');return validateModel(model);
}
export async function multiplyTensorAsync(original,input,{shouldCancel,budgetMs=0}={}){
    need(shouldCancel===undefined||typeof shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    need(Number.isFinite(budgetMs)&&budgetMs>=0&&budgetMs<=3600000,'GEOMETRIC_BUDGET_INVALID');
    need(original?.tensor&&input instanceof Int16Array&&input.buffer instanceof ArrayBuffer
        &&input.length===original.tensor.columns,'GEOMETRIC_TENSOR_INPUT_INVALID');
    // Signed16 products and every <=12000-term sum are exact integers in
    // Float64. An i32 GPU accumulator would overflow this declared contract.
    const vector=input.slice(),began=clock(),task=Paged.createCooperativeTask();let lastYield=began,handle=null,visitedWeights=0;
    const check=()=>{need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');
        if(budgetMs&&clock()-began>=budgetMs)throw new BudgetExpired();};
    try{
        check();const model=await cloneModelAsync(original,{shouldCancel:()=>{check();return false;}});check();
        const matrix=model.tensor;need(vector.length===matrix.columns,'GEOMETRIC_TENSOR_INPUT_INVALID');
        if(matrix.schema===FactorizedTensor.MATRIX_SCHEMA){
            check();const result=await FactorizedTensor.multiplyAsync(matrix,vector,{pose:observeGeometry(model.scene.geometry,model.scene.time).pose,
                shouldCancel:()=>{check();return false;},budgetMs:budgetMs?Math.max(.001,budgetMs-(clock()-began)):0});
            return {...result,cpuMs:clock()-began};
        }
        const output=new Float64Array(matrix.rows),count=matrix.rows*matrix.columns,
            pose=observeGeometry(model.scene.geometry,model.scene.time).pose;
        handle=Paged.prepareMemory(matrix.memory,pose,{admitted:true});
        // Absent pages are exactly zero. Skip them without enumerating the
        // virtual extent, but observe every visited real coordinate afresh.
        for(const page of matrix.memory.pages)for(let word=0;word<Paged.WORDS_PER_PAGE;word++){
            const index=page.index*Paged.WORDS_PER_PAGE*2+word*2;if(index>=count)break;
            const value=Paged.read32(handle,index*2);
            for(let half=0;half<2&&index+half<count;half++){
                const at=index+half,raw=(value>>>(half*16))&65535,signed=raw>=32768?raw-65536:raw;
                output[Math.floor(at/matrix.columns)]+=signed*vector[at%matrix.columns];visitedWeights++;
            }
            if((word&63)===63){check();if(clock()-lastYield>=4){await task.yield();lastYield=clock();check();}}
        }
        check();return {status:'PASS',output,outputScale:SCALE*SCALE,logicalWeights:count,visitedWeights,
            allocatedCoordinateBytes:Tensor.stats(matrix).coordinateBytes,cpuMs:clock()-began};
    }catch(error){if(error instanceof BudgetExpired)return {status:'BUDGET',output:null,exactNumerators:null,visitedWeights,cpuMs:clock()-began};throw error;}
    finally{if(handle)Paged.releaseMemory(handle);task.close();}
}
export function inspect(m){
    validateModel(m);const {words,snapshot,observed}=read(m),l=layout(m),result={layout:l,minMargin:observed.diagnostics.minMargin,
        observedPoints:observed.diagnostics.observedPoints??observed.diagnostics.count,fullAdmission:observed.diagnostics.fullAdmission??true};
    for(const name of ['inputW','hiddenBias','outputW','outputBias','hidden','logits'])result[name]=Float64Array.from(segment(m,words,name),signed);
    result.input=Uint16Array.from(segment(m,words,'input'));result.probabilities=Float64Array.from(segment(m,words,'probabilities'),x=>x/SCALE);
    for(const name of ['seed','rng','steps','transitions'])result[name]=counter(m,words,name);
    for(const name of ['answer','target','stage'])result[name]=segment(m,words,name)[0];
    // Reuse the layout already admitted for this synchronous inspection.
    // LaserFocus's prepare-once/reuse principle needs no persistent cache here:
    // every index comes from this fresh word stream's validated length.
    result.words=words.slice();result.wordSpans=Array.from({length:words.length},(_,i)=>memorySpan(m,i));
    result.pointIds=Uint32Array.from(result.wordSpans,s=>s.startPoint);
    result.worldPositions=snapshot.positions;return result;
}
export function describe(m,{includeObservation=false}={}){
    // This report reads primary state and page sizes, not guest RAM values.
    // Full page-coordinate admission still precedes execution and saving.
    need(typeof includeObservation==='boolean','GEOMETRIC_OPTIONS_INVALID');
    // The full canonical scene validator and observation run once together.
    // This private snapshot stays in the same synchronous call: no callback,
    // await, public bypass option or retained certificate can replace it.
    const snapshot=shape(m,true),source=read(m,false,true,false,snapshot);checkWords(m,source.words);validateArchive(m,source.snapshot.pose);
    if(m.tensor)validateTensorMatrix(m.tensor,{pose:source.snapshot.pose});
    checkInactiveBinding(m,source.snapshot.pose);
    return describePrimary(m,source,includeObservation);
}
function describePrimary(m,{words,snapshot},includeObservation=false){
    // Every caller has just admitted the complete scene/primary word stream.
    // Summing owned array sizes adds no new geometric evidence; sceneBytes
    // would repeat the full point validator solely to obtain these lengths.
    const h=m.hidden,v=m.vocab.length,l=preparedRuns.get(m)?.layout??layout(m),needed=l.requiredCells,
        pagedMemory=guest(m)?Paged.stats(m.memory):null,fileMemory=m.files?Paged.stats(m.files):null,tensorMemory=m.tensor?tensorAPI(m.tensor).stats(m.tensor):null,
        geometryBytes=S.GEOMETRY_ARRAY_FIELDS.reduce((sum,key)=>sum+m.scene.geometry[key].byteLength,0)
            +(pagedMemory?.coordinateBytes??0)+(fileMemory?.coordinateBytes??0)+(tensorMemory?.coordinateBytes??0);
    const weightsWords=h*m.context*2+h+v*h+v,workWords=m.context+h+v+v,controlWords=13,
        encodedBitsPerPoint=volume(m)?36:16,capacityBits=m.scene.geometry.count*encodedBitsPerPoint,usedBits=needed*16,
        usedPoints=volume(m)?requiredPoints(h,v,m.machine,m.context):needed;
    const fileUsedBytes=fileMemory?.allocatedPayloadBytes??0,
        fileCapacityBytes=fileMemory?FILE_MEMORY_BYTES:0;
    const processorRegisterWords=m.machine?64:0,processorControlWords=m.machine?(guest(m)?136:8):0,processorRamWords=m.machine&&!guest(m)?m.machine.ramBytes/2:0;
    const memoryUsage={wordBits:16,encodedBitsPerPoint,weightsWords,workWords,controlWords,usedWords:needed,
        capacityWords:Math.floor(capacityBits/16),weightsBytes:weightsWords*2,workBytes:workWords*2,controlBytes:controlWords*2,
        usedBytes:needed*2,capacityBits,usedBits,freeBits:capacityBits-usedBits,usedPoints,capacityPoints:m.scene.geometry.count,
        processorRegisterWords,processorControlWords,processorRamWords,processorWords:processorRegisterWords+processorControlWords+processorRamWords,
        processorRegisterBytes:processorRegisterWords*2,processorControlBytes:processorControlWords*2,processorRamBytes:processorRamWords*2,
        processorBytes:(processorRegisterWords+processorControlWords+processorRamWords)*2,
        ...(fileMemory?{fileUsedBytes,fileCapacityBytes,fileCoordinateBytes:fileMemory.coordinateBytes,
            totalUsedBytes:needed*2+fileUsedBytes,totalCapacityBits:capacityBits+fileCapacityBytes*8,
            totalUsedBits:usedBits+fileUsedBytes*8,totalFreeBits:capacityBits-usedBits+(fileCapacityBytes-fileUsedBytes)*8}:{}),
        scope:'Encoded logical state only; excludes physical RAM/runtime/rendering and is not a knowledge measure.'};
    return {schema:m.schema,hidden:h,vocabulary:v,context:m.context,features:m.context*2,bits:BITS,scale:SCALE,
        encoding:volume(m)?'volume':'phase',axisBits:volume(m)?12:null,encodedBitsPerPoint,
        requiredCells:needed,requiredWords:needed,requiredPoints:usedPoints,capacity:m.scene.geometry.count,parameterCount:weightsWords,encodedBytes:needed*2,
        geometryBytes,modelBytes:geometryBytes,memoryUsage,processor:m.machine?processorSummary(m,words,l):null,
        ...(includeObservation?{observation:snapshot}:{}),
        ...(pagedMemory?{pagedMemory}:{}),
        ...(fileMemory?{files:{...fileMemory,reservedBytes:FILE_MEMORY_BYTES}}:{}),
        ...(tensorMemory?{tensor:tensorMemory}:{}),
        ...(m.language?{language:{...cloneLanguage(m.language),parameterCount:CausalLanguage.layout(languageConfig(m)).parameterCount,
            ...(Object.hasOwn(m.language,'factorRank')?{
                factorParameterCount:CausalLanguage.layout(languageConfig(m)).factorParameterCount,
                effectiveParameterCount:CausalLanguage.layout(languageConfig(m)).effectiveParameterCount,
                representation:'factorized'}:{}),
            vocabulary:CausalLanguage.VOCABULARY,trained:m.language.steps>0,capacityWeights:144000000,
            maxExecutionParameters:CausalLanguage.MAX_EXECUTION_PARAMETERS}}:{}),
        factorLearning:factorLearning(m),...(m.sharedFeatures?{sharedNetwork:sharedNetworkReport(m,snapshot.pose)}:{}),
        steps:counter(m,words,'steps',l),seed:counter(m,words,'seed',l),rng:counter(m,words,'rng',l),transitions:counter(m,words,'transitions',l)};
}
function tokens(m,values){
    need((Array.isArray(values)||ArrayBuffer.isView(values))&&values.length===m.context,'GEOMETRIC_INPUT_INVALID');
    return Uint16Array.from(values,value=>{const id=typeof value==='string'?m.vocab.indexOf(value):value;return integer(id,0,m.vocab.length-1,'GEOMETRIC_INPUT_INVALID');});
}
// This immutable token codebook contains no learned state. Reuse its exact
// quantized values instead of repeating trigonometry during every phase.
const tokenFeatures=Float64Array.from({length:128},(_,i)=>{const a=2*Math.PI*17*Math.floor(i/2)/64;return quantize(i%2?Math.cos(a):Math.sin(a))/SCALE;});
function features(ids,out=new Float64Array(ids.length*2),table=tokenFeatures){
    for(let i=0;i<ids.length;i++){out[2*i]=table[2*ids[i]];out[2*i+1]=table[2*ids[i]+1];}return out;
}
function panelFeatureTable(m,pose){
    // The adapter acts independently on each token. Use its existing exact
    // byte/mean transform, in groups of at most the supported 16 tokens.
    const table=new Float64Array(2*m.vocab.length),bank=sharedBank(m,pose),encoder=new TextEncoder();
    for(let at=0;at<m.vocab.length;at+=16){
        const bytes=m.vocab.slice(at,at+16).map(symbol=>encoder.encode(symbol));
        const legacy=tokenFeatures.subarray(2*at,2*(at+bytes.length));
        table.set(CausalLanguage.sharedByteInputFeatures(m.sharedFeatures.width,bank.embedding,bank.adapter,bytes,legacy).features,2*at);
    }
    return table;
}
function phaseInput(m,ids,target=65535){const source=readPhase(m,'INPUT',[],['input','target','stage','transitions']),{words}=source;segment(m,words,'input').set(ids);segment(m,words,'target')[0]=target;return writePhase(m,source,{stage:1,countTransition:true});}
function phaseHidden(m){
    const source=readPhase(m,'HIDDEN',['input','inputW','hiddenBias'],['hidden','stage','transitions']),{words}=source,
        panel=source.prepared?.panelWeights,ids=segment(m,words,'input'),hidden=segment(m,words,'hidden');
    if(panel){
        const x=features(ids,source.prepared.features,source.prepared.codebook);
        for(let i=0;i<m.hidden;i++){let sum=panel.hiddenBias[i];for(let d=0;d<x.length;d++)sum+=panel.inputW[i*x.length+d]*x[d];hidden[i]=word(Math.tanh(sum));}
    }else{
        const x=sharedInput(m,ids,features(ids),source).features,weights=segment(m,words,'inputW'),bias=segment(m,words,'hiddenBias');
        for(let i=0;i<m.hidden;i++){let sum=signed(bias[i]);for(let d=0;d<x.length;d++)sum+=signed(weights[i*x.length+d])*x[d];hidden[i]=word(Math.tanh(sum));}
    }
    return writePhase(m,source,{stage:2,countTransition:true});
}
function phaseOutput(m){
    const source=readPhase(m,'OUTPUT',['hidden','outputW','outputBias'],['logits','probabilities','answer','stage','transitions']),{words}=source,h=m.hidden,v=m.vocab.length,hidden=segment(m,words,'hidden'),weights=segment(m,words,'outputW'),bias=segment(m,words,'outputBias'),logits=segment(m,words,'logits'),probs=segment(m,words,'probabilities');
    const panel=source.prepared?.panelWeights,values=source.prepared?.hiddenValues;
    if(panel)for(let i=0;i<h;i++)values[i]=signed(hidden[i]);
    let best=0,max=-Infinity;
    for(let j=0;j<v;j++){
        let value=panel?panel.outputBias[j]:signed(bias[j]);
        if(panel){for(let i=0;i<h;i++)value+=panel.outputW[j*h+i]*values[i];}
        else for(let i=0;i<h;i++)value+=signed(weights[j*h+i])*signed(hidden[i]);
        logits[j]=word(value);value=signed(logits[j]);if(value>max){max=value;best=j;}
    }
    let total=0;const raw=source.prepared?.exponentials??new Float64Array(v);
    for(let j=0;j<v;j++){raw[j]=Math.exp(signed(logits[j])-max);total+=raw[j];}
    for(let j=0;j<v;j++)probs[j]=quantize(raw[j]/total);segment(m,words,'answer')[0]=best;
    return writePhase(m,source,{stage:3,countTransition:true});
}
function phaseSGD(m,rate,rng,feedback=false){
    const source=readPhase(m,'SGD',['input','hidden','target','probabilities'],['inputW','hiddenBias','outputW','outputBias','rng','steps','stage','transitions']),{words}=source,h=m.hidden,v=m.vocab.length,target=segment(m,words,'target')[0];need(target<v,'GEOMETRIC_TARGET_REQUIRED');
    const input=sharedInput(m,segment(m,words,'input'),features(segment(m,words,'input')),source),x=input.features,
        hidden=Float64Array.from(segment(m,words,'hidden'),signed),w1=segment(m,words,'inputW'),b1=segment(m,words,'hiddenBias'),w2=segment(m,words,'outputW'),b2=segment(m,words,'outputBias'),p=segment(m,words,'probabilities'),dh=new Float64Array(h),dFeatures=m.sharedFeatures?new Float64Array(x.length):null;
    for(let j=0;j<v;j++){const error=p[j]/SCALE-(j===target?1:0);
        for(let i=0;i<h;i++){const at=j*h+i,previous=signed(w2[at]);dh[i]+=previous*error;
            w2[at]=word(Math.max(-16,Math.min(16,previous-rate*error*hidden[i])));}
        b2[j]=word(Math.max(-16,Math.min(16,signed(b2[j])-rate*error)));}
    for(let i=0;i<h;i++){const error=dh[i]*(1-hidden[i]*hidden[i]);for(let d=0;d<x.length;d++){
            const at=i*x.length+d,previous=signed(w1[at]);if(dFeatures)dFeatures[d]+=previous*error;
            w1[at]=word(Math.max(-16,Math.min(16,previous-rate*error*x[d])));}
        b1[i]=word(Math.max(-16,Math.min(16,signed(b1[i])-rate*error)));}
    if(dFeatures)source.sharedWrites=sharedGradientWrites(m,input,dFeatures,rate);
    const sampleLoss=feedback?-Math.log(Math.max(1/SCALE,p[target]/SCALE)):null;
    putCounter(m,words,'rng',rng);putCounter(m,words,'steps',counter(m,words,'steps')+1);
    const result=writePhase(m,source,{stage:4,countTransition:true});if(feedback)result.sampleLoss=sampleLoss;return result;
}
function phaseSampleRound(m,round){
    const source=readPhase(m,'SAMPLE_ROUND',[],['rng','transitions']),{words}=source,mixed=(counter(m,words,'rng')+Math.imul(round,0x9e3779b1))>>>0;
    putCounter(m,words,'rng',mixed);return writePhase(m,source,{countTransition:true});
}
function audit(o,m,phase){o.onPhase?.({phase,state:inspect(m)});}
function runForward(m,ids,target=65535,check=()=>{},o={}){check();phaseInput(m,ids,target);audit(o,m,'INPUT');check();phaseHidden(m);audit(o,m,'HIDDEN');check();phaseOutput(m);audit(o,m,'OUTPUT');check();}
function outcome(m){
    // This private result path follows full admission and verified writes.
    // Observe the actual output coordinates once; constructing every public
    // inspector span and decoding the whole machine twice adds no evidence.
    const {words}=readPhase(m,'OUTCOME',['answer','probabilities','hidden','logits']),answer=segment(m,words,'answer')[0];
    return {answer:m.vocab[answer],next:m.vocab[answer],answerIndex:answer,
        probabilities:Float64Array.from(segment(m,words,'probabilities'),x=>x/SCALE),
        hidden:Float64Array.from(segment(m,words,'hidden'),signed),logits:Float64Array.from(segment(m,words,'logits'),signed)};
}
function options(opts={}){
    need(opts&&typeof opts==='object','GEOMETRIC_OPTIONS_INVALID');const o={steps:32,learningRate:.1,budgetMs:0,yieldEvery:8,sampleRound:0,geometryHz:60,execution:'prepared',
        validationExecution:opts.now?'sequential':'auto',scoreTerms:false,preserveWindow:false,...opts};
    need(['prepared','reference'].includes(o.execution),'GEOMETRIC_EXECUTION_INVALID');
    need(['auto','sequential','parallel'].includes(o.validationExecution)&&typeof o.scoreTerms==='boolean','GEOMETRIC_VALIDATION_OPTIONS_INVALID');
    need(typeof o.preserveWindow==='boolean','GEOMETRIC_WINDOW_OPTIONS_INVALID');
    integer(o.steps,0,100000,'GEOMETRIC_STEPS_INVALID');need(Number.isFinite(o.learningRate)&&o.learningRate>0&&o.learningRate<=2,'GEOMETRIC_RATE_INVALID');
    need(Number.isFinite(o.budgetMs)&&o.budgetMs>=0&&o.budgetMs<=3600000,'GEOMETRIC_BUDGET_INVALID');integer(o.yieldEvery,1,1024,'GEOMETRIC_YIELD_INVALID');
    integer(o.sampleRound,0,0xffffffff,'GEOMETRIC_SAMPLE_ROUND_INVALID');integer(o.geometryHz,1,120,'GEOMETRIC_GEOMETRY_RATE_INVALID');
    for(const name of ['shouldCancel','onProgress','onPhase','onScoreProgress','onGeometryPhase','shouldPublishGeometry','now'])need(o[name]===undefined||typeof o[name]==='function','GEOMETRIC_CALLBACK_INVALID');return o;
}
function guard(o){if(o.shouldCancel?.())throw new Error('GEOMETRIC_CANCELLED');}
class BudgetExpired extends Error{constructor(){super('GEOMETRIC_BUDGET_EXCEEDED');}}
function operation(o){
    const now=o.now??clock,began=now(),deadline=o.budgetMs?began+o.budgetMs:Infinity;
    const context={began,elapsed:0,executedTransitions:0,evaluationTransitions:0,branchUpdates:0,lastGeometryTime:-Infinity,nextGeometryTime:null,lastYieldTime:clock(),scoringLabel:null,
        timings:{coordinateReadMs:0,coordinateWriteVerifyMs:0,neuralMs:0,unclassifiedMs:0,phaseMs:0,validationMs:0},
        check(){guard(o);context.elapsed=now()-began;if(began+context.elapsed>=deadline)throw new BudgetExpired();},
        elapsedNow(){context.elapsed=now()-began;return context.elapsed;}};
    return context;
}
function geometryOpportunity(o,context){
    if(!o.onGeometryPhase)return null;const now=o.now??clock,time=now();
    const period=1000/o.geometryHz,due=context.nextGeometryTime;
    if(due!==null&&time<due)return null;
    if(o.shouldPublishGeometry){context.check();const publish=o.shouldPublishGeometry();
        need(typeof publish==='boolean','GEOMETRIC_GEOMETRY_GATE_INVALID');context.check();if(!publish)return null;}
    context.check();return {time,period,due};
}
function commitGeometryOpportunity(context,{time,period,due}){
    context.lastGeometryTime=time;
    context.nextGeometryTime=due===null?time+period:due+(Math.floor((time-due)/period)+1)*period;
}
function publishGeometry(m,phase,scoring,o,context){
    const opportunity=geometryOpportunity(o,context);if(!opportunity)return;
    context.check();const owner=preparedRuns.get(m),scoped=owner&&!guest(m),
        // The private plan admitted every point at entry and each changed
        // point was independently verified at write time. Publication reads
        // fresh semantic/control registers for its checks/counters; weights,
        // logits and flat RAM are exported as actual coordinates and the
        // receiving observer still independently admits the complete scene.
        registers=['input','answer','target','stage','hidden','probabilities','transitions',
            ...(processor(m)?['cpuRegisters','cpuPC','cpuTrapCode','cpuTrapValue','cpuRetired']:[])],
        verified=scoped?readPhase(m,'PUBLICATION',registers):read(m,false,true);
    checkWords(m,verified.words);context.check();
    // Admission covered every scene point before this exclusive operation.
    // Phases can modify only checked required-word points; unchanged filler
    // and poses need no repeated decoding. Every live word above is fresh,
    // and callbacks receive independent arrays rather than the private owner.
    const scene=scoped?{...m.scene,geometry:{...m.scene.geometry},...(m.scene.roles?{roles:{...m.scene.roles}}:{})}:S.cloneScene(m.scene);
    if(scoped)for(const field of S.GEOMETRY_ARRAY_FIELDS)scene.geometry[field]=m.scene.geometry[field].slice();
    const transitions=counter(m,verified.words,'transitions');context.check();
    o.onGeometryPhase({phase,hidden:m.hidden,scoring,scoringLabel:scoring?context.scoringLabel:null,updates:context.branchUpdates,
        ...(m.sharedFeatures?{sharedFeatures:{...m.sharedFeatures},tensor:{...m.tensor,memory:Paged.cloneMemory(m.tensor.memory,{admitted:true})}}:{}),
        ...(phase==='RV32I'?{retiredInstructions:context.branchUpdates,processor:processorSummary(m,verified.words)}:{}),
        ...(guest(m)?{pagedMemory:Paged.stats(m.memory),pagedSample:Paged.sample(m.memory,{limit:256,pose:verified.snapshot.pose})}:{}),
        transitions:phase==='RV32I'?counter(m,verified.words,'cpuRetired'):transitions,time:scene.time,scene,verified:true});
    // Keep the requested phase when a worker turn arrives a little late.
    // Resetting to time+period every capture accumulates overshoot (e.g.
    // eight-ms opportunities turn60Hz into24-ms spacing). Missed slots are
    // skipped, never replayed, and denied observations never advance due.
    context.check();commitGeometryOpportunity(context,opportunity);
}
async function transition(m,name,action,o,context,{scoring=false,committed}={}){
    context.check();const t=context.timings,started=clock(),ioBefore=t.coordinateReadMs+t.coordinateWriteVerifyMs;
    action();const elapsed=clock()-started;t.phaseMs+=elapsed;
    if(scoring)t.validationMs+=elapsed;
    if(o.execution==='reference'||!volume(m))t.unclassifiedMs+=elapsed;else t.neuralMs+=Math.max(0,elapsed-(t.coordinateReadMs+t.coordinateWriteVerifyMs-ioBefore));
    context.executedTransitions++;if(scoring)context.evaluationTransitions++;
    committed?.();if(!scoring)audit(o,m,name);context.check();
    if(context.executedTransitions%o.yieldEvery===0||o.execution!=='reference'&&clock()-context.lastYieldTime>=4){await yieldTurn(o);context.lastYieldTime=clock();context.check();publishGeometry(m,name,scoring,o,context);context.check();}
}
async function forwardOperation(m,ids,target,o,context,scoring=false){
    await transition(m,'INPUT',()=>phaseInput(m,ids,target),o,context,{scoring});
    await transition(m,'HIDDEN',()=>phaseHidden(m),o,context,{scoring});
    await transition(m,'OUTPUT',()=>phaseOutput(m),o,context,{scoring});
}
function working(m,dataBytes=0){
    // Reserve clone + evaluator + replaced positions, capture/projection and
    // verification buffers simultaneously. This is a conservative typed-array
    // estimate, not observed heap/RSS or a claim about garbage collection.
    return 3*S.sceneBytes(m.scene)+(guest(m)?3*Paged.stats(m.memory).coordinateBytes:0)+(m.files?3*Paged.stats(m.files).coordinateBytes:0)+(m.tensor?3*tensorAPI(m.tensor).stats(m.tensor).coordinateBytes:0)+m.scene.geometry.count*(volume(m)?256:128)+layout(m).requiredCells*32
        +m.hidden*(m.context*2+m.vocab.length+4)*8+dataBytes;
}
export function forward(original,values,opts={}){
    const o=options(opts),began=clock(),m=cloneModel(original),before=describe(m),ids=tokens(m,values);runForward(m,ids,65535,()=>guard(o),o);
    return {model:m,status:'PASS',...outcome(m),updates:0,cpuMs:clock()-began,transitions:3,workingBytes:working(m),history:[],before,after:describe(m)};
}
export async function predictAsync(original,values,opts={}){
    const o=options(opts),context=operation(o);guard(o);const m=cloneModel(original),previous=m.scene.geometry.localPositions,previousTensor=m.tensor;let before=null;
    let release=()=>{};
    try{
        context.check();release=prepareRun(m,o,context.timings,true);context.check();
        context.check();before=describe(m);const ids=tokens(m,values);context.check();
        await forwardOperation(m,ids,65535,o,context);const result={model:m,status:'PASS',metricsComplete:true,...outcome(m),updates:0,
            transitions:3,executedTransitions:context.executedTransitions,workingBytes:working(m),history:[],before,after:describe(m)};
        context.check();return {...result,cpuMs:context.elapsed};
    }catch(error){
        if(!(error instanceof BudgetExpired))throw error;m.scene.geometry.localPositions=previous;if(factorLearning(m)||m.sharedFeatures)m.tensor=previousTensor;
        return {model:m,status:'BUDGET',metricsComplete:false,answer:null,next:null,probabilities:null,updates:0,transitions:0,
            executedTransitions:context.executedTransitions,cpuMs:context.elapsedNow(),history:[],before,after:null};
    }finally{release();}
}
// One finite, read-only decision may depend on several predictions from the
// same head. Keep its exclusive coordinate copy and parameter observation for
// that callback only; dynamic INPUT/HIDDEN/OUTPUT still project/read back.
// The predictor exposes outputs, never its mutable model or admission owner.
export async function withPrimaryPredictorAsync(original,callback,opts={}){
    need(typeof callback==='function'&&opts&&typeof opts==='object'&&!Array.isArray(opts)
        &&Object.keys(opts).every(key=>['budgetMs','shouldCancel','maxPredictions','yieldEvery','now'].includes(key)),
        'GEOMETRIC_PREDICTOR_OPTIONS_INVALID');
    need(!guest(original),'GEOMETRIC_GUEST_LEARNING_VIEW_REQUIRED');
    const maxPredictions=integer(opts.maxPredictions??3,1,32,'GEOMETRIC_PREDICTOR_LIMIT_INVALID');
    need(Number.isFinite(opts.budgetMs??4500)&&(opts.budgetMs??4500)>0&&(opts.budgetMs??4500)<=15000,
        'GEOMETRIC_PREDICTOR_OPTIONS_INVALID');
    need(opts.shouldCancel===undefined||typeof opts.shouldCancel==='function','GEOMETRIC_CALLBACK_INVALID');
    const shouldCancel=opts.shouldCancel;
    let m=null,context=null,release=()=>{},accepting=true,closed=false,busy=false,pending=null,count=0,exhausted=false;
    const o=options({...opts,budgetMs:opts.budgetMs??4500,shouldCancel:()=>closed||shouldCancel?.()});
    context=operation(o);
    try{
        // No callback can obtain or mutate this exclusive source snapshot.
        // Full admission and this independent capture are synchronous. No
        // callback/yield can change the admitted source between them. The
        // tensor's canonical descriptor/pages need one complete observer,
        // rather than cloneMatrix repeating it before copying identical bits.
        validateModel(original);m=cloneUnchecked(original,true,true);context.check();
        release=prepareRun(m,o,context.timings,true,true,true);context.check();
        const workingBytes=working(m);
        const predict=values=>{
            need(accepting&&!closed,'GEOMETRIC_PREDICTOR_CLOSED');
            need(!busy,'GEOMETRIC_PREDICTOR_BUSY');
            need(count<maxPredictions&&!exhausted,'GEOMETRIC_PREDICTOR_LIMIT_INVALID');
            const ids=tokens(m,values);count++;busy=true;
            const work=(async()=>{
                const previous=m.scene.geometry.localPositions,previousTensor=m.tensor,
                    beforeTransitions=context.executedTransitions,began=context.elapsedNow();
                try{
                    context.check();await forwardOperation(m,ids,65535,o,context);
                    const result=outcome(m);context.check();
                    return {status:'PASS',metricsComplete:true,...result,updates:0,transitions:3,
                        executedTransitions:context.executedTransitions-beforeTransitions,workingBytes,
                        cpuMs:Math.max(0,context.elapsed-began)};
                }catch(error){
                    if(!(error instanceof BudgetExpired))throw error;
                    m.scene.geometry.localPositions=previous;if(factorLearning(m)||m.sharedFeatures)m.tensor=previousTensor;
                    exhausted=true;return {status:'BUDGET',metricsComplete:false,answer:null,next:null,probabilities:null,
                        updates:0,transitions:0,executedTransitions:context.executedTransitions-beforeTransitions,
                        cpuMs:Math.max(0,context.elapsedNow()-began)};
                }finally{busy=false;}
            })();
            pending=work;work.catch(()=>{});return work;
        };
        const result=await callback(predict);accepting=false;
        // A callback that forgets to await its last prediction cannot leave a
        // live operation writing after its prepared owner has been released.
        if(pending)await pending;
        guard(o);if(!exhausted)context.check();return result;
    }finally{
        accepting=false;closed=true;if(pending)await pending.catch(()=>{});
        release();m=null;context=null;pending=null;
    }
}
// The rolling window is the existing coordinate-backed input register. It
// survives save/reload; there is no separate retained token-history array.
export async function observeAsync(original,values,opts={}){
    validateModel(original);
    need((Array.isArray(values)||ArrayBuffer.isView(values))&&values.length>=1&&values.length<=original.context,'GEOMETRIC_INPUT_INVALID');
    const tail=Array.from(values,value=>integer(typeof value==='string'?original.vocab.indexOf(value):value,0,original.vocab.length-1,'GEOMETRIC_INPUT_INVALID')),
        prior=Array.from(segment(original,read(original).words,'input'));
    return predictAsync(original,[...prior,...tail].slice(-original.context),opts);
}
function split(m,s){
    need(s&&Number.isInteger(s.count)&&s.count>0&&s.count<=8192&&s.context===m.context,'GEOMETRIC_DATASET_INVALID');
    need(s.contexts instanceof Uint16Array&&s.contexts.length===s.count*m.context&&s.targets instanceof Uint16Array&&s.targets.length===s.count,'GEOMETRIC_DATASET_INVALID');
    for(const id of s.contexts)integer(id,0,m.vocab.length-1,'GEOMETRIC_DATASET_TOKEN_INVALID');for(const id of s.targets)integer(id,0,m.vocab.length-1,'GEOMETRIC_DATASET_TOKEN_INVALID');
    if(s.groups!==undefined)need(Array.isArray(s.groups)&&s.groups.length===s.count&&s.groups.every(group=>typeof group==='string'&&/^[a-z][a-z0-9_]{0,31}$/.test(group)),'GEOMETRIC_DATASET_GROUP_INVALID');
    return {count:s.count,context:m.context,contexts:s.contexts.slice(),targets:s.targets.slice(),...(s.groups?{groups:[...s.groups]}:{})};
}
function evalOn(m,s,check=()=>{}){
    const copy=cloneUnchecked(m),lossTerms=new Float64Array(s.count),correctTerms=new Uint8Array(s.count);let loss=0,correct=0;
    for(let i=0;i<s.count;i++){check();runForward(copy,s.contexts.subarray(i*s.context,(i+1)*s.context));const {words}=read(copy),target=s.targets[i];
        // Quantized probabilities are the actual machine output. The floor is
        // declared only for finite cross entropy, never used for predictions.
        const term=-Math.log(Math.max(1/SCALE,segment(copy,words,'probabilities')[target]/SCALE)),right=segment(copy,words,'answer')[0]===target?1:0;
        lossTerms[i]=term;correctTerms[i]=right;loss+=term;correct+=right;}
    return {loss:loss/s.count,accuracy:correct/s.count,examples:s.count,...scoreGroups(s,lossTerms,correctTerms)};
}
function scoreGroups(s,lossTerms,correctTerms){
    if(!s.groups)return {};
    const groupedMetrics={};
    for(let i=0;i<s.count;i++){const name=s.groups[i];if(!Object.hasOwn(groupedMetrics,name))groupedMetrics[name]={loss:0,accuracy:0,examples:0};
        const g=groupedMetrics[name];g.loss+=lossTerms[i];g.accuracy+=correctTerms[i];g.examples++;}
    for(const g of Object.values(groupedMetrics)){g.loss/=g.examples;g.accuracy/=g.examples;}
    return {groupedMetrics,perExampleLosses:lossTerms};
}
export function retentionCheck(before,after,{absolute=.05,relative=.10}={}){
    need(Number.isFinite(absolute)&&absolute>=0&&Number.isFinite(relative)&&relative>=0,'GEOMETRIC_RETENTION_OPTIONS_INVALID');
    const names=Object.keys(before?.groupedMetrics??{}),rejected=[];
    for(const name of names){const a=before.groupedMetrics[name],b=after?.groupedMetrics?.[name];
        if(!b||a.examples!==b.examples||!Number.isFinite(a.loss)||!Number.isFinite(b.loss)||b.loss>a.loss+Math.max(absolute,a.loss*relative))rejected.push(name);}
    return {accepted:rejected.length===0,rejected,toleranceAbsolute:absolute,toleranceRelative:relative};
}
export function evaluate(m,s){validateModel(m);return evalOn(m,split(m,s));}
// Score previews carry only coordinates, never a replacement model/archive.
// This synchronous boundary independently reads every source/candidate point;
// no decoded parameter array or admission certificate survives the call.
export function admitScoreGeometry(m,s,event,examples){
    const code='GEOMETRIC_VALIDATION_GEOMETRY_INVALID',keys=['phase','hidden','scoring','scoringLabel','updates','transitions','time','scene','verified',
        ...(m.sharedFeatures?['tensor','sharedFeatures']:[])];
    need(event&&typeof event==='object'&&Object.keys(event).length===keys.length&&Object.keys(event).every(key=>keys.includes(key))
        &&event.verified===true&&event.scoring===true&&event.scoringLabel==='evaluation'&&event.updates===0
        &&event.hidden===m.hidden&&['INPUT','HIDDEN','OUTPUT'].includes(event.phase),code);
    need(volume(m)&&!guest(m),code);const sourceSnapshot=shape(m,true),source=read(m,false,true,false,sourceSnapshot);checkWords(m,source.words);
    const data=split(m,s);integer(examples,0,data.count-1,code);
    need(event.time===m.scene.time&&event.scene?.time===m.scene.time&&event.scene.schema===m.scene.schema
        &&JSON.stringify(event.scene.roles)===JSON.stringify(m.scene.roles),code);
    if(m.sharedFeatures)need(sameTensorBytes(m.tensor,event.tensor)
        &&JSON.stringify(m.sharedFeatures)===JSON.stringify(event.sharedFeatures),code);
    const candidate={...m,scene:event.scene,...(m.sharedFeatures?{tensor:event.tensor,sharedFeatures:event.sharedFeatures}:{})},
        snapshot=shape(candidate,true),observed=read(candidate,false,true,false,snapshot);checkWords(candidate,observed.words);
    const original=m.scene.geometry,g=event.scene.geometry;
    for(const key of Object.keys(original))if(key!=='localPositions'){
        if(S.GEOMETRY_ARRAY_FIELDS.includes(key))need(sameFloatBytes(original[key],g[key]),code);
        else need(Object.is(original[key],g[key]),code);
    }
    const l=layout(m),phase=['INPUT','HIDDEN','OUTPUT'].indexOf(event.phase)+1,
        changed=['input','hidden','logits','probabilities','answer','target','stage','transitions'],mutable=new Uint8Array(l.requiredCells);
    for(const name of changed){const part=l.segments[name];mutable.fill(1,part.offset,part.offset+part.length);}
    for(let i=0;i<source.words.length;i++)if(!mutable[i])need(source.words[i]===observed.words[i],code);
    need(segment(candidate,observed.words,'stage',l)[0]===phase&&segment(candidate,observed.words,'target',l)[0]===65535
        &&event.transitions===counter(candidate,observed.words,'transitions',l)
        &&event.transitions===counter(m,source.words,'transitions',l)+examples*3+phase,code);
    const input=segment(candidate,observed.words,'input',l);
    for(let i=0;i<input.length;i++)need(input[i]===data.contexts[examples*m.context+i],code);
    {
        const masks=new Uint16Array(original.count*3);
        for(let index=0;index<mutable.length;index++)if(mutable[index]){
            let bit=index*16,written=0;while(written<16){const at=Math.floor(bit/12),shift=bit%12,take=Math.min(16-written,12-shift);
                masks[at]|=((1<<take)-1)<<shift;written+=take;bit+=take;}
        }
        for(let point=0;point<original.count;point++){
            const at=point*3;for(let axis=0;axis<3;axis++)need(((source.observed.axisWords[at+axis]^observed.observed.axisWords[at+axis])&~masks[at+axis])===0,code);
            // A mixed packed point may move for an allowed register, but all
            // its immutable neighbor bits above still come from fresh reads.
            if(!(masks[at]|masks[at+1]|masks[at+2])){
                const id=cellId(m,point),offset=id*3;
                for(let axis=0;axis<3;axis++)need(Object.is(original.localPositions[offset+axis],g.localPositions[offset+axis]),code);
            }
        }
    }
    const scene={...event.scene,geometry:{...g},...(event.scene.roles?{roles:{...event.scene.roles}}:{})};
    for(const field of S.GEOMETRY_ARRAY_FIELDS)scene.geometry[field]=g[field].slice();
    return {...event,scene,...(m.sharedFeatures?{sharedFeatures:{...event.sharedFeatures},
        tensor:{...event.tensor,memory:Paged.cloneMemory(event.tensor.memory,{admitted:true})}}:{})};
}
async function evalOnAsync(m,s,o,context,progress,label,alreadyOwned=false){
    const copy=alreadyOwned?m:cloneUnchecked(m),previousLabel=context.scoringLabel;let loss=0,correct=0;context.scoringLabel=label;
    const lossTerms=o.scoreTerms||s.groups?new Float64Array(s.count):null,correctTerms=lossTerms?new Uint8Array(s.count):null;
    let release=()=>{};
    try{
    context.check();release=prepareRun(copy,o,context.timings,true,s.count<=64);context.check();
    context.check();progress.totalExamples=s.count;
    for(let i=0;i<s.count;i++){
        await forwardOperation(copy,s.contexts.subarray(i*s.context,(i+1)*s.context),65535,o,context,true);context.check();
        const {words}=readPhase(copy,'SCORE',['probabilities','answer']),target=s.targets[i];context.check();
        const term=-Math.log(Math.max(1/SCALE,segment(copy,words,'probabilities')[target]/SCALE)),right=segment(copy,words,'answer')[0]===target?1:0;
        loss+=term;correct+=right;if(lossTerms){lossTerms[i]=term;correctTerms[i]=right;}
        progress.examples=i+1;o.onScoreProgress?.({phase:label,examples:i+1,totalExamples:s.count});context.check();
    }
    context.check();progress.complete=true;
    return {loss:loss/s.count,accuracy:correct/s.count,examples:s.count,...(lossTerms?{lossTerms,correctTerms,...scoreGroups(s,lossTerms,correctTerms)}:{})};
    }finally{release();context.scoringLabel=previousLabel;}
}
export async function evaluateAsync(m,s,opts={}){
    const o=options(opts),context=operation(o),progress={examples:0,totalExamples:s?.count??0,complete:false};guard(o);const model=cloneModel(m);
    try{
        context.check();const owned=split(model,s);context.check();
        return await evaluatePreparedScore(model,owned,o,context,progress);
    }catch(error){
        if(!(error instanceof BudgetExpired))throw error;
        return {status:'BUDGET',metricsComplete:false,loss:null,accuracy:null,examples:progress.examples,totalExamples:progress.totalExamples,
            transitions:context.executedTransitions,cpuMs:context.elapsedNow()};
    }finally{ownedScoreOptions.delete(o);}
}
async function evaluatePreparedScore(model,owned,o,context,progress){
    // Both callers own and admit the complete primary state and split first.
    if(owned.count<=64&&boundedScoreWorker(o))ownedScoreOptions.add(o);
    const result=await evalOnAsync(model,owned,o,context,progress,'evaluation',true);context.check();
    return {...result,status:'PASS',metricsComplete:true,totalExamples:owned.count,transitions:context.executedTransitions,cpuMs:context.elapsed,timings:{...context.timings}};
}
// One score-only worker belongs to this page's existing machine. It receives
// frozen coordinate snapshots; only the main owner may adopt/checkpoint state.
let validationLane=null,validationUnavailable=false;
export function releaseValidationWorker({idleOnly=false}={}){
    if(idleOnly&&validationLane?.busy)return false;
    validationLane?.dispose();validationLane=null;validationUnavailable=false;return true;
}
function parallelValidation(o){return !o.onPhase&&!validationUnavailable&&typeof globalThis.Worker==='function'
    &&(o.validationExecution==='parallel'||o.validationExecution==='auto'&&o.execution!=='reference');}
function addScoringWork(parent,task,transitions){
    need(Number.isInteger(transitions)&&transitions>=task.accounted,'GEOMETRIC_VALIDATION_COUNTER_INVALID');
    const extra=transitions-task.accounted;parent.executedTransitions+=extra;parent.evaluationTransitions+=extra;task.accounted=transitions;
}
function scoreContext(parent){
    const child={executedTransitions:0,evaluationTransitions:0,branchUpdates:parent.branchUpdates,scoringLabel:null,
        timings:parent.timings,lastYieldTime:clock(),check:()=>parent.check()};
    Object.defineProperty(child,'lastGeometryTime',{get:()=>parent.lastGeometryTime,set:value=>{parent.lastGeometryTime=value;}});
    Object.defineProperty(child,'nextGeometryTime',{get:()=>parent.nextGeometryTime,set:value=>{parent.nextGeometryTime=value;}});return child;
}
function startScoring(m,s,o,parent,progress,label,{terms=false,notify}={}){
    if(!parallelValidation(o))return null;parent.check();
    const snapshot=cloneUnchecked(m),remaining=o.budgetMs?Math.max(0,o.budgetMs-parent.elapsed):0;
    if(o.budgetMs&&!remaining)throw new BudgetExpired();
    const task={snapshot,split:s,label,progress,accounted:0,done:false,job:null,
        geometryActive:false,geometryOpportunity:null,branchUpdates:parent.branchUpdates};
    validationLane??=createValidationLane();
    task.job=validationLane.start(snapshot,s,{budgetMs:remaining,yieldEvery:o.yieldEvery,execution:o.execution,scoreTerms:terms||!!s.groups,
        ...(label==='after'&&volume(m)&&!guest(m)&&o.onGeometryPhase?{geometryHz:o.geometryHz,shouldPublishGeometry:()=>{
            task.geometryOpportunity=task.geometryActive&&!task.done?geometryOpportunity(o,parent):null;
            return task.geometryOpportunity!==null;
        }}:{}),
        onProgress:event=>{
            progress.examples=event.examples;addScoringWork(parent,task,event.transitions);
            if(notify)notify(event.examples);else o.onScoreProgress?.({phase:label,examples:event.examples,totalExamples:s.count,parallel:true,
                concurrent:label==='before'&&task.trainingActive!==false});
            if(event.geometry&&task.geometryActive&&!task.done&&task.geometryOpportunity){
                // This is a fresh, independently admitted score-worker scene,
                // not the learner's mutable branch. Only the after-score tail
                // may use it, through the same cadence and delivery credit.
                const opportunity=task.geometryOpportunity;task.geometryOpportunity=null;parent.check();
                o.onGeometryPhase({...event.geometry,scoringLabel:'after',updates:task.branchUpdates});
                parent.check();commitGeometryOpportunity(parent,opportunity);
            }
        }});
    return task.job?task:null;
}
async function finishScoring(task,o,parent,{terms=false,notify}={}){
    let timer=null;
    try{
        const result=await new Promise((resolve,reject)=>{
            const poll=()=>{try{parent.check();timer=setTimeout(poll,4);}catch(error){task.job.cancel(error.message);reject(error);}};
            poll();task.job.promise.then(resolve,reject);
        });
        addScoringWork(parent,task,result.transitions);parent.check();
        task.progress.examples=result.examples;task.progress.complete=result.metricsComplete===true;task.done=true;
        if(result.status!=='PASS'||!result.metricsComplete)throw new BudgetExpired();
        const out={loss:result.loss,accuracy:result.accuracy,examples:result.examples};
        if(terms||task.split.groups){out.lossTerms=result.lossTerms;out.correctTerms=result.correctTerms;Object.assign(out,scoreGroups(task.split,result.lossTerms,result.correctTerms));}return out;
    }catch(error){
        parent.check();
        if(error.validationTransport&&error.code==='GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE'&&o.validationExecution==='auto'){
            validationUnavailable=true;task.fallback=true;const child=scoreContext(parent),localProgress={examples:0,totalExamples:task.split.count,complete:false};
            try{
                const out=await evalOnAsync(task.snapshot,task.split,{...o,scoreTerms:terms||!!task.split.groups,
                    onGeometryPhase:task.geometryActive?o.onGeometryPhase:undefined,
                    onScoreProgress:event=>{
                        localProgress.examples=event.examples;
                        if(notify)notify(event.examples);else o.onScoreProgress?.({...event,parallel:false});
                    }},child,localProgress,task.label);
                task.progress.examples=localProgress.examples;task.progress.complete=true;task.done=true;return out;
            }finally{addScoringWork(parent,task,task.accounted+child.executedTransitions);}
        }
        throw error;
    }finally{if(timer!==null)clearTimeout(timer);}
}
function scorePart(s,start,end){return {count:end-start,context:s.context,contexts:s.contexts.slice(start*s.context,end*s.context),targets:s.targets.slice(start,end),...(s.groups?{groups:s.groups.slice(start,end)}:{})};}
async function scoreAfter(m,s,o,parent,progress,tasks){
    if(!parallelValidation(o)||s.count<2)return evalOnAsync(m,s,o,parent,progress,'after');
    const middle=Math.ceil(s.count/2),left=scorePart(s,0,middle),right=scorePart(s,middle,s.count),counts=[0,0];
    const notify=side=>examples=>{counts[side]=examples;progress.examples=counts[0]+counts[1];
        o.onScoreProgress?.({phase:'after',examples:progress.examples,totalExamples:s.count,parallel:true});};
    const remoteProgress={examples:0,totalExamples:right.count,complete:false},
        remote=startScoring(m,right,o,parent,remoteProgress,'after',{terms:true,notify:notify(1)});
    if(!remote)return evalOnAsync(m,s,o,parent,progress,'after');tasks.push(remote);
    const child=scoreContext(parent),localProgress={examples:0,totalExamples:left.count,complete:false};let a;
    try{a=await evalOnAsync(m,left,{...o,scoreTerms:true,onScoreProgress:event=>notify(0)(event.examples)},child,localProgress,'after');}
    finally{parent.executedTransitions+=child.executedTransitions;parent.evaluationTransitions+=child.evaluationTransitions;}
    let b;remote.geometryActive=!!o.onGeometryPhase;
    // The local shard has finished. Enable actual remote observations only
    // now; an earlier scoring snapshot must never roll back live SGD views.
    remote.job.setGeometryActive(remote.geometryActive);
    try{b=await finishScoring(remote,o,parent,{terms:true,notify:notify(1)});parent.check();}
    finally{remote.geometryActive=false;remote.geometryOpportunity=null;remote.job.setGeometryActive(false);}
    // Sum individual terms in the original example order, not sums of shards.
    const lossTerms=new Float64Array(s.count),correctTerms=new Uint8Array(s.count);lossTerms.set(a.lossTerms);lossTerms.set(b.lossTerms,middle);correctTerms.set(a.correctTerms);correctTerms.set(b.correctTerms,middle);
    let loss=0,correct=0;for(let i=0;i<s.count;i++){loss+=lossTerms[i];correct+=correctTerms[i];}
    progress.examples=s.count;progress.complete=true;return {loss:loss/s.count,accuracy:correct/s.count,examples:s.count,
        ...(o.scoreTerms||s.groups?{lossTerms,correctTerms,...scoreGroups(s,lossTerms,correctTerms)}:{})};
}
function dataset(m,d){need(d&&Array.isArray(d.vocab)&&d.vocab.join('\0')===m.vocab.join('\0')&&d.context===m.context,'GEOMETRIC_DATASET_VOCAB_INVALID');return {train:split(m,d.train),validation:split(m,d.validation),...(d.test?{test:split(m,d.test)}:{})};}
export async function trainAsync(original,d,opts={}){
    const o=options(opts),context=operation(o);guard(o);const m=cloneModel(original);let data=null;
    try{context.check();data=dataset(m,d);context.check();}
    catch(error){if(!(error instanceof BudgetExpired))throw error;return budgetTraining(m,context,{sampleRound:o.sampleRound,samplingTransitions:0,executedSamplingTransitions:0});}
    // The existing score worker may own one bounded independent growth
    // control. Its source/data are fully admitted above; only scheduling is
    // private here, with sequential validation and no recursive worker.
    if(boundedScoreWorker(o)&&o.validationExecution==='sequential'&&o.steps<=64
        &&data.train.count<=64&&data.validation.count<=64)ownedControlOptions.add(o);
    try{return await trainOperation(m,data,o,context);}finally{ownedControlOptions.delete(o);}
}
async function trainOwnedPrepared(owner,d,o){
    const original=owner.model,context=operation(o);guard(o);
    if(owner.closed)throw new Error('GEOMETRIC_CANCELLED');
    need(ownedArchive(original)?.owner===owner,'GEOMETRIC_OWNED_STATE_INVALID');
    const m=cloneUnchecked(original);let data=null;
    try{context.check();data=dataset(m,d);context.check();}
    catch(error){if(!(error instanceof BudgetExpired))throw error;return budgetTraining(m,context,{sampleRound:o.sampleRound,samplingTransitions:0,executedSamplingTransitions:0});}
    return trainOperation(m,data,o,context);
}
function budgetTraining(m,context,details={}){
    return {model:m,status:'BUDGET',metricsComplete:false,answer:null,next:null,probabilities:null,updates:0,history:[],before:null,after:null,
        transitions:0,evaluationTransitions:context.evaluationTransitions,executedTransitions:context.executedTransitions,
        ...details,cpuMs:context.elapsedNow()};
}
async function trainOperation(m,data,o,context){
    const startTransitions=context.executedTransitions,startEvaluations=context.evaluationTransitions,
        scoreProgress={before:{examples:0,totalExamples:data.validation.count,complete:false},after:{examples:0,totalExamples:data.validation.count,complete:false}};
    let before=null,after=null,updates=0,samplingTransitions=0,executedSamplingTransitions=0,release=()=>{},beforeTask=null,windowRestored=false,initialInput=null;
    const history=[],tasks=[],initialPositions=m.scene.geometry.localPositions,initialTensor=m.tensor,feedbackSums=Object.create(null),feedbackCounts=Object.create(null);context.branchUpdates=0;
    const dataBytes=Object.values(data).reduce((n,s)=>n+s.contexts.byteLength+s.targets.byteLength,0);
    const details=()=>({updates,history,before,scoreProgress,sampleRound:o.sampleRound,samplingTransitions,executedSamplingTransitions,
        workingBytes:working(m,dataBytes)+(tasks.length?4*(S.sceneBytes(m.scene)+(m.files?Paged.stats(m.files).coordinateBytes:0)):0),transitions:updates*4+samplingTransitions+(windowRestored?1:0),windowRestored,
        evaluationTransitions:context.evaluationTransitions-startEvaluations,executedTransitions:context.executedTransitions-startTransitions,
        validationExecution:tasks.some(task=>task.fallback)?'sequential-fallback':tasks.length?'parallel':'sequential',workCountersComplete:tasks.every(task=>task.done||task.job.result),
        trainingFeedback:{counts:{...feedbackCounts},losses:Object.fromEntries(Object.keys(feedbackCounts).map(name=>[name,feedbackSums[name]/feedbackCounts[name]]))},
        timings:{...context.timings,scope:'Measured local phase work; validationMs overlaps phase totals. Excludes remote scoring, transport, rendering, admission and idle time.'},
        workingBytesScope:'Conservative explicit typed-buffer estimate; excludes JavaScript objects, runtime and rendering.'});
    try{
        context.check();release=prepareRun(m,o,context.timings,true);context.check();const firstSteps=counter(m,readPhase(m,'STEPS',['steps']).words,'steps');context.check();
        if(o.preserveWindow)initialInput=segment(m,readPhase(m,'SAVED_WINDOW',['input']).words,'input').slice();
        beforeTask=startScoring(m,data.validation,o,context,scoreProgress.before,'before');if(beforeTask)tasks.push(beforeTask);
        else{before=await evalOnAsync(m,data.validation,o,context,scoreProgress.before,'before');history.push({step:firstSteps,...before});}
        if(o.sampleRound&&o.steps){await transition(m,'SAMPLE_ROUND',()=>phaseSampleRound(m,o.sampleRound),o,context,
            {committed:()=>{samplingTransitions=1;executedSamplingTransitions=1;}});}
        for(let step=0;step<o.steps;step++){
            context.check();const previous=m.scene.geometry.localPositions,previousTensor=m.tensor;let committed=false;
            try{
                const {words}=readPhase(m,'RNG',['rng']),r={value:counter(m,words,'rng')},index=Math.floor(random(r)*data.train.count);context.check();
                await forwardOperation(m,data.train.contexts.subarray(index*m.context,(index+1)*m.context),data.train.targets[index],o,context);
                let feedback=null;
                await transition(m,'SGD',()=>{const result=phaseSGD(m,o.learningRate,r.value,!!data.train.groups);
                    if(data.train.groups)feedback={group:data.train.groups[index],loss:result.sampleLoss};},o,context,{committed:()=>{updates++;context.branchUpdates=updates;committed=true;}});
                if(feedback){feedbackSums[feedback.group]=(feedbackSums[feedback.group]??0)+feedback.loss;feedbackCounts[feedback.group]=(feedbackCounts[feedback.group]??0)+1;}
                o.onProgress?.({updates,steps:firstSteps+updates,transitions:updates*4+samplingTransitions});context.check();
            }catch(error){if(!committed){m.scene.geometry.localPositions=previous;if(factorLearning(m)||m.sharedFeatures)m.tensor=previousTensor;}throw error;}
        }
        if(beforeTask){beforeTask.trainingActive=false;before=await finishScoring(beforeTask,o,context);history.unshift({step:firstSteps,...before});}
        after=await scoreAfter(m,data.validation,o,context,scoreProgress.after,tasks);history.push({step:firstSteps+updates,...after});
        if(o.preserveWindow&&updates)await transition(m,'RESTORE_WINDOW',()=>{
            const source=readPhase(m,'RESTORE_WINDOW',[],['input','transitions']);segment(m,source.words,'input').set(initialInput);
            writePhase(m,source,{countTransition:true});
        },o,context,{committed:()=>{windowRestored=true;}});
        const result={model:m,status:'PASS',metricsComplete:true,...outcome(m),...details(),after};context.check();return {...result,cpuMs:context.elapsed};
    }catch(error){
        if(!(error instanceof BudgetExpired))throw error;
        for(const task of tasks)if(task.job.result)addScoringWork(context,task,task.job.result.transitions);
        if(!updates){m.scene.geometry.localPositions=initialPositions;if(factorLearning(m)||m.sharedFeatures)m.tensor=initialTensor;samplingTransitions=0;}
        return budgetTraining(m,context,{...details(),history:history.slice(0,before?1:0),after:null});
    }finally{for(const task of tasks)if(!task.job.settled)task.job.cancel('GEOMETRIC_CANCELLED');release();}
}
export function resizeScene(original,scene){
    validateModel(original);need(scene?.geometry?.count>=(volume(original)?requiredPoints(original.hidden,original.vocab.length,original.machine,original.context):requiredCells(original.hidden,original.vocab.length,null,original.context)),'GEOMETRIC_CAPACITY_EXCEEDED');
    const words=read(original).words,m={...original,...cloneShared(original),vocab:[...original.vocab],scene:template(scene,volume(original)),...(original.language?{language:cloneLanguage(original.language)}:{}),...(original.machine?{machine:{...original.machine}}:{}),...(guest(original)?{memory:Paged.cloneMemory(original.memory)}:{}),...(original.files?{files:cloneFiles(original)}:{}),...(original.tensor?{tensor:tensorAPI(original.tensor).cloneMatrix(original.tensor,{pose:observeGeometry(original.scene.geometry,original.scene.time).pose})}:{})};
    if(volume(original)&&scene.geometry.clouds===original.scene.geometry.clouds&&scene.geometry.pointsPerCloud===original.scene.geometry.pointsPerCloud)
        m.scene.geometry.localPositions=original.scene.geometry.localPositions.slice();
    write(m,words);return validateModel(inheritOwnedModel(original,m));
}
export function migrateModel(original){
    validateModel(original);if(volume(original))return cloneUnchecked(original);
    const words=read(original).words,m={...original,schema:MODEL_SCHEMA,axisBits:12,vocab:[...original.vocab],scene:template(original.scene,true)};
    write(m,words);return validateModel(m);
}
export function resizeContext(original,context,{scene}={}){
    integer(context,CONTEXT,MAX_CONTEXT,'GEOMETRIC_CONTEXT_INVALID');
    validateModel(original);need(context>=original.context,'GEOMETRIC_CONTEXT_SHRINK_FORBIDDEN');
    const source=volume(original)?original:migrateModel(original);
    if(context===source.context)return scene?resizeScene(source,scene):cloneModel(source);
    const old=read(source).words,m={...cloneUnchecked(source),context,...(scene?{scene:template(scene,true)}:{})},l=layout(m);
    need(requiredPoints(m.hidden,m.vocab.length,m.machine,context)<=m.scene.geometry.count,'GEOMETRIC_CAPACITY_EXCEEDED');
    const next=new Uint32Array(l.requiredCells),oldWidth=source.context*2,newWidth=context*2;
    for(const name of Object.keys(l.segments))if(!['inputW','input'].includes(name))segment(m,next,name).set(segment(source,old,name));
    const previous=segment(source,old,'inputW'),weights=segment(m,next,'inputW');
    for(let i=0;i<m.hidden;i++)weights.set(previous.subarray(i*oldWidth,(i+1)*oldWidth),i*newWidth+newWidth-oldWidth);
    const input=segment(m,next,'input'),padding=m.vocab.indexOf(' ');input.fill(padding>=0?padding:0);input.set(segment(source,old,'input'),context-source.context);
    write(m,next);return validateModel(m);
}
export function inspectPoint(m,id){
    validateModel(m);integer(id,0,m.scene.geometry.count-1,'GEOMETRIC_POINT_INVALID');const source=read(m,false,true),local=Array.from(m.scene.geometry.localPositions.subarray(id*3,id*3+3));
    const result={pointId:id,localPosition:local,worldPosition:Array.from(source.snapshot.positions.subarray(id*3,id*3+3))};
    if(volume(m)){const g=m.scene.geometry,point=(id%g.pointsPerCloud)*g.clouds+Math.floor(id/g.pointsPerCloud);
        result.cubePosition=Array.from(source.observed.cubePositions.subarray(id*3,id*3+3));result.physicalGrid=Array.from(source.observed.physicalGrid.subarray(point*3,point*3+3));
        result.logicalGrid=Array.from(source.observed.axisWords.subarray(point*3,point*3+3));}
    return result;
}
export function readGeometricRelation(m,query){
    // Admission protects the existing saved machine. The native read itself
    // uses observed positions directly, not the admitted words or token IDs.
    validateModel(m);return readTernaryRelation(observeGeometry(m.scene.geometry,m.scene.time),query);
}
export function readGeometricRelations(m,queries){
    validateModel(m);return readTernaryRelations(observeGeometry(m.scene.geometry,m.scene.time),queries);
}
export function editPoint(original,id,localXYZ){
    validateModel(original);need(volume(original),'GEOMETRIC_VOLUME_REQUIRED');integer(id,0,original.scene.geometry.count-1,'GEOMETRIC_POINT_INVALID');
    const candidate=cloneUnchecked(original),snapped=V.snapPosition(localXYZ);candidate.scene.geometry.localPositions.set(snapped.position,id*3);
    return validateModel(candidate);
}
function processorRequired(m){need(processor(m),'GEOMETRIC_PROCESSOR_REQUIRED');}
function unsignedPair(values,index=0){return (values[index]+values[index+1]*65536)>>>0;}
function setPair(values,index,value){values[index]=value&65535;values[index+1]=value>>>16;}
function processorSummary(m,words,knownLayout=null){
    const l=knownLayout??preparedRuns.get(m)?.layout??layout(m),registers=segment(m,words,'cpuRegisters',l);
    return {pc:unsignedPair(segment(m,words,'cpuPC',l)),x10:unsignedPair(registers,20),
        trapCode:segment(m,words,'cpuTrapCode',l)[0],trapValue:unsignedPair(segment(m,words,'cpuTrapValue',l)),
        retired:counter(m,words,'cpuRetired',l),ramBytes:m.machine.ramBytes};
}
function processorSnapshot(m,words){
    const registers=new Uint32Array(32),raw=segment(m,words,'cpuRegisters'),source=guest(m)?null:segment(m,words,'cpuRAM'),ram=new Uint8Array(guest(m)?0:m.machine.ramBytes);
    for(let i=0;i<32;i++)registers[i]=unsignedPair(raw,i*2);
    for(let i=0;i<ram.length;i++)ram[i]=(source[i>>>1]>>>((i&1)*8))&255;
    return {...processorSummary(m,words),registers,ram,...(guest(m)?{pagedMemory:Paged.stats(m.memory),devices:segment(m,words,'cpuDevices').slice()}: {})};
}
export function attachProgram(original,instructions,{ramBytes=1024,entry=0}={}){
    validateModel(original);const machine={schema:PROCESSOR_SCHEMA,ramBytes};processorWords(machine,true);
    need(instructions instanceof Uint32Array&&instructions.buffer instanceof ArrayBuffer&&instructions.length>0&&instructions.length*4<=ramBytes,'GEOMETRIC_PROCESSOR_PROGRAM_INVALID');
    integer(entry,0,ramBytes-4,'GEOMETRIC_PROCESSOR_ENTRY_INVALID');need(entry%4===0,'GEOMETRIC_PROCESSOR_ENTRY_INVALID');
    const base=volume(original)?cloneUnchecked(original):migrateModel(original),old=read(base).words;
    need(requiredPoints(base.hidden,base.vocab.length,machine,base.context)<=base.scene.geometry.count,'GEOMETRIC_CAPACITY_EXCEEDED');
    const m={...base,schema:MACHINE_MODEL_SCHEMA,machine};delete m.memory;const words=new Uint32Array(layout(m).requiredCells);
    words.set(old.subarray(0,layout(m).neuralCells));setPair(segment(m,words,'cpuPC'),0,entry);
    const ram=segment(m,words,'cpuRAM');for(let i=0;i<instructions.length;i++)setPair(ram,i*2,instructions[i]);
    write(m,words);return validateModel(m);
}
export function inspectProcessor(m){shape(m);processorRequired(m);const {words}=read(m,false,true);checkWords(m,words);return processorSnapshot(m,words);}

export function attachGuest(original,image,{ramBytes=16*1024*1024,entry=4096,clockHz=1000000,assetBytes=0,assetHash=''}={}){
    validateModel(original);need(image instanceof Uint8Array&&image.buffer instanceof ArrayBuffer&&image.length>0&&image.length<=2*1024*1024,'GEOMETRIC_GUEST_IMAGE_INVALID');
    const machine={schema:GUEST_PROCESSOR_SCHEMA,ramBytes,clockHz,assetBytes,assetHash};processorWords(machine,true);
    need(!original.files?.pages.length||ramBytes===FILE_MEMORY_START+FILE_MEMORY_BYTES,'GEOMETRIC_FILES_RAM_INVALID');
    integer(entry,0,ramBytes-image.length,'GEOMETRIC_PROCESSOR_ENTRY_INVALID');need(entry%4===0,'GEOMETRIC_PROCESSOR_ENTRY_INVALID');
    need(!original.files?.pages.length||entry+image.length<=FILE_MEMORY_START,'GEOMETRIC_FILES_IMAGE_OVERLAP');
    const base=volume(original)?cloneUnchecked(original):migrateModel(original),old=read(base).words,
        m={...base,schema:GUEST_MODEL_SCHEMA,machine,memory:Paged.createMemory({byteLength:ramBytes})};
    if(base.files?.pages.length)m.memory.pages=base.files.pages;
    delete m.files;
    need(requiredPoints(m.hidden,m.vocab.length,machine,m.context)<=m.scene.geometry.count,'GEOMETRIC_CAPACITY_EXCEEDED');
    const words=new Uint32Array(layout(m).requiredCells);words.set(old.subarray(0,layout(m).neuralCells));
    setPair(segment(m,words,'cpuPC'),0,entry);setPair(segment(m,words,'cpuRegisters'),4,(original.files?.pages.length?FILE_MEMORY_START:ramBytes)-16);
    write(m,words);
    const memory=Paged.prepareMemory(m.memory,observeGeometry(m.scene.geometry,m.scene.time).pose,{admitted:true});
    try{Paged.loadBytes(memory,entry,image);}finally{Paged.releaseMemory(memory);}
    return validateModel(m);
}
export function readGuestMemory(m,address,length){
    validateModel(m);need(guest(m),'GEOMETRIC_GUEST_REQUIRED');integer(length,0,1024*1024,'GEOMETRIC_GUEST_READ_INVALID');
    const memory=Paged.prepareMemory(m.memory,observeGeometry(m.scene.geometry,m.scene.time).pose,{admitted:true});
    try{return Paged.readBytes(memory,address,length);}finally{Paged.releaseMemory(memory);}
}
function displayFrame(sequence,width,height,stride,format,pixels,palette){
    if(format===0)return {sequence,width,height,stride,format:'rgba8',pixels};
    const rgba=new Uint8Array(width*height*4);
    for(let y=0;y<height;y++)for(let x=0;x<width;x++){
        const index=pixels[y*stride+x]*3,at=(y*width+x)*4;
        rgba[at]=palette[index];rgba[at+1]=palette[index+1];rgba[at+2]=palette[index+2];rgba[at+3]=255;
    }
    return {sequence,width,height,stride:width*4,format:'rgba8',pixels:rgba};
}
export function readGuestFrame(m){
    // Display observes primary state plus the addressed frame/palette cells.
    // Full RAM admission remains at execution/checkpoint boundaries.
    shape(m);need(guest(m),'GEOMETRIC_GUEST_REQUIRED');
    const observed=read(m);checkWords(m,observed.words);
    const devices=segment(m,observed.words,'cpuDevices'),sequence=unsignedPair(devices,68);
    if(!sequence)return null;
    const pointer=unsignedPair(devices,70),width=devices[72],height=devices[73],stride=unsignedPair(devices,74),format=devices[76],
        memory=Paged.prepareMemory(m.memory,observed.snapshot.pose,{admitted:true});
    try{return displayFrame(sequence,width,height,stride,format,Paged.readBytes(memory,pointer,stride*height),
        format===1?Paged.readBytes(memory,unsignedPair(devices,80),768):null);}finally{Paged.releaseMemory(memory);}
}
export function detachGuest(original){
    validateModel(original);need(guest(original),'GEOMETRIC_GUEST_REQUIRED');
    return detachGuestAdmitted(original);
}
export async function detachGuestAsync(original,options={}){
    const owned=await cloneModelAsync(original,options);need(guest(owned),'GEOMETRIC_GUEST_REQUIRED');
    return detachGuestAdmitted(owned);
}
function detachGuestAdmitted(original){
    const observed=read(original),words=observed.words.slice(0,layout(original).neuralCells),
        model={...original,...cloneShared(original),schema:MODEL_SCHEMA,vocab:[...original.vocab],scene:S.cloneScene(original.scene),...(original.language?{language:cloneLanguage(original.language)}:{}),
            ...(original.tensor?{tensor:tensorAPI(original.tensor).cloneMatrix(original.tensor,{pose:observed.snapshot.pose})}:{})};
    const pages=original.memory.pages.filter(page=>page.index>=FILE_MEMORY_START/Paged.PAGE_BYTES);
    if(pages.length&&original.memory.byteLength===FILE_MEMORY_START+FILE_MEMORY_BYTES&&fileHeader(original.memory,observed.snapshot.pose))
        model.files=Paged.cloneMemory({schema:FILE_MEMORY_SCHEMA,byteLength:FILE_MEMORY_START+FILE_MEMORY_BYTES,pages},{admitted:true});
    delete model.machine;delete model.memory;write(model,words);return validateModel(model);
}
export function enqueueGuestInputs(original,events){
    validateModel(original);need(guest(original)&&Array.isArray(events)&&events.length<=32,'GEOMETRIC_GUEST_INPUT_INVALID');
    const m=cloneUnchecked(original),source=read(m),devices=segment(m,source.words,'cpuDevices');
    for(const event of events){need(event&&Number.isInteger(event.key)&&event.key>=0&&event.key<=65535&&typeof event.pressed==='boolean','GEOMETRIC_GUEST_KEY_INVALID');
        need(devices[3]<32,'GEOMETRIC_GUEST_KEY_QUEUE_FULL');const at=(devices[2]+devices[3])%32;
        setPair(devices,4+at*2,(0x80000000|(event.pressed?65536:0)|event.key)>>>0);devices[3]++;}
    write(m,source.words);return validateModel(m);
}
function guestRaster(run,devices,service,pointer){
    // The device snapshots only its bounded descriptor. Texture, colormap and
    // destination bytes are observed afresh, in pixel order, from the same
    // coordinate RAM. Aliasing therefore has literal sequential semantics.
    const column=service===9,size=column?24:32,ramBytes=run.m.machine.ramBytes,
        inside=(at,length)=>Number.isSafeInteger(length)&&length>=0&&at<=ramBytes-length;
    need(inside(pointer,size),'GEOMETRIC_GUEST_RASTER_INVALID');
    const descriptor=Paged.readBytes(run.memory,pointer,size),view=new DataView(descriptor.buffer,descriptor.byteOffset,size),
        fields=Array.from({length:size/4},(_,i)=>view.getUint32(i*4,true)),[destination,count,source,colormap]=fields;
    need(count<=(column?200:320),'GEOMETRIC_GUEST_RASTER_INVALID');
    const pixels=devices[82]+devices[83]*65536+devices[84]*4294967296,
        calls=devices[85]+devices[86]*65536+devices[87]*4294967296;
    need(pixels<=MAX_COUNTER-count&&calls<MAX_COUNTER,'GEOMETRIC_GUEST_RASTER_OVERFLOW');
    // A valid zero-count request never observes ignored source/map/dst values.
    if(count){
        need(inside(source,column?128:4096)&&inside(colormap,256)
            &&inside(destination,column?(count-1)*320+1:count),'GEOMETRIC_GUEST_RASTER_INVALID');
        let x=fields[4],y=fields[5];
        for(let i=0;i<count;i++){
            const spot=column?((x>>16)&127):(((y>>10)&4032)+((x>>16)&63)),
                texel=Paged.read8(run.memory,source+spot),color=Paged.read8(run.memory,colormap+texel);
            Paged.write8(run.memory,destination+(column?i*320:i),color);
            x=(x+fields[column?5:6])>>>0;if(!column)y=(y+fields[7])>>>0;
        }
    }
    for(let i=0,factor=1;i<3;i++,factor*=65536){
        devices[82+i]=Math.floor((pixels+count)/factor)%65536;
        devices[85+i]=Math.floor((calls+1)/factor)%65536;
    }
    // Per-operation telemetry only. Publication happens after the complete
    // instruction's coordinate write has passed verification.
    run.rasterPixels+=count;run.rasterCalls++;
    return count;
}
function rasterCounters(devices){return {rasterPixels:devices[82]+devices[83]*65536+devices[84]*4294967296,
    rasterCalls:devices[85]+devices[86]*65536+devices[87]*4294967296};}
function guestService(run,words,registers,transition){
    const {m,o}=run,devices=segment(m,words,'cpuDevices'),service=registers[17],a=registers[10],b=registers[11],c=registers[12],d=registers[13];
    const inside=(at,length)=>Number.isSafeInteger(length)&&length>=0&&at<=m.machine.ramBytes-length;
    let value=0;
    if(service===0)run.yielded=true;
    else if(service===1){setPair(devices,77,a);segment(m,words,'cpuTrapCode')[0]=1;run.yielded=true;}
    else if(service===2){
        const format=registers[14],palettePointer=registers[15];
        need(b>=1&&b<=320&&c>=1&&c<=200&&d>=b*(format===1?1:4)&&d<=4096&&(format===0||format===1)
            &&inside(a,d*c)&&(format===0||inside(palettePointer,768)),'GEOMETRIC_GUEST_FRAME_INVALID');
        const pixels=Paged.readBytes(run.memory,a,d*c),sequence=unsignedPair(devices,68);need(sequence<0xffffffff,'GEOMETRIC_GUEST_FRAME_OVERFLOW');
        const palette=format===1?Paged.readBytes(run.memory,palettePointer,768):null;
        setPair(devices,68,sequence+1);setPair(devices,70,a);devices[72]=b;devices[73]=c;setPair(devices,74,d);devices[76]=format;setPair(devices,80,format===1?palettePointer:0);
        run.frame=displayFrame(sequence+1,b,c,d,format,pixels,palette);
        if(devices[91]===1)run.frame.gameTic=registers[16];run.yielded=true;
    }else if(service===3){const retired=counter(m,words,'cpuRetired'),hz=m.machine.clockHz;
        value=(Math.floor(retired/hz)*1000+Math.floor((retired%hz)*1000/hz)+unsignedPair(devices,0))>>>0;}
    else if(service===4){if(devices[3]){value=unsignedPair(devices,4+devices[2]*2);setPair(devices,4+devices[2]*2,0);devices[2]=(devices[2]+1)%32;devices[3]--;}}
    else if(service===5){need(b<=4096&&inside(a,b),'GEOMETRIC_GUEST_CONSOLE_INVALID');
        const text=new TextDecoder().decode(Paged.readBytes(run.memory,a,b));run.console=(run.console+text).slice(-4096);value=b;
    }else if(service===6){need(o.asset instanceof Uint8Array&&o.asset.length===m.machine.assetBytes&&c<=1024*1024&&inside(b,c),'GEOMETRIC_GUEST_ASSET_REQUIRED');
        const count=Math.min(c,Math.max(0,o.asset.length-a));if(count)Paged.loadBytes(run.memory,b,o.asset.subarray(a,a+count));value=count;
    }else if(service===7)value=m.machine.assetBytes;
    else if(service===8){need(a<=60000,'GEOMETRIC_GUEST_SLEEP_INVALID');setPair(devices,0,(unsignedPair(devices,0)+a)>>>0);run.yielded=true;}
    else if(service===9||service===10)value=guestRaster(run,devices,service,a);
    else if(service===11){value=unsignedPair(devices,88);devices[91]=1;}
    else if(service===12)run.fileCommit=true;
    else return;
    transition.trapCode=0;transition.trapValue=0;transition.retired=true;transition.nextPC=(transition.nextPC+4)>>>0;
    transition.destination=10;transition.result=value>>>0;
}
async function guestAssets(original,opts){
    if(!guest(original)||!original.machine.assetBytes)return opts;
    need(opts.asset instanceof Uint8Array&&opts.asset.buffer instanceof ArrayBuffer&&opts.asset.length===original.machine.assetBytes,'GEOMETRIC_GUEST_ASSET_REQUIRED');
    const asset=opts.asset.slice(),digest=new Uint8Array(await crypto.subtle.digest('SHA-256',asset));
    need(Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('')===original.machine.assetHash,'GEOMETRIC_GUEST_ASSET_MISMATCH');return {...opts,asset};
}

/* One RV32I architectural transition. Registers, instruction fetch, RAM and PC
 * are read from this instruction's actual coordinate observation. The decoded
 * word views are discarded after the verified XYZ write; no CPU cache is
 * retained. Memory is little-endian, misaligned accesses trap, FENCE is a
 * single-core no-op. Legacy RV32I traps on M/CSR/A; the guest profile adds M
 * and defines invisible unaligned data accesses, with strict aligned fetch. */
function processorSemantics(m,words,run){
    const raw=segment(m,words,'cpuRegisters'),registers=new Uint32Array(32),pc=unsignedPair(segment(m,words,'cpuPC'));
    if(segment(m,words,'cpuTrapCode')[0])return {attempted:false,retired:false};
    for(let i=0;i<32;i++)registers[i]=unsignedPair(raw,i*2);
    const ram=guest(m)?null:segment(m,words,'cpuRAM');
    const transition=riscVStep({pc,registers,ramBytes:m.machine.ramBytes,
        read8:address=>guest(m)?Paged.read8(run.memory,address):(ram[address>>>1]>>>((address&1)*8))&255,
        ...(guest(m)?{read32:address=>Paged.read32(run.memory,address)}:{})},{isa:guest(m)?'rv32im':'rv32i',unaligned:guest(m)});
    if(transition.ecall&&guest(m))guestService(run,words,registers,transition);
    if(transition.trapCode){segment(m,words,'cpuTrapCode')[0]=transition.trapCode;setPair(segment(m,words,'cpuTrapValue'),0,transition.trapValue);
        return {attempted:true,retired:false,instruction:transition.instruction};}
    const retired=counter(m,words,'cpuRetired');need(retired<MAX_COUNTER,'GEOMETRIC_COUNTER_OVERFLOW');
    if(transition.destination>0)setPair(raw,transition.destination*2,transition.result>>>0);
    if(transition.store){const {address,width,value}=transition.store;
        if(guest(m)){if(address%width){const bytes=Uint8Array.from({length:width},(_,i)=>(value>>>(i*8))&255);Paged.loadBytes(run.memory,address,bytes);}
            else if(width===4)Paged.write32(run.memory,address,value);else{
            const base=address-address%4,shift=(address%4)*8,mask=width===1?255:65535,old=Paged.read32(run.memory,base);
            Paged.write32(run.memory,base,((old&~(mask<<shift))|((value&mask)<<shift))>>>0);}}
        else for(let i=0;i<width;i++){const at=address+i,index=at>>>1,shift=(at&1)*8;
            ram[index]=(ram[index]&~(255<<shift))|(((value>>>(i*8))&255)<<shift);}}
    setPair(segment(m,words,'cpuPC'),0,transition.nextPC);putCounter(m,words,'cpuRetired',retired+1);
    return {attempted:true,retired:true,instruction:transition.instruction};
}

function processorOptions(opts={}){
    const o=options(opts);const count=opts.instructions??opts.maxInstructions??4096;
    if(opts.instructions!==undefined&&opts.maxInstructions!==undefined)need(opts.instructions===opts.maxInstructions,'GEOMETRIC_PROCESSOR_LIMIT_INVALID');
    need(opts.continuous===undefined||typeof opts.continuous==='boolean','GEOMETRIC_PROCESSOR_LIMIT_INVALID');
    need(opts.untilPause===undefined||typeof opts.untilPause==='boolean','GEOMETRIC_PROCESSOR_LIMIT_INVALID');
    need(!opts.untilPause||opts.continuous===true&&typeof opts.shouldPause==='function','GEOMETRIC_PROCESSOR_LIMIT_INVALID');
    if(opts.presentationHz!==undefined)integer(opts.presentationHz,1,120,'GEOMETRIC_PRESENTATION_RATE_INVALID');
    need(opts.clockMode===undefined||opts.clockMode==='realtime'||opts.clockMode==='training','GEOMETRIC_GUEST_CLOCK_MODE_INVALID');
    need(opts.trainingPreviewMs===undefined||opts.clockMode==='training'&&Number.isFinite(opts.trainingPreviewMs)
        &&(opts.trainingPreviewMs===0||opts.trainingPreviewMs>=250&&opts.trainingPreviewMs<=60000),'GEOMETRIC_GUEST_PREVIEW_INVALID');
    need(opts.normalInputHandoff===undefined||typeof opts.normalInputHandoff==='boolean'&&opts.clockMode!=='training',
        'GEOMETRIC_GUEST_INPUT_HANDOFF_INVALID');
    for(const name of ['shouldPause','onFrame','onConsole','inputEvents','guestNow','onDecision'])need(opts[name]===undefined||typeof opts[name]==='function','GEOMETRIC_CALLBACK_INVALID');
    o.instructions=integer(count,1,opts.continuous?1000000000:10000,'GEOMETRIC_PROCESSOR_LIMIT_INVALID');return o;
}
function processorTimings(){return {started:clock(),semanticMs:0,coordinateReadMs:0,projectionMs:0,verificationMs:0,coordinateWriteVerifyMs:0,preparedWrites:0};}
// Invocation-local scheduling anchor only. Elapsed guest time itself lives in
// device XYZ88..90. Start after admission, sample before work, then flush the
// last completed work/I/O interval before exporting coordinates. A new run
// starts a new anchor, so checkpoint/save/offline time is never charged.
export function createGuestActiveClock(guestNow=clock){
    need(typeof guestNow==='function','GEOMETRIC_CALLBACK_INVALID');
    const sample=()=>{const value=guestNow();need(Number.isFinite(value)&&value>=0,'GEOMETRIC_GUEST_CLOCK_SAMPLE_INVALID');return value;};
    let last=sample();
    return advance=>{
        const current=sample();need(current>=last,'GEOMETRIC_GUEST_CLOCK_NONMONOTONIC');
        const delta=Math.floor(current)-Math.floor(last);
        need(Number.isSafeInteger(delta)&&delta>=0&&delta<=0xffffffff,'GEOMETRIC_GUEST_CLOCK_DELTA_INVALID');
        last=current;if(delta)advance(delta);
    };
}
function prepareGuestClock(run,guestNow){
    if(!guest(run.m))return;
    const sample=createGuestActiveClock(guestNow);
    run.sampleGuestClock=()=>sample(delta=>{
        const source=readPhase(run.m,'GUEST_ACTIVE_CLOCK',['cpuDevices'],['cpuDevices']),devices=segment(run.m,source.words,'cpuDevices');
        if(devices[91]===0)return;
        need(devices[91]===1,'GEOMETRIC_GUEST_CLOCK_INVALID');
        const elapsed=devices[88]+devices[89]*65536+devices[90]*4294967296;
        need(elapsed<=MAX_COUNTER-delta,'GEOMETRIC_GUEST_CLOCK_OVERFLOW');
        for(let i=0,factor=1;i<3;i++,factor*=65536)devices[88+i]=Math.floor((elapsed+delta)/factor)%65536;
        writePhase(run.m,source);
    });
}
function finishGuestClock(run){const sample=run.sampleGuestClock;run.sampleGuestClock=null;sample?.();}
// Fetch/address planning is instruction-local. Cached scopes contain addresses
// only: RAM instructions, registers and load/store values are always decoded
// from fresh coordinates, including a self-modified instruction at the same PC.
function processorSource(m,context,run){
    if(guest(m)){
        const owner=preparedRuns.get(m);if(!owner)return read(m);
        const control=readPhase(m,'GUEST_CONTROL',[],['cpuPC','cpuTrapCode','cpuTrapValue','cpuRetired']),pc=unsignedPair(segment(m,control.words,'cpuPC'));
        context.check();if(segment(m,control.words,'cpuTrapCode')[0]||pc%4||pc>m.machine.ramBytes-4)return control;
        const instruction=Paged.read32(run.memory,pc),rd=(instruction>>>7)&31,rs1=(instruction>>>15)&31,rs2=(instruction>>>20)&31,ecall=instruction===0x73;
        if(!owner.guestScopes)owner.guestScopes=new Map();const key=ecall?'ecall':rd+':'+rs1+':'+rs2;
        let scopes=owner.guestScopes.get(key);
        if(!scopes){
            const registers=owner.layout.segments.cpuRegisters.offset,base=owner.layout.segments.cpuPC.offset,
                end=owner.layout.segments.cpuDevices.offset,read=[],write=[];
            for(let at=base;at<end;at++){read.push(at);write.push(at);}
            for(const register of ecall?[10,11,12,13,14,15,16,17]:[rs1,rs2,rd])read.push(registers+register*2,registers+register*2+1);
            const destination=ecall?10:rd;if(destination)write.push(registers+destination*2,registers+destination*2+1);
            if(ecall)for(let at=end;at<end+128;at++){read.push(at);write.push(at);}
            scopes={read:V.prepareWordScope(owner.plan,read),write:V.prepareWordScope(owner.plan,write)};
            if(owner.guestScopes.size>=128)owner.guestScopes.clear();owner.guestScopes.set(key,scopes);
        }
        const source=V.readPrepared(owner.plan,scopes.read);source.prepared=owner;source.writeIndices=scopes.write;context.check();return source;
    }
    const owner=preparedRuns.get(m);if(!owner)return read(m);
    const control=readPhase(m,'CPU_CONTROL',[],['cpuPC','cpuTrapCode','cpuTrapValue','cpuRetired']);context.check();
    const pc=unsignedPair(segment(m,control.words,'cpuPC'));
    if(segment(m,control.words,'cpuTrapCode')[0]||pc%4||pc>m.machine.ramBytes-4)return control;
    if(!owner.processorScopes){
        const first=owner.layout.segments.cpuRegisters.offset,end=owner.layout.segments.cpuRAM.offset;
        owner.processorBase=Array.from({length:end-first},(_,i)=>first+i);owner.processorScopes=new Map();
    }
    const ram=owner.layout.segments.cpuRAM.offset;
    let fetch=owner.processorScopes.get(pc);
    if(!fetch){
        const indices=[...owner.processorBase,ram+(pc>>>1),ram+(pc>>>1)+1];
        fetch={indices,scope:V.prepareWordScope(owner.plan,indices)};
        // A small bounded metadata cache serves loops without retaining a RAM
        // mirror or growing with every possible instruction/data address pair.
        if(owner.processorScopes.size>=64)owner.processorScopes.clear();owner.processorScopes.set(pc,fetch);
    }
    const observed=scope=>{const source=V.readPrepared(owner.plan,scope);source.prepared=owner;source.writeIndices=scope;return source;};
    let source=observed(fetch.scope);context.check();
    const instruction=unsignedPair(segment(m,source.words,'cpuRAM'),pc>>>1),opcode=instruction&127,f3=(instruction>>>12)&7;
    if(opcode===0x03||opcode===0x23){
        const rs1=(instruction>>>15)&31,a=unsignedPair(segment(m,source.words,'cpuRegisters'),rs1*2),
            bits=((instruction>>>25)<<5)|((instruction>>>7)&31),offset=opcode===0x03?instruction>>20:(bits<<20)>>20,
            width=opcode===0x03?(f3===0||f3===4?1:f3===1||f3===5?2:f3===2?4:0):(f3===0?1:f3===1?2:f3===2?4:0),
            address=(a+offset)>>>0;
        if(width&&address%width===0&&address<=m.machine.ramBytes-width){
            const indices=[...fetch.indices];for(let at=address>>>1;at<=((address+width-1)>>>1);at++)indices.push(ram+at);
            // Re-read the complete final dependency union. Values from the
            // preliminary address observation do not become write authority.
            source=observed(V.prepareWordScope(owner.plan,indices));context.check();
        }
    }
    return source;
}
function processorInstruction(m,timing,context,run){
    context.check();let began=clock();const source=processorSource(m,context,run);timing.coordinateReadMs+=clock()-began;context.check();
    began=clock();const result=processorSemantics(m,source.words,run);timing.semanticMs+=clock()-began;
    // Guest RAM and PC/register/device words form one synchronous instruction.
    // Deadlines stop before or after it, never between the two commits.
    if(!guest(m))context.check();
    if(result.attempted){
        began=clock();if(source.prepared){writePhase(m,source);timing.preparedWrites++;}
        else write(m,source.words,{timings:timing},source);
        timing.coordinateWriteVerifyMs+=clock()-began;
    }
    return result;
}
function processorRunState(original,o){
    guard(o);const context=operation(o),timing=processorTimings(),m=cloneModel(original);processorRequired(m);
    const began=clock(),words=read(m).words,initial=processorSummary(m,words),
        initialRaster=guest(m)?rasterCounters(segment(m,words,'cpuDevices')):null;timing.coordinateReadMs+=clock()-began;
    return {m,o,context,timing,initial,initialRaster,rasterPixels:0,rasterCalls:0,attempted:0,release:()=>{},memory:null,frame:null,console:'',yielded:false};
}
function processorPrepare(run){
    run.context.check();const began=clock();run.release=prepareRun(run.m,run.o);
    if(guest(run.m)){run.memory=Paged.prepareMemory(run.m.memory,observeGeometry(run.m.scene.geometry,run.m.scene.time).pose,{admitted:true});const coreRelease=run.release;run.release=()=>{Paged.releaseMemory(run.memory);coreRelease();};}
    run.timing.coordinateReadMs+=clock()-began;run.context.check();
}
function processorResult(run,status){
    // A retired file commit is a checkpoint boundary even if the operation's
    // deadline expires immediately afterwards. Its receipt must reach the
    // caller before a later run considers whether any budget remains.
    if(run.fileCommit)status='PASS';
    const {m,o,context,timing,initial}=run,began=clock(),processor=processorSnapshot(m,read(m).words);timing.coordinateReadMs+=clock()-began;
    const raster=guest(m)?rasterCounters(processor.devices):null;
    if(raster){raster.rasterPixels-=run.initialRaster.rasterPixels;raster.rasterCalls-=run.initialRaster.rasterCalls;}
    const retiredInstructions=processor.retired-initial.retired,wallMs=clock()-timing.started,
        stopReason=status==='BUDGET'?'BUDGET':processor.trapCode===1?'HALTED':processor.trapCode?'TRAP':run.fileCommit?'FILE_COMMIT':run.paused?'PAUSED':run.yielded?'YIELD':'LIMIT';
    const receipt={requestedInstructions:o.untilPause?null:o.instructions,...(o.untilPause?{untilPause:true}:{}),attemptedInstructions:run.attempted,retiredInstructions,startPC:initial.pc,endPC:processor.pc,
        startRetired:initial.retired,endRetired:processor.retired,trapCode:processor.trapCode,trapValue:processor.trapValue,
        semanticMs:timing.semanticMs,coordinateReadMs:timing.coordinateReadMs,coordinateWriteVerifyMs:timing.coordinateWriteVerifyMs,
        projectionMs:timing.preparedWrites?null:timing.projectionMs,verificationMs:timing.preparedWrites?null:timing.verificationMs,
        coordinateWriteTimingScope:timing.preparedWrites?'Combined projection and independent changed-point verification; separate times unavailable':'Separate projection and complete-word verification',
        wallMs,instructionsPerSecondE2E:wallMs?retiredInstructions*1000/wallMs:0,...(raster??{}),...(run.fileCommit?{fileCommit:true}:{})};
    return {model:m,status,stopReason,processor,retiredInstructions,retired:retiredInstructions,attemptedInstructions:run.attempted,
        pc:processor.pc,trapCode:processor.trapCode,trapValue:processor.trapValue,cpuMs:wallMs,transitions:run.attempted,receipt,
        ...(guest(m)?{frame:run.frame,console:run.console,pagedMemory:Paged.stats(m.memory),...raster}:{}),...(run.fileCommit?{fileCommit:true}:{})};
}
function processorCommitted(run,result){
    if(!result.attempted)return;run.attempted++;run.context.executedTransitions++;run.context.branchUpdates+=result.retired?1:0;
    audit(run.o,run.m,'RV32I');run.o.onProgress?.({updates:run.context.branchUpdates,retiredInstructions:run.context.branchUpdates,attemptedInstructions:run.attempted,
        ...(guest(run.m)?{rasterPixels:run.rasterPixels,rasterCalls:run.rasterCalls}:{})});
    if(run.frame&&run.frame.sequence!==run.notifiedFrame){run.notifiedFrame=run.frame.sequence;run.o.onFrame?.(run.frame);}
    if(run.console!==run.notifiedConsole){run.notifiedConsole=run.console;run.o.onConsole?.(run.console);}
}
function guestInputs(run){
    if(!guest(run.m)||!run.o.inputEvents)return;
    const source=readPhase(run.m,'GUEST_INPUT',[],['cpuDevices']),devices=segment(run.m,source.words,'cpuDevices'),available=32-devices[3],events=run.o.inputEvents(available);
    need(Array.isArray(events)&&events.length<=available,'GEOMETRIC_GUEST_INPUT_INVALID');if(!events.length)return;
    for(const event of events){need(event&&Number.isInteger(event.key)&&event.key>=0&&event.key<=65535&&typeof event.pressed==='boolean','GEOMETRIC_GUEST_KEY_INVALID');
        const at=(devices[2]+devices[3])%32;setPair(devices,4+at*2,(0x80000000|(event.pressed?65536:0)|event.key)>>>0);devices[3]++;}
    writePhase(run.m,source);
}
export function stepProcessor(original,opts={}){
    need(!opts.untilPause,'GEOMETRIC_PROCESSOR_LIMIT_INVALID');
    need(opts.clockMode!=='training','GEOMETRIC_GUEST_TRAINING_COMPILED_REQUIRED');
    need(!guest(original)||!original.machine.assetBytes,'GEOMETRIC_GUEST_ASYNC_REQUIRED');
    const o=processorOptions({...opts,instructions:1,maxInstructions:1});
    need(!o.onDecision,'GEOMETRIC_GUEST_DECISION_UNSUPPORTED');const run=processorRunState(original,o);
    try{processorPrepare(run);run.context.check();prepareGuestClock(run,o.guestNow??(()=>0));run.sampleGuestClock?.();
        const result=processorInstruction(run.m,run.timing,run.context,run);processorCommitted(run,result);run.context.check();finishGuestClock(run);
        const output=processorResult(run,'PASS');run.context.check();return output;
    }catch(error){if(!(error instanceof BudgetExpired))throw error;guard(o);finishGuestClock(run);return processorResult(run,'BUDGET');}finally{run.release();}
}
export async function runProcessorAsync(original,opts={}){
    const o=processorOptions(opts);
    need(!o.untilPause||guest(original),'GEOMETRIC_GUEST_REQUIRED');
    need(o.clockMode!=='training'||guest(original)&&o.kernel&&o.execution!=='reference'&&!o.onPhase,
        'GEOMETRIC_GUEST_TRAINING_COMPILED_REQUIRED');
    if(guest(original)&&o.kernel&&o.execution!=='reference'&&!o.onPhase){
        need(o.kernel instanceof Uint8Array&&o.kernel.buffer instanceof ArrayBuffer&&o.kernel.length<=1024*1024,'GEOMETRIC_GUEST_KERNEL_INVALID');
        // Own coordinates and I/O bytes before module loading yields. The
        // compiled entry performs full cooperative admission of this private
        // snapshot before instantiation/execution; do not scan all RAM here
        // synchronously and then repeat that same admission in the entry.
        shape(original);const owned=cloneUnchecked(original),ownedOptions={...o,kernel:o.kernel.slice(),...(o.asset instanceof Uint8Array?{asset:o.asset.slice()}: {})};
        const module=await import('./RelationCloudGuestKernel.js');return module.runGuestKernel(owned,ownedOptions);
    }
    need(!o.onDecision,'GEOMETRIC_GUEST_DECISION_UNSUPPORTED');
    let pacedFrame=null,nextFrameAt=null;const frameCallback=o.onFrame;
    if(o.presentationHz)o.onFrame=frame=>{pacedFrame=frame;};
    const run=processorRunState(original,o);
    try{
        if(guest(run.m)&&run.m.machine.assetBytes)o.asset=(await guestAssets(run.m,o)).asset;
        processorPrepare(run);
        let started=false;
        for(let i=0;o.untilPause||i<o.instructions;i++){
            if(o.shouldPause?.()){run.paused=true;break;}
            run.context.check();
            if(!started){prepareGuestClock(run,o.guestNow??clock);guestInputs(run);started=true;run.context.check();
                if(o.shouldPause?.()){run.paused=true;break;}}
            run.sampleGuestClock?.();const result=processorInstruction(run.m,run.timing,run.context,run);processorCommitted(run,result);run.context.check();
            if(run.fileCommit)break;
            if(pacedFrame){
                while(nextFrameAt!==null&&clock()<nextFrameAt&&!o.shouldPause?.()){
                    run.context.check();await new Promise(resolve=>setTimeout(resolve,Math.min(4,Math.max(1,nextFrameAt-clock()))));
                }
                run.context.check();nextFrameAt=Math.max(clock(),nextFrameAt??clock())+1000/o.presentationHz;
                frameCallback?.(pacedFrame);pacedFrame=null;
            }
            if(!result.attempted)break;
            if(run.context.executedTransitions%o.yieldEvery===0||o.execution!=='reference'&&clock()-run.context.lastYieldTime>=4){await yieldTurn(o);run.context.lastYieldTime=clock();run.context.check();guestInputs(run);publishGeometry(run.m,'RV32I',false,o,run.context);run.context.check();}
            if(!result.retired||run.yielded&&!o.continuous)break;
            run.yielded=false;
        }
        guard(o);finishGuestClock(run);const output=processorResult(run,'PASS');run.context.check();return output;
    }catch(error){if(!(error instanceof BudgetExpired))throw error;guard(o);finishGuestClock(run);return processorResult(run,'BUDGET');}finally{run.release();}
}
function growthBase(original){
    if(!volume(original))return {model:cloneModel(original),primary:null};
    // Own the entry state first. This full observation includes filler/new
    // width points as well as current words, so private widening can project
    // from it without re-admitting the same unchanged coordinates repeatedly.
    shape(original);const model=cloneUnchecked(original),primary=read(model,true,true,false);checkWords(model,primary.words);
    if(guest(model))Paged.validateMemory(model.memory,{pose:primary.snapshot.pose});validateArchive(model,primary.snapshot.pose);
    return {model,primary};
}
function wider(original,width,scene,primary=null){
    const reuse=!!primary&&!scene&&volume(original),source=reuse?cloneUnchecked(original):scene?resizeScene(original,scene):cloneModel(original),
        old=reuse?primary.words:read(source).words,m=inheritOwnedModel(source,{...source,...cloneShared(source),hidden:width}),l=layout(m);
    need((volume(m)?requiredPoints(width,m.vocab.length,m.machine,m.context):l.requiredCells)<=m.scene.geometry.count,'GEOMETRIC_CAPACITY_EXCEEDED');const next=new Uint32Array(l.requiredCells);
    for(const name of ['inputW','hiddenBias','input','hidden','logits','probabilities','answer','target','stage','seed','rng','steps','transitions'])segment(m,next,name).set(segment(source,old,name));
    segment(m,next,'outputBias').set(segment(source,old,'outputBias'));
    if(m.machine)for(const name of ['cpuRegisters','cpuPC','cpuTrapCode','cpuTrapValue','cpuRetired',guest(m)?'cpuDevices':'cpuRAM'])segment(m,next,name).set(segment(source,old,name));
    const previous=segment(source,old,'outputW'),output=segment(m,next,'outputW');for(let j=0;j<m.vocab.length;j++)output.set(previous.subarray(j*source.hidden,(j+1)*source.hidden),j*width);
    const r={value:(counter(source,old,'rng')^Math.imul(width,0x45d9f3b)^counter(source,old,'steps'))>>>0},input=segment(m,next,'inputW');for(let i=source.hidden*source.context*2;i<input.length;i++)input[i]=word((random(r)-.5)*.8);
    // The candidate is a byte-exact private clone of the fully observed
    // fallback, with no callback/await between clone and projection. Rebind
    // that observation only here; independent readback still verifies every
    // new word. Public projection and changed-scene growth retain full checks.
    const observation=reuse?{...primary,state:{geometry:m.scene.geometry,positions:m.scene.geometry.localPositions,time:m.scene.time}}:null,
        verified=write(m,next,{},observation);
    if(reuse){checkWords(m,verified.words);return m;}return validateModel(m);
}
function growthControlUnavailable(job,o){return o.validationExecution==='auto'&&!job.started
    &&job.error?.validationTransport&&job.error.code==='GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE';}
async function parallelGrowthBranches(fallback,candidate,data,o,parent){
    if(!parallelValidation(o)||o.now||!volume(fallback)||guest(fallback)||o.steps<1||o.steps>64||o.learningRate>1
        ||!o.budgetMs||o.budgetMs>15000||data.train.count>64||data.validation.count>64)return null;
    parent.check();validationLane??=createValidationLane();
    const remaining=Math.max(.001,o.budgetMs-parent.elapsed),job=validationLane.startControl(fallback,{vocab:fallback.vocab,context:fallback.context,...data},
        {steps:o.steps,learningRate:o.learningRate,sampleRound:o.sampleRound,preserveWindow:o.preserveWindow,
            yieldEvery:o.yieldEvery,geometryHz:o.geometryHz,budgetMs:remaining,execution:o.execution});
    if(!job)return null;
    let control=null,trial=null,timer=null,localContext=null,fallbackContext=null;
    const branchOptions=live=>({...o,validationExecution:'sequential',budgetMs:Math.max(.001,o.budgetMs-parent.elapsed),
        ...(live?{}:{onProgress:undefined,onScoreProgress:undefined,onGeometryPhase:undefined}),
        shouldCancel:()=>{
            parent.check();if(job.error&&!growthControlUnavailable(job,o))throw job.error;
            if(job.result?.status==='BUDGET')throw new BudgetExpired();return false;
        }});
    try{
        const local=branchOptions(true);localContext=operation(local);trial=await trainOperation(candidate,data,local,localContext);
        try{
            control=await new Promise((resolve,reject)=>{
                const poll=()=>{try{parent.check();timer=setTimeout(poll,4);}catch(error){job.cancel(error.message);reject(error);}};
                poll();job.promise.then(resolve,reject);
            });
        }catch(error){
            if(!growthControlUnavailable(job,o))throw error;
            // Only a worker unavailable before dispatch may fall back. The
            // candidate already ran exactly once; run only its missing control.
            validationUnavailable=true;parent.check();const local=branchOptions(false);fallbackContext=operation(local);
            control=await trainOperation(cloneUnchecked(fallback),data,local,fallbackContext);
        }
    }catch(error){if(!(error instanceof BudgetExpired))throw error;control=job.result??control;}
    finally{
        if(timer!==null)clearTimeout(timer);if(!job.settled)job.cancel('GEOMETRIC_CANCELLED');
        // Isolated branch contexts are reduced once, in control/candidate
        // order. Remote progress never changes candidate counters or cadence.
        for(const context of [fallbackContext,localContext])if(context){
            parent.executedTransitions+=context.executedTransitions;parent.evaluationTransitions+=context.evaluationTransitions;
            for(const key of Object.keys(parent.timings))parent.timings[key]+=context.timings[key];
        }
        if(control&&!fallbackContext){parent.executedTransitions+=control.executedTransitions;parent.evaluationTransitions+=control.evaluationTransitions;
            for(const key of Object.keys(parent.timings))parent.timings[key]+=control.timings?.[key]??0;}
    }
    if(control){
        // The score lane independently admitted the mutable branch against its
        // frozen entry source. Rebind its exact unchanged archive only inside
        // this private owner; exported/checkpoint buffers remain independent.
        const record=ownedArchive(fallback);
        if(record){need(sameArchiveBytes(control.model.files,fallback.files),'GEOMETRIC_OWNED_ARCHIVE_INVALID');
            if(fallback.files)control.model.files=fallback.files;control.model=inheritOwnedModel(fallback,control.model);}
    }
    return {control,trial,execution:fallbackContext?'sequential-fallback':'parallel',complete:!!control&&!!trial&&control.status==='PASS'&&trial.status==='PASS'};
}
export async function growCandidateAsync(original,d,opts={}){
    const o=options(opts),context=operation(o),add=integer(opts.add??4,1,124,'GEOMETRIC_GROWTH_INVALID'),width=original.hidden+add;integer(width,4,MAX_HIDDEN,'GEOMETRIC_HIDDEN_INVALID');
    // Both branches receive the same entry-time dataset, including when a
    // callback or another task changes the caller's buffers across awaits.
    guard(o);const base=growthBase(original),fallback=base.model;let control=null,trial=null;
    try{
        context.check();const owned=dataset(fallback,d);context.check();const candidate=wider(fallback,width,opts.scene,base.primary);context.check();
        const parallel=await parallelGrowthBranches(fallback,candidate,owned,o,context);
        if(parallel){control=parallel.control;trial=parallel.trial;if(!parallel.complete)throw new BudgetExpired();}
        else{
            control=await trainOperation(cloneUnchecked(fallback),owned,o,context);
            if(control.status!=='PASS')throw new BudgetExpired();context.check();
            trial=await trainOperation(candidate,owned,o,context);
        }
        if(trial.status!=='PASS')throw new BudgetExpired();context.check();
        const matched=trial.updates===o.steps&&control.updates===o.steps&&trial.metricsComplete&&control.metricsComplete;
        need(matched,'GEOMETRIC_GROWTH_COMPARISON_INCOMPLETE');
        const candidateRetention=retentionCheck(trial.before,trial.after),matchedRetention=retentionCheck(control.after,trial.after),
            accepted=trial.after.loss+1e-8<control.after.loss&&candidateRetention.accepted&&matchedRetention.accepted,result=accepted?trial:control;
        const output={...result,accepted,matched,controlLoss:control.after.loss,candidateLoss:trial.after.loss,
            candidateRejectedByRetention:!candidateRetention.accepted||!matchedRetention.accepted,candidateRetention,matchedRetention,
            control:{before:control.before,after:control.after},candidate:{before:trial.before,after:trial.after},
            updates:control.updates+trial.updates,transitions:control.transitions+trial.transitions,
            samplingTransitions:control.samplingTransitions+trial.samplingTransitions,executedSamplingTransitions:control.executedSamplingTransitions+trial.executedSamplingTransitions,
            evaluationTransitions:context.evaluationTransitions,executedTransitions:context.executedTransitions,
            workingBytes:control.workingBytes+trial.workingBytes,
            ...(parallel?{growthExecution:parallel.execution,timings:{...context.timings,scope:'Summed numerical work of independent matched branches; excludes transport/rendering and may overlap wall time.'}}:{})};
        context.check();return {...output,cpuMs:context.elapsed};
    }catch(error){
        if(!(error instanceof BudgetExpired))throw error;
        const result=control?.model??fallback;
        return budgetTraining(result,context,{accepted:false,matched:false,updates:(control?.updates??0)+(trial?.updates??0),
            windowRestored:control?.windowRestored??false,
            transitions:(control?.transitions??0)+(trial?.transitions??0),controlLoss:null,candidateLoss:null,
            sampleRound:o.sampleRound,samplingTransitions:(control?.samplingTransitions??0)+(trial?.samplingTransitions??0),
            executedSamplingTransitions:(control?.executedSamplingTransitions??0)+(trial?.executedSamplingTransitions??0),
            control:control?{before:control.before,after:control.after}:null,candidate:trial?{before:trial.before,after:trial.after}:null,
            workingBytes:(control?.workingBytes??0)+(trial?.workingBytes??0),
            workCountersComplete:control?.workCountersComplete===true&&trial?.workCountersComplete===true});
    }
}
export function snapshot(m){
    const s=inspect(m),h=m.hidden,at=s.layout.segments.hidden.offset,pointIds=s.pointIds.slice(at,at+h),positions=new Float32Array(h*3);
    for(let i=0;i<h;i++)positions.set(s.worldPositions.subarray(pointIds[i]*3,pointIds[i]*3+3),i*3);
    return {hidden:h,context:m.context,vocabulary:m.vocab.length,positions,activations:Float32Array.from(s.hidden),logits:Float32Array.from(s.logits),
        probabilities:Float32Array.from(s.probabilities),tokenIndices:s.input,answer:m.vocab[s.answer],next:m.vocab[s.answer],pointIds,
        wordSpans:s.wordSpans.slice(at,at+h)};
}
