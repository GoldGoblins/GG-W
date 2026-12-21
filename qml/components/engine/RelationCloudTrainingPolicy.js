/* Bounded search metadata only. Fine steps continue trying new training
 * samples after coarse steps are rejected; the validation gate is unchanged.
 * No model, decoded weights, trial history or cache is retained here. */
import {CAUSAL_KNOWLEDGE_DOMAINS} from './RelationCloudOmni.js';
export const AUTOMATIC_RATES=Object.freeze([.1,.05,.2,.025,.0125,.00625,.003125,.0015625,.00078125]);
// Feedback for ordinary live six-domain updates. Recovery, matched growth
// and factor sweeps own their rate schedules. On alternate ordinary trials
// try the previously most productive TRAIN rate. New observations decay
// that preference. Neither validation labels nor chat enter this estimate.
export function liveRates(){
    const scores=new Map();
    let trials=0,reused=0;
    function choose(index){
        const normal=AUTOMATIC_RATES[index];
        if(trials%2!==1||scores.size<2)return normal;
        let best=normal,gain=0;
        for(const [rate,value] of scores)if(value>gain){best=rate;gain=value;}
        return best;
    }
    function observe(index,rate,before,after){
        if(!AUTOMATIC_RATES.includes(rate)||!(before>0)||!Number.isFinite(before)||!Number.isFinite(after)||after<0)return;
        const gain=Math.max(-1,(before-after)/before);
        for(const [r,n] of scores)scores.set(r,n*.95);
        scores.set(rate,scores.has(rate)? .6*scores.get(rate)+.4*gain:gain);
        trials++;
        if(AUTOMATIC_RATES[index]!==rate)reused++;
    }
    return {choose,observe,stats:()=>({trials,reused})};
}

export const FINE_START=4;
export const AUTOMATIC_GROWTH=Object.freeze([1,2,4,8]);
export const CAUSAL_GROWTH_CYCLE=Object.freeze([
    ...AUTOMATIC_GROWTH.map(add=>Object.freeze({kind:'ffn',add})),Object.freeze({kind:'layer',add:1})]);
const MAX_ROUND=0xffffffff;
const need=(ok,code)=>{if(!ok)throw new Error(code);};

