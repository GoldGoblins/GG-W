/* Offline embedded LOGIKLABB view. Existing bundled Three.js and bounded local
 * compute worker; no site/runtime downloads or world/HUD. Geometry is an addressable model,
 * not a claim that visual relations multiply independent memory capacity. */
(async function () {
    'use strict';
    const $ = id => document.getElementById(id);
    let bridge = null, ready = false, failure = '', active = true, resumeWhenConnected=()=>{};
    let fireCommand=()=>{},cameraInput=()=>{};
    const nativeRequests=new Map(),nativePrefix=globalThis.crypto?.randomUUID?.()
        ??Date.now().toString(36)+Math.random().toString(36).slice(2);let nativeSequence=0;
    function nativeFinished(id,raw){const pending=nativeRequests.get(id);if(!pending)return;
        nativeRequests.delete(id);clearTimeout(pending.timeout);
        try{pending.resolve(JSON.parse(raw));}catch{pending.resolve({status:'ERROR',error:'CAUSAL_NATIVE_REPLY_INVALID'});}}
    const checkpointNotices=new Set(),checkpointWaiters=new Map();
    function checkpointReady(job){
        if(typeof job!=='string'||!/^[a-zA-Z0-9_.-]{1,128}$/.test(job))return;
        const waiting=checkpointWaiters.get(job);
        if(waiting){checkpointWaiters.delete(job);waiting(true);return;}
        checkpointNotices.add(job);if(checkpointNotices.size>8)checkpointNotices.delete(checkpointNotices.values().next().value);
    }
    function waitCheckpoint(job,remaining){
        if(checkpointNotices.delete(job))return Promise.resolve(true);
        return new Promise(resolve=>{let timeout;
            const finish=notified=>{clearTimeout(timeout);checkpointWaiters.delete(job);resolve(notified);};
            checkpointWaiters.set(job,finish);timeout=setTimeout(()=>finish(false),Math.max(0,remaining));
        });
    }
    function announce() { if (bridge) bridge.setReady(ready && !failure, failure); }
    if (typeof QWebChannel !== 'undefined' && window.qt && qt.webChannelTransport)
        new QWebChannel(qt.webChannelTransport, channel => {
            bridge = channel.objects.cloudBridge;
            const alignNavigation=()=>document.documentElement.style.setProperty('--navigation',
                Math.max(0,Number(bridge.navigationInset)||0)+'px');
            bridge.navigationInsetChanged?.connect(alignNavigation);
            alignNavigation();
            bridge.fireRequested?.connect(play=>fireCommand(play));
            bridge.cameraInput?.connect((...args)=>cameraInput(...args));
            const image=$('geom-context-image'),panel=image?.closest('.tool-panel');
            let insetFrame=0;
            function alignInset(){
                if(!panel||!bridge.imageOpen||!bridge.hdActive||insetFrame)return;
                insetFrame=requestAnimationFrame(()=>{
                    insetFrame=0;
                    if(!bridge.imageOpen||!bridge.hdActive)return;
                    const r=image.getBoundingClientRect(),clip=panel.getBoundingClientRect();
                    bridge.inset?.(r.x,r.y,r.width,r.height,clip.top,clip.bottom);
                });
            }
            if(panel){
                const watch=new ResizeObserver(alignInset);
                watch.observe(panel);watch.observe(image);
                panel.addEventListener('scroll',alignInset,{passive:true});
                window.addEventListener('resize',alignInset);
                bridge.hdActiveChanged?.connect(alignInset);
            }
            bridge.imageOpenChanged?.connect(()=>{
                if(!bridge.imageOpen)fireCommand(null);
                else alignInset();
            });
            if(bridge.nativeFinished?.connect)bridge.nativeFinished.connect(nativeFinished);
            if(bridge.checkpointReady?.connect)bridge.checkpointReady.connect(checkpointReady);
            if (ready || failure) announce();if(ready&&!failure)resumeWhenConnected();
        });
    try {
        const [THREE, math, merkle, workbenchModule, archive, dashboardModule,dynamicsModule,dynamicsViewModule,aiModule,matrixModule,geometryModule,clockModule,neuralModule,neuralViewModule,gpuClientModule,languageModule,languageViewModule,sceneModule,rotorModule,rotorGeometry,computerModule,computerViewModule,geometricModule,geometricCore,qwenModule,{cloudMaterial,createCloudLight}] = await Promise.all([
            import('../../knowledge-cell/vendor/three.module.js'),
            import('./RelationCloudMath.js'), import('./RelationCloudMerkle.js'),
            import('./RelationCloudWorkbench.js'), import('./RelationCloudArchive.js'),
            import('./RelationCloudDashboard.js'),import('./RelationCloudDynamicsWorkbench.js'),import('./RelationCloudDynamicsView.js'),import('./RelationCloudAIWorkbench.js'),import('./RelationCloudMatrixWorkbench.js'),import('./RelationCloudGeometry.js'),import('./RelationCloudClock.js'),import('./RelationCloudNeuralWorkbench.js'),import('./RelationCloudNeuralView.js'),import('./RelationCloudGPUClient.js'),import('./RelationCloudLanguageWorkbench.js'),import('./RelationCloudLanguageView.js'),import('./RelationCloudLanguageScene.js'),import('./RelationCloudRotorWorkbench.js'),import('./RelationCloudRotorGeometry.js'),import('./RelationCloudComputer.js'),import('./RelationCloudComputerView.js'),import('./RelationCloudGeometricWorkbench.js'),import('./RelationCloudGeometricComputer.js'),import('./RelationCloudQwenPanel.js'),import('./RelationCloudOmniLight.js')]);
        let model, snapshot, pointGeometry, pointMesh, referenceGeometry, referenceMesh;
        let shellGeometry, shellMesh, linkGeometry, linkMesh, trailGeometry, trailMesh, trailPoints, selected = 0;
        let cloudRadii = [], linkPairs = [], sceneRadius = 5, maxDistance = 60, pairTarget = 0;
        let trailPoses = [], viewDistribution = 'volume';
        let time = 0, playing = false, lastTick = 0, raf = 0, frames = 0;
        let geometryUpdates=0,motionOnlyFrames=0;
        let readResult = null, lastBundle = null, changed = true, busy = false;
        let archiveBytes=0;
        let modelRevision=0,snapshotRevision=-1;
        const packCache=merkle.createPackCache();
        const compactCacheLimit=512*1024,packEncoder=new TextEncoder();
        let lastCompact=null,lastPack=null;
        let workbench = null;
        let dynamics = null,dynamicsVisible=false,dynamicsSample=null;
        let rotor=null,dynamicsKind='rotor',rotorVisible=false;
        let computer=null,computerView=null,inspectorSection='advanced',inspectorTool='point';
        const admission=new Map();
        function systemBusy(owner=null){return busy||!!computer?.status().cleanupBlocked||!!computer?.status().active&&(!owner||!computer.owns(owner));}
        function guardSystem(){if(computer?.status().active||computer?.status().cleanupBlocked)throw new Error('Pausa den gemensamma körningen först.');}
        function requestGeometricDoom(installed){
            if(typeof installed!=='boolean')throw new Error('GEOMETRIC_COMMAND_INVALID');
            const state=computer.status();
            if(state.cleanupBlocked)throw new Error('COMPUTER_BUSY');
            if(state.active){
                if(state.task!=='geometric'||installed&&state.phase==='pausing')throw new Error('COMPUTER_BUSY');
                return installed?geometric.api.loadDoom():geometric.api.unloadDoom();
            }
            if(busy||liveComputers.size)throw new Error('COMPUTER_BUSY');
            if(!installed)return geometric.api.unloadDoom();
            if(state.task!=='geometric')computer.configure({task:'geometric',engine:'cpu'});
            // A launch gesture starts the existing owner with its requested
            // workload. No install-then-START sequence or unowned run.
            return computer.start('doom');
        }
        let ai=null,aiVisible=false,aiKind='geometric',neural=null,language=null,geometric=null,languagePresented=false;
        let matrix=null,matrixVisible=false,matrixMode='geometry32',geometryState=null,geometryTime=0;
        let geometryRevision=0,lastGeometryState=null,lastGeometryRevision=-1,lastGeometryTime=-1,sharedOwner='data',payloadStamp=null;
        const geometryClock=clockModule.createGeometryClock();
        let geometryClockOwner=null;
        let geometryMotionFrames=0,geometryMotionFrameBase=0;
        // A bounded view of verified working coordinates, never the source
        // adopted by observeModel(), checkpointing or another operator.
        let geometricPreview=null,geometricPreviewHold=null,geometricPreviewFrames=0,geometricTrail=[],geometricTrailPointId=-1;
        let geometricPhaseRenderFrames=0,lastDrawnGeometricPhase=0,geometricObservationReuses=0;
        let guestFramesRendered=0,guestFrameSequence=0;
        let guestScreen=null,guestContext=null,guestImage=null;const guestKeys=new Map();
        function ensureGuestScreen(){
            if(guestScreen)return guestScreen;
            guestScreen=document.createElement('canvas');guestScreen.id='guest-screen';guestScreen.tabIndex=0;
            guestScreen.setAttribute('aria-label','Doom i samma geometriska maskin. Klicka f?r tangentbordet.');
            guestContext=guestScreen.getContext('2d');$('stage').append(guestScreen);bindGuestKeys();return guestScreen;
        }
        function showGuestMode(value){
            if(value)ensureGuestScreen();else if(guestScreen){guestScreen.remove();guestScreen=null;guestContext=null;guestImage=null;}
            $('stage').classList.toggle('guest-active',!!value);
            placeComposer();
            if(value&&!guestFrameSequence){if(guestScreen.width!==320)guestScreen.width=320;if(guestScreen.height!==200)guestScreen.height=200;
                const ctx=guestContext;ctx.fillStyle='#000';ctx.fillRect(0,0,320,200);
                ctx.fillStyle='#b9b9b9';ctx.font='10px monospace';ctx.fillText('STARTA kör den geometriska datorn.',15,96);}
            if(!value){guestFrameSequence=0;guestKeys.clear();}resize();
        }
        function drawGuestFrame(value){
            if(!value){guestFrameSequence=0;if(guestScreen&&!guestScreen.hidden)showGuestMode(true);return;}
            ensureGuestScreen();
            if(value.format!=='rgba8'||!Number.isInteger(value.width)||value.width<1||value.width>320
                ||!Number.isInteger(value.height)||value.height<1||value.height>200||value.stride<value.width*4
                ||!(value.pixels instanceof Uint8Array)||value.pixels.length!==value.stride*value.height)throw new Error('GEOMETRIC_GUEST_FRAME_INVALID');
            if(guestScreen.width!==value.width)guestScreen.width=value.width;
            if(guestScreen.height!==value.height)guestScreen.height=value.height;
            if(!guestImage||guestImage.width!==value.width||guestImage.height!==value.height)guestImage=new ImageData(value.width,value.height);
            for(let y=0;y<value.height;y++)guestImage.data.set(value.pixels.subarray(y*value.stride,y*value.stride+value.width*4),y*value.width*4);
            guestContext.putImageData(guestImage,0,0);
            // Count canvas writes only; the browser may combine writes before
            // its next paint, so this is not a compositor frame count.
            guestFramesRendered++;guestFrameSequence=value.sequence;
        }
        const guestKey=event=>({ArrowLeft:172,ArrowUp:173,ArrowRight:174,ArrowDown:175,Control:157,Shift:182,Alt:184,
            Escape:27,Enter:13,Tab:9,Backspace:127,' ':32,w:173,s:175,a:172,d:174}[event.key]??(event.key.length===1?event.key.toLowerCase().charCodeAt(0):null));
        function bindGuestKeys(){for(const type of ['keydown','keyup'])guestScreen.addEventListener(type,event=>{
            if(document.activeElement!==guestScreen||!geometric?.status().guest.installed)return;
            const key=guestKey(event);if(key===null)return;event.preventDefault();if(event.repeat)return;
            try{
                if(type==='keydown'){if(guestKeys.has(event.code))return;const held=Array.from(guestKeys.values()).includes(key);guestKeys.set(event.code,key);if(!held)geometric.api.inputGuest({key,pressed:true});}
                else{guestKeys.delete(event.code);if(!Array.from(guestKeys.values()).includes(key))geometric.api.inputGuest({key,pressed:false});}
            }catch(error){notice(error.message||error);}
        });
        guestScreen.addEventListener('blur',()=>{for(const key of new Set(guestKeys.values()))try{geometric?.api.inputGuest({key,pressed:false});}catch{}guestKeys.clear();});}
        function geometryClockStatus(){return {...geometryClock.status(),time:geometryTime,owner:geometryClockOwner,
            renderedFrames:geometryMotionFrames-geometryMotionFrameBase,targetHz};}
        function stopGeometryClock(owner=null){
            if(owner&&geometryClockOwner&&owner!==geometryClockOwner)return geometryClockStatus();
            if(!geometryClock.status().running){geometryClockOwner=null;return geometryClockStatus();}
            const next=geometryClock.stop();
            geometryClockOwner=null;
            if(next!==geometryTime){geometryTime=next;time=next;invalidate();}
            return geometryClockStatus();
        }
        const geometryTrailPoint=new Float32Array(3);
        function isGeometryView(){return (matrixVisible||computer?.owns('matrix'))&&matrixMode==='geometry32';}
        function isNeuralView(){return aiVisible&&aiKind==='scalable'||!!computer?.owns('neural');}
        function isLanguageView(){return aiVisible&&aiKind==='language'||!!computer?.owns('language');}
        function isGeometricView(){return aiVisible&&aiKind==='geometric'||!!computer?.owns('geometric');}
        function isMotionView(){return true;}
        function sourceKind(){return 'shared';}
        function fitSourceCamera(){fitGeometryCamera();}
        function fitLanguageCamera(){
            target.set(0,0,0);sceneRadius=languageView.status().radius||2;
            maxDistance=Math.max(30,sceneRadius*12);distance=Math.max(4,sceneRadius/Math.sin(camera.fov*Math.PI/360)*1.12);
            camera.far=Math.max(100,maxDistance+sceneRadius*3);camera.updateProjectionMatrix();
        }
        function ensureGeometry(){if(!geometryState){geometryState=geometryModule.createGeometry(model,{normalize:true});syncPayloadGeometry({all:true});}return geometryState;}
        function syncPayloadGeometry(touched={}){
            if(!geometryState)return false;
            let changedPoints=false;
            const all=touched?.all||!payloadStamp||payloadStamp.phases.length!==model.count;
            const points=new Set(touched?.points||[]),clouds=new Set(touched?.clouds||[]);
            for(let i=0;i<model.count;i++){
                const at=i*3,c=Math.floor(i/model.pointsPerCloud),r=Math.hypot(geometryState.localPositions[at],geometryState.localPositions[at+1]);
                if(!all&&!points.has(i)&&!clouds.has(c)&&payloadStamp.phases[i]===model.phaseSymbols[i]&&payloadStamp.rates[i]===model.rateSymbols[i]
                    &&payloadStamp.carrierPhases[c]===model.carrierPhases[c]&&payloadStamp.carrierRates[c]===model.carrierRates[c])continue;
                const a=model.carrierPhases[c]+model.phases[i];
                changedPoints=true;
                geometryState.localPositions[at]=r*Math.cos(a);geometryState.localPositions[at+1]=r*Math.sin(a);
                geometryState.pointSpin.set([0,0,model.carrierRates[c]+model.rates[i]],at);
            }
            payloadStamp={phases:model.phaseSymbols.slice(),rates:model.rateSymbols.slice(),carrierPhases:model.carrierPhases.slice(),carrierRates:model.carrierRates.slice()};
            return changedPoints;
        }
        function sharedSnapshot(at=geometryTime,out=null,state=ensureGeometry(),codes=model,admitted=null){
            let result;
            if(admitted){
                // Produced locally by the full coordinate admission of this
                // exact phase. Copy its observation into render-owned buffers;
                // do not project the same2304points a second time.
                if(admitted.time!==at||admitted.clouds!==state.clouds||admitted.pointsPerCloud!==state.pointsPerCloud
                    ||admitted.phaseBits!==state.phaseBits)throw new Error('GEOMETRIC_OBSERVATION_STALE');
                result=out??{positions:new Float32Array(state.count*3),references:new Float32Array(state.clouds*9),
                    pose:{centers:new Float32Array(state.clouds*3),frames:new Float32Array(state.clouds*9)}};
                const pairs=[[result.positions,admitted.positions,state.count*3],[result.references,admitted.references,state.clouds*9],
                    [result.pose.centers,admitted.pose?.centers,state.clouds*3],[result.pose.frames,admitted.pose?.frames,state.clouds*9]];
                for(const [to,from,length] of pairs){
                    if(!(to instanceof Float32Array)||!(from instanceof Float32Array)||to.length!==length||from.length!==length
                        ||to.buffer===from.buffer||!from.every(Number.isFinite))throw new Error('GEOMETRIC_OBSERVATION_INVALID');
                    to.set(from);
                }
                for(const field of ['time','clouds','pointsPerCloud','phaseBits'])result[field]=admitted[field];
                geometricObservationReuses++;
            }else result=geometryModule.observeGeometry(state,at,out);
            const F=result.pose.frames,C=result.pose.centers;
            // The payload decoder observes the same carrier references. Their
            // phase rotation is public, not a second set of particle positions.
            for(let c=0;c<model.clouds;c++){
                const f=c*9,b=c*3,a=codes.carrierPhases[c]+codes.carrierRates[c]*at;
                for(let d=0;d<3;d++)result.references[f+3+d]=C[b+d]+1.3*(F[f+d]*Math.cos(a)+F[f+3+d]*Math.sin(a));
            }
            result.revision=geometryRevision;return result;
        }
        function captureRotorGeometry(){
            // observeGeometry returns owned arrays. Never hand a renderer's
            // mutable frame buffers to an asynchronous computation.
            return sharedSnapshot();
        }
        function publishRotorGeometry(words,layout,{bits,noise,revision}){
            if(revision!==geometryRevision)throw new Error('ROTOR_SHARED_STATE_CHANGED');
            const state=ensureGeometry(),localPositions=rotorGeometry.projectLocal(words,layout,bits);
            const candidate={...state,localPositions,pointSpin:new Float32Array(state.count*3)};
            // Validate and read the complete prospective state before changing
            // the authoritative scene. Preserve cloud poses, clock and IDs.
            geometryModule.storageBytes(candidate);
            const observed=sharedSnapshot(geometryTime,null,candidate),decoded=rotorGeometry.read(observed,{bits,noise});
            if(decoded.words.length!==words.length||decoded.words.some((v,i)=>v!==words[i]))throw new Error('ROTOR_PUBLISH_CODEC_MISMATCH');
            if(decoded.diagnostics.minMargin<4)throw new Error('ROTOR_PUBLISH_MARGIN_UNSAFE');
            geometryState=candidate;geometryRevision++;snapshotRevision=-1;sharedOwner='rotor';
            updateGeometry();invalidate();return {diagnostics:decoded.diagnostics,revision:geometryRevision,time:geometryTime};
        }
        function observePayloadState(candidate,at){
            ensureGeometry();
            if(candidate===model){
                if(syncPayloadGeometry()){geometryRevision++;snapshotRevision=-1;}
                return sharedSnapshot(at);
            }
            // Prospective GPU verification is read-only. Its private copy must
            // use the candidate symbols without changing the displayed state.
            const state=sceneModule.captureScene(geometryState,geometryTime).geometry;
            for(let i=0;i<model.count;i++){
                const c=Math.floor(i/model.pointsPerCloud),p=i*3;
                if(candidate.phaseSymbols[i]===model.phaseSymbols[i]&&candidate.rateSymbols[i]===model.rateSymbols[i])continue;
                const r=Math.hypot(state.localPositions[p],state.localPositions[p+1]),a=candidate.carrierPhases[c]+candidate.phases[i];
                state.localPositions[p]=r*Math.cos(a);state.localPositions[p+1]=r*Math.sin(a);
                state.pointSpin.set([0,0,candidate.carrierRates[c]+candidate.rates[i]],p);
            }
            return sharedSnapshot(at,null,state,candidate);
        }
        function restoreSharedScene(value){
            const next=sceneModule.cloneScene(value),g=next.geometry;
            const resize=g.count!==model.count||g.clouds!==model.clouds||g.pointsPerCloud!==model.pointsPerCloud||g.phaseBits!==model.phaseBits
                ||!model.motion||g.centerCloud!==model.motion.centerCloud;
            const motionChanged=!model.motion||g.centerCloud!==model.motion.centerCloud
                ||['spin','orbit'].some((key)=>g[key==='spin'?'cloudSpin':'cloudOrbit'].some((v,i)=>v!==model.motion[key][i]));
            const replacement=resize?math.createModel({clouds:g.clouds,pointsPerCloud:g.pointsPerCloud,phaseBits:g.phaseBits,
                seed:model.seed,layout:'central',distribution:'volume'}):model;
            // Public motion controls must validate against the restored center
            // and preserve its other axes, including scenes imported from grid.
            replacement.motion={schema:'gg.relation-cloud.motion.v1',centerCloud:g.centerCloud,
                spin:g.cloudSpin.slice(),orbit:g.cloudOrbit.slice()};
            stopGeometryClock();playing=false;
            if(resize){
                // Loading a complete model explicitly installs its topology.
                // Do not call configure(): it would cancel this admitted load.
                languagePresented=false;languageView.setVisible(false);neuralView.setVisible(false);dynamicsView.dispose();dynamicsSample=null;
                model=replacement;selected=Math.min(selected,model.count-1);pairTarget=Math.min(pairTarget,model.count-1);viewDistribution='volume';
                payloadStamp=null;lastBundle=null;readResult=null;archiveBytes=0;syncConfig();
            }
            geometryState=g;geometryTime=next.time;time=geometryTime;
            rotor?.invalidate();
            if(motionChanged){lastBundle=null;archiveBytes=0;}
            // The restored points are authoritative. Establish the compatibility
            // archive baseline without re-encoding them from unrelated labels.
            payloadStamp={phases:model.phaseSymbols.slice(),rates:model.rateSymbols.slice(),carrierPhases:model.carrierPhases.slice(),carrierRates:model.carrierRates.slice()};
            if(resize)rebuildGeometry();
            geometryClock.reset(geometryTime);geometryRevision++;snapshotRevision=-1;sharedOwner='language';updateGeometry();invalidate();
        }
        function clearGeometricMemorySample(){
            guestPointMesh.visible=false;guestPointMesh.material.size=8;guestPointMesh.material.opacity=.86;
            const position=guestPointGeometry.attributes.position;
            if(position?.array){position.array.fill(0);position.needsUpdate=true;}
            guestPointGeometry.setDrawRange(0,0);
        }
        function styleGeometricMemorySample(sample){
            const count=sample.positions.length/3,registers=sample.source==='geometric-registers';
            let attribute=guestPointGeometry.attributes.color;
            if(!attribute||attribute.array.length!==count*3){
                attribute=new THREE.BufferAttribute(new Float32Array(count*3),3);
                guestPointGeometry.setAttribute('color',attribute);
            }
            const color=new THREE.Color();
            for(let i=0;i<count;i++)color.set(registers?cloudColor(sample.clouds[i]):theme.orange).toArray(attribute.array,i*3);
            attribute.needsUpdate=true;
            guestPointMesh.material.size=registers?13:8;
            // Held observations remain visible, but do not impersonate work.
            guestPointMesh.material.opacity=geometricPreviewHold===null?.86:.18;
        }
        function geometricMemorySample(event,drawPositions){
            const registers=event.source==='geometric-registers'||Object.hasOwn(event,'registerSample'),sample=registers?event.registerSample:event.pagedSample;
            if(!sample){if(registers)throw new Error('GEOMETRIC_REGISTER_SAMPLE_INVALID');return null;}
            const positions=sample.positions,count=positions instanceof Float32Array?positions.length/3:-1,
                full=(value,type,length)=>value instanceof type&&value.buffer instanceof ArrayBuffer&&value.length===length
                    &&value.byteOffset===0&&value.buffer.byteLength===value.byteLength;
            if(!Number.isInteger(count)||count<0||count>256||!full(positions,Float32Array,count*3)||!positions.every(Number.isFinite))
                throw new Error(registers?'GEOMETRIC_REGISTER_SAMPLE_INVALID':'GEOMETRIC_PAGED_SAMPLE_INVALID');
            if(registers){
                if(event.source!=='geometric-registers'||event.verified!==true
                    ||!['EMBED','ATTENTION','FFN','OUTPUT','LOSS','BACKWARD','ACCUMULATE','DOMAIN','BALANCE','UPDATE'].includes(event.phase)
                    ||!full(sample.addresses,Uint32Array,count)||!full(sample.clouds,Uint8Array,count)
                    ||!sample.clouds.every(value=>value<9))throw new Error('GEOMETRIC_REGISTER_SAMPLE_INVALID');
                for(const name of ['virtualTransitions','registerBytes','registerCacheBytes','observedScalars','aiSteps'])if(Object.hasOwn(event,name)
                    &&(!Number.isSafeInteger(event[name])||event[name]<0))throw new Error('GEOMETRIC_REGISTER_EVENT_INVALID');
            }
            // Validate first, then take one owned copy. Reuse the draw buffer
            // only when it is independent of the caller's packet.
            const owned=drawPositions?.length===positions.length&&drawPositions.buffer!==positions.buffer
                ?drawPositions:new Float32Array(positions.length);
            owned.set(positions);
            return registers?{source:event.source,positions:owned,addresses:sample.addresses.slice(),clouds:sample.clouds.slice()}
                :{source:'geometric-paged-memory',positions:owned};
        }
        function installGeometricScene(value,{preserveWorkingPreview=false}={}){
            // The learner's coordinate cells are the actual shared point store.
            // Install its own time; an unrelated clock must not impersonate
            // learning. Trial frames are disposable render inputs only.
            // A save ACK installs its immutable retained head. One verified
            // next trial can already be running from that exact head; keep
            // its disposable render input without making it canonical.
            const g=value.geometry,preview=geometricPreview?.scene;
            const keep=preserveWorkingPreview&&geometricPreview?.source!=='geometric-registers'
                &&geometricPreview?.workId===preserveWorkingPreview&&preview?.time===value.time&&preview.geometry.count===g.count
                &&preview.geometry.clouds===g.clouds&&preview.geometry.pointsPerCloud===g.pointsPerCloud
                &&['centers','frames','orientations','cloudSpin','cloudOrbit'].every(key=>
                    preview.geometry[key].every((v,i)=>Object.is(v,g[key][i])));
            if(!keep){geometricPreview=null;geometricPreviewHold=null;geometricTrail=[];clearGeometricMemorySample();}
            restoreSharedScene(value);languagePresented=false;languageView.setVisible(false);
            sharedOwner='geometric';
            syncSceneSource();invalidate();
        }
        function showGeometricPhase(event){
            if(!event){geometricPreview=null;geometricPreviewHold=null;geometricTrail=[];lastGeometryState=null;clearGeometricMemorySample();invalidate();return;}
            if(!active||document.hidden||!isGeometricView()){showGeometricPhase(null);return;}
            if(event.verified!==true||!event.scene){showGeometricPhase(null);throw new Error('GEOMETRIC_PREVIEW_UNVERIFIED');}
            const g=event.scene.geometry;
            if(g.count!==model.count||g.clouds!==model.clouds||g.pointsPerCloud!==model.pointsPerCloud){showGeometricPhase(null);return;}
            const current=guestPointGeometry.attributes.position;
            let sample;
            try{sample=geometricMemorySample(event,current?.array);}catch(error){showGeometricPhase(null);throw error;}
            if(geometricPreview?.scoringLabel!==event.scoringLabel||event.updates<(geometricPreview?.updates??0))geometricTrail=[];
            geometricPreview=sample?.source==='geometric-registers'?{...event,registerSample:sample}:event;
            geometricPreviewHold=null;geometricPreviewFrames++;
            if(sample){
                if(current?.array===sample.positions)current.needsUpdate=true;
                else guestPointGeometry.setAttribute('position',new THREE.BufferAttribute(sample.positions,3));
                guestPointGeometry.setDrawRange(0,sample.positions.length/3);guestPointGeometry.computeBoundingSphere();
                styleGeometricMemorySample(sample);guestPointMesh.visible=sample.positions.length>0;
            }else clearGeometricMemorySample();
            invalidate();
        }
        function holdGeometricPhase(reason){
            if(!geometricPreview||geometricPreviewHold===reason)return;
            // A held trial is still independently verified, but is neither a
            // new calculation nor the retained checkpoint. Do not count it.
            geometricPreviewHold=reason;invalidate();
            if(guestPointMesh.visible)guestPointMesh.material.opacity=.18;
        }
        function geometricCapacity(required){
            if(!Number.isInteger(required)||required<1||required>8192)throw new Error('GEOMETRIC_CAPACITY_EXCEEDED');
            const current=sceneModule.captureScene(ensureGeometry(),geometryTime);
            if(current.geometry.count>=required)return current;
            // Nine equal clouds top out at8190 points. Use a final partial
            // preset rather than rounding legitimate requests past the limit.
            const clouds=9,pointsPerCloud=Math.min(Math.ceil(required/clouds/32)*32,Math.floor(8192/clouds));
            if(clouds*pointsPerCloud>8192)throw new Error('GEOMETRIC_CAPACITY_EXCEEDED');
            const template=math.createModel({clouds,pointsPerCloud,phaseBits:model.phaseBits,seed:model.seed,layout:'central',distribution:'volume'});
            const geometry=geometryModule.createGeometry(template,{normalize:true});
            if(current.geometry.clouds===clouds){
                for(const key of ['centers','frames','orientations','cloudSpin','cloudOrbit'])geometry[key].set(current.geometry[key]);
                geometry.centerCloud=current.geometry.centerCloud;
            }
            // This is an uncommitted template. The core remaps old memory cells
            // and validates the growth candidate before it can be published.
            return sceneModule.captureScene(geometry,current.time);
        }
        function publishShared({positions,pointIds,role}){
            if(!(positions instanceof Float32Array)||positions.length!==pointIds?.length*3||pointIds.length>model.count)
                throw new Error('SHARED_POINT_CAPACITY_EXCEEDED');
            const state=ensureGeometry(),pose=sharedSnapshot().pose,local=new Float32Array(positions.length),seen=new Set();
            for(let i=0;i<pointIds.length;i++){
                const id=pointIds[i];if(!Number.isInteger(id)||id<0||id>=state.count||seen.has(id))throw new Error('SHARED_POINT_ID_INVALID');seen.add(id);
                const c=Math.floor(id/state.pointsPerCloud),f=c*9,b=c*3,at=i*3;
                for(let a=0;a<3;a++){
                    let value=0;for(let d=0;d<3;d++)value+=pose.frames[f+a*3+d]*(positions[at+d]-pose.centers[b+d]);
                    if(!Number.isFinite(value))throw new Error('SHARED_POSITION_INVALID');local[at+a]=value;
                }
                const radius=Math.hypot(...local.subarray(at,at+3));if(radius>1.00002)throw new Error('SHARED_POSITION_OUTSIDE_CLOUD');
                if(radius>1)for(let a=0;a<3;a++)local[at+a]/=radius;
            }
            // Validate every write before changing the canonical point store.
            for(let i=0;i<pointIds.length;i++){
                state.localPositions.set(local.subarray(i*3,i*3+3),pointIds[i]*3);state.pointSpin.fill(0,pointIds[i]*3,pointIds[i]*3+3);
            }
            sharedOwner=role;geometryRevision++;snapshotRevision=-1;sharedSnapshot(geometryTime,snapshot);
            if(pointGeometry){pointGeometry.attributes.position.needsUpdate=true;referenceGeometry.attributes.position.needsUpdate=true;}
            invalidate();return {revision:geometryRevision,time:geometryTime};
        }
        function fitGeometryCamera(){
            const state=ensureGeometry();target.set(0,0,0);sceneRadius=1.2;
            for(let c=0;c<model.clouds;c++)sceneRadius=Math.max(sceneRadius,Math.hypot(...state.centers.subarray(c*3,c*3+3))+1.2);
            maxDistance=Math.max(60,sceneRadius*12);distance=Math.max(6,sceneRadius/Math.sin(camera.fov*Math.PI/360)*(model.clouds===9?1:1.12));
            camera.far=Math.max(200,maxDistance+sceneRadius*3);camera.updateProjectionMatrix();
        }
        function fitDataCamera(){
            const pose=math.posesAt(model,time),box=new THREE.Box3();
            for(let c=0;c<model.clouds;c++){
                const center=new THREE.Vector3().fromArray(pose.centers,c*3),r=Math.max(1.3,cloudRadii[c]);
                box.expandByPoint(center.clone().addScalar(r));box.expandByPoint(center.clone().addScalar(-r));
            }
            box.getCenter(target);sceneRadius=box.getSize(new THREE.Vector3()).length()/2+.2;
            if(model.motion){
                const origin=new THREE.Vector3().fromArray(model.centers,model.motion.centerCloud*3);
                for(let c=0;c<model.clouds;c++)sceneRadius=Math.max(sceneRadius,target.distanceTo(origin)
                    +new THREE.Vector3().fromArray(model.centers,c*3).distanceTo(origin)+Math.max(1.3,cloudRadii[c])+.2);
            }
            maxDistance=Math.max(40,sceneRadius*12);distance=Math.max(6,sceneRadius/Math.sin(camera.fov*Math.PI/360)*1.12);
            camera.far=Math.max(200,maxDistance+sceneRadius*3);camera.updateProjectionMatrix();
            if(pointGeometry)pointGeometry.boundingSphere=new THREE.Sphere(target.clone(),sceneRadius);
            if(referenceGeometry)referenceGeometry.boundingSphere=new THREE.Sphere(target.clone(),sceneRadius);
        }
        const liveComputers=new Set();
        function continuous(kind,value){if(value)liveComputers.add(kind);else{
            liveComputers.delete(kind);if(['matrix','neural','rotor','geometric'].includes(kind))stopGeometryClock(kind);
        }$('build').disabled=busy||liveComputers.size>0||!!computer?.status().active;computerView?.refresh();syncPlay();invalidate();}
        let dashboard = null, targetHz = 60;
        const framePacer=clockModule.createFramePacer();
        const theme = {base:'#111111',canvas:'#101010',panel:'#161616',raised:'#202020',
            hover:'#272727',selected:'#303030',line:'#383838',edge:'#6a6a6a',bright:'#eeeeee',
            text:'#d8dee9',muted:'#a8a8a8',dim:'#858585',accent:'#87afd7',info:'#87afd7',
            positive:'#87af87',warning:'#d7d787',negative:'#d78787',blue:'#87afd7',cyan:'#87afaf',
            purple:'#af87d7',orange:'#d7af87',pink:'#d787af',
            clouds:['#87afd7','#87afaf','#af87d7','#d78787','#d7af87','#87af87','#d7d787','#d787af']};
        let yaw = .51, pitch = .135, distance = 15, lastInspector = 0;
        const canvas = $('scene'), stage = $('stage');
        const viewport=$('cloud-view'),sceneFrame=$('scene-frame'),composer=$('scene-composer');
        const dockChat=matchMedia('(max-width:680px), (max-height:400px)');
        function placeComposer(){
            const narrow=dockChat.matches;
            const parent=narrow?document.querySelector('.tools'):stage.parentElement;
            if(composer.parentElement!==parent)parent.appendChild(composer);
        }
        dockChat.addEventListener('change',placeComposer);
        function focusScene(on){
            viewport.classList.toggle('focus-scene',on);
            const button=$('scene-focus');
            button.setAttribute('aria-pressed',String(on));
            button.textContent=on?'VISA ALLT':'FOKUS';
            button.title=on?'Visa paneler och mätare (Esc)':'Dölj paneler och mätare';
        }
        document.addEventListener('omni-signal',()=>{if(isGeometricView()&&light.changed())schedule();});
        $('scene-focus').addEventListener('click',()=>focusScene(!viewport.classList.contains('focus-scene')));
        document.addEventListener('keydown',event=>{
            if(event.key==='Escape'&&!event.defaultPrevented&&event.target!==guestScreen)focusScene(false);
        });
        $('metric-details').addEventListener('click',event=>{
            const expanded=viewport.classList.toggle('expanded-metrics');
            event.currentTarget.setAttribute('aria-expanded',String(expanded));
            event.currentTarget.textContent=expanded?'Dölj detaljer':'Visa detaljer';
        });
        const presentationContext=canvas.getContext('webgl2',{alpha:true,antialias:false,
            powerPreference:'high-performance',desynchronized:true});
        const renderer = new THREE.WebGLRenderer({canvas, context:presentationContext, antialias: false, alpha: true,
            powerPreference: 'high-performance'});
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
        renderer.setClearColor(0x000000, 0);
        const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(42, 1, .05, 200);
        const cloudGroup = new THREE.Group(); scene.add(cloudGroup);
        const light=createCloudLight(THREE,cloudGroup,$('omni-probe'));
        const guestPointGeometry=new THREE.BufferGeometry();guestPointGeometry.setAttribute('position',new THREE.BufferAttribute(new Float32Array(0),3));
        function geometricMemoryMaterial(){
            const material=new THREE.PointsMaterial({color:0xffffff,size:13,sizeAttenuation:false,vertexColors:true,
                transparent:true,opacity:.86,depthWrite:false,blending:THREE.AdditiveBlending,toneMapped:false});
            // One existing point draw: a soft radial halo and a bright centre,
            // with no postprocessing, texture, animation clock or extra cells.
            material.onBeforeCompile=shader=>{
                shader.fragmentShader=shader.fragmentShader.replace('#include <color_fragment>',`#include <color_fragment>
                    float workRadius=length(gl_PointCoord-vec2(0.5))*2.0;
                    if(workRadius>=1.0)discard;
                    float workHalo=exp(-5.5*workRadius*workRadius)*(1.0-smoothstep(0.72,1.0,workRadius));
                    float workCore=exp(-64.0*workRadius*workRadius);
                    diffuseColor.rgb=mix(diffuseColor.rgb,vec3(1.0),0.72*workCore);
                    diffuseColor.a*=min(1.0,workHalo+0.45*workCore);`);
            };
            material.customProgramCacheKey=()=> 'gg-geometric-register-glow-v1';
            return material;
        }
        const guestPointMesh=new THREE.Points(guestPointGeometry,geometricMemoryMaterial());
        guestPointMesh.visible=false;cloudGroup.add(guestPointMesh);
        const dynamicsView=dynamicsViewModule.createDynamicsView({THREE,group:cloudGroup,
            model:()=>model,time:()=>time,theme:()=>theme,
            sharedSnapshot:()=>snapshot,publishShared,
            onSelection(p){$('dynamics-selection').textContent='Punkt '+p.index+' · moln '+(p.cloud+1)
                +' · '+p.angleDegrees.toFixed(2)+'°'+(p.pinned?' · fixerad indata':'')
                +'\nXYZ  '+p.position.map(x=>x.toFixed(3)).join(' / ')
                +(p.links?'\nKopplad till '+p.links.join(', '):'\nPåverkas av molnens gemensamma fält');
                if(Number.isInteger(p.pointId)){selected=p.pointId;$('selection').value=String(selected);$('matrix-row').value=String(selected);}}});
        const neuralView=neuralViewModule.createNeuralView({THREE,group:cloudGroup,
            geometry:()=>ensureGeometry(),theme:()=>theme,
            sharedSnapshot:()=>snapshot,publishShared,
            onSelection(p){if($('neural-weight-row'))$('neural-weight-row').value=String(p.index);
                if(Number.isInteger(p.pointId)){selected=p.pointId;$('selection').value=String(selected);$('matrix-row').value=String(selected);}}});
        const languageView=languageViewModule.createLanguageView({THREE,group:cloudGroup,theme:()=>theme,
            sharedSnapshot:()=>snapshot,
            onSelection(p){if(Number.isInteger(p.pointId)){selected=p.pointId;$('selection').value=String(selected);$('matrix-row').value=String(selected);updateInspector();invalidate();}
                notice('Punkt '+(p.pointId??p.index)+' · neuron '+p.index+' · aktivering '+p.activation.toFixed(4));}});
        const reducedMotion=window.matchMedia?.('(prefers-reduced-motion: reduce)');
        if(reducedMotion?.matches)$('work-motion').checked=false;
        dynamicsView.setWorkMotionEnabled($('work-motion').checked);
        function workMotionNote(){
            const value=dynamicsView.workMotionStatus(),note=$('work-motion-note');
            const shown=dynamicsView.hasWorkMotion();if(note.hidden===shown)note.hidden=!shown;
            const text=value.kind==='working'?'Beräknar · nodaktivitet':value.source==='input-result'
                ?'Visar indata → beräknat resultat':value.source==='verified-training'
                ?'Visar viktförändringen':'Visar senaste lägesändringen';
            if(note.textContent!==text)note.textContent=text;
        }
        const selectionGeometry = new THREE.BufferGeometry();
        selectionGeometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(30), 3));
        const selectionLines = new THREE.LineSegments(selectionGeometry,
            new THREE.LineBasicMaterial({color:0xf29778, transparent:true, opacity:.95}));
        scene.add(selectionLines);
        const couplingGeometry=new THREE.BufferGeometry();
        couplingGeometry.setAttribute('position',new THREE.BufferAttribute(new Float32Array(64*4*2*3),3).setUsage(THREE.DynamicDrawUsage));
        couplingGeometry.setDrawRange(0,0);
        const couplingLines=new THREE.LineSegments(couplingGeometry,new THREE.LineBasicMaterial({color:0xe9a45f,transparent:true,opacity:.45}));
        couplingLines.frustumCulled=false;scene.add(couplingLines);
        const selectedMesh = new THREE.Mesh(new THREE.IcosahedronGeometry(.075,1),
            new THREE.MeshBasicMaterial({color:0xf5c794,wireframe:true})); scene.add(selectedMesh);
        const raycaster = new THREE.Raycaster(); raycaster.params.Points.threshold = .12;
        const cursor = new THREE.Vector2(), target = new THREE.Vector3();
        function cloudColor(c) { return model.motion?.centerCloud===c?theme.bright:theme.clouds[c%theme.clouds.length]; }
        function setTheme(palette={}) {
            const valid=value=>typeof value==='string'&&/^#[0-9a-f]{6}$/i.test(value);
            for(const key of Object.keys(theme))if(key!=='clouds'&&valid(palette[key]))theme[key]=palette[key];
            if(Array.isArray(palette.clouds)&&palette.clouds.length&&palette.clouds.length<=32&&palette.clouds.every(valid))
                theme.clouds=[...palette.clouds];
            dashboard?.setTheme(theme);
            if(pointGeometry?.attributes.color) {
                const colors=pointGeometry.attributes.color.array,color=new THREE.Color();
                for(let i=0;i<model.count;i++)color.set(cloudColor(Math.floor(i/model.pointsPerCloud))).toArray(colors,i*3);
                pointGeometry.attributes.color.needsUpdate=true;
            }
            light.refreshColours();
            if(referenceMesh)referenceMesh.material.color.set(theme.warning);
            if(shellMesh)shellMesh.material.color.set(theme.blue);
            if(linkMesh)linkMesh.material.color.set(theme.cyan);
            if(trailMesh)trailMesh.material.color.set(theme.info);
            selectionLines.material.color.set(theme.orange);selectedMesh.material.color.set(theme.accent);
            couplingLines.material.color.set(theme.warning);
            if(geometricPreview?.registerSample)styleGeometricMemorySample(geometricPreview.registerSample);
            else if(guestPointMesh.visible)styleGeometricMemorySample({positions:guestPointGeometry.attributes.position.array});
            dynamicsView.retheme();
            neuralView.retheme?.();languageView.retheme();
            invalidate();
        }
        function setTargetHz(value) {
            if(![30,60,120].includes(value))throw new Error('Välj 30, 60 eller 120 Hz.');
            targetHz=value;framePacer.reset();$('target-hz').value=String(value);
            dashboard?.refresh();invalidate();return targetHz;
        }
        const formatBytes = n => n >= 1048576 ? (n/1048576).toFixed(2)+' MiB'
            : n >= 1024 ? (n/1024).toFixed(1)+' KiB' : n+' B';
        const plain = v => Object.fromEntries(Object.entries(v).filter(([k]) => k !== 'decoded'));
        function notice(value='') {
            const message=String(value).slice(0,300);
            $('notice').textContent=message;$('notice').title=message;
        }
        function updateCamera() {
            camera.position.copy(target).add(new THREE.Vector3(distance*Math.cos(pitch)*Math.sin(yaw),
                distance*Math.sin(pitch),distance*Math.cos(pitch)*Math.cos(yaw)));
            camera.lookAt(target);
        }
        function invalidate() { changed = true; schedule(); }
        function resize() {
            const w=Math.max(1,canvas.clientWidth),h=Math.max(1,canvas.clientHeight);
            const bounds=canvas.getBoundingClientRect();
            const area=stage.classList.contains('guest-active')?bounds:sceneFrame.getBoundingClientRect();
            // Shift the perspective into the unobstructed area. Picking and
            // drawing use the same camera and the entire canvas rectangle.
            const cx=area.left-bounds.left+area.width/2,cy=area.top-bounds.top+area.height/2;
            light.resize(w,h);
            const scale=renderer.getPixelRatio();
            if(canvas.width!==Math.floor(w*scale)||canvas.height!==Math.floor(h*scale))renderer.setSize(w,h,false);
            camera.zoom=Math.max(1,Math.min(area.width,area.height))/h;
            camera.setViewOffset(w,h,w/2-cx,h/2-cy,w,h);
            invalidate();
        }
        function releaseNode(mesh, geometry) {
            if (mesh) { cloudGroup.remove(mesh); mesh.material.dispose(); }
            if (geometry) geometry.dispose();
        }
        // These arrays are private view state, admitted by their factories,
        // publication/edit boundaries or the independent preview admission.
        // Reporting their current byte lengths adds no geometric evidence;
        // keep full validation at those boundaries and public captures.
        function geometryArrayBytes(state) {
            let bytes=0;
            for(const field of sceneModule.GEOMETRY_ARRAY_FIELDS)bytes+=state[field].byteLength;
            return bytes;
        }
        function geometricMemoryDetails(event=geometricPreview){
            if(event?.source!=='geometric-registers'||!event.registerSample)return null;
            const count=event.registerSample.positions.length/3,scalar=value=>Number.isSafeInteger(value)&&value>=0?value:null,
                transitions=scalar(event.virtualTransitions),registerBytes=scalar(event.registerBytes),registerCacheBytes=scalar(event.registerCacheBytes),observedScalars=scalar(event.observedScalars);
            return {source:'geometric-registers',executor:'CPU',stage:event.phase,trial:true,retained:false,points:count,
                virtualTransitions:transitions,registerBytes,registerCacheBytes,observedScalars,
                description:'ARBETSPROV · CPU · '+event.phase+' · '+count+' geometriska registerceller'
                    +(transitions===null?'':' · '+transitions+' tillståndsövergångar')};
        }
        function renderBytes() {
            let bytes=0;
            for (const g of [pointGeometry, referenceGeometry, shellGeometry, linkGeometry, trailGeometry,guestPointGeometry,
                             selectionGeometry, couplingGeometry, selectedMesh.geometry]) {
                if (!g) continue;
                for (const a of Object.values(g.attributes)) bytes+=a.array.byteLength;
                if (g.index) bytes+=g.index.array.byteLength;
            }
            return bytes+light.bytes+dynamicsView.renderBytes()+neuralView.renderBytes()+languageView.renderBytes()+(!guestScreen||guestScreen.hidden?0:guestScreen.width*guestScreen.height*4);
        }
        function activeSample(){return dynamicsSample&&((aiVisible&&aiKind==='legacy16'&&dynamicsSample.request.mode==='ai')
            ||(dynamicsVisible&&dynamicsSample.request.mode!=='ai'))?dynamicsSample:null;}
        let lastSceneMetrics=-Infinity;
        function syncSceneMetrics(force=true){
            if(!model)return;
            const at=performance.now();if(!force&&at-lastSceneMetrics<100)return;
            lastSceneMetrics=at;
            // Resolve the complete active-view text before touching the DOM.
            // Generic defaults and specialized views may share labels, but
            // only their final value is written; no metric sample is cached.
            const metricText={},titles={};
            const geometricMetrics=isGeometricView()&&!!geometric;
            $('model-metrics').classList.toggle('geometric-metrics',geometricMetrics);
            document.body.classList.toggle('has-geometric-capacity',geometricMetrics);
            const memoryCard=$('virtual-memory-card'),workCard=$('virtual-work-card');
            if(memoryCard.hidden!==!geometricMetrics)memoryCard.hidden=!geometricMetrics;
            if(workCard.hidden!==!geometricMetrics)workCard.hidden=!geometricMetrics;
            if(!geometricMetrics)titles['per-point']='';
            const b=math.storageBytes(model),d=activeSample(),isAI=d?.request.mode==='ai';
            metricText['metric-symbol-label']=isAI?'AI · GEOMETRILÄGEN':d?'ROTORLÄGEN':'SYMBOLER';
            metricText['metric-packed-label']=d?'ROTORTILLSTÅND':'PACKAD DATA';
            metricText['payload']=d?(d.request.nodeCount*d.request.caseCount).toLocaleString('sv-SE')+' rotorer':b.payloadBits.toLocaleString('sv-SE')+' bit';
            metricText['per-point']=d?'360 vinkellägen · hela grader per rörelsesteg':(model.phaseBits+2)+' bit/punkt · '+model.count.toLocaleString('sv-SE')+' punkter';
            const extra=d?d.degrees.byteLength+d.positions.byteLength:0;
            let residentBytes=b.typedArrayBytes+extra;
            metricText['state-scope']=d?'Data + rotorarrayer · vybuffertar och JS-objekt tillkommer':'Varav facit '+formatBytes(b.truthBytes)+', referenser '+formatBytes(b.referenceBytes)+'.';
            metricText['packed']=formatBytes(d?d.degrees.byteLength:b.packedPayloadBytes);
            metricText['packed-scope']=d?'Uint32 · separat från datamolnets paket':'Samma fas- och hastighetssymboler';
            const receipt=d?(isAI?ai?.status().lastReceipt:dynamics?.status().lastReceipt):null,observation=$('dynamics-observation');
            let observationHidden=!d,observationText;
            const readout=receipt?.completedTicks===d?.completedTicks?receipt?.readout:null;
            observationText=isAI?(receipt?.readout?'Återkallat '+receipt.readout.text+' · '+(receipt.engine||'').toUpperCase():'Neuralt minne · redo'):!d?'':readout?(readout.value===null?'Svar ännu oavgjort':
                'Avläst svar '+readout.value+' · '+(readout.matches?'kontroll PASS':'avläsningsfel')+' · marginal '+readout.minMargin.toFixed(4))
                :receipt?.comparison?'Direkt / gemensamt fält · exakt samma slutlägen':'';
            const observationColor=readout?.matches===false?theme.negative:theme.positive;
            if(isGeometryView()){
                const bytes=geometryArrayBytes(ensureGeometry());
                const stateBytes=typeof bytes==='number'?bytes:bytes.typedArrayBytes;
                metricText['metric-symbol-label']='GEOMETRI · XYZ';
                metricText['payload']=model.count.toLocaleString('sv-SE')+' punkter';
                metricText['per-point']='Lokala lägen, XYZ-rörelse och klotens poser';
                residentBytes=b.typedArrayBytes+stateBytes;
                metricText['state-scope']='Data + geometrins arrayer; vy, JS/JSON och matrisarbete tillkommer';
                metricText['metric-packed-label']='GEOMETRITILLSTÅND';
                metricText['packed']=formatBytes(stateBytes);
                metricText['packed-scope']='Float32-arrayer · separat från datamolnets paket';
                observationHidden=false;observationText='Geometriklocka '+geometryTime.toFixed(3)+' s';
                if(geometryState.normalizationScale<1)observationText+=' · skalad kopia ×'+geometryState.normalizationScale.toPrecision(4);
            }
            if(isNeuralView()&&neural){
                const state=neural.status(),v=neuralView.status(),n=state.neurons||v.pointCount||0,p=state.factorCount||0;
                const modelBytes=state.modelBytes??state.model?.modelBytes??0;
                metricText['metric-symbol-label']='NEURONER · TRE LÄGEN';
                metricText['payload']=n.toLocaleString('sv-SE')+' neuroner';
                metricText['per-point']=p+' lärda faktorer · geometriska aktiveringar − / 0 / +';
                residentBytes=b.typedArrayBytes+geometryArrayBytes(ensureGeometry())+modelBytes;
                metricText['state-scope']='Data + geometri + neural modell; vy/referenser, JS och jobbminne tillkommer';
                metricText['metric-packed-label']='FAKTORER + NEURONER';
                metricText['packed']=formatBytes(modelBytes);
                metricText['packed-scope']='Lagrad faktorrepresentation; härledda vikter räknas vid behov';
                observationHidden=false;observationText='Bärargeometri '+geometryTime.toFixed(3)+' s · aktiveringarna läses relativt sina referenser';
            }
            if(isLanguageView()&&language){
                const state=language.status(),view=languageView.status(),h=view.hidden||state.hidden||0,bytes=(state.modelBytes||0)+(state.omni?.replayBytes||0)+(state.omni?.pendingBytes||0);
                const structured=state.curriculum&&state.curriculum!=='text';
                metricText['metric-symbol-label']=state.omni?'OMNI · CPU':structured?'LÄRANDE · CPU':'SPRÅKNÄT · CPU';metricText['payload']=h+' inre neuroner';
                metricText['per-point']=state.running?'Provtillstånd · kvarhållen modell '+state.hidden+' neuroner':(state.vocabulary||view.vocabulary||0)+(structured?' symboler · ':' tecken · ')+(state.context||view.context||0)+(structured?' indata per uppgift':' teckens kontext');
                residentBytes=b.typedArrayBytes+bytes+geometryArrayBytes(ensureGeometry());
                metricText['state-scope']='Data + gemensam geometri + modellens fångst; arbete, övningsdata och vy tillkommer';
                metricText['metric-packed-label']='MODELLDATA';metricText['packed']=formatBytes(bytes);
                metricText['packed-scope']='Vikter, geometri och hastigheter; sparad fil mäts under AI';
                observationHidden=false;observationText='Gemensam geometri '+geometryTime.toFixed(3)+' s · träningsfångst '+(view.captureTime??0).toFixed(3)+' s';
            }
            if(isGeometricView()&&geometric){
                const state=geometric.status();
                const uniqueParameters=state.sharedFeatures?state.language.parameterCount+state.parameterCount+2*state.sharedFeatures.width:state.language?.parameterCount;
                metricText['metric-symbol-label']='VIRTUELLT NÄT';metricText['payload']=state.language?uniqueParameters.toLocaleString('sv-SE')+' AI-parametrar':(state.hidden||16)+' neuroner';
                const usedPoints=state.memoryUsage?.usedPoints??state.requiredPoints??0;
                metricText['per-point']=state.language?(state.language.layers*state.language.ffn).toLocaleString('sv-SE')+' FFN-enheter · '+state.language.width+' dimensioner · '+state.language.layers+' block · FFN '+state.language.ffn+' · sex kunskapsområden'
                    +(state.language.factorRank?' · faktorrang '+state.language.factorRank:'')
                    +(state.sharedFeatures?' · delad inbäddning · '+(state.sharedNetwork?.connected?'aktiv koppling':'koppling förberedd'):'')
                    :(state.parameterCount||0).toLocaleString('sv-SE')+' parametrar · '+usedPoints.toLocaleString('sv-SE')+'/'+(state.worldPoints||model.count).toLocaleString('sv-SE')+' minnespunkter';
                titles['per-point']=state.language?(state.language.factorRank?state.language.factorParameterCount.toLocaleString('sv-SE')
                    +' faktorvärden tränas direkt i AI-projektionerna. Inbäddning och normer tillkommer. '
                    +state.language.effectiveParameterCount.toLocaleString('sv-SE')+' parametrar i motsvarande täta modell. '
                    :'')+'Aktiva AI-parametrar i samma klots viktminne. Antalet ökar när en större kandidat klarar kunskapsproven.'
                    :'Geometriskt kodad modell: '+state.axisBits+' bit per axel. Aktiva punkter behövs för modellens ord; återstående punkter är reserv.';
                const stored=geometryArrayBytes(ensureGeometry());
                const admitted=geometricPreview?.admittedObservation;
                const observationBytes=admitted?admitted.positions.byteLength+admitted.references.byteLength+admitted.pose.centers.byteLength+admitted.pose.frames.byteLength:0;
                // renderBytes already includes the shared register positions.
                const registers=geometricPreview?.source==='geometric-registers'?geometricPreview:null,
                    registerSampleBytes=registers?registers.registerSample.addresses.byteLength+registers.registerSample.clouds.byteLength:0,
                    registerWorkBytes=registers&&!registers.workerObserved?(registers.registerBytes??0)+(registers.registerCacheBytes??0):0;
                const previewBytes=(geometricPreview?geometryArrayBytes(geometricPreview.scene.geometry):0)+observationBytes+registerSampleBytes+registerWorkBytes;
                const workerInputBytes=(state.service?.workerInputArrayBytes??0)+(state.service?.causalWorkerArrayBytes??0);
                const retainedBytes=b.typedArrayBytes+stored+(state.modelBytes||0)+(state.guest?.assetBytes??0)+(state.guest?.kernelBytes??0)+(state.guest?.nativeMemoryBytes??0),
                    workingBytes=previewBytes+workerInputBytes+(state.textMemoryBytes??0)+(state.labBytes??0);
                residentBytes=retainedBytes+workingBytes;
                metricText['state-scope']='Behållet '+formatBytes(retainedBytes)+' · arbetskopior '+formatBytes(workingBytes);
                titles['state-scope']='Räknade scen-, modell- och programarrayer, laddat textminne med index, aktuell provvy, geometriska arbetsregister/cache, parent-underlag och senast rapporterade worker-källor/kandidater. Worker-register räknas en gång. Dolda Core-kopior, byggbuffertar, numeriska operander, checkpointens tillfälliga kopior, JS/runtime och GC-retinerat minne tillkommer.';
                const fileBytes=state.fileBytes||state.modelFile?.bytes||0;
                metricText['metric-packed-label']=fileBytes?'MODELLFIL · DISK':'SCENARRAYER · RAM';
                metricText['packed']=formatBytes(fileBytes||state.modelBytes||stored);
                metricText['packed-scope']=fileBytes?(state.modelFile?.matchesModel?'Sparad modell · faktisk filstorlek':'Senast sparade fil · ändringar finns i RAM'):'Modellens scenarrayer · ännu inte sparad';
                const usage=state.memoryUsage;
                if(usage){
                    const paged=state.pagedMemory,filesCapacity=usage.fileCapacityBytes??0,filesUsed=usage.fileUsedBytes??0,
                        capacityBytes=usage.capacityBits/8+(paged?.byteLength??filesCapacity),usedBytes=usage.usedBytes+(paged?.allocatedPayloadBytes??filesUsed),
                        freeBytes=capacityBytes-usedBytes,percent=100*usedBytes/capacityBytes,capacityBits=capacityBytes*8;
                    metricText['virtual-memory-value']=percent.toFixed(1)+' %';
                    metricText['virtual-memory-scope']=paged||filesCapacity?formatBytes(usedBytes)+' / '+formatBytes(capacityBytes)+' · ledigt '+formatBytes(freeBytes)
                        :(usage.usedBytes/1024).toFixed(2)+' / '+(capacityBytes/1024).toFixed(2)+' KiB · ledigt '+(freeBytes/1024).toFixed(2);
                    const meter=$('virtual-memory-meter');meter.setAttribute('aria-valuenow',percent.toFixed(3));
                    meter.dataset.usedBits=String(usedBytes*8);meter.dataset.capacityBits=String(capacityBits);
                    const workBytes=usage.workBytes+(usage.processorRamBytes??0)+(paged?.allocatedPayloadBytes??filesUsed),
                        controlBytes=usage.controlBytes+(usage.processorRegisterBytes??0)+(usage.processorControlBytes??0),
                        parts={weights:usage.weightsBytes*8,work:workBytes*8,control:controlBytes*8,free:freeBytes*8};
                    for(const [part,bits] of Object.entries(parts))meter.querySelector('[data-memory-part="'+part+'"]').style.width=(100*bits/capacityBits)+'%';
                    meter.title='Vikter '+formatBytes(usage.weightsBytes)+' · arbetsvärden/RAM '+formatBytes(workBytes)+' · register/styrning '+formatBytes(controlBytes)+' · ledigt '+formatBytes(freeBytes);
                    metricText['geom-capacity-details']='Kodad ordpool: '+usage.usedWords.toLocaleString('sv-SE')+' / '+usage.capacityWords.toLocaleString('sv-SE')+' ord · '+(100*usage.usedBits/usage.capacityBits).toFixed(1)+' %'
                        +'\nVikter '+formatBytes(usage.weightsBytes)+' · arbetsvärden/RAM '+formatBytes(workBytes)+' · register/styrning '+formatBytes(controlBytes)
                        +'\nLedigt '+formatBytes(freeBytes)+' · '+usage.usedPoints.toLocaleString('sv-SE')+' av '+usage.capacityPoints.toLocaleString('sv-SE')+' punkter används'
                        +(paged?'\nGäst-RAM '+formatBytes(paged.byteLength)+' · '+paged.allocatedPages+' koordinatsidor · '+formatBytes(paged.coordinateBytes)+' fysiska XYZ-arrayer':'')
                        +(filesCapacity?'\nSparfiler: '+formatBytes(filesUsed)+' kodade sidor / '+formatBytes(filesCapacity)+' · '+formatBytes(usage.fileCoordinateBytes)+' fysiska XYZ-arrayer':'');
                }
                const service=state.service,program=!service?.running&&state.lastReceipt?.operation==='GEOMETRISKT PROGRAM'?state.lastReceipt:null,
                    guestRun=service?.kind==='guest',programMode=state.programRunning||!!program||guestRun,
                    computeMs=guestRun?service.cpuMs??0:programMode?program?.elapsedMs??0:service?.cpuMs??0,
                    units=guestRun?service.retiredInstructions??0:programMode?program?.retiredInstructions??0:service?.attemptedUpdates??0;
                const workRate=computeMs>0?units*1000/computeMs:null;
                metricText['virtual-work-value']=workRate===null?'—':workRate.toFixed(1)+(programMode?' instr/s':state.language?' AI-steg/s':' SGD/s');
                metricText['virtual-work-scope']=guestRun?(Number.isFinite(service.frameHz)?service.frameHz.toFixed(1)+' bildleveranser/s':'')
                    +(Number.isFinite(service.gameTicHz)?' · '+service.gameTicHz.toFixed(1)+' spelsteg/s':'')
                    +' · '+units+' instruktioner · '+service.frames+' bildrutor'
                    +(service.rasterPixels&&computeMs>0?' · raster '+Math.round(service.rasterPixels*1000/computeMs).toLocaleString('sv-SE')+' pixlar/s':''):programMode?program?units+' slutförda programinstruktioner · förfluten kärntid':'Program arbetar · mätning efter körningen':computeMs>0?(service.attemptedUpdates||0)+' försökssteg · '+(state.language?.steps??state.steps??0)+' behållna totalt':'Slutförda prov · ännu ingen mätning';
                titles['virtual-work-card']=programMode?'Faktiskt slutförda programinstruktioner delat med förfluten kärntid inklusive koordinatavläsning och väntan. Inget fysiskt CPU/GPU-prestandamått.':'Faktiska SGD-steg i avslutade prov delat med förfluten kärntid inklusive validering och väntan. Ingen jämförelse mot en annan processor.';
                if(guestRun)titles['virtual-work-card']+=' Bildleveranser/s räknar slutförda gästbilder under de senaste två sekunderna. Spelsteg/s använder spelets egen stegräknare. Skärmens bildtakt är inte uppmätt; 3D-vyn mäts separat.';
                if(guestRun&&service.rasterCalls)titles['virtual-work-card']+=' Raster visar faktiskt behandlade pixlar i det geometriska minnet, inte fysisk GPU-prestanda.';
                if(guestRun&&service.governor)titles['virtual-work-card']+=' Automatiskt arbetsblock: '+service.governor.instructionLimit+' instruktioner / '+service.governor.pixelLimit+' rasterpixlar.';
                observationHidden=false;observationText=(state.language?state.language.steps+' gemensamma AI-steg · sex kunskapsområden i samma vikter':(state.steps||0)+' inlärningssteg · '+(state.transitions||0)+' geometriska lärövergångar')
                    +(state.processor?' · '+state.processor.retired+' slutförda programinstruktioner':'');
                const registerDetails=geometricMemoryDetails();
                if(registerDetails)observationText+=' · '+registerDetails.description;
                else if(geometricPreview)observationText+=' · '+(geometricPreviewHold?'SENASTE PROV · '+(geometricPreviewHold==='PREPARING'?'förbereder nästa':geometricPreviewHold==='AWAITING_SAVE'?'inväntar sparbesked':'avslutar pass'):'PROV: '+(geometricPreview.processor?'PROGRAM':geometricPreview.scoring?'VALIDERING':'TRÄNING'))+' / '+geometricPreview.phase
                    +' · '+(geometricPreview.processor?geometricPreview.retiredInstructions+' slutförda instruktioner':geometricPreview.updates+' SGD i arbetsgrenen');
                if(state.language&&service?.executionLane==='workers')observationText+=' · '+service.causalActiveWorkers+'/'+service.causalWorkerLimit+' bakgrundsarbetare aktiva';
            }
            if(rotorVisible&&rotor?.status().bound){
                const r=rotor.status();metricText['metric-symbol-label']='FASREGISTER';metricText['payload']=r.count.toLocaleString('sv-SE')+' punkter';
                metricText['per-point']=r.bits+' bit/punkt · '+(2**r.bits).toLocaleString('sv-SE')+' faslägen';
                residentBytes=b.typedArrayBytes+geometryArrayBytes(ensureGeometry())+r.codecLayoutBytes+r.cpuCheckpointBytes;
                metricText['state-scope']='Data + geometri + avläsningslayout + CPU-checkpoint; arbetskopior och JS tillkommer';
                metricText['metric-packed-label']='EXAKTA FASORD';metricText['packed']=formatBytes(r.phaseRegisterBytes);
                metricText['packed-scope']='Uint32-register; samma punkters kvantiserade lägen';
                observationHidden=false;observationText='Gemensam geometri '+geometryTime.toFixed(3)+' s · fasprogram '+(r.lastReceipt?.status??'REDO');
            }
            const network=isGeometricView()&&light.status();
            const legend=document.querySelectorAll('.legend span');
            const labels=network?['positiv länk','referens','negativ länk']:
                isLanguageView()?['neuroner','indata / utdata','aktivering']:['punkter','referens','vald relation'];
            legend[0].parentNode.classList.toggle('pulse-legend',!!network);
            legend.forEach((node,i)=>{if(node.textContent!==labels[i])node.textContent=labels[i];});
            metricText['scene-label']=(model.clouds===9?'8 + 1 MITTKLOT':model.clouds+' KLOT')+' · '+model.count.toLocaleString('sv-SE')+' GEMENSAMMA PUNKTER';
            if(network){
                metricText['scene-label']='OMNI · '+model.count.toLocaleString('sv-SE')+' PUNKTER · '+network.neurons+' NEURONER';
                titles['scene-label']='8 klot + mittklot · '+network.trits.toLocaleString('sv-SE')+' tritvikter · '+network.links.toLocaleString('sv-SE')+' länkar';
            }
            metricText['pair-count']=(model.count*(model.count-1)/2).toLocaleString('sv-SE')+' punktpar · en geometri för data, rörelse, matris och AI';
            const graphicsBytes=renderBytes();
            metricText['resident']=formatBytes(residentBytes);
            metricText['render-bytes']=formatBytes(graphicsBytes);
            metricText['lab-ram']=formatBytes(residentBytes+graphicsBytes);
            for(const [id,value] of Object.entries(metricText)){
                const node=$(id),text=String(value);
                if(node.textContent===text)continue;
                node.textContent=text;
                if(node.className==='value')node.title=text;
            }
            for(const [id,value] of Object.entries(titles)){
                const node=$(id),title=String(value);if(node.title!==title)node.title=title;
            }
            if(observation.hidden!==observationHidden)observation.hidden=observationHidden;
            if(observation.textContent!==observationText)observation.textContent=observationText;
            if(observation.style.color!==observationColor)observation.style.color=observationColor;
        }
        function syncGuides(){
            const useLines=$('links').checked&&!light.active;
            if(linkMesh)linkMesh.visible=useLines;
            selectionLines.visible=couplingLines.visible=useLines;
            selectedMesh.visible=!light.active;
            if(trailMesh)trailMesh.visible=$('trails').checked&&!light.active;
            if(trailPoints)trailPoints.visible=$('trails').checked&&light.active;
        }
        function runningPulses(){
            return liveComputers.has('geometric')&&$('work-motion').checked;
        }
        function syncSceneSource(redraw=true){
            if(!isGeometricView())showGeometricPhase(null);
            const enabled=!!activeSample(),learned=isNeuralView()||isLanguageView();
            if(pointMesh)pointMesh.visible=true;
            if(referenceMesh)referenceMesh.visible=true;
            syncGuides();
            dynamicsView.setVisible(enabled);neuralView.setVisible(isNeuralView());languageView.setVisible(isLanguageView()&&languagePresented);
            if(shellMesh)shellMesh.visible=true;$('play').disabled=busy||geometryClock.status().running;
            $('play').title='Gemensam geometriklocka. Träning och beräkningsjobb använder märkta, frysta fångster.';
            syncSceneMetrics();if(redraw)invalidate();
        }
        function showTool(key){
            if(computerView){computerView.activateLegacyTool(key);return;}
            applyInspector({section:'advanced',tool:key});
        }
        const qwen=qwenModule.createQwenPanel(()=>active&&!document.hidden,
            prompt=>geometric?.api.askLab(prompt),()=>active&&!document.hidden&&aiVisible&&aiKind==='geometric');
        function syncAdmissions(){
            if (!aiVisible || aiKind !== 'geometric') qwen.tutor.stop();
            const task=computer?.status().task||'rotor',managed=inspectorSection!=='advanced';
            const wanted={dynamics:dynamicsVisible,ai:aiVisible&&aiKind==='legacy16',
                neural:aiVisible&&aiKind==='scalable'||managed&&task==='neural'||!!computer?.owns('neural'),
                language:isLanguageView()||managed&&task==='language'||!!computer?.owns('language'),
                geometric:isGeometricView()||managed&&task==='geometric'||!!computer?.owns('geometric'),
                matrix:matrixVisible||managed&&task==='matrix'||!!computer?.owns('matrix'),
                rotor:rotorVisible||managed&&task==='rotor'||!!computer?.owns('rotor')};
            for(const [key,instance] of Object.entries({dynamics,ai,neural,language,geometric,matrix,rotor})){
                if(!instance||admission.get(key)===!!wanted[key])continue;
                admission.set(key,!!wanted[key]);
                try{instance.setVisible(!!wanted[key]);}catch(error){notice(error.message||String(error));}
            }
        }
        function applyInspector({section,tool:key,task}){
            inspectorSection=section;inspectorTool=key;
            placeComposer();
            if(section==='work'){
                if(task==='rotor')dynamicsKind='rotor';
                if(task==='neural')aiKind='scalable';if(task==='language')aiKind='language';
                if(task==='geometric')aiKind='geometric';
                $('ai-kind').value=aiKind;$('dynamics-kind').value=dynamicsKind;
                $('ai-legacy-controls').hidden=aiKind!=='legacy16';$('ai-scalable-controls').hidden=aiKind!=='scalable';$('ai-language-controls').hidden=aiKind!=='language';
                if($('geometric-lab'))$('geometric-lab').hidden=aiKind!=='geometric';
                $('dynamics-rotor-controls').hidden=dynamicsKind!=='rotor';$('dynamics-coupled-controls').hidden=dynamicsKind!=='coupled';
            }
            const wasSource=sourceKind();matrixVisible=key==='matrix';
            dynamicsVisible=key==='dynamics'&&dynamicsKind==='coupled';rotorVisible=key==='dynamics'&&dynamicsKind==='rotor';
            aiVisible=key==='ai';
            if(wasSource!==sourceKind())fitSourceCamera();
            syncAdmissions();
            if(wasSource!==sourceKind())snapshotRevision=-1;
            syncSceneSource();
        }
        function selectDynamicsKind(kind){
            if(!['rotor','coupled'].includes(kind))throw new Error('DYNAMICS_KIND_INVALID');
            if(kind!==dynamicsKind)guardSystem();
            if(kind!==dynamicsKind&&busy)throw new Error('Invänta pågående beräkning.');
            const shown=dynamicsVisible||rotorVisible;dynamicsKind=kind;$('dynamics-kind').value=kind;
            $('dynamics-rotor-controls').hidden=kind!=='rotor';$('dynamics-coupled-controls').hidden=kind!=='coupled';
            dynamicsVisible=shown&&kind==='coupled';rotorVisible=shown&&kind==='rotor';
            syncAdmissions();syncSceneSource();return kind;
        }
        function selectAIKind(kind){
            if(!['legacy16','scalable','language','geometric'].includes(kind))throw new Error('NEURAL_MODEL_KIND_INVALID');
            if(kind!==aiKind)guardSystem();
            if(kind===aiKind){$('ai-kind').value=kind;$('ai-legacy-controls').hidden=kind!=='legacy16';$('ai-scalable-controls').hidden=kind!=='scalable';$('ai-language-controls').hidden=kind!=='language';if($('geometric-lab'))$('geometric-lab').hidden=kind!=='geometric';return kind;}
            if(busy)throw new Error('Invänta pågående beräkning.');
            const wasSource=sourceKind();aiKind=kind;$('ai-kind').value=kind;
            $('ai-legacy-controls').hidden=kind!=='legacy16';$('ai-scalable-controls').hidden=kind!=='scalable';
            $('ai-language-controls').hidden=kind!=='language';
            if($('geometric-lab'))$('geometric-lab').hidden=kind!=='geometric';
            syncAdmissions();
            if(wasSource!==sourceKind())fitSourceCamera();
            snapshotRevision=-1;syncSceneSource();return kind;
        }
        // Fixed unit-circle coordinates only: no model state is cached here.
        // Plain immutable numbers belong to runtime bookkeeping, not the
        // model/render ArrayBuffer counters. The changing pose stays fresh.
        const boundsCircle=Object.freeze(Array.from({length:130},(_,i)=>{
            const a=Math.floor(i/2)*math.TAU/64;return i%2?Math.sin(a):Math.cos(a);
        }));
        function boundsLines(out=null,poseOverride=null) {
            const data=out||new Float32Array(model.clouds*3*64*2*3),pose=poseOverride||snapshot.pose||model;
            let offset=0;const motion=isMotionView();
            for(let c=0;c<model.clouds;c++){
                const p=c*3,f=c*9,radius=motion?1:cloudRadii[c],scale=radius*1.04;
                for(let plane=0;plane<3;plane++)for(let j=0;j<64;j++)for(let end=0;end<2;end++){
                    const k=(j+end)*2,cos=scale*boundsCircle[k],sin=scale*boundsCircle[k+1],
                        qx=plane===0?cos:plane===2?sin:0,
                        qy=plane===1?cos:plane===0?sin:0,
                        qz=plane===2?cos:plane===1?sin:0;
                    // Preserve the original axis accumulation order before
                    // Float32 storage, including zero components.
                    let x=pose.centers[p],y=pose.centers[p+1],z=pose.centers[p+2];
                    x+=pose.frames[f]*qx;y+=pose.frames[f+1]*qx;z+=pose.frames[f+2]*qx;
                    x+=pose.frames[f+3]*qy;y+=pose.frames[f+4]*qy;z+=pose.frames[f+5]*qy;
                    x+=pose.frames[f+6]*qz;y+=pose.frames[f+7]*qz;z+=pose.frames[f+8]*qz;
                    data[offset++]=x;data[offset++]=y;data[offset++]=z;
                }
            }
            return data;
        }
        function rebuildGeometry() {
            releaseNode(pointMesh,pointGeometry); releaseNode(referenceMesh,referenceGeometry);
            releaseNode(shellMesh,shellGeometry); releaseNode(linkMesh,linkGeometry);
            releaseNode(trailPoints,null);releaseNode(trailMesh,trailGeometry);
            cloudRadii = [];
            const box = new THREE.Box3();let orbitEnvelope=0;
            const anchor=model.motion?new THREE.Vector3().fromArray(model.centers,model.motion.centerCloud*3):null;
            for(let c=0;c<model.clouds;c++) {
                let radius = 0;
                for(let j=0;j<model.pointsPerCloud;j++) {
                    const i=c*model.pointsPerCloud+j;
                    radius=Math.max(radius,Math.hypot(model.radii[i],model.heights[i]));
                }
                cloudRadii.push(radius);
                const center=new THREE.Vector3().fromArray(model.centers,c*3), margin=Math.max(1.3,radius*1.04)+.1;
                if(anchor) {
                    const envelope=center.distanceTo(anchor)+margin;
                    orbitEnvelope=Math.max(orbitEnvelope,envelope);
                    box.expandByPoint(anchor.clone().addScalar(envelope));
                    box.expandByPoint(anchor.clone().addScalar(-envelope));
                }else {
                    box.expandByPoint(center.clone().addScalar(margin));
                    box.expandByPoint(center.clone().addScalar(-margin));
                }
            }
            if(anchor){target.copy(anchor);sceneRadius=orbitEnvelope;}
            else {box.getCenter(target);sceneRadius=box.getSize(new THREE.Vector3()).length()/2;}
            maxDistance=Math.max(40,sceneRadius*12);
            distance=Math.max(6,sceneRadius/Math.sin(camera.fov*Math.PI/360)*1.12);
            camera.far=Math.max(200,maxDistance+sceneRadius*3);camera.updateProjectionMatrix();
            snapshot=math.positionsAt(model,time);
            snapshotRevision=modelRevision;
            pointGeometry=new THREE.BufferGeometry();
            pointGeometry.setAttribute('position',new THREE.BufferAttribute(snapshot.positions,3).setUsage(THREE.DynamicDrawUsage));
            const colors=new Float32Array(model.count*3), color=new THREE.Color();
            for(let i=0;i<model.count;i++) {
                color.set(cloudColor(Math.floor(i/model.pointsPerCloud)));
                color.toArray(colors,i*3);
            }
            pointGeometry.setAttribute('color',new THREE.BufferAttribute(colors,3));
            light.setPoints(pointGeometry);
            pointMesh=new THREE.Points(pointGeometry,cloudMaterial(THREE));
            cloudGroup.add(pointMesh);
            referenceGeometry=new THREE.BufferGeometry();
            referenceGeometry.setAttribute('position',new THREE.BufferAttribute(snapshot.references,3).setUsage(THREE.DynamicDrawUsage));
            referenceMesh=new THREE.Points(referenceGeometry,new THREE.PointsMaterial({size:9,
                sizeAttenuation:false,color:theme.warning,transparent:true,opacity:.86,depthWrite:false}));
            referenceMesh.material.onBeforeCompile=shader=>{
                shader.fragmentShader=shader.fragmentShader.replace('#include <color_fragment>',`#include <color_fragment>
                    vec2 p=abs(gl_PointCoord-.5)*2.;
                    float r=p.x+p.y;
                    if(r>1.)discard;
                    diffuseColor.a*=.16+.84*(1.-smoothstep(.06,.32,abs(r-.6)));`);
            };
            cloudGroup.add(referenceMesh);
            shellGeometry=new THREE.BufferGeometry();
            shellGeometry.setAttribute('position',new THREE.BufferAttribute(boundsLines(),3).setUsage(THREE.DynamicDrawUsage));
            shellMesh=new THREE.LineSegments(shellGeometry,new THREE.LineBasicMaterial({color:theme.blue,
                transparent:true,opacity:.29}));shellMesh.frustumCulled=false;cloudGroup.add(shellMesh);
            linkPairs=[];
            for(let a=0;a<model.clouds;a++) for(let b=a+1;b<model.clouds;b++) {
                let d=0;for(let k=0;k<3;k++)d+=(model.centers[a*3+k]-model.centers[b*3+k])**2;
                if(model.motion?(a===model.motion.centerCloud||b===model.motion.centerCloud):d<10.25)linkPairs.push([a,b]);
            }
            linkGeometry=new THREE.BufferGeometry();
            linkGeometry.setAttribute('position',new THREE.BufferAttribute(new Float32Array(linkPairs.length*6),3).setUsage(THREE.DynamicDrawUsage));
            linkMesh=new THREE.LineSegments(linkGeometry,new THREE.LineBasicMaterial({color:theme.cyan,
                transparent:true,opacity:.35}));cloudGroup.add(linkMesh);
            linkMesh.visible=$('links').checked;
            linkMesh.frustumCulled=false;
            shellGeometry.boundingSphere=new THREE.Sphere(target.clone(),sceneRadius);
            linkGeometry.boundingSphere=new THREE.Sphere(target.clone(),sceneRadius);
            // Conservatively cover all angles, including imported transforms.
            // Raycasting/culling must not depend on the first sampled phase.
            pointGeometry.boundingSphere=new THREE.Sphere(target.clone(),sceneRadius);
            referenceGeometry.boundingSphere=new THREE.Sphere(target.clone(),sceneRadius);
            trailGeometry=new THREE.BufferGeometry();
            trailGeometry.setAttribute('position',new THREE.BufferAttribute(
                new Float32Array(Math.min(model.pointsPerCloud,512)*6*2*3),3).setUsage(THREE.DynamicDrawUsage));
            trailGeometry.boundingSphere=new THREE.Sphere(target.clone(),sceneRadius);
            trailMesh=new THREE.LineSegments(trailGeometry,new THREE.LineBasicMaterial({color:theme.info,
                transparent:true,opacity:.22,depthWrite:false}));trailMesh.frustumCulled=false;cloudGroup.add(trailMesh);
            // Discrete observations stay at the sampled XYZ, even across a jump.
            const history=new THREE.PointsMaterial({color:0x9fe5ff,size:6,sizeAttenuation:false,
                transparent:true,depthWrite:false,opacity:.5});
            history.onBeforeCompile=shader=>{
                shader.fragmentShader=shader.fragmentShader.replace('#include <color_fragment>',
                    'diffuseColor.a*=exp(-18.*dot(gl_PointCoord-.5,gl_PointCoord-.5));');
            };
            trailPoints=new THREE.Points(trailGeometry,history);
            trailPoints.frustumCulled=false;cloudGroup.add(trailPoints);
            selected=Math.min(selected,model.count-1);
            pairTarget=Math.min(pairTarget,model.count-1);$('pair-target').max=model.count-1;
            $('selection').max=model.count-1;
            $('phase').max=2**model.phaseBits-1;
            const b=math.storageBytes(model);
            $('payload').textContent=b.payloadBits.toLocaleString('sv-SE')+' bit';
            $('per-point').textContent=(model.phaseBits+2)+' bit/punkt · '+model.count.toLocaleString('sv-SE')+' punkter';
            $('resident').textContent=formatBytes(b.typedArrayBytes);
            $('state-scope').textContent='Varav facit '+formatBytes(b.truthBytes)+', referenser '+formatBytes(b.referenceBytes)+'.';
            $('packed').textContent=formatBytes(b.packedPayloadBytes);
            const graphicsBytes=renderBytes();
            $('render-bytes').textContent=formatBytes(graphicsBytes);
            $('lab-ram').textContent=formatBytes(b.typedArrayBytes+graphicsBytes);
            $('scene-label').textContent=(model.motion?model.clouds-1+' + 1 MITTKLOT':model.clouds+' MOLN')+' · '+model.pointsPerCloud+' PUNKTER/MOLN · '+(viewDistribution==='volume'?'VOLYM':viewDistribution==='shell'?'SKAL':'LADDAD GEOMETRI');
            $('pair-count').textContent=(model.count*(model.count-1)/2).toLocaleString('sv-SE')+' härledda punktpar · mellan och inom alla '+model.clouds+' moln';
            trailPoses=[];
            workbench?.refresh();dashboard?.refresh();updateInspector();syncSceneSource();invalidate();
        }
        function invalidateData(internal=false,touched=null) {
            modelRevision++;
            if(geometryState){syncPayloadGeometry(touched);geometryRevision++;}
            // A rebuild can invalidate the point store before creating its
            // replacement. Its old owner must not survive that empty interval.
            sharedOwner='data';
            dynamics?.invalidate?.();ai?.invalidate?.();neural?.invalidate?.();language?.invalidate?.();matrix?.invalidate?.();rotor?.invalidate();dynamicsSample=null;dynamicsView.dispose();
            lastBundle=null;readResult=null;archiveBytes=0;
            if(!internal)workbench?.invalidate();
            $('root-hash').textContent='Modellen ändrad · packa för ny rot.';
            $('merkle-result').textContent='Ett äldre paket i textrutan behåller sitt tidigare innehåll.';
            $('read-result').textContent='Modellen ändrad · läs tillbaka för ny kontroll.';
        }
        function configure(options={}) {
            guardSystem();
            if(busy)throw new Error('Invänta pågående packning/återställning.');
            model=math.createModel({clouds:Number(options.clouds ?? $('clouds').value),
                pointsPerCloud:Number(options.pointsPerCloud ?? $('points').value),
                phaseBits:Number(options.phaseBits ?? $('bits').value),seed:Number(options.seed ?? 20261203),
                layout:options.layout??$('layout').value,distribution:options.distribution??$('distribution').value});
            geometryState=null;geometryTime=0;geometryClock.reset(0);geometryClockOwner=null;geometryMotionFrames=0;geometryMotionFrameBase=0;
            viewDistribution=options.distribution??$('distribution').value;
            selected=0;pairTarget=(model.motion?.centerCloud||0)*model.pointsPerCloud;time=0;syncConfig();invalidateData();rebuildGeometry();
            if(isMotionView())fitGeometryCamera();
            updateCamera();
            notice();return status();
        }
        function syncConfig() {
            $('layout').value=model.motion?'central':'grid';$('distribution').value=viewDistribution==='custom'?'volume':viewDistribution;
            // Imported supported values need not appear in the small preset menus.
            for(const [id,value] of [['clouds',model.clouds],['points',model.pointsPerCloud],['bits',model.phaseBits]]) {
                if(!Array.from($(id).options).some(o=>Number(o.value)===value))
                    $(id).add(new Option(String(value),String(value)));
                $(id).value=String(value);
            }
        }
        function inspect(index=selected) {
            if(!Number.isInteger(index)||index<0||index>=model.count)throw new Error('Ogiltig punkt.');
            const c=Math.floor(index/model.pointsPerCloud);
            return {index,cloud:c,phase:model.phaseSymbols[index],rate:model.rateSymbols[index],
                relativeRate:model.rates[index],phaseRadians:model.phases[index],
                carrierRate:model.carrierRates[c]};
        }
        function select(index) { inspect(index);light.select(index);selected=index;updateInspector();invalidate();return inspect(); }
        function updateInspector() {
            if(!model)return;
            const p=inspect();
            $('selection').value=selected; $('phase').value=p.phase; $('rate').value=p.rate;
            $('carrier').value=Number(p.carrierRate.toFixed(3));
            $('cloud-label').textContent='Moln '+(p.cloud+1)+' · lokal punkt '+(selected%model.pointsPerCloud+1);
            $('symbol-label').textContent=p.phase+' / '+(2**model.phaseBits-1)+' · '+p.relativeRate.toFixed(1)+' rad/s';
            $('pair-target').value=pairTarget;
            const motion=model.motion,state=ensureGeometry(),central=state.centerCloud===p.cloud;
            for(const [group,values] of [['spin',state.cloudSpin],['orbit',state.cloudOrbit]])for(let axis=0;axis<3;axis++) {
                const input=$(group+'-'+['x','y','z'][axis]);
                input.value=values?Number(values[p.cloud*3+axis].toFixed(4)):0;
                input.disabled=busy||!motion||(group==='orbit'&&central);
            }
            $('apply-motion').disabled=busy||!motion;
            $('motion-scope').textContent=!motion?'Välj layout Mittklot och Bygg för att använda tredimensionell klotrörelse.':central
                ?'Mittklotets centrum ligger fast. Egen rotation och punkternas fashastigheter är oberoende.'
                :'Valt klot: egen rotation och omlopp runt mittklotet. Punkterna har egna fashastigheter.';
            updateRelationInfo();
        }
        function updateRelationInfo() {
            const p=inspect(), angle=math.wrapAngle(p.phaseRadians+p.relativeRate*time);
            $('relation-info').textContent='Relativ vinkel  '+(angle*180/Math.PI).toFixed(2)+'°\n'
                +'Relativ hast.   '+p.relativeRate.toFixed(2)+' rad/s\n'
                +'Mättid          '+time.toFixed(2)+' s\n'
                +'Kodbok          '+(2**model.phaseBits)+' fasnivåer × 4 hastigheter';
            if(lastBundle) {
                const manifest=lastBundle.nodes[lastBundle.root];
                $('relation-info').textContent+='\nInnehållsadress\n'+manifest.instances[p.cloud].content;
                $('relation-info').style.overflowWrap='anywhere';
            }
            const observed=relation(selected,pairTarget,isGeometryView()?geometryTime:time),d=observed.displacement;
            $('pair-info').textContent='Punkt '+selected+' → '+pairTarget+'\nAvstånd '+observed.distance.toFixed(4)+' · modellens längdenhet\nΔ X / Y / Z   '+d.map(x=>x.toFixed(3)).join(' / ');
        }
        function relation(source,targetIndex,at=isGeometryView()?geometryTime:time) {
            return math.observeRelation(sharedSnapshot(at),source,targetIndex);
        }
        function observeState(at=isGeometryView()?geometryTime:time) {
            const state=sharedSnapshot(at),pose=state.pose;
            return {time:at,centers:Array.from(pose.centers),frames:Array.from(pose.frames),
                selectedPosition:Array.from(state.positions.subarray(selected*3,selected*3+3))};
        }
        function setMotion(cloud,options) {
            guardSystem();
            if(busy)throw new Error('Invänta pågående arbete.');
            math.setMotion(model,cloud,options);
            const state=ensureGeometry();
            state.cloudSpin.set(model.motion.spin.subarray(cloud*3,cloud*3+3),cloud*3);
            state.cloudOrbit.set(model.motion.orbit.subarray(cloud*3,cloud*3+3),cloud*3);
            invalidateData();updateInspector();invalidate();
            return status().motion;
        }
        function edit(phase,rate) {
            guardSystem();
            if(busy)throw new Error('Invänta pågående packning/återställning.');
            math.editSymbol(model,selected,Number(phase),Number(rate));
            invalidateData(false,{points:[selected]});updateInspector();invalidate();return inspect();
        }
        function step(delta) {
            guardSystem();
            if(busy)throw new Error('Invänta pågående packning/återställning.');
            const c=Math.floor(selected/model.pointsPerCloud);
            math.shiftCloud(model,c,delta);
            invalidateData(false,{clouds:[c]});updateInspector();invalidate();return inspect();
        }
        function duplicate() {
            guardSystem();
            if(busy)throw new Error('Invänta pågående packning/återställning.');
            if(model.clouds<2)throw new Error('Bygg minst två moln för att dela innehåll.');
            const c=Math.floor(selected/model.pointsPerCloud),dest=(c+1)%model.clouds;
            for(const key of ['phases','rates','radii','heights','phaseSymbols','rateSymbols'])
                model[key].set(model[key].subarray(c*model.pointsPerCloud,(c+1)*model.pointsPerCloud),dest*model.pointsPerCloud);
            invalidateData(false,{clouds:[dest]});rebuildGeometry();updateCamera();notice('Moln '+(dest+1)+' använder nu samma informationsmönster som moln '+(c+1)+'. Packa för att kontrollera delningen.');
            return {source:c,destination:dest};
        }
        function readback(options={}) {
            const start=performance.now();
            const result=math.measureReadback(model,{time:geometryTime,dt:.25,noise:Number($('noise').value),...options,observe:(_model,at)=>sharedSnapshot(at)});
            readResult={...plain(result),cpuMs:performance.now()-start};
            dashboard?.recordOperation({kind:'readback',cpuMs:readResult.cpuMs,units:result.payloadBits,errors:result.bitErrors});
            $('read-result').classList.toggle('bad',!!result.bitErrors);
            $('read-result').textContent=result.correctBits.toLocaleString('sv-SE')+' / '+result.payloadBits.toLocaleString('sv-SE')+' bit rätt\n'
                +result.symbolErrors+' symbolfel · '+result.phaseErrors+' fasfel · '+result.rateErrors+' hastighetsfel\n'
                +(100*(1-result.bitErrorRate)).toFixed(3)+' % bitar rätt · '+readResult.cpuMs.toFixed(2)+' ms CPU\n'
                +'Två observationer: '+formatBytes(result.bytes.snapshotBytes*2)+' temporära koordinatarrayer';
            notice();return readResult;
        }
        function packCacheStatus() {
            return {...packCache.status(),compactSerializedBytes:lastCompact?.serializedBytes||0,
                compactMaxBytes:compactCacheLimit};
        }
        function clearPackCache() {
            if(busy)throw new Error('Invänta pågående packning.');
            packCache.clear();lastCompact=null;dashboard?.refresh();
            notice('Återbruk tömt. Nästa packning beräknar innehållsadresserna igen.');
            return packCacheStatus();
        }
        async function preparePackage({hashRecords=null,checkCurrent=()=>{}}={}) {
            const started=performance.now(),current=model,metrics={};
            checkCurrent();
            const bundle=await merkle.packModel(current,{hashRecords,cache:packCache,metrics});
            checkCurrent();
            if(current!==model)throw new Error('PACK_MODEL_CHANGED');
            const prepareMs=performance.now()-started,archiveStarted=performance.now();
            const source=JSON.stringify(bundle);
            let compact,compactReused=false;
            if(lastCompact?.source===source){compact=JSON.parse(lastCompact.wire);compactReused=true;}
            else {
                compact=await archive.compactBundle(bundle);checkCurrent();
                if(current!==model)throw new Error('PACK_MODEL_CHANGED');
                const wire=JSON.stringify(compact),serializedBytes=packEncoder.encode(source).length+packEncoder.encode(wire).length;
                lastCompact=serializedBytes<=compactCacheLimit?{source,wire,serializedBytes}:null;
            }
            checkCurrent();
            return {bundle,compact,metrics,prepareMs,archiveMs:performance.now()-archiveStarted,
                compactReused,packMs:performance.now()-started};
        }
        function recordPack(event) {
            lastPack={...event,metrics:{...event.metrics}};
            dashboard?.recordPack(event);
        }
        async function pack() {
            guardSystem();
            if(busy)throw new Error('Ett paket behandlas redan.');
            busy=true;toggleBusy();
            try {
                const prepared=await preparePackage(),{bundle,compact}=prepared;lastBundle=bundle;
                $('bundle').value=JSON.stringify(compact);showBundle(bundle,compact);
                const {bundle:full,compact:packed,...measurement}=prepared;
                recordPack({engine:'cpu',...measurement});
                updateRelationInfo();
                notice('Paketet finns i RAM. Kopiera JSON-paketet för att behålla det.');return bundle;
            } finally {busy=false;toggleBusy();}
        }
        function showBundle(bundle,compact=null) {
            const s=bundle.stats;
            archiveBytes=new TextEncoder().encode(JSON.stringify(compact||bundle)).byteLength;
            $('root-hash').textContent=bundle.root;
            $('merkle-result').textContent=s.instances+' molninstanser · '+s.uniqueClouds+' unika innehållsnoder\n'
                +'Innehåll '+formatBytes(s.contentBytes)+' · manifest '+formatBytes(s.manifestBytes)+'\n'
                +'Kompakt paket '+formatBytes(archiveBytes)+' · full Merkle-form '+formatBytes(s.bundleBytes)
                +'\nGeometriregel + packade symboler återskapar samma rot. Modellens arbetsminne mäts separat.';
        }
        async function restore(bundle=null) {
            guardSystem();
            if(busy)throw new Error('Ett paket behandlas redan.');
            busy=true;toggleBusy();
            try {
                let input=bundle;
                if(input===null) {
                    const text=$('bundle').value;
                    if(new TextEncoder().encode(text).length>2*1024*1024)throw new Error('Paketet är större än 2 MiB.');
                    input=JSON.parse(text);
                }
                if(input&&input.schema==='gg.relation-cloud.archive.v1')input=await archive.expandArchive(input);
                const restored=await merkle.restoreModel(input);
                // Repack derives diagnostic byte counts; untrusted stats are never displayed as proof.
                const verified=await merkle.packModel(restored), compact=await archive.compactBundle(verified);
                dynamics?.invalidate();ai?.invalidate();neural?.invalidate();language?.invalidate();matrix?.invalidate();dynamicsSample=null;dynamicsView.dispose();
                model=restored;time=0;geometryState=null;geometryTime=0;geometryClock.reset(0);geometryClockOwner=null;geometryMotionFrames=0;geometryMotionFrameBase=0;selected=0;pairTarget=(model.motion?.centerCloud||0)*model.pointsPerCloud;
                // Imported coordinates may describe any valid geometry, not only a built-in recipe.
                viewDistribution='custom';playing=false;syncPlay();
                readResult=null;lastBundle=verified;workbench?.invalidate();syncConfig();rebuildGeometry();
                if(isMotionView())fitGeometryCamera();
                $('bundle').value=JSON.stringify(compact);showBundle(verified,compact);
                $('read-result').textContent='Återskapad från verifierade innehållsnoder. Läs för att kontrollera geometrin.';
                notice('Alla noder och referenser verifierade. Molnmönstret är återställt.');return status();
            } finally {busy=false;toggleBusy();}
        }
        function toggleBusy() {
            for(const id of ['edit','duplicate','carrier','pack','restore','step-forward','step-back','play','read'])$(id).disabled=busy;
            $('build').disabled=busy||liveComputers.size>0||!!computer?.status().active;
            if(model)updateInspector();
            workbench?.refreshBusy();dynamics?.refreshBusy();ai?.refreshBusy();neural?.refreshBusy();language?.refreshBusy();matrix?.refreshBusy();rotor?.refreshBusy();dashboard?.refresh();lastTick=0;
            if($('ai-kind'))$('ai-kind').disabled=busy;
            if($('dynamics-kind'))$('dynamics-kind').disabled=busy;
            if(computer?.status().active){$('ai-kind').disabled=true;$('dynamics-kind').disabled=true;}
            computerView?.refresh();
            // Completed matrix jobs must not reset the ongoing display limit.
            // Frequent busy changes otherwise bypass the chosen 60 Hz target.
            if(!geometryClock.status().running)framePacer.reset();
            syncPlay();
            $('play').disabled=busy||geometryClock.status().running||!!computer?.status().active;
            const canAnimate=liveComputers.size||geometryClock.status().running||dynamicsView.hasWorkMotion();
            if(busy&&!canAnimate&&raf){cancelAnimationFrame(raf);raf=0;}
            if(!busy||canAnimate)invalidate();
        }
        function updateGeometry(stamp=performance.now()) {
            geometryUpdates++;
            const preview=isGeometricView()?geometricPreview:null;
            const renderState=preview?.scene.geometry??ensureGeometry(),renderTime=preview?.time??geometryTime;
            {
                const state=renderState;
                if(state!==lastGeometryState||geometryRevision!==lastGeometryRevision||renderTime!==lastGeometryTime||snapshotRevision!==modelRevision){
                    sharedSnapshot(renderTime,snapshot,state,model,preview?.admittedObservation??null);
                    pointGeometry.computeBoundingSphere();referenceGeometry.computeBoundingSphere();
                    pointGeometry.attributes.position.needsUpdate=true;
                    referenceGeometry.attributes.position.needsUpdate=true;
                    boundsLines(shellGeometry.attributes.position.array);shellGeometry.attributes.position.needsUpdate=true;
                    lastGeometryState=state;lastGeometryRevision=geometryRevision;lastGeometryTime=renderTime;
                }
            }
            if(isGeometricView()){
                if(geometricTrailPointId!==selected){geometricTrail=[];geometricTrailPointId=selected;}
                const at=selected*3,current=Array.from(snapshot.positions.subarray(at,at+3)),last=geometricTrail.at(-1);
                if(!last||current.some((v,i)=>!Object.is(v,last[i]))){geometricTrail.push(current);if(geometricTrail.length>7)geometricTrail.shift();}
            }
            snapshotRevision=modelRevision;
            if(dynamicsView.status().visible)dynamicsView.updateShared?.();
            if(neuralView.status().visible)neuralView.updateShared?.();
            if(languagePresented)languageView.updateShared?.();
            light.update(renderState,isGeometricView(),$('links').checked,cloudColor,stamp,runningPulses());
            syncGuides();
            if(!light.active){
                let linkOffset=0;
                for(const pair of linkPairs)for(const c of pair) {
                    linkGeometry.attributes.position.array.set(snapshot.references.subarray(c*9,c*9+3),linkOffset);linkOffset+=3;
                }
                linkGeometry.attributes.position.needsUpdate=true;
                const cloud=Math.floor(selected/model.pointsPerCloud),a=selected*3,r=cloud*9;
                selectedMesh.position.fromArray(snapshot.positions,a);
                const pos=selectionGeometry.attributes.position.array;
                pos.set(snapshot.references.subarray(r,r+3),0);pos.set(snapshot.positions.subarray(a,a+3),3);
                pos.set(snapshot.references.subarray(r,r+3),6);pos.set(snapshot.references.subarray(r+3,r+6),9);
                pos.set(snapshot.references.subarray(r+3,r+6),12);pos.set(snapshot.positions.subarray(a,a+3),15);
                pos.set(snapshot.positions.subarray(a,a+3),18);
                const point=new THREE.Vector3().fromArray(snapshot.positions,a);
                const center=new THREE.Vector3().fromArray(snapshot.references,r);
                const normal=new THREE.Vector3().fromArray(snapshot.references,r+6).sub(center).normalize();
                const tangent=new THREE.Vector3().fromArray(isGeometricView()?(geometricTrail.at(-2)??snapshot.positions.subarray(a,a+3))
                    :geometryModule.observePoint(renderState,selected,renderTime+1/120,geometryTrailPoint))
                    .sub(point).normalize().multiplyScalar(isGeometricView()?-.5:.5);
                point.add(tangent).toArray(pos,21);
                pos.set(snapshot.positions.subarray(a,a+3),24);
                pos.set(snapshot.positions.subarray(pairTarget*3,pairTarget*3+3),27);
                selectionGeometry.attributes.position.needsUpdate=true;
                selectionGeometry.computeBoundingSphere();
                const edges=workbench?.couplings()||[], edgePositions=couplingGeometry.attributes.position.array;
                let edgeOffset=0;
                for(const edge of edges)for(let j=0;j<Math.min(model.pointsPerCloud,4);j++) {
                    const local=Math.floor(j*model.pointsPerCloud/Math.min(model.pointsPerCloud,4));
                    for(const c of [edge.source,edge.target]) {
                        const start=(c*model.pointsPerCloud+local)*3;
                        edgePositions.set(snapshot.positions.subarray(start,start+3),edgeOffset);edgeOffset+=3;
                    }
                }
                couplingGeometry.setDrawRange(0,edgeOffset/3);couplingGeometry.attributes.position.needsUpdate=true;
            }
            {
                if(trailMesh.visible||trailPoints.visible){
                    const data=trailGeometry.attributes.position.array;let offset=0;
                    if(trailPoints.visible){
                        for(const sample of geometricTrail){data.set(sample,offset);offset+=3;}
                    }else if(isGeometricView()){
                        // Sampled observed transitions, without interpolation
                        // or extrapolated orbit/time animation.
                        for(let segment=0;segment<geometricTrail.length-1;segment++)for(const endpoint of [segment,segment+1]){
                            data.set(geometricTrail[endpoint],offset);offset+=3;
                        }
                    }else for(let segment=0;segment<6;segment++)for(const endpoint of [segment,segment+1]){
                        geometryModule.observePoint(renderState,selected,Math.max(0,renderTime-endpoint*.045),geometryTrailPoint);
                        data.set(geometryTrailPoint,offset);offset+=3;
                    }
                    trailGeometry.setDrawRange(0,offset/3);trailGeometry.attributes.position.needsUpdate=true;
                }
                syncSceneMetrics(false);return;
            }
        }
        function frame(stamp) {
            raf=0;if(!active||document.hidden||failure||(busy&&!liveComputers.size&&!geometryClock.status().running&&!dynamicsView.hasWorkMotion(stamp)))return;
            // Move telemetry's time axis on the existing display callback,
            // including held model frames. Only actual draws record work.
            dashboard?.tick(performance.now());
            const pulsing=light.visible&&runningPulses();
            const fresh=changed||playing||pulsing||isMotionView()&&geometryClock.status().running,
                workLimit=dynamicsView.workMotionStatus().kind==='working'?12:30,
                frameHz=fresh?targetHz:Math.min(targetHz,workLimit);
            if(!framePacer.due(stamp,frameHz)){schedule();return;}
            let geometryFrame=false;
            if(isMotionView()&&geometryClock.status().running){
                // Use performance.now through the clock, not the earlier rAF
                // timestamp. Matrix captures remain immutable historical jobs.
                const next=geometryClock.sample();
                if(next!==geometryTime){geometryTime=next;time=next;changed=true;geometryFrame=true;}
            }
            if(playing) {
                const dt=lastTick?Math.min(.1,(stamp-lastTick)/1000):0;
                geometryTime=Math.min(math.MAX_SCENE_TIME,geometryTime+dt);time=geometryTime;
                if(time>=math.MAX_SCENE_TIME){playing=false;syncPlay();notice('Tidsgräns nådd. Välj Tid 0 för att fortsätta.');}
                changed=true;
            }
            lastTick=stamp;
            const dataChanged=changed,signalChanged=light.changed(),workActive=dynamicsView.hasWorkMotion(stamp);
            if(dataChanged||signalChanged||workActive||pulsing) {
                const frameStart=performance.now();
                if(dataChanged){updateCamera();updateGeometry(stamp);}
                else if(signalChanged){
                    // The neuron values changed, but the geometry and camera did not.
                    light.update(lastGeometryState,isGeometricView(),$('links').checked,cloudColor,stamp,runningPulses());
                }else {motionOnlyFrames++;if(pulsing)light.advance(stamp,true);}
                dynamicsView.advanceWorkMotion(stamp);workMotionNote();
                renderer.render(scene,camera);frames++;if(geometryFrame)geometryMotionFrames++;changed=false;
                if(geometricPreview&&lastDrawnGeometricPhase!==geometricPreviewFrames){
                    lastDrawnGeometricPhase=geometricPreviewFrames;geometricPhaseRenderFrames++;
                }
                dashboard?.recordFrame({timestamp:performance.now(),frameMs:performance.now()-frameStart,rendered:true});
                framePacer.record(stamp,frameHz);
                if(dataChanged&&stamp-lastInspector>200){updateRelationInfo();lastInspector=stamp;}
            }
            // Keep the next presentation slot reserved while the geometric
            // worker runs. An arriving result then need not wait an extra
            // vblank merely to register rAF. Pulse-only frames reuse the snapshot.
            if(playing||liveComputers.has('geometric')||dynamicsView.hasWorkMotion()||(isMotionView()&&geometryClock.status().running))schedule();
        }
        function schedule() {if(active&&!document.hidden&&!raf&&!failure&&(!busy||liveComputers.size||geometryClock.status().running||dynamicsView.hasWorkMotion()))raf=requestAnimationFrame(frame);}
        function syncPlay() {
            $('play').textContent=playing?'PAUSA':'STARTA RÖRELSE';
            const service=language?.status().service;
            $('activity').textContent=active?(service?.running&&service.state==='WAITING'?'VÄNTAR · RÖRELSE':
                liveComputers.size?'DATOR · I DRIFT':busy?'ARBETAR · LOKALT':playing?'RÖRELSE · LOKALT':'PAUSAD · LOKALT'):'VILAR';
        }
        function setActive(value) {
            active=!!value;lastTick=0;framePacer.reset();
            if(!active){light.hold();showGeometricPhase(null);}
            if(!active)computer?.cancel('INACTIVE');
            dashboard?.setActive(active&&!document.hidden);
            if(!active)workbench?.cancel();
            if(!active)dynamics?.cancel();
            if(!active)ai?.cancel();
            if(!active)neural?.cancel();
            if(!active){language?.cancel();languagePresented=false;languageView.setVisible(false);}
            if(!active)geometric?.cancel();
            if(!active)qwen.suspend();
            if(!active)matrix?.cancel();
            if(!active)rotor?.cancel();
            if(!active)dynamicsView.cancelWorkMotion();
            if(!active&&raf){cancelAnimationFrame(raf);raf=0;}
            syncPlay();if(active){if(isLanguageView())language?.setVisible(true);if(isGeometricView())geometric?.setVisible(true);invalidate();if(ready&&bridge)resumeWhenConnected();}return active;
        }
        function status() {
            return {ready,active,frames,selected,omniCloud:light.status(),pointCount:model?.count||0,clouds:model?.clouds||0,
                phaseBits:model?.phaseBits||0,playing,time,busy,targetHz,selection:model?inspect():null,
                pairCount:model?model.count*(model.count-1)/2:0,
                viewBounds:{cloudRadii:[...cloudRadii],radius:sceneRadius,center:target.toArray()},
                motion:model?.motion?{schema:model.motion.schema,centerCloud:model.motion.centerCloud,
                    spin:Array.from(geometryState?.cloudSpin??model.motion.spin),orbit:Array.from(geometryState?.cloudOrbit??model.motion.orbit)}:null,
                poseCacheBytes:(snapshot?.pose?snapshot.pose.centers.byteLength+snapshot.pose.frames.byteLength:0)
                    +trailPoses.reduce((sum,p)=>sum+p.centers.byteLength+p.frames.byteLength,0),
                bytes:model?math.storageBytes(model):null,renderBytes:renderBytes(),
                drawCalls:renderer.info.render.calls,lastReadback:readResult,root:lastBundle?.root||null,archiveBytes,
                webgl:renderer.capabilities.isWebGL2,renderer:renderer.getContext().getParameter(renderer.getContext().RENDERER),
                ...(workbench?.status()||{}),dashboard:dashboard?.status()||null,
                dynamics:dynamics?{...dynamics.status(),scene:dynamicsView.status()}:null,
                ai:ai?{...ai.status(),scene:dynamicsView.status()}:null,
                neural:neural?{...neural.status(),scene:neuralView.status()}:null,aiKind,
                language:language?{...language.status(),scene:languageView.status()}:null,
                geometric:geometric?.status()||null,
                geometricVisualization:{source:geometricPreview?'verified-working-coordinates':'retained-coordinates',
                    held:geometricPreviewHold!==null,holdReason:geometricPreviewHold,
                    frames:geometricPreviewFrames,renderedFrames:geometricPhaseRenderFrames,observationReuses:geometricObservationReuses,
                    phase:geometricPreview?.phase??null,scoring:geometricPreview?.scoring??false,
                    verified:geometricPreview?.verified??false,previewBytes:geometricPreview?geometryArrayBytes(geometricPreview.scene.geometry):0,
                    time:geometricPreview?.time??geometryTime,trailSamples:geometricTrail.length,memory:geometricMemoryDetails()},
                geometricGuest:{visible:!!guestScreen&&!guestScreen.hidden,frameSequence:guestFrameSequence,framesRendered:guestFramesRendered,
                    width:guestScreen?.width??0,height:guestScreen?.height??0,keyboardFocused:document.activeElement===guestScreen,
                    renderedMemoryPoints:guestPointMesh.visible?guestPointGeometry.attributes.position.count:0},
                matrix:matrix?.status()||null,
                rotor:rotor?.status()||null,dynamicsKind,
                computer:computer?.status()||null,computerView:computerView?.status()||null,
                sharedGeometry:{clouds:model.clouds,pointsPerCloud:model.pointsPerCloud,count:model.count,time:geometryTime,revision:geometryRevision,owner:sharedOwner,
                    camera:{yaw,pitch,distance,target:target.toArray()},pointBufferBytes:pointGeometry?.attributes.position.array.byteLength||0,
                    payloadSyncBytes:payloadStamp?Object.values(payloadStamp).reduce((sum,a)=>sum+a.byteLength,0):0},
                geometryComputer:{active:true,time:geometryTime,mode:matrixMode,
                    clock:geometryClockStatus(),
                    normalizationScale:geometryState?.normalizationScale??1,
                    stateBytes:geometryState?geometryArrayBytes(geometryState):0},
                workMotion:{...dynamicsView.workMotionStatus(),motionOnlyFrames,geometryUpdates,renderFrameLimit:30,pulseFrameLimit:12},
                packCache:packCacheStatus(),lastPack:lastPack?{...lastPack,metrics:{...lastPack.metrics}}:null};
        }
        function safely(action) {return function(){try{const p=action();if(p?.catch)p.catch(e=>notice(e.message||e));}catch(e){notice(e.message||e);}};}
        $('build').addEventListener('click',safely(()=>configure()));
        $('play').addEventListener('click',()=>{playing=!playing;lastTick=0;framePacer.reset();syncPlay();invalidate();});
        $('target-hz').addEventListener('change',()=>setTargetHz(Number($('target-hz').value)));
        function setSceneTime(value){
            guardSystem();
            if(!Number.isFinite(value)||value<0||value>math.MAX_SCENE_TIME)throw new Error('Tid utanför scenens gräns.');
            if(isMotionView()){
                if(busy||geometryClock.status().running)throw new Error('Pausa rörelsedatorn före tidsändring.');
                geometryTime=value;time=value;geometryClock.reset(value);snapshotRevision=-1;updateGeometry();invalidate();return geometryTime;
            }
            const previous=time;time=value;
            try{if(dynamicsVisible&&dynamicsSample)dynamics?.setVisible(true);if(aiVisible&&dynamicsSample)ai?.setVisible(true);}
            catch(error){time=previous;throw error;}
            lastTick=0;updateRelationInfo();invalidate();return time;
        }
        $('reset-time').addEventListener('click',safely(()=>setSceneTime(0)));
        $('links').addEventListener('change',invalidate);
        $('trails').addEventListener('change',invalidate);
        function setWorkMotionEnabled(value){$('work-motion').checked=!!value;dynamicsView.setWorkMotionEnabled(!!value);
            workMotionNote();invalidate();return !!value;}
        $('work-motion').addEventListener('change',()=>setWorkMotionEnabled($('work-motion').checked));
        reducedMotion?.addEventListener?.('change',event=>{if(event.matches)setWorkMotionEnabled(false);});
        $('pair-target').addEventListener('change',safely(()=>{
            const value=Number($('pair-target').value);
            math.observeRelation(snapshot,selected,value);pairTarget=value;updateRelationInfo();invalidate();
        }));
        $('apply-motion').addEventListener('click',safely(()=>setMotion(Math.floor(selected/model.pointsPerCloud),{
            spin:['x','y','z'].map(axis=>Number($('spin-'+axis).value)),
            orbit:['x','y','z'].map(axis=>Number($('orbit-'+axis).value))})));
        $('selection').addEventListener('change',safely(()=>select(Number($('selection').value))));
        $('edit').addEventListener('click',safely(()=>edit(Number($('phase').value),Number($('rate').value))));
        $('duplicate').addEventListener('click',safely(duplicate));
        $('step-forward').addEventListener('click',safely(()=>step(1)));
        $('step-back').addEventListener('click',safely(()=>step(-1)));
        $('carrier').addEventListener('change',safely(()=>{
            if(busy)throw new Error('Invänta pågående packning.');
            const value=Number($('carrier').value);if(!Number.isFinite(value)||Math.abs(value)>4)throw new Error('Rotation måste vara −4 till +4 rad/s.');
            model.carrierRates[Math.floor(selected/model.pointsPerCloud)]=value;
            invalidateData();updateInspector();invalidate();
        }));
        $('read').addEventListener('click',safely(()=>readback()));
        $('pack').addEventListener('click',safely(pack)); $('restore').addEventListener('click',safely(()=>restore()));
        let drag=null;
        canvas.addEventListener('pointerdown',event=>{
            if(event.button!==0)return;drag={x:event.clientX,y:event.clientY,moved:false};
            canvas.setPointerCapture(event.pointerId);
        });
        canvas.addEventListener('pointermove',event=>{
            if(!drag)return;
            const dx=event.clientX-drag.x,dy=event.clientY-drag.y;
            if(Math.abs(dx)+Math.abs(dy)>2)drag.moved=true;
            yaw-=dx*.006;pitch=Math.max(-1.35,Math.min(1.35,pitch+dy*.006));
            drag.x=event.clientX;drag.y=event.clientY;invalidate();
        });
        canvas.addEventListener('pointerup',event=>{
            if(!drag)return;
            if(!drag.moved){
                const rect=canvas.getBoundingClientRect();
                cursor.set((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1);
                raycaster.setFromCamera(cursor,camera);
                const dynamic=!!activeSample(),mesh=isLanguageView()?languageView.mesh():isNeuralView()?neuralView.mesh():dynamic?dynamicsView.mesh():pointMesh;
                const neuron=mesh===pointMesh&&isGeometricView()?light.pick(cursor,camera,rect):-1;
                const hits=neuron>=0?[{index:neuron}]:mesh?raycaster.intersectObject(mesh):[];
                if(hits.length){
                    if(isLanguageView())languageView.select(hits[0].index);
                    else if(isNeuralView())neuralView.select(hits[0].index);
                    else if(dynamic)dynamicsView.select(hits[0].index);
                    else{
                        select(hits[0].index);
                        if(isGeometryView()&&!busy&&!matrix?.status().computer?.running){
                            try{matrix.api.inspectGeometry(hits[0].index);}catch(error){notice(error.message||String(error));}
                        }
                    }
                    invalidate();
                }else if(isGeometricView()){light.select(-1);invalidate();}
            }
            drag=null;
        });
        canvas.addEventListener('pointercancel',()=>{drag=null;});
        canvas.addEventListener('wheel',event=>{event.preventDefault();distance=Math.max(3,Math.min(maxDistance,distance*Math.exp(event.deltaY*.001)));invalidate();},{passive:false});
        canvas.addEventListener('webglcontextlost',event=>{event.preventDefault();failure='WebGL-kontexten förlorades. Öppna LOGIKLABB igen.';setActive(false);notice(failure);announce();});
        document.addEventListener('visibilitychange',()=>{lastTick=0;framePacer.reset();dashboard?.setActive(active&&!document.hidden);if(document.hidden){light.hold();showGeometricPhase(null);computer?.cancel('HIDDEN');workbench?.cancel();dynamics?.cancel();ai?.cancel();neural?.cancel();language?.cancel();geometric?.cancel();languagePresented=false;languageView.setVisible(false);matrix?.cancel();rotor?.cancel();dynamicsView.cancelWorkMotion();if(raf)cancelAnimationFrame(raf);raf=0;}else{if(isLanguageView())language?.setVisible(true);if(isGeometricView())geometric?.setVisible(true);invalidate();if(ready&&bridge)resumeWhenConnected();}});
        const observer=new ResizeObserver(resize);observer.observe(stage);observer.observe(sceneFrame);
        window.addEventListener('pagehide',()=>{setActive(false);dynamicsView.dispose();neuralView.dispose();languageView.dispose();dashboard?.dispose();observer.disconnect();renderer.dispose();});
        configure();
        function rawGpuCall(action,payload){return new Promise(resolve=>{
            if(!bridge||typeof bridge.gpu!=='function'){resolve({status:'UNAVAILABLE',error:'GPU-motorn är inte tillgänglig i den här vyn.'});return;}
            bridge.gpu(action,payload,raw=>{try{resolve(JSON.parse(raw));}catch{resolve({status:'ERROR',error:'GPU_BRIDGE_REPLY_INVALID'});}});
        });}
        const gpuCall=gpuClientModule.createGpuTransport({call:rawGpuCall});
        function rawStorageCall(action,payload=''){return new Promise(resolve=>{
            if(!bridge||typeof bridge.storage!=='function'){resolve({status:'UNAVAILABLE',error:'Modellfiler kräver appens lokala datalager.'});return;}
            bridge.storage(action,payload,raw=>{try{resolve(JSON.parse(raw));}catch{resolve({status:'ERROR',error:'MODEL_STORAGE_REPLY_INVALID'});}});
        });}
        async function storageCall(action,payload=''){
            if(action!=='model-geometric-checkpoint')return rawStorageCall(action,payload);
            const began=performance.now(),schema='gg.geometric-checkpoint-job.v1';
            const boundedCall=async(name,value)=>{
                const remaining=30000-(performance.now()-began);
                if(remaining<=0)return {status:'ERROR',error:'MODEL_CHECKPOINT_JOB_TIMEOUT'};
                let timeout;
                try{return await Promise.race([rawStorageCall(name,value),new Promise(resolve=>{
                    timeout=setTimeout(()=>resolve({status:'ERROR',error:'MODEL_CHECKPOINT_JOB_TIMEOUT'}),remaining);
                })]);}finally{clearTimeout(timeout);}
            };
            let reply=await boundedCall(action+'-start',payload);
            // Compatibility is safe only when the old host explicitly rejects
            // the unknown action before any write was started.
            if(reply?.status==='ERROR'&&['ACTION_INVALID','MODEL_ACTION_INVALID'].includes(reply.error))
                return boundedCall(action,payload);
            if(reply?.error==='MODEL_CHECKPOINT_JOB_TIMEOUT')return reply;
            const job=reply?.job;
            if(reply?.status!=='PENDING'||reply.schema!==schema||typeof job!=='string'||!/^[a-zA-Z0-9_.-]{1,128}$/.test(job))
                return {status:'ERROR',error:'MODEL_CHECKPOINT_JOB_REPLY_INVALID'};
            const signaled=bridge?.checkpointEvents===true&&typeof bridge.checkpointReady?.connect==='function';
            if(signaled&&!await waitCheckpoint(job,30000-(performance.now()-began)))
                return {status:'ERROR',error:'MODEL_CHECKPOINT_JOB_TIMEOUT'};
            let firstPoll=true;
            while(performance.now()-began<30000){
                // New hosts wake this exact job immediately. A rare wake
                // before its thread exits needs only a normal task turn;
                // older hosts retain their bounded polling compatibility.
                if(!signaled||!firstPoll)await new Promise(resolve=>setTimeout(resolve,signaled?0:16));
                firstPoll=false;
                reply=await boundedCall(action+'-poll',job);
                if(reply?.error==='MODEL_CHECKPOINT_JOB_TIMEOUT')return reply;
                if(reply?.schema!==schema||reply.job!==job||!['PENDING','COMPLETE'].includes(reply.status))
                    return {status:'ERROR',error:'MODEL_CHECKPOINT_JOB_REPLY_INVALID'};
                if(reply.status==='COMPLETE')return reply.result&&typeof reply.result==='object'&&!Array.isArray(reply.result)
                    ?reply.result:{status:'ERROR',error:'MODEL_CHECKPOINT_JOB_REPLY_INVALID'};
            }
            // The workbench marks an invoked but unconfirmed write uncertain.
            // Never retry it or pretend that a timed-out atomic write stopped.
            return {status:'ERROR',error:'MODEL_CHECKPOINT_JOB_TIMEOUT'};
        }
        const nativeTransport={
            request(op,data){return new Promise(resolve=>{
                if(!bridge||typeof bridge.native!=='function'||!bridge.nativeFinished?.connect){
                    resolve({status:'UNAVAILABLE',error:'CAUSAL_NATIVE_HOST_UNAVAILABLE'});return;}
                if(nativeRequests.size>=20){resolve({status:'ERROR',error:'CAUSAL_NATIVE_QUEUE_FULL'});return;}
                const id=nativePrefix+':'+String(++nativeSequence),timeout=setTimeout(()=>{
                    nativeRequests.delete(id);resolve({status:'ERROR',error:'CAUSAL_NATIVE_TIMEOUT'});
                },45000);
                nativeRequests.set(id,{resolve,timeout,lane:data.lane});
                try{bridge.native('submit',JSON.stringify({id,op,data}),raw=>{
                    let reply;try{reply=JSON.parse(raw);}catch{reply={status:'ERROR',error:'CAUSAL_NATIVE_REPLY_INVALID'};}
                    if(!reply||typeof reply!=='object'||reply.status!=='PENDING')
                        nativeFinished(id,JSON.stringify(reply&&typeof reply==='object'?reply:{status:'ERROR',error:'CAUSAL_NATIVE_REPLY_INVALID'}));
                });}catch{nativeFinished(id,JSON.stringify({status:'ERROR',error:'CAUSAL_NATIVE_HOST_UNAVAILABLE'}));}
            });},
            cancel(lane){
                for(const [id,pending]of nativeRequests)if(pending.lane===lane)
                    nativeFinished(id,JSON.stringify({status:'ERROR',error:'GEOMETRIC_CANCELLED'}));
                if(bridge&&typeof bridge.native==='function')bridge.native('cancel',JSON.stringify({lane}),()=>{});
            }
        };
        workbench=workbenchModule.createWorkbench({model:()=>model,time:()=>geometryTime,observe:observePayloadState,isBusy:()=>systemBusy(),isActive:()=>active&&!document.hidden,
            busy(value){busy=!!value;toggleBusy();},
            mutated(touched){invalidateData(true,touched);updateInspector();invalidate();},notice,
            recordOperation(event){dashboard?.recordOperation(event);},
            activateTool(key){dashboard?.activateTool(key);},
            preparePackage,recordPack,
            bundle(bundle,compact){lastBundle=bundle;$('bundle').value=JSON.stringify(compact||bundle);showBundle(bundle,compact);updateRelationInfo();},
            restore,
            gpu:gpuCall,
            storage(action,payload){return new Promise(resolve=>{
                if(!bridge||typeof bridge.storage!=='function'){resolve({status:'UNAVAILABLE',error:'Starta om för att ladda det lokala datalagret.'});return;}
                bridge.storage(action,payload,raw=>{try{resolve(JSON.parse(raw));}catch{resolve({status:'ERROR',error:'Ogiltigt svar från datalagret.'});}});
            })}});
        dynamics=dynamicsModule.createDynamicsWorkbench({model:()=>model,time:()=>time,
            isActive:()=>active&&!document.hidden,isBusy:()=>systemBusy(),busy(value){busy=!!value;dynamicsView.setWorking(busy);toggleBusy();},
            readSharedDynamics:request=>dynamicsView.readCodes(request),
            present(sample,options){const observed=dynamicsView.present(sample,options);
                dynamicsSample=sample;dynamicsVisible=true;syncSceneSource();return observed;},
            clearView(){dynamicsVisible=false;syncSceneSource();},
            continuous:value=>continuous('dynamics',value),
            clearMotion:()=>dynamicsView.cancelWorkMotion(),
            activateTool(key){dashboard?.activateTool(key);},notice,gpu:gpuCall,
            recordOperation(event){dashboard?.recordOperation(event);}});
        ai=aiModule.createAIWorkbench({model:()=>model,isActive:()=>active&&!document.hidden,isBusy:()=>systemBusy(),
            busy(value){busy=!!value;dynamicsView.setWorking(busy);toggleBusy();},continuous:value=>continuous('ai',value),
            motion(from,to,options){dynamicsView.workTransition(from,to,options);invalidate();},
            clearMotion:()=>dynamicsView.cancelWorkMotion(),
            present(sample,options){const observed=dynamicsView.present(sample,options??{sharedCommit:busy});dynamicsSample=sample;aiVisible=true;
                syncSceneSource();return observed;},clearView(){if(dynamicsSample?.request.mode==='ai')dynamicsSample=null;syncSceneSource();},
            notice,gpu:gpuCall,recordOperation(event){dashboard?.recordOperation(event);}});
        neural=neuralModule.createNeuralWorkbench({isActive:()=>active&&!document.hidden,isBusy:()=>systemBusy('neural'),
            busy(value){busy=!!value;toggleBusy();},notice,gpu:gpuCall,storage:storageCall,
            readSharedNeural:()=>neuralView.readCodes(),
            continuous:value=>continuous('neural',value),
            motionClock(action,payload={}){
                if(action==='status')return geometryClockStatus();
                if(action==='stop')return stopGeometryClock('neural');
                if(action!=='start'||!isNeuralView()||!active||document.hidden)throw new Error('NEURAL_VIEW_NOT_ACTIVE');
                playing=false;lastTick=0;framePacer.reset();
                geometryClock.start({time:geometryTime,rate:payload.rate??1,budgetSeconds:payload.budgetSeconds});
                geometryClockOwner='neural';geometryMotionFrameBase=geometryMotionFrames;invalidate();return geometryClockStatus();
            },
            present(value,options){const observed=neuralView.present(value,{...options,time:geometryTime});syncSceneSource();invalidate();return observed;},
            clearView(){neuralView.setVisible(false);syncSceneSource();},
            recordOperation(event){dashboard?.recordOperation(event);}});
        language=languageModule.createLanguageWorkbench({omni:true,isActive:()=>active&&!document.hidden,isBusy:()=>systemBusy('language'),
            busy(value){busy=!!value;toggleBusy();},notice,storage:storageCall,continuous:value=>continuous('language',value),
            serviceMotion(action,payload={}){
                if(action==='stop'){const result=stopGeometryClock('language');syncPlay();invalidate();return result;}
                if(action!=='start'||!isLanguageView()||!active||document.hidden)throw new Error('LANGUAGE_VIEW_NOT_ACTIVE');
                if(!Number.isFinite(payload.budgetSeconds)||payload.budgetSeconds<0||payload.budgetSeconds>600)
                    throw new Error('LANGUAGE_SERVICE_BUDGET_INVALID');
                playing=false;lastTick=0;framePacer.reset();
                // The admitted service owns stop, including finite budgets up
                // to 600 s. This clock supplies carrier motion, not gradients.
                geometryClock.start({time:geometryTime,rate:1,budgetSeconds:0});
                geometryClockOwner='language';geometryMotionFrameBase=geometryMotionFrames;
                syncPlay();invalidate();return geometryClockStatus();
            },
            captureScene(){updateGeometry();return sceneModule.captureScene(ensureGeometry(),geometryTime);},
            restoreScene:restoreSharedScene,
            present(value,sample){updateGeometry();const observed=languageView.present(value,sample);languagePresented=true;sharedOwner='language';
                syncSceneSource();invalidate();return observed;},
            clearView(){languagePresented=false;languageView.setVisible(false);syncSceneSource();},
            recordOperation(event){dashboard?.recordOperation(event);}});
        geometric=geometricModule.createGeometricWorkbench({
            qwenTutor:qwen.tutor,
            isActive:()=>active&&!document.hidden,isBusy:()=>systemBusy('geometric'),targetHz:()=>targetHz,
            busy(value){busy=!!value;toggleBusy();if(!value)syncSceneMetrics();},notice,storage:storageCall,nativeTransport,
            requestDoom:requestGeometricDoom,
            bindFire:(fn,input)=>{fireCommand=fn;cameraInput=input;},
            environment:()=>bridge?.sceneEnvironment,
            clearPreview:()=>bridge?.clearAquariusImage?.(),
            hud:data=>bridge?.showAdventure?.(data),
            caption:text=>bridge?.showInscription?.(text),
            fireState:(...state)=>bridge?.setFireControls?.(...state),
            hasPreview:()=>!!bridge?.imageOpen,
            previewAquarius(canvas,open){
                if(bridge?.aquariusImage && (open || bridge.imageOpen))
                    bridge.aquariusImage(canvas.toDataURL('image/png'),open);
            },
            continuous:value=>continuous('geometric',value),
            captureScene(){updateGeometry();return sceneModule.captureScene(ensureGeometry(),geometryTime);},
            ensureCapacity:geometricCapacity,restoreScene:installGeometricScene,
            present(value){
                const actual=ensureGeometry(),expected=value.scene.geometry;
                if(actual.count!==expected.count||actual.localPositions.some((v,i)=>!Object.is(v,expected.localPositions[i])))
                    throw new Error('GEOMETRIC_SHARED_STATE_MISMATCH');
                sharedOwner='geometric';syncSceneSource();invalidate();
            },
            observeModel(value){
                if(sharedOwner!=='geometric')throw new Error('GEOMETRIC_SHARED_STATE_REPLACED');
                // The workbench owns and admits this snapshot at its boundary.
                // A second whole-RAM admission in this view hook would block
                // input during a large guest pause/resume.
                return {...value,scene:sceneModule.captureScene(ensureGeometry(),geometryTime)};
            },
            canObserveModel:()=>sharedOwner==='geometric',
            selection:()=>selected,
            geometryPhase:showGeometricPhase,
            geometryHold:holdGeometricPhase,
            guestMode:showGuestMode,guestFrame:drawGuestFrame,
            requestProgram(){
                computer.configure({task:'geometric',engine:'cpu'});computerView.refresh();
                return computer.perform('program');
            },
            recordOperation(event){dashboard?.recordOperation(event);},
            serviceMotion(action,payload={}){
                if(action==='stop'){showGeometricPhase(null);const result=stopGeometryClock('geometric');syncPlay();invalidate();return result;}
                if(action!=='start'||!isGeometricView()||!active||document.hidden)throw new Error('GEOMETRIC_VIEW_NOT_ACTIVE');
                playing=false;lastTick=0;framePacer.reset();
                stopGeometryClock();showGeometricPhase(null);
                geometryMotionFrameBase=geometryMotionFrames;syncPlay();invalidate();return geometryClockStatus();
            }});
        matrix=matrixModule.createMatrixWorkbench({isActive:()=>active&&!document.hidden,isBusy:()=>systemBusy('matrix'),
            busy(value){busy=!!value;toggleBusy();},notice,gpu:gpuCall,
            continuous:value=>continuous('matrix',value),
            geometry(action,payload={}){
                if(action==='clock-status')return geometryClockStatus();
                if(action==='clock-stop')return stopGeometryClock('matrix');
                if(action==='clock-start'){
                    if(!isGeometryView()||!active||document.hidden)throw new Error('GEOMETRY_VIEW_NOT_ACTIVE');
                    playing=false;lastTick=0;framePacer.reset();
                    geometryClock.start({time:geometryTime,rate:payload.rate,budgetSeconds:payload.budgetSeconds});
                    geometryClockOwner='matrix';
                    geometryMotionFrameBase=geometryMotionFrames;invalidate();return geometryClockStatus();
                }
                if(busy)throw new Error('Invänta pågående beräkning.');
                if(geometryClock.status().running)throw new Error('Pausa rörelsedatorn före geometriändring.');
                if(action==='mode'){
                    if(!['world3','geometry32'].includes(payload.mode))throw new Error('GEOMETRY_MODE_INVALID');
                matrixMode=payload.mode;snapshotRevision=-1;syncPlay();
                    updateGeometry();syncSceneSource();return {mode:matrixMode,time:geometryTime};
                }
                const state=ensureGeometry(),index=payload.index??selected;
                if(action==='advance'){
                    if(!Number.isFinite(payload.dt)||payload.dt<=0||payload.dt>1||geometryTime+payload.dt>math.MAX_SCENE_TIME)
                        throw new Error('GEOMETRY_TIME_STEP_INVALID');
                    geometryTime+=payload.dt;time=geometryTime;
                    geometryClock.reset(geometryTime);
                }else if(action==='edit-point'){
                    const {index:ignored,...changes}=payload;geometryModule.editPoint(state,index,changes);
                }else if(action==='edit-cloud'){
                    const {index:cloud,...changes}=payload;geometryModule.editCloud(state,cloud,changes);
                }else if(action!=='inspect')throw new Error('GEOMETRY_ACTION_INVALID');
                if(action!=='inspect'){
                    geometryRevision++;snapshotRevision=-1;updateGeometry();invalidate();
                    const centers=snapshot.pose.centers;let radius=1.2;
                    for(let c=0;c<model.clouds;c++)radius=Math.max(radius,Math.hypot(...centers.subarray(c*3,c*3+3))+1.2);
                    sceneRadius=radius;maxDistance=Math.max(60,radius*10);
                }
                const inspectIndex=action==='edit-cloud'?payload.index*model.pointsPerCloud:index;
                const value=geometryModule.inspectGeometry(state,Math.min(inspectIndex,model.count-1));
                return {index:value.index,point:{position:value.position,spin:value.spin},
                    cloud:{index:value.cloud,...value.cloudPose},centerCloud:value.centerCloud,epoch:0,time:geometryTime,
                    normalizationScale:state.normalizationScale??1};
            },
            capture({mode='geometry32'}={}){
                // Read the same Float32 world positions that feed Three.js.
                // A fixed central reference makes translations of the whole
                // installation irrelevant; no phase/answer labels are read.
                if(mode==='geometry32'){
                    if(!isGeometryView())throw new Error('GEOMETRY_VIEW_NOT_ACTIVE');
                    updateGeometry();
                    const sample=geometryModule.sampleFeatures(ensureGeometry(),geometryTime,{snapshot});
                    invalidate();return {features:sample.features,channels:32,positions:snapshot.positions,
                        stamp:geometryTime,source:'Rörelsedatorns XYZ, poser och två tidsprov'
                            +(geometryState.normalizationScale<1?' · skalad kopia ×'+geometryState.normalizationScale.toPrecision(4):''),
                        independentBits:null,interval:sample.interval};
                }
                updateGeometry();
                const center=(model.motion?.centerCloud??0)*3,pose=snapshot.pose||model;
                const positions=new Float32Array(snapshot.positions.length);
                for(let i=0;i<positions.length;i++)positions[i]=snapshot.positions[i]-pose.centers[center+i%3];
                invalidate();return {positions,stamp:geometryTime,source:'Gemensamma punkters XYZ · relativt mittklotet',
                    independentBits:math.storageBytes(model).payloadBits};
            },
            highlight(indices){select(indices[0]);pairTarget=indices[1];$('pair-target').value=String(pairTarget);updateRelationInfo();invalidate();},
            recordOperation(event){dashboard?.recordOperation(event);}});
        rotor=rotorModule.createRotorWorkbench({capture:captureRotorGeometry,publish:publishRotorGeometry,
            isActive:()=>active&&!document.hidden,isBusy:()=>systemBusy('rotor'),busy(value){busy=!!value;toggleBusy();},
            notice,gpu:gpuCall,continuous:value=>continuous('rotor',value),
            changed(){if(model){syncSceneMetrics();invalidate();}},
            recordOperation(event){dashboard?.recordOperation(event);},
            motion(action,payload={}){
                if(action==='stop')return stopGeometryClock('rotor');
                if(action!=='start')throw new Error('ROTOR_CLOCK_ACTION_INVALID');
                playing=false;lastTick=0;framePacer.reset();
                geometryClock.start({time:geometryTime,rate:1,budgetSeconds:payload.budgetSeconds});
                geometryClockOwner='rotor';geometryMotionFrameBase=geometryMotionFrames;invalidate();return geometryClockStatus();
            }});
        dashboard=dashboardModule.createDashboard({status:()=>({playing,busy,frames,time,targetHz,
            pointCount:model.count,clouds:model.clouds,phaseBits:model.phaseBits,bytes:math.storageBytes(model),
            renderBytes:renderBytes(),archiveBytes,packCache:packCacheStatus()}),
            clearPackCache,isLive:()=>active&&!document.hidden&&!failure,onToolChanged:showTool});
        computer=computerModule.createComputer({
            isActive:()=>active&&!document.hidden,isBusy:()=>busy||liveComputers.size>0,
            pin(){syncAdmissions();},
            onChange(){syncAdmissions();toggleBusy();syncSceneSource();},
            tasks:{
                geometric:{engines:['cpu'],count:()=>{const s=geometric.status();return s.sharedFeatures
                        ?s.language.parameterCount+s.parameterCount+2*s.sharedFeatures.width:s.language?.parameterCount??s.hidden??16;},
                    prepare:()=>geometric.api.prepare(),
                    start:(_engine,{budgetSeconds})=>geometric.api.start({budgetSeconds,causalLanguage:true,liveScene:true}),
                    pause:()=>geometric.api.pause(),cancel:()=>geometric.cancel(),status:()=>geometric.status(),
                    // Large coordinate checkpoints include final admission,
                    // packing and a bounded30s native acknowledgement.
                    drainTimeoutMs:s=>s.guest.installed||s.machine?.transition?60000:5000,
                    isRunning:s=>!!s.machine?.live||!!s.service?.running,isWorking:s=>!!s.running,
                    progress:s=>s.service?.kind==='guest'?{instr:s.service.retiredInstructions||0,bilder:s.service.frames||0,sparat:s.service.checkpoints||0}
                        :s.language?{pass:s.service?.passes||0,'AI-steg':s.language.steps,parametrar:s.sharedFeatures
                            ?s.language.parameterCount+s.parameterCount+2*s.sharedFeatures.width:s.language.parameterCount}
                        :{pass:s.service?.passes||0,steg:s.steps||0,neuroner:s.hidden||16,sparat:s.service?.checkpoints||0},
                    error:s=>s.error||null,
                    continuousActions:['doom'],
                    actions:{generate:()=>geometric.api.predict($('geom-context-prompt').value),program:()=>geometric.api.runProgram(),
                        doom:(_engine,{budgetSeconds})=>geometric.api.start({budgetSeconds,guestMode:true})}},
                rotor:{engines:['cpu','gpu'],count:()=>model.count,
                    prepare({budgetSeconds}){$('rotor-budget').value=String(budgetSeconds);if(!rotor.status().bound)rotor.api.captureRotor();},
                    start:engine=>rotor.api.startRotor(engine),pause:()=>rotor.api.pauseRotor(),cancel:()=>rotor.cancel(),status:()=>rotor.status(),
                    isRunning:s=>s.service.running,isWorking:s=>s.running,progress:s=>({block:s.service.blocks,punkter:s.count})},
                neural:{engines:['cpu','gpu'],count:()=>neural.status().neurons,
                    prepare({budgetSeconds}){$('neural-budget').value=String(budgetSeconds);},
                    start:engine=>neural.api.startNeural(engine),pause:()=>neural.api.pauseNeural(),cancel:()=>neural.cancel(),status:()=>neural.status(),
                    isRunning:s=>s.service.running,isWorking:s=>s.running,progress:s=>({indata:s.responses,kö:s.service.queued}),
                    error:s=>s.service.stopReason&&s.service.stopReason!=='DRIFTBUDGET NÅDD'?s.service.stopReason:null,
                    actions:{train:engine=>neural.api.trainNeural(engine)}},
                language:{engines:['cpu'],count:()=>language.status().hidden,
                    async prepare({budgetSeconds}){$('lang-budget').value=String(Math.min(30,budgetSeconds||30));$('lang-service-budget').value=String(budgetSeconds);await language.api.prepareOmni();},
                    start:(_engine,{budgetSeconds})=>language.api.startLanguageService({budgetSeconds}),
                    pause:()=>language.api.pauseLanguageService(),cancel:()=>language.cancel(),status:()=>language.status(),
                    isRunning:s=>!!s.service?.running,isWorking:s=>s.running&&s.service?.state!=='WAITING',
                    progress:s=>({läge:s.service?.state==='WAITING'?'väntar på nya uppgifter':s.service?.state==='EXPLORING'?'utforskar':'tränar',
                        pass:s.service?.passes||0,försökssteg:s.service?.attemptedUpdates||0,neuroner:s.hidden,sparat:s.service?.checkpoints||0}),
                    actions:{train:()=>language.api.trainLanguage(),grow:()=>language.api.growLanguage(),
                        evaluate:()=>language.api.evaluateLanguage(),generate:()=>language.api.generateLanguage()}},
                matrix:{engines:['cpu','gpu'],count:()=>model.count,
                    prepare({budgetSeconds}){$('matrix-budget').value=String(budgetSeconds);$('matrix-mode').value='geometry32';matrixMode='geometry32';matrix.api.captureMatrix();},
                    start:engine=>matrix.api.startMatrixComputer(engine),pause:()=>matrix.api.pauseMatrixComputer(),cancel:()=>matrix.cancel(),status:()=>matrix.status(),
                    isRunning:s=>s.computer.running,isWorking:s=>s.running,progress:s=>({jobb:s.computer.batches,steg:s.computer.steps}),error:s=>s.lastError||null}
            }});
        computer.configure({task:'geometric',engine:'auto',budgetSeconds:0});
        computerView=computerViewModule.createComputerView({computer,onInspect:applyInspector,notice,isBusy:()=>busy,
            async pack(){guardSystem();return computer.status().requestedEngine==='gpu'?workbench.api.packGpu():pack();},
            async release(){if(computer.status().active||busy)throw new Error('Invänta pågående arbete.');
                const cleaned=await computer.cancel();if(cleaned.cleanupBlocked)throw new Error('GPU-frigöring är ännu inte verifierad.');
                await Promise.all([rotor.cancel(),neural.cancel(),matrix.cancel(),dynamics.cancel(),ai.cancel(),workbench.api.cancelGpu()]);
                computerView.refresh();}});
        qwenModule.connectLab({computer,computerView,model:geometric.api,qwen});
        $('ai-kind').addEventListener('change',safely(()=>selectAIKind($('ai-kind').value)));
        $('dynamics-kind').addEventListener('change',safely(()=>selectDynamicsKind($('dynamics-kind').value)));
        selectAIKind(aiKind);
        setTheme(theme);
        const dynamicsApi=Object.fromEntries(Object.entries(dynamics.api).map(([key,fn])=>[key,
            (...args)=>{if(!['dynamicsStatus','cancelDynamics','pauseDynamics'].includes(key)){selectDynamicsKind('coupled');dashboard.activateTool('dynamics');}return fn(...args);} ]));
        const rotorApi=Object.fromEntries(Object.entries(rotor.api).map(([key,fn])=>[key,
            (...args)=>{if(!['rotorStatus','cancelRotor','pauseRotor','releaseRotor'].includes(key)){selectDynamicsKind('rotor');dashboard.activateTool('dynamics');}return fn(...args);} ]));
        const aiApi=Object.fromEntries(Object.entries(ai.api).map(([key,fn])=>[key,
            (...args)=>{if(!['aiStatus','aiModel','pauseAI','cancelAI'].includes(key)){selectAIKind('legacy16');dashboard.activateTool('ai');}return fn(...args);} ]));
        const neuralApi=Object.fromEntries(Object.entries(neural.api).map(([key,fn])=>[key,
            (...args)=>{if(!['neuralStatus','neuralModel','pauseNeural','cancelNeural'].includes(key)){selectAIKind('scalable');dashboard.activateTool('ai');}return fn(...args);} ]));
        const languageApi=Object.fromEntries(Object.entries(language.api).map(([key,fn])=>[key,
            (...args)=>{if(!['languageStatus','languageModel','cancelLanguage','pauseLanguageService','omniSession','resumeOmni','prepareOmni','addOmniMaterial'].includes(key)){selectAIKind('language');dashboard.activateTool('ai');}return fn(...args);} ]));
        const matrixApi=Object.fromEntries(Object.entries(matrix.api).map(([key,fn])=>[key,
            (...args)=>{if(!['matrixStatus','cancelMatrix','pauseMatrixComputer'].includes(key))dashboard.activateTool('matrix');return fn(...args);} ]));
        window.ggRelationCloud={status,setActive,configure,inspect,select,edit,step,readback,pack,restore,duplicate,
            setTheme,setTargetHz,setWorkMotionEnabled,clearPackCache,setMotion,relation,observeState,activateTool:key=>dashboard.activateTool(key),
            ...workbench.api,...dynamicsApi,...rotorApi,...aiApi,...neuralApi,...languageApi,...matrixApi,selectAIKind,selectDynamicsKind,
            computerStatus:()=>computer.status(),configureComputer:value=>computerView.configure(value),
            geometricStatus:()=>geometric.status(),geometricModel:()=>geometric.api.model(),
            geometricSession:()=>geometric.api.session(),prepareGeometric:()=>geometric.api.prepare(),
            runGeometricProgram(){computer.configure({task:'geometric',engine:'cpu'});computerView.refresh();return computer.perform('program');},
            loadGeometricDoom:()=>requestGeometricDoom(true),
            closeGeometricDoom:()=>requestGeometricDoom(false),
            geometricGuestInput:event=>geometric.api.inputGuest(event),
            addGeometricMaterial:value=>geometric.api.addMaterial(value),predictGeometric:value=>geometric.api.predict(value),
            reserveGeometricMatrix:options=>geometric.api.reserveMatrix(options),
            enableGeometricFactorLearning:()=>geometric.api.enableFactorLearning(),
            enableGeometricLanguage:settings=>geometric.api.enableLanguage(settings),
            geometricReadPoint:id=>geometric.api.readPoint(id),geometricMovePoint:(id,position)=>geometric.api.movePoint(id,position),
            geometricWorkingScene:()=>geometricPreview?sceneModule.cloneScene(geometricPreview.scene):null,
            startComputer:()=>computer.start(),pauseComputer:()=>computer.pause(),cancelComputer:()=>computer.cancel(),
            performComputer:action=>computer.perform(action),showSection:section=>computerView.showSection(section),
            inspectDynamics(index){return dynamicsView.select(index);},
            observeDynamics(){const points=dynamicsView.observe();return points?Array.from(points):null;},
            observeAI(){const points=dynamicsSample?.request.mode==='ai'?dynamicsView.observe():null;return points?Array.from(points):null;},
            observeNeural(){const points=neuralView.observe();return points?Array.from(points):null;},
            inspectNeural(index){return neuralView.select(index);},
            observeLanguage(){const observed=languageView.observe();return observed?{positions:Array.from(observed.positions),activations:Array.from(observed.activations),
                worldPositions:observed.worldPositions?Array.from(observed.worldPositions):null,pointIds:observed.pointIds?Array.from(observed.pointIds):null,
                captureTime:observed.captureTime??null,currentTime:geometryTime}:null;},
            inspectLanguage(index){return languageView.select(index);},
            observeWorkMotion:()=>dynamicsView.observeWorkMotion(),
            observeGeometryComputer(index=selected){
                if(!Number.isInteger(index)||index<0||index>=model.count)throw new Error('GEOMETRY_POINT_INVALID');
                updateGeometry();const c=Math.floor(index/model.pointsPerCloud),pose=snapshot.pose;
                return {index,time:geometryTime,position:Array.from(pointGeometry.attributes.position.array.subarray(index*3,index*3+3)),
                    center:Array.from(pose.centers.subarray(c*3,c*3+3)),frame:Array.from(pose.frames.subarray(c*9,c*9+9)),
                    references:Array.from(referenceGeometry.attributes.position.array.subarray(c*9,c*9+9))};
            },
            setPlaying(value){guardSystem();if(busy||geometryClock.status().running)throw new Error('Invänta pågående arbete eller pausa klockan.');
                playing=!!value;lastTick=0;framePacer.reset();syncPlay();invalidate();return playing;},
            setTime:setSceneTime};
        resumeWhenConnected=()=>{if(active&&!document.hidden&&isGeometricView())geometric.api.prepare().catch(error=>notice('Modellen kunde inte återladdas: '+(error.message||error)));};
        resize();ready=true;syncPlay();announce();invalidate();if(bridge)resumeWhenConnected();
    } catch (error) {
        failure=String(error.message||error).slice(0,240);ready=false;
        $('notice').textContent='3D-vyn kunde inte starta: '+failure;
        $('scene-label').textContent='3D EJ TILLGÄNGLIG';
        window.ggRelationCloud={status:()=>({ready:false,active:false,error:failure}),setActive:()=>false};
        announce();
    }
})();
