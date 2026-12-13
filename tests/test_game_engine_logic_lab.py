"""Exact arithmetic and bounded worker lifecycle, with no external GPU requirement."""
import threading
import unittest
from unittest.mock import patch

from backend.game_engine_logic_lab import BrowserGpuRuntime, LogicLabSession, config, prefix_add, ripple_add


class Circuits(unittest.TestCase):
    def test_browser_runtime_close_interrupts_startup_and_removes_only_owned_profile(self):
        import subprocess
        import sys
        import time
        real_popen = subprocess.Popen
        runtime = BrowserGpuRuntime(timeout_s=15)
        launched, errors, processes = threading.Event(), [], []
        folders = []
        def delayed_browser(_args, **kwargs):
            process = real_popen([sys.executable, '-B', '-c', 'import time;time.sleep(20)'],
                                **kwargs)
            processes.append(process)
            folders.append(runtime._scratch.path)
            launched.set()
            return process
        def open_runtime():
            try:
                runtime.open()
            except Exception as error:
                errors.append(str(error))
        with patch('backend.game_engine_logic_lab.browser_path', return_value=sys.executable), \
             patch('backend.game_engine_logic_lab.subprocess.Popen', side_effect=delayed_browser):
            thread = threading.Thread(target=open_runtime)
            try:
                thread.start()
                self.assertTrue(launched.wait(5))
                cleanup = runtime.close()
                thread.join(5)
                self.assertFalse(thread.is_alive())
                self.assertTrue(errors)
                self.assertTrue(cleanup['scratch_cleaned'])
                self.assertTrue(cleanup['browser_stopped'])
                self.assertFalse(folders[0].exists())
                self.assertIsNotNone(processes[0].poll())
                self.assertEqual(runtime.close(), cleanup)
                with self.assertRaisesRegex(RuntimeError, 'GPU_RUNTIME_CLOSED'):
                    runtime.open()
            finally:
                runtime.close()
                thread.join(5)

    def test_browser_runtime_failed_stop_keeps_ownership_for_cleanup_retry(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        from backend.test_artifact_budget import ArtifactBudget
        runtime = BrowserGpuRuntime()
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as outer:
            scratch = ArtifactBudget(outer.path).__enter__()
            runtime._scratch = scratch
            process = Mock()
            process.poll.return_value = None
            runtime._process = process
            with patch('backend.platform_support.terminate_process_tree', side_effect=OSError()):
                failed = runtime.close()
            self.assertFalse(failed['scratch_cleaned'])
            self.assertFalse(failed['browser_stopped'])
            self.assertIs(runtime._process, process)
            self.assertIs(runtime._scratch, scratch)
            self.assertTrue(scratch.path.exists())
            process.poll.return_value = 0
            cleanup = runtime.close()
            self.assertTrue(cleanup['scratch_cleaned'])
            self.assertTrue(cleanup['browser_stopped'])
            self.assertNotIn('cleanup_error', cleanup)
            self.assertFalse(scratch.path.exists())

    def test_browser_runtime_retries_transient_profile_deletion_failure(self):
        import tempfile
        from pathlib import Path
        from backend.test_artifact_budget import ArtifactBudget
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as outer:
            scratch = ArtifactBudget(outer.path).__enter__()
            runtime = BrowserGpuRuntime()
            runtime._scratch = scratch
            try:
                with patch.object(scratch, '_cleanup', side_effect=PermissionError('owned test failure')):
                    failed = runtime.close()
                self.assertFalse(failed['scratch_cleaned'])
                self.assertIs(runtime._scratch, scratch)
                self.assertTrue(scratch.path.exists())
                cleaned = runtime.close()
                self.assertTrue(cleaned['scratch_cleaned'])
                self.assertNotIn('cleanup_error', cleaned)
                self.assertFalse(scratch.path.exists())
                self.assertEqual(runtime.close(), cleaned)
            finally:
                runtime.close()

    def test_final_budget_failure_does_not_hide_successful_profile_cleanup(self):
        import tempfile
        from pathlib import Path
        from backend.test_artifact_budget import ArtifactBudget
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as outer:
            scratch = ArtifactBudget(outer.path).__enter__()
            runtime = BrowserGpuRuntime()
            runtime._scratch = scratch
            with patch.object(scratch, 'check_budget', side_effect=OSError('injected final check failure')):
                cleaned = runtime.close()
            self.assertTrue(cleaned['scratch_cleaned'])
            self.assertTrue(cleaned['budget_check_failed'])
            self.assertNotIn('cleanup_error', cleaned)
            self.assertFalse(scratch.path.exists())
            self.assertEqual(runtime.close(), cleaned)

    def test_exhaustive_small_word_truth_tables(self):
        for width in range(1, 9):
            modulus = 1 << width
            for a in range(modulus):
                for b in range(modulus):
                    expected = (a + b) % modulus
                    self.assertEqual(ripple_add(a, b, width), expected)
                    self.assertEqual(prefix_add(a, b, width), expected)

    def test_u32_long_carries_and_random_inputs(self):
        import random
        rng = random.Random(20261203)
        pairs = [(2**bit - 1, 1) for bit in range(1, 33)]
        pairs += [(rng.getrandbits(32), rng.getrandbits(32)) for _ in range(4096)]
        for a, b in pairs:
            expected = (a + b) & 0xffffffff
            self.assertEqual(ripple_add(a, b), expected)
            self.assertEqual(prefix_add(a, b), expected)

    def test_resource_limits_reject_unbounded_requests(self):
        for values in [(0, 16, 5), (257, 16, 5), (2**22, 16, 5),
                       (256, 129, 5), (256, 16, 10), (True, 16, 5)]:
            with self.assertRaises(ValueError):
                config(*values)
        self.assertEqual(config(262144, 128, 8)['rounds'], 128)

    def test_session_single_admission_cancellation_and_result_copy(self):
        entered, released = threading.Event(), threading.Event()
        def fake_run(*args, **kwargs):
            entered.set()
            released.wait(2)
            return 0, b'{"status":"PASS","results":{"native":{}}}', b'', 'NONE'
        session = LogicLabSession()
        with patch('backend.platform_process.run_bounded', side_effect=fake_run) as runner:
            self.assertEqual(session.start()['status'], 'RUNNING')
            self.assertTrue(entered.wait(2))
            self.assertEqual(session.start()['status'], 'RUNNING')
            self.assertEqual(runner.call_count, 1)
            released.set()
            session.close()
        result = session.status()
        self.assertEqual(result['status'], 'PASS')
        result['result']['results']['native']['changed'] = True
        self.assertNotIn('changed', session.status()['result']['results']['native'])
        self.assertEqual(session.start()['status'], 'ERROR')
        self.assertTrue(session._cancel.is_set())

    def test_cancel_keeps_lab_open_and_observes_completed_work(self):
        entered = threading.Event()
        def fake_run(*args, **kwargs):
            entered.set()
            self.assertTrue(kwargs['cancelled'].__self__.wait(2))
            return 1, b'', b'', 'CANCELLED'
        session = LogicLabSession()
        self.assertEqual(session.cancel()['status'], 'IDLE')
        with patch('backend.platform_process.run_bounded', side_effect=fake_run):
            session.start()
            self.assertTrue(entered.wait(2))
            session.cancel()
            session._thread.join(timeout=3)
        self.assertEqual(session.status()['status'], 'ERROR')
        self.assertIn('CANCELLED', session.status()['error'])
        self.assertFalse(session._closed)
        with patch('backend.platform_process.run_bounded', return_value=(0, b'{"status":"PASS"}', b'', 'NONE')):
            session.start()
            session._thread.join(timeout=3)
        self.assertEqual(session.cancel()['status'], 'PASS')
        session.close()

    def test_controller_cleans_child_scratch_after_real_process_cancellation(self):
        import sys
        import time
        from pathlib import Path
        from backend.platform_process import run_bounded as real_run
        folders = []
        session = LogicLabSession()
        def child_probe(_command, **kwargs):
            folders.append(Path(kwargs['env']['TMP']))
            code = ('import tempfile,time; from pathlib import Path; '
                'p=Path(tempfile.gettempdir())/"owned-child-profile"; p.mkdir(); '
                '(p/"ready").write_bytes(b"probe"); time.sleep(20)')
            return real_run([sys.executable, '-B', '-c', code], **kwargs)
        with patch('backend.platform_process.run_bounded', side_effect=child_probe):
            try:
                session.start()
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if folders and (folders[0] / 'owned-child-profile/ready').is_file():
                        break
                    time.sleep(.01)
                self.assertTrue(folders and (folders[0] / 'owned-child-profile/ready').is_file())
                session.cancel()
                session._thread.join(timeout=8)
            finally:
                session.close()
        self.assertFalse(session._thread.is_alive())
        self.assertFalse(folders[0].exists())
        self.assertTrue(session.status()['controller_scratch_cleaned'])
        self.assertEqual(session.status()['controller_scratch_bytes_reclaimed'], 5)

    def test_qml_panel_only_starts_on_request_and_stops_hidden_polling(self):
        import json
        import os
        from pathlib import Path
        import tempfile
        from backend.test_artifact_budget import ArtifactBudget
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        os.environ.setdefault('QT_QUICK_BACKEND', 'software')
        os.environ.setdefault('QML_DISABLE_DISK_CACHE', '1')
        from PySide6.QtCore import QObject, QUrl, Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtTest import QTest
        from shiboken6 import delete

        class Host(QObject):
            calls = 0
            starts = 0
            value = {'status': 'IDLE'}
            @Slot(result=str)
            def gameEngineLogicLabStatus(self):
                self.calls += 1
                return json.dumps(self.value)
            @Slot(result=str)
            def gameEngineLogicLabStart(self):
                self.starts += 1
                self.value = {'status': 'RUNNING'}
                return json.dumps(self.value)
            @Slot(result=str)
            def gameEngineRelationsLabStart(self):
                return self.gameEngineLogicLabStart()

        app = QGuiApplication.instance() or QGuiApplication([])
        type(self)._qt_app = app
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            engine = QQmlEngine()
            host = Host()
            component = QQmlComponent(engine, QUrl.fromLocalFile(str(
                Path(__file__).resolve().parents[1] / 'qml/components/GameEngineLogicLab.qml')))
            self.assertTrue(component.isReady(), [e.toString() for e in component.errors()])
            panel = component.createWithInitialProperties({'surfaceHost': host, 'experiment': 'relations',
                                                           'width': 360, 'height': 600})
            if panel is not None:
                QQmlEngine.setObjectOwnership(panel, QQmlEngine.ObjectOwnership.CppOwnership)
                panel.setParent(engine)
            try:
                self.assertIsNotNone(panel, [e.toString() for e in component.errors()])
                self.assertEqual(host.starts, 0)
                panel.start()
                self.assertEqual(host.starts, 1)
                QTest.qWait(550)
                self.assertGreaterEqual(host.calls, 2)
                panel.setProperty('paneLive', False)
                calls = host.calls
                QTest.qWait(550)
                self.assertEqual(host.calls, calls)
                host.value = {'status': 'UNAVAILABLE', 'error': 'No adapter'}
                panel.setProperty('paneLive', True)
                self.assertEqual(panel.property('runStatus'), 'UNAVAILABLE')
                panel.setProperty('width', 960)
                self.assertTrue(panel.property('bridgeReady'))
                panel.accept(json.dumps({'status': 'PASS', 'experiment': 'relations',
                    'result': {'schema': 'gg.game-engine.relations-lab.v1', 'cases': []}}))
                panel.setProperty('experiment', 'addition')
                self.assertEqual(panel.property('runStatus'), 'IDLE')
                self.assertFalse(panel.property('hasResults'))
                panel.setProperty('experiment', 'relations')
                self.assertEqual(panel.property('runStatus'), 'PASS')
            finally:
                panel.setProperty('paneLive', False)
                panel.setProperty('surfaceHost', None)
                delete(component)
                delete(engine)
                app.processEvents()
            scratch.check_budget()


if __name__ == '__main__':
    unittest.main()
