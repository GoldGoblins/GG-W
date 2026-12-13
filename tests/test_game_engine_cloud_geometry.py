"""Hierarchical positions and motion, independently observed in bounded RAM.

No renderer, profile, copied source tree or persisted scratch is created here.
The Python checks use an independent Rodrigues transform and row-wise Gram
matrix; these checks establish geometry/math, not hardware throughput.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import unittest

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS="""
import assert from 'node:assert/strict';
import * as M from './qml/components/engine/RelationCloudMath.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
const model=options=>M.createModel({clouds:2,pointsPerCloud:8,layout:'central',distribution:'volume',...options});
const close=(a,b,tolerance=2e-6)=>assert.ok(Math.abs(a-b)<=tolerance,`${a} != ${b}`);
"""


def f32(value):
    return struct.unpack('<f',struct.pack('<f',value))[0]


def rotate(vector,omega,time):
    speed=math.sqrt(sum(v*v for v in omega))
    if not speed or not time:return list(vector)
    axis=[v/speed for v in omega];x,y,z=vector;ax,ay,az=axis
    c,s=math.cos(speed*time),math.sin(speed*time)
    d=sum(a*b for a,b in zip(axis,vector))*(1-c)
    return [x*c+(ay*z-az*y)*s+ax*d,
            y*c+(az*x-ax*z)*s+ay*d,
            z*c+(ax*y-ay*x)*s+az*d]


def rank(matrix):
    result=[list(row) for row in matrix];height=len(result);width=len(result[0]);pivot=0
    for column in range(width):
        candidate=max(range(pivot,height),key=lambda row:abs(result[row][column]),default=None)
        if candidate is None or abs(result[candidate][column])<1e-7:continue
        result[pivot],result[candidate]=result[candidate],result[pivot]
        divisor=result[pivot][column]
        result[pivot]=[v/divisor for v in result[pivot]]
        for row in range(height):
            if row!=pivot:
                factor=result[row][column]
                result[row]=[v-factor*reference for v,reference in zip(result[row],result[pivot])]
        pivot+=1
        if pivot==height:break
    return pivot


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudGeometryTests(unittest.TestCase):
    def run_js(self,source):
        result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
            capture_output=True,text=True,timeout=25)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_prepared_pose_omits_unused_world_arena_but_admits_every_source_point(self):
        self.run_js(r"""
const s=G.createGeometry(model({clouds:16,pointsPerCloud:512}));s.pointSpin.fill(0);
const Native=globalThis.Float32Array,expected=G.observeGeometry(s,1.25);let arenaAllocations=0,handle;
globalThis.Float32Array=new Proxy(Native,{construct(target,args){if(args[0]===s.count*3)arenaAllocations++;return Reflect.construct(target,args);}});
try{handle=G.prepareOwnedObservation(s,1.25);}finally{globalThis.Float32Array=Native;}
assert.equal(arenaAllocations,0,'Preparing the fixed pose must not allocate a discarded all-point world snapshot');
try{assert.deepEqual(G.observePreparedPoints(handle).positions,expected.positions);}finally{G.releaseOwnedObservation(handle);}
const last=s.localPositions.length-1,old=s.localPositions[last];s.localPositions[last]=NaN;
assert.throws(()=>G.prepareOwnedObservation(s,1.25),/POSITION_INVALID/);s.localPositions[last]=old;
assert.throws(()=>G.prepareOwnedObservation(s,Infinity),/TIME_INVALID/);
""")

    def test_owned_prepared_points_match_full_float32_pose_and_read_current_coordinates(self):
        self.run_js(r"""
