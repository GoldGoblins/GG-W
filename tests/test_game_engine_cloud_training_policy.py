"""Bounded automatic rate search; no model, native storage or timing claims."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as P from './qml/components/engine/RelationCloudTrainingPolicy.js';
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudTrainingPolicyTests(unittest.TestCase):
    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=15)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())

    def test_live_rate_selection_uses_train_gain_and_keeps_exploring(self):
        self.run_js(r"""
const r=P.liveRates(),[a,b,c]=P.AUTOMATIC_RATES;
r.observe(0,a,1,NaN);r.observe(1,b,0,0);
assert.deepEqual(r.stats(),{trials:0,reused:0});
r.observe(0,a,1,.95);r.observe(1,b,1,.75);r.observe(2,c,1,.97);
assert.equal(r.choose(2),b);
r.observe(2,b,1,2);
assert.equal(r.choose(2),c);
r.observe(2,c,1,.99);
assert.equal(r.choose(2),a);
assert.deepEqual(r.stats(),{trials:5,reused:1});
""")

    def test_coarse_to_fine_search_keeps_only_two_bounded_counters_and_never_ends_on_rejection(self):
        self.run_js(r"""
const initial=P.initialSampling(),snapshot=JSON.stringify(initial),states=[];let state=initial;
for(let i=0;i<11;i++){states.push([P.selectLearningRate(state),state.sampleRound]);state=P.rejectedSampling(state);}
assert.deepEqual(states,[[.1,0],[.05,0],[.2,0],[.025,0],[.0125,1],[.00625,2],[.003125,3],[.0015625,4],[.00078125,5],[.0125,6],[.00625,7]]);
assert.equal(JSON.stringify(initial),snapshot);assert.equal(P.samplingPhase(initial),'COARSE');assert.equal(P.samplingPhase(state),'FINE');
const bytes=JSON.stringify(P.AUTOMATIC_RATES);
for(let i=0;i<5000;i++){
 const next=P.rejectedSampling(state);assert.notEqual(next,state);
 assert.deepEqual(Object.keys(next).sort(),['rateIndex','sampleRound']);assert.equal(next.sampleRound,state.sampleRound+1);
 assert.ok(next.rateIndex>=4&&next.rateIndex<=8);state=next;
}
assert.equal(P.AUTOMATIC_RATES.length,9);assert.equal(Object.isFrozen(P.AUTOMATIC_RATES),true);assert.equal(JSON.stringify(P.AUTOMATIC_RATES),bytes);
assert.throws(()=>{P.AUTOMATIC_RATES.push(.0001);},TypeError);
""")

    def test_acceptance_preserves_fine_rates_while_fixed_rates_keep_the_existing_floor_and_sampling(self):
        self.run_js(r"""
for(let index=0;index<P.AUTOMATIC_RATES.length;index++){
 const state={rateIndex:index,sampleRound:7},before=JSON.stringify(state);
 assert.deepEqual(P.acceptedSampling(state),{rateIndex:index>=4?index:0,sampleRound:0});
 assert.deepEqual(P.acceptedSampling(state,true),{rateIndex:0,sampleRound:0});
 assert.deepEqual(P.rejectedSampling(state,true),{rateIndex:0,sampleRound:8});
 assert.equal(P.selectLearningRate(state,.025),.025);assert.equal(P.selectLearningRate(state,.001),.001);
 assert.equal(JSON.stringify(state),before);
}
assert.equal(P.selectLearningRate({rateIndex:8,sampleRound:0}),.00078125);
for(const value of [.00078125,0,-1,1.1,NaN,Infinity,-Infinity,null,'0.025'])assert.throws(()=>P.selectLearningRate(P.initialSampling(),value),/GEOMETRIC_RATE_INVALID/);
assert.deepEqual(P.initialSampling(),{rateIndex:0,sampleRound:0},'fresh material must restart coarse search');
""")

    def test_invalid_indices_counters_and_counter_exhaustion_fail_before_silent_wrap(self):
        self.run_js(r"""
