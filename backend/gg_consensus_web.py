"""Owned loopback page for public CometBFT certificate verification in WASM.

An active GG controller supplies the trust anchor. Nothing is installed, fetched
or started at import. The page cannot choose a wallet, remote node or trust set.
"""
from __future__ import annotations

import atexit
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import socket
import threading

from backend.application_paths import PROJECT_ROOT, TOOLS_ROOT

ASSETS=PROJECT_ROOT/'knowledge/gg-consensus-web'
SOURCES=PROJECT_ROOT/'support/gg-consensus'
TOOLS=TOOLS_ROOT/'gg-consensus'
MAX_PACKET_BYTES=256*1024
MAX_CONNECTIONS=4
VERIFY_TIMEOUT_MS=3000
_LOCK=threading.RLock()
_server=None
_thread=None
_trust=None

_PUBLIC_FILES={
    '/':('index.html','text/html; charset=utf-8'),
    '/index.html':('index.html','text/html; charset=utf-8'),
    '/style.css':('style.css','text/css; charset=utf-8'),
    '/viewer.js':('viewer.js','text/javascript; charset=utf-8'),
    '/proof-policy.js':('proof-policy.js','text/javascript; charset=utf-8'),
    '/verify-worker.js':('verify-worker.js','text/javascript; charset=utf-8'),
}
_TOOL_FILES={
    '/verifier.wasm':('verifier.wasm','application/wasm'),
    '/wasm_exec.js':('wasm_exec.js','text/javascript; charset=utf-8'),
}
CSP=("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; "
     "connect-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; "
     "frame-ancestors 'none'; form-action 'none'")


