/* Test-only owned-browser component probe. Production modules do the neural
 * work, geometric projection/readback and rendering. This is not app startup. */
(async()=>{
    'use strict';
    const config=window.ggRuntimeProbeConfig,need=(ok,message)=>{if(!ok)throw new Error(message);};
    const base=new URL(config.engineBase),load=name=>import(new URL(name,base));
    const [N,V,G,M,THREE]=await Promise.all([load('RelationCloudNeural.js'),load('RelationCloudNeuralView.js'),
        load('RelationCloudGeometry.js'),load('RelationCloudMath.js'),import(new URL('../../knowledge-cell/vendor/three.module.js',base))]);
    const n=512,p=32,patterns=Array.from({length:p},(_,row)=>Uint8Array.from({length:n},(_,i)=>{
        let bits=row&i,parity=0;while(bits){parity^=bits&1;bits>>>=1;}return parity?180:0;
    }));
    const input=patterns[7].slice();for(let i=0;i<51;i++)input[(i*73+19)%n]=180-input[(i*73+19)%n];
    const api=window.ggRelationCloud;need(api?.status().ready,'APP_NOT_READY');
    const phase=name=>window.ggMemoryPhase?.(name),heap=()=>{window.gc?.();return performance.memory?{
        usedJsHeapBytes:performance.memory.usedJSHeapSize,totalJsHeapBytes:performance.memory.totalJSHeapSize}:null;};
    phase('ui-configure');await api.configureNeural(n);const configuredHeap=heap();
    phase('ui-train');const trainAt=performance.now();
    document.getElementById('neural-patterns').value=patterns.map(N.formatPattern).join('\n');
    const trained=await api.trainNeural('cpu');const trainingWallMs=performance.now()-trainAt,trainedHeap=heap();
    document.getElementById('neural-input').value=N.formatPattern(input);document.getElementById('neural-sweeps').value='8';
    phase('ui-recall');const recallAt=performance.now();await api.recallNeural('cpu');const uiRecallWallMs=performance.now()-recallAt,recalledHeap=heap();
    const plain=api.neuralModel(),model={...plain,factors:Uint8Array.from(plain.factors),states:Uint8Array.from(plain.states)};
    need(model.factorCount===p&&model.neurons===n,'MODEL_SHAPE');
    const correctness=model.states.reduce((count,state,i)=>count+(state===patterns[7][i]),0);
    need(correctness===n,'RECALL_MISMATCH');
    const receipt=value=>Object.fromEntries(Object.entries(value).filter(([key])=>key!=='output'));
    const uiStatus=api.status(),ui={trainingWallMs,recallWallMs:uiRecallWallMs,
        trainingReceipt:receipt(trained.lastReceipt),recallReceipt:receipt(api.neuralStatus().lastReceipt),
        scene:uiStatus.neural.scene,totalRenderAttributesBytes:uiStatus.renderBytes,
        retainedNeuralTypedBytes:model.factors.byteLength+model.states.byteLength,
        legacyDataTypedBytes:uiStatus.bytes.typedArrayBytes,geometryTypedBytes:uiStatus.geometryComputer?.stateBytes??null,
        configuredHeap,trainedHeap,recalledHeap};
    api.setActive(false);
    phase('component');
    const theme={clouds:['#87afd7','#87afaf','#af87d7','#d78787','#d7af87','#87af87','#d7d787','#d787af'],
        accent:'#87afd7',warning:'#d7d787',positive:'#87af87',negative:'#d78787'};
    const carrier=G.createGeometry(M.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true});
    const group=new THREE.Group(),scene=new THREE.Scene();scene.add(group);
    const view=V.createNeuralView({THREE,group,geometry:()=>carrier,theme:()=>theme});
    const box=document.getElementById('stage').getBoundingClientRect(),canvas=document.createElement('canvas');
    canvas.style.cssText='position:fixed;left:0;top:0;pointer-events:none;opacity:0';document.body.appendChild(canvas);
    const renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:true,powerPreference:'low-power'});
    renderer.setPixelRatio(1);renderer.setSize(Math.max(1,Math.round(box.width)),Math.max(1,Math.round(box.height)),false);
    const camera=new THREE.PerspectiveCamera(42,box.width/box.height,.05,200);camera.position.set(7,5,12);camera.lookAt(0,0,0);
    const gl=renderer.getContext(),timer=gl.getExtension('EXT_disjoint_timer_query_webgl2'),debug=gl.getExtension('WEBGL_debug_renderer_info');
    const adapter={webglVersion:gl.getParameter(gl.VERSION),renderer:debug?gl.getParameter(debug.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),timerExtension:!!timer};
    const timings={neural:[],geometry:[],readback:[],renderSubmission:[],renderGpu:[]},pending=[];
    const median=values=>{const a=values.slice().sort((x,y)=>x-y);return a.length?a[Math.floor(a.length/2)]:null;};
    const stats=values=>({count:values.length,medianMs:median(values),minMs:values.length?Math.min(...values):null,maxMs:values.length?Math.max(...values):null,
        p95Ms:values.length?values.slice().sort((x,y)=>x-y)[Math.min(values.length-1,Math.floor(values.length*.95))]:null});
    const collect=()=>{
        for(let i=pending.length-1;i>=0;i--){const item=pending[i];if(!gl.getQueryParameter(item.query,gl.QUERY_RESULT_AVAILABLE))continue;
            if(!gl.getParameter(timer.GPU_DISJOINT_EXT)&&item.record)timings.renderGpu.push(gl.getQueryParameter(item.query,gl.QUERY_RESULT)/1e6);
            gl.deleteQuery(item.query);pending.splice(i,1);
        }
    };
    const request=N.createRequest(model,{operation:'recall',input,sweeps:8,threshold:0});
    let mismatches=0,finite=true;const memoryFrames=[];let firstBytes=null,lastBytes=null;
    try{
        view.present(model,{layer:-1,time:0});view.setVisible(true);
        for(let i=0;i<3;i++)N.referenceNeural(request);
        for(let i=0;i<11;i++){const at=performance.now(),answer=N.referenceNeural(request);timings.neural.push(performance.now()-at);
            need(answer.states.every((value,j)=>value===patterns[7][j]),'REFERENCE_MISMATCH');}
        const total=config.frames??1000,warm=20;
        for(let frame=0;frame<total+warm;frame++){
            const record=frame>=warm,stamp=frame/60,at=performance.now();view.update(stamp);const geometryMs=performance.now()-at;
            const readAt=performance.now(),observed=N.readDirections(view.observe());const readMs=performance.now()-readAt;
            for(let i=0;i<n;i++)if(observed[i]!==model.states[i])mismatches++;
            finite=finite&&view.mesh().geometry.attributes.position.array.every(Number.isFinite);
            let query=null;if(timer&&pending.length<32){query=gl.createQuery();gl.beginQuery(timer.TIME_ELAPSED_EXT,query);}
            const renderAt=performance.now();renderer.render(scene,camera);const renderMs=performance.now()-renderAt;
            if(query){gl.endQuery(timer.TIME_ELAPSED_EXT);pending.push({query,record});}
            if(record){timings.geometry.push(geometryMs);timings.readback.push(readMs);timings.renderSubmission.push(renderMs);}
            const bytes=view.status();firstBytes??=bytes;lastBytes=bytes;
            if(frame===warm||frame===warm+Math.floor(total/2)||frame===warm+total-1)memoryFrames.push({frame:Math.max(0,frame-warm),...bytes});
            if(frame%16===0||pending.length>=32){collect();await new Promise(r=>setTimeout(r,0));}
        }
        gl.flush();const until=performance.now()+5000;
        while(pending.length&&performance.now()<until){collect();if(pending.length)await new Promise(r=>setTimeout(r,2));}
        const buffersStable=['renderBytes','observerBytes','scratchBytes','carrierBytes','modelBytes'].every(key=>firstBytes[key]===lastBytes[key]);
        need(mismatches===0&&finite&&buffersStable,'DYNAMIC_STATE_OR_BUFFER_FAILURE');
        window.ggRuntimeProbeResult={status:'PASS',ui,adapter,componentFrames:total,simulationSeconds:(total+warm-1)/60,
            exactCoordinateMismatches:mismatches,finiteGeometry:finite,stableTypedBuffers:buffersStable,memoryFrames,
            retainedViewModelBytes:lastBytes.modelBytes,componentRenderBytes:lastBytes.renderBytes,
            componentObserverBytes:lastBytes.observerBytes,componentCarrierBytes:lastBytes.carrierBytes,
            cpu:{neural:stats(timings.neural),geometry:stats(timings.geometry),coordinateReadback:stats(timings.readback),
                renderSubmission:stats(timings.renderSubmission)},renderGpu:stats(timings.renderGpu),unresolvedRenderQueries:pending.length,
            rendererScope:'Actual production NeuralView in a separate matching-size Three.js component renderer; old Root UI/shell paused. Timed frames are a burst, not measured display FPS.',
            memoryScope:'Typed CPU arrays/copies are exact. They are additional to app, browser and driver storage. No GPU VRAM inferred from RSS.'};
    }finally{
        for(const item of pending)gl.deleteQuery(item.query);view.dispose();renderer.dispose();renderer.forceContextLoss();canvas.remove();
    }
    return window.ggRuntimeProbeResult;
})();
