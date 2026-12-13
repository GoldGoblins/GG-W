"""Small main-thread Qt bridge for the durable FLOW service.

Workers never call Qt. A timer reads bounded public snapshots only while work
is active; paused and idle runs leave no polling timer behind.
"""
from __future__ import annotations

import json
import math
import time
from typing import Callable

from PySide6.QtCore import QObject, QThread, QTimer

MAX_JSON_BYTES = 16 * 1024 * 1024
CHAT_APPROVAL_CAPABILITY = 1
_APPROVAL_NOTICES = {
    "UNAVAILABLE": "FLOW kan inte ta emot godkännandet från den här chatten. Starta om hela GG och fortsätt den sparade konversationen. QML-omladdning räcker inte.",
    "CAPTURE_FAILED": "FLOW kunde inte koppla godkännandefrågan till chatten. Inget nytt ja behövs innan kopplingen har reparerats. Körningen är pausad.",
}


_PUBLIC_ERRORS = {
    'FLOW_OUTCOME_INVALID':'Granskningen behöver ett uttryckligt utfall, målbedömning och kvarvarande mål.',
    'FLOW_OUTCOME_CHANGED':'Underlaget ändrades. Läs aktuellt utfall före ny deklarerad granskning.',
    'FLOW_TASK_REVISION_CHANGED':'Planen eller dess förutsättningar ändrades. Läs den senaste versionen före omprövning.',
    'FLOW_OUTCOME_CONTRACT_INVALID':'Kravproven behöver giltiga källbundna kontroller och uppgiftsreferenser.',
    'FLOW_FORK_CHECKPOINT_CHANGED': 'Källkörningen har ändrats. Granska den på nytt innan du förgrenar.',
    'FLOW_FORK_SOURCE_BUSY': 'Pausa och låt källkörningens aktiva uppgifter bli klara före förgrening.',
    'FLOW_FORK_PLAN_INCOMPLETE': 'Källplanen är inte färdig. Fortsätt planeringen före förgrening.',
    'FLOW_FORK_SOURCE_EMPTY': 'Källkörningen har inga sparade arbetaruppgifter att förgrena.',
    'FLOW_FORK_UNSUPPORTED_DEPENDENCY': 'Källplanen har beroenden som inte kan flyttas till en ny förgrening.',
    'FLOW_SERVICE_ALREADY_OWNED': 'FLOW används redan av en annan GG-instans. Fortsätt i den instansen.',
    'FLOW_PARENT_REBUDGET_REQUIRED': 'Den här körningen delar samtalsuppgiftens budget. Ändra huvuduppgiftens budget genom chatten.',
    'FLOW_PARENT_APPROVAL_REQUIRED': 'FLOW väntar på godkännandet för samma samtalsuppgift.',
    'FLOW_BUDGET_EXCEEDS_PARENT': 'Budgeten får inte överskrida samtalsuppgiftens godkända budget.',
    "FLOW_CONFIGURATION_INVALID": "Inställningarna innehåller ett okänt fält.",
    "FLOW_BUDGET_INVALID": "Samtidighet, anrop och tidsbudget måste vara positiva heltal.",
    "FLOW_BUDGET_INTEGER_REQUIRED": "Ange ett heltal för samtidighet och antal anrop.",
    "FLOW_RETRIES_INVALID": "Antal omförsök måste vara noll eller ett positivt heltal.",
    "FLOW_ROLES_INVALID": "Konfigurera planerare, arbetare, granskare och sammanställare.",
    "FLOW_ROLE_CONFIGURATION_INVALID": "Varje roll behöver Codex och ett giltigt modellnamn.",
    "FLOW_ROLE_INVALID": "En uppgift har en okänd roll.",
    "FLOW_WORKSPACE_INVALID": "Arbetsmappen måste finnas och vara en absolut sökväg.",
    "FLOW_REQUEST_INVALID": "Beskriv målet med mellan 1 och 64 000 tecken.",
    "FLOW_PLAN_INVALID": "Planen behöver request och en lista med jobs.",
    "FLOW_BATCH_REQUIRES_1_TO_1024_JOBS": "Lägg till 1–1 024 uppgifter per omgång. Kön kan fyllas på med fler omgångar.",
    "FLOW_JOB_INVALID": "Varje uppgift behöver en unik key och en prompt.",
    "FLOW_DUPLICATE_BATCH_KEY": "Två uppgifter har samma key i den här omgången.",
    "FLOW_IDEMPOTENCY_CONFLICT": "En befintlig uppgift har samma key men ett annat innehåll.",
    "FLOW_DEPENDENCY_MISSING": "Ett beroende saknas i planen eller den befintliga kön.",
    "FLOW_STAGE_INVALID": "Ange collection, analysis, decision, action eller verification som arbetssteg.",
    "FLOW_PREREQUISITE_INVALID": "Ett förkrav behöver ett befintligt beroende och giltiga fält eller granskningsvillkor.",
    "FLOW_PAGE_INVALID": "Sidans gräns eller markör är ogiltig.",
    "FLOW_DEPENDENCY_CYCLE": "Uppgifternas beroenden innehåller en cirkel.",
    "FLOW_PLAN_ALREADY_STARTED": "Planen är låst när körningen har startats. Skapa en ny körning för en ny plan.",
    "FLOW_WORKER_PLAN_REQUIRED": "En egen plan behöver minst en arbetaruppgift. FLOW lägger till granskning och sammanställning.",
    "FLOW_RUN_NOT_APPENDABLE": "Den här körningen kan inte fyllas på just nu.",
    "FLOW_PAUSE_CURRENT_RUN_FIRST": "Pausa eller avbryt den aktiva körningen först och låt pågående arbete avslutas.",
    "FLOW_STOP_OR_PAUSE_FIRST": "Pausa eller avbryt körningen innan du skapar en ny.",
    "FLOW_RUN_REQUIRED": "Skapa eller välj en körning först.",
    "FLOW_RUN_UNKNOWN": "Körningen kunde inte hittas.",
    "FLOW_JOB_UNKNOWN": "Uppgiften finns inte i den valda körningen.",
    "FLOW_APPROVAL_TARGET_CHANGED": "Planen har ändrats. Godkänn den uppdaterade körningen i chatten.",
}


