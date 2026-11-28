"""CLI boundary regressions; pure arguments/fake owned services, no profiles or IO."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from backend import terminal_cli as cli
from backend.gg_financial_economy import _integer, _number


def protocol_state(*,startup='WAITING_FOR_CERTIFICATE',pending=True,error=''):
    return dict(state='RUNNING',node_ready=True,certificate_height=7,certified_transactions='1',
        own_financial_accounts=[dict(profile='PhonePay',address='public-phone-address',balance_atomic='9007199254740993',nonce='1')],
        lan=dict(connection_state='CONNECTED'),protocol_network=dict(active=True,node_role='LIGHT',source_profile='Phone',
        operator_start=dict(state=startup,pending=pending,last_error=error,startup_state_is_execution_receipt=False)))


class Service:
    def __init__(self,state=None):
        self.state=state or protocol_state();self.calls=[];self.closed=0
    def dispatch(self,command,args):
        self.calls.append((command,deepcopy(args)));return deepcopy(self.state)
    def snapshot(self):return dict(lan_dag=deepcopy(self.state),consensus=dict(state='WRONG_DEMO',accounts=[]))
    def close(self):self.closed+=1


class Clock:
    def __init__(self):self.now=0
    def monotonic(self):return self.now
    def sleep(self,seconds):self.now+=seconds


class ProtocolArgumentTests(unittest.TestCase):
    def test_worker_wait_pool_and_governance_types_match_domain_validators(self):
        for field,value in [('attempts',65536),('timeout_seconds',30),('commission_bps',100),
                            ('offset',2),('limit',100),('payment_index',3)]:
            with self.subTest(field=field):
                result=cli.parse_command('protocol.pool_work_start '+field+'='+str(value))[1][field]
                self.assertEqual(_integer(result),value)
        for field in ('consent','accept_operations','accept_accounts'):
            for value in (True,False):
                result=cli.parse_command('protocol.relay_start '+field+'='+str(value).lower())[1][field]
                self.assertIs(result,value)

    def test_financial_values_and_durable_references_remain_exact_decimal_text(self):
        for field in ('amount_atomic','max_fee_atomic','share_target','income_index','batch_number'):
            result=cli.parse_command('protocol.operation_review '+field+'=18446744073709551615')[1][field]
            self.assertEqual(result,'18446744073709551615')
            self.assertEqual(_number(result),18446744073709551615)

    def test_windows_drive_paths_survive_without_changing_quotes_or_unix_escapes(self):
        cases=[(r'protocol.run path=C:\Users\johan\GG\run.json',r'C:\Users\johan\GG\run.json'),
               ('protocol.run path=C:/Users/johan/GG/run.json','C:/Users/johan/GG/run.json'),
               (r'protocol.run path="C:\Users\johan\My GG\run.json"',r'C:\Users\johan\My GG\run.json')]
        with patch.object(cli.os,'name','nt'):
            for source,expected in cases:
                self.assertEqual(cli.parse_command(source)[1]['path'],expected)
            self.assertEqual(cli.parse_command(r'wallet.watch label="one \"quoted\" item"')[1]['label'],'one "quoted" item')
            self.assertEqual(cli.parse_command(r"wallet.watch label='literal path=C:\keep\backslashes'")[1]['label'],r'literal path=C:\keep\backslashes')
        with patch.object(cli.os,'name','posix'):
            self.assertEqual(cli.parse_command(r'protocol.run path=/tmp/my\ node/run.json')[1]['path'],'/tmp/my node/run.json')
            self.assertEqual(cli.parse_command(r'wallet.watch label="$(touch bad)"')[1]['label'],'$(touch bad)')

    def test_duplicate_and_nonfinite_json_fail_before_any_service_is_created(self):
        commands=['protocol.pool_work_start {"attempts":1,"attempts":2}',
                  'protocol.run {"nested":{"key":1,"key":2}}',
                  'protocol.pool_work_start {"attempts":NaN}',
                  'protocol.run {"path":1e999}',
                  'protocol.run {"nested":{"value":-1e999}}']
        for command in commands:
            with self.subTest(command=command),redirect_stdout(io.StringIO()):
                factory=unittest.mock.Mock(side_effect=AssertionError('no service'))
                self.assertEqual(cli.main(['--json','--command',command],service_factory=factory),1)
                factory.assert_not_called()
        for arguments in ('{"path":"one","path":"two"}', '{"path":1e999}'):
            with redirect_stdout(io.StringIO()):
                factory=unittest.mock.Mock(side_effect=AssertionError('no service'))
                self.assertEqual(cli.main(['--json','--command','protocol.run','--args',arguments],service_factory=factory),1)
                factory.assert_not_called()

    def test_windows_unc_public_paths_are_rejected_before_lexer_or_service_effects(self):
        commands=[r'protocol.run path=\\server\share\run.json',
                  r'protocol.run path="\\server\share\run.json"',
                  r"protocol.run path='\\server\share\run.json'",
                  r'protocol.run "path=\\server\share\run.json"',
                  r"protocol.run 'path=\\server\share\run.json'",
                  r'protocol.run "pa"th=\\server\share\run.json',
                  r'protocol.run "path"=\\server\share\run.json',
                  r'protocol.run "path=\\?\C:\node\run.json"',
                  r'protocol.run settings_path=\\?\C:\node\settings.json',
                  'protocol.start_plan output_dir=//server/share']
        with patch.object(cli.os,'name','nt'):
            for command in commands:
                with self.subTest(command=command),redirect_stdout(io.StringIO()) as output:
                    factory=unittest.mock.Mock(side_effect=AssertionError('no service'))
                    self.assertEqual(cli.main(['--json','--command',command],service_factory=factory),1)
                    self.assertEqual(json.loads(output.getvalue())['error'],'TERMINAL_UNC_PATH_FORBIDDEN')
                    factory.assert_not_called()

    def test_finite_foreground_keeps_owned_runtime_then_closes_at_deadline(self):
        service=Service();clock=Clock()
        with patch.object(cli.time,'monotonic',clock.monotonic),patch.object(cli.time,'sleep',clock.sleep),redirect_stdout(io.StringIO()) as output:
            result=cli.main(['--json','--foreground','--duration-seconds','2','--command','protocol.run path=run.json'],service_factory=lambda:service)
        self.assertEqual(result,0);self.assertEqual(service.closed,1);self.assertEqual(clock.now,2)
        self.assertEqual(service.calls,[('protocol.run',{'path':'run.json'}),('protocol.status',{})])
        summaries=[json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(summaries[-1]['operator_start']['state'],'WAITING_FOR_CERTIFICATE')
        self.assertFalse(summaries[-1]['operator_start']['startup_state_is_execution_receipt'])

    def test_terminal_operator_failure_exits_nonzero_and_releases_owned_service(self):
        service=Service(protocol_state(startup='FAILED',pending=False,error='GG_PROTOCOL_START_FAILED'))
        with redirect_stdout(io.StringIO()) as output:
            result=cli.main(['--json','--foreground','--command','protocol.run path=run.json'],service_factory=lambda:service)
        self.assertEqual(result,1);self.assertEqual(service.closed,1)
        self.assertEqual(json.loads(output.getvalue().splitlines()[-1])['error'],'GG_PROTOCOL_START_FAILED')

    def test_pending_operator_failure_is_not_prematurely_terminal(self):
        service=Service(protocol_state(startup='FAILED',pending=True,error='GG_TRANSIENT_TEST'))
        clock=Clock()
        with patch.object(cli.time,'monotonic',clock.monotonic),patch.object(cli.time,'sleep',clock.sleep),redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['--json','--foreground','--duration-seconds','1','--command','protocol.run path=run.json'],service_factory=lambda:service),0)
        self.assertEqual(service.closed,1)

    def test_invalid_duration_is_rejected_before_service_construction(self):
        for args in (['--duration-seconds','3'],['--foreground','--duration-seconds','0'],
                     ['--foreground','--duration-seconds','86401']):
            with redirect_stdout(io.StringIO()):
                factory=unittest.mock.Mock(side_effect=AssertionError('no service'))
                self.assertEqual(cli.main(['--json','--command','protocol.run path=run.json',*args],service_factory=factory),1)
                factory.assert_not_called()

    def test_readiness_check_never_constructs_service_and_reports_ready_exit_status(self):
        for ready,expected in ((True,0),(False,2)):
            module=ModuleType('backend.cli_readiness');module.check=lambda:dict(schema='gg.cli.readiness.v1',ready=ready)
            with patch.dict('sys.modules',{'backend.cli_readiness':module}),redirect_stdout(io.StringIO()) as output:
                factory=unittest.mock.Mock(side_effect=AssertionError('no service'))
                self.assertEqual(cli.main(['--json','--check'],service_factory=factory),expected)
                factory.assert_not_called();self.assertIs(json.loads(output.getvalue())['ready'],ready)

    def test_check_cannot_be_combined_with_effectful_commands(self):
        with redirect_stdout(io.StringIO()):
            factory=unittest.mock.Mock(side_effect=AssertionError('no service'))
            self.assertEqual(cli.main(['--json','--check','--command','protocol.run path=run.json'],service_factory=factory),1)
            factory.assert_not_called()

    def test_interactive_start_reuses_exact_service_for_followup_commands(self):
        service=Service();apps=[]
        class App:
            def __init__(self,selected):self.service=selected;self.model=SimpleNamespace();apps.append(self)
            async def run_async(self,*,report_start_failure):
                self.report_start_failure=report_start_failure
                self.service.dispatch('protocol.account_observe',{'profile':'PhonePay'});self.service.close()
        with redirect_stdout(io.StringIO()) as output,patch.object(output,'isatty',return_value=True),\
             patch.object(cli.sys.stdin,'isatty',return_value=True),patch.object(cli.sys.stderr,'isatty',return_value=True),\
             patch.object(cli,'TerminalApp',App):
            self.assertEqual(cli.main(['--interactive','--command','protocol.run path=run.json'],service_factory=lambda:service),0)
        self.assertIs(apps[0].service,service);self.assertEqual(apps[0].model.view,2)
        self.assertTrue(apps[0].report_start_failure)
        self.assertEqual(service.calls,[('protocol.run',{'path':'run.json'}),('protocol.account_observe',{'profile':'PhonePay'})])
        self.assertEqual(service.closed,1)

    def test_interactive_incompatible_flags_or_missing_tty_have_no_effects(self):
        for flags in (['--json'],['--foreground'],['--once'],[]):
            with redirect_stdout(io.StringIO()):
                factory=unittest.mock.Mock(side_effect=AssertionError('no service'))
                self.assertEqual(cli.main(['--interactive','--command','protocol.run path=run.json',*flags],service_factory=factory),1)
                factory.assert_not_called()

    def test_network_view_shows_real_protocol_accounts_and_guards_demo_shortcuts(self):
        state=protocol_state()
        state['protocol_network']['certified_rule_version']='9'
        model=cli.TerminalModel(state=Service(state).snapshot(),view=2)
        frame='\n'.join(model.frame(120,32))
        self.assertIn('DAGoblin v9',frame);self.assertIn('LIGHT',frame)
        self.assertIn('9 007 199 254 740 993',frame);self.assertNotIn('WRONG_DEMO',frame)
        self.assertEqual(model.detail()['DAGoblin']['operator_start']['state'],'WAITING_FOR_CERTIFICATE')
        app=cli.TerminalApp.__new__(cli.TerminalApp);app.model=model
        app.application=SimpleNamespace(invalidate=lambda:None);calls=[]
        app.submit=lambda command,args:calls.append((command,args))
        app._closing=False;app._form_active=False
        for action in ('start','benchmark','verify'):app._network_action(action)
        for form in ('add','send','prepare'):app._form(form)
        self.assertEqual(calls,[])
        app._network_action('stop');self.assertEqual(calls,[('protocol.node_stop',{})])


if __name__=='__main__':unittest.main()
