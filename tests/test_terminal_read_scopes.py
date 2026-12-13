"""Offline CLI read contracts; no user database, profiles or node startup."""
import contextlib,io,json,os,unittest
from pathlib import Path
from unittest.mock import patch
from backend import terminal_cli as cli,gg_protocol_setup as setup,workbench_registry as registry

ROOT=Path(os.environ['GG_TERMINAL_SCOPE_SOURCE_ROOT'])


class TerminalReadScopeTests(unittest.TestCase):
    def call(self, words):
        output,error=io.StringIO(),io.StringIO()
        with patch('backend.omni_assets.bootstrap',side_effect=AssertionError('storage bootstrap')),contextlib.redirect_stdout(output),contextlib.redirect_stderr(error):
            code=cli.main(words,service_factory=lambda:self.fail('service constructed'))
        return code,output.getvalue(),error.getvalue()

    def test_device_plan_real_handler_avoids_constructor_and_preserves_types(self):
        hardware={'logical_cpus':8,'available_bytes':8*1024**3}
        observations=[]
        for json_mode in (False,True):
            with self.subTest(json=json_mode),patch('backend.gg_node_device_plan.device_snapshot',return_value=hardware):
                code,text,error=self.call((['--json'] if json_mode else [])+['--command','protocol.device_plan role=LIGHT'])
            self.assertEqual((code,error),(0,''))
            value=json.loads(text)
            self.assertEqual(value['schema'],'gg.node.device-plan.v1')
            self.assertEqual(value['role'],'LIGHT')
            self.assertEqual(value['device'],hardware)
            self.assertIs(value['limits_applied'],False)
            self.assertIs(value['consensus_membership_granted'],False)
            observations.append(value)
        self.assertEqual(observations[0],observations[1])

    def test_offline_review_modes_are_rejected_before_handler_or_service(self):
        for command in ('protocol.device_plan','protocol.genesis_review','protocol.bootstrap_review'):
            for mode in ('--foreground','--interactive','--tui'):
                with self.subTest(command=command,mode=mode),patch.object(setup,'dispatch',side_effect=AssertionError('handler called')):
                    code,text,error=self.call(['--json','--command',command,mode])
                self.assertNotEqual(code,0)
                self.assertNotIn('Traceback',text+error)

    def test_new_read_variants_retain_legacy_once_route(self):
        from types import SimpleNamespace
        for operation in ('protocol.device_plan','protocol.genesis_review','protocol.bootstrap_review'):
            calls=[]
            service=SimpleNamespace(dispatch=lambda command,args:calls.append((command,args)) or {'state':'LEGACY_RESULT'},
                                    close=lambda:calls.append('closed'))
            output=io.StringIO()
            with contextlib.redirect_stdout(output),patch.object(setup,'dispatch',side_effect=AssertionError('new bypass ran')):
                code=cli.main(['--json','--once','--command',operation],service_factory=lambda:service)
            self.assertEqual(code,0)
            self.assertEqual(json.loads(output.getvalue()),{'state':'LEGACY_RESULT'})
            self.assertEqual(calls,[(operation,{}),'closed'])

    def test_review_argument_sets_rejected_before_provisioning(self):
        for command in ('protocol.genesis_review','protocol.bootstrap_review'):
            for arguments in ({},{'path':'public','profile':'secret-target'},[],None):
                with self.subTest(command=command,args=arguments),patch.object(setup,'_module',side_effect=AssertionError('provisioning reached')):
                    with self.assertRaisesRegex(ValueError,'GG_PROTOCOL_COMMAND'):
                        setup.dispatch(None,command,arguments)

    def test_review_reuses_existing_public_file_and_native_validation(self):
        from types import SimpleNamespace
        pin={'fixture':'public-pin'}
        for command in ('protocol.genesis_review','protocol.bootstrap_review'):
            calls=[]
            provisioning=SimpleNamespace(validate_pin_native=lambda value:calls.append(('pin',value)),
                validate_bootstrap=lambda value:calls.append(('bootstrap',value)) or {'pin':pin})
            with patch.object(setup,'_module',return_value=provisioning),patch.object(setup,'read_public',return_value=pin),patch.object(setup.protocol,'validate_pin',return_value=pin),patch.object(setup,'_summary',return_value={'fixture':'public-review'}):
                code,text,error=self.call(['--json','--command',command+' path=public'])
            self.assertEqual((code,error),(0,''))
            self.assertEqual(len(calls),1)
            self.assertEqual(calls[0][0],'pin' if command.endswith('genesis_review') else 'bootstrap')
            self.assertEqual(json.loads(text)['fixture'],'public-review')

    def test_catalog_reviews_are_metadata_and_never_action_authority(self):
        result=registry.tool_adapter_catalog(repo_root=ROOT)
        terminal=next(a for a in result['adapters'] if a['id']=='terminal')
        self.assertEqual(terminal['status'],'DESCRIBED')
        self.assertEqual(terminal['unknown'],[])
        self.assertGreater(len(terminal['operations']),250)
        self.assertEqual(result['action_authority'],'NONE')
        rows={r['operation']:r for r in terminal['operations']}
        for operation in ('protocol.device_plan','protocol.genesis_review','protocol.bootstrap_review',
                          'protocol.recovery_review','protocol.account_verify','protocol.receipt_verify'):
            self.assertTrue(rows[operation]['read_only'])
            self.assertFalse(rows[operation]['read_variant']['requires_initialized_service'])
            self.assertEqual(rows[operation]['action_authority'],'NONE')
            self.assertEqual(rows[operation]['execution'],'NOT_AVAILABLE')
            self.assertIn('--json --command',rows[operation]['example'])
        self.assertFalse(rows['protocol.device_measure']['read_only'])
        self.assertFalse(rows['lan.status']['read_only'])

    def test_changed_review_source_revokes_read_metadata_and_example(self):
        from backend import tool_adapter_scope as scope
        from copy import deepcopy
        catalog=registry.tool_adapter_catalog(repo_root=ROOT)
        for changed in ('backend/gg_protocol_setup.py','backend/gg_financial_protocol.py',
                        'support/gg-consensus/native_protocol_provisioning.go'):
            with self.subTest(source=changed):
                actual=registry._ToolDefinitions(ROOT)
                class ChangedReader:
                    def source(self,path):
                        value=dict(actual.source(path))
                        if path==changed:value['source_sha256']='0'*64
                        return value
                row=deepcopy(next(r for r in catalog['operations'] if r['operation']=='protocol.device_plan'))
                self.assertTrue(row['read_only'])
                scope._apply_terminal_review(ChangedReader(),row)
                self.assertEqual(row['effect'],'UNKNOWN')
                self.assertFalse(row['read_only'])
                self.assertIsNone(row['read_variant'])
                self.assertNotIn('example',row)
                self.assertEqual(row['action_authority'],'NONE')

    def test_unavailable_review_source_never_exposes_error_or_inherits_read(self):
        from backend import tool_adapter_scope as scope
        class MissingReader:
            def source(self,path):raise OSError('private diagnostic should stay private')
        row={'operation':'protocol.device_plan','action_authority':'NONE','read_only':False}
        scope._apply_terminal_review(MissingReader(),row)
        self.assertEqual(row['effect'],'UNKNOWN')
        self.assertFalse(row['read_only'])
        self.assertNotIn('private diagnostic',json.dumps(row))

    def test_exact_native_review_sources_are_bounded_digests_not_python_declarations(self):
        reader=registry._ToolDefinitions(ROOT)
        with patch.object(reader.ast,'parse',side_effect=AssertionError('Go is not Python')):
            value=reader.source('support/gg-consensus/main.go')
        self.assertTrue(value['raw_review_only'])
        self.assertEqual(value['definitions'],{})
        self.assertEqual(value['imports'],{})
        self.assertEqual(value['tree'].body,[])
        with self.assertRaisesRegex(ValueError,'TOOL_SOURCE_INVALID'):
            reader.source('support/gg-consensus/not-reviewed.go')