def _pack(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')


def _pin(trust):
    from backend.gg_dag_segmented import validate_native_pin
    from backend.gg_financial_dag import account_address
    from backend.gg_financial_wire import MAX_PAYMENTS
    names={'expected_financial_account','expected_financial_receipt','expected_financial_registry','expected_financial_block','expected_financial_reward'}
    if not isinstance(trust,dict) or set(trust)-{'genesis','genesis_hash'}-names:raise ValueError('GG_PROOF_PIN_MISMATCH')
    pinned=validate_native_pin({name:trust[name] for name in ('genesis','genesis_hash') if name in trust})
    def digest(value):
        if type(value) is not str or not re.fullmatch(r'[0-9a-f]{64}',value):raise ValueError('GG_PROOF_PIN_MISMATCH')
        return value
    for name in names&set(trust):
        value=trust[name]
        if name=='expected_financial_account':account_address(value)
        elif name=='expected_financial_block':digest(value)
        elif name=='expected_financial_receipt':
            if (not isinstance(value,dict) or set(value)!={'block','index','transaction_id'} or type(value['index']) is not int
                    or not 0<=value['index']<MAX_PAYMENTS):raise ValueError('GG_PROOF_PIN_MISMATCH')
            digest(value['block']);digest(value['transaction_id'])
        elif name=='expected_financial_registry':
            if (not isinstance(value,dict) or set(value)!={'namespace','key'} or value['namespace'] not in
                    ('producers','roles','epoch_work','rewards','operations','holder_fees')):raise ValueError('GG_PROOF_PIN_MISMATCH')
            digest(value['key'])
            if value['namespace']=='holder_fees' and trust.get('expected_financial_account')!=value['key']:
                raise ValueError('GG_PROOF_PIN_MISMATCH')
        else:
            if (not isinstance(value,dict) or set(value)!={'index','address'} or type(value['index']) is not str
                    or not re.fullmatch(r'[1-9][0-9]{0,19}',value['index']) or int(value['index'])>2**64-1):raise ValueError('GG_PROOF_PIN_MISMATCH')
            account_address(value['address'])
        pinned[name]=json.loads(_pack(value))
    return pinned


def _light_fingerprint():
    # Match the builder's exact ordered public verifier graph; native-only
    # transport/store files stay out. Fingerprint serialization stays strict.
    files=[SOURCES/'go.mod',SOURCES/'go.sum',SOURCES/'toolchain.json',SOURCES/'install_toolchain.py',SOURCES/'sdk_overlay.py',SOURCES/'sdk_patches.json',SOURCES/'ledger.go',SOURCES/'canonical_stream.go',SOURCES/'canonical_financial_hex.go',SOURCES/'financial_decoded_payments.go',SOURCES/'signature_profile.go',SOURCES/'dag_execution.go',SOURCES/'dag_execution_policy.go',SOURCES/'dag_segmented_execution.go',SOURCES/'dag_segmented_state.go',SOURCES/'dag_segmented_proof.go',SOURCES/'dag_segmented_base_proof.go',SOURCES/'dag_segmented_closed_proof.go',SOURCES/'dag_tx_verify.go',SOURCES/'dag_history.go',SOURCES/'dag_order_root.go',SOURCES/'dag_proof.go',SOURCES/'financial_accounts.go',SOURCES/'financial_accounts_workspace.go',SOURCES/'financial_registry.go',SOURCES/'financial_protocol.go',SOURCES/'financial_protocol_wallets.go',SOURCES/'financial_protocol_rule_upgrades.go',SOURCES/'financial_protocol_holder_fees.go',SOURCES/'financial_protocol_holder_positions.go',SOURCES/'financial_protocol_holder_claim.go',SOURCES/'financial_protocol_money.go',SOURCES/'financial_protocol_supply.go',SOURCES/'financial_protocol_money_batch.go',SOURCES/'financial_payment_codec.go',SOURCES/'financial_protocol_block.go',SOURCES/'financial_protocol_operations.go',SOURCES/'financial_protocol_proof.go',SOURCES/'financial_protocol_block_proof.go',SOURCES/'financial_protocol_reward.go',SOURCES/'financial_economy.go',SOURCES/'financial_mining.go',SOURCES/'financial_admission.go',SOURCES/'financial_committee_proof.go',SOURCES/'financial_account_model.go',SOURCES/'financial_account_proof.go',SOURCES/'financial_execution.go',SOURCES/'financial_dag.go',SOURCES/'financial_state.go',SOURCES/'financial_receipt.go',SOURCES/'financial_producer.go',SOURCES/'membership.go',SOURCES/'verify.go',SOURCES/'light/wasm_main.go']
    entries={path.relative_to(SOURCES).as_posix():hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    return hashlib.sha256(_pack(entries)).hexdigest()


def _checked_artifacts():
    manifest_path=TOOLS/'light-manifest.json'
    if not manifest_path.is_file() or manifest_path.stat().st_size>16*1024:
        raise ValueError('GG_LIGHT_BUILD_REQUIRED')
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    from backend.gg_consensus import _sdk_patch_receipt_matches
    patches = json.loads((SOURCES/'sdk_patches.json').read_text(encoding='utf-8'))['patches']
    if not _sdk_patch_receipt_matches(manifest, patches):
        raise ValueError('GG_LIGHT_REBUILD_REQUIRED')
    if (manifest.get('schema')!='gg.consensus.light-build.v1' or manifest.get('source_sha256')!=_light_fingerprint()
        or manifest.get('cometbft')!='v0.40.0' or manifest.get('goos')!='js' or manifest.get('goarch')!='wasm'):
        raise ValueError('GG_LIGHT_REBUILD_REQUIRED')
    for filename,limit,hash_key,size_key in [('verifier.wasm',32*1024*1024,'wasm_sha256','wasm_bytes'),('wasm_exec.js',128*1024,'runtime_sha256','runtime_bytes')]:
        path=TOOLS/filename
        if not path.is_file() or not 0<path.stat().st_size<=limit or path.stat().st_size!=manifest.get(size_key):
            raise ValueError('GG_LIGHT_ARTIFACT_INVALID')
        digest=hashlib.sha256()
        with path.open('rb') as incoming:
            for chunk in iter(lambda:incoming.read(64*1024),b''):digest.update(chunk)
        if digest.hexdigest()!=manifest.get(hash_key):raise ValueError('GG_LIGHT_ARTIFACT_CHANGED')
    for filename,_ in _PUBLIC_FILES.values():
        path=ASSETS/filename
        if not path.is_file() or path.stat().st_size>128*1024:raise ValueError('GG_LIGHT_PAGE_MISSING')
    return manifest


def _prefill(pinned,packet):
    if packet is None:return None
    if (type(packet) is not dict or packet.get('genesis_hash')!=pinned['genesis_hash']
            or packet.get('genesis')!=pinned['genesis'] or 'committee_trust_path' in packet):
        raise ValueError('GG_PROOF_PIN_MISMATCH')
    for kind in ('account','receipt','registry','block','reward'):
        field='financial_'+kind;selector='expected_'+field
        if ((field in packet)!=(selector in pinned) or packet.get(selector)!=pinned.get(selector)):
            raise ValueError('GG_PROOF_PIN_MISMATCH')
    raw=_pack(packet)
    if not 0<len(raw)<=MAX_PACKET_BYTES:raise ValueError('GG_PROOF_LIMIT')
    return raw


class _Server(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False
    request_queue_size=4

    def __init__(self,trust,packet=None):
        self.slots=threading.BoundedSemaphore(MAX_CONNECTIONS)
        self.trust_json=_pack(trust)
        self.packet_json=packet
        super().__init__(('127.0.0.1',0),_Handler)

    def get_request(self):
        request,address=super().get_request();request.settimeout(2)
        return request,address

    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            try:request.sendall(b'HTTP/1.0 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
            except OSError:pass
            self.shutdown_request(request);return
        try:super().process_request(request,address)
        except Exception:
            self.slots.release();raise

    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()

    def handle_error(self,request,address):
        pass


class _Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    server_version='GG-Certificate'
    sys_version=''

    def log_message(self,*args):
        pass

    def _headers(self,status,content_type='text/plain; charset=utf-8',length=0):
        self.send_response(status)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(length))
        self.send_header('Content-Security-Policy',CSP)
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Cache-Control','no-store')
        self.send_header('Connection','close')
        self.end_headers();self.close_connection=True

    def _serve(self,head=False):
        expected=f'127.0.0.1:{self.server.server_port}'
        if (self.headers.get('Host')!=expected or self.headers.get('Sec-Fetch-Site')=='cross-site'
            or (self.headers.get('Origin') and self.headers['Origin']!='http://'+expected)
            or sum(len(key)+len(value) for key,value in self.headers.items())>8192):
            self._headers(403);return
        if self.headers.get('Content-Length') not in (None,'0') or self.headers.get('Transfer-Encoding'):
            self._headers(400);return
        if self.path=='/trust.json':
            data=self.server.trust_json;self._headers(200,'application/json; charset=utf-8',len(data))
            if not head:self.wfile.write(data)
            return
        if self.path=='/proof.json' and self.server.packet_json is not None:
            data=self.server.packet_json;self._headers(200,'application/json; charset=utf-8',len(data))
            if not head:self.wfile.write(data)
            return
        entry=_PUBLIC_FILES.get(self.path)
        folder=ASSETS
        if entry is None:entry=_TOOL_FILES.get(self.path);folder=TOOLS
        if entry is None:self._headers(404);return
        filename,content_type=entry
        # Both path components come only from the fixed map, never from the URL.
        try:
            with (folder/filename).open('rb') as incoming:
                length=(folder/filename).stat().st_size
                self._headers(200,content_type,length)
                if not head:
                    for chunk in iter(lambda:incoming.read(64*1024),b''):self.wfile.write(chunk)
        except (OSError,ConnectionError):
            self.close_connection=True

    def do_GET(self):self._serve()
    def do_HEAD(self):self._serve(head=True)
    def do_POST(self):self._headers(405)
    def do_PUT(self):self._headers(405)
    def do_DELETE(self):self._headers(405)
    def do_OPTIONS(self):self._headers(405)


def _snapshot():
    if _server is None or _trust is None:
        return {'state':'STOPPED','url':'','pinned_chain_id':'','max_packet_bytes':MAX_PACKET_BYTES,'verify_timeout_ms':VERIFY_TIMEOUT_MS}
    return {'state':'RUNNING','url':f'http://127.0.0.1:{_server.server_port}/',
            'pinned_chain_id':_trust['genesis']['chain_id'],'max_packet_bytes':MAX_PACKET_BYTES,
            'verify_timeout_ms':VERIFY_TIMEOUT_MS,'wasm_bytes':_trust['verifier_wasm_bytes']}


def snapshot():
    with _LOCK:return _snapshot()


def start(trust,*,packet=None):
    """Explicitly open a fresh public session pin. No browser is launched here."""
    global _server,_thread,_trust
    pinned=_pin(trust);prefill=_prefill(pinned,packet);manifest=_checked_artifacts()
    # A fresh listener means an already open page can never silently acquire a
    # different trust anchor by fetching from a reused server endpoint.
    with _LOCK:
        stop()
        pinned['schema']='gg.consensus.web-trust.v1'
        pinned['verifier_wasm_bytes']=manifest['wasm_bytes']
        if prefill is not None:pinned['proof_available']=True
        _server=_Server(pinned,prefill);_trust=pinned
        _thread=threading.Thread(target=_server.serve_forever,name='GG-public-certificate-viewer',daemon=True)
        _thread.start()
        return _snapshot()


def stop():
    global _server,_thread,_trust
    with _LOCK:
        previous=_server;thread=_thread
        _server=None;_thread=None;_trust=None
    if previous is not None:
        previous.shutdown();previous.server_close()
        if thread is not None and thread is not threading.current_thread():thread.join(timeout=2)
    with _LOCK:return _snapshot()


atexit.register(stop)
