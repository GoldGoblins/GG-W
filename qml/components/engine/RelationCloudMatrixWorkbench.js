/* Observed geometry operators and an explicit motion-computer clock. One job is
 * admitted at a time; derived relations do not imply independent NxN weights. */
import * as M from './RelationCloudMatrix.js';
import {createGpuClient} from './RelationCloudGPUClient.js';
const now=()=>performance.now();
const requireValue=(ok,code)=>{if(!ok)throw new Error(code);};
const finite=value=>Number.isFinite(value)?value:null;
const ms=value=>Number.isFinite(value)?value.toFixed(3)+' ms':'—';
const number=value=>Number(value).toLocaleString('sv-SE');
const bytes=value=>value>=1048576?(value/1048576).toFixed(2)+' MiB':value>=1024?(value/1024).toFixed(1)+' KiB':value+' B';
const shape=r=>r.schema==='gg.cloud-gpu.matrix-request.v2'?{count:r.count,channels:r.channels}:{count:r.input.length,channels:3};
function decodeOutput(text,count){
    requireValue(typeof text==='string'&&text.length===4*Math.ceil(count*4/3)
        &&/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(text),'MATRIX_GPU_OUTPUT_ENCODING_INVALID');
    const binary=atob(text);requireValue(binary.length===count*4&&btoa(binary)===text,'MATRIX_GPU_OUTPUT_ENCODING_INVALID');
    const raw=Uint8Array.from(binary,c=>c.charCodeAt(0)),view=new DataView(raw.buffer),out=new Float32Array(count);
    for(let i=0;i<count;i++){out[i]=view.getFloat32(i*4,true);requireValue(Number.isFinite(out[i]),'MATRIX_GPU_OUTPUT_NONFINITE');}
    return out;
}
export function createMatrixWorkbench(hooks){
    const $=id=>{const el=document.getElementById(id);requireValue(el,'MATRIX_CONTROL_MISSING_'+id);return el;};
    const text=(id,value)=>{$(id).textContent=String(value);};
    let visible=false,running=false,generation=0,selected=null,verified=null,denseReceipt=null,lastError=null,inspection=null;
    let clockRunning=false,clockPromise=null,clockGeneration=0,clockTimer=null,clockStarted=null,clockElapsed=0,clockWake=null;
    let clockEngine='gpu',clockSteps=0,clockBatches=0,clockBudget=10,stopReason=null;
    let clockMode=$('matrix-clock-mode').value,clockTempo=Number($('matrix-tempo').value),clockRunStartBatches=0;
    let motionStarted=false,motionSnapshot=null;
    let currentMode=$('matrix-mode').value;
    const mode=()=>currentMode;
    const client=createGpuClient({call:(action,payload)=>hooks.gpu(action,payload),isActive:()=>visible&&hooks.isActive(),pollMs:25,timeoutMs:120000});
    function capturedSummary(){
        if(!selected)return null;const s=shape(selected.request),{rotorIndependentStateBits,log10Configurations,...summary}=M.describe(s.count,{channels:s.channels});
        return {...summary,symbolBits:selected.meta.independentBits,symbolConfigurationLog10:selected.meta.independentBits===null?null:selected.meta.independentBits*Math.log10(2)};
    }
    function active(token){requireValue(token===generation&&visible&&hooks.isActive(),'MATRIX_CANCELLED');}
    function idle(service=false){requireValue(!running&&!hooks.isBusy()&&(service||!clockRunning&&!clockPromise),'MATRIX_WORK_ALREADY_RUNNING');}
    function ensureVisible(){requireValue(visible&&hooks.isActive(),'MATRIX_VIEW_NOT_ACTIVE');}
    function geometry(action,payload){requireValue(typeof hooks.geometry==='function','MATRIX_GEOMETRY_UNAVAILABLE');return hooks.geometry(action,payload);}
    function readMotion(){
        if(mode()!=='geometry32')return motionSnapshot;
        try{const value=hooks.geometry?.('clock-status',{});
            if(value&&Number.isFinite(value.time)&&typeof value.running==='boolean')motionSnapshot={...value};
        }catch{/* Old non-clock geometry adapters can still inspect static data. */}
        return motionSnapshot;
    }
    function motionStopReason(motion){
        if(motion?.stopReason==='BUDGET_REACHED')return 'DRIFTBUDGET NÅDD';
        if(motion?.stopReason)return motion.stopReason;
        if(motion?.deadlineReached)return Number.isFinite(motion.elapsedMs)&&Number.isFinite(motion.budgetSeconds)
            &&motion.elapsedMs+1e-6<motion.budgetSeconds*1000?'TIME_LIMIT':'DRIFTBUDGET NÅDD';
        return 'RÖRELSEKLOCKAN STANNAD';
    }
    function stopMotion(){
        if(!motionStarted)return;
        motionStarted=false;const value=geometry('clock-stop',{});
        if(value&&Number.isFinite(value.time))motionSnapshot={...value};
    }
    function clearCell(){text('matrix-cell','Välj två punkter för deras matrisvärde.');}
    function snapshot(){
        const observed=hooks.capture({mode:mode()});requireValue(observed&&observed.positions instanceof Float32Array,'MATRIX_CAPTURE_INVALID');
        requireValue(observed.positions.length>=3&&observed.positions.length%3===0&&observed.positions.length<=8192*3,'MATRIX_CAPTURE_COUNT_INVALID');
        requireValue(Number.isFinite(observed.stamp)&&typeof observed.source==='string'&&observed.source.length<=160,'MATRIX_CAPTURE_METADATA_INVALID');
        const n=observed.positions.length/3,inputMode=$('matrix-input').value;requireValue(inputMode==='ones'||inputMode==='alternating','MATRIX_INPUT_MODE_INVALID');
        const input=Float32Array.from({length:n},(_,i)=>inputMode==='alternating'&&i%2?-1:1);
        const request=mode()==='geometry32'?M.createFeatureRequest({features:observed.features,input,channels:observed.channels}):M.createRequest({positions:observed.positions,input});
        requireValue(shape(request).count===n,'MATRIX_CAPTURE_COUNT_INVALID');
        return {request,meta:{stamp:observed.stamp,source:observed.source,inputMode,mode:mode(),interval:Number.isFinite(observed.interval)?observed.interval:null,
            independentBits:Number.isFinite(observed.independentBits)&&observed.independentBits>=0?observed.independentBits:null}};
    }
    function refreshBusy(){
        const blocked=running||hooks.isBusy()||clockRunning||!!clockPromise;
        for(const id of ['matrix-query','matrix-cpu','matrix-gpu','matrix-dense','matrix-recapture','matrix-input','matrix-row','matrix-column','matrix-mode',
            'matrix-step','matrix-start-cpu','matrix-start-gpu','matrix-budget','matrix-clock-mode','matrix-tempo','matrix-geometry-point','matrix-inspect','matrix-point-write','matrix-cloud-write'])$(id).disabled=blocked;
        for(const prefix of ['matrix-point','matrix-point-spin','matrix-cloud','matrix-cloud-angle','matrix-cloud-spin','matrix-cloud-orbit'])for(const axis of ['x','y','z'])$(prefix+'-'+axis).disabled=blocked;
        if(inspection?.cloud?.index===inspection?.centerCloud)for(const prefix of ['matrix-cloud','matrix-cloud-orbit'])for(const axis of ['x','y','z'])$(prefix+'-'+axis).disabled=true;
        $('matrix-cancel').disabled=!running&&!clockRunning;$('matrix-pause').disabled=!clockRunning&&!clockPromise;
        const geometric=mode()==='geometry32';$('matrix-geometry-controls').hidden=!geometric;
        if(!geometric){$('matrix-clock-mode').disabled=true;$('matrix-tempo').disabled=true;}
        else if($('matrix-clock-mode').value!=='realtime')$('matrix-tempo').disabled=true;
        for(const id of ['matrix-step','matrix-start-cpu','matrix-start-gpu'])if(!geometric)$(id).disabled=true;
    }
    function denseText(){return denseReceipt?'Separat tät kontroll: '+denseReceipt.count+' × '+denseReceipt.count+' delmatris · '+denseReceipt.status+' · maxfel '+denseReceipt.maxAbsError.toPrecision(4)
        +'\nKontrollens XYZ-bild: '+denseReceipt.stamp.toFixed(3)+' s · '+denseReceipt.source:'';}
    function show(){
        const motion=readMotion();
        text('matrix-state',running?'BERÄKNAR':clockRunning?'RÖRELSEDATOR I DRIFT':lastError?'PROV AVBRUTET':selected?'ÖGONBLICKSBILD':'REDO');
        text('matrix-rule',mode()==='geometry32'?'32 kanaler: lokal XYZ, global XYZ, rörelse, klotläge, orientering och sammansatta lägesförhållanden. W(i,j) = φ(i) · φ(j).':'Alla punkter inom och mellan molnen. W(i,j) = p(i) · p(j), relativt referensklotet.');
        if(selected){
            const s=shape(selected.request),d=M.describe(s.count,{channels:s.channels});
            text('matrix-summary',number(s.count)+' punkter · '+number(d.derivedEntries)+' härledda matrisvärden'
                +'\n'+s.channels+' relationskanaler · Rang högst '+d.rankUpperBound+' · Float32 '+bytes(s.count*s.channels*4)
                +'\nFloat32-indata '+bytes(d.inputBytes)+' · utdata '+bytes(d.outputBytes)
                +'\nUttrycklig Float32-matris skulle kräva '+bytes(d.fp32DenseBytes)
                +'\n'+selected.meta.source+' · mättid '+selected.meta.stamp.toFixed(3)+' s · '+(selected.meta.inputMode==='ones'?'indata +1':'indata ±1')
                +(selected.meta.interval!==null?'\nRörelse avläst över '+(selected.meta.interval*1000).toFixed(3)+' ms':'')
                +(selected.meta.independentBits!==null?'\nSymbolkod: '+number(selected.meta.independentBits)+' bit · cirka 10^'+(selected.meta.independentBits*Math.log10(2)).toFixed(0)+' kombinationer':'')
                +'\nBuffertmått; JS/JSON och vyminne tillkommer.');
            for(const id of ['matrix-row','matrix-column']){$(id).max=String(s.count-1);const index=Number($(id).value),last=s.count-1;
                if(!Number.isInteger(index)||index<0||index>last)$(id).value=String(Math.max(0,Math.min(last,Number.isInteger(index)?index:0)));}
        }else text('matrix-summary','Fånga det visade tillståndet för dimensioner, relationskanaler och minne.');
        if(verified){
            const r=verified.receipt;
            text('matrix-result',(r.engine==='gpu'?'KONTROLLERAT':'BERÄKNAT')+' · '+r.engine.toUpperCase()+' · '+number(r.count)+' utdata · '+r.channels+' kanaler'
                +'\nFörsta '+r.sample.length+': '+r.sample.map(v=>v.toPrecision(6)).join('  ')+'\nTillstånd från '+r.source+' · '+r.stamp.toFixed(3)+' s'
                +(mode()==='geometry32'&&r.mode==='geometry32'&&motion&&motion.time>r.stamp+1e-6
                    ?'\nNuvarande geometritid '+motion.time.toFixed(3)+' s · resultatet avser fångsten ovan.':'')
                +(selected!==verified.snapshot?'\nResultatet gäller den tidigare kontrollerade ögonblicksbilden.':'')+(lastError?'\nNytt prov misslyckades: '+lastError:''));
            text('matrix-metrics','Jobb inkl. kontroll: '+ms(r.wallMs)+'\nCPU-beräkning/kontroll: '+ms(r.cpuMs)+'\nGPU-sekvens: '+ms(r.computeWallMs)+' · GPU-tid: '+ms(r.gpuMs)
                +'\nBackend-kontroll: '+ms(r.backendVerifyMs)+(r.matrixAllocatedBytes!==null?'\nExplicita GPU-buffertar: '+bytes(r.matrixAllocatedBytes):'')
                +'\nStörsta avvikelse mot faktoriserad referens: '+r.maxAbsError.toPrecision(4)+(r.maxAllowedError!==null?'\nFlyttalens kontrollgräns: '+r.maxAllowedError.toPrecision(4):'')
                +(denseReceipt?'\n'+denseText():''));
        }else{text('matrix-result',lastError?'Provet misslyckades: '+lastError:'Ingen matris–vektorberäkning körd.');text('matrix-metrics',denseReceipt?denseText():'Beräkningar startar endast med knapparna.');}
        const elapsed=clockStarted===null?clockElapsed:now()-clockStarted;
        const jobsPerSecond=elapsed>0?(clockBatches-clockRunStartBatches)*1000/elapsed:0;
        text('matrix-clock',(clockRunning?'I DRIFT':'PAUSAD')+' · '+(clockMode==='realtime'?'REALTID · tempo ×'+clockTempo:clockSteps+' rörelsesteg')
            +(clockMode==='realtime'&&motion?' · geometritid '+motion.time.toFixed(3)+' s':'')
            +'\n'+clockBatches+' verifierade matrisjobb · '+jobsPerSecond.toFixed(2)+' jobb/s'
            +'\n'+(elapsed/1000).toFixed(2)+(clockBudget===0?' s · utan tidsgräns':' s av '+clockBudget+' s driftbudget')
            +(stopReason?' · '+(stopReason==='TIME_LIMIT'?'GEOMETRINS TIDSGRÄNS NÅDD':stopReason):''));refreshBusy();
    }
    function capture(){idle();ensureVisible();selected=snapshot();denseReceipt=null;lastError=null;clearCell();show();return status();}
    function query(row,column){
        idle();ensureVisible();if(!selected)capture();row=row===undefined?Number($('matrix-row').value):row;column=column===undefined?Number($('matrix-column').value):column;
        const value=M.cell(selected.request,row,column);$('matrix-row').value=String(row);$('matrix-column').value=String(column);
        text('matrix-cell','W['+row+', '+column+'] = '+value.toPrecision(9)+' · XYZ-bild '+selected.meta.stamp.toFixed(3)+' s');hooks.highlight?.([row,column]);return {row,column,value,stamp:selected.meta.stamp};
    }
    async function run(engine,service=false){
        idle(service);ensureVisible();requireValue(engine==='cpu'||engine==='gpu','MATRIX_ENGINE_INVALID');
        const began=now(),candidate=snapshot(),s=shape(candidate.request),token=++generation,preparationMs=now()-began;
        running=true;lastError=null;hooks.busy(true);show();
        try{
            const options={sliceMs:4,isCancelled:()=>token!==generation||!visible||!hooks.isActive()};
            let output,audit={maxAbsError:0},gpu=null,cpuMs=preparationMs;
            if(engine==='cpu'){
                const reference=await M.referenceMatrixAsync(candidate.request,options);active(token);
                output=reference.output;cpuMs+=reference.cpuMs;
            }
            if(engine==='gpu'){
                const response=await client.run(candidate.request);active(token);requireValue(response.status==='PASS',response.error||'MATRIX_GPU_'+response.status);gpu=response.result;
                const resultSchema=candidate.request.schema==='gg.cloud-gpu.matrix-request.v1'?'gg.cloud-gpu.matrix-result.v1':'gg.cloud-gpu.matrix-result.v2';
                requireValue(gpu?.schema===resultSchema&&gpu.backendVerified===true&&gpu.backendMismatches===0&&gpu.count===s.count
                    &&(resultSchema.endsWith('.v1')||gpu.channels===s.channels)&&gpu.deviceReleased===true&&gpu.buffersReleased===true,'MATRIX_GPU_RESULT_UNVERIFIED');
                const auditStarted=now();output=decodeOutput(gpu.output,gpu.count);cpuMs+=now()-auditStarted;
                audit=await M.verifyOutputAsync(candidate.request,output,gpu.moments,options);cpuMs+=audit.cpuMs;
            }
            active(token);const receipt={status:'PASS',engine,mode:candidate.meta.mode,count:output.length,channels:s.channels,source:candidate.meta.source,stamp:candidate.meta.stamp,sample:Array.from(output.subarray(0,8)),wallMs:now()-began,cpuMs,preparationMs,
                computeWallMs:finite(gpu?.timings?.computeWallMs),gpuMs:gpu?.gpuTimingResolved===true?finite(gpu?.timings?.gpuMs):null,backendVerifyMs:finite(gpu?.backendVerifyMs),
                matrixAllocatedBytes:Number.isInteger(gpu?.matrixAllocatedBytes)?gpu.matrixAllocatedBytes:null,maxAbsError:audit.maxAbsError,maxAllowedError:finite(audit.maxOutputTolerance)};
            selected=candidate;verified={snapshot:candidate,output,receipt};denseReceipt=null;clearCell();hooks.recordOperation?.({kind:engine==='gpu'?'matrix-check':'matrix',cpuMs,units:output.length,errors:0});return status();
        }catch(error){if(error.message==='MATRIX_CANCELLED'||token!==generation)return {status:'CANCELLED'};lastError=error.message||String(error);hooks.notice?.(lastError);throw error;}
        finally{running=false;hooks.busy(false);show();}
    }
    function compare(){
        idle();ensureVisible();if(!selected)capture();const s=shape(selected.request),n=Math.min(128,s.count);
        const small=selected.meta.mode==='geometry32'?M.createFeatureRequest({features:M.featureArray(selected.request).slice(0,n*s.channels),input:M.inputArray(selected.request).slice(0,n),channels:s.channels}):M.createRequest({positions:selected.request.positions.slice(0,n*3),input:selected.request.input.slice(0,n)});
        const result=M.compareDense(small);denseReceipt={status:result.status,count:n,channels:s.channels,maxAbsError:result.maxAbsError,checkedEntries:n*n,
            scope:n===s.count?'whole-captured-matrix':'first-128-submatrix',stamp:selected.meta.stamp,source:selected.meta.source,inputMode:selected.meta.inputMode};show();return {...denseReceipt};
    }
    function clearCapture(){selected=null;denseReceipt=null;lastError=null;clearCell();}
    function setMode(value){
        idle();ensureVisible();requireValue(value==='world3'||value==='geometry32','MATRIX_MODE_INVALID');
        if(mode()!==value){currentMode=value;clearCapture();inspection=null;}$('matrix-mode').value=value;geometry('mode',{mode:value});show();return status();
    }
    function inspectGeometry(index=Number($('matrix-geometry-point').value)){
        idle();ensureVisible();requireValue(mode()==='geometry32','MATRIX_GEOMETRY_MODE_REQUIRED');inspection=geometry('inspect',{index});requireValue(inspection?.point&&inspection?.cloud,'MATRIX_GEOMETRY_INSPECTION_INVALID');
        $('matrix-geometry-point').value=String(index);
        for(const [prefix,value] of [['matrix-point',inspection.point.position],['matrix-point-spin',inspection.point.spin],['matrix-cloud',inspection.cloud.position],['matrix-cloud-angle',inspection.cloud.orientation],['matrix-cloud-spin',inspection.cloud.spin],['matrix-cloud-orbit',inspection.cloud.orbit]]){
            requireValue(Array.isArray(value)&&value.length===3,'MATRIX_GEOMETRY_INSPECTION_INVALID');['x','y','z'].forEach((axis,i)=>$(prefix+'-'+axis).value=String(value[i]));}
        text('matrix-geometry-note','Punkt '+index+' · klot '+(inspection.cloud.index+1)+' · ändringar avser utgångsläget vid tid 0.');show();return JSON.parse(JSON.stringify(inspection));
    }
    function changesAllowed(changes,names){requireValue(changes&&typeof changes==='object'&&!Array.isArray(changes)&&Object.keys(changes).every(key=>names.includes(key)),'MATRIX_GEOMETRY_CHANGES_INVALID');}
    function editGeometryPoint(index,changes){idle();ensureVisible();requireValue(mode()==='geometry32','MATRIX_GEOMETRY_MODE_REQUIRED');changesAllowed(changes,['position','spin']);geometry('edit-point',{index,...changes});clearCapture();return inspectGeometry(index);}
    function editGeometryCloud(index,changes){idle();ensureVisible();requireValue(mode()==='geometry32','MATRIX_GEOMETRY_MODE_REQUIRED');changesAllowed(changes,['position','orientation','spin','orbit']);geometry('edit-cloud',{index,...changes});clearCapture();return inspectGeometry(Number($('matrix-geometry-point').value));}
    function advance(dt=1/60){
        idle();ensureVisible();requireValue(mode()==='geometry32','MATRIX_GEOMETRY_MODE_REQUIRED');requireValue(Number.isFinite(dt)&&dt>0&&dt<=1,'MATRIX_GEOMETRY_DT_INVALID');
        const result=geometry('advance',{dt});if(Number.isFinite(result?.time))motionSnapshot={...(motionSnapshot||{}),time:result.time,running:false};
        clockSteps++;clearCapture();show();return result;
    }
    async function step(engine='cpu',dt=1/60){advance(dt);return run(engine);}
    function freezeClock(){if(clockStarted!==null){clockElapsed=Math.max(0,now()-clockStarted);clockStarted=null;}}
    function clearTimer(){if(clockTimer!==null)clearTimeout(clockTimer);clockTimer=null;}
    async function drain(token){
        try{while(clockRunning&&token===clockGeneration&&visible&&hooks.isActive()){
            if(clockBudget>0&&now()-clockStarted>=clockBudget*1000){clockRunning=false;stopReason='DRIFTBUDGET NÅDD';break;}
            if(clockMode==='realtime'){
                const motion=readMotion();
                if(motion&&(!motion.running||motion.deadlineReached)){clockRunning=false;stopReason=motionStopReason(motion);break;}
            }
            if(clockMode==='steps'){geometry('advance',{dt:1/60});clockSteps++;}
            const result=await run(clockEngine,true);
            if(result?.status==='CANCELLED'||token!==clockGeneration)break;
            requireValue(result?.lastReceipt?.status==='PASS','MATRIX_CLOCK_RESULT_UNVERIFIED');clockBatches++;
            // Yield input/paint events without coupling logical work to the
            // display's 60 Hz target. One completed job admits the next step.
            if(clockRunning)await new Promise(resolve=>{
                const wake=()=>{clearTimeout(timer);if(clockWake?.token===token)clockWake=null;resolve();};
                const timer=setTimeout(wake,0);clockWake={token,wake};
            });
        }}catch(error){lastError=error.message||String(error);stopReason=lastError;hooks.notice?.(lastError);}
        finally{if(clockWake?.token===token)clockWake.wake();if(token===clockGeneration){clockRunning=false;clockPromise=null;clearTimer();
            try{stopMotion();}catch(error){lastError=error.message||String(error);hooks.notice?.(lastError);}
            freezeClock();hooks.continuous?.(false);show();}}
    }
    function start(engine='gpu'){
        idle();ensureVisible();requireValue(mode()==='geometry32','MATRIX_GEOMETRY_MODE_REQUIRED');requireValue(engine==='cpu'||engine==='gpu','MATRIX_ENGINE_INVALID');
        const rawBudget=$('matrix-budget').value.trim(),budget=Number(rawBudget);requireValue(rawBudget!==''&&Number.isInteger(budget)&&budget>=0&&budget<=60,'MATRIX_CLOCK_BUDGET_INVALID');
        const selectedClock=$('matrix-clock-mode').value,tempo=Number($('matrix-tempo').value);
        requireValue(selectedClock==='realtime'||selectedClock==='steps','MATRIX_CLOCK_MODE_INVALID');
        requireValue(Number.isFinite(tempo)&&tempo>=.1&&tempo<=16,'MATRIX_TEMPO_INVALID');
        if(selectedClock==='realtime'){
            const motion=geometry('clock-start',{rate:tempo,budgetSeconds:budget});
            try{requireValue(motion&&typeof motion.running==='boolean'&&Number.isFinite(motion.time)
                &&(motion.running||typeof motion.stopReason==='string'&&motion.stopReason.length>0),'MATRIX_REALTIME_CLOCK_INVALID');}
            catch(error){try{geometry('clock-stop',{});}catch{}throw error;}
            motionSnapshot={...motion};motionStarted=motion.running;
            if(!motion.running){
                clockMode=selectedClock;clockTempo=tempo;clockRunStartBatches=clockBatches;clockBudget=budget;clockEngine=engine;
                clockStarted=null;clockElapsed=0;stopReason=motionStopReason(motion);show();return status();
            }
        }
        clockMode=selectedClock;clockTempo=tempo;clockRunStartBatches=clockBatches;
        clockBudget=budget;clockEngine=engine;clockRunning=true;clockStarted=now();stopReason=null;const token=++clockGeneration;
        hooks.continuous?.(true);if(budget>0)clockTimer=setTimeout(()=>{if(token===clockGeneration)pause('DRIFTBUDGET NÅDD').catch(error=>hooks.notice?.(error.message||String(error)));},budget*1000);
        clockPromise=Promise.resolve().then(()=>drain(token));show();return status();
    }
    async function pause(reason='PAUSAD'){
        clockRunning=false;stopReason=reason;clearTimer();clockWake?.wake();
        try{stopMotion();}catch(error){lastError=error.message||String(error);hooks.notice?.(lastError);}
        const pending=clockPromise;if(pending)await pending;freezeClock();hooks.continuous?.(false);show();return status();
    }
    async function cancel(){
        generation++;clockGeneration++;clockRunning=false;stopReason='AVBRUTEN';clearTimer();clockWake?.wake();freezeClock();hooks.continuous?.(false);
        try{stopMotion();}catch(error){lastError=error.message||String(error);hooks.notice?.(lastError);}
        const pending=clockPromise;await client.cancel();if(pending)await pending;clockPromise=null;show();return {status:'CANCELLED'};
    }
    function setVisible(value){visible=!!value;if(!visible)cancel().catch(error=>hooks.notice?.(error.message||String(error)));show();return status();}
    function invalidate(){cancel().catch(error=>hooks.notice?.(error.message||String(error)));clearCapture();verified=null;inspection=null;motionSnapshot=null;clockSteps=0;clockBatches=0;clockRunStartBatches=0;clockElapsed=0;stopReason=null;show();}
    function status(){const motion=readMotion(),elapsed=clockStarted===null?clockElapsed:now()-clockStarted;
        return {visible,running,mode:mode(),count:selected?shape(selected.request).count:0,capture:selected?{...selected.meta}:null,summary:capturedSummary(),
        lastReceipt:verified?{...verified.receipt,sample:[...verified.receipt.sample]}:null,denseReceipt:denseReceipt?{...denseReceipt}:null,lastError,
        computer:{running:clockRunning,engine:clockEngine,steps:clockSteps,batches:clockBatches,budgetSeconds:clockBudget,elapsedMs:elapsed,stopReason,
            clockMode,tempo:clockTempo,simulationTime:motion?.time??selected?.meta.stamp??null,motionRunning:clockMode==='realtime'&&(motion?.running??false),
            jobsPerSecond:elapsed>0?(clockBatches-clockRunStartBatches)*1000/elapsed:0}};}
    const safe=fn=>()=>{try{const result=fn();result?.catch?.(error=>hooks.notice?.(error.message||String(error)));}catch(error){hooks.notice?.(error.message||String(error));}};
    const xyz=prefix=>['x','y','z'].map(axis=>Number($(prefix+'-'+axis).value));
    for(const [id,fn] of [['matrix-recapture',capture],['matrix-query',()=>query()],['matrix-cpu',()=>run('cpu')],['matrix-gpu',()=>run('gpu')],['matrix-dense',compare],['matrix-cancel',cancel],
        ['matrix-step',()=>step('cpu')],['matrix-start-cpu',()=>start('cpu')],['matrix-start-gpu',()=>start('gpu')],['matrix-pause',()=>pause()],['matrix-inspect',()=>inspectGeometry()],
        ['matrix-point-write',()=>editGeometryPoint(Number($('matrix-geometry-point').value),{position:xyz('matrix-point'),spin:xyz('matrix-point-spin')})],
        ['matrix-cloud-write',()=>{requireValue(inspection,'MATRIX_GEOMETRY_INSPECTION_REQUIRED');return editGeometryCloud(inspection.cloud.index,{position:xyz('matrix-cloud'),orientation:xyz('matrix-cloud-angle'),spin:xyz('matrix-cloud-spin'),orbit:xyz('matrix-cloud-orbit')});}]])$(id).addEventListener('click',safe(fn));
    $('matrix-mode').addEventListener('change',safe(()=>setMode($('matrix-mode').value)));show();
    $('matrix-clock-mode').addEventListener('change',safe(()=>{idle();ensureVisible();const value=$('matrix-clock-mode').value;
        requireValue(value==='realtime'||value==='steps','MATRIX_CLOCK_MODE_INVALID');clockMode=value;show();}));
    $('matrix-tempo').addEventListener('change',safe(()=>{idle();ensureVisible();const value=Number($('matrix-tempo').value);
        requireValue(Number.isFinite(value)&&value>=.1&&value<=16,'MATRIX_TEMPO_INVALID');clockTempo=value;show();}));
    return {setVisible,invalidate,cancel,refreshBusy,status,api:{runMatrixCpu:()=>run('cpu'),runMatrixGpu:()=>run('gpu'),queryMatrix:query,captureMatrix:capture,compareMatrixDense:compare,matrixStatus:status,cancelMatrix:cancel,
        setMatrixMode:setMode,inspectGeometry,editGeometryPoint,editGeometryCloud,advanceGeometry:advance,stepMatrixComputer:step,startMatrixComputer:start,pauseMatrixComputer:pause}};
}
