"""FLOW's bounded Qt bridge and both real QML entry points, without providers."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
os.environ["QML_DISABLE_DISK_CACHE"] = "1"

from PySide6.QtCore import QObject, QPointF, QThread, QUrl, Signal, Slot
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow

from backend.flow_ui_bridge import FlowUiBridge, MAX_JSON_BYTES


def snapshot(state="PAUSED", running=0):
    return {
        "schema": "gg.flow-tui.v2", "engine": "FLOW_TUI",
        "run": {"id": "fixture-run", "request": "Ett gemensamt mål", "state": state,
                "config": {"max_inflight": 12, "max_calls": 20000, "deadline_s": 3600,
                           "timeout_s": 300, "retries": 2, "roles": {}}},
        "counts": {"total": 1000000, "running": running, "ready": 1000000 - running},
        "execution": {"actual_inflight": running, "capacity": 12, "reason": ""},
        "transcript": [{"role": "YOU", "text": "Ett gemensamt mål", "provenance_class": "SYNTHETIC_UI_FIXTURE"}],
        "recent_runs": [],
    }


class ServiceFixture:
    def __init__(self):
        self.value = snapshot("IDLE")
        self.calls = []
        self.closed = 0
        self.approved = False

    def status(self):
        self.calls.append(("status",))
        return copy.deepcopy(self.value)

    def submit(self, text):
        self.calls.append(("submit", text))
        self.value = snapshot()
        self.value["approval_required"] = True
        return self.status()

    def start(self):
        self.calls.append(("start",))
        self.value["approval_required"] = not self.approved
        self.value["run"]["state"] = "RUNNING" if self.approved else "PAUSED"
        return self.status()

    def jobs(self, **kwargs):
        self.calls.append(("jobs", kwargs))
        return {"items": [], "next_cursor": None}

    def detail(self, job_id):
        self.calls.append(("detail", job_id))
        return {"job": {"title": "En uppgift", "state": "COMPLETED", "result": "Klart"}}

    def configure(self, value):
        self.calls.append(("configure", value))
        return self.status()

    def rebudget(self, value):
        self.calls.append(("rebudget", value))
        self.value["approval_required"] = True
        self.value["run"]["state"] = "PAUSED"
        return self.status()

    def close(self):
        self.closed += 1


class UiFixture(QObject):
    flowTuiChanged = Signal(str)

    def __init__(self):
        super().__init__()
        self.value = snapshot()
        self.pages = []
        self.commands = []
        self.config = None

    def raw(self):
        return json.dumps(self.value, ensure_ascii=False)

    @Slot(result=str)
    def flowTuiStatus(self):
        return self.raw()

    @Slot(str, result=str)
    def flowTuiSubmit(self, text):
        self.commands.append(("submit", text))
        return self.raw()

    @Slot(str, int, str, result=str)
    def flowTuiJobs(self, after, limit, state):
        self.pages.append((after, limit, state))
        begin = int(after or 0)
        items = [{"id": str(i), "title": f"Uppgift {i}", "state": "READY", "role": "worker"}
                 for i in range(begin + 1, begin + limit + 1)]
        return json.dumps({"items": items, "next_cursor": str(begin + limit)})

    @Slot(str, result=str)
    def flowTuiJobDetail(self, job_id):
        return json.dumps({"job": {"title": "Uppgift " + job_id, "state": "COMPLETED",
                                   "prompt": "Läs källan", "result": {"ok": True, "output": {
                                       "summary": "Verifierat resultat", "findings": ["Ett kontrollerat fynd"],
                                       "artifacts": ["src/forslag.py"], "verdict": "PASS"}}}})

    @Slot(str, result=str)
    def flowTuiConfigure(self, raw):
        self.config = json.loads(raw)
        return self.raw()

    @Slot(str, result=str)
    def flowTuiRebudget(self, raw):
        self.commands.append(("rebudget", json.loads(raw)))
        return self.raw()

    @Slot(str, result=str)
    def flowTuiImportPlan(self, raw):
        self.commands.append(("import", json.loads(raw)))
        return self.raw()

    @Slot(str, result=str)
    def flowTuiAddJobs(self, raw):
        self.commands.append(("add", json.loads(raw)))
        return self.raw()

    def transition(self, state, command):
        self.commands.append((command,))
        self.value["run"]["state"] = state
        self.flowTuiChanged.emit(self.raw())
        return self.raw()

    @Slot(result=str)
    def flowTuiStart(self):
        return self.transition("RUNNING", "start")

    @Slot(result=str)
    def flowTuiPause(self):
        return self.transition("PAUSED", "pause")

    @Slot(result=str)
    def flowTuiResume(self):
        return self.transition("RUNNING", "resume")

    @Slot(result=str)
    def flowTuiStop(self):
        return self.transition("CANCELLED", "stop")

    @Slot(result=str)
    def flowTuiReset(self):
        return self.transition("IDLE", "reset")

    @Slot(str, result=str)
    def flowTuiSelectRun(self, run_id):
        return self.raw()


class FlowUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        if os.name == "nt" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            for path in ("C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/segoeui.ttf"):
                QFontDatabase.addApplicationFont(path)
            QFont.insertSubstitution("monospace", "Consolas")
            cls.app.setFont(QFont("Segoe UI", 10))

    def pump(self, seconds=.02):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.001)

    def bridge(self, **kwargs):
        owner = QObject()
        service = ServiceFixture()
        emitted = []
        bridge = FlowUiBridge(owner, lambda raw: emitted.append((raw, QThread.currentThread())),
                              factory=lambda: service, **kwargs)
        self.addCleanup(bridge.close)
        self.addCleanup(owner.deleteLater)
        return owner, service, bridge, emitted

    def test_bridge_polls_only_active_or_draining_and_closes_once(self):
        owner, service, bridge, emitted = self.bridge()
        bridge.refresh()
        self.assertFalse(bridge._timer.isActive())
        first_count = len(service.calls)
        self.pump(.28)
        self.assertEqual(len(service.calls), first_count)
        service.value = snapshot("RUNNING", 2)
        bridge.refresh()
        self.assertTrue(bridge._timer.isActive())
        service.value = snapshot("PAUSED", 1)
        bridge.refresh()
        self.assertTrue(bridge._timer.isActive())
        service.value = snapshot("PAUSED", 0)
        bridge.refresh()
        self.assertFalse(bridge._timer.isActive())
        self.assertTrue(all(thread == bridge.thread() for _, thread in emitted))
        bridge.close()
        bridge.close()
        self.assertEqual(service.closed, 1)

    def test_expired_paused_run_never_captures_or_repeats_chat_approval(self):
        asked = []
        owner, service, bridge, emitted = self.bridge(approval_handler=asked.append)
        service.value = snapshot('PAUSED')
        service.value['approval_required'] = True
        expires = time.time() + 10
        service.value['run']['expires'] = expires
        self.assertEqual(json.loads(bridge.request('start'))['approval_route'], 'PENDING')
        with patch('backend.flow_ui_bridge.time.time', return_value=expires + 1):
            self.pump()
            value = json.loads(bridge.refresh())
            self.assertTrue(value['budget_expired'])
            self.assertEqual(value['status'], 'BUDGET_EXPIRED')
            self.assertFalse(value['approval_required'])
            self.assertIn('tidsbudget är slut', value['notice'])
            bridge.request('start')
            self.pump()
        self.assertEqual(asked, [])
        self.assertFalse(bridge._pending_approvals)
        self.assertEqual(service.value['run']['expires'], expires, 'status never renews the deadline')
        # Running/draining work and completed results keep their actual state.
        for state, running in [('RUNNING', 1), ('PAUSED', 1), ('COMPLETED', 0)]:
            value = snapshot(state, running)
            value['run']['expires'] = 1
            self.assertFalse(bridge.public_status(value)['budget_expired'])

    def test_approval_uses_exact_run_once_and_never_starts_another_run(self):
        asked = []
        owner, service, bridge, emitted = self.bridge(approval_handler=asked.append)
        bridge.request("submit", "Ett mål")
        bridge.request("start")
        self.pump()
        self.assertEqual(asked, ["fixture-run"])
        self.assertFalse(bridge._timer.isActive())
        bridge.clear_pending("fixture-run")
        bridge.request("start")
        self.pump()
        self.assertEqual(asked, ["fixture-run", "fixture-run"])
        bridge.request("rebudget", {"max_calls": 400})
        self.pump()
        self.assertEqual(asked, ["fixture-run"] * 3)
        service.value["run"]["id"] = "other-run"
        starts = service.calls.count(("start",))
        result = json.loads(bridge.start_bound("fixture-run"))
        self.assertIn("annan körning", result["error"])
        self.assertEqual(service.calls.count(("start",)), starts)

    def test_missing_chat_route_is_explicit_and_status_never_creates_an_approval(self):
        owner, service, bridge, emitted = self.bridge()
        submitted = json.loads(bridge.request("submit", "Ett mål"))
        self.assertEqual(submitted["approval_route"], "UNAVAILABLE")
        self.assertEqual(submitted["runtime_capabilities"]["flow_chat_approval"], 1)
        self.assertTrue(submitted["restart_required"])
        self.assertIn("hela GG", submitted["approval_notice"])
        self.assertFalse(bridge._pending_approvals)
        asked = []
        bridge.approval_handler = asked.append
        bridge._approval_input_available = lambda: False
        self.assertEqual(json.loads(bridge.request("start"))["approval_route"], "UNAVAILABLE")
        self.pump()
        self.assertEqual(asked, [])
        bridge._approval_input_available = lambda: True
        self.assertEqual(json.loads(bridge.refresh())["approval_route"], "READY")
        self.assertEqual(asked, [], "status is not an approval request")
        self.assertEqual(json.loads(bridge.request("start"))["approval_route"], "PENDING")
        self.pump()
        self.assertEqual(asked, ["fixture-run"])
        bridge.request("start")
        self.pump()
        self.assertEqual(json.loads(bridge.refresh())["approval_route"], "PENDING")
        self.assertEqual(asked, ["fixture-run"], "a pending request must not be duplicated")

    def test_rebudget_invalidates_queued_capture_before_qt_drains(self):
        asked = []
        owner, service, bridge, emitted = self.bridge(approval_handler=asked.append)
        bridge.request("submit", "Ett mål")
        bridge.request("rebudget", {"max_calls": 4})
        self.pump()
        self.assertEqual(asked, ["fixture-run"], "stale queued capture must not create another chat question")
        bridge.clear_pending("fixture-run")
        bridge.request("start")
        bridge.clear_pending("fixture-run")
        self.pump()
        self.assertEqual(asked, ["fixture-run"], "clearing pending must cancel a queued capture")

    def test_page_and_detail_do_not_replace_summary_or_emit_whole_board(self):
        owner, service, bridge, emitted = self.bridge()
        bridge.refresh()
        count = len(emitted)
        self.assertEqual(json.loads(bridge.request("jobs", after="50", limit=50, state="READY"))["items"], [])
        self.assertEqual(json.loads(bridge.request("detail", "job"))["job"]["result"], "Klart")
        self.assertEqual(len(emitted), count)
        invalid = json.loads(bridge.request_json("configure", "not JSON", dict))
        self.assertIn("Ogiltig JSON", invalid["error"])
        self.assertFalse(any(row[0] == "configure" for row in service.calls))

    def test_json_transport_limit_counts_utf8_bytes_without_limiting_job_count(self):
        owner, service, bridge, emitted = self.bridge()
        with patch("backend.flow_ui_bridge.json.loads", side_effect=AssertionError("Must reject before parsing")):
            result = bridge.request_json("configure", "å" * (MAX_JSON_BYTES // 2 + 1), dict)
        self.assertIn("16 MiB", json.loads(result)["error"])
        self.assertFalse(any(row[0] == "configure" for row in service.calls))

    def test_actual_host_slots_route_only_to_service_bridge(self):
        from backend.chat_surface_host import ChatSurfaceHost
        calls = []

        class Recorder:
            def refresh(self):
                calls.append(("status",))
                return "{}"

            def select_for_read(self, run_id, client_id):
                calls.append(("select_for_read", (run_id, client_id), {}))
                return "{}"

            def request(self, method, *args, **kwargs):
                calls.append((method, args, kwargs))
                return "{}"

            def request_json(self, method, raw, expected):
                calls.append((method, raw, expected))
                return "{}"

            def clear_pending(self, run_id):
                calls.append(("clear_pending", run_id))

        recorder = Recorder()
        host = SimpleNamespace(_flow_ui=recorder)
        detail_records=[]
        host._record_settings_flow_detail=lambda job_id,raw:detail_records.append((job_id,raw))
        host._ensure_flow_operator = lambda: SimpleNamespace(client_id="fixture-read-client")
        host._flow_ui_bridge = lambda: ChatSurfaceHost._flow_ui_bridge(host)
        for name, expected in (("flowTuiStart", "start"), ("flowTuiPause", "pause"),
                               ("flowTuiResume", "resume"), ("flowTuiStop", "stop"),
                               ("flowTuiReset", "reset")):
            getattr(ChatSurfaceHost, name)(host)
            self.assertEqual(calls[-1][0], expected)
        ChatSurfaceHost.flowTuiSubmit(host, "Mitt mål")
        self.assertEqual(calls[-1], ("submit", ("Mitt mål",), {}))
        ChatSurfaceHost.flowTuiConfigure(host, "{}")
        self.assertEqual(calls[-1], ("configure", "{}", dict))
        ChatSurfaceHost.flowTuiRebudget(host, "{}")
        self.assertEqual(calls[-1], ("rebudget", "{}", dict))
        ChatSurfaceHost.clear_flow_approval_pending(host, "run")
        self.assertEqual(calls[-1], ("clear_pending", "run"))
        ChatSurfaceHost.flowTuiImportPlan(host, "{}")
        self.assertEqual(calls[-1], ("import_plan", "{}", dict))
        ChatSurfaceHost.flowTuiAddJobs(host, "[]")
        self.assertEqual(calls[-1], ("add_jobs", "[]", list))
        ChatSurfaceHost.flowTuiJobs(host, "50", 50, "READY")
        self.assertEqual(calls[-1], ("jobs", (), {"after": "50", "limit": 50, "state": "READY"}))
        ChatSurfaceHost.flowTuiJobDetail(host, "job")
        self.assertEqual(calls[-1], ("detail", ("job",), {}))
        self.assertEqual(detail_records,[("job","{}")])
        ChatSurfaceHost.flowTuiSelectRun(host, "run")
        self.assertEqual(calls[-1], ("select_for_read", ("run", "fixture-read-client"), {}))
        ingress = []
        host._tui_chat_line_handler = lambda terminal, line: ingress.append((terminal, line)) or True
        ChatSurfaceHost.flowTuiSubmit(host, "ja")
        self.assertEqual(ingress, [("ws.tui.flow", "ja")])
        self.assertEqual(calls[-1], ("status",))
        ChatSurfaceHost.flowTuiSubmit(host, "en vanlig ny uppgift")
        self.assertEqual(len(ingress), 1)
        self.assertEqual(calls[-1], ("submit", ("en vanlig ny uppgift",), {}))

    def test_approval_failures_retry_and_safe_configuration_errors(self):
        asked = []

        def failed_handler(run_id):
            asked.append(run_id)
            raise RuntimeError("private fixture value")

        owner, service, bridge, emitted = self.bridge(approval_handler=failed_handler)
        bridge.request("submit", "Mål")
        self.pump()
        self.assertFalse(bridge._pending_approvals)
        self.assertNotIn("private fixture", emitted[-1][0])
        for _ in range(2):
            status = json.loads(bridge.refresh())
            self.assertEqual(status["approval_route"], "CAPTURE_FAILED")
            self.assertEqual(status["status"], "APPROVAL_ROUTE_CAPTURE_FAILED")
            self.assertIn("koppla", status["approval_notice"])
        self.assertEqual(asked, ["fixture-run"], "reading status must not retry a failed capture")
        bridge.request("start")
        self.pump()
        self.assertEqual(asked, ["fixture-run", "fixture-run"])
        with patch.object(service, "configure", side_effect=ValueError("FLOW_BUDGET_INVALID:max_calls")):
            raw = bridge.request_json("configure", "{}", dict)
        self.assertIn("positiva heltal", json.loads(raw)["error"])

    def test_real_service_through_host_import_pages_then_waits_for_approval(self):
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.flow_tui import FlowService
        from backend.test_artifact_budget import ArtifactBudget

        class OfflineProviders:
            @staticmethod
            def describe():
                return [{"id": "codex", "name": "Codex", "available": True}]

            @staticmethod
            def execute(*args, **kwargs):
                raise AssertionError("An unapproved UI test must never call a provider")

        with tempfile.TemporaryDirectory(prefix="gg-flow-ui-service-") as temporary, ArtifactBudget(Path(temporary)) as budget:
            service = FlowService(budget.path / "flow.sqlite", providers=OfflineProviders(), authorization=lambda _: None)
            host = ChatSurfaceHost.__new__(ChatSurfaceHost)
            QObject.__init__(host)
            asked = []
            host._flow_ui = FlowUiBridge(host, host._flow_ui_changed, factory=lambda: service,
                                         approval_handler=asked.append)
            try:
                plan = {"request": "En egen stor plan", "jobs": [
                    {"key": f"del-{i}", "prompt": f"Läs del {i}", "role": "worker"}
                    for i in range(151)]}
                imported = json.loads(host.flowTuiImportPlan(json.dumps(plan)))
                self.assertEqual(imported["counts"]["total"], 151)
                self.pump()
                self.assertEqual(asked, [], "Import must not request execution approval")
                page = json.loads(host.flowTuiJobs("0", 50, ""))
                self.assertEqual(len(page["jobs"]), 50)
                self.assertIsNotNone(page["next_cursor"])
                second = json.loads(host.flowTuiJobs(str(page["next_cursor"]), 50, ""))
                self.assertNotEqual(page["jobs"][0]["id"], second["jobs"][0]["id"])
                detail = json.loads(host.flowTuiJobDetail(page["jobs"][0]["id"]))
                self.assertIn("Läs del", detail["prompt"])
                invalid = json.loads(host.flowTuiConfigure('{"max_inflight":0}'))
                self.assertIn("positiva heltal", invalid["error"])
                started = json.loads(host.flowTuiStart())
                self.assertEqual(started["run"]["state"], "PAUSED")
                self.assertTrue(started["approval_required"])
                self.pump()
                self.assertEqual(asked, [started["run"]["id"]])
                self.assertFalse(host._flow_ui._timer.isActive())
            finally:
                host._flow_tui_stop()
                host._flow_tui_stop()
                host.deleteLater()
                self.pump()

    def test_real_qml_both_surfaces_page_and_use_same_controls(self):
        for filename in ("FlowTuiHole.qml", "AgentFlowSurface.qml"):
            with self.subTest(filename=filename):
                engine = QQmlEngine()
                warnings = []
                engine.warnings.connect(lambda values: warnings.extend(v.toString() for v in values))
                component = QQmlComponent(engine, QUrl.fromLocalFile(str(ROOT / "qml/components" / filename)))
                self.assertEqual(component.status(), QQmlComponent.Status.Ready,
                                 [e.toString() for e in component.errors()])
                host = UiFixture()
                item = component.createWithInitialProperties({"surfaceHost": host, "width": 1050, "height": 780})
                self.assertIsNotNone(item, [e.toString() for e in component.errors()])
                window = QQuickWindow()
                window.resize(1050, 780)
                item.setParentItem(window.contentItem())
                window.show()
                self.pump(.06)
                surface = item if filename == "FlowTuiHole.qml" else item.findChild(QQuickItem, "flowTuiHost")
                self.assertIsNotNone(surface)

                def invoke(name, *args):
                    wrapper = engine.newQObject(surface)
                    result = wrapper.property(name).callWithInstance(wrapper, [engine.toScriptValue(a) for a in args])
                    self.assertFalse(result.isError(), result.toString())
                    return result

                listing = item.findChild(QQuickItem, "flowJobList")
                self.assertEqual(listing.property("count"), 50)
                self.assertTrue(host.pages)
                self.assertTrue(all(limit == 50 for _, limit, _ in host.pages))
                self.assertLess(len(item.findChildren(QQuickItem, "flowJobDelegate")), 50)
                invoke("changePage", True)
                self.assertEqual(host.pages[-1][0], "50")
                invoke("changePage", False)
                self.assertEqual(host.pages[-1][0], "0")
                invoke("loadDetail", "1")
                self.assertIn("Verifierat resultat", surface.property("jobDetail"))
                self.assertIn("Ett kontrollerat fynd", surface.property("jobDetail"))
                self.assertIn("src/forslag.py", surface.property("jobDetail"))
                self.assertNotIn("[object Object]", surface.property("jobDetail"))
                invoke("saveConfig")
                self.assertEqual(host.config["max_inflight"], 12)
                self.assertEqual(host.config["max_calls"], 20000)
                self.assertEqual(set(host.config["roles"]), {"planner", "worker", "reviewer", "integrator"})
                self.assertTrue(all(r["provider"] == "codex" for r in host.config["roles"].values()))
                host.value["run"]["state"] = "RUNNING"
                host.flowTuiChanged.emit(host.raw())
                self.pump()
                self.assertTrue(surface.property("busy"))
                invoke("command", "flowTuiPause")
                self.assertEqual(surface.property("runState"), "PAUSED")
                invoke("saveConfig", True)
                self.assertEqual(host.commands[-1][0], "rebudget")
                self.assertEqual(host.commands[-1][1]["max_calls"], 20000)
                self.assertNotIn("roles", host.commands[-1][1])
                host.value['budget_expired'] = True
                host.flowTuiChanged.emit(host.raw())
                self.pump()
                self.assertFalse(item.findChild(QQuickItem, 'flowStart').isEnabled())
                self.assertFalse(item.findChild(QQuickItem, 'flowResume').isEnabled())
                input_bar = item.findChild(QQuickItem, "flowTuiInputBar")
                self.assertGreater(input_bar.y(), 700)
                window.resize(480, 780)
                item.setWidth(480)
                surface.setProperty("showConfig", True)
                self.pump()
                for name in ("flowMaxInflight", "flowMaxCalls", "flowDeadline", "flowTimeout", "flowRetries"):
                    field = item.findChild(QQuickItem, name)
                    right_edge = field.mapToItem(surface, QPointF(field.width(), 0)).x()
                    self.assertLessEqual(right_edge, 480, name)
                forbidden = ("ReferenceError", "TypeError", "Unable to assign", "Binding loop")
                self.assertFalse([w for w in warnings if any(word in w for word in forbidden)], warnings)
                window.hide()
                item.setParentItem(None)
                item.deleteLater()
                window.deleteLater()
                engine.deleteLater()
                self.pump()


if __name__ == "__main__":
    from backend.test_artifact_budget import ArtifactBudget
    with tempfile.TemporaryDirectory(prefix="gg-flow-ui-") as temporary:
        with ArtifactBudget(Path(temporary)) as budget:
            os.environ.update(GG_DATA_HOME=str(budget.path), GG_USER_HOME=str(budget.path),
                              GG_DESKTOP_STATE_ROOT=str(budget.path / "state"),
                              GG_DESKTOP_DATA_ROOT=str(budget.path / "data"))
            unittest.main()
