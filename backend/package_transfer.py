"""Local instruction-package transport; declarations never grant execution."""
from __future__ import annotations

import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unicodedata

from backend import workbench_registry as registry
from backend.platform_files import secure_open, NOFOLLOW, CLOEXEC, sync_directory
from backend.research_workbench import package_preflight, _redact

SCHEMA = 'gg.workbench.package-transfer.v1'
MANIFEST = 'GG-PACKAGE.json'
MAX_FILE = 4 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MAX_MANIFEST = 512 * 1024
MAX_FILES = 128
MAX_DEPTH = 8
FORMATS = {'SKILL': 'skill', 'CODEX_PLUGIN': 'codex-plugin',
           'GG_PROFILE': 'gg-profile', 'DECLARED': 'declared'}


def _fail(code):
    raise ValueError('PACKAGE_TRANSFER_' + code)


def _relative(value):
    if not isinstance(value, str) or not value or len(value) > 500:
        _fail('PATH_INVALID')
    parts = value.split('/')
    if len(parts) > MAX_DEPTH or any(part in {'', '.', '..'} for part in parts):
        _fail('PATH_INVALID')
    for part in parts:
        if (any(ord(c) < 32 or ord(c) == 127 or c in '\\:<>"|?*' for c in part)
                or part.endswith((' ', '.'))
                or re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', part)):
            _fail('PATH_INVALID')
    # Reuse the existing public-resource/private-file gate without filesystem IO.
    probe = object.__new__(registry._PackageReader)
    probe.root = Path('/')
    probe._path(value)
    return value


def _reader(root, *, manifest=False):
    return registry._PackageReader(root, max_file=MAX_MANIFEST if manifest else MAX_FILE,
        max_bytes=MAX_MANIFEST if manifest else MAX_TOTAL,
        max_files=1 if manifest else MAX_FILES, max_entries=MAX_FILES * 2)


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                _fail('DUPLICATE_KEY')
            result[key] = value
        return result
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=pairs,
                          parse_constant=lambda _: _fail('MANIFEST_INVALID'))
    except (UnicodeError, RecursionError, json.JSONDecodeError):
        _fail('MANIFEST_INVALID')


def _encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + '\n').encode('utf-8')


def _declaration(row):
    keys = ('name', 'format', 'artifact_kind', 'content_kind', 'version', 'purpose',
            'task', 'provider', 'supported_engines', 'management', 'upstream_id',
            'origins', 'requirements')
    value = {key: row.get(key) for key in keys}
    value.update({key: row[key] for key in registry._PACKAGE_COMPONENT_FIELDS if key in row})
    if 'catalog_terms' in row:
        from backend.package_catalog_terms import normalize_terms
        value['catalog_terms'] = normalize_terms(row['catalog_terms'])
    if isinstance(value.get('version'), dict):
        value['version'] = {key: value['version'].get(key) for key in ('declared', 'status')}
    text = _encode(value).decode('utf-8')
    if len(text.encode('utf-8')) > 64 * 1024 or _redact(text) != text:
        _fail('DECLARATION_UNAVAILABLE')
    return value


def _key(path):
    return unicodedata.normalize('NFC', path).casefold()


def _inventory(reader):
    """Only bounded, nonlinked entries; return directories separately from files."""
    directories, files, pending = [], [], ['']
    while pending:
        parent = pending.pop()
        for name in reader.children(parent):
            relative = (parent + '/' if parent else '') + name
            _relative(relative)
            item = reader.resource(relative)
            if item['status'] != 'PRESENT':
                _fail('CONTENT_UNAVAILABLE')
            if item['kind'] == 'DIRECTORY':
                directories.append(relative)
                pending.append(relative)
            else:
                files.append(relative)
            if len(files) > MAX_FILES or len(directories) > MAX_FILES:
                _fail('CONTENT_LIMIT')
    return sorted(directories), sorted(files)


