"""Actual local catalog/task/result/stdio paths plus bounded MCP protocol cases.

No model/provider, live Blender, desktop input or external server is exercised.
"""
from __future__ import annotations
import base64
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MEASUREMENTS = {}


class ToolDiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend import workbench_registry as registry
        cls.registry = registry

    def test_real_bilingual_task_cases_retrieve_the_expected_native_operation(self):
        cases = [('misslyckade jobb', 'flow', 'jobs'), ('failed jobs', 'flow', 'jobs'),
                 ('inspect scene', 'blender', 'scene'), ('inspektera scen', 'blender', 'scene'),
                 ('rensa geometri', 'blender', 'clean'), ('exportera glb', 'blender', 'export_glb'),
                 ('hitta fönster', 'desktop', 'FIND'), ('search source', 'safe-tools', 'SEARCH')]
        observed = []
        for task, adapter, operation in cases:
            value = self.registry.tool_discovery(task, limit=1, repo_root=ROOT)
            row = value['rows'][0]
            self.assertEqual((row['adapter'], row['operation']), (adapter, operation))
            self.assertEqual(value['read_calls'], 1)
            self.assertLess(len(json.dumps(value).encode()), value['catalog_json_bytes'] // 10)
            self.assertEqual(row['action_authority'], 'NONE')
            self.assertEqual(row['verified_function']['runtime'], 'NOT_VERIFIED')
            self.assertEqual(row['reference']['source_sha256'], hashlib.sha256((ROOT / row['reference']['path']).read_bytes()).hexdigest())
            observed.append({'task': task, 'expected': adapter + '/' + operation, 'rank': 1,
                             'selected_json_bytes': len(json.dumps(value, ensure_ascii=False).encode()),
                             'full_catalog_json_bytes': value['catalog_json_bytes'],
                             'operations_in_full_catalog': value['catalog_operations']})
        MEASUREMENTS['task_cases'] = observed

    def test_one_combined_read_and_detail_reopens_exact_native_description(self):
        with patch.object(self.registry, '_tool_catalog', wraps=self.registry._tool_catalog) as catalog:
            value = self.registry.tool_discovery('rensa geometri', limit=1, repo_root=ROOT, detail=True)
        self.assertEqual(catalog.call_count, 1)
        row = value['rows'][0]
        source = self.registry._tool_catalog(ROOT, 'blender')
        original = next(row for row in source['operations'] if row['operation'] == 'clean')
        self.assertEqual(row['tool_definition'], original['tool_definition'])
        self.assertEqual(row['input']['schema'], original['tool_definition']['inputSchema'])
        self.assertEqual(row['documentation']['status'], 'LOCAL_EXCERPT')
        self.assertEqual(row['documentation']['library_version']['loaded'], 'UNKNOWN')
        self.assertEqual(row['documentation']['library_version']['declared'], '1.1.0')
        version_ref=row['documentation']['library_version']['source']
        self.assertEqual(version_ref['symbol'],'SERVER_VERSION')
        self.assertEqual(version_ref['source_sha256'],hashlib.sha256((ROOT/version_ref['path']).read_bytes()).hexdigest())
        self.assertTrue(row['documentation']['retrieved_at'])

    def test_changed_recipe_document_rejects_detail_cursor_without_import_or_execution(self):
        from backend.test_artifact_budget import ArtifactBudget
        with tempfile.TemporaryDirectory(prefix='gg-tool-doc-revision-') as name, ArtifactBudget(Path(name)) as budget:
            source=budget.path/'tools/blender/gg_blender_mcp.py';source.parent.mkdir(parents=True)
            source.write_bytes((ROOT/'tools/blender/gg_blender_mcp.py').read_bytes())
            doc=budget.path/'skills/gg-blender-reference-workflow/SKILL.md';doc.parent.mkdir(parents=True)
            doc.write_text('Own recipe revision one',encoding='utf-8')
            query='blender scene clean mesh'
            first=self.registry.tool_discovery(query,limit=1,detail=True,repo_root=budget.path)
            self.assertTrue(first['next_cursor'])
            doc.write_text('Own recipe revision two',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'TOOL_CURSOR_STALE'):
                self.registry.tool_discovery(query,limit=1,detail=True,repo_root=budget.path,cursor=first['next_cursor'])
            current=self.registry.tool_discovery(query,limit=1,detail=True,repo_root=budget.path)
            self.assertEqual(current['rows'][0]['documentation']['source']['source_sha256'],hashlib.sha256(doc.read_bytes()).hexdigest())
            self.assertEqual(current['rows'][0]['documentation']['library_version']['loaded'],'UNKNOWN')
            budget.check_budget()

    def test_deterministic_pagination_and_exact_no_match(self):
        first = self.registry.tool_discovery('blender', limit=2, repo_root=ROOT)
        rows = list(first['rows'])
        cursor = first['next_cursor']
        while cursor:
            page = self.registry.tool_discovery('blender', limit=2, cursor=cursor, repo_root=ROOT)
            self.assertEqual(page['revision'], first['revision'])
            rows.extend(page['rows'])
            cursor = page['next_cursor']
        full = self.registry.tool_discovery('blender', limit=32, repo_root=ROOT)
        self.assertEqual(rows, full['rows'])
        self.assertEqual(len(rows), len({(row['adapter'], row['operation']) for row in rows}))
        self.assertEqual(self.registry.tool_discovery('zzzzunknown', repo_root=ROOT)['rows'], [])
        self.assertIn('PARTIAL', full['coverage'])

    def test_source_change_invalidates_cursor_and_does_not_follow_new_target(self):
        with tempfile.TemporaryDirectory(prefix='gg-catalog-source-') as name:
            root = Path(name)
            path = root / 'backend/flow_operator.py'
            path.parent.mkdir()
            original = (ROOT / 'backend/flow_operator.py').read_bytes()
            path.write_bytes(original)
            first = self.registry.tool_discovery('flow', repo_root=root, limit=1)
            self.assertTrue(first['next_cursor'])
            path.write_bytes(original + b'\n# owned changed revision\n')
            with self.assertRaisesRegex(ValueError, 'TOOL_CURSOR_STALE'):
                self.registry.tool_discovery('flow', repo_root=root, limit=1, cursor=first['next_cursor'])

    def test_invalid_queries_cursors_and_passive_boundary(self):
        for task, limit in [('', 8), ('x\n', 1), ('x', True), ('x', 0), ('x' * 513, 1)]:
            with self.assertRaises(ValueError):
                self.registry.tool_discovery(task, repo_root=ROOT, limit=limit)
        with self.assertRaisesRegex(ValueError, 'TOOL_CURSOR_INVALID'):
            self.registry.tool_discovery('blender', repo_root=ROOT, cursor='')
        with patch.object(socket, 'socket', side_effect=AssertionError('NETWORK_FORBIDDEN')), \
             patch.object(subprocess, 'Popen', side_effect=AssertionError('EXECUTION_FORBIDDEN')), \
             patch.object(self.registry, 'save_state', side_effect=AssertionError('STATE_WRITE_FORBIDDEN')):
            value = self.registry.tool_discovery('failed jobs', repo_root=ROOT)
        self.assertEqual(value['execution'], 'NOT_AVAILABLE')

    def test_large_result_reopens_losslessly_with_status_reference_and_no_grant(self):
        native = {'state': 'FAILED', 'isError': True, 'reason': 'OWNED_FAILURE', 'text': 'åäö🐉' * 30000}
        cursor = None
        received = bytearray()
        pages = 0
        while True:
            value = self.registry.tool_result_page('flow', 'jobs', native, cursor=cursor, limit=32768, repo_root=ROOT)
            self.assertEqual(value['native_status']['state'], 'FAILED')
            self.assertTrue(value['native_status']['isError'])
            self.assertEqual(value['permission']['evaluation'], 'NOT_EVALUATED')
            self.assertEqual(value['command_reference']['operation'], 'jobs')
            self.assertEqual(value['offset'], len(received))
            received.extend(base64.b64decode(value['content']))
            pages += 1
            cursor = value['next_cursor']
            if cursor is None:
                break
        self.assertEqual(json.loads(received), native)
        self.assertEqual(hashlib.sha256(received).hexdigest(), value['revision'])
        self.assertGreater(pages, 5)
        MEASUREMENTS['large_result'] = {'canonical_bytes': len(received), 'pages': pages,
                                        'first_page_limit': 32768, 'lossless': True, 'error_status_retained': True}

    def test_changed_result_and_foreign_cursor_are_rejected_and_large_error_is_reopenable(self):
        first = self.registry.tool_result_page('flow', 'jobs', {'state': 'FAILED', 'error': 'e' * 8000}, limit=256, repo_root=ROOT)
        self.assertEqual(first['native_status']['error']['reopen_field'], 'error')
        self.assertLess(len(json.dumps(first)), 4096)
        for kwargs in [{'cursor': first['next_cursor']}, {'expected_revision': first['revision']}]:
            with self.assertRaisesRegex(ValueError, 'TOOL_(CURSOR_STALE|RESULT_CHANGED)'):
                self.registry.tool_result_page('flow', 'jobs', {'state': 'DONE'}, repo_root=ROOT, **kwargs)
        for limit in [True, 1, 32769]:
            with self.assertRaises(ValueError):
                self.registry.tool_result_page('flow', 'jobs', {}, limit=limit, repo_root=ROOT)

    def cli(self, *args):
        child = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-m', 'backend.tool_recipe', *args],
            cwd=ROOT, env=dict(os.environ), input=b'', capture_output=True, timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        self.assertLess(len(child.stdout), 200000)
        self.assertEqual(child.stderr, b'', child.stderr[-1000:])
        return child.returncode, json.loads(child.stdout)

    def test_actual_cli_task_and_result_reopen_paths(self):
        code, found = self.cli('catalog', 'failed jobs', '--limit', '1')
        self.assertEqual(code, 0)
        self.assertEqual(found['rows'][0]['operation'], 'jobs')
        with tempfile.TemporaryDirectory(prefix='gg-public-result-') as name:
            path = Path(name) / 'result.json'
            native = {'state': 'FAILED', 'text': 'ö' * 4000}
            path.write_text(json.dumps(native), encoding='utf-8')
            code, first = self.cli('result', 'flow', 'jobs', str(path), '--limit', '256')
            self.assertEqual(code, 0)
            code, second = self.cli('result', 'flow', 'jobs', str(path), '--limit', '256', '--cursor', first['next_cursor'], '--revision', first['revision'])
            self.assertEqual(code, 0)
            self.assertEqual(second['offset'], 256)
            path.write_text('{"state":"DONE"}', encoding='utf-8')
            code, changed = self.cli('result', 'flow', 'jobs', str(path), '--revision', first['revision'])
            self.assertEqual(code, 2)
            self.assertEqual(changed['reason'], 'TOOL_RESULT_CHANGED')

    def test_actual_cli_rejects_duplicate_and_oversized_result(self):
        with tempfile.TemporaryDirectory(prefix='gg-bad-result-') as name:
            path = Path(name) / 'bad.json'
            for raw in [b'{"ok":true,"ok":false}', b' ' * (1024 * 1024 + 1), b'NaN']:
                path.write_bytes(raw)
                code, value = self.cli('result', 'flow', 'jobs', str(path))
                self.assertEqual(code, 2)
                self.assertEqual(value['reason'], 'TOOL_NATIVE_RESULT_INVALID')

    def test_actual_bundled_blender_stdio_pages_and_repeated_metadata_reuse(self):
        with patch.object(socket, 'create_connection', side_effect=AssertionError('LIVE_BLENDER_FORBIDDEN')):
            code, value = self.cli('blender-catalog', '--twice')
        self.assertEqual(code, 0)
        self.assertEqual(value['pages'], 3)
        self.assertEqual(value['transport_calls'], 4)
        self.assertEqual(len(value['tools']), 10)
        self.assertEqual(value['repeated_read']['cache'], 'HIT')
        self.assertEqual(value['repeated_read']['transport_calls'], 0)
        self.assertEqual(value['tools'], value['repeated_read']['tools'])
        self.assertEqual(value['integration']['external_servers'], 'NOT_SUPPORTED')
        self.assertEqual(value['documentation']['library_version']['loaded'], value['server_info']['version'])
        self.assertEqual(value['integration']['processes_started'],1)
        self.assertTrue(value['integration']['owned_process_closed'])
        self.assertTrue(value['integration']['reader_closed'])
        MEASUREMENTS['bundled_mcp'] = {'tools': 10, 'pages': 3, 'first_transport_calls': 4,
                                       'repeat_transport_calls': 0, 'transport': 'ACTUAL_BUNDLED_STDIO_READ_ONLY',
                                       'blender_runtime': 'NOT_CONTACTED', 'external_server': False}

    def test_selected_job_recipe_runs_actual_cli_on_owned_public_rows(self):
        selected = self.registry.tool_discovery('failed jobs', limit=1, repo_root=ROOT)['rows'][0]
        self.assertEqual(selected['recipe']['id'], 'flow-jobs')
        with tempfile.TemporaryDirectory(prefix='gg-job-recipe-task-') as name:
            path = Path(name) / 'jobs.json'
            path.write_text(json.dumps({'schema': 'gg.tool-recipe.job-table.v1', 'rows': [
                {'id': 'failed-one', 'state': 'FAILED', 'ok': False, 'cost': 2.0, 'raw_output': 'long-private-field'},
                {'id': 'done-one', 'state': 'COMPLETED', 'ok': True}]}), encoding='utf-8')
            code, result = self.cli('filter', str(path))
        self.assertEqual(code, 0)
        self.assertEqual([row['id'] for row in result['records']], ['failed-one'])
        self.assertEqual(result['excluded']['state_not_selected'], 1)
        self.assertNotIn('raw_output', result['records'][0])
        self.assertEqual(result['authority']['action_authority'], 'NONE')
        MEASUREMENTS['job_recipe_actual_cli'] = {'selected_operation': 'flow/jobs', 'included': 1,
                                                'state_excluded': 1, 'raw_field_projected_out': True}

    def test_selected_native_tool_cli_error_is_preserved_in_reopenable_result(self):
        selected = self.registry.tool_discovery('exportera glb', limit=1, repo_root=ROOT)['rows'][0]
        child = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(ROOT / 'tools/blender/gg_blender_mcp.py'),
            selected['operation'], '--read-only', '--args', '{}'], input=b'', capture_output=True,
            cwd=ROOT, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        self.assertEqual(child.returncode, 1)
        native = json.loads(child.stdout)
        self.assertFalse(native['ok'])
        page = self.registry.tool_result_page(selected['adapter'], selected['operation'], native, repo_root=ROOT)
        self.assertFalse(page['native_status']['ok'])
        self.assertEqual(page['native_status']['error'], native['error'])
        self.assertEqual(page['operation_binding']['status'], 'DECLARED_MATCH')
        self.assertEqual(json.loads(base64.b64decode(page['content'])), native)
        self.assertEqual(page['permission']['evaluation'], 'NOT_EVALUATED')
        MEASUREMENTS['native_cli_error'] = {'tool': 'blender/export_glb', 'restriction': 'READ_ONLY',
                                            'native_error_retained': True, 'new_grant': False}