for(const rateIndex of [NaN,Infinity,-Infinity,-1,.5,9,2**32]){
 for(const fn of [P.selectLearningRate,P.samplingPhase,P.rejectedSampling,P.acceptedSampling])assert.throws(()=>fn({rateIndex,sampleRound:0}),/GEOMETRIC_RATE_INDEX_INVALID/);
}
for(const sampleRound of [NaN,Infinity,-Infinity,-1,.5,2**32]){
 for(const fn of [P.selectLearningRate,P.samplingPhase,P.rejectedSampling,P.acceptedSampling])assert.throws(()=>fn({rateIndex:0,sampleRound}),/GEOMETRIC_SAMPLE_ROUND_INVALID/);
}
for(const rateIndex of [3,4,8])assert.throws(()=>P.rejectedSampling({rateIndex,sampleRound:0xffffffff}),/GEOMETRIC_SAMPLE_ROUND_EXHAUSTED/);
assert.throws(()=>P.rejectedSampling({rateIndex:0,sampleRound:0xffffffff},true),/GEOMETRIC_SAMPLE_ROUND_EXHAUSTED/);
assert.deepEqual(P.rejectedSampling({rateIndex:2,sampleRound:0xffffffff}),{rateIndex:3,sampleRound:0xffffffff});
assert.deepEqual(P.acceptedSampling({rateIndex:8,sampleRound:0xffffffff}),{rateIndex:8,sampleRound:0});
assert.throws(()=>P.rejectedSampling(P.initialSampling(),1),/GEOMETRIC_RATE_MODE_INVALID/);
assert.throws(()=>P.acceptedSampling(P.initialSampling(),'fixed'),/GEOMETRIC_RATE_MODE_INVALID/);
""")

    def test_growth_tries_one_two_four_eight_neurons_one_candidate_at_a_time(self):
        self.run_js(r"""
assert.deepEqual(Array.from({length:9},(_,i)=>P.selectGrowthStep(i)),[1,2,4,8,1,2,4,8,1]);
for(let i=0;i<5000;i++)assert.equal(P.selectGrowthStep(i),[1,2,4,8][i%4]);
assert.equal(P.selectGrowthStep(0xffffffff),8);assert.equal(Object.isFrozen(P.AUTOMATIC_GROWTH),true);assert.equal(P.AUTOMATIC_GROWTH.length,4);
for(const index of [NaN,Infinity,-Infinity,-1,.5,2**32,null,'1'])assert.throws(()=>P.selectGrowthStep(index),/GEOMETRIC_GROWTH_ATTEMPT_INVALID/);
""")

    def test_causal_growth_uses_actual_starts_instead_of_the_stalled_round_mask(self):
        self.run_js(r"""
let state=P.initialCausalSearch();const first=state,actual=[];
for(let pass=1;pass<=37;pass+=4){
 // This real rejection cadence previously selected norm recovery forever,
 // consuming the diverse slots while overriding every plan to FFN+1.
 const snapshot=JSON.stringify(state),plan=P.planCausalGrowth(state,{ffn:76});
 for(let preview=0;preview<20;preview++)assert.deepEqual(P.planCausalGrowth(state,{ffn:76}),plan);
 assert.equal(JSON.stringify(state),snapshot);assert.ok(Object.isFrozen(plan));
 actual.push([pass,plan.kind,plan.add]);state=P.causalGrowthStarted(state,plan);
 assert.throws(()=>P.causalGrowthStarted(state,plan),/GEOMETRIC_CAUSAL_GROWTH_PLAN_STALE/);
}
assert.deepEqual(actual.map(row=>row.slice(1)),[['ffn',1],['ffn',2],['ffn',4],['ffn',8],['layer',1],
 ['ffn',1],['ffn',2],['ffn',4],['ffn',8],['layer',1]]);
assert.deepEqual(first,{growthAttempt:0,growthCursor:0,strategyAttempt:0});
assert.deepEqual(state,{growthAttempt:10,growthCursor:0,strategyAttempt:0});
assert.equal(Object.isFrozen(P.CAUSAL_GROWTH_CYCLE),true);
assert.ok(P.CAUSAL_GROWTH_CYCLE.every(Object.isFrozen));
""")

    def test_causal_capacity_hints_do_not_consume_attempts_and_started_plans_bind_current_counters(self):
        self.run_js(r"""
let state=P.initialCausalSearch();const feasible=[false,false,true,false,false],snapshot=JSON.stringify(state),
 plan=P.planCausalGrowth(state,{feasible,ffn:76});
