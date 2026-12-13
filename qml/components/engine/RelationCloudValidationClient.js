/* Bounded score and candidate transports for the existing coordinate machine.
 * Snapshots are synchronously cloned before training can change its working
 * geometry. Score workers return metrics; separate compute workers return
 * transient candidates that the main Workbench must validate and retain.
 */
import * as C from './RelationCloudGeometricComputer.js';
import {createCooperativeTask,PAGE_BYTES} from './RelationCloudPagedGeometry.js';
import {decode as decodeCausalTokens,layout as causalLayout,isFactorMask} from './RelationCloudCausalLanguage.js';
import {createNativeCausalWorker,supportsNativeCausalRequest} from './RelationCloudNativeClient.js';
import * as CausalPolicy from './RelationCloudTrainingPolicy.js';
const SCHEMA='gg.cloud-geometric.validation.v1';
const BOOT_MS=4000,MAX_JOB_MS=15000,IDLE_MS=15000;
const clock=()=>globalThis.performance?.now?.()??Date.now();
const integer=(n,a,b)=>Number.isInteger(n)&&n>=a&&n<=b;
function failure(code){const error=new Error(code);error.code=code;error.validationTransport=true;return error;}
function coreFailure(message,name){
    const text=typeof message==='string'&&/^[A-Z][A-Z0-9_]{0,95}$/.test(message)?message:'GEOMETRIC_VALIDATION_WORKER_ERROR';
    const error=name==='RangeError'?new RangeError(text):name==='TypeError'?new TypeError(text):new Error(text);
    error.code=text;return error;
}
function checkedResult(result,count,terms){
    if(!result||typeof result!=='object'||!['PASS','BUDGET'].includes(result.status)
        ||!integer(result.examples,0,count)||result.totalExamples!==count
        ||!integer(result.transitions,3*result.examples,3*count)||!Number.isFinite(result.cpuMs)||result.cpuMs<0)
        throw failure('GEOMETRIC_VALIDATION_RESULT_INVALID');
    if(result.status==='PASS'){
        if(result.metricsComplete!==true||result.examples!==count||result.transitions!==3*count
            ||!Number.isFinite(result.loss)||result.loss<0||!Number.isFinite(result.accuracy)||result.accuracy<0||result.accuracy>1)
            throw failure('GEOMETRIC_VALIDATION_RESULT_INVALID');
    }else if(result.metricsComplete!==false||result.loss!==null||result.accuracy!==null)
        throw failure('GEOMETRIC_VALIDATION_RESULT_INVALID');
    if(terms&&result.status==='PASS'){
        if(!(result.lossTerms instanceof Float64Array)||result.lossTerms.length!==count
            ||!(result.correctTerms instanceof Uint8Array)||result.correctTerms.length!==count)
            throw failure('GEOMETRIC_VALIDATION_TERMS_INVALID');
        let loss=0,correct=0;
        for(let i=0;i<count;i++){
            if(!Number.isFinite(result.lossTerms[i])||result.lossTerms[i]<0||result.correctTerms[i]>1)
                throw failure('GEOMETRIC_VALIDATION_TERMS_INVALID');
            loss+=result.lossTerms[i];correct+=result.correctTerms[i];
        }
        if(loss/count!==result.loss||correct/count!==result.accuracy)
            throw failure('GEOMETRIC_VALIDATION_TERMS_INVALID');
    }
    return result;
}
const CONTROL_TIMINGS=['coordinateReadMs','coordinateWriteVerifyMs','neuralMs','unclassifiedMs','phaseMs','validationMs'],
    MAX_CONTROL_MS=16000,MAX_CONTROL_WORKING_BYTES=128*1024*1024;
function checkedControlResources(result,current){
    const code='GEOMETRIC_VALIDATION_CONTROL_METADATA_INVALID',
        early=result.status==='BUDGET'&&result.updates===0&&result.transitions===0&&result.executedTransitions===0
            &&result.evaluationTransitions===0&&result.before===null&&result.after===null;
    // A deadline may expire before trainOperation owns any phase. No phase
    // measurements then exist: explicit zeros mean unmeasured, and the false
    // completeness flag prevents a joined result claiming complete accounting.
    if(early&&result.timings===undefined)result.timings={...Object.fromEntries(CONTROL_TIMINGS.map(key=>[key,0])),
        scope:'Unmeasured pre-phase budget interruption; no phase timing reported.'};
    if(early&&result.workingBytes===undefined){result.workingBytes=0;result.workingBytesScope='Unknown after pre-phase budget interruption.';}
    if(early&&result.workCountersComplete===undefined)result.workCountersComplete=false;
    if(early&&result.windowRestored===undefined)result.windowRestored=false;
    const sampling=current.sampleRound?1:0,restore=current.preserveWindow?1:0;
    if(!Number.isFinite(result.cpuMs)||result.cpuMs<0||result.cpuMs>MAX_CONTROL_MS
        ||!Number.isSafeInteger(result.workingBytes)||result.workingBytes<0||result.workingBytes>MAX_CONTROL_WORKING_BYTES
        ||typeof result.workCountersComplete!=='boolean'||result.status==='PASS'&&!result.workCountersComplete
        ||result.sampleRound!==current.sampleRound||typeof result.windowRestored!=='boolean'
        ||!integer(result.samplingTransitions,0,sampling)||!integer(result.executedSamplingTransitions,result.samplingTransitions,sampling)
        ||result.status==='PASS'&&(result.samplingTransitions!==sampling||result.executedSamplingTransitions!==sampling)
        ||result.status==='BUDGET'&&result.samplingTransitions!==(result.updates?sampling:0)
        ||!integer(result.evaluationTransitions,0,6*current.validationCount)
        ||!integer(result.executedTransitions,result.evaluationTransitions+result.transitions,4*current.steps+6*current.validationCount+sampling+restore)
        ||!exact(result.timings,[...CONTROL_TIMINGS,'scope'])||typeof result.timings.scope!=='string'
        ||result.timings.scope.length<1||result.timings.scope.length>512
        ||CONTROL_TIMINGS.some(key=>!Number.isFinite(result.timings[key])||result.timings[key]<0||result.timings[key]>MAX_CONTROL_MS))
        throw failure(code);
    return result;
}

export function createValidationLane({workerFactory,now=clock,setTimer=(fn,ms)=>setTimeout(fn,ms),clearTimer=id=>clearTimeout(id)}={}){
    let worker=null,ready=false,epoch=0,sequence=0,job=null,bootTimer=null,idleTimer=null;
    const available=()=>typeof workerFactory==='function'||typeof globalThis.Worker==='function';
    function clearBoot(){if(bootTimer!==null){clearTimer(bootTimer);bootTimer=null;}}
    function clearIdle(){if(idleTimer!==null){clearTimer(idleTimer);idleTimer=null;}}
    function stopWorker(){
        ++epoch;clearBoot();clearIdle();ready=false;
        const previous=worker;worker=null;
        if(previous){previous.onmessage=previous.onerror=previous.onmessageerror=null;try{previous.terminate();}catch{}}
    }
    function settle(current,error,result){
        if(job!==current||current.done)return;
        job=null;current.done=true;current.packet=null;
        current.geometrySource=current.geometrySplit=current.shouldPublishGeometry=null;
        current.source=null;
        if(current.timer!==null)clearTimer(current.timer);
        current.timer=null;
        if(error){current.error=error;stopWorker();current.reject(error);}
        else{
            current.result=result;if(current.workType!=='control')current.progress.examples=result.examples;
            current.progress.transitions=result.transitions;
            current.resolve(result);clearIdle();
            idleTimer=setTimer(()=>{idleTimer=null;if(!job)stopWorker();},IDLE_MS);
        }
    }
    function post(current){
        if(job!==current||!ready||!worker||current.posted)return;
        try{worker.postMessage(current.packet);current.packet=null;current.posted=true;
            if(current.geometryRequested&&current.geometryEnabled)worker.postMessage({schema:SCHEMA,kind:'observe',id:current.id,enabled:true});}
        catch{settle(current,failure('GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE'));}
    }
    function boot(){
        if(worker)return true;
        const generation=++epoch;
        try{
            worker=workerFactory?workerFactory():new Worker(new URL('./RelationCloudValidationWorker.js',import.meta.url),{type:'module',name:'gg-geometric-score'});
            if(!worker||typeof worker.postMessage!=='function'||typeof worker.terminate!=='function')throw Error('WORKER_INVALID');
        }catch{
            worker=null;return false;
        }
        ready=false;
        worker.onmessage=({data})=>{
            if(generation!==epoch||!worker)return;
            if(!data||data.schema!==SCHEMA||typeof data.kind!=='string'){
                if(job)settle(job,failure('GEOMETRIC_VALIDATION_PROTOCOL_INVALID'));else stopWorker();return;
            }
            if(data.kind==='ready'){
                if(ready){if(job)settle(job,failure('GEOMETRIC_VALIDATION_PROTOCOL_INVALID'));return;}
                ready=true;clearBoot();if(job)post(job);return;
            }
            const current=job;
            if(!current||data.id!==current.id)return;
            if(current.workType==='control'){
                try{
                    if(data.kind==='progress'){
                        const event=data.event;
                        needCompute(exact(event,['updates','steps','transitions'])&&integer(event.updates,current.progress.updates,current.steps)
                            &&event.steps===current.initial.steps+event.updates
                            &&event.transitions===event.updates*4+(current.sampleRound?1:0),'GEOMETRIC_COMPUTE_PROGRESS_INVALID');
                        current.progress={...event};
                    }else if(data.kind==='result'){
                        packetBytes(data.result);const result=checkedControlResources(structuredClone(data.result),current),description=C.describe(result.model);
                        checkedCandidate(result,current,{description});
                        const rng=(current.initial.rng+(current.sampleRound&&result.updates?Math.imul(current.sampleRound,0x9e3779b1):0)
                            +Math.imul(result.updates,0x6d2b79f5))>>>0;
                        needCompute(description.rng===rng,'GEOMETRIC_COMPUTE_MODEL_COUNTERS_INVALID');
                        settle(current,null,result);
                    }else if(data.kind==='error')settle(current,coreFailure(data.error,data.name));
                    else throw failure('GEOMETRIC_VALIDATION_PROTOCOL_INVALID');
                }catch(error){settle(current,error);}
                return;
            }
            if(data.kind==='progress'){
                if(!integer(data.examples,current.progress.examples,current.count)||data.totalExamples!==current.count
                    ||data.transitions!==3*data.examples){settle(current,failure('GEOMETRIC_VALIDATION_PROGRESS_INVALID'));return;}
                const hasGeometry=Object.hasOwn(data,'geometry')||Object.hasOwn(data,'geometrySeq');let admitted,handled=false;
                try{
                    if(hasGeometry){
                        if(!current.geometryRequested||!Object.hasOwn(data,'geometry')||!Object.hasOwn(data,'geometrySeq')
                            ||!integer(data.geometrySeq,1,100000)||data.geometrySeq!==current.geometrySequence+1)
                            throw failure('GEOMETRIC_VALIDATION_GEOMETRY_SEQUENCE_INVALID');
                        current.geometrySequence=data.geometrySeq;
                        const event=data.geometry;
                        if(!exact(event,['phase','hidden','scoring','scoringLabel','updates','transitions','time','scene','verified'])
                            ||!['INPUT','HIDDEN','OUTPUT'].includes(event.phase)||event.scoring!==true||event.scoringLabel!=='evaluation'
                            ||event.updates!==0||event.verified!==true||event.time!==event.scene?.time
                            ||!integer(event.hidden,4,C.MAX_HIDDEN)||!integer(event.transitions,0,2**48-1)
                            ||event.transitions<=current.geometryTransitions)
                            throw failure('GEOMETRIC_VALIDATION_GEOMETRY_INVALID');
                        current.geometryTransitions=event.transitions;
                        boundedScene(event.scene);
                        const wanted=current.geometryEnabled&&current.shouldPublishGeometry();
                        if(typeof wanted!=='boolean')throw failure('GEOMETRIC_VALIDATION_GEOMETRY_GATE_INVALID');
                        if(job!==current||current.done||generation!==epoch)return;
                        if(wanted&&current.geometryEnabled)admitted=C.admitScoreGeometry(current.geometrySource,current.geometrySplit,event,data.examples);
                    }
                    current.progress.examples=data.examples;current.progress.transitions=data.transitions;
                    current.onProgress?.({examples:data.examples,totalExamples:current.count,transitions:data.transitions,...(admitted?{geometry:admitted}:{})});
                    handled=true;
                }catch(error){settle(current,error);}
                finally{
                    // This credit belongs only to the same live score job.
                    // Unwanted snapshots are released too, after their scalar
                    // callback; cancellation/throw may never ACK a new owner.
                    if(hasGeometry&&handled&&job===current&&!current.done&&generation===epoch&&worker){
                        try{worker.postMessage({schema:SCHEMA,kind:'observe',id:current.id,enabled:current.geometryEnabled,ack:data.geometrySeq});}
                        catch{settle(current,failure('GEOMETRIC_VALIDATION_WORKER_FAILED'));}
                    }
                }
            }else if(data.kind==='result'){
                try{
                    if(data.result?.examples<current.progress.examples)throw failure('GEOMETRIC_VALIDATION_RESULT_INVALID');
                    settle(current,null,checkedResult(data.result,current.count,current.terms));
                }
                catch(error){settle(current,error);}
            }else if(data.kind==='error')settle(current,coreFailure(data.error,data.name));
            else settle(current,failure('GEOMETRIC_VALIDATION_PROTOCOL_INVALID'));
        };
        worker.onerror=event=>{
            if(generation!==epoch)return;
            event?.preventDefault?.();
            if(job)settle(job,failure(ready?'GEOMETRIC_VALIDATION_WORKER_FAILED':'GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE'));
            else stopWorker();
        };
        worker.onmessageerror=()=>{if(generation===epoch){if(job)settle(job,failure('GEOMETRIC_VALIDATION_PROTOCOL_INVALID'));else stopWorker();}};
        if(!ready)bootTimer=setTimer(()=>{
            bootTimer=null;if(generation!==epoch||ready)return;
            if(job)settle(job,failure('GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE'));else stopWorker();
        },BOOT_MS);
        return true;
    }
    function start(model,split,{budgetMs=0,yieldEvery=4,execution='prepared',scoreTerms=false,geometryHz=60,shouldPublishGeometry,onProgress}={}){
        if(job||!available())return null;
        if(!integer(split?.count,1,8192)||!Number.isFinite(budgetMs)||budgetMs<0||budgetMs>3600000
            ||!integer(yieldEvery,1,1024)||!['prepared','reference'].includes(execution)||typeof scoreTerms!=='boolean'
            ||!integer(geometryHz,1,120)||shouldPublishGeometry!==undefined&&typeof shouldPublishGeometry!=='function'
            ||onProgress!==undefined&&typeof onProgress!=='function')throw failure('GEOMETRIC_VALIDATION_OPTIONS_INVALID');
        if(sequence>=Number.MAX_SAFE_INTEGER)throw failure('GEOMETRIC_VALIDATION_SEQUENCE_EXHAUSTED');
        const began=now(),id=++sequence;
        let payload;
        // This happens before start() returns, including during cold startup.
        // No transfer list detaches any of the authoritative caller buffers.
        try{payload=structuredClone({model,split});}
        catch{throw failure('GEOMETRIC_VALIDATION_SNAPSHOT_INVALID');}
        // A rejected snapshot must leave an existing idle worker's release
        // timer intact. Only an admitted job takes ownership of that lease.
        clearIdle();
        let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});
        // Termination may occur before the core reaches its join barrier.
        // Marking the rejection handled here prevents an unhandled rejection;
        // awaiting the original promise still observes the exact same error.
        promise.catch(()=>{});
        const current={id,count:split.count,terms:scoreTerms,began,done:false,posted:false,resolve,reject,promise,
            result:null,error:null,progress:{examples:0,transitions:0},onProgress,timer:null,
            geometryRequested:shouldPublishGeometry!==undefined,geometryEnabled:false,geometrySequence:0,geometryTransitions:-1,shouldPublishGeometry,
            geometrySource:shouldPublishGeometry?payload.model:null,geometrySplit:shouldPublishGeometry?payload.split:null,
            packet:{schema:SCHEMA,kind:'evaluate',id,...payload,options:{budgetMs,yieldEvery,execution,scoreTerms,...(shouldPublishGeometry?{geometryHz}:{})}}};
        job=current;
        const handle={promise,progress:current.progress,
            get settled(){return current.done;},get result(){return current.result;},get error(){return current.error;},
            setGeometryActive(enabled){
                if(typeof enabled!=='boolean')throw failure('GEOMETRIC_VALIDATION_OPTIONS_INVALID');
                if(!current.geometryRequested||job!==current||current.done)return false;
                if(current.geometryEnabled===enabled)return true;current.geometryEnabled=enabled;
                if(current.posted)try{worker.postMessage({schema:SCHEMA,kind:'observe',id:current.id,enabled});}
                catch{settle(current,failure('GEOMETRIC_VALIDATION_WORKER_FAILED'));return false;}
                return true;
            },
            cancel(reason='GEOMETRIC_CANCELLED'){
                const code=typeof reason==='string'&&/^[A-Z][A-Z0-9_]{0,95}$/.test(reason)?reason:'GEOMETRIC_CANCELLED';
                settle(current,coreFailure(code,'Error'));
            }};
        if(!boot()){settle(current,failure('GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE'));return handle;}
        if(current.done)return handle;
        const remaining=Math.max(0,(budgetMs>0?Math.min(MAX_JOB_MS,budgetMs):MAX_JOB_MS)-(now()-began));
        current.timer=setTimer(()=>settle(current,failure('GEOMETRIC_VALIDATION_WORKER_TIMEOUT')),remaining);
        post(current);return handle;
    }
    function startControl(model,dataset,opts={}){
        if(job||!available())return null;
        const options={steps:32,learningRate:.1,sampleRound:0,preserveWindow:false,yieldEvery:4,geometryHz:60,budgetMs:15000,
            execution:'prepared',...opts,validationExecution:'sequential'};
        needCompute([C.MODEL_SCHEMA,C.MACHINE_MODEL_SCHEMA].includes(model?.schema),'GEOMETRIC_COMPUTE_REQUEST_INVALID');
        checkComputeRequest('train',model,dataset,options);
        if(sequence>=Number.MAX_SAFE_INTEGER)throw failure('GEOMETRIC_VALIDATION_SEQUENCE_EXHAUSTED');
        const began=now(),id=++sequence;let payload;
        try{payload=structuredClone({model,dataset});}catch{throw failure('GEOMETRIC_VALIDATION_SNAPSHOT_INVALID');}
        // The same exclusive score-worker lease may execute the independent
        // matched control. It owns this entry snapshot before either branch
        // yields, and never forwards another branch's progress or geometry.
        const initial=C.describe(payload.model);clearIdle();
        let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});promise.catch(()=>{});
        const current={workType:'control',kind:'train',id,source:payload.model,initial,steps:options.steps,sampleRound:options.sampleRound,
            preserveWindow:options.preserveWindow,execution:options.execution,validationExecution:'sequential',vocab:payload.model.vocab.join('\0'),
            validationCount:payload.dataset.validation.count,validationGroups:payload.dataset.validation.groups,trainingGroups:payload.dataset.train.groups,
            began,done:false,posted:false,resolve,reject,promise,result:null,error:null,timer:null,
            progress:{updates:0,steps:initial.steps,transitions:0},
            packet:{schema:SCHEMA,kind:'train-control',id,...payload,options:{steps:options.steps,learningRate:options.learningRate,
                sampleRound:options.sampleRound,preserveWindow:options.preserveWindow,yieldEvery:options.yieldEvery,
                geometryHz:options.geometryHz,budgetMs:options.budgetMs,execution:options.execution,validationExecution:'sequential'}}};
        job=current;
        const handle={promise,get settled(){return current.done;},get started(){return current.posted;},get result(){return current.result;},
            get error(){return current.error;},get progress(){return current.progress;},
            cancel(reason='GEOMETRIC_CANCELLED'){
                const code=typeof reason==='string'&&/^[A-Z][A-Z0-9_]{0,95}$/.test(reason)?reason:'GEOMETRIC_CANCELLED';
                settle(current,coreFailure(code,'Error'));
            }};
        if(!boot()){settle(current,failure('GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE'));return handle;}
        if(current.done)return handle;
        const remaining=Math.max(0,Math.min(MAX_JOB_MS,options.budgetMs||MAX_JOB_MS)-(now()-began));
        current.timer=setTimer(()=>settle(current,failure('GEOMETRIC_VALIDATION_WORKER_TIMEOUT')),remaining);post(current);return handle;
    }
    return Object.freeze({start,startControl,
        dispose(reason='GEOMETRIC_CANCELLED'){
            if(job){const current=job;settle(current,coreFailure(reason,'Error'));}else stopWorker();
        },
        get available(){return available();},get busy(){return !!job;},get ready(){return ready;}});
}


