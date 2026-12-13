"""Bounded policy decisions, outcome credit and its owned replay material.

Real primary probabilities and coordinate SGD run only on RAM fixtures. These
checks do not claim Doom gameplay quality or an independent game reward gain.
"""
import unittest

from tests import test_game_engine_cloud_guest_workbench as fixture


POLICY_HARNESS = r"""
const D=await import('./qml/components/engine/RelationCloudDoomPolicy.js');
function decision(sequence,gameTic,extra={}){
 return {observation:{schema:'gg.guest-doom.observation.v1',sequence,gameTic,episode:1,phase:'level',map:1,
  health:100,ammo:10,kills:0,dead:false,levelComplete:false,x:0,y:0,...extra},
  frame:{sequence,gameTic,width:8,height:4,stride:32,format:'rgba8',pixels:new Uint8Array(128)}};
}
function spatialDecision(sequence,gameTic,extra={}){
 return decision(sequence,gameTic,{schema:'gg.guest-doom.observation.v2',angle:0,
  clearance:[1024,1024,1024,1024,1024],enemy:null,target:null,...extra});
}
const worldFacts=(rawKeys=0,gameTic=0,coverage=7)=>[4,8,1,1,2,1,rawKeys,coverage,gameTic];
function referencedDecision(sequence,gameTic,extra={}){
 return spatialDecision(sequence,gameTic,{schema:'gg.guest-doom.observation.v3',world:worldFacts(0,gameTic),
  reference:null,...extra});
}
function actionHead(action,sensor='m',extraBias={}){
 const model=C.createModel(scene(),O.OMNI_VOCAB,{hidden:4,context:16,seed:42}),s=C.inspect(model),words=s.words;
 for(const name of ['inputW','hiddenBias','outputW','outputBias']){
  const p=s.layout.segments[name];words.fill(0,p.offset,p.offset+p.length);
 }
 words[s.layout.segments.outputBias.offset+model.vocab.indexOf(sensor)]=4*1024;
 words[s.layout.segments.outputBias.offset+model.vocab.indexOf(action)]=6*1024;
 for(const [symbol,value] of Object.entries(extraBias))words[s.layout.segments.outputBias.offset+model.vocab.indexOf(symbol)]=value*1024;
 const observed=V.read(Geo.observeGeometry(model.scene.geometry,model.scene.time),{wordCount:words.length});
 model.scene.geometry.localPositions=V.projectLocal(words,observed.layout,model.scene.geometry.localPositions);return C.validateModel(model);
}
const replayRow=(digit='1',target='f',score=1)=>({input:['d','a','l','9','1','a','4','1',digit,...'0000000'],target,score});
"""


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudDoomPolicyTests(unittest.TestCase):
    def test_continuous_learning_keeps_one_compiled_guest_running_through_four_replay_drains(self):
        self.run_js(r"""
// One owned architectural guest emits68 actual telemetry/present pairs for
//64 NN decisions and4 nonstopping action replans. This is not a Doom proof.
const head=actionHead('a','p'),words=[I(17,0,11),ECALL],textStart=8192,pixelAt=65536,keysAt=65792,
 image=new Uint8Array(70000),view=new DataView(image.buffer);
for(let sequence=1;sequence<=68;sequence++){
 const record=referencedDecision(sequence,sequence*7,{x:sequence*64*65536,
  reference:[6,0,5000-sequence*32,11,2,20,0,4]}).observation,
  text=new TextEncoder().encode('GG_DOOM_OBS:'+JSON.stringify(record)+'\n'),at=textStart+(sequence-1)*768;
 assert.ok(text.length<=768);image.set(text,at);
 words.push(...li(10,at),...li(11,text.length),I(17,0,5),ECALL,
  ...li(10,pixelAt),I(11,0,2),I(12,0,1),I(13,0,8),I(14,0,0),...li(16,sequence*7),I(17,0,2),ECALL,
  I(17,0,4),ECALL,...li(5,keysAt+(sequence-1)*4),ST(5,10));
}words.push(HALT);assert.ok(words.length*4<=textStart);words.forEach((value,i)=>view.setUint32(i*4,value,true));
image.set([255,0,0,255,0,255,0,255],pixelAt);
const source=C.attachGuest(head,image,{entry:0,ramBytes:131072}),before=plain(source),learned=parameters(source),
 kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),
 learner=await C.createGuestLearningViewAsync(source),learnerBefore=plain(learner),
 policy=D.createDoomPolicy({vocab:head.vocab,seed:1,now:()=>0,untilPause:true,continuousLearning:true,replayAvailable:true}),
 events=[],drains=[];let frames=0,predictions=0,previousRetired=0;
try{
 const result=await C.runProcessorAsync(source,{kernel,continuous:true,instructions:10000,guestNow:()=>0,
  onFrame:frame=>{assert.equal(frame.sequence,++frames);},
  onProgress:event=>{assert.ok(event.retiredInstructions>=previousRetired);previousRetired=event.retiredInstructions;},
  onDecision:async(event,{signal})=>{
   const beforeDecisions=policy.status().decisions,response=await policy.decide(event,undefined,{signal,withPredictor:run=>C.withPrimaryPredictorAsync(learner,
    predict=>run(async input=>{assert.equal(input[6],beforeDecisions%16===0?'a':'b',
     'Replay draining preserves action ownership; the independent bounded replan starts a fresh action interval');
     predictions++;const result=await predict(input);assert.equal(result.status,'PASS');return result;}),{maxPredictions:2})});
   assert.equal(response.stop,false);events.push(...response.events);
   const state=policy.status();assert.ok(state.pendingRows<=16);assert.equal(state.trainingReady,policy.trainingReady());
   const unchanged=plain(state);policy.trainingReady();policy.trainingReady();assert.equal(plain(policy.status()),unchanged,'Readiness is pure');
   if(policy.trainingReady()){
    drains.push(state.decisions);const rows=policy.takeReplay();assert.ok(rows.length>0&&rows.length<=16);
    assert.ok(rows.every(row=>row.input.every(token=>head.vocab.includes(token))));
    rows[0].input.fill('caller mutation');assert.equal(policy.trainingReady(),false);assert.equal(policy.status().pendingRows,0);
   }
   return response;
  }});
 assert.equal(result.stopReason,'HALTED');assert.equal(frames,68);assert.equal(policy.status().decisions,64);assert.equal(predictions,128);
 assert.deepEqual(drains,[16,32,48,64]);assert.deepEqual(events,Array.from({length:4},()=>[
  {key:0xad,pressed:true},{key:0xad,pressed:false}]).flat(),
  'Each bounded action segment releases its key without stopping or exporting the running guest');
 const consumed=C.readGuestMemory(result.model,keysAt,68*4),keys=new DataView(consumed.buffer,consumed.byteOffset,consumed.byteLength);
 for(let index=0;index<68;index++)assert.equal(keys.getUint32(index*4,true),index%17===0?0x800100ad:index%17===16?0x800000ad:0);
 assert.equal(result.receipt.decisionCount,68);assert.equal(result.receipt.releasedDecisionKeys,0,'The fourth replan already released the final agent key before the real halt');
 assert.equal(policy.status().continuousLearning,true);assert.equal(policy.status().outcomes.newTiles,60,
  'Keyless intervals are baselined and the existing64tile novelty bound is retained');
 assert.equal(plain(source),before);assert.equal(plain(learner),learnerBefore);assert.deepEqual(parameters(result.model),learned);
}finally{policy.stop('TEST_DONE');C.releaseGuestLearningView(learner);}
""")

    def test_continuous_replay_drain_preserves_pending_outcome_credit_without_replaying_it(self):
        self.run_js(r"""
const head=actionHead('h'),policy=D.createDoomPolicy({vocab:head.vocab,seed:12345,now:()=>0,continuousLearning:true});
const first=await policy.decide(decision(1,0),input=>C.predictAsync(head,input));assert.equal(first.stop,false);
policy.takeReplay();const positive=decision(2,7,{kills:1}),response=await policy.decide(positive,input=>C.predictAsync(head,input));
assert.deepEqual(response.events,[]);assert.equal(policy.status().outcomes.kills,1);
const rows=policy.takeReplay();assert.equal(rows.length,2);assert.equal(rows[1].target,'h','Credit belongs to the action held across the drain');
await policy.decide(positive,()=>assert.fail('The same observed frame is never predicted or credited twice'));
assert.equal(policy.status().outcomes.kills,1);assert.equal(policy.status().pendingRows,0);
await policy.decide(decision(3,14,{kills:1}),input=>C.predictAsync(head,input));
assert.equal(policy.status().outcomes.kills,1);assert.equal(policy.status().pendingRows,0);
await policy.decide(decision(4,21,{kills:2}),input=>C.predictAsync(head,input));assert.equal(policy.status().outcomes.kills,2);
assert.equal(policy.takeReplay().length,2,'A later actual outcome produces its own bounded labels');
assert.deepEqual(policy.stop('MANUAL'),[{key:0xad,pressed:false},{key:0x9d,pressed:false}]);assert.equal(policy.trainingReady(),false);
const directed=D.createDoomPolicy({vocab:head.vocab,now:()=>0,untilPause:true,continuousLearning:true,replayAvailable:true}),
 at=(sequence,kills=0)=>referencedDecision(sequence,(sequence-1)*7,{x:sequence*64*65536,kills});let predictions=0;
const predict=input=>{predictions++;return C.predictAsync(head,input);};
for(let sequence=1;sequence<=16;sequence++)await directed.decide(at(sequence),predict);
directed.takeReplay();const before=predictions,replan=await directed.decide(at(17,1),predict);
assert.equal(replan.stop,false);assert.deepEqual(replan.events,[{key:0xad,pressed:false}]);assert.equal(predictions,before);
assert.equal(directed.status().outcomes.kills,1);const credited=directed.takeReplay();assert.ok(credited.some(row=>row.target==='b'));
const score=directed.status().score;await directed.decide(at(18,2),predict);
assert.equal(directed.status().outcomes.kills,1,'A kill observed over the keyless replan interval has no previous executed action to credit');
assert.equal(directed.status().score,score);assert.equal(directed.status().pendingRows,0);
await directed.decide(at(19,3),predict);assert.equal(directed.status().outcomes.kills,2);
assert.ok(directed.takeReplay().every(row=>row.target==='b'||row.target==='p'));
assert.ok(directed.status().latest.reward>0,'A later executed interval regains normal outcome credit');
""")

    def test_continuous_learning_readiness_and_finite_limits_are_explicit(self):
        self.run_js(r"""
for(const continuousLearning of [null,1,'yes'])assert.throws(()=>D.createDoomPolicy({vocab:O.OMNI_VOCAB,continuousLearning}),/OPTIONS_INVALID/);
const defaults=D.createDoomPolicy({vocab:O.OMNI_VOCAB,now:()=>0});assert.equal(defaults.status().continuousLearning,false);assert.equal(defaults.trainingReady(),false);
let samples=0;const head=actionHead('f'),policy=D.createDoomPolicy({vocab:head.vocab,seed:12345,now:()=>{samples++;return 0;},
 continuousLearning:true,replayAvailable:true,maxDecisions:17});
for(let sequence=1;sequence<=16;sequence++)await policy.decide(decision(sequence,(sequence-1)*7),input=>C.predictAsync(head,input));
assert.equal(policy.trainingReady(),true);assert.equal(policy.status().trainingReady,true);
const sampled=samples,before=plain(policy.status());for(let i=0;i<8;i++)assert.equal(policy.trainingReady(),true);
assert.equal(samples,sampled,'Readiness does not sample the clock or change cadence');assert.equal(plain(policy.status()),before);
assert.deepEqual(policy.takeReplay(),[]);assert.equal(policy.trainingReady(),false);
const predictions=policy.status().predictionCalls,replan=await policy.decide(decision(17,112),()=>assert.fail('A local action replan predicts no new action'));
assert.equal(replan.stop,false);assert.ok(replan.events.every(event=>!event.pressed));assert.equal(policy.status().decisions,16);
assert.equal(policy.status().predictionCalls,predictions);assert.equal(policy.status().enabled,true);
const final=await policy.decide(decision(18,119),input=>C.predictAsync(head,input));assert.equal(final.stop,true);
assert.equal(policy.status().reason,'LIMIT');assert.equal(policy.status().enabled,false);assert.equal(policy.trainingReady(),false);
const noReplay=D.createDoomPolicy({vocab:head.vocab,seed:12345,now:()=>0,untilPause:true,continuousLearning:true});
for(let sequence=1;sequence<=18;sequence++)await noReplay.decide(decision(sequence,(sequence-1)*7),input=>C.predictAsync(head,input));
assert.equal(noReplay.status().decisions,18,'Without measured or retained replay the old policy did not insert an action replan');
""")

    def test_goal_guidance_is_default_deterministic_and_keeps_two_real_primary_predictions(self):
        self.run_js(r"""
for(const [bearing,action,key]of [[80,'d',0xac],[-80,'e',0xae],[0,'b',0xad]])for(const seed of [1,12345]){
 const head=actionHead('a','p',{e:5,d:4}),before=plain(head),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed,now:()=>0}),inputs=[],
  event=referencedDecision(1,0,{reference:[6,bearing,200,11,2,20,0,2]}),
  result=await policy.decide(event,input=>{inputs.push([...input]);return C.predictAsync(head,input);}),state=policy.status();
 assert.deepEqual(result.events,[{key,pressed:true}]);assert.equal(inputs.length,2);assert.equal(state.predictionCalls,2);
 assert.equal(state.guidedChoices,2);assert.equal(state.modelChoices,0);assert.equal(state.explorations,0);
 assert.equal(state.goalDirected,true);assert.equal(state.perception.focus,'n');assert.equal(state.perception.guidance.action,action);
 assert.equal(state.perception.guidance.source,'programmed-goal-guidance');assert.equal(state.perception.guidance.bearing,bearing);
 assert.equal(state.pendingRows,0,'A programmed suggestion is not an achieved outcome');assert.equal(plain(head),before);
}
assert.throws(()=>D.createDoomPolicy({vocab:O.OMNI_VOCAB,goalDirected:'yes'}),/OPTIONS_INVALID/);
""")

    def test_goal_guidance_approaches_then_pulses_use_and_supports_global_exit_switches(self):
        self.run_js(r"""
for(const kind of [1,2]){
 const head=actionHead('g','p'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),actions=[];
 for(let sequence=1;sequence<=4;sequence++){
  const distance=sequence===1?96:48,event=referencedDecision(sequence,(sequence-1)*7,
   {x:sequence===1?0:48*65536,clearance:[1024,1024,sequence===1?96:24,1024,1024],reference:[kind,0,distance,11,2,20,0,0]});
  await policy.decide(event,input=>C.predictAsync(head,input));const perception=policy.status().perception;
  actions.push(perception.guidance.action);
  if(kind===1){assert.equal(perception.goalLabel,'Använd passage eller reglage');
   if(sequence===1)assert.equal(perception.guidance.reason,'Använd passagen eller reglaget på vägen mot målet');}
  if(sequence===2)assert.equal(perception.guidance.reason,'Pulsa användning nära passagen eller reglaget');
  if(sequence===3)assert.equal(perception.guidance.reason,'Släpp användning och pröva vägen vidare');
  if(sequence===2)policy.takeReplay();
 }assert.deepEqual(actions,['b','g','b','g']);
 assert.equal(policy.status().pendingRows,0,'Pulsing use without a measured opening never creates a success label');
 assert.equal(policy.status().spatialOutcomes.doorsOpened,0);
}
const head=actionHead('g','p'),sector=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:1,now:()=>0});
await sector.decide(referencedDecision(1,0,{health:1,reference:[2,0,32,0x80000001,2,0x80000001,0,0]}),input=>C.predictAsync(head,input));
assert.equal(sector.status().perception.guidance.action,'b','A damaging-sector finale is entered rather than treated as a use switch or health detour');
const labelHead=actionHead('g','n'),local=D.createDoomPolicy({vocab:head.vocab,seed:12345,now:()=>0}),
 legacy=D.createDoomPolicy({vocab:head.vocab,seed:12345,now:()=>0});
await local.decide(referencedDecision(1,0,{target:[1,0,48,11]}),input=>C.predictAsync(head,input));
assert.equal(local.status().perception.goalLabel,'Använd passage eller reglage');
await legacy.decide(spatialDecision(1,0,{target:[1,0,48,11]}),input=>C.predictAsync(labelHead,input));
assert.equal(legacy.status().perception.goalLabel,'Undersök passage eller reglage');
""")

    def test_goal_guidance_prioritizes_prerequisites_resources_and_actual_close_threats(self):
        self.run_js(r"""
for(const [extra,focus,goal]of [
 [{reference:[6,45,128,11,3,200,1,2],enemy:[0,400]},'n','i'],
 [{health:10,reference:[4,0,64,11,4,20,0,0],enemy:[0,80]},'n','h'],
 [{ammo:0,reference:[5,0,64,11,5,20,0,0]},'n','j'],
 [{reference:[6,-60,128,11,2,20,0,2],enemy:[30,48]},'m','f']
]){
 const head=actionHead('e','p'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});
 await policy.decide(referencedDecision(1,0,extra),input=>C.predictAsync(head,input));const state=policy.status();
 assert.equal(state.perception.focus,focus);assert.equal(state.perception.goal,goal);assert.equal(state.pendingRows,0);
}
const head=actionHead('g','n'),locked=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:1,now:()=>0});
await locked.decide(referencedDecision(1,0,{reference:[1,0,32,11,2,20,1,1]}),input=>C.predictAsync(head,input));
const state=locked.status();assert.equal(state.perception.guidance.missingKeyColors,1);assert.equal(state.perception.keyColors,0);
assert.ok(!state.perception.allowed.includes('g'));assert.equal(state.pendingRows,0);assert.equal(state.perception.focus,'p');
""")

    def test_goal_guidance_keeps_recovery_across_suspension_and_resets_it_on_new_map(self):
        self.run_js(r"""
const head=actionHead('g','p'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
 at=(sequence,map=1)=>referencedDecision(sequence,(sequence-1)*7,{map,clearance:[96,96,0,32,32],reference:[6,0,200,11,2,20,0,2]}),steps=[];
for(let sequence=1;sequence<=4;sequence++){await policy.decide(at(sequence),input=>C.predictAsync(head,input));steps.push(policy.status().perception.guidance.recoveryStep);}
assert.deepEqual(steps,[0,0,0,1]);assert.equal(policy.status().perception.guidance.action,'c');
policy.takeReplay();policy.suspend();const flipped=at(5);flipped.observation.clearance=[32,32,0,96,96];
await policy.decide(flipped,input=>C.predictAsync(head,input));
assert.equal(policy.status().perception.guidance.recoveryStep,2,'A learning drain does not restart the escape sequence');
assert.equal(policy.status().perception.guidance.action,'d','An active recovery retains its bounded turn direction');
for(let sequence=6;sequence<=7;sequence++)await policy.decide(at(sequence),input=>C.predictAsync(head,input));
assert.equal(policy.status().perception.guidance.recoveryStep,4,'The recovery sequence has a bounded fourth step');
await policy.decide(at(8,2),input=>C.predictAsync(head,input));assert.equal(policy.status().perception.guidance.recoveryStep,0);
assert.equal(policy.status().perception.guidance.stalledIntervals,0);assert.equal(policy.status().pendingRows,0);
const fresh=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});
await fresh.decide(at(1),input=>C.predictAsync(head,input));assert.equal(fresh.status().perception.guidance.action,'d');
const changed=at(2);changed.observation.clearance=[32,32,0,96,96];await fresh.decide(changed,input=>C.predictAsync(head,input));
assert.equal(fresh.status().perception.guidance.recoveryStep,0);assert.equal(fresh.status().perception.guidance.action,'e',
 'Before recovery, normal blocked navigation follows the current clearer side instead of its old entry rays');
""")

    def test_native_wait_releases_use_until_actual_opening_without_false_progress_or_timeout(self):
        self.run_js(r"""
const head=actionHead('g','n'),before=plain(head),policy=D.createDoomPolicy({vocab:head.vocab,now:()=>0,untilPause:true,
 continuousLearning:true,replayAvailable:true});let predictions=0,scopes=0;
const at=(sequence,kind,extra={})=>referencedDecision(sequence,(sequence-1)*7,{schema:'gg.guest-doom.observation.v4',execution:[0,7,0],
 clearance:[1024,1024,24,1024,1024],reference:[kind,0,32,11,2,20,0,1],...extra}),
 decide=event=>policy.decide(event,undefined,{withPredictor:run=>{
  scopes++;return C.withPrimaryPredictorAsync(head,predict=>run(async input=>{predictions++;assert.equal(input.length,16);
   const result=await predict(input);assert.equal(result.status,'PASS');assert.equal(result.executedTransitions,3);return result;
  }),{maxPredictions:2});
 }});
assert.deepEqual((await decide(at(1,1))).events,[{key:32,pressed:true}]);
assert.deepEqual((await decide(at(2,7,{reference:[7,170,20,11,2,20,0,1]}))).events,[{key:32,pressed:false}],
 'Native opening state releases USE before any turn or recovery command');
for(let sequence=3;sequence<=20;sequence++){
 const response=await decide(at(sequence,7,{reference:[7,sequence%2?170:-170,sequence%2?18:32,11,2,20,0,1]})),state=policy.status();
 assert.deepEqual(response.events,[]);assert.equal(response.stop,false);assert.equal(state.enabled,true);
 assert.equal(state.perception.guidance.action,'a');assert.equal(state.perception.goalLabel,'Vänta på passage');
 assert.equal(state.perception.guidance.stalledIntervals,0);assert.equal(state.perception.guidance.recoveryStep,0);
 assert.equal(state.perception.guidance.useAttempts,0);assert.equal(state.pendingRows,0);
 assert.equal(state.spatialOutcomes.approach,0);assert.equal(state.spatialOutcomes.alignment,0);assert.equal(state.spatialOutcomes.doorsOpened,0);
 assert.equal(predictions,2*state.decisions);assert.equal(scopes,state.decisions);
}
assert.equal(policy.status().decisions,19,'The independent16-action replan still happens without stopping the VM');
const opened=await decide(at(21,6,{clearance:[1024,1024,128,1024,1024]}));
assert.deepEqual(opened.events,[{key:0xad,pressed:true}]);assert.equal(policy.status().spatialOutcomes.doorsOpened,1);
assert.ok(policy.status().latest.reward>0);const credited=policy.takeReplay();assert.ok(credited.length>0);
assert.ok(credited.every(row=>row.target==='n'||row.target==='a'),
 'Observed opening credits only the actually executed wait intervals, not a fictional new USE');
assert.deepEqual((await decide(at(22,1))).events,[{key:0xad,pressed:false},{key:32,pressed:true}],
 'A native closing/idle USE role restores the existing use action');
assert.deepEqual((await decide(at(23,7))).events,[{key:32,pressed:false}]);
policy.takeReplay();assert.deepEqual(policy.suspend(),[]);await decide(at(24,7));
assert.equal(policy.status().pendingRows,0,'A pause does not invent an opening or replay a prior interval');
assert.equal(policy.status().perception.guidance.action,'a');const count=predictions;
assert.deepEqual(policy.stop('PAUSED'),[]);await decide(at(25,7));assert.equal(predictions,count);assert.equal(policy.status().reason,'PAUSED');
assert.equal(plain(head),before,'WAIT uses the same unchanged primary network');
""")

    def test_native_wait_preserves_existing_threat_resource_and_lifecycle_priorities(self):
        self.run_js(r"""
const head=actionHead('g','n'),cases=[
 [{enemy:[0,48]},'m','f'],
 [{health:10,enemy:[0,80],reference:[7,0,32,11,4,20,0,1]},'n','a'],
 [{health:10,enemy:[0,48],reference:[7,0,32,11,4,20,0,1]},'m','f'],
 [{ammo:0,enemy:[0,80],reference:[7,0,32,11,5,20,0,1]},'n','a'],
 [{dead:true,health:0},'p','g']
];
for(const [extra,focus,action]of cases){
 const policy=D.createDoomPolicy({vocab:head.vocab,now:()=>0,untilPause:true,continuousLearning:true});let predictions=0;
 await policy.decide(referencedDecision(1,0,{schema:'gg.guest-doom.observation.v4',execution:[0,7,0],
  clearance:[1024,1024,24,1024,1024],reference:[7,0,32,11,2,20,0,1],...extra}),undefined,
  {withPredictor:run=>C.withPrimaryPredictorAsync(head,predict=>run(async input=>{predictions++;
   const result=await predict(input);assert.equal(result.status,'PASS');return result;}),{maxPredictions:2})});
 const state=policy.status();assert.equal(predictions,2);assert.equal(state.perception.focus,focus);
 assert.equal(state.perception.guidance.action,action);assert.equal(state.pendingRows,0);assert.equal(state.outcomes.completed,0);
}
""")

    def test_body_valid_actor_corner_uses_point_clearance_without_inflating_the_policy_margin(self):
        self.run_js(r"""
const head=actionHead('a','p'),before=plain(head),cases=[
 {clearance:[1024,53,1024,1024,1024],action:'b',key:0xad},
 {clearance:[1024,8,1024,1024,1024],action:'e',key:0xae}
];
// For radius16 actors/player, C's generated corner is(38,-38). Headingnorth
// toward(38,80) is body-clear. The NWpoint ray crosses the actor at~53units;
// inflating that ray by player radius instead reports~8 and adds its margin
// a second time. C tests separately prove the producer/body geometry.
for(const {clearance,action,key}of cases){
 const policy=D.createDoomPolicy({vocab:head.vocab,now:()=>0,untilPause:true,continuousLearning:true});let predictions=0,scopes=0;
 const response=await policy.decide(referencedDecision(1,0,{x:38*65536,y:-38*65536,angle:0x40000000,
  clearance,reference:[6,0,118,11,2,20,0,2]}),undefined,{withPredictor:run=>{
  scopes++;return C.withPrimaryPredictorAsync(head,predict=>run(async input=>{
   predictions++;const result=await predict(input);assert.equal(result.status,'PASS');
   assert.equal(result.executedTransitions,3);assert.equal(result.updates,0);return result;
  }),{maxPredictions:2});
 }}),state=policy.status();
 assert.equal(scopes,1);assert.equal(predictions,2);assert.equal(state.predictionCalls,2);assert.equal(state.decisions,1);
 assert.equal(state.perception.guidance.action,action);assert.deepEqual(state.perception.allowed,[action]);
 assert.deepEqual(response.events,[{key,pressed:true}]);assert.equal(response.stop,false);
 assert.equal(state.pendingRows,0);assert.equal(state.outcomes.completed,0);assert.equal(state.perception.guidance.bearing,0);
 assert.equal(plain(head),before,'Both admitted comparisons use the same unchanged primary network');
}
""")

    def test_incomplete_world_route_holds_without_masking_real_targets_or_threats(self):
        self.run_js(r"""
const head=actionHead('h','n'),cases=[
 [{world:worldFacts(0,0,3)},'a',true],
 [{world:worldFacts(0,0,7)},'b',false],
 [{world:worldFacts(0,0,3),reference:[6,0,200,11,2,20,0,2]},'b',false],
 [{world:worldFacts(0,0,3),enemy:[0,48]},'f',false],
 [{world:worldFacts(0,0,3),health:10,target:[4,0,200,11]},'b',false]
];
for(const schema of ['gg.guest-doom.observation.v3','gg.guest-doom.observation.v4'])for(const [extra,action,incomplete]of cases){
 const policy=D.createDoomPolicy({vocab:head.vocab,now:()=>0,untilPause:true,continuousLearning:true});let predictions=0;
 const result=await policy.decide(referencedDecision(1,0,{...extra,schema,...(schema.endsWith('v4')?{execution:[0,7,0]}:{})}),input=>{
  predictions++;return C.predictAsync(head,input);
 }),state=policy.status();
 assert.equal(predictions,2);assert.equal(state.predictionCalls,2);assert.equal(state.decisions,1);
 assert.equal(state.perception.guidance.action,action);assert.equal(state.perception.guidance.incompleteRoute,incomplete);
 assert.equal(result.stop,false);assert.equal(state.enabled,true);assert.equal(state.pendingRows,0);assert.equal(state.outcomes.completed,0);
 if(incomplete){assert.deepEqual(result.events,[]);assert.equal(state.perception.goalLabel,'Ruttunderlag ofullständigt');
  assert.equal(state.perception.guidance.reason,'Ofullständigt ruttunderlag; ingen verifierad delpunkt att följa');}
}
const policy=D.createDoomPolicy({vocab:head.vocab,now:()=>0,untilPause:true,continuousLearning:true}),
 predict=input=>C.predictAsync(head,input);
await policy.decide(referencedDecision(1,0,{world:worldFacts(0,0,3)}),predict);
await policy.decide(referencedDecision(2,7,{health:90,world:worldFacts(0,7,3)}),predict);
assert.equal(policy.status().perception.guidance.incompleteRoute,false);
assert.equal(policy.status().perception.guidance.action,'b','Fresh actual damage preserves existing self-preserving movement');
assert.equal(policy.status().outcomes.damage,10);assert.equal(policy.status().pendingRows,0);
""")

    def test_goal_stall_detection_uses_current_waypoint_progress_without_rewarding_old_extrema(self):
        self.run_js(r"""
const head=actionHead('a','p'),policy=D.createDoomPolicy({vocab:head.vocab,now:()=>0,untilPause:true,continuousLearning:true}),
 trajectory=[[80,0],[140,60],[130,60],[130,40],[120,40],[120,20],[110,20],[110,10],[100,10]],states=[];
// Declared poses keep the same target at x80. Corrective distance-only and
// bearing-only intervals remain worse than the initial80units/0degree best.
for(let index=0;index<trajectory.length;index++){
 const [distance,bearing]=trajectory[index],event=referencedDecision(index+1,index*7,
  {x:(80-distance)*65536,angle:Math.round((360-bearing)/360*2**32)>>>0,reference:[6,bearing,distance,11,2,20,0,2]});
 await policy.decide(event,input=>C.predictAsync(head,input));states.push(policy.status().perception.guidance);
 if(index===1)policy.takeReplay();
}
assert.deepEqual(states.map(state=>state.recoveryStep),Array(9).fill(0),
 'Genuine corrections toward the same waypoint do not become false recovery after a detour');
assert.deepEqual(states.map(state=>state.stalledIntervals),[0,1,0,0,0,0,0,0,0]);
assert.equal(states.at(-1).action,'b');assert.equal(policy.status().spatialOutcomes.approach,0);
assert.equal(policy.status().spatialOutcomes.alignment,0);assert.equal(policy.status().pendingRows,0,
 'Returning toward old extrema changes control progress but invents no positive replay');
for(let sequence=10;sequence<=12;sequence++){
 await policy.decide(referencedDecision(sequence,(sequence-1)*7,{x:-20*65536,
  clearance:[96,96,0,32,32],reference:[6,10,100,11,2,20,0,2]}),input=>C.predictAsync(head,input));
 const guidance=policy.status().perception.guidance;assert.equal(guidance.stalledIntervals,sequence-9);
 assert.equal(guidance.recoveryStep,sequence===12?1:0);
}
assert.equal(policy.status().perception.guidance.action,'c','Three actual unchanged intervals still trigger bounded recovery');
await policy.decide(referencedDecision(13,84,{x:-20*65536,clearance:[96,96,0,32,32],
 reference:[6,10,100,12,2,20,0,2]}),input=>C.predictAsync(head,input));
const reset=policy.status().perception.guidance;assert.equal(reset.stalledIntervals,0);assert.equal(reset.recoveryStep,0);
assert.equal(reset.action,'d','A new waypoint starts its own motion baseline without stale recovery');
""")

    def test_same_primary_ranks_only_goal_compatible_forward_variants(self):
        self.run_js(r"""
for(const [preferred,expected]of [['b',[0xad]],['h',[0xad,0x9d]]]){
 const head=actionHead(preferred,'p'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:1,now:()=>0}),
  result=await policy.decide(referencedDecision(1,0,{reference:[6,0,200,11,2,20,0,2],enemy:[0,256]}),input=>C.predictAsync(head,input)),state=policy.status();
 assert.deepEqual(result.events,expected.map(key=>({key,pressed:true})));assert.deepEqual(state.perception.allowed,['b','h']);
 assert.equal(state.guidedChoices,1);assert.equal(state.modelChoices,1);assert.equal(state.predictionCalls,2);assert.equal(state.pendingRows,0);
}
""")

    def test_goal_guidance_pulses_actual_menu_respawn_and_intermission_controls(self):
        self.run_js(r"""
for(const [extra,expected]of [[{phase:'menu'},['k','a','k']],[{phase:'demo'},['k','a','k']],
 [{dead:true,health:0},['g','a','g']],[{phase:'intermission'},['g','a','g']],[{phase:'finale'},['g','a','g']]]){
 const head=actionHead('a','p'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:1,now:()=>0}),actual=[];
 for(let sequence=1;sequence<=3;sequence++){
  await policy.decide(referencedDecision(sequence,(sequence-1)*7,extra),input=>C.predictAsync(head,input));
  actual.push(policy.status().perception.guidance.action);
 }assert.deepEqual(actual,expected);assert.equal(policy.status().outcomes.completed,0);assert.equal(policy.status().pendingRows,0);
}
""")

    def test_goal_combat_shoots_aligned_blockers_with_a_bounded_actual_ammunition_window(self):
        self.run_js(r"""
const head=actionHead('e','p'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:1,now:()=>0}),actions=[],
 at=(sequence,kills=0)=>referencedDecision(sequence,(sequence-1)*7,{ammo:10-Math.floor(sequence/2),kills,
  clearance:[96,96,0,96,96],enemy:[0,48],reference:[6,90,200,11,2,20,0,2]});
for(let sequence=1;sequence<=9;sequence++){
 await policy.decide(at(sequence),input=>C.predictAsync(head,input));actions.push(policy.status().perception.guidance.action);
}
assert.deepEqual(actions,[...'ffffffffc']);assert.equal(policy.status().perception.guidance.recoveryStep,1);
assert.equal(policy.status().perception.guidance.attackIntervals,8);assert.ok(policy.status().outcomes.ammoUsed>0);
assert.equal(policy.status().outcomes.kills,0);assert.equal(policy.status().pendingRows,0,'A shot or an ammunition decrease is not a fabricated success');
for(let sequence=10;sequence<=13;sequence++)await policy.decide(at(sequence),input=>C.predictAsync(head,input));
assert.equal(policy.status().perception.guidance.action,'f');assert.equal(policy.status().perception.guidance.attackIntervals,0,
 'After four recovery steps a fresh bounded attack window may begin');
await policy.decide(at(14,1),input=>C.predictAsync(head,input));
assert.equal(policy.status().perception.guidance.attackIntervals,0);assert.equal(policy.status().perception.guidance.recoveryStep,0,
 'An actual kill establishes a new combat baseline for the next observed threat');
assert.equal(policy.status().outcomes.kills,1);assert.ok(policy.status().pendingRows>0,'A real later kill retains existing positive replay semantics');
""")

    def test_world_reference_admission_is_bounded_owned_and_truthful_about_sampling_coverage(self):
        self.run_js(r"""
const source=referencedDecision(1,7,{world:worldFacts(9,3,3),reference:[6,-45,65535,11,2,20,1,4096]}).observation,
 before=structuredClone(source),admitted=D.admitDoomObservation(source);
assert.deepEqual(admitted,source);assert.notEqual(admitted.world,source.world);assert.notEqual(admitted.reference,source.reference);
admitted.world[6]=0;admitted.reference[1]=0;assert.deepEqual(source,before);
const wait=referencedDecision(2,7,{schema:'gg.guest-doom.observation.v4',execution:[0,7,0],reference:[7,0,32,11,2,20,0,1]}).observation,
 waitBefore=structuredClone(wait),ownedWait=D.admitDoomObservation(wait);
ownedWait.reference[0]=1;assert.deepEqual(wait,waitBefore,'V4 native WAIT references remain independently owned');
assert.throws(()=>D.admitDoomObservation({...wait,reference:[8,0,32,11,2,20,0,1]}),/OBSERVATION_INVALID/);
const badWorlds=[[],worldFacts(64,7),worldFacts(0,7,8),worldFacts(0,8),
 [-1,8,1,1,2,1,0,7,7],[65536,8,1,1,2,1,0,7,7],[4,65536,1,1,2,1,0,7,7],
 [4,8,-2,1,2,1,0,7,7],[4,8,4,1,2,1,0,7,7],[4,8,1,8193,2,1,0,7,7],
 [4,8,1,1,8193,1,0,7,7],[4,8,1,1,2,131071,0,7,7],[4,8,1,1,2,1,0,7,NaN]];
for(const world of badWorlds)assert.throws(()=>D.admitDoomObservation(referencedDecision(1,7,{world}).observation),/OBSERVATION_INVALID/);
for(const reference of [[6,0,32,1,2,2,0],[7,0,32,1,2,2,0,1],[6,181,32,1,2,2,0,1],
 [6,0,65536,1,2,2,0,1],[6,0,32,0,2,2,0,1],[6,0,32,1,1,2,0,1],
 [6,0,32,1,2,0,0,1],[6,0,32,1,2,2,8,1],[6,0,32,1,2,2,0,4097]])
 assert.throws(()=>D.admitDoomObservation(referencedDecision(1,7,{reference}).observation),/OBSERVATION_INVALID/);
const head=actionHead('d','n'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});
await policy.decide({observation:source,frame:referencedDecision(1,7).frame},input=>C.predictAsync(head,input));
const state=policy.status();assert.equal(state.perception.worldComplete,false);assert.equal(state.perception.worldAgeTics,4);
assert.equal(state.perception.worldReference,true,'Partial bounded engine facts may be useful without pretending the scan was complete');
state.perception.world.fill(0);state.perception.reference.fill(0);assert.deepEqual(policy.status().perception.world,before.world);
assert.deepEqual(policy.status().perception.reference,before.reference);assert.equal(state.pendingRows,0);
""")

    def test_unseen_world_reference_reaches_the_primary_without_becoming_a_visible_object(self):
        self.run_js(r"""
const reference=[6,45,128,11,2,20,1,2],local=[3,-45,64,7];
for(const [sensor,enemy,goal,marker] of [['n',null,'k','r'],['p',null,'p','0'],['m',[-45,256],'f','e']]){
 const head=actionHead('d',sensor),inputs=[],policy=D.createDoomPolicy({goalDirected:false,vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});
 await policy.decide(referencedDecision(1,7,{world:worldFacts(9,7),reference,target:local,enemy}),
  input=>{inputs.push([...input]);assert.equal(input.length,16);assert.ok(input.every(token=>head.vocab.includes(token)));return C.predictAsync(head,input);});
 const actor=inputs[1],state=policy.status();assert.equal(actor[3],goal);assert.equal(actor[13],marker);
 assert.ok(inputs.every(input=>plain(input.slice(8,13))===plain(['9','9','9','9','9'])),
  'World-reference attention never replaces the five fresh local wall rays');
 assert.deepEqual(state.perception.target,local,'The actual visible key stays a visible key while attention reads a different world reference');
 assert.deepEqual(state.perception.reference,reference);assert.equal(state.perception.worldReference,sensor==='n');
 assert.equal(state.perception.keyColors,1,'Blue card and blue skull are one actual color capability, not two colors');
 assert.equal(actor[7],'1');assert.equal(state.perception.worldComplete,true);assert.equal(state.pendingRows,0);
}
const head=actionHead('d','n'),inputs=[],policy=D.createDoomPolicy({goalDirected:false,vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});
await policy.decide(referencedDecision(1,0,{reference}),input=>{inputs.push([...input]);return C.predictAsync(head,input);});
assert.equal(policy.status().perception.target,null);assert.equal(inputs[1][13],'r');assert.equal(inputs[1][3],'k');
assert.equal(policy.status().pendingRows,0,'A route or exit reference is not an executed success or a teacher label');
for(const [sensor,goal,marker,label] of [
 ['m','f','e','Synlig fiende'],['n','h','r','Målreferens'],['p','p','0','Utforskning']
]){
 const head=actionHead('d',sensor),inputs=[],current=D.createDoomPolicy({goalDirected:false,vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
  visibleHealth=[4,-30,32,31],healthReference=[4,45,128,41,4,42,0,1];
 await current.decide(referencedDecision(1,0,
  {health:1,ammo:0,enemy:[0,128],target:visibleHealth,reference:healthReference}),
  input=>{inputs.push([...input]);return C.predictAsync(head,input);});
 const state=current.status();assert.equal(inputs[1][3],goal);assert.equal(inputs[1][13],marker);
 assert.equal(state.perception.focus,sensor);assert.equal(state.perception.focusLabel,label);
 assert.deepEqual(state.perception.availableFocuses,['m','n','p']);
 assert.deepEqual(state.perception.target,visibleHealth);assert.deepEqual(state.perception.reference,healthReference);
 assert.equal(state.perception.worldReference,sensor==='n');assert.equal(state.pendingRows,0,
  'Critical resources are facts for the same primary to prioritize, not an imposed focus or an unexecuted success');
}
""")

    def test_world_input_packs_real_key_color_capability_and_motion_without_growing_context(self):
        self.run_js(r"""
const head=actionHead('b','n'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),inputs=[],
 predict=input=>{inputs.push([...input]);return C.predictAsync(head,input);};
await policy.decide(referencedDecision(1,0,{world:worldFacts(9,0)}),predict);
await policy.decide(referencedDecision(2,7,{world:worldFacts(9,7),x:2*65536}),predict);
await policy.decide(referencedDecision(3,14,{world:worldFacts(9,14),x:2*65536}),predict);
assert.deepEqual(inputs.filter(input=>input[1]==='a').map(input=>input[7]),['1','9','h']);
assert.ok(inputs.every(input=>input.length===16));assert.equal(policy.status().perception.motion,'s');
for(const rawKeys of [7,56,63]){
 const current=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),seen=[];
 await current.decide(referencedDecision(1,0,{world:worldFacts(rawKeys,0)}),input=>{seen.push([...input]);return C.predictAsync(head,input);});
 assert.equal(seen[1][7],'7');assert.equal(current.status().perception.keyColors,7);
}
for(const [keys,allowedUse] of [[0,false],[8,true]]){
 const useHead=actionHead('g','n',{d:5}),current=D.createDoomPolicy({goalDirected:false,vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
  result=await current.decide(referencedDecision(1,0,{world:worldFacts(keys),reference:[1,0,32,11,2,20,1,1]}),input=>C.predictAsync(useHead,input));
 assert.equal(current.status().perception.allowed.includes('g'),allowedUse);
 assert.deepEqual(result.events,[{key:allowedUse?32:0xac,pressed:true}],
  'A real skull of the required color enables a door affordance; the reference itself does not grant the key');
}
for(const reference of [[1,0,32,11,3,20,4,2],[1,0,32,11,2,20,4,3]]){
 const useHead=actionHead('g','n',{d:5}),current=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
  result=await current.decide(referencedDecision(1,0,{world:worldFacts(0),reference}),input=>C.predictAsync(useHead,input));
 assert.equal(current.status().perception.keyColors,0);assert.deepEqual(current.status().perception.reference,reference);
 assert.equal(current.status().perception.allowed.includes('g'),true);assert.deepEqual(result.events,[{key:32,pressed:true}],
  'A key sought later or a missing key elsewhere on a coarse route cannot prohibit trying the immediate ordinary door');
 assert.equal(current.status().pendingRows,0,'Permitting a use attempt does not claim the door opened or grant a missing key');
}
""")

    def test_world_alignment_rewards_only_new_executed_best_for_the_same_waypoint_and_final_goal(self):
        self.run_js(r"""
const head=actionHead('d','n'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),inputs=[],
 predict=input=>{inputs.push([...input]);return C.predictAsync(head,input);},
 at=(sequence,bearing,id=11,goal=20)=>referencedDecision(sequence,(sequence-1)*7,
  {angle:Math.round((90-bearing)*0x100000000/360),reference:[6,bearing,200,id,2,goal,0,2]});
await policy.decide(at(1,90),predict);assert.equal(policy.status().pendingRows,0);
await policy.decide(at(2,45),predict);
assert.equal(policy.status().latest.spatial.alignment,45);assert.equal(policy.status().latest.spatial.approach,0);
assert.ok(policy.status().latest.reward>0);const first=policy.takeReplay();assert.equal(first.length,2);
assert.deepEqual(first.map(row=>row.input),inputs.slice(0,2));assert.equal(first[1].target,'d',
 'Only the already executed turn receives the newly measured alignment result');
for(const [sequence,bearing] of [[3,90],[4,45]]){
 await policy.decide(at(sequence,bearing),predict);assert.equal(policy.status().latest.spatial.alignment,0);
 assert.equal(policy.status().pendingRows,0,'Turning away and back to the same best is not additional learned progress');
}
await policy.decide(at(5,0),predict);assert.equal(policy.status().latest.spatial.alignment,45);
assert.ok(policy.status().latest.reward>0);assert.equal(policy.status().spatialOutcomes.alignment,90);policy.takeReplay();
policy.suspend();await policy.decide(at(6,45),predict);await policy.decide(at(7,0),predict);
assert.equal(policy.status().latest.spatial.alignment,0);assert.equal(policy.status().pendingRows,0,
 'Suspending or draining replay does not renew the same waypoint alignment reward');
await policy.decide(at(8,-90,12),predict);await policy.decide(at(9,-45,12,21),predict);
assert.equal(policy.status().latest.spatial.alignment,0);assert.equal(policy.status().pendingRows,0,
 'A different waypoint or final-goal identity establishes its own measured baseline');
""")

    def test_world_key_feedback_uses_actual_inventory_and_baselines_pause_map_and_respawn(self):
        self.run_js(r"""
const head=actionHead('d','n'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
 predict=input=>C.predictAsync(head,input),at=(sequence,keys,extra={})=>referencedDecision(sequence,(sequence-1)*7,
  {world:worldFacts(keys,(sequence-1)*7),...extra});
await policy.decide(at(1,0),predict);assert.equal(policy.status().pendingRows,0);
await policy.decide(at(2,1),predict);assert.equal(policy.status().latest.spatial.keysAcquired,1);
assert.ok(policy.status().latest.reward>0);assert.equal(policy.takeReplay().length,2);
policy.suspend();await policy.decide(at(3,3),predict);await policy.decide(at(4,3),predict);
assert.equal(policy.status().spatialOutcomes.keysAcquired,1);assert.equal(policy.status().pendingRows,0,
 'Inventory observed with no pending executed action is a baseline, not a demonstration');
await policy.decide(at(5,63,{map:2}),predict);await policy.decide(at(6,63,{map:2}),predict);
assert.equal(policy.status().spatialOutcomes.keysAcquired,1);assert.equal(policy.status().pendingRows,0,
 'Keys carried into a new map cannot fabricate several pickup successes');
await policy.decide(at(7,63,{map:2,health:0,dead:true}),predict);
await policy.decide(at(8,0,{map:2,health:100}),predict);assert.equal(policy.status().pendingRows,0);
await policy.decide(at(9,1,{map:2,health:100}),predict);
assert.equal(policy.status().latest.spatial.keysAcquired,1);assert.equal(policy.status().spatialOutcomes.keysAcquired,2);
assert.ok(policy.takeReplay().every(row=>row.score>0));
""")

    def test_world_door_feedback_requires_same_door_goal_and_real_clearance_increase(self):
        self.run_js(r"""
for(const oldRole of [1,7])for(const [id,goal,clearance,opened] of [[11,20,24,0],[12,20,128,0],[11,21,128,0],[11,20,48,1]]){
 const head=actionHead('g','n',{d:5}),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
  predict=input=>C.predictAsync(head,input),first=referencedDecision(1,0,
   {schema:'gg.guest-doom.observation.v4',execution:[0,7,0],clearance:[1024,1024,24,1024,1024],reference:[oldRole,0,32,11,2,20,0,1]});
 const used=await policy.decide(first,predict);assert.deepEqual(used.events,oldRole===1?[{key:32,pressed:true}]:[]);
 assert.equal(policy.status().pendingRows,0,'A proposed use or route does not itself open a door');
 await policy.decide(referencedDecision(2,7,
  {clearance:[1024,1024,clearance,1024,1024],reference:[6,0,32,id,2,goal,0,1]}),predict);
 const state=policy.status(),credited=policy.takeReplay();assert.equal(state.latest.spatial.doorsOpened,opened);
 assert.equal(state.latest.spatial.approach,0);assert.equal(state.latest.spatial.alignment,0);
 if(opened){assert.ok(state.latest.reward>0);assert.equal(credited.length,2);assert.equal(credited[1].target,oldRole===1?'g':'a');}
 else {assert.ok(state.latest.reward<0);assert.deepEqual(credited,[],
  'Changing a reference kind or identity without the matching measured opening cannot invent a success label');}
}
""")

    def test_spatial_inputs_keep_all_current_wall_rays_and_selected_goal_for_every_model_sensor(self):
        self.run_js(r"""
for(const sensor of ['m','n','p']){
 const head=actionHead('d',sensor),inputs=[],policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
  predict=input=>{inputs.push([...input]);assert.equal(input.length,16);assert.ok(input.every(c=>head.vocab.includes(c)));return C.predictAsync(head,input);},
  scene={angle:0x40000000,clearance:[128,256,512,768,1024],enemy:[-60,256],target:[2,60,512,17]};
 await policy.decide(spatialDecision(1,0,scene),predict);
 const actor=inputs[1];assert.equal(actor[3],{m:'f',n:'k',p:'p'}[sensor]);
 assert.deepEqual(actor.slice(13),{m:['e','1','5'],n:['x','7','6'],p:['0','4','9']}[sensor]);
 assert.ok(inputs.every(input=>plain(input.slice(8,13))===plain(['5','6','7','8','9'])),
  'Both the attention query and action must retain all five actual wall measurements');
 const next=spatialDecision(2,7,{...scene,clearance:[0,0,0,0,0]});next.frame.pixels.fill(255);
 await policy.decide(next,predict);
 assert.ok(inputs.slice(2).every(input=>plain(input.slice(8,13))===plain(['0','0','0','0','0'])),
  'A previous sensor choice or image must never substitute stale clearance');
 const status=policy.status();assert.equal(status.modelChoices,4);assert.equal(status.explorations,0);
 assert.equal(status.perception.goal,{m:'f',n:'k',p:'p'}[sensor]);assert.equal(status.perception.angle,scene.angle);
 status.perception.clearance.fill(1000);assert.deepEqual(policy.status().perception.clearance,[0,0,0,0,0]);
}
const actorInputs=[],affordances=[],head=actionHead('d','n');
for(const [front,distance] of [[24,32],[120,200]]){
 const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),inputs=[];
 await policy.decide(spatialDecision(1,0,{clearance:[1024,1024,front,1024,1024],target:[1,0,distance,1]}),
  input=>{inputs.push([...input]);return C.predictAsync(head,input);});
 actorInputs.push(inputs[1]);affordances.push(policy.status().perception.allowed);
}
assert.notEqual(actorInputs[0][10],actorInputs[1][10],
 'A near wall24 and clear space120 must be distinguishable to the primary network, not only to an external action mask');
assert.notEqual(actorInputs[0][15],actorInputs[1][15],
 'Usable door32 and out-of-reach door200 need distinct observed distance tokens');
assert.equal(affordances[0].includes('g'),true);assert.equal(affordances[1].includes('g'),false);
""")

    def test_spatial_goals_expose_urgent_resources_but_the_same_primary_head_still_chooses_actions(self):
        self.run_js(r"""
for(const sensor of ['m','n','p'])for(const [extra,goal] of [
 [{health:1,target:[4,-20,32,1]},'h'],[{ammo:0,target:[5,20,32,2]},'j']
]){
 const head=actionHead('d',sensor),inputs=[],policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});
 await policy.decide(spatialDecision(1,0,{enemy:[0,100],...extra}),input=>{inputs.push([...input]);return C.predictAsync(head,input);});
 assert.equal(inputs[0][3],goal);assert.equal(inputs[1][3],goal);assert.equal(policy.status().perception.goal,goal);
 assert.equal(policy.status().pendingRows,0,'Seeing a useful object is not an achieved outcome or a training label');
}
const observed=spatialDecision(1,0,{target:[2,70,400,1]}),events=[];
for(const action of ['d','e']){
 const head=actionHead(action,'n'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});
 events.push((await policy.decide(observed,input=>C.predictAsync(head,input))).events);
 assert.equal(policy.status().perception.goal,'k');
}
assert.deepEqual(events,[[{key:0xac,pressed:true}],[{key:0xae,pressed:true}]],
 'The goal observation is not a scripted turn winner: different real primary probabilities produce different valid actions');
for(const target of [null,[2,70,400,1]])for(const [action,key] of [['d',0xac],['e',0xae]]){
 const head=actionHead('a','n',{[action]:5}),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
  predict=async input=>{const prediction=await C.predictAsync(head,input);
   assert.ok(prediction.probabilities[head.vocab.indexOf('a')]>prediction.probabilities[head.vocab.indexOf(action)],
    'This actual primary head prefers idle before the active-play affordance is applied');return prediction;};
 const result=await policy.decide(spatialDecision(1,0,{target}),predict);
 assert.deepEqual(result.events,[{key,pressed:true}]);assert.equal(policy.status().perception.goal,target?'k':'p');
 assert.ok(!policy.status().perception.allowed.includes('a'));
 assert.equal(policy.status().pendingRows,0,'Requiring activity does not label the newly chosen action as a success');
 assert.deepEqual(policy.stop('MANUAL'),[{key,pressed:false}]);
 await policy.decide(spatialDecision(2,7,{target}),()=>assert.fail('Explicit stop must remain available during active play'));
 const legacy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
  idle=await legacy.decide(decision(1,0),input=>C.predictAsync(head,input));
 assert.deepEqual(idle.events,[],'The same dominant-idle primary head retains the existing v1 behavior');
}
""")

    def test_spatial_affordances_mask_near_walls_stalled_motion_and_unusable_actions(self):
        self.run_js(r"""
const choose=async(action,extra={},fallback='e')=>{
 const head=actionHead(action,'n',{[fallback]:5}),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
  result=await policy.decide(spatialDecision(1,0,extra),input=>C.predictAsync(head,input));
 return {result,status:policy.status()};
};
for(const action of ['b','h']){
 const {result,status}=await choose(action,{enemy:[0,100],clearance:[1024,1024,24,1024,1024]});
 assert.deepEqual(result.events,[{key:0xae,pressed:true}]);assert.equal(status.perception.blocked,true);
 assert.ok(!status.perception.allowed.includes('b')&&!status.perception.allowed.includes('h'));
}
for(const extra of [{ammo:0,enemy:[0,100]},{ammo:10,enemy:null}])for(const action of ['f','h','i','j']){
 const {result,status}=await choose(action,extra);assert.deepEqual(result.events,[{key:0xae,pressed:true}]);
 assert.ok(!status.perception.allowed.some(symbol=>['f','h','i','j'].includes(symbol)));
}
for(const target of [null,[1,0,200,1],[2,100,20,2],[3,0,20,3]]){
 const {result}=await choose('g',{target});assert.deepEqual(result.events,[{key:0xae,pressed:true}]);
}
for(const kind of [1,2])assert.deepEqual((await choose('g',{target:[kind,0,32,kind]})).result.events,[{key:32,pressed:true}]);
assert.deepEqual((await choose('b')).result.events,[{key:0xad,pressed:true}],
 'Clear geometry leaves the network free to select forward');
const head=actionHead('b','n',{e:5}),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
 predict=input=>C.predictAsync(head,input),extra={clearance:[1024,1024,32,1024,1024]};
await policy.decide(spatialDecision(1,0,extra),predict);
const stopped=await policy.decide(spatialDecision(2,7,extra),predict);
assert.deepEqual(stopped.events,[{key:0xad,pressed:false},{key:0xae,pressed:true}]);
assert.equal(policy.status().perception.motion,'s');assert.equal(policy.status().perception.blocked,true);
assert.equal(policy.status().spatialOutcomes.blockedIntervals,1);assert.equal(policy.status().pendingRows,0,
 'A measured collision is not fabricated as a positive demonstration');
""")

    def test_spatial_observation_admission_preserves_real_fields_and_rejects_malformed_geometry(self):
        self.run_js(r"""
const source=spatialDecision(1,0,{angle:0xffffffff,clearance:[0,24,128,512,1024],enemy:[-180,2048],target:[2,180,64,0xffffffff]}).observation,
 admitted=D.admitDoomObservation(source),before=structuredClone(source);
assert.deepEqual(admitted,source);assert.notEqual(admitted.clearance,source.clearance);
assert.notEqual(admitted.enemy,source.enemy);assert.notEqual(admitted.target,source.target);
admitted.clearance[0]=100;admitted.enemy[0]=10;admitted.target[2]=500;
assert.deepEqual(source,before,'Admitted sensor arrays cannot mutate the guest observation');
for(const extra of [
 {angle:-1},{angle:0x100000000},{clearance:[1,2,3,4]},{clearance:[1,2,3,4,1025]},
 {clearance:[1,2,NaN,4,5]},{enemy:[181,10]},{enemy:[0,-1]},{enemy:[0,2049]},{enemy:[0,10,1]},
 {target:[0,0,10,1]},{target:[6,0,10,1]},{target:[1,181,10,1]},{target:[1,0,10,0]},
 {target:[1,0,10,1.5]},{target:[1,0,10,1,7]},{unexpected:1}
])assert.throws(()=>D.admitDoomObservation(spatialDecision(1,0,extra).observation),/OBSERVATION_INVALID/);
const missing=spatialDecision(1,0).observation;delete missing.clearance;
assert.throws(()=>D.admitDoomObservation(missing),/OBSERVATION_INVALID/);
assert.deepEqual(D.admitDoomObservation(decision(1,0).observation),decision(1,0).observation,
 'The existing v1 observation remains valid without invented geometry');
const legacyVocab=O.OMNI_VOCAB.filter(symbol=>!['s','x'].includes(symbol)),
 legacyHead=C.createModel(scene(),legacyVocab,{hidden:4,context:16,seed:42}),
 legacy=D.createDoomPolicy({vocab:legacyVocab,seed:12345,now:()=>0});
await assert.rejects(legacy.decide(spatialDecision(1,0),()=>assert.fail('Unrepresentable spatial input must fail before inference')),
 /SPATIAL_VOCABULARY_INVALID/);
await legacy.decide(decision(1,0),input=>C.predictAsync(legacyHead,input));assert.equal(legacy.status().decisions,1,
 'New spatial tokens must not invalidate an existing v1 custom vocabulary');
""")

    def test_spatial_target_progress_cannot_be_farmed_by_oscillation_or_a_training_pause(self):
        self.run_js(r"""
const head=actionHead('b','n'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
 predict=input=>C.predictAsync(head,input),at=(sequence,distance)=>spatialDecision(sequence,(sequence-1)*7,{x:(300-distance)*65536,target:[1,0,distance,1]});
await policy.decide(at(1,300),predict);assert.equal(policy.status().pendingRows,0);
await policy.decide(at(2,200),predict);
assert.equal(policy.status().latest.spatial.approach,32);assert.ok(policy.status().latest.reward>0);
assert.equal(policy.status().pendingRows,2,'Only the first measured new best has supplied a positive interval so far');
for(let sequence=3;sequence<=16;sequence++){
 await policy.decide(at(sequence,sequence%2?250:200),predict);
 assert.equal(policy.status().latest.spatial.approach,0,'Walking away and back to the same best is not additional progress');
}
const boundary=await policy.decide(at(17,200),()=>assert.fail('The training boundary performs no new prediction'));
assert.equal(boundary.stop,true);const positive=policy.takeReplay();assert.equal(positive.length,2);
assert.equal(positive[1].target,'b');assert.ok(positive.every(row=>row.score>0));
await policy.decide(at(18,250),predict);await policy.decide(at(19,200),predict);
assert.equal(policy.status().latest.spatial.approach,0);assert.equal(policy.status().pendingRows,0,
 'Training and resuming cannot renew an old best distance');
await policy.decide(at(20,190),predict);assert.equal(policy.status().latest.spatial.approach,10);
assert.ok(policy.status().latest.reward>0);assert.equal(policy.status().spatialOutcomes.approach,42);
""")

    def test_spatial_progress_requires_same_visible_target_and_does_not_compare_new_ids_or_kinds(self):
        self.run_js(r"""
const head=actionHead('d','n'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
 predict=input=>C.predictAsync(head,input),targets=[[1,0,300,7],[1,0,100,8],[2,0,50,8],null,[2,0,40,8],[2,0,30,8]];
for(let index=0;index<targets.length;index++){
 await policy.decide(spatialDecision(index+1,index*7,{x:index>=4?(index-3)*10*65536:0,target:targets[index]}),predict);
 if(index>0&&index<5){assert.equal(policy.status().latest.spatial.approach,0);assert.equal(policy.status().pendingRows,0);}
}
assert.equal(policy.status().latest.spatial.approach,10);assert.ok(policy.status().pendingRows>0);
policy.takeReplay();const before=policy.status().spatialOutcomes.approach;
await policy.decide(spatialDecision(7,42,{map:2,target:[2,0,10,8]}),predict);
await policy.decide(spatialDecision(8,49,{map:2,target:[2,0,10,8]}),predict);
assert.equal(policy.status().spatialOutcomes.approach,before);assert.equal(policy.status().pendingRows,0,
 'The first distance on a real new map is a new baseline, never a comparison with the old map');
""")

    def test_spatial_short_credit_trace_contains_only_executed_actions_and_retains_terminal_success(self):
        self.run_js(r"""
const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),inputs=[];let head=actionHead('d','n');
const predict=input=>{inputs.push([...input]);return C.predictAsync(head,input);};
await policy.decide(spatialDecision(1,0,{target:[1,0,64,1]}),predict);
head=actionHead('b','n');await policy.decide(spatialDecision(2,7,{target:[1,0,64,1]}),predict);
head=actionHead('g','n');const use=await policy.decide(spatialDecision(3,14,{x:4*65536,target:[1,0,60,1]}),predict);
assert.ok(use.events.some(event=>event.key===32&&event.pressed));assert.equal(policy.status().perception.motion,'m');
policy.takeReplay();head=actionHead('c','n');
await policy.decide(spatialDecision(4,21,{x:4*65536,phase:'intermission',levelComplete:true}),predict);
const status=policy.status(),credited=policy.takeReplay();assert.equal(status.outcomes.completed,1);assert.ok(status.latest.reward>90);
assert.deepEqual(credited.map(row=>row.input),inputs.slice(0,6));
assert.deepEqual(credited.map(row=>row.target),['n','d','n','b','n','g']);
assert.ok(credited.every(row=>row.target!=='c'),'The new prediction did not cause the observed terminal success');
assert.ok(credited[0].score<credited[2].score&&credited[2].score<credited[4].score,
 'The small bounded trace discounts earlier executed actions instead of inventing a long saved trajectory');
assert.equal(O.updateDoomReplay(O.initSession(),credited).status,'PASS');
const terminal=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});
await terminal.decide(spatialDecision(1,0,{x:128*65536,y:128*65536}),predict);
await terminal.decide(spatialDecision(2,7,{phase:'intermission',x:0,y:0,levelComplete:true}),predict);
assert.equal(terminal.status().outcomes.completed,1);
assert.equal(terminal.status().outcomes.newTiles,0,'The engine menu/intermission origin is not an explored map tile');
assert.equal(terminal.status().latest.raw.newTiles,0);
""")

    def test_spatial_health_feedback_ignores_respawn_and_new_map_inventory(self):
        self.run_js(r"""
const head=actionHead('d','n'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),
 predict=input=>C.predictAsync(head,input);
await policy.decide(spatialDecision(1,0,{health:20}),predict);
await policy.decide(spatialDecision(2,7,{health:40}),predict);
assert.equal(policy.status().latest.spatial.healthGained,20);assert.ok(policy.status().latest.reward>0);
assert.equal(policy.takeReplay().length,2);
await policy.decide(spatialDecision(3,14,{health:0,dead:true}),predict);
assert.equal(policy.status().outcomes.deaths,1);assert.equal(policy.status().pendingRows,0);
await policy.decide(spatialDecision(4,21,{health:100}),predict);
await policy.decide(spatialDecision(5,28,{health:100}),predict);
assert.equal(policy.status().spatialOutcomes.healthGained,20);assert.equal(policy.status().pendingRows,0,
 'Restored spawn health is not a successful pickup demonstration');
await policy.decide(spatialDecision(6,35,{map:2,health:200}),predict);
await policy.decide(spatialDecision(7,42,{map:2,health:200}),predict);
assert.equal(policy.status().spatialOutcomes.healthGained,20);assert.equal(policy.status().pendingRows,0,
 'New-map state is baselined before inventory differences are rewarded');
await policy.decide(spatialDecision(8,49,{map:2,health:200,ammo:200}),predict);
assert.ok(policy.status().latest.reward<0);assert.equal(policy.status().pendingRows,0,
 'A change in ready-weapon ammo can be a weapon switch, so it alone must not invent a successful pickup');
""")

    def test_workbench_rotates_rejected_same_source_training_directions_and_rates(self):
        self.run_js(r"""
const audit=globalThis.__gameDirections={calls:[]},
 factory=await controlledFactory(`const [source,data,options]=args;
  globalThis.__gameDirections.calls.push({rate:options.learningRate,trainCount:data.train.count,validationCount:data.validation.count,
   input:Array.from(data.train.contexts,id=>source.vocab[id]),target:source.vocab[data.train.targets[0]],
   validationInputs:Array.from({length:data.validation.count},(_,i)=>Array.from(data.validation.contexts.subarray(i*16,(i+1)*16),id=>source.vocab[id])),
   sourceRng:core.describe(source).rng});return await core.trainAsync(...args);`,undefined,null,'',null,
  '__qualify:qualifyDoomTrial,__gamePerform:perform,'),
 seed=C.createModel(scene(),O.OMNI_VOCAB,{hidden:4,context:16,seed:42}),
 h=await ready({files:await sharedFiles(seed),factory,now:()=>0}),guest=C.attachGuest(h.wb.api.model(),Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 frozen=plain(guest),rng=C.describe(guest).rng,initialHead=plain(h.wb.api.model()),initialWrites=writes(h).length,
 action=replayRow('1','b',1),sensor={...replayRow('2','n',1),input:[...replayRow('2','n',1).input]},secondAction=replayRow('3','e',1);
sensor.input[1]='o';
const literals=[action,sensor,secondAction],policy={takeReplay:()=>literals.map(row=>({...row,input:[...row.input]}))},
 staged=O.updateDoomReplay(O.cloneSession(h.wb.api.session()),policy.takeReplay());
assert.equal(staged.status,'PASS');const replay=staged.session,replayBefore=plain(replay);
try{
 for(let attempt=0;attempt<4;attempt++){
  const view=await C.createGuestLearningViewAsync(guest);
  try{await h.wb.api.__gamePerform(async token=>{await h.wb.api.__qualify(view,replay,token,()=>false);return {status:'PASS'};});}
  finally{C.releaseGuestLearningView(view);}
  assert.equal(plain(guest),frozen,'Each proposal starts from and preserves the same actual frozen guest');
  assert.equal(plain(h.wb.api.model()),initialHead,'A proposal cannot publish without the normal checkpoint ACK');
  assert.equal(plain(replay),replayBefore,'Qualification reads one externally staged replay without publishing or mutating it');
 }
 assert.equal(audit.calls.length,4);assert.deepEqual(audit.calls.map(call=>call.rate),[.01,.005,.0025,.01]);
 assert.ok(audit.calls.slice(0,3).every(call=>plain(call.input)===plain(action.input)&&call.target===action.target));
 assert.deepEqual(audit.calls[3].input,sensor.input);assert.equal(audit.calls[3].target,sensor.target);
 assert.ok(audit.calls.every(call=>call.trainCount===1&&call.validationCount===3&&call.sourceRng===rng));
 assert.ok(audit.calls.every(call=>plain(call.validationInputs)===plain(literals.map(row=>row.input))),
  'Every selected-row gradient must still improve the whole retained replay fit');
 const stats=h.wb.status().guest.learningStats;assert.equal(stats.attempts,4);assert.equal(stats.retained,0);
 assert.equal(stats.last.role,'sensor');assert.equal(stats.last.rows,3);assert.equal(h.wb.status().learningTotals.game,0);
 assert.equal(writes(h).length,initialWrites);assert.deepEqual(h.wb.api.session(),O.initSession());
}finally{h.wb.cancel('TEST_END');delete globalThis.__gameDirections;}
""")

    def test_existing_replay_gets_new_training_turns_without_inventing_new_rewards(self):
        self.run_js(r"""
const model=actionHead('a'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0,untilPause:true,replayAvailable:true});
for(let index=0;index<16;index++)await policy.decide(decision(index+1,index*7),input=>C.predictAsync(model,input));
assert.equal(policy.status().pendingRows,0);assert.ok(Math.abs(policy.status().score+.005*15)<1e-12);
const boundary=await policy.decide(decision(17,112),()=>assert.fail('The training boundary performs no new prediction'));
assert.equal(boundary.stop,true);assert.ok(boundary.events.every(event=>!event.pressed));assert.deepEqual(policy.takeReplay(),[]);
policy.setReplayAvailable(false);
const next=await policy.decide(decision(18,119),input=>C.predictAsync(model,input));assert.equal(next.stop,false);
assert.equal(policy.status().decisions,17);assert.equal(policy.status().pendingRows,0);
assert.throws(()=>policy.setReplayAvailable(1),/REPLAY_INVALID/);
assert.throws(()=>D.createDoomPolicy({vocab:O.OMNI_VOCAB,replayAvailable:1}),/OPTIONS_INVALID/);
""")

    def run_js(self, source):
        return fixture.RelationCloudGuestWorkbenchTests.run_js(self, POLICY_HARNESS + source)

    def test_real_primary_probabilities_change_actions_without_imitation_labels(self):
        self.run_js(r"""
const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),inputs=[];
let model=actionHead('f');const predict=input=>{assert.equal(input.length,16);assert.ok(input.every(c=>model.vocab.includes(c)));
 inputs.push([...input]);return C.predictAsync(model,input);};
const first=await policy.decide(decision(1,0),predict);assert.deepEqual(first.events,[{key:0x9d,pressed:true}]);
assert.equal(policy.status().pendingRows,0,'The policy does not train its own unevaluated prediction');
model=actionHead('d');const second=await policy.decide(decision(2,7),predict);
assert.deepEqual(second.events,[{key:0x9d,pressed:false},{key:0xac,pressed:true}]);
assert.equal(policy.status().pendingRows,0,'A flat measured interval is negative after its time cost');
assert.notDeepEqual(inputs[0],inputs[1],'The learned sensor choice changes the next actual observation input');
assert.equal(policy.status().modelChoices,4);assert.equal(policy.status().explorations,0);
const third=await policy.decide(decision(3,14,{health:70,ammo:9,kills:1}),predict),status=policy.status(),rows=policy.takeReplay();
assert.equal(third.events.every(e=>Number.isInteger(e.key)&&typeof e.pressed==='boolean'),true);
assert.deepEqual(status.outcomes,{kills:1,damage:30,ammoUsed:1,completed:0,deaths:0,newTiles:0});
assert.ok(Math.abs(status.latest.reward-6.985)<1e-12);assert.ok(Math.abs(status.score-(6.985-.005))<1e-12);
assert.equal(rows.length,2);assert.equal(rows.at(-1).target,'d','Positive credit belongs to the previously executed action');
assert.ok(rows.every(row=>row.score>0&&row.input.length===16));assert.equal(policy.status().pendingRows,0);
const released=policy.stop('MANUAL');assert.ok(released.length<=2&&released.every(e=>!e.pressed));assert.equal(policy.status().enabled,false);
const later=await policy.decide(decision(4,21,{kills:2}),()=>assert.fail('Stopped policy predicted'));
assert.ok(later.events.every(e=>!e.pressed));assert.equal(policy.status().pendingRows,0);
""")

    def test_training_boundary_ends_the_previous_interval_before_next_prediction(self):
        self.run_js(r"""
const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),model=actionHead('f');let predictions=0;
const predict=input=>{predictions++;return C.predictAsync(model,input);};
for(let i=1;i<=16;i++){const result=await policy.decide(decision(i,(i-1)*7),predict);assert.equal(result.stop,false);assert.ok(result.events.length<=4);}
const before=predictions,boundary=await policy.decide(decision(17,112,{kills:1}),predict);
assert.equal(boundary.stop,true);assert.ok(boundary.events.every(e=>!e.pressed));assert.equal(predictions,before);
assert.equal(policy.status().decisions,16);assert.equal(policy.status().outcomes.kills,1);assert.equal(policy.takeReplay().length,2);
await policy.decide(decision(18,119,{kills:1}),predict);
assert.equal(policy.status().outcomes.kills,1);assert.equal(policy.status().pendingRows,0,'The training pause does not credit the same interval again');
assert.equal(policy.status().decisions,17);
""")

    def test_repeated_actions_keep_shared_keys_held_until_real_change_or_stop(self):
        self.run_js(r"""
const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});let model=actionHead('h');
const predict=input=>C.predictAsync(model,input);
const first=await policy.decide(decision(1,0),predict);
assert.deepEqual(first.events,[{key:0xad,pressed:true},{key:0x9d,pressed:true}]);
const again=await policy.decide(decision(2,7),predict);
assert.deepEqual(again.events,[],'Same forward/fire action must not interrupt either held key');
model=actionHead('b');const forward=await policy.decide(decision(3,14),predict);
assert.deepEqual(forward.events,[{key:0x9d,pressed:false}],'Changing to forward retains the shared movement key');
assert.deepEqual(policy.stop('MANUAL'),[{key:0xad,pressed:false}]);
assert.equal(policy.status().predictionCalls,6,'One source plus one action is two real predictions per decision');
assert.equal(policy.status().modelChoices+policy.status().explorations,6);
assert.equal(policy.status().predictionMs,0);assert.equal(policy.status().maxPredictionMs,0);
""")

    def test_suspend_and_training_do_not_renew_old_tile_novelty(self):
        self.run_js(r"""
const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),model=actionHead('f'),
 predict=input=>C.predictAsync(model,input),cell=64*65536;
await policy.decide(decision(1,0),predict);
await policy.decide(decision(2,7,{x:cell}),predict);
assert.equal(policy.status().outcomes.newTiles,1);
await policy.decide(decision(3,14),predict);policy.suspend();
await policy.decide(decision(4,21,{x:cell}),predict);
await policy.decide(decision(5,28),predict);
assert.equal(policy.status().outcomes.newTiles,1,'Suspending action credit must retain the map visitation set');
for(let sequence=6;sequence<=16;sequence++)await policy.decide(decision(sequence,(sequence-1)*7,{x:sequence%2?0:cell}),predict);
const boundary=await policy.decide(decision(17,112),predict);assert.equal(boundary.stop,true);
policy.takeReplay();await policy.decide(decision(18,119,{x:cell}),predict);
await policy.decide(decision(19,126),predict);
assert.equal(policy.status().outcomes.newTiles,1,'Training cannot turn revisited tiles into new exploration rewards');
assert.equal(policy.status().pendingRows,0);
await policy.decide(decision(20,133,{map:2}),predict);
await policy.decide(decision(21,140,{map:2,x:cell}),predict);
assert.equal(policy.status().outcomes.newTiles,2,'A genuine new map has its own visitation set');
await policy.decide(decision(22,147,{map:2,x:cell,health:0,dead:true}),predict);
await policy.decide(decision(23,154,{map:2,x:cell}),predict);
await policy.decide(decision(24,161,{map:2}),predict);
assert.equal(policy.status().outcomes.newTiles,3,'A real dead-to-alive transition permits exploration in a new life');
""")

    def test_explicit_until_pause_policy_continues_past_finite_limits(self):
        self.run_js(r"""
let time=0;const head=actionHead('f'),receipt=await C.predictAsync(head,Array(16).fill('a')),
 policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>time,untilPause:true});
// Reusing one real probability receipt isolates scheduling/counter limits;
// it is not evidence that these300 decisions were300 new network inferences.
for(let sequence=1;sequence<=300;sequence++){
 time=sequence*1000;const result=await policy.decide(decision(sequence,(sequence-1)*7),()=>receipt);
 assert.equal(result.stop,false);assert.equal(policy.status().enabled,true);
}
const state=policy.status();assert.equal(state.decisions,300);assert.equal(state.predictionCalls,600);
assert.equal(state.continuous,true);assert.equal(state.maxDecisions,null);assert.equal(state.maxMs,null);
assert.equal(policy.expired(),false);assert.equal(state.pendingRows,0);
const released=policy.stop('PAUSED');assert.ok(released.every(event=>!event.pressed));assert.equal(policy.status().enabled,false);
await policy.decide(decision(301,2100),()=>assert.fail('Explicit pause must stop continuous policy'));
for(const untilPause of [null,1,'yes'])assert.throws(()=>D.createDoomPolicy({vocab:O.OMNI_VOCAB,untilPause}),/OPTIONS_INVALID/);
""")

    def test_prepared_predictor_scope_opens_only_for_actual_policy_decisions(self):
        self.run_js(r"""
const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),head=actionHead('f');let scopes=0,calls=0;
const predict=input=>{calls++;return C.predictAsync(head,input);},withPredictor=async run=>{scopes++;return run(predict);};
await policy.decide(decision(1,0),undefined,{withPredictor});assert.equal(scopes,1);assert.equal(calls,2);
await policy.decide(decision(2,1),undefined,{withPredictor});assert.equal(scopes,1);assert.equal(calls,2);
for(let turn=2;turn<=16;turn++)await policy.decide(decision(turn+1,(turn-1)*7),undefined,{withPredictor});
assert.equal(scopes,16);assert.equal(calls,32);
const boundary=await policy.decide(decision(18,112,{kills:1}),undefined,{withPredictor});
assert.equal(boundary.stop,true);assert.equal(scopes,16);assert.equal(calls,32,'A training handoff must not prepare unused inference state');
await assert.rejects(policy.decide(decision(19,119),predict,{withPredictor:1}),/PREDICTOR_INVALID/);
""")

    def test_entering_level_baselines_spawn_without_rewarding_idle(self):
        self.run_js(r"""
const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),head=actionHead('f'),
 predict=input=>C.predictAsync(head,input),cell=64*65536,spawn={x:cell*2,y:cell};
await policy.decide(decision(1,0,{phase:'menu'}),predict);
await policy.decide(decision(2,7,spawn),predict);
await policy.decide(decision(3,14,spawn),predict);
assert.equal(policy.status().outcomes.newTiles,0,'The first real level position is a baseline, not a later idle reward');
assert.equal(policy.status().pendingRows,0);assert.ok(Math.abs(policy.status().score+.005)<1e-12);
await policy.decide(decision(4,21,{x:spawn.x+cell,y:spawn.y}),predict);
assert.equal(policy.status().outcomes.newTiles,1);assert.equal(policy.status().pendingRows,2,'Only the later actual new-tile interval supplies labels');
""")

    def test_decision_timing_includes_lazy_scope_setup_and_cleanup(self):
        self.run_js(r"""
let time=0;const head=actionHead('f'),policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>time}),
 withPredictor=async run=>{time+=7;const result=await run(input=>{time+=3;return C.predictAsync(head,input);});time+=5;return result;};
await policy.decide(decision(1,0),undefined,{withPredictor});
const state=policy.status();assert.equal(state.predictionCalls,2);assert.equal(state.predictionMs,6);
assert.equal(state.maxPredictionMs,3);assert.equal(state.decisionCalls,1);assert.equal(state.decisionMs,18);assert.equal(state.maxDecisionMs,18);
await policy.decide(decision(2,1),undefined,{withPredictor});assert.equal(policy.status().decisionCalls,1);
assert.equal(policy.status().decisionMs,18,'A frame skipped by the tic interval is not a timed inference turn');
const gate=deferred(),aborted=new AbortController(),pending=policy.decide(decision(3,7),undefined,
 {signal:aborted.signal,withPredictor:async()=>{time+=2;await gate.promise;throw Error('ABORTED_SCOPE');}});
aborted.abort();gate.resolve();await pending;
assert.equal(policy.status().decisionCalls,2,'A started then canceled scope remains an actual timed attempt');
assert.equal(policy.status().decisions,1);assert.equal(policy.status().decisionMs,20);
""")

    def test_pause_limits_and_invalid_frames_never_emit_a_late_keydown(self):
        self.run_js(r"""
const model=actionHead('h'),prediction=await C.predictAsync(model,Array(16).fill('a'));
for(const mode of ['manual','abort','expiry']){
 let time=0;const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>time,maxMs:100}),control=new AbortController();
 await policy.decide(decision(1,0),input=>C.predictAsync(model,input));
 const gate=deferred(),pending=policy.decide(decision(2,7),()=>gate.promise,{signal:control.signal});
 if(mode==='manual'){const release=policy.stop('MANUAL');assert.ok(release.every(e=>!e.pressed)&&release.length<=2);}
 else if(mode==='abort')control.abort();else time=100;
 gate.resolve(prediction);const result=await pending;assert.ok(result.events.every(e=>!e.pressed));assert.equal(policy.status().decisions,1);
 assert.equal(policy.status().enabled,false);assert.equal(policy.status().pendingRows,0);
}
const finite=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0,maxDecisions:1}),last=await finite.decide(decision(1,0),input=>C.predictAsync(model,input));
assert.equal(last.stop,true);assert.ok(last.events.every(e=>!e.pressed));assert.equal(finite.status().decisions,1);
await finite.decide(decision(2,7),()=>assert.fail('Limit was not terminal'));
const strict=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),wrong=decision(1,0);wrong.frame.sequence++;
await assert.rejects(strict.decide(wrong,()=>{}),/STALE_FRAME/);
for(const extra of [{x:Infinity},{kills:-1},{episode:256},{unexpected:1}])await assert.rejects(strict.decide(decision(1,0,extra),()=>{}),/OBSERVATION_INVALID/);
assert.throws(()=>D.frameBins({...decision(1,0).frame,width:1.5}),/FRAME_INVALID/);
assert.throws(()=>D.createDoomPolicy({vocab:O.OMNI_VOCAB,maxDecisions:257}),/OPTIONS_INVALID/);
assert.throws(()=>D.createDoomPolicy({vocab:O.OMNI_VOCAB,now:()=>NaN}),/CLOCK_INVALID/);
const bounded=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0});
await bounded.decide(decision(1,0),input=>C.predictAsync(model,input));
await bounded.decide(decision(2,7,{kills:2147483647}),input=>C.predictAsync(model,input));
assert.equal(bounded.status().latest.raw.kills,2147483647);assert.ok(bounded.status().score>1000000);
const clipped=bounded.takeReplay();assert.ok(clipped.every(row=>row.score===1000000));
assert.equal(O.updateDoomReplay(O.initSession(),clipped).status,'PASS','Bounded replay weights never erase the independently reported raw outcome');
""")

    def test_owned_replay_replaces_only_higher_return_labels_and_roundtrips(self):
        self.run_js(r"""
let session=O.initSession();session=O.addMaterial(session,'User material survives game replay.',{context:16}).session;
const user=structuredClone(session.materials),first=O.updateDoomReplay(session,[replayRow('1','f',2)]);
assert.equal(first.status,'PASS');assert.deepEqual(first.session.materials.slice(0,1),user);assert.equal(session.materials.length,1);
const higher=O.updateDoomReplay(first.session,[replayRow('1','d',3)]),material=higher.session.materials.find(row=>row.owner===O.DOOM_REPLAY_OWNER);
assert.equal(JSON.parse(material.value).target,'d');assert.deepEqual(material.returns,[3]);
const lower=O.updateDoomReplay(higher.session,[replayRow('1','f',2)]);assert.equal(lower.status,'UNCHANGED');assert.deepEqual(lower.session,higher.session);
const duplicates=O.updateDoomReplay(higher.session,[replayRow('1','f',3)]);assert.equal(duplicates.status,'UNCHANGED');
const model=C.createModel(scene(),O.OMNI_VOCAB,{hidden:4,context:16,seed:42}),packed=await packModel(model,{learningState:higher.session}),restored=await unpackModel(packed.bytes);
assert.deepEqual(restored.learningState,higher.session);O.validateSession(JSON.parse(O.serializeSession(restored.learningState)));
const independent=O.cloneSession(restored.learningState);independent.materials.at(-1).returns[0]=77;assert.equal(material.returns[0],3);
const prepared=O.prepareDataset(higher.session,{context:16,maxExamples:2048});assert.ok(prepared.stats.trainCoverage.selectedBySource.replay>0);
for(const score of [0,-1,Infinity,1000001])assert.throws(()=>O.updateDoomReplay(higher.session,[replayRow('2','f',score)]),/CONTROLLER_REPLAY_INVALID/);
""")

    def test_spatial_positive_roles_enter_full_legacy_replay_without_losing_rare_success_or_user_text(self):
        self.run_js(r"""
let session=O.addMaterial(O.initSession(),'Keep the user learning material.',{context:16}).session;
const users=structuredClone(session.materials),oldRows=Array.from({length:16},(_,index)=>{
 const row=replayRow(String(index%10),index%2?'n':'f',index===0?10:.095);
 row.input[1]=index%2?'o':'a';row.input[9]=String(Math.floor(index/10));return row;
});
session=O.updateDoomReplay(session,oldRows).session;
const before=O.serializeSession(session),head=actionHead('b','n'),newRows=[];
for(const health of [100,80]){
 const policy=D.createDoomPolicy({vocab:O.OMNI_VOCAB,seed:12345,now:()=>0}),predict=input=>C.predictAsync(head,input);
 await policy.decide(spatialDecision(1,0,{health,target:[1,0,300,1]}),predict);
 await policy.decide(spatialDecision(2,7,{health,x:32*65536,target:[1,0,268,1]}),predict);
 const measured=policy.takeReplay();assert.equal(measured.length,2);
 assert.ok(measured.every(row=>Math.abs(row.score-.059)<1e-12));newRows.push(...measured);
}
const result=O.updateDoomReplay(session,newRows);assert.equal(result.status,'PASS');
assert.equal(O.serializeSession(session),before,'Replay admission cannot mutate the existing canonical session');
assert.deepEqual(result.session.materials.slice(0,1),users);assert.ok(O.sessionBytes(result.session)<=8192);
const material=result.session.materials.find(row=>row.owner===O.DOOM_REPLAY_OWNER),
 kept=material.value.split('\n').map((line,index)=>({...JSON.parse(line),score:material.returns[index]}));
assert.equal(kept.length,16);assert.equal(material.returns.length,16);
assert.ok(kept.some(row=>plain(row.input)===plain(oldRows[0].input)&&row.score===10),
 'The small spatial share must retain the rare measured high-return success');
for(const role of ['o','a']){
 const actual=newRows.filter(row=>row.input[1]===role);
 assert.equal(actual.length,2);assert.ok(actual.every(row=>kept.some(old=>plain(old.input)===plain(row.input)&&old.target===row.target)));
}
const selected=new Set();for(let attempt=0;attempt<32;attempt++){
 const plan=O.doomReplayTraining(result.session,attempt,{vocab:O.OMNI_VOCAB,context:16});
 assert.equal(plan.rows.length,16,'Every retained experience remains in the replay-fit validation panel');
 selected.add(plain(plan.rows[plan.selectedIndex].input));
}
assert.ok(newRows.every(row=>selected.has(plain(row.input))),
 'New geometric experience must eventually reach actual SGD selection instead of only being displayed');
O.validateSession(JSON.parse(O.serializeSession(result.session)));
""")

    def test_owned_replay_bounds_never_evict_user_material(self):
        self.run_js(r"""
const full={schema:O.SESSION_SCHEMA,revision:0,materials:Array.from({length:16},(_,i)=>({kind:'text',value:'user material '+i}))};
O.validateSession(full);const original=plain(full),refused=O.updateDoomReplay(full,[replayRow()]);
assert.equal(refused.status,'FULL');assert.equal(plain(refused.session),original);assert.equal(plain(full),original);
let session=O.updateDoomReplay({...full,materials:full.materials.slice(0,15)},[replayRow()]).session;
const users=structuredClone(session.materials.filter(row=>!row.owner));
for(let round=0;round<4;round++){
 const rows=Array.from({length:16},(_,i)=>{const row=replayRow(String(i%10),'f',1+round);row.input[10]=String(Math.floor(i/10));row.input[11]=String(round);return row;});
 const updated=O.updateDoomReplay(session,rows);assert.equal(updated.status,'PASS');session=updated.session;
 assert.deepEqual(session.materials.filter(row=>!row.owner),users);assert.equal(session.materials.length,16);
 const material=session.materials.find(row=>row.owner===O.DOOM_REPLAY_OWNER);assert.equal(material.returns.length,16);assert.equal(material.value.split('\n').length,16);
 assert.ok(O.sessionBytes(session)<=O.MAX_SESSION_BYTES);
}
const duplicate=O.cloneSession(session);duplicate.materials.push(structuredClone(duplicate.materials.at(-1)));
assert.throws(()=>O.validateSession(duplicate),/MATERIAL_COUNT_INVALID|CONTROLLER_REPLAY_INVALID/);
""")

    def test_workbench_game_boundary_runs_real_sgd_and_preserves_guest_position(self):
        self.run_js(r"""
let seed=await sharedSeed();seed=sharedWrite(seed,seed.language.offset,new Int16Array(258*8));
const state=C.inspect(seed),words=state.words;
for(const name of ['inputW','hiddenBias','outputW','outputBias']){const part=state.layout.segments[name];words.fill(0,part.offset,part.offset+part.length);}
// Place a real quantized probability immediately below its rounding edge;
// the normal .01 SGD step then yields a measurable replay-fit improvement.
words[state.layout.segments.outputBias.offset+seed.vocab.indexOf('a')]=31;
const observed=V.read(Geo.observeGeometry(seed.scene.geometry,seed.scene.time),{wordCount:words.length});
seed.scene.geometry.localPositions=V.projectLocal(words,observed.layout,seed.scene.geometry.localPositions);C.validateModel(seed);
const factory=await controlledFactory('return await core.trainAsync(...args);',undefined,null,'',null,
 '__qualify:qualifyDoomTrial,__apply:applyDoomTrial,__gamePerform:perform,'),
 h=await ready({files:await sharedFiles(seed),factory,now:()=>0}),
 program=[...li(10,77),...li(5,1024),ST(5,10),I(10,10,1),HALT],image=new Uint8Array(program.length*4),imageView=new DataView(image.buffer);
program.forEach((value,i)=>imageView.setUint32(i*4,value,true));
const guest=C.attachGuest(h.wb.api.model(),image,{entry:0,ramBytes:4096}),
 view=await C.createGuestLearningViewAsync(guest),before=plain(guest),viewBefore=plain(view),initialHead=plain(h.wb.api.model()),
 policy={takeReplay:()=>[replayRow('1','a',1)]},
 staged=O.updateDoomReplay(O.cloneSession(h.wb.api.session()),policy.takeReplay());
assert.equal(staged.status,'PASS');const replay=staged.session,replayBefore=plain(replay);let learned,qualified,latest,latestBefore,cpu;
try{
 await h.wb.api.__gamePerform(async token=>{
  qualified=await h.wb.api.__qualify(view,replay,token,()=>false);
  assert.ok(qualified,'Real replay-fit gain and every independent guard must qualify the candidate');
  assert.equal(qualified.stats.result,'READY');assert.equal(qualified.language.accepted,true);
  assert.equal(qualified.primaryScore.status,'PASS');assert.equal(qualified.primaryScore.metricsComplete,true);
  assert.ok(qualified.primaryScore.examples>0);
  for(const name of O.CAUSAL_KNOWLEDGE_DOMAINS){
   assert.ok(qualified.primaryScore.groupedMetrics[name].examples>0);
   assert.ok(Number.isFinite(qualified.retention.anchors[name]));
   assert.ok(qualified.language.anchorBefore[name].examples>0);assert.ok(qualified.language.anchorAfter[name].examples>0);
  }
  const advanced=await C.runProcessorAsync(guest,{instructions:6,execution:'reference',guestNow:()=>0});
  assert.equal(advanced.status,'PASS');latest=advanced.model;cpu=C.inspectProcessor(latest);latestBefore=plain(latest);
  assert.equal(cpu.retired,6);assert.equal(cpu.registers[10],78);
  assert.equal(new DataView(C.readGuestMemory(latest,1024,4).buffer).getUint32(0,true),77);
  learned=await h.wb.api.__apply(latest,view,qualified,replay,token,()=>false);return {status:'PASS'};
 });
 assert.ok(learned.event,'Real replay-fit gain and independent symbol/causal guards retain a candidate');
 assert.equal(learned.event.updates,1);assert.ok(learned.event.afterLoss<learned.event.beforeLoss);
 assert.equal(C.inspect(learned.model).steps,C.inspect(latest).steps+1);assert.deepEqual(C.inspectProcessor(learned.model),cpu);
 assert.deepEqual(learned.model.memory,latest.memory,'Applying a frozen learner result preserves the latest live RAM, including work after qualification');
 assert.deepEqual(learned.model.tensor,latest.tensor,'Zero E/B keeps the actual decoder exactly unchanged in this scoped fixture');
 assert.equal(qualified.stats.result,'AWAITING_ACK');assert.equal(h.wb.status().guest.learningStats.qualified,1);
 assert.equal(plain(guest),before);assert.equal(plain(view),viewBefore);assert.equal(plain(latest),latestBefore);
 assert.equal(plain(replay),replayBefore);assert.equal(plain(h.wb.api.model()),initialHead);assert.deepEqual(h.wb.api.session(),O.initSession());
 assert.equal(writes(h).length,0,'Qualification and application proposals have no persistence authority');
 assert.equal(h.wb.status().learningTotals.game,0,'A proposal is not an acknowledged accepted game pass');
 assert.ok(learned.replay.materials.some(material=>material.owner===O.DOOM_REPLAY_OWNER));C.validateModel(learned.model);
}finally{C.releaseGuestLearningView(view);h.wb.cancel('TEST_END');}
""")
