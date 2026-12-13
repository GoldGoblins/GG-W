"""Durable created-job CLI interruption, without running a worker."""
import contextlib,io,json,os,runpy,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from backend.test_artifact_budget import ArtifactBudget
ROOT=Path(os.environ.get('GG_CLI_CONTRACT_SOURCE_ROOT',Path(__file__).resolve().parents[1]))
RECORDED=[]
class OwnedCreatorInterruptTests(unittest.TestCase):
 def call(self,entry,mode,*,detached=False):
  with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget,contextlib.ExitStack() as stack:
   stack.enter_context(patch.object(sys,'path',list(sys.path)))
   module=runpy.run_path(str(ROOT/entry),run_name='owned_creator_contract')
   jobs=module['game_workflow_jobs'] if entry=='gg-game-workflows' else module['research_jobs']
   calls={'start':0,'status':0,'cancel':0};state={'status':'QUEUED','job_id':'owned-created-job'}
   def start(*args,**kwargs):
    calls['start']+=1
    if mode=='create_interrupt':raise KeyboardInterrupt
    if mode=='create_eof':raise EOFError
    return {'status':'ERROR','reason':'OWNED_RUNTIME_ERROR'} if mode=='error' else dict(state)
   def status(*args,**kwargs):
    calls['status']+=1
    if mode=='complete':return {**state,'status':'COMPLETE','result':{'status':'READY','ok':True}}
    if mode=='transition' and calls['status']==1:return {**state,'status':'RUNNING'}
    raise KeyboardInterrupt
   def cancel(*args,**kwargs):calls['cancel']+=1;raise AssertionError('No implicit cancel is permitted')
   def sleep(_):
    if mode=='wait_interrupt':raise KeyboardInterrupt
   args=(['--no-wait'] if detached else [])+['scout-collections','owned-input'] if entry=='gg-game-workflows' else ['analyze','owned-input']+([] if detached else ['--wait'])
   out=io.StringIO();err=io.StringIO();inp=io.StringIO('not a command or approval')
   with patch.object(jobs,'start',side_effect=start),patch.object(jobs,'status',side_effect=status),patch.object(jobs,'cancel',side_effect=cancel),patch.object(module['time'],'sleep',side_effect=sleep),patch.object(sys,'argv',[entry,*args]),patch.object(sys,'stdin',inp),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
    code=module['main']()
   value=json.loads(out.getvalue());self.assertEqual(err.getvalue(),'');self.assertEqual(inp.tell(),0)
   self.assertEqual(calls['start'],1);self.assertEqual(calls['cancel'],0);budget.check_budget()
   return code,value,calls
 def interrupt(self,mode,reference):
  for entry in ('gg-game-workflows','gg-research'):
   with self.subTest(entry=entry):
    code,value,calls=self.call(entry,mode)
    RECORDED.append(value)
    self.assertEqual(code,130);self.assertEqual(value,{'status':'INTERRUPTED','reason':'CLI_WAIT_INTERRUPTED','job_id':reference,'completion_uncertain':True,'worker_cancel_requested':False})
    self.assertIs(type(value['completion_uncertain']),bool);self.assertIs(type(value['worker_cancel_requested']),bool)
    if mode=='transition':self.assertEqual(calls['status'],2)
 def test_owned_wait_interruption_retains_reference_without_cancel(self):self.interrupt('wait_interrupt','owned-created-job')
 def test_running_transition_does_not_assert_current_worker_state(self):self.interrupt('transition','owned-created-job')
 def test_uncertain_create_has_null_reference_without_retry(self):self.interrupt('create_interrupt',None)
 def test_create_eof_has_null_reference_without_retry(self):self.interrupt('create_eof',None)
 def test_explicit_detach_retains_original_queued_result(self):
  for entry in ('gg-game-workflows','gg-research'):
   with self.subTest(entry=entry):
    code,value,calls=self.call(entry,'normal',detached=True)
    self.assertEqual(code,0);self.assertEqual(value,{'status':'QUEUED','job_id':'owned-created-job'});self.assertEqual(calls['status'],0)
 def test_runtime_error_keeps_native_json_and_exit(self):
  for entry in ('gg-game-workflows','gg-research'):
   with self.subTest(entry=entry):
    code,value,calls=self.call(entry,'error')
    self.assertEqual(code,1);self.assertEqual(value,{'status':'ERROR','reason':'OWNED_RUNTIME_ERROR'})
 def test_normal_wait_completion_keeps_each_native_shape(self):
  for entry in ('gg-game-workflows','gg-research'):
   with self.subTest(entry=entry):
    code,value,calls=self.call(entry,'complete')
    self.assertEqual(code,0);self.assertEqual(calls['status'],1)
    self.assertEqual(value,{'status':'READY','ok':True} if entry=='gg-game-workflows' else {'status':'COMPLETE','job_id':'owned-created-job','result':{'status':'READY','ok':True}})
