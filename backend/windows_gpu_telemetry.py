"""Bounded, read-only WDDM GPU counters; no model or KV-cache inference.

The local CIM performance classes supply driver-reported usage. A short-lived
hidden child queries them off the caller thread. Missing, failed and stale
observations remain unknown; allocation counters are not memory capacity.
"""
from __future__ import annotations

import atexit
import copy
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import math
import os
import re
import threading
import time

from backend.platform_process import run_bounded

PROVIDER = "Windows WDDM local CIM performance counters"
POLL_SECONDS = 5.0
STALE_SECONDS = 15.0
TIMEOUT_SECONDS = 4.0
MAX_OUTPUT_BYTES = 2 * 1024 * 1024
MAX_ADAPTERS = 32
MAX_PROCESSES = 192
MAX_ENGINES = 4096
_ADAPTER = r"luid_0x[0-9a-fA-F]{8}_0x[0-9a-fA-F]{8}_phys_[0-9]{1,3}"
_ADAPTER_NAME = re.compile("^" + _ADAPTER + "$")
_PROCESS_NAME = re.compile(r"^pid_([0-9]{1,10})_(" + _ADAPTER + ")$")
_ENGINE_NAME = re.compile(r"^pid_([0-9]{1,10})_(" + _ADAPTER
    + r")_eng_([0-9]{1,4})_engtype_[A-Za-z0-9_ .()+-]{1,64}$")
_NANOSECONDS = 10**9
_ALIGNMENT_TOLERANCE_NS = 100_000_000
_PDH_MORE_DATA = 0x800007D2
_WINDOW_PROVIDER = 'Windows WDDM GPU Engine PDH raw utilization counter'

