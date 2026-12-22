"""Logiklabb's offline WebGPU host, Aquarius verifier and XYZ pages."""
import base64
import gzip
import hashlib
import json
import re
import struct
import time

from backend.game_engine_logic_lab import BrowserGpuRuntime, HYPERSPACE_MINING, PROJECT
from backend.game_engine_cloud_gpu import HASH_KERNEL
from backend.game_engine_mining_pool import DIFF_ONE, Job, MiningError, hash256

AQUARIUS = PROJECT / '.runtime/aquarius-v5'
ATTEMPTS_PER_LANE = 1_000
LANES_PER_PAGE = 4_000_000
LANES_PER_PACKET = 4_000
VIRTUAL_LANES = 5_000_000_000_000
COMMAND_BYTES = 128
REPLY_BYTES = 384
MAX_PACKET_HITS = 80


def virtual_work(lane):
    """Map a logical device to a page and its bounded, non-wrapping dispatch."""
    if type(lane) is not int or not 0 <= lane < VIRTUAL_LANES:
        raise MiningError('Ogiltig virtuell GPU-adress.')
    page, offset = divmod(lane, LANES_PER_PAGE)
    span = min(LANES_PER_PACKET, LANES_PER_PAGE-offset)
    return page, offset * ATTEMPTS_PER_LANE, span * ATTEMPTS_PER_LANE


# Exact offline modules from the managed Aquarius build.
PINS = {
    "pbit.js": "b038706ec8259e75727247efe4a76821f822c919cc362b9d8e215e1447bb919c",
    "core.js": "8d5b6b7c21de730fa278875f3937d900f9ab3953c1862637539e343e1a7c88b0",
    "hilbertProbe.js": "651f3510ca807eee0e5d2a7e45dbe3a9e0a0f7d23b98eff59eaf9aa13548d74b"
}


def _module(name):
    path = AQUARIUS / name
    if not path.is_file() or path.stat().st_size > 128*1024:
        raise MiningError("Installera Logiklabbs Aquarius-moduler.")
    source = path.read_text(encoding="utf-8")
    if hashlib.sha256(source.encode()).hexdigest() != PINS[name]:
        raise MiningError("Aquarius-versionen stämmer inte.")
    return source


def _wasm(name):
    encoded = json.loads(_module(name).strip().removeprefix('export default ').rstrip(';'))
    wasm = gzip.decompress(base64.b64decode(encoded, validate=True))
    return "Uint8Array.from(atob('" + base64.b64encode(wasm).decode('ascii') + "'),c=>c.charCodeAt(0))"


def _bootstrap():
    # Bind local, import-free ES module declarations in separate lexical
    # scopes. The pool cannot provide executable code, module names or URLs.
    paged = (HYPERSPACE_MINING.parent / 'RelationCloudPagedGeometry.js').read_text(encoding='utf-8')
    hilbert = _module('hilbertProbe.js')
    return ("window.ggXYZModules={memory:(()=>{\n" + paged.replace("export ", "") +
            "\nreturn {createMemory,prepareMemory,identityPose,read32Range,write32Range,stats};})(),"
            "hilbert:(()=>{\n" + hilbert.replace("export ", "") +
            "\nreturn skillingHilbert3D48;})(),core:" + _wasm('core.js') +
            ",pbit:" + _wasm('pbit.js') + "};\n")


class HyperspaceRuntime(BrowserGpuRuntime):
    boot = False
    next_check = 0

    def _check_scratch(self, result):
        # Fixed-size offline batches. Bound disk walks to 1 Hz during the loop.
        # BrowserGpuRuntime.close also checks after the renderer has exited.
        if result.get('restored') is not True or time.monotonic() >= self.next_check:
            super()._check_scratch(result)
            self.next_check = time.monotonic() + 1

    def _program_source(self):
        if self.boot:
            self.boot = False
            return _bootstrap() + super()._program_source()
        if self.script_path == HYPERSPACE_MINING:
            return ("(async()=>{try{await window.ggXYZBatch(window.ggLogicLabConfig)}"
                    "finally{window.ggLogicLabConfig=null}})()")
        return super()._program_source()


