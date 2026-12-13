"""Real private file/SQLite transports and CLI formatting; no external effects."""
from __future__ import annotations
import contextlib,copy,io,json,os,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from backend import desktop_operator as desk,web_operator as web,sensitive_ui_guard
from backend.test_artifact_budget import ArtifactBudget

ERRORS=(KeyboardInterrupt,EOFError)

class InputInterruptTests(unittest.TestCase):
    def setUp(self):
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        self.budget=self.stack.enter_context(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        self.stack.enter_context(patch.object(desk,'ROOT',self.budget.path/'desk'))
        self.stack.enter_context(patch.object(web,'ROOT',self.budget.path/'web'))
        self.stack.enter_context(patch.object(desk.task_scoped_action_grant,'runtime_authorize_effect',return_value=None))
        self.stack.enter_context(patch.object(sensitive_ui_guard,'active',return_value=False))
        self.stack.enter_context(patch.object(sensitive_ui_guard,'capture_token',return_value=17))
        self.stack.enter_context(patch.object(sensitive_ui_guard,'require_capture_allowed',return_value=None))
        self.reads=[];self.publications=[]

    def cli(self,module,args):
        output,error=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(output),contextlib.redirect_stderr(error):code=module.main(args)
        text=output.getvalue()
        return code,json.loads(text) if text else None,error.getvalue()

    def check(self,value,prefix,*,uncertain=True):
        self.assertEqual(value['schema'],'gg.'+prefix+'-client-wait.v1')
        self.assertEqual(value['status'],'INTERRUPTED');self.assertEqual(value['reason_code'],'CLI_WAIT_INTERRUPTED')
        self.assertIs(value['completion_uncertain'],uncertain)
        self.assertIs(value['additional_cancel_requested'],False);self.assertIs(value['automatic_replay'],False)
        self.assertEqual(value['action_authority'],'NONE')
        self.assertTrue(value['command_id'].startswith('deskop-' if prefix=='desktop' else 'webop-'))
        encoded=json.dumps(value)
        for forbidden in ('command_fingerprint','task_scoped_authorization','authorization_sha256','grant_sha256',
            'PRIVATE_INPUT','PRIVATE_PAGE','PRIVATE_EXCEPTION','window_title','"text"','"image"','"url"','"selector"'):
            self.assertNotIn(forbidden,encoded)

    def interrupt_cli(self,module,action,error,hook):
        with hook(error):
            code,value,stderr=self.cli(module,action)
        self.assertEqual(code,130);self.assertEqual(stderr,'');return value

    def desk_publish_hook(self,error,after):
        original=desk.sync_directory if after else (desk.os.rename if os.name=='nt' else desk.os.link)
        @contextlib.contextmanager
        def hook():
            if after:
                def changed(path):
                    original(path)
                    if (desk.ROOT/desk.COMMAND_NAME).exists():raise error('PRIVATE_EXCEPTION')
                with patch.object(desk,'sync_directory',side_effect=changed):yield
            else:
                def changed(*args,**kwargs):raise error('PRIVATE_EXCEPTION')
                with patch.object(desk.os,'rename' if os.name=='nt' else 'link',side_effect=changed):yield
        return hook()

    def test_desktop_atomic_publication_before_after_for_both_interruptions(self):
        for index,(error,after) in enumerate((e,a) for e in ERRORS for a in (False,True)):
            with self.subTest(error=error.__name__,after=after):
                desk.ROOT=self.budget.path/('desk'+str(index))
                with self.desk_publish_hook(error,after):code,value,stderr=self.cli(desk,['type','PRIVATE_INPUT'])
                self.assertEqual((code,stderr),(130,''));self.check(value,'desktop')
                self.assertEqual((desk.ROOT/desk.COMMAND_NAME).exists(),after)
                self.assertFalse(list(desk.ROOT.glob('.*.tmp')))
                if after:
                    claimed=desk.take_command();self.assertEqual(claimed['command_id'],value['command_id'])
                    desk.write_result(desk.make_result(claimed,ok=True,reason_code='OWN_DONE'))
                    self.assertIsNone(desk.take_command())

    def test_desktop_pending_claimed_and_completed_do_not_cancel_or_replay(self):
        for index,(error,phase) in enumerate((e,p) for e in ERRORS for p in ('PENDING','CLAIMED','DONE')):
            with self.subTest(error=error.__name__,phase=phase):
                desk.ROOT=self.budget.path/('desk'+str(index));claims=[]
                def wait(_):
                    if phase!='PENDING':
                        command=desk.take_command();claims.append(command)
                        if phase=='DONE':desk.write_result(desk.make_result(command,ok=True,reason_code='OWN_DONE',text='PRIVATE_PAGE'))
                    raise error('PRIVATE_EXCEPTION')
                with patch.object(desk.time,'sleep',side_effect=wait):code,value,stderr=self.cli(desk,['key','Space'])
                self.assertEqual((code,stderr),(130,''));self.check(value,'desktop')
                self.assertNotIn('permission',value);self.assertNotIn('observation',value)
                if phase=='PENDING':self.assertEqual(desk.take_command()['command_id'],value['command_id'])
                elif phase=='CLAIMED':
                    self.assertTrue((desk.ROOT/desk.ACTIVE_NAME).exists())
                    desk.write_result(desk.make_result(claims[0],ok=True,reason_code='OWN_DONE'))
                    self.assertIsNone(desk.take_command())
                else:
                    self.assertEqual(json.loads((desk.ROOT/desk.RESULT_NAME).read_text())['reason_code'],'OWN_DONE')
                    self.assertIsNone(desk.take_command())

    def test_desktop_malformed_completion_cannot_be_echoed_by_interruption(self):
        original=desk._write_exclusive
        def publish(path,data):
            original(path,data)
            if path.name==desk.COMMAND_NAME:
                (desk.ROOT/desk.RESULT_NAME).write_text(json.dumps(['PRIVATE_PAGE']))
                raise KeyboardInterrupt('PRIVATE_EXCEPTION')
        with patch.object(desk,'_write_exclusive',side_effect=publish):code,value,stderr=self.cli(desk,['type','PRIVATE_INPUT'])
        self.assertEqual((code,stderr),(130,''));self.check(value,'desktop')
        self.assertEqual(json.loads((desk.ROOT/desk.RESULT_NAME).read_text()),['PRIVATE_PAGE'])

    def test_desktop_batch_aborts_after_first_actual_submit(self):
        from backend import desktop_read_batch as batch
        request={'schema':batch.SCHEMA,'requests':[{'key':'one','action':'FIND','query':'first'},
            {'key':'two','action':'FIND','query':'second'}]}
        calls=[];original=desk._write_exclusive
        def publish(path,data):
            if path.name==desk.COMMAND_NAME:calls.append(path)
            original(path,data)
        self.assertFalse(issubclass(desk.DesktopOperatorInterrupted,desk.DesktopOperatorError))
        for error in ERRORS:
            desk.ROOT=self.budget.path/error.__name__
            with patch.object(batch,'operator',desk),patch.object(desk,'_write_exclusive',side_effect=publish),\
                patch.object(desk.time,'sleep',side_effect=error):
                with self.assertRaises(desk.DesktopOperatorInterrupted):batch.run_batch(request)
        self.assertEqual(len(calls),2)

    def test_desktop_normal_success_busy_timeout_and_normal_stdin_eof_unchanged(self):
        def complete(_):
            command=desk.take_command();desk.write_result(desk.make_result(command,ok=True,reason_code='OWN_DONE'))
        with patch.object(desk.time,'sleep',side_effect=complete):code,value,stderr=self.cli(desk,['key','Space'])
        self.assertEqual((code,stderr),(0,''));self.assertEqual(value['schema'],desk.SCHEMA_RESULT)
        self.assertNotIn('command_fingerprint',value);self.assertNotIn('permission',value)
        desk._write_exclusive(desk.ROOT/desk.COMMAND_NAME,b'{}')
        code,value,stderr=self.cli(desk,['key','Space'])
        self.assertEqual((code,value,stderr),(1,None,'DESK_OPERATOR OPERATOR_BUSY\n'))
        (desk.ROOT/desk.COMMAND_NAME).unlink()
        clock=iter((0,2));local_time=SimpleNamespace(monotonic=lambda:next(clock),sleep=desk.time.sleep)
        with patch.object(desk,'time',local_time):code,value,stderr=self.cli(desk,['--timeout','1','key','Space'])
        self.assertEqual((code,value,stderr),(1,None,'DESK_OPERATOR OPERATOR_TIMEOUT\n'))
        with patch('sys.stdin',io.StringIO('')):code,value,stderr=self.cli(desk,['batch'])
        self.assertEqual((code,value,stderr),(1,None,'DESK_OPERATOR BATCH_REQUEST_INVALID\n'))

    def test_web_atomic_publication_before_after_for_both_interruptions(self):
        for index,(error,after) in enumerate((e,a) for e in ERRORS for a in (False,True)):
            with self.subTest(error=error.__name__,after=after):
                web.ROOT=self.budget.path/('web'+str(index));original=web.atomic_replace
                def publish(source,target):
                    if target.name==web.COMMAND_NAME:
                        if after:original(source,target)
                        raise error('PRIVATE_EXCEPTION')
                    return original(source,target)
                with patch.object(web,'atomic_replace',side_effect=publish):code,value,stderr=self.cli(web,['type','#owned','PRIVATE_INPUT'])
                self.assertEqual((code,stderr),(130,''));self.check(value,'web')
                self.assertEqual((web.ROOT/web.COMMAND_NAME).exists(),after)
                self.assertFalse(list(web.ROOT.glob('.record-*')))
                self.assertEqual(value['observation']['state'],'QUEUED' if after else 'UNKNOWN')
                self.assertEqual(value['observation']['command_id'],value['command_id'])
                if after:
                    command=web.take_command();self.assertEqual(command['command_id'],value['command_id'])
                    self.assertTrue(web.write_result(web.make_result(command,ok=True,reason_code='OWN_DONE')))
                    self.assertIsNone(web.take_command())

    def test_web_pending_claimed_and_terminal_exact_native_facts(self):
        for index,(error,phase) in enumerate((e,p) for e in ERRORS for p in ('PENDING','CLAIMED','DONE')):
            with self.subTest(error=error.__name__,phase=phase):
                web.ROOT=self.budget.path/('web'+str(index));claims=[]
                def wait(_):
                    if phase!='PENDING':
                        command=web.take_command();claims.append(command)
                        if phase=='DONE':self.assertTrue(web.write_result(web.make_result(command,ok=True,reason_code='OWN_DONE',text='PRIVATE_PAGE')))
                    raise error('PRIVATE_EXCEPTION')
                read=web.command_receipt;reads=[]
                def observed(command_id,**kwargs):
                    reads.append((command_id,kwargs));return read(command_id,**kwargs)
                with patch.object(web.time,'sleep',side_effect=wait),patch.object(web,'command_receipt',side_effect=observed):
                    code,value,stderr=self.cli(web,['type','#owned','PRIVATE_INPUT'])
                self.assertEqual((code,stderr),(130,''));self.check(value,'web',uncertain=phase!='DONE')
                native=value['observation'];self.assertEqual(native['command_id'],value['command_id'])
                self.assertTrue(all(kwargs=={'include_result':True} for _,kwargs in reads))
                self.assertEqual(native['state'],{'PENDING':'QUEUED','CLAIMED':'RECEIVED','DONE':'COMPLETED'}[phase])
                if phase=='PENDING':self.assertIs(native['completion_uncertain'],False)
                if phase!='DONE':
                    command=web.take_command() if phase=='PENDING' else claims[0]
                    self.assertTrue(web.write_result(web.make_result(command,ok=True,reason_code='OWN_DONE')))
                else:self.assertEqual(native['result']['reason_code'],'OWN_DONE')
                self.assertIsNone(web.take_command())

    def test_web_durable_uncertain_outcome_overrides_stale_success_and_permission(self):
        def wait(_):
            command=web.take_command()
            web.write_result(web.make_result(command,ok=True,reason_code='SCRIPT_TIMEOUT',completion_uncertain=True))
            stale=web.make_result(command,ok=True,reason_code='FAKE_SUCCESS',text='PRIVATE_PAGE')
            stale.update(transport_state='COMPLETED',action_authority='FORGED')
            web._replace_record(web.ROOT/web.RESULT_NAME,stale)
            raise KeyboardInterrupt('PRIVATE_EXCEPTION')
        with patch.object(web.time,'sleep',side_effect=wait):code,value,stderr=self.cli(web,['click','#owned'])
        self.assertEqual((code,stderr),(130,''));self.check(value,'web')
        native=value['observation'];self.assertEqual(native['reason_code'],'SCRIPT_TIMEOUT')
        self.assertIs(native['completion_uncertain'],True);self.assertIs(native['ok'],False)
        self.assertIsNone(native['result']);self.assertEqual(native['action_authority'],'NONE')
        self.assertEqual(native['permission_evidence'],'RECORDED')

    def test_web_definite_failed_native_completion_is_not_made_uncertain(self):
        def wait(_):
            command=web.take_command();web.write_result(web.make_result(command,ok=False,reason_code='OWN_REJECTED'))
            raise EOFError('PRIVATE_EXCEPTION')
        with patch.object(web.time,'sleep',side_effect=wait):code,value,stderr=self.cli(web,['click','#owned'])
        self.assertEqual((code,stderr),(130,''));self.check(value,'web',uncertain=False)
        self.assertFalse(value['observation']['ok']);self.assertEqual(value['observation']['reason_code'],'OWN_REJECTED')

    def test_web_unavailable_receipt_keeps_exact_known_public_id(self):
        seen=[];original=web._replace_record
        def publish(path,value):
            if path.name==web.COMMAND_NAME:seen.append(value['command_id'])
            return original(path,value)
        with patch.object(web,'_replace_record',side_effect=publish),\
            patch.object(web,'command_receipt',side_effect=web.WebOperatorError('PRIVATE_EXCEPTION')),\
            patch.object(web.time,'sleep',side_effect=KeyboardInterrupt):code,value,stderr=self.cli(web,['click','#owned'])
        self.assertEqual((code,stderr),(130,''));self.check(value,'web')
        self.assertEqual(seen,[value['command_id']]);self.assertEqual(value['observation_state'],'UNKNOWN')
        self.assertIsNone(value['observation']);self.assertTrue((web.ROOT/web.COMMAND_NAME).exists())

    def test_web_malformed_or_other_command_receipt_is_not_echoed(self):
        for index,mode in enumerate(('array','other_id','reason','nested')):
            web.ROOT=self.budget.path/('web'+str(index));read=web.command_receipt
            def observed(command_id,**kwargs):
                native=read(command_id,**kwargs)
                if len(self.reads)==0:self.reads.append(command_id);return native
                if mode=='array':return ['PRIVATE_PAGE']
                if mode=='other_id':native['command_id']='webop-other'
                elif mode=='reason':native['reason_code']='PRIVATE_PAGE forbidden'
                else:native['result']={'schema':web.SCHEMA_RESULT,'command_id':command_id,'text':'PRIVATE_PAGE'}
                return native
            self.reads=[]
            with patch.object(web,'command_receipt',side_effect=observed),patch.object(web.time,'sleep',side_effect=KeyboardInterrupt):
                code,value,stderr=self.cli(web,['click','#owned'])
            self.assertEqual((code,stderr),(130,''));self.check(value,'web');self.assertIsNone(value['observation'])

    def test_web_interruption_read_is_capture_token_bracketed_and_can_be_suppressed(self):
        for index,stage in enumerate(('token','after')):
            web.ROOT=self.budget.path/('web'+str(index))
            guard=patch.object(sensitive_ui_guard,'capture_token' if stage=='token' else 'require_capture_allowed',
                side_effect=RuntimeError('PRIVATE_EXCEPTION'))
            with guard,patch.object(web.time,'sleep',side_effect=KeyboardInterrupt):code,value,stderr=self.cli(web,['click','#owned'])
            self.assertEqual((code,stderr),(130,''));self.check(value,'web');self.assertIsNone(value['observation'])

    def test_web_domain_interrupt_bypasses_ordinary_error_handlers(self):
        self.assertTrue(issubclass(web.WebOperatorInterrupted,KeyboardInterrupt))
        self.assertFalse(issubclass(web.WebOperatorInterrupted,web.WebOperatorError))
        command=web.make_command('CLICK',selector='#owned')
        with patch.object(web.time,'sleep',side_effect=KeyboardInterrupt):
            with self.assertRaises(web.WebOperatorInterrupted):
                try:web.submit(command)
                except web.WebOperatorError:self.fail('interruption was swallowed as an ordinary error')

    def test_web_normal_success_error_timeout_format_and_capture_behavior_unchanged(self):
        def complete(_):
            command=web.take_command();web.write_result(web.make_result(command,ok=True,reason_code='OWN_DONE',text='ordinary output'))
        with patch.object(web.time,'sleep',side_effect=complete),\
            patch.object(sensitive_ui_guard,'capture_token',side_effect=AssertionError('normal WEB capture behavior changed')):
            code,value,stderr=self.cli(web,['click','#owned'])
        self.assertEqual((code,stderr),(0,''));self.assertEqual(value['schema'],web.SCHEMA_RESULT)
        self.assertEqual(value['text'],'ordinary output');self.assertNotIn('observation',value)
        web._replace_record(web.ROOT/web.COMMAND_NAME,web.make_command('CLICK',selector='#busy'))
        code,value,stderr=self.cli(web,['click','#owned'])
        self.assertEqual((code,value,stderr),(1,None,'WEB_OPERATOR OPERATOR_BUSY\n'))
        (web.ROOT/web.COMMAND_NAME).unlink()
        clock=iter((0,2));local_time=SimpleNamespace(monotonic=lambda:next(clock),sleep=web.time.sleep,time=web.time.time)
        with patch.object(web,'time',local_time):code,value,stderr=self.cli(web,['--timeout','1','snapshot'])
        self.assertEqual((code,stderr),(2,''));self.assertEqual(value['schema'],web.SCHEMA_RECEIPT)
        self.assertEqual(value['reason_code'],'OPERATOR_QUEUED');self.assertFalse(value['completion_uncertain'])
