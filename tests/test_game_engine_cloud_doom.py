"""Opt-in execution of the actual bundled RV32IM Doom guest, never Main.

Normal unittest checks only the build artifact. --doom-probe can execute for
up to ten minutes, using an already installed, independently verified WAD.
No model snapshots, images, compiler or WAD copies are retained by the probe.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

from backend.test_artifact_budget import ArtifactBudget

ROOT = Path(__file__).resolve().parents[1]
GUEST = ROOT / 'qml/components/engine/guest'
NODE = shutil.which('node')
LEGACY_FIRST_FRAME_HASH = '8414af742ef0a3fda44cea169c8a5f79c2df3815a4bc6dbfcc2c9e5c9a22e9fc'
LEGACY_LEVEL_FRAME_HASH = '30adcadcce97f8b40fa33f4e9bfc3a2581f28d769415a51ac3ed3eec4b097887'
FRAME_WINDOW_JS = r"""
function steadyWindow(times,retirements,warmup=60){
 const count=Math.max(0,times.length-warmup);if(!count)return null;
 assert.ok(retirements.length===times.length&&retirements.slice(warmup-1).every(Number.isSafeInteger),'every steady frame needs its real committed retirement count');
 const gaps=[];for(let i=warmup+1;i<times.length;i++)gaps.push(times[i]-times[i-1]);
 const ordered=gaps.slice().sort((a,b)=>a-b),mid=Math.floor(ordered.length/2),
  median=ordered.length?(ordered.length%2?ordered[mid]:(ordered[mid-1]+ordered[mid])/2):null,
  span=count>1?times.at(-1)-times[warmup]:0,
  work=retirements.at(-1)-retirements[warmup-1];
 return {warmupFrames:warmup,frames:count,intervals:gaps.length,spanMs:span,
  frameHz:span>0?gaps.length*1000/span:0,medianFrameMs:median,
  p95FrameMs:ordered.length?ordered[Math.max(0,Math.ceil(ordered.length*.95)-1)]:null,
  retiredInstructions:work,instructionsPerFrame:work/count,
  timingScope:`Frame${warmup+1} onward callbacks, excluding startup, first-frame export/reload gap and final export/admission. Instruction work starts immediately after frame${warmup}.`};
}
"""
CLOCK_AUDIT_JS = r"""
function createClockAudit(config,manifest,ram){
 if(!config.clockSymbols)return null;
 const active=manifest.tickMode==='active-clock-35hz-present-60hz';
 assert.ok(active||manifest.tickMode==='guest-clock-35hz-present-60hz');
 assert.equal(config.clockSymbols.imageSha256,manifest.sha256,'clock symbols must match the executed image');
 const names=['gg_present_clock_mode','gg_present_base_ms','gg_present_frame','gametic','last_update_time','is_wiping_screen'],
  symbols=config.clockSymbols.symbols,view=new DataView(ram.buffer),samples=[];
 for(const name of names)assert.ok(Number.isInteger(symbols[name])&&symbols[name]>=manifest.loadAddress&&!(symbols[name]&3)&&symbols[name]<=ram.length-4,'clock symbol '+name);
 const word=name=>view.getUint32(symbols[name],true);
 let clockTicks=0,logicTicks=0,wipeTicks=0,sixtyStepWindows=0;
 return {
  frame(activeMs=null){
   assert.ok(samples.length<180,'bounded clock audit storage');
   const state={mode:word('gg_present_clock_mode'),baseMs:word('gg_present_base_ms'),frame:word('gg_present_frame'),
    gametic:word('gametic'),lastUpdate:word('last_update_time'),wiping:word('is_wiping_screen')};
   assert.equal(state.mode,1);assert.equal(state.frame,samples.length);assert.ok(state.wiping===0||state.wiping===1);
   if(samples.length){
    const first=samples[0],previous=samples.at(-1),elapsed=active?Math.floor(activeMs):Math.floor(state.frame*1000/60),
     expected=Math.floor((state.baseMs+elapsed)*35/1000)-Math.floor(state.baseMs*35/1000),
     delta=state.lastUpdate-previous.lastUpdate,logic=(state.gametic-previous.gametic)>>>0;
    assert.equal(state.baseMs,first.baseMs);assert.equal(state.lastUpdate-first.lastUpdate,expected,'actual I_GetTime35Hz cadence');
    assert.ok(delta>=0&&delta<=(active?4:1),'bounded35Hz catch-up');
    if(active)assert.ok(logic>=0&&logic<=delta,'actual game ticks cannot exceed clock updates');
    else assert.equal(logic,delta&&!previous.wiping?1:0,'actual game tic versus wipe/no-tic presentation');
    clockTicks+=delta;logicTicks+=logic;wipeTicks+=delta-logic;
    if(!active&&samples.length>=60){assert.equal(state.lastUpdate-samples[samples.length-60].lastUpdate,35,'exactly35ticks per60presentation steps');sixtyStepWindows++;}
   }
   samples.push(state);
  },
  result(){return {status:'PASS',source:'actual guest-RAM globals at present ECALL',validatedFrames:samples.length,
   clockTicks,logicTicks,wipeTicks,sixtyStepWindows,first:samples[0]??null,last:samples.at(-1)??null,
   physicalPacingVerified:false,scope:active?'35Hz game/wipe tics versus injected active elapsed milliseconds; no physical FPS claim.':'35Hz game/wipe tics and60Hz guest presentation steps; no physical60Hz timing claim.'};}
 };
}
"""


def probe_shape(hidden=16, context=4, points_per_cloud=None):
    """Use the current primary-word layout and the same nine-sphere bound.

    Keep the old 256-point preset when it fits. Larger fixtures reserve the
    next 32-point increment needed by the actual guest's 200 device words;
    an explicit preset can reproduce a retained desktop topology exactly.
    """
    if type(hidden) is not int or not 4 <= hidden <= 128:
        raise ValueError('Probe hidden neurons must be 4..128')
    if type(context) is not int or not 4 <= context <= 16:
        raise ValueError('Probe context must be 4..16')
    words = hidden * (64 + 2 * context + 2) + 3 * 64 + context + 13 + 200
    points = (words * 16 + 35) // 36
    if points_per_cloud is None:
        points_per_cloud = max(256, ((points + 9 * 32 - 1) // (9 * 32)) * 32)
    if (type(points_per_cloud) is not int or not 1 <= points_per_cloud <= 8192 // 9
            or points > 9 * points_per_cloud):
        raise ValueError('Probe nine-sphere capacity is insufficient or exceeds8192 points')
    return {'hidden': hidden, 'context': context, 'pointsPerCloud': points_per_cloud,
            'clouds': 9, 'points': 9 * points_per_cloud, 'requiredWords': words,
            'requiredPoints': points}


@unittest.skipUnless(os.environ.get('GG_DOOM_OBSERVATION_PROBE')=='1' and NODE,
                     'Explicit owned real-Doom observation probe required')
class GeometricDoomObservationTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('GG_DOOM_REDKEY_PROBE')=='1',
                         'Explicit original E1M2 redcard pickup/room-return diagnostic required')
    def test_real_e1m2_red_card_room_uses_actual_inventory_and_leaves_autonomously(self):
        self._run_real_tagged_room_probe(2)

    @unittest.skipUnless(os.environ.get('GG_DOOM_SERIAL_GATE_PROBE')=='1',
                         'Explicit original E1M6 multi-tag room generalization diagnostic required')
    def test_real_e1m6_serial_gate_room_has_an_actual_original_world_goal(self):
        self._run_real_tagged_room_probe(6)

    def _run_real_tagged_room_probe(self,target_map):
        from backend.application_paths import STATE_ROOT
        from tests.test_game_engine_cloud_guest import HARNESS
        self.assertIn(target_map,(2,6))
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not asset.is_file():
            self.skipTest('Installed verified WAD required; no download or user-state access')
        strict=os.environ.get('GG_DOOM_REDKEY_STRICT','0') if target_map==2 else os.environ.get('GG_DOOM_SERIAL_GATE_STRICT','0')
        self.assertIn(strict,('0','1'))
        isolation=os.environ.get('GG_DOOM_SERIAL_REALTIME_ISOLATION','0') if target_map==6 else '0'
        self.assertIn(isolation,('0','1'))
        self.assertFalse(strict=='1' and isolation=='1','One-turn clock isolation is diagnostic only, never a strict room-departure proof')
        source=HARNESS+r'''
import {readFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {createDoomPolicy} from './qml/components/engine/RelationCloudDoomPolicy.js';
const strict=__STRICT__,isolation=__ISOLATION__,targetMap=__MAP__,spawn=__SPAWN__,spawnSector=__SECTOR__,keyRoom=targetMap===2,
 began=performance.now(),maxDecisions=isolation?1:keyRoom&&strict?256:64,
 hash=bytes=>createHash('sha256').update(bytes).digest('hex'),audit={latest:null,lastEight:[],route:[],nullReferences:0,references:0,redDoorReference:false,redDoorSectorSeen:false,
  failedMotion:0,maxStall:0,maxRecovery:0,keyTransition:null,initialAfterPickup:null,initialAfterSetup:null,leftKeyRoom:false,
  leftInitialRoom:false,firstExit:null,deadObservations:0,hopsMinimum:null},
 watchdog=setTimeout(()=>{console.error(JSON.stringify({status:'FAIL',failure:'Finite60second whole tagged-room probe',audit}));process.exit(1);},59000),
 remaining=()=>{const left=59000-(performance.now()-began);assert.ok(left>0,'Finite60second whole tagged-room probe');return Math.max(1,Math.floor(left));};
let learner=null,policy=null;
try{
 const manifest=JSON.parse(await readFile('./qml/components/engine/guest/doom.json','utf8')),image=Uint8Array.from(await readFile('./qml/components/engine/guest/doom.bin')),
  kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),original=Uint8Array.from(await readFile(__ASSET__));
 assert.equal(hash(image),manifest.sha256);assert.equal(hash(kernel),manifest.kernelSha256);assert.equal(hash(original),manifest.assetSha256);
 const raw=new DataView(original.buffer,original.byteOffset,original.byteLength),count=raw.getUint32(4,true),directory=raw.getUint32(8,true),entries=[];
 for(let i=0;i<count;i++){const at=directory+i*16;entries.push({name:new TextDecoder().decode(original.subarray(at+8,at+16)).replace(/\0.*$/,''),
  at:raw.getUint32(at,true),bytes:raw.getUint32(at+4,true)});}
 const map=entries.findIndex(row=>row.name==='E1M'+targetMap),lumps=entries.slice(map+1,map+11),things=lumps.find(r=>r.name==='THINGS'),sectors=lumps.find(r=>r.name==='SECTORS'),lines=lumps.find(r=>r.name==='LINEDEFS'),sides=lumps.find(r=>r.name==='SIDEDEFS');
 assert.ok(map>=0&&things&&sectors&&lines&&sides);const floors=Array.from({length:sectors.bytes/26},(_,i)=>raw.getInt16(sectors.at+i*26,true)),
  goalFact=ref=>{if(!ref||ref[4]!==2||ref[5]<=0||ref[5]>lines.bytes/14)return null;const at=lines.at+(ref[5]-1)*14,
   front=raw.getUint16(at+10,true),back=raw.getUint16(at+12,true),sector=side=>side===65535?null:raw.getUint16(sides.at+side*30+28,true);
   return {line:ref[5],special:raw.getUint16(at+6,true),tag:raw.getUint16(at+8,true),frontSector:sector(front),backSector:sector(back)};};
 let start=null,red=null;for(let at=things.at;at<things.at+things.bytes;at+=10){const type=raw.getUint16(at+6,true);if(type===1){assert.equal(start,null);start=at;}
  if(type===13){assert.equal(red,null);red={x:raw.getInt16(at,true),y:raw.getInt16(at+2,true)};}}
 if(keyRoom){assert.deepEqual(red,{x:1136,y:352});assert.equal(floors[62],248);assert.equal(floors[16],232);assert.equal(floors[66],232);}
 else assert.equal(floors[51],136);assert.ok(start!==null);
 const asset=original.slice(),edit=new DataView(asset.buffer);edit.setInt16(start,spawn[0],true);edit.setInt16(start+2,spawn[1],true);edit.setUint16(start+4,spawn[2],true);
 let changedBytes=0;for(let i=0;i<asset.length;i++)if(asset[i]!==original[i]){changedBytes++;assert.ok(i>=start&&i<start+6,'Only selected map player1spawn x/y/angle may change');}
 assert.ok(changedBytes>0&&changedBytes<=6);
 const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2),
  base=C.createModel(scene,O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),factor=C.attachFactorizedTensor(base,{rows:8192,columns:64,rank:2}),
  language=(await C.enableCausalLanguageAsync(factor,{width:8,layers:1,heads:2,ffn:8,context:32,factorRank:4})).model,
  shared=(await C.enableSharedFeaturesAsync(language)).model,data=O.prepareDataset(O.initSession(),{vocab:shared.vocab,context:16,maxExamples:64}),
  trained=await C.trainAsync(shared,data,{steps:32,learningRate:.1,budgetMs:Math.min(10000,remaining()),validationExecution:'sequential'});
 assert.equal(trained.status,'PASS');assert.ok(C.describe(trained.model).sharedNetwork.connected);
 const guest=C.attachGuest(trained.model,image,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,assetBytes:asset.length,assetHash:hash(asset)});
 let activeMs=0,frames=0,warp=false,tap=false,keyBefore=null;
 // Fixture startup only: original idclev loads the selected real map. E1M2
 // additionally taps forward to touch its unchanged redcard. No AI route,
 // inventory bit or observation is scripted; E1M6 keeps default inventory.
 const setup=await C.runProcessorAsync(guest,{kernel,asset,continuous:true,untilPause:true,budgetMs:Math.min(25000,remaining()),shouldPause:()=>false,
  guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;frames++;},onDecision:event=>{remaining();const o=event.observation;assert.ok(frames<300,'Finite real menu/warp/pickup fixture');
   if(o.phase!=='level')return {events:[{key:13,pressed:true},{key:13,pressed:false}]};
   if(o.map===1&&!warp){warp=true;return {events:[...('idclev1'+targetMap)].flatMap(c=>[{key:c.charCodeAt(0),pressed:true},{key:c.charCodeAt(0),pressed:false}])};}
   if(o.map!==targetMap)return {};
   if(keyBefore===null){assert.equal(o.world[2],spawnSector);assert.equal(o.health,100);assert.equal(o.world[6],0);keyBefore=o.world[6];}
   if(!keyRoom)return {stop:true};
   if(o.world[6]&4){audit.keyTransition={before:keyBefore,after:o.world[6],gameTic:o.gameTic,xy:[o.x/65536,o.y/65536],sector:o.world[2]};
    return {events:[{key:0xad,pressed:false}],stop:true};}
   if(!tap){tap=true;return {events:[{key:0xad,pressed:true}]};}return {};
  }});
 assert.equal(setup.stopReason,'DECISION');if(keyRoom){assert.ok(audit.keyTransition&&tap);assert.equal(audit.keyTransition.before&4,0);assert.equal(audit.keyTransition.after&4,4);}
 else{assert.equal(setup.observation.world[6],0);assert.deepEqual([setup.observation.x/65536,setup.observation.y/65536],spawn.slice(0,2));}
 assert.equal(setup.observation.map,targetMap);assert.equal(setup.observation.world[2],spawnSector);assert.equal(setup.observation.health,100);
 audit.initialAfterSetup={gameTic:setup.observation.gameTic,world:setup.observation.world,reference:setup.observation.reference,goalFact:goalFact(setup.observation.reference),clearance:setup.observation.clearance,
  health:setup.observation.health,ammo:setup.observation.ammo,angle:setup.observation.angle,xy:[setup.observation.x/65536,setup.observation.y/65536]};
 if(keyRoom)audit.initialAfterPickup=audit.initialAfterSetup;
 if(strict||!keyRoom)assert.ok(audit.initialAfterSetup.reference,keyRoom?'The native redcard pickup must retain a real engine-world goal reference':'The independent native E1M6 fixture must have a real engine-world goal before autonomous control');
 const frozen=parameters(setup.model);learner=await C.createGuestLearningViewAsync(setup.model);
 policy=createDoomPolicy({vocab:learner.vocab,context:16,seed:42,untilPause:true,continuousLearning:true});
 let previous=null,previousAction=null,predictions=0,departed=false,initialHops=null,isolationObservedTic=null;
 const result=await C.runProcessorAsync(setup.model,{kernel,asset,continuous:true,untilPause:true,
  ...(isolation?{clockMode:'realtime',guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;}}:{clockMode:'training',trainingPreviewMs:0}),
  budgetMs:remaining(),shouldPause:()=>false,onDecision:async(event,control)=>{remaining();const o=event.observation;
   assert.equal(o.episode,1);assert.equal(o.map,targetMap);if(keyRoom)assert.equal(o.world[6]&4,4,'The actual engine must retain the acquired redcard');
   const stateBefore=policy.status(),sector=o.world[2],row={tic:o.gameTic,sector,floor:floors[sector],world:o.world,keys:o.world[6],xy:[o.x/65536,o.y/65536],angle:o.angle,
    health:o.health,ammo:o.ammo,kills:o.kills,dead:o.dead,clearance:o.clearance,reference:o.reference,goalFact:goalFact(o.reference),target:o.target};
   audit.latest=row;audit.lastEight.push(row);if(audit.lastEight.length>8)audit.lastEight.shift();
   if(o.dead)audit.deadObservations++;
   if(sector!==spawnSector){audit.leftInitialRoom=true;audit.firstExit??={tic:o.gameTic,fromSector:spawnSector,sector,floor:floors[sector],keys:o.world[6],
    xy:row.xy,health:o.health,dead:o.dead,reference:o.reference,previousAction,previousXY:previous?[previous.x/65536,previous.y/65536]:null};}
   if(audit.route.at(-1)?.sector!==sector){assert.ok(audit.route.length<128);audit.route.push({sector,floor:floors[sector],tic:o.gameTic,reference:o.reference});}
   if(o.reference){audit.references++;initialHops??=o.reference[7];audit.hopsMinimum=Math.min(audit.hopsMinimum??Infinity,o.reference[7]);
    if(keyRoom&&[528,529].includes(o.reference[3]))audit.redDoorReference=true;}else audit.nullReferences++;
   if(previous&&o.gameTic>previous.gameTic&&['b','h'].includes(previousAction)&&Math.hypot(o.x-previous.x,o.y-previous.y)<65536)audit.failedMotion++;
   if(keyRoom&&[16,66].includes(sector))audit.leftKeyRoom=true;
   if(keyRoom&&sector===99)audit.redDoorSectorSeen=true;
   if(keyRoom&&audit.leftKeyRoom&&o.reference?.[4]===2&&audit.references>=10&&audit.hopsMinimum<initialHops&&!o.dead){
    departed=true;return {events:policy.stop('RED_KEY_ROOM_LEFT_ON_REAL_EXIT_ROUTE'),stop:true};}
   if(!keyRoom&&strict&&sector===43&&!o.dead){
    departed=true;return {events:policy.stop('SERIAL_GATE_ROOM_LEFT_ON_ACTUAL_GEOMETRY'),stop:true};}
   if(isolation&&stateBefore.decisions===1){
    if(o.gameTic>setup.observation.gameTic){isolationObservedTic=o.gameTic;return {events:policy.stop('ISOLATED_NEXT_REAL_TIC'),stop:true};}
    return {};
   }
   if(!isolation&&stateBefore.decisions>=maxDecisions)return {events:policy.stop('FINITE_RED_KEY_ROOM_HORIZON'),stop:true};
   const response=await policy.decide(event,undefined,{signal:control.signal,withPredictor:run=>C.withPrimaryPredictorAsync(learner,predict=>run(async input=>{
    predictions++;const r=await predict(O.encodeInput(input,learner));assert.equal(r.status,'PASS');assert.equal(r.updates,0);return r;}),
    {budgetMs:Math.min(3000,remaining()),maxPredictions:2,shouldCancel:()=>control.signal.aborted})}),state=policy.status(),guidance=state.perception?.guidance;
   row.guidance=guidance;audit.maxStall=Math.max(audit.maxStall,guidance?.stalledIntervals??0);audit.maxRecovery=Math.max(audit.maxRecovery,guidance?.recoveryStep??0);
   previousAction=state.decisions>stateBefore.decisions?guidance?.action:null;previous=o;return response;
  }}),state=policy.status();
 audit.result={status:result.status,stopReason:result.stopReason,pc:result.pc,trapCode:result.trapCode,trapValue:result.trapValue,
  returnedA0:result.processor?.x10,exitCode:result.stopReason==='HALTED'&&result.processor?.devices
   ?(result.processor.devices[77]+65536*result.processor.devices[78])>>>0:null,
  retiredInstructions:result.retiredInstructions,consoleTail:(result.console??'').slice(-4096),
  registers:result.processor?.registers?{ra:result.processor.registers[1],sp:result.processor.registers[2],a0:result.processor.registers[10],a7:result.processor.registers[17]}:null,
  receipt:result.receipt?{actualGameTics:result.receipt.actualGameTics,logicalObservations:result.receipt.logicalObservations,
   renderedFrames:result.receipt.renderedFrames,geometryObservations:result.receipt.geometryObservations,
   virtualClockMs:result.receipt.virtualClockMs,decisionCount:result.receipt.decisionCount}:null};
 assert.equal(result.status,'PASS');assert.equal(result.stopReason,'DECISION');assert.equal(predictions,2*state.decisions);
 if(isolation){assert.equal(state.decisions,1);assert.equal(state.perception.guidance.action,'g');assert.ok(isolationObservedTic>setup.observation.gameTic);}
 assert.deepEqual(parameters(result.model),frozen);assert.equal(hash(original),manifest.assetSha256);
 if(strict){
  assert.ok(departed,keyRoom?'Actual AI must leave real redcard room onto a non-null exit route after native key pickup':'Actual AI must leave original E1M6 switchroom51 for its real neighboring sector43');
  assert.equal(state.outcomes.deaths,0);assert.equal(audit.deadObservations,0);assert.ok(result.observation.health>0);assert.equal(result.observation.dead,false);
  if(!keyRoom){assert.equal(audit.firstExit.sector,43);assert.equal(audit.firstExit.fromSector,51);}
 }
 console.log(JSON.stringify({status:strict?'PASS':'DIAGNOSTIC_ONLY',targetMap,strict,isolation,clockMode:isolation?'realtime':'training',isolationObservedTic,maxDecisions,departed,decisions:state.decisions,predictions,
  actualGameTics:result.observation.gameTic-setup.observation.gameTic,audit,outcomes:state.outcomes,spatialOutcomes:state.spatialOutcomes,
  wallMs:performance.now()-began,imageSha256:manifest.sha256,setupFrames:frames,
  setup:{kind:'owned-map-spawn-fixture',spawn,patchedWindowBytes:6,changedBytes,scriptedKeys:keyRoom?'menu Enter, original idclev12, short real forward pickup tap; all released before AI':'menu Enter, original idclev16 only; default inventory',
   originalGeometryEntitiesRules:true,notAnAIKeyAcquisitionProof:true},sourceWadUnchanged:true,primaryWeightsUnchanged:true,readOnlyForwards:true,noSGD:true,userStateWrites:0,
  scope:'Current real image, original selected map geometry/keys/gates. E1M2 validates actual0-to-red pickup; E1M6 preserves default inventory and strict mode requires original51-to43 room departure alive within64decisions. This is not a whole-map or learned-win proof. Fixture startup clearly separate from production neural control. Primary inputW/hiddenBias/outputW/outputBias equality and zero-update forwards are checked; this room probe does not independently hash every causal/factor page. No forced route, fake observation, actor-RAM/inventory patch, Main or checkpoint write; sector floor derives fromoriginalWAD.'}));
}catch(error){console.error(JSON.stringify({status:'FAIL',failure:String(error?.message??error),audit,policy:policy?.status()}));process.exitCode=1;}
finally{clearTimeout(watchdog);if(learner)C.releaseGuestLearningView(learner);}
'''.replace('__ASSET__',json.dumps(str(asset))).replace('__STRICT__','true' if strict=='1' else 'false').replace('__ISOLATION__','true' if isolation=='1' else 'false').replace('__MAP__',str(target_map)).replace('__SPAWN__',json.dumps([1176,352,180] if target_map==2 else [-64,2344,90])).replace('__SECTOR__','62' if target_map==2 else '51')
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--max-old-space-size=256','--input-type=module'],input=source,cwd=ROOT,
                env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path)),capture_output=True,text=True,encoding='utf-8',timeout=65)
            scratch.check_budget()
            failure=result.stderr[-4000:]
            if result.returncode:
                for line in result.stderr.splitlines():
                    if not line.startswith('{'):
                        continue
                    try:
                        item=json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if item.get('status')=='FAIL':
                        audit=item.get('audit') or {}
                        if 'route' in audit:
                            audit={**audit,'route':audit['route'][-24:]}
                        policy=item.get('policy') or {}
                        failure=json.dumps({'failure':item.get('failure'),'audit':audit,
                            'policy':{key:policy.get(key) for key in ('decisions','reason','outcomes','spatialOutcomes','perception')}},separators=(',',':'))
            self.assertEqual(result.returncode,0,failure)
            summary=json.loads(result.stdout);self.assertEqual(summary['status'],'PASS' if strict=='1' else 'DIAGNOSTIC_ONLY')
            print('Owned original E1M'+str(target_map)+' tagged-room proof: '+json.dumps(summary,separators=(',',':')),flush=True)
        self.assertFalse(scratch.path.exists())

    @unittest.skipUnless(os.environ.get('GG_DOOM_STAIRS_PROBE')=='1',
                         'Explicit original-geometry upper-room fixture and autonomous descent proof required')
    def test_real_upper_stair_room_returns_autonomously_to_lower_room(self):
        from backend.application_paths import STATE_ROOT
        from tests.test_game_engine_cloud_guest import HARNESS
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not asset.is_file():
            self.skipTest('Installed verified WAD required; no asset download')
        guest_root=Path(os.environ.get('GG_DOOM_STAIRS_GUEST_ROOT',str(GUEST))).resolve()
        policy=Path(os.environ.get('GG_DOOM_STAIRS_POLICY',str(GUEST.parent/'RelationCloudDoomPolicy.js'))).resolve()
        source=HARNESS+r'''
import {readFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
import * as O from './qml/components/engine/RelationCloudOmni.js';
const began=performance.now(),label=__LABEL__,beforeImage=label==='before',maxDecisions=96,hash=bytes=>createHash('sha256').update(bytes).digest('hex'),
 progress={latest:null,lastEight:[],sectors:[],failedMotion:0,maxStall:0,maxRecovery:0},
 watchdog=setTimeout(()=>{console.error(JSON.stringify({status:'FAIL',failure:'Finite60second stairs probe budget',progress}));process.exit(1);},59000),
 remaining=()=>{const left=59000-(performance.now()-began);assert.ok(left>0,'Finite60second whole stairs probe');return Math.max(1,Math.floor(left));};
let learner=null,policyController=null;
try{
 const manifest=JSON.parse(await readFile(__MANIFEST__,'utf8')),image=Uint8Array.from(await readFile(__IMAGE__)),
  kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),original=Uint8Array.from(await readFile(__ASSET__)),
  policySource=await readFile(__POLICY__,'utf8'),{createDoomPolicy}=await import('data:text/javascript;base64,'+Buffer.from(policySource).toString('base64'));
 assert.equal(hash(image),manifest.sha256);assert.equal(hash(kernel),manifest.kernelSha256);assert.equal(hash(original),manifest.assetSha256);
 const raw=new DataView(original.buffer,original.byteOffset,original.byteLength),count=raw.getUint32(4,true),directory=raw.getUint32(8,true),entries=[];
 for(let i=0;i<count;i++){const at=directory+i*16,name=new TextDecoder().decode(original.subarray(at+8,at+16)).replace(/\0.*$/,'');
  entries.push({name,at:raw.getUint32(at,true),bytes:raw.getUint32(at+4,true)});}
 const map=entries.findIndex(row=>row.name==='E1M1');assert.ok(map>=0);
 const things=entries.slice(map+1,map+11).find(row=>row.name==='THINGS'),sectors=entries.slice(map+1,map+11).find(row=>row.name==='SECTORS');
 assert.ok(things&&sectors);const floors=Array.from({length:sectors.bytes/26},(_,i)=>raw.getInt16(sectors.at+i*26,true));
 assert.deepEqual([35,36,27,26,25,43,42,24].map(i=>floors[i]),[104,88,72,56,40,24,8,-8]);
 let start=null;for(let offset=things.at;offset<things.at+things.bytes;offset+=10)if(raw.getUint16(offset+6,true)===1){assert.equal(start,null);start=offset;}
 assert.ok(start!==null);assert.deepEqual([raw.getInt16(start,true),raw.getInt16(start+2,true),raw.getUint16(start+4,true)],[1056,-3616,90]);
 // Fixture placement only. The original engine spawns/links the real player;
 // no actor RAM, geometry, enemy, rule, inventory or observation is patched.
 const asset=original.slice(),edit=new DataView(asset.buffer);edit.setInt16(start,0,true);edit.setInt16(start+2,-3232,true);edit.setUint16(start+4,0,true);
 let changedBytes=0;for(let i=0;i<asset.length;i++)if(asset[i]!==original[i]){changedBytes++;assert.ok(i>=start&&i<start+6,'Only x/y/angle six-byte spawn window may change');}
 assert.ok(changedBytes>0&&changedBytes<=6);const fixtureHash=hash(asset);
 const scene=S.captureScene(G.createGeometry(cloud({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2),
  base=C.createModel(scene,O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),factor=C.attachFactorizedTensor(base,{rows:8192,columns:64,rank:2}),
  language=(await C.enableCausalLanguageAsync(factor,{width:8,layers:1,heads:2,ffn:8,context:32,factorRank:4})).model,
  shared=(await C.enableSharedFeaturesAsync(language)).model,data=O.prepareDataset(O.initSession(),{vocab:shared.vocab,context:16,maxExamples:64}),
  trained=await C.trainAsync(shared,data,{steps:32,learningRate:.1,budgetMs:Math.min(10000,remaining()),validationExecution:'sequential'});
 assert.equal(trained.status,'PASS');assert.ok(C.describe(trained.model).sharedNetwork.connected);
 const guest=C.attachGuest(trained.model,image,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,assetBytes:asset.length,assetHash:fixtureHash});
 let activeMs=0,setupFrames=0,firstLevel=null;
 const setup=await C.runProcessorAsync(guest,{kernel,asset,continuous:true,untilPause:true,budgetMs:Math.min(15000,remaining()),shouldPause:()=>false,
  guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;setupFrames++;},onDecision:event=>{remaining();const o=event.observation;assert.ok(setupFrames<130);
   if(o.phase==='level'){firstLevel??=o.gameTic;return o.gameTic-firstLevel>=7?{stop:true}:{};}
   return {events:[{key:13,pressed:true},{key:13,pressed:false}]};}});
 assert.equal(setup.stopReason,'DECISION');const initial=setup.observation;
 assert.equal(initial.episode,1);assert.equal(initial.map,1);assert.equal(initial.world[2],35);assert.equal(initial.health,100);
 assert.deepEqual([initial.x/65536,initial.y/65536],[0,-3232]);assert.equal(initial.angle,0);assert.equal(floors[initial.world[2]],104);
 const frozenParameters=parameters(setup.model);learner=await C.createGuestLearningViewAsync(setup.model);
 policyController=createDoomPolicy({vocab:learner.vocab,context:16,seed:42,untilPause:true,continuousLearning:true});
 let firstLower=null,returned=false,predictions=0,previous=null,previousAction=null,deaths=0,routeSamples=0;
 const result=await C.runProcessorAsync(setup.model,{kernel,asset,continuous:true,untilPause:true,clockMode:'training',trainingPreviewMs:0,
  budgetMs:remaining(),shouldPause:()=>false,onDecision:async(event,control)=>{remaining();const o=event.observation,sector=o.world[2],floor=floors[sector];
   assert.equal(o.episode,1);assert.equal(o.map,1);assert.ok(Number.isInteger(floor));routeSamples++;
   const row={tic:o.gameTic,sector,floor,xy:[o.x/65536,o.y/65536],health:o.health,angle:o.angle,clearance:[...o.clearance],reference:o.reference};
   progress.latest=row;progress.lastEight.push(row);if(progress.lastEight.length>8)progress.lastEight.shift();
   if(progress.sectors.at(-1)?.sector!==sector){assert.ok(progress.sectors.length<64);progress.sectors.push({sector,floor,tic:o.gameTic});}
   if(o.dead&&(!previous||!previous.dead))deaths++;
   if(previous&&o.gameTic>previous.gameTic&&['b','h'].includes(previousAction)&&Math.hypot(o.x-previous.x,o.y-previous.y)<65536)progress.failedMotion++;
   if(sector===24&&firstLower===null)firstLower=o.gameTic;
   // Allow original gravity to settle after crossing the upper ledge; floor is
   // reported from original map sectors, not claimed as a measured actor-z.
   if(firstLower!==null&&o.gameTic-firstLower>=28&&floor<=0&&[24,41,38].includes(sector)&&!o.dead&&o.health>0){
    returned=true;return {events:policyController.stop('LOWER_ROOM_REACHED'),stop:true};}
   if(policyController.status().decisions>=maxDecisions)return {events:policyController.stop('FINITE_STAIRS_HORIZON'),stop:true};
   const prior=policyController.status().decisions,response=await policyController.decide(event,undefined,{signal:control.signal,
    withPredictor:run=>C.withPrimaryPredictorAsync(learner,predict=>run(async input=>{predictions++;const r=await predict(O.encodeInput(input,learner));
     assert.equal(r.status,'PASS');assert.equal(r.updates,0);return r;}),{budgetMs:Math.min(3000,remaining()),maxPredictions:2,shouldCancel:()=>control.signal.aborted})}),state=policyController.status();
   progress.maxStall=Math.max(progress.maxStall,state.perception?.guidance?.stalledIntervals??0);
   progress.maxRecovery=Math.max(progress.maxRecovery,state.perception?.guidance?.recoveryStep??0);
   previousAction=state.decisions>prior?state.perception?.guidance?.action:null;previous=o;return response;
  }}),state=policyController.status(),visited=new Set(progress.sectors.map(row=>row.sector)),
  descent=visited.has(24)?[36,27,26,25,43,42].some(i=>visited.has(i))?'stairs-or-mixed-route':'direct-legal-player-drop':'not-returned';
 assert.equal(result.status,'PASS');assert.equal(result.stopReason,'DECISION');assert.equal(predictions,2*state.decisions);
 assert.deepEqual(parameters(result.model),frozenParameters);assert.equal(hash(original),manifest.assetSha256);
 const summary={status:beforeImage?'DIAGNOSTIC_ONLY':'PASS',label,returned,noDeaths:deaths===0,deathCount:deaths,
  initial:{sector:35,floor:104,health:initial.health,angle:initial.angle,clearance:initial.clearance},
  final:progress.latest,progress,descent,decisions:state.decisions,predictions,routeSamples,actualGameTics:result.observation.gameTic-initial.gameTic,
  outcomes:state.outcomes,spatialOutcomes:state.spatialOutcomes,wallMs:performance.now()-began,policySha256:hash(policySource),imageSha256:manifest.sha256,
  setup:{kind:'owned-IWAD-spawn-fixture',spawn:[0,-3232,0],patchedWindowBytes:6,changedBytes,geometryAndOtherThingsUnchanged:true,scriptedKeys:'menu Enter only',notAnAIAscentProof:true},
  sourceWadUnchanged:true,primaryWeightsUnchanged:true,readOnlyForwards:true,userStateWrites:0,
  scope:'Original E1M1 geometry/entities/rules; only ownedRAM player1spawn x/y/angle differs. Engine performs original spawn/floor/blockmap placement. Actual production policy/sharedE/B zero-update forwards control all descent; primary inputW/hiddenBias/outputW/outputBias equality is checked, not every causal/factor page independently hashed. No scripted route/observation/actor-RAM patch. Sector floor fromoriginalWAD; actualz notread. Legalplayerdrop classified separatelyfromstairs. NoSGD/wholemap/learnedwin claim.'};
 if(!beforeImage){assert.ok(initial.clearance[2]>=320,'East ray must see beyond cumulative16-unit stairs');assert.ok(returned,'Actual AI must leave upper room for original lower room');
  assert.equal(deaths,0,'The bounded return must stay alive');assert.ok(result.observation.health>0);}
 console.log(JSON.stringify(summary));
}catch(error){console.error(JSON.stringify({status:'FAIL',failure:String(error?.message??error),label,progress,policy:policyController?.status()}));process.exitCode=1;}
finally{clearTimeout(watchdog);if(learner)C.releaseGuestLearningView(learner);}
'''
        source=source.replace('__ASSET__',json.dumps(str(asset))).replace('__MANIFEST__',json.dumps(str(guest_root/'doom.json'))).replace('__IMAGE__',json.dumps(str(guest_root/'doom.bin'))).replace('__POLICY__',json.dumps(str(policy))).replace('__LABEL__',json.dumps(os.environ.get('GG_DOOM_STAIRS_LABEL','after')))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--max-old-space-size=256','--input-type=module'],input=source,cwd=ROOT,
                env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path)),capture_output=True,text=True,encoding='utf-8',timeout=65)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-14000:])
            summary=json.loads(result.stdout)
            self.assertEqual(summary['status'],'DIAGNOSTIC_ONLY' if os.environ.get('GG_DOOM_STAIRS_LABEL')=='before' else 'PASS')
            print('Owned original-geometry stairs return: '+json.dumps(summary,separators=(',',':')),flush=True)
        self.assertFalse(scratch.path.exists())

    @unittest.skipUnless(os.environ.get('GG_DOOM_WORKBENCH_PROBE')=='1',
                         'Explicit bounded real-Doom Workbench/SGD continuity measurement required')
    def test_real_workbench_doom_learning_pipeline_reports_continuity(self):
        from backend.application_paths import STATE_ROOT
        from tests.test_game_engine_cloud_guest_workbench import HARNESS
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not asset.is_file():
            self.skipTest('Installed verified WAD required; no download or user checkpoint access')
        selected=os.environ.get('GG_DOOM_WORKBENCH_SNAPSHOT')
        frozen=Path(selected).read_text(encoding='utf-8') if selected else (GUEST.parent/'RelationCloudGeometricWorkbench.js').read_text(encoding='utf-8')
        self.assertLess(len(frozen.encode()),300*1024)
        harness=HARNESS.replace("let source=await readFile(wbUrl,'utf8');",'let source='+json.dumps(frozen)+';')
        marker="source=source.replace('import * as G from '+JSON.stringify(coreUrl)+';','import * as G from '+JSON.stringify(shimUrl)+';');"
        self.assertIn(marker,harness)
        harness=harness.replace(marker,marker+r'''
 const codecUrl=new URL('./RelationCloudModelCodec.js',wbUrl).href,
  codec='import * as codec from '+JSON.stringify(codecUrl)+';export * from '+JSON.stringify(codecUrl)+';'
   +'export async function packModel(...args){return globalThis.__WBProbe.timed("pack",()=>codec.packModel(...args));}'
   +'export async function unpackModel(...args){return globalThis.__WBProbe.timed("unpack",()=>codec.unpackModel(...args));}';
 source=source.replace('import {packModel,unpackModel} from '+JSON.stringify(codecUrl)+';',
  'import {packModel,unpackModel} from '+JSON.stringify('data:text/javascript;base64,'+Buffer.from(codec).toString('base64'))+';');
''')
        source=harness+r'''
import {createHash} from 'node:crypto';
const began=performance.now(),delay=__DELAY__,completion=__COMPLETION__,stages=[],observations=[],runs=[],scopes=[],frames=[],
 audit=globalThis.__WBProbe={phase:'setup',pause:null,policy:null,firstPending:null,completion,maxDecisions:completion?256:48,completed:null,latest:null,lastEight:[],lastPolicy:null,
  async timed(kind,work){const item={kind,phase:this.phase,start:performance.now()};assert.ok(stages.length<512);stages.push(item);
   try{const result=await work();if(result&&typeof result==='object')for(const key of ['status','updates','metricsComplete','accepted','examples'])
    if(result[key]!==undefined)item[key]=result[key];return result;}finally{item.end=performance.now();item.ms=item.end-item.start;}},
  sync(kind,work){const item={kind,phase:this.phase,start:performance.now()};stages.push(item);try{return work();}finally{item.end=performance.now();item.ms=item.end-item.start;}}},
 watchdog=setTimeout(()=>{console.error(JSON.stringify({status:'FAIL',reason:'Finite60second whole-Workbench probe budget',latest:audit.latest,lastEight:audit.lastEight,policy:audit.lastPolicy,
  runs:runs.map(r=>({stop:r.stop,ms:r.ms})),
  stageCounts:Object.fromEntries([...new Set(stages.map(s=>s.kind))].map(k=>[k,stages.filter(s=>s.kind===k).length])),observations:observations.slice(-4)}));process.exit(1);},59000),
 benchHash=bytes=>createHash('sha256').update(bytes).digest('hex');
function digest(value){const h=createHash('sha256');function add(v){if(ArrayBuffer.isView(v)){h.update(v.constructor.name+':'+v.byteLength+':');h.update(Buffer.from(v.buffer,v.byteOffset,v.byteLength));}
 else if(Array.isArray(v)){h.update('[');for(const item of v)add(item);h.update(']');}else if(v&&typeof v==='object'){h.update('{');for(const key of Object.keys(v).sort()){h.update(JSON.stringify(key));add(v[key]);}h.update('}');}else h.update(JSON.stringify(v)??'undefined');}add(value);return h.digest('hex');}
const quantile=values=>{const x=[...values].sort((a,b)=>a-b);return {samples:x.length,median:x.length?(x[Math.floor((x.length-1)/2)]+x[Math.floor(x.length/2)])/2:null,
 p95:x.length?x[Math.ceil(x.length*.95)-1]:null,max:x.at(-1)??null};};
let h,execution;
try{
 const extra=`
 export async function evaluateAsync(...args){return globalThis.__WBProbe.timed('symbol-evaluate',()=>core.evaluateAsync(...args));}
 export async function scoreCausalKnowledgeAsync(...args){return globalThis.__WBProbe.timed('language-guard',()=>core.scoreCausalKnowledgeAsync(...args));}
 export async function applyGuestLearningUpdateAsync(...args){return globalThis.__WBProbe.timed('merge',()=>core.applyGuestLearningUpdateAsync(...args));}
 export async function createGuestLearningViewAsync(...args){return globalThis.__WBProbe.timed('learner-view',()=>core.createGuestLearningViewAsync(...args));}
 export async function admitModelAsync(...args){return globalThis.__WBProbe.timed('admit',()=>core.admitModelAsync(...args));}
 export async function withPrimaryPredictorAsync(source,callback,opts){const a=globalThis.__WBProbe,start=performance.now();
  try{return await core.withPrimaryPredictorAsync(source,callback,opts);}finally{globalThis.__WBScopes.push(performance.now()-start);}}
 export async function runProcessorAsync(source,opts){const a=globalThis.__WBProbe,record={start:performance.now(),phase:a.phase};globalThis.__WBRuns.push(record);
  try{const result=await core.runProcessorAsync(source,{...opts,onDecision:opts.onDecision?async(event,control)=>{
   const state=a.policy?.(),before=state?.decisions??0,o=event.observation,
    item={at:performance.now(),sequence:o.sequence,tic:o.gameTic,mode:o.execution?.[0],before};globalThis.__WBObservations.push(item);
   a.latest={gameTic:o.gameTic,phase:o.phase,xy:[o.x/65536,o.y/65536],angle:o.angle,health:o.health,ammo:o.ammo,kills:o.kills,
    dead:o.dead,levelComplete:o.levelComplete,world:o.world,reference:o.reference,enemy:o.enemy,target:o.target};
   a.lastEight.push(a.latest);if(a.lastEight.length>8)a.lastEight.shift();
   // Replan-only observations and acknowledged-update readmissions consume
   // callbacks without adding neural decisions. Bound diagnostics separately.
   assert.ok(globalThis.__WBObservations.length<=a.maxDecisions*2+32);
   if(a.completion)assert.ok(before<a.maxDecisions,'Finite256-decision real-Workbench completion horizon');
   if(!a.completion&&before>=48&&o.gameTic>globalThis.__WBLastDecisionTic){a.pause();item.stop='owned-horizon';return {stop:true};}
   const response=await opts.onDecision(event,control);item.end=performance.now();a.lastPolicy=a.policy?.();item.after=a.lastPolicy?.decisions??before;
   if(item.after>before)globalThis.__WBLastDecisionTic=o.gameTic;if(response?.stop)item.stop='policy';
   if(a.completion&&o.levelComplete&&o.phase==='intermission'){
    a.completed={gameTic:o.gameTic,phase:o.phase,episode:o.episode,map:o.map,health:o.health,ammo:o.ammo,kills:o.kills,dead:o.dead,levelComplete:o.levelComplete};
    a.pause();item.stop='actual-level-complete';return {...response,stop:true};
   }return response;
  }:undefined,onFrame:frame=>{globalThis.__WBFrames.push({at:performance.now(),tic:frame.gameTic,sequence:frame.sequence});opts.onFrame?.(frame);}});
   record.stop=result.stopReason;record.receipt=result.receipt;return result;
  }finally{record.end=performance.now();record.ms=record.end-record.start;}}
 `;
 globalThis.__WBScopes=scopes;globalThis.__WBRuns=runs;globalThis.__WBObservations=observations;globalThis.__WBFrames=frames;
 const actualFactory=await controlledFactory(`const a=globalThis.__WBProbe;return a.timed('sgd',async()=>{
  if(${delay}){a.firstPending??=performance.now();await new Promise(r=>setTimeout(r,${delay}));}return await core.trainAsync(...args);});`,undefined,null,extra,null,
  '__policyStatus:()=>doomPolicy?.status(),');
 console.error('WORKBENCH_MODULE_CAPTURED');
 const manifest=JSON.parse(await readFile('./qml/components/engine/guest/doom.json','utf8')),
  image=Uint8Array.from(await readFile('./qml/components/engine/guest/doom.bin')),kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),
  asset=Uint8Array.from(await readFile(__ASSET__));
 assert.equal(benchHash(image),manifest.sha256);assert.equal(benchHash(kernel),manifest.kernelSha256);assert.equal(benchHash(asset),manifest.assetSha256);
 const base=C.createModel(scene(),O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),factor=C.attachFactorizedTensor(base,{rows:8192,columns:64,rank:2}),
  language=(await C.enableCausalLanguageAsync(factor,{width:8,layers:1,heads:2,ffn:8,context:32,factorRank:4})).model,
  shared=(await C.enableSharedFeaturesAsync(language)).model,
  data=O.prepareDataset(O.initSession(),{vocab:shared.vocab,context:16,maxExamples:64}),
  trained=await C.trainAsync(shared,data,{steps:32,learningRate:.1,budgetMs:10000,validationExecution:'sequential'});
 assert.equal(trained.status,'PASS');assert.ok(C.describe(trained.model).sharedNetwork.connected);
 const guest=C.attachGuest(trained.model,image,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,assetBytes:asset.length,assetHash:manifest.assetSha256});
 let activeMs=0,setupFrames=0,firstLevel=null;
 const setup=await C.runProcessorAsync(guest,{kernel,asset,continuous:true,untilPause:true,budgetMs:15000,shouldPause:()=>false,
  guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;setupFrames++;},onDecision:event=>{const o=event.observation;assert.ok(setupFrames<130);
   if(o.phase==='level'){firstLevel??=o.gameTic;return o.gameTic-firstLevel>=7?{stop:true}:{};}return {events:[{key:13,pressed:true},{key:13,pressed:false}]};}});
 assert.equal(setup.stopReason,'DECISION');const frozen=digest(setup.model),packed=await packModel(setup.model,{learningState:O.initSession()}),
  files=new Map([['geometric-checkpoint',await unpackModel(packed.bytes)]]),
  assets={status:'PASS',manifest,image:Buffer.from(image).toString('base64'),kernel:Buffer.from(kernel).toString('base64'),asset:Buffer.from(asset).toString('base64')},
  factory=hooks=>actualFactory({...hooks,storage:(action,payload)=>audit.timed('storage:'+action,()=>hooks.storage(action,payload)),
   observeModel:model=>audit.sync('observe-live',()=>hooks.observeModel(model)),
   restoreScene:(...args)=>audit.sync('restore-scene',()=>hooks.restoreScene(...args)),
   present:(...args)=>audit.sync('present',()=>hooks.present(...args))});
 h=await ready({factory,files,guestAssets:assets});audit.pause=()=>h.wb.api.pause();audit.policy=()=>h.wb.api.__policyStatus();
 h.wb.api.setDoomClockMode('training');const sourceShape={hidden:16,context:16,points:setup.model.scene.geometry.count,sharedConnected:true,
  causal:{width:8,layers:1,heads:2,ffn:8,context:32,factorRank:4},frozenDigest:frozen};
 audit.phase='play';const playStart=performance.now();execution=h.wb.api.toggleDoomAI();const state=await execution,playMs=performance.now()-playStart;
 const decisions=observations.filter(o=>o.after>o.before),gaps=decisions.slice(1).map((o,i)=>({after:decisions[i].after,ms:o.at-decisions[i].at,tics:o.tic-decisions[i].tic})),
  boundaryGaps=gaps.filter(g=>g.after%16===0),ordinaryGaps=gaps.filter(g=>g.after%16!==0),played=stages.filter(s=>s.phase==='play'),
  sgd=played.filter(s=>s.kind==='sgd'),realSgd=sgd.filter(s=>s.status==='PASS'&&s.metricsComplete===true&&s.updates>0),
  grouped=Object.fromEntries([...new Set(played.map(s=>s.kind))].map(kind=>{const rows=played.filter(s=>s.kind===kind);return [kind,{...quantile(rows.map(s=>s.ms)),totalMs:rows.reduce((n,s)=>n+s.ms,0)}];}));
 assert.equal(state.status,'PASS');assert.equal(state.guest.policy.reason,'PAUSED');
 if(completion){assert.ok(audit.completed?.levelComplete&&audit.completed.phase==='intermission','Actual original engine must complete E1M1');
  assert.equal(audit.completed.episode,1);assert.equal(audit.completed.map,1);assert.ok(state.guest.policy.decisions<=256);
  assert.equal(state.guest.policy.outcomes.completed,1,'Production policy must observe and credit the real completion');}
 else assert.equal(state.guest.policy.decisions,48);
 assert.ok(realSgd.length>=2,'At least two actual complete positive-update SGD calls, no stub or bypass');
 assert.ok(played.filter(s=>s.kind==='symbol-evaluate').length>=2,'Real retained-knowledge evaluation must execute');
 assert.equal(state.omni.saveUncertain,false);assert.equal(digest(setup.model),frozen,'Frozen owned starting guest mutated');
 assert.equal(digest(h.wb.api.model()),digest(h.files.get('geometric-checkpoint').model),'Pause must acknowledge exact final CPU/RAM/model');
 assert.equal(digest(h.wb.api.session()),digest(h.files.get('geometric-checkpoint').learningState),'Pause must acknowledge the same bounded replay session');
 const delayProgress=sgd.map(s=>({ms:s.ms,observationsDuring:observations.filter(o=>o.at>s.start&&o.at<s.end).length,
  decisionsDuring:decisions.filter(o=>o.at>s.start&&o.at<s.end).length,ticsDuring:observations.filter(o=>o.at>s.start&&o.at<s.end).map(o=>o.tic)}));
 if(delay===250)assert.ok(delayProgress.some(row=>row.decisionsDuring>=2&&new Set(row.ticsDuring).size>=2),
  'Actual Doom decisions and distinct game tics must progress while real delayed SGD is pending');
 console.log(JSON.stringify({status:'PASS',label:__LABEL__,workbenchSourceSha256:__WB_HASH__,delayMs:delay,sourceShape,setupFrames,
  playMs,totalMs:performance.now()-began,decisions:state.guest.policy.decisions,predictions:state.guest.policy.predictionCalls,
  actualGameTics:observations.at(-1).tic-observations[0].tic,completion:audit.completed,terminalFeedback:completion?state.guest.policy.latest:null,
  fullFrames:frames.length,ordinaryGaps:quantile(ordinaryGaps.map(g=>g.ms)),boundaryGaps,
  scopeMs:quantile(scopes),stages:grouped,runs:runs.map(r=>({ms:r.ms,stop:r.stop,receipt:r.receipt})),
  realSgdCalls:realSgd.length,sgdUpdates:realSgd.reduce((n,s)=>n+s.updates,0),learning:state.guest.learningStats,retained:state.learningTotals.game,
  checkpointCalls:played.filter(s=>s.kind==='storage:model-geometric-checkpoint').length,delayProgress,
  policyOutcomes:state.guest.policy.outcomes,sourceUnchanged:true,finalExactCheckpoint:true,mainActions:0,userCheckpointWrites:0,
  scope:'Actual production Workbench, pinned Doom+installedWAD, scoped primary/shared E/B inference, real SGD/metrics and guards reached by actual results; real codec/ACK through owned RAM storage bridge. No native disk/GPU timings, no full-transformer-forward or learned-win-rate claim.'}));
}catch(error){let state=null;try{state=h?.wb.status();}catch{}
 console.error(JSON.stringify({status:'FAIL',failure:String(error?.message??error),completion,maxDecisions:audit.maxDecisions,
  latest:audit.latest,lastEight:audit.lastEight,policy:audit.lastPolicy,learning:state?.guest?.learningStats,
  runs:runs.map(r=>({ms:r.ms,stop:r.stop,receipt:r.receipt})),
  stages:Object.fromEntries([...new Set(stages.map(s=>s.kind))].map(kind=>{const rows=stages.filter(s=>s.kind===kind);return [kind,{calls:rows.length,totalMs:rows.reduce((n,s)=>n+(s.ms??0),0),
   updates:rows.reduce((n,s)=>n+(s.updates??0),0)}];}))}));process.exitCode=1;
}finally{clearTimeout(watchdog);if(h)h.wb.cancel('OWNED_PROBE_DONE');if(execution)await execution.catch(()=>{});
 for(const name of ['__WBProbe','__WBScopes','__WBRuns','__WBObservations','__WBFrames','__WBLastDecisionTic'])delete globalThis[name];}
'''
        delay=int(os.environ.get('GG_DOOM_WORKBENCH_DELAY_MS','0'))
        self.assertIn(delay,(0,250))
        completion=os.environ.get('GG_DOOM_WORKBENCH_COMPLETE','0')
        self.assertIn(completion,('0','1'))
        self.assertFalse(completion=='1' and delay,'The one completion proof uses undelayed real SGD')
        source=source.replace('__ASSET__',json.dumps(str(asset))).replace('__DELAY__',str(delay)).replace('__COMPLETION__','true' if completion=='1' else 'false').replace('__LABEL__',json.dumps(os.environ.get('GG_DOOM_WORKBENCH_LABEL','current'))).replace('__WB_HASH__',json.dumps(hashlib.sha256(frozen.encode()).hexdigest()))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--max-old-space-size=256','--input-type=module'],input=source,cwd=ROOT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=65)
            scratch.check_budget()
            failure=result.stdout[-1000:]+'\n'+result.stderr[-2000:]
            if result.returncode:
                for line in result.stderr.splitlines():
                    if not line.startswith('{'):
                        continue
                    try:
                        item=json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if item.get('status')=='FAIL':
                        policy=item.get('policy') or {}
                        failure=json.dumps({'failure':item.get('failure',item.get('reason')),'completion':item.get('completion'),
                            'latest':item.get('latest'),'lastEight':item.get('lastEight'),'decisions':policy.get('decisions'),
                            'policyOutcomes':policy.get('outcomes'),'guidance':(policy.get('perception') or {}).get('guidance'),
                            'learning':item.get('learning'),'stages':item.get('stages')},separators=(',',':'))
            self.assertEqual(result.returncode,0,failure)
            summary=json.loads(result.stdout);self.assertEqual(summary['status'],'PASS')
            print('Owned real Workbench Doom continuity: '+json.dumps(summary,separators=(',',':')),flush=True)
        self.assertFalse(scratch.path.exists())

    @unittest.skipUnless(os.environ.get('GG_DOOM_CURRENT_MODEL_PROBE')=='1',
                         'Explicit readonly current-checkpoint AI timing proof required')
    def test_current_checkpoint_ai_fast_turns_keep_actual_weights_and_measure_whole_decisions(self):
        from backend.application_paths import STATE_ROOT
        from backend.platform_files import secure_open
        # CloudStore selects ModelStore beside its relation-clouds root.
        checkpoint=STATE_ROOT/'relation-clouds-models'/'geometric-checkpoint.ggmodel'
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not checkpoint.is_file() or not asset.is_file():
            self.skipTest('Actual saved checkpoint and installed verified WAD required; no synthetic fallback')
        source=r"""
