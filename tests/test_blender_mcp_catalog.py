"""Native Blender MCP catalog/MRTR contracts; no Blender or live sidecar.

Standalone installed test. GG_BLENDER_MCP_TEST_ROOT selects an owned source
overlay during proposal verification; normal discovery uses the repository.
"""
from __future__ import annotations

from contextlib import ExitStack
import copy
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

from backend.test_artifact_budget import ArtifactBudget

PROJECT = next(path for path in Path(__file__).resolve().parents
               if (path / 'backend/blender_contract.py').is_file())
SOURCE = Path(os.environ.get('GG_BLENDER_MCP_TEST_ROOT', PROJECT))
PROTOCOL_META = 'io.modelcontextprotocol/protocolVersion'
CAPABILITIES_META = 'io.modelcontextprotocol/clientCapabilities'
CLIENT_META = 'io.modelcontextprotocol/clientInfo'
SERVER_META = 'io.modelcontextprotocol/serverInfo'
VERSION = '2026-07-28'


class BlenderMcpCatalogTests(unittest.TestCase):
    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        outer = self.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-mcp-catalog-case-'))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(outer)))
        spec = importlib.util.spec_from_file_location('owned_mcp_catalog', SOURCE / 'tools/blender/gg_blender_mcp.py')
        self.bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.bridge)
        self.sidecar = self.contexts.enter_context(patch.object(self.bridge, 'sidecar_call', side_effect=AssertionError('LIVE_SIDECAR_FORBIDDEN')))
        self.contexts.enter_context(patch.object(socket, 'create_connection', side_effect=AssertionError('NETWORK_FORBIDDEN')))
        self.env = dict(os.environ)
        self.env.update(PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                        PYTHONPATH=os.pathsep.join((str(SOURCE), str(PROJECT))),
                        TEMP=str(self.budget.path), TMP=str(self.budget.path))
        for key in ('HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'CODEX_HOME', 'XDG_CONFIG_HOME',
                    'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME', 'GG_DESKTOP_STATE_ROOT',
                    'GG_DESKTOP_DATA_ROOT', 'GG_DATA_HOME', 'GG_USER_HOME', 'GG_USER_CODEX_HOME',
                    'GG_RUNTIME_DIR', 'GG_LONG_MEMORY_ROOT', 'GG_RESEARCH_DESK_ROOT'):
            self.env[key] = str(self.budget.path / key)

    def tearDown(self):
        self.budget.check_budget()

    def request(self, method='tools/list', *, params=None, capabilities=None, request_id=1):
        value = dict(params or {})
        value['_meta'] = {PROTOCOL_META: VERSION, CAPABILITIES_META: capabilities or {}}
        return {'jsonrpc': '2.0', 'id': request_id, 'method': method, 'params': value}

    def call(self, *, args=None, response=None, read_only=False, capabilities=None):
        params = {'name': 'export_glb', 'arguments': {} if args is None else args}
        if response is not None:
            params['inputResponses'] = response
        return self.bridge._handle(self.request('tools/call', params=params,
            capabilities={'elicitation': {'form': {}}} if capabilities is None else capabilities), read_only=read_only)

    def accept(self, path='Owned asset.glb'):
        return {'export_path': {'action': 'accept', 'content': {'path': path}}}

    def stdio(self, messages, *, legacy=False, read_only=True):
        frames = []
        for message in messages:
            raw = json.dumps(message, ensure_ascii=True).encode('utf-8')
            frames.append((f'Content-Length: {len(raw)}\r\n\r\n'.encode() + raw) if legacy else raw + b'\n')
        command = [sys.executable, '-X', 'utf8', '-B', str(SOURCE / 'tools/blender/gg_blender_mcp.py'), 'mcp']
        if read_only:
            command.append('--read-only')
        result = subprocess.run(command, input=b''.join(frames), capture_output=True,
                                timeout=5, cwd=PROJECT, env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr[-400:].decode('utf-8', 'replace'))
        self.assertLess(len(result.stdout), 200000)
        self.budget.check_budget()
        if not legacy:
            return [json.loads(row) for row in result.stdout.splitlines()]
        remaining = result.stdout
        replies = []
        while remaining:
            header, remaining = remaining.split(b'\r\n\r\n', 1)
            length = int(header.split(b':', 1)[1])
            replies.append(json.loads(remaining[:length]))
            remaining = remaining[length:]
        return replies

    def assert_complete(self, result, *, cached=False):
        self.assertEqual(result['resultType'], 'complete')
        self.assertEqual(result['_meta'][SERVER_META]['name'], 'gg-blender')
        if cached:
            self.assertIs(type(result['ttlMs']), int)
            self.assertGreaterEqual(result['ttlMs'], 0)
            self.assertLessEqual(result['ttlMs'], 3600000)
            self.assertEqual(result['cacheScope'], 'public')
        else:
            self.assertNotIn('ttlMs', result)
            self.assertNotIn('cacheScope', result)

    def decode_error(self, reply, code):
        result = reply['result']
        self.assert_complete(result)
        self.assertTrue(result['isError'])
        payload = json.loads(result['content'][0]['text'])
        self.assertEqual(payload['error'], code)
        self.assertEqual(payload['permission']['action_authority'], 'NONE')
        self.assertEqual(payload['permission']['task_authorization'], 'NOT_EVALUATED')
        self.assertEqual(payload['command_reference']['command'], 'export_glb')
        return payload

    def test_actual_legacy_initialize_and_full_list_are_unchanged(self):
        messages = [{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18'}},
                    {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                    {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'}]
        replies = self.stdio(messages)
        self.assertEqual(len(replies), 2)
        self.assertEqual(replies[0]['result']['protocolVersion'], '2025-06-18')
        self.assertEqual(replies[1]['result'], {'tools': self.bridge.TOOLS})
        self.assertNotIn('resultType', replies[0]['result'])
        self.assertEqual(replies[0]['result']['capabilities']['tools'], {'listChanged': False})

    def test_actual_stateless_discovery_without_initialize_or_client_info(self):
        result = self.stdio([self.request('server/discover')])[0]['result']
        self.assert_complete(result, cached=True)
        self.assertIn(VERSION, result['supportedVersions'])
        self.assertEqual(result['capabilities'], {'tools': {'listChanged': False}})
        self.sidecar.assert_not_called()

    def test_actual_stdio_pages_survive_fresh_process_and_preserve_every_native_field(self):
        request = self.request()
        pages = []
        names = []
        while True:
            page = self.stdio([request])[0]['result']
            self.assert_complete(page, cached=True)
            pages.append(page)
            names.extend(row['name'] for row in page['tools'])
            self.assertLessEqual(len(pages), 4)
            cursor = page.get('nextCursor')
            if cursor is None:
                break
            self.assertIsInstance(cursor, str)
            request = self.request(params={'cursor': cursor}, request_id=len(pages) + 1)
        self.assertEqual([len(page['tools']) for page in pages], [4, 4, 2])
        self.assertEqual(names, [row['name'] for row in self.bridge.TOOLS])
        self.assertEqual([row for page in pages for row in page['tools']], self.bridge.TOOLS)
        self.assertEqual(len(names), len(set(names)))
        self.assertNotIn('nextCursor', pages[-1])
        self.assertEqual(self.stdio([self.request()])[0]['result'], pages[0])

    def test_actual_content_length_supports_legacy_and_modern_without_connection_opt_in(self):
        messages = [self.request('server/discover'), {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
                    self.request(request_id=3)]
        replies = self.stdio(messages, legacy=True)
        self.assert_complete(replies[0]['result'], cached=True)
        self.assertEqual(replies[1]['result'], {'tools': self.bridge.TOOLS})
        self.assert_complete(replies[2]['result'], cached=True)

    def test_empty_nonissued_and_malformed_cursors_do_not_restart_or_end_the_list(self):
        for cursor in ('', None, False, 4, [], {}, 'bad', 'x' * 97):
            with self.subTest(cursor=cursor):
                reply = self.bridge._handle(self.request(params={'cursor': cursor}), read_only=True)
                self.assertEqual(reply['error'], {'code': -32602, 'message': 'BLENDER_CATALOG_CURSOR_INVALID'})
        self.assertEqual(self.stdio([self.request(params={'cursor': ''})])[0]['error']['code'], -32602)
        self.sidecar.assert_not_called()

    def test_stale_cursor_rejected_when_same_native_table_changes(self):
        cursor = self.bridge._handle(self.request())['result']['nextCursor']
        self.bridge.TOOLS[0]['description'] += ' revised'
        reply = self.bridge._handle(self.request(params={'cursor': cursor}))
        self.assertEqual(reply['error'], {'code': -32602, 'message': 'BLENDER_CATALOG_CURSOR_STALE'})
        self.sidecar.assert_not_called()

    def test_out_of_range_and_non_page_cursor_offsets_are_explicit_errors(self):
        cursor = self.bridge._handle(self.request())['result']['nextCursor']
        prefix = cursor.rsplit('.', 1)[0] + '.'
        for offset in ('0', '1', '3', '10', '12', '999999', '0004'):
            reply = self.bridge._handle(self.request(params={'cursor': prefix + offset}))
            self.assertEqual(reply['error']['code'], -32602)

    def test_catalog_snapshots_are_independent_and_ttl_is_validated_without_polling(self):
        first = self.bridge._handle(self.request())['result']
        first['tools'][0]['inputSchema']['properties'].clear()
        self.assertTrue(self.bridge._handle(self.request())['result']['tools'][0]['inputSchema']['properties'])
        for ttl in (0, 3600000):
            with patch.object(self.bridge, '_CATALOG_TTL_MS', ttl):
                self.assertEqual(self.bridge._handle(self.request())['result']['ttlMs'], ttl)
        for ttl in (-1, True, 0.5, 3600001):
            with patch.object(self.bridge, '_CATALOG_TTL_MS', ttl):
                for method in ('tools/list', 'server/discover'):
                    self.assertEqual(self.bridge._handle(self.request(method))['error']['code'], -32603)
        self.sidecar.assert_not_called()

    def test_per_request_metadata_rejects_missing_invalid_and_unsupported_versions(self):
        for method in ('tools/list', 'server/discover'):
            for meta in ({PROTOCOL_META: VERSION}, {CAPABILITIES_META: {}},
                         {PROTOCOL_META: None, CAPABILITIES_META: {}},
                         {PROTOCOL_META: VERSION, CAPABILITIES_META: []}, []):
                request = self.request(method)
                request['params']['_meta'] = meta
                self.assertEqual(self.bridge._handle(request)['error']['code'], -32602)
        request = self.request()
        request['params']['_meta'][PROTOCOL_META] = '1900-01-01'
        error = self.stdio([request])[0]['error']
        self.assertEqual(error['code'], -32022)
        self.assertEqual(error['data']['requested'], '1900-01-01')
        self.assertIn(VERSION, error['data']['supported'])
        request = self.request('server/discover')
        request['params']['_meta'][CLIENT_META] = {'name': 'Owned client', 'version': '1'}
        self.assert_complete(self.bridge._handle(request)['result'], cached=True)

    def test_modern_notification_cannot_trigger_tool_or_obtain_a_reply(self):
        request = self.request('tools/call', params={'name': 'export_glb', 'arguments': {'path': 'unused.glb'}})
        request.pop('id')
        self.assertIsNone(self.bridge._handle(request))
        self.assertEqual(self.stdio([request]), [])
        for invalid_id in (None, True, [], {}):
            request = self.request(request_id=invalid_id)
            self.assertEqual(self.bridge._handle(request)['error']['code'], -32600)
        self.sidecar.assert_not_called()

    def test_missing_export_path_requests_form_input_without_invocation_or_cache_hints(self):
        with patch.object(self.bridge, '_call_tool', wraps=self.bridge._call_tool) as native:
            result = self.call()['result']
            native.assert_not_called()
        self.assertEqual(result['resultType'], 'input_required')
        self.assertNotIn('requestState', result)
        self.assertNotIn('ttlMs', result)
        self.assertNotIn('cacheScope', result)
        form = result['inputRequests']['export_path']
        self.assertEqual(form['method'], 'elicitation/create')
        self.assertEqual(form['params']['mode'], 'form')
        self.assertEqual(form['params']['requestedSchema']['required'], ['path'])
        self.sidecar.assert_not_called()

    def test_actual_stdio_initial_mrtr_and_readonly_continuation_never_export(self):
        request = self.request('tools/call', params={'name': 'export_glb', 'arguments': {}},
                               capabilities={'elicitation': {'form': {}}})
        result = self.stdio([request], read_only=False)[0]['result']
        self.assertEqual(result['resultType'], 'input_required')
        continuation = copy.deepcopy(request)
        continuation['id'] = 2
        continuation['params']['inputResponses'] = self.accept()
        replies = self.stdio([request, continuation], read_only=True)
        for reply in replies:
            payload = self.decode_error(reply, 'BLENDER_READ_ONLY_CHANGE_BLOCKED')
            self.assertEqual(payload['permission']['decision'], 'CHANGE_BLOCKED')
        self.sidecar.assert_not_called()

    def test_valid_continuation_reuses_native_call_once_and_preserves_input_snapshot(self):
        response = self.accept('Owned model.glb')
        frozen = copy.deepcopy(response)
        self.sidecar.side_effect = None
        self.sidecar.return_value = {'ok': True, 'path': 'Owned model.glb'}
        with patch.object(self.bridge, '_call_tool', wraps=self.bridge._call_tool) as native:
            self.assertEqual(self.call()['result']['resultType'], 'input_required')
            native.assert_not_called()
            result = self.call(response=response)['result']
            native.assert_called_once_with('export_glb', {'path': 'Owned model.glb'}, read_only=False)
        self.sidecar.assert_called_once_with('export_glb', path='Owned model.glb')
        self.assert_complete(result)
        self.assertEqual(response, frozen)
        permission = result['_meta']['gg.permission']
        self.assertEqual(permission['action_authority'], 'NONE')
        self.assertEqual(permission['task_authorization'], 'NOT_EVALUATED')
        self.assertEqual(permission['decision'], 'NOT_EVALUATED')
        self.assertEqual(result['_meta']['gg.command_reference']['command'], 'export_glb')

    def test_declined_cancelled_missing_or_malformed_input_completes_without_effect(self):
        for action in ('decline', 'cancel'):
            self.decode_error(self.call(response={'export_path': {'action': action}}), 'BLENDER_EXPORT_INPUT_' + action.upper())
        invalid = ({}, {'wrong': {'action': 'accept', 'content': {'path': 'unused.glb'}}},
                   {'export_path': {}}, {'export_path': {'action': 'accept'}},
                   {'export_path': {'action': 'accept', 'content': {'path': ''}}},
                   {'export_path': {'action': 'accept', 'content': {'path': '   '}}},
                   {'export_path': {'action': 'accept', 'content': {'path': 2}}},
                   {'export_path': {'action': 'accept', 'content': {'path': 'unused.glb', 'extra': 1}}},
                   {'export_path': {'action': [], 'content': {'path': 'unused.glb'}}},
                   {'export_path': []}, {'export_path': None})
        for response in invalid:
            with self.subTest(response=response):
                self.decode_error(self.call(response=response), 'BLENDER_EXPORT_INPUT_INVALID')
        request = self.request('tools/call', params={'name': 'export_glb', 'arguments': {}, 'requestState': 'not-issued'},
                               capabilities={'elicitation': {}})
        self.decode_error(self.bridge._handle(request), 'BLENDER_EXPORT_INPUT_INVALID')
        self.sidecar.assert_not_called()

    def test_elicitation_capability_is_rechecked_on_every_request(self):
        for capabilities in ({}, {'elicitation': {'url': {}}}, {'elicitation': False}):
            for response in (None, self.accept()):
                reply = self.call(response=response, capabilities=capabilities)
                self.assertEqual(reply['error']['code'], -32021)
                self.assertEqual(reply['error']['data'], {'requiredCapabilities': {'elicitation': {'form': {}}}})
        self.assertEqual(self.call(capabilities={'elicitation': {}})['result']['resultType'], 'input_required')
        self.sidecar.assert_not_called()

    def test_readonly_gate_precedes_missing_input_and_any_capability_or_response(self):
        for response in (None, {}, self.accept()):
            payload = self.decode_error(self.call(response=response, read_only=True, capabilities={}), 'BLENDER_READ_ONLY_CHANGE_BLOCKED')
            self.assertEqual(payload['permission']['restriction'], 'READ_ONLY')
            self.assertEqual(payload['permission']['decision'], 'CHANGE_BLOCKED')
        self.sidecar.assert_not_called()

    def test_unrelated_or_conflicting_continuations_are_rejected_without_effect(self):
        for name, args in (('exec', {}), ('scene', {}), ('export_glb', {'path': 'other.glb'})):
            request = self.request('tools/call', params={'name': name, 'arguments': args, 'inputResponses': self.accept()},
                                   capabilities={'elicitation': {}})
            self.assertEqual(self.bridge._handle(request)['error']['code'], -32602)
        self.decode_error(self.call(args={'extra': True}), 'BLENDER_ARGUMENT_UNKNOWN')
        self.sidecar.assert_not_called()

    def test_modern_complete_native_read_and_error_keep_permission_reference_receipts(self):
        self.sidecar.side_effect = None
        self.sidecar.return_value = {'ok': True, 'objects': []}
        request = self.request('tools/call', params={'name': 'scene', 'arguments': {}})
        result = self.bridge._handle(request, read_only=True)['result']
        self.assert_complete(result)
        self.assertEqual(result['_meta']['gg.permission']['decision'], 'READ_ALLOWED')
        self.sidecar.assert_called_once_with('scene', read_only=True)
        self.sidecar.reset_mock()
        self.sidecar.return_value = {'ok': False, 'error': 'OWNED_OFFLINE'}
        result = self.call(response=self.accept())['result']
        self.assert_complete(result)
        self.assertTrue(result['isError'])
        self.assertEqual(result['_meta']['gg.command_reference']['command'], 'export_glb')
        self.sidecar.assert_called_once()

    def test_legacy_cli_missing_export_path_remains_an_error_without_new_protocol_fields(self):
        result = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(SOURCE / 'tools/blender/gg_blender_mcp.py'),
                                 'export_glb', '--args', '{}'], capture_output=True,
                                text=True, encoding='utf-8', timeout=5, cwd=PROJECT, env=self.env)
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertEqual(payload['error'], 'BLENDER_EXPORT_PATH_EMPTY')
        self.assertNotIn('resultType', payload)
        self.assertNotIn('inputRequests', payload)
        self.sidecar.assert_not_called()


if __name__ == '__main__':
    unittest.main()
