"""SDK derivation scope cannot be silently widened or reordered."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


class SDKLifecyclePatchScopeTests(unittest.TestCase):
    def setUp(self):
        spec=importlib.util.spec_from_file_location('gg_sdk_lifecycle_scope',ROOT/'support/gg-consensus/sdk_overlay.py')
        self.module=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.module)
        self.records=self.module.patch_records()

    def test_exact_order_cannot_skip_cancel_or_inject_a_different_sdk_operation(self):
        for index in range(2,len(self.records)):
            changed=deepcopy(self.records);changed[index]['new']='return nil'
            with self.subTest(index=index),self.assertRaisesRegex(RuntimeError,'PATCH_SCOPE'):self.module.validate_scope(changed)
        reordered=deepcopy(self.records);reordered[2],reordered[3]=reordered[3],reordered[2]
        with self.assertRaisesRegex(RuntimeError,'PATCH_SCOPE'):self.module.validate_scope(reordered)

    def test_duplicate_transform_or_unreviewed_record_fields_cannot_pass(self):
        changed=deepcopy(self.records);changed[3]=deepcopy(changed[2])
        with self.assertRaisesRegex(RuntimeError,'PATCH_SCOPE'):self.module.validate_scope(changed)
        changed=deepcopy(self.records);changed[-1]['caller_verified']=True
        with self.assertRaisesRegex(RuntimeError,'PATCH_SCOPE'):self.module.validate_scope(changed)

    def test_all_hunks_remain_on_one_pinned_module_with_consistent_tree_identity(self):
        for field in ('module','version','upstream_h1','patched_h1'):
            changed=deepcopy(self.records);changed[-1][field]='foreign'
            with self.subTest(field=field),self.assertRaisesRegex(RuntimeError,'PATCH_SCOPE'):self.module.validate_scope(changed)

    def test_idle_scheduling_is_one_exact_whole_function_after_the_sdk_guards(self):
        index=next(i for i,record in enumerate(self.records) if record['file']=='consensus/state.go')
        record=self.records[index]
        self.assertEqual(record['file'],'consensus/state.go')
        self.assertEqual(record['old'],self.module.IDLE_PROOF_OLD)
        self.assertEqual(record['new'],self.module.IDLE_PROOF_NEW)
        self.assertEqual(record['count'],1)
        guarded=record['new'].index('if !cs.config.CreateEmptyBlocks && lastBlockMeta.NumTxs == 0')
        self.assertLess(record['new'].index('if height == cs.state.InitialHeight'),guarded)
        self.assertLess(record['new'].index('if lastBlockMeta == nil'),guarded)
        self.assertLess(guarded,record['new'].index('return !bytes.Equal(cs.state.AppHash, lastBlockMeta.Header.AppHash)'))
        self.assertIn('!bytes.Equal(cs.state.Validators.Hash(), cs.state.LastValidators.Hash())',record['new'])
        self.assertIn('!validatorsChanged && height-1 > cs.state.InitialHeight',record['new'])
        self.assertIn('lastBlockMeta.Header.ValidatorsHash, previousBlockMeta.Header.ValidatorsHash',record['new'])
        for old,new in (
                ('lastBlockMeta.NumTxs == 0','lastBlockMeta.NumTxs >= 0'),
                ('!cs.config.CreateEmptyBlocks','true'),
                ('height-1 > cs.state.InitialHeight','true'),
                ('validatorsChanged = !bytes.Equal(lastBlockMeta.Header.ValidatorsHash, previousBlockMeta.Header.ValidatorsHash)','validatorsChanged = true'),
                ('return !bytes.Equal(cs.state.AppHash, lastBlockMeta.Header.AppHash)','return false')):
            changed=deepcopy(self.records);changed[index]['new']=changed[index]['new'].replace(old,new)
            with self.subTest(change=new),self.assertRaisesRegex(RuntimeError,'PATCH_SCOPE'):
                self.module.validate_scope(changed)

    def test_idle_fixture_is_overlay_only_and_covers_actual_sdk_wake_handler(self):
        fixture=(ROOT/'support/gg-consensus/sdk_idle_proof_test.go').read_text(encoding='utf-8')
        self.assertTrue(fixture.startswith('//go:build gg_sdk_idle_proof_test\n'))
        self.assertIn('package consensus',fixture)
        self.assertIn('state.needProofBlock(test.height)',fixture)
        self.assertIn('state.handleTxsAvailable()',fixture)
        self.assertIn('state.Round, state.Step = 1, cstypes.RoundStepPrevote',fixture)
        self.assertIn('H+4 stops despite the proof clock changing again',fixture)
        self.assertIn('AssertNotCalled(t, "LoadBlockMeta", int64(6))',fixture)
        self.assertNotIn('randState(',fixture)


if __name__=='__main__':unittest.main()