def _validate_manifest(document):
    if (not isinstance(document, dict) or set(document) !=
            {'schema', 'declaration', 'files', 'directories', 'availability', 'coverage'}
            or document['schema'] != SCHEMA):
        _fail('MANIFEST_INVALID')
    declaration = document['declaration']
    if (not isinstance(declaration, dict) or declaration.get('format') not in FORMATS
            or _declaration(declaration) != declaration):
        _fail('DECLARATION_INVALID')
    component = {key: declaration[key] for key in registry._PACKAGE_COMPONENT_FIELDS if key in declaration}
    if registry._package_component_metadata(component) != component:
        _fail('DECLARATION_INVALID')
    for key in ('name', 'purpose', 'task', 'provider', 'upstream_id', 'artifact_kind', 'content_kind', 'management'):
        value = declaration.get(key)
        if value is not None and (not isinstance(value, str) or len(value) > 1024):
            _fail('DECLARATION_INVALID')
    version = declaration.get('version')
    if (not isinstance(version, dict) or set(version) != {'declared', 'status'}
            or not isinstance(version['status'], str)
            or (version['declared'] is not None and not isinstance(version['declared'], str))):
        _fail('DECLARATION_INVALID')
    for key in ('supported_engines', 'requirements'):
        values = declaration.get(key)
        if not isinstance(values, list) or len(values) > 64 or any(not isinstance(v, str) or len(v) > 1024 for v in values):
            _fail('DECLARATION_INVALID')
    origins = declaration.get('origins')
    if (not isinstance(origins, list) or len(origins) > 64
            or any(not isinstance(v, dict) or set(v) != {'kind', 'value', 'provenance'}
                   or any(not isinstance(item, str) or len(item) > 2048 for item in v.values()) for v in origins)):
        _fail('DECLARATION_INVALID')
    files, directories, availability = (document[k] for k in ('files', 'directories', 'availability'))
    if (not isinstance(files, list) or len(files) > MAX_FILES
            or not isinstance(directories, list) or len(directories) > MAX_FILES
            or not isinstance(availability, list) or len(availability) > MAX_FILES * 2
            or document['coverage'] not in {'COMPLETE_STATIC', 'PARTIAL'}):
        _fail('MANIFEST_INVALID')
    names, total = set(), 0
    for item in files:
        if (not isinstance(item, dict) or set(item) != {'path', 'bytes', 'sha256', 'role'}
                or type(item['bytes']) is not int or not 0 <= item['bytes'] <= MAX_FILE
                or not isinstance(item['sha256'], str) or not re.fullmatch('[a-f0-9]{64}', item['sha256'])
                or item['role'] not in {'MANIFEST', 'INSTRUCTION', 'RESOURCE'}):
            _fail('FILE_RECORD_INVALID')
        name = _relative(item['path']); folded = _key(name)
        if folded in names:
            _fail('NAME_COLLISION')
        names.add(folded); total += item['bytes']
    if total > MAX_TOTAL:
        _fail('CONTENT_LIMIT')
    for path in directories:
        folded = _key(_relative(path))
        if folded in names:
            _fail('NAME_COLLISION')
        names.add(folded)
    file_names = {_key(item['path']) for item in files}
    for path in [*(item['path'] for item in files), *directories]:
        if any(_key('/'.join(path.split('/')[:i])) in file_names
               for i in range(1, len(path.split('/')))):
            _fail('NAME_COLLISION')
    for item in availability:
        if (not isinstance(item, dict) or set(item) != {'path', 'status', 'reason'}
                or not all(isinstance(item[k], str) and len(item[k]) <= 1024
                           for k in ('path', 'status', 'reason'))
                or item['status'] not in {'INCLUDED', 'MISSING', 'BLOCKED', 'UNKNOWN', 'EXTERNAL_DECLARATION'}):
            _fail('AVAILABILITY_INVALID')
    included = [item['path'] for item in availability if item['status'] == 'INCLUDED']
    if len(included) != len(files) or set(included) != {item['path'] for item in files}:
        _fail('AVAILABILITY_INVALID')
    partial = any(item['status'] != 'INCLUDED' for item in availability)
    if (document['coverage'] == 'PARTIAL') != partial:
        _fail('COVERAGE_INVALID')
    raw = _encode(document)
    if len(raw) > MAX_MANIFEST or _redact(raw.decode('utf-8')) != raw.decode('utf-8'):
        _fail('MANIFEST_INVALID')
    return document


