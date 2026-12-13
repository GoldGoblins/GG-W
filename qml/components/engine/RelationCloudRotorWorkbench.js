/* One programmable phase machine over the existing shared Geometry. The
 * captured codebook is explicit; every subsequent job reads actual positions.
 * Integer contraction is labelled separately from geometric literal work. */
import * as R from './RelationCloudRotor.js';
import * as G from './RelationCloudRotorGeometry.js';
import {createGpuClient} from './RelationCloudGPUClient.js';

const now=()=>performance.now(),turn=()=>new Promise(resolve=>setTimeout(resolve,0));
const need=(ok,code)=>{if(!ok)throw new Error(code);};
const equal=(a,b)=>a?.length===b?.length&&a.every((v,i)=>v===b[i]);
const ms=v=>Number.isFinite(v)?v.toFixed(3)+' ms':'—';
const bytes=v=>Number.isFinite(v)?(v/1024).toFixed(1)+' KiB':'—';
const retainedLayout=({pose,...layout})=>layout; // Pose is observed afresh, never retained as a second scene.
const IDS=['rotor-bits','rotor-noise','rotor-program','rotor-ticks','rotor-budget'];
const ACTIONS=['rotor-capture','rotor-read','rotor-cpu','rotor-gpu','rotor-inverse','rotor-compare','rotor-start'];

