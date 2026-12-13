/* One owned compiled execution of the SAME coordinate machine. Wasm contains
 * XYZ memory, not a decoded register/RAM mirror. Only I/O buffers and receipts
 * cross the boundary. All published/end states receive JS coordinate admission.
 */
import * as C from './RelationCloudGeometricComputer.js';
import * as S from './RelationCloudLanguageScene.js';
import {observeGeometry} from './RelationCloudGeometry.js';
import * as V from './RelationCloudVolumeGeometry.js';
import {MEMORY_SCHEMA,createCooperativeTask} from './RelationCloudPagedGeometry.js';
import {admitDoomObservation} from './RelationCloudDoomPolicy.js';

const need=(ok,code)=>{if(!ok)throw new Error(code);};
const now=()=>performance.now();
export const DOOM_OBSERVATION_SCHEMA='gg.guest-doom.observation.v4';
export const DOOM_DECISION_SCHEMA='gg.guest-doom.decision.v1';
const OBSERVATION_PREFIX='GG_DOOM_OBS:';
// One atomic, bounded console device write. No host guess about the engine's
// private pointers or instruction addresses participates in this observation.
export function parseDoomObservation(text){
    const invalid='GEOMETRIC_GUEST_OBSERVATION_INVALID';
    need(typeof text==='string'&&text.length<=768&&text.startsWith(OBSERVATION_PREFIX)&&text.endsWith('\n'),invalid);
    const json=text.slice(OBSERVATION_PREFIX.length,-1);let value;
    try{value=JSON.parse(json);}catch{need(false,invalid);}
    let keys;try{keys=[...json.matchAll(/"((?:\\.|[^"\\])*)"\s*:/g)].map(match=>JSON.parse('"'+match[1]+'"'));}
    catch{need(false,invalid);}
    need(value&&typeof value==='object'&&!Array.isArray(value)&&new Set(keys).size===keys.length
        &&keys.length===Object.keys(value).length,invalid);
    try{return admitDoomObservation(value);}catch{need(false,invalid);}
}
// Learn bounded execution quanta from completed work, not the requested
// instruction limit: an I/O boundary may finish after only a few instructions.
// These scalar timing estimates are scheduling metadata, never machine state.
export function createGuestGovernor(){
    let cpuCost=1/1000,pixelCost=1/1000,batch=256,pixelBudget=1024,samples=0;
    const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
    const approach=(old,next,lo,hi)=>Math.floor(clamp(next,Math.max(lo,old/2),Math.min(hi,old*2)));
    return {
        limits:()=>({instructions:batch,pixels:pixelBudget}),
        observe({instructions,pixels=0,kernelMs}){
            need(Number.isInteger(instructions)&&instructions>=0&&Number.isInteger(pixels)&&pixels>=0
                &&Number.isFinite(kernelMs)&&kernelMs>=0,'GEOMETRIC_GUEST_SAMPLE_INVALID');
            if(instructions<128&&pixels<256)return;
            // A completed fast block is still useful evidence. Conservatively
            // round tiny samples up so the governor can leave its startup
            // quantum without treating short I/O returns as full blocks.
            kernelMs=Math.max(.05,kernelMs);
            samples++;
            if(pixels===0&&instructions)cpuCost=.75*cpuCost+.25*kernelMs/instructions;
            else if(pixels)pixelCost=.75*pixelCost+.25*Math.max(.000001,(kernelMs-instructions*cpuCost)/pixels);
            // Mixed workloads share an8ms target between CPU and raster work.
            batch=approach(batch,(pixels?4:8)/cpuCost,128,131072);
            pixelBudget=approach(pixelBudget,4/pixelCost,256,65536);
        },
        status:()=>({samples,instructionLimit:batch,pixelLimit:pixelBudget,targetMs:8})
    };
}
export async function runGuestKernel(source,options){
    // Own input coordinates and immutable asset bytes BEFORE compilation yields.
    const invocationBegan=now(),kernel=options.kernel.slice(),asset=options.asset?.slice(),o={...options},
        model=await C.cloneModelAsync(source,{shouldCancel:()=>o.shouldCancel?.()}),began=now(),clock=o.now??now,
        started=clock(),deadline=o.budgetMs?started+o.budgetMs:Infinity,limit=o.instructions??o.maxInstructions??4096,
        training=o.clockMode==='training',previewMs=o.trainingPreviewMs??250;
    need(o.clockMode===undefined||o.clockMode==='realtime'||training,'GEOMETRIC_GUEST_CLOCK_MODE_INVALID');
    need(o.trainingPreviewMs===undefined||training&&Number.isFinite(previewMs)
        &&(previewMs===0||previewMs>=250&&previewMs<=60000),'GEOMETRIC_GUEST_PREVIEW_INVALID');
    need(o.normalInputHandoff===undefined||typeof o.normalInputHandoff==='boolean'&&!training,'GEOMETRIC_GUEST_INPUT_HANDOFF_INVALID');
    need(o.untilPause===undefined||typeof o.untilPause==='boolean','GEOMETRIC_PROCESSOR_LIMIT_INVALID');
    need(o.onDecision===undefined||typeof o.onDecision==='function','GEOMETRIC_CALLBACK_INVALID');
    need(!o.untilPause||o.continuous===true&&typeof o.shouldPause==='function','GEOMETRIC_PROCESSOR_LIMIT_INVALID');
    need(model.schema===C.GUEST_MODEL_SCHEMA&&kernel instanceof Uint8Array&&kernel.length<=1024*1024,'GEOMETRIC_GUEST_KERNEL_INVALID');
    if(model.machine.assetBytes){need(asset instanceof Uint8Array&&asset.length===model.machine.assetBytes,'GEOMETRIC_GUEST_ASSET_REQUIRED');
        const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',asset));
        need(Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('')===model.machine.assetHash,'GEOMETRIC_GUEST_ASSET_MISMATCH');}
    const check=()=>need(!o.shouldCancel?.(),'GEOMETRIC_CANCELLED');check();
    const module=await WebAssembly.compile(kernel);need(WebAssembly.Module.imports(module).length===0,'GEOMETRIC_GUEST_KERNEL_IMPORTS');
    const instance=await WebAssembly.instantiate(module,{}),e=instance.exports;
    for(const name of ['configure','primary_ptr','centers_ptr','frames_ptr','page_ptr','present_ptr','io_ptr','event_ptr','run','read_bytes','write_bytes','finish_asset','enqueue_key','retired_count','pc_value','key_slots','frames_count','advance_clock','clock_enabled'])
        need(typeof e[name]==='function','GEOMETRIC_GUEST_KERNEL_EXPORTS');
    need(e.memory instanceof WebAssembly.Memory&&e.memory.buffer.byteLength<=128*1024*1024,'GEOMETRIC_GUEST_KERNEL_MEMORY');
    const floats=(ptr,length)=>new Float32Array(e.memory.buffer,ptr,length),bytes=(ptr,length)=>new Uint8Array(e.memory.buffer,ptr,length),
        pose=observeGeometry(model.scene.geometry,model.scene.time).pose,primary=model.scene.geometry.localPositions,
        neuralWords=C.requiredWords(model.hidden,model.vocab.length,null,model.context);
    floats(e.primary_ptr(),primary.length).set(primary);floats(e.centers_ptr(),27).set(pose.centers);floats(e.frames_ptr(),81).set(pose.frames);
    need(e.configure(model.machine.ramBytes,model.scene.geometry.pointsPerCloud,neuralWords,model.machine.clockHz,model.machine.assetBytes)===0,'GEOMETRIC_GUEST_KERNEL_CONFIGURE');
    for(const page of model.memory.pages)floats(e.page_ptr(page.index),3072).set(page.positions);
    const initial=e.retired_count(),attempts=()=>typeof e.attempted_count==='function'?e.attempted_count():e.retired_count()-initial;
    const governor=createGuestGovernor(),rasterPixels=()=>typeof e.raster_pixels==='function'?e.raster_pixels():0,
        rasterCalls=()=>typeof e.raster_calls==='function'?e.raster_calls():0,initialPixels=rasterPixels(),initialCalls=rasterCalls();
    const timing={admissionMs:began-invocationBegan,startupMs:now()-began,pacingWaitMs:0,frameCopyMs:0,paletteMs:0,
        hooksMs:0,publishMs:0,yieldMs:0,finalizeMs:0},hook=(callback,...args)=>{
            if(!callback)return;const t=now();try{return callback(...args);}finally{timing.hooksMs+=Math.max(0,now()-t);}
        };
    let frame=null,observation=null,consoleText='',stopReason='LIMIT',status='PASS',lastGeometry=-Infinity,kernelMs=0,decisionCount=0,decisionWaitMs=0,missingObservationFrames=0,
        publicationScene=null,publicationPlan=null,publicationScope=null,nextFrameAt=null,pendingTrainingMs=0,pendingControl=null,lastPreviewAt=null,
        logicalObservations=0,renderedFrames=0,geometryObservations=0,actualGameTics=0,firstGameTic=null,lastGameTic=null,
        gameTicSamples=0,gameTicDiscontinuities=0,virtualClockMs=0,modeRequests=0,previewRequests=0,
        normalInputHandoffPending=o.normalInputHandoff===true,handoffUnpairedFrames=0;
    const executionReceipt=()=>({clockMode:training?'training':'realtime',logicalObservations,renderedFrames,geometryObservations,
        actualGameTics,firstGameTic,lastGameTic,gameTicSamples,gameTicDiscontinuities,virtualClockMs,modeRequests,previewRequests,normalInputHandoffPending});
    const readBytes=(address,length)=>{need(length<=1024*1024&&e.read_bytes(address,length)===0,'GEOMETRIC_GUEST_KERNEL_READ');return bytes(e.io_ptr(),length).slice();};
    const workingScene=()=>{
        if(!publicationScene){
            publicationScene=S.cloneScene(model.scene);
            publicationPlan=V.prepareOwnedOperation(publicationScene.geometry,publicationScene.time,{wordCount:neuralWords+200});
            publicationScope=V.prepareWordScope(publicationPlan,Array.from({length:200},(_,i)=>neuralWords+i));
        }
        publicationScene.geometry.localPositions.set(floats(e.primary_ptr(),primary.length));
        // Initial admission covers the full primary geometry. The kernel can
        // change only these 200 processor words, with checked whole-point
        // writes. Reobserve all of those points (including shared neighbors)
        // for publication; the unchanged learner was already admitted. Full
        // independent model admission still runs before the final return.
        const admitted=V.readPrepared(publicationPlan,publicationScope);
        need(admitted.words[neuralWords]===0&&admitted.words[neuralWords+1]===0,'GEOMETRIC_PROCESSOR_X0_INVALID');
        // Callbacks receive independent arrays, never the prepared owner's
        // mutable coordinates or its stable pose/address metadata.
        const scene={...publicationScene,geometry:{...publicationScene.geometry},...(publicationScene.roles?{roles:{...publicationScene.roles}}:{})};
        for(const field of S.GEOMETRY_ARRAY_FIELDS)scene.geometry[field]=publicationScene.geometry[field].slice();
        return {scene,words:admitted.words};
    };
    const publish=()=>{
        if(!o.onGeometryPhase||now()-lastGeometry<1000/(o.geometryHz??30))return;
        const publishBegan=now();
        const {scene}=workingScene(),present=bytes(e.present_ptr(),4096),pages=[];
        for(let i=0;i<model.machine.ramBytes/4096;i++)if(present[i])pages.push(i);
        const count=Math.min(256,pages.length*1024),positions=new Float32Array(count*3),addresses=new Uint32Array(count),clouds=new Uint8Array(count);
        for(let i=0;i<count;i++){const point=Math.floor(i*pages.length*1024/count),page=pages[Math.floor(point/1024)],offset=point%1024,word=page*1024+offset,
            local=floats(e.page_ptr(page)+offset*12,3),cloud=word%9,p=cloud*3,f=cloud*9;
            for(let axis=0;axis<3;axis++)positions[i*3+axis]=pose.centers[p+axis]+pose.frames[f+axis]*local[0]+pose.frames[f+3+axis]*local[1]+pose.frames[f+6+axis]*local[2];
            addresses[i]=word*4;clouds[i]=cloud;
        }
        const retired=e.retired_count();o.onGeometryPhase({phase:'RV32IM',processor:{pc:e.pc_value(),retired,ramBytes:model.machine.ramBytes},retiredInstructions:retired-initial,
            updates:retired-initial,transitions:retired-initial,time:scene.time,scene,verified:true,scoring:false,
            pagedMemory:{byteLength:model.machine.ramBytes,pageBytes:4096,maxPages:model.machine.ramBytes/4096,allocatedPages:pages.length,allocatedPayloadBytes:pages.length*4096,
                coordinateBytes:pages.length*12288,coordinatePoints:pages.length*1024,nativeMemoryBytes:e.memory.buffer.byteLength},
            pagedSample:{positions,addresses,clouds,totalPoints:pages.length*1024,storedPoints:pages.length*1024}});
        lastGeometry=now();timing.publishMs+=Math.max(0,lastGeometry-publishBegan);
    };
    let sampleGuestClock=null,releasedDecisionKeys=0;
    const agentKeys=new Set(),humanKeys=new Set();
    function releaseAgentKeys(){
        need(agentKeys.size<=e.key_slots(),'GEOMETRIC_GUEST_KEY_QUEUE_FULL');
        for(const key of agentKeys)if(!humanKeys.has(key)){
            need(e.enqueue_key(key,0)===0,'GEOMETRIC_GUEST_KEY_QUEUE_FULL');releasedDecisionKeys++;
        }
        agentKeys.clear();
    }
    const advanceGuestClock=delta=>need(e.advance_clock(delta)===0,'GEOMETRIC_GUEST_KERNEL_CLOCK'),task=createCooperativeTask();
    const pauseDecision={},budgetDecision={};
    async function decide(event){
        check();if(o.shouldPause?.())return pauseDecision;if(clock()>=deadline)return budgetDecision;
        sampleGuestClock?.(advanceGuestClock);
        const controller=new AbortController(),began=now();let timer=null;
        try{
            const pending=Promise.resolve(o.onDecision(event,{signal:controller.signal}));
            const interrupted=new Promise((resolve,reject)=>{
                const poll=()=>{try{check();
                    if(o.shouldPause?.()){controller.abort();resolve(pauseDecision);return;}
                    if(clock()>=deadline){controller.abort();resolve(budgetDecision);return;}
                    timer=setTimeout(poll,4);
                }catch(error){controller.abort();reject(error);}};poll();
            });
            return await Promise.race([pending,interrupted]);
        }finally{if(timer!==null)clearTimeout(timer);controller.abort();decisionWaitMs+=Math.max(0,now()-began);
            // Policy inference/training is a paused simulation boundary. The
            // next action must not catch up game time spent awaiting the AI.
            if(!training)sampleGuestClock=C.createGuestActiveClock(o.guestNow??now);
        }
    }
    try{
        // The live machine has no total instruction quota. Keep this same
        // admitted instance until an actual command/deadline/halt stops it;
        // finite diagnostics retain their exact requested instruction limit.
        execution:while(o.untilPause||e.retired_count()-initial<limit){
            check();if(o.shouldPause?.()){stopReason='PAUSED';break;}if(clock()>=deadline){status='BUDGET';stopReason='BUDGET';break;}
            if(!training&&!sampleGuestClock)sampleGuestClock=C.createGuestActiveClock(o.guestNow??now);
            // Mode changes precede newly forwarded physical input. These
            // capability-gated device commands are not held AI keys.
            if(pendingControl!==null){
                if(e.key_slots()<=agentKeys.size){stopReason='INPUT_BACKPRESSURE';break;}
                need(e.enqueue_key(pendingControl,1)===0,'GEOMETRIC_GUEST_KEY_QUEUE_FULL');
                if(pendingControl===4098){previewRequests++;lastPreviewAt=now();}else modeRequests++;
                pendingControl=null;
            }
            if(o.inputEvents&&!normalInputHandoffPending){const slots=Math.max(0,e.key_slots()-agentKeys.size),events=hook(o.inputEvents,slots);need(Array.isArray(events)&&events.length<=slots,'GEOMETRIC_GUEST_INPUT_INVALID');
                for(const event of events){need(event&&Number.isInteger(event.key)&&event.key>=0&&event.key<=65535&&typeof event.pressed==='boolean','GEOMETRIC_GUEST_KEY_INVALID');
                    if(o.onDecision){agentKeys.delete(event.key);if(event.pressed)humanKeys.add(event.key);else humanKeys.delete(event.key);}
                    need(e.enqueue_key(event.key,Number(event.pressed))===0,'GEOMETRIC_GUEST_KEY_QUEUE_FULL');}}
            check();if(o.shouldPause?.()){stopReason='PAUSED';break;}if(clock()>=deadline){status='BUDGET';stopReason='BUDGET';break;}
            // Credit belongs only to a completed, admitted v4 training step.
            // Apply just before its successor CPU work, never while awaiting
            // the AI, saving, paused, cancelled or exporting a finite prefix.
            if(training&&pendingTrainingMs){advanceGuestClock(pendingTrainingMs);virtualClockMs+=pendingTrainingMs;pendingTrainingMs=0;}
            sampleGuestClock?.(advanceGuestClock);check();
            const retiredBefore=e.retired_count(),pixelsBefore=rasterPixels(),quanta=governor.limits(),t=now(),
                reason=e.run(o.untilPause?quanta.instructions:Math.min(quanta.instructions,limit-(retiredBefore-initial)),quanta.pixels),elapsed=now()-t;
            kernelMs+=elapsed;
            need(reason>=0&&reason<=8,'GEOMETRIC_GUEST_KERNEL_FAULT_'+reason);check();
            governor.observe({instructions:e.retired_count()-retiredBefore,pixels:rasterPixels()-pixelsBefore,kernelMs:elapsed});
            // Only host I/O boundaries carry an event; ordinary instruction
            // batches do not need an allocated eight-word event copy.
            const event=reason>=3&&reason<=5||reason===8?new Uint32Array(e.memory.buffer,e.event_ptr(),8):[],[service,a,b,c,d,format,paletteAddress,gameTic]=event;
            if(reason===1){stopReason='TRAP';break;}
            if(reason===3){need(service===2&&b>=1&&b<=320&&c>=1&&c<=200&&(format===0||format===1)&&d>=b*(format===0?4:1)&&d<=4096,'GEOMETRIC_GUEST_FRAME_INVALID');
                const sequence=e.frames_count(),clockEnabled=e.clock_enabled();need(clockEnabled===0||clockEnabled===1,'GEOMETRIC_GUEST_KERNEL_CLOCK');
                const paired=clockEnabled===1&&observation?.sequence===sequence&&observation.gameTic===gameTic,
                    capable=paired&&observation.schema===DOOM_OBSERVATION_SCHEMA,
                    marker=capable&&observation.execution[2]===1;
                logicalObservations++;
                if(observation?.schema===DOOM_OBSERVATION_SCHEMA&&!paired){stopReason='OBSERVATION_UNAVAILABLE';break execution;}
                if(normalInputHandoffPending){
                    if(paired&&(!capable||observation.execution[0]===0))normalInputHandoffPending=false;
                    else if(!paired){
                        if(observation){stopReason='OBSERVATION_UNAVAILABLE';break execution;}
                        if(++handoffUnpairedFrames>1){
                            // Pre-observation Doom images cannot be in v4
                            // fast mode. After the checkpoint-split grace,
                            // permit their ordinary manual input unchanged.
                            if(!o.onDecision)normalInputHandoffPending=false;
                            else{stopReason='OBSERVATION_UNAVAILABLE';break execution;}
                        }
                    }
                }
                if(marker)need(format===0&&b===1&&c===1&&d===4,'GEOMETRIC_GUEST_FRAME_INVALID');
                if(marker)geometryObservations++;else renderedFrames++;
                if(training&&!capable&&(observation||!o.onDecision||logicalObservations>1)){stopReason='FAST_TRAINING_UNSUPPORTED';break execution;}
                if(paired){
                    if(firstGameTic===null)firstGameTic=gameTic;
                    if(lastGameTic!==null){if(gameTic>=lastGameTic)actualGameTics+=gameTic-lastGameTic;else gameTicDiscontinuities++;}
                    lastGameTic=gameTic;gameTicSamples++;
                }
                let copyBegan=now(),pixels=readBytes(a,d*c),stride=d;timing.frameCopyMs+=Math.max(0,now()-copyBegan);
                if(format===1){
                    // Indexed display is still read from current coordinate
                    // RAM. Palette expansion belongs only to the framebuffer
                    // boundary; no decoded guest RAM is retained as a cache.
                    copyBegan=now();const palette=readBytes(paletteAddress,768),indexed=pixels;timing.frameCopyMs+=Math.max(0,now()-copyBegan);
                    const paletteBegan=now();pixels=new Uint8Array(b*c*4);stride=b*4;
                    for(let y=0;y<c;y++)for(let x=0;x<b;x++){
                        const color=indexed[y*d+x]*3,at=(y*b+x)*4;
                        pixels[at]=palette[color];pixels[at+1]=palette[color+1];pixels[at+2]=palette[color+2];pixels[at+3]=255;
                    }
                    timing.paletteMs+=Math.max(0,now()-paletteBegan);
                }
                // Pace completed frames. These waits belong to active guest
                // elapsed time; game logic independently schedules its tics
                // from the checkpointed active-millisecond device.
                if(!training&&!marker&&o.presentationHz){
                    const pacingBegan=now();
                    while(nextFrameAt!==null&&now()<nextFrameAt&&!o.shouldPause?.()&&clock()<deadline){
                        check();await new Promise(resolve=>setTimeout(resolve,Math.min(4,Math.max(1,nextFrameAt-now()))));
                    }
                    check();nextFrameAt=Math.max(now(),nextFrameAt??now())+1000/o.presentationHz;
                    timing.pacingWaitMs+=Math.max(0,now()-pacingBegan);
                }
                copyBegan=now();frame={sequence,width:b,height:c,stride,format:'rgba8',pixels,...(marker?{simulationMarker:true}:{})};
                if(clockEnabled===1)frame.gameTic=gameTic;
                const decision=o.onDecision?{schema:DOOM_DECISION_SCHEMA,observation:observation?structuredClone(observation):null,
                    frame:{...frame,pixels:frame.pixels.slice()}}:null,
                    displayed=!marker&&o.onFrame?(o.onDecision?{...frame,pixels:frame.pixels.slice()}:frame):null;
                timing.frameCopyMs+=Math.max(0,now()-copyBegan);
                if(displayed)hook(o.onFrame,displayed);
                if(decision){
                    // A checkpoint may end between console telemetry and its
                    // framebuffer. Permit one initial unpaired frame to reach
                    // the next fresh pair; no policy/action sees that frame.
                    if(!decision.observation&&missingObservationFrames===0&&decisionCount===0){missingObservationFrames++;}
                    else if(!decision.observation||decision.observation.sequence!==frame.sequence||decision.observation.gameTic!==frame.gameTic){
                        stopReason='OBSERVATION_UNAVAILABLE';break execution;
                    }else{
                    const response=await decide(decision);check();
                    if(response===pauseDecision||o.shouldPause?.()){stopReason='PAUSED';break execution;}
                    if(response===budgetDecision||clock()>=deadline){status='BUDGET';stopReason='BUDGET';break execution;}
                    decisionCount++;
                    if(response!==undefined){
                        need(response&&typeof response==='object'&&!Array.isArray(response)
                            &&Object.keys(response).every(key=>key==='events'||key==='stop')
                            &&(response.stop===undefined||typeof response.stop==='boolean'),'GEOMETRIC_GUEST_DECISION_INVALID');
                        const events=response.events??[];need(Array.isArray(events)&&events.length<=32,'GEOMETRIC_GUEST_INPUT_INVALID');
                        const nextKeys=new Set(agentKeys),captured=[];
                        for(const event of events){const key=event?.key,pressed=event?.pressed;
                            need(Number.isInteger(key)&&key>=0&&key<=65535&&typeof pressed==='boolean','GEOMETRIC_GUEST_KEY_INVALID');
                            if(humanKeys.has(key)){nextKeys.delete(key);continue;}
                            captured.push({key,pressed});if(pressed)nextKeys.add(key);else nextKeys.delete(key);
                        }
                        // Leave queue capacity for every AI-owned key release
                        // on pause, budget, file commit or a decision stop.
                        if(captured.length+nextKeys.size>e.key_slots()){stopReason='INPUT_BACKPRESSURE';break execution;}
                        check();if(o.shouldPause?.()){stopReason='PAUSED';break execution;}
                        for(const event of captured)need(e.enqueue_key(event.key,Number(event.pressed))===0,'GEOMETRIC_GUEST_KEY_QUEUE_FULL');
                        agentKeys.clear();for(const key of nextKeys)agentKeys.add(key);
                        if(response.stop){stopReason='DECISION';break execution;}
                    }
                }}
                if(capable){
                    if(training){
                        if(observation.execution[0]===0)pendingControl=4096;
                        else{
                            pendingTrainingMs=200;
                            if(previewMs&&(lastPreviewAt===null||now()-lastPreviewAt>=previewMs))pendingControl=4098;
                        }
                    }else if(observation.execution[0]===1)pendingControl=4097;
                }
            }
            if(reason===4){need(service===5&&b<=4096,'GEOMETRIC_GUEST_CONSOLE_INVALID');const text=new TextDecoder().decode(readBytes(a,b));
                if(text.startsWith(OBSERVATION_PREFIX)){
                    const next=parseDoomObservation(text);need(!observation||next.sequence>observation.sequence,'GEOMETRIC_GUEST_OBSERVATION_INVALID');observation=next;
                }else{consoleText=(consoleText+text).slice(-4096);hook(o.onConsole,consoleText);}}
            if(reason===5){need(service===6&&asset instanceof Uint8Array&&c<=1024*1024,'GEOMETRIC_GUEST_ASSET_REQUIRED');const count=Math.min(c,Math.max(0,asset.length-a));
                bytes(e.io_ptr(),count).set(asset.subarray(a,a+count));need(e.write_bytes(b,count)===0&&e.finish_asset(count)===0,'GEOMETRIC_GUEST_KERNEL_ASSET_WRITE');}
            if(reason===8){need(service===12,'GEOMETRIC_GUEST_FILE_COMMIT_INVALID');stopReason='FILE_COMMIT';break;}
            if(o.onProgress)hook(o.onProgress,{updates:e.retired_count()-initial,retiredInstructions:e.retired_count()-initial,attemptedInstructions:attempts(),
                rasterPixels:rasterPixels()-initialPixels,rasterCalls:rasterCalls()-initialCalls,
                governor:governor.status(),nativeMemoryBytes:e.memory.buffer.byteLength,...executionReceipt(),timings:{...timing,kernelMs,decisionWaitMs}});
            publish();
            if([2,3,6].includes(reason)&&!o.continuous){stopReason='YIELD';break;}
            if(o.untilPause||e.retired_count()-initial<limit){const yieldBegan=now();await task.yield();timing.yieldMs+=Math.max(0,now()-yieldBegan);}
        }
        check();releaseAgentKeys();sampleGuestClock?.(advanceGuestClock);check();
        const finalizeBegan=now();hook(o.onProgress,{updates:e.retired_count()-initial,retiredInstructions:e.retired_count()-initial,attemptedInstructions:attempts(),
            rasterPixels:rasterPixels()-initialPixels,rasterCalls:rasterCalls()-initialCalls,governor:governor.status(),
            nativeMemoryBytes:e.memory.buffer.byteLength,...executionReceipt(),timings:{...timing,kernelMs,decisionWaitMs},finalizing:true});
        primary.set(floats(e.primary_ptr(),primary.length));const pages=[],present=bytes(e.present_ptr(),4096);
        for(let index=0;index<model.machine.ramBytes/4096;index++)if(present[index])pages.push({index,positions:floats(e.page_ptr(index),3072).slice()});
        model.memory={schema:MEMORY_SCHEMA,byteLength:model.machine.ramBytes,pages};
        const admitted=await C.cloneModelAsync(model,{shouldCancel:()=>o.shouldCancel?.()});check();
        const processor=C.inspectProcessor(admitted),retiredInstructions=processor.retired-initial,wallMs=now()-began;
        timing.finalizeMs=Math.max(0,now()-finalizeBegan);
        if(processor.trapCode)stopReason=processor.trapCode===1?'HALTED':'TRAP';
        return {model:admitted,status,stopReason,fileCommit:stopReason==='FILE_COMMIT',processor,retiredInstructions,retired:retiredInstructions,attemptedInstructions:attempts(),
            pc:processor.pc,trapCode:processor.trapCode,trapValue:processor.trapValue,cpuMs:wallMs,transitions:attempts(),frame,observation:observation?structuredClone(observation):null,console:consoleText,
            pagedMemory:{...processor.pagedMemory,nativeMemoryBytes:e.memory.buffer.byteLength},
            rasterPixels:rasterPixels()-initialPixels,rasterCalls:rasterCalls()-initialCalls,governor:governor.status(),
            receipt:{backend:'compiled-xyz',retiredInstructions,fileCommit:stopReason==='FILE_COMMIT',attemptedInstructions:attempts(),requestedInstructions:o.untilPause?null:limit,...(o.untilPause?{untilPause:true}:{}),wallMs,kernelMs,instructionsPerSecondE2E:wallMs?retiredInstructions*1000/wallMs:0,
                rasterPixels:rasterPixels()-initialPixels,rasterCalls:rasterCalls()-initialCalls,governor:governor.status(),
                nativeMemoryBytes:e.memory.buffer.byteLength,decisionCount,decisionWaitMs,missingObservationFrames,releasedDecisionKeys,
                ...executionReceipt(),...timing,totalMs:now()-invocationBegan,
                gameTicsPerSecondE2E:wallMs?actualGameTics*1000/wallMs:0,
                coordinateWriteTimingScope:'Bounded coordinate operation: fresh observations, invocation-local forwarding, immediate RAM projection/verification and endpoint register/control commit; not separately timed'}};
    }finally{
        task.close();if(publicationPlan)V.releasePreparedOperation(publicationPlan);
        /* Dropping this private instance releases the sole live coordinate arena. */
    }
}
