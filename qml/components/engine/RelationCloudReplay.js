/* Deterministic replay of the existing resident RV32I coordinate machine.
 * One immutable anchor and one committed current state replace a per-step
 * state/frame tape. Backward seeking recomputes from the anchor; it is not
 * an O(1) inverse instruction or a zero-history replay of external inputs.
 * Guest clocks, assets and live input are deliberately outside this contract.
 */
import * as C from './RelationCloudGeometricComputer.js';

export const REPLAY_SCHEMA='gg.cloud-geometric-replay.v1';
export const MAX_COUNTER=2**48-1,CHUNK_INSTRUCTIONS=128;
const owners=new WeakMap(),clock=()=>globalThis.performance?.now?.()??Date.now();
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
function owner(handle){const record=owners.get(handle);need(record&&!record.closed,'REPLAY_HANDLE_INVALID');return record;}
function options(value){
    need(value&&typeof value==='object'&&!Array.isArray(value)
        &&Object.keys(value).every(key=>['budgetMs','shouldCancel','onProgress'].includes(key)),'REPLAY_OPTIONS_INVALID');
    const result={budgetMs:value.budgetMs??15000,shouldCancel:value.shouldCancel,onProgress:value.onProgress};
    need(Number.isFinite(result.budgetMs)&&result.budgetMs>=0&&result.budgetMs<=3600000,'REPLAY_BUDGET_INVALID');
    for(const key of ['shouldCancel','onProgress'])need(result[key]===undefined||typeof result[key]==='function','REPLAY_CALLBACK_INVALID');
    return result;
}
class ReplayBudget extends Error{}
class ReplayCancelled extends Error{constructor(){super('REPLAY_CANCELLED');}}
export function createReplay(model){
    need(model?.schema===C.MACHINE_MODEL_SCHEMA&&model.machine?.schema===C.PROCESSOR_SCHEMA,'REPLAY_RESIDENT_RV32I_REQUIRED');
    const anchor=C.cloneModel(model),processor=C.inspectProcessor(anchor),description=C.describe(anchor),handle=Object.freeze({});
    owners.set(handle,{schema:REPLAY_SCHEMA,anchor,current:anchor,currentInstructions:0,
        anchorRetired:processor.retired,maximumInstructions:Math.min(MAX_COUNTER-processor.retired,MAX_COUNTER-description.transitions),
        busy:false,closed:false,lastExecutedInstructions:0,totalExecutedInstructions:0});
    return handle;
}
export function snapshotReplay(handle){const record=owner(handle);need(!record.busy,'REPLAY_BUSY');return C.cloneModel(record.current);}
function retainedBytes(record){
    const seen=new Set(),buffers=new Set(),visit=value=>{
        if(!value||typeof value!=='object'||seen.has(value))return;seen.add(value);
        if(ArrayBuffer.isView(value)){buffers.add(value.buffer);return;}
        if(value instanceof ArrayBuffer){buffers.add(value);return;}
        for(const child of Object.values(value))visit(child);
    };
    visit(record.anchor);visit(record.current);return [...buffers].reduce((sum,buffer)=>sum+buffer.byteLength,0);
}
export function replayStats(handle){const record=owner(handle);return {
    schema:REPLAY_SCHEMA,targetUnit:'retired-instructions-since-anchor',currentInstructions:record.currentInstructions,
    anchorRetiredInstructions:record.anchorRetired,maximumInstructions:record.maximumInstructions,busy:record.busy,
    retainedSnapshotCount:record.anchor===record.current?1:2,historySnapshotCount:0,retainedArrayBytes:retainedBytes(record),
    lastExecutedInstructions:record.lastExecutedInstructions,totalExecutedInstructions:record.totalExecutedInstructions,
    byteScope:'Unique committed anchor/current ArrayBuffers only; excludes in-flight recomputation and core temporaries, caller snapshots, JavaScript/runtime, GC and GPU.',
    replayScope:'Resident deterministic RV32I only; backward seek recomputes from one anchor. No guest clock/input, frames, training or external I/O replay.'
};}
export function releaseReplay(handle){const record=owners.get(handle);if(!record)return false;
    record.closed=true;record.anchor=null;record.current=null;owners.delete(handle);return true;
}
export async function seekReplay(handle,targetInstructions,opts={}){
    const record=owner(handle);need(!record.busy,'REPLAY_BUSY');record.busy=true;
    let executedInstructions=0,attemptedInstructions=0,optionsValue=null,began=clock(),fromInstructions=record.currentInstructions,
        recomputedFromAnchor=false,workingInstructions=fromInstructions;
    const receipt=(status,details={})=>({status,targetInstructions,currentInstructions:record.currentInstructions,
        fromInstructions,recomputedFromAnchor,executedInstructions,attemptedInstructions,elapsedMs:clock()-began,...details});
    try{
        optionsValue=options(opts);need(Number.isSafeInteger(targetInstructions)&&targetInstructions>=0
            &&targetInstructions<=record.maximumInstructions,'REPLAY_TARGET_INVALID');
        const check=()=>{
            if(record.closed||owners.get(handle)!==record)throw new ReplayCancelled();
            if(optionsValue.shouldCancel?.())throw new ReplayCancelled();
            if(record.closed||owners.get(handle)!==record)throw new ReplayCancelled();
            if(optionsValue.budgetMs&&clock()-began>=optionsValue.budgetMs)throw new ReplayBudget();
        };
        const progress=(completed=false)=>{
            check();optionsValue.onProgress?.(Object.freeze({targetInstructions,committedInstructions:record.currentInstructions,
                workingInstructions,executedInstructions,attemptedInstructions,recomputedFromAnchor,completed}));check();
        };
        check();recomputedFromAnchor=targetInstructions<record.currentInstructions;
        workingInstructions=recomputedFromAnchor?0:record.currentInstructions;
        let next=recomputedFromAnchor?record.anchor:record.current;
        progress();
        while(workingInstructions<targetInstructions){
            check();const count=Math.min(CHUNK_INSTRUCTIONS,targetInstructions-workingInstructions),
                completedInstructions=executedInstructions,completedAttempts=attemptedInstructions,start=workingInstructions,
                remaining=optionsValue.budgetMs?Math.max(.001,optionsValue.budgetMs-(clock()-began)):0,
                result=await C.runProcessorAsync(next,{instructions:count,continuous:false,budgetMs:remaining,yieldEvery:4,
                    shouldCancel:()=>{check();return false;},
                    onProgress:event=>{
                        executedInstructions=completedInstructions+event.retiredInstructions;
                        attemptedInstructions=completedAttempts+event.attemptedInstructions;
                        workingInstructions=start+event.retiredInstructions;progress();
                    }});
            check();executedInstructions=completedInstructions+result.retiredInstructions;
            attemptedInstructions=completedAttempts+result.attemptedInstructions;workingInstructions=start+result.retiredInstructions;
            if(result.status==='BUDGET')return receipt('BUDGET');
            need(result.status==='PASS'&&result.retiredInstructions>=0&&result.retiredInstructions<=count
                &&result.processor.retired===record.anchorRetired+workingInstructions,'REPLAY_RESULT_INVALID');
            if(result.retiredInstructions<count)return receipt(result.stopReason==='HALTED'?'HALTED':'UNREACHABLE',
                {reachableInstructions:workingInstructions,stopReason:result.stopReason,trapCode:result.trapCode});
            next=result.model;
        }
        progress(true);check();need(Number.isSafeInteger(record.totalExecutedInstructions+executedInstructions),'REPLAY_COUNTER_EXHAUSTED');
        // All callbacks and exact-target checks precede this single commit.
        // A cancelled, expired, faulted or early-halted working state never
        // replaces the previously committed current coordinates.
        record.current=next;record.currentInstructions=targetInstructions;
        return receipt('PASS');
    }catch(error){
        if(error instanceof ReplayBudget)return receipt('BUDGET');
        if(error instanceof ReplayCancelled||error?.message==='GEOMETRIC_CANCELLED')throw new Error('REPLAY_CANCELLED');
        throw error;
    }finally{
        record.lastExecutedInstructions=executedInstructions;
        if(Number.isSafeInteger(record.totalExecutedInstructions+executedInstructions))record.totalExecutedInstructions+=executedInstructions;
        record.busy=false;
    }
}
