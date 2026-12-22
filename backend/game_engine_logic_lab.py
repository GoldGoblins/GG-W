"""Bounded virtual-circuit experiment using an installed Chromium GPU backend.

Run with the application's Python: python -B -m backend.game_engine_logic_lab.
GAME ENGINE hosts the controls. Qt WebEngine is also available as a probe.
No renderer replacement, package installation, model loading or remote content.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
SHADER_LAB = PROJECT / 'qml/components/engine/LogicLab.js'
HYPERSPACE_MINING = PROJECT / 'qml/components/engine/RelationCloudMiningKernel.js'
MASK = (1 << 32) - 1


def ripple_add(a: int, b: int, width: int = 32) -> int:
    """Literal binary full-adder chain, with sum-only output."""
    if not 1 <= width <= 32:
        raise ValueError('width must be 1..32')
    carry = result = 0
    for bit in range(width):
        x, y = (a >> bit) & 1, (b >> bit) & 1
        result |= (x ^ y ^ carry) << bit
        carry = (x & y) | ((x ^ y) & carry)
    return result


def prefix_add(a: int, b: int, width: int = 32) -> int:
    """Carry generate/propagate relations composed at doubling distances.

    This is established parallel-prefix addition, not a new physical device.
    """
    if not 1 <= width <= 32:
        raise ValueError('width must be 1..32')
    mask = (1 << width) - 1
    p0 = (a ^ b) & mask
    p, g = p0, (a & b) & mask
    distance = 1
    while distance < width:
        g = (g | (p & (g << distance))) & mask
        p = (p & (p << distance)) & mask
        distance <<= 1
    return (p0 ^ (g << 1)) & mask


def config(count: int, rounds: int, trials: int) -> dict:
    if type(count) is not int or count < 256 or count > 1_048_576 or count % 256:
        raise ValueError('count must be a multiple of 256 in 256..1048576')
    if type(rounds) is not int or not 1 <= rounds <= 128:
        raise ValueError('rounds must be 1..128')
    if type(trials) is not int or not 3 <= trials <= 9:
        raise ValueError('trials must be 3..9')
    return dict(count=count, rounds=rounds, trials=trials)


def run_gpu(settings: dict, timeout_s: int = 90) -> dict:
    from PySide6.QtCore import QCoreApplication, QTimer, QUrl
    from PySide6.QtWidgets import QApplication
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings

    if QCoreApplication.instance() is not None:
        raise RuntimeError('Run the lab in a separate process, not the live application')
    app = QApplication(['gg-logic-lab'])
    result = {}
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        profile = QWebEngineProfile(app)  # unnamed = off the record
        profile.setCachePath(str(scratch.path / 'cache'))
        profile.setPersistentStoragePath(str(scratch.path / 'storage'))
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)

        class Page(QWebEnginePage):
            def javaScriptConsoleMessage(self, level, message, line, source):
                marker = 'GG_LOGIC_LAB_RESULT:'
                if message.startswith(marker):
                    try:
                        payload = json.loads(message[len(marker):])
                        if isinstance(payload, dict):
                            result.update(payload)
                    except (ValueError, TypeError):
                        result.update(status='ERROR', error='Invalid lab result')
                    app.quit()

            def acceptNavigationRequest(self, url, kind, is_main):
                return url.scheme() in {'data', 'about'} or url.host() == 'gg-logic.invalid'

        page = Page(profile, app)
        page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        page.permissionRequested.connect(lambda permission: permission.deny())
        source = SHADER_LAB.read_text(encoding='utf-8')
        html = ('<!doctype html><meta charset="utf-8">'
                '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
                'script-src \'unsafe-inline\'; connect-src \'none\'">'
                '<script>window.ggLogicLabConfig=' + json.dumps(settings) + ';\n' + source + '</script>')
        page.setHtml(html, QUrl('https://gg-logic.invalid/'))
        timer = QTimer(app)
        timer.setSingleShot(True)
        def timeout():
            result.update(status='ERROR', error='GPU experiment timed out')
            page.triggerAction(QWebEnginePage.WebAction.Stop)
            app.quit()
        timer.timeout.connect(timeout)
        timer.start(timeout_s * 1000)
        app.exec()
        timer.stop()
        from shiboken6 import delete
        delete(page)
        delete(profile)
        app.processEvents()
        scratch.check_budget()
    if 'status' not in result:
        result.update(status='ERROR', error='No result')
    result['scratch_cleaned'] = not scratch.path.exists()
    return result


def browser_path() -> str | None:
    candidates = [
        Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) / 'Google/Chrome/Application/chrome.exe',
        Path(os.environ.get('PROGRAMFILES(X86)', 'C:/Program Files (x86)')) / 'Microsoft/Edge/Application/msedge.exe',
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    for name in ('google-chrome', 'chromium', 'chromium-browser', 'microsoft-edge'):
        if found := shutil.which(name):
            return found
    return None


class BrowserGpuRuntime:
    """Owned local compute page; its caller bounds session lifetime and admission.

    One evaluator may use the page at a time. close() may interrupt that evaluator
    from another thread: it shuts the socket and kills only this owned browser
    tree before removing its temporary profile. No input/output is logged.
    """
    def __init__(self, timeout_s=90, *, script_path=SHADER_LAB):
        self.timeout_s = timeout_s
        self.script_path = Path(script_path)
        self.runtime = ''
        self._lock = threading.RLock()
        self._evaluation = threading.Lock()
        self._closing = threading.Lock()
        self._closed = threading.Event()
        self._scratch = self._process = self._connection = None
        self._ready = False
        self._next_id = 0
        self._cleanup = {'scratch_cleaned': True, 'scratch_bytes_before_cleanup': 0,
                         'browser_stopped': True}

    def _check_open(self):
        if self._closed.is_set():
            raise RuntimeError('GPU_RUNTIME_CLOSED')

    def _call(self, method, params=None):
        self._check_open()
        connection = self._connection
        if connection is None:
            raise RuntimeError('GPU_RUNTIME_NOT_READY')
        self._next_id += 1
        request_id = self._next_id
        connection.send(json.dumps(dict(id=request_id, method=method, params=params or {})))
        deadline = time.monotonic() + self.timeout_s
        while True:
            self._check_open()
            if time.monotonic() > deadline:
                raise RuntimeError('GPU_BROWSER_PROTOCOL_TIMEOUT')
            raw = connection.recv()
            if not isinstance(raw, (str, bytes)) or len(raw) > 1024 * 1024:
                raise RuntimeError('GPU_BROWSER_PROTOCOL_SIZE_INVALID')
            message = json.loads(raw)
            if message.get('id') == request_id:
                if 'error' in message:
                    raise RuntimeError('GPU_BROWSER_PROTOCOL_FAILED')
                return message.get('result', {})

    def open(self):
        import urllib.request
        import websocket
        with self._evaluation:
            self._check_open()
            if self._ready:
                return self
            browser = browser_path()
            if browser is None:
                raise RuntimeError('GPU_BROWSER_UNAVAILABLE')
            try:
                # Resource publication is atomic with respect to close(). Slow
                # startup/polling is deliberately outside this lifecycle lock.
                with self._lock:
                    self._check_open()
                    self._scratch = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
                    scratch = self._scratch.__enter__()
                    profile = scratch.path / 'browser'
                    page_file = scratch.path / 'lab.html'
                    # The pinned Aquarius Softspace module runs only in its
                    # dedicated offline compute page. No remote script sources.
                    wasm = " 'wasm-unsafe-eval'" if self.script_path == HYPERSPACE_MINING else ""
                    page_file.write_text('<!doctype html><meta charset="utf-8">'
                        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
                        f'script-src \'unsafe-inline\'{wasm}; connect-src \'none\'">', encoding='utf-8')
                    self._process = subprocess.Popen([
                        browser, '--headless=new', '--remote-debugging-address=127.0.0.1',
                        '--remote-debugging-port=0', '--no-first-run', '--no-default-browser-check',
                        '--disable-background-networking', '--disable-component-update', '--disable-sync',
                        '--disable-extensions', '--disk-cache-size=1048576',
                        *(['--disable-gpu-shader-disk-cache', '--disable-application-cache',
                           '--disable-cache'] if self.script_path == HYPERSPACE_MINING else []),
                        '--user-data-dir=' + str(profile), 'about:blank',
                    ], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                        start_new_session=os.name != 'nt')
                    process = self._process
                port_file = profile / 'DevToolsActivePort'
                deadline = time.monotonic() + min(self.timeout_s, 15)
                while not port_file.is_file():
                    self._check_open()
                    if process.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError('GPU_BROWSER_START_FAILED')
                    time.sleep(.05)
                self._check_open()
                port = int(port_file.read_text(encoding='utf-8').splitlines()[0])
                if not 1 <= port <= 65535:
                    raise RuntimeError('GPU_BROWSER_PORT_INVALID')
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(f'http://127.0.0.1:{port}/json/list', timeout=5) as response:
                    targets = json.loads(response.read(1024 * 1024))
                target = next(row for row in targets if row.get('type') == 'page')
                address = target['webSocketDebuggerUrl']
                if not address.startswith(f'ws://127.0.0.1:{port}/'):
                    raise RuntimeError('GPU_BROWSER_ADDRESS_INVALID')
                connection = websocket.create_connection(address, timeout=self.timeout_s,
                    suppress_origin=True, http_no_proxy=['127.0.0.1', 'localhost'])
                with self._lock:
                    if self._closed.is_set():
                        connection.close()
                        self._check_open()
                    self._connection = connection
                self.runtime = self._call('Browser.getVersion').get('product', 'Chromium')
                self._call('Page.enable')
                self._call('Page.navigate', dict(url=page_file.as_uri()))
                deadline = time.monotonic() + 10
                while True:
                    ready = self._call('Runtime.evaluate', dict(expression=
                        'document.readyState === "complete" && location.href === '
                        + json.dumps(page_file.as_uri()), returnByValue=True))
                    if ready.get('result', {}).get('value') is True:
                        break
                    if time.monotonic() >= deadline:
                        raise RuntimeError('GPU_COMPUTE_PAGE_NOT_READY')
                    time.sleep(.05)
                self._ready = True
                scratch.check_budget()
                return self
            except BaseException:
                self.close()
                raise

    def _program_source(self):
        return self.script_path.read_text(encoding="utf-8")

    def _check_scratch(self, result):
        result['scratch_bytes_retained'] = self._scratch.check_budget()['artifact_bytes']

    def evaluate(self, settings):
        with self._evaluation:
            self._check_open()
            if not self._ready:
                raise RuntimeError('GPU_RUNTIME_NOT_READY')
            expression = ('window.ggLogicLabResult=null;window.ggLogicLabConfig='
                + json.dumps(settings, ensure_ascii=True) + ';\n'
                + self._program_source())
            executed = self._call('Runtime.evaluate', dict(expression=expression, awaitPromise=True,
                returnByValue=True, timeout=self.timeout_s * 1000))
            if 'exceptionDetails' in executed:
                raise RuntimeError('GPU_COMPUTE_JAVASCRIPT_FAILED')
            result_expression = 'window.ggLogicLabResult'
            if self.script_path == HYPERSPACE_MINING:
                result_expression = '(()=>{const r=window.ggLogicLabResult;window.ggLogicLabResult=null;return r})()'
            value = self._call('Runtime.evaluate', dict(expression=result_expression, returnByValue=True))
            result = value.get('result', {}).get('value')
            if not isinstance(result, dict):
                raise RuntimeError('GPU_STRUCTURED_RESULT_MISSING')
            result['runtime'] = self.runtime
            self._check_open()
            with self._lock:
                self._check_open()
                self._check_scratch(result)
            return result

    def close(self):
        with self._closing:
            with self._lock:
                self._closed.set()
                connection, process, scratch = self._connection, self._process, self._scratch
                self._connection = self._process = self._scratch = None
                self._ready = False
            if process is not None or scratch is not None:
                self._cleanup.pop('cleanup_error', None)
            if connection is not None:
                try:
                    connection.shutdown()
                except Exception:
                    pass
                try:
                    connection.close(timeout=0)
                except Exception:
                    pass
            if process is not None:
                from backend.platform_support import terminate_process_tree
                try:
                    if process.poll() is None:
                        terminate_process_tree(process.pid, force=True)
                    process.wait(timeout=10)
                    self._cleanup['browser_stopped'] = True
                except Exception:
                    # Preserve ownership for a later safe retry. Deleting a
                    # live browser's profile would lose cleanup accountability.
                    with self._lock:
                        self._process, self._scratch = process, scratch
                    self._cleanup['browser_stopped'] = False
                    self._cleanup['scratch_cleaned'] = False
                    self._cleanup['cleanup_error'] = 'GPU_BROWSER_STOP_FAILED'
                    return dict(self._cleanup)
            if scratch is not None:
                try:
                    self._cleanup['scratch_bytes_before_cleanup'] = scratch.check_budget()['artifact_bytes']
                except Exception:
                    self._cleanup['budget_check_failed'] = True
                    self._cleanup['cleanup_error'] = 'GPU_SCRATCH_CHECK_FAILED'
                try:
                    scratch.__exit__(None, None, None)
                except Exception:
                    self._cleanup['cleanup_error'] = 'GPU_SCRATCH_CLEANUP_FAILED'
                self._cleanup['scratch_cleaned'] = not scratch.path.exists()
                if not self._cleanup['scratch_cleaned']:
                    # Preserve the owned budget after a transient filesystem
                    # failure so an explicit release can retry this same root.
                    with self._lock:
                        self._scratch = scratch
                else:
                    # A final budget check can raise after removal succeeded.
                    # Preserve that failed-check fact without claiming that a
                    # removed profile is still waiting for cleanup.
                    if self._cleanup.get('cleanup_error'):
                        self._cleanup['budget_check_failed'] = True
                        self._cleanup.pop('cleanup_error', None)
            return dict(self._cleanup)

    def __enter__(self):
        return self.open()

    def __exit__(self, *_args):
        self.close()


def run_browser_gpu(settings: dict, timeout_s: int = 90, *, script_path: Path = SHADER_LAB) -> dict:
    """One finite job using the same owned runtime as resident cloud sessions."""
    if browser_path() is None:
        return dict(status='UNAVAILABLE', error='No installed Chromium browser')
    runtime = BrowserGpuRuntime(timeout_s=timeout_s, script_path=script_path)
    try:
        runtime.open()
        result = runtime.evaluate(settings)
    finally:
        cleanup = runtime.close()
    result.update(cleanup)
    if 'residentAfterProgram' in result:
        result['residentAfterProgram'] = False
    if 'residentAfterJob' in result:
        result['residentAfterJob'] = False
    return result


class LogicLabSession:
    """One finite compute experiment per host, started explicitly from GAME ENGINE."""
    def __init__(self):
        import threading
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread = None
        self._closed = False
        self._state = dict(status='IDLE')

    def status(self):
        import copy
        with self._lock:
            return copy.deepcopy(self._state)

    def start(self, experiment='addition'):
        import threading
        with self._lock:
            if experiment not in {'addition', 'relations'}:
                return dict(status='ERROR', error='Unknown logic experiment')
            if self._closed:
                return dict(status='ERROR', error='Logic lab is closed')
            if self._state['status'] == 'RUNNING':
                return dict(self._state)
            self._cancel.clear()
            self._state = dict(status='RUNNING', experiment=experiment)
            self._thread = threading.Thread(target=self._run, args=(experiment,), daemon=True, name='gg-logic-lab')
            self._thread.start()
            return dict(self._state)

    def _run(self, experiment='addition'):
        from backend.platform_process import run_bounded
        try:
            command = [sys.executable, '-B', '-m']
            if experiment == 'relations':
                command += ['backend.game_engine_relations_lab']
            else:
                command += ['backend.game_engine_logic_lab', '--count', '262144', '--rounds', '128', '--trials', '8']
            # The surviving controller owns the outer scratch directory. A
            # cancelled/terminated worker cannot bypass its parent's cleanup.
            with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
                code, out, _err, trigger = run_bounded(command, cwd=PROJECT, timeout=110,
                    env={'TEMP': str(scratch.path), 'TMP': str(scratch.path), 'TMPDIR': str(scratch.path),
                         'PATH': os.environ.get('PATH', os.defpath), 'PYTHONDONTWRITEBYTECODE': '1'},
                    max_output_bytes=65_536, cancelled=self._cancel.is_set)
                reclaimed = scratch.check_budget()['artifact_bytes']
            if trigger != 'NONE':
                state = dict(status='ERROR', error='Compute worker: ' + trigger)
            else:
                result = json.loads(out.decode('utf-8'))
                if not isinstance(result, dict) or result.get('status') not in {'PASS', 'PARTIAL', 'ERROR', 'UNAVAILABLE', 'SOFTWARE_ONLY'}:
                    raise ValueError('Invalid compute worker result')
                state = dict(status=result['status'], result=result)
                if result.get('error'):
                    state['error'] = result['error']
                if code and result['status'] == 'PASS':
                    state = dict(status='ERROR', error='Compute worker exited unsuccessfully')
            state['controller_scratch_cleaned'] = not scratch.path.exists()
            state['controller_scratch_bytes_reclaimed'] = reclaimed
        except Exception as exc:
            state = dict(status='ERROR', error=str(exc)[:300])
        state['experiment'] = experiment
        with self._lock:
            self._state = state

    def close(self):
        with self._lock:
            self._closed = True
            self._cancel.set()
            thread = self._thread
        if thread is not None:
            thread.join(timeout=5)

    def cancel(self):
        """Cancel this worker without closing the lab to later explicit runs."""
        with self._lock:
            if self._state['status'] == 'RUNNING':
                self._cancel.set()
            return dict(self._state)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=262_144)
    parser.add_argument('--rounds', type=int, default=128)
    parser.add_argument('--trials', type=int, default=8)
    parser.add_argument('--backend', choices=('chromium', 'qt'), default='chromium')
    args = parser.parse_args(argv)
    try:
        settings = config(args.count, args.rounds, args.trials)
        result = (run_gpu if args.backend == 'qt' else run_browser_gpu)(settings)
    except Exception as exc:
        result = dict(status='ERROR', error=str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get('status') == 'PASS' else 2


if __name__ == '__main__':
    sys.exit(main())
