"""Public recipe consumer with owned stdio peers, not direct call-class tests."""
from __future__ import annotations

from contextlib import ExitStack,contextmanager,redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget
from backend.tool_catalog_transport import StdioToolSession
from backend import tool_recipe as recipe
from tests.test_tool_catalog_transport import PEER

ROOT=Path(__file__).resolve().parents[1]
ANSWER={'choice':{'action':'accept','content':{'value':'selected'}}}


class PublicMcpRecipeTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        temporary=self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-mcp-recipe-'))
        self.budget=self.stack.enter_context(ArtifactBudget(Path(temporary)))
        self.script=self.budget.path/'peer.py'
        peer=PEER.replace("params['name']=='choice' and params['arguments']=={'seed':'original'}",
                          "params['name']=='inspect' and params['arguments']=={'name':'original'}")
        peer=peer.replace("'name':'choice-v'+str(version)","'name':'inspect'")
        self.script.write_text(peer,encoding='utf-8')
        self.sessions=[];self.requests=[];self.pointer=['one-current-private-selection']
        self.stack.enter_context(patch.object(recipe,'_mcp_task_pointer',side_effect=lambda:self.pointer[0]))
        self.stack.enter_context(patch('backend.workbench_registry.tool_command_reference',side_effect=self.reference))
        self.stack.enter_context(patch.object(recipe,'_blender_recipe_session',self.session))

    def reference(self,adapter,operation):
        if adapter!='blender' or operation!='inspect':raise ValueError('TOOL_COMMAND_UNREGISTERED')
        return {'adapter':'blender','operation':operation,'path':'tools/blender/gg_blender_mcp.py',
                'source_sha256':hashlib.sha256(self.script.read_bytes()).hexdigest()}

    @contextmanager
    def session(self,*,timeout=10,capabilities=None):
        revision=hashlib.sha256(self.script.read_bytes()).hexdigest()
        with StdioToolSession([sys.executable,'-X','utf8','-B',str(self.script)],cwd=self.budget.path,
              pins={self.script:revision},timeout=timeout,capabilities=capabilities) as session:
            self.sessions.append(session)
            original=session.request
            def observed(method,params):
                self.requests.append((method,json.loads(json.dumps(params))))
                return original(method,params)
            session.request=observed
            yield session,revision

    def tearDown(self):
        for session in self.sessions:
            session.close()
            self.assertIsNotNone(session.process.poll())
            self.assertFalse(session.reader.is_alive())
            self.assertFalse(session._deadline_timer.is_alive())
            self.assertFalse(session.writer and session.writer.is_alive())
        self.budget.check_budget()

    def test_public_cli_displays_input_and_consumes_explicit_response_in_same_frozen_call(self):
        responses=self.budget.path/'responses.json';responses.write_text(json.dumps([ANSWER]),encoding='utf-8')
        output=io.StringIO()
        with redirect_stdout(output):
            code=recipe.main(['blender-call','inspect','--arguments','{"name":"original"}',
                              '--responses',str(responses),'--timeout','3'])
        rows=[json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(code,0)
        self.assertEqual([row['state'] for row in rows],['INPUT_REQUIRED','RESPONSE_COMPLETE'])
        self.assertNotIn('requestState',json.dumps(rows[0]))
        self.assertEqual(rows[1]['native_result']['effects'],1)
        self.assertEqual(rows[1]['native_restriction'],'READ_ONLY')
        self.assertEqual(rows[1]['action_authority'],'NONE')
        self.assertEqual(rows[1]['unused_input_responses'],0)
        self.assertEqual(len(self.sessions),1)
        calls=[params for method,params in self.requests if method=='tools/call']
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0],{'name':'inspect','arguments':{'name':'original'}})
        self.assertEqual(calls[1]['name'],calls[0]['name'])
        self.assertEqual(calls[1]['arguments'],calls[0]['arguments'])
        self.assertEqual(calls[1]['inputResponses'],ANSWER)
        self.assertEqual(calls[1]['requestState'],{'binding':'own-1'})

    def test_public_api_without_answer_stays_incomplete_and_closes_its_only_session(self):
        result=recipe.blender_tool_call('inspect',{'name':'original'})
        self.assertEqual(result['state'],'INPUT_REQUIRED')
        self.assertFalse(result['continued'])
        self.assertNotIn('requestState',json.dumps(result))
        self.assertEqual(sum(m=='tools/call' for m,_ in self.requests),1)
        self.assertIsNotNone(self.sessions[0].process.poll())

    def test_public_cli_error_after_native_call_does_not_claim_unexecuted_or_replay(self):
        responses=self.budget.path/'responses.json';responses.write_text(json.dumps([ANSWER]),encoding='utf-8')
        pointer=self.pointer
        class Output(io.StringIO):
            def write(self,text):
                result=super().write(text)
                if '"INPUT_REQUIRED"' in text:pointer[0]='changed-after-native-request'
                return result
        output=Output()
        with redirect_stdout(output):
            code=recipe.main(['blender-call','inspect','--arguments','{"name":"original"}',
                              '--responses',str(responses),'--timeout','3'])
        rows=[json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(code,2)
        self.assertEqual(rows[0]['state'],'INPUT_REQUIRED')
        self.assertEqual(rows[-1]['reason'],'TOOL_INPUT_CONTEXT_CHANGED')
        self.assertNotIn('executed',rows[-1])
        self.assertEqual(rows[-1]['native_call_state'],'UNKNOWN')
        self.assertFalse(rows[-1]['automatic_replay'])
        self.assertEqual(len(self.sessions),1)
        self.assertEqual(sum(m=='tools/call' for m,_ in self.requests),1)

    def test_callback_cannot_change_original_arguments_or_opaque_state(self):
        original={'name':'original'}
        def answer(card):
            original['name']='later-changed'
            card['input_requests'].clear()
            return ANSWER
        result=recipe.blender_tool_call('inspect',original,respond=answer)
        self.assertEqual(result['native_result']['effects'],1)
        self.assertTrue(result['continued'])

    def test_changed_task_context_after_display_prevents_any_continuation(self):
        def answer(_):
            self.pointer[0]='different-task-selection'
            return ANSWER
        with self.assertRaisesRegex(ValueError,'CONTEXT_CHANGED'):
            recipe.blender_tool_call('inspect',{'name':'original'},respond=answer)
        self.assertEqual(sum(m=='tools/call' for m,_ in self.requests),1)

    def test_changed_native_source_after_display_prevents_any_continuation(self):
        def answer(_):
            self.script.write_text(self.script.read_text(encoding='utf-8')+'\n# changed\n',encoding='utf-8')
            return ANSWER
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):
            recipe.blender_tool_call('inspect',{'name':'original'},respond=answer)
        self.assertEqual(sum(m=='tools/call' for m,_ in self.requests),1)

    def test_owned_transport_expires_while_caller_has_not_supplied_input(self):
        def late_answer(_):
            # The display/input callback is caller-owned. Its delayed answer
            # must not leave the selected server alive beyond its deadline.
            time.sleep(.65)
            self.assertIsNotNone(self.sessions[0].process.poll())
            return ANSWER
        with self.assertRaisesRegex(ValueError,'TIMEOUT'):
            recipe.blender_tool_call('inspect',{'name':'original'},respond=late_answer,timeout=.25)
        self.assertEqual(sum(m=='tools/call' for m,_ in self.requests),1)

    def test_cli_duplicate_answer_data_and_unregistered_target_start_no_process(self):
        bad=self.budget.path/'bad.json';bad.write_text('[{"choice":{},"choice":{}}]',encoding='utf-8')
        output=io.StringIO()
        with redirect_stdout(output):
            code=recipe.main(['blender-call','inspect','--responses',str(bad)])
        self.assertEqual(code,2)
        self.assertEqual(json.loads(output.getvalue())['reason'],'TOOL_INPUT_JSON_INVALID')
        with self.assertRaisesRegex(ValueError,'UNREGISTERED'):
            recipe.blender_tool_call('arbitrary_process',{})
        self.assertEqual(self.sessions,[])


class ActualBundledMcpRecipeTests(unittest.TestCase):
    def test_public_cli_preserves_native_readonly_refusal_without_blender_sidecar_or_export(self):
        child=subprocess.run([sys.executable,'-X','utf8','-B','-m','backend.tool_recipe','blender-call',
             'export_glb','--arguments','{}','--timeout','5'],cwd=ROOT,input=b'',capture_output=True,timeout=10)
        self.assertEqual(child.returncode,2,child.stderr[-500:])
        result=json.loads(child.stdout)
        self.assertEqual(result['state'],'NATIVE_ERROR')
        native=result['native_result']
        self.assertTrue(native['isError'])
        payload=json.loads(native['content'][0]['text'])
        self.assertEqual(payload['error'],'BLENDER_READ_ONLY_CHANGE_BLOCKED')
        self.assertEqual(payload['permission']['restriction'],'READ_ONLY')
        self.assertEqual(payload['permission']['action_authority'],'NONE')
        self.assertEqual(result['rounds'],1)
        self.assertFalse(result['continued'])


if __name__=='__main__':unittest.main()
