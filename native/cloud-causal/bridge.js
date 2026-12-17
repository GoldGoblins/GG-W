/* Native causal backend for the existing coordinate-authoritative machine.
 * The outer bounded worker owns admission, deadlines, request IDs and ACKs.
 * This module keeps its seed private and never writes a checkpoint or starts
 * autonomous work. Math callbacks are captured here before request input.
 */
import {createRequire} from 'node:module';
import * as C from '../../qml/components/engine/RelationCloudGeometricComputer.js';
import * as L from '../../qml/components/engine/RelationCloudCausalLanguage.js';
import * as P from '../../qml/components/engine/RelationCloudPagedGeometry.js';
import {observeGeometry} from '../../qml/components/engine/RelationCloudGeometry.js';
import {nativeBatchCapacity} from '../../qml/components/engine/RelationCloudNativeClient.js';
import * as CausalPolicy from '../../qml/components/engine/RelationCloudTrainingPolicy.js';

const require=createRequire(import.meta.url),exp=Math.exp,log=Math.log;
const groupsAllowed=new Set(['language','arithmetic','logic','geometry','science','state','replay']);
const METRIC_SCOPE='Teacher-forced answer-byte loss and exact-byte accuracy; macro average over present knowledge groups.';
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const encoder=new TextEncoder();
const fields=['width','layers','heads','ffn','context'];
const configOf=model=>Object.fromEntries([...fields,...(Object.hasOwn(model.language,'factorRank')?['factorRank']:[])].map(k=>[k,model.language[k]]));
function arrayBytes(root){const visited=new Set(),buffers=new Set();function visit(x){if(!x||typeof x!=='object'||visited.has(x))return;visited.add(x);if(ArrayBuffer.isView(x)){buffers.add(x.buffer);return;}for(const y of Object.values(x))visit(y);}visit(root);return [...buffers].reduce((n,b)=>n+b.byteLength,0);}
// These immutable address salts are the existing Paged canonical codebook,
// not observations of model data or a second decoded parameter authority.
function salt(word,axis){let x=(word+Math.imul(axis+1,0x9e3779b1))>>>0;x^=x>>>16;x=Math.imul(x,0x7feb352d)>>>0;x^=x>>>15;x=Math.imul(x,0x846ca68b)>>>0;x^=x>>>16;return x&(axis===2?1023:2047);}
function zeroCell(word){return (salt(word,0)|(salt(word,1)<<11)|(salt(word,2)<<22))>>>0;}
function observedWord(cell,word){return ((((cell&2047)-salt(word,0))&2047)|(((((cell>>>11)&2047)-salt(word,1))&2047)<<11)|((((cell>>>22)-salt(word,2))&1023)<<22))>>>0;}
function encodedWord(value,word){return ((((value&2047)+salt(word,0))&2047)|(((((value>>>11)&2047)+salt(word,1))&2047)<<11)|(((((value>>>22)+salt(word,2))&1023))<<22))>>>0;}
function scratchBaseOf(model,N){
    const memory=model.tensor.memory,used=new Set(memory.pages.map(p=>p.index)),
        firstWeight=Math.floor(model.language.offset*2/P.PAGE_BYTES),lastWeight=Math.floor(((model.language.offset+N)*2-1)/P.PAGE_BYTES),
        pagesNeeded=4*1024*1024/P.PAGE_BYTES,fullPages=Math.floor(memory.byteLength/P.PAGE_BYTES);
    let length=0;
    for(let page=fullPages-1;page>=0;page--){
        if(used.has(page)||page>=firstWeight&&page<=lastWeight){length=0;continue;}
        if(++length===pagesNeeded)return page*P.WORDS_PER_PAGE;
    }
    throw new RangeError('NATIVE_CAUSAL_SCRATCH_CAPACITY');
}
function descriptor(model,cachedPose=null){
    const config=L.config(configOf(model)),map=L.layout(config),N=map.parameterCount;
    need(model.tensor?.memory.schema===P.SINGLE_CLOUD_MEMORY_SCHEMA,'NATIVE_CAUSAL_PACKED_MEMORY_REQUIRED');
    need(config.width<=64&&config.layers<=5&&config.ffn<=256&&(config.factorRank??0)<=64&&config.context<=32&&N<=100000,'NATIVE_CAUSAL_SHAPE_UNSUPPORTED');
    const pose=cachedPose??observeGeometry(model.scene.geometry,model.scene.time).pose;
    need(Array.from({length:9},(_,i)=>P.certifyPackedPose(pose,i)).every(Boolean),'NATIVE_CAUSAL_POSE_UNSAFE');
    return {config,map,N,scratchBaseWord:scratchBaseOf(model,N),pose:{centers:pose.centers.slice(),frames:pose.frames.slice()}};
}
function rowsOf(examples,config,groupNames,{optional=false}={}){
    if(optional&&examples===undefined)return [];
    need(Array.isArray(examples)&&examples.length>=1&&examples.length<=32,'NATIVE_CAUSAL_EXAMPLES_INVALID');
    return examples.map(value=>{
        need(value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join('|')==='group|input|target','NATIVE_CAUSAL_EXAMPLE_INVALID');
        const {group,input,target}=value;
        need(groupsAllowed.has(group)&&typeof input==='string'&&input.length<=8192&&typeof target==='string'&&target.length>0&&target.length<=256,'NATIVE_CAUSAL_EXAMPLE_INVALID');
        const prefix=encoder.encode(input),answer=encoder.encode(target);
        need(answer.length>=1&&prefix.length+answer.length<=config.context,'GEOMETRIC_KNOWLEDGE_CONTEXT_REQUIRED');
        if(!groupNames.includes(group))groupNames.push(group);
        return {group,tokens:Uint16Array.from([L.BOS,...prefix,...answer]),start:prefix.length,count:answer.length};
    });
}
function packedPrefix(model,N){
    const count=Math.ceil((model.language.offset+N)/2),out=new Uint32Array(count),pages=model.tensor.memory.pages;
    need(count<=1000000,'NATIVE_CAUSAL_SOURCE_BUDGET');
    let pageAt=0;
    for(let word=0;word<count;word++){
        const index=Math.floor(word/1024);while(pageAt<pages.length&&pages[pageAt].index<index)pageAt++;
        out[word]=pageAt<pages.length&&pages[pageAt].index===index?pages[pageAt].cells[word%1024]:zeroCell(word);
    }return out;
}
function patchCandidate(source,packed,updated,weights,N,{advanceSteps=true}={}){
    const candidate=structuredClone(source),memory=candidate.tensor.memory,first=source.language.offset,last=first+N,
        begin=Math.floor(first/2),end=Math.ceil(last/2),pages=new Map(memory.pages.map(p=>[p.index,p]));
    need(updated.length===packed.length,'NATIVE_CAUSAL_RESULT_INVALID');
    for(let word=0;word<updated.length;word++){
        if(word<begin||word>=end){need(updated[word]===packed[word],'NATIVE_CAUSAL_OUTSIDE_WRITE');continue;}
        if(word*2>=first&&word*2+1<last){
            const index=word*2-first,value=((weights[index]&65535)|((weights[index+1]&65535)<<16))>>>0;
            need(updated[word]===encodedWord(value,word),'NATIVE_CAUSAL_COORDINATE_MISMATCH');
        }else{
            const value=observedWord(updated[word],word),prior=observedWord(packed[word],word);
            for(let half=0;half<2;half++){
                const index=word*2+half,actual=(value>>>(half*16))&65535;
                if(index<first||index>=last)need(actual===((prior>>>(half*16))&65535),'NATIVE_CAUSAL_BOUNDARY_WRITE');
                else need(actual===(weights[index-first]&65535),'NATIVE_CAUSAL_COORDINATE_MISMATCH');
            }
        }
        if(updated[word]===packed[word])continue;
        const index=Math.floor(word/1024);let page=pages.get(index);
        if(!page){page={index,cells:Uint32Array.from({length:1024},(_,i)=>zeroCell(index*1024+i))};pages.set(index,page);}
        page.cells[word%1024]=updated[word];
    }
    memory.pages=[...pages.values()].sort((a,b)=>a.index-b.index);if(advanceSteps)candidate.language.steps++;
    return candidate;
}
// The session source already passed full independent admission and all nine
// packed-pose certificates. Observe fresh canonical cells, reuse the exact
// existing growth rule, and construct one private untrained candidate. No
// decoded coefficients or growth owner survive this finite operation.
async function growPackedSource(source,description,requested,budgetMs,check){
    need(requested&&typeof requested==='object'&&!Array.isArray(requested)
        &&Object.keys(requested).every(key=>['kind','add','seed','featureRow'].includes(key)),'GEOMETRIC_LANGUAGE_GROWTH_OPTIONS_INVALID');
    const settings={kind:requested.kind??'ffn',add:requested.add??1,seed:requested.seed??source.language.seed,
        ...(Object.hasOwn(requested,'featureRow')?{featureRow:requested.featureRow}:{})};
    need(settings.kind==='ffn'||settings.kind==='layer','CAUSAL_GROW_KIND_INVALID');
    const next=L.config({...description.config,[settings.kind==='ffn'?'ffn':'layers']:
        description.config[settings.kind==='ffn'?'ffn':'layers']+settings.add}),newCount=L.layout(next).parameterCount,
        capacity=source.tensor.rows*(source.tensor.rank??source.tensor.columns);
    need(source.language.offset+newCount<=capacity&&2*(source.language.offset+newCount)<=source.tensor.memory.byteLength,'GEOMETRIC_LANGUAGE_OVERLAP');
    const packed=packedPrefix(source,newCount),weights=new Int16Array(description.N),offset=source.language.offset;
    for(let i=0;i<newCount;i++){
        if((i&1023)===0)check();const half=offset+i,word=half>>>1,value=(observedWord(packed[word],word)>>>((half&1)*16))&65535;
        if(i<description.N)weights[i]=value;else need(value===0,'GEOMETRIC_LANGUAGE_GROWTH_OCCUPIED');
    }
    check();const grown=await L.growAsync(description.config,weights,{...settings,budgetMs:budgetMs(),shouldCancel:()=>{check();return false;}});
    need(grown.status==='PASS','GEOMETRIC_LANGUAGE_BUDGET');check();
    need(grown.afterParameters===newCount&&grown.beforeParameters===description.N,'NATIVE_CAUSAL_RESULT_INVALID');
    const updated=packed.slice(),first=offset>>>1,last=Math.ceil((offset+newCount)/2);
    for(let word=first;word<last;word++){
        if((word&1023)===0)check();let value=observedWord(packed[word],word);
        for(let part=0;part<2;part++){
            const index=word*2+part-offset;if(index<0||index>=newCount)continue;
            const mask=part?0xffff:0xffff0000;value=((value&mask)|((grown.weights[index]&65535)<<(part*16)))>>>0;
        }
        updated[word]=encodedWord(value,word);need(observedWord(updated[word],word)===value,'NATIVE_CAUSAL_COORDINATE_MISMATCH');
    }
    check();const model=patchCandidate(source,packed,updated,grown.weights,newCount,{advanceSteps:false});
    model.language={...model.language,...grown.config};check();
    const {weights:discardedWeights,...metadata}=grown;return {...metadata,model};
}
function previewOf(sample,pose,scratchBaseWord){
    const count=sample[0],phase=sample[1],total=sample[2],stage=sample[3];
    need(count<=256&&count<=total&&phase<=7&&stage>=1&&stage<=5,'NATIVE_CAUSAL_SAMPLE_INVALID');
    const arenaBaseWord=scratchBaseWord,sampleBaseWord=count?sample[4]/4:scratchBaseWord;
    need(Number.isInteger(sampleBaseWord)&&sampleBaseWord>=arenaBaseWord&&sampleBaseWord+total<=arenaBaseWord+1024*1024,'NATIVE_CAUSAL_SAMPLE_INVALID');
    const addresses=new Uint32Array(count),cells=new Uint32Array(count),clouds=new Uint8Array(count),positions=new Float32Array(count*3);
    for(let i=0;i<count;i++){
        const address=sample[4+i*3],cell=sample[5+i*3],cloud=sample[6+i*3];
        need(address%4===0&&address/4>=sampleBaseWord&&address/4<sampleBaseWord+total&&cloud===Math.floor(address/4096)%9,'NATIVE_CAUSAL_SAMPLE_INVALID');
        addresses[i]=address;cells[i]=cell;clouds[i]=cloud;
        const x=((cell&2047)+.5)/2048-.5,y=(((cell>>>11)&2047)+.5)/2048-.5,z=((cell>>>22)+.5)/1024-.5,p=cloud*3,f=cloud*9;
        for(let d=0;d<3;d++)positions[i*3+d]=pose.centers[p+d]+pose.frames[f+d]*x+pose.frames[f+3+d]*y+pose.frames[f+6+d]*z;
    }
    return {schema:'gg.cloud-causal.native-register-sample.v1',source:'native-packed-registers',
        addressSpace:'tensor-packed-scratch',scratchBaseWord:sampleBaseWord,arenaBaseWord,verified:true,
        phase:['','TRAIN','BALANCE','TRAIN_AFTER','VALIDATION','SCORE'][stage]+'/'+['','INPUT','ATTENTION','FFN','OUTPUT','LOSS','BACKWARD','BALANCE'][phase],
        addresses,cells,clouds,positions,totalPoints:total,storedPoints:total};
}
function metricOf(raw,N,G,stage,rows,labels){
    const groups={};for(const row of rows)if(!Object.hasOwn(groups,row.group)){
        const index=labels.indexOf(row.group),at=N+16+stage*G*3+index*3;
        groups[row.group]={loss:raw[at],accuracy:raw[at+1],examples:raw[at+2]};
        need(Number.isFinite(raw[at])&&raw[at]>=0&&Number.isFinite(raw[at+1])&&raw[at+1]>=0&&raw[at+1]<=1&&raw[at+2]===rows.filter(r=>r.group===row.group).length,'NATIVE_CAUSAL_METRICS_INVALID');
    }
    return {loss:raw[N+stage*2],accuracy:raw[N+stage*2+1],examples:rows.length,groups,scope:METRIC_SCOPE};
}
function verifiedDirectMath(addon){
    if(addon.directMathAvailable!==1||typeof addon.batchV2Direct!=='function'||typeof addon.v8Math!=='function')return false;
    const edges=Float64Array.of(-Infinity,-800,-745,-709,-100,-10,-1,-Number.MIN_VALUE,-0,0,Number.MIN_VALUE,
        2**-1022,.1,.5,1,2,10,100,709,710,Infinity,NaN);
    try{for(let op=0;op<2;op++){
        const values=addon.v8Math(op,edges);if(!(values instanceof Float64Array)||values.length!==edges.length)return false;
        for(let i=0;i<edges.length;i++)if(!Object.is(values[i],op===0?exp(edges[i]):log(edges[i])))return false;
    }return true;}catch{return false;}
}
function compute(addon,source,description,examples,validation,options,check,directMath=false,scoreOnly=false,observeGrowth=true,rowReceipts=false,observe=true,intermediateTrain=false){
    const began=performance.now(),{config,N,pose,scratchBaseWord}=description,labels=[],train=scoreOnly?[]:rowsOf(examples,config,labels),
        heldout=scoreOnly?rowsOf(examples,config,labels):rowsOf(validation,config,labels,{optional:true}),rows=[...train,...heldout],G=labels.length,
        strategy=scoreOnly?'mean':options.gradientStrategy??'mean',rate=scoreOnly?.1:options.learningRate??.1,clip=scoreOnly?1:options.clipNorm??1;
    need(strategy==='mean'||strategy==='domain-minnorm','CAUSAL_BATCH_GRADIENT_STRATEGY_INVALID');
    need(Number.isFinite(rate)&&rate>0&&rate<=1&&Number.isFinite(clip)&&clip>0&&clip<=100,'NATIVE_CAUSAL_RATE_INVALID');
    if(!scoreOnly)need(source.language.steps<2**48-1,'GEOMETRIC_COUNTER_OVERFLOW');
    const requested={gradientMask:scoreOnly?'all':options.gradientMask??'all',...(!scoreOnly&&Object.hasOwn(options,'growthBase')?{growthBase:options.growthBase}:{})},
        suppliedMask=L.batchParameterMask(config,requested);
    need(nativeBatchCapacity(config,examples,scoreOnly?[]:validation??[],strategy,suppliedMask).supported,'NATIVE_CAUSAL_REQUEST_CAPACITY');
    const mask=suppliedMask??new Uint8Array(N).fill(1),
        T=Math.max(...rows.map(r=>r.tokens.length-1)),head=config.width/config.heads,rc=T*head/2,rope=new Float64Array(rc*4);
    for(let t=0;t<T;t++)for(let i=0;i<head;i+=2){const angle=t*10000**(-i/head),at=t*head/2+i/2;rope[at]=Math.cos(angle);rope[rc+at]=Math.sin(angle);rope[rc*2+at]=Math.cos(-angle);rope[rc*3+at]=Math.sin(-angle);}
    const packed=packedPrefix(source,N),tokens=Uint16Array.from(rows.flatMap(r=>Array.from(r.tokens))),infos=[];let offset=0;
    for(const row of rows){infos.push(offset,row.tokens.length,row.start,row.count,labels.indexOf(row.group));offset+=row.tokens.length;}
    const cfg=Int32Array.from([config.width,config.layers,config.heads,config.ffn,config.factorRank??0,train.length,heldout.length,N,source.language.offset,T,G,Number(strategy==='domain-minnorm'),...infos,scratchBaseWord,...(intermediateTrain?[1]:[])]),
        workspace=new Float64Array(65536),raw=new Float64Array(N+16+G*9+(rowReceipts?heldout.length*2:0)),settings=Float64Array.of(rate,clip),
        packedOut=new Uint32Array(packed.length),sample=new Uint32Array(772),
        math=(operation,values)=>{check();need(operation===0||operation===1,'NATIVE_CAUSAL_MATH_INVALID');
            if(directMath)need(values.length===0,'NATIVE_CAUSAL_CHECKPOINT_INVALID');
            else for(let i=0;i<values.length;i++)values[i]=operation===0?exp(values[i]):log(values[i]);check();},
        execute=scoreOnly?(directMath?addon.scoreV2Direct:addon.scoreV2):(directMath?addon.batchV2Direct:addon.batchV2);
    need(typeof execute==='function','NATIVE_CAUSAL_SCORE_UNAVAILABLE');
    check();const kernelBegan=performance.now();need(execute(packed,tokens,cfg,rope,workspace,raw,math,mask,settings,packedOut,sample)===0,'NATIVE_CAUSAL_JOB_FAILED');
    const kernelMs=performance.now()-kernelBegan,executionStats=addon.executionStats?.();check();
    if(scoreOnly){
        need(packedOut.every((value,index)=>value===packed[index]),'NATIVE_CAUSAL_SCORE_MUTATED_SOURCE');
        const score=metricOf(raw,N,G,0,heldout,labels),registerSample=observe?previewOf(sample,pose,scratchBaseWord):null,
            marshalBytes=arrayBytes({packed,tokens,cfg,rope,workspace,raw,mask,settings,packedOut,sample,registerSample});
        return {status:'PASS',...score,virtualTransitions:raw[N+10],cpuMs:performance.now()-began,nativeKernelMs:kernelMs,registerSample,
            native:{backend:'strict-f64-c-napi',mathPolicy:directMath?'installed-v8-direct':'captured-js-callback',
                codecPolicy:addon.simdCodecAvailable===1?'avx2-integer-8word':'scalar-packed',
                trainedRows:0,trainAfterRows:0,scoreRows:heldout.length,heldoutRows:0,changedCoefficients:0,
                mathHostCallbacks:executionStats?.[0]??(directMath?1+heldout.length:raw[N+14]),parallelDomainGroups:0,
                packedWrites:raw[N+8],packedReads:raw[N+9],spanPasses:raw[N+10],coordinateReservedBytes:4*1024*1024,
                coordinateUsedPeakBytes:raw[N+11]*4,rowOperandsPeakBytes:raw[N+12],stageWeightOperandBytes:N*8,
                ...(executionStats?.length>5?{stageTransposeOperandBytes:executionStats[5]}:{}),
                ...(executionStats?.length>6?{projectedGradientCoefficients:executionStats[6]}:{}),
                ...(executionStats?.length>9?{trainWorkers:executionStats[8],scoreWorkers:executionStats[9]}:{}),
                stageWeightHalfwordObservations:executionStats?.[4]??N,repeatedWeightObservationsAvoided:(heldout.length-1)*N,
                batchOperandBytes:executionStats?.[7]??(2*N*8+48),workers:raw[N+13],mathCalls:raw[N+14],mathValues:raw[N+15],marshalArrayBytes:marshalBytes,
                scope:'Forward-only knowledge scores from actual source coordinates; no TRAIN derivative, coefficient update or model adoption. Counts are actual work; capacities exclude OS/runtime/thread/GPU memory.'}};
    }
    const weights=new Int16Array(N);for(let i=0;i<N;i++){need(Number.isInteger(raw[i])&&raw[i]>=-32768&&raw[i]<=32767,'NATIVE_CAUSAL_WEIGHTS_INVALID');weights[i]=raw[i];}
    const candidate=patchCandidate(source,packed,packedOut,weights,N),before=metricOf(raw,N,G,0,train,labels),after=intermediateTrain?null:metricOf(raw,N,G,1,train,labels),
        score=heldout.length?metricOf(raw,N,G,2,heldout,labels):null,registerSample=observe?previewOf(sample,pose,scratchBaseWord):null;
    need(Number.isFinite(raw[N+6])&&raw[N+6]>=0,'NATIVE_CAUSAL_METRICS_INVALID');
    const trainAfterRows=executionStats?.[3]??(intermediateTrain?0:train.length),
        stageWeightHalfwordObservations=executionStats?.[4]??(intermediateTrain?N:2*N),
        virtualTransitions=raw[N+10],coordinateReservedBytes=4*1024*1024,
        marshalBytes=arrayBytes({packed,tokens,cfg,rope,workspace,raw,mask,settings,packedOut,sample,weights,registerSample});
    let activatedGrowthOutputs;
    if(observeGrowth&&options.gradientMask==='norm-growth'){
        const iterator=C.causalGrowthOutputCount(config,options.growthBase,index=>{
            const half=source.language.offset+index,word=half>>>1,value=(observedWord(packedOut[word],word)>>>((half&1)*16))&65535;
            return value>=32768?value-65536:value;
        });
        let next;do{check();next=iterator.next();}while(!next.done);activatedGrowthOutputs=next.value;
    }
    return {status:'PASS',metricsComplete:!intermediateTrain,model:candidate,updates:1,examples:train.length,groups:Object.keys(before.groups),
        beforeLoss:before.loss,before,...(after?{afterLoss:after.loss,after}:{}),...(score?{validation:{status:'PASS',...score}}:{}),
        gradNorm:raw[N+6],virtualTransitions,cpuMs:performance.now()-began,nativeKernelMs:kernelMs,
        ...(rowReceipts?{validationRows:raw.slice(N+16+G*9)}:{}),
        ...(activatedGrowthOutputs===undefined?{}:{activatedGrowthOutputs}),
        native:{backend:'strict-f64-c-napi',mathPolicy:directMath?'installed-v8-direct':'captured-js-callback',
            codecPolicy:addon.simdCodecAvailable===1?'avx2-integer-8word':'scalar-packed',
            mathHostCallbacks:executionStats?.[0]??(directMath?1+train.length+trainAfterRows+heldout.length:raw[N+14]),
            parallelDomainGroups:executionStats?.[1]??0,
            changedCoefficients:executionStats?.[2]??null,trainAfterRows,
            trainedRows:train.length,
            heldoutRows:heldout.length,
            packedWrites:raw[N+8],packedReads:raw[N+9],spanPasses:virtualTransitions,
            coordinateReservedBytes,coordinateUsedPeakBytes:raw[N+11]*4,rowOperandsPeakBytes:raw[N+12],
            stageWeightOperandBytes:N*8,stageWeightHalfwordObservations,
            ...(executionStats?.length>5?{stageTransposeOperandBytes:executionStats[5]}:{}),
            ...(executionStats?.length>6?{projectedGradientCoefficients:executionStats[6]}:{}),
            ...(executionStats?.length>9?{trainWorkers:executionStats[8],scoreWorkers:executionStats[9]}:{}),
            repeatedWeightObservationsAvoided:(train.length+trainAfterRows+heldout.length)*N-stageWeightHalfwordObservations,
            batchOperandBytes:executionStats?.[7]??((G+4)*N*8+48+packed.length*4+N),
            workers:raw[N+13],mathCalls:raw[N+14],mathValues:raw[N+15],marshalArrayBytes:marshalBytes,
            scope:'Actual native canonical-cell stores/observations and private transient spans under the declared V8 math policy. Stage weight bytes are part of batch operands; row peak excludes batch operands. Capacities/high water exclude OS process/runtime/thread/GPU memory.'},
        registerSample};
}
function combineNativeWork(previous,next){
    if(!previous)return {...next,changedCoefficientWrites:next.changedCoefficients,completedDomainGroups:next.parallelDomainGroups};
    const result={...next};
    for(const key of ['mathHostCallbacks','packedWrites','packedReads','spanPasses','stageWeightHalfwordObservations',
        'repeatedWeightObservationsAvoided','trainedRows','trainAfterRows','heldoutRows','mathCalls','mathValues'])result[key]=previous[key]+next[key];
    for(const key of ['coordinateReservedBytes','coordinateUsedPeakBytes','rowOperandsPeakBytes','stageWeightOperandBytes',
        'batchOperandBytes','workers','parallelDomainGroups','marshalArrayBytes'])result[key]=Math.max(previous[key],next[key]);
    for(const key of ['trainWorkers','scoreWorkers'])if(previous[key]!==undefined||next[key]!==undefined)
        result[key]=Math.max(previous[key]??0,next[key]??0);
    result.changedCoefficientWrites=previous.changedCoefficientWrites+next.changedCoefficients;
    result.completedDomainGroups=previous.completedDomainGroups+next.parallelDomainGroups;
    result.scope=next.scope+' Counters sum the private trial steps; capacities/worker counts are peaks, not sums.';
    return result;
}

