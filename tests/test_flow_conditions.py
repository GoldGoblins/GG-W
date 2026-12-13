"""Native recovery regressions; owned data, no model/network or main UI."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from backend.test_artifact_budget import ArtifactBudget
import os
import tempfile
from pathlib import Path
ROOT=Path(os.environ.get("GG_TEST_APP_ROOT",next(p for p in Path(__file__).resolve().parents if (p/"backend").is_dir())))
SOURCE=Path(os.environ.get("GG_TEST_SOURCE_ROOT",ROOT))
stage=SOURCE
FACTS={}
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
os.environ.setdefault("QT_QUICK_BACKEND","software")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE","Basic")
os.environ["QML_DISABLE_DISK_CACHE"]="1"
from backend.test_artifact_budget import ArtifactBudget
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
import backend
backend.__path__ = [str(stage / 'backend'), str(ROOT / 'backend')]
from backend.flow_tui import FlowService, default_config
from backend.flow_providers import CodexProvider, ProviderRegistry
from backend.flow_conditions import NativeConditions, public_view
from backend import flow_operator as operator
from backend.flow_read_recovery import ReadRecovery, NativeReadFrame
from backend.platform_support import host_environment
class FlowConditionsTests(unittest.TestCase):
    serial = 0

    def setUp(self):
        self._case_budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self._case_budget.__enter__()
        self.addCleanup(self._case_budget.__exit__, None, None, None)
        type(self).serial += 1
        self.root = self._case_budget.path / ('case-%03d' % self.serial)
        self.root.mkdir()
        self.workspace = self.root / 'workspace'
        self.workspace.mkdir()
        self.home = self.root / 'home'
        self.home.mkdir()
        (self.home / 'config.toml').write_text('model="fixture-model"\nmodel_reasoning_effort="low"\n')
        self.binary = self.root / 'fixture.exe'
        self.binary.write_bytes(b'owned-no-executable-fixture')
        self.launched = []
        self.provider = CodexProvider(binary=self.binary, codex_home=self.home, workspace_root=self.workspace, runner=self.runner)
        self.provider._authorized = lambda job: True
        self.provider._preflight = lambda **kwargs: ''
        self.providers = ProviderRegistry({'codex': self.provider})
        self.path = self.root / 'flow.sqlite'
        self.service = FlowService(self.path, providers=self.providers, authorization=lambda _: False)
        self.service.runtime.authorize = lambda _: True
        self.addCleanup(lambda: self.service.close())
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)

    def runner(self, argv, **kwargs):
        self.launched.append(list(argv))
        request = json.loads(Path(kwargs['stdin_path']).read_text(encoding='utf-8'))
        self.assertEqual(request['role'], 'worker')
        output = dict(summary='Ordinary native adapter fixture.', findings=[], artifacts=[], verdict='COMPLETE')
        events = [dict(type='item.completed', item=dict(type='agent_message', text=json.dumps(output))), dict(type='turn.completed', usage=dict(input_tokens=0, output_tokens=0))]
        return (0, '\n'.join((json.dumps(row) for row in events)).encode(), b'', 'NONE')

    def new_run(self):
        config = default_config()
        config.update(workspace=str(self.workspace), pipeline=False, max_calls=7, max_inflight=2, timeout_s=19, retries=2)
        run = self.service.store.create_run('Saved ordinary read-only task.', config, {'binding': {'private': 'NEVER_COPY_PRIVATE_BINDING'}, 'operator_client': 'old-client'})
        job = self.service.store.add_jobs(run, [dict(key='ordinary', prompt='Read approved source only.', stage='collection')])[0]
        self.service._selected = run
        return (run, job)

    def executed(self, pending=False):
        run, identifier = self.new_run()
        if pending:
            self.service.store.add_jobs(run, [dict(key='pending', prompt='Remains unexecuted.', depends_on=['ordinary'])])
        self.service.store.control(run, 'resume')
        job = self.service.store.claim(run, 'owned-native-fixture', 1, lease_s=30)[0]
        current = self.service.store.run(run)
        result = self.pool.submit(self.service.runtime._execute, job, current).result(timeout=5)
        self.assertTrue(result.get('ok'), result)
        self.service.runtime._settle(job, current, result)
        return (run, identifier, job, current)

    def test_actual_ordinary_native_launch_receipt_survives_close_reopen(self):
        run, identifier, job, current = self.executed()
        view = self.service.detail(identifier)['conditions']
        self.assertEqual(len(self.launched), 1)
        saved = view['historical_execution']
        self.assertEqual(saved['attempt'], 1)
        self.assertEqual(saved['stage'], 'collection')
        self.assertTrue(view['matches_current_attempt'])
        self.assertEqual(saved['policy']['source_writes'], 'SANDBOX_DENY_CONFIGURED')
        self.assertEqual(saved['policy']['tool_network'], 'SANDBOX_DENY_CONFIGURED')
        self.assertEqual(saved['policy']['read_scope'], 'WORKSPACE_AND_TRUSTED_RUNTIME')
        self.assertEqual(saved['policy']['source_program_execution'], 'PROHIBITED_BY_INSTRUCTIONS_ONLY')
        self.assertEqual(saved['policy']['unified_exec_disabled'], 'NOT_PROVEN')
        self.assertEqual(saved['limits']['timeout_s'], 19)
        self.assertEqual(saved['limits']['retries'], 2)
        self.assertEqual(saved['protocol']['operator_schema'], operator.SCHEMA)
        self.assertFalse(saved['protocol']['mcp_tasks_supported'])
        self.assertEqual(saved['protocol']['tasks_sdk'], 'NOT_USED')
        self.assertEqual(saved['protocol']['tasks_source_reference_version'], 'UNKNOWN')
        self.assertEqual(saved['authority'], 'NONE')
        self.assertEqual(view['current_approval'], 'NOT_REVALIDATED')
        serialized = json.dumps(view)
        for private in ('NEVER_COPY_PRIVATE_BINDING', str(self.home), 'endpoint', 'GG_FLOW_CLIENT', 'lease', 'owner'):
            self.assertNotIn(private, serialized)
        self.service.close()
        self.service = FlowService(self.path, providers=self.providers, authorization=lambda _: False)
        reopened = self.service.detail(identifier)['conditions']
        self.assertEqual(view, reopened)
        self.assertEqual(len(self.launched), 1)

    def test_legacy_and_cache_result_do_not_invent_native_policy(self):
        run, identifier = self.new_run()
        view = self.service.detail(identifier)['conditions']
        self.assertEqual(view['historical_status'], 'UNKNOWN')
        self.assertIsNone(view['historical_execution'])
        self.service.store.control(run, 'resume')
        job = self.service.store.claim(run, 'owned-data', 1, lease_s=30)[0]
        self.service.store.complete(identifier, job['lease'], dict(ok=True, output={'text': 'retained data'}, flow_origin=dict(kind='SOURCE_CACHE_REUSED', new_execution=False)))
        view = self.service.detail(identifier)['conditions']
        self.assertEqual(view['historical_status'], 'UNKNOWN')
        self.assertTrue(view['cache_reuse_without_new_launch'])
        self.assertFalse(view['matches_current_attempt'])
        self.assertFalse(self.launched)

    def test_native_receipt_fence_rollback_and_immutability(self):
        run, identifier = self.new_run()
        self.service.store.control(run, 'resume')
        job = self.service.store.claim(run, 'owner', 1, lease_s=30)[0]
        current = self.service.store.run(run)
        receipt = NativeConditions(self.service.store, job, current)
        scratch = self.root / 'not-launched'
        scratch.mkdir()
        policy = self.provider._policy(scratch, self.workspace)

        def capture():
            return receipt.capture(self.provider, policy, workspace=self.workspace, model='fixture-model', reasoning='low', instructions='Owned fixture instructions.')

        def rollback():
            self.assertTrue(capture())
            raise RuntimeError('OWNED_ROLLBACK')
        with self.assertRaisesRegex(RuntimeError, 'OWNED_ROLLBACK'):
            self.service.store._tx(rollback)
        self.assertEqual(public_view(self.service.store, self.service.store.job(identifier))['historical_status'], 'UNKNOWN')
        self.assertTrue(capture())
        saved = public_view(self.service.store, self.service.store.job(identifier))['historical_execution']
        self.assertFalse(capture())
        self.assertEqual(public_view(self.service.store, self.service.store.job(identifier))['historical_execution'], saved)
        self.service.store.fail(identifier, job['lease'], 'OWNED_RETRY', retryable=True)
        next_job = self.service.store.claim(run, 'new-owner', 1, lease_s=30)[0]
        self.assertFalse(capture())
        view = public_view(self.service.store, self.service.store.job(identifier))
        self.assertFalse(view['matches_current_attempt'])
        self.assertEqual(view['observed_attempt'], 1)
        self.assertEqual(view['current_attempt'], 2)
        self.service.store.control(run, 'cancel')
        next_receipt = NativeConditions(self.service.store, next_job, self.service.store.run(run))
        self.assertFalse(next_receipt.capture(self.provider, policy, workspace=self.workspace, model='fixture-model', reasoning='low', instructions='Owned fixture instructions.'))
        self.assertFalse(self.launched)

    def test_policy_summary_uses_actual_launch_policy_and_rejects_stored_extra_fields(self):
        original = self.provider._policy

        def changed(scratch, workspace):
            args = original(scratch, workspace)
            return [value.replace('"enabled"=false', '"enabled"=true') for value in args]
        with patch.object(self.provider, '_policy', changed):
            run, identifier, job, current = self.executed()
        saved = self.service.detail(identifier)['conditions']['historical_execution']
        self.assertEqual(saved['policy']['tool_network'], 'UNKNOWN')
        saved['private_extra'] = 'NEVER_EXPORT'
        self.service.store.db.execute('UPDATE flow_condition_snapshots SET body=?', (json.dumps(saved),))
        public = self.service.detail(identifier)['conditions']
        self.assertEqual(public['historical_status'], 'UNKNOWN')
        self.assertNotIn('NEVER_EXPORT', json.dumps(public))
        self.service.store.db.execute('UPDATE flow_condition_snapshots SET body=?', (b'owned malformed blob',))
        self.assertEqual(self.service.detail(identifier)['conditions']['historical_status'], 'UNKNOWN')

    def test_real_cli_detail_and_recovered_detail_share_safe_saved_projection(self):
        run, identifier, job, current = self.executed()
        server = operator.FlowOperatorServer(self.root / 'endpoint')
        self.addCleanup(server.close)
        self.service.store.bind_scope(run, {'operator_client': server.client_id})
        recovery = ReadRecovery(self.service.store, lambda: NativeReadFrame('owned-session', 'owned-request', '@current', 'owned-workspace'))
        recovery.capture_from_native_selection(run, server.client_id)
        expected = self.service.detail(identifier)['conditions']

        def handler(action, payload, unused):
            if action == 'recover':
                payload = dict(payload)
                view = payload.pop('view', 'snapshot')
                return recovery.read(view, payload, client_id=server.client_id, public_reader=self.service.assistant_read_view)
            return self.service.assistant_command(action, payload, None, client_id=server.client_id)
        env = host_environment(dict(os.environ))
        env.update(server.endpoint_environment())
        env['GG_DESKTOP_STATE_ROOT'] = str(self.root / 'empty-cli-state')
        code = 'import sys,runpy;sys.path[:0]=' + repr([str(stage), str(ROOT)]) + ';import backend.flow_operator as op;op.runtime_authorize_effect=lambda effect:None;runpy.run_path(' + repr(str(ROOT / 'gg-flow')) + ',run_name="__main__")'

        def cli(*args):
            process = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', '-c', code, '--timeout', '4', *args], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + 7
                while time.monotonic() < deadline:
                    server.drain(handler)
                    try:
                        out, err = process.communicate(timeout=0.02)
                        break
                    except subprocess.TimeoutExpired:
                        pass
                else:
                    self.fail('OWNED_CLI_DEADLINE')
                self.assertEqual(process.returncode, 0, err.decode('utf-8', 'replace')[-1000:])
                return json.loads(out)
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
        self.assertEqual(cli('detail', run, identifier)['conditions'], expected)
        recovered = cli('recover', run, '--view', 'detail', '--job-id', identifier)
        self.assertEqual(recovered['data']['conditions'], expected)
        self.assertEqual(recovered['execution_authority'], 'NONE')
        self.assertFalse(recovered['control_recovered'])

    def test_real_qml_detail_displays_historical_limits_boundaries_and_protocol_truth(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
        os.environ['QML_DISABLE_DISK_CACHE'] = '1'
        from PySide6.QtCore import QObject, Slot, QUrl
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlEngine, QQmlComponent
        app = QGuiApplication.instance() or QGuiApplication([])
        run, identifier, job, current = self.executed(pending=True)
        self.service.store.control(run, 'pause')
        self.service.store.rebudget(run, {'timeout_s': 23})
        detail = self.service.detail(identifier)
        self.assertEqual(detail['conditions']['historical_execution']['limits']['timeout_s'], 19)
        self.assertEqual(detail['conditions']['saved_run_conditions']['limits']['timeout_s'], 23)

        class Host(QObject):

            @Slot(str, result=str)
            def flowTuiJobDetail(host, job):
                return json.dumps(detail)

            @Slot(str, str, int, bool, result=str)
            def flowTuiDependencies(host, *args):
                return json.dumps({'jobs': []})
        engine = QQmlEngine()
        component = QQmlComponent(engine)
        component.setData((stage / 'qml/components/FlowTuiHole.qml').read_bytes(), QUrl.fromLocalFile(str(ROOT / 'qml/components/FlowTuiHole.qml')))
        self.assertEqual(component.status(), QQmlComponent.Ready, [e.toString() for e in component.errors()])
        host = Host()
        item = component.createWithInitialProperties({'surfaceHost': host, 'width': 1000, 'height': 750})
        self.assertIsNotNone(item, [e.toString() for e in component.errors()])
        try:
            wrapper = engine.newQObject(item)
            result = wrapper.property('loadDetail').callWithInstance(wrapper, [engine.toScriptValue(identifier)])
            self.assertFalse(result.isError(), result.toString())
            text = item.property('jobDetail')
            for phrase in ('Villkor: sparad körning nu', 'timeout 23', 'Historiskt försöks villkor:', 'timeout 19', 'omförsök 2', 'RECORDED_AT_NATIVE_DISPATCH', 'WORKSPACE_AND_TRUSTED_RUNTIME', 'PROHIBITED_BY_INSTRUCTIONS_ONLY', 'unified_exec avstängt: NOT_PROVEN', 'gg.flow-operator.v1', 'MCP Tasks: stöds inte', 'SDK NOT_USED', 'Tasks-källreferens: UNKNOWN', 'capability-förhandling NOT_IMPLEMENTED', 'Historik ger ingen behörighet'):
                self.assertIn(phrase, text)
        finally:
            item.deleteLater()
            engine.deleteLater()
            app.processEvents()
