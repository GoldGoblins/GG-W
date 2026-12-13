/* Explicit coupled-motion jobs and observed readout for the local dashboard.
 * A completed calculation supplies the displayed coordinates. CPU addition is
 * consulted only after geometry decoding, never as an evolution instruction.
 * Direct/grouped comparisons execute every requested logical tick.
 */
import * as dynamics from './RelationCloudDynamics.js';
import {createGpuClient} from './RelationCloudGPUClient.js';

const CONTROL_IDS=['dynamics-mode','dynamics-a','dynamics-b','dynamics-ticks','dynamics-angle',
    'dynamics-scale','dynamics-noise'];
const ACTION_IDS=['dynamics-run-cpu','dynamics-run-gpu','dynamics-step','dynamics-compare','dynamics-reset'];
const STREAM_REQUEST='gg.cloud-gpu.dynamics-request.v2';
const STREAM_RESULT='gg.cloud-gpu.dynamics-result.v2';
const now=()=>globalThis.performance?.now?.()??Date.now();
const sleep=()=>new Promise(resolve=>setTimeout(resolve,0));
const copyRequest=request=>({...request,inputDegrees:[...request.inputDegrees],rates:[...request.rates],
    pinned:[...request.pinned],links:[...request.links],weights:[...request.weights]});
const ms=value=>Number.isFinite(value)?value.toFixed(3)+' ms':'—';
function requireValue(ok,code){if(!ok)throw new Error(code);}
const sameDegrees=(a,b)=>a?.length===b?.length&&a.every((value,i)=>value===b[i]);
function coreRequest(request){const {resume,...value}=request;return {...value,schema:'gg.cloud-gpu.dynamics-request.v1'};}
function ruleKey(request){const {schema,resume,ticks,inputDegrees,...rule}=request;return JSON.stringify(rule);}
function programKey(request){const {schema,resume,ticks,...program}=request;return JSON.stringify(program);}

