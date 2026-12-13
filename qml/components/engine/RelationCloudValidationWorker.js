/* Dedicated score or candidate roles in the same worker module. The existing
 * core evaluates/trains owned coordinate snapshots. Only the main Workbench
 * can retain a candidate and write the canonical checkpoint.
 */
import {evaluateAsync,trainAsync,growCandidateAsync,createOwnedExecution,runOwnedExecutionAsync,snapshotOwnedExecution,
    settleOwnedExecution,releaseOwnedExecution,createOwnedScoreExecution,evaluateOwnedScoreAsync} from './RelationCloudGeometricComputer.js';
import {checkComputeRequest,checkComputeContinuation,checkCausalComputeRequest} from './RelationCloudValidationClient.js';
import * as CausalCore from './RelationCloudGeometricComputer.js';

const SCHEMA='gg.cloud-geometric.validation.v1';
const COMPUTE_SCHEMA='gg.cloud-geometric.compute.v1';
const COMPUTE_FLOW='gg.cloud-geometric.compute.credit.v1',MAX_IN_FLIGHT=4;
const RESIDENT_SCHEMA='gg.cloud-geometric.compute.resident.v1';
const computeMode=self.name==='gg-geometric-compute';
const causalMode=self.name==='gg-geometric-causal',CAUSAL_SCHEMA='gg.cloud-geometric.causal.compute.v1',
    CAUSAL_CAPABILITY='gg.cloud-geometric.causal.worker.v1',
    CAUSAL_RESOURCE_SCOPE='Owned request source and returned candidate typed-array buffers; latest published register pages/cache. Excludes in-flight core model/operand/scene clones, JS/runtime/GPU.';
const CAUSAL_RESIDENT_RESOURCE_SCOPE=CAUSAL_RESOURCE_SCOPE+' Resident source-owner buffers are reported separately.';
let active=false,delivery=null;
let owner=null,binding=null,sourceHeader=null,pendingCandidate=null;
let scoreOwner=null,scoreDelivery=null;
let causalChannel=null;
// Reuse the same opaque execution registry as the existing resident machine.
// The causal lane retains only its admitted source; every trial is exported
// independently and discarded here before Main makes its checkpoint decision.
let causalOwner=null,causalSource=null,causalBinding=null;
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).length===keys.length&&Object.keys(value).every(key=>keys.includes(key));
const validRef=ref=>exact(ref,['schema','generation','sourceId','revision'])&&ref.schema===RESIDENT_SCHEMA
    &&Number.isSafeInteger(ref.generation)&&ref.generation>0&&Number.isSafeInteger(ref.sourceId)&&ref.sourceId>0
    &&Number.isSafeInteger(ref.revision)&&ref.revision>=0;
