/* Bounded learned geometry. Factors are the stored model; no expected-answer
 * lookup participates in recall. The sparse preview is not the model size. */
import * as N from './RelationCloudNeural.js';
import {decodeCoordinates} from './RelationCloudDynamics.js';
import {createGpuClient} from './RelationCloudGPUClient.js';
import {packModel,unpackModel} from './RelationCloudModelCodec.js';
const now=()=>performance.now();
const need=(ok,code)=>{if(!ok)throw new Error(code);};
const ms=value=>Number.isFinite(value)?value.toFixed(3)+' ms':'—';
const bytes=value=>value>=1048576?(value/1048576).toFixed(2)+' MiB':value>=1024?(value/1024).toFixed(1)+' KiB':value+' B';
const CHECKPOINT_ID='continuous-checkpoint',modelAddress=id=>typeof id==='string'&&(id===CHECKPOINT_ID||/^[a-f0-9]{64}$/.test(id));
const symbol=angle=>angle===0?'−':angle===90?'0':'+';
function copyModel(model){return {schema:N.MODEL_SCHEMA,neurons:model.neurons,factorCount:model.factorCount,factors:model.factors.slice(),states:model.states.slice()};}

export function createNeuralWorkbench(hooks){
    const $=id=>{const el=document.getElementById(id);need(el,'NEURAL_CONTROL_MISSING_'+id);return el;};
    const text=(id,value)=>{$(id).textContent=String(value);};
    let model=N.createModel(2048),layer=-1,visible=false,running=false,generation=0,receipt=null;
    let listening=false,serviceEngine='gpu',queue=[],draining=null,timer=null,started=null,elapsed=0,serviceBudget=10;
    let responses=0,totalSweeps=0,stopReason=null,layerOptionCount=-1,lastReadout=null;
    let motionOwned=false;
    let lastFile=null,lastCueText=null;
    const client=createGpuClient({call:(action,payload)=>hooks.gpu(action,payload),
        isActive:()=>visible&&hooks.isActive(),pollMs:25,timeoutMs:120000});
    function active(token){need(token===generation&&visible&&hooks.isActive(),'NEURAL_CANCELLED');}
    function idle(){need(!running&&!hooks.isBusy()&&!listening&&!draining,'NEURAL_WORK_ALREADY_RUNNING');}
    function freeze(){if(started!==null){elapsed=Math.max(0,now()-started);started=null;}}
    function clearTimer(){if(timer!==null)clearTimeout(timer);timer=null;}
    function stopMotion(){if(motionOwned){motionOwned=false;hooks.motionClock?.('stop',{});}}
    function chosen(source=model,selectedLayer=layer){return selectedLayer<0?source.states:source.factors.subarray(selectedLayer*source.neurons,(selectedLayer+1)*source.neurons);}
    function present(source,selectedLayer,sharedCommit=false){
        need(Number.isInteger(selectedLayer)&&selectedLayer>=-1&&selectedLayer<source.factorCount,'NEURAL_LAYER_INVALID');
        const observed=hooks.present(source,{layer:selectedLayer,sharedCommit});
        need(observed?.directions instanceof Float32Array,'NEURAL_WORLD_READOUT_MISSING');
        let states;try{states=N.readDirections(observed.directions);}catch(error){if(observed.shared&&!sharedCommit)return null;throw error;}
        const expected=chosen(source,selectedLayer);
        need(states.length===source.neurons,'NEURAL_WORLD_READOUT_SHAPE_INVALID');
        if(!observed.shared||sharedCommit)for(let i=0;i<states.length;i++)need(states[i]===expected[i],'NEURAL_WORLD_STATE_MISMATCH');
        return states;
    }
    function restoreView(){
        if(visible&&hooks.isActive()){
            try{lastReadout=present(model,layer);}catch{hooks.clearView();}
        }else hooks.clearView();
    }
    function fillPresets(){
        const n=model.neurons,patterns=n>=16&&(n&(n-1))===0?N.defaultPatterns(n):[
            model.factorCount?model.factors.slice(0,n):Uint8Array.from({length:n},(_,i)=>i%3*90)];
        $('neural-patterns').value=patterns.map(N.formatPattern).join('\n');
        $('neural-noise').value='10';
        $('neural-input').value=N.formatPattern(N.makeNoisyInput(patterns[0],.1,20261204));
        lastCueText=$('neural-input').value;
    }
    function previewStart(){
        const parsed=Number($('neural-preview-start').value),start=Math.max(0,Math.min(model.neurons-1,Number.isInteger(parsed)?parsed:0));
        $('neural-preview-start').value=String(start);$('neural-preview-start').max=String(model.neurons-1);return start;
    }
    function grid(id,values,editable=false){
        const container=$(id),start=previewStart();
        if(!container.children.length)for(let k=0;k<64;k++){
            const button=document.createElement('button');button.type='button';
            if(editable)button.addEventListener('click',()=>{
                try{const input=N.parsePattern($('neural-input').value,model.neurons),index=previewStart()+k;
                    if(index>=model.neurons)return;input[index]=(input[index]+90)%270;
                    $('neural-input').value=N.formatPattern(input);changedInput();
                }catch(error){hooks.notice?.(error.message||String(error));}
            });
            container.appendChild(button);
        }
        Array.from(container.children).forEach((button,k)=>{
            const index=start+k,angle=values?.[index],available=index<model.neurons;
            button.dataset.index=String(index);
            button.textContent=available&&angle!==undefined?symbol(angle):'·';button.dataset.state=String(angle??'');
            button.dataset.value=available&&angle!==undefined?(angle===0?'-':angle===90?'0':'+'):'';
            button.setAttribute('aria-label',(editable?'Indata neuron ':'Avläst neuron ')+(index+1));
            button.disabled=!editable||!available||(running||hooks.isBusy())&&!listening;
        });
    }
    function layers(){
        if(layerOptionCount!==model.factorCount){
            const options=[];for(let i=-1;i<model.factorCount;i++){
                const option=document.createElement('option');option.value=String(i);option.textContent=i<0?'Neurontillstånd':'Lärd faktor '+(i+1);options.push(option);
            }
            $('neural-layer').replaceChildren(...options);layerOptionCount=model.factorCount;
        }
        $('neural-layer').value=String(layer);
    }
    function refreshBusy(){
        const blocked=running||hooks.isBusy()||listening||!!draining;
        for(const id of ['neural-neurons','neural-build','neural-reset','neural-patterns','neural-preset','neural-sweeps','neural-threshold',
            'neural-train-cpu','neural-train-gpu','neural-recall-cpu','neural-recall-gpu','neural-start-cpu','neural-start-gpu','neural-budget','neural-layer','neural-weight-query','neural-weight-row','neural-weight-column'])$(id).disabled=blocked;
        for(const id of ['neural-recall-cpu','neural-recall-gpu','neural-start-cpu','neural-start-gpu'])if(model.factorCount===0)$(id).disabled=true;
        const inputBlocked=(running||hooks.isBusy())&&!listening;
        for(const id of ['neural-input','neural-disturb','neural-noise'])$(id).disabled=inputBlocked;
        $('neural-pause').disabled=!listening&&!draining;
        for(const button of $('neural-input-grid').children){const index=Number(button.dataset.index);button.disabled=inputBlocked||(Number.isInteger(index)&&index>=model.neurons);}
        for(const id of ['neural-save','neural-list','neural-load','neural-model-name','neural-saved']){const el=document.getElementById(id);if(el)el.disabled=blocked;}
    }
    function show(){
        layers();const d=N.describe(model);
        text('neural-state',running?'BERÄKNAR':listening?'I DRIFT · VÄNTAR PÅ INDATA'+(serviceBudget===0?' · utan tidsgräns':''):model.factorCount?'TRÄNAT · '+model.factorCount+' FAKTORER':'OTRÄNAT');
        if(receipt){
            text('neural-result',(receipt.operation==='train'?'Lärda faktorvikter uppdaterade.':'Återkallat '+model.neurons+' neuroner · '+receipt.changes+' tillståndsändringar.')
                +'\n'+model.factorCount+' faktorer · '+responses+' behandlade indata'+(listening?' · kö '+queue.length:stopReason?' · '+stopReason:''));
        }
        text('neural-metrics',model.neurons.toLocaleString('sv-SE')+' neuroner · '+d.derivedConnections.toLocaleString('sv-SE')+' härledda riktade kopplingar'
            +'\nLärda faktorplatser '+d.learnedFactorSlots.toLocaleString('sv-SE')+' · modell '+bytes(d.modelBytes)
            +'\nFaktoriserad viktregel med separat nollställd diagonal'
            +(receipt?'\nMotor '+receipt.engine.toUpperCase()+' · '+receipt.status+' · jobb '+ms(receipt.wallMs)
                +'\nCPU-arbete/kontroll '+ms(receipt.cpuMs)+' · GPU-sekvens '+ms(receipt.computeWallMs)
                +'\nGPU-tid '+ms(receipt.gpuMs)+' · backend-kontroll '+ms(receipt.backendVerifyMs)
                +(receipt.gpuBufferBytes!==null?'\nExplicita GPU-buffertar '+bytes(receipt.gpuBufferBytes):'')
                +(receipt.engine==='gpu'?'\nGPU-modellen laddas varje jobb; faktorer/tillstånd som Uint32 '+bytes(receipt.modelUploadBytes):'')
                +'\n'+receipt.neuronUpdates.toLocaleString('sv-SE')+' neuronuppdateringar · '+receipt.factorWrites.toLocaleString('sv-SE')+' nya faktorplatser'
                +'\nDubbla nätenergin '+receipt.energyBefore+' → '+receipt.energyAfter:'')
            +'\n'+totalSweeps+' nätsvep · vy/JS och övrigt arbetsminne tillkommer.'
            +(receipt?.operation==='recall'?'\nAvläst början: '+receipt.output.slice(0,64)+(receipt.output.length>64?'…':''):''));
        let input=null;try{input=N.parsePattern($('neural-input').value,model.neurons);}catch{}
        grid('neural-input-grid',input,true);grid('neural-output-grid',lastReadout);refreshBusy();
        $('neural-weight-row').max=String(model.neurons-1);$('neural-weight-column').max=String(model.neurons-1);
    }
    async function checkedGpu(request,token){
        const response=await client.run(request);active(token);
        need(response.status==='PASS',response.error||'NEURAL_GPU_'+response.status);const r=response.result;
        need(r?.schema==='gg.cloud-gpu.ai-result.v2'&&r.status==='PASS'&&r.backendVerified===true&&r.backendMismatches===0
            &&r.neurons===request.neurons&&r.deviceReleased===true&&r.buffersReleased===true
            &&r.stateReused===false&&r.neuralStateRetained===false&&r.neuralResidentStateBytes===0
            &&r.stateUploadCount===1&&r.factorUploadCount===1&&r.uploadCount===5
            &&Number.isInteger(r.neuralAllocatedBytes)&&r.neuralAllocatedBytes>0,'NEURAL_GPU_RESULT_UNVERIFIED');
        const reference=await N.referenceNeuralAsync(request,{sliceMs:4,isCancelled:()=>token!==generation||!visible||!hooks.isActive()});active(token);
        const factors=N.decodeAngles(r.factors,reference.factorCount*reference.neurons),states=N.decodeAngles(r.states,reference.neurons);
        for(let i=0;i<factors.length;i++)need(factors[i]===reference.factors[i],'NEURAL_GPU_FACTOR_MISMATCH');
        for(let i=0;i<states.length;i++)need(states[i]===reference.states[i],'NEURAL_GPU_STATE_MISMATCH');
        const positions=decodeCoordinates(r.positions,reference.neurons),expected=N.projectAngles(states);
        for(let i=0;i<positions.length;i++)need(Math.abs(positions[i]-expected[i])<=3e-7,'NEURAL_GPU_COORDINATE_MISMATCH');
        for(const key of ['factorCount','neuronUpdates','factorWrites','changes','energyBefore','energyAfter'])need(r[key]===reference[key],'NEURAL_GPU_'+key.toUpperCase()+'_MISMATCH');
        return {...reference,factors,states,gpuMs:r.gpuTimingResolved===true?r.timings?.gpuMs:null,computeWallMs:r.timings?.computeWallMs,
            backendVerifyMs:r.backendVerifyMs,gpuBufferBytes:r.neuralAllocatedBytes};
    }
    async function execute(operation,engine,input=null){
        need(!running&&!hooks.isBusy(),'NEURAL_WORK_ALREADY_RUNNING');need(visible&&hooks.isActive(),'NEURAL_VIEW_NOT_ACTIVE');
        need(engine==='cpu'||engine==='gpu','NEURAL_ENGINE_INVALID');
        const token=++generation,began=now(),previousLayer=layer;running=true;hooks.busy(true);show();
        let displayed=false;
        try{
            let recallInput=operation==='recall'?(input||N.parsePattern($('neural-input').value,model.neurons)):null;
            if(operation==='recall'&&typeof hooks.readSharedNeural==='function'){
                // An explicitly queued input is first installed as real state;
                // otherwise edited canonical coordinates supply the next cue.
                if(input||$('neural-input').value!==lastCueText){
                    const configured=copyModel(model);configured.states=Uint8Array.from(recallInput);present(configured,-1,true);
                    lastCueText=$('neural-input').value;
                }
                recallInput=hooks.readSharedNeural({neurons:model.neurons,layer});
                need(recallInput instanceof Uint8Array&&recallInput.length===model.neurons,'NEURAL_SHARED_READOUT_INVALID');
                N.readDirections(N.projectAngles(recallInput));
            }
            const request=N.createRequest(model,{operation,patterns:operation==='train'?N.parsePatterns($('neural-patterns').value,model.neurons):[],
                input:recallInput,
                sweeps:Number($('neural-sweeps').value),threshold:Number($('neural-threshold').value)});
            const result=engine==='gpu'?await checkedGpu(request,token):await N.referenceNeuralAsync(request,{sliceMs:4,isCancelled:()=>token!==generation||!visible||!hooks.isActive()});active(token);
            const candidate={schema:N.MODEL_SCHEMA,neurons:result.neurons,factorCount:result.factorCount,factors:result.factors,states:result.states};N.validateModel(candidate);
            const nextLayer=operation==='train'?0:-1;displayed=true;const observed=present(candidate,nextLayer,true);active(token);
            model=candidate;layer=nextLayer;lastReadout=observed;
            if(lastFile){lastFile={...lastFile,matchesModel:false};storageText('Modellen har ändrats sedan senaste sparning. Den tidigare modellfilen finns kvar.');}
            if(operation==='train')text('neural-weight-result','Vikterna har ändrats. Läs kopplingen igen.');
            if(operation==='recall'){responses++;totalSweeps+=request.sweeps;}
            receipt={operation,engine,status:'PASS',factorCount:model.factorCount,output:N.formatPattern(model.states),
                neuronUpdates:result.neuronUpdates,factorWrites:result.factorWrites,changes:result.changes,
                energyBefore:result.energyBefore,energyAfter:result.energyAfter,cpuMs:result.cpuMs,
                computeWallMs:Number.isFinite(result.computeWallMs)?result.computeWallMs:null,gpuMs:Number.isFinite(result.gpuMs)?result.gpuMs:null,
                backendVerifyMs:Number.isFinite(result.backendVerifyMs)?result.backendVerifyMs:null,
                gpuBufferBytes:Number.isInteger(result.gpuBufferBytes)?result.gpuBufferBytes:null,
                modelUploadBytes:engine==='gpu'?(request.factorCount+1)*request.neurons*4:0,wallMs:now()-began};
            try{hooks.recordOperation?.({kind:engine==='gpu'?'neural-check':operation==='train'?'neural-train':'neural-recall',cpuMs:result.cpuMs||0,
                units:operation==='train'?result.factorWrites:result.neuronUpdates,errors:0});}catch{}
            return status();
        }catch(error){
            if(displayed){layer=previousLayer;restoreView();}
            if(token!==generation||error.message==='NEURAL_CANCELLED')return {status:'CANCELLED'};
            if(engine==='gpu')await client.cancel();hooks.notice?.(error.message||String(error));throw error;
        }finally{running=false;hooks.busy(false);show();}
    }
    function enqueue(input){
        need(listening,'NEURAL_SERVICE_NOT_RUNNING');need(queue.length<8,'NEURAL_QUEUE_FULL');queue.push(Uint8Array.from(input));
        if(!draining)draining=drain();show();return status();
    }
    async function drain(){
        try{while(listening&&queue.length){const input=queue.shift();await execute('recall',serviceEngine,input);}}
        catch(error){stopReason=error.message||String(error);listening=false;queue=[];stopMotion();hooks.notice?.(stopReason);}
        finally{draining=null;if(!listening){clearTimer();freeze();hooks.continuous?.(false);}show();}
    }
    function start(engine='gpu'){
        idle();need(visible&&hooks.isActive(),'NEURAL_VIEW_NOT_ACTIVE');need(model.factorCount>0,'NEURAL_NOT_TRAINED');need(engine==='cpu'||engine==='gpu','NEURAL_ENGINE_INVALID');
        const rawBudget=$('neural-budget').value.trim(),seconds=Number(rawBudget);need(rawBudget!==''&&Number.isInteger(seconds)&&seconds>=0&&seconds<=60,'NEURAL_BUDGET_INVALID');
        const input=N.parsePattern($('neural-input').value,model.neurons);
        hooks.motionClock?.('start',{rate:1,budgetSeconds:seconds});
        motionOwned=true;
        listening=true;serviceEngine=engine;serviceBudget=seconds;started=now();stopReason=null;hooks.continuous?.(true);
        if(seconds>0)timer=setTimeout(()=>{stopReason='DRIFTBUDGET NÅDD';pause().catch(error=>hooks.notice?.(error.message||String(error)));},seconds*1000);
        enqueue(input);show();return status();
    }
    async function pause(){
        listening=false;queue=[];clearTimer();stopMotion();const pending=draining;if(pending)await pending;
        freeze();hooks.continuous?.(false);show();return status();
    }
    async function cancel(){
        generation++;listening=false;queue=[];clearTimer();stopMotion();freeze();hooks.continuous?.(false);
        const pending=draining;await client.cancel();if(pending)await pending;show();return {status:'CANCELLED'};
    }
    async function configure(neurons=Number($('neural-neurons').value)){
        idle();need(visible&&hooks.isActive(),'NEURAL_VIEW_NOT_ACTIVE');N.defaultPatterns(neurons);
        const token=++generation;running=true;hooks.busy(true);show();let displayed=false;
        try{
            await client.cancel();active(token);
            const candidate=N.createModel(neurons);displayed=true;const observed=present(candidate,-1,true);active(token);
            model=candidate;layer=-1;receipt=null;lastReadout=observed;responses=0;totalSweeps=0;elapsed=0;stopReason=null;lastFile=null;
            storageText('Nytt mönsterminne · ingen modellfil sparad för detta tillstånd.');
            if(!Array.from($('neural-neurons').children).some(option=>Number(option.value)===neurons)){
                const option=document.createElement('option');option.value=String(neurons);option.textContent=String(neurons);$('neural-neurons').appendChild(option);
            }
            $('neural-neurons').value=String(neurons);$('neural-preview-start').value='0';fillPresets();
            text('neural-result','Modellen är nollställd. Träna den med exempel.');text('neural-weight-result','Välj två neuroner för att härleda deras vikt.');
        }catch(error){
            if(displayed)restoreView();
            if(token!==generation||error.message==='NEURAL_CANCELLED')return {status:'CANCELLED'};
            throw error;
        }finally{running=false;hooks.busy(false);show();}
        return status();
    }
    function setLayer(next){
        idle();need(visible&&hooks.isActive(),'NEURAL_VIEW_NOT_ACTIVE');need(Number.isInteger(next)&&next>=-1&&next<model.factorCount,'NEURAL_LAYER_INVALID');
        const previous=layer;try{lastReadout=present(model,next);layer=next;show();return status();}catch(error){layer=previous;restoreView();throw error;}
    }
    function queryWeight(row=Number($('neural-weight-row').value),column=Number($('neural-weight-column').value)){
        idle();const weight=N.weightAt(model,row,column);text('neural-weight-result','W['+row+', '+column+'] = '+weight+' · '+model.factorCount+' lärda faktorer · diagonal 0');return {row,column,weight,factorCount:model.factorCount};
    }
    function changedInput(){
        try{const input=N.parsePattern($('neural-input').value,model.neurons);if(listening)enqueue(input);else{
            if(typeof hooks.readSharedNeural==='function'&&visible&&!running&&!hooks.isBusy()){
                const candidate=copyModel(model);candidate.states=input;lastReadout=present(candidate,-1,true);model=candidate;layer=-1;
                lastCueText=$('neural-input').value;
                if(lastFile)lastFile={...lastFile,matchesModel:false};
            }show();}}
        catch(error){hooks.notice?.(error.message||String(error));}
    }
    function disturb(){
        const patterns=N.parsePatterns($('neural-patterns').value,model.neurons),percent=Number($('neural-noise').value);
        need(Number.isFinite(percent)&&percent>=0&&percent<=100,'NEURAL_NOISE_INVALID');
        $('neural-input').value=N.formatPattern(N.makeNoisyInput(patterns[0],percent/100,20261204));changedInput();return status();
    }
    function setVisible(value){visible=!!value;if(!visible){cancel().catch(error=>hooks.notice?.(error.message||String(error)));hooks.clearView();}
        else if(!running&&!hooks.isBusy()){
            try{lastReadout=present(model,layer);}catch(error){
                if(!['DYNAMIC_SHARED_CAPACITY_EXCEEDED','NEURAL_SHARED_CAPACITY_EXCEEDED'].includes(error.message))throw error;
                lastReadout=null;hooks.clearView();hooks.notice?.('Nätet ryms inte i installationens punkter. Välj ett mindre neuronantal och bygg nätet.');
            }
        }show();return status();}
    function invalidate(){cancel().catch(error=>hooks.notice?.(error.message||String(error)));hooks.clearView();}
    const storageText=value=>{const el=document.getElementById('neural-storage');if(el)el.textContent=value;};
    async function storageCall(action,payload=''){
        need(typeof hooks.storage==='function','NEURAL_MODEL_STORAGE_UNAVAILABLE');
        const value=await hooks.storage(action,payload);need(value?.status==='PASS',value?.error||'NEURAL_MODEL_STORAGE_FAILED');return value;
    }
    function savedOptions(entries){
        need(Array.isArray(entries)&&entries.length<=32,'NEURAL_MODEL_LIST_INVALID');
        const select=document.getElementById('neural-saved');if(!select)return;
        const options=[];for(const item of entries){
            if(item.kind!=='ternary')continue;
            need(modelAddress(item.id)&&(item.id!==CHECKPOINT_ID||item.checkpoint===true&&/^[a-f0-9]{64}$/.test(item.contentId))
                &&typeof item.label==='string'&&Number.isInteger(item.bytes)&&item.bytes>0&&item.bytes<=1048576,'NEURAL_MODEL_LIST_INVALID');
            const option=document.createElement('option');option.value=item.id;option.textContent=(item.label||'Mönsterminne')+' · '+bytes(item.bytes);options.push(option);
        }
        if(!options.length){const option=document.createElement('option');option.value='';option.textContent='Inga sparade mönsterminnen';options.push(option);}
        select.replaceChildren(...options);
    }
    async function persistence(action,argument){
        idle();need(visible&&hooks.isActive(),'NEURAL_VIEW_NOT_ACTIVE');
        const token=++generation;running=true;hooks.busy(true);show();let displayed=false;
        try{
            if(action==='save'){
                const label=argument??document.getElementById('neural-model-name')?.value??'Mönsterminne';
                const packed=await packModel(copyModel(model),{label});active(token);
                const result=await storageCall('model-save',JSON.stringify({file:packed.base64}));active(token);
                need(result.id===packed.id&&result.bytes===packed.byteLength&&result.kind==='ternary','NEURAL_MODEL_SAVE_UNVERIFIED');
                lastFile={id:result.id,label:result.label,bytes:result.bytes,modelBytes:result.modelBytes,matchesModel:true};
                storageText('Sparad modellfil · '+bytes(result.bytes)+' · faktorer och neurontillstånd.');return {...result};
            }
            if(action==='list'){
                const result=await storageCall('model-list');active(token);savedOptions(result.entries);
                storageText('Sparade mönsterminnen · '+result.entries.filter(item=>item.kind==='ternary').length+' · totalt modellager '+bytes(result.storageBytes));return result;
            }
            need(action==='load','NEURAL_MODEL_STORAGE_ACTION_INVALID');
            const id=argument??document.getElementById('neural-saved')?.value;
            need(modelAddress(id),'NEURAL_MODEL_SELECTION_INVALID');
            await client.cancel();active(token);
            const result=await storageCall('model-load',id);active(token);
            const unpacked=await unpackModel(result.file);active(token);
            need(unpacked.kind==='ternary'&&result.kind==='ternary'&&unpacked.id===(id===CHECKPOINT_ID?result.contentId:id)
                &&(id!==CHECKPOINT_ID||result.checkpoint===true)&&result.id===id&&result.bytes===unpacked.byteLength,'NEURAL_MODEL_LOAD_UNVERIFIED');
            const candidate=unpacked.model;N.validateModel(candidate);displayed=true;const observed=present(candidate,-1,true);active(token);
            model=candidate;layer=-1;receipt=null;lastReadout=observed;responses=0;totalSweeps=0;elapsed=0;stopReason=null;
            if(!Array.from($('neural-neurons').children).some(option=>Number(option.value)===model.neurons)){
                const option=document.createElement('option');option.value=String(model.neurons);option.textContent=String(model.neurons);$('neural-neurons').appendChild(option);
            }
            $('neural-neurons').value=String(model.neurons);$('neural-preview-start').value='0';fillPresets();
            lastFile={id,label:unpacked.label,bytes:unpacked.byteLength,modelBytes:unpacked.modelBytes,matchesModel:true,
                ...(id===CHECKPOINT_ID?{contentId:result.contentId,checkpoint:true}:{})};
            const name=document.getElementById('neural-model-name');if(name)name.value=unpacked.label;
            text('neural-result','Modellfilen är verifierad och återläst ur geometrin. Faktorer och neurontillstånd är återställda.');
            storageText('Laddad modellfil · '+bytes(unpacked.byteLength)+' · modellen kan tränas vidare.');return {...lastFile,status:'PASS',neurons:model.neurons,factorCount:model.factorCount};
        }catch(error){
            if(displayed)restoreView();
            if(token!==generation||error.message==='NEURAL_CANCELLED')return {status:'CANCELLED',effectMayHaveCompleted:action==='save'};
            storageText(error.message||String(error));throw error;
        }finally{running=false;hooks.busy(false);show();}
    }
    function status(){return {visible,running,neurons:model.neurons,factorCount:model.factorCount,layer,responses,totalSweeps,
        ...N.describe(model),lastReceipt:receipt?{...receipt}:null,
        service:{running:listening,engine:serviceEngine,queued:queue.length,responses,stopReason,elapsedMs:started===null?elapsed:now()-started},resident:client.residency(),modelFile:lastFile?{...lastFile}:null};}
    const safe=fn=>()=>{try{const result=fn();result?.catch?.(error=>hooks.notice?.(error.message||String(error)));}catch(error){hooks.notice?.(error.message||String(error));}};
    for(const [id,fn] of [['neural-build',()=>configure()],['neural-reset',()=>configure(model.neurons)],['neural-preset',()=>{idle();fillPresets();changedInput();}],
        ['neural-disturb',disturb],['neural-train-cpu',()=>execute('train','cpu')],['neural-train-gpu',()=>execute('train','gpu')],
        ['neural-recall-cpu',()=>execute('recall','cpu')],['neural-recall-gpu',()=>execute('recall','gpu')],
        ['neural-start-cpu',()=>start('cpu')],['neural-start-gpu',()=>start('gpu')],['neural-pause',pause],['neural-weight-query',()=>queryWeight()]])$(id).addEventListener('click',safe(fn));
    $('neural-input').addEventListener('change',changedInput);$('neural-preview-start').addEventListener('change',show);
    $('neural-layer').addEventListener('change',safe(()=>setLayer(Number($('neural-layer').value))));fillPresets();show();
    for(const [id,action] of [['neural-save','save'],['neural-list','list'],['neural-load','load']])document.getElementById(id)?.addEventListener('click',safe(()=>persistence(action)));
    return {setVisible,invalidate,cancel,refreshBusy,status,api:{configureNeural:configure,trainNeural:engine=>execute('train',engine||'gpu'),
        recallNeural:engine=>execute('recall',engine||'gpu'),startNeural:start,pauseNeural:pause,cancelNeural:cancel,
        submitNeural:input=>enqueue(typeof input==='string'?N.parsePattern(input,model.neurons):N.parsePattern(N.formatPattern(input),model.neurons)),
        resetNeural:()=>configure(model.neurons),neuralStatus:status,
        neuralModel:()=>({schema:N.MODEL_SCHEMA,neurons:model.neurons,factorCount:model.factorCount,factors:Array.from(model.factors),states:Array.from(model.states)}),
        setNeuralLayer:setLayer,queryNeuralWeight:queryWeight,
        saveNeural:label=>persistence('save',label),listNeuralModels:()=>persistence('list'),loadNeural:id=>persistence('load',id)}};
}