assert.equal(plan.cycleIndex,2);assert.equal(plan.add,4);assert.equal(plan.attempt,0);
assert.equal(P.planCausalGrowth(state,{feasible:[false,false,false,false,false],ffn:76}),null);
assert.equal(JSON.stringify(state),snapshot);assert.deepEqual(feasible,[false,false,true,false,false]);
assert.throws(()=>P.causalGrowthStarted(state,{...plan,add:8}),/GEOMETRIC_CAUSAL_GROWTH_PLAN_STALE/);
const request=P.planCausalRequest(state,{balanced:true,factorized:true,stalled:8});
state=P.causalRequestStarted(state,request);state=P.causalGrowthStarted(state,plan);
assert.deepEqual(state,{growthAttempt:1,growthCursor:3,strategyAttempt:1},'a concurrent control start must survive the growth acknowledgement');
assert.throws(()=>P.causalRequestStarted(state,request),/GEOMETRIC_CAUSAL_REQUEST_PLAN_STALE/);
const atWidthLimit=P.planCausalGrowth(P.initialCausalSearch(),{ffn:4096});
assert.equal(atWidthLimit.kind,'layer');assert.equal(atWidthLimit.attempt,0);
""")

    def test_causal_request_cycle_rotates_full_and_long_trials_across_round_residues(self):
        self.run_js(r"""
let state=P.initialCausalSearch();const fullResidues=new Set(),longResidues=new Set(),first=state;
for(let i=0;i<64;i++){
 const plan=P.planCausalRequest(state,{balanced:true,factorized:true,stalled:8}),snapshot=JSON.stringify(state);
 assert.deepEqual(P.planCausalRequest(state,{balanced:true,factorized:true,stalled:8}),plan);
 assert.equal(JSON.stringify(state),snapshot);assert.ok(Object.isFrozen(plan));
 if(plan.gradientMask==='all'){fullResidues.add(i%8);assert.equal(plan.trialSteps,4);}
 if(plan.trialSteps===2)longResidues.add(i%8);
 state=P.causalRequestStarted(state,plan);
}
assert.deepEqual([...fullResidues].sort(),[0,1,2,3,4,5,6,7]);
assert.deepEqual([...longResidues].sort(),[0,1,2,3,4,5,6,7]);
assert.deepEqual(Object.keys(state).sort(),['growthAttempt','growthCursor','strategyAttempt']);
assert.equal(state.strategyAttempt,64);assert.deepEqual(first,P.initialCausalSearch());
for(let i=0;i<64;i++){
 const s={...state,strategyAttempt:i};
 assert.equal(P.planCausalRequest(s,{balanced:false,factorized:true,stalled:100}).trialSteps,1);
 assert.equal(P.planCausalRequest(s,{balanced:false,factorized:true,stalled:100}).gradientMask,'all');
 assert.equal(P.planCausalRequest(s,{balanced:true,factorized:true,stalled:7}).trialSteps,1);
 assert.equal(P.planCausalRequest(s,{balanced:true,factorized:false,stalled:8}).gradientMask,'all');
}
assert.deepEqual(P.AUTOMATIC_RATES,[.1,.05,.2,.025,.0125,.00625,.003125,.0015625,.00078125]);
""")

    def test_same_source_retry_only_admits_one_promising_stalled_norm_search_with_time_for_finalization(self):
        self.run_js(r"""
const base={stalled:8,gradientMask:'norm',trainBeforeLoss:4,trainAfterLoss:3.9,beforeLoss:3.5,afterLoss:3.4,
 rejectedDomains:['geometry'],retries:0,remainingMs:101,estimatedWorkMs:60,reserveMs:40,commandWaiting:false},snapshot=JSON.stringify(base);
assert.equal(P.shouldRetryCausalControl(base),true);
for(const change of [{stalled:3},{gradientMask:'all'},{gradientMask:'norm-growth'},{trainAfterLoss:4},
 {beforeLoss:3.4},{rejectedDomains:[]},{retries:1},{retries:2},{commandWaiting:true},{remainingMs:100},{remainingMs:99}]){
 assert.equal(P.shouldRetryCausalControl({...base,...change}),false,JSON.stringify(change));
}
assert.equal(JSON.stringify(base),snapshot);assert.equal('selected' in base,false);
assert.equal('model' in base,false,'scheduling must not retain or select a candidate');
""")

    def test_causal_search_rejects_malformed_or_replayed_plans_and_never_wraps_counters(self):
        self.run_js(r"""
