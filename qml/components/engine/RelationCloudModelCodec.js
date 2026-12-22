/* Portable learned-model data and optional bounded rehearsal state. No view
 * buffers, executable loader or unbounded corpus enters the checkpoint.
 * Ternary symbols use two bits; Float32 sections preserve every finite bit.
 * SHA-256 checks integrity, not trust in an arbitrary external model. */
import {validateModel as validateNeural} from './RelationCloudNeural.js';
import {MAX_SCENE_TIME} from './RelationCloudMath.js';
import {validateSession,cloneSession} from './RelationCloudOmni.js';
import {createCooperativeTask} from './RelationCloudPagedGeometry.js';

export const MAX_LEGACY_MODEL_FILE_BYTES=1024*1024;
export const MAX_MODEL_FILE_BYTES=64*1024*1024;
export const MAX_GUEST_MODEL_FILE_BYTES=MAX_MODEL_FILE_BYTES;
export const MAX_FILES_MODEL_FILE_BYTES=8*1024*1024;
export const MODEL_FILE_SCHEMA='gg.model-file.manifest.v1';
const HEADER=32,DIGEST=32,META_LIMIT=16384,MAGIC='GGMDL001';
const MAX_LEARNING_STATE_BYTES=8192;
const TERNARY='gg.cloud-neural.model.v1',LANGUAGE='gg.cloud-language.model.v1',LANGUAGE_SCENE='gg.cloud-language.model.v2';
const GEOMETRIC='gg.cloud-geometric-computer.model.v1';
const GEOMETRIC_VOLUME='gg.cloud-geometric-computer.model.v2';
const GEOMETRIC_MACHINE='gg.cloud-geometric-computer.model.v3',PROCESSOR='gg.cloud-geometric-cpu.rv32i.v1';
const GEOMETRIC_GUEST='gg.cloud-geometric-computer.model.v4',GUEST_PROCESSOR='gg.cloud-geometric-cpu.rv32im-paged.v1';
const PAGED_MEMORY='gg.cloud-paged-geometry.memory.v1',PAGE_SCALARS=3072,PAGE_BYTES=4096;
const TENSOR='gg.cloud-geometric-tensor.matrix.v1',SINGLE_CLOUD_MEMORY='gg.cloud-paged-geometry.single-cloud-memory.v1';
const FACTORIZED_TENSOR='gg.cloud-geometric-tensor.factorized.v1';
const TENSOR_BINDING='gg.cloud-geometric-tensor.mlp-binding.v1';
const CAUSAL_LANGUAGE='gg.cloud-geometric-language.decoder.v1';
const SHARED_FEATURES='gg.cloud-geometric.shared-byte-features.v1';
const CAUSAL_KNOWLEDGE_DOMAINS=['language','arithmetic','logic','geometry','science','state'];
const MAX_TENSOR_BYTES=512*1024*1024;
const FILES_BYTES=16*1024*1024,FILES_FIRST_PAGE=0xe00000/PAGE_BYTES,FILES_MAX_PAGES=512;
const geometricSchema=schema=>schema===GEOMETRIC||schema===GEOMETRIC_VOLUME||schema===GEOMETRIC_MACHINE||schema===GEOMETRIC_GUEST;
const fileLimit=model=>model.schema===GEOMETRIC_GUEST||Object.hasOwn(model,'tensor')?MAX_GUEST_MODEL_FILE_BYTES:
    Object.hasOwn(model,'files')?MAX_FILES_MODEL_FILE_BYTES:MAX_LEGACY_MODEL_FILE_BYTES;
const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true});
const L_ARRAYS=['input','hiddenBias','output','outputBias','generator','positions','velocities'];
const SCENE_ARRAYS=['localPositions','pointSpin','centers','frames','orientations','cloudSpin','cloudOrbit'];
const GEOMETRY_SCALARS=['schema','count','clouds','pointsPerCloud','phaseBits','centerCloud','epoch','normalizationScale'];
const need=(ok,code)=>{if(!ok)throw new Error(code);};
function integer(n,lo,hi){need(Number.isSafeInteger(n)&&n>=lo&&n<=hi,'MODEL_INTEGER_INVALID');return n;}
function keys(value,names){need(value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).sort().join('|')===[...names].sort().join('|'),'MODEL_FIELDS_INVALID');}
function canonical(value){
    if(value===null||typeof value==='boolean'||typeof value==='string')return JSON.stringify(value);
    if(typeof value==='number'){need(Number.isFinite(value),'MODEL_NUMBER_INVALID');return JSON.stringify(value);}
    if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
    need(value&&typeof value==='object','MODEL_METADATA_INVALID');
    return '{'+Object.keys(value).sort().map(key=>JSON.stringify(key)+':'+canonical(value[key])).join(',')+'}';
}
function labelValue(value){need(typeof value==='string'&&value.length<=80&&!/[\u0000-\u001f\u007f]/.test(value)
    &&Array.from(value).every(c=>!(c.length===1&&c.charCodeAt(0)>=0xd800&&c.charCodeAt(0)<=0xdfff)),'MODEL_LABEL_INVALID');return value;}