export const CAUSAL_QUALIFICATION_SCHEMA='gg.cloud-geometric.causal.qualification.v1';
// The same pure gate is used by Main and by a finite native trial. Main still
// independently admits the candidate and decides whether it may be saved.
export function causalKnowledgeRetention(before,after,anchors=null,{requireNonRegression=false}={}){
    need(typeof requireNonRegression==='boolean','GEOMETRIC_KNOWLEDGE_RETENTION_OPTIONS_INVALID');
    const groups={},rejected=[];
    for(const name of CAUSAL_KNOWLEDGE_DOMAINS){
        const old=before?.groups?.[name],next=after?.groups?.[name],valid=old?.examples>0&&next?.examples===old.examples
            &&Number.isFinite(old.loss)&&Number.isFinite(next.loss),anchor=anchors?.[name]??old?.loss,
            allowance=Number.isFinite(anchor)?Math.max(.05,anchor*.05):null,
            stepAllowance=requireNonRegression?0:allowance,
            accepted=valid&&Number.isFinite(anchor)&&next.loss<=anchor+allowance+1e-10&&next.loss<=old.loss+stepAllowance+1e-10;
        groups[name]={beforeLoss:old?.loss??null,afterLoss:next?.loss??null,anchorLoss:anchor??null,allowance:stepAllowance,
            ...(requireNonRegression?{anchorAllowance:allowance}:{}),examples:old?.examples??0,accepted};if(!accepted)rejected.push(name);
    }
    return {accepted:rejected.length===0,toleranceAbsolute:requireNonRegression?0:.05,toleranceRelative:requireNonRegression?0:.05,
        ...(requireNonRegression?{requireNonRegression:true,anchorToleranceAbsolute:.05,anchorToleranceRelative:.05}:{}),groups,rejected};
}
const qualificationNeed=ok=>need(ok,'GEOMETRIC_CAUSAL_QUALIFICATION_INVALID');
export function causalQualificationScore(rows,values,scope){
    qualificationNeed(Array.isArray(rows)&&rows.length>0&&rows.length<=32&&values instanceof Float64Array
        &&values.byteOffset===0&&values.buffer instanceof ArrayBuffer&&values.byteLength===values.buffer.byteLength&&values.length===rows.length*2);
    const groups={};for(let index=0;index<rows.length;index++){
        const loss=values[index*2],accuracy=values[index*2+1];
        qualificationNeed(Number.isFinite(loss)&&loss>=0&&Number.isFinite(accuracy)&&accuracy>=0&&accuracy<=1);
        const group=groups[rows[index].group]??= {loss:0,accuracy:0,examples:0};group.loss+=loss;group.accuracy+=accuracy;group.examples++;
    }
    for(const group of Object.values(groups)){group.loss/=group.examples;group.accuracy/=group.examples;}
    const metrics=Object.values(groups);return {status:'PASS',loss:metrics.reduce((sum,row)=>sum+row.loss,0)/metrics.length,
        accuracy:metrics.reduce((sum,row)=>sum+row.accuracy,0)/metrics.length,examples:rows.length,groups,scope};
}
export function checkCausalQualificationPlan(plan,validation){
    qualificationNeed(exactFields(plan,['schema','before','beforeAnchor','anchors','anchorIndices','discoveryExamples','beforeDiscovery','retentionExamples',
        ...(Object.hasOwn(plan??{},'deferGuards')?['deferGuards']:[])])
        &&(plan.deferGuards===undefined||plan.deferGuards===true)
        &&plan.schema===CAUSAL_QUALIFICATION_SCHEMA&&Array.isArray(validation)&&validation.length>0&&validation.length<=32
        &&Array.isArray(plan.anchorIndices)&&plan.anchorIndices.length>0&&plan.anchorIndices.length<=32
        &&new Set(plan.anchorIndices).size===plan.anchorIndices.length
        &&plan.anchorIndices.every(index=>Number.isInteger(index)&&index>=0&&index<validation.length)
        &&Array.isArray(plan.discoveryExamples)&&plan.discoveryExamples.length<=32
        &&Array.isArray(plan.retentionExamples)&&plan.retentionExamples.length<=32
        &&exactFields(plan.anchors,CAUSAL_KNOWLEDGE_DOMAINS)&&Object.values(plan.anchors).every(value=>Number.isFinite(value)&&value>=0));
    const score=(value,rows)=>{
        qualificationNeed(exactFields(value,['loss','accuracy','examples','groups'])&&Number.isFinite(value.loss)&&value.loss>=0
            &&Number.isFinite(value.accuracy)&&value.accuracy>=0&&value.accuracy<=1&&value.examples===rows.length);
        const counts={};for(const row of rows)counts[row.group]=(counts[row.group]??0)+1;
        qualificationNeed(exactFields(value.groups,Object.keys(counts)));
        for(const [name,count] of Object.entries(counts)){
            const group=value.groups[name];qualificationNeed(exactFields(group,['loss','accuracy','examples'])&&group.examples===count
                &&Number.isFinite(group.loss)&&group.loss>=0&&Number.isFinite(group.accuracy)&&group.accuracy>=0&&group.accuracy<=1);
        }
        const groups=Object.values(value.groups);qualificationNeed(groups.reduce((sum,row)=>sum+row.loss,0)/groups.length===value.loss
            &&groups.reduce((sum,row)=>sum+row.accuracy,0)/groups.length===value.accuracy);
    };
    score(plan.before,validation);score(plan.beforeAnchor,plan.anchorIndices.map(index=>validation[index]));
    if(plan.discoveryExamples.length)score(plan.beforeDiscovery,plan.discoveryExamples);else qualificationNeed(plan.beforeDiscovery===null);
    return true;
}
// Missing panels name the next required work; a rejection ends the chain.
export function causalQualificationStage(plan,result,receipt){
    if(!(result.validation?.status==='PASS'&&result.validation.loss<=plan.before.loss+1e-10&&result.afterLoss<result.beforeLoss
        &&causalKnowledgeRetention(plan.before,result.validation,null,{requireNonRegression:true}).accepted))return 'WIDE_REJECTED';
    if(!receipt.anchor)return 'ANCHOR';if(receipt.anchor.status==='BUDGET')return 'ANCHOR_BUDGET';
    if(!causalKnowledgeRetention(plan.beforeAnchor,receipt.anchor,plan.anchors).accepted)return 'ANCHOR_REJECTED';
    if(plan.discoveryExamples.length){
        if(!receipt.discovery)return 'DISCOVERY';if(receipt.discovery.status==='BUDGET')return 'DISCOVERY_BUDGET';
        if(receipt.discovery.loss>plan.beforeDiscovery.loss+1e-10||plan.beforeDiscovery.accuracy===1&&receipt.discovery.accuracy!==1)return 'DISCOVERY_REJECTED';
    }
    if(plan.retentionExamples.length){
        if(!receipt.retention)return 'RETENTION';if(receipt.retention.status==='BUDGET')return 'RETENTION_BUDGET';
        if(receipt.retention.accuracy!==1)return 'RETENTION_REJECTED';
    }
    return 'QUALIFIED';
}