import assert from 'node:assert/strict';import {readFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
import {createDoomPolicy} from './qml/components/engine/RelationCloudDoomPolicy.js';
const canonical=x=>ArrayBuffer.isView(x)?Array.from(x):Array.isArray(x)?x.map(canonical):x&&typeof x==='object'?
 Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x,
 plain=x=>JSON.stringify(canonical(x)),hash=x=>createHash('sha256').update(x).digest('hex'),
 checkpoint=await unpackModel(Uint8Array.from(await readFile(__CHECKPOINT__))),original=checkpoint.model,
 originalHash=hash(plain(original)),manifest=JSON.parse(await readFile('./qml/components/engine/guest/doom.json','utf8')),
 imageBytes=Uint8Array.from(await readFile('./qml/components/engine/guest/doom.bin')),
 kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),asset=Uint8Array.from(await readFile(__ASSET__));
assert.equal(hash(imageBytes),manifest.sha256);assert.equal(hash(asset),manifest.assetSha256);assert.equal(hash(kernel),manifest.kernelSha256);
let compact,sourceLease=null;
if(original.schema===C.GUEST_MODEL_SCHEMA){sourceLease=await C.createGuestLearningViewAsync(original);compact=sourceLease;}
else{const {files,...head}=original;compact=await C.cloneModelAsync(C.migrateModel(head));}
assert.equal(compact.context,16,'Measure the actual production primary context; no substitute fixture');
const fingerprint=m=>{const s=C.inspect(m);return hash(plain({primary:Object.fromEntries(['inputW','hiddenBias','outputW','outputBias']
 .map(name=>[name,s[name]])),tensor:m.tensor,language:m.language,sharedFeatures:m.sharedFeatures,tensorBinding:m.tensorBinding}));},
 learned=fingerprint(compact),info=C.describe(compact),language=compact.language,
 sourceShape={source:'current-saved-checkpoint',hidden:compact.hidden,context:compact.context,points:compact.scene.geometry.count,
  primarySteps:info.steps,sharedConnected:info.sharedNetwork?.connected??false,
  causal:language?{width:language.width,layers:language.layers,heads:language.heads,ffn:language.ffn,context:language.context,
   factorRank:language.factorRank??null,steps:language.steps,knowledgeDomains:Object.keys(language.knowledgeAnchors??{}).length}:null,
  knowledgeDomains:O.CAUSAL_KNOWLEDGE_DOMAINS.length},
 guest=C.attachGuest(compact,imageBytes,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,
  assetBytes:asset.length,assetHash:manifest.assetSha256});
