"""Headless packaging probes. No installation, real signing or node start."""
import hashlib
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

SOURCE=Path(__file__).resolve().parent
PROJECT=SOURCE.parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from backend.test_artifact_budget import ArtifactBudget


def load(name):
    spec=importlib.util.spec_from_file_location('gg_terminal_'+name,SOURCE/(name+'.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


release=load('build_release');bootstrap=load('bootstrap')


class ReleaseTests(unittest.TestCase):
    @contextmanager
    def scratch(self):
        with tempfile.TemporaryDirectory(prefix='gg-terminal-release-test-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                yield budget

    def test_platform_archives_have_same_code_and_only_reviewed_sources(self):
        with self.scratch() as budget:
            temporary = budget.path
            by_platform=[]
            for target in ('windows','linux','termux'):
                path=release.build(target,temporary)
                with zipfile.ZipFile(path) as archive:
                    entries={name:archive.read(name) for name in archive.namelist()}
                    manifest=json.loads(entries.pop('GG-TERMINAL/TERMINAL-MANIFEST.json'))
                    self.assertFalse(manifest['remote_publish_performed'])
                    self.assertEqual(manifest['platform'],target)
                    self.assertEqual(manifest['source_repository_declared_by_project'],'https://github.com/GoldGoblins/GG-CLI')
                    self.assertEqual(manifest['upstream_source_repository'],'https://github.com/GoldGoblins/GG')
                    self.assertEqual(entries['GG-TERMINAL/install.py'],entries['GG-TERMINAL/support/gg-cli/install.py'])
                    self.assertEqual(entries['GG-TERMINAL/README.md'],entries['GG-TERMINAL/support/gg-cli/repository-README.md'])
                    self.assertIn('GG-TERMINAL/backend/action_task_continuity.py',entries)
                    redactor=entries['GG-TERMINAL/backend/research_workbench.py']
                    self.assertNotIn(b'research_desk',redactor)
                    self.assertNotIn('GG-TERMINAL/backend/research_desk.py',entries)
                    self.assertIn(b'def _redact(text):',redactor)
                    for wrapper in ('windows.cmd','linux.sh','termux.sh'):
                        self.assertEqual(entries['GG-TERMINAL/install/'+wrapper],entries['GG-TERMINAL/support/gg-cli/install/'+wrapper])
                    for name,raw in entries.items():
                        self.assertNotIn('..',Path(name).parts)
                        self.assertFalse(any(token in name for token in ('.runtime/','.venv','wallet-vault/','sqlite3','.ggwallet','PySide6/')))
                        recorded=manifest['files'][name.removeprefix('GG-TERMINAL/')]
                        self.assertEqual(recorded['sha256'],hashlib.sha256(raw).hexdigest())
                by_platform.append(entries)
                budget.check_budget()
            self.assertEqual(by_platform[0],by_platform[1]);self.assertEqual(by_platform[1],by_platform[2])
            with self.assertRaises(FileExistsError):release.build('windows',temporary)

    def test_source_capabilities_do_not_enable_public_network_or_claim_runtime_acceptance(self):
        with self.scratch() as budget:
            path=release.build('windows',budget.path)
            with zipfile.ZipFile(path) as archive:
                manifest=json.loads(archive.read('GG-TERMINAL/TERMINAL-MANIFEST.json'))
                self.assertEqual(manifest['schema'],'gg.terminal.release.v1')
                capabilities=manifest['source_capabilities'];protocol=capabilities['private_native_protocol_v7']
                self.assertTrue(capabilities['nonfinancial_dag_lab']['separate_from_private_native_protocol_v7'])
                self.assertFalse(capabilities['nonfinancial_dag_lab']['economic_finality_claimed'])
                self.assertTrue(protocol['implemented']);self.assertTrue(protocol['native_certified_payments_and_receipts'])
                self.assertEqual(protocol['commands_namespace'],'protocol.*')
                self.assertEqual(protocol['activation'],'EXPLICIT_OPT_IN_PRIVATE_TESTNET')
                self.assertFalse(protocol['desktop_required']);self.assertEqual(protocol['node_roles'],['VALIDATOR','REPLICA','LIGHT'])
                self.assertFalse(protocol['light_has_consensus_vote']);self.assertFalse(protocol['light_replays_full_global_history'])
                self.assertTrue(protocol['optional_finite_light_worker'])
                self.assertIn('GG-TERMINAL/backend/gg_protocol_runtime.py',archive.namelist())
                self.assertIn('GG-TERMINAL/backend/gg_protocol_light.py',archive.namelist())
                self.assertEqual(capabilities['acceptance']['exact_archive_runtime'],'SEPARATE_SOURCE_BOUND_RECEIPT_REQUIRED')
                for name in ('physical_device_acceptance','target_capacity_acceptance','public_activation_granted','whole_testnet_goal_complete'):
                    self.assertFalse(capabilities['acceptance'][name])
                public=manifest['public_network_readiness']
                for name in ('testnet','mainnet','mainnet_enabled','financial_transactions_enabled',
                        'financial_mining_or_pool_rewards','high_throughput_target_verified','physical_three_device_lan_verified'):
                    self.assertFalse(public[name])
            budget.check_budget()

    def test_packaged_payment_reference_verifies_public_vectors_without_backend(self):
        with self.scratch() as budget:
            archive_path=release.build('windows',budget.path/'out')
            examples=budget.path/'independent-examples';examples.mkdir()
            with zipfile.ZipFile(archive_path) as archive:
                self.assertEqual(release.EXAMPLE_FILES,
                                 ('native_payment.py','README.md','native_payment_vectors.json'))
                for name in release.EXAMPLE_FILES:
                    member='GG-TERMINAL/support/gg-cli/examples/'+name
                    raw=archive.read(member)
                    self.assertEqual(raw,(SOURCE/'examples'/name).read_bytes())
                    (examples/name).write_bytes(raw)
                manifest=json.loads(archive.read('GG-TERMINAL/TERMINAL-MANIFEST.json'))
                self.assertFalse(manifest['public_network_readiness']['financial_transactions_enabled'])
                self.assertFalse(manifest['source_capabilities']['acceptance']['public_activation_granted'])
            code="""import builtins,importlib.util,json,pathlib,socket,subprocess,sys
original=builtins.__import__
def guarded(name,*args,**kwargs):
 if name.split('.')[0]=='backend':raise AssertionError('EXAMPLE_BACKEND_IMPORT_FORBIDDEN')
 return original(name,*args,**kwargs)
def refused(*args,**kwargs):raise AssertionError('EXAMPLE_NETWORK_OR_PROCESS_FORBIDDEN')
builtins.__import__=guarded
socket.create_connection=refused
socket.socket=refused
subprocess.Popen=refused
root=pathlib.Path(sys.argv[1])
spec=importlib.util.spec_from_file_location('independent_payment',root/'native_payment.py')
reference=importlib.util.module_from_spec(spec);spec.loader.exec_module(reference)
fixtures=json.loads((root/'native_payment_vectors.json').read_text(encoding='utf-8'))
assert fixtures['test_only'] and not fixtures['valid_protocol_genesis'] and not fixtures['certified_execution']
for row in fixtures['vectors']:
 payment=row['payment']
 reference.verify_payment(payment,chain_id=fixtures['codec_genesis']['chain_id'],genesis_hash=fixtures['genesis_hash'])
 assert reference.signing_bytes(payment['body'])==row['signing_ascii'].encode('ascii')
 assert reference.envelope_bytes(payment)==row['envelope_ascii'].encode('ascii')
 assert reference.document_bytes(payment)==row['document_ascii'].encode('ascii')
 assert reference.transaction_id(payment)==row['transaction_id']
print(json.dumps({'verified_vectors':len(fixtures['vectors']),'backend_used':False,'network_used':False}))
"""
            env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
            untouched={name:budget.path/('unused-'+name.lower()) for name in
                       ('GG_DATA_HOME','XDG_DATA_HOME','XDG_STATE_HOME','XDG_CACHE_HOME',
                        'GG_DESKTOP_STATE_ROOT','GG_DESKTOP_DATA_ROOT','GG_CONSENSUS_TOOLS')}
            env.update({name:str(path) for name,path in untouched.items()})
            result=subprocess.run([sys.executable,'-X','utf8','-B','-c',code,str(examples)],
                                  cwd=examples,env=env,capture_output=True,text=True,encoding='utf-8',timeout=10)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual(json.loads(result.stdout),
                             dict(verified_vectors=2,backend_used=False,network_used=False))
            for path in untouched.values():self.assertFalse(path.exists(),str(path))
            budget.check_budget()

    def test_extracted_package_actual_status_without_qt_pillow_or_solders_imports(self):
        with self.scratch() as budget:
            root=budget.path
            path=release.build('windows',root/'out')
            with zipfile.ZipFile(path) as archive:archive.extractall(root/'extracted')
            launcher=root/'extracted/GG-TERMINAL/gg-cli.py'
            code="""import builtins,runpy,sys
original=builtins.__import__
def guarded(name,*args,**kwargs):
 if name.split('.')[0] in {'PySide6','PyQt5','PyQt6','PIL','solders'}:raise AssertionError('HEADLESS_IMPORT_FORBIDDEN')
 return original(name,*args,**kwargs)
builtins.__import__=guarded
sys.argv=[sys.argv[1],'--once','--json']
runpy.run_path(sys.argv[0],run_name='__main__')
"""
            env=os.environ.copy();env['GG_TERMINAL_STATE_ROOT']=str(root/'private-state');env['GG_TERMINAL_DATA_ROOT']=str(root/'private-data')
            env['GG_DESKTOP_STATE_ROOT']=str(root/'desktop-must-stay-untouched')
            env['XDG_DATA_HOME']=str(root/'private-data-home')
            result=subprocess.run([sys.executable,'-X','utf8','-B','-c',code,str(launcher)],cwd=root,env=env,capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            body=json.loads(result.stdout);self.assertEqual(body['schema'],'gg.terminal.status.v1')
            self.assertEqual(body['consensus']['state'],'STOPPED')
            self.assertEqual(body['wallet']['accounts'],[])
            self.assertFalse((root/'desktop-must-stay-untouched').exists())
            self.assertTrue((root/'private-state').is_dir())
            for platform in ('windows','linux','termux'):
                checked=subprocess.run([sys.executable,'-X','utf8','-B',str(launcher.parent/'install.py'),
                    '--platform',platform,'--check'],cwd=root,env=env,capture_output=True,text=True,encoding='utf-8',timeout=10)
                self.assertEqual(checked.returncode,0,checked.stdout+checked.stderr)
                plan=json.loads(checked.stdout)
                self.assertEqual(plan['platform'],platform)
                self.assertFalse(plan['network_requested'])
                self.assertFalse(plan['node_start'])
            for command in ('network.readiness','lan.status','protocol.status','protocol.device_measure',
                            'protocol.scan_overview'):
                probe=code.replace("sys.argv=[sys.argv[1],'--once','--json']",
                                   "sys.argv=[sys.argv[1],'--json','--command',"+repr(command)+"]")
                check=subprocess.run([sys.executable,'-X','utf8','-B','-c',probe,str(launcher)],
                    cwd=root,env=env,capture_output=True,text=True,encoding='utf-8',timeout=20)
                self.assertEqual(check.returncode,0,check.stdout+check.stderr)
                status=json.loads(check.stdout)
                if command=='lan.status':
                    self.assertEqual(status['state'],'STOPPED')
                    self.assertFalse(status['lan_setup']['active'])
                elif command=='protocol.status':
                    self.assertEqual(status['state'],'STOPPED')
                    self.assertFalse(status['node_ready'])
                    self.assertFalse(status['consensus_signing'])
                    self.assertFalse(status['protocol_network']['active'])
                    self.assertEqual(status['own_financial_accounts'],[])
                elif command=='protocol.device_measure':
                    self.assertEqual(status['scope'],'OFFLINE_DEVICE_SAMPLE')
                    self.assertGreater(status['cpu_checks_per_second'],0)
                    self.assertIs(type(status['gpu_compute_supported']),bool)
                    self.assertIsNone(status['peer_throughput_bytes_per_second'])
                elif command=='protocol.scan_overview':
                    self.assertEqual(status['state'],'UNAVAILABLE')
                else:
                    self.assertEqual([row['profile'] for row in status['profiles']],['TESTNET','MAINNET'])
                    self.assertFalse(any(row['mainnet_enabled'] or row['deployment_ready'] for row in status['profiles']))
                budget.check_budget()
            # The distributed capacity tool must run without the desktop or
            # repository checkout, using only public numeric parameters.
            planner=launcher.parent/'support/dagoblin/analyze.py'
            request={'operation':'link_bytes_per_second','parameters':{'value':1,'unit':'GiB/s'}}
            calculation=subprocess.run([sys.executable,'-X','utf8','-B',str(planner),'--input','-'],
                input=json.dumps(request),cwd=root,env=env,capture_output=True,text=True,
                encoding='utf-8',timeout=10)
            self.assertEqual(calculation.returncode,0,calculation.stdout+calculation.stderr)
            self.assertEqual(json.loads(calculation.stdout),'1073741824')

    def test_extracted_check_reports_missing_core_without_initializing_user_state(self):
        with self.scratch() as budget:
            root=budget.path
            path=release.build('windows',root/'out')
            with zipfile.ZipFile(path) as archive:archive.extractall(root/'extracted')
            launcher=root/'extracted/GG-TERMINAL/gg-cli.py'
            code="""import builtins,runpy,sys,subprocess,socket,asyncio
original=builtins.__import__
def guarded(name,*args,**kwargs):
 if name.split('.')[0] in {'PySide6','PyQt5','PyQt6','PIL','solders'}:raise AssertionError('HEADLESS_IMPORT_FORBIDDEN')
 return original(name,*args,**kwargs)
def refused(*args,**kwargs):raise AssertionError('READINESS_EFFECT_FORBIDDEN')
builtins.__import__=guarded
subprocess.Popen=refused
socket.create_connection=refused
sys.argv=[sys.argv[1],'--check','--json']
runpy.run_path(sys.argv[0],run_name='__main__')
"""
            env=os.environ.copy()
            isolated={
                'GG_TERMINAL_STATE_ROOT':root/'terminal-state',
                'GG_TERMINAL_DATA_ROOT':root/'terminal-data',
                'GG_DESKTOP_STATE_ROOT':root/'desktop-state',
                'GG_DESKTOP_DATA_ROOT':root/'desktop-data',
                'GG_DATA_HOME':root/'user-data',
                'GG_CONSENSUS_TOOLS':root/'missing-native-tools',
                'XDG_DATA_HOME':root/'shared-data',
                'XDG_STATE_HOME':root/'shared-state',
            }
            env.update({name:str(path) for name,path in isolated.items()})
            checked=subprocess.run([sys.executable,'-X','utf8','-B','-c',code,str(launcher)],
                cwd=root,env=env,capture_output=True,text=True,encoding='utf-8',timeout=20)
            self.assertEqual(checked.returncode,2,checked.stdout+checked.stderr)
            result=json.loads(checked.stdout)
            self.assertEqual(result['schema'],'gg.cli.readiness.v1')
            self.assertFalse(result['ready'])
            self.assertFalse(result['native_ready'])
            self.assertTrue(result['python_ready'])
            self.assertTrue(result['dependencies_ready'])
            self.assertEqual(result['effects'],dict(network_requested=False,node_start=False,profiles_opened=False))
            for path in isolated.values():
                self.assertFalse(path.exists(),str(path))
            budget.check_budget()

    def test_bootstrap_explicit_pins_no_resolver_or_global_install(self):
        with self.scratch() as budget:
            target=budget.path/'venv';target.mkdir();(target/'pyvenv.cfg').write_text('fixture')
            executable=target/('Scripts/python.exe' if os.name=='nt' else 'bin/python');executable.parent.mkdir();executable.touch()
            with patch.object(bootstrap.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as run:
                self.assertEqual(bootstrap.install(target,True),executable)
            command=run.call_args.args[0]
            self.assertIn('--isolated',command);self.assertIn('--require-virtualenv',command);self.assertIn('--no-deps',command)
            self.assertIn('https://pypi.org/simple',command)
            self.assertEqual(command.count('-r'),2)
            self.assertNotIn('--user',command)
            self.assertNotIn('solders',(SOURCE/'requirements.txt').read_text())
            self.assertIn('solders==0.29.0',(SOURCE/'requirements-wallet.txt').read_text())


if __name__=='__main__':unittest.main()
