"""Real source identities, independent relation revisions, export and native graph opening."""
from __future__ import annotations
import copy
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
PROJECT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT));sys.path.insert(0,str(PROJECT/'tests'))
from PySide6.QtCore import QObject,QPoint,Qt,QUrl,Signal,Slot
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from backend import knowledge_atlas as atlas,knowledge_graph as graph,knowledge_code_map as code
from backend.knowledge_host import KnowledgeHost
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
import test_knowledge_ui as ui


class GraphFixture(unittest.TestCase):
    setUpClass=classmethod(ui.KnowledgeUiTests.setUpClass.__func__)
    actor={'id':'human:graph-fixture','label':'Fixture reviewer','kind':'HUMAN'}
    def setUp(self):
        temporary=self.enterContext(TemporaryDirectory(prefix='gg-graph-'))
        self.budget=self.enterContext(ArtifactBudget(Path(temporary)))
        self.root=self.budget.path/'atlas'
        self.paths=[];self.originals=[];self.sources=[]
        contents=('[Note](../beta/Note.md) is a literal reference.\fAlpha independent second page.',
                  'Beta exact note evidence.\fBeta other context.', 'Independent supporting review.')
        for directory,name,body in zip(('alpha','beta','review'),('Note.md','Note.md','support.txt'),contents):
            path=self.budget.path/directory/name;path.parent.mkdir();path.write_text(body,encoding='utf-8')
            self.paths.append(path);self.originals.append(body)
            result=atlas.import_paths([path],root=self.root)
            self.assertEqual(result['status'],'IMPORTED',result)
            self.sources.append(result['results'][0]['source_id'])
        self.anchors=[self.capture(source) for source in self.sources]
        self.hosts=[];self.addCleanup(self.close_hosts)
    def close_hosts(self):
        for host in self.hosts:host.shutdown();host._pool.shutdown(wait=True,cancel_futures=True)
        self.budget.check_budget()
    def capture(self,source,page=1,revision=None,file='',selection=None):
        with atlas._LOCK,atlas._db(self.root) as db:return graph.anchor(db,source,revision,page,file=file,selection=selection)
    def citation(self,index=0):
        anchor=self.anchors[index]
        return {k:anchor[k] for k in ('source_id','revision','page')}|{'quote':self.originals[index].split('\f')[0]}
    def payload(self,**changes):
        value=dict(kind='RELATION_CLAIM',text='Alpha explicitly refers to beta.',actor=self.actor,
            citations=[self.citation()],inputs=[],relation=dict(subject=self.anchors[0],target=self.anchors[1],
            provenance='EXPLICIT_DOCUMENT_LINK',predicate='REFERENCES',link='../beta/Note.md',review='PROPOSED',review_note=''))
        value.update(changes);return value
    def save(self,payload=None):
        value=graph.save(payload or self.payload(),root=self.root)
        self.assertEqual(value['status'],'DERIVATION_ADDED',value)
        return value['revision']
    def cli(self,*args,okay=True,root=None):
        result=run_bounded([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-knowledge'),'--root',str(root or self.root),*args],
            cwd=PROJECT,timeout=20,max_output_bytes=1024*1024)
        self.assertEqual((result[0],result[3]),(0 if okay else 1,'NONE'),result[2].decode('utf-8','replace'))
        return json.loads(result[1])


class GraphBackendTests(GraphFixture):
    def test_existing_store_project_migrates_before_watch_and_graph_reads_do_not_write(self):
        # Represent an imported026 store with no graph identity. Migration must
        # finish before the host watches it and before any snapshot anchors it.
        legacy=sqlite3.connect(self.root/'atlas.sqlite3')
        try:
            legacy.execute("DELETE FROM knowledge_graph_meta WHERE key='project'");legacy.commit()
        finally:
            legacy.close()
        host=KnowledgeHost(root=self.root);self.hosts.append(host);updates=[];host.updated.connect(updates.append)
        with atlas._LOCK,atlas._db(self.root) as db:
            project=graph._project(db);before=db.total_changes
            captured=graph.anchor(db,self.sources[1]);self.assertEqual(db.total_changes,before)
        dbfile=self.root/'atlas.sqlite3';before=dbfile.read_bytes()
        for _ in range(3):
            self.assertEqual(json.loads(host.snapshot())['status'],'READY')
            self.assertEqual(graph.open_anchor(captured,root=self.root)['status'],'GRAPH_ANCHOR_VERIFIED')
        for _ in range(90):self.app.processEvents();QTest.qWait(10)
        self.assertEqual(updates,[]);self.assertEqual(dbfile.read_bytes(),before)
        with atlas._LOCK,atlas._db(self.root) as db:
            self.assertEqual(graph._project(db),project)
            db.execute('BEGIN IMMEDIATE');self.assertEqual(graph._project(db),project)

    def test_same_title_candidates_reopen_exact_project_anchor_after_rebuild_and_new_revision(self):
        values=graph.candidates('note',root=self.root)
        self.assertTrue(values['ambiguous_name']);self.assertEqual(len(values['candidates']),2)
        self.assertEqual({v['anchor']['source_id'] for v in values['candidates']},set(self.sources[:2]))
        before=atlas.snapshot(root=self.root)
        saved=json.loads(json.dumps(self.anchors[1]))
        self.assertEqual(graph.rebuild(root=self.root)['status'],'GRAPH_REBUILT')
        after=atlas.snapshot(root=self.root)
        self.assertEqual({n['id'] for n in before['nodes']},{n['id'] for n in after['nodes']})
        self.paths[1].write_text('Beta current changed. Same Note title.',encoding='utf-8')
        atlas.import_paths([self.paths[1]],root=self.root)
        opened=graph.open_anchor(saved,root=self.root)
        self.assertEqual(opened['status'],'GRAPH_ANCHOR_VERIFIED',opened)
        self.assertEqual(opened['page']['text'],self.originals[1].split('\f')[0])
        self.assertEqual(opened['page']['source_id'],self.sources[1])
        self.assertEqual(opened['page']['revision'],saved['revision'])
        self.assertTrue(opened['page']['historical'])
        self.assertEqual(graph.open_anchor({**saved,'source_id':self.sources[0]},root=self.root)['reason'],'SOURCE_REVISION_NOT_FOUND')
        self.assertEqual(graph.open_anchor(saved,root=self.budget.path/'other')['reason'],'GRAPH_PROJECT_MISMATCH')
        self.assertEqual(self.cli('graph-candidates','note')['candidates'],graph.candidates('note',root=self.root)['candidates'])

    def test_independent_same_relation_assertions_keep_own_sources_and_review_history(self):
        first=self.save()
        second=self.save(self.payload(text='An independent assertion of the same reference.',citations=[self.citation(),self.citation(2)]))
        corrected=self.payload(text='Reviewed literal reference; no factual endorsement.',record_id=first['record_id'],previous_id=first['id'])
        corrected['relation'].update(review='REVIEWED',review_note='Checked the exact literal link and destination source.')
        latest=self.save(corrected)
        self.paths[2].write_text('Independent review has changed its conclusion.',encoding='utf-8')
        atlas.import_paths([self.paths[2]],root=self.root)
        rows={r['id']:r for r in graph.claims(root=self.root)['revisions']}
        self.assertEqual(len(rows),3);self.assertFalse(rows[first['id']]['is_current'])
        self.assertTrue(rows[latest['id']]['is_current']);self.assertFalse(rows[latest['id']]['affected'])
        self.assertTrue(rows[second['id']]['affected'])
        self.assertEqual(len(rows[latest['id']]['citations']),1);self.assertEqual(len(rows[second['id']]['citations']),2)
        self.assertEqual(rows[first['id']]['relation']['review'],'PROPOSED')
        self.assertFalse(any(row['secure_identity'] for row in rows.values()))
        projected=[edge for edge in atlas.snapshot(root=self.root)['edges'] if edge.get('claim_id')]
        self.assertEqual({edge['claim_id'] for edge in projected},{latest['id'],second['id']})
        self.assertEqual({edge['provenance'] for edge in projected},{'EXPLICIT_DOCUMENT_LINK'})
        self.assertEqual({row['id'] for row in atlas.relations(self.sources[1],root=self.root)['relations']},{latest['id'],second['id']})
        stale=self.payload(record_id=first['record_id'],previous_id=first['id'])
        self.assertEqual(graph.save(stale,root=self.root)['reason'],'DERIVATION_HEAD_CHANGED')

    def test_literal_link_requires_own_exact_support_and_exact_destination_not_shared_name(self):
        for change,reason in ((dict(link='../review/support.txt'),'GRAPH_LITERAL_LINK_NOT_ON_PAGE'),
                              (dict(target=self.anchors[2]),'GRAPH_LINK_TARGET_UNPROVEN'),
                              (dict(review='REVIEWED'),'GRAPH_REVIEW_NOTE_REQUIRED')):
            request=self.payload();request['relation'].update(change)
            self.assertEqual(graph.save(request,root=self.root)['reason'],reason)
        self.assertEqual(graph.save(self.payload(citations=[self.citation(2)]),root=self.root)['reason'],'GRAPH_LINK_OWN_SUPPORT_REQUIRED')
        request=self.payload();request['relation'].pop('link');request['relation']['provenance']='PROPOSED_RELATION'
        proposed=self.save(request)
        self.assertEqual(proposed['relation']['provenance'],'PROPOSED_RELATION')
        self.assertNotIn('link',proposed['relation'])

    def test_real_code_map_edge_is_separate_source_declared_inference_with_exact_edge_quote(self):
        project=self.budget.path/'python';project.mkdir()
        (project/'a.py').write_text('import b\n',encoding='utf-8');(project/'b.py').write_text('VALUE=1\n',encoding='utf-8')
        imported=code.import_map(project,root=self.root)
        self.assertEqual(imported['status'],'CODE_MAP_IMPORTED',imported)
        source=imported['imported']['results'][0]['source_id']
        page=atlas.source_page(source,root=self.root);data=json.loads(page['text']);edge=data['edges'][0]
        subject=self.capture(source,file='a.py');target=self.capture(source,file='b.py')
        request=dict(kind='RELATION_CLAIM',text='The retained static map reports an import.',actor=self.actor,
            citations=[dict(source_id=source,revision=page['revision'],page=1,quote=json.dumps(edge,sort_keys=True))],
            relation=dict(subject=subject,target=target,provenance='INFERRED_CODE_RELATION',predicate='PYTHON_IMPORT',line=1,review='PROPOSED',review_note=''))
        claim=self.save(request)
        self.assertEqual(claim['relation']['inference'],'SOURCE_DECLARED_AST_STRUCTURE')
        self.assertEqual(claim['relation']['runtime_dependency'],'NOT_ESTABLISHED')
        bad=copy.deepcopy(request);bad['citations'][0]['quote']='"schema": "gg.knowledge-code-map.v1"'
        self.assertEqual(graph.save(bad,root=self.root)['reason'],'GRAPH_CODE_EDGE_UNPROVEN')
        bad=copy.deepcopy(request);bad['relation']['line']=99
        self.assertEqual(graph.save(bad,root=self.root)['reason'],'GRAPH_CODE_EDGE_UNPROVEN')
        (project/'a.py').write_text('if False:\n    import b\n',encoding='utf-8')
        code.import_map(project,root=self.root)
        current=next(v for v in graph.claims(root=self.root)['revisions'] if v['id']==claim['id'])
        self.assertTrue(current['affected']);self.assertEqual(current['relation']['subject']['file_revision'],subject['file_revision'])
        self.assertEqual(graph.open_anchor(subject,root=self.root)['page']['revision'],page['revision'])

    def test_portable_graph_claim_retains_entity_activity_actor_own_support_and_endpoints(self):
        legacy=atlas.add_relation(dict(claim='A proposed legacy relationship.',relation_type='INTERPRETATION',citations=[self.citation()]),root=self.root)['relation']
        request=self.payload();request['relation']['legacy_relation_id']=legacy['id'];original=self.save(request)
        bundle=atlas.export_derivations(root=self.root)['bundle']
        kinds={edge['kind'] for edge in bundle['relations']}
        self.assertTrue({'CITED_SOURCE','RELATION_SUBJECT','RELATION_TARGET','GENERATED_BY','ASSOCIATED_WITH'}<=kinds)
        self.assertEqual(len(bundle['activities']),1);self.assertEqual(len(bundle['agents']),1)
        self.assertEqual(atlas.import_derivations(json.loads(json.dumps(bundle)),root=self.root)['cached'],1)
        clone=self.budget.path/'clone'
        for path in self.paths:atlas.import_paths([path],root=clone)
        imported=atlas.import_derivations(bundle,root=clone)
        self.assertEqual(imported['status'],'PROVENANCE_IMPORTED',imported)
        row=graph.claims(root=clone)['revisions'][0]
        self.assertEqual(row['id'],original['id']);self.assertEqual(row['relation']['legacy_state'],'EXTERNAL_REFERENCE')
        self.assertNotEqual(row['relation']['subject']['project_id'],original['relation']['subject']['project_id'])
        self.assertEqual(row['relation']['subject']['source_digest'],original['relation']['subject']['source_digest'])
        self.assertEqual(graph.open_anchor(row['relation']['target'],root=clone)['status'],'GRAPH_ANCHOR_VERIFIED')
        damaged=json.loads(json.dumps(bundle))
        next(e for e in damaged['entities'] if e['kind']=='GRAPH_ENDPOINT')['anchor']['text_digest']='0'*64
        self.assertEqual(atlas.import_derivations(damaged,root=self.root)['reason'],'PROVENANCE_GRAPH_MISMATCH')

    def test_cancelled_rebuild_rolls_back_indices_and_never_rewrites_history(self):
        row=self.save();before=atlas.snapshot(root=self.root)
        self.assertEqual(graph.rebuild(root=self.root,cancelled=lambda:True)['reason'],'GRAPH_REBUILD_CANCELLED')
        self.assertEqual(atlas.snapshot(root=self.root),before)
        self.assertEqual(graph.claims(root=self.root)['revisions'][0]['id'],row['id'])

    def test_graph_cli_save_rebuild_and_reopen_retains_exact_archived_page_span(self):
        quote='Beta exact note evidence.'
        saved=self.cli('graph-anchor',self.sources[1],'1','--revision',self.anchors[1]['revision'],
                       '--start','0','--end',str(len(quote)))['anchor']
        manifest=self.budget.path/'saved-anchor.json';manifest.write_text(json.dumps(saved),encoding='utf-8')
        request=self.budget.path/'claim.json';request.write_text(json.dumps(self.payload()),encoding='utf-8')
        row=self.cli('graph-save',str(request))['revision']
        self.assertEqual(self.cli('graph-rebuild')['status'],'GRAPH_REBUILT')
        self.paths[1].write_text('Beta current changed.',encoding='utf-8')
        atlas.import_paths([self.paths[1]],root=self.root)
        # Every CLI invocation creates a separate process and reopens the same store.
        reopened=self.cli('graph-open',str(manifest))
        self.assertEqual(reopened['page']['selection'],dict(start=0,end=len(quote),quote=quote))
        self.assertEqual(reopened['page']['revision'],saved['revision']);self.assertTrue(reopened['page']['historical'])
        stale=self.cli('graph-claims')['revisions'][0]
        self.assertEqual(stale['id'],row['id']);self.assertTrue(stale['affected'])
        self.assertEqual(stale['endpoint_impacts']['target']['status'],'STALE')
        self.assertEqual(stale['endpoint_impacts']['target']['impact'],'CHANGED_CITED_PAGE')
        damaged=copy.deepcopy(saved);damaged['selection']['quote']='Current title must not be substituted'
        manifest.write_text(json.dumps(damaged),encoding='utf-8')
        self.assertEqual(self.cli('graph-open',str(manifest),okay=False)['reason'],'SOURCE_SPAN_MISMATCH')
        self.assertEqual(self.cli('graph-anchor',self.sources[1],'1','--revision',saved['revision'],
                                  '--start','1',okay=False)['reason'],'SOURCE_SPAN_INVALID')

    def test_own_support_span_rejects_missing_revision_wrong_quote_and_ambiguous_occurrence(self):
        first=self.save();support=graph.support_anchor(first['citations'][0],root=self.root)
        self.assertEqual(support['status'],'GRAPH_ANCHOR',support)
        opened=graph.open_anchor(support['anchor'],root=self.root)
        self.assertEqual(opened['page']['selection']['quote'],first['citations'][0]['quote'])
        for change,reason in ((dict(revision=''),'CITATION_REVISION_REQUIRED'),
                              (dict(quote='not on the source page'),'CITATION_QUOTE_NOT_ON_PAGE')):
            self.assertEqual(graph.support_anchor({**first['citations'][0],**change},root=self.root)['reason'],reason)
        self.paths[2].write_text('Evidence. Evidence.',encoding='utf-8')
        atlas.import_paths([self.paths[2]],root=self.root)
        current=self.capture(self.sources[2]);citation={k:current[k] for k in ('source_id','revision','page')}|{'quote':'Evidence.'}
        self.assertEqual(graph.support_anchor(citation,root=self.root)['reason'],'GRAPH_SUPPORT_SPAN_AMBIGUOUS')
        manifest=self.budget.path/'support.json';manifest.write_text(json.dumps(first['citations'][0]),encoding='utf-8')
        self.assertEqual(self.cli('graph-support',str(manifest))['anchor'],support['anchor'])

    def test_review_reject_and_target_change_preserve_prior_claim_and_independent_support(self):
        row=self.save();rejected=self.payload(record_id=row['record_id'],previous_id=row['id'])
        rejected['relation'].update(review='REJECTED',review_note='A literal reference does not establish equivalence.')
        latest=self.save(rejected)
        self.assertEqual(graph.rebuild(root=self.root)['status'],'GRAPH_REBUILT')
        rows=graph.claims(root=self.root)['revisions']
        self.assertEqual(len(rows),2);self.assertEqual(rows[1]['relation']['review'],'PROPOSED')
        self.assertEqual(rows[0]['relation']['review'],'REJECTED');self.assertEqual(rows[0]['id'],latest['id'])
        edge=next(e for e in atlas.snapshot(root=self.root)['edges'] if e.get('claim_id'))
        self.assertEqual(edge['status'],'REJECTED');self.assertEqual(edge['truth'],'DECLARATION_REVIEW_ONLY')
        self.assertEqual(rows[0]['citations'],rows[1]['citations'])


class GraphNativeHost(QObject):
    knowledgeUpdated=Signal(str);knowledgeImportFinished=Signal(str);knowledgePageReady=Signal(str)
    knowledgeTextReady=Signal(str);knowledgeGraphReady=Signal(str)
    def __init__(self,root):
        super().__init__();self.bridge=KnowledgeHost(root=root)
        self.bridge.updated.connect(self.knowledgeUpdated.emit);self.bridge.pageReady.connect(self.knowledgePageReady.emit)
        self.bridge.pageTextReady.connect(self.knowledgeTextReady.emit);self.bridge.graphReady.connect(self.knowledgeGraphReady.emit)
    @Slot(str,str,result=str)
    def knowledgeSnapshot(self,query,kind):return self.bridge.snapshot(query,kind)
    @Slot(str,result=str)
    def knowledgeDetail(self,source):
        if getattr(self,'detail_hook',None):
            hook,self.detail_hook=self.detail_hook,None;hook()
        return self.bridge.detail(source)
    @Slot(str,result=str)
    def knowledgeScene(self,source):return self.bridge.scene(source)
    @Slot(str,result=str)
    def knowledgeGraph(self,raw):return self.bridge.graph_command(raw)
    @Slot(result=bool)
    def knowledgeGraphRebuild(self):return self.bridge.graph_rebuild()
    @Slot(str,result=str)
    def knowledgeReader(self,raw):return self.bridge.reader(raw)
    @Slot(str,result=bool)
    def knowledgeReaderAction(self,raw):return self.bridge.reader_action(raw)
    @Slot(str,result=bool)
    def knowledgeReaderPage(self,raw):return self.bridge.reader_page(raw)
    @Slot(str,int,result=bool)
    def knowledgePage(self,source,page):return self.bridge.page(source,page)
    @Slot(str,int,str,result=bool)
    def knowledgePageRevision(self,source,page,revision):return self.bridge.page(source,page,revision=revision)


class GraphUiTests(GraphFixture):
    def setUp(self):
        super().setUp();self.native=GraphNativeHost(self.root);self.hosts.append(self.native.bridge)
        self.warnings=[];self.view=QQuickView()
        self.view.engine().warnings.connect(lambda errors:self.warnings.extend(v.toString() for v in errors))
        self.view.setResizeMode(QQuickView.SizeRootObjectToView)
        self.view.setSource(QUrl.fromLocalFile(str(PROJECT/'qml/components/KnowledgeSurface.qml')))
        self.assertEqual(self.view.status(),QQuickView.Ready,[e.toString() for e in self.view.errors()])
        self.pane=self.view.rootObject();self.pane.setProperty('surfaceHost',self.native)
        self.view.resize(1280,800);self.view.show();QTest.qWait(30);self.addCleanup(self.close_view)
    def close_view(self):
        self.view.close();self.view.setSource(QUrl());self.app.processEvents();self.assertEqual(self.warnings,[])
    def click(self,name):
        item=ui.visual_item(self.pane,name);self.assertIsNotNone(item,name)
        point=item.mapToScene(item.boundingRect().center())
        self.last_click=(name,item.isVisible(),item.isEnabled(),point.x(),point.y(),item.width(),item.height())
        QTest.mouseClick(self.view,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
        self.app.processEvents()
    def wait_page(self):
        for _ in range(300):
            self.app.processEvents()
            if not self.pane.property('pageBusy'):break
            QTest.qWait(10)
        self.assertFalse(self.pane.property('pageBusy'))
        return ui.variant(self.pane.property('pageView'))
    def test_actual_same_title_graph_nodes_keep_exact_note_after_rebuild_and_archived_open(self):
        self.pane.setProperty('filterKind','SOURCE');self.pane.refresh()
        self.pane.setProperty('mode','KARTA');QTest.qWait(20)
        self.click('knowledgeGraphNode'+self.sources[1]);page=self.wait_page()
        self.assertIsNotNone(page,(self.pane.property('notice'),ui.variant(self.pane.property('selectedNode')),self.last_click,self.pane.property('mode')))
        self.assertEqual(page['source_id'],self.sources[1]);self.assertEqual(page['text'],self.originals[1].split('\f')[0])
        self.assertTrue(self.pane.rebuildGraph())
        for _ in range(300):
            self.app.processEvents()
            if not self.pane.property('graphRebuildBusy'):break
            QTest.qWait(10)
        self.assertFalse(self.pane.property('graphRebuildBusy'))
        self.paths[1].write_text('New beta current.',encoding='utf-8');atlas.import_paths([self.paths[1]],root=self.root)
        self.assertTrue(self.pane.openGraphAnchor(self.anchors[1]));saved=self.wait_page()
        self.assertEqual(saved['revision'],self.anchors[1]['revision']);self.assertEqual(saved['text'],page['text'])
        self.assertEqual(self.cli('graph-candidates','Note')['ambiguous_name'],True)
    def test_actual_review_editor_appends_correction_and_exports_exact_own_sources(self):
        self.assertTrue(self.pane.openGraphReview(None))
        self.pane.findChild(QObject,'knowledgeGraphClaimText').setProperty('text','A reviewed literal reference.')
        self.pane.findChild(QObject,'knowledgeGraphType').setProperty('currentIndex',1)
        self.pane.findChild(QObject,'knowledgeGraphLink').setProperty('text','../beta/Note.md')
        self.pane.findChild(QObject,'knowledgeGraphQuote').setProperty('text',self.originals[0].split('\f')[0])
        self.pane.findChild(QObject,'knowledgeGraphSubject').setProperty('currentIndex',0)
        self.pane.findChild(QObject,'knowledgeGraphTarget').setProperty('currentIndex',1)
        self.pane.findChild(QObject,'knowledgeGraphSupport').setProperty('currentIndex',0)
        self.assertTrue(self.pane.saveGraphClaim(),self.pane.property('graphNotice'))
        self.pane.findChild(QObject,'knowledgeGraphReview').setProperty('currentIndex',1)
        self.pane.findChild(QObject,'knowledgeGraphReviewNote').setProperty('text','Exact link and independent destination checked.')
        self.pane.findChild(QObject,'knowledgeGraphClaimText').setProperty('text','Corrected declaration; no identity inference.')
        self.assertTrue(self.pane.saveGraphClaim(),self.pane.property('graphNotice'))
        self.assertTrue(self.pane.exportGraph())
        self.assertEqual(json.loads(self.pane.property('graphExport')),self.cli('provenance-export')['bundle'])
        rows=self.cli('graph-claims')['revisions'];self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['relation']['review'],'REVIEWED');self.assertEqual(rows[1]['relation']['review'],'PROPOSED')
        self.assertEqual(rows[0]['citations'],rows[1]['citations'])
    def test_actual_anchor_rejects_other_project_without_name_fallback(self):
        other=self.budget.path/'other-project'
        atlas.import_paths(self.paths[:2],root=other)
        wrong=graph.candidates('Note',root=other)['candidates'][0]['anchor']
        self.assertFalse(self.pane.openGraphAnchor(wrong))
        self.assertEqual(self.pane.property('notice'),'GRAPH_PROJECT_MISMATCH')
        self.assertIsNone(ui.variant(self.pane.property('pageView')))
    def test_actual_review_support_click_selects_saved_span_and_delayed_detail_is_ignored(self):
        row=self.save();self.pane.refresh()
        self.click('knowledgeGraphReviewButton')
        self.assertTrue(self.pane.findChild(QObject,'knowledgeGraphReviewDialog').property('visible'))
        self.pane.editGraphClaim(row)
        self.assertTrue(self.pane.openGraphSupport(row['citations'][0]))
        page=self.wait_page()
        self.assertEqual(page['selection'],dict(start=0,end=len(row['citations'][0]['quote']),quote=row['citations'][0]['quote']))
        self.assertEqual(page['source_id'],self.sources[0]);self.assertEqual(page['revision'],row['citations'][0]['revision'])
        generation=self.pane.property('viewRevision')
        self.native.detail_hook=lambda:self.pane.setProperty('viewRevision',generation+1)
        self.assertTrue(self.pane.openGraphAnchor(self.anchors[1]))
        self.assertEqual(ui.variant(self.pane.property('pageView'))['source_id'],self.sources[0])


if __name__=='__main__':unittest.main()