export function createRotorWorkbench(hooks){
    const $=id=>document.getElementById(id),text=(id,value)=>{if($(id))$(id).textContent=value;};
    let visible=false,running=false,generation=0,binding=null,lastReceipt=null,resident=null;
    let service={running:false,blocks:0,startedAt:null,elapsedMs:0,stopReason:null},pause=false,serviceBudget=1,serviceWake=null;
    const client=createGpuClient({call:hooks.gpu,isActive:()=>visible&&hooks.isActive(),pollMs:25});
    function idle(){need(!running&&!service.running&&!hooks.isBusy(),'ROTOR_BUSY');}
    function admitted(token){need(token===generation&&visible&&hooks.isActive(),'ROTOR_CANCELLED');}
    function config(){return {noise:Number($('rotor-noise').value),bits:$('rotor-bits').value};}
    function snapshot(){return hooks.capture();}
    function read(){
        need(binding,'ROTOR_CAPTURE_REQUIRED');const s=snapshot();
        need(s.clouds===binding.clouds&&s.pointsPerCloud===binding.pointsPerCloud,'ROTOR_TOPOLOGY_CHANGED');
        const found=G.capture(s,{bits:binding.bits,noise:binding.noise});
        need(found.diagnostics.minMargin>=4,'ROTOR_READ_MARGIN_UNSAFE');
        return {...found,snapshot:s};
    }
    function request(words,mode='contracted',inverse=false){
        const s=snapshot(),program=R.parseProgram($('rotor-program').value,s.clouds);
        const result={schema:'gg.cloud-gpu.rotor-request.v1',clouds:s.clouds,pointsPerCloud:s.pointsPerCloud,
            bits:binding.bits,ticks:$('rotor-ticks').value.trim(),mode,
            program:inverse?R.invertProgram(program,s.clouds,binding.bits):program,
            words:R.encodeWords(words),resume:false};
        R.validateRequest(result);return result;
    }
    function show(){
        const s=status();text('rotor-state',running?'RÄKNAR':service.running?'I DRIFT':binding?'KODAD · GEMENSAM GEOMETRI':'FÅNGA OCH KODA FÖRST');
        const d=binding?.diagnostics;
        text('rotor-codebook',binding?binding.bits+' bit/punkt · '+(2**binding.bits).toLocaleString('sv-SE')+' faslägen'
            +' · marginal '+Number(d?.minMargin??0).toFixed(2)+'×\nσ '+binding.noise+' · '+binding.clouds+' klot · '+binding.count+' lästa punkter'
            :'Välj automatisk upplösning för en kontrollerad kodbok. Fångsten flyttar punkterna till närmaste fasläge.');
        const r=lastReceipt;
        if(r){
            const st=r.stats||{};
            text('rotor-result',(r.kind==='comparison'?'JÄMFÖRELSE':r.engine?.toUpperCase()||'AVLÄSNING')+' · '+r.status
                +(st.representedTicks?'\nRepresenterade programvarv: '+st.representedTicks:'')
                +(st.executedSweeps!==undefined?'\nUtförda övergångssvep: '+st.executedSweeps+' · instruktioner: '+st.instructionCount:'')
                +(st.logicalPointUpdates?'\nLogiska punktuppdateringar: '+st.logicalPointUpdates:'')
                +(st.executedPointUpdates!==undefined?'\nUtförda punktuppdateringar: '+st.executedPointUpdates:'')
                +(r.computeDispatchCount!==undefined?' · GPU-dispatcher: '+r.computeDispatchCount:'')
                +(st.materializedSnapshots!==undefined?'\nBevarade avläsningspunkter: '+st.materializedSnapshots:'')
                +(r.comparison?'\nSamma slutdata och mellanavläsningar i alla tre CPU-vägar.':'')
                +(r.error?'\n'+r.error:''));
            text('rotor-metrics','Hela åtgärden: '+ms(r.wallMs)+' · aktivt CPU-arbete: '+ms(r.cpuMs)
                +'\nGeometrisk avläsning/kodning: '+ms(r.geometryMs)+' · GPU: '+ms(r.gpuMs)
                +(r.gpuTimingResolved===false?' (tidsstämplar under mätupplösningen)':'')
                +(r.computeWallMs!==undefined?'\nGPU-sekvens inkl. kö/väntan: '+ms(r.computeWallMs):'')
                +'\nKontroll här: '+ms(r.frontendAuditMs)+' · backend: '+ms(r.backendAuditMs)
                +'\nModellens fasregister: '+bytes(binding?.count*4)+' · explicit GPU: '+bytes(r.gpuBufferBytes)
                +'\nAvläsningens r/z och punkt-ID: '+bytes(s.codecLayoutBytes)+' · CPU-checkpoint: '+bytes(s.cpuCheckpointBytes)
                +(r.stateReused!==undefined?'\nGPU-data återanvänd: '+(r.stateReused?'ja':'nej')+' · tillståndsuppladdningar: '+r.stateUploadCount:'')
                +(r.comparison?'\nGeometrisk stegväg: '+ms(r.comparison.geometricMs)+'\nPackad stegväg: '+ms(r.comparison.literalMs)
                    +'\nPackad sammansättning: '+ms(r.comparison.contractedMs):'')
                +'\nVy, referensramar, arbetskopior och processminne tillkommer. Ingen energimätning.');
        }
        text('rotor-service',service.running?'KÖR · '+service.blocks+' slutförda block · '+(service.elapsedMs/1000).toFixed(2)+' s'+(serviceBudget===0?' · utan tidsgräns':'')
            :service.stopReason?'PAUSAD · '+service.blocks+' block · '+service.stopReason:'Startas på begäran; väntar mellan färdiga block.');
        refreshBusy();hooks.changed?.(s);
    }
    function capture(){
        idle();need(visible&&hooks.isActive(),'ROTOR_VIEW_NOT_ACTIVE');
        const began=now(),s=snapshot(),c=config();
        const selected=c.bits==='auto'?G.chooseBits(s,{noise:c.noise,minMargin:4}):G.capture(s,{bits:Number(c.bits),noise:c.noise});
        const bits=selected.bits??selected.diagnostics?.bits??(c.bits==='auto'?null:Number(c.bits));
        need(Number.isInteger(bits),'ROTOR_CODEBOOK_SELECTION_INVALID');
        const candidate={layout:retainedLayout(selected.layout),bits,noise:c.noise,clouds:s.clouds,pointsPerCloud:s.pointsPerCloud,count:s.clouds*s.pointsPerCloud};
        const published=hooks.publish(selected.words,selected.layout,{bits,noise:c.noise,revision:s.revision});
        binding={...candidate,diagnostics:published.diagnostics??selected.diagnostics};resident=null;
        lastReceipt={kind:'capture',engine:'cpu',status:'PASS',wallMs:now()-began,geometryMs:now()-began,cpuMs:now()-began};
        if(client.needsRelease())client.cancel().catch(e=>hooks.notice(e.message));
        show();return status();
    }
    function inspect(){
        idle();const start=now(),value=read();binding={...binding,layout:retainedLayout(value.layout),diagnostics:value.diagnostics};
        lastReceipt={kind:'read',engine:'cpu',status:'PASS',wallMs:now()-start,geometryMs:now()-start,cpuMs:now()-start};show();
        return {words:Array.from(value.words),diagnostics:value.diagnostics,revision:value.snapshot.revision};
    }
    async function cpu(request,token){
        const plan=R.compile(request);
        if(plan.pureShift||BigInt(request.ticks)<=32n)return R.execute(request,{shouldCancel:()=>token!==generation});
        let words=R.decodeWords(request.words,plan.count,request.bits),cpuMs=0,observations=[];
        for(let done=0;done<Number(request.ticks);){
            admitted(token);const n=Math.min(32,Number(request.ticks)-done);
            const result=R.execute({...request,ticks:String(n),words:R.encodeWords(words)},{shouldCancel:()=>token!==generation});
            words=result.words;observations.push(...result.observations);cpuMs+=result.cpuMs;done+=n;
            if(done<Number(request.ticks))await turn();
        }
        return {words,observations,cpuMs,stats:plan.stats};
    }
    function verifyResult(request,result){
        const expected=R.execute(request);
        need(equal(expected.words,result.words),'ROTOR_RESULT_MISMATCH');
        need(expected.observations.length===result.observations.length
            &&expected.observations.every((x,i)=>equal(x,result.observations[i])),'ROTOR_OBSERVATION_MISMATCH');
        return expected;
    }
    async function calculate(engine='cpu',inverse=false,serviceToken=null){
        if(serviceToken===null)idle();need(binding,'ROTOR_CAPTURE_REQUIRED');
        need(visible&&hooks.isActive(),'ROTOR_VIEW_NOT_ACTIVE');
        const token=serviceToken??++generation,start=now(),source=read(),geometryStart=now();
        const req=request(source.words,'contracted',inverse);R.compile(req);
        running=true;hooks.busy(true);show();
        try{
            let result,receipt={},auditMs=0;
            if(engine==='gpu'){
                if(resident){const lease=await client.inspectResidency();admitted(token);if(!lease.resident)resident=null;}
                req.resume=!!resident&&resident.bits===req.bits&&resident.clouds===req.clouds
                    &&resident.pointsPerCloud===req.pointsPerCloud&&equal(resident.words,source.words);
                const state=await client.run(req);admitted(token);
                need(state.status==='PASS','ROTOR_GPU_'+(state.error||state.status));
                const raw=state.result;need(raw?.schema==='gg.cloud-gpu.rotor-result.v1','ROTOR_GPU_RESULT_SCHEMA_INVALID');
                result={words:R.decodeWords(raw.words,source.words.length,req.bits),
                    observations:(raw.observations||[]).map(x=>R.decodeWords(x,source.words.length,req.bits)),stats:raw.stats};
                const a=now(),expected=verifyResult(req,result);auditMs=now()-a;result.stats=expected.stats;
                receipt={gpuMs:raw.gpuTimingResolved===false?null:(raw.timings?.gpuMs??raw.gpuMs),
                    gpuTimingResolved:raw.gpuTimingResolved,computeWallMs:raw.timings?.computeWallMs,
                    backendAuditMs:raw.backendVerifyMs,
                    gpuBufferBytes:raw.explicitGpuBufferBytes??raw.gpuBufferBytes,stateReused:raw.stateReused,
                    stateUploadCount:raw.stateUploadCount,computeDispatchCount:raw.computeDispatchCount};
            }else{
                if(client.needsRelease())await client.cancel();admitted(token);
                result=await cpu(req,token);resident=null;
            }
            admitted(token);const current=snapshot();
            need(current.revision===source.snapshot.revision,'ROTOR_SHARED_STATE_CHANGED');
            // Read-only observation cuts retain their captured values. Audit
            // their physical F32 projections without publishing another world.
            let geometryMs=geometryStart-start;
            for(const words of result.observations){
                const at=now(),positions=G.project(words,source.layout,source.snapshot.pose,req.bits);
                const observed=G.read({...source.snapshot,positions},{bits:req.bits,noise:binding.noise});
                need(equal(words,observed.words),'ROTOR_OBSERVATION_CODEC_MISMATCH');geometryMs+=now()-at;
                need(observed.diagnostics.minMargin>=4,'ROTOR_OBSERVATION_MARGIN_UNSAFE');
            }
            const at=now(),published=hooks.publish(result.words,source.layout,{bits:req.bits,noise:binding.noise,revision:current.revision});geometryMs+=now()-at;
            binding={...binding,layout:retainedLayout(source.layout),diagnostics:published.diagnostics};
            resident=engine==='gpu'?{bits:req.bits,clouds:req.clouds,pointsPerCloud:req.pointsPerCloud,words:result.words.slice()}:null;
            lastReceipt={kind:inverse?'inverse':'run',status:'PASS',engine,stats:result.stats,wallMs:now()-start,
                cpuMs:result.cpuMs??auditMs,geometryMs,frontendAuditMs:auditMs,...receipt};
            hooks.recordOperation?.({kind:'rotor',cpuMs:result.cpuMs??auditMs,units:result.stats.executedPointUpdates,errors:0});
        }catch(error){
            resident=null;lastReceipt={kind:'error',status:'ERROR',engine,error:error.message,wallMs:now()-start};
            if(engine==='gpu'&&token===generation&&client.needsRelease())await client.cancel().catch(e=>hooks.notice(e.message));
            throw error;
        }finally{if(token===generation){running=false;hooks.busy(false);show();}}
        return status();
    }
    async function geometricLiteral(req,source,token){
        const plan=R.compile({...req,mode:'literal'});need(plan.stats.totalWork<=1000000,'ROTOR_GEOMETRIC_REFERENCE_BUDGET');
        let words=R.decodeWords(req.words,plan.count,req.bits),observations=[],codecMs=0,cpuMs=0,steps=0;
        for(let tick=0;tick<Number(req.ticks);tick++)for(const op of req.program){
            admitted(token);
            const stepStart=now();
            if(op.op==='OBSERVE'){observations.push(words.slice());cpuMs+=now()-stepStart;continue;}
            words=R.executeLiteral({...req,ticks:'1',program:[op],words:R.encodeWords(words)}).words;
            const at=now(),positions=G.project(words,source.layout,source.snapshot.pose,req.bits);
            const observed=G.read({...source.snapshot,positions},{bits:req.bits,noise:binding.noise});
            need(observed.diagnostics.minMargin>=4,'ROTOR_READ_MARGIN_UNSAFE');
            words=observed.words;codecMs+=now()-at;
            cpuMs+=now()-stepStart;
            if(++steps%16===0)await turn();
        }
        return {words,observations,cpuMs,codecMs};
    }
    async function compare(){
        idle();const token=++generation,start=now(),source=read(),req=request(source.words);
        const literalReq={...req,mode:'literal'};R.compile(literalReq);
        running=true;hooks.busy(true);show();
        try{
            const a=R.executeLiteral(literalReq),b=R.execute(req),c=await geometricLiteral(literalReq,source,token);admitted(token);
            need(equal(a.words,b.words)&&equal(a.words,c.words),'ROTOR_COMPARISON_MISMATCH');
            need(a.observations.length===b.observations.length&&a.observations.length===c.observations.length
                &&a.observations.every((x,i)=>equal(x,b.observations[i])&&equal(x,c.observations[i])),'ROTOR_COMPARISON_OBSERVATIONS_MISMATCH');
            need(snapshot().revision===source.snapshot.revision,'ROTOR_SHARED_STATE_CHANGED');
            lastReceipt={kind:'comparison',status:'PASS',engine:'cpu',stats:b.stats,wallMs:now()-start,
                cpuMs:a.cpuMs+b.cpuMs+c.cpuMs,geometryMs:c.codecMs,
                comparison:{literalMs:a.cpuMs,contractedMs:b.cpuMs,geometricMs:c.cpuMs,
                    literalStats:a.stats,contractedStats:b.stats,exclusiveGeometrySpeedup:false}};
            show();
        }finally{if(token===generation){running=false;hooks.busy(false);show();}}
        return status();
    }
    async function start(engine='gpu'){
        idle();need(binding,'ROTOR_CAPTURE_REQUIRED');const rawBudget=$('rotor-budget').value.trim(),seconds=Number(rawBudget);
        need(rawBudget!==''&&Number.isInteger(seconds)&&seconds>=0&&seconds<=60,'ROTOR_SERVICE_BUDGET_INVALID');
        const token=++generation;pause=false;serviceBudget=seconds;service={running:true,blocks:0,startedAt:now(),elapsedMs:0,stopReason:null};
        try{
            hooks.continuous?.(true);hooks.motion?.('start',{budgetSeconds:seconds});show();
            while(token===generation&&!pause&&(seconds===0||now()-service.startedAt<seconds*1000&&service.blocks<128)){
                await calculate(engine,false,token);admitted(token);service.blocks++;service.elapsedMs=now()-service.startedAt;show();
                if(!pause&&(seconds===0||service.elapsedMs<seconds*1000))await new Promise(resolve=>{
                    const wake=()=>{clearTimeout(timer);if(serviceWake?.token===token)serviceWake=null;resolve();};
                    const timer=setTimeout(wake,50);serviceWake={token,wake};
                });
            }
            if(token===generation)service.stopReason=pause?'PAUSAD':service.blocks>=128?'BLOCKGRÄNS':'BUDGET NÅDD';
        }finally{if(serviceWake?.token===token)serviceWake.wake();if(token===generation){service.elapsedMs=now()-service.startedAt;service.running=false;hooks.continuous?.(false);hooks.motion?.('stop');show();}}
        return status();
    }
    function pauseService(){pause=true;serviceWake?.wake();return status();}
    async function cancel(){
        const owned=running||service.running||client.needsRelease();generation++;pause=true;serviceWake?.wake();running=false;service.running=false;
        service.stopReason='AVBRUTEN';resident=null;
        if(owned){hooks.busy(false);hooks.continuous?.(false);hooks.motion?.('stop');await client.cancel();}show();return status();
    }
    async function release(){idle();resident=null;await client.release();show();return status();}
    function refreshBusy(){
        const blocked=running||service.running||hooks.isBusy();
        for(const id of [...IDS,...ACTIONS])if($(id))$(id).disabled=blocked;
        if($('rotor-pause'))$('rotor-pause').disabled=!service.running;
        if($('rotor-cancel'))$('rotor-cancel').disabled=!running&&!service.running;
        if($('rotor-release'))$('rotor-release').disabled=running||service.running;
    }
    function status(){return {visible,running,bound:!!binding,bits:binding?.bits??null,count:binding?.count??0,
        noise:binding?.noise??0,diagnostics:binding?.diagnostics??null,lastReceipt:structuredClone(lastReceipt),
        service:{...service},gpuResidentExpected:!!resident,phaseRegisterBytes:binding?binding.count*4:0,
        codecLayoutBytes:binding?Object.values(binding.layout).reduce((n,a)=>n+(ArrayBuffer.isView(a)?a.byteLength:0),0):0,
        cpuCheckpointBytes:resident?.words.byteLength??0};}
    function setVisible(value){visible=!!value;if(!visible&&(running||service.running||client.needsRelease()))cancel().catch(e=>hooks.notice(e.message));refreshBusy();}
    function invalidate(){binding=null;resident=null;if(running||client.needsRelease())cancel().catch(e=>hooks.notice(e.message));show();}
    const safe=fn=>()=>{try{const p=fn();p?.catch?.(e=>{hooks.notice(e.message);show();});}catch(e){hooks.notice(e.message);show();}};
    for(const [id,fn] of Object.entries({'rotor-capture':capture,'rotor-read':inspect,'rotor-cpu':()=>calculate('cpu'),
        'rotor-gpu':()=>calculate('gpu'),'rotor-inverse':()=>calculate('cpu',true),'rotor-compare':compare,
        'rotor-start':()=>start('gpu'),'rotor-pause':pauseService,'rotor-cancel':cancel,'rotor-release':release}))$(id)?.addEventListener('click',safe(fn));
    show();
    return {setVisible,invalidate,refreshBusy,status,cancel,api:{captureRotor:capture,readRotor:inspect,
        runRotor:(engine='cpu')=>calculate(engine),inverseRotor:()=>calculate('cpu',true),compareRotor:compare,
        startRotor:start,pauseRotor:pauseService,cancelRotor:cancel,releaseRotor:release,rotorStatus:status}};
}
