"""Opt-in actual browser/GPU component cost probe for 32 memories of length512.

Run with --hardware. Production Root, NeuralView, geometry and neural kernels
are executed in an owned installed-browser process, never the main desktop.
Only a compact returned dictionary is retained; finally removes the profile.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import threading
import time
from unittest.mock import patch

from backend.game_engine_logic_lab import BrowserGpuRuntime
from backend.game_engine_cloud_neural import NEURAL_KERNEL, encode_angles, verify_result

PROJECT=Path(__file__).resolve().parents[1]
FIXTURE=PROJECT/'tests/fixtures/cloud_runtime_probe.js'


def binary_patterns():
    return [[180 if (row&i).bit_count()%2 else 0 for i in range(512)] for row in range(32)]


def sample_process_tree(pid):
    """RSS can double-count shared pages. USS/private commit are separate fields."""
    import psutil
    rows=[]
    try:
        root=psutil.Process(pid);processes=[root,*root.children(recursive=True)]
    except psutil.Error:
        return {'processes':0,'rssBytes':0,'ussBytes':None,'privateCommittedBytes':None}
    for process in processes:
        try:
            memory=process.memory_info();full=process.memory_full_info()
            rows.append((memory.rss,getattr(full,'uss',None),getattr(memory,'private',None)))
        except psutil.Error:
            pass
    return {'processes':len(rows),'rssBytes':sum(row[0] for row in rows),
            'ussBytes':sum(row[1] for row in rows) if rows and all(row[1] is not None for row in rows) else None,
            'privateCommittedBytes':sum(row[2] for row in rows) if rows and all(row[2] is not None for row in rows) else None}


class MemorySampler:
    def __init__(self,pid):
        self.pid=pid;self.rows=[];self.stop_event=threading.Event();self.thread=None;self.phase='setup'
    def start(self):
        def watch():
            while not self.stop_event.is_set() and len(self.rows)<1200:
                self.rows.append({'phase':self.phase,**sample_process_tree(self.pid)});self.stop_event.wait(.02)
        self.thread=threading.Thread(target=watch,daemon=True);self.thread.start();return self
    def stop(self):
        self.stop_event.set()
        if self.thread:self.thread.join(5)
        if self.thread and self.thread.is_alive():raise RuntimeError('MEMORY_SAMPLER_DID_NOT_STOP')
        def summarize(rows):return {key:max((row[key] for row in rows if row[key] is not None),default=None)
                for key in ('processes','rssBytes','ussBytes','privateCommittedBytes')}|{'samples':len(rows)}
        return summarize(self.rows)|{'phases':{phase:summarize([r for r in self.rows if r['phase']==phase]) for phase in sorted({r['phase'] for r in self.rows})}}


def evaluate(runtime,expression,*,await_promise=False):
    result=runtime._call('Runtime.evaluate',dict(expression=expression,awaitPromise=await_promise,returnByValue=True))
    if 'exceptionDetails' in result:
        error=result['exceptionDetails'].get('exception',{}).get('description','JAVASCRIPT_PROBE_FAILED')
        raise RuntimeError(error[:1800])
    return result.get('result',{}).get('value')


def run_hardware_probe(*,frames=1000):
    if type(frames) is not int or not 1<=frames<=2000:raise ValueError('frame bound')
    runtime=BrowserGpuRuntime(timeout_s=60)
    original=subprocess.Popen;sampler=None;cleanup=None
    def launch(args,*a,**kw):
        if isinstance(args,list) and '--headless=new' in args:
            args=[args[0],'--allow-file-access-from-files','--js-flags=--expose-gc','--enable-precise-memory-info',*args[1:]]
        return original(args,*a,**kw)
    try:
        with patch('subprocess.Popen',launch):runtime.open()
        runtime._call('Emulation.setDeviceMetricsOverride',dict(width=1000,height=660,deviceScaleFactor=1,mobile=False))
        runtime._call('Page.navigate',dict(url=(PROJECT/'qml/components/engine/RelationCloud.html').as_uri()))
        until=time.monotonic()+15
        while time.monotonic()<until:
            if evaluate(runtime,'window.ggRelationCloud?.status().ready===true'):break
            time.sleep(.025)
        else:raise RuntimeError('OWNED_UI_NOT_READY')
        runtime._call('HeapProfiler.collectGarbage');heap_before=runtime._call('Runtime.getHeapUsage')
        process_before=sample_process_tree(runtime._process.pid)
        sampler=MemorySampler(runtime._process.pid).start()
        runtime._call('Runtime.addBinding',{'name':'ggMemoryPhase'})
        recv=runtime._connection.recv
        def observed_recv(*args,**kw):
            raw=recv(*args,**kw)
            try:
                event=json.loads(raw)
                if event.get('method')=='Runtime.bindingCalled' and event.get('params',{}).get('name')=='ggMemoryPhase':
                    sampler.phase=event['params']['payload']
            except (ValueError,TypeError):pass
            return raw
        runtime._connection.recv=observed_recv
        config={'engineBase':(PROJECT/'qml/components/engine').as_uri()+'/', 'frames':frames}
        result=evaluate(runtime,'window.ggRuntimeProbeConfig='+json.dumps(config)+';\n'+FIXTURE.read_text(encoding='utf-8'),await_promise=True)
        if result.get('status')!='PASS':raise RuntimeError('COMPONENT_PROBE_FAILED')
        runtime._call('HeapProfiler.collectGarbage');heap_after=runtime._call('Runtime.getHeapUsage')
        process_after=sample_process_tree(runtime._process.pid)
        result.update(runtime=runtime.runtime,heapBefore=heap_before,heapAfter=heap_after,
                      ownedBrowserProcessMemoryBefore=process_before,ownedBrowserProcessMemoryAfter=process_after,
                      processMemoryScope='Sum over the owned browser tree, including renderer/GPU process and app/module overhead; RSS can include shared pages. USS is unique resident bytes when available. Not per-model attribution or VRAM.')
        # Actual production WebGPU kernel reports compute timestamps separately
        # from projection submit/wait and readback. The independent Python audit
        # remains outside that timestamp. No matched dense GPU baseline here.
        patterns=binary_patterns();empty=[90]*512
        train={'schema':'gg.cloud-gpu.ai-request.v2','operation':'train','neurons':512,'factorCount':0,
               'factors':'','states':encode_angles(empty),'patterns':[encode_angles(row) for row in patterns],
               'input':'','sweeps':1,'threshold':0}
        runtime.script_path=NEURAL_KERNEL
        sampler.phase='native-train'
        gpu_train=verify_result(train,runtime.evaluate(train))
        factors=[value for row in patterns for value in row]
        stimulus=patterns[7].copy()
        for i in range(51):stimulus[(i*73+19)%512]=180-stimulus[(i*73+19)%512]
        request={'schema':'gg.cloud-gpu.ai-request.v2','operation':'recall','neurons':512,'factorCount':32,
                 'factors':encode_angles(factors),'states':encode_angles(empty),'patterns':[],
                 'input':encode_angles(stimulus),'sweeps':8,'threshold':0}
        gpu_rows=[]
        sampler.phase='native-recall'
        for run in range(7):
            row=verify_result(request,runtime.evaluate(request))
            if row['status']!='PASS' or row['backendMismatches']!=0:raise RuntimeError('NATIVE_GPU_AUDIT_FAILED')
            if run:
                gpu_rows.append({key:row.get(key) for key in ('status','adapter','timings','backendVerifyMs','neuralAllocatedBytes',
                    'neuronUpdates','factorWrites','changes','energyBefore','energyAfter','deviceReleased','buffersReleased','kernelWallMs')})
        result['nativeGpu']={'training':{key:gpu_train.get(key) for key in ('status','adapter','timings','backendVerifyMs','neuralAllocatedBytes','factorWrites')},
                             'recallRows':gpu_rows,'warmupRecallExcluded':1,
                             'scope':'Production factor kernel on hardware, N512/P32/sweeps8. No matched dense GPU baseline; compute GPU timestamp excludes projection, transfer, CPU auditing and rendering.'}
        result['ownedBrowserProcessMemoryPeak']=sampler.stop();sampler=None
        result['ownedBrowserProcessMemoryPeak']['shortUiPhasePeaksResolved']=all(
            name in result['ownedBrowserProcessMemoryPeak']['phases'] for name in ('ui-train','ui-recall'))
        result['ownedBrowserProcessMemoryPeak']['shortPhaseScope']='Training/recall took only milliseconds; sampler includes expensive process-tree USS reads and cannot certify short-phase peaks. Before/after JS heap checkpoints and exact typed allocations are reported separately.'
    finally:
        if sampler:sampler.stop()
        cleanup=runtime.close()
    if not cleanup.get('scratch_cleaned') or not cleanup.get('browser_stopped') or cleanup.get('budget_check_failed'):
        raise RuntimeError('OWNED_PROBE_CLEANUP_UNVERIFIED')
    result['cleanup']=cleanup
    return result


def run_fast_ui_memory_probe():
    """One actual train/recall, fast cached-PID RSS samples, no repeated work.

    Slow USS enumeration is deliberately outside the two measured phases.
    This is still sampled memory, never an assertion of an atomic peak.
    """
    import psutil
    runtime=BrowserGpuRuntime(timeout_s=30);original=subprocess.Popen
    stopped=threading.Event();rows=[];phase={'name':'setup'};thread=None
    def launch(args,*a,**kw):
        if isinstance(args,list) and '--headless=new' in args:
            args=[args[0],'--allow-file-access-from-files','--js-flags=--expose-gc',*args[1:]]
        return original(args,*a,**kw)
    try:
        with patch('subprocess.Popen',launch):runtime.open()
        runtime._call('Page.navigate',{'url':(PROJECT/'qml/components/engine/RelationCloud.html').as_uri()})
        until=time.monotonic()+15
        while time.monotonic()<until:
            if evaluate(runtime,'window.ggRelationCloud?.status().ready===true'):break
            time.sleep(.025)
        else:raise RuntimeError('OWNED_UI_NOT_READY')
        evaluate(runtime,"window.ggRelationCloud.configureNeural(512)",await_promise=True)
        before=sample_process_tree(runtime._process.pid)
        root=psutil.Process(runtime._process.pid);processes=[root,*root.children(recursive=True)];cached={p.pid for p in processes}
        runtime._call('Runtime.addBinding',{'name':'ggFastMemoryPhase'})
        receive=runtime._connection.recv
        def recv(*a,**kw):
            raw=receive(*a,**kw)
            try:
                event=json.loads(raw)
                if event.get('method')=='Runtime.bindingCalled' and event.get('params',{}).get('name')=='ggFastMemoryPhase':phase['name']=event['params']['payload']
            except (ValueError,TypeError):pass
            return raw
        runtime._connection.recv=recv
        def watch():
            while not stopped.is_set() and len(rows)<10000:
                started=time.perf_counter();name=phase['name'];rss=0;count=0
                for process in processes:
                    try:rss+=process.memory_info().rss;count+=1
                    except psutil.Error:pass
                rows.append({'at':started,'ended':time.perf_counter(),'phase':name,'rssBytes':rss,'processes':count})
                stopped.wait(.001)
        expression="""(async()=>{
            const a=window.ggRelationCloud,N=await import(new URL('RelationCloudNeural.js',location.href));
            const patterns=Array.from({length:32},(_,row)=>Uint8Array.from({length:512},(_,i)=>{
                let bits=row&i,parity=0;while(bits){parity^=bits&1;bits>>>=1;}return parity?180:0;
            }));
            document.getElementById('neural-patterns').value=patterns.map(N.formatPattern).join('\\n');
            const input=patterns[7].slice();for(let i=0;i<51;i++)input[(i*73+19)%512]=180-input[(i*73+19)%512];
            document.getElementById('neural-input').value=N.formatPattern(input);document.getElementById('neural-sweeps').value='8';
            window.gc?.();ggFastMemoryPhase('ui-train');let at=performance.now();await a.trainNeural('cpu');const trainingWallMs=performance.now()-at;
            const train=a.neuralStatus(),trainView=a.status().neural.scene;
            ggFastMemoryPhase('ui-recall');at=performance.now();await a.recallNeural('cpu');const recallWallMs=performance.now()-at;
            const recall=a.neuralStatus(),recallView=a.status().neural.scene;ggFastMemoryPhase('done');
            return {trainingWallMs,recallWallMs,trainingModelBytes:train.modelBytes,recallModelBytes:recall.modelBytes,
                trainingCpuMs:train.lastReceipt.cpuMs,recallCpuMs:recall.lastReceipt.cpuMs,trainView,recallView};
        })()"""
        thread=threading.Thread(target=watch,daemon=True);thread.start()
        ui=evaluate(runtime,expression,await_promise=True)
        stopped.set();thread.join(5)
        if thread.is_alive():raise RuntimeError('MEMORY_SAMPLER_DID_NOT_STOP')
        after=sample_process_tree(runtime._process.pid)
        post={p.pid for p in [root,*root.children(recursive=True)]}
        phases={}
        for name in ('ui-train','ui-recall'):
            selected=[r for r in rows if r['phase']==name];starts=[r['at'] for r in selected]
            gaps=[(b-a)*1000 for a,b in zip(starts,starts[1:])]
            max_gap=max(gaps,default=None)
            phases[name]={'samples':len(selected),'sampledRssMaxBytes':max((r['rssBytes'] for r in selected),default=None),
                          'sampledRssMinBytes':min((r['rssBytes'] for r in selected),default=None),
                          'maxSampleGapMs':max_gap,'meanSampleGapMs':sum(gaps)/len(gaps) if gaps else None,
                          'maxTreeScanMs':max(((r['ended']-r['at'])*1000 for r in selected),default=None),
                          'sampledPeakCadenceResolved':len(selected)>=5 and max_gap is not None and max_gap<=4,
                          'allCachedProcessesObserved':all(r['processes']==len(cached) for r in selected)}
        result={'status':'PASS','ui':ui,'phases':phases,'cachedProcessCount':len(cached),'ownedProcessTreeUnchanged':cached==post,
                'before':before,'after':after,'scope':'One actual32patternN512UItrainingandone8sweeprecall. FastcachedPIDRSSsampler; sumcaninclude sharedpages. StageboundariesarriveviaCDPbinding. Sampledpeaknotatomicpeak; shortunresolvedcadenceexplicit.'}
    finally:
        stopped.set()
        if thread:thread.join(5)
        cleanup=runtime.close()
    if not cleanup.get('scratch_cleaned') or not cleanup.get('browser_stopped'):raise RuntimeError('OWNED_MEMORY_PROBE_CLEANUP_UNVERIFIED')
    result['cleanup']=cleanup
    return result


def run_guest_capacity_probe(guest_root, *, expected_first, expected_warmup, expected_final, paced=False,realtime=False,
                             hidden=28,context=4,points_per_cloud=None,geometry_hz=0):
    """180 real coordinate guest frames in an owned installed browser.

    Includes a real canvas upload, but not Qt composition or the nine-sphere
    dashboard. Unpaced output is capacity, not a claim of real-time gameplay.
    """
    import hashlib
    import re
    from backend.application_paths import STATE_ROOT
    from tests.test_game_engine_cloud_doom import probe_shape
    shape=probe_shape(hidden,context,points_per_cloud)
    if type(geometry_hz) is not int or not 0<=geometry_hz<=120:
        raise ValueError('Guest publication rate must be0..120Hz')
    guest_root=Path(guest_root).resolve()
    for value in (expected_first,expected_warmup,expected_final):
        if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{64}',value):raise ValueError('Explicit frame oracles required')
    manifest=json.loads((guest_root/'doom.json').read_text(encoding='utf-8'))
    asset=STATE_ROOT/'geometric-guest-assets/doom1.wad'
    for path,sha in ((guest_root/'doom.bin',manifest['sha256']),(guest_root/'geometry_cpu.wasm',manifest['kernelSha256']),
                     (asset,manifest['assetSha256'])):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:raise RuntimeError('GUEST_SOURCE_BINDING_INVALID')
    config=dict(base=(PROJECT/'qml/components/engine').as_uri()+'/',guest=guest_root.as_uri()+'/',asset=asset.as_uri(),
                expected=[expected_first,expected_warmup,expected_final],paced=bool(paced),realtime=bool(realtime),
                shape=shape,geometryHz=geometry_hz)
    runtime=BrowserGpuRuntime(timeout_s=120);original=subprocess.Popen
    def launch(args,*a,**kw):
        if isinstance(args,list) and '--headless=new' in args:args=[args[0],'--allow-file-access-from-files',*args[1:]]
        return original(args,*a,**kw)
    try:
        with patch('subprocess.Popen',launch):runtime.open()
        page=runtime._scratch.path/'guest-probe.html'
        page.write_text('<!doctype html><meta charset="utf-8"><title>Owned guest capacity probe</title>',encoding='utf-8')
        runtime._call('Page.navigate',dict(url=page.as_uri()))
        until=time.monotonic()+15
        while time.monotonic()<until:
            if evaluate(runtime,'document.readyState==="complete" && location.href==='+json.dumps(page.as_uri())):break
            time.sleep(.025)
        else:raise RuntimeError('OWNED_GUEST_PAGE_NOT_READY')
        expression=r'''(async()=>{
const config=CONFIG,need=(ok,message)=>{if(!ok)throw new Error(message);},
 [C,O,S,G,M]=await Promise.all(['RelationCloudGeometricComputer.js','RelationCloudOmni.js','RelationCloudLanguageScene.js','RelationCloudGeometry.js','RelationCloudMath.js'].map(x=>import(config.base+x))),
 get=async path=>new Uint8Array(await(await fetch(path)).arrayBuffer()),
 manifest=await(await fetch(config.guest+'doom.json')).json(),
 [image,kernel,asset]=await Promise.all([get(config.guest+'doom.bin'),get(config.guest+'geometry_cpu.wasm'),get(config.asset)]),
 hash=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),x=>x.toString(16).padStart(2,'0')).join('');
need(await hash(image)===manifest.sha256&&await hash(kernel)===manifest.kernelSha256&&await hash(asset)===manifest.assetSha256,'source binding');
const scene=S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:config.shape.pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true}),.2),
 base=C.createModel(scene,O.OMNI_VOCAB,{hidden:config.shape.hidden,context:config.shape.context,seed:20261204}),neural=C.inspect(base).words,
 canvas=document.createElement('canvas');canvas.width=320;canvas.height=200;document.body.append(canvas);const ctx=canvas.getContext('2d'),canvasImage=new ImageData(320,200);
let model=C.attachGuest(base,image,{ramBytes:manifest.ramBytes,entry:manifest.entry,clockHz:manifest.clockHz,assetBytes:asset.length,assetHash:manifest.assetSha256}),
 frames=0,pause=false,pending=-1,beforeMovement=null,afterMovement=null,receipt=null,activeMs=0,
 publicationEvents=0,publicationPoints=0,publicationSamples=0,publicationObserverMs=0,canvasUploadMs=0,totalKernelMs=0;
const times=[],retirements=[],gameTics=[],keys=[],oracles=[],began=performance.now();
const options={continuous:true,instructions:1000000000,budgetMs:100000,kernel,asset,...(config.paced?{presentationHz:60}:{}),
 ...(config.geometryHz?{geometryHz:config.geometryHz,onGeometryPhase:event=>{
   const at=performance.now();need(event.verified===true&&event.scene.geometry.count===config.shape.points&&event.scene.geometry.clouds===9,'verified publication shape');
   need(event.pagedSample.positions.length<=256*3,'bounded RAM sample');publicationEvents++;publicationPoints+=event.scene.geometry.count;
   publicationSamples+=event.pagedSample.positions.length/3;publicationObserverMs+=performance.now()-at;
 }}:{}),
 ...(manifest.clockService===11&&!config.realtime?{guestNow:()=>activeMs}:{}),
 shouldPause:()=>pause,inputEvents:slots=>keys.splice(0,slots),
 onFrame:frame=>{frames++;need(frames<=180,'frame bound');times.push(performance.now());retirements.push(null);gameTics.push(frame.gameTic??null);pending=frames-1;
 const canvasStart=performance.now();need(frame.width===320&&frame.height===200&&frame.stride===1280,'actual canvas shape');
 canvasImage.data.set(frame.pixels);ctx.putImageData(canvasImage,0,0);canvasUploadMs+=performance.now()-canvasStart;
 if([1,120,180].includes(frames))oracles.push(frame.pixels.slice());
 if(frames===114)beforeMovement=frame.pixels.slice();if(frames===120)afterMovement=frame.pixels.slice();
 if(frames<=4)keys.push({key:13,pressed:true},{key:13,pressed:false});
 if(frames===115)keys.push({key:173,pressed:true});if(frames===119)keys.push({key:173,pressed:false});
 if(frames===1||frames===180)pause=true;activeMs+=1000/60;},
 onProgress:event=>{if(pending>=0){retirements[pending]=event.retiredInstructions;pending=-1;}}};
const first=await C.runProcessorAsync(model,options);need(first.trapCode===0&&frames===1,'first frame');model=first.model;
totalKernelMs+=first.receipt?.kernelMs??0;
pause=false;const offset=first.processor.retired;options.onProgress=event=>{if(pending>=0){retirements[pending]=offset+event.retiredInstructions;pending=-1;}};
const last=await C.runProcessorAsync(model,options);need(last.trapCode===0&&frames===180,'completed guest window');receipt=last.receipt;
totalKernelMs+=last.receipt?.kernelMs??0;
const hashes=await Promise.all(oracles.map(hash));
if(config.realtime){
 need(manifest.clockService===11&&hashes[0]===config.expected[0],'real-time clock and independent initial image');
 need(gameTics.every(Number.isInteger),'actual guest game-tic telemetry');
}else need(hashes.every((h,i)=>h===config.expected[i]),'independent frame oracle');
need(await hash(beforeMovement)!==await hash(afterMovement),'movement changes actual image');
const finalWords=C.inspect(last.model).words;need(neural.every((v,i)=>finalWords[i]===v),'learner preserved');
const intervals=times.slice(121).map((t,i)=>t-times[120+i]),span=times[179]-times[120],
 ordered=intervals.slice().sort((a,b)=>a-b);
const gameTicHz=Number.isInteger(gameTics[179])&&Number.isInteger(gameTics[120])?(gameTics[179]-gameTics[120])*1000/span:null;
if(config.realtime)need(gameTicHz>=30&&gameTicHz<=40,'35Hz game logic versus active wall time: '+JSON.stringify({gameTicHz,span,
 firstTic:gameTics[120],lastTic:gameTics[179],clock:Array.from(C.inspectProcessor(last.model).devices.slice(88,92)),frames}));
const elapsedMs=performance.now()-began;
return {status:'PASS',runtime:navigator.userAgent,frames,warmup:120,steadyHz:59000/span,steadyMs:span,
 fixture:config.shape,publication:{targetHz:config.geometryHz,events:publicationEvents,primaryPoints:publicationPoints,
  sampledRamPoints:publicationSamples,observerMs:publicationObserverMs,
  scope:'Actual compiled-kernel publication producer plus minimal checked callback; no nine-sphere Three.js draw or Qt compositor.'},
 canvas:{width:320,height:200,bufferReused:true,uploadAndCopyMs:canvasUploadMs,scope:'Measured actual ImageData copy and canvas putImageData; not compositor paint acknowledgement.'},
 hostTiming:{kernelMs:totalKernelMs,nonKernelElapsedMs:Math.max(0,elapsedMs-totalKernelMs),scope:'Actual Wasm run time summed across both resident executions; remainder includes frame read/palette, publication, cooperative waits, canvas copy/upload, setup/export and oracle work, not separately attributed.'},
 actualGameTics:gameTics[179]===null?null:gameTics[179]-gameTics[120],gameTicHz,realtime:config.realtime,
 medianFrameMs:ordered[29],p95FrameMs:ordered[56],steadyInstructions:retirements[179]-retirements[119],
 elapsedMs,retired:last.processor.retired,hashes,receipt,paced:config.paced,
 scope:config.realtime?'Actual active wall-clock game logic +320x200canvas upload; first image oracle, variable-time later images; no Qt/compositor parity claim.':'Deterministic injected game time, exact3image oracles +320x200canvas upload; capacity rather than real-time gameplay, no Qt/compositor parity claim.'};
})()'''.replace('CONFIG',json.dumps(config))
        result=evaluate(runtime,expression,await_promise=True)
    finally:cleanup=runtime.close()
    if not cleanup.get('scratch_cleaned') or not cleanup.get('browser_stopped'):raise RuntimeError('OWNED_GUEST_PROBE_CLEANUP_UNVERIFIED')
    return {**result,'cleanup':cleanup}


if __name__=='__main__':
    if sys.argv[1:]==['--hardware']:print(json.dumps(run_hardware_probe(),ensure_ascii=False))
    else:
        import argparse
        parser=argparse.ArgumentParser();parser.add_argument('--guest-capacity',action='store_true',required=True)
        parser.add_argument('--guest-root',type=Path,required=True);parser.add_argument('--expected-first',required=True)
        parser.add_argument('--expected-warmup',required=True);parser.add_argument('--expected-final',required=True)
        parser.add_argument('--hidden',type=int,default=28);parser.add_argument('--context',type=int,default=4)
        parser.add_argument('--points-per-cloud',type=int)
        parser.add_argument('--geometry-hz',type=int,default=0,help='Optional publication producer cadence; not full nine-sphere UI rendering.')
        parser.add_argument('--paced',action='store_true');parser.add_argument('--realtime',action='store_true');args=parser.parse_args()
        print(json.dumps(run_guest_capacity_probe(args.guest_root,expected_first=args.expected_first,expected_warmup=args.expected_warmup,
                                                 expected_final=args.expected_final,paced=args.paced,realtime=args.realtime,
                                                 hidden=args.hidden,context=args.context,points_per_cloud=args.points_per_cloud,
                                                 geometry_hz=args.geometry_hz),ensure_ascii=False))
