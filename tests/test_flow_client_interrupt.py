"""Actual owned SQLite boundaries and native FLOW CLI outcomes; no providers."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import sqlite3
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_flow_operator import FlowOperatorTests, EXPECTED, op
from backend.flow_store import FlowStore

INTERRUPTS = (KeyboardInterrupt, EOFError)


class ConnectionBoundary:
    def __init__(self, db, exception, *, phase, commit=1):
        self.db, self.exception, self.phase, self.commit = db, exception, phase, commit
        self.commits, self.closed, self.fired = 0, False, False

    @property
    def in_transaction(self):
        return self.db.in_transaction

    def execute(self, sql, *args):
        trigger = False
        if sql == 'COMMIT':
            self.commits += 1
            trigger = self.commits == self.commit and not self.fired
        if trigger and self.phase == 'before':
            self.fired = True
            raise self.exception('fixture private diagnostic')
        result = self.db.execute(sql, *args)
        if trigger and self.phase == 'after':
            self.fired = True
            raise self.exception('fixture private diagnostic')
        return result

    def close(self):
        self.closed = True
        self.db.close()


class FlowInterruptTests(unittest.TestCase):
    setUp = FlowOperatorTests.setUp
    call = FlowOperatorTests.call

    def receipt(self, value, run_id=None):
        expected = dict(status='ERROR', reason='FLOW_CLIENT_INTERRUPTED',
                        completion_uncertain=True, additional_cancel_requested=False)
        if run_id is not None:
            expected['run_id'] = run_id
        self.assertEqual(value, expected)
        text = json.dumps(value)
        for private in [self.server.client_id, self.server.instance_id, str(self.server.root),
                        *EXPECTED.values(), 'fixture private diagnostic', 'private-request-text']:
            self.assertNotIn(private, text)

    def row(self, key):
        return self.server._db.execute('SELECT state,response,payload,expected FROM commands WHERE id=?',(key,)).fetchone()

    def proxy(self, exception, *, phase, commit=1):
        original = op._connect
        opened = []
        def connect(root):
            value = ConnectionBoundary(original(root), exception, phase=phase, commit=commit)
            opened.append(value)
            return value
        return patch.object(op,'_connect',side_effect=connect), opened

    def durable_response(self, key):
        db = op._connect(self.server.root)
        try:
            row = db.execute('SELECT state,response FROM commands WHERE id=?',(key,)).fetchone()
            return row['state'], json.loads(row['response'])
        finally:
            db.close()

    def finish_once(self, key, payload, expected=EXPECTED):
        handled = []
        value = dict(status='OK',run={'id':'actual-created-run','state':'RUNNING'})
        self.assertEqual(self.server.drain(lambda action,data,binding: handled.append((action,binding)) or value),1)
        self.assertEqual(self.durable_response(key),('DONE',value))
        # Explicit caller recovery of the original request reads its saved
        # receipt. Interruption itself never makes this call.
        self.assertEqual(op.command('submit',payload,1,expected),value)
        self.assertEqual(handled,[('submit',expected)])
        self.assertEqual(self.server.drain(lambda *_:self.fail('effect replay')),0)

    def time_with(self, sleep):
        return SimpleNamespace(time=time.time,monotonic=time.monotonic,sleep=sleep)

    def test_before_commit_interrupt_rolls_back_without_durable_command(self):
        for exception in INTERRUPTS:
            with self.subTest(exception=exception.__name__):
                key = 'before-'+exception.__name__
                patched, opened = self.proxy(exception,phase='before')
                with patched:
                    value=op.command('submit',{'request':'private-request-text','request_id':key},1,EXPECTED)
                self.receipt(value)
                self.assertIsNone(self.row(key))
                self.assertTrue(opened[0].fired and opened[0].closed)
                self.assertEqual(self.server.drain(lambda *_:self.fail('uncommitted dispatch')),0)

    def test_primary_interrupt_survives_rollback_cleanup_failure(self):
        original=op._connect
        for exception in INTERRUPTS:
            for cleanup_error in (sqlite3.OperationalError,OSError):
                with self.subTest(exception=exception.__name__,cleanup=cleanup_error.__name__):
                    key='cleanup-'+exception.__name__+'-'+cleanup_error.__name__
                    opened=[]
                    class FailingRollback(ConnectionBoundary):
                        def execute(self,sql,*args):
                            self.statements.append(sql)
                            if sql=='ROLLBACK':
                                self.rollback_attempts+=1
                                self.assert_active=self.db.in_transaction
                                raise cleanup_error('fixture private diagnostic')
                            return super().execute(sql,*args)
                        def close(self):
                            self.active_before_close=self.db.in_transaction
                            super().close()
                    def connect(root):
                        value=FailingRollback(original(root),exception,phase='before')
                        value.statements=[];value.rollback_attempts=0
                        opened.append(value)
                        return value
                    with patch.object(op,'_connect',side_effect=connect):
                        value=op.command('submit',{'request':'private-request-text','request_id':key},1,EXPECTED)
                    self.receipt(value)
                    proxy=opened[0]
                    self.assertTrue(proxy.fired and proxy.closed and proxy.assert_active and proxy.active_before_close)
                    self.assertEqual(proxy.rollback_attempts,1)
                    self.assertFalse(any(sql.startswith('UPDATE commands') for sql in proxy.statements))
                    # The actual connection close rolls back the still-open
                    # transaction. An independently reopened reader sees no row.
                    db=original(self.server.root)
                    try:self.assertIsNone(db.execute('SELECT state FROM commands WHERE id=?',(key,)).fetchone())
                    finally:db.close()
                    self.assertEqual(self.server.drain(lambda *_:self.fail('cleanup dispatched effect')),0)

    def test_primary_interrupt_survives_actual_close_then_raise(self):
        original = op._connect
        cleanup_errors = (sqlite3.OperationalError, OSError, KeyboardInterrupt, EOFError)
        for exception in INTERRUPTS:
            for cleanup_error in cleanup_errors:
                for phase in ('before', 'after'):
                    with self.subTest(primary=exception.__name__, cleanup=cleanup_error.__name__, phase=phase):
                        key = 'close-' + phase + '-' + exception.__name__ + '-' + cleanup_error.__name__
                        opened = []
                        class FailingClose(ConnectionBoundary):
                            def close(self):
                                self.close_attempts += 1
                                super().close()
                                raise cleanup_error('fixture private diagnostic')
                        def connect(root):
                            proxy = FailingClose(original(root), exception, phase=phase)
                            proxy.close_attempts = 0
                            opened.append(proxy)
                            return proxy
                        payload = dict(request='private-request-text', request_id=key)
                        with patch.object(op, '_connect', side_effect=connect):
                            value = op.command('submit', payload, 1, EXPECTED)
                        self.receipt(value)
                        self.assertEqual(opened[0].close_attempts, 1)
                        self.assertTrue(opened[0].fired and opened[0].closed)
                        reader = original(self.server.root)
                        try:
                            row = reader.execute('SELECT state,response FROM commands WHERE id=?', (key,)).fetchone()
                        finally:
                            reader.close()
                        if phase == 'before':
                            self.assertIsNone(row)
                            self.assertEqual(self.server.drain(lambda *_: self.fail('uncommitted dispatch')), 0)
                        else:
                            self.assertEqual((row['state'], row['response']), ('PENDING', ''))
                            self.finish_once(key, payload)

    def test_normal_close_then_raise_is_not_silently_swallowed(self):
        original = op._connect
        original_atomic = op._atomic
        for cleanup_error in (sqlite3.OperationalError, OSError, KeyboardInterrupt, EOFError):
            with self.subTest(cleanup=cleanup_error.__name__):
                key = 'normal-close-' + cleanup_error.__name__
                opened = []
                class FailingClose:
                    def __init__(self, db):
                        self.db = db
                        self.closed = False
                    def __getattr__(self, name):
                        return getattr(self.db, name)
                    def close(self):
                        self.db.close()
                        self.closed = True
                        raise cleanup_error('fixture private diagnostic')
                def connect(root):
                    proxy = FailingClose(original(root)); opened.append(proxy); return proxy
                def wake(path, value):
                    original_atomic(path, value)
                    if path.name == 'wake.json':
                        self.assertEqual(self.server.drain(lambda *_: dict(status='OK')), 1)
                with patch.object(op, '_connect', side_effect=connect), patch.object(op, '_atomic', side_effect=wake):
                    with self.assertRaises(cleanup_error):
                        op.command('status', dict(run_id='visible-run', request_id=key), 1, EXPECTED)
                self.assertTrue(opened[0].closed)
                self.assertEqual(self.row(key)['state'], 'DONE')

    def test_after_commit_interrupt_preserves_pending_and_eventual_receipt(self):
        for exception in INTERRUPTS:
            with self.subTest(exception=exception.__name__):
                key='committed-'+exception.__name__
                payload={'request':'private-request-text','request_id':key}
                patched, opened=self.proxy(exception,phase='after')
                with patched:
                    value=op.command('submit',payload,2,EXPECTED)
                self.receipt(value)
                row=self.row(key)
                self.assertEqual((row['state'],row['response']),('PENDING',''))
                self.assertTrue(row['payload'] and row['expected'])
                self.assertTrue(opened[0].fired and opened[0].closed)
                self.finish_once(key,payload)

    def test_interrupt_after_real_wake_preserves_pending_and_captured_none(self):
        original=op._atomic
        for exception in INTERRUPTS:
            with self.subTest(exception=exception.__name__):
                key='wake-'+exception.__name__
                payload={'request':'private-request-text','request_id':key}
                def wake(path,value):
                    original(path,value)
                    if path.name=='wake.json':raise exception('fixture private diagnostic')
                authority=op.runtime_authorize_effect
                authority.reset_mock()
                with patch.object(op,'_atomic',side_effect=wake):
                    value=op.command('submit',payload,2)
                self.receipt(value)
                self.assertTrue((self.server.root/'wake.json').is_file())
                self.assertEqual(self.row(key)['state'],'PENDING')
                self.assertEqual(self.row(key)['expected'],'null')
                authority.assert_called_once_with('flow.delegate')
                # The handler sees the original None even if current authority
                # changes after the interrupted client has gone away.
                with patch.object(op,'runtime_authorize_effect',return_value=EXPECTED) as changed:
                    bindings=[]
                    done=dict(status='OK',run={'id':'actual-created-run','state':'RUNNING'})
                    self.assertEqual(self.server.drain(lambda action,data,binding:bindings.append(binding) or done),1)
                    self.assertEqual(bindings,[None])
                    self.assertEqual(self.durable_response(key),('DONE',done))
                    changed.assert_not_called()
                self.assertEqual(op.command('submit',payload,1),done)
                self.assertEqual(self.server.drain(lambda *_:self.fail('replayed interrupted effect')),0)

    def test_claimed_interrupt_keeps_handler_and_durable_eventual_result(self):
        for exception in INTERRUPTS:
            with self.subTest(exception=exception.__name__):
                key='claimed-'+exception.__name__
                payload={'request':'private-request-text','request_id':key}
                polling,entered,release=threading.Event(),threading.Event(),threading.Event()
                handled=[]
                def sleep(_):
                    polling.set()
                    if not entered.wait(2):raise AssertionError('owned handler not claimed')
                    raise exception('fixture private diagnostic')
                def handler(action,data,binding):
                    handled.append((action,binding));entered.set()
                    if not release.wait(2):raise AssertionError('owned handler release missing')
                    return {'status':'OK','run':{'id':'actual-created-run','state':'RUNNING'}}
                with ThreadPoolExecutor(max_workers=2) as pool:
                    try:
                        with patch.object(op,'time',self.time_with(sleep)):
                            client=pool.submit(op.command,'submit',payload,3,EXPECTED)
                            self.assertTrue(polling.wait(2))
                            drain=pool.submit(self.server.drain,handler)
                            self.assertTrue(entered.wait(2))
                            self.receipt(client.result(timeout=2))
                            self.assertEqual((self.row(key)['state'],self.row(key)['response']),('CLAIMED',''))
                    finally:
                        release.set()
                    self.assertEqual(drain.result(timeout=2),1)
                state,value=self.durable_response(key)
                self.assertEqual((state,value['run']['id']),('DONE','actual-created-run'))
                self.assertEqual(op.command('submit',payload,1,EXPECTED),value)
                self.assertEqual(handled,[('submit',EXPECTED)])
                self.assertEqual(self.server.drain(lambda *_:self.fail('replayed claimed effect')),0)

    def test_timeout_commit_interrupt_preserves_pending_or_committed_timeout(self):
        for exception in INTERRUPTS:
            for phase in ('before','after'):
                with self.subTest(exception=exception.__name__,phase=phase):
                    key='timeout-'+phase+'-'+exception.__name__
                    patched,opened=self.proxy(exception,phase=phase,commit=2)
                    with patched:
                        value=op.command('status',{'run_id':'visible-run','request_id':key},.04,EXPECTED)
                    self.receipt(value,'visible-run')
                    self.assertTrue(opened[0].closed and opened[0].fired)
                    row=self.row(key)
                    self.assertEqual(row['state'],'PENDING' if phase=='before' else 'DONE')
                    if phase=='after':
                        self.assertEqual(json.loads(row['response']),dict(status='ERROR',reason='FLOW_TRANSPORT_TIMEOUT',completion_uncertain=False))
                    # Expiry remains the server's ordinary policy; an interrupted
                    # client does not mutate an unclaimed command to cancel it.
                    self.assertEqual(self.server.drain(lambda *_:self.fail('expired dispatch')),0)

    def test_wait_interrupt_stops_observation_and_keeps_real_run_and_lease(self):
        for exception in INTERRUPTS:
            with self.subTest(exception=exception.__name__):
                path=self.root/('store-'+exception.__name__+'.sqlite')
                store=FlowStore(path)
                try:
                    run=store.create_run('Owned fixture task',{'max_calls':1,'max_inflight':1},{'task_id':'owned-fixture'})
                    store.add_jobs(run,[dict(key='one',prompt='Owned fixture work')]);store.control(run,'resume')
                    job=store.claim(run,'owned-fixture-worker',1)[0]
                    stop=threading.Event();seen=[]
                    def drain():
                        while not stop.is_set():
                            self.server.drain(lambda action,data,binding:seen.append((action,data['run_id'])) or
                                dict(status='OK',run={'id':run,'state':store.run(run)['state']}))
                            time.sleep(.002)
                    def sleep(seconds):
                        if seconds>.03:raise exception('fixture private diagnostic')
                        time.sleep(seconds)
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        task=pool.submit(drain)
                        try:
                            with patch.object(op,'time',self.time_with(sleep)):
                                self.receipt(op.wait(run,2,EXPECTED),run)
                        finally:
                            stop.set();task.result(timeout=2)
                    self.assertEqual(seen,[('status',run)])
                    store.close();store=FlowStore(path)
                    snapshot=store.snapshot(run)
                    self.assertEqual(snapshot['run']['state'],'RUNNING')
                    self.assertEqual(snapshot['counts']['running'],1)
                    self.assertEqual(snapshot['run']['calls'],1)
                    self.assertTrue(store.complete(job['id'],job['lease'],{'ok':True}))
                    self.assertEqual(store.run(run)['state'],'COMPLETED')
                    self.assertEqual(self.server.drain(lambda *_:self.fail('hidden waiter')),0)
                finally:
                    store.close()

    def test_target_reference_is_postvalidation_and_never_uses_creation_or_transport_ids(self):
        for exception in INTERRUPTS:
            with self.subTest(exception=exception.__name__):
                with patch.object(op,'_payload',side_effect=exception('fixture private diagnostic')):
                    self.receipt(op.command('status',{'run_id':'not-yet-validated'},1,EXPECTED))
                for action,payload,expected,target in [
                    ('status',{'run_id':'visible-run'},EXPECTED,'visible-run'),
                    ('cancel',{'run_id':'visible-run'},EXPECTED,'visible-run'),
                    ('submit',{'request':'private-request-text'},EXPECTED,None),
                    ('fork',{'run_id':'source-run','checkpoint':'c'*64},None,None),
                    ('fork_checkpoint',{'run_id':'source-run'},None,None)]:
                    def wake(path,value):raise exception('fixture private diagnostic')
                    with patch.object(op,'_atomic',side_effect=wake):
                        value=op.command(action,payload,2,expected)
                    self.receipt(value,target)
                    self.assertEqual(self.server.drain(lambda *_:{'status':'OK'}),1)

    def main_receipt(self,argv):
        output=io.StringIO()
        with patch.object(op.sys,'stdout',output):
            code=op.main(argv)
        lines=output.getvalue().splitlines()
        self.assertEqual(len(lines),1)
        return code,json.loads(lines[0])

    def test_main_parser_stdin_interrupt_and_raised_eof_differ_from_empty_eof(self):
        class Input:
            def __init__(self,exception):self.exception=exception
            def read(self,*_):raise self.exception('fixture private diagnostic')
        for exception in INTERRUPTS:
            with self.subTest(exception=exception.__name__):
                with patch.object(op._Parser,'parse_args',side_effect=exception('fixture private diagnostic')):
                    code,value=self.main_receipt(['status','visible-run'])
                self.assertEqual(code,130);self.receipt(value)
                with patch.object(op.sys,'stdin',Input(exception)):
                    code,value=self.main_receipt(['submit'])
                self.assertEqual(code,130);self.receipt(value)
        for text in ('','{malformed'):
            with patch.object(op.sys,'stdin',io.StringIO(text)):
                code,value=self.main_receipt(['submit'])
            self.assertEqual((code,value),(2,dict(status='ERROR',reason='FLOW_ARGUMENTS_INVALID')))

    def test_main_native_interrupted_json_and_exit130_for_existing_and_created_commands(self):
        original=op._atomic
        for exception in INTERRUPTS:
            for action,argv,target in [
                ('status',['status','visible-run'],'visible-run'),
                ('cancel',['cancel','visible-run'],'visible-run'),
                ('submit',['submit','--request','private-request-text','--request-id','opaque-transport-key'],None),
                ('fork',['fork','source-run'],None),
                ('wait',['wait','visible-run'],'visible-run')]:
                with self.subTest(exception=exception.__name__,action=action):
                    argv=[value+'-'+exception.__name__ if value=='opaque-transport-key' else value for value in argv]
                    def wake(path,value):
                        original(path,value)
                        current=self.server._db.execute('SELECT action FROM commands ORDER BY created DESC LIMIT 1').fetchone()['action']
                        if current=='fork_checkpoint':
                            self.server.drain(lambda *_:dict(status='OK',checkpoint='c'*64,source_run='source-run'))
                        else:raise exception('fixture private diagnostic')
                    with patch.object(op,'_atomic',side_effect=wake):
                        code,value=self.main_receipt(argv)
                    self.assertEqual(code,130);self.receipt(value,target)
                    self.assertNotIn('opaque-transport-key',json.dumps(value))
                    self.assertEqual(self.server.drain(lambda *_:{'status':'OK'}),1)

    def test_export_actual_pipeline_propagates_interruption_and_cleans_unpublished_file(self):
        for exception in INTERRUPTS:
            for recovered in (False,True):
                with self.subTest(exception=exception.__name__,recovered=recovered):
                    destination=self.root/('export-'+exception.__name__+str(recovered)+'.jsonl')
                    argv=['export-events','visible-run',str(destination)]+(['--recovered'] if recovered else [])
                    with patch.object(op,'_atomic',side_effect=exception('fixture private diagnostic')):
                        code,value=self.main_receipt(argv)
                    self.assertEqual(code,130);self.receipt(value,'visible-run')
                    self.assertFalse(destination.exists())
                    self.assertEqual(list(destination.parent.glob('.gg-flow-log-*')),[])
                    self.assertEqual(self.server.drain(lambda *_:{'status':'OK'}),1)

    def test_normal_native_success_error_and_terminal_wait_formats_remain(self):
        original=op._atomic
        value={'status':'OK','run':{'id':'visible-run','state':'COMPLETED'}}
        def wake(path,data):
            original(path,data)
            if path.name=='wake.json':self.server.drain(lambda *_:value)
        with patch.object(op,'_atomic',side_effect=wake):
            self.assertEqual(self.main_receipt(['status','visible-run']),(0,value))
            self.assertEqual(self.main_receipt(['wait','visible-run']),(0,value))
        self.assertEqual(self.main_receipt(['status','invalid/run']),
                         (2,dict(status='ERROR',reason='FLOW_EXACT_RUN_REQUIRED')))
        code,value=self.main_receipt(['--timeout','.04','status','visible-run'])
        self.assertEqual((code,value),(2,dict(status='ERROR',reason='FLOW_TRANSPORT_TIMEOUT',completion_uncertain=False)))
        with patch.object(op.sys,'stdout',io.StringIO()):
            with self.assertRaises(SystemExit) as exited:op.main(['--help'])
        self.assertEqual(exited.exception.code,0)