const boundedCounter=value=>Number.isInteger(value)&&value>=0&&value<=MAX_ROUND;
const exactFields=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).length===keys.length&&keys.every(key=>Object.hasOwn(value,key));
function validateCausalSearch(state){
    need(exactFields(state,['growthAttempt','growthCursor','strategyAttempt'])&&boundedCounter(state.growthAttempt)
        &&Number.isInteger(state.growthCursor)&&state.growthCursor>=0&&state.growthCursor<CAUSAL_GROWTH_CYCLE.length
        &&boundedCounter(state.strategyAttempt),'GEOMETRIC_CAUSAL_SEARCH_INVALID');
}
export function initialCausalSearch(){return Object.freeze({growthAttempt:0,growthCursor:0,strategyAttempt:0});}

function causalGrowthDescriptor(state,cycleIndex,ffn){
    const {kind,add}=CAUSAL_GROWTH_CYCLE[cycleIndex];
    return Object.freeze({attempt:state.growthAttempt,fromCursor:state.growthCursor,cycleIndex,kind,add,sourceFfn:ffn,
        ...(kind==='ffn'?{featureRow:state.growthAttempt%2?0:Math.floor(state.growthAttempt/2)%ffn}:{})});
}
// Feasibility is a bounded scheduling hint. The existing executor must still
// admit the actual source, grown layout, memory, result and knowledge gates.
// Merely planning or skipping an unavailable shape consumes no attempt.
export function planCausalGrowth(state,{feasible=[true,true,true,true,true],ffn}={}){
    validateCausalSearch(state);
    need(Array.isArray(feasible)&&feasible.length===CAUSAL_GROWTH_CYCLE.length
        &&feasible.every(value=>typeof value==='boolean'),'GEOMETRIC_CAUSAL_GROWTH_PLAN_INVALID');
    need(Number.isInteger(ffn)&&ffn>=8&&ffn<=4096,'GEOMETRIC_CAUSAL_GROWTH_PLAN_INVALID');
    need(state.growthAttempt<MAX_ROUND,'GEOMETRIC_CAUSAL_GROWTH_EXHAUSTED');
    for(let distance=0;distance<CAUSAL_GROWTH_CYCLE.length;distance++){
        const index=(state.growthCursor+distance)%CAUSAL_GROWTH_CYCLE.length,entry=CAUSAL_GROWTH_CYCLE[index];
        if(feasible[index]&&(entry.kind!=='ffn'||ffn+entry.add<=4096))return causalGrowthDescriptor(state,index,ffn);
    }
    return null;
}
// Call only when the existing job reports actual execution started. Returning
// a new current state makes an old descriptor fail on a second acknowledgement;
// this metadata never grants execution or checkpoint authority of its own.
export function causalGrowthStarted(state,plan){
    validateCausalSearch(state);
    need(plan&&Number.isInteger(plan.cycleIndex)&&plan.cycleIndex>=0&&plan.cycleIndex<CAUSAL_GROWTH_CYCLE.length
        &&Number.isInteger(plan.sourceFfn)&&plan.sourceFfn>=8&&plan.sourceFfn<=4096,
        'GEOMETRIC_CAUSAL_GROWTH_PLAN_INVALID');
    const expected=causalGrowthDescriptor(state,plan.cycleIndex,plan.sourceFfn),keys=Object.keys(expected);
    need(exactFields(plan,keys)&&keys.every(key=>plan[key]===expected[key])
        &&(plan.kind!=='ffn'||plan.sourceFfn+plan.add<=4096),'GEOMETRIC_CAUSAL_GROWTH_PLAN_STALE');
    need(state.growthAttempt<MAX_ROUND,'GEOMETRIC_CAUSAL_GROWTH_EXHAUSTED');
    return Object.freeze({...state,growthAttempt:state.growthAttempt+1,growthCursor:(plan.cycleIndex+1)%CAUSAL_GROWTH_CYCLE.length});
}

