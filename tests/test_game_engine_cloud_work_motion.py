"""Pure bounded visual helper; no browser, timer, GPU job or scratch files."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import {createWorkMotion} from './qml/components/engine/RelationCloudWorkMotion.js';
let clock=0;
const make=options=>createWorkMotion({now:()=>clock,...options});
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-5,`${a} != ${b}`);
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudWorkMotionTests(unittest.TestCase):
    def run_js(self,source):
        result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr[-6000:])

    def test_shortest_arc_interpolation_and_exact_expiry(self):
        self.run_js(r"""
const m=make({durationMs:400});
const first=m.transition([359,1,90],[1,359,180]);
assert.equal(first.kind,'transition');assert.equal(first.count,3);
assert.deepEqual(Array.from(first.indices.subarray(0,3)),[0,1,2]);
clock=100;const q=m.sample();near(q.angles[0],359.5);near(q.angles[1],.5);near(q.angles[2],112.5);
near(q.progress,.25);near(q.opacity,.75);
clock=200;const mid=m.sample();near(mid.angles[0],0);near(mid.angles[1],0);near(mid.angles[2],135);
clock=399;assert.equal(m.active(),true);
clock=400;assert.equal(m.active(),false);assert.equal(m.sample().kind,'idle');
assert.equal(m.sample().opacity,0);assert.equal(m.sample().count,0);
""")

    def test_bounds_and_even_changed_entry_sampling_without_input_mutation(self):
        self.run_js(r"""
const m=make(),before=Uint32Array.from({length:8192},()=>0),after=Uint32Array.from({length:8192},()=>1);
const savedBefore=new Uint32Array(before),savedAfter=new Uint32Array(after),s=m.transition(before,after);
assert.equal(s.count,64);assert.equal(s.indices.length,64);assert.equal(s.angles.length,64);
assert.equal(s.indices[0],0);assert.equal(s.indices[63],8191);
for(let i=1;i<64;i++)assert.ok(s.indices[i]>s.indices[i-1]);
assert.deepEqual(before,savedBefore);assert.deepEqual(after,savedAfter);
const status=m.status();assert.equal(status.changedCount,8192);assert.equal(status.bufferBytes,1152);
assert.equal(status.maxPoints,64);assert.equal(status.capacity,64);
const short=make({limit:3});const picked=short.transition([0,5,0,9,0,0],[1,5,2,9,3,4]);
assert.equal(picked.count,3);assert.deepEqual(Array.from(picked.indices.subarray(0,3)),[0,4,5]);
const one=make({limit:1}).transition([0,0,0,0,0],[1,1,1,1,1]);assert.equal(one.indices[0],2);
""")

    def test_compact_neuron_mapping_and_stable_buffers_across_repeated_jobs(self):
        self.run_js(r"""
const m=make(),a=new Uint32Array(16),b=new Uint32Array(16);b.fill(180);
const mapping=Uint16Array.from({length:16},(_,i)=>256+i),savedMapping=new Uint16Array(mapping);
const first=m.transition(a,b,{kind:'recall',indices:mapping}),ids=first.indices,angles=first.angles;
assert.equal(first.count,16);assert.equal(first.indices[0],256);assert.equal(first.indices[15],271);
assert.equal(m.status().sourceKind,'recall');
for(let job=0;job<200;job++){
 clock+=500;assert.equal(m.transition(a,b,{indices:mapping}),first);
 for(let frame=0;frame<10;frame++){
  const sample=m.sample(clock+frame*10);assert.equal(sample,first);assert.equal(sample.indices,ids);assert.equal(sample.angles,angles);
 }
 assert.equal(m.status().bufferBytes,1152);
}
assert.deepEqual(mapping,savedMapping);assert.ok(a.every(v=>v===0));assert.ok(b.every(v=>v===180));
""")

    def test_working_is_intensity_only_and_follows_real_work_flag(self):
        self.run_js(r"""
const m=make();assert.equal(m.active(),false);assert.equal(m.sample().kind,'idle');
const sample=m.setWorking(true),savedAngles=new Float32Array(sample.angles);
assert.equal(sample.kind,'working');assert.equal(sample.count,0);assert.equal(sample.progress,0);
clock=97;assert.equal(m.active(),true);assert.ok(m.sample().opacity>=.3&&m.sample().opacity<=.7);
assert.deepEqual(m.sample().angles,savedAngles);
m.transition([0],[180]);clock+=480;
assert.equal(m.sample().kind,'working');assert.equal(m.sample().count,0);
m.setWorking(false);assert.equal(m.sample().kind,'idle');assert.equal(m.active(),false);
""")

    def test_via_checkpoint_shows_real_stimulus_even_when_endpoints_are_equal(self):
        self.run_js(r"""