// Numerical candidate jobs use a separate owned instance of the same worker
// module. This lane never adopts a candidate or writes a checkpoint.
const COMPUTE_SCHEMA='gg.cloud-geometric.compute.v1',COMPUTE_NAME='gg-geometric-compute',COMPUTE_FLOW='gg.cloud-geometric.compute.credit.v1';
const COMPUTE_DELIVERY_MS=1000;
// A two MiB guest file region occupies six MiB of coordinate pages. A
// growth result can contain two independently owned archive snapshots.
const MAX_QUEUED_BYTES=16*1024*1024,MAX_QUEUED_PACKETS=2048;
const ARRAYS=['localPositions','pointSpin','centers','frames','orientations','cloudSpin','cloudOrbit'];
const MODEL_KEYS=['schema','vocab','context','hidden','bits','scale','scene','axisBits','machine','files','tensor','tensorBinding','language','sharedFeatures'];
const LANGUAGE_KEYS=['schema','width','layers','heads','ffn','context','offset','seed','steps'];
const LANGUAGE_DOMAINS=['language','arithmetic','logic','geometry','science','state'];
const causalLanguageConfig=language=>Object.fromEntries(
    ['width','layers','heads','ffn','context',...(Object.hasOwn(language,'factorRank')?['factorRank']:[])]
        .map(key=>[key,language[key]]));