// Rotate the eight-slot request cycle once per completed cycle. Full updates
// and longer private trials therefore do not remain on one round residue.
// This counter follows actual control starts, independently of TRAIN rounds,
// accepted updates, growth starts, rates and retries of the same TRAIN batch.
export function planCausalRequest(state,{balanced=false,factorized=false,stalled=0}={}){
    validateCausalSearch(state);
    need(typeof balanced==='boolean'&&typeof factorized==='boolean'&&boundedCounter(stalled),
        'GEOMETRIC_CAUSAL_REQUEST_PLAN_INVALID');
    need(state.strategyAttempt<MAX_ROUND,'GEOMETRIC_CAUSAL_STRATEGY_EXHAUSTED');
    const attempt=state.strategyAttempt,phase=(attempt%8+Math.floor(attempt/8)%8)%8,
        gradientMask=balanced&&factorized&&phase!==0?'norm':'all',
        trialSteps=balanced&&stalled>=8?(phase===0?4:phase===4?2:1):1;
    return Object.freeze({attempt,phase,balanced,factorized,stalled,gradientMask,trialSteps});
}
export function causalRequestStarted(state,plan){
    validateCausalSearch(state);
    need(exactFields(plan,['attempt','phase','balanced','factorized','stalled','gradientMask','trialSteps']),
        'GEOMETRIC_CAUSAL_REQUEST_PLAN_INVALID');
    const expected=planCausalRequest(state,plan);
    need(Object.keys(expected).every(key=>plan[key]===expected[key]),'GEOMETRIC_CAUSAL_REQUEST_PLAN_STALE');
    return Object.freeze({...state,strategyAttempt:state.strategyAttempt+1});
}

// Per-head search hints only. The controller replaces this state whenever
// its admitted source or rehearsal revision changes. No model, source key,
// row, held-out answer or adoption authority enters this bounded record.
const RECOVERY_SCHEMA='gg.cloud-geometric.causal.search-feedback.v1',RECOVERY_STEPS=[1,2,4],
    RECOVERY_STRATEGIES=['mean','domain-minnorm'],RECOVERY_MASKS=['norm','all'],
    RECOVERY_MODES=RECOVERY_STEPS.length*RECOVERY_STRATEGIES.length*RECOVERY_MASKS.length,
    RECOVERY_CELLS=RECOVERY_MODES*AUTOMATIC_RATES.length;