if(sourceLease){C.releaseGuestLearningView(sourceLease);sourceLease=null;}
assert.equal(fingerprint(guest),learned);
let activeMs=0,setupFrames=0,firstLevel=null;
const setup=await C.runProcessorAsync(guest,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,budgetMs:15000,
 guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;setupFrames++;},onDecision:event=>{
  const o=event.observation;assert.ok(setupFrames<130,'Finite scripted menu/wipe setup only');
  if(o.phase==='level'){if(firstLevel===null)firstLevel=o.gameTic;return o.gameTic-firstLevel>=7?{stop:true}:{};}
  return {events:[{key:13,pressed:true},{key:13,pressed:false}]};}});
assert.equal(setup.stopReason,'DECISION');assert.equal(fingerprint(setup.model),learned);
const view=await C.createGuestLearningViewAsync(setup.model),viewHash=hash(plain(view)),sourceRamHash=hash(plain(setup.model.memory)),
 policy=createDoomPolicy({vocab:view.vocab,context:16,seed:compact.seed,untilPause:true}),
 intervals=[],inferenceTurns=[],forwardTurns=[],scopedTurns=[],scopeOverheads=[],policyOverheads=[];
let predictions=0,lastCompleted=null,firstTic=null,markers=0,fullFrames=0;
try{
 const began=performance.now(),result=await C.runProcessorAsync(setup.model,{kernel,asset,continuous:true,untilPause:true,
  shouldPause:()=>false,budgetMs:60000,clockMode:'training',trainingPreviewMs:0,onFrame:()=>{fullFrames++;},onDecision:async(event,context)=>{
   if(firstTic===null)firstTic=event.observation.gameTic;if(event.observation.execution[2]===1)markers++;
   let forwardMs=0,scopedMs=0;
   const before=policy.status().decisions,started=performance.now(),response=await policy.decide(event,undefined,{signal:context.signal,
    withPredictor:async run=>{const scopeBegan=performance.now();try{
      return await C.withPrimaryPredictorAsync(view,predict=>run(async values=>{predictions++;const result=await predict(values);
       assert.ok(Number.isFinite(result.cpuMs)&&result.cpuMs>=0);forwardMs+=result.cpuMs;return result;}),
       {budgetMs:3000,maxPredictions:2,shouldCancel:()=>context.signal.aborted});
     }finally{scopedMs+=performance.now()-scopeBegan;}}});
   const state=policy.status();assert.ok(state.enabled,'Production policy/ownership/budget guards remain active');
   if(state.decisions>before){const at=performance.now(),turnMs=at-started;inferenceTurns.push(turnMs);
    forwardTurns.push(forwardMs);scopedTurns.push(scopedMs);scopeOverheads.push(scopedMs-forwardMs);policyOverheads.push(turnMs-scopedMs);
    if(lastCompleted!==null)intervals.push(at-lastCompleted);lastCompleted=at;}
   if(state.decisions>=16)return {...response,stop:true};return response;
  }}),totalMs=performance.now()-began,state=policy.status();
 assert.equal(result.status,'PASS');assert.equal(result.stopReason,'DECISION');assert.equal(state.decisions,16);
 assert.equal(predictions,32);assert.equal(intervals.length,15);assert.ok(result.observation.gameTic>firstTic);
 assert.equal(fingerprint(result.model),learned);assert.equal(hash(plain(view)),viewHash);
 const finalInfo=C.describe(result.model);for(const key of ['hidden','vocabulary','steps','seed','rng'])assert.equal(finalInfo[key],info[key]);
 assert.equal(hash(plain(setup.model.memory)),sourceRamHash);assert.equal(hash(plain(original)),originalHash);
 const quantiles=values=>{const ordered=[...values].sort((a,b)=>a-b),mid=Math.floor(ordered.length/2);
  return {samples:ordered.length,median:ordered.length%2?ordered[mid]:(ordered[mid-1]+ordered[mid])/2,
   p95:ordered[Math.ceil(ordered.length*.95)-1],min:ordered[0],max:ordered.at(-1)};};
 console.log(JSON.stringify({status:'PASS',sourceShape,checkpointBytes:__CHECKPOINT_BYTES__,setupFrames,
  decisions:state.decisions,predictions,actualGameTics:result.observation.gameTic-firstTic,
  wholeDecisionIntervalMs:quantiles(intervals),inferenceTurnMs:quantiles(inferenceTurns),
  returnedForwardSumMs:quantiles(forwardTurns),scopedPredictorMs:quantiles(scopedTurns),
  scopedClonePrepareAndCleanupMs:quantiles(scopeOverheads),policyOutsidePredictorMs:quantiles(policyOverheads),
  productionPolicyDecisionMs:state.decisionMs,totalMs,fullFrames,markers,receipt:result.receipt,
  policyOutcomes:state.outcomes,spatialOutcomes:state.spatialOutcomes,pendingReplayExamples:state.pendingRows,
  modelChoices:state.modelChoices,explorations:state.explorations,
  sourceUnchanged:true,weightsUnchanged:true,sgdPerformed:false,
  scope:'One stable read of the actual saved checkpoint; private compact learner and fresh V4 VM preserve the same weights/knowledge domains.16 production primary-policy turns with2 real scoped forwards each use the connected shared E/B feature bank. The causal stack is preserved/admitted; its complete transformer blocks are not executed or timed here. Whole intervals include primary/shared-E/B inference+engine; total includes admission/export. No SGD/quality/win claim, no Main/user checkpoint write, no fixture fallback.'}));
}finally{policy.stop('PROBE_COMPLETE');C.releaseGuestLearningView(view);}
""".replace('__ASSET__',json.dumps(str(asset)))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            # One readonly handle captures a coherent immutable saved version,
            # even if Main atomically replaces its pathname after this open.
            fd=secure_open(checkpoint,os.O_RDONLY)
            with os.fdopen(fd,'rb') as stream:
                before=os.fstat(stream.fileno())
                self.assertTrue(stat.S_ISREG(before.st_mode))
                self.assertLessEqual(before.st_size,64*1024**2)
                raw=stream.read(before.st_size+1);after=os.fstat(stream.fileno())
                identity=lambda value:(value.st_dev,value.st_ino,value.st_size,value.st_mtime_ns)
                self.assertEqual(identity(before),identity(after),'Opened checkpoint changed while being captured')
                self.assertEqual(len(raw),before.st_size)
            staged=scratch.path/'actual-checkpoint.ggmodel';staged.write_bytes(raw);del raw
            source=source.replace('__CHECKPOINT__',json.dumps(str(staged))).replace('__CHECKPOINT_BYTES__',str(before.st_size))
            result=subprocess.run([NODE,'--max-old-space-size=512','--input-type=module'],input=source,cwd=ROOT,
                env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path)),capture_output=True,text=True,encoding='utf-8',timeout=90)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stdout[-3000:]+'\n'+result.stderr[-7000:])
            summary=json.loads(result.stdout);self.assertEqual(summary['status'],'PASS')
            print('Owned actual-checkpoint AI fast-turn proof: '+json.dumps(summary,separators=(',',':')),flush=True)
        self.assertFalse(scratch.path.exists())

    @unittest.skipUnless(os.environ.get('GG_DOOM_OBJECTIVE_PROBE')=='1',
                         'Explicit finite autonomous real-E1M1 completion proof required')
    def test_autonomous_goal_policy_completes_real_e1m1_deterministically_from_frozen_shared_head(self):
        self._run_autonomous_goal_probe()

    @unittest.skipUnless(os.environ.get('GG_DOOM_NAV_DIAGNOSTIC_PROBE')=='1',
                         'Explicit temporary-image navigation diagnostic required; never a completion proof')
    def test_diagnostic_goal_route_stops_on_first_real_sector56_null_reference(self):
        self._run_autonomous_goal_probe(diagnostic=True)

    @unittest.skipUnless(os.environ.get('GG_DOOM_FLOW_DIAGNOSTIC_PROBE')=='1',
                         'Explicit bounded first-degradation diagnostic required; never a completion proof')
    def test_diagnostic_first_actor_aware_flow_degradation_from_original_e1m1_start(self):
        self._run_autonomous_goal_probe(flow_diagnostic=True)

    @unittest.skipUnless(os.environ.get('GG_DOOM_DOOR_MECHANISM_PROBE')=='1',
                         'Explicit original-engine manual-door mechanism diagnostic required')
    def test_diagnostic_manual_door_use_retriggers_contrast_same_native_snapshot(self):
        self._run_autonomous_goal_probe(door_mechanism=True)

    def _run_autonomous_goal_probe(self, *, diagnostic=False, flow_diagnostic=False, door_mechanism=False):
        from backend.application_paths import STATE_ROOT
        from tests.test_game_engine_cloud_guest import HARNESS
        self.assertLessEqual(sum((diagnostic,flow_diagnostic,door_mechanism)),1)
        guest_root=GUEST
        if diagnostic:
            guest_root=Path(os.environ.get('GG_DOOM_OBJECTIVE_GUEST_ROOT','')).resolve()
            self.assertTrue(os.environ.get('GG_DOOM_OBJECTIVE_GUEST_ROOT') and guest_root.is_absolute()
                            and guest_root.is_relative_to(Path(tempfile.gettempdir()).resolve()),
                            'Diagnostic guest must be inside the caller-owned temporary root')
            self.assertTrue((guest_root/'doom.json').is_file() and (guest_root/'doom.bin').is_file())
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not asset.is_file():
            self.skipTest('Already installed verified WAD required; no asset download')
        source=HARNESS+r"""