const GEOMETRY_KEYS=['schema','count','clouds','pointsPerCloud','phaseBits','centerCloud','epoch','normalizationScale',...ARRAYS];
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).length===keys.length&&Object.keys(value).every(key=>keys.includes(key));
function computeFailure(code,beforeWork=false){const error=new Error(code);error.code=code;error.computeTransport=true;error.computeBeforeWork=beforeWork;return error;}
function needCompute(ok,code='GEOMETRIC_COMPUTE_REQUEST_INVALID'){if(!ok)throw computeFailure(code);}
function packetBytes(packet){
    // Conservative retained-size estimate. No packet buffers are cloned here:
    // Worker MessageEvents already own structured-cloned parent-side values.
    const seen=new Set(),buffers=new Set(),stack=[packet];let bytes=0,nodes=0;
    while(stack.length){
        const value=stack.pop();needCompute(++nodes<=20000,'GEOMETRIC_COMPUTE_PACKET_INVALID');
        if(value===null||value===undefined){bytes+=16;}
        else if(typeof value==='string')bytes+=32+value.length*2;
        else if(typeof value==='number'||typeof value==='boolean')bytes+=16;
        else if(typeof value==='object'){
            if(seen.has(value))continue;seen.add(value);bytes+=96;
            if(ArrayBuffer.isView(value)){
                needCompute(value.buffer instanceof ArrayBuffer,'GEOMETRIC_COMPUTE_PACKET_INVALID');
                if(!buffers.has(value.buffer)){buffers.add(value.buffer);bytes+=value.buffer.byteLength;}
            }else if(value instanceof ArrayBuffer){if(!buffers.has(value)){buffers.add(value);bytes+=value.byteLength;}}
            else{
                needCompute(Array.isArray(value)||Object.getPrototypeOf(value)===Object.prototype||Object.getPrototypeOf(value)===null,
                    'GEOMETRIC_COMPUTE_PACKET_INVALID');
                for(const key of Object.keys(value)){bytes+=32+key.length*2;stack.push(value[key]);}
            }
        }else throw computeFailure('GEOMETRIC_COMPUTE_PACKET_INVALID');
        needCompute(bytes<=MAX_QUEUED_BYTES,'GEOMETRIC_COMPUTE_QUEUE_OVERFLOW');
    }
    return bytes;
}
function boundedScene(scene){
    needCompute(exact(scene,['schema','time','geometry'])&&typeof scene.schema==='string'&&scene.schema.length<=96
        &&Number.isFinite(scene.time)&&scene.time>=0);
    const g=scene.geometry;needCompute(exact(g,GEOMETRY_KEYS)&&typeof g.schema==='string'&&g.schema.length<=96
        &&integer(g.count,1,8192)&&integer(g.clouds,1,64)&&integer(g.pointsPerCloud,1,2048)&&g.count===g.clouds*g.pointsPerCloud
        &&integer(g.phaseBits,2,12)&&integer(g.centerCloud,-1,g.clouds-1)&&g.epoch===0
        &&Number.isFinite(g.normalizationScale)&&g.normalizationScale>0&&g.normalizationScale<=1);
    const lengths={localPositions:g.count*3,pointSpin:g.count*3,centers:g.clouds*3,frames:g.clouds*9,
        orientations:g.clouds*3,cloudSpin:g.clouds*3,cloudOrbit:g.clouds*3};
    for(const field of ARRAYS)needCompute(g[field] instanceof Float32Array&&g[field].buffer instanceof ArrayBuffer
        &&g[field].length===lengths[field]&&g[field].buffer.byteLength<=8192*3*4);
    return scene;
}
function boundedModel(model){
    needCompute(model&&typeof model==='object'&&Object.keys(model).every(key=>MODEL_KEYS.includes(key))
        &&['gg.cloud-geometric-computer.model.v1','gg.cloud-geometric-computer.model.v2','gg.cloud-geometric-computer.model.v3'].includes(model.schema)
        &&integer(model.hidden,4,model.schema==='gg.cloud-geometric-computer.model.v1'?64:128)
        &&integer(model.context,4,model.schema==='gg.cloud-geometric-computer.model.v1'?4:16)&&model.bits===16&&model.scale===1024
        &&(model.schema==='gg.cloud-geometric-computer.model.v1'?model.axisBits===undefined:model.axisBits===12)
        &&Array.isArray(model.vocab)&&integer(model.vocab.length,2,64)&&model.vocab.every(value=>typeof value==='string'&&value.length<=2));
    if(model.machine)needCompute(exact(model.machine,['schema','ramBytes'])&&typeof model.machine.schema==='string'
        &&model.machine.schema.length<=96&&integer(model.machine.ramBytes,256,8192));
    boundedScene(model.scene);
    if(Object.hasOwn(model,'files')){
        needCompute(model.schema!=='gg.cloud-geometric-computer.model.v1'&&model.scene.geometry.clouds===9);
        try{C.validateFiles(model.files,{full:false});}catch{throw computeFailure('GEOMETRIC_COMPUTE_FILES_INVALID');}
    }
    if(Object.hasOwn(model,'tensor')){
        needCompute(model.schema!=='gg.cloud-geometric-computer.model.v1'&&model.scene.geometry.clouds===9);
        try{C.validateTensorMatrix(model.tensor,{full:false});}catch{throw computeFailure('GEOMETRIC_COMPUTE_TENSOR_INVALID');}
    }
    if(Object.hasOwn(model,'tensorBinding'))needCompute(model.tensorBinding==='gg.cloud-geometric-tensor.mlp-binding.v1'
        &&model.tensor?.schema==='gg.cloud-geometric-tensor.factorized.v1'&&model.tensor.rank>=128
        &&model.tensor.rows>=64&&model.tensor.columns>=34,'GEOMETRIC_COMPUTE_TENSOR_BINDING_INVALID');
    // The byte decoder shares this model's tensor. Old MLP jobs transport its
    // descriptor as immutable data; full shape, address-range and geometric
    // admission remain in the core before execution/publication.
    if(Object.hasOwn(model,'language')){
        const language=model.language,anchored=language&&Object.hasOwn(language,'knowledgeAnchors'),
            factorized=language&&Object.hasOwn(language,'factorRank');
        needCompute(exact(language,[...LANGUAGE_KEYS,...(anchored?['knowledgeAnchors']:[]),...(factorized?['factorRank']:[])])&&language.schema==='gg.cloud-geometric-language.decoder.v1'
            &&model.schema!=='gg.cloud-geometric-computer.model.v1'&&!!model.tensor
            &&['width','layers','heads','ffn','context'].every(key=>integer(language[key],1,Number.MAX_SAFE_INTEGER))
            &&(!factorized||integer(language.factorRank,1,language.width))
            &&integer(language.offset,0,Number.MAX_SAFE_INTEGER)&&integer(language.seed,0,0xffffffff)
            &&integer(language.steps,0,2**48-1),'GEOMETRIC_COMPUTE_LANGUAGE_INVALID');
        if(anchored)needCompute(exact(language.knowledgeAnchors,LANGUAGE_DOMAINS)
            &&LANGUAGE_DOMAINS.every(key=>Number.isFinite(language.knowledgeAnchors[key])
                &&language.knowledgeAnchors[key]>=0&&language.knowledgeAnchors[key]<=1e9),'GEOMETRIC_COMPUTE_LANGUAGE_ANCHORS_INVALID');
    }
    if(Object.hasOwn(model,'sharedFeatures')){
        const shared=model.sharedFeatures,tensor=model.tensor,width=model.language?.width;
        needCompute(exact(shared,['schema','offset','width'])&&shared.schema==='gg.cloud-geometric.shared-byte-features.v1'
            &&tensor?.schema==='gg.cloud-geometric-tensor.factorized.v1'&&shared.width===width
            &&integer(width,8,1024)&&Number.isSafeInteger(shared.offset)&&shared.offset===(tensor.rows+32)*tensor.rank
            &&32+Math.ceil(2*width/tensor.rank)<=tensor.columns-2
            &&2*(shared.offset+2*width)<=tensor.memory.byteLength,'GEOMETRIC_SHARED_FEATURES_INVALID');
    }
    return model;
}
function boundedSplit(split){
    needCompute(split&&integer(split.count,1,64)&&integer(split.context,4,16)
        &&split.contexts instanceof Uint16Array&&split.contexts.buffer instanceof ArrayBuffer&&split.contexts.length===split.count*split.context
        &&split.targets instanceof Uint16Array&&split.targets.buffer instanceof ArrayBuffer&&split.targets.length===split.count
        &&split.contexts.buffer.byteLength<=65536&&split.targets.buffer.byteLength<=65536);
    if(split.groups!==undefined)needCompute(Array.isArray(split.groups)&&split.groups.length===split.count
        &&split.groups.every(name=>typeof name==='string'&&/^[a-z][a-z0-9_]{0,31}$/.test(name)));
    return {count:split.count,context:split.context,contexts:split.contexts,targets:split.targets,...(split.groups?{groups:split.groups}:{})};
}
// Also used at the worker boundary. Full coordinate/numerical admission stays
// in the existing core; these checks bound transport allocation and work.
export function checkComputeRequest(kind,model,data,opts){
    needCompute(kind==='train'||kind==='grow');boundedModel(model);
    return checkComputeInputs(kind,model,data,opts);
}
// Only the worker's opaque, already admitted owner supplies this small header.
// No continuation message may replace it or inject coordinates through it.
export function checkComputeContinuation(kind,header,data,opts){
    needCompute((kind==='train'||kind==='grow')&&exact(header,['hidden','context','vocab'])
        &&integer(header.hidden,4,128)&&integer(header.context,4,16)&&Array.isArray(header.vocab)
        &&integer(header.vocab.length,2,64)&&header.vocab.every(value=>typeof value==='string'&&value.length<=2));
    return checkComputeInputs(kind,header,data,opts);
}
function checkComputeInputs(kind,model,data,opts){
    needCompute(data&&data.context===model.context&&Array.isArray(data.vocab)&&data.vocab.every(value=>typeof value==='string'&&value.length<=2)
        &&data.vocab.join('\0')===model.vocab.join('\0'));
    for(const s of [data.train,data.validation,...(data.test?[data.test]:[])]){boundedSplit(s);needCompute(s.context===model.context);}
    needCompute(opts&&integer(opts.steps,1,64)&&Number.isFinite(opts.learningRate)&&opts.learningRate>0&&opts.learningRate<=1
        &&integer(opts.yieldEvery,1,1024)&&integer(opts.sampleRound,0,0xffffffff)&&integer(opts.geometryHz,1,120)
        &&Number.isFinite(opts.budgetMs)&&opts.budgetMs>=0&&opts.budgetMs<=MAX_JOB_MS
        &&['prepared','reference'].includes(opts.execution)&&['sequential','auto','parallel'].includes(opts.validationExecution));
    needCompute(opts.preserveWindow===undefined||typeof opts.preserveWindow==='boolean');
    needCompute(opts.observeGeometry===undefined||typeof opts.observeGeometry==='boolean');
    if(kind==='grow')needCompute(integer(opts.add,1,8)&&model.hidden+opts.add<=128);
    if(opts.scene)boundedScene(opts.scene);return true;
}
const parallelRequested=current=>current.validationExecution==='parallel'||current.validationExecution==='auto'&&current.execution!=='reference';
function checkedCandidateHeader(result,current){
    needCompute(result&&['PASS','BUDGET'].includes(result.status)&&typeof result.metricsComplete==='boolean'
        &&integer(result.updates,0,current.steps*(current.kind==='grow'?2:1))
        &&Number.isFinite(result.cpuMs)&&result.cpuMs>=0,'GEOMETRIC_COMPUTE_RESULT_INVALID');
    needCompute(result.status==='BUDGET'&&result.validationExecution===undefined
        ||result.validationExecution==='sequential'
        ||result.validationExecution==='parallel'&&parallelRequested(current)
        ||result.validationExecution==='sequential-fallback'&&current.validationExecution==='auto'&&current.execution!=='reference',
        'GEOMETRIC_COMPUTE_RESULT_MODE_INVALID');
}
function checkedCandidate(result,current,{description,processorEqual}={}){
    checkedCandidateHeader(result,current);
    const admitted=boundCandidate(result.model,current,result.model?.hidden,{description});
    for(const field of ['transitions','evaluationTransitions','executedTransitions'])
        needCompute(integer(result[field],0,10000000),'GEOMETRIC_COMPUTE_RESULT_INVALID');
    if(result.status==='PASS'){
        needCompute(result.metricsComplete&&result.before&&result.after,'GEOMETRIC_COMPUTE_RESULT_INVALID');
        for(const score of [result.before,result.after])needCompute(Number.isFinite(score.loss)&&score.loss>=0
            &&Number.isFinite(score.accuracy)&&score.accuracy>=0&&score.accuracy<=1,'GEOMETRIC_COMPUTE_RESULT_INVALID');
        const branches=current.kind==='grow'?2:1,expectedUpdates=current.steps*branches,sampling=current.sampleRound?branches:0,restoring=current.preserveWindow?branches:0;
        needCompute(result.updates===expectedUpdates&&result.transitions===4*expectedUpdates+sampling+restoring
            &&!!result.windowRestored===current.preserveWindow
            &&result.samplingTransitions===sampling&&result.evaluationTransitions===branches*6*current.validationCount
            &&result.executedTransitions===result.transitions+result.evaluationTransitions,'GEOMETRIC_COMPUTE_RESULT_COUNTERS_INVALID');
        for(const score of [result.before,result.after]){needCompute(score.examples===current.validationCount,'GEOMETRIC_COMPUTE_RESULT_INVALID');checkGroupedScore(score,current.validationGroups);}
        if(current.trainingGroups){const f=result.trainingFeedback,groups=new Set(current.trainingGroups);
            needCompute(f&&f.counts&&f.losses,'GEOMETRIC_COMPUTE_FEEDBACK_INVALID');let total=0;
            for(const name of Object.keys(f.counts)){needCompute(groups.has(name)&&integer(f.counts[name],1,current.steps)
                &&Number.isFinite(f.losses[name])&&f.losses[name]>=0&&f.losses[name]<=Math.log(1024),'GEOMETRIC_COMPUTE_FEEDBACK_INVALID');total+=f.counts[name];}
            needCompute(total===current.steps&&Object.keys(f.losses).length===Object.keys(f.counts).length,'GEOMETRIC_COMPUTE_FEEDBACK_INVALID');
        }
        if(current.kind==='grow'){
            needCompute(result.matched===true&&typeof result.accepted==='boolean'&&result.control&&result.candidate,'GEOMETRIC_COMPUTE_GROWTH_INVALID');
            for(const branch of [result.control,result.candidate])for(const score of [branch.before,branch.after]){
                needCompute(score&&Number.isFinite(score.loss)&&score.loss>=0&&Number.isFinite(score.accuracy)
                    &&score.accuracy>=0&&score.accuracy<=1&&score.examples===current.validationCount,'GEOMETRIC_COMPUTE_GROWTH_INVALID');checkGroupedScore(score,current.validationGroups);}
            const selected=result.accepted?result.candidate:result.control;
            needCompute(result.controlLoss===result.control.after.loss&&result.candidateLoss===result.candidate.after.loss
                &&result.accepted===(result.candidateLoss+1e-8<result.controlLoss
                    &&C.retentionCheck(result.candidate.before,result.candidate.after).accepted&&C.retentionCheck(result.control.after,result.candidate.after).accepted)
                &&JSON.stringify(result.before)===JSON.stringify(selected.before)&&JSON.stringify(result.after)===JSON.stringify(selected.after)
                &&result.model.hidden===current.source.hidden+(result.accepted?current.add:0),'GEOMETRIC_COMPUTE_GROWTH_INVALID');
        }
    }else needCompute(result.metricsComplete===false&&result.after===null,'GEOMETRIC_COMPUTE_RESULT_INVALID');
    const observed=admitted.observed,updates=observed.steps-current.initial.steps;
    needCompute(observed.seed===current.initial.seed&&integer(updates,0,current.steps)
        &&(current.kind!=='train'||updates===result.updates)
        &&(result.status!=='PASS'||updates===current.steps)
        &&(!result.windowRestored||current.preserveWindow)
        &&observed.transitions===current.initial.transitions+updates*4+(current.sampleRound&&updates?1:0)+(result.windowRestored?1:0),
        'GEOMETRIC_COMPUTE_MODEL_COUNTERS_INVALID');
    if(current.source.machine)needCompute(processorEqual??(JSON.stringify(C.inspectProcessor(result.model))===JSON.stringify(C.inspectProcessor(current.source))),
        'GEOMETRIC_COMPUTE_PROCESSOR_CHANGED');
    current.candidateInitial=admitted.observed;return result;
}
function checkGroupedScore(score,groups){
    if(!groups)return;const expected=Object.create(null);for(const group of groups)expected[group]=(expected[group]??0)+1;
    const metrics=score.groupedMetrics;
    needCompute(metrics&&Object.keys(metrics).sort().join('|')===Object.keys(expected).sort().join('|'),'GEOMETRIC_COMPUTE_GROUPS_INVALID');
    let loss=0,correct=0;for(const [group,count] of Object.entries(expected)){const m=metrics[group];
        needCompute(m&&m.examples===count&&Number.isFinite(m.loss)&&m.loss>=0&&Number.isFinite(m.accuracy)&&m.accuracy>=0&&m.accuracy<=1,'GEOMETRIC_COMPUTE_GROUPS_INVALID');
        loss+=m.loss*count;correct+=m.accuracy*count;}
    needCompute(Math.abs(loss/groups.length-score.loss)<1e-10&&Math.abs(correct/groups.length-score.accuracy)<1e-10,'GEOMETRIC_COMPUTE_GROUPS_INVALID');
}
function checkedScoreEvent(event,current){
    const parallel=Object.hasOwn(event,'parallel'),concurrent=Object.hasOwn(event,'concurrent');
    needCompute(exact(event,['phase','examples','totalExamples',...(parallel?['parallel']:[]),...(concurrent?['concurrent']:[])])
        &&['before','after'].includes(event.phase)&&integer(event.examples,1,current.validationCount)
        &&event.totalExamples===current.validationCount,'GEOMETRIC_COMPUTE_SCORE_INVALID');
    if(parallel)needCompute(parallelRequested(current)&&typeof event.parallel==='boolean'
        &&(event.parallel||current.validationExecution==='auto'),'GEOMETRIC_COMPUTE_SCORE_INVALID');
    needCompute(!concurrent||parallel&&event.parallel===true&&event.phase==='before'&&typeof event.concurrent==='boolean',
        'GEOMETRIC_COMPUTE_SCORE_INVALID');
    needCompute(!(parallel&&event.parallel===true&&event.phase==='before')||concurrent,'GEOMETRIC_COMPUTE_SCORE_INVALID');return event;
}
const RESIDENT_SCHEMA='gg.cloud-geometric.compute.resident.v1';
function sameSnapshot(a,b){
    if(Object.is(a,b))return true;
    if(ArrayBuffer.isView(a)||ArrayBuffer.isView(b)){
        if(!ArrayBuffer.isView(a)||!ArrayBuffer.isView(b)||a.constructor!==b.constructor||a.byteLength!==b.byteLength)return false;
        const left=new Uint8Array(a.buffer,a.byteOffset,a.byteLength),right=new Uint8Array(b.buffer,b.byteOffset,b.byteLength);
        for(let i=0;i<left.length;i++)if(left[i]!==right[i])return false;return true;
    }
    if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
    const keys=Object.keys(a);return keys.length===Object.keys(b).length&&keys.every(key=>Object.hasOwn(b,key)&&sameSnapshot(a[key],b[key]));
}
const validResident=ref=>exact(ref,['schema','generation','sourceId','revision'])&&ref.schema===RESIDENT_SCHEMA
    &&integer(ref.generation,1,Number.MAX_SAFE_INTEGER)&&integer(ref.sourceId,1,Number.MAX_SAFE_INTEGER)&&integer(ref.revision,0,Number.MAX_SAFE_INTEGER);
