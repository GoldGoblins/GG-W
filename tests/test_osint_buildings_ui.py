"""Actual canonical QML consumer and installed Qt/MapLibre offline rendering."""
import ast
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QT_QUICK_CONTROLS_STYLE='Basic', QML_DISABLE_DISK_CACHE='1')
os.environ['QTWEBENGINE_CHROMIUM_FLAGS']='--disable-background-networking --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --disable-gpu-compositing'
from PySide6.QtCore import QObject, QUrl, Slot, QCoreApplication, QEvent
from PySide6.QtQml import QQmlEngine, QQmlComponent, QQmlExpression
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineQuick import QtWebEngineQuick
from shiboken6 import delete
from backend.osint_host import OsintHost
from backend.test_artifact_budget import ArtifactBudget
from tests.test_osint_buildings import ROOT, package


def bridge():
    """Use exact product slots without starting the complete application."""
    tree=ast.parse((ROOT/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
    names={'osintCommand','osintSnapshot','osintViewportSnapshot','osintSaveUi','osintLoadUi'}
    methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in methods}==names
    unit=ast.Module(body=[ast.ClassDef(name='Bridge',bases=[ast.Name(id='QObject',ctx=ast.Load())],keywords=[],body=methods,decorator_list=[])],type_ignores=[])
    namespace=dict(QObject=QObject,Slot=Slot)
    exec(compile(ast.fix_missing_locations(unit),'exact-product-osint-slots','exec'),namespace)
    host=namespace['Bridge']();host._osint=OsintHost(host)
    return host


class DenyRemote(QWebEngineUrlRequestInterceptor):
    def __init__(self):super().__init__();self.denied=[]
    def interceptRequest(self, info):
        if info.requestUrl().scheme() not in ('file','blob','data','qrc','about'):
            self.denied.append(info.requestUrl().scheme());info.block(True)


class BuildingUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QtWebEngineQuick.initialize()
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()));self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)

    def wait(self, check, message, seconds=12):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            value=check()
            if value:return value
            QTest.qWait(10)
        self.fail(message)

    def test_normal_qml_import_selection_temporal_export_and_plain_text(self):
        engine=QQmlEngine();component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/OsintSurface.qml')))
        self.assertTrue(component.isReady(),[e.toString() for e in component.errors()])
        host=bridge();pane=component.createWithInitialProperties(dict(width=1100,height=720,surfaceHost=host))
        self.assertIsNotNone(pane,[e.toString() for e in component.errors()])
        engine.rootContext().setContextProperty('root',pane)
        def qml(code):
            expression=QQmlExpression(engine.rootContext(),pane,code);value=expression.evaluate()
            self.assertFalse(expression.hasError(),expression.error().toString())
            # PySide returns (QJSValue, isUndefined) for evaluate.
            if isinstance(value,tuple):value=value[0]
            return value.toVariant() if hasattr(value,'toVariant') else value
        try:
            p=package();p['dataset']['source']='<img src="https://invalid.test/x">';p['tiles'][0]['features'][0]['id']='<b>source object</b>'
            self.assertTrue(qml('root.importBuildings('+json.dumps(json.dumps(p))+')'))
            self.assertEqual(len(qml('root.payload.local_buildings.geojson.features')),1)
            self.assertTrue(qml('root.buildingCommand("EXPORT")'))
            out=pane.findChild(QObject,'osintFootprintExport').property('text')
            self.assertEqual(json.loads(out)['selection']['fixture-dataset']['version'],'v1')
            qml('root.selectEvent(root.rows("buildings")[0],false)')
            identity=qml('root.selectedEvent.id')
            self.assertEqual(qml('root.selectedEvent.object_id'),'<b>source object</b>')
            self.assertIn('Footprint only','\n'.join(qml('root.eventFacts(root.selectedEvent)')))
            p['dataset']['version']='v2';p['select_for_map']['version']='v2';p['tiles'][0]['features'][0]['geometry']['coordinates'][0][1][0]=18.005
            self.assertTrue(qml('root.importBuildings('+json.dumps(json.dumps(p))+')'))
            self.assertEqual(qml('root.selectedEvent.id'),identity)
            self.assertEqual(qml('root.selectedEvent.dataset_version'),'v2')
            self.assertEqual(qml('root.selectedEvent.geometry_conflict'),False)
            self.assertTrue(qml('root.buildingCommand("SELECT",{dataset_id:"fixture-dataset",version:"v1",at:"2026-12-02T12:00:00Z"})'))
            self.assertEqual(qml('root.selectedEvent.dataset_version'),'v1')
            # A different feed failing must not relabel the retained footprint.
            qml('root.applyRaw(JSON.stringify(Object.assign({},root.payload,{status:"PARTIAL",sources:[{id:"news",status:"ERROR"}]})))')
            self.assertEqual(qml('root.selectedEvent.observation_state'),'INCLUDED')
            self.assertFalse(qml('root.importBuildings('+json.dumps(json.dumps(p).replace('18.005','1e-999'))+')'))
            self.assertIn('NUMERIC',pane.property('buildingNotice'))
            for name in ['osintFootprintInput','osintFootprintExport']:
                expression=QQmlExpression(engine.rootContext(),pane.findChild(QObject,name),'Number(textFormat)')
                value=expression.evaluate();value=value[0] if isinstance(value,tuple) else value
                self.assertFalse(expression.hasError());self.assertEqual(value,0)
            text_items=[o for o in pane.findChildren(QObject) if str(o.property('colorKey') or '').startswith('ui.OsintSurface.')]
            self.assertTrue(text_items)
            self.assertTrue(all(o.property('textFormat')==0 for o in text_items))
        finally:
            pane.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
            host._osint.shutdown()
            engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)

    def test_actual_installed_maplibre_offline_polygon_render_2d_3d_style_reload(self):
        profile=QWebEngineProfile();interceptor=DenyRemote();profile.setUrlRequestInterceptor(interceptor)
        # The deny interceptor exists before the very first page navigation.
        page=QWebEnginePage(profile);view=QWebEngineView();view.setPage(page);view.resize(800,600);view.show()
        def js(code):
            result=[];page.runJavaScript('JSON.stringify(('+code+'))',lambda value:result.append(value))
            self.wait(lambda:result,'JavaScript callback timeout')
            return json.loads(result[0]) if result[0] else None
        loaded=[];page.loadFinished.connect(loaded.append)
        try:
            url=QUrl.fromLocalFile(str(ROOT/'qml/osint-map/index.html'));url.setQuery('offline=1');page.setUrl(url)
            self.wait(lambda:loaded,'Local map document timeout');self.assertTrue(loaded[-1])
            self.wait(lambda:js('Boolean(window.osintMapReady)'),'MapLibre actual WebGL did not initialize')
            host=bridge()
            try:payload=json.loads(host.osintCommand(json.dumps(dict(op='IMPORT',package=package()))))['result']
            finally:host._osint.shutdown();delete(host)
            js('window.setOsintBuildingsData('+json.dumps(payload)+')')
            js('window.restoreOsintView({lng:18.005,lat:59.005,zoom:14,pitch:0,bearing:0,projection:"mercator",buildingsEnabled:true,terrainEnabled:false})')
            identity=payload['objects'][0]['id']
            self.wait(lambda:identity in js('window.getOsintLayerStatus().local_buildings.visible_feature_ids'),'Actual polygon was not rendered in 2D')
            self.assertTrue(js('window.getOsintLayerStatus().local_buildings.renderable'))
            js('window.showOsintPopup('+json.dumps(payload['objects'][0])+')')
            js('window.setOsintProjection("globe")')
            self.wait(lambda:identity in js('window.getOsintLayerStatus().local_buildings.visible_feature_ids'),'Actual polygon was not rendered in globe mode')
            before=js('window.getOsintLayerStatus().style_generation')
            js('window.setOsintBackground("local")')
            self.wait(lambda:js('window.osintMapReady && window.getOsintLayerStatus().style_generation')>before and identity in js('window.getOsintLayerStatus().local_buildings.visible_feature_ids'),'Actual polygon did not survive style replacement')
            self.assertEqual(js('window.getOsintPick().id'),identity)
            self.assertTrue(js('window.getOsintView().buildingsEnabled'))
            self.assertEqual(js('window.getOsintLayerStatus().basemap_buildings.status'),'LAYER_MISSING')
            self.assertEqual(interceptor.denied,[],'Offline normal mode attempted external resources')
        finally:
            page.setUrl(QUrl('about:blank'));self.app.processEvents();view.hide();delete(view);delete(page);delete(profile);self.app.processEvents()


if __name__=='__main__':unittest.main()