import {readFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {createDoomPolicy} from './qml/components/engine/RelationCloudDoomPolicy.js';
const began=performance.now(),flowDiagnostic=__FLOW_DIAGNOSTIC__,doorMechanism=__DOOR_MECHANISM__,
 boundedDiagnostic=flowDiagnostic||doorMechanism,wallLimitMs=boundedDiagnostic?60000:180000,
 maxGameTics=8192,maxDecisions=1171,flowDecisionLimit=150,shape=__SHAPE__,diagnostic=__DIAGNOSTIC__,continuousLearning=__CONTINUOUS__;
let lastEight=[],view=null,activeProgress=null,routeVisits=null;
const failureDiagnostic=error=>({status:'FAIL',failure:String(error?.message??error),progress:activeProgress,
 repeatedVisits:routeVisits?[...routeVisits.entries()].filter(([,count])=>count.entries>1).sort((a,b)=>b[1].entries-a[1].entries).slice(0,16):[],lastEight}),
 watchdog=setTimeout(()=>{console.error(JSON.stringify(failureDiagnostic('Whole autonomous run reached its'+wallLimitMs/1000+'second envelope')));process.exit(1);},wallLimitMs-1000),
 remaining=()=>{const left=wallLimitMs-1000-(performance.now()-began);assert.ok(left>0,'Finite whole-run wall budget, reserving final diagnostics');return Math.max(1,Math.floor(left));};
// Hash typed buffers directly. No full guest JSON, RAM copy, frame history or
// retained checkpoint is needed to prove that the frozen source is unchanged.
function digest(value){
 const hash=createHash('sha256');
 function add(part){
  if(ArrayBuffer.isView(part)){hash.update(part.constructor.name+':'+part.byteLength+':');hash.update(Buffer.from(part.buffer,part.byteOffset,part.byteLength));}
  else if(Array.isArray(part)){hash.update('[');for(const item of part)add(item);hash.update(']');}
  else if(part&&typeof part==='object'){hash.update('{');for(const key of Object.keys(part).sort()){hash.update(JSON.stringify(key)+':');add(part[key]);}hash.update('}');}
  else hash.update(JSON.stringify(part)??'undefined');
 }add(value);return hash.digest('hex');
}
const learnedDigest=model=>digest({parameters:parameters(model),tensor:model.tensor,language:model.language,sharedFeatures:model.sharedFeatures}),
 gameplay=o=>Object.fromEntries(['gameTic','episode','map','phase','health','ammo','kills','dead','levelComplete','x','y','angle'].map(key=>[key,o[key]])),
 allowedKeys=new Set([0xad,0xaf,0xac,0xae,0x9d,32,13]);
try{
 const manifest=JSON.parse(await readFile(__GUEST_MANIFEST__,'utf8')),
  imageBytes=Uint8Array.from(await readFile(__GUEST_IMAGE__)),
  kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),
  asset=Uint8Array.from(await readFile(__ASSET__)),hash=bytes=>createHash('sha256').update(bytes).digest('hex');
 assert.equal(hash(imageBytes),manifest.sha256);assert.equal(hash(asset),manifest.assetSha256);assert.equal(hash(kernel),manifest.kernelSha256);
 const scene=S.captureScene(G.createGeometry(cloud({clouds:shape.clouds,pointsPerCloud:shape.pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true}),.2),
  primary=C.createModel(scene,O.OMNI_VOCAB,{hidden:shape.hidden,context:shape.context,seed:42}),
  factor=C.attachFactorizedTensor(primary,{rows:8192,columns:64,rank:2}),
  language=(await C.enableCausalLanguageAsync(factor,{width:8,layers:1,heads:2,ffn:8,context:32,factorRank:4})).model,
  shared=(await C.enableSharedFeaturesAsync(language)).model,
  data=O.prepareDataset(O.initSession(),{vocab:shared.vocab,context:16,maxExamples:64}),
  trained=await C.trainAsync(shared,data,{steps:32,learningRate:.1,budgetMs:Math.min(15000,remaining()),validationExecution:'sequential'});
 assert.equal(trained.status,'PASS');assert.ok(C.describe(trained.model).sharedNetwork.connected,'The actual primary forwards must use connected shared E/B features');
 const guest=C.attachGuest(trained.model,imageBytes,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,
  assetBytes:asset.length,assetHash:manifest.assetSha256});let activeMs=0,setupFrames=0,firstLevelTic=null;
 // Only the menu is scripted. No coordinates, route actions, cheat text or
 // game-state writes are supplied after the original engine spawns E1M1.
 const setup=await C.runProcessorAsync(guest,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>{remaining();return false;},
  budgetMs:Math.min(15000,remaining()),guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;setupFrames++;},onDecision:event=>{
   const o=event.observation;assert.ok(setupFrames<130,'Finite original-engine menu/wipe setup');
   if(o.phase==='level'){if(firstLevelTic===null)firstLevelTic=o.gameTic;return o.gameTic-firstLevelTic>=7?{stop:true}:{};}
   return {events:[{key:13,pressed:true},{key:13,pressed:false}]};
  }});
 assert.equal(setup.status,'PASS');assert.equal(setup.stopReason,'DECISION');assert.equal(setup.observation.phase,'level');
 assert.equal(setup.observation.episode,1);assert.equal(setup.observation.map,1);assert.equal(setup.observation.levelComplete,false);
 assert.equal(setup.model.hidden,16);assert.equal(setup.model.context,16);
 const frozenSource=digest(setup.model),learned=learnedDigest(setup.model),records=[];let diagnosticSummary=null;
 view=await C.createGuestLearningViewAsync(setup.model);const frozenView=digest(view);
 for(let arm=0;arm<(diagnostic||boundedDiagnostic?1:2);arm++){
  lastEight=[];remaining();const started=performance.now(),initialTic=setup.observation.gameTic,
   policy=createDoomPolicy({vocab:view.vocab,context:16,seed:42,now:()=>0,untilPause:true,goalDirected:true,continuousLearning}),
   trace=createHash('sha256'),raw={kills:0,damage:0,readyAmmoDecrease:0,deaths:0,completed:0,pathUnits:0};
  let predictions=0,scopes=0,decisions=0,replayDrains=0,discardedReplayRows=0,fullFrames=0,markers=0,completed=false,previous=setup.observation,lastRoute=null,
   diagnosticStopped=false,lastReference=null,terminalFeedback=null,flowStop=null,flowPriorWaypoint=null,flowLastSignature=null,
   appliedAction=null,appliedFocus=null;
  const flowTrace={firstEight:[],transitions:[],transitionsOmitted:0,lastSixteen:[],terminal:null},
   captureFlow=(o,state,interval,{applied=true,decisionAttempted=true}={})=>{
    const guidance=state.perception?.guidance??null,id=o.reference?.[3]??null,
     row={decision:state.decisions,tic:o.gameTic-initialTic,phase:o.phase,xy:[o.x/65536,o.y/65536],angle:o.angle,
      sector:o.world?.[2],world:o.world?[...o.world]:null,reference:o.reference?[...o.reference]:null,
      referenceIdHex:id===null?null:'0x'+id.toString(16),health:o.health,ammo:o.ammo,kills:o.kills,dead:o.dead,
      enemy:o.enemy?[...o.enemy]:null,target:o.target?[...o.target]:null,clearance:[...o.clearance],interval,
      focus:state.perception?.focus??null,availableFocuses:state.perception?.availableFocuses??null,
      action:guidance?.action??null,allowedActions:guidance?.allowedActions??null,guidance,applied,decisionAttempted},
     signature=JSON.stringify([row.sector,row.reference?.[3],row.reference?.[5],row.focus,row.action,row.allowedActions,
      guidance?.reason,guidance?.recoveryStep,guidance?.stalledIntervals,!!row.enemy]);
    if(flowTrace.firstEight.length<8)flowTrace.firstEight.push(row);
    if(signature!==flowLastSignature){if(flowTrace.transitions.length<64)flowTrace.transitions.push(row);else flowTrace.transitionsOmitted++;flowLastSignature=signature;}
    flowTrace.lastSixteen.push(row);if(flowTrace.lastSixteen.length>16)flowTrace.lastSixteen.shift();return row;
   };
  const executedRows=[],rowSignature=row=>JSON.stringify([row.input,row.target]);
  routeVisits=new Map();activeProgress={arm,raw,routeChanges:[],routeChangesOmitted:0,untrackedVisitIntervals:0,latest:null,policy:null};
  if(boundedDiagnostic)activeProgress.flow=flowTrace;
  let result=await C.runProcessorAsync(setup.model,{kernel,asset,continuous:true,untilPause:true,clockMode:'training',trainingPreviewMs:0,
   budgetMs:remaining(),shouldPause:()=>{remaining();return false;},guestNow:()=>{throw Error('Autonomous fast play must not sample a wall clock');},
   onFrame:()=>{fullFrames++;},onDecision:async(event,context)=>{
    remaining();const o=event.observation;
    const interval={gameTics:o.gameTic-previous.gameTic,dx:(o.x-previous.x)/65536,dy:(o.y-previous.y)/65536,
     displacement:Math.hypot(o.x-previous.x,o.y-previous.y)/65536,healthLoss:Math.max(0,previous.health-o.health),
     ammoDecrease:previous.ammo>=0&&o.ammo>=0?Math.max(0,previous.ammo-o.ammo):0,kills:Math.max(0,o.kills-previous.kills),
     previousAction:appliedAction,previousFocus:appliedFocus};
    assert.equal(o.schema,'gg.guest-doom.observation.v4');assert.equal(event.frame.sequence,o.sequence);assert.equal(event.frame.gameTic,o.gameTic);
    if(o.execution[2]===1){markers++;assert.equal(event.frame.width,1);assert.equal(event.frame.height,1);}
    activeProgress.latest={tic:o.gameTic-initialTic,phase:o.phase,xy:[o.x/65536,o.y/65536],health:o.health,ammo:o.ammo,kills:o.kills,
     dead:o.dead,reference:o.reference?[...o.reference]:null,enemy:o.enemy?[...o.enemy]:null,target:o.target?[...o.target]:null,sector:o.world?.[2]};
    assert.equal(o.episode,1);assert.equal(o.map,1);assert.ok(o.gameTic-initialTic<=maxGameTics,'Finite8192actual-game-tic arm budget');
    if(previous.phase==='level'&&o.episode===previous.episode&&o.map===previous.map){
     raw.kills+=Math.max(0,o.kills-previous.kills);raw.damage+=Math.max(0,previous.health-o.health);
     if(previous.ammo>=0&&o.ammo>=0)raw.readyAmmoDecrease+=Math.max(0,previous.ammo-o.ammo);
     raw.deaths+=Number(o.dead&&!previous.dead);raw.completed+=Number(o.levelComplete&&!previous.levelComplete);
     if(o.phase==='level')raw.pathUnits+=Math.hypot(o.x-previous.x,o.y-previous.y)/65536;
    }previous=o;
    if(o.reference)lastReference=[...o.reference];
    if(boundedDiagnostic&&(o.dead||decisions>=flowDecisionLimit)){
     flowStop=o.dead?'FIRST_ACTUAL_DEATH':'FINITE150_NEURAL_DECISIONS';
     flowTrace.terminal=captureFlow(o,policy.status(),interval,{applied:false,decisionAttempted:false});
     return {events:policy.stop(flowStop),stop:true};
    }
    if(diagnostic&&o.phase==='level'&&o.world[2]===56&&o.reference===null){
     diagnosticStopped=true;return {events:policy.stop('NAV_DIAGNOSTIC_FIRST_NULL'),stop:true};
    }
    if(!o.levelComplete)assert.ok(decisions<maxDecisions,'Finite1171autonomous-decision arm budget');
    const beforeDecisions=decisions,beforePredictions=predictions,actualInputs=[];
    const response=await policy.decide(event,undefined,{signal:context.signal,withPredictor:run=>{
     scopes++;return C.withPrimaryPredictorAsync(view,predict=>run(async input=>{
      actualInputs.push([...input]);predictions++;const result=await predict(O.encodeInput(input,view));
      assert.equal(result.status,'PASS');assert.equal(result.executedTransitions,3);assert.equal(result.updates,0);return result;
     }),{budgetMs:Math.min(3000,remaining()),maxPredictions:2,shouldCancel:()=>context.signal.aborted});
    }}),state=policy.status(),guidance=state.perception?.guidance;
    const events=response?.events??[];for(const entry of events)assert.ok(allowedKeys.has(entry.key)&&typeof entry.pressed==='boolean','Only production movement/fire/use/restart keys may enter real Doom');
    activeProgress.policy={decisions:state.decisions,predictionCalls:state.predictionCalls,guidedChoices:state.guidedChoices,modelChoices:state.modelChoices,
     explorations:state.explorations,outcomes:state.outcomes,spatialOutcomes:state.spatialOutcomes,shapedReward:state.score,replayDrains,discardedReplayRows,guidance};
    if(state.decisions>decisions){
     decisions=state.decisions;assert.equal(predictions,2*decisions);assert.equal(scopes,decisions);
     assert.ok(decisions<=maxDecisions,'Finite1171autonomous-decision arm budget');
     if(!o.dead&&!o.levelComplete)assert.equal(guidance?.source,'programmed-goal-guidance','The proof must identify its production programmed goal guidance');
     if(!o.levelComplete){
     assert.equal(actualInputs.length,2);assert.equal(typeof state.perception?.focus,'string');assert.equal(typeof guidance?.action,'string');
     executedRows.push({input:actualInputs[0],target:state.perception.focus},{input:actualInputs[1],target:guidance.action});
     while(executedRows.length>6)executedRows.shift();
     const route=[o.world?.[2]??-1,o.reference?.[3]??0,o.reference?.[5]??0].join(':');
     if(routeVisits.has(route)){const count=routeVisits.get(route);count.intervals++;count.entries+=Number(route!==lastRoute);}
     else if(routeVisits.size<128)routeVisits.set(route,{intervals:1,entries:1});else activeProgress.untrackedVisitIntervals++;
     if(route!==lastRoute){
      if(activeProgress.routeChanges.length<64)activeProgress.routeChanges.push({tic:o.gameTic-initialTic,sector:o.world?.[2],xy:[o.x/65536,o.y/65536],angle:o.angle,reference:o.reference?[...o.reference]:null,
       health:o.health,ammo:o.ammo,kills:o.kills,enemy:o.enemy?[...o.enemy]:null,reason:guidance?.reason??null});
      else activeProgress.routeChangesOmitted++;lastRoute=route;
     }
     lastEight.push({tic:o.gameTic-initialTic,phase:o.phase,xy:[o.x/65536,o.y/65536],reference:o.reference?[...o.reference]:null,clearance:[...o.clearance],
      sector:o.world?.[2],keys:o.world?.[6],health:o.health,ammo:o.ammo,enemy:o.enemy?[...o.enemy]:null,target:o.target?[...o.target]:null,
      reason:guidance?.reason??null,action:guidance?.action??null,guidance});if(lastEight.length>8)lastEight.shift();
     }
     if(boundedDiagnostic&&!o.levelComplete){
      const waypoint=JSON.stringify([o.reference?.[3]??null,o.reference?.[4]??null,o.reference?.[5]??null,state.perception?.focus??null]),
       row=captureFlow(o,state,interval);
      if(doorMechanism&&o.reference?.[0]===1&&o.reference[3]===341&&guidance?.action==='g'){
       flowStop='FIRST_SELECTED_MANUAL341_USE_BEFORE_KEYDOWN';row.applied=false;flowTrace.terminal=row;
       return {events:[...events.filter(entry=>!entry.pressed),...policy.stop(flowStop)],stop:true};
      }
      if(flowDiagnostic&&guidance?.recoveryStep>0&&guidance?.stalledIntervals>=3&&waypoint===flowPriorWaypoint){
       flowStop='FIRST_SUSTAINED_WAYPOINT_RECOVERY';row.applied=false;flowTrace.terminal=row;
       return {events:[...events.filter(entry=>!entry.pressed),...policy.stop(flowStop)],stop:true};
      }
      flowPriorWaypoint=waypoint;appliedAction=guidance?.action??null;appliedFocus=state.perception?.focus??null;
     }
    }
    if(o.levelComplete){
     // Observe the actual terminal outcome through production before stopping.
     // Predicted terminal keypresses are discarded and never earn credit.
     assert.equal(state.outcomes.completed,1,'Production policy must observe the actual completion exactly once');
     assert.ok(state.latest?.levelComplete&&state.latest.reward>0,'Actual completion must produce positive measured feedback');
     const decisionDelta=decisions-beforeDecisions,predictionDelta=predictions-beforePredictions;
     const observedBoundary=decisionDelta===0&&state.enabled&&!state.reason
      &&(response?.stop===true||continuousLearning&&response?.stop===false&&events.every(entry=>!entry.pressed));
     assert.ok(decisionDelta===1||observedBoundary,'A terminal event predicts twice or observes an actual replay/replan boundary');
     assert.equal(predictionDelta,2*decisionDelta);
     const executed=new Set(executedRows.map(rowSignature)),rows=policy.takeReplay(),
      credited=rows.filter(row=>row.input[1]==='a'&&row.input[2]==='l'&&row.score>0&&executed.has(rowSignature(row)));
     assert.ok(credited.length>0,'Positive terminal replay must name a previously executed level action, never an unapplied terminal prediction');
     terminalFeedback={completed:state.outcomes.completed,reward:state.latest.reward,replayRows:rows.length,
      executedActionRows:credited.length,predictions:predictionDelta,decisions:decisionDelta};completed=true;
     lastEight.push({tic:o.gameTic-initialTic,phase:o.phase,xy:[o.x/65536,o.y/65536],health:o.health,reason:'actual-engine-level-complete',terminalFeedback});
     if(lastEight.length>8)lastEight.shift();
     const releasing=[...events.filter(entry=>!entry.pressed),...policy.stop('LEVEL_COMPLETE')],
      releases=[...new Map(releasing.map(entry=>[entry.key,entry])).values()];
     trace.update(JSON.stringify(['complete',o.gameTic-initialTic,terminalFeedback,releases]));return {events:releases,stop:true};
    }
    if(response)trace.update(JSON.stringify([o.gameTic-initialTic,decisions,state.perception?.focus,guidance??null,events]));
    if(boundedDiagnostic&&state.decisions===beforeDecisions&&events.length&&events.every(entry=>!entry.pressed)){
     appliedAction=null;appliedFocus=null;
    }
    if(response?.stop&&state.enabled&&!state.reason){
     // Keep the same frozen learner/lease. This motion proof drains only
     // actual outcome-selected replay; it performs no SGD or model merge.
     const rows=policy.takeReplay();discardedReplayRows+=rows.length;replayDrains++;
     assert.ok(events.every(entry=>!entry.pressed),'A replay boundary releases every pending action');
     const extra=policy.suspend();trace.update(JSON.stringify(['replay-release',extra]));return {events:[...events,...extra],stop:false};
    }
    return response;
   }});
  const state=policy.status();assert.equal(result.status,'PASS');assert.equal(result.stopReason,'DECISION');
  if(doorMechanism){
   assert.equal(flowStop,'FIRST_SELECTED_MANUAL341_USE_BEFORE_KEYDOWN','The scripted contrast must start before the first actual selected USE at manual341');
   const snapshot=result.model,snapshotHash=digest(snapshot),mechanisms=[];
   for(const [label,pulses] of [['one-use-then-quiet',[0]],['observed-retrigger-pattern',[0,14,35,56,70,84]]]){
    const samples=[],used=new Set(),released=new Set();let firstTic=null,firstPose=null,finalElapsed=null;
    const armResult=await C.runProcessorAsync(snapshot,{kernel,asset,continuous:true,untilPause:true,clockMode:'training',trainingPreviewMs:0,
     budgetMs:remaining(),shouldPause:()=>{remaining();return false;},onDecision:event=>{
      remaining();const o=event.observation;assert.equal(o.phase,'level');assert.equal(o.map,1);assert.equal(o.episode,1);
      firstTic??=o.gameTic;firstPose??=gameplay(o);const elapsed=o.gameTic-firstTic;
      assert.equal(o.angle,firstPose.angle,'The mechanism contrast never turns');assert.ok(elapsed<=98,'Exact98-tic mechanism horizon');
      if(samples.at(-1)?.elapsed===elapsed)return {};
      assert.ok(samples.length<20,'Bounded mechanism observations');assert.equal(elapsed%7,0,'Exact seven-tic fast cadence');
      const events=[];
      for(const tick of pulses)if(elapsed===tick&&!used.has(tick)){used.add(tick);events.push({key:32,pressed:true});}
      for(const tick of pulses)if(elapsed===tick+7&&!released.has(tick)){released.add(tick);events.push({key:32,pressed:false});}
      const row={elapsed,gameTic:o.gameTic,xy:[o.x/65536,o.y/65536],angle:o.angle,health:o.health,dead:o.dead,
       world:[...o.world],reference:o.reference?[...o.reference]:null,target:o.target?[...o.target]:null,clearance:[...o.clearance],events};
      samples.push(row);
      if(elapsed===98){finalElapsed=elapsed;return {events:[{key:32,pressed:false}],stop:true};}
      return {events};
     }});
    assert.equal(armResult.status,'PASS');assert.equal(armResult.stopReason,'DECISION');assert.equal(finalElapsed,98);
    assert.deepEqual([...used],pulses);assert.deepEqual([...released],pulses);
    assert.equal(learnedDigest(armResult.model),learned);assert.equal(digest(snapshot),snapshotHash);
    const beyondDoor=samples.find(row=>row.clearance[2]>=64),navigable=samples.find(row=>row.clearance[2]>=64&&row.reference?.[0]===6);
    mechanisms.push({label,pulses,releaseAfterTics:7,firstPose,actualGameTics:98,samples,
     firstForwardRayBeyondDoor:beyondDoor?.elapsed??null,firstNavigableReferenceBeyondDoor:navigable?.elapsed??null,
     retiredInstructions:armResult.retiredInstructions,learnedWeightsUnchanged:true});
   }
   assert.deepEqual(mechanisms[0].firstPose,mechanisms[1].firstPose,'Both mechanism arms begin from identical native pose, velocity source and clock state');
   assert.equal(digest(setup.model),frozenSource);assert.equal(digest(view),frozenView);assert.equal(digest(snapshot),snapshotHash);
   diagnosticSummary={status:'DIAGNOSTIC_ONLY',successfulCollection:true,completionProof:false,
    selectedDoor:341,preIntervention:flowTrace.terminal,policyDecisions:decisions,policyPredictions:predictions,
    limits:{wallMs:wallLimitMs,gameTicsPerMechanismArm:98},mechanisms,
    singleUseNavigable:mechanisms[0].firstNavigableReferenceBeyondDoor!==null,
    retriggerNavigable:mechanisms[1].firstNavigableReferenceBeyondDoor!==null,
    sourceUnchanged:true,learnedWeightsUnchanged:true,noCheckpointWrite:true,
    scope:'Scripted native mechanism contrast, not autonomous or learned game-quality success. Original-start production policy reaches its first selected manual341 USE; that predicted keydown is discarded before canonical snapshot. Identical native pose/momentum/weights feed one-use/quiet versus observed14/21-tic SPACE retriggers, with no movement/turn/NN/SGD after fork. Existing height-aware forward rays and navigation reference expose passage opening; native ceiling values are not directly read. No fixture, threshold, controller, Main or user-state writes.'};
   result=null;break;
  }
  if(flowDiagnostic){
   assert.ok(flowStop||completed,'The bounded diagnostic must stop at a measured event or its explicit decision bound');
   flowStop??='ACTUAL_LEVEL_COMPLETE_BEFORE_DIAGNOSTIC_BOUND';
   assert.equal(digest(setup.model),frozenSource);assert.equal(digest(view),frozenView);assert.equal(learnedDigest(result.model),learned);
   diagnosticSummary={status:'DIAGNOSTIC_ONLY',successfulCollection:true,completionProof:false,stopReason:flowStop,
    limits:{wallMs:wallLimitMs,decisions:flowDecisionLimit,gameTics:maxGameTics},terminal:gameplay(result.observation),
    decisions,predictions,scopes,actualGameTics:result.observation.gameTic-initialTic,rawOutcomes:raw,
    policyOutcomes:state.outcomes,spatialOutcomes:state.spatialOutcomes,flowTrace,
    routeChanges:activeProgress.routeChanges,repeatedVisits:failureDiagnostic('').repeatedVisits,
    console:result.console.slice(-4096),wallMs:performance.now()-started,retiredInstructions:result.retiredInstructions,fullFrames,markers,
    sourceUnchanged:true,learnedWeightsUnchanged:true,noCheckpointWrite:true,
    scope:'Successful bounded diagnostic collection, not game-quality or completion success. Same original E1M1 spawn/menu-only setup, frozen primary16/context16 connected E/B head and production policy. One arm stops at first actual death, first same-waypoint recovery with at least3stalled intervals, or150actual neural decisions. Observation deltas belong to the previous applied action; a final predicted action is discarded if recovery ends the diagnostic. No late keydown, SGD, fixture/threshold/controller change, Main or user-state write.'};
   result=null;break;
  }
  if(diagnostic){
   assert.ok(diagnosticStopped,'Diagnostic must stop at the first actual sector56/null-reference event');
   let lastGoalPosition=null;
   if(lastReference&&[3,4,5].includes(lastReference[4])){
    const pointer=lastReference[5];assert.ok(Number.isInteger(pointer)&&pointer>=manifest.loadAddress&&pointer+24<=manifest.ramBytes,'Bounded original mobj position lookup');
    const bytes=C.readGuestMemory(result.model,pointer+12,12),data=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
    lastGoalPosition=Array.from({length:3},(_,axis)=>data.getInt32(axis*4,true)/65536);
   }
   assert.equal(digest(setup.model),frozenSource);assert.equal(digest(view),frozenView);assert.equal(learnedDigest(result.model),learned);
   diagnosticSummary={status:'DIAGNOSTIC_ONLY',completionProof:false,terminal:gameplay(result.observation),lastReference,lastGoalPosition,
    progress:activeProgress,repeatedVisits:failureDiagnostic('').repeatedVisits,lastEight,console:result.console.slice(-16384),
    wallMs:performance.now()-started,sourceUnchanged:true,learnedWeightsUnchanged:true,
    scope:'Temporary instrumented guest, first actual sector56/null reference, canonical export and bounded source diagnostics; NOT a completion PASS. The ordinary8192-tic/180-second completion acceptance is unchanged.'};
   result=null;break;
  }
  assert.ok(completed&&result.observation.levelComplete,'The unmodified engine must actually complete E1M1');
  assert.ok(terminalFeedback&&terminalFeedback.executedActionRows>0);assert.equal(state.outcomes.completed,1);
  assert.ok(result.observation.gameTic>initialTic);assert.ok(decisions>0&&state.guidedChoices>0);
  assert.equal(predictions,2*decisions);assert.equal(scopes,decisions);
  assert.equal(learnedDigest(result.model),learned,'Playing never changes primary weights, shared E/B coordinates or language descriptors');
  assert.equal(digest(setup.model),frozenSource,'Each arm starts from and preserves the same actual frozen guest');
  assert.equal(digest(view),frozenView,'Both arms preserve the same guest-learning lease source');
  records.push({arm,terminal:gameplay(result.observation),decisions,predictions,scopes,guidedChoices:state.guidedChoices,
   modelChoices:state.modelChoices,explorations:state.explorations,replayDrains,discardedReplayRows,
   rawOutcomes:raw,policyOutcomes:state.outcomes,shapedReward:state.score,spatialOutcomes:state.spatialOutcomes,terminalFeedback,traceHash:trace.digest('hex'),
   wallMs:performance.now()-started,retiredInstructions:result.retiredInstructions,fullFrames,markers});
  result=null;
 }
 if(diagnostic||boundedDiagnostic)console.log(JSON.stringify(diagnosticSummary));else{
 assert.deepEqual(records[0].terminal,records[1].terminal,'The two autonomous runs must reach the same real terminal gameplay state');
 assert.equal(records[0].traceHash,records[1].traceHash,'The same frozen head, world and policy seed must produce the exact same autonomous decision transcript');
 for(const field of ['decisions','predictions','scopes','guidedChoices','modelChoices','explorations','replayDrains','discardedReplayRows','rawOutcomes','spatialOutcomes','shapedReward','terminalFeedback'])
  assert.deepEqual(records[0][field],records[1][field],'Deterministic autonomous outcome field '+field);
 remaining();
 for(const record of records)delete record.traceHash;
 console.log(JSON.stringify({status:'PASS',source:'owned seed42 primary16/context16 connected shared E/B head',setupFrames,continuousLearning,
  limits:{wallMs:wallLimitMs,gameTicsPerArm:maxGameTics,decisionsPerArm:maxDecisions},records,
  sameDecisionTranscript:true,sameTerminalGameplay:true,sourceUnchanged:true,learnedWeightsUnchanged:true,noCheckpointWrite:true,
  scope:'Two autonomous real-E1M1 completions from one frozen owned guest/head; menu Enter setup only. Production programmed goal guidance restricts actions and the same connected primary/E/B model performs two actual forwards per decision. No SGD/weight updates occur in this isolated cadence proof; actual Workbench learning is measured separately. No learned-solving, full-transformer, normal-mode speed, Main or user-checkpoint claim. Node heap256MiB is not an RSS limit.'}));
 }
}catch(error){console.error(JSON.stringify(failureDiagnostic(error)));throw error;
}finally{clearTimeout(watchdog);if(view)C.releaseGuestLearningView(view);}
""".replace('__ASSET__',json.dumps(str(asset))).replace('__SHAPE__',json.dumps(probe_shape(hidden=16,context=16)))
        continuous=os.environ.get('GG_DOOM_OBJECTIVE_CONTINUOUS','0')
        self.assertIn(continuous,('0','1'))
        source=source.replace('__DIAGNOSTIC__','true' if diagnostic else 'false').replace('__FLOW_DIAGNOSTIC__','true' if flow_diagnostic else 'false').replace('__DOOR_MECHANISM__','true' if door_mechanism else 'false').replace('__CONTINUOUS__','true' if continuous=='1' else 'false')\
                     .replace('__GUEST_MANIFEST__',json.dumps(str(guest_root/'doom.json')))\
                     .replace('__GUEST_IMAGE__',json.dumps(str(guest_root/'doom.bin')))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve(),byte_cap=512*1024**2,min_free_bytes=10*1024**3) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            process=subprocess.Popen([NODE,'--max-old-space-size=256','--input-type=module'],stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=ROOT,env=env,
                                     text=True,encoding='utf-8')
            deadline=time.monotonic()+(60 if flow_diagnostic or door_mechanism else 180)
            try:
                first=True
                while True:
                    left=deadline-time.monotonic()
                    if left<=0:
                        raise TimeoutError('Autonomous Doom run exceeded its finite process envelope')
                    try:
                        stdout,stderr=process.communicate(input=source if first else None,timeout=min(5,left))
                        break
                    except subprocess.TimeoutExpired:
                        first=False
                        scratch.check_budget()
                scratch.check_budget()
                self.assertLessEqual(len(stdout.encode('utf-8'))+len(stderr.encode('utf-8')),1024**2,'Only a bounded summary/last-eight failure diagnostic may be retained')
                self.assertEqual(process.returncode,0,stdout[-4000:]+'\n'+stderr[-60000:])
                summary=json.loads(stdout);self.assertEqual(summary['status'],'DIAGNOSTIC_ONLY' if diagnostic or flow_diagnostic or door_mechanism else 'PASS')
                if not diagnostic and not flow_diagnostic and not door_mechanism:self.assertEqual(len(summary['records']),2)
                label='Owned navigation diagnostic (NOT completion PASS): ' if diagnostic or flow_diagnostic or door_mechanism else 'Owned autonomous real-E1M1 completion proof: '
                print(label+json.dumps(summary,separators=(',',':')),flush=True)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
        self.assertFalse(scratch.path.exists())

    @unittest.skipUnless(os.environ.get('GG_DOOM_FAST_PROBE')=='1',
                         'Explicit finite real-Doom matched clock/render benchmark required')
    def test_matched_fast_geometry_steps_preserve_real_gameplay_pause_and_exact_reload(self):
        from backend.application_paths import STATE_ROOT
        from tests.test_game_engine_cloud_guest import HARNESS
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not asset.is_file():
            self.skipTest('Already installed verified WAD required; no asset download')
        source=HARNESS+r"""
