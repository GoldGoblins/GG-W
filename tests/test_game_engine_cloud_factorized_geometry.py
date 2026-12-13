"""Sparse factorized geometry: exact dense oracles, large addresses and ownership."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import * as P from './qml/components/engine/RelationCloudPagedGeometry.js';
import * as F from './qml/components/engine/RelationCloudFactorizedGeometry.js';
const plain=m=>JSON.stringify(m,(_,v)=>v instanceof Uint32Array?Array.from(v):v);
function pose(angle=0){
 const centers=new Float32Array(27),frames=new Float32Array(81),c=Math.cos(angle),s=Math.sin(angle),t=1-c,
  x=1/Math.sqrt(14),y=2/Math.sqrt(14),z=3/Math.sqrt(14);
 for(let i=0;i<9;i++){
  centers.set([Math.sin(i)*3,Math.cos(i)*2,(i-4)/2],i*3);
  frames.set([x*x*t+c,y*x*t+z*s,z*x*t-y*s,x*y*t-z*s,y*y*t+c,z*y*t+x*s,
   x*z*t+y*s,y*z*t-x*s,z*z*t+c],i*9);
 }
 return {centers,frames};
}
const one=(row,column)=>({row,column,rows:1,columns:1});
function factors(rows,columns,rank,left,right,shared=pose(.4)){
 let m=F.createMatrix({rows,columns,rank,cloud:5});
 m=F.writeFactorTile(m,shared,'left',{row:0,column:0,rows,columns:rank},Int16Array.from(left));
 return F.writeFactorTile(m,shared,'right',{row:0,column:0,rows:columns,columns:rank},Int16Array.from(right));
}
function dense(rows,columns,rank,left,right){
 const out=[];for(let row=0;row<rows;row++)for(let column=0;column<columns;column++){
  let sum=0n;for(let k=0;k<rank;k++)sum+=BigInt(left[row*rank+k])*BigInt(right[column*rank+k]);out.push(sum);
 }return out;
}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudFactorizedGeometryTests(unittest.TestCase):
    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--max-old-space-size=128','--input-type=module','-e',HARNESS+source],
                cwd=PROJECT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=40)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())

    def test_four_billion_generated_entries_share_one_sparse_sphere_with_distinct_factor_capacity(self):
        self.run_js(r"""
const shared=pose(.83),m=F.createMatrix({cloud:7}),s=F.stats(m);
assert.equal(s.reservedWeights,4294967296);assert(s.reservedWeights>0xffffffff);
assert.equal(s.independentFactorWeights,16777216);assert.equal(s.logicalBytes,33554432);
assert.equal(s.allocatedPages,0);assert.equal(s.coordinateBytes,0);assert.equal(s.representation,'factorized');
let n=F.writeFactorTile(m,shared,'left',one(65535,127),new Int16Array([3]));
n=F.writeFactorTile(n,shared,'right',one(65535,127),new Int16Array([-7]));
n=F.writeFactorTile(n,shared,'left',one(0,0),new Int16Array([2]));
assert.equal(F.stats(n).allocatedPages,3);assert.equal(F.stats(n).coordinateBytes,12288);
assert.deepEqual(F.readTile(n,shared,one(65535,65535)),new Float64Array([-21]));
assert.deepEqual(F.readTile(n,shared,one(0,65535)),new Float64Array([0]));
assert.deepEqual(F.readFactorTile(n,shared,'right',one(65535,127)),new Int16Array([-7]));
assert.equal(F.validateMatrix(n,{pose:shared}),n);assert.equal(m.memory.pages.length,0);
const sample=P.sample(n.memory,{limit:37,pose:shared});assert(sample.clouds.every(cloud=>cloud===7));
const input=new Int16Array(65536);input[65535]=9;const result=await F.multiplyAsync(n,input,{pose:shared,budgetMs:15000});
assert.equal(result.status,'PASS');assert.equal(result.exactNumerators[65535],-189n);assert.equal(result.exactNumerators[0],0n);
assert.equal(result.logicalWeights,4294967296);assert.equal(result.independentFactorWeights,16777216);
assert.equal(result.visitedFactorWeights,6144);assert.equal(result.allocatedCoordinateBytes,12288);
""")

    def test_seventeen_trillion_generated_entries_have_real_far_corner_values_in_two_pages(self):
        self.run_js(r"""
const side=4194304,rank=2,shared=pose(.57),m=F.createMatrix({rows:side,columns:side,rank,cloud:7}),
 initial=F.stats(m),left=Int16Array.of(3,-5,7,11),right=Int16Array.of(13,17,19,-23);
