"""Approval identity and offline control boundaries; no nodes or native calls."""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import gg_local_testnet as control
from backend import gg_local_testnet_storage as storage
from backend.test_artifact_budget import ArtifactBudget
from tests.test_local_testnet_start_budget import method


class StorageControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='gg-storage-controller-')
        self.addCleanup(self.temp.cleanup)
        self.budget=ArtifactBudget(Path(self.temp.name))
        self.budget.__enter__();self.addCleanup(self.budget.__exit__,None,None,None)
        self.root=Path(self.temp.name)/'network';self.root.mkdir()
        self.entered=[]
    @contextmanager
    def stopped(self,*args,**kwargs):
        self.entered.append(True);yield object()
    def record(self):
        body=dict(schema=storage.SCHEMA,root=str(self.root),generation=7,topology_sha256='e'*64,
            genesis_hash='f'*64,tool=dict(source_sha256='c'*64,binary_sha256='d'*64),archive_eligible_bytes=100,
            plans=[dict(root=str(self.root/'data/goldgoblins/consensus-validators'/('LocalVote'+chr(65+i))/'native'),
                        genesis_hash='f'*64) for i in range(4)])
        return dict(review=body,review_sha256='a'*64)
    def mocks(self,record,markers):
        from contextlib import ExitStack
        stack=ExitStack()
        stack.enter_context(patch.object(storage,'_stopped',self.stopped))
        stack.enter_context(patch.object(storage,'_read',return_value=deepcopy(record)))
        stack.enter_context(patch.object(storage,'_topology',return_value=(dict(genesis_hash='f'*64),'e'*64)))
        stack.enter_context(patch.object(storage,'_tool',return_value=(None,None,None,record['review']['tool'])))
        stack.enter_context(patch.object(storage,'_cancel_marker',side_effect=markers))
        stack.enter_context(patch.object(control,'generation',return_value=7))
        return stack

    def test_replaced_approved_or_cli_review_rejected_under_leases_before_work(self):
        for cli in (False,True):
            with self.subTest(cli=cli):
                old=dict(review_sha256='a'*64);new=dict(review_sha256='b'*64)
                with patch.object(storage,'_stopped',self.stopped),patch.object(storage,'_read',side_effect=[old,new] if cli else [new]), \
                        patch.object(storage,'_cancel_marker',return_value=''),patch.object(storage,'_tool') as tools, \
                        patch.object(storage,'_write') as write,patch('backend.gg_consensus_wal_archive.apply') as archive:
                    with self.assertRaisesRegex(ValueError,'STORAGE_SOURCE_CHANGED'):
                        storage.apply(self.root,review_sha256=None if cli else 'a'*64)
                    tools.assert_not_called();write.assert_not_called();archive.assert_not_called()
        self.assertEqual(len(self.entered),2)

    def test_capture_and_queued_dispatch_preserve_selected_review(self):
        capture=method('main.py','_capture_local_testnet_operation');captured=[]
        bridge=SimpleNamespace(_tui_chat_context=lambda:('chat','workspace'),
            _capture_chat_native_mandate=lambda **kw:captured.append(kw))
        request=dict(summary='Offline lossless storage',context=dict(object_id='local.dagoblin.storage_apply',sha256='a'*64))
        with patch.object(control,'approval_request',return_value=request):capture(bridge,'storage_apply')
        scope=captured[0]['chat_scope'];request['context']['sha256']='b'*64
        self.assertEqual(scope['local_testnet_review_sha256'],'a'*64);self.assertEqual(scope['network'],'NONE')
        resume=method('backend/chat_surface_host.py','resume_local_testnet_operation');callbacks=[];calls=[]
        host=SimpleNamespace(_local_testnet_ui_runtime=lambda:SimpleNamespace(
            submit=lambda name,callback:callbacks.append(callback) or '{}'))
        with patch.object(control,'generation',return_value=7),patch.object(control,'storage_apply',
                side_effect=lambda **kw:calls.append(kw) or dict(state='COMPLETE')):
            resume(host,'storage_apply',review_sha256=scope['local_testnet_review_sha256'])
            scope['local_testnet_review_sha256']='c'*64;callbacks[0]()
        self.assertEqual(calls,[dict(expected_generation=7,review_sha256='a'*64)])
        with self.assertRaisesRegex(ValueError,'STORAGE_PLAN'):resume(host,'storage_apply')

    def test_empty_node_plans_allow_other_nodes_to_finish(self):
        saved=[]
        with self.mocks(self.record(),lambda *_:''),patch.object(storage,'_write',side_effect=lambda p,v:saved.append(deepcopy(v))), \
                patch('backend.gg_consensus_wal_archive.apply',side_effect=[dict(state='NOTHING_TO_ARCHIVE')]+[dict(state='COMPLETE') for _ in range(3)]) as archive:
            result=storage.apply(self.root,review_sha256='a'*64)
        self.assertEqual(archive.call_count,4);self.assertEqual(result['state'],'COMPLETE')
        self.assertFalse(result['readonly']);self.assertFalse(result['plan_available'])
        self.assertEqual(saved[-1]['result']['nodes'],4)

    def test_cancel_during_lock_wait_is_not_erased(self):
        saved=[]
        with self.mocks(self.record(),['before','after']),patch.object(storage,'_write',side_effect=lambda p,v:saved.append(deepcopy(v))), \
                patch('backend.gg_consensus_wal_archive.apply') as archive:
            with self.assertRaisesRegex(ValueError,'STORAGE_CANCELLED'):storage.apply(self.root,review_sha256='a'*64)
        archive.assert_not_called();self.assertEqual(saved[-1]['result']['state'],'INCOMPLETE')

    def test_corrupt_cache_preserved_instead_of_replaced(self):
        _,path,_=storage._paths(self.root);path.parent.mkdir(parents=True)
        original=b'{"unrecognized":"preserve for recovery"}';path.write_bytes(original)
        with patch.object(storage,'_stopped',self.stopped),patch.object(storage,'_topology',return_value=({},'e'*64)), \
                patch.object(storage,'_tool',return_value=(None,None,None,{})),patch.object(storage,'_native_review') as native:
            with self.assertRaisesRegex(ValueError,'STORAGE_PLAN'):storage.review(self.root)
        self.assertEqual(path.read_bytes(),original);native.assert_not_called()


if __name__=='__main__':unittest.main()
