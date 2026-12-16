"""Real isolated Qt/WebView2 tab lifetime and ordinary-session integration."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))


@unittest.skipUnless(os.name == 'nt', 'Installed Windows browser integration')
class WebWorkspaceRetentionTests(unittest.TestCase):
    def run_probe(self, scenario):
        from backend.platform_process import run_bounded
        from backend.test_artifact_budget import ArtifactBudget
        from backend.windows_webview import available, extension_directory, LIBRARY_PATH
        if not available():
            self.skipTest('Installed filtered native browser unavailable')
        with tempfile.TemporaryDirectory(prefix='gg-web-retention-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                env = {'GG_RETENTION_ROOT': str(budget.path),
                    'GG_DESKTOP_STATE_ROOT': str(budget.path / 'state'),
                    'GG_DESKTOP_DATA_ROOT': str(budget.path / 'data'),
                    'GG_USER_CODEX_HOME': str(budget.path / 'codex'),
                    'GG_WEBVIEW_LIBRARY': str(LIBRARY_PATH),
                    'GG_WEB_BLOCKER_PATH': str(extension_directory()),
                    'QT_QPA_PLATFORM': 'offscreen' if scenario == 'lab-panels' else 'windows',
                    'QT_QUICK_CONTROLS_STYLE': 'Basic',
                    'QML_DISABLE_DISK_CACHE': '1', 'PYTHONUTF8': '1',
                    'TEMP': str(budget.path), 'TMP': str(budget.path)}
                code, out, err, reason = run_bounded(
                    [sys.executable, '-X', 'utf8', '-B', str(Path(__file__).resolve()), scenario],
                    cwd=PROJECT, env=env, timeout=55, max_output_bytes=96 * 1024)
                detail = (out + b'\n' + err).decode('utf-8', 'replace')
                self.assertEqual(reason, 'NONE', detail)
                self.assertEqual(code, 0, detail)
                self.assertIn('WEB_RETENTION_PASS ' + scenario, detail)
                budget.check_budget()

    def test_native_document_scroll_form_history_and_two_pane_bound(self):
        self.run_probe('native')

    def test_late_restore_transient_filter_recovery_notice_and_close_flush(self):
        self.run_probe('session')

    def test_empty_recovered_session_keeps_default_blank_and_shows_recovery(self):
        self.run_probe('empty')

    def test_late_host_attach_preserves_tabs_opened_by_user(self):
        self.run_probe('early')

    def test_native_web_layout_keeps_the_same_pane_beside_a_floating_lab(self):
        self.run_probe('lab-panels')


def probe(scenario):
    import time
    from backend.native_webview import initialize_native_webview
    from backend.web_session import WebSessionStore, url_allowed
    initialize_native_webview()
    from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtWidgets import QApplication

    scratch = Path(os.environ['GG_RETENTION_ROOT'])
    store = WebSessionStore(scratch / 'session.json')
    app = QApplication([])
    engine = QQmlEngine()
    warnings = []
    engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))

    class Bridge(QObject):
        webOperatorCancelled = Signal(str, str)
        chatTerminalOutput = Signal(str, str)
        nativeWebViewReady = Property(bool, lambda _: True, constant=True)
        nativeWebFilteringReady = Property(bool, lambda _: True, constant=True)
        reports = []
        @Slot(result=str)
        def listSiteFiles(self): return '[]'
        @Slot(result=bool)
        def ensureWebEngine(self): return True
        @Slot(str, result=bool)
        def startChatTerminal(self, identity): return True
        @Slot(result=str)
        def webProfilePath(self): return str(scratch / 'qt-profile')
        @Slot(result=str)
        def webSessionRead(self): return json.dumps(store.read())
        @Slot(str, result=str)
        def webSessionSave(self, payload): return json.dumps(store.save(payload))
        @Slot(str, result=bool)
        def webSessionUrlAllowed(self, url): return url_allowed(url)
        @Slot(str, result=str)
        def normalizeBrowseUrl(self, value): return value
        @Slot(str, result=str)
        def webOperatorReport(self, payload):
            value = json.loads(payload)
            self.reports.append(value)
            return json.dumps({'command_id': value['command_id'], 'state': 'COMPLETED'})
    bridge = Bridge()
    window_component = QQmlComponent(engine)
    window_source = '''import QtQuick; import QtQuick.Window
Window {
    width: 1050; height: 760; visible: true
    property var surfaceHost: null
    property bool walletOpen: false
    property bool settingsOpen: false
    property bool commandPaletteOpen: false
    property bool shellLoading: false
    property real deskX: -30
    property real deskY: -30
    function setDeskCursor(item,x,y,shape) {}
}'''
    if scenario == 'lab-panels':
        from tests.test_floating_panel_focus import main_function, MAIN_PATH
        window_source = ('import "' + (PROJECT / 'qml/components').as_uri() + '" as GG\n'
                         + window_source[:-1] + '''
    readonly property Item floatingPanelLayer: contentItem
    GG.LabFloatingPanel {
        objectName: "labPanel"; title: "Model"
        savedX: 0; savedY: 0; panelWidth: 620; panelHeight: 760
    }
''' + main_function(MAIN_PATH.read_text(encoding="utf-8"), "nativeWebArea") + '\n}')
    window_component.setData(window_source.encode('utf-8'), QUrl.fromLocalFile(str(scratch / 'window.qml')))
    window = window_component.create()
    assert window is not None, [row.toString() for row in window_component.errors()]
    workspace_path = PROJECT / 'qml/components/WorkspaceSurface.qml'
    workspace_component = QQmlComponent(engine)
    source = workspace_path.read_text(encoding='utf-8')
    if scenario != 'native':
        controlled = '''Component {
id: controlledWebPane
Item {
    property bool useNativeBrowser: true
    property bool siteOnly: false
    property bool keepPopupActive: false
    property url pageUrl: "about:blank"
    property bool wantEngine: false
    property bool blockerAvailable: false
    property string loadState: "PASS"
    property var nativePopupOpener: null
    signal navigated(string href)
    signal openNewTab(string href)
    signal popupViewReady(var view)
    signal nativePopupRequested(var opener)
    signal nativePopupClosed()
    signal titled(string title)
    function haltEngine() {}
    function liveEngine() { return this }
    function currentHref() { return String(pageUrl) }
    function takeView(view) {}
}}
'''
        source = source.replace('    ListModel {\n        id: workspaceObjects', controlled + '    ListModel {\n        id: workspaceObjects')
        source = source.replace('source: active ? root.webPaneSource : ""', 'sourceComponent: controlledWebPane')
    workspace_component.setData(source.encode('utf-8'), QUrl.fromLocalFile(str(workspace_path)))
    until = time.monotonic() + 10
    while workspace_component.isLoading() and time.monotonic() < until:
        app.processEvents()
        time.sleep(.001)
    workspace = workspace_component.createWithInitialProperties({'parent': window.contentItem(), 'width': 1050, 'height': 760})
    assert workspace is not None, [row.toString() for row in workspace_component.errors()]
    engine.globalObject().setProperty('workspace', engine.newQObject(workspace))

    def pump(seconds=.03):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            app.processEvents()
            time.sleep(.001)

    def js(source):
        value = engine.evaluate(source)
        assert not value.isError(), value.toString()
        return value.toVariant()

    def call(name, *args):
        return js('workspace.' + name + '(' + ','.join(json.dumps(arg) for arg in args) + ')')

    def wait(condition, message, timeout=12):
        until = time.monotonic() + timeout
        while not condition() and time.monotonic() < until:
            pump()
        assert condition(), (message, warnings[-8:])

    def ready():
        wait(lambda: js("!!workspace.liveWebPane && workspace.liveWebPane.loadState === 'PASS'"), 'Page not ready')

    def page(source):
        engine.evaluate('var pageValue; var pageDone=false;').toVariant()
        value = engine.evaluate("workspace.liveWebPane.liveEngine().runJavaScript(" + json.dumps(source)
                                + ",function(value){pageValue=value;pageDone=true})")
        assert not value.isError(), value.toString()
        wait(lambda: js('pageDone'), 'Page script not returned')
        value = js('pageValue')
        return json.loads(value) if isinstance(value, str) and value[:1] in ('{', '[') else value

    server = None
    try:
        if scenario != 'native':
            seed = {'schema': 'gg.web-session.v1', 'tabs': [
                {'id': 'ws.web.stub', 'url': 'about:blank', 'title': 'First'},
                {'id': 'ws.web.stub.41', 'url': 'about:blank', 'title': 'Saved active'},
                {'id': 'ws.web.stub.42', 'url': 'about:blank', 'title': 'Lazy third'}],
                'active_id': 'ws.web.stub.41'}
            if scenario == 'empty':
                seed = {'schema': 'gg.web-session.v1', 'tabs': [], 'active_id': ''}
            assert store.save(json.dumps(seed))['status'] == 'SAVED'
            assert store.save(json.dumps(seed))['status'] == 'SAVED'
            store.path.write_bytes(b'{interrupted')
            if scenario == 'early':
                call('setHostKind', 'WEB')
                call('spawnHostInstance')
                call('rememberBrowse', workspace.property('currentIndex'), 'https://example.org/early-public')
                selected = workspace.property('currentObjectId')
                window.setProperty('surfaceHost', bridge)
                wait(lambda: workspace.property('webSessionReady'), 'Early interaction branch not ready')
                assert workspace.property('currentObjectId') == selected
                assert call('webTabCount') == 2
                assert 'redan öppnat flikar' in workspace.property('webSessionNotice')
                assert js('workspace.contextSnapshot(32).objects[workspace.currentIndex].sourcePath') == 'https://example.org/early-public'
                print('WEB_RETENTION_PASS ' + scenario, flush=True)
                return
            # Select an object after the web insertion point before late host attach.
            call('activate', 10)
            selected = workspace.property('currentObjectId')
            window.setProperty('surfaceHost', bridge)
            wait(lambda: workspace.property('webSessionReady'), 'Late restore did not run')
            assert workspace.property('currentObjectId') == selected
            assert js('workspace.contextSnapshot(32).objects[workspace.currentIndex].objectId') == selected
            assert 'föregående fungerande kopia' in workspace.property('webSessionNotice')
            if scenario == 'empty':
                assert call('webTabCount') == 1
                assert workspace.property('currentObjectId') == selected
                assert 'Inga vanliga flikar' in workspace.property('webSessionNotice')
                print('WEB_RETENTION_PASS ' + scenario, flush=True)
                return
            assert js('workspace.webPaneFor("ws.web.stub.41") === null')
            call('setHostKind', 'WEB')
            ready()
            assert workspace.property('currentObjectId') == seed['active_id']
            assert js('workspace.webPaneFor("ws.web.stub.42") === null')
            if scenario == 'lab-panels':
                panel = window.findChild(QObject, 'labPanel')
                pane = workspace.property('liveWebPane')
                initial = pane.width()
                panel.setProperty('opened', True)
                wait(lambda: 0 < pane.width() < initial, 'Web did not make room for the model')
                assert js('workspace.liveWebPane.mapToItem(null,0,0).x') >= 620
                panel.setProperty('maximized', True)
                wait(lambda: not pane.isVisible(), 'A maximized lab must cover the native pane')
                panel.setProperty('opened', False)
                wait(lambda: pane.isVisible() and pane.width() == initial, 'Web bounds were not restored')
                assert workspace.property('liveWebPane') == pane
                assert not warnings, warnings[:3]
                print('WEB_RETENTION_PASS ' + scenario, flush=True)
                return
            # Read the existing address-field tooltip, not only a backing property.
            from PySide6.QtCore import QPointF
            from PySide6.QtTest import QTest
            bar = workspace.property('liveBrowseBar')
            window.requestActivate()
            QTest.mouseMove(window, bar.mapToScene(QPointF(bar.width()/2, bar.height()/2)).toPoint())
            pump(.4)
            tooltip = js('''(function(){var rows=workspace.liveBrowseBar.data;
                for(var i=0;i<rows.length;i++)if(rows[i].objectName==='workspaceWebSessionStatus')
                    return {text:rows[i].text,visible:rows[i].visible};return {};})()''')
            assert 'föregående fungerande kopia' in tooltip.get('text', ''), tooltip
            assert tooltip['visible'], tooltip
            # A rejected dirty-document navigation cannot evict or retain WEB panes.
            call('activate', 0)
            prior = js('JSON.stringify({recent:workspace.recentWebIds,active:workspace.lastWebActiveId})')
            js('workspace.vaultDocument={editable:true};workspace.editorDirty=true')
            call('activate', call('webIndex', 'ws.web.stub'))
            assert workspace.property('currentObjectId') == 'ws.file.scratch.1'
            assert workspace.property('hostKind') == 'CODE'
            assert js('JSON.stringify({recent:workspace.recentWebIds,active:workspace.lastWebActiveId})') == prior
            assert js('workspace.webPaneFor("ws.web.stub") === null')
            js('workspace.editorDirty=false;workspace.vaultDocument=null')
            call('activate', call('webIndex', seed['active_id']))
            # Adoption is structurally transient, even for an otherwise safe URL.
            js('workspace.pendingAdoptedView = Qt.createQmlObject("import QtQuick; Item {}", workspace)')
            call('spawnHostInstance')
            transient = workspace.property('currentObjectId')
            js('workspace.pendingAdoptedView = null')
            call('rememberBrowse', workspace.property('currentIndex'), 'https://example.org/public-popup')
            call('activate', call('webIndex', seed['active_id']))
            call('rememberBrowse', workspace.property('currentIndex'), 'https://example.org/login?code=synthetic')
            call('saveWebSession')
            saved = store.read()['session']
            assert transient not in [row['id'] for row in saved['tabs']]
            assert seed['active_id'] not in [row['id'] for row in saved['tabs']]
            assert '1 vanliga flikar undantogs' in workspace.property('webSessionNotice')
            # Change a safe row and close before the 150 ms debounce fires.
            call('rememberBrowse', call('webIndex', 'ws.web.stub'), 'https://example.org/last-safe')
            window.close()
            import subprocess
            reopened = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-c',
                'import json,sys;from backend.web_session import WebSessionStore;print(json.dumps(WebSessionStore(sys.argv[1]).read()))',
                str(store.path)], cwd=PROJECT, capture_output=True, text=True, encoding='utf-8', timeout=10)
            assert reopened.returncode == 0, reopened.stderr
            saved = json.loads(reopened.stdout)['session']
            assert next(row for row in saved['tabs'] if row['id'] == 'ws.web.stub')['url'] == 'https://example.org/last-safe'
        else:
            import http.server
            import threading
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args): pass
                def do_GET(self):
                    body = b'<title>Owned local document</title><input id="f"><div style="height:4000px">Document</div>'
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
            server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            origin = 'http://127.0.0.1:' + str(server.server_port)
            # Observe the real timer inside the isolated probe. Keeping a
            # Python wrapper for a tab changes its Qt teardown lifetime.
            from backend.windows_webview import WindowsFilteredWebView
            original_pump = WindowsFilteredWebView._pump
            intervals = []
            def observe_pump(view):
                original_pump(view)
                if view._url.toString().startswith(origin + '/original'):
                    intervals[:] = [view._timer.interval()]
            WindowsFilteredWebView._pump = observe_pump
            window.setProperty('surfaceHost', bridge)
            wait(lambda: workspace.property('webSessionReady'), 'Session bridge not ready')
            call('setHostKind', 'WEB')
            ready()
            call('goBrowse', origin + '/original')
            wait(lambda: js('workspace.liveWebPane.currentHref()') == origin + '/original', 'Original URL missing')
            ready()
            first = workspace.property('currentObjectId')
            js('var firstPane = workspace.liveWebPane')
            wait(lambda: intervals == [16], 'Missing foreground timer')
            html = '<title>Retained original</title><input id="f"><div style="height:4000px">Document</div>'
            page('document.open();document.write(' + json.dumps(html) + ');document.close();true')
            page("window.sentinel='retained';document.querySelector('#f').value='draft';scrollTo(0,420);history.pushState({},'', '#one');history.pushState({},'', '#two');true")
            before = page('JSON.stringify({sentinel:sentinel,form:f.value,y:scrollY,history:history.length,href:location.href})')
            call('openWebTab', '')
            ready()
            second = workspace.property('currentObjectId')
            wait(lambda: intervals == [250], 'Idle tab still polling every frame')
            call('activate', call('webIndex', first))
            ready()
            assert js('workspace.liveWebPane === firstPane')
            wait(lambda: intervals == [16], 'Foreground tab did not resume')
            assert page('JSON.stringify({sentinel:sentinel,form:f.value,y:scrollY,history:history.length,href:location.href})') == before
            # Native popup state is structural and must keep its exact opener alive.
            page("window.popupReply=null;addEventListener('message',function(e){popupReply=e.data});Boolean(window.open(" + json.dumps(origin + '/popup') + ",'owned-popup'))")
            wait(lambda: workspace.property('currentObjectId') != first, 'Popup tab missing')
            ready()
            wait(lambda: page('location.href') == origin + '/popup', 'Popup target not loaded')
            popup = workspace.property('currentObjectId')
            assert js('workspace.transientWebIds[' + json.dumps(popup) + ']') is True
            assert js('workspace.webPaneFor(' + json.dumps(first) + ') === firstPane')
            assert page("Boolean(window.opener)")
            page("opener.postMessage('owned popup returned','*');true")
            page("setTimeout(function(){window.close()},100);true")
            wait(lambda: workspace.property('currentObjectId') == first, 'Popup did not return to its opener')
            ready()
            assert js('workspace.liveWebPane === firstPane')
            assert page('popupReply') == 'owned popup returned'
            call('openWebTab', '')
            ready()
            third = workspace.property('currentObjectId')
            assert js('workspace.webPaneFor(' + json.dumps(second) + ') === null')
            assert js('workspace.recentWebIds.length') == 2
            # An inactive owner cannot open a link into the unrelated current tab.
            count = call('webTabCount')
            js('firstPane.openNewTab("about:blank")')
            pump()
            assert call('webTabCount') == count
            assert workspace.property('currentObjectId') == third
            # Reactivating before pending event-loop work cannot discard the new selection.
            call('activate', call('webIndex', first))
            pump(.1)
            assert js('workspace.liveWebPane === firstPane')
            # Close the primary among several: remove the row rather than blanking it.
            assert call('closeHostInstance', call('webIndex', first)) == 'TAB_CLOSED'
            assert call('webIndex', first) == -1
            assert call('webTabCount') == count - 1
            ready()
            # The public operator waits for and reports the actual target pane.
            command = {'command_id': 'owned-tab-prev', 'action': 'TAB_PREV', 'risk_class': 'GREEN', 'expires_at': time.time()+10}
            call('applyWebOperator', json.dumps(command))
            wait(lambda: bool(bridge.reports), 'Tab focus receipt missing')
            assert bridge.reports[-1]['ok'] and bridge.reports[-1]['reason_code'] == 'TAB_FOCUSED'
            assert bridge.reports[-1]['url'] == js('workspace.liveWebPane.currentHref()')
        print('WEB_RETENTION_PASS ' + scenario, flush=True)
    finally:
        workspace.deleteLater()
        window.close()
        window.deleteLater()
        pump(.1)
        engine.collectGarbage()
        if server is not None:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    probe(sys.argv[1])
