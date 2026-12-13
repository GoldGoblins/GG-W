"""Executed integer coupled-motion checks with independent geometry oracles.

Installed Node runs the production module in RAM. No renderer, GPU, scratch,
profile, download or coordinate dump is retained by these CPU/core tests.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Installed Node required for actual dynamics module checks')
class RelationCloudDynamicsTests(unittest.TestCase):
    def run_js(self,body):
        script="""
import assert from 'node:assert/strict';
import * as D from './qml/components/engine/RelationCloudDynamics.js';
"""+body
        result=subprocess.run([NODE,'--input-type=module','-e',script],cwd=PROJECT,
            capture_output=True,text=True,timeout=40,check=False)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_literal_torques_pin_rates_and_repulsive_nand(self):
        self.run_js("""
const request={schema:D.DYNAMICS_SCHEMA,mode:'field-direct',nodeCount:2,caseCount:1,
 groupCount:1,scale:360,stepDegrees:1,ticks:1,inputDegrees:[0,90],rates:[0,0],
 pinned:[0,0],links:[],weights:[1]};
assert.deepEqual(Array.from(D.evolve(request).degrees),[1,89]);
assert.deepEqual(Array.from(D.evolve({...request,weights:[-1]}).degrees),[359,91]);
assert.deepEqual(Array.from(D.evolve({...request,rates:[-4,5],pinned:[0,1]}).degrees),[357,90]);
// Literal first-quadrant vectors: at90, repulsion from phase0 moves toward180.
const nand={...request,mode:'logic',nodeCount:4,inputDegrees:[0,0,0,90],
 rates:[0,0,0,0],pinned:[1,1,1,0],links:[0,0,0,1,1,1,2,2,2,0,1,2],weights:[]};
assert.deepEqual(Array.from(D.evolve(nand).degrees),[0,0,0,91]);
for(const a of [0,1])for(const b of [0,1]){
 const degrees=D.evolve({...nand,inputDegrees:[a*180,b*180,0,90],ticks:256}).degrees;
 assert.equal(degrees[3],a&&b?0:180);
}
""")

    def test_all_four_bit_inputs_and_lower_width_carry_from_geometry(self):
        result=self.run_js("""
let casesChecked=0,minMargin=1;
for(const width of [1,2,3,4]){
 const pairs=[];for(let a=0;a<2**width;a++)for(let b=0;b<2**width;b++)pairs.push([a,b]);
 for(let start=0;start<pairs.length;start+=128){
  const cases=pairs.slice(start,start+128),plan=D.createLogicBatch(cases,{width});
  const keys=Object.keys(plan.request).sort();
  assert.ok(!keys.includes('inputs')&&!keys.includes('readout')&&!keys.includes('outputIndices'));
  // Every unpinned node starts identically for every input pair.
  for(let c=1;c<cases.length;c++)for(let j=0;j<plan.request.nodeCount;j++)
   if(!plan.request.pinned[j])assert.equal(plan.request.inputDegrees[c*plan.request.nodeCount+j],plan.request.inputDegrees[j]);
  const run=D.evolve(plan.request),read=D.decodeLogicPositions(run.positions,plan.request,plan.readout);
  assert.equal(read.unsettledNodes,0);minMargin=Math.min(minMargin,read.minMargin);
  for(let c=0;c<cases.length;c++)assert.equal(read.values[c],cases[c][0]+cases[c][1]);
  assert.equal(run.executedTicks,2048);assert.equal(run.updates,plan.request.nodeCount*cases.length*2048);
  assert.equal(run.positions.byteLength,plan.request.nodeCount*cases.length*12);
  casesChecked+=cases.length;
 }
}
const example=D.createLogicRequest();assert.deepEqual(example.inputs,{a:7,b:5});
assert.equal(D.decodeLogicPositions(D.evolve(example.request).positions,example.request,example.readout).values[0],12);
console.log(JSON.stringify({casesChecked,minMargin}));
""")
        self.assertEqual(result['casesChecked'],340)
        self.assertGreater(result['minMargin'],.99)

    def test_coupling_and_evolution_negative_controls_and_changed_inputs(self):
        self.run_js("""