function learningStateValue(value){
    validateSession(value);
    need(encoder.encode(canonical(value)).byteLength<=MAX_LEARNING_STATE_BYTES,'MODEL_LEARNING_STATE_TOO_LARGE');
    return value;
}
function guestDescriptor(machine){
    keys(machine,['schema','ramBytes','clockHz','assetBytes','assetHash']);
    need(machine.schema===GUEST_PROCESSOR,'MODEL_PROCESSOR_SCHEMA_INVALID');
    const ram=integer(machine.ramBytes,PAGE_BYTES,16*1024*1024);need(ram%PAGE_BYTES===0,'MODEL_PROCESSOR_RAM_INVALID');
    integer(machine.clockHz,1000,1e9);integer(machine.assetBytes,0,32*1024*1024);
    need(typeof machine.assetHash==='string'&&(machine.assetBytes===0?machine.assetHash==='':/^[0-9a-f]{64}$/.test(machine.assetHash)),'MODEL_ASSET_DESCRIPTOR_INVALID');
    return ram;
}
function guestMemoryMetadata(memory,ram){
    keys(memory,['schema','byteLength','pageCount']);
    need(memory.schema===PAGED_MEMORY&&memory.byteLength===ram,'MODEL_PAGED_MEMORY_INVALID');
    return integer(memory.pageCount,0,ram/PAGE_BYTES);
}
function filesMemoryMetadata(memory){
    keys(memory,['schema','byteLength','pageCount']);
    need(memory.schema===PAGED_MEMORY&&memory.byteLength===FILES_BYTES,'MODEL_FILES_MEMORY_INVALID');
    return integer(memory.pageCount,0,FILES_MAX_PAGES);
}
function tensorMetadata(tensor,clouds){
    need(clouds===9,'MODEL_TENSOR_CLOUDS_INVALID');
    const factorized=tensor?.schema===FACTORIZED_TENSOR;
    keys(tensor,['schema','rows','columns','bits','scale','memory',...(factorized?['rank']:[])]);
    need((tensor.schema===TENSOR||factorized)&&tensor.bits===16&&tensor.scale===1024,'MODEL_TENSOR_LAYOUT_INVALID');
    const rows=integer(tensor.rows,1,factorized?4194304:12000),columns=integer(tensor.columns,1,factorized?4194304:12000),memory=tensor.memory,
        words=factorized?(rows+columns)*integer(tensor.rank,1,512):rows*columns;
    keys(memory,['schema','byteLength','fixedCloud','pageCount']);
    need(memory.schema===SINGLE_CLOUD_MEMORY&&memory.byteLength===4*Math.ceil(words/2)
        &&memory.byteLength<=MAX_TENSOR_BYTES,'MODEL_TENSOR_MEMORY_INVALID');
    integer(memory.fixedCloud,0,clouds-1);
    return integer(memory.pageCount,0,Math.ceil(memory.byteLength/PAGE_BYTES));
}
function causalKnowledgeAnchors(anchors){
    keys(anchors,CAUSAL_KNOWLEDGE_DOMAINS);
    for(const domain of CAUSAL_KNOWLEDGE_DOMAINS)need(Number.isFinite(anchors[domain])&&anchors[domain]>=0&&anchors[domain]<=1e9,
        'MODEL_CAUSAL_KNOWLEDGE_ANCHOR_INVALID');
}
function ownedCausalLanguage(language){
    const anchors=!!language&&Object.hasOwn(language,'knowledgeAnchors'),factorized=!!language&&Object.hasOwn(language,'factorRank');
    keys(language,['schema','width','layers','heads','ffn','context','offset','seed','steps',
        ...(anchors?['knowledgeAnchors']:[]),...(factorized?['factorRank']:[])]);
    if(anchors)causalKnowledgeAnchors(language.knowledgeAnchors);
    return {...language,...(anchors?{knowledgeAnchors:{...language.knowledgeAnchors}}:{})};
}
function causalLanguageMetadata(language,tensor,binding){
    ownedCausalLanguage(language);
    need(language.schema===CAUSAL_LANGUAGE,'MODEL_CAUSAL_LANGUAGE_SCHEMA_INVALID');
    const width=integer(language.width,8,1024),layers=integer(language.layers,1,24),heads=integer(language.heads,1,32),
        ffn=integer(language.ffn,8,4096);
    need(width%heads===0&&(width/heads)%2===0,'MODEL_CAUSAL_LANGUAGE_HEADS_INVALID');
    integer(language.context,2,256);integer(language.seed,0,4294967295);integer(language.steps,0,2**48-1);
    const factorized=Object.hasOwn(language,'factorRank'),rank=factorized?integer(language.factorRank,1,width):0,
        ffnRank=Math.min(rank,ffn),projection=factorized?8*rank*width+3*ffnRank*(width+ffn):4*width*width+3*width*ffn,
        offset=integer(language.offset,0,144000000),parameters=258*width+layers*(projection+2*width)+width;
    need(parameters<=144000000,'MODEL_CAUSAL_LANGUAGE_PARAMETER_LIMIT');
    const capacity=tensor.schema===FACTORIZED_TENSOR?(tensor.rows+tensor.columns)*tensor.rank:tensor.rows*tensor.columns;
    need(offset+parameters<=capacity,'MODEL_CAUSAL_LANGUAGE_MEMORY_INVALID');
    // The existing MLP owns fixed factors at the start of L and in R. The
    // language decoder may share only the disjoint left-factor tail.
    need(tensor.schema!==FACTORIZED_TENSOR||(offset>=64*tensor.rank&&offset+parameters<=tensor.rows*tensor.rank),
        'MODEL_CAUSAL_LANGUAGE_BINDING_OVERLAP');
    return parameters;
}
function ownedSharedFeatures(value){
    keys(value,['schema','offset','width']);
    need(value.schema===SHARED_FEATURES,'MODEL_SHARED_FEATURES_INVALID');
    integer(value.offset,0,MAX_TENSOR_BYTES/2);integer(value.width,8,1024);
    return {...value};
}
function sharedFeaturesMetadata(value,tensor,language){
    const shared=ownedSharedFeatures(value);
    need(language&&tensor?.schema===FACTORIZED_TENSOR&&shared.width===language.width,'MODEL_SHARED_FEATURES_INVALID');
    const count=2*shared.width,capacity=(tensor.rows+tensor.columns)*tensor.rank;
    need(shared.offset===(tensor.rows+32)*tensor.rank&&32+Math.ceil(count/tensor.rank)<=tensor.columns-2
        &&shared.offset+count<=capacity&&2*(shared.offset+count)<=tensor.memory.byteLength,'MODEL_SHARED_FEATURES_INVALID');
}
const memoryFor=(model,name)=>name==='tensor.memory'?model.tensor.memory:model[name];
const pageSectionName=name=>name.endsWith('.pageIndices')?name.slice(0,-12):name.endsWith('.pagePositions')?name.slice(0,-14):name.endsWith('.pageCells')?name.slice(0,-10):null;
function sceneSpecs(scene,h,k,v,geometric=false,volume=false,extraWords=0){
    const hasRoles=!!scene&&Object.hasOwn(scene,'roles');
    keys(scene,['schema','time','geometry',...(!geometric&&hasRoles?['roles']:[])]);need(scene.schema==='gg.cloud-language.scene.v1','MODEL_SCENE_SCHEMA_INVALID');
    need(Number.isFinite(scene.time)&&scene.time>=0&&scene.time<=MAX_SCENE_TIME,'MODEL_SCENE_TIME_INVALID');
    const g=scene.geometry;keys(g,GEOMETRY_SCALARS);need(g.schema==='gg.cloud.geometry.v1','MODEL_SCENE_GEOMETRY_INVALID');
    const n=integer(g.count,1,8192),c=integer(g.clouds,1,16),p=integer(g.pointsPerCloud,1,2048);
    need(n===c*p,'MODEL_SCENE_SHAPE_INVALID');integer(g.phaseBits,2,12);integer(g.centerCloud,0,c-1);
    need(g.epoch===0&&Number.isFinite(g.normalizationScale)&&g.normalizationScale>0&&g.normalizationScale<=1,'MODEL_SCENE_SCALARS_INVALID');
    if(geometric){const words=h*(v+2*k+2)+3*v+k+13+extraWords;
        need(n>=(volume?Math.ceil(words*16/36):words),'MODEL_SCENE_CAPACITY_INVALID');}
    else if(hasRoles){
        const r=scene.roles;keys(r,['schema','baseVocab','hiddenBank']);
        need(r.schema==='gg.cloud-language.roles.v1','MODEL_SCENE_ROLES_INVALID');
        const base=integer(r.baseVocab,2,64),bank=integer(r.hiddenBank,4,1024);
        need(base<=v&&bank===Math.min(1024,n-(k+1)*base)&&h<=bank&&bank+(k+1)*v<=n,'MODEL_SCENE_CAPACITY_INVALID');
    }else need(h<=Math.min(1024,n-k*v-v),'MODEL_SCENE_CAPACITY_INVALID');
    return SCENE_ARRAYS.map((name,i)=>['scene.'+name,'f32le',i<2?n*3:name==='frames'?c*9:c*3]);
}
// The previous 16 KiB manifest and 8 KiB rehearsal limits remain
// independent. Only geometric models can carry a bounded practice record.
const PRACTICE_LIMIT=4608;
function checkPractice(p){
    keys(p,['v','trials','replay','centres','course','turn','pairs','files']);
    need(p.v===1&&typeof p.centres==='string'&&p.centres.length<=4060,'MODEL_PRACTICE_INVALID');
    for(const n of [p.course,p.turn,p.pairs,p.files])integer(n,0,1e14);
    for(const a of [p.trials,p.replay]){
        need(Array.isArray(a)&&a.length===6,'MODEL_PRACTICE_INVALID');
        for(const n of a)integer(n,0,1e14);
    }
    let raw;
    try{raw=atob(p.centres);}catch{throw Error('MODEL_PRACTICE_INVALID');}
    const seen=new Set(),counts=[0,0,0,0,0,0];
    need(btoa(raw)===p.centres&&raw.length%17===0&&raw.length<=179*17,'MODEL_PRACTICE_INVALID');
    for(let i=0;i<raw.length;i+=17){
        const label=raw.charCodeAt(i),lane=[2,5,7,9,11,13].findIndex(x=>label<x);
        const key=lane+raw.slice(i+1,i+17);
        need(lane>=0&&!seen.has(key),'MODEL_PRACTICE_INVALID');
        counts[lane]++;seen.add(key);
        for(let j=1;j<=16;j++){
            const b=raw.charCodeAt(i+j);
            need(!(b&(b>>1)&85),'MODEL_PRACTICE_INVALID');
        }
    }
    need(p.trials.every((n,i)=>n>=p.replay[i]&&n>=counts[i]),'MODEL_PRACTICE_INVALID');
}
function metaFits(manifest,size){
    if(size<=META_LIMIT)return;
    const {practice,...original}=manifest??{};
    need((practice&&size<=META_LIMIT+PRACTICE_LIMIT&&
        encoder.encode(canonical(original)).length<=META_LIMIT),'MODEL_METADATA_TOO_LARGE');
}
function metadataShape(manifest){
    const hasLearningState=!!manifest&&Object.hasOwn(manifest,'learningState');
    const practice=!!manifest&&Object.hasOwn(manifest,'practice');
    keys(manifest,['schema','kind','label','model','sections',...(hasLearningState?['learningState']:[]),...(practice?['practice']:[])]);
    if(practice){
        need(hasLearningState&&manifest.kind==='geometric','MODEL_PRACTICE_INVALID');
        checkPractice(manifest.practice);
    }
    need(manifest.schema===MODEL_FILE_SCHEMA,'MODEL_MANIFEST_VERSION_INVALID');labelValue(manifest.label);
    if(hasLearningState){need(manifest.kind==='language'||manifest.kind==='geometric','MODEL_LEARNING_STATE_KIND_INVALID');learningStateValue(manifest.learningState);}
    const m=manifest.model;let specs;
    if(manifest.kind==='ternary'){
        keys(m,['schema','neurons','factorCount']);need(m.schema===TERNARY,'MODEL_KIND_INVALID');
        const n=integer(m.neurons,1,2048),p=integer(m.factorCount,0,32);
        specs=[['factors','trit2',n*p],['states','trit2',n]];
    }else if(manifest.kind==='geometric'){
        const guest=m?.schema===GEOMETRIC_GUEST,machine=m?.schema===GEOMETRIC_MACHINE||guest,volume=m?.schema===GEOMETRIC_VOLUME||machine,
            files=!!m&&Object.hasOwn(m,'files'),tensor=!!m&&Object.hasOwn(m,'tensor'),binding=!!m&&Object.hasOwn(m,'tensorBinding'),
            causal=!!m&&Object.hasOwn(m,'language'),shared=!!m&&Object.hasOwn(m,'sharedFeatures');
        keys(m,['schema','vocab','context','hidden','bits','scale','scene',...(volume?['axisBits']:[]),...(machine?['machine']:[]),...(guest?['memory']:[]),...(files?['files']:[]),...(tensor?['tensor']:[]),...(binding?['tensorBinding']:[]),...(causal?['language']:[]),...(shared?['sharedFeatures']:[])]);need(geometricSchema(m.schema),'MODEL_KIND_INVALID');
        need(!files||m.schema===GEOMETRIC_VOLUME||m.schema===GEOMETRIC_MACHINE,'MODEL_FILES_KIND_INVALID');
        need(!tensor||volume,'MODEL_TENSOR_KIND_INVALID');
        need(!binding||(volume&&tensor&&m.tensorBinding===TENSOR_BINDING),'MODEL_TENSOR_BINDING_INVALID');
        need(!causal||(volume&&tensor),'MODEL_CAUSAL_LANGUAGE_KIND_INVALID');
        const h=integer(m.hidden,4,volume?128:64),k=integer(m.context,4,volume?16:4);
        need(m.bits===16&&m.scale===1024,'MODEL_GEOMETRIC_LAYOUT_INVALID');
        if(volume)need(m.axisBits===12,'MODEL_GEOMETRIC_LAYOUT_INVALID');
        need(Array.isArray(m.vocab)&&m.vocab.length>=2&&m.vocab.length<=64&&new Set(m.vocab).size===m.vocab.length,'MODEL_VOCAB_INVALID');
        for(const c of m.vocab)need(typeof c==='string'&&Array.from(c).length===1&&c!=='\u0000'
            &&!(c.length===1&&c.charCodeAt(0)>=0xd800&&c.charCodeAt(0)<=0xdfff),'MODEL_VOCAB_INVALID');
        let extraWords=0,pages=0;if(guest){const ram=guestDescriptor(m.machine);pages=guestMemoryMetadata(m.memory,ram);extraWords=200;}
        else if(machine){keys(m.machine,['schema','ramBytes']);need(m.machine.schema===PROCESSOR,'MODEL_PROCESSOR_SCHEMA_INVALID');
            const ram=integer(m.machine.ramBytes,256,8192);need(ram%4===0,'MODEL_PROCESSOR_RAM_INVALID');extraWords=72+ram/2;}
        specs=sceneSpecs(m.scene,h,k,m.vocab.length,true,volume,extraWords);
        if(guest){need(m.scene.geometry.clouds===9,'MODEL_GUEST_CLOUDS_INVALID');specs.push(['memory.pageIndices','f32le',pages],['memory.pagePositions','f32le',pages*PAGE_SCALARS]);}
        if(files){const count=filesMemoryMetadata(m.files);need(m.scene.geometry.clouds===9,'MODEL_FILES_CLOUDS_INVALID');
            specs.push(['files.pageIndices','f32le',count],['files.pagePositions','f32le',count*PAGE_SCALARS]);}
        if(tensor){const count=tensorMetadata(m.tensor,m.scene.geometry.clouds);
            need(!binding||(m.tensor.schema===FACTORIZED_TENSOR&&m.tensor.rank>=128&&m.tensor.rows>=64&&m.tensor.columns>=34),'MODEL_TENSOR_BINDING_INVALID');
            specs.push(['tensor.memory.pageIndices','f32le',count],['tensor.memory.pageCells','u32le',count*1024]);}
        if(causal)causalLanguageMetadata(m.language,m.tensor,binding);
        if(shared)sharedFeaturesMetadata(m.sharedFeatures,m.tensor,m.language);
    }else{
        need(manifest.kind==='language','MODEL_KIND_INVALID');
        need(m.schema===LANGUAGE||m.schema===LANGUAGE_SCENE,'MODEL_KIND_INVALID');
        keys(m,['schema','vocab','context','hidden','seed','rng','steps',...(m.schema===LANGUAGE_SCENE?['scene']:[])]);
        const h=integer(m.hidden,4,1024),k=integer(m.context,1,8);
        integer(m.seed,0,4294967295);integer(m.rng,0,4294967295);integer(m.steps,0,4294967295);
        need(Array.isArray(m.vocab)&&m.vocab.length>=2&&m.vocab.length<=64&&m.vocab[0]==='�'
            &&new Set(m.vocab).size===m.vocab.length,'MODEL_VOCAB_INVALID');
        for(const c of m.vocab)need(typeof c==='string'&&Array.from(c).length===1
            &&!(c.length===1&&c.charCodeAt(0)>=0xd800&&c.charCodeAt(0)<=0xdfff),'MODEL_VOCAB_INVALID');
        const v=m.vocab.length,counts=[h*k*8,h,v*h,v,8,h*3,h*3];
        specs=L_ARRAYS.map((name,i)=>[name,'f32le',counts[i]]);
        if(m.schema===LANGUAGE_SCENE)specs.push(...sceneSpecs(m.scene,h,k,v));
    }
    need(Array.isArray(manifest.sections)&&manifest.sections.length===specs.length,'MODEL_SECTIONS_INVALID');
    let offset=0,modelBytes=0;
    specs.forEach(([name,encoding,count],i)=>{
        const s=manifest.sections[i];keys(s,['name','encoding','count','offset','bytes']);
        const bytes=encoding==='trit2'?Math.ceil(count/4):count*4;
        need(s.name===name&&s.encoding===encoding&&s.count===count&&s.offset===offset&&s.bytes===bytes,'MODEL_SECTION_SHAPE_INVALID');
        offset+=bytes;modelBytes+=count*(encoding==='trit2'?1:4);
    });
    return {payloadBytes:offset,modelBytes};
}
const now=()=>globalThis.performance?.now?.()??Date.now();
function codecTask(shouldCancel){
    need(shouldCancel===undefined||typeof shouldCancel==='function','MODEL_OPTIONS_INVALID');
    const task=createCooperativeTask();let lastYield=now();
    const check=()=>need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');
    return {check,async tick(){check();if(now()-lastYield>=4){await task.yield();lastYield=now();check();}},close:()=>task.close()};
}
async function validate(model,shouldCancel){
    if(model?.schema===TERNARY)validateNeural(model);
    else if(geometricSchema(model?.schema)){
        const core=await import('./RelationCloudGeometricComputer.js');need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');
        // The returned model owns every coordinate before async admission.
        // Never treat completion as a certificate for mutable caller arrays.
        if(model.schema===GEOMETRIC_GUEST||Object.hasOwn(model,'files')||Object.hasOwn(model,'tensor'))return core.cloneModelAsync(model,{shouldCancel});
        core.validateModel(model);
    }else {
        need(model?.schema===LANGUAGE||model?.schema===LANGUAGE_SCENE,'MODEL_KIND_INVALID');
        const core=await import('./RelationCloudLanguage.js');need(!shouldCancel?.(),'GEOMETRIC_CANCELLED');core.validateModel(model);
    }
    return model;
}
export function bytesToBase64(bytes){
    need(bytes instanceof Uint8Array&&bytes.length<=MAX_GUEST_MODEL_FILE_BYTES,'MODEL_BYTES_INVALID');
    let text='';for(let i=0;i<bytes.length;i+=16384)text+=String.fromCharCode(...bytes.subarray(i,i+16384));return btoa(text);
}
export function base64ToBytes(text){
    need(typeof text==='string'&&text.length<=4*Math.ceil(MAX_GUEST_MODEL_FILE_BYTES/3)&&text.length%4===0,'MODEL_BASE64_INVALID');
    // Repeated-quartet regular expressions overflow some engines' regexp
    // stacks on a legitimate multi-MiB guest checkpoint. Scan linearly with
    // constant stack, retaining strict padding and canonical-bit checks.
    const padding=text.endsWith('==')?2:text.endsWith('=')?1:0,end=text.length-padding;
    for(let i=0;i<end;i++){const c=text.charCodeAt(i);need(c>=65&&c<=90||c>=97&&c<=122||c>=48&&c<=57||c===43||c===47,'MODEL_BASE64_INVALID');}
    let decoded;try{decoded=atob(text);}catch{throw new Error('MODEL_BASE64_INVALID');}
    need(decoded.length<=MAX_GUEST_MODEL_FILE_BYTES&&btoa(decoded)===text,'MODEL_BASE64_INVALID');
    const bytes=new Uint8Array(decoded.length);for(let i=0;i<bytes.length;i++)bytes[i]=decoded.charCodeAt(i);return bytes;
}
async function bytesToBase64Async(bytes,task){
    need(bytes instanceof Uint8Array&&bytes.length<=MAX_GUEST_MODEL_FILE_BYTES,'MODEL_BYTES_INVALID');
    task.check();
    if(typeof Uint8Array.prototype.toBase64==='function'){
        const encoded=Uint8Array.prototype.toBase64.call(bytes);task.check();return encoded;
    }
    if(typeof globalThis.process==='object'&&globalThis.process?.release?.name==='node'&&typeof globalThis.Buffer?.from==='function'){
        const encoded=globalThis.Buffer.from(bytes.buffer,bytes.byteOffset,bytes.byteLength).toString('base64');task.check();return encoded;
    }
    if(typeof globalThis.FileReader==='function'&&typeof globalThis.Blob==='function'){
        // The private bytes are already captured and hashed. The browser's
        // native asynchronous encoder avoids a chain of large JS argument
        // spreads and binary strings, while returning the identical wire.
        const result=await new Promise((resolve,reject)=>{
            const reader=new FileReader(),prefix='data:application/octet-stream;base64,';
            const clear=()=>{reader.onload=reader.onerror=reader.onabort=reader.onprogress=null;};
            const fail=error=>{clear();reject(error);};
            reader.onload=()=>{try{task.check();const value=reader.result;
                need(typeof value==='string'&&value.startsWith(prefix)&&value.length===prefix.length+4*Math.ceil(bytes.length/3),
                    'MODEL_BASE64_INVALID');clear();resolve(value.slice(prefix.length));
            }catch(error){fail(error);}};
            reader.onerror=()=>fail(new Error('MODEL_BASE64_ENCODING_FAILED'));
            reader.onabort=()=>fail(new Error('GEOMETRIC_CANCELLED'));
            reader.onprogress=()=>{try{task.check();}catch(error){clear();reader.abort();reject(error);}};
            try{reader.readAsDataURL(new Blob([bytes],{type:'application/octet-stream'}));}catch(error){fail(error);}
        });
        task.check();return result;
    }
    // Divisible-by-three blocks have no intermediate padding. This is exactly
    // the same wire as one btoa(), without retaining a whole binary string or
    // blocking the UI through every multi-MiB conversion.
    const parts=[];
    for(let i=0;i<bytes.length;i+=24576){parts.push(btoa(String.fromCharCode(...bytes.subarray(i,i+24576))));await task.tick();}
    task.check();return parts.join('');
}
async function base64ToBytesAsync(text,task){
    need(typeof text==='string'&&text.length<=4*Math.ceil(MAX_GUEST_MODEL_FILE_BYTES/3)&&text.length%4===0,'MODEL_BASE64_INVALID');
    const padding=text.endsWith('==')?2:text.endsWith('=')?1:0,size=text.length/4*3-padding;
    need(size>=0&&size<=MAX_GUEST_MODEL_FILE_BYTES,'MODEL_BASE64_INVALID');
    const bytes=new Uint8Array(size);let offset=0;
    for(let i=0;i<text.length;i+=32768){
        const part=text.slice(i,i+32768);need(i+part.length===text.length||!part.includes('='),'MODEL_BASE64_INVALID');
        let decoded;try{decoded=atob(part);}catch{throw new Error('MODEL_BASE64_INVALID');}
        // Canonical re-encoding rejects whitespace and nonzero unused bits as
        // strictly as the synchronous public decoder, including block seams.
        need(btoa(decoded)===part&&offset+decoded.length<=size,'MODEL_BASE64_INVALID');
        for(let at=0;at<decoded.length;at++)bytes[offset+at]=decoded.charCodeAt(at);
        offset+=decoded.length;await task.tick();
    }
    need(offset===size,'MODEL_BASE64_INVALID');task.check();return bytes;
}
async function hash(bytes){need(globalThis.crypto?.subtle,'MODEL_CRYPTO_UNAVAILABLE');return new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));}
const hex=bytes=>Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');