assert.equal(F.MAX_LOGICAL_SIDE,side);assert.equal(initial.logicalWeights,17592186044416);
assert.equal(initial.independentFactorWeights,16777216);assert.equal(initial.logicalBytes,33554432);
assert.equal(initial.coordinateBytes,0);assert.equal(initial.allocatedPages,0);
let n=F.writeFactorTile(m,shared,'left',{row:side-2,column:0,rows:2,columns:rank},left);
n=F.writeFactorTile(n,shared,'right',{row:side-2,column:0,rows:2,columns:rank},right);
assert.deepEqual(F.readFactorTile(n,shared,'left',{row:side-2,column:0,rows:2,columns:rank}),left);
assert.deepEqual(F.readFactorTile(n,shared,'right',{row:side-2,column:0,rows:2,columns:rank}),right);
const oracle=dense(2,2,rank,left,right);
assert.deepEqual(F.readTile(n,shared,{row:side-2,column:side-2,rows:2,columns:2}),Float64Array.from(oracle,Number));
assert.deepEqual(F.readTile(n,pose(1.19),one(side-1,side-1)),Float64Array.of(-120));
assert.deepEqual(F.readTile(n,shared,one(0,side-1)),Float64Array.of(0));
const stats=F.stats(n);assert.equal(stats.logicalWeights,17592186044416);
assert.equal(stats.independentFactorWeights,16777216);assert.equal(stats.allocatedPages,2);assert.equal(stats.coordinateBytes,8192);
assert.ok(stats.logicalWeights>stats.independentFactorWeights);assert.equal(stats.cloud,7);
assert.equal(F.validateMatrix(n,{pose:shared}),n);assert.equal(m.memory.pages.length,0);
assert.deepEqual(n.memory.pages.map(page=>page.index),[4095,8191]);
// Extent does not relax physical factor addressing or per-tile execution work.
const maximum=F.createMatrix({rows:side,columns:side,rank:32});
assert.equal(maximum.memory.byteLength,P.MAX_SINGLE_CLOUD_BYTES);assert.equal(maximum.memory.pages.length,0);
assert.throws(()=>F.createMatrix({rows:side,columns:side,rank:33}),/FACTORIZED_MEMORY_BUDGET/);
assert.throws(()=>F.createMatrix({rows:side+1,columns:1,rank:1}),/FACTORIZED_ROWS_INVALID/);
assert.throws(()=>F.readTile(n,shared,{row:0,column:0,rows:257,columns:256}),/FACTORIZED_TILE_TOO_LARGE/);
""")

    def test_generated_tiles_and_sparse_multiply_match_independent_bigint_dense_oracle(self):
        self.run_js(r"""
const rows=3,columns=5,rank=3,left=[3,-5,7,0,9,-11,-13,15,0],right=[2,4,-6,-8,0,10,12,-14,16,0,18,20,-22,24,26],
 shared=pose(.4),m=factors(rows,columns,rank,left,right,shared),oracle=dense(rows,columns,rank,left,right),input=new Int16Array([5,-7,11,13,-17]);
assert.deepEqual(F.readTile(m,shared,{row:0,column:0,rows,columns}),Float64Array.from(oracle,Number));
assert.deepEqual(F.readTile(m,pose(1.7),{row:1,column:2,rows:2,columns:3}),
 Float64Array.from([oracle[7],oracle[8],oracle[9],oracle[12],oracle[13],oracle[14]],Number));
assert.deepEqual(F.readFactorTile(m,shared,'left',{row:0,column:1,rows:3,columns:2}),new Int16Array([-5,7,9,-11,15,0]));
const expected=Array.from({length:rows},(_,row)=>{
 let sum=0n;for(let column=0;column<columns;column++)sum+=oracle[row*columns+column]*BigInt(input[column]);return sum;
}),result=await F.multiplyAsync(m,input,{pose:shared,budgetMs:15000});
assert.equal(result.status,'PASS');assert.deepEqual(result.exactNumerators,expected);
assert.deepEqual(result.output,Float64Array.from(expected,Number));assert.equal(result.outputScale,1073741824);
assert.equal(F.stats(m).generatedWeightScale,1048576);assert.equal(result.visitedFactorWeights,(rows+columns)*rank);
""")

    def test_bigint_output_preserves_exact_numerator_above_double_integer_precision(self):
        self.run_js(r"""
const rank=512,left=new Int16Array(rank).fill(32767),right=new Int16Array(4*rank).fill(32767),input=new Int16Array([32767,32767,32767,32766]);
left[0]=32766;const m=factors(1,4,rank,left,right),oracle=dense(1,4,rank,left,right);
let expected=0n;for(let i=0;i<4;i++)expected+=oracle[i]*BigInt(input[i]);
assert(expected>2n**53n);assert.notEqual(BigInt(Number(expected)),expected);
const result=await F.multiplyAsync(m,input,{pose:pose(.4),budgetMs:15000});
assert.equal(result.status,'PASS');assert.deepEqual(result.exactNumerators,[expected]);assert.equal(result.output[0],Number(expected));
assert.equal(F.stats(m).allocatedPages,2);assert.equal(result.independentFactorWeights,2560);
""")

    def test_ownership_precedes_callbacks_and_async_yields_for_shape_pose_input_and_pages(self):
        self.run_js(r"""