import {readFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const manifest=JSON.parse(await readFile('./qml/components/engine/guest/doom.json','utf8')),
 imageBytes=Uint8Array.from(await readFile('./qml/components/engine/guest/doom.bin')),
 kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),
 asset=Uint8Array.from(await readFile(__ASSET__)),hash=bytes=>createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(imageBytes),manifest.sha256);assert.equal(hash(asset),manifest.assetSha256);assert.equal(hash(kernel),manifest.kernelSha256);
const original=C.attachGuest(model(),imageBytes,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,
 assetBytes:asset.length,assetHash:manifest.assetSha256}),sourceUnchanged=plain(original);
let activeMs=0,setupFrames=0,levelTic=null;
const setup=await C.runProcessorAsync(original,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,budgetMs:15000,
 guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;setupFrames++;},onDecision:event=>{
  const o=event.observation;assert.ok(setupFrames<130,'Finite original-engine menu/wipe setup');
  if(o.phase==='level'){if(levelTic===null)levelTic=o.gameTic;return o.gameTic-levelTic>=7?{stop:true}:{};}
  return {events:[{key:13,pressed:true},{key:13,pressed:false}]};}});
assert.equal(setup.stopReason,'DECISION');assert.equal(setup.observation.phase,'level');
const frozen=plain(setup.model),weights=parameters(setup.model),records=[],samples={},states={},began=performance.now(),
 schedule=[[173],[172],[173],[173,157],[174],[173],[],[175],[172,157],[173],[],[174],[173,157],[173],[]],
 summary=o=>Object.fromEntries(['gameTic','episode','map','health','ammo','kills','dead','levelComplete','x','y','angle'].map(k=>[k,o[k]]));
for(const arm of ['normal','fast']){
 activeMs=0;let startTic=null,held=[],lastStep=-1,previousAt=performance.now(),intervals=[],callbacks=0,full=0,markers=0;
 const started=performance.now(),result=await C.runProcessorAsync(setup.model,{kernel,asset,continuous:true,untilPause:true,
  shouldPause:()=>false,budgetMs:30000,...(arm==='fast'?{clockMode:'training',trainingPreviewMs:0,guestNow:()=>{throw new Error('Training must not sample wall clock');}}:
   {guestNow:()=>activeMs}),onFrame:()=>{full++;if(arm==='normal')activeMs+=1000/60;},onDecision:event=>{
   const o=event.observation;callbacks++;assert.equal(o.schema,'gg.guest-doom.observation.v4');
   if(o.execution[2]===1){markers++;assert.equal(event.frame.width,1);assert.equal(event.frame.height,1);}
   if(startTic===null)startTic=o.gameTic;const elapsed=o.gameTic-startTic;
   assert.ok(elapsed<=105,'Neither mode may run beyond the exact gameplay horizon');
   const step=Math.floor(elapsed/7);
   if(step>lastStep){const at=performance.now();if(step>0)intervals.push(at-previousAt);previousAt=at;lastStep=step;}
   if(elapsed===105)return {events:held.map(key=>({key,pressed:false})),stop:true};
   const desired=schedule[step],events=[...held.filter(k=>!desired.includes(k)).map(key=>({key,pressed:false})),
    ...desired.filter(k=>!held.includes(k)).map(key=>({key,pressed:true}))];held=desired;return {events};
  }});
 const elapsedWallMs=performance.now()-started;
 assert.equal(result.status,'PASS');assert.equal(result.stopReason,'DECISION');assert.equal(intervals.length,15);
 assert.equal(result.observation.gameTic-startTic,105);assert.deepEqual(parameters(result.model),weights);assert.equal(plain(setup.model),frozen);
 const ordered=intervals.slice(1).sort((a,b)=>a-b),mid=Math.floor(ordered.length/2),median=(ordered[mid-1]+ordered[mid])/2;
 records.push({arm,actualGameTics:105,jobs:intervals.length,totalRunMs:elapsedWallMs,firstJobMs:intervals[0],
  steadyMedianJobMs:median,steadyP95JobMs:ordered[Math.ceil(ordered.length*.95)-1],fullFrames:full,markers,callbacks,
  retiredInstructions:result.retiredInstructions,rasterPixels:result.rasterPixels,receipt:result.receipt});
 samples[arm]=summary(result.observation);states[arm]=result.model;
 assert.ok(performance.now()-began<80000,'Finite paired execution budget');
}
assert.deepEqual(samples.fast,samples.normal,'Same105 actual tics and held-key intervals preserve observed game state');
assert.equal(records[0].markers,0);assert.ok(records[1].markers>=15&&records[1].fullFrames<records[0].fullFrames);
const packed=await packModel(states.fast,{label:'Owned fixed-step pause fixture'}),loaded=(await unpackModel(packed.base64)).model;
assert.deepEqual(loaded,states.fast,'Checkpoint preserves every coordinate, CPU word, pending key release and guest RAM byte');
const paused=await C.runProcessorAsync(loaded,{kernel,asset,continuous:true,untilPause:true,clockMode:'training',trainingPreviewMs:0,
 shouldPause:()=>true,budgetMs:1000,guestNow:()=>{throw new Error('An already paused machine samples no clock');}});
assert.equal(paused.stopReason,'PAUSED');assert.deepEqual(C.inspect(paused.model).words,C.inspect(loaded).words);
assert.deepEqual(paused.model.memory,loaded.memory);
let restoredFrame=null;const resumed=await C.runProcessorAsync(loaded,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,
 budgetMs:15000,guestNow:()=>0,onDecision:event=>{
  if(event.observation.execution[0]===0&&event.observation.execution[2]===0){restoredFrame=event;return {stop:true};}return {};
 }});
assert.equal(resumed.stopReason,'DECISION');assert.ok(restoredFrame&&restoredFrame.frame.width===320&&restoredFrame.frame.height===200);
assert.deepEqual(summary(resumed.observation),samples.fast,'Returning to normal redraws the same game state before real elapsed play resumes');
assert.equal(plain(original),sourceUnchanged);assert.equal(plain(setup.model),frozen);
console.log(JSON.stringify({status:'PASS',fixture:{hidden:setup.model.hidden,context:setup.model.context,points:setup.model.scene.geometry.count},
 records,final:samples.fast,exactReload:true,pausedClockInert:true,normalRedraw:true,
 scope:'One frozen post-wipe guest, fixed test-only key schedule, equal105-tic horizon. No NN/training quality or5ms whole guarded-pass claim; timings include real coordinate CPU and I/O, totalRunMs also final export.'}));
""".replace('__ASSET__',json.dumps(str(asset)))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--max-old-space-size=256','--input-type=module'],input=source,cwd=ROOT,
                env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path)),capture_output=True,text=True,encoding='utf-8',timeout=90)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stdout[-4000:]+'\n'+result.stderr[-7000:])
            summary=json.loads(result.stdout)
            self.assertEqual(summary['status'],'PASS')
            print('Owned matched real fast-step proof: '+json.dumps(summary,separators=(',',':')),flush=True)
        self.assertFalse(scratch.path.exists())

    @unittest.skipUnless(os.environ.get('GG_DOOM_SPATIAL_PROBE')=='1',
                         'Explicit finite real-room spatial sensor sweep required')
    def test_real_spatial_sweep_sees_local_item_and_actual_wall_orientation(self):
        from backend.application_paths import STATE_ROOT
        from tests.test_game_engine_cloud_guest import HARNESS
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not asset.is_file():
            self.skipTest('Already installed verified WAD required; no asset download')
        source=HARNESS+r"""
import {readFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
const manifest=JSON.parse(await readFile('./qml/components/engine/guest/doom.json','utf8')),
 imageBytes=Uint8Array.from(await readFile('./qml/components/engine/guest/doom.bin')),
 kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),
 asset=Uint8Array.from(await readFile(__ASSET__)),hash=bytes=>createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(imageBytes),manifest.sha256);assert.equal(hash(asset),manifest.assetSha256);assert.equal(hash(kernel),manifest.kernelSha256);
const source=C.attachGuest(model(),imageBytes,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,
 assetBytes:asset.length,assetHash:manifest.assetSha256}),original=plain(source),learned=parameters(source);
let frames=0,activeMs=0,first=null,held=[],enemy=null,target=null,stall=false,last=null,minFront=1024,rotated=false,
 firstAngle=null,firstClearance=null,changedClearance=false,maxTic=0,previousTarget=null,targetRepeated=false;
// Fixed input pulses belong only to this owned sensor fixture. They are never
// a production policy, a neural decision, a learned route or a gameplay score.
// This room path verifies a visible pickup, not an enemy encounter. An enemy
// not reached by the finite path is reported as unknown, never as a pass.
const result=await C.runProcessorAsync(source,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,budgetMs:75000,
 guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;frames++;},onDecision:event=>{
  const o=event.observation;assert.equal(o.schema,'gg.guest-doom.observation.v4');assert.deepEqual(o.execution,[0,7,0]);
  assert.ok(frames<=850,'Finite real-room sweep frame ceiling');
  if(o.phase!=='level')return {events:[{key:13,pressed:true},{key:13,pressed:false}]};
  if(first===null){first=o.gameTic;firstAngle=o.angle;firstClearance=[...o.clearance];}
  const t=o.gameTic-first;maxTic=t;minFront=Math.min(minFront,o.clearance[2]);
  rotated ||= o.angle!==firstAngle;changedClearance ||= o.clearance.some((n,i)=>n!==firstClearance[i]);
  if(o.enemy&&!enemy)enemy={t,bearing:o.enemy[0],distance:o.enemy[1]};
  if(o.target&&!target)target={t,kind:o.target[0],bearing:o.target[1],distance:o.target[2],id:o.target[3]};
  if(o.target&&previousTarget&&o.target[3]===previousTarget.id&&t>previousTarget.t)targetRepeated=true;
  if(o.target)previousTarget={id:o.target[3],t};
  if(last&&t>last.t&&held.includes(173)&&o.clearance[2]<=32
      &&Math.hypot((o.x-last.x)/65536,(o.y-last.y)/65536)<.1)stall=true;
  last={t,x:o.x,y:o.y};
  if(t>=365)return {events:held.map(key=>({key,pressed:false})),stop:true};
  let desired=t<125?[173]:t<139?[175]:t<174?[173]:t<188?[172]:t<226?[173]:t<240?[175]:t<320?[173,157]:[172];
  if(t>=188&&t%14<7)desired=[...desired,32];
  const events=[...held.filter(k=>!desired.includes(k)).map(key=>({key,pressed:false})),
   ...desired.filter(k=>!held.includes(k)).map(key=>({key,pressed:true}))];held=desired;return {events};
 }});