for(const options of [{disconnected:true},{ticks:1}]){
 const p=D.createLogicRequest(options),run=D.evolve(p.request);
 const r=D.decodeLogicPositions(run.positions,p.request,p.readout);
 assert.equal(r.values[0],null);assert.ok(r.unsettledNodes>0);
}
const first=D.createLogicRequest({a:7,b:5}),second=D.createLogicRequest({a:6,b:5});
assert.deepEqual(first.request.links,second.request.links);
const a=D.evolve(first.request),b=D.evolve(second.request);
assert.notDeepEqual(a.degrees,b.degrees);
assert.equal(D.decodeLogicPositions(a.positions,first.request,first.readout).values[0],12);
assert.equal(D.decodeLogicPositions(b.positions,second.request,second.readout).values[0],11);
""")

    def test_direct_and_grouped_match_every_tick_for_signed_cloud_weights(self):
        self.run_js("""
for(const scale of [90,180,360])for(const groupCount of [1,3,9]){
 const initial=D.createFieldRequest({clouds:groupCount,pointsPerCloud:7,scale,ticks:1,seed:883});
 initial.weights=initial.weights.map((v,i)=>i%5===0?0:v);
 initial.rates=initial.rates.map((v,i)=>i%3===0?3:v);
 initial.pinned=initial.pinned.map((_,i)=>i%11===0?1:0);
 let degrees=[...initial.inputDegrees];
 for(let tick=0;tick<32;tick++){
  const direct=D.evolve({...initial,mode:'field-direct',inputDegrees:degrees});
  const grouped=D.evolve({...initial,mode:'field-grouped',inputDegrees:degrees});
  assert.deepEqual(grouped.degrees,direct.degrees,`R${scale},groups${groupCount},tick${tick}`);
  assert.deepEqual(grouped.positions,direct.positions);
  degrees=Array.from(direct.degrees);
 }
 const direct=D.evolve({...initial,mode:'field-direct',ticks:32});
 const grouped=D.evolve({...initial,mode:'field-grouped',ticks:32});
 assert.deepEqual(Array.from(direct.degrees),degrees);assert.deepEqual(grouped.degrees,direct.degrees);
}
""")

    def test_one_cloud_position_changes_other_cloud_responses(self):
        self.run_js("""
const p=D.createFieldRequest({clouds:2,pointsPerCloud:2,ticks:1});
p.inputDegrees=[0,90,180,270];p.rates=[0,0,0,0];p.weights=[1,1,1,1];
const a=D.evolve(p);assert.deepEqual(Array.from(a.degrees),p.inputDegrees);
const b=D.evolve({...p,inputDegrees:[0,0,180,270]});
assert.notEqual(b.degrees[2],a.degrees[2]);assert.notEqual(b.degrees[3],a.degrees[3]);
assert.deepEqual(Array.from(b.degrees),[359,359,181,271]);
const disconnected=D.evolve({...p,weights:[0,0,0,0],ticks:64});
assert.deepEqual(Array.from(disconnected.degrees),p.inputDegrees);
""")

    def test_decoder_uses_coordinates_and_public_wiring_without_state_access(self):
        self.run_js("""
const request={schema:D.DYNAMICS_SCHEMA,mode:'logic',nodeCount:4,caseCount:1,
 get inputDegrees(){throw Error('retained input must not be read');},
 get rates(){throw Error('rates must not be read');},get links(){throw Error('links must not be read');}};
const readout={width:1,referenceIndex:0,outputIndices:[1,2]};
const xyz=Float32Array.from([1,0,9,-1,0,2,-1,0,3,1,0,4]),before=new Float32Array(xyz);
assert.equal(D.decodeLogicPositions(xyz,request,readout).values[0],3);
const rotated=Float32Array.from([0,1,9,0,-1,2,0,-1,3,0,1,4]);
assert.equal(D.decodeLogicPositions(rotated,request,readout).values[0],3);
const undecided=Float32Array.from([1,0,9,0,1,2,0,1,3,1,0,4]);
assert.equal(D.decodeLogicPositions(undecided,request,readout).values[0],null);
assert.deepEqual(xyz,before);
""")

    def test_quantized_noisy_readout_reports_unsettled_values(self):
        self.run_js("""
