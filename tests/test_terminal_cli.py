"""Native terminal input/output, exact command routing and public text safety.

Services in this file are deterministic fixtures; no wallet database, live node,
external RPC, approval store or remembered user state is opened.
"""
from copy import deepcopy
from contextlib import ExitStack,redirect_stderr,redirect_stdout
import asyncio
import io
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget
from backend.terminal_cli import (TerminalApp,TerminalModel,cell_width,clip,main,
                                  parse_command,public_value,safe_text,selected_transfer_review,public_transfer_review,
                                  _light_profile_status,foreground_session,foreground_summary,show_start_status)


def fixture():
    return {'wallet':{'summary':{'known_value_usd':'125.40','account_count':2,'network_count':2,'unpriced_count':1},
        'accounts':[{'id':'watch-1','address':'public-address','chain_id':'solana:mainnet'}],
        'positions':[{'id':'asset-1','account_id':'watch-1','asset_id':'solana:mainnet/slip44:501','symbol':'SOL',
            'network':'Solana','quantity':'1.000000001','value_usd':'102.00','address':'public-address'},
            {'id':'asset-2','account_id':'watch-1','symbol':'TST','network':'Solana',
             'quantity':'31529284.463525','value_usd':None}], 'transfers':[]},
        'marketplace':{'listings':[{'id':'chair','title':'Björkstol','category':'ITEM','material':'WOOD'},
                                   {'id':'hammer','title':'Snickarhammare','category':'TOOL','material':'STEEL'}],
                       'source':'LOCAL','selected':'chair'},
        'consensus':{'state':'RUNNING','online':4,'height':3,'state_height':2,'physical_hosts':1,'operator_count':1,
            'chain_id':'gg-native-fixture','review':None,'validators':[],
            'measurements':[{'elapsed_ms':10},{'elapsed_ms':30},{'elapsed_ms':20}],
            'accounts':[{'index':i,'address':format(i+1,'064x'),'quantity':'1000000' if not i else '0'} for i in range(4)]},
        'activity':[]}


def startup_view(phase, *, source='recovery_startup', error='', processed=None):
    state={'READY':'RUNNING','STOPPED':'STOPPED','UNAVAILABLE':'STOPPED'}.get(phase,'RECOVERING')
    return {'state':state,'node_ready':phase=='READY',
        'protocol_network':{'active':phase!='STOPPED','node_role':'VALIDATOR',
            source:{'phase':phase,'processed_height':processed,'last_error':error,'work_done':'999999'}}}


class FakeService:
    def __init__(self):
        self.state=fixture();self.calls=[];self.closed=0;self.confirm=None;self.secret=None

    def snapshot(self):return deepcopy(self.state)

    def dispatch(self,command,args):
        self.calls.append((command,deepcopy(args)))
        if command=='status':return self.snapshot()
        if command=='help':return {'commands':{'network.start':[],'wallet.watch':['chain_id','address','label']}}
        if command=='wallet.create':
            password=self.secret('Fixture password:')
            if password!='synthetic-only-phrase':raise ValueError('FIXTURE_SECRET_MISMATCH')
            if not self.confirm('Create the fixture wallet only'):raise ValueError('TERMINAL_APPROVAL_REJECTED')
            return {'state':'CREATED','public_key':'fixture-public'}
        return {'state':'OK','command':command,'args':args}

    def close(self):self.closed+=1


