/* One coordinate-authoritative learner. Temporary gradients and decoded words
 * belong to a bounded core call; only the seven scene arrays are retained and
 * checkpointed with the bounded rehearsal session. */
import * as G from './RelationCloudGeometricComputer.js';
import {createLabStudio} from './RelationCloudLabStudio.js';
import {createContextWorkbench} from './RelationCloudContextWorkbench.js';
import * as FactorizedTensor from './RelationCloudFactorizedGeometry.js';
import {factorComponentCount} from './RelationCloudCausalLanguage.js';
import * as O from './RelationCloudOmni.js';
import * as P from './RelationCloudTrainingPolicy.js';
import {packModel,unpackModel} from './RelationCloudModelCodec.js';
import {createComputeLane,createCausalComputeLane,createValidationLane,causalGradientTransportFits} from './RelationCloudValidationClient.js';
import {createCooperativeTask} from './RelationCloudPagedGeometry.js';
import {createDoomPolicy} from './RelationCloudDoomPolicy.js';

const SLOT='geometric-checkpoint',MAX_PENDING=16,MAX_PENDING_BYTES=8192,MAX_HIDDEN=128,MAX_EXAMPLES=64,TARGET_CONTEXT=16;
const PRIMARY_TRIGGER=.90,PRIMARY_TARGET=.75,MAX_PRIMARY_POINTS=8192;
const RETENTION_ABSOLUTE=.05,RETENTION_RELATIVE=.10;
const MAX_CAUSAL_LANES=9,CAUSAL_STAGGER_MS=7,MAX_GRADIENT_PACKET_BYTES=4*1024*1024;
// Every gradient worker owns a complete source snapshot and its register
// arena. Bound simultaneous leaves; more logical shards still replenish the
// same lanes immediately instead of multiplying snapshots across nine cores.
const MAX_GRADIENT_WORKERS=2;
const MAX_GRADIENT_COPY_BYTES=4*1024*1024;
const DEFAULT_PROGRAM='00100093 00d00113 00000513 10000193\n00150533 00a1a023 0001a203 00108093\nfe20c8e3 00100073';
const utf8=new TextEncoder(),need=(ok,code)=>{if(!ok)throw new Error(code);};
const bytes=n=>n>=1048576?(n/1048576).toFixed(2)+' MiB':n>=1024?(n/1024).toFixed(1)+' KiB':n+' B';
const finite=n=>Number.isFinite(n)?n.toFixed(4):'—';
const factCount=new Intl.NumberFormat('sv-SE');
const copyGroups=value=>value?Object.fromEntries(Object.entries(value).map(([name,group])=>[name,{...group}])):null;
const copyRetention=value=>value?{...value,groups:copyGroups(value.groups),rejected:[...value.rejected]}:null;
const copyReceipt=value=>value?{...value,...('retention' in value?{retention:copyRetention(value.retention)}:{}),
    ...('groupedMetrics' in value?{groupedMetrics:copyGroups(value.groupedMetrics)}:{}),...('timings' in value?{timings:value.timings?{...value.timings}:null}:{})}:null;
const domainName=name=>({language:'språk',arithmetic:'aritmetik',logic:'logik',geometry:'geometri',science:'vetenskap',state:'tillstånd',replay:'eget material'}[name]??name);
// Used only for privately owned bounded plans/inputs. Exact values, rather
// than a lossy hash, bind a deterministic dataset to the final learning policy.
function sameLearningPlan(a,b){
    if(a===b)return true;
    if(!a||!b||typeof a!=='object'||typeof b!=='object')return false;
    if(ArrayBuffer.isView(a)||ArrayBuffer.isView(b))return a.constructor===b.constructor&&a.length===b.length&&a.every((value,i)=>value===b[i]);
    if(Array.isArray(a)!==Array.isArray(b))return false;
    const keys=Object.keys(a);return keys.length===Object.keys(b).length&&keys.every(key=>Object.hasOwn(b,key)&&sameLearningPlan(a[key],b[key]));
}

// The same fixed validation examples guard each old domain. A small absolute
// allowance avoids making near-zero losses brittle; ten percent limits larger
// losses. A total gain cannot buy a large regression in a familiar domain.
function retention(before,after,groups,anchors){
    const result={accepted:true,toleranceAbsolute:RETENTION_ABSOLUTE,toleranceRelative:RETENTION_RELATIVE,groups:{},rejected:[]};
    for(const name of new Set(groups??[])){
        const old=before?.groupedMetrics?.[name],next=after?.groupedMetrics?.[name],
            valid=old?.examples>0&&next?.examples===old.examples&&Number.isFinite(old.loss)&&Number.isFinite(next.loss),
            allowance=valid?Math.max(RETENTION_ABSOLUTE,old.loss*RETENTION_RELATIVE):null,
            anchor=anchors?.[name],anchorAllowance=Number.isFinite(anchor)?Math.max(RETENTION_ABSOLUTE,anchor*RETENTION_RELATIVE):null,
            accepted=valid&&next.loss<=old.loss+allowance&&Number.isFinite(anchor)&&next.loss<=anchor+anchorAllowance;
        result.groups[name]={beforeLoss:old?.loss??null,afterLoss:next?.loss??null,examples:old?.examples??0,allowance,
            anchorLoss:anchor??null,anchorAllowance,accepted};
        if(!accepted)result.rejected.push(name);
    }
    result.accepted=result.rejected.length===0;return result;
}
// Every area has a fixed best-loss anchor. A small explicit allowance permits
// conflicting batch gradients, but cannot accumulate across steps/restarts.
// Factor training additionally protects every CURRENT area from regression.
// Historical anchors retain their allowance: earlier dense checkpoints may
// legitimately sit above a past per-area best and must not be frozen by it.
export const causalKnowledgeRetention=P.causalKnowledgeRetention;

// An invalid control is not a replacement the machine can keep. A qualified
// growth trial must then beat the retained head, rather than that rejected run.
export function causalGrowthHasAdvantage(beforeLoss,controlLoss,controlQualified,candidateLoss){
    need(typeof controlQualified==='boolean'&&[beforeLoss,controlLoss,candidateLoss].every(n=>Number.isFinite(n)&&n>=0),
        'GEOMETRIC_KNOWLEDGE_COMPARISON_INVALID');
    return candidateLoss+1e-8<(controlQualified?controlLoss:beforeLoss);
}