export async function packModel(model,{label='',learningState=undefined,practice=undefined,shouldCancel}={}){
    const task=codecTask(shouldCancel);
    try{
    task.check();
    need(model&&typeof model==='object','MODEL_KIND_INVALID');
    // Take ownership before the first async model validation/hash, just as we
    // do for parameter and scene arrays. A caller may edit material meanwhile.
    const study=practice===undefined?null:structuredClone(practice);
    const replay=learningState===undefined?undefined:cloneSession(learningStateValue(learningState));
    if(model.schema===TERNARY)validateNeural(model);
    const snapshot={...model},limit=fileLimit(model);let copied=0;const buffers=new Set();
    // Machine metadata, like the coordinates and rehearsal state, is owned
    // before validation/hash can yield. Program bytes remain literal RAM data.
    if(model.schema===GEOMETRIC_MACHINE||model.schema===GEOMETRIC_GUEST)snapshot.machine={...model.machine};
    if(Object.hasOwn(model,'language'))snapshot.language=ownedCausalLanguage(model.language);
    if(Object.hasOwn(model,'sharedFeatures'))snapshot.sharedFeatures=ownedSharedFeatures(model.sharedFeatures);
    for(const [name,value] of Object.entries(model))if(ArrayBuffer.isView(value)){
        if(model.schema===LANGUAGE_SCENE||geometricSchema(model.schema)){need(value instanceof Float32Array&&value.buffer instanceof ArrayBuffer,'MODEL_SCENE_ARRAY_INVALID');
            need(!buffers.has(value.buffer),'MODEL_SCENE_ARRAY_ALIAS');buffers.add(value.buffer);}
        copied+=value.byteLength;need(copied<=limit,'MODEL_FILE_TOO_LARGE');snapshot[name]=value.slice();
    }
    if(Array.isArray(model.vocab)){need(model.vocab.length<=64,'MODEL_VOCAB_INVALID');snapshot.vocab=[...model.vocab];}
    if(model.schema===LANGUAGE_SCENE||geometricSchema(model.schema)){
        need(model.scene&&typeof model.scene==='object'&&model.scene.geometry&&typeof model.scene.geometry==='object','MODEL_SCENE_INVALID');
        snapshot.scene={...model.scene,geometry:{...model.scene.geometry}};
        if(Object.hasOwn(model.scene,'roles'))snapshot.scene.roles={...model.scene.roles};
        for(const name of SCENE_ARRAYS){const array=model.scene.geometry[name];need(array instanceof Float32Array&&array.buffer instanceof ArrayBuffer,'MODEL_SCENE_ARRAY_INVALID');
            need(!buffers.has(array.buffer),'MODEL_SCENE_ARRAY_ALIAS');buffers.add(array.buffer);
            copied+=array.byteLength;need(copied<=limit,'MODEL_FILE_TOO_LARGE');snapshot.scene.geometry[name]=array.slice();}
    }
    for(const name of [...(model.schema===GEOMETRIC_GUEST?['memory']:[]),...(Object.hasOwn(model,'files')?['files']:[])]){
        const files=name==='files',ram=files?FILES_BYTES:guestDescriptor(snapshot.machine),memory=model[name];keys(memory,['schema','byteLength','pages']);
        need(!files||model.schema===GEOMETRIC_VOLUME||model.schema===GEOMETRIC_MACHINE,'MODEL_FILES_KIND_INVALID');
        need(memory.schema===PAGED_MEMORY&&memory.byteLength===ram&&Array.isArray(memory.pages)&&memory.pages.length<=(files?FILES_MAX_PAGES:ram/PAGE_BYTES),'MODEL_PAGED_MEMORY_INVALID');
        let previous=-1;const pages=[];
        for(const page of memory.pages){
            keys(page,['index','positions']);const index=integer(page.index,files?FILES_FIRST_PAGE:0,ram/PAGE_BYTES-1),array=page.positions;
            need(index>previous,'MODEL_PAGED_ORDER_INVALID');previous=index;
            need(array instanceof Float32Array&&array.length===PAGE_SCALARS&&array.buffer instanceof ArrayBuffer
                &&array.byteOffset===0&&array.buffer.byteLength===PAGE_SCALARS*4,'MODEL_PAGED_POSITIONS_INVALID');
            need(!buffers.has(array.buffer),'MODEL_SCENE_ARRAY_ALIAS');buffers.add(array.buffer);
            copied+=array.byteLength;need(copied<=limit,'MODEL_FILE_TOO_LARGE');pages.push({index,positions:array.slice()});
        }
        snapshot[name]={schema:PAGED_MEMORY,byteLength:ram,pages};
    }
    if(Object.hasOwn(model,'tensor')){
        need(geometricSchema(model.schema)&&model.schema!==GEOMETRIC,'MODEL_TENSOR_KIND_INVALID');
        const tensor=model.tensor,memory=tensor?.memory;keys(memory,['schema','byteLength','fixedCloud','pages']);
        need(Array.isArray(memory.pages),'MODEL_TENSOR_MEMORY_INVALID');
        const metadata={...tensor,memory:{schema:memory.schema,byteLength:memory.byteLength,fixedCloud:memory.fixedCloud,pageCount:memory.pages.length}};
        tensorMetadata(metadata,snapshot.scene.geometry.clouds);
        // The large logical shape does not allocate its absent pages. Reject a
        // physically oversized checkpoint before cloning any tensor coordinates.
        need(copied+memory.pages.length*(PAGE_BYTES+4)+HEADER+DIGEST<=limit,'MODEL_FILE_TOO_LARGE');
        let previous=-1;const pages=[];
        for(const page of memory.pages){
            keys(page,['index','cells']);const index=integer(page.index,0,Math.ceil(memory.byteLength/PAGE_BYTES)-1),array=page.cells;
            need(index>previous,'MODEL_PAGED_ORDER_INVALID');previous=index;
            need(array instanceof Uint32Array&&array.length===1024&&array.buffer instanceof ArrayBuffer
                &&array.byteOffset===0&&array.buffer.byteLength===PAGE_BYTES,'MODEL_TENSOR_CELLS_INVALID');
            need(!buffers.has(array.buffer),'MODEL_SCENE_ARRAY_ALIAS');buffers.add(array.buffer);
            copied+=array.byteLength;pages.push({index,cells:array.slice()});
        }
        snapshot.tensor={...metadata,memory:{schema:memory.schema,byteLength:memory.byteLength,fixedCloud:memory.fixedCloud,pages}};
    }
    model=await validate(snapshot,shouldCancel);task.check();labelValue(label);
    const kind=model.schema===TERNARY?'ternary':geometricSchema(model.schema)?'geometric':'language';
    const metadata=kind==='ternary'?{schema:model.schema,neurons:model.neurons,factorCount:model.factorCount}:
        kind==='geometric'?{schema:model.schema,vocab:[...model.vocab],context:model.context,hidden:model.hidden,bits:model.bits,scale:model.scale}:
        {schema:model.schema,vocab:[...model.vocab],context:model.context,hidden:model.hidden,seed:model.seed,rng:model.rng,steps:model.steps};
    if(model.schema===GEOMETRIC_VOLUME||model.schema===GEOMETRIC_MACHINE||model.schema===GEOMETRIC_GUEST)metadata.axisBits=model.axisBits;
    if(model.schema===GEOMETRIC_MACHINE||model.schema===GEOMETRIC_GUEST)metadata.machine={...model.machine};
    if(model.schema===GEOMETRIC_GUEST)metadata.memory={schema:PAGED_MEMORY,byteLength:model.memory.byteLength,pageCount:model.memory.pages.length};
    if(Object.hasOwn(model,'files'))metadata.files={schema:PAGED_MEMORY,byteLength:FILES_BYTES,pageCount:model.files.pages.length};
    if(Object.hasOwn(model,'tensor'))metadata.tensor={...model.tensor,memory:{schema:SINGLE_CLOUD_MEMORY,byteLength:model.tensor.memory.byteLength,
        fixedCloud:model.tensor.memory.fixedCloud,pageCount:model.tensor.memory.pages.length}};
    if(Object.hasOwn(model,'tensorBinding'))metadata.tensorBinding=model.tensorBinding;
    if(Object.hasOwn(model,'language'))metadata.language=ownedCausalLanguage(model.language);
    if(Object.hasOwn(model,'sharedFeatures'))metadata.sharedFeatures=ownedSharedFeatures(model.sharedFeatures);
    if(model.schema===LANGUAGE_SCENE||geometricSchema(model.schema))metadata.scene={schema:model.scene.schema,time:model.scene.time,
        geometry:Object.fromEntries(GEOMETRY_SCALARS.map(name=>[name,model.scene.geometry[name]])),
        ...(Object.hasOwn(model.scene,'roles')?{roles:{...model.scene.roles}}:{})};
    const names=kind==='ternary'?['factors','states']:kind==='geometric'?[...SCENE_ARRAYS.map(name=>'scene.'+name),...(model.schema===GEOMETRIC_GUEST?['memory.pageIndices','memory.pagePositions']:[]),...(Object.hasOwn(model,'files')?['files.pageIndices','files.pagePositions']:[]),...(Object.hasOwn(model,'tensor')?['tensor.memory.pageIndices','tensor.memory.pageCells']:[])]:
        [...L_ARRAYS,...(model.schema===LANGUAGE_SCENE?SCENE_ARRAYS.map(name=>'scene.'+name):[])];
    const pageIndices=model.schema===GEOMETRIC_GUEST?Float32Array.from(model.memory.pages,page=>page.index):null;
    const filesIndices=Object.hasOwn(model,'files')?Float32Array.from(model.files.pages,page=>page.index):null;
    const tensorIndices=Object.hasOwn(model,'tensor')?Float32Array.from(model.tensor.memory.pages,page=>page.index):null;
    // Both page sections are binary. Metadata stays constant-sized as the
    // number of allocated coordinate pages grows.
    const arrayFor=name=>name.startsWith('scene.')?model.scene.geometry[name.slice(6)]:name==='memory.pageIndices'?pageIndices:
        name==='memory.pagePositions'?{length:model.memory.pages.length*PAGE_SCALARS}:name==='files.pageIndices'?filesIndices:
        name==='files.pagePositions'?{length:model.files.pages.length*PAGE_SCALARS}:name==='tensor.memory.pageIndices'?tensorIndices:
        name==='tensor.memory.pageCells'?{length:model.tensor.memory.pages.length*1024}:model[name];
    let offset=0;const sections=names.map(name=>{
        const values=arrayFor(name),encoding=kind==='ternary'?'trit2':name==='tensor.memory.pageCells'?'u32le':'f32le',bytes=encoding==='trit2'?Math.ceil(values.length/4):values.length*4;
        const descriptor={name,encoding,count:values.length,offset,bytes};offset+=bytes;return descriptor;
    });
    const manifest={schema:MODEL_FILE_SCHEMA,kind,label,model:metadata,sections,...(replay===undefined?{}:{learningState:replay}),...(study?{practice:study}:{})},shape=metadataShape(manifest);
    const meta=encoder.encode(canonical(manifest));metaFits(manifest,meta.length);
    const size=HEADER+meta.length+offset+DIGEST;need(size<=limit,'MODEL_FILE_TOO_LARGE');
    const bytes=new Uint8Array(size),view=new DataView(bytes.buffer);bytes.set(encoder.encode(MAGIC));
    view.setUint16(8,1,true);view.setUint16(10,HEADER,true);view.setUint32(12,meta.length,true);
    view.setUint32(16,offset,true);view.setUint16(20,sections.length,true);view.setUint32(24,size,true);
    bytes.set(meta,HEADER);const start=HEADER+meta.length;
    for(const s of sections){const values=arrayFor(s.name),at=start+s.offset;
        if(s.encoding==='trit2')for(let i=0;i<values.length;i++)bytes[at+(i>>2)]|=(values[i]/90)<<((i&3)*2);
        else if(s.name.endsWith('.pagePositions'))for(let page=0;page<memoryFor(model,pageSectionName(s.name)).pages.length;page++){
            const positions=memoryFor(model,pageSectionName(s.name)).pages[page].positions;for(let i=0;i<PAGE_SCALARS;i++)view.setFloat32(at+(page*PAGE_SCALARS+i)*4,positions[i],true);
            await task.tick();
        }else if(s.name==='tensor.memory.pageCells')for(let page=0;page<model.tensor.memory.pages.length;page++){
            const cells=model.tensor.memory.pages[page].cells;for(let i=0;i<1024;i++)view.setUint32(at+(page*1024+i)*4,cells[i],true);
            await task.tick();
        }else for(let i=0;i<values.length;i++)view.setFloat32(at+i*4,values[i],true);
        await task.tick();
    }
    const digest=await hash(bytes.subarray(0,size-DIGEST));task.check();bytes.set(digest,size-DIGEST);
    const base64=await bytesToBase64Async(bytes,task);task.check();
    return {bytes,base64,id:hex(digest),byteLength:size,modelBytes:shape.modelBytes,kind,label,
        ...(replay===undefined?{}:{learningState:cloneSession(replay),learningStateBytes:encoder.encode(canonical(replay)).byteLength})};
    }finally{task.close();}
}