def _receipt(schema, status, document, **values):
    return dict(schema='gg.workbench.package-' + schema + '.v1', status=status,
        coverage=document['coverage'], declaration=document['declaration'],
        files=document['files'], availability=document['availability'],
        omissions=[item for item in document['availability'] if item['status'] != 'INCLUDED'],
        executed=False, runtime_verified=False, action_authority='NONE', **values)


def _capability_availability(row, blobs):
    """A plugin format alone is not evidence of an external or hidden service."""
    output = []
    for resource in row.get('declared_resources', []):
        if resource.get('declaration') != 'apps':
            continue
        path = resource['path']; raw = blobs.get(path)
        endpoint, pending, inspected = False, [], 0
        if raw is not None:
            try:
                pending = [_json(raw)]
            except ValueError:
                pass
        while pending and inspected < 256:
            current = pending.pop(); inspected += 1
            if isinstance(current, dict):
                for key, value in current.items():
                    if key in {'url', 'endpoint', 'service_url'} and isinstance(value, str) and value.startswith(('https://', 'http://')):
                        endpoint = True
                    elif isinstance(value, (list, dict)):
                        pending.append(value)
            elif isinstance(current, list):
                pending.extend(value for value in current[:256] if isinstance(value, (list, dict)))
        output.append(dict(path='[apps: ' + path + ']',
            status='EXTERNAL_DECLARATION' if endpoint else 'UNKNOWN',
            reason='REMOTE_ENDPOINT_DECLARED' if endpoint else 'APP_IMPLEMENTATION_NOT_VERIFIED'))
    if row['format'] == 'DECLARED':
        output.append(dict(path='[runtime implementation]', status='UNKNOWN',
                           reason='DECLARED_ARTIFACT_RUNTIME_NOT_VERIFIED'))
    return output


def _read_bundle(root, *, verify_files):
    envelope = _reader(root, manifest=True)
    if set(envelope.children()) != {MANIFEST, 'content'}:
        _fail('ENVELOPE_INVENTORY_INVALID')
    raw, _ = envelope.read_bytes(MANIFEST)
    document = _validate_manifest(_json(raw))
    content = _reader(envelope.root / 'content')
    blobs = {}
    if verify_files:
        directories, files = _inventory(content)
        if (directories != sorted(document['directories'])
                or files != sorted(item['path'] for item in document['files'])):
            _fail('INVENTORY_CHANGED')
        for item in document['files']:
            data, actual = content.read_bytes(item['path'])
            if len(data) != item['bytes'] or actual['source_sha256'] != item['sha256']:
                _fail('CONTENT_CHANGED')
            try:
                text = data.decode('utf-8-sig')
            except UnicodeError:
                text = None
            if text is not None and _redact(text) != text:
                _fail('SENSITIVE_CONTENT')
            blobs[item['path']] = data
    revision = hashlib.sha256(str(envelope.root).encode('utf-8') + b'\0' + raw).hexdigest()
    return envelope.root, document, revision, blobs


def source_from_bundle(bundle_root, verify_files=False):
    root, document, _, _ = _read_bundle(bundle_root, verify_files=verify_files)
    declaration = document['declaration']
    return dict(path=str(root / 'content'), format=FORMATS[declaration['format']],
        name=declaration.get('name'), purpose=declaration.get('purpose'),
        provider=declaration.get('provider'), task=declaration.get('task'),
        supported_engines=declaration.get('supported_engines') or [], management='LOCAL_VARIANT',
        upstream_id=declaration.get('upstream_id'), artifact_kind=declaration.get('artifact_kind'),
        content_kind=declaration.get('content_kind'), version=(declaration.get('version') or {}).get('declared'),
        requirements=declaration.get('requirements') or [],
        **{key: declaration[key] for key in registry._PACKAGE_COMPONENT_FIELDS if key in declaration},
        **({'catalog_terms': declaration['catalog_terms']} if 'catalog_terms' in declaration else {}),
        origin_urls=[item['value'] for item in declaration.get('origins') or []
                     if isinstance(item, dict) and isinstance(item.get('value'), str)
                     and item['value'].startswith(('https://', 'http://'))],
        origin_records=declaration.get('origins') or [])


