"""Actual Knowledge OpenFiles picker in an owned offscreen/background scene."""
from __future__ import annotations
import contextlib
import ctypes
import gc
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(os.environ.get('GG_PICKER_DEPENDENCIES', Path(__file__).resolve().parents[1]))
SOURCE = Path(os.environ.get('DIALOG_SOURCE_ROOT', ROOT))
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
from PySide6.QtCore import QObject, QUrl, QMetaObject, QTimer, QPointF, QPoint, Qt, QCoreApplication, QEvent, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlApplicationEngine, QQmlComponent, QQmlExpression, qmlContext
from PySide6.QtTest import QTest
from shiboken6 import delete, isValid
from backend import application_paths
from backend.test_artifact_budget import ArtifactBudget
from tests.test_desktop_dialog_operator import Host as DeskHost
from backend import desktop_operator as operator


class Host(DeskHost):
    @Slot(str,str,result=str)
    def knowledgeSnapshot(self,query,kind):
        return json.dumps({'nodes':[],'edges':[],'sources':[],'hits':[],'counts':{},'objects':[],'scenes':[]})
    @Slot(str,result=str)
    def knowledgeDetail(self,source):return '{}'
    @Slot(str,result=bool)
    def knowledgeImport(self,paths):
        self.imports.append(json.loads(paths));return True
    @Slot(str,result=bool)
    def knowledgeReaderAction(self,raw):
        self.zip_requests.append(json.loads(raw));return True


TITLE = 'Välj kunskapsmaterial eller föremålsbilder'
WINDOW = '''import QtQuick
import QtQuick.Controls
ApplicationWindow {
 id:win;width:1100;height:850;visible:true;title:"Owned picker fixture"
 flags:Qt.Window | Qt.WindowDoesNotAcceptFocus
 property real deskX:41;property real deskY:42;property string deskShape:"pointer";property bool deskFromChrome:false
 TextField {objectName:"outsideKnowledgeInput";x:5;y:5;width:160}
 Item {objectName:"deskAgentCursor";width:10;height:10;z:10001;x:win.deskX;y:win.deskY}
}'''


class KnowledgeMaterialDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foreground = None
        if os.name == 'nt':
            cls.user32 = ctypes.WinDLL('user32');cls.user32.GetForegroundWindow.restype=ctypes.c_void_p
            cls.foreground=cls.user32.GetForegroundWindow()
            cls.user32.GetWindowThreadProcessId.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_ulong)]
            cls.user32.GetWindowThreadProcessId.restype=ctypes.c_ulong
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        cls.app.setApplicationDisplayName('GG AI Desktop')

    def setUp(self):
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        outer=self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-knowledge-picker026-'))
        self.budget=self.stack.enter_context(ArtifactBudget(Path(outer)))
        self.path=self.budget.path;self.warnings=[]
        self.engine=QQmlApplicationEngine();self.engine.warnings.connect(lambda rows:self.warnings.extend(r.toString() for r in rows))
        self.components=[];self.extra=[]
        self.main=self.window(WINDOW,'file:///owned-knowledge-picker-shell.qml')
        self.host=Host();h=self.host;h.imports=[];h.zip_requests=[]
        h._qml_root=self.main;h._external_embed=None;h._desk_job=None;h._desk_dispatching=False;h._desk_observation_seq=0
        h._desk_timer=QTimer(h);h._gpt_tui_busy=lambda:False;h._tui_hole=lambda:None
        h.walletCaptureToken=lambda:0;h.walletCaptureAllowed=lambda token:token==0
        h._desk_payment_target=lambda command,previous=None:None
        app=self.path/'app';components=app/'qml/components';components.mkdir(parents=True)
        dependencies=QUrl.fromLocalFile(str(ROOT/'qml/components')).toString()
        source=(SOURCE/'qml/components/KnowledgeSurface.qml').read_text(encoding='utf-8')
        source=source.replace('import "." as RuntimeTheme','import "'+dependencies+'" as RuntimeTheme',1)
        source=source.replace('import QtQuick\n','import QtQuick\nimport "'+dependencies+'"\n',1)
        source=source.replace('import "KnowledgeTimeline.js" as Timeline','import "'+QUrl.fromLocalFile(str(ROOT/'qml/components/KnowledgeTimeline.js')).toString()+'" as Timeline',1)
        # Keep the copied picker local even with the canonical dependency import.
        source=source.replace('import QtQuick\n','import QtQuick\nimport "." as OwnedPicker\n',1)
        source=source.replace('    KnowledgeMaterialPicker {','    OwnedPicker.KnowledgeMaterialPicker {',1)
        self.source_text=source
        (components/'KnowledgeSurface.qml').write_text(source,encoding='utf-8')
        picker_source=(SOURCE/'qml/components/KnowledgeMaterialPicker.qml').read_text(encoding='utf-8')
        self.picker_source=picker_source.replace('import "." as RuntimeTheme','import "'+dependencies+'" as RuntimeTheme',1)
        (components/'KnowledgeMaterialPicker.qml').write_text(self.picker_source,encoding='utf-8')
        assets=app/'qml/assets';assets.mkdir(parents=True)
        (assets/'knowledge-cell.png').write_bytes((ROOT/'qml/assets/knowledge-cell.png').read_bytes())
        self.stack.enter_context(patch.object(application_paths,'PROJECT_ROOT',app))
        self.root=self.create('import QtQuick\nimport "'+QUrl.fromLocalFile(str(components)).toString()+'" as GG\nGG.KnowledgeSurface {}',QUrl.fromLocalFile(str(app/'shell.qml')))
        self.root.setParent(self.main);self.root.setParentItem(self.main.contentItem())
        self.root.setWidth(1100);self.root.setHeight(780);self.root.setY(60);self.root.setProperty('surfaceHost',h)
        self.owner=self.root.findChild(QObject,'knowledgeMaterialDialog');self.assertIsNotNone(self.owner)
        self.files=[]
        self.selection_dir=self.path/'files';self.selection_dir.mkdir()
        for name in ('one.txt','two.md'):
            file=self.selection_dir/name;file.write_text('Owned selection fixture.',encoding='utf-8');self.files.append(file)
        self.owner.setProperty('currentFolder',QUrl.fromLocalFile(str(self.selection_dir)))
        self.foreign=self.window('import QtQuick.Window\nWindow {width:200;height:100;visible:true;title:"Other owned client"}', 'file:///other-owned-client.qml')
        self.addCleanup(self.close_scene)
        QTest.qWait(40)

    def create(self,source,url):
        component=QQmlComponent(self.engine);self.components.append(component)
        component.setData(source.encode('utf-8'),url if isinstance(url,QUrl) else QUrl(url))
        deadline=time.monotonic()+5
        while component.status()==QQmlComponent.Loading and time.monotonic()<deadline:QTest.qWait(5)
        self.assertFalse(component.isError(),[e.toString() for e in component.errors()])
        value=component.create();self.assertIsNotNone(value);return value

    def window(self,source,url):
        self.engine.loadData(source.encode('utf-8'),QUrl(url))
        self.assertTrue(self.engine.rootObjects(),self.warnings)
        return self.engine.rootObjects()[-1]

    def expression(self,obj,text):
        value=QQmlExpression(qmlContext(self.owner),obj,text)
        result=value.evaluate();result=result[0] if isinstance(result,tuple) else result
        self.assertFalse(value.hasError(),value.error().toString());return result

    def wait(self,predicate):
        deadline=time.monotonic()+5
        while not predicate() and time.monotonic()<deadline:QTest.qWait(5)
        self.assertTrue(predicate())

    def open(self):
        QMetaObject.invokeMethod(self.owner,'open');self.wait(lambda:self.owner.property('visible'));QTest.qWait(45)
        return operator.validate_command(dict(schema=operator.SCHEMA_DIALOG_NAVIGATION_COMMAND,
            command_id='deskop-knowledge-picker-owned',action='KEY',text='Ctrl+L',window_title=TITLE))

    def bound(self):
        command=self.open()
        try:self.host._desk_bind_dialog(command)
        except RuntimeError as error:
            self.fail(str(error)+':'+str({'root_context':qmlContext(self.root).baseUrl().fileName(),
                'owner_context':qmlContext(self.owner).baseUrl().fileName(),
                'field_context':qmlContext(self.owner.property('locationField')).baseUrl().fileName(),
                'owner_parent':self.owner.parent() is self.root,
                'visual_parent':self.owner.property('parent') is self.main.contentItem(),
                'root_class':self.host._desk_class_name(self.root),'owner_class':self.host._desk_class_name(self.owner)}))
        scope=self.host._desk_popup_bound_scope()
        self.assertIs(scope['owner'],self.owner);self.assertIs(scope['controller'],self.root)
        return scope

    def enter(self,text):
        self.host._desk_send_key('Ctrl+L');self.host._desk_send_key('Ctrl+A');self.host._desk_send_key('Backspace')
        for character in text:self.host._desk_send_char(character)
        self.host._desk_send_key('Enter')

    def close_scene(self):
        h=self.host;h._desk_timer.stop()
        if getattr(h,'_desk_window_title',''):h._desk_release_dialog()
        if isValid(self.owner):QMetaObject.invokeMethod(self.owner,'close')
        for obj in self.extra:
            if isValid(obj):obj.deleteLater()
        if isValid(self.root):self.root.deleteLater()
        self.assertTrue(isValid(self.main),'Owned application window was unexpectedly retired')
        self.main.close();self.foreign.close()
        self.engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);QTest.qWait(20)
        self.budget.check_budget()
        if self.foreground is not None:
            # The user may switch between other apps while this offscreen suite
            # runs. Reject focus owned by this fixture process; do not require
            # their unrelated foreground handle to remain frozen for a minute.
            current=self.user32.GetForegroundWindow()
            self.assertTrue(current,'Foreground identity unavailable')
            owner=ctypes.c_ulong();thread=self.user32.GetWindowThreadProcessId(current,ctypes.byref(owner))
            self.assertTrue(thread,'Foreground owner lookup unavailable')
            self.assertGreater(owner.value,0,'Foreground process identity unavailable')
            self.assertNotEqual(owner.value,os.getpid(),'Owned test window stole foreground')
        self.assertFalse(getattr(h,'_desk_dialog_lifetimes',{}))
        self.assertFalse(getattr(h,'_desk_local_scene_cache',{}))
        h.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertEqual(self.warnings,[])

    def test_ctrl_l_type_accept_is_background_nonmodal_and_real_openfiles(self):
        windows=tuple(self.app.topLevelWindows());focus=self.app.focusWindow()
        scope=self.bound()
        self.assertFalse(self.main.isActive())
        self.assertIsNone(self.app.modalWindow())
        self.assertEqual(self.owner.property('maxFiles'),32)
        self.host._desk_send_key('Ctrl+L')
        _,location,_,_=self.host._desk_folder_parts(self.main)
        self.assertEqual(Path(location.property('text')),self.selection_dir)
        self.enter(str(self.files[0]))
        self.wait(lambda:not self.owner.property('visible'))
        self.host._desk_release_dialog()
        self.assertEqual([[Path(QUrl(url).toLocalFile()) for url in row] for row in self.host.imports],[[self.files[0]]])
        self.assertEqual(tuple(self.app.topLevelWindows()),windows);self.assertIs(self.app.focusWindow(),focus)
        self.assertEqual(self.main.findChild(QObject,'outsideKnowledgeInput').property('text'),'')
        # Select the actual two file rows using the dialog's own Ctrl+A path;
        # selectedFiles is read-only and must come from the real OpenFiles UI.
        self.root.setProperty('importBusy',False)
        self.bound();pending=[self.host._desk_popup_bound_scope()['popup']];rows=[]
        while pending:
            item=pending.pop()
            if item.isVisible() and item.property('fileName')=='one.txt':rows.append(item)
            pending.extend(item.childItems())
        self.assertTrue(rows,'Actual file row not found')
        row=rows[0];point=row.mapToItem(self.main.contentItem(),QPointF(row.width()/2,row.height()/2))
        self.host._desk_send_click(round(point.x()),round(point.y()),'left')
        pending=[self.host._desk_popup_bound_scope()['popup']];second=[]
        while pending:
            item=pending.pop()
            if item.isVisible() and item.property('fileName')=='two.md':second.append(item)
            pending.extend(item.childItems())
        self.assertTrue(second);row=second[0]
        point=row.mapToItem(self.main.contentItem(),QPointF(row.width()/2,row.height()/2))
        self.assertTrue(self.host._desk_dialog_point_allowed(round(point.x()),round(point.y())))
        # QTest delivers this Ctrl-click solely to the owned Qt client. It
        # exercises OpenFiles multi-selection; no Windows/global mouse is used.
        QTest.mouseClick(self.main,Qt.LeftButton,Qt.ControlModifier,QPoint(round(point.x()),round(point.y())))
        QMetaObject.invokeMethod(self.owner,'accept');self.wait(lambda:not self.owner.property('visible'))
        self.host._desk_release_dialog()
        self.wait(lambda:len(self.host.imports)==2)
        self.assertEqual([Path(QUrl(url).toLocalFile()) for url in self.host.imports[-1]],self.files)

    def test_cancel_and_context_menu_stay_in_same_scene(self):
        windows=tuple(self.app.topLevelWindows());focus=self.app.focusWindow();self.bound()
        self.host._desk_send_key('Ctrl+L')
        bar,field,_,_=self.host._desk_folder_parts(self.main)
        point=field.mapToItem(self.main.contentItem(),QPointF(field.width()/2,field.height()/2))
        self.host._desk_send_click(round(point.x()),round(point.y()),'right')
        value=QQmlExpression(qmlContext(self.owner),field,'PickerControls.ContextMenu.menu')
        menu=value.evaluate();menu=menu[0] if isinstance(menu,tuple) else menu
        self.assertFalse(value.hasError());self.assertIsNotNone(menu)
        self.assertEqual(self.expression(menu,'Number(popupType)'),0);QMetaObject.invokeMethod(menu,'close');QTest.qWait(20)
        pending=[self.host._desk_popup_bound_scope()['popup']];buttons=[]
        while pending:
            item=pending.pop()
            if item.isVisible() and self.host._desk_inherits(item,'QQuickAbstractButton'):
                if self.expression(item,'PickerControls.DialogButtonBox.buttonRole === PickerControls.DialogButtonBox.RejectRole'):buttons.append(item)
            pending.extend(item.childItems())
        self.assertEqual(len(buttons),1);button=buttons[0]
        point=button.mapToItem(self.main.contentItem(),QPointF(button.width()/2,button.height()/2))
        self.host._desk_send_click(round(point.x()),round(point.y()),'left');self.wait(lambda:not self.owner.property('visible'))
        self.host._desk_release_dialog()
        self.assertEqual(self.host.imports,[]);self.assertEqual(tuple(self.app.topLevelWindows()),windows)
        self.assertIs(self.app.focusWindow(),focus)

    def test_private_owner_and_private_input_are_rejected(self):
        self.open();self.owner.setProperty('privateSensitive',True)
        with self.assertRaises(RuntimeError):self.host._desk_dialog_window(TITLE)
        self.owner.setProperty('privateSensitive',False)
        command=operator.validate_command(dict(schema=operator.SCHEMA_DIALOG_NAVIGATION_COMMAND,command_id='deskop-private-owned',action='KEY',text='Ctrl+L',window_title=TITLE))
        self.host._desk_bind_dialog(command);self.host._desk_send_key('Ctrl+L')
        _,field,_,_=self.host._desk_folder_parts(self.main)
        old=field.property('text');field.setProperty('privateSensitive',True)
        with self.assertRaises(RuntimeError):self.host._desk_send_key('Ctrl+A')
        self.assertEqual(field.property('text'),old);field.setProperty('privateSensitive',False)

    def test_wrong_host_foreign_view_and_wrong_mode_are_rejected(self):
        alien=QObject();self.extra.append(alien);self.root.setProperty('surfaceHost',alien)
        self.open()
        with self.assertRaises(RuntimeError):self.host._desk_dialog_window(TITLE)
        QMetaObject.invokeMethod(self.owner,'close');self.root.setProperty('surfaceHost',self.host)
        self.owner.setProperty('parentWindow',self.foreign);self.open()
        with self.assertRaises(RuntimeError):self.host._desk_dialog_window(TITLE)
        QMetaObject.invokeMethod(self.owner,'close');self.owner.setProperty('parentWindow',self.main)
        self.expression(self.owner,'modal = true');self.open()
        with self.assertRaises(RuntimeError):self.host._desk_dialog_window(TITLE)

    def test_forged_owner_name_and_component_url_are_rejected(self):
        self.root.setVisible(False)
        source='''import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Window
Item {id:forged;objectName:"workspaceKnowledgePane";property var surfaceHost:null
 FileDialog {objectName:"knowledgeMaterialDialog";title:"Välj kunskapsmaterial eller föremålsbilder"
  options:FileDialog.DontUseNativeDialog;popupType:Popup.Item;modality:Qt.NonModal;parentWindow:forged.Window.window;fileMode:FileDialog.OpenFiles}
}'''
        fake=self.create(source,'file:///unowned-knowledge-picker.qml');self.extra.append(fake)
        fake.setParentItem(self.main.contentItem());fake.setProperty('surfaceHost',self.host)
        dummy=fake.findChild(QObject,'knowledgeMaterialDialog');QMetaObject.invokeMethod(dummy,'open');QTest.qWait(40)
        with self.assertRaises(RuntimeError):self.host._desk_dialog_window(TITLE)
        QMetaObject.invokeMethod(dummy,'close');fake.setVisible(False)
        # Even the real KnowledgeSurface class/name outside the exact approved
        # component URL cannot claim this current root's dialog authorization.
        foreign_directory=self.path/'foreign-components';foreign_directory.mkdir()
        foreign_assets=self.path/'assets';foreign_assets.mkdir()
        (foreign_assets/'knowledge-cell.png').write_bytes((ROOT/'qml/assets/knowledge-cell.png').read_bytes())
        (foreign_directory/'KnowledgeSurface.qml').write_text(self.source_text,encoding='utf-8')
        (foreign_directory/'KnowledgeMaterialPicker.qml').write_text(self.picker_source,encoding='utf-8')
        foreign_root=self.create('import QtQuick\nimport "'+QUrl.fromLocalFile(str(foreign_directory)).toString()+'" as GG\nGG.KnowledgeSurface {}','file:///foreign-component-shell.qml')
        self.extra.append(foreign_root);foreign_root.setParentItem(self.main.contentItem());foreign_root.setWidth(1000);foreign_root.setHeight(700);foreign_root.setProperty('surfaceHost',self.host)
        foreign_owner=foreign_root.findChild(QObject,'knowledgeMaterialDialog')
        self.assertIsNotNone(foreign_owner)
        QMetaObject.invokeMethod(foreign_owner,'open');QTest.qWait(40)
        with self.assertRaises(RuntimeError):self.host._desk_dialog_window(TITLE)
        QMetaObject.invokeMethod(foreign_owner,'close')

    def test_lifetime_collection_reopen_and_retirement_never_adopt_another_owner(self):
        self.bound();gc.collect();self.host._desk_send_key('Ctrl+L');self.host._desk_release_dialog()
        self.assertTrue(self.owner.property('visible'))
        command=operator.validate_command(dict(schema=operator.SCHEMA_DIALOG_NAVIGATION_COMMAND,command_id='deskop-rebind-owned',action='KEY',text='Ctrl+L',window_title=TITLE))
        self.host._desk_bind_dialog(command);gc.collect();self.host._desk_send_key('Ctrl+A')
        QMetaObject.invokeMethod(self.owner,'close')
        with self.assertRaises(RuntimeError):self.host._desk_check_binding()
        self.host._desk_release_dialog()
        self.bound();self.root.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertFalse(isValid(self.root))
        with self.assertRaises(RuntimeError):self.host._desk_check_binding()
        self.host._desk_release_dialog();self.assertEqual(self.host.imports,[])

    def test_shift_range_keyboard_selection_and_explicit_32_cap(self):
        third=self.selection_dir/'three.rst';third.write_text('Third source.',encoding='utf-8')
        self.bound();view=self.owner.findChild(QObject,'knowledgePickerFileList')
        self.wait(lambda:view.property('count')==3)
        view.forceActiveFocus()
        self.host._desk_send_key('Home')
        self.host._desk_scoped_local_key(self.main,Qt.Key_Down,Qt.ShiftModifier,'')
        self.assertEqual(self.expression(self.owner,'selectedFiles.length'),2)
        self.host._desk_send_key('Ctrl+A');self.assertEqual(self.expression(self.owner,'selectedFiles.length'),3)
        self.host._desk_send_key('Space');self.assertEqual(self.expression(self.owner,'selectedFiles.length'),2)
        # A genuine Shift-click selects the complete visible range.
        pending=[view];rows=[]
        while pending:
            item=pending.pop()
            if item.objectName()=='knowledgePickerRow' and item.property('index') in (0,2):rows.append(item)
            pending.extend(item.childItems())
        self.assertEqual(len(rows),2);rows.sort(key=lambda item:item.property('index'))
        for row,modifiers in zip(rows,(Qt.NoModifier,Qt.ShiftModifier)):
            point=row.mapToItem(self.main.contentItem(),QPointF(row.width()/2,row.height()/2))
            self.assertTrue(self.host._desk_dialog_point_allowed(round(point.x()),round(point.y())))
            QTest.mouseClick(self.main,Qt.LeftButton,modifiers,QPoint(round(point.x()),round(point.y())))
        self.assertEqual(self.expression(self.owner,'selectedFiles.length'),3)
        QMetaObject.invokeMethod(self.owner,'close');self.host._desk_release_dialog()
        for index in range(30):(self.selection_dir/('extra-'+str(index)+'.txt')).write_text('Bounded.',encoding='utf-8')
        self.bound();self.wait(lambda:view.property('count')==33);view.forceActiveFocus()
        self.host._desk_send_key('Ctrl+A')
        self.assertEqual(self.expression(self.owner,'selectedFiles.length'),0)
        self.assertIn('32',self.owner.property('notice'))
        self.assertFalse(self.owner.findChild(QObject,'knowledgePickerOpen').property('enabled'))
        self.assertEqual(self.host.imports,[])

    def test_single_pdf_unicode_path_and_zip_keep_existing_import_routes(self):
        from tests.test_knowledge_atlas import make_pdf
        import zipfile
        pdf=self.selection_dir/'Manual #1 å.pdf';make_pdf(pdf,['Exact original PDF file.'])
        self.bound();self.enter(str(pdf));self.wait(lambda:not self.owner.property('visible'));self.host._desk_release_dialog()
        self.assertEqual([Path(QUrl(value).toLocalFile()) for value in self.host.imports[-1]],[pdf])
        archive=self.selection_dir/'chosen.zip'
        with zipfile.ZipFile(archive,'w') as bundle:bundle.writestr('one.txt','Bounded original.')
        self.root.setProperty('importBusy',False);self.bound();self.enter(str(archive))
        self.wait(lambda:not self.owner.property('visible'));self.host._desk_release_dialog()
        self.assertEqual(len(self.host.imports),1)
        self.assertEqual(self.host.zip_requests[-1]['op'],'zip-list')
        self.assertEqual(Path(QUrl(self.host.zip_requests[-1]['path']).toLocalFile()),archive)

    def test_cancel_before_queued_location_resolution_never_imports(self):
        self.bound()
        self.expression(self.owner,'locationField.text='+json.dumps(str(self.files[0]))+';openLocation();reject()')
        QTest.qWait(80)
        self.assertFalse(self.owner.property('visible'))
        self.assertEqual(self.host.imports,[])
        self.assertEqual(self.host.zip_requests,[])
        self.host._desk_release_dialog()



if __name__=='__main__':unittest.main(verbosity=2)