function inputBuffers(value,buffers=new Set()){
    if(ArrayBuffer.isView(value))buffers.add(value.buffer);
    else if(value&&typeof value==='object')for(const next of Object.values(value))inputBuffers(next,buffers);
    return buffers;
}
const bufferBytes=buffers=>[...buffers].reduce((sum,buffer)=>sum+buffer.byteLength,0);
function boundCandidate(model,current,width,{includeObservation=false,description,bindOnly=false}={}){
    boundedModel(model);const source=current.source;
    needCompute(width===source.hidden||current.kind==='grow'&&width===source.hidden+current.add,'GEOMETRIC_COMPUTE_MODEL_BINDING_INVALID');
    for(const field of ['schema','context','bits','scale','axisBits','tensorBinding'])needCompute(model[field]===source[field],'GEOMETRIC_COMPUTE_MODEL_BINDING_INVALID');
    needCompute(Object.hasOwn(model,'language')===Object.hasOwn(source,'language')
        &&sameSnapshot(model.language,source.language),'GEOMETRIC_COMPUTE_LANGUAGE_CHANGED');
    needCompute(sameSnapshot(model.sharedFeatures,source.sharedFeatures),'GEOMETRIC_COMPUTE_MODEL_BINDING_INVALID');
    needCompute(model.vocab.join('\0')===current.vocab&&JSON.stringify(model.machine)===JSON.stringify(source.machine),'GEOMETRIC_COMPUTE_MODEL_BINDING_INVALID');
    // Generic matrix data is immutable to the learner. A bound matrix may
    // change only its explicitly mapped neural coefficients, never the rest
    // of the addressed geometry. Preview scenes use the same source tensor.
    needCompute(Object.hasOwn(model,'tensor')===Object.hasOwn(source,'tensor'),'GEOMETRIC_COMPUTE_TENSOR_CHANGED');
    if(source.sharedFeatures&&model.tensor!==source.tensor){
        try{C.assertSharedPrimaryLearningDelta(source,model,{growthWidth:width});}
        catch{throw computeFailure('GEOMETRIC_COMPUTE_TENSOR_CHANGED');}
    }else if(source.tensorBinding&&model.tensor!==source.tensor){
        try{C.assertTensorLearningDelta(source,model,{growthWidth:width});}
        catch{throw computeFailure('GEOMETRIC_COMPUTE_TENSOR_CHANGED');}
    }else needCompute(sameSnapshot(model.tensor,source.tensor),'GEOMETRIC_COMPUTE_TENSOR_CHANGED');
    needCompute(Object.hasOwn(model,'files')===Object.hasOwn(source,'files'),'GEOMETRIC_COMPUTE_FILES_CHANGED');
    if(includeObservation)needCompute(model.files===source.files,'GEOMETRIC_COMPUTE_FILES_CHANGED');
    if(source.files&&model.files!==source.files){
        needCompute(model.files.pages.length===source.files.pages.length,'GEOMETRIC_COMPUTE_FILES_CHANGED');
        for(let i=0;i<source.files.pages.length;i++){
            const page=model.files.pages[i],prior=source.files.pages[i];
            needCompute(page.index===prior.index&&page.positions.every((value,at)=>Object.is(value,prior.positions[at])),
                'GEOMETRIC_COMPUTE_FILES_CHANGED');
        }
    }
    const expected=width===source.hidden?source.scene:current.growthScene??source.scene,g=model.scene.geometry,prior=expected.geometry;
    needCompute(model.scene.schema===expected.schema&&model.scene.time===expected.time,'GEOMETRIC_COMPUTE_SCENE_BINDING_INVALID');
    for(const key of GEOMETRY_KEYS)if(key!=='localPositions'){
        if(ARRAYS.includes(key))needCompute(g[key].every((value,i)=>key==='pointSpin'&&width!==source.hidden?value===0:value===prior[key][i]),
            'GEOMETRIC_COMPUTE_SCENE_BINDING_INVALID');
        else needCompute(g[key]===prior[key],'GEOMETRIC_COMPUTE_SCENE_BINDING_INVALID');
    }
    const sourceGeometry=source.scene.geometry,filePoseUnchanged=expected===source.scene
        ||expected.time===source.scene.time
        &&['clouds','centerCloud','epoch','normalizationScale'].every(key=>prior[key]===sourceGeometry[key])
        &&['centers','frames','orientations','cloudSpin','cloudOrbit'].every(key=>prior[key].every((value,i)=>value===sourceGeometry[key][i]));
    // A preview carries only a new scene, never file pages. Its files are the
    // job-owned source already fully admitted at start, under the exact same
    // pose/time bound above. Do not decode that unchanged archive per frame.
    // Fresh primary coordinates still get full shape/read/word admission.
    // Worker results retain full file equality and independent page admission.
    let observedModel=model;
    if(includeObservation&&source.files&&filePoseUnchanged){observedModel={...model};delete observedModel.files;}
    // Generic tensor data and its decoder are also immutable to this primary
    // job. A geometry packet supplies only the independent scene above; its
    // tensor is this exact privately admitted source, under the same pose.
    // Observe every primary word again without re-decoding that tensor per
    // frame. Mapped primary tensors and all terminal candidates stay full.
    if(includeObservation&&!source.sharedFeatures&&!source.tensorBinding&&source.tensor&&model.tensor===source.tensor&&filePoseUnchanged){
        if(observedModel===model)observedModel={...model};
        delete observedModel.tensor;delete observedModel.language;
    }
    return {model,observed:bindOnly?null:description??(includeObservation?C.describe(observedModel,{includeObservation:true}):C.describe(model))};
}
export function createComputeLane({workerFactory,now=clock,setTimer=(fn,ms)=>setTimeout(fn,ms),clearTimer=id=>clearTimeout(id),cooperativePreparation=false,resident=false}={}){
    let worker=null,ready=false,credited=false,epoch=0,sequence=0,job=null,bootTimer=null,idleTimer=null;
    let residentReady=false,residentSource=null,decision=null,admission=null,parked=null,archiveWitness=null;
    const contexts=new Set(),artifacts=new Map(),handleContext=new WeakMap();
    let retainedInputArrayBytes=0;
    const retainedInputArrayBytesScope='Unique parent-lane-owned request, independent source/growth, pending candidate and immutable-source-binding ArrayBuffers plus the opaque source admission witness copy/pose; excludes caller/returned results, temporary admission buffers, worker allocations, JavaScript/runtime and GPU.';
    const queue=[];let queuedBytes=0,dispatch=null;
    const available=()=>typeof workerFactory==='function'||typeof globalThis.Worker==='function';
    const clear=id=>{if(id!==null)clearTimer(id);};
    function refreshRetained(){
        const buffers=new Set(),add=items=>{if(items)for(const buffer of items)buffers.add(buffer);};
        add(residentSource?.buffers);
        add(archiveWitness?.bindingBuffers);
        for(const candidate of artifacts.values()){add(candidate.buffers);add(candidate.baseBuffers);}
        for(const current of contexts){add(current.packetBuffers);add(current.sourceBuffers);add(current.growthBuffers);add(current.baseBuffers);add(current.parkedBuffers);}
        retainedInputArrayBytes=bufferBytes(buffers)+(archiveWitness?.ownedArrayBytes??0);
    }
    function archiveBinding(source){
        const geometry={};for(const key of GEOMETRY_KEYS)if(!['localPositions','pointSpin'].includes(key))geometry[key]=source.scene.geometry[key];
        return {files:source.files,time:source.scene.time,geometry,
            // A generic decoder may change between primary jobs. Its complete
            // private headers/pages must match before reusing this witness.
            // Mapped primary tensors change during SGD and retain full Core
            // tensor admission, rather than borrowing this generic witness.
            ...(!source.tensorBinding||source.sharedFeatures?{tensor:source.tensor,language:source.language}:{}),
            sharedFeatures:source.sharedFeatures,tensorBinding:source.tensorBinding};
    }
    function releaseArchiveWitness(){
        const previous=archiveWitness;archiveWitness=null;if(previous)C.releaseOwnedExecution(previous.handle);
    }
    function prepareArchiveWitness(current,fresh=null){
        // Only a private source already admitted by cooperative preparation
        // can establish this witness. It owns its own full copy; returning
        // candidates never borrow those mutable primary/archive buffers.
        if(!cooperativePreparation||!current.source.files?.pages.length&&!current.source.tensor){releaseArchiveWitness();current.archiveWitness=null;refreshRetained();return;}
        const binding=archiveBinding(current.source);
        if(fresh){
            const next={handle:fresh,binding,bindingBuffers:inputBuffers(binding),ownedArrayBytes:C.ownedExecutionArrayBytes(fresh)};
            releaseArchiveWitness();
            archiveWitness=next;
        }
        needCompute(archiveWitness&&sameSnapshot(binding,archiveWitness.binding),'GEOMETRIC_COMPUTE_SOURCE_WITNESS_INVALID');
        current.archiveWitness=archiveWitness.handle;refreshRetained();
    }
    function currentArchiveWitness(current){
        return !current.source.tensor&&!current.source.files?.pages.length
            ||!!archiveWitness&&sameSnapshot(archiveBinding(current.source),archiveWitness.binding);
    }
    async function captureSourceWitness(current,active){
        let fresh=await C.createOwnedExecutionAsync(current.source,{shouldCancel:()=>!active()});
        try{
            if(!active())return false;
            const model=C.snapshotOwnedExecution(fresh),description=C.describeOwnedExecution(fresh);
            if(!active())return false;
            current.source=model;current.initial=description;
            prepareArchiveWitness(current,fresh);fresh=null;
            current.sourceBuffers=inputBuffers(current.source);refreshRetained();return true;
        }finally{if(fresh)C.releaseOwnedExecution(fresh);}
    }
    function clearDispatch(){
        queue.length=0;queuedBytes=0;const previous=dispatch;dispatch=null;
        if(previous){previous.done=true;clear(previous.timer);try{previous.controller.abort();}catch{}}
    }
    function scheduleDispatch(){
        if(dispatch||!queue.length||!job)return;
        const pending={controller:new AbortController(),timer:null,done:false,started:false,generation:epoch,current:job};dispatch=pending;
        const finish=()=>{
            if(dispatch!==pending||pending.done||pending.generation!==epoch)return;
            pending.done=true;dispatch=null;try{pending.controller.abort();}catch{}if(queue.length&&job)scheduleDispatch();
        };
        const fail=error=>{if(dispatch===pending&&pending.generation===epoch&&job===pending.current)settle(pending.current,error);finish();};
        const invoke=origin=>{
            if(dispatch!==pending||pending.done||pending.started||pending.generation!==epoch)return;
            // Native scheduler.yield inherits this running task's signal.
            // Keep it alive through asynchronous admission; started already
            // prevents the fallback or scheduled callback from replaying it.
            pending.started=true;clear(pending.timer);pending.timer=null;
            // A timer-origin execution does not inherit the still-queued
            // scheduler task's signal. Cancel that unused task immediately
            // so handoff cannot retain one obsolete closure per trial.
            if(origin==='fallback')try{pending.controller.abort();}catch{}
            const began=clock();
            try{
                while(dispatch===pending&&!pending.done&&pending.generation===epoch&&job===pending.current){
                    const next=queue.shift();if(!next){finish();return;}
                    queuedBytes-=next.bytes;const result=next.receive(next.data);
                    if(result&&typeof result.then==='function'){Promise.resolve(result).then(finish,fail);return;}
                    // Scalar callbacks release their own ordered credits, but
                    // need no separate presentation turn each. Expensive
                    // geometry and terminal admission keep their own task;
                    // stop batching after four milliseconds. An individual
                    // callback is not preempted by this cooperative slice.
                    const following=queue[0]?.data.kind;
                    if(next.data.kind!=='score'&&next.data.kind!=='progress'||clock()-began>=4
                        ||following!=='score'&&following!=='progress'){finish();return;}
                }
                finish();
            }catch(error){fail(error);}
        };
        // Verified live coordinates are visible work. One geometry per task
        // leaves input/painting task boundaries; the short owned fallback
        // prevents a stalled scheduler from capping all traffic at15.6Hz.
        pending.timer=setTimer(function run(){invoke('fallback');},8);
        try{Promise.resolve(globalThis.scheduler.postTask(function run(){invoke('scheduler');},{priority:'user-visible',signal:pending.controller.signal})).catch(()=>{});}
        catch{/* The owned fallback services this same packet. */}
    }
    function enqueue(data,receive){
        try{
            const bytes=packetBytes(data);
            needCompute(queue.length<MAX_QUEUED_PACKETS&&queuedBytes+bytes<=MAX_QUEUED_BYTES,'GEOMETRIC_COMPUTE_QUEUE_OVERFLOW');
            queue.push({data,bytes,receive});queuedBytes+=bytes;scheduleDispatch();
        }catch(error){if(job)settle(job,error);}
    }
    function finishDecision(ok,ref=null){
        const pending=decision;if(!pending)return;decision=null;clear(pending.timer);
        if(ok&&pending.technical){
            const current=pending.current;current.technicalDiscard=true;
            residentSource={ref,model:current.baseModel,initial:current.baseInitial,buffers:current.baseBuffers};refreshRetained();
        }else if(ok){const candidate=artifacts.get(pending.current);residentSource={ref,model:pending.accepted?candidate.model:candidate.baseModel,
            initial:pending.accepted?candidate.initial:candidate.baseInitial,buffers:pending.accepted?candidate.buffers:candidate.baseBuffers};
            releaseArtifact(pending.current,pending.accepted?'accept':'discard');refreshRetained();}
        pending.resolve(ok);
    }
    function releaseArtifact(current,verdict){
        artifacts.delete(current);current.logicalDecision=verdict;
        const parent=current.parent,child=current.child;
        if(parent?.child===current)parent.child=null;
        if(child?.parent===current)child.parent=null;
        current.parent=current.child=null;current.onCandidateReady=current.terminalMetadata=current.planning=null;
        current.baseModel=current.baseInitial=current.baseBuffers=null;
        if(current.done)contexts.delete(current);refreshRetained();
    }
    function stop(reason=coreFailure('GEOMETRIC_CANCELLED','Error')){++epoch;finishDecision(false);residentReady=false;residentSource=null;releaseArchiveWitness();
        clearDispatch();clear(bootTimer);clear(idleTimer);bootTimer=idleTimer=null;ready=false;credited=false;
        for(const current of contexts){
            current.closed=true;clear(current.timer);current.timer=null;current.preparationTask?.close();current.admissionTask?.close();
            current.source=current.growthScene=current.residentBase=current.baseModel=current.baseInitial=current.archiveWitness=null;
            current.parent=current.child=null;current.onCandidateReady=current.terminalMetadata=current.planning=null;
            current.sourceBuffers=current.growthBuffers=current.packetBuffers=current.baseBuffers=current.parkedBuffers=null;current.ownedTerminal=null;
            if(!current.done){current.done=true;current.error=reason;current.reject(reason);}
        }
        contexts.clear();artifacts.clear();job=admission=parked=null;
        refreshRetained();
        const previous=worker;worker=null;if(previous){previous.onmessage=previous.onerror=previous.onmessageerror=null;try{previous.terminate();}catch{}}}
    function settle(current,error,result){
        if(!contexts.has(current)||current.done||current.closed)return;
        if(error){current.error=error;stop(error);return;}
        if(job===current){
            job=null;
            if(current.planning){releaseAdmissionDispatch(current);queue.length=0;queuedBytes=0;}
            else clearDispatch();
        }
        if(admission===current)admission=null;if(parked===current)parked=null;
        current.done=true;current.packet=null;clear(current.timer);current.timer=null;
        current.preparationTask?.close();current.preparationTask=null;
        current.admissionTask?.close();current.admissionTask=null;
        current.source=current.growthScene=current.residentBase=current.archiveWitness=null;current.sourceBuffers=current.growthBuffers=current.packetBuffers=null;refreshRetained();
        current.result=result;current.resolve(result);
        if(!artifacts.has(current)){current.baseModel=current.baseInitial=current.baseBuffers=null;contexts.delete(current);}
        clear(idleTimer);idleTimer=setTimer(()=>{idleTimer=null;if(!job&&!admission)stop();},IDLE_MS);
        refreshRetained();pumpParked();
    }
    function unavailable(current){settle(current,computeFailure('GEOMETRIC_COMPUTE_WORKER_UNAVAILABLE',!current.posted));}
    function decide(current,accepted,model){
        const candidate=artifacts.get(current);
        if(!candidate||candidate.current!==current||candidate.ref.generation!==epoch||!worker)return Promise.resolve(false);
        needCompute(!accepted||current.result?.status==='PASS'&&current.result.metricsComplete===true&&sameSnapshot(model,candidate.model),
            'GEOMETRIC_COMPUTE_RESIDENT_CANDIDATE_MISMATCH');
        needCompute(!accepted||!current.parent||current.parent.logicalDecision==='discard','GEOMETRIC_COMPUTE_RESIDENT_PARENT_PENDING');
        if(decision?.current===current&&decision.technical){
            current.logicalDecisionRequested=accepted?'accept':'discard';
            return decision.promise.then(ok=>ok?decide(current,accepted,model):false);
        }
        if(current.technicalDiscard){
            if(accepted){
                const child=current.child;releaseArtifact(current,'accept');
                if(child&&contexts.has(child)&&child.generation===epoch)stop();return Promise.resolve(false);
            }
            releaseArtifact(current,'discard');pumpParked();return Promise.resolve(true);
        }
        if(decision)return decision.current===current&&decision.accepted===accepted?decision.promise:Promise.resolve(false);
        let resolve;const promise=new Promise(yes=>resolve=yes);
        const pending={current,accepted,resolve,promise,timer:null,ref:candidate.ref};decision=pending;
        pending.timer=setTimer(()=>{if(decision===pending)stop();},COMPUTE_DELIVERY_MS);
        try{worker.postMessage({schema:COMPUTE_SCHEMA,kind:'decision',id:current.id,accepted,resident:candidate.ref});}
        catch{stop();}return promise;
    }
    function liveContext(current){return contexts.has(current)&&!current.closed&&!current.logicalDecision&&current.generation===epoch;}
    function releaseAdmissionDispatch(current){
        const previous=dispatch;if(previous?.current!==current||!previous.started)return;
        // The asynchronous admission retains its own lifetime. Its running
        // native scheduling signal must remain live while observer dispatch
        // is handed to the one dependent producer.
        previous.done=true;dispatch=null;if(queue.length&&job)scheduleDispatch();
    }
    async function startNext(current,data,opts={}){
        if(!liveContext(current)||!current.residentMode||current.nextRequested||current.logicalDecisionRequested
            ||current.parent&&current.parent.logicalDecision!=='discard'||current.terminalMetadata?.status!=='PASS'
            ||current.terminalMetadata.metricsComplete!==true||current.shouldCancel?.()||now()>=current.deadline||contexts.size>=2)return null;
        const options={...opts};needCompute(options.scene===undefined,'GEOMETRIC_COMPUTE_OPTIONS_INVALID');
        for(const key of ['onProgress','onScoreProgress','onGeometryPhase','shouldCancel','onCandidateReady'])
            needCompute(options[key]===undefined||typeof options[key]==='function','GEOMETRIC_COMPUTE_OPTIONS_INVALID');
        let dataset;try{dataset=structuredClone({vocab:data.vocab,context:data.context,train:boundedSplit(data.train),validation:boundedSplit(data.validation),
            ...(data.test?{test:boundedSplit(data.test)}:{})});}catch{throw computeFailure('GEOMETRIC_COMPUTE_SNAPSHOT_INVALID');}
        current.nextRequested=true;
        if(!current.technicalDiscard){
            if(decision)return null;
            let resolve;const promise=new Promise(yes=>resolve=yes),pending={current,accepted:false,technical:true,ref:current.residentRef,resolve,promise,timer:null};decision=pending;
            pending.timer=setTimer(()=>{if(decision===pending)stop();},COMPUTE_DELIVERY_MS);
            try{worker.postMessage({schema:COMPUTE_SCHEMA,kind:'decision',id:current.id,accepted:false,resident:current.residentRef});}catch{stop();}
            if(!await promise)return null;
        }
        if(!liveContext(current)||current.logicalDecisionRequested||current.parent&&current.parent.logicalDecision!=='discard'
            ||current.shouldCancel?.()||now()>=current.deadline||options.shouldCancel?.()||job&&job!==current||contexts.size>=2)return null;
        if(job===current)job=null;releaseAdmissionDispatch(current);
        const handle=startInternal('train',current.baseModel,dataset,options,current);
        if(handle){current.child=handleContext.get(handle);current.child.parent=current;}return handle;
    }
    function notifyCandidate(current,metadata){
        if(typeof current.onCandidateReady!=='function'||!current.residentMode)return;
        const copy=structuredClone(metadata);
        current.planning=Promise.resolve().then(()=>liveContext(current)?current.onCandidateReady(copy,(data,opts)=>startNext(current,data,opts)):undefined);
        current.planning.catch(error=>{
            current.planningError=error;
            if(liveContext(current)&&current.child&&contexts.has(current.child))current.child.handle.cancel('GEOMETRIC_CANCELLED');
        });
    }
    function pumpParked(){
        if(admission||!parked)return;
        const current=parked;if(!contexts.has(current)||current.closed)return;
        parked=null;const data=current.ownedTerminal;current.ownedTerminal=null;current.parkedBuffers=null;refreshRetained();
        admitTerminal(current,data,current.generation,true);
    }
    function checkPreparationDeadline(current){
        if(cooperativePreparation&&now()-current.began>=(current.budgetMs||MAX_JOB_MS))
            throw computeFailure('GEOMETRIC_COMPUTE_WORKER_TIMEOUT');
    }
    function receiveTerminal(current,data,generation){
        current.terminalPending=true;current.baseModel=current.source;current.baseInitial=current.initial;current.baseBuffers=current.sourceBuffers;
        if(admission&&admission!==current){
            needCompute(!parked,'GEOMETRIC_COMPUTE_QUEUE_OVERFLOW');
            let result;try{result=structuredClone(data.result);}catch{throw computeFailure('GEOMETRIC_COMPUTE_RESULT_INVALID');}
            if(current.residentMode)needCompute(validResident(data.resident)&&sameSnapshot(data.resident,current.residentRef),'GEOMETRIC_COMPUTE_RESIDENT_STALE');
            checkedCandidateHeader(result,current);boundCandidate(result.model,current,result.model?.hidden,{bindOnly:true});
            current.ownedTerminal={result,resident:data.resident?{...data.resident}:undefined};current.parkedBuffers=inputBuffers(result);parked=current;
            if(job===current)job=null;refreshRetained();return;
        }
        return admitTerminal(current,data,generation);
    }
    async function admitTerminal(current,data,generation){
        admission=current;
        const task=createCooperativeTask();current.admissionTask=task;current.terminalPending=true;
        const check=()=>{
            if(!contexts.has(current)||current.closed||current.done||generation!==epoch||admission!==current)throw coreFailure('GEOMETRIC_CANCELLED','Error');
            if(current.shouldCancel?.())throw coreFailure('GEOMETRIC_CANCELLED','Error');
            if(current.deadline!==null&&now()>=current.deadline)throw computeFailure('GEOMETRIC_COMPUTE_WORKER_TIMEOUT');
        };
        try{
            check();if(current.residentMode)needCompute(validResident(data.resident)&&sameSnapshot(data.resident,current.residentRef),'GEOMETRIC_COMPUTE_RESIDENT_STALE');
            needCompute(data.result&&typeof data.result==='object','GEOMETRIC_COMPUTE_RESULT_INVALID');
            const {model,...metadata}=data.result;let result;
            try{result=structuredClone(metadata);}catch{throw computeFailure('GEOMETRIC_COMPUTE_RESULT_INVALID');}
            checkedCandidateHeader(result,current);
            // Preserve source/archive binding rejection before numerical
            // admission, without doing another complete coordinate read.
            boundCandidate(model,current,model?.hidden,{bindOnly:true});
            // The helper owns every primary/archive buffer synchronously at
            // invocation. All metadata above is owned before its first yield.
            const admissionOptions={shouldCancel:()=>{check();return false;}},
                owned=current.archiveWitness?C.admitOwnedSnapshotAsync(current.archiveWitness,model,admissionOptions):C.admitModelAsync(model,admissionOptions);
            current.terminalMetadata=result;if(!current.candidateNotified){current.candidateNotified=true;notifyCandidate(current,result);}
            const admitted=await owned;check();
            result.model=admitted.model;let processorEqual;
            if(current.source.machine){
                const candidateProcessor=C.inspectProcessor(result.model);await task.yield();check();
                processorEqual=JSON.stringify(candidateProcessor)===JSON.stringify(C.inspectProcessor(current.source));check();
            }
            checkedCandidate(result,current,{description:admitted.description,processorEqual});check();
            if(current.residentMode){const protectedModel=structuredClone(result.model);artifacts.set(current,{current,ref:current.residentRef,model:protectedModel,initial:current.candidateInitial,
                buffers:inputBuffers(protectedModel),baseModel:current.source,baseInitial:current.initial,baseBuffers:current.sourceBuffers});}
            settle(current,null,result);
        }catch(error){settle(current,error);}
        finally{task.close();if(current.admissionTask===task)current.admissionTask=null;}
    }
    function post(current){
        if(job!==current||!ready||!worker||current.posted)return;
        try{if(current.shouldCancel?.())throw coreFailure('GEOMETRIC_CANCELLED','Error');checkPreparationDeadline(current);}
        catch(error){settle(current,error);return;}
        if(job!==current||!ready||!worker||current.posted||current.done)return;
        try{if(credited)current.packet.flowControl=COMPUTE_FLOW;
            if(resident&&residentReady){
                current.residentRef=current.reuse?{...current.residentBase.ref}:{schema:RESIDENT_SCHEMA,generation:epoch,sourceId:current.id,revision:0};
                needCompute(current.residentRef.generation===epoch,'GEOMETRIC_COMPUTE_RESIDENT_STALE');
                current.packet.resident={...current.residentRef};current.packet.residentSeed=!current.reuse;current.residentMode=true;
            }else needCompute(!current.reuse,'GEOMETRIC_COMPUTE_RESIDENT_STALE');
            current.generation=epoch;worker.postMessage(current.packet);current.packet=null;current.packetBuffers=null;current.posted=true;
            if(current.residentMode&&!current.reuse)residentSource=null;refreshRetained();
            if(credited){
                // Numerical work keeps its original <=15s budget. Its final
                // envelope has a separate bounded delivery/admission margin;
                // cold worker startup is governed by the existing boot timer.
                clear(current.timer);current.timer=setTimer(()=>settle(current,computeFailure('GEOMETRIC_COMPUTE_WORKER_TIMEOUT')),
                    (current.budgetMs||MAX_JOB_MS)+COMPUTE_DELIVERY_MS);
                current.deadline=now()+(current.budgetMs||MAX_JOB_MS)+COMPUTE_DELIVERY_MS;
            }}
        catch{unavailable(current);}
    }
    function boot(){
        if(worker)return true;const generation=++epoch;
        try{worker=workerFactory?workerFactory():new Worker(new URL('./RelationCloudValidationWorker.js',import.meta.url),{type:'module',name:COMPUTE_NAME});
            if(!worker||typeof worker.postMessage!=='function'||typeof worker.terminate!=='function')throw Error('WORKER_INVALID');}
        catch{worker=null;return false;}
        const receive=data=>{
            if(generation!==epoch||!worker)return;
            if(!data||data.schema!==COMPUTE_SCHEMA||typeof data.kind!=='string'){
                if(job)settle(job,computeFailure('GEOMETRIC_COMPUTE_PROTOCOL_INVALID'));else stop();return;}
            if(data.kind==='decision'){
                const pending=decision;if(!pending||data.id!==pending.current.id)return;
                const expected=pending.ref;
                if(!exact(data,['schema','kind','id','accepted','ok','resident'])||data.ok!==true||data.accepted!==pending.accepted
                    ||!validResident(data.resident)||!expected||data.resident.generation!==expected.generation
                    ||data.resident.sourceId!==expected.sourceId||data.resident.revision!==expected.revision+(pending.accepted?1:0))stop();
                else finishDecision(true,data.resident);return;
            }
            if(data.kind==='ready'){
                if(ready){if(job)settle(job,computeFailure('GEOMETRIC_COMPUTE_PROTOCOL_INVALID'));else stop();return;}
                if(data.flowControl!==undefined&&data.flowControl!==COMPUTE_FLOW){
                    if(job)settle(job,computeFailure('GEOMETRIC_COMPUTE_PROTOCOL_INVALID'));else stop();return;}
                if(data.resident!==undefined&&data.resident!==RESIDENT_SCHEMA){if(job)settle(job,computeFailure('GEOMETRIC_COMPUTE_PROTOCOL_INVALID'));else stop();return;}
                residentReady=data.resident===RESIDENT_SCHEMA;
                credited=data.flowControl===COMPUTE_FLOW;
                ready=true;clear(bootTimer);bootTimer=null;if(job)post(job);return;
            }
            const current=job;if(!current||data.id!==current.id)return;
            try{
                needCompute(!current.terminalPending,'GEOMETRIC_COMPUTE_PROTOCOL_INVALID');
                needCompute(current.posted&&integer(data.seq,1,100000)&&data.seq===current.eventSequence+1,'GEOMETRIC_COMPUTE_SEQUENCE_INVALID');
                current.eventSequence=data.seq;
                if(current.shouldCancel?.())throw coreFailure('GEOMETRIC_CANCELLED','Error');
                if(data.kind==='result')return receiveTerminal(current,data,generation);
                if(data.kind==='error'){settle(current,coreFailure(data.error,data.name));return;}
                const event=data.event;needCompute(event&&typeof event==='object','GEOMETRIC_COMPUTE_EVENT_INVALID');
                if(data.kind==='progress'){
                    needCompute(exact(event,['updates','steps','transitions'])&&integer(event.updates,0,current.steps)
                        &&event.steps===current.initial.steps+event.updates
                        &&event.transitions===event.updates*4+(current.sampleRound?1:0),'GEOMETRIC_COMPUTE_PROGRESS_INVALID');
                    current.progress={...event};current.callbacks.onProgress?.(event);
                }else if(data.kind==='score'){
                    checkedScoreEvent(event,current);current.callbacks.onScoreProgress?.(event);
                }else if(data.kind==='geometry'){
                    boundedScene(event.scene);needCompute(exact(event,['phase','hidden','scoring','scoringLabel','updates','transitions','time','scene','verified',
                        ...(current.source.sharedFeatures?['tensor','sharedFeatures']:[])])
                        &&event.verified===true&&typeof event.scoring==='boolean'&&event.time===event.scene.time
                        &&['INPUT','HIDDEN','OUTPUT','SGD','SAMPLE_ROUND','RESTORE_WINDOW'].includes(event.phase)
                        &&(event.scoring?['before','after'].includes(event.scoringLabel):event.scoringLabel===null)
                        &&(!event.scoring||['INPUT','HIDDEN','OUTPUT'].includes(event.phase))
                        &&integer(event.updates,0,current.steps)&&integer(event.transitions,0,2**48-1),'GEOMETRIC_COMPUTE_GEOMETRY_INVALID');
                    needCompute(integer(event.hidden,4,C.MAX_HIDDEN),'GEOMETRIC_COMPUTE_GEOMETRY_INVALID');
                    const admitted=boundCandidate({...current.source,hidden:event.hidden,scene:event.scene,
                        ...(current.source.sharedFeatures?{tensor:event.tensor,sharedFeatures:event.sharedFeatures}:{})},current,event.hidden,{includeObservation:true});
                    needCompute(admitted.observed.steps===current.initial.steps+event.updates&&admitted.observed.transitions===event.transitions,
                        'GEOMETRIC_COMPUTE_GEOMETRY_COUNTERS_INVALID');
                    // This observation is produced only here, after the
                    // parent's independent full admission. Worker messages
                    // cannot supply or bypass it (exact event keys above).
                    current.callbacks.onGeometryPhase?.({...event,admittedObservation:admitted.observed.observation});
                }else throw computeFailure('GEOMETRIC_COMPUTE_PROTOCOL_INVALID');
                // Release producer credit only after ordered independent
                // admission and successful delivery to this job's observer.
                if(credited&&job===current)worker.postMessage({schema:COMPUTE_SCHEMA,kind:'ack',id:current.id,seq:data.seq});
            }catch(error){settle(current,error);}
        };
        worker.onmessage=({data})=>{
            if(generation!==epoch||!worker)return;
            if(!data||data.schema!==COMPUTE_SCHEMA||typeof data.kind!=='string'){
                if(job)settle(job,computeFailure('GEOMETRIC_COMPUTE_PROTOCOL_INVALID'));else stop();return;}
            if(data.kind==='ready'||data.kind==='decision'){receive(data);return;}
            const current=job;if(!current||data.id!==current.id)return;
            if(globalThis.document?.hidden===false&&typeof globalThis.scheduler?.postTask==='function'&&typeof AbortController==='function'){
                if(!integer(data.seq,1,100000))settle(current,computeFailure('GEOMETRIC_COMPUTE_SEQUENCE_INVALID'));
                else enqueue(data,receive);
            }else receive(data);
        };
        worker.onerror=event=>{if(generation!==epoch)return;event?.preventDefault?.();
            const current=job??admission??parked;
            if(current){if(!current.posted)unavailable(current);else settle(current,computeFailure('GEOMETRIC_COMPUTE_WORKER_FAILED'));}else stop();};
        worker.onmessageerror=()=>{if(generation===epoch){const current=job??admission??parked;if(current)settle(current,computeFailure('GEOMETRIC_COMPUTE_PROTOCOL_INVALID'));else stop();}};
        if(!ready)bootTimer=setTimer(()=>{bootTimer=null;if(generation===epoch&&!ready){if(job)unavailable(job);else stop();}},BOOT_MS);
        return true;
    }
    function startInternal(kind,model,data,opts={},parent=null){
        if(job||decision||!available())return null;
        needCompute(parent?liveContext(parent)&&parent.technicalDiscard:!admission&&!artifacts.size,'GEOMETRIC_COMPUTE_RESIDENT_DECISION_REQUIRED');
        const options={steps:opts.steps??32,learningRate:opts.learningRate??.1,yieldEvery:opts.yieldEvery??4,
            sampleRound:opts.sampleRound??0,geometryHz:opts.geometryHz??60,budgetMs:opts.budgetMs??0,
            observeGeometry:typeof opts.onGeometryPhase==='function',
            preserveWindow:opts.preserveWindow??false,
            execution:opts.execution??'prepared',validationExecution:opts.validationExecution??'sequential',...(kind==='grow'?{add:opts.add??4}:{}),...(opts.scene?{scene:opts.scene}:{})};
        checkComputeRequest(kind,model,data,options);
        for(const key of ['onProgress','onScoreProgress','onGeometryPhase','shouldCancel','onCandidateReady'])
            needCompute(opts[key]===undefined||typeof opts[key]==='function','GEOMETRIC_COMPUTE_OPTIONS_INVALID');
        if(sequence>=Number.MAX_SAFE_INTEGER)throw computeFailure('GEOMETRIC_COMPUTE_SEQUENCE_EXHAUSTED');
        const residentBase=resident&&residentReady&&ready&&residentSource?.ref.generation===epoch&&sameSnapshot(model,residentSource.model)?residentSource:null,reuse=!!residentBase;
        let payload;try{payload=structuredClone({...(reuse?{}:{model}),dataset:{vocab:data.vocab,context:data.context,
            train:boundedSplit(data.train),validation:boundedSplit(data.validation),...(data.test?{test:boundedSplit(data.test)}:{})},options});}
        catch{throw computeFailure('GEOMETRIC_COMPUTE_SNAPSHOT_INVALID');}
        // Each clone owns its buffers. Count the future independent source
        // and growth-scene copies without making those copies in this task.
        const packetBuffers=inputBuffers(payload),sourceArrayBytes=bufferBytes(reuse?residentBase.buffers:inputBuffers(payload.model)),
            inputArrayBytes=bufferBytes(packetBuffers)+sourceArrayBytes+bufferBytes(inputBuffers(payload.options.scene));
        const cloneSource=()=>({source:reuse?residentBase.model:structuredClone(payload.model),growthScene:payload.options.scene?structuredClone(payload.options.scene):null});
        // The default start contract still throws source-admission failures
        // synchronously and never consumes an idle worker's lease on failure.
        const owned=cooperativePreparation?{source:reuse?residentBase.model:null,growthScene:null}:cloneSource(),
            initial=reuse?residentBase.initial:cooperativePreparation?null:C.describe(owned.source);
        // The synchronous path takes the idle lease only after admission.
        // Cooperative preparation reserves a cancellable handle first.
        if(!cooperativePreparation){clear(idleTimer);idleTimer=null;}
        let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});promise.catch(()=>{});
        const current={kind,id:++sequence,steps:options.steps,add:options.add??0,sampleRound:options.sampleRound,preserveWindow:options.preserveWindow,
            ...owned,initial,residentBase,reuse,residentMode:false,residentRef:null,archiveWitness:null,packetBuffers,parent,child:null,generation:null,closed:false,
            baseModel:null,baseInitial:null,baseBuffers:null,logicalDecision:null,logicalDecisionRequested:null,technicalDiscard:false,nextRequested:false,
            candidateNotified:false,terminalMetadata:null,onCandidateReady:opts.onCandidateReady,planning:null,planningError:null,ownedTerminal:null,parkedBuffers:null,
            sourceBuffers:reuse?residentBase.buffers:inputBuffers(owned.source),growthBuffers:inputBuffers(owned.growthScene),budgetMs:options.budgetMs,
            validationExecution:options.validationExecution,execution:options.execution,vocab:model.vocab.join('\0'),validationCount:payload.dataset.validation.count,
            validationGroups:payload.dataset.validation.groups,trainingGroups:payload.dataset.train.groups,
            began:now(),deadline:null,done:false,posted:false,terminalPending:false,eventSequence:0,resolve,reject,promise,timer:null,preparationTask:null,admissionTask:null,result:null,error:null,progress:null,
            callbacks:{onProgress:opts.onProgress,onScoreProgress:opts.onScoreProgress,onGeometryPhase:opts.onGeometryPhase},shouldCancel:opts.shouldCancel,
            packet:{schema:COMPUTE_SCHEMA,kind,id:sequence,...payload}};job=current;contexts.add(current);
        refreshRetained();
        const handle={promise,inputArrayBytes,sourceArrayBytes,get started(){return current.posted;},get settled(){return current.done;},get result(){return current.result;},
            get error(){return current.error;},get progress(){return current.progress;},
            get resident(){return current.residentMode;},get sourceReused(){return current.residentMode&&current.reuse;},
            get candidateReady(){return current.planning;},get candidateReadyError(){return current.planningError;},
            admittedDescriptionFor(model){
                const candidate=artifacts.get(current);
                if(!current.done||current.error||candidate?.current!==current||candidate.ref.generation!==epoch)return null;
                needCompute(sameSnapshot(model,candidate.model),'GEOMETRIC_COMPUTE_RESIDENT_CANDIDATE_MISMATCH');return structuredClone(candidate.initial);
            },
            accept(model){return decide(current,true,model);},discard(){return decide(current,false);},
            cancel(reason='GEOMETRIC_CANCELLED'){
                if(current.done){if(contexts.has(current)&&current.generation===epoch&&!current.logicalDecision)stop(coreFailure(reason,'Error'));}
                else settle(current,coreFailure(reason,'Error'));
            }};
        current.handle=handle;handleContext.set(handle,current);
        const armTimeout=()=>{clear(current.timer);current.deadline=current.began+(options.budgetMs>0?Math.min(MAX_JOB_MS,options.budgetMs):MAX_JOB_MS);
            const remaining=Math.max(0,current.deadline-now());
            current.timer=setTimer(()=>settle(current,computeFailure('GEOMETRIC_COMPUTE_WORKER_TIMEOUT')),remaining);};
        const begin=()=>{
            clear(idleTimer);idleTimer=null;
            if(!boot()){unavailable(current);return;}if(current.done)return;
            armTimeout();post(current);
        };
        const active=()=>{if(job!==current||current.done)return false;
            if(current.shouldCancel?.())throw coreFailure('GEOMETRIC_CANCELLED','Error');
            if(job!==current||current.done)return false;
            checkPreparationDeadline(current);return true;};
        if(cooperativePreparation&&reuse){
            // This exact source/report is already privately owned and fully
            // admitted in this worker epoch. Only fresh request snapshots
            // and an independent growth-scene comparison copy are needed.
            try{Object.assign(current,cloneSource());current.growthBuffers=inputBuffers(current.growthScene);
                if(currentArchiveWitness(current)){prepareArchiveWitness(current);refreshRetained();begin();}
                else{
                    // A fully admitted resident growth can resize its scene.
                    // Keep the worker warm, but refresh the source witness
                    // cooperatively before certifying that new topology.
                    const task=createCooperativeTask();current.preparationTask=task;armTimeout();
                    (async()=>{try{await task.yield();if(!active())return;
                        if(await captureSourceWitness(current,active))begin();
                    }catch(error){settle(current,error);}
                    finally{task.close();if(current.preparationTask===task)current.preparationTask=null;}})();
                }
            }
            catch(error){settle(current,error);}
        }else if(cooperativePreparation){
            // Snapshot ownership is established before start returns. The
            // independent clone, numerical admission and browser post clone
            // then get separate real task opportunities, never microtasks.
            const task=createCooperativeTask();current.preparationTask=task;armTimeout();
            (async()=>{
                try{
                    await task.yield();if(!active())return;
                    Object.assign(current,cloneSource());
                    current.sourceBuffers=reuse?residentBase.buffers:inputBuffers(current.source);current.growthBuffers=inputBuffers(current.growthScene);refreshRetained();
                    await task.yield();if(!active())return;
                    if(!reuse){
                        if(current.source.tensor||current.source.files?.pages.length){
                            // One cooperative full admission creates the owned
                            // source and its immutable-data witness together.
                            // Export only independent model/report copies;
                            // no synchronous second tensor/archive admission.
                            if(!await captureSourceWitness(current,active))return;
                        }else{
                            const admitted=await C.admitModelAsync(current.source,{shouldCancel:()=>!active()});if(!active())return;
                            current.source=admitted.model;current.initial=admitted.description;
                        }
                        current.sourceBuffers=inputBuffers(current.source);refreshRetained();
                    }
                    prepareArchiveWitness(current);if(!active())return;
                    await task.yield();if(!active())return;
                    begin();
                }catch(error){settle(current,error);}
                finally{task.close();if(current.preparationTask===task)current.preparationTask=null;}
            })();
        }else begin();
        return handle;
    }
    const start=(kind,model,data,opts={})=>startInternal(kind,model,data,opts,null);
    return Object.freeze({start,dispose(reason='GEOMETRIC_CANCELLED'){stop(coreFailure(reason,'Error'));},
        get retainedInputArrayBytes(){return retainedInputArrayBytes;},retainedInputArrayBytesScope,
        get available(){return available();},get busy(){return !!contexts.size||!!decision;},get ready(){return ready;}});
}