function recoveryMode(strategy,mask,steps){
    const a=RECOVERY_STRATEGIES.indexOf(strategy),b=RECOVERY_MASKS.indexOf(mask),c=RECOVERY_STEPS.indexOf(steps);
    need(a>=0&&b>=0&&c>=0,'GEOMETRIC_CAUSAL_RECOVERY_OPTIONS_INVALID');
    return (a*RECOVERY_MASKS.length+b)*RECOVERY_STEPS.length+c;
}
function recoveryState(state){
    need(exactFields(state,['schema','attempt','zeros','seen','cursors','last'])&&state.schema===RECOVERY_SCHEMA
        &&boundedCounter(state.attempt)&&Array.isArray(state.zeros)&&state.zeros.length===RECOVERY_CELLS
        &&state.zeros.every(value=>Number.isInteger(value)&&value>=0&&value<=2)
        &&Array.isArray(state.seen)&&state.seen.length===RECOVERY_CELLS&&state.seen.every(value=>typeof value==='boolean')
        &&Array.isArray(state.cursors)&&state.cursors.length===RECOVERY_MODES
        &&state.cursors.every(value=>Number.isInteger(value)&&value>=0&&value<AUTOMATIC_RATES.length),
        'GEOMETRIC_CAUSAL_RECOVERY_STATE_INVALID');
    if(state.last!==null){
        need(exactFields(state.last,['round','rateIndex','gradientMask','trialSteps','gradientStrategy','firstRejection',
            'completedSteps','zeroUpdateSteps','changedCoefficients','trainBeforeLoss','trainAfterLoss','trainGain']),
            'GEOMETRIC_CAUSAL_RECOVERY_STATE_INVALID');
        recoveryFeedback(state.last,state.last.trialSteps);
        need(boundedCounter(state.last.round)&&Number.isInteger(state.last.rateIndex)&&state.last.rateIndex>=0
            &&state.last.rateIndex<AUTOMATIC_RATES.length,'GEOMETRIC_CAUSAL_RECOVERY_STATE_INVALID');
        recoveryMode(state.last.gradientStrategy,state.last.gradientMask,state.last.trialSteps);
        need(state.last.trainGain===(state.last.trainBeforeLoss===null?null:state.last.trainBeforeLoss-state.last.trainAfterLoss),
            'GEOMETRIC_CAUSAL_RECOVERY_STATE_INVALID');
    }
}
function recoveryFeedback(value,steps){
    const optionalInteger=value=>value===null||Number.isSafeInteger(value)&&value>=0;
    need(typeof value.firstRejection==='string'&&/^[A-Z][A-Z0-9_]{0,47}$/.test(value.firstRejection)
        &&Number.isInteger(value.completedSteps)&&value.completedSteps>=0&&value.completedSteps<=steps
        &&optionalInteger(value.zeroUpdateSteps)&&(value.zeroUpdateSteps===null||value.zeroUpdateSteps<=value.completedSteps)
        &&optionalInteger(value.changedCoefficients)
        &&(value.trainBeforeLoss===null&&value.trainAfterLoss===null
            ||Number.isFinite(value.trainBeforeLoss)&&value.trainBeforeLoss>=0&&Number.isFinite(value.trainAfterLoss)&&value.trainAfterLoss>=0)
        &&!(value.changedCoefficients>0&&value.zeroUpdateSteps===value.completedSteps)
        &&!(value.changedCoefficients===0&&value.zeroUpdateSteps!==null&&value.zeroUpdateSteps!==value.completedSteps),
        'GEOMETRIC_CAUSAL_RECOVERY_FEEDBACK_INVALID');
}
export function initialCausalRecovery(){
    return Object.freeze({schema:RECOVERY_SCHEMA,attempt:0,zeros:Object.freeze(new Array(RECOVERY_CELLS).fill(0)),
        seen:Object.freeze(new Array(RECOVERY_CELLS).fill(false)),cursors:Object.freeze(new Array(RECOVERY_MODES).fill(0)),last:null});
}
export function planCausalRecovery(state,{round,rateIndex,gradientMask,trialSteps,gradientStrategy='domain-minnorm'}={}){
    recoveryState(state);need(state.attempt<MAX_ROUND,'GEOMETRIC_CAUSAL_RECOVERY_EXHAUSTED');
    need(boundedCounter(round)&&Number.isInteger(rateIndex)&&rateIndex>=0&&rateIndex<AUTOMATIC_RATES.length,
        'GEOMETRIC_CAUSAL_RECOVERY_OPTIONS_INVALID');
    const mode=recoveryMode(gradientStrategy,gradientMask,trialSteps),base=mode*AUTOMATIC_RATES.length,skipped=[];
    const eligible=index=>index<FINE_START||state.zeros[base+index]<2;
    for(let i=0;i<AUTOMATIC_RATES.length;i++)if(!eligible(i))skipped.push(i);
    let selected=-1;
    // Explore untried rates in the requested mode first. A hint never changes
    // the mask, derivative strategy, step budget or caller-owned TRAIN round.
    for(let i=0;i<AUTOMATIC_RATES.length;i++){
        const index=(rateIndex+i)%AUTOMATIC_RATES.length;
        if(eligible(index)&&!state.seen[base+index]){selected=index;break;}
    }
    if(selected<0)for(let i=0;i<AUTOMATIC_RATES.length;i++){
        const index=(state.cursors[mode]+i)%AUTOMATIC_RATES.length;
        if(eligible(index)){selected=index;break;}
    }
    // Coarse rates remain eligible, so repeated zero evidence cannot stop
    // learning or exhaust this finite selection scan.
    need(selected>=0,'GEOMETRIC_CAUSAL_RECOVERY_STATE_INVALID');
    return Object.freeze({attempt:state.attempt,round,requestedRateIndex:rateIndex,rateIndex:selected,learningRate:AUTOMATIC_RATES[selected],
        gradientMask,trialSteps,gradientStrategy,skippedZeroRates:Object.freeze(skipped)});
}
export function recordCausalRecovery(state,plan,feedback){
    recoveryState(state);
    need(plan&&exactFields(plan,['attempt','round','requestedRateIndex','rateIndex','learningRate','gradientMask','trialSteps',
        'gradientStrategy','skippedZeroRates'])&&plan.attempt===state.attempt,'GEOMETRIC_CAUSAL_RECOVERY_PLAN_STALE');
    const expected=planCausalRecovery(state,{round:plan.round,rateIndex:plan.requestedRateIndex,gradientMask:plan.gradientMask,
        trialSteps:plan.trialSteps,gradientStrategy:plan.gradientStrategy});
    need(Object.keys(expected).every(key=>key==='skippedZeroRates'
        ?Array.isArray(plan[key])&&plan[key].length===expected[key].length&&plan[key].every((value,i)=>value===expected[key][i])
        :plan[key]===expected[key]),'GEOMETRIC_CAUSAL_RECOVERY_PLAN_STALE');
    need(exactFields(feedback,['firstRejection','completedSteps','zeroUpdateSteps','changedCoefficients','trainBeforeLoss','trainAfterLoss']),
        'GEOMETRIC_CAUSAL_RECOVERY_FEEDBACK_INVALID');recoveryFeedback(feedback,plan.trialSteps);
    const zeros=state.zeros.slice(),seen=state.seen.slice(),cursors=state.cursors.slice(),
        mode=recoveryMode(plan.gradientStrategy,plan.gradientMask,plan.trialSteps),cell=mode*AUTOMATIC_RATES.length+plan.rateIndex,
        complete=feedback.completedSteps===plan.trialSteps,
        observed=!['CANCELLED','ERROR'].includes(feedback.firstRejection)&&!feedback.firstRejection.includes('BUDGET'),
        allZero=complete&&observed&&feedback.changedCoefficients===0&&feedback.zeroUpdateSteps===feedback.completedSteps;
    if(feedback.completedSteps>0){seen[cell]=true;cursors[mode]=(plan.rateIndex+1)%AUTOMATIC_RATES.length;}
    // Require two complete, positively observed all-zero attempts. Missing,
    // partial or cancelled observations provide no zero-update evidence.
    if(allZero)zeros[cell]=Math.min(2,zeros[cell]+1);
    else if(feedback.changedCoefficients>0)zeros[cell]=0;
    const last=Object.freeze({round:plan.round,rateIndex:plan.rateIndex,gradientMask:plan.gradientMask,trialSteps:plan.trialSteps,
        gradientStrategy:plan.gradientStrategy,...feedback,
        trainGain:feedback.trainBeforeLoss===null?null:feedback.trainBeforeLoss-feedback.trainAfterLoss});
    return Object.freeze({schema:RECOVERY_SCHEMA,attempt:state.attempt+1,zeros:Object.freeze(zeros),seen:Object.freeze(seen),
        cursors:Object.freeze(cursors),last});
}

