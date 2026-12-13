/* CPU categorical/text learning in the geometric model. Services repeat bounded
 * passes; working previews never replace the verified retained checkpoint. */
import * as L from './RelationCloudLanguage.js';
import * as C from './RelationCloudLearning.js';
import * as O from './RelationCloudOmni.js';
import * as Scene from './RelationCloudLanguageScene.js';
import {packModel,unpackModel} from './RelationCloudModelCodec.js';

const need=(value,code)=>{if(!value)throw new Error(code);};
const now=()=>performance.now();
const bytes=n=>n>=1048576?(n/1048576).toFixed(2)+' MiB':n>=1024?(n/1024).toFixed(1)+' KiB':n+' B';
const number=n=>Number.isFinite(n)?n.toFixed(4):'—';
const CHECKPOINT_ID='continuous-checkpoint',modelAddress=id=>typeof id==='string'&&(id===CHECKPOINT_ID||/^[a-f0-9]{64}$/.test(id));
const utf8=new TextEncoder();
const arrayBytes=value=>Object.values(value).reduce((sum,array)=>sum+(ArrayBuffer.isView(array)?array.byteLength:0),0)+(value.scene?Scene.sceneBytes(value.scene):0);
const serviceStop=reason=>({PAUSED:'PAUSAD',BUDGET:'KÖRBUDGET NÅDD',CHECKPOINT_LIMIT:'ÅTTA CHECKPOINTFILER SPARADE',
    PASS_LIMIT:'PASSGRÄNS NÅDD',NO_VALIDATION_GAIN:'TVÅ PASS UTAN FÖRBÄTTRING',STORE_FULL:'MODELLAGRET FULLT',
    PASS_BUDGET:'PASSET NÅDDE SIN DRIFTBUDGET',INVALID_TEXT:'TEXTEN BEHÖVER RÄTTAS',
    CHECKPOINT_TIMEOUT:'SVARSGRÄNS VID SPARNING',CANCELLED:'AVBRUTEN',HIDDEN:'VYN LÄMNAD',ERROR:'STOPPAD VID FEL'})[reason]||reason;