const state=P.initialCausalSearch();
for(const bad of [null,[],{}, {...state,growthAttempt:-1},{...state,growthCursor:5},
 {...state,strategyAttempt:2**32},{...state,history:[]}]){
 for(const fn of [s=>P.planCausalGrowth(s,{ffn:76}),s=>P.planCausalRequest(s)])assert.throws(()=>fn(bad),/GEOMETRIC_CAUSAL_SEARCH_INVALID/);
}
for(const feasible of [null,[],[true],[1,true,true,true,true],new Uint8Array(5)])
 assert.throws(()=>P.planCausalGrowth(state,{feasible,ffn:76}),/GEOMETRIC_CAUSAL_GROWTH_PLAN_INVALID/);
for(const ffn of [7,4097,NaN,null,'76'])assert.throws(()=>P.planCausalGrowth(state,{ffn}),/GEOMETRIC_CAUSAL_GROWTH_PLAN_INVALID/);
assert.throws(()=>P.planCausalGrowth({...state,growthAttempt:0xffffffff},{ffn:76}),/GEOMETRIC_CAUSAL_GROWTH_EXHAUSTED/);
assert.throws(()=>P.planCausalRequest({...state,strategyAttempt:0xffffffff}),/GEOMETRIC_CAUSAL_STRATEGY_EXHAUSTED/);
for(const settings of [{balanced:1},{factorized:null},{stalled:NaN},{stalled:-1}])
 assert.throws(()=>P.planCausalRequest(state,settings),/GEOMETRIC_CAUSAL_REQUEST_PLAN_INVALID/);
const plan=P.planCausalRequest(state,{balanced:true,factorized:true,stalled:8});
assert.throws(()=>P.causalRequestStarted(state,{...plan,trialSteps:1}),/GEOMETRIC_CAUSAL_REQUEST_PLAN_STALE/);
assert.deepEqual(P.causalRequestStarted(state,plan),{...state,strategyAttempt:1});
assert.deepEqual(P.causalRequestStarted(state,plan),{...state,strategyAttempt:1},'repeating an immutable old input cannot advance it twice');
""")

    def test_retry_rejects_invalid_metrics_units_and_domain_feedback(self):
        self.run_js(r"""
const base={stalled:8,gradientMask:'norm',trainBeforeLoss:4,trainAfterLoss:3.9,beforeLoss:3.5,afterLoss:3.4,
 rejectedDomains:['geometry'],retries:0,remainingMs:101,estimatedWorkMs:60,reserveMs:40,commandWaiting:false};
for(const change of [{stalled:-1},{gradientMask:'other'},{trainBeforeLoss:NaN},{trainAfterLoss:Infinity},{afterLoss:-1},
 {remainingMs:Infinity},{remainingMs:'101'},{estimatedWorkMs:0},{reserveMs:-1},{commandWaiting:0},
 {rejectedDomains:['unknown']},{rejectedDomains:['geometry','geometry']},{rejectedDomains:null},{retries:.5}])
 assert.throws(()=>P.shouldRetryCausalControl({...base,...change}),/GEOMETRIC_CAUSAL_RETRY_PLAN_INVALID/);
""")

    def test_recovery_skips_observed_zero_fine_rates_only_for_the_exact_head_mode(self):
        self.run_js(r"""
let state=P.initialCausalRecovery();const original=JSON.stringify(state),
 settings={round:1,rateIndex:8,gradientMask:'norm',trialSteps:1,gradientStrategy:'domain-minnorm'},
 feedback={firstRejection:'NO_TRAIN_GAIN',completedSteps:1,zeroUpdateSteps:1,changedCoefficients:0,trainBeforeLoss:2,trainAfterLoss:2};
