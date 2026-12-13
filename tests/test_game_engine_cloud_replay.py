"""One-anchor deterministic resident CPU replay, without a state/frame tape."""
import unittest

from tests import test_game_engine_cloud_processor as fixture


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudReplayTests(unittest.TestCase):
    def run_js(self, source, timeout=90):
        return fixture.RelationCloudProcessorTests.run_js(self,
            "import * as Replay from './qml/components/engine/RelationCloudReplay.js';\n"+source, timeout)

    def test_forward_backward_and_same_point_match_straight_instruction_execution(self):
        self.run_js(r"""
const program=Uint32Array.of(I(2,0,256),I(1,1,1),ST(2,1),J(0,-8)),anchor=C.attachProgram(model(),program),
 before=plain(anchor),h=Replay.createReplay(anchor);
try{
 assert.equal(Replay.replayStats(h).historySnapshotCount,0);assert.equal(Replay.replayStats(h).retainedSnapshotCount,1);
 for(const target of [1000,513,128,999,999,0,301]){
  const expected=target?(await C.runProcessorAsync(anchor,{instructions:target,continuous:true,budgetMs:15000,yieldEvery:4})).model:anchor,
   result=await Replay.seekReplay(h,target,{budgetMs:15000}),snapshot=Replay.snapshotReplay(h);
  assert.equal(result.status,'PASS');assert.equal(result.currentInstructions,target);
  assert.deepEqual(snapshot,expected);assert.deepEqual(C.inspectProcessor(snapshot),C.inspectProcessor(expected));
  assert.equal(C.inspectProcessor(snapshot).retired,target);
  if(result.fromInstructions>target)assert.equal(result.recomputedFromAnchor,true);
  if(result.fromInstructions===target)assert.equal(result.executedInstructions,0);
  assert(Replay.replayStats(h).retainedSnapshotCount<=2);assert.equal(Replay.replayStats(h).historySnapshotCount,0);
 }
 assert.equal(plain(anchor),before);
}finally{assert.equal(Replay.releaseReplay(h),true);assert.equal(Replay.releaseReplay(h),false);}
""")

    def test_retained_bytes_are_constant_after_many_loop_steps_and_outputs_own_their_arrays(self):
        self.run_js(r"""
const program=Uint32Array.of(I(2,0,256),I(1,1,1),ST(2,1),J(0,-8)),source=C.attachProgram(model(),program),
 original=C.cloneModel(source),h=Replay.createReplay(source);
source.scene.geometry.localPositions.fill(0);
try{
 assert.deepEqual(Replay.snapshotReplay(h),original);
 const first=await Replay.seekReplay(h,1,{budgetMs:15000});assert.equal(first.status,'PASS');
 const size=Replay.replayStats(h).retainedArrayBytes;
 await Replay.seekReplay(h,1000,{budgetMs:15000});assert.equal(Replay.replayStats(h).retainedArrayBytes,size);
 await Replay.seekReplay(h,641,{budgetMs:15000});assert.equal(Replay.replayStats(h).retainedArrayBytes,size);
 const retained=Replay.snapshotReplay(h),snapshot=Replay.snapshotReplay(h);
 snapshot.scene.geometry.localPositions.fill(0);assert.deepEqual(Replay.snapshotReplay(h),retained);
 assert.equal(Replay.replayStats(h).retainedSnapshotCount,2);assert.equal(Replay.replayStats(h).historySnapshotCount,0);
 await Replay.seekReplay(h,0,{budgetMs:15000});assert.equal(Replay.replayStats(h).retainedSnapshotCount,1);
 assert.deepEqual(Replay.snapshotReplay(h),original);
 assert.match(Replay.replayStats(h).byteScope,/in-flight/);
}finally{Replay.releaseReplay(h);}
""")

    def test_budget_cancel_and_callback_fault_leave_previous_committed_state_exact(self):
        self.run_js(r"""
const program=Uint32Array.of(I(1,1,1),J(0,-4)),source=C.attachProgram(model(),program),h=Replay.createReplay(source);
try{
 await Replay.seekReplay(h,21);const before=Replay.snapshotReplay(h),index=Replay.replayStats(h).currentInstructions;
 const expired=await Replay.seekReplay(h,1000,{budgetMs:Number.MIN_VALUE});assert.equal(expired.status,'BUDGET');
 assert.deepEqual(Replay.snapshotReplay(h),before);assert.equal(Replay.replayStats(h).currentInstructions,index);
 let cancel=false,progress=0;
 await assert.rejects(Replay.seekReplay(h,1000,{budgetMs:0,shouldCancel:()=>cancel,onProgress:event=>{
  for(const value of Object.values(event))assert(['number','boolean'].includes(typeof value));
  assert.equal(Object.isFrozen(event),true);progress++;if(event.executedInstructions>=7)cancel=true;
 }}),/REPLAY_CANCELLED/);
 assert(progress>1);assert.deepEqual(Replay.snapshotReplay(h),before);assert.equal(Replay.replayStats(h).currentInstructions,index);
 await assert.rejects(Replay.seekReplay(h,1000,{onProgress:event=>{if(event.executedInstructions>=4)throw new Error('TEST_CALLBACK_FAULT');}}),/TEST_CALLBACK_FAULT/);
 assert.deepEqual(Replay.snapshotReplay(h),before);assert.equal(Replay.replayStats(h).busy,false);
 const success=await Replay.seekReplay(h,41,{budgetMs:0});assert.equal(success.status,'PASS');
}finally{Replay.releaseReplay(h);}
""")

    def test_early_halt_and_illegal_instruction_do_not_commit_partial_work(self):
        self.run_js(r"""
for(const end of [HALT,0xffffffff,0x00000073]){
 const source=C.attachProgram(model(),Uint32Array.of(I(1,0,17),end)),h=Replay.createReplay(source);
 try{
  const result=await Replay.seekReplay(h,2),snapshot=Replay.snapshotReplay(h);
  assert.equal(result.status,end===HALT?'HALTED':'UNREACHABLE');assert.equal(result.reachableInstructions,1);
  assert.equal(result.currentInstructions,0);assert.deepEqual(snapshot,source);
  assert.equal(Replay.replayStats(h).currentInstructions,0);
  assert.equal((await Replay.seekReplay(h,1)).status,'PASS');assert.equal(C.inspectProcessor(Replay.snapshotReplay(h)).registers[1],17);
 }finally{Replay.releaseReplay(h);}
}
""")

    def test_busy_reentrancy_and_release_while_running_cannot_adopt_late_state(self):
        self.run_js(r"""
const source=C.attachProgram(model(),Uint32Array.of(I(1,1,1),J(0,-4))),h=Replay.createReplay(source);let nested=null,checked=false;
try{
 const result=await Replay.seekReplay(h,25,{onProgress:()=>{
  if(checked)return;checked=true;nested=Replay.seekReplay(h,1);nested.catch(()=>{});
  assert.throws(()=>Replay.snapshotReplay(h),/REPLAY_BUSY/);assert.equal(Replay.replayStats(h).busy,true);
 }});
 assert.equal(result.status,'PASS');await assert.rejects(nested,/REPLAY_BUSY/);
 assert.equal(Replay.replayStats(h).currentInstructions,25);
}finally{Replay.releaseReplay(h);}
const released=Replay.createReplay(source);let count=0;
await assert.rejects(Replay.seekReplay(released,1000,{onProgress:event=>{
 if(event.executedInstructions>=5&&!count++){assert.equal(Replay.releaseReplay(released),true);}
}}),/REPLAY_CANCELLED/);
assert.throws(()=>Replay.snapshotReplay(released),/REPLAY_HANDLE_INVALID/);
assert.throws(()=>Replay.replayStats(released),/REPLAY_HANDLE_INVALID/);
assert.equal(Replay.releaseReplay(released),false);
""")

    def test_guest_external_options_and_invalid_targets_are_rejected_and_anchor_may_be_nonzero(self):
        self.run_js(r"""
const source=C.attachProgram(model(),Uint32Array.of(I(1,1,1),J(0,-4))),advanced=(await C.runProcessorAsync(source,{instructions:17})).model,
 h=Replay.createReplay(advanced),guest=C.attachGuest(model(),Uint8Array.of(0x73,0,0x10,0),{entry:0});
assert.throws(()=>Replay.createReplay(guest),/REPLAY_RESIDENT_RV32I_REQUIRED/);
assert.throws(()=>Replay.createReplay(model()),/REPLAY_RESIDENT_RV32I_REQUIRED/);
try{
 assert.equal(Replay.replayStats(h).anchorRetiredInstructions,17);
 for(const target of [-1,.5,NaN,Infinity,Number.MAX_SAFE_INTEGER])await assert.rejects(Replay.seekReplay(h,target),/REPLAY_TARGET_INVALID/);
 for(const options of [{budgetMs:-1},{budgetMs:Infinity},{shouldCancel:true},{onProgress:3},{guestNow:()=>0},{inputEvents:()=>[]}])
  await assert.rejects(Replay.seekReplay(h,1,options),/REPLAY_(BUDGET|CALLBACK|OPTIONS)_INVALID/);
 assert.deepEqual(Replay.snapshotReplay(h),advanced);
 const result=await Replay.seekReplay(h,9),expected=await C.runProcessorAsync(advanced,{instructions:9});
 assert.equal(result.status,'PASS');assert.deepEqual(Replay.snapshotReplay(h),expected.model);
 assert.equal(C.inspectProcessor(Replay.snapshotReplay(h)).retired,26);
}finally{Replay.releaseReplay(h);}
""")

    def test_replay_preserves_the_bound_factor_learner_and_general_matrix_state(self):
        self.run_js(r"""
const learned=C.enableFactorLearning(model()),source=C.attachProgram(learned,Uint32Array.of(I(1,1,1),J(0,-4))),
 original=C.cloneModel(source),h=Replay.createReplay(source);
try{
 const expected=(await C.runProcessorAsync(source,{instructions:257})).model;
 await Replay.seekReplay(h,257);assert.deepEqual(Replay.snapshotReplay(h),expected);
 assert.deepEqual(Replay.snapshotReplay(h).tensor,source.tensor);
 await Replay.seekReplay(h,19);assert.deepEqual(Replay.snapshotReplay(h).tensor,source.tensor);
 await Replay.seekReplay(h,0);assert.deepEqual(Replay.snapshotReplay(h),original);
}finally{Replay.releaseReplay(h);}
""")
