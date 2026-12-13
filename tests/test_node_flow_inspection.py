"""Frozen NODES provenance and actual Qt/QML slot integration."""
from __future__ import annotations

import ast
import copy
import json
import math
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from backend import node_flow as N
from backend import machine_graph as G


class InspectionTests(unittest.TestCase):
    def setUp(self):
        N.reset()
        self.memory = patch('backend.long_memory.density', return_value=0.25)
        self.memory.start()
        self.addCleanup(self.memory.stop)
        self.addCleanup(N.reset)

    def test_default_scalar_semantics_and_full_explanation(self):
        row = N.snapshot()
        self.assertEqual(len(row['blocks']),8)
        self.assertEqual(len(row['wires']),9)
        values = row['eval']['values']
        self.assertEqual(values['INTENT'],0.7)
        self.assertEqual(values['MEMORY'],0.3)
        self.assertEqual(values['BUILDER'],0.7)
        self.assertEqual(values['CRITIC'],0.7)
        self.assertEqual(values['EVIDENCE'],0.24)
        expected = round(sum(abs(v-sum((0.7,0.55,0.24,0.7,0.7))/5)
                             for v in (0.7,0.55,0.24,0.7,0.7))/5*2,4)
        self.assertEqual(values['FRONT_MAN'],expected)
        self.assertEqual(values['CHAT'],expected)
        trace = row['eval']['traces']['FRONT_MAN']
        self.assertEqual(len(trace['contributions']),5)
        self.assertEqual(trace['parameters'],dict(gain=1,mix=1,loops=2))
        self.assertIn('mean(abs',trace['formula'])
        for block in row['blocks']:
            self.assertIn('ingen modellaktivering',block['inspection_text'])
            self.assertEqual(block['trace']['value_kind'],'COMPUTED_VISUALIZATION_SIGNAL')
            self.assertFalse(block['trace']['output_is_source_evidence'])

    def test_one_memory_read_per_complete_snapshot_and_no_fact_claim(self):
        with patch('backend.long_memory.density',side_effect=(0.5,0.9)) as density:
            row=N.snapshot()
        density.assert_called_once()
        memory=row['eval']['inputs']['sources']['MEMORY']
        self.assertEqual(memory['kind'],'LOCAL_METRIC')
        self.assertEqual(memory['metric'],0.5)
        self.assertIsNone(memory['source_revision'])
        self.assertFalse(memory['evidence_available'])

    def test_unavailable_memory_is_labelled_baseline_without_fake_observation(self):
        with patch('backend.long_memory.density',side_effect=OSError('unavailable')):
            row=N.snapshot()
        block=next(b for b in row['blocks'] if b['node_id']=='MEMORY')
        self.assertIn('Minnesmått otillgängligt',block['inspection_text'])
        self.assertEqual(block['trace']['source']['metric_state'],'UNAVAILABLE_BASELINE_USED')
        self.assertEqual(block['trace']['source']['kind'],'VISUALIZATION_BASELINE')
        self.assertNotIn('metric',block['trace']['source'])

    def test_same_frozen_inputs_compare_parameters_without_reread(self):
        frozen=N.capture_inputs()
        before=N.evaluate(frozen_inputs=frozen)
        N.layout()['BUILDER']['params']['gain']=0.2
        with patch('backend.long_memory.density',side_effect=AssertionError('unexpected source read')):
            after=N.evaluate(frozen_inputs=frozen)
        self.assertEqual(before['inputs'],after['inputs'])
        self.assertNotEqual(before['configuration_revision'],after['configuration_revision'])
        self.assertNotEqual(before['values']['BUILDER'],after['values']['BUILDER'])
        self.assertEqual(after['traces']['CRITIC']['contributions'][0]['value'],after['values']['BUILDER'])
        self.assertEqual(after['traces']['BUILDER']['parameters']['gain'],0.2)

    def test_input_revision_fences_mutation_and_nonfinite_data(self):
        frozen=N.capture_inputs()
        frozen['bases']['INTENT']=0.9
        with self.assertRaisesRegex(G.MachineGraphError,'INPUT_REVISION_MISMATCH'):
            N.evaluate(frozen_inputs=frozen)
        frozen=N.capture_inputs()
        frozen['bases']['INTENT']=math.inf
        with self.assertRaisesRegex(G.MachineGraphError,'INPUT_VALUE_INVALID'):
            N.evaluate(frozen_inputs=frozen)

    def test_mutable_read_is_not_product_state(self):
        row=N.snapshot()
        expected=N.configuration_revision()
        row['blocks'][0]['params']['gain']=0
        row['eval']['traces']['CHAT']['parameters']['gain']=0
        row['eval']['inputs']['bases']['CHAT']=2
        self.assertEqual(N.configuration_revision(),expected)
        self.assertEqual(N.snapshot()['eval']['traces']['CHAT']['parameters']['gain'],1)

    def test_wire_contract_tracks_actual_source_and_receiving_port(self):
        row=N.snapshot()
        wire=next(w for w in row['wires'] if w['edge_id']=='wire-builder-critic')
        info=wire['information']
        self.assertEqual((info['node_id'],info['port_id']),('CRITIC','in_plan'))
        self.assertEqual(info['schema_id'],N.STREAM_SCHEMA)
        self.assertEqual(info['semantic_id'],N.SEMANTIC)
        self.assertEqual(info['meaning'],'information stream')
        self.assertEqual(info['sources'][0]['node_id'],'BUILDER')
        self.assertEqual(info['sources'][0]['value'],row['eval']['values']['BUILDER'])
        self.assertEqual(info['configuration_revision'],row['eval']['configuration_revision'])
        self.assertEqual(info['input_revision'],row['eval']['inputs']['input_revision'])
        self.assertEqual(info['actual_effect'],'NONE')
        self.assertEqual(info['flow_job_execution'],'NOT_OBSERVED')
        self.assertIn('Schema:',wire['inspection_text'])

    def test_missing_receiving_evidence_and_reconnect_stay_truthful(self):
        cut=N.disconnect('wire-builder-critic')
        critic=next(b for b in cut['blocks'] if b['node_id']=='CRITIC')
        port=next(p for p in critic['ports'] if p['port_id']=='in_plan')
        self.assertIn('CONNECTION',port['information']['missing_required'])
        self.assertIn('anslutning',port['inspection_text'])
        connected=N.connect('BUILDER','out','CRITIC','in_plan')
        critic=next(b for b in connected['blocks'] if b['node_id']=='CRITIC')
        port=next(p for p in critic['ports'] if p['port_id']=='in_plan')
        self.assertEqual(port['information']['missing_required'],['EXACT_REVIEW_DECLARATION_ON_CONNECTED_WIRE'])
        self.assertEqual(port['information']['state'],'MISSING_REVIEW')
        self.assertFalse(port['information']['source_evidence_available'])

    def test_evidence_port_does_not_accept_visualization_as_evidence(self):
        from dataclasses import replace
        source=G.NodeSpec('SOURCE','test.source','v1','SELF',
            (G.PortSpec('out',G.OUTPUT,'evidence.v1','evidence','EVIDENCE','source evidence'),))
        target=G.NodeSpec('CHECK','test.check','v1','SELF',
            (G.PortSpec('in',G.INPUT,'evidence.v1','evidence','EVIDENCE','mandatory evidence'),))
        flow=G.MachineGraph((source,target),(G.EdgeSpec('e','SOURCE','out','CHECK','in'),))
        evaluated=N.evaluate(flow)
        info=N._port_inspection(flow,target,target.ports[0],evaluated)
        self.assertEqual(info['missing_required'],['SOURCE_EVIDENCE','SOURCE_REVISION'])
        self.assertEqual(info['state'],'MISSING')
        self.assertTrue(info['source_evidence_required'])
        self.assertFalse(info['source_evidence_available'])

    def test_layout_and_repeated_renders_preserve_node_state_and_signal(self):
        before=N.snapshot()
        moved=N.move('BUILDER',0,330)
        self.assertEqual(moved['eval'],before['eval'])
        self.assertEqual(next(b for b in moved['blocks'] if b['node_id']=='BUILDER')['x'],0)
        self.assertEqual(N.snapshot()['eval'],before['eval'])
        self.assertEqual(N.graph().graph_sha256(),before['graph_sha256'])

    def test_disable_keeps_inspection_and_unavailable_cycle_never_fabricates_value(self):
        disabled=N.toggle_node('CRITIC',False)
        self.assertEqual(disabled['eval']['values']['CRITIC'],0)
        row=next(b for b in disabled['blocks'] if b['node_id']=='CRITIC')
        self.assertEqual(row['ports'][0]['information']['state'],'DISABLED')
        N.reset()
        cycle=N.connect('CHAT','out','BUILDER','in_ask')
        self.assertIsNone(cycle['eval']['values']['CHAT'])
        self.assertEqual(cycle['eval']['traces']['CHAT']['error'],'SIGNAL_CYCLE_UNRESOLVED')
        self.assertEqual(cycle['eval']['values']['INTENT'],0.7)
        self.assertIsNone(cycle['eval']['stream'])

    def test_invalid_nodes_finite_clamping_and_rejected_connection_are_atomic(self):
        original=copy.deepcopy(N.layout())
        for action in (lambda:N.move('UNKNOWN',4,5),lambda:N.set_param('UNKNOWN','gain',1)):
            with self.assertRaisesRegex(G.MachineGraphError,'NODE_UNKNOWN'):action()
            self.assertEqual(N.layout(),original)
        before=N.graph().graph_sha256()
        with self.assertRaises(G.MachineGraphError):N.connect('CHAT','in','RISK','out')
        self.assertEqual(N.graph().graph_sha256(),before)
        moved=N.move('CHAT',math.inf,math.nan)
        chat=next(b for b in moved['blocks'] if b['node_id']=='CHAT')
        self.assertEqual((chat['x'],chat['y']),(40,40))
        N.set_param('CHAT','mix',2)
        self.assertEqual(N.layout()['CHAT']['params']['mix'],1)


