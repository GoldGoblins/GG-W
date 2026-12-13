"""Real recipe CLI + owned native read recovery; no Main, providers or grants."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent/'backend/flow_operator.py').is_file())
SOURCE = Path(__file__).resolve().parents[1]/'backend/tool_recipe.py'
sys.path.insert(0, str(ROOT))
from backend import flow_operator as flow
from backend.flow_read_recovery import NativeReadFrame, ReadRecovery, PUBLIC_READ_ERRORS
from backend.flow_store import FlowStore
from backend.flow_tui import FlowService, default_config
from backend.test_artifact_budget import ArtifactBudget

RECEIPTS = []

GUARD = r'''import atexit,json,os,sys
from pathlib import Path
owned=Path(os.environ['GG_RECIPE_OWNED']).resolve()
def audit(event,args):
 if event=='open':
  name,mode,flags=args
  if isinstance(name,int) or not isinstance(name,(str,bytes,os.PathLike)):return
  write=(isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
  if write and not Path(os.fsdecode(name)).resolve().is_relative_to(owned):raise RuntimeError('FOREIGN_WRITE_FORBIDDEN')
 elif event=='sqlite3.connect':
  if not Path(args[0]).resolve().is_relative_to(owned):raise RuntimeError('FOREIGN_DB_FORBIDDEN')
 elif event in {'socket.__new__','socket.connect','socket.bind','subprocess.Popen','os.system','winreg.OpenKey','winreg.CreateKey'}:raise RuntimeError('EFFECT_FORBIDDEN')
 elif event=='import' and str(args[0]).startswith(('backend.flow_runtime','backend.flow_providers','backend.agent_flow')):raise RuntimeError('PROVIDER_IMPORT_FORBIDDEN')
sys.addaudithook(audit)
atexit.register(lambda:sys.stderr.write('OWNED_RECIPE_GUARD_OK\n'))
'''


class RecipeRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.finish_budget)
        self.root = self.budget.path
        self.store = FlowStore(self.root/'flow.sqlite')
        self.addCleanup(self.store.close)
        self.server = flow.FlowOperatorServer(self.root/'endpoint')
        self.addCleanup(self.server.close)
        self.frame = NativeReadFrame('owned-session', 'owned-turn', '@current', 'owned-view')
        self.recovery = ReadRecovery(self.store, lambda: self.frame)
        self.service = FlowService.__new__(FlowService)
        self.service.store = self.store
        # The actual service's public SELECT projections need no runtime. The
        # normal operator path still executes its real ownership check first.
        self.service.status = lambda run: self.service.assistant_read_view('snapshot', {'run_id':run})
        config = default_config()
        config['workspace'] = str(self.root)
        self.run = self.store.create_run('Owned native saved run, no model execution', config,
                                         {'origin':'owned-native-fixture'})
        self.jobs = self.store.add_jobs(self.run,
            [dict(key='source-'+str(i), prompt='Owned local source '+str(i)) for i in range(205)],
            prepare_only=True)
        self.other = self.store.create_run('Another owned run', config, {})
        self.guard = self.root/'guard'
        self.guard.mkdir()
        (self.guard/'sitecustomize.py').write_text(GUARD, encoding='utf-8')

    def finish_budget(self):
        owned = self.budget.path
        check = self.budget.check_budget()
        self.budget.__exit__(None,None,None)
        self.assertFalse(owned.exists())
        RECEIPTS.append({'case':self._testMethodName,'scratch_removed':True,
                         'final_owned_bytes':check['artifact_bytes'],'free_bytes':check['free_bytes']})

    def select(self):
        # Trusted native-selection seam in an explicitly owned test fixture;
        # this callback/frame is never passed through the recipe or wire.
        self.recovery.capture_from_native_selection(self.run, self.server.client_id)

    def env(self):
        names=('SystemRoot','WINDIR','ComSpec','PATHEXT','PATH','PROCESSOR_ARCHITECTURE',
               'ProgramFiles','ProgramFiles(x86)','ProgramW6432','NUMBER_OF_PROCESSORS')
        value={name:os.environ[name] for name in names if name in os.environ}
        value.update(PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',
            PYTHONPATH=os.pathsep.join(map(str,(self.guard,ROOT))),GG_RECIPE_OWNED=str(self.root),
            TEMP=str(self.root),TMP=str(self.root))
        for name in ('HOME','USERPROFILE','LOCALAPPDATA','APPDATA','GG_USER_HOME','GG_DATA_HOME',
                     'XDG_DATA_HOME','XDG_STATE_HOME','XDG_CACHE_HOME','XDG_RUNTIME_DIR','CODEX_HOME',
                     'GG_USER_CODEX_HOME','GG_DESKTOP_STATE_ROOT','GG_DESKTOP_DATA_ROOT','GG_RUNTIME_DIR',
                     'GG_LONG_MEMORY_ROOT','GG_RESEARCH_DESK_ROOT'):
            value[name]=str(self.root/name.lower())
        value.update(self.server.endpoint_environment())
        return value

    def call(self, *args, side=None, mutate=None):
        seen=[]
        before_changes=self.store.db.total_changes
        before_scope=self.store.run(self.run)['scope']
        def handler(action,payload,expected):
            self.assertIn(action,('recover','status','jobs'))
            self.assertIsNone(expected)
            seen.append((action,dict(payload)))
            if action=='recover':
                request=dict(payload)
                view=request.pop('view','snapshot')
                try:
                    reply=self.recovery.read(view,request,client_id=self.server.client_id,
                                             public_reader=self.service.assistant_read_view)
                except ValueError as error:
                    code=str(error)
                    raise flow.FlowOperatorError(code if code in PUBLIC_READ_ERRORS else 'FLOW_READ_FAILED')
                return mutate(reply) if mutate else reply
            return self.service.assistant_command(action,payload,None,client_id=self.server.client_id)
        argv=[sys.executable,'-X','utf8','-B',str(SOURCE),*map(str,args)]
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(subprocess.run,argv,cwd=ROOT,env=self.env(),capture_output=True,timeout=8)
            deadline=time.monotonic()+9
            while not future.done() and time.monotonic()<deadline:
                self.server.drain(handler)
                if side:side(seen)
                time.sleep(.005)
            result=future.result(timeout=2)
        self.assertEqual(result.stderr.decode('utf-8').strip(),'OWNED_RECIPE_GUARD_OK')
        value=json.loads(result.stdout)
        self.assertEqual(value['authority'],{'action_authority':'NONE','new_grant_created':False,
                                            'worker_cancel_requested':False})
        self.assertEqual(self.store.db.total_changes,before_changes,'Recipe mutated queue or ownership')
        self.assertEqual(self.store.run(self.run)['scope'],before_scope)
        self.assertEqual(self.store.run(self.run)['calls'],0)
        self.assertTrue(all(self.store.job(job)['attempts']==0 for job in self.jobs))
        self.assertLessEqual(len(result.stdout),65537)
        self.budget.check_budget()
        RECEIPTS.append({'case':self._testMethodName,'exit':result.returncode,'state':value['state'],
                         'reason':value['reason'],'operations':sorted(set(action for action,_ in seen)),
                         'views':sorted(set(payload.get('view','normal') for _,payload in seen)),
                         'recipe_api_calls':value.get('recipe_api_calls'),'pages':value.get('pages'),
                         'source_complete':value.get('source_complete'),'included_rows':value.get('included_rows'),
                         'no_store_effects':True,'provider_calls':0})
        return result.returncode,value,seen

    def test_native_ready_timeout_then_paused_real_projection_pages_without_ownership(self):
        self.select()
        code,value,seen=self.call('observe',self.run,'--recovered','--timeout','.5')
        self.assertEqual(code,124,value)
        self.assertEqual(value['state'],'TIMEOUT')
        self.assertTrue(seen)
        self.assertEqual({action for action,_ in seen},{'recover'})
        self.assertEqual({payload['view'] for _,payload in seen},{'snapshot'})
        self.assertLessEqual(value['recipe_api_calls'],5)
        self.assertFalse(value['source_complete'])
        self.assertIsNone(value['unread_rows'])
        # Fixture setup uses the existing store API, never a recipe control.
        # State changes do not change the selected plan/source identity.
        self.store.control(self.run,'pause')
        code,value,seen=self.call('observe',self.run,'--recovered','--timeout','3',
                                  '--max-output-bytes','65536')
        self.assertEqual(code,0,value)
        self.assertEqual(value['run_state'],'PAUSED')
        self.assertEqual(value['pages'],2)
        self.assertEqual(value['inspected_rows'],205)
        self.assertEqual(value['excluded']['state_not_selected'],205)
        self.assertTrue(value['source_complete'])
        self.assertEqual(value['unread_rows'],0)
        self.assertEqual([row['operation'] for row in value['tool_definitions']],['recover'])
        self.assertNotIn('operator_client',self.store.run(self.run)['scope'])

    def test_normal_owned_operator_keeps_status_jobs_route_and_accepts_real_native_job_shape(self):
        self.store.bind_scope(self.run,{'operator_client':self.server.client_id})
        self.store.control(self.run,'pause')
        code,value,seen=self.call('observe',self.run,'--timeout','3')
        self.assertEqual(code,0,value)
        self.assertEqual(value['inspected_rows'],205)
        self.assertEqual(value['pages'],2)
        self.assertEqual({action for action,_ in seen},{'status','jobs'})
        self.assertEqual([row['operation'] for row in value['tool_definitions']],['wait','status','jobs'])
        self.assertNotIn('observation_route',value)

    def test_no_selection_and_wrong_run_are_rejected_without_fallback(self):
        code,value,seen=self.call('observe',self.run,'--recovered','--timeout','2')
        self.assertEqual(code,2)
        self.assertEqual(value['reason'],'RECIPE_FLOW_FLOW_READ_SELECTION_REQUIRED')
        self.assertEqual([action for action,_ in seen],['recover'])
        self.select()
        code,value,seen=self.call('observe',self.other,'--recovered','--timeout','2')
        self.assertEqual(code,2)
        self.assertEqual(value['reason'],'RECIPE_FLOW_FLOW_READ_RUN_NOT_SELECTED')
        self.assertEqual([action for action,_ in seen],['recover'])

    def test_normal_mode_does_not_silently_adopt_native_selected_read_scope(self):
        self.select()
        code,value,seen=self.call('observe',self.run,'--timeout','2')
        self.assertEqual(code,2)
        self.assertEqual(value['reason'],'RECIPE_FLOW_FLOW_OPERATION_FAILED')
        self.assertEqual([action for action,_ in seen],['status'])
        self.assertNotIn('operator_client',self.store.run(self.run)['scope'])

    def test_recovered_cancel_marker_stops_only_observation_within_shared_deadline(self):
        self.select()
        marker=self.root/'STOP'
        def side(seen):
            if seen:marker.touch(exist_ok=True)
        started=time.monotonic()
        code,value,seen=self.call('observe',self.run,'--recovered','--timeout','2',
                                  '--cancel-file',marker,side=side)
        self.assertEqual(code,130,value)
        self.assertEqual(value['state'],'CANCELLED')
        self.assertLess(time.monotonic()-started,3)
        self.assertEqual({action for action,_ in seen},{'recover'})
        self.assertEqual(self.store.run(self.run)['state'],'READY')

    def test_recovered_expired_read_slices_keep_existing_retry_and_total_budget_rules(self):
        self.select()
        self.store.control(self.run,'pause')
        count=0
        def once(reply):
            nonlocal count
            count+=1
            if count==1:
                raise flow.FlowOperatorError('FLOW_COMMAND_EXPIRED')
            return reply
        code,value,seen=self.call('observe',self.run,'--recovered','--timeout','2',mutate=once)
        self.assertEqual(code,0,value)
        self.assertEqual(value['expired_status_slices'],1)
        self.assertEqual(value['recipe_api_calls'],4)
        self.assertEqual(value['pages'],2)
        self.assertEqual({action for action,_ in seen},{'recover'})
        def expired(_):
            raise flow.FlowOperatorError('FLOW_COMMAND_EXPIRED')
        code,value,seen=self.call('observe',self.run,'--recovered','--timeout','.5',mutate=expired)
        self.assertEqual(code,124,value)
        self.assertEqual(value['state'],'TIMEOUT')
        self.assertGreater(value['expired_status_slices'],0)
        self.assertLessEqual(value['recipe_api_calls'],value['limits']['recipe_api_calls'])
        self.assertTrue(all(payload['view']=='snapshot' for _,payload in seen))

    def test_recovered_envelope_cannot_claim_control_or_mismatch_view(self):
        self.select()
        self.store.control(self.run,'pause')
        for change in ({'control_recovered':True},{'read_only':1},{'execution_authority':'TASK_SCOPED'},
                       {'source_approval':'APPROVED'},{'view':'events'},{'data':[]}):
            with self.subTest(change=change):
                code,value,seen=self.call('observe',self.run,'--recovered',
                    mutate=lambda reply,change=change:dict(reply,**change))
                self.assertEqual(code,2)
                self.assertEqual(value['reason'],'RECIPE_READ_CONTEXT_INVALID')
                self.assertEqual(len(seen),1)

    def test_explicit_foreign_row_is_rejected_after_exact_recovered_snapshot(self):
        self.select()
        self.store.control(self.run,'pause')
        def change(reply):
            if reply['view']=='jobs':
                reply['data']['jobs'][0]['run_id']=self.other
            return reply
        code,value,seen=self.call('observe',self.run,'--recovered',mutate=change)
        self.assertEqual(code,2)
        self.assertEqual(value['reason'],'RECIPE_TARGET_OR_CURSOR_CHANGED')
        self.assertFalse(value['source_complete'])
        self.assertEqual(len(seen),2)

    def test_changed_native_turn_stops_next_read_instead_of_recapturing_selection(self):
        self.select()
        def side(seen):
            if seen:self.frame=NativeReadFrame('owned-session','different-turn','@current','owned-view')
        code,value,seen=self.call('observe',self.run,'--recovered','--timeout','2',side=side)
        self.assertEqual(code,2)
        self.assertEqual(value['reason'],'RECIPE_FLOW_FLOW_READ_NATIVE_CONTEXT_CHANGED')
        self.assertLessEqual(len(seen),2)
        self.assertFalse(value['source_complete'])

    def test_recovered_flag_is_explicit_observation_only(self):
        spec=importlib.util.spec_from_file_location('owned_recipe035',SOURCE)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        value=module.execute('filter',recovered=True)
        self.assertEqual(value['reason'],'RECIPE_RECOVERY_OBSERVE_ONLY')
        value=module.execute('observe',run_id=self.run,recovered='yes')
        self.assertEqual(value['reason'],'RECIPE_RECOVERY_OBSERVE_ONLY')
        result=subprocess.run([sys.executable,'-X','utf8','-B',str(SOURCE),'observe','--help'],
                              cwd=ROOT,env=self.env(),capture_output=True,timeout=5)
        self.assertEqual(result.returncode,0)
        self.assertIn(b'--recovered',result.stdout)


if __name__=='__main__':
    unittest.main()
