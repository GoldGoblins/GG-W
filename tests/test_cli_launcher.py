"""Portable launcher regressions without application state or node startup."""
from __future__ import annotations

import importlib.util
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget

ROOT = Path(__file__).resolve().parents[1]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CliLauncherTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='gg-cli-launcher-')
        self.addCleanup(temporary.cleanup)
        self.budget = ArtifactBudget(Path(temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.launcher = load(ROOT/'gg-cli.py', 'gg_launcher_regression')
        self.bootstrap = load(ROOT/'support/gg-cli/bootstrap.py', 'gg_bootstrap_regression')

    def test_launcher_and_bootstrap_empty_or_relative_homes_use_absolute_user_default(self):
        user = self.budget.path/'user'
        for platform, variable, suffix, parent in (
            ('nt','LOCALAPPDATA','GoldGoblins/gg-terminal','AppData/Local'),
            ('posix','XDG_DATA_HOME','goldgoblins/gg-terminal','.local/share'),
        ):
            for value in (None, '', 'relative-state'):
                with self.subTest(platform=platform, value=value):
                    environ = {} if value is None else {variable:value}
                    proxy = SimpleNamespace(name=platform,environ=environ)
                    with patch.object(Path,'home',return_value=user), \
                         patch.object(self.launcher,'os',proxy), patch.object(self.bootstrap,'os',proxy):
                        home = self.launcher.terminal_home()
                        self.assertEqual(home, user/parent/suffix)
                        self.assertTrue(home.is_absolute())
                        self.assertEqual(home, self.bootstrap.default_home())

    def test_absolute_custom_data_home_matches_installer_and_does_not_create_it(self):
        base = self.budget.path/'custom data'
        for platform, variable, suffix in (
            ('nt','LOCALAPPDATA','GoldGoblins/gg-terminal'),
            ('posix','XDG_DATA_HOME','goldgoblins/gg-terminal'),
        ):
            proxy = SimpleNamespace(name=platform,environ={variable:str(base)})
            with patch.object(self.launcher,'os',proxy), patch.object(self.bootstrap,'os',proxy):
                self.assertEqual(self.launcher.terminal_home(), base/suffix)
                self.assertEqual(self.bootstrap.default_home(), base/suffix)
        self.assertFalse(base.exists())

    def test_empty_terminal_overrides_cannot_replace_absolute_defaults_with_cwd(self):
        home = self.budget.path/'terminal'
        with patch.dict(os.environ,{'GG_TERMINAL_STATE_ROOT':'','GG_TERMINAL_DATA_ROOT':''}), \
             patch.object(self.launcher,'terminal_home',return_value=home), \
             patch.object(self.launcher.importlib.util,'find_spec',return_value=object()), \
             patch('backend.platform_support.configure_stdio') as configured, \
             patch('backend.terminal_cli.main',return_value=0) as terminal:
            self.assertEqual(self.launcher.main(),0)
            self.assertEqual(Path(os.environ['GG_DESKTOP_STATE_ROOT']),home/'state')
            self.assertEqual(Path(os.environ['GG_DESKTOP_DATA_ROOT']),home/'data')
            configured.assert_called_once()
            terminal.assert_called_once()
        self.assertFalse(home.exists())

    def test_manual_checkout_venv_is_probed_when_current_crypto_provider_is_missing(self):
        project = self.budget.path/'checkout'
        candidate = project/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        candidate.parent.mkdir(parents=True)
        candidate.write_bytes(b'Owned unexecuted candidate fixture')
        home = self.budget.path/'terminal'
        with patch.dict(os.environ,{}), patch.object(self.launcher,'ROOT',project), \
             patch.object(self.launcher,'terminal_home',return_value=home), \
             patch.object(self.launcher.importlib.util,'find_spec',side_effect=lambda name:None if name=='nacl' else object()), \
             patch.object(self.launcher.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as probe, \
             patch.object(self.launcher.subprocess,'call',return_value=7) as start:
            self.assertEqual(self.launcher.main(),7)
            self.assertEqual(Path(probe.call_args.args[0][0]),candidate)
            self.assertEqual(Path(start.call_args.args[0][0]),candidate)
        self.assertFalse(home.exists())

    def help_environment(self):
        environ = os.environ.copy()
        environ.update(PYTHONIOENCODING='ascii', PYTHONDONTWRITEBYTECODE='1',
            GG_TERMINAL_STATE_ROOT=str(self.budget.path/'state'),
            GG_TERMINAL_DATA_ROOT=str(self.budget.path/'data'))
        return environ

    def test_actual_backend_profile_roots_ignore_invalid_xdg_before_import_and_keep_absolute_overrides(self):
        script = '''
import importlib.util,json,os,sys,types
from pathlib import Path
project=Path(sys.argv[1]);sys.path.insert(0,str(project))
spec=importlib.util.spec_from_file_location('launcher_path_probe',project/'gg-cli.py')
launcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(launcher)
def probe():
    from backend import application_paths as paths
    from backend.gg_node_store import ROOT as node_root
    from backend.gg_consensus_profile import ROOT as validator_root
    from backend.gg_financial_account import ROOT as account_root
    roots=[paths.DATA_HOME,paths.STATE_HOME,paths.CACHE_HOME,paths.STATE_ROOT,paths.DATA_ROOT,
           node_root,validator_root,account_root]
    print(json.dumps({'roots':[str(p) for p in roots],
        'all_absolute':all(p.is_absolute() for p in roots),
        'any_under_cwd':any(p.is_relative_to(Path.cwd()) for p in roots),
        'xdg':{n:os.environ.get(n) for n in ('XDG_DATA_HOME','XDG_STATE_HOME','XDG_CACHE_HOME')}}))
    return 0
terminal=types.ModuleType('backend.terminal_cli');terminal.main=probe
sys.modules['backend.terminal_cli']=terminal
raise SystemExit(launcher.main())
'''
        cwd = self.budget.path/'profile root probe cwd'
        cwd.mkdir()
        variables = ('XDG_DATA_HOME','XDG_STATE_HOME','XDG_CACHE_HOME')
        for kind in ('empty','relative','absolute'):
            with self.subTest(kind=kind):
                environ = os.environ.copy()
                for name in ('GG_TERMINAL_STATE_ROOT','GG_TERMINAL_DATA_ROOT',
                             'GG_DESKTOP_STATE_ROOT','GG_DESKTOP_DATA_ROOT'):
                    environ.pop(name,None)
                custom = self.budget.path/'custom absolute roots'
                values = {name:('' if kind=='empty' else 'relative-roots/'+name if kind=='relative'
                                else str(custom/name)) for name in variables}
                environ.update(values)
                if os.name=='nt' and kind!='absolute':
                    environ.update(LOCALAPPDATA='relative-native-data',GG_DATA_HOME='',GG_USER_HOME='relative-native-home')
                result = subprocess.run([sys.executable,'-X','utf8','-B','-c',script,str(ROOT)],
                    cwd=cwd,env=environ,capture_output=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr.decode('utf-8','replace'))
                body = json.loads(result.stdout)
                self.assertTrue(body['all_absolute'])
                self.assertFalse(body['any_under_cwd'])
                if kind=='absolute':
                    self.assertEqual(body['xdg'],values)
                    self.assertEqual(Path(body['roots'][0]),custom/'XDG_DATA_HOME')
                    for root in body['roots'][5:]:
                        self.assertTrue(Path(root).is_relative_to(custom/'XDG_DATA_HOME'))
                else:
                    self.assertEqual(body['xdg'],{name:None for name in variables})
                self.assertEqual(list(cwd.iterdir()),[])
                self.assertFalse(custom.exists())

    def test_check_reaches_stdlib_doctor_when_no_complete_environment_exists(self):
        with patch.dict(os.environ,{}), \
             patch.object(self.launcher,'ROOT',self.budget.path/'missing-checkout'), \
             patch.object(self.launcher,'terminal_home',return_value=self.budget.path/'missing-home'), \
             patch.object(self.launcher.sys,'argv',['gg-cli.py','--check']), \
             patch.object(self.launcher.importlib.util,'find_spec',side_effect=lambda name:None if name=='nacl' else object()), \
             patch('backend.terminal_cli.main',return_value=1) as doctor, redirect_stderr(io.StringIO()) as error:
            self.assertEqual(self.launcher.main(),1)
        doctor.assert_called_once()
        self.assertEqual(error.getvalue(),'')

    @unittest.skipUnless(os.name=='nt','Windows stdio and batch wrapper regression')
    def test_help_under_ascii_parent_encoding_prints_utf8_without_creating_state(self):
        result = subprocess.run([sys.executable,'-B',str(ROOT/'gg-cli.py'),'--help'],
            cwd=self.budget.path,env=self.help_environment(),capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr.decode('utf-8','replace'))
        self.assertIn('Nätverk',result.stdout.decode('utf-8'))
        self.assertNotIn(b'UnicodeEncodeError',result.stderr)
        self.assertFalse((self.budget.path/'state').exists())
        self.assertFalse((self.budget.path/'data').exists())

    @unittest.skipUnless(os.name=='nt','Native Windows batch wrapper regression')
    def test_windows_wrapper_uses_source_interpreter_from_unrelated_cwd_with_spaces(self):
        cwd = self.budget.path/'another directory with spaces'
        cwd.mkdir()
        command = '"'+os.environ.get('COMSPEC','cmd.exe')+'" /d /s /c ""'+str(ROOT/'gg-cli.cmd')+'" --help"'
        result = subprocess.run(command,cwd=cwd,env=self.help_environment(),
            capture_output=True,timeout=20,shell=False)
        self.assertEqual(result.returncode,0,result.stderr.decode('utf-8','replace'))
        self.assertIn('Nätverk',result.stdout.decode('utf-8'))
        self.assertEqual(list(cwd.iterdir()),[])
        self.assertFalse((self.budget.path/'state').exists())
        self.assertFalse((self.budget.path/'data').exists())


if __name__=='__main__':
    unittest.main()