const sameRef=(a,b)=>validRef(a)&&validRef(b)&&a.generation===b.generation&&a.sourceId===b.sourceId&&a.revision===b.revision;
const header=model=>({hidden:model.hidden,context:model.context,vocab:[...model.vocab]});
function releaseOwner(){if(owner)releaseOwnedExecution(owner);owner=null;binding=null;sourceHeader=null;pendingCandidate=null;}
function releaseCausalOwner(){if(causalOwner)releaseOwnedExecution(causalOwner);causalOwner=null;causalSource=null;causalBinding=null;}
const send=value=>self.postMessage({schema:SCHEMA,...value});
function computeDelivery(id,credited){
    let sequence=0,lastAck=0,done=false;
    const pending=[],inFlight=new Set();
    const post=value=>{const seq=++sequence;self.postMessage({schema:COMPUTE_SCHEMA,id,seq,...value});return seq;};
    function pump(){
        while(!done&&pending.length&&inFlight.size<MAX_IN_FLIGHT)inFlight.add(post(pending.shift()));
    }
    return {
        canPublishGeometry(){
            // A full credit window may retain one not-yet-sent scene. Do
            // not repeatedly verify/copy scenes merely to replace that one.
            return !done&&(!credited||inFlight.size<MAX_IN_FLIGHT||!pending.some(item=>item.kind==='geometry'));
        },
        event(value){
            if(done)return;if(!credited){post(value);return;}
            // These are absolute presentation counters and complete scene
            // snapshots. Replace only unsent previews, preserving capture
            // order between kinds. Numerical work never waits for a view.
            const previous=pending.findIndex(item=>item.kind===value.kind);
            if(previous!==-1)pending.splice(previous,1);
            pending.push(value);pump();
        },
        finish(value){
            // A reserved terminal slot cannot wait on display credit. Unsent
            // previews are disposable; this complete result is mandatory and
            // is independently admitted after all already-sent envelopes.
            done=true;pending.length=0;inFlight.clear();post(value);
        },
        ack(value){
            if(done||value.id!==id)return;
            // Stale, duplicate or invented acknowledgements release no credit.
            if(Object.keys(value).length!==4||value.schema!==COMPUTE_SCHEMA||value.kind!=='ack'
                ||!Number.isSafeInteger(value.seq)||value.seq!==lastAck+1||!inFlight.has(value.seq))return;
            lastAck=value.seq;inFlight.delete(value.seq);pump();
        },
    };
}
function scoringDelivery(id,count){
    let enabled=false,inFlight=null,sequence=0,done=false,examples=0;
    return {
        canPublishGeometry:()=>!done&&enabled&&inFlight===null,
        progress(event){examples=event.examples;send({kind:'progress',id,examples,totalExamples:count,transitions:examples*3});},
        geometry(event){
            if(done||!enabled||inFlight!==null)return;
            // A single disposable scene uses one credit; score phases never
            // wait for its observer or accumulate a queue of coordinate copies.
            inFlight=++sequence;
            send({kind:'progress',id,examples,totalExamples:count,transitions:examples*3,geometrySeq:inFlight,geometry:event});
        },
        observe(value){
            const ack=Object.hasOwn(value,'ack');
            if(done||value.id!==id||!exact(value,['schema','kind','id','enabled',...(ack?['ack']:[])])
                ||typeof value.enabled!=='boolean'
                ||ack&&(!Number.isSafeInteger(value.ack)||value.ack<1||value.ack!==inFlight))return;
            if(ack)inFlight=null;enabled=value.enabled;
        },
        close(){done=true;enabled=false;inFlight=null;},
    };
}
function causalArrayBytes(value){
    const seen=new Set(),buffers=new Set(),pending=[value];
    while(pending.length){const next=pending.pop();if(!next||typeof next!=='object'||seen.has(next))continue;seen.add(next);
        if(ArrayBuffer.isView(next))buffers.add(next.buffer);
        else for(const child of Object.values(next))pending.push(child);
    }
    return [...buffers].reduce((sum,buffer)=>sum+buffer.byteLength,0);
}
function causalDelivery(id,observe,sourceBytes,resident=null){
    let sequence=0,inFlight=null,pending=null,done=false,registerBytes=0,registerCacheBytes=0;
    const resources=candidate=>({sourceArrayBytes:sourceBytes,candidateArrayBytes:candidate?causalArrayBytes(candidate):0,
        registerBytes,registerCacheBytes,scope:resident?CAUSAL_RESIDENT_RESOURCE_SCOPE:CAUSAL_RESOURCE_SCOPE,
        ...(resident?{residentArrayBytes:causalOwner?CausalCore.ownedExecutionArrayBytes(causalOwner):0}:{})}),
        post=event=>{inFlight=++sequence;self.postMessage({schema:CAUSAL_SCHEMA,kind:'geometry',id,seq:inFlight,event,workerResources:resources(null)});};
    return {
        canPublishGeometry:()=>!done&&observe&&pending===null,
        event(event){if(done||!observe)return;registerBytes=event.registerBytes;registerCacheBytes=event.registerCacheBytes;
            if(inFlight===null)post(event);else pending=event;},
        ack(value){if(done||!exact(value,['schema','kind','id','seq'])||value.id!==id||value.seq!==inFlight)return;
            inFlight=null;if(pending){const event=pending;pending=null;post(event);}},
        finish(result){done=true;pending=null;inFlight=null;registerBytes=registerCacheBytes=0;
            self.postMessage({schema:CAUSAL_SCHEMA,kind:'result',id,...(resident?{resident}:{}),result:{...result,workerResources:{...resources(result.model),
                ...(Object.hasOwn(result,'gradients')?{gradientBytes:result.gradients?.byteLength??0}:{})}}});},
        fail(error){done=true;pending=null;inFlight=null;
            const text=typeof error?.message==='string'&&/^[A-Z][A-Z0-9_]{0,95}$/.test(error.message)?error.message:'GEOMETRIC_CAUSAL_WORKER_ERROR';
            self.postMessage({schema:CAUSAL_SCHEMA,kind:'error',id,error:text,name:['RangeError','TypeError'].includes(error?.name)?error.name:'Error'});},
    };
}
self.onmessage=async({data})=>{
    const id=data?.id;
    if(causalMode){
        if(data?.schema===CAUSAL_SCHEMA&&data.kind==='ack'){causalChannel?.ack(data);return;}
        const resident=Object.hasOwn(data??{},'resident'),keys=['schema','kind','id','model','data','options','observe',...(resident?['resident','residentSeed']:[])];
        if(active||!exact(data,keys)||data.schema!==CAUSAL_SCHEMA
            ||resident&&(!validRef(data.resident)||typeof data.residentSeed!=='boolean')
            ||!Number.isSafeInteger(id)||id<1||typeof data.observe!=='boolean'){
            self.postMessage({schema:CAUSAL_SCHEMA,kind:'error',id,error:'GEOMETRIC_CAUSAL_REQUEST_INVALID',name:'Error'});return;}
        let sourceModel=data.model;
        if(resident&&!data.residentSeed){
            if(data.model!==null||!causalOwner||!sameRef(data.resident,causalBinding)){
                self.postMessage({schema:CAUSAL_SCHEMA,kind:'error',id,error:'GEOMETRIC_COMPUTE_RESIDENT_STALE',name:'Error'});return;}
            sourceModel=causalSource;
        }else if(resident&&(data.resident.sourceId!==id||data.resident.revision!==0
            ||causalBinding&&data.resident.generation!==causalBinding.generation)){
            self.postMessage({schema:CAUSAL_SCHEMA,kind:'error',id,error:'GEOMETRIC_COMPUTE_RESIDENT_STALE',name:'Error'});return;
        }
        active=true;const channel=causalDelivery(id,data.observe,causalArrayBytes(sourceModel),resident?data.resident:null);causalChannel=channel;
        try{
            checkCausalComputeRequest(data.kind,sourceModel,data.data,data.options);
            if(resident&&data.residentSeed){releaseCausalOwner();causalOwner=CausalCore.createOwnedCausalExecution(sourceModel);
                causalSource=sourceModel;causalBinding={...data.resident};}
            if(!resident)releaseCausalOwner();
            const began=performance.now(),budget=data.options.budgetMs||15000,
                options={budgetMs:budget,geometryHz:data.options.geometryHz,learningRate:data.options.learningRate,
                    ...(data.options.gradientStrategy===undefined?{}:{gradientStrategy:data.options.gradientStrategy}),
                    ...(data.options.gradientMask===undefined?{}:{gradientMask:data.options.gradientMask}),
                    ...(Object.hasOwn(data.options,'trialSteps')?{trialSteps:data.options.trialSteps}:{}),
                    ...(data.observe?{shouldPublishGeometry:()=>channel.canPublishGeometry(),onGeometryPhase:event=>channel.event(event)}:{})};
            let result;
            if(resident){
                result=await CausalCore.runOwnedExecutionAsync(causalOwner,data.kind,data.data,{...options,
                    ...(data.kind==='causal-grow-train'?{growth:data.options.growth}:{}),
                    ...(data.kind==='causal-generate'?{maxTokens:data.options.maxTokens,temperature:data.options.temperature,seed:data.options.seed}:{})});
                if(result.status==='PASS'&&['causal-train','causal-grow-train','causal-apply'].includes(data.kind)){
                    const model=CausalCore.snapshotOwnedExecution(causalOwner,{candidate:true});
                    CausalCore.settleOwnedExecution(causalOwner,false);result={...result,model};
                }
            }else if(data.kind==='causal-generate')result=await CausalCore.generateCausalLanguageAsync(sourceModel,data.data.prompt,
                {...options,maxTokens:data.options.maxTokens,temperature:data.options.temperature,seed:data.options.seed});
            else if(data.kind==='causal-score')result=await CausalCore.scoreCausalKnowledgeAsync(sourceModel,data.data.examples,options);
            else if(data.kind==='causal-gradient')result=await CausalCore.gradientCausalKnowledgeAsync(sourceModel,data.data.example,options);
            else if(data.kind==='causal-apply')result=await CausalCore.applyCausalKnowledgeGradientsAsync(sourceModel,data.data.examples,data.data.shards,
                {...options,...(data.data.validationExamples?{validationExamples:data.data.validationExamples}:{})});
            else{
                let source=sourceModel,growth=null;
                if(data.kind==='causal-grow-train'){
                    const growthBase={ffn:source.language.ffn,layers:source.language.layers};
                    const grown=await CausalCore.growCausalLanguageAsync(source,data.options.growth,options);
                    if(grown.status!=='PASS'){channel.finish(grown);return;}
                    source=grown.model;growth={...data.options.growth,beforeParameters:grown.beforeParameters,afterParameters:grown.afterParameters};
                    const remaining=budget-(performance.now()-began);if(remaining<=0){channel.finish({status:'BUDGET',model:null,updates:0});return;}
                    options.budgetMs=remaining;
                    if(options.gradientMask==='norm-growth')options.growthBase=growthBase;
                }
                result=await CausalCore.trainCausalKnowledgeAsync(source,data.data.examples,{...options,
                    ...(data.data.validationExamples?{validationExamples:data.data.validationExamples}:{})});
                if(growth)result={...result,growth};
            }
            channel.finish({...result,cpuMs:performance.now()-began});
        }catch(error){if(resident)releaseCausalOwner();channel.fail(error);}finally{if(causalChannel===channel)causalChannel=null;active=false;}
        return;
    }
    if(computeMode){
        if(data?.schema===COMPUTE_SCHEMA&&data.kind==='ack'){delivery?.ack(data);return;}
        if(data?.schema===COMPUTE_SCHEMA&&data.kind==='decision'){
            let ok=!active&&exact(data,['schema','kind','id','accepted','resident'])&&typeof data.accepted==='boolean'
                &&pendingCandidate?.id===id&&sameRef(data.resident,binding);
            if(ok)try{
                settleOwnedExecution(owner,data.accepted);
                if(data.accepted){sourceHeader=pendingCandidate.header;binding={...binding,revision:binding.revision+1};}
                pendingCandidate=null;
            }catch{ok=false;releaseOwner();}
            self.postMessage({schema:COMPUTE_SCHEMA,kind:'decision',id,accepted:data.accepted,ok,resident:ok?binding:data.resident});return;
        }
        if(!data||data.schema!==COMPUTE_SCHEMA||!['train','grow'].includes(data.kind)
            ||!Number.isSafeInteger(id)||id<1||active
            ||data.flowControl!==undefined&&data.flowControl!==COMPUTE_FLOW){
            self.postMessage({schema:COMPUTE_SCHEMA,id,seq:1,kind:'error',error:'GEOMETRIC_COMPUTE_REQUEST_INVALID',name:'Error'});return;
        }
        active=true;const channel=computeDelivery(id,data.flowControl===COMPUTE_FLOW);delivery=channel;
        try{
            const resident=data.resident!==undefined;
            if(pendingCandidate)throw Error('GEOMETRIC_COMPUTE_RESIDENT_DECISION_REQUIRED');
            if(resident){
                if(!validRef(data.resident)||typeof data.residentSeed!=='boolean')throw Error('GEOMETRIC_COMPUTE_RESIDENT_STALE');
                if(data.residentSeed){
                    if(data.resident.sourceId!==id||data.resident.revision!==0)throw Error('GEOMETRIC_COMPUTE_RESIDENT_STALE');
                    if(binding&&data.resident.generation!==binding.generation)throw Error('GEOMETRIC_COMPUTE_RESIDENT_STALE');
                    checkComputeRequest(data.kind,data.model,data.dataset,data.options);releaseOwner();
                    owner=createOwnedExecution(data.model);binding={...data.resident};sourceHeader=header(data.model);
                }else{
                    if(!owner||!sameRef(data.resident,binding)||Object.hasOwn(data,'model'))throw Error('GEOMETRIC_COMPUTE_RESIDENT_STALE');
                    checkComputeContinuation(data.kind,sourceHeader,data.dataset,data.options);
                }
            }else{
                if(data.residentSeed!==undefined)throw Error('GEOMETRIC_COMPUTE_RESIDENT_STALE');
                checkComputeRequest(data.kind,data.model,data.dataset,data.options);releaseOwner();
            }
            const options={...data.options,budgetMs:data.options.budgetMs||15000,
                geometryHz:data.options.geometryHz,
                onProgress:event=>channel.event({kind:'progress',event}),
                onScoreProgress:event=>channel.event({kind:'score',event}),
                // Old senders keep their observation contract. A new caller
                // without an observer needs no full-scene preview or its Main
                // admission; numerical work and the final admission still run.
                ...(data.options.observeGeometry!==false?{
                    shouldPublishGeometry:()=>channel.canPublishGeometry(),
                    onGeometryPhase:event=>channel.event({kind:'geometry',event})}:{} )};
            const result=resident?{...await runOwnedExecutionAsync(owner,data.kind,data.dataset,options),model:snapshotOwnedExecution(owner,{candidate:true})}
                :await (data.kind==='train'?trainAsync:growCandidateAsync)(data.model,data.dataset,options);
            if(resident)pendingCandidate={id,header:header(result.model)};
            await channel.finish({kind:'result',result,...(resident?{resident:binding}:{})});
        }catch(error){
            releaseOwner();
            const text=typeof error?.message==='string'&&/^[A-Z][A-Z0-9_]{0,95}$/.test(error.message)?error.message:'GEOMETRIC_COMPUTE_WORKER_ERROR';
            await channel.finish({kind:'error',error:text,name:['RangeError','TypeError'].includes(error?.name)?error.name:'Error'});
        }finally{if(delivery===channel)delivery=null;active=false;}
        return;
    }
    if(data?.schema===SCHEMA&&data.kind==='observe'){scoreDelivery?.observe(data);return;}
    if(data?.schema===SCHEMA&&data.kind==='train-control'){
        if(active||!Number.isSafeInteger(id)||id<1){send({kind:'error',id,error:'GEOMETRIC_VALIDATION_REQUEST_INVALID',name:'Error'});return;}
        active=true;
        try{
            if(!['gg.cloud-geometric-computer.model.v2','gg.cloud-geometric-computer.model.v3'].includes(data.model?.schema)
                ||data.options?.validationExecution!=='sequential')throw Error('GEOMETRIC_VALIDATION_REQUEST_INVALID');
            checkComputeRequest('train',data.model,data.dataset,data.options);
            const result=await trainAsync(data.model,data.dataset,{...data.options,validationExecution:'sequential',
                onGeometryPhase:undefined,onScoreProgress:undefined,
                onProgress:event=>send({kind:'progress',id,event})});
            send({kind:'result',id,result});
        }catch(error){
            const message=typeof error?.message==='string'&&/^[A-Z][A-Z0-9_]{0,95}$/.test(error.message)?error.message:'GEOMETRIC_VALIDATION_WORKER_ERROR';
            send({kind:'error',id,error:message,name:['RangeError','TypeError'].includes(error?.name)?error.name:'Error'});
        }finally{active=false;}
        return;
    }
    if(!data||data.schema!==SCHEMA||data.kind!=='evaluate'||!Number.isSafeInteger(id)||id<1
        ||active||!data.options||typeof data.options!=='object'){
        send({kind:'error',id,error:'GEOMETRIC_VALIDATION_REQUEST_INVALID',name:'Error'});return;
    }
    active=true;const channel=scoringDelivery(id,data.split?.count);scoreDelivery=channel;
    try{
        const ownedRole=self.name==='gg-geometric-score'&&typeof globalThis.DedicatedWorkerGlobalScope==='function'
            &&globalThis instanceof globalThis.DedicatedWorkerGlobalScope&&typeof globalThis.document==='undefined';
        if(ownedRole&&!scoreOwner)scoreOwner=createOwnedScoreExecution();
        const options={...data.options,validationExecution:'sequential',onScoreProgress:event=>channel.progress(event),
            ...(Object.hasOwn(data.options,'geometryHz')?{
                shouldPublishGeometry:()=>channel.canPublishGeometry(),onGeometryPhase:event=>channel.geometry(event),
            }:{})};
        const result=scoreOwner?await evaluateOwnedScoreAsync(scoreOwner,data.model,data.split,options):await evaluateAsync(data.model,data.split,options);
        send({kind:'result',id,result});
    }catch(error){
        if(scoreOwner){releaseOwnedExecution(scoreOwner);scoreOwner=null;}
        const message=typeof error?.message==='string'&&/^[A-Z][A-Z0-9_]{0,95}$/.test(error.message)?error.message:'GEOMETRIC_VALIDATION_WORKER_ERROR';
        send({kind:'error',id,error:message,name:['RangeError','TypeError'].includes(error?.name)?error.name:'Error'});
    }finally{channel.close();if(scoreDelivery===channel)scoreDelivery=null;active=false;}
};
self.postMessage(causalMode?{schema:CAUSAL_SCHEMA,kind:'ready',capability:CAUSAL_CAPABILITY}:
    {schema:computeMode?COMPUTE_SCHEMA:SCHEMA,kind:'ready',...(computeMode?{flowControl:COMPUTE_FLOW,resident:RESIDENT_SCHEMA}:{})});