export function createLanguageWorkbench(hooks){
    // A cached page may momentarily load a newer module. Optional service
    // controls must not prevent the existing lab from opening in that case.
    const optionalDefaults={'lang-exercises':'','lang-service-start':'','lang-service-pause':'','lang-service-status':'',
        'lang-service-budget':'60','lang-service-add':'16','lang-curriculum':'text','lang-load-curriculum':'',
        'lang-prompt-label':'Textstart','lang-length-label':'Nya tecken',
        'omni-material':'','omni-add':'','omni-status':'','omni-model':''},optionalControls=new Map();
    const $=id=>{let el=document.getElementById(id);if(!el&&Object.hasOwn(optionalDefaults,id)){
        if(!optionalControls.has(id)){const fallback=document.createElement('span');fallback.value=optionalDefaults[id];optionalControls.set(id,fallback);}
        el=optionalControls.get(id);
    }need(el,'LANGUAGE_CONTROL_MISSING_'+id);return el;};
    const text=(id,value)=>{$(id).textContent=String(value);};
    let visible=false,running=false,generation=0,model=null,receipt=null,lastFile=null,preview=null,elapsedMs=0,service=null,serviceStorageAbort=null,storageReadAbort=null,serviceWaitWake=null;
    let omniSession=hooks.omni===true?O.initSession():null,omniPending=[],omniRevision=0,omniNotice='Ett gemensamt nät · lägg till material och starta.',omniResumed=false,omniResume=null,omniUncertain=false;
    const pendingBytes=()=>omniPending.reduce((sum,value)=>sum+utf8.encode(value).byteLength,0);
    const serviceClock=hooks.now??now;
    const serviceSetTimer=hooks.setTimer??((fn,ms)=>setTimeout(fn,ms)),serviceClearTimer=hooks.clearTimer??(id=>clearTimeout(id));
    const initial=L.builtinCorpus();
    $('lang-train-text').value=initial.train;$('lang-validation-text').value=initial.validation;$('lang-test-text').value=initial.test;
    function texts(options={}){return {train:options.train??$('lang-train-text').value,validation:options.validation??$('lang-validation-text').value,test:options.test??$('lang-test-text').value};}
    function dataset(options={},existing=model){
        if(omniSession)return O.prepareDataset(omniSession,{vocab:existing?.vocab??O.OMNI_VOCAB,context:existing?.context??O.CONTEXT,maxExamples:2048});
        const kind=options.curriculum??C.modeForModel(existing),params={context:options.context??existing?.context??4,
            ...(existing?{vocab:existing.vocab}:{}),maxExamples:2048};
        return kind==='text'?L.prepareDataset(texts(options),params):C.prepareDataset(texts(options),{...params,mode:kind});
    }
    const start=dataset({},null);model=L.createModel(start.vocab,{context:start.context,hidden:16,seed:20261204});
    function active(token){need(token===generation&&visible&&hooks.isActive(),'LANGUAGE_CANCELLED');}
    function idle(){need(!running&&!hooks.isBusy(),'LANGUAGE_WORK_ALREADY_RUNNING');}
    function modelCopy(){return L.cloneModel(model);}
    function capturedModel(original=model){
        if(omniSession&&original.scene)return L.cloneModel(original);
        const scene=hooks.captureScene?.();
        return scene?L.validateModel(Scene.installModelGeometry(original,scene)):L.cloneModel(original);
    }
    function prompt(){return $('lang-prompt').value;}
    function modelPrompt(candidate){
        if(omniSession){try{return O.encodeInput(prompt(),candidate);}
            catch{return new Uint16Array(candidate.context).fill(Math.max(0,candidate.vocab.indexOf(' ')));}}
        if(C.modeForModel(candidate)==='text')return prompt();
        try{return C.encodeInput(prompt(),candidate);}
        catch{
            // Editing an incomplete input must not break model restoration.
            // Explicit prediction still rejects malformed inputs normally.
            return C.encodeInput(Array.from({length:4},()=>candidate.vocab[2]),candidate);
        }
    }
    function taskPrompt(){
        if(omniSession)return '["x","0","1","1"]';
        try{const row=JSON.parse($('lang-train-text').value.split(/\r?\n/).find(s=>s.trim()));C.encodeInput(row.input,model);return JSON.stringify(row.input);}
        catch{return JSON.stringify(Array.from({length:4},()=>model.vocab[2]));}
    }
    function checkedPresent(candidate,sample=L.snapshot(candidate,modelPrompt(candidate))){
        L.validateModel(candidate);
        const observed=hooks.present(candidate,sample);
        need(observed?.positions instanceof Float32Array&&observed.positions.length===candidate.hidden*3,'LANGUAGE_WORLD_POSITIONS_MISSING');
        need(observed?.activations instanceof Float32Array&&observed.activations.length===candidate.hidden,'LANGUAGE_WORLD_ACTIVATIONS_MISSING');
        for(let i=0;i<observed.positions.length;i++)need(Number.isFinite(observed.positions[i])&&Math.abs(observed.positions[i]-candidate.positions[i])<=1e-6,'LANGUAGE_WORLD_POSITION_MISMATCH');
        for(let i=0;i<observed.activations.length;i++)need(Number.isFinite(observed.activations[i])&&Math.abs(observed.activations[i]-sample.activations[i])<=1e-4,'LANGUAGE_WORLD_ACTIVATION_MISMATCH');
        return {positions:observed.positions.slice(),activations:observed.activations.slice()};
    }
    function restoreView(){if(visible&&hooks.isActive()){try{preview=checkedPresent(model);}catch{hooks.clearView();}}else hooks.clearView();}
    function refreshBusy(){
        const blocked=running||hooks.isBusy();
        for(const id of ['lang-neurons','lang-build','lang-preset','lang-exercises','lang-curriculum','lang-load-curriculum','lang-service-start','lang-service-budget','lang-service-add','lang-train-text','lang-validation-text','lang-test-text','lang-updates','lang-rate','lang-budget','lang-auto-grow',
            'lang-train','lang-grow','lang-evaluate','lang-prompt','lang-length','lang-generate','lang-model-name','lang-save','lang-list','lang-saved','lang-load'])$(id).disabled=blocked;
        // A continuous service takes a fresh immutable corpus at a pass
        // boundary. Editing these two fields is also its useful-work wakeup.
        if(service?.running&&service.continuous)for(const id of ['lang-train-text','lang-validation-text'])$(id).disabled=false;
        if(C.modeForModel(model)!=='text'){$('lang-length').disabled=true;$('lang-preset').disabled=true;}
        const feedable=(!!omniSession||hooks.omni===true)&&(hooks.omni!==true||omniResumed)&&(!running&&!hooks.isBusy()||!!service?.running&&service.continuous&&!service.pauseRequested&&!service.stopReason);
        $('omni-material').disabled=!feedable;$('omni-add').disabled=!feedable||omniUncertain;
        $('lang-cancel').disabled=!running;
        $('lang-service-pause').disabled=!service?.running||service.pauseRequested;
    }
    function show(){
        text('lang-state',service?.running?(service.pauseRequested?'PAUSAR EFTER PASS · CPU':service.state==='WAITING'?'VÄNTAR · CPU':service.state==='EXPLORING'?'UTFORSKAR · CPU':'LÄR KONTINUERLIGT · CPU'):running?'BERÄKNAR · CPU':model.steps?'TRÄNAT · '+model.steps+' STEG':'OTRÄNAT');
        const size=arrayBytes(model),v=model.vocab.length,structured=!omniSession&&C.modeForModel(model)!=='text';
        if(omniSession||hooks.omni===true){
            text('omni-model',model.hidden+' neuroner · '+(model.hidden*(model.context+1)*v).toLocaleString('sv-SE')+' geometriskt härledda kopplingar'
                +' · '+model.steps+' behållna träningssteg · '+bytes(size)+' modell + '+bytes(omniSession?O.sessionBytes(omniSession):0)+' övningsminne'
                +(omniPending.length?' + '+bytes(pendingBytes())+' kö':''));
            text('omni-status',omniNotice+(omniPending.length?' · '+omniPending.length+' material väntar till nästa pass':''));
        }
        text('lang-prompt-label',omniSession?'Text eller kodad indata':structured?'Indata: JSON-lista med fyra symboler':'Textstart');
        text('lang-length-label',omniSession?'Svarlängd':structured?'Ett kategoriskt svar':'Nya tecken');
        text('lang-generate',omniSession?'PRÖVA':structured?'LÖS UPPGIFT':'GENERERA');
        $('lang-prompt').placeholder=structured?'["X","0","1","1"]':'Skriv en textstart';
        $('lang-prompt').setAttribute?.('aria-label',structured?'Fyra kategoriska indatasymboler som JSON-lista':'Textstart för språkmodellens generering');
        text('lang-metrics',model.hidden+' inre neuroner · '+model.context+(structured?' indatasymboler · ':' teckens kontext · ')+v+(structured?' kategoriska symboler':' tecken i alfabetet')
            +'\nModellarrayer '+bytes(size)+' · härledda vikter och vy tillkommer'
            +'\n'+model.steps+' inlärningssteg · CPU-motor'
            +(model.scene?'\nGemensamma nio-klotsgeometrin · fångst '+model.scene.time.toFixed(3)+' s · vikter och geometri sparas tillsammans':'')
            +(receipt?'\n'+receipt.operation+' · '+receipt.status+' · '+receipt.elapsedMs.toFixed(1)+' ms'
                +(receipt.beforeLoss!==undefined?'\nValideringsfel '+number(receipt.beforeLoss)+' → '+number(receipt.afterLoss):'')
                +(receipt.trainLoss!==undefined?'\nTräningsfel '+number(receipt.trainLoss):'')
                +(receipt.testLoss!==undefined?'\nSlutprov: fel '+number(receipt.testLoss)+' · rätt '+(receipt.testAccuracy*100).toFixed(1)+' %':'')
                +(receipt.growth?'\nTillväxt '+(receipt.growth.accepted?'BEHÅLLEN':'EJ VALD')+' · '+receipt.growth.reason
                    +'\nKontroll '+number(receipt.growth.controlLoss)+' · kandidat '+number(receipt.growth.candidateLoss):''):'')
            +(receipt?.workingBytes!==undefined?'\nRedovisade arbetsarrayer '+bytes(receipt.workingBytes)+' · modellkopior, text och JS tillkommer':'')
            +(lastFile?'\nSenaste modellfil '+bytes(lastFile.bytes)+(lastFile.matchesModel?' · aktuell':' · äldre checkpoint'):'')
            +'\nFilformatets tak 1 MiB. Träningsexempel och visning sparas inte i modellen.');
        text('lang-service-status',service?
            (service.running?(service.state==='WAITING'?'VÄNTAR':service.state==='EXPLORING'?'UTFORSKAR':'AKTIV'):serviceStop(service.stopReason)||'STOPPAD')+' · '+service.passes+' pass · '+service.acceptedPasses+' behållna · '+service.growths+' tillväxter'
            +'\nValideringsvinst '+number(service.validationDelta)+' · '+service.checkpoints+(service.continuous?' verifierade sparningar · en rullande checkpoint':'/8 verifierade filer')
            +'\n'+bytes(arrayBytes(model))+' modell · '+bytes(lastFile?.bytes??0)+' senaste fil · '+service.cpuMs.toFixed(1)+' ms CPU'
            +'\n'+service.attemptedUpdates+' utförda träningsuppdateringar · '+service.trainedExamples+' behandlade exempel'
            +'\n'+(service.elapsedMs/1000).toFixed(1)+(service.continuous?' s · tills paus':' / '+service.budgetSeconds+' s')+' · '+service.stage
            +(service.waitReason?'\n'+(service.waitReason==='NO_VALIDATION_GAIN'?'Två pass utan förbättring. Ändra tränings- eller valideringsexempel för att fortsätta.':service.waitReason==='INVALID_TEXT'?'Indata behöver rättas: '+service.inputError:serviceStop(service.waitReason))+'.':'')
            +(service.checkpointUncertain?'\nEn redan begärd fil kan ha sparats. Föregående bekräftade modell behålls; automatisk omprövning görs inte.':'')
            :'Väntar på start. 0 s fortsätter träna och utforska tills paus med en rullande checkpoint; varje pass är begränsat och högst 1 024 neuroner används.');
        refreshBusy();
    }
    function options(value={}){
        const updates=value.updates??Number($('lang-updates').value),seconds=value.budgetSeconds??Number($('lang-budget').value);
        need(Number.isInteger(updates)&&updates>=1&&updates<=2000,'LANGUAGE_UPDATES_INVALID');
        need(Number.isFinite(seconds)&&seconds>=1&&seconds<=30,'LANGUAGE_BUDGET_INVALID');
        const learningRate=value.learningRate??Number($('lang-rate').value);
        need(Number.isFinite(learningRate)&&learningRate>=.001&&learningRate<=1,'LANGUAGE_LEARNING_RATE_INVALID');
        return {updates,budgetMs:seconds*1000,sliceMs:4,learningRate};
    }
    function changedFile(){if(lastFile)lastFile={...lastFile,matchesModel:false};}
    function recordOperation(event){try{hooks.recordOperation?.(event);}catch{ /* Telemetry cannot undo a verified model commit. */ }}
    function selectHidden(value){
        if(!Array.from($('lang-neurons').children).some(option=>Number(option.value)===value)){
            const option=document.createElement('option');option.value=String(value);option.textContent=String(value);$('lang-neurons').appendChild(option);
        }
        $('lang-neurons').value=String(value);
    }
    function commit(candidate,sample){const observed=checkedPresent(candidate,sample);model=candidate;selectHidden(candidate.hidden);preview=observed;changedFile();}
    function progress(token,event){
        active(token);
        if(event?.model){preview=checkedPresent(event.model,event.sample??L.snapshot(event.model,modelPrompt(event.model)));}
        const updates=event?.updates??event?.step??event?.completed;
        text('lang-result','Probearbetar · CPU'+(Number.isFinite(updates)?' · '+updates+' steg':'')
            +(Number.isFinite(event?.loss)?' · träningsfel '+number(event.loss):''));
    }
    async function perform(operation,task){
        idle();need(visible&&hooks.isActive(),'LANGUAGE_VIEW_NOT_ACTIVE');
        const token=++generation,began=now();running=true;hooks.busy(true);hooks.continuous?.(true);show();let outcome;
        try{outcome=await task(token,began);active(token);}
        catch(error){restoreView();if(token!==generation||error.message==='LANGUAGE_CANCELLED')outcome={status:'CANCELLED'};
            else{
            hooks.notice?.(error.message||String(error));throw error;}
        }
        finally{elapsedMs=now()-began;running=false;hooks.busy(false);hooks.continuous?.(false);show();}
        return outcome&&typeof outcome==='object'&&'running' in outcome?{...outcome,...summary()}:outcome;
    }
    function resultLoss(value){return typeof value==='number'?value:value?.loss;}
    function growthReceipt(value){return {accepted:value.accepted,reason:value.reason||'Ingen förbättring',added:value.added||0,
        controlLoss:resultLoss(value.control?.validation??value.control),candidateLoss:resultLoss(value.candidate?.validation??value.candidate)};}
    async function configure(value={}){
        return perform('configure',async token=>{
            const hidden=value.hidden??Number($('lang-neurons').value),context=value.context??4;
            const kind=value.exerciseCorpus?'text':value.curriculum??$('lang-curriculum').value??'text';
            need(['text','relations','logic','mixed'].includes(kind),'LEARNING_CURRICULUM_INVALID');
            const replacing=value.curriculum!==undefined||kind!==C.modeForModel(model);
            const chosen=value.exerciseCorpus?L.swedishPracticeCorpus():replacing?{...(kind==='text'?L.builtinCorpus():C.curriculum(kind)),...value}:value;
            const previousSession=omniSession;omniSession=null;let ds;
            try{ds=dataset({...chosen,context,curriculum:kind},null);}catch(error){omniSession=previousSession;throw error;}
            let candidate;
            try{candidate=capturedModel(L.createModel(ds.vocab,{hidden,context,seed:value.seed??20261204}));active(token);commit(candidate);}
            catch(error){omniSession=previousSession;throw error;}
            receipt=null;
            omniPending=[];omniResumed=true;
            selectHidden(candidate.hidden);$('lang-output').value='';
            if(chosen.train!==undefined)$('lang-train-text').value=chosen.train;if(chosen.validation!==undefined)$('lang-validation-text').value=chosen.validation;if(chosen.test!==undefined)$('lang-test-text').value=chosen.test;
            service=null;$('lang-curriculum').value=kind;
            if(kind!=='text'){$('lang-prompt').value=taskPrompt();restoreView();}
            text('lang-result',kind==='text'?'Nytt språknät byggt · fast textkontext, '+candidate.hidden+' inre neuroner.'
                :C.curriculumInfo(kind).name+' laddat · '+candidate.hidden+' inre neuroner. '+C.curriculumInfo(kind).description);return summary();
        });
    }
    async function train(value={}){
        return perform('train',async(token,began)=>{
            const ds=dataset(value),opts=options(value),result=await L.trainAsync(capturedModel(),ds,{...opts,isCancelled:()=>token!==generation||!visible||!hooks.isActive(),onProgress:e=>progress(token,e)});active(token);
            let candidate=result.model,grown=null;
            const automatic=value.autoGrow??$('lang-auto-grow').checked,remaining=opts.budgetMs-(now()-began);
            if(automatic&&candidate.hidden<L.MAX_HIDDEN&&remaining>=1000){
                grown=await L.growCandidateAsync(candidate,ds,{...opts,add:16,updates:Math.min(opts.updates,500),learningRate:Math.min(opts.learningRate,.25),budgetMs:remaining,
                    isCancelled:()=>token!==generation||!visible||!hooks.isActive(),onProgress:e=>progress(token,e)});active(token);candidate=grown.model;
            }
            const scores=grown?grown.selectedMetrics:result.after;
            commit(candidate);receipt={operation:'TRÄNING',status:grown?.status==='BUDGET'?'BUDGET':result.status,elapsedMs:now()-began,
                beforeLoss:resultLoss(result.before?.validation),afterLoss:resultLoss(scores?.validation),trainLoss:resultLoss(scores?.train),
                updates:result.updates,workingBytes:Math.max(result.workingBytes??0,grown?.workingBytes??0),growth:grown?growthReceipt(grown):null};
            text('lang-result','Tränat från exempel · '+result.updates+' steg'+(grown?' · tillväxt '+(grown.accepted?'behållen':'ej vald'):'')
                +(receipt.status==='BUDGET'?' · driftbudgeten nådd. Ofullständiga felmått visas inte.':'.'));
            if(Number.isFinite(result.cpuMs))recordOperation({kind:'language-train',cpuMs:result.cpuMs+(grown?.cpuMs??0),units:(result.trainedExamples??result.updates)+(grown?.trainedExamples??0),errors:0});return summary();
        });
    }
    async function grow(value={}){
        return perform('grow',async(token,began)=>{
            const ds=dataset(value),opts=options(value),result=await L.growCandidateAsync(capturedModel(),ds,{...opts,updates:Math.min(opts.updates,500),learningRate:Math.min(opts.learningRate,.25),add:value.add??16,
                isCancelled:()=>token!==generation||!visible||!hooks.isActive(),onProgress:e=>progress(token,e)});active(token);commit(result.model);
            receipt={operation:'TILLVÄXTPROV',status:result.status,elapsedMs:now()-began,workingBytes:result.workingBytes,growth:growthReceipt(result)};
            text('lang-result',result.accepted?'Tillväxt behållen efter jämförelse mot lika tränad kontroll.':'Större nät ej valt · '+(result.reason||'valideringen förbättrades inte')+'.');
            if(Number.isFinite(result.cpuMs))recordOperation({kind:'language-growth',cpuMs:result.cpuMs,units:result.updates??0,errors:0});return summary();
        });
    }
    function serviceOptions(value){
        const budgetSeconds=value.budgetSeconds??Number($('lang-service-budget').value),maxPasses=value.maxPasses??64;
        const updates=value.updates??200,add=value.add??Number($('lang-service-add').value),minDelta=value.minDelta??.0005;
        const learningRate=value.learningRate??Math.min(Number($('lang-rate').value),.25);
        need(Number.isFinite(budgetSeconds)&&budgetSeconds>=0&&budgetSeconds<=600,'LANGUAGE_SERVICE_BUDGET_INVALID');
        need(Number.isInteger(maxPasses)&&maxPasses>=1&&maxPasses<=64,'LANGUAGE_SERVICE_PASSES_INVALID');
        need(Number.isInteger(updates)&&updates>=1&&updates<=200,'LANGUAGE_SERVICE_UPDATES_INVALID');
        need(Number.isInteger(add)&&add>=1&&add<=64,'LANGUAGE_GROWTH_SIZE_INVALID');
        need(Number.isFinite(minDelta)&&minDelta>=0&&minDelta<=1,'LANGUAGE_GROWTH_DELTA_INVALID');
        need(Number.isFinite(learningRate)&&learningRate>=.001&&learningRate<=1,'LANGUAGE_LEARNING_RATE_INVALID');
        return {budgetSeconds,continuous:budgetSeconds===0,maxPasses,updates,add,minDelta,learningRate};
    }
    function serviceStorage(action,payload,token,deadline){
        // A missing native reply must not retain busy forever. Cancellation
        // releases the UI immediately; the one already admitted atomic write
        // may still finish, so it is never automatically retried.
        const remaining=deadline-serviceClock();need(remaining>0,'LANGUAGE_SERVICE_CHECKPOINT_TIMEOUT');
        return new Promise((resolve,reject)=>{
            let settled=false,timer;
            const finish=(error,result)=>{if(settled)return;settled=true;serviceClearTimer(timer);
                if(serviceStorageAbort===abort)serviceStorageAbort=null;
                if(error)reject(error);else resolve(result);};
            const uncertain=()=>{if(service)service.checkpointUncertain=true;if(omniSession)omniUncertain=true;};
            const abort=()=>{uncertain();finish(new Error('LANGUAGE_CANCELLED'));};
            serviceStorageAbort=abort;
            timer=serviceSetTimer(()=>{uncertain();finish(new Error('LANGUAGE_SERVICE_CHECKPOINT_TIMEOUT'));},remaining);
            Promise.resolve().then(()=>{active(token);return hooks.storage(action,payload);}).then(result=>{
                if(settled)return;
                if(serviceClock()>=deadline){uncertain();finish(new Error('LANGUAGE_SERVICE_CHECKPOINT_TIMEOUT'));}
                else finish(null,result);
            },error=>finish(error));
        });
    }
    function serviceWaitTick(delay=1000){
        return new Promise(resolve=>{
            let timer;
            const wake=()=>{serviceClearTimer(timer);if(serviceWaitWake===wake)serviceWaitWake=null;resolve();};
            serviceWaitWake=wake;timer=serviceSetTimer(wake,delay);
        });
    }
    async function checkpointService(candidate,token,deadline){
        // Verify exactly the parameters about to be retained. No corpus, scene,
        // derived dense matrix or unbounded history enters this compact file.
        need(arrayBytes(candidate)<1048576,'LANGUAGE_SERVICE_MODEL_LIMIT');checkedPresent(candidate);
        const label=($('lang-model-name').value||'Svenska övningar').slice(0,48)+' · pass '+service.passes;
        const packed=await packModel(candidate,{label,...(omniSession?{learningState:omniSession}:{})});active(token);
        need(packed.byteLength<=1048576,'LANGUAGE_SERVICE_FILE_LIMIT');
        const rolling=service.continuous||!!omniSession;
        const result=await serviceStorage(rolling?'model-checkpoint':'model-save',JSON.stringify({file:packed.base64}),token,deadline);active(token);
        if(result?.status==='FULL'||result?.error==='MODEL_STORE_FULL'||result?.error==='MODEL_STORAGE_FULL')return false;
        need(result?.status==='PASS',result?.error||'LANGUAGE_MODEL_STORAGE_FAILED');
        need((rolling?result.id===CHECKPOINT_ID&&result.contentId===packed.id&&result.checkpoint===true:result.id===packed.id)
            &&result.bytes===packed.byteLength&&result.kind==='language','LANGUAGE_MODEL_SAVE_UNVERIFIED');
        commit(candidate);lastFile={id:result.id,label:result.label,bytes:result.bytes,modelBytes:result.modelBytes,matchesModel:true,
            ...(rolling?{contentId:result.contentId,checkpoint:true}:{})};
        service.checkpoints++;service.lastCheckpointBytes=result.bytes;
        if(omniSession)lastFile.learningState=true;
        text('lang-storage','Verifierad automatisk checkpoint · '+bytes(result.bytes)+' · '+service.checkpoints+(service.continuous?' sparningar i en rullande fil.':'/8 denna körning.'));return true;
    }
    function omniCandidate(session,original=model){
        const held=original.scene?L.cloneModel(original):capturedModel(original);
        const symbols=O.requiredSymbols(session,{vocab:held.vocab});
        const candidate=symbols.length?L.extendVocabulary(held,symbols):held;
        const ds=O.prepareDataset(session,{vocab:candidate.vocab,context:candidate.context,maxExamples:2048});
        need(!(ds.stats?.unknownTargets>0),'OMNI_TARGETS_UNREPRESENTABLE');
        return candidate;
    }
    async function persistOmni(candidate,session,token){
        need(!omniUncertain,'OMNI_SAVE_UNCERTAIN_RELOAD_REQUIRED');
        checkedPresent(candidate);active(token);
        const packed=await packModel(candidate,{label:'OMNI · '+candidate.hidden+' neuroner · '+candidate.steps+' steg',learningState:session});active(token);
        const result=await serviceStorage('model-checkpoint',JSON.stringify({file:packed.base64}),token,serviceClock()+30000);active(token);
        need(result?.status==='PASS',result?.error||'OMNI_CHECKPOINT_FAILED');
        need(result.id===CHECKPOINT_ID&&result.contentId===packed.id&&result.checkpoint===true
            &&result.bytes===packed.byteLength&&result.kind==='language','LANGUAGE_MODEL_SAVE_UNVERIFIED');
        return {id:result.id,contentId:result.contentId,checkpoint:true,label:result.label,bytes:result.bytes,
            modelBytes:result.modelBytes,matchesModel:true,learningState:true};
    }
    async function applyOmniPending(token){
        if(!omniPending.length)return false;
        const count=omniPending.length,batch=omniPending.slice(0,count);let next=O.cloneSession(omniSession);
        for(const value of batch)next=O.addMaterial(next,value,{vocab:model.vocab}).session;
        const candidate=omniCandidate(next),file=await persistOmni(candidate,next,token);active(token);
        const previous=omniSession;omniSession=next;
        try{commit(candidate);}catch(error){omniSession=previous;throw error;}
        lastFile=file;omniPending.splice(0,count);omniRevision++;
        if($('omni-material').value===batch.at(-1))$('omni-material').value='';
        omniNotice='Material sparat i samma modell · revision '+omniSession.revision+'.';show();return true;
    }
    async function addOmniMaterial(value=$('omni-material').value){
        if(hooks.omni===true&&(!omniResumed||!omniSession)){await prepareOmni();need(omniResumed,'LANGUAGE_CANCELLED');}
        need(visible&&hooks.isActive(),'LANGUAGE_VIEW_NOT_ACTIVE');need(!omniUncertain,'OMNI_SAVE_UNCERTAIN_RELOAD_REQUIRED');
        need(!!omniSession,'OMNI_MODEL_NOT_ACTIVE');
        // Validate the complete bounded proposal before accepting a queue item.
        const pendingCount=omniPending.length;let next=O.cloneSession(omniSession);
        for(const pending of omniPending)next=O.addMaterial(next,pending,{vocab:model.vocab}).session;
        const proposal=O.addMaterial(next,value,{vocab:model.vocab});omniCandidate(proposal.session);
        if(service?.running&&service.continuous&&!service.pauseRequested&&!service.stopReason){
            need(omniPending.length<16,'OMNI_QUEUE_FULL');omniPending.push(String(value));
            omniNotice='Material köat · sparas efter pågående pass. Texten är kvar tills sparningen bekräftats.';show();serviceWaitWake?.();
            return {status:'QUEUED',pending:omniPending.length,admission:proposal.admission};
        }
        return perform('material',async token=>{
            const candidate=omniCandidate(proposal.session),file=await persistOmni(candidate,proposal.session,token);active(token);
            const previous=omniSession;omniSession=proposal.session;
            try{commit(candidate);}catch(error){omniSession=previous;throw error;}
            lastFile=file;omniPending.splice(0,pendingCount);omniRevision++;
            $('omni-material').value='';omniNotice='Material sparat · nätets tidigare parametrar är kvar.';show();
            return {...summary(),status:'PASS',admission:proposal.admission};
        });
    }
    async function resumeOmni(){
        if(hooks.omni!==true||omniResumed)return summary();if(omniResume)return omniResume;
        omniResume=(async()=>{
            omniNotice='Läser sparat tillstånd…';show();
            const stored=await list();
            if(stored.status==='CANCELLED')return summary();
            need(visible&&hooks.isActive(),'LANGUAGE_CANCELLED');
            const current=stored.entries.find(entry=>entry.id===CHECKPOINT_ID);
            need(!current||current.kind==='language','OMNI_UNSUPPORTED_CHECKPOINT_PRESERVED');
            if(current){
                if(!omniSession)omniSession=O.initSession();
                const loaded=await load(CHECKPOINT_ID,{asOmni:true});if(loaded.status==='CANCELLED')return summary();
                need(loaded.status==='PASS'&&visible&&hooks.isActive(),'LANGUAGE_CANCELLED');
                omniNotice='Fortsätter från den sparade modellen.';
            }else omniNotice='Gemensamt grundnät redo · starta för att lära.';
            omniResumed=true;show();return summary();
        })();
        try{return await omniResume;}finally{omniResume=null;}
    }
    async function prepareOmni(){
        if(hooks.omni!==true)return summary();await resumeOmni();need(omniResumed,'LANGUAGE_CANCELLED');
        return perform('prepare',async token=>{
            if(!omniSession)omniSession=O.initSession();
            const candidate=omniCandidate(omniSession);
            const expanded=candidate.vocab.length!==model.vocab.length;
            if(expanded||!lastFile?.learningState||lastFile.id!==CHECKPOINT_ID||!lastFile.matchesModel){
                const file=await persistOmni(candidate,omniSession,token);active(token);commit(candidate);lastFile=file;
            }
            return summary();
        });
    }
    async function startService(value={}){
        return perform('service',async token=>{
            const opts=serviceOptions(value);need(typeof hooks.storage==='function','LANGUAGE_MODEL_STORAGE_UNAVAILABLE');
            const inputPair=()=>({train:$('lang-train-text').value,validation:$('lang-validation-text').value});
            let watched=inputPair(),source={train:value.train??watched.train,validation:value.validation??watched.validation};
            const practice=L.swedishPracticeCorpus(),kind=omniSession?'omni':C.modeForModel(model),sourceLabel=kind==='omni'?'Gemensamt material':kind==='text'?'textfälten':C.curriculumInfo(kind).name;
            // Each corpus revision is immutable while its pass runs. Only
            // matching explicit practice material opts into the curriculum.
            // Test never enters training, growth selection or wakeup checks.
            let staged=kind==='text'&&source.train===practice.train&&source.validation===practice.validation;
            dataset({...source,test:''});
            // One immutable shared frame for this complete service run. The
            // visible clock may advance, but comparisons never mix epochs.
            let retained=capturedModel(),motionStarted=false,explorationRng=retained.rng>>>0;
            const began=serviceClock(),deadline=opts.continuous?Infinity:began+opts.budgetSeconds*1000;
            service={running:true,pauseRequested:false,passes:0,acceptedPasses:0,growths:0,stalls:0,checkpoints:0,
                continuous:opts.continuous,state:'TRAINING',waitReason:'',inputError:'',sourceRevisions:0,epochPasses:0,
                budgetSeconds:opts.budgetSeconds,maxPasses:opts.continuous?null:opts.maxPasses,updatesPerPass:opts.updates,
                passBudgetMs:30000,checkpointStorage:opts.continuous?'rolling':'retained',checkpointFileLimit:opts.continuous?1:8,
                stopReason:'',stage:staged?practice.stages[0].name:sourceLabel,validationDelta:0,lastValidationDelta:0,
                initialValidationLoss:null,validationLoss:null,cpuMs:0,elapsedMs:0,workingBytes:0,lastCheckpointBytes:0,checkpointUncertain:false,
                attemptedUpdates:0,trainedExamples:0,explorationAttempts:0,explorationRng,trialRng:explorationRng,trialLearningRate:opts.learningRate};show();
            const renewSource=()=>{
                if(omniSession)return 'unchanged';
                const next=inputPair();
                if(next.train===watched.train&&next.validation===watched.validation)return 'unchanged';
                watched=next;
                try{dataset({...next,test:''});}
                catch(error){service.inputError=error.message||String(error);service.waitReason='INVALID_TEXT';show();return 'invalid';}
                source=next;staged=kind==='text'&&source.train===practice.train&&source.validation===practice.validation;
                service.sourceRevisions++;service.epochPasses=0;service.stalls=0;service.inputError='';
                // Losses from different validation texts cannot be added or
                // compared. Retain the learned parameters, start fresh metrics.
                service.initialValidationLoss=service.validationLoss=null;service.validationDelta=service.lastValidationDelta=0;
                service.stage=staged?practice.stages[0].name:sourceLabel;return 'valid';
            };
            const waitForSource=async reason=>{
                service.state='WAITING';service.waitReason=reason;restoreView();hooks.continuous?.(false);
                text('lang-result',reason==='NO_VALIDATION_GAIN'?'Väntar på ändrade tränings- eller valideringsexempel efter två pass utan förbättring.'
                    :'Inlärningen väntar · '+serviceStop(reason)+'.');show();
                for(;;){
                    active(token);service.elapsedMs=Math.max(0,serviceClock()-began);
                    if(service.pauseRequested){service.stopReason='PAUSED';return false;}
                    const revision=renewSource();
                    // An uncertain admitted write is never retried, even when
                    // new text arrives. Pause/cancel closes that service.
                    if(revision==='valid'&&!service.checkpointUncertain){
                        service.state='TRAINING';service.waitReason='';hooks.continuous?.(true);show();return true;
                    }
                    await serviceWaitTick();
                }
            };
            try{
                // The service owns carrier motion independently of its
                // training passes. WAITING may stop active-work telemetry,
                // but must not end the admitted service's geometry clock.
                // Capture above remains the immutable training frame.
                active(token);
                if(typeof hooks.serviceMotion==='function'){
                    motionStarted=true;
                    hooks.serviceMotion('start',{budgetSeconds:opts.budgetSeconds});
                    active(token);
                }
                while(opts.continuous||service.passes<opts.maxPasses){
                    active(token);service.elapsedMs=Math.max(0,serviceClock()-began);
                    if(omniSession&&omniPending.length){
                        await applyOmniPending(token);retained=model;explorationRng=model.rng>>>0;
                        service.sourceRevisions++;service.stalls=0;service.initialValidationLoss=service.validationLoss=null;
                        service.validationDelta=service.lastValidationDelta=0;
                    }
                    if(service.pauseRequested){if(omniSession&&omniPending.length)await applyOmniPending(token);service.stopReason='PAUSED';break;}
                    if(serviceClock()>=deadline){service.stopReason='BUDGET';break;}
                    if(!opts.continuous&&service.checkpoints>=8){service.stopReason='CHECKPOINT_LIMIT';break;}
                    if(opts.continuous&&renewSource()==='invalid'){
                        if(!await waitForSource('INVALID_TEXT'))break;continue;
                    }
                    const stageIndex=Math.min(Math.floor(service.epochPasses/2),practice.stages.length-1);
                    const train=staged?practice.stages.slice(0,stageIndex+1).map(s=>s.train).join('\n'):source.train;
                    service.stage=staged?practice.stages[stageIndex].name:sourceLabel;
                    const ds=dataset({train,validation:source.validation,test:''}),remaining=opts.continuous?30000:deadline-serviceClock();
                    if(remaining<1){service.stopReason='BUDGET';break;}
                    // Rejected trials never replace the verified best model.
                    // Keep one bounded RNG cursor so subsequent attempts use
                    // different minibatches even when validation rejects them.
                    const exploring=opts.continuous&&service.stalls>=2;
                    const trial=opts.continuous?L.cloneModel(retained):retained;
                    if(opts.continuous)trial.rng=explorationRng;
                    const scale=exploring?[1,.5,.25,1.5][service.explorationAttempts%4]:1;
                    const trialRate=Math.max(.001,Math.min(1,opts.learningRate*scale));
                    service.state=exploring?'EXPLORING':'TRAINING';
                    service.trialRng=trial.rng;service.trialLearningRate=trialRate;
                    if(exploring)service.explorationAttempts++;
                    const common={updates:opts.updates,learningRate:trialRate,budgetMs:Math.min(30000,remaining),sliceMs:4,
                        isCancelled:()=>token!==generation||!visible||!hooks.isActive(),onProgress:e=>progress(token,e)};
                    const capacity=retained.scene?Scene.captureOperands(retained.scene,retained).capacity:L.MAX_HIDDEN;
                    // Alternate a direct SGD attempt with growth exploration
                    // after stagnation; both are bounded, real gradient work.
                    const tryGrowth=retained.hidden<capacity&&(!exploring||service.explorationAttempts%2===0);
                    const result=tryGrowth?
                        await L.growCandidateAsync(trial,ds,{...common,add:opts.add,minDelta:opts.minDelta}):await L.trainAsync(trial,ds,common);
                    active(token);service.cpuMs+=result.cpuMs??0;service.workingBytes=Math.max(service.workingBytes,result.workingBytes??0);
                    service.attemptedUpdates+=result.updates??0;service.trainedExamples+=result.trainedExamples??0;
                    service.passes++;service.epochPasses++;service.elapsedMs=Math.max(0,serviceClock()-began);
                    if(opts.continuous){
                        explorationRng=(Math.imul(explorationRng,1664525)+1013904223)>>>0;
                        service.explorationRng=explorationRng;
                    }
                    recordOperation({kind:'language-service',cpuMs:result.cpuMs??0,units:result.trainedExamples??0,errors:0});
                    const before=resultLoss(result.before?.validation??result.before),after=resultLoss(result.selectedMetrics?.validation??result.after?.validation);
                    // A partial score is never a measured improvement. Keep the
                    // old checkpoint if the full comparison did not finish.
                    if(result.status!=='PASS'||!Number.isFinite(before)||!Number.isFinite(after)){
                        restoreView();
                        if(opts.continuous){
                            service.stalls++;service.state='EXPLORING';
                            text('lang-result','Passet nådde sin arbetsbudget. Fortsätter med ett nytt begränsat försök.');show();
                            if(service.pauseRequested){if(omniSession&&omniPending.length)await applyOmniPending(token);service.stopReason='PAUSED';break;}
                            await serviceWaitTick(0);continue;
                        }
                        service.stopReason='BUDGET';break;
                    }
                    if(service.initialValidationLoss===null)service.initialValidationLoss=before;
                    const gain=before-after;service.lastValidationDelta=gain;
                    if(gain>opts.minDelta){
                        if(serviceClock()>=deadline){service.stopReason='BUDGET';restoreView();break;}
                        const checkpointDeadline=opts.continuous?serviceClock()+30000:deadline;
                        if(!await checkpointService(result.model,token,checkpointDeadline)){
                            restoreView();
                            if(opts.continuous){if(!await waitForSource('STORE_FULL'))break;continue;}
                            service.stopReason='STORE_FULL';break;
                        }
                        retained=model;
                        if(opts.continuous){explorationRng=retained.rng>>>0;service.explorationRng=explorationRng;}
                        active(token);service.acceptedPasses++;service.growths+=Number(!!result.accepted);service.stalls=0;
                        service.validationLoss=after;service.validationDelta=service.initialValidationLoss-after;
                    }else{service.stalls++;restoreView();if(service.validationLoss===null)service.validationLoss=before;}
                    receipt={operation:'KONTINUERLIG INLÄRNING',status:'PASS',elapsedMs:service.elapsedMs,
                        beforeLoss:service.initialValidationLoss,afterLoss:service.validationLoss,workingBytes:service.workingBytes,
                        updates:model.steps,cpuMs:service.cpuMs,acceptedPasses:service.acceptedPasses};
                    text('lang-result','Pass '+service.passes+' · '+(gain>opts.minDelta?'förbättring sparad':'ingen användbar förbättring')
                        +' · '+model.hidden+' neuroner · '+model.steps+' träningssteg.');show();
                    if(service.pauseRequested){if(omniSession&&omniPending.length)await applyOmniPending(token);service.stopReason='PAUSED';break;}
                    if(service.stalls>=2){
                        if(opts.continuous){service.state='EXPLORING';show();}
                        else{service.stopReason='NO_VALIDATION_GAIN';break;}
                    }
                    // Also yield between tiny complete passes; long runs must
                    // leave the pause/input events a turn even below sliceMs.
                    if(opts.continuous)await serviceWaitTick(0);
                }
                if(!service.stopReason)service.stopReason='PASS_LIMIT';
                return summary();
            }catch(error){
                if(error.message==='LANGUAGE_SERVICE_CHECKPOINT_TIMEOUT'){
                    if(opts.continuous){await waitForSource('CHECKPOINT_TIMEOUT');return summary();}
                    service.stopReason='CHECKPOINT_TIMEOUT';restoreView();return summary();
                }
                if(error.message==='LANGUAGE_CANCELLED'&&!service.stopReason)service.stopReason='CANCELLED';
                throw error;
            }finally{
                service.running=false;service.state='STOPPED';service.waitReason='';serviceWaitWake?.();service.elapsedMs=Math.max(0,serviceClock()-began);
                if(!service.stopReason)service.stopReason=token!==generation||!visible||!hooks.isActive()?'CANCELLED':'ERROR';
                if(receipt?.operation==='KONTINUERLIG INLÄRNING')receipt.status=service.stopReason;
                if(motionStarted)hooks.serviceMotion('stop');
                text('lang-result','Inlärningen stoppad · '+serviceStop(service.stopReason)+' · '+service.acceptedPasses+' förbättrade pass sparade.');show();
            }
        });
    }
    function pauseService(){
        if(service?.running){service.pauseRequested=true;serviceWaitWake?.();text('lang-result','Paus begärd. Det antagna passet avslutas och en förbättring sparas.');show();}
        return summary();
    }
    async function evaluate(value={}){
        return perform('evaluate',async(token,began)=>{
            const ds=dataset(value),opts=options(value);need(ds.test,'LANGUAGE_TEST_TEXT_REQUIRED');
            const candidate=modelCopy(),result=await L.evaluateAsync(candidate,ds.test,{budgetMs:opts.budgetMs,sliceMs:4,
                isCancelled:()=>token!==generation||!visible||!hooks.isActive()});active(token);
            const complete=result.status==='PASS';
            receipt={operation:'SLUTPROV',status:result.status,elapsedMs:now()-began,
                ...(complete?{testLoss:result.loss,testAccuracy:result.accuracy}:{}),completedExamples:result.completedExamples??result.examples};
            text('lang-result',complete?'Separat slutprov mätt · '+result.examples+' exempel · inga vikter ändrade.'
                :'Slutprovet nådde driftbudgeten. Inga fullständiga slutprovsmått redovisas; modellens vikter är oförändrade.');return {...result};
        });
    }
    async function predict(input=prompt()){
        return perform('predict',async(token,began)=>{
            const candidate=modelCopy(),indices=omniSession?O.encodeInput(input,candidate):C.encodeInput(input,candidate),observed=L.forward(candidate,indices);active(token);
            preview=checkedPresent(candidate,L.snapshot(candidate,indices));
            const answer=observed.next,confidence=observed.probabilities[candidate.vocab.indexOf(answer)],tokens=Array.from(indices,i=>candidate.vocab[i]);
            receipt={operation:'UPPGIFT',status:'PASS',elapsedMs:now()-began,answer,confidence};
            $('lang-output').value=JSON.stringify({input:tokens,target:answer,confidence});
            text('lang-result','Modellsvar: '+answer+' · sannolikhet '+(confidence*100).toFixed(1)+' %.');
            recordOperation({kind:'language-predict',cpuMs:now()-began,units:1,errors:0});
            return {...summary(),status:'PASS',input:tokens,answer,confidence};
        });
    }
    async function generate(value={}){
        if(omniSession&&typeof (value.input??value.prompt??prompt())!=='string')return predict(value.input??value.prompt??prompt());
        if(omniSession&&/^\s*[\[{]/.test(value.prompt??prompt()))return predict(value.prompt??prompt());
        if(!omniSession&&C.modeForModel(model)!=='text')return predict(value.input??value.prompt??prompt());
        return perform('generate',async(token,began)=>{
            const length=value.length??Number($('lang-length').value),input=value.prompt??prompt();
            need(Number.isInteger(length)&&length>=1&&length<=256,'LANGUAGE_GENERATION_LENGTH_INVALID');
            const generationInput=omniSession?Array.from(O.encodeInput(input,model),index=>model.vocab[index]).join(''):input;
            const result=await L.generateAsync(capturedModel(),generationInput,{length,budgetMs:options(value).budgetMs,
                ...(value.temperature===undefined?{}:{temperature:value.temperature}),...(value.seed===undefined?{}:{seed:value.seed}),
                isCancelled:()=>token!==generation||!visible||!hooks.isActive(),onProgress:e=>progress(token,e)});active(token);
            commit(result.model,result.lastSample);if(omniSession)result.text=String(input)+result.generated;$('lang-output').value=result.text;
            receipt={operation:'GENERERING',status:result.status,elapsedMs:now()-began,generatedTokens:result.generatedTokens};
            text('lang-result','Genererat '+result.generatedTokens+' nya tecken från nätets aktuella sannolikheter.');
            if(Number.isFinite(result.cpuMs))recordOperation({kind:'language-generate',cpuMs:result.cpuMs,units:result.generatedTokens,errors:0});return {...summary(),text:result.text,generated:result.generated};
        });
    }
    async function storageCall(action,payload=''){
        need(typeof hooks.storage==='function','LANGUAGE_MODEL_STORAGE_UNAVAILABLE');
        const observed=generation;
        const value=await new Promise((resolve,reject)=>{
            let settled=false,timer;
            const finish=(error,result)=>{if(settled)return;settled=true;serviceClearTimer(timer);
                if(storageReadAbort===abort)storageReadAbort=null;if(error)reject(error);else resolve(result);};
            const abort=()=>{if(action==='model-save'&&omniSession)omniUncertain=true;finish(new Error('LANGUAGE_CANCELLED'));};
            storageReadAbort=abort;
            timer=serviceSetTimer(()=>{if(action==='model-save'&&omniSession)omniUncertain=true;
                finish(new Error('LANGUAGE_MODEL_STORAGE_TIMEOUT'));},30000);
            Promise.resolve().then(()=>{active(observed);return hooks.storage(action,payload);}).then(
                result=>{if(observed!==generation)finish(new Error('LANGUAGE_CANCELLED'));else finish(null,result);},error=>finish(error));
        });
        need(value?.status==='PASS',value?.error||'LANGUAGE_MODEL_STORAGE_FAILED');return value;
    }
    async function save(label=$('lang-model-name').value){
        return perform('save',async token=>{
            const packed=await packModel(modelCopy(),{label,...(omniSession?{learningState:omniSession}:{})});active(token);
            const result=await storageCall('model-save',JSON.stringify({file:packed.base64}));active(token);
            need(result.id===packed.id&&result.bytes===packed.byteLength&&result.kind==='language','LANGUAGE_MODEL_SAVE_UNVERIFIED');
            lastFile={id:result.id,label:result.label,bytes:result.bytes,modelBytes:result.modelBytes,matchesModel:true};
            text('lang-storage','Sparad modellfil · '+bytes(result.bytes)+' · exakta parametrar och slumpgeneratorns tillstånd.');return result;
        });
    }
    async function list(){
        return perform('list',async token=>{
            const result=await storageCall('model-list');active(token);need(Array.isArray(result.entries)&&result.entries.length<=32,'LANGUAGE_MODEL_LIST_INVALID');
            const rows=[];for(const item of result.entries){if(item.kind!=='language')continue;
                need(modelAddress(item.id)&&(item.id!==CHECKPOINT_ID||item.checkpoint===true&&/^[a-f0-9]{64}$/.test(item.contentId))
                    &&typeof item.label==='string'&&Number.isInteger(item.bytes)&&item.bytes>0&&item.bytes<=1048576,'LANGUAGE_MODEL_LIST_INVALID');
                const option=document.createElement('option');option.value=item.id;option.textContent=(item.label||'Språknät')+' · '+bytes(item.bytes);rows.push(option);
            }
            if(!rows.length){const option=document.createElement('option');option.value='';option.textContent='Inga sparade språknät';rows.push(option);}
            $('lang-saved').replaceChildren(...rows);text('lang-storage','Modellager '+bytes(result.storageBytes)+' · '+result.entries.filter(v=>v.kind==='language').length+' språknät.');return result;
        });
    }
    async function load(id=$('lang-saved').value,{asOmni=false}={}){
        return perform('load',async token=>{
            need(modelAddress(id),'LANGUAGE_MODEL_SELECTION_INVALID');
            const response=await storageCall('model-load',id);active(token);const unpacked=await unpackModel(response.file);active(token);
            need(unpacked.kind==='language'&&unpacked.id===(id===CHECKPOINT_ID?response.contentId:id)
                &&(id!==CHECKPOINT_ID||response.checkpoint===true)&&response.id===id&&response.bytes===unpacked.byteLength,'LANGUAGE_MODEL_LOAD_UNVERIFIED');
            const previousScene=hooks.captureScene?.(),previousKind=C.modeForModel(model),previousSession=omniSession;
            const restoredSession=unpacked.learningState?O.cloneSession(unpacked.learningState):asOmni?O.initSession():null;
            omniSession=restoredSession;
            try{if(unpacked.model.scene)hooks.restoreScene?.(Scene.cloneScene(unpacked.model.scene));commit(unpacked.model.scene?unpacked.model:capturedModel(unpacked.model));}
            catch(error){omniSession=previousSession;if(previousScene)hooks.restoreScene?.(previousScene);throw error;}
            omniPending=[];omniUncertain=false;omniRevision++;
            omniResumed=true;
            receipt=null;service=null;lastFile={id,label:unpacked.label,bytes:unpacked.byteLength,modelBytes:unpacked.modelBytes,
                matchesModel:!!unpacked.model.scene||typeof hooks.captureScene!=='function',learningState:!!unpacked.learningState,
                ...(id===CHECKPOINT_ID?{contentId:response.contentId,checkpoint:true}:{})};
            const kind=C.modeForModel(model);
            if(!omniSession&&kind!==previousKind){
                const material=kind==='text'?L.builtinCorpus():C.curriculum(kind);
                if(kind==='text'||material.vocab.every(symbol=>model.vocab.includes(symbol)))
                    for(const split of ['train','validation','test'])$('lang-'+split+'-text').value=material[split];
            }
            selectHidden(model.hidden);$('lang-curriculum').value=kind;$('lang-model-name').value=unpacked.label;$('lang-output').value='';
            if(kind!=='text'||omniSession){$('lang-prompt').value=taskPrompt();restoreView();}
            text('lang-storage','Laddad modellfil · '+bytes(unpacked.byteLength)+' · parametrar och geometrisk avläsning verifierade.');
            text('lang-result','Modellen är återställd. Nuvarande övningsfält används om du fortsätter träna.');return {...summary(),fileBytes:unpacked.byteLength,status:'PASS'};
        });
    }
    function cancel(reason='CANCELLED'){generation++;if(service?.running)service.stopReason=reason;serviceStorageAbort?.();storageReadAbort?.();serviceWaitWake?.();if(running)text('lang-result','Avbryter · den tidigare modellen behålls.');return {status:'CANCELLED'};}
    function setVisible(value){visible=!!value;if(!visible){cancel('HIDDEN');hooks.clearView();}else if(!running&&!hooks.isBusy()){
        if(!model.scene&&typeof hooks.captureScene==='function'){
            try{const candidate=capturedModel();commit(candidate);text('lang-result','Modellen kopplad till samma klot · lärda vikter och träningssteg bevarade. Den tidigare modellfilen är orörd.');}
            catch(error){hooks.notice?.(error.message||String(error));preview=checkedPresent(model);}
        }else preview=checkedPresent(model);
    }show();return summary();}
    function invalidate(){cancel();hooks.clearView();}
    function summary(){return {visible,running,hidden:model.hidden,neurons:model.hidden,context:model.context,vocabulary:model.vocab.length,steps:model.steps,
        modelBytes:arrayBytes(model),fileBytes:lastFile?.bytes??0,modelFile:lastFile?{...lastFile}:null,elapsedMs,lastReceipt:receipt?structuredClone(receipt):null,
        previewPoints:preview?.positions.length/3||0,activationCount:preview?.activations.length||0,service:service?structuredClone(service):null,
        curriculum:omniSession?'omni':C.modeForModel(model),omni:omniSession?{revision:omniSession.revision,materials:omniSession.materials.length,
            replayBytes:O.sessionBytes(omniSession),pending:omniPending.length,pendingBytes:pendingBytes(),revisionSerial:omniRevision,resumed:omniResumed,saveUncertain:omniUncertain}:null,
        geometryBound:!!model.scene,geometryTime:model.scene?.time??0,worldPoints:model.scene?.geometry.count??0};}
    const safe=fn=>()=>{try{const result=fn();result?.catch?.(error=>hooks.notice?.(error.message||String(error)));}catch(error){hooks.notice?.(error.message||String(error));}};
    for(const [id,fn] of [['lang-build',()=>configure()],['lang-train',()=>train()],['lang-grow',()=>grow()],['lang-evaluate',()=>evaluate()],['lang-generate',()=>generate()],
        ['lang-service-start',()=>startService()],['lang-service-pause',pauseService],['lang-exercises',()=>configure({exerciseCorpus:true})],
        ['lang-load-curriculum',()=>configure({curriculum:$('lang-curriculum').value})],
        ['lang-cancel',()=>cancel()],['lang-save',()=>save()],['lang-list',list],['lang-load',()=>load()],['lang-preset',()=>{idle();const value=L.builtinCorpus();$('lang-train-text').value=value.train;$('lang-validation-text').value=value.validation;$('lang-test-text').value=value.test;text('lang-result','Provtexter fyllda. Bygg nätet för ett nytt alfabet eller fortsätt med nuvarande modell.');}]])$(id).addEventListener('click',safe(fn));
    for(const id of ['lang-train-text','lang-validation-text'])$(id).addEventListener('input',()=>serviceWaitWake?.());
    $('omni-add').addEventListener('click',safe(()=>addOmniMaterial()));
    show();
    return {setVisible,invalidate,cancel,refreshBusy,status:summary,api:{configureLanguage:configure,trainLanguage:train,growLanguage:grow,evaluateLanguage:evaluate,generateLanguage:generate,
        cancelLanguage:cancel,languageStatus:summary,languageModel:()=>{const value=modelCopy();for(const key of Object.keys(value))if(ArrayBuffer.isView(value[key]))value[key]=Array.from(value[key]);
            if(value.scene)for(const key of Scene.GEOMETRY_ARRAY_FIELDS)value.scene.geometry[key]=Array.from(value.scene.geometry[key]);return value;},
        saveLanguage:save,listLanguageModels:list,loadLanguage:load,predictLearning:predict,loadLanguageCurriculum:kind=>configure({curriculum:kind??$('lang-curriculum').value}),
        resumeOmni,prepareOmni,addOmniMaterial,omniSession:()=>omniSession?O.cloneSession(omniSession):null,
        startLanguageService:startService,pauseLanguageService:pauseService}};
}
