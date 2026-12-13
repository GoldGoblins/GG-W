"""Real retained-source, revision, CLI and Qt checks; no providers or native input."""
from __future__ import annotations
import ast
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import sqlite3
import hashlib
import time
import unittest
from unittest.mock import patch

from backend import node_flow as N, machine_graph as G
from backend import research_desk as D, research_workbench as W, research_evidence as E

ORIGINAL=Path(os.environ['GG_NODES_ORIGINAL'])
STAGE=Path(__file__).resolve().parents[1]


class Revisions(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='node-case-',dir=os.environ['GG_NODE_SCRATCH'])
        self.addCleanup(self.temporary.cleanup)
        self.directory=Path(self.temporary.name)
        self.root=patch.object(D,'ROOT',self.directory/'desk');self.root.start();self.addCleanup(self.root.stop)
        self.memory=patch('backend.long_memory.density',return_value=0.25)
        self.memory.start();self.addCleanup(self.memory.stop)
        N._JOURNAL=False;N._OWNER=None;N._HEAD='';N._WORKBENCH=None;N._CLAIM='';N._RESTORING=False;N._IN_MUTATION=False;N._GESTURE=None
        N.reset();N.bind_workbench()
        self.addCleanup(self.detach)

    def detach(self):
        N._JOURNAL=False;N._OWNER=None;N._HEAD='';N._WORKBENCH=None;N._CLAIM='';N._GESTURE=None
        N.reset()

    def make_source(self,*,review=False,contradicts=False):
        # Real canonical disk text, retained through the production API. It
        # proves text identity only, never factual truth or this harness's label.
        text=(ORIGINAL/'AGENTS.md').read_text('utf-8')
        quote='The visible Workbench authority lane is always TASK_SCOPED'
        self.assertIn(quote,text)
        observation=W.observe('nodes-proof',(ORIGINAL/'AGENTS.md').as_uri(),text,'Actual local AGENTS source')
        claim=W.create_claim('nodes-proof','The local source describes a task scoped authority lane.')['claim_id']
        citation=W.cite_claim(claim,'nodes-proof',observation['observation_id'],quote,
            source_part='DOCUMENT',relation='CONTRADICTS' if contradicts else 'SUPPORTS',
            expected_version=observation['version'])['citation_id']
        if review:
            head=W.record_claim_event(claim,'first','FIRST_OBSERVATION','Retained exact local source')['head']
            W.record_claim_event(claim,'classification','CLASSIFICATION','Source text reviewed; truth remains undeclared',
                expected_head=head,assessment={'claim_type':'INTERPRETATION','finding_state':'RECHECKED'},
                evidence=[{'citation_id':citation,'role':'SUPPORTS'}])
        N.workbench_command('node_bind_claim',claim_id=claim)
        return claim,citation,observation

    def port(self,node,port):
        return next(p for b in N.snapshot()['blocks'] if b['node_id']==node for p in b['ports'] if p['port_id']==port)

    def test_real_default_ports_have_control_specific_enforced_requirements(self):
        self.assertEqual(N.revision_history()['revisions'][0]['operation'],'BASELINE')
        for node,port,kind in [('EVIDENCE','in_mem','EXACT_RETAINED_CITATION'),('CRITIC','in_plan','EXACT_CLAIM_REVIEW')]:
            row=self.port(node,port)
            self.assertEqual(row['information_requirement'],kind)
            self.assertEqual(row['information']['information_requirement'],kind)
            self.assertTrue(row['information']['missing_required'])
            self.assertEqual(row['information']['revision_requirement'],
                'EXACT_RETAINED_SOURCE_TEXT' if node=='EVIDENCE' else 'EXACT_RETAINED_SOURCE_TEXT_AND_REVIEW_HEAD')
        self.assertEqual(len(N.snapshot()['blocks']),8)
        self.assertEqual(len(N.snapshot()['wires']),9)

    def test_actual_retained_source_revision_reaches_control_on_real_wire(self):
        claim,citation,observation=self.make_source()
        info=self.port('EVIDENCE','in_mem')['information']
        self.assertEqual(info['state'],'SOURCE_BOUND')
        self.assertTrue(info['source_evidence_available'])
        self.assertEqual(info['retained_sources'][0]['source_revision'],observation['version'])
        self.assertEqual(info['retained_sources'][0]['observation_id'],observation['observation_id'])
        self.assertEqual(info['retained_sources'][0]['revision_kind'],'SHA256_RETAINED_REDACTED_TEXT')
        self.assertEqual(info['branch']['supplying_nodes'],['MEMORY'])
        self.assertEqual(self.port('FRONT_MAN','in_evidence')['information']['state'],'SOURCE_BOUND')
        self.assertEqual(info['branch']['truth'],'NOT_ESTABLISHED')
        self.assertEqual(info['actual_effect'],'NONE')
        self.assertEqual(info['flow_job_execution'],'NOT_OBSERVED')
        self.assertEqual(info['branch']['evidence_basis'],'LIVE_RETAINED_STORE_CHECK')
        self.assertIn('supporting citations',info['branch']['selected_condition'])
        self.assertFalse(N.snapshot()['eval']['traces']['MEMORY']['output_is_source_evidence'])

    def test_changed_source_is_rejected_without_fabricated_revision_or_new_job(self):
        claim,citation,observation=self.make_source()
        with W._db(write=True) as db:
            db.execute("UPDATE wb_observations SET body=body||' changed' WHERE id=?",(observation['observation_id'],))
        info=self.port('EVIDENCE','in_mem')['information']
        self.assertEqual(info['state'],'REJECTED_SOURCE')
        self.assertFalse(info['source_evidence_available'])
        self.assertFalse(info['branch']['creates_jobs'])
        self.assertTrue(info['branch']['rejected_evidence'])

    def test_missing_source_and_named_contradiction_branch_stay_visible(self):
        claim,citation,observation=self.make_source(contradicts=True)
        info=self.port('EVIDENCE','in_mem')['information']
        self.assertEqual(info['state'],'CONTESTED_SOURCE')
        self.assertIn('EXACT_SUPPORTING_CITATION',info['missing_required'])
        self.assertFalse(info['source_evidence_available'])
        self.assertIn('CONTESTED_SOURCE',self.port('EVIDENCE','in_mem')['inspection_text'])
        with W._db(write=True) as db:
            db.execute('DELETE FROM wb_claim_citations WHERE id=?',(citation,))
            db.execute('DELETE FROM wb_observations WHERE id=?',(observation['observation_id'],))
        self.assertEqual(self.port('EVIDENCE','in_mem')['information']['state'],'MISSING_SOURCE')

    def test_review_is_a_real_recorded_declaration_with_its_own_missing_branch(self):
        claim,citation,observation=self.make_source()
        self.assertEqual(self.port('CRITIC','in_plan')['information']['state'],'MISSING_REVIEW')
        head=W.record_claim_event(claim,'first','FIRST_OBSERVATION','First observed source')['head']
        W.record_claim_event(claim,'review','CLASSIFICATION','Explicit local source review',expected_head=head,
            assessment={'finding_state':'RECHECKED'},evidence=[{'citation_id':citation,'role':'SUPPORTS'}])
        self.assertEqual(self.port('CRITIC','in_plan')['information']['state'],'REVIEW_DECLARED')
        self.assertEqual(self.port('FRONT_MAN','in_critic')['information']['state'],'REVIEW_DECLARED')
        self.assertTrue(self.port('CRITIC','in_plan')['information']['review_head'])
        history=W.claim_history(claim)
        W.record_claim_event(claim,'reject','CLASSIFICATION','Reviewer rejected the claim',expected_head=history['head'],
            assessment={'finding_state':'REJECTED'},evidence=[{'citation_id':citation,'role':'SUPPORTS'}])
        info=self.port('CRITIC','in_plan')['information']
        self.assertEqual(info['state'],'REJECTED_REVIEW')
        self.assertFalse(info['source_evidence_available'])

    def test_disconnected_and_wrong_producer_do_not_supply_required_evidence(self):
        self.make_source(review=True)
        N.disconnect('wire-mem-ev')
        self.assertIn('CONNECTION',self.port('EVIDENCE','in_mem')['information']['missing_required'])
        N.connect('INTENT','out','EVIDENCE','in_mem')
        info=self.port('EVIDENCE','in_mem')['information']
        self.assertEqual(info['state'],'MISSING_SOURCE')
        self.assertEqual(info['branch']['forwarded_payload'],[])
        self.assertIn('SOURCE_PAYLOAD_ON_CONNECTED_WIRE',info['missing_required'])

    def test_disable_changes_branch_and_edges_in_one_revision(self):
        self.make_source()
        count=N.revision_history()['total']
        N.toggle_node('EVIDENCE',False)
        self.assertEqual(N.revision_history()['total'],count+1)
        self.assertEqual(self.port('EVIDENCE','in_mem')['information']['state'],'DISABLED')
        restored=N.restore_revision(N.revision_history()['revisions'][1]['id'])
        self.assertTrue(next(b for b in restored['blocks'] if b['node_id']=='EVIDENCE')['enabled'])
        self.assertEqual(self.port('EVIDENCE','in_mem')['information']['state'],'SOURCE_BOUND')

    def test_parameter_revision_has_before_after_same_frozen_source_and_numeric_inputs(self):
        self.make_source(review=True)
        N.set_param('BUILDER','gain',0.2)
        head=N.revision_history()['head']
        with patch.object(N,'capture_inputs',side_effect=AssertionError('unexpected reread')),patch.object(N,'_capture_control',side_effect=AssertionError('unexpected reread')):
            compared=N.compare_revision(head)
        self.assertEqual(compared['before']['inputs'],compared['after']['inputs'])
        self.assertEqual(compared['before']['control_inputs'],compared['after']['control_inputs'])
        self.assertNotEqual(compared['before']['values']['BUILDER'],compared['after']['values']['BUILDER'])
        self.assertTrue(compared['after']['control_inputs']['citations'])
        self.assertEqual(compared['after']['control_inputs']['claim_id'],N._CLAIM)
        self.assertEqual(compared['after']['control_check'],'FROZEN_RECORDED_INPUT_REPLAY_NOT_REVALIDATED')

    def test_saved_review_keeps_original_revision_when_source_later_changes(self):
        claim,citation,observation=self.make_source(review=True)
        N.set_param('CHAT','gain',0.4)
        head=N.revision_history()['head']
        first=N.compare_revision(head)
        with W._db(write=True) as db:
            db.execute("UPDATE wb_observations SET body='damaged original' WHERE id=?",(observation['observation_id'],))
        self.assertEqual(N.compare_revision(head),first)
        self.assertEqual(self.port('EVIDENCE','in_mem')['information']['state'],'REJECTED_SOURCE')

    def test_reopen_preserves_graph_enabled_parameters_layout_and_workbench_link(self):
        self.make_source(review=True)
        N.set_param('BUILDER','gain',0.6);N.set_param('FRONT_MAN','loops',3)
        N.move('CHAT',901,203);N.toggle_node('RISK',False)
        before=N._configuration();head=N._HEAD;linked=N.snapshot()['workbench_link']
        N._JOURNAL=False;N._HEAD='';N._WORKBENCH=None;N.reset()
        N.bind_workbench()
        self.assertEqual(N._configuration(),before)
        self.assertEqual(N._HEAD,head)
        self.assertEqual(N.snapshot()['workbench_link'],linked)
        self.assertEqual(self.port('EVIDENCE','in_mem')['information']['state'],'SOURCE_BOUND')

    def test_storage_and_invalid_edit_failures_rollback_without_history_forgery(self):
        self.make_source()
        before=N._configuration();head=N._HEAD
        with patch.object(N,'_LIMIT_REVISIONS',N.revision_history()['total']):
            with self.assertRaisesRegex(G.MachineGraphError,'STORAGE_LIMIT'):N.set_param('CHAT','gain',0.5)
        self.assertEqual(N._configuration(),before);self.assertEqual(N._HEAD,head)
        with self.assertRaisesRegex(G.MachineGraphError,'DISABLE_NODE_NOT_FOUND'):N.toggle_node('UNKNOWN',False)
        self.assertEqual(N._configuration(),before);self.assertEqual(N._HEAD,head)

    def test_gesture_storage_failure_rolls_back_whole_unsaved_gesture(self):
        self.make_source();before=N._configuration();head=N._HEAD
        count=N.revision_history()['total']
        N.begin_edit()
        for value in (0.2,0.3,0.4):N.set_param('CHAT','gain',value)
        self.assertEqual(N.revision_history()['total'],count)
        with patch.object(N,'_LIMIT_REVISIONS',count):
            with self.assertRaisesRegex(G.MachineGraphError,'STORAGE_LIMIT'):N.finish_edit()
        self.assertIsNone(N._GESTURE)
        self.assertEqual(N._configuration(),before);self.assertEqual(N._HEAD,head)

    def test_concurrent_cli_head_change_during_gesture_is_preserved_and_local_gesture_rejected(self):
        self.make_source();count=N.revision_history()['total']
        N.begin_edit();N.set_param('CHAT','gain',0.2)
        environment=dict(os.environ,GG_RESEARCH_DESK_ROOT=str(D.ROOT),PYTHONPATH=str(STAGE)+os.pathsep+str(ORIGINAL))
        edited=subprocess.run([sys.executable,'-X','utf8','-B',str(STAGE/'gg-research'),'workbench','node_edit'],
            input=json.dumps(dict(edit='parameter',node_id='RISK',key='gain',value=0.4)),
            capture_output=True,text=True,encoding='utf-8',env=environment,cwd=STAGE,timeout=25)
        self.assertEqual(edited.returncode,0,edited.stderr[-1000:])
        external=json.loads(edited.stdout)
        with self.assertRaisesRegex(G.MachineGraphError,'NODE_REVISION_HEAD_CHANGED'):N.finish_edit()
        self.assertIsNone(N._GESTURE)
        self.assertEqual(N.snapshot()['revision_head'],external['revision_head'])
        self.assertEqual(N.layout()['RISK']['params']['gain'],0.4)
        self.assertEqual(N.layout()['CHAT']['params']['gain'],1)
        self.assertEqual(N.revision_history()['total'],count+1)

    def test_corrupt_saved_revision_cannot_be_restored(self):
        self.make_source();head=N._HEAD;before=N._configuration()
        with W._db(write=True) as db:
            db.execute("UPDATE wb_node_revisions SET payload=replace(payload,'BIND_SOURCE_CLAIM','INJECTED') WHERE id=?",(head,))
        with self.assertRaisesRegex(G.MachineGraphError,'CORRUPT'):N.restore_revision(head)
        self.assertEqual(N._configuration(),before)

    def test_runtime_owner_restore_uses_existing_guarded_graph_patch(self):
        import main
        # Exact real ChatBridge methods without constructing UI/services/jobs.
        owner=main.ChatBridge.__new__(main.ChatBridge)
        main.QObject.__init__(owner)
        owner._machine_graph=main._build_workbench_machine_graph()
        N.bind_workbench(owner)
        self.make_source();original=N._HEAD
        graph=owner._machine_graph
        owner.apply_machine_graph_patch(G.GraphPatch(graph.graph_sha256(),(G.GraphOperation(op=G.OP_DISABLE_EDGE,edge_id='call-01'),)))
        self.assertFalse(owner._machine_graph_edge_enabled('call-01'))
        self.assertEqual(N._HEAD,original,'Main graph patch must retain its RAM-only contract')
        N.set_param('BUILDER','gain',0.4)
        self.assertEqual(N.revision_history()['revisions'][0]['operation'],'PARAMETER')
        N.restore_revision(original)
        self.assertTrue(owner._machine_graph_edge_enabled('call-01'))
        self.assertEqual(G.digest_json(owner.machine_graph_snapshot()),N.snapshot()['workbench_link']['graph_sha256'])
        self.assertEqual(N.revision_history()['revisions'][0]['operation'],'RESTORE:'+original)

    def test_exact_main_startup_binding_reopens_saved_editor_and_runtime_graph(self):
        import main
        owner=main.ChatBridge.__new__(main.ChatBridge);main.QObject.__init__(owner)
        owner.initialize_startup_machine_graph()
        self.make_source()
        graph=owner._machine_graph
        owner.apply_machine_graph_patch(G.GraphPatch(graph.graph_sha256(),(G.GraphOperation(op=G.OP_DISABLE_EDGE,edge_id='call-03'),)))
        N.set_param('CHAT','gain',0.5)
        saved=N._configuration();head=N._HEAD
        reopened=main.ChatBridge.__new__(main.ChatBridge);main.QObject.__init__(reopened)
        reopened.initialize_startup_machine_graph()
        self.assertFalse(reopened._machine_graph_edge_enabled('call-03'))
        self.assertEqual(N._HEAD,head);self.assertEqual(N._configuration(),saved)

    def test_changed_workbench_contract_or_effect_edge_is_rejected(self):
        self.make_source();saved=N._runtime_graph()
        changed=copy.deepcopy(saved);changed['nodes'][0]['implementation_id']='changed'
        with self.assertRaisesRegex(G.MachineGraphError,'WORKBENCH_GRAPH_REVISION_CHANGED'):N._restore_runtime(changed)
        changed=copy.deepcopy(saved)
        next(e for e in changed['edges'] if e['edge_id']=='effect-01')['enabled']=False
        with self.assertRaisesRegex(G.MachineGraphError,'WORKBENCH_RUNTIME_BINDING_NOT_SUPPORTED'):N._restore_runtime(changed)
        self.assertEqual(N._runtime_graph(),saved)

    def test_observation_is_read_only_and_nonblocking_while_separate_writer_is_held(self):
        self.make_source(review=True)
        database=D.ROOT/D.DB_NAME
        def image():
            return {path.name:hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in (database,Path(str(database)+'-wal')) if path.exists()}
        writer=sqlite3.connect(database,timeout=0.2)
        try:
            writer.execute('BEGIN IMMEDIATE')
            before=image();head=N._HEAD
            begin=time.monotonic()
            with patch.object(N,'_workbench_db',side_effect=AssertionError('read path opened writer')):
                for index in range(5):
                    result=N.snapshot()
                    self.assertEqual(result['eval']['branches']['EVIDENCE.in_mem']['selected_outcome'],'SOURCE_BOUND')
                    N.evaluate();N.revision_history();N.compare_revision(head)
            self.assertLess(time.monotonic()-begin,3)
            self.assertEqual(N._HEAD,head)
            self.assertEqual(image(),before)
        finally:writer.rollback();writer.close()

    def test_read_only_empty_status_does_not_create_database_or_schema(self):
        self.detach()
        other=self.directory/'empty'
        from backend import long_memory as memory
        memory_root=self.directory/'empty-memory'
        self.memory.stop()
        with patch.object(D,'ROOT',other),patch.object(memory,'_root',return_value=memory_root):
            result=N.workbench_command('node_status')
            self.assertEqual(result['eval']['inputs']['sources']['MEMORY']['metric'],0)
            self.assertFalse(memory_root.exists())
            self.assertFalse(other.exists())
            for value in ('yes',1,None):
                with self.assertRaisesRegex(ValueError,'MEMORY_READ_ONLY_FLAG_INVALID'):
                    memory.density(read_only=value)
            self.assertFalse(memory_root.exists())
            memory._write_index(memory_root,{**memory._empty_index(),'order':['retained-a','retained-b']})
            def image():return {path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in memory_root.iterdir()}
            before=image()
            self.assertNotIn(memory.LOCK_NAME,before)
            result=N.workbench_command('node_status')
            self.assertEqual(result['eval']['inputs']['sources']['MEMORY']['metric'],0.0312)
            self.assertEqual(image(),before)
            self.assertFalse(other.exists())
        self.detach()

    def test_actual_cli_reopens_edits_compares_and_restores_same_journal(self):
        self.make_source(review=True)
        head=N._HEAD
        environment=dict(os.environ,GG_RESEARCH_DESK_ROOT=str(D.ROOT),PYTHONPATH=str(STAGE)+os.pathsep+str(ORIGINAL))
        def call(operation,**payload):
            result=subprocess.run([sys.executable,'-X','utf8','-B',str(STAGE/'gg-research'),'workbench',operation],
                input=json.dumps(payload),capture_output=True,text=True,encoding='utf-8',env=environment,cwd=STAGE,timeout=25)
            self.assertEqual(result.returncode,0,result.stderr[-2000:]+result.stdout[-1000:])
            return json.loads(result.stdout)
        edited=call('node_edit',edit='parameter',node_id='CHAT',key='gain',value=0.2)
        compared=call('node_compare',revision=edited['revision_head'])
        self.assertEqual(compared['after']['traces']['CHAT']['parameters']['gain'],0.2)
        self.assertEqual(compared['before']['inputs'],compared['after']['inputs'])
        self.assertTrue(compared['after']['control_inputs']['citations'])
        restored=call('node_restore',revision=head)
        self.assertEqual(next(b for b in restored['blocks'] if b['node_id']=='CHAT')['params']['gain'],1)
        self.assertEqual(N.snapshot()['revision_head'],restored['revision_head'])
        self.assertGreaterEqual(call('node_history')['total'],3)

    def test_six_cli_operations_are_literal_discovered_and_classified_without_grants(self):
        from backend import workbench_registry as registry, tool_adapter_scope as scope
        import socket
        reads={'workbench.node_status','workbench.node_history','workbench.node_compare'}
        writes={'workbench.node_bind_claim','workbench.node_edit','workbench.node_restore'}
        with patch.object(D,'_db',side_effect=AssertionError('catalog opened state')),\
             patch.object(W,'command',side_effect=AssertionError('catalog executed dispatch')),\
             patch.object(socket,'socket',side_effect=AssertionError('catalog opened network')):
            catalog=registry._tool_catalog(STAGE,'research')
        adapter=catalog['adapters'][0]
        rows={row['operation']:row for row in adapter['operations']}
        self.assertEqual(len(rows),58)
        self.assertTrue(reads|writes<=set(rows))
        for operation in reads|writes:
            row=rows[operation]
            self.assertEqual(row['effect'],'READ_ONLY' if operation in reads else 'LOCAL_STATE_WRITE')
            self.assertEqual(row['read_variant'],{} if operation in reads else None)
            self.assertEqual(row['read_only'],operation in reads)
            self.assertEqual(row['action_authority'],'NONE')
            self.assertEqual(row['execution'],'NOT_AVAILABLE')
            reference=registry.tool_command_reference('research',operation,repo_root=STAGE)
            self.assertEqual(reference['action_authority'],'NONE')
            self.assertEqual(reference['path'],'backend/research_workbench.py')
            source=(STAGE/reference['path']).read_bytes()
            self.assertEqual(reference['source_sha256'],hashlib.sha256(source).hexdigest())
            line=source.decode('utf-8').splitlines()[reference['line']-1]
            self.assertIn(operation.split('.',1)[1],line)
        self.assertEqual(scope.effect('research','workbench.node_unknown'),('QUERY_OR_MUTATION_WITH_STORAGE_EFFECT',None))
        with self.assertRaisesRegex(ValueError,'TOOL_COMMAND_UNREGISTERED'):
            registry.tool_command_reference('research','workbench.node_unknown',repo_root=STAGE)