const s=G.createGeometry(model({clouds:9,pointsPerCloud:32}));s.pointSpin.fill(0);
const ids=[0,7,32,158,s.count-1];
for(const time of [0,.03,.7,31.25]){
 const prepared=G.prepareOwnedObservation(s,time),full=G.observeGeometry(s,time),sparse=G.observePreparedPoints(prepared,ids),
  packed=G.observePreparedPoints(prepared,ids,null,true);
 assert.equal(sparse.positions.length,s.count*3);assert.equal(packed.positions.length,ids.length*3);assert.equal(packed.packed,true);
 for(const i of ids)assert.deepEqual(sparse.positions.slice(i*3,i*3+3),full.positions.slice(i*3,i*3+3));
 for(let n=0;n<ids.length;n++)assert.deepEqual(packed.positions.slice(n*3,n*3+3),full.positions.slice(ids[n]*3,ids[n]*3+3));
 const repeated=G.observePreparedPoints(prepared,[ids[4],ids[0],ids[4]],null,true);
 for(let n=0;n<3;n++)assert.deepEqual(repeated.positions.slice(n*3,n*3+3),full.positions.slice([ids[4],ids[0],ids[4]][n]*3,[ids[4],ids[0],ids[4]][n]*3+3));
 assert.equal(G.observePreparedPoints(prepared,[],null,true).positions.length,0);
 assert.deepEqual(G.observePreparedPoints(prepared,null,null,true).positions,full.positions);
 assert.throws(()=>G.observePreparedPoints(prepared,ids,null,1),/PACKING_INVALID/);
 assert.deepEqual(G.observePreparedPoints(prepared).positions,full.positions);
 sparse.pose.centers.fill(99);sparse.pose.frames.fill(0);
 assert.deepEqual(G.observePreparedPoints(prepared).positions,full.positions,'returned pose became authority');
 const old=s.localPositions;s.localPositions=old.slice();s.localPositions.set([.2,-.3,.4],7*3);
 assert.deepEqual(G.observePreparedPoints(prepared,[7]).positions.slice(21,24),G.observeGeometry(s,time).positions.slice(21,24));
 assert.deepEqual(G.observePreparedPoints(prepared,[7],null,true).positions,G.observeGeometry(s,time).positions.slice(21,24));
 assert.deepEqual(G.observePreparedPoints(prepared,[7],old,true).positions,full.positions.slice(21,24),'packed verification ignored its unpublished coordinate buffer');
 s.localPositions=old;
 const center=s.centers[3];s.centers[3]+=.01;assert.throws(()=>G.observePreparedPoints(prepared,[0]),/STALE/);s.centers[3]=center;
 const frames=s.frames;s.frames=frames.slice();assert.throws(()=>G.observePreparedPoints(prepared,[0]),/STALE/);s.frames=frames;
 s.pointSpin[21]=.1;assert.throws(()=>G.observePreparedPoints(prepared,[7]),/SPIN/);s.pointSpin[21]=0;
 G.releaseOwnedObservation(prepared);assert.throws(()=>G.observePreparedPoints(prepared,[0]),/PREPARED_INVALID/);
}
s.pointSpin[0]=1;assert.throws(()=>G.prepareOwnedObservation(s,.5),/SPIN/);
""")

    def test_positions_match_independent_three_axis_rodrigues_and_cloud_pose(self):
        result=self.run_js(r"""
const s=G.createGeometry(model());G.editPoint(s,0,{position:[.2,.3,.4],spin:[.7,-.3,.9]});
G.editCloud(s,0,{position:[2,1,-1],orientation:[23,-37,41],spin:[.13,.21,-.19],orbit:[.12,-.14,.18]});
const times=[0,.3,1.2],samples=times.map(t=>{const o=G.observeGeometry(s,t);return {positions:[...o.positions],centers:[...o.pose.centers],frames:[...o.pose.frames],references:[...o.references]};});
console.log(JSON.stringify({times,samples,position:[...s.localPositions.slice(0,3)],pointSpin:[...s.pointSpin.slice(0,3)],center:[...s.centers.slice(0,3)],frame:[...s.frames.slice(0,9)],cloudSpin:[...s.cloudSpin.slice(0,3)],orbit:[...s.cloudOrbit.slice(0,3)]}));
""")
        for time,actual in zip(result['times'],result['samples']):
            center=[f32(v) for v in rotate(result['center'],result['orbit'],time)]
            columns=[[f32(v) for v in rotate(result['frame'][i:i+3],result['cloudSpin'],time)] for i in (0,3,6)]
            local=rotate(result['position'],result['pointSpin'],time)
            expected=[f32(center[a]+sum(columns[col][a]*local[col] for col in range(3))) for a in range(3)]
            for got,want in zip(actual['positions'][:3],expected):self.assertAlmostEqual(got,want,delta=5e-7)
            for got,want in zip(actual['centers'][:3],center):self.assertEqual(got,want)
            for a in range(3):
                self.assertAlmostEqual(actual['references'][3+a],f32(center[a]+1.3*columns[0][a]),delta=5e-7)
                self.assertAlmostEqual(actual['references'][6+a],f32(center[a]+1.3*columns[2][a]),delta=5e-7)

    def test_every_rotation_axis_moves_a_nonparallel_point_and_preserves_volume_radius(self):
        self.run_js(r"""
