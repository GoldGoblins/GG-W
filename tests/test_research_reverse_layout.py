"""Actual ordinary RESEARCH/REVERSE layout and real existing finding writer."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from PySide6.QtCore import QObject,QPoint,QPointF,QRectF,QUrl,Qt,Slot,QCoreApplication,QEvent
from PySide6.QtGui import QFont,QFontDatabase
from PySide6.QtQml import QQmlEngine,QQmlComponent
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtWebEngineQuick import QtWebEngineQuick
from PySide6.QtWidgets import QApplication
from backend import research_desk as desk,research_lab as lab
from backend.test_artifact_budget import ArtifactBudget
from tests.test_research_binary import pe
PROJECT=Path(__file__).resolve().parents[1]
MEASUREMENTS=[]


def native_state():
    if os.name!='nt':return None
    import ctypes
    user32=ctypes.windll.user32;user32.GetForegroundWindow.restype=ctypes.c_void_p
    own=[]
    callback=ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_ssize_t)
    def visit(hwnd,_):
        pid=ctypes.c_ulong();user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd),ctypes.byref(pid))
        if pid.value==os.getpid() and user32.IsWindowVisible(ctypes.c_void_p(hwnd)):own.append(int(hwnd))
        return True
    user32.EnumWindows(callback(visit),0)
    return int(user32.GetForegroundWindow() or 0),set(own)


def items(parent):
    yield parent
    for child in parent.childItems():yield from items(child)


def named(parent,name):return next((i for i in items(parent) if i.objectName()==name),None)


def rect(item):
    p=item.mapToScene(QPointF(0,0));return QRectF(p.x(),p.y(),item.width(),item.height())


def viewport(item,window):
    result=QRectF(0,0,window.width(),window.height());ancestor=item.parentItem()
    while ancestor is not None:
        if ancestor.clip():result=result.intersected(rect(ancestor))
        ancestor=ancestor.parentItem()
    return result


def visible(item,window):return item.isVisible() and viewport(item,window).contains(rect(item))


class Bridge(QObject):
    def __init__(self):super().__init__();self.calls=[];self.saved=[]
    @Slot(str,result=str)
    def researchCommand(self,raw):
        value=json.loads(raw);self.calls.append(value);op=value['op'];payload=value.get('payload',{})
        if op=='snapshot':result=desk.snapshot()
        elif op=='lab_tools':result=dict(status='READY',engines=[dict(name='Native report',state='READY',detail='Read-only own artifact inspection.'),dict(name='External report',state='UNAVAILABLE',detail='No tool installation or target execution.')],references=[])
        elif op=='lab_save':result=lab.save_finding(**payload);self.saved.append(result)
        elif op=='lab_saved_report':result=lab.load_finding(payload['evidence_id'])
        elif op in {'game_tools','qip_tools'}:result=dict(status='READY',tools=[],workflows=[],engines=[])
        else:result=dict(status='ERROR',reason='OWN_FIXTURE_NO_JOBS_OR_EXTERNAL_EFFECTS')
        return json.dumps(result,ensure_ascii=False)


class ReverseLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QtWebEngineQuick.initialize();cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False)
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/consola.ttf');QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
        cls.app.setFont(QFont('Consolas'));QFont.insertSubstitution('monospace','Consolas')
    def setUp(self):
        self.native_before=native_state()
        self.outer=TemporaryDirectory(prefix='gg-reverse-layout-');self.budget=ArtifactBudget(Path(self.outer.name));self.budget.__enter__();self.root=self.budget.path
        self.patch=patch.object(desk,'ROOT',self.root/'desk');self.patch.start();self.objects=[]
        self.target=self.root/'own-pe.dll';self.target.write_bytes(pe());digest=hashlib.sha256(pe()).hexdigest()
        (self.root/'FILE-CATALOG.json').write_text(json.dumps(dict(schema='gg.ai-desktop.file-catalog.v1',source_root='.',application='Owned layout fixture',files=[dict(path='own-pe.dll',kind='file',sha256=digest)])),encoding='utf-8')
        self.report=lab.inspect_file(str(self.target));self.assertEqual(self.report['binary']['package']['state'],'MATCHED');self.report_before=json.dumps(self.report,sort_keys=True)
    def tearDown(self):
        try:
            for value in self.objects:
                if isinstance(value,QQuickWindow):value.close()
                value.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents();self.patch.stop();self.budget.check_budget()
            if self.native_before is not None:
                after=native_state()
                self.assertEqual(after[1],self.native_before[1],'Own offscreen case created visible native top windows')
                self.assertFalse(after[0]!=self.native_before[0] and after[0] in after[1],'Own offscreen case became foreground')
        finally:
            try:self.budget.__exit__(*sys.exc_info())
            finally:self.outer.cleanup()
    def wait(self,predicate,message='Owned Qt layout timeout'):
        end=time.monotonic()+8
        while time.monotonic()<end:
            self.app.processEvents()
            if predicate():return
            QTest.qWait(8)
        self.fail(message)
    def scene(self,width=939,height=568):
        bridge=Bridge();engine=QQmlEngine();warnings=[];engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
        window=QQuickWindow();window.resize(width,height);window.show();component=QQmlComponent(engine)
        component.loadUrl(QUrl.fromLocalFile(str(PROJECT/'qml/components/ResearchSurface.qml')))
        self.wait(lambda:component.status()!=QQmlComponent.Loading);self.assertEqual(component.status(),QQmlComponent.Ready,[e.toString() for e in component.errors()])
        pane=component.createWithInitialProperties(dict(surfaceHost=bridge,width=width,height=height));self.assertIsNotNone(pane)
        pane.setParent(window);pane.setParentItem(window.contentItem());pane.setProperty('page','REVERSE');self.app.processEvents()
        reverse=named(pane,'workspaceReversePane');self.assertIsNotNone(reverse);reverse.setProperty('reportJson',json.dumps(self.report));reverse.setProperty('targetPath',str(self.target));self.app.processEvents();QTest.qWait(30)
        self.objects.extend([pane,component,window,engine,bridge]);return pane,reverse,window,bridge,warnings
    def measurement(self,reverse,window):
        values={}
        for name in ['reverseObservationsScrollView','reverseFindingScrollView','reverseSaveFinding']:
            item=named(reverse,name)
            if item is not None:
                values[name]=dict(width=item.width(),height=item.height(),y=rect(item).y(),visible=visible(item,window),contentHeight=item.property('contentHeight'))
        return values
    def move_scroll(self,scroll,fraction=1):
        flick=scroll.property('contentItem');self.assertIsNotNone(flick)
        maximum=max(0,float(flick.property('contentHeight'))-flick.height())
        flick.setProperty('contentY',maximum*fraction);self.app.processEvents();QTest.qWait(20)
        return flick
    def baseline_probe(self):
        pane,reverse,window,bridge,warnings=self.scene()
        button=next(i for i in items(reverse) if i.property('text')=='SAVE FINDING + LESSON')
        facts=next(i for i in items(reverse) if isinstance(i.property('text'),str) and 'Build package: MATCHED' in i.property('text'))
        ancestor=facts.parentItem();scroll=None
        while ancestor is not None:
            if ancestor.property('availableWidth') is not None and ancestor.property('contentHeight') is not None:scroll=ancestor;break
            ancestor=ancestor.parentItem()
        self.assertIsNotNone(scroll)
        geometry=dict(scope='original actual939x568 clipping reproduction',button_rect=[rect(button).x(),rect(button).y(),button.width(),button.height()],
            button_clip=[viewport(button,window).x(),viewport(button,window).y(),viewport(button,window).width(),viewport(button,window).height()],
            button_fully_visible=visible(button,window),observations_view_height=scroll.height(),observations_content_height=scroll.property('contentHeight'),
            facts_height=facts.height(),facts_parent_height=facts.parentItem().height())
        MEASUREMENTS.append(geometry);self.assertFalse(visible(button,window),geometry);self.assertFalse(warnings,warnings)

    def click_item(self,item,window):
        self.assertTrue(visible(item,window),('Click target is clipped',item.objectName(),rect(item),viewport(item,window)))
        point=rect(item).center()
        QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
        self.app.processEvents();QTest.qWait(30)

    def bar_geometry(self,reverse,window,prefix):
        scroll=named(reverse,prefix+'ScrollView');bar=named(reverse,prefix+'ScrollBar')
        self.assertIsNotNone(scroll);self.assertIsNotNone(bar)
        self.assertEqual(bar.parentItem(),scroll,'Attached custom bar must retain the Basic style control parent')
        overflow=float(scroll.property('contentHeight'))>float(scroll.property('availableHeight'))
        if overflow:self.assertTrue(visible(bar,window),('Scrollbar is clipped',rect(bar),viewport(bar,window)))
        expected=rect(scroll).right()
        self.assertAlmostEqual(rect(bar).right(),expected,delta=0.1,msg='Scrollbar right edge mismatch')
        self.assertAlmostEqual(rect(bar).top(),rect(scroll).top()+float(scroll.property('topPadding')),delta=.1)
        self.assertAlmostEqual(bar.height(),float(scroll.property('availableHeight')),delta=.1)
        self.assertAlmostEqual(bar.width(),6,delta=.1)
        if overflow:self.assertTrue(bar.property('contentItem').isVisible())
        return scroll,bar

    def track_to_bottom(self,reverse,window,prefix='reverseFinding'):
        scroll,bar=self.bar_geometry(reverse,window,prefix)
        flick=scroll.property('contentItem')
        before=float(flick.property('contentY'))
        point=bar.mapToScene(QPointF(bar.width()/2,bar.height()-2))
        observations=[]
        for _ in range(20):
            if bool(flick.property('atYEnd')):break
            QTest.mousePress(window,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
            observations.append(dict(pressed=bar.property('pressed'),position=bar.property('position'),interactive=bar.property('interactive'),focus=bar.hasActiveFocus()))
            QTest.mouseRelease(window,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
            self.app.processEvents();QTest.qWait(20)
        self.assertTrue(flick.property('atYEnd'),('Track clicks did not reach end',before,flick.property('contentY'),rect(bar),observations))
        self.assertGreater(float(flick.property('contentY')),before)
        return scroll,bar

    def test_ordinary_save_button_visible_mouse_click_persists_exact_report(self):
        pane,reverse,window,bridge,warnings=self.scene()
        title=named(reverse,'reverseFindingTitle');finding=named(reverse,'reverseFindingText');lesson=named(reverse,'reverseLessonText')
        title.setProperty('text','Owned PE observation');finding.setProperty('text','The selected own snapshot is PE x86-64.');lesson.setProperty('text','Read the original\nVerify any behavior independently')
        button=named(reverse,'reverseSaveFinding')
        self.assertFalse(visible(button,window),'Fixture must begin with the actual reported clipped Save')
        before=self.measurement(reverse,window)
        self.track_to_bottom(reverse,window)
        self.assertTrue(visible(button,window),self.measurement(reverse,window))
        scrolled=self.measurement(reverse,window)
        self.click_item(button,window)
        self.assertEqual(len(bridge.saved),1);self.assertEqual(bridge.saved[0]['status'],'FINDING_SAVED');self.assertEqual(pane.property('page'),'EVIDENCE')
        saved=desk.snapshot();self.assertEqual(len(saved['evidence']),1);self.assertEqual(saved['methods'][0]['status'],'PROPOSED')
        reopened=lab.load_finding(bridge.saved[0]['evidence_id']);self.assertEqual(reopened['report']['artifact_sha256'],self.report['artifact_sha256']);self.assertEqual(reopened['report']['binary'],self.report['binary'])
        self.assertEqual(self.target.read_bytes(),pe());self.assertEqual(json.dumps(self.report,sort_keys=True),self.report_before);self.assertFalse(warnings,warnings)
        MEASUREMENTS.append(dict(scope='ordinary939x568 real track clicks + Save click + retained report reopen',before=before,after_scroll_before_click=scrolled,after_save_page=pane.property('page')))

    def test_source_package_coverage_and_original_info_are_reachable_in_ordinary_body(self):
        pane,reverse,window,bridge,warnings=self.scene();scroll=named(reverse,'reverseObservationsScrollView');self.assertIsNotNone(scroll)
        bar=named(reverse,'reverseObservationsScrollBar');self.assertIsNotNone(bar);self.assertTrue(bar.isVisible());self.assertLess(bar.property('size'),1)
        facts=named(reverse,'reverseSourceFacts');info=named(reverse,'reverseSourceInfo');toggle=named(reverse,'reverseCoverageToggle');notice=named(reverse,'reverseNotice')
        self.assertIn('Build package: MATCHED',facts.property('text'));self.assertIn(self.target.name,info.property('text'));self.assertTrue(visible(notice,window))
        flick=scroll.property('contentItem');point=facts.mapToItem(flick.property('contentItem'),QPointF(0,facts.height()))
        flick.setProperty('contentY',max(0,point.y()-scroll.height()+12));self.app.processEvents()
        bottom=facts.mapToScene(QPointF(facts.width()/2,facts.height()-3));self.assertTrue(viewport(facts,window).contains(bottom))
        target=toggle.mapToItem(flick.property('contentItem'),QPointF(0,0));flick.setProperty('contentY',target.y());self.app.processEvents();self.assertTrue(visible(toggle,window))
        p=toggle.mapToScene(QPointF(toggle.width()/2,toggle.height()/2));QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,QPoint(round(p.x()),round(p.y())));self.app.processEvents()
        coverage=named(reverse,'reverseCoverageText');self.assertTrue(coverage.isVisible());self.assertTrue(coverage.property('text'));self.assertTrue(reverse.property('showLimits'))
        self.move_scroll(scroll,0);self.assertTrue(viewport(info,window).contains(info.mapToScene(QPointF(4,4))));self.assertEqual(len(bridge.saved),0);self.assertFalse(warnings,warnings)
        MEASUREMENTS.append(dict(scope='ordinary source/package/coverage scroll',geometry=self.measurement(reverse,window)))
    def test_existing_keyboard_controls_and_narrow600_remain_accessible(self):
        pane,reverse,window,bridge,warnings=self.scene(600,568);self.app.processEvents()
        # ResearchSurface keeps its pre-existing760px canvas. Its existing
        # horizontal scrollbar exposes the right-hand panel at narrow width.
        outer=named(pane,'researchViewport');outer.setProperty('contentX',max(0,float(outer.property('contentWidth'))-outer.width()));self.app.processEvents()
        title=named(reverse,'reverseFindingTitle');finding=named(reverse,'reverseFindingText');title.setProperty('text','Keyboard finding');finding.setProperty('text','Own exact report.')
        scroll=named(reverse,'reverseFindingScrollView');bar=named(reverse,'reverseFindingScrollBar');button=named(reverse,'reverseSaveFinding');self.assertIsNotNone(bar)
        self.move_scroll(scroll,0);scroll.forceActiveFocus()
        for _ in range(8):QTest.keyClick(window,Qt.Key_PageDown)
        self.app.processEvents()
        # Qt ScrollView key handling is the ordinary keyboard scroll path.
        self.assertGreater(float(scroll.property('contentItem').property('contentY')),0)
        self.assertTrue(visible(button,window),self.measurement(reverse,window));button.forceActiveFocus();QTest.keyClick(window,Qt.Key_Space);self.app.processEvents()
        # A saved result is the actual scoped key handler's effect; the parent
        # intentionally switches to EVIDENCE after this click/key.
        self.assertEqual(len(bridge.saved),1);self.assertEqual(bridge.saved[0]['status'],'FINDING_SAVED');self.assertFalse(warnings,warnings)
        MEASUREMENTS.append(dict(scope='600px existing horizontal + keyboard scroll/activation',save_visible_before_activation=True,after_save_page=pane.property('page')))



    def test_real_scrollbar_thumb_drag_reaches_save(self):
        pane,reverse,window,bridge,warnings=self.scene()
        scroll,bar=self.bar_geometry(reverse,window,'reverseFinding')
        flick=scroll.property('contentItem')
        button=named(reverse,'reverseSaveFinding')
        self.assertFalse(visible(button,window))
        thumb=bar.property('contentItem');start=rect(thumb).center()
        end=bar.mapToScene(QPointF(bar.width()/2,bar.height()-2))
        QTest.mousePress(window,Qt.LeftButton,Qt.NoModifier,QPoint(round(start.x()),round(start.y())))
        for step in range(1,11):
            point=start+(end-start)*(step/10)
            QTest.mouseMove(window,QPoint(round(point.x()),round(point.y())),15)
        QTest.mouseRelease(window,Qt.LeftButton,Qt.NoModifier,QPoint(round(end.x()),round(end.y())))
        self.app.processEvents();QTest.qWait(30)
        self.assertGreater(float(flick.property('contentY')),0)
        self.assertTrue(visible(button,window),self.measurement(reverse,window))
        self.assertFalse(warnings,warnings)
        MEASUREMENTS.append(dict(scope='939x568 physical scrollbar thumb drag',contentY=float(flick.property('contentY')),bar=[rect(bar).x(),rect(bar).y(),bar.width(),bar.height()]))

    def test_scrollbar_click_focus_then_real_home_page_and_end_keys(self):
        pane,reverse,window,bridge,warnings=self.scene()
        scroll,bar=self.track_to_bottom(reverse,window)
        flick=scroll.property('contentItem')
        QTest.keyClick(window,Qt.Key_Home);self.app.processEvents()
        self.assertAlmostEqual(float(flick.property('contentY')),0,delta=.5,msg='Click on scrollbar must make keyboard scrolling reachable')
        QTest.keyClick(window,Qt.Key_PageDown);self.app.processEvents()
        self.assertGreater(float(flick.property('contentY')),0)
        QTest.keyClick(window,Qt.Key_End);self.app.processEvents()
        self.assertTrue(visible(named(reverse,'reverseSaveFinding'),window))
        self.assertFalse(warnings,warnings)
        MEASUREMENTS.append(dict(scope='939x568 physical click established focus; Home/PageDown/End',save_visible=True))

    def test_both_scrollbars_stay_on_viewport_right_edge_after_resize(self):
        pane,reverse,window,bridge,warnings=self.scene()
        for width,height in ((939,568),(1100,780),(939,650)):
            window.resize(width,height);pane.setWidth(width);pane.setHeight(height);self.app.processEvents();QTest.qWait(30)
            for prefix in ('reverseObservations','reverseFinding'):
                scroll,bar=self.bar_geometry(reverse,window,prefix)
                MEASUREMENTS.append(dict(scope='existing bar right edge after resize',window=[width,height],name=prefix,
                    scroll=[rect(scroll).x(),rect(scroll).y(),scroll.width(),scroll.height()],bar=[rect(bar).x(),rect(bar).y(),bar.width(),bar.height()]))
        self.assertFalse(warnings,warnings)

if __name__=='__main__':unittest.main(verbosity=2)