const first=P.planCausalRecovery(state,settings);assert.equal(first.rateIndex,8);
assert.equal(first.round,1);assert.equal(first.gradientMask,'norm');assert.equal(first.trialSteps,1);
state=P.recordCausalRecovery(state,first,feedback);
assert.deepEqual(P.planCausalRecovery(state,{...settings,round:2}).skippedZeroRates,[],'one zero observation is not a ban');
// Exhaust each previously untried rate without changing the requested mode.
for(let round=2;round<=9;round++){
 const plan=P.planCausalRecovery(state,{...settings,round});assert.notEqual(plan.rateIndex,8);
 state=P.recordCausalRecovery(state,plan,{...feedback,zeroUpdateSteps:0,changedCoefficients:1,trainAfterLoss:1.9});
}
const again=P.planCausalRecovery(state,{...settings,round:10});assert.equal(again.rateIndex,8);
state=P.recordCausalRecovery(state,again,feedback);
const skipped=P.planCausalRecovery(state,{...settings,round:11});assert.notEqual(skipped.rateIndex,8);
assert.deepEqual(skipped.skippedZeroRates,[8]);assert.equal(skipped.learningRate,P.AUTOMATIC_RATES[skipped.rateIndex]);
assert.equal(P.planCausalRecovery(state,{...settings,gradientMask:'all'}).rateIndex,8);
assert.equal(P.planCausalRecovery(state,{...settings,trialSteps:2}).rateIndex,8);
assert.equal(P.planCausalRecovery(state,{...settings,gradientStrategy:'mean'}).rateIndex,8);
assert.equal(P.planCausalRecovery(P.initialCausalRecovery(),settings).rateIndex,8,'a replacement source/rehearsal revision restores eligibility');
assert.equal(JSON.stringify(P.initialCausalRecovery()),original);
assert.equal(Object.isFrozen(state),true);assert.ok(Object.isFrozen(state.zeros)&&Object.isFrozen(state.seen)&&Object.isFrozen(state.last));
assert.equal(Object.isFrozen(skipped.skippedZeroRates),true);
assert.equal(state.last.firstRejection,'NO_TRAIN_GAIN');assert.equal(state.last.trainGain,0);
""")

    def test_recovery_evidence_is_bounded_and_incomplete_unknown_or_cancelled_work_cannot_ban_rates(self):
        self.run_js(r"""
const known={firstRejection:'DOMAIN_REGRESSION',completedSteps:1,zeroUpdateSteps:1,changedCoefficients:0,trainBeforeLoss:2,trainAfterLoss:2},
 settings={round:1,rateIndex:8,gradientMask:'norm',trialSteps:1};
for(const change of [{zeroUpdateSteps:null,changedCoefficients:null},{firstRejection:'CANCELLED'},
 {firstRejection:'VALIDATION_BUDGET'},{firstRejection:'ERROR'},{completedSteps:0,zeroUpdateSteps:0}]){
 let state=P.initialCausalRecovery();for(let i=0;i<30;i++){
  const plan=P.planCausalRecovery(state,{...settings,round:i+1});
  state=P.recordCausalRecovery(state,plan,{...known,...change});
 }
 assert.deepEqual(P.planCausalRecovery(state,settings).skippedZeroRates,[]);
}
let state=P.initialCausalRecovery();const choices=new Set();
for(let i=0;i<5000;i++){
 const before=JSON.stringify(state),plan=P.planCausalRecovery(state,{...settings,round:i+1});
 assert.equal(JSON.stringify(state),before);choices.add(plan.rateIndex);
 state=P.recordCausalRecovery(state,plan,known);
 assert.equal(state.zeros.length,108);assert.equal(state.seen.length,108);assert.equal(state.cursors.length,12);
}
const plan=P.planCausalRecovery(state,settings);
assert.deepEqual(plan.skippedZeroRates,[4,5,6,7,8]);assert.ok(plan.rateIndex<4,'all coarse rates remain eligible');
assert.equal(choices.size,9);assert.ok(JSON.stringify(state).length<2048);
assert.equal(state.attempt,5000);assert.equal(state.last.completedSteps,1);
assert.equal('model' in state,false);assert.equal('history' in state,false);assert.equal('head' in state,false);
""")

    def test_recovery_rejects_replayed_plans_and_inconsistent_quantized_step_feedback(self):
        self.run_js(r"""
const state=P.initialCausalRecovery(),settings={round:1,rateIndex:8,gradientMask:'norm',trialSteps:1},
 plan=P.planCausalRecovery(state,settings),good={firstRejection:'NO_TRAIN_GAIN',completedSteps:1,zeroUpdateSteps:1,
 changedCoefficients:0,trainBeforeLoss:2,trainAfterLoss:2},next=P.recordCausalRecovery(state,plan,good);
