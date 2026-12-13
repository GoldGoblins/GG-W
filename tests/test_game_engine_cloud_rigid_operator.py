"""Bounded rigid-group geometric operator research, separate from the app.

Installed Node runs the production-independent numerical fixture in RAM.
Only compact aggregate evidence may be retained. No large dense matrix, model
dump, profile or tool installation is created.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=PROJECT/'tests/fixtures/cloud_rigid_operator.js'


def run_rigid_probe(mode='correctness'):
    if mode not in ('correctness','benchmark'):
        raise ValueError('RIGID_MODE_INVALID')
    if not NODE:
        raise RuntimeError('Installed Node required')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        result=subprocess.run([NODE,'--expose-gc',str(HARNESS),'--'+mode],cwd=PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=150,check=False)
        if result.returncode:
            raise AssertionError(result.stderr[-6000:])
        if len(result.stdout.encode('utf-8'))>65536:
            raise AssertionError('RIGID_SUMMARY_TOO_LARGE')
        value=json.loads(result.stdout)
        checked=scratch.check_budget()
    value['ownedScratchCleaned']=not scratch.path.exists()
    value['ownedScratchBytesReclaimed']=checked['artifact_bytes']
    return value


def write_rigid_report():
    report=run_rigid_probe('benchmark')
    report.update(date='2026-12-04',purpose='Exact rank-three rigid-group operator over up to1,048,576 positions; all outputs and ordinary group-aware control.',
        command='.\\.venv-windows\\Scripts\\python.exe -B -c "from tests.test_game_engine_cloud_rigid_operator import write_rigid_report; print(write_rigid_report())"',
        sourceVersion={str(p.relative_to(PROJECT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in (HARNESS,Path(__file__).resolve())},
        retention='Only compact aggregates and reusable source remain. All local points, inputs, transformed factors and outputs stayed in RAM.')
    text=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    if len(text.encode('utf-8'))>65536:
        raise AssertionError('RIGID_CURATED_REPORT_TOO_LARGE')
    destination=PROJECT/'knowledge/research/geometric-scaling-rigid-2026-12-04.json'
    destination.write_text(text,encoding='utf-8')
    return {'status':report['status'],'path':str(destination),'bytes':destination.stat().st_size,
            'rows':len(report['rows']),'scratchCleaned':report['ownedScratchCleaned']}


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudRigidOperatorTests(unittest.TestCase):
    def run_js(self,body):
        script="""
import assert from 'node:assert/strict';
import * as R from './tests/fixtures/cloud_rigid_operator.js';
"""+body
        result=subprocess.run([NODE,'--input-type=module','-e',script],cwd=PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=30,check=False)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_literal_dense_oracle_64_distinct_poses_and_full_outputs(self):
        result=run_rigid_probe('correctness')
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(result['posesPerShape'],64)
        self.assertEqual(result['comparedOutputs'],(32+64+128)*64*3)
        self.assertLess(result['maxAbsolute'],1e-8)
        self.assertTrue(result['ownedScratchCleaned'])

    def test_private_input_geometry_and_group_changes_invalidate_moments(self):
        self.run_js("""
const p=R.createProblem({count:64,clouds:4}),pose=R.posesAt(p,.3),cache=R.createMomentCache(p),control=R.conventionalCache(p);
assert.deepEqual(Object.keys(p).sort(),['clouds','count','groupVersion','inputVersion','localVersion'].sort());
assert.equal('moments' in cache,false);assert.equal('sums' in control,false);assert.ok(Object.isFrozen(cache));
const snap=R.snapshotProblem(p);snap.input[0]+=2;snap.local[0]+=2;
R.compare(R.geometric(p,pose,cache).out,R.generic(p,pose).out);
R.replaceInput(p,snap.input);assert.throws(()=>R.geometric(p,pose,cache),/CACHE_STALE/);assert.throws(()=>R.conventionalGrouped(p,pose,control),/CACHE_STALE/);
let fresh=R.createMomentCache(p);R.compare(R.geometric(p,pose,fresh).out,R.generic(p,pose).out);
R.replaceLocals(p,snap.local);assert.throws(()=>R.geometric(p,pose,fresh),/CACHE_STALE/);
fresh=R.createMomentCache(p);R.regroup(p,8);assert.throws(()=>R.geometric(p,R.posesAt(p,.3),fresh),/CACHE_STALE/);
R.compare(R.geometric(p,R.posesAt(p,.3),R.createMomentCache(p)).out,R.generic(p,R.posesAt(p,.3)).out);
assert.throws(()=>R.geometric(p,R.posesAt(p,.3),{}),/CACHE_STALE/);
""")

    def test_global_rotation_invariance_and_one_cloud_motion_changes_result(self):
        self.run_js("""
