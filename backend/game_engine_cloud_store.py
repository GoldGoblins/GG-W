"""Bounded per-user storage for explicit, verified relation-cloud saves.

Construction and listing a missing store do no filesystem writes. A content
address identifies retained JSON records; it never replaces their contents.
Only the app-owned directory and exact lowercase SHA-256 filenames are used.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import threading

from backend.application_paths import PROJECT_ROOT, STATE_ROOT
from backend.platform_files import atomic_replace, secure_open, set_private_mode, sync_directory
from backend.platform_support import file_locks


BUNDLE_LIMIT = 2 * 1024**2
STORE_LIMIT = 64 * 1024**2
MAX_ENTRIES = 32
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_HEX = re.compile(r"[0-9a-f]*\Z")
_DOMAIN = b"GG-RELATION-CLOUD-v1\0"
_CONTENT = "gg.relation-cloud.content.v1"
_MANIFEST = "gg.relation-cloud.manifest.v1"
_MOTION_MANIFEST = "gg.relation-cloud.manifest.v2"
_MOTION = "gg.relation-cloud.motion.v1"
_ARCHIVE = "gg.relation-cloud.archive.v1"
_RECIPE = "gg.relation-cloud.recipe.v1"
_FIELDS = ("phases", "rates", "radii", "heights", "phaseSymbols", "rateSymbols")
_CHECKPOINT_JOB_SCHEMA = 'gg.geometric-checkpoint-job.v1'
_CHECKPOINT_PAYLOAD_LIMIT = 4*((64*1024**2+2)//3)+32
_CHECKPOINT_JOB_ID = re.compile(r'[A-Za-z0-9_-]{24}\.[1-9a-f][0-9a-f]{0,13}\Z')


class CloudStoreError(ValueError):
    pass


def _require(condition, code):
    if not condition:
        raise CloudStoreError(code)


def _fields(value, expected):
    _require(type(value) is dict and set(value) == set(expected), "RECORD_FIELDS_INVALID")


def _integer(value, low, high):
    _require(type(value) is int and low <= value <= high, "INTEGER_INVALID")


def _sha(value):
    _require(type(value) is str and _HASH.fullmatch(value), "ADDRESS_INVALID")
    return value


def _canonical(value):
    """The JS schema uses only ASCII strings and safe integer JSON numbers."""
    def check(item):
        if item is None or type(item) is bool:
            return
        if type(item) is int:
            _require(abs(item) <= 2**53 - 1, "CANONICAL_INTEGER_INVALID")
        elif type(item) is str:
            _require(item.isascii(), "CANONICAL_STRING_INVALID")
        elif type(item) is list:
            for entry in item:
                check(entry)
        elif type(item) is dict:
            for key, entry in item.items():
                _require(type(key) is str and key.isascii(), "CANONICAL_KEY_INVALID")
                check(entry)
        else:
            raise CloudStoreError("CANONICAL_TYPE_INVALID")
    check(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("ascii")


def _digest(value):
    return hashlib.sha256(_DOMAIN + _canonical(value)).hexdigest()


def _pairs(items):
    result = {}
    for key, value in items:
        _require(key not in result, "DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def _bad_constant(_value):
    raise CloudStoreError("JSON_CONSTANT_INVALID")


def _array(hex_value, kind, length):
    width = struct.calcsize("<" + kind)
    _require(type(hex_value) is str and len(hex_value) == length * width * 2
             and _HEX.fullmatch(hex_value), "TYPED_ARRAY_INVALID")
    return struct.unpack("<" + kind * length, bytes.fromhex(hex_value))


def _float32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _dimensions(value):
    _integer(value["clouds"], 1, 16)
    _integer(value["pointsPerCloud"], 8, 2048)
    _integer(value["phaseBits"], 2, 12)
    _integer(value["seed"], 0, 0xffffffff)
    _require(value["clouds"] * value["pointsPerCloud"] <= 8192, "POINT_BUDGET_EXCEEDED")


def _validate_content(record):
    _fields(record, ("schema", "points", "phaseBits", *_FIELDS))
    _require(record["schema"] == _CONTENT, "CONTENT_SCHEMA_INVALID")
    _integer(record["points"], 8, 2048)
    _integer(record["phaseBits"], 2, 12)
    n, levels = record["points"], 2 ** record["phaseBits"]
    values = {name: _array(record[name], "H" if name == "phaseSymbols" else
                          "B" if name == "rateSymbols" else "f", n) for name in _FIELDS}
    for i in range(n):
        phase, rate = values["phaseSymbols"][i], values["rateSymbols"][i]
        _require(phase < levels and rate < 4, "SYMBOL_INVALID")
        _require(values["phases"][i] == _float32(phase * (2 * math.pi) / levels)
                 and values["rates"][i] == (-1.5, -.5, .5, 1.5)[rate], "CODEBOOK_MISMATCH")
        _require(.01 <= values["radii"][i] <= 10 and -10 <= values["heights"][i] <= 10,
                 "GEOMETRY_INVALID")


def _validate_instance(value):
    _fields(value, ("content", "center", "frame", "carrierPhase", "carrierRate"))
    _sha(value["content"])
    center, frame = _array(value["center"], "f", 3), _array(value["frame"], "f", 9)
    phase, rate = _array(value["carrierPhase"], "f", 1)[0], _array(value["carrierRate"], "f", 1)[0]
    _require(all(math.isfinite(x) and abs(x) <= 10000 for x in center)
             and all(math.isfinite(x) and abs(x) <= 1.00001 for x in frame)
             and 0 <= phase <= _float32(2 * math.pi) and -4 <= rate <= 4,
             "REFERENCE_INVALID")
    u, v, n = frame[:3], frame[3:6], frame[6:9]
    dot = lambda a, b: sum(x*y for x, y in zip(a, b))
    cross = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
    _require(all(abs(dot(c, c)-1) < 2e-6 for c in (u, v, n))
             and abs(dot(u, v)) < 2e-6 and abs(dot(u, n)) < 2e-6
             and abs(dot(v, n)) < 2e-6 and dot(cross, n) > .999998, "FRAME_INVALID")


def _validate_manifest(value):
    _require(type(value) is dict and value.get("schema") in (_MANIFEST, _MOTION_MANIFEST),
             "MANIFEST_SCHEMA_INVALID")
    motion_enabled = value["schema"] == _MOTION_MANIFEST
    _fields(value, ("schema", "clouds", "pointsPerCloud", "phaseBits", "seed", "instances",
                    *(("motion",) if motion_enabled else ())))
    _dimensions(value)
    if motion_enabled:
        motion = value["motion"]
        _fields(motion, ("schema", "centerCloud", "spin", "orbit"))
        _require(motion["schema"] == _MOTION, "MOTION_SCHEMA_INVALID")
        _integer(motion["centerCloud"], 0, value["clouds"] - 1)
        spin = _array(motion["spin"], "f", value["clouds"] * 3)
        orbit = _array(motion["orbit"], "f", value["clouds"] * 3)
        _require(all(math.isfinite(x) and -2 <= x <= 2 for x in (*spin, *orbit)),
                 "MOTION_RATE_INVALID")
        start = motion["centerCloud"] * 3
        _require(all(x == 0 for x in orbit[start:start+3]), "CENTRAL_ORBIT_INVALID")


def _encoded(kind, values):
    return struct.pack("<" + kind * len(values), *values).hex()


def _expand_recipe(record):
    _fields(record, ("schema", "points", "phaseBits", "symbols", "geometry"))
    _require(record["schema"] == _RECIPE, "RECIPE_SCHEMA_INVALID")
    _integer(record["points"], 8, 2048)
    _integer(record["phaseBits"], 2, 12)
    points, phase_bits = record["points"], record["phaseBits"]
    symbol_bits = phase_bits + 2
    bit_count = points * symbol_bits
    packed = _array(record["symbols"], "B", (bit_count + 7) // 8)
    if bit_count % 8:
        _require(packed[-1] >> (bit_count % 8) == 0, "SYMBOL_PADDING_INVALID")
    phases, rates, phase_symbols, rate_symbols = [], [], [], []
    for point in range(points):
        value = 0
        for bit in range(symbol_bits):
            address = point * symbol_bits + bit
            value |= ((packed[address // 8] >> (address % 8)) & 1) << bit
        phase, rate = value & ((1 << phase_bits) - 1), value >> phase_bits
        phase_symbols.append(phase)
        rate_symbols.append(rate)
        phases.append(phase * (2 * math.pi) / (2 ** phase_bits))
        rates.append((-1.5, -.5, .5, 1.5)[rate])
    geometry = record["geometry"]
    _require(type(geometry) is dict, "RECIPE_GEOMETRY_INVALID")
    if geometry.get("schema") == "gg.relation-cloud.shell.v1":
        _fields(geometry, ("schema",))
        radii, heights = [], []
        for point in range(points):
            latitude = (2 * (point + .5) / points - 1) * .84
            shell = .78 + (point % 3) * .11
            heights.append(shell * latitude)
            radii.append(shell * math.sqrt(1 - latitude * latitude))
        radius_hex, height_hex = _encoded("f", radii), _encoded("f", heights)
    else:
        _fields(geometry, ("schema", "radii", "heights"))
        _require(geometry["schema"] == "gg.relation-cloud.geometry.f32.v1", "RECIPE_GEOMETRY_INVALID")
        # Validate lengths/hex before retaining the exact original bit strings.
        _array(geometry["radii"], "f", points)
        _array(geometry["heights"], "f", points)
        radius_hex, height_hex = geometry["radii"], geometry["heights"]
    return {"schema": _CONTENT, "points": points, "phaseBits": phase_bits,
        "phases": _encoded("f", phases), "rates": _encoded("f", rates),
        "radii": radius_hex, "heights": height_hex,
        "phaseSymbols": _encoded("H", phase_symbols), "rateSymbols": _encoded("B", rate_symbols)}


def expand_archive(value):
    """Expand a bounded archive to original content and versioned manifest nodes.

    Addresses always hash expanded contents, never the shorter recipe. The
    supplied archive itself is still what explicit storage retains on disk.
    """
    _fields(value, ("schema", "root", "nodes"))
    _require(value["schema"] == _ARCHIVE, "ARCHIVE_SCHEMA_INVALID")
    root = _sha(value["root"])
    nodes = value["nodes"]
    _require(type(nodes) is dict and 2 <= len(nodes) <= 17, "NODE_BUDGET_INVALID")
    for address in nodes:
        _sha(address)
    _require(root in nodes, "MANIFEST_MISSING")
    manifest = nodes[root]
    _validate_manifest(manifest)
    instances = manifest["instances"]
    _require(type(instances) is list and len(instances) == manifest["clouds"], "INSTANCES_INVALID")
    referenced = {root}
    for instance in instances:
        _validate_instance(instance)
        address = instance["content"]
        _require(address in nodes and address != root, "CONTENT_MISSING")
        referenced.add(address)
    _require(referenced == set(nodes), "UNREFERENCED_NODE")
    expanded = {root: manifest}
    for address in nodes:
        if address == root:
            continue
        record = nodes[address]
        _require(type(record) is dict and record.get("points") == manifest["pointsPerCloud"]
                 and record.get("phaseBits") == manifest["phaseBits"], "CONTENT_DIMENSIONS_INVALID")
        # A legacy cache may be valid yet not bit-for-bit reproducible from
        # its symbol (for example -0 versus +0). Retain that complete content
        # record rather than normalize it or change the original address.
        content = record if record.get("schema") == _CONTENT else _expand_recipe(record)
        _validate_content(content)
        _require(_digest(content) == address, "NODE_HASH_MISMATCH")
        expanded[address] = content
    full = {"schema": "gg.relation-cloud.bundle.v1", "root": root, "nodes": expanded}
    _require(len(_canonical(full)) <= BUNDLE_LIMIT, "EXPANDED_BUNDLE_SIZE_INVALID")
    return full


def _normalized(value):
    return expand_archive(value) if value.get("schema") == _ARCHIVE else value


def _validate_full_bundle(value):
    _fields(value, ("schema", "root", "nodes", "stats") if type(value) is dict and "stats" in value
            else ("schema", "root", "nodes"))
    _require(value["schema"] == "gg.relation-cloud.bundle.v1", "BUNDLE_SCHEMA_INVALID")
    root = _sha(value["root"])
    nodes = value["nodes"]
    _require(type(nodes) is dict and 2 <= len(nodes) <= 17, "NODE_BUDGET_INVALID")
    for address in nodes:
        _sha(address)
    _require(root in nodes, "MANIFEST_MISSING")
    manifest = nodes[root]
    _validate_manifest(manifest)
    instances = manifest["instances"]
    _require(type(instances) is list and len(instances) == manifest["clouds"], "INSTANCES_INVALID")
    used = {root}
    for instance in instances:
        _validate_instance(instance)
        address = instance["content"]
        _require(address in nodes and address != root, "CONTENT_MISSING")
        used.add(address)
        record = nodes[address]
        _validate_content(record)
        _require(record["points"] == manifest["pointsPerCloud"]
                 and record["phaseBits"] == manifest["phaseBits"], "CONTENT_DIMENSIONS_INVALID")
    _require(used == set(nodes), "UNREFERENCED_NODE")
    for address, record in nodes.items():
        _require(_digest(record) == address, "NODE_HASH_MISMATCH")


def validate_bundle(raw):
    """Authenticate full/compact cloud records, returning original wire bytes."""
    _require(type(raw) is str, "BUNDLE_TEXT_REQUIRED")
    wire = raw.encode("utf-8")
    _require(0 < len(wire) <= BUNDLE_LIMIT, "BUNDLE_SIZE_INVALID")
    try:
        value = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_bad_constant)
    except (json.JSONDecodeError, RecursionError, UnicodeError) as error:
        raise CloudStoreError("BUNDLE_JSON_INVALID") from error
    _require(type(value) is dict, "RECORD_FIELDS_INVALID")
    _validate_full_bundle(_normalized(value))
    return value, wire


def _directory(path, *, missing_ok=False):
    _require(path.is_absolute() and ".." not in path.parts, "STORE_DIRECTORY_INVALID")
    for part in reversed((path, *path.parents)):
        try:
            info = os.lstat(part)
        except FileNotFoundError:
            if missing_ok:
                return False
            raise CloudStoreError("STORE_DIRECTORY_MISSING")
        _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                 and not getattr(info, "st_file_attributes", 0) & 0x400, "STORE_LINK_OR_TYPE_INVALID")
    return True


def _regular(info):
    _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
             and not getattr(info, "st_file_attributes", 0) & 0x400 and info.st_nlink == 1,
             "STORE_LINK_OR_TYPE_INVALID")


def _aquarius_source(slot):
    """Only numeric entries in the pinned public tree. Never accept a browser path."""
    _require(type(slot) is str and re.fullmatch(r'0|[1-9][0-9]{0,3}', slot), 'AQUARIUS_SLOT_INVALID')

    def read(path, limit):
        _directory(path.parent)
        _regular(path.lstat())
        with os.fdopen(secure_open(path, os.O_RDONLY), 'rb') as stream:
            _regular(os.fstat(stream.fileno()))
            data = stream.read(limit + 1)
        _require(0 < len(data) <= limit, 'AQUARIUS_SIZE_INVALID')
        return data

    runtime = PROJECT_ROOT / '.runtime'
    pin = json.loads(read(PROJECT_ROOT / 'config' / 'dependencies.json', 1024**2))['aquarius_computer']
    raw = read(runtime / 'aquarius-v5' / 'sources.json', 256 * 1024)
    _require(hashlib.sha256(raw).hexdigest() == pin['sourceIndexSha256'], 'AQUARIUS_INDEX_INVALID')
    entries = json.loads(raw)
    _require(int(slot) < len(entries), 'AQUARIUS_SLOT_INVALID')
    name, expected = entries[int(slot)]
    _require(not Path(name).anchor and '..' not in Path(name).parts and ':' not in name, 'AQUARIUS_PATH_INVALID')
    data = read(runtime / 'aquarius-computer' / name, 4_000_000)
    _require(hashlib.sha256(data).hexdigest() == expected, 'AQUARIUS_SOURCE_INVALID')
    return {'status': 'PASS', 'name': name, 'text': data.decode('utf-8')}


class CloudStore:
    def __init__(self, root=None, *, checkpoint_ready=None):
        # The portable Logiklabb host constructs its store before its QML engine
        # and does not import the desktop host. Keep headless stores Qt-free.
        import sys
        if "PySide6.QtQml" in sys.modules:
            from backend import game_engine_mining_qt
        _require(checkpoint_ready is None or callable(checkpoint_ready),'MODEL_CHECKPOINT_CALLBACK_INVALID')
        self.root = Path(root) if root is not None else STATE_ROOT / "relation-clouds"
        self._lock = threading.RLock()
        self._checkpoint_lock = threading.Lock()
        self._checkpoint_job = None
        self._checkpoint_nonce = secrets.token_urlsafe(18)
        self._checkpoint_sequence = 0
        self._checkpoint_closed = False
        self._checkpoint_ready = checkpoint_ready

    def _model_backend(self):
        if hasattr(self, '_model_store'):
            return self._model_store
        from backend.game_engine_model_store import ModelStore
        with self._checkpoint_lock:
            if not hasattr(self, '_model_store'):
                self._model_store = ModelStore(self.root.with_name(self.root.name + '-models'))
            return self._model_store

    def _checkpoint_work(self, job):
        # Exactly one already-requested effect. No polling, retry, model
        # substitution or cancellation of an indeterminate atomic write.
        try:
            result = self._model_backend().request('model-geometric-checkpoint', job['payload'])
            _require(type(result) is dict and result.get('status') in ('PASS', 'ERROR', 'FULL'),
                     'MODEL_CHECKPOINT_JOB_RESULT_INVALID')
            encoded = json.dumps(result, allow_nan=False)
            _require(len(encoded) <= 128*1024, 'MODEL_CHECKPOINT_JOB_RESULT_INVALID')
            result = json.loads(encoded)
        except Exception:
            result = {'status': 'ERROR', 'error': 'MODEL_CHECKPOINT_JOB_FAILED'}
        with self._checkpoint_lock:
            job['payload'] = None
            job['result'] = result
            ready = self._checkpoint_ready if not self._checkpoint_closed else None
        # Wake the GUI without changing receipt ownership or the atomic write.
        # Poll still consumes the one exact native receipt; notification is
        # merely a prompt to collect it. Never call app code under this lock.
        if ready is not None:
            try:
                ready(job['id'])
            except Exception:
                pass

    def _checkpoint_start(self, payload):
        # Keep the GUI preflight constant-time. Full JSON/base64/coordinate
        # admission still happens inside the unchanged ModelStore request.
        _require(type(payload) is str and len(payload) <= _CHECKPOINT_PAYLOAD_LIMIT,
                 'MODEL_SAVE_SIZE_INVALID')
        with self._checkpoint_lock:
            _require(not self._checkpoint_closed, 'MODEL_CHECKPOINT_JOB_CLOSED')
            previous = self._checkpoint_job
            _require(previous is None or not previous['thread'].is_alive(), 'MODEL_CHECKPOINT_JOB_BUSY')
            _require(self._checkpoint_sequence < 2**53-1, 'MODEL_CHECKPOINT_JOB_SEQUENCE_EXHAUSTED')
            self._checkpoint_sequence += 1
            job = {'id': self._checkpoint_nonce + '.' + format(self._checkpoint_sequence, 'x'),
                   'payload': payload, 'result': None}
            thread = threading.Thread(target=self._checkpoint_work, args=(job,),
                                      name='gg-geometric-checkpoint', daemon=True)
            job['thread'] = thread
            self._checkpoint_job = job
            try:
                thread.start()
            except RuntimeError as error:
                self._checkpoint_job = None
                raise CloudStoreError('MODEL_CHECKPOINT_JOB_START_FAILED') from error
            return {'status': 'PENDING', 'schema': _CHECKPOINT_JOB_SCHEMA, 'job': job['id']}

    def _checkpoint_poll(self, identifier):
        _require(type(identifier) is str and _CHECKPOINT_JOB_ID.fullmatch(identifier),
                 'MODEL_CHECKPOINT_JOB_UNKNOWN')
        with self._checkpoint_lock:
            job = self._checkpoint_job
            _require(job is not None and job['id'] == identifier, 'MODEL_CHECKPOINT_JOB_UNKNOWN')
            envelope = {'schema': _CHECKPOINT_JOB_SCHEMA, 'job': job['id']}
            if job['thread'].is_alive():
                return {'status': 'PENDING', **envelope}
            _require(job['result'] is not None, 'MODEL_CHECKPOINT_JOB_FAILED')
            # A terminal receipt is consumed once. A fresh start may also
            # replace an abandoned completed receipt, never a live writer.
            self._checkpoint_job = None
            return {'status': 'COMPLETE', **envelope, 'result': job['result']}

    def close_checkpoint_jobs(self, *, wait=False, timeout=0):
        """Stop admission; optionally join this store's one owned test/job thread.

        The normal GUI shutdown need not block. An accepted write cannot be
        safely undone midway; its original atomic ModelStore contract remains.
        """
        _require(type(wait) is bool and type(timeout) in (int, float) and math.isfinite(timeout)
                 and 0 <= timeout <= 30, 'MODEL_CHECKPOINT_JOB_JOIN_INVALID')
        with self._checkpoint_lock:
            self._checkpoint_closed = True
            thread = self._checkpoint_job['thread'] if self._checkpoint_job else None
        if wait and thread is not None and thread is not threading.current_thread():
            thread.join(timeout)
        return thread is None or not thread.is_alive()

    def request(self, action, payload=""):
        try:
            # These paths use only the independent short job lock. The writer
            # never owns CloudStore._lock while validation/fsync is running.
            if action == 'model-geometric-checkpoint-start':
                return self._checkpoint_start(payload)
            if action == 'model-geometric-checkpoint-poll':
                return self._checkpoint_poll(payload)
            if action == 'aquarius-source':
                return _aquarius_source(payload)
            with self._lock:
                if action == 'guest-doom-load':
                    _require(payload == '', 'GUEST_ASSET_PAYLOAD_INVALID')
                    from backend.game_engine_guest_assets import load_doom_assets
                    return load_doom_assets()
                if action in ('model-save','model-checkpoint','model-geometric-checkpoint','model-list','model-load','model-inspect'):
                    # Keep binary models alongside the strict legacy JSON store.
                    return self._model_backend().request(action, payload)
                if action == "list":
                    _require(payload == "", "LIST_PAYLOAD_INVALID")
                    with self._read_lock():
                        entries = self._entries()
                    return {"status": "PASS", "entries": entries, "storageBytes": sum(v["bytes"] for v in entries),
                            "maxEntries": MAX_ENTRIES, "maxStorageBytes": STORE_LIMIT}
                if action == "load":
                    root = _sha(payload)
                    with self._read_lock():
                        value, wire = self._load(root)
                    return {"status": "PASS", "root": root, "bytes": len(wire), "bundle": value}
                if action == "save":
                    value, wire = validate_bundle(payload)
                    return self._save(value, wire)
                raise CloudStoreError("ACTION_INVALID")
        except CloudStoreError as error:
            code = str(error)
            return {"status": "FULL" if code == "STORE_FULL" else "ERROR", "error": code}
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            return {"status": "ERROR", "error": "STORE_IO_OR_FORMAT_ERROR"}

    def _entries(self):
        if not _directory(self.root, missing_ok=True):
            return []
        result = []
        with os.scandir(self.root) as listing:
            for entry in listing:
                # Windows DirEntry cached metadata may report st_nlink=0.
                # Fresh lstat supplies the actual hard-link count.
                info = os.lstat(entry.path)
                _regular(info)
                if entry.name == ".store.lock":
                    continue
                _require(entry.name.endswith(".json") and _HASH.fullmatch(entry.name[:-5]),
                         "STORE_UNEXPECTED_ENTRY")
                size = info.st_size
                _require(0 < size <= BUNDLE_LIMIT, "STORED_BUNDLE_SIZE_INVALID")
                result.append({"root": entry.name[:-5], "bytes": size})
                _require(len(result) <= MAX_ENTRIES and sum(r["bytes"] for r in result) <= STORE_LIMIT,
                         "STORE_FULL")
        return sorted(result, key=lambda row: row["root"])

    def _load(self, root):
        _directory(self.root)
        path = self.root / (_sha(root) + ".json")
        fd = secure_open(path, os.O_RDONLY)
        with os.fdopen(fd, "rb") as stream:
            _regular(os.fstat(stream.fileno()))
            wire = stream.read(BUNDLE_LIMIT + 1)
        _require(0 < len(wire) <= BUNDLE_LIMIT, "STORED_BUNDLE_SIZE_INVALID")
        value, encoded = validate_bundle(wire.decode("utf-8"))
        _require(value["root"] == root, "STORED_ADDRESS_MISMATCH")
        return value, encoded

    @contextmanager
    def _read_lock(self):
        # Open an already-created lock without creating a store or lock file.
        # This prevents a second app instance listing a writer's temporary as
        # though it were a permanent, unexpected user entry.
        if not _directory(self.root, missing_ok=True):
            yield
            return
        try:
            fd = secure_open(self.root / ".store.lock", os.O_RDONLY)
        except FileNotFoundError:
            yield
            return
        try:
            _regular(os.fstat(fd))
            file_locks.flock(fd, file_locks.LOCK_SH)
            try:
                yield
            finally:
                file_locks.flock(fd, file_locks.LOCK_UN)
        finally:
            os.close(fd)

    @contextmanager
    def _write_lock(self):
        # The lock is created only by an explicit save. It guards entry/byte
        # budgets across concurrent app processes using this same store.
        fd = secure_open(self.root / ".store.lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _regular(os.fstat(fd))
            file_locks.flock(fd, file_locks.LOCK_EX)
            try:
                yield
            finally:
                file_locks.flock(fd, file_locks.LOCK_UN)
        finally:
            os.close(fd)

    def _save(self, value, wire):
        root = value["root"]
        if not _directory(self.root, missing_ok=True):
            self.root.mkdir(parents=True, mode=0o700, exist_ok=True)
            set_private_mode(self.root, 0o700)
        _directory(self.root)
        with self._write_lock():
            _directory(self.root)
            entries = self._entries()
            existing = next((entry for entry in entries if entry["root"] == root), None)
            if existing:
                retained, encoded = self._load(root)
                _require(_canonical(_normalized(retained)["nodes"]) == _canonical(_normalized(value)["nodes"]),
                         "HASH_COLLISION")
                # Only an explicit save can compact an already-retained root.
                # Ordinary full-bundle dedup preserves the original exact wire;
                # a recipe archive or format migration may replace it when it
                # actually uses fewer bytes. Larger representations stay out.
                can_compact = value["schema"] == _ARCHIVE or retained["schema"] != value["schema"]
                if not can_compact or len(wire) >= len(encoded):
                    return {"status": "PASS", "root": root, "bytes": len(encoded), "deduplicated": True}
                _require(sum(v["bytes"] for v in entries) - len(encoded) + len(wire) <= STORE_LIMIT,
                         "STORE_FULL")
            else:
                _require(len(entries) < MAX_ENTRIES and sum(v["bytes"] for v in entries) + len(wire) <= STORE_LIMIT,
                         "STORE_FULL")
            temporary = self.root / (".cloud-save-" + secrets.token_hex(12) + ".tmp")
            created = False
            try:
                fd = secure_open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                created = True
                with os.fdopen(fd, "wb") as stream:
                    stream.write(wire)
                    stream.flush()
                    os.fsync(stream.fileno())
                _directory(self.root)
                atomic_replace(temporary, self.root / (root + ".json"))
                created = False
                sync_directory(self.root)
            finally:
                if created:
                    _directory(self.root)
                    temporary.unlink(missing_ok=True)
            result = {"status": "PASS", "root": root, "bytes": len(wire), "deduplicated": bool(existing)}
            if existing:
                result.update(compacted=True, previousBytes=len(encoded), savedBytes=len(encoded)-len(wire))
            return result
