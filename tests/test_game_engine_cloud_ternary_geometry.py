"""Read native three-region relations from positions, without token/word state.

Installed Node exercises production Geometry. Fixtures stay in owned bounded
scratch/RAM; an exact dyadic oracle checks the declared measurement box.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')
HARNESS = r"""
import assert from 'node:assert/strict';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
const query={point:0,origin:1,reference:2};
const snapshot=(p,o=[0,0,0],r=[1,0,0],time=1)=>({positions:Float32Array.from([...p,...o,...r]),clouds:1,pointsPerCloud:3,time});
const close=(a,b,tolerance=1e-6)=>assert.ok(Math.abs(a-b)<=tolerance,`${a} != ${b}`);
const contains=(bounds,x)=>assert.ok(bounds&&bounds[0]<=x&&x<=bounds[1],JSON.stringify({bounds,x}));
"""


@unittest.skipUnless(NODE, 'Installed Node required')
class RelationCloudTernaryGeometryTests(unittest.TestCase):
    def run_js(self, source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result = subprocess.run(
                [NODE, '--input-type=module', '-e', HARNESS + source], cwd=PROJECT,
                env=dict(os.environ, TEMP=str(scratch.path), TMP=str(scratch.path)),
                capture_output=True, text=True, encoding='utf-8', timeout=25,
            )
            scratch.check_budget()
            self.assertEqual(result.returncode, 0, result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())

    def test_three_genuine_regions_and_unsettled_boundary_are_distinct(self):
        self.run_js(r"""
for(const [p,state,value,ideal]of [
 [[.7,.1,.2],'NEGATIVE',-1,-.7],[[-.7,.1,.2],'POSITIVE',1,.7],[[0,.7,.2],'NEUTRAL',0,0]
]){
 const s=snapshot(p),before=s.positions.slice(),read=G.readTernaryRelation(s,query);
 assert.equal(read.state,state);assert.equal(read.value,value);assert.equal(read.reason,null);
 contains(read.bounds,ideal);assert.ok(read.margin>=4);assert.deepEqual(s.positions,before);
 assert.equal(read.requiredMargin,4);assert.equal(read.motion,null);
}
const boundary=G.readTernaryRelation(snapshot([-.25,.2,.1]),query);
assert.equal(boundary.state,'UNSETTLED');assert.equal(boundary.value,null);assert.equal(boundary.reason,'REGION_BOUNDARY');
contains(boundary.bounds,.25);assert.equal(boundary.margin,0);
const zero=G.readTernaryRelation(snapshot([0,0,0]),query);
assert.equal(zero.state,'NEUTRAL');assert.equal(zero.value,0);assert.equal(zero.scalar,0);
const uncertain=G.readTernaryRelation(snapshot([-.1,.3,0],[0,0,0],[.001,0,0]),{...query,noise:.001});
assert.equal(uncertain.state,'UNSETTLED');assert.equal(uncertain.value,null);
assert.equal(uncertain.reason,'REFERENCE_UNRESOLVED');assert.equal(uncertain.bounds,null);
assert.throws(()=>G.readTernaryRelation(snapshot([1,0,0],[0,0,0],[0,0,0]),query),/REFERENCE_DEGENERATE/);
""")

    def test_rigid_frame_invariance_and_actual_relative_position_changes(self):
        self.run_js(r"""
const vectors=[[.6,.2,.1],[.1,-.2,.3],[1.1,-.2,.3]],s=snapshot(...vectors),read=G.readTernaryRelation(s,query);
function transform(v){
 const axis=[2,3,5].map(x=>x/Math.sqrt(38)),angle=.73,c=Math.cos(angle),sn=Math.sin(angle),
  [x,y,z]=v,[a,b,d]=axis,dot=a*x+b*y+d*z;
 return [x*c+(b*z-d*y)*sn+a*dot*(1-c)+2,
  y*c+(d*x-a*z)*sn+b*dot*(1-c)-1,z*c+(a*y-b*x)*sn+d*dot*(1-c)+.5];
}
const moved=snapshot(...vectors.map(transform)),other=G.readTernaryRelation(moved,query);
assert.equal(read.state,'NEGATIVE');assert.equal(other.state,read.state);assert.equal(other.value,read.value);
contains(read.bounds,-.5);contains(other.bounds,-.5);
assert.ok(Math.max(read.bounds[0],other.bounds[0])<=Math.min(read.bounds[1],other.bounds[1]));
const point=snapshot([.6,.1,0]),first=G.readTernaryRelation(point,query);
point.positions[0]=.8;const changed=G.readTernaryRelation(point,query);
assert.equal(changed.value,first.value);assert.notEqual(changed.scalar,first.scalar,'within-region positions became one cached label');
point.positions.set([-.6,.1,0],0);assert.equal(G.readTernaryRelation(point,query).value,1);
const rotatedReference=snapshot([.6,0,0],[0,0,0],[0,1,0]);
assert.equal(G.readTernaryRelation(rotatedReference,query).value,0,'actual reference geometry was ignored');
Object.defineProperties(point,{words:{get(){throw Error('words consulted');}},labels:{get(){throw Error('labels consulted');}},
 tokens:{get(){throw Error('tokens consulted');}},pose:{get(){throw Error('stored pose consulted');}}});
