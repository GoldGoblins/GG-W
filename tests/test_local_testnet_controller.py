"""Controller admission, storage and public observations; no native launches."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import gg_local_testnet as local
from backend.gg_local_testnet_limits import MAX_STORAGE_BYTES
from backend.gg_local_testnet_process import bytes_used,exception_location
from backend import gg_local_testnet_process as process
from backend.test_artifact_budget import ArtifactBudget


class LocalTestnetControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-local-controller-')
        self.addCleanup(self.temp.cleanup)
        self.budget = ArtifactBudget(Path(self.temp.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path/'network'

    def test_status_creates_no_profiles_directory_or_process(self):
        with patch.object(local, '_spawn', side_effect=AssertionError('unexpected launch')):
            value = local.status(self.root)
        self.assertEqual(value['state'], 'NOT_PREPARED')
        self.assertFalse(self.root.exists())

    def test_empty_work_renew_bridge_has_closed_modes_and_never_widens_host_commands(self):
        valid=dict(index=0,mode='review',producer_slot=0,expected_core='a'*64)
        self.assertEqual(local._work_renew_parameters(**valid),valid)
        for change in ({'index':True},{'producer_slot':2},{'mode':'protocol.mine_start'},
                       {'expected_core':'bad'},{'review_id':'b'*32},{'attempts':1}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                local._work_renew_parameters(**{**valid,**change})
        for mode,options in (('confirm',{}),('confirm',{'review_id':'b'*32,'attempts':True}),
                             ('cancel',{'review_id':'b'*32,'attempts':1})):
            with self.subTest(mode=mode,options=options),self.assertRaises(ValueError):
                local._work_renew_parameters(**{**valid,'mode':mode,**options})
        payload=dict(valid,generation=0,owner_instance='c'*32)
        with self.assertRaises(ValueError):local._work_renew_payload(dict(payload,host_command='protocol.operation_sign'))
        self.assertNotIn('protocol.work_renew_review',local.HOST_COMMANDS)
        self.assertNotIn('protocol.work_renew_confirm',local.HOST_COMMANDS)

    def test_work_renew_queue_result_is_exact_action_and_owner_generation_bound(self):
        root=local._root(self.root,create=True);owner={'pid':os.getpid(),'created':0,'instance':'c'*32}
        local.atomic_json(root/'owner.json',owner)
        with patch.object(local,'live_owner',return_value=owner),patch.object(local,'status',return_value={'state':'RUNNING'}), \
                patch.object(local,'_spawn',side_effect=AssertionError('no actors')):
            queued=local.client_work_renew(0,'review',0,'a'*64,root=root,expected_generation=0)
            duplicate=local.client_work_renew(0,'review',0,'a'*64,root=root,expected_generation=0)
        self.assertEqual(queued['command_id'],duplicate['command_id'])
        value=local.work_renew_result(queued['command_id'],root=root,expected_generation=0)
        self.assertEqual(value['state'],'PENDING');self.assertEqual(value['target']['expected_core'],'a'*64)
        self.assertEqual(value['target']['owner_instance'],owner['instance'])
        db=local.connect(root)
        try:
            db.execute("UPDATE commands SET state='DONE',result=? WHERE id=?",(json.dumps(
                {'state':'WORK_RENEWAL_REVIEW','core_id':'a'*64,'payment_count':0,'sequence':'26'}),queued['command_id']))
        finally:db.close()
        self.assertEqual(local.work_renew_result(queued['command_id'],root=root)['result']['sequence'],'26')
        with self.assertRaises(ValueError):local._read_command_result(queued['command_id'],'CLIENT_HOST',root)
        local.atomic_json(root/'owner.json',dict(owner,instance='d'*32))
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):local.work_renew_result(queued['command_id'],root=root)
        local.atomic_json(root/'owner.json',owner)
        local.atomic_json(root/'control-generation.json',{'schema':'gg.local-testnet.generation.v1','generation':1})
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):
            local.work_renew_result(queued['command_id'],root=root,expected_generation=0)

    def test_controller_preserves_explicit_larger_budget_at_process_boundary(self):
        with patch.object(local, '_spawn') as spawn:
            local.start(self.root, seconds=300, max_bytes=1024*1024**2)
        spawn.assert_called_once_with(self.root, 300, 1024*1024**2)
        with patch.object(local, '_spawn') as spawn:
            local.start(self.budget.path/'larger-network', seconds=300, max_bytes=2 * 1024**3)
        spawn.assert_called_once_with(self.budget.path/'larger-network', 300, 2 * 1024**3)
        with patch.object(local, '_spawn') as spawn:
            local.start(self.budget.path/'default-network')
        spawn.assert_called_once_with(self.budget.path/'default-network', 900, 512*1024**2)
        with patch.object(local, '_spawn', side_effect=AssertionError('invalid launch')):
            with self.assertRaisesRegex(ValueError,'GG_LOCAL_TESTNET_BUDGET'):
                local.start(self.root, max_bytes=MAX_STORAGE_BYTES+1)

    def test_helper_entrypoint_honors_default_explicit_and_oversized_budgets(self):
        base = ['gg_local_testnet_process.py','--root',str(self.root),
                '--tools',str(self.root/'tools'),'--observations',str(self.root/'observations'),
                '--instance','fixture']
        for extra, expected in (([],512*1024**2),(['--max-bytes',str(1024*1024**2)],1024*1024**2),
                                (['--max-bytes',str(2 * 1024**3)],2 * 1024**3)):
            with self.subTest(extra=extra), patch.object(sys,'argv',base+extra), patch.object(process,'run',return_value=0) as run:
                self.assertEqual(process.main(),0)
                self.assertEqual(run.call_args.args[0].max_bytes,expected)
        with patch.object(sys,'argv',base+['--max-bytes',str(MAX_STORAGE_BYTES+1)]), patch.object(process,'run') as run:
            self.assertEqual(process.main(),2)
            run.assert_not_called()

    def test_stop_arriving_after_priority_lookup_finishes_cleanly_without_work_dispatch(self):
        root = local._root(self.root, create=True)
        original_connect = local.connect
        injected = []
        lifecycle = []

        class LateStopCursor:
            def __init__(self, cursor, connection):
                self.cursor, self.connection = cursor, connection
            def fetchone(self):
                row = self.cursor.fetchone()
                if not injected:
                    self.assert_empty(row)
                    self.connection.execute('INSERT INTO commands(id,action,payload,state,created) VALUES(?,?,?,?,?)',
                        ('late-stop', 'STOP', '{}', 'PENDING', time.time()))
                    injected.append(True)
                return row
            @staticmethod
            def assert_empty(row):
                if row is not None:
                    raise AssertionError('late STOP fixture must start with an empty command queue')

        class RacingConnection:
            def __init__(self, connection):
                self.connection = connection
            def execute(self, sql, *args):
                cursor = self.connection.execute(sql, *args)
                if sql == "SELECT * FROM commands WHERE state='PENDING' AND action='STOP' ORDER BY created LIMIT 1":
                    return LateStopCursor(cursor, self.connection)
                return cursor
            def close(self):
                self.connection.close()

        class IdleEngine:
            def __init__(self, *args):
                self.state = 'RUNNING'
            def status(self):
                return dict(state=self.state, nodes=[], live=self.state == 'RUNNING')
            def request_stop(self):
                lifecycle.append('request_stop')
            def stop(self):
                lifecycle.append('stop')
                self.state = 'STOPPED'
                return self.status()
            def close(self):
                lifecycle.append('close')
                return self.stop()

        def unexpected_work(*args, **kwargs):
            raise AssertionError('STOP must never enter the ordinary work executor')
        executor = SimpleNamespace(submit=unexpected_work,
            shutdown=lambda **kwargs: lifecycle.append('executor_shutdown'))
        args = SimpleNamespace(root=str(root), tools=str(root/'tools'),
            observations=str(root/'observations'), seconds=30, max_bytes=512*1024**2)
        with patch.dict(os.environ, {}), patch.object(process.sys, 'path', list(sys.path)), patch.object(local, 'connect',
                side_effect=lambda path: RacingConnection(original_connect(path))), \
                patch('backend.gg_local_testnet_worker.LocalTestnetEngine', IdleEngine), \
                patch.object(process, 'ThreadPoolExecutor', return_value=executor), \
                patch.object(process.signal, 'signal'), patch.object(process, 'bytes_used', return_value=0), \
                patch.object(process.time, 'sleep'):
            exit_code = process.run(args)
        self.assertEqual(exit_code, 0)
        self.assertEqual(injected, [True])
        self.assertLess(lifecycle.index('stop'), lifecycle.index('close'))
        db = original_connect(root)
        try:
            row = db.execute('SELECT action,state,result FROM commands WHERE id=?', ('late-stop',)).fetchone()
        finally:
            db.close()
        self.assertEqual(row['action'], 'STOP')
        self.assertEqual(row['state'], 'DONE')
        self.assertEqual(json.loads(row['result']), {'state': 'STOPPED'})
        final = local.read_json(root/'status.json')
        self.assertEqual(final['state'], 'STOPPED')
        self.assertFalse(final.get('last_error'))
        self.budget.check_budget()

    def test_windows_venv_spawn_preserves_environment_and_actual_process_identity(self):
        if os.name != 'nt' or os.path.normcase(sys.executable) == os.path.normcase(getattr(sys, '_base_executable', sys.executable)):
            self.skipTest('Windows venv redirector regression')
        captured = {}
        class CapturedLaunch(Exception):
            pass
        def capture(argv, **kwargs):
            captured.update(argv=list(argv), env=dict(kwargs['env']))
            raise CapturedLaunch()
        with patch.object(local.subprocess, 'Popen', side_effect=capture):
            with self.assertRaises(CapturedLaunch):
                local._spawn(self.root, 45, 512*1024**2)
        self.assertEqual(captured['argv'][0], sys._base_executable)
        self.assertEqual(captured['env']['__PYVENV_LAUNCHER__'], sys.executable)
        self.assertEqual(captured['argv'][1:4], ['-X','utf8','-B'])
        self.assertEqual(captured['argv'][captured['argv'].index('--root')+1], str(self.root))
        self.assertFalse((self.root/'owner.json').exists())
        import Crypto
        code = ('import os,sys,json,Crypto; print(json.dumps(dict(pid=os.getpid(),'
                'prefix=sys.prefix,executable=sys.executable,crypto=Crypto.__file__)))')
        child = subprocess.Popen([captured['argv'][0],'-X','utf8','-B','-c',code],
            env=captured['env'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            stdout, stderr = child.communicate(timeout=5)
            self.assertEqual(child.returncode, 0, 'harmless venv child failed')
            self.assertLess(len(stdout)+len(stderr), 4096)
            value = json.loads(stdout)
            self.assertEqual(value['pid'], child.pid)
            self.assertEqual(value['prefix'], sys.prefix)
            self.assertEqual(value['executable'], sys.executable)
            self.assertEqual(value['crypto'], Crypto.__file__)
        finally:
            if child.poll() is None:
                child.kill(); child.wait(timeout=5)

    def test_nonredirected_spawn_does_not_add_venv_override(self):
        captured = {}
        class CapturedLaunch(Exception):
            pass
        def capture(argv, **kwargs):
            captured.update(argv=list(argv), env=dict(kwargs['env']))
            raise CapturedLaunch()
        with patch.object(sys, '_base_executable', sys.executable), patch.object(local.subprocess, 'Popen', side_effect=capture):
            with self.assertRaises(CapturedLaunch):
                local._spawn(self.root, 45, 512*1024**2)
        self.assertEqual(captured['argv'][0], sys.executable)
        self.assertNotIn('__PYVENV_LAUNCHER__', captured['env'])

    def test_failed_command_location_excludes_exception_values_paths_and_locals(self):
        def rejected():raise RuntimeError('SENSITIVE_PRIVATE_PAYLOAD')
        try:rejected()
        except RuntimeError as error:location=exception_location(error)
        self.assertEqual(set(location),{'type','function','file','line'})
        self.assertEqual(location['function'],'rejected')
        self.assertEqual(location['file'],'test_local_testnet_controller.py')
        self.assertEqual(location['type'],'RuntimeError')
        self.assertNotIn('SENSITIVE_PRIVATE_PAYLOAD',json.dumps(location))
        self.assertFalse(Path(location['file']).is_absolute())
        self.assertIsNone(exception_location(ValueError('SENSITIVE_PRIVATE_PAYLOAD')))

    def test_stop_fences_already_approved_start_before_native_admission(self):
        captured = local.generation(self.root)
        local.stop(self.root)
        with patch.object(local, '_spawn', side_effect=AssertionError('late launch')):
            value = local.start(self.root, expected_generation=captured)
        self.assertTrue(value['cancelled'])
        self.assertFalse((self.root/'data').exists())
        self.assertFalse((self.root/'control.sqlite').exists())

    def test_distinct_node_commands_report_busy_instead_of_false_dedup(self):
        local._root(self.root, create=True)
        with patch.object(local, 'live_owner', return_value={'pid':123}):
            local.command('STOP_NODE', self.root, index=0)
            second = local.command('STOP_NODE', self.root, index=1)
            duplicate = local.command('STOP_NODE', self.root, index=0)
        self.assertTrue(second['busy'])
        self.assertFalse(duplicate.get('busy', False))
        db = local.connect(self.root)
        try:
            rows = db.execute('SELECT payload FROM commands').fetchall()
            self.assertEqual([json.loads(r['payload'])['index'] for r in rows], [0])
        finally:
            db.close()

    def test_client_transfer_pins_fresh_request_and_never_spawns_a_stopped_helper(self):
        local._root(self.root, create=True)
        with patch.object(local, '_spawn', side_effect=AssertionError('unexpected launch')):
            local.client_transfer(1, '0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a', '100', 'desktop-cli-1', root=self.root)
        with patch.object(local, 'live_owner', return_value={'pid':123}):
            local.client_transfer(1, '0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a', '100', 'desktop-cli-1', root=self.root)
            duplicate=local.client_transfer(1, '0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a', '100', 'desktop-cli-1', root=self.root)
            changed=local.client_transfer(1, '0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a', '101', 'desktop-cli-1', root=self.root)
        self.assertFalse(duplicate.get('busy',False));self.assertTrue(changed['busy'])
        db=local.connect(self.root)
        try:
            rows=db.execute('SELECT payload FROM commands').fetchall()
        finally:db.close()
        self.assertEqual(len(rows),1)
        payload=json.loads(rows[0]['payload'])
        self.assertEqual(payload,dict(index=1,recipient='0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a',amount_atomic='100',
            request_name='desktop-cli-1',timeout_seconds=45,producer_slot=0))

    def test_client_transfer_slot_is_persisted_and_part_of_pending_request_identity(self):
        local._root(self.root,create=True)
        target='0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
        with patch.object(local,'live_owner',return_value={'pid':123}):
            local.client_transfer(2,target,'100','new-slot',root=self.root,producer_slot=1)
            duplicate=local.client_transfer(2,target,'100','new-slot',root=self.root,producer_slot=1)
            changed=local.client_transfer(2,target,'100','new-slot',root=self.root,producer_slot=0)
        self.assertFalse(duplicate.get('busy',False));self.assertTrue(changed['busy'])
        db=local.connect(self.root)
        try:rows=db.execute('SELECT payload FROM commands').fetchall()
        finally:db.close()
        self.assertEqual(len(rows),1);self.assertEqual(json.loads(rows[0]['payload'])['producer_slot'],1)

    def test_client_transfer_accepts_legacy_pending_default_without_changing_it(self):
        local._root(self.root,create=True)
        target='0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
        with patch.object(local,'live_owner',return_value={'pid':123}):
            local.client_transfer(1,target,'100','legacy-slot',root=self.root)
            db=local.connect(self.root)
            try:
                payload=json.loads(db.execute('SELECT payload FROM commands').fetchone()['payload'])
                payload.pop('producer_slot');encoded=json.dumps(payload)
                db.execute('UPDATE commands SET payload=?',(encoded,))
            finally:db.close()
            duplicate=local.client_transfer(1,target,'100','legacy-slot',root=self.root)
            changed=local.client_transfer(1,target,'100','legacy-slot',root=self.root,producer_slot=1)
        self.assertFalse(duplicate.get('busy',False));self.assertTrue(changed['busy'])
        db=local.connect(self.root)
        try:rows=db.execute('SELECT payload FROM commands').fetchall()
        finally:db.close()
        self.assertEqual([row['payload'] for row in rows],[encoded])

    def test_client_transfer_rejects_invalid_slot_before_any_control_write(self):
        target='0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
        for slot in (True,False,-1,2,1.0,'1',None):
            with self.subTest(slot=slot),self.assertRaisesRegex(ValueError,'PRODUCER_SLOT'):
                local.client_transfer(2,target,'100','bad-slot',root=self.root,producer_slot=slot)
        self.assertFalse(self.root.exists())

    def test_client_controls_are_bounded_and_stale_generation_is_fenced(self):
        for invoke in (lambda:local.client_transfer(1,'0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a','1000001','x',root=self.root),
                lambda:local.client_transfer(1,'0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a','1','../x',root=self.root),
                lambda:local.client_relay_start(0,'a'*64,80,root=self.root),
                lambda:local.client_mine_start(0,duration_seconds=121,root=self.root)):
            with self.assertRaises(ValueError):invoke()
        self.assertFalse(self.root.exists())
        captured=local.generation(self.root);local.stop(self.root)
        result=local.client_transfer(1,'0xd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a','1','x',root=self.root,expected_generation=captured)
        self.assertTrue(result['cancelled'])

    def test_account_recovery_queue_binds_exact_journal_and_never_starts_a_helper(self):
        local._root(self.root,create=True)
        with patch.object(local,'_spawn',side_effect=AssertionError('unexpected launch')):
            local.recovery_cancel('a'*64,'cancel-old-c',root=self.root)
        with patch.object(local,'live_owner',return_value={'pid':123}):
            local.recovery_cancel('a'*64,'cancel-old-c',root=self.root)
            duplicate=local.recovery_cancel('a'*64,'cancel-old-c',root=self.root)
            changed=local.recovery_cancel('b'*64,'cancel-old-c',root=self.root)
        self.assertFalse(duplicate.get('busy',False));self.assertTrue(changed['busy'])
        db=local.connect(self.root)
        try:rows=list(db.execute('SELECT action,payload FROM commands'))
        finally:db.close()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['action'],'RECOVERY_CANCEL')
        self.assertEqual(json.loads(rows[0]['payload']),dict(index=2,journal_sha256='a'*64,
            request_name='cancel-old-c',max_fee_atomic='1000000',timeout_seconds=45))

    def test_account_recovery_cannot_widen_node_slot_fee_or_target(self):
        for args in (dict(index=1),dict(max_fee_atomic='1000001'),dict(timeout_seconds=46),
                dict(journal_sha256='not-digest'),dict(request_name='../request')):
            values=dict(index=2,journal_sha256='a'*64,request_name='cancel-old-c');values.update(args)
            with self.subTest(args=args),self.assertRaises(ValueError):
                local.command('RECOVERY_CANCEL',self.root,**values)
        with self.assertRaises(ValueError):
            local.recovery_register('cancel-old-c','register-c',root=self.root,producer_slot=0)
        self.assertFalse(self.root.exists())
        captured=local.generation(self.root);local.stop(self.root)
        value=local.recovery_register('cancel-old-c','register-c',root=self.root,expected_generation=captured)
        self.assertTrue(value['cancelled'])

    def test_live_queue_pins_limits_and_deduplicates_only_identical_work(self):
        local._root(self.root, create=True)
        with patch.object(local, 'live_owner', return_value={'pid':123}):
            local.live(self.root, count=4, interval_seconds=3)
            other = local.live(self.root, count=5, interval_seconds=3)
            duplicate = local.live(self.root, count=4, interval_seconds=3)
        self.assertTrue(other['busy'])
        self.assertFalse(duplicate.get('busy',False))
        db=local.connect(self.root)
        try:
            rows=db.execute('SELECT payload FROM commands').fetchall()
            self.assertEqual([json.loads(row['payload']) for row in rows], [dict(count=4,interval_seconds=3)])
        finally:
            db.close()

    def test_invalid_live_budget_and_stopped_generation_cannot_start_payments(self):
        for count,interval in ((0,5),(101,5),(60,0),(60,31),(100,30),(True,1)):
            with self.subTest(count=count,interval=interval), self.assertRaisesRegex(ValueError,'LIVE_LIMITS'):
                local.live(self.root,count=count,interval_seconds=interval)
        self.assertFalse(self.root.exists())
        captured=local.generation(self.root)
        local.stop(self.root)
        with patch.object(local,'_spawn',side_effect=AssertionError('unexpected launch')):
            self.assertTrue(local.live(self.root,expected_generation=captured)['cancelled'])

    def test_live_approval_binds_exact_count_spacing_and_same_target(self):
        with patch.object(local,'ROOT',self.root):
            first=local.approval_request('live',count=4,interval_seconds=3)['context']['sha256']
            other=local.approval_request('live',count=5,interval_seconds=3)['context']['sha256']
            spaced=local.approval_request('live',count=4,interval_seconds=4)['context']['sha256']
        self.assertNotEqual(first,other)
        self.assertNotEqual(first,spaced)

    def completed_journal(self):
        local._root(self.root,create=True)
        path=self.root/'live-workload.json'
        local.atomic_json(path,dict(schema='gg.local-testnet.live-workload.v1',state='COMPLETE',
            completed=1,requested=1,receipts=[{'public_fixture':True}],inflight=None))
        return path,hashlib.sha256(path.read_bytes()).hexdigest()

    def test_explicit_next_test_pins_predecessor_and_limits_without_overwriting_it(self):
        path,digest=self.completed_journal();before=path.read_bytes()
        with patch.object(local,'live_owner',return_value={'pid':123}):
            local.new_live(self.root,count=20,interval_seconds=5)
            local.new_live(self.root,count=20,interval_seconds=5,journal_sha256=digest)
            other=local.new_live(self.root,count=21,interval_seconds=5,journal_sha256=digest)
        self.assertTrue(other['busy'])
        self.assertEqual(path.read_bytes(),before)
        db=local.connect(self.root)
        try:
            rows=db.execute('SELECT action,payload FROM commands').fetchall()
            self.assertEqual([(r['action'],json.loads(r['payload'])) for r in rows],
                [('NEW_LIVE',dict(count=20,interval_seconds=5,journal_sha256=digest))])
        finally:db.close()

    def test_new_test_rejects_unfinished_target_and_keeps_cancellation_fence(self):
        path,digest=self.completed_journal()
        for changes in (dict(state='RUNNING'),dict(inflight={'index':1}),dict(completed=0,requested=0,receipts=[])):
            value=json.loads(path.read_bytes());value.update(changes);local.atomic_json(path,value)
            with self.assertRaisesRegex(ValueError,'LIVE_REVIEW_REQUIRED'):
                local.new_live(self.root,count=20,interval_seconds=5)
            path,digest=self.completed_journal()
        captured=local.generation(self.root);local.stop(self.root)
        with patch.object(local,'_spawn',side_effect=AssertionError('unexpected launch')):
            result=local.new_live(self.root,count=20,interval_seconds=5,
                journal_sha256=digest,expected_generation=captured)
        self.assertTrue(result['cancelled'])
        self.assertFalse((self.root/'data').exists())

    def test_next_test_approval_binds_predecessor_count_spacing_and_generation(self):
        path,_=self.completed_journal()
        with patch.object(local,'ROOT',self.root):
            first=local.approval_request('new_live',count=20,interval_seconds=5)['context']['sha256']
            changed=local.approval_request('new_live',count=21,interval_seconds=5)['context']['sha256']
            value=json.loads(path.read_bytes());value['public_revision']=2;local.atomic_json(path,value)
            target=local.approval_request('new_live',count=20,interval_seconds=5)['context']['sha256']
        self.assertNotEqual(first,changed);self.assertNotEqual(first,target)

    def test_unknown_existing_workspace_and_over_budget_are_preserved(self):
        self.root.mkdir()
        note = self.root/'user.txt'
        note.write_text('preserve')
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_WORKSPACE'):
            local.start(self.root)
        self.assertEqual(note.read_text(), 'preserve')
        with self.assertRaisesRegex(ValueError, 'BUDGET'):
            local.start(self.root, seconds=901)
        self.assertFalse((self.root/'data').exists())

    def test_dead_helper_cannot_claim_live_validator_rows(self):
        local._root(self.root, create=True)
        for state in ('DEGRADED', 'ERROR'):
            with self.subTest(state=state):
                local.atomic_json(self.root/'status.json', dict(schema=local.SCHEMA,state=state,
                    nodes=[dict(state='READY',ready=True,connected=True,consensus_signing=True,
                                certificate_height=7)], online=1, certified=1, observed_at=1,
                    last_error='SYNTHETIC_ERROR',probe=dict(current_revalidated=True),
                    live_workload=dict(state='RUNNING',current_revalidated=True,completed=1,requested=2)))
                with patch.object(local, 'live_owner', return_value=None):
                    value = local.status(self.root)
                    after_stop = local.stop(self.root)
                self.assertEqual(value['state'], 'ERROR' if state == 'ERROR' else 'STOPPED')
                self.assertFalse(value['live'])
                self.assertEqual(value['online'], 0)
                self.assertEqual(value['certified'], 0)
                node = value['nodes'][0]
                self.assertEqual(node['state'], 'STOPPED')
                self.assertFalse(node['ready'])
                self.assertFalse(node['connected'])
                self.assertFalse(node['consensus_signing'])
                self.assertIsNone(node['certificate_height'])
                self.assertEqual(node['historical_certificate_height'], 7)
                self.assertFalse(value['probe']['current_revalidated'])
                self.assertFalse(value['live_workload']['current_revalidated'])
                self.assertEqual(value['live_workload']['state'],'INCOMPLETE')
                self.assertEqual(value['live_workload']['completed'],1)
                self.assertFalse(after_stop['nodes'][0]['ready'])

    def test_approval_binds_existing_topology_and_stop_generation(self):
        with patch.object(local, 'ROOT', self.root):
            before = local.approval_request('start')['context']['sha256']
            local._root(self.root, create=True)
            local.atomic_json(self.root/'topology.json', {'public_test_fixture':1})
            after = local.approval_request('start')['context']['sha256']
            local.stop(self.root)
            stopped = local.approval_request('start')['context']['sha256']
        self.assertNotEqual(before, after)
        self.assertNotEqual(after, stopped)

    def test_stale_alive_helper_exposes_history_without_fresh_readiness_claims(self):
        local._root(self.root,create=True)
        local.atomic_json(self.root/'status.json',dict(schema=local.SCHEMA,state='RUNNING',
            observed_at=time.time()-9,online=4,certified=4,
            nodes=[dict(state='READY',ready=True,connected=True,consensus_signing=True,certificate_height=12)],
            probe=dict(current_revalidated=True),
            live_workload=dict(state='RUNNING',completed=1,requested=2,current_revalidated=True)))
        with patch.object(local,'live_owner',return_value={'pid':123}):
            value=local.status(self.root)
        self.assertTrue(value['helper_alive'])
        self.assertTrue(value['stale'])
        self.assertFalse(value['live'])
        self.assertEqual(value['online'],0)
        node=value['nodes'][0]
        self.assertFalse(node['ready'])
        self.assertFalse(node['connected'])
        self.assertFalse(node['consensus_signing'])
        self.assertIsNone(node['certificate_height'])
        self.assertEqual(node['historical_certificate_height'],12)
        self.assertFalse(value['live_workload']['current_revalidated'])
        self.assertFalse(value['probe']['current_revalidated'])

    def test_private_signer_fields_never_reach_public_json(self):
        with self.assertRaisesRegex(ValueError, 'PRIVATE_OUTPUT'):
            local.public({'state':'RUNNING','nodes':[{'seed':'synthetic-private'}]})

    def test_budget_checkpoint_tolerates_owned_compaction_file_disappearing(self):
        self.root.mkdir()
        target = self.root/'retired-sdk.tmp'
        target.write_bytes(b'old SDK checkpoint')
        original = os.scandir
        def retire(folder):
            with original(folder) as stream:
                entries = list(stream)
            if Path(folder) == self.root:
                target.unlink(missing_ok=True)
            return iter(entries)
        with patch('backend.gg_local_testnet_process.os.scandir', side_effect=retire):
            used = bytes_used(self.root, 1024**2)
        self.assertEqual(used, 0)

    def test_native_chat_cancel_rejects_pending_start(self):
        source = (Path(__file__).resolve().parents[1]/'main.py').read_text(encoding='utf-8')
        node = next(n for n in ast.walk(ast.parse(source))
                    if isinstance(n, ast.FunctionDef) and n.name == '_cancel_local_testnet_operations')
        namespace = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'main.py','exec'), namespace)
        pending = dict(local_testnet_action='start', status='WAITING_APPROVAL')
        cleared = []
        bridge = SimpleNamespace(_pending_mandates={'fixture':pending}, _live_mandate_store=None,
            _clear_local_testnet_pending=lambda: cleared.append(True))
        namespace['_cancel_local_testnet_operations'](bridge)
        self.assertEqual(pending['status'], 'REJECTED')
        self.assertTrue(cleared)


if __name__ == '__main__':
    unittest.main()