def bridge_type():
    """Use exact existing product slot code, with no constructor/worker effects."""
    from PySide6.QtCore import QObject,Slot
    original=Path(os.environ.get('GG_NODES_ORIGINAL',Path(__file__).resolve().parents[1]))
    tree=ast.parse((original/'backend/chat_surface_host.py').read_text(encoding='utf-8'))
    owner=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=='ChatSurfaceHost')
    names={'_node_flow_json','nodeFlowStatus','nodeFlowReset','nodeFlowConnect','nodeFlowDisconnect','nodeFlowMove','nodeFlowSetParam'}
    body=[node for node in owner.body if isinstance(node,ast.FunctionDef) and node.name in names]
    assert len(body)==len(names)
    cls=ast.ClassDef(name='NodesBridge',bases=[ast.Name(id='QObject',ctx=ast.Load())],keywords=[],body=body,decorator_list=[])
    namespace=dict(QObject=QObject,Slot=Slot,json=json,node_flow=N)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),'<exact-product-nodes-slots>','exec'),namespace)
    return namespace['NodesBridge']


class NodesQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        cls.app=QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        N.reset()
        self.memory=patch('backend.long_memory.density',return_value=0.25)
        self.memory.start();self.addCleanup(self.memory.stop)
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        from PySide6.QtQuick import QQuickWindow
        self.warnings=[]
        self.engine=QQmlEngine()
        self.engine.warnings.connect(lambda errors:self.warnings.extend(str(e.toString()) for e in errors))
        self.host=bridge_type()()
        self.component=QQmlComponent(self.engine,QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'qml/components/NodeSurface.qml')))
        self.root=self.component.createWithInitialProperties(dict(surfaceHost=self.host))
        self.assertIsNotNone(self.root,[e.toString() for e in self.component.errors()])
        self.window=QQuickWindow()
        self.window.resize(1100,650)
        self.root.setWidth(1100);self.root.setHeight(650)
        self.root.setParentItem(self.window.contentItem())
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.close_qt)

    def close_qt(self):
        self.window.close()
        self.root.setParentItem(None)
        self.root.deleteLater()
        self.component.deleteLater()
        self.engine.deleteLater()
        self.host.deleteLater()
        self.app.processEvents()
        N.reset()

    def call(self,expression):
        from PySide6.QtQml import QQmlExpression
        query=QQmlExpression(self.engine.rootContext(),self.root,expression)
        result=query.evaluate()
        self.assertFalse(query.hasError(),query.error().toString())
        self.app.processEvents()
        return result

    def status(self):
        return json.loads(self.root.property('statusJson'))

    def item(self,name):
        # Repeater delegates follow the visual parent tree, not QObject ownership.
        pending=[self.root]
        while pending:
            item=pending.pop()
            if item.objectName()==name:return item
            pending.extend(item.childItems())
        return None

    def test_actual_slots_qml_model_and_inspection_bindings(self):
        from PySide6.QtCore import QObject
        row=self.status()
        self.assertEqual(len(row['blocks']),8)
        header=self.item('nodeFlowHeader_BUILDER')
        self.assertIsNotNone(header)
        self.assertIn('Gain 1',header.property('inspectionText'))
        self.call("setParam('BUILDER','gain',0.2)")
        row=self.status()
        self.assertEqual(row['eval']['traces']['BUILDER']['parameters']['gain'],0.2)
        header=self.item('nodeFlowHeader_BUILDER')
        self.assertIn('Gain 0.2',header.property('inspectionText'))
        self.call("dropWire('wire-builder-critic')")
        critic=next(b for b in self.status()['blocks'] if b['node_id']=='CRITIC')
        self.assertIn('CONNECTION',critic['ports'][0]['information']['missing_required'])
        self.assertEqual(self.warnings,[])

    def test_actual_wire_hit_and_error_retention_reset(self):
        from PySide6.QtCore import QObject
        # BUILDER (436,76) to CRITIC (260,216): exact cubic midpoint.
        wire=self.call('JSON.stringify(wireAt(348,146))')
        if isinstance(wire,tuple):wire=wire[0]
        parsed=json.loads(wire)
        self.assertEqual(parsed['edge_id'],'wire-builder-critic')
        self.assertIn('Schema:',parsed['inspection_text'])
        before=self.root.property('statusJson')
        self.call("setParam('CHAT','unknown',2)")
        self.assertEqual(self.root.property('statusJson'),before)
        self.assertIn('PARAM_UNKNOWN',self.root.property('snapshotNotice'))
        self.call('resetFlow()')
        self.assertEqual(self.root.property('snapshotNotice'),'')
        self.assertEqual(len(self.status()['wires']),9)
        self.assertEqual(self.warnings,[])

    def test_real_qt_hover_opens_existing_header_inspection(self):
        from PySide6.QtCore import QPoint,QPointF
        from PySide6.QtQml import QQmlExpression,qmlContext
        from PySide6.QtTest import QTest
        header=self.item('nodeFlowHeader_BUILDER')
        point=header.mapToScene(QPointF(30,12))
        QTest.mouseMove(self.window,QPoint(round(point.x()),round(point.y())))
        QTest.qWait(420)
        self.assertTrue(header.property('containsMouse'))
        query=QQmlExpression(qmlContext(header),header,'ToolTip.visible')
        value=query.evaluate()
        if isinstance(value,tuple):value=value[0]
        self.assertFalse(query.hasError(),query.error().toString())
        self.assertTrue(value)
        self.assertIn('Gain 1',header.property('inspectionText'))
        self.assertEqual(self.warnings,[])

    def test_scene_render_and_layout_do_not_change_graph_or_input_identity(self):
        from PySide6.QtTest import QTest
        before=self.status()
        self.window.resize(900,600)
        QTest.qWait(20)
        self.call("moveBlock('CHAT',900,270)")
        after=self.status()
        self.assertEqual(before['eval'],after['eval'])
        self.assertEqual(before['graph_sha256'],after['graph_sha256'])
        self.assertEqual(next(b for b in after['blocks'] if b['node_id']=='CHAT')['x'],900)
        self.assertEqual(self.warnings,[])


if __name__=='__main__':
    unittest.main(verbosity=2)