export function createDynamicsWorkbench(hooks){
    for(const name of ['model','isActive','isBusy','busy','present','clearView','gpu'])
        requireValue(typeof hooks?.[name]==='function','DYNAMICS_HOOK_'+name.toUpperCase());
    const $=id=>{const value=document.getElementById(id);requireValue(value,'DYNAMICS_CONTROL_MISSING_'+id);return value;};
    const text=(id,value)=>{$(id).textContent=String(value);};
    let visible=false,running=false,generation=0,current=null,lastReceipt=null,lastComparison=null;
    let loop=null,residentCheckpoint=null;
    const newClock=()=>({running:false,paused:false,engine:null,batches:0,executedTicks:0,
        publishedStates:0,elapsedMs:0,updatesPerSecond:0,deadlineMs:null,stopReason:'IDLE',
        budgetMs:0,startedAt:null,pauseRequested:false,rule:null,lastTotalTicks:null});
    let clock=newClock();
    const client=createGpuClient({call:(action,payload)=>hooks.gpu(action,payload),
        isActive:()=>visible&&hooks.isActive(),pollMs:25,timeoutMs:120000});

    function settings(){
        return {mode:$('dynamics-mode').value,a:Number($('dynamics-a').value),b:Number($('dynamics-b').value),
            ticks:Number($('dynamics-ticks').value),scale:Number($('dynamics-scale').value),
            stepDegrees:Number($('dynamics-angle').value),noise:Number($('dynamics-noise').value)};
    }
    function planFromControls(){
        const s=settings();requireValue(Number.isFinite(s.noise)&&s.noise>=0&&s.noise<=.25,'DYNAMICS_NOISE_INVALID');
        if(s.mode==='logic')return {...dynamics.createLogicRequest(s),settings:s};
        requireValue(['field-direct','field-grouped'].includes(s.mode),'DYNAMICS_MODE_INVALID');
        const model=hooks.model();
        return {request:dynamics.createFieldRequest({...s,clouds:model.clouds,pointsPerCloud:model.pointsPerCloud}),
            readout:null,inputs:null,settings:s};
    }
    function idle(){requireValue(!running&&!hooks.isBusy(),'DYNAMICS_WORK_ALREADY_RUNNING');}
    function active(token){requireValue(token===generation&&visible&&hooks.isActive(),'DYNAMICS_CANCELLED');}
    function refreshBusy(){
        const blocked=running||hooks.isBusy();
        for(const id of [...CONTROL_IDS,...ACTION_IDS])$(id).disabled=blocked;
        $('dynamics-compare').disabled=blocked||$('dynamics-mode').value==='logic';
        $('dynamics-cancel').disabled=!running;
        $('dynamics-clear').disabled=blocked;
        $('dynamics-a-row').hidden=$('dynamics-mode').value!=='logic';
        for(const id of ['dynamics-start-cpu','dynamics-start-gpu','dynamics-budget'])$(id).disabled=blocked;
        $('dynamics-pause').disabled=!clock.running||clock.pauseRequested;
    }
    function clockStatus(){
        const elapsedMs=clock.elapsedMs+(clock.running&&clock.startedAt!==null?now()-clock.startedAt:0);
        const count=current?.degrees.length||0;
        return {running:clock.running,paused:clock.paused,engine:clock.engine,batches:clock.batches,
            executedTicks:clock.executedTicks,totalTicks:clock.lastTotalTicks??current?.completedTicks??0,
            publishedStates:clock.publishedStates,elapsedMs,
            updatesPerSecond:elapsedMs>0?clock.executedTicks*count*1000/elapsedMs:0,
            deadlineMs:clock.deadlineMs,budgetMs:clock.budgetMs,stopReason:clock.stopReason,
            pauseRequested:clock.pauseRequested,scope:'Audited rotor updates, not independent useful answers or display frames.'};
    }
    function showClock(){
        const c=clockStatus(),label=c.running?(c.pauseRequested?'PAUSAR EFTER BLOCKET':'KÖR'):c.paused?'PAUSAD':c.stopReason;
        text('dynamics-clock','KLOCKA · '+(c.engine?.toUpperCase()||'VILAR')+' · '+label+'\n'
            +c.executedTicks.toLocaleString('sv-SE')+' steg · '+c.batches+' verifierade block · '
            +c.updatesPerSecond.toLocaleString('sv-SE',{maximumFractionDigits:0})+' punktuppdateringar/s\n'
            +(c.elapsedMs/1000).toFixed(2)+' s · '+c.publishedStates+' publicerade tillstånd · budget '
            +(c.budgetMs/1000).toFixed(0)+' s\nSteg räknas även i stabilt läge; de är inte nya beräkningssvar.');
    }
    function readGeometry(positions,plan){
        if(!plan.readout)return null;
        const decoded=dynamics.decodeLogicPositions(positions,plan.request,plan.readout,
            {noise:Number($('dynamics-noise').value),stepsPerRadius:plan.request.scale});
        // The conventional answer is an oracle AFTER coordinate-only decoding.
        const expected=plan.inputs.a+plan.inputs.b,value=decoded.values[0];
        return {...decoded,value,expected,matches:value===null?null:value===expected};
    }
    const readoutStatus=readout=>readout?.value===null?'UNSETTLED':readout?.matches===false?'READOUT_ERROR':'PASS';
    function presentState(plan,result,completedTicks,sharedCommit=true){
        const shown=hooks.present({request:copyRequest(plan.request),degrees:result.degrees,positions:result.positions,
            completedTicks,mode:plan.request.mode,readout:plan.readout,inputs:plan.inputs},{sharedCommit});
        return shown?.positions instanceof Float32Array?shown.positions:result.positions;
    }
    function show(receipt){
        if(!receipt)return;
        const name=receipt.mode==='logic'?'KOPPLAD LOGIK':receipt.mode==='field-direct'?'ALLA PAR · DIREKT':'ALLA PAR · GEMENSAMMA FÄLT';
        text('dynamics-state',name+' · '+receipt.engine.toUpperCase()+' · '+receipt.status);
        let output=receipt.count+' rotorer · '+receipt.completedTicks+' faktiskt körda steg\n';
        if(receipt.readout){
            const r=receipt.readout;
            output+=r.value===null?'Svar ännu oavgjort.\n':'Avläst svar: '+r.value+' · kontrollvärde: '+r.expected+'\n';
            output+='Avläsningsmarginal '+r.minMargin.toFixed(5)+' · '+r.unsettledNodes+' oavgjorda utgångar\n';
            output+='Positionsbrus σ '+r.noise+' · cellsteg 1/'+r.stepsPerRadius;
        }else output+='Varje klotgrupp påverkar alla grupper genom samma heltalsregel.';
        if(receipt.comparison){
            const c=receipt.comparison;
            output+='\n\nDIREKT / FÄLT: exakt samma slutvinklar och GPU-koordinater\n'
                +ms(c.directGpuMs)+' / '+ms(c.groupedGpuMs)
                +(c.ratio?' · passkvot '+c.ratio.toFixed(2)+'×':' · ingen kvot för för korta pass')
                +'\nAvser endast denna kopplingsregel och körning.';
        }
        text('dynamics-result',output);
        text('dynamics-metrics','Jobb inkl. avläsning: '+ms(receipt.wallMs)+'\nCPU-arbete: '+ms(receipt.cpuMs)
            +'\nGPU-stegsekvens: '+ms(receipt.gpuMs)+' · väggtid: '+ms(receipt.gpuSequenceWallMs)
            +'\nGPU-anrop inkl. väntan: '+ms(receipt.clientJobMs)
            +'\nCPU-kontroll här: '+ms(receipt.frontendAuditCpuMs)+' · inkl. pauser: '+ms(receipt.frontendAuditMs)
            +'\nBackend-kontroll: '+ms(receipt.backendAuditMs)
            +'\nSlutkopians arrayer: '+receipt.typedStateBytes+' B'
            +(receipt.gpuBufferBytes?' · tillfälliga GPU-buffertar: '+receipt.gpuBufferBytes+' B':'')
            +'\nRegler, JS-objekt, datamoln och renderbuffertar tillkommer. Nästa bildruta mäts separat. Ingen energimätning.');
    }
    function commit(plan,result,completedTicks,details={},sharedCommit=true){
        const request=plan.request,count=request.nodeCount*request.caseCount;
        requireValue(result.degrees instanceof Uint32Array&&result.degrees.length===count
            &&result.positions instanceof Float32Array&&result.positions.length===count*3,'DYNAMICS_STATE_SHAPE_INVALID');
        const observed=presentState(plan,result,completedTicks,sharedCommit);
        const readout=readGeometry(observed,plan);
        current={plan,degrees:result.degrees,positions:result.positions,observed,completedTicks,sharedCommitted:sharedCommit};
        lastReceipt={status:readoutStatus(readout),
            engine:details.engine||'cpu',mode:request.mode,count,completedTicks,
            typedStateBytes:result.degrees.byteLength+result.positions.byteLength,readout,
            cpuMs:null,gpuMs:null,gpuSequenceWallMs:null,clientJobMs:null,
            frontendAuditMs:null,frontendAuditCpuMs:null,backendAuditMs:null,
            gpuBufferBytes:0,wallMs:null,...details};
        show(lastReceipt);return status();
    }
    function reset(sharedCommit=true){
        idle();hooks.clearMotion?.();const plan=planFromControls();generation++;lastComparison=null;
        residentCheckpoint=null;clock=newClock();
        if(client.needsRelease())client.cancel().catch(error=>hooks.notice?.(error.message||String(error)));
        const degrees=Uint32Array.from(plan.request.inputDegrees),positions=dynamics.projectDegrees(plan.request,degrees);
        commit(plan,{degrees,positions},0,{engine:'initial'},sharedCommit);showClock();refreshBusy();return status();
    }
    async function evolveChunks(request,token){
        const count=request.nodeCount*request.caseCount;
        const perTick=request.mode==='logic'?count*3:request.mode==='field-direct'?count*count:count*request.groupCount;
        const chunk=Math.max(1,Math.min(32,Math.floor(1e6/perTick)));
        let degrees=Uint32Array.from(request.inputDegrees),result=null,cpuMs=0;
        for(let done=0;done<request.ticks;){
            active(token);const ticks=Math.min(chunk,request.ticks-done);
            result=dynamics.evolve({...coreRequest(request),ticks,inputDegrees:Array.from(degrees)});
            degrees=result.degrees;cpuMs+=result.cpuMs;done+=ticks;
            if(done<request.ticks)await sleep();
        }
        active(token);return {...result,cpuMs,executedTicks:request.ticks,updates:count*request.ticks};
    }
    async function operation(action){
        idle();requireValue(visible&&hooks.isActive(),'DYNAMICS_VIEW_NOT_ACTIVE');
        const token=++generation;running=true;hooks.busy(true);refreshBusy();
        const began=now();
        try{
            const result=await action(token,began);
            if(result?.lastReceipt&&lastReceipt){
                // Include world projection, coordinate-only answer readout and
                // dashboard publication. The later rendered frame is separate.
                lastReceipt.wallMs=now()-began;show(lastReceipt);
                return {...result,lastReceipt:status().lastReceipt};
            }
            return result;
        }
        catch(error){
            if(String(error.message)==='DYNAMICS_CANCELLED'){
                text('dynamics-state','AVBRUTET · inga nya resultat tillämpades');return {status:'CANCELLED'};
            }
            hooks.notice?.(error.message||String(error));throw error;
        }finally{running=false;hooks.busy(false);refreshBusy();}
    }
    function runCpu(){return operation(async(token,began)=>{
        const plan=planFromControls(),result=await evolveChunks(plan.request,token);active(token);
        const value=commit(plan,result,plan.request.ticks,{engine:'cpu',cpuMs:result.cpuMs,wallMs:now()-began});
        hooks.recordOperation?.({kind:'dynamics',cpuMs:result.cpuMs,units:result.updates,errors:0});return value;
    });}
    function stepCpu(){return operation(async(token,began)=>{
        const plan=planFromControls();
        const same=current&&JSON.stringify(current.plan.request)===JSON.stringify(plan.request);
        const source=typeof hooks.readSharedDynamics==='function'?hooks.readSharedDynamics(plan.request):null;
        if(source!==null)requireValue(source instanceof Uint32Array&&source.length===plan.request.nodeCount*plan.request.caseCount,'DYNAMICS_SHARED_READOUT_INVALID');
        const request={...plan.request,ticks:1,inputDegrees:source?Array.from(source):same?Array.from(current.degrees):[...plan.request.inputDegrees]};
        const result=await evolveChunks(request,token);active(token);
        const value=commit(plan,result,(same?current.completedTicks:0)+1,
            {engine:'cpu',cpuMs:result.cpuMs,wallMs:now()-began});
        hooks.recordOperation?.({kind:'dynamics',cpuMs:result.cpuMs,units:result.updates,errors:0});return value;
    });}
    async function checkedGpu(request,token){
        active(token);const state=await client.run(request);active(token);
        if(state.status!=='PASS')return {state};
        try{
        const result=state.result,count=request.nodeCount*request.caseCount,resident=request.schema===STREAM_REQUEST;
        requireValue(result?.schema===(resident?STREAM_RESULT:'gg.cloud-gpu.dynamics-result.v1')&&result.status==='PASS'
            &&result.backendVerified===true&&result.backendMismatches===0
            &&result.dynamicsBuffersRetained===resident&&result.deviceReleased===!resident&&result.buffersReleased===!resident
            &&Number.isInteger(result.gpuStateBytes)&&result.gpuStateBytes>=0&&result.gpuStateBytes<=32768,
            'DYNAMICS_GPU_RESULT_UNVERIFIED');
        if(resident){
            requireValue(result.stateReused===request.resume&&result.uploadCount===(request.resume?0:7)
                &&result.cumulativeUploads===7&&result.dynamicsResidentStateBytes===count*8
                &&Number.isInteger(result.dynamicsAllocatedBytes)&&result.dynamicsAllocatedBytes>0
                &&result.dynamicsAllocatedBytes===result.explicitGpuBufferBytes,'DYNAMICS_GPU_RESIDENCY_UNVERIFIED');
            const previous=request.resume?residentCheckpoint:null;
            requireValue(!request.resume||previous&&previous.rule===ruleKey(request)
                &&sameDegrees(previous.degrees,request.inputDegrees),'DYNAMICS_GPU_CHECKPOINT_MISMATCH');
            requireValue(result.sessionRuns===(previous?previous.sessionRuns+1:1)
                &&result.completedTicks===(previous?previous.completedTicks:0)+request.ticks,
                'DYNAMICS_GPU_COUNTER_MISMATCH');
            if(request.resume)for(const key of ['adapterMs','allocationMs','compileMs','uploadMs'])
                requireValue(result.timings?.[key]===0,'DYNAMICS_GPU_RESUME_WORK_REPEATED');
        }
        for(const key of ['mode','nodeCount','caseCount','groupCount','scale','stepDegrees','ticks'])
            requireValue(result.configuration?.[key]===request[key],'DYNAMICS_GPU_CONFIG_MISMATCH');
        requireValue(result.configuration.count===count,'DYNAMICS_GPU_CONFIG_MISMATCH');
        const degrees=dynamics.decodeDegrees(result.degrees,count),positions=dynamics.decodeCoordinates(result.positions,count);
        const auditStart=now();
        // Grouped is the independently verified exact contraction of the same
        // integer field rule; avoids repeating the quadratic GPU workload here.
        const reference=await evolveChunks(request.mode==='field-direct'?{...request,mode:'field-grouped'}:request,token);
        for(let i=0;i<count;i++)requireValue(degrees[i]===reference.degrees[i],'DYNAMICS_GPU_DEGREE_MISMATCH');
        for(let i=0;i<positions.length;i++)requireValue(Math.abs(positions[i]-reference.positions[i])<=3e-7,
            'DYNAMICS_GPU_POSITION_MISMATCH');
        active(token);
        if(resident)residentCheckpoint=client.residency().resident?{rule:ruleKey(request),degrees,sessionRuns:result.sessionRuns,
            completedTicks:result.completedTicks}:null;
        return {state,result,degrees,positions,frontendAuditMs:now()-auditStart,frontendAuditCpuMs:reference.cpuMs};
        }catch(error){
            // A native PASS is provisional until the local integer audit has
            // checked it. Never retain the browser after a rejected receipt.
            try{await client.cancel();}catch{ /* The original verification error remains primary. */ }
            residentCheckpoint=null;
            throw error;
        }
    }
    function reportGpuFailure(state){
        text('dynamics-state','GPU · '+state.status);
        hooks.notice?.('GPU-provet kunde inte slutföras: '+String(state.error||state.status)+'. Senaste verifierade tillstånd behålls.');
        return {status:state.status,error:state.error||null};
    }
    function runGpu(){return operation(async(token,began)=>{
        const plan=planFromControls(),checked=await checkedGpu(plan.request,token);
        if(!checked.result)return reportGpuFailure(checked.state);
        const {result,state}=checked;
        const value=commit(plan,checked,plan.request.ticks,{engine:'gpu',wallMs:now()-began,
            gpuMs:result.timings?.gpuMs,gpuSequenceWallMs:result.timings?.computeWallMs,clientJobMs:state.clientJobMs,
            frontendAuditMs:checked.frontendAuditMs,frontendAuditCpuMs:checked.frontendAuditCpuMs,backendAuditMs:result.backendVerifyMs,
            gpuBufferBytes:result.explicitGpuBufferBytes||0});
        hooks.recordOperation?.({kind:'dynamics-check',cpuMs:checked.frontendAuditCpuMs,
            units:plan.request.nodeCount*plan.request.caseCount*plan.request.ticks,errors:0});return value;
    });}
    function compare(){return operation(async(token,began)=>{
        const plan=planFromControls();requireValue(plan.request.mode!=='logic','DYNAMICS_COMPARE_REQUIRES_FIELDS');
        const directRequest={...plan.request,mode:'field-direct'},groupedRequest={...plan.request,mode:'field-grouped'};
        dynamics.validateRequest(directRequest);dynamics.validateRequest(groupedRequest);
        const direct=await checkedGpu(directRequest,token);if(!direct.result)return reportGpuFailure(direct.state);
        const grouped=await checkedGpu(groupedRequest,token);if(!grouped.result)return reportGpuFailure(grouped.state);
        for(let i=0;i<direct.degrees.length;i++)requireValue(direct.degrees[i]===grouped.degrees[i],'DYNAMICS_COMPARE_DEGREE_MISMATCH');
        for(let i=0;i<direct.positions.length;i++)requireValue(Object.is(direct.positions[i],grouped.positions[i]),
            'DYNAMICS_COMPARE_POSITION_MISMATCH');
        const a=direct.result.timings?.gpuMs,b=grouped.result.timings?.gpuMs;
        lastComparison={status:'PASS',equivalent:true,count:direct.degrees.length,ticks:plan.request.ticks,
            directGpuMs:a??null,groupedGpuMs:b??null,directJobMs:direct.state.clientJobMs,
            groupedJobMs:grouped.state.clientJobMs,ratio:direct.result.gpuTimingResolved&&grouped.result.gpuTimingResolved&&a>0&&b>0?a/b:null,
            scope:'Samma diskreta fältregel och indatavärden på samma GPU. Ingen jämförelse med vanlig heltalsaddition eller generell datorkapacitet.'};
        // Continue the selected engine from its own verified final state. The
        // comparison executes both rules, but must not change the controls'
        // mode or make a subsequent single step restart from initial input.
        const selected=plan.request.mode==='field-direct'?direct:grouped;
        const value=commit(plan,selected,plan.request.ticks,{engine:'gpu',wallMs:now()-began,
            gpuMs:selected.result.timings?.gpuMs,gpuSequenceWallMs:selected.result.timings?.computeWallMs,
            clientJobMs:selected.state.clientJobMs,frontendAuditMs:selected.frontendAuditMs,
            frontendAuditCpuMs:selected.frontendAuditCpuMs,backendAuditMs:selected.result.backendVerifyMs,
            gpuBufferBytes:selected.result.explicitGpuBufferBytes||0,comparison:{...lastComparison}});
        hooks.recordOperation?.({kind:'dynamics-check',cpuMs:direct.frontendAuditCpuMs+grouped.frontendAuditCpuMs,
            units:2*plan.request.nodeCount*plan.request.caseCount*plan.request.ticks,errors:0});
        return {...value,comparison:{...lastComparison}};
    });}
    function startContinuous(engine){
        idle();requireValue(visible&&hooks.isActive(),'DYNAMICS_VIEW_NOT_ACTIVE');
        requireValue(engine==='cpu'||engine==='gpu','DYNAMICS_ENGINE_INVALID');
        const plan=planFromControls(),seconds=Number($('dynamics-budget').value);
        requireValue(Number.isInteger(seconds)&&seconds>=1&&seconds<=600,'DYNAMICS_BUDGET_INVALID');
        if(!current||programKey(current.plan.request)!==programKey(plan.request)
            ||typeof hooks.readSharedDynamics==='function'&&current.sharedCommitted===false){
            const degrees=Uint32Array.from(plan.request.inputDegrees);
            commit(plan,{degrees,positions:dynamics.projectDegrees(plan.request,degrees)},0,{engine:'initial'});
            residentCheckpoint=null;
        }
        if(typeof hooks.readSharedDynamics==='function'){
            const degrees=hooks.readSharedDynamics(plan.request);
            requireValue(degrees instanceof Uint32Array&&degrees.length===plan.request.nodeCount*plan.request.caseCount,'DYNAMICS_SHARED_READOUT_INVALID');
            current={...current,degrees,positions:dynamics.projectDegrees(plan.request,degrees)};
        }
        const key=programKey(plan.request),resumeClock=clock.paused&&clock.engine===engine
            &&clock.rule===key&&clock.lastTotalTicks===current.completedTicks&&clock.budgetMs===seconds*1000;
        if(!resumeClock)clock=newClock();
        requireValue(clock.elapsedMs<seconds*1000,'DYNAMICS_BUDGET_EXHAUSTED');
        clock={...clock,running:true,paused:false,pauseRequested:false,engine,rule:key,
            budgetMs:seconds*1000,startedAt:now(),deadlineMs:now()+seconds*1000-clock.elapsedMs,
            stopReason:'RUNNING',lastTotalTicks:current.completedTicks};
        const token=++generation;running=true;hooks.continuous?.(true);hooks.busy(true);
        refreshBusy();showClock();
        // The returned value acknowledges START. The owned finite loop is
        // tracked separately so PAUSE can await its admitted block.
        loop=runContinuous(plan,engine,token);
        return status();
    }
    async function runContinuous(plan,engine,token){
        const chunkTicks=Math.min(128,plan.request.ticks),began=now(),startingTicks=clock.executedTicks;
        let head={degrees:current.degrees,positions:current.positions,totalTicks:current.completedTicks},
            unpublished=null,lastPublished=began,stopReason='PAUSED',totalCpuMs=0;
        function publish(){
            if(!unpublished)return;
            active(token);
            commit(plan,head,head.totalTicks,unpublished);clock.publishedStates++;
            lastReceipt.wallMs=now()-unpublished.began;delete lastReceipt.began;
            show(lastReceipt);showClock();unpublished=null;lastPublished=now();
        }
        try{
            while(true){
                active(token);
                if(clock.pauseRequested){stopReason='PAUSED';break;}
                if(now()>=clock.deadlineMs){stopReason='BUDGET_COMPLETE';break;}
                const blockBegan=now(),request={...plan.request,ticks:chunkTicks,inputDegrees:Array.from(head.degrees)};
                let result,details;
                if(engine==='gpu'){
                    // Idle leases can expire while this controller is paused.
                    // Inspect before admission rather than submit stale resume
                    // state and retry a failed request.
                    const residency=await client.inspectResidency();active(token);
                    if(!residency.resident)residentCheckpoint=null;
                    const resume=residency.resident&&!!residentCheckpoint&&residentCheckpoint.rule===ruleKey(request)
                        &&sameDegrees(residentCheckpoint.degrees,head.degrees);
                    result=await checkedGpu({...request,schema:STREAM_REQUEST,resume},token);
                    if(!result.result){
                        residentCheckpoint=null;reportGpuFailure(result.state);
                        stopReason=result.state.error||result.state.status;break;
                    }
                    details={engine:'gpu',gpuMs:result.result.timings?.gpuMs,
                        gpuSequenceWallMs:result.result.timings?.computeWallMs,clientJobMs:result.state.clientJobMs,
                        frontendAuditMs:result.frontendAuditMs,frontendAuditCpuMs:result.frontendAuditCpuMs,
                        backendAuditMs:result.result.backendVerifyMs,gpuBufferBytes:result.result.explicitGpuBufferBytes||0,
                        stateReused:result.result.stateReused,uploadCount:result.result.uploadCount,
                        sessionRuns:result.result.sessionRuns,gpuSessionTicks:result.result.completedTicks,
                        cumulativeUploads:result.result.cumulativeUploads};
                }else{
                    result=await evolveChunks(request,token);
                    details={engine:'cpu',cpuMs:result.cpuMs};
                }
                active(token);
                totalCpuMs+=engine==='cpu'?result.cpuMs:result.frontendAuditCpuMs;
                head={degrees:result.degrees,positions:result.positions,totalTicks:head.totalTicks+chunkTicks};
                clock.batches++;clock.executedTicks+=chunkTicks;clock.lastTotalTicks=head.totalTicks;
                unpublished={...details,began:blockBegan};
                // Every block is audited. World projection/readout publishes at
                // most 10 Hz; computation uses no rendering refresh clock.
                if(now()-lastPublished>=100||clock.pauseRequested||now()>=clock.deadlineMs){
                    publish();
                    if(head.totalTicks>=plan.request.ticks&&lastReceipt?.status==='READOUT_ERROR'){
                        stopReason='READOUT_ERROR';break;
                    }
                }
                await sleep();
            }
            publish();
        }catch(error){
            stopReason=String(error.message||error);
            if(stopReason!=='DYNAMICS_CANCELLED')hooks.notice?.(stopReason);
            residentCheckpoint=null;
            try{await client.cancel();}catch{ /* The original error remains primary. */ }
        }finally{
            const elapsed=now()-clock.startedAt;
            clock.elapsedMs+=Math.max(0,elapsed);clock.startedAt=null;clock.running=false;
            clock.paused=stopReason==='PAUSED';clock.pauseRequested=false;clock.deadlineMs=null;
            clock.stopReason=stopReason;running=false;
            hooks.busy(false);hooks.continuous?.(false);refreshBusy();showClock();
            if(clock.executedTicks>startingTicks)hooks.recordOperation?.({kind:'dynamics',cpuMs:totalCpuMs,
                units:(clock.executedTicks-startingTicks)*head.degrees.length,
                errors:stopReason==='READOUT_ERROR'?1:0});
        }
        return status();
    }
    async function pauseDynamics(){
        if(!clock.running)return status();
        clock.pauseRequested=true;refreshBusy();showClock();
        if(loop)await loop;
        return status();
    }
    async function cancel(){
        generation++;
        hooks.clearMotion?.();
        residentCheckpoint=null;
        if(clock.running)clock.pauseRequested=false;
        if(running||!hooks.isBusy())await client.cancel();
        refreshBusy();return {status:'CANCELLED'};
    }
    function setVisible(value){
        visible=!!value;
        if(!visible){const pending=cancel();hooks.clearView();return pending;}
        if(!current&&!running&&!hooks.isBusy())reset(typeof hooks.readSharedDynamics!=='function');
        else if(current&&!running){
            current.observed=presentState(current.plan,current,current.completedTicks,false);
            const readout=readGeometry(current.observed,current.plan);
            lastReceipt={...lastReceipt,readout,status:readoutStatus(readout)};show(lastReceipt);
        }
        refreshBusy();return status();
    }
    function invalidate(){
        generation++;current=null;lastReceipt=null;lastComparison=null;hooks.clearView();
        text('dynamics-state','REDO · tidigare geometri har ändrats');
        text('dynamics-result','');text('dynamics-metrics','');refreshBusy();
        return cancel();
    }
    function status(){
        const readout=lastReceipt?.readout;
        return {visible,running,hasState:!!current,mode:current?.plan.request.mode||$('dynamics-mode').value,
            nodeCount:current?.plan.request.nodeCount||0,count:current?.degrees.length||0,
            completedTicks:current?.completedTicks||0,lastReceipt:lastReceipt?{...lastReceipt,
                ...(lastReceipt.comparison?{comparison:{...lastReceipt.comparison}}:{}),readout:readout?
                {...readout,values:[...readout.values],caseMargins:[...readout.caseMargins]}:null}:null,
            comparison:lastComparison?{...lastComparison}:null,resident:client.residency(),continuous:clockStatus()};
    }
    const safe=fn=>()=>{try{const result=fn();if(result?.catch)result.catch(error=>hooks.notice?.(error.message||String(error)));}
        catch(error){hooks.notice?.(error.message||String(error));}};
    for(const [id,action] of [['dynamics-run-cpu',runCpu],['dynamics-run-gpu',runGpu],['dynamics-step',stepCpu],
        ['dynamics-compare',compare],['dynamics-reset',reset],['dynamics-cancel',cancel],
        ['dynamics-start-cpu',()=>startContinuous('cpu')],['dynamics-start-gpu',()=>startContinuous('gpu')],
        ['dynamics-pause',pauseDynamics]])$(id).addEventListener('click',safe(action));
    $('dynamics-budget').addEventListener('change',safe(()=>{idle();showClock();}));
    $('dynamics-clear').addEventListener('click',safe(async()=>{
        idle();visible=false;hooks.clearView();await cancel();hooks.activateTool?.('point');
    }));
    for(const id of CONTROL_IDS)$(id).addEventListener('change',safe(()=>{
        idle();
        if(id==='dynamics-mode')$('dynamics-ticks').value=$('dynamics-mode').value==='logic'?'2048':'128';
        if(id==='dynamics-noise'&&current){
            const readout=readGeometry(current.observed,current.plan);
            lastReceipt={...lastReceipt,readout,status:readoutStatus(readout)};show(lastReceipt);return;
        }
        if(visible)reset();else refreshBusy();
    }));
    refreshBusy();showClock();text('dynamics-state','REDO · inget beräkningsprov startat');
    const api={runDynamicsCpu:runCpu,runDynamicsGpu:runGpu,stepDynamics:stepCpu,resetDynamics:reset,
        compareDynamics:compare,cancelDynamics:cancel,dynamicsStatus:status,
        startContinuousCpu:()=>startContinuous('cpu'),startContinuousGpu:()=>startContinuous('gpu'),pauseDynamics};
    return {runCpu,runGpu,stepCpu,reset,cancel,status,setVisible,invalidate,refreshBusy,pauseDynamics,api};
}
