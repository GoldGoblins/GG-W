"""Bounded telemetry workers; QML getters only read prepared JSON strings.

Meters and page inventories have separate lanes so a slow process/service
query cannot block either rendering or the live meters. Each lane has one
worker, one current request, and bounded latest-value storage.
"""
from __future__ import annotations

import json
import os
import threading
import time

from backend import tmog_contract
from backend.tmog_observation import ObservationHistory

PAGES = frozenset(("", "SUMMARY", "PERFORMANCE", "PROCESSES", "SYSTEM", "STARTUP",
                   "USERS", "SERVICES", "FREQ", "FLIGHT", "CONNECTIONS", "APPS",
                   "DRIVERS", "DISK", "BENCHMARKS"))
FRAME_SECONDS = 1.0 / 60.0
PAGE_SECONDS = 1.0
IDLE_SECONDS = 2.0


class TmogSampler:
    def __init__(self, *, isolate: bool | None = None) -> None:
        from backend.app_patch import LOADED_PATCH
        self._loaded_app_patch = LOADED_PATCH.number
        self._runtime_selection = None
        self._runtime_selection_revision = 0
        self._lock = threading.Lock()
        self._observations = ObservationHistory()
        self._observation_source = "tmog-local:%d:%d" % (os.getpid(), time.monotonic_ns())
        self._stop = threading.Event()
        self._meter_wake = threading.Event()
        self._page_wake = threading.Event()
        self._meter_thread: threading.Thread | None = None
        self._page_thread: threading.Thread | None = None
        self._continuous = False
        self._meter_requested = 0.0
        self._page_requested = 0.0
        self._page = "SUMMARY"
        self._live = {"schema": tmog_contract.SCHEMA, "pending": True}
        self._pulse_raw = json.dumps(self._live, separators=(",", ":"))
        self._pages: dict[str, str] = {}
        # Windows psutil calls can hold the GIL. Background threads alone
        # would still stall Python slots used by other desktop surfaces.
        self._isolate = os.name == "nt" if isolate is None else isolate
        self._workers: dict[str, object] = {}
        self._retry_at: dict[str, float] = {}

    def _collect(self, op: str, **kwargs):
        if not self._isolate:
            return tmog_contract.pulse() if op == "pulse" else tmog_contract.snapshot(**kwargs)
        worker = self._workers.get(op)
        if worker is None or worker.closed:
            if time.monotonic() < self._retry_at.get(op, 0):
                raise RuntimeError("TELEMETRY_RETRY_PENDING")
            self._retry_at[op] = time.monotonic() + 5.0
            from backend.tmog_worker import TmogWorker
            worker = TmogWorker()
            with self._lock:
                self._workers[op] = worker
            if self._stop.is_set():
                worker.close()
                raise RuntimeError("TELEMETRY_CLOSED")
        return worker.request(op, timeout=2.0 if op == "pulse" else 15.0, **kwargs)

    def _close_worker(self, op: str) -> None:
        worker = self._workers.get(op)
        if worker is not None:
            worker.close()

    def _start_meters_locked(self) -> None:
        if self._meter_thread is None and not self._stop.is_set():
            self._meter_thread = threading.Thread(
                target=self._meters, name="gg-tmog-meters", daemon=True)
            self._meter_thread.start()

    def start(self) -> None:
        """Keep real meter samples current until close, independent of QML.

        Occluded/minimized windows may stop their Qt animation timers. The
        desktop owns this single latest-value producer, rather than treating
        keyboard focus or paint requests as evidence of hardware activity.
        Expensive page inventories still follow their separate demand lane.
        """
        with self._lock:
            if self._stop.is_set():
                return
            self._continuous = True
            self._start_meters_locked()
            self._meter_wake.set()

    def set_runtime_selection(self, selection):
        from backend.runtime_environment import validate_selection
        selected=validate_selection(selection)
        with self._lock:
            self._runtime_selection=selected
            self._runtime_selection_revision+=1
            self._pages.pop('SYSTEM',None)
            self._page_wake.set()

    def pulse(self) -> str:
        with self._lock:
            if not self._stop.is_set():
                self._meter_requested = time.monotonic()
                self._start_meters_locked()
                self._meter_wake.set()
            return self._pulse_raw

    def snapshot(self, page: str = "") -> str:
        page = str(page or "").strip().upper()
        if page not in PAGES:
            page = "SUMMARY"
        with self._lock:
            if not self._stop.is_set():
                self._page = page
                self._page_requested = self._meter_requested = time.monotonic()
                self._start_meters_locked()
                if self._page_thread is None:
                    self._page_thread = threading.Thread(
                        target=self._inventory, name="gg-tmog-pages", daemon=True)
                    self._page_thread.start()
                self._page_wake.set()
                self._meter_wake.set()
            raw = self._pages.get(page)
        return raw if raw is not None else json.dumps(
            {"schema": tmog_contract.SCHEMA, "page": page or "FULL", "pending": True},
            separators=(",", ":"))

    def _meters(self) -> None:
        while not self._stop.is_set():
            began = time.monotonic()
            with self._lock:
                active = self._continuous or began - self._meter_requested < IDLE_SECONDS
            if not active:
                self._meter_wake.wait(0.25)
                self._meter_wake.clear()
                continue
            try:
                live = self._collect("pulse")
            except Exception as exc:
                with self._lock:
                    live = dict(self._live)
                live["error"] = type(exc).__name__
            with self._lock:
                if self._stop.is_set():
                    break
                if isinstance(live.get("sampled_at"), dict):
                    live = dict(live, observation_source=self._observation_source)
                    live["observations"] = self._observations.add(live)
                live["published_wall_ms"] = time.time()*1000
                raw = json.dumps(live, separators=(",", ":"))
                self._live, self._pulse_raw = live, raw
            # Python's high-resolution sleep avoids Windows Event.wait()
            # rounding a 16.7 ms period up to roughly 31 ms.
            time.sleep(max(0.0, FRAME_SECONDS - (time.monotonic() - began)))
        self._close_worker("pulse")

    def _inventory(self) -> None:
        previous_page = None
        previous_selection_revision = None
        next_sample = 0.0
        while not self._stop.is_set():
            now = time.monotonic()
            with self._lock:
                page = self._page
                selected = self._runtime_selection
                selection_revision = self._runtime_selection_revision
                active = now - self._page_requested < IDLE_SECONDS
                live = dict(self._live)
                histories = self._observations.snapshot() if live.get("observations") else {}
            if not active or (page == previous_page and now < next_sample
                    and (page!='SYSTEM' or selection_revision==previous_selection_revision)):
                self._page_wake.wait(0.25 if not active else
                                     min(0.25, max(0.001, next_sample - now)))
                self._page_wake.clear()
                continue
            if live.get("pending"):
                self._stop.wait(FRAME_SECONDS)
                continue
            try:
                # Preserve the existing64KiB worker request contract: all new
                # presentation metadata/history is attached after its response.
                public_keys=("observations","observation_source","published_wall_ms","disks","disk_observation")
                request_live={key:value for key,value in live.items() if key not in public_keys}
                data = self._collect("snapshot", page=page, live=request_live)
                if page == 'SYSTEM':
                    from backend.runtime_environment import read_bounded, unavailable
                    try:
                        if self._isolate:
                            runtime = self._workers['snapshot'].request('runtime_environment', timeout=4.0,
                                loaded_app_patch=self._loaded_app_patch, application_pid=os.getpid(),selection=selected)
                        else:
                            runtime = read_bounded(loaded_app_patch=self._loaded_app_patch,selection=selected)
                    except (OSError, ValueError, RuntimeError):
                        runtime = unavailable(loaded_app_patch=self._loaded_app_patch)
                    data = dict(data, runtime_environment=runtime)
                data=dict(data, **{key:live[key] for key in public_keys if key in live})
                if histories:
                    data["reading_history"]=histories
                raw = json.dumps(data, separators=(",", ":"))
            except Exception as exc:
                raw = json.dumps({"schema": tmog_contract.SCHEMA,
                                  "page": page or "FULL", "error": type(exc).__name__},
                                 separators=(",", ":"))
            with self._lock:
                if self._stop.is_set():
                    break
                if page=='SYSTEM' and selection_revision!=self._runtime_selection_revision:
                    continue
                self._pages[page] = raw
            previous_page = page
            previous_selection_revision = selection_revision
            next_sample = time.monotonic() + PAGE_SECONDS
        self._close_worker("snapshot")

    def close(self) -> None:
        self._stop.set()
        self._meter_wake.set()
        self._page_wake.set()
        with self._lock:
            workers = list(self._workers.values())
        for worker in workers:
            # Remember owned redirector/adapter descendants before stopping
            # this child; its IO lane awaits terminality and closes off-UI.
            try:
                worker.prepare_stop()
                worker.process.terminate()
            except OSError:
                pass
        # A driver may be slow even during shutdown. Never wait on it from
        # the UI; daemon workers stop after their current read and publish
        # nothing once closed. Idle workers exit immediately.
