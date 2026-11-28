import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backend import terminal_menu
from backend.terminal_cli import main


class MenuService:
    def __init__(self):
        self.calls=[]
        self.closed=0
        self.confirm=None
        self.secret=None
        self.rows=[{'id':'saved-network','label':'GG TESTNET','profile':'Client'}]
        self.state={'protocol_network':{'node_role':'LIGHT'}, 'node_ready':False,
                    'lan':{'connection_state':'DISCONNECTED'}, 'own_financial_accounts':[]}

    def dispatch(self, command, args):
        self.calls.append((command,deepcopy(args)))
        if command=='protocol.connections':return {'connections':deepcopy(self.rows)}
        if command=='protocol.status':return deepcopy(self.state)
        return {'state':'STARTING'}

    def close(self):self.closed+=1


class TerminalMenuTests(unittest.TestCase):
    def run_menu(self, replies, service=None):
        service=service or MenuService()
        answers=iter(replies)
        output=[]
        terminal_menu.run(service,read=lambda _:next(answers),write=output.append)
        return service,output

    def test_light_and_regular_node_only_select_core_role_without_mining_or_paths(self):
        for choice, role in [('1','LIGHT'),('2','REPLICA')]:
            with self.subTest(role=role):
                service,_=self.run_menu([choice,'0'])
                self.assertIn(('protocol.connect',{'connection':'saved-network','role':role}),service.calls)
                self.assertEqual([c for c,_ in service.calls],['protocol.connections','protocol.connect'])

    def test_numbered_network_selection_does_not_silently_take_first(self):
        service=MenuService()
        service.rows.append({'id':'other','label':'Other trusted network','profile':'OtherClient'})
        self.run_menu(['1','2','0'],service)
        self.assertEqual(service.calls[-1],('protocol.connect',{'connection':'other','role':'LIGHT'}))

    def test_starts_the_existing_desktop_validator_from_terminal_menu(self):
        from backend import application_paths, gg_local_testnet
        from tests.test_protocol_integrated_profiles import public_protocol_pin

        pin = public_protocol_pin()
        with TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            desktop = folder / 'desktop'
            local = folder / 'terminal' / 'dagoblin-local-testnet'
            chain = desktop / local.name
            (chain / 'public').mkdir(parents=True)
            (chain / 'topology.json').write_text('{}', encoding='utf-8')
            (chain / 'public' / 'pin.json').write_text(json.dumps(pin), encoding='utf-8')
            with patch.object(gg_local_testnet, 'ROOT', local), \
                    patch.object(application_paths, 'DEFAULT_DESKTOP_STATE_ROOT', desktop):
                service = MenuService()
                service.state['protocol_network']['connection_generation'] = 7
                service, output = self.run_menu(['26', 'd', '0'], service)
                self.assertIn('GG AI Desktops testkedja', output)
                self.assertEqual(service.calls, [('protocol.status', {}), ('protocol.local_validator_start', {
                    'index': 3, 'genesis_hash': pin['genesis_hash'], 'expected_generation': 7,
                    'testnet_root': str(chain),
                })])
                local.mkdir(parents=True)
                (local / 'topology.json').write_text('{}', encoding='utf-8')
                service, output = self.run_menu(['26', '', '0'])
                self.assertEqual(service.calls, [])
                self.assertIn('1. Terminalens testkedja', output)
                self.assertIn('2. GG AI Desktops testkedja', output)

    def test_settings_use_shared_command_and_empty_fields_mean_automatic(self):
        service,_=self.run_menu(['5','','','','6','0'])
        self.assertIn(('protocol.connection_settings',{'connection':'saved-network','limits':{}}),service.calls)
        self.assertIn(('protocol.node_stop',{}),service.calls)

    def test_status_does_not_claim_connected_before_verified_proof(self):
        _,output=self.run_menu(['3','0'])
        self.assertFalse(any('Ansluten och verifierad' in row for row in output))
        service=MenuService()
        service.state.update(node_ready=True,lan={'connection_state':'CONNECTED'},certified_transactions='87')
        service.state['protocol_network']['certified_rule_version']='9'
        _,output=self.run_menu(['3','0'],service)
        self.assertTrue(any('Ansluten och verifierad' in row for row in output))
        self.assertIn('Certifierade regler · v9',output)

    def test_status_distinguishes_kernel_cpu_from_go_parallelism_and_requested_limit(self):
        service=MenuService()
        group={'provider':'WINDOWS_JOB_OBJECT', 'verified':True, 'cpu_rate_percent':5,
               'cpu_rate_scope':'THIS_OWNED_NODE_NATIVE_SDK_CHILDREN'}
        resources={'requested':{'owner_cpu_basis_points':2500}, 'applied':{'go_max_procs':1},
                   'native_attested':True, 'kernel':{'verified':True,'group':group}}
        service.state['protocol_network']['resources']=resources
        _,output=self.run_menu(['3','0'],service)
        self.assertIn('CPU-tak · nodgrupp  5 %',output)
        self.assertIn('Go · samtidighet  1',output)
        self.assertNotIn('Begärt CPU-tak  25 %',output)
        group.update(cpu_rate_percent=100,enclosing_cpu_rate_percent=5)
        _,output=self.run_menu(['3','0'],service)
        self.assertIn('CPU-tak · yttre grupp  5 %',output)
        self.assertIn('SDK-tak · relativt  100 %',output)
        group.update(provider='OWNED_PROCESS_REGISTRY', cpu_rate_percent=None)
        _,output=self.run_menu(['3','0'],service)
        self.assertIn('CPU-tak · nodgrupp  Saknas',output)
        resources['kernel']['verified']=False
        _,output=self.run_menu(['3','0'],service)
        self.assertIn('Begärt CPU-tak  25 %',output)

    def test_default_cli_opens_menu_on_real_terminal_and_closes_same_service(self):
        service=MenuService()
        output=io.StringIO()
        with redirect_stdout(output),patch('sys.stdin.isatty',return_value=True),patch('sys.stdout.isatty',return_value=True), \
                patch('builtins.input',return_value='0'):
            code=main([],lambda:service)
        self.assertEqual(code,0)
        self.assertIn('Anslut som Light',output.getvalue())
        self.assertEqual(service.closed,1)

    def test_pending_queue_review_binds_exact_original_and_confirms_at_most_once(self):
        original={'state':'SIGNED_QUEUED','profile':'Own','transaction_id':'a'*64,'nonce':'42',
                  'sender':'0x'+'b'*64,'recipient':'0x'+'c'*64,'amount_atomic':'1','max_fee_atomic':'516'}
        for decision in ('ja','nej','mismatch'):
            with self.subTest(decision=decision):
                service=MenuService()
                service.state['own_financial_accounts']=[{'profile':'Own','address':original['sender']}]
                dispatch_normal=service.dispatch
                calls=[]

                def dispatch(command,args):
                    calls.append((command,args.copy()))
                    if command=='protocol.payment_history':
                        if args.get('pending_only'):
                            return {'blocking_original':{'kind':'PAYMENT','nonce':'42','certificate_height':99},
                                    'payments':[original]}
                        return {'payments':[dict(original,transaction_id='d'*64,nonce='43')]}
                    if command=='protocol.payment_prepare':
                        tx='e'*64 if decision=='mismatch' else original['transaction_id']
                        return dict(original,state='REVIEW',queued_original=True,review_id='review',transaction_id=tx)
                    if command=='protocol.payment_confirm':
                        return dict(original,state='OUTCOME_PENDING')
                    if command=='protocol.payment_status':
                        return dict(original,state='APPLIED',receipt={'certificate_height':100,'outcome':'APPLIED'})
                    return dispatch_normal(command,args)

                replies=['10','1','g']+([] if decision=='mismatch' else [decision])+['0']
                with patch.object(service,'dispatch',side_effect=dispatch),patch.object(terminal_menu.time,'sleep'):
                    _,output=self.run_menu(replies,service)
                actions=calls[3:]
                self.assertEqual(actions[0],('protocol.payment_prepare',{
                    'profile':'Own','queued_transaction_id':original['transaction_id']}))
                if decision=='ja':
                    self.assertEqual(actions[1:],[('protocol.payment_confirm',{'review_id':'review'}),
                        ('protocol.payment_status',{'profile':'Own','transaction_id':original['transaction_id']})])
                    self.assertIn('TX-hash · '+original['transaction_id'],output)
                    self.assertIn('Nonce · 42',output)
                    self.assertIn('Betalningen är utförd · verifierat kvitto.',output)
                else:
                    self.assertEqual(actions[1:],[('protocol.payment_cancel_review',{'review_id':'review'})])
                    self.assertNotIn('Betalningen är utförd · verifierat kvitto.',output)

    def test_connect_alias_uses_same_command_and_keeps_session_in_menu(self):
        service=MenuService()
        with redirect_stdout(io.StringIO()),patch('sys.stdin.isatty',return_value=True),patch('sys.stdout.isatty',return_value=True), \
                patch('builtins.input',return_value='0'):
            code=main(['--connect','node'],lambda:service)
        self.assertEqual(code,0)
        self.assertEqual(service.calls[0],('protocol.connect',{'role':'REPLICA'}))
        self.assertEqual(service.closed,1)

    def test_json_connect_alias_uses_owned_foreground_duration(self):
        service=MenuService()
        with redirect_stdout(io.StringIO()),patch('backend.terminal_cli.foreground_session') as foreground:
            code=main(['--json','--connect','light','--duration-seconds','2'],lambda:service)
        self.assertEqual(code,0)
        self.assertEqual(foreground.call_args.args[1],'protocol.connect')
        self.assertEqual(foreground.call_args.kwargs['duration_seconds'],2)
        self.assertEqual(service.closed,1)

    def test_eof_leaves_menu_without_restarting_or_connecting(self):
        service=MenuService()
        def eof(_):raise EOFError
        self.assertEqual(terminal_menu.run(service,read=eof,write=lambda _:None),'EXIT')
        self.assertEqual(service.calls,[])

    def test_recipient_check_uses_core_and_unknown_failure_is_not_reported_as_absence(self):
        service=MenuService()
        with patch.object(service,'dispatch',return_value={'state':'EXISTS','exists':True}) as command:
            _,output=self.run_menu(['8','0x'+'a'*64,'0'],service)
        command.assert_called_once_with('protocol.recipient_check',{'address':'0x'+'a'*64})
        self.assertTrue(any('GRÖNT' in row for row in output))
        with patch.object(service,'dispatch',side_effect=ValueError('GG_PROTOCOL_RECIPIENT_UNVERIFIABLE')):
            _,output=self.run_menu(['8','0x'+'a'*64,'0'],service)
        self.assertFalse(any('RÖTT' in row for row in output))
        with patch.object(service,'dispatch',return_value={'state':'UNVERIFIABLE','exists':None}):
            _,output=self.run_menu(['8','0x'+'a'*64,'0'],service)
        self.assertFalse(any('RÖTT' in row or 'GRÖNT' in row for row in output))
