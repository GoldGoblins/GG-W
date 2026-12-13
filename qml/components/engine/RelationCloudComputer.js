/* One bounded owner for the existing workbenches. Inspector navigation does
 * not grant or revoke a run: pin owns admission until work/cleanup finishes.
 * Auto is a workload heuristic, not hardware detection: CPU through 4096
 * points, GPU above that when supported. GPU errors are never auto-retried.
 */
const HEARTBEAT_MS=100,DRAIN_MS=5000,CLEANUP_MS=5000;
const need=(value,code)=>{if(!value)throw new Error(code);};
const message=error=>String(error?.message||error||'COMPUTER_ERROR');
const copy=value=>value===undefined?null:structuredClone(value);
function deferred(){let resolve;const promise=new Promise(done=>resolve=done);return {promise,resolve};}

export function createComputer({tasks,isActive=()=>true,isBusy=()=>false,pin=()=>{},onChange=()=>{},
    now=()=>performance.now(),setTimer=(fn,ms)=>setTimeout(fn,ms),clearTimer=id=>clearTimeout(id)}={}){
    need(tasks&&typeof tasks==='object'&&Object.keys(tasks).length,'COMPUTER_TASKS_REQUIRED');
    for(const adapter of Object.values(tasks))need(adapter&&Array.isArray(adapter.engines)&&adapter.engines.length
        &&adapter.engines.every(engine=>engine==='cpu'||engine==='gpu')&&typeof adapter.start==='function'
        &&typeof adapter.pause==='function'&&typeof adapter.cancel==='function'&&typeof adapter.status==='function'
        &&typeof adapter.isRunning==='function'&&typeof adapter.isWorking==='function'
        &&typeof adapter.progress==='function'&&(adapter.error===undefined||typeof adapter.error==='function'),'COMPUTER_ADAPTER_INVALID');
    for(const adapter of Object.values(tasks))if(adapter.continuousActions!==undefined)
        need(Array.isArray(adapter.continuousActions)&&adapter.continuousActions.every(action=>typeof action==='string'
            &&Object.hasOwn(adapter.actions||{},action)&&typeof adapter.actions[action]==='function'),'COMPUTER_ADAPTER_INVALID');
    let generation=0,owner=null,blocked=null,timer=null,disposed=false;
    let state={phase:'idle',task:Object.keys(tasks)[0],requestedEngine:'auto',resolvedEngine:null,
        active:false,working:false,progress:null,elapsedMs:0,budgetSeconds:60,error:null,stopReason:null};
    const current=run=>owner===run;
    const admitted=run=>current(run)&&run.token===generation&&!run.cancelling;
    function status(){return {...state,cleanupBlocked:!!blocked,progress:copy(state.progress)};}
    function publish(){try{onChange(status());}catch{/* Presentation must not alter runtime ownership. */}}
    function clearHeartbeat(){if(timer!==null)clearTimer(timer);timer=null;}
    function schedule(){if(owner&&timer===null)timer=setTimer(()=>{timer=null;refresh();},HEARTBEAT_MS);}
    function update(run,value){
        run.lastState=value;
        state.working=!!run.adapter.isWorking(value);
        state.progress=copy(run.adapter.progress(value));
        state.elapsedMs=Math.max(0,now()-run.began);
        return {running:!!run.adapter.isRunning(value),working:state.working};
    }
    function underlyingReason(run){const value=run.lastState;return value?.stopReason||value?.service?.stopReason||value?.computer?.stopReason||null;}
    function finish(run,phase,reason,error=null,cleanupBlocked=false){
        if(!current(run))return status();
        clearHeartbeat();generation++;
        state={...state,phase,active:false,working:false,elapsedMs:Math.max(0,now()-run.began),
            error:error?message(error):null,stopReason:reason||underlyingReason(run)||'COMPLETED'};
        owner=null;
        blocked=cleanupBlocked?{task:run.task,adapter:run.adapter,began:run.began}:null;
        if(!cleanupBlocked){try{pin(null);}catch(error){
            blocked={task:run.task,adapter:run.adapter,began:run.began};
            state.phase='error';state.error=message(error);state.stopReason='CLEANUP_FAILED';
        }}
        const result=status();run.admission.resolve(result);run.done.resolve(result);publish();return result;
    }
    function requestCancel(run,reason='CANCELLED',error=null){
        if(!current(run)||run.cancelling)return;
        generation++;run.cancelling=true;run.cancelReason=reason;run.cancelError=error;
        run.cleanupDeadline=now()+CLEANUP_MS;
        state.phase='pausing';state.stopReason=reason;
        // cancel() must invalidate adapter work synchronously before its first
        // await. Its returned promise verifies cleanup; retain the pin until it
        // succeeds. Uncertain cleanup blocks reuse until an explicit retry.
        let pending;try{pending=run.adapter.cancel();}catch(failure){
            finish(run,'error','CLEANUP_FAILED',failure,true);return;
        }
        Promise.resolve(pending).then(()=>{
            if(current(run)){run.cancelSettled=true;refresh();}
        },failure=>{if(current(run))finish(run,'error','CLEANUP_FAILED',failure,true);});
        publish();schedule();
    }
    function requestPause(run,reason='PAUSED'){
        if(!current(run)||run.cancelling||run.pausing)return;
        if(run.preparing||!run.invoked||run.action&&!run.adapter.continuousActions?.includes(run.action)){requestCancel(run,reason);return;}
        let drain;
        try{drain=run.adapter.drainTimeoutMs?.(run.adapter.status())??DRAIN_MS;
            need(Number.isFinite(drain)&&drain>=DRAIN_MS&&drain<=60000,'COMPUTER_DRAIN_BUDGET_INVALID');}
        catch(error){requestCancel(run,'PAUSE_FAILED',error);return;}
        run.pausing=true;run.pauseReason=reason;run.drainDeadline=now()+drain;
        state.phase='pausing';state.stopReason=reason;
        let pending;try{pending=run.adapter.pause();}catch(error){requestCancel(run,'PAUSE_FAILED',error);return;}
        Promise.resolve(pending).then(()=>{if(admitted(run)){run.pauseSettled=true;refresh();}},
            error=>{if(admitted(run))requestCancel(run,'PAUSE_FAILED',error);});
        publish();schedule();
    }
    function refresh(){
        const run=owner;if(!run)return status();
        state.elapsedMs=Math.max(0,now()-run.began);
        if(run.cancelling){
            try{
                const observed=update(run,run.adapter.status());
                if(run.cancelSettled&&!observed.running&&!observed.working)
                    finish(run,run.cancelError?'error':'cancelled',run.cancelReason,run.cancelError);
                else if(now()>=run.cleanupDeadline)finish(run,'error','CLEANUP_TIMEOUT',new Error('COMPUTER_CLEANUP_TIMEOUT'),true);
                else{publish();schedule();}
            }catch(error){finish(run,'error','CLEANUP_FAILED',error,true);}
            return status();
        }
        if(!isActive()){requestCancel(run,'INACTIVE');return status();}
        try{
            const value=run.adapter.status(),observed=update(run,value);
            // Some workbenches catch their service-loop failures and expose
            // them only in status. Suppress an unchanged pre-start error until
            // it clears; prepare should clear historical error state when an
            // identical new failure could occur between two observations.
            if(run.invoked&&run.adapter.error){
                const error=run.adapter.error(value);
                if(!error)run.errorCleared=true;
                else if(run.errorCleared||message(error)!==run.baselineError){
                    requestCancel(run,'ERROR',error);return status();
                }
            }
            if(observed.running||observed.working){
                run.observedWork=true;
                if(!run.pausing)state.phase=run.preparing?'starting':'running';
                if(run.invoked){run.admitted=true;run.admission.resolve(status());}
            }
            if(!run.preparing&&run.invoked){
                if(run.pausing&&!observed.running&&!observed.working&&run.pauseSettled&&run.settled){
                    finish(run,'completed',run.pauseReason);return status();
                }
                if(!run.pausing&&!observed.running&&!observed.working
                    &&run.settled){
                    finish(run,'completed',underlyingReason(run));return status();
                }
            }
            if(run.pausing&&now()>=run.drainDeadline)requestCancel(run,'DRAIN_TIMEOUT',new Error('COMPUTER_DRAIN_TIMEOUT'));
            else if(!run.pausing&&run.deadline!==null&&now()>=run.deadline)requestPause(run,'BUDGET');
        }catch(error){requestCancel(run,'ERROR',error);}
        if(current(run)){publish();schedule();}return status();
    }
    function configure(value={}){
        need(!disposed,'COMPUTER_DISPOSED');need(!owner&&!blocked,'COMPUTER_BUSY');
        need(value&&typeof value==='object'&&!Array.isArray(value),'COMPUTER_CONFIG_INVALID');
        need(Object.keys(value).every(key=>['task','engine','budgetSeconds'].includes(key)),'COMPUTER_CONFIG_INVALID');
        const task=value.task??state.task,engine=value.engine??state.requestedEngine,budget=value.budgetSeconds??state.budgetSeconds;
        need(Object.hasOwn(tasks,task),'COMPUTER_TASK_INVALID');
        need(['auto','cpu','gpu'].includes(engine),'COMPUTER_ENGINE_INVALID');
        need(Number.isInteger(budget)&&budget>=0&&budget<=60,'COMPUTER_BUDGET_INVALID');
        const changed=task!==state.task||engine!==state.requestedEngine||budget!==state.budgetSeconds;
        state={...state,task,requestedEngine:engine,budgetSeconds:budget};
        if(changed)state={...state,phase:'idle',resolvedEngine:null,progress:null,elapsedMs:0,error:null,stopReason:null};
        publish();return status();
    }
    function resolveEngine(adapter){
        if(state.requestedEngine!=='auto'){
            need(adapter.engines.includes(state.requestedEngine),'COMPUTER_ENGINE_UNSUPPORTED');return state.requestedEngine;
        }
        if(adapter.engines.length===1)return adapter.engines[0];
        const count=typeof adapter.count==='function'?adapter.count():0;
        return Number.isFinite(count)&&count>4096&&adapter.engines.includes('gpu')?'gpu':'cpu';
    }
    function launch(action=null){
        need(!disposed,'COMPUTER_DISPOSED');need(!owner&&!blocked,'COMPUTER_BUSY');
        need(isActive(),'COMPUTER_INACTIVE');need(!isBusy(),'COMPUTER_BUSY');
        const adapter=tasks[state.task];
        if(action!==null)need(typeof action==='string'&&Object.hasOwn(adapter.actions||{},action)
            &&typeof adapter.actions[action]==='function','COMPUTER_ACTION_UNSUPPORTED');
        let engine;try{engine=resolveEngine(adapter);}catch(error){
            state={...state,phase:'error',error:message(error),stopReason:'UNSUPPORTED',resolvedEngine:null};publish();throw error;
        }
        const began=now(),run={task:state.task,adapter,action,token:++generation,began,
            deadline:state.budgetSeconds===0?null:began+state.budgetSeconds*1000,preparing:true,invoked:false,settled:false,
            admission:deferred(),done:deferred(),observedWork:false,pausing:false,cancelling:false,lastState:null};
        owner=run;
        state={...state,phase:'starting',resolvedEngine:engine,active:true,working:false,progress:null,elapsedMs:0,error:null,stopReason:null};
        const options={engine,budgetSeconds:state.budgetSeconds};
        try{pin(run.task);}catch(error){requestCancel(run,'PREPARE_FAILED',error);return run;}
        publish();schedule();
        Promise.resolve().then(()=>{
            if(!admitted(run))return;
            if(!isActive()){requestCancel(run,'INACTIVE');return;}
            return adapter.prepare?.({...options});
        }).then(()=>{
            if(!admitted(run))return;
            run.preparing=false;
            if(!isActive()){requestCancel(run,'INACTIVE');return;}
            if(run.deadline!==null&&now()>=run.deadline){requestCancel(run,'BUDGET');return;}
            const baseline=adapter.error?.(adapter.status());
            run.baselineError=baseline?message(baseline):null;run.errorCleared=!baseline;
            run.invoked=true;
            const result=action===null?adapter.start(engine,{budgetSeconds:options.budgetSeconds})
                :adapter.actions[action](engine,{budgetSeconds:options.budgetSeconds});
            Promise.resolve(result).then(()=>{
                if(admitted(run)){run.settled=true;refresh();}
            },error=>{if(admitted(run))requestCancel(run,'ERROR',error);});
            refresh();
        }).catch(error=>{if(admitted(run))requestCancel(run,'ERROR',error);});
        return run;
    }
    async function start(action=null){return launch(action).admission.promise;}
    async function perform(action){return launch(action).done.promise;}
    async function pause(){const run=owner;if(!run)return status();requestPause(run);return run.done.promise;}
    async function cancel(reason='CANCELLED'){
        if(!owner&&blocked){
            const previous=blocked;blocked=null;
            owner={...previous,token:++generation,preparing:false,invoked:false,
                admission:deferred(),done:deferred(),cancelling:false,lastState:null};
            state={...state,active:true,error:null};
        }
        const run=owner;if(!run)return status();requestCancel(run,reason);return run.done.promise;
    }
    function owns(task){return owner?.task===task||blocked?.task===task;}
    async function dispose(){disposed=true;return cancel('DISPOSED');}
    return {configure,start,perform,pause,cancel,refresh,status,owns,dispose};
}
