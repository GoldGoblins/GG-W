"""Original Doom menu/save/load across owned VM and native-store restarts.

Run --build-and-verify for an owned pinned SDK/engine proof; --install-built
installs only verified application artifacts after that proof. No user state,
Main instance, SDK or raw model is retained.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend.game_engine_model_store import ModelStore
from backend.test_artifact_budget import ArtifactBudget

ROOT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
PROOF=r"""
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const kernel=Uint8Array.from(await readFile(process.env.GG_FILES_KERNEL)),asset=Uint8Array.from(await readFile(process.env.GG_FILES_WAD)),
 image=Uint8Array.from(await readFile(process.env.GG_FILES_IMAGE)),stage=process.env.GG_FILES_STAGE,
 hash=Buffer.from(await crypto.subtle.digest('SHA-256',asset)).toString('hex');
assert.equal(hash,'1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771');
const attach=m=>C.attachGuest(m,image,{ramBytes:16777216,entry:4096,clockHz:1000000,assetBytes:asset.length,assetHash:hash}),
 run=m=>C.runProcessorAsync(m,{kernel,asset,continuous:true,instructions:1000000000,budgetMs:120000,yieldEvery:64,guestNow:()=>0});
let model;
if(stage==='save'){
 const scene=S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2);
 model=attach(C.createModel(scene,O.OMNI_VOCAB,{hidden:16,context:16,seed:42}));
}else model=(await unpackModel(Uint8Array.from(await readFile(process.env.GG_FILES_INPUT)))).model;
if(stage==='reopen'){
 assert.ok(model.files);const prior=model.files.pages.map(p=>p.positions.slice()),d=O.prepareDataset(O.initSession(),{context:16,maxExamples:8}),
 learned=await C.trainAsync(model,d,{steps:2,preserveWindow:true});
 assert.equal(learned.status,'PASS');assert.deepEqual(learned.model.files.pages.map(p=>p.positions),prior);
 model=attach(learned.model);assert.equal(model.files,undefined);
}
const result=await run(model);assert.equal(result.status,'PASS');
if(stage==='save'){
 assert.equal(result.stopReason,'FILE_COMMIT',JSON.stringify({trapCode:result.trapCode,trapValue:result.trapValue,pc:result.pc,console:result.console,x10:result.processor.registers[10]}));assert.equal(result.fileCommit,true);
 const header=C.readGuestMemory(result.model,C.FILE_MEMORY_START,32),view=new DataView(header.buffer),entry=view.getUint32(8,true),length=entry&0x3ffff,offset=(entry>>>18)*512;
 assert.equal(view.getUint32(0,true),0x31534647);assert.equal(view.getUint32(4,true),1);assert.ok(length>50&&length<=0x2c000);
 assert.equal(new TextDecoder().decode(C.readGuestMemory(result.model,C.FILE_MEMORY_START+offset,4)),'123\0');
 await writeFile(process.env.GG_FILES_OUTPUT,(await packModel(result.model,{learningState:O.initSession()})).bytes);
 console.log(JSON.stringify({stage,status:'PASS',length,retired:result.retiredInstructions,checkpointBoundary:true}));
}else{
 assert.equal(result.stopReason,'HALTED');assert.equal(result.processor.devices[77]+65536*result.processor.devices[78],0,result.console);
 assert.ok(result.console.includes(stage==='resume'?'GG_FILES_SAVE_LOAD_VERIFY: PASS':'GG_FILES_REOPEN_VERIFY: PASS'),result.console);
 const closed=await C.detachGuestAsync(result.model);assert.ok(closed.files);assert.equal(closed.memory,undefined);
 await writeFile(process.env.GG_FILES_OUTPUT,(await packModel(closed,{learningState:O.initSession()})).bytes);
 console.log(JSON.stringify({stage,status:'PASS',retired:result.retiredInstructions,coordinateFileBytes:C.describe(closed).files.coordinateBytes}));
}
"""


@unittest.skipUnless(NODE and os.environ.get('GG_FILES_IMAGE'),'Owned original-engine save proof image required')
class GuestFileOriginalEngineTests(unittest.TestCase):
    def test_real_menu_123_save_load_native_restart_close_learning_and_fresh_guest_reopen(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            store=ModelStore(scratch.path/'models')
            source=None
            for stage in ('save','resume','reopen'):
                target=scratch.path/(stage+'.ggmodel')
                env=dict(os.environ,GG_FILES_STAGE=stage,GG_FILES_OUTPUT=str(target),
                         GG_FILES_INPUT=str(source or target),TEMP=str(scratch.path),TMP=str(scratch.path))
                completed=subprocess.run([NODE,'--input-type=module'],input=PROOF,cwd=ROOT,env=env,
                    capture_output=True,text=True,encoding='utf-8',timeout=170)
                self.assertEqual(completed.returncode,0,completed.stderr[-5000:])
                result=json.loads(completed.stdout.strip().splitlines()[-1]);self.assertEqual(result['status'],'PASS')
                print('Original Doom files: '+json.dumps(result,separators=(',',':')),flush=True)
                raw=target.read_bytes()
                saved=store.request('model-geometric-checkpoint',json.dumps({'file':base64.b64encode(raw).decode('ascii')}))
                self.assertEqual(saved['status'],'PASS',saved)
                loaded=store.request('model-load','geometric-checkpoint')
                self.assertEqual(loaded['status'],'PASS',loaded.get('error'))
                recovered=base64.b64decode(loaded['file']);self.assertEqual(recovered,raw)
                source=scratch.path/(stage+'-native.ggmodel');source.write_bytes(recovered)
                self.assertEqual(len(store.request('model-list','')['entries']),1)
                scratch.check_budget()
        self.assertFalse(scratch.path.exists())


def build_and_verify(install=False):
    from tools.build_geometric_doom import build,download,PUREDOOM_BASE,WAD_SHA256,WAD_BYTES,GUEST
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        output=scratch.path/'built';output.mkdir()
        result=build(output,with_kernel=True,present60=True,verify_files=True)
        wad=scratch.path/'doom1.wad';download(PUREDOOM_BASE+'doom1.wad',wad,WAD_SHA256,WAD_BYTES,scratch)
        with patch.dict(os.environ,GG_FILES_IMAGE=str(output/'doom-files-proof.bin'),
                        GG_FILES_KERNEL=str(output/'geometry_cpu.wasm'),GG_FILES_WAD=str(wad),
                        GG_GEOMETRIC_KERNEL_TEST_FILE=str(output/'geometry_cpu.wasm')):
            # unittest's decorator was evaluated before the build environment.
            GuestFileOriginalEngineTests.__unittest_skip__=False
            suite=unittest.TestSuite([
                unittest.defaultTestLoader.loadTestsFromName('tests.test_game_engine_cloud_guest_kernel.GuestKernelTests.test_file_commit_is_one_retired_boundary_and_continues_exactly_after_ack'),
                unittest.defaultTestLoader.loadTestsFromTestCase(GuestFileOriginalEngineTests)])
            verified=unittest.TextTestRunner(verbosity=2).run(suite)
            if not verified.wasSuccessful():
                repro=ROOT/'.runtime'/'doom-save-proof-089'
                repro.mkdir(parents=True,exist_ok=False)
                for name in ('doom-files-proof.bin','geometry_cpu.wasm'):shutil.copyfile(output/name,repro/name)
                shutil.copyfile(wad,repro/'doom1.wad')
                (repro/'reason.txt').write_text('Owned minimal reproduction for the unresolved original Doom save/load proof. Re-run GuestFileOriginalEngineTests with GG_FILES_IMAGE, GG_FILES_KERNEL and GG_FILES_WAD pointing to these public build inputs. No SDK or user model retained. Budget16MiB.\n',encoding='utf-8')
                raise RuntimeError('ORIGINAL_DOOM_FILES_PROOF_FAILED_MINIMAL_REPRO_KEPT')
        if install:
            for name in ('doom.bin','doom.json','geometry_cpu.wasm','geometry_cpu.json','PureDOOM-LICENSE.txt'):
                shutil.copyfile(output/name,GUEST/name)
        scratch.check_budget()
        print(json.dumps({**result,'originalSaveLoadReopenVerified':True,'installed':install,
                          'proofArtifactBytes':sum(p.stat().st_size for p in output.iterdir())}),flush=True)
    print(json.dumps({'ownedBuildAndProofScratchCleaned':not scratch.path.exists()}),flush=True)


if __name__=='__main__':
    if '--build-and-verify' in sys.argv:build_and_verify('--install-built' in sys.argv)
    else:unittest.main()