const summary={status:result.status,stop:result.stopReason,frames,maxTic,enemy,enemyVerified:enemy!==null,target,targetRepeated,
 stall,minFront,rotated,changedClearance};
assert.equal(result.status,'PASS');assert.equal(result.stopReason,'DECISION');
assert.ok(target&&target.kind===4&&targetRepeated,'The real visible health pickup retains its local identity across game tics');
assert.ok(stall&&minFront<=32,'Actual forward movement reaches the same geometry reported by a short front ray');
assert.ok(rotated&&changedClearance,'Real turn/movement changes angle and local ray observations');
assert.equal(plain(source),original);assert.deepEqual(parameters(result.model),learned);
const fastSense=await C.runProcessorAsync(result.model,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,
 clockMode:'training',trainingPreviewMs:0,budgetMs:10000,onDecision:event=>{
  if(event.observation.execution[0]===1){assert.equal(event.observation.execution[2],1);return {stop:true};}return {};
 }});
assert.equal(fastSense.stopReason,'DECISION');assert.equal(fastSense.observation.target?.[0],4,
 'Renderer-free current-thinker/FOV/LOS sensing sees the same actual nearby health pickup');
assert.equal(fastSense.observation.target[3],target.id,'Changing presentation mode preserves actual object identity');
summary.fastVisibleTarget=[...fastSense.observation.target];console.log(JSON.stringify(summary));
""".replace('__ASSET__',json.dumps(str(asset)))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--max-old-space-size=256','--input-type=module'],input=source,cwd=ROOT,
                env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path)),capture_output=True,text=True,encoding='utf-8',timeout=90)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stdout[-3000:]+'\n'+result.stderr[-5000:])
            summary=json.loads(result.stdout)
            self.assertEqual(summary['status'],'PASS')
            print('Owned real spatial sweep: '+json.dumps(summary,separators=(',',':')),flush=True)
        self.assertFalse(scratch.path.exists())

    @unittest.skipUnless(os.environ.get('GG_DOOM_POLICY_OUTCOME_PROBE')=='1',
                         'Explicit finite paired policy outcome probe required')
    def test_three_seed_policy_outcomes_from_one_frozen_real_level_head(self):
        from backend.application_paths import STATE_ROOT
        from tests.test_game_engine_cloud_guest import HARNESS
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not asset.is_file():
            self.skipTest('Already installed verified WAD required; no asset download')
        source=HARNESS+r"""
import {readFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {createDoomPolicy} from './qml/components/engine/RelationCloudDoomPolicy.js';
const manifest=JSON.parse(await readFile('./qml/components/engine/guest/doom.json','utf8')),
 imageBytes=Uint8Array.from(await readFile('./qml/components/engine/guest/doom.bin')),
 kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),
 asset=Uint8Array.from(await readFile(__ASSET__)),hash=bytes=>createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(imageBytes),manifest.sha256);assert.equal(hash(asset),manifest.assetSha256);assert.equal(hash(kernel),manifest.kernelSha256);
const base=C.attachFactorizedTensor(C.createModel(model().scene,O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),
 {rows:4194304,columns:4194304,rank:2}),language=(await C.enableCausalLanguageAsync(base,
 {width:8,layers:1,heads:2,ffn:8,context:32,factorRank:4})).model,shared=(await C.enableSharedFeaturesAsync(language)).model,
 data=O.prepareDataset(O.initSession(),{vocab:shared.vocab,context:16,maxExamples:64}),
 trained=await C.trainAsync(shared,data,{steps:32,learningRate:.1,budgetMs:15000,validationExecution:'sequential'});
assert.equal(trained.status,'PASS');assert.ok(C.describe(trained.model).sharedNetwork.connected);
const guest=C.attachGuest(trained.model,imageBytes,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,
 assetBytes:asset.length,assetHash:manifest.assetSha256});let activeMs=0,setupFrames=0;
const setup=await C.runProcessorAsync(guest,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,
 budgetMs:15000,guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;setupFrames++;},onDecision:event=>{
  if(event.observation.phase==='level')return {stop:true};assert.ok(setupFrames<90);
  return {events:[{key:13,pressed:true},{key:13,pressed:false}]};}});
assert.equal(setup.stopReason,'DECISION');assert.equal(setup.observation.phase,'level');
const setupActiveMs=activeMs,view=await C.createGuestLearningViewAsync(setup.model),
 learned=parameters(setup.model),ramHash=m=>{const h=createHash('sha256');for(const p of m.memory.pages)
  h.update(Buffer.from(p.positions.buffer,p.positions.byteOffset,p.positions.byteLength));return h.digest('hex');},
 originalRam=ramHash(setup.model),originalCPU=C.inspectProcessor(setup.model),records=[],began=performance.now();
// Reconstruct only the three documented133 policy behaviors inside the
// current bounded/observable shell. This is not a full historical source.
// Compare the preserved v1 observation path with world-reference v4 in the same
// controller and frozen guest/head. This is not a historical source checkout.
const legacyEvent=event=>({...event,observation:Object.fromEntries(Object.entries(event.observation)
 .filter(([key])=>!['angle','clearance','enemy','target','world','reference','execution'].includes(key))
 .map(([key,value])=>[key,key==='schema'?'gg.guest-doom.observation.v1':value]))});
try{
 for(const [seed,order] of [[42,['reference','current']],[12345,['current','reference']],[20261204,['reference','current']]])for(const arm of order){
  assert.ok(performance.now()-began<85000,'Finite paired probe total budget');activeMs=setupActiveMs;
  const policy=createDoomPolicy({vocab:view.vocab,context:16,seed,maxDecisions:32,maxMs:30000}),
   initial=setup.observation,raw={kills:0,damage:0,readyAmmoDecrease:0,deaths:0,completed:0,pathUnits:0};
  let previous=initial,frames=0,predictions=0,presses=0,finished=false;const started=performance.now();
  const result=await C.runProcessorAsync(setup.model,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,
   budgetMs:12000,guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;frames++;},onDecision:async(event,context)=>{
    const o=event.observation;
    if(previous.phase==='level'&&o.episode===previous.episode&&o.map===previous.map){
     raw.kills+=Math.max(0,o.kills-previous.kills);raw.damage+=Math.max(0,previous.health-o.health);
     if(previous.ammo>=0&&o.ammo>=0)raw.readyAmmoDecrease+=Math.max(0,previous.ammo-o.ammo);
     raw.deaths+=Number(o.dead&&!previous.dead);raw.completed+=Number(o.levelComplete&&!previous.levelComplete);
     raw.pathUnits+=Math.hypot(o.x-previous.x,o.y-previous.y)/65536;
    }previous=o;
    if(o.gameTic-initial.gameTic>=112){finished=true;return {events:policy.stop('PROBE_HORIZON'),stop:true};}
    const response=await policy.decide(arm==='reference'?legacyEvent(event):event,async(input,signal)=>{predictions++;
     return C.predictAsync(view,O.encodeInput(input,view),{budgetMs:3000,shouldCancel:()=>signal.aborted});},context);
    presses+=(response?.events??[]).filter(event=>event.pressed).length;return response;
   }});
  const wallMs=performance.now()-started,state=policy.status();assert.equal(result.status,'PASS');assert.ok(finished,'All paired arms must reach the same game-tic horizon');
  assert.equal(result.stopReason,'DECISION');assert.equal(result.observation.gameTic-initial.gameTic,112);
  assert.deepEqual(parameters(result.model),learned);assert.equal(ramHash(setup.model),originalRam);assert.deepEqual(C.inspectProcessor(setup.model),originalCPU);
  records.push({seed,arm,gameTics:112,frames,predictions,presses,decisions:state.decisions,modelChoices:state.modelChoices,
   explorations:state.explorations,shapedReward:state.score,raw,predictionWaitMs:state.predictionMs,wallMs,
   retiredInstructions:result.retiredInstructions,first:{x:initial.x,y:initial.y,health:initial.health,ammo:initial.ammo,kills:initial.kills},
   last:{x:result.observation.x,y:result.observation.y,health:result.observation.health,ammo:result.observation.ammo,kills:result.observation.kills,
    dead:result.observation.dead,completed:result.observation.levelComplete},sourceUnchanged:true});
 }
 console.log(JSON.stringify({status:'PASS',source:'owned connected16-primary D8/L1/FFN8/r4 head',setupFrames,records,
  scope:'Three fixed seeds, one frozen real post-menu guest/head,112game-tic paired horizon. Both arms use two independent Core.predictAsync calls in the same controller. Reference supplies preserved v1 observations; current supplies spatial v2 with objectives/affordances. This is not a historical source checkout. Raw game outcomes are separate from shaped reward. Different actions/render work preclude a matched speed ratio; no win-rate, Main, user checkpoint or replay training claim.'}));
}finally{C.releaseGuestLearningView(view);}
""".replace('__ASSET__',json.dumps(str(asset)))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--max-old-space-size=256','--input-type=module'],input=source,cwd=ROOT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=90)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
            summary=json.loads(result.stdout);self.assertEqual(summary['status'],'PASS');self.assertEqual(len(summary['records']),6)
            print('Owned paired policy outcomes: '+json.dumps(summary,separators=(',',':')),flush=True)
        self.assertFalse(scratch.path.exists())

    def test_existing_shared_head_selects_real_doom_actions_after_scripted_menu_setup_and_manual_stop(self):
        from backend.application_paths import STATE_ROOT
        from tests.test_game_engine_cloud_guest import HARNESS
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not asset.is_file():
            self.skipTest('Already installed verified WAD required; no asset download')
        source=HARNESS+r"""
import {readFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {createDoomPolicy} from './qml/components/engine/RelationCloudDoomPolicy.js';
const manifest=JSON.parse(await readFile('./qml/components/engine/guest/doom.json','utf8')),
 imageBytes=Uint8Array.from(await readFile('./qml/components/engine/guest/doom.bin')),
 kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),
 asset=Uint8Array.from(await readFile(__ASSET__)),hash=bytes=>createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(imageBytes),manifest.sha256);assert.equal(hash(asset),manifest.assetSha256);assert.equal(hash(kernel),manifest.kernelSha256);
const base=C.attachFactorizedTensor(C.createModel(model().scene,O.OMNI_VOCAB,{hidden:16,context:16,seed:42}),
 {rows:4194304,columns:4194304,rank:2}),language=(await C.enableCausalLanguageAsync(base,
 {width:8,layers:1,heads:2,ffn:8,context:32,factorRank:4})).model,shared=(await C.enableSharedFeaturesAsync(language)).model,
 data=O.prepareDataset(O.initSession(),{vocab:shared.vocab,context:16,maxExamples:64}),
 trained=await C.trainAsync(shared,data,{steps:32,learningRate:.1,budgetMs:15000,validationExecution:'sequential'});
assert.equal(trained.status,'PASS');assert.ok(C.describe(trained.model).sharedNetwork.connected);
const guest=C.attachGuest(trained.model,imageBytes,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,
 assetBytes:asset.length,assetHash:manifest.assetSha256});let activeMs=0,setupFrames=0;
// The menu setup is deliberately scripted. Every subsequent sensing and
// motor choice comes from the production policy and this same learned head.
const setup=await C.runProcessorAsync(guest,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,
 budgetMs:60000,guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;setupFrames++;},onDecision:event=>{
  if(event.observation.phase==='level')return {stop:true};assert.ok(setupFrames<90);
  return {events:[{key:13,pressed:true},{key:13,pressed:false}]};}});
assert.equal(setup.stopReason,'DECISION');assert.equal(setup.observation.phase,'level');
const view=await C.createGuestLearningViewAsync(setup.model),policy=createDoomPolicy({vocab:view.vocab,context:16,seed:42,maxDecisions:32,maxMs:30000}),
 learned=parameters(setup.model),tensor=hash(Buffer.concat(setup.model.tensor.memory.pages.map(p=>Buffer.from(p.cells.buffer,p.cells.byteOffset,p.cells.byteLength)))),
 ramHash=m=>{const h=createHash('sha256');for(const p of m.memory.pages)h.update(Buffer.from(p.positions.buffer,p.positions.byteOffset,p.positions.byteLength));return h.digest('hex');},
 originalRam=ramHash(setup.model),originalCPU=C.inspectProcessor(setup.model);let predictions=0,frames=0,manual=false,manualRelease=[],pressed=0;
try{
 const result=await C.runProcessorAsync(setup.model,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>manual,
  budgetMs:60000,guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;frames++;},onDecision:async(event,context)=>{
   const response=await policy.decide(event,async(input,signal)=>{predictions++;
    return C.predictAsync(view,O.encodeInput(input,view),{budgetMs:3000,shouldCancel:()=>signal.aborted});},context);
   pressed+=(response?.events??[]).filter(event=>event.pressed).length;
   if(policy.status().decisions>=16&&!manual)setTimeout(()=>{manual=true;manualRelease=policy.stop('MANUAL');},0);
   return response;
  }});
 const state=policy.status();assert.equal(result.stopReason,'PAUSED');assert.ok(manual);assert.equal(state.reason,'MANUAL');
 assert.ok(state.decisions>=16&&state.decisions<=17);assert.equal(predictions,state.decisions*2);assert.ok(state.modelChoices>0&&pressed>0);
 assert.ok(result.observation.gameTic>setup.observation.gameTic);assert.equal(result.observation.sequence,result.frame.sequence);
 assert.deepEqual(parameters(result.model),learned);assert.equal(hash(Buffer.concat(result.model.tensor.memory.pages.map(p=>Buffer.from(p.cells.buffer,p.cells.byteOffset,p.cells.byteLength)))),tensor);
 assert.equal(ramHash(setup.model),originalRam);assert.deepEqual(C.inspectProcessor(setup.model),originalCPU);
 const d=result.processor.devices,queued=Array.from({length:d[3]},(_,i)=>{const at=4+((d[2]+i)%32)*2;return d[at]+65536*d[at+1];});
 for(const event of manualRelease)assert.ok(queued.includes((0x80000000|event.key)>>>0),'The manual stop must persist each actual AI key release');
 assert.deepEqual(C.readGuestFrame(result.model).pixels,result.frame.pixels);
 console.log(JSON.stringify({status:'PASS',realGuest:true,setup:'scripted-menu-only',setupFrames,frames,predictions,
  decisions:state.decisions,modelChoices:state.modelChoices,explorations:state.explorations,pressedKeys:pressed,
  first:{gameTic:setup.observation.gameTic,x:setup.observation.x,y:setup.observation.y},
  last:{gameTic:result.observation.gameTic,x:result.observation.x,y:result.observation.y},
  manualStop:true,releasedDecisionKeys:result.receipt.releasedDecisionKeys,sharedNetworkConnected:true,learnedWeightsUnchanged:true,sourceUnchanged:true,
  scope:'Owned RAM, production Doom policy and actual prediction by the existing connected E/B head; scripted menu setup only, at least16 model-selected policy turns, actual game progression and manual key release. No claim of better gameplay or learning performance; no Main/user model/checkpoint write.'}));
}finally{C.releaseGuestLearningView(view);}
""".replace('__ASSET__',json.dumps(str(asset)))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--max-old-space-size=256','--input-type=module'],input=source,cwd=ROOT,
                capture_output=True,text=True,encoding='utf-8',timeout=90)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
            summary=json.loads(result.stdout)
            self.assertEqual(summary['status'],'PASS')
            print('Owned model-driven Doom proof: '+json.dumps(summary,separators=(',',':')),flush=True)
        self.assertFalse(scratch.path.exists())

    def test_real_engine_observations_and_scripted_movement_share_current_frame_and_canonical_ram(self):
        from backend.application_paths import STATE_ROOT
        from tests.test_game_engine_cloud_guest import HARNESS
        asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
        if not asset.is_file():
            self.skipTest('Already installed verified WAD required; no asset download')
        source=HARNESS+r"""
import {readFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
const manifest=JSON.parse(await readFile('./qml/components/engine/guest/doom.json','utf8')),
 imageBytes=Uint8Array.from(await readFile('./qml/components/engine/guest/doom.bin')),
 kernel=Uint8Array.from(await readFile('./qml/components/engine/guest/geometry_cpu.wasm')),
 asset=Uint8Array.from(await readFile(__ASSET__)),hash=bytes=>createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(imageBytes),manifest.sha256);assert.equal(hash(asset),manifest.assetSha256);assert.equal(hash(kernel),manifest.kernelSha256);
const source=C.attachGuest(model(),imageBytes,{entry:manifest.entry,ramBytes:manifest.ramBytes,clockHz:manifest.clockHz,
 assetBytes:asset.length,assetHash:manifest.assetSha256}),before=parameters(source),original=plain(source);
let activeMs=0,frames=0,level=null,movement=null,decisions=0,spatialPrevious=null,cacheMatches=0,
 referencePrevious=null,referencePoseUpdated=false;
const result=await C.runProcessorAsync(source,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,
 budgetMs:60000,guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;frames++;},
 onDecision:event=>{
  const o=event.observation;decisions++;assert.equal(o.schema,manifest.observation.schema);
  assert.equal(o.sequence,event.frame.sequence);assert.equal(o.gameTic,event.frame.gameTic);
  assert.ok(Number.isInteger(o.health)&&Number.isInteger(o.ammo)&&Number.isInteger(o.kills)&&Number.isInteger(o.x)&&Number.isInteger(o.y));
  assert.equal(o.schema,'gg.guest-doom.observation.v4');assert.deepEqual(o.execution,[0,7,0]);
  assert.ok(Number.isInteger(o.angle)&&o.angle>=0&&o.angle<=0xffffffff);
  assert.equal(o.clearance.length,5);assert.ok(o.clearance.every(n=>Number.isInteger(n)&&n>=0&&n<=1024));
  if(o.enemy!==null){assert.equal(o.enemy.length,2);assert.ok(o.enemy.every(Number.isInteger));
   assert.ok(Math.abs(o.enemy[0])<=180&&o.enemy[1]>=0&&o.enemy[1]<=2048);}
  if(o.target!==null){assert.equal(o.target.length,4);assert.ok(o.target.every(Number.isInteger));
   assert.ok(o.target[0]>=1&&o.target[0]<=5&&Math.abs(o.target[1])<=180&&o.target[2]>=0&&o.target[2]<=2048&&o.target[3]>0&&o.target[3]<=0xffffffff);}
  const spatial={gameTic:o.gameTic,phase:o.phase,x:o.x,y:o.y,angle:o.angle,clearance:o.clearance,enemy:o.enemy,target:o.target};
  if(spatialPrevious&&o.phase==='level'&&spatialPrevious.phase==='level'&&spatialPrevious.gameTic===o.gameTic){
   assert.deepEqual(spatial,spatialPrevious,'Duplicate presentation of one real game tic retains identical spatial senses');cacheMatches++;}
  spatialPrevious=spatial;
  if(o.phase==='level'){
   assert.equal(o.world.length,9);assert.equal(o.world[0],85);assert.equal(o.world[1],475);
   assert.ok(o.world[2]>=0&&o.world[2]<85);assert.ok(o.world[3]>0&&o.world[4]>0);
   assert.equal(o.world[5],1);assert.equal(o.world[6],0,'Actual E1M1 inventory has no cards/skulls');
   assert.equal(o.world[7],7,'All original lines/objects and bounded coarse BFS were inspected');
   assert.ok(o.world[8]<=o.gameTic&&o.gameTic-o.world[8]<7,'Explicitly sampled world age is bounded');
   assert.ok(o.reference&&o.reference.length===8);assert.equal(o.reference[4],2,'Actual unseen exit remains the objective');
   assert.ok([1,6].includes(o.reference[0])&&o.reference[7]>0,'The reference points at the next original engine portal/door');
   if(referencePrevious&&referencePrevious.tic===o.world[8]&&referencePrevious.id===o.reference[3]
      &&(referencePrevious.x!==o.x||referencePrevious.y!==o.y)
      &&(referencePrevious.bearing!==o.reference[1]||referencePrevious.distance!==o.reference[2]))referencePoseUpdated=true;
   referencePrevious={tic:o.world[8],id:o.reference[3],x:o.x,y:o.y,bearing:o.reference[1],distance:o.reference[2]};
   if(!level)level={gameTic:o.gameTic,x:o.x,y:o.y,health:o.health,ammo:o.ammo,kills:o.kills,angle:o.angle,clearance:[...o.clearance],enemy:o.enemy,target:o.target,
    world:[...o.world],reference:[...o.reference]};
   if(o.gameTic-level.gameTic>=7&&(o.x!==level.x||o.y!==level.y)){
    movement={gameTic:o.gameTic,x:o.x,y:o.y,angle:o.angle,clearance:[...o.clearance],enemy:o.enemy,target:o.target};return {events:[{key:173,pressed:false}],stop:true};
   }
   return {events:[{key:173,pressed:true}]};
  }
  assert.ok(frames<90,'The finite scripted fixture must reach the real first level');
  return {events:[{key:13,pressed:true},{key:13,pressed:false}]};
 }});
