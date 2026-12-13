"""Real source references, incremental parse reuse, CLI, Qt and dirty guard."""
import ast
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
from PySide6.QtCore import QObject,QUrl,Signal,Slot
from PySide6.QtWidgets import QApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtQml import QQmlComponent,QQmlEngine
from PySide6.QtTest import QTest
from backend import knowledge_code_map as code,knowledge_atlas as atlas
from backend.knowledge_host import KnowledgeHost
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
from tests.test_command_palette import main_function

PROJECT=Path(__file__).resolve().parents[1]

class Bridge(QObject):
 codeNavigationReady=Signal(str)
 knowledgeUpdated=Signal(str);knowledgeImportFinished=Signal(str);knowledgePageReady=Signal(str)
 def __init__(self,root):
  super().__init__();self.host=KnowledgeHost(root=root);self.host.navigationReady.connect(self.codeNavigationReady.emit);self.host.updated.connect(self.knowledgeUpdated.emit)
 @Slot(str,result=bool)
 def codeNavigation(self,raw):return self.host.code_navigation(raw)
 @Slot(str,str,result=str)
 def knowledgeSnapshot(self,query,kind):return self.host.snapshot(query,kind)
 @Slot(str,result=str)
 def knowledgeDetail(self,node):return self.host.detail(node)
 @Slot(str,result=str)
 def knowledgeScene(self,node):return self.host.scene(node)

class NavigationTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
 def setUp(self):
  temporary=self.enterContext(TemporaryDirectory(prefix='gg-code-nav-'));self.budget=self.enterContext(ArtifactBudget(Path(temporary)));self.base=self.budget.path/'project';self.base.mkdir();self.store=self.budget.path/'state'
  self.write('lib.py','def compute(value):\n    return value+1\n')
  self.write('feature.py','from lib import compute\nasync def render(value):\n    return compute(value)\n')
  self.write('tests/test_feature.py','from feature import render\ndef test_render():\n    return render(2)\n')
  self.write('unrelated.py','def other():\n    return 17\n')
  self.addCleanup(self.budget.check_budget)
 def write(self,name,text):
  path=self.base/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text,encoding='utf-8');return path
 def update(self,**kwargs):
  result=code.navigation_update(self.base,root=self.store,**kwargs);self.assertEqual(result['status'],'CODE_NAV_READY',result);return result
 def reference(self,result,name):return next(code._reference(result['state'],n) for n in result['state']['nodes'] if n['name']==name and n['kind'] not in {'CALL','TEST_CALL','FILE'})
 def test_definition_call_test_exact_revisions_no_target_execution_and_scoped_first_hit(self):
  marker=self.budget.path/'executed';self.write('never.py',f"open({str(marker)!r},'w').write('bad')\n")
  self.write('tests-old.py','def misleading_prefix():\n    return 0\n')
  progress=[];order=[];facts=code._facts
  def recorded(row,data):order.append(row['file']);return facts(row,data)
  with patch.object(code,'_facts',side_effect=recorded):result=self.update(scope='tests',query='test_render',progress=progress.append)
  self.assertEqual(order[0],'tests/test_feature.py')
  self.assertEqual(len(progress),1);self.assertEqual(progress[0]['evidence'][0]['reference']['file'],'tests/test_feature.py')
  self.assertLessEqual(result['state']['timings']['first_usable_ms'],result['state']['timings']['complete_ms'])
  links=result['state']['links'];self.assertTrue(any(e['relation_type']=='TEST_CALL_REFERENCE' and e['target']=='feature.py' for e in links))
  self.assertTrue(any(e['relation_type']=='CALL_REFERENCE' and e['target']=='lib.py' for e in links));self.assertTrue(all(e['runtime']=='NOT_ESTABLISHED' for e in links))
  call=next(n for n in result['state']['nodes'] if n['kind']=='CALL' and n['name']=='compute');opened_call=code.navigation_open(code._reference(result['state'],call),root=self.store)
  self.assertEqual(opened_call['reference']['line'],3);self.assertEqual(opened_call['document']['label'],'feature.py')
  ref=self.reference(result,'compute');opened=code.navigation_open(ref,root=self.store);self.assertEqual(opened['status'],'CODE_NAV_SOURCE');self.assertEqual(opened['document']['text'],(self.base/'lib.py').read_bytes().decode());self.assertFalse(opened['document']['editable'])
  self.assertFalse(marker.exists());self.assertTrue(result['state']['unresolved']);self.assertIn('NO_AST_NAVIGATION',str(code.FORMATS))
 def test_incremental_affected_exact_reverse_closure_focus_removed_and_reopen_stale(self):
  first=self.update();focus=self.reference(first,'render')['node_id'];old=self.reference(first,'compute')
  with patch.object(ast,'parse',wraps=ast.parse) as parser:again=self.update(focus=focus)
  self.assertEqual(parser.call_count,0);self.assertEqual(again['state']['revision'],first['state']['revision']);self.assertEqual(again['state']['impact']['changed_files'],[])
  self.write('lib.py','def compute(value):\n    return value+3\n')
  with patch.object(ast,'parse',wraps=ast.parse) as parser:changed=self.update()
  self.assertEqual(parser.call_count,1);self.assertEqual(changed['state']['focus'],focus);self.assertEqual(changed['state']['focus_state'],'RESOLVED')
  self.assertEqual(changed['state']['impact']['affected_files'],['feature.py','lib.py','tests/test_feature.py']);self.assertIn('unrelated.py',changed['state']['map']['reused_files'])
  self.assertTrue(any(v['file']=='tests/test_feature.py' for v in changed['state']['impact']['previous_results']))
  self.assertEqual(code.navigation_open(old,root=self.store)['reason'],'CODE_NAV_REFERENCE_STALE')
  (self.base/'feature.py').unlink();removed=self.update();self.assertEqual(removed['state']['focus_state'],'UNRESOLVED');self.assertIn(focus,removed['state']['impact']['graph_effect']['removed_node_ids'])
 def test_structure_budget_planning_and_component_compare_same_frozen_data(self):
  state=self.update();query=code.navigation_query(self.base,root=self.store,pattern='ASYNC_WITHOUT_TRY',budget=2000)
  self.assertEqual(query['status'],'CODE_NAV_QUERY');self.assertTrue(query['evidence']);self.assertTrue(all(v['name']=='render' for v in query['evidence']));self.assertLessEqual(query['used_bytes'],2000);self.assertFalse(query['planning_summary']['source_evidence'])
  ref=self.reference(state,'render');comparison=code.navigation_compare(self.base,'render',ref['node_id'],root=self.store)
  self.assertEqual(len({v['input_digest'] for v in comparison['components']}),1);self.assertTrue(all(v['target_rank'] for v in comparison['components']))
  for component in comparison['components']:
   for row in component['evidence']:self.assertEqual(code.navigation_open(row['reference'],root=self.store)['status'],'CODE_NAV_SOURCE')
  self.assertEqual(code.navigation_query(self.base,root=self.store,pattern='execute()')['reason'],'CODE_NAV_PATTERN_UNSUPPORTED')
 def test_cycle_tour_dependency_order_persistence_and_stale_stop(self):
  state=self.update();tour=code.navigation_tour(self.base,root=self.store,start=self.reference(state,'render')['node_id'],summary='An author planning note, not source evidence.')
  self.assertEqual(tour['status'],'CODE_NAV_TOUR');files=[s['reference']['file'] for s in tour['tour']['steps']];self.assertLess(files.index('lib.py'),files.index('feature.py'))
  moved=code.navigation_tour(self.base,root=self.store,move=1);self.assertEqual(moved['tour']['index'],1);self.assertEqual(code.navigation_tour(self.base,root=self.store)['tour']['index'],1)
  self.write('lib.py','from feature import render\ndef compute(value):\n    return value\n');cycle=self.update()
  self.assertEqual(code.navigation_tour(self.base,root=self.store,move=1)['reason'],'CODE_NAV_TOUR_STALE_REBUILD_REQUIRED')
  fresh=code.navigation_tour(self.base,root=self.store,start=self.reference(cycle,'render')['node_id']);self.assertTrue(fresh['tour']['cycles']);self.assertTrue(all(s['summary']['role']=='AUTHOR_SUMMARY_NOT_EVIDENCE' for s in fresh['tour']['steps']))
 def test_version_pinned_local_library_documentation_and_changed_dependency_fail_closed(self):
  self.update();dep=self.write('requirements.txt','ExampleLib==1.2.3\n');doc=self.write('docs/library.md','# ExampleLib1.2.3\ncompute(value) accepts an integer.\n')
  def digest(p):return code.hashlib.sha256(p.read_bytes()).hexdigest()
  self.write('code-map-docs.json',json.dumps({'schema':'gg.code-map-docs.v1','entries':[{'module':'examplelib','package':'ExampleLib','version':'1.2.3','dependency_file':'requirements.txt','dependency_revision':digest(dep),'document':'docs/library.md','document_revision':digest(doc)}]}))
  result=code.navigation_docs(self.base,'examplelib',root=self.store);self.assertEqual(result['status'],'CODE_NAV_DOCUMENTATION');self.assertEqual(result['document']['text'],doc.read_bytes().decode())
  dep.write_text('ExampleLib==2.0.0\n');self.assertEqual(code.navigation_docs(self.base,'examplelib',root=self.store)['status'],'CODE_NAV_DOCUMENTATION_UNKNOWN')
  changed=self.update();self.assertEqual(changed['state']['impact']['documentation_results'][0]['status'],'STALE_DOCUMENTATION_OR_DEPENDENCY')
  self.assertEqual(code.navigation_docs(self.base,'missing',root=self.store)['status'],'CODE_NAV_DOCUMENTATION_UNKNOWN')
 def test_source_file_proof_cache_tamper_cancel_and_outside_reference_are_rejected(self):
  state=self.update();ref=self.reference(state,'compute');self.write('lib.py','def compute(value):\n    return 999\n')
  self.assertEqual(code.navigation_open(ref,root=self.store)['reason'],'CODE_NAV_SOURCE_CHANGED');self.assertEqual(code.navigation_open(dict(ref,file='../outside.py'),root=self.store)['status'],'ERROR')
  self.assertEqual(code.navigation_update(self.base,root=self.store,cancelled=lambda:True)['status'],'CANCELLED')
  _,cache,_=code._load(self.base,self.store);raw=json.loads(cache.read_text());raw['nodes'][0]['excerpt']='forged';cache.write_text(json.dumps(raw))
  self.assertEqual(code.navigation_query(self.base,root=self.store)['reason'],'CODE_NAV_CACHE_CHANGED')
 def test_shadowed_import_and_ambiguous_definition_remain_unknown(self):
  self.write('shadow.py','from lib import compute\ndef invoke(compute):\n    return compute(1)\n')
  self.write('ambiguous.py','def duplicate():\n    return 1\ndef duplicate():\n    return 2\ndef invoke():\n    return duplicate()\n')
  result=self.update();unknown=result['state']['unresolved']
  self.assertTrue(any(row['source']=='shadow.py' and row['resolution']=='ASSIGNED_OR_PARAMETER_BINDING_UNKNOWN' for row in unknown))
  self.assertTrue(any(row['source']=='ambiguous.py' and row['resolution']=='AMBIGUOUS' for row in unknown))
  self.assertFalse(any(row['source']=='shadow.py' and row['relation_type']=='CALL_REFERENCE' for row in result['state']['links']))
 def test_lambda_except_match_and_class_scope_do_not_invent_call_dependencies(self):
  cases={
   'lambda.py':'from lib import compute\nrun = lambda compute: compute(1)\n',
   'except.py':'from lib import compute\ntry:\n    1/0\nexcept Exception as compute:\n    compute(1)\n',
   'match.py':'from lib import compute\ndef invoke(value):\n    match value:\n        case {"item": compute}:\n            return compute(1)\n',
   'match_star.py':'from lib import compute\ndef invoke(value):\n    match value:\n        case [*compute]:\n            return compute(1)\n',
   'match_rest.py':'from lib import compute\ndef invoke(value):\n    match value:\n        case {"item": _, **compute}:\n            return compute(1)\n',
   'comprehension.py':'class Demo:\n    def compute():\n        return 1\n    values = [compute() for _ in range(1)]\n',
   'class_scope.py':'class Demo:\n    def compute():\n        return 1\n    def invoke():\n        return compute()\n'}
  for file,text in cases.items():self.write(file,text)
  self.write('class_global.py','from lib import compute\nclass Demo:\n    def compute():\n        return 0\n    def invoke():\n        return compute(1)\n')
  self.write('class_base.py','from lib import compute\nclass Demo(compute(1)):\n    def compute():\n        return 0\n')
  result=self.update();links=result['state']['links'];unknown=result['state']['unresolved']
  self.assertFalse(any(row['source'] in cases and row['relation_type']=='CALL_REFERENCE' for row in links))
  self.assertTrue(all(any(row['source']==file and row['callee']=='compute' for row in unknown) for file in cases))
  global_call=next(row for row in links if row['source']=='class_global.py' and row['relation_type']=='CALL_REFERENCE')
  self.assertEqual(global_call['target'],'lib.py');self.assertEqual(global_call['target_line'],1)
  base_call=next(row for row in links if row['source']=='class_base.py' and row['relation_type']=='CALL_REFERENCE');self.assertEqual(base_call['target'],'lib.py')
 def test_documentation_requires_both_explicit_sha256_pins(self):
  self.update();dep=self.write('requirements.txt','ExampleLib==1.2.3\n');doc=self.write('docs/library.md','# Local retained library guide\n')
  entry=dict(module='examplelib',package='ExampleLib',version='1.2.3',dependency_file='requirements.txt',dependency_revision=code.hashlib.sha256(dep.read_bytes()).hexdigest(),document='docs/library.md',document_revision=code.hashlib.sha256(doc.read_bytes()).hexdigest())
  for field in ('document_revision','dependency_revision'):
   for invalid in ('',None,False,0,'a'*63,'A'*64):
    with self.subTest(field=field,value_type=type(invalid).__name__):
     candidate=dict(entry);candidate[field]=invalid;self.write('code-map-docs.json',json.dumps(dict(schema='gg.code-map-docs.v1',entries=[candidate])))
     result=code.navigation_docs(self.base,'examplelib',root=self.store);self.assertEqual(result['status'],'CODE_NAV_DOCUMENTATION_UNKNOWN');self.assertEqual(result['reason'],'CODE_NAV_DOC_REVISION_REQUIRED')
  self.write('code-map-docs.json',json.dumps(dict(schema='gg.code-map-docs.v1',entries=[entry])))
  self.assertEqual(code.navigation_docs(self.base,'examplelib',root=self.store)['status'],'CODE_NAV_DOCUMENTATION')
 def test_derived_cache_context_source_and_docs_redact_without_modifying_originals(self):
  assignment_value='owned-sensitive-assignment-fixture';default_value='owned-sensitive-default-fixture';key_body='owned-private-key-body-fixture'
  text="def measured(api_key="+repr(default_value)+"):\n    api_key = "+repr(assignment_value)+"\n    private = '''-----BEGIN PRIVATE KEY-----\n"+key_body+"\n-----END PRIVATE KEY-----'''\n    return 7\n"
  path=self.write('plain.py',text);original=path.read_bytes();ready=self.update();ref=self.reference(ready,'measured');context=code.navigation_query(self.base,query='measured',root=self.store);opened=code.navigation_open(ref,root=self.store)
  _,cache,_=code._load(self.base,self.store)
  outputs=[json.dumps(ready),json.dumps(context),json.dumps(opened),cache.read_text()]
  for value in (assignment_value,default_value,key_body):self.assertTrue(all(value not in output for output in outputs))
  self.assertEqual(path.read_bytes(),original);self.assertEqual(ref['revision'],code.hashlib.sha256(original).hexdigest())
  self.assertTrue(opened['document']['source_copy']['redacted']);self.assertEqual(opened['document']['source_copy']['provenance'],'REDACTED_SOURCE_COPY')
  self.assertEqual(code.re.findall(r'\r\n|\r|\n',opened['document']['text']),code.re.findall(r'\r\n|\r|\n',original.decode()))
  self.assertEqual(context['evidence'][0]['excerpt_provenance'],'REDACTED_SOURCE_COPY')
  compared=code.navigation_compare(self.base,'measured',ref['node_id'],root=self.store)
  self.assertTrue(all(value not in json.dumps(compared) for value in (assignment_value,default_value,key_body)))
  dep=self.write('requirements.txt','ExampleLib==1.2.3\n');doc=self.write('docs/library.md','# Guide\napi_key = '+repr(assignment_value)+'\n')
  rawdoc=doc.read_bytes();self.write('code-map-docs.json',json.dumps(dict(schema='gg.code-map-docs.v1',entries=[dict(module='examplelib',package='ExampleLib',version='1.2.3',dependency_file='requirements.txt',dependency_revision=code.hashlib.sha256(dep.read_bytes()).hexdigest(),document='docs/library.md',document_revision=code.hashlib.sha256(rawdoc).hexdigest())])))
  documentation=code.navigation_docs(self.base,'examplelib',root=self.store);self.assertEqual(documentation['status'],'CODE_NAV_DOCUMENTATION');self.assertNotIn(assignment_value,json.dumps(documentation));self.assertTrue(documentation['document']['source_copy']['redacted']);self.assertEqual(doc.read_bytes(),rawdoc)
  # Verify the actual new-process CLI transport, without printing source text.
  manifest=self.budget.path/'request.json';manifest.write_text(json.dumps(dict(op='open',reference=ref)))
  status,out,err,trigger=run_bounded([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-knowledge'),'--root',str(self.store),'code-navigation',str(manifest)],cwd=PROJECT,timeout=20,max_output_bytes=100000)
  self.assertEqual((status,trigger),(0,'NONE'));self.assertTrue(all(value.encode() not in out+err for value in (assignment_value,default_value,key_body)));self.assertTrue(json.loads(out)['document']['source_copy']['redacted'])
  # Old parser facts must never reappear through an otherwise valid old cache.
  old=json.loads(cache.read_text());old['parser_revision']='python-ast-source-navigation.1';old['nodes'][0]['excerpt']=assignment_value;cache.write_text(json.dumps(old))
  self.assertEqual(code.navigation_query(self.base,root=self.store)['reason'],'CODE_NAV_PARSER_CHANGED')
  repaired=self.update();self.assertNotIn(assignment_value,json.dumps(repaired));self.assertNotIn(assignment_value,cache.read_text())
 def test_existing_atlas_graph_receives_same_map_source_revision_and_real_visible_change(self):
  first=self.update();source=first['state']['atlas_publication']['imported']['results'][0]['source_id'];original=atlas.source_page(source,root=self.store)
  self.assertEqual(atlas.snapshot('added_definition',root=self.store)['hits'],[])
  bridge=Bridge(self.store);view=QQuickView();warnings=[];view.engine().warnings.connect(lambda values:warnings.extend(v.toString() for v in values))
  self.addCleanup(lambda:(view.close(),view.setSource(QUrl()),bridge.host.shutdown(),bridge.host._pool.shutdown(wait=True,cancel_futures=True)))
  view.setResizeMode(QQuickView.SizeRootObjectToView);view.setSource(QUrl.fromLocalFile(str(PROJECT/'qml/components/KnowledgeSurface.qml')));self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()]);root=view.rootObject();root.setProperty('surfaceHost',bridge);root.setProperty('mode','KARTA');view.resize(1280,800);view.show();self.app.processEvents()
  before=root.property('payload').toVariant();oldnodes={n['id'] for n in before['nodes']};self.assertIn(source,oldnodes)
  self.write('lib.py','def compute(value):\n    return value+1\ndef added_definition():\n    return 3\n');changed=self.update();root.refresh();QTest.qWait(40);self.app.processEvents()
  after=root.property('payload').toVariant();self.assertIn(source,{n['id'] for n in after['nodes']});self.assertTrue(any(n['label']=='added_definition' for n in after['nodes']),after['nodes'])
  current=atlas.source_page(source,root=self.store);self.assertNotEqual(current['revision'],original['revision']);self.assertIn('added_definition',current['text']);self.assertTrue(atlas.snapshot('added_definition',root=self.store)['hits']);self.assertEqual(atlas.source_page(source,revision=original['revision'],root=self.store)['text'],original['text'])
  self.assertEqual(changed['state']['atlas_publication']['imported']['results'][0]['source_id'],source);self.assertFalse(any('ReferenceError' in w or 'TypeError' in w for w in warnings),warnings)
 def test_atlas_publish_failure_and_cancel_after_publish_do_not_claim_ready(self):
  initial=self.update();self.write('lib.py','def compute(value):\n    return value+9\n')
  with patch.object(code,'_import_built_map',return_value={'status':'ERROR','reason':'OWNED_PUBLISH_FAILURE'}):failed=code.navigation_update(self.base,root=self.store)
  self.assertEqual(failed['reason'],'CODE_NAV_ATLAS_PUBLICATION_FAILED');self.assertFalse(failed['nav_cache_published']);self.assertEqual(code.navigation_query(self.base,root=self.store)['map_revision'],initial['state']['revision'])
  flag=[False];publisher=code._import_built_map
  def published(*args,**kwargs):
   result=publisher(*args,**kwargs);flag[0]=True;return result
  with patch.object(code,'_import_built_map',side_effect=published):cancelled=code.navigation_update(self.base,root=self.store,cancelled=lambda:flag[0])
  self.assertEqual(cancelled['status'],'ERROR');self.assertEqual(cancelled['reason'],'CODE_NAV_CANCELLED');self.assertEqual(cancelled['atlas_publication']['status'],'CODE_MAP_IMPORTED');self.assertFalse(cancelled['nav_cache_published']);self.assertEqual(code.navigation_query(self.base,root=self.store)['map_revision'],initial['state']['revision'])
 def test_nested_or_wrong_shape_repository_json_fails_closed(self):
  self.update()
  for raw in ('['*1100+'0'+']'*1100,'[]','{"schema":"gg.code-map-docs.v1","entries":[[]]}'):
   self.write('code-map-docs.json',raw);self.assertEqual(code.navigation_docs(self.base,'examplelib',root=self.store)['status'],'CODE_NAV_DOCUMENTATION_UNKNOWN')
  _,cache,_=code._load(self.base,self.store);cache.write_text('['*1100+'0'+']'*1100)
  self.assertEqual(code.navigation_query(self.base,root=self.store)['status'],'ERROR');self.assertEqual(code.navigation_update(self.base,root=self.store)['status'],'ERROR')
 def test_link_resolution_uses_explicit_file_identity_with_colon(self):
  # Pure parser-data test: POSIX permits this filename. No Windows filesystem
  # creation or unsupported platform claim is involved.
  definition=dict(id='symbol:library:part.py:FUNCTION:compute:1',name='compute',line=1)
  value=dict(edges=[],modules=[dict(file='library:part.py',revision='a'*64,definitions=[definition],imports=[],calls=[]),dict(file='entry.py',revision='b'*64,definitions=[],imports=[dict(binding='lib',resolved_file='library:part.py',scope='',form='IMPORT',member='')],calls=[dict(id='call:entry',callee='lib.compute',scope='',line=2,end_line=2)],bindings=[])])
  links,unknown=code._links(value);self.assertEqual(unknown,[]);self.assertEqual(links[0]['target'],'library:part.py')
 def test_long_dependency_chain_and_cycle_have_bounded_iterative_tour(self):
  # This many files exceeds the interpreter's deliberately lowered call-stack
  # limit for recursive DFS while remaining a small owned fixture (<100KiB).
  for index in range(90):self.write('chain/m'+str(index)+'.py',('from chain import m'+str(index+1)+'\n' if index<89 else 'from chain import m0\n')+'def step():\n    return 1\n')
  result=self.update();start=next(n['id'] for n in result['state']['nodes'] if n['id']=='file:chain/m0.py')
  old=sys.getrecursionlimit()
  try:
   sys.setrecursionlimit(90);tour=code.navigation_tour(self.base,root=self.store,start=start)
  finally:sys.setrecursionlimit(old)
  self.assertEqual(tour['status'],'CODE_NAV_TOUR',tour);self.assertEqual(len(tour['tour']['steps']),90);self.assertTrue(tour['tour']['cycles'])
 def test_public_cli_reopens_index_query_source_and_tour_over_new_processes(self):
  def cli(request):
   manifest=self.budget.path/'request.json';manifest.write_text(json.dumps(request));status,out,err,trigger=run_bounded([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-knowledge'),'--root',str(self.store),'code-navigation',str(manifest)],cwd=PROJECT,timeout=20,max_output_bytes=200000)
   self.assertEqual((status,trigger),(0,'NONE'),err.decode('utf-8','replace'));return json.loads(out)
  state=cli({'op':'update','path':str(self.base)});ref=self.reference(state,'render');self.assertEqual(cli({'op':'open','reference':ref})['document']['revision'],ref['revision'])
  self.assertEqual(cli({'op':'tour','path':str(self.base),'start':ref['node_id']})['status'],'CODE_NAV_TOUR');self.assertEqual(cli({'op':'tour','path':str(self.base),'move':1})['tour']['index'],1)
 def test_real_qt_panel_worker_progress_open_and_dirty_buffer_guard(self):
  bridge=Bridge(self.store);view=QQuickView();warnings=[];view.engine().warnings.connect(lambda values:warnings.extend(v.toString() for v in values))
  self.addCleanup(lambda:(view.close(),view.setSource(QUrl()),bridge.host.shutdown(),bridge.host._pool.shutdown(wait=True,cancel_futures=True)))
  view.setResizeMode(QQuickView.SizeRootObjectToView);view.setSource(QUrl.fromLocalFile(str(PROJECT/'qml/components/CodeMapPanel.qml')));self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()]);root=view.rootObject();root.setProperty('surfaceHost',bridge);view.resize(460,900);view.show()
  root.findChild(QObject,'codeMapProject').setProperty('text',str(self.base));self.assertTrue(root.send('update',{}))
  for _ in range(500):
   self.app.processEvents()
   if not root.property('busy'):break
   QTest.qWait(10)
  self.assertFalse(root.property('busy'));state=root.property('state').toVariant();self.assertTrue(state['nodes'])
  ref=self.reference(dict(state=state),'render');root.setProperty('bufferDirty',True);self.assertFalse(root.send('open',dict(reference=ref)))
  opened=[];root.sourceOpened.connect(lambda document,reference:opened.append(document.toVariant() if hasattr(document,'toVariant') else document));root.setProperty('bufferDirty',False);self.assertTrue(root.send('open',dict(reference=ref)))
  for _ in range(500):
   self.app.processEvents()
   if opened:break
   QTest.qWait(10)
  self.assertTrue(opened);self.assertEqual(opened[0]['revision'],ref['revision']);self.assertFalse(any('ReferenceError' in w or 'TypeError' in w for w in warnings),warnings)
  QTest.qWait(40);self.app.processEvents();painted=root.property('graphPaints');self.assertGreater(painted,0);self.assertGreater(root.findChild(QObject,'codeMapGraph').property('width'),100)
  before_nodes=len(root.property('state').toVariant()['nodes']);self.write('lib.py','def compute(value):\n    return value+1\ndef added_definition():\n    return 3\n')
  self.assertTrue(root.send('update',{}))
  for _ in range(500):
   self.app.processEvents()
   if not root.property('busy') and root.property('graphPaints')>painted:break
   QTest.qWait(10)
  changed=root.property('state').toVariant();self.assertGreater(len(changed['nodes']),before_nodes);self.assertTrue(changed['impact']['graph_effect']['added_node_ids']);self.assertGreater(root.property('graphPaints'),painted)
  # Execute the actual Workspace guard method in a fresh native QML component.
  text=(PROJECT/'qml/components/WorkspaceSurface.qml').read_text(encoding='utf-8');function=main_function(text,'openCodeMapDocument')
  engine=QQmlEngine();component=QQmlComponent(engine);component.setData(('import QtQuick\nItem {id:root;property bool editorDirty:true;property string liveAidEvidenceSummary:"";property int calls:0;QtObject{id:codeEditor;property string text:"old";property int cursorPosition:0}\nfunction openVaultFile(a,b,document){root.calls++;codeEditor.text=document.text;return true}\nfunction updateEditorCursor(){}\n'+function+'\n}').encode(),QUrl());self.assertTrue(component.isReady(),[e.toString() for e in component.errors()]);guard=component.create()
  self.assertFalse(guard.openCodeMapDocument(opened[0],ref));self.assertEqual(guard.property('calls'),0);guard.setProperty('editorDirty',False);self.assertTrue(guard.openCodeMapDocument(opened[0],ref));self.assertEqual(guard.property('calls'),1)

if __name__=='__main__':unittest.main()