class Hyperspace:
    """One bounded run with a mandatory hardware adapter. No CPU mining path."""

    def __init__(self):
        self.runtime = HyperspaceRuntime(timeout_s=15, script_path=HYPERSPACE_MINING)
        self.vendor = ''
        self.passes = 0

    def __enter__(self):
        try:
            self.runtime.open()
            self.runtime.script_path = HASH_KERNEL
            audit = self.runtime.evaluate(dict(schema='gg.cloud-gpu.hash-request.v1', messages=['YWJj']))
            adapter = audit.get('adapter', {})
            if (audit.get('status') != 'PASS' or adapter.get('fallback') is not False
                    or audit.get('digests') != [hashlib.sha256(b'abc').hexdigest()]):
                raise MiningError('WebGPU kräver ett verifierat grafikkort.')
            self.runtime.script_path = HYPERSPACE_MINING
            self.runtime.boot = True
            ready = self.runtime.evaluate({})
            if ready.get('status') != 'READY':
                raise MiningError('Kunde inte starta Aquarius och XYZ-minnet.')
            self.vendor = str(ready.get('vendor','GPU')).upper()[:20]
            # Require the known Bitcoin Core genesis result before opening any socket.
            root = bytes.fromhex('4a5e1e4baab89f3a32518a88c31bc87f618f76673e2cc77ab2127b7afdeda33b')
            prefix = struct.pack('<I32s32sII',1,bytes(32),root[::-1],1231006505,0x1d00ffff)
            nonce = 2083236893
            proof = self.batch([(Job(prefix, DIFF_ONE, 0, 0), nonce, nonce+1)])
            if proof['hits'] != [[0, nonce, '000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f']]:
                raise MiningError("Kontroll av Bitcoins första block misslyckades.")
            self.passes = 0
            return self
        except BaseException:
            self.runtime.close()
            raise

    def __exit__(self, *exc):
        cleanup = self.runtime.close()
        if not cleanup.get('scratch_cleaned') or cleanup.get('budget_check_failed'):
            raise MiningError('Kontroll av tillfälliga filer misslyckades.')

    def packet(self, job, lane, count):
        """One shared header and a bounded slice of the virtual GPU address space."""
        page, first, available = virtual_work(lane)
        if type(count) is not int or not 1 <= count <= available:
            raise MiningError('Ogiltigt virtuellt GPU-intervall.')
        return self.batch([(job, first, first + count)], coordinates=(page, first // ATTEMPTS_PER_LANE))

    @staticmethod
    def _receipt(result, job, first, end, coordinates):
        # Little-endian words. Only winning nonces cross the boundary.
        # Reconstruct each reported hit independently on the host.
        reply = base64.b64decode(result.pop('receipt'), validate=True)
        if len(reply) != REPLY_BYTES:
            raise MiningError('Ofullständigt GPU-svar.')
        words = struct.unpack('<96I', reply)
        if (words[0] > MAX_PACKET_HITS or words[89:91] != coordinates or words[95] != end-first
                or any(words[9+words[0]:89]) or any(words[91:95])):
            raise MiningError('GPU-svaret stämmer inte med uppdraget.')
        nonces = words[9:9+words[0]]
        if len(set(nonces)) != len(nonces) or any(not first <= n < end for n in nonces):
            raise MiningError('Felaktigt eller dubblerat arbetsprov.')
        hits = []
        for nonce in nonces:
            digest = hash256(job.prefix + struct.pack('<I', nonce))[::-1]
            if int.from_bytes(digest, 'big') > max(job.share, job.target):
                raise MiningError('Ogiltig träff i GPU-svaret.')
            hits.append([0, nonce, digest.hex()])
        sample = struct.pack('>8I', *words[1:9])
        if hash256(job.prefix + struct.pack('<I', end-1))[::-1] != sample:
            raise MiningError('Stickprovet tillhör ett annat uppdrag.')
        result.update(total=words[95], row=0, nonce=end-1, digest=sample.hex(),
                      hits=hits, uploadBytes=COMMAND_BYTES, readbackBytes=len(reply))

    def batch(self, tasks, *, coordinates=None):
        if not 1 <= len(tasks) <= 128:
            raise MiningError('För många XYZ-rader.')
        compact = coordinates is not None
        if compact and len(tasks) != 1:
            raise MiningError('Ett kompakt paket kräver ett gemensamt jobb.')
        limit = LANES_PER_PACKET * ATTEMPTS_PER_LANE if compact else 10000
        frame = bytearray(len(tasks)*COMMAND_BYTES)
        total = 0
        for i, (job, first, end) in enumerate(tasks):
            if not (0 <= first < end <= 2**32 and end-first <= limit):
                raise MiningError('Fel intervall i XYZ-minnet.')
            target = max(job.share,job.target)
            total += end-first
            struct.pack_into('<29I',frame,COMMAND_BYTES*i,*struct.unpack('>19I',job.prefix),first,end-first,
                             *struct.unpack('>8I',target.to_bytes(32,'big')))
        if compact:
            struct.pack_into('<3I',frame,116,ATTEMPTS_PER_LANE,*coordinates)
        try:
            result = self.runtime.evaluate(dict(rows=len(tasks),wire=base64.b64encode(frame).decode('ascii')))
        finally:
            frame[:] = bytes(len(frame))
        if compact and result.get('status') == 'PASS':
            self._receipt(result, *tasks[0], coordinates)
        if (result.get('status') != 'PASS' or result.get('restored') is not True
                or result.get('pbitRows') != len(tasks)
                or result.get('total') != total or not 0 <= result['row'] < len(tasks)
                or result.get('nonce') != tasks[result['row']][2]-1
                or not re.fullmatch('[a-f0-9]{64}',result['digest'])):
            raise MiningError('XYZ-kontrollen misslyckades. Passet stoppat.')
        self.passes += 1
        return result