class CatalogProtocolTests(unittest.TestCase):
    def setUp(self):
        from backend.workbench_registry import McpToolCatalogCache
        self.Cache = McpToolCatalogCache
        self.now = [0.0]
        self.calls = []
        self.changed = True
        self.tools = [{'name': name, 'inputSchema': {'type': 'object'}} for name in ['z', 'a', 'å']]
        self.ttl = 1000
        self.scope = 'private'
        self.next = ''
        self.first = True

    def request(self, method, params):
        self.calls.append((method, copy.deepcopy(params)))
        if method == 'server/discover':
            return {'resultType': 'complete', 'supportedVersions': ['2026-07-28'],
                    'capabilities': {'tools': {'listChanged': self.changed}},
                    '_meta': {'io.modelcontextprotocol/serverInfo': {'name': 'owned-protocol-fixture', 'version': '1'}}}
        result = {'tools': copy.deepcopy(self.tools[:2] if 'cursor' not in params else self.tools[2:]),
                  'resultType': 'complete', 'ttlMs': self.ttl, 'cacheScope': self.scope}
        if 'cursor' not in params:
            result['nextCursor'] = self.next
        else:
            result['nextCursor'] = None
        return result

    def cache(self, **kw):
        return self.Cache(self.request, clock=lambda: self.now[0], **kw)

    def notice(self):
        return {'jsonrpc': '2.0', 'method': 'notifications/tools/list_changed'}

    def test_opaque_empty_cursor_and_null_end_preserve_server_order(self):
        result = self.cache().read('owned-server')
        self.assertEqual([row['name'] for row in result['tools']], ['z', 'a', 'å'])
        self.assertEqual(self.calls[-1], ('tools/list', {'cursor': ''}))
        self.assertEqual(result['pages'], 2)

    def test_ttl_boundary_zero_and_no_expired_fallback(self):
        cache = self.cache()
        original = cache.read('owned-server')
        self.now[0] = .999
        self.assertEqual(cache.read('owned-server')['cache'], 'HIT')
        self.now[0] = 1.0
        self.tools[-1]['name'] = 'new'
        self.assertNotEqual(cache.read('owned-server')['revision'], original['revision'])
        self.now[0] = 2.0
        self.ttl = True
        with self.assertRaisesRegex(ValueError, 'PAGE_INVALID'):
            cache.read('owned-server')
        self.assertIsNone(cache._entry)
        self.ttl = 0
        cache.read('owned-server')
        self.assertEqual(cache.read('owned-server')['cache'], 'MISS')

    def test_advertised_notification_refreshes_same_owner_and_identity_change_does_not_reuse(self):
        cache = self.cache()
        old = cache.read('one')
        self.tools[-1]['name'] = 'updated'
        self.assertTrue(cache.invalidate(self.notice()))
        current = cache.read('one')
        self.assertNotEqual(old['revision'], current['revision'])
        self.assertEqual(cache.read('two')['cache'], 'MISS')

    def test_unadvertised_notification_and_invalid_id_do_not_invalidate(self):
        self.changed = False
        cache = self.cache()
        cache.read('one')
        self.assertFalse(cache.invalidate(self.notice()))
        self.assertFalse(cache.invalidate({**self.notice(), 'id': 1}))
        self.assertEqual(cache.read('one')['cache'], 'HIT')

    def test_notification_during_page_read_rejects_partial_mixed_revision(self):
        cache = self.cache()
        original = self.request
        def notified(method, params):
            value = original(method, params)
            if method == 'tools/list' and 'cursor' in params:
                self.assertTrue(cache.invalidate(self.notice()))
            return value
        cache.request = notified
        with self.assertRaisesRegex(ValueError, 'CHANGED_DURING_READ'):
            cache.read('one')
        self.assertIsNone(cache._entry)

    def test_repeat_cursor_duplicate_names_and_page_budget_never_become_success(self):
        original = self.request
        def repeat(method, params):
            page = original(method, params)
            if method == 'tools/list':
                page['tools'] = [{'name': str(len(self.calls)), 'inputSchema': {}}]
                page['nextCursor'] = ''
            return page
        cache = self.cache()
        cache.request = repeat
        with self.assertRaisesRegex(ValueError, 'CURSOR_INVALID'):
            cache.read('one')
        self.tools[-1]['name'] = self.tools[0]['name']
        with self.assertRaisesRegex(ValueError, 'TOOL_INVALID'):
            self.cache().read('one')
        self.tools[-1]['name'] = 'unique'
        with self.assertRaisesRegex(ValueError, 'PAGE_LIMIT'):
            self.cache(max_pages=1).read('one')

    def test_capability_schema_version_and_tool_budgets_fail_closed(self):
        for changed in [None, 1, 'true']:
            self.changed = changed
            with self.assertRaisesRegex(ValueError, 'DISCOVERY_INVALID'):
                self.cache().read('one')
        self.changed = True
        with self.assertRaisesRegex(ValueError, 'TOOL_LIMIT'):
            self.cache(max_tools=2).read('one')
        self.tools[0]['description'] = 'x' * 70000
        with self.assertRaisesRegex(ValueError, 'TOOL_LIMIT'):
            self.cache().read('one')

    def test_per_page_ttl_missing_negative_and_private_scope_are_conservative(self):
        original = self.request
        def delayed(method, params):
            value = original(method, params)
            if method == 'tools/list':
                if 'cursor' not in params:
                    value.update(ttlMs=300, cacheScope='public')
                    self.now[0] += .2
                else:
                    value.update(ttlMs=1000, cacheScope='private')
            return value
        cache = self.cache()
        cache.request = delayed
        value = cache.read('owner-context-one')
        self.assertEqual(value['cacheScope'], 'private')
        self.now[0] = .299
        self.assertEqual(cache.read('owner-context-one')['cache'], 'HIT')
        self.now[0] = .3
        self.assertEqual(cache.read('owner-context-one')['cache'], 'MISS')
        def absent(method, params):
            value = original(method, params)
            if method == 'tools/list':
                value.pop('ttlMs')
                value.pop('cacheScope')
            return value
        cache = self.cache()
        cache.request = absent
        self.assertEqual(cache.read('one')['ttlMs'], 0)
        self.assertEqual(cache.read('one')['cache'], 'MISS')
        self.ttl = -100
        cache = self.cache()
        self.assertEqual(cache.read('one')['ttlMs'], 0)
        self.assertEqual(cache.read('one')['cache'], 'MISS')

    def test_invalid_cursor_discards_partial_pages_and_restarts_at_most_once(self):
        original = self.request
        failed = [False]
        def stale(method, params):
            if method == 'tools/list' and 'cursor' in params and not failed[0]:
                self.calls.append((method, copy.deepcopy(params)))
                failed[0] = True
                self.tools[0]['name'] = 'updated-z'
                raise ValueError('TOOL_CATALOG_CURSOR_STALE')
            return original(method, params)
        cache = self.cache()
        cache.request = stale
        value = cache.read('one')
        self.assertEqual(value['cursor_restarts'], 1)
        self.assertEqual(value['transport_calls'], 6)
        self.assertEqual(value['tools'][0]['name'], 'updated-z')
        self.assertEqual(len(value['tools']), 3)
        def always_stale(method, params):
            if method == 'tools/list' and 'cursor' in params:
                raise ValueError('TOOL_CATALOG_CURSOR_STALE')
            return original(method, params)
        cache = self.cache()
        cache.request = always_stale
        with self.assertRaisesRegex(ValueError, 'CURSOR_STALE'):
            cache.read('one')
        self.assertIsNone(cache._entry)

    def test_transport_context_change_does_not_reuse_private_metadata(self):
        cache = self.cache()
        cache.read('one')
        old = cache.request
        cache.request = lambda method, params: old(method, params)
        self.assertEqual(cache.read('one')['cache'], 'MISS')


if __name__ == '__main__':
    unittest.main()
