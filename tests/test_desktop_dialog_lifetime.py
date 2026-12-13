"""Real folder dialog lifetime across operator commands and Python collection."""
from __future__ import annotations
import contextlib,gc,json,tempfile,time,unittest,weakref
from pathlib import Path
from unittest.mock import patch
from tests.test_desktop_dialog_operator import Host,QML
from PySide6.QtCore import QObject,QMetaObject,QTimer,QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from shiboken6 import getCppPointer,isValid
from backend import desktop_operator as operator
from backend.qml_root_reference import MainRootReference,install_main_root_reference
from backend.test_artifact_budget import ArtifactBudget

class LifetimeHost(Host):
    _qml_root=MainRootReference()

class DialogLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        cls.app.setApplicationDisplayName('GG AI Desktop')

    def setUp(self):
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        self.budget=self.stack.enter_context(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        self.engine=QQmlApplicationEngine()
        path=self.budget.path/'main.qml';path.write_text(QML,encoding='utf-8')
        self.engine.load(QUrl.fromLocalFile(str(path)))
        self.assertEqual(len(self.engine.rootObjects()),1)
        self.main=self.engine.rootObjects()[0]
        self.main_identity=getCppPointer(self.main)[0]
        self.app._gg_qml_engine=self.engine
        self.anchor=install_main_root_reference(self.app,self.engine,self.main)
        self.host=h=LifetimeHost()
        h._qml_root=self.main;h._external_embed=None;h._tui_hole=lambda:None
        h._gpt_tui_busy=lambda:False;h._desk_job=None;h._desk_dispatching=False
        h._desk_observation_seq=1;h._desk_timer=QTimer(h);h._desk_timer.setInterval(16)
        h._desk_timer.timeout.connect(h._desk_tick)
        h.walletCaptureToken=lambda:0;h.walletCaptureAllowed=lambda _:True
        self.operator_root=self.budget.path/'operator';self.operator_root.mkdir()
        self.stack.enter_context(patch.object(operator,'ROOT',self.operator_root))
        self.folder=self.main.findChild(QObject,'realFolderDialog')
        self.folder.setProperty('currentFolder',QUrl.fromLocalFile(str(self.budget.path)))
        QMetaObject.invokeMethod(self.folder,'open');QTest.qWait(80)
        self.addCleanup(self.close_scene)

    def close_scene(self):
        h=self.host;h._desk_timer.stop()
        if getattr(h,'_desk_window_title',''):h._desk_release_dialog()
        main=h._qml_root
        if isValid(main):
            folder=main.findChild(QObject,'realFolderDialog')
            if folder is not None and isValid(folder):QMetaObject.invokeMethod(folder,'close')
            main.close()
        self.engine.deleteLater();QTest.qWait(15)
        self.assertFalse(getattr(h,'_desk_dialog_lifetimes',{}))
        self.assertFalse(getattr(h,'_desk_local_scene_cache',{}))
        del self.app._gg_main_root_anchor;del self.app._gg_qml_engine
        self.anchor.deleteLater();QTest.qWait(5)
        self.budget.check_budget()

    def command(self,action,text=''):
        schema=operator.SCHEMA_DIALOG_NAVIGATION_COMMAND if text in operator.DIALOG_NAVIGATION_KEYS else operator.SCHEMA_WINDOW_COMMAND
        cmd=operator.validate_command(dict(schema=schema,command_id='deskop-owned-lifetime',
            action=action,window_title='Folder fixture',text=text))
        for filename in (operator.ACTIVE_NAME,operator.RESULT_NAME):
            (self.operator_root/filename).unlink(missing_ok=True)
        operator._write_exclusive(self.operator_root/operator.ACTIVE_NAME,operator._canonical(cmd))
        self.host._desk_start(cmd)
        deadline=time.monotonic()+5
        while self.host._desk_job is not None and time.monotonic()<deadline:QTest.qWait(16)
        self.assertIsNone(self.host._desk_job)
        result=json.loads((self.operator_root/operator.RESULT_NAME).read_text(encoding='utf-8'))
        self.assertTrue(result['ok'],result.get('reason_code'))
        self.assertFalse(self.host._desk_window_title)
        return result

    def test_offset_folder_dialog_type_keeps_picker_open_and_changes_only_path(self):
        from PySide6.QtCore import QPoint, QPointF
        window = self.host._desk_dialog_window('Folder fixture')
        window.setPosition(QPoint(810, 340))
        QTest.qWait(20)
        self.assertEqual(self.command('KEY', 'Ctrl+L')['reason_code'], 'KEYED')
        field = window.activeFocusItem()
        self.assertIsNotNone(field)
        point = field.mapToItem(window.contentItem(), QPointF(field.width() / 2, field.height() / 2))
        x, y = (round(point.x()), round(point.y()))
        global_point = window.mapToGlobal(QPoint(x, y))
        self.assertGreater(global_point.x() - x, 700)
        self.assertGreater(global_point.y() - y, 250)
        self.assertEqual(self.command('KEY', 'Ctrl+A')['reason_code'], 'KEYED')
        self.assertEqual(self.command('KEY', 'Backspace')['reason_code'], 'KEYED')
        accepted = []
        rejected = []
        self.folder.accepted.connect(lambda: accepted.append(True))
        self.folder.rejected.connect(lambda: rejected.append(True))
        target = self.budget.path / 'owned pointer path'
        target.mkdir()
        cmd = operator.validate_command(dict(schema=operator.SCHEMA_WINDOW_COMMAND, command_id='deskop-owned-offset-type', action='TYPE', window_title='Folder fixture', x=x, y=y, text=str(target)))
        for name in (operator.ACTIVE_NAME, operator.RESULT_NAME):
            (self.operator_root / name).unlink(missing_ok=True)
        operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(cmd))
        try:
            self.host._desk_start(cmd)
        except Exception as error:
            self.host._desk_finish(cmd, ok=False, **self.host._desk_failure_fields(error, 'COMMAND_START'))
        deadline = time.monotonic() + 7
        while self.host._desk_job is not None and time.monotonic() < deadline:
            QTest.qWait(16)
        self.assertIsNone(self.host._desk_job)
        result = json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))
        self.assertEqual(result['reason_code'], 'TYPED', f"offset TYPE failed: {result['reason_code']}; rejected={len(rejected)}")
        self.assertTrue(window.isVisible())
        self.assertEqual(field.property('text'), str(target))
        self.assertFalse(accepted)
        self.assertFalse(rejected)
        self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')
        self.assertEqual(getCppPointer(self.host._qml_root)[0], self.main_identity)
        self.budget.check_budget()

    def test_offset_folder_pointer_events_have_distinct_local_and_global_positions(self):
        from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF
        window = self.host._desk_dialog_window('Folder fixture')
        window.setPosition(QPoint(810, 340))
        QTest.qWait(20)
        self.command('KEY', 'Ctrl+L')
        field = window.activeFocusItem()
        point = field.mapToItem(window.contentItem(), QPointF(field.width() / 2, field.height() / 2))
        x, y = (round(point.x()), round(point.y()))
        expected = window.mapToGlobal(QPointF(x, y))
        rows = []

        class Events(QObject):

            def eventFilter(self, watched, event):
                if watched is window and event.type() in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
                    rows.append((event.type(), event.position(), event.globalPosition(), event.timestamp()))
                return False
        events = Events()
        window.installEventFilter(events)
        self.host._desk_bind_dialog(dict(window_title='Folder fixture', action='MOVE'))
        try:
            self.host._desk_send_move(x, y)
            QCoreApplication.sendPostedEvents(window, QEvent.MouseMove)
            self.host._desk_send_click(x, y, 'left', bound_window=window)
        finally:
            window.removeEventFilter(events)
            self.host._desk_release_dialog()
        self.assertEqual([row[0] for row in rows], [QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonRelease])
        for kind, local, glob, stamp in rows:
            self.assertEqual(local, QPointF(x, y))
            self.assertEqual(glob, expected)
            self.assertNotEqual(local, glob)
        self.assertGreater(rows[1][3], 0)
        self.assertGreater(rows[2][3], rows[1][3])
        self.assertTrue(window.isVisible())

    def _start_background(self):
        from PySide6.QtGui import QGuiApplication, QWindow
        self._background_window = self.host._desk_dialog_window('Folder fixture')
        other = QWindow()
        other.setTitle('Owned background input target')
        other.resize(120, 100)
        other.show()
        other.requestActivate()
        QTest.qWait(30)
        self._background_other = other
        self._background_stages = []
        self.assertFalse(self._background_window.isActive())

        def close_other():
            other.close()
            other.deleteLater()
            QTest.qWait(15)
        self.addCleanup(close_other)
        return self._background_window

    def _background_request(self, action, text='', x=0, y=0):
        from PySide6.QtGui import QGuiApplication
        from shiboken6 import isValid
        before = QGuiApplication.focusWindow()
        schema = operator.SCHEMA_DIALOG_NAVIGATION_COMMAND if action == 'KEY' and text in operator.DIALOG_NAVIGATION_KEYS else operator.SCHEMA_WINDOW_COMMAND
        cmd = operator.validate_command(dict(schema=schema, command_id='deskop-background-owned-' + str(len(self._background_stages)), action=action, text=text, x=x, y=y, window_title='Folder fixture'))
        for name in (operator.ACTIVE_NAME, operator.RESULT_NAME):
            (self.operator_root / name).unlink(missing_ok=True)
        operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(cmd))
        try:
            self.host._desk_start(cmd)
        except Exception as error:
            self.host._desk_finish(cmd, ok=False, **self.host._desk_failure_fields(error, 'COMMAND_START'))
        deadline = time.monotonic() + 7
        while self.host._desk_job is not None and time.monotonic() < deadline:
            QTest.qWait(16)
        self.assertIsNone(self.host._desk_job)
        result = json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))
        window = self._background_window
        self.assertTrue(isValid(window))
        self.assertFalse(window.isActive())
        self.assertIs(QGuiApplication.focusWindow(), before)
        self.assertTrue(self._background_other.isActive())
        self._background_stages.append(dict(action=action, reason=result['reason_code'], other_active=True, dialog_active=False))
        return result

    def test_full_background_folder(self):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QGuiApplication
        window = self._start_background()
        accepted = []
        self.folder.accepted.connect(lambda: accepted.append(self.folder.property('selectedFolder').toLocalFile()))
        before = QGuiApplication.keyboardModifiers()
        for key in ('Ctrl+L', 'Ctrl+A', 'Backspace'):
            self.assertEqual(self._background_request('KEY', key)['reason_code'], 'KEYED')
        field = self.host._desk_input_focus(window)
        self.assertIsNotNone(field)
        point = field.mapToItem(window.contentItem(), QPointF(field.width() / 2, field.height() / 2))
        parent = self.budget.path / 'parent'
        parent.mkdir()
        chosen = parent / 'chosen'
        chosen.mkdir()
        self.assertEqual(self._background_request('TYPE', str(parent), round(point.x()), round(point.y()))['reason_code'], 'TYPED')
        self.assertEqual(field.property('text'), str(parent))
        self.assertEqual(self._background_request('KEY', 'Enter')['reason_code'], 'KEYED')
        QTest.qWait(35)
        self.assertEqual(Path(self.folder.property('currentFolder').toLocalFile()), parent)
        self.assertFalse(field.isVisible())
        pending = [window.contentItem()]
        buttons = []
        seen = 0
        while pending:
            item = pending.pop()
            seen += 1
            self.assertLess(seen, 2048)
            if item.isVisible() and item.isEnabled() and (item.property('down') is not None) and (item.property('text') in ('Open', 'Öppna')):
                buttons.append(item)
            pending.extend(item.childItems())
        self.assertEqual(len(buttons), 1)
        button = buttons[0]
        point = button.mapToItem(window.contentItem(), QPointF(button.width() / 2, button.height() / 2))
        self.assertEqual(self._background_request('CLICK', '', round(point.x()), round(point.y()))['reason_code'], 'CLICKED')
        QTest.qWait(20)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(Path(accepted[0]), chosen)
        self.assertEqual(QGuiApplication.keyboardModifiers(), before)
        self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')

    def test_background_type_stops_on_local_focus_drift(self):
        from PySide6.QtCore import QPointF, QTimer
        window = self._start_background()
        self.assertTrue(self._background_request('KEY', 'Ctrl+L')['ok'])
        field = self.host._desk_input_focus(window)
        self._background_request('KEY', 'Ctrl+A')
        self._background_request('KEY', 'Backspace')
        content = self.host._desk_folder_parts(window)[2]
        timer = QTimer()
        timer.setInterval(5)

        def drift():
            if self.host._desk_job and self.host._desk_job.get('typing') and field.property('text'):
                content.forceActiveFocus()
                timer.stop()
        timer.timeout.connect(drift)
        point = field.mapToItem(window.contentItem(), QPointF(field.width() / 2, field.height() / 2))
        try:
            timer.start()
            result = self._background_request('TYPE', 'abcdefghijk', round(point.x()), round(point.y()))
        finally:
            timer.stop()
        self.assertEqual(result['reason_code'], 'DESKTOP_DIALOG_TARGET_INVALID')
        self.assertGreater(len(field.property('text')), 0)
        self.assertLess(len(field.property('text')), 11)
        self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')

    def test_background_type_preserves_busy_and_sensitive_guards(self):
        from PySide6.QtCore import QPointF, QTimer
        window = self._start_background()
        self.host.walletCaptureToken = lambda: -1
        self.assertEqual(self._background_request('KEY', 'Ctrl+L')['reason_code'], 'SENSITIVE_UI_ACTIVE')
        self.host.walletCaptureToken = lambda: 0
        self.host._gpt_tui_busy = lambda: True
        self.assertEqual(self._background_request('KEY', 'Ctrl+L')['reason_code'], 'BUSY')
        self.host._gpt_tui_busy = lambda: False
        self._background_request('KEY', 'Ctrl+L')
        field = self.host._desk_input_focus(window)
        self._background_request('KEY', 'Ctrl+A')
        self._background_request('KEY', 'Backspace')
        timer = QTimer()
        timer.setInterval(5)

        def protect():
            if self.host._desk_job and self.host._desk_job.get('typing') and field.property('text'):
                self.host.walletCaptureToken = lambda: -1
                timer.stop()
        timer.timeout.connect(protect)
        point = field.mapToItem(window.contentItem(), QPointF(field.width() / 2, field.height() / 2))
        try:
            timer.start()
            result = self._background_request('TYPE', 'abcdefghijk', round(point.x()), round(point.y()))
        finally:
            timer.stop()
            self.host.walletCaptureToken = lambda: 0
        self.assertEqual(result['reason_code'], 'SENSITIVE_UI_ACTIVE')
        self.assertGreater(len(field.property('text')), 0)
        self.assertLess(len(field.property('text')), 11)

    def test_background_scene_references_end_with_original_cpp_dialog(self):
        window = self._start_background()
        self._background_request('KEY', 'Ctrl+L')
        cache = self.host._desk_local_scene_cache
        self.assertGreater(len(cache['items']), 0)
        self.assertLessEqual(len(cache['items']), 2048)
        field = self.host._desk_input_focus(window)
        self.assertIs(self.host._desk_folder_parts(window)[1], field)
        self.assertLessEqual(len(cache['items']), 2048)

    def test_background_typing_stops_after_normal_picker_close_and_reopen(self):
        from PySide6.QtCore import QMetaObject, QPointF, QTimer
        from shiboken6 import isValid
        window = self._start_background()
        for reopen in (False, True):
            with self.subTest(reopen=reopen):
                if not window.isVisible():
                    QMetaObject.invokeMethod(self.folder, 'open')
                    QTest.qWait(20)
                    window = self.host._desk_dialog_window('Folder fixture')
                    self._background_window = window
                    self._background_other.requestActivate()
                    QTest.qWait(15)
                self._background_request('KEY', 'Ctrl+L')
                field = self.host._desk_input_focus(window)
                self._background_request('KEY', 'Ctrl+A')
                self._background_request('KEY', 'Backspace')
                timer = QTimer()
                timer.setInterval(5)
                prefix = []

                def replace():
                    if self.host._desk_job and self.host._desk_job.get('typing') and isValid(field) and field.property('text'):
                        prefix.append(len(field.property('text')))
                        timer.stop()
                        QMetaObject.invokeMethod(self.folder, 'close')
                        if reopen:
                            QMetaObject.invokeMethod(self.folder, 'open')
                            self._background_other.requestActivate()
                timer.timeout.connect(replace)
                point = field.mapToItem(window.contentItem(), QPointF(field.width() / 2, field.height() / 2))
                try:
                    timer.start()
                    result = self._background_request('TYPE', 'abcdefghijk', round(point.x()), round(point.y()))
                finally:
                    timer.stop()
                self.assertFalse(result['ok'])
                self.assertIn(result['reason_code'], ('DESKTOP_WINDOW_UNAVAILABLE', 'DESKTOP_WINDOW_CHANGED', 'DESKTOP_INPUT_TARGET_INVALID', 'DESKTOP_DIALOG_TARGET_INVALID'))
                self.assertEqual(len(prefix), 1)
                self.assertGreater(prefix[0], 0)
                self.assertLess(prefix[0], 11)

    def test_actual_snapshot_and_keys_survive_collection_between_commands(self):
        self.assertEqual(self.command('SNAPSHOT')['reason_code'],'OBSERVED')
        reference=weakref.ref(self.host._desk_dialog_window('Folder fixture'))
        # Do not accidentally retain the dialog in a test-local strong reference.
        for action,text in (('KEY','Ctrl+L'),('SNAPSHOT',''),('KEY','Ctrl+A')):
            gc.collect();QTest.qWait(15)
            self.assertIsNotNone(reference())
            self.assertTrue(isValid(reference()) and reference().isVisible())
            self.assertEqual(getCppPointer(self.host._qml_root)[0],self.main_identity)
            result=self.command(action,text)
            self.assertEqual(result['reason_code'],'OBSERVED' if action=='SNAPSHOT' else 'KEYED')
        gc.collect();QTest.qWait(15)
        self.assertTrue(reference().isVisible())
        self.assertTrue(self.host._qml_root.findChild(QObject,'realFolderDialog').property('visible'))
        pending=[reference().contentItem()];fields=[];seen=0
        while pending:
            item=pending.pop();seen+=1;self.assertLess(seen,2048)
            if item.isVisible() and item.property('selectedText') is not None:fields.append(item)
            pending.extend(item.childItems())
        self.assertEqual(len(fields),1)
        self.assertTrue(fields[0].property('text'))
        self.assertEqual(fields[0].property('selectedText'),fields[0].property('text'))
        self.assertLessEqual(len(self.host._desk_dialog_lifetimes),128)

    def test_retained_wrapper_does_not_replace_retired_or_unbound_target(self):
        self.command('SNAPSHOT');gc.collect();QTest.qWait(15)
        old=self.host._desk_dialog_window('Folder fixture')
        QMetaObject.invokeMethod(self.folder,'close');QTest.qWait(15)
        with self.assertRaisesRegex(RuntimeError,'DESKTOP_WINDOW_UNAVAILABLE'):
            self.host._desk_dialog_window('Folder fixture')
        QMetaObject.invokeMethod(self.folder,'open');QTest.qWait(35)
        current=self.host._desk_dialog_window('Folder fixture')
        self.assertTrue(current.isVisible())
        if current is not old:
            with self.assertRaisesRegex(RuntimeError,'DESKTOP_WINDOW_CHANGED'):
                self.host._desk_dialog_window('Folder fixture',old)
        self.host._desk_binding_category=lambda:'ROOT_DELETED'
        with self.assertRaisesRegex(RuntimeError,'DESKTOP_WINDOW_UNAVAILABLE'):
            self.host._desk_dialog_window('Folder fixture')

    def test_retention_bound_and_destroyed_window_release(self):
        windows=[]
        try:
            for _ in range(128):
                window=QQuickWindow();windows.append(window)
                self.host._desk_retain_dialog(window)
            self.assertEqual(len(self.host._desk_dialog_lifetimes),128)
            extra=QQuickWindow();windows.append(extra)
            with self.assertRaisesRegex(RuntimeError,'DESKTOP_WINDOW_UNAVAILABLE'):
                self.host._desk_retain_dialog(extra)
            self.assertEqual(len(self.host._desk_dialog_lifetimes),128)
            QMetaObject.invokeMethod(windows[0],'deleteLater');QTest.qWait(15)
            self.assertEqual(len(self.host._desk_dialog_lifetimes),127)
            self.host._desk_retain_dialog(extra)
            self.assertEqual(len(self.host._desk_dialog_lifetimes),128)
        finally:
            for window in windows:
                if isValid(window):QMetaObject.invokeMethod(window,'deleteLater')
            QTest.qWait(15)

    def test_host_teardown_releases_active_real_folder_window(self):
        other=LifetimeHost();other._qml_root=self.main
        # Keep a test-local reference for safe fixture teardown after the host
        # has died; the actual active Qt popup is retained only by that host map.
        window=other._desk_dialog_window('Folder fixture')
        self.assertTrue(window.isVisible())
        # The unchanged native-window lookup also probes the main popup scene.
        # Assert the exact two retained roles, rather than confusing the scene
        # anchor with a second native dialog or allowing arbitrary extra refs.
        scene=self.main.contentItem()
        retained=other._desk_dialog_lifetimes
        scene_key=getCppPointer(scene)[0];window_key=getCppPointer(window)[0]
        self.assertEqual(set(retained),{scene_key,window_key})
        self.assertIs(retained[scene_key],scene)
        self.assertIs(retained[window_key],window)
        self.assertTrue(all(isValid(item) for item in retained.values()))
        self.assertLessEqual(len(retained),128)
        self.assertIs(scene.parent(),self.main)
        self.assertIs(scene.window(),self.main)
        self.assertIs(window.transientParent(),self.main)
        self.assertIsNone(other._desk_resolved_popup)
        QMetaObject.invokeMethod(other,'deleteLater');QTest.qWait(15)
        self.assertFalse(isValid(other))
        self.assertFalse(other._desk_dialog_lifetimes)
        self.assertTrue(isValid(scene))
        self.assertIs(self.main.contentItem(),scene)
        self.assertIs(scene.window(),self.main)
        self.assertTrue(isValid(window) and window.isVisible())
        self.assertIs(window.transientParent(),self.main)
        self.host._desk_dialog_window('Folder fixture')

if __name__=='__main__':unittest.main()
