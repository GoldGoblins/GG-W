"""Exercise the local Three.js experiment in an isolated QtWebEngine process."""
from __future__ import annotations

import gc
import base64
import hashlib
import json
from math import isfinite
import os
from pathlib import Path
import shutil
import subprocess
import struct
import sys
import tempfile
import time
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
GUEST_SCENARIOS=('guest','guest-compositor','guest-large-pause','guest-large-pause-baseline')


class _CausalTransportProfile:
    """Timing-only Host/QML share of the opt-in64KiB sample reservoir."""
    def __init__(self):
        from array import array
        import threading
        self.lock=threading.Lock()
        self.values=array('d',[0.]*(16*64))
        self.stages={}
        self.pending={}
        self.dropped=0

    def add(self,label,ms):
        if not isfinite(ms) or ms<0:return
        with self.lock:
            row=self.stages.get(label)
            if row is None:
                if len(self.stages)>=16:self.dropped+=1;return
                row=self.stages[label]={'index':len(self.stages),'count':0,'stored':0,'total':0.,'max':0.}
            row['count']+=1;row['total']+=ms;row['max']=max(row['max'],ms)
            if row['stored']<64:
                self.values[row['index']*64+row['stored']]=ms;row['stored']+=1
            else:self.dropped+=1

    def emitted(self,identifier,kind):
        with self.lock:
            if len(self.pending)>=20:self.dropped+=1;return
            self.pending[identifier]=(kind,time.perf_counter())

    def qml(self,identifier):
        with self.lock:value=self.pending.pop(identifier,None)
        if value:self.add(value[0]+':hostSignalToQmlMs',(time.perf_counter()-value[1])*1000)

    def reset(self):
        with self.lock:
            self.stages.clear();self.pending.clear();self.dropped=0

    def snapshot(self):
        with self.lock:
            summary={}
            for name,row in self.stages.items():
                values=sorted(self.values[row['index']*64:row['index']*64+row['stored']])
                summary[name]={'count':row['count'],'samples':row['stored'],'totalMs':row['total'],
                    'medianMs':values[len(values)//2] if values else None,
                    'p95Ms':values[min(len(values)-1,int(len(values)*.95))] if values else None,'maxMs':row['max']}
            return {'stages':summary,'dropped':self.dropped,'pending':len(self.pending),'sampleCapacityBytes':8192,
                'scope':'Test-only Python monotonic timers. hostSignalToQmlMs is completion emit to an additional QML signal observer calling a timing-only Host Slot; includes queued delivery and that observer call, not the exact production handler body. First64 samples in16 stages, no payloads/identifiers in summary. Together with112 Main stages the numeric sample budget is64KiB.'}


def _causal_main_profile_sources(*,direct_reply=False):
    """Capture bounded timing/delivery diagnostics, never Core forks.

    Original Core, geometry, codec and register modules retain their original
    URLs and private ownership registries. The returned sources are written
    only into an owned ArtifactBudget by the opt-in Qt fixture below.
    """
    import re
    assert isinstance(direct_reply,bool),'CADENCE_DIRECT_REPLY_OPTION'
    engine=PROJECT/'qml/components/engine'
    names=('RelationCloudGeometricWorkbench.js','RelationCloudValidationClient.js','RelationCloudNativeClient.js','RelationCloud.js')
    captured={name:(engine/name).read_text(encoding='utf-8') for name in names}
    prelude=r"""
const __ggMP=globalThis.__ggCausalMainProfile??=(()=>{
 const MAX_STAGES=112,MAX_SAMPLES=64,values=new Float64Array(MAX_STAGES*MAX_SAMPLES),stages=new Map(),
  packets=new WeakMap(),handles=new WeakMap(),requests=new WeakMap();let epoch=0,pending=0,completed=0,errors=0,dropped=0,
   clockLower=-Infinity,clockUpper=Infinity,clockSamples=0;
 const active=typeof document!=='undefined';
 const directReply={enabled:__GG_DIRECT_REPLY__,directWins:0,webChannelWins:0,localWins:0,
  directLateOrUnmatched:0,webChannelLateOrUnmatched:0,localLateOrUnmatched:0};
 function arrival(path,accepted){if(!directReply.enabled)return;
  const source=path==='direct'?'direct':path==='webChannel'?'webChannel':'local';
  directReply[source+(accepted?'Wins':'LateOrUnmatched')]++;}
 function begin(kind){if(!active)return null;pending++;return {kind,epoch,began:performance.now(),done:false};}
 function add(trace,label,ms,signed=false){if(!trace||trace.epoch!==epoch||!Number.isFinite(ms)||!signed&&ms<0)return;
  const key=trace.kind+':'+label;let row=stages.get(key);
  if(!row){if(stages.size>=MAX_STAGES||!trace.kind.startsWith('primary-')&&stages.size>=MAX_STAGES-8){dropped++;return;}row={index:stages.size,count:0,stored:0,total:0,max:0};stages.set(key,row);}
  row.count++;row.total+=ms;row.max=Math.max(row.max,ms);
  if(row.stored<MAX_SAMPLES)values[row.index*MAX_SAMPLES+row.stored++]=ms;else dropped++;
 }
 function timed(trace,label,fn){const began=performance.now();try{return fn();}finally{add(trace,label,performance.now()-began);}}
 async function waited(trace,label,fn){const began=performance.now();try{return await fn();}finally{add(trace,label,performance.now()-began);}}
 function tag(trace,value){if(trace&&value&&typeof value==='object')requests.set(value,trace);return value;}
 function hostTiming(trace,value,sent,received){if(!trace||trace.epoch!==epoch||!value||
  !['slotEpochMs','completeEpochMs','slotToCompletionMs'].every(key=>Number.isFinite(value[key]))||
  value.slotToCompletionMs<0||value.completeEpochMs<value.slotEpochMs||received<sent)return;
  const to=value.slotEpochMs-(performance.timeOrigin+sent),from=performance.timeOrigin+received-value.completeEpochMs;
  // Epoch clocks are used only for a bounded offset interval. The exact
  // combined bridge residual below subtracts durations on their OWN clocks.
  // A1ms endpoint allowance covers epoch-clock precision/quantization.
  clockLower=Math.max(clockLower,-from-1);clockUpper=Math.min(clockUpper,to+1);clockSamples++;
  add(trace,'hostSlotToCompletionMs',value.slotToCompletionMs);
  add(trace,'bridgeCombinedResidualMs',received-sent-value.slotToCompletionMs,true);
  add(trace,'__toHostClockDeltaMs',to,true);add(trace,'__fromHostClockDeltaMs',from,true);
 }
 function finish(trace,error){if(!trace||trace.epoch!==epoch||trace.done)return;trace.done=true;pending--;completed++;if(error)errors++;
  add(trace,'laneWholeMs',performance.now()-trace.began);}
 function reset(){epoch++;pending=completed=errors=dropped=0;clockLower=-Infinity;clockUpper=Infinity;clockSamples=0;stages.clear();values.fill(0);
  for(const key of Object.keys(directReply))if(key!=='enabled')directReply[key]=0;}
 function snapshot(){const summary={},clockValid=clockSamples>0&&clockLower<=clockUpper,offset=clockValid?(clockLower+clockUpper)/2:0;
  for(const [name,row]of stages){const outbound=name.endsWith(':__toHostClockDeltaMs'),inbound=name.endsWith(':__fromHostClockDeltaMs');
  if((outbound||inbound)&&!clockValid)continue;
  const shift=outbound?-offset:inbound?offset:0,sorted=Array.from(values.subarray(row.index*MAX_SAMPLES,row.index*MAX_SAMPLES+row.stored),value=>value+shift).sort((a,b)=>a-b),
   label=outbound?name.replace(':__toHostClockDeltaMs',':bridgeToHostEstimateMs'):inbound?name.replace(':__fromHostClockDeltaMs',':bridgeToMainEstimateMs'):name;
  summary[label]={count:row.count,samples:row.stored,totalMs:row.total+shift*row.count,medianMs:sorted[Math.floor(sorted.length*.5)]??null,
   p95Ms:sorted[Math.min(sorted.length-1,Math.floor(sorted.length*.95))]??null,maxMs:row.max+shift,
   ...((outbound||inbound)?{estimated:true,clockOffsetUncertaintyMs:(clockUpper-clockLower)/2}:{})};}
  const report={enabled:active,completed,errors,pending,dropped,sampleCapacityBytes:values.byteLength+8192,
   mainSampleCapacityBytes:values.byteLength,hostSampleCapacityBytes:8192,reservedPrimaryStages:8,stages:summary,
   directReply:{...directReply,scope:'Test-only completion race through the same private nativeFinished pending map. First pending arrival wins; later, cancelled or unknown arrivals are counted together. No identifiers or payloads retained.'},
   transportClock:{samples:clockSamples,consistent:clockValid,offsetIntervalWidthMs:clockValid?clockUpper-clockLower:null,
    scope:'Combined residual uses JS roundtrip minus Python monotonic slot-to-completion duration. One-way estimates use the intersection of nonnegative one-way epoch-clock offset bounds with1ms endpoint allowance; their reported uncertainty is not assumed symmetric latency. Negative residuals/estimates remain visible.'},
   scope:'Test-only Main lexical timers in current Workbench/Client/native adapter/transport; original Core/codec/register ownership and all checks unchanged. Nested stages overlap; waits are wall time, not physical CPU. At most112 Main plus16 Host stages and first64 samples per stage; drop counters report later samples. Combined numeric sample reservoir64KiB, plus bounded timing metadata/weak identity maps. No source, model, rows, pages, authority identifiers or decoded tensors retained.'};
  if(new TextEncoder().encode(JSON.stringify(report)).length>65536)throw Error('CADENCE_MAIN_PROFILE_SUMMARY_BUDGET');return report;
 }
 return {begin,add,timed,waited,finish,reset,snapshot,packets,handles,requests,tag,hostTiming,arrival};
})();
"""
    prelude=prelude.replace('__GG_DIRECT_REPLY__','true' if direct_reply else 'false')
    def replace(name,before,after):
        source=captured[name]
        assert source.count(before)==1,('CADENCE_MAIN_PROFILE_ANCHOR',name,before[:100])
        captured[name]=source.replace(before,after,1)
    client=names[1];native=names[2];wb=names[0];transport=names[3]
    replace(client,"function start(kind,source,data,opts={}){\n        if(job||!available())return null;",
        "function start(kind,source,data,opts={}){\n        if(job||!available())return null;const __ggPreflightBegan=performance.now();")
    replace(client,"const desiredMode=nativeAvailable()&&supportsNativeCausalRequest(kind,source,options,data)?'native':'worker';",
        "const __ggTrace=__ggMP.begin(kind);__ggMP.add(__ggTrace,'preflightMs',performance.now()-__ggPreflightBegan);\n        const desiredMode=nativeAvailable()&&supportsNativeCausalRequest(kind,source,options,data)?'native':'worker';")
    replace(client,"sameSnapshot(residentSource,source)","__ggMP.timed(__ggTrace,'sourceCompareMs',()=>sameSnapshot(residentSource,source))")
    replace(client,"payload=structuredClone({model:reuse?null:source,data,options});",
        "payload=__ggMP.timed(__ggTrace,'requestCaptureMs',()=>structuredClone({model:reuse?null:source,data,options}));")
    replace(client,"nativeMode:desiredMode==='native',executionStarted:false,deadline:",
        "__ggTrace,nativeMode:desiredMode==='native',executionStarted:false,deadline:")
    replace(client,"current.timer=setTimer(()=>finish(current,causalError('GEOMETRIC_CAUSAL_WORKER_TIMEOUT',!executionStarted(current))),",
        "__ggMP.handles.set(handle,__ggTrace);\n        current.timer=setTimer(()=>finish(current,causalError('GEOMETRIC_CAUSAL_WORKER_TIMEOUT',!executionStarted(current))),")
    replace(client,"(async()=>{try{\n            await task.yield();guard(current);\n            if(resident){",
        "(async()=>{try{\n            await __ggMP.waited(__ggTrace,'initialTaskWaitMs',()=>task.yield());guard(current);\n            if(resident){")
    replace(client,"const fresh=await C.createOwnedCausalExecutionAsync(current.source,{shouldCancel:()=>{guard(current);return false;}});",
        "const fresh=await __ggMP.waited(__ggTrace,'sourceFactoryMs',()=>C.createOwnedCausalExecutionAsync(current.source,{shouldCancel:()=>{guard(current);return false;}}));")
    replace(client,"current.source=C.snapshotOwnedExecution(fresh);",
        "current.source=__ggMP.timed(__ggTrace,'sourceExportMs',()=>C.snapshotOwnedExecution(fresh));")
    replace(client,"}else if(!reuse)current.source=await C.cloneModelAsync(current.source,{shouldCancel:()=>{guard(current);return false;}});",
        "}else if(!reuse)current.source=await __ggMP.waited(__ggTrace,'sourceCloneMs',()=>C.cloneModelAsync(current.source,{shouldCancel:()=>{guard(current);return false;}}));")
    replace(client,"try{guard(current);worker.postMessage(current.packet);current.packet=null;current.posted=true;}",
        "try{guard(current);current.__ggPostedAt=performance.now();__ggMP.packets.set(current.packet,current.__ggTrace);__ggMP.timed(current.__ggTrace,'postMs',()=>worker.postMessage(current.packet));current.packet=null;current.posted=true;}")
    replace(client,"if(!live(current)||current.terminal)return;current.terminal=true;",
        "if(!live(current)||current.terminal)return;current.terminal=true;current.__ggTerminalBegan=performance.now();__ggMP.add(current.__ggTrace,'postToIngressMs',current.__ggTerminalBegan-current.__ggPostedAt);const __ggResponseBegan=performance.now();")
    replace(client,"current.workerResources=structuredClone(causalResources(result.workerResources,current.residentMode));",
        "current.workerResources=structuredClone(causalResources(result.workerResources,current.residentMode));__ggMP.add(current.__ggTrace,'responseCaptureMs',performance.now()-__ggResponseBegan);")
    replace(client,"?await C.admitOwnedSnapshotAsync(current.admissionOwner,result.model,admissionOptions)",
        "?await __ggMP.waited(current.__ggTrace,'parentAdmissionMs',()=>C.admitOwnedSnapshotAsync(current.admissionOwner,result.model,admissionOptions))")
    replace(client,":await C.admitModelAsync(result.model,{shouldCancel:admissionOptions.shouldCancel});guard(current);",
        ":await __ggMP.waited(current.__ggTrace,'parentAdmissionMs',()=>C.admitModelAsync(result.model,{shouldCancel:admissionOptions.shouldCancel}));guard(current);")
    replace(client,"current.admittedProof={model:structuredClone(admitted.model),description:structuredClone(admitted.description)};",
        "current.admittedProof=__ggMP.timed(current.__ggTrace,'proofCaptureMs',()=>({model:structuredClone(admitted.model),description:structuredClone(admitted.description)}));")
    replace(client,"if(job!==current||current.done)return;current.executionStarted=executionStarted(current);job=null;current.done=true;",
        "if(job!==current||current.done)return;if(current.__ggTerminalBegan!==undefined)__ggMP.add(current.__ggTrace,'terminalWallMs',performance.now()-current.__ggTerminalBegan);__ggMP.finish(current.__ggTrace,error);current.executionStarted=executionStarted(current);job=null;current.done=true;")
    replace(client,"current.geometrySequence=data.seq;packetBytes(data);const resources=causalResources(data.workerResources,current.residentMode),event=causalGeometry(data.event,current);",
        "const __ggGeometryBegan=performance.now();current.geometrySequence=data.seq;packetBytes(data);const resources=causalResources(data.workerResources,current.residentMode),event=causalGeometry(data.event,current);__ggMP.add(current.__ggTrace,'geometryGuardMs',performance.now()-__ggGeometryBegan);")
    replace(client,"if(wanted)current.onGeometryPhase?.({...event,workerResources:resources,verificationScope:'Worker-observed register snapshot; source pose/type/range checked on Main.'});",
        "if(wanted)__ggMP.timed(current.__ggTrace,'geometryCallbackMs',()=>current.onGeometryPhase?.({...event,workerResources:resources,verificationScope:'Worker-observed register snapshot; source pose/type/range checked on Main.'}));")
    replace(native,"const captured=structuredClone(packet);executionStarted=false;pending=captured;",
        "const __ggTrace=__ggMP.packets.get(packet),captured=__ggMP.timed(__ggTrace,'adapterPacketCaptureMs',()=>structuredClone(packet));__ggMP.packets.set(captured,__ggTrace);executionStarted=false;pending=captured;")
    replace(native,"async function execute(packet){","async function execute(packet){const __ggTrace=__ggMP.packets.get(packet);")
    replace(native,"const packed=await packModel(packet.model,{shouldCancel:()=>stopped||pending!==packet});",
        "const packed=await __ggMP.waited(__ggTrace,'seedPackMs',()=>packModel(packet.model,{shouldCancel:()=>stopped||pending!==packet}));")
    replace(native,"seedPayload={model:await encodeCausalWireAsync(packet.model,{shouldCancel:()=>stopped||pending!==packet})};",
        "seedPayload={model:await __ggMP.waited(__ggTrace,'seedWireEncodeMs',()=>encodeCausalWireAsync(packet.model,{shouldCancel:()=>stopped||pending!==packet}))};")
    replace(native,"const seeded=await request('seed',seed);",
        "const seeded=await __ggMP.waited(__ggTrace,'seedTransportMs',()=>request('seed',__ggMP.tag(__ggTrace,seed)));")
    replace(native,"response=decodeCausalWire(await request('run',{resident:packet.resident,kind:packet.kind,\n                data:encodeCausalWire(fused?packet.data:ordinaryData),options:packet.options,observe:packet.observe,\n                ...(fused&&rejectedCandidateAvailable&&['causal-train','causal-grow-train'].includes(packet.kind)?{omitRejectedCandidate:true}:{})}));",
        "__ggWire=await __ggMP.waited(__ggTrace,'runTransportMs',()=>request('run',__ggMP.tag(__ggTrace,{resident:packet.resident,kind:packet.kind,data:__ggMP.timed(__ggTrace,'requestWireEncodeMs',()=>encodeCausalWire(fused?packet.data:ordinaryData)),options:packet.options,observe:packet.observe,...(fused&&rejectedCandidateAvailable&&['causal-train','causal-grow-train'].includes(packet.kind)?{omitRejectedCandidate:true}:{})}))),response=__ggMP.timed(__ggTrace,'responseWireDecodeMs',()=>decodeCausalWire(__ggWire));")
    replace(native,"const reply=await nativeTransport.request(op,{lane,...data});",
        "const reply=await nativeTransport.request(op,__ggMP.tag(__ggMP.requests.get(data),{lane,...data}));")
    replace(transport,"function nativeFinished(id,raw){const pending=nativeRequests.get(id);if(!pending)return;",
        ("function nativeFinished(id,raw,__ggDelivery='local'){const pending=nativeRequests.get(id);__ggMP.arrival(__ggDelivery,!!pending);if(!pending)return;const __ggReceived=performance.now();"
         if direct_reply else "function nativeFinished(id,raw){const pending=nativeRequests.get(id);if(!pending)return;const __ggReceived=performance.now();"))
    replace(transport,"try{pending.resolve(JSON.parse(raw));}catch{pending.resolve({status:'ERROR',error:'CAUSAL_NATIVE_REPLY_INVALID'});}}",
        "try{const __ggReply=__ggMP.timed(pending.__ggTrace,'signalJsonParseMs',()=>JSON.parse(raw));if(Object.hasOwn(__ggReply,'__ggTestHostTiming')){__ggMP.hostTiming(pending.__ggTrace,__ggReply.__ggTestHostTiming,pending.__ggSent,__ggReceived);delete __ggReply.__ggTestHostTiming;}__ggMP.add(pending.__ggTrace,'nativeRequestToSignalMs',__ggReceived-pending.__ggSent);__ggMP.timed(pending.__ggTrace,'signalResolveMs',()=>pending.resolve(__ggReply));}catch{pending.resolve({status:'ERROR',error:'CAUSAL_NATIVE_REPLY_INVALID'});}}")
    replace(transport,"nativeRequests.set(id,{resolve,timeout,lane:data.lane});",
        "const __ggTrace=__ggMP.requests.get(data),__ggSent=performance.now();nativeRequests.set(id,{resolve,timeout,lane:data.lane,__ggTrace,__ggSent});")
    replace(transport,"try{bridge.native('submit',JSON.stringify({id,op,data}),raw=>{",
        "try{bridge.native('submit',__ggMP.timed(__ggTrace,'submitJsonEncodeMs',()=>JSON.stringify({id,op,data})),raw=>{__ggMP.add(__ggTrace,'nativeSubmitAckMs',performance.now()-__ggSent);")
    if direct_reply:
        replace(transport,"    const checkpointNotices=new Set(),checkpointWaiters=new Map();",r"""
    let __ggDirectLive=true;
    const __ggDirectReply=(id,raw)=>{if(__ggDirectLive)nativeFinished(id,raw,'direct');};
    const __ggRetireDirect=()=>{__ggDirectLive=false;
        if(Object.getOwnPropertyDescriptor(window,'__ggNativeDirectReply')?.value===__ggDirectReply)delete window.__ggNativeDirectReply;
        window.removeEventListener('pagehide',__ggRetireDirect);};
    Object.defineProperty(__ggDirectReply,'retire',{value:__ggRetireDirect});
    Object.defineProperty(window,'__ggNativeDirectReply',{value:__ggDirectReply,configurable:true});
    window.addEventListener('pagehide',__ggRetireDirect,{once:true});
    const checkpointNotices=new Set(),checkpointWaiters=new Map();""")
        replace(transport,"bridge.nativeFinished.connect(nativeFinished);",
            "bridge.nativeFinished.connect((id,raw)=>nativeFinished(id,raw,'webChannel'));")
    replace(native,"model=structuredClone(seedModel);model.language=structuredClone(delta.language);",
        "const __ggCandidateBegan=performance.now();model=structuredClone(seedModel);model.language=structuredClone(delta.language);")
    replace(native,"model.tensor.memory.pages=[...pages.values()].sort((a,b)=>a.index-b.index);",
        "model.tensor.memory.pages=[...pages.values()].sort((a,b)=>a.index-b.index);__ggMP.add(__ggTrace,'candidatePatchMs',performance.now()-__ggCandidateBegan);")
    replace(native,"const event=Object.hasOwn(preview,'scene')?preview:{...preview,scene:structuredClone(seedModel.scene)};",
        "const event=Object.hasOwn(preview,'scene')?preview:{...preview,scene:__ggMP.timed(__ggTrace,'previewSceneCaptureMs',()=>structuredClone(seedModel.scene))};")
    replace(native,"emit({schema:SCHEMA,kind:'geometry',id:packet.id,seq:1,event,workerResources:{...workerResources,candidateArrayBytes:0,\n                registerBytes:resources.registerBytes,registerCacheBytes:resources.registerCacheBytes}});",
        "__ggMP.timed(__ggTrace,'geometryEmitMs',()=>emit({schema:SCHEMA,kind:'geometry',id:packet.id,seq:1,event,workerResources:{...workerResources,candidateArrayBytes:0,\n                registerBytes:resources.registerBytes,registerCacheBytes:resources.registerCacheBytes}}));")
    replace(native,"emit({schema:SCHEMA,kind:'result',id:packet.id,resident:{...resident},result:{...response.result,\n            ...(packet.kind==='causal-score'?{}:{model}),workerResources}});",
        "__ggMP.timed(__ggTrace,'resultEmitMs',()=>emit({schema:SCHEMA,kind:'result',id:packet.id,resident:{...resident},result:{...response.result,\n            ...(packet.kind==='causal-score'?{}:{model}),workerResources}}));")
    replace(wb,"const description=result.model?job.admittedDescriptionFor?.(result.model):null;",
        "const description=result.model?__ggMP.timed(__ggMP.handles.get(job),'consumeProofMs',()=>job.admittedDescriptionFor?.(result.model)):null;")
    replace(wb,"causalJobs.delete(job);ownedJobs?.delete(job);if(token===generation)show();}",
        "causalJobs.delete(job);ownedJobs?.delete(job);if(token===generation)__ggMP.timed(__ggMP.handles.get(job),'workbenchShowMs',()=>show());}")
    replace(client,"function boundCandidate(model,current,width,{includeObservation=false,description,bindOnly=false}={}){",
        "function boundCandidate(model,current,width,{includeObservation=false,description,bindOnly=false}={}){const __ggBoundTrace=__ggMP.begin(includeObservation?'primary-preview':'primary-binding');try{")
    replace(client,"return {model,observed:bindOnly?null:description??(includeObservation?C.describe(observedModel,{includeObservation:true}):C.describe(model))};\n}",
        "return {model,observed:bindOnly?null:description??__ggMP.timed(__ggBoundTrace,'describeMs',()=>includeObservation?C.describe(observedModel,{includeObservation:true}):C.describe(model))};\n}finally{__ggMP.finish(__ggBoundTrace);}}")
    replace(client,"current.callbacks.onGeometryPhase?.({...event,admittedObservation:admitted.observed.observation});",
        "const __ggDeliveryTrace=__ggMP.begin('primary-preview-callback');try{__ggMP.timed(__ggDeliveryTrace,'deliveryMs',()=>current.callbacks.onGeometryPhase?.({...event,admittedObservation:admitted.observed.observation}));}finally{__ggMP.finish(__ggDeliveryTrace);}")
    # Keep every dependency, dynamic codec import and Worker URL on its
    # original module identity even after these responses are redirected.
    expression=re.compile(r"\b(from\s+|import\s*\(\s*|new\s+URL\s*\(\s*)(['\"])(\.{1,2}/[^'\"]+)\2")
    for name in names:
        captured[name]=prelude+expression.sub(lambda match:match.group(1)+json.dumps((engine/match.group(3)).resolve().as_uri()),captured[name])
    total=sum(len(source.encode('utf-8')) for source in captured.values())
    assert total<=1024*1024,'CADENCE_MAIN_PROFILE_SOURCE_BUDGET'
    return captured


def _causal_primary_cadence_source(*,withhold_primary=False,shared_131_reference=False):
    """One owned Workbench shadow; original Core and all authorities stay put."""
    import re
    engine=PROJECT/'qml/components/engine'
    source=(engine/'RelationCloudGeometricWorkbench.js').read_text(encoding='utf-8')
    original_bytes=len(source.encode('utf-8'))
    prelude=r"""
const __ggPC=globalThis.__ggPrimaryCadenceProbe??=(()=>{
 const records=new Float64Array(1024*4),spans=new Float64Array(64*12),kinds=['geometric-knowledge-train','geometric-knowledge-growth',
  'geometric-knowledge-reassess','geometric-knowledge-capacity','geometric-train','geometric-growth'];
 let live=false,epoch=0,recordCount=0,recordTotal=0,recordDrops=0,spanCount=0,spanTotal=0,spanDrops=0,open=0,started=0;
 const count=(value,key)=>Number.isFinite(value?.[key])?value[key]:0;
 function reset(){epoch++;live=true;recordCount=recordTotal=recordDrops=spanCount=spanTotal=spanDrops=open=0;started=performance.now();}
 function record(event){if(!live)return;const kind=kinds.indexOf(event.kind);if(kind<0)return;recordTotal++;
  if(recordCount>=1024){recordDrops++;return;}const at=recordCount++*4;
  records.set([performance.now(),event.cpuMs??0,event.units??0,kind],at);}
 function begin(report,hidden){if(!live)return null;open++;return {epoch,began:performance.now(),passes:count(report,'passes'),
  updates:count(report,'attemptedUpdates'),accepted:count(report,'acceptedPasses'),core:count(report,'cpuMs'),hidden};}
 function end(trace,report){if(!trace||trace.epoch!==epoch||!live)return;open--;spanTotal++;
  if(spanCount>=64){spanDrops++;return;}spans.set([trace.began,performance.now(),count(report,'passes')-trace.passes,
   count(report,'attemptedUpdates')-trace.updates,count(report,'acceptedPasses')-trace.accepted,count(report,'cpuMs')-trace.core,
   count(report,'lastTrialMs'),trace.hidden,count(report,'hidden'),['CANCELLED','COMMAND','PAUSED'].includes(report?.stopReason)?1:0,
   count(report,'sharedLanguageGuardMs'),count(report,'numericalMs')],spanCount++*12);}
 function snapshot(){live=false;const rows=Array.from({length:recordCount},(_,i)=>Array.from(records.subarray(i*4,i*4+4))),
  jobs=rows.filter(row=>row[3]<4),primary=Array.from({length:spanCount},(_,i)=>Array.from(spans.subarray(i*12,i*12+12))),
  stats=values=>{const sorted=[...values].sort((a,b)=>a-b);return {count:sorted.length,median:sorted[Math.floor(sorted.length*.5)]??null,
   p95:sorted[Math.min(sorted.length-1,Math.floor(sorted.length*.95))]??null,max:sorted.at(-1)??null};},
  gaps=jobs.slice(1).map((row,i)=>({beginMs:jobs[i][0]-started,endMs:row[0]-started,ms:row[0]-jobs[i][0],
   nextWholeMs:row[1],outsideTrialMs:Math.max(0,row[0]-jobs[i][0]-row[1]),
   primaryOverlapMs:primary.reduce((sum,span)=>sum+Math.max(0,Math.min(row[0],span[1])-Math.max(jobs[i][0],span[0])),0)}));
 return {enabled:true,windowMs:performance.now()-started,sampleCapacityBytes:records.byteLength+spans.byteLength,
  completionCount:recordTotal,storedCompletions:recordCount,droppedCompletions:recordDrops,primaryCount:spanTotal,
  completionKinds:Object.fromEntries(kinds.map((kind,index)=>[kind,rows.filter(row=>row[3]===index).length])),
  droppedPrimarySpans:spanDrops,openPrimarySpans:open,causalCompletions:jobs.length,
  causalCompletionsDuringPrimary:jobs.filter(job=>primary.some(span=>job[0]>span[0]&&job[0]<span[1])).length,
  causalWholeMs:stats(jobs.map(row=>row[1])),causalCompletionGapMs:stats(gaps.map(row=>row.ms)),
  causalGapsWithPrimaryMs:stats(gaps.filter(row=>row.primaryOverlapMs>0).map(row=>row.ms)),
  causalGapsWithoutPrimaryMs:stats(gaps.filter(row=>row.primaryOverlapMs===0).map(row=>row.ms)),
  primaryBoundaryMs:stats(primary.map(row=>row[1]-row[0])),primaryCoreElapsedMs:stats(primary.map(row=>row[5])),
  primaryNumericRoundTripMs:stats(primary.map(row=>row[6])),
  primarySpans:primary.map(row=>({beginMs:row[0]-started,endMs:row[1]-started,wallMs:row[1]-row[0],passes:row[2],updates:row[3],accepted:row[4],
   coreElapsedMs:row[5],numericRoundTripMs:row[6],hiddenBefore:row[7],hiddenAfter:row[8],interrupted:!!row[9],
   sharedLanguageGuardMs:row[10],numericalMs:row[11],
   causalCompletionsDuring:jobs.filter(job=>job[0]>row[0]&&job[0]<row[1]).length})),
  largestCausalGaps:[...gaps].sort((a,b)=>b.ms-a.ms).slice(0,8),
  lastCompletions:rows.slice(-16).map(row=>({atMs:row[0]-started,kind:kinds[row[3]],reportedElapsedMs:row[1],updates:row[2]})),
  scope:'Test-only original Workbench operation-hook arrival timestamps and primary computation/deferred-finalization lifetime spans on performance.now. Completion gaps are not rAF sampled. Causal reported elapsed is the completed controller pass including validation/adoption; primary coreElapsedMs is existing Core elapsed (includes awaits), not physical CPU utilization. Primary spans include preparation, numerical work, parent admission, checkpoint ACK and cleanup; an open/censored span is counted separately. First1024 completions and64 spans only; drops are explicit. Both comparison arms use identical observers. No model, source rows or decoded weights retained.'};}
 return {reset,record,begin,end,snapshot};
})();
function __ggPCRecord(hooks,event){__ggPC.record(event);return hooks.recordOperation?.(event);}
"""
    replacements=[
        ("hooks.recordOperation?.({kind:growthTrial?'geometric-growth':'geometric-train'",
         "__ggPCRecord(hooks,{kind:growthTrial?'geometric-growth':'geometric-train'"),
        ("hooks.recordOperation?.({kind:result.trialKind,cpuMs:currentService.lastTrialMs,",
         "__ggPCRecord(hooks,{kind:result.trialKind,cpuMs:currentService.lastTrialMs,"),
        ("                work.promise=runPrimaryService({steps:Math.min(8,options.steps??8),maxPasses:1},work);",
         "                const __ggPrimarySpan=__ggPC.begin(currentService.primary,model.hidden);\n"
         "                work.promise=runPrimaryService({steps:Math.min(8,options.steps??8),maxPasses:1},work);\n"
         "                work.promise=work.promise.finally(()=>__ggPC.end(__ggPrimarySpan,currentService.primary));")]
    if withhold_primary:
        replacements.append(("if(!primaryWork&&primaryCadence>=8&&!stopped()&&!commandWaiting()&&clock()<deadline){",
                             "if(false&&!primaryWork&&primaryCadence>=8&&!stopped()&&!commandWaiting()&&clock()<deadline){"))
    for before,after in replacements:
        assert source.count(before)==1,('CADENCE_PRIMARY_ANCHOR',before[:100])
        source=source.replace(before,after,1)
    expression=re.compile(r"\b(from\s+|import\s*\(\s*|new\s+URL\s*\(\s*)(['\"])(\.{1,2}/[^'\"]+)\2")
    modules={}
    if shared_131_reference:
        # Owned test shadow of the two131 scheduling choices. Keep all actual
        # Core/quality/ACK work; move the guard back behind the writer barrier
        # and restore the old conservative native-capacity routing only here.
        anchors=[('if(maintenance&&trialSource.sharedFeatures&&model===trialSource',
                  'if(false&&maintenance&&trialSource.sharedFeatures&&model===trialSource'),
                 ('await scoreSharedPrimary(source,primaryGuardData.validation,opts)',
                  'await G.evaluateAsync(source,primaryGuardData.validation,opts)'),
                 ('await scoreSharedPrimary(result.model,primaryGuardData.validation,{...opts,budgetMs:budget()})',
                  'await G.evaluateAsync(result.model,primaryGuardData.validation,{...opts,budgetMs:budget()})')]
        for before,after in anchors:
            assert source.count(before)==1,('CADENCE_SHARED_REFERENCE_ANCHOR',before)
            source=source.replace(before,after,1)
        client=(engine/'RelationCloudNativeClient.js').read_text(encoding='utf-8')
        first=client.index('        span=(T,A,scoring)=>{');last=client.index("    need(['mean','domain-minnorm']",first)
        client=client[:first]+'''        span=(T,A,scoring)=>{
            const forward=2*T*D+T+516*A+L*(12*T*D+3*T*F+2*T+H*T*T),
                backward=scoring?0:A*D+T*D+L*(T*F+11*T*D)+N;
            return 2*(forward+backward);
        };
'''+client[last:]
        assert client.count('balanceWords=2*Math.max(groups*groups,groups,N)')==1
        client=client.replace('balanceWords=2*Math.max(groups*groups,groups,N)',
                              'balanceWords=4*groups*groups+4*groups+4*N',1)
        assert client.count('width:64,layers:5,ffn:256')==1
        client=client.replace('width:64,layers:5,ffn:256','width:64,layers:4,ffn:256',1)
        modules['RelationCloudNativeClient.js']=expression.sub(lambda match:match.group(1)+json.dumps((engine/match.group(3)).resolve().as_uri()),client)
    source=prelude+expression.sub(lambda match:match.group(1)+json.dumps((engine/match.group(3)).resolve().as_uri()),source)
    assert len(source.encode('utf-8'))<=512*1024,'CADENCE_PRIMARY_SOURCE_BUDGET'
    return {'RelationCloudGeometricWorkbench.js':source,**modules},original_bytes


class RelationCloudUiTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Installed Node required')
    def test_primary_cadence_shadow_keeps_source_identity_and_bounds_exact_completion_samples(self):
        current,original_bytes=_causal_primary_cadence_source()
        reference,reference_bytes=_causal_primary_cadence_source(withhold_primary=True)
        name='RelationCloudGeometricWorkbench.js'
        self.assertEqual(original_bytes,reference_bytes)
        self.assertEqual(reference[name],current[name].replace(
            'if(!primaryWork&&primaryCadence>=8&&!stopped()&&!commandWaiting()&&clock()<deadline){',
            'if(false&&!primaryWork&&primaryCadence>=8&&!stopped()&&!commandWaiting()&&clock()<deadline){',1))
        self.assertEqual(set(current),{name})
        self.assertIn((PROJECT/'qml/components/engine/RelationCloudGeometricComputer.js').as_uri(),current[name])
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            target=scratch.path/name
            target.write_text(current[name]+'\nexport {__ggPCRecord,__ggPC};\n',encoding='utf-8')
            script=r"""
import assert from 'node:assert/strict';
const {__ggPCRecord:record,__ggPC:probe}=await import(__SHADOW__);let called=0;
const hooks={recordOperation:event=>{called++;return event.units;}};
probe.reset();let span=probe.begin(null,97);await new Promise(resolve=>setImmediate(resolve));
assert.equal(record(hooks,{kind:'geometric-knowledge-train',cpuMs:5,units:1}),1);
probe.end(span,{passes:1,attemptedUpdates:8,acceptedPasses:0,cpuMs:3,lastTrialMs:4,hidden:97});
for(let i=0;i<1030;i++)record(hooks,{kind:'geometric-knowledge-growth',cpuMs:6,units:2});
for(let i=0;i<70;i++){span=probe.begin({passes:1,attemptedUpdates:8,acceptedPasses:0,cpuMs:3},97);
 probe.end(span,{passes:2,attemptedUpdates:16,acceptedPasses:1,cpuMs:6,lastTrialMs:4,hidden:98});}
const result=probe.snapshot();assert.equal(called,1031);assert.equal(result.completionCount,1031);assert.equal(result.storedCompletions,1024);
assert.equal(result.droppedCompletions,7);assert.equal(result.primaryCount,71);assert.equal(result.droppedPrimarySpans,7);
assert.equal(result.primarySpans.length,64);assert.equal(result.primarySpans[0].hiddenBefore,97);assert.equal(result.primarySpans[0].updates,8);
assert.equal(result.causalCompletionsDuringPrimary,1);assert.equal(result.primarySpans[0].causalCompletionsDuring,1);
assert.equal(result.openPrimarySpans,0);assert.equal(result.causalCompletionGapMs.count,1023);assert.ok(result.sampleCapacityBytes<=65536);
assert.ok(result.lastCompletions.length<=16);assert.ok(result.largestCausalGaps.length<=8);
const before=called;record(hooks,{kind:'geometric-train',cpuMs:3,units:8});assert.equal(called,before+1);
probe.reset();span=probe.begin(null,97);const censored=probe.snapshot();assert.equal(censored.openPrimarySpans,1);
probe.end(span,{passes:1});assert.equal(censored.primaryCount,0);
assert.ok(JSON.stringify(result).length<65536);
""".replace('__SHADOW__',json.dumps(target.as_uri()))
            result=subprocess.run([shutil.which('node'),'--input-type=module','-e',script],cwd=PROJECT,
                capture_output=True,text=True,encoding='utf-8',timeout=15)
            self.assertEqual(result.returncode,0,result.stderr[-3000:])
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    @unittest.skipUnless(shutil.which('node'),'Installed Node required')
    def test_main_profile_shadow_modules_keep_real_native_admission_and_bounded_timing_only(self):
        from tests import test_game_engine_cloud_causal_native_client as native_fixture
        sources=_causal_main_profile_sources()
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            paths={name:scratch.path/name for name in sources}
            originals={name:(PROJECT/'qml/components/engine'/name).as_uri() for name in sources}
            # Node lacks the Qt request interceptor. These two substitutions
            # implement exactly its module route; ORIGINAL Core is untouched.
            for name,source in sources.items():
                for dependency in ('RelationCloudValidationClient.js','RelationCloudNativeClient.js'):
                    source=source.replace(json.dumps(originals[dependency]),json.dumps(paths[dependency].as_uri()))
                paths[name].write_text(source,encoding='utf-8')
            body=r"""
globalThis.document={};
const {createCausalComputeLane:profiledLane}=await import(__CLIENT__),
 machine=await source(),initial=C.cloneModel(machine),f=nativeFixture(),events=[],
 lane=profiledLane({resident:true,nativeTransport:f.transport}),
 expected=await C.trainCausalKnowledgeAsync(machine,rows,{...options,validationExamples:rows});
try{
 __ggCausalMainProfile.reset();const job=lane.start('causal-train',machine,data(),{...options,onGeometryPhase:event=>events.push(event)}),
  actual=await job.promise;
 assert.deepEqual(stripTime(actual),stripTime(expected));assert.deepEqual(machine,initial);
 assert.ok(job.admittedDescriptionFor(actual.model));assert.ok(events.length);
 const report=__ggCausalMainProfile.snapshot();assert.equal(report.completed,1);assert.equal(report.errors,0);assert.equal(report.pending,0);
 assert.equal(report.sampleCapacityBytes,65536);assert.ok(new TextEncoder().encode(JSON.stringify(report)).length<=65536);
 for(const name of ['parentAdmissionMs','responseWireDecodeMs','candidatePatchMs','geometryCallbackMs','laneWholeMs'])
  assert.ok(report.stages['causal-train:'+name]?.count>0,name);
 assert.ok(!JSON.stringify(report).includes('localPositions'));assert.ok(!JSON.stringify(report).includes('knowledgeAnchors'));
 const text=await(await import('node:fs/promises')).readFile(__TRANSPORT__,'utf8'),
  header=text.slice(text.indexOf('    const nativeRequests='),text.indexOf('    const checkpointNotices=')),
  transportBody=text.slice(text.indexOf('        const nativeTransport='),text.indexOf('        workbench=')),
  make=new Function('bridge','setTimeout','clearTimeout','__ggMP',header+transportBody+';return {transport:nativeTransport,deliver:nativeFinished};');
 assert.ok(header&&transportBody.startsWith('        const nativeTransport='));
 const trace=__ggCausalMainProfile.begin('transport-proof'),request=__ggCausalMainProfile.tag(trace,{lane:'owned:timing'}),timers=new Map();let sequence=0,api;
 const bridge={nativeFinished:{connect(){}},native(action,payload,callback){const p=JSON.parse(payload),at=performance.timeOrigin+performance.now();
  assert.equal(action,'submit');callback(JSON.stringify({status:'PENDING'}));
  api.deliver(p.id,JSON.stringify({status:'PASS',result:{exact:true},__ggTestHostTiming:{slotEpochMs:at,completeEpochMs:at,slotToCompletionMs:0}}));}};
 api=make(bridge,(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},id=>timers.delete(id),__ggCausalMainProfile);
 assert.deepEqual(await api.transport.request('run',request),{status:'PASS',result:{exact:true}},'Timing sidecar must be stripped before real protocol admission');
 assert.equal(timers.size,0);__ggCausalMainProfile.finish(trace);
 const timed=__ggCausalMainProfile.snapshot();assert.equal(timed.transportClock.consistent,true);
 for(const name of ['submitJsonEncodeMs','nativeSubmitAckMs','signalJsonParseMs','signalResolveMs','nativeRequestToSignalMs',
  'hostSlotToCompletionMs','bridgeCombinedResidualMs','bridgeToHostEstimateMs','bridgeToMainEstimateMs'])assert.ok(timed.stages['transport-proof:'+name]?.count>0,name);
 assert.equal(timed.mainSampleCapacityBytes+timed.hostSampleCapacityBytes,65536);
 assert.ok(!JSON.stringify(timed).includes('owned:timing'));
 __ggCausalMainProfile.reset();const calibration=__ggCausalMainProfile.begin('calibration');
 for(let index=0;index<70;index++)__ggCausalMainProfile.hostTiming(calibration,{slotEpochMs:performance.timeOrigin+110,
  completeEpochMs:performance.timeOrigin+120,slotToCompletionMs:10},100,130);
 const calibrated=__ggCausalMainProfile.snapshot();assert.equal(calibrated.transportClock.offsetIntervalWidthMs,22);
 assert.equal(calibrated.stages['calibration:bridgeCombinedResidualMs'].medianMs,20);
 assert.equal(calibrated.stages['calibration:bridgeToHostEstimateMs'].medianMs,10);
 assert.equal(calibrated.stages['calibration:bridgeToMainEstimateMs'].medianMs,10);assert.ok(calibrated.dropped>0);
}finally{lane.dispose();f.close();delete globalThis.document;delete globalThis.__ggCausalMainProfile;}
""".replace('__CLIENT__',json.dumps(paths['RelationCloudValidationClient.js'].as_uri())).replace('__TRANSPORT__',json.dumps(str(paths['RelationCloud.js'])))
            native_fixture.RelationCloudCausalNativeClientTests.run_js(self,body)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        profile=_CausalTransportProfile()
        profile.emitted('private-owned-timing','causal-train');profile.qml('private-owned-timing')
        for index in range(70):profile.add('causal-train:hostTimingEnvelopeEncodeMs',index)
        summary=profile.snapshot()
        self.assertEqual(len(profile.values)*profile.values.itemsize,8192)
        self.assertEqual(summary['pending'],0)
        self.assertEqual(summary['stages']['causal-train:hostTimingEnvelopeEncodeMs']['samples'],64)
        self.assertEqual(summary['dropped'],6)
        self.assertNotIn('private-owned-timing',json.dumps(summary))

    @unittest.skipUnless(shutil.which('node'),'Installed Node required')
    def test_main_profile_direct_reply_race_uses_original_pending_map_once_and_retires(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            paths=[]
            for enabled in (False,True):
                path=scratch.path/('direct-on.js' if enabled else 'direct-off.js')
                path.write_text(_causal_main_profile_sources(direct_reply=enabled)['RelationCloud.js'],encoding='utf-8')
                paths.append(str(path))
            source=r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
globalThis.document={};
for(const [enabled,file]of __PATHS__.map((file,index)=>[!!index,file])){
 delete globalThis.__ggCausalMainProfile;
 const text=readFileSync(file,'utf8'),prelude=text.slice(0,text.indexOf('/* Offline embedded LOGIKLABB view.')),
  profile=new Function(prelude+';return __ggMP;')(),
  header=text.slice(text.indexOf('    const nativeRequests='),text.indexOf('    const checkpointNotices=')),
  transport=text.slice(text.indexOf('        const nativeTransport='),text.indexOf('        workbench=')),
  make=new Function('bridge','setTimeout','clearTimeout','__ggMP','window',header+transport+';return {transport:nativeTransport,deliver:nativeFinished};'),
  callbacks=new Map(),window={addEventListener:(name,fn)=>callbacks.set(name,fn),removeEventListener:name=>callbacks.delete(name)},
  calls=[],timers=new Map();let sequence=0,resolved=0;
 const bridge={nativeFinished:{connect(){}},native(action,payload,callback){const value=JSON.parse(payload);
  if(action==='submit'){calls.push(value);callback(JSON.stringify({status:'PENDING'}));}else callback(JSON.stringify({status:'PASS'}));}},
  api=make(bridge,(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},id=>timers.delete(id),profile,window),
  trace=profile.begin('transport-race'),data=profile.tag(trace,{lane:'private-race-lane'}),
  request=()=>{const promise=api.transport.request('run',data).then(value=>{resolved++;return value;});return {promise,id:calls.at(-1).id};},
  raw=value=>JSON.stringify({status:'PASS',result:{value}});
 if(!enabled){
  assert.equal(Object.hasOwn(window,'__ggNativeDirectReply'),false);assert.equal(callbacks.size,0);
  const first=request();api.deliver(first.id,raw(1));api.deliver(first.id,raw(99));
  assert.deepEqual(await first.promise,{status:'PASS',result:{value:1}});assert.equal(resolved,1);
  assert.equal(profile.snapshot().directReply.enabled,false);assert.equal(timers.size,0);profile.finish(trace);continue;
 }
 assert.ok(text.includes("bridge.nativeFinished.connect((id,raw)=>nativeFinished(id,raw,'webChannel'))"));
 const descriptor=Object.getOwnPropertyDescriptor(window,'__ggNativeDirectReply'),direct=descriptor.value;
 assert.equal(descriptor.writable,false);assert.equal(descriptor.enumerable,false);assert.equal(descriptor.configurable,true);
 const first=request(),payload=raw('";globalThis.__injected=true;//\n\u2028ä');
 // The exact argument-encoding mechanism used by the QML observer treats
 // response contents as data, including quotes and source-like text.
 new Function('window','if(typeof window.__ggNativeDirectReply==="function")window.__ggNativeDirectReply('
  +JSON.stringify(first.id)+','+JSON.stringify(payload)+');')(window);
 api.deliver(first.id,raw(99),'webChannel');assert.deepEqual(await first.promise,JSON.parse(payload));assert.equal(globalThis.__injected,undefined);
 const second=request();api.deliver(second.id,raw(2),'webChannel');direct(second.id,raw(99));
 assert.deepEqual(await second.promise,{status:'PASS',result:{value:2}});
 const cancelled=request();api.transport.cancel(data.lane);assert.equal((await cancelled.promise).error,'GEOMETRIC_CANCELLED');direct(cancelled.id,raw(99));
 const next=request();assert.notEqual(next.id,cancelled.id);direct(cancelled.id,raw(99));direct(next.id,raw(4));api.deliver(next.id,raw(99),'webChannel');
 assert.deepEqual(await next.promise,{status:'PASS',result:{value:4}});
 const retiring=request();callbacks.get('pagehide')();assert.equal(Object.hasOwn(window,'__ggNativeDirectReply'),false);assert.equal(callbacks.size,0);
 direct(retiring.id,raw(99));api.deliver(retiring.id,raw(5),'webChannel');assert.deepEqual(await retiring.promise,{status:'PASS',result:{value:5}});
 assert.equal(resolved,5);assert.equal(timers.size,0);
 profile.finish(trace);const report=profile.snapshot(),race=report.directReply;
 assert.equal(race.enabled,true);assert.equal(race.directWins,2);assert.equal(race.webChannelWins,2);assert.equal(race.localWins,1);
 assert.ok(race.directLateOrUnmatched>=3);assert.equal(race.webChannelLateOrUnmatched,2);
 assert.equal(report.sampleCapacityBytes,65536);assert.ok(new TextEncoder().encode(JSON.stringify(report)).length<=65536);
 assert.ok(!JSON.stringify(report).includes(first.id));assert.ok(!JSON.stringify(report).includes(data.lane));
 // Retiring one callback may not delete a replacement document's callback.
 const otherCallbacks=new Map(),other={addEventListener:(name,fn)=>otherCallbacks.set(name,fn),removeEventListener:name=>otherCallbacks.delete(name)};
 make(bridge,()=>0,()=>{},profile,other);const old=other.__ggNativeDirectReply,replacement=()=>{};
 Object.defineProperty(other,'__ggNativeDirectReply',{value:replacement,configurable:true});old.retire();assert.equal(other.__ggNativeDirectReply,replacement);
}
delete globalThis.document;delete globalThis.__ggCausalMainProfile;
""".replace('__PATHS__',json.dumps(paths))
            result=subprocess.run([shutil.which('node'),'--input-type=module','-e',source],cwd=PROJECT,
                capture_output=True,text=True,encoding='utf-8',timeout=15)
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
            scratch.check_budget()

    @unittest.skipUnless(shutil.which('node'),'Installed Node required')
    def test_held_verified_trial_does_not_count_as_a_fresh_geometry_frame(self):
        source=r"""
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const text=await readFile('./qml/components/engine/RelationCloud.js','utf8'),start=text.indexOf('        function clearGeometricMemorySample('),
 end=text.indexOf('        function geometricCapacity(',start);assert.ok(start>0&&end>start);
const view=new Function(`let geometricPreview=null,geometricPreviewHold=null,geometricPreviewFrames=0,geometricTrail=[],lastGeometryState=null,
 languagePresented=false,sharedOwner='geometric';
 const active=true,document={hidden:false},isGeometricView=()=>true,model={count:9,clouds:9,pointsPerCloud:1},
 guestPointMesh={visible:false,material:{}},guestPointGeometry={attributes:{},setDrawRange(){}},pointMesh=null,invalidate=()=>{};
 const restoreSharedScene=()=>{},syncSceneSource=()=>{},languageView={setVisible(){}};
 ${text.slice(start,end)}
 return {show:showGeometricPhase,hold:holdGeometricPhase,install:installGeometricScene,status:()=>({preview:geometricPreview,held:geometricPreviewHold,frames:geometricPreviewFrames})};`)();
const event={verified:true,scene:{geometry:{count:9,clouds:9,pointsPerCloud:1}},phase:'OUTPUT',updates:2,scoringLabel:null};
view.hold('PREPARING');assert.equal(view.status().held,null);
view.show(event);view.hold('COMPLETING');view.hold('PREPARING');
assert.equal(view.status().preview,event);assert.equal(view.status().frames,1);assert.equal(view.status().held,'PREPARING');
assert.throws(()=>view.show({...event,verified:false}),/GEOMETRIC_PREVIEW_UNVERIFIED/);assert.equal(view.status().frames,1);
view.show({...event,updates:3});assert.equal(view.status().frames,2);assert.equal(view.status().held,null);
view.show(null);view.hold('PREPARING');assert.equal(view.status().preview,null);assert.equal(view.status().held,null);assert.equal(view.status().frames,2);
const geometry={count:9,clouds:9,pointsPerCloud:1,centers:new Float32Array(27),frames:new Float32Array(81),
 orientations:new Float32Array(27),cloudSpin:new Float32Array(27),cloudOrbit:new Float32Array(27)},
 next={...event,workId:'current.B',scene:{time:.2,geometry}},retained={time:.2,geometry:structuredClone(geometry)};
view.show(next);view.install(retained,{preserveWorkingPreview:'older.B'});assert.equal(view.status().preview,null,'Same dimensions do not authorize a different trial');
view.show(next);view.hold('AWAITING_SAVE');const count=view.status().frames;
view.install(retained,{preserveWorkingPreview:'current.B'});assert.equal(view.status().preview,next);
assert.equal(view.status().frames,count);assert.equal(view.status().held,'AWAITING_SAVE');
view.install({...retained,time:.3},{preserveWorkingPreview:'current.B'});assert.equal(view.status().preview,null,'Changed pose time revokes preservation');
"""
        result=subprocess.run([shutil.which('node'),'--input-type=module','-e',source],cwd=PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    @unittest.skipUnless(shutil.which('node'),'Installed Node required')
    def test_native_completion_signal_has_no_polling_floor_and_rejects_late_replies(self):
        source=r"""
import assert from'node:assert/strict';import{readFile}from'node:fs/promises';
const text=await readFile('./qml/components/engine/RelationCloud.js','utf8'),
 header=text.slice(text.indexOf('    const nativeRequests='),text.indexOf('    function announce()')),
 body=text.slice(text.indexOf('        const nativeTransport='),text.indexOf('        workbench='));
assert.ok(header&&body.startsWith('        const nativeTransport='));
const make=new Function('bridge','setTimeout','clearTimeout',header+body+';return {transport:nativeTransport,deliver:nativeFinished};');
let seq=0;const timers=new Map(),calls=[];let current;
const host={nativeFinished:{connect(){}},native(action,payload,callback){const data=JSON.parse(payload);calls.push({action,data,callback});
 if(action==='cancel')return callback(JSON.stringify({status:'PASS'}));
 if(data.op==='early'){current.deliver(data.id,JSON.stringify({status:'PASS',result:7}));callback(JSON.stringify({status:'PENDING'}));}
 else callback(JSON.stringify({status:'PENDING'}));}};
current=make(host,(fn,ms)=>{const id=++seq;timers.set(id,{fn,ms});return id;},id=>timers.delete(id));
assert.deepEqual(await current.transport.request('early',{lane:'owned:a'}),{status:'PASS',result:7});assert.equal(timers.size,0);
const old=current.transport.request('run',{lane:'owned:a'}),oldId=calls.at(-1).data.id;
current.transport.cancel('owned:a');assert.equal((await old).error,'GEOMETRIC_CANCELLED');assert.equal(timers.size,0);
const fresh=current.transport.request('run',{lane:'owned:a'}),freshId=calls.at(-1).data.id;assert.notEqual(oldId,freshId);
current.deliver(oldId,JSON.stringify({status:'PASS',result:'late'}));assert.equal(timers.size,1);
current.deliver(freshId,JSON.stringify({status:'PASS',result:'current'}));assert.equal((await fresh).result,'current');assert.equal(timers.size,0);
const bad=current.transport.request('run',{lane:'owned:a'});current.deliver(calls.at(-1).data.id,'broken');assert.equal((await bad).error,'CAUSAL_NATIVE_REPLY_INVALID');
const waiting=Array.from({length:20},(_,i)=>current.transport.request('run',{lane:'owned:'+i})),count=calls.length;
assert.equal((await current.transport.request('run',{lane:'overflow'})).error,'CAUSAL_NATIVE_QUEUE_FULL');assert.equal(calls.length,count);
assert.ok([...timers.values()].every(row=>row.ms===45000),'Signal path must not use a polling interval');
for(let i=0;i<20;i++)current.transport.cancel('owned:'+i);await Promise.all(waiting);assert.equal(timers.size,0);
"""
        result=subprocess.run([shutil.which('node'),'--input-type=module','-e',source],cwd=PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    @unittest.skipUnless(shutil.which('node'),'Installed Node required')
    def test_checkpoint_ready_signal_collects_exact_receipt_without_sixteen_ms_poll(self):
        source=r"""
import assert from'node:assert/strict';import{readFile}from'node:fs/promises';
const text=await readFile('./qml/components/engine/RelationCloud.js','utf8'),
 header=text.slice(text.indexOf('    const nativeRequests='),text.indexOf('    function announce()')),
 body=text.slice(text.indexOf('        function rawStorageCall('),text.indexOf('        workbench=')),
 make=new Function('bridge','performance','setTimeout','clearTimeout',header+body+';return {call:storageCall,ready:checkpointReady};'),
 schema='gg.geometric-checkpoint-job.v1',pending={status:'PENDING',schema,job:'owned.1'},flush=async()=>{for(let i=0;i<30;i++)await Promise.resolve();};
function harness({early=false,pendingPoll=false}={}){let sequence=0,wall=0,polls=0;const timers=new Map(),calls=[];let api;
 const bridge={checkpointEvents:true,checkpointReady:{connect(){}},storage(action,payload,callback){calls.push(action);
  if(action.endsWith('-start')){if(early)api.ready(pending.job);callback(JSON.stringify(pending));}
  else{polls++;callback(JSON.stringify(pendingPoll&&polls===1?pending:{status:'COMPLETE',schema,job:pending.job,result:{status:'PASS',exact:true}}));}}};
 api=make(bridge,{now:()=>wall},(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},id=>timers.delete(id));
 return {...api,timers,calls,async fire(ms){await flush();const item=[...timers].find(([,row])=>row.ms===ms);assert.ok(item,'timer '+ms);
  wall+=ms;timers.delete(item[0]);item[1].fn();await flush();}};
}
const normal=harness(),work=normal.call('model-geometric-checkpoint','one write');await flush();
assert.deepEqual(normal.calls,['model-geometric-checkpoint-start']);assert.ok([...normal.timers.values()].every(row=>row.ms===30000));
normal.ready('unrelated.1');await flush();assert.equal(normal.calls.length,1);
normal.ready(pending.job);assert.deepEqual(await work,{status:'PASS',exact:true});assert.equal(normal.calls.length,2);assert.equal(normal.timers.size,0);
const early=harness({early:true});assert.equal((await early.call('model-geometric-checkpoint','one write')).exact,true);assert.equal(early.timers.size,0);
const finishing=harness({early:true,pendingPoll:true}),finishingWork=finishing.call('model-geometric-checkpoint','one write');await finishing.fire(0);
assert.equal((await finishingWork).exact,true);assert.equal(finishing.calls.length,3);assert.equal(finishing.timers.size,0);
const missing=harness(),missingWork=missing.call('model-geometric-checkpoint','one write');await missing.fire(30000);
assert.equal((await missingWork).error,'MODEL_CHECKPOINT_JOB_TIMEOUT');assert.equal(missing.calls.length,1,'Unknown write must not be repeated');
"""
        result=subprocess.run([shutil.which('node'),'--input-type=module','-e',source],cwd=PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    @unittest.skipUnless(shutil.which('node'),'Installed Node required')
    def test_checkpoint_bridge_keeps_one_effect_and_fences_unknown_or_late_replies(self):
        # Execute the production lexical bridge with controlled callbacks and
        # a virtual deadline. No native writes, browser or real30s wait.
        source=r"""
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const text=await readFile('./qml/components/engine/RelationCloud.js','utf8'),start=text.indexOf('        function rawStorageCall('),
 end=text.indexOf('        workbench=',start);assert.ok(start>0&&end>start);
const make=new Function('bridge','performance','setTimeout','clearTimeout',text.slice(start,end)+';return storageCall;'),
 schema='gg.geometric-checkpoint-job.v1',pending={status:'PENDING',schema,job:'owned.1'};
const flush=async()=>{for(let i=0;i<20;i++)await Promise.resolve();};
function harness(handler){
 let wall=0,sequence=0;const timers=new Map(),calls=[];
 const call=make({storage(action,payload,callback){calls.push(action);handler(action,payload,callback);}},
  {now:()=>wall},(fn,ms)=>{const id=++sequence;timers.set(id,{fn,ms});return id;},id=>timers.delete(id));
 return {call,calls,timers,async fire(ms){await flush();const row=[...timers].find(([,v])=>v.ms===ms);assert.ok(row,'timer '+ms);
  wall+=ms;timers.delete(row[0]);row[1].fn();await flush();}};
}
const respond=(cb,value)=>cb(JSON.stringify(value));
let polls=0;const normal=harness((action,payload,cb)=>respond(cb,action.endsWith('-start')?pending:
 ++polls===1?pending:{status:'COMPLETE',schema,job:pending.job,result:{status:'PASS',checkpoint:true}}));
const saved=normal.call('model-geometric-checkpoint','wire');await normal.fire(16);await normal.fire(16);
assert.deepEqual(await saved,{status:'PASS',checkpoint:true});assert.equal(normal.calls.length,3);assert.equal(normal.timers.size,0);
const legacy=harness((action,payload,cb)=>respond(cb,action.endsWith('-start')?{status:'ERROR',error:'ACTION_INVALID'}:{status:'PASS'}));
assert.equal((await legacy.call('model-geometric-checkpoint','wire')).status,'PASS');assert.equal(legacy.calls.length,2);
for(const bad of [{status:'COMPLETE',schema,job:'wrong.1',result:{status:'PASS'}},{status:'ERROR',error:'MODEL_CHECKPOINT_JOB_FAILED'},
 {status:'COMPLETE',schema,job:pending.job,result:[]},{status:'PENDING',schema:'wrong',job:pending.job}]){
 const h=harness((action,payload,cb)=>respond(cb,action.endsWith('-start')?pending:bad)),work=h.call('model-geometric-checkpoint','wire');
 await h.fire(16);assert.equal((await work).status,'ERROR');assert.equal(h.calls.length,2,'no retry/fallback after accepted write');assert.equal(h.timers.size,0);
}
for(const loseStart of [true,false]){
 let late;const h=harness((action,payload,cb)=>{if(action.endsWith('-start')&&!loseStart)respond(cb,pending);else late=cb;}),
 work=h.call('model-geometric-checkpoint','wire');
 if(!loseStart)await h.fire(16);await h.fire(loseStart?30000:29984);
 assert.equal((await work).error,'MODEL_CHECKPOINT_JOB_TIMEOUT');const count=h.calls.length;
 respond(late,loseStart?pending:{status:'COMPLETE',schema,job:pending.job,result:{status:'PASS'}});await flush();
 assert.equal(h.calls.length,count);assert.equal(h.timers.size,0,'late callbacks cannot restart polling');
}
"""
        result=subprocess.run([shutil.which('node'),'--input-type=module','-e',source],cwd=PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def run_qt_check(self, scenario, *, hd=False, pilot=False):
        summary = None
        def diagnostics(value):
            value=value.decode('utf-8','replace') if isinstance(value,bytes) else value
            if scenario=='geometric-frame-rate' and os.environ.get('GG_GEOMETRIC_CPU_PROFILE')=='1':
                # The child debugger's startup message stays inside its owned
                # pipe; even a failed run must not publish the private address.
                import re
                value=re.sub(r'(?m)^.*(?:DevTools listening on|Remote debugging server started successfully).*$','Owned test debugger ready.',value)
                value=re.sub(r'(?:ws|wss|https?)://(?:127\.0\.0\.1|localhost|\[::1\]):\d+[^\s]*','<owned-debugger>',value)
            return value
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            frame_host_rhi=scenario=='geometric-frame-rate' and os.environ.get('GG_GEOMETRIC_FRAME_HOST_RHI')=='1'
            frame_host_rhi |= hd
            if frame_host_rhi:self.assertEqual(os.name,'nt','Opt-in host RHI comparison requires installed Windows D3D11')
            env = dict(os.environ,
                       GG_DESKTOP_STATE_ROOT=str(scratch.path / 'state'),
                       GG_DESKTOP_DATA_ROOT=str(scratch.path / 'data'),
                       XDG_CACHE_HOME=str(scratch.path / 'cache'),
                       LOCALAPPDATA=str(scratch.path / 'local'),
                       TEMP=str(scratch.path), TMP=str(scratch.path),
                       QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                       QT_QUICK_CONTROLS_STYLE='Basic', QML_DISABLE_DISK_CACHE='1',
                       PYTHONIOENCODING='utf-8')
            if scenario=='guest-compositor' or frame_host_rhi:
                # The offscreen/software Qt Quick paths execute browser JS but
                # cannot capture WebEngine's composited texture on Windows.
                # Use an owned, nonactivating window at the desktop edge; only
                # QTest events target it, never the user's real pointer/focus.
                env.update(QT_QPA_PLATFORM='windows',QT_QUICK_BACKEND='rhi',QSG_RHI_BACKEND='d3d11')
            webgl = ('--disable-webgl' if scenario == 'unavailable' else
                     '--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader')
            if scenario=='guest-compositor' or frame_host_rhi:
                webgl='--use-gl=angle --use-angle=d3d11'
            if scenario=='geometric-frame-rate' and (os.environ.get('GG_GEOMETRIC_FRAME_NATIVE_GPU')=='1' or frame_host_rhi):
                # Opt-in paired measurements use the installed graphics
                # adapter instead of adding SwiftShader CPU work. The Qt
                # surface stays owned and never takes Main focus. The host
                # RHI option selects a separate nonactivating tool window.
                # Both reference and candidate must use the same setting;
                # the returned WebGL renderer identifies the actual device.
                webgl='--use-gl=angle --use-angle=d3d11'
            env['QTWEBENGINE_CHROMIUM_FLAGS'] = '--disable-background-networking ' + webgl
            env.pop('GG_TEST_AQUARIUS_HD',None)
            if hd:
                # Use the same WebEngine flags as the desktop default.
                env.update(GG_TEST_AQUARIUS_HD='1',GG_TEST_AQUARIUS='1',
                           GG_TEST_PILOT_SCALE='1' if pilot else '0',
                           QTWEBENGINE_CHROMIUM_FLAGS='--disable-extensions --disable-background-networking --disable-sync '
                           '--ignore-gpu-blocklist --enable-webgl --enable-webgl2 --enable-unsafe-swiftshader --renderer-process-limit=4')
            command = [sys.executable, '-B', '-m', 'tests.test_game_engine_cloud_ui', '--qt-check', scenario]
            if scenario in ('gpu-real', 'load-real', 'dynamics-real', 'ai-continuous-real', 'matrix-real', 'geometry-real', 'neural-real', 'rotor-real', 'computer-real','geometric-frame-rate','geometric-context') or scenario in GUEST_SCENARIOS:
                # The optional hardware path can create a separate Chromium
                # descendant. Its parent owns all scratch and kills the whole
                # process tree on timeout, rather than only the Qt child.
                from backend.platform_process import run_bounded
                code, out, err, trigger = run_bounded(
                    command, cwd=PROJECT, env=env, timeout=180 if hd or scenario.startswith('guest-large-pause') else 60 if scenario in GUEST_SCENARIOS else 120, max_output_bytes=65536,
                )
                self.assertEqual(trigger, 'NONE', trigger+' '+diagnostics(out+err)[-7000:])
                stdout, stderr = diagnostics(out), diagnostics(err)
            else:
                completed = subprocess.run(command, cwd=PROJECT, env=env, capture_output=True,
                    text=True, encoding='utf-8', errors='replace', timeout=60)
                code, stdout, stderr = completed.returncode, completed.stdout, completed.stderr
            reclaimed = scratch.check_budget()['artifact_bytes']
            self.assertEqual(code, 0, (stdout + stderr)[-7000:])
            self.assertIn(f'PASS {scenario}', stdout)
            for line in stdout.splitlines():
                if line.startswith('GG_CLOUD_GPU_E2E:'):
                    summary = json.loads(line[len('GG_CLOUD_GPU_E2E:'):])
                elif line.startswith('GG_CLOUD_LOAD:'):
                    summary = json.loads(line[len('GG_CLOUD_LOAD:'):])
                elif line.startswith('GG_CLOUD_VOLUME:'):
                    summary = json.loads(line[len('GG_CLOUD_VOLUME:'):])
                elif line.startswith('GG_CLOUD_DYNAMICS:'):
                    summary = json.loads(line[len('GG_CLOUD_DYNAMICS:'):])
                elif line.startswith('GG_CLOUD_AI_CONTINUOUS:'):
                    summary = json.loads(line[len('GG_CLOUD_AI_CONTINUOUS:'):])
                elif line.startswith('GG_CLOUD_WORK_MOTION:'):
                    summary = json.loads(line[len('GG_CLOUD_WORK_MOTION:'):])
                elif line.startswith('GG_CLOUD_MATRIX:'):
                    summary = json.loads(line[len('GG_CLOUD_MATRIX:'):])
                elif line.startswith('GG_CLOUD_GEOMETRY:'):
                    summary = json.loads(line[len('GG_CLOUD_GEOMETRY:'):])
                elif line.startswith('GG_CLOUD_DASHBOARD:'):
                    summary = json.loads(line[len('GG_CLOUD_DASHBOARD:'):])
                elif line.startswith('GG_CLOUD_GEOMETRY_MOTION:'):
                    summary = json.loads(line[len('GG_CLOUD_GEOMETRY_MOTION:'):])
                elif line.startswith('GG_CLOUD_NEURAL:'):
                    summary = json.loads(line[len('GG_CLOUD_NEURAL:'):])
                elif line.startswith('GG_CLOUD_LANGUAGE:'):
                    summary = json.loads(line[len('GG_CLOUD_LANGUAGE:'):])
                elif line.startswith('GG_CLOUD_LANGUAGE_SERVICE:'):
                    summary = json.loads(line[len('GG_CLOUD_LANGUAGE_SERVICE:'):])
                elif line.startswith('GG_CLOUD_ROTOR:'):
                    summary = json.loads(line[len('GG_CLOUD_ROTOR:'):])
                elif line.startswith('GG_CLOUD_COMPUTER:'):
                    summary = json.loads(line[len('GG_CLOUD_COMPUTER:'):])
                elif line.startswith('GG_CLOUD_CONTINUOUS:'):
                    summary = json.loads(line[len('GG_CLOUD_CONTINUOUS:'):])
                elif line.startswith('GG_CLOUD_LEARNING_MOTION:'):
                    summary = json.loads(line[len('GG_CLOUD_LEARNING_MOTION:'):])
                elif line.startswith('GG_CLOUD_OMNI:'):
                    summary = json.loads(line[len('GG_CLOUD_OMNI:'):])
                elif line.startswith('GG_CLOUD_GEOMETRIC:'):
                    summary = json.loads(line[len('GG_CLOUD_GEOMETRIC:'):])
                elif line.startswith('GG_CLOUD_GEOMETRIC_MIGRATION:'):
                    summary = json.loads(line[len('GG_CLOUD_GEOMETRIC_MIGRATION:'):])
                elif line.startswith('GG_CLOUD_PROCESSOR:'):
                    summary = json.loads(line[len('GG_CLOUD_PROCESSOR:'):])
                elif line.startswith('GG_CLOUD_PREPARED:'):
                    summary = json.loads(line[len('GG_CLOUD_PREPARED:'):])
                elif line.startswith('GG_CLOUD_PARALLEL:'):
                    summary = json.loads(line[len('GG_CLOUD_PARALLEL:'):])
                elif line.startswith('GG_CLOUD_GUEST:'):
                    summary = json.loads(line[len('GG_CLOUD_GUEST:'):])
                elif line.startswith('GG_CLOUD_GUEST_PAUSE:'):
                    summary = json.loads(line[len('GG_CLOUD_GUEST_PAUSE:'):])
                elif line.startswith('GG_CLOUD_GEOMETRIC_FRAME_RATE:'):
                    summary = json.loads(line[len('GG_CLOUD_GEOMETRIC_FRAME_RATE:'):])
        if summary is not None:
            return {**summary, 'outerScratchCleaned': not scratch.path.exists(),
                    'outerScratchBytesReclaimed': reclaimed}

    def test_omni_cloud_shared_activity_and_visibility(self):
        self.run_qt_check('omni-field')

    def test_same_geometric_model_program_native_checkpoint_and_reload(self):
        summary = self.run_qt_check('processor')
        self.assertTrue(summary['sameLearnedParameters'])
        self.assertTrue(summary['exactReload'])
        self.assertEqual(summary['retiredInstructions'], 64)
        self.assertEqual(summary['answer'], 78)
        self.assertTrue(summary['outerScratchCleaned'])

    def test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint(self):
        summary=self.run_qt_check('guest')
        for key in ('actualGuestFrame','actualKeyboardWord','flatStage','sameNineSpheres','nativeAdmission',
                    'exactReload','sameLearnedParameters','sameReplay','closeWhileRunning','outerScratchCleaned',
                    'oneClickLaunch','liveLoadFromLearning','closeResumesLearning','liveMaterialDurable','livePrediction','continuousOwner',
                    'fullStoreOpenCloseReopen','otherStoredModelsUnchanged'):
            self.assertTrue(summary[key],key)
        self.assertEqual(summary['storeEntries'],32)
        self.assertLess(summary['pauseMs'],3000)
        self.assertGreater(summary['heartbeatTicks'],3)
        self.assertTrue(summary['compiledKernelExecuted'])
        print('Guest Qt/native evidence: '+json.dumps(summary,separators=(',',':')))

    def test_large_guest_pause_keeps_browser_responsive_and_reloads_exact_checkpoint(self):
        summary=self.run_qt_check('guest-large-pause')
        self.assertEqual(summary['allocatedPages'],1229)
        self.assertEqual(summary['coordinatePageBytes'],1229*12288)
        self.assertGreater(summary['checkpointBytes'],14*1024**2)
        self.assertLess(summary['pauseMaxHeartbeatGapMs'],250)
        for key in ('exactReload','continuedFromCheckpoint','sameLearnedParameters','sameReplay','outerScratchCleaned'):
            self.assertTrue(summary[key],key)
        print('Large guest pause evidence: '+json.dumps(summary,separators=(',',':')))

    @unittest.skipUnless(os.environ.get('GG_GUEST_COMPOSITOR_PROBE')=='1',
                         'Opt-in compositor probe: offscreen software cannot capture WebEngine; tested Win32/RHI initialization was unavailable')
    def test_guest_actual_qt_compositor_opt_in(self):
        summary=self.run_qt_check('guest-compositor')
        self.assertTrue(summary['actualQtCompositor'])

    def test_prepared_kernel_matches_reference_in_visible_qml_browser_and_services_pause(self):
        summary = self.run_qt_check('prepared')
        self.assertTrue(summary['exactModelAndMetrics'])
        self.assertTrue(summary['cancelPreservesSource'])
        self.assertTrue(summary['visible'])
        self.assertTrue(summary['outerScratchCleaned'])
        print('Prepared Qt evidence: '+json.dumps(summary,separators=(',',':')))

    def test_parallel_validation_joins_exact_snapshots_and_preserves_ui_cancel_and_reload(self):
        summary = self.run_qt_check('parallel-validation')
        self.assertTrue(summary['exactCoordinatesAndMetrics'])
        self.assertTrue(summary['exactMachineAndContinuation'])
        self.assertTrue(summary['cancelPreservesSource'])
        self.assertTrue(summary['partialScoreNotPublished'])
        self.assertTrue(summary['missingAndBootFailureFallbackExact'])
        self.assertTrue(summary['visible'])
        self.assertTrue(summary['outerScratchCleaned'])
        print('Parallel Qt evidence: '+json.dumps(summary,separators=(',',':')))

    def test_actual_cloud_render_edit_readback_and_pause(self):
        self.run_qt_check('interactive')

    def test_missing_webgl_explains_failure_and_preserves_benchmark_navigation(self):
        self.run_qt_check('unavailable')

    def test_payload_program_inverse_and_persisted_reload(self):
        self.run_qt_check('data')

    def test_flat_dashboard_tabs_real_telemetry_and_theme(self):
        summary=self.run_qt_check('dashboard')
        self.assertTrue(summary['containmentPreservesViewport'])
        self.assertEqual(len(summary['viewportComparisons']),4)

    def test_nine_volume_clouds_xyz_motion_pair_readout_and_retained_geometry(self):
        self.run_qt_check('volume')

    def test_explicit_gpu_program_inverse_validation_and_cancel(self):
        self.run_qt_check('gpu')

    def test_explicit_gpu_merkle_hashing_preserves_contents_and_program_state(self):
        self.run_qt_check('gpu-hash')

    def test_explicit_dynamics_steps_observed_scene_and_isolated_legacy_data(self):
        self.run_qt_check('dynamics')

    def test_continuous_dynamics_and_trained_ai_in_same_geometric_workspace(self):
        self.run_qt_check('ai-continuous')

    def test_language_training_growth_and_compact_models_survive_browser_reload(self):
        self.run_qt_check('language')

    def test_swedish_service_checkpoints_pause_reload_and_hidden_cancellation(self):
        self.run_qt_check('language-service')

    def test_one_geometry_drives_language_matrix_data_selection_and_saved_scene(self):
        self.run_qt_check('shared')

    def test_scalable_learned_neural_geometry_queue_and_retained_data(self):
        self.run_qt_check('neural')

    def test_bounded_work_motion_changes_markers_without_changing_computer_state(self):
        self.run_qt_check('work-motion')

    def test_implicit_matrix_reads_same_geometry_and_preserves_cloud_data(self):
        self.run_qt_check('matrix')

    def test_hierarchical_motion_and_pose_channels_share_the_rendered_geometry(self):
        self.run_qt_check('geometry')

    def test_realtime_geometry_moves_during_one_pending_matrix_job(self):
        self.run_qt_check('geometry-motion')

    def test_matrix_job_completions_preserve_selected_display_limit(self):
        self.run_qt_check('geometry-refresh')

    def test_programmable_rotor_reads_and_updates_one_geometry_with_bounded_service(self):
        summary = self.run_qt_check('rotor')
        self.assertEqual(summary['status'], 'PASS')
        self.assertEqual(summary['count'], 288)
        self.assertTrue(summary['outerScratchCleaned'])

    def test_one_computer_keeps_running_across_inspectors_and_drains_common_pause(self):
        summary = self.run_qt_check('computer')
        self.assertEqual(summary['status'], 'PASS')
        self.assertTrue(summary['dataNavigationPreservedRun'])
        self.assertTrue(summary['commonPauseDrained'])
        self.assertTrue(summary['commonNeuralTrainAndStart'])
        self.assertTrue(summary['hiddenCancelledWithoutLateWrite'])
        self.assertTrue(summary['outerScratchCleaned'])

    def test_zero_budget_common_pause_structured_learning_and_real_checkpoint_reload(self):
        summary = self.run_qt_check('continuous')
        self.assertEqual(summary['status'], 'PASS')
        self.assertTrue(summary['rotorManualPause'])
        self.assertTrue(summary['geometryCrossedFormerHourLimit'])
        self.assertTrue(summary['dataNavigationPreservedOwner'])
        self.assertTrue(summary['structuredCurriculumBuilt'])
        self.assertGreaterEqual(summary['checkpointCount'], 1)
        self.assertEqual(summary['checkpointFiles'], 1)
        self.assertTrue(summary['exactModelReloadAfterPageDestruction'])
        self.assertEqual(summary['heldoutExamples'], summary['testExamples'])
        self.assertTrue(summary['heldoutPreservedModel'])
        self.assertTrue(summary['categoricalPrimaryAnswer'])
        self.assertTrue(summary['presetRestoredWithoutRebuild'])
        self.assertTrue(summary['outerScratchCleaned'])

    def test_continuous_learning_attempts_and_carrier_motion_survive_stagnation_until_pause(self):
        summary = self.run_qt_check('learning-motion')
        self.assertEqual(summary['status'], 'PASS')
        self.assertGreater(summary['observedSeconds'], 11)
        self.assertTrue(summary['boundedLearningContinued'])
        self.assertTrue(summary['retainedBestModelUnchanged'])
        self.assertTrue(summary['geometryKeptMoving'])
        self.assertTrue(summary['manualPauseStoppedMotion'])
        self.assertTrue(summary['commonStartPauseWorked'])
        self.assertTrue(summary['finiteBudgetStopped'])
        self.assertTrue(summary['hiddenCancelledWithoutLateUpdates'])
        self.assertTrue(summary['outerScratchCleaned'])

    def test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence(self):
        summary=self.run_qt_check('geometric-frame-rate')
        self.assertEqual(summary['targetHz'],60)
        self.assertGreater(summary['freshPhaseFrames'],2)
        self.assertGreater(summary['freshRenderedFrames'],2)
        self.assertLessEqual(summary['freshRenderedFrames'],summary['freshPhaseFrames']+1)
        self.assertGreater(summary['actualDrawFrames'],2)
        self.assertGreater(summary['attemptedUpdates'],0)
        self.assertTrue(summary['drawCounterMatchesGL'])
        self.assertTrue(summary['pauseStoppedWork'])
        self.assertTrue(summary['serviceRunning'],summary)
        self.assertEqual(summary['serviceStopReason'],'',summary)
        self.assertTrue(summary['sameNineSpheres'])
        self.assertTrue(summary['outerScratchCleaned'])
        # The software/offscreen test backend is not a hardware60Hz guarantee.
        # Report that target separately; opt-in acceptance requires measured
        # delivery rather than treating functional PASS as60Hz evidence.
        if os.environ.get('GG_REQUIRE_GEOMETRIC_60HZ')=='1':
            self.assertTrue(summary['render60HzReached'],summary)
        print('Geometric render cadence: '+json.dumps(summary,separators=(',',':')))

    def test_legacy_omni_model_accepts_material_and_resumes_exact_checkpoint_without_build(self):
        summary = self.run_qt_check('omni')
        self.assertEqual(summary['status'], 'PASS')
        self.assertTrue(summary['singleModelDefault'])
        self.assertTrue(summary['noPrimaryModelSelectors'])
        self.assertTrue(summary['materialAddedDuringRun'])
        self.assertTrue(summary['sameModelContinued'])
        self.assertTrue(summary['validationSelectedGrowth'])
        self.assertTrue(summary['replayStatePersisted'])
        self.assertTrue(summary['exactAutomaticResume'])
        self.assertTrue(summary['trainingContinuedAfterResume'])
        self.assertTrue(summary['outerScratchCleaned'])

    def test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume(self):
        summary = self.run_qt_check('geometric')
        self.assertEqual(summary['status'], 'PASS')
        for key in ('coordinateOnlyModel', 'geometricPhasesExecuted', 'mixedLearningImproved',
                    'materialQueuedAndSaved', 'sharedCanvasCoordinatesMatch', 'exactAutomaticResume',
                    'continuedAfterResume', 'legacyCheckpointPreserved', 'outerScratchCleaned'):
            self.assertTrue(summary[key], key)
        print('Geometric Qt/native evidence: '+json.dumps(summary,separators=(',',':')))

    def test_geometric_context_live_readout(self):
        summary=self.run_qt_check('geometric-context')
        self.assertEqual(summary['status'],'PASS')
        self.assertTrue(summary['outerScratchCleaned'])
        print('Live context',summary)

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS_HD')=='1','Optional Windows GPU and Aquarius')
    def test_aquarius_hd_projection(self):
        summary=self.run_qt_check('geometric-context',hd=True)
        self.assertEqual(summary['status'],'PASS')
        self.assertTrue(summary['outerScratchCleaned'])
        print('Live HD',summary)

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS_HD')=='1','Optional Windows GPU and Aquarius')
    def test_pilot_projection_and_world_scale(self):
        summary=self.run_qt_check('geometric-context',hd=True,pilot=True)
        self.assertEqual(summary['status'],'PASS')
        self.assertTrue(summary['outerScratchCleaned'])
        print('Pilot HD',summary)

    def test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work(self):
        summary=self.run_qt_check('geometric-facts')
        self.assertEqual(summary['status'],'PASS')
        for key in ('factRowsStable','factScrollStable','factZeroValues','factOverflowEllipsis',
                    'factPhaseHeaderStable','pauseStoppedWork','outerScratchCleaned'):
            self.assertTrue(summary[key],key)
        self.assertGreaterEqual(summary['completedCausalPasses'],2)
        self.assertGreaterEqual(summary['attemptedUpdates'],2)
        self.assertGreaterEqual(summary['verifiedRegisterSamples'],2)
        self.assertGreaterEqual(summary['primaryPasses'],1)
        self.assertGreaterEqual(summary['primaryAttemptedUpdates'],8)
        self.assertTrue(summary['primaryFactsMatch'])
        self.assertTrue(summary['sharedNetworkFactsMatch'])
        self.assertEqual(summary['factLayout']['rows'],89)
        self.assertGreater(summary['factLayout']['observerBatches'],0)
        self.assertGreater(summary['factLayout']['scrollSamples'],0)
        self.assertGreaterEqual(summary['factLayout']['stateCount'],2)
        print('Geometric inspector Qt layout: '+json.dumps(summary,separators=(',',':')))

    def test_xyz_volume_preserves_legacy_learning_and_moves_one_real_memory_point(self):
        summary=self.run_qt_check('geometric-migration')
        self.assertEqual(summary['status'],'PASS')
        for key in ('allLegacyWordsPreserved','startupReadOnly','originalBackupExact',
                    'xyzIndependentlyWritable','otherPointsUnchanged','counterStatePreserved',
                    'readoutUsesMovedMemory','exactReload','outerScratchCleaned'):
            self.assertTrue(summary[key],key)
        print('XYZ migration Qt/native evidence: '+json.dumps(summary,separators=(',',':')))


def check_qt(scenario):
    cpu_profile_port=None
    if scenario=='geometric-frame-rate' and os.environ.get('GG_GEOMETRIC_CPU_PROFILE')=='1':
        # Set only inside this owned Qt child, before WebEngine initializes.
        # A port race fails closed against the exact child renderer below.
        import socket
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1',0))
            cpu_profile_port=reservation.getsockname()[1]
        os.environ['QTWEBENGINE_REMOTE_DEBUGGING']=f'127.0.0.1:{cpu_profile_port}'
    from PySide6.QtCore import QObject, QPointF, Qt, QUrl, Slot, Signal, QEventLoop, QTimer
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtQuick import QQuickView, QSGRendererInterface
    from PySide6.QtTest import QTest
    from PySide6.QtWebEngineQuick import QtWebEngineQuick
    from PySide6.QtWidgets import QApplication
    from backend.game_engine_cloud_store import CloudStore
    from backend.game_engine_cloud_gpu import CloudGpuSession

    frame_hidden = (int(os.environ.get('GG_GEOMETRIC_FRAME_HIDDEN', '65'))
                    if scenario == 'geometric-frame-rate' and
                    (os.environ.get('GG_GEOMETRIC_FRAME_65') == '1' or
                     'GG_GEOMETRIC_FRAME_HIDDEN' in os.environ) else None)
    frame_points_per_cloud = int(os.environ.get('GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD', '448'))
    frame_source_file = os.environ.get('GG_GEOMETRIC_FRAME_SOURCE_FILE') if scenario == 'geometric-frame-rate' else None
    frame_seconds = int(os.environ.get('GG_GEOMETRIC_FRAME_SECONDS', '6'))
    assert 6<=frame_seconds<=60,'CADENCE_WINDOW_BUDGET'
    frame_causal_lanes = (int(os.environ['GG_GEOMETRIC_FRAME_CAUSAL_LANES'])
                          if scenario=='geometric-frame-rate' and 'GG_GEOMETRIC_FRAME_CAUSAL_LANES' in os.environ else None)
    assert frame_causal_lanes is None or 1<=frame_causal_lanes<=9,'CADENCE_CAUSAL_LANES_INVALID'
    frame_score_reference = None
    frame_task_profile = (scenario=='geometric-frame-rate'
                          and os.environ.get('GG_GEOMETRIC_FRAME_TASK_PROFILE')=='1')
    frame_main_profile = (scenario=='geometric-frame-rate'
                          and os.environ.get('GG_GEOMETRIC_FRAME_MAIN_PROFILE')=='1')
    frame_direct_reply=os.environ.get('GG_GEOMETRIC_FRAME_DIRECT_REPLY')=='1'
    assert not frame_direct_reply or frame_main_profile,'CADENCE_DIRECT_REPLY_REQUIRES_MAIN_PROFILE'
    frame_primary_compare = (scenario=='geometric-frame-rate'
                             and os.environ.get('GG_GEOMETRIC_FRAME_PRIMARY_COMPARISON')=='1')
    frame_primary_reference = (scenario=='geometric-frame-rate'
                               and os.environ.get('GG_GEOMETRIC_FRAME_PRIMARY_REFERENCE')=='1')
    assert not frame_primary_reference or frame_primary_compare,'CADENCE_PRIMARY_REFERENCE_REQUIRES_COMPARISON'
    assert not frame_primary_compare or not frame_main_profile,'CADENCE_PROFILE_COMPARISON_EXCLUSIVE'
    frame_host_rhi = (scenario=='geometric-frame-rate'
                      and os.environ.get('GG_GEOMETRIC_FRAME_HOST_RHI')=='1')
    frame_host_rhi |= scenario=='geometric-context' and os.environ.get('GG_TEST_AQUARIUS_HD')=='1'
    frame_host_exposed = os.environ.get('GG_GEOMETRIC_FRAME_HOST_EXPOSED')=='1'
    assert not frame_host_exposed or frame_host_rhi,'CADENCE_EXPOSED_REQUIRES_HOST_RHI'
    if frame_host_rhi:
        assert os.name=='nt' and os.environ.get('QT_QPA_PLATFORM')=='windows' and os.environ.get('QT_QUICK_BACKEND')=='rhi' and os.environ.get('QSG_RHI_BACKEND')=='d3d11','CADENCE_HOST_RHI_ENVIRONMENT'
    main_profile_sources=_causal_main_profile_sources(direct_reply=frame_direct_reply) if frame_main_profile else None
    if scenario=='geometric':
        # This legacy contract requires the primary-only seven-section
        # checkpoint and a three-transition symbol probe. Select that existing
        # Workbench option in the owned Qt fixture. The geometric-context and
        # geometric-facts scenarios exercise the unmodified normal START.
        import re
        engine_dir=PROJECT/'qml/components/engine'
        entry=(engine_dir/'RelationCloud.js').read_text(encoding='utf-8')
        anchor='geometric.api.start({budgetSeconds,causalLanguage:true,liveScene:true})'
        assert entry.count(anchor)==1
        entry=entry.replace(anchor,'geometric.api.start({budgetSeconds,causalLanguage:false})')
        entry=re.sub(r"import\('(\.\.?/[^']+)'\)",
                     lambda m:'import('+json.dumps((engine_dir/m[1]).resolve().as_uri())+')',entry)
        main_profile_sources={'RelationCloud.js':entry}
    primary_original_source_bytes=0
    if frame_primary_compare:
        main_profile_sources,primary_original_source_bytes=_causal_primary_cadence_source(withhold_primary=frame_primary_reference,
            shared_131_reference=os.environ.get('GG_GEOMETRIC_FRAME_SHARED_131_REFERENCE')=='1')
    main_profile_budget=main_profile_interceptor=main_profile_web_profile=None
    frame_reference_scratch = None
    frame_reference_state_root = None
    frame_capability_source = None
    if scenario=='geometric-frame-rate':
        frame_capability_source=r"""const dedicatedType=typeof globalThis.DedicatedWorkerGlobalScope;
let owner=globalThis,depth=0;while(owner&&!Object.prototype.hasOwnProperty.call(owner,'name')){owner=Object.getPrototypeOf(owner);depth++;}
self.postMessage({dedicatedWorkerGlobalScopeType:dedicatedType,
 dedicatedWorkerGlobalScopeInstance:dedicatedType==='function'&&globalThis instanceof globalThis.DedicatedWorkerGlobalScope,
 workerGlobalScopeType:typeof globalThis.WorkerGlobalScope,
 workerGlobalScopeInstance:typeof globalThis.WorkerGlobalScope==='function'&&globalThis instanceof globalThis.WorkerGlobalScope,
 workerNavigatorType:typeof globalThis.WorkerNavigator,
 workerNavigatorInstance:typeof globalThis.WorkerNavigator==='function'&&globalThis.navigator instanceof globalThis.WorkerNavigator,
 windowType:typeof globalThis.Window,importScriptsType:typeof globalThis.importScripts,
 globalThisIsSelf:globalThis===self,constructorName:globalThis.constructor?.name??null,
 prototypeNames:(()=>{const names=[];let current=globalThis;for(let i=0;current&&i<6;i++,current=Object.getPrototypeOf(current))names.push(current.constructor?.name??null);return names;})(),
 documentType:typeof globalThis.document,name:globalThis.name,selfName:self.name,
 nameOwnProperty:Object.prototype.hasOwnProperty.call(globalThis,'name'),namePrototypeDepth:owner?depth:null,
 inheritedGlobalName:owner&&depth>0?globalThis.name:null,
 messageChannelType:typeof globalThis.MessageChannel,schedulerType:typeof globalThis.scheduler,
 schedulerYieldType:typeof globalThis.scheduler?.yield,schedulerPostTaskType:typeof globalThis.scheduler?.postTask,
 isSecureContext:typeof globalThis.isSecureContext==='boolean'?globalThis.isSecureContext:null,
 locationProtocol:globalThis.location?.protocol??null});"""
    if scenario=='geometric-frame-rate' and os.environ.get('GG_GEOMETRIC_FRAME_FULL_SCORE_REFERENCE')=='1':
        # Build a bounded reference in RAM. The frame branch later writes just
        # these three modules into its owned temporary state directory, preserving
        # file-module origin while keeping production sources unchanged.
        import re
        engine_root=PROJECT/'qml'/'components'/'engine'
        core_path=engine_root/'RelationCloudGeometricComputer.js'
        core_source=core_path.read_text(encoding='utf-8')
        substitutions=[
            ('result=await CausalLanguage.forwardSelectedAsync(c,weights,tokens.subarray(0,tokens.length-1),\n'
             '            {targetStart,targetCount,budgetMs:',
             'result=await CausalLanguage.forwardAsync(c,weights,tokens.subarray(0,tokens.length-1),\n'
             '            {budgetMs:'),
            ('const base=(i-targetStart)*CausalLanguage.VOCABULARY,target=tokens[i+1];',
             'const base=i*CausalLanguage.VOCABULARY,target=tokens[i+1];'),
            ('let unchanged=true;', 'let unchanged=false;'),
        ]
        for old,new in substitutions:
            assert core_source.count(old)==1,'CADENCE_SCORE_REFERENCE_CORE_ANCHOR'
            core_source=core_source.replace(old,new,1)
        static_import=re.compile(r"\bfrom\s+(['\"])(\./[^'\"]+)\1")
        def absolute_imports(source):
            return static_import.sub(lambda match:'from '+json.dumps((engine_root/match.group(2)).resolve().as_uri()),source)
        paged_source=(engine_root/'RelationCloudPagedGeometry.js').read_text(encoding='utf-8')
        task_anchor='export function createCooperativeTask(){'
        task_end_anchor='export async function cloneMemoryAsync('
        assert paged_source.count(task_anchor)==1 and paged_source.count(task_end_anchor)==1,'CADENCE_SCORE_REFERENCE_TASK_ANCHOR'
        task_start=paged_source.index(task_anchor)
        task_end=paged_source.index(task_end_anchor,task_start)
        retired_task=paged_source[task_start:task_end]
        channel_declaration=re.compile(r'const causalChannel=[\s\S]*?;')
        assert len(channel_declaration.findall(retired_task))==1,'CADENCE_SCORE_REFERENCE_TASK_BRANCH'
        retired_task=channel_declaration.sub('const causalChannel=false;',retired_task,count=1)
        retired_task=retired_task.replace(task_anchor,'function retiredCooperativeTask(){\n    const now=()=>performance.now();',1)
        assert 'retiredCooperativeTask' not in core_source,'CADENCE_SCORE_REFERENCE_TASK_COLLISION'
        core_task_call='Paged.createCooperativeTask()'
        assert core_source.count(core_task_call)>0,'CADENCE_SCORE_REFERENCE_CORE_TASK_CALL'
        core_source=core_source.replace(core_task_call,'retiredCooperativeTask()')+'\n'+retired_task
        kernel_source=(engine_root/'RelationCloudCausalLanguage.js').read_text(encoding='utf-8')
        task_import="import {createCooperativeTask} from './RelationCloudPagedGeometry.js';"
        assert kernel_source.count(task_import)==1 and 'retiredCooperativeTask' not in kernel_source,'CADENCE_SCORE_REFERENCE_KERNEL_TASK_IMPORT'
        kernel_source=kernel_source.replace(task_import,
            "import {createCooperativeTask as currentCooperativeTaskUnused} from './RelationCloudPagedGeometry.js';\n"
            'const createCooperativeTask=retiredCooperativeTask;',1)+'\n'+retired_task
        compact_anchor='const compact=selection.start!==0||selection.count!==sequence.length-1;'
        assert kernel_source.count(compact_anchor)==1,'CADENCE_SCORE_REFERENCE_KERNEL_ANCHOR'
        kernel_source=absolute_imports(kernel_source.replace(compact_anchor,'const compact=false;',1))
        kernel_import="import * as CausalLanguage from './RelationCloudCausalLanguage.js';"
        assert core_source.count(kernel_import)==1,'CADENCE_SCORE_REFERENCE_KERNEL_IMPORT'
        core_source=core_source.replace(kernel_import,'import * as CausalLanguage from "__GG_FRAME_REFERENCE_KERNEL_FILE__";',1)
        core_source=absolute_imports(core_source)
        guest_import="import('./RelationCloudGuestKernel.js')"
        assert core_source.count(guest_import)==1,'CADENCE_SCORE_REFERENCE_GUEST_ANCHOR'
        core_source=core_source.replace(guest_import,'import('+json.dumps((engine_root/'RelationCloudGuestKernel.js').as_uri())+')',1)
        worker_source=(engine_root/'RelationCloudValidationWorker.js').read_text(encoding='utf-8')
        causal_import="import * as CausalCore from './RelationCloudGeometricComputer.js';"
        assert worker_source.count(causal_import)==1,'CADENCE_SCORE_REFERENCE_WORKER_ANCHOR'
        worker_source=worker_source.replace(causal_import,'import * as CausalCore from "__GG_FRAME_REFERENCE_CORE_FILE__";',1)
        worker_source=absolute_imports(worker_source)
        assert not re.search(r"\b(?:from\s+|import\s*\()\s*['\"]\.",kernel_source+core_source+worker_source),'CADENCE_SCORE_REFERENCE_RELATIVE_IMPORT'
        assert sum(len(source.encode('utf-8')) for source in (kernel_source,core_source,worker_source))<=1024*1024,'CADENCE_SCORE_REFERENCE_SOURCE_BUDGET'
        frame_score_reference={'kernel':kernel_source,'core':core_source,'worker':worker_source,
            'scope':'Owned Qt causal-worker reference: retired Core/Kernel cooperative timer fairness, FULL training/scoring output head (full OUTPUT/LOSS/embedding backward, unchanged loss selection and full RMS/backward), and unconditional train-after recomputation. The CURRENT shared Paged foundation, geometry optimization and clone helpers remain active with all current admission/retention/protocol checks. This is not the whole old116 build; Main and any inline fallback keep current production Core.'}

    if scenario=='geometric-frame-rate' and os.environ.get('GG_GEOMETRIC_FRAME_119_REFERENCE')=='1':
        assert frame_score_reference is None,'CADENCE_REFERENCE_MODES_EXCLUSIVE'
        import re
        engine_root=PROJECT/'qml'/'components'/'engine'
        def reference_imports(source):
            return re.sub(r"\bfrom\s+(['\"])(\./[^'\"]+)\1",
                lambda match:'from '+json.dumps((engine_root/match.group(2)).resolve().as_uri()),source)
        register_source=(engine_root/'RelationCloudGeometricRegisters.js').read_text(encoding='utf-8')
        anchor='entry=record.start%2===0?witness(record):null;'
        assert register_source.count(anchor)==1,'CADENCE_119_REGISTER_ANCHOR'
        substitutions=[(anchor,'entry=null;'),
            ('const start=words&&spec.bytes>=4?cursor+cursor%2:cursor;','const start=cursor;'),
            ('while(count<length-at&&count<CHUNK_WORDS){','while(false&&count<length-at&&count<CHUNK_WORDS){')]
        for before,after in substitutions:
            assert register_source.count(before)==1,'CADENCE_119_REGISTER_REFERENCE_ANCHOR'
            register_source=register_source.replace(before,after,1)
        register_source=reference_imports(register_source)
        kernel_source=(engine_root/'RelationCloudCausalLanguage.js').read_text(encoding='utf-8')
        substitutions=[('if(bridge.coordinateWeights)return observed;',''),
            ('const groupCount=groupCounts.get(example.group),fraction=1/(groupCounts.size*groupCount);',
             'const fraction=1/(groupCounts.size*groupCounts.get(example.group));'),
            ('domainGradient[i]+=currentGradient[i]/groupCount;',
             'domainGradient[i]+=currentGradient[i]/groupCounts.get(example.group);')]
        for before,after in substitutions:
            assert kernel_source.count(before)==1,'CADENCE_119_KERNEL_ANCHOR'
            kernel_source=kernel_source.replace(before,after,1)
        register_import="from './RelationCloudGeometricRegisters.js'"
        kernel_source=reference_imports(kernel_source.replace(register_import,'from "__GG_FRAME_REFERENCE_REGISTER_FILE__"'))
        core_source=(engine_root/'RelationCloudGeometricComputer.js').read_text(encoding='utf-8')
        core_source=reference_imports(core_source.replace(register_import,'from "__GG_FRAME_REFERENCE_REGISTER_FILE__"')
            .replace("from './RelationCloudCausalLanguage.js'",'from "__GG_FRAME_REFERENCE_KERNEL_FILE__"'))
        core_source=core_source.replace("import('./RelationCloudGuestKernel.js')",
            'import('+json.dumps((engine_root/'RelationCloudGuestKernel.js').as_uri())+')')
        worker_source=(engine_root/'RelationCloudValidationWorker.js').read_text(encoding='utf-8')
        worker_source=reference_imports(worker_source.replace("from './RelationCloudGeometricComputer.js'",'from "__GG_FRAME_REFERENCE_CORE_FILE__"'))
        frame_score_reference={'register':register_source,'kernel':kernel_source,'core':core_source,'worker':worker_source,
            'scope':'Owned causal-worker reference: patch119 unaligned register allocation, separate physical-page spans, fresh register decoding, full weight numeric scan and per-coefficient domain-count lookup. The unchanged Paged foundation, whole learner, callbacks and all worker/parent admission remain current. Reference sources are bounded owned scratch, never loaded Main.'}

    if frame_task_profile:
        # Test-only outer timing in a real Qt/Chrome worker. All Paged handles
        # still belong to the one original production module. The shim only
        # times yielded promises; a private terminal trace is intercepted by
        # the owned renderer probe before the production protocol reader.
        import re
        engine_root=PROJECT/'qml'/'components'/'engine'
        def task_profile_imports(source):
            return re.sub(r"\bfrom\s+(['\"])(\./[^'\"]+)\1",
                lambda match:'from '+json.dumps((engine_root/match.group(2)).resolve().as_uri()),source)
        task_profile_reference=frame_score_reference is not None
        if frame_score_reference is None:
            register_source=task_profile_imports((engine_root/'RelationCloudGeometricRegisters.js').read_text(encoding='utf-8')
                .replace("from './RelationCloudGeometricComputer.js'",'from "__GG_FRAME_REFERENCE_CORE_FILE__"'))
            kernel_source=task_profile_imports((engine_root/'RelationCloudCausalLanguage.js').read_text(encoding='utf-8')
                .replace("from './RelationCloudGeometricRegisters.js'",'from "__GG_FRAME_REFERENCE_REGISTER_FILE__"'))
            core_source=task_profile_imports((engine_root/'RelationCloudGeometricComputer.js').read_text(encoding='utf-8')
                .replace("from './RelationCloudGeometricRegisters.js'",'from "__GG_FRAME_REFERENCE_REGISTER_FILE__"')
                .replace("from './RelationCloudCausalLanguage.js'",'from "__GG_FRAME_REFERENCE_KERNEL_FILE__"'))
            core_source=core_source.replace("import('./RelationCloudGuestKernel.js')",
                'import('+json.dumps((engine_root/'RelationCloudGuestKernel.js').as_uri())+')')
            worker_source=task_profile_imports((engine_root/'RelationCloudValidationWorker.js').read_text(encoding='utf-8')
                .replace("from './RelationCloudGeometricComputer.js'",'from "__GG_FRAME_REFERENCE_CORE_FILE__"'))
            frame_score_reference={'register':register_source,'kernel':kernel_source,'core':core_source,'worker':worker_source,
                'scope':'Owned current production causal-worker sources with test-only task/stage timing; no retired arithmetic, register, kernel or scheduler substitution. Main uses its ordinary production modules.'}
        paged_url=(engine_root/'RelationCloudPagedGeometry.js').resolve().as_uri()
        task_shim=('import * as actual from '+json.dumps(paged_url)+';export * from '+json.dumps(paged_url)+';\n'+r"""
export function createCooperativeTask(){const task=actual.createCooperativeTask();return {
 async yield(){const trace=globalThis.__ggOwnedTaskTrace,began=performance.now();
  try{return await task.yield();}finally{if(trace&&trace===globalThis.__ggOwnedTaskTrace){
   const ms=performance.now()-began,value=trace.cooperativeWait;value.count++;value.ms+=ms;value.maxMs=Math.max(value.maxMs,ms);}}},
 close:()=>task.close()};}
""")
        for key in ['register','kernel','core']:
            source=frame_score_reference.get(key,'')
            frame_score_reference[key]=source.replace('from '+json.dumps(paged_url),'from "__GG_FRAME_REFERENCE_TASK_FILE__"')
        def timed_stage(source,name,label):
            assert re.search(r'\b(?:async\s+)?function\s+'+re.escape(name)+r'\s*\(',source),'CADENCE_TASK_STAGE_ANCHOR'
            return source+('\n{const original='+name+';'+name+'=async function(...args){const trace=globalThis.__ggOwnedTaskTrace,began=performance.now();'
                +'try{return await original(...args);}finally{if(trace&&trace===globalThis.__ggOwnedTaskTrace){const ms=performance.now()-began,'
                +'value=trace.stages['+json.dumps(label)+']??={count:0,ms:0,maxMs:0};value.count++;value.ms+=ms;value.maxMs=Math.max(value.maxMs,ms);}}};}\n')
        for name in ['cloneModelAsync','languageRead','languageWrite','knowledgeScore','finishCausalOwnedAsync','growCausalLanguageAsync']:
            frame_score_reference['core']=timed_stage(frame_score_reference['core'],name,'core:'+name)
        for name in ['trainBatchAsync','trainBatchFromGradientsAsync','gradientBatchAsync','forwardSelectedAsync']:
            frame_score_reference['kernel']=timed_stage(frame_score_reference['kernel'],name,'kernel:'+name)
        worker_source=frame_score_reference['worker']
        begin_anchor='active=true;const channel=causalDelivery(id,data.observe,causalArrayBytes(sourceModel),resident?data.resident:null);causalChannel=channel;'
        assert worker_source.count(begin_anchor)==1,'CADENCE_TASK_JOB_ENTRY_ANCHOR'
        worker_source=worker_source.replace(begin_anchor,begin_anchor+r"""
        globalThis.__ggOwnedTaskTrace={id,jobKind:data.kind,started:performance.now(),sent:false,stages:{},
            cooperativeWait:{count:0,ms:0,maxMs:0},postTaskWait:{count:0,ms:0,maxMs:0},postTaskPriorities:{},schedulerYieldWait:{count:0,ms:0,maxMs:0}};
""",1)
        admission='checkCausalComputeRequest(data.kind,sourceModel,data.data,data.options);'
        assert worker_source.count(admission)==1,'CADENCE_TASK_ADMISSION_ANCHOR'
        worker_source=worker_source.replace(admission,
            '{const began=performance.now();try{'+admission+'}finally{__ggRecordTaskStage("worker:requestAdmission",performance.now()-began);}}',1)
        for anchor,replacement in [
            ('finish(result){done=true;pending=null;inFlight=null;',
             'finish(result){__ggFinishTaskTrace(id,"result");done=true;pending=null;inFlight=null;'),
            ('fail(error){done=true;pending=null;inFlight=null;',
             'fail(error){__ggFinishTaskTrace(id,"error");done=true;pending=null;inFlight=null;')]:
            assert worker_source.count(anchor)==1,'CADENCE_TASK_TERMINAL_ANCHOR'
            worker_source=worker_source.replace(anchor,replacement,1)
        prelude=r"""
function __ggRecordTaskStage(name,ms){const trace=globalThis.__ggOwnedTaskTrace;if(!trace)return;
 const value=trace.stages[name]??={count:0,ms:0,maxMs:0};value.count++;value.ms+=ms;value.maxMs=Math.max(value.maxMs,ms);}
function __ggFinishTaskTrace(id,terminal){const trace=globalThis.__ggOwnedTaskTrace;if(!trace||trace.id!==id||trace.sent)return;
 trace.sent=true;globalThis.__ggOwnedTaskTrace=null;
 self.postMessage({schema:'gg.test.causal-task-profile.v1',kind:'owned-task-profile',id,trace:{jobKind:trace.jobKind,terminal,
  wallMs:performance.now()-trace.started,stages:trace.stages,cooperativeWait:trace.cooperativeWait,
  postTaskWait:trace.postTaskWait,postTaskPriorities:trace.postTaskPriorities,schedulerYieldWait:trace.schedulerYieldWait}});}
if(globalThis.scheduler){
 const scheduler=globalThis.scheduler,post=scheduler.postTask?.bind(scheduler),nativeYield=scheduler.yield?.bind(scheduler);
 if(post)scheduler.postTask=async function(callback,options){const trace=globalThis.__ggOwnedTaskTrace,began=performance.now();
  try{return await post(callback,options);}finally{if(trace&&trace===globalThis.__ggOwnedTaskTrace){const ms=performance.now()-began,value=trace.postTaskWait;
   value.count++;value.ms+=ms;value.maxMs=Math.max(value.maxMs,ms);const priority=options?.priority??'default';
   trace.postTaskPriorities[priority]=(trace.postTaskPriorities[priority]??0)+1;}}};
 if(nativeYield)scheduler.yield=async function(){const trace=globalThis.__ggOwnedTaskTrace,began=performance.now();
  try{return await nativeYield();}finally{if(trace&&trace===globalThis.__ggOwnedTaskTrace){const ms=performance.now()-began,value=trace.schedulerYieldWait;
   value.count++;value.ms+=ms;value.maxMs=Math.max(value.maxMs,ms);}}};
}
"""
        frame_score_reference['worker']=prelude+worker_source
        frame_score_reference['task']=task_shim
        frame_score_reference['taskProfile']=True
        frame_score_reference['profileReference']=task_profile_reference
        frame_score_reference['scope']+=' Test-only outer Core/kernel stage timing and real Chrome cooperative/postTask/yield promise waits. Scheduler wrappers delegate unchanged priority and callbacks. Wait categories and stages overlap; they are elapsed waits, not physical CPU. One bounded private trace is intercepted before the production client.'
        assert sum(len(frame_score_reference.get(key,'').encode('utf-8')) for key in ['register','kernel','core','worker','task'])<=1024*1024,'CADENCE_TASK_PROFILE_SOURCE_BUDGET'

    class Host(QObject):
        gameEngineCloudCausalFinished = Signal(str, str)
        gameEngineCloudCheckpointReady = Signal(str)

        def __init__(self):
            super().__init__()
            self.causal_session = None
            self.closed_causal_sessions = []
            self.causal_actions = []
            self.causal_completions = []
            self.causal_submissions = {}
            self.causal_transport_profile=_CausalTransportProfile() if frame_main_profile else None
            self.causal_allowed = False
            self.store = CloudStore(Path(os.environ['GG_DESKTOP_STATE_ROOT']) / 'cloud-test-store',
                                    checkpoint_ready=self.gameEngineCloudCheckpointReady.emit)
            if frame_source_file:
                # Opt-in read-only copy of an existing checkpoint. Every write
                # stays inside this test's owned native store/scratch.
                source_path=Path(frame_source_file)
                assert 0<source_path.stat().st_size<=16*1024**2,'CADENCE_SOURCE_FILE_BUDGET'
                source_bytes=source_path.read_bytes()
                admitted=self.store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(source_bytes).decode('ascii')}))
                assert admitted['status']=='PASS',admitted
            elif frame_hidden is not None:
                seed=r"""
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
import * as P from './qml/components/engine/RelationCloudPagedGeometry.js';
import {packModel} from './qml/components/engine/RelationCloudModelCodec.js';
const hidden=Number(process.env.GG_GEOMETRIC_FRAME_HIDDEN??65),context=16,
 pointsPerCloud=Number(process.env.GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD??448);
if(!Number.isInteger(pointsPerCloud)||pointsPerCloud<16||pointsPerCloud*9>8192)throw new Error('CADENCE_FIXTURE_POINT_BUDGET_INVALID');
const scene=S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true}),.2);
if(!Number.isInteger(hidden)||hidden<4||hidden>C.MAX_HIDDEN||C.requiredPoints(hidden,O.OMNI_VOCAB.length,null,context)>scene.geometry.count)
 throw new Error('CADENCE_FIXTURE_WIDTH_EXCEEDS_FIXED_TOPOLOGY');
const model=C.createModel(scene,O.OMNI_VOCAB,{hidden,context,seed:20261204});
let retained=model;
if(process.env.GG_GEOMETRIC_FRAME_FILES==='1'){
 const guest=C.attachGuest(model,Uint8Array.of(0x73,0,0x10,0),{entry:0}),memory=P.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
 try{for(let page=0;page<14;page++)P.write32(memory,C.FILE_MEMORY_START+page*4096,page? page:0x31534647);P.write32(memory,C.FILE_MEMORY_START+4,1);}finally{P.releaseMemory(memory);}
 retained=C.detachGuest(guest);
}
process.stdout.write((await packModel(retained,{label:`Owned${hidden}-neuron cadence fixture`,learningState:O.initSession()})).base64);
"""
                seeded=subprocess.run([shutil.which('node'),'--input-type=module','-e',seed],cwd=PROJECT,capture_output=True,text=True,encoding='utf-8',timeout=15)
                assert seeded.returncode==0,seeded.stderr[-2000:]
                admitted=self.store.request('model-geometric-checkpoint',json.dumps({'file':seeded.stdout}))
                assert admitted['status']=='PASS',admitted
            self.actions = []
            self.gpu_actions = []
            self.gpu_requests = []
            self.gpu_mode = 'valid'
            self.gpu_hash_mode = 'valid'
            self.gpu_hash_requests = []
            self.gpu_runtime_ready = False
            self.gpu_state = {'status': 'IDLE'}
            self.gpu_pending = None
            self.matrix_ready_at = 0
            self.gpu_resident_words = None
            self.gpu_resident_shape = None
            self.gpu_runs = 0
            self.gpu_uploads = 0
            self.gpu_session = CloudGpuSession() if scenario in ('gpu-real','load-real','dynamics-real','ai-continuous-real','matrix-real','geometry-real','neural-real','rotor-real','computer-real') else None
            self.gpu_receipts = []
            if scenario in GUEST_SCENARIOS:
                self.guest_dir=Path(os.environ['GG_DESKTOP_STATE_ROOT'])/'guest-ui-fixture'
                self.guest_asset_dir=self.guest_dir/'assets'
                self.guest_asset_dir.mkdir(parents=True)
                def imm(rd,rs,value,f=0):
                    return (((value&4095)<<20)|(rs<<15)|(f<<12)|(rd<<7)|0x13)&0xffffffff
                def lui(rd,value):
                    return (value&0xfffff000)|(rd<<7)|0x37
                def load(rd,value):
                    return [lui(rd,value+2048),imm(rd,rd,value)]
                def store(base,source,f=2):
                    return (source<<20)|(base<<15)|(f<<12)|0x23
                def jump(offset):
                    return ((((offset>>20)&1)<<31)|(((offset>>1)&1023)<<21)|(((offset>>11)&1)<<20)|(((offset>>12)&255)<<12)|0x6f)&0xffffffff
                # BEQ a0,x0,+12 skips the actual RAM/SB writes on empty polls.
                words=[*load(5,5120),*load(7,4864),imm(17,0,4),0x73,0x00050663,
                       store(5,10),store(7,10,0),*load(10,4864),imm(11,0,2),imm(12,0,1),imm(13,0,8),
                       imm(14,0,0),imm(17,0,2),0x73]
                words.append(jump((4-len(words))*4))
                if scenario.startswith('guest-large-pause'):
                    # The guest itself allocates genuine coordinate RAM of
                    # Doom's observed size. Every page receives a nonzero
                    # word; no fake page counts or host memory are substituted.
                    offset=-8
                    branch=((((offset>>12)&1)<<31)|(((offset>>5)&63)<<25)|(28<<20)|(6<<15)|(6<<12)
                            |(((offset>>1)&15)<<8)|(((offset>>11)&1)<<7)|0x63)&0xffffffff
                    prefix=[*load(6,8192),*load(28,1230*4096),*load(29,4096),imm(30,0,1),
                            store(6,30),(29<<20)|(6<<15)|(6<<7)|0x33,branch]
                    words=prefix+words
                image=bytearray(776)
                struct.pack_into('<'+'I'*len(words),image,0,*words)
                image[768:776]=bytes((255,0,0,255,0,255,0,255))
                asset=b'IWAD'+struct.pack('<II',0,12)
                manifest={'schema':'gg.geometric-guest.image.v1','title':'Owned Qt interface fixture',
                          'isa':'RV32IM','abi':'gg.geometric-guest.ecall.v1','entry':4096,'loadAddress':4096,
                          'ramBytes':16*1024**2,'clockHz':1000000,'imageFile':'doom.bin',
                          'imageBytes':len(image),'sha256':hashlib.sha256(image).hexdigest(),
                          'assetName':'doom1.wad','assetBytes':len(asset),'assetSha256':hashlib.sha256(asset).hexdigest()}
                (self.guest_dir/'doom.bin').write_bytes(image)
                (self.guest_dir/'doom.json').write_text(json.dumps(manifest),encoding='utf-8')
                (self.guest_asset_dir/'doom1.wad').write_bytes(asset)
                kernel=(PROJECT/'qml/components/engine/guest/geometry_cpu.wasm').read_bytes()
                assert 8<=len(kernel)<=1024**2 and kernel.startswith(b'\0asm\1\0\0\0')
                manifest.update(kernelFile='geometry_cpu.wasm',kernelBytes=len(kernel),kernelSha256=hashlib.sha256(kernel).hexdigest())
                (self.guest_dir/'geometry_cpu.wasm').write_bytes(kernel)
                (self.guest_dir/'doom.json').write_text(json.dumps(manifest),encoding='utf-8')

        @Slot(str, str, result=str)
        def gameEngineCloudStorage(self, action, payload):
            self.actions.append(action)
            if scenario in GUEST_SCENARIOS and action=='guest-doom-load':
                from backend.game_engine_guest_assets import load_doom_assets
                return json.dumps(load_doom_assets(self.guest_dir,self.guest_asset_dir))
            began=time.perf_counter();reply=json.dumps(self.store.request(action, payload))
            if scenario=='geometric-frame-rate':
                if not hasattr(self,'storage_timings'):self.storage_timings=[]
                self.storage_timings.append({'action':action,'ms':(time.perf_counter()-began)*1000,
                    'startedMs':began*1000,'endedMs':time.perf_counter()*1000,'status':json.loads(reply).get('status')})
            return reply

        @Slot(str, str, result=str)
        def gameEngineCloudCausal(self, action, payload):
            slot_began=time.perf_counter()
            slot_epoch=time.time_ns()/1000000 if frame_main_profile else None
            self.causal_actions.append(action)
            if os.environ.get('GG_GEOMETRIC_FRAME_NATIVE_CAUSAL') != '1':
                return json.dumps({'status':'UNAVAILABLE','error':'CAUSAL_NATIVE_HOST_UNAVAILABLE'})
            if action == 'open' and payload == '':
                self.causal_allowed = True
                return json.dumps({'status':'PASS'})
            if action == 'close' and payload == '':
                self.causal_allowed = False
                if self.causal_session is not None:
                    self.causal_session.close()
                    self.closed_causal_sessions.append(self.causal_session)
                    self.causal_session = None
                return json.dumps({'status':'PASS'})
            if self.causal_session is None:
                if action == 'cancel':
                    return json.dumps({'status':'PASS'})
                if not self.causal_allowed:
                    return json.dumps({'status':'UNAVAILABLE','error':'CAUSAL_NATIVE_HOST_INACTIVE'})
                from backend.game_engine_cloud_causal import CloudCausalSession
                if CloudCausalSession.parse_submission(payload)[0].get('op') == 'release':
                    return json.dumps({'status':'PASS','result':{'released':True}})
                def complete(identifier, raw):
                    answer = json.loads(raw)
                    submitted = self.causal_submissions.pop(identifier,None)
                    self.causal_completions.append({'status':answer.get('status'),'error':answer.get('error'),
                        'op':submitted[0] if submitted else None,
                        'elapsedMs':(time.perf_counter()-submitted[1])*1000 if submitted else None,
                        'workerMs':answer.get('result',{}).get('result',{}).get('cpuMs')})
                    if self.causal_transport_profile and submitted:
                        completed=time.perf_counter()
                        answer['__ggTestHostTiming']={'slotEpochMs':submitted[2],
                            'completeEpochMs':time.time_ns()/1000000,
                            'slotToCompletionMs':(completed-submitted[1])*1000}
                        encode_began=time.perf_counter()
                        raw=json.dumps(answer,ensure_ascii=False,allow_nan=False,separators=(',',':'))
                        self.causal_transport_profile.add(submitted[3]+':hostTimingEnvelopeEncodeMs',(time.perf_counter()-encode_began)*1000)
                        self.causal_transport_profile.emitted(identifier,submitted[3])
                    self.gameEngineCloudCausalFinished.emit(identifier,raw)
                frozen_binary=os.environ.get('GG_GEOMETRIC_FRAME_NATIVE_BINARY')
                worker_factory=None
                if frozen_binary:
                    from backend.game_engine_adapter_transport import BoundedWorker
                    from backend.platform_support import find_executable
                    binary=Path(frozen_binary).resolve(strict=True)
                    assert binary.suffix=='.node' and 0<binary.stat().st_size<=2*1024**2,'CADENCE_NATIVE_BINARY_BUDGET'
                    class OwnedFrozenWorker(BoundedWorker):
                        def __init__(self):
                            self._start_worker([find_executable('node'),str(PROJECT/'native/cloud-causal/worker.mjs'),str(binary)],os.environ.copy())
                    worker_factory=OwnedFrozenWorker
                self.causal_session = CloudCausalSession(complete,worker_factory=worker_factory)
            if action == 'submit':
                submitted=type(self.causal_session).parse_submission(payload)[0]
                kind=submitted['data'].get('kind',submitted['op'])
                self.causal_submissions[submitted['id']]=(submitted['op'],slot_began,slot_epoch,kind)
            reply=json.dumps(self.causal_session.request(action, payload))
            if self.causal_transport_profile and action=='submit':
                self.causal_transport_profile.add(kind+':hostSubmitSlotMs',(time.perf_counter()-slot_began)*1000)
            return reply

        @Slot(str)
        def gameEngineCloudCausalProfileQml(self,identifier):
            if self.causal_transport_profile:self.causal_transport_profile.qml(identifier)

        @Slot(str, str, result=str)
        def gameEngineCloudGpu(self, action, payload):
            """Finite protocol fixture, never a GPU-performance measurement."""
            self.gpu_actions.append(action)
            if self.gpu_session is not None:
                if action == 'start':
                    request = json.loads(payload)
                    self.gpu_requests.append(request)
                    if request['schema'] == 'gg.cloud-gpu.hash-request.v1':
                        self.gpu_hash_requests.append(request)
                value = self.gpu_session.request(action, payload)
                if action == 'status' and value.get('status') == 'PASS':
                    result = value.get('result', {})
                    receipt = {'status': 'PASS', 'schema': result.get('schema'),
                        'residentAfterProgram': result.get('residentAfterProgram'),
                        'residentAfterJob': result.get('residentAfterJob')}
                    if result.get('schema') in ('gg.cloud-gpu.dynamics-result.v1', 'gg.cloud-gpu.dynamics-result.v2',
                                               'gg.cloud-gpu.ai-result.v1', 'gg.cloud-gpu.ai-result.v2'):
                        receipt.update({key: result.get(key) for key in (
                            'configuration', 'adapter', 'runtime', 'timings', 'backendVerified',
                            'backendMismatches', 'backendVerifyMs', 'dynamicsBuffersRetained',
                            'deviceReleased', 'buffersReleased', 'explicitGpuBufferBytes',
                            'computeDispatchCount', 'tickCount', 'gpuTimingResolved', 'stateReused',
                            'uploadCount', 'cumulativeUploads', 'sessionRuns', 'completedTicks',
                            'dynamicsResidentStateBytes', 'dynamicsAllocatedBytes', 'aiStateRetained',
                            'aiResidentStateBytes', 'aiAllocatedBytes', 'stateUploadCount',
                            'cumulativeStateUploads', 'trainedPatterns', 'neurons', 'factorCount',
                            'factorUploadCount', 'neuralStateRetained', 'neuralResidentStateBytes',
                            'neuralAllocatedBytes', 'neuronUpdates', 'factorWrites', 'changes',
                            'energyBefore', 'energyAfter')})
                    elif result.get('schema') == 'gg.cloud-gpu.rotor-result.v1':
                        receipt.update({key: result.get(key) for key in (
                            'adapter', 'runtime', 'timings', 'backendVerified', 'backendMismatches',
                            'backendVerifyMs', 'stats', 'stateReused', 'stateUploadCount',
                            'stateUploadBytes', 'cumulativeStateUploads', 'sessionRuns',
                            'rotorStateRetained', 'rotorResidentStateBytes', 'rotorAllocatedBytes',
                            'gpuBufferBytes', 'computeDispatchCount', 'temporaryBuffersReleased',
                            'deviceReleased', 'hostTransfersBetweenSteps')})
                    elif result.get('schema') in ('gg.cloud-gpu.matrix-result.v1','gg.cloud-gpu.matrix-result.v2'):
                        receipt.update({key: result.get(key) for key in (
                            'adapter','runtime','backendVerified','backendMismatches',
                            'backendVerifyMs','deviceReleased','buffersReleased','count','channels')})
                    self.gpu_receipts.append(receipt)
                return json.dumps(value)
            if action == 'start':
                request = json.loads(payload)
                self.gpu_requests.append(request)
                if request['schema'] in ('gg.cloud-gpu.matrix-request.v1','gg.cloud-gpu.matrix-request.v2'):
                    from tests.test_game_engine_cloud_matrix_gpu import matrix_passed
                    from backend.game_engine_cloud_matrix import verify_result
                    result = verify_result(request,matrix_passed(request))
                    self.gpu_pending = {'status':'PASS','result':result}
                    self.matrix_ready_at = time.monotonic()+.45
                    self.gpu_state = {'status':'RUNNING'}
                    self.gpu_runtime_ready = True
                    return json.dumps(self.gpu_state)
                if request['schema'] == 'gg.cloud-gpu.hash-request.v1':
                    self.gpu_hash_requests.append(request)
                    if self.gpu_hash_mode == 'unavailable':
                        self.gpu_pending = None
                        self.gpu_state = {'status': 'UNAVAILABLE', 'error': 'FIXTURE_NO_GPU'}
                        return json.dumps(self.gpu_state)
                    messages = [base64.b64decode(value, validate=True) for value in request['messages']]
                    digests = [hashlib.sha256(value).hexdigest() for value in messages]
                    if self.gpu_hash_mode == 'corrupt':
                        digests[-1] = ('1' if digests[-1][0] != '1' else '0') + digests[-1][1:]
                    padded = sum(((len(value) + 9 + 63) // 64) * 64 for value in messages)
                    count = len(messages)
                    result = {
                        'schema': 'gg.cloud-gpu.hash-result.v1', 'status': 'PASS', 'digests': digests,
                        'messageCount': count, 'inputBytes': sum(map(len, messages)), 'paddedBytes': padded,
                        'adapter': {'vendor': 'test-fixture', 'architecture': 'protocol-only', 'fallback': False},
                        'runtime': 'TEST_PROTOCOL_NO_GPU', 'backendVerified': True,
                        'backendMismatches': 0, 'backendVerifyMs': .01,
                        'persistentSession': True, 'residentAfterJob': True,
                        'gpuStateBytes': 4 * len(self.gpu_resident_words or []),
                        'hashBufferBytes': padded + count * 72 + 32,
                        'explicitGpuBufferBytes': padded + count * 72 + 32,
                        'hashBuffersRetained': False, 'borrowedComputeDevice': self.gpu_resident_words is not None,
                        'uploadCount': 2, 'readbackCount': 1, 'gpuTimingResolved': True,
                        'timing': 'GPU_TIMESTAMP_AND_COMPLETED_WALL',
                        'timings': {'adapterMs': 0 if self.gpu_runtime_ready else .1,
                            'allocationMs': .1, 'compileMs': .2, 'uploadMs': .3,
                            'computeWallMs': 2.5, 'readbackMs': .4, 'gpuMs': 2.0,
                            'queryReadbackMs': .1, 'cpuReferenceMs': .5},
                        'correctness': {'mismatches': 0, 'checkedMessages': count},
                    }
                    self.gpu_pending = {'status': 'PASS', 'result': result}
                    self.gpu_state = {'status': 'RUNNING'}
                    return json.dumps(self.gpu_state)
                n = request['pointsPerCloud']
                count = n * request['clouds']
                wire = base64.b64decode(request['words'], validate=True)
                words = list(struct.unpack('<' + 'I' * count, wire))
                shape = (request['clouds'], n, request['phaseBits'])
                reused = shape == self.gpu_resident_shape and words == self.gpu_resident_words
                self.gpu_runs += 1
                self.gpu_uploads += not reused
                mask = (1 << (request['phaseBits'] + 2)) - 1
                schedule = request['steps']
                if request['inverse']:
                    opposite = {'ADD': 'SUB', 'SUB': 'ADD', 'XOR': 'XOR'}
                    schedule = [dict(step, operation=opposite[step['operation']])
                                for step in reversed(schedule)]
                for step in schedule:
                    a, b = step['source'] * n, step['target'] * n
                    for j in range(n):
                        source, target = words[a+j], words[b+j]
                        words[b+j] = ((target + source) & mask if step['operation'] == 'ADD'
                                      else (target - source) & mask if step['operation'] == 'SUB'
                                      else target ^ source)
                if self.gpu_mode == 'corrupt':
                    words[0] ^= 1  # Valid-width but wrong output despite claimed zero errors.
                output = base64.b64encode(struct.pack('<' + 'I' * count, *words)).decode('ascii')
                result = {
                    'schema': 'gg.cloud-gpu.result.v1', 'status': 'PASS', 'words': output,
                    'configuration': {'clouds': request['clouds'], 'pointsPerCloud': n,
                        'phaseBits': request['phaseBits'], 'count': count,
                        'steps': len(schedule), 'inverse': request['inverse']},
                    'adapter': {'vendor': 'test-fixture', 'architecture': 'protocol-only',
                                'fallback': False},
                    'runtime': 'TEST_PROTOCOL_NO_GPU', 'backendVerified': True,
                    'backendMismatches': 0, 'backendVerifyMs': .01,
                    'symbolUpdates': n * len(schedule), 'gpuStateBytes': count * 4,
                    'explicitGpuBufferBytes': count * 12 + 32,
                    'residentDuringProgram': True, 'hostTransfersBetweenSteps': 0,
                    'persistentSession': True, 'residentAfterProgram': True,
                    'stateReused': reused, 'sessionRuns': self.gpu_runs,
                    'cumulativeUploads': self.gpu_uploads,
                    'uploadCount': 0 if reused else 1, 'readbackCount': 2, 'gpuTimingResolved': True,
                    'timing': 'GPU_TIMESTAMP_AND_COMPLETED_WALL',
                    'timings': {'adapterMs': 0 if reused else .1, 'allocationMs': 0 if reused else .1, 'compileMs': .2,
                        'uploadMs': 0 if reused else .3, 'computeWallMs': 2.5, 'readbackMs': .4,
                        'gpuMs': 2.0, 'queryReadbackMs': .1, 'cpuReferenceMs': .5,
                        'auditComputeWallMs': 1.0, 'auditReadbackMs': .2,
                        'auditGpuMs': .8, 'auditQueryReadbackMs': .1},
                    'correctness': {'mismatches': 0, 'inverseMismatches': 0,
                        'untouchedCloudMismatches': 0, 'checkedWords': count,
                        'inverseCheckedWords': count},
                }
                self.gpu_pending = {'status': 'PASS', 'result': result}
                self.gpu_pending_shape = shape
                self.gpu_state = {'status': 'RUNNING'}
                return json.dumps(self.gpu_state)
            if action == 'status':
                if self.gpu_pending is not None and self.gpu_pending['result']['schema'] in ('gg.cloud-gpu.matrix-result.v1','gg.cloud-gpu.matrix-result.v2'):
                    if time.monotonic()>=self.matrix_ready_at:
                        self.gpu_state=self.gpu_pending;self.gpu_pending=None
                    return json.dumps(self.gpu_state)
                hash_pending = (self.gpu_pending is not None and
                    self.gpu_pending['result']['schema'] == 'gg.cloud-gpu.hash-result.v1')
                late = (self.gpu_hash_mode == 'late' or (self.gpu_hash_mode == 'late-manifest'
                    and len(self.gpu_pending['result']['digests']) == 1)) if hash_pending else self.gpu_mode == 'late'
                if not late and self.gpu_pending is not None:
                    self.gpu_state = self.gpu_pending
                    result = self.gpu_pending['result']
                    if not hash_pending:
                        raw = base64.b64decode(result['words'], validate=True)
                        self.gpu_resident_words = list(struct.unpack('<' + 'I' * (len(raw) // 4), raw))
                        self.gpu_resident_shape = self.gpu_pending_shape
                    self.gpu_runtime_ready = True
                    self.gpu_pending = None
                return json.dumps(self.gpu_state)
            if action == 'resident':
                retained = self.gpu_runtime_ready or self.gpu_resident_words is not None
                return json.dumps({'status': 'RESIDENT' if retained else 'IDLE',
                    'resident': retained, 'gpuStateBytes': 4 * len(self.gpu_resident_words or []),
                    'leaseRemainingMs': 60000 if retained else 0})
            if action == 'release':
                self.gpu_resident_words = self.gpu_resident_shape = None
                self.gpu_runtime_ready = False
                self.gpu_runs = self.gpu_uploads = 0
                self.gpu_pending = None
                self.gpu_state = {'status': 'IDLE'}
                return json.dumps({'status': 'IDLE', 'resident': False,
                    'gpuStateBytes': 0, 'leaseRemainingMs': 0})
            if action == 'cancel':
                self.gpu_resident_words = self.gpu_resident_shape = None
                self.gpu_runtime_ready = False
                self.gpu_runs = self.gpu_uploads = 0
                hash_pending = (self.gpu_pending is not None and
                    self.gpu_pending['result']['schema'] == 'gg.cloud-gpu.hash-result.v1')
                late = (self.gpu_hash_mode == 'late' or (self.gpu_hash_mode == 'late-manifest'
                    and len(self.gpu_pending['result']['digests']) == 1)) if hash_pending else self.gpu_mode == 'late'
                if late and self.gpu_pending is not None:
                    # Completion racing cancellation may carry a valid-looking
                    # result; a cancelled client must never commit that output.
                    self.gpu_state = self.gpu_pending
                elif self.gpu_state['status'] == 'RUNNING':
                    self.gpu_state = {'status': 'CANCELLED'}
                self.gpu_pending = None
                return json.dumps(self.gpu_state)
            return json.dumps({'status': 'ERROR', 'error': 'FIXTURE_ACTION_INVALID'})

    QtWebEngineQuick.initialize()
    app = QApplication([])
    if os.name == 'nt':
        font_root = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts'
        for file in ('consola.ttf', 'consolab.ttf'):
            QFontDatabase.addApplicationFont(str(font_root / file))
        QFont.insertSubstitution('monospace', 'Consolas')
        app.setFont(QFont('Consolas'))
    view = QQuickView()
    engine = view.engine()
    warnings = []
    engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    host = Host()
    view.setSource(QUrl.fromLocalFile(str(PROJECT / 'qml/components/GameEngineLogicLab.qml')))
    assert view.status() == QQuickView.Ready, warnings
    root = view.rootObject()
    root.setProperty('surfaceHost', host)
    view.resize(960, 720)
    if scenario=='guest-compositor':
        view.setFlags(Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus)
        available=app.primaryScreen().availableGeometry()
        # A completely nonexposed window gives WebEngine a zero-sized viewport.
        # This small tool window never activates or receives the OS pointer;
        # direct QTest events target only its isolated browser.
        view.resize(640,480)
        view.setPosition(available.right()-640,available.bottom()-480)
    elif frame_host_rhi:
        view.setFlags(Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus|Qt.WindowTransparentForInput)
        available=app.primaryScreen().availableGeometry()
        # Keep the SAME960x720 browser workload but only a2x2 corner exposed.
        # A wholly nonexposed native window may throttle WebEngine. The owned
        # tool cannot activate, accept input, obscure Main or move its pointer.
        # An opt-in diagnostic checks whether the nearly clipped window
        # changes renderer scheduling. It is not a new speedup comparison arm.
        view.setPosition(available.right()-view.width() if frame_host_exposed else available.right()-1,
                         available.bottom()-view.height() if frame_host_exposed else available.bottom()-1)
    view.show()

    def wait_for(check, description, seconds=15):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            value = check()
            if value:
                return value
            if frame_host_rhi or scenario in GUEST_SCENARIOS or scenario in ('load-real','dynamics-real','ai-continuous-real','matrix-real','geometry-real','neural-real','rotor-real','computer-real') or (
                    scenario in ('geometric-frame-rate','geometric-context') and os.environ.get('GG_GEOMETRIC_FRAME_NATIVE_CAUSAL')=='1'):
                # Use the same GIL-releasing Qt exec primitive as the real
                # desktop, rather than starving its native Python GPU thread.
                loop=QEventLoop()
                QTimer.singleShot(20,loop.quit)
                loop.exec()
                continue
            QTest.qWait(20)
            # QTest's nested C++ wait can retain the Python GIL. Yield briefly
            # so the native controller's background verification/scratch walk
            # progresses as it does under the application's normal exec loop.
            time.sleep(.002)
        if description.startswith(('Reloaded coordinate model', 'Shared byte/symbol work')):
            g=status()['geometric']
            work=g.get('service') or {}
            primary=work.get('primary') or {}
            summary=[g.get(k) for k in ('running','ready','steps','sharedFeatures')]
            summary.extend(work.get(k) for k in ('languageTrials','attemptedUpdates','passes','stopReason'))
            summary.extend(primary.get(k) for k in ('passes','attemptedUpdates','running'))
            summary.append(browser_json('document.getElementById("geom-state").textContent.slice(0,100)'))
            raise AssertionError((description,summary))
        raise AssertionError(f'{description}; warnings={warnings}')

    def item(name):
        return root.findChild(QObject, name)

    cpu_profiler=None
    try:
        assert root.property('experiment') == 'cloud'
        assert not item('gameEngineBenchmarkScroll').property('visible')
        assert not root.property('running')
        cloud = wait_for(lambda: item('gameEngineCloudLab'), 'Cloud loader did not create its local wrapper')
        if scenario == 'unavailable':
            wait_for(lambda: cloud.property('failed'), 'Missing WebGL did not produce an explicit error')
            assert cloud.property('errorText')
            assert not cloud.property('ready')
            root.setProperty('experiment', 'relations')
            wait_for(lambda: item('gameEngineCloudLab') is None, 'Leaving cloud did not unload browser')
            assert item('gameEngineBenchmarkScroll').property('visible')
            assert not warnings, warnings
            print('PASS unavailable', flush=True)
            return

        wait_for(lambda: cloud.property('ready'), 'Local WebGL cloud did not become ready')
        browser = wait_for(lambda: item('gameEngineCloudBrowser'), 'Local browser was missing')
        if frame_host_rhi:
            wait_for(lambda:view.isExposed(),'Owned RHI host did not become exposed',5)
            assert view.rendererInterface().graphicsApi()==QSGRendererInterface.GraphicsApi.Direct3D11,'CADENCE_HOST_D3D11_UNAVAILABLE'
            assert not view.isActive() and bool(view.flags()&Qt.WindowDoesNotAcceptFocus),'CADENCE_HOST_TOOK_FOCUS'
        if frame_main_profile or frame_primary_compare or scenario=='geometric':
            from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor
            main_profile_budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve())
            main_profile_budget.__enter__()
            profile_root=main_profile_budget.path/'causal-main-profile'
            profile_root.mkdir()
            redirects={}
            for name,source in main_profile_sources.items():
                target=profile_root/name
                target.write_text(source,encoding='utf-8')
                redirects[(PROJECT/'qml/components/engine'/name).as_uri()]=target.as_uri()
            main_profile_budget.check_budget()
            class MainProfileInterceptor(QWebEngineUrlRequestInterceptor):
                def __init__(self):
                    super().__init__()
                    self.counts={name:0 for name in main_profile_sources}
                def interceptRequest(self,info):
                    original=info.requestUrl().toString()
                    destination=redirects.get(original)
                    if destination:
                        self.counts[Path(QUrl(original).toLocalFile()).name]+=1
                        info.redirect(QUrl(destination))
            main_profile_interceptor=MainProfileInterceptor()
            main_profile_web_profile=browser.property('profile')
            assert callable(getattr(main_profile_web_profile,'setUrlRequestInterceptor',None)),'CADENCE_MAIN_PROFILE_WEB_PROFILE'
            main_profile_web_profile.setUrlRequestInterceptor(main_profile_interceptor)
            # An additional signal observer runs in the SAME QML engine as the
            # production Connections. The opt-in second delivery races the
            # same private pending callback; the WebChannel signal stays live.
            if frame_main_profile:
                engine.evaluate('var __ggCausalTimingHost=null;var __ggCausalTimingObserver=null;var __ggCausalTimingBrowser=null;')
                observer=engine.evaluate('''(function(host,browser,direct){
                    __ggCausalTimingHost=host;
                    __ggCausalTimingBrowser=direct?browser:null;
                    __ggCausalTimingObserver=function(identifier,raw){
                        host.gameEngineCloudCausalProfileQml(identifier);
                        if(direct)try{browser.runJavaScript('if(typeof window.__ggNativeDirectReply==="function")window.__ggNativeDirectReply('
                            +JSON.stringify(identifier)+','+JSON.stringify(raw)+');');}catch(error){}
                    };
                    host.gameEngineCloudCausalFinished.connect(__ggCausalTimingObserver);
                })''').call([engine.newQObject(host),engine.newQObject(browser),engine.toScriptValue(frame_direct_reply)])
                assert not observer.isError(),observer.toString()
            # Keep the original HTML/page URL, WebChannel and every original
            # Core module identity. A fresh document cannot reuse an earlier
            # document's uninstrumented ES module graph.
            cloud.setProperty('ready',False)
            reload_page=engine.evaluate('(function(browser){browser.reload();})')
            reloaded=reload_page.call([engine.newQObject(browser)])
            assert not reloaded.isError(),reloaded.toString()
            wait_for(lambda:cloud.property('ready'),'Owned Main profile page did not become ready',15)
            assert all(main_profile_interceptor.counts.values()),('CADENCE_MAIN_PROFILE_REDIRECT_MISSING',main_profile_interceptor.counts)
        read_browser = engine.evaluate('''(function(browser, script) {
            __ggCloudTestValue = undefined;
            browser.runJavaScript(script, function(value) { __ggCloudTestValue = value; });
        })''')
        engine.evaluate('var __ggCloudTestValue;')

        def browser_json(expression, browser_name='gameEngineCloudBrowser', *, deadline=None):
            current_browser = wait_for(lambda: item(browser_name), 'Local browser was missing')
            call = read_browser.call([engine.newQObject(current_browser),
                                      engine.toScriptValue('JSON.stringify(' + expression + ')')])
            assert not call.isError(), call.toString()
            value = wait_for(lambda: engine.evaluate('__ggCloudTestValue').toString()
                            if not engine.evaluate('__ggCloudTestValue').isUndefined() else None,
                            'Browser did not return JSON', deadline-time.monotonic() if deadline is not None
                            else 120 if scenario.startswith('guest-large-pause') else 5)
            return json.loads(value)

        class OwnedRendererCpuProfile:
            """Optional RAM-only V8 samples from this test's exact renderer."""
            limit=16*1024**2

            def __init__(self):
                from PySide6.QtNetwork import QAbstractSocket, QNetworkProxy
                from PySide6.QtWebSockets import QWebSocket
                import psutil
                target=browser.property('devToolsId')
                pid=int(browser.property('renderProcessPid') or 0)
                assert isinstance(target,str) and 1<=len(target)<=128 and all(c.isalnum() or c in '._-' for c in target),'OWNED_PROFILE_TARGET_INVALID'
                assert pid>0 and os.getpid() in [p.pid for p in psutil.Process(pid).parents()],'OWNED_PROFILE_RENDERER_NOT_DESCENDANT'
                self.renderer_process=psutil.Process(pid)
                self.performance_only=os.environ.get('GG_GEOMETRIC_CPU_PERFORMANCE_ONLY')=='1'
                self.layout_trace=None
                self.layout_invalidations=os.environ.get('GG_GEOMETRIC_CPU_LAYOUT_INVALIDATIONS')=='1'
                assert not self.layout_invalidations or os.environ.get('GG_GEOMETRIC_CPU_LAYOUT_TRACE')=='1','OWNED_INVALIDATIONS_REQUIRE_TRACE'
                if os.environ.get('GG_GEOMETRIC_CPU_LAYOUT_TRACE')=='1':
                    self.layout_trace={'complete':False,'bytes':0,'events':0,'stages':{},'largest':[],
                        'invalidations':{},'invalidationOverflow':0,'invalidationReasons':{},'invalidationReasonOverflow':0,
                        'invalidationCapture':self.layout_invalidations,'invalidationNodeCapacity':8}
                self.os_cpu_start=self.os_cpu_end=None
                self.socket=QWebSocket(parent=browser)
                self.socket.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
                self.socket.setMaxAllowedIncomingFrameSize(self.limit)
                self.socket.setMaxAllowedIncomingMessageSize(self.limit)
                self.reply=None;self.expected=0;self.profile=None;self.raw_bytes=0;self.failure=None;self.clock=None
                self.socket.textMessageReceived.connect(self.received)
                self.socket.open(QUrl(f'ws://127.0.0.1:{cpu_profile_port}/devtools/page/{target}'))
                wait_for(lambda:self.socket.state()==QAbstractSocket.ConnectedState,'OWNED_PROFILE_CONNECT_TIMEOUT',5)
                location=self.evaluate('location.href')
                assert QUrl(location).isLocalFile() and Path(QUrl(location).toLocalFile()).resolve()==(PROJECT/'qml/components/engine/RelationCloud.html').resolve(),'OWNED_PROFILE_PAGE_MISMATCH'
                self.call('Profiler.enable')
                self.call('Profiler.setSamplingInterval',{'interval':1000})
                self.call('Performance.enable',{'timeDomain':'threadTicks'})
                self.performance_start=self.performance_end=None
                self.native_boolean_diagnostic=None
                if os.environ.get('GG_GEOMETRIC_CPU_SKIP_IDENTICAL_BOOLEANS')=='1':
                    self.native_boolean_diagnostic=self.evaluate('''(()=>{
                        const pairs=[[HTMLElement,'hidden'],[HTMLElement,'inert'],
                            ...[HTMLButtonElement,HTMLInputElement,HTMLSelectElement,HTMLTextAreaElement,HTMLFieldSetElement,HTMLOptGroupElement,HTMLOptionElement].map(Type=>[Type,'disabled'])],
                            saved=[],counts={};
                        for(const [Type,key]of pairs){const proto=Type.prototype,d=Object.getOwnPropertyDescriptor(proto,key);
                            if(!d?.get||!d.set||!d.configurable)continue;
                            const row=counts[Type.name+'.'+key]={attempted:0,skipped:0,forwarded:0};saved.push({proto,key,d});
                            Object.defineProperty(proto,key,{...d,set(value){row.attempted++;
                                if(typeof value==='boolean'&&d.get.call(this)===value){row.skipped++;return;}
                                row.forwarded++;return d.set.call(this,value);}});
                        }
                        window.__ggOwnedNativeBoolean={restore(){for(const {proto,key,d}of saved)Object.defineProperty(proto,key,d);
                            delete window.__ggOwnedNativeBoolean;return {counts,restored:true};}};
                        return {properties:saved.length,scope:'Test-only native boolean setter isolation: skip only boolean arguments already equal to the original native getter. No refresh, expression, text, sample, curve or source check skipped. No production proxy.'};
                    })()''')
                    assert self.native_boolean_diagnostic['properties']>=5,'OWNED_BOOLEAN_DIAGNOSTIC_PROPERTIES'
                self.chart_size_diagnostic=None
                if os.environ.get('GG_GEOMETRIC_CPU_PIN_CHART_SIZE')=='1':
                    self.chart_size_diagnostic=self.evaluate('''(()=>{
                        const nodes=[...document.querySelectorAll('.chart-card svg')],
                            containers=[...document.querySelectorAll('.stage,.stage canvas,.telemetry,.chart-card,.chart-card header,.chart-card > small,.chart-card svg')],
                            saved=nodes.map(node=>({node,style:node.getAttribute('style'),box:node.getBoundingClientRect()})),
                            box=node=>{const r=node.getBoundingClientRect();return [r.x,r.y,r.width,r.height];},
                            before=containers.map(box),
                            probe=window.__ggOwnedChartSize={};
                        for(const {node,box:r}of saved){node.style.flex='0 0 auto';node.style.width=r.width+'px';node.style.height=r.height+'px';}
                        const after=containers.map(box);
                        probe.restore=()=>{for(const {node,style}of saved){if(style===null)node.removeAttribute('style');else node.setAttribute('style',style);}
                            delete window.__ggOwnedChartSize;return true;};
                        return {nodes:nodes.length,before,after,
                            scope:'Test-only SVG sizes pinned to their measured boxes in this fixed viewport. Geometry, real data, drawing and cadence unchanged. Not responsive production acceptance.'};
                    })()''')
                    assert self.chart_size_diagnostic['nodes']==3,'OWNED_CHART_SIZE_DIAGNOSTIC_NODES'
                    assert all(abs(a-b)<=.01 for left,right in zip(self.chart_size_diagnostic['before'],self.chart_size_diagnostic['after'])
                               for a,b in zip(left,right)),'OWNED_CHART_SIZE_DIAGNOSTIC_CHANGED_VIEWPORT'
                self.chart_geometry_diagnostic=None
                if os.environ.get('GG_GEOMETRIC_CPU_WITHHOLD_CHART_GEOMETRY')=='1':
                    # Causal isolation only: retain actual work, sample bins,
                    # scale springs, path construction, metadata and cadence.
                    # Withhold only the final chart geometry DOM mutations.
                    # This deliberately blank/stale chart is never an accepted
                    # production speed result or a visual-parity claim.
                    self.chart_geometry_diagnostic=self.evaluate('''(()=>{
                        const nodes=[...document.querySelectorAll('.chart-card svg .chart-series,.chart-card svg .chart-area')],
                            saved=nodes.map(node=>({node,own:Object.getOwnPropertyDescriptor(node,'setAttribute'),original:node.setAttribute})),
                            probe=window.__ggOwnedChartGeometry={withheld:0,nodes:nodes.length};
                        for(const {node,original}of saved)node.setAttribute=function(name,value){
                            if(['d','cx','cy','visibility'].includes(name)){probe.withheld++;return;}
                            return original.call(this,name,value);
                        };
                        probe.restore=()=>{for(const {node,own}of saved){if(own)Object.defineProperty(node,'setAttribute',own);else delete node.setAttribute;}
                            const result={nodes:probe.nodes,withheld:probe.withheld};delete window.__ggOwnedChartGeometry;return result;};
                        return {nodes:nodes.length,scope:'Test-only final SVG path/marker geometry writes withheld; original computation/metadata/cadence retained. Not production acceptance.'};
                    })()''')
                    assert self.chart_geometry_diagnostic['nodes']==9,'OWNED_CHART_GEOMETRY_DIAGNOSTIC_NODES'

            def received(self,raw):
                # QWebSocket rejects oversized messages before this callback.
                if self.failure:return
                size=len(raw.encode('utf-8'))
                if size>self.limit:
                    self.failure='OWNED_PROFILE_MESSAGE_BUDGET';self.socket.abort();return
                try:
                    message=json.loads(raw)
                    if message.get('id')==self.expected:self.reply=message
                    elif message.get('method')=='Profiler.consoleProfileFinished' and message.get('params',{}).get('title')=='owned-geometric-gap':
                        if self.profile is not None:raise ValueError('duplicate profile')
                        self.profile=message['params']['profile'];self.raw_bytes=size
                    elif message.get('method')=='Tracing.dataCollected' and self.layout_trace is not None:
                        trace=self.layout_trace;trace['bytes']+=size
                        if trace['bytes']>self.limit:raise ValueError('layout trace budget')
                        names={'Layout','UpdateLayoutTree','RecalculateStyles','PrePaint','Paint','UpdateLayerTree',
                               'CompositeLayers','FunctionCall','EventDispatch','FireAnimationFrame'}
                        for event in message.get('params',{}).get('value',[]):
                            if self.layout_invalidations and event.get('pid')==self.renderer_process.pid and event.get('name')=='LayoutInvalidationTracking':
                                data=event.get('args',{}).get('data',{});identifier=data.get('nodeId');reason=data.get('reason')
                                if isinstance(identifier,int) and isinstance(reason,str):
                                    import re
                                    reason=reason if re.fullmatch(r'[A-Za-z0-9 _()/.:-]{1,80}',reason) else '<other>'
                                    key=(identifier,reason);rows=trace['invalidations']
                                    reasons=trace['invalidationReasons']
                                    if reason not in reasons and len(reasons)>=16:trace['invalidationReasonOverflow']+=1
                                    else:reasons[reason]=reasons.get(reason,0)+1
                                    if key not in rows and len(rows)>=8:trace['invalidationOverflow']+=1
                                    else:
                                        row=rows.setdefault(key,{'roots':[identifier],'reason':reason,'count':0,
                                            'stack':[str(frame.get('functionName',''))[:64] for frame in data.get('stackTrace',[])[:2]]})
                                        row['count']+=1
                            if event.get('pid')!=self.renderer_process.pid or event.get('ph')!='X' or event.get('name') not in names:continue
                            trace['events']+=1
                            duration=event.get('dur',0)
                            if not isinstance(duration,(int,float)) or not isfinite(duration) or duration<0:raise ValueError('layout duration')
                            row=trace['stages'].setdefault(event['name'],{'count':0,'totalMs':0.,'maxMs':0.})
                            row['count']+=1;row['totalMs']+=duration/1000;row['maxMs']=max(row['maxMs'],duration/1000)
                            if event['name']=='Layout':
                                args=event.get('args',{});begin=args.get('beginData',{});end=args.get('endData',{})
                                roots=[root.get('nodeId') for root in end.get('layoutRoots',[])[:8] if isinstance(root.get('nodeId'),int)]
                                if not roots and isinstance(end.get('rootNode'),int):roots=[end['rootNode']]
                                trace['largest'].append({'durationMs':duration/1000,'dirtyObjects':begin.get('dirtyObjects'),
                                    'totalObjects':begin.get('totalObjects'),'partialLayout':begin.get('partialLayout'),
                                    'roots':roots,'argumentKeys':{'begin':list(begin)[:16],'end':list(end)[:16]},
                                    'stack':[str(frame.get('functionName',''))[:128] for frame in begin.get('stackTrace',args.get('stackTrace',[]))[:4]]})
                                trace['largest'].sort(key=lambda row:row['durationMs'],reverse=True);del trace['largest'][8:]
                    elif message.get('method')=='Tracing.tracingComplete' and self.layout_trace is not None:
                        self.layout_trace['complete']=True
                except (ValueError,TypeError,KeyError):
                    self.failure='OWNED_PROFILE_PROTOCOL_INVALID';self.socket.abort()

            def call(self,method,params=None):
                self.expected+=1;self.reply=None
                self.socket.sendTextMessage(json.dumps({'id':self.expected,'method':method,'params':params or {}}))
                wait_for(lambda:self.reply is not None or self.failure,'OWNED_PROFILE_REPLY_TIMEOUT',8)
                assert self.failure is None,self.failure
                assert 'error' not in self.reply,'OWNED_PROFILE_COMMAND_FAILED'
                return self.reply.get('result',{})

            def evaluate(self,expression):
                reply=self.call('Runtime.evaluate',{'expression':expression,'returnByValue':True})
                assert 'exceptionDetails' not in reply,'OWNED_PROFILE_EVALUATION_FAILED'
                return reply.get('result',{}).get('value')

            def start(self):
                if self.performance_only:return
                # Console profiling brackets both V8 timestamps with renderer
                # performance.now(), avoiding a guessed cross-process clock.
                # The 55s timer leaves room below the hard60s capture budget.
                self.evaluate('''(()=>{
                    const c=window.__ggOwnedCpuClock={};
                    c.stop=()=>{if(c.end)return;const before=performance.now();console.profileEnd('owned-geometric-gap');c.end={before,after:performance.now()};};
                    const before=performance.now();console.profile('owned-geometric-gap');c.start={before,after:performance.now()};
                    c.timer=setTimeout(c.stop,55000);return true;
                })()''')

            def os_cpu_snapshot(self):
                # Read only the already verified owned renderer. OS CPU time
                # distinguishes actual thread execution from unattributed V8
                # '(program)' samples without guessing a CDP clock mapping.
                process=self.renderer_process
                cpu=process.cpu_times();threads=process.threads()
                names={}
                if os.name=='nt':
                    import ctypes
                    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
                    describe=getattr(kernel,'GetThreadDescription',None)
                    if describe is not None:
                        kernel.OpenThread.argtypes=[ctypes.c_ulong,ctypes.c_int,ctypes.c_ulong];kernel.OpenThread.restype=ctypes.c_void_p
                        kernel.GetProcessIdOfThread.argtypes=[ctypes.c_void_p];kernel.GetProcessIdOfThread.restype=ctypes.c_ulong
                        kernel.CloseHandle.argtypes=[ctypes.c_void_p];kernel.CloseHandle.restype=ctypes.c_int
                        kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
                        describe.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_void_p)];describe.restype=ctypes.c_long
                        roles=('CrRendererMain','Chrome_ChildIOThread','Compositor','DedicatedWorker thread','WorkerThread',
                               'ThreadPoolForegroundWorker','ThreadPoolBackgroundWorker','ThreadPoolSingleThread',
                               'V8 HelperThread','V8WorkerThread','WebCrypto','VizCompositorThread')
                        for row in threads[:128]:
                            handle=kernel.OpenThread(0x0800,False,row.id)
                            if not handle:continue
                            value=ctypes.c_void_p()
                            try:
                                if kernel.GetProcessIdOfThread(handle)==process.pid and describe(handle,ctypes.byref(value))>=0 and value.value:
                                    name=ctypes.wstring_at(value.value)
                                    names[row.id]=next((role for role in roles if name.startswith(role)),'<unclassified>')
                            finally:
                                if value.value:kernel.LocalFree(value.value)
                                kernel.CloseHandle(handle)
                return {'at':time.perf_counter(),'process':cpu.user+cpu.system,
                        'threads':{row.id:row.user_time+row.system_time for row in threads},'roles':names}

            def os_cpu_begin(self):
                if self.layout_trace is not None:
                    self.call('Tracing.start',{'categories':'-*,devtools.timeline'+(',disabled-by-default-devtools.timeline.invalidationTracking' if self.layout_invalidations else ''),
                        'transferMode':'ReportEvents','options':'record-as-much-as-possible'})
                self.performance_start=self.call('Performance.getMetrics').get('metrics',[])
                self.os_cpu_start=self.os_cpu_snapshot()

            def os_cpu_finish(self):
                self.os_cpu_end=self.os_cpu_snapshot()
                self.performance_end=self.call('Performance.getMetrics').get('metrics',[])
                if self.native_boolean_diagnostic is not None:
                    self.native_boolean_diagnostic.update(self.evaluate('window.__ggOwnedNativeBoolean.restore()'))
                if self.chart_geometry_diagnostic is not None:
                    self.chart_geometry_diagnostic.update(self.evaluate('window.__ggOwnedChartGeometry.restore()'))
                if self.chart_size_diagnostic is not None:
                    self.chart_size_diagnostic['restored']=self.evaluate('window.__ggOwnedChartSize.restore()')
                if self.layout_trace is not None:
                    self.call('Tracing.end')
                    wait_for(lambda:self.layout_trace['complete'] or self.failure,'OWNED_LAYOUT_TRACE_TIMEOUT',8)
                    assert self.failure is None,self.failure
                    import re
                    root_descriptions={}
                    self.layout_trace['invalidations']=sorted(self.layout_trace['invalidations'].values(),key=lambda row:row['count'],reverse=True)
                    for row in [*self.layout_trace['largest'],*self.layout_trace['invalidations']]:
                        descriptions=[]
                        for identifier in row.pop('roots'):
                            if identifier in root_descriptions:
                                descriptions.append(root_descriptions[identifier]);continue
                            candidates=[]
                            for key in ('nodeId','backendNodeId'):
                                try:
                                    node=self.call('DOM.describeNode',{key:identifier}).get('node',{})
                                    if node:candidates.append(node)
                                except AssertionError:pass
                            # Trace schemas vary. Do not select an arbitrary
                            # node if two valid ID namespaces disagree.
                            if len({node.get('backendNodeId') for node in candidates})!=1:
                                description={'tag':'UNKNOWN','reason':'TRACE_NODE_NAMESPACE_UNRESOLVED_OR_AMBIGUOUS'}
                                root_descriptions[identifier]=description;descriptions.append(description);continue
                            node=candidates[0]
                            attrs=node.get('attributes',[]);attrs=dict(zip(attrs[::2],attrs[1::2]))
                            description={'tag':node.get('nodeName','UNKNOWN'),
                                **{key:attrs[key] for key in ('id','class') if isinstance(attrs.get(key),str) and re.fullmatch(r'[A-Za-z0-9_ .:-]{1,100}',attrs[key])}}
                            root_descriptions[identifier]=description;descriptions.append(description)
                        row['layoutRoots']=descriptions
                    self.layout_trace['scope']='Owned renderer PID, all threads; fixed event-name aggregates and top8 Layout intervals. Optional invalidation counts retain the FIRST8 node/reason pairs and FIRST16 reasons; overflow is explicit, node counts are not a global ranking. Nested categories overlap: do not sum totals. Trace brackets include adjacent CDP requests. No raw events/DOM IDs retained; ambiguous root IDs remain UNKNOWN.'

            def os_cpu_summary(self):
                before,after=self.os_cpu_start,self.os_cpu_end
                if before is None or after is None:return {'measured':False}
                duration=(after['at']-before['at'])*1000
                cpu=(after['process']-before['process'])*1000
                matched=sorted(((value-before['threads'][key])*1000 for key,value in after['threads'].items()
                                if key in before['threads']),reverse=True)
                by_role={}
                for key,value in after['threads'].items():
                    if key not in before['threads']:continue
                    role=after['roles'].get(key,before['roles'].get(key,'<unclassified>'))
                    by_role[role]=by_role.get(role,0)+(value-before['threads'][key])*1000
                metric_names={'Timestamp','ThreadTime','ProcessTime','TaskDuration','ScriptDuration','LayoutDuration',
                              'RecalcStyleDuration','V8CompileDuration','LayoutCount','RecalcStyleCount'}
                metric_before={row['name']:row['value'] for row in self.performance_start if row.get('name') in metric_names}
                metric_after={row['name']:row['value'] for row in self.performance_end if row.get('name') in metric_names}
                metric_delta={name:metric_after[name]-value for name,value in metric_before.items() if name in metric_after}
                assert all(isinstance(value,(int,float)) and isfinite(value) for value in metric_delta.values()),'OWNED_PERFORMANCE_METRIC_INVALID'
                assert duration>0 and cpu>=0 and all(value>=0 for value in matched),'OWNED_RENDERER_CPU_INVALID'
                return {'measured':True,'windowMs':round(duration,3),'processCpuMs':round(cpu,3),
                        'singleCoreEquivalent':round(cpu/duration,4),
                        'matchedThreads':len(matched),'startedThreads':len(after['threads'].keys()-before['threads'].keys()),
                        'exitedThreads':len(before['threads'].keys()-after['threads'].keys()),
                        'largestMatchedThreadCpuMs':[round(value,3) for value in matched[:8]],
                        'matchedThreadRoleCpuMs':{role:round(value,3) for role,value in by_role.items()},
                        'cdpThreadTickMetricDelta':{name:round(value,6) for name,value in metric_delta.items()},
                        'chartGeometryDiagnostic':self.chart_geometry_diagnostic,
                        'chartSizeDiagnostic':self.chart_size_diagnostic,
                        'nativeBooleanDiagnostic':self.native_boolean_diagnostic,
                        'layoutTraceDiagnostic':self.layout_trace,
                        'cdpMetricScope':'CDP Performance domain with threadTicks; counter differences bracket the OS samples through two debugger requests. Duration/Time/Timestamp values are seconds, Count values counts. Categories may overlap; do not sum them or align individual gaps with these aggregates.',
                        'scope':'Read-only OS user+kernel CPU deltas for the verified owned Chromium renderer over the measured Qt loop. Process total covers all renderer threads; optional role totals use a fixed Windows thread-description whitelist. Unknown roles remain unclassified. Not Node/Host/GPU or gap attribution. Thread IDs/descriptions are not retained.'}

            def stop(self):
                if self.performance_only:return
                self.clock=self.evaluate('''(()=>{const c=window.__ggOwnedCpuClock;clearTimeout(c.timer);c.stop();
                    const clock={start:c.start,end:c.end};delete window.__ggOwnedCpuClock;return clock;})()''')
                wait_for(lambda:self.profile is not None or self.failure,'OWNED_PROFILE_RESULT_TIMEOUT',8)
                assert self.failure is None,self.failure

            def summarize(self,window_start,gaps):
                if self.performance_only:
                    return {'v8Sampling':False,'rendererOsCpu':self.os_cpu_summary(),
                        'scope':'Owned renderer OS CPU and CDP Performance counters only. Optional bounded layout trace. No V8 sampling or per-gap stack attribution.'}
                p=self.profile;clock=self.clock;samples=p.get('samples',[]);deltas=p.get('timeDeltas',[])
                assert len(samples)==len(deltas)<=100000,'OWNED_PROFILE_SAMPLE_BUDGET'
                start=p['startTime']/1000;end=p['endTime']/1000
                assert 0<end-start<=60000,'OWNED_PROFILE_TIME_BUDGET'
                # Allow .25ms for performance.now() timer quantization. Only
                # the intersecting start/end brackets authorize gap alignment.
                start_low=clock['start']['before']-start;start_high=clock['start']['after']-start
                end_low=clock['end']['before']-end;end_high=clock['end']['after']-end
                raw_low=max(start_low,end_low);raw_high=min(start_high,end_high)
                low=raw_low-.25;high=raw_high+.25
                mapped=low<=high and high-low<=5;offset=(low+high)/2
                clock_summary={'valid':mapped,'reason':'VALID' if mapped else 'OFFSET_BRACKETS_DISJOINT' if low>high else 'OFFSET_BRACKETS_TOO_WIDE',
                    'uncertaintyMs':round(high-low,3) if mapped else None,
                    'startBracketMs':round(start_high-start_low,3),'endBracketMs':round(end_high-end_low,3),
                    'offsetMidpointDisagreementMs':round((end_low+end_high-start_low-start_high)/2,3),
                    'offsetBracketSeparationMs':round(max(0,raw_low-raw_high),3),'offsetBracketIntersectionMs':round(max(0,raw_high-raw_low),3),
                    'rendererElapsedBracketMs':[round(clock['end']['before']-clock['start']['after'],3),round(clock['end']['after']-clock['start']['before'],3)]}
                nodes={node['id']:node.get('callFrame',{}) for node in p['nodes']};totals={};segments=[];at=start;largest_delta=0
                for sample,delta in zip(samples,deltas):
                    assert isinstance(delta,(int,float)) and isfinite(delta) and delta>=0,'OWNED_PROFILE_DELTA_INVALID'
                    step=delta/1000;at+=step;largest_delta=max(largest_delta,step)
                    frame=nodes.get(sample,{});name=frame.get('functionName') or '<anonymous>';url=frame.get('url','')
                    kind=('gc' if name=='(garbage collector)' else 'idle' if name=='(idle)' else
                          'javascript' if url and not name.startswith('(') else 'nativeOrUnknown')
                    file=Path(QUrl(url).toLocalFile()).name if QUrl(url).isLocalFile() else '<native-or-runtime>'
                    key=(name[:96],file[:96],frame.get('lineNumber',-1)+1)
                    # Sampling delays can include descheduling. Never charge a
                    # long unsampled wall interval to one stale JS/GC stack.
                    weight=min(step,2.0);row=totals.setdefault(key,{'samples':0,'sampledSelfMs':0.0,'kind':kind})
                    row['samples']+=1;row['sampledSelfMs']+=weight
                    if mapped:segments.append((max(start,at-weight)+offset,min(end,at)+offset,kind,key))
                top=lambda rows,limit:[dict(function=key[0],file=key[1],line=key[2],**{k:round(v,3) if isinstance(v,float) else v for k,v in value.items()})
                    for key,value in sorted(rows.items(),key=lambda item:item[1]['sampledSelfMs'],reverse=True)[:limit]]
                attribution=[]
                if mapped:
                    for gap in gaps:
                        begin=window_start+gap['atMs'];finish=begin+gap['ms'];buckets={k:0.0 for k in ('javascript','gc','idle','nativeOrUnknown')};functions={}
                        for left,right,kind,key in segments:
                            overlap=max(0,min(finish,right)-max(begin,left))
                            if overlap:
                                buckets[kind]+=overlap;row=functions.setdefault(key,{'sampledSelfMs':0.0,'kind':kind});row['sampledSelfMs']+=overlap
                        coverage=max(0,min(finish,end+offset)-max(begin,start+offset));sampled=sum(buckets.values())
                        attribution.append({'atMs':round(gap['atMs'],3),'gapMs':round(gap['ms'],3),'profiledOverlapMs':round(coverage,3),
                            'profilerStopOverlapMs':round(max(0,min(finish,clock['end']['after'])-max(begin,clock['end']['before'])),3),
                            'sampledMs':{key:round(value,3) for key,value in buckets.items()},'unsampledOrOutsideProfileMs':round(max(0,gap['ms']-sampled),3),'topFunctions':top(functions,3)})
                summary={'durationMs':round(end-start,3),'sampleCount':len(samples),'serializedBytes':self.raw_bytes,'samplingIntervalUs':1000,
                    'profilerStopMs':round(clock['end']['after']-clock['end']['before'],3),
                    'firstSampleDeltaMs':round(deltas[0]/1000,3) if deltas else None,
                    'largestSampleDeltaMs':round(largest_delta,3),'clockMapping':clock_summary,
                    'topFunctions':top(totals,12),'largestFreshGapSamples':attribution,
                    'rendererOsCpu':self.os_cpu_summary(),
                    'scope':'Owned test renderer only;1ms V8 stack samples, estimated self time capped at2ms per sample. GC/JS/idle are sampled stack labels; native and missed sampling remain unattributed. Idle or absent samples do not establish OS descheduling.55s automatic stop can perturb a longer measured window; stop overlap reported. Gap alignment only when both renderer clock brackets agree; no raw profile retained.'}
                self.profile=None
                return summary

            def close(self):
                if self.native_boolean_diagnostic is not None and not self.native_boolean_diagnostic.get('restored') and self.failure is None:
                    try:self.native_boolean_diagnostic.update(self.evaluate('window.__ggOwnedNativeBoolean?.restore()??{}'))
                    except (AssertionError,RuntimeError):pass
                if self.chart_size_diagnostic is not None and not self.chart_size_diagnostic.get('restored') and self.failure is None:
                    try:self.chart_size_diagnostic['restored']=self.evaluate('window.__ggOwnedChartSize?.restore()??false')
                    except (AssertionError,RuntimeError):pass
                if self.layout_trace is not None and not self.layout_trace['complete'] and self.failure is None:
                    # End a partially started optional trace before the
                    # fixture drains native/checkpoint jobs on an error path.
                    try:
                        from PySide6.QtNetwork import QAbstractSocket
                        if self.socket.state()==QAbstractSocket.ConnectedState:
                            self.call('Tracing.end')
                            wait_for(lambda:self.layout_trace['complete'] or self.failure,'OWNED_LAYOUT_TRACE_CLOSE_TIMEOUT',3)
                    except (AssertionError,RuntimeError):pass
                self.socket.abort();self.reply=None;self.profile=None

        def status():
            return browser_json('window.ggRelationCloud.status()')

        def program_requests():
            return [request for request in host.gpu_requests
                    if request['schema'] == 'gg.cloud-gpu.request.v1']

        def click_dom(selector):
            """Use the real Qt pointer for dashboard navigation and controls."""
            if frame_host_rhi:
                # This opt-in performance comparison tests the SAME handler,
                # not physical input. Never send QTest/desktop input to the
                # tiny exposed nonactivating hardware-host window.
                result=browser_json('''(()=>{const element=document.querySelector('''+json.dumps(selector)+''');
                    if(!element||element.disabled)throw Error('Control missing or disabled');element.click();return true;})()''')
                assert result is True
                return
            expression = '''(() => {
                const element = document.querySelector(''' + json.dumps(selector) + ''');
                if (!element) throw new Error('Control missing');
                element.scrollIntoView({block: 'nearest', inline: 'nearest'});
                const r = element.getBoundingClientRect();
                return {x: r.left + r.width / 2, y: r.top + r.height / 2,
                        w: r.width, h: r.height, width: innerWidth, height: innerHeight};
            })()'''
            point = browser_json(expression)
            assert point['w'] > 0 and point['h'] > 0, (selector, point)
            assert 0 <= point['x'] <= point['width'] and 0 <= point['y'] <= point['height'], (selector, point)
            current_browser = item('gameEngineCloudBrowser')
            target = current_browser.mapToScene(QPointF(
                point['x'] * current_browser.width() / point['width'],
                point['y'] * current_browser.height() / point['height'],
            )).toPoint()
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, target)
            QTest.qWait(30)

        def activate_tool(key):
            # The original controls remain available through Advanced. Open
            # that inspector with the real pointer before exercising its tabs.
            if browser_json('document.getElementById("section-advanced").getAttribute("aria-selected")') != 'true':
                click_dom('#section-advanced')
            click_dom('[data-tool="' + key + '"]')
            assert browser_json('''(() => {
                const tab = document.querySelector('[data-tool="''' + key + '''"]');
                const panel = document.getElementById('tool-''' + key + '''');
                return tab.getAttribute('aria-selected') === 'true' && !panel.hidden
                    && getComputedStyle(panel).display !== 'none';
            })()'''), key

        def browser_async(expression, seconds=8):
            browser_json('''(() => {
                window.__ggCloudAsync = {done: false};
                (async () => {
                    try {
                        const value = await (''' + expression + ''');
                        window.__ggCloudAsync = {done: true, ok: true, value};
                    } catch (error) {
                        window.__ggCloudAsync = {done: true, ok: false, error: String(error.message || error), stack:String(error.stack||'').slice(0,2000)};
                    }
                })();
                return true;
            })()''')
            result = wait_for(lambda: browser_json('window.__ggCloudAsync')
                              if browser_json('window.__ggCloudAsync.done') else None,
                              'Asynchronous cloud API did not finish', seconds)
            return result

        def wait_model_lookup():
            wait_for(lambda:not status()['geometric']['running'] and status()['geometric']['ready'],
                     'Initial geometric model lookup did not settle',10)
            if scenario in ('geometric','geometric-facts','geometric-context','geometric-frame-rate','geometric-migration','processor','prepared','parallel-validation') or scenario in GUEST_SCENARIOS:
                return
            # Retained diagnostics are deliberately selected; the normal
            # entry point is now the coordinate-authoritative computer.
            if status()['computer']['task']=='geometric':
                browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:256,phaseBits:6,layout:"central",distribution:"volume"})')
                browser_json('window.ggRelationCloud.configureComputer({task:"language",engine:"auto",budgetSeconds:0})')
                # Resume is read-only for a missing legacy slot. The retained
                # diagnostic tests count their own subsequent save effects.
                restored=browser_async('window.ggRelationCloud.resumeOmni()')
                assert restored['ok'],restored
            try:
                wait_for(lambda: not status()['language']['running']
                         and (status()['language'].get('omni') or {}).get('resumed'),
                         'Initial model lookup did not settle', 8)
            except AssertionError as error:
                raise AssertionError((str(error), status()['language'], host.actions)) from error

        if scenario=='omni-field':
            wait_for(lambda:status()['geometric']['ready'] and status().get('omniCloud'),'Omni did not bind')
            wait_for(lambda:status()['frames']>0,'Missing cloud frame')
            first=status()['omniCloud']
            assert first['points']==status()['pointCount'] and first['neurons']==186,first
            assert first['links']>first['drawnLinks']>0,first
            browser_json("(document.getElementById('computer-start').click(),true)")
            browser_json('window.ggRelationCloud.setWorkMotionEnabled(true)')
            wait_for(lambda:status()['omniCloud']['neurons']>186,'No visible new neurons',20)
            wait_for(lambda:status()['omniCloud']['pulseTime']>.1,'Pulse clock stalled')
            browser_json('window.ggRelationCloud.setWorkMotionEnabled(false)')
            frozen=status()['omniCloud']['pulseTime']
            mark=status()['frames']
            wait_for(lambda:status()['frames']>mark+2,'No new computations')
            assert status()['omniCloud']['pulseTime']==frozen
            browser_json('window.ggRelationCloud.setWorkMotionEnabled(true)')
            wait_for(lambda:status()['omniCloud']['pulseTime']>frozen,'No pulse on resume')
            wait_for(lambda:browser_json("document.querySelector('.legend.pulse-legend')!==null"),
                     'Missing signed pulse legend')
            motion=browser_async('''(async()=>{
                const input=document.getElementById('geom-context-prompt');
                input.value='/hjärna';
                input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
                const dialog=document.querySelector('dialog[open]');
                try {
                    const [nodes,film]=dialog.querySelectorAll('canvas');
                    if(!nodes||!film||film.style.pointerEvents!=='none')return false;
                    const image=()=>film.getContext('2d').getImageData(0,0,film.width,film.height).data;
                    const pixels=image();
                    await new Promise(resolve=>setTimeout(resolve,240));
                    const next=image();
                    return pixels.some(c=>c>0)&&next.some((c,i)=>c!==pixels[i]);
                }finally{dialog.close();}
            })()''')
            assert motion['ok'] and motion['value'],motion
            result=browser_json('''(()=>{
                const el=id=>document.getElementById(id),input=el('geom-context-prompt');
                function send(q){
                    input.value=q;
                    input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
                }
                send('/sök waterAt');
                send('/omni vind 4 -2');
                send('//SELFDEV');
                send('/områden');
                input.value='behåll utkast';
                el('work-summary').click();
                const chat=el('qwen-log').textContent,log=el('work-log');
                return [chat.includes('Thermodynamics'),chat.includes('rätt av 96'),
                    chat.includes('starkaste axel'),input.value==='behåll utkast',
                    log.textContent.includes('Index · RelationCloud'),!!log.querySelector('details'),
                    log.textContent.includes('Eget svar'),log.clientHeight>0,
                    el('qwen-log').clientHeight>0,el('stream-work').offsetHeight>0];
            })()''')
            assert all(result),result
            if os.environ.get('GG_TEST_AQUARIUS')=='1':
                result=browser_async('''(async()=>{
                    const input=document.getElementById('geom-context-prompt'),chat=document.getElementById('qwen-log');
                    async function query(text,pattern){
                        input.value=text;
                        input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
                        for(let i=0;i<120;i++){
                            if(pattern.test(chat.lastElementChild.textContent))return;
                            await new Promise(r=>setTimeout(r,25));
                        }
                        throw Error(chat.lastElementChild.textContent.slice(0,200));
                    }
                    await query('/softspace',/Pbit och XYZ/);
                    if(!chat.lastElementChild.textContent.includes('Qbit · tritkodning'))return false;
                    await query('/softspace sida 0',/512 av 512/);
                    await query('/qbit bell',/4096 byte verifierade/);
                    if(!chat.querySelector('canvas')||!chat.querySelector('.colony-picks'))return false;
                    await query('/qbit ångra',/1 grind ·/);
                    await query('/softspace spara @pi 8193',/SOFTSPACE · 10/);
                    await query('/softspace läs',/@pi 8193/);
                    await query('/brot julia',/Brot · julia/);
                    return chat.querySelectorAll('canvas').length===1;
                })()''',15)
                assert result['ok'] and result['value'],result
            browser_json("(document.getElementById('computer-pause').click(),true)")
            wait_for(lambda:not status()['computer']['active'],'Pause not settled',20)
            wait_for(lambda: browser_json("document.getElementById('work-log').textContent.includes('Paus · sedan start')"),
                     'No pause summary')
            assert browser_json('''(()=>{
                document.getElementById('qwen-clear').click();
                return document.getElementById('stream-work').hidden&&
                    !document.getElementById('work-log').childElementCount;
            })()''')
            frozen=status()['omniCloud']['pulseTime']
            QTest.qWait(175)
            assert status()['omniCloud']['pulseTime']==frozen
            browser_json("window.ggRelationCloud.configure({clouds:9,pointsPerCloud:736,phaseBits:6,layout:'central',distribution:'volume'})")
            wait_for(lambda: (status().get('omniCloud') or {}).get('points')==6624,'No full field')
            view_data=status()['omniCloud']
            assert view_data['neurons']>186 and view_data['trits']==3072+(view_data['neurons']-173)*64,view_data
            assert 0<=view_data['point']<6624 and view_data['connections']>0
            browser_json("(document.getElementById('links').click(),true)")
            wait_for(lambda:not status()['omniCloud']['drawnLinks'],'Connections still visible')
            browser_json("(document.getElementById('links').click(),true)")
            wait_for(lambda:status()['omniCloud']['drawnLinks']>0,'Connections not restored')
            assert browser_json("document.getElementById('omni-probe').textContent")
            assert not warnings,warnings
            print('PASS omni-field',flush=True)
            return
        wait_model_lookup()
        initial = status()
        assert initial['ready'], initial
        wait_for(lambda: status()['frames'] > 0, 'Three.js did not render a frame')
        assert status()['drawCalls'] > 0, status()
        expected_points=9*frame_points_per_cloud if frame_hidden is not None else 2304
        assert initial['pointCount'] == expected_points and initial['clouds'] == 9, initial
        assert initial['bytes']['typedArrayBytes'] > initial['bytes']['packedPayloadBytes'], initial
        assert initial['renderBytes'] > 0, initial
        assert browser_json('document.querySelectorAll("canvas").length') == 1
        assert browser_json('document.getElementById("guest-screen")===null')

        if scenario not in ('geometric','geometric-facts','geometric-context','geometric-frame-rate','geometric-migration','processor','prepared','parallel-validation','omni', 'computer', 'computer-real','continuous','learning-motion') and scenario not in GUEST_SCENARIOS:
            # These scenarios exercise retained diagnostic implementations.
            # Select their old starting conditions explicitly; normal entry
            # now belongs to the single Omni model tested below.
            diagnostic = browser_async('window.ggRelationCloud.configureLanguage({curriculum:"text",hidden:16})')
            assert diagnostic['ok'], diagnostic
            browser_json('window.ggRelationCloud.selectAIKind("scalable")')
            browser_json('window.ggRelationCloud.configureComputer({task:"rotor",engine:"auto",budgetSeconds:10})')
            activate_tool('point')
            initial = status()

        if scenario.startswith('guest-large-pause'):
            from backend.game_engine_model_store import validate_model_file
            material=browser_async('window.ggRelationCloud.addGeometricMaterial("Samma modell behålls när stort arbetsminne pausas.")')
            assert material['ok'],material
            replay=browser_json('window.ggRelationCloud.geometricSession()')
            learned=browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),s=C.inspect(window.ggRelationCloud.geometricModel());
                return Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(s[k])]));
            })()''')['value']
            click_dom('#geom-doom-load')
            wait_for(lambda:status()['geometricGuest']['frameSequence']>=2,'Large guest did not reach its real frame loop',30)
            wait_for(lambda:(status()['geometric'].get('pagedMemory') or {}).get('allocatedPages')==1229,
                     'Guest did not allocate the required coordinate pages',8)
            browser_json('''(()=>{window.__pauseHeart={ticks:0,last:performance.now(),maxGap:0};
                window.__pauseHeartTimer=setInterval(()=>{const h=window.__pauseHeart,t=performance.now();
                h.maxGap=Math.max(h.maxGap,t-h.last);h.last=t;h.ticks++;},5);return true;})()''')
            pause_began=time.monotonic();click_dom('#computer-pause')
            wait_for(lambda:not status()['computer']['active'] and not status()['geometric']['running'],
                     'Large guest pause did not complete its native checkpoint',100)
            pause_ms=(time.monotonic()-pause_began)*1000
            heart=browser_json('(()=>{clearInterval(window.__pauseHeartTimer);const h=window.__pauseHeart;h.maxGap=Math.max(h.maxGap,performance.now()-h.last);return h;})()')
            model_root=host.store.root.with_name(host.store.root.name+'-models')
            checkpoint=model_root/'geometric-checkpoint.ggmodel';raw=checkpoint.read_bytes();native=validate_model_file(raw)
            assert native['allocatedPages']==1229,native
            assert browser_json('window.ggRelationCloud.geometricSession()')==replay
            exact_reload=False;continued=False
            if scenario=='guest-large-pause':
                from tests.test_game_engine_model_store import parsed
                manifest,_=parsed(raw);label=manifest['label'];expected=raw[-32:].hex()
                root.setProperty('experiment','relations')
                wait_for(lambda:item('gameEngineCloudLab') is None,'Large guest page did not unload')
                root.setProperty('experiment','cloud')
                cloud=wait_for(lambda:item('gameEngineCloudLab'),'Large guest page did not recreate')
                wait_for(lambda:cloud.property('ready'),'Large guest page did not become ready after reload')
                wait_model_lookup()
                repeated=browser_async('''(async()=>{
                    const A=window.ggRelationCloud,F=await import(new URL('RelationCloudModelCodec.js',location.href));
                    return (await F.packModel(A.geometricModel(),{label:LABEL,learningState:A.geometricSession()})).id;
                })()'''.replace('LABEL',json.dumps(label)),seconds=80)
                assert repeated['ok'] and repeated['value']==expected,repeated
                assert checkpoint.read_bytes()==raw,'Read-only reload wrote a checkpoint'
                assert browser_json('window.ggRelationCloud.geometricSession()')==replay
                after_learned=browser_async('''(async()=>{
                    const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),s=C.inspect(window.ggRelationCloud.geometricModel());
                    return Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(s[k])]));
                })()''',seconds=40)['value']
                assert after_learned==learned
                exact_reload=True;previous=status()['geometricGuest']['frameSequence']
                click_dom('#computer-start')
                wait_for(lambda:status()['geometricGuest']['frameSequence']>previous,'Large guest did not continue from saved state',40)
                # Close deliberately discards guest RAM after continuation,
                # preserving the learned checkpoint without a second huge save.
                click_dom('#geom-doom-unload')
                wait_for(lambda:not status()['geometric']['guest']['installed'],'Large resumed guest did not close',40)
                click_dom('#computer-pause')
                wait_for(lambda:not status()['computer']['active'],'Learner did not pause after large guest close',15)
                continued=True
            print('GG_CLOUD_GUEST_PAUSE:'+json.dumps(dict(status='PASS',diagnosticBaseline=scenario.endswith('-baseline'),
                allocatedPages=native['allocatedPages'],coordinatePageBytes=native['coordinatePageBytes'],checkpointBytes=len(raw),pauseMs=pause_ms,
                pauseHeartbeatTicks=heart['ticks'],pauseMaxHeartbeatGapMs=heart['maxGap'],exactReload=exact_reload,
                continuedFromCheckpoint=continued,sameLearnedParameters=exact_reload,sameReplay=True,mainRestarted=False,
                scope='Isolated Qt/WebChannel/native-store large coordinate RAM pause; not Doom gameplay or FPS.')),flush=True)
            print('PASS '+scenario,flush=True)
            return

        if scenario in ('guest','guest-compositor'):
            from backend.game_engine_model_store import ModelStore, validate_model_file, MAX_ENTRIES
            from tests.test_game_engine_model_store import binary_fixture
            material=browser_async('window.ggRelationCloud.addGeometricMaterial("Vi kör ett program i samma geometriska maskin.")')
            assert material['ok'],material
            model_root=host.store.root.with_name(host.store.root.name+'-models')
            # Reproduce the user's full archive: 30 explicit immutable models
            # and both existing checkpoint slots. Guest attachment must replace
            # its own slot without silently manufacturing a 33rd entry.
            native_store=ModelStore(model_root)
            older=base64.b64encode(binary_fixture('language',label='Owned prior learning checkpoint')).decode('ascii')
            assert native_store.request('model-checkpoint',json.dumps({'file':older}))['status']=='PASS'
            for index in range(MAX_ENTRIES-2):
                raw=base64.b64encode(binary_fixture(label='Owned archived model '+str(index))).decode('ascii')
                assert native_store.request('model-save',json.dumps({'file':raw}))['status']=='PASS'
            checkpoint=model_root/'geometric-checkpoint.ggmodel'
            other_models={path.name:path.read_bytes() for path in model_root.glob('*.ggmodel') if path!=checkpoint}
            assert len(other_models)==31 and MAX_ENTRIES==32
            def retained_models():
                current={path.name:path.read_bytes() for path in model_root.glob('*.ggmodel') if path!=checkpoint}
                assert current==other_models,'Guest attachment/close changed an existing stored model'
                assert len(list(model_root.glob('*.ggmodel')))==MAX_ENTRIES,'Guest workload created an automatic archive entry'
            retained_models()
            learned=browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),s=C.inspect(window.ggRelationCloud.geometricModel());
                return Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(s[k])]));
            })()''')['value']
            replay=browser_json('window.ggRelationCloud.geometricSession()')
            browser_json('''(()=>{window.__guestCompileCount=0;const native=WebAssembly.compile;WebAssembly.compile=(...args)=>{window.__guestCompileCount++;return native(...args);};
                window.__guestHeart={ticks:0,last:performance.now(),maxGap:0};window.__guestHeartTimer=setInterval(()=>{
                const h=window.__guestHeart,t=performance.now();h.maxGap=Math.max(h.maxGap,t-h.last);h.last=t;h.ticks++;},10);return true;})()''')
            click_dom('#geom-doom-load')
            wait_for(lambda:status()['computer']['active'] and status()['geometric']['guest']['installed'],
                     'One Doom click did not start the existing machine with its guest',8)
            flat=browser_json('''(()=>{
                const stage=document.getElementById('stage'),scene=document.getElementById('scene'),screen=document.getElementById('guest-screen'),
                    a=scene.getBoundingClientRect(),b=screen.getBoundingClientRect();
                return {sameParent:scene.parentElement===stage&&screen.parentElement===stage,display:getComputedStyle(stage).display,
                    separate:a.right<=b.left+2,workspace:document.querySelectorAll('.workspace').length,
                    primaryStart:document.querySelectorAll('#computer-start').length,primaryPause:document.querySelectorAll('#computer-pause').length};
            })()''')
            assert flat==dict(sameParent=True,display='grid',separate=True,workspace=1,primaryStart=1,primaryPause=1),flat
            wait_for(lambda:status()['computer']['active'] and status()['geometric']['service']['kind']=='guest','Primary START did not own the guest',8)
            wait_for(lambda:status()['geometricGuest']['frameSequence']>=2,'Guest CPU did not present real pixels',8)
            wait_for(lambda:status()['geometricGuest']['renderedMemoryPoints']>0,'RAM sample did not appear in the same 3D scene',8)
            active_guest=status()
            assert active_guest['clouds']==9 and active_guest['pointCount']==2304,active_guest['sharedGeometry']
            assert 0<active_guest['geometricGuest']['renderedMemoryPoints']<=256
            assert browser_json('document.getElementById("virtual-work-value").textContent').endswith(' instr/s')
            initial_pixels=browser_json('Array.from(document.getElementById("guest-screen").getContext("2d").getImageData(0,0,2,1).data)')
            assert initial_pixels==[255,0,0,255,0,255,0,255],initial_pixels
            click_dom('#guest-screen')
            assert browser_json('document.activeElement===document.getElementById("guest-screen")')
            QTest.keyPress(view,Qt.Key_Up)
            wait_for(lambda:browser_json('document.getElementById("guest-screen").getContext("2d").getImageData(0,0,1,1).data[0]')==173,
                     'Focused Qt keyboard input did not change a pixel through actual guest instructions',8)
            QTest.keyRelease(view,Qt.Key_Up)
            # Knowledge is acknowledged and durably admitted while the same
            # guest remains installed/running; no manual PAUSE/START sequence.
            revision=replay['revision'];before_material_sequence=status()['geometricGuest']['frameSequence']
            browser_json('''(()=>{const e=document.getElementById('geom-context-prompt');
                e.value='/lär Nytt material medan samma maskin kör spelet.';e.dispatchEvent(new Event('input',{bubbles:true}));return true;})()''')
            assert not browser_json('document.getElementById("geom-add").disabled||document.getElementById("geom-add").inert')
            browser_json('document.getElementById("geom-context-prompt").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}))')
            wait_for(lambda:status()['geometric']['omni']['revision']>revision and not status()['geometric']['omni']['pending'],
                     'Material waited for a manual guest pause instead of being saved live',10)
            replay=browser_json('window.ggRelationCloud.geometricSession()')
            wait_for(lambda:status()['computer']['active'] and status()['geometric']['guest']['installed']
                     and status()['geometricGuest']['frameSequence']>before_material_sequence,
                     'Guest did not continue after live knowledge admission',8)
            from tests.test_game_engine_model_store import parsed
            manifest,_=parsed((model_root/'geometric-checkpoint.ggmodel').read_bytes())
            assert manifest['learningState']['revision']==replay['revision'],'Live knowledge was acknowledged without durable admission'
            query_sequence=status()['geometricGuest']['frameSequence']
            click_dom('.geometric-probe summary')
            assert not browser_json('document.getElementById("geom-predict").disabled||document.getElementById("geom-predict").inert')
            click_dom('#geom-predict')
            browser_json('document.getElementById("geom-context-prompt").value="/prov hej "')
            browser_json('document.getElementById("geom-context-prompt").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}))')
            def probe_finished():
                reply=browser_json('document.getElementById("qwen-log").lastElementChild?.lastElementChild?.textContent')
                if reply and reply!='Väntar på modellens svar…':
                    assert '%' in reply, reply[:120]
                    return browser_json('document.getElementById("geom-answer").textContent')==reply
                return False
            try:
                wait_for(probe_finished,'The running machine did not answer the text probe',10)
            except AssertionError:
                evidence=browser_json('''(() => {const e=id=>document.getElementById(id);
                    return [e("qwen-log").childElementCount,e("qwen-log").lastElementChild?.lastElementChild?.textContent?.slice(0,100),
                        e("geom-answer").textContent.slice(0,90),e("geom-predict").disabled,e("geom-state").textContent.slice(0,80)]})()''')
                raise AssertionError(evidence)
            wait_for(lambda:status()['computer']['active'] and status()['geometric']['guest']['installed']
                     and status()['geometricGuest']['frameSequence']>query_sequence,
                     'Text inference did not return to the same running guest',8)
            pause_began=time.monotonic();click_dom('#computer-pause')
            wait_for(lambda:not status()['computer']['active'] and not status()['geometric']['running'],'Primary PAUSE did not checkpoint the guest',8)
            pause_ms=(time.monotonic()-pause_began)*1000
            paused=status();assert paused['geometric']['service']['stopReason']=='PAUSED',paused['geometric']['service']
            assert paused['geometric']['service']['retiredInstructions']>0
            heartbeat=browser_json('(()=>{clearInterval(window.__guestHeartTimer);return window.__guestHeart;})()')
            compile_count=browser_json('window.__guestCompileCount');assert compile_count>=1
            compositor_rgb=None
            if scenario=='guest-compositor':
                # This opt-in assertion is deliberately separate from browser
                # canvas readback. Known unsupported capture is not a PASS.
                QTest.qWait(60)
                screen_point=browser_json('''(()=>{const r=document.getElementById('guest-screen').getBoundingClientRect();
                    return {x:r.left+r.width*.25,y:r.top+r.height*.5,width:innerWidth,height:innerHeight};})()''')
                browser_item=item('gameEngineCloudBrowser')
                point=browser_item.mapToScene(QPointF(screen_point['x']*browser_item.width()/screen_point['width'],
                    screen_point['y']*browser_item.height()/screen_point['height']))
                capture=root.grabToImage()
                wait_for(lambda:not capture.image().isNull(),'Actual Qt compositor did not finish its asynchronous image',8)
                shot=capture.image();assert not shot.isNull(),'Actual Qt compositor returned no image'
                color=shot.pixelColor(round(point.x()*shot.devicePixelRatio()),round(point.y()*shot.devicePixelRatio()))
                compositor_rgb=[color.red(),color.green(),color.blue()]
                assert abs(compositor_rgb[0]-173)<=3 and compositor_rgb[1]<=3 and compositor_rgb[2]<=3,compositor_rgb
            actual_key=browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),b=C.readGuestMemory(window.ggRelationCloud.geometricModel(),5120,4);
                return new DataView(b.buffer).getUint32(0,true);
            })()''')
            assert actual_key['ok'] and actual_key['value']&65535==173,actual_key
            after_learned=browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),s=C.inspect(window.ggRelationCloud.geometricModel());
                return Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(s[k])]));
            })()''')['value']
            assert after_learned==learned and browser_json('window.ggRelationCloud.geometricSession()')==replay
            held_model=browser_json('window.ggRelationCloud.geometricModel()')
            model_root=host.store.root.with_name(host.store.root.name+'-models')
            checkpoint=model_root/'geometric-checkpoint.ggmodel';raw=checkpoint.read_bytes();native=validate_model_file(raw)
            assert native['kind']=='geometric' and native['pagedMemory'] and native['processor']['isa']=='rv32im',native
            assert native['processor']['frames']>=2,native
            entries=host.store.request('model-list','')['entries']
            assert len(entries)==32 and len([row for row in entries if row.get('checkpoint')])==2,'The full store did not retain both existing checkpoint slots'
            retained_models()
            writes_before_reload=host.actions.count('model-geometric-checkpoint')
            root.setProperty('experiment','relations')
            wait_for(lambda:item('gameEngineCloudLab') is None,'Guest page did not unload')
            root.setProperty('experiment','cloud')
            cloud=wait_for(lambda:item('gameEngineCloudLab'),'Guest page did not recreate')
            wait_for(lambda:cloud.property('ready'),'Guest page did not become ready after reload')
            wait_model_lookup()
            assert not status()['computer']['active']
            assert browser_json('window.ggRelationCloud.geometricModel()')==held_model
            assert browser_json('window.ggRelationCloud.geometricSession()')==replay
            assert browser_json('Array.from(document.getElementById("guest-screen").getContext("2d").getImageData(0,0,2,1).data)')==[173,0,0,255,0,255,0,255]
            assert host.actions.count('model-geometric-checkpoint')==writes_before_reload and checkpoint.read_bytes()==raw
            previous_sequence=status()['geometricGuest']['frameSequence']
            click_dom('#computer-start')
            wait_for(lambda:status()['geometricGuest']['frameSequence']>previous_sequence,'Reloaded guest did not continue from its saved PC',8)
            click_dom('#computer-pause')
            wait_for(lambda:not status()['computer']['active'] and not status()['geometric']['running'],'Resumed guest did not pause',8)
            assert browser_json('window.ggRelationCloud.geometricSession()')==replay
            click_dom('#computer-start')
            wait_for(lambda:status()['computer']['active'] and status()['geometric']['running'],'Guest did not restart before close',8)
            observer=browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href));window.__learnedAtClose=null;
                window.__closeObserver=new MutationObserver(()=>{if(!document.getElementById('guest-screen')){
                    const m=window.ggRelationCloud.geometricModel();if(m.schema===C.GUEST_MODEL_SCHEMA)return;
                    const s=C.inspect(m);window.__learnedAtClose=Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(s[k])]));
                    window.__closeObserver.disconnect();}});
                window.__closeObserver.observe(document.getElementById('stage'),{childList:true});return true;
            })()''')
            assert observer['ok'],observer
            browser_json('''(()=>{window.__liveOwnerGaps=0;window.__ownerTimer=setInterval(()=>{
                if(!window.ggRelationCloud.computerStatus().active)window.__liveOwnerGaps++;},5);return true;})()''')
            assert not browser_json('document.getElementById("geom-doom-unload").disabled')
            click_dom('#geom-doom-unload')
            wait_for(lambda:status()['computer']['active'] and not status()['geometric']['guest']['installed']
                     and status()['geometric']['service'].get('kind')!='guest' and status()['geometric']['running'],
                     'Close did not return to learning under the same live machine',10)
            assert browser_json('window.__learnedAtClose')==learned,'Close lost learned parameters before resumed learning'
            assert browser_json('window.__liveOwnerGaps')==0,'Close released the continuous owner'
            assert browser_json('window.ggRelationCloud.geometricSession()')==replay
            # START now bootstraps the shared byte/symbol network. Its causal
            # updates are not the former eight-SGD primary batches, so64 is no
            # longer the same unit of work. Require eight completed real byte
            # trials AND the scheduled real primary trial within the original
            #10s handoff bound; a metadata migration alone cannot satisfy it.
            def resumed_shared_work():
                # Sample the original counters in the renderer. Copying the
                # entire dashboard into Python every frame competes with the
                # work whose ten-second deadline we are measuring.
                return browser_json('''(()=>{
                    const current=window.ggRelationCloud.geometricStatus();
                    const work=current.service,primary=work?.primary;
                    return !!(current.sharedFeatures && work?.languageTrials>=8
                        && work.attemptedUpdates>=8 && primary?.passes>=1
                        && primary.attemptedUpdates>=8 && !primary.running);
                })()''')
            wait_for(resumed_shared_work,
                     'Shared byte/symbol work did not finish before reopening the guest in the full store',10)
            retained_models()
            # The original reported bug: launching Doom while learning is active.
            assert not browser_json('document.getElementById("geom-doom-load").disabled')
            click_dom('#geom-doom-load')
            wait_for(lambda:status()['computer']['active'] and status()['geometric']['guest']['installed']
                     and status()['geometricGuest']['frameSequence']>0,'Live learner could not open Doom without a manual restart',10)
            assert browser_json('window.__liveOwnerGaps')==0,'Opening Doom released the continuous owner'
            browser_json('(()=>{clearInterval(window.__ownerTimer);return true;})()')
            click_dom('#geom-doom-unload')
            wait_for(lambda:status()['computer']['active'] and not status()['geometric']['guest']['installed'],
                     'Second live close did not retain the machine',10)
            click_dom('#computer-pause')
            wait_for(lambda:not status()['computer']['active'] and not status()['geometric']['running'],
                     'Explicit global pause did not stop the continuous machine',8)
            closed_native=validate_model_file(checkpoint.read_bytes())
            assert not closed_native.get('pagedMemory') and not closed_native.get('processor'),closed_native
            retained_models()
            closed_learned=browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),s=C.inspect(window.ggRelationCloud.geometricModel());
                return Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(s[k])]));
            })()''')['value']
            assert closed_learned.keys()==learned.keys(),'Close lost the learned network layout'
            assert not warnings and not host.gpu_requests,warnings
            print('GG_CLOUD_GUEST:'+json.dumps(dict(status='PASS',actualGuestFrame=True,actualKeyboardWord=True,
                flatStage=True,sameNineSpheres=True,nativeAdmission=True,exactReload=True,sameLearnedParameters=True,sameReplay=True,closeWhileRunning=True,
                oneClickLaunch=True,liveLoadFromLearning=True,closeResumesLearning=True,liveMaterialDurable=True,livePrediction=True,continuousOwner=True,
                fullStoreOpenCloseReopen=True,otherStoredModelsUnchanged=True,storeEntries=32,
                pauseMs=pause_ms,heartbeatTicks=heartbeat['ticks'],maxHeartbeatGapMs=heartbeat['maxGap'],compositorRGB=compositor_rgb,
                compiledKernelExecuted=compile_count>=1,actualQtCompositor=scenario=='guest-compositor',
                compositorStatus='VERIFIED' if scenario=='guest-compositor' else 'UNVERIFIED_OFFSCREEN_SOFTWARE',
                framesBeforePause=paused['geometric']['service']['frames'],retiredBeforePause=paused['geometric']['service']['retiredInstructions'],
                checkpointBytes=len(raw),nativeGpuJobs=0,mainRestarted=False,
                scope='Isolated Qt/WebChannel/native-store RV32IM interface fixture with compiled coordinate kernel and genuine browser-canvas pixel/key execution; not Doom gameplay or throughput.')),flush=True)
            print('PASS '+scenario,flush=True)
            return

        if scenario == 'geometric-migration':
            from backend.game_engine_model_store import validate_model_file
            prepared=browser_async('''(async()=>{
                const A=window.ggRelationCloud,C=await import(new URL('RelationCloudGeometricComputer.js',location.href));
                const O=await import(new URL('RelationCloudOmni.js',location.href));
                const F=await import(new URL('RelationCloudModelCodec.js',location.href));
                const session=O.initSession(),d=O.prepareDataset(session,{maxExamples:16});
                const initial=C.createLegacyModel(A.geometricModel().scene,d.vocab,{hidden:16,seed:20261204});
                const trained=await C.trainAsync(initial,d,{steps:4,learningRate:.1});
                if(trained.status!=='PASS')throw Error('Legacy fixture did not finish');
                const packed=await F.packModel(trained.model,{label:'Tidigare tränad fasmodell',learningState:session});
                const expanded=C.resizeContext(C.migrateModel(trained.model),16);
                return {file:packed.base64,words:Array.from(C.inspect(expanded).words),steps:C.describe(trained.model).steps,
                    expectedNext:C.forward(trained.model,O.encodeInput('hej ',trained.model)).next};
            })()''',seconds=15)
            assert prepared['ok'],prepared.get('error')
            old=host.store.request('model-geometric-checkpoint',json.dumps({'file':prepared['value']['file']}))
            assert old['status']=='PASS',old
            model_root=host.store.root.with_name(host.store.root.name+'-models')
            slot=model_root/'geometric-checkpoint.ggmodel';old_raw=slot.read_bytes()
            assert len(list(model_root.glob('*.ggmodel')))==1
            root.setProperty('experiment','relations')
            wait_for(lambda:item('gameEngineCloudLab') is None,'Volume migration fixture did not unload')
            root.setProperty('experiment','cloud')
            cloud=wait_for(lambda:item('gameEngineCloudLab'),'Volume migration fixture did not recreate')
            wait_for(lambda:cloud.property('ready'),'Volume migration fixture did not become ready')
            wait_model_lookup()
            migrated=browser_async('''(async()=>{
                const A=window.ggRelationCloud,C=await import(new URL('RelationCloudGeometricComputer.js',location.href));
                const m=A.geometricModel();return {schema:m.schema,axisBits:m.axisBits,context:m.context,words:Array.from(C.inspect(m).words),
                    seed:C.describe(m).seed,rng:C.describe(m).rng,steps:C.describe(m).steps};
            })()''')
            assert migrated['ok'],migrated
            assert migrated['value']['schema']=='gg.cloud-geometric-computer.model.v2' and migrated['value']['axisBits']==12,migrated
            assert migrated['value']['words']==prepared['value']['words']
            assert migrated['value']['context']==16
            assert migrated['value']['steps']==4 and not status()['geometric']['modelFile']['matchesModel']
            assert slot.read_bytes()==old_raw and len(list(model_root.glob('*.ggmodel')))==1
            click_dom('details.geometric-probe > summary')
            click_dom('#geom-predict')
            browser_json('document.getElementById("geom-context-prompt").value="/prov hej "')
            browser_json('document.getElementById("geom-context-prompt").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}))')
            wait_for(lambda:not status()['geometric']['running'] and status()['geometric']['modelFile']['matchesModel'],
                     'First volume readout did not save its migrated model',10)
            assert browser_json('document.getElementById("geom-answer").textContent').startswith(prepared['value']['expectedNext'])
            backup=model_root/(old['contentId']+'.ggmodel')
            assert backup.is_file() and backup.read_bytes()==old_raw
            raw=slot.read_bytes();assert raw!=old_raw
            size=struct.unpack_from('<I',raw,12)[0];meta=json.loads(raw[32:32+size])
            assert meta['model']['schema']=='gg.cloud-geometric-computer.model.v2' and meta['model']['axisBits']==12
            assert all(section['name'].startswith('scene.') for section in meta['sections'])
            before=browser_async('''(async()=>{
                const A=window.ggRelationCloud,C=await import(new URL('RelationCloudGeometricComputer.js',location.href));
                const O=await import(new URL('RelationCloudOmni.js',location.href));
                window.__beforeXYZ=A.geometricModel();const m=window.__beforeXYZ,s=C.inspect(m),f=C.forward(m,O.encodeInput('hej ',m));
                return {steps:s.steps,transitions:s.transitions,seed:s.seed,rng:s.rng,probabilities:Array.from(f.probabilities)};
            })()''')
            assert before['ok'],before
            click_dom('details.geometric-point-editor > summary')
            browser_json('document.getElementById("geom-point-id").value="0"')
            click_dom('#geom-point-read')
            for axis,value in zip(('x','y','z'),(-.25,.25,-.25)):
                browser_json('document.getElementById("geom-point-'+axis+'").value='+str(value))
            click_dom('#geom-point-write')
            wait_for(lambda:not status()['geometric']['running'] and status()['geometric']['modelFile']['matchesModel']
                     and (model_root/'geometric-checkpoint.ggmodel').read_bytes()!=raw,
                     'Individual XYZ memory edit did not save',10)
            moved=browser_async('''(async()=>{
                const A=window.ggRelationCloud,C=await import(new URL('RelationCloudGeometricComputer.js',location.href));
                const O=await import(new URL('RelationCloudOmni.js',location.href));
                const m=A.geometricModel(),p=m.scene.geometry.localPositions,b=window.__beforeXYZ.scene.geometry.localPositions,s=C.inspect(m);
                const f=C.forward(m,O.encodeInput('hej ',m));return {point:Array.from(p.slice(0,3)),
                    allAxesChanged:[0,1,2].every(i=>p[i]!==b[i]),othersExact:p.every((x,i)=>i<3||Object.is(x,b[i])),
                    steps:s.steps,transitions:s.transitions,seed:s.seed,rng:s.rng,probabilities:Array.from(f.probabilities)};
            })()''')
            assert moved['ok'],moved
            assert moved['value']['allAxesChanged'] and moved['value']['othersExact'],moved
            assert max(abs(x-y) for x,y in zip(moved['value']['point'],(-.25,.25,-.25)))<.002,moved
            for key in ('steps','transitions','seed','rng'):assert moved['value'][key]==before['value'][key],key
            assert moved['value']['probabilities']!=before['value']['probabilities']
            held=browser_json('window.ggRelationCloud.geometricModel()');final_raw=slot.read_bytes()
            native=validate_model_file(final_raw);assert native['kind']=='geometric' and native['steps']==4,native
            root.setProperty('experiment','relations');wait_for(lambda:item('gameEngineCloudLab') is None,'Moved volume did not unload')
            root.setProperty('experiment','cloud');cloud=wait_for(lambda:item('gameEngineCloudLab'),'Moved volume did not recreate')
            wait_for(lambda:cloud.property('ready'),'Moved volume did not become ready');wait_model_lookup()
            assert browser_json('window.ggRelationCloud.geometricModel()')==held
            assert status()['geometric']['modelFile']['matchesModel'] and backup.read_bytes()==old_raw
            assert len(list(model_root.glob('*.ggmodel')))==2 and not warnings and not host.gpu_requests
            print('GG_CLOUD_GEOMETRIC_MIGRATION:'+json.dumps(dict(status='PASS',allLegacyWordsPreserved=True,
                startupReadOnly=True,originalBackupExact=True,xyzIndependentlyWritable=True,otherPointsUnchanged=True,
                counterStatePreserved=True,readoutUsesMovedMemory=True,exactReload=True,axisBits=12,bitsPerPoint=36,
                stepsPreserved=native['steps'],checkpointBytes=len(final_raw),backupBytes=len(old_raw),
                mainRestarted=False,nativeGpuJobs=0)),flush=True)
            print('PASS geometric-migration',flush=True)
            return

        if scenario == 'parallel-validation':
            result=browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),
                    O=await import(new URL('RelationCloudOmni.js',location.href)),
                    Codec=await import(new URL('RelationCloudModelCodec.js',location.href)),
                    a=window.ggRelationCloud,m=C.createModel(a.geometricModel().scene,O.OMNI_VOCAB,{hidden:20,seed:42}),
                    d=O.prepareDataset(O.initSession(),{maxExamples:64}),node=document.getElementById('geom-state'),
                    canonical=x=>ArrayBuffer.isView(x)?Array.from(x):Array.isArray(x)?x.map(canonical):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x,
                    plain=x=>JSON.stringify(canonical(x)),initial=plain(m),pairs=[],RealWorker=window.Worker;
                if(document.hidden||typeof RealWorker!=='function')throw Error('Visible browser worker required');
                let expected=null,beats=0,frames=0,alive=true,lastBeat=performance.now(),maxHeartbeat=0,concurrentBeforeProgress=0;
                const heartbeat=setInterval(()=>{const t=performance.now();maxHeartbeat=Math.max(maxHeartbeat,t-lastBeat);lastBeat=t;beats++;},8);
                const draw=()=>{frames++;if(alive)requestAnimationFrame(draw);};requestAnimationFrame(draw);
                function same(actual,expected,label){if(plain(actual)!==plain(expected))throw Error('Different '+label);}
                async function run(source,validationExecution,steps=64){
                    let updates=0,progress=0,scores=0,geometries=0,beforeLast=0,afterLast=0;
                    const began=performance.now(),r=await C.trainAsync(source,d,{steps,learningRate:.1,yieldEvery:4,validationExecution,
                        onProgress:e=>{updates=e.updates;progress++;node.textContent='PROV '+e.updates;},
                        onScoreProgress:e=>{scores++;node.dataset.score=String(e.examples);
                            if(e.phase==='before'){if(e.examples<=beforeLast)throw Error('Before progress order');beforeLast=e.examples;
                                if(e.parallel&&updates<steps)concurrentBeforeProgress++;}
                            if(e.phase==='after'){if(e.examples<=afterLast)throw Error('After progress order');afterLast=e.examples;}},
                        onGeometryPhase:e=>{geometries++;if(!e.verified)throw Error('Unverified scene');C.validateModel({...source,scene:e.scene});}
                    });
                    const ms=performance.now()-began;
                    if(r.status!=='PASS'||!r.metricsComplete||!r.workCountersComplete||r.updates!==steps
                        ||r.executedTransitions!==steps*4+384||r.evaluationTransitions!==384
                        ||progress!==steps||scores!==128||beforeLast!==64||afterLast!==64)throw Error('Different complete workload');
                    if(validationExecution==='parallel'&&r.validationExecution!=='parallel')throw Error('Parallel worker was not used');
                    return {r,measurement:{ms,progress,scores,geometries,mode:r.validationExecution}};
                }
                try{
                    const sequential=await run(m,'sequential');expected=sequential.r;
                    const warm=await run(m,'parallel');same(warm.r.model,expected.model,'warm model');same(warm.r.history,expected.history,'warm metrics');
                    for(let pair=0;pair<3;pair++){
                        const row={};for(const mode of pair%2?['parallel','sequential']:['sequential','parallel']){
                            const value=await run(m,mode);same(value.r.model,expected.model,'all coordinates');same(value.r.history,expected.history,'all scores');
                            row[mode]=value.measurement;
                        }row.speedup=row.sequential.ms/row.parallel.ms;pairs.push(row);
                    }
                    // Existing v3 CPU state must survive both scoring lanes and
                    // the unchanged coordinate-only checkpoint/resume path.
                    let machine=C.attachProgram(m,Uint32Array.of(0x00100093,0x00100073),{ramBytes:256});machine=C.stepProcessor(machine).model;
                    const cpu=C.inspectProcessor(machine),serialMachine=await run(machine,'sequential',4),parallelMachine=await run(machine,'parallel',4);
                    same(parallelMachine.r.model,serialMachine.r.model,'v3 model');same(C.inspectProcessor(parallelMachine.r.model),cpu,'CPU words');
                    const loaded=(await Codec.unpackModel((await Codec.packModel(parallelMachine.r.model)).bytes)).model,
                        resumed=await run(loaded,'parallel',2),continued=await run(serialMachine.r.model,'sequential',2);
                    same(resumed.r.model,continued.r.model,'checkpoint continuation');same(resumed.r.history,continued.r.history,'resumed scores');
                    same(m,JSON.parse(initial),'caller after complete jobs');
                    let cancel=false,requested=0,finished=0;
                    const trigger=setTimeout(()=>{requested=performance.now();cancel=true;},20),started=performance.now();
                    try{await C.trainAsync(m,d,{steps:1000,yieldEvery:4,validationExecution:'parallel',shouldCancel:()=>cancel});throw Error('Cancellation ignored');}
                    catch(error){if(!String(error.message).includes('CANCELLED'))throw error;finished=performance.now();}
                    finally{clearTimeout(trigger);C.releaseValidationWorker();}
                    same(m,JSON.parse(initial),'source after cancel');
                    const budget=await C.trainAsync(m,d,{steps:1000,yieldEvery:4,validationExecution:'parallel',budgetMs:20});
                    if(budget.status!=='BUDGET'||budget.metricsComplete||budget.after!==null||C.inspect(budget.model).steps!==budget.updates)throw Error('Partial score published');
                    C.releaseValidationWorker();same(m,JSON.parse(initial),'source after budget');
                    window.Worker=undefined;
                    const missing=await run(m,'auto');same(missing.r.model,expected.model,'missing-worker fallback');
                    if(missing.r.validationExecution!=='sequential')throw Error('Missing worker mode');
                    C.releaseValidationWorker();window.Worker=class{constructor(){throw Error('Fixture unavailable worker');}};
                    const unavailable=await run(m,'auto');same(unavailable.r.model,expected.model,'boot failure fallback');same(unavailable.r.history,expected.history,'fallback scores');
                    if(unavailable.r.validationExecution!=='sequential-fallback')throw Error('Boot failure mode');
                    if(!beats||!frames||!requested||requested-started>250||finished-requested>250)throw Error('Unresponsive validation join');
                    const median=x=>[...x].sort((a,b)=>a-b)[Math.floor(x.length/2)];
                    return {status:'PASS',visible:!document.hidden,exactCoordinatesAndMetrics:true,exactMachineAndContinuation:true,
                        cancelPreservesSource:true,partialScoreNotPublished:true,missingAndBootFailureFallbackExact:true,
                        workload:{hidden:20,train:64,validation:64,steps:64,transitions:640,evaluationTransitions:384},
                        coldSequential:sequential.measurement,coldParallel:warm.measurement,pairs,
                        pairedMedianSpeedup:median(pairs.map(p=>p.speedup)),concurrentBeforeProgress,maxHeartbeatMs:maxHeartbeat,beats,frames,
                        cancelRequestMs:requested-started,cancelReturnMs:finished-requested,
                        scope:'Actual visible QML/QtWebEngine module worker and normal progress/score/verified geometry callbacks; frozen before snapshot and stable-order after shards; no Main or checkpoint writes'};
                }finally{window.Worker=RealWorker;C.releaseValidationWorker();alive=false;clearInterval(heartbeat);node.textContent='PROV KLART';}
            })()''',seconds=45)
            assert result['ok'],result
            assert not host.gpu_requests and not warnings,(host.gpu_requests,warnings)
            print('GG_CLOUD_PARALLEL:'+json.dumps(result['value']),flush=True)
            print('PASS parallel-validation',flush=True)
            return

        if scenario == 'prepared':
            result=browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),
                    O=await import(new URL('RelationCloudOmni.js',location.href)),
                    a=window.ggRelationCloud,m=C.createModel(a.geometricModel().scene,O.OMNI_VOCAB,{hidden:20,seed:42}),
                    d=O.prepareDataset(O.initSession(),{maxExamples:64}),pairs=[],canonical=x=>ArrayBuffer.isView(x)?Array.from(x):Array.isArray(x)?x.map(canonical):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x,
                    plain=x=>JSON.stringify(canonical(x)),initial=plain(m),node=document.getElementById('geom-state');
                if(document.hidden)throw Error('Prepared browser must be visible');
                let expected=null,maxHeartbeat=0,lastHeartbeat=performance.now(),beats=0,frames=0,alive=true;
                const heartbeat=setInterval(()=>{const t=performance.now();maxHeartbeat=Math.max(maxHeartbeat,t-lastHeartbeat);lastHeartbeat=t;beats++;},8);
                const draw=()=>{frames++;if(alive)requestAnimationFrame(draw);};requestAnimationFrame(draw);
                function same(actual,expected,label){if(plain(actual)!==plain(expected))throw Error('Different '+label);}
                async function run(execution){
                    let progress=0,scores=0,geometries=0;
                    const start=performance.now(),r=await C.trainAsync(m,d,{steps:64,learningRate:.1,yieldEvery:4,execution,
                        onProgress:e=>{progress++;node.textContent='PROV '+e.updates;},
                        onScoreProgress:e=>{scores++;node.dataset.score=String(e.examples);},
                        onGeometryPhase:e=>{geometries++;if(!e.verified)throw Error('Unverified scene');C.validateModel({...m,scene:e.scene});}
                    }),ms=performance.now()-start;
                    if(r.updates!==64||r.executedTransitions!==640||progress!==64||scores!==128)throw Error('Different workload');
                    if(expected){same(r.model,expected.model,'coordinates');same(r.history,expected.history,'metrics');}else expected=r;
                    return {ms,progress,scores,geometries};
                }
                try{
                    await run('prepared');
                    for(let pair=0;pair<3;pair++){
                        const row={};for(const execution of pair%2?['prepared','reference']:['reference','prepared'])row[execution]=await run(execution);
                        row.speedup=row.reference.ms/row.prepared.ms;pairs.push(row);
                    }
                    let cancel=false,requested=0,finished=0;
                    const trigger=setTimeout(()=>{requested=performance.now();cancel=true;},20),started=performance.now();
                    try{await C.trainAsync(m,d,{steps:1000,learningRate:.1,yieldEvery:4,shouldCancel:()=>cancel});throw Error('Cancellation ignored');}
                    catch(error){if(!String(error.message).includes('CANCELLED'))throw error;finished=performance.now();}
                    finally{clearTimeout(trigger);}
                    same(m,JSON.parse(initial),'source after cancel');
                    if(!beats||!frames||!requested||requested-started>150||finished-requested>100)throw Error('Unresponsive prepared kernel');
                    const median=x=>[...x].sort((a,b)=>a-b)[Math.floor(x.length/2)];
                    return {status:'PASS',visible:!document.hidden,exactModelAndMetrics:true,cancelPreservesSource:true,
                        workload:{hidden:20,train:64,validation:64,steps:64,transitions:640},pairs,
                        pairedMedianSpeedup:median(pairs.map(p=>p.speedup)),maxHeartbeatMs:maxHeartbeat,beats,frames,
                        cancelRequestMs:requested-started,cancelReturnMs:finished-requested,
                        scope:'Actual visible QML/QtWebEngine renderer; progress/score/verified geometry callbacks, same full model and metrics; no optional phase audit; no Main or checkpoint writes'};
                }finally{alive=false;clearInterval(heartbeat);node.textContent='PROV KLART';}
            })()''',seconds=40)
            assert result['ok'],result
            assert not host.gpu_requests and not warnings,(host.gpu_requests,warnings)
            print('GG_CLOUD_PREPARED:'+json.dumps(result['value']),flush=True)
            print('PASS prepared',flush=True)
            return

        if scenario == 'geometric-context':
            def field(key):
                return browser_json('document.getElementById("geom-context-'+key+'").textContent')
            # The native navigation sits over the same full-size WebGL surface.
            # Exercise the actual Qt pointer and the same composer across resizes.
            assert browser_json('!!(window.__composer=document.querySelector("#geom-context-prompt"))')
            for width,height in ((360,640),(740,466),(966,607),(960,720)):
                view.resize(width,height)
                QTest.qWait(150)
                layout=browser_json('''(() => {
                    const box=s=>document.querySelector(s).getBoundingClientRect();
                    const scene=box('#scene'),area=box('#scene-frame'),tools=box('.tools'),
                        meters=box('#model-metrics'),graphs=box('.telemetry'),chat=box('#scene-composer'),
                        start=box('#computer-start'),focus=box('#scene-focus');
                    const input=getComputedStyle(window.__composer),
                        lines=getComputedStyle(document.querySelector('.context-chat'));
                    return {surface:scene.x===0&&scene.y===0&&Math.abs(scene.width-innerWidth)<1&&
                            Math.abs(scene.height-innerHeight)<1,
                        clear:[...document.querySelectorAll('.scene-controls,.tools,.metric-grid,.telemetry,.chart-card,'+
                            '.footer,#scene-composer,.context-chat,.context-chat textarea,.context-chat button,#computer-start')]
                            .every(node=>{const style=getComputedStyle(node);return style.backgroundImage==='none'&&
                                style.backgroundColor==='rgba(0, 0, 0, 0)'&&style.borderLeftWidth==='0px'&&style.borderRightWidth==='0px'}),
                        twoLines:input.borderTopWidth==='0px'&&input.borderBottomWidth==='0px'&&
                            lines.borderTopWidth===lines.borderBottomWidth&&parseFloat(lines.borderTopWidth)>0&&
                            parseFloat(lines.borderTopWidth)<=1&&parseFloat(lines.borderTopWidth)*devicePixelRatio>=.99,
                        reachable:document.elementFromPoint(area.x+area.width/2,area.y+area.height/2)?.id==='scene',
                        controls:start.y>=28&&focus.right<=innerWidth&&start.right<focus.left,
                        sameInput:window.__composer===document.querySelector('#geom-context-prompt'),
                        chat:innerWidth<=680?chat.left>=tools.left&&chat.right<=tools.right:
                            chat.right<=tools.left&&chat.bottom<=meters.y,
                        bottom:tools.bottom<=meters.y&&meters.bottom<=graphs.y+1&&graphs.bottom<=innerHeight&&
                            !!document.elementFromPoint(meters.x+10,meters.y+10)?.closest('.metric-grid'),
                        width:area.width};
                })()''')
                assert all(layout.values()),(width,height,layout)
            click_dom('#metric-details')
            assert browser_json('document.querySelector("#model-metrics .metric > small").offsetHeight>0')
            def lab_memory_matches():
                return browser_json('''(()=>{
                    const bytes=id=>{
                        const [n,u]=document.getElementById(id).textContent.split(' ');
                        return Number(n)*({B:1,KiB:1024,MiB:1048576})[u];
                    };
                    const arrays=bytes('resident'),graphics=bytes('render-bytes'),total=bytes('lab-ram');
                    const rounding=n=>n>=1048576?5243:n>=1024?52:0;
                    return !document.getElementById('desktop-ram')&&arrays>0&&graphics>0&&
                        Math.abs(total-arrays-graphics)<=rounding(arrays)+rounding(graphics)+rounding(total);
                })()''')
            wait_for(lab_memory_matches,'Missing local model and render memory',5)
            click_dom('#scene-focus')
            assert browser_json('document.querySelector(".tools").offsetHeight===0&&document.querySelector("#scene-frame").offsetWidth')>layout['width']
            click_dom('#scene-focus')
            assert browser_json('document.querySelector(".tools").offsetHeight>0&&document.querySelector("#metric-details").ariaExpanded==="true"')
            click_dom('#metric-details')
            click_dom('#computer-start')
            wait_for(lambda: (status()['geometric'].get('service') or {}).get('languageTrials',0)>=1,
                     'Waiting for first normal neural job',20)
            assert lab_memory_matches(),'Training memory must stay scoped to the lab'
            browser_json('''(() => {
                const el=document.getElementById('geom-fact-last-pass');
                window.__passTimes=[];
                window.__passObserver=new MutationObserver(()=>{
                    const n=parseFloat(el.textContent);
                    if(Number.isFinite(n))window.__passTimes.push(n);
                });
                window.__passObserver.observe(el,{childList:true});
                return true;
            })()''')
            wait_for(lambda: browser_json('!document.getElementById("geom-context-train").disabled'),
                     'STARTA did not prepare the chat',25)
            if os.environ.get('GG_TEST_AQUARIUS')=='1':
                assert field('live')=='SYSTEMET ÄR LIVE',field('status')
                assert '419 operatorer' in field('source')
            if frame_host_rhi:
                # Opt-in hardware run. Observe actual worker completions while
                # normal training continues. Never enable readbacks in production.
                assert browser_json('''(()=>{
                    window.hd=[];window.errors=[];
                    window.displayStarts=0;
                    window.popupBoot={};
                    const monitor=new BroadcastChannel('gg-aquarius-display-v1');
                    monitor.onmessage=({data})=>{
                        if(data.stats?.visitId!=null)window.__shown=data.stats.visitId;
                        if(data.stats?.modulesReady)popupBoot.modules=true;
                        if(data.stats?.coastReady)popupBoot.coast=true;
                        if(data.instrument?.world)window.pilotFrame=data.instrument.world;
                    };
                    const send=BroadcastChannel.prototype.postMessage;
                    BroadcastChannel.prototype.postMessage=function(msg){
                        if(msg?.change?.view)window.__view=structuredClone(msg.change.view);
                        if(msg?.change?.encounter)window.__encounter=msg.change.encounter;
                        if(Number.isInteger(msg?.change?.cursor))window.__cursor=msg.change.cursor;
                        return send.call(this,msg);
                    };
                    const Original=window.Worker;
                    window.__islandFieldFrames=0;
                    const postWorker=Original.prototype.postMessage;
                    Original.prototype.postMessage=function(msg,...args){
                        if(msg?.op==='field'&&window.__islandActive)window.__islandFieldFrames++;
                        if(msg?.op==='resolve')window.__islandActive=msg.query==='@strand';
                        return postWorker.call(this,msg,...args);
                    };
                    window.Worker=class extends Original{
                        constructor(url,...args){
                            super(url,...args);
                            if(!String(url).split(/[?#]/)[0].endsWith('RelationCloudDisplayWorker.js'))return;
                            window.displayStarts++;
                            const post=this.postMessage.bind(this);
                            this.postMessage=(msg,...args)=>{
                                if(msg.state?.island||msg.view)window.__view=structuredClone(msg.view??msg.state.view);
                                post(msg,...args);
                            };
                            const opened=performance.now();
                            this.addEventListener('message',({data})=>{
                                if(data.coastReady)window.coastMs=Math.round(performance.now()-opened);
                                if(data.modulesReady)window.moduleMs=Math.round(performance.now()-opened);
                                if(data.ready)data.firstFrameMs=performance.now()-opened;
                                if(!data.accepted&&!data.still&&!data.world&&!data.modulesReady)hd.push(data);
                            });
                            this.addEventListener('error',e=>errors.push([e.message,e.lineno]));
                        }
                    };
                    return true;
                })()''')
                def observe(ms):
                    # A long QTest.qWait can hold the GIL through the native
                    # service deadline. Pump Qt as the real host does.
                    loop=QEventLoop()
                    QTimer.singleShot(ms,loop.quit)
                    loop.exec()
                def projection_pixels(name='cloudImageProjection'):
                    capture=item(name).grabToImage()
                    wait_for(lambda:not capture.image().isNull(),'Missing Qt projection',4)
                    shot=capture.image().scaledToWidth(128)
                    colors=[shot.pixel(x,y) for x in range(shot.width()) for y in range(shot.height())]
                    assert len(set(colors))>32,'Blank compositor'
                    return colors
                def check_composited_inset():
                    # Sampling a ShaderEffectSource alone can pass while a
                    # browser delegate paints an unrelated image over it.
                    panel=item('cloudImagePanel')
                    panel.setProperty('panelWidth',490)
                    panel.setProperty('panelHeight',340)
                    panel.setProperty('savedX',0)
                    observe(500)
                    x,y,w,h=browser_json('''(()=>{
                        const r=document.getElementById("geom-context-image").getBoundingClientRect();
                        return [r.x,r.y,r.width,r.height];
                    })()''')
                    browser=item('gameEngineCloudBrowser')
                    zoom=browser.property('zoomFactor')
                    top=browser.mapToScene(QPointF(x*zoom,y*zoom))
                    assert top.x()>panel.x()+panel.width()
                    large=item('cloudImageProjection')
                    shot=view.grabWindow()
                    scale=shot.width()/view.width()
                    def crop(origin,width,height):
                        return shot.copy(round(origin.x()*scale),round(origin.y()*scale),
                                         round(width*scale),round(height*scale)).scaled(48,27,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                    inset=crop(top,w*zoom,h*zoom)
                    main=crop(large.mapToScene(QPointF()),large.width(),large.height())
                    errors=[]
                    for j in range(5,22):
                        for i in range(3,45):
                            a,b=inset.pixelColor(i,j),main.pixelColor(i,j)
                            errors.extend(abs(c-d) for c,d in zip(a.getRgb()[:3],b.getRgb()[:3]))
                    assert sum(errors)/len(errors)<20,('Wrong inline scene',sum(errors)/len(errors),top,w,h)
                result={}
                pilot=os.environ.get('GG_TEST_PILOT_SCALE')=='1'
                for query in (('@strand',) if pilot else ('@landskap','@strand','@eld')):
                    before=status()['geometric']['service']['languageTrials']
                    assert browser_json('''(()=>{
                        hd.length=0;displayStarts=0;window.moduleMs=null;__composer.value='''+json.dumps(query)+''';
                        __composer.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
                        return true;
                    })()''')
                    if pilot:
                        # Follow the production deadlines for module import,
                        # coast solution and the first completed GPU fence.
                        wait_for(lambda:browser_json('displayStarts>0'),'Missing display worker',20)
                        wait_for(lambda:browser_json('moduleMs!=null'),'Missing module load',22)
                        wait_for(lambda:browser_json('!!window.coastMs'),'Missing coast solution',22)
                    if query=='@strand':
                        # Measure cold shader startup independently, then
                        # observe a full seven seconds at display cadence.
                        # Use the renderer's 22-second cold watchdog here.
                        # firstFrameMs reports the cold cost separately.
                        try:
                            wait_for(lambda:browser_json('hd.length>0'),'Missing island GPU frame',22)
                        except AssertionError as error:
                            raise AssertionError((field('time'),field('status'),
                                browser_json('[displayStarts,errors,!!window.__view,document.hidden]'))) from error
                    observe(7000 if query=='@strand' else 17000)
                    rows=browser_json('hd')
                    assert rows and rows[0].get('size')==[1280,720],(query,field('time'),field('status'),
                        browser_json('[displayStarts,moduleMs,errors,!!window.OffscreenCanvas,!!window.BroadcastChannel]'),rows)
                    assert len(rows)>=3 and rows[-1]['frames']>rows[1]['frames'],rows
                    assert '1280 × 720' in field('time'),(query,field('time'),field('status'),field('live'),
                        status()['computer']['error'],browser_json('[errors,document.hidden]'),len(rows),rows[-1])
                    assert browser_json('document.querySelector("#geom-context-image canvas[data-display]").offsetWidth')>0
                    click_dom('#geom-context-image')
                    if query=='@strand':
                        # A new popup owns a fresh WebGL worker with the same
                        # cold shader watchdog as the inline owner above.
                        # Use one deadline for page creation and its first frame.
                        # A navigation can drop callbacks issued before load.
                        if pilot:
                            wait_for(lambda:browser_json('!!popupBoot.modules'),'Popup modules',22)
                            wait_for(lambda:browser_json('!!popupBoot.coast'),'Popup coast',22)
                        deadline=time.monotonic()+22
                        def first_popup_frame():
                            projection=item('cloudImageProjection')
                            return projection and not projection.property('loading') and browser_json(
                                'Number(document.body?.dataset.frames)>0','cloudImageProjection',deadline=deadline)
                        wait_for(first_popup_frame,'No island projection frame',22)
                    else:
                        observe(14000)
                    assert item('cloudImageProjection'),(field('time'),warnings)
                    projection=browser_json('document.body.dataset','cloudImageProjection')
                    assert projection.get('size')=='1280x720' and int(projection.get('frames',0))>0,projection
                    assert 'Fönster' in field('time'),field('time')
                    assert not browser_json('document.querySelector("#geom-context-image canvas[data-display]")!==null')
                    inset_count=browser_json('hd.length')
                    if pilot:
                        tools=item('adventureTools')
                        def pose():
                            return browser_json('[__view.x,__view.y,__view.z,__view.yaw,__view.pitch]')
                        home=pose()
                        # Exercise the pilot bridge and the normal display
                        # worker together. The atlas has its own zoom goal.
                        pilot_rail=item('pilotScale')
                        ordinary=projection_pixels()
                        tools.pilot.emit('chart',.19,0,'world:scale')
                        wait_for(lambda:item('worldReturn').isVisible() and
                                 abs(pilot_rail.property('value')-.19)<.0001,'No primary scale',12)
                        observe(250)
                        assert projection_pixels()!=ordinary,'Unchanged primary frame'
                        tools.pilot.emit('chart',2,0,'zoom')
                        observe(480)
                        assert abs(pilot_rail.property('value')-.19)<.0001,'Map moved the primary scale'
                        def ask_scale(command):
                            assert browser_json('''(()=>{
                                __composer.value='''+json.dumps(command)+''';
                                __composer.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
                                return true;
                            })()''')
                        ask_scale('@zoom universum')
                        try:
                            wait_for(lambda:browser_json("window.pilotFrame?.note?.includes('4096')===true"),
                                     'Missing stars in pilot',15)
                        except AssertionError as error:
                            raise AssertionError((field('status'),field('time'),browser_json(
                                '[window.pilotFrame?.range,window.pilotFrame?.note,window.pilotFrame?.error]'))) from error
                        assert projection_pixels()!=ordinary
                        for mode in ('curve','universe','both'):
                            key=item('skyMode_'+mode)
                            assert key.isVisible()
                            pos=key.mapToScene(QPointF(key.width()/2,key.height()/2))
                            QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,pos.toPoint())
                            wait_for(lambda:browser_json("window.pilotFrame?.skyMode")==mode,
                                     'Missing sky layer '+mode,5)
                            assert key.property('picked')
                        assert browser_json("window.pilotFrame?.field==='0'")
                        ask_scale('@stjärnfält 37')
                        wait_for(lambda:browser_json("window.pilotFrame?.field==='37'"),'Field change',5)
                        QTest.keyClick(view,Qt.Key_B)
                        wait_for(lambda:browser_json("window.pilotFrame?.field==='0'"),'Field undo',5)
                        QTest.keyClick(view,Qt.Key_N)
                        wait_for(lambda:browser_json("window.pilotFrame?.field==='37'"),'Field redo',5)
                        tools.pilot.emit('chart',0,0,'world:reset')
                        wait_for(lambda:not item('worldReturn').isVisible(),'No return from scale',3)
                        assert pose()==home,'Scale moved the traveller'
                        assert not warnings,warnings
                        print('GG_CLOUD_GEOMETRIC:'+json.dumps(dict(status='PASS',firstFrameMs=round(rows[0]['firstFrameMs']))),flush=True)
                        print('PASS geometric-context',flush=True)
                        return
                    if query=='@strand':
                        # Opening the panel must work without a manual scroll.
                        check_composited_inset()
                        assert 'RSI ' in field('coast') and 'förbättringar' in field('coast')
                        assert browser_json('document.getElementById("geom-context-coast").title').startswith('GG provade sektor ')
                        assert int(field('coast').split('RSI ')[1].split('/')[0])>9,field('coast')
                        browser_json('(document.getElementById("geom-context-image").scrollIntoView({block:"center"}),true)')
                        wait_for(lambda:item('cloudImageInset').isVisible(),'Missing inline projection',3)
                        projection_pixels('cloudImageInset')
                        check_composited_inset()
                        preview=item('cloudImagePreview')
                        mid=preview.mapToScene(QPointF(preview.width()/2,preview.height()/2)).toPoint()
                        end=mid+QPointF(90,-45).toPoint()
                        def pose():
                            return browser_json('[__view.x,__view.y,__view.z,__view.yaw,__view.pitch]')
                        home=pose()
                        tools=item('adventureTools')
                        assert tools.isVisible()
                        QTest.keyClick(view,Qt.Key_L)
                        wait_for(lambda:tools.property('panel')=='l','Missing field guide',3)
                        QTest.keyClick(view,Qt.Key_Escape)
                        wait_for(lambda:tools.property('panel')=='','Guide did not close',3)
                        QTest.mousePress(view,Qt.RightButton,Qt.NoModifier,mid)
                        QTest.mouseMove(view,end,40)
                        QTest.keyPress(view,Qt.Key_W)
                        observe(380)
                        QTest.keyRelease(view,Qt.Key_W)
                        QTest.mouseRelease(view,Qt.RightButton,Qt.NoModifier,end)
                        walk=pose()
                        assert walk[3]>home[3] and walk[4]>home[4] and walk[0]>home[0] and walk[2]<home[2],(home,walk)
                        QTest.keyPress(view,Qt.Key_Space)
                        observe(350)
                        QTest.keyRelease(view,Qt.Key_Space)
                        high=pose()
                        assert high[1]>walk[1]+.3,(walk,high)
                        QTest.keyPress(view,Qt.Key_Control)
                        observe(380)
                        QTest.keyRelease(view,Qt.Key_Control)
                        assert pose()[1]<high[1]-.3,(high,pose())
                        QTest.keyClick(view,Qt.Key_R)
                        wait_for(lambda:pose()==home,'Shared camera failed to reset',3)
                        # Exercise the actual Qt key bridge as well as the JS
                        # navigation tests. A normal ascent takes over four
                        # seconds to reach this height from the beach.
                        QTest.keyPress(view,Qt.Key_Shift)
                        QTest.keyPress(view,Qt.Key_Space)
                        try:
                            wait_for(lambda:pose()[1]>home[1]+24,'Missing Shift boost',4)
                        finally:
                            QTest.keyRelease(view,Qt.Key_Space)
                            QTest.keyRelease(view,Qt.Key_Shift)
                        QTest.keyClick(view,Qt.Key_R)
                        wait_for(lambda:pose()==home,'Sprint reset failed',3)
                        assert 'mätningar' in field('prediction'),field('prediction')
                        def landmark(name):
                            assert browser_json('''(()=>{
                                __composer.value='''+json.dumps(name)+''';
                                __composer.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
                                return true;
                            })()''')
                            wait_for(lambda:name in field('status'),'Missing landmark '+name,4)
                        QTest.keyClick(view,Qt.Key_H)
                        wait_for(lambda:tools.property('panel')=='h','Missing guilds',3)
                        def societies():
                            book=tools.property('book')
                            return book.toVariant().get('society',{}) if hasattr(book,'toVariant') else book.get('society',{})
                        wait_for(lambda:len(societies().get('list',()))==6,'Missing societies',5)
                        tools.command.emit('society',0,'join')
                        wait_for(lambda:societies()['list'][0]['member'],'No affiliation',4)
                        tools.command.emit('society',0,'take')
                        wait_for(lambda:societies().get('target')=='morgan','No contract',4)
                        QTest.keyClick(view,Qt.Key_Escape)
                        landmark('@morgan')
                        QTest.keyClick(view,Qt.Key_E)
                        wait_for(lambda:browser_json('window.__encounter?.kind==="fleet"'),'No privateer',6)
                        QTest.keyClick(view,Qt.Key_H)
                        wait_for(lambda:societies().get('target')=='england','No next contact',4)
                        QTest.keyClick(view,Qt.Key_Escape)
                        landmark('@janus')
                        QTest.keyClick(view,Qt.Key_E)
                        wait_for(lambda:browser_json('window.__encounter?.kind==="legend"'),'No temple',6)
                        landmark('@varg')
                        QTest.keyClick(view,Qt.Key_E)
                        wait_for(lambda:browser_json('window.__encounter?.kind==="forest"'),'No wolf response',4)
                        QTest.keyClick(view,Qt.Key_B)
                        wait_for(lambda:browser_json('Number.isInteger(window.__cursor)'),'No rewind',3)
                        at=browser_json('__cursor')
                        QTest.keyClick(view,Qt.Key_N)
                        wait_for(lambda:browser_json('__cursor')==at+60,'No forward step',3)
                        QTest.keyClick(view,Qt.Key_V)
                        wait_for(lambda:browser_json('__encounter.side')==-1,'No route branch',3)
                        landmark('@torget')
                        QTest.keyClick(view,Qt.Key_E)
                        wait_for(lambda:browser_json('window.__encounter?.kind==="roman"'),'No greeting',4)
                        wait_for(lambda:browser_json('__view.visitId===window.__shown'),'Market failed to present',22)
                        assert projection_pixels()
                        result['interaction']=dict(tickDelta=60,wolfBranch=True,market=True)
                        QTest.keyClick(view,Qt.Key_R)
                        wait_for(lambda:pose()==home,'Market reset failed',3)
                        browser_json('(document.getElementById("geom-context-play").click(),true)')
                        wait_for(lambda:'Fönster' in field('time') and browser_json('__view.visitId===window.__shown'),
                                 'No resume after seek',10)
                    colors=projection_pixels()
                    command='@vind höger' if query=='@eld' else '@natt'
                    assert browser_json('''(()=>{
                        __composer.value='''+json.dumps(command)+''';
                        __composer.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
                        const key=document.getElementById('geom-context-image');
                        key.dispatchEvent(new KeyboardEvent('keydown',{key:'d'}));return true;
                    })()''')
                    observe(500)
                    browser_json('document.getElementById("geom-context-image").dispatchEvent(new KeyboardEvent("keyup",{key:"d"}))')
                    observe(200)
                    assert projection_pixels()!=colors and command.split()[-1].strip('@') in field('status'),field('status')
                    if query=='@strand':
                        check_composited_inset()
                    assert browser_json('hd.length')==inset_count,'Hidden renderer kept drawing during projection'
                    assert not browser_json('errors')
                    samples=browser_json('hd.slice(1)')
                    rates=[r['fps'] for r in samples]
                    times=[r['gpuMs'] for r in samples[1:] if 'gpuMs' in r]
                    result[query]=dict(firstFrameMs=round(rows[0]['firstFrameMs']),intervals=len(rates),
                        fps=[round(r,1) for r in rates],popup=field('time'),
                        meanAfterStartup=round(sum(rates[1:])/(len(rates)-1),2),
                        medianGpu=sorted(times)[len(times)//2] if times else None,
                        maxP95=max((r['p95'] for r in samples[1:] if 'p95' in r),default=None),
                        training=status()['geometric']['service']['languageTrials']-before)
                    assert result[query]['training']>0,result
                    if query=='@eld':
                        root.setProperty('paneLive',False)
                        root.setVisible(False)
                        hidden_pixels=projection_pixels()
                        frames=int(browser_json('document.body.dataset.frames','cloudImageProjection'))
                        observe(2300)
                        assert projection_pixels()!=hidden_pixels
                        assert int(browser_json('document.body.dataset.frames','cloudImageProjection'))>frames
                        root.setVisible(True)
                        root.setProperty('paneLive',True)
                        observe(1000)
                    item('cloudImagePanel').dismiss()
                    wait_for(lambda:'Scen' in field('time'),'No inline cadence after close '+query,22 if query=='@strand' else 5)
                    click_dom('#geom-context-play')
                    wait_for(lambda:'pausad' in field('time'),'No reference still after pause',5)
                    if query=='@strand':
                        assert browser_json('document.querySelector("#geom-context-image canvas[data-display]").width')==1280
                        wait_for(lambda: browser_json('hd.at(-1).fps===0'),'Island clock did not stop',4)
                        wait_for(lambda:browser_json('!!document.querySelector("#geom-context-image canvas[data-parked]")'),
                                 'Frozen island did not release its renderer',6)
                        assert browser_json('''(()=>{
                            const ctx=new OffscreenCanvas(32,18).getContext("2d");
                            ctx.drawImage(document.querySelector("#geom-context-image canvas[data-parked]"),0,0,32,18);
                            return new Set(new Uint32Array(ctx.getImageData(0,0,32,18).data.buffer)).size;
                        })()''')>32,'Blank frozen scene'
                        click_dom('#geom-context-play')
                        wait_for(lambda:browser_json('hd.at(-1).fps>0'),'Island clock did not resume',12)
                        assert not browser_json('!!document.querySelector("#geom-context-image canvas[data-parked]")')
                        browser_json('(document.getElementById("geom-context-image").hidden=true)')
                        wait_for(lambda:browser_json('!!hd.at(-1).hidden'),'Offscreen draw loop still running',4)
                        stopped=browser_json('hd.length')
                        observe(1300)
                        assert browser_json('hd.length')==stopped
                        browser_json('(document.getElementById("geom-context-image").hidden=false)')
                        wait_for(lambda:browser_json('hd.at(-1).fps>0'),'Inline view did not wake up',5)
                        result[query]['freezeResume']=True
                    else:
                        assert browser_json('document.querySelector("#geom-context-image canvas:only-child").width')==320
                assert browser_json('__islandFieldFrames')==0,'Island requested a separate Optics landscape'
                if status()['geometric']['running']:
                    click_dom('#computer-pause')
                wait_for(lambda:not status()['geometric']['running'],'No training pause',15)
                policy=browser_json('window.ggRelationCloud.geometricSession().coast')
                assert len(policy)==18 and any(policy[:9]),policy
                model_root=host.store.root.with_name(host.store.root.name+'-models')
                raw=(model_root/'geometric-checkpoint.ggmodel').read_bytes()
                length=int.from_bytes(raw[12:16],'little')
                saved=json.loads(raw[32:32+length])['learningState']
                assert saved['coast']==policy
                motion=browser_json('window.ggRelationCloud.geometricSession().motion')
                assert len(motion)==15 and any(n!=2 for n in motion) and saved['motion']==motion,motion
                result['learnedMotionBins']=sum(n!=2 for n in motion)
                assert not warnings,warnings
                print('GG_CLOUD_GEOMETRIC:'+json.dumps(dict(status='PASS',**result)),flush=True)
                print('PASS geometric-context',flush=True)
                return
            # Explicitly exercise the serial/parallel WASM fallback. Qt can
            # still select D3D11 in the offscreen SwiftShader fixture.
            if os.environ.get('GG_TEST_AQUARIUS')=='1':
                assert browser_json('''(()=>{
                    Object.defineProperty(window,'OffscreenCanvas',{value:undefined});
                    return !window.OffscreenCanvas;
                })()''')
            click_dom('#geom-context-options > summary')
            click_dom('#geom-context-train')
            wait_for(lambda: browser_json('!document.getElementById("geom-context-train").disabled'),
                     'Context build did not finish',20)
            assert '9/9' in field('status'),field('status')
            assert '150000000000000' in ''.join(field('size').split()),field('size')
            assert '147000000' in ''.join(field('factors').split()),field('factors')
            def send_text_command(button, command, argument):
                click_dom(button)
                assert browser_json('document.getElementById("geom-context-prompt").value')==command+' '
                browser_json('document.getElementById("geom-context-prompt").value+='+json.dumps(argument))
                browser_json('document.getElementById("geom-context-prompt").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}))')
            send_text_command('#geom-context-generate','/text','hej')
            wait_for(lambda: field('time')!='—',
                     'Context inference did not finish',20)
            assert 'ms/steg' in field('time') and 'AI vid steg' in field('decoder'),field('status')
            assert field('output') not in ('—','','Inget förslag')
            click_dom('#geom-context-check')
            wait_for(lambda: field('score')!='—','Missing context comparison',20)
            assert field('score').count('/32')==2,field('score')
            result={key:field(key) for key in ('source','size','factors','time','decoder','score')}
            if os.environ.get('GG_TEST_AQUARIUS')=='1':
                result.update(automaticAquarius=True)
            assert status()['geometric']['running']
            # Use the actual chooser handler with a memory-only File. No
            # external file, desktop interaction or profile is required.
            def choose(size):
                return browser_json('''(() => {
                    const input=document.getElementById("geom-context-file"),transfer=new DataTransfer();
                    let seed=737;
                    const text=Uint8Array.from({length:'''+str(size)+'''},()=>{
                        seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return 32+(seed>>>0)%95;
                    });
                    transfer.items.add(new File([text],"context.txt",{type:"text/plain"}));
                    input.files=transfer.files;input.dispatchEvent(new Event('change'));
                    return input.disabled;
                })()''')
            def complete():
                return browser_json('!document.getElementById("geom-context-train").disabled')
            assert choose(4000000)
            wait_for(complete,'Long text build did not finish',40)
            assert '4000000' in ''.join(field('source').split()),field('status')
            result.update(build=field('status'),longMemory=field('size'))
            result.update(retainedBytes=status()['geometric']['textMemoryBytes'])
            assert 4000000<result['retainedBytes']<294027264,result
            click_dom('#geom-context-project')
            wait_for(lambda:'nollskilda' in field('projection'),'Missing matrix projection',20)
            result.update(projection=field('projection'),projectionTime=field('status'))
            send_text_command('#geom-context-document','/läs','hej')
            wait_for(complete,'Document inference did not finish',45)
            assert field('output').count('%')==3 and 'hel läsning' in field('time'),field('status')
            result.update(longRead=field('time'))
            assert choose(4000000)
            wait_for(lambda:'Bygger' in field('status'),'Second build did not start',5)
            click_dom('#geom-context-stop')
            wait_for(complete,'Stop did not cancel the context build',2)
            assert field('size')=='—' and 'frigjort' in field('status'),field('status')
            choose(4000001)
            wait_for(complete,'Oversized file was not rejected',5)
            assert 'UTF-8' in field('status'),field('status')
            click_dom('#geom-context-train')
            wait_for(complete,'Context rebuild did not finish',20)
            click_dom('#computer-pause')
            wait_for(lambda: not status()['geometric']['running'],'Pause did not settle',15)
            retained=field('size')
            click_dom('#section-advanced')
            click_dom('#geom-reference > summary')
            assert browser_json('''(() => {
                const input=document.getElementById('geom-context-weights'),transfer=new DataTransfer(),
                    cancel=document.getElementById('geom-context-cancel-reference');
                if(!input.checkVisibility()||!cancel.hidden)return false;
                transfer.items.add(new File([new Uint8Array(8)],'cancel.safetensors'));
                input.files=transfer.files;input.dispatchEvent(new Event('change'));
                if(!cancel.checkVisibility())return false;
                cancel.click();
                return cancel.hidden&&!input.disabled;
            })()''')
            assert field('reference')=='Avbruten.' and field('size')==retained!='—'
            click_dom('#section-work')
            click_dom('#geom-context-stop')
            assert field('size')=='—' and browser_json('document.getElementById("geom-context-generate").disabled')
            assert status()['geometric']['textMemoryBytes']==0
            click_dom('#section-advanced')
            assert browser_json('''(() => {
                const input=document.getElementById("geom-context-weights"),transfer=new DataTransfer();
                transfer.items.add(new File([new Uint8Array(8)],"incomplete.safetensors"));
                input.files=transfer.files;input.dispatchEvent(new Event('change'));
                return input.disabled;
            })()''')
            wait_for(lambda:'BF16' in field('reference'),'Incomplete reference accepted',5)
            click_dom('#section-work')
            if os.environ.get('GG_TEST_AQUARIUS')=='1':
                def ask(query):
                    browser_json('document.getElementById("geom-context-prompt").value='+json.dumps(query if query.startswith('@') else '/scen '+query))
                    browser_json('document.getElementById("geom-context-prompt").dispatchEvent(new Event("input"))')
                    click_dom('#geom-context-resolve')
                    wait_for(complete,'Aquarius request did not settle',25)

                def pixels():
                    return browser_json('''(() => {
                        const c=document.querySelector('#geom-context-image canvas');
                        if(!c||c.width!==320||c.height!==180)return null;
                        const data=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
                        return new Set(data).size>16?c.toDataURL():null;
                    })()''')

                click_dom('#geom-context-aquarius')
                wait_for(complete,'Aquarius did not load',30)
                assert '419 operatorer' in field('source') and '253/256' in field('source'),field('status')
                assert '9/9' in field('status') and 'WASM' in field('size'),field('size')
                result.update(aquariusBuild=field('status'),aquariusMemory=field('size'))
                ask('sunlit meadow with wildflowers and a stream')
                assert 'WASM-laganrop' in field('time') and pixels(),(field('time'),field('status'))
                assert browser_json('''(() => {
                    const image=document.getElementById('geom-context-image'),b=image.getBoundingClientRect(),
                        panel=image.closest('.tool-panel').getBoundingClientRect();
                    return b.top>=panel.top-1&&b.bottom<=panel.bottom+1;
                })()'''), 'New preview was left outside the visible panel after using the chat'
                assert 'GG:s övningsförslag' in field('lesson') and 'AI vid steg' in field('decoder')
                result.update(aquariusField=field('time'))
                before=browser_json('window.ggRelationCloud.geometricSession().materials.length')
                click_dom('#geom-context-learn')
                wait_for(complete,'Aquarius lesson did not settle',20)
                assert browser_json('window.ggRelationCloud.geometricSession().materials.length')==before+1,field('status')
                ask('write a C function to sort integers')
                assert len(field('code'))>100 and 'program' in field('time'),field('status')
                assert 'Ingen tydlig träff' in field('output') and not field('lesson')
                ask('a glass of water')
                assert 'fluid' in field('output') and not field('code')
                ask('design a sapphire lens 25.4mm diameter with 100mm focal length')
                assert 'lens' in field('time') and pixels() and 'WASM-laganrop' not in field('time')
                ask('@crystallizeQuery')
                assert 'engine/src/crystalCore.ts' in field('output') and not field('code')
                click_dom('#geom-context-import')
                wait_for(complete,'Source did not load into the nine spheres',30)
                assert 'engine/src/crystalCore.ts' in field('source') and '9/9' in field('status'),field('status')
                send_text_command('#geom-context-generate','/text','function')
                wait_for(complete,'No readout after source load',20)
                assert 'AI vid steg' in field('decoder') and 'ms/steg' in field('time')
                result.update(aquariusSource=True)
                click_dom('#geom-context-aquarius')
                wait_for(complete,'Aquarius did not reload',30)
                assert 'crystalCore' not in field('source') and '9/9' in field('status')
                ask('@eld')
                frame=pixels()
                assert frame and browser_json('document.getElementById("geom-context-back").disabled')
                def panel_point(name):
                    target=item(name)
                    assert target and target.isVisible(),name
                    return target.mapToScene(QPointF(target.width()/2,target.height()/2)).toPoint()
                def panel_click(name):
                    QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,panel_point(name))
                    QTest.qWait(40)
                def panel_drag(name,dx,dy):
                    origin=panel_point(name)
                    end=origin+QPointF(dx,dy).toPoint()
                    QTest.mousePress(view,Qt.LeftButton,Qt.NoModifier,origin)
                    QTest.mouseMove(view,end,30)
                    QTest.mouseRelease(view,Qt.LeftButton,Qt.NoModifier,end)
                    QTest.qWait(30)
                image_panel=item('cloudImagePanel')
                preview=item('cloudImagePreview')
                def matches_frame():
                    return preview.property('source').toString()==pixels() and preview.property('paintedWidth')>320
                click_dom('#geom-context-image')
                wait_for(lambda:image_panel.isVisible() and matches_frame(),'Aquarius preview did not open')
                panel_drag('cloudImagePreview',80,35)
                wait_for(lambda:pixels()!=frame and matches_frame(),'Orbit did not change the preview')
                QTest.keyClick(view,Qt.Key_R)
                wait_for(lambda:pixels()==frame and matches_frame(),'Orbit reset changed the simulation')
                result.update(fireOrbit=True)
                assert abs(preview.property('paintedWidth')/preview.property('paintedHeight')-16/9)<.01
                initial=(image_panel.x(),image_panel.y(),image_panel.width(),image_panel.height())
                panel_drag('cloudImagePanelTitle',-20,-20)
                panel_drag('cloudImagePanelGrip',-48,-32)
                assert image_panel.x()<initial[0] and image_panel.y()<initial[1]
                assert image_panel.width()<initial[2] and image_panel.height()<initial[3],(
                    initial,image_panel.x(),image_panel.y(),image_panel.width(),image_panel.height(),warnings)
                panel_click('cloudImagePanelMaximize')
                assert image_panel.width()==view.width() and image_panel.height()==view.height()
                panel_click('cloudImagePanelMaximize')
                assert image_panel.width()<initial[2]
                # The preview overlaps the World controls in this small fixture.
                browser_json('(document.getElementById("geom-context-forward").click(),true)')
                wait_for(complete,'World did not advance',20)
                assert pixels()!=frame
                wait_for(matches_frame,'Preview did not follow World')
                browser_json('(document.getElementById("geom-context-back").click(),true)')
                wait_for(complete,'World did not rewind',20)
                assert pixels()==frame
                wait_for(matches_frame,'Preview did not rewind with World')
                play=item('cloudImagePanelAction')
                baseline_bytes=status()['geometric']['textMemoryBytes']
                wait_for(lambda:play.isVisible() and play.isEnabled(),'Missing floating play control')
                assert 'SPELA' in play.property('text')
                assert browser_json('''(() => {
                    const c=document.querySelector('#geom-context-image canvas'),ctx=c.getContext('2d');
                    const draw=ctx.putImageData.bind(ctx);
                    window.__fire={count:0};
                    ctx.putImageData=(...args)=>{window.__fire.count++;return draw(...args);};
                    return true;
                })()''')
                panel_click('cloudImagePanelAction')
                wait_for(lambda:'PAUSA' in play.property('text'),'Floating play did not start')
                wait_for(lambda:'× realtid' in field('time'),'No live simulation clock',8)
                assert browser_json('document.getElementById("geom-context-play").getAttribute("aria-pressed")')=='true'
                rates=[field('time')]
                for _ in range(9):
                    QTest.qWait(1100)
                    rates.append(field('time'))
                painter_bytes=status()['geometric']['textMemoryBytes']-baseline_bytes
                assert 0<painter_bytes<6*1024*1024,painter_bytes
                delivered=browser_json('window.__fire.count')
                assert delivered>5 and all('× realtid' in r for r in rates),rates
                assert preview.property('source').toString()!=frame
                root.setProperty('paneLive',False)
                root.setVisible(False)
                last=preview.property('source')
                wait_for(lambda:preview.property('source')!=last,'Floating fire froze away from lab',6)
                panel_click('cloudImagePanelAction')
                wait_for(lambda:'SPELA' in play.property('text') and play.isEnabled(),'Floating pause did not settle',5)
                root.setVisible(True)
                root.setProperty('paneLive',True)
                wait_for(matches_frame,'Pause did not restore full resolution')
                frozen=pixels()
                count=browser_json('window.__fire.count')
                QTest.qWait(350)
                assert pixels()==frozen and browser_json('window.__fire.count')==count
                assert status()['geometric']['textMemoryBytes']==baseline_bytes
                result.update(firePreview=True,fireRates=rates,fireFrames=delivered,firePainterBytes=painter_bytes)
                panel_click('gameEngineFloatModel')
                root.setVisible(False)
                assert image_panel.isVisible() and item('cloudModelPanel').isVisible()
                assert item('cloudModelPanel').z()>image_panel.z() and matches_frame()
                root.setVisible(True)
                panel_click('cloudModelPanelClose')
                panel_click('cloudImagePanelClose')
                assert not image_panel.isVisible() and preview.property('source').isEmpty()
                result.update(imagePanel=True)
                click_dom('#geom-context-back')
                wait_for(complete,'Rewind after playback did not finish',8)
                assert pixels() and pixels()!=frozen
                click_dom('#geom-context-play')
                wait_for(lambda:browser_json('window.__fire.count')>count+3,'Inline playback did not resume',5)
                click_dom('#geom-context-play')
                wait_for(lambda:'pausad' in field('time') and pixels(),'Inline pause did not settle',5)
                assert not status()['geometric']['running']
                result.update(inlineFire=True)
                result.update(aquariusRewind=True,aquariusLesson=True,worldMemory=field('size'))
                count=browser_json('window.__fire.count')
                click_dom('#geom-context-play')
                wait_for(lambda: browser_json('window.__fire.count')>count+2,'Playback did not restart',6)
                ask('@komponenter')
                QTest.qWait(250)
                assert not pixels() and browser_json('document.getElementById("geom-context-motion").hidden')
                assert status()['geometric']['textMemoryBytes']==baseline_bytes
                assert len(field('output').split('\n\n'))==11 and 'morphosoftspace' in field('output')
                assert status()['geometric']['textMemoryBytes']<40*1024*1024,field('size')
                # Aquarius joins the same training run without any source switches.
                click_dom('#geom-context-options > summary')
                assert browser_json('''(() => {
                    const sources=document.getElementById('geom-sources');
                    const counter=document.getElementById('geom-context-rounds');
                    return !sources.querySelector('input[type=checkbox]') &&
                        sources.querySelectorAll('#geom-source-rows dd').length===5 &&
                        counter.offsetWidth>0 && /texter|text /.test(counter.textContent);
                })()''')
                click_dom('#geom-context-options > summary')
                click_dom('#computer-start')
                wait_for(lambda:((status()['geometric'].get('service') or {}).get('lastLanguageDecision') or {}).get('aquariusExample'),
                         'No mixed GG + Aquarius pass completed',25)
                assert '/676' in field('rounds')
                # The light command arrives while the first scene is still being built.
                assert browser_json('''(() => {
                    const input=document.getElementById('geom-context-prompt');
                    for(const q of ['@landskap','@skymning']){
                        input.value=q;
                        input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
                    }
                    return true;
                })()''')
                wait_for(lambda:'× realtid' in field('time'),'Field did not start with the live model',8)
                assert 'skymning' in field('status'),field('status')
                assert 'WASD' in field('nav') and 'AI vid steg' in field('decoder')
                result.update(fieldRate=field('time'))
                click_dom('#geom-context-play')
                wait_for(lambda:'pausad' in field('time') and pixels(),'Field did not pause',6)
                home=pixels()
                ask('@natt')
                wait_for(lambda:pixels()!=home,'GG night light had no effect',5)
                night=pixels()
                click_dom('#geom-context-image')
                wait_for(lambda:image_panel.isVisible() and matches_frame(),'Field preview did not open')
                panel_click('cloudImagePreview')
                QTest.keyPress(view,Qt.Key_W)
                QTest.qWait(420)
                QTest.keyRelease(view,Qt.Key_W)
                wait_for(lambda:pixels()!=night and matches_frame(),'Walking did not move the camera',5)
                QTest.keyClick(view,Qt.Key_R)
                wait_for(lambda:pixels()==night and matches_frame(),'Walking reset lost the active sky',5)
                panel_click('cloudImagePanelClose')
                result.update(walkAndLights=True)
                ask('@strand')
                # The software-only fixture cannot display the archipelago.
                # Keep the query and allow a retry without starting @landskap.
                wait_for(lambda:'försöka igen' in field('time'),'No island retry',8)
                assert 'WebGL 2' in field('time'),field('time')
                assert browser_json('document.querySelector("#geom-context-image canvas").hasAttribute("data-awaiting-island")')
                click_dom('#geom-context-play')
                wait_for(lambda:'försöka igen' in field('time'),'Island retry failed',6)
                assert browser_json('document.querySelector("#geom-context-image canvas").hasAttribute("data-awaiting-island")')
                result.update(islandRetry=True)
                ask('@eld')
                wait_for(lambda:'× realtid' in field('time'),'Chat did not start fire',8)
                assert 'GG valde vind' in field('status'),field('status')
                assert status()['geometric']['running']
                result.update(jointFireRate=field('time'))
                assert browser_json('''(() => {
                    window.__sameFire=document.querySelector('#geom-context-image canvas');
                    const input=document.getElementById('geom-context-prompt');
                    input.value='@vind vänster';
                    input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
                    return true;
                })()''')
                wait_for(lambda:'Vind · vänster' in field('status'),'Wind command missing')
                assert browser_json('window.__sameFire===document.querySelector("#geom-context-image canvas")')
                assert '× realtid' in field('time')
                panel_click('gameEngineFloatModel')
                model_panel=item('cloudModelPanel')
                assert model_panel.isVisible() and browser.isVisible()
                assert browser.parentItem()!=cloud
                before_float=status()['geometric']['service']['passes']
                root.setProperty('paneLive',False)
                root.setVisible(False)
                root.setProperty('experiment','relations')
                wait_for(lambda:status()['geometric']['service']['passes']>=before_float+2,
                         'Model stopped on workspace switch',15)
                assert model_panel.isVisible() and cloud.property('sceneActive') and browser.isVisible()
                assert not browser_json('document.hidden') and status()['geometric']['running']
                root.setProperty('experiment','cloud')
                root.setVisible(True)
                root.setProperty('paneLive',True)
                panel_click('cloudModelPanelClose')
                assert not model_panel.isVisible() and browser==item('gameEngineCloudBrowser')
                assert browser.parentItem()==cloud and status()['geometric']['running']
                result.update(liveModelPanel=True)
                click_dom('#computer-pause')
                wait_for(lambda:not status()['geometric']['running'],'Mixed learning did not pause',15)
                wait_for(lambda:'pausad' in field('time') and pixels(),'Master pause did not settle the image',6)
                assert field('live')=='PAUSAD'
                frozen=pixels()
                click_dom('#computer-start')
                wait_for(lambda:'× realtid' in field('time') and status()['geometric']['running'],
                         'Master resume did not restore both workers',10)
                click_dom('#computer-pause')
                wait_for(lambda:not status()['geometric']['running'] and 'pausad' in field('time') and pixels(),
                         'Second master pause did not settle',15)
                assert frozen!=pixels() and 'Vind · vänster' in field('status')
                result.update(continuousScene=True)
                result.update(aquariusPass=True)
                click_dom('#geom-context-stop')
                assert status()['geometric']['textMemoryBytes']==0 and not pixels()
                assert not field('code') and not field('lesson')
                assert browser_json('''(() => {
                    return document.getElementById('geom-context-rounds').offsetWidth>0;
                })()''')
                assert field('rounds')=='ej laddad'
            times=sorted(browser_json('''(() => {
                window.__passObserver.disconnect();return window.__passTimes;
            })()'''))
            assert times
            result.update(displayedPasses=len(times),medianPassMs=times[len(times)//2],maxPassMs=max(times))
            result.update(nativeReplies=sum(reply['status']=='PASS' for reply in host.causal_completions))
            if os.environ.get('GG_GEOMETRIC_FRAME_NATIVE_CAUSAL')=='1':
                assert result['nativeReplies']>0,result
            held_model=browser_json('window.ggRelationCloud.geometricModel()')
            held_session=browser_json('window.ggRelationCloud.geometricSession()')
            root.setProperty('experiment','relations')
            wait_for(lambda:item('gameEngineCloudLab') is None,'Geometric page did not unload')
            root.setProperty('experiment','cloud')
            cloud=wait_for(lambda:item('gameEngineCloudLab'),'Geometric page did not recreate')
            wait_for(lambda:cloud.property('ready'),'Geometric page did not become ready after reload')
            wait_model_lookup()
            assert browser_json('window.ggRelationCloud.geometricModel()')==held_model
            assert browser_json('window.ggRelationCloud.geometricSession()')==held_session
            assert status()['geometric']['textMemoryBytes']==0
            result.update(exactResume=True)
            click_dom('#computer-start')
            wait_for(lambda: (status()['geometric'].get('service') or {}).get('languageTrials',0)>=1
                     and status()['geometricVisualization']['verified'],
                     'Normal START did not resume verified AI work after loading the checkpoint',20)
            click_dom('#computer-pause')
            wait_for(lambda:not status()['geometric']['running'],'Resumed AI did not pause',15)
            result.update(resumedAI=True)
            assert not warnings,warnings
            print('GG_CLOUD_GEOMETRIC:'+json.dumps(dict(status='PASS',**result)),flush=True)
            print('PASS geometric-context',flush=True)
            return

        if scenario == 'processor':
            from backend.game_engine_model_store import validate_model_file
            assert status()['geometric']['ready'], status()
            # A normal probe saves the existing v2 learned machine first; the
            # program upgrade must keep it and its learned parameters intact.
            probe = browser_async('window.ggRelationCloud.predictGeometric("hej ")', seconds=20)
            assert probe['ok'], probe
            model_root = host.store.root.with_name(host.store.root.name+'-models')
            checkpoint = model_root/'geometric-checkpoint.ggmodel'
            old_raw = checkpoint.read_bytes()
            held = browser_async('''(async()=>{
                const G=await import(new URL('RelationCloudGeometricComputer.js',location.href));
                const s=G.inspect(window.ggRelationCloud.geometricModel());
                window.__heldNN=Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(s[k])]));
                return {steps:s.steps,points:window.ggRelationCloud.status().pointCount};
            })()''')
            assert held['ok'], held
            click_dom('#section-advanced')
            click_dom('details.geometric-program > summary')
            click_dom('#geom-program-run')
            wait_for(lambda:not status()['computer']['active'] and not status()['geometric']['running']
                     and (status()['geometric'].get('processor') or {}).get('trapCode')==1,
                     'Shared geometric program did not finish and release ownership', 25)
            checked = browser_async('''(async()=>{
                const G=await import(new URL('RelationCloudGeometricComputer.js',location.href));
                const a=window.ggRelationCloud,m=a.geometricModel(),s=G.inspect(m),p=G.inspectProcessor(m),d=G.describe(m);
                return {sameNN:JSON.stringify(window.__heldNN)===JSON.stringify(Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(s[k])]))),
                    schema:m.schema,clouds:m.scene.geometry.clouds,points:m.scene.geometry.count,
                    retired:p.retired,pc:p.pc,trap:p.trapCode,answer:p.registers[10],loaded:p.registers[4],
                    ram:new DataView(p.ram.buffer).getUint32(256,true),usage:d.memoryUsage,
                    canvases:document.querySelectorAll('canvas').length,
                    rate:document.getElementById('virtual-work-value').textContent,
                    result:document.getElementById('geom-program-result').textContent,
                    capacity:document.getElementById('virtual-memory-meter').dataset};
            })()''')
            assert checked['ok'], checked
            check = checked['value']
            assert check['sameNN'] and check['schema']=='gg.cloud-geometric-computer.model.v3', check
            assert check['clouds']==9 and check['points']==held['value']['points'] and check['canvases']==1, check
            assert check['retired']==64 and check['pc']==36 and check['trap']==1, check
            assert check['answer']==check['loaded']==check['ram']==78, check
            assert 'instr/s' in check['rate'] and '78' in check['result'], check
            assert int(check['capacity']['usedBits'])==check['usage']['usedBits'], check
            assert check['usage']['usedBytes']==sum(check['usage'][k] for k in ('weightsBytes','workBytes','controlBytes','processorBytes')),check
            raw = checkpoint.read_bytes()
            native = validate_model_file(raw)
            assert native['processor']['retired']==64 and native['processor']['trapCode']==1, native
            assert native['bytes']==len(raw) and len(raw)<1048576, native
            assert old_raw in [p.read_bytes() for p in model_root.glob('*.ggmodel') if p!=checkpoint], 'Prior v2 file was not preserved'
            saved = browser_json('window.ggRelationCloud.geometricModel()')
            session = browser_json('window.ggRelationCloud.geometricSession()')
            root.setProperty('experiment','relations')
            wait_for(lambda:item('gameEngineCloudLab') is None,'Processor page did not unload')
            root.setProperty('experiment','cloud')
            cloud=wait_for(lambda:item('gameEngineCloudLab'),'Processor page did not recreate')
            wait_for(lambda:cloud.property('ready'),'Processor page did not become ready after reload')
            wait_model_lookup()
            assert browser_json('window.ggRelationCloud.geometricModel()')==saved
            assert browser_json('window.ggRelationCloud.geometricSession()')==session
            assert not status()['computer']['active'] and status()['sharedGeometry']['owner']=='geometric', status()
            # Reading a learned prediction still executes on the same machine
            # and must preserve the appended architectural processor memory.
            result = browser_async('window.ggRelationCloud.predictGeometric("hej ")', seconds=20)
            assert result['ok'], result
            current = validate_model_file(checkpoint.read_bytes())
            assert current['processor']==native['processor'], current
            assert not host.gpu_requests and not warnings, (host.gpu_requests,warnings)
            print('GG_CLOUD_PROCESSOR:'+json.dumps(dict(status='PASS',sameLearnedParameters=True,
                exactReload=True,retiredInstructions=64,answer=78,checkpointBytes=len(raw),
                oneSharedGeometry=True,priorCheckpointPreserved=True,mainRestarted=False,
                scope='Isolated QtWebEngine, actual DOM/shared controller/native model store; CPU only, not a Doom or GPU throughput test.')),flush=True)
            print('PASS processor',flush=True)
            return

        if scenario == 'geometric-frame-rate':
            frame_reference_state_root=Path(os.environ['GG_DESKTOP_STATE_ROOT']).resolve()
            frame_reference_state_root.mkdir(parents=True,exist_ok=True)
            frame_reference_scratch=tempfile.TemporaryDirectory(prefix='frame-worker-fixture-',dir=frame_reference_state_root)
            reference_root=Path(frame_reference_scratch.name).resolve()
            assert reference_root.is_relative_to(frame_reference_state_root),'CADENCE_WORKER_FIXTURE_TARGET'
            capability_file=reference_root/'CausalWorkerCapabilities.mjs'
            capability_bytes=frame_capability_source.encode('utf-8')
            assert len(capability_bytes)<=16384,'CADENCE_WORKER_CAPABILITY_BUDGET'
            capability_file.write_bytes(capability_bytes)
            frame_capability_fixture={'workerURL':capability_file.as_uri(),'sourceBytes':len(capability_bytes),
                'fixtureFileCount':1,'fixtureFileBytes':len(capability_bytes)}
            if frame_score_reference is not None:
                kernel_file=reference_root/'KernelFullHeadReference.mjs'
                core_file=reference_root/'CoreFullScoreReference.mjs'
                worker_file=reference_root/'ValidationWorkerFullScoreReference.mjs'
                register_file=reference_root/'RegisterReference.mjs'
                task_file=reference_root/'PagedTaskProfile.mjs'
                def fixture_source(key):
                    source=frame_score_reference.get(key,'')
                    for marker,path in [('REGISTER',register_file),('KERNEL',kernel_file),('CORE',core_file),('TASK',task_file)]:
                        source=source.replace('__GG_FRAME_REFERENCE_'+marker+'_FILE__',path.as_uri())
                    return source.encode('utf-8')
                register_bytes=fixture_source('register')
                kernel_bytes=fixture_source('kernel')
                core_bytes=fixture_source('core')
                worker_bytes=fixture_source('worker')
                task_bytes=fixture_source('task')
                assert b'__GG_FRAME_REFERENCE_' not in register_bytes+kernel_bytes+core_bytes+worker_bytes+task_bytes,'CADENCE_SCORE_REFERENCE_FILE_IMPORT'
                fixture_file_bytes=len(register_bytes)+len(kernel_bytes)+len(core_bytes)+len(worker_bytes)+len(task_bytes)
                assert fixture_file_bytes+len(capability_bytes)<=1024*1024,'CADENCE_SCORE_REFERENCE_FILE_BUDGET'
                if register_bytes:register_file.write_bytes(register_bytes)
                if task_bytes:task_file.write_bytes(task_bytes)
                kernel_file.write_bytes(kernel_bytes)
                core_file.write_bytes(core_bytes)
                worker_file.write_bytes(worker_bytes)
                frame_score_reference={'workerURL':worker_file.as_uri(),'kernelSourceBytes':len(kernel_bytes),
                    'coreSourceBytes':len(core_bytes),'workerSourceBytes':len(worker_bytes),'registerSourceBytes':len(register_bytes),
                    'taskSourceBytes':len(task_bytes),'taskProfile':bool(frame_score_reference.get('taskProfile')),
                    'profileReference':bool(frame_score_reference.get('profileReference')),
                    'fixtureFileCount':3+bool(register_bytes)+bool(task_bytes),'fixtureFileBytes':fixture_file_bytes,'scope':frame_score_reference['scope']}
            instrumented=browser_async(r'''(async()=>{
                const workerCapabilities=async role=>{
                    const fixture=__GG_FRAME_CAPABILITY_FIXTURE__;let worker=null,timeout=null;
                    const brief=message=>String(message??'Worker error without a message')
                        .replace(/\b(?:blob:|file:)[^\s"'<>]+/g,'<owned-module>').replace(/\s+/g,' ').slice(0,240),
                        scope='Owned file-origin module worker with no imports, same type/name constructor settings as production role, observed before wrappers and START. Only location protocol is reported. Runtime capability evidence only; not throughput or proof of Core execution.';
                    try{
                        worker=new Worker(fixture.workerURL,{name:role,type:'module'});
                        const result=await new Promise(resolve=>{let settled=false;const finish=value=>{if(settled)return;settled=true;resolve(value);};
                            worker.onmessage=event=>finish({status:'PASS',...event.data});
                            worker.onerror=event=>finish({status:'ERROR',message:brief(event.message)});
                            worker.onmessageerror=()=>finish({status:'ERROR',message:'Worker capability message could not be decoded'});
                            timeout=setTimeout(()=>finish({status:'TIMEOUT',timeoutMs:2500}),2500);
                        });
                        return {...result,sourceBytes:fixture.sourceBytes,fixtureFileCount:fixture.fixtureFileCount,scope};
                    }catch(error){return {status:'ERROR',message:brief(error?.message),sourceBytes:fixture.sourceBytes,fixtureFileCount:fixture.fixtureFileCount,scope};}
                    finally{if(timeout!==null)clearTimeout(timeout);worker?.terminate();}
                };
                const causalWorkerCapabilities=await workerCapabilities('gg-geometric-causal'),
                    computeWorkerCapabilities=__GG_FRAME_PRIMARY_COMPARE__?await workerCapabilities('gg-geometric-compute'):null;
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),m=window.ggRelationCloud.geometricModel(),admission=[];
                for(let i=0;i<3;i++){const t=performance.now();C.describe(m,{includeObservation:true});admission.push(performance.now()-t);}
                const requestedCausalLanes=__GG_FRAME_CAUSAL_LANES__,nativeHardwareConcurrency=navigator.hardwareConcurrency,
                    nativeHardwareDescriptor=Object.getOwnPropertyDescriptor(navigator,'hardwareConcurrency');
                if(requestedCausalLanes!==null)Object.defineProperty(navigator,'hardwareConcurrency',{get:()=>requestedCausalLanes+2,configurable:true});
                const scoreReference=__GG_FRAME_SCORE_REFERENCE__,referenceWorkerURL=scoreReference?.workerURL??null;
                const p=window.__geometricDispatchProbe={pending:new Map(),activeTask:null,samples:[],ingress:[],events:[],requests:new Map(),posted:[],eventsTruncated:false,live:true,workerSequence:0,
                        workerStarts:{},
                        taskProfiles:[],taskProfileCount:0,taskProfileDropped:0,taskProfileInvalid:0,
                        counts:{posted:0,events:0,samples:0,ingress:0},dropped:{posted:0,events:0,samples:0,ingress:0,requests:0,pendingACKs:0},postsByKind:{}},
                    nativeWorker=window.Worker,nativeTimer=window.setTimeout,nativePost=scheduler.postTask.bind(scheduler),seen=new WeakSet();
                p.causalLanesFixture={requested:requestedCausalLanes,nativeHardwareConcurrency,reportedHardwareConcurrency:navigator.hardwareConcurrency,
                    scope:'Owned Qt fixture only: optional navigator hardwareConcurrency override exercises the existing production adaptive lane selector; it does not add physical cores or alter worker arithmetic.'};
                p.causalWorkerCapabilities=causalWorkerCapabilities;
                p.computeWorkerCapabilities=computeWorkerCapabilities;
                p.scoreReferenceFixture={enabled:!!scoreReference,workerConstructions:0,workerReady:0,terminalResults:0,terminalErrors:0,
                    constructionErrors:0,workerBootErrors:0,firstWorkerError:null,
                    kernelSourceBytes:scoreReference?.kernelSourceBytes??0,coreSourceBytes:scoreReference?.coreSourceBytes??0,workerSourceBytes:scoreReference?.workerSourceBytes??0,
                    registerSourceBytes:scoreReference?.registerSourceBytes??0,
                    taskSourceBytes:scoreReference?.taskSourceBytes??0,taskProfile:scoreReference?.taskProfile===true,
                    profileReference:scoreReference?.profileReference===true,
                    fixtureFileCount:scoreReference?.fixtureFileCount??0,fixtureFileBytes:scoreReference?.fixtureFileBytes??0,
                    scope:scoreReference?.scope??'Current production scoring in every worker; no full-score reference substitution.'};
                function workerError(message,line=null,column=null){if(p.scoreReferenceFixture.firstWorkerError!==null)return;
                    p.scoreReferenceFixture.firstWorkerError={message:String(message??'Worker error without a message')
                        .replace(/\b(?:blob:|file:)[^\s"'<>]+/g,'<owned-module>').replace(/\s+/g,' ').slice(0,240),line,column};}
                function record(event){p.counts.events++;if(p.events.length<8192)p.events.push(event);
                    else{p.dropped.events++;p.eventsTruncated=true;}}
                function timed(callback){return function(...args){
                    if(!p.live||seen.has(callback))return callback(...args);seen.add(callback);
                    const started=performance.now(),previous=p.activeTask,task={started,acks:[]};p.activeTask=task;
                    try{return callback(...args);}
                    finally{p.activeTask=previous;if(task.acks.length){p.counts.samples++;if(p.samples.length<8192){
                        const single=task.acks.length===1,packet=task.acks[0];
                        p.samples.push({kind:single?packet.kind:'scalar-batch',packets:task.acks.length,
                            waitMs:single?started-packet.at:null,runMs:performance.now()-started});}else p.dropped.samples++;}}
                };}
                window.setTimeout=function(callback,ms,...args){return nativeTimer.call(this,typeof callback==='function'&&callback.name==='run'?timed(callback):callback,ms,...args);};
                scheduler.postTask=function(callback,options){return nativePost(callback.name==='run'?timed(callback):callback,options);};
                window.Worker=function(url,options){const referenceWorker=!!referenceWorkerURL&&options?.name==='gg-geometric-causal';let worker;
                    try{worker=new nativeWorker(referenceWorker?referenceWorkerURL:url,options);}
                    catch(error){if(referenceWorker){p.scoreReferenceFixture.constructionErrors++;workerError(error?.message);}throw error;}
                    if(referenceWorker)p.scoreReferenceFixture.workerConstructions++;
                    if(referenceWorker)worker.addEventListener('error',event=>{if(p.live){p.scoreReferenceFixture.workerBootErrors++;
                        workerError(event.message,Number.isFinite(event.lineno)?event.lineno:null,Number.isFinite(event.colno)?event.colno:null);}});
                    if(['gg-geometric-compute','gg-geometric-causal'].includes(options?.name)){
                        p.workerStarts[options.name]=(p.workerStarts[options.name]??0)+1;
                        const nativeSend=worker.postMessage,nativeTerminate=worker.terminate,workerId=++p.workerSequence,workerRole=options.name,
                            keyFor=id=>JSON.stringify([workerId,id]);
                        worker.postMessage=function(data,...args){
                            if(p.live&&data?.kind==='ack'){
                                const key=JSON.stringify([workerId,data.id,data.seq]),packet=p.pending.get(key);p.pending.delete(key);
                                if(packet&&p.activeTask)p.activeTask.acks.push(packet);
                            }
                            if(p.live&&['train','grow','causal-score','causal-train','causal-grow-train','causal-generate','causal-gradient','causal-apply'].includes(data?.kind)){
                                // The previous producer's ordered live packets
                                // have been drained before a new one is posted.
                                // Separate lane ids: each causal worker starts
                                // its own request counter at1.
                                for(const key of p.pending.keys()){
                                    const [lane,id]=JSON.parse(key);if(lane===workerId&&id!==data.id)p.pending.delete(key);
                                }
                                if(p.requests.size>=2048){p.requests.delete(p.requests.keys().next().value);p.dropped.requests++;}
                                const id=keyFor(data.id),at=performance.now();
                                p.requests.set(id,{id,workerId,workerRole,requestId:data.id,kind:data.kind,at,steps:data.options?.steps??null});
                                p.counts.posted++;p.postsByKind[data.kind]=(p.postsByKind[data.kind]??0)+1;
                                if(p.posted.length<256)p.posted.push({id,workerId,workerRole,requestId:data.id,kind:data.kind,at});else p.dropped.posted++;
                            }
                            return nativeSend.call(this,data,...args);
                        };
                        worker.terminate=function(...args){
                            if(p.live){const at=performance.now();for(const [id,request] of p.requests)if(request.workerId===workerId){
                                record({kind:'terminated',id,workerId,workerRole,requestId:request.requestId,at,jobKind:request.kind,
                                    status:'TERMINATED',jobWallMs:at-request.at,requestPostedAt:request.at});p.requests.delete(id);
                            }for(const key of p.pending.keys())if(JSON.parse(key)[0]===workerId)p.pending.delete(key);}
                            return nativeTerminate.call(this,...args);
                        };
                        const descriptor=Object.getOwnPropertyDescriptor(nativeWorker.prototype,'onmessage');let assigned=null;
                        Object.defineProperty(worker,'onmessage',{configurable:true,get(){return assigned;},set(callback){assigned=callback;
                            descriptor.set.call(worker,callback?function(event){const at=performance.now(),data=event.data;
                                // The diagnostic envelope never reaches the production
                                // client, including after this probe stops observing.
                                if(data?.schema==='gg.test.causal-task-profile.v1'&&data.kind==='owned-task-profile'){
                                    if(p.live&&referenceWorker&&scoreReference?.taskProfile){
                                        const request=p.requests.get(keyFor(data.id)),trace=data.trace,
                                            finite=n=>Number.isFinite(n)&&n>=0&&n<=60000,
                                            exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)
                                                &&Object.keys(value).length===keys.length&&keys.every(key=>Object.hasOwn(value,key)),
                                            metric=value=>exact(value,['count','ms','maxMs'])&&Number.isSafeInteger(value.count)&&value.count>=0&&value.count<=100000
                                                &&finite(value.ms)&&finite(value.maxMs),
                                            stages=trace?.stages,priorities=trace?.postTaskPriorities,
                                            valid=request&&exact(trace,['jobKind','terminal','wallMs','stages','cooperativeWait','postTaskWait','postTaskPriorities','schedulerYieldWait'])
                                                &&request.kind===trace.jobKind&&['result','error'].includes(trace.terminal)
                                                &&finite(trace.wallMs)&&stages&&Object.keys(stages).length<=16&&Object.values(stages).every(metric)
                                                &&Object.keys(stages).every(key=>/^(?:core|kernel|worker):[A-Za-z]+$/.test(key))
                                                &&metric(trace.cooperativeWait)&&metric(trace.postTaskWait)&&metric(trace.schedulerYieldWait)
                                                &&priorities&&Object.keys(priorities).length<=4&&Object.entries(priorities).every(([key,count])=>
                                                    ['background','user-visible','user-blocking','default'].includes(key)&&Number.isSafeInteger(count)&&count>=0&&count<=100000);
                                        if(valid){p.taskProfileCount++;if(p.taskProfiles.length<128)p.taskProfiles.push({at,workerId,jobKind:request.kind,trace:structuredClone(trace)});
                                            else p.taskProfileDropped++;}
                                        else p.taskProfileInvalid++;
                                    }return;
                                }
                                if(p.live&&referenceWorker){if(data.kind==='ready')p.scoreReferenceFixture.workerReady++;
                                    if(data.kind==='result')p.scoreReferenceFixture.terminalResults++;if(data.kind==='error')p.scoreReferenceFixture.terminalErrors++;}
                                if(p.live&&['geometry','score','progress'].includes(data.kind)){
                                    if(p.pending.size>=64){p.pending.delete(p.pending.keys().next().value);p.dropped.pendingACKs++;}
                                    p.pending.set(JSON.stringify([workerId,data.id,data.seq]),{kind:data.kind,at});
                                }
                                if(p.live&&data.kind!=='ready'){
                                    const e=data.event,r=data.result,id=keyFor(data.id),request=p.requests.get(id);
                                    record({kind:data.kind,id,workerId,workerRole,requestId:data.id,at,jobKind:request?.kind??null,
                                        requestedSteps:request?.steps??null,updates:e?.updates??r?.updates??null,phase:e?.phase??null,
                                        scoringLabel:e?.scoringLabel??null,scoring:e?.scoring===true,hidden:e?.hidden??null,
                                        examples:e?.examples??null,totalExamples:e?.totalExamples??null,
                                        parallel:e?.parallel===true,concurrent:e?.concurrent===true,
                                        validationExecution:r?.validationExecution??null,status:r?.status??(data.kind==='error'?'ERROR':null),
                                        growthExecution:r?.growthExecution??null,
                                        cpuMs:Number.isFinite(r?.cpuMs)?r.cpuMs:null,
                                        coreTimings:r?.timings?Object.fromEntries(['coordinateReadMs','coordinateWriteVerifyMs','neuralMs','unclassifiedMs','phaseMs','validationMs']
                                            .filter(key=>Number.isFinite(r.timings[key])&&r.timings[key]>=0).map(key=>[key,r.timings[key]])):null,
                                        jobWallMs:['result','error'].includes(data.kind)&&request?at-request.at:null,requestPostedAt:request?.at??null});
                                    if(['result','error'].includes(data.kind))p.requests.delete(id);
                                }
                                try{return callback.call(this,event);}finally{if(p.live){p.counts.ingress++;
                                    if(p.ingress.length<8192)p.ingress.push(performance.now()-at);else p.dropped.ingress++;}}
                            }:null);}});
                    }return worker;};
                window.Worker.prototype=nativeWorker.prototype;Object.setPrototypeOf(window.Worker,nativeWorker);
                p.restore=()=>{p.live=false;window.Worker=nativeWorker;window.setTimeout=nativeTimer;scheduler.postTask=nativePost;
                    if(requestedCausalLanes!==null){if(nativeHardwareDescriptor)Object.defineProperty(navigator,'hardwareConcurrency',nativeHardwareDescriptor);
                        else delete navigator.hardwareConcurrency;}};
                const description=C.describe(m);
                return {hidden:m.hidden,context:m.context,points:m.scene.geometry.count,filePages:m.files?.pages.length??0,geometryBytes:description.geometryBytes,
                    initialSteps:description.steps,initialTransitions:description.transitions,coreAdmissionMs:admission,
                    causalLanguage:m.language?Object.fromEntries(['width','layers','heads','ffn','context','steps']
                        .map(key=>[key,m.language[key]])):null,
                    causalParameters:description.language?.parameterCount??null,causalLanesFixture:p.causalLanesFixture,
                    causalWorkerCapabilities,computeWorkerCapabilities,scoreReferenceFixture:{...p.scoreReferenceFixture}};
            })()'''.replace('__GG_FRAME_CAUSAL_LANES__',json.dumps(frame_causal_lanes))
                .replace('__GG_FRAME_CAPABILITY_FIXTURE__',json.dumps(frame_capability_fixture))
                .replace('__GG_FRAME_PRIMARY_COMPARE__',json.dumps(frame_primary_compare))
                .replace('__GG_FRAME_SCORE_REFERENCE__',json.dumps(frame_score_reference)),seconds=15)
            assert instrumented['ok'],instrumented
            browser_json('window.ggRelationCloud.setTargetHz(60)')
            click_dom('#computer-start')
            wait_for(lambda:status()['computer']['active'] and (status()['geometric'].get('service') or {}).get('running'),
                     'Shared START did not start the geometric learner',8)
            wait_for(lambda:status()['geometricVisualization']['frames']>=2,
                     'Learner did not publish fresh verified coordinate phases',8)
            if cpu_profile_port is not None:
                cpu_profiler=OwnedRendererCpuProfile()
                cpu_profiler.start()
            if frame_main_profile:host.causal_transport_profile.reset()
            setup=browser_json('''(() => {
                window.__ggCausalMainProfile?.reset();
                window.__ggPrimaryCadenceProbe?.reset();
                const a=window.ggRelationCloud,canvas=document.getElementById('scene'),
                    gl=canvas.getContext('webgl2'),nativeClear=gl.clear,s=a.status();
                const debug=gl.getExtension('WEBGL_debug_renderer_info'),
                    renderer=debug?gl.getParameter(debug.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER);
                const dispatch=window.__geometricDispatchProbe;dispatch.mark=dispatch.samples.length;dispatch.ingressMark=dispatch.ingress.length;dispatch.eventMark=dispatch.events.length;
                dispatch.countMark={...dispatch.counts};dispatch.dropMark={...dispatch.dropped};dispatch.postKindMark={...dispatch.postsByKind};
                dispatch.workerStartMark={...dispatch.workerStarts};
                const probe=window.__geometricDrawProbe={started:performance.now(),before:s,stamps:[],rawStamps:[],freshStamps:[],phaseSamples:[],observerMs:[],longTasks:[],
                    passCompletions:[],lastPass:s.geometric.service?.passes??0,jobRecords:[],missedJobRecords:0,lastOperation:s.dashboard?.totalOperations??0,
                    rawCallbacks:0,colorClears:0,dropped:{rawRAF:0,colorClears:0,longTasks:0,passes:0,jobs:0},missedPassCompletions:0,
                    lastFresh:s.geometricVisualization.renderedFrames,clear:nativeClear,gl,live:true,
                    rendering:{renderer,canvasWidth:canvas.width,canvasHeight:canvas.height,dpr:devicePixelRatio,attributes:gl.getContextAttributes()}};
                if(typeof PerformanceObserver==='function'&&PerformanceObserver.supportedEntryTypes.includes('longtask')){
                    probe.longTaskObserver=new PerformanceObserver(list=>{for(const entry of list.getEntries()){
                        if(probe.longTasks.length<256)probe.longTasks.push({at:entry.startTime,ms:entry.duration});else probe.dropped.longTasks++;}});
                    probe.longTaskObserver.observe({type:'longtask'});
                }
                function rawFrame(stamp){
                    probe.rawCallbacks++;
                    if(probe.rawStamps.length<4096){
                        probe.rawStamps.push(stamp);const began=performance.now(),status=a.status(),v=status.geometricVisualization,
                            service=status.geometric.service??{},fresh=v.renderedFrames;
                        probe.phaseSamples.push({at:stamp,activity:service.activity??null,phase:service.phase??null,
                            scoringLabel:service.scoringLabel??null,holdReason:v.holdReason??null,
                            attemptedUpdates:service.attemptedUpdates??0,currentPassUpdates:service.currentPassUpdates??0,
                            passes:service.passes??0,trialKind:service.trialKind??null,causalActiveWorkers:service.causalActiveWorkers??0,
                            workerInputArrayBytes:service.workerInputArrayBytes??0,causalWorkerArrayBytes:service.causalWorkerArrayBytes??0,
                            causalGradientArrayBytes:service.causalGradientArrayBytes??0,
                            plannedPipelineShards:service.pipelineShards??null,completedPipelineShards:service.pipelineCompletedShards??null});
                        if((service.passes??0)!==probe.lastPass){
                            probe.missedPassCompletions+=Math.max(0,service.passes-probe.lastPass-1);
                            if(probe.passCompletions.length<1024)probe.passCompletions.push({passes:service.passes,at:stamp,
                                timings:service.lastLanguageTimings?{...service.lastLanguageTimings}:null});else probe.dropped.passes++;
                            probe.lastPass=service.passes;
                        }
                        const operations=status.dashboard?.totalOperations??0;
                        if(operations!==probe.lastOperation){
                            probe.missedJobRecords+=Math.max(0,operations-probe.lastOperation-1);probe.lastOperation=operations;
                            const operation=status.dashboard?.lastOperation;
                            if(operation&&/^geometric-knowledge-/.test(operation.kind)){
                                if(probe.jobRecords.length<1024)probe.jobRecords.push({...operation});else probe.dropped.jobs++;}
                        }
                        probe.observerMs.push(performance.now()-began);
                        if(fresh!==probe.lastFresh){probe.freshStamps.push(stamp);probe.lastFresh=fresh;}
                    }else probe.dropped.rawRAF++;
                    if(probe.live)probe.raf=requestAnimationFrame(rawFrame);
                }
                probe.raf=requestAnimationFrame(rawFrame);
                gl.clear=function(mask){
                    if(mask&gl.COLOR_BUFFER_BIT){probe.colorClears++;
                        if(probe.stamps.length<4096)probe.stamps.push(performance.now());else probe.dropped.colorClears++;}
                    return nativeClear.call(this,mask);
                };
                return {running:s.geometric.running,target:s.targetHz,webgl2:!!gl,windowStartMs:probe.started};
            })()''')
            assert setup['running'] and setup['target']==60 and setup['webgl2'],setup
            native_storage_before=len(getattr(host,'storage_timings',[]))
            native_causal_before=len(host.causal_completions)
            # Match the desktop's GIL-releasing event loop. QTest.qWait may
            # retain the GIL and starve the native checkpoint writer, turning
            # a short real save into seconds of artificial publication gaps.
            measured_loop=QEventLoop()
            QTimer.singleShot(frame_seconds*1000,measured_loop.quit)
            if cpu_profiler is not None:cpu_profiler.os_cpu_begin()
            measured_loop.exec()
            if cpu_profiler is not None:cpu_profiler.os_cpu_finish()
            result=browser_json('''(() => {
                const p=window.__geometricDrawProbe,a=window.ggRelationCloud,s=a.status(),elapsed=performance.now()-p.started,
                    dispatch=window.__geometricDispatchProbe,dispatchSamples=dispatch.samples.slice(dispatch.mark),ingress=dispatch.ingress.slice(dispatch.ingressMark),
                    events=dispatch.events.slice(dispatch.eventMark);
                dispatch.restore();delete window.__geometricDispatchProbe;
                p.live=false;cancelAnimationFrame(p.raf);p.longTaskObserver?.disconnect();p.gl.clear=p.clear;delete window.__geometricDrawProbe;
                window.__ggOwnedCpuClock?.stop();
                const gaps=p.stamps.slice(1).map((value,index)=>value-p.stamps[index]),sorted=[...gaps].sort((a,b)=>a-b),
                    quantile=f=>sorted.length?sorted[Math.min(sorted.length-1,Math.floor(sorted.length*f))]:null,
                    actual=s.frames-p.before.frames,phases=s.geometricVisualization.frames-p.before.geometricVisualization.frames,
                    freshRendered=s.geometricVisualization.renderedFrames-p.before.geometricVisualization.renderedFrames,
                    updates=s.geometric.service.attemptedUpdates-p.before.geometric.service.attemptedUpdates,
                    hz=actual*1000/elapsed,phaseHz=phases*1000/elapsed;
                const stats=values=>{const sorted=[...values].sort((a,b)=>a-b);return {count:sorted.length,median:sorted.length?sorted[Math.floor(sorted.length*.5)]:null,p95:sorted.length?sorted[Math.min(sorted.length-1,Math.floor(sorted.length*.95))]:null,max:sorted.at(-1)??null};};
                const intervals=stamps=>stamps.slice(1).map((value,index)=>value-stamps[index]);
                const brief=e=>e?{kind:e.kind,phase:e.phase,scoringLabel:e.scoringLabel,scoring:e.scoring,hidden:e.hidden,
                    updates:e.updates,examples:e.examples,atMs:e.at-p.started}:null,
                    freshGaps=p.freshStamps.slice(1).map((end,i)=>({begin:p.freshStamps[i],end,ms:end-p.freshStamps[i]})),
                    largestFreshGaps=freshGaps.sort((a,b)=>b.ms-a.ms).slice(0,8).map(gap=>{
                        const during=events.filter(e=>e.at>=gap.begin&&e.at<=gap.end),geometry=events.filter(e=>e.kind==='geometry'),
                            lastGeometry=geometry.filter(e=>e.at<=gap.begin).at(-1),nextGeometry=geometry.find(e=>e.at>=gap.end),
                            sample=p.phaseSamples.filter(e=>e.at<=gap.begin).at(-1),endSample=p.phaseSamples.find(e=>e.at>=gap.end);
                        return {ms:gap.ms,atMs:gap.begin-p.started,phaseAtStart:sample,phaseAtEnd:endSample,
                            previousGeometry:brief(lastGeometry),nextGeometry:brief(nextGeometry),
                            firstGeometryDuring:brief(during.find(e=>e.kind==='geometry')),lastGeometryDuring:brief(during.filter(e=>e.kind==='geometry').at(-1)),
                            received: Object.fromEntries([...new Set(during.map(e=>e.kind+':'+(e.phase??e.scoringLabel??'')))].map(kind=>[kind,during.filter(e=>e.kind+':'+(e.phase??e.scoringLabel??'')===kind).length])),
                            scoreBefore:brief(events.filter(e=>e.kind==='score'&&e.at<=gap.begin).at(-1)),
                            scoreAfter:brief(events.filter(e=>e.kind==='score'&&e.at<=gap.end).at(-1)),
                            longTasks:p.longTasks.filter(e=>e.at<gap.end&&e.at+e.ms>gap.begin).map(e=>({atMs:e.at-p.started,ms:e.ms})),
                            requestPosts:dispatch.posted.filter(e=>e.at>=gap.begin&&e.at<=gap.end).map(e=>({kind:e.kind,atMs:e.at-p.started}))};
                    });
                const label=sample=>sample.holdReason?'HELD_'+sample.holdReason:
                    sample.activity==='VALIDATING'?'VALIDATING_'+(sample.scoringLabel??'unknown'):sample.activity??'unknown',
                    phaseMs={},gapPhases={},progressStamps=[],jobs=new Map(),completed=events.filter(e=>e.kind==='result'),
                    overlap={parallelScoreEvents:0,concurrentBeforeScoreEvents:0,concurrentBeforeScoresAfterTrainingProgress:0,
                        trainingProgressDuringBeforeScore:0,parallelResultJobs:0,fallbackResultJobs:0};
                for(let i=1;i<p.phaseSamples.length;i++){
                    const previous=p.phaseSamples[i-1],key=label(previous);phaseMs[key]=(phaseMs[key]??0)+p.phaseSamples[i].at-previous.at;
                }
                // Attribute each sampled fresh-render interval to all sampled
                // phase dwell inside it, rather than only its ending phase.
                for(let i=1;i<p.freshStamps.length;i++){
                    const begin=p.freshStamps[i-1],end=p.freshStamps[i],duration=end-begin;
                    for(let n=1;n<p.phaseSamples.length;n++){
                        const previous=p.phaseSamples[n-1],part=Math.min(end,p.phaseSamples[n].at)-Math.max(begin,previous.at);
                        if(part<=0)continue;const key=label(previous),row=gapPhases[key]??={sampledMs:0,over50Ms:0,over100Ms:0,maxIntersectingGapMs:0};
                        row.sampledMs+=part;if(duration>50)row.over50Ms+=part;if(duration>100)row.over100Ms+=part;
                        row.maxIntersectingGapMs=Math.max(row.maxIntersectingGapMs,duration);
                    }
                }
                for(const event of events){
                    let job=jobs.get(event.id);if(!job){job={updates:0,beforePending:false};jobs.set(event.id,job);}
                    if(event.kind==='score'){
                        if(event.parallel)overlap.parallelScoreEvents++;
                        if(event.phase==='before'){
                            if(event.concurrent){overlap.concurrentBeforeScoreEvents++;
                                if(job.updates>0&&job.updates<event.requestedSteps)overlap.concurrentBeforeScoresAfterTrainingProgress++;}
                            job.beforePending=event.parallel&&event.concurrent&&event.examples<event.totalExamples;
                        }
                    }
                    if(event.kind==='progress'&&event.updates!==job.updates){
                        if(event.updates>job.updates){progressStamps.push(event.at);if(job.beforePending)overlap.trainingProgressDuringBeforeScore++;}
                        job.updates=event.updates;
                    }
                    if(event.kind==='result'){
                        if(event.validationExecution==='parallel')overlap.parallelResultJobs++;
                        if(event.validationExecution==='sequential-fallback')overlap.fallbackResultJobs++;
                    }
                }
                const average=values=>values.length?values.reduce((sum,value)=>sum+value,0)/values.length:null,
                    resultModes=Object.fromEntries([...new Set(completed.map(e=>e.validationExecution??'unknown'))].map(mode=>[mode,completed.filter(e=>(e.validationExecution??'unknown')===mode).length])),
                    byKind=Object.fromEntries([...new Set(completed.map(e=>e.jobKind??'unknown'))].map(kind=>{
                        const rows=completed.filter(e=>(e.jobKind??'unknown')===kind);
                        return [kind,{count:rows.length,updates:rows.reduce((sum,e)=>sum+(e.updates??0),0),
                            parallelGrowthJobs:rows.filter(e=>e.growthExecution==='parallel').length,
                            wallMs:stats(rows.map(e=>e.jobWallMs).filter(Number.isFinite)),
                            reportedCpuMs:stats(rows.map(e=>e.cpuMs).filter(Number.isFinite)),
                            coreTimingMs:Object.fromEntries(['coordinateReadMs','coordinateWriteVerifyMs','neuralMs','unclassifiedMs','phaseMs','validationMs']
                                .map(key=>[key,stats(rows.map(event=>event.coreTimings?.[key]).filter(Number.isFinite))])),
                            coreTimingScope:'Existing Core elapsed phase counters. Validation and phase totals overlap the coordinate/neural categories; do not sum them as exclusive CPU time.',
                            unaccountedPostToTerminalMs:stats(rows.filter(e=>Number.isFinite(e.jobWallMs)&&Number.isFinite(e.cpuMs)).map(e=>e.jobWallMs-e.cpuMs))}];})),
                    progressWithEdges=[p.started,...progressStamps,p.started+elapsed],
                    progressDelta=updates+(s.geometric.service.currentPassUpdates??0)-(p.before.geometric.service.currentPassUpdates??0),
                    posted=[...completed.filter(e=>Number.isFinite(e.jobWallMs)).map(e=>({id:e.id,workerId:e.workerId,requestId:e.requestId,at:e.at-e.jobWallMs})),
                        ...[...dispatch.requests].map(([id,e])=>({id,workerId:e.workerId,requestId:e.requestId,at:e.at}))],
                    handoff=completed.flatMap(e=>{const next=posted.filter(p=>p.workerId===e.workerId&&p.requestId>e.requestId&&p.at>=e.at).sort((a,b)=>a.at-b.at)[0];
                        return next?[next.at-e.at]:[];}),
                    completedPassIntervals=p.passCompletions.slice(1).flatMap((point,i)=>point.passes===p.passCompletions[i].passes+1?[point.at-p.passCompletions[i].at]:[]),
                    jobDurations=p.jobRecords.map(row=>row.cpuMs),
                    timedPasses=p.passCompletions.filter(point=>Number.isFinite(point.timings?.totalMs)),
                    causalStageMs=Object.fromEntries(['totalMs','preparationMs','computeAndSelectionMs','checkpointMs','cleanupMs','roundTripOverlapMs']
                        .map(key=>[key,stats(timedPasses.map(point=>point.timings[key]).filter(Number.isFinite))])),
                    causalRoles=Object.fromEntries(['before','control','candidate'].map(label=>[label,{
                        roundTripMs:stats(timedPasses.map(point=>point.timings[label+'RoundTripMs']).filter(Number.isFinite)),
                        workerElapsedMs:stats(timedPasses.map(point=>point.timings[label+'WorkerElapsedMs']).filter(Number.isFinite))}]));
                const serviceBefore=p.before.geometric.service??{},serviceAfter=s.geometric.service??{},windowEnd=p.started+elapsed,
                    serviceDelta=key=>Number.isFinite(serviceAfter[key])&&(serviceBefore[key]===undefined||Number.isFinite(serviceBefore[key]))
                        ?serviceAfter[key]-(serviceBefore[key]??0):null,
                    countDelta=Object.fromEntries(Object.keys(dispatch.counts).map(key=>[key,dispatch.counts[key]-(dispatch.countMark[key]??0)])),
                    droppedDelta=Object.fromEntries(Object.keys(dispatch.dropped).map(key=>[key,dispatch.dropped[key]-(dispatch.dropMark[key]??0)])),
                    postKindDelta=Object.fromEntries(Object.keys(dispatch.postsByKind).map(key=>[key,dispatch.postsByKind[key]-(dispatch.postKindMark[key]??0)])),
                    terminalKinds=new Set(['result','error','terminated']),terminals=events.filter(e=>terminalKinds.has(e.kind)),
                    leafTerminals=terminals.filter(e=>e.jobKind==='causal-gradient'),
                    successfulLeaves=leafTerminals.filter(e=>e.kind==='result'&&e.status==='PASS'),
                    successfulLeafStamps=successfulLeaves.map(e=>e.at),requestSpans=new Map();
                // Post/terminal intervals include parent dispatch and delivery,
                // not only worker arithmetic. An unfinished request is censored
                // at this observation window's end, never counted as completed.
                for(const event of terminals)if(Number.isFinite(event.requestPostedAt))requestSpans.set(event.id,
                    {id:event.id,workerId:event.workerId,jobKind:event.jobKind,postedAt:event.requestPostedAt,endedAt:event.at,open:false});
                for(const [id,request] of dispatch.requests)requestSpans.set(id,
                    {id,workerId:request.workerId,jobKind:request.kind,postedAt:request.at,endedAt:windowEnd,open:true});
                const causalSpans=[...requestSpans.values()].filter(row=>row.jobKind?.startsWith('causal-')),
                    boundaries=causalSpans.flatMap(row=>{const begin=Math.max(p.started,row.postedAt),end=Math.min(windowEnd,row.endedAt);
                        return end>begin?[{at:begin,start:row},{at:end,end:row}]:[];}).sort((a,b)=>a.at-b.at),
                    outstanding=new Map(),causalLaneDwellMs={},gradientLaneDwellMs={};
                let lastBoundary=p.started,causalLaneIntegral=0,gradientLaneIntegral=0,maxCausalLanes=0,maxGradientLanes=0,
                    overlappingCausalMs=0,overlappingGradientMs=0,gradientWithOtherCausalMs=0;
                function dwell(until){const duration=until-lastBoundary;if(duration<=0)return;
                    const all=new Set(),leaves=new Set(),other=new Set();for(const row of outstanding.values()){
                        all.add(row.workerId);(row.jobKind==='causal-gradient'?leaves:other).add(row.workerId);}
                    causalLaneDwellMs[all.size]=(causalLaneDwellMs[all.size]??0)+duration;
                    gradientLaneDwellMs[leaves.size]=(gradientLaneDwellMs[leaves.size]??0)+duration;
                    causalLaneIntegral+=all.size*duration;gradientLaneIntegral+=leaves.size*duration;
                    maxCausalLanes=Math.max(maxCausalLanes,all.size);maxGradientLanes=Math.max(maxGradientLanes,leaves.size);
                    if(all.size>=2)overlappingCausalMs+=duration;if(leaves.size>=2)overlappingGradientMs+=duration;
                    if(leaves.size&&other.size)gradientWithOtherCausalMs+=duration;
                }
                for(let index=0;index<boundaries.length;){const at=boundaries[index].at;dwell(at);lastBoundary=at;
                    while(index<boundaries.length&&boundaries[index].at===at){const edge=boundaries[index++];
                        if(edge.end)outstanding.delete(edge.end.id);if(edge.start)outstanding.set(edge.start.id,edge.start);}}
                dwell(windowEnd);
                const observedLeafPosts=causalSpans.filter(row=>row.jobKind==='causal-gradient'&&row.postedAt>=p.started&&row.postedAt<=windowEnd)
                        .map(row=>row.postedAt).sort((a,b)=>a-b),
                    terminalStatusCounts=Object.fromEntries([...new Set(leafTerminals.map(e=>e.status??e.kind))]
                        .map(key=>[key,leafTerminals.filter(e=>(e.status??e.kind)===key).length])),
                    leafLanes=[...new Set(leafTerminals.map(e=>e.workerId))].map(workerId=>{
                        const rows=leafTerminals.filter(e=>e.workerId===workerId),passed=rows.filter(e=>e.kind==='result'&&e.status==='PASS');
                        return {workerId,terminalCount:rows.length,passCount:passed.length,
                            completionGapMs:stats(intervals(passed.map(e=>e.at))),wallMs:stats(passed.map(e=>e.jobWallMs).filter(Number.isFinite)),
                            workerElapsedMs:stats(passed.map(e=>e.cpuMs).filter(Number.isFinite))};});
                const taskRows=dispatch.taskProfiles.filter(row=>row.at>=p.started&&row.at<=p.started+elapsed),
                    workerTaskProfile={enabled:dispatch.scoreReferenceFixture.taskProfile,completed:taskRows.length,
                        totalReceived:dispatch.taskProfileCount,dropped:dispatch.taskProfileDropped,invalid:dispatch.taskProfileInvalid,sampleCap:128,
                        byKind:[...new Set(taskRows.map(row=>row.jobKind))].map(kind=>{const rows=taskRows.filter(row=>row.jobKind===kind),
                            stageNames=[...new Set(rows.flatMap(row=>Object.keys(row.trace.stages)))];
                            return {kind,jobs:rows.length,workerWallMs:stats(rows.map(row=>row.trace.wallMs)),
                                stages:Object.fromEntries(stageNames.map(name=>[name,{
                                    ms:stats(rows.filter(row=>row.trace.stages[name]).map(row=>row.trace.stages[name].ms)),
                                    calls:stats(rows.filter(row=>row.trace.stages[name]).map(row=>row.trace.stages[name].count))}])),
                                waits:Object.fromEntries(['cooperativeWait','postTaskWait','schedulerYieldWait'].map(name=>[name,{
                                    ms:stats(rows.map(row=>row.trace[name].ms)),calls:stats(rows.map(row=>row.trace[name].count)),
                                    maxSingleMs:stats(rows.map(row=>row.trace[name].maxMs))}])),
                                postTaskPriorities:Object.fromEntries([...new Set(rows.flatMap(row=>Object.keys(row.trace.postTaskPriorities)))].map(priority=>
                                    [priority,rows.reduce((sum,row)=>sum+(row.trace.postTaskPriorities[priority]??0),0)]))};}),
                        samples:taskRows.slice(-8).map(row=>({atMs:row.at-p.started,jobKind:row.jobKind,...row.trace})),
                        scope:'Test-only real Qt/Chrome worker outer stage times and actual delegated cooperative/native scheduler promise waits; no Node scheduler shim or changed priority. Stages are inclusive; cooperative/postTask/yield waits overlap and must not be added. Paged-internal clone yields use the original module, so only their native postTask/yield sub-waits are directly wrapped; complete clone wall is a separate stage. Completed traces are selected by arrival in this observation window. One scalar-only bounded trace per causal job is consumed before production protocol dispatch, including late arrivals after observation stops. No raw model or V8 profile is returned.'};
                return {status:'PASS',targetHz:s.targetHz,elapsedMs:elapsed,actualDrawFrames:actual,
                    mainStages:window.__ggCausalMainProfile?.snapshot()??null,
                    primaryCadence:window.__ggPrimaryCadenceProbe?{...window.__ggPrimaryCadenceProbe.snapshot(),
                        counters:Object.fromEntries(['passes','acceptedPasses','attemptedUpdates','growthAttempts','growths','hidden','steps','cpuMs','validationLoss','initialValidationLoss','lastTrialMs']
                            .map(key=>[key,{before:p.before.geometric.service?.primary?.[key]??null,after:s.geometric.service?.primary?.[key]??null}])),
                        causalQuality:{before:p.before.geometric.service?.languageGroupedMetrics??null,after:s.geometric.service?.languageGroupedMetrics??null},
                        primaryQuality:s.geometric.service?.primary?.groupedMetrics??null}:null,
                    dispatch:{queueWaitMs:stats(dispatchSamples.map(value=>value.waitMs).filter(Number.isFinite)),admissionAndCallbackMs:stats(dispatchSamples.map(value=>value.runMs)),ingressMs:stats(ingress),
                        acknowledgedPackets:dispatchSamples.reduce((sum,value)=>sum+value.packets,0),scalarBatchTasks:dispatchSamples.filter(value=>value.packets>1).length,
                        geometryAdmissionAndCallbackMs:stats(dispatchSamples.filter(value=>value.kind==='geometry').map(value=>value.runMs)),
                        scope:'Synchronous named dispatcher tasks with live ACKs, matched by worker/request/sequence; scalar batches counted once, with separate acknowledged packet count. Queue wait only for single-packet ACK tasks; terminal/async admission without ACK excluded. Geometry task includes parent admission/observer. Not pure CPU/GPU time or total asynchronous admission wall time.'},
                    instrumentation:{caps:{posted:256,events:8192,dispatchSamples:8192,ingress:8192,requests:2048,pendingACKs:64,rawRAF:4096,colorClears:4096,longTasks:256,passes:1024,jobs:1024},
                        workerStartsInWindow:Object.fromEntries(Object.entries(dispatch.workerStarts).map(([role,count])=>[role,count-(dispatch.workerStartMark[role]??0)])),
                        workerStartsBeforeWindow:{...dispatch.workerStartMark},
                        causalLanesFixture:dispatch.causalLanesFixture,
                        causalWorkerCapabilities:dispatch.causalWorkerCapabilities,computeWorkerCapabilities:dispatch.computeWorkerCapabilities,
                        scoreReferenceFixture:{...dispatch.scoreReferenceFixture},
                        workerTaskProfile,
                        observedInWindow:countDelta,postedKindsInWindow:postKindDelta,droppedInWindow:droppedDelta,
                        droppedSinceInstrumentation:{...dispatch.dropped},droppedDrawSamples:{...p.dropped},
                        unclassifiedTerminalEvents:terminals.filter(e=>!e.jobKind).length,
                        unmatchedTerminalIntervals:terminals.filter(e=>!Number.isFinite(e.requestPostedAt)).length,
                        scope:'Bounded probe buffers report omitted samples explicitly. Posted/events counters include all observed calls even after sample caps. Pending ACK eviction affects dispatcher pairing, not the terminal count. Dropped event/request metadata can make derived cadence and overlap incomplete; no extrapolation fills missing events.'},
                    colorClearCalls:p.colorClears,colorClearSamples:p.stamps.length,drawCounterMatchesGL:actual===p.colorClears,
                    rawRAF:p.rawCallbacks,sampledRAF:p.rawStamps.length,rawRAFHz:p.rawCallbacks*1000/elapsed,
                    rawRAFGapMs:stats(intervals(p.rawStamps)),freshRenderGapMs:stats(intervals(p.freshStamps)),freshObserverMs:stats(p.observerMs),
                    freshRenderGapWithWindowEdgesMs:stats(intervals([p.started,...p.freshStamps.filter(value=>value>=p.started&&value<=p.started+elapsed),p.started+elapsed])),
                    freshGapScope:'Actual fresh-render counter changes sampled once per raw rAF, at most4096 samples; sampling cost reported separately; intervals have rAF resolution',
                    largestFreshGaps,
                    sampledPhases:{sampleCount:p.phaseSamples.length,phaseMs,freshGapDwellByPhase:gapPhases,
                        scope:'rAF-sampled service activity and held-boundary reason; phase dwell is elapsed presentation time, not measured CPU work; fresh-gap intersections have rAF resolution'},
                    causalPasses:{language:s.geometric.language??null,tensor:s.geometric.tensor??null,
                        learningProgress:{curriculum:s.geometric.service.languageCurriculum??null,
                            discoveryLoss:s.geometric.service.languageDiscoveryLoss??null,
                            discoveryAccuracy:s.geometric.service.languageDiscoveryAccuracy??null,
                            priorDiscoveryAccuracy:s.geometric.service.languageDiscoveryRetentionAccuracy??null,
                            retries:s.geometric.service.languageRetries??0,growths:s.geometric.service.languageGrowths??0,
                            growthAttempts:s.geometric.service.languageGrowthAttempts??0,
                            ffnUnits:s.geometric.language?s.geometric.language.layers*s.geometric.language.ffn:null,
                            budget:s.geometric.service.languageWorkingBudget??null},
                        graphJobMs:stats(jobDurations),observedGraphJobs:p.jobRecords.length,missedGraphJobs:p.missedJobRecords,
                        reportedWorkerArrays:{parentBytes:stats(p.phaseSamples.map(row=>row.workerInputArrayBytes)),
                            workerBytes:stats(p.phaseSamples.map(row=>row.causalWorkerArrayBytes)),
                            combinedBytes:stats(p.phaseSamples.map(row=>row.workerInputArrayBytes+row.causalWorkerArrayBytes)),
                            gradientsBytes:stats(p.phaseSamples.map(row=>row.causalGradientArrayBytes)),
                            scope:'rAF-sampled existing parent/worker typed-array reports, including reported registers/cache; not process heap, GPU or unreported Core temporaries.'},
                        scheduler:s.geometric.service.causalSchedule??null,
                        graphJobSamples:p.jobRecords.slice(-16).map(row=>({kind:row.kind,ms:row.cpuMs,updates:row.units})),
                        completedPassIntervalMs:stats(completedPassIntervals),sampledPassCompletions:p.passCompletions.length,missedPassCompletions:p.missedPassCompletions,
                        completedTimedPasses:timedPasses.length,stageMs:causalStageMs,roles:causalRoles,
                        stageSamples:timedPasses.slice(-8).map(point=>({passes:point.passes,timings:point.timings})),
                        sampledActiveWorkers:stats(p.phaseSamples.map(row=>row.causalActiveWorkers)),
                        pipeline:{sourceScoreReuses:serviceDelta('sourceScoreReuses'),sourceScoreComputations:serviceDelta('sourceScoreComputations'),
                            datasetPrefetchHits:serviceDelta('datasetPrefetchHits'),completedGradientLeaves:serviceDelta('pipelineGradientJobs'),
                            reducedTrainPasses:serviceDelta('pipelineTrainPasses'),
                            currentTrial:{plannedShards:serviceAfter.pipelineShards??null,completedShards:serviceAfter.pipelineCompletedShards??null,
                                startStaggerMs:serviceAfter.pipelineStartStaggerMs??null},
                            gradientsPerCompletedWholePass:stats(timedPasses.map(point=>point.timings.gradientJobs).filter(Number.isFinite)),
                            gradientWorkerElapsedSumMs:stats(timedPasses.map(point=>point.timings.gradientWorkerElapsedSumMs).filter(Number.isFinite)),
                            gradientApplyWorkerElapsedMs:stats(timedPasses.map(point=>point.timings.gradientApplyWorkerElapsedMs).filter(Number.isFinite)),
                            scope:'Service counter changes within this window; null means unavailable. Missing initial lazily-created counters mean zero. plannedShards and completedShards reset at each pipeline trial, so plannedShards is not a submitted-job total. Gradient leaves compute derivatives only; a reduced train pass is not the final validated/checkpointed whole pass.'},
                        language:s.geometric.language??null,
                        scope:'JOBBTID in this source is the completed knowledge-trial elapsed time through dataset, workers, validation, parent admission, checkpoint ACK/adoption and cleanup, matching lastLanguageTimings.totalMs; no sample on aborted/failed trials. Stage timings are the actual controller clock and roles may overlap; workerElapsedMs is worker elapsed, not physical CPU utilization. Consecutive completed-pass intervals add loop scheduling and have rAF resolution; first/last partial intervals and skipped pass counts are excluded. Worker leases are sampled dispatch state. Missing graph records are counted. This is isolated Qt, never loaded Main; loaded112 displayed a precommit span.'},
                    training:{completedPassUpdates:updates,completedPassUpdatesPerSecond:updates*1000/elapsed,
                        reportedUpdatesIncludingCurrentPass:progressDelta,reportedUpdatesPerSecond:progressDelta*1000/elapsed,
                        progressEvents:progressStamps.length,progressGapMs:stats(intervals(progressStamps)),
                        progressGapWithWindowEdgesMs:stats(intervals(progressWithEdges)),
                        completedJobs:{count:completed.length,updates:completed.reduce((sum,e)=>sum+(e.updates??0),0),
                            averageWallMs:average(completed.map(e=>e.jobWallMs).filter(Number.isFinite)),
                            averageReportedCpuMs:average(completed.map(e=>e.cpuMs).filter(Number.isFinite)),validationExecution:resultModes,byKind,
                            terminalIngressToNextPostMs:stats(handoff)},
                        gradientLeaves:{postedInWindow:postKindDelta['causal-gradient']??0,terminalStatuses:terminalStatusCounts,
                            successfulTerminalCount:successfulLeaves.length,successfulTerminalsPerSecond:successfulLeaves.length*1000/elapsed,
                            firstSuccessfulTerminalMs:successfulLeafStamps.length?successfulLeafStamps[0]-p.started:null,
                            completionGapMs:stats(intervals(successfulLeafStamps)),observedPostCount:observedLeafPosts.length,
                            postGapMs:stats(intervals(observedLeafPosts)),
                            wallMs:stats(successfulLeaves.map(e=>e.jobWallMs).filter(Number.isFinite)),
                            workerElapsedMs:stats(successfulLeaves.map(e=>e.cpuMs).filter(Number.isFinite)),lanes:leafLanes,
                            terminalSamples:leafTerminals.slice(-24).map(e=>({workerId:e.workerId,requestId:e.requestId,status:e.status??e.kind,
                                atMs:e.at-p.started,postedAtMs:Number.isFinite(e.requestPostedAt)?e.requestPostedAt-p.started:null,wallMs:e.jobWallMs??null,workerElapsedMs:e.cpuMs??null})),
                            scope:'Actual causal-gradient terminal ingress only: PASS leaves are derivative receipts, not SGD updates, whole passes, accepted improvements or rendered frames. Gaps follow real arrival times with no timer offset or drawn-terminal substitution; zero/short gaps can be batched delivery. Post-to-ingress wall includes transport/queue/admission, worker cpuMs is elapsed time, not physical CPU utilization. Terminal status is observed before parent receipt admission; service completedGradientLeaves records parent-admitted receipts.'},
                        causalRequestOverlap:{maxOutstandingLanes:maxCausalLanes,meanOutstandingLanes:causalLaneIntegral/elapsed,
                            maxOutstandingGradientLanes:maxGradientLanes,meanOutstandingGradientLanes:gradientLaneIntegral/elapsed,
                            overlappingCausalMs,overlappingGradientMs,gradientWithOtherCausalMs,causalLaneDwellMs,gradientLaneDwellMs,
                            intervalCount:causalSpans.length,openAtWindowEnd:causalSpans.filter(row=>row.open).length,
                            scope:'Distinct worker lanes with requests outstanding between observed post and terminal ingress or explicit worker termination, clipped to the observation window. Includes queueing, work and delivery; this is concurrency opportunity, not proof of simultaneous physical CPU execution. Unfinished requests are censored at window end and never counted as completed; event/request truncation is reported separately.'},
                        overlap:{...overlap,observed:overlap.parallelResultJobs>0&&overlap.concurrentBeforeScoresAfterTrainingProgress>0&&overlap.trainingProgressDuringBeforeScore>0},
                        eventSamples:events.length,eventSamplesTruncated:dispatch.eventsTruncated,
                        scope:'Received scalar and causal worker events, at most8192, keyed by worker plus request because lane request counters can collide; previews may coalesce. Progress gaps measure reported update delivery, not individual SGD execution. Window edges are censored. Current-pass delta is for ordinary training; growth branches may reset it. Job wall is parent post to terminal ingress; reported cpuMs is worker elapsed time including cooperative waits, not physical CPU utilization. Their difference also includes worker preflight, queue and delivery. Job intervals may cross window start. Next-post handoff stays within one worker and includes coordinator/admission/save waits. Legacy overlap flags do not describe causal concurrency.'},
                    rendering:p.rendering,
                    freshPhaseFrames:phases,freshPhaseHz:phaseHz,freshRenderedFrames:freshRendered,
                    freshRenderedHz:freshRendered*1000/elapsed,renderHz:hz,attemptedUpdates:updates,
                    observationReuses:s.geometricVisualization.observationReuses-p.before.geometricVisualization.observationReuses,
                    passes:s.geometric.service.passes-p.before.geometric.service.passes,
                    acceptedPasses:s.geometric.service.acceptedPasses-p.before.geometric.service.acceptedPasses,
                    checkpoints:s.geometric.service.checkpoints-p.before.geometric.service.checkpoints,
                    executionLane:s.geometric.service.executionLane??null,
                    serviceState:s.geometric.service.state??null,serviceStopReason:s.geometric.service.stopReason??null,
                    serviceRunning:s.geometric.service.running===true,
                    residency:{trials:s.geometric.service.residentTrials??0,reuses:s.geometric.service.residentReuses??0},
                    checkpointOverlap:{trials:s.geometric.service.saveOverlapTrials??0,consumedUpdates:s.geometric.service.saveOverlapUpdates??0,
                        progressUpdatesDuringCommit:s.geometric.service.saveOverlapProgressUpdates??0,scoreEventsDuringCommit:s.geometric.service.saveOverlapScoreEvents??0,
                        scope:'Numerical progress delivered during immutable checkpoint packing, storage and acknowledged parent adoption; not pure disk or CPU utilization'},
                    admissionOverlap:{trials:s.geometric.service.admissionOverlapTrials??0,consumedUpdates:s.geometric.service.admissionOverlapUpdates??0,
                        progressUpdatesDuringGate:s.geometric.service.admissionOverlapProgressUpdates??0,
                        discardedReportedProgressUpdates:s.geometric.service.discardedOverlapProgressUpdates??0,
                        scope:'Checked next-trial updates while the previous terminal remains under parent admission and final rejection gate; retained SGD steps counted separately'},
                    medianDrawGapMs:quantile(.5),p95DrawGapMs:quantile(.95),maxDrawGapMs:quantile(1),
                    render60HzReached:hz>=55&&freshRendered*1000/elapsed>=55,
                    hidden:s.geometric.hidden,context:s.geometric.context,pointCount:s.pointCount,
                    sameNineSpheres:s.clouds===9&&s.pointCount===p.before.pointCount,
                    scope:'Actual isolatedQtWebEngine color clears and renderer counter during normal geometric learning; Chromium GL device and outer QtQuick API reported separately; fresh coordinate publications and SGD counted separately; not loadedMain, isolatedphysicalGPU, DoomFPS or a60Hz guarantee'};
            })()''')
            assert result['drawCounterMatchesGL'],result
            host_api=view.rendererInterface().graphicsApi()
            result['hostRendering']={'requestedPlatform':os.environ.get('QT_QPA_PLATFORM'),
                'requestedQuickBackend':os.environ.get('QT_QUICK_BACKEND'),
                'requestedRhiBackend':os.environ.get('QSG_RHI_BACKEND','AUTO'),
                'graphicsApi':host_api.name,'nativeHostComparison':frame_host_rhi,
                'windowWidth':view.width(),'windowHeight':view.height(),'exposed':view.isExposed(),
                'fullyOnScreenRequested':frame_host_exposed,
                'active':view.isActive(),'inputMode':'Programmatic DOM controls; no QTest mouse/keyboard or desktop pointer.' if frame_host_rhi else 'Existing direct QTest control input outside the measured window.',
                'scope':'Actual QQuick renderer API, independently of Chromium WebGL renderer; owned test window, never loaded Main.'}
            result['scope']='Actual isolated QtWebEngine color clears and renderer counter during normal geometric learning; Qt Quick '+host_api.name+' host and Chromium WebGL device reported separately; fresh coordinate publications and SGD counted separately; not loaded Main, Doom FPS or a60Hz guarantee.'
            if frame_host_rhi:
                assert host_api==QSGRendererInterface.GraphicsApi.Direct3D11 and view.width()==960 and view.height()==720,'CADENCE_HOST_RHI_CHANGED'
                assert not view.isActive(),'CADENCE_HOST_TOOK_FOCUS'
            if frame_main_profile:
                assert result['mainStages']['enabled'] and result['mainStages']['completed']>0,result['mainStages']
                result['mainStages']['fixtureSourceBytes']=sum(len(source.encode('utf-8')) for source in main_profile_sources.values())
                result['mainStages']['fixtureFileCount']=len(main_profile_sources)
                result['mainStages']['moduleRedirects']=dict(main_profile_interceptor.counts)
                result['mainStages']['hostTransport']=host.causal_transport_profile.snapshot()
                assert len(json.dumps(result['mainStages']).encode('utf-8'))<=65536,'CADENCE_MAIN_PROFILE_SUMMARY_BUDGET'
            if frame_primary_compare:
                assert result['primaryCadence']['enabled'] and result['primaryCadence']['causalCompletions']>0,'CADENCE_PRIMARY_COMPLETION_OBSERVER'
                assert result['primaryCadence']['sampleCapacityBytes']<=65536,'CADENCE_PRIMARY_SAMPLE_BUDGET'
                result['primaryCadence'].update(referenceMaintenanceWithheld=frame_primary_reference,
                    comparisonScope='Current source with only the primary dispatch conditional withheld in the reference arm; not a full125 binary comparison or loaded Main.',
                    originalSourceBytes=primary_original_source_bytes,fixtureSourceBytes=sum(len(source.encode('utf-8')) for source in main_profile_sources.values()),
                    fixtureFiles=len(main_profile_sources),moduleRedirects=dict(main_profile_interceptor.counts))
                if frame_primary_reference:assert result['primaryCadence']['primaryCount']==0,'CADENCE_REFERENCE_EXECUTED_PRIMARY'
            if frame_score_reference is not None:
                reference=result['instrumentation']['scoreReferenceFixture']
                assert reference['workerReady']>0 and reference['terminalResults']>0 and not (
                    reference['constructionErrors'] or reference['workerBootErrors'] or reference['terminalErrors']),reference
            if frame_task_profile:
                task_profile=result['instrumentation']['workerTaskProfile']
                assert task_profile['completed']>0 and task_profile['invalid']==0,task_profile
            if cpu_profiler is not None:
                cpu_profiler.stop()
                result['rendererCpuProfile']=cpu_profiler.summarize(setup['windowStartMs'],result['largestFreshGaps'])
                cpu_profiler.close()
            result['fixture']=instrumented['value']
            result['nativeStorage']=getattr(host,'storage_timings',[])[native_storage_before:]
            calls=result['nativeStorage']
            result['asyncCheckpointStarts']=sum(row['action']=='model-geometric-checkpoint-start' for row in calls)
            result['asyncCheckpointPolls']=sum(row['action']=='model-geometric-checkpoint-poll' for row in calls)
            result['maxNativeSlotMs']=max((row['ms'] for row in calls),default=0)
            start_at=None
            native_ack=[]
            for row in calls:
                if row['action']=='model-geometric-checkpoint-start' and row['status']=='PENDING':
                    start_at=row['startedMs']
                elif row['action']=='model-geometric-checkpoint-poll' and row['status']=='COMPLETE' and start_at is not None:
                    native_ack.append(row['endedMs']-start_at)
                    start_at=None
            result['nativeCheckpointStartToAckMs']=native_ack[-32:]
            result['nativeCheckpointTimingScope']='Owned native API start call to COMPLETE poll, including Qt/JS polling waits; not pure disk or fsync duration. Only finished pairs within the measured storage window.'
            result['sourceCheckpointFixture']=bool(frame_source_file)
            result['nativeCausalHost']={'enabled':os.environ.get('GG_GEOMETRIC_FRAME_NATIVE_CAUSAL')=='1',
                'actions':dict((action,host.causal_actions.count(action)) for action in set(host.causal_actions)),
                'completions':host.causal_completions[-32:]}
            if frame_primary_compare:
                completed=host.causal_completions[native_causal_before:]
                result['primaryCadence']['nativeOperationsInWindow']={op:{'count':sum(row['op']==op for row in completed),
                    'elapsedMs':[row['elapsedMs'] for row in completed if row['op']==op][-16:]}
                    for op in ('capability','seed','run','release')}
                result['primaryCadence']['nativeTerminalErrorsInWindow']=sum(row['status']!='PASS' for row in completed)
            result['checkpointInsideWindow']=result['asyncCheckpointStarts']>0
            if not frame_source_file:
                assert result['asyncCheckpointStarts']>0 and result['asyncCheckpointPolls']>0,result
            assert not any(row['action']=='model-geometric-checkpoint' for row in calls),result
            del result['nativeStorage']
            assert result['freshPhaseFrames']>2 and result['attemptedUpdates']>0,result
            view_qa=os.environ.get('GG_GEOMETRIC_FRAME_VIEW_QA_DIR')
            if view_qa:
                # Optional full-interface QA AFTER the measurement is closed.
                # Only this owned nonactivating/input-transparent window moves;
                # the user's window, pointer, focus and model are untouched.
                assert frame_host_rhi,'CADENCE_VIEW_QA_REQUIRES_HOST_RHI'
                old_position=view.position();available=app.primaryScreen().availableGeometry()
                try:
                    view.setPosition(available.right()-view.width(),available.bottom()-view.height())
                    ready_shot=browser_async('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))')
                    assert ready_shot['ok'],'CADENCE_VIEW_QA_FRAME'
                    shot=view.grabWindow()
                    assert not shot.isNull() and shot.sizeInBytes()<=32*1024**2,'CADENCE_VIEW_QA_EMPTY_OR_LARGE'
                    shot_root=Path(view_qa);shot_root.mkdir(parents=True,exist_ok=True)
                    assert shot.save(str(shot_root/'geometric-desktop.png')),'CADENCE_VIEW_QA_SAVE'
                    result['viewportQA']={'captured':True,'width':shot.width(),'height':shot.height(),
                        'active':view.isActive(),'scope':'Owned complete interface after timed window; diagnostic visual artifact, not measured frame or loaded Main.'}
                finally:
                    view.setPosition(old_position)
            shots=os.environ.get('GG_CLOUD_QA_SCREENSHOT_DIR')
            if shots:
                # Optional owned visual QA before PAUSE clears real work cells.
                # Copy inside rAF, before the non-preserved WebGL buffer clears.
                browser_json('''(() => {
                    window.__ggRegisterShot=null;let attempts=0;
                    function capture(){requestAnimationFrame(()=>{
                        const state=window.ggRelationCloud.status(),work=state.geometricVisualization;
                        if(work?.memory?.points>0&&!work.held){
                            const source=document.getElementById('scene'),copy=document.createElement('canvas');
                            copy.width=source.width;copy.height=source.height;
                            const ctx=copy.getContext('2d');ctx.drawImage(source,0,0);
                            const pixels=ctx.getImageData(0,0,copy.width,copy.height).data;
                            let lit=0;for(let i=0;i<pixels.length;i+=64)if(pixels[i]+pixels[i+1]+pixels[i+2]>24)lit++;
                            if(lit>10){window.__ggRegisterShot=copy.toDataURL('image/png');return;}
                        }
                        if(++attempts<120)capture();else window.__ggRegisterShot='FAILED';
                    });}capture();return true;
                })()''')
                wait_for(lambda:browser_json('typeof window.__ggRegisterShot===\"string\"'),
                         'No bounded active register render capture',10)
                shot=browser_json('window.__ggRegisterShot')
                assert shot.startswith('data:image/png;base64,'),'WebGL work capture was empty'
                shot_root=Path(shots);shot_root.mkdir(parents=True,exist_ok=True)
                (shot_root/'geometric-active.png').write_bytes(base64.b64decode(shot.split(',',1)[1]))
                browser_json('window.__ggRegisterShot=null')
            try:
                click_dom('#computer-pause')
                wait_for(lambda:not status()['computer']['active'] and not status()['geometric']['running'],
                         'Measured geometric learning did not pause',12)
            except AssertionError:
                # Preserve a bounded, explicitly incomplete measurement when
                # the old path blocks the browser itself. Keep the same pause
                # deadline and FAIL; never turn unresponsive UI into acceptance.
                pc=result.get('primaryCadence') or {}
                evidence={key:pc.get(key) for key in ('windowMs','causalCompletions','causalWholeMs',
                    'causalCompletionGapMs','primaryCount','causalCompletionsDuringPrimary')}
                evidence.update(status='INCOMPLETE_PAUSE_FAILED',wholePassMs=result.get('causalPasses',{}).get('stageMs',{}).get('totalMs'),
                    primarySpans=pc.get('primarySpans',[])[-4:],largestCausalGaps=pc.get('largestCausalGaps',[])[:3])
                print('GG_CADENCE_INCOMPLETE:'+json.dumps(evidence,separators=(',',':')),flush=True)
                raise
            result['pauseStoppedWork']=True
            if frame_source_file:
                # A trained retained best need not improve in a finite window.
                # Still exercise an exact new native roundtrip after the timed
                # window using the existing user-material path; never lower
                # the validation gate or force acceptance to manufacture one.
                added=browser_async("window.ggRelationCloud.addGeometricMaterial('Avgränsat återläsningsprov av samma tränade modell.')",seconds=15)
                assert added['ok'],added
                result['postWindowMaterialCheckpoint']=True
                calls=getattr(host,'storage_timings',[])[native_storage_before:]
                result['asyncCheckpointStartsAfterRoundtrip']=sum(row['action']=='model-geometric-checkpoint-start' for row in calls)
                assert result['asyncCheckpointStartsAfterRoundtrip']>0 and any(row['action']=='model-geometric-checkpoint-poll' for row in calls),result
            from backend.game_engine_model_store import validate_model_file
            checkpoint=host.store.root.with_name(host.store.root.name+'-models')/'geometric-checkpoint.ggmodel'
            native=validate_model_file(checkpoint.read_bytes())
            stored=host.store.request('model-load','geometric-checkpoint');assert stored['status']=='PASS',stored
            exact=browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudGeometricComputer.js',location.href)),F=await import(new URL('RelationCloudModelCodec.js',location.href)),
                    loaded=await F.unpackModel('''+json.dumps(stored['file'])+'''),m=window.ggRelationCloud.geometricModel(),a=C.inspect(m).words,b=C.inspect(loaded.model).words,
                    pages=m.files?.pages??[],saved=loaded.model.files?.pages??[];
                function same(left,right){
                    if(Object.is(left,right))return true;
                    if(!left||!right||typeof left!=='object'||typeof right!=='object')return false;
                    if(ArrayBuffer.isView(left)||ArrayBuffer.isView(right))return left.constructor===right.constructor&&left.length===right.length
                        &&left.every((value,index)=>Object.is(value,right[index]));
                    const keys=Object.keys(left);return Array.isArray(left)===Array.isArray(right)&&keys.length===Object.keys(right).length
                        &&keys.every(key=>Object.hasOwn(right,key)&&same(left[key],right[key]));
                }
                return {words:a.length===b.length&&a.every((value,index)=>value===b[index]),files:pages.length===saved.length&&pages.every((page,index)=>page.index===saved[index].index&&page.positions.every((value,at)=>Object.is(value,saved[index].positions[at]))),
                    tensor:same(m.tensor??null,loaded.model.tensor??null),language:same(m.language??null,loaded.model.language??null)};
            })()''',seconds=15)
            assert exact['ok'] and all(exact['value'][key] for key in ('words','files','tensor','language')),exact
            result['checkpoint']={key:native[key] for key in ('hidden','context','bytes','modelBytes')}
            result['checkpoint'].update(exactWords=True,exactFiles=True,exactTensor=True,exactLanguage=True)
            assert not warnings and not host.gpu_requests,warnings
            if frame_main_profile or frame_primary_compare:
                # All measured aggregates, guards and quality data survive.
                # Avoid repeating eight large example-stage records alongside
                # the bounded full Main-stage report in the64KiB child pipe.
                compacted={}
                invalidation_details=cpu_profiler is not None and cpu_profiler.layout_invalidations
                for owner,key,limit,label in [(result['causalPasses'],'stageSamples',0 if invalidation_details else 2,'causalStageSamples'),
                        (result,'largestFreshGaps',0 if invalidation_details else 4,'largestFreshGapExamples'),
                        (result['nativeCausalHost'],'completions',2 if invalidation_details else 8,'nativeCompletionExamples')]:
                    rows=owner.get(key,[]);compacted[label]=max(0,len(rows)-limit)
                    owner[key]=[] if limit==0 else rows[:limit] if key=='largestFreshGaps' else rows[-limit:]
                result['profileOutput']={'omittedDuplicateExamples':compacted,
                    'scope':'Output compaction only; all measured timing aggregates, count/drop accounting, source quality and verification retained. Capture arrays and acceptance criteria are unchanged.'}
            encoded_summary=json.dumps(result,separators=(',',':'))
            assert len(encoded_summary.encode('utf-8'))<=60000,'CADENCE_SUMMARY_PIPE_BUDGET'
            print('GG_CLOUD_GEOMETRIC_FRAME_RATE:'+encoded_summary,flush=True)
            print('PASS geometric-frame-rate',flush=True)
            return

        if scenario in ('geometric','geometric-facts'):
            from backend.game_engine_model_store import validate_model_file
            def managed():
                return browser_json('window.ggRelationCloud.computerStatus()')
            assert managed()['task']=='geometric' and managed()['budgetSeconds']==0,managed()
            assert status()['aiKind']=='geometric' and status()['geometric']['ready'],status()
            contract=browser_json('''(() => {
                const visible=id=>{const e=document.getElementById(id);return !!e&&e.getClientRects().length>0;};
                const a=window.ggRelationCloud,m=a.geometricModel();
                return {keys:Object.keys(m).sort(),context:m.context,requiredWords:a.geometricStatus().requiredWords,material:visible('geom-context-prompt'),add:visible('geom-add'),
                    start:visible('computer-start'),pause:visible('computer-pause'),old:visible('omni-material'),
                    task:visible('computer-task'),build:visible('lang-build'),canvas:document.querySelectorAll('canvas').length,
                    virtualMemory:visible('virtual-memory-card'),virtualWork:visible('virtual-work-card'),
                    capacity:document.getElementById('virtual-memory-meter').dataset,
                    fileLabel:document.getElementById('metric-packed-label').textContent,
                    memoryDetails:document.getElementById('geom-capacity-details').textContent,
                    comparison:document.getElementById('geom-cost-comparison').textContent};
            })()''')
            assert contract['keys']==sorted(['schema','vocab','context','hidden','bits','scale','axisBits','scene']),contract
            assert contract['material'] and contract['add'] and contract['start'] and contract['pause'],contract
            assert not contract['old'] and not contract['task'] and not contract['build'] and contract['canvas']==1,contract
            assert contract['virtualMemory'] and contract['virtualWork'],contract
            assert contract['context']==16 and contract['requiredWords']==1789,contract
            assert int(contract['capacity']['usedBits'])==contract['requiredWords']*16 and int(contract['capacity']['capacityBits'])==2304*36,contract
            assert contract['fileLabel']=='SCENARRAYER · RAM' and 'Vikter' in contract['memoryDetails'] and 'Ledigt' in contract['memoryDetails'],contract
            assert 'inte uppmätt' in contract['comparison'],contract
            if scenario=='geometric-facts':
                compact=browser_json('''(() => {
                    const byId=id=>document.getElementById(id);
                    const panel=byId('tool-ai'),data=byId('tool-system-data');
                    const metrics=[...panel.querySelectorAll('.geometric-fact-section')];
                    return {tabs:[...document.querySelectorAll('[data-section]')].filter(e=>!e.hidden).map(e=>e.dataset.section),
                        inline:panel.contains(data)&&!data.hidden,
                        closed:[...data.querySelectorAll(':scope > details')].filter(e=>!e.open).length,
                        overview:[...panel.querySelectorAll('.geometric-fact')].filter(e=>e.checkVisibility()).length,
                        early:byId('geom-add').getBoundingClientRect().top<metrics[0].getBoundingClientRect().top,
                        sections:metrics.length,overflow:panel.scrollWidth-panel.clientWidth};
                })()''')
                assert compact==dict(tabs=['work','advanced'],inline=True,closed=3,overview=11,
                                     early=True,sections=8,overflow=0),compact
                click_dom('#data-main-details > summary')
                assert browser_json('''(() => {
                    const input=document.getElementById('payload-input');
                    window.__payloadNode=input;
                    const button=document.querySelector('[aria-controls="payload-input"]');
                    return input.hidden&&button.getClientRects().length>0&&!button.disabled;
                })()''')
                click_dom('#section-advanced')
                click_dom('#tab-data')
                assert browser_json('window.__payloadNode===document.querySelector(".tool-deck > #tool-data #payload-input")')
                click_dom('#section-work')
                assert browser_json('''window.__payloadNode===document.querySelector("#geometric-lab #data-main-slot #payload-input")
                    &&document.getElementById("data-main-details").open''')
                click_dom('#data-main-details > summary')
                click_dom('#geom-domain-progress > summary')
                for _ in range(compact['sections']):
                    click_dom('#geom-summary .geometric-fact-section:not([open]) > summary')
                facts=browser_json('''(() => {
                    const summary=document.getElementById('geom-summary'),panel=summary.closest('.tool-panel'),
                        phase=document.getElementById('geom-state'),header=phase.parentElement,
                        nodes=[...summary.querySelectorAll('dd[id^="geom-fact-"]')],rows=nodes.map(node=>node.parentElement),
                        rect=element=>{const r=element.getBoundingClientRect(),s=summary.getBoundingClientRect();
                            return {top:r.top-s.top,width:r.width,height:r.height};},baseline=rows.map(rect),
                        baselineHeight=summary.getBoundingClientRect().height,baselineHeaderHeight=header.getBoundingClientRect().height,
                        contentTop=()=>summary.getBoundingClientRect().top-panel.getBoundingClientRect().top+panel.scrollTop,
                        baselineTop=contentTop(),ids=nodes.map(node=>node.id),
                        states=new Set(),probe={observerBatches:0,samples:0,scrollSamples:0,maxScrollDrift:0,
                            holdScroll:false,expectedScroll:0,failures:[],containment:{checks:0,rows:rows.length,columns:2*rows.length,
                                observedRowContainment:getComputedStyle(rows[0]).contain,
                                scope:'Current stylesheet compared with row containment explicitly disabled and restored; does not assert that row containment is active.',
                                maxRectDelta:0,maxScrollDelta:0,failures:[]}};
                    function compareContainment(stage){
                        const targets=[...rows,...rows.flatMap(row=>[row.firstElementChild,row.lastElementChild]),
                                summary,panel,document.getElementById('stage'),document.getElementById('scene')],
                            snapshot=()=>({rects:targets.map(node=>{const r=node.getBoundingClientRect();return [r.x,r.y,r.width,r.height];}),
                                scroll:[summary,panel].map(node=>[node.scrollWidth,node.scrollHeight,node.clientWidth,node.clientHeight,node.scrollLeft,node.scrollTop])}),
                            contained=snapshot(),style=document.createElement('style');
                        style.textContent='.geometric-fact{contain:none!important}';document.head.appendChild(style);
                        const original=snapshot();style.remove();const restored=snapshot(),result=probe.containment;
                        result.checks++;
                        for(const actual of [contained,restored]){
                            const delta=key=>Math.max(0,...actual[key].flatMap((values,i)=>values.map((value,j)=>Math.abs(value-original[key][i][j])))),
                                rectDelta=delta('rects'),scrollDelta=delta('scroll');
                            result.maxRectDelta=Math.max(result.maxRectDelta,rectDelta);result.maxScrollDelta=Math.max(result.maxScrollDelta,scrollDelta);
                            if((rectDelta>.01||scrollDelta>.01)&&result.failures.length<8)result.failures.push({stage,rectDelta,scrollDelta});
                        }
                    }
                    function check(stage){
                        // These synchronous A/B snapshots share the exact same
                        // current values. Retain the original bounded live
                        // observer checks without adding A/B work every update.
                        if(stage!=='live-update')compareContainment(stage);
                        const current=[...summary.querySelectorAll('dd[id^="geom-fact-"]')],actual=rows.map(rect),
                            same=current.length===89&&['tested','kept','changes'].every(key=>ids.includes('geom-fact-factor-'+key))
                                &&current.every((node,i)=>node===nodes[i]&&node.id===ids[i]
                                &&node.parentElement===rows[i]&&rows[i].children.length===2&&rows[i].firstElementChild.tagName==='DT'),
                            height=Math.max(...actual.map((r,i)=>Math.abs(r.height-baseline[i].height))),
                            top=Math.max(...actual.map((r,i)=>Math.abs(r.top-baseline[i].top))),
                            width=Math.max(...actual.map((r,i)=>Math.abs(r.width-baseline[i].width))),
                            summaryDelta=Math.abs(summary.getBoundingClientRect().height-baselineHeight),
                            headerDelta=Math.abs(header.getBoundingClientRect().height-baselineHeaderHeight),
                            contentDelta=Math.abs(contentTop()-baselineTop),
                            drift=probe.holdScroll?Math.abs(panel.scrollTop-probe.expectedScroll):0;
                        probe.samples++;if(probe.holdScroll)probe.scrollSamples++;
                        probe.maxScrollDrift=Math.max(probe.maxScrollDrift,drift);
                        states.add(document.getElementById('geom-state').textContent);
                        if((!same||height>.1||top>.1||width>.1||summaryDelta>.1||headerDelta>.1||contentDelta>.1||drift>.1)&&probe.failures.length<8)
                            probe.failures.push({stage,same,height,top,width,summaryDelta,headerDelta,contentDelta,drift});
                        return {same,height,top,width,summaryDelta,headerDelta,contentDelta,drift};
                    }
                    probe.pin=()=>{panel.scrollTop=260;probe.expectedScroll=panel.scrollTop;probe.holdScroll=true;return check('pin');};
                    probe.snapshot=stage=>{check(stage);return {rows:nodes.length,observerBatches:probe.observerBatches,
                        samples:probe.samples,scrollSamples:probe.scrollSamples,maxScrollDrift:probe.maxScrollDrift,
                        stateCount:states.size,failures:probe.failures,summaryHeight:baselineHeight,
                        rowHeightMin:Math.min(...baseline.map(r=>r.height)),rowHeightMax:Math.max(...baseline.map(r=>r.height)),
                        headerHeight:baselineHeaderHeight,panelWidth:panel.clientWidth,panelHeight:panel.clientHeight,
                        containment:probe.containment};};
                    const saved=nodes.map(node=>({text:node.textContent,title:node.title})),
                        realZeros=['base-steps','transitions'].every(key=>document.getElementById('geom-fact-'+key).textContent==='0'),
                        long='123456789012345678901234567890 · '+'långt mätvärde '.repeat(30);
                    // Presentation-only stress: model, service and receipts are
                    // untouched. Restore the exact values before real START.
                    for(const node of nodes){node.textContent=long;node.title=long;}
                    const longCheck=check('long-values'),ellipsis=nodes.every(node=>{
                        const style=getComputedStyle(node);return node.scrollWidth>node.clientWidth&&style.whiteSpace==='nowrap'
                            &&style.textOverflow==='ellipsis'&&style.overflowX==='hidden'&&node.title===long;});
                    for(const key of ['validation','ai-validation']){const node=document.getElementById('geom-fact-'+key);
                        node.textContent=key==='validation'?'0.0000 → 0.0000':'0.0000';node.title=node.textContent;}
                    const zeroCheck=check('zero-loss-presentation'),zeroLoss=document.getElementById('geom-fact-ai-validation').textContent==='0.0000';
                    const phaseText=phase.textContent,phaseTitle=phase.title;phase.textContent=long;phase.title=long;
                    const phaseCheck=check('long-phase-label'),phaseStyle=getComputedStyle(phase),
                        headerEllipsis=phase.scrollWidth>phase.clientWidth&&phaseStyle.whiteSpace==='nowrap'
                            &&phaseStyle.textOverflow==='ellipsis'&&phaseStyle.overflowX==='hidden';
                    phase.textContent=phaseText;phase.title=phaseTitle;
                    nodes.forEach((node,i)=>{node.textContent=saved[i].text;node.title=saved[i].title;});
                    states.clear();probe.stress={realZeros,zeroLoss,ellipsis,headerEllipsis,longCheck,zeroCheck,phaseCheck};probe.pin();
                    const observer=new MutationObserver(()=>{probe.observerBatches++;
                        // Bound expensive layout sampling; manual phase/pause
                        // boundaries below always receive an additional check.
                        if(probe.observerBatches<=256)check('live-update');});
                    observer.observe(summary,{subtree:true,childList:true,attributes:true,attributeFilter:['title']});
                    observer.observe(document.getElementById('geom-state'),{childList:true,subtree:true});
                    probe.finish=()=>{observer.disconnect();return {...probe.snapshot('paused'),stress:probe.stress};};
                    window.__geomFactLayout=probe;return {...probe.snapshot('initial'),stress:probe.stress};
                })()''')
                assert facts['rows']==89 and facts['rowHeightMin']==19 and facts['rowHeightMax']==19 and facts['headerHeight']==19,facts
                assert facts['panelWidth']>0 and facts['panelHeight']>0 and not facts['failures'],facts
                assert facts['containment']['checks']>=5 and not facts['containment']['failures'],facts
                assert all(facts['stress'][key] for key in ('realZeros','zeroLoss','ellipsis','headerEllipsis')),facts

                click_dom('#computer-start')
                wait_for(lambda:managed()['active'] and (status()['geometric'].get('service') or {}).get('running'),
                         'Causal inspector START did not admit its normal learner',10)
                assert browser_json('window.__payloadNode.inert && !document.getElementById("geom-add").inert')
                wait_for(lambda:browser_json('document.getElementById("geom-fact-improvements").textContent')=='0',
                         'Initial zero improvement count was not presented by the live learner',5)
                register_frames=set();register_samples=[]
                def completed_causal_passes():
                    value=status();geometric=value['geometric'];visual=value['geometricVisualization'];memory=visual.get('memory')
                    if (visual['verified'] and memory and memory['source']=='geometric-registers'
                            and memory['points']>0 and (memory.get('observedScalars') or 0)>0):
                        frame=visual['frames']
                        if frame not in register_frames:
                            register_frames.add(frame)
                            if len(register_samples)<8:
                                register_samples.append(dict(frame=frame,phase=memory['stage'],points=memory['points'],
                                    observedScalars=memory['observedScalars'],virtualTransitions=memory['virtualTransitions']))
                    service=geometric.get('service') or {}
                    primary=service.get('primary') or {}
                    return value if (geometric.get('language') and service.get('languageTrials',0)>=8
                        and primary.get('passes',0)>=1 and primary.get('attemptedUpdates',0)>=8
                        and not primary.get('running') and len(register_frames)>=2) else None
                completed=wait_for(completed_causal_passes,'Eight AI trials and the same running primary learner did not finish',25)
                during=browser_json('window.__geomFactLayout.snapshot("completed-causal-passes")')
                assert not during['failures'],during
                click_dom('#computer-pause')
                wait_for(lambda:not managed()['active'] and not status()['geometric']['running'],
                         'Inspector PAUSE did not stop its actual causal work',12)
                paused=status()['geometric'];service=paused['service']
                primary=service['primary']
                primary_facts=browser_json('''(() => {
                    const g=window.ggRelationCloud.geometricStatus(),p=g.service.primary,n=new Intl.NumberFormat('sv-SE');
                    return ['passes','improvements'].every((name,i)=>document.getElementById('geom-fact-base-'+name).textContent
                        ===n.format(p[i?'acceptedPasses':'passes']))
                        &&document.getElementById('geom-fact-growth-attempts').textContent===n.format(p.growthAttempts)
                        &&document.getElementById('geom-fact-base-trial').textContent===p.lastTrialMs.toFixed(1)+' ms';
                })()''')
                assert primary_facts,primary
                assert browser_json('!window.__payloadNode.inert')
                browser_json('delete window.__payloadNode')
                shared_facts=browser_json('''(() => {
                    const g=window.ggRelationCloud.geometricStatus(),n=new Intl.NumberFormat('sv-SE'),
                        text=id=>document.getElementById(id).textContent;
                    return !!g.sharedFeatures&&g.sharedFeatures.width===g.language.width
                        &&g.sharedNetwork.adapterParameters===2*g.language.width
                        &&text('geom-fact-parameters')===n.format(g.language.parameterCount+g.parameterCount+2*g.language.width)
                        &&text('geom-learning-heading')==='Gemensam AI · byteuppgift'
                        &&text('geom-primary-heading')==='Gemensam AI · symboluppgift';
                })()''')
                assert shared_facts,paused
                fact_layout=browser_json('window.__geomFactLayout.finish()')
                assert fact_layout['rows']==89 and fact_layout['observerBatches']>0 and fact_layout['stateCount']>=2,fact_layout
                assert fact_layout['scrollSamples']>0 and fact_layout['maxScrollDrift']<=.1 and not fact_layout['failures'],fact_layout
                assert fact_layout['containment']['checks']>=7 and not fact_layout['containment']['failures'],fact_layout
                settled=dict(passes=service['passes'],updates=service['attemptedUpdates'],steps=paused['language']['steps'])
                QTest.qWait(120)
                later=status()['geometric']
                assert not managed()['active'] and not later['running']
                assert settled==dict(passes=later['service']['passes'],updates=later['service']['attemptedUpdates'],steps=later['language']['steps'])
                assert not warnings and not host.gpu_requests,warnings
                browser_json('delete window.__geomFactLayout')
                print('GG_CLOUD_GEOMETRIC:'+json.dumps(dict(status='PASS',factRowsStable=True,factScrollStable=True,
                    factZeroValues=True,factOverflowEllipsis=True,factPhaseHeaderStable=True,factLayout=fact_layout,
                    completedCausalPasses=service['languageTrials'],attemptedUpdates=service['attemptedUpdates'],
                    primaryPasses=primary['passes'],primaryAttemptedUpdates=primary['attemptedUpdates'],primaryFactsMatch=primary_facts,
                    sharedNetworkFactsMatch=shared_facts,
                    verifiedRegisterSamples=len(register_frames),registerSamples=register_samples,pauseStoppedWork=True,
                    viewport=[960,720],renderer='offscreen/software',mainRestarted=False,
                    scope='Actual normal START, at least8 completed AI trials, one primary trial, verified register observations and PAUSE; native checkpoint ACK and Chrome DOM geometry/element identity/scroll/ellipsis. Long and zero-loss presentation stress does not mutate model or service. No screenshot or throughput claim.')),flush=True)
                print('PASS geometric-facts',flush=True)
                return

            # A pre-existing old rolling model belongs to the old engine. The
            # new coordinate checkpoint must not replace it or train from it.
            legacy=browser_async('''(async()=>{
                const N=await import(new URL('RelationCloudNeural.js',location.href));
                const C=await import(new URL('RelationCloudModelCodec.js',location.href));
                return (await C.packModel(N.createModel(8),{label:'Tidigare sparat minne'})).base64;
            })()''')
            assert legacy['ok'],legacy
            old=host.store.request('model-checkpoint',json.dumps({'file':legacy['value']}))
            assert old['status']=='PASS',old
            model_root=host.store.root.with_name(host.store.root.name+'-models')
            old_path=model_root/'continuous-checkpoint.ggmodel'
            old_bytes=old_path.read_bytes()
            original=browser_json('window.ggRelationCloud.geometricModel()')
            click_dom('#computer-start')
            wait_for(lambda:managed()['active'] and (status()['geometric'].get('service') or {}).get('running'),
                     'Geometric START did not admit its learner',10)
            frozen_time=status()['sharedGeometry']['time']
            wait_for(lambda:status()['geometricVisualization']['source']=='verified-working-coordinates'
                     and status()['geometricVisualization']['frames']>=2,
                     'Learner did not display verified working coordinates',10)
            assert not status()['geometryComputer']['clock']['running'],status()['geometryComputer']
            assert status()['sharedGeometry']['time']==frozen_time,'Unrelated carrier time moved during learning'
            trial=browser_async('''(async()=>{
                const G=await import(new URL('RelationCloudGeometry.js',location.href));
                const a=window.ggRelationCloud,work=a.geometricWorkingScene(),best=a.geometricModel(),v=a.status().geometricVisualization;
                if(!work)return {ready:false};
                const expected=G.observeGeometry(work.geometry,work.time),shown=a.observeGeometryComputer(0);
                return {ready:true,verified:v.verified,scope:v.source,phase:v.phase,scoring:v.scoring,
                    error:Math.max(...shown.position.map((x,i)=>Math.abs(x-expected.positions[i]))),
                    actualChanges:work.geometry.localPositions.some((x,i)=>x!==best.scene.geometry.localPositions[i]),
                    bytes:v.previewBytes,retainedSteps:a.geometricStatus().steps};
            })()''')
            assert trial['ok'] and trial['value']['ready'] and trial['value']['verified'],trial
            assert trial['value']['error']<1e-6 and trial['value']['actualChanges'],trial
            assert trial['value']['retainedSteps']==0 and trial['value']['bytes']>0,trial
            material='egen ny kunskap: järn och vatten kan undersökas i samma försök.'
            browser_json('document.getElementById("geom-context-prompt").value='+json.dumps("/lär "+material))
            browser_json('document.getElementById("geom-context-prompt").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}))')
            try:
                wait_for(lambda:status()['geometric']['omni']['pending']>=1 or status()['geometric']['omni']['revision']==1,
                         'Material did not enter the existing geometric learner',5)
                learned=wait_for(lambda:(v if v.get('service') and v['service']['acceptedPasses']>=1
                    and v['steps']>0 and v['omni']['revision']==1 and v['omni']['pending']==0 else None)
                    if(v:=status()['geometric']) else None,'Geometric mixed learning did not retain a validated update',30)
            except AssertionError as error:
                raise AssertionError(dict(error=str(error),computer=status()['computer'],geometric=status()['geometric'],
                    notice=browser_json('document.getElementById("notice").textContent'))) from error
            click_dom('#computer-pause')
            wait_for(lambda:not managed()['active'] and not status()['geometric']['running'],
                     'Geometric PAUSE did not drain its bounded work',12)
            paused=status()['geometric'];service=paused['service']
            assert service['validationLoss']<service['initialValidationLoss'],service
            assert paused['transitions']>=paused['steps']*4 and paused['steps']>=32,paused
            assert not status()['geometryComputer']['clock']['running'],status()['geometryComputer']
            assert status()['geometricVisualization']['source']=='retained-coordinates',status()['geometricVisualization']
            assert status()['geometricVisualization']['previewBytes']==0,status()['geometricVisualization']
            assert browser_json('window.ggRelationCloud.geometricWorkingScene()') is None
            work_meter=browser_json("({rate:document.getElementById('virtual-work-value').textContent,label:document.getElementById('metric-packed-label').textContent})")
            assert work_meter['label']=='MODELLFIL · DISK',work_meter
            measured_rate=float(work_meter['rate'].split()[0])
            assert abs(measured_rate-service['attemptedUpdates']*1000/service['cpuMs'])<.051,(work_meter,service)
            held_before_diagnostic=browser_json('window.ggRelationCloud.geometricModel()')
            activate_tool('point')
            browser_json('window.ggRelationCloud.configure({clouds:4,pointsPerCloud:32,phaseBits:6})')
            assert status()['pointCount']==128,status()
            click_dom('#section-work')
            try:
                wait_for(lambda:status()['sharedGeometry']['owner']=='geometric' and status()['pointCount']==2304,
                         'Returning from another operator did not restore the retained geometric computer',8)
            except AssertionError as error:
                s=status()
                raise AssertionError(dict(error=str(error),owner=s['sharedGeometry']['owner'],points=s['pointCount'],
                    computer=s['computer'],view=s['computerView'],geometric=s['geometric'],
                    notice=browser_json('document.getElementById("notice").textContent'))) from error
            assert browser_json('window.ggRelationCloud.geometricModel()')==held_before_diagnostic
            shared=browser_async('''(async()=>{
                const a=window.ggRelationCloud,m=a.geometricModel();
                const G=await import(new URL('RelationCloudGeometricComputer.js',location.href));
                const V=await import(new URL('RelationCloudGeometry.js',location.href));
                const s=G.inspect(m),id=s.pointIds[s.layout.segments.hidden.offset];
                const shown=a.observeGeometryComputer(id),expected=V.observeGeometry(m.scene.geometry,shown.time).positions;
                return {maxError:Math.max(...shown.position.map((x,i)=>Math.abs(x-expected[id*3+i]))),minMargin:s.minMargin};
            })()''')
            assert shared['ok'] and shared['value']['maxError']<1e-6 and shared['value']['minMargin']>=4,shared
            # The probe uses actual phase transitions, and persists the new
            # registers as coordinates. No neural parameter array is present.
            query='hej '
            expected=browser_async('''(async()=>{
                const G=await import(new URL('RelationCloudGeometricComputer.js',location.href));
                const O=await import(new URL('RelationCloudOmni.js',location.href));
                const m=window.ggRelationCloud.geometricModel();return (await G.observeAsync(m,O.encodeObservation('hej ',m).input)).next;
            })()''')
            assert expected['ok'],expected
            before_probe=paused['transitions']
            click_dom('details.geometric-probe > summary')
            browser_json('document.getElementById("geom-context-prompt").value='+json.dumps('/prov '+query))
            browser_json('document.getElementById("geom-context-prompt").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}))')
            wait_for(lambda:not status()['geometric']['running'] and status()['geometric']['transitions']>=before_probe+3,
                     'Probe did not execute coordinate state transitions',10)
            assert browser_json('document.getElementById("geom-answer").textContent').startswith(expected['value']),expected
            held_model=browser_json('window.ggRelationCloud.geometricModel()')
            held_session=browser_json('window.ggRelationCloud.geometricSession()')
            raw=(model_root/'geometric-checkpoint.ggmodel').read_bytes()
            native=validate_model_file(raw)
            assert native['kind']=='geometric' and native['bytes']==len(raw) and len(raw)<1048576,native
            meta_size=struct.unpack_from('<I',raw,12)[0]
            manifest=json.loads(raw[32:32+meta_size])
            assert all(s['name'].startswith('scene.') for s in manifest['sections']),manifest['sections']
            assert len(manifest['sections'])==7 and manifest['learningState']==held_session,manifest
            assert old_path.read_bytes()==old_bytes,'Old checkpoint was overwritten'
            assert len(list(model_root.glob('*.ggmodel')))==2
            # Destroy renderer/JS RAM and rebuild exclusively from the saved
            # coordinate file. Opening never performs learning by itself.
            root.setProperty('experiment','relations')
            wait_for(lambda:item('gameEngineCloudLab') is None,'Geometric page did not unload')
            root.setProperty('experiment','cloud')
            cloud=wait_for(lambda:item('gameEngineCloudLab'),'Geometric page did not recreate')
            wait_for(lambda:cloud.property('ready'),'Geometric page did not become ready after reload')
            # Recreating the QML page also creates a fresh browser profile.
            # Exercise the same primary-only START on both sides of reload.
            browser=item('gameEngineCloudBrowser')
            main_profile_web_profile=browser.property('profile')
            main_profile_web_profile.setUrlRequestInterceptor(main_profile_interceptor)
            main_profile_interceptor.counts['RelationCloud.js']=0
            cloud.setProperty('ready',False)
            assert not reload_page.call([engine.newQObject(browser)]).isError()
            wait_for(lambda:cloud.property('ready'),'Did not reload primary-only fixture')
            assert main_profile_interceptor.counts['RelationCloud.js']>0
            wait_model_lookup()
            assert managed()['task']=='geometric' and not managed()['active'],managed()
            assert browser_json('window.ggRelationCloud.geometricModel()')==held_model
            assert browser_json('window.ggRelationCloud.geometricSession()')==held_session
            held_steps=status()['geometric']['steps'];QTest.qWait(120)
            assert browser_json('window.ggRelationCloud.geometricModel()')==held_model
            click_dom('#computer-start')
            resumed=wait_for(lambda:(v if v['steps']>held_steps else None) if(v:=status()['geometric']) else None,
                             'Reloaded coordinate model did not continue its learning',25)
            click_dom('#computer-pause')
            wait_for(lambda:not managed()['active'] and not status()['geometric']['running'],'Reloaded learner did not pause',12)
            assert old_path.read_bytes()==old_bytes and not host.gpu_requests
            assert not warnings,warnings
            print('GG_CLOUD_GEOMETRIC:'+json.dumps(dict(status='PASS',coordinateOnlyModel=True,
                geometricPhasesExecuted=True,mixedLearningImproved=True,materialQueuedAndSaved=True,
                verifiedWorkingCoordinates=True,noUnrelatedCarrierClock=True,workingPreviewCleared=True,
                sharedCanvasCoordinatesMatch=True,exactAutomaticResume=True,continuedAfterResume=True,
                legacyCheckpointPreserved=True,fixture='primary-only START',hidden=paused['hidden'],stepsSaved=held_steps,stepsResumed=resumed['steps'],
                transitionsSaved=before_probe+3,checkpointBytes=len(raw),minMargin=shared['value']['minMargin'],
                validationBefore=service['initialValidationLoss'],validationAfter=service['validationLoss'],
                nativeGpuJobs=0,mainRestarted=False)),flush=True)
            print('PASS geometric',flush=True)
            return

        if scenario == 'omni':
            from backend.game_engine_model_store import validate_model_file

            def managed():
                return browser_json('window.ggRelationCloud.computerStatus()')

            # The normal entry point exposes one persistent model and two run
            # buttons. Format/task/motor/build choices are diagnostic controls.
            contract = browser_json('''(() => {
                const visible=e=>!e.hidden&&!e.closest('details:not([open])')
                    &&getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().width>0&&e.getBoundingClientRect().height>0;
                window.__omniCanvas=document.getElementById('scene');
                return {task:document.getElementById('computer-task').value,budget:document.getElementById('computer-budget').value,
                    choices:[...document.querySelectorAll('select')].filter(visible).map(e=>e.id),
                    starts:[...document.querySelectorAll('button')].filter(e=>visible(e)&&/^STARTA/.test(e.textContent.trim())).map(e=>e.id),
                    builds:[...document.querySelectorAll('button')].filter(e=>visible(e)&&/BYGG/.test(e.textContent.trim())).map(e=>e.id),
                    add:visible(document.getElementById('omni-add')),material:visible(document.getElementById('omni-material'))};
            })()''')
            assert contract==dict(task='language',budget='0',choices=['target-hz'],starts=['computer-start'],builds=[],add=True,material=True),contract
            assert managed()['task']=='language' and managed()['budgetSeconds']==0 and not managed()['active'],managed()
            original=browser_json('window.ggRelationCloud.languageModel()')
            assert original['steps']==0 and (status()['language'].get('omni') or {}).get('materials')==0,status()['language']
            click_dom('#computer-start')

            def learned():
                value=status()['language'];service=value.get('service') or {}
                assert managed()['phase']!='error',(managed(),value)
                return value if service.get('acceptedPasses',0)>=1 and value['steps']>0 else None

            before_material=wait_for(learned,'Normal START did not train and retain the common model',25)
            assert managed()['active'] and before_material['curriculum']=='omni',before_material
            assert before_material['omni']['resumed'] and before_material['geometryBound'],before_material
            assert before_material['hidden']>original['hidden'] and before_material['service']['growths']>=1,before_material
            assert before_material['service']['validationDelta']>0,before_material
            material_before=browser_json('window.ggRelationCloud.languageModel()')
            for material in ('Energi kan mätas. Samband kan provas. Kunskap kan läras.',
                             json.dumps({'input':['f','3','2','_'],'target':'6'})):
                browser_json('document.getElementById("omni-material").value='+json.dumps(material))
                assert not browser_json('document.getElementById("omni-add").disabled')
                click_dom('#omni-add')
                assert managed()['active'] and managed()['task']=='language',managed()
                # The editor retains the text until its durable pass-boundary
                # write succeeds; another input may be queued in the meantime.
                assert status()['language']['omni']['pending']>=1,status()['language']

            fed=wait_for(lambda: (v if v.get('omni') and v['omni']['revision']==2
                and v['omni']['materials']==2 and v['omni']['pending']==0 else None)
                if (v:=status()['language']) else None,'Queued material did not enter the same model',25)
            assert fed['steps']>=before_material['steps'] and fed['hidden']>=before_material['hidden'],fed
            assert browser_json('window.__omniCanvas===document.getElementById("scene")')
            current=browser_json('window.ggRelationCloud.languageModel()')
            assert current['seed']==original['seed'] and current['context']==original['context']
            assert current['vocab'][:len(material_before['vocab'])]==material_before['vocab']
            assert status()['sharedGeometry']['count']==2304
            click_dom('#computer-pause')
            wait_for(lambda:not managed()['active'] and not status()['language']['running'],
                'Primary PAUSE did not retain the common model and material',15)
            held_model=browser_json('window.ggRelationCloud.languageModel()')
            held_session=browser_json('window.ggRelationCloud.omniSession()')
            held_status=status()['language']
            assert held_session['revision']==2 and len(held_session['materials'])==2,held_session
            assert {row['kind'] for row in held_session['materials']}=={'text','rows'},held_session
            assert held_status['modelFile']['matchesModel'] and held_status['modelFile']['learningState'],held_status
            assert held_model['steps']>=before_material['steps'] and held_model['hidden']>=original['hidden']
            assert not status()['geometryComputer']['clock']['running']

            # Native admission validates the actual compact file, including its
            # bounded replay state. The browser's in-memory copy is insufficient.
            stored=host.store.request('model-load','continuous-checkpoint')
            assert stored['status']=='PASS',stored
            raw=base64.b64decode(stored['file']);native=validate_model_file(raw)
            metadata_size=struct.unpack_from('<I',raw,12)[0]
            manifest=json.loads(raw[32:32+metadata_size])
            assert manifest['learningState']==held_session
            assert native['steps']==held_model['steps'] and len(raw)<=1048576,native
            model_root=host.store.root.with_name(host.store.root.name+'-models')
            files=list(model_root.glob('*.ggmodel'))
            assert len(files)==1 and files[0].name=='continuous-checkpoint.ggmodel',files
            assert not list(model_root.glob('.model-save-*.tmp'))

            # A recreated web view starts from the same model/session without
            # a manual load, curriculum selection, new net or training action.
            root.setProperty('experiment','relations')
            wait_for(lambda:item('gameEngineCloudLab') is None,'Omni page did not unload')
            root.setProperty('experiment','cloud')
            cloud=wait_for(lambda:item('gameEngineCloudLab'),'Omni page did not recreate')
            wait_for(lambda:cloud.property('ready'),'Omni page did not become ready after recreation')
            wait_model_lookup()
            wait_for(lambda:not status()['language']['running'] and (status()['language'].get('omni') or {}).get('resumed')
                     and status()['language'].get('modelFile'), 'Saved Omni state did not resume automatically',10)
            assert not managed()['active'] and managed()['task']=='language' and managed()['budgetSeconds']==0,managed()
            assert browser_json('window.ggRelationCloud.languageModel()')==held_model
            assert browser_json('window.ggRelationCloud.omniSession()')==held_session
            QTest.qWait(120)
            assert browser_json('window.ggRelationCloud.languageModel()')==held_model
            assert not status()['geometryComputer']['clock']['running']
            click_dom('#computer-start')
            resumed=wait_for(lambda:(v if v.get('service') and v['service'].get('attemptedUpdates',0)>0
                 and v['steps']>held_model['steps'] else None) if(v:=status()['language']) else None,
                 'START did not continue training above the saved model steps',25)
            assert resumed['omni']['revision']==2 and resumed['hidden']>=held_model['hidden'],resumed
            assert browser_json('window.ggRelationCloud.languageModel()')['seed']==held_model['seed']
            click_dom('#computer-pause')
            wait_for(lambda:not managed()['active'] and not status()['language']['running'],'Resumed Omni model did not pause',15)
            assert not status()['geometryComputer']['clock']['running'] and not warnings,(status(),warnings)
            assert not host.gpu_requests
            print('GG_CLOUD_OMNI:'+json.dumps(dict(status='PASS',singleModelDefault=True,
                noPrimaryModelSelectors=True,materialAddedDuringRun=True,sameModelContinued=True,
                validationSelectedGrowth=True,
                replayStatePersisted=True,exactAutomaticResume=True,trainingContinuedAfterResume=True,
                hiddenBefore=original['hidden'],hiddenSaved=held_model['hidden'],hiddenResumed=resumed['hidden'],
                stepsSaved=held_model['steps'],stepsResumed=resumed['steps'],materialRevision=held_session['revision'],
                materialCount=len(held_session['materials']),checkpointFiles=len(files),checkpointBytes=len(raw),
                nativeGpuJobs=0,mainRestarted=False,
                scope='One actual Qt-rendered bounded geometric model; shared text/coded replay, gradients and native checkpoint.')),flush=True)
            print('PASS omni',flush=True)
            return

        if scenario == 'learning-motion':
            def managed():
                return browser_json('window.ggRelationCloud.computerStatus()')

            def motion():
                return browser_json('''(() => {
                    const a=window.ggRelationCloud,s=a.status(),o=a.observeLanguage();
                    return {frames:s.frames,time:s.sharedGeometry.time,clock:s.geometryComputer.clock,
                        world:o?.worldPositions?.slice(0,24)||[],service:s.language.service,
                        steps:s.language.steps,busy:s.busy};
                })()''')

            def frozen_state():
                value=motion()
                return {key:value[key] for key in ('frames','time','world','steps')}

            browser_json('window.ggRelationCloud.configureComputer({task:"language",engine:"cpu",budgetSeconds:0})')
            configured=browser_async('window.ggRelationCloud.loadLanguageCurriculum("logic")')
            assert configured['ok'] and configured['value']['curriculum']=='logic',configured
            browser_json('window.ggRelationCloud.showSection("work")')

            # First exercise the real shared START/PAUSE, without a test-only
            # controller seam or changed training defaults.
            click_dom('#computer-start')
            wait_for(lambda:managed()['active'] and motion()['clock']['running'],
                'Shared START did not start its language-owned carrier clock',5)
            common_first=motion()
            wait_for(lambda:motion()['time']>common_first['time']+.5 and motion()['frames']>common_first['frames'],
                'Shared language service did not move its authoritative geometry',5)
            click_dom('#computer-pause')
            wait_for(lambda:not managed()['active'] and not status()['language']['running'],
                'Shared PAUSE did not drain its language service',10)
            assert managed()['stopReason']=='PAUSED' and not motion()['clock']['running'],managed()
            QTest.qWait(120)
            first_pause=frozen_state();QTest.qWait(150)
            assert frozen_state()==first_pause

            # The existing explicit API supplies a deliberately unreachable
            # validation threshold. Every bounded attempt must still run;
            # rejected candidates must never replace the retained best model.
            # This route avoids adding production tuning controls just for QA.
            before_model=browser_json('window.ggRelationCloud.languageModel()')
            storage_before=len(host.actions)
            browser_json('''(() => {
                window.__learningMotionResult=null;
                window.ggRelationCloud.startLanguageService({budgetSeconds:0,updates:1,minDelta:1,add:1})
                    .then(value=>{window.__learningMotionResult={ok:true,value};},
                        error=>{window.__learningMotionResult={ok:false,error:String(error.message||error)};});
                return true;
            })()''')
            wait_for(lambda:status()['language']['service']['running'] and status()['language']['service']['passes']>=4,
                'Continuous learning stopped instead of trying after validation stagnation',5)
            early=motion();began=time.monotonic()
            assert early['clock']['running'] and early['clock']['owner']=='language',early
            assert len(early['world'])==24,early
            QTest.qWait(11200)
            later=motion();observed=time.monotonic()-began
            assert observed>11 and later['service']['running'] and status()['language']['running'],later
            assert later['service']['state'] in ('TRAINING','EXPLORING'),later['service']
            assert later['service']['passes']>early['service']['passes']>=4,(early['service'],later['service'])
            assert later['service']['cpuMs']>early['service']['cpuMs']>=0,(early['service'],later['service'])
            assert later['service']['attemptedUpdates']>early['service']['attemptedUpdates']>=4,(early['service'],later['service'])
            assert later['service']['trainedExamples']>early['service']['trainedExamples']>0,(early['service'],later['service'])
            assert later['service']['explorationAttempts']>early['service']['explorationAttempts']>0,(early['service'],later['service'])
            assert later['service']['acceptedPasses']==later['service']['checkpoints']==0,later['service']
            assert later['steps']==early['steps']==before_model['steps']
            assert browser_json('window.ggRelationCloud.languageModel()')==before_model
            assert not any(action in ('model-save','model-checkpoint') for action in host.actions[storage_before:]),host.actions
            assert later['clock']['running'] and later['time']>early['time']+10,(early,later)
            assert later['frames']>early['frames']+20,(early,later)
            assert later['world']!=early['world'],(early['world'],later['world'])

            # Pause is a real pointer interaction with the existing explicit
            # service control. The shared control was exercised above.
            click_dom('#lang-service-pause')
            result=wait_for(lambda:browser_json('window.__learningMotionResult'),
                'Explicit PAUSE did not finish its admitted bounded attempt',5)
            assert result['ok'] and result['value']['service']['stopReason']=='PAUSED',result
            wait_for(lambda:not status()['language']['running'] and not motion()['clock']['running'],
                'Carrier clock continued after the service paused',5)
            QTest.qWait(120)
            paused=frozen_state();QTest.qWait(200)
            assert frozen_state()==paused

            # Positive wall budgets retain their real deadline. They do not
            # inherit zero-budget exploration or an unbounded motion clock.
            browser_json('window.ggRelationCloud.configureComputer({task:"language",engine:"cpu",budgetSeconds:1})')
            browser_json('window.ggRelationCloud.showSection("work")')
            click_dom('#computer-start')
            wait_for(lambda:not managed()['active'] and not status()['language']['running'],
                'Positive-budget language run did not stop',6)
            finite=managed()
            assert finite['elapsedMs']>=0 and finite['elapsedMs']<5000,finite
            assert finite['phase']=='completed' and finite['stopReason']!='PAUSED',finite
            finite_service=status()['language']['service']
            assert not finite_service['continuous'] and finite_service['budgetSeconds']==1,finite_service
            assert not motion()['clock']['running'],motion()
            QTest.qWait(120)
            finite_frozen=frozen_state();QTest.qWait(150)
            assert frozen_state()==finite_frozen

            # The explicit API already accepts fractional positive budgets;
            # its new motion hook must preserve that existing contract.
            fractional=browser_async('window.ggRelationCloud.startLanguageService({budgetSeconds:0.25,updates:1,minDelta:1,add:1})',seconds=5)
            assert fractional['ok'] and fractional['value']['service']['budgetSeconds']==0.25,fractional
            assert not fractional['value']['service']['running'] and not motion()['clock']['running']

            browser_json('''(() => {
                window.__learningMotionResult=null;
                window.ggRelationCloud.startLanguageService({budgetSeconds:0,updates:1,minDelta:1,add:1})
                    .then(value=>{window.__learningMotionResult={ok:true,value};},
                        error=>{window.__learningMotionResult={ok:false,error:String(error.message||error)};});
                return true;
            })()''')
            wait_for(lambda:status()['language']['service']['passes']>=4,
                'Second continuous run did not start',5)
            held=browser_json('window.ggRelationCloud.languageModel()')
            browser_json('window.ggRelationCloud.setActive(false)')
            hidden=wait_for(lambda:browser_json('window.__learningMotionResult'),
                'Hidden language work did not cancel',5)
            assert hidden['ok'] and hidden['value']['status']=='CANCELLED',hidden
            assert not status()['language']['running'] and not motion()['clock']['running']
            assert browser_json('window.ggRelationCloud.languageModel()')==held
            hidden_frozen=frozen_state();QTest.qWait(150)
            assert frozen_state()==hidden_frozen
            assert not host.gpu_requests and not warnings,(host.gpu_requests,warnings)
            print('GG_CLOUD_LEARNING_MOTION:'+json.dumps(dict(status='PASS',observedSeconds=observed,
                boundedLearningContinued=True,retainedBestModelUnchanged=True,geometryKeptMoving=True,
                manualPauseStoppedMotion=True,commonStartPauseWorked=True,finiteBudgetStopped=True,
                fractionalBudgetPreserved=True,
                hiddenCancelledWithoutLateUpdates=True,passesBefore=early['service']['passes'],
                passesAfter=later['service']['passes'],framesAdvanced=later['frames']-early['frames'],
                attemptedUpdatesBefore=early['service']['attemptedUpdates'],attemptedUpdatesAfter=later['service']['attemptedUpdates'],
                geometrySecondsAdvanced=later['time']-early['time'],mainRestarted=False,
                scope='Actual Qt-rendered CPU learning attempts; frame count is not training work.')),flush=True)
            print('PASS learning-motion',flush=True)
            return

        if scenario == 'continuous':
            def computer_status():
                return browser_json('window.ggRelationCloud.computerStatus()')

            def configure_primary(task):
                value = browser_json('''(() => {
                    const a=window.ggRelationCloud;a.showSection('work');
                    for(const [id,value] of [['computer-task','''+json.dumps(task)+'''],['computer-engine','cpu'],['computer-budget','0']]){
                        const el=document.getElementById(id);el.value=value;
                        el.dispatchEvent(new Event('change',{bubbles:true}));
                    }
                    return {state:a.computerStatus(),minimum:document.getElementById('computer-budget').min,
                        budget:document.getElementById('computer-budget').value};
                })()''')
                assert value['minimum']=='0' and value['budget']=='0',value
                assert value['state']['task']==task and value['state']['requestedEngine']=='cpu',value
                assert value['state']['budgetSeconds']==0 and not value['state']['active'],value

            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:32,layout:"central",distribution:"volume"})')
            browser_json('''(() => {
                document.getElementById('rotor-program').value='SHIFT 0 1\\nOBSERVE';
                document.getElementById('rotor-ticks').value='1';
                document.getElementById('rotor-noise').value='0';
                window.__continuousCanvas=document.getElementById('scene');return true;
            })()''')
            configure_primary('rotor')
            assert browser_json('window.ggRelationCloud.setTime(3599.8)')==3599.8
            click_dom('#computer-start')
            wait_for(lambda:computer_status()['active'] and status()['rotor']['service']['blocks']>=1,
                'Common zero-budget START did not execute a real CPU rotor block',5)
            before_data=status()
            click_dom('#section-data')
            assert computer_status()['active'] and computer_status()['task']=='rotor',computer_status()
            assert browser_json('window.__continuousCanvas===document.getElementById("scene")')
            wait_for(lambda:status()['rotor']['service']['elapsedMs']>=1100,
                'Zero-budget rotor did not continue beyond one second',4)
            live=status()
            assert computer_status()['active'] and live['rotor']['service']['running'],live['rotor']
            assert live['sharedGeometry']['time']>3600,live['sharedGeometry']
            assert computer_status()['budgetSeconds']==0 and computer_status()['resolvedEngine']=='cpu'
            assert live['sharedGeometry']['revision']-before_data['sharedGeometry']['revision']==(
                live['rotor']['service']['blocks']-before_data['rotor']['service']['blocks']),(before_data['rotor'],live['rotor'])
            click_dom('#computer-pause')
            wait_for(lambda:not computer_status()['active'] and not computer_status()['working'],
                'Manual common PAUSE did not drain zero-budget rotor',5)
            rotor_paused=status()
            assert computer_status()['stopReason']=='PAUSED',computer_status()
            assert rotor_paused['rotor']['service']['stopReason']=='PAUSAD',rotor_paused['rotor']
            assert not rotor_paused['busy'] and not rotor_paused['geometryComputer']['clock']['running']
            QTest.qWait(120)
            assert status()['sharedGeometry']==rotor_paused['sharedGeometry']
            assert status()['rotor']['service']['blocks']==rotor_paused['rotor']['service']['blocks']

            # Normal learning prepares one mixed stream automatically. Text
            # and coded exercises use the same parameters and disjoint splits.
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:256,layout:"central",distribution:"volume"})')
            configure_primary('language')
            built=browser_json('window.ggRelationCloud.languageModel()')
            assert built['steps']==0 and built['hidden']==16,built
            source=browser_async('''(async()=>{
                const O=await import(new URL('./RelationCloudOmni.js',document.baseURI).href),a=window.ggRelationCloud,m=a.languageModel();
                const ds=O.prepareDataset(a.omniSession(),{vocab:m.vocab,context:m.context});
                return {stats:ds.stats,splits:Object.fromEntries(['train','validation','test'].map(key=>{
                    const s=ds[key];return [key,Array.from(s.targets,(target,i)=>({
                        input:Array.from(s.contexts.slice(i*m.context,(i+1)*m.context),id=>m.vocab[id]),target:m.vocab[target]}))];
                }))};
            })()''')
            assert source['ok'],source
            assert source['value']['stats']['text']>0 and source['value']['stats']['structured']>0,source
            splits=source['value']['splits'];split_keys={}
            for key,rows in splits.items():
                assert len(rows)>=8,(key,len(rows))
                for row in rows:
                    assert set(row)=={'input','target'} and len(row['input'])==4,row
                split_keys[key]={tuple(row['input']) for row in rows}
            assert not (split_keys['train']&split_keys['validation'] or split_keys['train']&split_keys['test']
                        or split_keys['validation']&split_keys['test']),split_keys
            baseline=browser_async('window.ggRelationCloud.evaluateLanguage({budgetSeconds:5})')
            assert baseline['ok'] and baseline['value']['status']=='PASS',baseline
            model_saves=host.actions.count('model-save');rolling_saves=host.actions.count('model-checkpoint')
            click_dom('#computer-start')

            def checkpoint_ready():
                current=status()['language'];service=current.get('service')
                if service and service['checkpoints']>=1:
                    return current
                owner=computer_status()
                assert owner['phase']!='error',(owner,service)
                assert not service or service['state']!='WAITING',(service,current.get('lastReceipt'))
                return None

            wait_for(checkpoint_ready,'Real continuous learning did not retain an improved checkpoint',25)
            assert computer_status()['active'] and computer_status()['budgetSeconds']==0,computer_status()
            click_dom('#section-data')
            assert computer_status()['active'] and computer_status()['task']=='language',computer_status()
            assert computer_status()['resolvedEngine']=='cpu' and status()['language']['visible']
            click_dom('#computer-pause')
            wait_for(lambda:not computer_status()['active'] and not status()['language']['running'],
                'Manual common PAUSE did not finish its admitted learning pass',15)
            learned=status()['language'];service=learned['service'];checkpoint=learned['modelFile']
            assert computer_status()['stopReason']=='PAUSED' and service['stopReason']=='PAUSED',(computer_status(),service)
            assert service['continuous'] and service['budgetSeconds']==0 and service['checkpointStorage']=='rolling',service
            assert service['checkpointFileLimit']==1 and service['validationDelta']>0 and service['cpuMs']>0,service
            assert service['acceptedPasses']==service['checkpoints']>=1,service
            assert host.actions.count('model-checkpoint')-rolling_saves==service['checkpoints']+1,host.actions
            assert host.actions.count('model-save')==model_saves,host.actions
            held_model=browser_json('window.ggRelationCloud.languageModel()')
            assert held_model['steps']>built['steps'] and held_model!=built
            assert checkpoint['id']=='continuous-checkpoint' and checkpoint['checkpoint'] and checkpoint['matchesModel'],checkpoint
            model_root=host.store.root.with_name(host.store.root.name+'-models')
            files=list(model_root.glob('*.ggmodel'))
            assert len(files)==1 and files[0].name=='continuous-checkpoint.ggmodel',files
            assert files[0].stat().st_size==checkpoint['bytes']<1048576,checkpoint
            assert not list(model_root.glob('.model-save-*.tmp'))

            # Destroy JS RAM. The native rolling slot resumes automatically;
            # every saved parameter, RNG state and scene survives.
            root.setProperty('experiment','relations')
            wait_for(lambda:item('gameEngineCloudLab') is None,'Continuous page did not unload')
            root.setProperty('experiment','cloud')
            cloud=wait_for(lambda:item('gameEngineCloudLab'),'Continuous page did not recreate')
            wait_for(lambda:cloud.property('ready'),'Continuous page did not become ready after recreation')
            wait_model_lookup()
            wait_for(lambda:not status()['language']['running'] and (status()['language'].get('omni') or {}).get('resumed')
                     and status()['language'].get('modelFile'),'Continuous model did not resume automatically',10)
            assert status()['language']['modelFile']['matchesModel'] and status()['language']['curriculum']=='omni'
            assert browser_json('window.ggRelationCloud.languageModel()')==held_model
            tested=browser_async('window.ggRelationCloud.evaluateLanguage({budgetSeconds:5})')
            assert tested['ok'] and tested['value']['status']=='PASS',tested
            final_test=tested['value']
            assert final_test['examples']==len(splits['test']) and isfinite(final_test['loss']) and final_test['loss']>=0,final_test
            assert isfinite(final_test['accuracy']) and 0<=final_test['accuracy']<=1,final_test
            assert browser_json('window.ggRelationCloud.languageModel()')==held_model
            # One categorical answer follows the primary common owner, using
            # learned parameters rather than the exercise's answer oracle.
            input_row=splits['test'][0]['input']
            browser_json('window.ggRelationCloud.showSection("work")')
            browser_json('document.getElementById("lang-prompt").value='+json.dumps(json.dumps(input_row)))
            operations=status()['dashboard']['totalOperations']
            assert 'PRÖVA' in browser_json('document.getElementById("lang-generate").textContent')
            click_dom('details.omni-probe > summary')
            click_dom('#lang-generate')
            wait_for(lambda:not computer_status()['active'] and
                (status()['language']['lastReceipt'] or {}).get('operation')=='UPPGIFT',
                'Categorical primary answer did not finish through its common owner',5)
            prediction=json.loads(browser_json('document.getElementById("lang-output").value'))
            assert prediction['input']==input_row and prediction['target'] in held_model['vocab'],prediction
            assert isfinite(prediction['confidence']) and 0<=prediction['confidence']<=1,prediction
            assert computer_status()['phase']=='completed' and computer_status()['resolvedEngine']=='cpu'
            assert status()['dashboard']['totalOperations']==operations+1
            assert browser_json('window.ggRelationCloud.languageModel()')==held_model
            assert 'model-load' in host.actions and not host.gpu_requests and not warnings,(host.actions,host.gpu_requests,warnings)
            print('GG_CLOUD_CONTINUOUS:'+json.dumps(dict(status='PASS',rotorManualPause=True,
                geometryCrossedFormerHourLimit=True,dataNavigationPreservedOwner=True,structuredCurriculumBuilt=True,curriculum='omni',
                rotorBlocks=rotor_paused['rotor']['service']['blocks'],checkpointCount=service['checkpoints'],checkpointFiles=len(files),
                checkpointBytes=checkpoint['bytes'],exactModelReloadAfterPageDestruction=True,
                heldoutExamples=final_test['examples'],testExamples=len(splits['test']),heldoutPreservedModel=True,
                categoricalPrimaryAnswer=True,presetRestoredWithoutRebuild=True,
                heldoutLossBefore=baseline['value']['loss'],heldoutLossAfter=final_test['loss'],heldoutAccuracy=final_test['accuracy'],
                nativeGpuJobs=0,mainRestarted=False)),flush=True)
            print('PASS continuous',flush=True)
            return

        if scenario in ('computer','computer-real'):
            native = scenario == 'computer-real'
            def computer_status():
                return browser_json('window.ggRelationCloud.computerStatus()')

            def stopped_state():
                value = status()
                return {key: value[key] for key in ('sharedGeometry', 'frames')}

            def configure_computer(task='rotor', engine_name='auto', budget=1):
                value = browser_async('window.ggRelationCloud.configureComputer('+json.dumps(
                    {'task': task, 'engine': engine_name, 'budgetSeconds': budget})+')')
                assert value['ok'], value
                return value['value']

            # There is one computer control surface and three primary
            # inspectors. Existing controls keep their identity behind them.
            contract = browser_json('''(() => {
                const visible=el=>!el.hidden&&!el.closest('details:not([open])')&&getComputedStyle(el).display!=='none'
                    &&el.getBoundingClientRect().width>0&&el.getBoundingClientRect().height>0;
                window.__computerNodes=Object.fromEntries(['scene','tool-data','tool-merkle','tool-point']
                    .map(id=>[id,document.getElementById(id)]));
                return {sections:[...document.querySelectorAll('.section-tabs [data-section]')].map(e=>e.dataset.section),
                    task:document.getElementById('computer-task').value,
                    tasks:[...document.getElementById('computer-task').options].map(e=>e.value),
                    engine:document.getElementById('computer-engine').value,
                    engines:[...document.getElementById('computer-engine').options].map(e=>e.value),
                    budget:document.getElementById('computer-budget').value,
                    minimum:document.getElementById('computer-budget').min,
                    maximum:document.getElementById('computer-budget').max,
                    starts:[...document.querySelectorAll('button')].filter(e=>visible(e)&&/^STARTA/.test(e.textContent.trim())).map(e=>e.id),
                    expertVisible:visible(document.getElementById('advanced-tabs')),
                    statusLive:document.getElementById('computer-status').getAttribute('aria-live')};
            })()''')
            assert contract == dict(sections=['work','data','advanced'],task='language',
                tasks=['geometric','rotor','neural','language','matrix'],engine='auto',engines=['auto','cpu','gpu'],
                budget='0',minimum='0',maximum='60',starts=['computer-start'],
                expertVisible=False,statusLive='polite'), contract
            layouts = []
            for width,height in ((320,430),(320,660),(800,660),(1000,660)):
                view.resize(width,height); QTest.qWait(120)
                browser_json('window.ggRelationCloud.showSection("work")')
                layout = browser_json('''(() => {
                    const visible=e=>!e.hidden&&!e.closest('details:not([open])')&&getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().width>0&&e.getBoundingClientRect().height>0;
                    const stage=document.getElementById('stage').getBoundingClientRect(),deck=document.querySelector('.tool-deck').getBoundingClientRect();
                    return {width:innerWidth,height:innerHeight,stage:stage.height,deck:deck.height,
                        pageWidth:document.documentElement.scrollWidth,pageHeight:document.documentElement.scrollHeight,
                        starts:[...document.querySelectorAll('button')].filter(e=>visible(e)&&/^STARTA/.test(e.textContent.trim())).map(e=>e.id),
                        oldHidden:['build','rotor-cpu','rotor-gpu','rotor-start'].every(id=>!visible(document.getElementById(id)))};
                })()''')
                assert layout['stage']>0 and layout['deck']>0, layout
                assert layout['pageWidth']<=layout['width']+1 and layout['pageHeight']<=layout['height']+1, layout
                assert layout['starts']==['computer-start'] and layout['oldHidden'], layout
                layouts.append(layout)
            view.resize(960,720); QTest.qWait(120)
            assert computer_status()['task'] == 'language' and not computer_status()['active']
            # Legacy rotor diagnostics remain available by explicit choice.
            configure_computer()
            activate_tool('dynamics')
            assert browser_json('''['build','rotor-cpu','rotor-gpu','rotor-start'].every(id=>{
                const e=document.getElementById(id);return getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().width>0;
            })''')
            click_dom('#section-work')
            assert computer_status()['task'] == 'rotor' and not computer_status()['active']
            assert not status()['rotor']['bound'], status()['rotor']
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:32,layout:"central",distribution:"volume"})')
            browser_json('window.ggRelationCloud.select(17)')
            configure_computer()
            camera = status()['sharedGeometry']['camera']
            click_dom('#computer-start')
            admitted = wait_for(lambda: (v if v['active'] and v['resolvedEngine']=='cpu' else None)
                if (v:=computer_status()) else None, 'Default START did not admit its CPU rotor', 3)
            assert status()['rotor']['bound'] and status()['rotor']['count']==288, status()['rotor']
            assert browser_json('document.getElementById("computer-task").disabled')
            assert browser_json('document.getElementById("computer-engine").disabled')
            before_data = status()
            cancel_count = host.gpu_actions.count('cancel')
            click_dom('#section-data')
            assert computer_status()['active'], computer_status()
            assert status()['rotor']['service']['running'], status()['rotor']
            mounted = browser_json('''(() => {
                const a=window.__computerNodes;
                return {sameCanvas:a.scene===document.getElementById('scene'),
                    canvasCount:document.querySelectorAll('canvas').length,
                    data:document.getElementById('data-main-slot').contains(a['tool-data']),
                    storage:document.getElementById('storage-main-slot').contains(a['tool-merkle']),
                    point:document.getElementById('point-main-slot').contains(a['tool-point']),
                    unique:['scene','tool-data','tool-merkle','tool-point'].every(id=>document.querySelectorAll('#'+id).length===1),
                    dataVisible:!document.getElementById('tool-data').hidden,
                    storageVisible:!document.getElementById('tool-merkle').hidden,
                    expertVisible:getComputedStyle(document.getElementById('advanced-tabs')).display!=='none'};
            })()''')
            assert mounted == dict(sameCanvas=True,canvasCount=1,data=True,storage=True,point=True,
                unique=True,dataVisible=True,storageVisible=True,expertVisible=False), mounted
            for expression in (
                'window.ggRelationCloud.configureComputer({task:"matrix"})',
                'window.ggRelationCloud.configureComputer({engine:"gpu"})',
                'window.ggRelationCloud.writeData("not admitted","utf8",0)',
                'window.ggRelationCloud.startMatrixComputer("cpu")',
                'window.ggRelationCloud.runRotor("gpu")',
            ):
                refused = browser_async(expression)
                assert not refused['ok'], (expression, refused)
            assert computer_status()['task']=='rotor' and computer_status()['resolvedEngine']=='cpu'
            assert host.gpu_actions.count('cancel')==cancel_count and not host.gpu_requests, host.gpu_actions
            wait_for(lambda: not computer_status()['active'], 'Common one-second budget did not stop rotor', 4)
            budgeted = status()
            assert not budgeted['rotor']['service']['running'] and not budgeted['geometryComputer']['clock']['running']
            assert 900<=budgeted['rotor']['service']['elapsedMs']<3000, budgeted['rotor']['service']
            # Each completed rotor block publishes once. Moving the original
            # panels into Data must never capture/quantize the geometry again.
            assert budgeted['sharedGeometry']['revision']-before_data['sharedGeometry']['revision'] == (
                budgeted['rotor']['service']['blocks']-before_data['rotor']['service']['blocks']), (before_data,budgeted)
            assert budgeted['sharedGeometry']['camera']==camera and budgeted['selected']==17
            frozen = stopped_state()
            click_dom('#section-advanced')
            assert browser_json('getComputedStyle(document.getElementById("advanced-tabs")).display') != 'none'
            click_dom('#section-data'); click_dom('#section-work')
            QTest.qWait(120)
            assert status()['sharedGeometry']==frozen['sharedGeometry']
            assert browser_json('window.__computerNodes.scene===document.getElementById("scene")')

            # The common visible pause drains a CPU service and stops its
            # clock; settled work must not publish after that acknowledgement.
            configure_computer(budget=3)
            click_dom('#computer-start')
            wait_for(lambda: status()['rotor']['service']['blocks']>=1 and computer_status()['active'],
                'Second common START did not execute a rotor block', 3)
            click_dom('#computer-pause')
            wait_for(lambda: not computer_status()['active'] and not computer_status()['working'],
                'Common PAUSE did not drain rotor work', 3)
            paused = status(); QTest.qWait(150)
            assert not paused['busy'] and not paused['geometryComputer']['clock']['running'], paused
            assert status()['sharedGeometry']==paused['sharedGeometry']
            assert status()['rotor']['service']['blocks']==paused['rotor']['service']['blocks']

            # A pending native-protocol fixture exercises asynchronous drain.
            # Admission resolves while one matrix job is still in flight.
            configure_computer('matrix','gpu',3)
            jobs = len(host.gpu_requests)
            matrix_start = browser_async('window.ggRelationCloud.startComputer()')
            assert matrix_start['ok'] and matrix_start['value']['active'], matrix_start
            assert status()['matrix']['running'] and len(host.gpu_requests)==jobs+1, status()['matrix']
            cancels = host.gpu_actions.count('cancel')
            click_dom('#section-data')
            matrix_pause = browser_async('window.ggRelationCloud.pauseComputer()',seconds=70 if native else 8)
            assert matrix_pause['ok'] and not matrix_pause['value']['active'], matrix_pause
            matrix_done = status()
            assert matrix_done['matrix']['computer']['batches']==1, matrix_done['matrix']
            assert host.gpu_actions.count('cancel')==cancels, host.gpu_actions
            QTest.qWait(150)
            assert status()['sharedGeometry']==matrix_done['sharedGeometry']
            assert len(host.gpu_requests)==jobs+1
            native_receipts = []
            if native:
                native_receipts = [r for r in host.gpu_receipts if r['schema'] in (
                    'gg.cloud-gpu.matrix-result.v1','gg.cloud-gpu.matrix-result.v2')]
                assert native_receipts and all(r['backendVerified'] and r['backendMismatches']==0
                    and r['adapter']['fallback'] is False and r['deviceReleased'] and r['buffersReleased']
                    for r in native_receipts), native_receipts

            # GPU is an explicit unsupported choice for language. It must not
            # silently substitute CPU or alter the geometry before rejecting.
            # Restore the normal shared point bank after small rotor/matrix
            # diagnostics; Omni's 64-token roles exceed a 288-point bank.
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:256,layout:"central",distribution:"volume"})')
            configure_computer('language','gpu',1)
            language_before = status()['sharedGeometry']; jobs=len(host.gpu_requests)
            unsupported = browser_async('window.ggRelationCloud.startComputer()')
            assert not unsupported['ok'] and unsupported['error']=='COMPUTER_ENGINE_UNSUPPORTED', unsupported
            assert computer_status()['error']=='COMPUTER_ENGINE_UNSUPPORTED'
            assert not computer_status()['active'] and len(host.gpu_requests)==jobs
            assert status()['sharedGeometry']==language_before

            # Primary language actions use that same owner and selected motor.
            # The capture listener must suppress the original legacy click
            # handler, so one click produces exactly one operation.
            browser_json('''(() => {
                const api=window.ggRelationCloud;
                api.showSection('work');
                document.getElementById('lang-updates').value='2';
                document.getElementById('lang-auto-grow').checked=false;
                document.getElementById('lang-length').value='4';
                document.getElementById('lang-prompt').value='hej ';
                document.querySelector('details.omni-probe').open=true;
                window.__languageOwnerEvents=[];
                window.__languageOwnerObserver=new MutationObserver(()=>{
                    const s=api.computerStatus();
                    if(s.active)window.__languageOwnerEvents.push({task:s.task,engine:s.resolvedEngine,phase:s.phase});
                });
                window.__languageOwnerObserver.observe(document.getElementById('computer-start'),
                    {attributes:true,attributeFilter:['disabled']});
                return true;
            })()''')
            rejected_operations = status()['dashboard']['totalOperations']
            output_before = browser_json('document.getElementById("lang-output").value')
            click_dom('#lang-generate')
            assert computer_status()['error']=='COMPUTER_ENGINE_UNSUPPORTED'
            assert status()['dashboard']['totalOperations']==rejected_operations
            assert browser_json('document.getElementById("lang-output").value')==output_before
            configure_computer('language','cpu',1)
            language_steps = status()['language']['steps']
            language_operations = status()['dashboard']['totalOperations']
            activate_tool('ai')
            click_dom('#computer-train')
            try:
                wait_for(lambda: not computer_status()['active'] and status()['language']['steps']==language_steps+2,
                    'Common primary language TRAIN did not complete exactly two updates', 4)
            except AssertionError as error:
                raise AssertionError((str(error),computer_status(),status()['language'],
                    browser_json('document.getElementById("notice").textContent'))) from error
            trained_language = status()['language']
            assert computer_status()['phase']=='completed' and computer_status()['resolvedEngine']=='cpu', computer_status()
            assert trained_language['lastReceipt']['updates']==2 and trained_language['lastReceipt']['growth'] is None, trained_language
            assert status()['dashboard']['totalOperations']==language_operations+1
            generation_operations = status()['dashboard']['totalOperations']
            click_dom('#section-work')
            click_dom('#lang-generate')
            wait_for(lambda: not computer_status()['active']
                and (status()['language']['lastReceipt'] or {}).get('operation')=='GENERERING',
                'Primary GENERATE did not finish through the common CPU owner', 4)
            generated_language = status()
            assert computer_status()['phase']=='completed' and computer_status()['resolvedEngine']=='cpu', computer_status()
            assert generated_language['language']['lastReceipt']['status']=='PASS'
            assert generated_language['language']['lastReceipt']['generatedTokens']==4
            assert generated_language['language']['steps']==language_steps+2
            assert generated_language['dashboard']['totalOperations']==generation_operations+1
            assert generated_language['dashboard']['lastOperation']['kind']=='language-generate'
            assert generated_language['dashboard']['lastOperation']['units']==4
            owners = browser_json('''(() => {
                window.__languageOwnerObserver.disconnect();return window.__languageOwnerEvents;
            })()''')
            assert owners and all(s['task']=='language' and s['engine']=='cpu' for s in owners), owners

            # Common START uses its one-second budget for the real checkpoint
            # service. Data remains an inspector while the language owner runs.
            model_saves = host.actions.count('model-save')
            metadata_saves = host.actions.count('model-checkpoint')
            click_dom('#computer-start')
            service_started = wait_for(lambda:(value if value and value['budgetSeconds']==1 else None)
                if(value:=status()['language']['service']) is not None else None,
                'Shared finite START did not finish its asynchronous model preparation',3)
            language_live_navigation = computer_status()['active']
            click_dom('#section-data')
            if language_live_navigation and status()['language']['service']['running']:
                assert computer_status()['active'] and computer_status()['task']=='language'
                assert computer_status()['resolvedEngine']=='cpu'
            wait_for(lambda: not computer_status()['active'] and not status()['language']['running'],
                'Common language service exceeded its finite budget and drain', 5)
            language_service = status()['language']['service']
            assert not language_service['running'] and language_service['elapsedMs']<3000, language_service
            assert language_service['stopReason'] in (
                'BUDGET','PAUSED','NO_VALIDATION_GAIN','CHECKPOINT_LIMIT','CHECKPOINT_TIMEOUT','PASS_LIMIT'), language_service
            assert 0<=language_service['checkpoints']<=8
            assert language_service['acceptedPasses']==language_service['checkpoints']
            assert language_service['checkpoints']==host.actions.count('model-save')-model_saves<=8
            assert host.actions.count('model-checkpoint')-metadata_saves<=1
            if language_service['checkpoints']:
                saved_language = status()['language']['modelFile']
                assert saved_language['matchesModel'] and 0<saved_language['bytes']<=1048576, saved_language
            language_settled = status()['language']; QTest.qWait(120)
            assert status()['language']['steps']==language_settled['steps']
            assert status()['language']['service']['checkpoints']==language_service['checkpoints']

            # Use the same common TRAIN and START buttons with a real small
            # learned model, then verify its state through the existing API.
            configured = browser_async('window.ggRelationCloud.configureNeural(64)')
            assert configured['ok'], configured
            configure_computer('neural','auto',3)
            activate_tool('ai')
            click_dom('#computer-train')
            wait_for(lambda: status()['neural']['lastReceipt']
                if not computer_status()['active'] and (status()['neural']['lastReceipt'] or {}).get('status')=='PASS' else None,
                'Common TRAIN did not publish the real neural model', 5)
            learned = browser_json('window.ggRelationCloud.neuralModel()')
            assert learned['neurons']==64 and learned['factorCount']==3, learned
            click_dom('#section-work')
            click_dom('#computer-start')
            wait_for(lambda: status()['neural']['service']['running'] and computer_status()['active'],
                'Common START did not run the trained neural model', 3)
            assert computer_status()['resolvedEngine']=='cpu'
            click_dom('#section-data')
            assert computer_status()['active'] and status()['neural']['service']['running']
            neural_pause = browser_async('window.ggRelationCloud.pauseComputer()')
            assert neural_pause['ok'] and not neural_pause['value']['active'], neural_pause
            assert not status()['neural']['service']['running'] and not status()['geometryComputer']['clock']['running']
            assert browser_json('window.ggRelationCloud.neuralModel()')['factors']==learned['factors']

            configure_computer('rotor','cpu',3)
            browser_json('window.ggRelationCloud.showSection("work")')
            click_dom('#computer-start')
            wait_for(lambda: computer_status()['active'] and status()['rotor']['service']['blocks']>=1,
                'Hidden cancellation test did not execute rotor work', 3)
            root.setProperty('paneLive',False)
            wait_for(lambda: not status()['active'] and not computer_status()['active'] and not status()['busy'],
                'Top-level hidden view did not cancel its common computer', 3)
            hidden = stopped_state(); blocks=status()['rotor']['service']['blocks']; QTest.qWait(180)
            assert stopped_state()==hidden and status()['rotor']['service']['blocks']==blocks
            assert not status()['geometryComputer']['clock']['running']
            root.setProperty('paneLive',True)
            wait_for(lambda: status()['active'], 'Computer view did not reactivate')
            assert not computer_status()['active'] and status()['rotor']['service']['blocks']==blocks
            assert not warnings, warnings
            print('GG_CLOUD_COMPUTER:'+json.dumps(dict(status='PASS',scenario=scenario,nativeGpu=native,
                nativeReceipts=native_receipts,scope='Actual Qt-rendered shared computer',
                primaryTabs=contract['sections'],layouts=layouts,defaultRotorEngine=admitted['resolvedEngine'],
                dataNavigationPreservedRun=True,noNavigationQuantization=True,
                activeConfigurationAndOtherJobsRejected=True,budgetService=budgeted['rotor']['service'],
                commonPauseDrained=True,pendingMatrixDrain=True,languageGpuExplicitError=True,
                commonLanguageTrainTwoUpdates=True,languagePrimaryGenerationSingleOwner=True,
                languageService=language_service,languageDataNavigationObservedActive=language_live_navigation,
                commonNeuralTrainAndStart=True,sharedOriginalNodes=True,
                hiddenCancelledWithoutLateWrite=True)),flush=True)
            print('PASS '+scenario,flush=True)
            return

        if scenario in ('rotor', 'rotor-real'):
            native = scenario == 'rotor-real'
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:32,layout:"central",distribution:"volume"})')
            activate_tool('dynamics')
            assert status()['dynamicsKind'] == 'rotor', status()['dynamicsKind']
            browser_json('window.ggRelationCloud.setPlaying(false)')
            browser_json('window.ggRelationCloud.setTime(.4)')
            browser_json('window.ggRelationCloud.select(17)')

            def canonical_sample():
                return browser_json('''(() => {
                    const a=window.ggRelationCloud;
                    return Array.from({length:9},(_,c)=>[c*32,c*32+31]).flat()
                        .map(i=>a.inspectGeometry(i));
                })()''')

            def world_sample():
                return browser_json('''[0,31,32,144,287].map(i=>window.ggRelationCloud.observeGeometryComputer(i))''')

            def controls(program, ticks='2', budget=1):
                browser_json('''(() => {
                    document.getElementById('rotor-program').value='''+json.dumps(program)+''';
                    document.getElementById('rotor-ticks').value='''+json.dumps(ticks)+''';
                    document.getElementById('rotor-budget').value='''+json.dumps(str(budget))+''';
                    return true;
                })()''')

            def service_start(budget):
                controls('SHIFT 0 1', ticks='1', budget=budget)
                browser_json('''(() => {
                    const api=window.ggRelationCloud,build=document.getElementById('build');
                    const lock=window.__rotorBuildLock={samples:0,betweenBlockSamples:0,
                        mutations:0,enabledDuringService:0,enabledTransitionsDuringService:0};
                    const sample=()=>{
                        const s=api.status().rotor;
                        if(!s.service.running)return;
                        lock.samples++;
                        if(!s.running&&s.service.blocks>0)lock.betweenBlockSamples++;
                        if(!build.disabled)lock.enabledDuringService++;
                    };
                    const observe=records=>{
                        lock.mutations+=records.length;
                        if(api.status().rotor.service.running)for(let i=0;i<records.length;i++){
                            // Reconstruct every disabled value even when several
                            // changes arrive together in one observer callback.
                            const next=i+1<records.length?records[i+1].oldValue:build.getAttribute('disabled');
                            if(next===null)lock.enabledTransitionsDuringService++;
                        }
                        sample();
                    };
                    const observer=new MutationObserver(observe);
                    observer.observe(build,{attributes:true,attributeFilter:['disabled'],attributeOldValue:true});
                    const timer=setInterval(sample,5);
                    const finish=result=>{
                        observe(observer.takeRecords());observer.disconnect();clearInterval(timer);
                        lock.finalDisabled=build.disabled;window.__rotorService=result;
                    };
                    window.__rotorService={done:false};
                    api.startRotor('cpu').then(value=>finish({done:true,ok:true,value}),
                        e=>finish({done:true,ok:false,error:String(e.message||e)}));
                    lock.startedDisabled=build.disabled;sample();
                    return true;
                })()''')

            def service_done():
                result=wait_for(lambda: browser_json('window.__rotorService')
                                if browser_json('window.__rotorService.done') else None,
                                'Bounded rotor service did not settle', 5)
                lock=browser_json('window.__rotorBuildLock')
                assert lock['startedDisabled'] and lock['samples']>0 and lock['mutations']>0,lock
                assert lock['enabledDuringService']==lock['enabledTransitionsDuringService']==0,lock
                assert lock['finalDisabled'] is False,lock
                assert not browser_json('document.getElementById("build").disabled')
                return result

            before_canonical=canonical_sample()
            before=status()['sharedGeometry']
            activate_tool('dynamics')
            browser_json('''(() => {document.getElementById('rotor-bits').value='auto';
                document.getElementById('rotor-noise').value='0';return true;})()''')
            assert not browser_json('document.getElementById("notice").textContent')
            codebook=browser_json('''(() => {
                document.getElementById('rotor-capture').click();
                return window.ggRelationCloud.status().rotor;
            })()''')
            assert codebook['bound'] and not codebook['running'],codebook
            assert not browser_json('document.getElementById("notice").textContent')
            bits=codebook['bits'];modulus=1<<bits
            assert bits in (4,6,8,10,12,14,16) and codebook['count']==288,codebook
            assert codebook['diagnostics']['minMargin']>=4,codebook['diagnostics']
            assert codebook['phaseRegisterBytes']==288*4,codebook
            after_canonical=canonical_sample()
            import math
            for old,new in zip(before_canonical,after_canonical):
                assert old['index']==new['index'] and old['cloud']==new['cloud'],(old,new)
                p,q=old['point']['position'],new['point']['position']
                assert abs(math.hypot(*p[:2])-math.hypot(*q[:2]))<2e-6,(p,q)
                assert abs(p[2]-q[2])<2e-6 and sum(v*v for v in q)<=1.000001,(p,q)
                assert new['point']['spin']==[0,0,0],new
            encoded=status()['sharedGeometry']
            assert encoded['camera']==before['camera'] and encoded['time']==before['time']==.4,(before,encoded)
            assert status()['selected']==17 and encoded['owner']=='rotor',status()
            activate_tool('dynamics')
            browser_json('''(() => {document.getElementById('rotor-read').click();return true;})()''')
            assert status()['rotor']['lastReceipt']['kind']=='read',status()['rotor']
            assert not browser_json('document.getElementById("notice").textContent')
            first=browser_json('window.ggRelationCloud.readRotor()')
            assert len(first['words'])==288 and first['diagnostics']['minMargin']>=4,first

            # A coordinate intervention must change the answer. The UI text,
            # original capture and any retained GPU phase register are no oracle.
            intervention=browser_json('''(() => {
                const a=window.ggRelationCloud,p=a.inspectGeometry(0).point.position,
                    angle=Math.atan2(p[1],p[0])+2*Math.PI/'''+str(modulus)+''',r=Math.hypot(p[0],p[1]);
                return a.editGeometryPoint(0,{position:[r*Math.cos(angle),r*Math.sin(angle),p[2]]});
            })()''')
            baseline=browser_json('window.ggRelationCloud.readRotor()')['words']
            assert baseline[0]==(first['words'][0]+1)%modulus,(first['words'][0],baseline[0],intervention)
            assert baseline[1:]==first['words'][1:]

            # Independent small Python interpreter: no frontend core is used
            # to derive the expected whole-output result.
            program='SHIFT 0 3\nSHIFT 0 5\nOBSERVE\nADD 0 1 -2\nCSWAP 2 3 4\nSHIFT 5 -7\nOBSERVE'
            controls(program)
            expected=baseline.copy()
            for _ in range(2):
                for j in range(32):
                    expected[j]=(expected[j]+8)%modulus
                    expected[32+j]=(expected[32+j]-2*expected[j])%modulus
                    if expected[64+j]>=modulus//2:
                        expected[96+j],expected[128+j]=expected[128+j],expected[96+j]
                    expected[160+j]=(expected[160+j]-7)%modulus
            frozen_time=status()['sharedGeometry']['time'];frozen_camera=status()['sharedGeometry']['camera']
            ran=browser_async('''(async () => {
                const api=window.ggRelationCloud,build=document.getElementById('build');
                document.getElementById('rotor-cpu').click();
                const during={disabled:build.disabled,busy:api.status().busy};
                while(api.rotorStatus().running)await new Promise(resolve=>setTimeout(resolve,0));
                const done=api.rotorStatus();
                return {...done,buildLock:{during,afterDisabled:build.disabled}};
            })()''')
            assert ran['ok'] and not ran['value']['running'] and ran['value']['lastReceipt']['status']=='PASS',ran
            assert ran['value']['buildLock']=={'during':{'disabled':True,'busy':True},'afterDisabled':False},ran
            assert browser_json('window.ggRelationCloud.readRotor()')['words']==expected
            assert ran['value']['lastReceipt']['stats']['materializedSnapshots']==4,ran
            inverse=browser_async('window.ggRelationCloud.inverseRotor()')
            assert inverse['ok'] and browser_json('window.ggRelationCloud.readRotor()')['words']==baseline,inverse
            assert status()['sharedGeometry']['time']==frozen_time and status()['sharedGeometry']['camera']==frozen_camera
            comparison_revision=status()['sharedGeometry']['revision']
            comparison=browser_async('window.ggRelationCloud.compareRotor()')
            assert comparison['ok'],comparison
            compared=comparison['value']['lastReceipt']
            assert compared['status']=='PASS' and compared['kind']=='comparison',compared
            assert compared['stats']['materializedSnapshots']==4,compared
            assert compared['comparison']['exclusiveGeometrySpeedup'] is False,compared
            assert all(compared['comparison'][key]>=0 for key in ('literalMs','contractedMs','geometricMs')),compared
            assert compared['comparison']['literalStats']['instructionCount']>compared['comparison']['contractedStats']['instructionCount'],compared
            assert status()['sharedGeometry']['revision']==comparison_revision
            assert browser_json('window.ggRelationCloud.readRotor()')['words']==baseline

            controls('SHIFT 0 1',ticks='1000000000000000')
            huge=browser_async('window.ggRelationCloud.runRotor("cpu")')
            assert huge['ok'],huge
            huge_stats=huge['value']['lastReceipt']['stats']
            assert huge_stats['representedTicks']=='1000000000000000',huge_stats
            assert huge_stats['logicalPointUpdates']=='32000000000000000',huge_stats
            assert huge_stats['executedSweeps']<=1 and huge_stats['executedPointUpdates']<=32,huge_stats
            huge_expected=[(word+10**15)%modulus if i<32 else word for i,word in enumerate(baseline)]
            assert browser_json('window.ggRelationCloud.readRotor()')['words']==huge_expected
            restored=browser_async('window.ggRelationCloud.inverseRotor()')
            assert restored['ok'] and browser_json('window.ggRelationCloud.readRotor()')['words']==baseline,restored

            native_receipts=[];cleanup={'status':'IDLE','nativeJobs':0}
            if native:
                controls('SHIFT 0 1',ticks='3')
                for run in range(2):
                    result=browser_async('window.ggRelationCloud.runRotor("gpu")',seconds=70)
                    assert result['ok'],result
                    receipt=result['value']['lastReceipt']
                    assert receipt['status']=='PASS' and receipt['stateUploadCount']==(1 if run==0 else 0),receipt
                    assert receipt['stateReused'] is bool(run),receipt
                    gpu_expected=[(word+3*(run+1))%modulus if i<32 else word for i,word in enumerate(baseline)]
                    assert browser_json('window.ggRelationCloud.readRotor()')['words']==gpu_expected
                native_receipts=[r for r in host.gpu_receipts if r['schema']=='gg.cloud-gpu.rotor-result.v1']
                assert len(native_receipts)==2 and len(host.gpu_requests)==2,(native_receipts,host.gpu_requests)
                assert [r['resume'] for r in host.gpu_requests]==[False,True],host.gpu_requests
                assert [r['stateUploadCount'] for r in native_receipts]==[1,0],native_receipts
                assert all(r['backendVerified'] and r['backendMismatches']==0
                           and r['adapter']['fallback'] is False and r['rotorStateRetained']
                           and r['temporaryBuffersReleased'] and not r['deviceReleased']
                           and r['rotorResidentStateBytes']==288*4 for r in native_receipts),native_receipts
                released=browser_async('window.ggRelationCloud.releaseRotor()',seconds=20)
                assert released['ok'] and not released['value']['gpuResidentExpected'],released
                cleanup=wait_for(lambda:(value if value['status']=='IDLE'
                    and value.get('controller_scratch_cleaned') and value.get('rotorResidentStateBytes',0)==0 else None)
                    if (value:=host.gpu_session.request('resident')) else None,
                    'Native rotor state and owned scratch did not release',20)

            # Rejected publication must not partially replace coordinates,
            # codebook, revision or camera.
            stable_world=world_sample();stable=status()['sharedGeometry'];stable_bits=status()['rotor']['bits']
            browser_json('''(() => {document.getElementById('rotor-bits').value='16';
                document.getElementById('rotor-noise').value='0.001';return true;})()''')
            rejected=browser_async('window.ggRelationCloud.captureRotor()')
            assert not rejected['ok'] and 'MARGIN_UNSAFE' in rejected['error'],rejected
            assert status()['sharedGeometry']==stable and world_sample()==stable_world
            assert status()['rotor']['bits']==stable_bits and status()['rotor']['noise']==0,status()['rotor']
            browser_json('''(() => {document.getElementById('rotor-bits').value='auto';
                document.getElementById('rotor-noise').value='0';return true;})()''')
            for tool in ('point','data','merkle','ai','matrix','dynamics'):
                activate_tool(tool)
                assert status()['sharedGeometry']==stable,(tool,status()['sharedGeometry'],stable)
                assert world_sample()==stable_world,tool
            assert browser_json('document.querySelectorAll("canvas").length')==1

            # Public legacy calls still select the coupled implementation.
            legacy=browser_json('window.ggRelationCloud.resetDynamics()')
            assert status()['dynamicsKind']=='coupled' and legacy['completedTicks']==0,legacy
            legacy_step=browser_async('window.ggRelationCloud.stepDynamics()')
            assert legacy_step['ok'] and legacy_step['value']['completedTicks']==1,legacy_step
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:32,layout:"central",distribution:"volume"})')
            browser_json('window.ggRelationCloud.captureRotor()')
            assert status()['dynamicsKind']=='rotor'

            for bad_budget in (-1,61):
                controls('SHIFT 0 1',ticks='1',budget=bad_budget)
                invalid=browser_async('window.ggRelationCloud.startRotor("cpu")')
                assert not invalid['ok'] and invalid['error']=='ROTOR_SERVICE_BUDGET_INVALID',invalid
                assert not status()['rotor']['service']['running'] and not status()['geometryComputer']['clock']['running']
            service_start(1)
            budgeted=service_done()
            assert budgeted['ok'],budgeted
            budget_status=status()['rotor']['service']
            assert 2<=budget_status['blocks']<=128 and not budget_status['running'],budget_status
            assert 900<=budget_status['elapsedMs']<3000 and not status()['geometryComputer']['clock']['running'],budget_status
            budget_build_lock=browser_json('window.__rotorBuildLock')
            assert budget_build_lock['betweenBlockSamples']>0,budget_build_lock

            service_start(3)
            wait_for(lambda: (s if s['service']['blocks']>=1 and s['service']['running'] and not s['running'] else None)
                     if (s:=status()['rotor']) else None,'Rotor did not yield before pause click',3)
            notice_before_pause=browser_json('document.getElementById("notice").textContent')
            browser_json('''(() => {document.getElementById('rotor-pause').click();return true;})()''')
            paused=service_done()
            assert paused['ok'] and paused['value']['service']['stopReason']=='PAUSAD',paused
            assert not paused['value']['service']['running'] and not status()['geometryComputer']['clock']['running'],paused
            assert browser_json('document.getElementById("notice").textContent')==notice_before_pause

            service_start(3)
            wait_for(lambda: (s if s['service']['blocks']>=1 and s['service']['running'] and not s['running'] else None)
                     if (s:=status()['rotor']) else None,'Rotor did not yield between CPU service blocks',3)
            cancelled=browser_async('window.ggRelationCloud.cancelRotor()')
            assert cancelled['ok'],cancelled
            service_done()
            cancelled_state=status();QTest.qWait(120)
            assert not cancelled_state['rotor']['service']['running'] and not cancelled_state['geometryComputer']['clock']['running']
            assert status()['sharedGeometry']['revision']==cancelled_state['sharedGeometry']['revision']
            assert status()['rotor']['service']['blocks']==cancelled_state['rotor']['service']['blocks']

            service_start(3)
            wait_for(lambda: status()['rotor']['service']['blocks']>=1,'Hidden test did not complete a rotor block',3)
            root.setProperty('paneLive',False)
            wait_for(lambda: not status()['active'] and not status()['rotor']['service']['running'],
                     'Hidden rotor service did not cancel',3)
            service_done();hidden=status();QTest.qWait(150)
            assert status()['sharedGeometry']==hidden['sharedGeometry'] and status()['frames']==hidden['frames']
            assert not status()['geometryComputer']['clock']['running'] and not status()['busy']
            root.setProperty('paneLive',True)
            wait_for(lambda: status()['active'],'Rotor UI did not return after hidden cancellation')
            assert status()['rotor']['service']['blocks']==hidden['rotor']['service']['blocks']
            if not native:
                assert not host.gpu_requests,host.gpu_requests
            assert not warnings,warnings
            print('GG_CLOUD_ROTOR:'+json.dumps(dict(status='PASS',scenario=scenario,count=288,bits=bits,
                minMargin=codebook['diagnostics']['minMargin'],actualCoordinateIntervention=True,
                fullOutputPythonOracle=True,inverseRestored=True,threeCpuPathsAndObservations=True,
                hugeShift=huge_stats,atomicRejectedPublication=True,canonicalRadiusHeightPosePreserved=True,
                sameGeometryAcrossTabs=True,legacyDynamicsApiCompatible=True,budgetService=budget_status,
                singleJobBuildLock=True,serviceBuildLock=budget_build_lock,buildReenabledAfterStop=True,
                serviceCancelBetweenBlocks=True,hiddenCancelsWithoutLateWrite=True,
                nativeGpu=native,nativeReceipts=native_receipts,cleanup=cleanup,
                scope='One shared rendered geometry. Represented ticks are distinct from executed work; no energy or geometry-exclusive speed claim.')),flush=True)
            print('PASS '+scenario,flush=True)
            return

        if scenario == 'geometry-refresh':
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:32,layout:"central",distribution:"volume"})')
            activate_tool('matrix')
            rows=[]
            for target_hz in (30,60):
                browser_json('window.ggRelationCloud.setTargetHz('+str(target_hz)+')')
                browser_json('document.getElementById("matrix-budget").value="1"')
                started=browser_async('window.ggRelationCloud.startMatrixComputer("cpu")');assert started['ok'],started
                wait_for(lambda:not status()['matrix']['computer']['running'] and not status()['busy'],
                         'Finite refresh-limit probe did not stop',8)
                clock=status()['geometryComputer']['clock']
                assert 1<=clock['renderedFrames']<=target_hz+5,clock
                assert abs(clock['elapsedMs']-1000)<1e-6,clock
                assert status()['matrix']['computer']['batches']>=1
                rows.append(dict(targetHz=target_hz,motionFrames=clock['renderedFrames'],elapsedMs=clock['elapsedMs']))
            assert not host.gpu_requests
            print('GG_CLOUD_GEOMETRY_MOTION:'+json.dumps(dict(status='PASS',scope='Qtsoftware CPU work; target is an upper bound',rows=rows)),flush=True)
            assert not warnings,warnings
            print('PASS geometry-refresh',flush=True)
            return

        if scenario == 'geometry-motion':
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:32,layout:"central",distribution:"volume"})')
            activate_tool('matrix')
            browser_json('window.ggRelationCloud.editGeometryCloud(0,{position:[2,0,0],orientation:[0,0,0],spin:[0,0,0],orbit:[0,0,0]})')
            browser_json('window.ggRelationCloud.editGeometryPoint(0,{position:[0.5,0,0],spin:[0,0,1]})')
            browser_json('''(() => {
                document.getElementById('matrix-budget').value='2';
                document.getElementById('matrix-clock-mode').value='realtime';
                document.getElementById('matrix-tempo').value='1';
                window.ggRelationCloud.setPlaying(true);
                return window.ggRelationCloud.startMatrixComputer('gpu');
            })()''')
            wait_for(lambda: len(host.gpu_requests)==1 and status()['busy'],
                     'Delayed matrix fixture was not admitted',5)
            assert not status()['playing'], 'A finite owned clock must stop free play'
            first = browser_json('window.ggRelationCloud.observeGeometryComputer(0)')
            frames_before = status()['geometryComputer']['clock']['renderedFrames']
            assert status()['matrix']['computer']['batches']==0
            QTest.qWait(120)
            second = browser_json('window.ggRelationCloud.observeGeometryComputer(0)')
            frames_after = status()['geometryComputer']['clock']['renderedFrames']
            assert second['time']-first['time']>=.04,(first,second)
            assert frames_after-frames_before>=2,(frames_before,frames_after)
            assert len(host.gpu_requests)==1 and status()['matrix']['computer']['batches']==0
            import math
            expected=[2+.5*math.cos(second['time']),.5*math.sin(second['time']),0]
            assert max(abs(a-b) for a,b in zip(second['position'],expected))<2e-6,(second,expected)
            # Stop the real motion immediately while its captured matrix job
            # still awaits transport completion, then accept that historical
            # result without resampling or uploading another matrix job.
            browser_json('''(() => {
                window.__geometryPause=window.ggRelationCloud.pauseMatrixComputer();return true;
            })()''')
            frozen = browser_json('window.ggRelationCloud.observeGeometryComputer(0)')
            QTest.qWait(120)
            assert browser_json('window.ggRelationCloud.observeGeometryComputer(0)')==frozen
            paused=browser_async('window.__geometryPause');assert paused['ok'],paused
            final=status();assert final['matrix']['computer']['batches']==1,final['matrix']
            assert final['matrix']['lastReceipt']['stamp']<frozen['time'],final['matrix']
            assert len(host.gpu_requests)==1
            QTest.qWait(80)
            assert browser_json('window.ggRelationCloud.observeGeometryComputer(0)')==frozen
            samples=final['geometryComputer']['clock']['samples']
            browser_json('window.ggRelationCloud.setActive(false)');QTest.qWait(100)
            browser_json('window.ggRelationCloud.setActive(true)')
            assert status()['geometryComputer']['clock']['samples']==samples
            assert status()['geometryComputer']['time']==frozen['time']
            summary=dict(status='PASS',scope='Qtsoftware renderer and deliberately450ms delayed protocol fixture; noGPUperformanceclaim',
                targetHz=final['targetHz'],motionFramesWhileOnePending=frames_after-frames_before,
                geometryTimeChange=second['time']-first['time'],pointMatchesAnalyticMotion=True,
                gpuJobs=1,verifiedMatrixJobs=1,capturedTime=final['matrix']['lastReceipt']['stamp'],
                pausedTime=frozen['time'],freezeAndHiddenChecks=True)
            print('GG_CLOUD_GEOMETRY_MOTION:'+json.dumps(summary),flush=True)
            assert not warnings,warnings
            print('PASS geometry-motion',flush=True)
            return

        if scenario in ('geometry', 'geometry-real'):
            native = scenario == 'geometry-real'
            points = 256 if native else 32
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:'+str(points)+',layout:"central",distribution:"volume"})')
            payload = 'Geo payload'
            browser_json('window.ggRelationCloud.writeData('+json.dumps(payload)+',"utf8",0)')
            packed = browser_async('window.ggRelationCloud.pack()');assert packed['ok'],packed
            root_before = status()['root']
            activate_tool('matrix')
            assert status()['geometryComputer']['active'],status()['geometryComputer']
            assert browser_json('document.getElementById("matrix-mode").value') == 'geometry32'
            assert not browser_json('document.getElementById("play").disabled'), 'Shared motion is available in every inspector'
            browser_json('window.ggRelationCloud.editGeometryCloud(0,{spin:[0,0,0],orbit:[0,0,0]})')
            browser_json('window.ggRelationCloud.editGeometryPoint(0,{position:[0.3,0.4,0.2],spin:[0,0,0]})')
            still = browser_json('window.ggRelationCloud.observeGeometryComputer(0)')
            first = browser_json('window.ggRelationCloud.queryMatrix(0,0)')
            browser_json('window.ggRelationCloud.editGeometryPoint(0,{spin:[0.6,0.4,-0.2]})')
            moving = browser_json('window.ggRelationCloud.observeGeometryComputer(0)')
            second = browser_json('window.ggRelationCloud.queryMatrix(0,0)')
            assert still['position'] == moving['position'],(still,moving)
            assert abs(second['value']-first['value']) > 1e-8,(first,second)
            # A local volume edit and an independent cloud pose both reach
            # the same world-coordinate buffers used for rendering.
            browser_json('window.ggRelationCloud.editGeometryPoint(0,{position:[0.1,0.2,0.3]})')
            browser_json('window.ggRelationCloud.editGeometryCloud(0,{position:[2.4,-1.7,-2.1],orientation:[20,-35,15]})')
            pose = browser_json('window.ggRelationCloud.observeGeometryComputer(0)')
            local = [.1,.2,.3]
            expected = [pose['center'][a]+sum(pose['frame'][col*3+a]*local[col] for col in range(3)) for a in range(3)]
            assert all(abs(a-b)<2e-6 for a,b in zip(pose['position'],expected)),(pose,expected)
            bad = browser_async('window.ggRelationCloud.editGeometryPoint(0,{position:[1,1,1]})')
            assert not bad['ok'] and 'GEOMETRY_' in bad['error'],bad
            assert browser_json('window.ggRelationCloud.observeGeometryComputer(0)')['position'] == pose['position']
            method = 'runMatrixGpu' if native else 'runMatrixCpu'
            calculated = browser_async('window.ggRelationCloud.'+method+'()',seconds=70 if native else 10)
            assert calculated['ok'],calculated
            matrix = status()['matrix'];assert matrix['summary']['rankUpperBound'] == 32,matrix
            assert matrix['lastReceipt']['status'] == 'PASS' and matrix['count'] == points*9,matrix
            assert status()['root'] == root_before
            dense = browser_async('window.ggRelationCloud.compareMatrixDense()');assert dense['ok'],dense
            step = browser_async('window.ggRelationCloud.stepMatrixComputer("cpu",1/60)');assert step['ok'],step
            after_step = browser_json('window.ggRelationCloud.observeGeometryComputer(0)')
            assert after_step['time'] > pose['time'] and after_step['position'] != pose['position'],after_step
            browser_json('document.getElementById("matrix-budget").value="'+('5' if native else '1')+'"')
            started = browser_async('window.ggRelationCloud.startMatrixComputer("'+('gpu' if native else 'cpu')+'")');assert started['ok'],started
            wait_for(lambda: status()['matrix']['computer']['batches']>=2,'Continuous geometric operator did not execute two batches',10)
            paused = browser_async('window.ggRelationCloud.pauseMatrixComputer()');assert paused['ok'],paused
            stopped = status()['matrix']['computer'];assert not stopped['running'],stopped
            QTest.qWait(120)
            assert status()['matrix']['computer']['batches'] == stopped['batches']
            geometry_time = status()['geometryComputer']['time']
            motion_clock = status()['geometryComputer']['clock']
            if native:
                assert motion_clock['renderedFrames']>stopped['batches'],(motion_clock,stopped)
            assert status()['root'] == root_before
            read = browser_async('window.ggRelationCloud.readData({cloud:0,noise:0,time:0})');assert read['ok'],read
            assert read['value']['status']=='ERROR','The edited geometry is the data geometry too'
            assert status()['root'] == root_before
            activate_tool('matrix')
            assert status()['geometryComputer']['time'] == geometry_time
            assert browser_json('document.querySelectorAll("canvas").length') == 1
            view.resize(960,600);QTest.qWait(120)
            assert browser_json('document.documentElement.scrollWidth<=innerWidth+1')
            jobs=len(host.gpu_requests)
            assert jobs>=3 if native else jobs==0,host.gpu_requests
            geometric_point = browser_json('window.ggRelationCloud.inspectGeometry(0)')
            activate_tool('point')
            browser_json('window.ggRelationCloud.setMotion(0,{spin:[0.1,0.2,0.3]})')
            activate_tool('matrix')
            assert status()['geometryComputer']['time'] == geometry_time
            edited_motion=browser_json('window.ggRelationCloud.inspectGeometry(0)')
            assert edited_motion['point']==geometric_point['point']
            assert all(abs(a-b)<1e-6 for a,b in zip(edited_motion['cloud']['spin'],[.1,.2,.3])),edited_motion
            imported = browser_async('''(async()=>{
                const M=await import(new URL('RelationCloudMath.js',document.baseURI).href),
                    K=await import(new URL('RelationCloudMerkle.js',document.baseURI).href);
                const model=M.createModel({clouds:2,pointsPerCloud:8,distribution:'volume'});
                model.radii.fill(2);model.centers.set([10000,5000,-3000,-10000,-5000,3000]);
                const bundle=await K.packModel(model);
                await window.ggRelationCloud.restore(bundle);
                return {root:bundle.root,scale:window.ggRelationCloud.status().geometryComputer.normalizationScale};
            })()''')
            assert imported['ok'] and 0<imported['value']['scale']<1,imported
            assert status()['root'] == imported['value']['root']
            assert status()['viewBounds']['radius']<20,status()['viewBounds']
            browser_json('window.ggRelationCloud.setMatrixMode("world3")')
            assert status()['viewBounds']['radius']<20,status()['viewBounds']
            browser_json('window.ggRelationCloud.setMatrixMode("geometry32")')
            assert status()['viewBounds']['radius']<20,status()['viewBounds']
            assert status()['root'] == imported['value']['root']
            summary=dict(status='PASS',nativeGpu=native,count=points*9,channels=32,
                samePositionDifferentMotionValues=[first['value'],second['value']],
                renderedPointMatchesPose=True,invalidVolumeRejected=True,matrix=matrix,
                continuous=stopped,motionClock=motion_clock,geometryTime=geometry_time,payloadAndRootPreserved=True,
                explicitLegacyEditPreservesGeometry=True,
                largeLegacyArchiveNormalizedAsLabelledCopy=imported['value'],
                gpuJobs=jobs,dense=dense['value'])
            print('GG_CLOUD_GEOMETRY:'+json.dumps(summary),flush=True)
            assert not warnings,warnings
            print('PASS '+scenario,flush=True)
            return

        if scenario in ('matrix', 'matrix-real'):
            native = scenario == 'matrix-real'
            activate_tool('matrix')
            browser_json('window.ggRelationCloud.setMatrixMode("world3")')
            assert status()['dashboard']['activeTool'] == 'matrix'
            assert not host.gpu_requests
            captured = browser_json('window.ggRelationCloud.captureMatrix()')
            assert captured is not None
            before_model = browser_json('window.ggRelationCloud.inspect(0)')
            before_root = browser_async('window.ggRelationCloud.pack()')
            assert before_root['ok'], before_root
            packed_root = status()['root']
            activate_tool('matrix')
            # Query an inter-cloud connection and compare to independently
            # observed scene coordinates, including the reference origin.
            observed = browser_json('''(() => {
                const api=window.ggRelationCloud;
                api.select(0);const a=api.observeState();
                api.select(256);const b=api.observeState();
                const c=a.centers.slice(24,27);
                const p=a.selectedPosition.map((x,i)=>Math.fround(x-c[i]));
                const q=b.selectedPosition.map((x,i)=>Math.fround(x-c[i]));
                return p.reduce((sum,x,i)=>sum+x*q[i],0);
            })()''')
            query = browser_json('window.ggRelationCloud.queryMatrix(0,256)')
            assert query is not None
            assert abs(query['value']-observed) <= 1e-10*max(1,abs(observed)), (query,observed)
            cell_label = browser_json('document.getElementById("matrix-cell").textContent')
            assert '256' in cell_label, cell_label
            method = 'runMatrixGpu' if native else 'runMatrixCpu'
            executed = browser_async('window.ggRelationCloud.' + method + '()', seconds=60 if native else 10)
            assert executed['ok'], executed
            result = status()['matrix']
            assert not result['running'], result
            assert result['count'] == 2304 and result['summary']['derivedEntries'] == 5308416, result
            assert result['summary']['rankUpperBound'] == 3, result
            assert result['lastReceipt']['status'] == 'PASS', result
            assert status()['root'] == packed_root
            assert browser_json('window.ggRelationCloud.inspect(0)') == before_model
            assert not host.gpu_requests if not native else len(host.gpu_requests) == 1
            compared = browser_async('window.ggRelationCloud.compareMatrixDense()')
            assert compared['ok'], compared
            assert status()['root'] == packed_root
            # The operator adds no canvas, nested page scroll or idle jobs.
            for width, height in ((960,600), (800,460)):
                view.resize(width,height);QTest.qWait(120)
                assert browser_json('''(() => {
                    const scene=document.getElementById('scene').getBoundingClientRect();
                    const tabs=document.querySelector('.tool-tabs');
                    return scene.width>200 && scene.height>90
                        && tabs.scrollWidth<=tabs.clientWidth+1
                        && document.documentElement.scrollWidth<=innerWidth+1;
                })()''')
            starts = len(host.gpu_requests)
            activate_tool('data');QTest.qWait(100)
            assert len(host.gpu_requests) == starts
            assert status()['root'] == packed_root
            summary = dict(status='PASS',scope='Qt-rendered operator integration',
                nativeGpu=native,observedCell=observed,query=query,matrix=result,
                dense=compared['value'],gpuJobs=starts,payloadPreserved=True,
                continuousIdleWork=False)
            print('GG_CLOUD_MATRIX:'+json.dumps(summary),flush=True)
            assert not warnings,warnings
            print('PASS '+scenario,flush=True)
            return

        if scenario == 'shared':
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:256,layout:"central",distribution:"volume"})')
            browser_json('window.ggRelationCloud.writeData("Gemensamt minne","utf8",0)')
            read=browser_json('window.ggRelationCloud.readData({cloud:0,time:1.25,noise:0})')
            assert read['status']=='PASS' and read['text']=='Gemensamt minne',read
            browser_json('window.ggRelationCloud.setTime(.4)')
            value=browser_async('window.ggRelationCloud.configureLanguage({curriculum:"text",hidden:16})')
            assert value['ok'],value
            original=browser_json('window.ggRelationCloud.languageModel()')
            assert original['schema']=='gg.cloud-language.model.v2' and original['scene']['time']==.4
            observed=browser_json('window.ggRelationCloud.observeLanguage()')
            assert len(set(observed['pointIds']))==16
            assert len({i//256 for i in observed['pointIds']})==9
            for i,point_id in enumerate(observed['pointIds']):
                world=browser_json('window.ggRelationCloud.observeGeometryComputer('+str(point_id)+')')
                assert observed['worldPositions'][i*3:i*3+3]==world['position'],(i,world)
                assert all(abs(original['positions'][i*3+j]-world['position'][j]/16)<1e-7 for j in range(3))
            initial_shared=status()['sharedGeometry']
            for tool in ('point','matrix','data','ai'):
                activate_tool(tool)
                after=status()['sharedGeometry']
                assert after['time']==initial_shared['time'] and after['camera']==initial_shared['camera'],(tool,after)
                assert browser_json('window.ggRelationCloud.observeGeometryComputer(0).position')==browser_json('window.ggRelationCloud.observeState().selectedPosition')
            assert browser_json('window.ggRelationCloud.languageModel()')==original
            # A local edit is a numerical intervention in both consumers, not
            # a different camera or an independently scattered neural picture.
            coupled=browser_async('''(async()=>{
                const a=window.ggRelationCloud,L=await import(new URL('RelationCloudLanguage.js',document.baseURI));
                function typed(m){for(const k of L.ARRAY_FIELDS)m[k]=Float32Array.from(m[k]);
                    for(const k of ['localPositions','pointSpin','centers','frames','orientations','cloudSpin','cloudOrbit'])m.scene.geometry[k]=Float32Array.from(m.scene.geometry[k]);return m;}
                const before=a.languageModel(),beforeLogits=L.forward(typed(structuredClone(before)),'solen').logits;
                const id=a.observeLanguage().pointIds[0];a.captureMatrix();const first=a.queryMatrix(id,id).value;
                const current=a.inspectGeometry(id),p=current.point.position.map(x=>x*.7);p[0]+=.05;
                a.editGeometryPoint(id,{position:p});a.captureMatrix();const second=a.queryMatrix(id,id).value;
                await a.generateLanguage({prompt:'solen',length:1,temperature:0,budgetSeconds:5});
                const after=a.languageModel(),afterLogits=L.forward(typed(structuredClone(after)),'solen').logits;
                const learned=['input','hiddenBias','output','outputBias','generator'];
                return {matrixChanged:first!==second,logitsChanged:afterLogits.some((x,i)=>Math.abs(x-beforeLogits[i])>1e-8),
                    preserved:learned.every(k=>JSON.stringify(before[k])===JSON.stringify(after[k]))&&before.steps===after.steps&&before.rng===after.rng,
                    pointId:a.inspectLanguage(0).pointId,selected:a.status().selected,id};
            })()''')
            assert coupled['ok'],coupled
            assert all(coupled['value'][key] for key in ('matrixChanged','logitsChanged','preserved')),coupled
            assert coupled['value']['selected']==coupled['value']['pointId']==coupled['value']['id'],coupled
            saved=browser_async('window.ggRelationCloud.saveLanguage("Gemensam geometri")')
            assert saved['ok'] and saved['value']['bytes']<1048576,saved
            saved_model=browser_json('window.ggRelationCloud.languageModel()')
            saved_point=browser_json('window.ggRelationCloud.observeGeometryComputer(0).position')
            browser_json('window.ggRelationCloud.setTime(1.7)')
            loaded=browser_async('window.ggRelationCloud.loadLanguage('+json.dumps(saved['value']['id'])+')')
            assert loaded['ok'] and browser_json('window.ggRelationCloud.languageModel()')==saved_model,loaded
            assert status()['sharedGeometry']['time']==.4
            assert browser_json('window.ggRelationCloud.observeGeometryComputer(0).position')==saved_point
            browser_json('window.ggRelationCloud.readData({cloud:0,time:.4,noise:0})')
            assert browser_json('window.ggRelationCloud.observeGeometryComputer(0).position')==saved_point,'Reading data cannot re-encode a loaded scene'
            # Same-size saved installations can still have another codebook.
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:256,phaseBits:12,layout:"grid",distribution:"volume"})')
            configured=browser_async('window.ggRelationCloud.configureLanguage({curriculum:"text",hidden:16})')
            assert configured['ok'],configured
            codebook_save=browser_async('window.ggRelationCloud.saveLanguage("Gemensam kodbok")')
            assert codebook_save['ok'],codebook_save
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:256,phaseBits:6,layout:"central",distribution:"volume"})')
            loaded=browser_async('window.ggRelationCloud.loadLanguage('+json.dumps(codebook_save['value']['id'])+')')
            assert loaded['ok'],loaded
            assert status()['motion']['centerCloud']==0
            blocked=browser_json('''(()=>{try{window.ggRelationCloud.setMotion(0,{orbit:[.1,0,0]});return false;}catch{return true;}})()''')
            assert blocked,'Restored center must reject orbit before mutation'
            browser_json('window.ggRelationCloud.setMotion(8,{orbit:[.1,0,0]})')
            browser_json('window.ggRelationCloud.writeData("Samma kodbok","utf8",0)')
            read=browser_json('window.ggRelationCloud.readData({cloud:0,time:.4,noise:0})')
            assert read['status']=='PASS' and read['text']=='Samma kodbok',read
            browser_json('window.ggRelationCloud.setTime(.4)')
            browser_json('window.ggRelationCloud.setPlaying(true)')
            QTest.qWait(120)
            activate_tool('matrix')
            first_time=status()['sharedGeometry']['time']
            activate_tool('point')
            assert status()['sharedGeometry']['time']>=first_time> .4
            browser_json('window.ggRelationCloud.setPlaying(false)')
            assert not warnings,warnings
            print('PASS shared',flush=True)
            return

        if scenario == 'language-service':
            assert not host.gpu_requests, host.gpu_requests
            configured=browser_async('window.ggRelationCloud.configureLanguage({exerciseCorpus:true,hidden:16})')
            assert configured['ok'] and configured['value']['hidden']==16,configured
            assert browser_json('document.getElementById("lang-service-budget").value')=='60'
            assert browser_json('document.getElementById("lang-service-start").textContent').strip()
            before_model=browser_json('window.ggRelationCloud.languageModel()')
            before=browser_async('window.ggRelationCloud.evaluateLanguage({budgetSeconds:5})')
            assert before['ok'] and before['value']['status']=='PASS',before
            trained=browser_async('window.ggRelationCloud.startLanguageService({budgetSeconds:20,maxPasses:4,updates:100,add:16})',seconds=25)
            assert trained['ok'],trained
            service=trained['value']['service']
            assert not service['running'] and service['passes']>=1,service
            assert service['acceptedPasses']>=1 and service['checkpoints']==service['acceptedPasses']<=4,service
            assert service['validationDelta']>0 and service['cpuMs']>0,service
            assert service['stopReason'] in ('PASS_LIMIT','NO_VALIDATION_GAIN','BUDGET'),service
            assert trained['value']['steps']>before_model['steps'] and trained['value']['fileBytes']<1048576,trained
            held_model=browser_json('window.ggRelationCloud.languageModel()')
            observed=browser_json('window.ggRelationCloud.observeLanguage()')
            assert observed['positions']==held_model['positions']
            assert len(observed['activations'])==held_model['hidden']
            tested=browser_async('window.ggRelationCloud.evaluateLanguage({budgetSeconds:5})')
            assert tested['ok'] and tested['value']['status']=='PASS',tested
            assert browser_json('window.ggRelationCloud.languageModel()')==held_model
            model_root=host.store.root.with_name(host.store.root.name+'-models')
            files=list(model_root.glob('*.ggmodel'))
            assert len(files)==service['checkpoints']
            checkpoint=trained['value']['modelFile']
            assert (model_root/(checkpoint['id']+'.ggmodel')).stat().st_size==checkpoint['bytes']
            assert checkpoint['matchesModel'] and checkpoint['bytes']<1048576,checkpoint
            # A request to pause lets the admitted pass finish; it cannot switch
            # tools, rebuild the model or discard the last verified checkpoint.
            paused=browser_async('''(async()=>{
                const a=window.ggRelationCloud;
                const job=a.startLanguageService({budgetSeconds:15,maxPasses:4,updates:20,add:16});
                const pause=a.pauseLanguageService();
                return {pause,result:await job,tool:a.status().tool};
            })()''',seconds=20)
            assert paused['ok'],paused
            pause=paused['value']
            assert pause['pause']['service']['pauseRequested'],pause
            assert pause['result']['service']['stopReason']=='PAUSED',pause
            assert pause['result']['service']['passes']==1,pause
            assert not pause['result']['running']
            held_model=browser_json('window.ggRelationCloud.languageModel()')
            checkpoint=pause['result']['modelFile']
            # Actual page destruction removes all JS RAM. The native compact
            # checkpoint must restore every parameter, RNG and training step.
            root.setProperty('experiment','relations')
            wait_for(lambda:item('gameEngineCloudLab') is None,'Service page did not unload')
            root.setProperty('experiment','cloud')
            cloud=wait_for(lambda:item('gameEngineCloudLab'),'Service page did not recreate')
            wait_for(lambda:cloud.property('ready'),'Service page failed to boot again')
            wait_model_lookup()
            configured=browser_async('window.ggRelationCloud.configureLanguage({exerciseCorpus:true,hidden:8})')
            assert configured['ok'],configured
            loaded=browser_async('window.ggRelationCloud.loadLanguage('+json.dumps(checkpoint['id'])+')')
            assert loaded['ok'] and browser_json('window.ggRelationCloud.languageModel()')==held_model,loaded
            previous_observed=browser_json('window.ggRelationCloud.observeLanguage()')
            hidden=browser_async('''(async()=>{
                const a=window.ggRelationCloud;
                const job=a.startLanguageService({budgetSeconds:15,maxPasses:4,updates:200,add:16});
                a.setActive(false);const sceneHidden=!a.status().language.scene.visible;
                const result=await job;a.setActive(true);
                const observed=a.observeLanguage();
                return {result,sceneHidden,observed,geometry:observed.pointIds.slice(0,4)
                    .map(id=>a.observeGeometryComputer(id).position)};
            })()''',seconds=20)
            assert hidden['ok'],hidden
            assert hidden['value']['sceneHidden'] and hidden['value']['result']['status']=='CANCELLED',hidden
            assert browser_json('window.ggRelationCloud.languageModel()')==held_model
            restored=hidden['value']['observed']
            for key in ('positions','pointIds','captureTime'):
                assert restored[key]==previous_observed[key],key
            assert len(restored['activations'])==len(previous_observed['activations'])
            assert max(abs(a-b) for a,b in zip(restored['activations'],previous_observed['activations']))<1e-4
            # The newly admitted carrier may move before immediate hide. Its
            # pose then freezes; decoded activations and saved training frame
            # remain intact while world coordinates follow the same geometry.
            assert restored['currentTime']>=previous_observed['currentTime']
            assert not status()['geometryComputer']['clock']['running']
            for point,position in enumerate(hidden['value']['geometry']):
                assert position==restored['worldPositions'][point*3:point*3+3]
            assert not host.gpu_requests and not warnings,(host.gpu_requests,warnings)
            print('GG_CLOUD_LANGUAGE_SERVICE:'+json.dumps(dict(status='PASS',service=service,
                hiddenBefore=16,hiddenAfter=held_model['hidden'],steps=held_model['steps'],
                testLossBefore=before['value']['loss'],testLossAfter=tested['value']['loss'],
                checkpointBytes=checkpoint['bytes'],checkpointModelBytes=checkpoint['modelBytes'],
                admittedPassPause=True,binaryReloadAfterPageDestruction=True,hiddenCancelsCandidate=True,
                actualWorldReadback=True,nativeGpuJobs=0,mainRestarted=False,
                scope='CPU fixed-context character learner; file size excludes runtime, text, views and working arrays.')),flush=True)
            print('PASS language-service',flush=True)
            return

        if scenario == 'language':
            assert not host.gpu_requests,host.gpu_requests
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:32,layout:"central",distribution:"volume"})')
            payload='Language data'
            browser_json('window.ggRelationCloud.writeData('+json.dumps(payload)+',"utf8",0)')
            packed=browser_async('window.ggRelationCloud.pack()');assert packed['ok'],packed
            original_root,original_bytes=packed['value']['root'],status()['bytes']
            activate_tool('merkle')
            retained_data=browser_async('window.ggRelationCloud.saveLocal()')
            assert retained_data['ok'] and retained_data['value']['root']==original_root,retained_data
            configured=browser_async('window.ggRelationCloud.configureLanguage({curriculum:"text",hidden:16,context:4,seed:20261204})')
            assert configured['ok'],configured
            assert status()['aiKind']=='language',status()['aiKind']
            assert not browser_json('document.getElementById("ai-language-controls").hidden')
            assert browser_json('document.getElementById("ai-scalable-controls").hidden')
            before_model=browser_json('window.ggRelationCloud.languageModel()')
            assert before_model['hidden']==16 and before_model['context']==4,before_model['hidden']
            assert before_model['steps']==0
            before_observed=browser_json('window.ggRelationCloud.observeLanguage()')
            def observed_language():
                current=browser_json('window.ggRelationCloud.languageModel()')
                observed=browser_json('window.ggRelationCloud.observeLanguage()')
                scene=status()['language']['scene']
                assert observed['positions']==current['positions'],'View positions differ from trained geometry'
                assert len(observed['positions'])==current['hidden']*3
                assert len(observed['activations'])==current['hidden']
                assert all(isinstance(v,(float,int)) and -1.00001<=v<=1.00001 for v in observed['activations'])
                selected=browser_json('window.ggRelationCloud.inspectLanguage(0)')
                assert selected['position']==observed['positions'][:3],selected
                assert abs(selected['activation']-observed['activations'][0])<1e-6,selected
                assert scene['visible'] and scene['hidden']==current['hidden'],scene
                assert scene['context']==current['context'] and scene['vocabulary']==len(current['vocab']),scene
                assert 0<scene['edgeCount']<=scene['edgeLimit']==64,scene
                assert current['context']==before_model['context'] and current['vocab']==before_model['vocab']
                return observed
            observed_language()
            # A partially trained preview is not the retained checkpoint. A
            # deactivate/cancel/resume cycle must restore actual old markers.
            cancelled_preview=browser_async('''(async()=>{
                const a=window.ggRelationCloud,before=a.observeLanguage().activations;
                const job=a.trainLanguage({updates:2000,learningRate:.35,budgetSeconds:20,autoGrow:false});
                let changed=false;
                for(let i=0;i<200&&a.languageStatus().running;i++){
                    await new Promise(r=>setTimeout(r,0));
                    changed=JSON.stringify(a.observeLanguage().activations)!==JSON.stringify(before);
                    if(changed)break;
                }
                a.setActive(false);const hidden=!a.status().language.scene.visible;
                const result=await job;a.setActive(true);
                return {changed,hidden,result,restored:a.observeLanguage()};
            })()''',seconds=25)
            assert cancelled_preview['ok'],cancelled_preview
            result=cancelled_preview['value']
            assert result['changed'] and result['hidden'] and result['result']['status']=='CANCELLED',result
            assert browser_json('window.ggRelationCloud.languageModel()')==before_model
            assert result['restored']==before_observed,result
            observed_language()
            trained=browser_async('window.ggRelationCloud.trainLanguage({updates:1500,learningRate:.35,budgetSeconds:20,autoGrow:false})',seconds=25)
            assert trained['ok'],trained
            train_receipt=trained['value']['lastReceipt']
            assert train_receipt['status']=='PASS' and train_receipt['updates']==1500,train_receipt
            assert train_receipt['afterLoss']<train_receipt['beforeLoss']-.5,train_receipt
            assert observed_language()['activations']!=before_observed['activations']
            assert status()['root']==original_root and status()['bytes']==original_bytes
            grown=browser_async('window.ggRelationCloud.growLanguage({updates:500,learningRate:.25,budgetSeconds:20,add:16})',seconds=25)
            assert grown['ok'],grown
            growth=grown['value']['lastReceipt']['growth']
            assert growth['accepted'] and growth['candidateLoss']+.002<growth['controlLoss'],growth
            assert grown['value']['hidden']==32 and grown['value']['context']==4,grown['value']
            observed_language()
            tested=browser_async('window.ggRelationCloud.evaluateLanguage()')
            assert tested['ok'] and tested['value']['status']=='PASS' and tested['value']['examples']>0,tested
            held_model=browser_json('window.ggRelationCloud.languageModel()')
            saved=browser_async('window.ggRelationCloud.saveLanguage("Svenskt språkprov")')
            assert saved['ok'] and saved['value']['status']=='PASS',saved
            saved=saved['value'];language_id=saved['id']
            model_root=host.store.root.with_name(host.store.root.name+'-models')
            saved_path=model_root/(language_id+'.ggmodel')
            saved_wire=saved_path.read_bytes()
            assert saved_wire[:8]==b'GGMDL001'
            assert saved_path.stat().st_size==saved['bytes']<1048576,saved
            assert saved['boundGeometry'] and saved['clouds']==9,saved
            assert saved['modelBytes']==status()['language']['modelBytes'],saved
            assert not any(key in held_model for key in ('train','validation','test','corpus','text'))
            listed=browser_async('window.ggRelationCloud.listLanguageModels()')
            assert listed['ok'] and language_id in [v['id'] for v in listed['value']['entries']],listed
            options='{prompt:"solen ",length:24,temperature:.7,budgetSeconds:5}'
            generated=browser_async('window.ggRelationCloud.generateLanguage('+options+')')
            assert generated['ok'] and len(generated['value']['generated'])==24,generated
            expected_text=generated['value']['text'];expected_after_generation=browser_json('window.ggRelationCloud.languageModel()')
            observed_language()
            reset=browser_async('window.ggRelationCloud.configureLanguage({curriculum:"text",hidden:8,context:4})')
            assert reset['ok'] and reset['value']['hidden']==8,reset
            loaded=browser_async('window.ggRelationCloud.loadLanguage('+json.dumps(language_id)+')')
            assert loaded['ok'] and browser_json('window.ggRelationCloud.languageModel()')==held_model,loaded
            repeated=browser_async('window.ggRelationCloud.generateLanguage('+options+')')
            assert repeated['ok'] and repeated['value']['text']==expected_text,repeated
            assert browser_json('window.ggRelationCloud.languageModel()')==expected_after_generation
            observed_language()
            # A corrupted retained file cannot replace the last valid model or
            # rendered geometry. Restore only this test-owned file afterward.
            saved_path.write_bytes(saved_wire[:-1]+bytes([saved_wire[-1]^1]))
            try:
                rejected=browser_async('window.ggRelationCloud.loadLanguage('+json.dumps(language_id)+')')
                assert not rejected['ok'] and 'INTEGRITY' in rejected['error'],rejected
                assert browser_json('window.ggRelationCloud.languageModel()')==expected_after_generation
            finally:
                saved_path.write_bytes(saved_wire)
            observed_language()
            assert browser_json('document.getElementById("notice").textContent')
            neural=browser_async('window.ggRelationCloud.configureNeural(64)');assert neural['ok'],neural
            neural=browser_async('window.ggRelationCloud.trainNeural("cpu")');assert neural['ok'],neural
            held_neural=browser_json('window.ggRelationCloud.neuralModel()')
            saved_neural=browser_async('window.ggRelationCloud.saveNeural("Ternärt minne")')
            assert saved_neural['ok'] and saved_neural['value']['kind']=='ternary',saved_neural
            neural_id=saved_neural['value']['id']
            neural_path=model_root/(neural_id+'.ggmodel')
            assert neural_path.stat().st_size==saved_neural['value']['bytes']<1024,saved_neural
            cleared=browser_async('window.ggRelationCloud.resetNeural()');assert cleared['ok'],cleared
            assert browser_json('window.ggRelationCloud.neuralModel()')['factorCount']==0
            restored=browser_async('window.ggRelationCloud.loadNeural('+json.dumps(neural_id)+')')
            assert restored['ok'] and browser_json('window.ggRelationCloud.neuralModel()')==held_neural,restored
            assert status()['root']==original_root and status()['bytes']==original_bytes
            # Destroy and recreate the actual WebEngine page; learned models
            # are then loaded from native binary storage, not page memory.
            root.setProperty('experiment','relations')
            wait_for(lambda:item('gameEngineCloudLab') is None,'Language test did not release first browser')
            root.setProperty('experiment','cloud')
            cloud=wait_for(lambda:item('gameEngineCloudLab'),'New language test browser missing')
            wait_for(lambda:cloud.property('ready'),'New language test browser did not become ready')
            wait_model_lookup()
            assert status()['language']['steps']==0 and status()['neural']['factorCount']==0
            listed=browser_async('window.ggRelationCloud.listLanguageModels()')
            assert listed['ok'] and len(listed['value']['entries'])==2,listed
            loaded=browser_async('window.ggRelationCloud.loadLanguage('+json.dumps(language_id)+')')
            assert loaded['ok'] and browser_json('window.ggRelationCloud.languageModel()')==held_model,loaded
            replayed=browser_async('window.ggRelationCloud.generateLanguage('+options+')')
            assert replayed['ok'] and replayed['value']['text']==expected_text,replayed
            assert browser_json('window.ggRelationCloud.languageModel()')==expected_after_generation
            observed_language()
            continued=browser_async('window.ggRelationCloud.trainLanguage({updates:20,learningRate:.1,budgetSeconds:5,autoGrow:false})')
            assert continued['ok'] and continued['value']['steps']==expected_after_generation['steps']+20,continued
            assert continued['value']['hidden']==32
            restored=browser_async('window.ggRelationCloud.loadNeural('+json.dumps(neural_id)+')')
            assert restored['ok'] and browser_json('window.ggRelationCloud.neuralModel()')==held_neural,restored
            loaded_data=browser_async('window.ggRelationCloud.loadLocal('+json.dumps(original_root)+')')
            assert loaded_data['ok'] and status()['root']==original_root and status()['bytes']==original_bytes,loaded_data
            read=browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert read['status']=='PASS' and read['text']==payload,read
            assert not host.gpu_requests,host.gpu_requests
            assert all(action in host.actions for action in ('model-save','model-list','model-load','save','load')),host.actions
            assert not warnings,warnings
            print('GG_CLOUD_LANGUAGE:'+json.dumps(dict(status='PASS',hiddenBefore=16,hiddenAfter=32,context=4,
                vocabulary=len(held_model['vocab']),beforeValidation=train_receipt['beforeLoss'],afterTrainingValidation=train_receipt['afterLoss'],
                growth=growth,testLoss=tested['value']['loss'],languageFileBytes=saved['bytes'],languageModelBytes=saved['modelBytes'],
                ternaryFileBytes=saved_neural['value']['bytes'],actualWorldReadback=True,corruptLoadPreservesModel=True,
                binaryReloadAfterPageDestruction=True,seededGenerationAndContinuedTraining=True,legacyDataMerklePreserved=True,inactiveResumeDiscardsCancelledPreview=True,
                nativeGpuJobs=0,mainRestarted=False,scope='Bounded CPU geometric character predictor and real binary storage; no LLM/energy claim.')),flush=True)
            print('PASS language',flush=True)
            return

        if scenario in ('neural', 'neural-real'):
            native = scenario == 'neural-real'
            neurons = 2048 if native else 64
            engine_name = 'gpu' if native else 'cpu'
            assert initial['aiKind'] == 'scalable', initial['aiKind']
            assert not host.gpu_requests, host.gpu_requests
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:'+('256' if native else '32')+',layout:"central",distribution:"volume"})')
            payload = 'Neural data'
            browser_json('window.ggRelationCloud.writeData('+json.dumps(payload)+',"utf8",0)')
            packed = browser_async('window.ggRelationCloud.pack()');assert packed['ok'],packed
            original_root, original_bytes = packed['value']['root'],status()['bytes']
            activate_tool('ai')
            assert status()['aiKind'] == 'scalable'
            configured = browser_async('window.ggRelationCloud.configureNeural('+str(neurons)+')')
            assert configured['ok'],configured
            assert browser_json('document.getElementById("ai-legacy-controls").hidden')
            assert not browser_json('document.getElementById("ai-scalable-controls").hidden')
            assert status()['neural']['scene']['pointCount'] == neurons,status()['neural']
            assert status()['neural']['scene']['modelAngleCount'] == neurons,status()['neural']
            trained = browser_async('window.ggRelationCloud.trainNeural('+json.dumps(engine_name)+')',seconds=40 if native else 10)
            assert trained['ok'],trained
            learned = browser_json('window.ggRelationCloud.neuralModel()')
            assert learned['neurons'] == neurons and learned['factorCount'] == 3,learned['factorCount']
            assert len(learned['factors']) == neurons*3 and len(learned['states']) == neurons
            neural = status()['neural']
            assert neural['lastReceipt']['status'] == 'PASS',neural
            assert neural['lastReceipt']['factorWrites'] == neurons*3,neural['lastReceipt']
            assert neural['modelBytes'] == neurons*4,neural
            assert neural['derivedConnections'] == neurons*(neurons-1),neural
            assert neural['scene']['visible'] and neural['scene']['pointCount'] == neurons,neural['scene']
            assert neural['scene']['modelAngleCount'] == neurons*4,neural['scene']
            assert neural['scene']['edgeLimit'] == 64 and neural['scene']['edgeCount'] <= 64,neural['scene']
            assert browser_json('document.querySelectorAll("canvas").length') == 1
            assert browser_json('document.getElementById("neural-input-grid").children.length') == 64
            # Independently constructed sparse Walsh factors, with ternary zero
            # positions every fourth neuron. These are stored learned factors,
            # while the N squared pair weights are derived from their products.
            bits = neurons.bit_length()-1
            patterns = [[90 if i%4 == 0 else 180 if (i>>(bits-1-mu))&1 else 0
                         for i in range(neurons)] for mu in range(3)]
            assert learned['factors'] == sum(patterns,[])
            symbol = {0:'-',90:'0',180:'+'}
            def format_pattern(pattern):
                return ''.join(symbol[angle] for angle in pattern)
            def disturbed(pattern, offset):
                result = list(pattern)
                for k in range(max(1,neurons//10)):
                    i=(offset+k*11)%neurons
                    result[i]=(result[i]+90)%270
                return format_pattern(result)
            def observed_neural(expected):
                observed = browser_json('''(() => {
                    const api=window.ggRelationCloud,directions=api.observeNeural();
                    return {directions,point:api.inspectNeural('''+str(neurons//2+1)+'''),status:api.status().neural};
                })()''')
                directions,point = observed['directions'],observed['point']
                assert len(directions) == neurons*3,len(directions)
                import math
                angles=[]
                for i in range(neurons):
                    x,y,z=directions[i*3:i*3+3]
                    angle=math.degrees(math.atan2(y,x))%360
                    nearest=min((0,90,180),key=lambda a:abs((angle-a+180)%360-180))
                    assert abs((angle-nearest+180)%360-180)<.01,(i,angle,nearest)
                    assert abs(z)<.001,(i,z)
                    angles.append(nearest)
                assert angles == expected,'Actual rendered coordinate readback differs from the learned state'
                # The selected point independently supplies its world position
                # and observable reference endpoints, not just a symbolic angle.
                origin=point['references'][:3]
                u=[a-b for a,b in zip(point['references'][3:6],origin)]
                radius=math.sqrt(sum(x*x for x in u));u=[x/radius for x in u]
                v=[a-b for a,b in zip(point['references'][6:9],origin)]
                parallel=sum(a*b for a,b in zip(v,u));v=[a-parallel*b for a,b in zip(v,u)]
                length=math.sqrt(sum(x*x for x in v));v=[x/length for x in v]
                delta=[a-b for a,b in zip(point['position'],origin)]
                angle=math.degrees(math.atan2(sum(a*b for a,b in zip(delta,v)),sum(a*b for a,b in zip(delta,u))))%360
                assert abs((angle-expected[point['index']]+180)%360-180)<.01,(point,angle)
                assert point['angle'] == expected[point['index']],point
                assert observed['status']['scene']['pointCount'] == neurons
                if observed['status']['layer'] == -1:
                    assert 0<observed['status']['scene']['edgeCount']<=64,observed['status']['scene']
                return observed
            observed_neural(patterns[0])  # Training displays its first factor row.
            weight = browser_json('window.ggRelationCloud.queryNeuralWeight(1,'+str(neurons//2+1)+')')
            expected_weight=sum((row[1]//90-1)*(row[neurons//2+1]//90-1) for row in patterns)
            assert weight['weight'] == expected_weight and weight['factorCount'] == 3,weight
            assert browser_json('window.ggRelationCloud.queryNeuralWeight(1,1)')['weight'] == 0
            # Invalid training text cannot participate in recall. This noisy
            # stimulus uses a different deterministic corruption from the UI's
            # preset, and its exact expected recovery was never submitted.
            browser_json('document.getElementById("neural-patterns").value="INVALID TRAINING TEXT"')
            browser_json('document.getElementById("neural-input").value='+json.dumps(disturbed(patterns[0],7)))
            recalled = browser_async('window.ggRelationCloud.recallNeural('+json.dumps(engine_name)+')',seconds=35 if native else 10)
            assert recalled['ok'],recalled
            observed_neural(patterns[0])
            assert browser_json('window.ggRelationCloud.neuralModel()')['factors'] == learned['factors']
            assert status()['neural']['lastReceipt']['changes'] > 0,status()['neural']
            assert browser_async('window.ggRelationCloud.setNeuralLayer(2)')['ok']
            observed_neural(patterns[0])  # Factor inspection cannot replace canonical neuron positions.
            assert browser_async('window.ggRelationCloud.setNeuralLayer(-1)')['ok']
            observed_neural(patterns[0])
            responses_before=status()['neural']['responses']
            browser_json('document.getElementById("neural-budget").value="'+('30' if native else '10')+'"')
            browser_json('window.ggRelationCloud.setPlaying(true)')
            started = browser_json('window.ggRelationCloud.startNeural('+json.dumps(engine_name)+')')
            assert started['service']['running'],started
            assert not status()['playing'], 'A finite neural clock must stop free play'
            wait_for(lambda:status()['neural']['responses']==responses_before+1 and not status()['neural']['running'],
                     'Scalable neural service did not finish its first input',35 if native else 10)
            observed_neural(patterns[0])
            idle=status();jobs_before=len(host.gpu_requests)
            first=browser_json('window.ggRelationCloud.inspectNeural(1)')
            # An inactive matrix controller must not stop the neural owner's
            # shared geometry clock. The UI can keep its moving carrier while
            # the trained network waits for a new input without new jobs.
            inactive_pause=browser_async('window.ggRelationCloud.pauseMatrixComputer()')
            assert inactive_pause['ok'],inactive_pause
            QTest.qWait(180)
            second=browser_json('window.ggRelationCloud.inspectNeural(1)')
            idle_after=status();clock=idle_after['geometryComputer']['clock']
            assert clock['running'] and clock['owner']=='neural',clock
            assert second['time']>first['time'] and second['position']!=first['position'],(first,second)
            assert idle_after['frames']>idle['frames'],(idle['frames'],idle_after['frames'])
            assert idle_after['neural']['responses']==idle['neural']['responses']
            assert idle_after['neural']['totalSweeps']==idle['neural']['totalSweeps']
            assert len(host.gpu_requests)==jobs_before,host.gpu_requests
            observed_neural(patterns[0])
            browser_json('window.ggRelationCloud.submitNeural('+json.dumps(disturbed(patterns[1],5))+')')
            wait_for(lambda:status()['neural']['responses']==idle['neural']['responses']+1 and not status()['neural']['running'],
                     'Scalable service did not process its queued held-out input',35 if native else 10)
            observed_neural(patterns[1])
            paused=browser_async('window.ggRelationCloud.pauseNeural()',seconds=20)
            assert paused['ok'] and not paused['value']['service']['running'],paused
            held_model=browser_json('window.ggRelationCloud.neuralModel()')
            frozen=browser_json('window.ggRelationCloud.inspectNeural(1)')
            QTest.qWait(100)
            assert browser_json('window.ggRelationCloud.inspectNeural(1)')==frozen
            assert not status()['geometryComputer']['clock']['running']
            if native:
                # This is deliberately an immediate handoff between owners of
                # the same native transport. Their hidden cancellation must
                # finish before the next owner admits its GPU job.
                legacy_train=browser_async('window.ggRelationCloud.trainAI("gpu")',seconds=40)
                assert legacy_train['ok'] and legacy_train['value']['trainedPatterns']==3,legacy_train
                assert status()['aiKind']=='legacy16',status()['aiKind']
                legacy_model=browser_json('window.ggRelationCloud.aiModel()')
                assert len(legacy_model['states'])==272 and legacy_model['trainedPatterns']==3
                browser_json('document.getElementById("neural-input").value='+json.dumps(disturbed(patterns[1],5)))
                returned=browser_async('window.ggRelationCloud.recallNeural("gpu")',seconds=35)
                assert returned['ok'],returned
                assert status()['aiKind']=='scalable',status()['aiKind']
                assert browser_json('window.ggRelationCloud.neuralModel()')==held_model
                assert browser_json('window.ggRelationCloud.aiModel()')==legacy_model
                observed_neural(patterns[1])
            # Explicit native handoff writes shared points. Freeze the result
            # after that work, then require tab inspection to preserve it.
            frozen=browser_json('window.ggRelationCloud.inspectNeural(1)')
            frozen_revision=status()['sharedGeometry']['revision']
            for tool in ('point','data','merkle','ai'):
                activate_tool(tool)
                assert status()['root']==original_root and status()['bytes']==original_bytes,status()
            assert browser_json('window.ggRelationCloud.neuralModel()')==held_model
            observed_neural(patterns[1])
            assert browser_json('window.ggRelationCloud.inspectNeural(1)')==frozen
            assert status()['sharedGeometry']['revision']==frozen_revision
            read=browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert read['status']=='ERROR','Neural output and data readback must share points'
            repacked=browser_async('window.ggRelationCloud.pack()')
            assert repacked['ok'] and repacked['value']['root']==original_root,repacked
            activate_tool('ai');observed_neural(patterns[1])
            cancelled=browser_async('window.ggRelationCloud.cancelNeural()',seconds=20)
            assert cancelled['ok'],cancelled
            if native:
                receipts=[r for r in host.gpu_receipts if r['schema']=='gg.cloud-gpu.ai-result.v2']
                legacy_receipts=[r for r in host.gpu_receipts if r['schema']=='gg.cloud-gpu.ai-result.v1']
                assert len(host.gpu_requests)==6 and len(receipts)==5 and len(legacy_receipts)==1,(
                    [request['schema'] for request in host.gpu_requests],len(receipts),len(legacy_receipts))
                assert legacy_receipts[0]['backendVerified'] and legacy_receipts[0]['backendMismatches']==0,legacy_receipts
                assert legacy_receipts[0]['adapter']['fallback'] is False,legacy_receipts
                assert all(r['backendVerified'] and r['backendMismatches']==0 for r in receipts),receipts
                assert all(r['adapter']['fallback'] is False for r in receipts),receipts
                assert all(r['neurons']==neurons and r['factorCount']==3 for r in receipts),receipts
                assert all(r['deviceReleased'] and r['buffersReleased'] and r['stateReused'] is False
                           and r['neuralStateRetained'] is False and r['neuralResidentStateBytes']==0
                           and r['stateUploadCount']==1 and r['factorUploadCount']==1 and r['uploadCount']==5
                           for r in receipts),receipts
                cleanup=wait_for(lambda:(value if value['status']=='IDLE' and value.get('controller_scratch_cleaned') else None)
                                 if (value:=host.gpu_session.request('resident')) else None,
                                 'Native neural controller did not clean its owned scratch',20)
            else:
                assert not host.gpu_requests,host.gpu_requests
                receipts=[];cleanup={'status':'IDLE','nativeJobs':0}
            final=status()
            assert final['neural']['service']['queued']==0 and not final['busy'],final['neural']
            restored=browser_async('window.ggRelationCloud.restore('+json.dumps(packed['value'])+')')
            assert restored['ok'],restored
            data_again=browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert data_again['status']=='PASS' and data_again['text']==payload,data_again
            assert browser_json('window.ggRelationCloud.neuralModel()')==held_model
            assert not warnings,warnings
            print('GG_CLOUD_NEURAL:'+json.dumps(dict(status='PASS',scenario=scenario,nativeGpu=native,
                neurons=neurons,learnedFactors=3,derivedDirectedConnections=neurons*(neurons-1),
                modelBytes=neurons*4,visiblePointCount=final['neural']['scene']['pointCount'],
                actualWorldCoordinateReadback=True,independentlyDisturbedInputsRecovered=2,
                carrierMovesWithoutIdleJobs=True,inactiveControllerPreservesClockOwner=True,
                queuePauseAndTabRoundtrip=True,legacyDataAndMerklePreserved=True,
                immediateLegacyGpuHandoffPreservesBothModels=native,
                geometryClock=clock,sceneBuffers=final['neural']['scene'],
                nativeReceipts=receipts,nativeHandoffReceipt=legacy_receipts[0] if native else None,
                cleanup=cleanup,mainRestarted=False,
                scope='Rendered learned ternary associative network; native receipts cover audited jobs, not render cost or energy.')),flush=True)
            print('PASS '+scenario,flush=True)
            return

        if scenario == 'work-motion':
            assert not host.gpu_requests, host.gpu_requests
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:32,phaseBits:6,layout:"central",distribution:"volume"})')
            payload = 'Motion data'
            browser_json('window.ggRelationCloud.writeData(' + json.dumps(payload) + ',"utf8",0)')
            packed = browser_async('window.ggRelationCloud.pack()')
            assert packed['ok'], packed
            original_root, original_bytes = packed['value']['root'], status()['bytes']
            browser_json('window.ggRelationCloud.setWorkMotionEnabled(true)')
            browser_json('window.ggRelationCloud.selectAIKind("legacy16")')
            activate_tool('ai')
            trained = browser_async('window.ggRelationCloud.trainAI("cpu")')
            assert trained['ok'] and trained['value']['trainedPatterns'] == 3, trained

            def quiet_motion():
                observed = browser_json('''(() => {
                    const api=window.ggRelationCloud;
                    return {state:api.status(),visual:api.observeWorkMotion()};
                })()''')
                value, visual = observed['state'], observed['visual']
                return value if not value['workMotion']['active'] and not visual['visible'] else None

            wait_for(quiet_motion, 'Training transition did not expire', 2)
            # Establish the recovered state first. Repeating this same corrupted
            # stimulus must still show the actual old -> input -> result path,
            # although the two verified endpoints are identical.
            browser_json('window.ggRelationCloud.setWorkMotionEnabled(false)')
            baseline = browser_async('window.ggRelationCloud.recallAI("cpu")')
            assert baseline['ok'] and baseline['value']['lastReceipt']['readout']['text'] == '0000000011111111', baseline
            browser_json('window.ggRelationCloud.setWorkMotionEnabled(true)')
            QTest.qWait(70)
            captured = browser_async('''(async () => {
                const api=window.ggRelationCloud;
                const done=await api.recallAI('cpu');
                const until=performance.now()+240;
                while(!api.observeWorkMotion().visible&&performance.now()<until)
                    await new Promise(resolve=>setTimeout(resolve,8));
                const capture=()=>({status:api.status(),visual:api.observeWorkMotion(),
                    canonical:api.observeAI(),model:api.aiModel()});
                const first=capture();
                await new Promise(resolve=>setTimeout(resolve,75));
                return {done,first,second:capture()};
            })()''')
            assert captured['ok'], captured
            run = captured['value']
            first, second = run['first'], run['second']
            a, b = first['status']['workMotion'], second['status']['workMotion']
            assert a['active'] and b['active'] and a['kind'] == b['kind'] == 'transition', (a, b)
            assert a['count'] == b['count'] == 1 and a['changedCount'] == 1, (a, b)
            assert a['viaCheckpoint'] and b['viaCheckpoint'], (a, b)
            assert first['visual']['visible'] and second['visual']['visible'], run
            assert len(first['visual']['positions']) == len(second['visual']['positions']) == 3, run
            displacement = max(abs(x-y) for x, y in zip(first['visual']['positions'], second['visual']['positions']))
            assert displacement > .0001, displacement
            assert second['status']['frames'] > first['status']['frames'], run
            assert b['motionOnlyFrames'] > a['motionOnlyFrames'], (a, b)
            assert b['geometryUpdates'] == a['geometryUpdates'], (a, b)
            assert first['canonical'] == second['canonical'], 'Presentation changed canonical world readout'
            assert first['model'] == second['model'], 'Presentation changed the learned model'
            for value in (first['status'], second['status']):
                assert value['ai']['responses'] == run['done']['responses'], value['ai']
                assert value['ai']['totalSweeps'] == run['done']['totalSweeps'], value['ai']
                assert value['ai']['lastReceipt']['readout']['text'] == '0000000011111111', value['ai']
                assert value['root'] == original_root and value['bytes'] == original_bytes, value
            assert b['maxPoints'] == 64 and b['durationMs'] <= 480, b
            assert b['bufferBytes'] == 1152 and b['markerBufferBytes'] == 768 and b['lookupBytes'] == 2880, b
            assert b['renderFrameLimit'] == 30, b

            quiet = wait_for(quiet_motion, 'Recall transition kept rendering past its deadline', 2)
            QTest.qWait(150)
            assert status()['frames'] == quiet['frames'], 'Idle motion kept rendering frames'
            idle_frame_count = quiet['frames']
            browser_json('window.ggRelationCloud.setWorkMotionEnabled(false)')
            QTest.qWait(80)
            disabled = status()
            render_bytes = disabled['renderBytes']
            for stimulus in ('0011001100110001', '1000000011111111', '0011001100110001'):
                browser_json('document.getElementById("ai-input").value=' + json.dumps(stimulus))
                recalled = browser_async('window.ggRelationCloud.recallAI("cpu")')
                assert recalled['ok'], recalled
            QTest.qWait(90)
            after_disabled = status()
            assert after_disabled['workMotion']['frames'] == disabled['workMotion']['frames'], (disabled['workMotion'], after_disabled['workMotion'])
            assert after_disabled['workMotion']['transitions'] == disabled['workMotion']['transitions'], (disabled['workMotion'], after_disabled['workMotion'])
            assert after_disabled['renderBytes'] == render_bytes, (render_bytes, after_disabled['renderBytes'])
            assert after_disabled['workMotion']['bufferBytes'] == 1152, after_disabled['workMotion']

            browser_json('window.ggRelationCloud.setWorkMotionEnabled(true)')
            browser_json('document.getElementById("ai-input").value="1000000011111111"')
            assert browser_async('window.ggRelationCloud.recallAI("cpu")')['ok']
            activate_tool('point')
            assert not status()['workMotion']['active'], status()['workMotion']
            assert not browser_json('window.ggRelationCloud.observeWorkMotion().visible')
            activate_tool('ai')
            assert browser_async('window.ggRelationCloud.recallAI("cpu")')['ok']
            browser_json('window.ggRelationCloud.setActive(false)')
            stopped = status()
            assert not stopped['workMotion']['active'] and not stopped['active'], stopped
            QTest.qWait(130)
            assert status()['frames'] == stopped['frames'], 'Inactive pane kept motion alive'
            browser_json('window.ggRelationCloud.setActive(true)')
            assert browser_async('window.ggRelationCloud.recallAI("cpu")')['ok']
            root.setProperty('paneLive', False)
            hidden = wait_for(lambda: not status()['active'], 'Hidden lab did not deactivate motion')
            assert hidden
            hidden_status = status()
            assert not hidden_status['workMotion']['active'], hidden_status['workMotion']
            QTest.qWait(130)
            assert status()['frames'] == hidden_status['frames'], 'Hidden pane kept motion alive'
            root.setProperty('paneLive', True)
            wait_for(lambda: status()['active'], 'Shown lab did not reactivate')
            assert status()['root'] == original_root and status()['bytes'] == original_bytes, status()
            decoded = browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert decoded['status'] == 'ERROR', 'Computation must write the same shared points'
            restored=browser_async('window.ggRelationCloud.restore('+json.dumps(packed['value'])+')')
            assert restored['ok'],restored
            decoded=browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert decoded['status']=='PASS' and decoded['text']==payload,decoded
            assert not host.gpu_requests, host.gpu_requests
            assert not warnings, warnings
            final = status()
            frame_windows = {}
            for value in (first['status'], second['status'], quiet, final):
                window = value['dashboard'].get('latest')
                if window is not None:
                    frame_windows[window['timestamp']] = window
            print('GG_CLOUD_WORK_MOTION:' + json.dumps({
                'status':'PASS','scenario':scenario,'actualMovingMarkers':1,
                'observedMarkerDisplacement':displacement,'canonicalAndLearnedStatePreserved':True,
                'idleFramesStopped':True,'disabledCreatesNoMotionFrames':True,
                'toolExitDeactivationAndHiddenCancel':True,'legacyPayloadAndRootPreserved':True,
                'motionOnlyFramesInObservedInterval':b['motionOnlyFrames']-a['motionOnlyFrames'],
                'geometryUpdatesInObservedInterval':b['geometryUpdates']-a['geometryUpdates'],
                'motionFrames':final['workMotion']['frames'],'motionCpuMs':final['workMotion']['cpuMs'],
                'jsFrameWindows':list(frame_windows.values()),
                'idleFrameCount':idle_frame_count,'helperBufferBytes':1152,'markerBufferBytes':768,
                'lookupBytes':2880,'maxMarkers':64,'durationLimitMs':480,'motionFrameLimitHz':30,
                'stableRenderBufferBytes':render_bytes,'extraGpuJobs':len(host.gpu_requests),'mainRestarted':False,
                'scope':'Actual CPU input/verified-result presentation with a reused sparse overlay. JavaScript frame windows include model/UI submission as well as overlays; motionCpuMs covers overlay-update JavaScript only. No GPU timing or energy is measured.',
            }), flush=True)
            print('PASS work-motion', flush=True)
            return

        if scenario in ('ai-continuous', 'ai-continuous-real'):
            native = scenario == 'ai-continuous-real'
            engine_name = 'gpu' if native else 'cpu'
            assert not host.gpu_requests, host.gpu_requests
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:32,phaseBits:6,layout:"central",distribution:"volume"})')
            payload = 'AI bevarar data'
            browser_json('window.ggRelationCloud.writeData(' + json.dumps(payload) + ',"utf8",0)')
            packed = browser_async('window.ggRelationCloud.pack()')
            assert packed['ok'], packed
            original_root, original_bytes = packed['value']['root'], status()['bytes']

            activate_tool('dynamics')
            browser_json('''(() => {
                const mode=document.getElementById('dynamics-mode');mode.value='field-grouped';
                mode.dispatchEvent(new Event('change',{bubbles:true}));
                document.getElementById('dynamics-ticks').value=''' + ('3' if native else '5') + ''';
                document.getElementById('dynamics-budget').value=''' + ('10' if native else '1') + ''';
                return true;
            })()''')
            before_frames = status()['frames']
            start_method = 'startContinuousGpu' if native else 'startContinuousCpu'
            started = browser_json('window.ggRelationCloud.' + start_method + '()')
            assert started['continuous']['running'], started
            assert status()['busy'], status()
            live = wait_for(lambda: (value if value['busy'] and value['dynamics']['continuous']['running']
                            and value['dynamics']['continuous']['batches'] >= (3 if native else 2)
                            and value['dynamics']['continuous']['publishedStates'] > 0
                            and value['frames'] > before_frames else None)
                            if (value := status()) else None,
                            'Continuous state did not render while busy', 30 if native else 8)
            assert live['dynamics']['scene']['visible'], live['dynamics']
            assert live['dynamics']['scene']['pointCount'] == 288, live['dynamics']
            wait_for(lambda: (value if value['busy'] and value['dynamics']['continuous']['running']
                     and value['frames'] > live['frames'] and value['dynamics']['scene']['completedTicks'] > 0 else None)
                     if (value := status()) else None,
                     'Published continuous geometry did not render while busy', 15)
            paused = browser_async('window.ggRelationCloud.pauseDynamics()', seconds=30 if native else 8)
            assert paused['ok'], paused
            clock = paused['value']['continuous']
            assert clock['paused'] and not clock['running'] and clock['batches'] >= 2, clock
            paused_ticks = status()['dynamics']['completedTicks']
            assert paused_ticks == clock['totalTicks'], (paused_ticks, clock)
            QTest.qWait(120)
            assert status()['dynamics']['completedTicks'] == paused_ticks, status()['dynamics']
            assert not status()['busy'], status()
            browser_json('window.ggRelationCloud.' + start_method + '()')
            wait_for(lambda: status()['dynamics']['continuous']['batches'] > clock['batches'],
                     'Resumed continuous clock did not continue counters', 15)
            paused_again = browser_async('window.ggRelationCloud.pauseDynamics()', seconds=20)
            assert paused_again['ok'], paused_again
            assert paused_again['value']['completedTicks'] > paused_ticks, paused_again
            assert paused_again['value']['continuous']['executedTicks'] > clock['executedTicks'], paused_again
            if native:
                dynamic_receipts = [r for r in host.gpu_receipts if r['schema'] == 'gg.cloud-gpu.dynamics-result.v2']
                assert len(dynamic_receipts) >= 3, dynamic_receipts
                assert dynamic_receipts[0]['uploadCount'] == 7 and dynamic_receipts[0]['stateReused'] is False
                assert all(r['uploadCount'] == 0 and r['stateReused'] is True for r in dynamic_receipts[1:]), dynamic_receipts
                assert all(r['backendVerified'] and r['backendMismatches'] == 0 for r in dynamic_receipts), dynamic_receipts

            # Leaving the surface cancels its own loop. No hidden clock may
            # advance after the rendered tool is gone.
            browser_json('window.ggRelationCloud.' + start_method + '()')
            activate_tool('point')
            wait_for(lambda: not status()['busy'] and not status()['dynamics']['continuous']['running'],
                     'Hidden continuous engine did not stop')
            hidden_ticks = status()['dynamics']['completedTicks']
            QTest.qWait(100)
            assert status()['dynamics']['completedTicks'] == hidden_ticks, status()['dynamics']
            assert not status()['dynamics']['scene']['visible'], status()['dynamics']
            if native:
                # Surface exit releases its owned device/profile asynchronously.
                # Wait for that verified boundary before starting another owner.
                wait_for(lambda: host.gpu_session.request('resident')['status'] == 'IDLE',
                         'Dynamics resources were not released after surface exit', 20)

            browser_json('window.ggRelationCloud.selectAIKind("legacy16")')
            activate_tool('ai')
            assert status()['ai']['trainedPatterns'] == 0, status()['ai']
            assert browser_json('document.getElementById("ai-input-grid").children.length') == 16
            assert browser_json('document.getElementById("ai-output-grid").children.length') == 16
            trained = browser_async('window.ggRelationCloud.trainAI(' + json.dumps(engine_name) + ')', seconds=30)
            assert trained['ok'] and trained['value']['trainedPatterns'] == 3, trained
            model = browser_json('window.ggRelationCloud.aiModel()')
            assert len(model['states']) == 272 and model['trainedPatterns'] == 3, model
            learned_weights = model['states'][:256]
            assert any(value != 180 for value in learned_weights), learned_weights
            # Inference must not re-read saved examples or a canned answer.
            browser_json('document.getElementById("ai-patterns").value="INVALID TRAINING TEXT"')
            recalled = browser_async('window.ggRelationCloud.recallAI(' + json.dumps(engine_name) + ')', seconds=30)
            assert recalled['ok'], recalled

            def observed_ai(expected):
                value = status()['ai']
                assert value['lastReceipt']['status'] == 'PASS', value
                assert value['lastReceipt']['readout']['text'] == expected, value
                assert value['scene']['visible'] and value['scene']['pointCount'] == 272, value
                positions = browser_json('window.ggRelationCloud.observeAI()')
                assert len(positions) == 272 * 3, len(positions)
                bits = ''.join('1' if positions[(256+i)*3] < 0 else '0' for i in range(16))
                assert bits == expected, (bits, expected)
                rendered_bits = browser_json('Array.from(document.getElementById("ai-output-grid").children,b=>b.textContent).join("")')
                assert rendered_bits == bits, rendered_bits
                return value

            observed_ai('0000000011111111')
            assert browser_json('window.ggRelationCloud.aiModel()')['states'][:256] == learned_weights
            responses_before = status()['ai']['responses']
            browser_json('document.getElementById("ai-budget").value="5"')
            service = browser_json('window.ggRelationCloud.startAI(' + json.dumps(engine_name) + ')')
            assert service['service']['running'], service
            wait_for(lambda: status()['ai']['responses'] == responses_before + 1 and not status()['ai']['running'],
                     'AI service did not process its first input', 30)
            observed_ai('0000000011111111')
            idle_ai = status()['ai']
            QTest.qWait(160)
            assert status()['ai']['responses'] == idle_ai['responses'], status()['ai']
            assert status()['ai']['totalSweeps'] == idle_ai['totalSweeps'], status()['ai']
            assert status()['ai']['service']['running'], status()['ai']
            browser_json('window.ggRelationCloud.submitAI("0011001100110001")')
            wait_for(lambda: status()['ai']['responses'] == idle_ai['responses'] + 1 and not status()['ai']['running'],
                     'AI service did not process the new input', 30)
            observed_ai('0011001100110011')
            ai_paused = browser_async('window.ggRelationCloud.pauseAI()', seconds=20)
            assert ai_paused['ok'] and not ai_paused['value']['service']['running'], ai_paused
            held_model = browser_json('window.ggRelationCloud.aiModel()')
            assert held_model['states'][:256] == learned_weights, held_model
            activate_tool('point')
            assert not status()['ai']['service']['running'], status()['ai']
            activate_tool('ai')
            assert browser_json('window.ggRelationCloud.aiModel()') == held_model
            observed_ai('0011001100110011')
            assert status()['root'] == original_root and status()['bytes'] == original_bytes, status()
            decoded = browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert decoded['status']=='ERROR','Shared AI output must be visible to data readback'
            restored=browser_async('window.ggRelationCloud.restore('+json.dumps(packed['value'])+')')
            assert restored['ok'],restored
            decoded=browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert decoded['status']=='PASS' and decoded['text']==payload,decoded
            same = browser_async('window.ggRelationCloud.pack()')
            assert same['ok'] and same['value']['root'] == original_root, same

            if native:
                ai_receipts = [r for r in host.gpu_receipts if r['schema'] == 'gg.cloud-gpu.ai-result.v1']
                assert len(ai_receipts) >= 4, ai_receipts
                assert ai_receipts[0]['stateUploadCount'] == 1 and ai_receipts[0]['stateReused'] is False
                assert all(r['stateUploadCount'] == 0 and r['stateReused'] is True for r in ai_receipts[1:]), ai_receipts
                assert all(r['backendVerified'] and r['backendMismatches'] == 0 for r in ai_receipts), ai_receipts
                assert all(r['adapter']['fallback'] is False for r in host.gpu_receipts), host.gpu_receipts
                browser_async('window.ggRelationCloud.cancelAI()', seconds=20)
                cleanup = host.gpu_session.request('resident')
                assert cleanup['status'] == 'IDLE' and cleanup.get('controller_scratch_cleaned'), cleanup
            else:
                assert not host.gpu_requests, host.gpu_requests
                cleanup = {'status':'IDLE','nativeJobs':0}
            assert not warnings, warnings
            print('GG_CLOUD_AI_CONTINUOUS:' + json.dumps({
                'status':'PASS','scenario':scenario,'engine':engine_name,'continuousClock':clock,
                'framesAdvancedWhileBusy':True,'pauseAndResumeVerified':True,'hiddenClockStopped':True,
                'trainedPatterns':3,'neuralStateCount':272,'learnedWeightsNonzero':True,
                'firstReadout':'0000000011111111','secondReadout':'0011001100110011',
                'sameWorldCoordinateReadout':True,'idleServiceDidNoExtraWork':True,
                'legacyPayloadAndRootPreserved':True,'nativeReceipts':host.gpu_receipts,
                'cleanup':cleanup,'mainRestarted':False,
                'scope':'Explicit continuous audited chunks and learned associative memory in the geometric engine; no model provider, pretrained LLM or general speedup claim.',
            }), flush=True)
            print('PASS ' + scenario, flush=True)
            return

        if scenario in ('dynamics', 'dynamics-real'):
            # The rendered positions belong to the actually executed rotor
            # engine. Existing payloads and Merkle content are a separate model
            # and must survive experiments, tab switching and observation.
            assert not host.gpu_requests, host.gpu_requests
            assert initial['dynamics']['hasState'] is False, initial['dynamics']
            points_per_cloud = 256 if scenario == 'dynamics-real' else 32
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:' + str(points_per_cloud)
                         + ',phaseBits:6,layout:"grid",distribution:"volume"})')
            payload = 'Bevarad åäö'
            browser_json('window.ggRelationCloud.writeData(' + json.dumps(payload) + ',"utf8",0)')
            browser_json('window.ggRelationCloud.writeData("00ff01807f","hex",1)')
            packed = browser_async('window.ggRelationCloud.pack()')
            assert packed['ok'], packed
            original_root, original_bytes = packed['value']['root'], status()['bytes']

            def observed_snapshot(expected_count, ticks):
                dynamics_status = status()['dynamics']
                scene = dynamics_status['scene']
                assert dynamics_status['count'] == expected_count, dynamics_status
                assert dynamics_status['completedTicks'] == ticks, dynamics_status
                assert scene['pointCount'] == expected_count and scene['completedTicks'] == ticks, scene
                assert scene['visible'] and scene['renderBytes'] > 0, scene
                observed = browser_json('window.ggRelationCloud.observeDynamics()')
                assert len(observed) == expected_count * 3, len(observed)
                index = expected_count - 1
                inspected = browser_json('window.ggRelationCloud.inspectDynamics(' + str(index) + ')')
                assert inspected['index'] == index and inspected['completedTicks'] == ticks, inspected
                import math
                angle = math.degrees(math.atan2(observed[index*3+1], observed[index*3])) % 360
                delta = (inspected['angleDegrees'] - angle + 180) % 360 - 180
                assert abs(delta) < .001, (inspected, angle)
                assert len(inspected['position']) == 3, inspected
                selected = status()['dynamics']['scene']['selected']
                assert selected['index'] == index and selected['position'] == inspected['position'], selected
                return observed

            browser_json('window.ggRelationCloud.selectDynamicsKind("coupled")')
            activate_tool('dynamics')
            opened = status()['dynamics']
            assert opened['hasState'] and opened['completedTicks'] == 0, opened
            observed_snapshot(45, 0)
            QTest.qWait(120)
            assert status()['dynamics']['completedTicks'] == 0, status()['dynamics']
            assert not host.gpu_requests, host.gpu_requests
            single = browser_async('window.ggRelationCloud.stepDynamics()')
            assert single['ok'] and single['value']['completedTicks'] == 1, single
            assert single['value']['lastReceipt']['readout']['value'] is None, single
            observed_snapshot(45, 1)
            reset = browser_json('window.ggRelationCloud.resetDynamics()')
            assert reset['completedTicks'] == 0, reset
            observed_snapshot(45, 0)
            method = 'runDynamicsGpu' if scenario == 'dynamics-real' else 'runDynamicsCpu'
            logic = browser_async('window.ggRelationCloud.' + method + '()', seconds=55)
            assert logic['ok'], logic
            logic = logic['value']['lastReceipt']
            assert logic['status'] == 'PASS' and logic['completedTicks'] == 2048, logic
            assert logic['readout']['value'] == 12 and logic['readout']['matches'] is True, logic
            assert logic['readout']['unsettledNodes'] == 0, logic
            observed_snapshot(45, 2048)
            wait_for(lambda: browser_json('document.getElementById("dynamics-observation").textContent').startswith('Avläst svar 12'),
                     'Observed answer was not visible beside the cloud')
            assert not status()['playing'], status()

            # Reloading the tool only reprojects held state; it executes no
            # extra tick and does not change the underlying stored payload.
            activate_tool('point')
            assert not status()['dynamics']['scene']['visible'], status()['dynamics']
            activate_tool('dynamics')
            observed_snapshot(45, 2048)
            browser_json('''(() => {
                const mode=document.getElementById('dynamics-mode');
                mode.value='field-direct'; mode.dispatchEvent(new Event('change',{bubbles:true}));
                const ticks=document.getElementById('dynamics-ticks');
                ticks.value=''' + ('128' if scenario == 'dynamics-real' else '32') + ''';
                ticks.dispatchEvent(new Event('change',{bubbles:true}));
                return true;
            })()''')
            assert status()['dynamics']['completedTicks'] == 0, status()['dynamics']

            comparison = None
            if scenario == 'dynamics-real':
                compared = browser_async('window.ggRelationCloud.compareDynamics()', seconds=55)
                assert compared['ok'], compared
                comparison = compared['value']['comparison']
                assert comparison['status'] == 'PASS' and comparison['equivalent'], comparison
                assert comparison['ticks'] == 128 and comparison['count'] == 2304, comparison
                observed_snapshot(2304, 128)
                assert len(host.gpu_requests) == 3, host.gpu_requests
                assert [r['mode'] for r in host.gpu_requests] == ['logic','field-direct','field-grouped'], host.gpu_requests
                assert all(r['schema'] == 'gg.cloud-gpu.dynamics-request.v1' for r in host.gpu_requests)
                assert all(r['backendVerified'] and r['backendMismatches'] == 0 for r in host.gpu_receipts), host.gpu_receipts
                assert all(r['adapter']['fallback'] is False for r in host.gpu_receipts), host.gpu_receipts
                assert all(r['dynamicsBuffersRetained'] is False and r['deviceReleased']
                           and r['buffersReleased'] for r in host.gpu_receipts), host.gpu_receipts
                cancelled = browser_async('window.ggRelationCloud.cancelDynamics()', seconds=20)
                assert cancelled['ok'], cancelled
                cleanup = host.gpu_session.request('resident')
                assert cleanup['status'] == 'IDLE' and cleanup.get('controller_scratch_cleaned'), cleanup
            else:
                direct = browser_async('window.ggRelationCloud.runDynamicsCpu()')
                assert direct['ok'] and direct['value']['lastReceipt']['status'] == 'PASS', direct
                direct_positions = observed_snapshot(288, 32)
                browser_json('''(() => {
                    const mode=document.getElementById('dynamics-mode');
                    mode.value='field-grouped'; mode.dispatchEvent(new Event('change',{bubbles:true}));
                    const ticks=document.getElementById('dynamics-ticks');ticks.value='32';
                    ticks.dispatchEvent(new Event('change',{bubbles:true})); return true;
                })()''')
                grouped = browser_async('window.ggRelationCloud.runDynamicsCpu()')
                assert grouped['ok'] and grouped['value']['lastReceipt']['status'] == 'PASS', grouped
                assert observed_snapshot(288, 32) == direct_positions
                assert not host.gpu_requests, host.gpu_requests
                cleanup = {'status': 'IDLE', 'nativeJobs': 0}

            for tool in ('data', 'merkle', 'dynamics', 'point'):
                activate_tool(tool)
                assert status()['root'] == original_root and status()['bytes'] == original_bytes, status()
            overwritten=browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert overwritten['status']=='ERROR','Dynamics must write the shared point store'
            restored=browser_async('window.ggRelationCloud.restore('+json.dumps(packed['value'])+')')
            assert restored['ok'],restored
            for cloud_index in (0, 1):
                decoded = browser_json('window.ggRelationCloud.readData({cloud:' + str(cloud_index) + ',noise:0,time:31})')
                assert decoded['status'] == 'PASS', decoded
                if cloud_index == 0:
                    assert decoded['text'] == payload, decoded
                else:
                    assert decoded['bytes'] == [0,255,1,128,127], decoded
            same = browser_async('window.ggRelationCloud.pack()')
            assert same['ok'] and same['value']['root'] == original_root, same

            # A real legacy configuration change invalidates only the held
            # dynamic state; opening the tool creates zero-tick initial state.
            browser_json('window.ggRelationCloud.configure({clouds:9,pointsPerCloud:64,phaseBits:6,layout:"grid",distribution:"volume"})')
            assert status()['dynamics']['hasState'] is False, status()['dynamics']
            activate_tool('dynamics')
            observed_snapshot(576, 0)
            assert not warnings, warnings
            print('GG_CLOUD_DYNAMICS:' + json.dumps({
                'status':'PASS','scenario':scenario,'logic':logic,'comparison':comparison,
                'sceneReadoutVerified':True,'legacyPayloadAndRootPreserved':True,
                'cpuFieldDirectGroupedEqual':scenario == 'dynamics',
                'nativeReceipts':host.gpu_receipts,'cleanup':cleanup,'mainRestarted':False,
                'scope':'Rendered world coordinates are observed after actual executed discrete steps. GPU timing excludes independent CPU/backend verification; CPU scenario uses no native GPU jobs.',
            }), flush=True)
            print('PASS ' + scenario, flush=True)
            return

        if scenario == 'volume':
            # Inspect the actual page/model rather than treating a screen
            # animation or the number of derived pairs as a capacity proof.
            assert initial['pairCount'] == 2304 * 2303 // 2, initial
            center = initial['motion']['centerCloud']
            assert center == 8, initial['motion']
            assert browser_json('document.getElementById("layout").value') == 'central'
            assert browser_json('document.getElementById("distribution").value') == 'volume'
            assert browser_json('document.getElementById("pair-count").textContent').strip()

            def observed(time):
                value = browser_json('window.ggRelationCloud.observeState(' + str(time) + ')')
                assert value['time'] == time, value
                assert len(value['centers']) == 9 * 3 and len(value['frames']) == 9 * 9, value
                assert len(value['selectedPosition']) == 3, value
                assert 'positions' not in value, 'Inspection must not retain full point snapshots'
                return value

            start = observed(0)
            evolved = observed(2)
            central_start = start['centers'][center * 3:center * 3 + 3]
            central_end = evolved['centers'][center * 3:center * 3 + 3]
            assert max(abs(x) for x in central_start) < 1e-6, central_start
            assert max(abs(a - b) for a, b in zip(central_start, central_end)) < 1e-6
            assert max(abs(a - b) for a, b in zip(start['centers'][:3], evolved['centers'][:3])) > 1e-3
            assert max(abs(a - b) for a, b in zip(start['frames'][:9], evolved['frames'][:9])) > 1e-3

            # Sample real point-to-center radii, so selecting "volume" alone
            # cannot pass while leaving every point on the former outer shells.
            sampled_radii = []
            for index in (0, 17, 93, 191, 255):
                browser_json('window.ggRelationCloud.select(' + str(index) + ')')
                sampled = observed(0)
                sampled_radii.append(sum((a - b) ** 2 for a, b in
                    zip(sampled['selectedPosition'], sampled['centers'][:3])) ** .5)
            assert min(sampled_radii) < .75 and max(sampled_radii) > .8, sampled_radii
            assert max(sampled_radii) <= 1.00001 and max(sampled_radii) - min(sampled_radii) > .25, sampled_radii

            # The selected cloud's visible controls change all three spin and
            # orbit components. Holding the observation time fixed isolates
            # the parameter edit from the existing point phase motion.
            source, target, sample_time = 0, center * 256 + 15, 1.75
            browser_json('window.ggRelationCloud.select(0)')
            before_pair = browser_json('window.ggRelationCloud.relation(' + str(source) + ','
                                      + str(target) + ',' + str(sample_time) + ')')
            browser_json('''(() => {
                for (const [prefix,values] of [['spin',[.31,-.27,.19]],['orbit',[-.13,.17,.23]]])
                    for (let i=0;i<3;i++) document.getElementById(prefix+'-'+['x','y','z'][i]).value=values[i];
                document.getElementById('pair-target').value=''' + str(target) + ''';
                document.getElementById('pair-target').dispatchEvent(new Event('change',{bubbles:true}));
                return true;
            })()''')
            activate_tool('point')
            click_dom('#apply-motion')
            edited_motion = status()['motion']
            for key, expected in [('spin', [.31, -.27, .19]), ('orbit', [-.13, .17, .23])]:
                assert max(abs(a - b) for a, b in zip(edited_motion[key][:3], expected)) < 1e-6, edited_motion
            after_pair = browser_json('window.ggRelationCloud.relation(' + str(source) + ','
                                     + str(target) + ',' + str(sample_time) + ')')
            assert len(after_pair['displacement']) == 3 and after_pair['distance'] > 0, after_pair
            assert abs(sum(x * x for x in after_pair['displacement']) ** .5 - after_pair['distance']) < 1e-5
            assert max(abs(a - b) for a, b in zip(before_pair['displacement'], after_pair['displacement'])) > 1e-3
            assert browser_json('document.getElementById("pair-info").textContent').strip()

            # Compare the public pair query against independently observed
            # endpoint positions at the same time, with no hidden truth labels.
            source_position = observed(sample_time)['selectedPosition']
            browser_json('window.ggRelationCloud.select(' + str(target) + ')')
            target_position = observed(sample_time)['selectedPosition']
            expected_displacement = [b - a for a, b in zip(source_position, target_position)]
            assert max(abs(a - b) for a, b in zip(after_pair['displacement'], expected_displacement)) < 2e-5
            browser_json('window.ggRelationCloud.select(0)')

            payload = 'Volymmoln med fri XYZ-rörelse: åäö 🌀'
            browser_json('window.ggRelationCloud.writeData(' + json.dumps(payload) + ',"utf8",0)')
            browser_json('window.ggRelationCloud.writeData("Mittreferens","utf8",' + str(center) + ')')
            for when in (0, 31.25, 3598):
                read = browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:' + str(when) + '})')
                assert read['status'] == 'PASS' and read['text'] == payload, read
            central_read = browser_json('window.ggRelationCloud.readData({cloud:' + str(center) + ',noise:0,time:31.25})')
            assert central_read['status'] == 'PASS' and central_read['text'] == 'Mittreferens', central_read

            # A compact package must authenticate and restore motion as well
            # as point data. Compare actual later geometry, not only metadata.
            pose_before_pack = observed(33.25)
            packed = browser_async('window.ggRelationCloud.pack()')
            assert packed['ok'], packed
            saved_root = packed['value']['root']
            motion_before_pack = status()['motion']
            compact = browser_json('JSON.parse(document.getElementById("bundle").value)')
            assert compact['schema'] == 'gg.relation-cloud.archive.v1' and compact['root'] == saved_root, compact.get('schema')
            browser_json('window.ggRelationCloud.setMotion(0,{spin:[-.12,.08,.42],orbit:[.21,-.16,.09]})')
            changed = browser_async('window.ggRelationCloud.pack()')
            assert changed['ok'] and changed['value']['root'] != saved_root, changed
            restored = browser_async('window.ggRelationCloud.restore(' + json.dumps(compact) + ')')
            assert restored['ok'] and status()['root'] == saved_root, restored
            assert status()['motion'] == motion_before_pack, status()['motion']
            assert observed(33.25) == pose_before_pack
            assert browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:47})')['text'] == payload

            # The real local Python store must accept the versioned model;
            # destroying the page prevents an in-memory pose sidecar masking
            # an incomplete persistence path.
            saved = browser_async('window.ggRelationCloud.saveLocal()')
            assert saved['ok'] and saved['value']['root'] == saved_root, saved
            root.setProperty('experiment', 'relations')
            wait_for(lambda: item('gameEngineCloudLab') is None, 'Volume test did not release its browser')
            root.setProperty('experiment', 'cloud')
            cloud = wait_for(lambda: item('gameEngineCloudLab'), 'Volume replacement browser was missing')
            wait_for(lambda: cloud.property('ready'), 'Volume replacement browser did not become ready')
            wait_model_lookup()
            fresh = status()
            assert fresh['pointCount'] == 2304 and fresh['clouds'] == 9 and fresh['root'] is None, fresh
            loaded = browser_async('window.ggRelationCloud.loadLocal(' + json.dumps(saved_root) + ')')
            assert loaded['ok'] and status()['root'] == saved_root, loaded
            assert status()['motion'] == motion_before_pack, status()['motion']
            assert observed(33.25) == pose_before_pack
            assert browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:47})')['text'] == payload

            # Imported valid geometry can be much larger than the default
            # unit clouds. Copying that content must rebuild shells, orbit
            # envelopes and raycast/culling bounds for the destination too.
            imported = browser_async('''(async()=>{
                const C=await import(new URL('RelationCloudMath.js',document.baseURI).href);
                const M=await import(new URL('RelationCloudMerkle.js',document.baseURI).href);
                const model=C.createModel({clouds:9,pointsPerCloud:8,phaseBits:6,
                    layout:'central',distribution:'volume'});
                model.radii.fill(8,64,72);model.heights.fill(0,64,72);
                return await window.ggRelationCloud.restore(await M.packModel(model));
            })()''')
            assert imported['ok'], imported
            before_copy = status()['viewBounds']
            assert abs(before_copy['cloudRadii'][8] - 8) < 1e-6, before_copy
            assert before_copy['cloudRadii'][0] < 1, before_copy
            browser_json('window.ggRelationCloud.select(64)')
            duplicate = browser_json('window.ggRelationCloud.duplicate()')
            assert duplicate == {'source': 8, 'destination': 0}, duplicate
            after_copy = status()['viewBounds']
            assert abs(after_copy['cloudRadii'][0] - 8) < 1e-6, after_copy
            assert after_copy['radius'] > before_copy['radius'] + 1, (before_copy, after_copy)
            browser_json('window.ggRelationCloud.select(0)')
            future_copy = observed(33.25)['selectedPosition']
            from_bound_center = sum((a - b) ** 2 for a, b in
                zip(future_copy, after_copy['center'])) ** .5
            assert from_bound_center <= after_copy['radius'], (from_bound_center, after_copy)
            copied_read = browser_json('window.ggRelationCloud.readback({noise:0,time:33.25})')
            assert copied_read['bitErrors'] == 0 and copied_read['symbolErrors'] == 0, copied_read

            # Legacy placement remains a real selectable path. configure()
            # consumes these controls when layout/distribution are omitted.
            browser_json('''(() => {
                document.getElementById('layout').value='grid';
                document.getElementById('distribution').value='shell';
                return true;
            })()''')
            legacy = browser_json('window.ggRelationCloud.configure({clouds:8,pointsPerCloud:256,phaseBits:6})')
            assert legacy['pointCount'] == 2048 and legacy['clouds'] == 8, legacy
            assert browser_json('document.getElementById("layout").value') == 'grid'
            assert browser_json('document.getElementById("distribution").value') == 'shell'
            assert browser_json('window.ggRelationCloud.readback({noise:0,time:31})')['bitErrors'] == 0
            assert not warnings, warnings
            print('GG_CLOUD_VOLUME:' + json.dumps({
                'status': 'PASS', 'defaultPointCount': initial['pointCount'],
                'pairCount': initial['pairCount'], 'motionRoundtrip': True,
                'duplicatedBoundsRefresh': True, 'mainRestarted': False,
            }), flush=True)
            print('PASS volume', flush=True)
            return

        if scenario == 'load-real':
            # Explicit optional load experiment; no product defaults, limits,
            # version or live Main state are modified. Payloads stay in this
            # owned isolated page. All reported pack times come from the page.
            load = browser_async(r'''(async()=>{
                const A=window.ggRelationCloud;
                const configurations=[
                    {clouds:8,pointsPerCloud:256,phaseBits:6,layout:'grid',distribution:'shell'},
                    {clouds:4,pointsPerCloud:2048,phaseBits:6,layout:'grid',distribution:'shell'},
                    {clouds:4,pointsPerCloud:2048,phaseBits:12,layout:'grid',distribution:'shell'}
                ];
                const stats=values=>{
                    const sorted=[...values].sort((a,b)=>a-b);
                    return {median:sorted[Math.floor(sorted.length/2)],min:sorted[0],max:sorted.at(-1),trials:values.length};
                };
                const rows=[];
                for(const config of configurations){
                    A.configure(config);
                    const bytesPerCloud=Math.floor(config.pointsPerCloud*(config.phaseBits+2)/8)-12;
                    let state=20261203;const expectedPayloads=[];
                    for(let c=0;c<config.clouds;c++){
                        let hex='';
                        for(let i=0;i<bytesPerCloud;i++){
                            state^=state<<13;state^=state>>>17;state^=state<<5;
                            hex+=(state&255).toString(16).padStart(2,'0');
                        }
                        expectedPayloads.push(hex);A.writeData(hex,'hex',c);
                    }
                    const before=A.status();
                    let referenceRoot=null;const cpu=[],warmCpu=[];
                    for(let i=0;i<3;i++){
                        A.clearPackCache();let started=performance.now();const bundle=await A.pack();
                        const elapsed=performance.now()-started;
                        referenceRoot??=bundle.root;
                        if(bundle.root!==referenceRoot)throw Error('LOAD_CPU_ROOT_CHANGED');
                        cpu.push(elapsed);
                        started=performance.now();await A.pack();warmCpu.push(performance.now()-started);
                    }
                    A.clearPackCache();
                    let started=performance.now();const first=await A.packGpu(),firstMs=performance.now()-started;
                    if(first.status!=='PASS'||first.root!==referenceRoot||first.batches.length!==2)
                        throw Error('LOAD_GPU_COLD_FAILED');
                    const gpu=[],warmGpu=[],warmBatches=[];
                    let last=first;
                    for(let i=0;i<3;i++){
                        A.clearPackCache();started=performance.now();last=await A.packGpu();
                        const elapsed=performance.now()-started;
                        if(last.status!=='PASS'||last.root!==referenceRoot)throw Error('LOAD_GPU_ROOT_CHANGED');
                        gpu.push(elapsed);started=performance.now();const warm=await A.packGpu();
                        const warmElapsed=performance.now()-started;
                        if(warm.status!=='PASS'||warm.root!==referenceRoot)throw Error('LOAD_WARM_ROOT_CHANGED');
                        warmGpu.push(warmElapsed);warmBatches.push(warm.batches.length);
                    }
                    const readBegan=performance.now();let decodedBytes=0;
                    for(let c=0;c<config.clouds;c++){
                        const result=A.readData({cloud:c,noise:0,time:37.125});
                        if(result.status!=='PASS'||result.length!==bytesPerCloud
                            ||result.hex.replace(/\s/g,'')!==expectedPayloads[c])throw Error('LOAD_FRAME_READ_FAILED');
                        decodedBytes+=result.length;
                    }
                    rows.push({configuration:config,payloadBytes:bytesPerCloud*config.clouds,
                        payloadBytesPerCloud:bytesPerCloud,decodedBytes,readAllMs:performance.now()-readBegan,
                        modelBytes:before.bytes,renderBytes:before.renderBytes,
                        cpuColdRecordCacheMs:stats(cpu),cpuWarmRecordCacheMs:stats(warmCpu),
                        gpuFirstPackMs:firstMs,gpuWarmDeviceColdRecordCacheMs:stats(gpu),
                        gpuWarmRecordCacheMs:stats(warmGpu),warmGpuBatchCounts:warmBatches,
                        gpuInputBytes:last.inputBytes,adapter:first.batches[0].adapter,
                        finalGpuStages:last.batches.map(x=>({messageCount:x.messageCount,inputBytes:x.inputBytes,
                            timings:x.timings,gpuTimingResolved:x.gpuTimingResolved})),
                        cache:A.status().packCache,rootsMatch:true});
                }
                await A.releaseGpu();
                return {status:'PASS',cases:rows,renderingScope:'Qt SwiftShader rendering; installed Chromium actual GPU computation.',
                    timingScope:'Identical outer performance.now boundaries around await pack()/packGpu(), including their UI/finally work; stage times separate. Qt exec releases GIL. Device startup separate from warm-device cache misses. Three trials descriptive, not a population benchmark.'};
            })()''', seconds=90)
            assert load['ok'] and load['value']['status']=='PASS', load
            cleanup=host.gpu_session.request('resident')
            assert cleanup['status']=='IDLE' and cleanup.get('controller_scratch_cleaned'), cleanup
            result={**load['value'],'cleanup':cleanup}
            assert not warnings,warnings
            print('GG_CLOUD_LOAD:'+json.dumps(result),flush=True)
            print('PASS load-real',flush=True)
            return

        if scenario == 'gpu-real':
            # Optional manual hardware acceptance, deliberately absent from
            # default unit-test discovery. The Qt view uses SwiftShader for
            # rendering; the native session's separate installed Chromium
            # receives no software-forcing flags and must report real hardware.
            assert not host.gpu_requests, host.gpu_requests
            browser_json('window.ggRelationCloud.configure({clouds:2,pointsPerCloud:128,phaseBits:6,layout:"grid",distribution:"shell"})')
            payload = 'Verklig GPU-rundtur: åäö 🌀'
            browser_json('window.ggRelationCloud.writeData(' + json.dumps(payload) + ',"utf8",0)')
            browser_json('window.ggRelationCloud.writeData("Moln två","utf8",1)')
            original = browser_async('window.ggRelationCloud.pack()')
            assert original['ok'], original
            activate_tool('merkle')
            browser_json('window.ggRelationCloud.clearPackCache()')
            cold_pack = browser_async('window.ggRelationCloud.packGpu()')
            assert cold_pack['ok'] and cold_pack['value']['status'] == 'PASS', cold_pack
            cold_pack = cold_pack['value']
            assert cold_pack['root'] == original['value']['root'] and len(cold_pack['batches']) == 2, cold_pack
            assert cold_pack['metrics']['hashedRecords'] == 3 and cold_pack['metrics']['reusedRecords'] == 0, cold_pack
            hash_starts = len(host.gpu_hash_requests)
            warm_pack = browser_async('window.ggRelationCloud.packGpu()')
            assert warm_pack['ok'] and warm_pack['value']['status'] == 'PASS', warm_pack
            warm_pack = warm_pack['value']
            assert warm_pack['root'] == original['value']['root'] and not warm_pack['batches'], warm_pack
            assert warm_pack['metrics']['hashedRecords'] == 0 and warm_pack['metrics']['reusedRecords'] == 3, warm_pack
            assert len(host.gpu_hash_requests) == hash_starts
            assert status()['lastPack']['compactReused'], status()['lastPack']

            # Change one late, unused payload-padding point, then only its
            # carrier pose. Both return exactly to the original typed state.
            original_symbol = browser_json('window.ggRelationCloud.select(255)')
            browser_json('window.ggRelationCloud.edit(' + str((original_symbol['phase'] + 1) % 64)
                         + ',' + str(original_symbol['rate']) + ')')
            edited_pack = browser_async('window.ggRelationCloud.packGpu()')
            assert edited_pack['ok'], edited_pack
            edited_pack = edited_pack['value']
            assert edited_pack['metrics']['hashedRecords'] == 2 and edited_pack['metrics']['reusedRecords'] == 1, edited_pack
            assert [batch['messageCount'] for batch in edited_pack['batches']] == [1, 1], edited_pack
            edited_reference = browser_async('window.ggRelationCloud.pack()')['value']
            assert edited_pack['root'] == edited_reference['root']
            carrier_rate = original_symbol['carrierRate']
            browser_json('''(() => {
                const field=document.getElementById('carrier');
                field.value=''' + json.dumps(str(carrier_rate + .125)) + ''';
                field.dispatchEvent(new Event('change',{bubbles:true}));return true;
            })()''')
            posed_pack = browser_async('window.ggRelationCloud.packGpu()')
            assert posed_pack['ok'], posed_pack
            posed_pack = posed_pack['value']
            assert posed_pack['metrics']['hashedRecords'] == 1 and posed_pack['metrics']['reusedRecords'] == 2, posed_pack
            assert len(posed_pack['batches']) == 1 and posed_pack['batches'][0]['messageCount'] == 1, posed_pack
            pose_reference = browser_async('window.ggRelationCloud.pack()')['value']
            assert posed_pack['root'] == pose_reference['root']
            browser_json('''(() => {
                const field=document.getElementById('carrier');
                field.value=''' + json.dumps(str(carrier_rate)) + ''';
                field.dispatchEvent(new Event('change',{bubbles:true}));return true;
            })()''')
            browser_json('window.ggRelationCloud.edit(' + str(original_symbol['phase'])
                         + ',' + str(original_symbol['rate']) + ')')
            hash_starts = len(host.gpu_hash_requests)
            reverted_pack = browser_async('window.ggRelationCloud.packGpu()')
            assert reverted_pack['ok'], reverted_pack
            reverted_pack = reverted_pack['value']
            assert reverted_pack['root'] == original['value']['root'] and not reverted_pack['batches'], reverted_pack
            assert len(host.gpu_hash_requests) == hash_starts
            assert browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')['text'] == payload
            activate_tool('program')
            browser_json('''(() => {
                document.getElementById('program-input').value='ADD 1 2\\nXOR 2 1';
                return true;
            })()''')
            click_dom('#gpu-run')
            wait_for(lambda: len(program_requests()) == 1, 'Real GPU job was not explicitly admitted')
            try:
                wait_for(lambda: not status()['busy'], 'Real GPU program did not finish', 45)
            except AssertionError:
                # Stack locations and bounded protocol metadata explain hangs
                # without logging input words, payloads, roots or browser URLs.
                import faulthandler
                faulthandler.dump_traceback(all_threads=True)
                native = host.gpu_session.status()
                print('GPU_HANG_META:' + json.dumps({
                    'nativeStatus': native.get('status'), 'nativeError': native.get('error'),
                    'nativeResident': host.gpu_session.request('resident'),
                    'frontendBusy': status().get('busy'),
                    'frontendGpu': status().get('lastGpu'),
                    'lastActions': host.gpu_actions[-10:],
                }), flush=True)
                raise
            forward = status().get('lastGpu') or {}
            assert forward.get('status') == 'PASS', forward
            assert forward['schema'] == 'gg.cloud-gpu.result.v1', forward
            assert forward['adapter']['fallback'] is False, forward['adapter']
            assert forward['adapter']['vendor'], forward['adapter']
            assert forward['backendVerified'] and forward['backendMismatches'] == 0, forward
            assert forward['residentDuringProgram'] and forward['hostTransfersBetweenSteps'] == 0, forward
            assert forward['gpuStateBytes'] == 2 * 128 * 4, forward
            assert forward['correctness']['mismatches'] == 0, forward['correctness']
            assert forward['correctness']['inverseMismatches'] == 0, forward['correctness']
            assert forward['persistentSession'] and forward['residentAfterProgram'], forward
            assert not forward['stateReused'] and forward['uploadCount'] == 1, forward
            assert status()['gpuResidency']['resident'], status()
            assert status()['historyDepth'] == 1, status()
            activate_tool('merkle')
            click_dom('#pack-gpu')
            changed_hash = wait_for(lambda: status().get('lastHash')
                if (status().get('lastHash') or {}).get('status') == 'PASS' else None,
                'Real GPU Merkle packing of program output did not finish', 45)
            changed = browser_async('window.ggRelationCloud.pack()')
            assert changed['ok'] and changed['value']['root'] != original['value']['root'], changed
            assert changed_hash['root'] == changed['value']['root'], changed_hash
            assert changed_hash['nodeCount'] == changed['value']['stats']['nodeCount'], changed_hash
            changed_nodes = browser_json('Object.keys(JSON.parse(document.getElementById("bundle").value).nodes).sort()')
            assert changed_nodes == sorted(changed['value']['nodes']), 'GPU changed-state node addresses differ from CPU'
            assert len(changed_hash['batches']) == 2, changed_hash
            assert all(batch['backendVerified'] and batch['correctness']['mismatches'] == 0
                       and batch['borrowedComputeDevice'] and batch['gpuStateBytes'] == 1024
                       for batch in changed_hash['batches']), changed_hash
            assert status()['historyDepth'] == 1, status()
            activate_tool('program')
            click_dom('#undo-program')
            wait_for(lambda: len(program_requests()) == 2 and not status()['busy'],
                     'Real GPU inverse did not finish', 45)
            inverse = status().get('lastGpu') or {}
            assert inverse.get('status') == 'PASS' and program_requests()[-1]['inverse'], inverse
            assert inverse['adapter']['fallback'] is False, inverse['adapter']
            assert inverse['correctness']['mismatches'] == 0, inverse['correctness']
            assert inverse['correctness']['inverseMismatches'] == 0, inverse['correctness']
            assert inverse['persistentSession'] and inverse['residentAfterProgram'], inverse
            assert inverse['stateReused'] and inverse['uploadCount'] == 0, inverse
            assert inverse['sessionRuns'] == 2 and inverse['cumulativeUploads'] == 1, inverse
            assert inverse['timings']['uploadMs'] == 0 and inverse['timings']['adapterMs'] == 0, inverse
            assert status()['historyDepth'] == 0, status()
            decoded = browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert decoded['status'] == 'PASS' and decoded['text'] == payload, decoded
            activate_tool('merkle')
            click_dom('#pack-gpu')
            restored_hash = wait_for(lambda: status().get('lastHash')
                if (status().get('lastHash') or {}).get('status') == 'PASS' else None,
                'Real GPU Merkle packing after inverse did not finish', 45)
            assert restored_hash['root'] == original['value']['root'], restored_hash
            assert restored_hash['batches'] == [] and restored_hash['metrics']['hashedRecords'] == 0, restored_hash
            restored = browser_async('window.ggRelationCloud.pack()')
            assert restored['ok'] and restored['value']['root'] == original['value']['root'], restored
            restored_nodes = browser_json('Object.keys(JSON.parse(document.getElementById("bundle").value).nodes).sort()')
            assert restored_nodes == sorted(original['value']['nodes']), 'GPU restored node addresses differ from CPU'
            program_receipts = [row for row in host.gpu_receipts if row['schema'] == 'gg.cloud-gpu.result.v1']
            hash_receipts = [row for row in host.gpu_receipts if row['schema'] == 'gg.cloud-gpu.hash-result.v1']
            assert len(program_receipts) == 2 and all(row['residentAfterProgram'] for row in program_receipts), program_receipts
            assert len(hash_receipts) == 7 and all(row['residentAfterJob'] for row in hash_receipts), hash_receipts
            activate_tool('program')
            assert browser_json('!document.getElementById("gpu-release").disabled')
            click_dom('#gpu-release')
            wait_for(lambda: not status()['gpuResidency']['resident'], 'Real GPU release was not reflected')
            wait_for(lambda: host.gpu_session.request('resident')['status'] == 'IDLE',
                     'Real GPU resident runtime did not release', 20)
            released = host.gpu_session.request('resident')
            assert released.get('controller_scratch_cleaned'), released
            assert released.get('controller_scratch_bytes_reclaimed', 0) > 0, released
            wait_for(lambda: not status()['busy'], 'Real GPU release did not finish in the client')
            after_release = browser_async('window.ggRelationCloud.pack()')
            assert after_release['ok'] and after_release['value']['root'] == original['value']['root'], after_release
            assert browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')['text'] == payload
            assert not warnings, warnings
            print('GG_CLOUD_GPU_E2E:' + json.dumps({
                'status': 'PASS', 'adapter': forward['adapter'], 'programJobs': 2,
                'pointsPerCloud': 128, 'clouds': 2, 'phaseBits': 6,
                'gpuStateBytes': forward['gpuStateBytes'], 'sameMerkleRootAfterInverse': True,
                'unicodePayloadRecovered': True, 'mismatches': 0, 'inverseAuditMismatches': 0,
                'residentDuringProgram': True, 'hostTransfersBetweenSteps': 0,
                'residentBetweenPrograms': True, 'uploadCounts': [forward['uploadCount'], inverse['uploadCount']],
                'sessionRuns': inverse['sessionRuns'], 'cumulativeUploads': inverse['cumulativeUploads'],
                'stateReused': inverse['stateReused'], 'explicitReleasePreservedData': True,
                'forwardTimings': forward['timings'], 'inverseTimings': inverse['timings'],
                'forwardClientJobMs': forward['clientJobMs'], 'inverseClientJobMs': inverse['clientJobMs'],
                'hashPacking': {'status': 'PASS', 'batches': len(hash_receipts),
                    'nodeAddressesMatchCpu': True, 'rootsMatchCpu': True, 'programStatePreserved': True,
                    'changedState': {key: changed_hash[key] for key in ('nodeCount', 'inputBytes', 'packMs')},
                    'restoredState': {key: restored_hash[key] for key in ('nodeCount', 'inputBytes', 'packMs')},
                    'batchMetadata': changed_hash['batches'] + restored_hash['batches']},
                'incrementalPacking': {
                    'status': 'PASS', 'hashBatchCounts': [len(value['batches']) for value in (
                        cold_pack, warm_pack, edited_pack, posed_pack, reverted_pack, changed_hash, restored_hash)],
                    'hashRecordCounts': [value['metrics']['hashedRecords'] for value in (
                        cold_pack, warm_pack, edited_pack, posed_pack, reverted_pack, changed_hash, restored_hash)],
                    'cold': {key: cold_pack[key] for key in ('packMs', 'inputBytes', 'metrics')},
                    'warm': {key: warm_pack[key] for key in ('packMs', 'inputBytes', 'metrics')},
                    'pointEdit': {key: edited_pack[key] for key in ('packMs', 'inputBytes', 'metrics')},
                    'poseEdit': {key: posed_pack[key] for key in ('packMs', 'inputBytes', 'metrics')},
                    'reverted': {key: reverted_pack[key] for key in ('packMs', 'inputBytes', 'metrics')},
                    'sameRootAfterRevert': True, 'sameRootsAsCpu': True,
                    'cache': status()['packCache'],
                },
                'gpuTimingResolved': forward['gpuTimingResolved'],
                'controllerScratchCleaned': True,
                'controllerScratchBytesReclaimed': released['controller_scratch_bytes_reclaimed'],
                'renderingScope': 'Qt view SwiftShader; actual compute uses separate installed Chromium hardware adapter.',
            }), flush=True)
            print('PASS gpu-real', flush=True)
            return

        if scenario == 'gpu':
            # This exercises actual controls and WebChannel while an independent
            # scalar host fixture supplies the finite worker protocol. Separate
            # hardware tests establish GPU execution and timing validity.
            assert 'start' not in host.gpu_actions, host.gpu_actions
            browser_json('window.ggRelationCloud.configure({clouds:3,pointsPerCloud:128,phaseBits:6,layout:"grid",distribution:"shell"})')
            text = 'GPU-rundtur: åäö 🌀'
            browser_json('window.ggRelationCloud.writeData(' + json.dumps(text) + ',"utf8",0)')
            browser_json('window.ggRelationCloud.writeData("Det andra molnet","utf8",1)')
            original = browser_async('window.ggRelationCloud.pack()')
            assert original['ok'], original
            original_root = original['value']['root']
            for tool in ('data', 'merkle', 'program'):
                activate_tool(tool)
            assert 'start' not in host.gpu_actions, host.gpu_actions
            browser_json('''(() => {
                document.getElementById('program-input').value='ADD 1 2\\nXOR 2 3';
                return true;
            })()''')
            click_dom('#gpu-run')
            forward = wait_for(lambda: status().get('lastGpu')
                               if (status().get('lastGpu') or {}).get('status') == 'PASS' else None,
                               'Explicit GPU program did not finish', 8)
            assert forward['status'] == 'PASS', forward
            assert forward['persistentSession'] and forward['residentAfterProgram'], forward
            assert not forward['stateReused'] and forward['uploadCount'] == 1, forward
            assert status()['gpuResidency']['resident'], status()
            assert status()['historyDepth'] == 1, status()
            assert len(host.gpu_requests) == 1 and not host.gpu_requests[0]['inverse'], host.gpu_requests
            changed = browser_async('window.ggRelationCloud.pack()')
            assert changed['ok'] and changed['value']['root'] != original_root, changed
            click_dom('#undo-program')
            wait_for(lambda: len(host.gpu_requests) == 2 and not status()['busy'],
                     'GPU inverse did not finish', 8)
            assert host.gpu_requests[-1]['inverse'], host.gpu_requests
            inverse = status()['lastGpu']
            assert inverse['stateReused'] and inverse['uploadCount'] == 0, inverse
            assert inverse['sessionRuns'] == 2 and inverse['cumulativeUploads'] == 1, inverse
            assert status()['historyDepth'] == 0, status()
            restored = browser_async('window.ggRelationCloud.pack()')
            assert restored['ok'] and restored['value']['root'] == original_root, restored
            decoded = browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert decoded['status'] == 'PASS' and decoded['text'] == text, decoded

            # A manual write invalidates retained GPU data, even when it writes
            # the same bytes. The next explicit run must start from a fresh upload.
            browser_json('window.ggRelationCloud.writeData(' + json.dumps(text) + ',"utf8",0)')
            wait_for(lambda: host.gpu_resident_words is None, 'Manual write did not release stale GPU state')
            assert not status()['gpuResidency']['resident'], status()
            assert status()['historyDepth'] == 0, status()
            fresh = browser_async('window.ggRelationCloud.executeGpuProgram([{operation:"ADD",source:0,target:1}])')
            assert fresh['ok'] and fresh['value']['status'] == 'PASS', fresh
            assert not fresh['value']['stateReused'] and fresh['value']['uploadCount'] == 1, fresh
            retained_root = browser_async('window.ggRelationCloud.pack()')['value']['root']
            assert status()['historyDepth'] == 1, status()

            # Explicit release preserves the synchronized CPU state and inverse
            # schedule. Undo then legitimately uploads that CPU copy again.
            assert browser_json('!document.getElementById("gpu-release").disabled')
            click_dom('#gpu-release')
            wait_for(lambda: host.gpu_resident_words is None and not status()['gpuResidency']['resident'],
                     'Visible release did not clear retained GPU state')
            wait_for(lambda: not status()['busy'], 'Visible release did not finish in the client')
            assert browser_json('document.getElementById("gpu-release").disabled')
            assert status()['historyDepth'] == 1, status()
            assert browser_async('window.ggRelationCloud.pack()')['value']['root'] == retained_root
            decoded = browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert decoded['status'] == 'PASS' and decoded['text'] == text, decoded
            undo = browser_async('window.ggRelationCloud.undoProgram()')
            assert undo['ok'] and undo['value']['status'] == 'PASS', undo
            assert not undo['value']['stateReused'] and undo['value']['uploadCount'] == 1, undo
            assert status()['historyDepth'] == 0, status()
            assert browser_async('window.ggRelationCloud.pack()')['value']['root'] == original_root

            # The lightweight status poll reflects native lease expiry without
            # starting a program or modifying the CPU copy.
            start_count = len(host.gpu_requests)
            host.gpu_resident_words = host.gpu_resident_shape = None
            host.gpu_runtime_ready = False
            host.gpu_runs = host.gpu_uploads = 0
            wait_for(lambda: not status()['gpuResidency']['resident'],
                     'Native expiry did not clear visible GPU retention', 4)
            assert browser_json('document.getElementById("gpu-release").disabled')
            assert len(host.gpu_requests) == start_count
            assert browser_async('window.ggRelationCloud.pack()')['value']['root'] == original_root

            # Hiding an idle view releases its live device too. No background
            # program starts when the same view becomes visible again.
            fresh = browser_async('window.ggRelationCloud.executeGpuProgram([{operation:"ADD",source:0,target:1}])')
            assert fresh['ok'] and fresh['value']['status'] == 'PASS', fresh
            undo = browser_async('window.ggRelationCloud.undoProgram()')
            assert undo['ok'] and undo['value']['status'] == 'PASS', undo
            assert undo['value']['stateReused'] and undo['value']['uploadCount'] == 0, undo
            start_count = len(host.gpu_requests)
            root.setProperty('paneLive', False)
            wait_for(lambda: host.gpu_resident_words is None and not status()['gpuResidency']['resident'],
                     'Hiding an idle view did not release resident state')
            root.setProperty('paneLive', True)
            wait_for(lambda: status()['active'] and not status()['busy'], 'Idle view did not resume')
            assert len(host.gpu_requests) == start_count
            assert browser_async('window.ggRelationCloud.pack()')['value']['root'] == original_root

            # A dishonest PASS with valid-width words must fail independent
            # frontend comparison, preserving every cloud and inverse history.
            host.gpu_mode = 'corrupt'
            rejected = browser_async('window.ggRelationCloud.executeGpuProgram([{operation:"ADD",source:0,target:1}])')
            assert not rejected['ok'] or rejected['value']['status'] != 'PASS', rejected
            unchanged = browser_async('window.ggRelationCloud.pack()')
            assert unchanged['ok'] and unchanged['value']['root'] == original_root, unchanged
            assert status()['historyDepth'] == 0, status()

            # The visible cancel control is enabled only for the admitted job.
            # The fixture returns a late PASS from cancel to exercise the race.
            host.gpu_mode = 'late'
            explicit_starts = len(host.gpu_requests)
            browser_json('''(() => {
                window.__gpuExplicitCancel={done:false};
                window.ggRelationCloud.executeGpuProgram([{operation:'ADD',source:0,target:1}])
                  .then(value=>{window.__gpuExplicitCancel={done:true,ok:true,value};},
                        error=>{window.__gpuExplicitCancel={done:true,ok:false,error:String(error.message||error)};});
                return true;
            })()''')
            wait_for(lambda: len(host.gpu_requests) > explicit_starts, 'Explicit cancel test was not admitted')
            assert browser_json('!document.getElementById("gpu-cancel").disabled')
            click_dom('#gpu-cancel')
            wait_for(lambda: browser_json('window.__gpuExplicitCancel.done'),
                     'Visible GPU cancel button did not finish its job', 8)
            assert not status()['busy'], status()
            assert browser_json('document.getElementById("gpu-cancel").disabled')
            cancelled_root = browser_async('window.ggRelationCloud.pack()')
            assert cancelled_root['ok'] and cancelled_root['value']['root'] == original_root, cancelled_root

            # Hide during an admitted job. A PASS arriving from cancel itself
            # is ignored, so the CPU display shadow retains its prior state.
            host.gpu_mode = 'late'
            starts = len(host.gpu_requests)
            browser_json('''(() => {
                window.__gpuLate={done:false};
                window.ggRelationCloud.executeGpuProgram([{operation:'ADD',source:0,target:1}])
                  .then(value=>{window.__gpuLate={done:true,ok:true,value};},
                        error=>{window.__gpuLate={done:true,ok:false,error:String(error.message||error)};});
                return true;
            })()''')
            wait_for(lambda: len(host.gpu_requests) > starts, 'GPU job was not explicitly admitted')
            root.setProperty('paneLive', False)
            wait_for(lambda: browser_json('window.__gpuLate.done'), 'Hidden GPU job did not cancel', 8)
            assert 'cancel' in host.gpu_actions, host.gpu_actions
            assert status()['historyDepth'] == 0, status()
            root.setProperty('paneLive', True)
            wait_for(lambda: status()['active'] and not status()['busy'], 'GPU client did not recover after cancellation')
            after_cancel = browser_async('window.ggRelationCloud.pack()')
            assert after_cancel['ok'] and after_cancel['value']['root'] == original_root, after_cancel
            host.gpu_mode = 'valid'
            last_starts = len(host.gpu_requests)
            root.setProperty('experiment', 'relations')
            wait_for(lambda: item('gameEngineCloudLab') is None, 'GPU test did not release its browser')
            root.setProperty('experiment', 'cloud')
            new_cloud = wait_for(lambda: item('gameEngineCloudLab'), 'GPU test browser did not reinitialize')
            wait_for(lambda: new_cloud.property('ready'), 'GPU test replacement browser was not ready')
            wait_model_lookup()
            assert len(host.gpu_requests) == last_starts, host.gpu_requests
            assert not warnings, warnings
            print('PASS gpu', flush=True)
            return

        if scenario == 'gpu-hash':
            # The real Qt controls/WebChannel are exercised against a Python
            # hashlib protocol fixture. Only gpu-real establishes hardware SHA.
            assert 'start' not in host.gpu_actions, host.gpu_actions
            browser_json('window.ggRelationCloud.configure({clouds:3,pointsPerCloud:128,phaseBits:6,layout:"grid",distribution:"shell"})')
            payload = 'Merkle via GPU: åäö 🌀'
            browser_json('window.ggRelationCloud.writeData(' + json.dumps(payload) + ',"utf8",0)')
            browser_json('window.ggRelationCloud.select(0)')
            browser_json('window.ggRelationCloud.duplicate()')
            original = browser_async('window.ggRelationCloud.pack()')
            assert original['ok'], original
            original_bundle = original['value']
            original_root = original_bundle['root']
            assert original_bundle['stats']['uniqueClouds'] == 2, original_bundle['stats']
            for tool in ('data', 'program', 'merkle'):
                activate_tool(tool)
            assert 'start' not in host.gpu_actions, host.gpu_actions
            # CPU packing shares the verified record cache. An explicit clear
            # forces this first GPU check to execute actual hash protocol jobs.
            prior_archive_text = browser_json('document.getElementById("bundle").value')
            click_dom('#clear-pack-cache')
            assert status()['packCache']['entries'] == 0, status()['packCache']
            assert browser_json('document.getElementById("bundle").value') == prior_archive_text
            click_dom('#pack-gpu')
            hashed = wait_for(lambda: status().get('lastHash')
                             if (status().get('lastHash') or {}).get('status') == 'PASS' else None,
                             'Explicit GPU Merkle packing did not finish', 8)
            assert hashed['root'] == original_root, hashed
            assert hashed['nodeCount'] == original_bundle['stats']['nodeCount'], hashed
            assert len(hashed['batches']) == 2, hashed
            assert [batch['messageCount'] for batch in hashed['batches']] == [2, 1], hashed
            assert hashed['metrics']['hashedRecords'] == 3 and hashed['metrics']['reusedRecords'] == 0, hashed
            assert hashed['metrics']['deduplicatedContentRecords'] == 1, hashed
            assert all(batch['correctness']['mismatches'] == 0 for batch in hashed['batches']), hashed
            assert status()['historyDepth'] == 0, status()
            assert status()['gpuResidency']['resident'] and status()['gpuResidency']['gpuStateBytes'] == 0, status()
            assert browser_json('document.getElementById("root-hash").textContent') == original_root
            gpu_archive = browser_json('JSON.parse(document.getElementById("bundle").value)')
            assert gpu_archive['root'] == original_root

            # Repeated unchanged requests reuse both verified addresses and the
            # privately retained compact archive, without starting GPU work.
            hash_starts = len(host.gpu_hash_requests)
            pack_samples = status()['dashboard']['totalPacks']
            cpu_samples = status()['dashboard']['totalOperations']
            host.gpu_hash_mode = 'unavailable'
            warm = browser_async('window.ggRelationCloud.packGpu()')
            assert warm['ok'] and warm['value']['root'] == original_root, warm
            assert warm['value']['batches'] == [] and len(host.gpu_hash_requests) == hash_starts, warm
            assert warm['value']['metrics']['hashedRecords'] == 0, warm
            assert warm['value']['metrics']['reusedRecords'] == 3, warm
            assert status()['lastPack']['compactReused'], status()['lastPack']
            assert status()['dashboard']['totalPacks'] == pack_samples + 1, status()['dashboard']
            assert status()['dashboard']['totalOperations'] == cpu_samples, status()['dashboard']
            assert status()['dashboard']['lastPack']['packMs'] == warm['value']['packMs'], status()['dashboard']
            assert status()['dashboard']['packCount'] <= 32
            assert browser_json('document.getElementById("pack-total-value").textContent').strip() != '—'
            assert status()['packCache']['serializedBytes'] <= status()['packCache']['maxBytes']
            host.gpu_hash_mode = 'valid'

            # An individual edit invalidates one content record plus manifest.
            original_symbol = browser_json('window.ggRelationCloud.inspect(0)')
            browser_json('window.ggRelationCloud.select(0)')
            browser_json('window.ggRelationCloud.edit(' + str((original_symbol['phase'] + 1) % 64)
                         + ',' + str(original_symbol['rate']) + ')')
            edited = browser_async('window.ggRelationCloud.packGpu()')
            assert edited['ok'] and edited['value']['root'] != original_root, edited
            assert edited['value']['metrics']['hashedRecords'] == 2, edited
            assert edited['value']['metrics']['reusedRecords'] == 2, edited
            assert [batch['messageCount'] for batch in edited['value']['batches']] == [1, 1], edited
            edited_bundle = browser_async('window.ggRelationCloud.pack()')['value']
            assert edited_bundle['root'] == edited['value']['root'], edited_bundle['stats']

            # A carrier pose affects the manifest, while all content addresses
            # remain reusable. Exact reversion can reuse the old root too.
            carrier_rate = original_symbol['carrierRate']
            browser_json('''(() => {
                const field=document.getElementById('carrier');
                field.value=''' + json.dumps(str(carrier_rate + .125)) + ''';
                field.dispatchEvent(new Event('change',{bubbles:true}));return true;
            })()''')
            posed = browser_async('window.ggRelationCloud.packGpu()')
            assert posed['ok'] and posed['value']['metrics']['hashedRecords'] == 1, posed
            assert posed['value']['metrics']['reusedRecords'] == 3, posed
            assert len(posed['value']['batches']) == 1 and posed['value']['batches'][0]['messageCount'] == 1, posed
            browser_json('''(() => {
                const field=document.getElementById('carrier');
                field.value=''' + json.dumps(str(carrier_rate)) + ''';
                field.dispatchEvent(new Event('change',{bubbles:true}));return true;
            })()''')
            browser_json('window.ggRelationCloud.edit(' + str(original_symbol['phase'])
                         + ',' + str(original_symbol['rate']) + ')')
            hash_starts = len(host.gpu_hash_requests)
            reverted = browser_async('window.ggRelationCloud.packGpu()')
            assert reverted['ok'] and reverted['value']['root'] == original_root, reverted
            assert reverted['value']['metrics']['hashedRecords'] == 0, reverted
            assert len(host.gpu_hash_requests) == hash_starts, {'before': hash_starts, 'after': len(host.gpu_hash_requests)}

            # The normal decoder/local store accept GPU-addressed archives.
            restored = browser_async('window.ggRelationCloud.restore(' + json.dumps(gpu_archive) + ')')
            assert restored['ok'], restored
            assert browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')['text'] == payload
            saved = browser_async('window.ggRelationCloud.saveLocal()')
            assert saved['ok'] and saved['value']['root'] == original_root, saved
            loaded = browser_async('window.ggRelationCloud.loadLocal(' + json.dumps(original_root) + ')')
            assert loaded['ok'], loaded
            assert browser_async('window.ggRelationCloud.pack()')['value']['root'] == original_root

            # GPU hash batches must not mutate a resident program's words or
            # change the program-only run/upload counters before its inverse.
            forward = browser_async('window.ggRelationCloud.executeGpuProgram([{operation:"ADD",source:0,target:1}])')
            assert forward['ok'] and forward['value']['status'] == 'PASS', forward
            changed = browser_async('window.ggRelationCloud.pack()')['value']
            before_words = list(host.gpu_resident_words)
            before_counters = (host.gpu_runs, host.gpu_uploads)
            browser_json('window.ggRelationCloud.clearPackCache()')
            assert host.gpu_resident_words == before_words and status()['historyDepth'] == 1
            packed = browser_async('window.ggRelationCloud.packGpu()')
            assert packed['ok'] and packed['value']['status'] == 'PASS', packed
            assert packed['value']['root'] == changed['root'], packed
            assert host.gpu_resident_words == before_words
            assert (host.gpu_runs, host.gpu_uploads) == before_counters
            assert status()['historyDepth'] == 1, status()
            inverse = browser_async('window.ggRelationCloud.undoProgram()')
            assert inverse['ok'] and inverse['value']['status'] == 'PASS', inverse
            assert inverse['value']['stateReused'] and inverse['value']['uploadCount'] == 0, inverse
            assert inverse['value']['sessionRuns'] == 2 and inverse['value']['cumulativeUploads'] == 1, inverse
            assert browser_async('window.ggRelationCloud.pack()')['value']['root'] == original_root
            assert browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')['text'] == payload

            # Bad valid-width hashes must never replace a previously verified
            # package, displayed root, inverse history or cloud geometry.
            prior_archive_text = browser_json('document.getElementById("bundle").value')
            browser_json('window.ggRelationCloud.clearPackCache()')
            host.gpu_hash_mode = 'corrupt'
            completed_packs = status()['dashboard']['totalPacks']
            wrong = browser_async('window.ggRelationCloud.packGpu()')
            assert not wrong['ok'] or wrong['value']['status'] != 'PASS', wrong
            assert browser_json('document.getElementById("bundle").value') == prior_archive_text
            assert browser_json('document.getElementById("root-hash").textContent') == original_root
            assert status()['historyDepth'] == 0, status()
            assert status()['packCache']['entries'] == 0, status()['packCache']
            assert status()['dashboard']['totalPacks'] == completed_packs, status()['dashboard']
            assert browser_async('window.ggRelationCloud.pack()')['value']['root'] == original_root

            browser_json('window.ggRelationCloud.clearPackCache()')
            host.gpu_hash_mode = 'late-manifest'
            completed_packs = status()['dashboard']['totalPacks']
            starts = len(host.gpu_hash_requests)
            browser_json('''(() => {
                window.__hashCancelled={done:false};
                window.ggRelationCloud.packGpu().then(value=>{window.__hashCancelled={done:true,ok:true,value};},
                    error=>{window.__hashCancelled={done:true,ok:false,error:String(error.message||error)};});
                return true;
            })()''')
            wait_for(lambda: len(host.gpu_hash_requests) >= starts + 2,
                     'Hash cancellation did not reach the separately admitted manifest batch')
            assert browser_json('!document.getElementById("hash-cancel").disabled')
            refused_clear = browser_async('window.ggRelationCloud.clearPackCache()')
            assert not refused_clear['ok'], refused_clear
            click_dom('#hash-cancel')
            wait_for(lambda: browser_json('window.__hashCancelled.done'), 'Visible hash cancel did not settle', 8)
            assert not status()['busy'], status()
            assert browser_json('document.getElementById("bundle").value') == prior_archive_text
            assert browser_json('document.getElementById("root-hash").textContent') == original_root
            assert status()['packCache']['entries'] == 0, status()['packCache']
            assert status()['dashboard']['totalPacks'] == completed_packs, status()['dashboard']

            browser_json('window.ggRelationCloud.clearPackCache()')
            host.gpu_hash_mode = 'late'
            starts = len(host.gpu_hash_requests)
            browser_json('''(() => {
                window.__hashHidden={done:false};
                window.ggRelationCloud.packGpu().then(value=>{window.__hashHidden={done:true,ok:true,value};},
                    error=>{window.__hashHidden={done:true,ok:false,error:String(error.message||error)};});
                return true;
            })()''')
            wait_for(lambda: len(host.gpu_hash_requests) > starts, 'Hidden hash test was not admitted')
            root.setProperty('paneLive', False)
            wait_for(lambda: browser_json('window.__hashHidden.done'), 'Hidden hash job did not settle', 8)
            assert browser_json('document.getElementById("bundle").value') == prior_archive_text
            assert browser_json('document.getElementById("root-hash").textContent') == original_root
            assert status()['packCache']['entries'] == 0, status()['packCache']
            root.setProperty('paneLive', True)
            wait_for(lambda: status()['active'] and not status()['busy'], 'Hash view did not recover')

            host.gpu_hash_mode = 'valid'
            packed = browser_async('window.ggRelationCloud.packGpu()')
            assert packed['ok'] and packed['value']['status'] == 'PASS', packed
            assert browser_json('!document.getElementById("hash-release").disabled')
            starts = len(host.gpu_requests)
            click_dom('#hash-release')
            wait_for(lambda: not status()['busy'] and not status()['gpuResidency']['resident'],
                     'Merkle release control did not release its own GPU runtime')
            assert len(host.gpu_requests) == starts
            assert browser_json('document.getElementById("root-hash").textContent') == original_root
            assert browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')['text'] == payload
            assert not warnings, warnings
            print('PASS gpu-hash', flush=True)
            return

        if scenario == 'dashboard':
            viewport_comparisons=[]
            def compare_containment_viewport(store=True):
                comparison=browser_json('''(() => {
                    const nodes=[...document.querySelectorAll('.metric-grid,.workspace,.tool-deck,.tool-panel,.stage,.stage canvas,#guest-screen,.telemetry,.chart-card,.chart-card svg')],
                        snapshot=()=>nodes.map(node=>{const r=node.getBoundingClientRect();return [r.x,r.y,r.width,r.height];}),
                        desktopRule=[...document.styleSheets].flatMap(sheet=>[...sheet.cssRules]).find(rule=>rule.selectorText==='.dashboard'),
                        minimum=Number(desktopRule?.style.gridTemplateRows.match(/minmax[(]([0-9]+)px, *1fr[)]/)?.[1]),
                        contained=snapshot(),style=document.createElement('style');
                    style.textContent='.metric-grid,.workspace,.tool-deck,.tool-panel,.stage,#guest-screen,.telemetry,.chart-card,.chart-card svg{contain:none!important}';
                    document.head.appendChild(style);const original=snapshot();style.remove();const restored=snapshot();
                    return {viewport:[innerWidth,innerHeight],declaredDesktopMinimum:minimum,
                        nodes:nodes.map(node=>node.id||node.tagName),contained,original,restored};
                })()''')
                assert comparison['declaredDesktopMinimum']==140,comparison
                for actual in (comparison['contained'],comparison['restored']):
                    assert len(actual)==len(comparison['original']),comparison
                    assert all(abs(a-b)<=.01 for row,old in zip(actual,comparison['original']) for a,b in zip(row,old)),comparison
                if store:viewport_comparisons.append(comparison)
                return comparison
            assert initial['targetHz'] == 60, initial
            assert browser_json('document.getElementById("target-hz").value') == '60'
            assert abs(browser.width() - root.width()) <= 1, (browser.width(), root.width())
            assert browser.x() == 0, browser.x()
            # Layout/theme installation legitimately draws startup frames.
            # First require a stationary canvas, then inspect a complete idle
            # telemetry window; do not count startup as idle activity.
            stationary_since=time.monotonic();last_frames=status()['frames'];settle_deadline=time.monotonic()+4
            while time.monotonic()-stationary_since<.25:
                assert time.monotonic()<settle_deadline,'Dashboard canvas kept rendering while idle'
                QTest.qWait(50)
                current_frames=status()['frames']
                if current_frames!=last_frames:stationary_since=time.monotonic();last_frames=current_frames
            idle_start=browser_json('performance.now()')
            idle_sample = wait_for(lambda:(sample if sample and sample['timestamp']-sample['elapsedMs']>=idle_start else None)
                                   if (sample:=status()['dashboard']['latest']) else None,
                                   'Dashboard did not sample its actual idle state', 4)
            assert idle_sample['fps'] < 10, idle_sample
            assert status()['dashboard']['totalOperations'] == 0, status()['dashboard']
            assert browser_json('document.getElementById("work-value").textContent').strip() == '—'
            assert 'Inga' in browser_json('document.getElementById("work-note").textContent')

            # Tool switching changes only the work panel. The same 3D canvas
            # remains visible and the desktop page does not scroll through
            # nested cards or push the scene out of view.
            for width, height in ((960, 600), (960, 460)):
                view.resize(width, height)
                QTest.qWait(120)
                compare_containment_viewport()
                for tool in ('point', 'data', 'program', 'merkle'):
                    activate_tool(tool)
                    comparison=compare_containment_viewport(store=False)
                    geometry = browser_json('''(() => {
                        const scene = document.getElementById('stage').getBoundingClientRect();
                        const canvas = document.getElementById('scene').getBoundingClientRect();
                        return {x: scene.left, y: scene.top, width: scene.width, height: scene.height,
                            right: scene.right, bottom: scene.bottom,
                            canvasWidth: canvas.width, canvasHeight: canvas.height,
                            viewportWidth: innerWidth, viewportHeight: innerHeight,
                            pageWidth: document.documentElement.scrollWidth,
                            pageHeight: document.documentElement.scrollHeight};
                    })()''')
                    assert geometry['x'] >= -1 and geometry['y'] >= -1, (tool, geometry)
                    assert geometry['right'] <= geometry['viewportWidth'] + 1, (tool, geometry)
                    assert geometry['bottom'] <= geometry['viewportHeight'] + 1, (tool, geometry)
                    assert geometry['width'] >= geometry['viewportWidth'] * .50, (tool, geometry)
                    # The desktop stylesheet declares140px. The old145px
                    # assertion also failed its unchanged432px viewport
                    # control (144px); require the real contract AND exact
                    # contained/uncontained/restored rectangles above.
                    assert geometry['height'] >= comparison['declaredDesktopMinimum'], (tool, geometry, comparison)
                    assert geometry['canvasWidth'] > 0 and geometry['canvasHeight'] > 0, geometry
                    assert geometry['pageWidth'] <= geometry['viewportWidth'] + 1, geometry
                    assert geometry['pageHeight'] <= geometry['viewportHeight'] + 1, geometry

            view.resize(960, 600)
            QTest.qWait(100)
            activate_tool('point')
            # Use semantic palette values from the app's established roles.
            # Overrides update both CSS and the same scene's renderer colors.
            browser_json('''(() => {
                window.ggRelationCloud.setTheme({accent:"#af87d7",info:"#87afd7",positive:"#87af87",blue:"#87afd7",canvas:"#101010",panel:"#161616"});
                return true;
            })()''')
            theme = browser_json('''({
                accent: getComputedStyle(document.documentElement).getPropertyValue('--accent').trim(),
                panel: getComputedStyle(document.documentElement).getPropertyValue('--panel').trim()
            })''')
            assert theme == {'accent': '#af87d7', 'panel': '#161616'}, theme

            browser_json('window.ggRelationCloud.setPlaying(true)')
            animated = wait_for(lambda: status()['dashboard']['latest']
                                if (status()['dashboard']['latest'] or {}).get('fps', 0) > 0 else None,
                                'Dashboard never measured animated frames', 5)
            assert 0 < animated['fps'] <= 80, animated
            assert animated['frameMs'] is not None and animated['frameMs'] >= 0, animated
            assert 'JS' in browser_json('document.getElementById("time-note").textContent')
            browser_json('''(() => {
                const control = document.getElementById('target-hz');
                control.value = '30'; control.dispatchEvent(new Event('change', {bubbles:true}));
                return true;
            })()''')
            assert status()['targetHz'] == 30, status()
            browser_json('window.ggRelationCloud.setTargetHz(60)')
            assert browser_json('document.getElementById("target-hz").value') == '60'
            browser_json('window.ggRelationCloud.setPlaying(false)')
            wait_for(lambda: status()['dashboard']['latest']
                     if (status()['dashboard']['latest'] or {}).get('fps') == 0 else None,
                     'Paused dashboard kept reporting live frame throughput', 4)

            # A real user action supplies work-chart data. No automatic
            # benchmark or synthetic CPU/GPU usage sample is manufactured.
            activate_tool('program')
            click_dom('#demo-compute')
            wait_for(lambda: status()['dashboard']['lastOperation'],
                     'A real computation did not reach the activity chart', 4)
            event = status()['dashboard']['lastOperation']
            assert event['cpuMs'] >= 0 and status()['dashboard']['totalOperations'] > 0, event
            assert browser_json('document.getElementById("work-value").textContent').strip() != '—'
            assert status()['dashboard']['operationCount'] <= 32
            assert status()['dashboard']['sampleCount'] <= 60
            root.setProperty('paneLive', False)
            wait_for(lambda: not status()['dashboard']['timerActive'], 'Hidden dashboard kept its timer alive')
            hidden = status()['dashboard']
            QTest.qWait(1150)
            stopped = status()['dashboard']
            assert stopped['sampleCount'] == hidden['sampleCount'], (hidden, stopped)
            assert stopped['totalOperations'] == hidden['totalOperations'], (hidden, stopped)
            root.setProperty('paneLive', True)
            wait_for(lambda: status()['dashboard']['timerActive'], 'Visible dashboard did not resume sampling')

            # Narrow and medium layouts keep the scene anchored in the same
            # viewport. Only the active tool's contents may scroll, including
            # access to its last controls after details are opened.
            for width, height in ((760, 600), (360, 800)):
                view.resize(width, height)
                QTest.qWait(150)
                compare_containment_viewport()
                for tool, target in (('data', '#payload-output'),
                                     ('program', '#demo-compute'),
                                     ('merkle', '#bundle')):
                    activate_tool(tool)
                    compare_containment_viewport(store=False)
                    position = browser_json('''(() => {
                        const panel = document.getElementById('tool-''' + tool + '''');
                        for (const detail of panel.querySelectorAll('details')) detail.open = true;
                        panel.scrollTop = panel.scrollHeight;
                        const scene = document.getElementById('stage').getBoundingClientRect();
                        return {top:scene.top,bottom:scene.bottom,height:scene.height,
                            width:innerWidth,pageWidth:document.documentElement.scrollWidth,
                            viewportHeight:innerHeight,pageHeight:document.documentElement.scrollHeight,
                            panelScroll:panel.scrollTop,panelHeight:panel.clientHeight,
                            panelContent:panel.scrollHeight};
                    })()''')
                    assert position['pageWidth'] <= position['width'] + 1, (tool, position)
                    assert position['pageHeight'] <= position['viewportHeight'] + 1, (tool, position)
                    assert position['top'] >= -1 and position['bottom'] <= position['viewportHeight'] + 1, (tool, position)
                    assert position['height'] >= 100, (tool, position)
                    assert position['panelContent'] > position['panelHeight'] and position['panelScroll'] > 0, (tool, position)
                    click_dom(target)
                    after = browser_json('''(() => {
                        const scene = document.getElementById('stage').getBoundingClientRect();
                        return {top:scene.top,bottom:scene.bottom,height:innerHeight,
                            scroll:document.documentElement.scrollTop,
                            pageHeight:document.documentElement.scrollHeight};
                    })()''')
                    assert after['top'] >= -1 and after['bottom'] <= after['height'] + 1, (tool, after)
                    assert abs(after['top'] - position['top']) <= 1, (tool, position, after)
                    assert after['scroll'] == 0 and after['pageHeight'] <= after['height'] + 1, (tool, after)
            assert not warnings, warnings
            print('GG_CLOUD_DASHBOARD:'+json.dumps(dict(status='PASS',containmentPreservesViewport=True,
                viewportComparisons=viewport_comparisons,scope='Existing dashboard telemetry/theme/tool controls and exact DOM viewport rectangles with containment enabled, disabled and restored. No graph rate, observations or curves changed.')),flush=True)
            print('PASS dashboard', flush=True)
            return

        if scenario == 'data':
            # A real payload is written through visible controls, and read
            # through observed coordinates rather than a retained UI string.
            text = 'Hej moln – räksmörgås 🐟'
            browser_json('window.ggRelationCloud.configure({clouds:2,pointsPerCloud:128,phaseBits:6,layout:"grid",distribution:"shell"})')
            activate_tool('data')
            browser_json('''(() => {
                document.getElementById('payload-cloud').value = '0';
                document.getElementById('payload-format').value = 'utf8';
                document.getElementById('payload-input').value = ''' + json.dumps(text) + ''';
                document.getElementById('write-data').click();
                document.getElementById('payload-noise').value = '0';
                document.getElementById('read-data').click();
                return true;
            })()''')
            actual = browser_json('window.ggRelationCloud.readData({cloud: 0, noise: 0, time: 19})')
            assert actual['status'] == 'PASS' and actual['text'] == text, actual
            assert actual['bytes'] == list(text.encode('utf-8')), actual
            assert actual['textValid'], actual
            output = browser_json('''(() => {
                const element = document.getElementById('payload-output');
                return element.value === undefined ? element.textContent : element.value;
            })()''')
            assert text in output, output

            # Failed reads must explicitly discard any previous plaintext
            # result; expected labels or UI input must not conceal corruption.
            corrupt = browser_json('window.ggRelationCloud.readData({cloud: 0, noise: 0.2, time: 19})')
            assert corrupt['status'] == 'ERROR', corrupt
            assert not corrupt.get('text') and not corrupt.get('bytes'), corrupt
            output = browser_json('''(() => {
                const element = document.getElementById('payload-output');
                return element.value === undefined ? element.textContent : element.value;
            })()''')
            assert text not in output, output
            before_invalid = browser_async('window.ggRelationCloud.pack()')
            assert before_invalid['ok'], before_invalid
            compact = browser_json('JSON.parse(document.getElementById("bundle").value)')
            compact_bytes = browser_json('new TextEncoder().encode(document.getElementById("bundle").value).length')
            assert compact['schema'] == 'gg.relation-cloud.archive.v1', compact.get('schema')
            assert compact['root'] == before_invalid['value']['root'], compact
            assert status()['archiveBytes'] == compact_bytes, status()
            assert compact_bytes < before_invalid['value']['stats']['bundleBytes'], compact_bytes
            # The default copy/paste path expands the compact recipe, verifies
            # original identities and returns the same geometrically read data.
            from_compact = browser_async('window.ggRelationCloud.restore()')
            assert from_compact['ok'] and status()['root'] == compact['root'], from_compact
            decoded_compact = browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:31})')
            assert decoded_compact['status'] == 'PASS' and decoded_compact['text'] == text, decoded_compact
            for value, encoding in [('0xzz', 'hex'), ('x' * 1000, 'utf8')]:
                invalid = browser_async('window.ggRelationCloud.writeData('
                                        + json.dumps(value) + ',' + json.dumps(encoding) + ',0)')
                assert not invalid['ok'], invalid
                untouched = browser_async('window.ggRelationCloud.pack()')
                assert untouched['ok'] and untouched['value']['root'] == before_invalid['value']['root'], untouched

            browser_json('window.ggRelationCloud.writeData("00ff80017f","hex",1)')
            binary = browser_json('window.ggRelationCloud.readData({cloud:1,noise:0,time:11})')
            assert binary['status'] == 'PASS' and binary['bytes'] == [0, 255, 128, 1, 127], binary
            assert binary['textValid'] is False, binary

            second = 'Det andra molnet har egen data.'
            browser_json('window.ggRelationCloud.writeData(' + json.dumps(second) + ',"utf8",1)')
            original = browser_async('window.ggRelationCloud.pack()')
            assert original['ok'], original
            activate_tool('program')
            browser_json('''(() => {
                document.getElementById('program-input').value = 'ADD 1 2\\nXOR 2 1';
                document.getElementById('run-program').click();
                return true;
            })()''')
            forward = status()['lastProgram']
            assert forward['status'] == 'PASS' and forward['mismatches'] == 0, forward
            assert status()['historyDepth'] == 1, (forward, status())
            changed = browser_async('window.ggRelationCloud.pack()')
            assert changed['ok'] and changed['value']['root'] != original['value']['root'], changed
            browser_json("(() => { document.getElementById('undo-program').click(); return true; })()")
            inverse_result = status()['lastProgram']
            assert inverse_result['status'] == 'PASS' and inverse_result['mismatches'] == 0, inverse_result
            assert status()['historyDepth'] == 0, (inverse_result, status())
            inverse_bundle = browser_async('window.ggRelationCloud.pack()')
            assert inverse_bundle['ok'] and inverse_bundle['value']['root'] == original['value']['root'], inverse_bundle
            for cloud_index, expected in enumerate([text, second]):
                decoded = browser_json('window.ggRelationCloud.readData({cloud:' + str(cloud_index) + ',noise:0,time:31})')
                assert decoded['status'] == 'PASS' and decoded['text'] == expected, decoded

            # Save through the actual WebChannel and bounded Python store,
            # destroy the WebEngine instance, then reload by content address.
            activate_tool('merkle')
            stored = browser_async('window.ggRelationCloud.saveLocal()')
            assert stored['ok'] and stored['value']['status'] == 'PASS', stored
            saved_root = stored['value']['root']
            assert saved_root == original['value']['root'], stored
            assert 'save' in host.actions, host.actions
            stored_path = host.store.root / (saved_root + '.json')
            compact_disk = json.loads(stored_path.read_text(encoding='utf-8'))
            assert compact_disk['schema'] == 'gg.relation-cloud.archive.v1', compact_disk.get('schema')
            assert compact_disk['root'] == saved_root, compact_disk
            assert stored['value']['bytes'] == stored_path.stat().st_size, stored
            assert stored_path.stat().st_size < original['value']['stats']['bundleBytes'], stored
            root.setProperty('experiment', 'relations')
            wait_for(lambda: item('gameEngineCloudLab') is None, 'Storage test did not release its first browser')
            root.setProperty('experiment', 'cloud')
            cloud = wait_for(lambda: item('gameEngineCloudLab'), 'New cloud browser did not initialize')
            wait_for(lambda: cloud.property('ready'), 'New local browser did not become ready')
            wait_model_lookup()
            fresh = status()
            assert fresh['pointCount'] == 2304 and fresh['clouds'] == 9 and fresh['root'] is None, fresh
            activate_tool('merkle')
            listing = browser_async('window.ggRelationCloud.listLocal()')
            assert listing['ok'] and listing['value']['status'] == 'PASS', listing
            assert saved_root in [row['root'] for row in listing['value']['entries']], listing
            loaded = browser_async('window.ggRelationCloud.loadLocal(' + json.dumps(saved_root) + ')')
            assert loaded['ok'] and status()['root'] == saved_root, loaded
            persisted = browser_json('window.ggRelationCloud.readData({cloud:0,noise:0,time:47})')
            assert persisted['status'] == 'PASS' and persisted['text'] == text, persisted
            assert all(action in host.actions for action in ['save', 'list', 'load']), host.actions

            activate_tool('program')
            example = browser_json('window.ggRelationCloud.demo()')
            assert example == {'status': 'PASS', 'source': 7, 'target': 5, 'result': 12, 'restored': 5}, example
            assert status()['historyDepth'] == 0, status()

            # The CPU comparison is explicitly user-triggered and reports
            # validated outputs, never a required numerical speed advantage.
            browser_json("(() => { document.getElementById('bench-compute').click(); return true; })()")
            measured = wait_for(lambda: status().get('lastBenchmark'), 'CPU benchmark did not finish', 15)
            assert measured['status'] == 'PASS', measured
            assert measured['correctness']['finalCloudMismatches'] == 0, measured
            assert measured['correctness']['finalPackedMismatches'] == 0, measured
            assert measured['correctness']['geometryBitErrors'] == 0, measured
            assert 'CPU' in measured['scopes']['processor'], measured
            assert not warnings, warnings
            print('PASS data', flush=True)
            return

        # Exercise the actual HTML controls rather than only testing the model.
        browser_json('''(() => {
            document.getElementById('layout').value = 'grid';
            document.getElementById('distribution').value = 'shell';
            document.getElementById('clouds').value = '2';
            document.getElementById('points').value = '32';
            document.getElementById('bits').value = '6';
            document.getElementById('build').click();
            document.getElementById('selection').value = '3';
            document.getElementById('selection').dispatchEvent(new Event('change', {bubbles: true}));
            document.getElementById('phase').value = '17';
            document.getElementById('rate').value = '2';
            document.getElementById('edit').click();
            return true;
        })()''')
        edited = status()
        assert edited['pointCount'] == 64 and edited['phaseBits'] == 6, edited
        assert edited['selected'] == 3, edited
        assert edited['selection']['phase'] == 17 and edited['selection']['rate'] == 2, edited
        clean = browser_json('window.ggRelationCloud.readback({noise: 0, time: 23})')
        assert clean['bitErrors'] == 0 and clean['symbolErrors'] == 0, clean
        assert clean['correctBits'] == 64 * 8, clean
        assert clean['cpuMs'] >= 0, clean
        noisy = browser_json('window.ggRelationCloud.readback({noise: 0.1, time: 23})')
        assert noisy['bitErrors'] > 0, noisy

        # A local content package survives mutation and rejects damaged input
        # without replacing the current valid model.
        packed = browser_async('window.ggRelationCloud.pack()')
        assert packed['ok'], packed
        bundle = packed['value']
        original_root = bundle['root']
        assert len(original_root) == 64, original_root
        browser_json('window.ggRelationCloud.edit(9, 0)')
        restored = browser_async('window.ggRelationCloud.restore(' + json.dumps(bundle) + ')')
        assert restored['ok'], restored
        assert status()['root'] == original_root, status()
        restored_point = browser_json('window.ggRelationCloud.inspect(3)')
        assert restored_point['phase'] == 17 and restored_point['rate'] == 2, restored_point
        damaged = json.loads(json.dumps(bundle))
        damaged['root'] = ('1' if original_root[0] != '1' else '2') + original_root[1:]
        rejected = browser_async('window.ggRelationCloud.restore(' + json.dumps(damaged) + ')')
        assert not rejected['ok'] and rejected['error'], rejected
        assert status()['root'] == original_root, status()
        assert browser_json('window.ggRelationCloud.inspect(3)') == restored_point

        # Reversible operations act on symbols modulo the codebook. Verify
        # wraparound and the complete restored content address, not just one
        # selected floating-point angle.
        browser_json('window.ggRelationCloud.select(3)')
        browser_json('window.ggRelationCloud.edit(63, 2)')
        reversible = browser_async('window.ggRelationCloud.pack()')
        assert reversible['ok'], reversible
        other_cloud = browser_json('window.ggRelationCloud.inspect(32)')
        browser_json("(() => { document.getElementById('step-forward').click(); return true; })()")
        assert status()['selection']['phase'] == 0, status()
        assert browser_json('window.ggRelationCloud.inspect(32)') == other_cloud
        assert browser_json('window.ggRelationCloud.readback({noise: 0})')['bitErrors'] == 0
        browser_json("(() => { document.getElementById('step-back').click(); return true; })()")
        assert status()['selection']['phase'] == 63, status()
        inverse = browser_async('window.ggRelationCloud.pack()')
        assert inverse['ok'], inverse
        assert inverse['value']['root'] == reversible['value']['root'], (reversible, inverse)
        restored = browser_async('window.ggRelationCloud.restore(' + json.dumps(bundle) + ')')
        assert restored['ok'], restored

        # Repeated content must really reduce the serialized package while
        # retaining two separately placed instances in the manifest.
        source_wire_bytes = browser_json('new TextEncoder().encode(document.getElementById("bundle").value).length')
        browser_json('window.ggRelationCloud.select(3)')
        browser_json("(() => { document.getElementById('duplicate').click(); return true; })()")
        shared = browser_async('window.ggRelationCloud.pack()')
        assert shared['ok'], shared
        shared_stats = shared['value']['stats']
        assert shared_stats['instances'] == 2 and shared_stats['uniqueClouds'] == 1, shared_stats
        assert shared_stats['uniqueClouds'] < bundle['stats']['uniqueClouds'], (bundle['stats'], shared_stats)
        shared_wire_bytes = browser_json('new TextEncoder().encode(document.getElementById("bundle").value).length')
        assert shared_wire_bytes < source_wire_bytes, (source_wire_bytes, shared_wire_bytes)
        assert status()['archiveBytes'] == shared_wire_bytes, status()
        assert shared_wire_bytes < shared_stats['bundleBytes'], (shared_wire_bytes, shared_stats)
        compact_shared = browser_json('JSON.parse(document.getElementById("bundle").value)')
        assert compact_shared['schema'] == 'gg.relation-cloud.archive.v1', compact_shared.get('schema')
        assert compact_shared['root'] == shared['value']['root'], compact_shared
        restored = browser_async('window.ggRelationCloud.restore(' + json.dumps(bundle) + ')')
        assert restored['ok'], restored
        assert status()['root'] == original_root and status()['pointCount'] == 64, status()

        # Flow arcs are optional visible geometry, sharing the bounded model.
        QTest.qWait(120)
        with_trails = status()['drawCalls']
        browser_json('''(() => {
            const toggle = document.getElementById('trails');
            toggle.checked = false; toggle.dispatchEvent(new Event('change', {bubbles: true}));
            return true;
        })()''')
        wait_for(lambda: status()['drawCalls'] == with_trails - 1, 'Flow arc toggle did not update drawing')
        browser_json('''(() => {
            const toggle = document.getElementById('trails');
            toggle.checked = true; toggle.dispatchEvent(new Event('change', {bubbles: true}));
            return true;
        })()''')
        wait_for(lambda: status()['drawCalls'] == with_trails, 'Flow arcs did not return')

        # Animated work must stop while hidden; a static paused scene should
        # also stop rendering after its final changed frame.
        browser_json('window.ggRelationCloud.setPlaying(true)')
        frame_before = status()['frames']
        wait_for(lambda: status()['frames'] > frame_before + 1, 'Visible animation did not advance')
        root.setProperty('paneLive', False)
        wait_for(lambda: not status()['active'], 'Hidden lab did not stop its renderer')
        hidden = status()
        QTest.qWait(180)
        stopped = status()
        assert stopped['frames'] == hidden['frames'] and stopped['time'] == hidden['time'], (hidden, stopped)
        root.setProperty('paneLive', True)
        wait_for(lambda: status()['active'] and status()['frames'] > stopped['frames'],
                 'Visible lab did not resume rendering')
        browser_json('window.ggRelationCloud.setPlaying(false)')
        QTest.qWait(150)
        static = status()['frames']
        QTest.qWait(150)
        assert status()['frames'] == static, 'Paused cloud kept rendering unchanged frames'

        # Both desktop and narrow layouts keep controls inside the viewport.
        shots = os.environ.get('GG_CLOUD_QA_SCREENSHOT_DIR')
        for width in (960, 360):
            view.resize(width, 900)
            QTest.qWait(120)
            size = browser_json('({width: innerWidth, scroll: document.documentElement.scrollWidth})')
            assert size['scroll'] <= size['width'] + 1, (width, size)
            # At phone width the diagnostic toolbar intentionally scrolls to
            # preserve the model viewport. Its controls must remain reachable.
            browser_json('(()=>{document.getElementById("build").scrollIntoView({block:"nearest",inline:"nearest"});return true;})()')
            build_position = browser_json('''(() => {
                const r = document.getElementById('build').getBoundingClientRect();
                return {left:r.left,right:r.right,width:innerWidth};
            })()''')
            assert build_position['left'] >= -1 and build_position['right'] <= build_position['width']+1, (width,build_position)
            if shots:
                screenshot = view.grabWindow()
                assert not screenshot.isNull(), 'Qt did not return a rendered image'
                assert screenshot.save(str(Path(shots) / f'cloud-{width}.png'))

        root.setProperty('experiment', 'relations')
        wait_for(lambda: item('gameEngineCloudLab') is None, 'Benchmark choice did not release cloud browser')
        assert item('gameEngineBenchmarkScroll').property('visible')
        assert not warnings, warnings
        print('PASS interactive', flush=True)
    except BaseException as error:
        if scenario=='geometric-frame-rate' and os.environ.get('GG_GEOMETRIC_FRAME_DIAGNOSTICS')=='1':
            # Report only the failure location before potentially slow owned
            # native cleanup; never dump a source model, request or identifier.
            import traceback
            frames=traceback.extract_tb(error.__traceback__)
            print('GG_FRAME_FAILURE:'+json.dumps({'type':type(error).__name__,
                'locations':[{'function':frame.name,'line':frame.lineno} for frame in frames[-4:]]}),flush=True)
        raise
    finally:
        try:
            if cpu_profiler is not None:cpu_profiler.close()
            assert host.store.close_checkpoint_jobs(wait=True,timeout=30),'Owned checkpoint writer did not finish before scratch cleanup'
            if host.causal_session is not None:
                assert host.causal_session.close(wait=True,timeout=40),'Owned native worker did not close before scratch cleanup'
            for closed in host.closed_causal_sessions:
                assert closed.close(wait=True,timeout=40),'Owned retired native worker did not close before scratch cleanup'
            if host.gpu_session is not None:
                host.gpu_session.close()
        finally:
            try:
                if frame_main_profile:
                    # The QML receiver may already have retired after an
                    # earlier failure. Never mask that failure during cleanup.
                    try:engine.evaluate('''(function(){
                        if(typeof __ggCausalTimingHost!=="undefined"&&__ggCausalTimingHost&&__ggCausalTimingObserver)
                            __ggCausalTimingHost.gameEngineCloudCausalFinished.disconnect(__ggCausalTimingObserver);
                        if(typeof __ggCausalTimingBrowser!=="undefined"&&__ggCausalTimingBrowser)
                            __ggCausalTimingBrowser.runJavaScript('window.__ggNativeDirectReply?.retire();');
                        __ggCausalTimingHost=null;__ggCausalTimingObserver=null;__ggCausalTimingBrowser=null;})()''')
                    except RuntimeError:pass
                view.setSource(QUrl())
                view.close()
                app.processEvents()
                gc.collect()
            finally:
                if main_profile_web_profile is not None:
                    try:main_profile_web_profile.setUrlRequestInterceptor(None)
                    except RuntimeError:pass  # Its owned QML page already retired.
                if main_profile_budget is not None:
                    try:main_profile_budget.check_budget()
                    finally:main_profile_budget.__exit__(None,None,None)
                if frame_reference_scratch is not None:
                    assert Path(frame_reference_scratch.name).resolve().is_relative_to(frame_reference_state_root),'CADENCE_SCORE_REFERENCE_CLEANUP_TARGET'
                    frame_reference_scratch.cleanup()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--qt-check':
        check_qt(sys.argv[2])
    else:
        unittest.main()
