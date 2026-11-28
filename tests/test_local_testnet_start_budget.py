"""Exact Desktop startup limits with source-extracted bridges; never launch nodes."""
import ast
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import gg_local_testnet as local
from backend.gg_local_testnet_limits import MAX_STORAGE_BYTES
from backend.test_artifact_budget import ArtifactBudget


PROJECT = Path(__file__).resolve().parents[1]


def method(path, name):
    tree = ast.parse((PROJECT / path).read_text(encoding='utf-8-sig'))
    node = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name)
    node.decorator_list = []
    namespace = dict(json=json, copy=copy)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), path, 'exec'), namespace)
    return namespace[name]


class LocalTestnetStartBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-start-budget-')
        self.addCleanup(self.temp.cleanup)
        self.budget = ArtifactBudget(Path(self.temp.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path / 'unprepared-network'
        self.root_patch = patch.object(local, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def test_approval_binds_selected_limits_and_preserves_default(self):
        default = local.approval_request('start')
        explicit_default = local.approval_request('start', options={'seconds':900, 'max_bytes':512 * 1024**2})
        selected = local.approval_request('start', options={'seconds':300, 'max_bytes':1024**3})
        revalidated = local.approval_request('start', options={'seconds':300, 'max_bytes':1024**3})
        larger = local.approval_request('start', options={'seconds':300, 'max_bytes':2 * 1024**3})
        self.assertEqual(default['context'], explicit_default['context'])
        self.assertEqual(selected['context'], revalidated['context'])
        self.assertNotEqual(default['context'], selected['context'])
        self.assertNotEqual(selected['context'], larger['context'])
        self.assertEqual(larger['context'], local.approval_request('start', options={'seconds':300, 'max_bytes':2 * 1024**3})['context'])
        self.assertIn('512 MiB', default['summary'])
        self.assertIn('300 sekunders', selected['summary'])
        self.assertIn('1024 MiB', selected['summary'])
        self.assertIn('2048 MiB', larger['summary'])
        self.assertEqual(local.start_options(), dict(seconds=900, max_bytes=512 * 1024**2))
        self.assertEqual(MAX_STORAGE_BYTES, 2 * 1024**3)
        self.assertFalse(self.root.exists())

    def test_invalid_or_non_start_options_never_capture_approval(self):
        request = method('backend/chat_surface_host.py', 'localTestnetRequest')
        captures = []
        host = SimpleNamespace(_local_testnet_approval_handler=lambda *args, **kwargs: captures.append((args, kwargs)))
        invalid = [dict(seconds=0), dict(seconds=901), dict(seconds=True), dict(seconds=float('nan')),
                   dict(max_bytes=MAX_STORAGE_BYTES + 1), dict(max_bytes=1024**2 - 1), dict(max_bytes=1.5),
                   dict(max_bytes=True), dict(extra=1), None, []]
        for options in invalid:
            with self.subTest(options=options):
                result = json.loads(request(host, 'start', json.dumps(options)))
                self.assertEqual(result['last_error'], 'GG_LOCAL_TESTNET_BUDGET')
        for action in ('prepare', 'stop', 'probe', 'live', 'recover'):
            result = json.loads(request(host, action, '{}'))
            self.assertEqual(result['last_error'], 'GG_LOCAL_TESTNET_BUDGET')
        self.assertEqual(captures, [])
        self.assertFalse(self.root.exists())

    def test_main_capture_copies_exact_selected_start_limits(self):
        capture = method('main.py', '_capture_local_testnet_operation')
        captures = []
        bridge = SimpleNamespace(_tui_chat_context=lambda: ('synthetic-chat', 'synthetic-workspace'),
            _capture_chat_native_mandate=lambda **kwargs: captures.append(kwargs))
        options = dict(seconds=300, max_bytes=2 * 1024**3)
        capture(bridge, 'start', options=options)
        self.assertEqual(len(captures), 1)
        scope = captures[0]['chat_scope']
        self.assertEqual(scope['local_testnet_options'], options)
        self.assertIsNot(scope['local_testnet_options'], options)
        self.assertEqual(captures[0]['workspace_context'], local.approval_request('start', options=options)['context'])
        options['max_bytes'] = 512 * 1024**2
        self.assertEqual(scope['local_testnet_options']['max_bytes'], 2 * 1024**3)
        self.assertIn('2048 MiB', scope['summary'])
        self.assertFalse(self.root.exists())

    def test_optional_json_reaches_capture_and_approved_resume_exactly_once(self):
        request = method('backend/chat_surface_host.py', 'localTestnetRequest')
        resume = method('backend/chat_surface_host.py', 'resume_local_testnet_operation')
        captures, callbacks, starts = [], [], []
        runtime = SimpleNamespace(submit=lambda name, callback: callbacks.append(callback) or '{}')
        host = SimpleNamespace(_local_testnet_approval_handler=lambda action, **kwargs: captures.append((action, kwargs)),
            localTestnetStatus=lambda: '{}', localTestnetUpdated=SimpleNamespace(emit=lambda *_: None),
            _local_testnet_ui_runtime=lambda: runtime)
        selected = dict(seconds=300, max_bytes=2 * 1024**3)
        request(host, 'start', json.dumps(selected))
        self.assertEqual(captures, [('start', {'options':selected})])
        self.assertEqual(callbacks, [])
        with patch.object(local, 'generation', return_value=7), patch.object(local, 'start',
                side_effect=lambda **kwargs: starts.append(kwargs) or {'state':'RUNNING'}):
            resume(host, 'start', options=captures[0][1]['options'])
            captures[0][1]['options']['max_bytes'] = 512 * 1024**2
            self.assertEqual(len(callbacks), 1)
            callbacks[0]()
        self.assertEqual(starts, [dict(expected_generation=7, seconds=300, max_bytes=2 * 1024**3)])
        self.assertEqual(host._local_testnet_approval_pending, '')
        self.assertFalse(self.root.exists())

    def test_retained_state_over_cap_is_rejected_before_approval_or_queue(self):
        request = method('backend/chat_surface_host.py', 'localTestnetRequest')
        local._root(self.root, create=True)
        (self.root/'retained-state').write_bytes(b'x' * (2 * 1024**2))
        options = dict(seconds=300, max_bytes=1024**2)
        captured = []
        host = SimpleNamespace(_local_testnet_approval_handler=lambda *args, **kwargs: captured.append(args))
        output = json.loads(request(host, 'start', json.dumps(options)))
        self.assertEqual(output['last_error'], 'GG_LOCAL_TESTNET_STORAGE_BUDGET')
        self.assertEqual(captured, [])
        self.assertFalse(getattr(host, '_local_testnet_approval_pending', ''))
        with (
            patch.object(local, 'connect', side_effect=AssertionError('Queued an impossible start')),
            patch.object(local, '_spawn', side_effect=AssertionError('Launched an impossible start')),
        ):
            with self.assertRaisesRegex(ValueError,'GG_LOCAL_TESTNET_STORAGE_BUDGET'):
                local.start(**options)
        local.check_start_storage(3 * 1024**2)
        self.assertEqual((self.root/'retained-state').stat().st_size, 2 * 1024**2)
        self.budget.check_budget()


if __name__ == '__main__':
    unittest.main()
