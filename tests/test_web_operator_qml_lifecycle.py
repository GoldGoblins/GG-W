"""Real local browser DOM effects and controlled asynchronous QML completions."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@unittest.skipUnless(os.name == "nt", "Windows browser lifecycle integration")
class WebOperatorQmlLifecycleTests(unittest.TestCase):
    pane_source = None
    workspace_source = None

    def test_real_dom_effects_and_late_callbacks(self):
        from backend.platform_process import run_bounded
        with tempfile.TemporaryDirectory(prefix="gg-web-qml-lifecycle-", ignore_cleanup_errors=True) as temporary:
            environment = {"GG_WEB_QML_TEST_ROOT": temporary,
                "GG_DESKTOP_STATE_ROOT": str(Path(temporary) / "state"),
                "GG_DESKTOP_DATA_ROOT": str(Path(temporary) / "data"),
                "QT_QPA_PLATFORM": "windows", "QT_QUICK_CONTROLS_STYLE": "Basic", "PYTHONUTF8": "1"}
            for source, variable in ((self.pane_source, "GG_WEB_PANE_SOURCE"),
                                     (self.workspace_source, "GG_WEB_WORKSPACE_SOURCE")):
                if source is not None:
                    candidate = Path(temporary) / (variable + ".qml")
                    candidate.write_bytes(source)
                    environment[variable] = str(candidate)
            code, out, err, reason = run_bounded(
                [sys.executable, "-X", "utf8", "-X", "faulthandler", "-B", str(Path(__file__).resolve()), "--probe"],
                cwd=ROOT, env=environment, timeout=45, max_output_bytes=128 * 1024)
            detail = (out + b"\n" + err).decode("utf-8", "replace")
            self.assertEqual(reason, "NONE", detail)
            self.assertEqual(code, 0, detail)
            self.assertIn("WEB_QML_LIFECYCLE_PASS", detail)


    def test_transport_receipts_reach_cancelled_workspace_pane(self):
        from backend.platform_process import run_bounded
        from backend.test_artifact_budget import ArtifactBudget
        with tempfile.TemporaryDirectory(prefix="gg-web-receipt-qml-") as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                environment = {"GG_WEB_QML_TEST_ROOT": str(budget.path),
                    "GG_DESKTOP_STATE_ROOT": str(budget.path / "state"),
                    "GG_DESKTOP_DATA_ROOT": str(budget.path / "data"),
                    "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
                    "QT_QUICK_CONTROLS_STYLE": "Basic", "QML_DISABLE_DISK_CACHE": "1",
                    "TEMP": str(budget.path), "TMP": str(budget.path), "PYTHONUTF8": "1"}
                for source, variable in ((self.pane_source, "GG_WEB_PANE_SOURCE"),
                                         (self.workspace_source, "GG_WEB_WORKSPACE_SOURCE")):
                    if source is not None:
                        path = budget.path / (variable + ".qml")
                        path.write_bytes(source)
                        environment[variable] = str(path)
                code, out, err, reason = run_bounded(
                    [sys.executable, "-X", "utf8", "-X", "faulthandler", "-B",
                     str(Path(__file__).resolve()), "--receipt-probe"],
                    cwd=ROOT, env=environment, timeout=30, max_output_bytes=128 * 1024)
                detail = (out + b"\n" + err).decode("utf-8", "replace")
                self.assertEqual(reason, "NONE", detail)
                self.assertEqual(code, 0, detail)
                self.assertIn("WEB_QML_RECEIPTS_PASS", detail)


def probe():
    import time
    from backend.native_webview import initialize_native_webview
    initialize_native_webview()
    from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    engine = QQmlEngine()
    folder = Path(os.environ["GG_WEB_QML_TEST_ROOT"])
    warnings = []
    engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))

    class Bridge(QObject):
        chatTerminalOutput = Signal(str, str)
        nativeWebViewReady = Property(bool, lambda self: False, constant=True)
        @Slot(str, result=bool)
        def startChatTerminal(self, terminal_id):
            return True  # No terminal or provider exists in this browser fixture.
        @Slot(result=str)
        def webProfilePath(self):
            return str(folder / "profile")
        @Slot(result=str)
        def webOperatorViewPath(self):
            return str(folder / "view.png")
        @Slot(str, result=str)
        def webOperatorReport(self, payload):
            value = json.loads(payload)
            self.reported = value
            return json.dumps({"schema": "gg.web-operator-receipt.v1", "command_id": value["command_id"],
                               "state": "UNCERTAIN", "completion_uncertain": True})

    bridge = Bridge()
    component = QQmlComponent(engine)
    source = '''import QtQuick
import QtQuick.Window
import QtWebEngine
import QtWebView as Native
import "COMPONENTS"
Window {
    id: fixture
    width: 800; height: 600; visible: true
    property var surfaceHost: null
    property alias browser: dom
    property alias proxy: testEngine
    property var pane: null
    property bool documentReady: false
    property int lateGrabSaves: 0
    function setDeskCursor(item, x, y, shape) {}
    function loadDocument(html) { documentReady=false;dom.loadHtml(html,"about:blank") }
    function documentStarted() { pane.handleEngineLoad(WebEngineView.LoadStartedStatus, testEngine) }
    function releaseScript() { var entry=testEngine.held.shift();testEngine.execute(entry.script,entry.callback) }
    function releaseGrab() {
        var callback=testEngine.heldGrabs.shift()
        callback({saveToFile:function(path){fixture.lateGrabSaves++;return true}})
    }
    Native.WebView {
        id: dom; anchors.fill: parent
        onLoadingChanged: function(request) {
            if (request.status===Native.WebView.LoadSucceededStatus) fixture.documentReady=true
        }
    }
    QtObject {
        id: testEngine
        property alias url: dom.url
        property url currentUrl: dom.url
        property string holdMatch: ""
        property var held: []
        property var heldGrabs: []
        property var deferred: []
        property int callbackDelay: 0
        property bool navigateAfterLocate: false
        function runJavaScript(script, callback) {
            if(holdMatch.length>0&&script.indexOf(holdMatch)>=0) {held.push({script:script,callback:callback});return}
            execute(script,callback)
        }
        function execute(script, callback) {
            dom.runJavaScript(script,function(value){
                if(callbackDelay>0) {deferred.push({script:script,callback:callback,value:value});deferTimer.restart()}
                else deliver(script,callback,value)
            })
        }
        function deliver(script,callback,value) {
            callback(value)
            if(navigateAfterLocate&&script.indexOf('scrollIntoView')>=0) {
                navigateAfterLocate=false
                fixture.documentStarted()
            }
        }
        function grabToImage(callback) {heldGrabs.push(callback)}
    }
    Timer {
        id: deferTimer; interval: testEngine.callbackDelay; repeat: false
        onTriggered: {
            var entry=testEngine.deferred.shift()
            if(entry)testEngine.deliver(entry.script,entry.callback,entry.value)
            if(testEngine.deferred.length>0)restart()
        }
    }
}'''.replace("COMPONENTS", QUrl.fromLocalFile(str(ROOT / "qml/components")).toString())
    component.setData(source.encode(), QUrl.fromLocalFile(str(folder / "fixture.qml")))

    def pump(seconds=.015):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            app.processEvents()
            time.sleep(.001)

    def wait(condition, timeout=8):
        until = time.monotonic() + timeout
        while not condition() and time.monotonic() < until:
            pump()
        assert condition(), ("Timed out", warnings[-5:])

    wait(lambda: component.status() != QQmlComponent.Status.Loading)
    window = component.createWithInitialProperties({"surfaceHost": bridge})
    assert window is not None, [error.toString() for error in component.errors()]
    js_window = engine.newQObject(window)
    proxy = window.property("proxy")
    pane_component = QQmlComponent(engine)
    pane_source = Path(os.environ.get("GG_WEB_PANE_SOURCE", ROOT / "qml/components/WebPane.qml"))
    pane_component.setData(pane_source.read_bytes(), QUrl.fromLocalFile(str(ROOT / "qml/components/WebPane.qml")))
    wait(lambda: pane_component.status() != QQmlComponent.Status.Loading)
    pane = pane_component.createWithInitialProperties({"adoptedEngine": proxy})
    assert pane is not None, [row.toString() for row in pane_component.errors()]
    pane.setParentItem(window.contentItem())
    pane.setWidth(window.width())
    pane.setHeight(window.height())
    window.setProperty("pane", pane)
    js_pane = engine.newQObject(pane)
    js_dom = js_window.property("browser")
    engine.evaluate("var __results={};var __domValue;var __receiptOverride='';")

    html = '''<!doctype html><title>Local lifecycle fixture</title>
<form id="form"><button id="go" type="submit">Go</button></form>
<button id="other" type="button">Other</button><input id="q">
<script>window.goCount=0;window.otherCount=0;window.submitCount=0;window.inputCount=0;
go.addEventListener('click',()=>goCount++);
other.addEventListener('click',()=>otherCount++);
form.addEventListener('submit',e=>{e.preventDefault();submitCount++});
q.addEventListener('input',()=>inputCount++);window.ready=true;</script>'''

    def evaluate(script):
        fn = engine.evaluate("(function(view,script){__domValue=undefined;view.runJavaScript(script,function(value){__domValue=value})})")
        fn.call([js_dom, engine.toScriptValue(script)])
        wait(lambda: not engine.evaluate("__domValue").isUndefined())
        return engine.evaluate("__domValue").toVariant()

    def window_call(name, *arguments):
        result = js_window.property(name).callWithInstance(js_window, [engine.toScriptValue(arg) for arg in arguments])
        assert not result.isError(), result.toString()
        return result

    def reset_document():
        window_call("loadDocument", html)
        wait(lambda: window.property("documentReady"))
        assert evaluate("window.ready")
        pane.setProperty("loadState", "PASS")

    def call(name, *arguments):
        result = js_pane.property(name).callWithInstance(js_pane, [engine.toScriptValue(arg) for arg in arguments])
        assert not result.isError(), result.toString()
        return result

    counter = 0
    def start(action, key, **values):
        nonlocal counter
        counter += 1
        command = {"action": action, "command_id": "fixture-" + str(counter),
                   "expires_at": time.time() + 10, **values}
        fn = engine.evaluate("(function(pane,command,key){__results[key]=null;"
            "pane.playOperator(command,function(result){__results[key]=result;return __receiptOverride;});})")
        result = fn.call([js_pane, engine.toScriptValue(command), engine.toScriptValue(key)])
        assert not result.isError(), result.toString()
        return command

    def result(key):
        return engine.evaluate("__results[" + json.dumps(key) + "]").toVariant()

    def done(key):
        wait(lambda: result(key) is not None)
        return result(key)

    try:
        reset_document()
        start("CLICK", "single", selector="#go")
        assert done("single")["ok"]
        assert evaluate("goCount") == 1 and evaluate("submitCount") == 1

        proxy.setProperty("callbackDelay", 60)
        wanted = "Åäö four chunks!"
        start("TYPE", "typed", selector="#q", text=wanted)
        assert done("typed")["ok"]
        assert evaluate("q.value") == wanted and evaluate("inputCount") == 4
        proxy.setProperty("callbackDelay", 0)

        reset_document()
        proxy.setProperty("holdMatch", "scrollIntoView")
        old = start("CLICK", "old", selector="#go")
        wait(lambda: proxy.property("held").property("length").toInt() == 1)
        call("cancelOperator", old["command_id"], "TEST_CANCELLED")
        assert done("old")["reason"] == "TEST_CANCELLED"
        proxy.setProperty("holdMatch", "")
        start("CLICK", "next", selector="#other")
        assert done("next")["ok"]
        window_call("releaseScript")
        pump(.15)
        assert evaluate("goCount") == 0 and evaluate("otherCount") == 1

        # Cancellation must retire a queued MUTATION on the same Document,
        # including when another operation has already completed there.
        reset_document()
        proxy.setProperty("holdMatch", "MouseEvent('mousedown'")
        old = start("CLICK", "old-mutation", selector="#go")
        wait(lambda: proxy.property("held").property("length").toInt() == 1)
        call("cancelOperator", old["command_id"], "TEST_CANCELLED")
        assert done("old-mutation")["completion_uncertain"] is True
        proxy.setProperty("holdMatch", "")
        start("CLICK", "next-mutation", selector="#other")
        assert done("next-mutation")["ok"]
        window_call("releaseScript")
        pump(.15)
        assert evaluate("goCount") == 0 and evaluate("otherCount") == 1

        # A probe delayed before cancellation may not reinstall A after B.
        reset_document()
        proxy.setProperty("holdMatch", "if(!document.__ggOperatorIdentity)")
        old = start("CLICK", "old-probe", selector="#go")
        wait(lambda: proxy.property("held").property("length").toInt() == 1)
        call("cancelOperator", old["command_id"], "TEST_CANCELLED")
        proxy.setProperty("holdMatch", "")
        start("CLICK", "after-old-probe", selector="#other")
        assert done("after-old-probe")["ok"]
        window_call("releaseScript")
        pump(.15)
        assert evaluate("goCount") == 0 and evaluate("otherCount") == 1

        # Retirement in the old document is gone after navigation. A delayed
        # A probe must still not lower the current generation while B is live
        # in the new document.
        reset_document()
        proxy.setProperty("holdMatch", "if(!document.__ggOperatorIdentity)")
        old = start("CLICK", "old-document-probe", selector="#go")
        wait(lambda: proxy.property("held").property("length").toInt() == 1)
        call("cancelOperator", old["command_id"], "TEST_CANCELLED")
        reset_document()
        proxy.setProperty("holdMatch", "MouseEvent('mousedown'")
        start("CLICK", "new-document-live", selector="#other")
        wait(lambda: proxy.property("held").property("length").toInt() == 2)
        proxy.setProperty("holdMatch", "")
        window_call("releaseScript")
        pump(.1)
        window_call("releaseScript")
        assert done("new-document-live")["ok"]
        assert evaluate("goCount") == 0 and evaluate("otherCount") == 1

        reset_document()
        proxy.setProperty("holdMatch", "MouseEvent('mousedown'")
        start("CLICK", "new-document", selector="#go")
        wait(lambda: proxy.property("held").property("length").toInt() == 1)
        reset_document()
        proxy.setProperty("holdMatch", "")
        window_call("releaseScript")
        assert done("new-document")["reason"] == "DOCUMENT_CHANGED"
        assert done("new-document")["completion_uncertain"] is False
        assert evaluate("goCount") == 0

        proxy.setProperty("navigateAfterLocate", True)
        start("CLICK", "during-aim", selector="#go")
        assert done("during-aim")["reason"] == "DOCUMENT_CHANGED"
        pump(.6)
        assert evaluate("goCount") == 0

        pane.setProperty("loadState", "PASS")
        old = start("SNAPSHOT", "grab-old")
        wait(lambda: proxy.property("heldGrabs").property("length").toInt() == 1)
        call("cancelOperator", old["command_id"], "TEST_CANCELLED")
        start("CLICK", "after-grab", selector="#other")
        assert done("after-grab")["ok"]
        window_call("releaseGrab")
        pump(.1)
        assert window.property("lateGrabSaves") == 0 and result("after-grab")["ok"]

        # The same transport receipt wins over a locally successful callback:
        # the host may already have expired the claim while its reply was lost.
        reset_document()
        final = start("CLICK", "transport-uncertain", selector="#go")
        engine.globalObject().setProperty("__receiptOverride", engine.toScriptValue(json.dumps({
            "command_id": final["command_id"], "state": "UNCERTAIN", "reason_code": "OPERATOR_TIMEOUT",
            "completion_uncertain": True})))
        assert done("transport-uncertain")["ok"]
        assert evaluate("goCount") == 1
        assert "OSÄKERT" in pane.property("operatorLabel")

        workspace_component = QQmlComponent(engine)
        workspace_source = Path(os.environ.get("GG_WEB_WORKSPACE_SOURCE", ROOT / "qml/components/WorkspaceSurface.qml"))
        workspace_component.setData(workspace_source.read_bytes(), QUrl.fromLocalFile(str(ROOT / "qml/components/WorkspaceSurface.qml")))
        wait(lambda: workspace_component.status() != QQmlComponent.Status.Loading)
        workspace = workspace_component.create()
        assert workspace is not None, [row.toString() for row in workspace_component.errors()]
        workspace.setVisible(False)
        workspace.setParentItem(window.contentItem())
        workspace.setProperty("_webOpCurrent", {"command_id": "webop-own-workspace", "action": "CLICK"})
        js_workspace = engine.newQObject(workspace)
        arguments = [{"command_id": "webop-own-workspace", "action": "CLICK"}, False, "SCRIPT_TIMEOUT", "", "", "", [], "", True]
        reply = js_workspace.property("reportWebOperator").callWithInstance(js_workspace,
            [engine.toScriptValue(value) for value in arguments])
        assert not reply.isError(), reply.toString()
        receipt = json.loads(reply.toString())
        assert receipt["command_id"] == "webop-own-workspace" and receipt["state"] == "UNCERTAIN"
        assert bridge.reported["completion_uncertain"] is True
        assert not warnings, warnings
        print("WEB_QML_LIFECYCLE_PASS click-once, submit-once, serial-typing, late-callback, document-change, late-grab", flush=True)
    finally:
        from shiboken6 import delete
        window.close()
        delete(engine)


def receipt_probe():
    import ast
    import time
    from unittest.mock import patch
    from backend import web_operator as op
    from PySide6.QtCore import QObject, QUrl, Signal, Slot
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtWidgets import QApplication
    from PySide6.QtQuick import QQuickItem, QQuickWindow

    # Real host slots, without starting a host, provider, or terminal.
    tree = ast.parse((ROOT / "backend/chat_surface_host.py").read_text(encoding="utf-8"))
    host = next(row for row in tree.body if isinstance(row, ast.ClassDef) and row.name == "ChatSurfaceHost")
    methods = [row for row in host.body if isinstance(row, ast.FunctionDef)
               and row.name in {"webOperatorReport", "webOperatorReceipt"}]
    for method in methods:
        method.decorator_list = []
    slots = {"json": json}
    exec(compile(ast.Module(body=methods, type_ignores=[]), "host-receipt-slots", "exec"), slots)

    class Bridge(QObject):
        webOperatorCancelled = Signal(str, str)
        def __init__(self):
            super().__init__()
            self.reports = 0
        def _reload_web_operator(self):
            return op
        @Slot(str, result=str)
        def webOperatorReport(self, payload):
            self.reports += 1
            return slots["webOperatorReport"](self, payload)
        @Slot(str, result=str)
        def webOperatorReceipt(self, command_id):
            return slots["webOperatorReceipt"](self, command_id)
        @Slot(result=str)
        def webProfilePath(self):
            return str(folder / "profile")

    app = QApplication([])
    engine = QQmlEngine()
    folder = Path(os.environ["GG_WEB_QML_TEST_ROOT"])
    bridge = Bridge()
    fixture = QQmlComponent(engine)
    fixture.setData(b"""import QtQuick; import QtQuick.Window
