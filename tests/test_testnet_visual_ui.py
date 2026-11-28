"""Real QML source transitions; public synthetic projections, no node effects."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ['QML_DISABLE_DISK_CACHE'] = '1'
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtWidgets import QApplication
from backend.test_artifact_budget import ArtifactBudget
from tests.test_protocol_observation_projection import projection_fixture

ROOT = Path(__file__).resolve().parents[1]


class TestnetVisualUi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='gg-testnet-visual-ui-')
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.engine = QQmlEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda rows:self.warnings.extend(r.toString() for r in rows))
        self.addCleanup(self.engine.deleteLater)
        self.components = []
        self.items = []

    def create(self, name):
        component = QQmlComponent(self.engine, QUrl.fromLocalFile(str(ROOT/'qml/components'/name)))
        self.assertFalse(component.isError(), component.errorString())
        item = component.create()
        self.assertIsNotNone(item, component.errorString())
        self.components.append(component)
        self.items.append(item)
        self.addCleanup(item.deleteLater)
        return item

    def js(self, item, source):
        expression = QQmlExpression(qmlContext(item), item, source)
        result = expression.evaluate()
        self.assertFalse(expression.hasError(), expression.error().toString())
        result = result[0] if isinstance(result, tuple) else result
        return result.toVariant() if hasattr(result, 'toVariant') else result

    def settle(self):
        until = time.monotonic()+.04
        while time.monotonic()<until:self.app.processEvents()

    @staticmethod
    def packet(stale=False):
        native = projection_fixture()[0].snapshot()
        native['observation'] = dict(source='LOCAL_CLI', read_only=True, owned_testnet=True,
            source_handle='observation-'+'a'*32, reader_handle='reader', publication_sequence=4,
            stale=stale, node_label='Node C')
        native['state'] = 'STOPPED' if stale else 'RUNNING'
        native['block_graph']['stale'] = stale
        return dict(network_page='DAG', parallel_dag=native, local_node_sources=dict(
            automatic_testnet=True, selection='AUTOMATIC', state='SELECTED', view_available=True,
            selected_handle=native['observation']['source_handle'], sources=[dict(handle=native['observation']['source_handle'])]))

    def test_real_merge_adopts_test_from_running_demo_without_start_controls(self):
        hub = self.create('OmniSurface.qml')
        demo = dict(parallel_dag=dict(state='RUNNING', chain_id='experimental',
                    block_graph=dict(blocks=[dict(hash='demo')]), lan_setup=dict(active=False)))
        patch = self.packet()
        merge = lambda old,new:self.js(hub,'mergeTelemetry('+json.dumps(old)+','+json.dumps(new)+')')
        adopted = merge(demo, patch)
        self.assertEqual(adopted['parallel_dag'], patch['parallel_dag'])
        self.assertNotIn('demo', json.dumps(adopted))
        generic = deepcopy(patch);generic['local_node_sources']['automatic_testnet']=False
        self.assertEqual(merge(demo, generic), demo)
        wrong = deepcopy(patch);wrong['local_node_sources']['selected_handle']='other'
        self.assertEqual(merge(demo, wrong), demo)
        owned_lan = deepcopy(demo);owned_lan['parallel_dag']['lan_setup']['active']=True
        self.assertEqual(merge(owned_lan, patch), owned_lan)
        older = deepcopy(patch);older['parallel_dag']['observation']['publication_sequence']=3
        self.assertEqual(merge(adopted, older)['parallel_dag'], adopted['parallel_dag'])
        retained = self.packet(stale=True)
        self.assertEqual(merge(adopted, retained)['parallel_dag'], retained['parallel_dag'])
        self.assertEqual(self.warnings, [])

    def test_automatic_test_uses_existing_graph_and_preserves_layout_geometry(self):
        dashboard = self.create('GGParallelDagDashboard.qml')
        for width,height in ((975,630),(1050,650),(480,550)):
            dashboard.setWidth(width);dashboard.setHeight(height)
            dashboard.setProperty('state', dict(parallel_dag=dict(state='STOPPED')))
            self.settle()
            geometry = self.js(dashboard, '[sourceBar.height,workspace.x,workspace.y,workspace.width,workspace.height,workspace.summaryHeight,workspace.barHeight,workspace.graphHeight]')
            for stale in (False,True):
                packet = self.packet(stale)
                dashboard.setProperty('state', packet)
                self.settle()
                self.assertEqual(self.js(dashboard,'[sourceBar.height,workspace.x,workspace.y,workspace.width,workspace.height,workspace.summaryHeight,workspace.barHeight,workspace.graphHeight]'), geometry)
                self.assertTrue(self.js(dashboard,'automaticTestnet&&observerReadOnly&&!sourcePickerVisible&&!canAct'))
                self.assertEqual(self.js(dashboard,'graph.blocks.length'), 2)
                self.assertEqual(self.js(dashboard,'children.filter(function(c){return c.objectName==="localTestnetPanel"}).length'),0)
            explicit = self.packet();explicit['local_node_sources']['selection']='EXPLICIT'
            dashboard.setProperty('state',explicit);self.settle()
            self.assertTrue(self.js(dashboard,'sourcePickerVisible&&!automaticTestnet&&observerReadOnly'))
        self.assertEqual(self.warnings, [])

    def test_network_view_keeps_testnet_layout_before_retained_history_arrives(self):
        hub = self.create('OmniSurface.qml')
        hub.setWidth(980); hub.setHeight(600)
        hub.setProperty('embedded', True)
        hub.setProperty('page', 'DAG')
        self.settle()
        dashboard = hub.findChild(QQuickItem, 'parallelDagDashboard')
        self.assertIsNotNone(dashboard)
        self.assertEqual(self.js(dashboard, 'sourceStatusText'), 'Läser testnätets status…')

        lab = dict(state='STOPPED', mode='LOCAL_PARALLEL_PROPOSAL_DAG',
                   producer_count=8, transactions_validated=0)
        hub.setProperty('state', dict(parallel_dag=lab, local_node_sources=dict(state='NONE')))
        self.settle()
        self.assertTrue(self.js(dashboard, 'paymentNetworkView&&observerReadOnly'))
        self.assertEqual(self.js(dashboard, 'metricAt(1).value'), '—')
        self.assertFalse(dashboard.findChild(QQuickItem, 'dagStart').isVisible())
        self.assertFalse(dashboard.findChild(QQuickItem, 'dagBlockRelationsGraph').isVisible())
        self.assertFalse(dashboard.findChild(QQuickItem, 'dagTelemetryLayout').isVisible())
        self.assertEqual(hub.property('dagNetworkLabel'), 'DAGoblin · TESTNÄT')

        retained = self.packet(stale=True)
        retained['parallel_dag']['observation']['historical'] = True
        hub.setProperty('state', retained)
        self.settle()
        self.assertTrue(self.js(dashboard, 'financialSource&&!sourceUnavailable'))
        self.assertEqual(self.js(dashboard, 'metricAt(1).value'),
                         self.js(dashboard, 'number(dag.certified_transactions)'))
        self.assertEqual(self.js(dashboard, 'graph.blocks.length'), 2)
        self.assertTrue(dashboard.findChild(QQuickItem, 'dagBlockRelationsGraph').isVisible())
        self.assertEqual(hub.property('dagNetworkLabel'), 'DAGoblin · TESTNÄT')

        hub.setProperty('state', dict(parallel_dag=dict(lab, state='RUNNING', blocks_admitted=91,
                                                      transactions_validated=25000),
                                      local_node_sources=dict(state='NONE')))
        self.settle()
        self.assertTrue(self.js(dashboard, 'paymentNetworkView&&observerReadOnly'))
        self.assertEqual(self.js(dashboard, 'metricAt(1).value'), '—')
        self.assertFalse(dashboard.findChild(QQuickItem, 'dagStart').isVisible())
        self.assertEqual(hub.property('dagNetworkLabel'), 'DAGoblin · TESTNÄT')

        hub.setProperty('embedded', False)
        self.settle()
        self.assertFalse(self.js(dashboard, 'paymentNetworkView'))
        self.assertEqual(self.js(dashboard, 'metricAt(1).value'), '25000')
        self.assertEqual(hub.property('dagNetworkLabel'), 'DAGoblin · LOKALT PROTOKOLLABB')
        self.assertEqual(self.warnings, [])

    def test_replica_shows_current_local_sync_height_in_existing_contact_row(self):
        dashboard = self.create('GGParallelDagDashboard.qml')
        packet = self.packet()
        dag = packet['parallel_dag']
        dag.update(state='SYNCING', connection_state='SYNCING', node_ready=False)
        dag['protocol_network'].update(node_role='REPLICA', sync_height='6693')
        dashboard.setProperty('state', deepcopy(packet))
        self.settle()
        self.assertEqual(self.js(dashboard, 'connectionStatusText()'), 'Synkar · SDK-höjd 6 693')
        dag['observation']['stale'] = True
        dashboard.setProperty('state', deepcopy(packet))
        self.settle()
        self.assertNotIn('6 693', self.js(dashboard, 'connectionStatusText()'))
        self.assertEqual(self.warnings, [])

    def test_full_source_choice_cannot_be_replaced_by_previous_automatic_telemetry(self):
        hub=self.create('OmniSurface.qml');hub.setProperty('page','DAG')
        initial=self.packet()
        initial['local_node_sources'].update(reader_handle='same-reader',selection_revision=0)
        self.js(hub,'apply('+json.dumps(json.dumps(dict(assets=[],ui_operation={},**initial)))+')')
        self.js(hub,'applyTelemetry('+json.dumps(json.dumps(initial))+')')
        self.js(hub,'pendingTelemetry='+json.dumps(json.dumps(initial)))
        catalog=dict(reader_handle='same-reader',selection_revision=1,state='CHOICE_REQUIRED',
            selection='AUTOMATIC',automatic_testnet=False,view_available=True,selected_handle=None,
            sources=[dict(handle='candidate-'+str(index),label='Node '+str(index)) for index in range(6)])
        response=dict(assets=[],ui_operation={},parallel_dag=None,local_node_sources=catalog)
        self.js(hub,'apply('+json.dumps(json.dumps(response))+')');self.settle()
        self.assertEqual(self.js(hub,'networkState.local_node_sources'),catalog)
        self.assertIsNone(self.js(hub,'networkState.parallel_dag'))
        self.assertEqual(self.js(hub,'pendingTelemetry'),'')
        dashboard=hub.findChild(QQuickItem,'parallelDagDashboard')
        self.assertIsNotNone(dashboard)
        self.assertTrue(self.js(dashboard,'sourcePickerVisible&&sourceUnavailable&&observerReadOnly'))
        picker=dashboard.findChild(QQuickItem,'dagObservationSourcePicker')
        self.assertIsNotNone(picker);self.assertEqual(picker.property('count'),7)
        self.assertEqual(picker.property('currentIndex'),-1)
        self.assertEqual(self.warnings,[])

    def test_automatic_owned_view_keeps_replica_picker_stable_during_refresh(self):
        dashboard=self.create('GGParallelDagDashboard.qml');dashboard.setWidth(975);dashboard.setHeight(630)
        packet=self.packet();selected=packet['local_node_sources']['selected_handle']
        owned=[dict(handle=selected if index==2 else 'owned-'+str(index),label='Node '+str(index),
            source_profile='Owned'+str(index),node_role='VALIDATOR',environment='TESTNET',
            owned_testnet=True,available=True,stale=False,historical=False) for index in range(4)]
        packet['local_node_sources']['sources']=owned
        dashboard.setProperty('state',deepcopy(packet));self.settle()
        self.assertTrue(self.js(dashboard,'automaticTestnet&&sourcePickerVisible&&observerReadOnly'))
        peer=dict(handle='replica-public-fixture',label='Separate FULL CLI',source_profile='ReplicaFixture',
            node_role='REPLICA',environment='TESTNET',owned_testnet=False,available=True,stale=False,historical=False)
        packet['local_node_sources']['sources'].append(peer)
        dashboard.setProperty('state',deepcopy(packet));self.settle()
        self.assertTrue(self.js(dashboard,'automaticTestnet&&sourcePickerVisible&&!sourceUnavailable&&observerReadOnly&&!canAct'))
        self.assertEqual(self.js(dashboard,'sourceBar.height'),38)
        picker=dashboard.findChild(QQuickItem,'dagObservationSourcePicker')
        self.assertEqual(picker.property('count'),6);self.assertEqual(picker.property('currentIndex'),0)
        self.assertEqual(self.js(dashboard,'sourceOptions[5].handle'),peer['handle'])
        self.assertIn('REPLICA',self.js(dashboard,'sourceOptions[5].display'))
        self.assertEqual(self.js(dashboard,'graph.blocks.length'),2)
        self.assertEqual(self.js(dashboard,'sourceState.selected_handle'),selected)
        viewport=dashboard.findChild(QQuickItem,'dagMainViewport')
        geometry=(viewport.y(),viewport.height())
        changed=deepcopy(packet);changed['local_node_sources']['sources'][-1]['stale']=True
        changed['parallel_dag']['certified_transactions']='5000'
        dashboard.setProperty('state',changed);self.settle()
        self.assertEqual(picker.property('count'),5)
        self.assertEqual(self.js(dashboard,'metricAt(1).value'),'5000')
        self.assertEqual((viewport.y(),viewport.height()),geometry)
        self.assertEqual(picker.property('currentIndex'),0)
        dashboard.setProperty('state',deepcopy(packet));self.settle()
        self.assertIn('Separate FULL CLI',self.js(dashboard,'sourceOptions[5].display'))
        self.assertEqual((viewport.y(),viewport.height()),geometry)
        for change in (dict(available=False),dict(historical=True)):
            with self.subTest(change=change):
                changed=deepcopy(packet);changed['local_node_sources']['sources'][-1].update(change)
                dashboard.setProperty('state',changed);self.settle()
                self.assertTrue(self.js(dashboard,'automaticTestnet&&sourcePickerVisible'))
                self.assertEqual(picker.property('count'),5)
        explicit=deepcopy(packet);explicit['local_node_sources'].update(selection='EXPLICIT',selected_handle=peer['handle'])
        explicit['parallel_dag']['observation'].update(owned_testnet=False,source_handle=peer['handle'])
        dashboard.setProperty('state',explicit);self.settle()
        self.assertTrue(self.js(dashboard,'!automaticTestnet&&sourcePickerVisible&&observerReadOnly'))
        self.assertEqual(picker.property('currentIndex'),5)
        self.assertEqual(self.warnings,[])

    def test_retained_dag_observation_keeps_the_chart_and_last_rail_section_reachable(self):
        dashboard=self.create('GGParallelDagDashboard.qml');dashboard.setWidth(980);dashboard.setHeight(425)
        window=QQuickWindow();window.resize(980,425)
        dashboard.setParentItem(window.contentItem());window.show();self.addCleanup(window.close)
        packet=self.packet(stale=True)
        packet['parallel_dag']['observation']['historical']=True
        packet['local_node_sources']['sources'][0].update(historical=True,live=False)
        packet['parallel_dag']['protocol_network']['own_journals']={'accounts':[
            dict(profile=f'Wallet{index}',signed_batches_exact='2',journal={'archive_segments':'0'})
            for index in range(16)]}
        dashboard.setProperty('state',packet);self.settle()
        self.assertTrue(self.js(dashboard,'!sourcePickerVisible&&paymentNetworkView'))
        self.assertEqual(self.js(dashboard,'certifiedPaymentRows.length'),2)
        self.assertFalse(dashboard.findChild(QQuickItem,'dagCreateWave').isVisible())
        self.assertTrue(dashboard.findChild(QQuickItem,'dagNewTestPayment').isVisible())
        rail=dashboard.findChild(QQuickItem,'dagRailScroll')
        self.assertIsNotNone(rail)
        overflow=rail.property('contentHeight')-rail.height()
        self.assertGreater(overflow,0)
        rail.setProperty('contentY',overflow)
        self.settle()
        self.assertAlmostEqual(rail.property('contentY'),overflow)
        self.assertTrue(rail.property('atYEnd'))
        self.assertEqual(self.warnings,[])


if __name__=='__main__':unittest.main()
