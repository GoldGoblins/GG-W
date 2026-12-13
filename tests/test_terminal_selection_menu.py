"""Terminal Copy uses the owning QML scene, never a native popup window."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def child():
    os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                      QT_QUICK_CONTROLS_STYLE='Basic', QML_DISABLE_DISK_CACHE='1')
    from backend.qml_text_menu_policy import configure
    configure(os.environ, project_root=ROOT, platform='win32')
    from PySide6.QtCore import QObject, QEvent, QPoint, QPointF, QUrl, Qt
    from PySide6.QtGui import QGuiApplication, QMouseEvent
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    from PySide6.QtTest import QTest
    from backend.terminal_grid import TerminalGrid
    from backend.test_artifact_budget import ArtifactBudget

    app = QGuiApplication([])
    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda rows: warnings.extend(x.toString() for x in rows))
    engine.loadData(b'''import QtQuick
import QtQuick.Controls
ApplicationWindow {
    width: 640; height: 360; visible: true
    Item { objectName: "host"; x: 30; y: 30; width: 540; height: 280 }
}''', QUrl.fromLocalFile(str(ROOT/'qml/TerminalSelectionProbe.qml')))
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    host = window.findChild(QQuickItem, 'host')
    # Production creates this Python item beneath a QML host, not via a
    # registered QML TerminalGrid declaration.
    grid = TerminalGrid(host)
    sent = []
    grid.dataProduced.connect(sent.append)
    try:
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
            grid.feed_bytes(b'\x1b[2J\x1b[Hhello')
            for _ in range(100):
                QTest.qWait(5)
                if not grid.output_pending():
                    break
            lines = [''.join(cell[0] for cell in row) for row in grid._display_rows()]
            row = next(index for index, line in enumerate(lines) if 'hello' in line)
            col = lines[row].index('hello')
            grid._selection_anchor = (col, row)
            grid._selection_cursor = (col + 4, row)
            grid._selection_moved = True
            assert grid._selected_text() == 'hello', repr(grid._selected_text())
            app.clipboard().clear()
            event = QMouseEvent(QEvent.MouseButtonPress, QPointF(25, 25),
                                QPointF(window.mapToGlobal(QPoint(55, 55))),
                                Qt.RightButton, Qt.RightButton, Qt.NoModifier)
            release = QMouseEvent(QEvent.MouseButtonRelease, QPointF(25, 25),
                                  QPointF(window.mapToGlobal(QPoint(55, 55))),
                                  Qt.RightButton, Qt.NoButton, Qt.NoModifier)
            grid._vt.mouse_mode = 1000
            grid.mousePressEvent(event)
            QTest.qWait(30)
            menu = grid._context_menu
            assert menu is not None, grid._context_menu_error
            assert menu.property('scenePopupType') == 0 and menu.property('parent') is grid
            assert menu.property('visible') is True and grid._context_menu_open
            assert len(app.topLevelWindows()) == 1, 'COPY_MENU_CREATED_ANOTHER_WINDOW'
            items = [obj for obj in menu.findChildren(QQuickItem)
                     if obj.inherits('QQuickMenuItem') and obj.property('text') == 'Copy']
            assert len(items) == 1
            item = items[0]
            point = item.mapToItem(window.contentItem(), QPointF(item.width()/2, item.height()/2))
            QTest.mouseClick(window, Qt.LeftButton, pos=QPoint(round(point.x()), round(point.y())))
            QTest.qWait(20)
            assert app.clipboard().text() == 'hello'
            assert not grid._context_menu_open and menu.property('visible') is False
            grid.mouseReleaseEvent(release)
            assert not sent, 'EARLY_CLOSED_COPY_MENU_SENT_PTY_RELEASE'
            assert not grid._selection_context_click
            # Reuse the same scene menu; Escape closes it without changing
            # selection, clipboard or creating a window.
            grid.mousePressEvent(event)
            QTest.qWait(10)
            assert grid._context_menu is menu and grid._context_menu_open
            QTest.keyClick(window, Qt.Key_Escape)
            QTest.qWait(10)
            assert menu.property('visible') is False and not grid._context_menu_open
            grid.mouseReleaseEvent(release)
            assert not grid._selection_context_click
            assert len(app.topLevelWindows()) == 1 and not sent
            assert app.clipboard().text() == 'hello' and grid._selected_text() == 'hello'
            # Reset while a third menu gesture is pending clears the old
            # session's local gesture and closes its scene menu.
            grid.mousePressEvent(event)
            assert grid._selection_context_click
            grid.reset_terminal()
            assert not grid._selection_context_click and not menu.property('visible')
            assert not warnings, warnings
            budget.check_budget()
        print(json.dumps({'status': 'PASS', 'window_count': 1, 'copy_exact': True,
                          'pty_input': False, 'same_menu_reused': True, 'escape_closed': True,
                          'early_closed_release_stays_local': True, 'reset_clears_gesture': True,
                          'python_child_found_existing_qml_context': True,
                          'scratch_removed': not budget.path.exists()}))
    finally:
        grid._stop_worker()
        window.close()
        engine.deleteLater()
        app.processEvents()


class TerminalSelectionMenuTests(unittest.TestCase):
    def test_real_python_grid_uses_existing_scene_and_preserves_copy(self):
        result = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(Path(__file__)), '--child'],
                                cwd=ROOT, env=dict(os.environ), capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, (result.stdout+result.stderr).decode('utf-8', errors='replace'))
        value = json.loads(result.stdout)
        self.assertEqual(value['status'], 'PASS')
        self.assertTrue(value['scratch_removed'])


if __name__ == '__main__':
    if '--child' in sys.argv:
        child()
    else:
        unittest.main()