const CAUSAL_SCHEMA='gg.cloud-geometric.causal.compute.v1',CAUSAL_CAPABILITY='gg.cloud-geometric.causal.worker.v1',
    CAUSAL_NAME='gg-geometric-causal',CAUSAL_KINDS=['causal-score','causal-train','causal-grow-train','causal-generate','causal-gradient','causal-apply'],
    CAUSAL_PHASES=['EMBED','ATTENTION','FFN','OUTPUT','LOSS','BACKWARD','ACCUMULATE','DOMAIN','BALANCE','UPDATE'],
    CAUSAL_RESOURCE_SCOPE='Owned request source and returned candidate typed-array buffers; latest published register pages/cache. Excludes in-flight core model/operand/scene clones, JS/runtime/GPU.';
const CAUSAL_RESIDENT_RESOURCE_SCOPE=CAUSAL_RESOURCE_SCOPE+' Resident source-owner buffers are reported separately.';
function sameCausalResident(a,b){return exact(a,['schema','generation','sourceId','revision'])&&b
    &&a.schema===RESIDENT_SCHEMA&&a.schema===b.schema&&a.generation===b.generation&&a.sourceId===b.sourceId&&a.revision===b.revision;}
function causalError(code,beforeWork=false){const error=computeFailure(code,beforeWork);return error;}
function causalRows(rows){
    needCompute(Array.isArray(rows)&&integer(rows.length,1,32),'GEOMETRIC_CAUSAL_ROWS_INVALID');
    for(const row of rows)needCompute(exact(row,['group','input','target'])&&[...LANGUAGE_DOMAINS,'replay'].includes(row.group)
        &&typeof row.input==='string'&&row.input.length<=8192&&typeof row.target==='string'&&row.target.length>=1&&row.target.length<=256,
        'GEOMETRIC_CAUSAL_ROWS_INVALID');
}
const CAUSAL_GRADIENT_MAX_BYTES=4*1024*1024,CAUSAL_GRADIENT_BATCH_MAX_BYTES=16*1024*1024,
    CAUSAL_GRADIENT_KEYS=['example','gradients','loss','answerLoss','accuracy','group'];