class FlowUiBridge(QObject):
    def __init__(self, parent: QObject, notify: Callable[[str], None], *, factory=None, approval_handler=None,
                 approval_input_available=None, read_context=None):
        super().__init__(parent)
        self._notify = notify
        self._factory = factory
        self._service = None
        self.read_context = read_context
        self._read_recovery = None
        self._closed = False
        self._last_raw = ""
        self.approval_handler = approval_handler
        self._approval_input_available = approval_input_available
        self._pending_approvals: set[str] = set()
        self._failed_approvals: set[str] = set()
        self._queued_approvals: dict[str, object] = {}
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh)

    def _runtime(self):
        if self._service is None:
            if self._factory is None:
                from backend import flow_tui
                self._service = flow_tui.service()
            else:
                self._service = self._factory()
        return self._service

    @staticmethod
    def _active(value: dict) -> bool:
        run = value.get("run") or value.get("task") or {}
        execution = value.get("execution") or {}
        counts = value.get("counts") or {}
        state = str(run.get("state") or "").upper()
        return state in {"RUNNING", "PLANNING", "PAUSING", "DRAINING", "STOPPING"} or bool(
            execution.get("actual_inflight") or counts.get("running")
        )

    def _publish(self, value: dict) -> str:
        # Calls and timers belong to the host's Qt thread. Never turn a worker
        # callback into an implicit cross-thread signal/timer invocation.
        if QThread.currentThread() != self.thread():
            raise RuntimeError("FLOW_UI_THREAD_REQUIRED")
        origin=(((value.get('work_report') or {}).get('outcome') or {}).get('revision_origin') or {})
        if origin.get('source_run'):
            # Every normal ingress publishes the committed target. Invalidate
            # precisely that retired source, even when another run was selected.
            self.clear_pending(str(origin['source_run']))
        if not self._requires_approval(value):
            run = value.get("run") or value.get("task") or {}
            self.clear_pending(str(run.get("id") or ""))
        value = self.public_status(value)
        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if self._active(value) and not self._closed:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        if raw != self._last_raw:
            self._last_raw = raw
            self._notify(raw)
        return raw

    @staticmethod
    def _approval_expired(value: dict) -> bool:
        run = value.get("run") or value.get("task") or {}
        expires = run.get("expires")
        execution = value.get("execution") or {}
        counts = value.get("counts") or {}
        return (run.get("state") in {"PAUSED", "READY"}
            and type(expires) in (int, float) and math.isfinite(expires) and expires <= time.time()
            and not (counts.get("running") or execution.get("actual_inflight")))

    @staticmethod
    def _requires_approval(value: dict) -> bool:
        if FlowUiBridge._approval_expired(value):
            return False
        run = value.get("run") or value.get("task") or {}
        execution = value.get("execution") or {}
        return bool(value.get("approval_required") or run.get("approval_required") or execution.get("approval_required"))

    def _approval_route_available(self) -> bool:
        if self._closed or not callable(self.approval_handler):
            return False
        try:
            return self._approval_input_available is None or bool(self._approval_input_available())
        except Exception:
            return False

    def public_status(self, value: dict) -> dict:
        """Retain only safe routing diagnostics, including on exact-run IPC reads."""
        value = dict(value)
        value["runtime_capabilities"] = {"flow_chat_approval": CHAT_APPROVAL_CAPABILITY}
        value["budget_expired"] = self._approval_expired(value)
        if value["budget_expired"]:
            value["approval_required"] = False
            value["status"] = "BUDGET_EXPIRED"
            value["notice"] = "Den sparade körningens tidsbudget är slut. Planen och eventuella resultat finns kvar."
            value.pop("approval_notice", None)
        run = value.get("run") or value.get("task") or {}
        run_id = str(run.get("id") or "")
        route = "READY"
        if self._requires_approval(value):
            if not self._approval_route_available():
                route = "UNAVAILABLE"
            elif run_id in self._failed_approvals:
                route = "CAPTURE_FAILED"
            elif run_id in self._pending_approvals:
                route = "PENDING"
        value["approval_route"] = route
        if route in _APPROVAL_NOTICES:
            value["approval_notice"] = _APPROVAL_NOTICES[route]
            value["status"] = "APPROVAL_ROUTE_" + route
            value["restart_required"] = route == "UNAVAILABLE"
        return value

    def _failure(self, message: str) -> str:
        try:
            value = dict(self._runtime().status()) if not self._closed else {}
        except Exception:
            value = {"schema": "gg.flow-tui.v2", "run": {}, "counts": {}}
        value["error"] = message
        return self._publish(value)

    def request(self, method: str, *args, **kwargs) -> str:
        if QThread.currentThread() != self.thread():
            raise RuntimeError("FLOW_UI_THREAD_REQUIRED")
        if self._closed:
            return self._failure("FLOW har stängts. Starta om appen för att fortsätta.")
        try:
            if method == "rebudget":
                current = self._runtime().status().get("run") or {}
                self.clear_pending(str(current.get("id") or ""))
            value = getattr(self._runtime(), method)(*args, **kwargs)
            if not isinstance(value, dict):
                raise TypeError("FLOW_PUBLIC_OBJECT_REQUIRED")
        except Exception as exc:
            # Provider errors can contain command lines, private paths and
            # authority material. The service owns detailed safe diagnostics.
            code = str(exc).split(":", 1)[0] if isinstance(exc, ValueError) else ""
            return self._failure(_PUBLIC_ERRORS.get(code,
                "FLOW kunde inte utföra åtgärden. Kontrollera körningen och inställningarna."))
        if method in {"jobs", "detail", "dependencies", "events", "fork_checkpoint", "outcome_record"}:
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if method == "add_jobs":
            run = value.get("run") or {}
            self.clear_pending(str(run.get("id") or ""))
        if method in {"submit", "start", "resume", "rebudget"}:
            self._request_approval(value)
        return self._publish(value)

    def _request_approval(self, value: dict) -> None:
        run = value.get("run") or value.get("task") or {}
        run_id = str(run.get("id") or "")
        if (not self._requires_approval(value) or not run_id or
                not self._approval_route_available() or run_id in self._pending_approvals):
            return
        store=getattr(self._runtime(),'store',None)
        if store is not None and store.run(run_id)['scope'].get('retired_by_revision'):
            self.clear_pending(run_id)
            return
        self._failed_approvals.discard(run_id)
        self._pending_approvals.add(run_id)
        capture = object()
        self._queued_approvals[run_id] = capture

        def ask():
            # A rebudget/cancel can invalidate a callback before Qt drains
            # it. Only the latest still-queued request may capture chat scope.
            if self._queued_approvals.get(run_id) is not capture:
                return
            # A service revision can retire this source before any board is
            # published. Never let a delayed capture outlive that saved target.
            store=getattr(self._runtime(),'store',None)
            current=store.run(run_id) if store is not None else None
            if current and current['scope'].get('retired_by_revision'):
                self.clear_pending(run_id)
                return
            if self._approval_expired(value):
                self.clear_pending(run_id)
                self.refresh()
                return
            self._queued_approvals.pop(run_id, None)
            if not self._closed and self._approval_route_available():
                try:
                    self.approval_handler(run_id)
                except Exception:
                    self._pending_approvals.discard(run_id)
                    self._failed_approvals.add(run_id)
                    self._failure("Godkännandefrågan kunde inte öppnas. Starta igen för att försöka på nytt.")
            else:
                self._pending_approvals.discard(run_id)
                if not self._closed:
                    self.refresh()

        QTimer.singleShot(0, self, ask)

    def start_bound(self, run_id: str) -> str:
        # A delayed approval belongs to its exact run, never whichever run a
        # user happened to select while the approval question was open.
        self.clear_pending(str(run_id))
        current = self._runtime().status().get("run") or {}
        if str(current.get("id") or "") != str(run_id):
            return self._failure("Godkännandet gäller en annan körning. Välj den körningen för att fortsätta.")
        return self.request("start")

    def clear_pending(self, run_id: str) -> None:
        self._pending_approvals.discard(str(run_id))
        self._failed_approvals.discard(str(run_id))
        self._queued_approvals.pop(str(run_id), None)

    def request_json(self, method: str, raw: str, expected_type: type) -> str:
        try:
            if len(raw.encode("utf-8")) > MAX_JSON_BYTES:
                return self._failure("JSON-texten är större än 16 MiB. Dela importen i fler omgångar.")
            value = json.loads(raw)
            if not isinstance(value, expected_type):
                raise ValueError("FLOW_JSON_TYPE")
        except (ValueError, TypeError):
            return self._failure("Ogiltig JSON. Använd ett planobjekt eller en lista med uppgifter.")
        return self.request(method, value)

    def set_read_context(self, callback):
        self.read_context = callback
        self._read_recovery = None

    def select_for_read(self, run_id, client_id):
        """Only the explicit native history selection calls this method."""
        self._read_recovery = None
        raw = self.request('select_run', run_id)
        value = json.loads(raw)
        if value.get('error') or (value.get('run') or {}).get('id') != run_id:
            return raw
        from backend.flow_read_recovery import ReadRecovery
        recovery = ReadRecovery(self._runtime().store, self.read_context)
        try:
            recovery.capture_from_native_selection(run_id, client_id)
        except (ValueError, RuntimeError):
            # Native history still opens normally without an active chat read task.
            return raw
        self._read_recovery = recovery
        return raw

    def recover_read(self, payload, client_id):
        if QThread.currentThread() != self.thread() or self._closed:
            raise ValueError('FLOW_READ_NATIVE_CONTEXT_UNAVAILABLE')
        recovery = self._read_recovery
        if recovery is None:
            raise ValueError('FLOW_READ_SELECTION_REQUIRED')
        request = dict(payload)
        view = request.pop('view', 'snapshot')
        return recovery.read(view, request, client_id=client_id,
            public_reader=self._runtime().assistant_read_view)

    def refresh(self) -> str:
        return self.request("status")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._read_recovery = None
        self._timer.stop()
        if self._service is not None:
            self._service.close()