for(let axis=0;axis<3;axis++){
 const s=G.createGeometry(model({clouds:1}));G.editCloud(s,0,{orientation:[0,0,0],spin:[0,0,0]});
 const spin=[0,0,0];spin[axis]=1;G.editPoint(s,0,{position:[.2,.3,.4],spin});
 const a=G.observeGeometry(s,0),b=G.observeGeometry(s,Math.PI/2);
 assert.ok(Math.hypot(...b.positions.slice(0,3).map((v,i)=>v-a.positions[i]))>.2);
 close(Math.hypot(...b.positions.slice(0,3)),Math.sqrt(.29));
 close(b.positions[axis],a.positions[axis]);
}
""")

    def test_free_volume_edits_are_atomic_and_reference_center_is_fixed(self):
        self.run_js(r"""
const s=G.createGeometry(model());const before=JSON.stringify(G.inspectGeometry(s,0));
assert.throws(()=>G.editPoint(s,0,{position:[.2,.1,.3],spin:[5,0,0]}),/SPIN/);
assert.equal(JSON.stringify(G.inspectGeometry(s,0)),before);
for(const p of [[0,0,0],[.1,.2,.3],[.7,0,0]]){G.editPoint(s,0,{position:p});close(Math.hypot(...G.inspectGeometry(s,0).position),Math.hypot(...p));}
assert.throws(()=>G.editPoint(s,0,{position:[.8,.8,0]}),/POSITION/);
const cloudBefore=JSON.stringify(G.inspectGeometry(s,0).cloudPose);
assert.throws(()=>G.editCloud(s,0,{position:[1,2,3],orientation:[181,0,0]}),/ORIENTATION/);
assert.equal(JSON.stringify(G.inspectGeometry(s,0).cloudPose),cloudBefore);
assert.throws(()=>G.editCloud(s,s.centerCloud,{position:[1,0,0]}),/CENTER_FIXED/);
assert.throws(()=>G.editCloud(s,s.centerCloud,{orbit:[0,.1,0]}),/CENTER_FIXED/);
const inspected=G.inspectGeometry(s,0);inspected.position[0]=99;inspected.cloudPose.spin[0]=99;
assert.notEqual(s.localPositions[0],99);assert.notEqual(s.cloudSpin[0],99);
assert.equal(inspected.epoch,0);
""")

    def test_observed_positions_seed_state_without_retaining_symbol_labels(self):
        self.run_js(r"""
const m=model(),source=M.positionsAt(m,0),s=G.createGeometry(m),observed=G.observeGeometry(s,0);
const origin=source.pose.centers.slice(s.centerCloud*3,s.centerCloud*3+3);
observed.positions.forEach((v,i)=>close(v,source.positions[i]-origin[i%3]));
const prior=G.observeGeometry(s,.5);m.phases.fill(NaN);m.phaseSymbols.fill(0);m.rateSymbols.fill(0);
assert.deepEqual(G.observeGeometry(s,.5).positions,prior.positions);
assert.equal(s.phaseSymbols,undefined);assert.equal(s.rateSymbols,undefined);
""")

    def test_equal_visible_positions_with_different_motion_produce_different_relations(self):
        self.run_js(r"""
const a=G.createGeometry(model()),b=G.createGeometry(model());
G.editPoint(a,0,{position:[.2,.3,.4],spin:[0,0,0]});G.editPoint(b,0,{position:[.2,.3,.4],spin:[1,2,3]});
const fa=G.sampleFeatures(a,0),fb=G.sampleFeatures(b,0);
assert.deepEqual(fa.snapshot.positions,fb.snapshot.positions);
assert.ok(fa.features.slice(6,9).some((v,i)=>Math.abs(v-fb.features[6+i])>1e-4));
assert.ok(fa.features.slice(21,24).some((v,i)=>Math.abs(v-fb.features[21+i])>1e-4));
const weight=(f,i,j)=>{let v=0;for(let k=0;k<32;k++)v+=f[i*32+k]*f[j*32+k];return v;};
assert.ok(Math.abs(weight(fa.features,0,1)-weight(fb.features,0,1))>1e-5);
assert.equal(fa.interval,1/120);assert.equal(fa.channels,32);assert.equal(fa.features.length,a.count*32);
""")

    def test_local_decomposition_and_orientation_remain_visible_to_features(self):
        self.run_js(r"""
