"""Installed floating-panel focus: actual source functions and offscreen Qt events."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MAIN_PATH = ROOT/'qml/Main.qml'


def main_function(source, name):
    match = re.search(r'(?m)^    function '+re.escape(name)+r'\(', source)
    if match is None:
        raise AssertionError('MISSING_INSTALLED_MAIN_FUNCTION: '+name)
    start = source.index('{', match.end())
    depth, cursor = 1, start+1
    while depth:
        char = source[cursor]
        if char in '\"\'':
            quote = char
            cursor += 1
            while source[cursor] != quote:
                cursor += 2 if source[cursor]=='\\' else 1
        elif source.startswith('//', cursor):
            cursor = source.index('\n', cursor)
        elif char=='{':
            depth += 1
        elif char=='}':
            depth -= 1
        cursor += 1
    return source[match.start():cursor]


def installed_handler(source, name, call):
    pattern = r'(?m)^        '+name+r': (root\.'+re.escape(call)+r'\(\))$'
    rows = re.findall(pattern, source)
    if len(rows)!=1:
        raise AssertionError('MISSING_INSTALLED_HANDLER: '+name)
    return name+': '+rows[0]


class FloatingPanelFocusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.test_artifact_budget import ArtifactBudget
        cls.contexts = ExitStack()
        cls.addClassCleanup(cls.contexts.close)
        temporary = cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-float-focus-'))
        cls.budget = cls.contexts.enter_context(ArtifactBudget(Path(temporary)))
        cls.contexts.enter_context(patch.dict(os.environ, {
            'QT_QPA_PLATFORM':'offscreen','QT_QUICK_BACKEND':'software',
            'QT_QUICK_CONTROLS_STYLE':'Basic','QML_DISABLE_DISK_CACHE':'1',
            'TEMP':str(cls.budget.path),'TMP':str(cls.budget.path),
        }))
        from PySide6.QtGui import QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        if cls.app.platformName()!='offscreen':
            raise RuntimeError('OFFSCREEN_PLATFORM_REQUIRED')
        cls.main = MAIN_PATH.read_text(encoding='utf-8')

    def setUp(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        self.engine = QQmlEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda rows:self.warnings.extend(e.toString() for e in rows))
        self.components, self.extra_windows = [], []
        names = ('settingsContainsItem','floatingFocusCandidate','restoreFloatingFocus',
                 'openWallet','closeWallet','closeCommandPalette',
                 'openCommandPalette','openQuickOpen','raiseFloatingPanel','nativeWebArea','executeCommand')
        functions = '\n'.join(main_function(self.main, name) for name in names)
        wallet_handler = installed_handler(self.main, 'onRequestClose', 'closeWallet')
        command_handler = installed_handler(self.main, 'onDismissed', 'closeCommandPalette')
        fixture = '''import QtQuick
import "components" as GG
Window {
 id:root; width:1000; height:760; visible:true
 property bool walletOpen:false
 property var walletPreviousFocus:null
 property bool commandPaletteOpen:false
 property var commandPalettePreviousFocus:null
 property string commandPaletteMode:"COMMAND"
 property var rows:([{id:"workbench.focusWorkspace",label:"Focus workspace",description:"Owned local navigation"}])
 function refreshToolAdapterCatalog(){return true}
 function commandPaletteRows(){return rows}
 function quickOpenRows(){return []}
 TextInput{id:opener;objectName:"origin";x:10;y:10;width:200;height:30;text:"origin"}
 TextInput{id:sibling;objectName:"sibling";x:750;y:10;width:200;height:30;text:"sibling"}
 Item{id:workspace;objectName:"destination";x:750;y:660;width:150;height:40;activeFocusOnTab:true}
 Item{id:settingsPopup;visible:false}
 readonly property Item floatingPanelLayer: walletPopup.parent
 property real floatingPanelTop: 0
 property real floatingPanelEdge: 0
 Item {
  id:webTab;objectName:"webTab";x:100;y:60;width:800;height:600
  readonly property rect area: root.nativeWebArea(webTab)
 }
 GG.LabFloatingPanel { id:modelPanel;objectName:"labModel";title:"Model" }
 GG.LabFloatingPanel { id:imagePanel;objectName:"labImage";title:"Aquarius" }
 GG.WalletPopup {
  id:walletPopup;objectName:"wallet";x:40;y:90;visible:root.walletOpen
  onActivated:root.raiseFloatingPanel(walletPopup)
  HANDLER_WALLET
 }
 GG.CommandPalette {
  id:commandPalette;objectName:"commands";anchors.fill:parent;visible:root.commandPaletteOpen
  commands:root.rows
  onActivated:root.raiseFloatingPanel(commandPalette)
  HANDLER_COMMAND
  onCommandRequested:function(commandId){root.executeCommand(commandId)}
 }
FUNCTIONS
}'''.replace('HANDLER_WALLET',wallet_handler).replace('HANDLER_COMMAND',command_handler).replace('FUNCTIONS',functions)
        component = QQmlComponent(self.engine)
        component.setData(fixture.encode('utf-8'),QUrl.fromLocalFile(str(ROOT/'qml/FloatingFocusFixture.qml')))
        self.components.append(component)
        self.assertTrue(component.isReady(),[str(e) for e in component.errors()])
        self.window = component.create()
        self.assertIsNotNone(self.window,[str(e) for e in component.errors()])
        self.assertIsInstance(self.window,QQuickWindow)
        self.pump()
        self.assertTrue(self.window.isActive(),'Owned offscreen scene must initially be active')
        self.origin = self.item('origin')
        self.sibling = self.item('sibling')
        self.destination = self.item('destination')
        self.wallet = self.item('wallet')
        self.commands = self.item('commands')
        self.origin.forceActiveFocus()

    def tearDown(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        self.pump()
        for window in self.extra_windows:
            window.close();window.deleteLater()
        self.window.close();self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.app.processEvents()
        self.budget.check_budget()
        self.assertEqual(self.warnings,[])

    def item(self, name):
        from PySide6.QtQuick import QQuickItem
        result = self.window.findChild(QQuickItem,name)
        self.assertIsNotNone(result,name)
        return result

    def js(self, text):
        from PySide6.QtQml import QQmlEngine, QQmlExpression
        expression = QQmlExpression(QQmlEngine.contextForObject(self.window),self.window,text)
        result = expression.evaluate()
        self.assertFalse(expression.hasError(),expression.error().toString())
        return result

    def pump(self):
        from PySide6.QtTest import QTest
        QTest.qWait(20)
        self.app.processEvents()

    def open(self, panel, method=None):
        self.js((method or ('openWallet' if panel=='wallet' else 'openCommandPalette'))+'()')
        self.pump()
        self.assertTrue(self.wallet.isVisible() if panel=='wallet' else self.commands.isVisible())
        self.assertTrue(self.js('settingsContainsItem('+('walletPopup' if panel=='wallet' else 'commandPalette')+',root.activeFocusItem)')[0])

    def close(self, panel):
        self.js(('closeWallet' if panel=='wallet' else 'closeCommandPalette')+'()')
        self.pump()
        self.assertFalse(self.wallet.isVisible() if panel=='wallet' else self.commands.isVisible())
        self.assertIsNone(self.window.property('walletPreviousFocus' if panel=='wallet' else 'commandPalettePreviousFocus'))

    def test_installed_main_compiles_and_successful_dispatch_closures_are_preserved(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent
        component = QQmlComponent(self.engine)
        component.setData(MAIN_PATH.read_bytes(),QUrl.fromLocalFile(str(MAIN_PATH)))
        self.components.append(component)
        self.assertTrue(component.isReady(),[str(e) for e in component.errors()])
        methods = '\n'.join(main_function(self.main,n) for n in ('floatingFocusCandidate','restoreFloatingFocus','openWallet','closeWallet','closeCommandPalette'))
        self.assertNotRegex(methods,r'requestActivate|SetForegroundWindow|SetFocus|\.raise\(')
        dispatch = main_function(self.main,'executeCommand')
        self.assertEqual(dispatch.count('root.commandPaletteOpen = false'),3)
        self.assertIn('if (workspace && workspace.forceActiveFocus)',dispatch)
        self.assertIn('            root.commandPaletteOpen = false\n        }\n    }',self.main)

    def test_lab_panels_share_the_stack_and_return_focus(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        model,image=self.item('labModel'),self.item('labImage')
        self.js('modelPanel.present()')
        self.open('wallet')
        self.assertGreater(self.wallet.z(),model.z())
        self.js('imagePanel.present()')
        self.pump()
        self.assertGreater(image.z(),self.wallet.z())
        self.assertEqual(len({image.z(),self.wallet.z(),model.z()}),3)
        QTest.keyClick(self.window,Qt.Key_Escape)
        self.pump()
        self.assertFalse(image.isVisible())
        self.assertTrue(self.wallet.hasActiveFocus())
        self.assertTrue(model.isVisible())
        self.js('modelPanel.present()')
        self.assertGreater(model.z(),self.wallet.z())

    def test_maximized_panel_clears_the_window_chrome_after_resize(self):
        self.js('floatingPanelTop=28;floatingPanelEdge=6;modelPanel.present();modelPanel.maximized=true')
        panel=self.item('labModel')
        self.assertEqual((panel.x(),panel.y(),panel.width(),panel.height()),(6,28,988,726))
        self.window.resize(760,560)
        self.pump()
        self.assertEqual((panel.width(),panel.height()),(748,526))
        self.js('modelPanel.maximized=false;modelPanel.savedX=999;modelPanel.savedY=999')
        self.assertLessEqual(panel.x()+panel.width(),754)
        self.assertLessEqual(panel.y()+panel.height(),554)

    def test_native_web_bounds_follow_both_lab_panels(self):
        area=lambda:self.item('webTab').property('area').getRect()
        self.assertEqual(area(),(0,0,800,600))
        self.js('modelPanel.savedX=500;modelPanel.savedY=60;modelPanel.panelWidth=400;'
                'modelPanel.panelHeight=600;modelPanel.present()')
        self.assertEqual(area(),(0,0,400,600))
        self.js('imagePanel.savedX=100;imagePanel.savedY=60;imagePanel.panelWidth=400;'
                'imagePanel.panelHeight=220;imagePanel.present()')
        self.assertEqual(area(),(0,220,400,380))
        self.js('imagePanel.maximized=true')
        self.assertEqual(area(),(0,0,0,0))
        self.js('imagePanel.dismiss();modelPanel.savedX=0')
        self.assertEqual(area(),(300,0,500,600))
        self.js('modelPanel.dismiss()')
        self.assertEqual(area(),(0,0,800,600))

    def test_wallet_escape_restores_origin_and_accepts_real_following_key(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.open('wallet')
        QTest.keyClick(self.window,Qt.Key_Escape);self.pump()
        self.assertFalse(self.wallet.isVisible())
        self.assertTrue(self.origin.hasActiveFocus())
        self.origin.setProperty('cursorPosition',len(self.origin.property('text')))
        QTest.keyClick(self.window,Qt.Key_X)
        self.assertEqual(self.origin.property('text'),'originx')
        self.assertIsNone(self.window.property('walletPreviousFocus'))

    def test_actual_wallet_close_button_restores_origin(self):
        from PySide6.QtCore import QPointF,Qt
        from PySide6.QtTest import QTest
        self.open('wallet')
        button = self.item('walletCloseButton')
        point = button.mapToScene(QPointF(button.width()/2,button.height()/2)).toPoint()
        QTest.mouseClick(self.window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point)
        self.pump()
        self.assertFalse(self.wallet.isVisible())
        self.assertTrue(self.origin.hasActiveFocus())

    def test_commands_and_quick_open_escape_restore_original_focus_across_reopen(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        for method in ('openCommandPalette','openQuickOpen'):
            with self.subTest(method=method):
                self.origin.forceActiveFocus();self.open('commands',method)
                self.assertEqual(self.window.property('commandPalettePreviousFocus'),self.origin)
                self.open('commands',method)
                self.assertEqual(self.window.property('commandPalettePreviousFocus'),self.origin)
                QTest.keyClick(self.window,Qt.Key_Escape);self.pump()
                self.assertFalse(self.commands.isVisible())
                self.assertTrue(self.origin.hasActiveFocus())
                self.assertIsNone(self.window.property('commandPalettePreviousFocus'))

    def test_repeated_wallet_open_and_fresh_next_open_keep_correct_snapshot(self):
        self.open('wallet');self.open('wallet')
        self.assertEqual(self.window.property('walletPreviousFocus'),self.origin)
        self.close('wallet');self.assertTrue(self.origin.hasActiveFocus())
        self.sibling.forceActiveFocus();self.open('wallet')
        self.assertEqual(self.window.property('walletPreviousFocus'),self.sibling)
        self.close('wallet');self.assertTrue(self.sibling.hasActiveFocus())

    def test_closing_without_owned_focus_preserves_sibling_in_same_scene(self):
        for panel in ('wallet','commands'):
            with self.subTest(panel=panel):
                self.origin.forceActiveFocus();self.open(panel)
                self.sibling.forceActiveFocus();self.close(panel)
                self.assertTrue(self.sibling.hasActiveFocus())
                self.assertFalse(self.origin.hasActiveFocus())

    def assert_inactive_close(self, panel):
        from PySide6.QtQuick import QQuickWindow
        self.origin.forceActiveFocus();self.open(panel)
        foreign = QQuickWindow();foreign.resize(200,100);foreign.show()
        self.extra_windows.append(foreign);self.pump()
        self.assertFalse(self.window.isActive())
        self.assertTrue(foreign.isActive())
        self.close(panel)
        self.assertFalse(self.origin.hasFocus())

    def test_actual_inactive_wallet_window_never_restores_origin(self):
        self.assert_inactive_close('wallet')

    def test_actual_inactive_commands_window_never_restores_origin(self):
        self.assert_inactive_close('commands')

    def test_hidden_disabled_detached_foreign_and_destroyed_targets_fail_closed(self):
        from PySide6.QtCore import QCoreApplication,QEvent,QUrl
        from PySide6.QtQml import QQmlComponent
        from PySide6.QtQuick import QQuickWindow
        foreign = QQuickWindow();self.extra_windows.append(foreign)
        for panel in ('wallet','commands'):
            for mutation in ('hidden','disabled','detached','foreign','destroyed'):
                with self.subTest(panel=panel,mutation=mutation):
                    component=QQmlComponent(self.engine)
                    component.setData(b'import QtQuick\nTextInput {width:100;height:30;text:"candidate"}',QUrl())
                    self.components.append(component)
                    target=component.createWithInitialProperties({'parent':self.window.contentItem()})
                    self.assertIsNotNone(target)
                    target.forceActiveFocus();self.open(panel)
                    if mutation=='hidden':target.setVisible(False)
                    elif mutation=='disabled':target.setEnabled(False)
                    elif mutation=='detached':target.setParentItem(None)
                    elif mutation=='foreign':target.setParentItem(foreign.contentItem())
                    else:
                        target.deleteLater()
                        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                    self.close(panel)
                    if mutation!='destroyed':
                        self.assertFalse(target.hasActiveFocus(),mutation)
                        target.deleteLater()
                        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_successful_command_keeps_its_actual_workspace_destination_focus(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.open('commands')
        QTest.keyClick(self.window,Qt.Key_Return);self.pump()
        self.assertFalse(self.commands.isVisible())
        self.assertTrue(self.destination.hasActiveFocus())
        self.close('commands')
        self.assertTrue(self.destination.hasActiveFocus())
        self.assertFalse(self.origin.hasActiveFocus())

    def test_underlying_wallet_close_cannot_displace_commands_or_restore_hidden_wallet(self):
        self.open('wallet');self.open('commands')
        self.close('wallet')
        self.assertTrue(self.commands.isVisible())
        self.assertTrue(self.item('commandPaletteField').hasActiveFocus())
        self.close('commands')
        self.assertFalse(self.wallet.isVisible())
        self.assertFalse(self.origin.hasActiveFocus())


if __name__=='__main__':
    unittest.main()
