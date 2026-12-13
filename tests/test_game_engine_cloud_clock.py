"""Deterministic geometry time and explicit budgets; no browser, timer or GPU."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import {createGeometryClock} from './qml/components/engine/RelationCloudClock.js';
import {MAX_SCENE_TIME} from './qml/components/engine/RelationCloudMath.js';
let wall=0;
const make=()=>createGeometryClock({now:()=>wall});
const near=(a,b,tolerance=1e-10)=>assert.ok(Math.abs(a-b)<=tolerance,`${a} != ${b}`);
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudClockTests(unittest.TestCase):
    def run_js(self,source):
        result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],
            cwd=PROJECT,capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_render_pacing_honors_the_selected_rate_without_synthetic_progress(self):
        self.run_js(r"""
const {createFramePacer}=await import('./qml/components/engine/RelationCloudClock.js');
for(const hz of [30,60,120]){
 const p=createFramePacer();let actual=0;
 for(let i=0;i<120;i++){const stamp=i*1000/120;if(p.due(stamp,hz)){p.record(stamp,hz);actual++;}}
 assert.equal(actual,hz,'actual renderer admissions in one second');
}
const p=createFramePacer();p.record(0,12);
assert.equal(p.due(16,12),false);
assert.equal(p.due(1000/60,60),true,'fresh data must not wait behind an83ms pulse deadline');
p.record(1000/60,60);assert.equal(p.due(25,60),false);
assert.equal(p.due(1000/30,60),true);
for(const pulse of [12,30]){
 const skipped=createFramePacer();skipped.record(0,60);
 assert.equal(skipped.due(1000/60,pulse),false);
 assert.equal(skipped.due(2000/60,60),true,'an unrendered slow pulse cannot delay a new geometric state');
 skipped.record(2000/60,60);assert.equal(skipped.due(2000/60+1,60),false,'a skipped slot cannot cause a catch-up burst');
 assert.equal(skipped.due(3000/60,60),true);
}
p.reset();assert.equal(p.due(5000,60),true);p.record(5000,60);
assert.equal(p.due(5001,60),false);
assert.equal(p.due(7000,60),true);p.record(7000,60);
assert.equal(p.due(7001,60),false,'late callbacks must not emit a fake catch-up burst');
for(const [at,hz] of [[NaN,60],[7001,Infinity],[7001,0],[7001,121],[6999,60]])assert.throws(()=>p.due(at,hz),/FRAME_/);
""")

    def test_sixty_geometry_samples_do_not_count_three_matrix_completions_as_frames(self):
        self.run_js(r"""
const c=make();c.start({time:4,budgetSeconds:10});let completedMatrices=0;
for(let frame=1;frame<=60;frame++){
 wall=frame*1000/60;near(c.sample(),4+frame/60);
 if([20,40,60].includes(frame))completedMatrices++;
}
near(c.status().time,5);near(c.status().elapsedMs,1000);
assert.equal(c.status().samples,60);assert.equal(completedMatrices,3);
assert.equal(c.status().running,true);assert.equal('matrixJobs' in c.status(),false);
""")

    def test_absolute_elapsed_time_has_no_accumulation_drift(self):
        self.run_js(r"""
const c=make();wall=123.456;c.start({time:17.2,rate:1.75,budgetSeconds:60});
for(let i=1;i<=3600;i++){wall=123.456+i*1000/60;c.sample();}
near(c.status().time,122.2);near(c.status().elapsedMs,60000);
assert.equal(c.status().stopReason,'BUDGET_REACHED');assert.equal(c.status().running,false);
wall+=1e6;near(c.sample(),122.2);near(c.status().elapsedMs,60000);
""")

    def test_pause_resume_excludes_hidden_or_paused_wall_gap(self):
        self.run_js(r"""