const CAUSAL_DOMAINS=new Set(['language','arithmetic','logic','geometry','science','state']);
// This only admits optional search work. The original source, exact TRAIN
// batch, actual full-mask result and both validation gates remain in Workbench.
export function shouldRetryCausalControl({stalled,gradientMask,trainBeforeLoss,trainAfterLoss,beforeLoss,afterLoss,
    rejectedDomains,retries,remainingMs,estimatedWorkMs,reserveMs,commandWaiting}={}){
    need(boundedCounter(stalled)&&boundedCounter(retries)&&['all','norm','norm-growth'].includes(gradientMask)
        &&[trainBeforeLoss,trainAfterLoss,beforeLoss,afterLoss,remainingMs,reserveMs].every(value=>Number.isFinite(value)&&value>=0)
        &&Number.isFinite(estimatedWorkMs)&&estimatedWorkMs>0&&typeof commandWaiting==='boolean'
        &&Array.isArray(rejectedDomains)&&rejectedDomains.length<=CAUSAL_DOMAINS.size
        &&rejectedDomains.every(name=>CAUSAL_DOMAINS.has(name))&&new Set(rejectedDomains).size===rejectedDomains.length,
        'GEOMETRIC_CAUSAL_RETRY_PLAN_INVALID');
    return stalled>=4&&gradientMask==='norm'&&trainAfterLoss<trainBeforeLoss&&afterLoss<beforeLoss
        &&rejectedDomains.length>0&&retries===0&&!commandWaiting&&remainingMs>estimatedWorkMs+reserveMs;
}