assert.throws(()=>P.recordCausalRecovery(next,plan,good),/RECOVERY_PLAN_STALE/);
assert.throws(()=>P.recordCausalRecovery(state,{...plan,rateIndex:7},good),/RECOVERY_PLAN_STALE/);
for(const change of [{completedSteps:2},{zeroUpdateSteps:2},{changedCoefficients:1},{changedCoefficients:-1},
 {zeroUpdateSteps:0},{trainBeforeLoss:null},{trainAfterLoss:NaN},{firstRejection:''},{firstRejection:'bad reason'},
 {completedSteps:.5},{zeroUpdateSteps:'1'},{extra:true}])
 assert.throws(()=>P.recordCausalRecovery(state,plan,{...good,...change}),/RECOVERY_FEEDBACK_INVALID/);
for(const change of [{round:-1},{round:2**32},{rateIndex:9},{gradientMask:'norm-growth'},{trialSteps:3},{gradientStrategy:'other'}])
 assert.throws(()=>P.planCausalRecovery(state,{...settings,...change}),/RECOVERY_OPTIONS_INVALID/);
assert.throws(()=>P.planCausalRecovery({...state,attempt:0xffffffff},settings),/RECOVERY_EXHAUSTED/);
for(const change of [{extra:1},{zeros:[]},{seen:[]},{cursors:[]},{last:{model:{}}}])
 assert.throws(()=>P.planCausalRecovery({...state,...change},settings),/RECOVERY_STATE_INVALID/);
const stats={...good,zeroUpdateSteps:0,changedCoefficients:4,trainAfterLoss:1.5},recorded=P.recordCausalRecovery(state,plan,stats);
stats.firstRejection='ERROR';stats.trainAfterLoss=99;
assert.equal(recorded.last.firstRejection,'NO_TRAIN_GAIN');assert.equal(recorded.last.trainGain,.5);
""")


def checkpoint_probe():
    """Opt-in, single native read; all Workbench checkpoints stay in a RAM Map.

    Runs 20 old-policy and 20 current-policy passes on that frozen source, with
    no application control, native write action or persistent model artifact.
    A later invocation can read a different user checkpoint and need not repeat
    historical numbers. The final test is viewed only after choosing by CV.
    """
    from backend.application_paths import STATE_ROOT
    from backend.game_engine_model_store import ModelStore
    from tests.test_game_engine_cloud_geometric_workbench import HARNESS as WB_HARNESS

    if not NODE:
        raise RuntimeError('Installed Node required')
    loaded=ModelStore(STATE_ROOT/'relation-clouds-models').request('model-load','geometric-checkpoint')
    if loaded.get('status')!='PASS':
        raise RuntimeError('Read-only checkpoint probe requires an existing valid geometric checkpoint')
    source=r"""
const frozen=await unpackModel(NATIVE_FILE),sourceSnapshot=plain(frozen.model),replaySnapshot=plain(frozen.learningState);
const sourceModel=C.migrateModel(frozen.model),ds=O.prepareDataset(frozen.learningState,{vocab:sourceModel.vocab,context:sourceModel.context,maxExamples:64});
const initial=C.evaluate(sourceModel,ds.validation),policyUrl=new URL('./qml/components/engine/RelationCloudTrainingPolicy.js',import.meta.url).href;
const legacyPolicy='import * as current from '+JSON.stringify(policyUrl)+';export * from '+JSON.stringify(policyUrl)+';'
 +'export function selectLearningRate(s,override){return override===undefined?[.1,.05,.2,.025][s.rateIndex]:current.selectLearningRate(s,override);}'
 +'export function rejectedSampling(s,fixed=false){return fixed||s.rateIndex===3?{rateIndex:0,sampleRound:s.sampleRound+1}:{rateIndex:s.rateIndex+1,sampleRound:s.sampleRound};}'
 +'export function acceptedSampling(){return {rateIndex:0,sampleRound:0};}'
 +'export function selectGrowthStep(){return 4;}';