const c=make();c.start({time:2,budgetSeconds:10});wall=250;near(c.sample(),2.25);
wall=500;near(c.stop(),2.5);const stopped=c.status();
assert.equal(stopped.stopReason,'PAUSED');near(stopped.elapsedMs,500);
wall=50000;near(c.sample(),2.5);near(c.status().elapsedMs,500);
c.start({budgetSeconds:2});wall=50250;near(c.sample(),2.75);
assert.equal(c.status().runs,2);wall=50300;c.stop();near(c.status().time,2.8);
""")

    def test_late_deadline_observation_clamps_to_budget_without_extra_time(self):
        self.run_js(r"""
const c=make();c.start({time:3,rate:2,budgetSeconds:10});wall=10300;
near(c.sample(),23);near(c.status().elapsedMs,10000);
assert.equal(c.status().running,false);assert.equal(c.status().stopReason,'BUDGET_REACHED');
const count=c.status().samples;wall=10500;near(c.stop(),23);
assert.equal(c.status().stopReason,'BUDGET_REACHED');assert.equal(c.status().samples,count);
""")

    def test_simulation_upper_limit_ends_before_wall_budget(self):
        self.run_js(r"""
const c=make();c.start({time:MAX_SCENE_TIME-.5,rate:2,budgetSeconds:10});wall=300;
near(c.sample(),MAX_SCENE_TIME);near(c.status().elapsedMs,250);
assert.equal(c.status().stopReason,'TIME_LIMIT');assert.equal(c.status().running,false);
wall=400;c.start({time:MAX_SCENE_TIME,budgetSeconds:1});
assert.equal(c.status().running,false);assert.equal(c.status().stopReason,'TIME_LIMIT');
near(c.sample(),MAX_SCENE_TIME);assert.equal(c.status().elapsedMs,0);
""")

    def test_status_is_immutable_and_does_not_admit_geometry_samples(self):
        self.run_js(r"""
const c=make();c.start({time:7,budgetSeconds:1});wall=800;
const observed=c.status();assert.ok(Object.isFrozen(observed));near(observed.time,7);
near(observed.elapsedMs,800);assert.equal(observed.samples,0);
assert.throws(()=>observed.time=99,TypeError);near(c.status().time,7);
wall=1200;assert.equal(c.status().deadlineReached,true);assert.equal(c.status().running,true);
assert.equal(c.status().samples,0);near(c.sample(),8);
assert.equal(c.status().running,false);assert.equal(c.status().samples,1);
""")

    def test_repeated_stamps_and_idle_samples_never_invent_progress(self):
        self.run_js(r"""
const c=make();wall=100;c.sample();assert.equal(c.status().samples,0);
c.start({time:2,budgetSeconds:1});near(c.sample(),2);assert.equal(c.status().samples,0);
wall=200;near(c.sample(),2.1);for(let i=0;i<100;i++)c.sample(200);
assert.equal(c.status().samples,1);near(c.stop(200),2.1);c.stop(200);
assert.equal(c.status().samples,1);assert.equal(c.status().stopReason,'PAUSED');
""")

    def test_mutating_backwards_stamps_fail_atomically_but_read_only_status_can_be_earlier(self):
        self.run_js(r"""
const c=make();c.start({time:0,budgetSeconds:10});c.sample(1000);
const before=c.status(1000);assert.throws(()=>c.sample(999),/STAMP_BACKWARDS/);
assert.throws(()=>c.stop(999),/STAMP_BACKWARDS/);assert.deepEqual(c.status(1000),before);
// Explicit test timestamps can be ahead of the injected now() source. A
// status read is still safe and cannot move the authoritative time backwards.
near(c.status().time,1);near(c.status().elapsedMs,1000);
wall=1200;c.stop();wall=1199;assert.throws(()=>c.start({time:1}),/STAMP_BACKWARDS/);
near(c.status().time,1.2);
""")

    def test_bad_configuration_cannot_replace_or_rewind_active_state(self):
        self.run_js(r"""
