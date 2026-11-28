"""Safe cold-start diagnostics through the real owned_start catch path.

Launch, private bootstrap, pipe frames and termination are explicit unit seams.
No native process starts, no signer is created, and no SDK proof is claimed.
"""
from contextlib import ExitStack
import errno
import io
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import gg_protected_restore as restore
from backend.gg_protocol_diagnostics import failure as protocol_failure
from backend import local_node_observation as observation
from backend.test_artifact_budget import ArtifactBudget


class OwnedRecoveryDiagnosticTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(prefix='gg-recovery-diagnostic-')
        self.addCleanup(temporary.cleanup)
        self.budget=ArtifactBudget(Path(temporary.name));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.root=self.budget.path
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.owner=SimpleNamespace(_closed=False,_failed=False,_db=object(),_lease=object())
        self.profile=SimpleNamespace(_closed=False,_failed=False,_db=object(),_lease=object(),
            root=self.root,public_certificate=lambda:None)
        self.node=SimpleNamespace(profile=self.profile,owner=self.owner,anchor={'genesis_hash':'a'*64},
            role='VALIDATOR',settings={},member={'host':'127.0.0.1','p2p_port':23451},
            binary=Path('PUBLIC-unused-native'),rpc_port=None,_lock=threading.RLock(),
            _node={'process':None,'_ready':None},_restore_resource=None,_closed=False,
            _stop_signal=threading.Event(),_process_owner=lambda:self.owner,
            _check_start=Mock(),_unchanged=Mock(),_native_forbidden_ports=lambda:set(),
            _native_bootstrap=lambda fresh:{'public_policy_seam':'no signer data'})
        self.child=SimpleNamespace(pid=77,stdin=io.BytesIO(),stdout=io.BytesIO())
        reserve=SimpleNamespace(bind=Mock(),getsockname=lambda:('127.0.0.1',23450),close=Mock())
        self.stack.enter_context(patch.object(restore,'_reserve_p2p_endpoint',return_value=reserve))
        self.stack.enter_context(patch.object(restore.socket,'socket',return_value=reserve))
        self.stack.enter_context(patch.object(restore.stop_control,'popen',return_value=self.child))
        self.stack.enter_context(patch('backend.gg_posix_native.launch',return_value=self.child))
        self.stack.enter_context(patch.object(restore,'contain_owned_native',return_value=SimpleNamespace(close=Mock())))
        self.stack.enter_context(patch.object(restore.threading,'Thread'))
        self.stack.enter_context(patch.object(restore.pipes,'bind_owned_pipe'))
        intent=SimpleNamespace(fresh=False,mark_input_started=Mock())
        reservation=self.stack.enter_context(patch.object(restore,'NativeStartReservation'))
        reservation.return_value.__enter__.return_value=intent
        self.stop=self.stack.enter_context(patch.object(restore,'_stop_attempt'))
        native=self.root/'native';native.mkdir()
        self.sentinel=native/'public-preserved-history.fixture'
        self.sentinel.write_bytes(b'public retained history policy fixture')

    def fail_at_history(self,error):
        def frame(resource):
            restore._recovery_progress(resource,'VERIFY_HISTORY',work_done=str(2**53+1),processed_height='10269',
                step_progress={'step':'HISTORY_REPLAY','done':'10269','total':'20000'})
            raise error
        with patch.object(restore,'_read_attempt_frame',side_effect=frame):
            with self.assertRaises(type(error)) as caught:restore.owned_start(self.node)
        self.assertIs(caught.exception,error)
        self.stop.assert_called_once()
        self.assertEqual(self.sentinel.read_bytes(),b'public retained history policy fixture')
        return self.node._recovery_progress_record[1],restore.recovery_failure(self.node)

    def test_os_failure_preserves_only_typed_numbers_owned_source_and_last_phase(self):
        error=OSError(errno.EACCES,'PRIVATE-MESSAGE must never be published',str(self.root/'PRIVATE-FILENAME'))
        error.winerror=10013
        progress,failure=self.fail_at_history(error)
        self.assertEqual(progress['phase'],'FAILED')
        self.assertEqual(progress['work_done'],str(2**53+1))
        self.assertEqual(progress['processed_height'],'10269')
        self.assertEqual(progress['last_error'],'GG_OWNED_RECOVERY_FAILED')
        self.assertNotIn('step_progress',progress)
        self.assertIs(json.loads(self.child.stdin.getvalue())['step_progress'],True)
        self.assertTrue(observation._valid_recovery(progress,'VALIDATOR'))
        self.assertEqual(failure['exception_class'],'PermissionError')
        self.assertEqual(failure['errno'],errno.EACCES)
        self.assertEqual(failure['winerror'],10013)
        self.assertRegex(failure['source'],r'^gg_protected_restore\.py:owned_start:[1-9][0-9]*$')
        self.assertEqual(failure['failed_phase'],'VERIFY_HISTORY')
        self.assertEqual(failure['work_done'],str(2**53+1))
        self.assertEqual(failure['processed_height'],'10269')
        self.assertTrue(failure['current_attempt'])
        public=json.dumps({'progress':progress,'failure':failure})
        self.assertNotIn('PRIVATE',public)
        self.assertNotIn(str(self.root),public)
        self.assertNotIn('attempt',set(failure)-{'current_attempt'})
        self.assertFalse(progress['node_ready'])
        self.assertFalse(progress['consensus_signing'])

    def test_existing_native_gg_error_code_is_unchanged(self):
        progress,failure=self.fail_at_history(ValueError('GG_PUBLIC_RECOVERY_FAILURE'))
        self.assertEqual(progress['last_error'],'GG_PUBLIC_RECOVERY_FAILURE')
        self.assertEqual(failure['last_error'],'GG_PUBLIC_RECOVERY_FAILURE')
        self.assertEqual(failure['exception_class'],'ValueError')

    def test_failed_stop_preserves_the_start_error_and_records_cleanup_error(self):
        cleanup=ValueError('GG_VALIDATOR_STOP_FAILED')
        cleanup.__cause__=TimeoutError('GG_NATIVE_STOP_PENDING')
        self.stop.side_effect=cleanup
        error=ValueError('GG_VALIDATOR_READY_TIMEOUT')
        progress,failure=self.fail_at_history(error)
        self.assertEqual(progress['last_error'],'GG_VALIDATOR_READY_TIMEOUT')
        self.assertEqual(failure['last_error'],'GG_VALIDATOR_READY_TIMEOUT')
        diagnostic=protocol_failure(error)
        self.assertEqual(diagnostic['causes'][0]['code'],'GG_VALIDATOR_READY_TIMEOUT')
        self.assertEqual(diagnostic['cleanup'],[{'type':'ValueError','code':'GG_VALIDATOR_STOP_FAILED',
            'cause':{'type':'TimeoutError','code':'GG_NATIVE_STOP_PENDING'}}])

    def test_unknown_exception_class_and_message_are_redacted(self):
        class PRIVATE_CLASS_NAME(Exception):pass
        progress,failure=self.fail_at_history(PRIVATE_CLASS_NAME('PRIVATE secret and bootstrap bytes'))
        self.assertEqual(failure['exception_class'],'OtherException')
        self.assertNotIn('PRIVATE',json.dumps(failure))
        self.assertEqual(progress['last_error'],'GG_OWNED_RECOVERY_FAILED')

    def test_failure_survives_stop_as_historical_and_is_cleared_by_new_start(self):
        progress,failure=self.fail_at_history(TypeError('PRIVATE message'))
        epoch=self.node._node
        self.node._node={'process':None,'_ready':None}
        historical=restore.recovery_failure(self.node)
        self.assertFalse(historical['current_attempt'])
        self.assertEqual(historical['processed_height'],'10269')
        self.node._node=epoch
        restore._recovery_progress(self.node._restore_resource,'STARTING')
        self.assertIsNone(restore.recovery_failure(self.node))

    def test_accessor_revalidates_metadata_and_never_returns_arbitrary_fields(self):
        self.node._recovery_failure_record=(self.node._node,dict(exception_class=['PRIVATE'],
            source='C:/PRIVATE/file.py:secret:1',errno=True,winerror='PRIVATE',failed_phase=['PRIVATE'],
            work_done='092',processed_height=str(2**63),last_error='GG_PRIVATE=value',
            bootstrap={'seed':'PRIVATE'},attempt='PRIVATE'))
        self.assertEqual(restore.recovery_failure(self.node),{'current_attempt':True})
        error=ValueError('PRIVATE')
        try:raise error
        except ValueError:diagnostic=restore._exception_diagnostic(error)
        self.assertEqual(diagnostic,{'exception_class':'ValueError'})


