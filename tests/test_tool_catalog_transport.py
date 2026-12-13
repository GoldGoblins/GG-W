"""Real owned stdio peers, no Blender, desktop input, network or providers."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget
from backend.tool_catalog_transport import StdioToolSession, ToolInputCall
from backend.workbench_registry import McpToolCatalogCache

PEER = r'''
import json,sys,time
version=1
effects=0
calls=0
subscription=None
def send(value):
 print(json.dumps(value),flush=True)
for line in sys.stdin:
 request=json.loads(line);method=request['method'];params=request['params'];ident=request['id'];calls+=1
 result={'resultType':'complete'}
 if method=='server/discover':
  result.update(supportedVersions=['2026-07-28'],capabilities={'tools':{'listChanged':True}},_meta={'io.modelcontextprotocol/serverInfo':{'name':'owned-stdio-peer','version':'1'}})
 elif method=='subscriptions/listen':
  assert params['notifications']=={'toolsListChanged':True}
  subscription=ident
  send({'jsonrpc':'2.0','method':'notifications/subscriptions/acknowledged','params':{'_meta':{'io.modelcontextprotocol/subscriptionId':subscription},'notifications':{'toolsListChanged':True}}})
  continue
 elif method=='tools/list':
  result.update(tools=[{'name':'choice-v'+str(version),'inputSchema':{'type':'object'}}],ttlMs=300000,cacheScope='private')
 elif method=='fixture/change':
  version+=1
  send({'jsonrpc':'2.0','method':'notifications/tools/list_changed','params':{'_meta':{'io.modelcontextprotocol/subscriptionId':subscription}}})
 elif method=='fixture/foreign-notice':
  send({'jsonrpc':'2.0','method':'notifications/tools/list_changed','params':{'_meta':{'io.modelcontextprotocol/subscriptionId':subscription+1}}})
 elif method=='fixture/end-subscription':
  send({'jsonrpc':'2.0','id':subscription,'result':{'resultType':'complete','_meta':{'io.modelcontextprotocol/subscriptionId':subscription}}})
 elif method=='tools/call':
  assert params['name']=='choice' and params['arguments']=={'seed':'original'}
  if 'inputResponses' not in params:
   result={'resultType':'input_required','inputRequests':{'choice':{'method':'elicitation/create','params':{'mode':'form','requestedSchema':{'type':'object'}}}},'requestState':{'binding':'own-1'}}
  else:
   assert params['requestState']=={'binding':'own-1'}
   assert params['inputResponses']=={'choice':{'action':'accept','content':{'value':'selected'}}}
   effects+=1
   result.update(content=[{'type':'text','text':'chosen'}],effects=effects)
 elif method=='fixture/count':result.update(calls=calls,effects=effects)
 elif method=='fixture/hang':time.sleep(20)
 elif method=='fixture/foreign':ident+=1
 elif method=='fixture/flood':
  print('x'*20000,flush=True);continue
 elif method=='fixture/duplicate':
  print('{"jsonrpc":"2.0","id":'+str(ident)+',"result":{},"result":{}}',flush=True);continue
 send({'jsonrpc':'2.0','id':ident,'result':result})
'''


class CatalogStdioTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        temporary=self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-tool-stdio-'))
        self.budget=self.stack.enter_context(ArtifactBudget(Path(temporary)))
        self.script=self.budget.path/'peer.py';self.script.write_text(PEER,encoding='utf-8')
        self.sessions=[]

    def tearDown(self):
        for session in self.sessions:
            session.close()
            if session.process is not None:
                self.assertIsNotNone(session.process.poll())
                self.assertFalse(session.reader and session.reader.is_alive())
                self.assertFalse(session.writer and session.writer.is_alive())
        self.budget.check_budget()

    def session(self,**limits):
        session=StdioToolSession([sys.executable,'-X','utf8','-B',str(self.script)],cwd=self.budget.path,
            pins={self.script:hashlib.sha256(self.script.read_bytes()).hexdigest()},**limits)
        self.sessions.append(session)
        return self.stack.enter_context(session)

    def cache(self,session):
        cache=McpToolCatalogCache(session.request,poll_notifications=session.poll_notifications,
                                  subscribe_tools=session.subscribe_tools)
        session.notification_handler=cache.invalidate
        return cache

    def test_same_owned_process_reuses_metadata_and_live_notice_invalidates_before_next_read(self):
        session=self.session();cache=self.cache(session)
        before=cache.read('owned-one');pid=session.process.pid
        self.assertEqual(cache.read('owned-one')['transport_calls'],0)
        session.request('fixture/change',{})
        after=cache.read('owned-one')
        self.assertNotEqual(before['revision'],after['revision'])
        self.assertEqual(session.process.pid,pid)
        self.assertEqual(after['cache'],'MISS')
        self.assertEqual(after['tools'][0]['name'],'choice-v2')
        self.assertEqual(before['transport_calls'],3)
        self.assertEqual(after['transport_calls'],2)
        self.assertEqual(after['notification_transport'],'ACKNOWLEDGED_STDIO_SUBSCRIPTION')
        self.assertEqual(after['message_transport'],'BOUND_PASSIVE_STDIO')

    def test_foreign_subscription_cannot_invalidate_or_masquerade_as_current_notice(self):
        session=self.session();cache=self.cache(session);cache.read('one')
        generation=cache._generation
        with self.assertRaisesRegex(ValueError,'SUBSCRIPTION_MISMATCH'):
            session.request('fixture/foreign-notice',{})
        self.assertEqual(cache._generation,generation)
        with self.assertRaisesRegex(ValueError,'SESSION_CLOSED'):cache.read('one')
        self.assertIsNone(cache._entry)

    def test_graceful_subscription_end_discards_cache_and_never_automatically_reopens(self):
        session=self.session();cache=self.cache(session);cache.read('one')
        with self.assertRaisesRegex(ValueError,'SUBSCRIPTION_CLOSED'):
            session.request('fixture/end-subscription',{})
        self.assertIsNone(cache._entry)
        with self.assertRaisesRegex(ValueError,'SESSION_CLOSED'):cache.read('one')
        self.assertIsNotNone(session.process.poll())

    def test_subscription_requires_first_matching_ack_and_does_not_invent_filter_support(self):
        bad_order=PEER.replace("'method':'notifications/subscriptions/acknowledged'","'method':'notifications/tools/list_changed'",1)
        self.script.write_text(bad_order,encoding='utf-8')
        session=self.session();cache=self.cache(session)
        with self.assertRaisesRegex(ValueError,'UNADVERTISED_NOTIFICATION'):cache.read('one')
        self.assertIsNone(cache._entry)
        missing_filter=PEER.replace("'notifications':{'toolsListChanged':True}}})","'notifications':{}}})",1)
        self.script.write_text(missing_filter,encoding='utf-8')
        session=self.session();cache=self.cache(session)
        self.assertEqual(cache.read('two')['notification_transport'],'SUBSCRIPTION_FILTER_NOT_ACCEPTED')
        with self.assertRaisesRegex(ValueError,'UNADVERTISED_NOTIFICATION'):
            session.request('fixture/change',{})

    def test_subscription_ack_wait_is_inside_the_same_finite_deadline(self):
        self.script.write_text(PEER.replace('subscription=ident','subscription=ident\n  time.sleep(20)',1),encoding='utf-8')
        session=self.session(timeout=.25);cache=self.cache(session)
        with self.assertRaisesRegex(ValueError,'TIMEOUT'):cache.read('one')
        self.assertIsNone(cache._entry)
        self.assertIsNotNone(session.process.poll())

    def test_one_stale_cursor_restart_keeps_same_subscription_and_actual_call_count(self):
        paged=PEER.replace('effects=0','effects=0\nstaled=False',1).replace(
            "  result.update(tools=[{'name':'choice-v'+str(version),'inputSchema':{'type':'object'}}],ttlMs=300000,cacheScope='private')",
            """  if 'cursor' not in params:
   result.update(tools=[{'name':'first','inputSchema':{}}],nextCursor='next',ttlMs=300000,cacheScope='private')
  elif not staled:
   staled=True
   send({'jsonrpc':'2.0','id':ident,'error':{'code':-32602,'message':'stale cursor'}})
   continue
  else:
   result.update(tools=[{'name':'second','inputSchema':{}}],ttlMs=300000,cacheScope='private')""",1)
        self.script.write_text(paged,encoding='utf-8')
        session=self.session();cache=self.cache(session);result=cache.read('one')
        self.assertEqual(result['cursor_restarts'],1)
        self.assertEqual(result['transport_calls'],7)
        self.assertEqual(session.request('fixture/count',{})['calls'],8)
        self.assertEqual([row['name'] for row in result['tools']],['first','second'])

    def test_input_required_keeps_original_call_state_and_has_one_terminal_execution(self):
        session=self.session(capabilities={'elicitation':{'form':{}}})
        arguments={'seed':'original'}
        call=ToolInputCall(session.request,'choice',arguments,identity='own-context')
        arguments['seed']='later unrelated edit'
        first=call.start()
        self.assertEqual(first['resultType'],'input_required')
        self.assertEqual(session.request('fixture/count',{})['effects'],0)
        first['requestState']['binding']='caller-edited returned snapshot'
        complete=call.continue_with({'choice':{'action':'accept','content':{'value':'selected'}}},identity='own-context')
        self.assertEqual(complete['resultType'],'complete')
        self.assertEqual(complete['effects'],1)
        with self.assertRaisesRegex(ValueError,'NOT_PENDING'):
            call.continue_with({},identity='own-context')
        self.assertEqual(session.request('fixture/count',{})['effects'],1)

    def test_wrong_input_keys_and_changed_context_send_no_continuation(self):
        session=self.session();call=ToolInputCall(session.request,'choice',{'seed':'original'},identity='one')
        call.start()
        count=session.request('fixture/count',{})['calls']
        with self.assertRaisesRegex(ValueError,'RESPONSES_INVALID'):
            call.continue_with({'foreign':{}},identity='one')
        with self.assertRaisesRegex(ValueError,'CONTEXT_CHANGED'):
            call.continue_with({'choice':{}},identity='two')
        self.assertEqual(session.request('fixture/count',{})['calls'],count+1)
        self.assertEqual(session.request('fixture/count',{})['effects'],0)

    def test_timeout_closes_owned_process_and_does_not_allow_replay(self):
        session=self.session(timeout=.25)
        with self.assertRaisesRegex(ValueError,'TIMEOUT'):
            session.request('fixture/hang',{})
        self.assertIsNotNone(session.process.poll())
        with self.assertRaisesRegex(ValueError,'SESSION_CLOSED'):
            session.request('fixture/hang',{})

    def test_blocked_pipe_input_also_obeys_total_deadline(self):
        self.script.write_text('import time\ntime.sleep(20)\n',encoding='utf-8')
        session=self.session(timeout=.25)
        with self.assertRaisesRegex(ValueError,'TIMEOUT'):
            session.request('fixture/large',{'content':'x'*60000})
        self.assertIsNotNone(session.process.poll())
        self.assertFalse(session.writer.is_alive())

    def test_changed_source_before_metadata_cache_hit_discards_cached_result(self):
        session=self.session();cache=self.cache(session);cache.read('one')
        self.script.write_text(PEER+'\n# newer source\n',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):
            cache.read('one')
        self.assertIsNone(cache._entry)
        self.assertIsNotNone(session.process.poll())

    def test_duplicate_field_and_foreign_reply_permanently_stop_input(self):
        for method,reason in [('fixture/foreign','RESPONSE_MISMATCH'),('fixture/duplicate','DUPLICATE_FIELD')]:
            with self.subTest(method=method):
                session=self.session()
                with self.assertRaisesRegex(ValueError,reason):session.request(method,{})
                self.assertIsNotNone(session.process.poll())

    def test_output_budget_does_not_become_a_successful_partial_response(self):
        session=self.session(max_bytes=4096)
        with self.assertRaisesRegex(ValueError,'BYTE_LIMIT'):
            session.request('fixture/flood',{})
        self.assertIsNotNone(session.process.poll())


if __name__=='__main__':unittest.main()
