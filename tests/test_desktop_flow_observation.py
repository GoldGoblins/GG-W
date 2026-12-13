"""Actual ordinary FLOW Qt tree; read-only operator seams, no main or providers."""
import ast
from contextlib import ExitStack,redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import patch
from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
HOST_SOURCE=''
ObservationHost=None


def compile_host(source):
    tree=ast.parse(source)
    cls=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=='ChatSurfaceHost')
    wanted={'_desk_window','_desk_find','_desk_class_name','_desk_is_web_surface','_desk_item_name',
            '_desk_is_heavy_surface','_desk_child_items','_desk_loader_item','_desk_walk_visible',
            '_desk_content_item','_desk_visible_items','_desk_item_shown','_desk_item_label',
            '_desk_list_names','_desk_list_names_unchecked','_desk_find_label','_desk_point',
            '_desk_plain_echo','_desk_start','_desk_binding_category','_desk_check_binding'}
    methods=[node for node in cls.body if isinstance(node,ast.FunctionDef) and node.name in wanted]
    assert {node.name for node in methods}==wanted
    definition=ast.parse('class ObservationHost:\n    pass\n').body[0]
    definition.body=methods
    scope=dict(time=time,json=json,os=os,Any=Any)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[definition],type_ignores=[])),
                 '<production desktop observation>','exec'),scope)
    return scope['ObservationHost']


HOST_SOURCE=(PROJECT/'backend/chat_surface_host.py').read_text(encoding='utf-8')
ObservationHost=compile_host(HOST_SOURCE)


class OrdinaryFlowObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.resources=ExitStack();self.addCleanup(self.resources.close)
        outer=self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-desk007-case-'))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(outer)))
        from backend import desktop_operator as operator,sensitive_ui_guard,task_scoped_action_grant
        self.operator=operator
        self.resources.enter_context(patch.object(sensitive_ui_guard,'active',return_value=False))
        self.resources.enter_context(patch.object(task_scoped_action_grant,'runtime_authorize_effect',return_value=None))
        self.windows=[];self.engines=[];self.items=[];self.terminals=[]
        self.addCleanup(self.destroy_qt)
    def tearDown(self):
        self.budget.check_budget()
    def destroy_qt(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        for terminal in self.terminals:terminal._stop_worker()
        for window in self.windows:
            window.hide();window.close();window.deleteLater()
        # processEvents() alone does not drain DeferredDelete without exec().
        # Destroy the scene while its QML engine still owns valid contexts.
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        self.items.clear()
        for engine in self.engines:engine.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        self.windows.clear();self.engines.clear();self.terminals.clear()
        self.app.processEvents()
    def probe(self,root,*,binding=True):
        probe=ObservationHost()
        probe._qml_root=root
        probe.walletCaptureToken=lambda:0
        probe.walletCaptureAllowed=lambda token:token==0
        probe._desk_job=None
        probe._desk_payment_rejection_category=''
        probe.results=[]
        probe._desk_finish=lambda command,**fields:probe.results.append(fields)
        if not binding:
            probe._desk_binding_category=lambda:''
            probe._desk_content_item=lambda:root
            probe._desk_point=lambda item:(10,10)
        return probe
    def command(self,query):
        return self.operator.validate_command(dict(schema=self.operator.SCHEMA_COMMAND,
            command_id='deskop-owned-fixture',action='FIND',text=query))
    def find_result(self,probe,query):
        command=self.command(query)
        probe._desk_start(command)
        fields=probe.results[-1]
        return self.operator.make_result(command,**fields)
    def flow_window(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtQuick import QQuickWindow
        engine=QQmlEngine();self.engines.append(engine)
        warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(row.toString() for row in rows))
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(PROJECT/'qml/components/FlowTuiHole.qml')))
        self.assertTrue(component.isReady(),[error.toString() for error in component.errors()])
        flow=component.create();self.assertIsNotNone(flow,[error.toString() for error in component.errors()])
        self.items.extend([component,flow])
        window=QQuickWindow();self.windows.append(window)
        window.setWidth(1000);window.setHeight(720)
        flow.setParentItem(window.contentItem());flow.setParent(window.contentItem())
        flow.setWidth(1000);flow.setHeight(720)
        value=dict(run=dict(id='owned-run',request='Owned synthetic data',state='PAUSED'),
                   counts=dict(total=1,running=0,completed=0),
                   recent_runs=[dict(id='owned-run',request='Owned synthetic data',state='PAUSED')],
                   execution={},config=dict(max_inflight=1,max_calls=10,deadline_s=60,timeout_s=2,retries=0))
        flow.setProperty('statusJson',json.dumps(value))
        flow.setProperty('jobRows',[dict(id='owned-job',key='owned_planner',role='planner',state='FAILED')])
        window.show()
        for _ in range(4):self.app.processEvents()
        self.assertFalse(warnings,warnings)
        return window,flow,warnings

    def test_actual_flow_qml_named_controls_and_labels_are_traversable(self):
        from PySide6.QtQuick import QQuickItem
        window,flow,warnings=self.flow_window()
        probe=self.probe(window)
        self.assertTrue(probe._desk_class_name(flow).startswith('FlowTuiHole'))
        self.assertFalse(probe._desk_is_heavy_surface(flow))
        for name in ('flowRecentRuns','flowStart','flowJobList','flowJobDetail'):
            with self.subTest(name=name):
                actual=flow.findChild(QQuickItem,name)
                self.assertIsNotNone(actual,name)
                self.assertIs(probe._desk_find(name),actual,name)
        self.assertIsNotNone(probe._desk_find_label('Tidigare k\u00f6rningar'))
        rows=probe._desk_list_names('owned_planner')
        self.assertTrue(rows,rows)
        self.assertTrue(all('owned_planner' in row for row in rows))
        self.assertFalse(warnings,warnings)

    def test_real_terminal_raster_remains_opaque_with_named_flow_impostor(self):
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        from backend.terminal_grid import TerminalGrid
        window=QQuickWindow();self.windows.append(window)
        window.setWidth(100);window.setHeight(100);window.show()
        terminal=TerminalGrid(window.contentItem());self.terminals.append(terminal)
        terminal.setObjectName('flowTuiHost')
        hidden=QQuickItem(terminal);hidden.setObjectName('ownedRasterDescendant')
        hidden.setWidth(10);hidden.setHeight(10);self.items.append(hidden)
        self.app.processEvents()
        probe=self.probe(window)
        self.assertEqual(probe._desk_class_name(terminal),'TerminalGrid')
        self.assertTrue(probe._desk_is_heavy_surface(terminal))
        self.assertIsNone(probe._desk_find('ownedRasterDescendant'))

    def test_empty_find_cli_and_batch_report_no_match_without_changing_success_semantics(self):
        from backend import desktop_read_batch as batch
        from tests.test_desktop_operator_observation import Item
        probe=self.probe(Item(),binding=False)
        def submit(command,**kwargs):
            return self.find_result(probe,command['text'])
        with patch.object(self.operator,'submit',side_effect=submit):
            stdout=io.StringIO()
            with redirect_stdout(stdout):code=self.operator.main(['find','owned-missing-query'])
            value=json.loads(stdout.getvalue())
            self.assertEqual(code,0)
            self.assertTrue(value['ok'])
            self.assertEqual(value['reason_code'],'NO_MATCH')
            self.assertEqual(value['names'],[])
            self.assertEqual(value['text'],'owned-missing-query')
            self.assertEqual(value['image'],'')
            result=batch.run_batch(dict(schema=batch.SCHEMA,requests=[
                dict(key='missing',action='FIND',query='owned-missing-query')]),timeout=2)
        row=result['results'][0]
        self.assertFalse(result['ok'])
        self.assertEqual((row['state'],row['ok'],row['reason_code']),('MISSING',False,'NO_MATCH'))
        self.assertEqual(row['observation']['names'],[])

    def test_bounded_find_no_match_does_not_assert_exhaustive_absence(self):
        from tests.test_desktop_operator_observation import Item
        root=Item()
        root.children=[Item('background-'+str(n)) for n in range(230)]
        target=Item('owned-later-target',text='Owned later target');root.children.append(target)
        probe=self.probe(root,binding=False)
        # Existing bounds are deliberate: public FIND sees the bounded snapshot;
        # exact named resolution can still find a later target in the same tree.
        self.assertIs(probe._desk_find('owned-later-target'),target)
        result=self.find_result(probe,'owned-later-target')
        self.assertEqual(result['reason_code'],'NO_MATCH')
        self.assertEqual(result['names'],[])
        self.assertEqual(result['text'],'owned-later-target')
        self.assertNotIn('absent',result['text'].lower())

    def test_sensitive_capture_guard_still_prevents_any_semantic_traversal(self):
        from tests.test_desktop_operator_observation import Item
        probe=self.probe(Item('ownedSensitive'),binding=False)
        probe.walletCaptureToken=lambda:-1
        with patch.object(probe,'_desk_list_names',side_effect=AssertionError('SENSITIVE_TRAVERSAL')) as traversal:
            result=self.find_result(probe,'ownedSensitive')
            traversal.assert_not_called()
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason_code'],'SENSITIVE_UI_ACTIVE')
        self.assertEqual(result['names'],[])


if __name__=='__main__':unittest.main()
