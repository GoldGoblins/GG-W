"""Text menus keep paste with the focused terminal, including image attachments."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def qt_child():
    # A separate offscreen process has a private clipboard and cannot replace
    # the user's clipboard, focus a desktop window or submit a chat message.
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    os.environ['QT_QUICK_CONTROLS_STYLE'] = 'Basic'
    from backend.qml_text_menu_policy import configure
    assert configure(os.environ, project_root=ROOT, platform='win32')
    from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, Qt, QUrl
    from PySide6.QtGui import QImage
    from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterType
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from backend import chat_clipboard
    from backend.terminal_grid import TerminalGrid
    from backend.test_artifact_budget import ArtifactBudget

    app = QApplication([])
    assert app.platformName() == 'offscreen'
    qmlRegisterType(TerminalGrid, 'GG.PasteProbe', 1, 0, 'TerminalGrid')
    engine = QQmlApplicationEngine()
    engine.loadData(b'''import QtQuick
import QtQuick.Controls
import GG.PasteProbe 1.0
ApplicationWindow {
 width:800;height:440;visible:true
 TextArea { objectName:"editor";x:410;y:0;width:380;height:200;text:"FLOW original" }
 TextField { objectName:"field";x:410;y:240;width:380;height:50;text:"FIELD original" }
 TerminalGrid { objectName:"terminal";x:0;y:0;width:400;height:440 }
}''', QUrl.fromLocalFile(str(ROOT/'qml'/'PasteRoutingProbe.qml')))
    assert len(engine.rootObjects()) == 1, 'QML_CONTROL_LOAD_FAILED'
    window = engine.rootObjects()[0]
    grid = window.findChild(TerminalGrid, 'terminal')
    grid._paste_image_paths = True
    produced = []
    grid.dataProduced.connect(produced.append)
    checks = []
    try:
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
            chat_clipboard._images = tempfile.TemporaryDirectory(prefix='paste-images-', dir=budget.path)
            for name, pos in [('editor', QPoint(500,80)), ('field', QPoint(500,260))]:
                editor = window.findChild(QObject, name)
                before = editor.property('text')
                QTest.mouseClick(window, Qt.MouseButton.RightButton, pos=pos)
                QTest.qWait(40)
                assert len(app.topLevelWindows()) == 1, 'TEXT_MENU_CREATED_SEPARATE_WINDOW'
                QTest.keyClick(window, Qt.Key.Key_Escape)
                grid.forceActiveFocus()
                app.processEvents()
                assert window.activeFocusItem() is grid, 'TERMINAL_FOCUS_NOT_RETAINED'
                for is_image in (False, True):
                    produced.clear()
                    if is_image:
                        own_image = QImage(3,3,QImage.Format.Format_ARGB32)
                        own_image.fill(Qt.GlobalColor.red)
                        app.clipboard().setImage(own_image)
                    else:
                        app.clipboard().setText('OWN PASTE ROUTING PROBE')
                    QTest.keyClick(window, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
                    app.processEvents()
                    assert len(produced) == 1, 'HIDDEN_MENU_STOLE_TERMINAL_PASTE'
                    assert editor.property('text') == before, 'UNFOCUSED_EDITOR_CHANGED'
                    if is_image:
                        payload = produced[0].removeprefix('\x1b[200~').removesuffix('\x1b[201~')
                        image_path = Path(payload.strip('"'))
                        assert image_path.is_relative_to(budget.path), 'ATTACHMENT_OUTSIDE_OWN_SCRATCH'
                        assert QImage(str(image_path)) == own_image, 'IMAGE_ATTACHMENT_CHANGED'
                    else:
                        assert 'OWN PASTE ROUTING PROBE' in produced[0], 'TEXT_PASTE_CHANGED'
                    checks.append({'editor':name,'image':is_image,'status':'PASS'})
                budget.check_budget()
            chat_clipboard._images.cleanup()
            chat_clipboard._images = None
        assert not budget.path.exists(), 'OWN_SCRATCH_RETAINED'
        print(json.dumps({'checks':checks,'top_level_windows':1,'scratch_removed':True}))
    finally:
        if chat_clipboard._images is not None:
            chat_clipboard._images.cleanup()
            chat_clipboard._images = None
        grid._stop_worker()
        window.close()
        # Dispose the Quick scene before its engine/application. Leaving a
        # deferred engine deletion to Python teardown races Qt menu actions.
        import shiboken6
        shiboken6.delete(window)
        engine.collectGarbage()
        shiboken6.delete(engine)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.clipboard().clear()
        app.processEvents()


class TextMenuFocusTests(unittest.TestCase):
    def test_windows_basic_policy_is_idempotent_and_preserves_other_imports(self):
        from backend.qml_text_menu_policy import configure
        environment = {'QT_QUICK_CONTROLS_STYLE':'Basic','QML_IMPORT_PATH':os.pathsep.join(['first','second'])}
        self.assertTrue(configure(environment, project_root=ROOT, platform='win32'))
        expected = environment.copy()
        self.assertTrue(configure(environment, project_root=ROOT, platform='win32'))
        self.assertEqual(environment, expected)
        self.assertEqual(environment['QT_QUICK_CONTROLS_FALLBACK_STYLE'], 'Basic')
        self.assertEqual(environment['QML_IMPORT_PATH'].split(os.pathsep)[1:], ['first','second'])

    def test_explicit_other_style_and_other_platform_keep_their_configuration(self):
        from backend.qml_text_menu_policy import configure
        for platform, style in [('win32','Fusion'), ('linux','Basic')]:
            environment = {'QT_QUICK_CONTROLS_STYLE':style}
            self.assertFalse(configure(environment, project_root=ROOT, platform=platform))
            self.assertEqual(environment, {'QT_QUICK_CONTROLS_STYLE':style})

    def test_real_text_menus_cannot_capture_terminal_text_or_image_paste(self):
        completed = subprocess.run([sys.executable,'-X','utf8','-B',str(Path(__file__).resolve()),'--qt-child'],
                                   cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=35,
                                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.assertEqual(completed.returncode,0,completed.stderr[-4000:]+completed.stdout[-2000:])
        result = json.loads(completed.stdout)
        self.assertEqual(len(result['checks']),4)
        self.assertTrue(all(x['status']=='PASS' for x in result['checks']))
        self.assertEqual(result['top_level_windows'],1)
        self.assertTrue(result['scratch_removed'])


if __name__ == '__main__':
    if '--qt-child' in sys.argv:
        qt_child()
    else:
        unittest.main()
