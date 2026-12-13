/* Data/program controls for the same model displayed by RelationCloud.js.
 * No alternate plaintext store: successful reads come from observed geometry.
 * Programs run finite host integer operations and retain only inverse schedules.
 */
import * as math from './RelationCloudMath.js';
import * as data from './RelationCloudData.js';
import {recordHashBytes} from './RelationCloudMerkle.js';
import {benchmark} from './RelationCloudBench.js';
import {createGpuClient,encodeWords,decodeWords,normalizeProgram,inverseProgram,hashRequest} from './RelationCloudGPUClient.js';

export function createWorkbench(hooks) {
    const $=id=>document.getElementById(id), encoder=new TextEncoder();
    let history=[], lastData=null, lastProgram=null, lastBenchmark=null, abortBench=null,lastGpu=null,lastHash=null,hashAttempt=null,gpuWatch=0,gpuWatchVersion=0;
    const gpuClient=createGpuClient({call:(action,payload)=>hooks.gpu(action,payload),
        isActive:()=>hooks.isActive()});
    let programEdges=[];
    const bytes=n=>n>=1024?(n/1024).toFixed(1)+' KiB':n+' B';
    const text=(id,value)=>{$(id).textContent=String(value);};
    function idle() { if(hooks.isBusy())throw new Error('Invänta pågående arbete.'); }
    function cloud(value) {
        const c=value===undefined?Number($('payload-cloud').value):value;
        if(!Number.isInteger(c)||c<0||c>=hooks.model().clouds)throw new Error('Välj ett giltigt moln.');
        return c;
    }
    function clearRead() {
        lastData=null;$('payload-output').value='';
        text('payload-status','Innehållet har ändrats. Läs geometrin för ett nytt svar.');
    }
    function stopGpuWatch() {gpuWatchVersion++;if(gpuWatch)clearTimeout(gpuWatch);gpuWatch=0;}
    function showResidency() {
        const state=gpuClient.residency();
        text('gpu-state',state.resident?(state.gpuStateBytes?'GPU · '+bytes(state.gpuStateBytes)+' kvar · CPU-kopia synkad'
            :'GPU · motorn redo · ingen molnbuffert')
            :'GPU frigjord · verifierad CPU-kopia finns kvar');
        refreshBusy();
    }
    function watchGpu() {
        stopGpuWatch();
        if(!hooks.isActive()||!gpuClient.residency().resident)return;
        const version=gpuWatchVersion;
        gpuWatch=setTimeout(async()=>{
            gpuWatch=0;
            if(!hooks.isActive())return;
            try {
                await gpuClient.inspectResidency();
                if(version!==gpuWatchVersion||gpuClient.status().running)return;
                showResidency();
            } catch {
                if(version!==gpuWatchVersion)return;
                await gpuClient.cancel().catch(()=>{});
                text('gpu-state','GPU-status kunde inte verifieras · CPU-kopian finns kvar.');
            }
            watchGpu();
        },1000);
    }
    function invalidate({keepHistory=false,keepGpu=false}={}) {
        clearRead();lastProgram=null;lastGpu=null;lastHash=null;
        text('hash-state','Modellen ändrad · packa för att beräkna dess aktuella adress.');
        if(!keepGpu){stopGpuWatch();gpuClient.release().catch(()=>{});}
        text('gpu-state','Modellen ändrad · nästa GPU-körning laddar det nya tillståndet.');
        text('gpu-result','Ingen GPU-mätning för detta modelltillstånd. Kör programmet på begäran för adapter, buffertar och separata tider.');
        if(!keepHistory){history=[];programEdges=[];text('compute-result','Redo för ett program. Manuella skrivningar nollställer programhistoriken.');}
        refreshBusy();
    }
    function refresh() {
        const old=$('payload-cloud').value;
        $('payload-cloud').replaceChildren();
        for(let i=0;i<hooks.model().clouds;i++)$('payload-cloud').add(new Option('Moln '+(i+1),String(i)));
        $('payload-cloud').value=old!==''&&Number(old)<hooks.model().clouds?old:'0';
        const c=data.capacity(hooks.model());
        text('payload-capacity',c.canFrame?c.maxPayloadBytes+' byte nyttodata per moln · '+c.headerBytes+' byte längd/kontrollram'
            :'Detta moln är för litet för dataramens 12 byte. Välj fler punkter.');
        refreshBusy();
    }
    function refreshBusy() {
        const busy=hooks.isBusy();
        for(const id of ['write-data','read-data','run-program','gpu-run','pack-gpu','demo-compute','bench-compute',
                         'save-local','list-local','load-local'])$(id).disabled=busy;
        $('undo-program').disabled=busy||!history.length;
        $('gpu-cancel').disabled=!gpuClient.status().running;
        $('gpu-release').disabled=busy||!gpuClient.needsRelease();
        $('hash-release').disabled=busy||!gpuClient.needsRelease();
        $('hash-cancel').disabled=!hashAttempt;
    }
    function encode(input,format) {
        if(typeof input!=='string'||input.length>32768)throw new Error('Indata är för stor.');
        if(format==='utf8')return encoder.encode(input);
        if(format!=='hex')throw new Error('Välj UTF-8 eller hexadecimaldata.');
        const compact=input.replace(/\s/g,'');
        if(compact.length%2||!/^[0-9a-f]*$/i.test(compact))throw new Error('Hexadecimaldata måste bestå av hela byte, exempelvis 00 ff 42.');
        return Uint8Array.from(compact.match(/../g)||[],value=>parseInt(value,16));
    }
    function writeData(input=$('payload-input').value,format=$('payload-format').value,index) {
        idle();const start=performance.now(),c=cloud(index), value=encode(input,format);
        const receipt=data.writePayload(hooks.model(),c,value);
        hooks.recordOperation?.({kind:'write',cpuMs:performance.now()-start,units:receipt.length,errors:0});
        invalidate();hooks.mutated({clouds:[c]});
        $('payload-cloud').value=String(c);
        text('payload-status',receipt.length+' byte skrivna i moln '+(c+1)+'. Läs för att kontrollera samma byte från geometrin.');
        return receipt;
    }
    function readData(options={}) {
        idle();const start=performance.now(),c=cloud(options.cloud);
        const receipt=data.readPayload(hooks.model(),c,{time:hooks.time(),noise:Number($('payload-noise').value),...options,
            ...(hooks.observe?{observe:hooks.observe}:{})});
        hooks.recordOperation?.({kind:'read',cpuMs:performance.now()-start,units:receipt.length||0,errors:receipt.status==='PASS'?0:1});
        $('payload-output').value='';
        lastData={status:receipt.status,length:receipt.length||0,cloud:c,error:receipt.error||null,
                  time:receipt.time,noise:receipt.noise};
        if(receipt.status!=='PASS') {
            text('payload-status','Ingen verifierad dataram kunde läsas: '+receipt.error
                +'. Ett mellanresultat från ett program kan läsas som råsymboler; kör baklänges för att återställa ramen.');
            return receipt;
        }
        const hex=Array.from(receipt.bytes,x=>x.toString(16).padStart(2,'0')).join(' ');
        let output='',textValid=true;
        try{output=new TextDecoder('utf-8',{fatal:true}).decode(receipt.bytes);}catch{ textValid=false; }
        $('payload-output').value=$('payload-format').value==='hex'||!textValid?hex:output;
        text('payload-status',receipt.length+' byte återlästa från geometrin · längd och CRC32 stämmer · moln '+(c+1));
        return {...receipt,bytes:Array.from(receipt.bytes),hex,text:output,textValid};
    }
    function parseProgram(input) {
        if(typeof input!=='string'||input.length>4096)throw new Error('Programmet är för stort.');
        const lines=input.split(/\r?\n/).map(x=>x.trim()).filter(x=>x&&!x.startsWith('#'));
        if(!lines.length||lines.length>64)throw new Error('Programmet ska innehålla 1–64 steg.');
        return lines.map((line,i)=>{
            const m=/^(ADD|SUB|XOR)\s+(\d{1,2})\s+(\d{1,2})$/i.exec(line);
            if(!m)throw new Error('Rad '+(i+1)+': skriv exempelvis ADD 1 2.');
            return {operation:m[1].toUpperCase(),source:Number(m[2])-1,target:Number(m[3])-1};
        });
    }
    function observedWords(model=hooks.model()) {
        const t=hooks.time();
        const observe=hooks.observe??math.positionsAt;
        const decoded=math.decodeSnapshots(observe(model,t),observe(model,t+.25));
        if(!decoded.valid.every(Boolean))throw new Error('Referensramen kunde inte avläsas.');
        return Uint16Array.from(decoded.phaseSymbols,(value,i)=>value+(decoded.rateSymbols[i]<<model.phaseBits));
    }
    function referenceProgram(initial,steps) {
        const output=new Uint16Array(initial), n=hooks.model().pointsPerCloud;
        const mask=2**(hooks.model().phaseBits+2)-1;
        for(const step of steps)for(let j=0;j<n;j++) {
            const a=step.source*n+j,b=step.target*n+j;
            output[b]=step.operation==='XOR'?output[b]^output[a]
                :step.operation==='ADD'?(output[b]+output[a])&mask:(output[b]-output[a])&mask;
        }
        return output;
    }
    function executeProgram(steps) {
        idle();
        if(history.length>=32)throw new Error('Kör program baklänges innan fler steg läggs till (högst 32 körningar).');
        const plan=steps===undefined?parseProgram($('program-input').value):steps;
        const before=validatedProgramInput(hooks.model()),start=performance.now();
        // Core validates the entire schedule and all inputs before mutation.
        const receipt=data.runProgram(hooks.model(),plan);
        const cpuMs=performance.now()-start;
        const expected=referenceProgram(before,receipt.operations), after=observedWords();
        let mismatches=0;for(let i=0;i<after.length;i++)if(after[i]!==expected[i])mismatches++;
        history.push({engine:'cpu',steps:receipt.operations.map(x=>({...x}))});
        invalidate({keepHistory:true});programEdges=receipt.operations;
        lastProgram={...receipt,cpuMs,mismatches,status:mismatches?'ERROR':'PASS',
            preview:Array.from(after.subarray(0,Math.min(after.length,8)))};
        hooks.recordOperation?.({kind:'program',cpuMs,units:receipt.symbolUpdates,errors:mismatches});
        hooks.mutated();showProgram(after);return lastProgram;
    }
    function showProgram(words) {
        let preview='';
        for(let c=0;c<Math.min(hooks.model().clouds,4);c++)
            preview+='\nMoln '+(c+1)+': '+Array.from(words.subarray(c*hooks.model().pointsPerCloud,c*hooks.model().pointsPerCloud+8)).join(' ');
        text('compute-result',(lastProgram.inverse?'Baklänges':'Framåt')+' · '+(lastProgram.engine==='gpu'?'GPU (CPU-kontroll/synk) · ':'CPU · ')+lastProgram.steps+' steg · '
            +lastProgram.symbolUpdates+' symboluppdateringar · '+lastProgram.cpuMs.toFixed(3)+' ms CPU\n'
            +lastProgram.mismatches+' avvikelser mot packad referens, kontrollerat via geometrin'+preview);
    }
    function undoProgram() {
        idle();if(!history.length)throw new Error('Det finns inget program att köra baklänges.');
        const item=history[history.length-1];
        if(item.engine==='gpu')return runGpuProgram(item.steps,true,item);
        const steps=item.steps,before=validatedProgramInput(hooks.model()),start=performance.now();
        const receipt=data.runProgram(hooks.model(),steps,{inverse:true});
        const cpuMs=performance.now()-start;
        const expected=referenceProgram(before,receipt.operations),after=observedWords();
        let mismatches=0;for(let i=0;i<after.length;i++)if(after[i]!==expected[i])mismatches++;
        history.pop();invalidate({keepHistory:true});programEdges=receipt.operations;
        lastProgram={...receipt,cpuMs,mismatches,status:mismatches?'ERROR':'PASS'};
        hooks.recordOperation?.({kind:'inverse',cpuMs,units:receipt.symbolUpdates,errors:mismatches});
        hooks.mutated();showProgram(after);return lastProgram;
    }
    function validatedProgramInput(model) {
        const observed=observedWords(model),levels=2**model.phaseBits;
        for(let i=0;i<model.count;i++) {
            const phase=model.phaseSymbols[i],rate=model.rateSymbols[i];
            if(phase>=levels||rate>=4||model.phases[i]!==Math.fround(phase*math.TAU/levels)
                ||model.rates[i]!==math.RATE_VALUES[rate]||observed[i]!==phase+rate*levels)
                throw new Error('Molnets kodade tillstånd och geometriska avläsning stämmer inte. Programmet startades inte; molnets data är oförändrade.');
        }
        return Uint32Array.from(observed);
    }
    function showGpu(result,clientJobMs,frontendVerifyMs) {
        const time=value=>typeof value==='number'&&Number.isFinite(value)?value.toFixed(3)+' ms':'Ej tillgänglig';
        const t=result.timings||{},a=result.adapter||{};
        showResidency();
        text('gpu-result','Adapter: '+String(a.vendor||'okänd')+' '+String(a.architecture||'')
            +'\nGPU-arbetsdata: '+bytes(result.gpuStateBytes||0)+' · explicita buffertar: '+bytes(result.explicitGpuBufferBytes||0)
            +'\nGPU-pass: '+time(t.gpuMs)+(result.gpuTimingResolved?'':' · för kort prov för hastighetskvot')
            +'\nGPU-pass inkl. inlämning/synk: '+time(t.computeWallMs)
            +'\nUppladdning: '+time(t.uploadMs)+' · återläsning: '+time(t.readbackMs)
            +'\nKompilering: '+time(t.compileMs)+' · hela jobbet: '+time(clientJobMs)
            +'\nAdapter/start: '+time(t.adapterMs)+' · buffertar: '+time(t.allocationMs)
            +'\nPackad CPU-referens: '+time(t.cpuReferenceMs)+' · CPU-kontroll/synk här: '+time(frontendVerifyMs)
            +'\nSeparat inverskontroll: '+time(t.auditComputeWallMs)+' + återläsning '+time(t.auditReadbackMs)
            +'\n0 värdefel · 0 inversfel · '+String(result.hostTransfersBetweenSteps)+' överföringar mellan steg'
            +'\nDenna körning: '+(result.stateReused?'återanvänd GPU-data':'ny uppladdning')
            +' · '+String(result.uploadCount)+' uppladdningar · '+String(result.readbackCount)+' återläsningar'
            +'\nSession: '+String(result.sessionRuns||1)+' program · '+String(result.cumulativeUploads??result.uploadCount)+' uppladdningar totalt'
            +'\nAutomatisk frigöring efter 60 s utan program, senast efter 10 min. Dolda vyer frigör direkt.');
    }
    async function runGpuProgram(steps,inverse=false,undoItem=null) {
        idle();
        if(!inverse&&history.length>=32)throw new Error('Kör program baklänges innan fler steg läggs till.');
        const model=hooks.model(),plan=normalizeProgram(steps===undefined?parseProgram($('program-input').value):steps,model.clouds);
        const initial=validatedProgramInput(model),schedule=inverse?inverseProgram(plan):plan;
        const expected=referenceProgram(initial,schedule);
        const zeroSigns=inverse?undoItem.zeroSigns:Uint16Array.from(Array.from(model.phases.keys()).filter(i=>Object.is(model.phases[i],-0)));
        const request={schema:'gg.cloud-gpu.request.v1',clouds:model.clouds,pointsPerCloud:model.pointsPerCloud,
            phaseBits:model.phaseBits,words:encodeWords(initial),steps:plan,inverse};
        stopGpuWatch();hooks.busy(true);text('gpu-state','GPU · KÖR OCH KONTROLLERAR…');
        try {
            const running=gpuClient.run(request);refreshBusy();
            const state=await running;
            if(state.status!=='PASS') {
                lastGpu={status:state.status,error:state.error||null};
                text('gpu-state',state.status==='CANCELLED'?'GPU-jobbet avbröts. Molnets data är oförändrade.'
                    :'GPU-jobbet kunde inte användas: '+String(state.error||state.status)+'. Molnets data är oförändrade.');
                return lastGpu;
            }
            const result=state.result,begin=performance.now();
            if(!result||result.schema!=='gg.cloud-gpu.result.v1'||result.status!=='PASS'
                ||!result.residentDuringProgram||result.hostTransfersBetweenSteps!==0
                ||result.correctness?.mismatches!==0||result.correctness?.inverseMismatches!==0
                ||model!==hooks.model())throw new Error('GPU_RESULT_CONTRACT_INVALID');
            const output=decodeWords(result.words,model.count,2**(model.phaseBits+2)-1);
            for(let i=0;i<output.length;i++)if(output[i]!==expected[i])throw new Error('GPU_FRONTEND_RESULT_MISMATCH');
            const shadow={...model,phases:new Float32Array(model.phases),rates:new Float32Array(model.rates),
                phaseSymbols:new Uint16Array(model.phaseSymbols),rateSymbols:new Uint8Array(model.rateSymbols)};
            const levels=2**model.phaseBits;
            for(let i=0;i<output.length;i++)if(output[i]!==initial[i])
                math.editSymbol(shadow,i,output[i]%levels,Math.floor(output[i]/levels));
            if(inverse)for(const i of zeroSigns)if(shadow.phaseSymbols[i]===0)shadow.phases[i]=-0;
            const geometric=observedWords(shadow);
            for(let i=0;i<output.length;i++)if(geometric[i]!==output[i])throw new Error('GPU_GEOMETRIC_READBACK_MISMATCH');
            for(const name of ['phases','rates','phaseSymbols','rateSymbols'])model[name].set(shadow[name]);
            if(inverse)history.pop();else history.push({engine:'gpu',steps:plan,zeroSigns});
            invalidate({keepHistory:true,keepGpu:true});programEdges=schedule;
            const frontendVerifyMs=performance.now()-begin;
            const {words:privateOutput,...metadata}=result;
            lastGpu={...metadata,clientJobMs:state.clientJobMs,frontendVerifyMs,status:'PASS'};
            lastProgram={engine:'gpu',steps:schedule.length,inverse,operations:schedule,
                symbolUpdates:schedule.length*model.pointsPerCloud,cpuMs:frontendVerifyMs,mismatches:0,status:'PASS'};
            hooks.recordOperation?.({kind:'gpu-sync',cpuMs:frontendVerifyMs,units:model.count,errors:0});
            hooks.mutated();showProgram(geometric);showGpu(result,state.clientJobMs,frontendVerifyMs);watchGpu();
            return lastGpu;
        } catch(error) {
            await gpuClient.release().catch(()=>{});
            lastGpu={status:'ERROR',error:String(error.message||error)};
            text('gpu-state','GPU-jobbet avvisades. Ingen overifierad data används.');
            throw error;
        } finally {hooks.busy(false);refreshBusy();}
    }
    const executeGpuProgram=steps=>runGpuProgram(steps,false);
    async function cancelGpu() {
        if(hashAttempt)hashAttempt.cancelled=true;
        const stopped=await gpuClient.cancel();refreshBusy();return stopped;
    }
    async function releaseGpu() {
        idle();stopGpuWatch();hooks.busy(true);refreshBusy();
        try {await gpuClient.release();showResidency();return gpuClient.residency();}
        catch(error) {text('gpu-state','GPU-frigöring kunde inte verifieras · CPU-kopian finns kvar.');throw error;}
        finally {hooks.busy(false);refreshBusy();}
    }
    async function packGpu() {
        idle();if(!hooks.isActive())throw new Error('GPU_VIEW_NOT_ACTIVE');
        const model=hooks.model(),owned={model,cancelled:false},batches=[];
        const began=performance.now();hashAttempt=owned;stopGpuWatch();hooks.busy(true);refreshBusy();
        text('hash-state','SHA-256 · FÖRBEREDER MOLNENS INNEHÅLL…');
        function checkCurrent() {
            if(owned.cancelled||!hooks.isActive())throw new Error('GPU_HASH_CANCELLED');
            if(model!==hooks.model())throw new Error('GPU_HASH_MODEL_CHANGED');
        }
        try {
            const prepared=await hooks.preparePackage({checkCurrent,hashRecords:async records=>{
                checkCurrent();
                const messages=records.map(recordHashBytes),request=hashRequest(messages);
                const stage=['gg.relation-cloud.manifest.v1','gg.relation-cloud.manifest.v2'].includes(records[0]?.schema)?'MANIFEST':'INNEHÅLL';
                text('hash-state','SHA-256 · '+stage+' · '+messages.length+' nya noder');
                const running=gpuClient.run(request);refreshBusy();
                const state=await running;checkCurrent();
                if(state.status!=='PASS')throw new Error(state.status==='CANCELLED'?'GPU_HASH_CANCELLED':String(state.error||state.status));
                const result=state.result;
                if(!result||result.schema!=='gg.cloud-gpu.hash-result.v1'||result.status!=='PASS'
                    ||result.backendVerified!==true||result.correctness?.mismatches!==0
                    ||!Array.isArray(result.digests)||result.digests.length!==messages.length)
                    throw new Error('GPU_HASH_RESULT_CONTRACT_INVALID');
                const {digests,...metadata}=result;
                batches.push({...metadata,stage,clientJobMs:state.clientJobMs});
                // packModel independently verifies every returned digest against
                // its existing WebCrypto/domain-separated byte representation.
                return digests;
            }});
            checkCurrent();const {bundle,compact,metrics,prepareMs,archiveMs,compactReused}=prepared;
            hooks.bundle(bundle,compact);
            lastHash={status:'PASS',root:bundle.root,nodeCount:bundle.stats.nodeCount,batches,
                inputBytes:batches.reduce((sum,value)=>sum+(value.inputBytes||0),0),metrics,prepareMs,archiveMs,
                compactReused,packMs:performance.now()-began};
            hooks.recordPack?.({engine:'gpu',metrics,prepareMs,archiveMs,compactReused,packMs:lastHash.packMs});
            text('hash-state',batches.length?'SHA-256 · VERIFIERAT · '+metrics.hashedRecords+' nya · '+metrics.reusedRecords+' återanvända noder'
                :'VERIFIERAT ÅTERBRUK · '+metrics.reusedRecords+' noder · 0 nya GPU-jobb');
            const time=value=>typeof value==='number'&&Number.isFinite(value)?value.toFixed(3)+' ms':'Ej tillgänglig';
            text('hash-result',batches.map(r=>{
                const t=r.timings||{},a=r.adapter||{};
                return (r.stage==='MANIFEST'?'Manifest':'Innehåll')+': '+r.messageCount+' noder · '+bytes(r.inputBytes||0)
                    +'\nAdapter: '+String(a.vendor||'okänd')+' '+String(a.architecture||'')
                    +'\nGPU-pass: '+time(t.gpuMs)+(r.gpuTimingResolved||!Number.isFinite(t.gpuMs)?'':' · under jämförelsegränsen')
                    +'\nInlämning/synk: '+time(t.computeWallMs)+' · uppladdning '+time(t.uploadMs)+' · återläsning '+time(t.readbackMs)
                    +'\nAdapterstart: '+time(t.adapterMs)+' · allokering: '+time(t.allocationMs)
                    +'\nKompilering: '+time(t.compileMs)+' · WebCrypto-kontroll: '+time(t.cpuReferenceMs)
                    +'\nTillfälliga hashbuffertar: '+bytes(r.hashBufferBytes||r.explicitGpuBufferBytes||0)+' · frigjorda efter passet';
            }).join('\n\n')+'\n\nNya hashindata: '+bytes(metrics.hashedBytes)+' · återbruk: '+bytes(metrics.reusedBytes)
                +'\nVerifierat kompakt paket: '+(compactReused?'återanvänt':'kontrollerat och byggt')
                +'\nHela packningen: '+time(lastHash.packMs)+' · 0 hashfel. Jämför samma arbete och cacheläge.');
            showResidency();watchGpu();return lastHash;
        } catch(error) {
            const cancelled=owned.cancelled||String(error.message)==='GPU_HASH_CANCELLED';
            lastHash={status:cancelled?'CANCELLED':'ERROR',error:String(error.message||error)};
            text('hash-state',cancelled?'GPU-packningen avbröts · tidigare paket finns kvar.'
                :'GPU-packningen avvisades · tidigare paket finns kvar.');
            await gpuClient.release().catch(()=>{});
            if(cancelled)return lastHash;
            throw error;
        } finally {hashAttempt=null;hooks.busy(false);refreshBusy();}
    }
    function demo() {
        idle();const m=hooks.model();if(m.clouds<2)throw new Error('Bygg minst två moln för exemplet.');
        math.editSymbol(m,0,7%(2**m.phaseBits),Math.floor(7/(2**m.phaseBits)));
        math.editSymbol(m,m.pointsPerCloud,5%(2**m.phaseBits),Math.floor(5/(2**m.phaseBits)));
        invalidate();hooks.mutated();
        const forward=executeProgram([{operation:'ADD',source:0,target:1}]);
        const result=observedWords()[m.pointsPerCloud];
        const backward=undoProgram(), restored=observedWords()[m.pointsPerCloud];
        text('compute-result','Geometrisk avläsning: 7 + 5 = '+result+'\nBaklänges: '+result+' − 7 = '+restored
            +'\n'+(forward.mismatches+backward.mismatches)+' avvikelser mot referensen. Testvärdena 7 och 5 ligger kvar.');
        return {status:result===12&&restored===5?'PASS':'ERROR',source:7,target:5,result,restored};
    }
    async function runBenchmark(options={}) {
        idle();hooks.busy(true);abortBench=new AbortController();refreshBusy();
        try {
            lastBenchmark=await benchmark({clouds:hooks.model().clouds,pointsPerCloud:hooks.model().pointsPerCloud,
                phaseBits:hooks.model().phaseBits,...options,signal:abortBench.signal});
            if(lastBenchmark.status!=='PASS') {text('bench-result','CPU-provet avbröts.');return lastBenchmark;}
            const r=lastBenchmark;
            hooks.recordOperation?.({kind:'benchmark-median',cpuMs:r.cloud.median,units:r.pointUpdatesPerTrial,errors:r.correctness.finalCloudMismatches});
            const stat=x=>x.median.toFixed(3)+' ms ('+x.min.toFixed(3)+'–'+x.max.toFixed(3)+')';
            text('bench-result','CPU, median (min–max)\nMolnmodell: '+stat(r.cloud)+'\nPackad Uint16: '+stat(r.packed)
                +'\nGeometrisk avläsning, separat: '+r.geometryReadbackMs.toFixed(3)+' ms\n'
                +(r.ratioResolved?'Moln/packat: '+r.cloudToPackedTimeRatio.toFixed(2)+'× tiden':'Tiderna är för korta för en säker kvot.')
                +'\nSamma antal ADD/SUB-uppdateringar. Ingen rendering, GPU-tid eller energimätning ingår.');
            return r;
        } finally {abortBench=null;hooks.busy(false);refreshBusy();}
    }
    async function storage(action,payload='') {
        const result=await hooks.storage(action,payload);
        if(result.status!=='PASS')throw new Error('Lokalt datalager: '+String(result.error||result.status));
        return result;
    }
    function showEntries(result) {
        $('stored-roots').replaceChildren();
        for(const entry of result.entries)$('stored-roots').add(new Option(entry.root.slice(0,12)+'… · '+bytes(entry.bytes),entry.root));
        if(!result.entries.length)$('stored-roots').add(new Option('Inga sparade paket',''));
        text('storage-result',result.entries.length+' sparade paket · '+bytes(result.storageBytes)+' på disk.');
    }
    async function listLocal() {
        idle();hooks.busy(true);
        try {const result=await storage('list');showEntries(result);return result;}
        finally{hooks.busy(false);}
    }
    async function saveLocal() {
        idle();hooks.busy(true);
        try {
            const prepared=await hooks.preparePackage(),{bundle,compact}=prepared;
            const result=await storage('save',JSON.stringify(compact));hooks.bundle(bundle,compact);
            const {bundle:full,compact:packed,...measurement}=prepared;
            hooks.recordPack?.({engine:'cpu-save',...measurement});
            const entries=await storage('list');showEntries(entries);$('stored-roots').value=result.root;
            text('storage-result','Sparat lokalt · '+bytes(result.bytes)+(result.deduplicated?' · samma paket fanns redan.':'.'));
            return result;
        } finally {hooks.busy(false);}
    }
    async function loadLocal(root=$('stored-roots').value) {
        idle();if(!/^[a-f0-9]{64}$/.test(root))throw new Error('Välj ett sparat paket.');
        hooks.busy(true);
        let result;
        try {result=await storage('load',root);}finally{hooks.busy(false);}
        // The shared restore path validates full geometry before model replacement.
        const state=await hooks.restore(result.bundle);
        text('storage-result','Paketet är laddat och verifierat. Läs från geometrin för att kontrollera innehållet.');
        return state;
    }
    const safe=fn=>()=>{try{const result=fn();if(result?.catch)result.catch(e=>hooks.notice(e.message||e));}
        catch(e){hooks.notice(e.message||e);}};
    $('data-focus').addEventListener('click',()=>hooks.activateTool?.('data'));
    $('write-data').addEventListener('click',safe(()=>writeData()));
    $('read-data').addEventListener('click',safe(()=>readData()));
    $('run-program').addEventListener('click',safe(()=>executeProgram()));
    $('gpu-run').addEventListener('click',safe(()=>executeGpuProgram()));
    $('gpu-cancel').addEventListener('click',safe(cancelGpu));
    $('gpu-release').addEventListener('click',safe(releaseGpu));
    $('pack-gpu').addEventListener('click',safe(packGpu));
    $('hash-cancel').addEventListener('click',safe(cancelGpu));
    $('hash-release').addEventListener('click',safe(releaseGpu));
    $('undo-program').addEventListener('click',safe(undoProgram));
    $('demo-compute').addEventListener('click',safe(demo));
    $('bench-compute').addEventListener('click',safe(()=>runBenchmark()));
    $('save-local').addEventListener('click',safe(saveLocal));
    $('list-local').addEventListener('click',safe(listLocal));
    $('load-local').addEventListener('click',safe(()=>loadLocal()));
    refresh();
    return {refresh,refreshBusy,invalidate,cancel(){stopGpuWatch();if(hashAttempt)hashAttempt.cancelled=true;abortBench?.abort();gpuClient.cancel().then(()=>{if(lastGpu||lastHash)showResidency();}).catch(()=>{});},couplings:()=>programEdges,
        status:()=>({lastData,lastProgram,lastBenchmark,lastGpu,lastHash,gpuResidency:gpuClient.residency(),historyDepth:history.length}),
        api:{writeData,readData,executeProgram,executeGpuProgram,packGpu,cancelGpu,releaseGpu,undoProgram,demo,runBenchmark,saveLocal,listLocal,loadLocal}};
}