def inspect_package_import(bundle_root):
    root, document, revision, _ = _read_bundle(bundle_root, verify_files=True)
    blockers = []
    if not _importable(document):
        blockers.append('ENTRYPOINT_NOT_INCLUDED')
    else:
        try:
            _native_package(root)
        except (OSError, ValueError, TypeError):
            blockers.append('NATIVE_PACKAGE_INVALID')
    return _receipt('import-review', 'REVIEWED' if document['coverage'] == 'COMPLETE_STATIC'
                    else 'REVIEWED_PARTIAL', document, bundle_root=str(root), review_revision=revision,
                    importable=not blockers, import_blockers=blockers)


def preview_package_import(bundle_root, review_revision, relative, source_sha256):
    """Return one exact reviewed source snapshot; package prose grants nothing."""
    from copy import deepcopy
    if (not isinstance(review_revision, str) or not re.fullmatch('[a-f0-9]{64}', review_revision)
            or not isinstance(source_sha256, str) or not re.fullmatch('[a-f0-9]{64}', source_sha256)):
        _fail('PREVIEW_REFERENCE_INVALID')
    relative = _relative(relative)
    root, manifest, revision, blobs = _read_bundle(bundle_root, verify_files=True)
    if revision != review_revision:
        _fail('REVIEW_CHANGED')
    record = next((item for item in manifest['files'] if item['path'] == relative), None)
    if record is None:
        _fail('PREVIEW_FILE_NOT_LISTED')
    if record['sha256'] != source_sha256:
        _fail('PREVIEW_SOURCE_CHANGED')
    raw = blobs[relative]
    if b'\0' in raw:
        _fail('PREVIEW_NOT_TEXT')
    try:
        body = raw.decode('utf-8-sig')
    except UnicodeError:
        _fail('PREVIEW_NOT_TEXT')
    if _redact(body) != body:
        _fail('SENSITIVE_CONTENT')
    # The reviewed manifest and every included file are checked again after
    # reading. A different revision must never replace this review evidence.
    current_root, current_manifest, current_revision, _ = _read_bundle(root, verify_files=True)
    if (current_root != root or current_revision != revision or current_manifest != manifest):
        _fail('REVIEW_CHANGED')
    source = root / 'content' / relative
    reference = dict(schema='gg.workbench.package-source-reference.v1',
        bundle_root=str(root), review_revision=revision, path=relative,
        source=str(source), source_sha256=source_sha256, bytes=len(raw),
        package_name=manifest['declaration'].get('name'),
        package_format=manifest['declaration']['format'],
        origins=deepcopy(manifest['declaration'].get('origins') or []),
        provenance='UNTRUSTED_PACKAGE_SOURCE', read_only=True, action_authority='NONE')
    document = dict(source=str(source), directory=source.parent.as_uri(), label=source.name,
        text=body, revision=source_sha256, editable=False, links=[],
        packageReference=deepcopy(reference))
    return dict(schema='gg.workbench.package-preview-document.v1',
        reference=reference, document=document, read_only=True,
        action_authority='NONE', executed=False, runtime_verified=False)


def _importable(document):
    entrypoint = {'SKILL': 'SKILL.md', 'CODEX_PLUGIN': '.codex-plugin/plugin.json',
                  'GG_PROFILE': 'MANIFEST.json'}.get(document['declaration']['format'])
    return entrypoint is None or entrypoint in {item['path'] for item in document['files']}


def _native_package(root, context=None):
    """Read the native entry point before publishing; never load or execute it."""
    descriptor = source_from_bundle(root)
    local_context = dict(context or {}, sources=[descriptor], include_bundled=False)
    catalog = registry.package_catalog(local_context)
    rows = [row for row in catalog['packages'] if row['root'] == str(root / 'content')]
    if len(rows) != 1:
        _fail('NATIVE_PACKAGE_INVALID')
    row = rows[0]
    reference = {key: row[key] for key in ('id', 'source_revision')}
    preflight = package_preflight(reference, local_context)
    if preflight.get('status') not in {'STATIC_REVIEW', 'INCOMPLETE'}:
        _fail('NATIVE_PACKAGE_INVALID')
    return row, reference, preflight


def _destination(value):
    path = registry._package_path_syntax(value)
    if len(str(path)) > 1024 or path.name in {'', '.', '..'}:
        _fail('DESTINATION_INVALID')
    # Apply portable leaf rules even though this is a local absolute path.
    _relative(path.name)
    parent, info = registry._package_regular_path(path.parent, directory=True)
    if os.path.lexists(path):
        _fail('DESTINATION_EXISTS')
    return parent / path.name, (info.st_dev, info.st_ino)