const a=G.createGeometry(model({clouds:1})),b=G.createGeometry(model({clouds:1}));
G.editCloud(a,0,{orientation:[0,0,90],spin:[0,0,0]});G.editCloud(b,0,{orientation:[0,0,0],spin:[0,0,0]});
G.editPoint(a,0,{position:[.5,0,0],spin:[0,0,0]});G.editPoint(b,0,{position:[0,.5,0],spin:[0,0,0]});
const fa=G.sampleFeatures(a,0),fb=G.sampleFeatures(b,0);
for(let k=0;k<3;k++)close(fa.snapshot.positions[k],fb.snapshot.positions[k]);
assert.ok(fa.features.slice(0,3).some((v,i)=>Math.abs(v-fb.features[i])>.4));
assert.ok(fa.features.slice(12,21).some((v,i)=>Math.abs(v-fb.features[12+i])>.9));
""")

    def test_features_match_independent_observed_coordinate_reader(self):
        result=self.run_js(r"""
const s=G.createGeometry(model());const t=.37,sample=G.sampleFeatures(s,t),future=G.observeGeometry(s,t+sample.interval);
console.log(JSON.stringify({time:t,interval:sample.interval,features:[...sample.features.slice(0,32)],
 current:{position:[...sample.snapshot.positions.slice(0,3)],center:[...sample.snapshot.pose.centers.slice(0,3)],frame:[...sample.snapshot.pose.frames.slice(0,9)]},
 future:{position:[...future.positions.slice(0,3)],center:[...future.pose.centers.slice(0,3)],frame:[...future.pose.frames.slice(0,9)]}}));
""")
        def local(observation):
            delta=[a-b for a,b in zip(observation['position'],observation['center'])]
            return [sum(observation['frame'][3*a+k]*delta[k] for k in range(3)) for a in range(3)]
        before,after=result['current'],result['future'];a,b=local(before),local(after);h=result['interval']
        world=[v/8 for v in before['position']];velocity=[(v-u)/h/32 for u,v in zip(before['position'],after['position'])]
        expected=a+world+velocity+[v/8 for v in before['center']]+before['frame']+[(v-u)/h/8 for u,v in zip(a,b)]
        expected += [v*v for v in a]+[a[0]*a[1],a[0]*a[2],a[1]*a[2],sum(v*v for v in velocity),sum(u*v for u,v in zip(a,world))]
        self.assertEqual(len(expected),32)
        for got,want in zip(result['features'],expected):self.assertAlmostEqual(got,f32(want),delta=1e-7)

    def test_richer_gram_has_rank_above_three_and_dense_pair_values_are_finite(self):
        features=self.run_js("const s=G.createGeometry(model({clouds:4}));console.log(JSON.stringify([...G.sampleFeatures(s,.71).features]));")
        rows=[features[i:i+32] for i in range(0,len(features),32)]
        gram=[[sum(a*b for a,b in zip(left,right)) for right in rows] for left in rows]
        self.assertGreater(rank(rows),3);self.assertGreater(rank(gram),3)
        self.assertTrue(all(math.isfinite(v) for row in gram for v in row))

    def test_snapshot_reuses_buffers_and_sparse_point_observer_matches_full_scene(self):
        self.run_js(r"""
const s=G.createGeometry(model({clouds:9,pointsPerCloud:32}));const out=G.observeGeometry(s,0);
const buffers=[out.positions.buffer,out.references.buffer,out.pose.centers.buffer,out.pose.frames.buffer];
const point=new Float32Array(3);
for(const t of [0,.03,.7,3.8]){
 assert.equal(G.observeGeometry(s,t,out),out);
 assert.deepEqual([out.positions.buffer,out.references.buffer,out.pose.centers.buffer,out.pose.frames.buffer],buffers);
 for(const i of [0,7,32,158,s.count-1]){assert.equal(G.observePoint(s,i,t,point),point);assert.deepEqual(point,out.positions.slice(i*3,i*3+3));}
}
assert.throws(()=>G.observeGeometry(s,0,{positions:s.localPositions,references:out.references,pose:out.pose}),/ALIAS/);
""")

    def test_features_can_consume_exact_renderer_snapshot_and_reject_wrong_metadata(self):
        self.run_js(r"""