const trainBody=`const result=await core.trainAsync(...args);globalThis.__checkpointAudit(result,args,'training');return result;`,
 growthBody=`const result=await core.growCandidateAsync(...args);globalThis.__checkpointAudit(result,args,'growth');return result;`;
const results=[];let selectedModel=null,selectedName=null,selectedLoss=Infinity;
for(const name of ['legacy-four-rates-fixed-plus-four','fine-rates-modular-growth']){
 const trajectory=[];globalThis.__checkpointAudit=(result,args,kind)=>{
  assert.deepEqual(args[1].validation.contexts,ds.validation.contexts);assert.deepEqual(args[1].validation.targets,ds.validation.targets);
  assert.deepEqual(args[1].test.contexts,ds.test.contexts);assert.deepEqual(args[1].test.targets,ds.test.targets);
  const before=kind==='growth'?result.control?.before?.loss:result.before?.loss,after=result.after?.loss;
  trajectory.push({kind,trainRound:args[1].stats.trainRound,sampleRound:args[2].sampleRound,rate:args[2].learningRate,
   ...(kind==='growth'?{add:args[2].add,controlLoss:result.controlLoss,candidateLoss:result.candidateLoss}:{}),
   before,after,retained:result.status==='PASS'&&result.metricsComplete===true&&Number.isFinite(before)&&Number.isFinite(after)&&after+.0005<before});
 };
 const factory=await controlledFactory(trainBody,growthBody,name.startsWith('legacy')?legacyPolicy:null),
  h=await ready({factory,now:()=>0,files:new Map([['geometric-checkpoint',frozen]])});
 const result=await h.wb.api.start({steps:64,maxPasses:20,minDelta:.0005,budgetSeconds:0}),after=C.evaluate(h.wb.api.model(),ds.validation);
 assert.equal(result.service.passes,20);assert.equal(result.service.stopReason,'PASS_LIMIT');assert.equal(result.service.acceptedPasses,trajectory.filter(t=>t.retained).length);
 assert.equal(plain(frozen.model),sourceSnapshot,'RAM source checkpoint was mutated');assert.equal(plain(frozen.learningState),replaySnapshot);
 results.push({policy:name,passes:result.service.passes,accepted:result.service.acceptedPasses,growthAttempts:result.service.growthAttempts,
  retainedGrowth:result.service.growths,attemptedSGD:result.service.attemptedUpdates,retainedSteps:result.steps,hidden:result.hidden,
  validationLoss:after.loss,validationAccuracy:after.accuracy,ramCheckpointWrites:writes(h).length,trajectory});
 if(after.loss<selectedLoss){selectedLoss=after.loss;selectedModel=h.wb.api.model();selectedName=name;}
}
const testBefore=C.evaluate(sourceModel,ds.test),testAfter=C.evaluate(selectedModel,ds.test);
console.log(JSON.stringify({status:'PASS',source:{hidden:sourceModel.hidden,retainedSteps:C.describe(sourceModel).steps,fileBytes:frozen.byteLength,
 validationLoss:initial.loss,validationAccuracy:initial.accuracy},results,selectedByValidation:selectedName,
 separateTest:{beforeLoss:testBefore.loss,afterLoss:testAfter.loss,beforeAccuracy:testBefore.accuracy,afterAccuracy:testAfter.accuracy},
 sourceRamUnchanged:plain(frozen.model)===sourceSnapshot&&plain(frozen.learningState)===replaySnapshot,nativeWriteActions:0,
 scope:'One frozen native read; real Workbench/core/codec with RAM-only checkpoint transport. No rendering, GPU or throughput claim.'}));
