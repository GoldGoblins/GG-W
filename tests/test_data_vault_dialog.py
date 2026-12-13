"""Actual named DataVault/Qt picker and production operator scope in owned scratch."""
import ast
import json
import os
from pathlib import Path
import sys
import tempfile
import textwrap
import time
import unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
ROOT=next(parent for parent in Path(__file__).resolve().parents if (parent/'AGENTS.md').is_file() and (parent/'backend/chat_surface_host.py').is_file())
SOURCE=Path(os.environ.get('GG_VAULT_SOURCE_ROOT',str(HERE if (HERE/'backend/chat_surface_host.py').is_file() else ROOT)))
sys.path.insert(0,str(ROOT))
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QT_QUICK_CONTROLS_STYLE='Basic',QML_DISABLE_DISK_CACHE='1')
from PySide6.QtCore import QObject,QUrl,QTimer,QMetaObject,QCoreApplication,QEvent,QPoint,QPointF,Slot,Qt
from PySide6.QtGui import QGuiApplication,QWindow,QFont,QFontDatabase
from PySide6.QtQml import QQmlApplicationEngine,QQmlComponent
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from shiboken6 import delete,isValid
from backend import application_paths,desktop_operator as operator,data_vault
from backend.test_artifact_budget import ArtifactBudget
from tests import test_desktop_popup_scope as popup_test
from tests.test_desktop_background_dialog import expression

# Imported operator fixtures retain Basic by default. Allow this one layout
# case to exercise the actual Windows GGControls wrapper in a fresh process.
os.environ['QT_QUICK_CONTROLS_STYLE']=os.environ.get('GG_VAULT_CONTROLS_STYLE','Basic')
if os.environ['QT_QUICK_CONTROLS_STYLE']=='GGControls':
    os.environ['QML_IMPORT_PATH']=str(ROOT/'qml/styles')
    os.environ['QT_QUICK_CONTROLS_FALLBACK_STYLE']='Basic'

Actual=popup_test.make_host((SOURCE/'backend/chat_surface_host.py').read_text(encoding='utf-8'))
class Host(Actual):
    @Slot(str,str,result=str)
    def dataVaultList(self,key,path):return json.dumps({'rows':[],'directory':''})
    @Slot(str,result=str)
    def dataVaultSelectFolder(self,value):
        self.selected.append(value)
        return json.dumps({'path':data_vault.select_folder(value)})


class VaultFolderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        assert cls.app.platformName()=='offscreen'
        cls.app.setApplicationDisplayName('GG AI Desktop')
        if os.name=='nt':
            fonts=Path(os.environ.get('SystemRoot','C:/Windows'))/'Fonts'
            for name in ('consola.ttf','consolab.ttf','consolai.ttf','consolaz.ttf','seguisym.ttf'):
                cls_font=QFontDatabase.addApplicationFont(str(fonts/name))
                assert cls_font>=0, name
            QFont.insertSubstitution('monospace','Consolas')
            font=QFont('Consolas');font.setStyleHint(QFont.StyleHint.Monospace);cls.app.setFont(font)

    def wait(self,predicate):
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            self.app.processEvents()
            if predicate():return
            QTest.qWait(5)
        self.fail('Owned vault fixture timed out')

    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__()
        owned=self.budget.path
        def cleanup_budget():
            self.budget.__exit__(None,None,None)
            self.assertFalse(owned.exists(),'Owned vault fixture was not removed')
        self.addCleanup(cleanup_budget)
        self.folder=self.budget.path
        self.operator_root=self.folder/'operator';self.operator_root.mkdir()
        change=patch.object(operator,'ROOT',self.operator_root);change.start();self.addCleanup(change.stop)
        owned=self.folder/'app';components=owned/'qml/components';components.mkdir(parents=True)
        source=(SOURCE/'qml/components/DataVault.qml').read_text(encoding='utf-8')
        dependencies=QUrl.fromLocalFile(str(ROOT/'qml/components')).toString()
        source=source.replace('import "." as RuntimeTheme','import "'+dependencies+'" as RuntimeTheme')
        source=source.replace('import QtQuick\n','import QtQuick\nimport "'+dependencies+'"\n',1)
        (components/'DataVault.qml').write_text(source,encoding='utf-8')
        change=patch.object(application_paths,'PROJECT_ROOT',owned);change.start();self.addCleanup(change.stop)
        self.host=h=Host();h.selected=[]
        h._external_embed=None;h._desk_job=None;h._desk_dispatching=False;h._desk_observation_seq=0
        h._desk_timer=QTimer(h);h._desk_timer.timeout.connect(h._desk_tick)
        h._gpt_tui_busy=lambda:False;h._tui_hole=lambda:None
        h.walletCaptureToken=lambda:0;h.walletCaptureAllowed=lambda token:token==0
        h._desk_payment_target=lambda cmd,previous=None:None
        self.engine=QQmlApplicationEngine();self.warnings=[]
        self.engine.warnings.connect(lambda rows:self.warnings.extend(v.toString() for v in rows))
        self.engine.loadData(b'''import QtQuick
import QtQuick.Controls
ApplicationWindow {
 id:main;objectName:"ownVaultMain";width:1000;height:780;visible:true
 property real deskX:41;property real deskY:42;property string deskShape:"pointer";property bool deskFromChrome:false
 TextField {objectName:"mainInput";x:10;y:10;width:200;text:"KEEP OWN TEXT"}
 Item {objectName:"deskAgentCursor";width:10;height:10;z:10001;x:main.deskX;y:main.deskY}
 Dialog {objectName:"ownVaultPanel";width:600;height:650;popupType:Popup.Item;modal:false;dim:false}
}''',QUrl('file:///own-vault036-main.qml'))
        self.assertTrue(self.engine.rootObjects(),self.warnings)
        self.main=self.engine.rootObjects()[0];h._qml_root=self.main
        self.app._gg_qml_engine=self.engine
        component=QQmlComponent(self.engine)
        component.setData(('import QtQuick\nimport "'+QUrl.fromLocalFile(str(components)).toString()+'" as GG\nGG.DataVault {}').encode('utf-8'),QUrl.fromLocalFile(str(owned/'shell.qml')))
        self.wait(lambda:component.status()!=QQmlComponent.Loading)
        self.assertTrue(component.isReady(),[v.toString() for v in component.errors()])
        self.root=component.create();self.assertIsNotNone(self.root)
        self.root.setObjectName('dataVault');self.root.setParent(self.main);self.root.setParentItem(self.main.contentItem())
        self.root.setWidth(490);self.root.setHeight(540);self.root.setX(250);self.root.setY(100)
        self.root.setProperty('host',h)
        self.owner=self.root.findChild(QObject,'dataVaultFolderPicker');self.assertIsNotNone(self.owner)
        self.owner.setProperty('currentFolder',QUrl.fromLocalFile(str(self.folder)))
        self.panel=self.main.findChild(QObject,'ownVaultPanel')
        self.refs=[component,self.root,self.owner,self.panel]
        self.wait(lambda:self.root.property('listingReady'))

    def tearDown(self):
        self.host._desk_timer.stop()
        if getattr(self.host,'_desk_window_title',''):self.host._desk_release_dialog()
        if isValid(self.owner):QMetaObject.invokeMethod(self.owner,'close')
        self.main.close();delete(self.engine)
        self.host.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.budget.check_budget()

    def command(self,action,**fields):
        schema=operator.SCHEMA_DIALOG_NAVIGATION_COMMAND if action=='KEY' and fields.get('text') in operator.DIALOG_NAVIGATION_KEYS else operator.SCHEMA_WINDOW_COMMAND
        return operator.validate_command(dict(schema=schema,command_id='deskop-own-vault036',action=action,window_title='Välj en befintlig mapp eller ett Obsidian-valv',**fields))

    run_command=popup_test.PopupScopeTests.run_command

    def open(self,expanded=False):
        if expanded:
            QMetaObject.invokeMethod(self.panel,'open');self.app.processEvents()
            self.root.setParentItem(self.panel.property('contentItem'));self.root.setProperty('expanded',True)
        QMetaObject.invokeMethod(self.owner,'open')
        self.wait(lambda:self.owner.property('visible'))
        self.app.processEvents()

    def test_compact_header_remains_inside_rail_and_mouse_opens_picker(self):
        self.root.setWidth(166);self.root.setX(self.main.width()-166)
        self.root.setProperty('branch','owned');self.root.setProperty('branchTitle','Owned source folder')
        self.wait(lambda:self.root.property('listingReady'))
        QTest.qWait(30)
        labels=('◉','Projekt','←','+','↗')
        buttons={str(item.property('text')):item for item in self.root.findChildren(QQuickItem)
                 if hasattr(item,'clicked') and item.property('text') in labels}
        self.assertEqual(set(buttons),set(labels))
        geometry={}
        for label in labels:
            button=buttons[label];point=button.mapToItem(self.root,QPointF(0,0))
            geometry[label]=[round(point.x(),2),round(point.y(),2),round(button.width(),2),round(button.height(),2)]
            self.assertTrue(button.isVisible(),(label,geometry))
            self.assertGreaterEqual(point.x(),0,(label,geometry))
            self.assertLessEqual(point.x()+button.width(),self.root.width()+0.1,(label,geometry))
            self.assertGreaterEqual(button.width(),24,(label,geometry))
            content=button.property('contentItem')
            self.assertLessEqual(content.property('implicitWidth'),content.width()+0.1,
                (label,geometry,button.property('font').pixelSize(),content.property('font').pixelSize(),content.metaObject().className()))
        self.assertEqual(buttons['Projekt'].property('text'),'Projekt')
        before=len(self.app.topLevelWindows());expanded=[];edited=[]
        self.root.expandRequested.connect(lambda:expanded.append(True))
        self.root.foldersEdited.connect(lambda folders:edited.append(folders))
        def click(button):
            point=button.mapToScene(button.boundingRect().center())
            QTest.mouseClick(self.main,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
            self.app.processEvents()
        click(buttons['↗']);self.assertEqual(expanded,[True])
        click(buttons['+']);self.wait(lambda:self.owner.property('visible'))
        self.assertEqual(len(self.app.topLevelWindows()),before)
        self.assertTrue(expression(self.owner,'popupType===0 && (options & 8)===8 && modality===0'))
        QTest.keyClick(self.main,Qt.Key_Escape);self.wait(lambda:not self.owner.property('visible'))
        self.assertEqual(self.host.selected,[]);self.assertEqual(edited,[])
        self.assertEqual(self.main.findChild(QObject,'mainInput').property('text'),'KEEP OWN TEXT')
        # The same compact header remains usable when reparented into the
        # existing expanded Dialog, where only its expand control is hidden.
        QMetaObject.invokeMethod(self.panel,'open');self.app.processEvents()
        self.root.setParentItem(self.panel.property('contentItem'));self.root.setProperty('expanded',True)
        self.root.setX(0);self.root.setY(0);self.root.setWidth(490);QTest.qWait(100)
        self.assertFalse(buttons['↗'].isVisible())
        click(buttons['+']);self.wait(lambda:self.owner.property('visible'))
        self.assertTrue(expression(self.owner,'popupType===0 && (options & 8)===8 && modality===0'))
        QTest.keyClick(self.main,Qt.Key_Escape);self.wait(lambda:not self.owner.property('visible'))
        self.assertEqual(self.host.selected,[]);self.assertEqual(edited,[])
        self.assertEqual(self.warnings,[])
        print(json.dumps({'compact_header_style':os.environ['QT_QUICK_CONTROLS_STYLE'],'geometry':geometry},ensure_ascii=False))

    def test_selected_missing_shortcut_removes_only_registration_and_keeps_originals(self):
        source=(SOURCE/'backend/chat_surface_host.py').read_text(encoding='utf-8-sig')
        tree=ast.parse(source)
        methods={m.name:m for c in tree.body if isinstance(c,ast.ClassDef) for m in c.body if isinstance(m,ast.FunctionDef)}
        namespace=dict(QObject=QObject,Slot=Slot,json=json)
        code='class MountedHost(QObject):\n'+'\n'.join(textwrap.indent(
            '\n'.join('@'+ast.get_source_segment(source,d) for d in methods[name].decorator_list)+'\n'+
            textwrap.dedent(ast.get_source_segment(source,methods[name])),'    ')
            for name in ('_dataVaultFileAction','dataVaultList'))
        exec(code,namespace)
        mounted=namespace['MountedHost']();mounted.setParent(self.main)
        missing=self.folder/'missing-owned';first=self.folder/'first-owned';second=self.folder/'second-owned'
        first.mkdir();second.mkdir()
        originals={first/'Keep.md':b'First untouched original\r\n',second/'Keep.md':b'Second untouched original\n'}
        for path,body in originals.items():path.write_bytes(body)
        registered=[str(first),str(missing),str(second)]
        mounted._dataVaultFolders=lambda:list(registered)
        edited=[]
        def persist(folders):
            value=folders.toVariant() if hasattr(folders,'toVariant') else folders
            registered[:]=list(value);edited.append(list(value));self.root.setProperty('mountedFolders',list(value))
        self.root.foldersEdited.connect(persist)
        self.root.setProperty('host',mounted);self.root.setProperty('mountedFolders',list(registered));self.root.setProperty('expanded',True)
        self.wait(lambda:expression(self.root,'currentListingReady()'))
        def rows():
            value=self.root.property('rows');return value.toVariant() if hasattr(value,'toVariant') else value
        def click(item):
            point=item.mapToScene(item.boundingRect().center())
            QTest.mouseClick(self.main,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())));QTest.qWait(30)
        def click_mount(path):
            QTest.qWait(30);pending=[self.root];items=[]
            while pending:
                item=pending.pop();items.append(item);pending.extend(item.childItems())
            def mount(item):
                value=item.property('modelData');value=value.toVariant() if hasattr(value,'toVariant') else value
                return value.get('mount') if isinstance(value,dict) else None
            item=next(i for i in items if hasattr(i,'clicked') and mount(i)==str(path))
            click(item)
        remove=next(i for i in self.root.findChildren(QQuickItem) if hasattr(i,'clicked') and i.property('text')=='Ta bort genväg')
        before=rows();click_mount(missing)
        self.assertEqual(self.root.property('branch'),'');self.assertEqual(rows(),before)
        self.assertFalse(self.root.property('listingReady'));self.assertFalse(expression(self.root,'currentListingReady()'))
        self.assertIn('inte tillgänglig',self.root.property('message'))
        selected=self.root.property('selectedEntryKey')
        entries=self.root.findChild(QObject,'dataVaultEntries')
        value=entries.property('currentItem').property('modelData');value=value.toVariant() if hasattr(value,'toVariant') else value
        self.assertEqual(value['mount'],str(missing))
        self.assertTrue(remove.isVisible(),'Selected registered missing mount has no normal remove action after rollback')
        # A stale/forged string cannot substitute a different registered mount
        # for the actual selected root row, even if a signal is invoked directly.
        self.root.setProperty('selectedEntryKey','unrelated-row');QMetaObject.invokeMethod(remove,'clicked')
        self.assertEqual(edited,[]);self.root.setProperty('selectedEntryKey',selected)
        self.root.setProperty('mountedPath',str(second));QMetaObject.invokeMethod(remove,'clicked')
        self.assertEqual(edited,[]);self.root.setProperty('mountedPath','')
        click(remove);self.wait(lambda:expression(self.root,'currentListingReady()'))
        self.assertEqual(edited,[[str(first),str(second)]]);self.assertEqual(registered,[str(first),str(second)])
        self.assertEqual({row.get('mount') for row in rows() if row.get('mount')},set(registered))
        self.assertFalse(missing.exists());self.assertEqual(self.root.property('selectedEntryKey'),'')
        for path,body in originals.items():self.assertEqual(path.read_bytes(),body)
        # Preserve the existing expanded, successfully opened shortcut action.
        click_mount(first);self.assertTrue(self.root.property('branch'));self.assertTrue(remove.isVisible())
        click(remove);self.wait(lambda:expression(self.root,'currentListingReady()'))
        self.assertEqual(registered,[str(second)]);self.assertEqual(edited[-1],[str(second)])
        self.assertTrue(first.is_dir());self.assertTrue(second.is_dir())
        for path,body in originals.items():self.assertEqual(path.read_bytes(),body)
        self.assertEqual(self.main.findChild(QObject,'mainInput').property('text'),'KEEP OWN TEXT')
        self.assertEqual(self.warnings,[])

    def test_docked_and_overlay_picker_keep_single_window_and_current_host_scope(self):
        before=len(self.app.topLevelWindows())
        for expanded in (False,True):
            self.open(expanded)
            self.assertEqual(len(self.app.topLevelWindows()),before)
            self.assertTrue(expression(self.owner,'popupType===0 && (options & 8)===8 && modality===0'))
            self.host._desk_bind_dialog(self.command('KEY',text='Ctrl+L'))
            scope=self.host._desk_popup_bound_scope()
            self.assertIs(scope['owner'],self.owner);self.assertIs(scope['controller'],self.root)
            self.assertIs(scope['popup'].window(),self.main)
            self.assertFalse(scope['control'].property('dim'))
            self.assertFalse(scope['control'].property('modal'))
            self.host._desk_release_dialog();QMetaObject.invokeMethod(self.owner,'reject');self.app.processEvents()
        self.assertEqual(self.host.selected,[])
        self.assertEqual(self.warnings,[])

    def test_scoped_path_entry_accepts_own_folder_without_changing_main_input(self):
        navigation=self.folder/'choice';navigation.mkdir()
        own=navigation/'chosen';own.mkdir()
        edited=[];self.root.foldersEdited.connect(lambda folders:edited.append(folders))
        self.open(True)
        row=self.run_command('KEY',text='Ctrl+L');self.assertTrue(row['ok'],row)
        self.host._desk_bind_dialog(self.command('KEY',text='Ctrl+L'))
        bar,field,content,folder=self.host._desk_folder_parts(self.main)
        self.assertIs(self.host._desk_input_focus(self.main),field)
        point=field.mapToItem(self.main.contentItem(),QPointF(field.width()/2,field.height()/2))
        self.host._desk_release_dialog()
        for action,args in [('KEY',{'text':'Ctrl+A'}),('KEY',{'text':'Backspace'}),('TYPE',{'text':str(navigation),'x':round(point.x()),'y':round(point.y())})]:
            row=self.run_command(action,**args);self.assertTrue(row['ok'],row)
        self.assertEqual(field.property('text'),str(navigation))
        row=self.run_command('KEY',text='Enter');self.assertTrue(row['ok'],row)
        self.wait(lambda:Path(self.owner.property('currentFolder').toLocalFile())==navigation)
        self.host._desk_bind_dialog(self.command('FIND',text='chosen'))
        entry=self.host._desk_find_label('chosen');self.assertIsNotNone(entry)
        point=entry.mapToItem(self.main.contentItem(),QPointF(entry.width()/2,entry.height()/2))
        self.host._desk_release_dialog()
        row=self.run_command('CLICK',x=round(point.x()),y=round(point.y()));self.assertTrue(row['ok'],row)
        self.wait(lambda:Path(self.owner.property('selectedFolder').toLocalFile())==own)
        # Use the actual implementation's visible accept button. Calling the
        # logical owner's accept() bypasses the implementation's path commit.
        self.host._desk_bind_dialog(self.command('FIND',text='Open'))
        labels=[self.host._desk_item_label(item) for item in self.host._desk_visible_items()]
        accept=next((label for label in ('Open','Select Folder','Choose','Välj mapp','Öppna') if label in labels),None)
        self.assertIsNotNone(accept,labels)
        button=self.host._desk_find_label(accept);self.assertIsNotNone(button)
        point=button.mapToItem(self.main.contentItem(),QPointF(button.width()/2,button.height()/2))
        self.host._desk_release_dialog()
        row=self.run_command('CLICK',x=round(point.x()),y=round(point.y()));self.assertTrue(row['ok'],row)
        self.app.processEvents()
        if not self.host.selected:
            print(json.dumps({'diagnostic':{'picker_visible':self.owner.property('visible'),'current_folder':self.owner.property('currentFolder').toString(),'selected_folder':self.owner.property('selectedFolder').toString(),'button_label':accept,'button_class':button.metaObject().className(),'button_point':[round(point.x()),round(point.y())]}},ensure_ascii=False))
        self.wait(lambda:len(self.host.selected)==1)
        self.assertEqual(len(self.host.selected),1)
        self.assertEqual(Path(QUrl(self.host.selected[0]).toLocalFile()),own)
        self.assertEqual(len(edited),1)
        self.assertEqual(self.main.findChild(QObject,'mainInput').property('text'),'KEEP OWN TEXT')

    def test_changed_host_or_closed_picker_cannot_rebind_scoped_input(self):
        self.open(True)
        other=Host();other.selected=[]
        self.root.setProperty('host',other);self.app.processEvents()
        with self.assertRaises(RuntimeError):self.host._desk_bind_dialog(self.command('KEY',text='Ctrl+L'))
        self.root.setProperty('host',self.host);self.app.processEvents()
        self.host._desk_bind_dialog(self.command('KEY',text='Ctrl+L'))
        self.root.setVisible(False);self.app.processEvents()
        self.assertFalse(self.owner.property('visible'))
        with self.assertRaises(RuntimeError):self.host._desk_check_binding()
        self.assertEqual(self.main.findChild(QObject,'mainInput').property('text'),'KEEP OWN TEXT')
        self.assertEqual(self.host.selected,[]);other.deleteLater()


if __name__=='__main__':unittest.main(defaultTest='VaultFolderTests',verbosity=2)