Window {
    visible: false
    property var surfaceHost: null
    property alias proxy: deferredEngine
    QtObject {
        id: deferredEngine
        property url url: ""
        property var held: []
        function runJavaScript(script, callback) { held.push({script:script,callback:callback}) }
    }
}""",
                    QUrl.fromLocalFile(str(folder / "receipt-fixture.qml")))
    window = fixture.createWithInitialProperties({"surfaceHost": bridge})
    assert window is not None, [row.toString() for row in fixture.errors()]

    components = []
    def component(variable, filename):
        item = QQmlComponent(engine)
        components.append(item)
        path = Path(os.environ.get(variable, ROOT / "qml/components" / filename))
        item.setData(path.read_bytes(), QUrl.fromLocalFile(str(ROOT / "qml/components" / filename)))
        until = time.monotonic() + 8
        while item.status() == QQmlComponent.Status.Loading and time.monotonic() < until:
            app.processEvents()
            time.sleep(.001)
        result = item.createWithInitialProperties({"parent": window.contentItem()})
        assert result is not None, [row.toString() for row in item.errors()]
        return result

    workspace = component("GG_WEB_WORKSPACE_SOURCE", "WorkspaceSurface.qml")
    pane = component("GG_WEB_PANE_SOURCE", "WebPane.qml")
    workspace.setProperty("liveWebPane", pane)
    pane.setProperty("adoptedEngine", window.property("proxy"))
    js_workspace, js_pane = engine.newQObject(workspace), engine.newQObject(pane)
    engine.globalObject().setProperty("workspace", js_workspace)
    engine.globalObject().setProperty("pane", js_pane)

    def evaluate(script):
        result = engine.evaluate(script)
        assert not result.isError(), result.toString()
        return result

    def invoke(name, *values):
        result = js_workspace.property(name).callWithInstance(js_workspace,
            [engine.toScriptValue(value) for value in values])
        assert not result.isError(), result.toString()
        return result

    counter = 0
    def command(action="CLICK"):
        nonlocal counter
        counter += 1
        value = op.validate_command({"schema": op.SCHEMA_COMMAND, "command_id": "webop-own-receipt-" + str(counter),
            "action": action, "selector": "#own-local", "expires_at": time.time() + 60})
        op.ensure_root()
        op._replace_record(op.ROOT / op.COMMAND_NAME, value)
        return op.take_command(owner="own-receipt-fixture")

    def arm(value):
        # Run the production dispatcher, guard, report, and pane completion.
        # The fake page engine queues all scripts: no browser or input effect.
        value = {**value, "expires_at": time.time() + 60}
        workspace.setProperty("_webOpCurrent", value)
        invoke("runWebOperator", json.dumps(value))
        assert pane.property("operatorBusy") and not pane.property("_mutationSubmitted")

    def finish(ok, reason, url="about:blank"):
        result = js_pane.property("_finish").callWithInstance(js_pane,
            [engine.toScriptValue(value) for value in (ok, reason, url, "", "", [])])
        assert not result.isError(), result.toString()

    def flush_deferred():
        until = time.monotonic() + .03
        while time.monotonic() < until:
            app.processEvents()
            time.sleep(.001)

    with patch.object(op, "ROOT", folder / "transport"):
        try:
            first = command()
            arm(first)
            # Backend is terminal before the cancellation reaches real QML.
            active = op._read_record(op.ROOT / op.ACTIVE_NAME)
            op._replace_record(op.ROOT / op.ACTIVE_NAME, {**active, "expires_at": time.time() - 1})
            terminal = op.command_receipt(first["command_id"])
            assert terminal["state"] == "UNCERTAIN" and terminal["completion_uncertain"] is True
            # Expired local deadline forces recursive cancel/report in the guard.
            evaluate("pane._opCmd.expires_at=1;workspace._webOpCurrent.expires_at=1")
            bridge.webOperatorCancelled.emit(first["command_id"], "OPERATOR_TIMEOUT")
            assert "OSÄKERT" in pane.property("operatorLabel"), pane.property("operatorLabel")
            assert "OPERATOR_TIMEOUT" in pane.property("operatorLabel")
            assert op.command_receipt(first["command_id"]) == terminal

            next_command = command()
            workspace.setProperty("_webOpCurrent", next_command)
            epoch, reports = workspace.property("_webOpEpoch"), bridge.reports
            stale = json.loads(invoke("reportWebOperator", first, True, "LATE", "", "", "", []).toString())
            assert stale["state"] == "UNCERTAIN" and stale["command_id"] == first["command_id"]
            assert workspace.property("_webOpCurrent")["command_id"] == next_command["command_id"]
            assert workspace.property("_webOpEpoch") == epoch and bridge.reports == reports
            assert op._read_record(op.ROOT / op.ACTIVE_NAME)["command_id"] == next_command["command_id"]
            # A stale epoch reads the old receipt without running the callback.
            engine.globalObject().setProperty("oldCommand", engine.toScriptValue(first))
            evaluate("workspace._webOpCurrent=oldCommand;var staleGuard=workspace._webGuard(oldCommand,function(){throw Error('STALE_CALLBACK_RAN')});workspace._webOpEpoch++")
            workspace.setProperty("_webOpCurrent", next_command)
            assert json.loads(evaluate("staleGuard({})").toString())["command_id"] == first["command_id"]
            assert workspace.property("_webOpCurrent")["command_id"] == next_command["command_id"]
            assert bridge.reports == reports

            arm(next_command)
            finish(True, "CLICKED")
            assert "AVSLUTAT" in pane.property("operatorLabel"), pane.property("operatorLabel")
            assert op.command_receipt(next_command["command_id"])["state"] == "COMPLETED"

            tab_error = command("TAB_NEW")
            arm(tab_error)
            finish(False, "MISS")
            error_receipt = op.command_receipt(tab_error["command_id"])
            assert error_receipt["state"] == "COMPLETED" and error_receipt["ok"] is False
            assert pane.property("operatorLabel") == "WEB · AVSLUTAT · MISS"

            tab_success = command("TAB_NEW")
            arm(tab_success)
            # An empty local href exercises the real deferred completion without
            # creating a tab or starting a browser in this receipt-only fixture.
            finish(True, "CLICKED", "")
            assert op.command_receipt(tab_success["command_id"])["state"] == "RECEIVED"
            assert "MOTTAGET" in pane.property("operatorLabel"), pane.property("operatorLabel")
            flush_deferred()
            tab_receipt = op.command_receipt(tab_success["command_id"])
            assert tab_receipt["state"] == "COMPLETED" and tab_receipt["ok"] is True
            assert pane.property("operatorLabel") == "WEB · AVSLUTAT · TAB_OPENED"

            tab_timeout = command("TAB_NEW")
            arm(tab_timeout)
            finish(True, "CLICKED", "")
            assert "MOTTAGET" in pane.property("operatorLabel")
            evaluate("workspace._webOpCurrent.expires_at=1;pane._opCmd.expires_at=1")
            active = op._read_record(op.ROOT / op.ACTIVE_NAME)
            op._replace_record(op.ROOT / op.ACTIVE_NAME, {**active, "expires_at": time.time() - 1})
            flush_deferred()
            timeout_receipt = op.command_receipt(tab_timeout["command_id"])
            assert timeout_receipt["state"] == "UNCERTAIN" and timeout_receipt["automatic_replay"] is False
            assert pane.property("operatorLabel") == "WEB · OSÄKERT · OPERATOR_TIMEOUT"

            replaced_tab = command("TAB_NEW")
            arm(replaced_tab)
            finish(True, "CLICKED", "")
            assert op.cancel(replaced_tab["command_id"], "OPERATOR_REPLACED")
            replacement = command()
            arm(replacement)
            replacement_label = pane.property("operatorLabel")
            reports = bridge.reports
            flush_deferred()
            assert bridge.reports == reports and pane.property("operatorBusy")
            assert workspace.property("_webOpCurrent")["command_id"] == replacement["command_id"]
            assert op._read_record(op.ROOT / op.ACTIVE_NAME)["command_id"] == replacement["command_id"]
            apply_receipt = js_pane.property("applyOperatorReceipt")
            old_receipt = json.dumps(tab_receipt)
            for busy in (True, False):
                if not busy:
                    finish(True, "CLICKED")
                    replacement_label = pane.property("operatorLabel")
                result = apply_receipt.callWithInstance(js_pane, [engine.toScriptValue(value)
                    for value in (tab_success["command_id"], old_receipt, "STALE_TAB")])
                assert not result.isError(), result.toString()
                assert pane.property("operatorLabel") == replacement_label

            unknown = {**first, "command_id": "webop-own-no-facts", "expires_at": 1}
            arm(unknown)
            workspace.setProperty("_webOpCurrent", {})
            finish(True, "LOCAL_SUCCESS")
            assert "OSÄKERT" in pane.property("operatorLabel"), pane.property("operatorLabel")
            arm(first)
            workspace.setProperty("_webOpCurrent", {})
            with patch.object(op, "command_receipt", side_effect=OSError("own receipt read failure")):
                finish(True, "LOCAL_SUCCESS")
            assert "OSÄKERT" in pane.property("operatorLabel") and "RECEIPT_UNAVAILABLE" in pane.property("operatorLabel")

            for raw in ("", "malformed", json.dumps({"command_id": next_command["command_id"], "state": "COMPLETED", "reason_code": "OTHER"})):
                arm(first)
                engine.globalObject().setProperty("badReceipt", engine.toScriptValue(raw))
                evaluate("pane._opDone=function(){return badReceipt}")
                finish(True, "LOCAL_SUCCESS")
                assert "OSÄKERT" in pane.property("operatorLabel"), pane.property("operatorLabel")
                assert "OTHER" not in pane.property("operatorLabel")
            print("WEB_QML_RECEIPTS_PASS terminal-timeout, recursive-cancel, stale-report, stale-guard, success, deferred-tab-success, tab-error, deferred-tab-timeout, stale-tab-receipt, no-facts, read-failure, malformed", flush=True)
        finally:
            from shiboken6 import delete
            window.close()
            delete(engine)


if __name__ == "__main__":
    if "--receipt-probe" in sys.argv:
        receipt_probe()
    elif "--probe" in sys.argv:
        probe()
    else:
        unittest.main()