export function createGeometricWorkbench(hooks){
    const $=id=>document.getElementById(id),put=(id,value)=>{const el=$(id),text=String(value);if(el&&el.textContent!==text)el.textContent=text;};
    const clock=hooks.now??(()=>performance.now()),timer=hooks.setTimer??((fn,ms)=>setTimeout(fn,ms)),untimer=hooks.clearTimer??(id=>clearTimeout(id));
    let visible=false,running=false,generation=0,model=null,session=O.initSession(),resumed=false,preparing=null;
    let uncertain=false,lastFile=null,receipt=null,service=null,pending=[],storageAbort=null,storageWrite=false;
    let coastPending=null,motionPending=null;
    // The desktop admits every available source. Headless callers can supply
    // a subset for a controlled comparison without manufacturing DOM controls.
    const sources=hooks.trainingSources??{qwen4:true,chatgpt:true,hyperspace:true};
    const viewPractice={checked:true};
    const ready=()=>visible&&resumed&&!uncertain&&hooks.isActive();
    const studio=createLabStudio({head:()=>model,enabled:()=>viewPractice,fileSize:()=>lastFile?.bytes??0,active:ready,
        onFocus:info=>{
            put('geom-focus',info.failed?'Kontrollen misslyckades':info.checking?'Kontrollerar…':
                info.ready?info.parts+' delar · '+(info.checkpoint?'inkl. sparad GG':'arbetsminne'):'Väntar');
            const t=info.teachers;
            if(t)put('geom-student-sources',[
                'Qwen3 · '+t.qwen3+'/50 godkända svar',
                'Qwen4 · '+t.qwen4+' övningar',
                'ChatGPT · '+t.chatgpt+' övningar',
                'Qwen3-235B och DeepSeek R1 · '+factCount.format(t.deepseek+t.qwen235+t.shared)+' räkneexempel',
                'Gemensamma exempel räknas en gång.'
            ].join('\n'));
        },
        live:text=>put('geom-lab-live',text),progress:text=>put('geom-lab-status',text)});
    // The policy is a bounded part of the student's checkpoint. Stage
    // successive improvements in RAM and acknowledge them through the
    // existing single writer. A failed save never changes live answers.
    let rsiPending=null,rates=P.liveRates(),rsi={attempts:0,accepted:0},rsiPasses=0,lastRSISave=0;
    function rsiStatus(){
        return {...rsi,saved:session.rsi?.[1]??0,pending:!!rsiPending,rates:rates.stats()};
    }
    function resetRSI(){
        rsiPending=null;rsi={attempts:0,accepted:0};rsiPasses=lastRSISave=0;rates=P.liveRates();
    }
    function improveStudent(){
        const trial=studio.improve(rsiPending??session.rsi,rsi.attempts);
        if(!trial)return;
        const {next,before,loss,correct,total,step}=trial;
        rsi.initial??=before;rsi.initialCorrect??=trial.previousCorrect;rsi.attempts++;
        if(next&&!O.withRSI(session,next)){rsi.state='Minnet fullt';return;}
        if(next){rsiPending=next;rsi.accepted++;}
        Object.assign(rsi,{loss,correct,total,step,state:next?'Förbättrad':'Oförändrad'});
    }
    const textMemory=createContextWorkbench({
        labCommand:studio.command,labStop:studio.stop,labObserve:studio.observe,
        motionPolicy:()=>motionPending??session.motion,
        retainMotion:policy=>{
            if(!resumed||uncertain||liveControl?.stopRequested||!O.withMotion(session,policy))return false;
            motionPending=policy;
            return true;
        },
        coastPolicy:()=>coastPending??session.coast,
        retainCoast:policy=>{
            if(!resumed||uncertain||liveControl?.stopRequested||!O.withCoast(session,policy))return false;
            coastPending=policy;
            return true;
        },
        ready,
        corpus:split=>O.languageCorpus(session,{split}),
        learn:value=>addMaterial(value,true),
        readSource:slot=>hooks.storage('aquarius-source',slot),
        previewAquarius:hooks.previewAquarius,
        hud:hooks.hud,caption:hooks.caption,fireState:hooks.fireState,hasPreview:hooks.hasPreview,environment:hooks.environment,clearPreview:hooks.clearPreview,
        snapshot:(check,poseOnly)=>G.contextSnapshot(model,check,poseOnly)
    });
    hooks.bindFire?.(play=>textMemory?.fireCommand(play),(...args)=>textMemory?.cameraInput(...args));
    let describedModel=null,describedNumbers=null;
    // Reports belong to exact private, admitted snapshots. They are display
    // data only; execution and exported mutable models retain full checks.
    const admittedDescriptions=new WeakMap();
    let programRunning=false,programDirty=false;
    let guestAsset=null,guestKernel=null,guestInputs=[],guestFrame=null,guestConsole='',guestExecution=null,closingGuest=null;
    let guestRateSamples=[],guestTicSamples=[],doomClockMode='realtime',doomClockRevision=0,lastGuestExecution=null;
    let doomPolicy=null,doomLearning='';
    let doomTrainAttempt=0;
    const doomLearningStats={attempts:0,fitRejected:0,symbolRejected:0,languageRejected:0,qualified:0,retained:0,running:false,ready:false,last:null};
    const learningTotals={primary:0,causal:0,game:0};
    // One machine lifetime spans its existing learner/program operations.
    // A single desired guest state coalesces live commands; it never owns a
    // second model, writer or background service.
    let liveControl=null,liveExecution=null;
    const computeLane=createComputeLane({workerFactory:hooks.computeWorkerFactory,cooperativePreparation:!hooks.now,resident:!hooks.now});
    const computeResults=new WeakMap();let computeJob=null;
    const sharedScoreLane=createValidationLane();let sharedScoreJob=null;
    async function scoreSharedPrimary(source,data,opts){
        const began=clock(),remaining=()=>Math.max(.001,opts.budgetMs-(clock()-began));
        need(!opts.shouldCancel?.(),'GEOMETRIC_CANCELLED');
        const job=sharedScoreLane.start(source,data,{budgetMs:remaining(),scoreTerms:true,onProgress:()=>{
            if(opts.shouldCancel?.())sharedScoreJob?.cancel('GEOMETRIC_CANCELLED');
        }});
        if(!job)return G.evaluateAsync(source,data,opts);
        sharedScoreJob=job;
        try{
            const result=await job.promise;need(!opts.shouldCancel?.(),'GEOMETRIC_CANCELLED');
            if(result.status!=='PASS')return result;
            // The score transport verifies each term and its total. Derive
            // domain metrics ourselves from the exact owned panel; aggregate
            // worker group claims cannot authorize a shared-weight update.
            need(Array.isArray(data.groups)&&data.groups.length===data.count,'GEOMETRIC_SHARED_SCORE_GROUPS_INVALID');
            const groupedMetrics={};
            for(let i=0;i<data.count;i++){
                const name=data.groups[i],group=groupedMetrics[name]??={examples:0,loss:0,accuracy:0};
                group.examples++;group.loss+=result.lossTerms[i];group.accuracy+=result.correctTerms[i];
            }
            for(const group of Object.values(groupedMetrics)){group.loss/=group.examples;group.accuracy/=group.examples;}
            return {...result,groupedMetrics};
        }
        catch(error){
            if(error.message==='GEOMETRIC_VALIDATION_WORKER_UNAVAILABLE'&&!opts.shouldCancel?.())return G.evaluateAsync(source,data,{...opts,budgetMs:remaining()});
            if(error.message==='GEOMETRIC_VALIDATION_WORKER_TIMEOUT'&&!opts.shouldCancel?.())
                return {status:'BUDGET',metricsComplete:false,loss:null,accuracy:null,examples:0,totalExamples:data.count};
            throw error;
        }finally{if(sharedScoreJob===job)sharedScoreJob=null;}
    }
    need(hooks.causalWorkerLimit===undefined||Number.isInteger(hooks.causalWorkerLimit)&&hooks.causalWorkerLimit>=1
        &&hooks.causalWorkerLimit<=MAX_CAUSAL_LANES,'GEOMETRIC_CAUSAL_LIMIT_INVALID');
    const causalLanes=Array.from({length:MAX_CAUSAL_LANES},(_,index)=>createCausalComputeLane({
        resident:hooks.causalResident??(!hooks.now&&!hooks.causalWorkerFactory),
        ...(hooks.nativeTransport?{nativeTransport:hooks.nativeTransport}:{}),
        ...(hooks.causalWorkerFactory?{workerFactory:()=>hooks.causalWorkerFactory(index)}:{})})),causalJobs=new Set();
    const causalDelays=new Set();let causalCandidateBytes=0,causalGradientBytes=0,causalGradientOwner=null,causalPipelineUnavailable=false;
    let causalBaseline=null,causalDatasetPrefetch=null;
    let causalSchedule=null;
    // Keep only small timing summaries, never models, gradients or inputs.
    const routeHistory=new Map();
    let recoveryHead=null,recoveryRevision=-1,recoveryState=P.initialCausalRecovery();
    const causalLimit=()=>hooks.causalWorkerFactory?(hooks.causalWorkerLimit??2):!hooks.now&&(typeof globalThis.Worker==='function'||hooks.nativeTransport)
        ?Math.max(1,Math.min(MAX_CAUSAL_LANES,(globalThis.navigator?.hardwareConcurrency??3)-2)):0;
    function causalResources(){
        let parentBytes=0,workerBytes=0,activeWorkers=0;
        for(const lane of causalLanes){parentBytes+=lane.retainedInputArrayBytes??0;const r=lane.workerResources;
            if(r)workerBytes+=(r.sourceArrayBytes??0)+(r.residentArrayBytes??0)+(r.candidateArrayBytes??0)+(r.registerBytes??0)+(r.registerCacheBytes??0)+(r.gradientBytes??0);}
        for(const job of causalJobs)if(job.started&&!job.done)activeWorkers++;
        return {parentBytes:parentBytes+causalGradientBytes,workerBytes,activeWorkers};
    }
    function stopCausal(reason='GEOMETRIC_CANCELLED',dispose=false){
        sharedScoreJob?.cancel(reason);if(dispose)sharedScoreLane.dispose(reason);
        for(const cancel of [...causalDelays])cancel();
        if(causalDatasetPrefetch)causalDatasetPrefetch.cancelled=true;
        for(const job of causalJobs)job.cancel(reason);
        if(dispose)for(const lane of causalLanes)lane.dispose(reason);
    }
    function causalDelay(ms,token,wanted){
        active(token);need(wanted(),'GEOMETRIC_CANCELLED');if(ms<=0)return Promise.resolve();
        return new Promise((resolve,reject)=>{
            let handle=null,done=false;
            const finish=cancelled=>{if(done)return;done=true;untimer(handle);causalDelays.delete(cancel);
                if(cancelled||token!==generation||!wanted())reject(new Error('GEOMETRIC_CANCELLED'));else resolve();};
            const cancel=()=>finish(true);cancel.token=token;causalDelays.add(cancel);handle=timer(()=>finish(false),ms);
        });
    }
    function rememberCausalBaseline(head,examples,score,anchorExamples,anchorScore,discoveryExamples=[],discoveryScore=null,retentionExamples=[],retentionScore=null){
        if(score?.status!=='PASS'||anchorScore?.status!=='PASS'||discoveryExamples.length&&discoveryScore?.status!=='PASS'
            ||retentionExamples.length&&retentionScore?.status!=='PASS')return;
        causalBaseline={head,revision:session.revision,context:head.language.context,examples:structuredClone(examples),
            score:{status:'PASS',loss:score.loss,accuracy:score.accuracy,examples:score.examples,
                groups:copyGroups(score.groups),scope:score.scope},anchorExamples:structuredClone(anchorExamples),
            anchorScore:{status:'PASS',loss:anchorScore.loss,accuracy:anchorScore.accuracy,examples:anchorScore.examples,
                groups:copyGroups(anchorScore.groups),scope:anchorScore.scope},discoveryExamples:structuredClone(discoveryExamples),
            discoveryScore:discoveryScore?{status:'PASS',loss:discoveryScore.loss,accuracy:discoveryScore.accuracy,examples:discoveryScore.examples,
                groups:copyGroups(discoveryScore.groups),scope:discoveryScore.scope}:null,retentionExamples:structuredClone(retentionExamples),
            retentionScore:retentionScore?{status:'PASS',loss:retentionScore.loss,accuracy:retentionScore.accuracy,examples:retentionScore.examples,
                groups:copyGroups(retentionScore.groups),scope:retentionScore.scope}:null};
    }
    function reusableCausalBaseline(head,examples,anchorExamples,discoveryExamples=[],retentionExamples=[]){
        const cached=causalBaseline;
        if(!cached||cached.head!==head||cached.revision!==session.revision||cached.context!==head.language.context
            ||!sameLearningPlan(cached.examples,examples)||!sameLearningPlan(cached.anchorExamples,anchorExamples)
            ||!sameLearningPlan(cached.discoveryExamples,discoveryExamples)||!sameLearningPlan(cached.retentionExamples,retentionExamples))return null;
        return {wide:{...cached.score,groups:copyGroups(cached.score.groups),virtualTransitions:0,cpuMs:0},
            anchor:{...cached.anchorScore,groups:copyGroups(cached.anchorScore.groups),virtualTransitions:0,cpuMs:0},
            discovery:cached.discoveryScore?{...cached.discoveryScore,groups:copyGroups(cached.discoveryScore.groups),virtualTransitions:0,cpuMs:0}:null,
            retention:cached.retentionScore?{...cached.retentionScore,groups:copyGroups(cached.retentionScore.groups),virtualTransitions:0,cpuMs:0}:null};
    }
    async function releaseCausalPrefetch(token=null){
        const work=causalDatasetPrefetch;if(work&&token!==null&&work.token!==token)return;
        causalDatasetPrefetch=null;
        if(work){work.cancelled=true;await work.promise.catch(()=>null);}
    }
    function prefetchCausalDataset(round,context,token,wanted,examplesPerDomain=1,trainingSelection='sequential',progressiveStage=0,qwen4,chatgpt=false){
        if(causalDatasetPrefetch||!wanted())return;
        const snapshot=O.cloneSession(session),task=createCooperativeTask(),
            work={round,context,examplesPerDomain,trainingSelection,progressiveStage,qwen4,chatgpt,validationPerDomain:4,anchorValidation:true,token,session:snapshot,cancelled:false,promise:null};
        causalDatasetPrefetch=work;
        work.promise=O.causalKnowledgeDatasetAsync(snapshot,{round,context,examplesPerDomain,trainingSelection,progressiveStage,qwen4,chatgpt,validationPerDomain:4,anchorValidation:true},{yieldControl:()=>task.yield(),
            isCancelled:()=>work.cancelled||token!==generation||!visible||!hooks.isActive()||!wanted()
                ||session.revision!==snapshot.revision}).finally(()=>task.close());
        work.promise.catch(()=>{});
    }
    function arrayBytes(value,buffers=new Set()){
        if(ArrayBuffer.isView(value)){if(buffers.has(value.buffer))return 0;buffers.add(value.buffer);return value.buffer.byteLength;}
        if(value&&typeof value==='object')return Object.values(value).reduce((sum,next)=>sum+arrayBytes(next,buffers),0);return 0;
    }
    function causalWork(index,kind,source,data,options,token,ownedJobs=null,measurement=null){
        active(token);const began=clock();
        const inline=async()=>{
            if(measurement){measurement.executionLane='inline';measurement.executionStarted=true;}
            if(service)service.executionLane=causalJobs.size?'worker+inline':'inline';
            const budgetMs=options.budgetMs?Math.max(.001,options.budgetMs-(clock()-began)):0,opts={...options,budgetMs};
            if(kind==='causal-score')return G.scoreCausalKnowledgeAsync(source,data.examples,opts);
            if(kind==='causal-gradient')return G.gradientCausalKnowledgeAsync(source,data.example,opts);
            if(kind==='causal-apply')return G.applyCausalKnowledgeGradientsAsync(source,data.examples,data.shards,
                {...opts,validationExamples:data.validationExamples});
            if(kind==='causal-generate')return G.generateCausalLanguageAsync(source,data.prompt,opts);
            if(kind==='causal-grow-train'){
                const grown=await G.growCausalLanguageAsync(source,options.growth,opts);active(token);
                if(grown.status!=='PASS')return grown;
                const result=await G.trainCausalKnowledgeAsync(grown.model,data.examples,{...opts,validationExamples:data.validationExamples,
                    ...(opts.gradientMask==='norm-growth'?{growthBase:{ffn:source.language.ffn,layers:source.language.layers}}:{}),
                    budgetMs:options.budgetMs?Math.max(.001,options.budgetMs-(clock()-began)):0});
                return {...result,growthBeforeParameters:grown.beforeParameters,growthAfterParameters:grown.afterParameters};
            }
            return G.trainCausalKnowledgeAsync(source,data.examples,{...opts,validationExamples:data.validationExamples});
        };
        let job=null;
        try{job=index<causalLimit()?causalLanes[index].start(kind,source,data,{...options,
            ...(options.onGeometryPhase?{onGeometryPhase:event=>options.onGeometryPhase({...event,workerObserved:true})}:{})}):null;}
        catch(error){if(error.computeBeforeWork!==true)throw error;}
        if(!job){const promise=inline();promise.catch(()=>{});return promise;}
        if(measurement)measurement.executionLane='worker';
        causalJobs.add(job);ownedJobs?.add(job);if(service)service.executionLane='workers';
        const promise=(async()=>{
            try{const result=await job.promise;active(token);need(!options.shouldCancel?.(),'GEOMETRIC_CANCELLED');
                if(measurement)measurement.executionLane=job.executionBackend==='native'?'native':'worker';
                if(kind==='causal-gradient'&&result.status==='PASS'){
                    const gradient=job.admittedGradientFor?.(result,source);
                    need(gradient,'GEOMETRIC_CAUSAL_GRADIENT_UNVERIFIED');
                    if(measurement)measurement.gradient=gradient;
                }
                const description=result.model?job.admittedDescriptionFor?.(result.model):null;
                if(description)admittedDescriptions.set(result.model,description);
                if(result.model)causalCandidateBytes+=arrayBytes(result.model);
                return result;
            }catch(error){
                active(token);
                // The caller's trial deadline includes preparation and delivery.
                // Never restart expired work on the interaction thread.
                if(error.message==='GEOMETRIC_CAUSAL_WORKER_TIMEOUT'){
                    // A read-only answer or a guard panel can expire outside
                    // a language trial. A missing verdict can never pass the
                    // retention gate. Mutating trials own their own cleanup.
                    if(!ownedJobs&&(kind==='causal-score'||kind==='causal-generate'))
                        return {status:'BUDGET',timeout:true};
                    throw error;
                }
                if(error.computeBeforeWork===true&&!job.started)return inline();throw error;
            }finally{if(measurement)measurement.executionStarted=measurement.executionStarted===true||job.started===true;
                causalJobs.delete(job);ownedJobs?.delete(job);if(token===generation)show();}
        })();promise.catch(()=>{});return promise;
    }
    async function settleCompute(result,accepted=false,committedModel=null){
        const job=computeResults.get(result);computeResults.delete(result);
        return job?await(accepted?job.accept(committedModel):job.discard()):false;
    }
    const isGuest=()=>model?.schema===G.GUEST_MODEL_SCHEMA;
    let sampleRound=0,rateIndex=0,trainRound=0,acceptedSinceGrowth=0,rejectedSinceGrowth=0,growthPending=false,growthReason=null,focus=null,feedback=null;
    let contextUpgrade=null,retentionIdentity=null,retentionAnchors=null,primaryHeadroom=null,primaryAttempt=null,primaryDirty=false;
    let primaryMaintenanceState=null,primaryCadence=0;
    let factorSweep=null;
    const languageSearch={attempts:0,lastGrowthStep:0,rejected:0,rateIndex:0,rateRetries:0,stalled:0,balanced:false,balanceBlockedKey:null,
        planner:P.initialCausalSearch(),curriculumStage:0};
    let message='Ny geometrisk prototyp · tidigare modeller är bevarade under Avancerat.';
    const queuedBytes=()=>pending.reduce((n,value)=>n+utf8.encode(value).byteLength,0);
    const active=token=>need(token===generation&&visible&&hooks.isActive(),'GEOMETRIC_CANCELLED');
    const available=()=>need(visible&&hooks.isActive(),'GEOMETRIC_NOT_ACTIVE');
    const idle=()=>need(!running&&!hooks.isBusy(),'GEOMETRIC_BUSY');
    const learnerReplay=(replay,source=model)=>!source?.language?replay:{...replay,materials:replay.materials.filter(material=>
        O.requiredSymbols({...replay,materials:[material]},{vocab:source.vocab,context:source.context}).length===0)};
    const dataset=()=>O.prepareDataset(learnerReplay(session),{vocab:model.vocab,context:model.context,maxExamples:MAX_EXAMPLES,trainRound,...(focus?{focus}:{})});
    function applySampling(state){sampleRound=state.sampleRound;rateIndex=state.rateIndex;}
    function resetSampling(){applySampling(P.initialSampling());}
    function resetTraining(){resetSampling();trainRound=0;acceptedSinceGrowth=0;rejectedSinceGrowth=0;growthPending=false;growthReason=null;focus=null;feedback=null;
        primaryMaintenanceState=null;primaryCadence=0;}
    function resetRetention(){retentionIdentity=null;retentionAnchors=null;}
    function prepareRetention(data,before,source=model){
        const key=JSON.stringify([source.context,source.vocab,Array.from(data.contexts),Array.from(data.targets),data.groups??[]]);
        if(key!==retentionIdentity){retentionIdentity=key;retentionAnchors=null;}
        if(!retentionAnchors)retentionAnchors=Object.fromEntries(Object.entries(before?.groupedMetrics??{})
            .filter(([,group])=>group.examples>0&&Number.isFinite(group.loss)).map(([name,group])=>[name,group.loss]));
        return retentionAnchors;
    }
    function acceptedRetention(after){
        for(const [name,group] of Object.entries(after?.groupedMetrics??{}))if(Number.isFinite(group.loss))
            retentionAnchors[name]=Math.min(retentionAnchors[name]??Infinity,group.loss);
    }
    function nextDataset(){need(trainRound<0xffffffff,'GEOMETRIC_TRAIN_ROUND_EXHAUSTED');trainRound++;}
    // Both tasks now own gradients of the same byte embedding. Selection must
    // protect the other task before the single existing checkpoint writer runs.
    async function protectSharedLanguage(before,after,token,stopped,deadline,background=false,replay=session,stage=languageSearch.curriculumStage){
        if(!before.sharedFeatures)return {accepted:true};
        try{
        const curriculumStage=stage;
        let anchorBefore=null,anchorAfter=null;
        const cancel=()=>{active(token);return stopped()||clock()>=deadline;},
            data=await O.causalKnowledgeDatasetAsync(replay,{round:0,context:before.language.context,examplesPerDomain:1,
                progressiveStage:curriculumStage,validationPerDomain:4,anchorValidation:true},
                {isCancelled:cancel}),
            // Foreground byte trials use lanes0–2 (at most0/3 for gradient
            // leaves). Use the existing spare lease for private maintenance;
            // small pools keep the cooperative inline fallback instead of
            // stealing a busy foreground worker or adding another pool.
            lane=background?(causalLimit()>=4?causalLimit()-1:MAX_CAUSAL_LANES):0,
            panels=[['wide',data.validation],['anchor',data.anchorValidation],
                ['discovery',data.discoveryValidation??[]],['retention',data.discoveryRetentionValidation??[]]];
        for(const [name,examples] of panels){
            if(!examples.length)continue;
            const options={budgetMs:Math.min(15000,Math.max(.001,deadline-clock())),shouldCancel:cancel};
            if(cancel())return {accepted:false,reason:'BUDGET'};
            const left=await causalWork(lane,'causal-score',before,{examples},options,token),
                right=left.status==='PASS'?await causalWork(lane,'causal-score',after,{examples},
                    {...options,budgetMs:Math.min(15000,Math.max(.001,deadline-clock()))},token):null;
            active(token);if(left.status!=='PASS'||right?.status!=='PASS')return {accepted:false,reason:'BUDGET'};
            const gate=name==='wide'?causalKnowledgeRetention(left,right,null,{requireNonRegression:true})
                :name==='anchor'?causalKnowledgeRetention(left,right,before.language.knowledgeAnchors):null;
            if(gate&&!gate.accepted)return {accepted:false,reason:'SHARED_LANGUAGE_REGRESSION',rejected:gate.rejected};
            if(name==='anchor'){anchorBefore=copyGroups(left.groups);anchorAfter=copyGroups(right.groups);}
            if(name==='discovery'&&(right.loss>left.loss+1e-10||left.accuracy===1&&right.accuracy!==1)
                ||name==='retention'&&right.accuracy!==1)return {accepted:false,reason:'SHARED_LANGUAGE_REGRESSION'};
        }
        return {accepted:true,anchorBefore,anchorAfter,curriculumStage,
            scope:'All original language knowledge, historical and curriculum panels protect shared updates.'};
        }catch(error){
            if(['OMNI_CANCELLED','GEOMETRIC_CANCELLED'].includes(error.message)&&clock()>=deadline)
                return {accepted:false,reason:'BUDGET'};
            if(error.message==='OMNI_CANCELLED')throw new Error('GEOMETRIC_CANCELLED');throw error;
        }
    }
    function advanceSampling(override){applySampling(P.rejectedSampling({sampleRound,rateIndex},override));}
    function clearGeometry(token=generation){if(token===generation)hooks.geometryPhase?.(null);}
    function ensureModel(){if(!model)model=G.createModel(hooks.captureScene(),O.OMNI_VOCAB,{hidden:16,seed:20261204});return model;}
    function capacityScene(source,scene){
        const previous=source.scene.geometry;
        need(scene?.geometry?.clouds===previous.clouds,'GEOMETRIC_CAPACITY_CLOUDS_CHANGED');
        const geometry={...scene.geometry};
        for(const name of ['centers','frames','orientations','cloudSpin','cloudOrbit'])geometry[name]=previous[name].slice();
        for(const name of ['centerCloud','normalizationScale','phaseBits','epoch'])geometry[name]=previous[name];
        return {...scene,time:source.scene.time,geometry};
    }
    async function prepareContext(source,token){
        if(source.schema===G.GUEST_MODEL_SCHEMA||source.context>=TARGET_CONTEXT)return source;
        const required=G.requiredPoints(source.hidden,source.vocab.length,source.machine,TARGET_CONTEXT);
        let scene;
        if(required>source.scene.geometry.count&&hooks.ensureCapacity){scene=await hooks.ensureCapacity(required);active(token);}
        if(required>(scene?.geometry.count??source.scene.geometry.count)){
            contextUpgrade={status:'NO_CAPACITY',from:source.context,to:TARGET_CONTEXT,requiredPoints:required};return source;
        }
        const expanded=G.resizeContext(source,TARGET_CONTEXT,scene?{scene:capacityScene(source,scene)}:{});active(token);
        contextUpgrade={status:'READY',from:source.context,to:TARGET_CONTEXT,requiredPoints:required};return expanded;
    }
    async function preparePrimary(source,token){
        const usedPoints=G.requiredPoints(source.hidden,source.vocab.length,source.machine,source.context),capacityPoints=source.scene.geometry.count,
            requestedPoints=Math.min(MAX_PRIMARY_POINTS,Math.ceil(usedPoints/PRIMARY_TARGET)),
            info={usedPoints,capacityPoints,requestedPoints,maxPoints:MAX_PRIMARY_POINTS,trigger:PRIMARY_TRIGGER,target:PRIMARY_TARGET};
        if(usedPoints/capacityPoints<PRIMARY_TRIGGER){
            const expanded=primaryHeadroom?.status==='EXPANDED'&&primaryHeadroom.capacityPoints===capacityPoints;
            primaryHeadroom={...info,status:expanded?'EXPANDED':'READY',...(expanded?{fromPoints:primaryHeadroom.fromPoints}:{})};
            return source;
        }
        if(capacityPoints>=Math.floor(MAX_PRIMARY_POINTS/source.scene.geometry.clouds)*source.scene.geometry.clouds){
            primaryHeadroom={...info,status:'FULL'};return source;
        }
        const attempt=[token,usedPoints,capacityPoints].join(':');
        if(primaryAttempt===attempt)return source;primaryAttempt=attempt;
        if(!hooks.ensureCapacity){primaryHeadroom={...info,status:'NO_CAPACITY',reason:'UNAVAILABLE'};return source;}
        let scene;
        try{scene=await hooks.ensureCapacity(requestedPoints);}
        catch(error){active(token);if(error.message!=='GEOMETRIC_CAPACITY_EXCEEDED')throw error;
            primaryHeadroom={...info,status:'FULL'};return source;}
        active(token);
        const count=scene?.geometry?.count;
        if(!(Number.isInteger(count)&&count>capacityPoints&&count<=MAX_PRIMARY_POINTS&&scene.geometry.clouds===source.scene.geometry.clouds)){
            primaryHeadroom={...info,status:'NO_CAPACITY',reason:'REFUSED'};return source;
        }
        const expanded=G.resizeScene(source,capacityScene(source,scene));
        primaryHeadroom={...info,status:usedPoints/count<=PRIMARY_TARGET?'EXPANDED':'FULL',fromPoints:capacityPoints,capacityPoints:count};
        return expanded;
    }
    async function reservePrimary(token){
        const expanded=await preparePrimary(model,token);active(token);if(expanded===model)return false;
        // A larger coordinate arena keeps the same words and learning policy.
        // Publish the retained best before any worker observes its new shape.
        await publishAsync(expanded,undefined,token,true);active(token);primaryDirty=true;
        if(lastFile)lastFile={...lastFile,matchesModel:false};show();return true;
    }
    function observeModel(){
        if(!hooks.observeModel)return model;
        need(hooks.canObserveModel?.()!==false,'GEOMETRIC_SHARED_STATE_REPLACED');
        const observed=hooks.observeModel(model);G.validateModel(observed);
        return acceptObserved(observed);
    }
    async function observeModelAsync(token){
        if(!hooks.observeModel)return model;
        need(hooks.canObserveModel?.()!==false,'GEOMETRIC_SHARED_STATE_REPLACED');
        const admitted=await G.admitModelAsync(hooks.observeModel(model),{shouldCancel:()=>token!==generation||!visible||!hooks.isActive()});
        active(token);admittedDescriptions.set(admitted.model,admitted.description);return acceptObserved(admitted.model);
    }
    function acceptObserved(observed){
        need(observed.hidden===model.hidden&&observed.context===model.context
            &&JSON.stringify(observed.vocab)===JSON.stringify(model.vocab),'GEOMETRIC_LIVE_MODEL_MISMATCH');
        const previous=model.scene.geometry,next=observed.scene.geometry;
        if(previous.localPositions.some((value,i)=>value!==next.localPositions[i])){resetTraining();resetRetention();}
        let changed=model.scene.time!==observed.scene.time;
        for(const name of ['localPositions','pointSpin','centers','frames','orientations','cloudSpin','cloudOrbit']){
            need(previous[name].length===next[name].length,'GEOMETRIC_LIVE_MODEL_MISMATCH');
            if(!changed)for(let i=0;i<previous[name].length;i++)if(previous[name][i]!==next[name][i]){changed=true;break;}
        }
        model=observed;if(changed&&lastFile)lastFile={...lastFile,matchesModel:false};return model;
    }
    function description(){
        // Presentation and receipt counts are cached. Every prediction/training
        // decision still observes the current coordinate memory in the core.
        if(model&&model!==describedModel){describedNumbers=admittedDescriptions.get(model)??G.describe(model);describedModel=model;}
        return model?describedNumbers:{hidden:16,steps:0,transitions:0,geometryBytes:0,encodedBytes:0,parameterCount:0,capacity:0};
    }
    function guestRates(){
        if(service?.kind!=='guest')return {};
        const time=clock(),cutoff=time-2000;
        while(guestRateSamples.length&&guestRateSamples[0].time<cutoff)guestRateSamples.shift();
        while(guestTicSamples.length&&guestTicSamples[0].time<cutoff)guestTicSamples.shift();
        const hasTics=Number.isInteger(service.gameTic),rates={frameHz:0,gameTicHz:hasTics?0:null};
        if(!service.running||service.pauseRequested||service.activity!=='PROGRAM')return rates;
        const first=guestRateSamples[0],last=guestRateSamples.at(-1),elapsed=first?time-first.time:0;
        if(elapsed>0&&guestRateSamples.length>=2){
            rates.frameHz=(guestRateSamples.length-1)*1000/elapsed;
        }
        const start=guestTicSamples[0],end=guestTicSamples.at(-1),ticElapsed=start?time-start.time:0;
        if(hasTics&&guestTicSamples.length>=2&&ticElapsed>0){
            const delta=(end.gameTic-start.gameTic)>>>0;if(delta<=0x7fffffff)rates.gameTicHz=delta*1000/ticElapsed;
        }
        return rates;
    }
    function status(){
        const info=description(),causalMemory=causalResources();
        return {visible,running,ready:resumed,hidden:model?.hidden??16,neurons:model?.hidden??16,context:model?.context??O.CONTEXT,
            vocabulary:model?.vocab.length??O.OMNI_VOCAB.length,steps:info.steps,transitions:info.transitions,
            modelBytes:info.geometryBytes,geometryBytes:info.geometryBytes,encodedBytes:info.encodedBytes,parameterCount:info.parameterCount,
            textMemoryBytes:textMemory?.retainedBytes??0,
            labBytes:studio.bytes(),modelFocus:studio.studentStats(),rsi:rsiStatus(),
            factorLearning:!!model?.tensorBinding,
            ...(model?.sharedFeatures?{sharedFeatures:{...model.sharedFeatures},sharedNetwork:info.sharedNetwork?{...info.sharedNetwork}:null}:{}),
            ...(info.language?{language:{...info.language,...(info.language.knowledgeAnchors?{knowledgeAnchors:{...info.language.knowledgeAnchors}}:{})}}:{}),
            ...(info.tensor?{tensor:{...info.tensor}}:{}),
            encoding:info.encoding,axisBits:info.axisBits??null,encodedBitsPerPoint:info.encodedBitsPerPoint??16,
            requiredWords:info.requiredWords??0,requiredPoints:info.requiredPoints??0,memoryUsage:info.memoryUsage?{...info.memoryUsage}:null,
            capacity:info.capacity,worldPoints:model?.scene.geometry.count??0,modelFile:lastFile?{...lastFile}:null,fileBytes:lastFile?.bytes??0,
            processor:info.processor?{...info.processor}:null,programRunning,
            pagedMemory:service?.running&&service.pagedMemory?{...service.pagedMemory}:info.pagedMemory?{...info.pagedMemory}:null,
            learningTotals:{...learningTotals,total:learningTotals.primary+learningTotals.causal+learningTotals.game},
            factorSweep:factorSweep&&info.language&&factorSweep.shape===factorShape(info.language)?{...factorSweep}:null,
            guest:{installed:isGuest(),assetBytes:guestAsset?.byteLength??0,kernelBytes:guestKernel?.byteLength??0,pendingInputs:guestInputs.length,
                clockMode:doomClockMode,execution:lastGuestExecution?[...lastGuestExecution]:null,
                policy:doomPolicy?.status()??null,learning:doomLearning,learningStats:structuredClone(doomLearningStats),
                nativeMemoryBytes:service?.running?service.nativeMemoryBytes??0:0,frame:guestFrame?{...guestFrame}:null,console:guestConsole},
            lastReceipt:copyReceipt(receipt),service:service?{...service,...guestRates(),
                ...(service.lastGuestReceipt?{lastGuestReceipt:structuredClone(service.lastGuestReceipt)}:{}),
                ...(service.guestTimings?{guestTimings:{...service.guestTimings}}:{}),
                workerInputArrayBytes:(computeLane.retainedInputArrayBytes??0)+causalMemory.parentBytes+causalCandidateBytes,
                causalWorkerArrayBytes:causalMemory.workerBytes,causalActiveWorkers:causalMemory.activeWorkers,causalWorkerLimit:causalLimit(),
                causalGradientArrayBytes:causalGradientBytes,
                learningRecovery:service.learningRecovery?structuredClone(service.learningRecovery):null,
                causalSchedule:causalSchedule?{mode:causalSchedule.mode,directSamples:causalSchedule.directSamples,pipelineSamples:causalSchedule.pipelineSamples,
                    directUnitMs:causalSchedule.directUnitMs,pipelineUnitMs:causalSchedule.pipelineUnitMs,
                    copyBytes:causalSchedule.copyBytes,copyBudgetBytes:MAX_GRADIENT_COPY_BYTES,pipelineEligible:causalSchedule.pipelineEligible,
                    scope:'Measured control round trip per byte-sequence work unit; excludes competing growth trials. Real current training trials supply samples; no duplicate probe updates.'}:null,
                causalWorkerArrayBytesScope:'Last worker-reported source/candidate/register/cache/gradient typed arrays. Parent gradient copies are counted separately in workerInputArrayBytes. Hidden Core snapshots, numerical operands, JS/runtime and GC-retained memory are additional.',
                nextSampleRound:sampleRound,nextRateIndex:rateIndex,nextRatePhase:P.samplingPhase({sampleRound,rateIndex}),
                nextTrainRound:trainRound,growthScheduled:growthPending,growthScheduledBy:growthReason,acceptedSinceGrowth,rejectedSinceGrowth,
                trainingFeedback:feedback?{counts:{...feedback.counts},losses:{...feedback.losses},focus:{...feedback.focus}}:null,
                groupedMetrics:copyGroups(service.groupedMetrics),
                languageGroupedMetrics:copyGroups(service.languageGroupedMetrics),
                initialLanguageGroups:copyGroups(service.initialLanguageGroups),
                completedContributions:service.completedContributions?{...service.completedContributions}:null,
                languageAnchorGroupedMetrics:copyGroups(service.languageAnchorGroupedMetrics),
                languageAnchorRetention:copyRetention(service.languageAnchorRetention),
                languageValidationCoverage:service.languageValidationCoverage?{...service.languageValidationCoverage}:null,
                languageDiscoveryGroups:copyGroups(service.languageDiscoveryGroups),
                languageCurriculum:service.languageCurriculum?{...service.languageCurriculum}:null,
                languageWorkingBudget:service.languageWorkingBudget?structuredClone(service.languageWorkingBudget):null,
                lastLanguageRetry:service.lastLanguageRetry?{...service.lastLanguageRetry}:null,
                languageRetention:copyRetention(service.languageRetention),
                sharedConnection:service.sharedConnection?{...service.sharedConnection}:null,
                sharedPrimaryGuard:copyRetention(service.sharedPrimaryGuard),
                lastLanguageDecision:service.lastLanguageDecision?{...service.lastLanguageDecision,
                    contributions:service.lastLanguageDecision.contributions?{...service.lastLanguageDecision.contributions}:null,
                    rejectedGroups:[...service.lastLanguageDecision.rejectedGroups],
                    controlRejectedGroups:[...(service.lastLanguageDecision.controlRejectedGroups??[])],
                    anchorRejectedGroups:[...(service.lastLanguageDecision.anchorRejectedGroups??[])]}:null,
                lastLanguageGrowth:service.lastLanguageGrowth?{...service.lastLanguageGrowth,
                    rejectedGroups:[...(service.lastLanguageGrowth.rejectedGroups??[])],
                    anchorRejectedGroups:[...(service.lastLanguageGrowth.anchorRejectedGroups??[])]}:null,
                currentLanguageTimings:service.currentLanguageTimings?{...service.currentLanguageTimings}:null,
                lastLanguageTimings:service.lastLanguageTimings?{...service.lastLanguageTimings}:null,
                retention:copyRetention(service.retention),
                retentionAnchors:retentionAnchors?{...retentionAnchors}:null,
                timings:service.timings?{...service.timings}:null,
                datasetCoverage:service.datasetCoverage?{...service.datasetCoverage,selectedBySource:{...service.datasetCoverage.selectedBySource},availableBySource:{...service.datasetCoverage.availableBySource}}:null,
                lastGrowthReceipt:copyReceipt(service.lastGrowthReceipt),
                primary:service.primary?structuredClone(service.primary):null}:null,
            omni:{resumed,revision:session.revision,materials:session.materials.length,replayBytes:O.sessionBytes(session),
                pending:pending.length,pendingBytes:queuedBytes(),saveUncertain:uncertain},
            machine:{live:!!liveControl,stopping:!!liveControl?.stopRequested,transition:liveControl?.transition??null,
                requestedGuest:liveControl?.desiredGuest??null,queryPending:!!liveControl?.query,commandError:liveControl?.commandError??null},
            contextUpgrade:contextUpgrade?{...contextUpgrade}:null,primaryHeadroom:primaryHeadroom?{...primaryHeadroom}:null,canonical:'GEOMETRY_ONLY',checkpointId:SLOT};
    }
    function showFacts(value,s){
        const study=value.rsi;
        put('geom-rsi-steps',study.accepted+' av '+study.attempts+' godkända');
        put('geom-rsi-result',study.total?
            study.initial.toFixed(3).replace('.',',')+' → '+study.loss.toFixed(3).replace('.',',')+' · '+study.initialCorrect+'→'+study.correct+'/'+study.total:'Väntar');
        put('geom-rsi-saved',study.saved+' sparade'+(study.pending?' · köad':''));
        put('geom-rsi-rule',study.step?study.state+' · '+study.step.toLocaleString('sv-SE'):study.state??'Väntar');
        put('geom-rsi-rates',study.rates.reused+' av '+study.rates.trials+' bytta');
        const l=value.language,t=value.tensor,d=s?.lastLanguageDecision,g=s?.lastLanguageGrowth,
            primary=s?.kind==='knowledge'?s.primary:s,
            timing=s?.lastLanguageTimings,detail=s?.timings,
            count=n=>Number.isSafeInteger(n)?factCount.format(n):'—',
            ms=n=>Number.isFinite(n)?n.toFixed(1)+' ms':'—',
            fact=(key,value,title=value)=>{
                const el=$('geom-fact-'+key);if(!el)return;
                const text=String(value),tip=String(title);
                if(el.textContent!==text)el.textContent=text;
                if(el.title!==tip)el.title=tip;
            },
            decision={SAVING:'väntar på sparning',SAVE_FAILED:'sparning ej bekräftad',INTERRUPTED:'avbrutet före sparning',BUDGET:'tidsgräns nådd',ACCEPTED:'förbättring sparad',NO_TRAIN_GAIN:'ingen träningsvinst',VALIDATION_REGRESSION:'kontrollfelet ökade',
                DOMAIN_REGRESSION:'kunskapsområde skyddat',ANCHOR_REGRESSION:'historisk kunskap skyddad',DISCOVERY_REGRESSION:'nytt förmågeprov försämrades',
                SHARED_PRIMARY_REGRESSION:'symboluppgift skyddad',
                DISCOVERY_RETENTION:'tidigare förmåga skyddad',CURRICULUM_RECHECK:'träningsnivån återprövas',
                VALIDATION_BUDGET:'kontrollen hann inte klart',BALANCE_CAPACITY:'balanseringen ryms inte'},
            check=r=>r?(r.accepted?'godkänd':'stoppade provet'):'—';
        // Static label/value nodes retain their order and dimensions. Only
        // changed values are repainted; no paragraph or rows are replaced.
        fact('model',l?(value.sharedFeatures?'Gemensam AI':'Symbol- och bytehuvud'):'Geometriskt nät',value.sharedFeatures
            ?'Delad byte-inbäddning. '+(value.sharedNetwork?.nonzeroAdapterCoefficients??0)+' / '+(2*value.sharedFeatures.width)+' kopplingsvikter är skilda från noll.'
            :l?'Befintliga vikter bevaras. Gemensam inbäddningskoppling är ännu inte aktiverad.':'Geometrisk modell');
        fact('parameters',count(value.sharedFeatures?l.parameterCount+value.parameterCount+2*value.sharedFeatures.width:l?.parameterCount??value.parameterCount),
            value.sharedFeatures?'Unika parametrar i bytehuvud, symbolhuvud och koppling. Den gemensamma inbäddningen räknas en gång.':'Modellens parametrar');
        fact('neurons',count(value.hidden),'Grundnätets verkliga bredd. Samma START tränar och prövar tillväxt även här; större nät behålls först efter validerad vinst.');
        fact('ai-units',count(l?l.layers*l.ffn:null),l?l.layers+' block × '+l.ffn+' FFN-enheter; residualbredd '+l.width
            +'. Arkitekturens verkliga enheter; aktivitet på varje enskild indata varierar.':'—');
        fact('shape',l?l.width+' · '+l.layers+' · '+l.ffn:'—','Dimensioner · block · FFN');
        fact('ai-context',l?count(l.context)+' byte':'—');
        fact('base-context',count(value.context)+' symboler');
        fact('ai-steps',count(l?.steps));
        fact('base-steps',count(value.steps));
        fact('transitions',count(value.transitions));
        fact('learning-total',count(value.learningTotals?.total??0),'Validerade förbättringar efter sparningsbekräftelse sedan arbetsytan laddades: symbol '
            +(value.learningTotals?.primary??0)+', byte '+(value.learningTotals?.causal??0)+', spel '+(value.learningTotals?.game??0)+'. Samma tidsfönster; steg och tillväxter räknas inte igen.');
        fact('passes',count(s?.passes));
        fact('improvements',count(s?.acceptedPasses));
        fact('attempted-updates',count(s?.attemptedUpdates));
        fact('validation',finite(s?.initialValidationLoss)+' → '+finite(s?.validationLoss));
        fact('ai-validation',finite(s?.languageAnchorValidationLoss));
        fact('ai-retention',check(s?.languageRetention));
        fact('retention',check(s?.kind==='knowledge'?s.languageAnchorRetention:s?.retention));
        const start=s?.initialValidationLoss,now=s?.validationLoss;
        const gain=s?.kind==='knowledge'&&start>0&&Number.isFinite(now)?100*(start-now)/start:null;
        fact('progress',gain===null?'—':gain.toLocaleString('sv-SE',{maximumFractionDigits:4})+' %',
            gain===null?'Väntar på jämförbara kontrollpass.':'Kontrollfel '+start.toFixed(7)+' → '+now.toFixed(7));
        const accepted=s?.acceptedPasses??0,passes=s?.passes??0;
        fact('accepted',passes?count(accepted)+' / '+count(passes):'—');
        const entries=s?.completedContributions;
        put('geom-source-state',s?.running&&s.kind==='knowledge'?'TRÄNAR':'VÄNTAR');
        put('geom-source-count',entries?Object.values(entries).filter(n=>n>0).length+' / 5':'—');
        for(const name of ['qwen3','qwen4','chatgpt','aquarius','hyperspace'])
            put('geom-source-'+name,entries?count(entries[name]??0):'—');
        fact('decision',d?(decision[d.reason]??d.reason):'—');
        const protectedAreas=[...new Set([...(d?.controlRejectedGroups??d?.rejectedGroups??[]),...(d?.anchorRejectedGroups??[])])];
        const blocked=['DOMAIN_REGRESSION','ANCHOR_REGRESSION'].includes(d?.reason)&&protectedAreas.length;
        const areas=blocked?protectedAreas.map(domainName):[];
        fact('blockers',areas.length>2?areas[0]+' + '+(areas.length-1):areas.join(', ')||'—',areas.join(', ')||'—');
        fact('protected',protectedAreas.map(domainName).join(', ')||'—','Områden som stoppade kontrollförsöket. Tillväxtkandidaten redovisas separat.');
        fact('examples',count(d?.examples));
        const curriculum=s?.languageCurriculum,working=s?.languageWorkingBudget;
        fact('curriculum',curriculum?.supported?'nivå '+(curriculum.stage+1)+'/4 · '+curriculum.trainExamples+' nya/pass'
            :curriculum?.skipReason??'—','Nya verifierbara uppgifter genereras per pass och sparas inte som en växande datakorpus. Nivån återprövas efter omstart.');
        fact('discovery',Number.isFinite(s?.languageDiscoveryLoss)?finite(s.languageDiscoveryLoss)+' · '+Math.round(s.languageDiscoveryAccuracy*100)+' %':'—',
            'Sex fasta förmågeprov för aktuell nivå, skyddade från träning och replay. Exakt svarsnoggrannhet är ett smalt uppgiftsprov, inte generell intelligens. Replayöverlapp: '+(curriculum?.replayOverlap??0));
        fact('working-budget',Number.isFinite(working?.estimatedArrayBytes)?bytes(working.estimatedArrayBytes)+' / '+bytes(working.limits.maxEstimatedArrayBytes)
            :working?.reason??'—','Konservativ prognos för kända modell- och arbetsarrayer. V8, annan programheap, grafikminne och processens RSS mäts inte här.');
        fact('validation-count',s?.languageValidationCoverage?count(s.languageValidationCoverage.examples)+' / '+count(s.languageValidationCoverage.anchorExamples):'—',
            '24 fasta breda kontrollfall, varav de ursprungliga 12 också kontrolleras mot historiska ankare. Inga kontrollfall används som TRAIN.');
        fact('gradient',(d?.gradientStrategy==='domain-minnorm'?'balanserad':d?.gradientStrategy==='mean'?'medelgradient':'—')
            +(d?.trialSteps?' · '+d.trialSteps+' steg':''),'Privata uppdateringar per försök. Hela försöket måste klara kunskapskontrollerna.'
            +(s?.learningRecovery?' Senaste orsak: '+s.learningRecovery.firstRejection+'. Verkliga koefficientskrivningar: '
                +(s.learningRecovery.changedCoefficients??'okänt')+'. Förbigångna nollstegshastigheter: '+s.learningRecovery.skippedZeroRates.length+'.':''));
        for(const name of [...O.CAUSAL_KNOWLEDGE_DOMAINS,'replay']){
            const wide=finite((s?.kind==='knowledge'?s.languageGroupedMetrics:s?.groupedMetrics)?.[name]?.loss),
                anchor=finite((s?.kind==='knowledge'?s.languageAnchorGroupedMetrics:s?.retention?.groups)?.[name]?.[s?.kind==='knowledge'?'loss':'anchorLoss']);
            if(name!=='replay'){
                const first=s?.initialLanguageGroups?.[name]?.loss,latest=s?.groupedMetrics?.[name]?.loss;
                fact('change-'+name,Number.isFinite(first)&&Number.isFinite(latest)?finite(first)+' → '+finite(latest):'—');
            }
            fact('domain-'+name,wide+' / '+anchor,'Aktuell kontroll: '+wide+' · historisk panel: '+anchor);
        }
        fact('growth-proposal',g?count(g.beforeParameters)+' → '+count(g.candidateParameters):'—');
        fact('growth-retained',count(l?.parameterCount));
        fact('growth-status',g?.reason??'—');
        fact('growth-loss',finite(g?.controlLoss)+' / '+finite(g?.candidateLoss),'Kontroll / kandidat');
        fact('growth-protected',[...new Set([...(g?.rejectedGroups??[]),...(g?.anchorRejectedGroups??[])])].map(domainName).join(', ')||'—');
        fact('growth-competitor',g?(g.controlQualified?'godkänd kontroll':'sparad modell'):'—');
        fact('ai-growth-attempts',count(s?.languageGrowthAttempts));
        fact('ai-growths',count(s?.languageGrowths));
        fact('growth-attempts',count(primary?.growthAttempts??0),primary?.lastGrowthReceipt
            ?primary.lastGrowthReceipt.widthBefore+' → '+primary.lastGrowthReceipt.widthCandidate+' prövade neuroner · '+primary.lastGrowthReceipt.acceptedReason:'Grundnätets matchade tillväxtprov.');
        fact('growths',count(primary?.growths??0));
        fact('base-passes',count(primary?.passes??0),'Grundnätet får ett eget begränsat prov efter åtta slutförda AI-pass inom samma körning.');
        fact('base-improvements',count(primary?.acceptedPasses??0));
        fact('base-validation',finite(primary?.initialValidationLoss)+' → '+finite(primary?.validationLoss));
        fact('base-retention',check(primary?.retention));
        fact('base-trial',ms(primary?.lastTrialMs));
        fact('last-pass',ms(timing?.totalMs??s?.lastTrialMs));
        fact('preparation',ms(timing?.preparationMs));
        fact('compute',ms(timing?.computeAndSelectionMs));
        fact('checkpoint',ms(timing?.checkpointMs));
        fact('last-trial',ms(s?.lastTrialMs));
        fact('coordinate-read',ms(detail?.coordinateReadMs));
        fact('coordinate-write',ms(detail?.coordinateWriteVerifyMs));
        fact('neural',ms(detail?.neuralMs));
        fact('validation-time',ms(detail?.validationMs));
        fact('geometry',bytes(value.geometryBytes));
        fact('replay',bytes(value.omni.replayBytes));
        fact('file',value.modelFile?bytes(value.fileBytes):'—');
        fact('encoding',value.encoding==='volume'?'XYZ-volym':value.encoding==='phase'?'Faspositioner':'—');
        fact('bits',value.axisBits?value.axisBits+' / '+value.encodedBitsPerPoint:'—','Bit per axel / kodbitar per punkt');
        fact('matrix',t?count(t.rows)+' × '+count(t.columns):'—');
        fact('cloud',t?count(t.cloud+1):'—');
        fact('matrix-rank',count(t?.rank));
        fact('factor-slots',count(t?.independentFactorWeights));
        const sweep=value.factorSweep;
        fact('factor-tested',sweep?count(sweep.tested)+' / '+count(sweep.total):'—',
            'Faktorpar prövade i aktuellt varv genom AI-projektionerna. Ett försök kan ge noll ändringar. Hela varv: '+count(sweep?.cycles??0)+'.');
        fact('factor-kept',count(sweep?.accepted),'Godkända riktade försök med bekräftad sparning under den här modellformen.');
        fact('factor-changes',sweep?.accepted?count(sweep.coefficients)+' / '+count(sweep.entries):'—',
            sweep?.accepted?'Senast sparade faktorprov i block '+(sweep.layer+1)+' · '+sweep.name+' · par '+(sweep.k+1)
                +'. Ändrade lagrade koefficienter / ändrade värden i denna projektion.':'Inget riktat faktorprov har sparats ännu.');
        fact('pages',count(t?.allocatedPages));
        fact('packed',t?bytes(t.coordinateBytes):'—');
        fact('ai-rank',count(l?.factorRank));
        fact('trainable-factors',count(l?.factorParameterCount));
        fact('derived-parameters',count(l?.effectiveParameterCount));
        fact('factor-learning',value.factorLearning?'i samma klots faktorer':'—');
        const reserve=value.primaryHeadroom;
        fact('reserve',reserve?.status==='EXPANDED'?count(reserve.fromPoints)+' → '+count(reserve.capacityPoints)
            :({FULL:'punktgränsen nådd',NO_CAPACITY:'större yta saknas',READY:'tillgänglig'})[reserve?.status]??'—',
            reserve?'Använt '+count(reserve.usedPoints)+' / '+count(reserve.capacityPoints)+' punkter':'—');
        fact('context-reserve',value.contextUpgrade?.status==='NO_CAPACITY'?'väntar på punktkapacitet':'—');
        fact('instructions',s?.kind==='guest'?count(s.retiredInstructions):'—');
        fact('guest-frames',s?.kind==='guest'?count(s.frames):'—');
        fact('stop-reason',s?.kind==='guest'?s.stopReason??'—':'—');
    }
    function show(){
        const value=status(),s=value.service;
        put('geom-learning-heading',value.sharedFeatures?'Gemensam AI · byteuppgift':'Lärande');
        put('geom-primary-heading',value.sharedFeatures?'Gemensam AI · symboluppgift':'Grundnätets lärande');
        put('geom-state',uncertain?'SPARNING OVISS · ÅTERLÄS':liveControl?.transition==='load'?'ÖPPNAR DOOM I SAMMA MASKIN':liveControl?.transition==='close'?'STÄNGER SPELET · MASKINEN FORTSÄTTER':liveControl?.transition==='query'?'PROVAR INDATA · SAMMA MODELL':programRunning?(isGuest()?'GÄSTPROGRAM · CPU':'PROGRAM · CPU'):running?(s?.pauseRequested?'AVSLUTAR ARBETSSTEG':s?.activity==='VALIDATING'?'VALIDERAR PROV · CPU':s?.activity==='SAVING'?'SPARAR BÄSTA · CPU':s?'TRÄNAR PROV · CPU':'FÖRBEREDER'):resumed?(lastFile?.matchesModel?'REDO · SPARAD MODELL':'REDO · MODELL I MINNET'):'LÄSER MODELL');
        showFacts(value,s);
        const feedback=message+(pending.length?' · '+pending.length+' material väntar till passgränsen.':'');
        put('geom-material-status',feedback);
        const statusLine=$('geom-material-status');
        if(statusLine&&statusLine.title!==feedback)statusLine.title=feedback;
        const growth=s?.lastGrowthReceipt,reason={RUNNING:'jämförs',AWAITING_SAVE:'sparas',GROWTH_RETAINED:'större nät behållet',CONTROL_RETAINED:'ordinarie förbättring behållen',
            NO_VALIDATED_GAIN:'ingen tillräcklig förbättring',RETENTION_REJECTED:'tidigare kunskapsområde skyddat',BUDGET:'ofullständigt prov · tidigare modell kvar',CANCELLED:'avbrutet · tidigare modell kvar',SAVE_UNCERTAIN:'sparning oviss',NO_CAPACITY:'punktkapaciteten räckte inte'};
        // The AI comparison already has fixed rows. Earlier symbol-only
        // checkpoints still need their own width and validation result.
        put('geom-growth-result',value.language?'AI-tillväxt provas efter 16 behållna AI-steg eller fyra avvisade prov. Alla sex kunskapsområden kontrolleras.'
            :growth?'Tillväxtprov · '+(reason[growth.acceptedReason]??growth.acceptedReason)
            +'\nValidering: före '+finite(growth.beforeLoss)+' · kontroll '+finite(growth.controlLoss)+' · kandidat '+finite(growth.candidateLoss)
            +'\n'+growth.widthBefore+' → '+growth.widthCandidate+' prövade neuroner · '+growth.widthRetained+' behållna':'Tillväxt prövas automatiskt efter fyra förbättringar eller fyra fullständigt förkastade träningsprov.');
        const feedable=resumed&&!uncertain&&(!liveControl?.stopRequested&&(!!liveControl||!!service?.running&&!service.pauseRequested)||!running&&!hooks.isBusy());
        if($('geom-material'))$('geom-material').disabled=!feedable;
        if($('geom-add'))$('geom-add').disabled=!feedable;
        const queryable=resumed&&!uncertain&&!liveControl?.stopRequested&&(!!liveControl||!running&&!hooks.isBusy());
        if($('geom-probe'))$('geom-probe').disabled=!queryable;
        if($('geom-predict'))$('geom-predict').disabled=!queryable||!!liveControl?.query;
        for(const id of ['geom-point-id','geom-point-x','geom-point-y','geom-point-z','geom-point-read','geom-point-write']){
            if($(id))$(id).disabled=!resumed||running||hooks.isBusy()||uncertain;
        }
        for(const id of ['geom-program','geom-program-run'])if($(id))$(id).disabled=!resumed||running||hooks.isBusy()||uncertain||isGuest()&&id==='geom-program-run';
        if($('geom-program-run'))put('geom-program-run',isGuest()?'KÖR GÄSTEN MED STARTA':value.processor&&!programDirty?'FORTSÄTT PROGRAM':'KÖR PROGRAM I MODELLEN');
        const commandable=resumed&&!uncertain&&!liveControl?.stopRequested&&(!!liveControl||!running&&!hooks.isBusy()),opening=liveControl?.desiredGuest===true;
        if($('geom-doom-load')){$('geom-doom-load').disabled=!commandable||(isGuest()&&liveControl?.desiredGuest!==false)||opening;
            put('geom-doom-load',opening?'ÖPPNAR DOOM…':isGuest()?'DOOM KÖR I SAMMA MASKIN':'KÖR DOOM I MODELLEN');}
        if($('geom-doom-unload')){$('geom-doom-unload').hidden=!isGuest()&&!opening;
            $('geom-doom-unload').disabled=!!closingGuest||(liveControl?!resumed||uncertain||liveControl.cancelled||(!isGuest()&&!opening):hooks.isBusy()&&!guestExecution||running&&!guestExecution);
            put('geom-doom-unload',liveControl?.desiredGuest===false||closingGuest?'STÄNGER SPELET…':opening&&!isGuest()?'AVBRYT SPELET · FORTSÄTT LÄRA':'STÄNG SPELET · BEHÅLL LÄRANDET');}
        put('geom-guest-console',guestConsole);
        const ai=doomPolicy?.status();
        if($('geom-doom-ai')){$('geom-doom-ai').hidden=!isGuest();$('geom-doom-ai').disabled=!resumed||uncertain||!!closingGuest;
            put('geom-doom-ai',ai?.enabled?'TA ÖVER FRÅN AI':'LÅT SAMMA AI SPELA DOOM');}
        if($('geom-doom-clock-label'))$('geom-doom-clock-label').hidden=!isGuest();
        if($('geom-doom-clock')){$('geom-doom-clock').hidden=!isGuest();$('geom-doom-clock').disabled=!resumed||uncertain||!!closingGuest;
            $('geom-doom-clock').value=doomClockMode;}
        put('geom-doom-ai-status',ai?((ai.enabled?'AI spelar':'AI stoppad · '+ai.reason)+' · '+ai.decisions+(ai.continuous?' beslut · tills paus':'/'+ai.maxDecisions+' beslut')+' · '+ai.modelChoices
            +' nätprioriteringar · '+(ai.guidedChoices??0)+' målstyrda delval · '+ai.explorations+' utforskningar · utfall '+ai.score.toFixed(2)
            +'\nBeslutstid '+(ai.decisionCalls?(ai.decisionMs/ai.decisionCalls).toFixed(1):'—')+' ms · spellärprov '
            +doomLearningStats.attempts+' · behållna '+doomLearningStats.retained
            +(doomLearningStats.running?' · lär i bakgrunden':doomLearningStats.ready?' · viktändring validerad':'')
            +'\n'+(s?.clockMode==='training'?'Snabb träning · geometriska spelobservationer · senaste förhandsbild':'Vanligt spel · normal spelklocka')
            +' · '+((s?.gameTicHz??0).toFixed(1))+' faktiska spelsteg/s · senaste lärprov '
            +(doomLearningStats.last?doomLearningStats.last.totalMs.toFixed(1)+' ms':'—')
            +'\n'+(ai.perception?'Fokus: '+ai.perception.focusLabel+' · mål: '+ai.perception.goalLabel+' · väggavstånd V→H: '+ai.perception.clearance.join('/')
                +' · '+(ai.perception.motion==='s'?'rörelsen fastnade':ai.perception.enemy?'synlig fiende':'ingen synlig fiende')
                :'Omgivning: väntar på nya spelobservationer; äldre laddat Doom behöver stängas/öppnas för rumsliga sensorer.')
            +(ai.perception?.guidance?'\nProgrammerad målvägledning: '+ai.perception.guidance.intent+' · '+ai.perception.guidance.reason
                +' · handling '+({a:'vänta',b:'framåt',c:'bakåt',d:'vänster',e:'höger',f:'skjut',g:'använd',h:'framåt och skjut',i:'vänster och skjut',j:'höger och skjut',k:'bekräfta'}[ai.perception.guidance.action]??ai.perception.guidance.action)
                +(Number.isFinite(ai.perception.guidance.bearing)?' · riktning '+ai.perception.guidance.bearing+'°':'')
                +(Number.isFinite(ai.perception.guidance.distance)?' · avstånd '+ai.perception.guidance.distance:'')
                +(ai.perception.guidance.recoveryStep?' · frigörningssteg '+ai.perception.guidance.recoveryStep:''):'')
            +'\n'+(ai.perception?.world?'Världsdata: '+ai.perception.world[0]+' sektorer · '+ai.perception.world[3]+' fiender · '
                +ai.perception.world[5]+' utgångstriggers · nycklar '+(['blå','gul','röd'].filter((_,i)=>ai.perception.keyColors&(1<<i)).join('/')||'inga')
                +' · '+(ai.perception.worldComplete?'genomsökt':'delvis genomsökt')
                +(ai.perception.reference?' · '+ai.perception.reference[7]+' portalsteg, grov väg':' · ingen vägreferens')
                :'Världsreferens: äldre gästkod saknar kart- och nyckelreferenser.')+'\n'+doomLearning)
            :'AI spelar tills du pausar eller tar över. Målet är att överleva och klara banan. Sparade spelutfall används för kontrollerade lärprov.');
        if(value.processor){
            const p=value.processor,r=value.lastReceipt?.operation==='GEOMETRISKT PROGRAM'?value.lastReceipt:null,
                rate=r?.elapsedMs>0?r.retiredInstructions*1000/r.elapsedMs:null;
            put('geom-program-result','PC '+p.pc+' · x10 '+p.x10+' · '+p.retired+' slutförda instruktioner totalt'
                +'\nRAM '+bytes(p.ramBytes)+' · modellens XYZ-arrayer '+bytes(value.geometryBytes)
                +'\n'+(r?r.status+' · '+r.retiredInstructions+' instruktioner detta tryck'+(rate===null?'':' · '+rate.toFixed(1)+' instr/s'):'Återläst programtillstånd')
                +' · stopp '+(p.trapCode===1?'EBREAK':p.trapCode?'TRAP '+p.trapCode:'inget')+(p.trapValue?' / '+p.trapValue:'')
                +'\nInstr/s avser förfluten kärntid inklusive koordinatarbete och väntan. Ändra texten för att installera ett nytt program.');
        }
    }
    function publish(candidate,event,preserveSampling=false,preserveWorkingPreview=false){
        G.validateModel(candidate);return publishAdmitted(candidate,event,preserveSampling,preserveWorkingPreview);
    }
    async function publishAsync(candidate,event,token,preserveSampling=false,preserveWorkingPreview=false){
        if(candidate.schema!==G.GUEST_MODEL_SCHEMA&&!candidate.files?.pages.length){active(token);return publish(candidate,event,preserveSampling,preserveWorkingPreview);}
        const admitted=await G.admitModelAsync(candidate,{shouldCancel:()=>token!==generation||!visible||!hooks.isActive()});
        active(token);admittedDescriptions.set(admitted.model,admitted.description);
        return publishAdmitted(admitted.model,event,preserveSampling,preserveWorkingPreview);
    }
    function publishAdmitted(candidate,event,preserveSampling=false,preserveWorkingPreview=false){
        const previous=model;
        try{hooks.restoreScene?.(candidate.scene,{preserveWorkingPreview});hooks.present?.(candidate,event);}
        catch(error){
            try{if(previous){hooks.restoreScene?.(previous.scene);hooks.present?.(previous);}}catch{ /* Retain the canonical model even if the view rejects restoration. */ }
            throw error;
        }
        if(!preserveSampling&&(!previous||candidate.schema!==previous.schema||candidate.hidden!==previous.hidden
            ||previous.scene.geometry.localPositions.length!==candidate.scene.geometry.localPositions.length
            ||previous.scene.geometry.localPositions.some((value,i)=>value!==candidate.scene.geometry.localPositions[i])))resetSampling();
        model=candidate;causalBaseline=null;if(event?.operation)receipt=event;
        hooks.guestMode?.(isGuest());if(!isGuest()){guestFrame=null;guestConsole='';guestAsset=null;guestKernel=null;guestInputs=[];hooks.guestFrame?.(null);}
        else restoreGuestFrame();
    }
    function transport(action,payload,token,write=false,mayInvoke=null){
        active(token);
        return new Promise((resolve,reject)=>{
            let settled=false,invoked=false,timeout;
            const finish=(error,value)=>{if(settled)return;settled=true;untimer(timeout);if(storageAbort===abort){storageAbort=null;storageWrite=false;}error?reject(error):resolve(value);};
            const abort=code=>{if(write&&invoked)uncertain=true;finish(new Error(code));};
            storageAbort=abort;storageWrite=write;timeout=timer(()=>abort(write?'GEOMETRIC_SAVE_TIMEOUT':'GEOMETRIC_READ_TIMEOUT'),30000);
            Promise.resolve().then(()=>{active(token);need(!mayInvoke||mayInvoke(),'GEOMETRIC_CANCELLED');invoked=true;return hooks.storage(action,payload);}).then(value=>{
                if(settled)return;
                try{active(token);need(value&&typeof value==='object','GEOMETRIC_STORAGE_INVALID');finish(null,value);}
                catch(error){if(write&&invoked)uncertain=true;finish(error);}
            },error=>{if(write&&invoked)uncertain=true;finish(error);});
        });
    }
    async function persist(candidate,replay,token,deadline=Infinity,mayWrite=null){
        need(!uncertain,'GEOMETRIC_SAVE_UNCERTAIN_RELOAD_REQUIRED');
        // The codec independently admits every file page cooperatively. The
        // label needs only the primary counters, not a second archive decode.
        const primary={...candidate};delete primary.files;
        const l=candidate.language,rank=l?.factorRank,
            languageParameters=l?258*l.width+l.layers*(rank===undefined?4*l.width*l.width+3*l.width*l.ffn+2*l.width
                :8*l.width*rank+3*(l.width+l.ffn)*Math.min(rank,l.ffn)+2*l.width)+l.width:0,
            label=l?'Gemensam AI · '+languageParameters+' parametrar · '+l.steps+' AI-steg'
            :'Geometrisk modell · '+candidate.hidden+' neuroner · '+G.describe(primary).steps+' steg';
        const packed=await packModel(candidate,{label,learningState:replay,
            shouldCancel:()=>token!==generation||!visible||!hooks.isActive()});active(token);
        if(Number.isFinite(deadline)&&clock()>=deadline||mayWrite&&!mayWrite())return null;
        const result=await transport('model-geometric-checkpoint',JSON.stringify({file:packed.base64}),token,true,mayWrite);active(token);
        if(result.status!=='PASS'){
            // This exact native acknowledgement is a quota preflight rejection:
            // no checkpoint was replaced. Unknown errors, lost replies and
            // invalid success receipts remain uncertain and stop the machine.
            if(!(result.status==='FULL'&&result.error==='MODEL_STORE_FULL'))uncertain=true;
            throw new Error(result.error||'GEOMETRIC_SAVE_FAILED');
        }
        if(!(result.kind==='geometric'&&result.id===SLOT&&result.checkpoint===true&&result.contentId===packed.id
            &&result.bytes===packed.byteLength&&result.modelBytes===packed.modelBytes)){
            uncertain=true;throw new Error('GEOMETRIC_SAVE_UNVERIFIED');
        }
        return {id:SLOT,kind:'geometric',checkpoint:true,contentId:result.contentId,bytes:result.bytes,modelBytes:result.modelBytes,
            label:result.label,matchesModel:true,learningState:true,schema:candidate.schema};
    }
    async function commitSaved(candidate,replay,token,event,deadline=Infinity,mayWrite=null,preserveSampling=false,preserveWorkingPreview=false){
        // Join the existing atomic writer. A newer survey can arrive while
        // the writer waits for the host, so only retire the submitted one.
        const coast=coastPending,motion=motionPending,rule=rsiPending;
        if(coast)replay=O.withCoast(replay,coast)??replay;
        if(motion)replay=O.withMotion(replay,motion)??replay;
        if(rule)replay=O.withRSI(replay,rule)??replay;
        const file=await persist(candidate,replay,token,deadline,mayWrite);active(token);if(!file)return null;
        try{await publishAsync(candidate,event,token,preserveSampling,preserveWorkingPreview);}catch(error){uncertain=true;throw error;}
        if(session.rsi&&!replay.rsi)resetRSI();
        if(session.revision!==replay.revision)resetTraining();session=replay;lastFile=file;primaryDirty=false;
        studio.checkpoint(file.contentId);
        if(coastPending===coast)coastPending=null;
        if(motionPending===motion)motionPending=null;
        if(rule&&rsiPending===rule){
            if(replay.rsi!==rule)resetRSI();
            else{rsiPending=null;lastRSISave=rsiPasses;}
        }
        doomPolicy?.setReplayAvailable(session.materials.some(row=>row.owner===O.DOOM_REPLAY_OWNER));
        const family=event?.learningTask??(event?.operation==='GEOMETRISK INLÄRNING'?'primary':event?.operation==='GEMENSAM KUNSKAPSINLÄRNING'?'causal':null);
        if(family&&Object.hasOwn(learningTotals,family)&&event.status==='PASS'){
            learningTotals[family]++;
            if(family==='game'){doomLearningStats.retained++;if(doomLearningStats.last)doomLearningStats.last.result='RETAINED';
                doomLearning='Speluppdateringen är validerad och sparad i samma modell.';}
        }
        show();return file;
    }
    async function perform(task){
        available();idle();const token=++generation;running=true;hooks.busy(true);show();
        let outcome;
        try{outcome=await task(token);}
        catch(error){
            if(token!==generation||error.message==='GEOMETRIC_CANCELLED')outcome={status:'CANCELLED'};
            else{message=String(error.message||error);hooks.notice?.(message);throw error;}
        }finally{if(token===generation){clearGeometry(token);running=false;hooks.busy(false);show();}}
        return outcome&&typeof outcome==='object'?{...outcome,...status(),...(outcome.status?{status:outcome.status}:{})}:outcome;
    }
    async function prepare(){
        if(preparing)return preparing;if(resumed&&!uncertain){
            available();ensureModel();if(hooks.canObserveModel?.()===false)await publishAsync(model,undefined,generation);
            // Active CPU/worker arenas keep their frozen topology until the
            // next completed execution boundary.
            if(running||programRunning||computeJob||hooks.isBusy()||guestExecution)return status();
            const token=generation;
            preparing=Promise.resolve().then(async()=>{
                if(token!==generation||running||programRunning||computeJob||hooks.isBusy()||guestExecution)return status();
                await reservePrimary(token);return status();});
            try{return await preparing;}finally{preparing=null;}
        }
        preparing=perform(async token=>{
            clearGeometry(token);
            ensureModel();message='Läser den geometriska modellens sparade tillstånd…';show();
            const listed=await transport('model-list','',token);active(token);
            need(listed.status==='PASS'&&Array.isArray(listed.entries)&&listed.entries.length<=32,listed.error||'GEOMETRIC_LIST_INVALID');
            const entry=listed.entries.find(value=>value.id===SLOT);
            if(entry){
                need(entry.kind==='geometric'&&entry.checkpoint===true,'GEOMETRIC_CHECKPOINT_KIND_INVALID');
                const loaded=await transport('model-load',SLOT,token);active(token);
                need(loaded.status==='PASS',loaded.error||'GEOMETRIC_LOAD_FAILED');
                const unpacked=await unpackModel(loaded.file,{shouldCancel:()=>token!==generation||!visible||!hooks.isActive()});active(token);
                need(unpacked.kind==='geometric'&&loaded.kind==='geometric'&&loaded.id===SLOT&&loaded.checkpoint===true
                    &&unpacked.id===loaded.contentId&&loaded.bytes===unpacked.byteLength,'GEOMETRIC_LOAD_UNVERIFIED');
                need(!!unpacked.learningState,'GEOMETRIC_LEARNING_STATE_MISSING');
                const loadedSchema=unpacked.model.schema,migrated=loadedSchema===G.GUEST_MODEL_SCHEMA?unpacked.model:G.migrateModel(unpacked.model),
                    restored=await preparePrimary(await prepareContext(migrated,token),token),upgraded=restored.schema!==loadedSchema,expanded=restored.context!==unpacked.model.context,
                    allocated=restored.scene.geometry.count!==unpacked.model.scene.geometry.count;
                const replay=O.cloneSession(unpacked.learningState);
                coastPending=motionPending=null;resetRSI();
                // Admission includes dataset compatibility before either the
                // live geometry or bounded replay session is replaced.
                O.prepareDataset(learnerReplay(replay,restored),{vocab:restored.vocab,context:restored.context,maxExamples:MAX_EXAMPLES});
                const retainedPending=[];let proposedReplay=O.cloneSession(replay);
                for(const value of pending){const proposal=O.addMaterial(proposedReplay,value,{vocab:restored.vocab,context:restored.context});
                    if(proposal.admission.accepted){retainedPending.push(value);proposedReplay=proposal.session;}}
                const lastPending=pending.at(-1);await publishAsync(restored,undefined,token);active(token);receipt=null;session=replay;pending=retainedPending;resetTraining();resetRetention();
                if(!pending.length&&$('geom-material')?.value===lastPending)$('geom-material').value='';
                lastFile={id:SLOT,kind:'geometric',checkpoint:true,contentId:unpacked.id,label:unpacked.label,
                    bytes:unpacked.byteLength,modelBytes:unpacked.modelBytes,matchesModel:!upgraded&&!expanded&&!allocated,learningState:true,
                    schema:loadedSchema,...(upgraded?{migratedTo:restored.schema}:{}),...(expanded?{context:unpacked.model.context,expandedContext:restored.context}:{})};
                studio.checkpoint(unpacked.id);
                primaryDirty=allocated;
                message=allocated?'Samma modells punktminne har utökats · lärande och filer är kvar. Sparas när du använder den.':expanded?'Samma modell har längre sammanhang i minnet · tidigare lärande är kvar. Sparas när du använder den.'
                    :upgraded?'Samma modell uppgraderad till XYZ-volym i minnet · tidigare lärande är kvar. Sparas när du använder den.'
                    :'Samma geometriska modell återläst · starta för att fortsätta lära.';
            }else{
                need(!uncertain,'GEOMETRIC_UNCERTAIN_CHECKPOINT_MISSING');
                const contextual=await prepareContext(model,token),allocated=await preparePrimary(contextual,token);publish(allocated);primaryDirty=allocated!==contextual;
                message='Ny koordinatbaserad modell redo · tidigare språk- och minnesmodeller är bevarade.';
            }
            resumed=true;uncertain=false;show();return status();
        });
        try{return await preparing;}finally{preparing=null;}
    }
    function proposed(value){
        need(typeof value==='string'&&utf8.encode(value).byteLength<=4096,'OMNI_MATERIAL_INVALID');
        let next=O.cloneSession(session);for(const material of pending)next=O.addMaterial(next,material,{vocab:model.vocab,context:model.context}).session;
        const proposal=O.addMaterial(next,value,{vocab:model.vocab,context:model.context});
        need(model.language||proposal.admission.requiredSymbols.length===0,'GEOMETRIC_MATERIAL_SYMBOLS_UNSUPPORTED');
        O.prepareDataset(learnerReplay(proposal.session),{vocab:model.vocab,context:model.context,maxExamples:MAX_EXAMPLES});return proposal;
    }
    async function commitPending(candidate,token,event,preserveSampling=false,replay=session){
        const batch=pending.slice();let next=O.cloneSession(replay);
        for(const value of batch)next=O.addMaterial(next,value,{vocab:model.vocab,context:model.context}).session;
        await commitSaved(candidate,next,token,event,Infinity,null,preserveSampling);active(token);pending.splice(0,batch.length);
        if($('geom-material')?.value===batch.at(-1))$('geom-material').value='';
        if(batch.length)message='Material och geometri sparade tillsammans · revision '+session.revision+'.';show();return batch.length>0;
    }
    async function flush(token){
        if(!pending.length)return false;return commitPending(G.cloneModel(model),token);
    }
    async function addMaterial(value=$('geom-material')?.value,keepExisting=false){
        available();need(resumed,'GEOMETRIC_RESUME_REQUIRED');need(!uncertain,'GEOMETRIC_SAVE_UNCERTAIN_RELOAD_REQUIRED');
        need(!liveControl?.stopRequested,'GEOMETRIC_PAUSING');
        const proposal=proposed(value);if(!proposal.admission.accepted)return {status:'UNCHANGED',admission:proposal.admission,...status()};
        if(keepExisting&&proposal.admission.evictedMaterials)return {status:'FULL'};
        need(pending.length<MAX_PENDING&&queuedBytes()+utf8.encode(value).byteLength<=MAX_PENDING_BYTES,'GEOMETRIC_QUEUE_FULL');
        if(liveControl||service?.running&&!service.pauseRequested){pending.push(value);
            if(liveControl&&service?.running&&service.kind!=='guest'){liveControl.materialBoundary=true;drainCurrent();}
            message='Material mottaget · behandlas vid nästa arbetsgräns.';show();return {status:'QUEUED',pending:pending.length,admission:proposal.admission};}
        return perform(async token=>{
            pending.push(value);await flush(token);return {...status(),status:'PASS',admission:proposal.admission};
        });
    }
    function restoreGuestFrame(){
        if(!isGuest())return;
        const frame=G.readGuestFrame(model);
        // A fast-training geometry marker is not an image. Retain the last
        // real preview in this workspace; after reload wait for a real frame.
        if(frame?.width===1&&frame?.height===1&&(model.machine.assetBytes===4196020||doomPolicy?.status().perception?.execution?.[2]===1)){
            if(guestFrame&&guestFrame.width>1)return;guestFrame=null;hooks.guestFrame?.(null);return;
        }
        guestFrame=frame?{sequence:frame.sequence,width:frame.width,height:frame.height,stride:frame.stride,format:frame.format,
            ...(Number.isInteger(frame.gameTic)?{gameTic:frame.gameTic}:{})}:null;
        hooks.guestFrame?.(frame);
    }
    function base64(value,size){
        need(typeof value==='string'&&value.length===4*Math.ceil(size/3),'GEOMETRIC_GUEST_ASSET_INVALID');
        const raw=atob(value);need(raw.length===size&&btoa(raw)===value,'GEOMETRIC_GUEST_ASSET_INVALID');
        const out=new Uint8Array(size);for(let i=0;i<size;i++)out[i]=raw.charCodeAt(i);return out;
    }
    const digest=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',value)),x=>x.toString(16).padStart(2,'0')).join('');
    async function assets(token){
        const loaded=await transport('guest-doom-load','',token);active(token);
        need(loaded.status==='PASS',loaded.error||'GEOMETRIC_GUEST_ASSET_MISSING');
        const m=loaded.manifest;
        need(m&&m.schema==='gg.geometric-guest.image.v1'&&m.imageFile==='doom.bin'&&m.assetName==='doom1.wad'
            &&m.entry===4096&&m.loadAddress===4096&&m.ramBytes===16*1024*1024&&m.isa==='RV32IM'&&m.abi==='gg.geometric-guest.ecall.v1'
            &&Number.isInteger(m.clockHz)&&m.clockHz>=1000&&m.clockHz<=1e9
            &&Number.isInteger(m.imageBytes)&&m.imageBytes>0&&m.imageBytes<=2*1024*1024
            &&Number.isInteger(m.assetBytes)&&m.assetBytes>=12&&m.assetBytes<=32*1024*1024
            &&typeof m.sha256==='string'&&/^[0-9a-f]{64}$/.test(m.sha256)
            &&typeof m.assetSha256==='string'&&/^[0-9a-f]{64}$/.test(m.assetSha256),'GEOMETRIC_GUEST_MANIFEST_INVALID');
        const manifest={...m},image=base64(loaded.image,manifest.imageBytes),asset=base64(loaded.asset,manifest.assetBytes);
        need(asset[0]===73&&asset[1]===87&&asset[2]===65&&asset[3]===68,'GEOMETRIC_GUEST_ASSET_INVALID');
        let kernel;
        if(manifest.kernelBytes!==undefined||manifest.kernelSha256!==undefined||loaded.kernel!==undefined){
            need(Number.isInteger(manifest.kernelBytes)&&manifest.kernelBytes>0&&manifest.kernelBytes<=4*1024*1024
                &&typeof manifest.kernelSha256==='string'&&/^[0-9a-f]{64}$/.test(manifest.kernelSha256),'GEOMETRIC_GUEST_KERNEL_INVALID');
            kernel=base64(loaded.kernel,manifest.kernelBytes);need(kernel[0]===0&&kernel[1]===97&&kernel[2]===115&&kernel[3]===109,'GEOMETRIC_GUEST_KERNEL_INVALID');
        }
        const hashes=await Promise.all([digest(image),digest(asset),...(kernel?[digest(kernel)]:[])]);active(token);
        need(hashes[0]===manifest.sha256&&hashes[1]===manifest.assetSha256&&(!kernel||hashes[2]===manifest.kernelSha256),'GEOMETRIC_GUEST_ASSET_MISMATCH');
        return {manifest,image,asset,kernel};
    }
    async function installDoom(control=null){
        available();idle();
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
        need(resumed&&!uncertain,'GEOMETRIC_RESUME_REQUIRED');available();idle();if(isGuest())return {...status(),status:'UNCHANGED'};
        return perform(async token=>{
            observeModel();message='Läser verifierat Doom-program…';show();const loaded=await assets(token),m=loaded.manifest;
            if(control&&(control!==liveControl||control.stopRequested||control.desiredGuest!==true||clock()>=control.deadline))return {...status(),status:'CANCELLED'};
            const candidate=G.attachGuest(model,loaded.image,{ramBytes:m.ramBytes,entry:m.entry,clockHz:m.clockHz,assetBytes:m.assetBytes,assetHash:m.assetSha256});active(token);
            const wanted=()=>!control||control===liveControl&&!control.cancelled&&!control.stopRequested&&control.desiredGuest===true&&clock()<control.deadline;
            const saved=await commitSaved(candidate,O.cloneSession(session),token,{operation:'GEOMETRISKT GÄSTPROGRAM',status:'PASS',retiredInstructions:0},control?.deadline??Infinity,wanted);active(token);
            if(!saved)return {...status(),status:'CANCELLED'};
            guestAsset=loaded.asset;guestKernel=loaded.kernel??null;guestInputs=[];guestConsole='';hooks.notice?.('');message=control?'Doom öppnat i samma arbetande maskin. Klicka på spelbilden för tangentbordet.':'Doom laddat i samma geometriska maskin. Använd STARTA och klicka på spelbilden för tangentbordet.';show();
            return {...status(),status:'PASS'};
        });
    }
    function requestGuest(desired){
        available();need(resumed&&!uncertain,'GEOMETRIC_RESUME_REQUIRED');
        if(!desired)stopDoomAI('CLOSED');
        const control=liveControl;need(control&&!control.cancelled&&(!control.stopRequested||!desired),'GEOMETRIC_BUSY');
        if(control.desiredGuest===null&&isGuest()===desired)return {...status(),status:'UNCHANGED'};
        control.desiredGuest=desired;control.commandError=null;
        if(service?.kind==='guest')service.closeRequested=!desired;
        drainCurrent();
        if(control.transition&&storageAbort&&!storageWrite)storageAbort('GEOMETRIC_CANCELLED');
        message=desired?'Doom begärt · samma maskin växlar vid nästa arbetsgräns.':'Stängning begärd · samma maskin fortsätter lära.';
        show();return {...status(),status:'QUEUED'};
    }
    async function loadDoom(){return liveControl?requestGuest(true):installDoom();}
    async function unloadDoom(){return liveControl?requestGuest(false):detachDoom();}
    function inputGuest(event){
        available();need(isGuest()&&resumed&&!uncertain,'GEOMETRIC_GUEST_REQUIRED');
        need(event&&Number.isInteger(event.key)&&event.key>=0&&event.key<=65535&&typeof event.pressed==='boolean','GEOMETRIC_GUEST_KEY_INVALID');
        if(doomPolicy?.status().enabled)stopDoomAI('MANUAL');
        if(doomClockMode!=='realtime'){doomClockMode='realtime';doomClockRevision++;}
        if(guestInputs.length>=32)return {status:'FULL',pending:guestInputs.length};
        guestInputs.push({key:event.key,pressed:event.pressed});return {status:'QUEUED',pending:guestInputs.length};
    }
    function stopDoomAI(reason='MANUAL'){
        if(reason==='MANUAL'&&doomClockMode!=='realtime'){doomClockMode='realtime';doomClockRevision++;}
        const events=doomPolicy?.stop(reason)??[];
        // Agent releases precede the manual key; never discard a release
        // because a previous human queue filled the bounded device input.
        guestInputs=events.concat(guestInputs).slice(0,32);show();return status();
    }
    function setDoomClockMode(mode){
        available();need(resumed&&!uncertain&&isGuest(),'GEOMETRIC_GUEST_REQUIRED');
        need(['realtime','training'].includes(mode),'GEOMETRIC_GUEST_CLOCK_MODE_INVALID');
        if(mode===doomClockMode)return {...status(),status:'UNCHANGED'};
        doomClockMode=mode;doomClockRevision++;
        message=mode==='training'?'Snabb träning vald · samma AI och spel fortsätter vid nästa arbetsgräns.':'Vanlig spelhastighet vald · samma spelposition behålls.';
        show();return {...status(),status:service?.running?'QUEUED':'PASS'};
    }
    async function toggleDoomAI(){
        available();need(isGuest()&&resumed&&!uncertain,'GEOMETRIC_GUEST_REQUIRED');
        if(doomPolicy?.status().enabled)return stopDoomAI('MANUAL');
        need(model.context===16&&O.isOmniModel(model),'DOOM_POLICY_MODEL_INCOMPATIBLE');
        doomPolicy=createDoomPolicy({vocab:model.vocab,context:model.context,seed:model.seed,now:clock,untilPause:true,continuousLearning:true,
            replayAvailable:session.materials.some(row=>row.owner===O.DOOM_REPLAY_OWNER)});
        doomLearning='Med kartreferenser vägleder spelmålen det gemensamma nätets handlingar. Endast uppmätta positiva spelutfall ger träningsprov.';show();
        return running?{status:'QUEUED'}:start();
    }
    async function qualifyDoomTrial(view,replay,token,stopped,report){
        const attempt=doomTrainAttempt,curriculumStage=languageSearch.curriculumStage,
            plan=O.doomReplayTraining(replay,Math.floor(attempt/3),{vocab:view.vocab,context:16});
        if(plan.selectedIndex===null)return null;
        doomTrainAttempt=(doomTrainAttempt+1)>>>0;
        const literals=plan.rows,indices=new Map(view.vocab.map((value,index)=>[value,index])),
            admitted=literals.every(row=>[...row.input,row.target].every(c=>indices.has(c)));
        need(admitted,'DOOM_POLICY_REPLAY_VOCABULARY_INVALID');
        const selected=literals[plan.selectedIndex],learningRate=[.01,.005,.0025][attempt%3],
            data={contexts:Uint16Array.from(literals.flatMap(row=>row.input.map(c=>indices.get(c)))),
                targets:Uint16Array.from(literals.map(row=>indices.get(row.target))),count:literals.length,context:16,vocab:[...view.vocab],groups:literals.map(()=>'replay')},
            train={contexts:Uint16Array.from(selected.input.map(c=>indices.get(c))),targets:Uint16Array.of(indices.get(selected.target)),
                count:1,context:16,vocab:[...view.vocab],groups:['replay']},
            opts={steps:1,learningRate,budgetMs:3000,shouldCancel:stopped},began=clock(),
            stats=doomLearningStats.last={attempt,role:plan.role,row:plan.selectedIndex,rows:literals.length,learningRate,
                result:'PREPARING',background:true,fitBefore:null,fitAfter:null,prepareMs:0,sgdMs:0,symbolMs:0,languageMs:0,mergeMs:0,qualificationMs:0,totalMs:0};
        doomLearningStats.attempts++;
        let trained=null;
        try{
        const guardData=await O.prepareDatasetAsync(learnerReplay(replay,view),{vocab:view.vocab,context:16,maxExamples:64},{isCancelled:stopped}),
            before=await scoreSharedPrimary(view,guardData.validation,{budgetMs:3000,shouldCancel:stopped});
        stats.prepareMs=Math.max(0,clock()-began);
        if(stopped()||before.status!=='PASS'){stats.result='BASELINE_INCOMPLETE';return null;}
        // This is a fit of measured outcome-selected labels. Independent
        // symbol/language panels below guard knowledge; replay-fit itself is
        // not an independent gameplay-performance validation.
        let stage=clock();
        const payload={vocab:[...view.vocab],context:16,train,validation:data},job=computeLane.start('train',view,payload,opts);
        trained=await numericWork('train',view,payload,opts,token,null,true,job,report);active(token);
        stats.sgdMs=Math.max(0,clock()-stage);stats.fitBefore=trained.before?.loss??null;stats.fitAfter=trained.after?.loss??null;
        if(stopped()||trained.status!=='PASS'||trained.metricsComplete!==true){stats.result='FIT_INCOMPLETE';return null;}
        if(!(trained.after.loss<trained.before.loss)){
            doomLearningStats.fitRejected++;stats.result='NO_FIT_GAIN';doomLearning='Spelprov: ingen behållen träningsvinst · samma spel fortsätter.';return null;}
        stage=clock();
        const after=await scoreSharedPrimary(trained.model,guardData.validation,{budgetMs:3000,shouldCancel:stopped}),
            identity=JSON.stringify([view.context,view.vocab,Array.from(guardData.validation.contexts),Array.from(guardData.validation.targets),guardData.validation.groups??[]]),
            anchors=identity===retentionIdentity&&retentionAnchors?{...retentionAnchors}:Object.fromEntries(Object.entries(before.groupedMetrics??{})
                .filter(([,group])=>group.examples>0&&Number.isFinite(group.loss)).map(([name,group])=>[name,group.loss])),
            gate=retention(before,after,guardData.validation.groups,anchors);
        stats.symbolMs=Math.max(0,clock()-stage);
        if(stopped()||after.status!=='PASS'||after.metricsComplete!==true||after.examples!==guardData.validation.count){stats.result='SYMBOL_INCOMPLETE';return null;}
        if(!gate.accepted||after.loss>before.loss+1e-10||before.accuracy===1&&after.accuracy!==1){
            doomLearningStats.symbolRejected++;stats.result='SYMBOL_PROTECTED';
            doomLearning='Spelprov avvisat · symbolkunskap skyddad; samma spel fortsätter.';return null;}
        stage=clock();
        const language=await protectSharedLanguage(view,trained.model,token,stopped,clock()+10000,true,replay,curriculumStage);
        stats.languageMs=Math.max(0,clock()-stage);
        if(stopped()||language.reason==='BUDGET'){stats.result='LANGUAGE_INCOMPLETE';return null;}
        if(!language.accepted){doomLearningStats.languageRejected++;stats.result='LANGUAGE_PROTECTED';doomLearning='Spelprov avvisat · bytekunskap skyddad; samma spel fortsätter.';return null;}
        doomLearningStats.qualified++;stats.result='READY';
        doomLearning='Spelprov validerat i bakgrunden · förbereder gemensam sparningsgräns.';
        return {trained:trained.model,language,primaryScore:after,retention:{identity,anchors},stats,
            event:{operation:'UTFALLSVALT SPELLÄRANDE',learningTask:'game',status:'PASS',updates:trained.updates,
                beforeLoss:trained.before.loss,afterLoss:trained.after.loss}};
        }catch(error){stats.result=stopped()?'CANCELLED':'ERROR';throw error;}
        finally{
            // A private worker result is never the merged live guest. Drop
            // its prepared owner; only the main writer adopts learned bands.
            if(trained)await settleCompute(trained,false);
            stats.qualificationMs=Math.max(0,clock()-began);stats.totalMs=stats.qualificationMs;
        }
    }
    async function applyDoomTrial(guest,view,trial,replay,token,stopped){
        const began=clock(),merged=await G.applyGuestLearningUpdateAsync(guest,view,trial.trained,{shouldCancel:stopped});active(token);
        trial.stats.mergeMs=Math.max(0,clock()-began);
        trial.stats.totalMs=trial.stats.qualificationMs+trial.stats.mergeMs;
        if(stopped())throw new Error('GEOMETRIC_CANCELLED');
        if(merged.model.language&&trial.language.anchorBefore&&trial.language.anchorAfter){
            const previous=merged.model.language.knowledgeAnchors??{};
            merged.model.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,
                Math.min(previous[name]??Infinity,trial.language.anchorBefore[name].loss,trial.language.anchorAfter[name].loss)]));
        }
        trial.stats.result='AWAITING_ACK';
        return {model:merged.model,replay,primaryScore:trial.primaryScore,retention:trial.retention,event:trial.event};
    }
    async function detachDoom(){
        stopDoomAI('CLOSED');
        available();if(closingGuest)return closingGuest;
        // A close request first drains the same live machine. If an earlier
        // save was interrupted, prepare rereads the acknowledged checkpoint
        // before detaching RAM; an uncertain write never authorizes overwrite.
        const close=async()=>{
            if(guestExecution){if(service?.kind==='guest')service.closeRequested=true;
                pause();try{await guestExecution;}catch{/* Recover only through verified prepare below. */}}
            idle();const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
            if(!isGuest())return {...status(),status:'PASS'};
            need(resumed&&!uncertain&&isGuest(),'GEOMETRIC_GUEST_REQUIRED');
            return perform(async token=>{
            await observeModelAsync(token);const candidate=await G.detachGuestAsync(model,{shouldCancel:()=>token!==generation||!visible||!hooks.isActive()});active(token);
            await commitSaved(candidate,O.cloneSession(session),token,{operation:'AVSLUTAT GÄSTPROGRAM',status:'PASS'});active(token);
            guestAsset=null;guestKernel=null;guestInputs=[];guestFrame=null;guestConsole='';hooks.guestFrame?.(null);hooks.guestMode?.(false);
            message='Spelets arbetsminne frigjort · namngivna filer, lärda vikter och övningsminne är kvar.';show();return {...status(),status:'PASS'};
            });
        };
        closingGuest=Promise.resolve().then(close);show();
        try{return await closingGuest;}finally{closingGuest=null;show();}
    }
    async function runGuest(options={}){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
        need(resumed&&!uncertain&&isGuest(),'GEOMETRIC_GUEST_REQUIRED');const seconds=options.budgetSeconds??0;
        need(Number.isFinite(seconds)&&seconds>=0&&seconds<=600,'GEOMETRIC_BUDGET_INVALID');
        const execution=perform(async token=>{
            const began=clock(),deadline=Math.min(liveControl?.deadline??Infinity,seconds?began+seconds*1000:Infinity),currentService=service={kind:'guest',running:true,pauseRequested:false,
                continuous:seconds===0,budgetSeconds:seconds,state:'RUNNING',activity:'PROGRAM',passes:0,acceptedPasses:0,growthAttempts:0,growths:0,
                retiredInstructions:0,attemptedUpdates:0,rasterPixels:0,rasterCalls:0,governor:null,frames:0,frameHz:0,gameTic:null,gameTicHz:null,checkpoints:0,cpuMs:0,elapsedMs:0,stopReason:'',checkpointUncertain:false,phase:null,scoringLabel:null};
            guestRateSamples=[];guestTicSamples=[];
            let committed=false,lastUpdate=-Infinity,stagedReplay=O.cloneSession(session);programRunning=true;hooks.continuous?.(true);show();
            const stageReplay=policy=>{
                if(!policy)return;
                const updated=O.updateDoomReplay(stagedReplay,policy.takeReplay());
                if(updated.status==='FULL')doomLearning='Övningsminnet är fullt · användarmaterialet behålls.';
                else stagedReplay=updated.session;
                policy.setReplayAvailable(stagedReplay.materials.some(row=>row.owner===O.DOOM_REPLAY_OWNER));
            };
            try{
                await observeModelAsync(token);await flush(token);active(token);stagedReplay=O.cloneSession(session);
                if(model.machine.assetBytes&&!guestAsset){const loaded=await assets(token),m=loaded.manifest;
                    need(m.assetBytes===model.machine.assetBytes&&m.assetSha256===model.machine.assetHash
                        &&m.ramBytes===model.machine.ramBytes&&m.clockHz===model.machine.clockHz,'GEOMETRIC_GUEST_ASSET_MISMATCH');guestAsset=loaded.asset;guestKernel=loaded.kernel??null;}
                hooks.serviceMotion?.('start');clearGeometry(token);
                while(true){
                const activePolicy=doomPolicy?.status().enabled?doomPolicy:null,
                    clockRevision=doomClockRevision,clockMode=activePolicy?doomClockMode:'realtime',
                    normalInputHandoff=clockMode==='realtime'&&(model.machine.assetBytes===4196020
                        ||currentService.clockMode==='training'||lastGuestExecution?.[0]===1),
                    view=activePolicy?await G.createGuestLearningViewAsync(model,{shouldCancel:()=>token!==generation}):null;
                currentService.clockMode=clockMode;
                const epochSession=session;
                let trial=null;
                const trialStopped=()=>token!==generation||!visible||!hooks.isActive()||currentService.pauseRequested
                    ||currentService.closeRequested||pending.length>0||!!liveControl?.query||clock()>=deadline
                    ||doomClockRevision!==clockRevision||doomPolicy!==activePolicy||!activePolicy?.status().enabled||session!==epochSession;
                const beginTrial=()=>{
                    if(!view||trial||trialStopped()||!activePolicy.trainingReady())return;
                    stageReplay(activePolicy);
                    const work=trial={cancelled:false,done:false,ready:false,result:null,promise:null};
                    const stopped=()=>work.cancelled||trialStopped();
                    doomLearningStats.running=true;doomLearningStats.ready=false;
                    currentService.backgroundTrials=(currentService.backgroundTrials??0)+1;
                    // Replay and all knowledge panels share this immutable
                    // trial input. New measured rows remain in the policy's
                    // bounded queue until the next trial or real boundary.
                    const replay=O.cloneSession(stagedReplay);
                    work.promise=(async()=>{
                        try{
                            const result=await qualifyDoomTrial(view,replay,token,stopped,currentService);
                            if(result&&!stopped()){work.result=result;work.ready=true;doomLearningStats.ready=true;}
                            else if(trial===work)trial=null;
                        }catch(error){
                            if(!stopped())doomLearning='Spelpositionen behålls · bakgrundsprovet avbröts: '+String(error.message||error);
                            if(trial===work)trial=null;
                        }finally{
                            work.done=true;
                            if(token===generation){doomLearningStats.running=false;show();}
                        }
                    })();
                };
                const finishTrial=async cancel=>{
                    const work=trial;if(!work)return;
                    if(cancel&&!work.done){work.cancelled=true;computeJob?.cancel('GEOMETRIC_CANCELLED');stopCausal();}
                    await work.promise;
                };
                try{
                const before=G.describe(model),retiredBefore=currentService.retiredInstructions,attemptedBefore=currentService.attemptedUpdates,
                    pixelsBefore=currentService.rasterPixels,callsBefore=currentService.rasterCalls,
                    observationsBefore=currentService.logicalObservations??0,markersBefore=currentService.geometryObservations??0,ticsBefore=currentService.actualGameTics??0;
                let result,decisionWork=null;
                try{
                result=await G.runProcessorAsync(model,{continuous:true,untilPause:true,yieldEvery:64,budgetMs:0,clockMode,
                    ...(normalInputHandoff?{normalInputHandoff:true}:{}),
                    ...(clockMode==='realtime'?{presentationHz:60}:{}),asset:guestAsset??undefined,kernel:guestKernel??undefined,
                    shouldPause:()=>currentService.pauseRequested||clock()>=deadline||pending.length>0||trial?.ready===true
                        ||doomClockRevision!==clockRevision||(doomPolicy?.status().enabled?doomPolicy:null)!==activePolicy||!!activePolicy?.expired(),
                    shouldCancel:()=>token!==generation||!visible||!hooks.isActive(),
                    ...(activePolicy?{onDecision:(event,{signal})=>decisionWork=(async()=>{
                        lastGuestExecution=event.observation.execution?[...event.observation.execution]:null;
                        currentService.gameTic=event.observation.gameTic;
                        guestTicSamples.push({time:clock(),gameTic:event.observation.gameTic});if(guestTicSamples.length>256)guestTicSamples.shift();
                        // A material/query handoff suspends this decision;
                        // explicit PAUSA/manual takeover revokes the policy.
                        const internal=()=>token===generation&&(!currentService.pauseRequested||!!liveControl?.query&&!liveControl.stopRequested)&&!currentService.closeRequested
                            &&clock()<deadline&&activePolicy.status().enabled,
                            handoff=()=>internal()&&(signal.aborted||trial?.ready===true||doomClockRevision!==clockRevision||pending.length>0||!!liveControl?.query),
                            policySignal={get aborted(){return signal.aborted&&!internal();}};
                        try{const response=await activePolicy.decide(event,undefined,{signal:policySignal,
                            withPredictor:run=>G.withPrimaryPredictorAsync(view,run,{budgetMs:3000,maxPredictions:2,
                                shouldCancel:()=>signal.aborted||trial?.ready===true||doomClockRevision!==clockRevision||pending.length>0||currentService.pauseRequested||!activePolicy.status().enabled})});
                            if(handoff())return {events:activePolicy.suspend(),stop:true};beginTrial();show();return response;}
                        catch(error){if(handoff())return {events:activePolicy.suspend(),stop:true};
                            const events=activePolicy.stop(signal.aborted?'PAUSED':String(error.message||error));doomLearning='AI-provet stoppades; spel och lärda vikter behålls.';return {events,stop:true};}
                    })()}:{}),
                    inputEvents:available=>{active(token);return guestInputs.splice(0,Math.min(available,guestInputs.length));},
                    onFrame:frame=>{active(token);guestFrame={sequence:frame.sequence,width:frame.width,height:frame.height,stride:frame.stride,format:frame.format,
                            ...(Number.isInteger(frame.gameTic)?{gameTic:frame.gameTic}:{})};
                        currentService.frames++;currentService.gameTic=guestFrame.gameTic??null;
                        guestRateSamples.push({time:clock(),gameTic:guestFrame.gameTic});
                        if(!activePolicy&&Number.isInteger(guestFrame.gameTic)){
                            guestTicSamples.push({time:clock(),gameTic:guestFrame.gameTic});if(guestTicSamples.length>256)guestTicSamples.shift();}
                        // Keep only bounded recent callback evidence, separate
                        // from the cumulative completed-frame counter.
                        if(guestRateSamples.length>256)guestRateSamples.shift();
                        hooks.guestFrame?.(frame);},
                    onConsole:text=>{active(token);guestConsole=String(text).slice(-4096);if(clock()-lastUpdate>=100){lastUpdate=clock();show();}},
                    onProgress:event=>{if(token!==generation)return;currentService.retiredInstructions=retiredBefore+event.retiredInstructions;
                        if(event.retiredInstructions>0&&lastFile?.matchesModel)lastFile={...lastFile,matchesModel:false};
                        if(event.finalizing){currentService.activity='SAVING';message='Sparar samma modell, spelposition och filer…';}
                        currentService.nativeMemoryBytes=event.nativeMemoryBytes??0;
                        currentService.rasterPixels=pixelsBefore+(event.rasterPixels??0);currentService.rasterCalls=callsBefore+(event.rasterCalls??0);
                        currentService.governor=event.governor??null;
                        currentService.logicalObservations=observationsBefore+(event.logicalObservations??0);
                        currentService.geometryObservations=markersBefore+(event.geometryObservations??0);
                        currentService.actualGameTics=ticsBefore+(event.actualGameTics??0);
                        currentService.guestTimings=event.timings?{...event.timings}:null;
                        currentService.attemptedUpdates=attemptedBefore+event.attemptedInstructions;currentService.cpuMs=clock()-began;currentService.elapsedMs=currentService.cpuMs;
                        if(event.finalizing||clock()-lastUpdate>=100){lastUpdate=clock();show();}},
                    ...(typeof hooks.geometryPhase==='function'?{onGeometryPhase:event=>{active(token);
                        need(event?.verified===true&&event.scene,'GEOMETRIC_UNVERIFIED_PHASE');if(event.pagedMemory)currentService.pagedMemory={...event.pagedMemory};hooks.geometryPhase({...event,processor:true});}}:{})});
                }catch(error){await finishTrial(true);throw error;}
                if(decisionWork)await decisionWork;active(token);const after=G.describe(result.model);
                // A proposal can finish before the kernel's interrupt poll,
                // yet its returned keys may never have reached the guest.
                // Clear pending credit on the actual internal drain as well.
                if(activePolicy?.status().enabled&&(trial?.ready||doomClockRevision!==clockRevision||pending.length>0||liveControl?.query)
                    &&!currentService.closeRequested&&!liveControl?.stopRequested)activePolicy.suspend();
                lastGuestExecution=result.observation?.execution?[...result.observation.execution]:null;
                need(['hidden','vocabulary','steps','seed','rng'].every(key=>before[key]===after[key]),'GEOMETRIC_PROGRAM_CHANGED_LEARNER');
                need(result.status==='PASS','GEOMETRIC_GUEST_INCOMPLETE');
                currentService.retiredInstructions=retiredBefore+result.retiredInstructions;
                currentService.attemptedUpdates=attemptedBefore+result.attemptedInstructions;
                currentService.rasterPixels=pixelsBefore+(result.rasterPixels??0);currentService.rasterCalls=callsBefore+(result.rasterCalls??0);
                currentService.governor=result.governor??null;
                currentService.lastGuestReceipt=result.receipt?structuredClone(result.receipt):null;
                currentService.logicalObservations=observationsBefore+(result.receipt?.logicalObservations??0);
                currentService.geometryObservations=markersBefore+(result.receipt?.geometryObservations??0);
                currentService.actualGameTics=ticsBefore+(result.receipt?.actualGameTics??0);
                currentService.cpuMs=clock()-began;currentService.elapsedMs=currentService.cpuMs;
                if(activePolicy?.expired())stopDoomAI('LIMIT');
                if(clock()>=deadline)stopDoomAI('BUDGET');
                if(['HALTED','TRAP','EXIT'].includes(result.stopReason))stopDoomAI('GAME_STOPPED');
                if(result.stopReason==='OBSERVATION_UNAVAILABLE'){stopDoomAI('OBSERVATION_UNAVAILABLE');doomLearning='Öppna Doom igen för programmets nya spelobservationer. Nuvarande spel fortsätter manuellt.';}
                if(result.stopReason==='INPUT_BACKPRESSURE'){stopDoomAI('INPUT_BACKPRESSURE');doomLearning='AI-provet släppte styrningen eftersom tangentkön var full. Spelpositionen behålls.';}
                if(result.stopReason==='FAST_TRAINING_UNSUPPORTED'){
                    stopDoomAI('FAST_TRAINING_UNSUPPORTED');doomClockMode='realtime';doomClockRevision++;
                    doomLearning='Stäng och öppna Doom igen efter omstart för snabb träning. Samma spel fortsätter manuellt i normal hastighet.';
                }
                const decisionBoundary=result.stopReason==='DECISION',policyBoundary=(doomPolicy?.status().enabled?doomPolicy:null)!==activePolicy,
                    clockBoundary=doomClockRevision!==clockRevision,
                    fileCommit=result.stopReason==='FILE_COMMIT',materialBoundary=!currentService.pauseRequested&&clock()<deadline&&pending.length>0
                    &&!['HALTED','TRAP','EXIT'].includes(result.stopReason),
                    learningBoundary=trial?.ready===true&&!trialStopped()&&!fileCommit;
                await finishTrial(!learningBoundary);active(token);
                stageReplay(activePolicy);
                currentService.stopReason=currentService.pauseRequested?'PAUSED':clock()>=deadline?'BUDGET':materialBoundary?'MATERIAL_BOUNDARY':clockBoundary?'CLOCK_MODE_BOUNDARY':learningBoundary?'LEARNING_READY':result.stopReason;
                currentService.activity='SAVING';show();
                // Rejected or pending trials never reach this boundary. Only
                // a qualified update or an actual command/file/pause drains
                // the live CPU. Merge against THIS latest exported guest.
                let learned=null;
                const mayLearn=()=>token===generation&&!currentService.pauseRequested&&!currentService.closeRequested
                    &&doomClockRevision===clockRevision&&clock()<deadline&&pending.length===0&&!liveControl?.query&&activePolicy?.status().enabled;
                try{if(learningBoundary&&view&&mayLearn()){
                    currentService.learningDrains=(currentService.learningDrains??0)+1;
                    learned=await applyDoomTrial(result.model,view,trial.result,stagedReplay,token,()=>!mayLearn());
                }}
                catch(error){active(token);doomLearning='Spelpositionen behålls · lärprovet avbröts: '+String(error.message||error);
                    learned=null;}
                const closing=!!currentService.closeRequested,stopped=closing?await G.detachGuestAsync(learned?.model??result.model,{shouldCancel:()=>token!==generation||!visible||!hooks.isActive()}):learned?.model??result.model;
                let candidate=await preparePrimary(stopped,token);active(token);
                const event={operation:closing?'AVSLUTAT GÄSTPROGRAM':'GEOMETRISKT PROGRAM',status:result.status,stopReason:currentService.stopReason,
                    retiredInstructions:result.retiredInstructions,elapsedMs:result.cpuMs,pc:result.processor.pc,ramBytes:result.processor.ramBytes,...(fileCommit?{fileCommit:true}:{})};
                if(learned){
                    let saved=null;
                    try{saved=await commitSaved(candidate,stagedReplay,token,learned.event,Infinity,mayLearn);}
                    catch(error){active(token);if(error.message!=='GEOMETRIC_CANCELLED'||uncertain||mayLearn()){
                        if(learned.event){if(doomLearningStats.last)doomLearningStats.last.result=uncertain?'SAVE_UNCERTAIN':'SAVE_FAILED';doomLearning='Speluppdateringen har ingen verifierad sparningsbekräftelse.';}
                        throw error;}}
                    if(!saved){
                        candidate=await preparePrimary(closing?await G.detachGuestAsync(result.model):result.model,token);active(token);
                        await commitPending(candidate,token,event,false,stagedReplay);
                        if(learned.event){if(doomLearningStats.last)doomLearningStats.last.result='NOT_RETAINED';doomLearning='Spelprovet behölls inte · aktuell spelposition sparad.';}
                    }else if(learned.primaryScore){
                        retentionIdentity=learned.retention.identity;retentionAnchors={...learned.retention.anchors};
                        acceptedRetention(learned.primaryScore);
                    }
                }
                else await commitPending(candidate,token,event,!closing&&candidate!==stopped,stagedReplay);active(token);
                committed=true;currentService.checkpoints++;
                await flush(token);active(token);stagedReplay=O.cloneSession(session);
                message=closing?'Spelets arbetsminne frigjort · namngivna filer, lärda vikter och övningsminne är kvar.'
                    :'Gästprogrammets register, arbetsminne och samma lärda modell sparade tillsammans.';
                hooks.recordOperation?.({kind:'geometric-program',cpuMs:result.cpuMs,units:result.retiredInstructions,errors:result.stopReason==='TRAP'?1:0});
                if((learningBoundary||materialBoundary||fileCommit||decisionBoundary||policyBoundary||doomClockRevision!==clockRevision||['OBSERVATION_UNAVAILABLE','INPUT_BACKPRESSURE','FAST_TRAINING_UNSUPPORTED'].includes(result.stopReason))
                    &&!['HALTED','TRAP','EXIT'].includes(result.stopReason)&&!currentService.pauseRequested&&clock()<deadline&&isGuest()){
                    currentService.activity='PROGRAM';currentService.stopReason='';show();continue;
                }
                if(currentService.pauseRequested)currentService.stopReason='PAUSED';
                else if(clock()>=deadline)currentService.stopReason='BUDGET';
                return {...status(),status:'PASS'};
                }finally{
                    await finishTrial(true);
                    if(token===generation){doomLearningStats.running=false;doomLearningStats.ready=false;}
                    if(view)G.releaseGuestLearningView(view);
                }
                }
            }catch(error){currentService.stopReason=token!==generation?'CANCELLED':String(error.message||error);currentService.checkpointUncertain=uncertain;throw error;}
            finally{
                currentService.running=false;currentService.state='PAUSED';currentService.elapsedMs=clock()-began;
                if(token===generation){programRunning=false;clearGeometry(token);hooks.serviceMotion?.('stop');hooks.continuous?.(false);
                    if(!committed&&isGuest())restoreGuestFrame();show();}
            }
        });
        guestExecution=execution;show();
        try{return await execution;}finally{if(guestExecution===execution)guestExecution=null;show();}
    }
    async function numericWork(kind,source,data,options,token,yieldControl=null,allowFallback=true,providedJob=null,report=service){
        active(token);const began=clock();
        const inline=(opts=options)=>kind==='grow'?G.growCandidateAsync(source,data,opts):G.trainAsync(source,data,opts);
        // Injected clocks belong to deterministic local callers. Production
        // browser work uses the same core in one private, bounded worker;
        // callback functions stay here and are never serialized as model data.
        const job=providedJob??(hooks.now?null:computeLane.start(kind,source,data,options));
        if(!job){need(allowFallback,'GEOMETRIC_COMPUTE_WORKER_UNAVAILABLE');if(report)report.executionLane='inline';return inline();}
        computeJob=job;if(report){report.executionLane='worker';report.workerInputArrayBytes=job.inputArrayBytes??null;}
        try{
            const result=await job.promise;active(token);
            need(!service?.pauseRequested&&!report?.pauseRequested,'GEOMETRIC_CANCELLED');
            const boundDescription=job.admittedDescriptionFor?.(result.model);
            if(boundDescription)admittedDescriptions.set(result.model,boundDescription);
            else{
                // A fresh worker await already left the renderer free. Only
                // an actual second full admission needs a paint boundary;
                // an independently bound report adds no such blocking work.
                if(yieldControl)await yieldControl();active(token);
                need(!service?.pauseRequested&&!report?.pauseRequested,'GEOMETRIC_CANCELLED');
                if(result.model.files?.pages.length){
                    const admitted=await G.admitModelAsync(result.model,
                        {shouldCancel:()=>token!==generation||!visible||!hooks.isActive()||service?.pauseRequested||report?.pauseRequested});
                    result.model=admitted.model;admittedDescriptions.set(result.model,admitted.description);
                }else G.validateModel(result.model);
            }
            active(token);computeResults.set(result,job);
            if(report){report.residentTrials=(report.residentTrials??0)+(job.resident?1:0);
                report.residentReuses=(report.residentReuses??0)+(job.sourceReused?1:0);}
            return result;
        }catch(error){
            active(token);
            if(allowFallback&&error.computeBeforeWork===true&&job.started===false){
                if(report){report.executionLane='inline';report.computeFallbacks=(report.computeFallbacks??0)+1;}
                const remaining=options.budgetMs?Math.max(.001,options.budgetMs-(clock()-began)):0;
                return inline({...options,budgetMs:remaining});
            }
            throw error;
        }finally{if(computeJob===job){computeJob=null;if(report)report.workerInputArrayBytes=0;}}
    }
    async function start(options={}){
        options={...options};
        need(!liveControl&&!liveExecution,'GEOMETRIC_BUSY');
        need(options.guestMode===undefined||typeof options.guestMode==='boolean','GEOMETRIC_GUEST_MODE_INVALID');
        need(options.causalLanguage===undefined||typeof options.causalLanguage==='boolean','GEOMETRIC_LANGUAGE_OPTIONS_INVALID');
        const seconds=options.budgetSeconds??0;
        need(Number.isFinite(seconds)&&seconds>=0&&seconds<=600,'GEOMETRIC_BUDGET_INVALID');
        const control={study:options.liveScene===true,stopRequested:false,cancelled:false,desiredGuest:options.guestMode??null,query:null,
            transition:null,commandError:null,started:false,deadline:seconds?clock()+seconds*1000:Infinity};
        liveControl=control;show();
        const execute=async()=>{
            let result={status:'PASS'};
            const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
            if(options.liveScene&&!control.cancelled&&!control.stopRequested){
                studio.warmStudent();
                textMemory?.start();
            }
            while(control===liveControl&&!control.cancelled&&visible&&hooks.isActive()){
                if((control.stopRequested||clock()>=control.deadline)&&control.desiredGuest!==false)break;
                if(control.desiredGuest!==null){
                    const target=control.desiredGuest;
                    control.transition=target?'load':'close';show();
                    try{result=target?await installDoom(control):await detachDoom();}
                    catch(error){
                        if(error.message==='GEOMETRIC_CANCELLED'&&!uncertain&&!control.cancelled&&visible&&hooks.isActive()
                            &&(control.stopRequested||control.desiredGuest!==target)){
                            result={status:'CANCELLED'};
                        }else{
                        if(uncertain||!control.started||control.cancelled||!visible||!hooks.isActive())throw error;
                        control.commandError=String(error.message||error);
                        message=target&&control.commandError==='MODEL_STORE_FULL'
                            ?'Doom kunde inte öppnas: spararkivet är fullt. Samma modell fortsätter arbeta.'
                            :control.commandError;hooks.notice?.(message);
                        }
                    }finally{if(control===liveControl)control.transition=null;}
                    if(control.cancelled||!visible||!hooks.isActive())break;
                    if(control.desiredGuest===target)control.desiredGuest=null;
                    if(control.stopRequested&&control.desiredGuest!==false)break;
                    if(control.desiredGuest!==null)continue;
                }
                if(control.stopRequested||clock()>=control.deadline)break;
                if(control.query){
                    const query=control.query;control.transition='query';show();
                    try{result=query.kind==='matrix'?await reserveMatrixOnce(query.settings,control,query)
                        :query.kind==='factor-learning'?await enableFactorLearningOnce(control,query)
                        :query.kind==='language-init'?await enableLanguageOnce(query.settings,control,query)
                        :query.kind==='language-generate'?await generateLanguageOnce(query.prompt,control,query)
                        :await predictOnce(undefined,control,query);}
                    catch(error){
                        if(uncertain||control.cancelled||!visible||!hooks.isActive())throw error;
                        control.commandError=String(error.message||error);message=control.commandError;hooks.notice?.(message);
                    }finally{if(control.query===query)control.query=null;if(control===liveControl)control.transition=null;}
                    if(control.stopRequested||control.cancelled||!visible||!hooks.isActive())break;
                    continue;
                }
                // A superseding command during migration remains queued in
                // this same machine lifetime. Cancellation of this small
                // boundary operation must not terminate the main run loop.
                if(options.causalLanguage&&!isGuest()&&!model.language&&!control.languageAttempted){
                    control.languageAttempted=true;control.transition='language-init';show();
                    try{result=await enableLanguageOnce({},control,null);}
                    catch(error){
                        if(uncertain||control.cancelled||!visible||!hooks.isActive())throw error;
                        if(error.message==='GEOMETRIC_CANCELLED'&&(control.query||control.stopRequested||control.desiredGuest!==null))control.languageAttempted=false;
                        else{control.commandError=String(error.message||error);message=control.commandError;hooks.notice?.(message);}
                    }finally{if(control===liveControl)control.transition=null;}
                    if(control.stopRequested||control.cancelled||!visible||!hooks.isActive())break;
                    if(control.query||control.desiredGuest!==null)continue;
                }
                if(!isGuest()&&model.tensor?.schema===FactorizedTensor.MATRIX_SCHEMA&&!model.tensorBinding&&!model.tensor.memory.pages.length){
                    control.transition='factor-learning';show();
                    try{result=await enableFactorLearningOnce(control,null);}
                    catch(error){
                        if(error.message==='GEOMETRIC_CANCELLED'&&!uncertain&&!control.cancelled
                            &&(control.stopRequested||control.query||control.desiredGuest!==null))result={status:'CANCELLED'};
                        else throw error;
                    }finally{if(control===liveControl)control.transition=null;}
                    if(control.stopRequested||control.cancelled||!visible||!hooks.isActive())break;
                    if(control.query||control.desiredGuest!==null)continue;
                    if(result.status==='CANCELLED')break;
                }
                const remaining=Number.isFinite(control.deadline)?Math.max(0,(control.deadline-clock())/1000):0;
                control.started=true;control.materialBoundary=false;
                result=await (isGuest()?runGuest:learn)({...options,budgetSeconds:remaining});
                if(control.stopRequested&&control.desiredGuest===false&&!control.cancelled)continue;
                if(result.status==='CANCELLED'||control.stopRequested||control.cancelled)break;
                if(control.desiredGuest!==null)continue;
                if(control.query)continue;
                if(control.materialBoundary){control.materialBoundary=false;continue;}
                // A halted/trapped guest and an explicit finite pass limit
                // terminate normally; never spin on a zero-work halted job.
                break;
            }
            if(control===liveControl&&!control.cancelled&&visible&&hooks.isActive()&&!uncertain){
                // Input admitted during an asset/query await belongs to this
                // same lifetime too. Seal new input before its final flush;
                // stopping a read-only action must not strand knowledge in RAM.
                control.stopRequested=true;control.query=null;show();
                if(pending.length||coastPending||motionPending||rsiPending)await perform(async token=>{
                    if(pending.length)await flush(token);
                    else await commitSaved(G.cloneModel(model),O.cloneSession(session),token);
                    return {status:'PASS'};
                });
                // Closing remains a permitted cleanup while PAUSA drains,
                // including a close request received during that final save.
                if(control.desiredGuest===false&&isGuest()){
                    control.transition='close';show();
                    try{await detachDoom();}finally{control.transition=null;}
                }
            }
            return result;
        };
        const execution=execute();liveExecution=execution;let result;
        try{result=await execution;}
        catch(error){if(rsiPending)resetRSI();throw error;}
        finally{if(liveControl===control){computeLane.dispose('GEOMETRIC_CANCELLED');stopCausal('GEOMETRIC_CANCELLED',true);
            if(options.liveScene&&!control.cancelled)textMemory?.pause();
            liveControl=null;liveExecution=null;show();}}
        return {...result,...status(),status:result?.status??'PASS'};
    }
    async function learn(options={}){
        options={...options};
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;need(resumed&&!uncertain,'GEOMETRIC_RESUME_REQUIRED');
        if(isGuest())return runGuest(options);
        if(model.language)return learnKnowledge(options);
        return runPrimaryService(options);
    }
    // Both entry points execute the same primary train/matched-growth loop.
    // Maintenance computes one private trial from its captured source. Its
    // controller releases final selection only at a drained knowledge boundary;
    // the same Main owner remains the only checkpoint writer.
    async function runPrimaryService(options={},maintenance=null){
        const seconds=options.budgetSeconds??0,steps=options.steps??64,add=options.add,maxPasses=options.maxPasses??0,minDelta=options.minDelta??.0005;
        need(Number.isFinite(seconds)&&seconds>=0&&seconds<=600,'GEOMETRIC_BUDGET_INVALID');
        need(Number.isInteger(steps)&&steps>=1&&steps<=64,'GEOMETRIC_STEPS_INVALID');
        need(add===undefined||Number.isInteger(add)&&add>=1&&add<=8,'GEOMETRIC_GROWTH_INVALID');
        need(Number.isInteger(maxPasses)&&maxPasses>=0&&maxPasses<=64,'GEOMETRIC_PASSES_INVALID');
        need(Number.isFinite(minDelta)&&minDelta>=0&&minDelta<=1,'GEOMETRIC_DELTA_INVALID');
        const execute=async token=>{
            const began=clock(),deadline=Math.min(maintenance?.deadline??Infinity,seconds?began+seconds*1000:Infinity);
            const currentService={running:true,pauseRequested:false,continuous:seconds===0,budgetSeconds:seconds,
                state:'TRAINING',activity:'VALIDATING',phase:null,scoringLabel:null,sampleRound,rateIndex,trialLearningRate:null,
                trainRound,datasetCoverage:null,trialKind:'training',growthAttempts:0,lastGrowthReceipt:null,
                passes:0,acceptedPasses:0,growths:0,checkpoints:0,attemptedUpdates:0,transitions:0,samplingTransitions:0,executedTransitions:0,interruptedPasses:0,currentPassUpdates:0,
                initialValidationLoss:null,validationLoss:null,groupedMetrics:null,retention:null,retentionRejected:0,
                timings:null,lastTrialMs:null,cpuMs:0,elapsedMs:0,stopReason:'',checkpointUncertain:false,
                sharedLanguageGuardMs:0,numericalMs:0,
                residentTrials:0,residentReuses:0,checkpointPending:false,saveOverlapTrials:0,saveOverlapUpdates:0,
                saveOverlapProgressUpdates:0,saveOverlapScoreEvents:0,admissionOverlapTrials:0,admissionOverlapUpdates:0,
                admissionOverlapProgressUpdates:0,discardedOverlapProgressUpdates:0};
            if(maintenance){
                const previous=maintenance.service.primary??primaryMaintenanceState;
                if(previous)for(const key of ['passes','acceptedPasses','growthAttempts','growths','checkpoints','attemptedUpdates','transitions',
                    'samplingTransitions','executedTransitions','interruptedPasses','initialValidationLoss','validationLoss','cpuMs','retentionRejected',
                    'groupedMetrics','retention','lastGrowthReceipt','lastTrialMs','timings'])if(previous[key]!==undefined)currentService[key]=structuredClone(previous[key]);
                currentService.hidden=maintenance.source.hidden;currentService.steps=(admittedDescriptions.get(maintenance.source)??G.describe(maintenance.source)).steps;
                maintenance.service.primary=currentService;primaryMaintenanceState=currentService;
            }else service=currentService;
            if(liveControl&&!maintenance){
                const previous=liveControl.learningState;
                if(previous)for(const key of ['passes','acceptedPasses','growthAttempts','growths','checkpoints','attemptedUpdates','transitions',
                    'samplingTransitions','executedTransitions','interruptedPasses','initialValidationLoss','validationLoss','cpuMs','retentionRejected',
                    'languageTrials','languageAttemptedUpdates','languageTrainingLoss','languageValidationLoss','languageGroupedMetrics','languageRetention','lastLanguageDecision',
                    'languageGrowthAttempts','languageGrowths','lastLanguageGrowth'])if(previous[key]!==undefined)currentService[key]=previous[key];
                liveControl.learningState=currentService;
            }
            const passLimit=maxPasses?(maintenance?currentService.passes+maxPasses:maxPasses):0,
                pauseRequested=()=>currentService.pauseRequested||!!maintenance?.service.pauseRequested;
            const task=hooks.now?null:createCooperativeTask();
            let lastBoundary=clock();
            const boundary=async()=>{
                active(token);
                // Short metadata handoffs share one bounded UI slice. The
                // worker/admission await already leaves the browser free;
                // forcing a new timer/vblank after each sub-ms step creates
                // serial idle gaps without giving input more useful work.
                if(task&&clock()-lastBoundary>=4){await task.yield();lastBoundary=clock();}
                active(token);
            };
            const stopped=()=>token!==generation||!visible||!hooks.isActive()||pauseRequested()||maintenance&&!maintenance.wanted();
            let motion=false,lastProgressPaint=-Infinity,attached=!!maintenance,ahead=null,trialSequence=0,activeWorkId=null;
            if(!maintenance)hooks.continuous?.(true);
            // Numerical counters update for every phase/example. Inspector
            // text is painted at10Hz while verified geometry has its own
            // selected30/60/120Hz cadence and remains independent of this.
            const paintProgress=()=>{const time=clock();if(time-lastProgressPaint>=100){lastProgressPaint=time;show();}};
            const coreOptionsFor=(round,rate,learningRate,workId)=>({steps,learningRate,sampleRound:round,preserveWindow:true,
                yieldEvery:4,geometryHz:hooks.targetHz?.()??60,budgetMs:Math.min(15000,Math.max(.001,deadline-clock())),now:clock,
                validationExecution:hooks.now?'sequential':'auto',
                onProgress:event=>{if(token===generation){currentService.currentPassUpdates=event.updates;
                    if(ahead?.workId===workId){const delta=event.updates-(ahead.progressUpdates??0);ahead.progressUpdates=event.updates;
                        if(currentService.checkpointPending&&delta>0)currentService.saveOverlapProgressUpdates+=delta;
                        if(ahead.kind==='admission'&&ahead.waitingForGate&&delta>0)currentService.admissionOverlapProgressUpdates+=delta;}
                    currentService.activity=event.updates>=steps?'VALIDATING':'TRAINING';paintProgress();}},
                onScoreProgress:event=>{if(token===generation){
                    if(ahead?.workId===workId&&currentService.checkpointPending)currentService.saveOverlapScoreEvents++;
                    if(!event.concurrent||currentService.activity!=='TRAINING')currentService.activity='VALIDATING';
                    currentService.scoringLabel=event.phase;paintProgress();}},
                ...(!maintenance&&typeof hooks.geometryPhase==='function'?{onGeometryPhase:event=>{
                    active(token);need(!stopped(),'GEOMETRIC_CANCELLED');need(event?.verified===true&&event.scene,'GEOMETRIC_UNVERIFIED_PHASE');
                    currentService.activity=event.scoring?'VALIDATING':'TRAINING';currentService.phase=event.phase;currentService.scoringLabel=event.scoringLabel;
                    hooks.geometryPhase({...event,sampleRound:round,rateIndex:rate,learningRate,workId});paintProgress();
                }}:{}),shouldCancel:stopped});
            const commandWaiting=()=>pending.length>0||liveControl?.desiredGuest!==null&&liveControl?.desiredGuest!==undefined||!!liveControl?.query;
            async function discardAhead(){
                const next=ahead;if(!next)return;ahead=null;next.cancelled=true;
                // A planner may still be copying its bounded dataset. It has
                // no authority to start later after a command or head change.
                if(next.launchPromise)try{await next.launchPromise;}catch{/* Cancellation of a plan has no retained effect. */}
                (next.job??computeJob)?.cancel('GEOMETRIC_CANCELLED');
                try{const result=await next.promise;if(result)await settleCompute(result);}catch{/* An unadopted trial never changes the retained head. */}
                if(next.kind==='admission')currentService.discardedOverlapProgressUpdates+=next.progressUpdates??0;
                currentService.currentPassUpdates=0;
            }
            function withAdmissionOverlap(opts,context){
                if(!maintenance&&!hooks.now)opts.onCandidateReady=(metadata,startNext)=>beginRetainedAhead(metadata,startNext,context);
                return opts;
            }
            const learningInputs=(source,round,weights)=>({session:O.serializeSession(session),vocab:[...source.vocab],
                context:source.context,maxExamples:MAX_EXAMPLES,trainRound:round,focus:O.DOMAINS.map(name=>weights?.[name]??1)});
            function beginRetainedAhead(metadata,startNext,previous){
                // Only an ordinary completed trial whose scalar loss already
                // rules out acceptance can propose one next trial from S.
                // The scalar metadata is tentative here. Full parent
                // admission and the normal retention gate still decide A.
                if(maintenance||ahead||hooks.now||activeWorkId!==previous.workId||previous.source!==model||stopped()||commandWaiting()
                    ||growthPending||rejectedSinceGrowth+1>=4&&model.hidden<MAX_HIDDEN
                    ||passLimit&&currentService.passes+1>=passLimit||clock()>=deadline||trainRound>=0xffffffff
                    ||metadata?.status!=='PASS'||metadata.metricsComplete!==true||!Number.isFinite(metadata.before?.loss)
                    ||!Number.isFinite(metadata.after?.loss)||metadata.after.loss+minDelta<metadata.before.loss)return;
                const nextFocus=metadata.trainingFeedback?O.collectFeedback(previous.data.train,metadata.trainingFeedback).focus:focus,
                    sampling=P.rejectedSampling({sampleRound:previous.sampleRound,rateIndex:previous.rateIndex},options.learningRate!==undefined),
                    learningRate=P.selectLearningRate(sampling,options.learningRate),revision=session.revision,
                    next={kind:'admission',data:null,revision,trainRound:previous.trainRound+1,...sampling,learningRate,
                        source:model,adopted:null,fromWorkId:previous.workId,workId:token+':'+(++trialSequence),began:clock(),
                        waitingForGate:true,progressUpdates:0,cancelled:false,job:null,launchPromise:null,promise:null};
                ahead=next;
                const planTask=createCooperativeTask(),cancelled=()=>next.cancelled||stopped()||commandWaiting()
                    ||next.source!==model||revision!==session.revision||clock()>=deadline;
                next.launchPromise=(async()=>{
                    try{
                        // Capture every deterministic O input by value before
                        // its own synchronous snapshot and first task yield.
                        next.inputs=learningInputs(next.source,next.trainRound,nextFocus);
                        next.data=await O.prepareDatasetAsync(learnerReplay(session),{vocab:model.vocab,context:model.context,maxExamples:MAX_EXAMPLES,
                            trainRound:next.trainRound,...(nextFocus?{focus:nextFocus}:{})},{yieldControl:()=>planTask.yield(),isCancelled:cancelled});
                        active(token);if(cancelled())return null;
                        next.context={source:next.source,data:next.data,trainRound:next.trainRound,
                            sampleRound:next.sampleRound,rateIndex:next.rateIndex,workId:next.workId};
                        next.options=withAdmissionOverlap({...coreOptionsFor(next.sampleRound,next.rateIndex,learningRate,next.workId),
                            shouldCancel:()=>next.cancelled||stopped()||clock()>=deadline},next.context);
                        const job=await startNext(next.data,next.options);
                        next.job=job;if(!job)return null;
                        if(cancelled()){job.cancel('GEOMETRIC_CANCELLED');return null;}
                        currentService.currentPassUpdates=next.progressUpdates;
                        currentService.admissionOverlapTrials++;
                        return job;
                    }catch(error){
                        if(cancelled()&&['OMNI_CANCELLED','GEOMETRIC_CANCELLED'].includes(error.message))return null;
                        throw error;
                    }finally{planTask.close();}
                })();
                next.promise=next.launchPromise.then(job=>job?numericWork('train',next.source,next.data,next.options,token,null,false,job):null);
                next.promise.catch(()=>{});
            }
            async function promoteRetainedAhead(previousResult,workId){
                const next=ahead;if(next?.kind!=='admission'||next.fromWorkId!==workId)return;
                const job=await next.launchPromise;active(token);
                let reusable=!!job&&!next.cancelled&&next.source===model&&next.revision===session.revision&&next.trainRound===trainRound
                    &&next.sampleRound===sampleRound&&next.rateIndex===rateIndex&&!growthPending&&!stopped()&&!commandWaiting()
                    &&clock()<deadline&&(!maxPasses||currentService.passes<passLimit);
                if(reusable){
                    // O is deterministic and these buffers are private. The
                    // same complete inputs imply byte-identical splits and
                    // coverage; rebuilding them would repeat the same work
                    // and introduce another idle UI turn at every handoff.
                    reusable=sameLearningPlan(next.inputs,learningInputs(model,trainRound,focus))
                        &&next.learningRate===P.selectLearningRate({sampleRound,rateIndex},options.learningRate);
                }
                if(!reusable){await discardAhead();return;}
                // This is the final A verdict. Its earlier worker rewind was
                // only a technical release of the private numerical owner.
                await settleCompute(previousResult);active(token);
                if(stopped()||commandWaiting()||next.source!==model||next.revision!==session.revision||clock()>=deadline){await discardAhead();return;}
                next.waitingForGate=false;next.adopted=model;
            }
            async function beginAhead(candidate,previousResult){
                const job=computeResults.get(previousResult);
                // Only an ordinary, same-shape pass can get one trial ahead.
                // Structural growth, commands, material and deadlines keep
                // their existing single-owner handoff boundary.
                if(maintenance||hooks.now||!job?.resident||stopped()||commandWaiting()||growthPending
                    ||acceptedSinceGrowth+1>=4&&candidate.hidden<MAX_HIDDEN
                    ||passLimit&&currentService.passes>=passLimit||clock()>=deadline
                    ||candidate.hidden!==model.hidden||candidate.scene.geometry.count!==model.scene.geometry.count)return;
                await settleCompute(previousResult);
                active(token);if(stopped()||commandWaiting()||clock()>=deadline)return;
                const sampling=P.acceptedSampling({sampleRound,rateIndex},options.learningRate!==undefined),
                    learningRate=P.selectLearningRate(sampling,options.learningRate),revision=session.revision;
                let ds;
                try{ds=await O.prepareDatasetAsync(learnerReplay(session,candidate),{vocab:candidate.vocab,context:candidate.context,maxExamples:MAX_EXAMPLES,
                    trainRound,...(focus?{focus}:{})},{yieldControl:boundary,isCancelled:stopped});}
                catch(error){active(token);if(stopped()&&error.message==='OMNI_CANCELLED')return;throw error;}
                active(token);if(stopped()||commandWaiting()||clock()>=deadline)return;
                const next={kind:'save',data:ds,revision,trainRound,...sampling,learningRate,source:candidate,adopted:null,
                    workId:token+':'+(++trialSequence),began:clock(),promise:null,cancelled:false};
                ahead=next;currentService.saveOverlapTrials++;
                next.promise=numericWork('train',candidate,ds,{...coreOptionsFor(next.sampleRound,next.rateIndex,learningRate,next.workId),
                    shouldCancel:()=>next.cancelled||stopped()},token,null,false).then(result=>{
                        if(ahead===next&&currentService.checkpointPending){hooks.geometryHold?.('AWAITING_SAVE');currentService.activity='SAVING';paintProgress();}
                        return result;
                    });
                next.promise.catch(()=>{});
            }
            try{
                if(!maintenance)clearGeometry(token);
                if(!maintenance){
                    const expanded=await prepareContext(model,token);
                    if(expanded!==model||!lastFile?.matchesModel)await commitSaved(expanded===model?G.cloneModel(model):expanded,O.cloneSession(session),token);
                    active(token);hooks.serviceMotion?.('start',{budgetSeconds:seconds});motion=true;
                }
                while(true){
                    if(maintenance&&stopped()){currentService.stopReason=pauseRequested()?'PAUSED':'COMMAND';break;}
                    let trialSource=maintenance?.source??model,trialReplay=maintenance?.replay??session;
                    const reusable=ahead&&ahead.adopted===model&&ahead.revision===session.revision&&ahead.trainRound===trainRound
                        &&ahead.sampleRound===sampleRound&&ahead.rateIndex===rateIndex&&!growthPending&&!stopped()&&!commandWaiting()
                        &&clock()<deadline&&(!maxPasses||currentService.passes<passLimit);
                    if(ahead&&!reusable)await discardAhead();
                    const preparedTrial=reusable?ahead:null;
                    if(preparedTrial)ahead=null;
                    need(hooks.canObserveModel?.()!==false,'GEOMETRIC_SHARED_STATE_REPLACED');
                    if(!preparedTrial){
                    // Keep the last admitted trial pose while the next pass is
                    // prepared. It remains a trial and never becomes model input.
                    if(!maintenance)hooks.geometryHold?.('PREPARING');
                    await boundary();
                    active(token);if(!maintenance){await reservePrimary(token);active(token);await flush(token);}active(token);
                    if(!maintenance&&primaryDirty){currentService.activity='SAVING';show();
                        await commitSaved(G.cloneModel(model),O.cloneSession(session),token);active(token);currentService.checkpoints++;}
                    if(pauseRequested()){currentService.stopReason='PAUSED';break;}
                    if(clock()>=deadline){currentService.stopReason='BUDGET';break;}
                    if(passLimit&&currentService.passes>=passLimit){currentService.stopReason='PASS_LIMIT';break;}
                    // This function owns the model until it yields to a
                    // command or another writer. The shared scene is a mirror,
                    // not a reason to clone and re-admit its archive per pass.
                    need(hooks.canObserveModel?.()!==false,'GEOMETRIC_SHARED_STATE_REPLACED');
                    if(!attached){if(task)await observeModelAsync(token);else observeModel();attached=true;}
                    await boundary();
                    }
                    if(!maintenance){trialSource=model;trialReplay=session;}
                    let ds;
                    try{ds=preparedTrial?preparedTrial.data:task?await O.prepareDatasetAsync(learnerReplay(trialReplay,trialSource),{vocab:trialSource.vocab,context:trialSource.context,maxExamples:MAX_EXAMPLES,trainRound,...(focus?{focus}:{})},
                        {yieldControl:boundary,isCancelled:stopped}):maintenance?O.prepareDataset(learnerReplay(trialReplay,trialSource),
                            {vocab:trialSource.vocab,context:trialSource.context,maxExamples:MAX_EXAMPLES,trainRound,...(focus?{focus}:{})}):dataset();}
                    catch(error){if(error.message==='OMNI_CANCELLED')throw new Error('GEOMETRIC_CANCELLED');throw error;}
                    active(token);if(pauseRequested()){currentService.stopReason='PAUSED';break;}
                    const learningRate=P.selectLearningRate({sampleRound,rateIndex},options.learningRate),round=sampleRound,rate=rateIndex,
                        growthTrial=growthPending&&trialSource.hidden<MAX_HIDDEN,usedTrainRound=trainRound;
                    currentService.sampleRound=round;currentService.rateIndex=rate;currentService.trialLearningRate=learningRate;
                    currentService.ratePhase=options.learningRate!==undefined?'FIXED':P.samplingPhase({sampleRound:round,rateIndex:rate});
                    currentService.trainRound=usedTrainRound;currentService.datasetCoverage=ds.stats.trainCoverage;
                    currentService.trialKind=growthTrial?'growth':'training';
                    currentService.activity='VALIDATING';currentService.phase=null;currentService.scoringLabel='before';
                    const remaining=deadline-clock();if(remaining<=0){currentService.stopReason='BUDGET';break;}
                    const workId=preparedTrial?.workId??token+':'+(++trialSequence),
                        trialContext=preparedTrial?.context??{source:trialSource,data:ds,trainRound:usedTrainRound,sampleRound:round,rateIndex:rate,workId},
                        coreOptions=coreOptionsFor(round,rate,learningRate,workId);
                    activeWorkId=workId;
                    if(!growthTrial)withAdmissionOverlap(coreOptions,trialContext);
                    let trained,growthReceipt=null;const trialBegan=preparedTrial?.began??clock();
                    try{
                    if(growthTrial){
                        // A growth comparison owns this entire iteration. Its
                        // matched control is already the ordinary learner;
                        // running that learner once more would duplicate work.
                        const reason=growthReason;growthPending=false;growthReason=null;acceptedSinceGrowth=0;rejectedSinceGrowth=0;
                        need(currentService.growthAttempts<0xffffffff,'GEOMETRIC_GROWTH_ATTEMPTS_EXHAUSTED');currentService.growthAttempts++;
                        const growthStep=add??P.selectGrowthStep(currentService.growthAttempts-1),wanted=Math.min(MAX_HIDDEN,trialSource.hidden+growthStep),
                            required=G.requiredPoints(wanted,trialSource.vocab.length,trialSource.machine,trialSource.context);
                        growthReceipt=currentService.lastGrowthReceipt={status:'RUNNING',scheduledBy:reason,matched:false,accepted:false,acceptedReason:'RUNNING',
                            beforeLoss:null,controlLoss:null,candidateLoss:null,afterLoss:null,widthBefore:trialSource.hidden,widthCandidate:wanted,widthRetained:trialSource.hidden,
                            pointsBefore:trialSource.scene.geometry.count,pointsCandidate:trialSource.scene.geometry.count,pointsRetained:trialSource.scene.geometry.count,
                            trainRound:usedTrainRound,sampleRound:round,learningRate,requestedAdd:growthStep,updates:0};
                        let largerScene;
                        if(required>trialSource.scene.geometry.count&&hooks.ensureCapacity){const capacity=await hooks.ensureCapacity(required);active(token);
                            if(capacity?.geometry?.count>=required)largerScene=capacityScene(trialSource,capacity);}
                        active(token);
                        const growthRemaining=deadline-clock();
                        if(growthRemaining<=0){growthReceipt.status='BUDGET';growthReceipt.acceptedReason='BUDGET';currentService.passes++;currentService.elapsedMs=clock()-began;currentService.stopReason='BUDGET';break;}
                        if(required<=trialSource.scene.geometry.count||largerScene?.geometry?.count>=required){
                            growthReceipt.pointsCandidate=largerScene?.geometry?.count??trialSource.scene.geometry.count;
                            trained=await numericWork('grow',trialSource,ds,{...coreOptions,budgetMs:Math.min(15000,growthRemaining),add:wanted-trialSource.hidden,...(largerScene?{scene:largerScene}:{})},token,boundary,true,null,currentService);
                        }else trained={model:trialSource,status:'NO_CAPACITY',metricsComplete:false,updates:0};
                    }else trained=preparedTrial?await preparedTrial.promise:await numericWork('train',trialSource,ds,coreOptions,token,boundary,true,null,currentService);
                    }catch(error){
                        if(!maintenance)clearGeometry(token);
                        if(growthReceipt){growthReceipt.status='CANCELLED';growthReceipt.acceptedReason='CANCELLED';}
                        if(error.message==='GEOMETRIC_CANCELLED'&&token===generation&&visible&&hooks.isActive()&&pauseRequested()){
                            currentService.interruptedPasses++;if(!maintenance)await flush(token);currentService.stopReason='PAUSED';break;
                        }throw error;
                    }
                    const numericalFinished=clock();
                    currentService.numericalMs=Math.max(0,numericalFinished-trialBegan);currentService.sharedLanguageGuardMs=0;
                    // Finish the read-only cross-task guard while ordinary
                    // byte trials continue. Only publication waits at the
                    // single writer boundary below. The final source/delta
                    // and all retention gates still run after that boundary.
                    let sharedPreflight=null;
                    if(maintenance&&trialSource.sharedFeatures&&model===trialSource
                        &&trained.status==='PASS'&&trained.metricsComplete===true&&(!growthTrial||trained.matched===true)){
                        const before=growthTrial?trained.control?.before:trained.before,after=trained.after;
                        if(Number.isFinite(before?.loss)&&Number.isFinite(after?.loss)&&after.loss+minDelta<before.loss
                            &&retention(before,after,ds.validation.groups,Object.fromEntries(Object.entries(before.groupedMetrics??{})
                                .map(([name,value])=>[name,value.loss]))).accepted){
                            G.assertSharedPrimaryLearningDelta(trialSource,trained.model,{growthWidth:trained.model.hidden});
                            const guardBegan=clock();
                            sharedPreflight=await protectSharedLanguage(trialSource,trained.model,token,stopped,deadline,true);active(token);
                            currentService.sharedLanguageGuardMs=Math.max(0,clock()-guardBegan);
                        }
                    }
                    // Computing never waits for a causal trial. Only its final
                    // selection/save waits here; Main releases this promise
                    // after that trial and its exact ACK have fully settled.
                    if(maintenance){await maintenance.boundary();active(token);
                        if(stopped()){await settleCompute(trained);currentService.stopReason=pauseRequested()?'PAUSED':'COMMAND';break;}}
                    const nextProducing=()=>ahead?.kind==='admission'&&ahead.job?.started&&!ahead.cancelled;
                    if(!maintenance&&!nextProducing())hooks.geometryHold?.('COMPLETING');await boundary();
                    active(token);if(!nextProducing())currentService.currentPassUpdates=0;
                    if(preparedTrial){
                        if(preparedTrial.kind==='admission')currentService.admissionOverlapUpdates+=trained.updates??0;
                        else currentService.saveOverlapUpdates+=trained.updates??0;
                    }
                    currentService.lastTrialMs=Math.max(0,numericalFinished-trialBegan);currentService.timings=trained.timings?{...trained.timings}:null;
                    currentService.windowRestored=trained.windowRestored===true;
                    currentService.attemptedUpdates+=trained.updates??0;currentService.transitions+=trained.transitions??0;currentService.cpuMs+=trained.cpuMs??0;
                    currentService.samplingTransitions+=trained.samplingTransitions??0;currentService.executedTransitions+=trained.executedTransitions??trained.transitions??0;
                    let selected=trained.model,loss=trained.after?.loss,before=growthTrial?trained.control?.before?.loss:trained.before?.loss,
                        growth=growthTrial&&trained.accepted===true&&selected.hidden>trialSource.hidden,
                        complete=trained.status==='PASS'&&trained.metricsComplete===true&&(!growthTrial||trained.matched===true);
                    if(maintenance&&complete){
                        need(sameLearningPlan(trialSource.language,selected.language),'GEOMETRIC_PRIMARY_LANGUAGE_CHANGED');
                        if(trialSource.sharedFeatures)G.assertSharedPrimaryLearningDelta(trialSource,selected,{growthWidth:selected.hidden});
                        else if(trialSource.tensorBinding)G.assertTensorLearningDelta(trialSource,selected,{growthWidth:selected.hidden});
                        else need(sameLearningPlan(trialSource.tensor,selected.tensor),'GEOMETRIC_PRIMARY_TENSOR_CHANGED');
                    }
                    const beforeMetrics=growthTrial?trained.control?.before:trained.before,
                        retained=complete?retention(beforeMetrics,trained.after,ds.validation.groups,prepareRetention(ds.validation,beforeMetrics,trialSource)):null;
                    currentService.retention=retained;
                    if(complete&&trained.trainingFeedback){feedback=O.collectFeedback(ds.train,trained.trainingFeedback);focus=feedback.focus;}
                    if(complete&&retained&&!retained.accepted)currentService.retentionRejected++;
                    if(growthReceipt)Object.assign(growthReceipt,{status:trained.status,matched:trained.matched===true,beforeLoss:before??null,
                        controlLoss:trained.controlLoss??null,candidateLoss:trained.candidateLoss??null,afterLoss:loss??null,updates:trained.updates??0,
                        candidateRejectedByRetention:trained.candidateRejectedByRetention===true,retention:retained,
                        acceptedReason:complete?'NO_VALIDATED_GAIN':trained.status==='BUDGET'?'BUDGET':trained.status});
                    if(currentService.initialValidationLoss===null&&Number.isFinite(before))currentService.initialValidationLoss=before;
                    currentService.passes++;currentService.elapsedMs=clock()-began;
                    nextDataset();
                    if(clock()>=deadline){if(growthReceipt)growthReceipt.acceptedReason='BUDGET';currentService.stopReason='BUDGET';break;}
                    let accepted=complete&&retained.accepted&&Number.isFinite(loss)&&Number.isFinite(before)&&loss+minDelta<before,composed=false;
                    if(accepted&&maintenance&&model!==trialSource){
                        try{const update=await G.applyPrimaryUpdateAsync(trialSource,selected,model,{shouldCancel:stopped});active(token);
                            selected=update.model;admittedDescriptions.set(selected,update.description);composed=true;}
                        catch(error){if(error.message!=='GEOMETRIC_PRIMARY_UPDATE_STALE')throw error;
                            maintenance.stale=true;accepted=false;if(growthReceipt)growthReceipt.acceptedReason='STALE_SOURCE';}
                    }
                    if(accepted&&trialSource.sharedFeatures){
                        const guardBegan=clock();
                        if(sharedPreflight&&sharedPreflight.curriculumStage!==undefined
                            &&sharedPreflight.curriculumStage!==languageSearch.curriculumStage){
                            // Retained byte trials can master a new curriculum
                            // stage without replacing the model object. An old
                            // private panel cannot authorize that newer policy.
                            maintenance.stale=true;
                            currentService.sharedLanguageGuard={accepted:false,reason:'STALE_CURRICULUM'};
                        }else currentService.sharedLanguageGuard=sharedPreflight
                            ??await protectSharedLanguage(model,selected,token,stopped,deadline);active(token);
                        if(!sharedPreflight)currentService.sharedLanguageGuardMs=Math.max(0,clock()-guardBegan);
                        accepted=currentService.sharedLanguageGuard.accepted;
                        if(!accepted&&growthReceipt)growthReceipt.acceptedReason='SHARED_LANGUAGE_PROTECTED';
                        if(accepted){
                            const guard=currentService.sharedLanguageGuard,prior=selected,old=selected.language.knowledgeAnchors??{};
                            selected={...selected,language:{...selected.language,knowledgeAnchors:Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>
                                [name,Math.min(old[name]??Infinity,guard.anchorBefore[name].loss,guard.anchorAfter[name].loss)]))}};
                            const report=admittedDescriptions.get(prior);
                            if(report)admittedDescriptions.set(selected,{...report,language:{...report.language,...selected.language}});
                            // The old worker owns the exact pre-anchor candidate.
                            // Discard/reseed it after ACK rather than accepting a
                            // different metadata head through its old receipt.
                            composed=true;
                        }
                    }
                    if(accepted){
                        // Even a tentative loss rejection grants no authority
                        // to retain B if full admission changes the decision.
                        if(ahead?.kind==='admission')await discardAhead();
                        const event={operation:'GEOMETRISK INLÄRNING',status:'PASS',beforeLoss:before,afterLoss:loss,
                            updates:trained.updates,cpuMs:trained.cpuMs,workingBytes:trained.workingBytes,growth,passes:currentService.passes,sampleRound:round,learningRate,
                            trainRound:usedTrainRound,trialKind:growthTrial?'growth':'training',samplingTransitions:trained.samplingTransitions??0,
                            context:model.context,windowRestored:trained.windowRestored===true,retention:retained,groupedMetrics:copyGroups(trained.after?.groupedMetrics),
                            timings:currentService.timings?{...currentService.timings}:null,elapsedMs:currentService.lastTrialMs};
                        if(growthReceipt)growthReceipt.acceptedReason='AWAITING_SAVE';
                        currentService.activity='SAVING';show();
                        await boundary();
                        if(!growthTrial)await beginAhead(selected,trained);
                        // Composition independently proved that the latest
                        // decoder, its anchors and pose are unchanged. Rebind
                        // its existing fixed-panel reports only after the save
                        // ACK; ordinary cache example/revision checks still run.
                        const primaryBaseline=!trialSource.sharedFeatures&&maintenance&&composed&&causalBaseline?.head===model
                            &&causalBaseline.revision===session.revision?causalBaseline:null,
                            replay=O.cloneSession(session);currentService.checkpointPending=true;
                        let saved;
                        try{saved=await commitSaved(selected,replay,token,event,deadline,maintenance?.wanted??null,false,ahead?.workId??false);}
                        finally{currentService.checkpointPending=false;}
                        active(token);
                        if(!saved){if(growthReceipt)growthReceipt.acceptedReason='BUDGET';currentService.stopReason='BUDGET';break;}
                        if(primaryBaseline&&primaryBaseline.revision===session.revision)causalBaseline={...primaryBaseline,head:model};
                        if(ahead)ahead.adopted=model;
                        // A composed head contains newer causal words. The old
                        // worker's full candidate cannot be accepted as that
                        // different head; discard it and reseed on next use.
                        if(composed)await settleCompute(trained);else await settleCompute(trained,true,model);
                        acceptedRetention(trained.after);
                        currentService.acceptedPasses++;currentService.checkpoints++;if(growth)currentService.growths++;
                        if(growthReceipt)Object.assign(growthReceipt,{accepted:true,acceptedReason:growth?'GROWTH_RETAINED':'CONTROL_RETAINED',widthRetained:model.hidden,pointsRetained:model.scene.geometry.count});
                        else{acceptedSinceGrowth++;rejectedSinceGrowth=0;if(acceptedSinceGrowth>=4&&model.hidden<MAX_HIDDEN){growthPending=true;growthReason='FOUR_ACCEPTED_BESTS';}}
                        // Publication observes new coordinates and resets the
                        // presentation's sampling metadata. Retain the proven
                        // fine rate from this trial after the verified save.
                        applySampling(P.acceptedSampling({sampleRound:round,rateIndex:rate},options.learningRate!==undefined));
                        currentService.validationLoss=loss;currentService.groupedMetrics=copyGroups(trained.after?.groupedMetrics);
                        currentService.activity='SAVED_BEST';message='Geometriska uppdateringar behållna efter separat validering och skydd av tidigare kunskapsområden.';
                    }else{currentService.validationLoss=Number.isFinite(before)?before:null;
                        currentService.groupedMetrics=copyGroups(beforeMetrics?.groupedMetrics);
                        if(growthReceipt&&complete&&!retained.accepted)growthReceipt.acceptedReason='RETENTION_REJECTED';
                        if(!growthTrial&&complete&&!maintenance?.stale){advanceSampling(options.learningRate!==undefined);rejectedSinceGrowth++;
                            if(rejectedSinceGrowth>=4&&model.hidden<MAX_HIDDEN){growthPending=true;growthReason='FOUR_REJECTED_TRIALS';}}
                        await promoteRetainedAhead(trained,workId);await settleCompute(trained);
                        if(!nextProducing())currentService.activity='RETAINED_BEST';
                        message=complete&&!retained.accepted?'Provet försämrade ett tidigare kunskapsområde för mycket · senaste validerade geometri är kvar.':complete?(options.learningRate===undefined&&rateIndex>=P.FINE_START
                            ?'Prövar finare lärsteg och nya träningsurval · senaste validerade geometri är kvar.'
                            :'Prövar vidare · senaste validerade geometri är kvar.'):'Passets beräkningsbudget nådd · ofullständigt prov sparas inte.';}
                    hooks.recordOperation?.({kind:growthTrial?'geometric-growth':'geometric-train',cpuMs:trained.cpuMs??0,units:trained.updates??0,errors:0});
                    if(maintenance){currentService.hidden=model.hidden;currentService.steps=description().steps;}
                    show();if(task)await boundary();else await new Promise(resolve=>timer(resolve,0));
                }
                await discardAhead();
                // Material admitted by the user is independent of whether a
                // learner trial finished inside its positive compute budget.
                if(!maintenance){await flush(token);active(token);clearGeometry(token);}
                currentService.activity=lastFile?.matchesModel?'SAVED_BEST':'RETAINED_BEST';currentService.phase=null;currentService.scoringLabel=null;
                currentService.state='PAUSED';return {...status(),status:'PASS'};
            }catch(error){
                await discardAhead();
                if(currentService.lastGrowthReceipt?.acceptedReason==='AWAITING_SAVE')currentService.lastGrowthReceipt.acceptedReason=uncertain?'SAVE_UNCERTAIN':'CANCELLED';
                if(error.message==='GEOMETRIC_CANCELLED'&&token===generation&&visible&&hooks.isActive()&&pauseRequested()){
                    try{currentService.interruptedPasses++;if(!maintenance)await flush(token);active(token);
                        currentService.stopReason='PAUSED';currentService.state='PAUSED';currentService.phase=null;currentService.scoringLabel=null;
                        return {...status(),status:'PASS'};
                    }catch(drainError){error=drainError;}
                }
                currentService.stopReason=token!==generation||error.message==='GEOMETRIC_CANCELLED'?'CANCELLED':String(error.message||error);
                currentService.checkpointUncertain=uncertain;currentService.state='STOPPED';throw error;
            }finally{
                await discardAhead();
                // A settled maintenance owner can serve the next ordinary
                // boundary in this same START. Pending candidates/decisions
                // on an early deadline/error exit must still be discarded.
                if(token===generation&&(!maintenance||computeLane.busy))computeLane.dispose('GEOMETRIC_CANCELLED');
                task?.close();
                currentService.running=false;currentService.elapsedMs=clock()-began;
                if(maintenance&&token===generation){currentService.hidden=model.hidden;currentService.steps=description().steps;}
                if(token===generation&&(maintenance?service===maintenance.service:service===currentService)){
                    if(!maintenance){clearGeometry(token);if(motion)hooks.serviceMotion?.('stop');hooks.continuous?.(false);}show();}
            }
        };
        return maintenance?execute(maintenance.token):perform(execute);
    }
    async function learnKnowledge(options={}){
        const seconds=options.budgetSeconds??0,maxPasses=options.maxPasses??0;
        need(Number.isFinite(seconds)&&seconds>=0&&seconds<=600,'GEOMETRIC_BUDGET_INVALID');
        need(Number.isInteger(maxPasses)&&maxPasses>=0&&maxPasses<=64,'GEOMETRIC_PASSES_INVALID');
        need(options.steps===undefined||Number.isInteger(options.steps)&&options.steps>=1&&options.steps<=64,'GEOMETRIC_STEPS_INVALID');
        return perform(async token=>{
            const began=clock(),deadline=seconds?began+seconds*1000:Infinity,previous=liveControl?.learningState,
                currentService=service={kind:'knowledge',running:true,pauseRequested:false,continuous:seconds===0,budgetSeconds:seconds,
                    state:'TRAINING',activity:'TRAINING',phase:null,scoringLabel:null,passes:0,acceptedPasses:0,growthAttempts:0,growths:0,
                    checkpoints:0,attemptedUpdates:0,currentPassUpdates:0,transitions:0,samplingTransitions:0,executedTransitions:0,interruptedPasses:0,
                    initialValidationLoss:null,validationLoss:null,groupedMetrics:null,retention:null,retentionRejected:0,
                    cpuMs:0,elapsedMs:0,lastTrialMs:null,currentLanguageTimings:null,lastLanguageTimings:null,stopReason:'',checkpointUncertain:false};
            if(!previous)hooks.qwenTutor?.resume?.();
            if(previous?.kind==='knowledge')for(const key of ['passes','acceptedPasses','interruptedPasses','growthAttempts','growths','checkpoints','attemptedUpdates',
                'initialValidationLoss','validationLoss','cpuMs','languageTrials','languageAttemptedUpdates','languageTrainingLoss','languageValidationLoss',
                'initialLanguageGroups','completedContributions','languageGroupedMetrics','languageRetention','languageAnchorGroupedMetrics','languageAnchorRetention','languageAnchorValidationLoss','languageValidationCoverage',
                'languageDiscoveryGroups','languageDiscoveryLoss','languageDiscoveryAccuracy','languageDiscoveryRetentionAccuracy',
                'languageCurriculum','languageWorkingBudget','languageRetries','lastLanguageRetry','growthBudgetDeferrals',
                'lastLanguageDecision','languageGrowthAttempts','languageGrowths','lastLanguageGrowth','registerTransitions','lastLanguageTimings','primary'])if(previous[key]!==undefined)currentService[key]=previous[key];
            if(!currentService.primary&&primaryMaintenanceState)currentService.primary=primaryMaintenanceState;
            if(liveControl)liveControl.learningState=currentService;
            const stopped=()=>token!==generation||!visible||!hooks.isActive()||currentService.pauseRequested,
                commandWaiting=()=>pending.length>0||!!liveControl?.query||liveControl?.desiredGuest!==null&&liveControl?.desiredGuest!==undefined,
                task=createCooperativeTask();hooks.continuous?.(true);
            let primaryWork=null;
            function launchPrimary(){
                const work={source:model,replay:O.cloneSession(session),revision:session.revision,token,service:currentService,
                    deadline:Math.min(deadline,clock()+15000),ready:false,done:false,cancelled:false,stale:false,release:null,
                    previousPasses:currentService.primary?.passes??0,signal:null,promise:null};
                work.available=new Promise(resolve=>work.signal=resolve);
                work.wanted=()=>!work.cancelled&&!stopped()&&!commandWaiting()&&clock()<deadline&&work.revision===session.revision;
                work.boundary=()=>{work.ready=true;work.signal();
                    return work.wanted()?new Promise(resolve=>work.release=resolve):Promise.resolve();};
                primaryWork=work;primaryCadence=0;
                work.promise=runPrimaryService({steps:Math.min(8,options.steps??8),maxPasses:1},work);
                work.promise.then(()=>{work.done=true;work.signal();},()=>{work.done=true;work.signal();});
                work.promise.catch(()=>{});
            }
            async function settlePrimary(cancel=false,wait=false){
                const work=primaryWork;if(!work)return;
                if(cancel){work.cancelled=true;if(token===generation)computeJob?.cancel('GEOMETRIC_CANCELLED');}
                // Ordinary AI boundaries never wait for unfinished primary
                // computation. A finite caller may drain its one final trial.
                if(wait&&!cancel&&!work.ready&&!work.done)await work.available;
                if(!cancel&&!work.ready&&!work.done)return;
                const activity=currentService.activity;
                if(!cancel&&work.ready){currentService.activity='PRIMARY';show();}
                work.release?.();
                try{await work.promise;active(token);}
                catch(error){if(!cancel||error.message!=='GEOMETRIC_CANCELLED')throw error;}
                finally{
                    if(token===generation&&(work.stale||(currentService.primary?.passes??0)<=work.previousPasses))primaryCadence=8;
                    if(primaryWork===work)primaryWork=null;
                    currentService.activity=activity;
                }
            }
            try{
                clearGeometry(token);await observeModelAsync(token);active(token);
                await upgradeLanguageCapacity(token,deadline,()=>!stopped()&&!commandWaiting());active(token);
                await activateLanguageFactors(token,deadline,()=>!stopped()&&!commandWaiting());active(token);
                await connectSharedLearning(token,deadline,()=>!stopped()&&!commandWaiting());active(token);
                await flush(token);active(token);
                if(!lastFile?.matchesModel)await commitSaved(G.cloneModel(model),O.cloneSession(session),token,undefined,deadline,null,true);
                while(!stopped()&&!commandWaiting()&&clock()<deadline&&(!maxPasses||currentService.passes<maxPasses)){
                    await settlePrimary();active(token);
                    if(stopped()||commandWaiting()||clock()>=deadline)break;
                    need(hooks.canObserveModel?.()!==false,'GEOMETRIC_SHARED_STATE_REPLACED');
                    currentService.passes++;currentService.activity='TRAINING';show();
                    const started=clock(),oldAttempts=currentService.languageAttemptedUpdates??0,oldGrowths=currentService.languageGrowths??0,
                        result=await languageTrial(token,()=>!stopped()&&!commandWaiting(),deadline);active(token);
                    currentService.lastTrialMs=Math.max(0,clock()-started);currentService.cpuMs+=currentService.lastTrialMs;
                    currentService.attemptedUpdates+=(currentService.languageAttemptedUpdates??0)-oldAttempts;
                    if(['PASS','RETAINED'].includes(result.status)){
                        if(currentService.lastLanguageDecision?.contributions)
                            currentService.completedContributions={...currentService.lastLanguageDecision.contributions};
                        currentService.lastLanguageTimings={...currentService.currentLanguageTimings,totalMs:currentService.lastTrialMs,completion:result.status};
                        hooks.recordOperation?.({kind:result.trialKind,cpuMs:currentService.lastTrialMs,
                            units:(currentService.languageAttemptedUpdates??0)-oldAttempts,errors:0});
                    }
                    currentService.growthAttempts=currentService.languageGrowthAttempts??0;currentService.growths=currentService.languageGrowths??0;
                    currentService.validationLoss=currentService.languageValidationLoss??null;
                    currentService.groupedMetrics=copyGroups(currentService.languageGroupedMetrics);currentService.retention=copyRetention(currentService.languageRetention);
                    if(currentService.initialValidationLoss===null&&Number.isFinite(result.beforeLoss))currentService.initialValidationLoss=result.beforeLoss;
                    if(result.status==='PASS'){currentService.acceptedPasses++;currentService.checkpoints++;currentService.activity='SAVED_BEST';}
                    else currentService.activity='RETAINED_BEST';
                    if(result.timeout){
                        currentService.interruptedPasses++;
                        currentService.lastLanguageDecision={reason:'BUDGET',rejectedGroups:[],examples:0};
                        currentService.lastLanguageTimings={...currentService.currentLanguageTimings,completion:'BUDGET'};
                        message='Tiden för träningsprovet tog slut. Senast godkända modell är kvar.';
                    }else if((currentService.languageGrowths??0)>oldGrowths)message='Samma AI har vuxit efter ett matchat prov över alla sex kunskapsområden.';
                    else message='Samma AI-vikter tränas på alla sex kunskapsområden · separata kontrollprov skyddar varje område.';
                    if(['PASS','RETAINED'].includes(result.status))primaryCadence=Math.min(8,primaryCadence+1);
                    await settlePrimary();active(token);
                    if(liveControl?.study&&!stopped()&&!commandWaiting()&&clock()<deadline&&['PASS','RETAINED'].includes(result.status)){
                        if(++rsiPasses%4===1)improveStudent();
                        // A normal checkpoint or Pause can publish earlier.
                        // Leave in-flight primary and causal jobs untouched.
                        if(rsiPending&&!primaryWork&&!causalJobs.size&&rsiPasses-lastRSISave>=64){
                            await commitSaved(G.cloneModel(model),O.cloneSession(session),token,undefined,deadline,
                                ()=>!stopped()&&!commandWaiting(),true);
                            active(token);
                        }
                    }
                    if(!primaryWork&&primaryCadence>=8&&!stopped()&&!commandWaiting()&&clock()<deadline){
                        // Capture one immutable source after this causal trial
                        // and its ACK. Its private computation may overlap the
                        // following trials; only a ready result returns here to
                        // the single writer for exact composition and saving.
                        active(token);
                        need(causalJobs.size===0,'GEOMETRIC_PRIMARY_BOUNDARY_BUSY');
                        launchPrimary();
                    }
                    currentService.elapsedMs=clock()-began;show();await task.yield();active(token);
                }
                await settlePrimary(stopped()||commandWaiting()||clock()>=deadline,true);active(token);
                currentService.stopReason=currentService.pauseRequested?'PAUSED':clock()>=deadline?'BUDGET':maxPasses&&currentService.passes>=maxPasses?'PASS_LIMIT':'COMMAND';
                await flush(token);active(token);currentService.state='PAUSED';return {...status(),status:'PASS'};
            }catch(error){
                await settlePrimary(true);
                if(error.message==='GEOMETRIC_CANCELLED'&&token===generation&&visible&&hooks.isActive()&&currentService.pauseRequested){
                    currentService.interruptedPasses++;await flush(token);active(token);currentService.stopReason='PAUSED';currentService.state='PAUSED';return {...status(),status:'PASS'};
                }
                currentService.stopReason=error.message==='GEOMETRIC_CANCELLED'?'CANCELLED':String(error.message||error);
                currentService.checkpointUncertain=uncertain;currentService.state='STOPPED';throw error;
            }finally{
                if(service===currentService)hooks.qwenTutor?.stop();
                try{await settlePrimary(true);}finally{await releaseCausalPrefetch(token);task.close();currentService.running=false;currentService.elapsedMs=clock()-began;}
                if(token===generation&&service===currentService){clearGeometry(token);hooks.continuous?.(false);show();}
            }
        });
    }
    function drainCurrent(){if(service?.running){service.pauseRequested=true;computeJob?.cancel('GEOMETRIC_CANCELLED');stopCausal();}return status();}
    function pause(){
        hooks.qwenTutor?.stop();
        studio.stop();
        textMemory?.pause();
        stopDoomAI('PAUSED');
        if(liveControl){liveControl.stopRequested=true;liveControl.query=null;if(liveControl.desiredGuest!==false)liveControl.desiredGuest=null;}
        if(liveControl&&service?.kind==='guest')service.closeRequested=liveControl.desiredGuest===false;
        drainCurrent();
        stopCausal('GEOMETRIC_CANCELLED',true);
        clearGeometry();
        if(liveControl?.transition&&storageAbort&&!storageWrite)storageAbort('GEOMETRIC_CANCELLED');
        message='Avslutar pågående arbetssteg och sparar köat material före paus.';show();return status();
    }
    function cancel(reason='CANCELLED'){
        resetRSI();
        hooks.qwenTutor?.stop();
        studio.stop();
        textMemory?.close();
        stopDoomAI(reason);
        if(liveControl){liveControl.stopRequested=true;liveControl.cancelled=true;liveControl.desiredGuest=null;liveControl.query=null;}
        const owned=running,motion=!!service?.running||programRunning;++generation;storageAbort?.('GEOMETRIC_CANCELLED');
        computeJob?.cancel('GEOMETRIC_CANCELLED');computeLane.dispose('GEOMETRIC_CANCELLED');
        stopCausal('GEOMETRIC_CANCELLED',true);
        // Active jobs are canceled through their own core handles. A global
        // forced release could terminate another caller's validation lease.
        if(owned||motion)G.releaseValidationWorker({idleOnly:true});
        if(owned&&service){service.running=false;service.pauseRequested=true;service.stopReason=reason;service.state='STOPPED';service.activity='CANCELLED';service.phase=null;service.scoringLabel=null;service.checkpointUncertain=uncertain;}
        running=false;programRunning=false;guestInputs=[];
        if(owned&&isGuest()){guestFrame=null;hooks.guestFrame?.(null);}
        if(owned){clearGeometry();hooks.busy(false);}if(motion){hooks.serviceMotion?.('stop');hooks.continuous?.(false);}show();return status();
    }
    function programWords(value){
        need(typeof value==='string'&&value.length<=4096,'GEOMETRIC_PROGRAM_TEXT_INVALID');
        const tokens=value.trim().split(/\s+/);need(tokens.length>0&&tokens.length<=256,'GEOMETRIC_PROGRAM_LENGTH_INVALID');
        need(tokens.every(token=>/^(?:0x)?[0-9a-fA-F]{8}$/.test(token)),'GEOMETRIC_PROGRAM_HEX_INVALID');
        return Uint32Array.from(tokens,token=>Number.parseInt(token.replace(/^0x/,''),16));
    }
    async function runProgram(value){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
        need(resumed&&!uncertain,'GEOMETRIC_RESUME_REQUIRED');
        return perform(async token=>{
            active(token);programRunning=true;hooks.continuous?.(true);show();
            try{
                hooks.serviceMotion?.('start');clearGeometry(token);observeModel();const before=description();
                let candidate=model;
                if(value!==undefined||programDirty||!before.processor){
                    const words=programWords(value??$('geom-program')?.value??DEFAULT_PROGRAM),
                        required=G.requiredPoints(model.hidden,model.vocab.length,{ramBytes:1024},model.context);
                    if(required>model.scene.geometry.count&&hooks.ensureCapacity){
                        const largerScene=await hooks.ensureCapacity(required);active(token);
                        candidate=G.resizeScene(model,largerScene);
                    }
                    candidate=G.attachProgram(candidate,words,{ramBytes:1024,entry:0});
                }
                const result=await G.runProcessorAsync(candidate,{instructions:4096,yieldEvery:8,budgetMs:15000,
                    shouldCancel:()=>token!==generation||!visible||!hooks.isActive(),
                    ...(typeof hooks.geometryPhase==='function'?{onGeometryPhase:event=>{
                        active(token);need(event?.verified===true&&event.scene,'GEOMETRIC_UNVERIFIED_PHASE');
                        hooks.geometryPhase({...event,processor:event.processor??true});
                    }}:{})});
                active(token);clearGeometry(token);
                const after=G.describe(result.model);
                need(['hidden','vocabulary','steps','seed','rng'].every(key=>before[key]===after[key]),'GEOMETRIC_PROGRAM_CHANGED_LEARNER');
                need(after.processor&&result.model.scene.time===model.scene.time,'GEOMETRIC_PROGRAM_FRAME_CHANGED');
                const event={operation:'GEOMETRISKT PROGRAM',status:result.status,stopReason:result.stopReason,
                    updates:0,retiredInstructions:result.retiredInstructions,elapsedMs:result.receipt?.wallMs??result.cpuMs,
                    pc:after.processor.pc,x10:after.processor.x10,trapCode:after.processor.trapCode,trapValue:after.processor.trapValue,
                    ramBytes:after.processor.ramBytes,transitions:result.transitions??0};
                await commitSaved(result.model,O.cloneSession(session),token,event);active(token);programDirty=false;
                message='Programtillstånd och samma neurala modell sparade tillsammans.';
                hooks.recordOperation?.({kind:'geometric-program',cpuMs:event.elapsedMs??0,units:event.retiredInstructions??0,errors:0});
                show();return {...status(),status:result.status};
            }finally{
                if(token===generation){programRunning=false;clearGeometry(token);hooks.serviceMotion?.('stop');hooks.continuous?.(false);show();}
            }
        });
    }
    async function predict(value=$('geom-probe')?.value){
        if(model?.language){
            need(typeof value==='string'&&utf8.encode(value).length<=8192,'GEOMETRIC_LANGUAGE_TEXT_INVALID');
            if(!liveControl)return generateLanguageOnce(value);
            available();need(resumed&&!uncertain,'GEOMETRIC_RESUME_REQUIRED');need(!liveControl.stopRequested&&!liveControl.cancelled,'GEOMETRIC_PAUSING');
            if(liveControl.query)return {...status(),status:'FULL'};
            liveControl.query={kind:'language-generate',prompt:value};drainCurrent();
            message='Texter genereras av samma geometriska maskin vid arbetsgränsen.';show();return {...status(),status:'QUEUED'};
        }
        if(!liveControl)return predictOnce(value);
        available();need(resumed&&!uncertain,'GEOMETRIC_RESUME_REQUIRED');need(!liveControl.stopRequested&&!liveControl.cancelled,'GEOMETRIC_PAUSING');
        const observation=O.encodeObservation(value,model);
        if(liveControl.query)return {...status(),status:'FULL'};
        // Only the model's owned token IDs enter the command slot. Caller array
        // properties, getters and unrelated buffers are never cloned/retained.
        liveControl.query=observation;drainCurrent();
        message='Frågan mottagen · samma maskin svarar vid nästa arbetsgräns.';show();return {...status(),status:'QUEUED'};
    }
    async function reserveMatrix(options={}){
        const settings={rows:options.rows??65536,columns:options.columns??65536,rank:options.rank??128,cloud:options.cloud??0};
        // Validate the bounded descriptor without allocating the matrix.
        FactorizedTensor.createMatrix(settings);
        if(!liveControl)return reserveMatrixOnce(settings);
        available();need(resumed&&!uncertain,'GEOMETRIC_RESUME_REQUIRED');need(!liveControl.stopRequested&&!liveControl.cancelled,'GEOMETRIC_PAUSING');
        if(liveControl.query)return {...status(),status:'FULL'};
        liveControl.query={kind:'matrix',settings};drainCurrent();
        message='Matrisadresser mottagna · samma maskin fortsätter vid arbetsgränsen.';show();return {...status(),status:'QUEUED'};
    }
    async function reserveMatrixOnce(settings,control=null,query=null){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
        return perform(async token=>{
            const wanted=()=>!control||control===liveControl&&!control.cancelled&&!control.stopRequested&&control.query===query&&clock()<control.deadline;
            observeModel();const before=G.describe(model),candidate=G.attachFactorizedTensor(model,settings),after=G.describe(candidate);active(token);
            need(['hidden','steps','seed','rng','transitions','parameterCount'].every(key=>before[key]===after[key]),'GEOMETRIC_MATRIX_CHANGED_LEARNER');
            const event={operation:'MATRISADRESSRYMD',status:'PASS',updates:0,rows:settings.rows,columns:settings.columns,rank:settings.rank};
            const saved=await commitSaved(candidate,O.cloneSession(session),token,event,control?.deadline??Infinity,wanted);active(token);
            if(!saved)return {...status(),status:'CANCELLED'};
            message='Faktoriserad matrisadressrymd sparad i samma klotmodell · inga nya parametrar har tränats.';show();
            return {...status(),status:'PASS'};
        });
    }
    async function enableFactorLearning(){
        if(!liveControl)return enableFactorLearningOnce();
        available();need(resumed&&!uncertain,'GEOMETRIC_RESUME_REQUIRED');need(!liveControl.stopRequested&&!liveControl.cancelled,'GEOMETRIC_PAUSING');
        if(liveControl.query)return {...status(),status:'FULL'};
        liveControl.query={kind:'factor-learning'};drainCurrent();
        message='Faktorlärande mottaget · samma maskin kopplar in det vid arbetsgränsen.';show();return {...status(),status:'QUEUED'};
    }
    async function enableFactorLearningOnce(control=null,query=null){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
        return perform(async token=>{
            const wanted=()=>!control||control===liveControl&&!control.cancelled&&!control.stopRequested&&control.query===query
                &&control.desiredGuest===null&&clock()<control.deadline;
            observeModel();const before=G.describe(model),candidate=G.enableFactorLearning(model),after=G.describe(candidate);active(token);
            need(['hidden','steps','seed','rng','transitions','parameterCount'].every(key=>before[key]===after[key]),'GEOMETRIC_MATRIX_CHANGED_LEARNER');
            const event={operation:'GEOMETRISKT FAKTORLÄRANDE',status:'PASS',updates:0};
            const saved=await commitSaved(candidate,O.cloneSession(session),token,event,control?.deadline??Infinity,wanted,true);active(token);
            if(!saved)return {...status(),status:'CANCELLED'};
            message='Befintliga vikter flyttade till klotets faktorer · samma lärande och checkpoint fortsätter.';show();
            return {...status(),status:'PASS'};
        });
    }
    async function enableLanguage(settings={}){
        if(!liveControl)return enableLanguageOnce({...settings});
        available();need(resumed&&!uncertain,'GEOMETRIC_RESUME_REQUIRED');need(!liveControl.stopRequested&&!liveControl.cancelled,'GEOMETRIC_PAUSING');
        if(liveControl.query)return {...status(),status:'FULL'};
        liveControl.query={kind:'language-init',settings:{...settings}};drainCurrent();show();return {...status(),status:'QUEUED'};
    }
    async function upgradeLanguageCapacity(token,deadline=Infinity,wanted=()=>true){
        // A larger generated matrix must retain this decoder, not replace it
        // with an empty model. Core refuses any unrelated populated tensor data.
        if(!model.language||model.tensor?.schema==='gg.cloud-geometric-tensor.factorized.v1'||model.tensorBinding)return false;
        let upgraded;
        try{upgraded=await G.upgradeCausalTensorAsync(model,{},
            {budgetMs:Math.min(15000,Math.max(.001,deadline-clock())),shouldCancel:()=>token!==generation||!visible||!hooks.isActive()||!wanted()});}
        catch(error){
            if(error.message!=='GEOMETRIC_TENSOR_REGION_OCCUPIED')throw error;
            message='Befintliga matrisvärden bevaras · ingen automatisk ompackning av upptagen matris.';return false;
        }
        active(token);if(upgraded.status!=='PASS'||upgraded.alreadyEnabled)return false;
        const event={operation:'KOMPAKT MATRISADRESSRYMD',status:'PASS',updates:0,generatedEntries:upgraded.generatedEntries};
        const saved=await commitSaved(upgraded.model,O.cloneSession(session),token,event,deadline,wanted,true);active(token);
        if(saved)message='Större genererad matris i samma klot · samma aktiva AI-vikter och lärande bevarat.';
        return !!saved;
    }
    async function activateLanguageFactors(token,deadline=Infinity,wanted=()=>true){
        if(!model.language||model.language.factorRank!==undefined||!wanted())return false;
        let activated;
        try{activated=await G.activateCausalFactorsAsync(model,{},
            {budgetMs:Math.min(15000,Math.max(.001,deadline-clock())),shouldCancel:()=>token!==generation||!visible||!hooks.isActive()||!wanted()});}
        catch(error){
            if(!['GEOMETRIC_LANGUAGE_FACTOR_OCCUPIED','GEOMETRIC_LANGUAGE_FACTOR_CAPACITY'].includes(error.message))throw error;
            message=error.message==='GEOMETRIC_LANGUAGE_FACTOR_OCCUPIED'
                ?'Befintliga matrisvärden bevaras · faktorvikter behöver ett ledigt sammanhängande område.'
                :'Nuvarande AI bevaras · exakt faktoromläggning behöver mer exekverings- eller adresskapacitet.';return false;
        }
        active(token);if(activated.status!=='PASS'||activated.alreadyEnabled)return false;
        const event={operation:'AKTIVA FAKTORVIKTER',status:'PASS',updates:0,
            languageParameters:activated.parameterCount,factorParameters:activated.factorParameterCount};
        const saved=await commitSaved(activated.model,O.cloneSession(session),token,event,deadline,wanted,true);active(token);
        if(saved)message='Aktiva faktorvikter i samma AI · tidigare svar och lärande bevarat.';
        return !!saved;
    }
    async function connectSharedLearning(token,deadline=Infinity,wanted=()=>true){
        if(!model.language||model.sharedFeatures||!wanted())return false;
        // A valid older bank may contain unrelated authored matrix data. The
        // preceding capacity migration deliberately leaves that bank intact;
        // an optional feature connection must not turn it into a fatal error.
        const bank=model.tensor;
        if(bank?.schema!=='gg.cloud-geometric-tensor.factorized.v1'
            ||32+Math.ceil(2*model.language.width/bank.rank)>bank.columns-2){
            if(service)service.sharedConnection={status:'DEFERRED',reason:'BANK_LAYOUT'};
            message='Befintlig matris bevaras · gemensam viktkoppling behöver ett ledigt kompatibelt område.';return false;
        }
        let result;
        try{result=await G.enableSharedFeaturesAsync(model,{budgetMs:Math.min(15000,Math.max(.001,deadline-clock())),
            shouldCancel:()=>token!==generation||!visible||!hooks.isActive()||!wanted()||clock()>=deadline});}
        catch(error){
            if(error.message==='GEOMETRIC_CANCELLED'&&clock()>=deadline)return false;
            if(error.message==='GEOMETRIC_SHARED_FEATURES_OCCUPIED'){
                if(service)service.sharedConnection={status:'DEFERRED',reason:'REGION_OCCUPIED'};
                message='Befintliga matrisvärden bevaras · gemensam viktkoppling väntar på ett ledigt område.';return false;
            }
            throw error;
        }
        active(token);if(result.status!=='PASS'||result.alreadyEnabled)return false;
        const saved=await commitSaved(result.model,O.cloneSession(session),token,
            {operation:'GEMENSAMMA GEOMETRISKA VIKTER',status:'PASS',updates:0},deadline,wanted,true);active(token);
        if(saved){
            if(service)service.sharedConnection={status:'PASS',reason:'CONNECTED'};
            message='Symbolhuvud och bytehuvud använder samma inbäddningsvikter. Nollinitierad koppling bevarar tidigare svar.';
        }
        return !!saved;
    }
    async function enableLanguageOnce(settings={},control=null,query=null){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
        return perform(async token=>{
            const wanted=()=>!control||control===liveControl&&!control.cancelled&&!control.stopRequested&&control.query===query
                &&control.desiredGuest===null&&clock()<control.deadline;
            const shouldCancel=()=>token!==generation||!visible||!hooks.isActive()||!wanted();
            observeModel();let result=await G.enableCausalLanguageAsync(model,settings,{shouldCancel});active(token);
            if(result.status!=='PASS')return {...status(),status:result.status};
            if(result.alreadyEnabled)return {...status(),status:'PASS'};
            let upgraded=null;
            try{upgraded=await G.upgradeCausalTensorAsync(result.model,{}, {shouldCancel});}
            catch(error){if(error.message!=='GEOMETRIC_TENSOR_REGION_OCCUPIED')throw error;}
            active(token);
            if(upgraded){
                if(upgraded.status!=='PASS')return {...status(),status:upgraded.status};
                result={...result,model:upgraded.model};
            }
            const event={operation:'EGEN SPRÅKMODELL',status:'PASS',updates:0,languageParameters:result.parameterCount};
            const saved=await commitSaved(result.model,O.cloneSession(session),token,event,control?.deadline??Infinity,wanted,true);active(token);
            if(!saved)return {...status(),status:'CANCELLED'};
            message='Egen otränad transformer sparad i samma klots viktminne. Tränas på maskinens befintliga material.';show();return {...status(),status:'PASS'};
        });
    }
    function factorShape(l){return [l.layers,l.width,l.ffn,l.factorRank].join('/');}
    async function languageTrial(token,wanted=()=>true,deadline=Infinity){
        let trialAborted=false,requiredFailure=null,controlPending=null,candidatePending=null;const ownedJobs=new Set(),pipelineTasks=new Set();
        const began=clock(),trialDeadline=Math.min(deadline,began+15000),source=model,
            shouldCancel=()=>trialAborted||token!==generation||!visible||!hooks.isActive()||!wanted(),
            budget=()=>Math.max(.001,trialDeadline-clock()),task=createCooperativeTask(),
            timings={phase:'PREPARATION',preparationMs:null,computeAndSelectionMs:null,checkpointMs:0,cleanupMs:null,totalMs:null,
                beforeStartedMs:null,beforeFinishedMs:null,beforeRoundTripMs:null,beforeWorkerElapsedMs:null,beforeExecutionLane:null,
                controlStartedMs:null,controlFinishedMs:null,controlRoundTripMs:null,controlWorkerElapsedMs:null,controlExecutionLane:null,
                candidateStartedMs:null,candidateFinishedMs:null,candidateRoundTripMs:null,candidateWorkerElapsedMs:null,candidateExecutionLane:null,
                roundTripOverlapMs:0,beforeReused:false,prefetchedDataset:false,gradientJobs:0,gradientWorkerElapsedSumMs:0,
                gradientApplyWorkerElapsedMs:null,gradientStaggerMs:0,
                scope:'Elapsed Main time; branch round trips overlap and include parent preparation/admission. Worker elapsed excludes parent work. Checkpoint includes codec, native acknowledgement and publication.'};
        if(service){service.currentLanguageTimings=timings;service.pipelineShards=null;service.pipelineCompletedShards=0;service.pipelineStartStaggerMs=null;}
        // A growth request stays due when no larger shape fits. Check that
        // case once and share the decision with the paired trial below.
        let growthOffer;
        function planGrowth(){
            if(!growthOffer){
                const capacity=P.CAUSAL_GROWTH_CYCLE.map(({kind,add})=>G.planCausalGrowth(source,{kind,add}));
                growthOffer={capacity,plan:P.planCausalGrowth(languageSearch.planner,
                    {feasible:capacity.map(value=>value.status==='PASS'),ffn:source.language.ffn})};
            }
            return growthOffer;
        }
        const components=factorComponentCount(source.language),shape=factorShape(source.language);
        if(components&&factorSweep?.shape!==shape)factorSweep={shape,total:components,tested:0,cycles:0,accepted:0};
        const teach=!!sources.qwen4&&source.language.context>=O.QWEN4_CONTEXT,
            chatgpt=!!sources.chatgpt&&source.language.context>=O.CHATGPT_CONTEXT,
            aqua=textMemory?.teaching===true,
            lab=!!sources.hyperspace&&source.language.context>=16&&studio.fits(),
            parameterCount=description().language.parameterCount,domainCount=O.CAUSAL_KNOWLEDGE_DOMAINS.length+Number(teach||aqua||session.materials.length>0),
            balanceKey=[parameterCount,source.language.context,source.language.layers,source.language.ffn,session.revision,teach,chatgpt,aqua,lab].join('/'),
            // After a lost worker receipt, keep the full validation panels
            // but skip speculative growth, rate retries and extra TRAIN rows
            // on the next pass. A completed pass restores the normal plan.
            recovering=service?.lastLanguageTimings?.completion==='BUDGET',
            balanced=!recovering&&languageSearch.balanced&&languageSearch.balanceBlockedKey!==balanceKey
                &&parameterCount*domainCount*8<=G.MAX_CAUSAL_GRADIENT_BYTES,
            trainingSelection=balanced?'spread':'sequential',
            requestPlan=P.planCausalRequest(languageSearch.planner,{balanced,factorized:source.language.factorRank!==undefined,stalled:languageSearch.stalled}),
            due=!recovering&&(source.language.steps>=16&&source.language.steps-languageSearch.lastGrowthStep>=16||languageSearch.rejected>=4),
            // Replace only ordinary single-step norm slots. Preserve full
            // gradients, paired growth, long trials and the same TRAIN rows.
            factorTrial=!recovering&&components>0&&requestPlan.gradientMask==='norm'&&languageSearch.stalled>=8
                &&requestPlan.phase%2===1&&requestPlan.trialSteps===1&&(!due||!planGrowth().plan),
            factorMask=factorTrial?'factor-'+(factorSweep.tested%components):null,
            qwen4=teach?(factorTrial?'all':'one'):undefined,
            qwenReady=!factorTrial&&!recovering&&hooks.qwenTutor?.prepare(studio,source.language)===true,
            ordinaryExamples=balanced?(Number(aqua)+Number(teach)+Number(session.materials.length>0)+Number(lab)+Number(qwenReady)>2?3:4):1,
            examplesPerDomain=qwen4==='all'?2:ordinaryExamples,
            normRecovery=!recovering&&!factorTrial&&requestPlan.gradientMask==='norm',
            gradientOptions=balanced?{gradientStrategy:'domain-minnorm',...(factorTrial?{gradientMask:factorMask}:normRecovery?{gradientMask:'norm'}:{})}:{},
            trialSteps=recovering?1:requestPlan.trialSteps,progressiveStage=languageSearch.curriculumStage;
        let data,lastGeometry=-Infinity;
        const geometryOptions=(label,scoring=false)=>({geometryHz:hooks.targetHz?.()??60,
            ...(typeof hooks.geometryPhase==='function'?{
                shouldPublishGeometry:()=>{const time=clock(),period=1000/(hooks.targetHz?.()??60);if(time-lastGeometry<period)return false;lastGeometry=time;return true;},
                onGeometryPhase:event=>{
                    active(token);need(!shouldCancel(),'GEOMETRIC_CANCELLED');
                    need(event?.verified===true&&event.source==='geometric-registers'&&event.registerSample,'GEOMETRIC_UNVERIFIED_PHASE');
                    const actualScoring=scoring||event.scoring===true;
                    if(service){service.activity=actualScoring?'VALIDATING':'TRAINING';service.phase=event.phase;service.scoringLabel=label;}
                    hooks.geometryPhase({...event,scoring:actualScoring,scoringLabel:label,workId:'knowledge:'+token+':'+(service?.passes??0)+':'+label});
                }}:{})});
        need(!shouldCancel(),'GEOMETRIC_CANCELLED');
        // Keep Qwen4 and ordinary rehearsal fixed per sweep. Rotate the
        // spare slot per pair, offset by one more on each new sweep.
        const pass=service?.passes??0,datasetRound=qwen4==='all'?factorSweep.cycles:pass,
            chatgptRound=chatgpt&&qwen4==='all'?(factorSweep.cycles*(components+1)+factorSweep.tested%components)>>>0:undefined,
            prepared=causalDatasetPrefetch;
        try{
            if(prepared&&prepared.round===datasetRound&&prepared.context===source.language.context&&prepared.examplesPerDomain===examplesPerDomain
                &&prepared.validationPerDomain===4&&prepared.anchorValidation===true&&prepared.trainingSelection===trainingSelection
                &&prepared.progressiveStage===progressiveStage&&prepared.qwen4===qwen4&&prepared.chatgpt===chatgpt&&!prepared.cancelled
                &&sameLearningPlan(prepared.session,session)){
                causalDatasetPrefetch=null;data=await prepared.promise;timings.prefetchedDataset=true;
                if(service)service.datasetPrefetchHits=(service.datasetPrefetchHits??0)+1;
            }else{
                await releaseCausalPrefetch();
                data=await O.causalKnowledgeDatasetAsync(session,{round:datasetRound,context:source.language.context,examplesPerDomain,trainingSelection,progressiveStage,qwen4,chatgpt,chatgptRound,validationPerDomain:4,anchorValidation:true},
                    {yieldControl:()=>task.yield(),isCancelled:shouldCancel});
            }
        }
        catch(error){if(error.message==='OMNI_CANCELLED')throw new Error('GEOMETRIC_CANCELLED');throw error;}
        finally{task.close();}
        // A factor sweep compares masks against a fixed training set. Introduce
        // new crystal samples only on ordinary passes, after consuming prefetch.
        const aquaSample=aqua&&!factorTrial&&data.train.length<32&&
            O.includeAquariusExample(data,source.language.context,textMemory.nextExample());
        const qwenLesson=qwenReady?hooks.qwenTutor.include(data):null;
        const beforeLab=data.train.length;
        const lesson=lab&&!factorTrial&&!recovering?studio.include(data,source.language.context):null;
        const contributions={...data.teacherCounts,qwen3:Number(!!qwenLesson),
            aquarius:Number(!!aquaSample),hyperspace:data.train.length-beforeLab};
        const computeBegan=clock();timings.preparationMs=Math.max(0,computeBegan-began);timings.phase='COMPUTE';
        // Learning-rate and request-plan cursors are independent of TRAIN
        // phase; neither an odd round nor a rejected growth consumes a mode.
        if(recoveryHead!==source||recoveryRevision!==session.revision){recoveryHead=source;recoveryRevision=session.revision;recoveryState=P.initialCausalRecovery();}
        const recoveryPlan=!factorTrial&&balanced&&languageSearch.stalled>=8?P.planCausalRecovery(recoveryState,{round:datasetRound,
                rateIndex:languageSearch.rateIndex,gradientMask:gradientOptions.gradientMask??'all',trialSteps,
                gradientStrategy:gradientOptions.gradientStrategy??'mean'}):null,
            adapt=liveControl?.study&&!recovering&&!factorTrial&&!recoveryPlan&&!due&&trialSteps===1,
            learningRate=adapt?rates.choose(languageSearch.rateIndex):
                factorTrial?P.AUTOMATIC_RATES[factorSweep.cycles%4]:recoveryPlan?.learningRate??P.AUTOMATIC_RATES[languageSearch.rateIndex],
            laneLimit=causalLimit(),parallel=laneLimit>=2,
            required=promise=>{const guarded=promise.catch(error=>{requiredFailure??=error;trialAborted=true;
                for(const cancel of [...causalDelays])if(cancel.token===token)cancel();
                for(const job of ownedJobs)job.cancel('GEOMETRIC_CANCELLED');throw error;});guarded.catch(()=>{});return guarded;};
        function timedWork(label,index,kind,data,options,workSource=source){
            const measurement={},started=clock();timings[label+'StartedMs']=Math.max(0,started-began);
            // Only the exact private baseline may travel with a native trial.
            // Cold before/TRAIN overlap and browser fallback keep their path.
            const fused=qualificationPlan&&['causal-train','causal-grow-train'].includes(kind)
                &&causalLanes[index]?.backendFor(kind,workSource,options,data)==='native',
                requestData=fused?{...data,qualification:kind==='causal-grow-train'?{...qualificationPlan,deferGuards:true}:qualificationPlan}:data;
            const pending=causalWork(index,kind,workSource,requestData,options,token,ownedJobs,measurement),finish=result=>{
                const finished=clock();timings[label+'FinishedMs']=Math.max(0,finished-began);
                timings[label+'RoundTripMs']=Math.max(0,finished-started);timings[label+'ExecutionLane']=measurement.executionLane??null;
                timings[label+'Executed']=measurement.executionStarted===true;
                timings[label+'WorkerElapsedMs']=['worker','native'].includes(measurement.executionLane)&&Number.isFinite(result?.cpuMs)?result.cpuMs:null;
            },observed=pending.then(result=>{finish(result);return result;},error=>{finish(null);throw error;});
            observed.catch(()=>{});return observed;
        }
        let growth=null,retainGrowth=false,growthPlanned=false;causalCandidateBytes=0;causalGradientBytes=0;causalGradientOwner=token;
        const discoveryExamples=data.discoveryValidation??[],hasDiscovery=discoveryExamples.length>0,
            retentionExamples=data.discoveryRetentionValidation??[],hasRetention=retentionExamples.length>0,
            cachedBefore=reusableCausalBaseline(source,data.validation,data.anchorValidation,discoveryExamples,retentionExamples);
        const anchorIndices=[],usedAnchorRows=new Set();
        for(const row of data.anchorValidation){
            const index=data.validation.findIndex((candidate,index)=>!usedAnchorRows.has(index)&&sameLearningPlan(row,candidate));
            anchorIndices.push(index);if(index>=0)usedAnchorRows.add(index);
        }
        const scorePlan=score=>({loss:score.loss,accuracy:score.accuracy,examples:score.examples,groups:copyGroups(score.groups)}),
            qualificationPlan=cachedBefore&&anchorIndices.every(index=>index>=0)?{
                schema:P.CAUSAL_QUALIFICATION_SCHEMA,before:scorePlan(cachedBefore.wide),beforeAnchor:scorePlan(cachedBefore.anchor),
                anchors:{...(source.language.knowledgeAnchors??Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,cachedBefore.anchor.groups[name].loss])))},
                anchorIndices,discoveryExamples,beforeDiscovery:hasDiscovery?scorePlan(cachedBefore.discovery):null,retentionExamples}:null;
        function beginGrowth(){
            if(growthPlanned)return candidatePending;growthPlanned=true;
            const {capacity,plan}=planGrowth(),beforeParameters=description().language.parameterCount;
            if(!plan){growth={beforeParameters,candidateParameters:null,accepted:false,reason:'MINNES- ELLER BERÄKNINGSBUDGET',
                controlLoss:null,candidateLoss:null,controlQualified:false,comparison:'retained',rejectedGroups:[],anchorRejectedGroups:[]};
                if(service){service.lastLanguageGrowth=growth;service.growthBudgetDeferrals=(service.growthBudgetDeferrals??0)+1;
                    service.languageWorkingBudget=capacity[0];}return null;}
            const {kind,add,attempt}=plan;
            growth={beforeParameters,candidateParameters:null,kind,add,reason:'JÄMFÖRS',controlLoss:null,candidateLoss:null,
                controlQualified:false,comparison:'retained',rejectedGroups:[],anchorRejectedGroups:[],accepted:false,planIndex:plan.cycleIndex};
            if(service){service.lastLanguageGrowth=growth;service.languageWorkingBudget=capacity[plan.cycleIndex];}show();
            const acknowledge=()=>{if(token!==generation||!timings.candidateExecuted)return;
                languageSearch.planner=P.causalGrowthStarted(languageSearch.planner,plan);
                languageSearch.attempts++;languageSearch.lastGrowthStep=source.language.steps;languageSearch.rejected=0;
                if(service)service.languageGrowthAttempts=(service.languageGrowthAttempts??0)+1;};
            candidatePending=timedWork('candidate',laneLimit>=3?2:parallel?1:0,'causal-grow-train',{examples:data.train,validationExamples:data.validation},
                {learningRate,...gradientOptions,trialSteps,...(normRecovery?{gradientMask:'norm-growth'}:{}),
                    growth:{kind,add,seed:(source.language.seed^source.language.steps^attempt)>>>0,
                        ...(normRecovery&&kind==='ffn'&&plan.featureRow!==undefined?{featureRow:plan.featureRow}:{})},
                    budgetMs:budget(),shouldCancel,...geometryOptions('candidate')}).then(result=>{acknowledge();return result;},
                        error=>{acknowledge();throw error;});
            candidatePending.catch(()=>{});
            return candidatePending;
        }
        async function trainControl(){
            const count=description().language.parameterCount,bytesPerShard=count*8,
                // At least the owned parent/wire source and gradient copies
                // cross the leaf path. Broad batches over a small head can
                // copy much more than they compute, especially with archives.
                copyBytes=data.train.length*2*(arrayBytes(source)+bytesPerShard),
                lanes=Array.from({length:laneLimit},(_,i)=>i).filter(i=>(i!==1||!!cachedBefore)&&(i!==2||!due)).slice(0,MAX_GRADIENT_WORKERS),
                compatible=[G.MODEL_SCHEMA,G.MACHINE_MODEL_SCHEMA].includes(source.schema)
                    &&(!source.machine||source.machine.ramBytes<=8192),
                eligible=trialSteps===1&&!causalPipelineUnavailable&&laneLimit>=5&&lanes.length>=2&&compatible&&data.train.length>=2
                    &&bytesPerShard<=MAX_GRADIENT_PACKET_BYTES&&bytesPerShard*data.train.length<=G.MAX_CAUSAL_GRADIENT_BYTES
                    &&copyBytes<=MAX_GRADIENT_COPY_BYTES
                    &&causalGradientTransportFits(source,data.train,data.validation,{learningRate,...gradientOptions,budgetMs:budget(),geometryHz:hooks.targetHz?.()??60});
            // More lanes can lose to their transport/register setup cost. Learn
            // the faster route from real, equally guarded training trials.
            // Different shapes retain separate timings. Occasional trials recheck them.
            const key=[count,source.language.width,source.language.layers,source.language.heads,source.language.ffn,source.language.context,
                source.language.factorRank??0,source.scene.geometry.count,source.files?.pages.length??0,source.tensor?.memory.pages.length??0,
                data.train.length,data.validation.length,laneLimit,trialSteps,gradientOptions.gradientStrategy??'mean',
                gradientOptions.gradientMask??'all',
                causalLanes[0].backendFor('causal-train',source,gradientOptions,{examples:data.train,validationExamples:data.validation})].join('/');
            if(causalSchedule?.key!==key){
                causalSchedule=routeHistory.get(key)??{key,mode:'direct',directSamples:0,pipelineSamples:0,
                    directUnitMs:null,pipelineUnitMs:null,sinceProbe:0,interval:12};
                routeHistory.delete(key);routeHistory.set(key,causalSchedule);
                if(routeHistory.size>8)routeHistory.delete(routeHistory.keys().next().value);
            }
            const schedule=causalSchedule,unit=row=>{const n=utf8.encode(row.input+row.target).length;return n*n+n;},
                workUnits=Math.max(1,2*data.train.reduce((sum,row)=>sum+unit(row),0)+data.validation.reduce((sum,row)=>sum+unit(row),0));
            schedule.copyBytes=copyBytes;schedule.pipelineEligible=eligible;
            let sharded=false;
            if(eligible&&!due){
                if(schedule.directSamples<2)sharded=false;
                else if(schedule.pipelineSamples<2){
                    // A clearly slower first probe must not immediately cause
                    // another burst. Recheck later using an ordinary trial.
                    if(schedule.pipelineSamples&&schedule.pipelineUnitMs>schedule.directUnitMs*1.1){
                        sharded=++schedule.sinceProbe>=12;if(sharded)schedule.sinceProbe=0;
                    }else sharded=true;
                }
                else{const preferred=schedule.pipelineUnitMs<schedule.directUnitMs*.98;
                    sharded=++schedule.sinceProbe>=schedule.interval?!preferred:preferred;
                    if(schedule.sinceProbe>=schedule.interval)schedule.sinceProbe=0;}
            }else if(eligible&&schedule.directSamples>=2&&schedule.pipelineSamples>=2)
                sharded=schedule.pipelineUnitMs<schedule.directUnitMs*.98;
            schedule.mode=sharded?'pipeline':'direct';
            function measured(result,elapsed){
                if(!eligible||due||result?.status!=='PASS'||shouldCancel()||model!==source||causalSchedule!==schedule)return;
                const name=sharded?'pipeline':'direct',time=elapsed/workUnits,old=schedule[name+'UnitMs'];
                schedule[name+'UnitMs']=old===null?time:old*.65+time*.35;schedule[name+'Samples']++;
                // Back off repeated losing probes. A competitive pipeline,
                // or a slower direct route, restores the normal probe period.
                if(schedule.pipelineUnitMs<=schedule.directUnitMs*1.1)schedule.interval=12;
                else if(sharded&&schedule.pipelineSamples>=2)schedule.interval=Math.min(96,schedule.interval*2);
            }
            if(!sharded){const started=clock();let result;
                try{return result=await timedWork('control',0,'causal-train',{examples:data.train,validationExamples:data.validation},
                    {learningRate,...gradientOptions,trialSteps,budgetMs:budget(),shouldCancel,...geometryOptions('control')});}
                finally{measured(result,Math.max(0,clock()-started));}}
            const started=clock(),shards=new Array(data.train.length),jobs=[];
            // Dispatch long sequences first to shorten the tail. Reduction
            // always uses the original indices, including for tied lengths.
            const dispatch=data.train.map((row,index)=>({index,cost:unit(row)})).sort((a,b)=>b.cost-a.cost);
            let cursor=0,budgetExpired=false,pipelineAborted=false,sawInline=false,leafTransitions=0;
            const leafCancelled=()=>pipelineAborted||shouldCancel();
            timings.controlStartedMs=Math.max(0,started-began);timings.controlExecutionLane='worker-pipeline';
            timings.gradientStaggerMs=CAUSAL_STAGGER_MS;
            if(service){service.pipelineShards=shards.length;service.pipelineCompletedShards=0;service.pipelineStartStaggerMs=CAUSAL_STAGGER_MS;}
            async function work(lane,ordinal){
                let first=true;
                while(cursor<data.train.length&&!budgetExpired){
                    need(!leafCancelled(),'GEOMETRIC_CANCELLED');const {index}=dispatch[cursor++];
                    // Offset only the initial fill. Ready lanes replenish at
                    // once; completed results are never delayed for display.
                    if(first&&ordinal)await causalDelay(ordinal*CAUSAL_STAGGER_MS,token,()=>!leafCancelled());
                    first=false;need(!leafCancelled(),'GEOMETRIC_CANCELLED');
                    if(clock()>=trialDeadline){budgetExpired=true;return;}
                    const measurement={};let result;
                    try{result=await causalWork(lane,'causal-gradient',source,{example:data.train[index]},
                        {budgetMs:budget(),shouldCancel:leafCancelled,...geometryOptions('control:'+index)},token,ownedJobs,measurement);}
                    finally{timings.controlExecuted||=measurement.executionStarted===true;}
                    active(token);need(!leafCancelled()&&model===source,'GEOMETRIC_CANCELLED');
                    leafTransitions+=result.virtualTransitions??0;sawInline||=measurement.executionLane!=='worker';
                    if(result.status!=='PASS'){budgetExpired=true;return;}
                    const shard=measurement.executionLane==='worker'?measurement.gradient:{example:{...result.example},
                        gradients:result.gradients,loss:result.loss,answerLoss:result.answerLoss,accuracy:result.accuracy,group:result.group};
                    need(shard,'GEOMETRIC_CAUSAL_GRADIENT_UNVERIFIED');shards[index]=shard;causalGradientBytes+=shard.gradients.byteLength;
                    // The ordered shard array is the sole owner until apply.
                    // Timing records must not retain a second gradient path.
                    delete measurement.gradient;
                    timings.gradientJobs++;timings.gradientWorkerElapsedSumMs+=measurement.executionLane==='worker'?result.cpuMs:0;
                    if(service){service.pipelineCompletedShards++;service.pipelineGradientJobs=(service.pipelineGradientJobs??0)+1;}
                }
            }
            try{
                for(const [ordinal,lane] of lanes.slice(0,shards.length).entries()){
                    const job=work(lane,ordinal);job.catch(()=>{});pipelineTasks.add(job);jobs.push(job);
                    job.then(()=>pipelineTasks.delete(job),()=>pipelineTasks.delete(job));
                }
                await Promise.all(jobs);active(token);need(!shouldCancel()&&model===source,'GEOMETRIC_CANCELLED');
                jobs.length=0;
                if(sawInline)causalPipelineUnavailable=true;
                if(budgetExpired)return {status:'BUDGET',model:null,updates:0};
                need(shards.every(Boolean),'GEOMETRIC_CAUSAL_GRADIENT_UNVERIFIED');
                const measurement={},result=await causalWork(0,'causal-apply',source,
                    {examples:data.train,shards,validationExamples:data.validation},
                    {learningRate,...gradientOptions,budgetMs:budget(),shouldCancel,...geometryOptions('control')},token,ownedJobs,measurement);
                // The apply receipt counts only reduction/update/after-probes;
                // actual independent gradient transitions are added once.
                timings.gradientApplyWorkerElapsedMs=measurement.executionLane==='worker'?result.cpuMs:null;
                if(measurement.executionLane!=='worker')causalPipelineUnavailable=true;
                if(service)service.pipelineTrainPasses=(service.pipelineTrainPasses??0)+1;
                measured(result,Math.max(0,clock()-started));
                return {...result,virtualTransitions:(result.virtualTransitions??0)+leafTransitions};
            }catch(error){
                pipelineAborted=true;trialAborted=true;requiredFailure??=error;
                for(const cancel of [...causalDelays])if(cancel.token===token)cancel();
                for(const job of ownedJobs)job.cancel('GEOMETRIC_CANCELLED');
                await Promise.allSettled(jobs);throw error;
            }finally{
                pipelineAborted=true;
                const finished=clock();timings.controlFinishedMs=Math.max(0,finished-began);
                timings.controlRoundTripMs=Math.max(0,finished-started);timings.controlWorkerElapsedMs=null;
                // Individual gradients live only until the single reduction.
                if(causalGradientOwner===token){causalGradientBytes=0;causalGradientOwner=null;}
                for(let i=0;i<shards.length;i++)shards[i]=null;
                jobs.length=0;
            }
        }
        function beginControl(){
            let acknowledged=false;
            const acknowledge=()=>{if(!acknowledged&&token===generation&&timings.controlExecuted){
                languageSearch.planner=P.causalRequestStarted(languageSearch.planner,requestPlan);acknowledged=true;}};
            return required(trainControl().then(result=>{acknowledge();return result;},error=>{acknowledge();throw error;}));
        }
        try{
        // All leaves use this exact immutable head. One ordered reducer makes
        // one update; only Main may select and acknowledge a replacement.
        let beforePending;
        if(cachedBefore){timings.beforeReused=true;timings.beforeStartedMs=timings.beforeFinishedMs=timings.beforeRoundTripMs=0;
            timings.beforeExecutionLane='exact-head-cache';beforePending=Promise.resolve(cachedBefore);
            if(service)service.sourceScoreReuses=(service.sourceScoreReuses??0)+1;
        }else{if(service)service.sourceScoreComputations=(service.sourceScoreComputations??0)+1;
            beforePending=required((async()=>{
                const wide=await timedWork('before',parallel?1:0,'causal-score',{examples:data.validation},
                    {budgetMs:budget(),shouldCancel,...geometryOptions('before',true)});
                active(token);if(wide.status!=='PASS')return {wide,anchor:null};
                const anchor=await timedWork('anchorBefore',parallel?1:0,'causal-score',{examples:data.anchorValidation},
                    {budgetMs:budget(),shouldCancel,...geometryOptions('anchorBefore',true)});
                active(token);if(anchor.status!=='PASS')return {wide,anchor,discovery:null};
                const discovery=hasDiscovery?await timedWork('discoveryBefore',parallel?1:0,'causal-score',{examples:discoveryExamples},
                    {budgetMs:budget(),shouldCancel,...geometryOptions('discoveryBefore',true)}):null;
                active(token);if(hasDiscovery&&discovery?.status!=='PASS')return {wide,anchor,discovery,retention:null};
                const retained=hasRetention?await timedWork('retentionBefore',parallel?1:0,'causal-score',{examples:retentionExamples},
                    {budgetMs:budget(),shouldCancel,...geometryOptions('retentionBefore',true)}):null;
                return {wide,anchor,discovery,retention:retained};
            })());}
        if(parallel&&due&&laneLimit>=3&&clock()<trialDeadline)beginGrowth();
        if(parallel)controlPending=beginControl();
        prefetchCausalDataset(pass+1,source.language.context,token,wanted,ordinaryExamples,trainingSelection,progressiveStage,teach?'one':undefined,chatgpt);
        const baseline=await beforePending,before=baseline.wide,beforeAnchor=baseline.anchor,beforeDiscovery=baseline.discovery,beforeRetention=baseline.retention;
        active(token);if(before.status!=='PASS')return before;if(beforeAnchor.status!=='PASS')return beforeAnchor;
        if(hasDiscovery&&beforeDiscovery?.status!=='PASS')return beforeDiscovery??{status:'BUDGET',model:null,updates:0};
        if(hasRetention&&beforeRetention?.status!=='PASS')return beforeRetention??{status:'BUDGET',model:null,updates:0};
        if(hasRetention&&beforeRetention.accuracy!==1){
            languageSearch.curriculumStage=0;
            if(service){service.languageCurriculum={...data.curriculumCoverage,reassessing:true};
                service.lastLanguageDecision={reason:'CURRICULUM_RECHECK',rejectedGroups:[],examples:data.train.length,round:datasetRound};}
            return {status:'RETAINED',trialKind:'geometric-knowledge-reassess',beforeLoss:before.loss,afterLoss:before.loss};
        }
        if(!cachedBefore)rememberCausalBaseline(source,data.validation,before,data.anchorValidation,beforeAnchor,discoveryExamples,beforeDiscovery,retentionExamples,beforeRetention);
        // Original anchors retain their twelve-row meaning. New procedural
        // probes are separate, fixed within each stage, and never enter TRAIN.
        const anchors=source.language.knowledgeAnchors??Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,beforeAnchor.groups[name].loss]));
        if(parallel&&due&&!candidatePending&&clock()<trialDeadline)beginGrowth();
        if(!controlPending)controlPending=beginControl();
        const trained=await controlPending;active(token);
        if(trained.status!=='PASS')return trained;
        const after=trained.validation;active(token);if(after.status!=='PASS')return after;
        const knowledgeProtection=score=>causalKnowledgeRetention(before,score,null,{requireNonRegression:true}),
            anchorProtection=score=>causalKnowledgeRetention(beforeAnchor,score,anchors,{requireNonRegression:false}),
            prequalified=(result,score)=>result?.status==='PASS'&&score?.status==='PASS'&&Number.isFinite(score.loss)
                &&score.loss<=before.loss+1e-10&&result.afterLoss<result.beforeLoss&&knowledgeProtection(score).accepted,
            quality=(wide,discovery)=>hasDiscovery?(wide.loss*before.examples+discovery.loss*beforeDiscovery.examples)
                /(before.examples+beforeDiscovery.examples):wide.loss,
            beforeQuality=quality(before,beforeDiscovery);
        let attemptedUpdates=trained.updates??0,
            registerTransitions=(before.virtualTransitions??0)+(beforeAnchor.virtualTransitions??0)+(beforeDiscovery?.virtualTransitions??0)
                +(beforeRetention?.virtualTransitions??0)+(trained.virtualTransitions??0);
        let primaryGuardData=null,primaryGuardBefore=null;const primaryGuardScores=new WeakMap();
        async function qualify(result,label){
            const out={qualified:false,anchor:null,anchorGate:null,discovery:null,retention:null,currentExactRetained:true,quality:null};
            if(!prequalified(result,result.validation))return out;
            const fused=result.qualification?.stoppedAt==='DEFERRED'?null:result.qualification,
                panel=async(name,examples)=>{
                    if(!fused)return timedWork(label+name[0].toUpperCase()+name.slice(1),laneLimit>=3?1:0,'causal-score',{examples},
                        {budgetMs:budget(),shouldCancel,...geometryOptions(label+name[0].toUpperCase()+name.slice(1),true)},result.model);
                    need(fused[name],'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
                    timings[label+name[0].toUpperCase()+name.slice(1)+'Reused']=true;
                    return fused[name];
                };
            out.anchor=await panel('anchor',data.anchorValidation);
            active(token);if(!fused)registerTransitions+=out.anchor.virtualTransitions??0;
            if(out.anchor.status!=='PASS')return out;
            out.anchorGate=anchorProtection(out.anchor);if(!out.anchorGate.accepted)return out;
            if(hasDiscovery){out.discovery=await panel('discovery',discoveryExamples);
                active(token);if(!fused)registerTransitions+=out.discovery.virtualTransitions??0;
                if(out.discovery.status!=='PASS'||out.discovery.loss>beforeDiscovery.loss+1e-10)return out;
                // The terminal stage has no next level to carry its panel
                // into prior retention. Once exact, its answers still count.
                if(beforeDiscovery.accuracy===1&&out.discovery.accuracy!==1){out.currentExactRetained=false;return out;}}
            if(hasRetention){out.retention=await panel('retention',retentionExamples);
                active(token);if(!fused)registerTransitions+=out.retention.virtualTransitions??0;
                if(out.retention.status!=='PASS'||out.retention.accuracy!==1)return out;}
            if(source.sharedFeatures){
                if(!primaryGuardData)try{primaryGuardData=await O.prepareDatasetAsync(learnerReplay(session,source),
                    {vocab:source.vocab,context:source.context,maxExamples:MAX_EXAMPLES,trainRound},
                    {isCancelled:shouldCancel});}
                catch(error){if(error.message==='OMNI_CANCELLED')throw new Error('GEOMETRIC_CANCELLED');throw error;}
                const opts={budgetMs:budget(),shouldCancel};
                if(!primaryGuardBefore)primaryGuardBefore=await scoreSharedPrimary(source,primaryGuardData.validation,opts);
                if(primaryGuardBefore.status!=='PASS'||primaryGuardBefore.metricsComplete!==true
                    ||primaryGuardBefore.examples!==primaryGuardData.validation.count)return out;
                const candidate=await scoreSharedPrimary(result.model,primaryGuardData.validation,{...opts,budgetMs:budget()});active(token);
                if(candidate.status!=='PASS'||candidate.metricsComplete!==true||candidate.examples!==primaryGuardData.validation.count)return out;
                const anchors=prepareRetention(primaryGuardData.validation,primaryGuardBefore,source),
                    retentionGate=retention(primaryGuardBefore,candidate,primaryGuardData.validation.groups,anchors),
                    gate={...retentionGate,accepted:retentionGate.accepted&&candidate.loss<=primaryGuardBefore.loss+1e-10
                        &&(primaryGuardBefore.accuracy!==1||candidate.accuracy===1),beforeLoss:primaryGuardBefore.loss,afterLoss:candidate.loss};
                out.primaryGate=gate;
                if(service)service.sharedPrimaryGuard=copyRetention(gate);
                if(!gate.accepted){out.sharedPrimaryRejected=true;return out;}
                primaryGuardScores.set(result,candidate);
            }
            out.quality=quality(result.validation,out.discovery);out.qualified=true;return out;
        }
        let controlResult=trained,controlCheck=await qualify(trained,'control'),controlWide=after;
        const initialControlCheck=controlCheck;
        const initialRejected=knowledgeProtection(after).rejected;
        if(!recovering&&!factorTrial&&P.shouldRetryCausalControl({stalled:languageSearch.stalled,gradientMask:gradientOptions.gradientMask??'all',
            trainBeforeLoss:trained.beforeLoss,trainAfterLoss:trained.afterLoss,beforeLoss:before.loss,afterLoss:after.loss,
            rejectedDomains:initialRejected,retries:0,remainingMs:budget(),
            estimatedWorkMs:Math.max(1,timings.controlRoundTripMs??300),reserveMs:50,commandWaiting:!wanted()})){
            const retry=await timedWork('retry',0,'causal-train',{examples:data.train,validationExamples:data.validation},
                {learningRate,gradientStrategy:'domain-minnorm',trialSteps,budgetMs:budget(),shouldCancel,...geometryOptions('retry')});
            active(token);attemptedUpdates+=retry.updates??0;registerTransitions+=retry.virtualTransitions??0;
            const check=retry.status==='PASS'?await qualify(retry,'retry'):{qualified:false};
            if(service){service.languageRetries=(service.languageRetries??0)+Number(timings.retryExecuted);
                service.lastLanguageRetry={executed:timings.retryExecuted===true,status:retry.status,qualified:check.qualified,
                    sourceSteps:source.language.steps,examples:data.train.length,trialSteps,learningRate,afterLoss:retry.validation?.loss??null};}
            if(check.qualified&&(!controlCheck.qualified||check.quality+1e-8<controlCheck.quality)){
                controlResult=retry;controlCheck=check;controlWide=retry.validation;}
        }
        const controlQualified=controlCheck.qualified;
        let selected=controlQualified?controlResult:null,selectedScore=selected?controlWide:null,
            selectedAnchorScore=selected?controlCheck.anchor:null,selectedDiscoveryScore=selected?controlCheck.discovery:null,
            selectedRetentionScore=selected?controlCheck.retention:null;
        if(!candidatePending&&(due||normRecovery&&selected)&&clock()<trialDeadline)beginGrowth();
        if(candidatePending){
            growth.controlLoss=controlWide.loss;growth.controlQuality=controlCheck.quality;
            growth.controlQualified=controlQualified;growth.comparison=controlQualified?'control':'retained';show();
            try{
                const candidate=await candidatePending;active(token);
                growth.candidateParameters=candidate.growthAfterParameters??candidate.growth?.afterParameters??null;
                attemptedUpdates+=candidate.updates??0;registerTransitions+=candidate.virtualTransitions??0;
                if(candidate.status==='PASS'&&candidate.validation?.status==='PASS'){
                    const score=candidate.validation,protection=knowledgeProtection(score),check=await qualify(candidate,'candidate');
                    growth.candidateLoss=score.loss;growth.candidateQuality=check.quality;
                    growth.rejectedGroups=[...protection.rejected];growth.anchorRejectedGroups=[...(check.anchorGate?.rejected??[])];
                    if(check.qualified&&(!normRecovery||candidate.activatedGrowthOutputs>0)
                        &&causalGrowthHasAdvantage(beforeQuality,controlCheck.quality??beforeQuality,controlQualified,check.quality)){
                        selected=candidate;selectedScore=score;selectedAnchorScore=check.anchor;selectedDiscoveryScore=check.discovery;selectedRetentionScore=check.retention;
                        retainGrowth=true;growth.reason='VÄNTAR PÅ SPARNING';
                    }else growth.reason=!protection.accepted?'KUNSKAPSOMRÅDE SKYDDAT'
                        :check.anchorGate&&!check.anchorGate.accepted?'HISTORISK KUNSKAP SKYDDAD'
                        :check.discovery?.status==='PASS'&&check.discovery.loss>beforeDiscovery.loss+1e-10?'NYTT FÖRMÅGEPROV SKYDDAT'
                :check.sharedPrimaryRejected?'SYMBOLUPPGIFT SKYDDAD':!check.currentExactRetained?'TIDIGARE FÖRMÅGEPROV SKYDDAT'
                        :check.retention?.status==='PASS'&&check.retention.accuracy!==1?'TIDIGARE FÖRMÅGEPROV SKYDDAT'
                        :check.anchor?.status==='BUDGET'||check.discovery?.status==='BUDGET'||check.retention?.status==='BUDGET'?'BUDGET':'INGEN MÄTBAR FÖRDEL';
                }else growth.reason='BUDGET';
            }catch(error){
                if(error.message==='GEOMETRIC_CANCELLED'){growth.reason='AVBRUTET';throw error;}
                if(['GEOMETRIC_LANGUAGE_GROWTH_OCCUPIED','GEOMETRIC_LANGUAGE_OVERLAP','GEOMETRIC_LANGUAGE_INVALID',
                    'CAUSAL_EXECUTION_PARAMETER_LIMIT','CAUSAL_PARAMETER_CAPACITY','CAUSAL_FFN_INVALID','CAUSAL_LAYERS_INVALID','CAUSAL_BATCH_DOMAIN_BYTE_LIMIT',
                    'REGISTERS_BUDGET_EXCEEDED','REGISTERS_CAPACITY_EXCEEDED','REGISTERS_ARRAY_LIMIT','REGISTERS_TREE_LIMIT'].includes(error.message))growth.reason=error.message==='GEOMETRIC_LANGUAGE_GROWTH_OCCUPIED'?'VIKTUTRYMMET ÄR UPPTAGET':'KAPACITETSGRÄNS';
                else throw error;
            }
        }
        // A completed probe advances coverage, never the number of retained
        // changes. Only the ordinary checkpoint acknowledgement below can do that.
        const factorDelta=factorTrial&&selected?G.causalFactorChanges(source,selected.model,factorMask):null;
        if(factorTrial){
            active(token);need(!shouldCancel()&&source===model,'GEOMETRIC_CANCELLED');
            factorSweep.tested=factorSweep.tested%components+1;
            if(factorSweep.tested===components)factorSweep.cycles++;
        }
        const keptDiscovery=selectedDiscoveryScore??beforeDiscovery;
        function advanceCurriculum(score){
            if(token===generation&&wanted()&&!shouldCancel()&&hasDiscovery&&score?.status==='PASS'
                &&data.curriculumCoverage?.replayOverlap===0&&data.curriculumCoverage?.baseOverlap===0
                &&O.CAUSAL_KNOWLEDGE_DOMAINS.every(name=>score.groups[name]?.accuracy===1))
                languageSearch.curriculumStage=Math.min(3,progressiveStage+1);
        }
        if(service){service.languageTrials=(service.languageTrials??0)+1;service.languageAttemptedUpdates=(service.languageAttemptedUpdates??0)+attemptedUpdates;
            service.initialLanguageGroups??=copyGroups(before.groups);
            service.languageTrainingLoss=(selected??controlResult).afterLoss;service.languageValidationLoss=before.loss;
            service.languageGroupedMetrics=copyGroups(before.groups);service.languageRetention=knowledgeProtection(selectedScore??controlWide);
            service.languageAnchorGroupedMetrics=copyGroups((selectedAnchorScore??beforeAnchor).groups);
            service.languageAnchorValidationLoss=(selectedAnchorScore??beforeAnchor).loss;
            service.languageAnchorRetention=selectedAnchorScore?anchorProtection(selectedAnchorScore):controlCheck.anchorGate;
            service.languageValidationCoverage={...data.validationCoverage};service.languageCurriculum={...data.curriculumCoverage};
            service.languageDiscoveryLoss=keptDiscovery?.loss??null;service.languageDiscoveryAccuracy=keptDiscovery?.accuracy??null;
            service.languageDiscoveryGroups=copyGroups(keptDiscovery?.groups);
            service.languageDiscoveryRetentionAccuracy=(selectedRetentionScore??beforeRetention)?.accuracy??null;
            service.languageAccepted=false;service.languageLearningRate=learningRate;
            const protection=knowledgeProtection(selectedScore??controlWide);
            service.lastLanguageDecision={contributions,reason:selected?'SAVING':!(controlResult.afterLoss<controlResult.beforeLoss)?'NO_TRAIN_GAIN'
                :!protection.accepted?'DOMAIN_REGRESSION':controlCheck.anchorGate&&!controlCheck.anchorGate.accepted?'ANCHOR_REGRESSION'
                :controlCheck.discovery?.status==='PASS'&&controlCheck.discovery.loss>beforeDiscovery.loss+1e-10?'DISCOVERY_REGRESSION'
                :controlCheck.sharedPrimaryRejected?'SHARED_PRIMARY_REGRESSION':!controlCheck.currentExactRetained?'DISCOVERY_RETENTION'
                :controlCheck.retention?.status==='PASS'&&controlCheck.retention.accuracy!==1?'DISCOVERY_RETENTION'
                :controlCheck.anchor?.status==='BUDGET'||controlCheck.discovery?.status==='BUDGET'||controlCheck.retention?.status==='BUDGET'?'VALIDATION_BUDGET':'VALIDATION_REGRESSION',
                rejectedGroups:[...protection.rejected],controlRejectedGroups:[...knowledgeProtection(controlWide).rejected],
                anchorRejectedGroups:[...(controlCheck.anchorGate?.rejected??[])],examples:data.train.length,aquariusExample:aquaSample,round:datasetRound,trialSteps,trainingSelection,
                progressiveStage,gradientStrategy:gradientOptions.gradientStrategy??'mean',
                gradientMask:controlResult!==trained?'all':gradientOptions.gradientMask??'all'};
            service.registerTransitions=(service.registerTransitions??0)+registerTransitions;}
        if(recoveryPlan){
            const protection=knowledgeProtection(after),check=initialControlCheck,
                firstRejection=!(trained.afterLoss<trained.beforeLoss)?'NO_TRAIN_GAIN':!protection.accepted?'DOMAIN_REGRESSION'
                    :check.anchorGate&&!check.anchorGate.accepted?'ANCHOR_REGRESSION'
                    :check.discovery?.status==='PASS'&&check.discovery.loss>beforeDiscovery.loss+1e-10?'DISCOVERY_REGRESSION'
                    :check.sharedPrimaryRejected?'SHARED_PRIMARY_REGRESSION':!check.currentExactRetained?'DISCOVERY_RETENTION'
                    :check.retention?.status==='PASS'&&check.retention.accuracy!==1?'DISCOVERY_RETENTION'
                    :check.qualified?'QUALIFIED':'VALIDATION_BUDGET',
                completedSteps=trained.status==='PASS'?trained.updates??0:0,
                finalChanged=trained.native?.changedCoefficients,
                observed=Number.isSafeInteger(finalChanged)&&finalChanged>=0
                    ?trained.native?.changedCoefficientWrites??(completedSteps===1?finalChanged:null):null,
                changedCoefficients=Number.isSafeInteger(observed)&&observed>=0?observed:null;
            recoveryState=P.recordCausalRecovery(recoveryState,recoveryPlan,{firstRejection,completedSteps,
                changedCoefficients,zeroUpdateSteps:changedCoefficients===0?completedSteps:null,
                trainBeforeLoss:Number.isFinite(trained.beforeLoss)?trained.beforeLoss:null,
                trainAfterLoss:Number.isFinite(trained.afterLoss)?trained.afterLoss:null});
            if(service)service.learningRecovery={...recoveryState.last,skippedZeroRates:[...recoveryPlan.skippedZeroRates]};
        }
        timings.computeAndSelectionMs=Math.max(0,clock()-computeBegan);
        if(adapt&&trained.status==='PASS')rates.observe(languageSearch.rateIndex,learningRate,trained.beforeLoss,trained.afterLoss);
        const trialKind=due?'geometric-knowledge-growth':'geometric-knowledge-train';
        if(!selected){hooks.geometryHold?.('COMPLETING');languageSearch.rejected++;languageSearch.stalled++;
            if(!languageSearch.balanced&&languageSearch.stalled>=4){languageSearch.balanced=true;languageSearch.rateIndex=0;languageSearch.rateRetries=0;}
            // A different row and a different rate on every rejection locked
            // these finite pools into a small repeating family of pairs.
            // Give each balanced rate several distinct batches before moving
            // on; no rejected candidate state is promoted or accumulated.
            else if(!balanced||++languageSearch.rateRetries>=P.AUTOMATIC_RATES.length){
                languageSearch.rateRetries=0;languageSearch.rateIndex=(languageSearch.rateIndex+1)%P.AUTOMATIC_RATES.length;}
            qwenLesson?.(false);
            lesson?.(trained.before,false);
            advanceCurriculum(beforeDiscovery);return {status:'RETAINED',trialKind,beforeLoss:before.loss,afterLoss:before.loss};}
        selected.model.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>
            [name,Math.min(anchors[name],beforeAnchor.groups[name].loss,selectedAnchorScore.groups[name].loss)]));
        const selectedDescription=admittedDescriptions.get(selected.model);
        if(selectedDescription?.language)admittedDescriptions.set(selected.model,{...selectedDescription,
            language:{...selectedDescription.language,knowledgeAnchors:{...selected.model.language.knowledgeAnchors}}});
        hooks.geometryHold?.('AWAITING_SAVE');
        const checkpointBegan=clock(),decision=service?.lastLanguageDecision;timings.phase='CHECKPOINT';let saved;
        try{saved=await commitSaved(selected.model,O.cloneSession(session),token,{operation:'GEMENSAM KUNSKAPSINLÄRNING',status:'PASS',updates:selected.updates,
            beforeLoss:before.loss,afterLoss:selectedScore.loss,growth:retainGrowth,groupedMetrics:copyGroups(selectedScore.groups)},deadline,wanted,true);active(token);}
        catch(error){
            if(decision)decision.reason=error.message==='GEOMETRIC_CANCELLED'?'INTERRUPTED':'SAVE_FAILED';
            throw error;
        }
        finally{timings.checkpointMs=Math.max(0,clock()-checkpointBegan);}
        if(service&&service.lastLanguageDecision===decision){
            service.languageAccepted=!!saved;
            decision.reason=saved?'ACCEPTED':'INTERRUPTED';
            if(saved){
                service.languageValidationLoss=selectedScore.loss;
                service.languageGroupedMetrics=copyGroups(selectedScore.groups);
            }
        }
        if(saved){const primaryScore=primaryGuardScores.get(selected);if(primaryScore)acceptedRetention(primaryScore);
            if(factorDelta)factorSweep={...factorSweep,...factorDelta,accepted:factorSweep.accepted+1};
            rememberCausalBaseline(model,data.validation,selectedScore,data.anchorValidation,selectedAnchorScore,discoveryExamples,selectedDiscoveryScore,retentionExamples,selectedRetentionScore);advanceCurriculum(selectedDiscoveryScore);languageSearch.rejected=0;languageSearch.stalled=0;languageSearch.rateRetries=0;if(retainGrowth){growth.accepted=true;growth.reason='STÖRRE MODELL BEHÅLLEN';
            if(service)service.languageGrowths=(service.languageGrowths??0)+1;}}
        else if(retainGrowth)growth.reason='EJ SPARAD';
        qwenLesson?.(saved);
        lesson?.(trained.before,saved);
        return {status:saved?'PASS':'CANCELLED',trialKind,beforeLoss:before.loss,afterLoss:selectedScore.loss};
        }catch(error){
            const failure=requiredFailure??error;
            // A late worker is terminated by its lane. Only an uncommitted
            // training trial can expire here. All sibling receipts are
            // discarded below. Save, integrity and protocol errors still fail.
            if(failure.message==='GEOMETRIC_CAUSAL_WORKER_TIMEOUT'&&token===generation&&
                model===source&&!uncertain&&timings.phase==='COMPUTE'){
                timings.computeAndSelectionMs=Math.max(0,clock()-computeBegan);
                return {status:'BUDGET',timeout:true,trialKind:'geometric-knowledge'};
            }
            if(balanced&&token===generation&&visible&&hooks.isActive()&&wanted()&&model===source&&['CAUSAL_BATCH_DOMAIN_BYTE_LIMIT','REGISTERS_BUDGET_EXCEEDED',
                'REGISTERS_CAPACITY_EXCEEDED','REGISTERS_ARRAY_LIMIT','REGISTERS_TREE_LIMIT'].includes(failure.message)){
                // This optional private trial published no replacement. Close
                // every branch in finally; the next ordinary bounded attempt
                // starts from the same admitted head with the smaller plan.
                languageSearch.balanceBlockedKey=balanceKey;
                timings.computeAndSelectionMs=Math.max(0,clock()-computeBegan);
                if(service)service.lastLanguageDecision={reason:'BALANCE_CAPACITY',rejectedGroups:[],examples:data.train.length,
                    round:datasetRound,gradientStrategy:'domain-minnorm'};
                return {status:'RETAINED',trialKind:'geometric-knowledge-capacity',beforeLoss:service?.languageValidationLoss??null,
                    afterLoss:service?.languageValidationLoss??null};
            }
            throw failure;
        }finally{
            const cleanupBegan=clock();timings.phase='CLEANUP';
            trialAborted=true;for(const cancel of [...causalDelays])if(cancel.token===token)cancel();
            for(const job of ownedJobs)job.cancel('GEOMETRIC_CANCELLED');
            await Promise.allSettled([controlPending,candidatePending].filter(Boolean));
            await Promise.allSettled([...pipelineTasks]);
            if(token===generation)causalCandidateBytes=0;
            if(causalGradientOwner===token){causalGradientBytes=0;causalGradientOwner=null;}
            timings.cleanupMs=Math.max(0,clock()-cleanupBegan);timings.totalMs=Math.max(0,clock()-began);timings.phase='SETTLED';
            const overlap=(a,b)=>a===null||b===null||timings[a+'FinishedMs']===null||timings[b+'FinishedMs']===null?0:
                Math.max(0,Math.min(timings[a+'FinishedMs'],timings[b+'FinishedMs'])-Math.max(timings[a+'StartedMs'],timings[b+'StartedMs']));
            timings.roundTripOverlapMs=overlap('before','control')+overlap('candidate','control');
        }
    }
    async function generateLanguageOnce(prompt,control=null,query=null){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
        return perform(async token=>{
            const wanted=()=>!control||control===liveControl&&!control.cancelled&&!control.stopRequested&&control.query===query&&clock()<control.deadline;
            observeModel();const result=await causalWork(0,'causal-generate',model,{prompt},{maxTokens:32,budgetMs:15000,
                shouldCancel:()=>token!==generation||!visible||!hooks.isActive()||!wanted(),geometryHz:hooks.targetHz?.()??60,
                ...(typeof hooks.geometryPhase==='function'?{onGeometryPhase:event=>{
                    active(token);need(wanted(),'GEOMETRIC_CANCELLED');
                    need(event?.verified===true&&event.source==='geometric-registers'&&event.registerSample,'GEOMETRIC_UNVERIFIED_PHASE');
                    hooks.geometryPhase({...event,scoring:false,scoringLabel:'generate',workId:'generate:'+token});
                }}:{})},token);active(token);
            if(result.status!=='PASS'){put('geom-answer','Textprovets budget nådd · modellen är kvar.');return {...status(),status:result.status};}
            put('geom-answer',(result.text||'(slut på sekvens)')+' · egen transformer · '+model.language.steps+' träningssteg');
            hooks.recordOperation?.({kind:'geometric-language-generate',cpuMs:result.cpuMs,units:result.generatedTokens,errors:0});
            return {...status(),status:'PASS',answer:result.text,generatedTokens:result.generatedTokens};
        });
    }
    async function predictOnce(value,control=null,query=null){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;return perform(async token=>{
            const wanted=()=>!control||control===liveControl&&!control.cancelled&&!control.stopRequested&&control.query===query&&clock()<control.deadline;
            observeModel();const observation=query??O.encodeObservation(value,model),
                result=await (observation.append?G.observeAsync:G.predictAsync)(model,observation.input,{shouldCancel:()=>token!==generation||!visible||!hooks.isActive()||!wanted(),yieldEvery:4});active(token);
            if(result.status!=='PASS'){put('geom-answer','Provets beräkningsbudget nådd · modellens tillstånd är kvar.');return {...status(),status:result.status};}
            const event={operation:'GEOMETRISK AVLÄSNING',status:result.status,answer:result.answer,next:result.next,
                cpuMs:result.cpuMs,transitions:result.transitions};
            const saved=await commitSaved(result.model,O.cloneSession(session),token,event,control?.deadline??Infinity,wanted);active(token);
            if(!saved)return {...status(),status:'CANCELLED'};
            put('geom-answer',String(result.answer)+' · '+(Math.max(...result.probabilities)*100).toFixed(1)+' %');
            hooks.recordOperation?.({kind:'geometric-predict',cpuMs:result.cpuMs??0,units:1,errors:0});return {...status(),status:'PASS',answer:result.answer,next:result.next,probabilities:Array.from(result.probabilities)};
        });
    }
    function pointId(value){
        if(value===undefined){const field=$('geom-point-id')?.value;value=field?.trim()?Number(field):hooks.selection?.()??0;}
        need(Number.isInteger(value)&&value>=0&&value<model.scene.geometry.count,'GEOMETRIC_POINT_ID_INVALID');return value;
    }
    function showPoint(point){
        if($('geom-point-id'))$('geom-point-id').value=String(point.pointId);
        for(let axis=0;axis<3;axis++)if($('geom-point-'+['x','y','z'][axis]))$('geom-point-'+['x','y','z'][axis]).value=String(point.localPosition[axis]);
        put('geom-point-result','Punkt '+point.pointId+' · lokalt XYZ '+Array.from(point.localPosition,value=>value.toFixed(5)).join(' / ')
            +'\n12 bit per axel · positionen snäpps till en volymcell.');return point;
    }
    async function readPoint(id){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;available();idle();observeModel();
        return showPoint(G.inspectPoint(model,pointId(id)));
    }
    async function readRelation(query){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;available();idle();observeModel();
        return G.readGeometricRelation(model,query);
    }
    async function readRelations(queries){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;available();idle();observeModel();
        return G.readGeometricRelations(model,queries);
    }
    async function movePoint(id,localXYZ){
        const prepared=await prepare();if(prepared.status==='CANCELLED')return prepared;
        return perform(async token=>{
            observeModel();const point=pointId(id),before=G.describe(model),candidate=G.editPoint(model,point,localXYZ),after=G.describe(candidate);active(token);
            need(['seed','rng','steps','transitions'].every(key=>before[key]===after[key]),'GEOMETRIC_EDIT_CONTROL_STATE_CHANGED');
            need(candidate.scene.time===model.scene.time,'GEOMETRIC_EDIT_FRAME_CHANGED');
            const event={operation:'GEOMETRISK XYZ-REDIGERING',status:'PASS',pointId:point,updates:0};
            await commitSaved(candidate,O.cloneSession(session),token,event);active(token);
            resetTraining();resetRetention();
            message='Punktens XYZ-läge sparat i samma modell · inga träningssteg eller räknare har lagts till.';show();
            const observed=showPoint(G.inspectPoint(model,point));return {...status(),status:'PASS',point:observed};
        });
    }
    function setVisible(value){visible=!!value;if(!visible){cancel('HIDDEN');return;}ensureModel();if(resumed&&hooks.canObserveModel?.()!==false)observeModel();publish(model);show();
        if(hooks.qwenTutor)studio.warmStudent();
    }
    const safe=fn=>()=>{Promise.resolve().then(fn).catch(error=>{message=String(error.message||error);hooks.notice?.(message);show();});};
    $('geom-add')?.addEventListener('click',safe(()=>addMaterial()));
    $('geom-predict')?.addEventListener('click',safe(()=>predict()));
    $('geom-point-read')?.addEventListener('click',safe(()=>readPoint()));
    $('geom-point-write')?.addEventListener('click',safe(()=>movePoint(pointId(),['x','y','z'].map(axis=>Number($('geom-point-'+axis)?.value)))));
    $('geom-program')?.addEventListener('input',()=>{programDirty=true;show();});
    $('geom-program-run')?.addEventListener('click',safe(()=>hooks.requestProgram?hooks.requestProgram():runProgram()));
    $('geom-doom-load')?.addEventListener('click',safe(()=>hooks.requestDoom?hooks.requestDoom(true):loadDoom()));
    $('geom-doom-unload')?.addEventListener('click',safe(()=>hooks.requestDoom?hooks.requestDoom(false):unloadDoom()));
    $('geom-doom-ai')?.addEventListener('click',safe(()=>toggleDoomAI()));
    $('geom-doom-clock')?.addEventListener('change',safe(()=>setDoomClockMode($('geom-doom-clock').value)));
    show();
    function askLab(prompt){
        if(!visible||!hooks.isActive())return null;
        const fallback=()=>studio.ask(prompt)?.then(result=>result?{answer:result.answer,
            source:'Hyperspace',domain:domainName(result.group)}:null);
        const resolve=result=>result?{answer:result.answer,source:result.source??'Snabbsvar',
            domain:domainName(result.group)}:fallback();
        const local=studio.quick(prompt,session.rsi);
        return local?.then?local.then(resolve):resolve(local);
    }
    const api={prepare,start,pause,cancel,askLab,addMaterial,predict,reserveMatrix,enableFactorLearning,enableLanguage,readPoint,readRelation,readRelations,movePoint,runProgram,loadDoom,unloadDoom,runGuest,inputGuest,toggleDoomAI,setDoomClockMode,status,model:()=>model?G.cloneModel(model):null,session:()=>O.cloneSession(session)};
    return {api,status,setVisible,cancel};
}
