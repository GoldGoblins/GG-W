"""Actual recipe CLI and owned cross-process FLOW transport; no model runtime."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from backend import flow_operator as flow
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget

ROOT=Path(os.environ.get('GG_TOOL_RECIPE_CANONICAL_ROOT',Path(__file__).resolve().parents[1]))
STAGE=Path(os.environ.get('GG_TOOL_RECIPE_SOURCE_ROOT',ROOT))
RECEIPTS=[]

GUARD=r'''import atexit,json,os,sys,tempfile
from pathlib import Path
owned=Path(os.environ['GG_RECIPE_OWNED']).resolve()
allowed=[Path(p).resolve() for p in json.loads(os.environ['GG_RECIPE_READ_ROOTS'])]
tempfile.tempdir=os.environ['TEMP']
denied={}
def fail(event):
 denied[event]=denied.get(event,0)+1
 raise RuntimeError('RECIPE_TEST_EFFECT_BLOCKED')
def audit(event,args):
 if event=='open':
  name,mode,flags=args
  if isinstance(name,int):return
  if not isinstance(name,(str,bytes,os.PathLike)):return
  path=Path(os.fsdecode(name)).resolve()
  write=(isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
  if write and not path.is_relative_to(owned):fail('foreign_write')
  if not write and not any(path==r or path.is_relative_to(r) for r in allowed):fail('foreign_read')
 elif event=='sqlite3.connect':
  path=Path(args[0]).resolve()
  if not path.is_relative_to(owned):fail('foreign_database')
 elif event in {'socket.__new__','socket.connect','socket.bind','subprocess.Popen','os.system','winreg.OpenKey','winreg.CreateKey'}:fail(event)
 elif event=='import' and str(args[0]).startswith(('backend.flow_runtime','backend.flow_providers','backend.agent_flow')):fail('provider_runtime_import')
sys.addaudithook(audit)
atexit.register(lambda:sys.stderr.write('RECIPE_GUARD '+json.dumps({'active':True,'denied':denied})+'\n'))
'''


class ToolRecipeTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.root=self.budget.path
        self.guard=self.root/'guard';self.guard.mkdir()
        (self.guard/'sitecustomize.py').write_text(GUARD,encoding='utf-8')

    def env(self):
        # Permanent tests cannot depend on a private .runtime staging packet.
        # Inherit only host/interpreter essentials, never provider/session or
        # task authority values. All user state belongs to this test's scratch.
        names=('SystemRoot','WINDIR','ComSpec','PATHEXT','PATH','PROCESSOR_ARCHITECTURE',
               'ProgramFiles','ProgramFiles(x86)','ProgramW6432','NUMBER_OF_PROCESSORS')
        value={name:os.environ[name] for name in names if name in os.environ}
        value.update(PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',
            PYTHONIOENCODING='ascii',PYTHONUTF8='0',TEMP=str(self.root),TMP=str(self.root),
            PYTHONPATH=os.pathsep.join(map(str,(self.guard,STAGE,ROOT))),
            GG_RECIPE_OWNED=str(self.root),
            GG_RECIPE_READ_ROOTS=json.dumps([str(p) for p in (self.root,STAGE,ROOT,Path(sys.prefix),Path(sys.base_prefix))]))
        for name in ('HOME','USERPROFILE','LOCALAPPDATA','APPDATA','GG_USER_HOME','GG_DATA_HOME',
            'XDG_DATA_HOME','XDG_STATE_HOME','XDG_CACHE_HOME','XDG_RUNTIME_DIR','CODEX_HOME','GG_USER_CODEX_HOME',
            'GG_DESKTOP_STATE_ROOT','GG_DESKTOP_DATA_ROOT','GG_RUNTIME_DIR','GG_LONG_MEMORY_ROOT',
            'GG_RESEARCH_JOBS_ROOT','GG_RESEARCH_TOOLS_ROOT','GG_RESEARCH_DESK_ROOT','GG_GAME_WORKFLOWS_ROOT'):
            value[name]=str(self.root/name.lower())
        return value

    def table(self,rows,name='input.json'):
        path=self.root/name
        path.write_text(json.dumps({'schema':'gg.tool-recipe.job-table.v1','rows':rows},ensure_ascii=False),encoding='utf-8')
        return path

    def call(self,args,*,handler=None,side=None):
        env=self.env();seen=[];server=None
        if handler:
            server=flow.FlowOperatorServer(self.root/'endpoint')
            env.update(server.endpoint_environment())
        argv=[sys.executable,'-X','utf8','-B','-m','backend.tool_recipe',*map(str,args)]
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(run_bounded,argv,cwd=self.root,env=env,timeout=8,max_output_bytes=96*1024)
                end=time.monotonic()+9
                while not future.done() and time.monotonic()<end:
                    if server:
                        def handle(action,payload,expected):
                            self.assertIn(action,('status','jobs'))
                            self.assertIsNone(expected,'Fixture must not create/inject approval')
                            seen.append((action,payload))
                            return handler(action,payload,seen)
                        server.drain(handle)
                    if side:side(seen)
                    time.sleep(.005)
                code,out,err,trigger=future.result(timeout=2)
        finally:
            if server:server.close()
        self.assertEqual(trigger,'NONE')
        lines=err.decode('utf-8','replace').splitlines()
        guard=[json.loads(line[len('RECIPE_GUARD '):]) for line in lines if line.startswith('RECIPE_GUARD ')]
        self.assertEqual(len(guard),1,lines[-4:])
        self.assertEqual(guard[0],{'active':True,'denied':{}})
        self.assertTrue(all(line.startswith('RECIPE_GUARD ') for line in lines),lines[-4:])
        value=json.loads(out)
        self.assertEqual(value['authority'],{'action_authority':'NONE','new_grant_created':False,'worker_cancel_requested':False})
        self.assertLessEqual(len(out.strip()),65536)
        RECEIPTS.append({'case':self._testMethodName,'exit':code,'state':value['state'],'reason':value['reason'],
            'inspected':value.get('inspected_rows'),'included':value.get('included_rows'),
            'input_bytes':value.get('input_bytes'),'output_bytes':len(out.strip()),
            'expired_status_slices':value.get('expired_status_slices'),
            'recipe_api_calls':value.get('recipe_api_calls'),
            'operations':sorted(set(a for a,p in seen)),'requests':len(seen),'guard':guard[0]})
        self.budget.check_budget()
        return code,value,seen

    def test_large_table_projection_retains_types_and_accounts_for_all_exclusions(self):
        rows=[{'id':'rad-'+str(i),'state':'FAILED' if i%5==0 else 'COMPLETED',
               'seq':i,'ok':False,'cost':1.25,'duration_ms':0,'tags':['räksmörgås'],
               'stage':None,'raw_output':'excluded '*300} for i in range(1200)]
        path=self.table(rows)
        code,value,_=self.call(['filter',path])
        self.assertEqual(code,3)
        self.assertEqual(value['state'],'PARTIAL')
        self.assertEqual(value['reason'],'RECIPE_OUTPUT_LIMIT')
        self.assertEqual(value['inspected_rows'],1200)
        self.assertEqual(value['selected_rows'],240)
        self.assertEqual(value['excluded']['state_not_selected'],960)
        self.assertEqual(value['included_rows']+value['excluded']['output_limit'],240)
        self.assertEqual(value['unprojected_fields'],240)
        self.assertTrue(value['source_complete']);self.assertEqual(value['unread_rows'],0)
        self.assertLess(value['output_bytes'],16385)
        self.assertLess(value['output_bytes'],value['input_bytes']//10)
        row=value['records'][0]
        self.assertIs(row['ok'],False);self.assertIsNone(row['stage'])
        self.assertIs(type(row['seq']),int);self.assertIs(type(row['duration_ms']),int)
        self.assertIs(type(row['cost']),float);self.assertEqual(row['tags'],['räksmörgås'])
        self.assertNotIn('raw_output',json.dumps(value))
        self.assertEqual(value['tool_definitions'],[])

    def test_no_matches_and_invalid_rows_are_not_confused(self):
        path=self.table([{'id':'valid','state':'COMPLETED'},{'state':['FAILED']},{'state':'FAILED','ok':1}])
        code,value,_=self.call(['filter',path])
        self.assertEqual(code,0);self.assertEqual(value['records'],[])
        self.assertEqual(value['excluded'],{'state_not_selected':1,'invalid_record':2,'output_limit':0})

    def test_duplicate_fields_and_oversized_input_rejected_without_transport(self):
        path=self.root/'duplicate.json';path.write_text('{"schema":"a","schema":"b","rows":[]}',encoding='utf-8')
        code,value,_=self.call(['filter',path]);self.assertEqual(code,2)
        self.assertEqual(value['reason'],'RECIPE_DUPLICATE_FIELD')
        path=self.root/'large.json'
        with path.open('wb') as stream:stream.truncate(8*1024*1024+1)
        code,value,_=self.call(['filter',path]);self.assertEqual(code,2)
        self.assertEqual(value['reason'],'RECIPE_INPUT_LIMIT')

    def test_local_alias_and_unc_rejection_happens_before_following_or_opening(self):
        from backend import tool_recipe as recipe, platform_files
        valid=self.table([{'id':'legitimate','state':'FAILED','ok':False,'tags':['åäö']}])
        lexical=Path(os.path.abspath(valid))
        # A controlled path fixture makes the no-resolve guarantee executable
        # even where Windows does not permit creating file/directory symlinks.
        alias=self.root/'controlled-alias'
        visited=[]
        actual_is_link=platform_files.is_link
        def reparse(path):
            visited.append(path)
            return path==alias or actual_is_link(path)
        with patch.object(Path,'resolve',side_effect=AssertionError('No target resolution permitted')):
            self.assertEqual(recipe.local_path(valid),lexical)
            with patch.object(platform_files,'is_link',side_effect=reparse), \
                    patch.object(platform_files,'secure_open',side_effect=AssertionError('Rejected alias was opened')):
                with self.assertRaisesRegex(ValueError,'RECIPE_LOCAL_LINK_NOT_ALLOWED'):
                    recipe.read_table(alias/'private.json')
            self.assertEqual(visited[-1],alias)
            with patch.object(platform_files,'is_link',side_effect=AssertionError('UNC was probed')), \
                    patch.object(platform_files,'secure_open',side_effect=AssertionError('UNC was opened')):
                for unc in (r'\\not-a-real-server\share\input.json','//not-a-real-server/share/input.json'):
                    with self.assertRaisesRegex(ValueError,'RECIPE_LOCAL_FILE_REQUIRED'):
                        recipe.read_table(unc)
            marker=recipe.Recipe(cancel_file=self.root/'marker')
            with patch.object(platform_files,'is_link',side_effect=lambda path:path==self.root), \
                    patch.object(Path,'exists',side_effect=AssertionError('Changed cancel alias was followed')):
                with self.assertRaisesRegex(ValueError,'RECIPE_LOCAL_LINK_NOT_ALLOWED'):
                    marker.checkpoint()
        for unc in (r'\\not-a-real-server\share\input.json','//not-a-real-server/share/input.json'):
            code,value,seen=self.call(['filter',unc])
            self.assertEqual(code,2);self.assertEqual(value['reason'],'RECIPE_LOCAL_FILE_REQUIRED')
            self.assertEqual(seen,[])
        code,value,_=self.call(['filter',valid])
        self.assertEqual(code,0);self.assertEqual(value['included_rows'],1)
        self.assertIs(value['records'][0]['ok'],False)
        actual_links=0
        unavailable=[]
        # Owned tiny link namespace is outside the budget scanner, which
        # deliberately rejects reparse entries. Always unlink before cleanup.
        with tempfile.TemporaryDirectory(prefix='gg-recipe-owned-links-') as name:
            folder=Path(name)
            for directory in (False,True):
                link=folder/('directory-link' if directory else 'file-link')
                target=valid.parent if directory else valid
                try:
                    try:link.symlink_to(target,target_is_directory=directory)
                    except OSError as error:
                        unavailable.append(getattr(error,'winerror',None) or error.errno)
                        continue
                    actual_links+=1
                    chosen=link/valid.name if directory else link
                    code,value,_=self.call(['filter',chosen])
                    self.assertEqual(code,2);self.assertEqual(value['reason'],'RECIPE_LOCAL_LINK_NOT_ALLOWED')
                    code,value,seen=self.call(['observe','owned-run','--cancel-file',chosen])
                    self.assertEqual(code,2);self.assertEqual(value['reason'],'RECIPE_LOCAL_LINK_NOT_ALLOWED')
                    self.assertEqual(seen,[])
                finally:
                    if platform_files.is_link(link):link.unlink()
        RECEIPTS.append({'case':'local-path-contract-fixtures','actual_owned_links':actual_links,
            'link_creation_unavailable_codes':unavailable,'controlled_no_resolve_and_reparse_checked':True})

    def test_invalid_budget_and_run_rejected_before_endpoint(self):
        for args in (['observe','invalid run'],['observe','owned-run','--timeout','nan'],
                     ['filter',self.root/'absent.json','--max-output-bytes','3']):
            code,value,seen=self.call(args)
            self.assertEqual(code,2);self.assertEqual(seen,[])

    def test_unavailable_endpoint_is_explicit_and_never_bootstraps(self):
        code,value,seen=self.call(['observe','owned-run','--timeout','1'])
        self.assertEqual(code,2);self.assertIn('FLOW_ENDPOINT_UNAVAILABLE',value['reason'])
        self.assertEqual(seen,[])

    def test_real_transport_wait_and_two_pages_keep_exact_run_and_current_definitions(self):
        rows=[{'id':'job-'+str(i),'run_id':'owned-run','seq':i,'state':'FAILED' if i in (3,204) else 'COMPLETED',
               'ok':False,'cost':1.5,'tags':['åäö']} for i in range(1,206)]
        def handler(action,payload,seen):
            self.assertEqual(payload['run_id'],'owned-run')
            if action=='status':
                state='RUNNING' if sum(a=='status' for a,p in seen)==1 else 'COMPLETED'
                return {'status':'OK','run':{'id':'owned-run','state':state}}
            after=payload['after'];page=rows[after:after+200]
            return {'status':'OK','run':{'id':'owned-run','state':'COMPLETED'},'jobs':page,
                'counts':{'total':len(rows)},'next_cursor':page[-1]['seq'] if after+200<len(rows) else None}
        code,value,seen=self.call(['observe','owned-run','--timeout','3'],handler=handler)
        self.assertEqual(code,0,value)
        self.assertEqual([r['id'] for r in value['records']],['job-3','job-204'])
        self.assertEqual(value['inspected_rows'],205);self.assertEqual(value['pages'],2)
        self.assertEqual(value['excluded']['state_not_selected'],203)
        self.assertTrue(value['source_complete']);self.assertEqual(value['unread_rows'],0)
        self.assertEqual([d['operation'] for d in value['tool_definitions']],['wait','status','jobs'])
        self.assertTrue(all(d['reference']['path']=='backend/flow_operator.py' for d in value['tool_definitions']))
        self.assertEqual(set(a for a,p in seen),{'status','jobs'})

    def test_actual_wait_timeout_does_not_read_pages_or_cancel_worker(self):
        code,value,seen=self.call(['observe','owned-run','--timeout','.5'],
            handler=lambda *_:{'status':'OK','run':{'id':'owned-run','state':'RUNNING'}})
        self.assertEqual(code,124);self.assertEqual(value['state'],'TIMEOUT')
        self.assertTrue(seen);self.assertEqual(set(a for a,p in seen),{'status'})
        self.assertFalse(value['source_complete']);self.assertIsNone(value['unread_rows'])

    def test_expired_status_slice_then_terminal_is_a_new_bounded_observation(self):
        def handler(action,payload,seen):
            if action=='status':
                if sum(a=='status' for a,p in seen)==1:
                    raise flow.FlowOperatorError('FLOW_COMMAND_EXPIRED')
                return {'run':{'id':'owned-run','state':'COMPLETED'}}
            return {'run':{'id':'owned-run','state':'COMPLETED'},'jobs':[],
                    'counts':{'total':0},'next_cursor':None}
        code,value,seen=self.call(['observe','owned-run','--timeout','3'],handler=handler)
        self.assertEqual(code,0,value)
        self.assertEqual(value['expired_status_slices'],1)
        self.assertEqual(value['run_state'],'COMPLETED')
        self.assertEqual([a for a,p in seen],['status','status','jobs'])
        self.assertEqual(value['recipe_api_calls'],3)
        self.assertTrue(value['source_complete'])

    def test_only_expired_status_slices_can_repeat_until_total_timeout(self):
        def expired(*_):
            time.sleep(.025)
            raise flow.FlowOperatorError('FLOW_COMMAND_EXPIRED')
        code,value,seen=self.call(['observe','owned-run','--timeout','.5'],handler=expired)
        self.assertEqual(code,124,value);self.assertEqual(value['state'],'TIMEOUT')
        self.assertGreater(value['expired_status_slices'],0)
        self.assertGreater(len(seen),1);self.assertEqual(set(a for a,p in seen),{'status'})
        self.assertLessEqual(value['recipe_api_calls'],value['limits']['recipe_api_calls'])
        self.assertFalse(value['source_complete']);self.assertIsNone(value['unread_rows'])
        def other_error(*_):raise flow.FlowOperatorError('FLOW_OPERATION_FAILED')
        code,value,seen=self.call(['observe','owned-run','--timeout','3'],handler=other_error)
        self.assertEqual(code,2);self.assertEqual(value['reason'],'RECIPE_FLOW_FLOW_OPERATION_FAILED')
        self.assertEqual(value['expired_status_slices'],0)
        self.assertEqual([a for a,p in seen],['status'])

    def test_actual_cancel_marker_stops_observation_without_worker_cancel(self):
        marker=self.root/'CANCEL'
        def side(seen):
            if seen:marker.touch(exist_ok=True)
        code,value,seen=self.call(['observe','owned-run','--timeout','3','--cancel-file',marker],
            handler=lambda *_:{'status':'OK','run':{'id':'owned-run','state':'RUNNING'}},side=side)
        self.assertEqual(code,130);self.assertEqual(value['state'],'CANCELLED')
        self.assertTrue(seen);self.assertEqual(set(a for a,p in seen),{'status'})

    def test_page_budget_preserves_unknown_or_known_unread_work(self):
        def handler(action,payload,seen):
            if action=='status':return {'run':{'id':'owned-run','state':'COMPLETED'}}
            after=payload['after'];rows=[{'id':'j'+str(i),'run_id':'owned-run','seq':i,'state':'COMPLETED'} for i in range(after+1,after+201)]
            return {'jobs':rows,'counts':{'total':3300},'next_cursor':rows[-1]['seq']}
        code,value,seen=self.call(['observe','owned-run','--timeout','5'],handler=handler)
        self.assertEqual(code,3);self.assertEqual(value['reason'],'RECIPE_PAGE_LIMIT')
        self.assertEqual(value['inspected_rows'],3200);self.assertEqual(value['unread_rows'],100)
        self.assertFalse(value['source_complete']);self.assertEqual(value['next_cursor'],3200)

    def test_target_or_cursor_drift_cannot_be_followed(self):
        def handler(action,payload,seen):
            if action=='status':return {'run':{'id':'other-run','state':'COMPLETED'}}
            self.fail('Changed target reached job read')
        code,value,seen=self.call(['observe','owned-run'],handler=handler)
        self.assertEqual(code,2);self.assertEqual(value['reason'],'RECIPE_TARGET_CHANGED')
        self.assertEqual(len(seen),1)
        for invalid,reason in (('cursor','RECIPE_CURSOR_INVALID'),('incomplete','RECIPE_PAGINATION_INCOMPLETE')):
            def pages(action,payload,seen):
                if action=='status':return {'run':{'id':'owned-run','state':'COMPLETED'}}
                return {'jobs':[{'id':'one','run_id':'owned-run','seq':1,'state':'FAILED'}],
                    'counts':{'total':2},'next_cursor':0 if invalid=='cursor' else None}
            code,value,seen=self.call(['observe','owned-run'],handler=pages)
            self.assertEqual(code,2);self.assertEqual(value['reason'],reason)
            self.assertFalse(value['source_complete'])
            self.assertEqual(set(a for a,p in seen),{'status','jobs'})
        for label,counts in (('missing-counts',None),('non-dict-counts',[]),
                             ('missing-total',{}),('null-total',{'total':None}),
                             ('string-total',{'total':'0'}),('bool-total',{'total':False}),
                             ('negative-total',{'total':-1}),('valid-empty',{'total':0})):
            def typed_counts(action,payload,seen):
                if action=='status':return {'run':{'id':'owned-run','state':'COMPLETED'}}
                reply={'jobs':[],'next_cursor':None}
                if label!='missing-counts':reply['counts']=counts
                return reply
            code,value,seen=self.call(['observe','owned-run'],handler=typed_counts)
            with self.subTest(counts_case=label):
                if label=='valid-empty':
                    self.assertEqual(code,0);self.assertEqual(value['state'],'DONE')
                    self.assertTrue(value['source_complete']);self.assertEqual(value['unread_rows'],0)
                else:
                    self.assertEqual(code,2);self.assertEqual(value['reason'],'RECIPE_NATIVE_RESULT_INVALID')
                    self.assertFalse(value['source_complete']);self.assertIsNone(value['unread_rows'])
                self.assertEqual([a for a,p in seen],['status','jobs'])

    def test_source_change_after_current_definition_capture_stops_without_next_read(self):
        path=STAGE/'backend/flow_operator.py'
        raw=path.read_bytes()
        if STAGE==ROOT:self.skipTest('Owned source copy required; canonical source is never changed')
        def handler(action,payload,seen):
            path.write_bytes(raw+b'\n# owned changed-source fixture\n')
            return {'run':{'id':'owned-run','state':'COMPLETED'}}
        try:
            code,value,seen=self.call(['observe','owned-run'],handler=handler)
        finally:path.write_bytes(raw)
        self.assertEqual(code,2);self.assertEqual(value['reason'],'RECIPE_DEFINITION_CHANGED')
        self.assertEqual(len(seen),1)