class ArchiveRestoreDiagnosticTests(unittest.TestCase):
    """Exercise restore_start's separate catch with declared launch/frame seams."""
    def setUp(self):
        OwnedRecoveryDiagnosticTests.setUp(self)
        self.node.role='REPLICA';self.node.node_key='b'*64
        self.node.anchor['genesis']={'public_diagnostic_seam':True}
        self.node._native_bootstrap=Mock(side_effect=AssertionError('private bootstrap must remain unrequested'))
        self.archive=self.root/'PUBLIC-unused-archive.ggfin'
        self.archive.write_bytes(b'public diagnostic fixture, not an SDK archive')
        # Only the public type gate is a policy seam. No protected profile,
        # signer, real child or native proof is constructed by this harness.
        self.stack.enter_context(patch('backend.gg_observer_profile.ObserverProfile',type(self.profile)))

    def fail_restore(self,*,native_phase=None,error=None,retire=False,replace=False):
        error=error or ValueError('GG_HISTORY')
        def frame(process):
            self.assertIs(process,self.child)
            resource=self.node._restore_resource
            restore._update_progress(resource,'SDK_START',processed=10269,verified=10269)
            if native_phase is not None:
                restore._recovery_progress(resource,native_phase,work_done=str(2**53+1),processed_height='10269')
            if replace:
                self.node._node={'process':object(),'_ready':None}
                self.node._restore_progress_record=(self.node._node,{'phase':'PUBLIC_NEW_EPOCH'})
                self.node._recovery_failure_record=(self.node._node,{
                    'exception_class':'RuntimeError','failed_phase':'INVENTORY','last_error':'GG_PUBLIC_NEW_EPOCH'})
            raise error
        if retire:
            self.stop.side_effect=lambda resource:setattr(self.node,'_node',{'process':None,'_ready':None})
        with patch.object(restore,'_read_frame',side_effect=frame):
            with self.assertRaises(type(error)) as caught:restore.restore_start(self.node,self.archive)
        self.assertIs(caught.exception,error)
        self.stop.assert_called_once_with(self.node._restore_resource)
        self.assertEqual(self.sentinel.read_bytes(),b'public retained history policy fixture')
        return restore.recovery_failure(self.node)

    def test_archive_history_failure_keeps_same_epoch_sdk_start_before_failed_progress(self):
        failure=self.fail_restore()
        self.assertEqual(failure['exception_class'],'ValueError')
        self.assertEqual(failure['last_error'],'GG_HISTORY')
        self.assertEqual(failure['failed_phase'],'SDK_START')
        self.assertEqual(failure['processed_height'],'10269')
        self.assertTrue(failure['current_attempt'])
        self.assertRegex(failure['source'],r'^gg_protected_restore\.py:_read_attempt_frame:[1-9][0-9]*$')
        self.assertEqual(self.node._restore_progress_record[1]['phase'],'FAILED')
        self.assertEqual(self.node._restore_progress_record[1]['last_error'],'GG_HISTORY')
        self.assertFalse(self.node._restore_progress_record[1]['node_ready'])
        self.node._native_bootstrap.assert_not_called()

    def test_archive_preserves_more_precise_native_phase_and_exact_large_counter(self):
        failure=self.fail_restore(native_phase='VERIFY_HISTORY')
        self.assertEqual(failure['failed_phase'],'VERIFY_HISTORY')
        self.assertEqual(failure['work_done'],str(2**53+1))
        self.assertEqual(failure['processed_height'],'10269')

    def test_archive_failure_remains_explicitly_historical_after_retirement(self):
        failure=self.fail_restore(retire=True)
        self.assertFalse(failure['current_attempt'])
        self.assertEqual(failure['failed_phase'],'SDK_START')
        self.assertEqual(failure['last_error'],'GG_HISTORY')

    def test_retired_archive_epoch_does_not_overwrite_new_attempt_diagnostics(self):
        failure=self.fail_restore(replace=True)
        self.assertEqual(failure,{'current_attempt':True,'exception_class':'RuntimeError',
            'failed_phase':'INVENTORY','last_error':'GG_PUBLIC_NEW_EPOCH'})
        self.assertEqual(self.node._restore_progress_record[1],{'phase':'PUBLIC_NEW_EPOCH'})

    def test_archive_failure_never_publishes_exception_text_paths_or_locals(self):
        error=OSError(errno.EACCES,'PRIVATE seed auth bootstrap exception text',str(self.root/'PRIVATE-FILENAME'))
        failure=self.fail_restore(error=error)
        self.assertEqual(failure['last_error'],'GG_OWNED_RESTORE_START_FAILED')
        self.assertEqual(failure['errno'],errno.EACCES)
        self.assertEqual(failure['exception_class'],'PermissionError')
        public=json.dumps({'failure':failure,'progress':self.node._restore_progress_record[1]})
        for forbidden in ('PRIVATE',str(self.root),'bootstrap','seed','auth'):
            self.assertNotIn(forbidden,public)