export function initialSampling(){return {rateIndex:0,sampleRound:0};}

// Zero-based attempt index within the current service. One matched candidate
// is compared per scheduled iteration, independently of the chosen increment.
export function selectGrowthStep(attemptIndex){
    need(Number.isInteger(attemptIndex)&&attemptIndex>=0&&attemptIndex<=MAX_ROUND,'GEOMETRIC_GROWTH_ATTEMPT_INVALID');
    return AUTOMATIC_GROWTH[attemptIndex%AUTOMATIC_GROWTH.length];
}

function validate(state){
    need(state&&Number.isInteger(state.rateIndex)&&state.rateIndex>=0&&state.rateIndex<AUTOMATIC_RATES.length,'GEOMETRIC_RATE_INDEX_INVALID');
    need(Number.isInteger(state.sampleRound)&&state.sampleRound>=0&&state.sampleRound<=MAX_ROUND,'GEOMETRIC_SAMPLE_ROUND_INVALID');
}
function nextRound(round){need(round<MAX_ROUND,'GEOMETRIC_SAMPLE_ROUND_EXHAUSTED');return round+1;}

export function samplingPhase(state){validate(state);return state.rateIndex<FINE_START?'COARSE':'FINE';}

export function selectLearningRate(state,override){
    validate(state);
    // The automatic list explicitly includes its one smaller floor. An
    // externally supplied rate keeps the existing .001 admission boundary.
    if(override===undefined)return AUTOMATIC_RATES[state.rateIndex];
    need(Number.isFinite(override)&&override>=.001&&override<=1,'GEOMETRIC_RATE_INVALID');return override;
}

export function rejectedSampling(state,fixed=false){
    validate(state);need(typeof fixed==='boolean','GEOMETRIC_RATE_MODE_INVALID');
    if(fixed)return {rateIndex:0,sampleRound:nextRound(state.sampleRound)};
    if(state.rateIndex<FINE_START-1)return {rateIndex:state.rateIndex+1,sampleRound:state.sampleRound};
    return {rateIndex:state.rateIndex===AUTOMATIC_RATES.length-1?FINE_START:state.rateIndex+1,sampleRound:nextRound(state.sampleRound)};
}

export function acceptedSampling(state,fixed=false){
    validate(state);need(typeof fixed==='boolean','GEOMETRIC_RATE_MODE_INVALID');
    return {rateIndex:!fixed&&state.rateIndex>=FINE_START?state.rateIndex:0,sampleRound:0};
}