assert.equal(result.status,'PASS');assert.equal(result.stopReason,'DECISION');assert.ok(level&&movement);
assert.ok(level.clearance.some(n=>n>0&&n<1024),'Actual local E1M1 walls are sensed before moving');
assert.notDeepEqual(level.clearance,movement.clearance,'Moving the real player changes local wall clearance');
assert.ok(cacheMatches>0,'60Hz presentations include duplicate35Hz spatial-cache reads');
assert.ok(referencePoseUpdated,'Cached world selection still expresses the waypoint from the current changing player pose');
assert.equal(result.observation.phase,'level');assert.ok(!result.observation.dead&&!result.observation.levelComplete);
assert.deepEqual(C.readGuestFrame(result.model).pixels,result.frame.pixels);assert.deepEqual(parameters(result.model),before);assert.equal(plain(source),original);
assert.ok(!result.console.includes('GG_DOOM_OBS:'));assert.equal(result.receipt.missingObservationFrames,0);
let warpSent=false,worldKey=null,warpFrames=frames;
// Test-only original engine command loads a level with an actual locked-door
// key requirement. No map data, inventory or route is injected into the guest.
const warped=await C.runProcessorAsync(result.model,{kernel,asset,continuous:true,untilPause:true,shouldPause:()=>false,
 budgetMs:20000,guestNow:()=>activeMs,onFrame:()=>{activeMs+=1000/60;frames++;},onDecision:event=>{
  const o=event.observation;assert.ok(frames-warpFrames<180,'Finite actual E1M2 transition');
  if(o.phase==='level'&&o.map===2){worldKey={world:[...o.world],reference:o.reference?[...o.reference]:null,target:o.target};return {stop:true};}
  if(!warpSent&&o.phase==='level'){warpSent=true;return {events:[...'idclev12'].flatMap(c=>[
   {key:c.charCodeAt(0),pressed:true},{key:c.charCodeAt(0),pressed:false}])};}return {};
 }});
assert.equal(warped.stopReason,'DECISION');assert.ok(worldKey);assert.equal(worldKey.world[7],7);assert.equal(worldKey.world[6],0);
assert.equal(worldKey.world[0],200);assert.equal(worldKey.world[1],1033);assert.ok(worldKey.world[5]>0);
assert.ok(worldKey.reference);assert.equal(worldKey.reference[4],3,'The original locked-door topology references a reachable real key');
assert.equal(worldKey.reference[6],4,'The installed original E1M2 has a red keycard (map thing13)');
assert.equal(plain(source),original);assert.deepEqual(parameters(warped.model),before);
console.log(JSON.stringify({status:'PASS',realGuest:true,frames,decisions,cacheMatches,referencePoseUpdated,level,movement,worldKey,sourceUnchanged:true,learnedWeightsUnchanged:true,
 scope:'Owned RAM only; real engine telemetry, scripted menu/forward keys, current frame pairing and canonical coordinate return. No AI gameplay quality, Main, user model or checkpoint write.'}));
""".replace('__ASSET__',json.dumps(str(asset)))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--max-old-space-size=256','--input-type=module'],input=source,cwd=ROOT,
                capture_output=True,text=True,encoding='utf-8',timeout=75)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
            summary=json.loads(result.stdout)
            self.assertEqual(summary['status'],'PASS')
            print('Owned Doom observation proof: '+json.dumps(summary,separators=(',',':')),flush=True)
        self.assertFalse(scratch.path.exists())


class GeometricDoomImageTests(unittest.TestCase):
    def test_probe_shape_matches_current_geometric_guest_capacity(self):
        if not NODE:
            self.skipTest('Installed Node required')
        fixtures = [probe_shape(hidden, context) for hidden in (4, 16, 64, 72, 128) for context in (4, 16)]
        fixtures.append(probe_shape(72, 16, 448))
        self.assertEqual(fixtures[-1]['points'], 4032)
        source = r"""
import assert from 'node:assert/strict';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
for(const fixture of FIXTURES){
 const scene=S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:fixture.pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true}),.2),
  base=C.createModel(scene,O.OMNI_VOCAB,{hidden:fixture.hidden,context:fixture.context,seed:20261204}),
  guest=C.attachGuest(base,Uint8Array.of(0x73,0,0x10,0),{entry:0}),info=C.describe(guest);
 assert.equal(info.requiredWords,fixture.requiredWords);assert.equal(info.requiredPoints,fixture.requiredPoints);
 assert.equal(guest.scene.geometry.count,fixture.points);assert.equal(guest.scene.geometry.clouds,9);
 C.validateModel(guest);
}
""".replace('FIXTURES', json.dumps(fixtures))
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result = subprocess.run([NODE, '--input-type=module', '-e', source], cwd=ROOT,
                                    env=dict(os.environ, TEMP=str(scratch.path), TMP=str(scratch.path)),
                                    capture_output=True, text=True, encoding='utf-8', timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr[-3000:])
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        for kwargs in ({'hidden': 129}, {'hidden': True}, {'context': 17}, {'context': 4.5},
                       {'points_per_cloud': 911}, {'hidden': 128, 'context': 16, 'points_per_cloud': 448}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                probe_shape(**kwargs)

    def test_real_bundled_image_matches_build_manifest_and_stays_a_separate_guest_asset(self):
        manifest = json.loads((GUEST / 'doom.json').read_text(encoding='utf-8'))
        image = (GUEST / 'doom.bin').read_bytes()
        self.assertEqual(manifest['schema'], 'gg.geometric-guest.image.v1')
        self.assertEqual(manifest['isa'], 'RV32IM')
        self.assertEqual(manifest['entry'], 4096)
        self.assertEqual(manifest['ramBytes'], 16 * 1024**2)
        self.assertEqual(len(image), manifest['imageBytes'])
        self.assertEqual(hashlib.sha256(image).hexdigest(), manifest['sha256'])
        self.assertFalse(manifest['wadIncluded'])
        self.assertEqual(manifest['tickMode'],'active-clock-35hz-present-60hz')
        self.assertTrue(manifest['signedChar'])
        self.assertEqual(manifest['clockService'],11)
        self.assertEqual(manifest['logicHz'],35)
        self.assertEqual(manifest['presentationHz'],60)
        self.assertEqual(manifest['observation'],{'schema':'gg.guest-doom.observation.v4','transport':'console-line',
                         'prefix':'GG_DOOM_OBS:','maximumBytes':768})
        self.assertEqual(manifest['platformSourceSha256'],hashlib.sha256((GUEST/'doom_platform.c').read_bytes()).hexdigest())
        self.assertGreater(len(image), 100000)
        self.assertLess(manifest['memoryImageEnd'], 8 * 1024**2)

    def test_coordinate_kernel_is_bound_to_its_current_source_and_guest_manifest(self):
        manifest=json.loads((GUEST/'doom.json').read_text(encoding='utf-8'))
        kernel=json.loads((GUEST/'geometry_cpu.json').read_text(encoding='utf-8'))
        binary=(GUEST/'geometry_cpu.wasm').read_bytes()
        self.assertEqual(binary[:8],b'\0asm\x01\0\0\0')
        self.assertEqual(len(binary),kernel['bytes'])
        self.assertEqual(hashlib.sha256(binary).hexdigest(),kernel['sha256'])
        self.assertEqual(hashlib.sha256((GUEST/'geometry_cpu.c').read_bytes()).hexdigest(),kernel['sourceSha256'])
        self.assertEqual(manifest['kernelFile'],'geometry_cpu.wasm')
        self.assertEqual(manifest['kernelBytes'],len(binary))
        self.assertEqual(manifest['kernelSha256'],kernel['sha256'])
        self.assertEqual(kernel['initialMemoryBytes'],4*1024**2)
        self.assertEqual(kernel['maxMemoryBytes'],128*1024**2)
        self.assertFalse(kernel['fastMath'])
        self.assertFalse(kernel['mathErrno'])
        self.assertEqual(kernel['floatingContract'],'off')


def doom_probe(seconds=600, *, frame_png=None, first_frame_only=False, checkpoint_qa=False, exercise_level=False,
               guest_root=None, expected_first_hash=None, expected_level_hash=None, hidden=16, context=4, points_per_cloud=None,
               geometry_hz=0,
               steady_frames=0,expected_steady_hash=None,warmup_frames=60,frame_ms=1000/60):
    from backend.application_paths import STATE_ROOT
    if not NODE:
        raise RuntimeError('Installed Node required')
    if not isinstance(seconds, int) or not 1 <= seconds <= 600:
        raise ValueError('Probe duration must be 1..600 seconds')
    shape = probe_shape(hidden, context, points_per_cloud)
    if type(geometry_hz) is not int or not 0 <= geometry_hz <= 120:
        raise ValueError('Probe publication rate must be0..120Hz')
    if not isinstance(frame_ms,(int,float)) or isinstance(frame_ms,bool) or not 1<=frame_ms<=100:
        raise ValueError('Injected frame interval must be1..100ms')
    selected_guest=Path(guest_root or GUEST).resolve()
    manifest = json.loads((selected_guest / 'doom.json').read_text(encoding='utf-8'))
    if manifest.get('tickMode')=='force-update-per-present':
        if expected_first_hash is None:expected_first_hash=LEGACY_FIRST_FRAME_HASH
        if expected_level_hash is None:expected_level_hash=LEGACY_LEVEL_FRAME_HASH
    for expected in (expected_first_hash,expected_level_hash) if exercise_level else (expected_first_hash,):
        if not isinstance(expected,str) or re.fullmatch('[0-9a-f]{64}',expected) is None:
            raise ValueError('An explicit SHA-256 frame oracle is required; frame assertions cannot be disabled')
    if type(warmup_frames) is not int or not 60<=warmup_frames<=180:
        raise ValueError('Warmup frames must be60..180')
    if type(steady_frames) is not int or steady_frames!=0 and not 2<=steady_frames<=120 or warmup_frames+steady_frames>180:
        raise ValueError('Steady frames must be zero or2..120, with warmup+steady at most180')
    if steady_frames and (not exercise_level or first_frame_only or not isinstance(expected_steady_hash,str)
                          or re.fullmatch('[0-9a-f]{64}',expected_steady_hash) is None):
        raise ValueError('Steady gameplay requires level exercise and an explicit ordinary-RAM final-frame oracle')
    asset = STATE_ROOT / 'geometric-guest-assets' / 'doom1.wad'
    if not asset.is_file() or asset.stat().st_size != manifest['assetBytes']:
        raise RuntimeError('Explicitly installed verified shareware asset required')
    # Independent admission before invoking the core's own read-only binding.
    if hashlib.sha256(asset.read_bytes()).hexdigest() != manifest['assetSha256']:
        raise RuntimeError('Installed shareware asset differs from the guest manifest')
    source=r"""
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as Geo from './qml/components/engine/RelationCloudGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
FRAME_WINDOW_HELPER
const config=CONFIG,manifest=JSON.parse(await readFile(config.guestRoot+'/doom.json','utf8'));
const image=Uint8Array.from(await readFile(config.guestRoot+'/doom.bin')),
 asset=Uint8Array.from(await readFile(config.asset)),hash=bytes=>createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(image),manifest.sha256);assert.equal(hash(asset),manifest.assetSha256);
const kernel=config.kernel?Uint8Array.from(await readFile(config.kernel)):null;
if(kernel){const metadata=JSON.parse(await readFile(config.guestRoot+'/geometry_cpu.json','utf8'));assert.equal(hash(kernel),metadata.sha256);
 assert.equal(hash(kernel),manifest.kernelSha256,'guest image and executing kernel must be bound together');}
const scene=S.captureScene(Geo.createGeometry(cloud({clouds:9,pointsPerCloud:config.shape.pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true}),.2),
 base=C.createModel(scene,O.OMNI_VOCAB,{hidden:config.shape.hidden,context:config.shape.context,seed:20261204}),neural=C.inspect(base).words;
let model=C.attachGuest(base,image,{ramBytes:manifest.ramBytes,entry:manifest.entry,clockHz:manifest.clockHz,
 assetBytes:asset.length,assetHash:manifest.assetSha256});
const initial=model,sourceHash=m=>{const h=createHash('sha256');h.update(Buffer.from(m.scene.geometry.localPositions.buffer));
 for(const p of m.memory.pages){h.update(String(p.index));h.update(Buffer.from(p.positions.buffer));}return h.digest('hex');},beforeHash=sourceHash(initial);
let batches=0,last=null,frames=0,firstFrame=null,lastFrame=null,nonuniform=false,keyEnqueued=false,keyConsumed=false,consoleText='',keyAfterFrames=0,stopOnFrame=false;
let checkpointFirst=null,checkpointFinal=null,movementBeforeHash=null,movementAfterHash=null,scriptedInputEvents=0;
let firstFrameAt=null,lastFrameAt=null,pendingFrameRetirement=-1,levelFinalHash=null;
let publicationEvents=0,publicationPoints=0,publicationSamples=0,publicationObserverMs=0,frameObserverMs=0,totalKernelMs=0;
const frameTimes=[],frameRetirements=[],targetFrames=config.warmupFrames+config.steadyFrames,pendingKeys=[],levelHash=config.expectedLevelHash;
let activeMs=0;
if(config.exerciseLevel)assert.ok(kernel,'bounded level QA requires the compiled coordinate kernel');
async function checkpoint(model,path){
 const began=performance.now(),packed=await packModel(model,{label:'Real coordinate Doom pause fixture',learningState:O.initSession()});
 await writeFile(path,packed.bytes);
 const restored=await unpackModel(packed.base64);assert.deepEqual(restored.model,model,'pause checkpoint must preserve every actual coordinate');
 const options={continuous:true,instructions:64,budgetMs:15000,asset,guestNow:()=>0,...(kernel?{kernel}:{})},
  expected=await C.runProcessorAsync(model,options),continued=await C.runProcessorAsync(restored.model,options);
 assert.deepEqual(continued.model,expected.model,'64-instruction continuation must match after exact checkpoint reload');
 assert.equal(continued.retiredInstructions,64);assert.equal(continued.trapCode,0);
 return {byteLength:packed.byteLength,exactRoundtrip:true,exactResume64:true,allocatedPages:model.memory.pages.length,elapsedMs:performance.now()-began};
}
function frameTime(){const at=performance.now();if(firstFrameAt===null)firstFrameAt=at;lastFrameAt=at;
 assert.ok(frameTimes.length<180,'bounded frame timing storage');pendingFrameRetirement=frameTimes.length;
 frameTimes.push(at);frameRetirements.push(null);}
function levelFrame(frame){
 frameTime();
 frames++;lastFrame=hash(frame.pixels);
 if(frames<=4)pendingKeys.push({key:13,pressed:true},{key:13,pressed:false});
 if(frames===config.warmupFrames-6)movementBeforeHash=lastFrame;
 if(frames===config.warmupFrames-5)pendingKeys.push({key:173,pressed:true});
 if(frames===config.warmupFrames-1)pendingKeys.push({key:173,pressed:false});
 if(frames===config.warmupFrames){movementAfterHash=lastFrame;levelFinalHash=lastFrame;
  assert.equal(lastFrame,levelHash,'actual E1M1/movement frame must match ordinary-RAM oracle');}
 if(frames>=targetFrames){if(config.steadyFrames)assert.equal(lastFrame,config.expectedSteadyHash,'steady final frame must match the ordinary-RAM oracle');stopOnFrame=true;}
}
const began=performance.now(),deadline=began+config.seconds*1000;let nextProgress=began+30000;
while(performance.now()<deadline){
 stopOnFrame=false;
 const priorConsole=consoleText,retiredAtStart=last?.processor.retired??0,continuingLevel=config.exerciseLevel&&batches>0;
 last=await C.runProcessorAsync(model,{continuous:true,instructions:1000000000,yieldEvery:1024,
  budgetMs:Math.max(1,Math.min(600000,deadline-performance.now())),asset,shouldPause:()=>stopOnFrame,
  ...(manifest.clockService===11?{guestNow:()=>activeMs}:{}),
  ...(kernel?{kernel}:{}),
  ...(config.geometryHz?{geometryHz:config.geometryHz,onGeometryPhase:event=>{
   const at=performance.now();assert.equal(event.verified,true);assert.equal(event.scene.geometry.count,config.shape.points);
   assert.equal(event.scene.geometry.clouds,9);assert.ok(event.pagedSample.positions.length<=256*3);
   publicationEvents++;publicationPoints+=event.scene.geometry.count;publicationSamples+=event.pagedSample.positions.length/3;
   publicationObserverMs+=performance.now()-at;
  }}:{}),
  ...(config.exerciseLevel?{inputEvents:slots=>{const events=pendingKeys.splice(0,slots);scriptedInputEvents+=events.length;return events;}}:{}),
  onFrame:frame=>{const at=performance.now();if(continuingLevel)levelFrame(frame);else{frameTime();stopOnFrame=true;}activeMs+=config.frameMs;frameObserverMs+=performance.now()-at;},onConsole:text=>{consoleText=(priorConsole+text).slice(-1024);},
  onProgress:event=>{if(pendingFrameRetirement>=0){frameRetirements[pendingFrameRetirement]=retiredAtStart+event.retiredInstructions;pendingFrameRetirement=-1;}
   if(performance.now()>=nextProgress){
   console.log('GG_DOOM_PROGRESS:'+JSON.stringify({elapsedSeconds:Math.round((performance.now()-began)/1000),retired:retiredAtStart+event.retiredInstructions,
    frames,consoleTail:consoleText.slice(-256)}));nextProgress=performance.now()+30000;
  }}});
 model=last.model;batches++;totalKernelMs+=last.receipt?.kernelMs??0;consoleText=(priorConsole+(last.console??'')).slice(-1024);
 if(last.trapCode)break;
 if(last.frame){
  if(!continuingLevel)frames++;lastFrame=hash(last.frame.pixels);if(!firstFrame){firstFrame=lastFrame;
   assert.equal(firstFrame,config.expectedFirstHash,'first Doom frame must match the ordinary-RAM diagnostic oracle');}
  const colors=new Set();for(let i=0;i<last.frame.pixels.length;i+=4){const p=last.frame.pixels;colors.add((p[i]<<16)|(p[i+1]<<8)|p[i+2]);if(colors.size>1)break;}
  nonuniform=nonuniform||colors.size>1;
  assert.equal(last.frame.width,320);assert.equal(last.frame.height,200);assert.equal(last.frame.pixels.length,256000);
  assert.deepEqual(C.readGuestFrame(model).pixels,last.frame.pixels,'frame must be read from actual coordinate indices/palette or RGBA RAM');
  if(config.frameExport&&(!config.exerciseLevel&&frames===1||config.exerciseLevel&&frames===targetFrames))console.log('GG_DOOM_FRAME:'+Buffer.from(last.frame.pixels).toString('base64'));
  if(config.exerciseLevel){
   if(frames===1){
    if(config.firstCheckpointPath)checkpointFirst=await checkpoint(model,config.firstCheckpointPath);
    pendingKeys.push({key:13,pressed:true},{key:13,pressed:false});keyEnqueued=true;continue;
   }
   keyConsumed=C.inspectProcessor(model).devices[3]===0;
   if(frames>=targetFrames)break;
   continue;
  }
  if(config.firstFrameOnly&&nonuniform)break;
  if(!keyEnqueued){model=C.enqueueGuestInputs(model,[{key:13,pressed:true},{key:13,pressed:false}]);keyEnqueued=true;keyAfterFrames=frames;}
  else{keyConsumed=C.inspectProcessor(model).devices[3]===0;if(keyConsumed&&nonuniform&&frames>keyAfterFrames)break;}
 }
 if(performance.now()>=nextProgress){
  console.log('GG_DOOM_PROGRESS:'+JSON.stringify({elapsedSeconds:Math.round((performance.now()-began)/1000),retired:last.processor.retired,
   pc:last.pc,frames,allocatedPages:last.pagedMemory?.allocatedPages,consoleTail:consoleText.slice(-256)}));nextProgress=performance.now()+30000;
 }
}
const after=C.inspect(model);assert.deepEqual(after.words.slice(0,neural.length),neural,'Doom cannot overwrite the learned model');
assert.equal(sourceHash(initial),beforeHash,'probe source must remain unchanged');
const deviceWords=C.inspectProcessor(model).devices,rasterCount=at=>deviceWords[at]+65536*deviceWords[at+1]+4294967296*deviceWords[at+2];
let checkpointQa=null;
if(config.checkpointPath&&frames&&nonuniform){
 checkpointFinal=await checkpoint(model,config.checkpointPath);checkpointQa={first:checkpointFirst,final:checkpointFinal};
}
const levelPassed=frames===targetFrames&&levelFinalHash===levelHash&&movementBeforeHash!==movementAfterHash&&keyConsumed&&scriptedInputEvents===10
 &&(!config.steadyFrames||lastFrame===config.expectedSteadyHash);
const elapsedMs=performance.now()-began,status=frames&&nonuniform&&(config.exerciseLevel?levelPassed:config.firstFrameOnly||keyConsumed)?'PASS':last?.trapCode?'TRAP':'INCOMPLETE';
const frameSpanMs=firstFrameAt!==null&&lastFrameAt!==null?lastFrameAt-firstFrameAt:0,
 streamFrameHz=frames>1&&frameSpanMs>0?(frames-1)*1000/frameSpanMs:0;
console.log('GG_DOOM_RESULT:'+JSON.stringify({status,realGuest:true,secondsLimit:config.seconds,batches,retired:last?.processor.retired??0,
 elapsedMs,instructionsPerSecond:last?.processor.retired?last.processor.retired*1000/elapsedMs:0,frames,nonuniform,keyEnqueued,keyConsumed,
 frameSpanMs,streamFrameHz,endToEndFrameHz:elapsedMs?frames*1000/elapsedMs:0,
 frameTimingScope:'Frame callback cadence; includes any checkpoint gap between frames, excludes final model export/admission. End-to-end includes startup and final admission.',
 steady:config.steadyFrames?steadyWindow(frameTimes,frameRetirements,config.warmupFrames):null,warmupFrames:config.warmupFrames,
 firstFrameHash:firstFrame,lastFrameHash:lastFrame,frameChanged:firstFrame!==null&&lastFrame!==firstFrame,
 trapCode:last?.trapCode??0,trapValue:last?.trapValue??0,pc:last?.pc??manifest.entry,pagedMemory:last?.pagedMemory??null,receipt:last?.receipt??null,
 consoleTail:consoleText,sourceUnchanged:true,neuralWordsPreserved:true,mainActions:0,nativeModelWrites:0,
 backend:last?.receipt?.backend??'js-xyz',checkpointQa,levelPassed,scriptedInputEvents,movementBeforeHash,movementAfterHash,
 rasterPixels:rasterCount(82),rasterCalls:rasterCount(85),
 fixture:config.shape,publication:{targetHz:config.geometryHz,events:publicationEvents,primaryPoints:publicationPoints,
  sampledRamPoints:publicationSamples,observerMs:publicationObserverMs,
  scope:'Actual compiled-kernel publication producer plus minimal checked callback; no Three.js draw, browser canvas upload or Qt composition.'},
 hostTiming:{kernelMs:totalKernelMs,nonKernelElapsedMs:Math.max(0,elapsedMs-totalKernelMs),frameObserverMs,
  scope:'Kernel time summed across actual batches. Remainder includes coordinate frame read/palette expansion, cooperative waits, publication, setup/export/admission and oracle callbacks; these subcosts are not individually attributed.'},
 sourceIdentity:{imageSha256:manifest.sha256,kernelSha256:kernel?hash(kernel):null,
  rasterABI:manifest.rasterABI??null,hidden:config.shape.hidden,context:config.shape.context,points:config.shape.points},
 expectedFirstFrameHash:config.expectedFirstHash,expectedLevelFrameHash:config.expectedLevelHash,
 expectedSteadyFrameHash:config.expectedSteadyHash,
 purpose:config.exerciseLevel?'real-E1M1-movement'+(config.checkpointQa?'-and-checkpoint-QA':''):config.firstFrameOnly?'headless-first-frame-visual-QA':'two-frame-input-proof',
 scope:'Actual guest instructions and coordinate RAM; headless, no render/GPU/throughput-parity claim.'}));
if(status!=='PASS')process.exitCode=status==='TRAP'?2:3;
"""
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
        checkpoint=scratch.path/'doom-pause.ggmodel'
        first_checkpoint=scratch.path/'doom-first-pause.ggmodel'
        config={'seconds':seconds,'asset':str(asset),'guestRoot':str(selected_guest).replace('\\','/'),'shape':shape,'geometryHz':geometry_hz,
                'kernel':str(selected_guest/'geometry_cpu.wasm') if (selected_guest/'geometry_cpu.wasm').is_file() else None,
                'expectedFirstHash':expected_first_hash,'expectedLevelHash':expected_level_hash,
                'firstFrameOnly':bool(first_frame_only),'frameExport':frame_png is not None,'checkpointPath':str(checkpoint) if checkpoint_qa else None,
                'exerciseLevel':bool(exercise_level),'firstCheckpointPath':str(first_checkpoint) if checkpoint_qa and exercise_level else None,
                'steadyFrames':steady_frames,'expectedSteadyHash':expected_steady_hash,'warmupFrames':warmup_frames,'frameMs':frame_ms}
        # stdout streams bounded progress/results; no raw model data is printed.
        result=subprocess.run([NODE,'--input-type=module'],input=source.replace('FRAME_WINDOW_HELPER',FRAME_WINDOW_JS).replace('CONFIG',json.dumps(config)),cwd=ROOT,env=env,
                              text=True,encoding='utf-8',timeout=seconds+90,capture_output=frame_png is not None)
        if frame_png is not None:
            from PIL import Image
            captured=None
            for line in result.stdout.splitlines():
                if line.startswith('GG_DOOM_FRAME:'):
                    if captured is not None:raise RuntimeError('Only one canonical evidence frame is permitted')
                    pixels=base64.b64decode(line[len('GG_DOOM_FRAME:'):],validate=True)
                    if len(pixels)!=256000:raise RuntimeError('Doom evidence frame size invalid')
                    output=io.BytesIO();Image.frombytes('RGBA',(320,200),pixels).save(output,format='PNG',compress_level=9)
                    captured=output.getvalue()
                    if len(captured)>1024**2:raise RuntimeError('Doom evidence image exceeds its explicit budget')
                else:print(line)
            if result.stderr:print(result.stderr,file=sys.stderr)
            if captured is not None:
                frame_png=Path(frame_png).resolve();frame_png.parent.mkdir(parents=True,exist_ok=True);frame_png.write_bytes(captured)
                print('GG_DOOM_IMAGE:'+json.dumps({'path':str(frame_png),'bytes':len(captured),'width':320,'height':200,'source':'actual-coordinate-RAM-headless-frame'}))
        if checkpoint_qa and (checkpoint.is_file() or first_checkpoint.is_file()):
            from backend.game_engine_model_store import ModelStore,validate_model_file
            if first_checkpoint.is_file():
                t=time.monotonic();first=validate_model_file(first_checkpoint.read_bytes())
                print('GG_DOOM_FIRST_NATIVE_ADMISSION:'+json.dumps({'status':'PASS','bytes':first['bytes'],'allocatedPages':first['allocatedPages'],'elapsedMs':(time.monotonic()-t)*1000}))
            selected=checkpoint if checkpoint.is_file() else first_checkpoint
            t=time.monotonic();raw=selected.read_bytes();admitted=validate_model_file(raw);native_ms=(time.monotonic()-t)*1000
            if admitted.get('kind')!='geometric' or not admitted.get('pagedMemory'):raise RuntimeError('Real Doom native admission did not inspect coordinate pages')
            store=ModelStore(scratch.path/'models')
            t=time.monotonic();saved=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode('ascii')}));save_ms=(time.monotonic()-t)*1000
            if saved.get('status')!='PASS':raise RuntimeError('Real Doom temporary native checkpoint save failed: '+str(saved.get('error')))
            t=time.monotonic();loaded=store.request('model-load','geometric-checkpoint');load_ms=(time.monotonic()-t)*1000
            if loaded.get('status')!='PASS' or base64.b64decode(loaded['file'])!=raw:raise RuntimeError('Real Doom native reload differed')
            print('GG_DOOM_NATIVE_CHECKPOINT:'+json.dumps({'status':'PASS','bytes':len(raw),'allocatedPages':admitted['allocatedPages'],
                  'nativeAdmission':True,'exactNativeReload':True,'fixtureOnly':True,'userModelWrites':0,'nativeAdmissionMs':native_ms,'saveMs':save_ms,'loadMs':load_ms}))
        reclaimed=scratch.check_budget()['artifact_bytes']
    print('GG_DOOM_CLEANUP:'+json.dumps({'ownedScratchCleaned':not scratch.path.exists(),'ownedScratchBytesReclaimed':reclaimed}))
    if result.returncode:
        raise RuntimeError('Real guest probe stopped with an explicit failure or incomplete result')


def reference_probe(seconds=120, *, frames=1, preview=False, guest_root=None, verify_indexed=False,profile=False,warmup_frames=60,clock_symbols=None,frame_ms=1000/60):
    """Ordinary-RAM diagnostic oracle, never an application execution path.

    It shares the stateless ISA decoder, so is not independent ISA validation.
    It isolates guest startup/clock behavior from coordinate observation cost.
    """
    from backend.application_paths import STATE_ROOT
    if not NODE or not isinstance(seconds,int) or not 1<=seconds<=120:
        raise ValueError('Installed Node and reference duration 1..120 required')
    if not isinstance(frame_ms,(int,float)) or isinstance(frame_ms,bool) or not 1<=frame_ms<=100:
        raise ValueError('Injected frame interval must be1..100ms')
    if type(frames) is not int or not 1<=frames<=180:raise ValueError('Reference frames must be 1..180')
    if type(warmup_frames) is not int or not 60<=warmup_frames<=180:raise ValueError('Warmup frames must be60..180')
    if type(profile) is not bool or profile and frames<warmup_frames+2:raise ValueError('Reference profile requires at least two post-warmup frames')
    clock_binding=None
    if clock_symbols is not None:
        if frames<61:raise ValueError('Clock audit requires at least61 frames')
        clock_binding=json.loads(Path(clock_symbols).read_text(encoding='utf-8'))
        if not isinstance(clock_binding,dict) or not isinstance(clock_binding.get('symbols'),dict):raise ValueError('Bound clock-symbol metadata required')
    asset=STATE_ROOT/'geometric-guest-assets'/'doom1.wad'
    source=r"""
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {step} from './qml/components/engine/RelationCloudRiscV.js';
FRAME_WINDOW_HELPER
CLOCK_AUDIT_HELPER
const config=CONFIG,m=JSON.parse(await readFile(config.guestRoot+'/doom.json','utf8')),
 image=Uint8Array.from(await readFile(config.guestRoot+'/doom.bin')),asset=Uint8Array.from(await readFile(config.asset)),
 hash=bytes=>createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(image),m.sha256);assert.equal(hash(asset),m.assetSha256);assert.equal(asset.length,m.assetBytes);
