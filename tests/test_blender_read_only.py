"""Bounded local Blender invocation restrictions; no authorization or real Blender."""
import ast
from contextlib import redirect_stdout, ExitStack
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget
PROJECT=Path(__file__).resolve().parents[1]
CANDIDATE_ROOT=PROJECT


class BlenderReadOnlyTests(unittest.TestCase):
    def setUp(self):
        self.resources=ExitStack();self.addCleanup(self.resources.close)
        outer=self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-read007-case-'))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(outer)))
        self.env=dict(os.environ)
        for key in ('GG_DESKTOP_STATE_ROOT','GG_DESKTOP_DATA_ROOT','GG_DATA_HOME','GG_USER_HOME',
                    'GG_USER_CODEX_HOME','GG_RUNTIME_DIR','GG_LONG_MEMORY_ROOT','GG_RESEARCH_DESK_ROOT'):
            self.env[key]=str(self.budget.path/key)
        self.env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(PROJECT),
                        TEMP=str(self.budget.path),TMP=str(self.budget.path))
        self.resources.enter_context(patch.dict(os.environ,self.env))
        spec=importlib.util.spec_from_file_location('owned_read007_mcp',CANDIDATE_ROOT/'tools/blender/gg_blender_mcp.py')
        self.bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.bridge)
        self.callback_calls=[]
    def tearDown(self):
        self.budget.check_budget()
    def decode(self,result):
        payload=json.loads(result['content'][0]['text'])
        self.assertEqual(payload['permission'],result['_meta']['gg.permission'])
        return payload
    def sidecar(self,mode='OBJECT'):
        active=types.SimpleNamespace(mode=mode,name='OwnedMesh')
        fake=types.SimpleNamespace(
            context=types.SimpleNamespace(mode=mode,view_layer=types.SimpleNamespace(objects=types.SimpleNamespace(active=active)),
                                         window_manager=types.SimpleNamespace(windows=[])),
            data=types.SimpleNamespace(objects=[],filepath=''),
            app=types.SimpleNamespace(version_string='OWNED_FAKE_BPY',background=False,use_event_simulate=False,
                                      window_manager=types.SimpleNamespace(windows=[])))
        path=CANDIDATE_ROOT/'tools/blender/gg_blender_sidecar.py'
        tree=ast.parse(path.read_text(encoding='utf-8'))
        # Only suppress module startup: no socket listener or Blender timers.
        self.assertIsInstance(tree.body[-1],ast.Expr)
        self.assertEqual(ast.unparse(tree.body[-1]),'register()')
        tree.body.pop()
        namespace={'__name__':'owned_read007_sidecar','__file__':str(path)}
        with patch.dict(sys.modules,{'bpy':fake}):
            exec(compile(tree,str(path),'exec'),namespace)
        observe_path=PROJECT/'tools/blender/gg_blender_observe.py'
        observe_tree=ast.parse(observe_path.read_text(encoding='utf-8'))
        wanted={'_object_mode','inspect_scene','clean_mesh'}
        functions=[node for node in observe_tree.body if isinstance(node,ast.FunctionDef) and node.name in wanted]
        self.assertEqual({node.name for node in functions},wanted)
        observe_namespace=dict(bpy=fake,_ok=namespace['_ok'],_err=namespace['_err'],
                               _meshes=lambda name:[],_armature_report=lambda obj:{},
                               _mesh_report=lambda obj:{'name':obj.name,'closed':True},
                               _one_mesh=lambda name:active,_CLEAN_MODES={'fill','voxel'},
                               anatomy_names=lambda:[],ENGINE_JOINT_CAP=128,
                               _run_ops=lambda callback:self.fail('READ_ONLY_MODE_SWITCH'))
        exec(compile(ast.Module(body=functions,type_ignores=[]),str(observe_path),'exec'),observe_namespace)
        def dispatch(command,request):
            self.callback_calls.append(command)
            if command=='inspect':return observe_namespace['inspect_scene'](request.get('name',''))
            if command=='clean':return observe_namespace['clean_mesh'](request.get('name',''),apply=request.get('apply',False))
            self.fail('Unexpected observation callback')
        observe=types.SimpleNamespace(dispatch=dispatch)
        self.resources.enter_context(patch.dict(sys.modules,{'gg_blender_observe':observe}))
        return namespace,fake,active
    def bind_sidecar(self,mode='OBJECT'):
        namespace,fake,active=self.sidecar(mode)
        calls=[]
        def call(command,**fields):
            calls.append((command,dict(fields)))
            return namespace['_handle']({'cmd':command,**fields})
        self.resources.enter_context(patch.object(self.bridge,'sidecar_call',side_effect=call))
        return calls,namespace,fake,active

    def test_actual_stdio_listing_reuses_tools_with_effects_and_original_references(self):
        requests=[dict(jsonrpc='2.0',id=1,method='initialize',params={'protocolVersion':'2025-06-18'}),
                  dict(jsonrpc='2.0',id=2,method='tools/list')]
        result=subprocess.run([sys.executable,'-X','utf8','-B',str(CANDIDATE_ROOT/'tools/blender/gg_blender_mcp.py'),'mcp','--read-only'],
                              input=''.join(json.dumps(row)+'\n' for row in requests),capture_output=True,
                              text=True,encoding='utf-8',timeout=5,cwd=PROJECT,env=self.env)
        self.assertEqual(result.returncode,0,result.stderr[-300:])
        replies=[json.loads(row) for row in result.stdout.splitlines()]
        rows=replies[1]['result']['tools']
        self.assertEqual({row['name'] for row in rows},{row['name'] for row in self.bridge.TOOLS})
        for row in rows:
            reference=row['_meta']['gg.command_reference']
            self.assertEqual(reference,dict(path='tools/blender/gg_blender_mcp.py',symbol='TOOLS',command=row['name']))
            self.assertTrue((PROJECT/reference['path']).is_file())
            self.assertNotIn('action_authority',row)
        by_name={row['name']:row for row in rows}
        self.assertTrue(by_name['scene']['annotations']['readOnlyHint'])
        self.assertFalse(by_name['clean']['annotations']['readOnlyHint'])
        self.assertEqual(by_name['screenshot']['_meta']['gg.effect_class'],'ARTIFACT_WRITE')

    def test_actual_cli_help_shares_definitions_without_contacting_blender(self):
        result=subprocess.run([sys.executable,'-X','utf8','-B',str(CANDIDATE_ROOT/'tools/blender/gg_blender_mcp.py'),'--help'],
                              capture_output=True,text=True,encoding='utf-8',timeout=5,cwd=PROJECT,env=self.env)
        self.assertEqual(result.returncode,0,result.stderr[-300:])
        self.assertIn('--read-only',result.stdout)
        self.assertIn('READ_ONLY',result.stdout)
        self.assertIn('tools/blender/gg_blender_mcp.py',result.stdout)
        self.assertIn('turnaround',result.stdout)

    def test_every_change_or_artifact_call_is_blocked_before_callback_or_file(self):
        calls=[('input',{'events':[{'action':'CLICK'}]}),('screenshot',{'path':str(self.budget.path/'capture.png')}),
               ('exec',{'code':'print(1)'}),('turnaround',{'directory':str(self.budget.path/'renders')}),
               ('deform_rig',{}),('clean',{'apply':True}),('export_glb',{'path':str(self.budget.path/'model.glb')})]
        with patch.object(self.bridge,'sidecar_call',side_effect=AssertionError('MUTATION_CALLBACK')) as callback:
            for name,args in calls:
                with self.subTest(name=name):
                    payload=self.decode(self.bridge._call_tool(name,args,read_only=True))
                    self.assertEqual(payload['error'],'BLENDER_READ_ONLY_CHANGE_BLOCKED')
                    self.assertEqual(payload['permission']['decision'],'CHANGE_BLOCKED')
                    self.assertEqual(payload['permission']['task_authorization'],'NOT_EVALUATED')
                    self.assertEqual(payload['permission']['action_authority'],'NONE')
            callback.assert_not_called()
        self.assertEqual(list(self.budget.path.iterdir()),[])

    def test_scene_inspect_and_clean_dry_run_use_actual_read_callbacks_without_mode_change(self):
        calls,namespace,fake,active=self.bind_sidecar()
        for name,args in [('scene',{}),('inspect',{}),('clean',{'apply':False})]:
            with self.subTest(name=name):
                payload=self.decode(self.bridge._call_tool(name,args,read_only=True))
                self.assertTrue(payload['ok'],payload)
                self.assertEqual(payload['permission']['decision'],'READ_ALLOWED')
                self.assertEqual(payload['permission']['task_authorization'],'NOT_EVALUATED')
                self.assertEqual(calls[-1][1]['read_only'],True)
        self.assertEqual(active.mode,'OBJECT');self.assertEqual(fake.context.mode,'OBJECT')
        self.assertEqual(self.callback_calls,['inspect','clean'])

    def test_edit_mode_is_unavailable_before_observer_mode_switch(self):
        calls,namespace,fake,active=self.bind_sidecar('EDIT')
        for name,args in [('inspect',{}),('clean',{'apply':False})]:
            with self.subTest(name=name):
                payload=self.decode(self.bridge._call_tool(name,args,read_only=True))
                self.assertEqual(payload['error'],'BLENDER_READ_ONLY_OBJECT_MODE_REQUIRED')
                self.assertEqual(payload['permission']['decision'],'READ_UNAVAILABLE')
                self.assertEqual(payload['permission']['task_authorization'],'NOT_EVALUATED')
        self.assertEqual(self.callback_calls,[])
        self.assertEqual(active.mode,'EDIT');self.assertEqual(fake.context.mode,'EDIT')

    def test_clean_apply_and_all_public_boolean_fields_are_strict(self):
        for name,key in [('clean','apply'),('deform_rig','replace'),('turnaround','orthographic')]:
            for value in ('false',0,1,None,[],{}):
                with self.subTest(name=name,key=key,value=value),patch.object(self.bridge,'sidecar_call') as callback:
                    payload=self.decode(self.bridge._call_tool(name,{key:value},read_only=True))
                    self.assertEqual(payload['error'],'BLENDER_BOOLEAN_INVALID')
                    self.assertEqual(payload['permission']['decision'],'INVALID_REQUEST')
                    callback.assert_not_called()

    def test_stale_read_availability_is_rechecked_for_changed_apply_argument(self):
        listed=copy.deepcopy(self.bridge._handle({'id':1,'method':'tools/list'},read_only=True))
        calls,namespace,fake,active=self.bind_sidecar()
        first=self.decode(self.bridge._call_tool('clean',{'apply':False},read_only=True))
        frozen=copy.deepcopy(first)
        denied=self.decode(self.bridge._call_tool('clean',{'apply':True},read_only=True))
        self.assertEqual(first,frozen)
        self.assertEqual(first['permission']['effect_class'],'READ_ONLY_OBJECT_MODE')
        self.assertEqual(denied['permission']['effect_class'],'SCENE_WRITE')
        self.assertEqual([cmd for cmd,fields in calls],['ping','clean_read_only'])
        self.assertEqual(calls[-1][1]['timeout'],self.bridge._SLOW_CMDS['clean'])
        self.assertEqual(listed,self.bridge._handle({'id':1,'method':'tools/list'},read_only=True))

    def test_mcp_request_fields_cannot_override_session_read_only_limit(self):
        with patch.object(self.bridge,'sidecar_call') as callback:
            reply=self.bridge._handle({'id':1,'method':'tools/call','params':{'name':'exec','arguments':{'code':'print(1)'},'read_only':False}},read_only=True)
            self.assertEqual(self.decode(reply['result'])['error'],'BLENDER_READ_ONLY_CHANGE_BLOCKED')
            reply=self.bridge._handle({'id':2,'method':'tools/call','params':{'name':'scene','arguments':{'read_only':False}}},read_only=True)
            self.assertEqual(self.decode(reply['result'])['error'],'BLENDER_ARGUMENT_UNKNOWN')
            callback.assert_not_called()

    def test_direct_sidecar_read_limit_blocks_writes_strict_bool_and_edit_callbacks(self):
        namespace,fake,active=self.sidecar('EDIT')
        with patch.dict(namespace,{'_dispatch':lambda request:self.fail('UNSAFE_DISPATCH')}):
            for cmd in ('exec','screenshot','turnaround','deform_rig','export_glb','input'):
                self.assertEqual(namespace['_handle']({'cmd':cmd,'read_only':True})['error'],'BLENDER_READ_ONLY_CHANGE_BLOCKED')
            self.assertEqual(namespace['_handle']({'cmd':'clean','apply':True,'read_only':True})['error'],'BLENDER_READ_ONLY_CHANGE_BLOCKED')
            for value in ('false',1,None):
                self.assertEqual(namespace['_handle']({'cmd':'clean','apply':value,'read_only':True})['error'],'BLENDER_BOOLEAN_INVALID')
            self.assertEqual(namespace['_handle']({'cmd':'scene','read_only':'true'})['error'],'BLENDER_BOOLEAN_INVALID')
            for cmd in ('inspect','clean'):
                self.assertEqual(namespace['_handle']({'cmd':cmd,'read_only':True})['error'],'BLENDER_READ_ONLY_OBJECT_MODE_REQUIRED')

    def test_transport_error_preserves_independent_original_permission_decision(self):
        with patch.object(self.bridge,'sidecar_call',return_value={'ok':False,'error':'OWNED_OFFLINE'}):
            result=self.bridge._call_tool('scene',{},read_only=True)
        frozen=copy.deepcopy(result)
        payload=self.decode(result)
        self.assertEqual(payload['error'],'OWNED_OFFLINE')
        self.assertEqual(payload['permission']['decision'],'READ_ALLOWED')
        self.assertTrue(result['isError'])
        self.bridge._call_tool('exec',{'code':'print(1)'},read_only=True)
        self.assertEqual(result,frozen)

    def test_actual_cli_parser_read_success_write_block_and_bad_json_keep_decisions(self):
        calls,namespace,fake,active=self.bind_sidecar()
        for args,expected_exit,decision in [
                (['--read-only','scene'],0,'READ_ALLOWED'),
                (['--read-only','exec','--code-file',str(self.budget.path/'does-not-exist.py')],1,'CHANGE_BLOCKED'),
                (['clean','--read-only','--args','{"apply":"false"}'],1,'INVALID_REQUEST'),
                (['scene','--read-only','--args','{'],1,'INVALID_REQUEST')]:
            with self.subTest(args=args):
                out=io.StringIO()
                with redirect_stdout(out):code=self.bridge.main(args)
                payload=json.loads(out.getvalue())
                self.assertEqual(code,expected_exit)
                self.assertEqual(payload['permission']['decision'],decision)
                self.assertEqual(payload['command_reference']['command'],args[1] if args[0]=='--read-only' else args[0])
        self.assertEqual(len(calls),1)

    def test_old_sidecar_cannot_ignore_read_only_flag_on_conditional_observation(self):
        with patch.object(self.bridge,'sidecar_call',return_value={'ok':True,'protocol':3}) as callback:
            for name,args in [('inspect',{}),('clean',{'apply':False})]:
                with self.subTest(name=name):
                    payload=self.decode(self.bridge._call_tool(name,args,read_only=True))
                    self.assertEqual(payload['error'],'BLENDER_READ_ONLY_SIDECAR_UNSUPPORTED')
                    self.assertEqual(payload['permission']['decision'],'READ_UNAVAILABLE')
                    self.assertEqual(payload['permission']['task_authorization'],'NOT_EVALUATED')
            self.assertEqual(callback.call_args_list,[(('ping',),{}),(('ping',),{})])

    def test_unavailable_sidecar_never_reaches_conditional_read_callback(self):
        with patch.object(self.bridge,'sidecar_call',return_value={'ok':False,'error':'OWNED_OFFLINE'}) as callback:
            payload=self.decode(self.bridge._call_tool('inspect',{},read_only=True))
            self.assertEqual(payload['error'],'BLENDER_READ_ONLY_SIDECAR_UNAVAILABLE')
            self.assertEqual(payload['permission']['decision'],'READ_UNAVAILABLE')
            callback.assert_called_once_with('ping')

    def test_compatible_ping_then_old_actual_handler_cannot_run_observer(self):
        namespace,fake,active=self.sidecar('EDIT')
        old_path=PROJECT/'tools/blender/gg_blender_sidecar.py'
        old_tree=ast.parse(old_path.read_text(encoding='utf-8'))
        # _dispatch retains the legacy command table below the new restriction
        # boundary. Unknown versioned read commands cannot reach an observer.
        old_node=next(node for node in old_tree.body if isinstance(node,ast.FunctionDef) and node.name=='_dispatch')
        old_node.name='_owned_old_handle'
        exec(compile(ast.Module(body=[old_node],type_ignores=[]),str(old_path),'exec'),namespace)
        old_handle=namespace['_owned_old_handle']
        calls=[]
        def swap_after_ping(command,**fields):
            calls.append((command,dict(fields)))
            return namespace['_handle']({'cmd':command,**fields}) if command=='ping' else old_handle({'cmd':command,**fields})
        with patch.object(self.bridge,'sidecar_call',side_effect=swap_after_ping):
            for name in ('inspect','clean'):
                payload=self.decode(self.bridge._call_tool(name,{},read_only=True))
                self.assertEqual(payload['error'],'BLENDER_READ_ONLY_SIDECAR_UNSUPPORTED')
                self.assertEqual(payload['permission']['decision'],'READ_UNAVAILABLE')
                self.assertEqual(payload['command_reference']['command'],name)
        self.assertEqual([cmd for cmd,fields in calls],['ping','inspect_read_only','ping','clean_read_only'])
        self.assertEqual(calls[1][1]['timeout'],self.bridge._SLOW_CMDS['inspect'])
        self.assertEqual(calls[3][1]['timeout'],self.bridge._SLOW_CMDS['clean'])
        self.assertEqual(self.callback_calls,[])
        self.assertEqual(fake.context.mode,'EDIT');self.assertEqual(active.mode,'EDIT')

    def test_versioned_read_only_sidecar_commands_force_limit_at_actual_boundary(self):
        namespace,fake,active=self.sidecar()
        observed=[]
        def dispatch(request):
            observed.append(dict(request))
            return {'ok':True}
        with patch.dict(namespace,{'_dispatch':dispatch}):
            self.assertTrue(namespace['_handle']({'cmd':'inspect_read_only','read_only':False})['ok'])
            self.assertEqual(observed,[{'cmd':'inspect','read_only':True}])
            self.assertEqual(namespace['_handle']({'cmd':'clean_read_only','read_only':False,'apply':True})['error'],
                             'BLENDER_READ_ONLY_CHANGE_BLOCKED')
            self.assertEqual(len(observed),1)
            fake.context.mode='EDIT';active.mode='EDIT'
            self.assertEqual(namespace['_handle']({'cmd':'inspect_read_only','read_only':False})['error'],
                             'BLENDER_READ_ONLY_OBJECT_MODE_REQUIRED')
            self.assertEqual(len(observed),1)

    def test_malformed_scalar_fields_never_dispatch_and_keep_original_reference(self):
        cases=[('clean','merge','invalid'),('clean','merge',True),('clean','merge',float('nan')),
               ('clean','merge',float('inf')),('clean','merge',10**400),
               ('clean','sides',True),('clean','voxel_factor',2.5),
               ('turnaround','size',None),('turnaround','size',float('nan')),
               ('scene','unexpected',1),('inspect','name',[])]
        with patch.object(self.bridge,'sidecar_call') as callback:
            for name,key,value in cases:
                with self.subTest(name=name,key=key,value=repr(value)[:30]):
                    reply=self.bridge._handle({'id':1,'method':'tools/call','params':{'name':name,'arguments':{key:value}}},read_only=True)
                    payload=self.decode(reply['result'])
                    self.assertEqual(payload['permission']['decision'],'INVALID_REQUEST')
                    self.assertEqual(payload['command_reference']['command'],name)
                    self.assertTrue(reply['result']['isError'])
            callback.assert_not_called()

    def test_actual_mcp_serve_survives_bad_numeric_request_then_reads_scene(self):
        calls,namespace,fake,active=self.bind_sidecar()
        requests=[{'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'clean','arguments':{'merge':'invalid'}}}]
        for index,value in enumerate(([],'',0,False,None),2):
            requests.append({'jsonrpc':'2.0','id':index,'method':'tools/call','params':{'name':'scene','arguments':value}})
        requests.extend([{'jsonrpc':'2.0','id':7,'method':'tools/call','params':{'name':'scene'}},
                         {'jsonrpc':'2.0','id':8,'method':'tools/call','params':{'name':'scene','arguments':{}}}])
        raw=''.join(json.dumps(row)+'\n' for row in requests).encode()
        incoming=io.TextIOWrapper(io.BytesIO(raw),encoding='utf-8')
        output_bytes=io.BytesIO();outgoing=io.TextIOWrapper(output_bytes,encoding='utf-8')
        with patch.object(sys,'stdin',incoming),patch.object(sys,'stdout',outgoing):
            code=self.bridge.serve(read_only=True)
            outgoing.flush()
        replies=[json.loads(row) for row in output_bytes.getvalue().splitlines()]
        self.assertEqual(code,0);self.assertEqual(len(replies),8)
        bad=self.decode(replies[0]['result'])
        self.assertEqual(bad['permission']['decision'],'INVALID_REQUEST')
        self.assertEqual(bad['error'],'BLENDER_NUMBER_INVALID')
        self.assertEqual(bad['command_reference']['command'],'clean')
        for reply in replies[1:6]:
            payload=self.decode(reply['result'])
            self.assertEqual(payload['permission']['decision'],'INVALID_REQUEST')
            self.assertEqual(payload['error'],'BLENDER_ARGUMENTS_INVALID')
            self.assertEqual(payload['command_reference']['command'],'scene')
        for reply in replies[6:]:
            good=self.decode(reply['result'])
            self.assertTrue(good['ok'])
            self.assertEqual(good['permission']['decision'],'READ_ALLOWED')
        self.assertEqual([cmd for cmd,fields in calls],['scene','scene'])

    def test_existing_unrestricted_path_does_not_claim_a_new_authorization(self):
        with patch.object(self.bridge,'sidecar_call',return_value={'ok':True,'stdout':'owned fake result'}) as callback:
            payload=self.decode(self.bridge._call_tool('exec',{'code':'print(1)'}))
        self.assertEqual(payload['permission']['restriction'],'EXISTING_UNRESTRICTED_PATH')
        self.assertEqual(payload['permission']['decision'],'NOT_EVALUATED')
        self.assertEqual(payload['permission']['task_authorization'],'NOT_EVALUATED')
        self.assertEqual(payload['permission']['action_authority'],'NONE')
        callback.assert_called_once_with('exec',code='print(1)')


if __name__=='__main__':unittest.main()