const p=R.createProblem({count:64,clouds:4}),pose=R.posesAt(p,.4),cache=R.createMomentCache(p),original=R.geometric(p,pose,cache).out;
const angle=.41,c=Math.cos(angle),s=Math.sin(angle),Q=[c,-s,0,s,c,0,0,0,1],rotations=new Float64Array(pose.rotations.length),centers=new Float64Array(pose.centers.length);
for(let g=0;g<p.clouds;g++)for(let row=0;row<3;row++){
 for(let col=0;col<3;col++)for(let d=0;d<3;d++)rotations[g*9+row*3+col]+=Q[row*3+d]*pose.rotations[g*9+d*3+col];
 for(let d=0;d<3;d++)centers[g*3+row]+=Q[row*3+d]*pose.centers[g*3+d];
}
R.compare(R.geometric(p,{clouds:p.clouds,rotations,centers},cache).out,original);
const moved={...pose,centers:pose.centers.slice()};moved.centers[0]+=.7;
const changed=R.geometric(p,moved,cache).out;assert.ok(changed.some((x,i)=>Math.abs(x-original[i])>1e-3));
R.compare(changed,R.literalDense(p,moved));
assert.deepEqual(original,R.geometric(p,pose,cache).out,'later poses do not mutate a returned result');
""")

    def test_full_output_buffers_limits_and_group_aware_control(self):
        self.run_js("""
for(const groups of [1,9,64,1024]){
 const p=R.createProblem({count:1024,clouds:groups}),pose=R.posesAt(p,1.3),world=new Float64Array(3072),a=new Float64Array(1024),b=new Float64Array(1024),d=new Float64Array(1024);
 const cache=R.createMomentCache(p),control=R.conventionalCache(p);
 assert.equal(R.generic(p,pose,{out:a,world}).out,a);assert.equal(R.geometric(p,pose,cache,{out:b}).out,b);
 assert.equal(R.conventionalGrouped(p,pose,control,{out:d}).out,d);R.compare(b,a);R.compare(d,a);
 assert.ok(R.typedBytes(p,{world,outputs:[a,b,d],caches:[cache,control]})<1024*1024);
}
assert.throws(()=>R.createProblem({count:1048577}),/COUNT_INVALID/);
const p=R.createProblem({count:32,clouds:4}),pose=R.posesAt(p,0);pose.rotations[0]=NaN;
assert.throws(()=>R.generic(p,pose),/ROTATION_INVALID/);
const alias=R.createProblem({count:12,clouds:4}),aliasPose=R.posesAt(alias,0);
assert.throws(()=>R.generic(alias,aliasPose,{world:aliasPose.rotations}),/ALIAS_INVALID/);
assert.throws(()=>R.generic(alias,aliasPose,{out:aliasPose.centers}),/ALIAS_INVALID/);
assert.throws(()=>R.geometric(alias,aliasPose,R.createMomentCache(alias),{out:aliasPose.centers}),/ALIAS_INVALID/);
assert.throws(()=>R.conventionalGrouped(alias,aliasPose,R.conventionalCache(alias),{out:aliasPose.centers}),/ALIAS_INVALID/);
assert.throws(()=>R.literalDense(R.createProblem({count:129,clouds:9}),R.posesAt(R.createProblem({count:129,clouds:9}),0)),/LITERAL_LIMIT/);
""")


if __name__=='__main__':
    unittest.main()