class QtRevision(Revisions):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        cls.app=QGuiApplication.instance() or QGuiApplication([])

    def test_qt_real_port_tooltip_slider_edit_and_reopen_bindings(self):
        from PySide6.QtCore import QObject,Slot,QUrl,QPointF,QPoint,Qt
        from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlExpression
        from PySide6.QtQuick import QQuickWindow
        from PySide6.QtTest import QTest
        self.make_source(review=True)
        tree=ast.parse((STAGE/'backend/chat_surface_host.py').read_text('utf-8'))
        owner=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
        names={'_node_flow_json','nodeFlowStatus','nodeFlowReset','nodeFlowConnect','nodeFlowDisconnect','nodeFlowMove','nodeFlowSetParam','nodeFlowBeginEdit','nodeFlowFinishEdit'}
        cls=ast.ClassDef(name='ExactNodeBridge',bases=[ast.Name(id='QObject',ctx=ast.Load())],keywords=[],
            body=[n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name in names],decorator_list=[])
        namespace=dict(QObject=QObject,Slot=Slot,json=json,node_flow=N)
        exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),'<exact-product-nodes-slots>','exec'),namespace)
        bridge=namespace['ExactNodeBridge']()
        engine=QQmlEngine();warnings=[]
        engine.warnings.connect(lambda errors:warnings.extend(e.toString() for e in errors))
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(STAGE/'qml/components/NodeSurface.qml')))
        surface=component.createWithInitialProperties(dict(surfaceHost=bridge))
        window=QQuickWindow()
        try:
            self.assertIsNotNone(surface,[e.toString() for e in component.errors()])
            surface.setWidth(1100);surface.setHeight(650);self.app.processEvents()
            before=json.loads(surface.property('statusJson'))
            q=QQmlExpression(engine.rootContext(),surface,"setParam('BUILDER','gain',0.3)")
            q.evaluate();self.assertFalse(q.hasError(),q.error().toString());self.app.processEvents()
            after=json.loads(surface.property('statusJson'))
            self.assertNotEqual(before['revision_head'],after['revision_head'])
            block=next(b for b in after['blocks'] if b['node_id']=='EVIDENCE')
            port=next(p for p in block['ports'] if p['port_id']=='in_mem')
            self.assertIn('SOURCE_BOUND',port['inspection_text'])
            self.assertIn('Källtext:',port['inspection_text'])
            self.assertIn('node_restore',after['inspection_text'])
            N.restore_revision(before['revision_head'])
            q=QQmlExpression(engine.rootContext(),surface,'refresh()');q.evaluate();self.app.processEvents()
            restored=json.loads(surface.property('statusJson'))
            self.assertEqual(next(b for b in restored['blocks'] if b['node_id']=='BUILDER')['params']['gain'],1)
            self.assertEqual(restored['workbench_link'],before['workbench_link'])
            window.resize(1100,650);surface.setParentItem(window.contentItem());window.show();self.app.processEvents()
            pending=[surface];slider=None
            while pending:
                item=pending.pop()
                if item.objectName()=='nodeFlowGain_BUILDER':slider=item;break
                pending.extend(item.childItems())
            self.assertIsNotNone(slider)
            count=N.revision_history()['total']
            point=slider.mapToScene(QPointF(slider.width()/2,slider.height()/2))
            QTest.mousePress(window,Qt.LeftButton,pos=QPoint(round(point.x()),round(point.y())))
            self.app.processEvents();self.assertIsNotNone(N._GESTURE)
            for dx in (12,24,36,48):
                QTest.mouseMove(window,QPoint(round(point.x()+dx),round(point.y())))
                self.app.processEvents()
                self.assertEqual(N.revision_history()['total'],count)
            QTest.mouseRelease(window,Qt.LeftButton,pos=QPoint(round(point.x()+48),round(point.y())))
            self.app.processEvents()
            self.assertIsNone(N._GESTURE)
            self.assertEqual(N.revision_history()['total'],count+1)
            final=N._configuration()
            self.assertNotEqual(final['layout']['BUILDER']['params']['gain'],1)
            N._JOURNAL=False;N._HEAD='';N.reset();N.bind_workbench()
            self.assertEqual(N._configuration(),final)
            pending=[surface];header=None
            while pending:
                item=pending.pop()
                if item.objectName()=='nodeFlowHeader_BUILDER':header=item;break
                pending.extend(item.childItems())
            self.assertIsNotNone(header)
            count=N.revision_history()['total'];before_move=N._configuration()
            point=header.mapToScene(QPointF(30,12))
            QTest.mousePress(window,Qt.LeftButton,pos=QPoint(round(point.x()),round(point.y())))
            for dx in (12,24,36):
                QTest.mouseMove(window,QPoint(round(point.x()+dx),round(point.y()+dx)))
                self.app.processEvents()
            self.assertIsNotNone(N._GESTURE)
            self.assertEqual(N.revision_history()['total'],count)
            header.ungrabMouse();self.app.processEvents()
            self.assertIsNone(N._GESTURE)
            self.assertEqual(N.revision_history()['total'],count+1)
            self.assertNotEqual(N._configuration()['layout']['BUILDER'],before_move['layout']['BUILDER'])
            QTest.mouseRelease(window,Qt.LeftButton,pos=QPoint(round(point.x()+36),round(point.y()+36)))
            self.assertEqual(warnings,[])
        finally:
            window.close()
            if surface:surface.setParentItem(None);surface.deleteLater()
            component.deleteLater();bridge.deleteLater();engine.deleteLater();self.app.processEvents()


if __name__=='__main__':unittest.main(verbosity=2)