const s=G.createGeometry(model()),visible=G.observeGeometry(s,.4);
const sample=G.sampleFeatures(s,.4,{snapshot:visible});assert.equal(sample.snapshot,visible);
close(sample.features[3],visible.positions[0]/8,1e-7);
assert.throws(()=>G.sampleFeatures(s,.5,{snapshot:visible}),/METADATA/);
const invalid={...visible,positions:new Float32Array(3)};
assert.throws(()=>G.sampleFeatures(s,.4,{snapshot:invalid}),/SNAPSHOT/);
""")

    def test_full_size_state_memory_is_linear_and_bad_inputs_fail_before_mutation(self):
        self.run_js(r"""
const s=G.createGeometry(model({clouds:16,pointsPerCloud:512}));
assert.equal(s.count,8192);assert.equal(G.storageBytes(s),24*8192+84*16);
const sample=G.sampleFeatures(s,.2);assert.equal(sample.features.byteLength,8192*32*4);
assert.ok(sample.features.every(Number.isFinite));assert.ok(sample.features.every(v=>Math.abs(v)<=16));
assert.throws(()=>G.observeGeometry(s,-1),/TIME/);assert.throws(()=>G.observeGeometry(s,Infinity),/TIME/);
assert.throws(()=>G.editPoint(s,8192,{spin:[0,0,0]}),/INDEX/);
assert.throws(()=>G.editCloud(s,16,{spin:[0,0,0]}),/INDEX/);
assert.throws(()=>G.editPoint(s,0,{position:[NaN,0,0]}),/POSITION/);
assert.throws(()=>G.editCloud(s,0,{spin:[0,0,3]}),/SPIN/);
assert.throws(()=>G.editPoint(s,0,{unknown:1}),/EDIT/);
assert.throws(()=>G.observePoint(s,0,.2,s.localPositions.subarray(0,3)),/ALIAS/);
""")

    def test_explicit_normalized_archive_copy_preserves_relative_geometry_and_original(self):
        self.run_js(r"""
const K=await import('./qml/components/engine/RelationCloudMerkle.js');
const legacy=model({layout:'grid'});legacy.radii.fill(2);legacy.heights.fill(.5);
legacy.centers.set([-10000,300,-30,10000,-200,20]);
const bundle=await K.packModel(legacy),restored=await K.restoreModel(bundle);
const original=await K.packModel(restored),before=M.positionsAt(restored,0);
assert.throws(()=>G.createGeometry(restored),/POSITION/);
const normalized=G.createGeometry(restored,{normalize:true}),after=G.observeGeometry(normalized,0);
assert.ok(normalized.normalizationScale>0&&normalized.normalizationScale<1);
const q=normalized.normalizationScale,origin=before.pose?.centers||restored.centers;
for(let i=0;i<after.positions.length;i++)close(after.positions[i],(before.positions[i]-origin[i%3])*q,2e-6);
assert.ok(normalized.localPositions.every(Number.isFinite));assert.ok(normalized.centers.every(v=>Math.abs(v)<=8));
for(let i=0;i<normalized.count;i++)assert.ok(Math.hypot(...normalized.localPositions.slice(i*3,i*3+3))<=1+2e-7);
assert.equal((await K.packModel(restored)).root,original.root);
assert.deepEqual(M.positionsAt(restored,0).positions,before.positions);
assert.equal(restored.radii[0],2);assert.equal(restored.centers[0],-10000);
""")

    def test_normalization_is_explicit_and_regular_geometry_is_unchanged(self):
        self.run_js(r"""
const legacy=model(),before=M.positionsAt(legacy,0),strict=G.createGeometry(legacy),copy=G.createGeometry(legacy,{normalize:true});
assert.equal(strict.normalizationScale,1);assert.equal(copy.normalizationScale,1);
for(const name of ['localPositions','pointSpin','centers','frames','cloudSpin','cloudOrbit'])assert.deepEqual(copy[name],strict[name]);
assert.deepEqual(G.observeGeometry(copy,.3).positions,G.observeGeometry(strict,.3).positions);
assert.deepEqual(M.positionsAt(legacy,0).positions,before.positions);
assert.throws(()=>G.createGeometry(legacy,{normalize:1}),/NORMALIZATION/);
""")


if __name__=='__main__':unittest.main()
