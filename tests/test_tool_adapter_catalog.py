"""Actual declarative tool boundaries and native receipts, no main/adapter start."""
import ast
from contextlib import ExitStack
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
import time
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget

PROJECT=next(p for p in Path(__file__).resolve().parents if (p/'backend/workbench_registry.py').is_file())
SOURCE=Path(os.environ.get('GG_TOOL_CATALOG_TEST_SOURCE',PROJECT/'backend/workbench_registry.py'))
CATALOG_COUNTS={}

class ToolAdapterCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location('owned_tool_registry',SOURCE)
        cls.registry=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.registry)
        started=time.perf_counter();cls.catalog=cls.registry.tool_adapter_catalog(PROJECT)
        catalog_seconds=round(time.perf_counter()-started,4)
        CATALOG_COUNTS.update(catalog_seconds=catalog_seconds,adapters={row['id']:len(row['operations']) for row in cls.catalog['adapters']},
                              entrypoints=len(cls.catalog['entrypoints']),
                              unknown={row['id']:len(row['unknown']) for row in cls.catalog['adapters']})
    def setUp(self):
        self.contexts=ExitStack();self.addCleanup(self.contexts.close)
        outer=self.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-tool-catalog-case-'))
        self.budget=self.contexts.enter_context(ArtifactBudget(Path(outer)))
        self.contexts.enter_context(patch.dict(os.environ,{'TEMP':str(self.budget.path),'TMP':str(self.budget.path)}))
    def tearDown(self):self.budget.check_budget()
    def adapter(self,name):return next(row for row in self.catalog['adapters'] if row['id']==name)
    def operation(self,adapter,name):
        return next(row for row in self.adapter(adapter)['operations'] if row['operation']==name)
    def copy_definitions(self):
        reader=self.registry._ToolDefinitions(PROJECT)
        from backend.tool_adapter_scope import definitions, ROOT_ENTRYPOINTS
        for adapter,_,path,symbol,_ in self.registry._TOOL_ADAPTERS: definitions(reader,adapter,path,symbol)
        for entry in ROOT_ENTRYPOINTS: reader.source(entry)
        root=self.budget.path/'project';root.mkdir()
        aliases={entry[:-3]+".cmd" if entry.endswith(".py") else entry+".cmd" for entry in ROOT_ENTRYPOINTS}
        for relative in set(reader.sources)|aliases:
            target=root/relative;target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes((PROJECT/relative).read_bytes())
        return root
    def test_current_definitions_cover_actual_six_boundaries_and_terminal_transitive_origins(self):
        self.assertEqual(set(CATALOG_COUNTS['adapters']),{'desktop','web','flow','blender','safe-tools','terminal','eyes','knowledge','laser','model','game-workflows','research','panel','local-testnet','setup'})
        # Current declared surfaces include FLOW decision_prepare/observe,
        # the five collection commands, study request, and source import/reading/report
        # operations. A counted declaration never claims working integration.
        for name,count in [('desktop',9),('web',20),('flow',20),('blender',11),('safe-tools',5),('terminal',259),('eyes',8),('knowledge',40),('laser',3),('model',9),('game-workflows',21),('research',76),('panel',7),('local-testnet',30),('setup',2)]:
            self.assertEqual(len(self.adapter(name)['operations']),count)
            self.assertNotEqual(self.adapter(name)['status'],'UNAVAILABLE',self.adapter(name)['gaps'])
        terminal=self.adapter('terminal')
        study=self.operation('knowledge','study')
        self.assertEqual(study['effect'],'LOCAL_STATE_WRITE')
        self.assertIsNone(study['read_variant'])
        self.assertGreater(len(terminal['operations']),47)
        self.assertEqual(terminal['gaps'],[])
        origins={row['reference']['path'] for row in terminal['operations']}
        self.assertIn('backend/terminal_service.py',origins)
        self.assertIn('backend/lan_dag_runtime.py',origins)
        self.assertIn('backend/gg_protocol_runtime.py',origins)
        self.assertGreater(len(origins),5)
        for row in self.catalog['operations']:
            ref=row['reference'];raw=(PROJECT/ref['path']).read_bytes()
            self.assertEqual(ref['source_sha256'],hashlib.sha256(raw).hexdigest())
            self.assertGreater(ref['line'],0)
            self.assertEqual(row['action_authority'],'NONE')
            self.assertEqual(row['execution'],'NOT_AVAILABLE')
    def test_discovery_cannot_import_adapters_open_network_or_write(self):
        import builtins
        from backend import platform_files
        original_import=builtins.__import__;original_open=Path.open;original_secure=platform_files.secure_open
        forbidden=('backend.desktop_operator','backend.web_operator','backend.flow_operator',
                   'backend.terminal_service','backend.safe_tool_runner','gg_blender')
        calls=[]
        def importing(name,*args,**kwargs):
            if name.startswith(forbidden):raise AssertionError('ADAPTER_IMPORT')
            return original_import(name,*args,**kwargs)
        def opening(path,mode='r',*args,**kwargs):
            calls.append(mode)
            self.assertFalse(any(flag in mode for flag in 'wax+'),'DISCOVERY_WRITE')
            return original_open(path,mode,*args,**kwargs)
        def secured(path,flags,*args,**kwargs):
            calls.append(flags)
            self.assertEqual(flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND),0,'DISCOVERY_WRITE')
            return original_secure(path,flags,*args,**kwargs)
        with patch.object(builtins,'__import__',side_effect=importing),patch.object(Path,'open',opening),\
             patch.object(platform_files,'secure_open',side_effect=secured),\
             patch.object(socket,'socket',side_effect=AssertionError('NETWORK_START')),\
             patch.object(subprocess,'Popen',side_effect=AssertionError('PROCESS_START')):
            catalog=self.registry.tool_adapter_catalog(PROJECT)
        self.assertEqual(len(catalog['adapters']),15);self.assertTrue(calls)
        self.assertEqual(catalog['execution'],'NOT_AVAILABLE')
    def test_effects_do_not_reuse_green_risk_and_keep_real_lifecycle_artifact_gaps(self):
        self.assertTrue(self.operation('desktop','FIND')['read_only'])
        self.assertEqual(self.operation('desktop','SNAPSHOT')['read_variant'],{'visual':False})
        for name in ('MOVE','HOVER','REQUEST_TESTNET_APPROVAL'):
            self.assertFalse(self.operation('desktop',name)['read_only'])
        for name in ('SNAPSHOT','RELOAD','BACK','TAB_CLOSE','TAB_NEW'):
            self.assertFalse(self.operation('web',name)['read_only'])
        self.assertEqual(self.operation('web','SNAPSHOT')['effect'],'OBSERVATION_AND_ARTIFACT')
        for name in ('status','result','wait'):
            self.assertEqual(self.operation('flow',name)['effect'],'STATUS_WITH_LIFECYCLE_EFFECT')
            self.assertFalse(self.operation('flow',name)['read_only'])
        for name in ('jobs','detail'):self.assertTrue(self.operation('flow',name)['read_only'])
        for name in ('READ','SEARCH','GIT'):self.assertTrue(self.operation('safe-tools',name)['read_only'])
        for name in ('RUN','TEST'):self.assertFalse(self.operation('safe-tools',name)['read_only'])
        self.assertFalse(self.operation('terminal','status')['read_only'])
        self.assertEqual(self.operation('terminal','status')['effect'],'STATUS_WITH_LIFECYCLE_AND_STORAGE_EFFECT')
        self.assertTrue(self.operation('terminal','help')['read_only'])
        self.assertEqual(self.operation('terminal','help')['read_variant'],
                         {'json':True,'command':'help','requires_initialized_service':False})
        self.assertFalse(self.operation('terminal','activity')['read_only'])
        self.assertEqual(self.operation('terminal','activity')['effect'],'STATUS_WITH_STORAGE_EFFECT')
        self.assertTrue(self.operation('terminal','help')['example'].endswith(' --json --command help'))
        self.assertEqual(self.operation('flow','wait')['alias_of'],'status')
        self.assertEqual(self.operation('flow','wait')['reference']['symbol'],'wait')
        self.assertEqual(self.adapter('flow')['native_operation_count'],18)
        self.assertTrue(self.operation('flow','outcomes')['read_only'])
        self.assertFalse(self.operation('flow','record_outcome')['read_only'])
        self.assertFalse(self.operation('flow','revise_plan')['read_only'])
        self.assertIn('review-outcome',[row['command'] for row in self.operation('flow','record_outcome')['cli_aliases']])
        for op in ('prose_analyze','prose_review'):
            self.assertTrue(self.operation('research','workbench.'+op)['read_only'])
        for op in ('create','append','assess','draft','open_experiment','list_experiments','source','report','export'):
            self.assertFalse(self.operation('research','workbench.experiment_'+op)['read_only'])
        for op in ('catalog','open','input','extract','apply_candidate','update','export'):
            row=self.operation('panel',op)
            self.assertEqual(row['effect'],'PURE_LOCAL_DATA')
            self.assertEqual(row['read_variant'],{'input_transport':'JSON_STDIN','files_opened':False,'external_effects':False})
        from backend.tool_adapter_scope import effect
        self.assertEqual(effect('panel','unknown-execute'),('UNKNOWN',None))
    def test_actual_blender_metadata_preserves_conditional_read_and_write_distinctions(self):
        self.assertEqual(self.operation('blender','clean')['read_variant'],
                         {'read_only':True,'apply':False,'requires_mode':'OBJECT'})
        self.assertEqual(self.operation('blender','inspect')['read_variant'],
                         {'read_only':True,'requires_mode':'OBJECT'})
        for name in ('status','scene'):self.assertEqual(self.operation('blender',name)['read_variant'],{'read_only':True})
        for name in ('input','screenshot','exec','turnaround','deform_rig','export_glb'):
            self.assertFalse(self.operation('blender',name)['read_only'],name)
    def test_public_entrypoint_scope_keeps_unreviewed_ingresses_visible(self):
        entries={row['entry']:row for row in self.catalog['entrypoints']}
        self.assertEqual(len(entries),15)
        self.assertEqual(entries['gg-blender']['adapter'],'blender')
        self.assertEqual(entries['gg-cli.py']['adapter'],'terminal')
        for name in ('gg-knowledge','gg-research','gg-model','gg-game-workflows','gg-eyes','gg-local-testnet','gg-laser','gg-setup','gg-panel'):
            self.assertEqual(entries[name]['status'],'INVENTORIED')
            expected={'gg-knowledge':'knowledge','gg-research':'research','gg-model':'model','gg-game-workflows':'game-workflows',
                'gg-eyes':'eyes','gg-local-testnet':'local-testnet','gg-laser':'laser','gg-setup':'setup','gg-panel':'panel'}
            self.assertEqual(entries[name]['adapter'],expected[name])
            self.assertEqual(len(entries[name]['aliases']),1)
            self.assertEqual(entries[name]['aliases'][0]['status'],'DECLARED_FORWARDER')
        self.assertEqual(entries['gg-firefox']['status'],'UNREVIEWED')
        self.assertIsNone(entries['gg-firefox']['adapter'])
        self.assertEqual(self.catalog['status'],'PARTIAL')
    def test_new_real_declared_command_is_discovered_as_unknown_not_invented_read(self):
        root=self.copy_definitions();path=root/'backend/terminal_service.py'
        text=path.read_text(encoding='utf-8')
        self.assertIn('COMMANDS={',text)
        path.write_text(text.replace('COMMANDS={',"COMMANDS={'owned.unreviewed_operation':set(),",1),encoding='utf-8')
        catalog=self.registry.tool_adapter_catalog(root)
        terminal=next(row for row in catalog['adapters'] if row['id']=='terminal')
        row=next(row for row in terminal['operations'] if row['operation']=='owned.unreviewed_operation')
        self.assertEqual(row['effect'],'UNKNOWN');self.assertFalse(row['read_only'])
        self.assertIn(row['operation'],terminal['unknown'])
        self.assertEqual(row['reference']['path'],'backend/terminal_service.py')
    def test_reference_rejects_unknown_traversal_private_and_cross_adapter_inputs(self):
        cases=[('../private','FIND'),('desktop','../../secret'),('desktop','auth.json'),
               ('desktop','scene'),('BLENDER','scene'),('blender','exec/../../secret'),('blender',None),(None,'scene')]
        for adapter,operation in cases:
            with self.subTest(adapter=adapter,operation=operation),self.assertRaisesRegex(ValueError,'TOOL_COMMAND_UNREGISTERED'):
                self.registry.tool_command_reference(adapter,operation,repo_root=PROJECT)
        fake=self.registry._TOOL_ADAPTERS+(('owned-bad','Bad','backend/../private.py','COMMANDS',None),)
        with patch.object(self.registry,'_TOOL_ADAPTERS',fake),self.assertRaisesRegex(ValueError,'TOOL_COMMAND_UNREGISTERED'):
            self.registry.tool_command_reference('owned-bad','status',repo_root=PROJECT)
    def test_reference_raw_crlf_bom_revision_matches_real_data_vault_and_refreshes(self):
        from backend import data_vault
        root=self.copy_definitions();path=root/'backend/desktop_operator.py'
        raw=b'\xef\xbb\xbf'+path.read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        path.write_bytes(raw)
        before=self.registry.tool_command_reference('desktop','FIND',repo_root=root)
        document=data_vault.read_file({'gg':('Owned source',root,None)},'gg','backend/desktop_operator.py')
        self.assertEqual(before['source_sha256'],document['revision'])
        self.assertEqual(before['source_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertTrue(before['read_only'])
        path.write_bytes(b'# owned source revision\r\n'+raw[3:])
        after=self.registry.tool_command_reference('desktop','FIND',repo_root=root)
        self.assertNotEqual(before['source_sha256'],after['source_sha256'])
        self.assertEqual(after['line'],before['line']+1)
        self.assertEqual(before['source_sha256'],hashlib.sha256(raw).hexdigest())
    def test_regular_file_swapped_before_secure_open_is_rejected(self):
        from backend import platform_files
        root=self.copy_definitions();path=root/'backend/desktop_operator.py'
        other=self.budget.path/'other.py';other.write_text("ACTIONS=('UNRELATED',)\n",encoding='utf-8')
        original=platform_files.secure_open
        def switched(target,*args,**kwargs):
            if Path(target)==path:return original(other,*args,**kwargs)
            return original(target,*args,**kwargs)
        with patch.object(platform_files,'secure_open',side_effect=switched):
            row=next(row for row in self.registry.tool_adapter_catalog(root)['adapters'] if row['id']=='desktop')
        self.assertEqual(row['status'],'UNAVAILABLE');self.assertEqual(row['operations'],[])
    def test_unsupported_update_and_source_budget_are_explicit_not_silent_coverage(self):
        root=self.copy_definitions();path=root/'backend/terminal_service.py'
        with path.open('a',encoding='utf-8') as handle:handle.write('\nCOMMANDS.update(unknown_dynamic_source())\n')
        catalog=self.registry.tool_adapter_catalog(root)
        terminal=next(row for row in catalog['adapters'] if row['id']=='terminal')
        self.assertIn('UNSUPPORTED_DECLARATION_UPDATE',terminal['gaps'])
        self.assertEqual(terminal['status'],'PARTIAL')
        self.assertGreater(len(terminal['operations']),47)
        (root/'backend/desktop_operator.py').write_bytes(b'#'+b'x'*self.registry._TOOL_SOURCE_BYTES)
        catalog=self.registry.tool_adapter_catalog(root)
        desktop=next(row for row in catalog['adapters'] if row['id']=='desktop')
        self.assertEqual(desktop['status'],'UNAVAILABLE');self.assertEqual(desktop['operations'],[])
    def test_result_view_preserves_actual_safe_tool_strict_schema_and_independent_snapshots(self):
        from backend import safe_tool_contract as contract
        tree=ast.parse((PROJECT/'backend/safe_tool_runner.py').read_text(encoding='utf-8'))
        function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_response')
        scope={'Any':object,'contract':contract,'PROCESS_OUTPUT_MAX_BYTES':32768,
               '_sha256':lambda value:hashlib.sha256(value).hexdigest()}
        exec(compile(ast.Module(body=[function],type_ignores=[]),'<actual safe tool response>','exec'),scope)
        request={'request_id':'tool-'+'a'*32,'profile':'READ'}
        native=scope['_response'](request,status='PASS',output='Owned result',backend='IN_PROCESS_TRACKED_READ')
        original=copy.deepcopy(native)
        first=self.registry.tool_result_view('safe-tools','READ',native,repo_root=PROJECT)
        self.assertEqual(native,original);self.assertEqual(first['native_result'],original)
        contract.validate_response(first['native_result'],request['request_id'],'READ')
        self.assertNotIn('command_reference',first['native_result'])
        self.assertEqual(first['permission']['native_report']['fields']['effect_class'],'READ_ONLY')
        self.assertEqual(first['permission']['evaluation'],'NOT_EVALUATED')
        native['output']='Later input changed'
        second=self.registry.tool_result_view('safe-tools','READ',native,repo_root=PROJECT)
        second['permission']['native_report']['fields']['effect_class']='OWNED_LATER_CHANGE'
        self.assertEqual(first['native_result']['output'],'Owned result')
        self.assertEqual(first['permission']['native_report']['fields']['effect_class'],'READ_ONLY')
    def test_actual_mcp_error_receipt_keeps_error_permission_and_reference_without_callback(self):
        request={'jsonrpc':'2.0','id':1,'method':'tools/call',
                 'params':{'name':'clean','arguments':{'apply':'false'}}}
        response=subprocess.run([sys.executable,'-X','utf8','-B',str(PROJECT/'tools/blender/gg_blender_mcp.py'),'mcp','--read-only'],
            input=json.dumps(request)+'\n',capture_output=True,text=True,encoding='utf-8',timeout=5,cwd=PROJECT)
        self.assertEqual(response.returncode,0,response.stderr[-300:])
        native=json.loads(response.stdout)['result']
        self.assertTrue(native['isError'])
        result=self.registry.tool_result_view('blender','clean',native,repo_root=PROJECT)
        self.assertEqual(result['native_result'],native)
        self.assertEqual(result['permission']['native_report']['fields']['decision'],'INVALID_REQUEST')
        self.assertEqual(result['command_reference']['operation'],'clean')
        self.assertEqual(result['permission']['evaluation'],'NOT_EVALUATED')
    def test_native_operation_mismatch_and_missing_binding_remain_explicit(self):
        for adapter,requested,native in [
            ('desktop','SNAPSHOT',{'action':'CLICK','ok':True,'action_authority':'NONE'}),
            ('web','SNAPSHOT',{'action':'TAB_CLOSE','ok':True,'action_authority':'NONE'}),
            ('blender','scene',{'_meta':{'gg.command_reference':{'command':'exec'}}}),
            ('safe-tools','READ',{'profile':'RUN','status':'PASS'})]:
            with self.subTest(adapter=adapter):
                value=self.registry.tool_result_view(adapter,requested,native,repo_root=PROJECT)
                self.assertEqual(value['operation_binding']['status'],'MISMATCH')
                self.assertEqual(value['permission']['operation_binding'],'MISMATCH')
                self.assertEqual(value['reference_role'],'REQUESTED_OPERATION')
                self.assertEqual(value['permission']['evaluation'],'NOT_EVALUATED')
        value=self.registry.tool_result_view('blender','scene',{'ok':True},repo_root=PROJECT)
        self.assertEqual(value['operation_binding']['status'],'NOT_VERIFIED')
        declared=self.registry.tool_result_view('desktop','FIND',{'action':'FIND','ok':True},repo_root=PROJECT)
        self.assertEqual(declared['operation_binding']['status'],'DECLARED_MATCH')
        self.assertEqual(declared['permission']['evaluation'],'NOT_EVALUATED')
        self.assertEqual(declared['operation_binding']['provenance'],'CALLER_SUPPLIED_NATIVE_RESULT')
    def test_missing_malformed_or_arbitrary_native_permission_never_becomes_catalog_authority(self):
        for native in ({'ok':False,'error':'OWNED_OFFLINE'},['owned'],None,{'permission':{}},
                       {'permission':{'decision':{'nested':'unsafe'}}},
                       {'permission':{'access_token':'MUST_NOT_PROMOTE'}}):
            with self.subTest(kind=type(native).__name__):
                result=self.registry.tool_result_view('blender','scene',native,repo_root=PROJECT)
                self.assertEqual(result['native_result'],native)
                self.assertEqual(result['permission']['report_status'],'NOT_REPORTED')
                self.assertEqual(result['permission']['evaluation'],'NOT_EVALUATED')
                self.assertEqual(result['permission']['action_authority'],'NONE')
        for native in (float('nan'),object(),'x'*(self.registry._TOOL_RESULT_BYTES+1)):
            with self.assertRaisesRegex(ValueError,'TOOL_NATIVE_RESULT_INVALID'):
                self.registry.tool_result_view('blender','scene',native,repo_root=PROJECT)

    def test_reference_actual_blender_names_point_to_their_own_entries(self):
        path=PROJECT/'tools/blender/gg_blender_mcp.py';raw=path.read_bytes()
        tree=ast.parse(raw.decode('utf-8-sig'))
        declaration=next(n for n in tree.body if isinstance(n,ast.Assign)
                         and any(isinstance(t,ast.Name) and t.id=='TOOLS' for t in n.targets)).value
        expected={}
        for row in declaration.elts:
            for key,value in zip(row.keys,row.values):
                if isinstance(key,ast.Constant) and key.value=='name':expected[value.value]=value.lineno
        self.assertEqual(len(expected),10)
        self.assertGreater(expected['scene'],declaration.lineno)
        for operation,line in expected.items():
            with self.subTest(operation=operation):
                ref=self.registry.tool_command_reference('blender',operation,repo_root=PROJECT)
                self.assertEqual(ref['line'],line)
                self.assertEqual(ref['line_kind'],'OPERATION')
                self.assertEqual(ref['source_sha256'],hashlib.sha256(raw).hexdigest())
                self.assertTrue(ref['read_only']);self.assertEqual(ref['action_authority'],'NONE')
    def test_reference_actual_web_multiline_actions_point_to_each_literal(self):
        raw=(PROJECT/'backend/web_operator.py').read_bytes();tree=ast.parse(raw.decode('utf-8-sig'))
        declaration=next(n for n in tree.body if isinstance(n,ast.Assign)
                         and any(isinstance(t,ast.Name) and t.id=='ACTIONS' for t in n.targets)).value
        expected={part.value:part.lineno for part in declaration.elts}
        self.assertGreater(len(set(expected.values())),1)
        for operation,line in expected.items():
            with self.subTest(operation=operation):
                ref=self.registry.tool_command_reference('web',operation,repo_root=PROJECT)
                self.assertEqual(ref['line'],line)
                self.assertEqual(ref['line_kind'],'OPERATION')
    def test_reference_owned_desktop_multiline_bom_crlf_matches_literals_and_vault_revision(self):
        from backend import data_vault
        root=self.copy_definitions();path=root/'backend/desktop_operator.py'
        text=path.read_bytes().decode('utf-8-sig').replace('\r\n','\n')
        tree=ast.parse(text);declaration=next(n for n in tree.body if isinstance(n,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id=='ACTIONS' for t in n.targets))
        names=[part.value for part in declaration.value.elts]
        lines=text.splitlines(keepends=True)
        replacement='ACTIONS = (\n'+''.join('    '+repr(name)+',\n' for name in names)+')\n'
        text=''.join(lines[:declaration.lineno-1])+replacement+''.join(lines[declaration.end_lineno:])
        raw=b'\xef\xbb\xbf'+text.replace('\n','\r\n').encode('utf-8');path.write_bytes(raw)
        expected={name:next(i for i,line in enumerate(text.splitlines(),1)
                           if line=='    '+repr(name)+',') for name in names}
        self.assertNotEqual(expected['MOVE'],expected['FIND'])
        document=data_vault.read_file({'gg':('Owned source',root,None)},'gg','backend/desktop_operator.py')
        for name,line in expected.items():
            with self.subTest(operation=name):
                ref=self.registry.tool_command_reference('desktop',name,repo_root=root)
                self.assertEqual(ref['line'],line)
                self.assertEqual(ref['line_kind'],'OPERATION')
                self.assertEqual(ref['source_sha256'],hashlib.sha256(raw).hexdigest())
                self.assertEqual(ref['source_sha256'],document['revision'])
    def test_operation_lines_supported_literal_shapes_and_aliases_ignore_values(self):
        root=self.budget.path/'shapes';(root/'backend').mkdir(parents=True)
        shapes={
            'tuple':"ACTIONS=(\n 'first',\n 'second',\n)\n",
            'list':"ACTIONS=[\n 'first',\n 'second',\n]\n",
            'set':"ACTIONS={\n 'first',\n 'second',\n}\n",
            'frozenset_alias':"NAMES=(\n 'first',\n 'second',\n)\nACTIONS=frozenset(NAMES)\n",
            'set_alias':"NAMES=[\n 'first',\n 'second',\n]\nACTIONS=set(NAMES)\n",
            'name_alias':"FIRST='first'\nSECOND='second'\nNAMES=(FIRST,SECOND)\nACTIONS=NAMES\n",
            'set_union':"FIRST={\n 'first',\n}\nACTIONS=FIRST | frozenset({\n 'second',\n})\n",
            'dict_union':"FIRST={\n 'first':{'second'},\n}\nACTIONS=FIRST | {\n 'second':{'first'},\n}\n",
            'inline_update':"ACTIONS={\n 'first':{'second'},\n}\nACTIONS.update({\n 'second':{'first'},\n})\n",
        }
        for label,text in shapes.items():
            with self.subTest(shape=label):
                relative='backend/'+label+'.py';raw=text.encode('utf-8');(root/relative).write_bytes(raw)
                _,origins,gaps=self.registry._ToolDefinitions(root).definition(relative,'ACTIONS')
                tree=ast.parse(text);expected={}
                for node in tree.body:
                    if isinstance(node,ast.Assign):
                        value=node.value
                        if isinstance(value,ast.Constant):expected[value.value]=value.lineno
                        elif isinstance(value,(ast.Tuple,ast.List,ast.Set)):
                            expected.update({p.value:p.lineno for p in value.elts if isinstance(p,ast.Constant)})
                        elif isinstance(value,ast.Dict):expected.update({p.value:p.lineno for p in value.keys})
                        elif isinstance(value,ast.BinOp):
                            right=value.right.args[0] if isinstance(value.right,ast.Call) else value.right
                            parts=right.keys if isinstance(right,ast.Dict) else right.elts
                            expected.update({p.value:p.lineno for p in parts})
                    elif isinstance(node,ast.Expr):
                        expected.update({p.value:p.lineno for p in node.value.args[0].keys})
                self.assertEqual(set(origins),{'first','second'});self.assertEqual(gaps,[])
                for name,ref in origins.items():
                    self.assertEqual(ref['line'],expected[name])
                    self.assertEqual(ref['line_kind'],'OPERATION')
                    self.assertEqual(ref['source_sha256'],hashlib.sha256(raw).hexdigest())
    def test_operation_lines_tool_name_entries_not_matching_descriptions_and_known_fallback(self):
        root=self.budget.path/'entries';(root/'backend').mkdir(parents=True)
        text=("SCENE={\n 'description':'second',\n 'name':\n 'first',\n}\n"
              "TOOLS=[SCENE,{\n 'description':'first',\n 'name':\n 'second',\n}]\n"
              "ACTIONS=dict([\n ('first',{'first'}),\n ('second',{'second'}),\n])\n")
        raw=text.encode('utf-8');(root/'backend/entries.py').write_bytes(raw)
        reader=self.registry._ToolDefinitions(root)
        _,origins,_=reader.definition('backend/entries.py','TOOLS')
        self.assertEqual(origins['first']['line'],4);self.assertEqual(origins['second']['line'],9)
        self.assertTrue(all(row['line_kind']=='OPERATION' for row in origins.values()))
        _,origins,_=reader.definition('backend/entries.py','ACTIONS')
        self.assertEqual(set(origins),{'first','second'})
        self.assertTrue(all(row['line_kind']=='DECLARATION' and row['line']==11 for row in origins.values()))

if __name__=='__main__':unittest.main()