const m=make(),previous=Uint32Array.from([0,359,90]),next=Uint32Array.from([0,1,90]);
const via=Uint32Array.from([180,1,90]),mapping=Uint16Array.from([256,257,258]);
const before=new Uint32Array(previous),after=new Uint32Array(next),savedVia=new Uint32Array(via);
const first=m.transition(previous,next,{kind:'input-result',indices:mapping,via});
assert.equal(first.count,2);assert.deepEqual(Array.from(first.indices.subarray(0,2)),[256,257]);
assert.equal(m.status().viaCheckpoint,true);
clock=80;const outgoing=m.sample();near(outgoing.angles[0],270);near(outgoing.angles[1],0);
clock=160;const stimulus=m.sample();near(stimulus.angles[0],180);near(stimulus.angles[1],1);
clock=320;const returning=m.sample();near(returning.angles[0],90);near(returning.angles[1],1);
clock=479;assert.ok(m.sample().angles[0]<1);assert.equal(m.active(),true);
clock=480;assert.equal(m.active(),false);
assert.deepEqual(previous,before);assert.deepEqual(next,after);assert.deepEqual(via,savedVia);
assert.equal(m.status().bufferBytes,1152);
const same=make();same.transition([0],[0],{via:[0]});assert.equal(same.active(),false);
""")

    def test_same_state_disabled_cancel_and_new_results_do_not_queue(self):
        self.run_js(r"""
const m=make();m.transition([0],[180]);assert.equal(m.active(),true);
m.transition([5],[5]);assert.equal(m.active(),false);assert.equal(m.status().transitions,1);
m.setWorking(true);m.setEnabled(false);assert.equal(m.active(),false);assert.equal(m.sample().opacity,0);
m.transition([0],[90]);m.setEnabled(true);assert.equal(m.sample().kind,'working');
m.setWorking(false);assert.equal(m.active(),false);
m.transition([0],[90]);clock=50;m.transition([180],[270]);
assert.equal(m.sample().angles[0],180);assert.equal(m.status().startedAt,50);
m.setWorking(false);assert.equal(m.active(),true); // An already verified transition can finish.
m.cancel();assert.equal(m.active(),false);assert.equal(m.status().working,false);
clock=9999;assert.equal(m.active(),false);assert.equal(m.sample().count,0);
""")

    def test_invalid_requests_preserve_last_valid_transition(self):
        self.run_js(r"""
for(const options of [{limit:0},{limit:65},{limit:1.5},{durationMs:0},{durationMs:481},{durationMs:NaN},{now:3}])
 assert.throws(()=>make(options));
const m=make();m.transition([0],[90]);const saved=m.status();
for(const action of [()=>m.transition([0],[1,2]),()=>m.transition(new Uint32Array(8193),new Uint32Array(8193)),
 ()=>m.transition([0],[360]),()=>m.transition([0],[NaN]),()=>m.transition([0],[1],{indices:[]}),
 ()=>m.transition([0],[1],{indices:[8192]}),()=>m.transition([0],[1],{indices:[-1]}),
 ()=>m.transition([0],[1],{via:[]}),()=>m.transition([0],[1],{via:[360]}),
 ()=>m.transition([0],[1],{kind:''}),()=>m.setEnabled(1),()=>m.setWorking(1),()=>m.sample(NaN)])assert.throws(action);
assert.deepEqual(m.status(),saved);assert.equal(m.sample().angles[0],0);
""")

    def test_no_scheduler_gpu_or_hidden_state_dependencies(self):
        self.run_js(r"""
const originalTimer=globalThis.setTimeout;
globalThis.setTimeout=()=>{throw Error('No helper timer permitted');};
globalThis.requestAnimationFrame=()=>{throw Error('No helper RAF permitted');};
Object.defineProperty(globalThis,'navigator',{configurable:true,get(){throw Error('No GPU permitted');}});
try{
 const m=make();for(let i=0;i<100;i++){m.transition([0,10],[180,20]);m.sample(clock+10);m.setWorking(true);m.cancel();}
 assert.equal(m.active(),false);assert.equal(m.status().bufferBytes,1152);
}finally{globalThis.setTimeout=originalTimer;delete globalThis.requestAnimationFrame;delete globalThis.navigator;}
""")


if __name__=='__main__':unittest.main()
