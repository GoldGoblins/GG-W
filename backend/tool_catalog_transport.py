"""Finite, caller-owned stdio for the existing tool catalog and continuations.

No executable is selected by catalog metadata. The caller supplies its already
selected command and source pins; the bundled recipe fixes these itself.
There is no network transport, server registration, retry or authority grant.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path
import queue
import subprocess
import threading
import time

from backend.platform_process import background_options
from backend.platform_support import terminate_process_tree

PROTOCOL_META = 'io.modelcontextprotocol/protocolVersion'
CAPABILITIES_META = 'io.modelcontextprotocol/clientCapabilities'
CLIENT_META = 'io.modelcontextprotocol/clientInfo'
SUBSCRIPTION_META = 'io.modelcontextprotocol/subscriptionId'


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('TOOL_CATALOG_DUPLICATE_FIELD')
        result[key] = value
    return result


class StdioToolSession:
    """One context owns one process and a bounded stdout reader until close.

    Calls are serialized. A lost/malformed/late response permanently closes the
    session for input, so an uncertain tools/call is never silently repeated.
    One tools-list subscription can share the stream with ordinary requests.
    Its acknowledged filter and originating request ID are checked on every
    notification; transport loss never starts a replacement process.
    """
    def __init__(self, argv, *, cwd, pins, timeout=10, max_bytes=4*1024*1024,
                 max_calls=128, capabilities=None):
        if (not isinstance(argv, (list, tuple)) or not argv or any(not isinstance(x, str) for x in argv)
                or not isinstance(pins, dict) or not pins
                or type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 30
                or type(max_bytes) is not int or not 1024 <= max_bytes <= 8*1024*1024
                or type(max_calls) is not int or not 1 <= max_calls <= 256):
            raise ValueError('TOOL_CATALOG_TRANSPORT_LIMIT_INVALID')
        self.argv, self.cwd = list(argv), Path(cwd)
        self.pins = {Path(p): h for p, h in pins.items()}
        self.timeout, self.max_bytes, self.max_calls = timeout, max_bytes, max_calls
        self.capabilities = json.loads(_encoded({} if capabilities is None else capabilities))
        if not isinstance(self.capabilities, dict) or len(_encoded(self.capabilities)) > 16384:
            raise ValueError('TOOL_CATALOG_CAPABILITIES_INVALID')
        self.process = None
        self.reader = None
        self.writer = None
        self._closed = False
        self._failure = None
        self._done = threading.Event()
        self._messages = queue.Queue(maxsize=32)
        self._lock = threading.Lock()
        self._close_lock = threading.Lock()
        self._deadline_timer = None
        self._expired = False
        self._timeout_delivered = False
        self._next_id = 0
        self.received_bytes = 0
        self.notification_handler = None
        self._subscription_id = None
        self._subscription_ack = False
        self._subscription_supported = False
        self._subscription_ended = False

    def _sources(self):
        for path, digest in self.pins.items():
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError('TOOL_CATALOG_SOURCE_CHANGED')

    def __enter__(self):
        if self.process is not None or self._closed:
            raise ValueError('TOOL_CATALOG_SESSION_USED')
        self._sources()
        self.deadline = time.monotonic() + self.timeout
        try:
            self.process = subprocess.Popen(self.argv, cwd=self.cwd, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0, shell=False,
                **background_options())
            self.reader = threading.Thread(target=self._read, name='gg-tool-stdio', daemon=True)
            self.reader.start()
            self._deadline_timer=threading.Timer(max(0,self.deadline-time.monotonic()),self._expire)
            self._deadline_timer.daemon=True
            self._deadline_timer.start()
        except BaseException:
            self.close()
            raise
        return self

    def _read(self):
        pending = bytearray()
        try:
            while True:
                chunk = os.read(self.process.stdout.fileno(), 4096)
                if not chunk:
                    if pending:
                        raise ValueError('TOOL_CATALOG_INCOMPLETE_FRAME')
                    return
                self.received_bytes += len(chunk)
                if self.received_bytes > self.max_bytes:
                    raise ValueError('TOOL_CATALOG_BYTE_LIMIT')
                pending.extend(chunk)
                if len(pending) > 1024*1024:
                    raise ValueError('TOOL_CATALOG_FRAME_LIMIT')
                while b'\n' in pending:
                    raw, _, pending = pending.partition(b'\n')
                    value = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique,
                                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError('TOOL_CATALOG_JSON_INVALID')))
                    if not isinstance(value, dict):
                        raise ValueError('TOOL_CATALOG_TRANSPORT_INVALID')
                    try:
                        self._messages.put_nowait(value)
                    except queue.Full:
                        raise ValueError('TOOL_CATALOG_MESSAGE_LIMIT') from None
        except (OSError, ValueError, UnicodeError) as error:
            self._failure = str(error) if str(error).startswith('TOOL_') else 'TOOL_CATALOG_TRANSPORT_INVALID'
        finally:
            self._done.set()

    def _check(self):
        if self._closed or self.process is None:
            if self._expired and not self._timeout_delivered:
                self._timeout_delivered=True
                raise ValueError('TOOL_CATALOG_TIMEOUT')
            raise ValueError('TOOL_CATALOG_SESSION_CLOSED')
        if self._failure:
            raise ValueError(self._failure)
        if self._subscription_ended:
            raise ValueError('TOOL_CATALOG_SUBSCRIPTION_CLOSED')
        if time.monotonic() >= self.deadline:
            raise ValueError('TOOL_CATALOG_TIMEOUT')
        self._sources()

    def _notice(self, message):
        params = message.get('params')
        meta = params.get('_meta') if isinstance(params, dict) else None
        sid = meta.get(SUBSCRIPTION_META) if isinstance(meta, dict) else None
        if (message.get('jsonrpc') != '2.0' or 'id' in message or self._subscription_id is None
                or type(sid) is not int or sid != self._subscription_id):
            raise ValueError('TOOL_CATALOG_SUBSCRIPTION_MISMATCH')
        if message.get('method') == 'notifications/subscriptions/acknowledged':
            accepted = params.get('notifications')
            if (self._subscription_ack or not isinstance(accepted, dict)
                    or set(accepted) - {'toolsListChanged'}
                    or type(accepted.get('toolsListChanged', False)) is not bool):
                raise ValueError('TOOL_CATALOG_SUBSCRIPTION_ACK_INVALID')
            self._subscription_ack = True
            self._subscription_supported = accepted.get('toolsListChanged', False)
            return
        if (not self._subscription_ack or not self._subscription_supported
                or message.get('method') != 'notifications/tools/list_changed'
                or self.notification_handler is None or self.notification_handler(message) is not True):
            raise ValueError('TOOL_CATALOG_UNADVERTISED_NOTIFICATION')

    def _subscription_completion(self, message):
        if self._subscription_id is None or message.get('id') != self._subscription_id:
            return False
        result = message.get('result')
        meta = result.get('_meta') if isinstance(result, dict) else None
        if (message.get('jsonrpc') != '2.0' or type(message.get('id')) is not int
                or not isinstance(result, dict) or result.get('resultType') != 'complete'
                or not isinstance(meta, dict) or type(meta.get(SUBSCRIPTION_META)) is not int
                or meta[SUBSCRIPTION_META] != self._subscription_id
                or not self._subscription_ack):
            raise ValueError('TOOL_CATALOG_SUBSCRIPTION_END_INVALID')
        self._subscription_ended = True
        if self.notification_handler is not None:
            self.notification_handler()
        raise ValueError('TOOL_CATALOG_SUBSCRIPTION_CLOSED')

    def _message(self, method, params):
        if (not isinstance(method, str) or not isinstance(params, dict)
                or '_meta' in params or self._next_id >= self.max_calls):
            raise ValueError('TOOL_CATALOG_REQUEST_INVALID')
        self._next_id += 1
        return {'jsonrpc': '2.0', 'id': self._next_id, 'method': method,
            'params': {**copy.deepcopy(params), '_meta': {PROTOCOL_META: '2026-07-28',
                CAPABILITIES_META: copy.deepcopy(self.capabilities),
                CLIENT_META: {'name': 'gg-tool-recipe', 'version': '1.0'}}}}

    def subscribe_tools(self):
        """Await the first correlated acknowledgment on this owned stream.

        The filter may be declined by omission. It never silently becomes an
        active subscription, nor does the client accept unrequested filters.
        """
        with self._lock:
            try:
                self._check()
                if self._subscription_ack:
                    return {'accepted':self._subscription_supported,'transport_calls':0}
                if self.notification_handler is None or self._subscription_id is not None:
                    raise ValueError('TOOL_CATALOG_SUBSCRIPTION_INVALID')
                message = self._message('subscriptions/listen', {'notifications': {'toolsListChanged': True}})
                self._subscription_id = message['id']
                self._write(_encoded(message)+b'\n')
                while not self._subscription_ack:
                    self._check()
                    try: reply = self._messages.get(timeout=max(.001,min(.05,self.deadline-time.monotonic())))
                    except queue.Empty:
                        if self._done.is_set():
                            self._check()
                            raise ValueError('TOOL_CATALOG_TRANSPORT_CLOSED')
                        continue
                    if 'id' in reply:
                        self._subscription_completion(reply)
                        raise ValueError('TOOL_CATALOG_SUBSCRIPTION_ACK_INVALID')
                    self._notice(reply)
                return {'accepted':self._subscription_supported,'transport_calls':1}
            except BaseException:
                self.close()
                raise

    def _write(self, raw):
        done = threading.Event()
        errors = []
        def write():
            try:
                self.process.stdin.write(raw)
                self.process.stdin.flush()
            except (OSError, ValueError):
                errors.append('TOOL_CATALOG_TRANSPORT_CLOSED')
            finally:
                done.set()
        self.writer = threading.Thread(target=write, name='gg-tool-stdio-input', daemon=True)
        self.writer.start()
        while not done.wait(.01):
            self._check()
        if errors:
            raise ValueError(errors[0])

    def poll_notifications(self):
        """Drain already received notifications before metadata is reused."""
        with self._lock:
            try:
                self._check()
                while True:
                    try: message = self._messages.get_nowait()
                    except queue.Empty: break
                    if 'id' in message:
                        self._subscription_completion(message)
                    self._notice(message)
                if self._done.is_set():
                    self._check()
                    raise ValueError('TOOL_CATALOG_TRANSPORT_CLOSED')
            except BaseException:
                self.close()
                raise

    def request(self, method, params):
        with self._lock:
            try:
                self._check()
                message = self._message(method, params)
                raw = _encoded(message) + b'\n'
                if len(raw) > 65536:
                    raise ValueError('TOOL_CATALOG_REQUEST_LIMIT')
                self._write(raw)
                while True:
                    self._check()
                    try: reply = self._messages.get(timeout=max(.001, min(.05, self.deadline-time.monotonic())))
                    except queue.Empty:
                        if self._done.is_set():
                            self._check()
                            raise ValueError('TOOL_CATALOG_TRANSPORT_CLOSED')
                        continue
                    if 'id' not in reply:
                        self._notice(reply)
                        continue
                    self._subscription_completion(reply)
                    if reply.get('jsonrpc') != '2.0' or type(reply.get('id')) is not int or reply['id'] != self._next_id:
                        raise ValueError('TOOL_CATALOG_RESPONSE_MISMATCH')
                    self._check()
                    error = reply.get('error')
                    if (isinstance(error, dict) and error.get('code') == -32602
                            and method == 'tools/list' and 'cursor' in params):
                        raise ValueError('TOOL_CATALOG_CURSOR_STALE')
                    if 'error' in reply or not isinstance(reply.get('result'), dict):
                        raise ValueError('TOOL_CATALOG_TRANSPORT_INVALID')
                    return reply['result']
            except BaseException as error:
                # Invalid cursor is a read-only refresh signal; the cache may
                # restart its one bounded read on the still-bound transport.
                if str(error) != 'TOOL_CATALOG_CURSOR_STALE':
                    self.close()
                raise

    def close(self):
        with self._close_lock:
            if not self._closed:
                self._closed = True
                if self._deadline_timer is not None:self._deadline_timer.cancel()
                if self.process is not None:
                    # Terminate first when a pipe writer is blocked. Closing
                    # that BufferedIO object first could wait on its write.
                    if self.writer is not None and self.writer.is_alive() and self.process.poll() is None:
                        terminate_process_tree(self.process.pid, force=True)
                    if self.process.stdin is not None:
                        try: self.process.stdin.close()
                        except OSError: pass
                    try: self.process.wait(timeout=.4)
                    except subprocess.TimeoutExpired:
                        terminate_process_tree(self.process.pid, force=True)
                        self.process.wait(timeout=3)
                    if self.reader is not None and self.reader.ident is not None:self.reader.join(timeout=1)
                    if self.writer is not None and self.writer.ident is not None:self.writer.join(timeout=1)
                    if self.process.stdout is not None:self.process.stdout.close()
        if (self._deadline_timer is not None and self._deadline_timer.ident is not None
                and self._deadline_timer is not threading.current_thread()):
            self._deadline_timer.join(timeout=1)

    def _expire(self):
        if not self._closed:
            self._expired=True
            self.close()

    def __exit__(self, *_):
        self.close()


class ToolInputCall:
    """Continue one selected call only from explicit requested input answers.

    The original name/arguments/context stay frozen. A continuation adds only
    the server's requestState and answers to its exact inputRequests. Neither
    well-formed answers nor a complete result authorizes a tool effect.
    """
    def __init__(self, request, name, arguments, *, identity, max_rounds=4):
        if (not callable(request) or not isinstance(name, str) or not name
                or not isinstance(arguments, dict) or not isinstance(identity, str) or not identity
                or type(max_rounds) is not int or not 1 <= max_rounds <= 8):
            raise ValueError('TOOL_INPUT_CALL_INVALID')
        self.request = request
        self._original = json.loads(_encoded({'name': name, 'arguments': arguments}))
        if len(_encoded(self._original)) > 65536:
            raise ValueError('TOOL_INPUT_CALL_LIMIT')
        self._identity, self.max_rounds = identity, max_rounds
        self.rounds, self._pending, self.finished = 0, None, False

    @property
    def pending(self):
        return copy.deepcopy(self._pending)

    def _send(self, extra):
        if self.finished or self.rounds >= self.max_rounds:
            self.finished, self._pending = True, None
            raise ValueError('TOOL_INPUT_CALL_FINISHED')
        self.rounds += 1
        try:
            result = self.request('tools/call', {**copy.deepcopy(self._original), **extra})
            if not isinstance(result, dict) or result.get('resultType') not in ('complete', 'input_required'):
                raise ValueError('TOOL_INPUT_RESULT_INVALID')
            result = json.loads(_encoded(result))
            if len(_encoded(result)) > 1024*1024:
                raise ValueError('TOOL_INPUT_RESULT_LIMIT')
            if result['resultType'] == 'input_required':
                requests = result.get('inputRequests')
                if (not isinstance(requests, dict) or not 1 <= len(requests) <= 16
                        or any(not isinstance(key, str) or not key or not isinstance(row, dict)
                               for key, row in requests.items())):
                    raise ValueError('TOOL_INPUT_REQUESTS_INVALID')
                self._pending = result
            else:
                self.finished, self._pending = True, None
            return copy.deepcopy(result)
        except BaseException:
            self.finished, self._pending = True, None
            raise

    def start(self):
        if self.rounds:
            raise ValueError('TOOL_INPUT_CALL_STARTED')
        return self._send({})

    def continue_with(self, responses, *, identity):
        if self.finished or self._pending is None:
            raise ValueError('TOOL_INPUT_CALL_NOT_PENDING')
        if identity != self._identity:
            self.finished, self._pending = True, None
            raise ValueError('TOOL_INPUT_CONTEXT_CHANGED')
        if not isinstance(responses, dict) or set(responses) != set(self._pending['inputRequests']):
            raise ValueError('TOOL_INPUT_RESPONSES_INVALID')
        extra = {'inputResponses': json.loads(_encoded(responses))}
        if 'requestState' in self._pending:
            extra['requestState'] = copy.deepcopy(self._pending['requestState'])
        return self._send(extra)