def _publish_new(source, destination):
    """Atomic no-replace, matching the existing WAL archive's OS primitives."""
    if os.name == 'nt':
        function = ctypes.WinDLL('kernel32', use_last_error=True).MoveFileExW
        function.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        function.restype = ctypes.c_int
        if not function(str(source), str(destination), 8):
            raise ctypes.WinError(ctypes.get_last_error())
    elif sys.platform.startswith('linux'):
        libc = ctypes.CDLL(None, use_errno=True)
        function = getattr(libc, 'renameat2', None)
        if function is None:
            _fail('ATOMIC_PUBLISH_UNAVAILABLE')
        function.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        function.restype = ctypes.c_int
        if function(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code))
    else:
        _fail('ATOMIC_PUBLISH_UNAVAILABLE')


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = secure_open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW | CLOEXEC, 0o600)
    try:
        remaining = memoryview(data)
        while remaining:
            count = os.write(descriptor, remaining)
            if count <= 0:
                _fail('WRITE_INCOMPLETE')
            remaining = remaining[count:]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _materialize(document, blobs, destination, revalidate, validate=None):
    destination, identity = _destination(destination)
    published = False
    try:
        with tempfile.TemporaryDirectory(prefix='.gg-package-', dir=destination.parent) as temporary:
            stage = Path(temporary) / 'bundle'
            (stage / 'content').mkdir(parents=True)
            for name in document['directories']:
                (stage / 'content' / name).mkdir(parents=True, exist_ok=True)
            for name, data in blobs.items():
                _write(stage / 'content' / name, data)
            _write(stage / MANIFEST, _encode(document))
            _read_bundle(stage, verify_files=True)
            if validate is not None:
                validate(stage)
            revalidate()
            for path in sorted((stage / 'content' / name for name in document['directories']),
                               key=lambda value: len(value.parts), reverse=True):
                sync_directory(path)
            sync_directory(stage / 'content')
            sync_directory(stage)
            _, current = registry._package_regular_path(destination.parent, directory=True)
            if (current.st_dev, current.st_ino) != identity:
                _fail('DESTINATION_CHANGED')
            _publish_new(stage, destination)
            published = True
    except Exception as error:
        if published:
            raise ValueError('PACKAGE_TRANSFER_PUBLISHED_PACKAGE_UNVERIFIED') from error
        raise
    durability = 'FILE_SYNCED'
    try:
        sync_directory(destination.parent)
    except OSError:
        durability = 'DIRECTORY_SYNC_UNCONFIRMED'
    return destination, durability