const cases=[];for(let a=0;a<4;a++)for(let b=0;b<4;b++)cases.push([a,b]);
const p=D.createLogicBatch(cases,{width:2}),run=D.evolve(p.request);
const clean=D.decodeLogicPositions(run.positions,p.request,p.readout,{noise:0,stepsPerRadius:360});
const noisy=D.decodeLogicPositions(run.positions,p.request,p.readout,{noise:.25,stepsPerRadius:360,seed:11});
assert.equal(clean.unsettledNodes,0);assert.ok(noisy.unsettledNodes>0);
assert.ok(noisy.minMargin<.9);assert.ok(noisy.values.some(x=>x===null));
assert.deepEqual(noisy,D.decodeLogicPositions(run.positions,p.request,p.readout,{noise:.25,stepsPerRadius:360,seed:11}));
assert.throws(()=>D.decodeLogicPositions(run.positions,p.request,p.readout,{noise:-1}));
assert.throws(()=>D.decodeLogicPositions(run.positions,p.request,p.readout,{stepsPerRadius:0}));
""")

    def test_lut_symmetry_projection_and_canonical_transport(self):
        self.run_js("""
for(const scale of [90,180,360]){
 const {x,y}=D.rotorLut(scale);
 assert.equal(new Set(Array.from(x,(v,i)=>`${v},${y[i]}`)).size,360);
 assert.deepEqual([x[0],y[0],x[90],y[90],x[180],y[180],x[270],y[270]],[scale,0,0,scale,-scale,0,0,-scale]);
 for(let a=0;a<90;a++){
  assert.equal(x[a+90],-y[a]||0);assert.equal(y[a+90],x[a]);
  assert.equal(x[a+180],-x[a]||0);assert.equal(y[a+180],-y[a]||0);
 }
}
for(const scale of [30,60])assert.throws(()=>D.createLogicRequest({scale}),/DYNAMICS_SCALE_INVALID/);
const p=D.createLogicRequest(),run=D.evolve(p.request),n=p.request.nodeCount;
assert.deepEqual(D.decodeDegrees(D.encodeDegrees(run.degrees),n),run.degrees);
assert.deepEqual(D.decodeCoordinates(D.encodeCoordinates(run.positions),n),run.positions);
assert.deepEqual(D.projectDegrees(p.request,run.degrees),run.positions);
assert.throws(()=>D.decodeDegrees('AAAA',n));
assert.throws(()=>D.decodeCoordinates(D.encodeCoordinates(run.positions)+'=',n));
assert.throws(()=>D.decodeCoordinates('',8193));
assert.throws(()=>D.encodeCoordinates(new Float32Array([NaN,0,0])));
assert.throws(()=>D.encodeDegrees(new Uint32Array([360])));
const invalid=new Float32Array(run.positions);invalid[0]=Infinity;
assert.throws(()=>D.decodeLogicPositions(invalid,p.request,p.readout));
""")

    def test_bounds_and_failed_requests_do_not_mutate_source(self):
        self.run_js("""
const p=D.createLogicRequest().request,before=JSON.stringify(p);
for(const invalid of [{extra:1},{ticks:0},{ticks:4097},{nodeCount:0},{caseCount:257},
 {groupCount:2},{scale:720},{stepDegrees:16},{inputDegrees:[0]},
 {rates:p.rates.map((_,i)=>i===0?1:0)},{pinned:p.pinned.map((v,i)=>i===0?2:v)},
 {links:p.links.map((v,i)=>i===0?p.nodeCount:v)}])assert.throws(()=>D.validateRequest({...p,...invalid}));
assert.equal(JSON.stringify(p),before);D.evolve(p);assert.equal(JSON.stringify(p),before);
assert.throws(()=>D.createLogicRequest({a:16}));
assert.throws(()=>D.createLogicBatch(Array.from({length:183},()=>[0,0])));
assert.throws(()=>D.createFieldRequest({clouds:16,pointsPerCloud:1024}));
assert.throws(()=>D.createFieldRequest({clouds:16,pointsPerCloud:512,mode:'field-direct',ticks:4096}));
assert.throws(()=>D.createFieldRequest({clouds:16,pointsPerCloud:512,ticks:4096}));
const field=D.createFieldRequest({clouds:16,pointsPerCloud:512,ticks:1});
assert.equal(field.inputDegrees.length,8192);assert.ok(2*8192*360**2<2**31);
assert.throws(()=>D.validateRequest({...field,weights:field.weights.map((v,i)=>i===0?.5:v)}));
""")


if __name__=='__main__':
    unittest.main()
