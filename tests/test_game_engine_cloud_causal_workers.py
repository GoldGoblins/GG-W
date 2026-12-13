"""Real bounded causal workers, exact geometry results and failure ownership.

Reuses the existing Node worker_threads / ArtifactBudget fixture. Models,
thread gates and protocol probes stay in RAM and workers close in finally.
"""
import unittest

from tests import test_game_engine_cloud_validation as fixture


YIELD_WORKER = r"""
// Real native threads run the production browser worker. Only the bootstrap
// observes scheduling and intercepts out-of-band test pings; protocol packets,
// Core arithmetic, coordinate observations and geometry ACKs stay real.
class YieldProbeWorker {
 constructor(url,options={},probe={}){
  this.traffic=[];this.probes=[];this.stats=null;this.nestedTraffic=[];
  const marker="parentPort.on('message',data=>globalThis.onmessage?.({data}));",
   instrumentation=`
const yieldStats={timerYields:0,schedulerYields:0,postTaskYields:0,backgroundTasks:0,channelPosts:0,channelTasks:0,acks:0,pings:0},
 openPorts=new Set(),nativeTimer=globalThis.setTimeout,nativeChannel=globalThis.MessageChannel;
let computing=false;
globalThis.setTimeout=(callback,ms,...args)=>{if(ms===0)yieldStats.timerYields++;return nativeTimer(callback,ms,...args);};
globalThis.scheduler=${probe.noScheduler===true?'undefined':"{yield(){yieldStats.schedulerYields++;return new Promise(resolve=>setImmediate(resolve));}"+
 (probe.yieldOnly?'':",postTask(callback,options){yieldStats.postTaskYields++;if(options?.priority==='background')yieldStats.backgroundTasks++;return new Promise((resolve,reject)=>setImmediate(()=>{try{resolve(callback());}catch(error){reject(error);}}));}")+"}"};
if(${JSON.stringify(probe.noChannel===true)})globalThis.MessageChannel=undefined;
else globalThis.MessageChannel=class{
 constructor(){const channel=new nativeChannel();yieldStats.channelTasks++;
  for(const port of [channel.port1,channel.port2]){openPorts.add(port);const close=port.close.bind(port);
   port.close=()=>{openPorts.delete(port);return close();};}
  const post=channel.port2.postMessage.bind(channel.port2);channel.port2.postMessage=(...args)=>{yieldStats.channelPosts++;return post(...args);};
  return channel;
 }
};
const nativePost=globalThis.postMessage;
globalThis.postMessage=data=>{
 if(data.kind==='result'||data.kind==='error'){
  computing=false;parentPort.postMessage({__yieldStats:{...yieldStats,openPorts:openPorts.size}});
 }
 return nativePost(data);
};
parentPort.on('message',data=>{
 if(data?.__yieldPing){yieldStats.pings++;parentPort.postMessage({__yieldPong:data.__yieldPing,computing,acks:yieldStats.acks});return;}
 if(data?.schema==='gg.cloud-geometric.causal.compute.v1'){
  if(data.kind==='ack')yieldStats.acks++;else computing=true;
 }
 globalThis.onmessage?.({data});
});`,
   raw=workerBootstrap(url.href,{...options,dedicatedScope:true}),index=raw.lastIndexOf(marker);
  assert.ok(index>=0);const code=raw.slice(0,index)+instrumentation+raw.slice(index+marker.length);
  this.native=new NativeWorker(new URL('data:text/javascript;base64,'+Buffer.from(code).toString('base64')),
   {workerData:{heartbeats:nestedHeartbeats.buffer,depth:0,childSlot:0}});
  activeWorkers.add(this.native);this.native.on('exit',()=>activeWorkers.delete(this.native));
  this.native.on('message',data=>{
   if(data?.__yieldStats){this.stats=data.__yieldStats;return;}
   if(data?.__yieldPong){this.probes.push(data);return;}
   if(data?.__ggNestedLifecycle){this.nestedTraffic.push(data);return;}
   this.traffic.push({direction:'in',kind:data.kind,id:data.id,seq:data.seq});this.onmessage?.({data});
  });
  this.native.on('error',error=>this.onerror?.(error));this.native.on('messageerror',error=>this.onmessageerror?.(error));
 }
 postMessage(value){this.traffic.push({direction:'out',kind:value.kind,id:value.id,seq:value.seq});this.native.postMessage(value);}
 ping(id){this.native.postMessage({__yieldPing:id});}
 terminate(){this.terminated=true;return this.native.terminate();}
}
"""


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudCausalWorkerTests(unittest.TestCase):
    def run_js(self, source, timeout=60):
        return fixture.RelationCloudValidationTests.run_js(self,
            "const {createCausalComputeLane}=await import('./qml/components/engine/RelationCloudValidationClient.js');\n" + source,
            timeout=timeout)

    def test_resident_causal_source_reuses_only_exact_private_head_and_reseeds_after_adoption(self):
        self.run_js(r"""
const packets=[],workers=[],lane=createCausalComputeLane({resident:true,workerFactory:(url,opts)=>{
 const worker=new BrowserWorker(url,{...opts,dedicatedScope:true}),post=worker.postMessage.bind(worker);
 worker.postMessage=packet=>{if(packet.kind!=='ack')packets.push(structuredClone(packet));post(packet);};workers.push(worker);return worker;
}});
try{
 const source=(await C.enableCausalLanguageAsync(model(),{width:8,layers:1,heads:2,ffn:10,context:32,factorRank:4})).model,
  original=structuredClone(source),ds=O.causalKnowledgeDataset(O.initSession(),{context:32}),
  data={examples:ds.train,validationExamples:ds.validation},expected=await C.trainCausalKnowledgeAsync(source,ds.train,{validationExamples:ds.validation});
 const first=lane.start('causal-train',source,data),a=await first.promise;
 assert.equal(first.resident,true);assert.equal(first.sourceReused,false);assert.equal(a.status,'PASS');
 assert.ok(lane.retainedInputArrayBytes>0);assert.ok(a.workerResources.residentArrayBytes>0);
 assert.ok(first.admittedDescriptionFor(a.model));
 const second=lane.start('causal-train',source,data),b=await second.promise;
 assert.equal(second.sourceReused,true);assert.equal(packets[1].model,null);assert.equal(packets[1].residentSeed,false);
 assert.deepEqual(packets[0].resident,packets[1].resident);
 for(const field of ['model','before','after','validation','gradNorm','virtualTransitions','updates']){
  assert.deepEqual(a[field],expected[field],field);assert.deepEqual(b[field],expected[field],field);
 }
 a.model.scene.geometry.localPositions[0]+=1; // exported trials cannot mutate the source owner
 const third=await lane.start('causal-train',source,data).promise;assert.deepEqual(third.model,expected.model);
 const accepted=structuredClone(b.model);accepted.language.knowledgeAnchors=Object.fromEntries(Object.entries(b.validation.groups).map(([k,v])=>[k,v.loss]));
 const next=lane.start('causal-train',accepted,data),c=await next.promise;
 assert.equal(next.sourceReused,false);assert.equal(packets[3].residentSeed,true);assert.notEqual(packets[3].resident.sourceId,packets[0].resident.sourceId);
 const fresh=await C.trainCausalKnowledgeAsync(accepted,ds.train,{validationExamples:ds.validation});assert.deepEqual(c.model,fresh.model);
 assert.deepEqual(source,original);assert.equal(workers.length,1);
 lane.dispose();assert.equal(lane.retainedInputArrayBytes,0);assert.equal(lane.workerResources,null);
}finally{lane.dispose();await closed();}
""",timeout=90)

    def test_resident_causal_cancellation_destroys_private_owner_and_fresh_job_reseeds(self):
        self.run_js(r"""
const packets=[],workers=[],lane=createCausalComputeLane({resident:true,workerFactory:(url,opts)=>{
 const worker=new BrowserWorker(url,{...opts,dedicatedScope:true}),post=worker.postMessage.bind(worker);
 worker.postMessage=packet=>{if(packet.kind!=='ack')packets.push(structuredClone(packet));post(packet);};workers.push(worker);return worker;
}});
try{
 const source=(await C.enableCausalLanguageAsync(model())).model,original=structuredClone(source),ds=O.causalKnowledgeDataset(O.initSession());
 await lane.start('causal-score',source,{examples:ds.validation}).promise;
 let frames=0;const stopped=lane.start('causal-train',source,{examples:ds.train},{onGeometryPhase:()=>{if(++frames===2)stopped.cancel();}});
 await assert.rejects(stopped.promise,/GEOMETRIC_CANCELLED/);assert.equal(frames,2);assert.equal(lane.retainedInputArrayBytes,0);
 assert.equal(lane.workerResources,null);
 const actual=await lane.start('causal-score',source,{examples:ds.validation}).promise;
 assert.equal(actual.status,'PASS');assert.equal(packets.at(-1).residentSeed,true);assert.equal(workers.length,2);
 assert.notEqual(packets.at(-1).resident.generation,packets[0].resident.generation);assert.deepEqual(source,original);
}finally{lane.dispose();await closed();}
""",timeout=90)

    def test_masked_growth_worker_binds_feature_seed_and_actual_new_output_count(self):
        self.run_js(r"""
const source=(await C.enableCausalLanguageAsync(model(),{width:8,layers:1,heads:2,ffn:10,context:32,factorRank:4})).model,
 original=structuredClone(source),ds=O.causalKnowledgeDataset(O.initSession(),{round:37,examplesPerDomain:4}),
 growth={kind:'ffn',add:1,seed:42,featureRow:0},grown=await C.growCausalLanguageAsync(source,growth),
 options={gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',learningRate:.1,growth},
 expected=await C.trainCausalKnowledgeAsync(grown.model,ds.train,{...options,growthBase:{ffn:10,layers:1},validationExamples:ds.validation});
for(const resident of [false,true]){
 const lane=createCausalComputeLane({resident,workerFactory:(url,opts)=>new BrowserWorker(url,{...opts,dedicatedScope:true})});
 try{
  const task=lane.start('causal-grow-train',source,{examples:ds.train,validationExamples:ds.validation},options),actual=await task.promise;
  assert.equal(actual.status,'PASS');assert.equal(actual.growth.featureRow,0);
  for(const field of ['model','before','after','validation','gradNorm','activatedGrowthOutputs'])assert.deepEqual(actual[field],expected[field],field);
  assert.ok(task.admittedDescriptionFor(actual.model));
  await assert.rejects(C.assertCausalWorkDeltaAsync(source,actual.model,{growth,activatedGrowthOutputs:actual.activatedGrowthOutputs+1}),/CAUSAL_WORK_CHANGED/);
  for(const invalid of [{...options,growth:{...growth,featureRow:10}},{...options,growth:{...growth,kind:'layer'}}])
   assert.throws(()=>lane.start('causal-grow-train',source,{examples:ds.train},invalid),/GEOMETRIC_CAUSAL_GROWTH_INVALID/);
  assert.throws(()=>lane.start('causal-train',source,{examples:ds.train},{gradientMask:'norm-growth'}),/GEOMETRIC_CAUSAL_OPTIONS_INVALID/);
  assert.deepEqual(source,original);
 }finally{lane.dispose();await closed();}
}
""",timeout=90)

    def test_resident_terminal_rejects_wrong_generation_resources_and_unbound_activation(self):
        self.run_js(r"""
const causalSchema='gg.cloud-geometric.causal.compute.v1',source=(await C.enableCausalLanguageAsync(model())).model,
 original=structuredClone(source),ds=O.causalKnowledgeDataset(O.initSession()),expected=await C.trainCausalKnowledgeAsync(source,ds.train),
 bytes=value=>{const set=new Set(),visit=x=>{if(ArrayBuffer.isView(x))set.add(x.buffer);else if(x&&typeof x==='object')for(const v of Object.values(x))visit(v);};visit(value);return [...set].reduce((n,b)=>n+b.byteLength,0);};
let fake;
class Fake{
 constructor(){this.requests=[];queueMicrotask(()=>this.onmessage?.({data:{schema:causalSchema,kind:'ready',capability:'gg.cloud-geometric.causal.worker.v1'}}));}
 postMessage(packet){this.requests.push(packet);}terminate(){this.stopped=true;}
}
const lane=createCausalComputeLane({resident:true,workerFactory:()=>fake=new Fake()});
try{
 for(const fault of ['generation','resources','activation']){
  const task=lane.start('causal-train',source,{examples:ds.train});
  for(let i=0;i<200&&!task.started;i++)await new Promise(r=>setTimeout(r,1));assert.equal(task.started,true);
  const request=fake.requests[0],ref={...request.resident},result=structuredClone(expected);
  result.workerResources={sourceArrayBytes:bytes(source),residentArrayBytes:bytes(source),candidateArrayBytes:bytes(result.model),registerBytes:0,registerCacheBytes:0,
   scope:'Owned request source and returned candidate typed-array buffers; latest published register pages/cache. Excludes in-flight core model/operand/scene clones, JS/runtime/GPU. Resident source-owner buffers are reported separately.'};
  if(fault==='generation')ref.generation++;
  if(fault==='resources')result.workerResources.sourceArrayBytes++;
  if(fault==='activation')result.activatedGrowthOutputs=2;
  fake.onmessage({data:{schema:causalSchema,kind:'result',id:request.id,resident:ref,result}});
  await assert.rejects(task.promise,/GEOMETRIC_CAUSAL_(PROTOCOL|RESOURCES|GROWTH_RESULT)_INVALID/);
  assert.equal(fake.stopped,true);assert.equal(lane.retainedInputArrayBytes,0);assert.equal(task.admittedDescriptionFor(result.model),null);
  assert.deepEqual(source,original);
 }
}finally{lane.dispose();await closed();}
""",timeout=90)

    def test_causal_channel_turns_receive_many_real_acks_and_messages_during_compute_and_cancel_cleanly(self):
        self.run_js(YIELD_WORKER+r"""
let worker,pingTimer=null,ping=0,frames=0;
const lane=createCausalComputeLane({workerFactory:(url,opts)=>worker=new YieldProbeWorker(url,opts)});
try{
 const source=(await C.enableCausalLanguageAsync(model(),{width:16,layers:2,heads:2,ffn:32,context:32,factorRank:8})).model,
  ds=O.causalKnowledgeDataset(O.initSession(),{context:32}),examples=Array.from({length:32},(_,i)=>({...ds.train[i%ds.train.length]})),
  original=structuredClone(source),task=lane.start('causal-train',source,{examples,validationExamples:ds.validation},
   {geometryHz:120,onGeometryPhase:()=>frames++});
 pingTimer=setInterval(()=>{if(task.started&&!task.done)worker.ping(++ping);},1);
 const result=await task.promise;clearInterval(pingTimer);pingTimer=null;
 assert.equal(result.status,'PASS');assert.ok(task.admittedDescriptionFor(result.model));
 assert.ok(frames>=3,'several disposable geometry credits must be returned and used during this actual computation');
 assert.ok(worker.probes.filter(probe=>probe.computing&&probe.acks>0).length>=3,
  'parent messages are actually serviced before numerical completion, after geometry ACKs');
 assert.ok(worker.stats.acks>=3);assert.ok(worker.stats.channelPosts>=3);assert.ok(worker.stats.channelTasks>0);
 assert.equal(worker.stats.timerYields,0,'the dedicated causal worker has no display-timer escape');
 assert.ok(worker.stats.postTaskYields>0,'a different real task source periodically lets incoming geometry ACKs run');
 assert.equal(worker.stats.postTaskYields,worker.stats.backgroundTasks,'the causal fairness escape explicitly uses background priority');
 assert.equal(worker.stats.schedulerYields,0,'prefer background tasks when native scheduler supports them');
 assert.equal(worker.stats.openPorts,0,'completed private cooperative tasks release every owned channel port');
 assert.equal(worker.traffic.filter(value=>value.direction==='in'&&value.kind==='result').length,1);
 const expected=await C.trainCausalKnowledgeAsync(source,examples,{validationExamples:ds.validation});
 for(const key of ['model','before','after','validation','gradNorm','virtualTransitions','updates'])assert.deepEqual(result[key],expected[key],key);
 assert.deepEqual(source,original);assert.equal(lane.retainedInputArrayBytes,0);
 const active=worker;let stoppedFrames=0;
 const stopped=lane.start('causal-train',source,{examples,validationExamples:ds.validation},{geometryHz:120,onGeometryPhase:()=>{
  if(++stoppedFrames===3)stopped.cancel('GEOMETRIC_CANCELLED');
 }});
 await assert.rejects(stopped.promise,/GEOMETRIC_CANCELLED/);assert.equal(stoppedFrames,3);assert.equal(active.terminated,true);
 assert.equal(stopped.done,true);assert.equal(lane.retainedInputArrayBytes,0);assert.deepEqual(source,original);
 await closed();assert.equal(activeWorkers.size,0,'Main cancellation terminates the real computing thread and its owned message ports');
}finally{if(pingTimer!==null)clearInterval(pingTimer);lane.dispose();await closed();}
""",timeout=90)

    def test_causal_worker_without_channel_keeps_scheduler_timer_fallback_and_exact_results(self):
        self.run_js(YIELD_WORKER+r"""
const source=(await C.enableCausalLanguageAsync(model(),{width:16,layers:2,heads:2,ffn:32,context:32,factorRank:8})).model,
 ds=O.causalKnowledgeDataset(O.initSession(),{context:32}),examples=Array.from({length:32},(_,i)=>({...ds.train[i%ds.train.length]})),
 original=structuredClone(source),results=[];
for(const probe of [{},{yieldOnly:true},{noChannel:true},{noScheduler:true}]){
 let worker;const lane=createCausalComputeLane({workerFactory:(url,opts)=>worker=new YieldProbeWorker(url,opts,probe)});
 try{
  const task=lane.start('causal-train',source,{examples,validationExamples:ds.validation}),result=await task.promise;
  assert.equal(result.status,'PASS');assert.equal(worker.stats.openPorts,0);assert.ok(task.admittedDescriptionFor(result.model));
  if(probe.noChannel){assert.equal(worker.stats.channelPosts,0);assert.equal(worker.stats.channelTasks,0);
   assert.ok(worker.stats.schedulerYields>0);assert.equal(worker.stats.postTaskYields,0);
   assert.ok(worker.stats.timerYields>0,'without a channel the original fairness fallback remains');
  }else if(probe.noScheduler){assert.ok(worker.stats.channelPosts>0);assert.equal(worker.stats.schedulerYields,0);
   assert.equal(worker.stats.postTaskYields,0);assert.ok(worker.stats.timerYields>0,'without native scheduler turns keep the original channel/timer fairness path');
  }else if(probe.yieldOnly){assert.ok(worker.stats.channelPosts>0);assert.equal(worker.stats.timerYields,0);
   assert.ok(worker.stats.schedulerYields>0);assert.equal(worker.stats.postTaskYields,0);
  }else{assert.ok(worker.stats.channelPosts>0);assert.equal(worker.stats.timerYields,0);assert.equal(worker.stats.schedulerYields,0);
   assert.ok(worker.stats.postTaskYields>0);assert.equal(worker.stats.postTaskYields,worker.stats.backgroundTasks);}
  results.push(result);assert.equal(lane.retainedInputArrayBytes,0);
 }finally{lane.dispose();await closed();}
}
for(const result of results.slice(1))for(const key of ['model','before','after','validation','gradNorm','virtualTransitions','updates'])
 assert.deepEqual(results[0][key],result[key],key);
assert.deepEqual(source,original);
""",timeout=90)

    def test_real_gradient_shards_reduce_to_one_exact_serial_update_and_private_receipts(self):
        self.run_js(r"""
const workers=[],lanes=Array.from({length:3},()=>createCausalComputeLane({workerFactory:(url,opts)=>{
 const worker=new BrowserWorker(url,{...opts,dedicatedScope:true}),send=worker.postMessage.bind(worker);workers.push(worker);
 // Hold disposable geometry credit. Numerical completion must still arrive.
 worker.postMessage=value=>{if(value.kind!=='ack')send(value);};return worker;
}}));
try{
 const source=(await C.enableCausalLanguageAsync(model(),{width:8,layers:1,heads:2,ffn:8,context:32,factorRank:2})).model,
  d=O.causalKnowledgeDataset(O.initSession()),before=structuredClone(source),
  expected=await C.trainCausalKnowledgeAsync(source,d.train,{validationExamples:d.validation}),shards=new Array(d.train.length);
 let next=0,frames=0;
 await Promise.all(lanes.map(async lane=>{
  while(next<d.train.length){const index=next++,row=d.train[index],inline=await C.gradientCausalKnowledgeAsync(source,row),
   task=lane.start('causal-gradient',source,{example:row},{onGeometryPhase:()=>frames++}),actual=await task.promise;
   for(const key of ['status','example','gradients','loss','answerLoss','accuracy','group','virtualTransitions'])assert.deepEqual(actual[key],inline[key],key);
   assert.equal(actual.model,undefined);assert.equal(actual.updates,undefined);
   assert.equal(task.workerResources.gradientBytes,actual.gradients.byteLength);assert.equal(task.workerResources.candidateArrayBytes,0);
   assert.equal(task.admittedGradientFor(structuredClone(actual),source),null,'a copied public packet is not an admission witness');
   const changed=structuredClone(source);changed.scene.geometry.centers[0]+=.01;
   assert.equal(changed.language.steps,source.language.steps);assert.deepEqual(changed.language,source.language);
   assert.equal(task.admittedGradientFor(actual,changed),null,'matching steps/config do not bind different coordinates');
   const first=actual.gradients[0];actual.gradients[0]=first+1;
   assert.equal(task.admittedGradientFor(actual,source),null,'mutated public gradients cannot gain a witness');actual.gradients[0]=first;
   shards[index]=task.admittedGradientFor(actual,source);assert.ok(shards[index]);
   assert.deepEqual(Object.keys(shards[index]).sort(),['example','gradients','loss','answerLoss','accuracy','group'].sort());
   assert.notEqual(shards[index].gradients.buffer,actual.gradients.buffer);
   assert.equal(task.admittedGradientFor(actual,source),null,'gradient admission can be consumed only once');
  }
 }));
 const apply=lanes[0].start('causal-apply',source,{examples:d.train,shards,validationExamples:d.validation}),actual=await apply.promise;
 for(const key of ['model','before','after','beforeLoss','afterLoss','gradNorm','validation','updates','examples','groups'])assert.deepEqual(actual[key],expected[key],key);
 assert.equal(actual.updates,1);assert.equal(actual.model.language.steps,source.language.steps+1);
 assert.ok(apply.admittedDescriptionFor(actual.model));assert.equal(apply.admittedDescriptionFor(actual.model),null);
 assert.equal(apply.workerResources.gradientBytes??0,0);assert.ok(apply.workerResources.candidateArrayBytes>0);
 assert.deepEqual(source,before);assert.ok(frames>0);assert.equal(workers.length,3);
 for(const worker of workers){assert.equal(worker.nestedTraffic.length,0);for(const request of worker.traffic.filter(v=>v.direction==='out'&&v.kind==='causal-gradient')){
  assert.ok(worker.traffic.filter(v=>v.direction==='in'&&v.kind==='geometry'&&v.id===request.id).length<=1,'one bounded preview credit per job');
 }}
 for(const lane of lanes)assert.equal(lane.retainedInputArrayBytes,0);
}finally{for(const lane of lanes)lane.dispose();await closed();}
""", timeout=90)

    def test_gradient_requests_reject_tampered_shards_and_byte_budgets_before_copy_or_dispatch(self):
        self.run_js(r"""
const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js'),
 source=(await C.enableCausalLanguageAsync(model(),{width:8,layers:1,heads:2,ffn:8,context:8})).model,
 row={group:'language',input:'a',target:'b'},raw=await C.gradientCausalKnowledgeAsync(source,row),
 shard={example:structuredClone(row),gradients:raw.gradients,loss:raw.loss,answerLoss:raw.answerLoss,accuracy:raw.accuracy,group:raw.group},
 invalid=[];
for(const change of [s=>{s.extra=1;},s=>{s.example.target='c';},s=>{s.group='science';},s=>{s.gradients=new Float32Array(raw.gradients.length);},
 s=>{s.gradients=new Float64Array(raw.gradients.length+1);},s=>{s.gradients[0]=NaN;},s=>{s.answerLoss=-1;},
 s=>{s.gradients=new Float64Array(new ArrayBuffer((raw.gradients.length+1)*8),8,raw.gradients.length);}]){
 const value=structuredClone(shard);change(value);invalid.push({examples:[row],shards:[value]});
}
invalid.push({examples:[row],shards:[shard],extra:1},{examples:[row],shards:[]},
 {examples:Array(33).fill(row),shards:Array(33).fill(shard)});
const combined=structuredClone(source);Object.assign(combined.language,{width:80,layers:1,heads:2,ffn:160,context:8});
const count=L.layout({width:80,layers:1,heads:2,ffn:160,context:8}).parameterCount,
 largeShard={...shard,gradients:new Float64Array(count)},
 tooWide=structuredClone(source);Object.assign(tooWide.language,{width:256,layers:1,heads:2,ffn:512,context:8});
let factories=0,clones=0,callbacks=0;const actualClone=globalThis.structuredClone,
 lane=createCausalComputeLane({workerFactory:()=>{factories++;throw Error('must not dispatch');}});
try{
 globalThis.structuredClone=(...args)=>{clones++;return actualClone(...args);};
 for(const data of invalid)assert.throws(()=>lane.start('causal-apply',source,data,{shouldCancel:()=>{callbacks++;return false;}}),
  error=>['GEOMETRIC_CAUSAL_GRADIENT_INVALID','GEOMETRIC_CAUSAL_REQUEST_INVALID','GEOMETRIC_CAUSAL_ROWS_INVALID'].includes(error.code)&&error.computeBeforeWork!==true);
 assert.throws(()=>lane.start('causal-gradient',source,{example:row,extra:1}),/GEOMETRIC_CAUSAL_REQUEST_INVALID/);
 assert.throws(()=>lane.start('causal-apply',combined,{examples:Array(32).fill(row),shards:Array(32).fill(largeShard)}),
  error=>error.code==='GEOMETRIC_COMPUTE_QUEUE_OVERFLOW'&&error.computeBeforeWork===true,'combined gradients are bounded independently of shared buffers');
 assert.throws(()=>lane.start('causal-gradient',tooWide,{example:row}),
  error=>error.code==='GEOMETRIC_COMPUTE_QUEUE_OVERFLOW'&&error.computeBeforeWork===true,'large layouts take only a pre-dispatch inline fallback');
 assert.equal(clones,0);assert.equal(factories,0);assert.equal(callbacks,0);assert.equal(lane.retainedInputArrayBytes,0);
}finally{globalThis.structuredClone=actualClone;lane.dispose();await closed();}
""")

    def test_gradient_terminal_admission_rejects_tampering_and_generation_replay(self):
        self.run_js(r"""
const causalSchema='gg.cloud-geometric.causal.compute.v1',source=(await C.enableCausalLanguageAsync(model(),{width:8,layers:1,heads:2,ffn:8,context:8})).model,
 row={group:'language',input:'a',target:'b'},valid=await C.gradientCausalKnowledgeAsync(source,row),
 scope='Owned request source and returned candidate typed-array buffers; latest published register pages/cache. Excludes in-flight core model/operand/scene clones, JS/runtime/GPU.';
let fake;
class Fake {
 constructor(){this.requests=[];queueMicrotask(()=>this.emit({kind:'ready',capability:'gg.cloud-geometric.causal.worker.v1'}));}
 emit(value){this.onmessage?.({data:{schema:causalSchema,...value}});}postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
}
const bytes=value=>{const buffers=new Set(),visit=v=>{if(ArrayBuffer.isView(v))buffers.add(v.buffer);else if(v&&typeof v==='object')for(const next of Object.values(v))visit(next);};visit(value);return [...buffers].reduce((sum,b)=>sum+b.byteLength,0);},
 receipt=()=>({...structuredClone(valid),workerResources:{sourceArrayBytes:bytes(source),candidateArrayBytes:0,registerBytes:0,registerCacheBytes:0,gradientBytes:valid.gradients.byteLength,scope}}),
 lane=createCausalComputeLane({workerFactory:()=>fake=new Fake()}),
 dispatched=async task=>{for(let i=0;i<200&&!task.started&&!task.done;i++)await new Promise(resolve=>setTimeout(resolve,1));assert.equal(task.started,true);return fake.requests.at(-1).id;};
try{
 for(const change of [v=>{v.example.target='c';},v=>{v.group='science';},v=>{v.gradients=new Float64Array(v.gradients.length-1);v.workerResources.gradientBytes=v.gradients.byteLength;},
  v=>{v.gradients[0]=Infinity;},v=>{v.answerLoss=NaN;},v=>{v.model=source;},v=>{v.workerResources.gradientBytes--;},v=>{v.updates=1;}]){
  const task=lane.start('causal-gradient',source,{example:row}),id=await dispatched(task),result=receipt();change(result);
  fake.emit({kind:'result',id,result});await assert.rejects(task.promise,/GEOMETRIC_CAUSAL_(GRADIENT|RESOURCES)_INVALID/);
  assert.equal(fake.stopped,true);assert.equal(task.admittedGradientFor(result,source),null);assert.equal(lane.retainedInputArrayBytes,0);
 }
 const cancelled=lane.start('causal-gradient',source,{example:row}),oldId=await dispatched(cancelled),old=fake,oldMessage=old.onmessage;
 cancelled.cancel();await assert.rejects(cancelled.promise,/GEOMETRIC_CANCELLED/);
 const next=lane.start('causal-gradient',source,{example:row}),id=await dispatched(next);
 oldMessage({data:{schema:causalSchema,kind:'result',id,result:receipt()}});
 assert.equal(next.done,false,'old-generation callback cannot settle a new job even with its id');
 fake.emit({kind:'result',id,result:receipt()});const actual=await next.promise;
 assert.equal(cancelled.admittedGradientFor(actual,source),null);assert.ok(next.admittedGradientFor(actual,source));
 assert.equal(next.admittedGradientFor(actual,source),null);
 const retired=lane.start('causal-gradient',source,{example:row}),retiredId=await dispatched(retired);
 fake.emit({kind:'result',id:retiredId,result:receipt()});const retiredResult=await retired.promise;
 lane.dispose();assert.equal(retired.admittedGradientFor(retiredResult,source),null,'disposed generation cannot bless an old receipt');
 const budget=lane.start('causal-gradient',source,{example:row}),budgetId=await dispatched(budget),limited={status:'BUDGET',gradients:null,
  workerResources:{sourceArrayBytes:bytes(source),candidateArrayBytes:0,gradientBytes:0,registerBytes:0,registerCacheBytes:0,scope}};
 fake.emit({kind:'result',id:budgetId,result:limited});const limitedResult=await budget.promise;
 assert.equal(limitedResult.status,'BUDGET');assert.equal(budget.admittedGradientFor(limitedResult,source),null);
}finally{lane.dispose();await closed();}
""")

    def test_real_routed_geometry_rejects_an_incorrect_cloud_before_presentation(self):
        self.run_js(r"""
let frames=0,tampered=false;
const lane=createCausalComputeLane({workerFactory:(url,opts)=>{
 const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});let callback=null;
 Object.defineProperty(worker,'onmessage',{configurable:true,set(value){callback=value;},get(){return event=>{
  if(event.data.kind==='geometry'&&event.data.event.registerSample.clouds.length){
   const clouds=event.data.event.registerSample.clouds;clouds[0]=(clouds[0]+1)%9;tampered=true;
  }callback?.(event);
 };}});return worker;
}});
try{
 const source=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),before=plain(source),
  task=lane.start('causal-train',source,{examples:d.train},{onGeometryPhase:event=>{if(event.registerSample.clouds.length)frames++;}});
 await assert.rejects(task.promise,/GEOMETRIC_CAUSAL_GEOMETRY_INVALID/);
 assert.equal(tampered,true);assert.equal(frames,0);assert.equal(plain(source),before);assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();await closed();}
""")

    def test_real_worker_score_train_growth_and_warm_continuation_are_exact(self):
        self.run_js(r"""
const workers=[],lane=createCausalComputeLane({workerFactory:(url,opts)=>{const w=new BrowserWorker(url,{...opts,dedicatedScope:true});workers.push(w);return w;}});
try{
 const source=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),before=plain(source),
  score=await C.scoreCausalKnowledgeAsync(source,d.validation),task=lane.start('causal-score',source,{examples:d.validation}),actual=await task.promise;
 assert.equal(task.started,true);assert.equal(task.done,true);for(const field of ['loss','accuracy','examples','groups','virtualTransitions'])assert.deepEqual(actual[field],score[field],field);
 let frames=0;const inline=await C.trainCausalKnowledgeAsync(source,d.train,{validationExamples:d.validation}),
  train=lane.start('causal-train',source,{examples:d.train,validationExamples:d.validation},{onGeometryPhase:event=>{
   frames++;assert.equal(event.source,'geometric-registers');assert.equal(event.verified,true);assert.ok(event.verificationScope.includes('Worker-observed'));
   assert.ok(event.registerSample.positions.length<=768);assert.ok(event.workerResources.sourceArrayBytes>0);
  }}),trained=await train.promise;
 for(const field of ['model','before','after','beforeLoss','afterLoss','gradNorm','validation','updates','examples','groups','virtualTransitions'])assert.deepEqual(trained[field],inline[field],field);
 assert.ok(frames>0);assert.ok(train.workerResources.candidateArrayBytes>0);assert.equal(lane.retainedInputArrayBytes,0);
 const description=train.admittedDescriptionFor(trained.model);assert.equal(description.language.parameterCount,C.describe(trained.model).language.parameterCount);
 assert.equal(train.admittedDescriptionFor(trained.model),null,'admission description is a one-shot byte-bound proof');
 const requested={kind:'ffn',add:1,seed:42},grown=await C.growCausalLanguageAsync(source,requested),
  expected=await C.trainCausalKnowledgeAsync(grown.model,d.train,{validationExamples:d.validation}),
  growth=await lane.start('causal-grow-train',source,{examples:d.train,validationExamples:d.validation},{growth:requested}).promise;
 for(const field of ['model','before','after','validation','gradNorm','virtualTransitions'])assert.deepEqual(growth[field],expected[field],field);
 assert.equal(growth.growth.beforeParameters,grown.beforeParameters);assert.equal(growth.growth.afterParameters,grown.afterParameters);
 assert.equal(workers.length,1);assert.equal(plain(source),before);
}finally{lane.dispose();await closed();}
""")

    def test_domain_balancing_crosses_real_worker_and_growth_admission(self):
        self.run_js(r"""
const workers=[],lane=createCausalComputeLane({workerFactory:(url,opts)=>{
 const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});workers.push(worker);return worker;
}});
try{
 const source=(await C.enableCausalLanguageAsync(model(),{width:8,layers:2,heads:2,ffn:12,context:32,factorRank:2,seed:42})).model,
  data=O.causalKnowledgeDataset(O.initSession(),{round:1,examplesPerDomain:2}),original=plain(source),
  opts={gradientStrategy:'domain-minnorm'},expected=await C.trainCausalKnowledgeAsync(source,data.train,{...opts,validationExamples:data.validation});
 let frames=0;const task=lane.start('causal-train',source,{examples:data.train,validationExamples:data.validation},{...opts,onGeometryPhase:()=>frames++}),actual=await task.promise;
 for(const key of ['model','before','after','gradNorm','validation','virtualTransitions'])assert.deepEqual(actual[key],expected[key],key);
 assert.ok(frames>0);assert.equal(task.admittedDescriptionFor(actual.model).language.parameterCount,C.describe(actual.model).language.parameterCount);
 const growth={kind:'ffn',add:1,seed:42},grown=await C.growCausalLanguageAsync(source,growth),
  reference=await C.trainCausalKnowledgeAsync(grown.model,data.train,{...opts,validationExamples:data.validation}),
  remote=await lane.start('causal-grow-train',source,{examples:data.train,validationExamples:data.validation},{...opts,growth}).promise;
 for(const key of ['model','before','after','gradNorm','validation'])assert.deepEqual(remote[key],reference[key],key);
 assert.equal(remote.growth.afterParameters,C.describe(grown.model).language.parameterCount);
 const shards=[];for(const example of data.train){const result=await lane.start('causal-gradient',source,{example}).promise;
  const {gradients,loss,answerLoss,accuracy,group}=result;shards.push({example,gradients,loss,answerLoss,accuracy,group});}
 const applied=await lane.start('causal-apply',source,{examples:data.train,validationExamples:data.validation,shards},opts).promise;
 for(const key of ['model','before','after','gradNorm','validation'])assert.deepEqual(applied[key],expected[key],key);
 assert.equal(lane.retainedInputArrayBytes,0);assert.equal(plain(source),original);
 for(const kind of ['causal-score','causal-gradient','causal-generate'])assert.throws(()=>lane.start(kind,source,
  kind==='causal-score'?{examples:data.validation}:kind==='causal-gradient'?{example:data.train[0]}:{prompt:'x'},opts),/OPTIONS_INVALID/);
 assert.throws(()=>lane.start('causal-train',source,{examples:data.train},{gradientStrategy:'wrong'}),/OPTIONS_INVALID/);
}finally{lane.dispose();await closed();}
""")

    def test_real_factor_worker_score_train_growth_and_generation_preserve_exact_projection_layout(self):
        self.run_js(r"""
const workers=[],lane=createCausalComputeLane({workerFactory:(url,opts)=>{
 const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});workers.push(worker);return worker;
}});
try{
 const source=(await C.enableCausalLanguageAsync(model(),{width:16,layers:2,heads:2,ffn:33,context:32,factorRank:2})).model,
  data=O.causalKnowledgeDataset(O.initSession()),before=plain(source),score=await C.scoreCausalKnowledgeAsync(source,data.validation),
  remoteScore=await lane.start('causal-score',source,{examples:data.validation}).promise;
 for(const field of ['loss','accuracy','examples','groups','virtualTransitions'])assert.deepEqual(remoteScore[field],score[field],field);
 const expected=await C.trainCausalKnowledgeAsync(source,data.train,{validationExamples:data.validation});let frames=0;
 const task=lane.start('causal-train',source,{examples:data.train,validationExamples:data.validation},{onGeometryPhase:event=>{
  if(event.registerSample.clouds.length)frames++;
 }}),trained=await task.promise;
 for(const field of ['model','before','after','gradNorm','validation','virtualTransitions'])assert.deepEqual(trained[field],expected[field],field);
 assert.ok(frames>0);assert.equal(trained.model.language.factorRank,2);
 const description=task.admittedDescriptionFor(trained.model);
 assert.equal(description.language.parameterCount,C.describe(trained.model).language.parameterCount);
 assert.equal(task.admittedDescriptionFor(trained.model),null);
 const growth={kind:'ffn',add:1,seed:42},grown=await C.growCausalLanguageAsync(source,growth),
  expectedGrowth=await C.trainCausalKnowledgeAsync(grown.model,data.train,{validationExamples:data.validation}),
  remoteGrowth=await lane.start('causal-grow-train',source,{examples:data.train,validationExamples:data.validation},{growth,onGeometryPhase:()=>{}}).promise;
 for(const field of ['model','before','after','gradNorm','validation'])assert.deepEqual(remoteGrowth[field],expectedGrowth[field],field);
 assert.equal(remoteGrowth.growth.beforeParameters,C.describe(source).language.parameterCount);
 assert.equal(remoteGrowth.growth.afterParameters,C.describe(grown.model).language.parameterCount);
 const opts={maxTokens:3,temperature:0,seed:9},local=await C.generateCausalLanguageAsync(source,'hej',opts),
  generated=await lane.start('causal-generate',source,{prompt:'hej'},opts).promise;
 for(const field of ['status','text','tokens','generatedTokens','virtualTransitions'])assert.deepEqual(generated[field],local[field],field);
 assert.equal(workers.length,1);assert.equal(plain(source),before);assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();await closed();}
""")

    def test_factor_rank_metadata_rejects_before_clone_callback_or_dispatch(self):
        self.run_js(r"""
const source=(await C.enableCausalLanguageAsync(model())).model,data=O.causalKnowledgeDataset(O.initSession()),
 invalid=[0,-1,source.language.width+1,1.5,'2',undefined,NaN].map(value=>{
  const model=structuredClone(source);model.language.factorRank=value;return model;
 });
const unknown=structuredClone(source);unknown.language.projectionRank=2;invalid.push(unknown);
let factories=0,clones=0,callbacks=0;const actualClone=globalThis.structuredClone,
 lane=createCausalComputeLane({workerFactory:()=>{factories++;throw Error('must not dispatch');}});
try{
 globalThis.structuredClone=(...args)=>{clones++;return actualClone(...args);};
 for(const model of invalid)assert.throws(()=>lane.start('causal-score',model,{examples:data.validation},
  {shouldCancel:()=>{callbacks++;return false;}}),/GEOMETRIC_COMPUTE_LANGUAGE_INVALID/);
 assert.equal(clones,0);assert.equal(factories,0);assert.equal(callbacks,0);assert.equal(lane.retainedInputArrayBytes,0);
}finally{globalThis.structuredClone=actualClone;lane.dispose();await closed();}
""")

    def test_factor_growth_weight_page_band_cannot_be_forged_as_register_scratch(self):
        self.run_js(r"""
const P=await import('./qml/components/engine/RelationCloudPagedGeometry.js');let tampered=false,shown=0;
const source=(await C.enableCausalLanguageAsync(model(),{width:16,layers:2,heads:2,ffn:33,context:32,factorRank:2})).model,
 growth={kind:'ffn',add:128,seed:42},grown=await C.growCausalLanguageAsync(source,growth),data=O.causalKnowledgeDataset(O.initSession()),
 start=Math.floor(2*source.language.offset/P.PAGE_BYTES),end=Math.floor((2*(source.language.offset+C.describe(grown.model).language.parameterCount)-1)/P.PAGE_BYTES),
 retained=new Set(source.tensor.memory.pages.map(page=>page.index));
let target=start;while(retained.has(target))target++;assert.ok(target<=end,'fixture has a newly claimed weight page');
const lane=createCausalComputeLane({workerFactory:(url,opts)=>{
 const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});let callback=null;
 Object.defineProperty(worker,'onmessage',{configurable:true,set(value){callback=value;},get(){return event=>{
  const sample=event.data.kind==='geometry'?event.data.event.registerSample:null;
  if(sample?.addresses.length){sample.addresses[0]=target*P.PAGE_BYTES;sample.clouds[0]=target%9;tampered=true;}
  callback?.(event);
 };}});return worker;
}});
try{
 const before=plain(source),task=lane.start('causal-grow-train',source,{examples:data.train},{growth,
  onGeometryPhase:event=>{if(event.registerSample.addresses.length)shown++;}});
 await assert.rejects(task.promise,/GEOMETRIC_CAUSAL_GEOMETRY_INVALID/);
 assert.equal(tampered,true);assert.equal(shown,0);assert.equal(plain(source),before);assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();await closed();}
""")

    def test_two_lanes_dispatch_on_separate_physical_threads_before_either_is_released(self):
        self.run_js(r"""
const gates=[],workers=[];
class GatedWorker {
 constructor(url,opts){
  const marker="parentPort.on('message',data=>globalThis.onmessage?.({data}));",
   replacement=`let held=null;parentPort.on('message',data=>{
    if(data?.__release){const request=held;held=null;globalThis.onmessage?.({data:request});}
    else if(data?.schema==='gg.cloud-geometric.causal.compute.v1'&&data.kind!=='ack'){
     held=data;parentPort.postMessage({__entered:true,id:data.id});
    }else globalThis.onmessage?.({data});});`,
   raw=workerBootstrap(url.href,{...opts,dedicatedScope:true}),at=raw.lastIndexOf(marker),code=raw.slice(0,at)+replacement+raw.slice(at+marker.length);
  assert.ok(code.includes(replacement));this.native=new NativeWorker(new URL('data:text/javascript;base64,'+Buffer.from(code).toString('base64')),
   {workerData:{heartbeats:nestedHeartbeats.buffer,depth:0,childSlot:0}});
  activeWorkers.add(this.native);this.native.on('exit',()=>activeWorkers.delete(this.native));
  this.native.on('message',data=>{if(data.__entered){gates.push(this);return;}this.onmessage?.({data});});
  this.native.on('error',error=>this.onerror?.(error));workers.push(this);
 }
 postMessage(value){this.native.postMessage(value);}terminate(){return this.native.terminate();}
}
const lanes=[createCausalComputeLane({workerFactory:(url,opts)=>new GatedWorker(url,opts)}),createCausalComputeLane({workerFactory:(url,opts)=>new GatedWorker(url,opts)})];
try{
 const source=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),
  a=lanes[0].start('causal-score',source,{examples:d.validation}),b=lanes[1].start('causal-train',source,{examples:d.train,validationExamples:d.validation});
 for(let i=0;i<400&&gates.length<2;i++)await new Promise(resolve=>setTimeout(resolve,5));
 assert.equal(gates.length,2,'both independent worker requests must arrive before either may compute');
 assert.notEqual(workers[0].native.threadId,workers[1].native.threadId);assert.ok(a.started&&b.started);assert.ok(!a.done&&!b.done);
 let mainHeartbeats=0;const timer=setInterval(()=>mainHeartbeats++,1);
 for(const worker of gates)worker.postMessage({__release:true});
 const results=await Promise.all([a.promise,b.promise]);clearInterval(timer);
 assert.ok(results.every(result=>result.status==='PASS'));assert.ok(mainHeartbeats>0,'Main remains responsive during worker calculations');
 assert.deepEqual(results[1].model,(await C.trainCausalKnowledgeAsync(source,d.train,{validationExamples:d.validation})).model);
}finally{for(const lane of lanes)lane.dispose();await closed();}
""")

    def test_inputs_owned_before_callbacks_and_cancellation_does_not_change_source(self):
        self.run_js(r"""
const lane=createCausalComputeLane({workerFactory:(url,opts)=>new BrowserWorker(url,{...opts,dedicatedScope:true})});
try{
 const source=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),original=structuredClone(source),
  data={examples:structuredClone(d.train),validationExamples:structuredClone(d.validation)},expected=await C.trainCausalKnowledgeAsync(source,d.train,{validationExamples:d.validation});let calls=0;
 const task=lane.start('causal-train',source,data,{shouldCancel:()=>{
  if(++calls===1){source.language.seed++;data.examples[0].input='bad';data.validationExamples[0].target='bad';}
  return false;
 }}),result=await task.promise;
 assert.deepEqual(result.model,expected.model);source.language.seed--;assert.deepEqual(source,original);
 const stopped=lane.start('causal-train',source,{examples:d.train},{onGeometryPhase:()=>stopped.cancel('GEOMETRIC_CANCELLED')});
 await assert.rejects(stopped.promise,/GEOMETRIC_CANCELLED/);assert.equal(stopped.done,true);assert.equal(lane.retainedInputArrayBytes,0);assert.deepEqual(source,original);
}finally{lane.dispose();await closed();}
""")

    def test_before_dispatch_unavailability_is_distinct_from_started_worker_failure(self):
        self.run_js(r"""
const source=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),
 unavailable=createCausalComputeLane({workerFactory:()=>{throw Error('missing');}});
try{const task=unavailable.start('causal-score',source,{examples:d.validation});
 await assert.rejects(task.promise,error=>error.computeBeforeWork===true&&task.started===false);
}finally{unavailable.dispose();}
let worker;
class FailsAfterStart {
 constructor(){queueMicrotask(()=>this.onmessage?.({data:{schema:'gg.cloud-geometric.causal.compute.v1',kind:'ready',capability:'gg.cloud-geometric.causal.worker.v1'}}));}
 postMessage(value){if(value.kind!=='ack')queueMicrotask(()=>this.onerror?.({preventDefault(){}}));}terminate(){this.stopped=true;}
}
const startedLane=createCausalComputeLane({workerFactory:()=>worker=new FailsAfterStart()});
try{const task=startedLane.start('causal-score',source,{examples:d.validation});
 await assert.rejects(task.promise,error=>error.computeBeforeWork===false&&task.started===true);assert.equal(worker.stopped,true);
}finally{startedLane.dispose();await closed();}
""")

    def test_forged_candidate_drift_and_invalid_geometry_fail_without_callback_or_late_adoption(self):
        self.run_js(r"""
const causalSchema='gg.cloud-geometric.causal.compute.v1',source=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),
 valid=await C.trainCausalKnowledgeAsync(source,d.train,{validationExamples:d.validation}),scope='Owned request source and returned candidate typed-array buffers; latest published register pages/cache. Excludes in-flight core model/operand/scene clones, JS/runtime/GPU.';
let fake,callbacks=0;
class Fake {
 constructor(){this.requests=[];queueMicrotask(()=>this.emit({kind:'ready',capability:'gg.cloud-geometric.causal.worker.v1'}));}
 emit(value){this.onmessage?.({data:{schema:causalSchema,...value}});}postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
}
const lane=createCausalComputeLane({workerFactory:()=>fake=new Fake()});
const dispatched=async task=>{for(let i=0;i<200&&!task.started&&!task.done;i++)await new Promise(resolve=>setTimeout(resolve,1));assert.equal(task.started,true);return fake.requests[0].id;};
const bytes=value=>{const buffers=new Set(),visit=v=>{if(ArrayBuffer.isView(v))buffers.add(v.buffer);else if(v&&typeof v==='object')for(const next of Object.values(v))visit(next);};visit(value);return [...buffers].reduce((sum,b)=>sum+b.byteLength,0);};
try{
 let task=lane.start('causal-train',source,{examples:d.train,validationExamples:d.validation}),id=await dispatched(task),forged=structuredClone(valid);
 forged.model.language.seed++;forged.workerResources={sourceArrayBytes:bytes(source),candidateArrayBytes:bytes(forged.model),registerBytes:0,registerCacheBytes:0,scope};
 fake.emit({kind:'result',id,result:forged});await assert.rejects(task.promise,/GEOMETRIC_CAUSAL_WORK_CHANGED/);assert.equal(fake.stopped,true);
 task=lane.start('causal-score',source,{examples:d.validation},{onGeometryPhase:()=>callbacks++});id=await dispatched(task);
 fake.emit({kind:'geometry',id,seq:1,event:{source:'geometric-registers'},workerResources:{sourceArrayBytes:1,candidateArrayBytes:0,registerBytes:0,registerCacheBytes:0,scope}});
 await assert.rejects(task.promise,/GEOMETRIC_CAUSAL_GEOMETRY_INVALID/);assert.equal(callbacks,0);assert.equal(lane.retainedInputArrayBytes,0);
}finally{lane.dispose();await closed();}
""")

    def test_one_geometry_credit_stays_bounded_and_terminal_does_not_wait_for_ack(self):
        self.run_js(r"""
let worker,frames=0;
const lane=createCausalComputeLane({workerFactory:(url,opts)=>{
 worker=new BrowserWorker(url,{...opts,dedicatedScope:true});const send=worker.postMessage.bind(worker);
 worker.postMessage=value=>{if(value.kind!=='ack')send(value);};return worker;
}});
try{
 const source=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),
  task=lane.start('causal-train',source,{examples:d.train,validationExamples:d.validation},{onGeometryPhase:()=>frames++}),result=await task.promise;
 assert.equal(result.status,'PASS');assert.equal(frames,1);assert.equal(worker.traffic.filter(value=>value.direction==='in'&&value.kind==='geometry').length,1);
 assert.equal(worker.traffic.filter(value=>value.direction==='in'&&value.kind==='result').length,1);
 assert.equal(task.workerResources.registerBytes,0);assert.equal(task.workerResources.registerCacheBytes,0);
}finally{lane.dispose();await closed();}
""")

    def test_unbound_resources_and_macro_metrics_cannot_be_blessed_by_valid_finite_numbers(self):
        self.run_js(r"""
const causalSchema='gg.cloud-geometric.causal.compute.v1',source=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),
 score=await C.scoreCausalKnowledgeAsync(source,d.validation),scope='Owned request source and returned candidate typed-array buffers; latest published register pages/cache. Excludes in-flight core model/operand/scene clones, JS/runtime/GPU.';
let fake;
class Fake {
 constructor(){this.requests=[];queueMicrotask(()=>this.emit({kind:'ready',capability:'gg.cloud-geometric.causal.worker.v1'}));}
 emit(value){this.onmessage?.({data:{schema:causalSchema,...value}});}postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
}
const bytes=value=>{const buffers=new Set(),visit=v=>{if(ArrayBuffer.isView(v))buffers.add(v.buffer);else if(v&&typeof v==='object')for(const next of Object.values(v))visit(next);};visit(value);return [...buffers].reduce((sum,b)=>sum+b.byteLength,0);},
 lane=createCausalComputeLane({workerFactory:()=>fake=new Fake()});
try{
 for(const fault of ['resources','metrics']){
  const task=lane.start('causal-score',source,{examples:d.validation});
  for(let i=0;i<200&&!task.started&&!task.done;i++)await new Promise(resolve=>setTimeout(resolve,1));assert.equal(task.started,true);
  const result={...structuredClone(score),workerResources:{sourceArrayBytes:bytes(source),candidateArrayBytes:0,registerBytes:0,registerCacheBytes:0,scope}};
  if(fault==='resources')result.workerResources.sourceArrayBytes--;
  else result.groups.language.loss+=.1;
  fake.emit({kind:'result',id:fake.requests[0].id,result});
  await assert.rejects(task.promise,fault==='resources'?/GEOMETRIC_CAUSAL_RESOURCES_INVALID/:/GEOMETRIC_CAUSAL_SCORE_INVALID/);
  assert.equal(fake.stopped,true);assert.equal(lane.retainedInputArrayBytes,0);
 }
}finally{lane.dispose();await closed();}
""")

    def test_preflight_transport_limits_reject_before_model_clone_or_worker_dispatch(self):
        self.run_js(r"""
const base=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),
 guest=C.attachGuest(base,Uint8Array.of(0x73,0,0x10,0),{entry:0,ramBytes:16384});
assert.equal((await C.scoreCausalKnowledgeAsync(guest,d.validation)).status,'PASS','larger guest is a legitimate inline Core model');
const large=C.cloneModel(base);
for(let index=100;index<100+4352;index++)large.tensor.memory.pages.push({index,cells:new Uint32Array(1024)});
C.validateModel(large); // 17 MiB of valid extra coordinate pages, not an invalid giant page.
let factories=0,clones=0,callbacks=0;const actualClone=globalThis.structuredClone,
 lane=createCausalComputeLane({workerFactory:()=>{factories++;throw Error('must not boot');}});
try{
 globalThis.structuredClone=(...args)=>{clones++;return actualClone(...args);};
 for(const [source,code] of [[guest,'GEOMETRIC_COMPUTE_REQUEST_INVALID'],[large,'GEOMETRIC_COMPUTE_QUEUE_OVERFLOW']]){
  assert.throws(()=>lane.start('causal-score',source,{examples:d.validation},{shouldCancel:()=>{callbacks++;return false;}}),
   error=>error.code===code&&error.computeBeforeWork===true);
 }
 assert.throws(()=>lane.start('causal-score',guest,{examples:[{group:'language',input:'x',target:''}]}),
  error=>error.code==='GEOMETRIC_CAUSAL_ROWS_INVALID'&&error.computeBeforeWork!==true);
 assert.throws(()=>lane.start('causal-score',guest,{examples:d.validation},{budgetMs:-1}),
  error=>error.code==='GEOMETRIC_CAUSAL_OPTIONS_INVALID'&&error.computeBeforeWork!==true);
 assert.equal(clones,0);assert.equal(factories,0);assert.equal(callbacks,0);assert.equal(lane.retainedInputArrayBytes,0);
}finally{globalThis.structuredClone=actualClone;lane.dispose();await closed();}
""")

    def test_growth_receipt_is_bound_to_requested_kind_seed_and_actual_parameter_counts(self):
        self.run_js(r"""
const causalSchema='gg.cloud-geometric.causal.compute.v1',source=(await C.enableCausalLanguageAsync(model())).model,d=O.causalKnowledgeDataset(O.initSession()),
 requested={kind:'ffn',add:1,seed:42},grown=await C.growCausalLanguageAsync(source,requested),
 trained=await C.trainCausalKnowledgeAsync(grown.model,d.train),control=await C.trainCausalKnowledgeAsync(source,d.train),
 scope='Owned request source and returned candidate typed-array buffers; latest published register pages/cache. Excludes in-flight core model/operand/scene clones, JS/runtime/GPU.';
let fake;
class Fake {
 constructor(){this.requests=[];queueMicrotask(()=>this.emit({kind:'ready',capability:'gg.cloud-geometric.causal.worker.v1'}));}
 emit(value){this.onmessage?.({data:{schema:causalSchema,...value}});}postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
}
const bytes=value=>{const buffers=new Set(),visit=v=>{if(ArrayBuffer.isView(v))buffers.add(v.buffer);else if(v&&typeof v==='object')for(const next of Object.values(v))visit(next);};visit(value);return [...buffers].reduce((sum,b)=>sum+b.byteLength,0);},
 lane=createCausalComputeLane({workerFactory:()=>fake=new Fake()});
try{
 for(const fault of ['kind','add','seed','beforeParameters','afterParameters','extra','unexpected']){
  const task=lane.start(fault==='unexpected'?'causal-train':'causal-grow-train',source,{examples:d.train},fault==='unexpected'?{}:{growth:requested});
  for(let i=0;i<200&&!task.started&&!task.done;i++)await new Promise(resolve=>setTimeout(resolve,1));assert.equal(task.started,true);
  const result={...structuredClone(fault==='unexpected'?control:trained),growth:{...requested,beforeParameters:grown.beforeParameters,afterParameters:grown.afterParameters}};
  if(fault==='kind')result.growth.kind='layer';else if(['add','seed','beforeParameters','afterParameters'].includes(fault))result.growth[fault]++;
  else if(fault==='extra')result.growth.fake=true;
  result.workerResources={sourceArrayBytes:bytes(source),candidateArrayBytes:bytes(result.model),registerBytes:0,registerCacheBytes:0,scope};
  fake.emit({kind:'result',id:fake.requests[0].id,result});await assert.rejects(task.promise,/GEOMETRIC_CAUSAL_GROWTH_RESULT_INVALID/);
  assert.equal(fake.stopped,true);
 }
}finally{lane.dispose();await closed();}
""")

    def test_real_generation_is_exact_warm_and_cancels_without_changing_the_machine(self):
        self.run_js(r"""
const workers=[],lane=createCausalComputeLane({workerFactory:(url,opts)=>{const worker=new BrowserWorker(url,{...opts,dedicatedScope:true});workers.push(worker);return worker;}});
try{
 const source=(await C.enableCausalLanguageAsync(model())).model,before=plain(source),
  options={maxTokens:12,temperature:.8,seed:1234},expected=await C.generateCausalLanguageAsync(source,'日本語 hej',options),
  data={prompt:'日本語 hej'},task=lane.start('causal-generate',source,data,options);
 data.prompt='changed';options.seed=4;const actual=await task.promise;
 for(const field of ['status','text','tokens','generatedTokens','virtualTransitions'])assert.deepEqual(actual[field],expected[field],field);
 assert.equal(actual.workerResources.candidateArrayBytes,0);assert.equal(task.admittedDescriptionFor(source),null);
 const empty=await lane.start('causal-generate',source,{prompt:''},{maxTokens:2}).promise;
 assert.deepEqual(empty.tokens,(await C.generateCausalLanguageAsync(source,'',{maxTokens:2})).tokens);
 const stopped=lane.start('causal-generate',source,{prompt:'hej'},{maxTokens:128,onGeometryPhase:()=>stopped.cancel('GEOMETRIC_CANCELLED')});
 await assert.rejects(stopped.promise,/GEOMETRIC_CANCELLED/);assert.equal(plain(source),before);assert.equal(lane.retainedInputArrayBytes,0);
 assert.equal(workers.length,1,'score/train/generate share the same warm nonresident lane');
}finally{lane.dispose();await closed();}
""")

    def test_generation_token_text_count_and_partial_budget_contract_is_checked(self):
        self.run_js(r"""
const causalSchema='gg.cloud-geometric.causal.compute.v1',source=(await C.enableCausalLanguageAsync(model())).model,
 scope='Owned request source and returned candidate typed-array buffers; latest published register pages/cache. Excludes in-flight core model/operand/scene clones, JS/runtime/GPU.';
let fake;
class Fake {
 constructor(){this.requests=[];queueMicrotask(()=>this.emit({kind:'ready',capability:'gg.cloud-geometric.causal.worker.v1'}));}
 emit(value){this.onmessage?.({data:{schema:causalSchema,...value}});}postMessage(value){this.requests.push(value);}terminate(){this.stopped=true;}
}
const bytes=value=>{const buffers=new Set(),visit=v=>{if(ArrayBuffer.isView(v))buffers.add(v.buffer);else if(v&&typeof v==='object')for(const next of Object.values(v))visit(next);};visit(value);return [...buffers].reduce((sum,b)=>sum+b.byteLength,0);},
 lane=createCausalComputeLane({workerFactory:()=>fake=new Fake()});
try{
 for(const fault of ['token','text','count','length','model','valid-budget']){
  const task=lane.start('causal-generate',source,{prompt:'hej'},{maxTokens:2});
  for(let i=0;i<200&&!task.started&&!task.done;i++)await new Promise(resolve=>setTimeout(resolve,1));assert.equal(task.started,true);
  const result={status:fault==='valid-budget'?'BUDGET':'PASS',text:'hi',tokens:Uint16Array.of(104,105),generatedTokens:2,cpuMs:1,virtualTransitions:5,
   workerResources:{sourceArrayBytes:bytes(source),candidateArrayBytes:0,registerBytes:0,registerCacheBytes:0,scope}};
  if(fault==='token')result.tokens[0]=258;
  if(fault==='text')result.text='bad';
  if(fault==='count')result.generatedTokens=1;
  if(fault==='length'){result.tokens=Uint16Array.of(104,105,106);result.generatedTokens=3;result.text='hij';}
  if(fault==='model'){result.model=source;result.workerResources.candidateArrayBytes=bytes(source);}
  fake.emit({kind:'result',id:fake.requests.at(-1).id,result});
  if(fault==='valid-budget')assert.equal((await task.promise).text,'hi');
  else{await assert.rejects(task.promise,/GEOMETRIC_CAUSAL_GENERATION_INVALID/);assert.equal(fake.stopped,true);}
 }
 assert.throws(()=>lane.start('causal-generate',source,{prompt:'日'.repeat(3000)}),/GEOMETRIC_CAUSAL_PROMPT_INVALID/);
 for(const opts of [{maxTokens:0},{maxTokens:129},{temperature:5},{seed:-1}])assert.throws(()=>lane.start('causal-generate',source,{prompt:'x'},opts),/GEOMETRIC_CAUSAL_OPTIONS_INVALID/);
}finally{lane.dispose();await closed();}
""")


if __name__ == '__main__':
    unittest.main()