# Class names and properties are fixed, local, locale-independent identifiers.
# No selected file, shell fragment, remote host or credential enters this code.
_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Stop'
function Read-GpuClass($class, $limit, $properties) {
    try {
        $rows = @(Get-CimInstance -ClassName $class -ErrorAction Stop |
            Select-Object -First ($limit + 1) -Property $properties)
        return @{available=$true; truncated=($rows.Count -gt $limit);
            rows=@($rows | Select-Object -First $limit)}
    } catch { return @{available=$false; truncated=$false; rows=@()} }
}
@{
    adapters=(Read-GpuClass 'Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory' 32 @('Name','DedicatedUsage','SharedUsage'))
    processes=(Read-GpuClass 'Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory' 192 @('Name','DedicatedUsage','SharedUsage'))
    engines=(Read-GpuClass 'Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine' 4096 @('Name','UtilizationPercentage'))
} | ConvertTo-Json -Compress -Depth 6
"""


def _argv():
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    executable = os.path.join(system_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return [executable, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT]


def _number(value, *, maximum=2**64 - 1, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value < 0 or value > maximum or not math.isfinite(value):
        return None
    if integer and int(value) != value:
        return None
    return int(value) if integer else float(value)


def _empty(error="NO_OBSERVATION"):
    return {"gpu_busy": None, "gpus": [], "gpu_processes": [],
            "partial": False, "error": error, "collection_ms": None}


def parse_counters(payload):
    """Validate source rows before deriving a bounded adapter/process view."""
    if not isinstance(payload, dict):
        return _empty("INVALID_PAYLOAD")
    partial = False
    adapters = {}
    processes = []
    engines = {}
    engine_complete = True
    limits = {"adapters": MAX_ADAPTERS, "processes": MAX_PROCESSES, "engines": MAX_ENGINES}
    seen = set()
    for kind, limit in limits.items():
        group = payload.get(kind)
        if (not isinstance(group, dict) or group.get("available") is not True
                or not isinstance(group.get("rows"), list)):
            partial = True
            if kind == "engines":
                engine_complete = False
            continue
        rows = group["rows"]
        if len(rows) > limit or group.get("truncated") is not False:
            partial = True
            if kind == "engines":
                engine_complete = False
        for row in rows[:limit]:
            if not isinstance(row, dict) or not isinstance(row.get("Name"), str):
                partial = True
                if kind == "engines":
                    engine_complete = False
                continue
            name = row["Name"]
            match = {"adapters": _ADAPTER_NAME, "processes": _PROCESS_NAME,
                     "engines": _ENGINE_NAME}[kind].fullmatch(name)
            identity = ((kind, name.lower()) if kind == "adapters" else
                (kind, int(match.group(1)), match.group(2).lower(),
                 int(match.group(3)) if kind == "engines" else None)) if match else None
            if not match or identity in seen:
                partial = True
                if kind == "engines":
                    engine_complete = False
                continue
            seen.add(identity)
            adapter = (name if kind == "adapters" else match.group(2)).lower()
            if kind != "adapters" and int(match.group(1)) > 2**32 - 1:
                partial = True
                if kind == "engines":
                    engine_complete = False
                continue
            if adapter not in adapters and len(adapters) >= MAX_ADAPTERS:
                partial = True
                if kind == "engines":
                    engine_complete = False
                continue
            current = adapters.setdefault(adapter, {
                "id": adapter, "name": "GPU " + str(len(adapters)), "busy": None,
                "dedicated_used_bytes": None, "shared_used_bytes": None,
                "memory_total_bytes": None, "temp_c": None, "source": PROVIDER,
            })
            if kind == "engines":
                value = _number(row.get("UtilizationPercentage"), maximum=100)
                if value is None:
                    partial = True
                    engine_complete = False
                    continue
                key = (adapter, int(match.group(3)))
                engines[key] = engines.get(key, 0.0) + value
                continue
            dedicated = _number(row.get("DedicatedUsage"), integer=True)
            shared = _number(row.get("SharedUsage"), integer=True)
            if dedicated is None or shared is None:
                partial = True
            if kind == "adapters":
                current.update(dedicated_used_bytes=dedicated, shared_used_bytes=shared)
            elif dedicated is not None or shared is not None:
                processes.append({"pid": int(match.group(1)), "adapter_id": adapter,
                    "dedicated_used_bytes": dedicated, "shared_used_bytes": shared,
                    "source": PROVIDER})
    # Per-process engine percentages refer to the same hardware engine. Sum
    # those contexts, cap to its capacity, then select the busiest engine.
    # A truncated/invalid engine set cannot establish an aggregate percentage.
    if engine_complete:
        for (adapter, _), value in engines.items():
            busy = round(min(100.0, value), 2)
            previous = adapters[adapter]["busy"]
            adapters[adapter]["busy"] = busy if previous is None else max(previous, busy)
    gpu_busy = max((a["busy"] for a in adapters.values() if a["busy"] is not None), default=None)
    measured = (gpu_busy is not None or processes or any(
        a["dedicated_used_bytes"] is not None or a["shared_used_bytes"] is not None
        for a in adapters.values()))
    if not measured:
        return _empty("COUNTERS_UNAVAILABLE")
    return {"gpu_busy": gpu_busy, "gpus": list(adapters.values()),
            "gpu_processes": processes, "partial": partial or gpu_busy is None, "error": None,
            "collection_ms": None}


def collect_once(*, cancelled=None, timeout=TIMEOUT_SECONDS):
    """One fixed local query, with a killable process and bounded output."""
    started = time.monotonic()
    try:
        code, output, _, trigger = run_bounded(_argv(), timeout=timeout,
            max_output_bytes=MAX_OUTPUT_BYTES, cancelled=cancelled)
    except (OSError, ValueError):
        return _empty("PROBE_UNAVAILABLE")
    if trigger != "NONE":
        return _empty(trigger if trigger in {"TIMEOUT", "OUTPUT_LIMIT", "CANCELLED"}
                      else "PROBE_FAILED")
    if code:
        return _empty("PROBE_FAILED")
    try:
        result = parse_counters(json.loads(output.decode("utf-8-sig")))
    except (ValueError, UnicodeError, RecursionError):
        return _empty("INVALID_PAYLOAD")
    result["collection_ms"] = round(max(0.0, time.monotonic() - started) * 1000, 3)
    return result


class GpuSampler:
    """No caller waits for a driver. At most one finite probe is in flight."""
    def __init__(self, *, reader=None, clock=None, enabled=None):
        self._reader = reader or collect_once
        self._clock = clock or time.monotonic
        self._enabled = os.name == "nt" if enabled is None else bool(enabled)
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread = None
        self._last_attempt = None
        self._last_clock = None
        self._observed_at = None
        self._value = _empty()
        self._error = None
        self._closed = False

    def _read(self):
        try:
            value = self._reader(cancelled=self._cancel.is_set)
        except Exception:
            value = _empty("PROBE_FAILED")
        with self._lock:
            if self._closed:
                return
            now = self._clock()
            self._last_attempt = now
            self._error = value.get("error")
            if not self._error:
                self._value = value
                self._observed_at = now

    def snapshot(self, *, include_processes=False):
        with self._lock:
            now = self._clock()
            if self._last_clock is not None and now < self._last_clock:
                self._value = _empty()
                self._observed_at = None
                self._last_attempt = None
            self._last_clock = now
            running = self._thread is not None and self._thread.is_alive()
            if (self._enabled and not self._closed and not running
                    and (self._last_attempt is None or now - self._last_attempt >= POLL_SECONDS)):
                self._last_attempt = now
                self._thread = threading.Thread(target=self._read, name="gg-gpu-counter-probe", daemon=True)
                try:
                    self._thread.start()
                except RuntimeError:
                    self._thread = None
                    self._error = "PROBE_UNAVAILABLE"
                    running = False
                else:
                    running = True
            age = max(0.0, now - self._observed_at) if self._observed_at is not None else None
            fresh = not self._closed and self._enabled and age is not None and age <= STALE_SECONDS
            value = copy.deepcopy({key: value for key, value in self._value.items()
                if key != "gpu_processes" or include_processes}) if fresh else _empty()
            if not include_processes:
                value.pop("gpu_processes", None)
            status = ("CLOSED" if self._closed else "UNSUPPORTED" if not self._enabled else
                "STALE" if age is not None and not fresh else
                "PARTIAL" if fresh and (self._error or value["partial"]) else
                "READY" if fresh else "PENDING" if running else "UNAVAILABLE")
            meta = {"status": status, "provider": PROVIDER, "sampled_at": self._observed_at,
                "age_ms": round(age * 1000, 3) if age is not None else None,
                "error": self._error, "partial": value["partial"],
                "collection_ms": value["collection_ms"], "in_flight": running,
                "stale_after_ms": STALE_SECONDS * 1000,
                "busy_metric": "busiest hardware engine; per-process percentages summed, capped at 100",
                "pid_identity": "reported counter PID only; process lifetime not verified",
                "process_memory_scope": "includes cross-process shared allocations; do not sum PID rows as physical GPU usage",
                "memory_metric": "driver-reported allocation; capacity and model/KV-cache identity not measured"}
            return {"gpu_busy": value["gpu_busy"], "gpus": value["gpus"],
                    **({"gpu_processes": value["gpu_processes"]} if include_processes else {}),
                    "gpu_sample": meta}

    def close(self):
        with self._lock:
            self._closed = True
            self._cancel.set()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=TIMEOUT_SECONDS + 4.0)


_sampler = GpuSampler()
atexit.register(_sampler.close)


def snapshot(*, include_processes=False):
    return _sampler.snapshot(include_processes=include_processes)


class _RawCounter(ctypes.Structure):
    _fields_ = [('status', wintypes.DWORD), ('timestamp', wintypes.FILETIME),
                ('first', ctypes.c_int64), ('second', ctypes.c_int64), ('multiple', wintypes.DWORD)]


class _RawEngine(ctypes.Structure):
    _fields_ = [('name', wintypes.LPWSTR), ('counter', _RawCounter)]


@contextmanager
def _engine_query():
    pdh = ctypes.WinDLL('pdh.dll')
    handle = wintypes.HANDLE
    methods = {
        'PdhOpenQueryW': [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(handle)],
        'PdhAddEnglishCounterW': [handle, wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(handle)],
        'PdhCollectQueryData': [handle],
        'PdhGetRawCounterArrayW': [handle, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p],
        'PdhCloseQuery': [handle],
    }
    for name, argument_types in methods.items():
        method = getattr(pdh, name)
        method.argtypes = argument_types
        method.restype = wintypes.DWORD
    query, engine = handle(), handle()
    if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)):
        raise OSError('GPU_QUERY_UNAVAILABLE')
    try:
        if pdh.PdhAddEnglishCounterW(query, r'\GPU Engine(*)\Utilization Percentage', 0, ctypes.byref(engine)):
            raise OSError('GPU_COUNTER_UNAVAILABLE')

        def frame():
            size, count = wintypes.DWORD(), wintypes.DWORD()
            before = time.time_ns()
            status = pdh.PdhCollectQueryData(query)
            after = time.time_ns()
            if status or after < before:
                raise OSError('GPU_COLLECTION_FAILED')
            status = pdh.PdhGetRawCounterArrayW(engine, ctypes.byref(size), ctypes.byref(count), None)
            if status != _PDH_MORE_DATA or not 0 < size.value <= MAX_OUTPUT_BYTES:
                raise OSError('GPU_COUNTER_ARRAY_UNAVAILABLE')
            buffer = ctypes.create_string_buffer(size.value)
            status = pdh.PdhGetRawCounterArrayW(engine, ctypes.byref(size), ctypes.byref(count), buffer)
            if status or not 0 < count.value <= MAX_ENGINES or count.value * ctypes.sizeof(_RawEngine) > len(buffer):
                raise OSError('GPU_COUNTER_ARRAY_INVALID')
            items = ctypes.cast(buffer, ctypes.POINTER(_RawEngine * count.value)).contents
            # PDH's absolute query timestamp can be in local Windows time.
            # Bracket the collection with UTC and retain raw timer ticks for rates.
            return (before + after) // 2, (after - before + 1) // 2, _engine_counters(items)

        yield frame
    finally:
        pdh.PdhCloseQuery(query)


def _engine_counters(items):
    counters = {}
    for item in items:
        match = _ENGINE_NAME.fullmatch(item.name or '')
        if not match:
            raise ValueError('GPU_COUNTER_INSTANCE_INVALID')
        pid, adapter, engine = match.groups()
        key = (int(pid), adapter.lower(), int(engine))
        raw = item.counter
        if not 0 <= key[0] <= 2**32 - 1 or key in counters or raw.status not in (0, 1) or raw.first < 0 or raw.second <= 0:
            raise ValueError('GPU_COUNTER_INSTANCE_INVALID')
        counters[key] = (raw.first, raw.second)
    return counters


def _interval_busy(previous, current, process_ids=None):
    if process_ids is not None:
        previous = {key: value for key, value in previous.items() if key[0] in process_ids}
        current = {key: value for key, value in current.items() if key[0] in process_ids}
    if not previous or previous.keys() != current.keys():
        return None
    engines = {}
    for (pid, adapter, index), (busy, timestamp) in current.items():
        old_busy, old_timestamp = previous[(pid, adapter, index)]
        elapsed = timestamp - old_timestamp
        if elapsed <= 0 or busy < old_busy:
            return None
        key = (adapter, index)
        # The raw 100 ns timer counts elapsed engine running time for this
        # PID context. Different hardware engines cannot be added together.
        engines[key] = engines.get(key, 0.0) + (busy - old_busy) * 100.0 / elapsed
    return round(min(100.0, max(engines.values())), 4)


def _opencl_worker_identity(parent_pid, parent_started, sampled_from_ns):
    """Return a single attributable worker at the recorded endpoint."""
    from pathlib import Path
    import psutil
    from backend import gg_opencl_sha256

    expected_script = os.path.normcase(str(Path(gg_opencl_sha256.__file__).resolve()))
    try:
        parent = psutil.Process(parent_pid)
        if parent.create_time() != parent_started:
            return None
        workers = []
        for child in parent.children():
            try:
                arguments = child.cmdline()
                if (len(arguments) != 5 or arguments[1:3] != ['-I', '-B']
                        or os.path.normcase(arguments[3]) != expected_script
                        or arguments[4] != gg_opencl_sha256._SEARCH_ARG):
                    continue
                started = child.create_time()
                if child.ppid() == parent_pid and parent_started <= started and int(started * _NANOSECONDS) <= sampled_from_ns:
                    workers.append((child.pid, started))
            except psutil.NoSuchProcess:
                continue
        if len(workers) == 1 and psutil.Process(parent_pid).create_time() == parent_started:
            return workers[0]
    except psutil.Error:
        return None
    return None


def engine_window(duration_seconds, process_groups, *, start_at_unix_ms=None, opencl_workers=None):
    """Read a finite GPU timeline with fresh WDDM counters and owned PID lifetimes.

    The caller supplies disjoint process groups from its running roles. Missing
    endpoints, restarted processes and changing context sets produce unknown
    utilization for the affected interval. An opencl_workers role measures only
    the exact OpenCL child of its supplied parent, including children launched
    after the window starts. The combined reading uses the union of these
    same verified scopes before selecting the busiest engine. No PID or
    instance name is returned.
    """
    if os.name != 'nt':
        raise OSError('GPU_COUNTER_UNSUPPORTED')
    if type(duration_seconds) is not int or not 1 <= duration_seconds <= 120:
        raise ValueError('GPU_WINDOW_DURATION')
    opencl_workers = {} if opencl_workers is None else opencl_workers
    if (type(process_groups) is not dict or type(opencl_workers) is not dict
            or not 1 <= len(process_groups) + len(opencl_workers) <= 16
            or process_groups.keys() & opencl_workers.keys()
            or any(type(role) is not str or re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,15}', role) is None
                   for role in (*process_groups, *opencl_workers))
            or any(type(pids) not in (list, tuple) or not pids for pids in process_groups.values())):
        raise ValueError('GPU_WINDOW_PROCESS_GROUPS')
    pids = [pid for members in process_groups.values() for pid in members] + list(opencl_workers.values())
    if (len(pids) > MAX_PROCESSES or any(type(pid) is not int or not 0 < pid < 2**32 for pid in pids)
            or len(pids) != len(set(pids))):
        raise ValueError('GPU_WINDOW_PROCESS_GROUPS')
    if start_at_unix_ms is not None and (type(start_at_unix_ms) is not int or start_at_unix_ms <= 0):
        raise ValueError('GPU_WINDOW_START')
    import psutil

    def process_start(pid):
        try:
            return psutil.Process(pid).create_time()
        except psutil.Error:
            return None

    started = {pid: process_start(pid) for pid in pids}
    if any(value is None for value in started.values()):
        raise ValueError('GPU_WINDOW_PROCESS_UNAVAILABLE')
    fixed = {role: tuple((pid, started[pid]) for pid in members) for role, members in process_groups.items()}
    group_basis = {**dict.fromkeys(fixed, 'FIXED_PIDS'), **dict.fromkeys(opencl_workers, 'DIRECT_OPENCL_WORKER')}
    intervals = []
    with _engine_query() as read:
        wall = time.time_ns()
        start = wall if start_at_unix_ms is None else start_at_unix_ms * 10**6
        delay = start - wall
        if not 0 <= delay <= 600 * _NANOSECONDS:
            raise ValueError('GPU_WINDOW_START')
        monotonic_start = time.monotonic_ns() + delay
        previous = previous_time = previous_uncertainty = None
        previous_roles = {}
        for offset in range(duration_seconds + 1):
            planned = monotonic_start + offset * _NANOSECONDS
            remaining = planned - time.monotonic_ns()
            if remaining > 0:
                time.sleep(remaining / _NANOSECONDS)
            try:
                observed, uncertainty, counters = read()
                live = {(pid, started[pid]) for pid in pids if process_start(pid) == started[pid]}
                roles = {role: members for role, members in fixed.items() if all(member in live for member in members)}
                for role, parent in opencl_workers.items():
                    if (parent, started[parent]) in live:
                        worker = _opencl_worker_identity(parent, started[parent], observed - uncertainty)
                        if worker is not None and worker[0] not in started:
                            roles[role] = (worker,)
            except (OSError, ValueError):
                observed, uncertainty, counters, roles = None, None, None, {}
            if offset:
                row = {'second': offset - 1, 'from_unix_ns': previous_time, 'through_unix_ns': observed,
                       'from_uncertainty_ns': previous_uncertainty, 'through_uncertainty_ns': uncertainty,
                       'aligned_to_schedule': False, 'physical_busy_percent': None, 'cohort_busy_percent': None,
                       'process_group_busy_percent': dict.fromkeys(group_basis)}
                if previous is not None and counters is not None and observed > previous_time:
                    expected = start + offset * _NANOSECONDS
                    row['aligned_to_schedule'] = (
                        abs(previous_time - (expected - _NANOSECONDS)) + previous_uncertainty <= _ALIGNMENT_TOLERANCE_NS
                        and abs(observed - expected) + uncertainty <= _ALIGNMENT_TOLERANCE_NS)
                    row['physical_busy_percent'] = _interval_busy(previous, counters)
                    for role, members in roles.items():
                        if members == previous_roles.get(role):
                            process_ids = {pid for pid, _ in members}
                            row['process_group_busy_percent'][role] = _interval_busy(previous, counters, process_ids)
                    if roles.keys() == group_basis.keys() and roles == previous_roles:
                        process_ids = {pid for members in roles.values() for pid, _ in members}
                        row['cohort_busy_percent'] = _interval_busy(previous, counters, process_ids)
                intervals.append(row)
            previous_time, previous_uncertainty, previous, previous_roles = observed, uncertainty, counters, roles
    return {'schema': 'gg.local.windows-gpu-window.v1', 'provider': _WINDOW_PROVIDER,
            'metric': 'BUSIEST_HARDWARE_ENGINE_PER_SCOPE',
            'planned_start_unix_ns': start, 'duration_seconds': duration_seconds,
            'alignment_tolerance_ns': _ALIGNMENT_TOLERANCE_NS, 'intervals': intervals,
            **({'process_group_basis': group_basis} if opencl_workers else {})}


def main():
    import argparse

    parser = argparse.ArgumentParser(description='Measure a bounded live Windows GPU interval timeline.')
    parser.add_argument('--seconds', required=True, type=int)
    parser.add_argument('--start-at-unix-ms', type=int)
    parser.add_argument('--process', action='append', nargs=2, default=[], metavar=('ROLE', 'PID'))
    parser.add_argument('--opencl-worker', action='append', nargs=2, default=[], metavar=('ROLE', 'PARENT_PID'),
                        help='count the stock OpenCL child of this publisher, including after scheduled start')
    args = parser.parse_args()
    groups, workers = {}, {}
    for role, pid in (*args.process, *args.opencl_worker):
        if re.fullmatch(r'[0-9]{1,10}', pid) is None:
            parser.error('each process requires a role and a numeric PID')
    for role, pid in args.process:
        groups.setdefault(role, []).append(int(pid))
    for role, pid in args.opencl_worker:
        if role in workers:
            parser.error('each OpenCL role takes one owning parent PID')
        workers[role] = int(pid)
    try:
        result = engine_window(args.seconds, groups, start_at_unix_ms=args.start_at_unix_ms, opencl_workers=workers)
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')
    print(json.dumps(result, separators=(',', ':'), allow_nan=False))


if __name__ == '__main__':
    main()
