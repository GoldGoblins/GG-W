"""Whole vault group: original folders, source identity, projects, real Qt and CLI."""
from __future__ import annotations
from copy import deepcopy
import json,os,sys,subprocess,time
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
from PySide6.QtCore import QObject,Slot,QUrl,QCoreApplication,QEvent,QPoint,Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlExpression,qmlContext
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from backend import data_vault as vault,data_vault_context as ctx,research_desk as desk
from backend.test_artifact_budget import ArtifactBudget
from PIL import Image
from tests.test_data_vault import VaultHost as ExistingVaultHost
# This existing CODE handoff fixture intentionally owns no native terminal.
ExistingVaultHost._sessions={}
PROJECT=Path(__file__).resolve().parents[1]
NOTE='# Decisions\n\n🙂 The approved decision. ^decision-7\n\n## Detail\n\nExact supporting detail.\n'

def variant(value):return value.toVariant() if hasattr(value,'toVariant') else value
def find(parent,name):
    if parent.objectName()==name:return parent
    for child in parent.childItems():
        item=find(child,name)
        if item is not None:return item
    return None

class Host(QObject):
    def __init__(self,mounts):super().__init__();self.mounts=mounts
    @Slot(str,str,result=str)
    def dataVaultList(self,key,path):return json.dumps(vault.list_folder(vault.roots(self.mounts),key,path))
    @Slot(str,str,result=str)
    def dataVaultRead(self,key,path):return json.dumps(vault.read_file(vault.roots(self.mounts),key,path))
    @Slot(str,result=str)
    def dataVaultContext(self,raw):
        try:
            value=json.loads(raw);return json.dumps(ctx.command(vault.roots(self.mounts),value['op'],value.get('payload',{})),ensure_ascii=False)
        except (ValueError,KeyError,OSError) as exc:return json.dumps(dict(status='ERROR',reason=str(exc)))

class VaultContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False);QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
    def setUp(self):
        self.outer=TemporaryDirectory(prefix='gg-vault-context-');self.budget=ArtifactBudget(Path(self.outer.name));self.budget.__enter__();self.path=self.budget.path
        self.a=self.path/'Client A';self.b=self.path/'Client B';self.a.mkdir();self.b.mkdir();self.mounts=[str(self.a),str(self.b)];self.entries=vault.roots(self.mounts)
        self.ka=next(k for k,v in self.entries.items() if v[1]==self.a);self.kb=next(k for k,v in self.entries.items() if v[1]==self.b)
        self.note=self.a/'Decision.md';self.note.write_text(NOTE,encoding='utf-8');(self.b/'Decision.md').write_text('Different customer decision.',encoding='utf-8')
        self.patch=patch.object(desk,'ROOT',self.path/'private-app');self.patch.start();self.objects=[]
        self.project=desk.create_project('Client A')['project_id'];self.other_project=desk.create_project('Client B')['project_id']
        self.current=self.call('create',project_id=self.project,title='A exact project',branch=self.ka,folder='')
    def tearDown(self):
        try:
            for value in self.objects:
                if isinstance(value,QQuickWindow):value.close()
                value.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents();self.patch.stop();self.budget.check_budget()
        finally:
            try:self.budget.__exit__(*sys.exc_info())
            finally:self.outer.cleanup()
    def call(self,op,**payload):return ctx.command(self.entries,op,payload)
    def change(self,op,**payload):
        result=self.call(op,context_id=self.current['context_id'],expected_head=self.current['head'],**payload);self.current=result;return result
    def bind(self,path='Decision.md',kind='BLOCK',target='decision-7',**values):
        doc=ctx.read_stable(self.entries,self.ka,path);return self.change('bind',path=path,expected_revision=doc['revision'],selector=dict(kind=kind,target=target),alias=values.pop('alias','Decision alias'),role=values.pop('role','SOURCE'),**values)
    def test_exact_links_keep_file_heading_block_alias_same_file_and_canvas_node(self):
        source='[[Decision#Decisions|first]]\n[[Decision#^decision-7|second]]\n[detail](#Detail)\n![image](missing.png)\n'
        items=ctx.links(source,'.md');self.assertEqual(len(items),4);self.assertEqual([x['alias'] for x in items[:2]],['first','second']);self.assertTrue(items[3]['image'])
        heading=ctx.resolve_link(self.entries,self.ka,'Decision.md',items[0]);block=ctx.resolve_link(self.entries,self.ka,'Decision.md',items[1]);local=ctx.resolve_link(self.entries,self.ka,'Decision.md',items[2])
        self.assertEqual(heading['selection']['kind'],'HEADING');self.assertEqual(block['selection']['target'],'decision-7');self.assertEqual(local['selection']['target'],'Decisions#Detail');self.assertEqual(block['alias'],'second')
        self.assertIn('approved',block['document']['text'][block['selection']['start']:block['selection']['end']])
        for folder in ('Left','Right'):(self.a/folder).mkdir();(self.a/folder/'Same.md').write_text('# Decision\n',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Flera anteckningar'):ctx.resolve_link(self.entries,self.ka,'Decision.md',dict(path='Same',wiki=True,fragment='Decision'))
        for item in (dict(path='../Client B/Decision.md',fragment='',wiki=False),dict(path='Decision.md',fragment='^removed',wiki=False)):
            with self.assertRaises(ValueError):ctx.resolve_link(self.entries,self.ka,'Decision.md',item)
    def test_file_move_edit_new_process_and_reordered_mount_keep_proven_identity(self):
        self.bind();anchor=self.current['anchors'][0];node_id=anchor['id'];(self.a/'Moved').mkdir();moved=self.a/'Moved'/'Decision.md';self.note.rename(moved)
        self.entries=vault.roots(list(reversed(self.mounts)));self.assertIn(self.ka,self.entries)
        view=self.call('view',context_id=self.current['context_id']);self.assertEqual(view['anchors'][0]['id'],node_id);self.assertTrue(view['anchors'][0]['moved']);self.assertEqual(view['anchors'][0]['canonical_file'],str(moved))
        moved.write_text('Inserted\n\n'+NOTE,encoding='utf-8');view=self.call('view',context_id=self.current['context_id']);self.assertEqual(view['anchors'][0]['state'],'CHANGED');self.assertGreater(view['anchors'][0]['selection']['start'],anchor['selection']['start'])
        manifest=self.path/'request.json';manifest.write_text(json.dumps(dict(op='open',folders=self.mounts,payload=dict(context_id=self.current['context_id'],anchor_id=node_id))),encoding='utf-8');env=os.environ.copy();env['GG_RESEARCH_DESK_ROOT']=str(desk.ROOT)
        process=subprocess.run([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-knowledge'),'vault',str(manifest)],cwd=PROJECT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(process.returncode,0,process.stderr);opened=json.loads(process.stdout);self.assertEqual(opened['anchor']['id'],node_id);self.assertEqual(opened['anchor']['canonical_file'],str(moved))
    def test_qualified_heading_identity_dedup_roundtrip_and_repair_are_exact(self):
        nested='# Parent A\n## Decision\nFirst exact decision.\n# Parent B\n## Decision\nSecond exact decision.\n';self.note.write_text(nested,encoding='utf-8')
        self.bind(kind='HEADING',target='Parent A#Decision',alias='A display alias');first=self.current['anchors'][0]['id']
        self.bind(kind='HEADING',target='Parent B#Decision',alias='B display alias');second=self.current['anchors'][1]['id']
        self.assertNotEqual(first,second);self.assertEqual([a['state'] for a in self.current['anchors']],['CURRENT','CURRENT'])
        self.assertEqual([a['selection']['target'] for a in self.current['anchors']],['Parent A#Decision','Parent B#Decision'])
        for node_id,expected,forbidden in [(first,'First exact','Second exact'),(second,'Second exact','First exact')]:
            opened=self.call('open',context_id=self.current['context_id'],anchor_id=node_id)['anchor'];span=opened['selection'];selected=opened['document']['text'][span['start']:span['end']]
            self.assertIn(expected,selected);self.assertNotIn(forbidden,selected)
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS'):self.bind(kind='HEADING',target='Decision')
        self.bind(kind='HEADING',target='Parent A#Decision',alias='A renamed display alias');self.assertEqual(len(self.current['anchors']),2);self.assertEqual(self.current['anchors'][-1]['id'],first)
        package=self.call('export',context_id=self.current['context_id'])['bundle'];self.assertEqual({a['selector']['target'] for a in package['body']['anchors']},{'Parent A#Decision','Parent B#Decision'})
        self.current=self.call('import',bundle=package,expected_head=self.current['head']);self.assertEqual({a['id'] for a in self.current['anchors']},{first,second})
        doc=ctx.read_stable(self.entries,self.ka,'Decision.md')
        with self.assertRaisesRegex(ValueError,'TARGET_EXISTS'):self.change('repair',path='Decision.md',selector=dict(kind='HEADING',target='Parent B#Decision'),expected_revision=doc['revision'],anchor_id=first,alias='Must not merge',confirmed=True)
    def test_canvas_multi_anchor_shares_exact_source_graph_and_keeps_import_budget(self):
        graph=dict(nodes=[dict(id='node-'+str(i),type='text',x=i*200,y=0,width=180,height=100,text='x'*2200) for i in range(16)],edges=[])
        raw=json.dumps(graph);(self.a/'Project.canvas').write_text(raw,encoding='utf-8');self.assertLess(len(raw.encode()),40000)
        for i in range(16):self.bind('Project.canvas',kind='CANVAS',target='node-'+str(i),alias='Node '+str(i))
        ids={a['id'] for a in self.current['anchors']};package=self.call('export',context_id=self.current['context_id'])['bundle']
        self.assertEqual(len(package['canvases']),1);self.assertEqual(set(package['canvases'][0]['anchor_ids']),ids);self.assertEqual(package['canvases'][0]['graph'],graph)
        request=dict(bundle=package,expected_head=self.current['head']);self.assertLess(len(json.dumps(request,ensure_ascii=False).encode()),100000)
        self.current=self.call('import',**request);self.assertEqual({a['id'] for a in self.current['anchors']},ids);self.assertEqual({a['selection']['target'] for a in self.current['anchors']},{'node-'+str(i) for i in range(16)})
        (self.a/'Other.canvas').write_text(raw,encoding='utf-8');self.bind('Other.canvas',kind='CANVAS',target='node-0',alias='Separate original')
        package=self.call('export',context_id=self.current['context_id'])['bundle'];self.assertEqual(len(package['canvases']),2)
        forged=deepcopy(package);forged['canvases'][0]['anchor_ids'].append(self.current['anchors'][-1]['id'])
        with self.assertRaisesRegex(ValueError,'CANVAS_CHANGED'):self.call('import',bundle=forged,expected_head=self.current['head'])
    def test_atomic_external_replacement_unknown_and_explicit_repair_preserves_node(self):
        self.bind();anchor=self.current['anchors'][0];replacement=self.a/'replacement.md';replacement.write_text(NOTE,encoding='utf-8');os.replace(replacement,self.note)
        self.assertEqual(self.call('view',context_id=self.current['context_id'])['anchors'][0]['state'],'UNKNOWN')
        doc=ctx.read_stable(self.entries,self.ka,'Decision.md');args=dict(path='Decision.md',expected_revision=doc['revision'],selector=dict(kind='BLOCK',target='decision-7'),alias='Repaired',anchor_id=anchor['id'])
        with self.assertRaisesRegex(ValueError,'CONFIRMATION'):self.change('repair',**args)
        repaired=self.change('repair',confirmed=True,**args);self.assertEqual(repaired['anchors'][0]['id'],anchor['id']);self.assertEqual(repaired['anchors'][0]['state'],'CURRENT')
    def test_summaries_primary_revision_app_save_and_removed_target_stay_traceable(self):
        self.bind();anchor=self.current['anchors'][0]
        self.change('summary',text='Processed statement, not a primary note.',sources=[dict(anchor_id=anchor['id'],revision=anchor['document']['revision'])]);self.assertEqual(self.current['summaries'][0]['state'],'CURRENT')
        before=vault.read_file(self.entries,self.ka,'Decision.md');saved=vault.save_file(self.entries,self.ka,'Decision.md',before['revision'],'New context\n\n'+NOTE)
        view=self.call('view',context_id=self.current['context_id']);self.assertEqual(view['anchors'][0]['id'],anchor['id']);self.assertEqual(view['anchors'][0]['state'],'CHANGED');self.assertEqual(view['summaries'][0]['state'],'NEEDS_REVIEW');self.assertFalse(view['summaries'][0]['verified'])
        self.note.write_text('# Decisions\nRemoved original block.\n',encoding='utf-8');view=self.call('view',context_id=self.current['context_id']);self.assertEqual(view['anchors'][0]['state'],'UNKNOWN');self.assertEqual(view['summaries'][0]['state'],'UNKNOWN')
        with self.assertRaisesRegex(ValueError,'HEAD_CHANGED'):self.change('position',anchor_id=anchor['id'],expected_revision=saved['revision'],position=dict(cursor=0,scroll=0))
    def test_project_roles_directories_tasks_and_cross_customer_boundaries(self):
        self.bind(role='STYLE');(self.a/'Examples').mkdir();self.bind('Examples',kind='FILE',target='',role='EXAMPLE',alias='Real examples directory')
        self.assertEqual([a['role'] for a in self.current['anchors']],['STYLE','EXAMPLE']);self.assertEqual(self.current['anchors'][1]['document']['kind'],'DIRECTORY')
        task=desk.add_task('Recurring delivery',project_id=self.project)['task_id'];self.change('task',task_id=task,review_point='Review exact source folder before delivery',recurrence='Monthly delivery')
        self.assertEqual(self.current['tasks'][0]['folder'],str(self.a));self.assertEqual(self.current['tasks'][0]['schedule'],'DECLARATION_ONLY')
        foreign=desk.add_task('Other customer',project_id=self.other_project)['task_id']
        with self.assertRaisesRegex(ValueError,'PROJECT_MISMATCH'):self.change('task',task_id=foreign,review_point='never',recurrence='never')
        with self.assertRaises(ValueError):self.bind('../Client B/Decision.md')
        mountless=vault.roots([str(self.b)]);view=ctx.command(mountless,'view',dict(context_id=self.current['context_id']));self.assertEqual(view['folder_state'],'UNKNOWN');self.assertTrue(all(a['state']=='UNKNOWN' for a in view['anchors']))
        self.assertEqual((self.b/'Decision.md').read_text(encoding='utf-8'),'Different customer decision.')
    def test_canvas_ids_edges_export_import_and_coordinate_edit_preserved(self):
        graph=dict(nodes=[dict(id='text-1',type='text',x=0,y=0,width=200,height=100,text='Exact canvas decision'),dict(id='file-2',type='file',x=240,y=0,width=200,height=100,file='Decision.md',subpath='#^decision-7')],edges=[dict(id='edge-7',fromNode='text-1',toNode='file-2')]);path=self.a/'Project.canvas';path.write_text(json.dumps(graph),encoding='utf-8')
        self.bind('Project.canvas',kind='CANVAS',target='file-2');node=self.current['anchors'][0]['id'];links=ctx.read_stable(self.entries,self.ka,'Project.canvas')['links'];self.assertEqual(links[0]['node_id'],'file-2');self.assertEqual(ctx.resolve_link(self.entries,self.ka,'Project.canvas',links[0])['selection']['target'],'decision-7')
        original=vault.read_file(self.entries,self.ka,'Project.canvas');graph['nodes'].reverse();graph['nodes'][1]['x']=800;vault.save_file(self.entries,self.ka,'Project.canvas',original['revision'],json.dumps(graph))
        self.current=self.call('view',context_id=self.current['context_id']);self.assertEqual(self.current['anchors'][0]['id'],node)
        exported=self.call('export',context_id=self.current['context_id']);self.assertEqual(exported['bundle']['canvases'][0]['graph'],graph)
        imported=self.call('import',bundle=exported['bundle'],expected_head=self.current['head']);self.assertEqual(imported['anchors'][0]['id'],node);self.assertEqual(imported['anchors'][0]['selection']['target'],'file-2');self.current=imported
        forged=deepcopy(exported['bundle']);forged['canvases'][0]['graph']['edges'][0]['toNode']='text-1'
        with self.assertRaisesRegex(ValueError,'CANVAS_CHANGED'):self.call('import',bundle=forged,expected_head=self.current['head'])
        graph['nodes'][0]['id']='text-1'
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS'):ctx.canvas(json.dumps(graph))
    def test_position_revision_limits_missing_heading_and_no_original_copies(self):
        self.bind();anchor=self.current['anchors'][0];self.change('position',anchor_id=anchor['id'],expected_revision=anchor['document']['revision'],position=dict(cursor=12,scroll=.5))
        opened=self.call('open',context_id=self.current['context_id'],anchor_id=anchor['id']);self.assertEqual(opened['anchor']['position'],dict(cursor=12,scroll=.5))
        for value in (dict(cursor=True,scroll=0),dict(cursor=9999,scroll=0),dict(cursor=1,scroll=float('inf'))):
            with self.assertRaises(ValueError):self.change('position',anchor_id=anchor['id'],expected_revision=anchor['document']['revision'],position=value)
        self.note.write_text(NOTE+'Changed\n',encoding='utf-8');self.assertEqual(self.call('open',context_id=self.current['context_id'],anchor_id=anchor['id'])['anchor']['position_state'],'UNKNOWN')
        body='# Duplicate\nOne\n# Duplicate\nTwo\n'
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS'):ctx.select(dict(source='x.md',text=body),dict(kind='HEADING',target='Duplicate'))
        self.assertEqual(sorted(p.name for p in self.a.iterdir()),['Decision.md']);self.assertEqual(sorted(p.name for p in self.b.iterdir()),['Decision.md'])
    def wait(self,predicate):
        end=time.monotonic()+12
        while time.monotonic()<end:
            self.app.processEvents()
            if predicate():return
            QTest.qWait(5)
        self.fail('Owned vault Qt fixture timed out')
    def test_actual_qt_source_card_preserves_scroll_cursor_missing_image_and_project_context(self):
        (self.a/'Preview.md').write_text('# Preview\n\n🙂 retained original note.\n![Missing](missing.png)\n'+('Long original line\n'*160),encoding='utf-8');self.bind();host=Host(self.mounts);engine=QQmlEngine();window=QQuickWindow();window.resize(1200,820);window.show();warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows));component=QQmlComponent(engine);component.loadUrl(QUrl.fromLocalFile(str(PROJECT/'qml/components/DataVault.qml')));self.wait(lambda:component.status()!=QQmlComponent.Loading);self.assertEqual(component.status(),QQmlComponent.Ready,[e.toString() for e in component.errors()])
        pane=component.createWithInitialProperties(dict(host=host,width=300,height=780,mountedFolders=self.mounts));self.assertIsNotNone(pane);pane.setParent(window);pane.setParentItem(window.contentItem());self.objects.extend([pane,component,window,engine,host]);pane.setProperty('branch',self.ka);pane.refresh();self.app.processEvents()
        listing=find(pane,'dataVaultEntries');rows=variant(pane.property('visibleRows'));listing.setProperty('currentIndex',next(i for i,r in enumerate(rows) if r['path']=='Preview.md'))
        button=find(pane,'dataVaultPreviewButton');point=button.mapToScene(button.boundingRect().center());QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
        dialog=pane.findChild(QObject,'dataVaultSourceCard');self.assertTrue(dialog.property('visible'));text=find(window.contentItem(),'dataVaultPreviewText');scroll=find(window.contentItem(),'dataVaultPreviewScroll');self.assertIn('retained original',text.property('text'));self.assertTrue(variant(pane.property('previewImage'))['error'])
        text.forceActiveFocus();QTest.keyClick(window,Qt.Key_Down);cursor=text.property('cursorPosition');scroll.setProperty('contentY',250);pane.rememberPreview()
        self.assertTrue(pane.showPreview(ctx.read_stable(self.entries,self.ka,'Decision.md'),self.ka,'Decision.md',None,None));self.assertTrue(pane.showPreview(ctx.read_stable(self.entries,self.ka,'Preview.md'),self.ka,'Preview.md',None,None));self.app.processEvents();self.assertEqual(text.property('cursorPosition'),cursor);self.assertGreater(scroll.property('contentY'),100)
        Image.new('RGB',(90,60),'blue').save(self.a/'plot.png');(self.a/'Image.md').write_text('# Image\n\nOriginal with image.\n![Plot](plot.png)\n',encoding='utf-8')
        self.assertTrue(pane.showPreview(ctx.read_stable(self.entries,self.ka,'Image.md'),self.ka,'Image.md',None,None));text.setProperty('cursorPosition',7);image=find(window.contentItem(),'dataVaultPreviewImage')
        def image_ready():
            expression=QQmlExpression(qmlContext(image),image,'status === Image.Ready');value=expression.evaluate();self.assertFalse(expression.hasError(),expression.error().toString());return value[0] if isinstance(value,tuple) else value
        self.wait(image_ready)
        self.assertEqual(text.property('cursorPosition'),7);self.assertIn('Original with image',text.property('text'));self.assertTrue(variant(pane.property('previewImage'))['image_url'].startswith('data:image/png;base64,'))
        pane.setProperty('projectContext',self.current);self.assertTrue(pane.openProjects());self.assertTrue(pane.openProjectAnchor(self.current['anchors'][0]));self.assertEqual(variant(pane.property('previewSelection'))['target'],'decision-7')
        replacement=self.a/'replacement.md';replacement.write_text(NOTE,encoding='utf-8');os.replace(replacement,self.note)
        anchor=variant(pane.property('projectContext'))['anchors'][0];self.assertFalse(pane.openProjectAnchor(anchor));self.assertEqual(pane.property('repairAnchor'),anchor['id'])
        self.assertTrue(pane.showPreview(ctx.read_stable(self.entries,self.ka,'Decision.md'),self.ka,'Decision.md',None,None));self.assertTrue(pane.bindPreview(True));self.assertEqual(pane.property('repairAnchor'),'');self.assertEqual(variant(pane.property('projectContext'))['anchors'][0]['selection']['target'],'decision-7')
        find(window.contentItem(),'dataVaultSummarySources').setProperty('text','1');find(window.contentItem(),'dataVaultSummaryText').setProperty('text','Own processed text');self.assertTrue(pane.saveProjectSummary());self.app.processEvents();self.assertIsNotNone(find(window.contentItem(),'dataVaultSummaryPrimary'))
        (self.a/'Nested.md').write_text('# Parent A\n## Decision\nFirst decision.\n# Parent B\n## Decision\nSecond decision.\n',encoding='utf-8')
        self.assertTrue(pane.showPreview(ctx.read_stable(self.entries,self.ka,'Nested.md'),self.ka,'Nested.md',None,None));target=find(window.contentItem(),'dataVaultPreviewTarget');target.forceActiveFocus();QTest.keyClick(window,Qt.Key_End)
        self.assertEqual(variant(pane.property('previewSelection'))['target'],'Parent B#Decision');self.assertTrue(pane.bindPreview(False));self.assertEqual(variant(pane.property('projectContext'))['anchors'][-1]['selection']['target'],'Parent B#Decision')
        pane.setVisible(False);self.app.processEvents();self.assertFalse(dialog.property('visible'));self.assertFalse(warnings,warnings)

if __name__=='__main__':unittest.main(verbosity=2)