""".replace('NATIVE_FILE',json.dumps(loaded['file']))
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
        result=subprocess.run([NODE,'--input-type=module'],input=WB_HARNESS+source,cwd=PROJECT,env=env,
            capture_output=True,text=True,encoding='utf-8',timeout=90)
        scratch.check_budget()
        if result.returncode:
            # Node can include a source line or an assertion diff in stderr;
            # neither belongs in a report about a private checkpoint.
            raise RuntimeError('Read-only checkpoint probe failed in the bounded Node runner')
        summary=json.loads(result.stdout)
    if scratch.path.exists():
        raise RuntimeError('Owned probe scratch was not cleaned')
    summary['ownedScratchCleaned']=True
    print(json.dumps(summary,separators=(',',':')))


def plateau_probe():
    """Opt-in fixed 18-trial horizon grid on one read-only checkpoint snapshot.

    No native writes, application control or test scoring. The grid is declared
    before seeing results; every trial starts from the same frozen model.
    """
    from backend.application_paths import STATE_ROOT
    from backend.game_engine_model_store import ModelStore

    if not NODE:
        raise RuntimeError('Installed Node required')
    loaded=ModelStore(STATE_ROOT/'relation-clouds-models').request('model-load','geometric-checkpoint')
    if loaded.get('status')!='PASS':
        raise RuntimeError('Read-only plateau probe requires an existing valid geometric checkpoint')
    source=r"""
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const frozen=await unpackModel(NATIVE_FILE),sourceJSON=JSON.stringify(frozen.model),replayJSON=JSON.stringify(frozen.learningState);
const original=C.migrateModel(frozen.model),beforeWords=C.inspect(original),
 baselineData=O.prepareDataset(frozen.learningState,{vocab:original.vocab,context:original.context,maxExamples:64,trainRound:0});
const initial=C.evaluate(original,baselineData.validation),trials=[];
for(const steps of [64,128,256])for(const learningRate of [.00625,.0015625,.00078125])for(const sampleRound of [0,3]){
 const trainRound=sampleRound,ds=O.prepareDataset(frozen.learningState,{vocab:original.vocab,context:original.context,maxExamples:64,trainRound});
 assert.deepEqual(ds.validation,baselineData.validation);assert.deepEqual(ds.test,baselineData.test);
 const result=await C.trainAsync(original,ds,{steps,learningRate,sampleRound,budgetMs:15000,yieldEvery:64,validationExecution:'sequential'});
 assert.equal(result.status,'PASS');assert.equal(result.metricsComplete,true);assert.equal(result.updates,steps);
 assert.equal(result.before.loss,initial.loss);
 const observed=C.inspect(result.model),changed=Object.fromEntries(['inputW','hiddenBias','outputW','outputBias']
  .map(name=>[name,Array.from(observed[name]).reduce((n,value,i)=>n+Number(value!==beforeWords[name][i]),0)]));
 trials.push({steps,learningRate,sampleRound,trainRound,before:result.before.loss,after:result.after.loss,
  delta:result.before.loss-result.after.loss,accepted:result.after.loss+.0005<result.before.loss,changedWeights:changed});
 assert.equal(JSON.stringify(frozen.model),sourceJSON);assert.equal(JSON.stringify(frozen.learningState),replayJSON);
}
assert.equal(trials.length,18);
const best=trials.reduce((a,b)=>a.after<=b.after?a:b);
console.log(JSON.stringify({status:'PASS',source:{hidden:original.hidden,retainedSteps:beforeWords.steps,fileBytes:frozen.byteLength,
 validationLoss:initial.loss,validationAccuracy:initial.accuracy},
 grid:'steps64/128/256 x rate.00625/.0015625/.00078125 x paired(sampleRound,trainRound)0/3',
 trials,accepted:trials.filter(t=>t.accepted).length,best,sourceRamUnchanged:true,nativeWriteActions:0,testScored:false,
 scope:'One frozen native read; independent real-core trials in RAM. No rendering, GPU or throughput claim.'}));
""".replace('NATIVE_FILE',json.dumps(loaded['file']))
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
        result=subprocess.run([NODE,'--input-type=module'],input=HARNESS+source,cwd=PROJECT,env=env,
            capture_output=True,text=True,encoding='utf-8',timeout=120)
        reclaimed=scratch.check_budget()['artifact_bytes']
        if result.returncode:
            # Node stderr can contain private source lines or assertion diffs.
            raise RuntimeError('Read-only plateau probe failed in the bounded Node runner')
        summary=json.loads(result.stdout)
    if scratch.path.exists():
        raise RuntimeError('Owned probe scratch was not cleaned')
    summary['ownedScratchCleaned']=True
    summary['ownedScratchBytesReclaimed']=reclaimed
    print(json.dumps(summary,separators=(',',':')))


if __name__=='__main__':
    if sys.argv[1:]==['--checkpoint-probe']:
        checkpoint_probe()
    elif sys.argv[1:]==['--plateau-probe']:
        plateau_probe()
    else:
        unittest.main()
