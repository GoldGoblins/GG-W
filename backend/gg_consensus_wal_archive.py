"""Offline, lossless retirement of one explicitly reviewed consensus WAL prefix.

Nothing runs at import. The caller owns the exclusive profile/start leases and
the task approval for the entire call, including recovery. ``revalidate()`` must
run the native read-only reviewer under those same leases. ``check_budget()``
must enforce the caller's finite scratch/free-space budget. Only closed
candidates up to 16 MiB are compressed; a beneficial gzip plus its quarantined
raw original stays below the operation's 32 MiB per-file transient allowance.
Neither callback is an authority grant. No process, network or native replay is
started here; archives never certify state or replace original replay evidence.

Each file has its own durable boundary: verified immutable gzip, durable journal,
write-through rename outside cs.wal, exact quarantine verification, then removal.
A batch is deliberately not globally atomic. An exception leaves its transaction
and necessary files available to ``recover_same``; uncertain files are preserved.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
from types import SimpleNamespace
import uuid
import zlib

from backend.platform_files import (
    NOFOLLOW, atomic_replace, is_link, owned_by_current_user, secure_open,
    set_private_mode, sync_directory,
)

SCHEMA = 'gg.consensus.wal-review.v1'
TRANSACTION_SCHEMA = 'gg.consensus.wal-archive-transaction.v1'
DOMAIN = b'GG-CONSENSUS-WAL-REVIEW-v1\0'
MAX_FILES = 512
MAX_TOTAL_BYTES = 2 * 1024**3
MAX_CANDIDATE_BYTES = 16 * 1024**2
MAX_TRANSIENT_BYTES = 32 * 1024**2
MAX_MANIFEST_BYTES = 1024**2
BUFFER_BYTES = 64 * 1024
MAX_OBJECT_BYTES = MAX_CANDIDATE_BYTES + BUFFER_BYTES
HEX = re.compile(r'[0-9a-f]{64}')
REVIEW_FIELDS = frozenset(('schema readonly root genesis_hash chain_id safe_to_archive '
    'archive_eligible_bytes replay_floor_height sdk_block_id state_root root_marker_sha256 '
    'application_head_sha256 orderedsegments retained_raw state_certificate '
    'full_original_replay_performed snapshot_trust_used requires_exclusive_profile_lease plan_sha256').split())
RECOVERY_DIFFERENCES = frozenset(('orderedsegments', 'plan_sha256', 'archive_eligible_bytes', 'safe_to_archive'))
SEGMENT_FIELDS = {'name', 'index', 'bytes', 'sha256', 'archive_eligible'}
RETAINED_FIELDS = {'first_name', 'first_index', 'floor_name', 'floor_index', 'floor_offset', 'bytes', 'sha256'}
STATES = {'RAW', 'ARCHIVED', 'MOVE_PENDING', 'QUARANTINED', 'DONE'}

if os.name == 'nt':
    from ctypes import wintypes
    from backend.platform_files import _FileInformation

    class _WindowsBasicInformation(ctypes.Structure):
        _fields_ = [('created', ctypes.c_longlong), ('accessed', ctypes.c_longlong),
                    ('written', ctypes.c_longlong), ('changed', ctypes.c_longlong),
                    ('attributes', wintypes.DWORD)]


def _fail(code):
    raise ValueError('GG_CONSENSUS_WAL_ARCHIVE_' + code)


def _canonical(value):
    # Match Go encoding/json for maps, including its HTML and line escapes.
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    for character, escaped in (('&', '\\u0026'), ('<', '\\u003c'), ('>', '\\u003e'),
                               ('\u2028', '\\u2028'), ('\u2029', '\\u2029')):
        raw = raw.replace(character, escaped)
    return raw.encode('utf-8')


def _plain(value):
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is list:
        for child in value:
            _plain(child)
        return
    if type(value) is dict and all(type(key) is str for key in value):
        for child in value.values():
            _plain(child)
        return
    _fail('REVIEW_SHAPE')


def _integer(value, maximum=MAX_TOTAL_BYTES):
    return type(value) is int and 0 <= value <= maximum


def _hex(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def _checked(path, *, directory=False):
    path = Path(path)
    if (not path.is_absolute() or '..' in path.parts or len(str(path)) > 4096
            or str(path).startswith(('\\\\', '//'))):
        _fail('PATH')
    for item in (path, *path.parents):
        if is_link(item):
            _fail('REPARSE')
    if directory:
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or not owned_by_current_user(path):
            _fail('DIRECTORY')
    return path


def _review(value):
    _plain(value)
    if type(value) is not dict or set(value) != REVIEW_FIELDS:
        _fail('REVIEW_SHAPE')
    if len(_canonical(value)) > MAX_MANIFEST_BYTES:
        _fail('REVIEW_SIZE')
    if (value['schema'] != SCHEMA or value['readonly'] is not True
            or value['requires_exclusive_profile_lease'] is not True
            or any(value[name] is not False for name in
                   ('state_certificate', 'full_original_replay_performed', 'snapshot_trust_used'))
            or not _hex(value['plan_sha256']) or not _hex(value['genesis_hash'])
            or not _integer(value['replay_floor_height'], 2**63 - 1)):
        _fail('REVIEW_CONTEXT')
    for name in ('root_marker_sha256', 'application_head_sha256'):
        if not _hex(value[name]):
            _fail('REVIEW_CONTEXT')
    if (type(value['chain_id']) is not str or not 1 <= len(value['chain_id']) <= 256
            or not _hex(value['state_root'])
            or not (value['sdk_block_id'] == '' and value['replay_floor_height'] == 0
                    or _hex(value['sdk_block_id']))):
        _fail('REVIEW_CONTEXT')
    if type(value['root']) is not str:
        _fail('ROOT')
    root = _checked(value['root'], directory=True)
    if str(root) != value['root']:
        _fail('ROOT')
    unsigned = {key: child for key, child in value.items() if key != 'plan_sha256'}
    if hashlib.sha256(DOMAIN + _canonical(unsigned)).hexdigest() != value['plan_sha256']:
        _fail('PLAN_HASH')
    segments = value['orderedsegments']
    if type(segments) is not list or not 1 <= len(segments) <= MAX_FILES:
        _fail('SEGMENTS')
    total = 0
    previous = None
    for position, row in enumerate(segments):
        if (type(row) is not dict or set(row) != SEGMENT_FIELDS
                or not _integer(row['index'], 2**63 - 1) or not _integer(row['bytes'])
                or not _hex(row['sha256']) or type(row['archive_eligible']) is not bool):
            _fail('SEGMENTS')
        expected = 'wal' if position == len(segments) - 1 else 'wal.' + str(row['index']).zfill(3)
        if row['name'] != expected or previous is not None and row['index'] != previous + 1:
            _fail('SEGMENT_ORDER')
        if row['name'] != 'wal' and row['bytes'] == 0:
            _fail('EMPTY_CLOSED_SEGMENT')
        previous = row['index']
        total += row['bytes']
        if total > MAX_TOTAL_BYTES:
            _fail('TOTAL_BUDGET')
    retained = value['retained_raw']
    if (type(retained) is not dict or set(retained) != RETAINED_FIELDS
            or not _integer(retained['first_index'], 2**63 - 1)
            or not _integer(retained['floor_index'], 2**63 - 1)
            or not _integer(retained['floor_offset']) or not _integer(retained['bytes'])
            or not _hex(retained['sha256'])):
        _fail('RETAINED')
    by_index = {row['index']: row for row in segments}
    floor = by_index.get(retained['floor_index'])
    if (floor is None or floor['name'] != retained['floor_name']
            or retained['floor_offset'] > floor['bytes']):
        _fail('FLOOR')
    highest_closed = segments[-2]['index'] if len(segments) > 1 else segments[-1]['index']
    keep = min(floor['index'], highest_closed)
    if retained['first_index'] != keep or retained['first_name'] != by_index[keep]['name']:
        _fail('FLOOR')
    eligible_bytes = 0
    for row in segments:
        if row['archive_eligible'] is not (row['name'] != 'wal' and row['index'] < keep):
            _fail('ELIGIBLE_PREFIX')
        if row['archive_eligible']:
            if row['bytes'] > MAX_CANDIDATE_BYTES:
                _fail('CANDIDATE_BUDGET')
            eligible_bytes += row['bytes']
    if (type(value['safe_to_archive']) is not bool
            or value['safe_to_archive'] is not any(row['archive_eligible'] for row in segments)
            or type(value['archive_eligible_bytes']) is not int
            or value['archive_eligible_bytes'] != eligible_bytes
            or retained['bytes'] != total - eligible_bytes):
        _fail('REVIEW_TOTALS')
    return json.loads(_canonical(value)), root


def _identity(info):
    if not info.st_ino:
        _fail('FILE_IDENTITY')
    return [info.st_dev, info.st_ino]


def _file_info(path_or_fd):
    """Use one identity/time representation for Windows names and handles.

    Python path and CRT descriptor stat variants need not expose identical
    Windows metadata. Query both through secure no-follow Win32 handles;
    retain the actual volume/file index and native change/write timestamps.
    """
    if os.name != 'nt':
        return os.fstat(path_or_fd) if isinstance(path_or_fd, int) else os.lstat(path_or_fd)
    import msvcrt
    close = not isinstance(path_or_fd, int)
    descriptor = secure_open(_checked(path_or_fd), os.O_RDONLY | NOFOLLOW) if close else path_or_fd
    try:
        handle = msvcrt.get_osfhandle(descriptor)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        query = kernel.GetFileInformationByHandle
        query.argtypes = [wintypes.HANDLE, ctypes.POINTER(_FileInformation)]
        query.restype = wintypes.BOOL
        basic_query = kernel.GetFileInformationByHandleEx
        basic_query.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        basic_query.restype = wintypes.BOOL
        info, basic = _FileInformation(), _WindowsBasicInformation()
        if not query(handle, ctypes.byref(info)) or not basic_query(handle, 0, ctypes.byref(basic), ctypes.sizeof(basic)):
            raise ctypes.WinError(ctypes.get_last_error())
        if info.attributes & (0x400 | 0x10) or basic.attributes & (0x400 | 0x10) or info.links != 1:
            _fail('REGULAR_FILE')
        # FILETIME is in 100 ns ticks since 1601, not the Unix epoch.
        epoch = 116444736000000000
        return SimpleNamespace(st_dev=info.volume, st_ino=(info.index_high << 32) | info.index_low,
            st_size=(info.size_high << 32) | info.size_low, st_nlink=info.links,
            st_mode=stat.S_IFREG, st_mtime_ns=(basic.written - epoch) * 100,
            st_ctime_ns=(basic.changed - epoch) * 100)
    finally:
        if close:
            os.close(descriptor)


def _stamp(info):
    return dict(identity=_identity(info), bytes=info.st_size,
                mtime_ns=info.st_mtime_ns, ctime_ns=info.st_ctime_ns)


def _regular(path, maximum=MAX_TOTAL_BYTES):
    path = _checked(path)
    info = _file_info(path)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not 0 <= info.st_size <= maximum or not owned_by_current_user(path)):
        _fail('REGULAR_FILE')
    _identity(info)
    return info


def _same(path, before):
    after = _regular(path, max(before['bytes'], MAX_MANIFEST_BYTES))
    if _stamp(after) != before:
        _fail('FILE_CHANGED')


def _hash_raw(path, descriptor, check, *, identity=None, combined=None):
    before = _regular(path)
    expected = _stamp(before)
    if before.st_size != descriptor['bytes'] or identity is not None and _identity(before) != identity:
        _fail('RAW_CHANGED')
    digest = hashlib.sha256()
    count = 0
    with os.fdopen(secure_open(path, os.O_RDONLY | NOFOLLOW), 'rb', buffering=0) as stream:
        if _stamp(_file_info(stream.fileno())) != expected:
            _fail('RAW_CHANGED')
        while True:
            check()
            block = stream.read(BUFFER_BYTES)
            if not block:
                break
            count += len(block)
            if count > descriptor['bytes']:
                _fail('RAW_CHANGED')
            digest.update(block)
            if combined is not None:
                combined.update(block)
        if _stamp(_file_info(stream.fileno())) != expected:
            _fail('RAW_CHANGED')
    _same(path, expected)
    if count != descriptor['bytes'] or digest.hexdigest() != descriptor['sha256']:
        _fail('RAW_HASH')
    return expected


def _listing(wal):
    _checked(wal, directory=True)
    names = set()
    with os.scandir(wal) as entries:
        for entry in entries:
            if len(names) >= MAX_FILES or entry.name in names:
                _fail('SEGMENT_COUNT')
            names.add(entry.name)
    return names


def _snapshot(review, check, *, saved=None):
    wal = _checked(Path(review['root']) / 'data' / 'cs.wal', directory=True)
    if _listing(wal) != {row['name'] for row in review['orderedsegments']}:
        _fail('RAW_SET_CHANGED')
    combined = hashlib.sha256()
    snapshots = {}
    for row in review['orderedsegments']:
        old = saved.get(row['name']) if saved is not None else None
        snapshots[row['name']] = _hash_raw(wal / row['name'], row, check,
            identity=old['identity'] if old is not None else None,
            combined=combined if not row['archive_eligible'] else None)
        if old is not None and snapshots[row['name']] != old:
            _fail('RAW_CHANGED')
    if combined.hexdigest() != review['retained_raw']['sha256']:
        _fail('RETAINED_HASH')
    return snapshots


def _rename(source, destination, *, replace=False):
    """Same-volume, durable rename; immutable targets never get replacement."""
    source, destination = _checked(source), _checked(destination)
    _checked(source.parent, directory=True)
    _checked(destination.parent, directory=True)
    if source.parent.stat().st_dev != destination.parent.stat().st_dev:
        _fail('CROSS_VOLUME')
    if not replace and destination.exists():
        _fail('DESTINATION_EXISTS')
    if os.name == 'nt':
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        move = kernel.MoveFileExW
        move.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        move.restype = wintypes.BOOL
        if not move(str(source), str(destination), 0x8 | (0x1 if replace else 0)):
            raise ctypes.WinError(ctypes.get_last_error())
    elif replace:
        atomic_replace(source, destination)
    elif sys.platform.startswith('linux'):
        library = ctypes.CDLL(None, use_errno=True)
        rename = getattr(library, 'renameat2', None)
        if rename is None:
            _fail('EXCLUSIVE_RENAME_UNAVAILABLE')
        rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
            raise OSError(ctypes.get_errno(), 'Exclusive archive rename failed')
    else:
        _fail('EXCLUSIVE_RENAME_UNAVAILABLE')
    sync_directory(source.parent)
    if source.parent != destination.parent:
        sync_directory(destination.parent)


def _mkdir(path):
    _checked(path.parent, directory=True)
    if not path.exists():
        path.mkdir(mode=0o700)
        set_private_mode(path, 0o700)
        sync_directory(path.parent)
    return _checked(path, directory=True)


def _json_read(path):
    before = _regular(path, MAX_MANIFEST_BYTES)
    with os.fdopen(secure_open(path, os.O_RDONLY | NOFOLLOW), 'rb', buffering=0) as stream:
        if _stamp(_file_info(stream.fileno())) != _stamp(before):
            _fail('MANIFEST_CHANGED')
        raw = stream.read(MAX_MANIFEST_BYTES + 1)
        if len(raw) > MAX_MANIFEST_BYTES or _stamp(_file_info(stream.fileno())) != _stamp(before):
            _fail('MANIFEST_CHANGED')
    _same(path, _stamp(before))
    value = json.loads(raw)
    _plain(value)
    return value


def _json_publish(path, value):
    raw = _canonical(value) + b'\n'
    if len(raw) > MAX_MANIFEST_BYTES:
        _fail('MANIFEST_SIZE')
    prior = _stamp(_regular(path, MAX_MANIFEST_BYTES)) if path.exists() else None
    temporary = path.parent / ('.' + path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary_stamp = None
    temporary_identity = None
    try:
        with os.fdopen(secure_open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL), 'wb', buffering=0) as stream:
            _write(stream, raw)
            stream.flush()
            os.fsync(stream.fileno())
            temporary_identity = _identity(_file_info(stream.fileno()))
        # Writable-handle close may finalize Windows last-write metadata.
        # Retain creation identity, then freeze the closed file's full stamp.
        temporary_stamp = _stamp(_regular(temporary, MAX_MANIFEST_BYTES))
        if temporary_stamp['identity'] != temporary_identity:
            _fail('MANIFEST_CHANGED')
        _same(temporary, temporary_stamp)
        if prior is not None:
            _same(path, prior)
        elif path.exists():
            _fail('MANIFEST_CHANGED')
        _rename(temporary, path, replace=prior is not None)
        published = _regular(path, MAX_MANIFEST_BYTES)
        if (_identity(published) != temporary_stamp['identity']
                or published.st_size != temporary_stamp['bytes'] or _json_read(path) != value):
            _fail('MANIFEST_CHANGED')
    finally:
        # Only our still-identical unpublished staging file is removable.
        if temporary_stamp is not None and temporary.exists():
            _same(temporary, temporary_stamp)
            temporary.unlink()
            sync_directory(temporary.parent)


def _layout(review, *, create):
    root = _checked(review['root'], directory=True)
    archive = root.parent / 'wal-archive'
    marker = dict(schema='gg.consensus.wal-archive.v1', root=str(root), genesis_hash=review['genesis_hash'])
    if create:
        existed = archive.exists()
        _mkdir(archive)
        marker_path = archive / 'archive.json'
        if not marker_path.exists():
            if existed and any(archive.iterdir()):
                _fail('UNKNOWN_ARCHIVE')
            _json_publish(marker_path, marker)
    _checked(archive, directory=True)
    if _json_read(archive / 'archive.json') != marker:
        _fail('ARCHIVE_CONTEXT')
    for name in ('objects', 'transactions', 'quarantine', 'work'):
        if create:
            _mkdir(archive / name)
        else:
            _checked(archive / name, directory=True)
    plan = review['plan_sha256']
    for name in ('quarantine', 'work'):
        if create:
            _mkdir(archive / name / plan)
        else:
            _checked(archive / name / plan, directory=True)
    if archive.stat().st_dev != (root / 'data' / 'cs.wal').stat().st_dev:
        _fail('CROSS_VOLUME')
    return archive


def _object(path, descriptor, check, *, recorded=None):
    before = _regular(path, descriptor['bytes'] + BUFFER_BYTES)
    expected = _stamp(before)
    encoded = hashlib.sha256()
    decoded = hashlib.sha256()
    decoder = zlib.decompressobj(31)
    count = 0
    with os.fdopen(secure_open(path, os.O_RDONLY | NOFOLLOW), 'rb', buffering=0) as stream:
        if _stamp(_file_info(stream.fileno())) != expected:
            _fail('OBJECT_CHANGED')
        while True:
            check()
            block = stream.read(BUFFER_BYTES)
            if not block:
                break
            encoded.update(block)
            if decoder.eof:
                _fail('OBJECT_TRAILING_BYTES')
            pending = block
            while pending:
                raw = decoder.decompress(pending, BUFFER_BYTES)
                pending = decoder.unconsumed_tail
                count += len(raw)
                if count > descriptor['bytes']:
                    _fail('OBJECT_LENGTH')
                decoded.update(raw)
                if decoder.unused_data:
                    _fail('OBJECT_TRAILING_BYTES')
            if decoder.eof and stream.read(1):
                _fail('OBJECT_TRAILING_BYTES')
            if decoder.eof:
                break
        if _stamp(_file_info(stream.fileno())) != expected:
            _fail('OBJECT_CHANGED')
    _same(path, expected)
    if not decoder.eof or count != descriptor['bytes'] or decoded.hexdigest() != descriptor['sha256']:
        _fail('OBJECT_HASH')
    result = dict(bytes=before.st_size, sha256=encoded.hexdigest(), identity=_identity(before))
    if recorded is not None and result != recorded:
        _fail('IMMUTABLE_OBJECT_CHANGED')
    return result


def _write(stream, raw):
    view = memoryview(raw)
    while view:
        count = stream.write(view[:BUFFER_BYTES])
        if count is None or count <= 0:
            _fail('SHORT_WRITE')
        view = view[count:]


def _compress(source, temporary, descriptor, check, source_stamp, *, remember, temporary_identity=None):
    if descriptor['archive_eligible'] is not True or descriptor['bytes'] > MAX_CANDIDATE_BYTES:
        _fail('CANDIDATE_BUDGET')
    compressor = zlib.compressobj(3, zlib.DEFLATED, 31)
    digest = hashlib.sha256()
    count = 0
    compressed_count = 0
    with os.fdopen(secure_open(source, os.O_RDONLY | NOFOLLOW), 'rb', buffering=0) as incoming:
        if _stamp(_file_info(incoming.fileno())) != source_stamp:
            _fail('RAW_CHANGED')
        if temporary_identity is None:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            staging_before = None
        else:
            staging_before = _stamp(_regular(temporary, descriptor['bytes'] + BUFFER_BYTES))
            if staging_before['identity'] != temporary_identity:
                _fail('STAGING_CHANGED')
            flags = os.O_WRONLY
        with os.fdopen(secure_open(temporary, flags), 'wb', buffering=0) as outgoing:
            info = _file_info(outgoing.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                _fail('STAGING_CHANGED')
            if temporary_identity is None:
                remember(_identity(info))
            else:
                if _stamp(info) != staging_before:
                    _fail('STAGING_CHANGED')
                # Only a journal-identified incomplete object is restarted;
                # the exact original is still open and has not been retired.
                os.ftruncate(outgoing.fileno(), 0)
            while True:
                check()
                # Smaller input leaves room for gzip's framing/deflate overhead.
                block = incoming.read(BUFFER_BYTES // 2)
                if not block:
                    break
                digest.update(block)
                count += len(block)
                if count > descriptor['bytes']:
                    _fail('RAW_CHANGED')
                encoded = compressor.compress(block)
                if len(encoded) > BUFFER_BYTES:
                    _fail('COMPRESSION_BUFFER')
                compressed_count += len(encoded)
                if compressed_count > descriptor['bytes'] + BUFFER_BYTES:
                    _fail('OBJECT_BUDGET')
                _write(outgoing, encoded)
            encoded = compressor.flush()
            if len(encoded) > BUFFER_BYTES:
                _fail('COMPRESSION_BUFFER')
            compressed_count += len(encoded)
            if compressed_count > descriptor['bytes'] + BUFFER_BYTES:
                _fail('OBJECT_BUDGET')
            _write(outgoing, encoded)
            outgoing.flush()
            os.fsync(outgoing.fileno())
        if _stamp(_file_info(incoming.fileno())) != source_stamp:
            _fail('RAW_CHANGED')
    _same(source, source_stamp)
    if count != descriptor['bytes'] or digest.hexdigest() != descriptor['sha256']:
        _fail('RAW_HASH')


def _transaction(archive, review):
    path = archive / 'transactions' / (review['plan_sha256'] + '.json')
    transaction = _json_read(path)
    eligible = [row for row in review['orderedsegments'] if row['archive_eligible']]
    if (type(transaction) is not dict or set(transaction) != {'schema', 'review', 'source_snapshots', 'entries', 'state'}
            or transaction['schema'] != TRANSACTION_SCHEMA or transaction['review'] != review
            or transaction['state'] not in ('RUNNING', 'COMPLETE')
            or type(transaction['source_snapshots']) is not dict
            or set(transaction['source_snapshots']) != {row['name'] for row in review['orderedsegments']}
            or type(transaction['entries']) is not list or len(transaction['entries']) != len(eligible)):
        _fail('TRANSACTION_CONTEXT')
    for original, entry in zip(eligible, transaction['entries']):
        if (type(entry) is not dict or set(entry) - {'name', 'state', 'object', 'source_identity', 'temporary_identity'}
                or entry.get('name') != original['name'] or entry.get('state') not in STATES):
            _fail('TRANSACTION_ENTRY')
        if entry['state'] != 'RAW' and ('object' not in entry or 'source_identity' not in entry):
            _fail('TRANSACTION_ENTRY')
        if 'temporary_identity' in entry and (type(entry['temporary_identity']) is not list
                or len(entry['temporary_identity']) != 2
                or any(type(item) is not int for item in entry['temporary_identity'])):
            _fail('TRANSACTION_ENTRY')
    for row in review['orderedsegments']:
        saved = transaction['source_snapshots'][row['name']]
        if (type(saved) is not dict or set(saved) != {'identity', 'bytes', 'mtime_ns', 'ctime_ns'}
                or saved['bytes'] != row['bytes'] or type(saved['identity']) is not list
                or len(saved['identity']) != 2 or any(type(item) is not int for item in saved['identity'])
                or any(type(saved[field]) is not int for field in ('mtime_ns', 'ctime_ns'))):
            _fail('TRANSACTION_IDENTITY')
    for entry in transaction['entries']:
        if 'source_identity' in entry and entry['source_identity'] != transaction['source_snapshots'][entry['name']]['identity']:
            _fail('TRANSACTION_IDENTITY')
        if 'object' in entry:
            record = entry['object']
            if (type(record) is not dict or set(record) != {'bytes', 'sha256', 'identity'}
                    or not _integer(record['bytes'], MAX_OBJECT_BYTES)
                    or not _hex(record['sha256']) or type(record['identity']) is not list
                    or len(record['identity']) != 2 or any(type(item) is not int for item in record['identity'])):
                _fail('TRANSACTION_OBJECT')
    if transaction['state'] == 'COMPLETE' and any(entry['state'] != 'DONE' for entry in transaction['entries']):
        _fail('TRANSACTION_COMPLETION')
    return path, transaction


def _recovery_review(original, current, transaction, archive, check):
    if any(original[name] != current[name] for name in REVIEW_FIELDS - RECOVERY_DIFFERENCES):
        _fail('RECOVERY_CONTEXT_CHANGED')
    rows, remaining = original['orderedsegments'], current['orderedsegments']
    missing = len(rows) - len(remaining)
    if missing < 0 or rows[missing:] != remaining:
        _fail('RECOVERY_SUFFIX_CHANGED')
    for position, row in enumerate(rows[:missing]):
        if not row['archive_eligible']:
            _fail('RECOVERY_PROTECTED_FILE')
        entry = transaction['entries'][position]
        if entry['state'] not in ('MOVE_PENDING', 'QUARANTINED', 'DONE'):
            _fail('RECOVERY_UNEXPLAINED_MISSING')
        _object(archive / 'objects' / (row['sha256'] + '.gz'), row, check, recorded=entry['object'])
    return missing


def _assert_remaining(review, snapshots, retired):
    wal = Path(review['root']) / 'data' / 'cs.wal'
    if _listing(wal) != {row['name'] for row in review['orderedsegments'][retired:]}:
        _fail('RAW_SET_CHANGED')
    for row in review['orderedsegments'][retired:]:
        _same(wal / row['name'], snapshots[row['name']])


def _result(review, transaction, state):
    done = [row for row, entry in zip(
        (row for row in review['orderedsegments'] if row['archive_eligible']), transaction['entries'])
        if entry['state'] == 'DONE']
    count = sum(row['archive_eligible'] for row in review['orderedsegments'])
    archived_bytes = sum(row['bytes'] for row in done)
    return dict(state=state, archived_files=len(done), archived_raw_bytes=archived_bytes,
        remaining_files=count - len(done), remaining_raw_bytes=review['archive_eligible_bytes'] - archived_bytes)


def _run(review, *, revalidate, cancelled, check_budget, recovery):
    if not all(callable(callback) for callback in (revalidate, cancelled, check_budget)):
        _fail('CALLBACK_REQUIRED')
    review, root = _review(review)
    check_budget()
    if recovery:
        archive = _layout(review, create=False)
        manifest, transaction = _transaction(archive, review)
        current, _ = _review(revalidate())
        retired = _recovery_review(review, current, transaction, archive, check_budget)
        snapshots = transaction['source_snapshots']
        _snapshot(current, check_budget, saved=snapshots)
    else:
        snapshots = _snapshot(review, check_budget)
        current, _ = _review(revalidate())
        if current != review:
            _fail('PLAN_CHANGED')
        retired = 0
        _assert_remaining(review, snapshots, retired)
        # A non-eligible review is a read-only no-op, without an archive tree.
        if not review['safe_to_archive']:
            return _result(review, {'entries':[]}, 'NOTHING_TO_ARCHIVE')
        if cancelled():
            return _result(review, {'entries':[]}, 'CANCELLED')
        archive = _layout(review, create=True)
        manifest = archive / 'transactions' / (review['plan_sha256'] + '.json')
        if manifest.exists():
            _fail('RECOVER_SAME_REQUIRED')
        transaction = dict(schema=TRANSACTION_SCHEMA, review=review, source_snapshots=snapshots,
            state='RUNNING', entries=[dict(name=row['name'], state='RAW')
                for row in review['orderedsegments'] if row['archive_eligible']])
        _json_publish(manifest, transaction)
    wal = root / 'data' / 'cs.wal'
    quarantine = archive / 'quarantine' / review['plan_sha256']
    work = archive / 'work' / review['plan_sha256']
    eligible = [row for row in review['orderedsegments'] if row['archive_eligible']]
    allowed = {row['name'] for row in eligible}
    if any(item.name not in allowed for item in quarantine.iterdir()):
        _fail('QUARANTINE_UNCERTAIN')
    for position, (row, entry) in enumerate(zip(eligible, transaction['entries'])):
        check_budget()
        _assert_remaining(review, snapshots, retired)
        if cancelled():
            return _result(review, transaction, 'CANCELLED')
        source = wal / row['name']
        target = quarantine / row['name']
        object_path = archive / 'objects' / (row['sha256'] + '.gz')
        if position >= retired:
            if position != retired or target.exists():
                _fail('RETIREMENT_ORDER')
            _hash_raw(source, row, check_budget, identity=snapshots[row['name']]['identity'])
            if entry['state'] == 'DONE':
                _fail('COMPLETION_RAW_PRESENT')
            if object_path.exists():
                record = _object(object_path, row, check_budget, recorded=entry.get('object'))
            else:
                if entry.get('object') is not None:
                    _fail('IMMUTABLE_OBJECT_MISSING')
                temporary = work / (row['name'] + '.gz.part')
                if temporary.exists():
                    if 'temporary_identity' in entry:
                        _compress(source, temporary, row, check_budget, snapshots[row['name']],
                            remember=lambda identity: None, temporary_identity=entry['temporary_identity'])
                    else:
                        # A crash before staging identity was journaled can
                        # be adopted only if it is already a complete object.
                        # An uncertain partial file remains intact for review.
                        _object(temporary, row, check_budget)
                else:
                    if 'temporary_identity' in entry:
                        _fail('STAGING_MISSING')
                    def remember(identity):
                        entry['temporary_identity'] = identity
                        _json_publish(manifest, transaction)
                    _compress(source, temporary, row, check_budget, snapshots[row['name']], remember=remember)
                record = _object(temporary, row, check_budget)
                _rename(temporary, object_path)
                _object(object_path, row, check_budget, recorded=record)
            entry.update(state='ARCHIVED', object=record, source_identity=snapshots[row['name']]['identity'])
            leftover = work / (row['name'] + '.gz.part')
            if leftover.exists():
                before = _regular(leftover, row['bytes'] + BUFFER_BYTES)
                if 'temporary_identity' in entry:
                    if _identity(before) != entry['temporary_identity']:
                        _fail('STAGING_CHANGED')
                    # Journal ownership is exact. Both the raw original and
                    # its independently verified immutable object still exist.
                    _same(leftover, _stamp(before))
                else:
                    # Only an exact complete duplicate is sufficiently known
                    # to remove when no creation identity was journaled.
                    verified = _object(leftover, row, check_budget)
                    if verified['identity'] != _identity(before):
                        _fail('STAGING_CHANGED')
                _same(leftover, _stamp(before))
                leftover.unlink()
                sync_directory(work)
            entry.pop('temporary_identity', None)
            _json_publish(manifest, transaction)
            _assert_remaining(review, snapshots, retired)
            if record['bytes'] >= row['bytes']:
                # Preserve this raw file and the entire later suffix. The
                # verified object/journal remain resumable, never completion.
                check_budget()
                return _result(review, transaction, 'NO_BENEFIT')
            if row['bytes'] + record['bytes'] > MAX_TRANSIENT_BYTES:
                _fail('TRANSIENT_BUDGET')
            _hash_raw(source, row, check_budget, identity=entry['source_identity'])
            entry['state'] = 'MOVE_PENDING'
            _json_publish(manifest, transaction)
            _rename(source, target)
            retired += 1
            _hash_raw(target, row, check_budget, identity=entry['source_identity'])
            entry['state'] = 'QUARANTINED'
            _json_publish(manifest, transaction)
        else:
            _object(object_path, row, check_budget, recorded=entry.get('object'))
        if target.exists():
            _object(object_path, row, check_budget, recorded=entry['object'])
            stamp = _hash_raw(target, row, check_budget, identity=entry['source_identity'])
            _same(target, stamp)
            target.unlink()
            sync_directory(quarantine)
        entry['state'] = 'DONE'
        _json_publish(manifest, transaction)
        check_budget()
    _assert_remaining(review, snapshots, retired)
    # Rehash every kept original, including the floor file, highest closed, head.
    protected = dict(review, orderedsegments=review['orderedsegments'][retired:])
    _snapshot(protected, check_budget, saved=snapshots)
    transaction['state'] = 'COMPLETE'
    _json_publish(manifest, transaction)
    check_budget()
    return _result(review, transaction, 'COMPLETE')


def validate_review(value):
    """Validate and copy native plan shape/hash; this grants no action authority."""
    return _review(value)[0]


def apply(review, *, revalidate, cancelled, check_budget):
    """Apply/resume exactly the approved plan under caller-held offline leases.

    An existing same-plan journal always takes the strict recovery path. Even a
    recorded COMPLETE operation revalidates its native suffix and archive data.
    """
    return _run(review, revalidate=revalidate, cancelled=cancelled,
                check_budget=check_budget, recovery=transaction_exists(review))


def recover_same(review, *, revalidate, cancelled, check_budget):
    """Resume only this original plan and its journal-explained missing prefix.

    Fresh native review may omit only already archived oldest entries. Every
    native binding and retained-raw field must remain equal; no new candidates,
    widened replay floor or merely reconstructed matching plan is accepted.
    """
    return _run(review, revalidate=revalidate, cancelled=cancelled,
                check_budget=check_budget, recovery=True)


def transaction_exists(review):
    """Read-only presence check for this exact original plan; never authority."""
    review, root = _review(review)
    path = _checked(root.parent / 'wal-archive' / 'transactions' / (review['plan_sha256'] + '.json'))
    if not path.exists():
        return False
    _regular(path, MAX_MANIFEST_BYTES)
    return True


def summarize_progress(review):
    """Cheap, advisory recorded counts; no native or object verification.

    RECORDED_COMPLETE describes only the durable journal. The controller must
    still call apply() under its leases before treating recovery as verified.
    """
    review, _ = _review(review)
    if not transaction_exists(review):
        return _result(review, {'entries':[]}, 'NOT_STARTED')
    archive = _layout(review, create=False)
    _, transaction = _transaction(archive, review)
    return _result(review, transaction,
        'RECORDED_COMPLETE' if transaction['state'] == 'COMPLETE' else 'RECOVERY_PENDING')