const ram=new Uint8Array(m.ramBytes),registers=new Uint32Array(32);ram.set(image,m.loadAddress);registers[2]=ram.length-16;
let pc=m.entry,retired=0,clockOffset=0,consoleText='',frame=null,trapCode=0,trapValue=0,exitCode=null,yields=0,frameCount=0,framePixels=null,
 rasterPixels=0,rasterCalls=0,activeMs=0;
const stages=[],frameHashes=[],pendingKeys=[],began=performance.now(),deadline=began+config.seconds*1000,limit=config.frames>1?200000000:50000000;
const frameTimes=[],frameRetirements=[],opcodeCounts=new Uint32Array(128),ecallCounts=new Uint32Array(17),
 pcCounts=config.profile?new Uint32Array(ram.length/4):null;
let profiledInstructions=0;
const clockAudit=createClockAudit(config,m,ram);
const inside=(at,length)=>Number.isInteger(length)&&length>=0&&at<=ram.length-length;
function raster(service,pointer){
 const column=service===9,size=column?24:32;assert.ok(inside(pointer,size));
 const descriptor=new DataView(ram.buffer,pointer,size),f=Array.from({length:size/4},(_,i)=>descriptor.getUint32(i*4,true)),
  [dst,count,src,map]=f;assert.ok(count<=(column?200:320));
 assert.ok(rasterPixels<=2**48-1-count&&rasterCalls<2**48-1);
 if(count){assert.ok(inside(src,column?128:4096)&&inside(map,256)&&inside(dst,column?(count-1)*320+1:count));
  let x=f[4],y=f[5];for(let i=0;i<count;i++){
   const index=column?(x>>16)&127:((y>>10)&4032)+((x>>16)&63);
   ram[dst+(column?i*320:i)]=ram[map+ram[src+index]];
   x=(x+f[column?5:6])>>>0;if(!column)y=(y+f[7])>>>0;
  }
 }
 rasterPixels+=count;rasterCalls++;return count;
}
while(retired<limit){
 if(retired%10000===0&&performance.now()>=deadline)break;
 const profiling=config.profile&&frameCount>=config.warmupFrames;
 if(profiling){profiledInstructions++;opcodeCounts[(ram[pc]??0)&127]++;
  if(!(pc&3)&&pc<ram.length)pcCounts[pc>>>2]++;}
 const transition=step({pc,registers,ramBytes:ram.length,read8:at=>ram[at]},{isa:'rv32im',unaligned:true});
 if(transition.ecall){
  const service=registers[17],a=registers[10],b=registers[11],c=registers[12],d=registers[13];let value=0;
  if(profiling)ecallCounts[service<16?service:16]++;
  if(service===0)yields++;
  else if(service===1){exitCode=a;trapCode=1;break;}
  else if(service===2){
   const format=registers[14],palette=registers[15];
   assert.ok(b===320&&c===200&&d===(format===1?320:1280)&&(format===0||format===1)&&inside(a,d*c));
   let pixels=ram.subarray(a,a+d*c);
   if(format===1){assert.ok(inside(palette,768));const indexed=pixels;pixels=new Uint8Array(b*c*4);
    for(let i=0;i<b*c;i++){const color=palette+indexed[i]*3,at=i*4;pixels[at]=ram[color];pixels[at+1]=ram[color+1];pixels[at+2]=ram[color+2];pixels[at+3]=255;}}
   const colors=new Set();for(let i=0;i<pixels.length;i+=4){colors.add((pixels[i]<<16)|(pixels[i+1]<<8)|pixels[i+2]);if(colors.size>1)break;}
   frame={width:b,height:c,rgbaBytes:pixels.length,sha256:hash(pixels),nonuniform:colors.size>1,retiredAtFrame:retired};
   frameCount++;frameHashes.push(frame.sha256);framePixels=pixels;clockAudit?.frame(activeMs);
   assert.ok(frameTimes.length<180,'bounded reference frame timing storage');frameTimes.push(performance.now());frameRetirements.push(retired+1);
   if(config.frames>1){
    if(frameCount<=4)pendingKeys.push((0x80010000|13)>>>0,(0x80000000|13)>>>0);
    if(frameCount===(config.frames>=config.warmupFrames?config.warmupFrames-5:config.frames-5))pendingKeys.push((0x80010000|173)>>>0);
    if(frameCount===(config.frames>=config.warmupFrames?config.warmupFrames-1:config.frames-1))pendingKeys.push((0x80000000|173)>>>0);
   }
   activeMs+=config.frameMs;
  }else if(service===3)value=(Math.floor(retired*1000/m.clockHz)+clockOffset)>>>0;
  else if(service===4)value=pendingKeys.shift()??0;
  else if(service===5){
   assert.ok(b<=4096&&inside(a,b));const text=new TextDecoder().decode(ram.subarray(a,a+b));consoleText=(consoleText+text).slice(-1024);
   if(stages.length<32&&/V_Init:|M_LoadDefaults:|Z_Init:|W_Init:|M_Init:|R_Init:|P_Init:|I_Init:|D_CheckNetGame:|S_Init:|HU_Init:|ST_Init:/.test(text))stages.push({text:text.trim().slice(0,100),retired});value=b;
  }else if(service===6){assert.ok(c<=1024*1024&&inside(b,c));value=Math.min(c,Math.max(0,asset.length-a));ram.set(asset.subarray(a,a+value),b);}
  else if(service===7)value=asset.length;
  else if(service===8){assert.ok(a<=60000);clockOffset=(clockOffset+a)>>>0;yields++;}
  else if(service===9||service===10)value=raster(service,a);
  else if(service===11)value=Math.floor(activeMs)>>>0;
  else{trapCode=9;trapValue=service;break;}
  transition.trapCode=0;transition.retired=true;transition.nextPC=pc+4;transition.destination=10;transition.result=value>>>0;
 }
 if(transition.trapCode){trapCode=transition.trapCode;trapValue=transition.trapValue;break;}
 if(transition.destination>0)registers[transition.destination]=transition.result;
 if(transition.store){const {address,width,value}=transition.store;for(let i=0;i<width;i++)ram[address+i]=(value>>>(i*8))&255;}
 pc=transition.nextPC;retired++;
 if(frameCount>=config.frames)break;
}
const status=frameCount>=config.frames&&frame?.nonuniform?'PASS':trapCode?'TRAP':'INCOMPLETE';
let profile=null;
if(config.profile){
 const top=[];for(let word=0;word<pcCounts.length;word++)if(pcCounts[word])top.push({pc:word*4,count:pcCounts[word]});
 top.sort((a,b)=>b.count-a.count||a.pc-b.pc);
 profile={warmupFrames:config.warmupFrames,completedFrames:Math.max(0,frameCount-config.warmupFrames),attemptedInstructions:profiledInstructions,
  pcHistogramBytes:pcCounts.byteLength,distinctPCs:top.length,topPCs:top.slice(0,64),
  opcodes:Array.from(opcodeCounts,(count,opcode)=>({opcode,count})).filter(row=>row.count).sort((a,b)=>b.count-a.count),
  ecalls:Array.from(ecallCounts,(count,service)=>({service:service===16?'other':service,count})).filter(row=>row.count)};
 if(status==='PASS')assert.equal(profiledInstructions,retired-frameRetirements[config.warmupFrames-1],'profiled retired instructions must exactly cover the post-warmup window');
}
if(config.verifyIndexed)assert.ok(consoleText.includes('GG_INDEXED_PRESENT_VERIFY: PASS'),'actual upstream RGBA comparison did not pass');
console.log('GG_DOOM_REFERENCE:'+JSON.stringify({status,testOnlyOrdinaryRam:true,independentIsaOracle:false,coordinateExecution:false,
 retired,pc,trapCode,trapValue,exitCode,frame,frames:frameCount,frameHashes,yields,stages,consoleTail:consoleText,clockMs:Math.floor(retired*1000/m.clockHz)+clockOffset,
 elapsedMs:performance.now()-began,secondsLimit:config.seconds,instructionsLimit:limit,rasterPixels,rasterCalls,
 steady:config.frames>config.warmupFrames?steadyWindow(frameTimes,frameRetirements,config.warmupFrames):null,profile,warmupFrames:config.warmupFrames,
 clockAudit:clockAudit?.result()??null,
 sourceIdentity:{imageSha256:m.sha256,kernelSha256:m.kernelSha256??null,rasterABI:m.rasterABI??null},
 scope:'Guest startup/clock diagnostic with the same stateless decoder. Concurrent wall time is not a geometry speed comparison.'}));
if(config.preview&&framePixels)console.log('GG_DOOM_REFERENCE_FRAME:'+Buffer.from(framePixels).toString('base64'));
if(status!=='PASS')process.exitCode=status==='TRAP'?2:3;
""".replace('FRAME_WINDOW_HELPER',FRAME_WINDOW_JS).replace('CLOCK_AUDIT_HELPER',CLOCK_AUDIT_JS).replace('CONFIG',json.dumps({'seconds':seconds,'asset':str(asset),'frames':frames,'preview':bool(preview),
                               'guestRoot':str(Path(guest_root or GUEST).resolve()).replace('\\','/'),'verifyIndexed':bool(verify_indexed),'profile':profile,
                               'warmupFrames':warmup_frames,'frameMs':frame_ms,'clockSymbols':clock_binding}))
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
        result=subprocess.run([NODE,'--input-type=module'],input=source,cwd=ROOT,env=env,
                              text=True,encoding='utf-8',timeout=seconds+15,capture_output=preview)
        if preview:
            from PIL import Image
            data=None;summary=None
            for line in result.stdout.splitlines():
                if line.startswith('GG_DOOM_REFERENCE_FRAME:'):
                    pixels=base64.b64decode(line[len('GG_DOOM_REFERENCE_FRAME:'):],validate=True)
                    if len(pixels)!=256000:raise RuntimeError('Reference image dimensions invalid')
                    output=io.BytesIO();Image.frombytes('RGBA',(320,200),pixels).convert('RGB').quantize(colors=256).save(output,format='PNG')
                    data=base64.b64encode(output.getvalue()).decode('ascii')
                elif line.startswith('GG_DOOM_REFERENCE:'):summary=json.loads(line[len('GG_DOOM_REFERENCE:'):])
            if result.stderr:print(result.stderr[-8000:],file=sys.stderr)
            print('GG_DOOM_REFERENCE_PREVIEW:'+json.dumps({'summary':summary,'image':'data:image/png;base64,'+data if data else None}))
        reclaimed=scratch.check_budget()['artifact_bytes']
    print('GG_DOOM_REFERENCE_CLEANUP:'+json.dumps({'ownedScratchCleaned':not scratch.path.exists(),'ownedScratchBytesReclaimed':reclaimed}))
    if result.returncode:
        raise RuntimeError('Reference diagnostic failed or reached its explicit execution bound')


if __name__=='__main__':
    if '--doom-probe' in sys.argv or '--reference-doom-probe' in sys.argv:
        parser=argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--doom-probe',action='store_true')
        parser.add_argument('--reference-doom-probe',action='store_true')
        parser.add_argument('--seconds',type=int)
        parser.add_argument('--frame-png',type=Path)
        parser.add_argument('--first-frame-only',action='store_true')
        parser.add_argument('--checkpoint-qa',action='store_true')
        parser.add_argument('--exercise-level',action='store_true')
        parser.add_argument('--reference-frames',type=int,default=1)
        parser.add_argument('--reference-preview',action='store_true')
        parser.add_argument('--guest-root',type=Path)
        parser.add_argument('--expected-first-hash')
        parser.add_argument('--expected-level-hash')
        parser.add_argument('--verify-indexed',action='store_true')
        parser.add_argument('--hidden',type=int,default=16)
        parser.add_argument('--context',type=int,default=4)
        parser.add_argument('--points-per-cloud',type=int,help='Exact nine-sphere preset; default keeps256 or expands to fit the guest.')
        parser.add_argument('--geometry-hz',type=int,default=0,help='0 disables publication;1..120 measures the real publication producer and a minimal checked observer, not full UI rendering.')
        parser.add_argument('--steady-frames',type=int,default=0)
        parser.add_argument('--expected-steady-hash')
        parser.add_argument('--profile',action='store_true',help='Bounded ordinary-RAM opcode/ecall/hot-PC profile after the warmup frames')
        parser.add_argument('--warmup-frames',type=int,default=60)
        parser.add_argument('--frame-ms',type=float,default=1000/60,help='Deterministic active-clock fixture interval; not real-time throughput')
        parser.add_argument('--clock-symbols',type=Path,help='Optional reference-only guest clock audit with image-bound ELF object addresses')
        args=parser.parse_args()
        if args.doom_probe==args.reference_doom_probe:
            parser.error('Choose one explicit probe')
        if args.reference_doom_probe:
            if args.frame_png or args.first_frame_only or args.checkpoint_qa or args.exercise_level:parser.error('Visual/checkpoint QA belongs to the actual geometric probe')
            if args.steady_frames or args.expected_steady_hash:parser.error('Reference uses --reference-frames for its full frame count')
            if args.context!=4 or args.points_per_cloud is not None or args.geometry_hz:parser.error('Geometric shape/publication options belong to --doom-probe')
            reference_probe(args.seconds if args.seconds is not None else 120,frames=args.reference_frames,preview=args.reference_preview,
                            guest_root=args.guest_root,verify_indexed=args.verify_indexed,profile=args.profile,warmup_frames=args.warmup_frames,clock_symbols=args.clock_symbols,frame_ms=args.frame_ms)
        else:
            if args.profile or args.clock_symbols:parser.error('Opcode/PC profile and clock audit are ordinary-RAM diagnostics only')
            if args.first_frame_only and args.exercise_level:parser.error('First-frame-only and level exercise are different scopes')
            doom_probe(args.seconds if args.seconds is not None else 600,frame_png=args.frame_png,first_frame_only=args.first_frame_only,
                       checkpoint_qa=args.checkpoint_qa,exercise_level=args.exercise_level,guest_root=args.guest_root,
                       expected_first_hash=args.expected_first_hash,expected_level_hash=args.expected_level_hash,hidden=args.hidden,
                       context=args.context,points_per_cloud=args.points_per_cloud,geometry_hz=args.geometry_hz,
                       steady_frames=args.steady_frames,expected_steady_hash=args.expected_steady_hash,warmup_frames=args.warmup_frames,frame_ms=args.frame_ms)
    else:
        unittest.main()