const result=G.readTernaryRelation(point,query);result.bounds.fill(99);
assert.equal(G.readTernaryRelation(point,query).value,1,'diagnostic bounds became authority');
""")

    def test_interval_encloses_exact_dyadic_noise_box_corners(self):
        self.run_js(r"""
// Exact dyadics (BigInt × 2^exponent), independent of production interval
// arithmetic, compare the rational geometric score at every one of 512 corners.
const bits=new DataView(new ArrayBuffer(8));
function dyadic(x){bits.setFloat64(0,x);const b=bits.getBigUint64(0),e=Number((b>>52n)&2047n),
 sign=b>>63n?-1n:1n,m=(b&((1n<<52n)-1n))+(e?1n<<52n:0n);return [sign*m,e?e-1075:-1074];}
function add(a,b){const e=Math.min(a[1],b[1]);return [(a[0]<<BigInt(a[1]-e))+(b[0]<<BigInt(b[1]-e)),e];}
const neg=a=>[-a[0],a[1]],sub=(a,b)=>add(a,neg(b)),mul=(a,b)=>[a[0]*b[0],a[1]+b[1]];
function compare(numerator,denominator,bound){return sub(numerator,mul(denominator,dyadic(bound)))[0];}
const s=snapshot([.35,.2,.1],[.01,-.05,.02],[.9,.15,-.12]),noise=2e-5,
 result=G.readTernaryRelation(s,{...query,noise}),source=Array.from(s.positions),
 errors=source.map(x=>2**-24*Math.abs(x)+2**-150+6*noise);
assert.ok(result.bounds);assert.equal(result.value,-1);
for(let corner=0;corner<512;corner++){
 const coordinates=source.map((x,i)=>add(dyadic(x),(corner>>i)&1?dyadic(errors[i]):neg(dyadic(errors[i]))));
 let numerator=[0n,0],denominator=[0n,0];
 for(let axis=0;axis<3;axis++){
  const delta=sub(coordinates[axis],coordinates[3+axis]),anchor=sub(coordinates[6+axis],coordinates[3+axis]);
  numerator=sub(numerator,mul(delta,anchor));denominator=add(denominator,mul(anchor,anchor));
 }
 assert.ok(denominator[0]>0n);assert.ok(compare(numerator,denominator,result.bounds[0])>=0n,'lower interval misses exact corner '+corner);
 assert.ok(compare(numerator,denominator,result.bounds[1])<=0n,'upper interval misses exact corner '+corner);
}
""")

    def test_motion_uses_both_observed_references_and_actual_elapsed_time(self):
        self.run_js(r"""
const before=snapshot([.6,0,0],[0,0,0],[1,0,0],1),now=snapshot([.6,0,0],[0,0,0],[0,1,0],1.5),
 result=G.readTernaryRelation(now,{...query,previous:before,interval:.5});
assert.equal(result.value,0);assert.equal(result.motion.interval,.5);close(result.motion.scalar,1.2);contains(result.motion.bounds,1.2);
assert.throws(()=>G.readTernaryRelation(now,{...query,previous:before,interval:.25}),/INTERVAL_INVALID/);
assert.throws(()=>G.readTernaryRelation(before,{...query,previous:now}),/INTERVAL_INVALID/);
assert.throws(()=>G.readTernaryRelation(before,{...query,previous:before}),/INTERVAL_INVALID/);
assert.throws(()=>G.readTernaryRelation(now,{...query,interval:.5}),/INTERVAL_INVALID/);
const fractional=snapshot([-.5,.2,0],[0,0,0],[1,0,0],.3),previous=snapshot([-.3,.2,0],[0,0,0],[1,0,0],.2);
const measured=G.readTernaryRelation(fractional,{...query,previous,interval:.1});
assert.equal(measured.motion.interval,.3-.2);contains(measured.motion.bounds,2);
// 1 - Float64(.3) is not exactly the rounded Float64(1 - .3).
// Check its independent exact dyadic value inside the elapsed-time bounds.
const timestampRead=G.readTernaryRelation(snapshot([.1,0,0],[0,0,0],[1,0,0],1),
 {...query,previous:snapshot([0,0,0],[0,0,0],[1,0,0],.3)}),view=new DataView(new ArrayBuffer(8));
function exactDyadic(x){view.setFloat64(0,x);const bits=view.getBigUint64(0),e=Number((bits>>52n)&2047n),
 sign=bits>>63n?-1n:1n,m=(bits&((1n<<52n)-1n))+(e?1n<<52n:0n);return [sign*m,e?e-1075:-1074];}