class PureTerminalTests(unittest.TestCase):
    def test_syncing_view_shows_local_height_and_distinct_certificate(self):
        view=startup_view('SDK_START')
        view.update(state='SYNCING',certificate_height=6600)
        view['protocol_network'].update(sync_height='6693',node_role='REPLICA')
        model=TerminalModel(view=2,state={'lan_dag':view})
        heading='\n'.join(model.heading(80))
        self.assertIn('Synkar · lokal SDK-höjd 6 693',heading)
        self.assertIn('certifikat 6 600',heading)
        self.assertNotIn('%',heading)
        view['observation']={'stale':True}
        self.assertNotIn('SDK-höjd','\n'.join(model.heading(80)))

    def test_node_view_shows_the_stopped_producer_that_needs_review(self):
        view=startup_view('READY')
        network=view['protocol_network']
        network.update(worker_active=False,worker_wait=None,worker_producer_states={
            '0':{'state':None,'reason':''},
            '1':{'state':'WORK_CONTEXT_CHANGED_REVIEW_REQUIRED','reason':'GG_PROTOCOL_ATTEMPT_WORK_CONTEXT_CHANGED'},
        })
        model=TerminalModel(view=2,state={'lan_dag':view})
        frame='\n'.join(model.frame(100,20))
        self.assertIn('Senast · Producent 2 · Arbetsbeviset har gått ut. Uttrycklig granskning krävs.',frame)
        self.assertNotIn('Producent 1 ·',frame)
        network['worker_producer_states']={}
        network['worker_wait']='REVIEW_REQUIRED'
        self.assertIn('Producentens väntande original behöver granskas.','\n'.join(model.heading(80)))

    def test_node_monitor_shows_short_gpu_activity_and_measured_time(self):
        work={'basis':'OWNED_OPENCL_QUEUE_EVENTS','queue_kernel_percent':.0016,'kernel_ns':1_808_384}
        view={'protocol_network':{'active':True,'gpu_work':work}}
        model=TerminalModel(view=2,state={'lan_dag':view})
        for width in (23,45):
            lines=model.network_monitor(width,16)
            row=next(line for line in lines if line.startswith('GPU-kö'))
            self.assertIn('<0,01 %',row)
            self.assertTrue(row.endswith(' 1,81 ms'))
            self.assertLessEqual(cell_width(row),width)
        view['observation']={'stale':True}
        self.assertTrue(all('GPU-kö' not in line for line in model.network_monitor(45,16)))

    def test_wallet_replay_shows_checked_payments_then_awaits_a_certified_account(self):
        view=startup_view('READY')
        wallet={'state':'VERIFYING','original_replay':{'done':'0','total':'1','percent':0,
            'payments':{'batch':'1','done':'2048','total':'5000','percent':40}}}
        view['protocol_network']['local_validator_wallet']=wallet
        model=TerminalModel(view=2,state={'lan_dag':view})
        self.assertIn('Verifierar betalningar · 40 % · 2 048/5 000 · bunt 1/1','\n'.join(model.frame(120,22)))
        wallet['state']='VERIFIED'
        self.assertIn('Väntar på certifierat kontobevis','\n'.join(model.frame(120,22)))

    def test_node_view_shows_startup_phase_and_terminal_error_at_compact_heights(self):
        model=TerminalModel(view=2,state={'lan_dag':startup_view('VERIFY_HISTORY',processed='45592')})
        frame='\n'.join(model.frame(48,9))
        self.assertIn('Verifierar historiken · höjd 45 592',frame)
        self.assertNotIn('999999',frame)
        model.state['lan_dag']=startup_view('FULL_ORIGINAL_AUDIT',source='archive_startup')
        self.assertIn('Verifierar arkivets original','\n'.join(model.frame(48,20)))
        model.state['lan_dag']=startup_view('UNAVAILABLE')
        frame='\n'.join(model.frame(48,9))
        self.assertIn('Startstatus saknas',frame)
        self.assertNotIn('STARTFEL',frame)
        model.state['lan_dag']=startup_view('UNAVAILABLE',error='GG_FINANCIAL_HISTORY_UNAVAILABLE')
        for height in (8,9,20):
            frame='\n'.join(model.frame(48,height))
            self.assertIn('STARTFEL',frame)
            self.assertIn('GG_FINANCIAL_HISTORY_UNAVAILABLE',frame)

    def test_recovery_bar_displays_measured_step_counts_and_keeps_node_state(self):
        view=startup_view('VERIFY_HISTORY')
        model=TerminalModel(view=2,state={'lan_dag':view})
        network=view['protocol_network']
        labels={'ARCHIVE_SEGMENTS':'Verifierar arkivsegment',
            'STORE_RECORDS':'Kontrollerar lokala poster',
            'CHECKPOINT_HEIGHTS':'Verifierar kontrollpunktens historik',
            'HISTORY_REPLAY':'Spelar upp originalhistoriken',
            'FLOOR_CATCHUP':'Verifierar fram till sparat certifikat'}
        for step,label in labels.items():
            with self.subTest(step=step):
                network['recovery_startup']['phase']='SDK_START' if step=='FLOOR_CATCHUP' else 'VERIFY_HISTORY'
                measurement={'step':step,'done':'2','total':'8'}
                network['recovery_step_progress']=measurement
                lines=model.frame(100,20)
                bar=next(line for line in lines if label in line)
                self.assertIn('[███░░░░░░░░░]',bar)
                self.assertIn('25 % · 2/8',bar)
                self.assertEqual(foreground_summary('protocol.run',view)['recovery_step_progress'],measurement)

        progress={'step':'ARCHIVE_SEGMENTS','done':'8','total':'8'}
        network['recovery_startup']['phase']='VERIFY_HISTORY'
        network['recovery_step_progress']=progress
        for height in (8,9,20):
            lines=model.frame(24,height)
            frame='\n'.join(lines)
            self.assertIn('100 % · 8/8',frame)
            self.assertIn('RECOVERING',frame)
            self.assertNotIn('RUNNING',frame)
            self.assertTrue(all(cell_width(line)<=24 for line in lines))
        model.state['lan_dag']=startup_view('READY')
        model.state['lan_dag']['protocol_network']['recovery_step_progress']=progress
        frame='\n'.join(model.frame(48,20))
        self.assertIn('RUNNING',frame)
        self.assertNotIn('100 %',frame)
        self.assertNotIn('recovery_step_progress',foreground_summary('protocol.run',model.state['lan_dag']))

    def test_recovery_bar_ignores_malformed_or_unknown_step_measurements(self):
        view=startup_view('VERIFY_HISTORY')
        model=TerminalModel(view=2,state={'lan_dag':view})
        base={'step':'HISTORY_REPLAY','done':'2','total':'8'}
        invalid=(None,{'step':'HISTORY_REPLAY','done':'2'},dict(base,percent=25),dict(base,step=['HISTORY_REPLAY']),
            dict(base,step='ESTIMATED'),dict(base,step='FLOOR_CATCHUP'),dict(base,done=True),
            dict(base,done='-1'),dict(base,done='02'),dict(base,done='9'),
            dict(base,total='0'),dict(base,total='9223372036854775808'),dict(base,total='8\x1b[2J'))
        for value in invalid:
            with self.subTest(value=value):
                view['protocol_network']['recovery_step_progress']=value
                heading='\n'.join(model.heading(80))
                self.assertIn('Verifierar historiken',heading)
                self.assertNotIn('%',heading)
                self.assertNotIn('recovery_step_progress',foreground_summary('protocol.run',view))

    def test_foreground_start_reports_a_retired_failed_native_epoch(self):
        service=FakeService()
        failed=startup_view('UNAVAILABLE',error='GG_FINANCIAL_HISTORY_UNAVAILABLE')
        with redirect_stdout(io.StringIO()),self.assertRaisesRegex(ValueError,'GG_FINANCIAL_HISTORY_UNAVAILABLE'):
            foreground_session(service,'protocol.run',failed,json_output=True)
        self.assertEqual(service.calls,[],'Terminal startup failure exits before polling again')

    def test_light_start_replaces_its_status_without_leaving_a_suffix(self):
        displayed = threading.Event()

        class Capture(io.StringIO):
            def write(self, text):
                count = super().write(text)
                if 'Förbereder' in text:
                    displayed.set()
                return count

        stream = Capture()
        with tempfile.TemporaryDirectory() as scratch, redirect_stdout(stream):
            settings = Path(scratch) / 'relay.json'
            with show_start_status(lambda:_light_profile_status(str(settings))):
                settings.touch()
                self.assertTrue(displayed.wait(4))

        waiting, preparing = stream.getvalue().removeprefix('\r').rstrip('\n').split('\r')
        self.assertIn('Väntar på reläets anslutningskort', waiting)
        self.assertIn('Förbereder Light-profilen', preparing)
        self.assertLess(cell_width(preparing.rstrip()), cell_width(waiting))
        self.assertEqual(cell_width(preparing), cell_width(waiting))
        self.assertNotIn('?', stream.getvalue())

    def test_interactive_protocol_displays_before_each_blocking_startup_step(self):
        class Tty(io.StringIO):
            def isatty(self):return True

        labels=['Förbereder nodstarten','Bearbetar startkommandot','Läser nodstatus och öppnar terminalvyn']
        entered=[threading.Event() for _ in labels]
        release=[threading.Event() for _ in labels]
        handoff=[];codes=[];output=Tty()

        def block(stage):
            entered[stage].set()
            if not release[stage].wait(5):raise AssertionError('Test startup was not released')

        class Service(FakeService):
            def dispatch(self,command,args):
                block(1)
                return super().dispatch(command,args)

            def snapshot(self):
                block(2)
                return super().snapshot()

        service=Service()
        def factory():
            block(0)
            return service

        class View:
            def __init__(self,source,**_):
                self.source=source;self.model=TerminalModel()

            async def run_async(self,**options):
                handoff.append((self.model.view,options,output.getvalue(),
                    any(worker.name=='GG terminal startup' and worker.is_alive() for worker in threading.enumerate())))
                self.source.close()

        args=['--interactive','--command','protocol.run','--args','{"path":"fixture.json"}']
        with redirect_stdout(output),redirect_stderr(Tty()),patch('sys.stdin',Tty()),patch('backend.terminal_cli.TerminalApp',View):
            worker=threading.Thread(target=lambda:codes.append(main(args,service_factory=factory)))
            worker.start()
            try:
                for stage,label in enumerate(labels):
                    self.assertTrue(entered[stage].wait(4))
                    self.assertIn(label,output.getvalue().rsplit('\r',1)[-1])
                    self.assertNotIn('\n',output.getvalue())
                    release[stage].set()
            finally:
                for event in release:event.set()
                worker.join(5)

        self.assertFalse(worker.is_alive())
        self.assertEqual(codes,[0])
        self.assertEqual(service.calls,[('protocol.run',{'path':'fixture.json'})])
        self.assertEqual(service.closed,1)
        self.assertEqual(len(handoff),1)
        view,options,rendered,renderer_alive=handoff[0]
        self.assertEqual((view,options,renderer_alive),(2,{'report_start_failure':True},False))
        self.assertTrue(rendered.endswith('\n'))

    def test_start_status_gives_confirmation_an_undisturbed_line(self):
        output=io.StringIO()
        with redirect_stdout(output),show_start_status('Nodstart') as (_,pause):
            with pause():
                print('Godkänn åtgärden')
                waiting=output.getvalue()
                self.assertTrue(waiting.endswith('\nGodkänn åtgärden\n'))
                threading.Event().wait(1.1)
                self.assertEqual(output.getvalue(),waiting)
            self.assertIn('\n\rNodstart',output.getvalue())

    def test_error_causes_keep_codes_without_private_exception_text(self):
        from backend.terminal_cli import _error_report
        try:
            try:raise OSError(5,'PRIVATE fixture path and credentials')
            except OSError as cause:raise ValueError('GG_VALIDATOR_STOP_FAILED') from cause
        except ValueError as error:report=_error_report(error)
        self.assertEqual(report['error'],'GG_VALIDATOR_STOP_FAILED')
        self.assertEqual(report['causes'][1]['errno'],5)
        self.assertNotIn('PRIVATE',json.dumps(report))

    def test_single_sqlite_startup_error_retains_safe_native_code(self):
        from backend.terminal_cli import _error_report

        error=sqlite3.OperationalError('PRIVATE fixture database path')
        error.sqlite_errorcode=sqlite3.SQLITE_BUSY
        error.sqlite_errorname='SQLITE_BUSY'
        self.assertEqual(_error_report(error),{
            'status':'ERROR','error':'TERMINAL_OPERATION_FAILED',
            'causes':[{'type':'OperationalError','sqlite_errorcode':sqlite3.SQLITE_BUSY,
                       'sqlite_errorname':'SQLITE_BUSY'}],
        })

    def test_close_failure_returns_sanitized_json_without_traceback(self):
        service=FakeService();stream=io.StringIO()
        with patch.object(service,'close',side_effect=ValueError('PRIVATE fixture')),redirect_stdout(stream):
            code=main(['--json','--once'],service_factory=lambda:service)
        self.assertEqual(code,1)
        self.assertEqual(json.loads(stream.getvalue())['error'],'TERMINAL_OPERATION_FAILED')
        self.assertNotIn('PRIVATE',stream.getvalue())

    def test_foreground_account_profile_opens_only_for_observation_without_signing(self):
        service=FakeService()
        with redirect_stdout(io.StringIO()),patch('backend.terminal_cli.foreground_session') as foreground:
            code=main(['--json','--foreground','--command','lan.resume','--args','{"profile":"Owner"}',
                       '--account-profile','Alice'],service_factory=lambda:service)
        self.assertEqual(code,0);self.assertEqual(service.closed,1)
        self.assertEqual(service.calls,[('lan.resume',{'profile':'Owner'}),('lan.account_open',{'profile':'Alice'})])
        foreground.assert_called_once()

    def test_account_profile_flag_cannot_attach_to_unrelated_or_background_command(self):
        for args in (['--json','--command','network.start','--account-profile','Alice'],
                     ['--json','--command','lan.resume','--args','{"profile":"Owner"}','--account-profile','Alice']):
            created=[]
            with redirect_stdout(io.StringIO()):code=main(args,service_factory=lambda:created.append(FakeService()))
            self.assertEqual(code,1);self.assertEqual(created,[])

    def test_review_keeps_digest_and_selected_account(self):
        state=fixture();state['consensus']['review']={'id':'gg-review','review_digest':'a'*64,'amount':'1','symbol':'GG-NET-TEST'}
        body={'account_id':'watch-1','amount':'1.000001','symbol':'GGHB','from':'source','to':'recipient','chain_id':'solana:mainnet'}
        state['wallet']['transfers']=[{'id':'sol-review','state':'PREPARED','review_digest':'b'*64,'body':body}]
        review=selected_transfer_review(state,{'account_id':'watch-1'})
        self.assertEqual((review['id'],review['review_digest']),('sol-review','b'*64))
        self.assertEqual(selected_transfer_review(state,{'account_id':'another-watch'}),{})
        self.assertEqual(selected_transfer_review(state,{'account_id':'gg-test-0'})['id'],'gg-review')
        shown=public_transfer_review(review)
        self.assertEqual(shown['Belopp'],'1.000001 GGHB')
        self.assertNotIn('review_digest',shown);self.assertNotIn('id',shown)

    def test_public_catalogue_rows_and_phone_exit_hint(self):
        state=fixture();state['marketplace']['public_catalog']={'rows':[{'id':'collection','name':'Public collection','chain_id':'eip155:1'}]}
        model=TerminalModel(state=state,view=1,public_market=True)
        self.assertEqual(model.rows()[0]['id'],'collection')
        self.assertIn('Public collection','\n'.join(model.frame(80,24)))
        self.assertIn('q ut',model.frame(40,24)[-1])

    def test_phone_desktop_and_wide_fit_cells_keep_exact_quantity_and_unknown_price(self):
        for width,height in [(40,24),(80,24),(120,40)]:
            for view in range(3):
                model=TerminalModel(state=fixture(),view=view)
                frame=model.frame(width,height)
                self.assertEqual(height,len(frame))
                self.assertTrue(all(cell_width(line)<=width for line in frame))
                self.assertIn('[WALLET]' if view==0 else '[MP]' if view==1 else '[NÄTVERK]','\n'.join(frame))
                if not view:
                    self.assertIn('31 529 284.463525','\n'.join(frame))
                    self.assertIn('1 utan pris','\n'.join(frame))
                if view==2:
                    self.assertIn('4/4','\n'.join(frame))
                    self.assertIn('lokalt test','\n'.join(frame))
        wide='\n'.join(TerminalModel(state=fixture()).frame(120,40))
        self.assertIn('╮ ╭─ ÖVERSIKT',wide)
        self.assertNotIn('╮ ╭','\n'.join(TerminalModel(state=fixture()).frame(80,24)))

    def test_wallet_meter_chart_and_activity_use_selected_asset_data(self):
        state=fixture()
        wallet=state['wallet']
        sol,other=wallet['positions']
        sol.update(price_state='STALE_OR_MISSING',sparkline={'prices':[2,3,1,4]})
        other.update(asset_id='solana:mainnet/token:other',value_usd='23.40')
        wallet['transfers']=[
            {'state':'FINALIZED','updated_at':2,'body':{'account_id':'watch-1','asset_id':sol['asset_id'],'amount':'0.25'}},
            {'state':'SUBMITTED','updated_at':3,'body':{'account_id':'other','asset_id':sol['asset_id'],'amount':'99'}},
            {'state':'PREPARED','updated_at':4,'body':{'account_id':'watch-1','asset_id':sol['asset_id'],'amount':'88'}},
        ]
        frame='\n'.join(TerminalModel(state=state).frame(120,32))
        for expected in ('SOL 81 %','TST 19 %','▰','PRISHISTORIK · SPARAD','Finaliserad · 0.25 SOL'):
            self.assertIn(expected,frame)
        self.assertRegex(frame,r'PRISHISTORIK · SPARAD[^\n]*\n[^\n]*[\u2801-\u28ff]')
        for excluded in ('asset id','chain id','public-address','99 SOL','88 SOL'):
            self.assertNotIn(excluded,frame)
        wallet['summary']['known_value_usd']=None
        for row in wallet['positions']:row['value_usd']=None
        unpriced='\n'.join(TerminalModel(state=state).frame(120,32))
        self.assertIn('VÄRDERING SAKNAS',unpriced)
        lines=unpriced.splitlines()
        arc_start=next(index for index,line in enumerate(lines) if 'VÄRDERING SAKNAS' in line)+1
        arc=lines[arc_start:arc_start+8]
        center=arc[-1].index('—')
        self.assertEqual('⣿⣿⣿⣿   —',''.join(line[center] for line in arc))
        self.assertIn('┄┄┄',unpriced)
        self.assertNotIn('$0.00',unpriced)

    def test_terminal_escape_and_bidi_injection_cannot_reach_render_or_json(self):
        attack='ok\x1b[2J\x1b]52;c;stolen\x07\x1bPmalicious\x1b\\\r\u202eevil\x00'
        state=fixture();state['wallet']['positions'][0]['symbol']=attack
        state['wallet']['positions'][0]['private_key']='never-display'
        value=public_value(state)
        rendered='\n'.join(TerminalModel(state=value,details=True).frame(80,24))
        encoded=json.dumps(value)
        for bad in ('\x1b','\x00','\r','\u202e','stolen','malicious','never-display'):
            self.assertNotIn(bad,rendered+encoded)
        self.assertEqual({'v':None},public_value({'v':float('nan')}))
        self.assertEqual(3,cell_width('界e\u0301'))
        self.assertLessEqual(cell_width(clip('界界界',4)),4)

    def test_detail_address_is_complete_and_scrollable_without_horizontal_overflow(self):
        state=fixture();address='0123456789abcdef'*4
        state['wallet']['positions'][0]['address']=address
        model=TerminalModel(state=state,details=True)
        seen=''
        for offset in range(0,100,8):
            model.detail_offset=offset
            frame=model.frame(40,24)
            self.assertTrue(all(cell_width(line)<=40 for line in frame))
            seen+=''.join(line.strip() for line in frame)
        self.assertIn(address,seen)

    def test_parser_keeps_financial_strings_and_never_evaluates_shell(self):
        command,args=parse_command(':network.prepare sender=0 recipient=pub amount=0.000001')
        self.assertEqual('network.prepare',command)
        self.assertEqual({'sender':0,'recipient':'pub','amount':'0.000001'},args)
        self.assertEqual({'count':32},parse_command('network.benchmark {"count":32}')[1])
        self.assertEqual('$(touch bad)',parse_command('wallet.watch label="$(touch bad)"')[1]['label'])
        for text in ('network.start; del /s *','wallet.create password=bad','wallet.create {"nested":{"seed":"bad"}}'):
            with self.assertRaises((ValueError,TypeError)):parse_command(text)
        with self.assertRaises(ValueError):parse_command('network.benchmark count=1',{'count':2})

    def test_local_validator_cli_arguments_preserve_a_scoped_windows_root(self):
        root=r'C:\GG Test\dagoblin-local-testnet'
        pin='a'*64
        start=f"protocol.local_validator_start index=1 expected_generation=0 genesis_hash={pin}"
        with patch('backend.terminal_cli.os.name','nt'):
            command,args=parse_command(start+f" testnet_root='{root}'")
            with self.assertRaisesRegex(ValueError,'TERMINAL_UNC_PATH_FORBIDDEN'):
                parse_command(start+r" testnet_root='\\server\share\testnet'")
        self.assertEqual(command,'protocol.local_validator_start')
        self.assertEqual(args,{'index':1,'expected_generation':0,'genesis_hash':pin,'testnet_root':root})

    def test_local_validator_cli_accepts_mining_and_budget_in_one_command(self):
        controls={'producer_slot':0,'duration_seconds':120,'produce_empty':False,'compute':'CPU_GPU',
            'start_at_unix_ms':1_900_000_000_000}
        budget={'overall':100,'cpu':5,'gpu':5,'network':100}
        command,args=parse_command('protocol.local_validator_start index=1 expected_generation=0',
            {'mining':controls,'work_budget':budget})
        self.assertEqual(command,'protocol.local_validator_start')
        self.assertEqual(args,{'index':1,'expected_generation':0,'mining':controls,'work_budget':budget})

    def test_optional_start_mining_status_preserves_running_validator(self):
        view=startup_view('READY');network=view['protocol_network']
        model=TerminalModel(view=2,state={'lan_dag':view})
        network['operator_start']={'state':'WAITING_FOR_WALLET','last_error':''}
        self.assertIn('Mining inväntar walletens verifierade kontobevis.',model.heading(88))
        network['operator_start']={'state':'NODE_STARTED','last_error':'GG_PROTOCOL_MINING_START_MISSED'}
        heading='\n'.join(model.heading(88))
        self.assertIn('RUNNING',heading)
        self.assertIn('Den gemensamma starttiden passerade.',heading)
        self.assertNotIn('STARTFEL',heading)


    def test_json_help_uses_shared_help_without_service_database_or_network(self):
        import socket
        from backend import terminal_service
        with tempfile.TemporaryDirectory(prefix='gg-cli-help-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget, ExitStack() as guards:
                guards.enter_context(patch.dict(os.environ,{
                    'GG_TERMINAL_STATE_ROOT':str(budget.path/'state'),
                    'GG_TERMINAL_DATA_ROOT':str(budget.path/'data')}))
                for target in ('backend.terminal_service.TerminalService',
                               'backend.terminal_service.assets.bootstrap',
                               'backend.terminal_service.assets.db',
                               'sqlite3.connect','socket.socket','subprocess.Popen',
                               'getpass.getpass','builtins.input'):
                    guards.enter_context(patch(target,side_effect=AssertionError('HELP_EFFECT: '+target)))
                shared=terminal_service.command_help()
                for argv in (['--json','--command','help'],
                             ['--json','--command',':help'],
                             ['--json','--command',' help {} '],
                             ['--json','--once','--command','help','--args',' {} ']):
                    with self.subTest(argv=argv):
                        out=io.StringIO();err=io.StringIO()
                        with redirect_stdout(out),redirect_stderr(err):
                            code=main(argv,lambda:self.fail('HELP_SERVICE_FACTORY'))
                        self.assertEqual((code,err.getvalue()),(0,''))
                        self.assertEqual(json.loads(out.getvalue()),shared)
                        self.assertEqual(out.getvalue(),json.dumps(public_value(shared),ensure_ascii=False,allow_nan=False)+'\n')
                self.assertEqual(list(budget.path.iterdir()),[])
                budget.check_budget()

    def test_service_help_and_json_cli_share_live_command_table_and_independent_results(self):
        from backend import terminal_service
        # Call the real dispatch help branch without the unrelated constructor.
        service=object.__new__(terminal_service.TerminalService)
        service._lock=threading.RLock();service._closed=False;service._closing=False
        commands=dict(terminal_service.COMMANDS,**{'owned.help_probe':{'z','a'}})
        with patch.object(terminal_service,'COMMANDS',commands):
            first=service.dispatch('help',{})
            out=io.StringIO()
            with redirect_stdout(out):code=main(['--json','--command','help'],lambda:self.fail('HELP_SERVICE_FACTORY'))
            self.assertEqual(code,0);self.assertEqual(json.loads(out.getvalue()),first)
            self.assertEqual(first['commands']['owned.help_probe'],['a','z'])
            first['commands']['owned.help_probe'].append('owned later result change')
            self.assertEqual(service.dispatch('help',{})['commands']['owned.help_probe'],['a','z'])
            self.assertEqual(commands['owned.help_probe'],{'a','z'})
            with self.assertRaisesRegex(ValueError,'TERMINAL_COMMAND_ARGUMENTS'):
                service.dispatch('help',{'unexpected':'owned'})

    def test_json_help_keeps_argument_and_mode_errors_before_service(self):
        cases=[
            (['--command','help unexpected=1'],'TERMINAL_COMMAND_ARGUMENTS'),
            (['--command','help','--args','{"unexpected":1}'],'TERMINAL_COMMAND_ARGUMENTS'),
            (['--command','help','--args','{"x":1,"x":2}'],'TERMINAL_DUPLICATE_ARGUMENT'),
            (['--command','help','--args','{"password":"owned-only"}'],'TERMINAL_SECRET_REQUIRES_INTERACTIVE_INPUT'),
            (['--command','help','--duration-seconds','1'],'TERMINAL_FOREGROUND_DURATION_LIMIT'),
            (['--command','help','--foreground'],'TERMINAL_FOREGROUND_LOCAL_START_REQUIRED'),
            (['--command','help','--interactive'],'TERMINAL_INTERACTIVE_START_REQUIRED'),
            (['--command','help','--check'],'TERMINAL_CHECK_READ_ONLY_REQUIRED'),
        ]
        for argv,error in cases:
            with self.subTest(argv=argv):
                out=io.StringIO();err=io.StringIO()
                with redirect_stdout(out),redirect_stderr(err):
                    code=main(['--json',*argv],lambda:self.fail('INVALID_HELP_SERVICE_FACTORY'))
                self.assertEqual((code,err.getvalue()),(1,''))
                self.assertEqual(json.loads(out.getvalue()),{'status':'ERROR','error':error})

    def test_json_help_fast_path_does_not_change_activity_status_or_text_help(self):
        for argv,command in ((['--json','--command','activity'],'activity'),
                             (['--json','--command','status'],'status'),
                             (['--once','--command','help'],'help')):
            with self.subTest(argv=argv):
                service=FakeService();out=io.StringIO()
                with redirect_stdout(out):code=main(argv,lambda:service)
                self.assertEqual(code,0)
                self.assertEqual(service.calls,[(command,{})]);self.assertEqual(service.closed,1)
                if command=='help':self.assertEqual(json.loads(out.getvalue()),service.dispatch('help',{}))

    def test_fresh_launcher_json_help_has_no_writes_database_network_or_service(self):
        from backend import terminal_service
        project=Path(__file__).resolve().parents[1]
        script=r"""
import os,runpy,sys
from unittest.mock import patch
def reject_effect(event,args):
    if event=='open':
        flags=args[2]
        if type(flags) is int and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
            raise AssertionError('HELP_WRITE_OPEN')
    if event in {'os.mkdir','os.remove','os.rename','os.rmdir','os.link','os.symlink',
                 'sqlite3.connect','socket.__new__','socket.connect','socket.bind','subprocess.Popen'}:
        raise AssertionError('HELP_EFFECT: '+event)
sys.addaudithook(reject_effect)
sys.argv=[sys.argv[1],'--json','--command','help']
with patch('backend.terminal_service.TerminalService',side_effect=AssertionError('HELP_SERVICE_INIT')):
    runpy.run_path(sys.argv[0],run_name='__main__')
"""
        with tempfile.TemporaryDirectory(prefix='gg-cli-help-launcher-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                env=dict(os.environ)
                for name in ('GG_TERMINAL_STATE_ROOT','GG_TERMINAL_DATA_ROOT','GG_DESKTOP_STATE_ROOT',
                             'GG_DESKTOP_DATA_ROOT','GG_DATA_HOME','GG_USER_HOME','GG_RUNTIME_DIR',
                             'GG_LONG_MEMORY_ROOT','GG_RESEARCH_DESK_ROOT','LOCALAPPDATA',
                             'XDG_DATA_HOME','XDG_STATE_HOME','XDG_CACHE_HOME'):
                    env[name]=str(budget.path/name)
                env.update(PYTHONDONTWRITEBYTECODE='1',TEMP=str(budget.path),TMP=str(budget.path))
                result=subprocess.run([sys.executable,'-X','utf8','-B','-c',script,str(project/'gg-cli.py')],
                    cwd=project,env=env,capture_output=True,text=True,encoding='utf-8',timeout=20)
                self.assertEqual(result.returncode,0,result.stderr[-2000:])
                self.assertEqual(result.stderr,'')
                self.assertEqual(json.loads(result.stdout),public_value(terminal_service.command_help()))
                self.assertEqual(list(budget.path.iterdir()),[])
                budget.check_budget()

    def test_json_cli_routes_actual_dispatch_returns_result_and_closes(self):
        service=FakeService();stdout=io.StringIO()
        with redirect_stdout(stdout):
            result=main(['--json','--command','network.prepare','--args','{"sender":0,"recipient":"pub","amount":"1.000001"}'],lambda:service)
        self.assertEqual(0,result)
        self.assertEqual('1.000001',service.calls[0][1]['amount'])
        self.assertEqual('network.prepare',json.loads(stdout.getvalue())['command'])
        self.assertEqual(1,service.closed)

    def test_noninteractive_approval_and_secret_fail_closed_without_getpass(self):
        service=FakeService();stdout=io.StringIO()
        with redirect_stdout(stdout),patch('getpass.getpass',side_effect=AssertionError('must not read redirected stdin')):
            code=main(['--json','--command','wallet.create','--args','{"label":"fixture"}'],lambda:service)
        self.assertEqual(1,code)
        self.assertEqual('TERMINAL_INTERACTIVE_INPUT_REQUIRED',json.loads(stdout.getvalue())['error'])
        self.assertNotIn('synthetic-only-phrase',stdout.getvalue())
        self.assertEqual(1,service.closed)

    def test_one_shot_tty_uses_hidden_password_and_literal_human_confirmation(self):
        class TtyBuffer(io.StringIO):
            def isatty(self):return True
        service=FakeService();out=TtyBuffer()
        with redirect_stdout(out),patch('sys.stdin.isatty',return_value=True),\
             patch('getpass.getpass',return_value='synthetic-only-phrase') as hidden,\
             patch('builtins.input',return_value='yes') as answer:
            code=main(['--once','--command','wallet.create','--args','{"label":"fixture"}'],lambda:service)
        self.assertEqual(0,code);hidden.assert_called_once();answer.assert_called_once()
        self.assertIn('CREATED',out.getvalue());self.assertNotIn('synthetic-only-phrase',out.getvalue())
        self.assertEqual(1,service.closed)

    def test_secret_in_cli_arguments_rejected_before_service_dispatch(self):
        service=FakeService();out=io.StringIO()
        with redirect_stdout(out):code=main(['--json','--command','wallet.create','--args','{"password":"bad"}'],lambda:service)
        self.assertEqual(1,code);self.assertEqual([],service.calls)
        self.assertEqual('TERMINAL_SECRET_REQUIRES_INTERACTIVE_INPUT',json.loads(out.getvalue())['error'])

    def test_frontend_import_is_headless_and_has_no_terminal_dependency_for_once(self):
        script="import sys; import backend.terminal_cli; assert not any(k.startswith(('PySide6','PyQt','solders','prompt_toolkit')) for k in sys.modules)"
        result=subprocess.run([sys.executable,'-c',script],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=10)
        self.assertEqual(0,result.returncode,result.stderr)


class CliOutputContractTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(prefix='gg-cli-output-')
        self.addCleanup(temporary.cleanup)
        self.budget=ArtifactBudget(Path(temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)

    def capture(self,args,service):
        out=io.StringIO();err=io.StringIO()
        with redirect_stdout(out),redirect_stderr(err):
            code=main(args,lambda:service)
        self.budget.check_budget()
        return code,out.getvalue(),err.getvalue()

    def test_observed_normal_and_error_output_contracts(self):
        service=FakeService()
        with patch.object(service,'snapshot',return_value={
                'state':'OK','message':'Björkstol','quantity':'1.000001'}):
            self.assertEqual(self.capture(['--json','--once'],service),(
                0,'{"state": "OK", "message": "Björkstol", "quantity": "1.000001"}\n',''))
        self.assertEqual(service.closed,1)
        for args,expected in (
            (['--json','--once'],(1,'{"status": "ERROR", "error": "GG_FIXTURE_DISPATCH_FAILED"}\n','')),
            (['--once'],(1,'','GG: GG_FIXTURE_DISPATCH_FAILED\n')),
        ):
            with self.subTest(args=args):
                service=FakeService()
                with patch.object(service,'snapshot',side_effect=ValueError('GG_FIXTURE_DISPATCH_FAILED')):
                    self.assertEqual(self.capture(args,service),expected)
                self.assertEqual(service.closed,1)

    def test_json_success_is_published_only_after_successful_cleanup(self):
        service=FakeService();out=io.StringIO();observed=[]
        def close():
            observed.append(out.getvalue())
            service.closed+=1
        with redirect_stdout(out),patch.object(service,'close',side_effect=close):
            code=main(['--json','--once'],lambda:service)
        self.assertEqual((code,observed,service.closed),(0,[''],1))
        self.assertEqual(json.loads(out.getvalue()),public_value(fixture()))

    def test_primary_json_failure_retains_sanitized_cleanup_failure_in_one_document(self):
        service=FakeService()
        with patch.object(service,'snapshot',side_effect=ValueError('GG_FIXTURE_DISPATCH_FAILED')),\
             patch.object(service,'close',side_effect=OSError(5,'PRIVATE synthetic cleanup')) as close:
            code,out,err=self.capture(['--json','--once'],service)
        self.assertEqual((code,err),(1,''));close.assert_called_once()
        self.assertEqual(json.loads(out),{
            'status':'ERROR','error':'GG_FIXTURE_DISPATCH_FAILED',
            'cleanup_error':{'status':'ERROR','error':'TERMINAL_OPERATION_FAILED',
                             'causes':[{'type':'OSError','errno':5}]}})
        self.assertNotIn('PRIVATE',out)

    def test_operation_interrupts_keep_130_when_cleanup_also_fails(self):
        for interruption in (KeyboardInterrupt,EOFError):
            for json_output in (False,True):
                for close_fails in (False,True):
                    with self.subTest(interruption=interruption.__name__,json=json_output,close_fails=close_fails):
                        service=FakeService();args=['--once']+(['--json'] if json_output else [])
                        cleanup=ValueError('PRIVATE synthetic cleanup') if close_fails else None
                        with patch.object(service,'snapshot',side_effect=interruption),\
                             patch.object(service,'close',side_effect=cleanup) as close:
                            code,out,err=self.capture(args,service)
                        self.assertEqual(code,130);close.assert_called_once()
                        self.assertNotIn('PRIVATE',out+err)
                        if close_fails and json_output:
                            self.assertEqual(json.loads(out)['error'],'TERMINAL_OPERATION_FAILED')
                            self.assertEqual(err,'')
                        elif close_fails:
                            self.assertEqual((out,err),('','GG: TERMINAL_OPERATION_FAILED\n'))
                        else:self.assertEqual((out,err),('',''))

    def test_cleanup_interrupts_are_130_and_never_publish_json_success(self):
        for interruption in (KeyboardInterrupt,EOFError):
            with self.subTest(interruption=interruption.__name__):
                service=FakeService()
                with patch.object(service,'close',side_effect=interruption) as close:
                    self.assertEqual(self.capture(['--json','--once'],service),(130,'',''))
                close.assert_called_once()

    def test_text_cleanup_failure_keeps_observed_frame_and_error_channels(self):
        service=FakeService()
        with patch.object(service,'close',side_effect=ValueError('PRIVATE synthetic cleanup')) as close:
            code,out,err=self.capture(['--once','--width','40','--height','24'],service)
        self.assertEqual((code,err),(1,'GG: TERMINAL_OPERATION_FAILED\n'));close.assert_called_once()
        self.assertEqual(out,'\n'.join(TerminalModel(state=public_value(fixture()),
            notice='Lokal status · --command help visar kommandon').frame(40,24))+'\n')
        self.assertTrue(all(cell_width(line)<=40 for line in out.splitlines()))

    def test_foreground_json_progress_stays_live_and_cancellation_keeps_130(self):
        class FlushedBuffer(io.StringIO):
            def __init__(self):
                super().__init__();self.flushed=[]
            def flush(self):self.flushed.append(self.getvalue())
        for close_fails in (False,True):
            with self.subTest(close_fails=close_fails):
                service=FakeService();out=FlushedBuffer();err=io.StringIO();seen=[]
                def foreground(*args,**kwargs):
                    self.assertTrue(out.flushed,'Initial foreground result was not flushed before following')
                    seen.append(json.loads(out.flushed[-1])['command'])
                    print('{"state":"FIXTURE_PROGRESS"}')
                    raise KeyboardInterrupt
                cleanup=ValueError('PRIVATE synthetic cleanup') if close_fails else None
                with redirect_stdout(out),redirect_stderr(err),\
                     patch('backend.terminal_cli.foreground_session',side_effect=foreground),\
                     patch.object(service,'close',side_effect=cleanup) as close:
                    code=main(['--json','--foreground','--command','network.start'],lambda:service)
                self.assertEqual((code,seen,err.getvalue()),(130,['network.start'],''));close.assert_called_once()
                rows=[json.loads(line) for line in out.getvalue().splitlines()]
                self.assertEqual(len(rows),3 if close_fails else 2)
                self.assertEqual(rows[1],{'state':'FIXTURE_PROGRESS'})
                self.assertNotIn('PRIVATE',out.getvalue())

    def test_foreground_initial_json_arrives_on_buffered_pipe_before_follow(self):
        service=FakeService();err=io.StringIO();received=[];arrived=threading.Event()
        read_fd,write_fd=os.pipe()
        with os.fdopen(read_fd,'rb',buffering=0) as reader,\
             os.fdopen(write_fd,'w',encoding='utf-8',buffering=8192,newline='') as out:
            def receive():
                received.append(reader.readline())
                arrived.set()
            thread=threading.Thread(target=receive)
            thread.start()
            def foreground(*args,**kwargs):
                self.assertTrue(arrived.wait(2),'Buffered pipe did not receive the initial result before follow')
                raise KeyboardInterrupt
            try:
                with redirect_stdout(out),redirect_stderr(err),\
                     patch('backend.terminal_cli.foreground_session',side_effect=foreground):
                    code=main(['--json','--foreground','--command','network.start'],lambda:service)
            finally:
                out.close()
                thread.join(3)
            self.assertFalse(thread.is_alive())
        self.assertEqual((code,service.closed,err.getvalue()),(130,1,''))
        self.assertEqual(json.loads(received[0]),{'state':'OK','command':'network.start','args':{}})


class NativeTerminalTests(unittest.IsolatedAsyncioTestCase):
    async def until(self,predicate,timeout=5):
        async with asyncio.timeout(timeout):
            while not predicate():await asyncio.sleep(.01)

    def output(self,width=80,height=24):
        from prompt_toolkit.output.vt100 import Vt100_Output
        from prompt_toolkit.data_structures import Size
        stream=io.StringIO()
        return stream,Vt100_Output(stream,lambda:Size(rows=height,columns=width),term='xterm-256color',enable_cpr=False,enable_bell=False)

    async def test_finite_terminal_exposes_the_same_deadline_used_for_shutdown(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        from time import monotonic_ns

        service=FakeService();deadlines=[]
        service.set_terminal_session_deadline=deadlines.append
        with create_pipe_input() as pipe:
            _,output=self.output()
            app=TerminalApp(service,input=pipe,output=output)
            before=monotonic_ns()
            task=asyncio.create_task(app.run_async(duration_seconds=1))
            try:
                await self.until(lambda:bool(deadlines))
                self.assertEqual(len(deadlines),1)
                self.assertLessEqual(before+10**9,deadlines[0])
                self.assertLess(deadlines[0],monotonic_ns()+10**9)
                await asyncio.wait_for(task,5)
                self.assertGreaterEqual(monotonic_ns(),deadlines[0])
            finally:
                if not task.done():
                    pipe.send_text('q')
                    await asyncio.wait_for(task,5)
        self.assertEqual(service.closed,1)

    async def test_work_renewal_review_keeps_the_network_view_and_opens_details_on_enter(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        review={'automatic_retry':False,'core_id':'a'*64,'maximum_additional_broadcasts':1,'new_payment_signatures':False,
            'original_core_unchanged':True,'payment_count':5000,'payment_ids':['b'*64]*5000,'payment_signatures_unchanged':True,
            'review_id':'c'*32,'state':'WORK_RENEWAL_REVIEW'}
        service=FakeService()
        service.state['lan_dag']=startup_view('READY')
        def dispatch(command,args):
            service.calls.append((command,deepcopy(args)))
            if command=='protocol.status':return deepcopy(service.state['lan_dag'])
            return deepcopy(review)
        service.dispatch=dispatch
        with create_pipe_input() as pipe:
            _,output=self.output(width=110,height=24)
            app=TerminalApp(service,input=pipe,output=output)
            app.model.view=2
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:app.application.is_running and bool(app.model.protocol()) and not app.model.busy)
                network=app.model.frame(110,24)
                for title in ('NOD OCH KONTON','NODMONITOR','BLOCKLOGG'):
                    self.assertIn(title,'\n'.join(network))
                self.assertTrue(app.submit('protocol.work_renew_review',{'producer_slot':0}))
                await self.until(lambda:not app.model.busy and app.model.result_details)
                self.assertFalse(app.model.details)
                self.assertEqual(app.model.frame(110,24)[:-2],network[:-2])
                self.assertIn('Enter öppnar',app.model.notice)
                pipe.send_text('\r')
                await self.until(lambda:app.model.details)
                visible='\n'.join(app.model.frame(110,24))
                for part in ('review id: '+review['review_id'],'payment count: 5000','maximum additional broadcasts: 1','automatic retry: False'):
                    self.assertIn(part,visible)
                self.assertEqual(list(app.model.result)[-1],'payment_ids')
                self.assertEqual(app.model.result['payment_ids'],public_value(review)['payment_ids'])
                pipe.send_text('\r')
                await self.until(lambda:not app.model.details)
                self.assertEqual(app.model.frame(110,24)[:-2],network[:-2])
                self.assertEqual([call for call in service.calls if call[0]!='protocol.status'],
                                 [('protocol.work_renew_review',{'producer_slot':0})])
            finally:
                pipe.send_text('q')
                await asyncio.wait_for(task,5)

    async def test_protocol_start_failure_exit_allows_manual_recovery_in_same_session(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        for recover in (False,True):
            with self.subTest(recover=recover),create_pipe_input() as pipe:
                _,output=self.output()
                service=FakeService()
                service.state['lan_dag']=startup_view('UNAVAILABLE',error='GG_FINANCIAL_HISTORY_UNAVAILABLE')
                dispatch=service.dispatch
                def lifecycle(command,args):
                    result=dispatch(command,args)
                    if command=='protocol.node_stop':service.state['lan_dag']=startup_view('STOPPED')
                    if command=='protocol.run':service.state['lan_dag']=startup_view('VERIFY_HISTORY')
                    if command=='protocol.status':return deepcopy(service.state['lan_dag'])
                    return result
                service.dispatch=lifecycle
                app=TerminalApp(service,input=pipe,output=output)
                app.model.view=2
                task=asyncio.create_task(app.run_async(report_start_failure=True))
                try:
                    await self.until(lambda:bool(app.model.protocol()) and not app.model.busy)
                    self.assertFalse(task.done(),'Interactive failure stays visible')
                    app.submit('protocol.node_stop',{})
                    await self.until(lambda:not app.model.busy)
                    if recover:
                        app.submit('protocol.run',{'path':'fixture-start.json'})
                        await self.until(lambda:not app.model.busy)
                        service.state['lan_dag']=startup_view('READY')
                        await self.until(lambda:app.model.protocol().get('node_ready') is True)
                finally:
                    pipe.send_text('q')
                    if recover:await asyncio.wait_for(task,5)
                    else:
                        with self.assertRaisesRegex(ValueError,'GG_FINANCIAL_HISTORY_UNAVAILABLE'):
                            await asyncio.wait_for(task,5)
                self.assertEqual(1,service.closed)

    async def test_exit_retains_replica_start_error_when_cleanup_reports_stop_pending(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        from backend.terminal_cli import _error_report

        service=FakeService()
        view=startup_view('FAILED',error='GG_SDK_STORAGE_FILES_MISSING')
        view['protocol_network']['node_role']='REPLICA'
        service.state['lan_dag']=view
        close=service.close
        def close_with_pending_stop():
            close()
            try:raise TimeoutError('GG_NATIVE_STOP_PENDING')
            except TimeoutError as cause:raise ValueError('GG_VALIDATOR_STOP_FAILED') from cause

        with create_pipe_input() as pipe,patch.object(service,'close',side_effect=close_with_pending_stop):
            _,output=self.output()
            app=TerminalApp(service,input=pipe,output=output)
            app.model.view=2
            task=asyncio.create_task(app.run_async(report_start_failure=True))
            try:await self.until(lambda:bool(app.model.protocol()) and not app.model.busy)
            finally:
                pipe.send_text('q')
                with self.assertRaisesRegex(ValueError,'^GG_SDK_STORAGE_FILES_MISSING$') as error:
                    await asyncio.wait_for(task,5)
        self.assertEqual(1,service.closed)
        self.assertEqual(_error_report(error.exception)['cleanup'],[
            {'type':'ValueError','code':'GG_VALIDATOR_STOP_FAILED',
                'cause':{'type':'TimeoutError','code':'GG_NATIVE_STOP_PENDING'}}])

    async def test_live_lan_resource_editor_shows_every_budget_and_uses_shared_command(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        from backend.gg_dag_hardware import ResourceBudget,bottleneck_plan
        service=FakeService()
        budget=ResourceBudget().public()
        info={'budget':budget,'hardware':{'gpu_compute_supported':True},'plan':{}}
        service.state['lan_dag']={'lan_setup':{'active':True},'dag_resources':info}
        def dispatch(command,args):
            service.calls.append((command,deepcopy(args)))
            budget.update(args['budget'])
            names=['cpu','gpu','ram','network']
            info['plan']=bottleneck_plan(dict(zip(names,[6000,12000,24000,10000])),
                                         ResourceBudget.from_public(budget),active=names)
            return {'state':'UPDATED'}
        service.dispatch=dispatch
        with create_pipe_input() as pipe:
            _,output=self.output(100,30)
            app=TerminalApp(service,input=pipe,output=output)
            app.model.view=2
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:bool(app.model.resource_fields()[1]) and not app.model.busy)
                pipe.send_text('c');await self.until(lambda:app.model.resource_index==0)
                view='\n'.join(app.model.frame(100,30))
                self.assertTrue(all(name in view for name in ('CPU','GPU','Minne','Nätverk')))
                self.assertIn(('class:accent','[100 %]'),app._fragments())
                pipe.send_text('\t'*3+'\x1b[B');await self.until(lambda:app.model.resource_index==4)
                narrow=app.model.frame(32,11)
                self.assertTrue(any('Nätverk' in row and '[100 %]' in row for row in narrow))
                pipe.send_text('\r');await self.until(lambda:app.mode=='resource')
                pipe.send_text('0\r');await self.until(lambda:app.model.notice=='Ange 1–100 %.')
                self.assertEqual(service.calls,[])
                pipe.send_text('\r');await self.until(lambda:app.mode=='resource')
                pipe.send_text('10\r')
                await self.until(lambda:budget['network']==10 and not app.model.busy)
                self.assertIn(('lan.resources',{'budget':{'network':10.0}}),service.calls)
                self.assertIn('behov 16.7 %','\n'.join(app.model.frame(100,30)))
                self.assertIn(('class:accent','[10 %]'),app._fragments())
                pipe.send_text('+');await self.until(lambda:budget['network']==11 and not app.model.busy)
            finally:
                pipe.send_text('\x11');await asyncio.wait_for(task,5)

    async def test_live_protocol_resource_editor_uses_exact_revision_and_shows_bottleneck(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        from backend.gg_native_resources import LiveWorkBudget
        service=FakeService()
        work=LiveWorkBudget(None)
        work.observe_submission(800_000,100_000_000,100_000_000)
        initial=work.snapshot()
        resources={'work_budget':initial}
        service.state['protocol_network']={'active':True,'resources':resources}
        def dispatch(command,args):
            if command=='protocol.status':return service.snapshot()
            service.calls.append((command,deepcopy(args)))
            resources['work_budget']=work.configure(args.get('budget'),automatic=args.get('automatic'),expected_epoch=args['expected_epoch'],
                expected_revision=args['expected_revision'])
            return {'state':'RESOURCES_APPLIED'}
        service.dispatch=dispatch
        with create_pipe_input() as pipe:
            _,output=self.output(100,30)
            app=TerminalApp(service,input=pipe,output=output)
            app.model.view=2
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:bool(app.model.resource_fields()[1]) and not app.model.busy)
                pipe.send_text('c');await self.until(lambda:app.model.resource_index==0)
                pipe.send_text('\t'*4);await self.until(lambda:app.model.resource_index==4)
                pipe.send_text('\r');await self.until(lambda:app.mode=='resource')
                pipe.send_text('10\r')
                await self.until(lambda:resources['work_budget']['revision']==1 and not app.model.busy)
                self.assertEqual(service.calls,[('protocol.node_resources',{'budget':{'network':10.0},
                    'expected_revision':initial['revision'],'expected_epoch':initial['epoch']})])
                frame='\n'.join(app.model.frame(100,30))
                self.assertIn('[10 %] → 10 %',frame)
                self.assertIn('100 % → 6.4 %',frame)
                self.assertIn('GPU · inaktiv',frame)
                pipe.send_text('\t');await self.until(lambda:app.model.resource_index==5)
                pipe.send_text('\r');await self.until(lambda:resources['work_budget']['automatic'] and not app.model.busy)
                self.assertEqual(service.calls[-1],('protocol.node_resources',{'automatic':True,
                    'expected_revision':initial['revision']+1,'expected_epoch':initial['epoch']}))
                self.assertIn('[På]','\n'.join(app.model.frame(100,30)))
            finally:
                pipe.send_text('\x11');await asyncio.wait_for(task,5)

    @unittest.skipUnless(sys.platform=='win32','Windows has no SIGWINCH')
    async def test_windows_resize_reflows_certified_ticker_without_input(self):
        from prompt_toolkit.data_structures import Size
        from prompt_toolkit.input.defaults import create_pipe_input

        class StatusService(FakeService):
            def dispatch(self,command,args):
                if command=='protocol.status':return deepcopy(self.state['lan_dag'])
                return super().dispatch(command,args)

        service=StatusService()
        proven={'state':'SDK_CERTIFIED','canonical_membership_verified':True,
                'canonical_index':'5','certificate_height':'12345','applied':'5000',
                'hash':'a'*64,'proposer_index':0,'transaction_count':5000}
        child={**proven,'hash':'b'*64,'canonical_index':'6','proposer_index':1,
               'sdk_admission_verified':True,'parent_hashes':[proven['hash']]}
        service.state['lan_dag']={'protocol_network':{'active':True},'node_ready':True,
            'certificate_height':45166,'certified_transactions':'93984',
            'own_financial_accounts':[{'profile':'Konto','balance_atomic':'1234234234','address':'0x'+'c'*64}],
            'block_graph':{'topology':'SDK_CERTIFIED_DAG_SUMMARY_WINDOW','stale':False,'blocks':[
                proven,child,{**proven,'canonical_membership_verified':False,'applied':'99999'}]}}
        stream,output=self.output()
        viewport=Size(rows=24,columns=80)
        output.get_size=lambda:viewport
        with create_pipe_input() as pipe:
            app=TerminalApp(service,input=pipe,output=output,color='always')
            app.model.view=2
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:bool(app.model.protocol()) and not app.model.busy)
                def rendered():return ''.join(text for _,text in app._fragments())
                self.assertIn('5 000 utförda',rendered())
                self.assertIn('certifikat 45 166',rendered())
                self.assertIn('Betalningar 93 984',rendered())
                self.assertIn('1 234 234 234 atomärt',rendered())
                self.assertNotIn('99 999',rendered())
                await asyncio.sleep(.55)
                renders=app.render_count
                viewport=Size(rows=30,columns=140)
                await self.until(lambda:app.render_count>renders)
                self.assertIn('╮ ╭─ NODMONITOR',rendered())
                self.assertIn('cert 12 345',rendered())
                self.assertIn('●0 #5 → ●1 #6',rendered())
                self.assertIn('BLOCKLOGG',rendered())
                self.assertIn(('class:producer-0','●0'),app._fragments())
                self.assertIn(('class:producer-1','●1'),app._fragments())
                self.assertIn(('class:positive','+5 000'),app._fragments())
                self.assertEqual(app.model.protocol()['certified_transactions'],'93984')
                self.assertTrue('\x1b[0;38;2;' in stream.getvalue(),'expected truecolor terminal output')
                renders=app.render_count
                viewport=Size(rows=17,columns=72)
                await self.until(lambda:app.render_count>renders)
                narrow=rendered()
                self.assertNotIn('╮ ╭─ NODMONITOR',narrow)
                self.assertIn('BETALNINGSBLOCK · LIVE',narrow)
            finally:
                pipe.send_text('q')
                await asyncio.wait_for(task,5)

    async def test_certified_rate_expires_while_the_next_status_is_blocked(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        service=FakeService();started=threading.Event();release=threading.Event();polls=[]
        dispatch=service.dispatch
        service.state['lan_dag']={'protocol_network':{'active':True},'node_ready':True,
            'certificate_height':45166,'certified_transactions':'93984',
            'block_graph':{'topology':'SDK_CERTIFIED_DAG_SUMMARY_WINDOW','stale':False,'blocks':[],
                'metrics':{'bps':0,'tps':0,
                    'rate_basis':'SDK_CERTIFIED_COUNTER_DELTAS_LOCAL_MONOTONIC_OBSERVATION',
                    'valid_until_monotonic':asyncio.get_running_loop().time()+2.5}}}

        def blocked_status(command,args):
            if command!='protocol.status':return dispatch(command,args)
            polls.append(command);started.set();release.wait(8)
            return deepcopy(service.state['lan_dag'])

        service.dispatch=blocked_status
        _,output=self.output(width=120,height=32)
        with create_pipe_input() as pipe:
            app=TerminalApp(service,input=pipe,output=output);app.model.view=2
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:bool(app.model.protocol()) and not app.model.busy)
                self.assertIn('Block/s','\n'.join(app.model.network_monitor(45,16)))
                await self.until(started.is_set)
                renders=app.render_count
                await self.until(lambda:app.render_count>renders and 'Block/s' not in '\n'.join(app.model.network_monitor(45,16)))
                self.assertEqual(polls,['protocol.status'])
                self.assertEqual(app.model.protocol()['certified_transactions'],'93984')
            finally:
                release.set();pipe.send_text('q')
                await asyncio.wait_for(task,5)

    async def test_wallet_updates_with_node_proof_without_changing_selected_asset(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        service=FakeService()
        service.state['lan_dag']=startup_view('VERIFY_HISTORY')
        wallet=deepcopy(service.state['wallet'])
        wallet['positions'].insert(0,{
            'id':'verified-node-asset','symbol':'GG-TEST','network':'DAGoblin Testnet','label':'LocalGovD',
            'quantity':'250055.370199','balance_state':'VERIFIED_READ','balance_current':True,
            'certificate_height':62854,
        })
        dispatch=service.dispatch

        def status(command,args):
            if command=='wallet.status':
                service.calls.append((command,args))
                return deepcopy(wallet)
            return dispatch(command,args)

        service.dispatch=status
        _,output=self.output(width=120,height=32)
        with create_pipe_input() as pipe:
            app=TerminalApp(service,input=pipe,output=output)
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:app.model.selection().get('symbol')=='SOL' and not app.model.busy)
                await self.until(lambda:any(row.get('symbol')=='GG-TEST' for row in app.model.rows()))
                self.assertEqual('SOL',app.model.selection()['symbol'])
                pipe.send_text('\x1b[A')
                await self.until(lambda:app.model.selection().get('symbol')=='GG-TEST')
                rendered='\n'.join(app.model.frame(120,32))
                for expected in ('LocalGovD','250 055.370199','Certifikat 62 854'):
                    self.assertIn(expected,rendered)
                self.assertEqual([('wallet.status',{})],service.calls)
            finally:
                pipe.send_text('q')
                await asyncio.wait_for(task,5)

    async def test_real_native_input_navigation_command_filter_and_quiescent_redraw(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        for width,height in [(40,24),(80,24),(120,40)]:
            with create_pipe_input() as pipe:
                service=FakeService();stream,output=self.output(width,height)
                app=TerminalApp(service,input=pipe,output=output)
                task=asyncio.create_task(app.run_async())
                try:
                    await self.until(lambda:bool(app.model.state) and not app.model.busy)
                    pipe.send_text('2');await self.until(lambda:app.model.view==1)
                    pipe.send_text('/hammare\r');await self.until(lambda:app.model.query=='hammare')
                    self.assertEqual(['hammer'],[r['id'] for r in app.model.rows()])
                    pipe.send_text(':network.start\r')
                    await self.until(lambda:('network.start',{}) in service.calls and not app.model.busy)
                    await asyncio.sleep(.12)
                    renders=app.render_count
                    await asyncio.sleep(.20)
                    self.assertEqual(renders,app.render_count,'an idle terminal must not repaint on a timer')
                    self.assertIn('GG AI DESKTOP',stream.getvalue())
                    self.assertIn('\x1b[',stream.getvalue(),'must be actual VT100 terminal output')
                finally:
                    pipe.send_text('q');await asyncio.wait_for(task,5)
                self.assertEqual(1,service.closed)

    async def test_slow_operation_leaves_navigation_responsive_and_close_waits_for_worker(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        service=FakeService();started=threading.Event();release=threading.Event()
        stop_requested=threading.Event();service.request_stop=stop_requested.set
        original=service.dispatch
        def dispatch(command,args):
            if command=='network.selftest':started.set();release.wait(5)
            return original(command,args)
        service.dispatch=dispatch
        with create_pipe_input() as pipe:
            stream,output=self.output();app=TerminalApp(service,input=pipe,output=output)
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:bool(app.model.state) and not app.model.busy)
                app.submit('network.selftest',{})
                await self.until(started.is_set)
                self.assertFalse(app.submit('network.start',{}))
                pipe.send_text('3');await self.until(lambda:app.model.view==2)
                pipe.send_text('q');await self.until(lambda:app._closing)
                await self.until(stop_requested.is_set)
                await asyncio.sleep(.05)
                self.assertEqual(0,service.closed)
                self.assertFalse(task.done())
            finally:
                release.set()
                await asyncio.wait_for(task,5)
            self.assertEqual(1,service.closed)
            self.assertEqual([('network.selftest',{})],service.calls)

    @unittest.skipUnless(hasattr(signal,'SIGBREAK'),'Windows console break')
    async def test_console_break_requests_owned_work_stop_and_restores_handler(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        service=FakeService()
        requested=threading.Event();service.request_stop=requested.set
        previous=signal.getsignal(signal.SIGBREAK)
        with create_pipe_input() as pipe:
            _,output=self.output()
            app=TerminalApp(service,input=pipe,output=output)
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:app.application.is_running)
                self.assertTrue(callable(signal.getsignal(signal.SIGBREAK)))
                signal.raise_signal(signal.SIGBREAK)
                await asyncio.wait_for(task,5)
            finally:
                if not task.done():
                    pipe.send_text('q')
                    await asyncio.wait_for(task,5)
        self.assertTrue(requested.is_set())
        self.assertEqual(service.closed,1)
        self.assertIs(signal.getsignal(signal.SIGBREAK),previous)

    async def test_secret_and_exact_confirmation_are_native_hidden_prompts_on_ui_loop(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        with create_pipe_input() as pipe:
            service=FakeService();stream,output=self.output()
            app=TerminalApp(service,input=pipe,output=output)
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:bool(app.model.state) and not app.model.busy)
                app.submit('wallet.create',{'label':'fixture'})
                await self.until(lambda:'Fixture password:' in stream.getvalue())
                pipe.send_text('synthetic-only-phrase\r')
                await self.until(lambda:'Godkänn exakt denna' in stream.getvalue())
                pipe.send_text('ja\r')
                await self.until(lambda:not app.model.busy)
                self.assertEqual('CREATED',app.model.result['state'])
                self.assertIn('Create the fixture wallet only',stream.getvalue())
                self.assertNotIn('synthetic-only-phrase',stream.getvalue())
                self.assertNotIn('synthetic-only-phrase',repr(app.model))
            finally:
                pipe.send_text('q');await asyncio.wait_for(task,5)
            self.assertEqual(1,service.closed)

    async def test_wallet_prepare_form_uses_selected_account_and_exact_amount(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        with create_pipe_input() as pipe:
            service=FakeService();stream,output=self.output()
            app=TerminalApp(service,input=pipe,output=output)
            task=asyncio.create_task(app.run_async())
            try:
                await self.until(lambda:bool(app.model.state) and not app.model.busy)
                pipe.send_text('f')
                await self.until(lambda:'Mottagarens offentliga adress:' in stream.getvalue())
                pipe.send_text('fixture-recipient\r')
                await self.until(lambda:'Belopp:' in stream.getvalue())
                pipe.send_text('0.000001\r')
                await self.until(lambda:bool(service.calls) and not app.model.busy)
                self.assertEqual([('wallet.prepare',{'account_id':'watch-1','asset_id':'solana:mainnet/slip44:501',
                    'recipient':'fixture-recipient','amount':'0.000001'})],service.calls)
                self.assertNotIn('Avsändarkontots ID',stream.getvalue())
            finally:
                pipe.send_text('q');await asyncio.wait_for(task,5)
            self.assertEqual(1,service.closed)


async def render_terminal_previews(directory):
    """Replay real VT100 output with GG's installed MiniVt for visual QA.

    Call from an owned TemporaryDirectory/ArtifactBudget and inspect before
    cleanup. Only synthetic PNGs are written; no raw output is retained.
    Normal unit runs never call this explicit development helper.
    """
    from backend.mini_vt import MiniVt,rgb_of,BOLD,DIM,INVERSE,HIDDEN,UNDERLINE,STRIKE
    from PIL import Image,ImageDraw,ImageFont
    import math
    from prompt_toolkit.input.defaults import create_pipe_input
    from prompt_toolkit.output.vt100 import Vt100_Output
    from prompt_toolkit.data_structures import Size
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    font=ImageFont.truetype('C:/Windows/Fonts/consola.ttf',14)
    bold=ImageFont.truetype('C:/Windows/Fonts/consolab.ttf',14)
    symbols=ImageFont.truetype('C:/Windows/Fonts/seguisym.ttf',14)
    paths=[]
    for width,height in ((40,24),(80,30),(120,40)):
      for view in range(3):
        stream=io.StringIO()
        output=Vt100_Output(stream,lambda:Size(rows=height,columns=width),term='xterm-256color',enable_cpr=False,enable_bell=False)
        with create_pipe_input() as pipe:
            app=TerminalApp(FakeService(),input=pipe,output=output)
            task=asyncio.create_task(app.run_async())
            try:
                async with asyncio.timeout(5):
                    while app.model.busy or not app.model.state:await asyncio.sleep(.01)
                rendered=app.render_count
                app._view(view);app.model.notice='VISUELLT TEST · syntetiska data';app.application.invalidate()
                async with asyncio.timeout(5):
                    while app.render_count<=rendered:await asyncio.sleep(.01)
                screen=MiniVt(height,width);screen.feed(stream.getvalue())
                text=screen.display()
                expected=('[WALLET]','[MP]','[NÄTVERK]')[view]
                assert expected in text,(width,height,view,'selected view missing')
                assert 'VISUELLT TEST' in text,(width,height,view,'fixture label missing')
                assert all(len(row)==width for row in screen.buf)
                assert all(sum(cell_width(cell[0]) for cell in row)<=width for row in screen.buf)
                cell_w=9;cell_h=19
                image=Image.new('RGB',(width*cell_w,height*cell_h),'#101110');draw=ImageDraw.Draw(image)
                for y,row in enumerate(screen.buf):
                    for x,(_,fg_code,bg_code,flags) in enumerate(row):
                        bg=rgb_of(fg_code) if flags&INVERSE else rgb_of(bg_code,False)
                        draw.rectangle((x*cell_w,y*cell_h,(x+1)*cell_w-1,(y+1)*cell_h-1),fill=bg)
                for y,row in enumerate(screen.buf):
                    for x,(data,fg_code,bg_code,flags) in enumerate(row):
                        fg,bg=rgb_of(fg_code),rgb_of(bg_code,False)
                        if flags&INVERSE:fg,bg=bg,fg
                        if flags&DIM:fg=tuple((front+back)//2 for front,back in zip(fg,bg))
                        if flags&HIDDEN:fg=bg
                        if any(ord(ch)==0x25b0 or 0x2800<=ord(ch)<=0x28ff for ch in data):
                            # Consolas lacks these meter glyphs. Keep symbol
                            # fallback inside its terminal cell instead of tofu.
                            size=(max(cell_w,math.ceil(symbols.getlength(data))),max(cell_h,symbols.getbbox(data)[3]))
                            tile=Image.new('RGBA',size,(0,0,0,0))
                            ImageDraw.Draw(tile).text((0,0),data,font=symbols,fill=fg)
                            tile=tile.resize((cell_w,cell_h),Image.Resampling.LANCZOS)
                            image.paste(tile,(x*cell_w,y*cell_h),tile)
                        else:draw.text((x*cell_w,y*cell_h),data,font=bold if flags&BOLD else font,fill=fg)
                        if flags&UNDERLINE:draw.line((x*cell_w,(y+1)*cell_h-2,(x+1)*cell_w-1,(y+1)*cell_h-2),fill=fg)
                        if flags&STRIKE:draw.line((x*cell_w,y*cell_h+cell_h//2,(x+1)*cell_w-1,y*cell_h+cell_h//2),fill=fg)
                stem='gg-terminal-'+('wallet','marketplace','network')[view]+'-'+str(width)+'x'+str(height)
                png=directory/(stem+'.png');image.save(png);paths.append(str(png))
            finally:
                pipe.send_text('q');await asyncio.wait_for(task,5)
    return paths


if __name__=='__main__':unittest.main()
