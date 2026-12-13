"""Public fixed task cases, actual native read/CLI returns, honest token gap."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from backend import flow_operator as flow,tool_recipe as recipe,workbench_registry as registry
from backend.flow_read_recovery import PUBLIC_READ_ERRORS
from backend.test_artifact_budget import ArtifactBudget
import tests.test_tool_recipe_recovery as native_fixture

ROOT=Path(__file__).resolve().parents[1]


class CatalogEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        temporary=self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-catalog-case-'))
        self.budget=self.stack.enter_context(ArtifactBudget(Path(temporary)))
        self.path=self.budget.path/'jobs.json'
        self.path.write_text(json.dumps({'schema':'gg.tool-recipe.job-table.v1','rows':[
            {'id':'fel-å','state':'FAILED','ok':False,'raw_output':'excluded original long text'},
            {'id':'ready-one','state':'READY','ok':True},
            {'id':'invalid-one','state':'FAILED','ok':'false'}]},ensure_ascii=False),encoding='utf-8')

    def tearDown(self):self.budget.check_budget()

    def cli(self,*args):
        child=subprocess.run([sys.executable,'-X','utf8','-B','-m','backend.tool_recipe',*map(str,args)],
            cwd=ROOT,input=b'',capture_output=True,timeout=12)
        self.assertEqual(child.stderr,b'',child.stderr[-500:])
        return child.returncode,json.loads(child.stdout)

    def test_bilingual_normal_cli_binds_same_namespace_document_and_real_projected_result(self):
        observed=[]
        for task in ('misslyckade jobb','failed jobs'):
            code,value=self.cli('catalog-evaluate',task,'--input',self.path)
            self.assertEqual(code,3)
            self.assertEqual(value['task'],task)
            self.assertEqual(value['selected_namespace'],'flow/jobs')
            self.assertEqual(value['example']['scope'],'LOCAL_TABLE_ONLY_NOT_NATIVE_FLOW')
            self.assertTrue(value['example']['functional_check_passed'])
            self.assertEqual(value['state'],'PARTIAL')
            self.assertEqual(value['result']['included_rows'],1)
            self.assertEqual(value['result']['excluded']['state_not_selected'],1)
            self.assertEqual(value['result']['excluded']['invalid_record'],1)
            self.assertEqual(value['result']['records'][0]['id'],'fel-å')
            self.assertNotIn('raw_output',value['result']['records'][0])
            row=value['selected']
            for key in ('platform','installation','input','resources','documentation','verified_function','runnable_example'):
                self.assertIn(key,row)
            self.assertEqual(row['verified_function']['runtime'],'NOT_VERIFIED')
            doc=row['documentation']
            self.assertTrue(doc['retrieved_at'])
            self.assertEqual(doc['source']['source_sha256'],hashlib.sha256((ROOT/doc['source']['path']).read_bytes()).hexdigest())
            self.assertEqual(doc['library_version']['loaded'],'UNKNOWN')
            m=value['measurements']['returned_result']
            self.assertEqual(m['utf8_bytes'],len(recipe.encoded(value['result'])))
            self.assertEqual(m['unicode_codepoints'],len(recipe.encoded(value['result']).decode('utf-8')))
            self.assertIsNone(m['model_tokens']['count'])
            self.assertEqual(value['measurements']['token_criterion'],'NOT_VERIFIED_OFFLINE_TOKENIZER_REQUIRED')
            self.assertEqual(len(m['model_tokens']['dependency_plan']),3)
            self.assertFalse(value['example']['whole_user_goal_verified'])
            observed.append(value['result']['records'])
        self.assertEqual(observed[0],observed[1])

    def test_native_readonly_refusal_is_real_negative_example_not_a_successful_export(self):
        code,value=self.cli('catalog-evaluate','exportera glb','--timeout','3')
        self.assertEqual(code,3)
        self.assertEqual(value['selected_namespace'],'blender/export_glb')
        self.assertEqual(value['example']['scope'],'NATIVE_READ_ONLY_ERROR_ONLY_NOT_EXPORT')
        self.assertTrue(value['example']['functional_check_passed'])
        self.assertEqual(value['result']['state'],'NATIVE_ERROR')
        self.assertEqual(value['result']['native_result']['_meta']['gg.permission']['restriction'],'READ_ONLY')
        self.assertEqual(value['selected']['documentation']['library_version']['declared'],'1.1.0')
        self.assertEqual(value['selected']['documentation']['library_version']['loaded'],'UNKNOWN')

    def test_missing_example_cannot_launch_a_declared_tool_or_claim_integration(self):
        with patch.object(socket,'create_connection',side_effect=AssertionError('NETWORK_FORBIDDEN')), \
             patch.object(subprocess,'Popen',side_effect=AssertionError('PROCESS_FORBIDDEN')):
            value=recipe.catalog_evaluate('inspect scene')
        self.assertEqual(value['state'],'PROPOSED')
        self.assertEqual(value['native_call_state'],'NOT_ATTEMPTED')
        self.assertEqual(value['selected']['runnable_example']['status'],'MISSING_RUNNABLE_EXAMPLE')
        self.assertIsNone(value['result'])
        self.assertEqual(value['selected']['verified_function']['runtime'],'NOT_VERIFIED')

    def test_an_api_json_error_is_not_a_passing_functional_case_or_no_execution_claim(self):
        self.path.write_text('{"schema":"wrong","rows":[]}',encoding='utf-8')
        code,value=self.cli('catalog-evaluate','failed jobs','--input',self.path)
        self.assertEqual(code,2)
        self.assertEqual(value['state'],'ERROR')
        self.assertEqual(value['reason'],'FIXED_EXAMPLE_DID_NOT_PASS')
        self.assertFalse(value['example']['functional_check_passed'])
        self.assertEqual(value['result']['state'],'ERROR')
        self.assertNotIn('executed',value)

    def test_unavailable_tokenizer_metadata_retains_actual_case_and_unknown_measurement(self):
        with patch('importlib.metadata.version',side_effect=OSError('Owned unavailable metadata')):
            value=recipe.catalog_evaluate('failed jobs',path=self.path)
        self.assertTrue(value['example']['functional_check_passed'])
        self.assertEqual(value['result']['included_rows'],1)
        measurement=value['measurements']['returned_result']['model_tokens']
        self.assertIsNone(measurement['count'])
        self.assertTrue(all(x['status']=='METADATA_UNAVAILABLE' for x in measurement['installed_packages'].values()))
        self.assertEqual(value['state'],'PARTIAL')

    def test_explicit_offline_encoding_completes_same_bilingual_frozen_task_measurement(self):
        for task in ('misslyckade jobb','failed jobs'):
            code,value=self.cli('catalog-evaluate',task,'--input',self.path,'--encoding','o200k_base')
            self.assertEqual(code,0)
            self.assertEqual(value['state'],'EVALUATED')
            self.assertTrue(value['example']['functional_check_passed'])
            for key,raw in [('selected_metadata',recipe.encoded(value['selected'])),('returned_result',recipe.encoded(value['result']))]:
                measured=value['measurements'][key]['encoding_tokens']
                self.assertEqual(measured['status'],'VERIFIED_OFFLINE_ENCODING_COUNT')
                self.assertEqual(measured['encoding'],'o200k_base')
                self.assertGreater(measured['count'],0)
                self.assertEqual(measured['payload_sha256'],hashlib.sha256(raw).hexdigest())
                self.assertIsNone(value['measurements'][key]['model_tokens']['count'])
                self.assertEqual(measured['provider_usage'],'NOT_INFERRED')
            self.assertEqual(value['measurements']['token_criterion'],'VERIFIED_RAW_JSON_IN_EXPLICIT_ENCODING_NOT_PROVIDER_USAGE')


class NativeFlowCatalogEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.fixture=native_fixture.RecipeRecoveryTests(methodName='runTest')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)

    def call(self,selected=True,encoding=None):
        f=self.fixture
        if selected:f.select()
        f.store.control(f.run,'pause')
        changes=f.store.db.total_changes
        calls=[]
        def handler(action,payload,expected):
            self.assertEqual(action,'recover');self.assertIsNone(expected)
            calls.append((action,dict(payload)))
            request=dict(payload);view=request.pop('view','snapshot')
            try:return f.recovery.read(view,request,client_id=f.server.client_id,public_reader=f.service.assistant_read_view)
            except ValueError as error:
                code=str(error)
                raise flow.FlowOperatorError(code if code in PUBLIC_READ_ERRORS else 'FLOW_READ_FAILED')
        extra=[]
        env=f.env()
        if encoding:
            from backend.tool_catalog_tokenizer import vocabulary_path,VOCABULARY_SHA256
            data=vocabulary_path().read_bytes();self.assertEqual(hashlib.sha256(data).hexdigest(),VOCABULARY_SHA256)
            local=Path(env['GG_DESKTOP_DATA_ROOT'])/'tokenizers/o200k_base.tiktoken';local.parent.mkdir(parents=True,exist_ok=True);local.write_bytes(data)
            extra=['--encoding',encoding]
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(subprocess.run,[sys.executable,'-X','utf8','-B','-m','backend.tool_recipe',
                'catalog-evaluate','failed jobs','--run',f.run,'--recovered','--timeout','3',*extra],
                cwd=ROOT,env=env,input=b'',capture_output=True,timeout=10)
            deadline=time.monotonic()+11
            while not future.done() and time.monotonic()<deadline:
                f.server.drain(handler);time.sleep(.005)
            child=future.result(timeout=1)
        self.assertEqual(child.stderr.decode('utf-8').strip(),'OWNED_RECIPE_GUARD_OK')
        self.assertEqual(f.store.db.total_changes,changes)
        self.assertEqual(f.store.run(f.run)['calls'],0)
        self.assertTrue(all(f.store.job(job)['attempts']==0 for job in f.jobs))
        f.budget.check_budget()
        return child.returncode,json.loads(child.stdout),calls

    def test_public_cli_selected_native_pages_have_real_return_content_without_queue_or_provider_effects(self):
        code,value,calls=self.call()
        self.assertEqual(code,3)
        self.assertEqual(value['selected_namespace'],'flow/jobs')
        self.assertTrue(value['example']['functional_check_passed'])
        self.assertEqual(value['example']['scope'],'NATIVE_FLOW_READ_AND_FIXED_FILTER')
        self.assertEqual(value['example']['native_operations'],['flow/recover'])
        self.assertEqual(value['result']['inspected_rows'],205)
        self.assertEqual(value['result']['pages'],2)
        self.assertEqual(value['result']['excluded']['state_not_selected'],205)
        self.assertEqual({p['view'] for _,p in calls},{'snapshot','jobs'})
        self.assertIsNone(value['measurements']['returned_result']['model_tokens']['count'])

    def test_public_cli_missing_native_selection_retains_failure_instead_of_running_other_tool(self):
        code,value,calls=self.call(selected=False)
        self.assertEqual(code,2)
        self.assertFalse(value['example']['functional_check_passed'])
        self.assertEqual(value['result']['reason'],'RECIPE_FLOW_FLOW_READ_SELECTION_REQUIRED')
        self.assertEqual([a for a,_ in calls],['recover'])

    def test_same_native_flow_case_has_real_offline_tokens_without_provider_usage_or_network(self):
        code,value,calls=self.call(encoding='o200k_base')
        self.assertEqual(code,0)
        self.assertEqual(value['state'],'EVALUATED')
        self.assertEqual(value['result']['inspected_rows'],205)
        self.assertEqual(value['result']['pages'],2)
        measured=value['measurements']['returned_result']
        self.assertEqual(measured['encoding_tokens']['status'],'VERIFIED_OFFLINE_ENCODING_COUNT')
        self.assertGreater(measured['encoding_tokens']['count'],0)
        self.assertEqual(measured['encoding_tokens']['provider_usage'],'NOT_INFERRED')
        self.assertIsNone(measured['model_tokens']['count'])
        self.assertEqual({p['view'] for _,p in calls},{'snapshot','jobs'})


if __name__=='__main__':unittest.main()
