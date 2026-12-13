/* Explicit real-time clock for the geometry state. The caller owns sampling,
 * rendering and matrix jobs. No timer, scheduler, interpolation or compute
 * counter lives here. samples counts strictly advancing clock observations,
 * not rendered frames, matrix evaluations or neural updates. */
import {MAX_SCENE_TIME} from './RelationCloudMath.js';
const MAX_TIME=MAX_SCENE_TIME;
const defaultNow=()=>globalThis.performance?.now?.()??Date.now();
const requireValue=(ok,code)=>{if(!ok)throw new RangeError(code);};

// Render admission only: changing from a slow activity pulse to fresh state
// must not inherit the pulse's later deadline. No simulation progress lives
// here; record() is called only after an actual renderer submission.
export function createFramePacer(){
    let deadline=0,last=null,lastHz=null;
    const checked=(at,hz)=>{requireValue(Number.isFinite(at)&&at>=0&&(last===null||at>=last),'FRAME_STAMP_INVALID');
        requireValue(Number.isFinite(hz)&&hz>0&&hz<=120,'FRAME_RATE_INVALID');};
    function due(at,hz){checked(at,hz);
        // A skipped slow pulse must not postpone a later fresh frame. Only
        // record() changes the committed deadline after a real submission.
        const next=last!==null&&hz!==lastHz?last+1000/hz:deadline;
        return next===0||at+.35>=next;
    }
    function record(at,hz){checked(at,hz);const step=1000/hz;
        deadline=lastHz===hz&&deadline?deadline+step:at+step;
        if(deadline<=at+.35)deadline=at+step;
        last=at;lastHz=hz;
    }
    function reset(){deadline=0;last=null;lastHz=null;}
    return Object.freeze({due,record,reset});
}
function finite(value,lo,hi,code){requireValue(typeof value==='number'&&Number.isFinite(value)&&value>=lo&&value<=hi,code);return value;}
function stamp(value){return finite(value,0,Number.MAX_VALUE,'GEOMETRY_CLOCK_STAMP_INVALID');}
function simulationTime(value){return finite(value,0,MAX_TIME,'GEOMETRY_CLOCK_TIME_INVALID');}

export function createGeometryClock({now=defaultNow}={}){
    requireValue(typeof now==='function','GEOMETRY_CLOCK_SOURCE_INVALID');
    let running=false,time=0,baseTime=0,rate=1,budgetSeconds=10;
    let startedAt=null,lastStamp=null,elapsedMs=0,durationMs=10000;
    let limitedByTime=false,stopReason=null,samples=0,runs=0;

    function checkedStamp(value){
        value=stamp(value);
        requireValue(lastStamp===null||value>=lastStamp,'GEOMETRY_CLOCK_STAMP_BACKWARDS');
        return value;
    }
    function sampledElapsed(at){return Math.max(elapsedMs,Math.min(durationMs,Math.max(0,at-startedAt)));}
    function advance(at){
        lastStamp=at;
        if(!running)return time;
        elapsedMs=sampledElapsed(at);
        const next=Math.min(MAX_TIME,baseTime+elapsedMs*rate/1000);
        if(next>time){time=next;samples++;}
        if(elapsedMs>=durationMs){running=false;stopReason=limitedByTime?'TIME_LIMIT':'BUDGET_REACHED';}
        return time;
    }
    function status(at=now()){
        // A read may follow a supplied mock sample whose stamp is later than
        // now(). It never rewinds the stored clock or admits new work.
        at=stamp(at);
        const elapsed=running?sampledElapsed(at):elapsedMs;
        return Object.freeze({running,time,rate,elapsedMs:elapsed,budgetSeconds,
            stopReason,samples,runs,deadlineAt:startedAt===null||budgetSeconds===0?null:startedAt+durationMs,
            deadlineReached:budgetSeconds>0&&startedAt!==null&&(elapsed>=durationMs),maxTime:MAX_TIME});
    }
    function start({time:initialTime=time,rate:nextRate=1,budgetSeconds:nextBudget=10}={}){
        simulationTime(initialTime);finite(nextRate,.1,16,'GEOMETRY_CLOCK_RATE_INVALID');
        requireValue(Number.isInteger(nextBudget)&&nextBudget>=0&&nextBudget<=60,'GEOMETRY_CLOCK_BUDGET_INVALID');
        requireValue(!running,'GEOMETRY_CLOCK_ALREADY_RUNNING');
        const at=checkedStamp(now()),roomMs=(MAX_TIME-initialTime)/nextRate*1000;
        time=baseTime=initialTime;rate=nextRate;budgetSeconds=nextBudget;
        startedAt=lastStamp=at;elapsedMs=0;durationMs=nextBudget===0?roomMs:Math.min(nextBudget*1000,roomMs);
        limitedByTime=nextBudget===0||roomMs<=nextBudget*1000;stopReason=durationMs===0?'TIME_LIMIT':null;
        running=durationMs>0;runs++;return status(at);
    }
    function sample(at=now()){return advance(checkedStamp(at));}
    function stop(at=now()){
        at=checkedStamp(at);const wasRunning=running;
        advance(at);
        if(wasRunning&&running){running=false;stopReason='PAUSED';}
        return time;
    }
    function reset(nextTime=0){
        simulationTime(nextTime);running=false;time=baseTime=nextTime;
        rate=1;budgetSeconds=10;startedAt=lastStamp=null;elapsedMs=0;durationMs=10000;
        limitedByTime=false;stopReason=null;samples=0;runs=0;return status(0);
    }
    return Object.freeze({start,sample,stop,reset,status});
}