export async function unpackModel(source,{shouldCancel}={}){
    const task=codecTask(shouldCancel);
    try{
    task.check();
    // Typed-array callers retain ownership: copy before the first await.
    // Base64 strings are immutable and their decoder already returns an owner.
    let bytes;
    if(typeof source==='string')bytes=await base64ToBytesAsync(source,task);
    else {need(source instanceof Uint8Array&&source.length>=HEADER+DIGEST&&source.length<=MAX_GUEST_MODEL_FILE_BYTES,'MODEL_FILE_SIZE_INVALID');bytes=source.slice();}
    task.check();need(bytes.length>=HEADER+DIGEST,'MODEL_FILE_SIZE_INVALID');
    const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
    need(decoder.decode(bytes.subarray(0,8))===MAGIC&&view.getUint16(8,true)===1,'MODEL_FILE_VERSION_INVALID');
    need(view.getUint16(10,true)===HEADER&&view.getUint16(22,true)===0&&view.getUint32(28,true)===0,'MODEL_HEADER_INVALID');
    const metaBytes=view.getUint32(12,true),payloadBytes=view.getUint32(16,true),size=view.getUint32(24,true);
    need(metaBytes>0&&metaBytes<=META_LIMIT+PRACTICE_LIMIT&&size===bytes.length&&HEADER+metaBytes+payloadBytes+DIGEST===size,'MODEL_FILE_SIZE_INVALID');
    const digest=await hash(bytes.subarray(0,size-DIGEST)),expected=bytes.subarray(size-DIGEST);task.check();
    need(digest.every((b,i)=>b===expected[i]),'MODEL_INTEGRITY_MISMATCH');
    const text=decoder.decode(bytes.subarray(HEADER,HEADER+metaBytes));let manifest;
    try {manifest=JSON.parse(text);}catch {throw new Error('MODEL_METADATA_INVALID');}
    // Equality also rejects duplicate JSON keys, alternate number spellings,
    // unaccounted fields and whitespace in externally supplied metadata.
    const canonicalBytes=encoder.encode(canonical(manifest));
    need(canonicalBytes.length===metaBytes&&canonicalBytes.every((b,i)=>b===bytes[HEADER+i]),'MODEL_METADATA_NONCANONICAL');
    metaFits(manifest,metaBytes);
    const shape=metadataShape(manifest);need(size<=fileLimit(manifest.model),'MODEL_FILE_SIZE_INVALID');
    need(shape.payloadBytes===payloadBytes&&view.getUint16(20,true)===manifest.sections.length,'MODEL_SECTIONS_INVALID');
    let model={...manifest.model};const start=HEADER+metaBytes;
    const paged={memory:{indices:null,positions:null},files:{indices:null,positions:null},'tensor.memory':{indices:null,cells:null}};
    for(const s of manifest.sections){const at=start+s.offset;
        if(s.encoding==='trit2'){
            const values=new Uint8Array(s.count);
            for(let i=0;i<s.count;i++){const value=(bytes[at+(i>>2)]>>((i&3)*2))&3;need(value!==3,'MODEL_TERNARY_CODE_INVALID');values[i]=value*90;}
            if(s.count%4)need(bytes[at+s.bytes-1]>>((s.count%4)*2)===0,'MODEL_TERNARY_PADDING_INVALID');model[s.name]=values;
        }else if(s.name.endsWith('.pagePositions')){
            const name=pageSectionName(s.name),pagePositions=[];paged[name].positions=pagePositions;
            for(let page=0;page<memoryFor(model,name).pageCount;page++){
                const values=new Float32Array(PAGE_SCALARS);
                for(let i=0;i<PAGE_SCALARS;i++){
                    const value=view.getFloat32(at+(page*PAGE_SCALARS+i)*4,true);need(Number.isFinite(value),'MODEL_FLOAT_INVALID');values[i]=value;
                }
                pagePositions.push(values);
                await task.tick();
            }
        }else if(s.name==='tensor.memory.pageCells'){
            const pages=[];paged['tensor.memory'].cells=pages;
            for(let page=0;page<model.tensor.memory.pageCount;page++){
                const cells=new Uint32Array(1024);for(let i=0;i<1024;i++)cells[i]=view.getUint32(at+(page*1024+i)*4,true);
                pages.push(cells);await task.tick();
            }
        }else{
            const values=new Float32Array(s.count);for(let i=0;i<s.count;i++){const value=view.getFloat32(at+i*4,true);need(Number.isFinite(value),'MODEL_FLOAT_INVALID');values[i]=value;}
            if(s.name.startsWith('scene.'))model.scene.geometry[s.name.slice(6)]=values;
            else if(s.name.endsWith('.pageIndices'))paged[pageSectionName(s.name)].indices=values;else model[s.name]=values;
        }
        await task.tick();
    }
    for(const name of [...(model.schema===GEOMETRIC_GUEST?['memory']:[]),...(Object.hasOwn(model,'files')?['files']:[])]){
        const memory=model[name],pages=[],{indices:pageIndices,positions:pagePositions}=paged[name];let previous=-1;
        for(let i=0;i<memory.pageCount;i++){
            const index=integer(pageIndices[i],name==='files'?FILES_FIRST_PAGE:0,memory.byteLength/PAGE_BYTES-1);need(index>previous,'MODEL_PAGED_ORDER_INVALID');previous=index;
            pages.push({index,positions:pagePositions[i]});
        }
        model[name]={schema:PAGED_MEMORY,byteLength:memory.byteLength,pages};
    }
    if(Object.hasOwn(model,'tensor')){
        const memory=model.tensor.memory,pages=[],{indices,cells}=paged['tensor.memory'];let previous=-1;
        for(let i=0;i<memory.pageCount;i++){
            const index=integer(indices[i],0,Math.ceil(memory.byteLength/PAGE_BYTES)-1);need(index>previous,'MODEL_PAGED_ORDER_INVALID');previous=index;
            pages.push({index,cells:cells[i]});
        }
        model.tensor={...model.tensor,memory:{schema:SINGLE_CLOUD_MEMORY,byteLength:memory.byteLength,fixedCloud:memory.fixedCloud,pages}};
    }
    model=await validate(model,shouldCancel);task.check();
    const base64=await bytesToBase64Async(bytes,task);task.check();
    return {model,bytes:bytes.slice(),base64,id:hex(digest),byteLength:size,modelBytes:shape.modelBytes,kind:manifest.kind,label:manifest.label,
        ...(manifest.practice?{practice:manifest.practice}:{}),
        ...(Object.hasOwn(manifest,'learningState')?{learningState:cloneSession(manifest.learningState),
            learningStateBytes:encoder.encode(canonical(manifest.learningState)).byteLength}:{})};
    }finally{task.close();}
}