def export_package(reference, destination, context=None):
    bound = registry.package_reference(reference, context)
    if bound['status'] != 'FOUND' or reference != bound['reference']:
        _fail('SOURCE_CHANGED')
    row = bound['package']; preflight = package_preflight(reference, context)
    reader = _reader(row['root'])
    target, _ = _destination(destination)
    if target.is_relative_to(reader.root):
        _fail('DESTINATION_INSIDE_SOURCE')
    blobs, records, directories, availability, listings = {}, {}, set(), [], {}
    instructions = {item['path'] for item in row.get('instructions', [])}
    manifest = (row.get('manifest') or {}).get('path')
    expected = {item['path']: item for item in preflight['inspected']}
    visited, folded = set(), {}

    def omitted(path, status, reason):
        if len(availability) >= MAX_FILES * 2:
            _fail('AVAILABILITY_LIMIT')
        availability.append(dict(path=str(path)[:1024], status=status, reason=reason))

    def collect(path):
        if path in visited:
            return
        visited.add(path)
        try:
            _relative(path)
            key = _key(path)
            if key in folded and folded[key] != path:
                _fail('NAME_COLLISION')
            folded[key] = path
            item = reader.resource(path)
            if item['status'] != 'PRESENT':
                omitted(path, item['status'], item.get('code', 'RESOURCE_UNAVAILABLE')); return
            if item['kind'] == 'DIRECTORY':
                directories.add(path)
                if len(directories) > MAX_FILES:
                    _fail('CONTENT_LIMIT')
                names = reader.children(path); listings[path] = names
                for name in names:
                    collect(path + '/' + name)
                return
            data, actual = reader.read_bytes(path)
            previous = expected.get(path)
            if previous and previous['source_sha256'] != actual['source_sha256']:
                _fail('SOURCE_CHANGED')
            try:
                text = data.decode('utf-8-sig')
            except UnicodeError:
                text = None
            if text is not None and _redact(text) != text:
                omitted(path, 'BLOCKED', 'SENSITIVE_CONTENT'); return
            role = ('INSTRUCTION' if path in instructions or Path(path).name in {'SKILL.md', 'INSTRUKTIONER.txt'}
                    else 'MANIFEST' if path == manifest else 'RESOURCE')
            blobs[path] = data
            records[path] = dict(path=path, bytes=len(data), sha256=actual['source_sha256'], role=role)
            omitted(path, 'INCLUDED', 'VERIFIED_BYTES')
            for parent in Path(path).parents:
                if str(parent) != '.': directories.add(parent.as_posix())
        except (OSError, ValueError) as error:
            if str(error) == 'PACKAGE_TRANSFER_SOURCE_CHANGED':
                raise
            code = str(error)
            omitted(path, 'UNKNOWN', code if re.fullmatch('PACKAGE_[A-Z_]+', code) else 'RESOURCE_NOT_TRANSFERRED')

    for path in ([manifest] if manifest else []) + list(instructions) + [item['path'] for item in preflight['resources']]:
        collect(path)
    for item in preflight['omissions']:
        if item['code'] not in {'DIRECTORY_CONTENT_UNINSPECTED', 'PACKAGE_READ_BUDGET'}:
            omitted(item.get('path', ''), 'UNKNOWN', item['code'])
    for item in preflight['resources']:
        if item['status'] == 'CHANGED':
            omitted(item['path'], 'UNKNOWN', 'DECLARED_RESOURCE_CHANGED')
    for item in _capability_availability(row, blobs):
        omitted(item['path'], item['status'], item['reason'])
    declaration = _declaration(row)
    document = dict(schema=SCHEMA, declaration=declaration,
        files=sorted(records.values(), key=lambda item: item['path']), directories=sorted(directories),
        availability=availability, coverage='PARTIAL' if any(item['status'] != 'INCLUDED' for item in availability) else 'COMPLETE_STATIC')
    _validate_manifest(document)

    def revalidate():
        if registry.package_reference(reference, context)['status'] != 'FOUND':
            _fail('SOURCE_CHANGED')
        fresh = _reader(row['root'])
        for path, record in records.items():
            _, actual = fresh.read_bytes(path)
            if actual['source_sha256'] != record['sha256']:
                _fail('SOURCE_CHANGED')
        for path, names in listings.items():
            if fresh.children(path) != names:
                _fail('SOURCE_CHANGED')

    target, durability = _materialize(document, blobs, destination, revalidate)
    return _receipt('export', 'EXPORTED' if document['coverage'] == 'COMPLETE_STATIC'
                    else 'EXPORTED_PARTIAL', document, destination=str(target), durability=durability)


def import_package(bundle_root, destination, review_revision, context=None):
    root, document, revision, blobs = _read_bundle(bundle_root, verify_files=True)
    if not isinstance(review_revision, str) or review_revision != revision:
        _fail('REVIEW_CHANGED')
    if not _importable(document):
        _fail('ENTRYPOINT_NOT_INCLUDED')
    _native_package(root, context)
    target, _ = _destination(destination)
    if target.is_relative_to(root):
        _fail('DESTINATION_INSIDE_SOURCE')

    def revalidate():
        if _read_bundle(root, verify_files=True)[2] != review_revision:
            _fail('REVIEW_CHANGED')

    target, durability = _materialize(document, blobs, destination, revalidate,
        validate=lambda stage: _native_package(stage, context))
    try:
        row, reference, preflight = _native_package(target, context)
    except Exception as error:
        raise ValueError('PACKAGE_TRANSFER_PUBLISHED_PACKAGE_UNVERIFIED') from error
    return _receipt('import', 'IMPORTED' if document['coverage'] == 'COMPLETE_STATIC'
                    else 'IMPORTED_PARTIAL', document, destination=str(target),
                    package=row, reference=reference, preflight=preflight, durability=durability)