assert.throws(()=>createGeometryClock({now:1}),/SOURCE_INVALID/);
const c=make();c.start({time:2});wall=10;c.sample();const original=c.status();
for(const options of [{time:NaN},{time:-1},{time:MAX_SCENE_TIME+1},{rate:0},{rate:17},{rate:'1'},
 {budgetSeconds:-1},{budgetSeconds:61},{budgetSeconds:1.5}])assert.throws(()=>c.start(options),/GEOMETRY_CLOCK_/);
assert.throws(()=>c.start({time:2}),/ALREADY_RUNNING/);assert.deepEqual(c.status(),original);
for(const invalid of [-1,NaN,Infinity,'10',undefined]){
 if(invalid===undefined)continue;
 assert.throws(()=>c.sample(invalid),/STAMP_INVALID/);assert.throws(()=>c.stop(invalid),/STAMP_INVALID/);
}
assert.deepEqual(c.status(),original);assert.throws(()=>c.reset(Infinity),/TIME_INVALID/);
assert.deepEqual(c.status(),original);
""")

    def test_explicit_reset_releases_old_deadline_and_retained_timing(self):
        self.run_js(r"""
const c=make();c.start({time:5,rate:16,budgetSeconds:60});wall=100;c.sample();
const reset=c.reset(20);assert.equal(reset.running,false);near(reset.time,20);
assert.equal(reset.samples,0);assert.equal(reset.runs,0);assert.equal(reset.deadlineAt,null);
assert.equal(reset.stopReason,null);near(reset.elapsedMs,0);
wall=0;c.start({rate:.1,budgetSeconds:1});wall=1000;near(c.sample(),20.1);
assert.equal(c.status().stopReason,'BUDGET_REACHED');
""")

    def test_zero_budget_runs_for_hours_without_a_deadline_or_time_wrap(self):
        self.run_js(r"""
const c=make();c.start({time:3598,rate:1.75,budgetSeconds:0});
assert.equal(c.status().budgetSeconds,0);assert.equal(c.status().deadlineAt,null);assert.equal(c.status().deadlineReached,false);
// Every sample uses absolute elapsed time; crossing the former 3599s cap
// continues the same motion trajectory rather than rewinding its state.
for(let hour=1;hour<=12;hour++){
 wall=hour*3600000;near(c.sample(),3598+hour*6300);near(c.status().elapsedMs,wall);
 assert.equal(c.status().running,true);assert.equal(c.status().deadlineAt,null);assert.equal(c.status().deadlineReached,false);
}
const time=c.stop();assert.equal(c.status().stopReason,'PAUSED');const elapsed=c.status().elapsedMs;
wall+=1e9;near(c.sample(),time);near(c.status().elapsedMs,elapsed);
c.start({budgetSeconds:0});wall+=3600000;near(c.sample(),time+3600);assert.equal(c.status().running,true);
assert.equal(c.status().runs,2);c.stop();
// A later finite run restores its ordinary deadline and exact wall budget.
c.start({budgetSeconds:1});wall+=1001;c.sample();assert.equal(c.status().stopReason,'BUDGET_REACHED');
assert.equal(c.status().deadlineReached,true);assert.notEqual(c.status().deadlineAt,null);near(c.status().elapsedMs,1000);
""")

    def test_zero_budget_still_honors_the_canonical_numeric_scene_range(self):
        self.run_js(r"""
assert.equal(MAX_SCENE_TIME,2**32-1);const c=make();c.start({time:MAX_SCENE_TIME-1,rate:2,budgetSeconds:0});
wall=600;near(c.sample(),MAX_SCENE_TIME);near(c.status().elapsedMs,500);assert.equal(c.status().running,false);
assert.equal(c.status().stopReason,'TIME_LIMIT');assert.equal(c.status().deadlineAt,null);assert.equal(c.status().deadlineReached,false);
wall=700;c.start({budgetSeconds:0});assert.equal(c.status().running,false);assert.equal(c.status().stopReason,'TIME_LIMIT');
assert.equal(c.status().maxTime,MAX_SCENE_TIME);assert.equal(c.status().deadlineAt,null);
""")


if __name__=='__main__':unittest.main()