function exactSubtract(a,b){const e=Math.min(a[1],b[1]);return [(a[0]<<BigInt(a[1]-e))-(b[0]<<BigInt(b[1]-e)),e];}
const actualDelta=exactSubtract(exactDyadic(1),exactDyadic(.3));
assert.ok(exactSubtract(actualDelta,exactDyadic(timestampRead.motion.intervalBounds[0]))[0]>=0n);
assert.ok(exactSubtract(actualDelta,exactDyadic(timestampRead.motion.intervalBounds[1]))[0]<=0n);
const unresolved=snapshot([.6,0,0],[0,0,0],[.001,0,0],1);
assert.equal(G.readTernaryRelation(now,{...query,previous:unresolved,noise:.001}).motion.bounds,null);
""")

    def test_bounds_validation_and_current_geometry_snapshots(self):
        self.run_js(r"""
const s=snapshot([.6,0,0]);
for(const point of [-1,3,.5,NaN])assert.throws(()=>G.readTernaryRelation(s,{...query,point}),/POINT_INVALID/);
for(const threshold of [0,-.1,1.1,NaN])assert.throws(()=>G.readTernaryRelation(s,{...query,threshold}),/THRESHOLD_INVALID/);
for(const noise of [-1,2,NaN])assert.throws(()=>G.readTernaryRelation(s,{...query,noise}),/NOISE_INVALID/);
assert.throws(()=>G.readTernaryRelation(s,{...query,expected:1}),/OPTIONS_INVALID/);
assert.throws(()=>G.readTernaryRelation({...s,positions:new Float64Array(9)},query),/SNAPSHOT_INVALID/);
assert.throws(()=>G.readTernaryRelation({...s,positions:Float32Array.of(NaN,0,0,0,0,0,1,0,0)},query),/POSITION_INVALID/);
assert.throws(()=>G.readTernaryRelation({...s,time:-1},query),/TIME_INVALID/);
const geometry=G.createGeometry(M.createModel({clouds:9,pointsPerCloud:16,layout:'central',distribution:'volume'}),{normalize:true}),
 current=G.observeGeometry(geometry,.5),previous=G.observeGeometry(geometry,.25),saved=current.positions.slice(),
 answer=G.readTernaryRelation(current,{point:2,origin:0,reference:1,previous});
assert.ok(Number.isFinite(answer.scalar));assert.ok(answer.bounds);assert.ok(answer.motion.bounds);
assert.deepEqual(current.positions,saved);assert.equal(answer.motion.interval,.25);
""")

    def test_batch_matches_individual_queries_with_one_admission_and_owned_outputs(self):
        self.run_js(r"""
const scans=new Map();
class CountedPositions extends Float32Array{
 [Symbol.iterator](){if(this.length===9)scans.set(this,(scans.get(this)||0)+1);return super[Symbol.iterator]();}
}
const tracked=s=>({...s,positions:new CountedPositions(s.positions)}),
 current=tracked(snapshot([-.6,.2,.1],[0,0,0],[1,0,0],2)),
 previous=tracked(snapshot([-.3,.2,.1],[0,0,0],[1,0,0],1)),
 older=tracked(snapshot([-.1,.1,.2],[0,0,0],[0,1,0],.5)),
 queries=[{...query,previous},{...query,previous,threshold:.5},{...query,previous:older,noise:.001},{...query}],
 expected=queries.map(q=>G.readTernaryRelation(current,q)),before=current.positions.slice();
scans.clear();const result=G.readTernaryRelations(current,queries);
assert.deepEqual(result,expected);assert.equal(scans.get(current.positions),1);
assert.equal(scans.get(previous.positions),1);assert.equal(scans.get(older.positions),1);
assert.notEqual(result[0],result[1]);assert.notEqual(result[0].bounds,result[1].bounds);
assert.notEqual(result[0].motion,result[1].motion);assert.notEqual(result[0].motion.bounds,result[1].motion.bounds);
result[0].bounds.fill(99);result[0].motion.bounds.fill(99);
assert.deepEqual(result[1],expected[1]);assert.deepEqual(current.positions,before);
assert.deepEqual(G.readTernaryRelations(current,[]),[]);
assert.equal(G.readTernaryRelations(current,Array.from({length:2048},()=>query)).length,2048);
for(const bad of [null,{},new Uint32Array(2),new Array(2049)])assert.throws(()=>G.readTernaryRelations(current,bad),/QUERIES_INVALID/);
assert.throws(()=>G.readTernaryRelations(current,new Array(1)),/OPTIONS_INVALID/);
assert.throws(()=>G.readTernaryRelations(current,[{...query,point:3}]),/POINT_INVALID/);
assert.throws(()=>G.readTernaryRelations(current,[null]),/OPTIONS_INVALID/);
const shared={...current,positions:new Float32Array(new SharedArrayBuffer(36))};
assert.throws(()=>G.readTernaryRelation(shared,query),/SNAPSHOT_INVALID/);
assert.throws(()=>G.readTernaryRelations(shared,[query]),/SNAPSHOT_INVALID/);
assert.throws(()=>G.readTernaryRelations(current,[{...query,previous:shared}]),/SNAPSHOT_INVALID/);
""")


if __name__ == '__main__':
    unittest.main()