/** The returned session owns an independently admitted source and exports copies.
 * No pending result is silently adopted. The outer worker reseeds when its
 * parent accepts a different source; repeated trials use this same frozen head.
 */
export function createNativeSession(binaryPath,sourceModel,{directMath=false}={}){
    const addon=require(binaryPath);need(addon.abiVersion===2&&typeof addon.batchV2==='function','NATIVE_CAUSAL_ABI_INVALID');
    need(typeof directMath==='boolean','NATIVE_CAUSAL_MATH_POLICY_INVALID');
    const useDirectMath=directMath&&verifiedDirectMath(addon);
    let source=C.cloneModel(sourceModel),description=descriptor(source),last=null,busy=false,closed=false,growthOwner=null;
    const releaseGrowthOwner=()=>{if(growthOwner){const owner=growthOwner;growthOwner=null;C.releaseOwnedExecution(owner);}};
    const assertOpen=()=>need(!closed,'NATIVE_CAUSAL_SESSION_CLOSED');
    return Object.freeze({
        async run(kind,data={},options={},execution={}){
            assertOpen();need(!busy,'NATIVE_CAUSAL_BUSY');busy=true;last=null;
            try{
            need(options&&typeof options==='object'&&!Array.isArray(options),'GEOMETRIC_OPTIONS_INVALID');
            need(execution&&typeof execution==='object'&&!Array.isArray(execution)
                &&Object.keys(execution).every(key=>key==='observe')&&(execution.observe===undefined||typeof execution.observe==='boolean'),
                'GEOMETRIC_OPTIONS_INVALID');
            const input=structuredClone(data),opts={...options,...(options.growth?{growth:{...options.growth}}:{})},
                began=performance.now(),cancel=opts.shouldCancel,budget=opts.budgetMs??15000,observe=execution.observe??true,
                alive=()=>need(!closed&&!cancel?.(),'GEOMETRIC_CANCELLED'),
                check=()=>{alive();need(!budget||performance.now()-began<budget,'GEOMETRIC_LANGUAGE_BUDGET');};
            need(cancel===undefined||typeof cancel==='function','GEOMETRIC_CALLBACK_INVALID');
            need(Number.isFinite(budget)&&budget>=0&&budget<=3600000,'GEOMETRIC_LANGUAGE_BUDGET_INVALID');
                const trialSteps=Object.hasOwn(opts,'trialSteps')?opts.trialSteps:1;
                need(Number.isInteger(trialSteps)&&trialSteps>=1&&trialSteps<=4,'GEOMETRIC_CAUSAL_TRIAL_STEPS_INVALID');
                if(kind==='causal-score'){
                    need(!Object.hasOwn(opts,'trialSteps'),'GEOMETRIC_CAUSAL_TRIAL_STEPS_INVALID');check();
                    const directScore=useDirectMath&&typeof addon.scoreV2Direct==='function',
                        scored=compute(addon,source,description,input.examples,undefined,opts,check,directScore,true,true,false,observe);
                    scored.cpuMs=performance.now()-began;check();return structuredClone(scored);
                }
                const plan=input.qualification;
                if(plan){
                    need(addon.validationRowsAvailable===1,'NATIVE_CAUSAL_QUALIFICATION_UNAVAILABLE');
                    CausalPolicy.checkCausalQualificationPlan(plan,input.validationExamples);
                    for(const rows of [plan.discoveryExamples,plan.retentionExamples])if(rows.length)rowsOf(rows,description.config,[]);
                }
                check();let base=source,desc=description,growth=null;
                if(kind==='causal-grow-train'){
                    need(!Object.hasOwn(opts,'growthBase'),'CAUSAL_BATCH_GROWTH_BASE_INVALID');
                    const growthBase={ffn:source.language.ffn,layers:source.language.layers},
                        grown=await growPackedSource(source,description,opts.growth??{},()=>budget?Math.max(.001,budget-(performance.now()-began)):0,check);
                    need(grown.status==='PASS','GEOMETRIC_LANGUAGE_BUDGET');check();base=grown.model;desc=descriptor(base,description.pose);
                    growth={kind:opts.growth?.kind??'ffn',add:opts.growth?.add??1,seed:opts.growth?.seed??source.language.seed,
                        ...(Object.hasOwn(opts.growth??{},'featureRow')?{featureRow:opts.growth.featureRow}:{}),beforeParameters:grown.beforeParameters,afterParameters:grown.afterParameters};
                    if(opts.gradientMask==='norm-growth')opts.growthBase=growthBase;
                }else need(kind==='causal-train','NATIVE_CAUSAL_OPERATION_UNSUPPORTED');
                let result;
                if(trialSteps===1)result=compute(addon,base,desc,input.examples,input.validationExamples??opts.validationExamples,opts,check,useDirectMath,false,true,!!plan,observe);
                else{
                    let current=base,firstBefore=null,work=null,kernelMs=0,transitions=0;
                    for(let step=0;step<trialSteps;step++){
                        check();const next=compute(addon,current,desc,input.examples,
                            step===trialSteps-1?input.validationExamples??opts.validationExamples:undefined,opts,check,useDirectMath,false,step===trialSteps-1,!!plan&&step===trialSteps-1,observe,
                            step<trialSteps-1&&addon.intermediateTrainAvailable===1);
                        if(!firstBefore)firstBefore=next.before;
                        work=combineNativeWork(work,next.native);kernelMs+=next.nativeKernelMs;transitions+=next.virtualTransitions;
                        current=next.model;result=next;check();
                    }
                    result={...result,updates:trialSteps,before:firstBefore,beforeLoss:firstBefore.loss,
                        virtualTransitions:transitions,nativeKernelMs:kernelMs,native:{...work,trialSteps}};
                }
                if(growth)result.growth=growth;
                if(plan){
                    const receipt={schema:CausalPolicy.CAUSAL_QUALIFICATION_SCHEMA,validationRows:result.validationRows,
                        anchor:null,discovery:null,retention:null,stoppedAt:null,...(plan.deferGuards?{deferGuards:true}:{})};delete result.validationRows;
                    let stage;
                    while(!plan.deferGuards&&['ANCHOR','DISCOVERY','RETENTION'].includes(stage=CausalPolicy.causalQualificationStage(plan,result,receipt))){
                        const name=stage.toLowerCase();
                        try{check();
                            if(name==='anchor'){
                                const rows=plan.anchorIndices.map(index=>input.validationExamples[index]),
                                    values=Float64Array.from(plan.anchorIndices.flatMap(index=>[receipt.validationRows[index*2],receipt.validationRows[index*2+1]]));
                                receipt.anchor=CausalPolicy.causalQualificationScore(rows,values,METRIC_SCOPE);continue;
                            }
                            const directScore=useDirectMath&&typeof addon.scoreV2Direct==='function',
                                scored=compute(addon,result.model,desc,plan[name+'Examples'],undefined,opts,check,directScore,true,true,false,observe),
                                {native,registerSample,nativeKernelMs,...metric}=scored;
                            receipt[name]=metric;result.virtualTransitions+=scored.virtualTransitions;result.nativeKernelMs+=nativeKernelMs;
                            for(const key of ['mathHostCallbacks','packedWrites','packedReads','spanPasses','stageWeightHalfwordObservations',
                                'repeatedWeightObservationsAvoided','mathCalls','mathValues','scoreRows'])result.native[key]=(result.native[key]??0)+(native[key]??0);
                            for(const key of ['coordinateUsedPeakBytes','rowOperandsPeakBytes','stageWeightOperandBytes','batchOperandBytes','workers','marshalArrayBytes'])
                                result.native[key]=Math.max(result.native[key]??0,native[key]??0);
                            if(native.scoreWorkers!==undefined)result.native.scoreWorkers=Math.max(result.native.scoreWorkers??0,native.scoreWorkers);
                            result.native.qualificationScoreRows=(result.native.qualificationScoreRows??0)+scored.examples;
                            if(registerSample)result.registerSample=registerSample;
                        }catch(error){if(error?.message!=='GEOMETRIC_LANGUAGE_BUDGET')throw error;
                            receipt[name]={status:'BUDGET',loss:null,groups:null};break;}
                    }
                    receipt.stoppedAt=CausalPolicy.causalQualificationStage(plan,result,receipt);
                    if(plan.deferGuards&&receipt.stoppedAt==='ANCHOR')receipt.stoppedAt='DEFERRED';result.qualification=receipt;
                }
                result.cpuMs=performance.now()-began;
                // A finished TRAIN remains an attempted update when its later
                // guard exhausts the same deadline. It cannot qualify/save.
                if(result.qualification?.stoppedAt.endsWith('_BUDGET'))alive();else check();last=result;
                return structuredClone(result);
            }catch(error){releaseGrowthOwner();if(error?.message==='GEOMETRIC_LANGUAGE_BUDGET')return kind==='causal-score'
                ?{status:'BUDGET',loss:null,groups:null}:{status:'BUDGET',model:null,updates:0};throw error;}
            finally{busy=false;if(closed){source=null;description=null;last=null;}}
        },
        snapshot({candidate=false}={}){assertOpen();need(!busy&&typeof candidate==='boolean','NATIVE_CAUSAL_BUSY');need(!candidate||last,'NATIVE_CAUSAL_CANDIDATE_MISSING');return structuredClone(candidate?last.model:source);},
        discard(){assertOpen();need(!busy,'NATIVE_CAUSAL_BUSY');const had=!!last;last=null;return had;},
        settle(accept){assertOpen();need(!busy,'NATIVE_CAUSAL_BUSY');need(accept===false,'NATIVE_CAUSAL_ADOPTION_REQUIRES_RESEED');const had=!!last;last=null;return had;},
        stats(){const growthOwnerArrayBytes=growthOwner?C.ownedExecutionArrayBytes(growthOwner):0,
            retainedArrayBytes=(closed?0:arrayBytes({source,description,last}))+growthOwnerArrayBytes;return {closed,busy,sourceArrayBytes:closed?0:arrayBytes(source),candidateArrayBytes:last?arrayBytes(last):0,growthOwnerArrayBytes,retainedArrayBytes,residentArrayBytes:retainedArrayBytes,registerBytes:0,registerCacheBytes:0,sourceSteps:source?.language.steps??null,
            scope:'Explicit private Node session arrays only; native temporary capacities are returned with each completed job, not process RSS.'};},
        close(){if(closed)return false;closed=true;last=null;releaseGrowthOwner();if(!busy){source=null;description=null;}return true;}
    });
}

