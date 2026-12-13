/* A learned associative computer whose complete model is geometric state.
 * Training and recall run inside the bundled virtual engine. No model service,
 * stored-answer lookup or language-model provider is called here. */
import * as A from './RelationCloudAI.js';
import {createGpuClient} from './RelationCloudGPUClient.js';

const now=()=>performance.now();
const requireValue=(ok,code)=>{if(!ok)throw new Error(code);};
const ms=value=>Number.isFinite(value)?value.toFixed(3)+' ms':'—';
export function createAIWorkbench(hooks){
    const $=id=>{const el=document.getElementById(id);requireValue(el,'AI_CONTROL_MISSING_'+id);return el;};
    let visible=false,running=false,generation=0,states=A.createState(),trainedPatterns=0;
    let receipt=null,resume=false,listening=false,serviceEngine='gpu',queue=[],draining=null,deadlineTimer=null;
    let serviceStarted=null,serviceElapsed=0,responses=0,totalSweeps=0,stopReason=null;
    function freezeServiceTime(){if(serviceStarted!==null){serviceElapsed=Math.max(0,now()-serviceStarted);serviceStarted=null;}}
    const client=createGpuClient({call:(action,payload)=>hooks.gpu(action,payload),
        isActive:()=>visible&&hooks.isActive(),pollMs:25,timeoutMs:120000});
    const text=(id,value)=>{$(id).textContent=String(value);};
    function active(token){requireValue(token===generation&&visible&&hooks.isActive(),'AI_CANCELLED');}
    function idle(){requireValue(!running&&!hooks.isBusy(),'AI_WORK_ALREADY_RUNNING');}
    const slimReadout=value=>({bits:[...value.bits],text:value.text,minMargin:value.minMargin});
    function grid(id,bits,editable=false){
        const container=$(id);
        if(!container.children.length)for(let i=0;i<16;i++){
            const button=document.createElement('button');button.type='button';button.textContent='0';
            button.setAttribute('aria-label',(editable?'Indatacell ':'Utdatacell ')+(i+1));
            if(editable)button.addEventListener('click',()=>{
                try{const current=A.parseInput($('ai-input').value);current[i]^=1;
                    $('ai-input').value=current.join('');changedInput();}catch(error){hooks.notice(error.message);}
            });else button.disabled=true;
            container.appendChild(button);
        }
        Array.from(container.children).forEach((button,i)=>{const bit=bits?.[i];
            button.textContent=bit===undefined?'·':String(bit);button.dataset.on=String(bit===1);
            button.setAttribute('aria-pressed',String(bit===1));});
    }
    function refreshBusy(){
        const blocked=running||hooks.isBusy();
        for(const id of ['ai-train-cpu','ai-train-gpu','ai-reset','ai-start','ai-recall-cpu','ai-recall-gpu'])
            $(id).disabled=blocked||listening;
        $('ai-start').disabled=blocked||listening||trainedPatterns===0;
        $('ai-recall-cpu').disabled=blocked||listening||trainedPatterns===0;
        $('ai-recall-gpu').disabled=blocked||listening||trainedPatterns===0;
        $('ai-patterns').disabled=blocked||listening;$('ai-budget').disabled=blocked||listening;
        $('ai-input').disabled=blocked&&!listening;
        for(const button of $('ai-input-grid').children)button.disabled=blocked&&!listening;
        $('ai-pause').disabled=!listening;
    }
    function show(){
        text('ai-state',running?'BERÄKNAR':listening?'I DRIFT · VÄNTAR PÅ INDATA':trainedPatterns?'TRÄNAT · '+trainedPatterns+' EXEMPEL':'OTRÄNAT');
        if(receipt){
            text('ai-result',(receipt.operation==='train'?'Kopplingarna har lärts från exemplen.':'Återkallat: '+receipt.readout.text)
                +'\n'+trainedPatterns+' träningsexempel · '+responses+' behandlade indata'
                +(listening?' · kö '+queue.length:stopReason?' · '+stopReason:''));
            text('ai-metrics','Motor: '+receipt.engine.toUpperCase()+' · '+receipt.status
                +'\nJobb inkl. geometrisk avläsning: '+ms(receipt.wallMs)
                +'\nGPU: '+ms(receipt.gpuMs)+' · slutförd sekvens: '+ms(receipt.computeWallMs)
                +'\nCPU-arbete/kontroll: '+ms(receipt.cpuMs)
                +'\nBackend-kontroll: '+ms(receipt.backendVerifyMs)
                +'\nGPU-tillstånd återanvänt: '+(receipt.stateReused?'ja':'nej')
                +' · modelluppladdningar: '+receipt.stateUploadCount
                +(receipt.reloadedAfterIdle?'\nVerifierad modell återläst efter GPU-vila.':'')
                +'\nModell: '+states.byteLength+' B · '+totalSweeps+' utförda nätsvep'
                +'\nVyns koordinater och övrigt arbetsminne tillkommer.');
            grid('ai-output-grid',receipt.readout.bits);
        }
        refreshBusy();
    }
    function scene(result,completedTicks=totalSweeps,sharedCommit=true){
        const request={mode:'ai',nodeCount:A.STATE_COUNT,caseCount:1,groupCount:1,neurons:A.NEURONS,
            scale:360,pinned:new Array(A.STATE_COUNT).fill(0),links:[],weights:[]};
        const observed=hooks.present({request,degrees:result.degrees,positions:result.positions,
            completedTicks,mode:'ai'},{sharedCommit});
        if(!sharedCommit)return null;
        const readout=A.readGeometry(observed?.positions||result.positions);
        requireValue(readout.angles.length===result.degrees.length,'AI_WORLD_STATE_SHAPE_INVALID');
        for(let i=0;i<readout.angles.length;i++)requireValue(readout.angles[i]===result.degrees[i],'AI_WORLD_STATE_MISMATCH');
        return readout;
    }
    async function checkedGpu(request,token,reloadedAfterIdle=false){
        const response=await client.run(request);active(token);
        // Native admission confirms there is no retained state. Restore this
        // exact verified model once, visibly counted as a new model upload.
        if(response.status==='ERROR'&&response.error==='GPU_AI_STATE_LOST'&&request.resume&&!reloadedAfterIdle){
            resume=false;return checkedGpu({...request,resume:false},token,true);
        }
        if(response.status!=='PASS')throw new Error(response.error||'AI_GPU_'+response.status);
        const value=response.result;
        try{
            requireValue(value?.schema==='gg.cloud-gpu.ai-result.v1'&&value.status==='PASS'
                &&value.backendVerified===true&&value.backendMismatches===0&&value.aiStateRetained===true
                &&value.deviceReleased===false&&value.stateReused===request.resume,'AI_GPU_RESULT_UNVERIFIED');
            const degrees=A.decodeDegrees(value.degrees,A.STATE_COUNT),positions=A.decodeCoordinates(value.positions,A.STATE_COUNT);
            const reference=A.referenceAI(request);
            for(let i=0;i<degrees.length;i++)requireValue(degrees[i]===reference.degrees[i],'AI_GPU_STATE_MISMATCH');
            for(let i=0;i<positions.length;i++)requireValue(Math.abs(positions[i]-reference.positions[i])<=3e-7,'AI_GPU_COORDINATE_MISMATCH');
            requireValue(value.trainedPatterns===reference.trainedPatterns,'AI_GPU_TRAINING_COUNT_MISMATCH');
            return {degrees,positions,trainedPatterns:value.trainedPatterns,cpuMs:reference.cpuMs,
                gpuMs:value.timings?.gpuMs,computeWallMs:value.timings?.computeWallMs,
                backendVerifyMs:value.backendVerifyMs,stateReused:value.stateReused,
                stateUploadCount:value.stateUploadCount,reloadedAfterIdle};
        }catch(error){resume=false;await client.cancel();throw error;}
    }
    async function execute(operation,engine,input=null){
        idle();requireValue(visible&&hooks.isActive(),'AI_VIEW_NOT_ACTIVE');
        const token=++generation,began=now();running=true;hooks.busy(true);show();
        try{
            let reloadedAfterIdle=false;
            if(engine==='gpu'){
                const previouslyResident=resume&&client.residency().resident;
                const observed=await client.inspectResidency();active(token);
                reloadedAfterIdle=previouslyResident&&!observed.resident;
                if(!observed.resident)resume=false;
            }
            const common={states:Array.from(states),trainedPatterns,resume:engine==='gpu'&&resume&&client.residency().resident};
            const request=operation==='train'?A.createTrainRequest({...common,patterns:A.parsePatterns($('ai-patterns').value)}):
                A.createRecallRequest({...common,input:input||A.parseInput($('ai-input').value),sweeps:4});
            const result=engine==='gpu'?await checkedGpu(request,token,reloadedAfterIdle):A.referenceAI(request);active(token);
            // Validate projection/readout before replacing the learned model.
            const readout=scene(result,totalSweeps+(operation==='recall'?request.sweeps:0));active(token);
            if(operation==='recall'){
                const indices=Uint16Array.from({length:16},(_,i)=>256+i),via=Uint32Array.from(request.input,v=>v*180);
                hooks.motion?.(request.states.slice(256),result.degrees.subarray(256),{kind:'input-result',indices,via});
            }else hooks.motion?.(request.states,result.degrees,{kind:'verified-training'});
            states=Uint32Array.from(readout.angles);trainedPatterns=result.trainedPatterns;
            if(operation==='recall'){responses++;totalSweeps+=request.sweeps;}
            resume=engine==='gpu'&&client.residency().resident;
            receipt={operation,engine,status:'PASS',trainedPatterns,readout:slimReadout(readout),
                cpuMs:result.cpuMs??null,gpuMs:result.gpuMs??null,computeWallMs:result.computeWallMs??null,
                backendVerifyMs:result.backendVerifyMs??null,stateReused:result.stateReused??false,
                stateUploadCount:result.stateUploadCount??0,reloadedAfterIdle:result.reloadedAfterIdle||false,wallMs:now()-began};
            show();hooks.recordOperation?.({kind:engine==='gpu'?'ai-check':operation==='train'?'ai-train':'ai-recall',
                cpuMs:result.cpuMs||0,units:operation==='train'?request.patterns.length*240:request.sweeps*16,errors:0});
            return status();
        }catch(error){
            if(error.message==='AI_CANCELLED')return {status:'CANCELLED'};
            resume=false;if(engine==='gpu')await client.cancel();hooks.notice?.(error.message||String(error));throw error;
        }finally{running=false;hooks.busy(false);show();}
    }
    function enqueue(input){
        requireValue(listening,'AI_SERVICE_NOT_RUNNING');
        requireValue(queue.length<8,'AI_QUEUE_FULL');queue.push([...input]);
        if(!draining)draining=drain();return status();
    }
    async function drain(){
        try{while(listening&&queue.length){
            const input=queue.shift();await execute('recall',serviceEngine,input);
        }}catch(error){stopReason=error.message||'KÖRNING AVBRUTEN';listening=false;queue=[];hooks.notice?.(stopReason);}
        finally{draining=null;if(!listening){if(deadlineTimer)clearTimeout(deadlineTimer);deadlineTimer=null;
            freezeServiceTime();hooks.continuous?.(false);}show();}
    }
    function start(engine='gpu'){
        idle();requireValue(visible&&hooks.isActive(),'AI_VIEW_NOT_ACTIVE');requireValue(trainedPatterns>0,'AI_NOT_TRAINED');
        requireValue(['cpu','gpu'].includes(engine),'AI_ENGINE_INVALID');
        const seconds=Number($('ai-budget').value);requireValue(Number.isInteger(seconds)&&seconds>=1&&seconds<=600,'AI_BUDGET_INVALID');
        const input=A.parseInput($('ai-input').value);
        if(listening)return status();listening=true;serviceEngine=engine;stopReason=null;serviceStarted=now();
        hooks.continuous?.(true);deadlineTimer=setTimeout(()=>{stopReason='DRIFTBUDGET NÅDD';pause();},seconds*1000);
        enqueue(input);show();return status();
    }
    async function pause(){
        listening=false;queue=[];if(deadlineTimer)clearTimeout(deadlineTimer);deadlineTimer=null;
        const pending=draining;if(pending)await pending;
        freezeServiceTime();hooks.continuous?.(false);show();return status();
    }
    async function cancel(){
        generation++;listening=false;queue=[];resume=false;freezeServiceTime();hooks.clearMotion?.();
        if(deadlineTimer)clearTimeout(deadlineTimer);deadlineTimer=null;hooks.continuous?.(false);
        await client.cancel();show();return {status:'CANCELLED'};
    }
    async function reset(){
        idle();await pause();await cancel();hooks.clearMotion?.();states=A.createState();trainedPatterns=0;receipt=null;responses=0;totalSweeps=0;
        text('ai-result','Modellen är nollställd. Träna den med exempel.');text('ai-metrics','Ingen inlärning startad.');
        grid('ai-output-grid',null);if(visible)scene({degrees:states,positions:A.projectDegrees(states)});show();return status();
    }
    function setVisible(value){
        visible=!!value;
        if(!visible){cancel();hooks.clearView();return status();}
        if(!running&&!hooks.isBusy())scene({degrees:states,positions:A.projectDegrees(states)},totalSweeps,false);
        show();return status();
    }
    function invalidate(){cancel();hooks.clearView();}
    function changedInput(){
        try{const bits=A.parseInput($('ai-input').value);grid('ai-input-grid',bits,true);if(listening)enqueue(bits);}
        catch(error){hooks.notice?.(error.message||String(error));}
    }
    function status(){return {visible,running,trainedPatterns,modelBytes:states.byteLength,responses,totalSweeps,
        lastReceipt:receipt?{...receipt,readout:{...receipt.readout,bits:[...receipt.readout.bits]}}:null,
        service:{running:listening,engine:serviceEngine,queued:queue.length,responses,stopReason,
            elapsedMs:listening?now()-serviceStarted:serviceElapsed},resident:client.residency()};}
    const safe=fn=>()=>{try{const value=fn();value?.catch?.(error=>hooks.notice?.(error.message||String(error)));}
        catch(error){hooks.notice?.(error.message||String(error));}};
    for(const [id,fn] of [['ai-train-cpu',()=>execute('train','cpu')],['ai-train-gpu',()=>execute('train','gpu')],
        ['ai-recall-cpu',()=>execute('recall','cpu')],['ai-recall-gpu',()=>execute('recall','gpu')],
        ['ai-start',()=>start('gpu')],['ai-pause',pause],['ai-reset',reset]])$(id).addEventListener('click',safe(fn));
    $('ai-input').addEventListener('change',changedInput);
    grid('ai-input-grid',A.parseInput($('ai-input').value),true);grid('ai-output-grid',null);show();
    const api={trainAI:engine=>execute('train',engine||'gpu'),recallAI:engine=>execute('recall',engine||'gpu'),
        startAI:start,pauseAI:pause,cancelAI:cancel,resetAI:reset,aiStatus:status,
        submitAI:input=>enqueue(typeof input==='string'?A.parseInput(input):A.parseInput(input.join(''))),
        aiModel:()=>({schema:'gg.cloud-ai.model.v1',states:Array.from(states),trainedPatterns})};
    return {setVisible,invalidate,cancel,refreshBusy,status,api};
}