const shared=pose(.4),left=[3,-5,7,9],right=[2,-4,6,-8,10,-12],m=factors(2,3,2,left,right,shared),input=new Int16Array([5,7,11]),
 oracle=dense(2,3,2,left,right),expected=[0n,0n];
for(let row=0;row<2;row++)for(let column=0;column<3;column++)expected[row]+=oracle[row*3+column]*BigInt(input[column]);
let changed=false;const result=await F.multiplyAsync(m,input,{pose:shared,budgetMs:15000,shouldCancel:()=>{
 if(!changed){changed=true;m.rows=3;m.columns=2;m.memory.pages[0].cells.fill(0);m.memory.byteLength+=4;
  input.fill(99);shared.centers.fill(99);shared.frames.fill(0);}return false;
}});assert.equal(result.status,'PASS');assert.deepEqual(result.exactNumerators,expected);
const source=factors(2,3,2,left,right),snapshot=F.cloneMatrixAsync(source,{pose:pose(.4)});
source.rank=1;source.memory.pages[0].cells.fill(0);const copy=await snapshot;
assert.equal(copy.rank,2);assert.deepEqual(F.readFactorTile(copy,pose(.4),'left',{row:0,column:0,rows:2,columns:2}),Int16Array.from(left));
""")

    def test_public_factor_writes_are_owned_atomic_and_cancellation_does_not_change_source(self):
        self.run_js(r"""
const shared=pose(.2),m=F.createMatrix({rows:4,columns:5,rank:3,cloud:8}),values=new Int16Array([1,2,3]),tile={row:2,column:0,rows:1,columns:3};
const n=F.writeFactorTile(m,shared,'left',tile,values,{shouldCancel:()=>{values.fill(99);m.rows=3;m.columns=6;return false;}});
assert.equal(n.rows,4);assert.equal(n.columns,5);assert.deepEqual(F.readFactorTile(n,shared,'left',tile),new Int16Array([1,2,3]));
const before=plain(n);assert.throws(()=>F.writeFactorTile(n,shared,'right',tile,new Int16Array([7,8,9]),{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
assert.equal(plain(n),before);const copy=F.cloneMatrix(n);assert.notEqual(copy.memory.pages[0].cells.buffer,n.memory.pages[0].cells.buffer);
copy.memory.pages[0].cells.fill(0);assert.equal(plain(n),before);
""")

    def test_budget_and_cancel_return_no_partial_output_and_do_not_mutate_source(self):
        self.run_js(r"""
const m=factors(2,3,2,[1,2,3,4],[5,6,7,8,9,10]),input=new Int16Array([3,5,7]),before=plain(m);
const result=await F.multiplyAsync(m,input,{pose:pose(.4),budgetMs:.000001});
assert.equal(result.status,'BUDGET');assert.equal(result.output,null);assert.equal(result.exactNumerators,null);assert.equal(plain(m),before);
await assert.rejects(F.multiplyAsync(m,input,{pose:pose(.4),budgetMs:0,shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
assert.equal(plain(m),before);
const zero=F.createMatrix({rows:3,columns:4,rank:2}),pass=await F.multiplyAsync(zero,new Int16Array([1,2,3,4]),{budgetMs:0});
assert.equal(pass.status,'PASS');assert.equal(pass.visitedFactorWeights,0);assert.deepEqual(pass.exactNumerators,[0n,0n,0n]);
""")

    def test_shape_work_limits_padding_and_invalid_original_pose_are_rejected(self):
        self.run_js(r"""
for(const options of [{rows:0},{columns:4194305},{rank:0},{rank:513},{rows:1048576,columns:1048576,rank:512}])
 assert.throws(()=>F.createMatrix(options),/FACTORIZED_/);
const m=F.createMatrix({rows:3,columns:4,rank:1,cloud:2}),n=F.writeFactorTile(m,pose(),'right',one(3,0),new Int16Array([7]));
const h=P.prepareMemory(n.memory,pose());P.write16(h,14,9);P.releaseMemory(h);
assert.throws(()=>F.validateMatrix(n),/FACTORIZED_PADDING_INVALID/);
const big=F.createMatrix({rows:512,columns:512,rank:512});
assert.throws(()=>F.readTile(big,pose(),{row:0,column:0,rows:256,columns:256}),/FACTORIZED_TILE_WORK_LIMIT/);
assert.throws(()=>F.readFactorTile(big,pose(),'dense',one(0,0)),/FACTORIZED_FACTOR_INVALID/);
assert.throws(()=>F.writeFactorTile(big,pose(),'left',one(0,0),new Uint16Array([3])),/FACTORIZED_VALUES_INVALID/);
for(const bad of [{centers:new Float32Array(new SharedArrayBuffer(108)),frames:pose().frames},
 {centers:new Float32Array(new ArrayBuffer(112),4,27),frames:pose().frames}]){
 let code;try{F.cloneMatrix(m,{pose:bad});assert.fail('accepted invalid pose');}catch(error){code=error.message;}
 await assert.rejects(F.cloneMatrixAsync(m,{pose:bad}),error=>error.message===code);
}
""")