function causalGradientValues(gradients,count){
    needCompute(gradients instanceof Float64Array&&gradients.buffer instanceof ArrayBuffer&&gradients.byteOffset===0
        &&gradients.buffer.byteLength===gradients.byteLength&&gradients.length===count,'GEOMETRIC_CAUSAL_GRADIENT_INVALID');
    needCompute(gradients.byteLength<=CAUSAL_GRADIENT_MAX_BYTES,'GEOMETRIC_COMPUTE_QUEUE_OVERFLOW');
    needCompute(gradients.every(Number.isFinite),'GEOMETRIC_CAUSAL_GRADIENT_INVALID');
}
function causalGradientReceipt(value,row,count){
    needCompute(exact(value,CAUSAL_GRADIENT_KEYS)&&sameSnapshot(value.example,row)&&value.group===row.group
        &&Number.isFinite(value.loss)&&value.loss>=0&&Number.isFinite(value.answerLoss)&&value.answerLoss>=0
        &&(value.accuracy===0||value.accuracy===1),'GEOMETRIC_CAUSAL_GRADIENT_INVALID');
    causalGradientValues(value.gradients,count);return value;
}
const causalReducedGradient=value=>Object.fromEntries(CAUSAL_GRADIENT_KEYS.map(key=>[key,value[key]]));
export function checkCausalComputeRequest(kind,model,data,opts){
    needCompute(CAUSAL_KINDS.includes(kind),'GEOMETRIC_CAUSAL_REQUEST_INVALID');
    if(kind==='causal-generate')needCompute(exact(data,['prompt'])&&typeof data.prompt==='string'&&data.prompt.length<=8192
        &&new TextEncoder().encode(data.prompt).length<=8192,'GEOMETRIC_CAUSAL_PROMPT_INVALID');
    else if(kind==='causal-gradient'){
        needCompute(exact(data,['example']),'GEOMETRIC_CAUSAL_REQUEST_INVALID');causalRows([data.example]);
    }else{
        needCompute(exact(data,['examples',...(kind==='causal-apply'?['shards']:[]),...(Object.hasOwn(data??{},'qualification')?['qualification']:[]),
            ...(Object.hasOwn(data??{},'validationExamples')?['validationExamples']:[])]),'GEOMETRIC_CAUSAL_REQUEST_INVALID');
        causalRows(data.examples);if(data.validationExamples!==undefined)causalRows(data.validationExamples);
        if(Object.hasOwn(data,'qualification')){
            needCompute(['causal-train','causal-grow-train'].includes(kind),'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
            CausalPolicy.checkCausalQualificationPlan(data.qualification,data.validationExamples);
            for(const rows of [data.qualification.discoveryExamples,data.qualification.retentionExamples])if(rows.length)causalRows(rows);
        }
    }
    needCompute(exact(opts,['learningRate','budgetMs','geometryHz',...(Object.hasOwn(opts??{},'gradientStrategy')?['gradientStrategy']:[]),...(Object.hasOwn(opts??{},'gradientMask')?['gradientMask']:[]),...(Object.hasOwn(opts??{},'trialSteps')?['trialSteps']:[]),...(kind==='causal-grow-train'?['growth']:[]),
        ...(kind==='causal-generate'?['maxTokens','temperature','seed']:[])])
        &&Number.isFinite(opts.learningRate)&&opts.learningRate>0&&opts.learningRate<=1
        &&Number.isFinite(opts.budgetMs)&&opts.budgetMs>=0&&opts.budgetMs<=MAX_JOB_MS
        &&integer(opts.geometryHz,1,120),'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
    if(Object.hasOwn(opts,'gradientStrategy'))needCompute(['causal-train','causal-grow-train','causal-apply'].includes(kind)
        &&['mean','domain-minnorm'].includes(opts.gradientStrategy),'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
    if(Object.hasOwn(opts,'trialSteps'))needCompute(['causal-train','causal-grow-train'].includes(kind)
        &&integer(opts.trialSteps,1,4),'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
    if(Object.hasOwn(opts,'gradientMask'))needCompute(['causal-train','causal-grow-train','causal-apply'].includes(kind)
        &&(['all','norm','norm-growth'].includes(opts.gradientMask)
            ||kind!=='causal-grow-train'&&isFactorMask(opts.gradientMask,model?.language))
        &&(opts.gradientMask!=='norm-growth'||kind==='causal-grow-train'),
        'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
    if(kind==='causal-grow-train')needCompute(exact(opts.growth,['kind','add','seed',...(Object.hasOwn(opts.growth??{},'featureRow')?['featureRow']:[])])&&['ffn','layer'].includes(opts.growth.kind)
        &&integer(opts.growth.add,1,128)&&integer(opts.growth.seed,0,0xffffffff),'GEOMETRIC_CAUSAL_GROWTH_INVALID');
    if(kind==='causal-generate')needCompute(integer(opts.maxTokens,1,128)&&Number.isFinite(opts.temperature)&&opts.temperature>=0&&opts.temperature<=4
        &&integer(opts.seed,0,0xffffffff),'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
    boundedModel(model);needCompute(!!model.language,'GEOMETRIC_CAUSAL_REQUEST_INVALID');
    if(kind==='causal-grow-train'&&Object.hasOwn(opts.growth,'featureRow'))needCompute(opts.growth.kind==='ffn'
        &&integer(opts.growth.featureRow,0,model.language.ffn-1),'GEOMETRIC_CAUSAL_GROWTH_INVALID');
    if(kind==='causal-gradient'||kind==='causal-apply'){
        const count=causalLayout(causalLanguageConfig(model.language)).parameterCount;
        needCompute(count*Float64Array.BYTES_PER_ELEMENT<=CAUSAL_GRADIENT_MAX_BYTES,'GEOMETRIC_COMPUTE_QUEUE_OVERFLOW');
        if(kind==='causal-apply'){
            needCompute(Array.isArray(data.shards)&&data.shards.length===data.examples.length,'GEOMETRIC_CAUSAL_GRADIENT_INVALID');
            let bytes=0;for(let i=0;i<data.shards.length;i++){
                causalGradientReceipt(data.shards[i],data.examples[i],count);bytes+=data.shards[i].gradients.byteLength;
                needCompute(bytes<=CAUSAL_GRADIENT_BATCH_MAX_BYTES,'GEOMETRIC_COMPUTE_QUEUE_OVERFLOW');
            }
        }
    }
    // Include the complete wire envelope in the pre-copy bound. A source near
    // the transport ceiling must not pass here and overflow after ownership.
    packetBytes({schema:CAUSAL_SCHEMA,kind,id:Number.MAX_SAFE_INTEGER,model,data,options:opts,observe:true});return true;
}
// Test the whole gradient DAG's wire capacity before starting any leaf. Empty
// owned views stand in for the gradient buffers; their exact byte count is
// added without allocating or cloning a batch on Main.
export function causalGradientTransportFits(model,examples,validationExamples,options){
    try{
        causalRows(examples);causalRows(validationExamples);
        const {gradientStrategy,gradientMask,...leafOptions}=options;
        checkCausalComputeRequest('causal-gradient',model,{example:examples[0]},leafOptions);
        const count=causalLayout(causalLanguageConfig(model.language)).parameterCount,
            gradientBytes=count*Float64Array.BYTES_PER_ELEMENT*examples.length;
        if(gradientBytes>CAUSAL_GRADIENT_BATCH_MAX_BYTES)return false;
        const shards=examples.map(example=>({example:{...example},group:example.group,gradients:new Float64Array(0),loss:0,answerLoss:0,accuracy:0})),
            overhead=packetBytes({schema:CAUSAL_SCHEMA,kind:'causal-apply',id:Number.MAX_SAFE_INTEGER,model,
                data:{examples,shards,validationExamples},options,observe:true});
        return overhead+gradientBytes<=MAX_QUEUED_BYTES;
    }catch(error){if(error.computeTransport===true)return false;throw error;}
}
function causalScore(result,rows){
    const counts=new Map();for(const row of rows)counts.set(row.group,(counts.get(row.group)??0)+1);
    needCompute(result&&Number.isFinite(result.loss)&&result.loss>=0&&Number.isFinite(result.accuracy)&&result.accuracy>=0&&result.accuracy<=1
        &&result.examples===rows.length&&exact(result.groups,[...counts.keys()]),'GEOMETRIC_CAUSAL_SCORE_INVALID');
    for(const [name,count] of counts){const metric=result.groups[name];needCompute(exact(metric,['loss','accuracy','examples'])
        &&metric.examples===count&&Number.isFinite(metric.loss)&&metric.loss>=0&&Number.isFinite(metric.accuracy)&&metric.accuracy>=0&&metric.accuracy<=1,
        'GEOMETRIC_CAUSAL_SCORE_INVALID');}
    const groups=Object.values(result.groups);
    needCompute(groups.reduce((sum,value)=>sum+value.loss,0)/groups.length===result.loss
        &&groups.reduce((sum,value)=>sum+value.accuracy,0)/groups.length===result.accuracy,'GEOMETRIC_CAUSAL_SCORE_INVALID');
}
function causalQualification(result,current){
    if(!Object.hasOwn(result,'qualification'))return;
    const plan=current.data.qualification,receipt=result.qualification;
    needCompute(plan&&exact(receipt,['schema','validationRows','anchor','discovery','retention','stoppedAt',...(plan.deferGuards?['deferGuards']:[])])
        &&receipt.schema===CausalPolicy.CAUSAL_QUALIFICATION_SCHEMA,'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
    const wide=CausalPolicy.causalQualificationScore(current.data.validationExamples,receipt.validationRows,result.validation.scope),
        sameScore=(a,b)=>a.loss===b.loss&&a.accuracy===b.accuracy&&a.examples===b.examples&&sameSnapshot(a.groups,b.groups);
    needCompute(sameScore(wide,result.validation),'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
    const admitted={anchor:null,discovery:null,retention:null};
    if(plan.deferGuards){
        const stage=CausalPolicy.causalQualificationStage(plan,result,admitted);
        needCompute(receipt.deferGuards===true&&receipt.anchor===null&&receipt.discovery===null&&receipt.retention===null
            &&receipt.stoppedAt===(stage==='ANCHOR'?'DEFERRED':stage),'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');return;
    }
    let scoreTransitions=0;
    for(const name of ['anchor','discovery','retention']){
        const stage=CausalPolicy.causalQualificationStage(plan,result,admitted),score=receipt[name];
        if(stage!==name.toUpperCase()){needCompute(score===null,'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');continue;}
        needCompute(score&&['PASS','BUDGET'].includes(score.status),'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
        if(score.status==='PASS'){
            needCompute(exact(score,['status','loss','accuracy','examples','groups','scope',...(name==='anchor'?[]:['virtualTransitions','cpuMs'])])
                &&score.scope===result.validation.scope&&(name==='anchor'||Number.isSafeInteger(score.virtualTransitions)&&score.virtualTransitions>=0
                    &&Number.isFinite(score.cpuMs)&&score.cpuMs>=0&&score.cpuMs<=MAX_JOB_MS+1000),'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
            const rows=name==='anchor'?plan.anchorIndices.map(index=>current.data.validationExamples[index]):plan[name+'Examples'];
            causalScore(score,rows);
            if(name!=='anchor')scoreTransitions+=score.virtualTransitions;
            if(name==='anchor'){
                const values=Float64Array.from(plan.anchorIndices.flatMap(index=>[receipt.validationRows[index*2],receipt.validationRows[index*2+1]]));
                needCompute(sameScore(score,CausalPolicy.causalQualificationScore(rows,values,result.validation.scope)),
                    'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
            }
        }else needCompute(exact(score,['status','loss','groups'])&&score.loss===null&&score.groups===null,'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
        admitted[name]=score;
    }
    const stoppedAt=CausalPolicy.causalQualificationStage(plan,result,admitted);
    needCompute(receipt.stoppedAt===stoppedAt&&!['ANCHOR','DISCOVERY','RETENTION'].includes(stoppedAt),
        'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
    needCompute(Number.isSafeInteger(scoreTransitions)&&scoreTransitions<=result.virtualTransitions,'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
}
function causalGrowthResult(result,current,afterParameters){
    const growth=result.growth,requested=current.options.growth;
    needCompute(exact(growth,['kind','add','seed','beforeParameters','afterParameters',...(Object.hasOwn(requested,'featureRow')?['featureRow']:[])])
        &&growth.kind===requested.kind&&growth.add===requested.add&&growth.seed===requested.seed
        &&(!Object.hasOwn(requested,'featureRow')||growth.featureRow===requested.featureRow)
        &&growth.beforeParameters===causalLayout(causalLanguageConfig(current.source.language)).parameterCount
        &&growth.afterParameters===afterParameters,'GEOMETRIC_CAUSAL_GROWTH_RESULT_INVALID');
}
function causalResources(value,resident=false){
    const gradient=Object.hasOwn(value??{},'gradientBytes');
    needCompute(exact(value,['sourceArrayBytes','candidateArrayBytes','registerBytes','registerCacheBytes','scope',...(gradient?['gradientBytes']:[]),...(resident?['residentArrayBytes']:[])])
        &&value.scope===(resident?CAUSAL_RESIDENT_RESOURCE_SCOPE:CAUSAL_RESOURCE_SCOPE),'GEOMETRIC_CAUSAL_RESOURCES_INVALID');
    let total=0;for(const key of ['sourceArrayBytes','candidateArrayBytes','registerBytes','registerCacheBytes',...(gradient?['gradientBytes']:[]),...(resident?['residentArrayBytes']:[])]){
        needCompute(Number.isSafeInteger(value[key])&&value[key]>=0&&value[key]<=MAX_QUEUED_BYTES,'GEOMETRIC_CAUSAL_RESOURCES_INVALID');total+=value[key];}
    needCompute(total<=3*MAX_QUEUED_BYTES,'GEOMETRIC_CAUSAL_RESOURCES_INVALID');return value;
}
function causalGeneration(result,options){
    needCompute(result.model===undefined&&typeof result.text==='string'&&result.tokens instanceof Uint16Array&&result.tokens.buffer instanceof ArrayBuffer
        &&result.tokens.byteOffset===0&&result.tokens.buffer.byteLength===result.tokens.byteLength&&result.tokens.length<=options.maxTokens
        &&result.generatedTokens===result.tokens.length&&result.tokens.every(value=>value<=257)&&result.text===decodeCausalTokens(result.tokens)
        &&Number.isFinite(result.cpuMs)&&result.cpuMs>=0&&result.cpuMs<=MAX_JOB_MS+1000
        &&(result.virtualTransitions===undefined&&result.status==='BUDGET'||Number.isSafeInteger(result.virtualTransitions)&&result.virtualTransitions>=0),
        'GEOMETRIC_CAUSAL_GENERATION_INVALID');
}
function causalGeometry(event,current){
    needCompute(exact(event,['source','phase','scene','time','verified','scoring','scoringLabel','hidden','updates','aiSteps','transitions','virtualTransitions',
        'registerSample','registerBytes','registerCacheBytes','observedScalars'])&&event.source==='geometric-registers'&&event.verified===true
        &&CAUSAL_PHASES.includes(event.phase)&&typeof event.scoring==='boolean'&&(event.scoringLabel===null||typeof event.scoringLabel==='string'&&event.scoringLabel.length<=80)
        &&event.time===event.scene?.time&&event.hidden===current.source.hidden&&event.updates===0,'GEOMETRIC_CAUSAL_GEOMETRY_INVALID');
    boundedScene(event.scene);needCompute(sameSnapshot(event.scene,current.source.scene),'GEOMETRIC_CAUSAL_GEOMETRY_SOURCE_INVALID');
    for(const key of ['aiSteps','transitions','virtualTransitions','registerBytes','registerCacheBytes','observedScalars'])
        needCompute(Number.isSafeInteger(event[key])&&event[key]>=0&&event[key]<=2**48-1,'GEOMETRIC_CAUSAL_GEOMETRY_INVALID');
    const writes=current.kind==='causal-train'||current.kind==='causal-grow-train'||current.kind==='causal-apply';
    needCompute(event.aiSteps>=current.source.language.steps&&event.aiSteps<=current.source.language.steps+(writes?(current.options.trialSteps??1):0)
        &&event.transitions===event.virtualTransitions&&event.registerBytes+event.registerCacheBytes<=MAX_QUEUED_BYTES,'GEOMETRIC_CAUSAL_GEOMETRY_INVALID');
    const sample=event.registerSample,count=sample?.positions?.length/3,
        full=(value,Type,length)=>value instanceof Type&&value.buffer instanceof ArrayBuffer&&value.length===length&&value.byteOffset===0&&value.buffer.byteLength===value.byteLength;
    needCompute(exact(sample,['positions','addresses','clouds','totalPoints','storedPoints'])&&integer(count,0,256)
        &&full(sample.positions,Float32Array,count*3)&&sample.positions.every(Number.isFinite)
        &&full(sample.addresses,Uint32Array,count)&&full(sample.clouds,Uint8Array,count)
        &&Number.isSafeInteger(sample.totalPoints)&&sample.totalPoints>=count&&Number.isSafeInteger(sample.storedPoints)&&sample.storedPoints>=count,
        'GEOMETRIC_CAUSAL_GEOMETRY_INVALID');
    // Work pages are initially absent and outside the entire active weight
    // page band. Their physical carrier is derived from the page address;
    // retained weights and other original matrix pages stay on fixedCloud.
    const config=causalLanguageConfig(current.source.language);
    if(current.kind==='causal-grow-train')config[current.options.growth.kind==='ffn'?'ffn':'layers']+=current.options.growth.add;
    const weights=causalLayout(config).parameterCount,start=Math.floor(2*current.source.language.offset/PAGE_BYTES),
        end=Math.floor((2*(current.source.language.offset+weights)-1)/PAGE_BYTES),
        retainedPages=new Set(current.source.tensor.memory.pages.map(page=>page.index));
    for(let i=0;i<count;i++){
        const address=sample.addresses[i],page=Math.floor(address/PAGE_BYTES);
        needCompute(address%4===0&&address+4<=current.source.tensor.memory.byteLength
            &&(!i||address>sample.addresses[i-1])&&!retainedPages.has(page)&&(page<start||page>end)
            &&sample.clouds[i]===page%9,'GEOMETRIC_CAUSAL_GEOMETRY_INVALID');
    }
    return event;
}

// One bounded request per lane. Optional residency reuses only an exact,
// independently owned admitted source in the same live worker generation.
// Every exported trial is discarded on the worker; Main alone saves/adopts.
export function createCausalComputeLane({workerFactory,now=clock,setTimer=(fn,ms)=>setTimeout(fn,ms),clearTimer=id=>clearTimeout(id),resident=false,nativeTransport}={}){
    needCompute(typeof resident==='boolean','GEOMETRIC_CAUSAL_OPTIONS_INVALID');
    needCompute(nativeTransport===undefined||nativeTransport&&typeof nativeTransport.request==='function'
        &&(nativeTransport.cancel===undefined||typeof nativeTransport.cancel==='function'),'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
    let worker=null,workerMode=null,ready=false,epoch=0,sequence=0,job=null,bootTimer=null,idleTimer=null;
    let residentSource=null,residentRef=null,residentBytes=0,residentResources=null,sourceAdmission=null;
    const browserAvailable=()=>typeof workerFactory==='function'||typeof globalThis.Worker==='function',
        nativeAvailable=()=>resident&&!!nativeTransport,available=()=>nativeAvailable()||browserAvailable();
    const backendFor=(kind,source,options={},data)=>nativeAvailable()&&supportsNativeCausalRequest(kind,source,options,data)
        ?workerMode==='native'&&worker?worker.executionBackend:'native':'worker';
    const clear=id=>{if(id!==null)clearTimer(id);};
    function releaseSourceAdmission(){const old=sourceAdmission;sourceAdmission=null;if(old)C.releaseOwnedExecution(old);}
    function executionStarted(current){return current.nativeMode
        ?current.executionStarted||job===current&&workerMode==='native'&&worker?.executionStarted===true:current.posted;}
    function stop(){++epoch;clear(bootTimer);clear(idleTimer);bootTimer=idleTimer=null;ready=false;
        releaseSourceAdmission();
        residentSource=residentRef=residentResources=null;residentBytes=0;
        const old=worker;worker=null;workerMode=null;if(old){old.onmessage=old.onerror=old.onmessageerror=null;try{old.terminate();}catch{}}}
    function finish(current,error,result){
        if(job!==current||current.done)return;current.executionStarted=executionStarted(current);job=null;current.done=true;clear(current.timer);current.timer=null;
        current.task?.close();current.task=null;current.source=current.data=current.packet=null;current.admissionOwner=null;current.bytes=0;
        if(error){current.error=error;current.admittedProof=current.admittedGradientProof=null;stop();current.reject(error);}else{current.result=result;current.resolve(result);
            clear(idleTimer);idleTimer=setTimer(()=>{idleTimer=null;if(!job)stop();},IDLE_MS);}
    }
    const live=current=>job===current&&!current.done;
    function guard(current){if(!live(current))throw coreFailure('GEOMETRIC_CANCELLED','Error');
        if(current.shouldCancel?.())throw coreFailure('GEOMETRIC_CANCELLED','Error');
        if(!live(current))throw coreFailure('GEOMETRIC_CANCELLED','Error');
        if(now()>=current.deadline)throw causalError('GEOMETRIC_CAUSAL_WORKER_TIMEOUT');}
    function post(current){
        if(!live(current)||!ready||!worker||current.posted||!current.packet)return;
        try{guard(current);worker.postMessage(current.packet);current.packet=null;current.posted=true;}
        catch(error){finish(current,error?.code?error:causalError('GEOMETRIC_CAUSAL_WORKER_UNAVAILABLE',!current.posted));}
    }
    async function terminal(current,data,generation){
        if(!live(current)||current.terminal)return;current.terminal=true;
        try{
            current.executionBackend=worker?.executionBackend??'worker';
            guard(current);packetBytes(data.result);const result=structuredClone(data.result);current.workerResources=structuredClone(causalResources(result.workerResources,current.residentMode));
            needCompute(result.workerResources.sourceArrayBytes===bufferBytes(inputBuffers(current.source))
                &&result.workerResources.candidateArrayBytes===(result.model?bufferBytes(inputBuffers(result.model)):0)
                &&(current.kind==='causal-gradient'
                    ?Object.hasOwn(result.workerResources,'gradientBytes')&&result.workerResources.gradientBytes===(result.gradients?.byteLength??0)
                    :(result.workerResources.gradientBytes??0)===0),
                'GEOMETRIC_CAUSAL_RESOURCES_INVALID');
            needCompute(['PASS','BUDGET'].includes(result.status),'GEOMETRIC_CAUSAL_RESULT_INVALID');
            needCompute(current.kind==='causal-grow-train'||!Object.hasOwn(result,'growth'),'GEOMETRIC_CAUSAL_GROWTH_RESULT_INVALID');
            if(current.kind==='causal-generate')causalGeneration(result,current.options);
            else if(result.status==='PASS'){
                needCompute(Number.isFinite(result.cpuMs)&&result.cpuMs>=0&&result.cpuMs<=MAX_JOB_MS+1000
                    &&Number.isSafeInteger(result.virtualTransitions)&&result.virtualTransitions>=0,'GEOMETRIC_CAUSAL_RESULT_INVALID');
                if(current.kind==='causal-gradient'){
                    needCompute(exact(result,['status',...CAUSAL_GRADIENT_KEYS,'virtualTransitions','cpuMs','workerResources']),
                        'GEOMETRIC_CAUSAL_GRADIENT_INVALID');
                    const receipt=causalReducedGradient(result),count=causalLayout(causalLanguageConfig(current.source.language)).parameterCount;
                    causalGradientReceipt(receipt,current.data.example,count);
                    current.admittedGradientProof={result,receipt:structuredClone(receipt),source:current.source,generation};
                }else if(current.kind==='causal-score'){needCompute(result.model===undefined,'GEOMETRIC_CAUSAL_RESULT_INVALID');causalScore(result,current.data.examples);}
                else{
                    causalScore(result.before,current.data.examples);causalScore(result.after,current.data.examples);
                    needCompute(result.updates===(current.options.trialSteps??1)&&result.examples===current.data.examples.length&&result.beforeLoss===result.before.loss&&result.afterLoss===result.after.loss
                        &&Number.isFinite(result.gradNorm)&&result.gradNorm>=0
                        &&sameSnapshot(result.groups,[...new Set(current.data.examples.map(row=>row.group))]),'GEOMETRIC_CAUSAL_RESULT_INVALID');
                    if(current.data.validationExamples){needCompute(result.validation?.status==='PASS','GEOMETRIC_CAUSAL_SCORE_INVALID');causalScore(result.validation,current.data.validationExamples);}
                    causalQualification(result,current);
                    const discarded=Object.hasOwn(result,'candidateDiscarded');
                    if(discarded)needCompute(result.candidateDiscarded===true&&current.nativeMode&&current.executionBackend==='native'&&['causal-train','causal-grow-train'].includes(current.kind)
                        &&current.data.qualification&&result.qualification&&!['QUALIFIED','DEFERRED'].includes(result.qualification.stoppedAt)&&result.model===null,
                        'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
                    const maskedGrowth=current.options.gradientMask==='norm-growth';
                    needCompute(maskedGrowth?Number.isSafeInteger(result.activatedGrowthOutputs)&&result.activatedGrowthOutputs>=0
                        :!Object.hasOwn(result,'activatedGrowthOutputs'),'GEOMETRIC_CAUSAL_GROWTH_RESULT_INVALID');
                    if(discarded&&current.kind==='causal-grow-train'){
                        const config=causalLanguageConfig(current.source.language);
                        config[current.options.growth.kind==='ffn'?'ffn':'layers']+=current.options.growth.add;
                        causalGrowthResult(result,current,causalLayout(config).parameterCount);
                    }
                    if(!discarded){const admissionOptions={growth:current.options.growth??null,trialSteps:current.options.trialSteps??1,
                        ...(isFactorMask(current.options.gradientMask,current.source.language)?{factorMask:current.options.gradientMask}:{}),
                        ...(maskedGrowth?{activatedGrowthOutputs:result.activatedGrowthOutputs}:{}),shouldCancel:()=>{guard(current);return generation!==epoch;}},
                        admitted=current.admissionOwner
                            ?await C.admitOwnedSnapshotAsync(current.admissionOwner,result.model,admissionOptions)
                            :await C.admitModelAsync(result.model,{shouldCancel:admissionOptions.shouldCancel});guard(current);
                    if(!current.admissionOwner)await C.assertCausalWorkDeltaAsync(current.source,admitted.model,admissionOptions);guard(current);
                    if(current.kind==='causal-grow-train')causalGrowthResult(result,current,admitted.description.language.parameterCount);
                    result.model=admitted.model;
                    current.admittedProof={model:structuredClone(admitted.model),description:structuredClone(admitted.description)};
                    }
                }
            }else{
                needCompute(result.model===undefined||result.model===null,'GEOMETRIC_CAUSAL_RESULT_INVALID');
                if(['causal-train','causal-grow-train','causal-apply'].includes(current.kind))
                    needCompute(result.updates===0,'GEOMETRIC_CAUSAL_RESULT_INVALID');
                if(current.kind==='causal-gradient')needCompute(result.gradients===null,'GEOMETRIC_CAUSAL_GRADIENT_INVALID');
            }
            guard(current);if(generation===epoch){
                if(current.residentMode){
                    residentSource=current.source;residentRef={...current.residentRef};residentBytes=bufferBytes(inputBuffers(residentSource));
                    residentResources={...current.workerResources,candidateArrayBytes:0,registerBytes:0,registerCacheBytes:0,
                        ...(Object.hasOwn(current.workerResources,'gradientBytes')?{gradientBytes:0}:{})};
                }
                finish(current,null,result);
            }
        }catch(error){finish(current,error);}
    }
    function boot(){
        if(worker)return true;const generation=++epoch;
        try{const makeBrowser=()=>workerFactory?workerFactory(new URL('./RelationCloudValidationWorker.js',import.meta.url),{type:'module',name:CAUSAL_NAME}):
                new Worker(new URL('./RelationCloudValidationWorker.js',import.meta.url),{type:'module',name:CAUSAL_NAME});
            workerMode=job?.nativeMode?'native':'worker';
            worker=workerMode==='native'?createNativeCausalWorker({nativeTransport,
                ...(browserAvailable()?{fallbackFactory:makeBrowser}:{}),setTimer,clearTimer}):makeBrowser();
            if(!worker||typeof worker.postMessage!=='function'||typeof worker.terminate!=='function')throw Error('WORKER_INVALID');}
        catch{worker=null;return false;}
        worker.onmessage=({data})=>{
            if(generation!==epoch||!worker)return;const current=job;
            try{
                needCompute(data?.schema===CAUSAL_SCHEMA&&typeof data.kind==='string','GEOMETRIC_CAUSAL_PROTOCOL_INVALID');
                if(data.kind==='ready'){needCompute(!ready&&exact(data,['schema','kind','capability'])&&data.capability===CAUSAL_CAPABILITY,'GEOMETRIC_CAUSAL_CAPABILITY_INVALID');
                    ready=true;clear(bootTimer);bootTimer=null;if(current)post(current);return;}
                if(!current||data.id!==current.id)return;
                if(data.kind==='result'){
                    needCompute(!current.terminal&&exact(data,['schema','kind','id','result',...(current.residentMode?['resident']:[])])
                        &&(!current.residentMode||sameCausalResident(data.resident,current.residentRef)),'GEOMETRIC_CAUSAL_PROTOCOL_INVALID');
                    packetBytes(data);terminal(current,data,generation);return;
                }
                if(data.kind==='error'){
                    needCompute(exact(data,['schema','kind','id','error','name']),'GEOMETRIC_CAUSAL_PROTOCOL_INVALID');
                    const error=coreFailure(data.error,data.name);
                    finish(current,workerMode==='native'&&worker.executionStarted===false?causalError(error.code,true):error);return;
                }
                needCompute(data.kind==='geometry'&&!current.terminal&&exact(data,['schema','kind','id','seq','event','workerResources'])
                    &&data.seq===current.geometrySequence+1&&data.seq<=MAX_QUEUED_PACKETS,'GEOMETRIC_CAUSAL_PROTOCOL_INVALID');
                current.geometrySequence=data.seq;packetBytes(data);const resources=causalResources(data.workerResources,current.residentMode),event=causalGeometry(data.event,current);
                current.workerResources=structuredClone(resources);
                needCompute(resources.sourceArrayBytes===bufferBytes(inputBuffers(current.source))&&resources.candidateArrayBytes===0
                    &&resources.registerBytes===event.registerBytes&&resources.registerCacheBytes===event.registerCacheBytes,
                    'GEOMETRIC_CAUSAL_RESOURCES_INVALID');
                guard(current);const wanted=current.shouldPublishGeometry?current.shouldPublishGeometry():true;
                needCompute(typeof wanted==='boolean','GEOMETRIC_CAUSAL_GEOMETRY_GATE_INVALID');guard(current);
                // Worker-observed preview only. Full canonical candidate
                // admission occurs above; this is not a second physics proof.
                if(wanted)current.onGeometryPhase?.({...event,workerResources:resources,verificationScope:'Worker-observed register snapshot; source pose/type/range checked on Main.'});
                guard(current);worker.postMessage({schema:CAUSAL_SCHEMA,kind:'ack',id:current.id,seq:data.seq});
            }catch(error){if(current)finish(current,error);else stop();}
        };
        worker.onerror=event=>{event?.preventDefault?.();if(generation!==epoch)return;
            if(job)finish(job,causalError('GEOMETRIC_CAUSAL_WORKER_UNAVAILABLE',!job.posted
                ||workerMode==='native'&&worker?.executionStarted===false));else stop();};
        worker.onmessageerror=()=>{if(generation===epoch){if(job)finish(job,causalError('GEOMETRIC_CAUSAL_PROTOCOL_INVALID'));else stop();}};
        // The installed compiler is started off the GUI once on a cold host.
        // Its startup shares the original job deadline; numerical work never
        // receives an extra budget because a native executor was selected.
        const bootMs=workerMode==='native'?Math.max(1,Math.min(11000,(job?.deadline??now()+BOOT_MS)-now())):BOOT_MS;
        bootTimer=setTimer(()=>{if(generation===epoch&&!ready){if(job)finish(job,causalError('GEOMETRIC_CAUSAL_WORKER_UNAVAILABLE',!job.posted));else stop();}},bootMs);
        return true;
    }
    function start(kind,source,data,opts={}){
        if(job||!available())return null;
        const callbackKeys=['shouldCancel','onGeometryPhase','shouldPublishGeometry'];
        needCompute(Object.keys(opts).every(key=>['learningRate','budgetMs','geometryHz','gradientStrategy','gradientMask','trialSteps','growth','maxTokens','temperature','seed',...callbackKeys].includes(key)),'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
        for(const key of callbackKeys)needCompute(opts[key]===undefined||typeof opts[key]==='function','GEOMETRIC_CAUSAL_OPTIONS_INVALID');
        needCompute(opts.growth===undefined||kind==='causal-grow-train','GEOMETRIC_CAUSAL_OPTIONS_INVALID');
        needCompute(kind==='causal-generate'||['maxTokens','temperature','seed'].every(key=>opts[key]===undefined),'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
        needCompute(opts.gradientStrategy===undefined||['causal-train','causal-grow-train','causal-apply'].includes(kind),'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
        needCompute(!Object.hasOwn(opts,'trialSteps')||['causal-train','causal-grow-train'].includes(kind),'GEOMETRIC_CAUSAL_OPTIONS_INVALID');
        const options={learningRate:opts.learningRate??.1,budgetMs:opts.budgetMs??MAX_JOB_MS,geometryHz:opts.geometryHz??60,
            ...(opts.gradientStrategy===undefined?{}:{gradientStrategy:opts.gradientStrategy}),
            ...(opts.gradientMask===undefined?{}:{gradientMask:opts.gradientMask}),
            ...(Object.hasOwn(opts,'trialSteps')?{trialSteps:opts.trialSteps}:{}),
            ...(kind==='causal-grow-train'?{growth:opts.growth}:{}),
            ...(kind==='causal-generate'?{maxTokens:opts.maxTokens??32,temperature:opts.temperature??0,seed:opts.seed??1}:{})};
        // Bound transport before copying any model arrays. These two limits
        // permit an inline retry only before dispatch; inline Core admission
        // still decides whether that larger/different machine is executable.
        try{checkCausalComputeRequest(kind,source,data,options);}
        catch(error){if(['GEOMETRIC_COMPUTE_QUEUE_OVERFLOW','GEOMETRIC_COMPUTE_REQUEST_INVALID'].includes(error?.code))error.computeBeforeWork=true;throw error;}
        const desiredMode=nativeAvailable()&&supportsNativeCausalRequest(kind,source,options,data)?'native':'worker';
        if(desiredMode==='worker'&&!browserAvailable())return null;
        if(worker&&workerMode!==desiredMode)stop();
        const reuse=resident&&!!worker&&residentRef?.generation===epoch&&sameSnapshot(residentSource,source),
            payload=structuredClone({model:reuse?null:source,data,options});
        if(reuse)payload.model=residentSource;
        checkCausalComputeRequest(kind,payload.model,payload.data,payload.options);
        needCompute(sequence<Number.MAX_SAFE_INTEGER,'GEOMETRIC_CAUSAL_SEQUENCE_EXHAUSTED');clear(idleTimer);idleTimer=null;
        let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});promise.catch(()=>{});
        const bytes=bufferBytes(inputBuffers(payload)),current={id:++sequence,kind,source:payload.model,data:payload.data,options:payload.options,
            shouldCancel:opts.shouldCancel,onGeometryPhase:opts.onGeometryPhase,shouldPublishGeometry:opts.shouldPublishGeometry,
            promise,resolve,reject,done:false,posted:false,terminal:false,result:null,error:null,packet:null,task:null,bytes,
            geometrySequence:0,timer:null,workerResources:null,admittedProof:null,admittedGradientProof:null,
            residentMode:resident,residentRef:null,reuse,admissionOwner:null,executionBackend:desiredMode,
            nativeMode:desiredMode==='native',executionStarted:false,deadline:now()+(options.budgetMs||MAX_JOB_MS)};job=current;
        const handle=Object.freeze({promise,inputArrayBytes:bytes,get started(){return executionStarted(current);},get settled(){return current.done;},get done(){return current.done;},
            get resident(){return current.residentMode;},get sourceReused(){return current.reuse;},
            get executionBackend(){return current.executionBackend;},
            get workerResources(){return current.workerResources?structuredClone(current.workerResources):null;},
            admittedDescriptionFor(model){const proof=current.admittedProof;if(!current.done||current.error||!proof||!sameSnapshot(proof.model,model))return null;
                current.admittedProof=null;return structuredClone(proof.description);},
            admittedGradientFor(result,source){const proof=current.admittedGradientProof;
                if(!current.done||current.error||!proof||proof.generation!==epoch||proof.result!==result||current.result!==result
                    ||!sameSnapshot(proof.source,source)||!sameSnapshot(proof.receipt,causalReducedGradient(result)))return null;
                // This receipt was privately cloned at terminal admission and
                // has never escaped. Hand over that owned copy once; the
                // public result remains independent without a third clone.
                current.admittedGradientProof=null;return proof.receipt;},
            get result(){return current.result;},get error(){return current.error;},cancel(reason='GEOMETRIC_CANCELLED'){finish(current,coreFailure(reason,'Error'));}});
        current.timer=setTimer(()=>finish(current,causalError('GEOMETRIC_CAUSAL_WORKER_TIMEOUT',!executionStarted(current))),options.budgetMs||MAX_JOB_MS);
        const task=createCooperativeTask();current.task=task;
        (async()=>{try{
            await task.yield();guard(current);
            if(resident){
                if(!reuse||!sourceAdmission){
                    releaseSourceAdmission();const fresh=await C.createOwnedCausalExecutionAsync(current.source,{shouldCancel:()=>{guard(current);return false;}});
                    try{guard(current);current.source=C.snapshotOwnedExecution(fresh);guard(current);sourceAdmission=fresh;}
                    catch(error){C.releaseOwnedExecution(fresh);throw error;}
                }
                current.admissionOwner=sourceAdmission;guard(current);
            }else if(!reuse)current.source=await C.cloneModelAsync(current.source,{shouldCancel:()=>{guard(current);return false;}});
            guard(current);
            current.bytes=bufferBytes(inputBuffers({model:current.source,data:current.data}));
            guard(current);if(!boot()){finish(current,causalError('GEOMETRIC_CAUSAL_WORKER_UNAVAILABLE',true));return;}
            if(resident)current.residentRef=reuse?{...residentRef}:{schema:RESIDENT_SCHEMA,generation:epoch,sourceId:current.id,revision:0};
            current.packet={schema:CAUSAL_SCHEMA,kind,id:current.id,model:reuse?null:current.source,data:current.data,options:current.options,observe:!!current.onGeometryPhase,
                ...(resident?{resident:current.residentRef,residentSeed:!reuse}:{})};
            packetBytes(current.packet);guard(current);post(current);
        }catch(error){finish(current,error);}finally{task.close();if(current.task===task)current.task=null;}})();
        return handle;
    }
    return Object.freeze({start,dispose(reason='GEOMETRIC_CANCELLED'){if(job)finish(job,coreFailure(reason,'Error'));else stop();},
        get available(){return available();},get busy(){return !!job;},get ready(){return ready;},
        backendFor,
        get backend(){return worker?.executionBackend??(worker?'worker':nativeAvailable()?'native':'worker');},
        get retainedInputArrayBytes(){return (job?.bytes??0)+(job?.source===residentSource?0:residentBytes)
            +(sourceAdmission?C.ownedExecutionArrayBytes(sourceAdmission):0)+(worker?.retainedInputArrayBytes??0);},
        get workerResources(){const resources=job?.workerResources??residentResources;return resources?structuredClone(resources):null;},
        retainedInputArrayBytesScope:'Parent-owned resident source, opaque source-admission witness, native adapter source and in-flight request typed-array buffers, deduplicated when shared; returned models belong to the caller.'});
}
