"""Bounded, read-only binary metadata. Header observations never establish behavior."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import struct
import uuid

MAX_TABLE = 65536
MAX_NAMES = 64
MAX_CATALOG = 4 * 1024 * 1024
PE_ARCH = {0x14c: ('x86', 32), 0x8664: ('x86-64', 64), 0x1c0: ('ARM', 32),
           0x1c4: ('ARM Thumb-2', 32), 0xaa64: ('ARM64', 64), 0xa641: ('ARM64EC', 64),
           0xa64e: ('ARM64X', 64), 0x200: ('IA-64', 64), 0x5032: ('RISC-V', 32),
           0x5064: ('RISC-V', 64), 0x5128: ('RISC-V', 128)}
ELF_ARCH = {3: ('x86', 32), 8: ('MIPS', None), 20: ('PowerPC', 32), 21: ('PowerPC64', 64),
            40: ('ARM', 32), 62: ('x86-64', 64), 183: ('ARM64', 64), 243: ('RISC-V', None),
            258: ('LoongArch', None)}
MACH_ARCH = {7: ('x86', 32), 0x1000007: ('x86-64', 64), 12: ('ARM', 32),
             0x100000c: ('ARM64', 64), 18: ('PowerPC', 32), 0x1000012: ('PowerPC64', 64)}


class Invalid(ValueError):
    pass


class View:
    def __init__(self, data, endian='<'):
        self.data, self.endian = data, endian

    def take(self, offset, length):
        self.check(offset, length)
        return self.data[offset:offset + length]

    def check(self, offset, length):
        if offset < 0 or length < 0 or offset > len(self.data) - length:
            raise Invalid('OUT_OF_FILE_RANGE')

    def fields(self, fmt, offset):
        return struct.unpack(self.endian + fmt, self.take(offset, struct.calcsize(self.endian + fmt)))

    def number(self, fmt, offset):
        return self.fields(fmt, offset)[0]

    def name(self, offset, end):
        # A terminated string must lie in its declared table, not a neighboring section.
        raw = self.take(offset, min(max(0, end - offset), 256))
        if b'\0' not in raw:
            raise Invalid('UNTERMINATED_NAME')
        return raw.split(b'\0', 1)[0].decode('utf-8', 'replace')


def _arch(table, machine, bits):
    label, expected = table.get(machine, ('UNKNOWN', None))
    return {'state': 'OBSERVED' if label != 'UNKNOWN' else 'UNKNOWN', 'name': label,
            'machine': machine, 'bits': bits,
            'consistency': 'CONFLICT' if expected is not None and expected != bits else
                           'CONSISTENT' if expected is not None else 'UNKNOWN'}


def _symbols(kind, names, count):
    return {'state': 'OBSERVED' if count else 'NOT_PRESENT', 'table': kind,
            'declared_entries': count, 'names': names[:MAX_NAMES],
            'sample_limit': MAX_NAMES, 'complete_names': count <= len(names)}


def _pe(data):
    v = View(data)
    pe = v.number('I', 60)
    if v.take(pe, 4) != b'PE\0\0':
        raise Invalid('PE_SIGNATURE_MISSING')
    machine, count, timestamp, symoff, nsyms, optsize, flags = v.fields('HHIIIHH', pe + 4)
    if count > 96 or nsyms > MAX_TABLE:
        raise Invalid('PE_TABLE_LIMIT')
    opt = pe + 24
    v.check(opt, optsize)
    magic = v.number('H', opt)
    if magic not in (0x10b, 0x20b):
        raise Invalid('PE_OPTIONAL_HEADER_MAGIC')
    bits, fixed, diroff = (32, 96, 92) if magic == 0x10b else (64, 112, 108)
    if optsize < fixed:
        raise Invalid('PE_OPTIONAL_HEADER_SIZE')
    ndirs = v.number('I', opt + diroff)
    if ndirs > (optsize - fixed) // 8:
        raise Invalid('PE_DIRECTORY_RANGE')
    sections = []
    for i in range(count):
        offset = opt + optsize + i * 40
        v.check(offset, 40)
        virtualsize, rva, size, raw = v.fields('IIII', offset + 8)
        if size:
            v.check(raw, size)
        sections.append((rva, size, raw))
    headers = v.number('I', opt + 60)

    def rva_span(addr, size):
        candidates = [raw + addr - start for start, n, raw in sections
                      if start <= addr and size <= n - (addr - start)]
        if addr < headers and size <= headers - addr:
            candidates.append(addr)
        if len(candidates) != 1:
            raise Invalid('PE_AMBIGUOUS_OR_UNMAPPED_RVA')
        v.check(candidates[0], size)
        return candidates[0]

    def directory(index):
        return v.fields('II', opt + fixed + index * 8) if index < ndirs else (0, 0)

    def pe_name(addr):
        offset = rva_span(addr, 1)
        limits = [raw + size for start, size, raw in sections if start <= addr < start + size]
        if addr < headers:
            limits.append(headers)
        return v.name(offset, min(limits))

    build = []
    warnings = []
    names = []
    export_count = 0
    addr, size = directory(0)
    if addr or size:
        if size < 40:
            raise Invalid('PE_EXPORT_RANGE')
        offset = rva_span(addr, size)
        export_count, nnames, funcs, nameptrs, ordinals = v.fields('IIIII', offset + 20)
        if max(export_count, nnames) > MAX_TABLE or nnames > export_count:
            raise Invalid('PE_EXPORT_LIMIT')
        table = rva_span(nameptrs, nnames * 4)
        ordtable = rva_span(ordinals, nnames * 2)
        ftable = rva_span(funcs, export_count * 4)
        for i in range(nnames):
            ordinal = v.number('H', ordtable + i * 2)
            if ordinal >= export_count:
                raise Invalid('PE_EXPORT_ORDINAL')
            # Only bounded names are retained; all table indices are checked.
            if i < MAX_NAMES:
                names.append(pe_name(v.number('I', table + i * 4)))
    if nsyms:
        if not symoff:
            raise Invalid('PE_COFF_TABLE_POINTER')
        v.check(symoff, nsyms * 18)
        strings = symoff + nsyms * 18
        strsize = v.number('I', strings)
        if strsize < 4:
            raise Invalid('PE_COFF_STRING_TABLE')
        v.check(strings, strsize)
        i = 0
        while i < nsyms:
            entry = symoff + i * 18
            extra = v.number('B', entry + 17)
            if extra >= nsyms - i:
                raise Invalid('PE_COFF_AUX_RANGE')
            if len(names) < MAX_NAMES:
                raw = v.take(entry, 8)
                if raw[:4] == b'\0' * 4:
                    noff = v.number('I', entry + 4)
                    if noff < 4:
                        raise Invalid('PE_COFF_NAME_OFFSET')
                    names.append(v.name(strings + noff, strings + strsize))
                else:
                    names.append(raw.split(b'\0', 1)[0].decode('utf-8', 'replace'))
            i += 1 + extra
    addr, size = directory(6)
    if addr or size:
        if size % 28 or size // 28 > 1024:
            raise Invalid('PE_DEBUG_RANGE')
        offset = rva_span(addr, size)
        for i in range(size // 28):
            kind, length, drva, raw = v.fields('IIII', offset + i * 28 + 12)
            if kind == 2:
                value = v.take(raw, length) if raw else v.take(rva_span(drva, length), length)
                if value.startswith(b'RSDS'):
                    if length < 25:
                        raise Invalid('PE_CODEVIEW_RANGE')
                    build.append({'kind': 'PE_CODEVIEW_RSDS', 'value': str(uuid.UUID(bytes_le=value[4:20])),
                                  'age': struct.unpack_from('<I', value, 20)[0],
                                  'meaning': 'debug build identity; not an application version'})
                    if len(build) > 32:
                        raise Invalid('PE_BUILD_ID_LIMIT')
    versions = []
    # Follow the bounded RT_VERSION resource tree; never scan arbitrary bytes for a version signature.
    addr, size = directory(2)
    if addr or size:
        base = rva_span(addr, size)
        seen = set()

        def resources(relative, depth):
            if depth > 3 or relative in seen or len(seen) >= 1024:
                raise Invalid('PE_RESOURCE_CYCLE_OR_DEPTH')
            seen.add(relative)
            if relative > size - 16:
                raise Invalid('PE_RESOURCE_RANGE')
            named, ids = v.fields('HH', base + relative + 12)
            if named + ids > 256 or relative + 16 + (named + ids) * 8 > size:
                raise Invalid('PE_RESOURCE_LIMIT')
            for i in range(named + ids):
                ident, child = v.fields('II', base + relative + 16 + i * 8)
                if depth == 0 and ident != 16:
                    continue
                if child & 0x80000000:
                    resources(child & 0x7fffffff, depth + 1)
                else:
                    if depth != 2 or child > size - 16:
                        raise Invalid('PE_VERSION_RESOURCE_SHAPE')
                    va, length = v.fields('II', base + child)
                    if length > 65536 or len(versions) >= 64:
                        raise Invalid('PE_VERSION_LIMIT')
                    raw = rva_span(va, length)
                    block = View(v.take(raw, length))
                    total, vallen, typ = block.fields('HHH', 0)
                    key = 'VS_VERSION_INFO\0'.encode('utf-16-le')
                    if total > length or total < 6 + len(key) or block.take(6, len(key)) != key:
                        raise Invalid('PE_VERSION_RESOURCE_KEY')
                    start = (6 + len(key) + 3) & ~3
                    if typ != 0 or vallen != 52 or start + vallen > total:
                        raise Invalid('PE_VERSION_FIXED_RANGE')
                    values = block.fields('13I', start)
                    if values[0] != 0xfeef04bd:
                        raise Invalid('PE_VERSION_FIXED_SIGNATURE')
                    for kind, a, b in [('FILE_VERSION', values[2], values[3]),
                                       ('PRODUCT_VERSION', values[4], values[5])]:
                        versions.append({'kind': kind, 'value': '.'.join(map(str, (a >> 16, a & 65535, b >> 16, b & 65535))),
                                         'meaning': 'embedded resource claim; not independently verified'})
        resources(0, 0)
    if timestamp:
        warnings.append('COFF timestamp is a raw header value, not a verified build date or release version.')
    return {'architecture': [_arch(PE_ARCH, machine, bits)], 'build_identity': build,
            'versions': versions, 'symbols': _symbols('PE exports / COFF', names, export_count + nsyms),
            'header': {'coff_timestamp_raw': timestamp, 'characteristics': flags}, 'warnings': warnings}


def _elf(data):
    if len(data) < 16 or data[4] not in (1, 2) or data[5] not in (1, 2) or data[6] != 1:
        raise Invalid('ELF_IDENT')
    bits = 32 if data[4] == 1 else 64
    v = View(data, '<' if data[5] == 1 else '>')
    fmt, shfmt, phfmt = ('HHIIIIIHHHHHH', '10I', '8I') if bits == 32 else ('HHIQQQIHHHHHH', 'IIQQQQIIQQ', 'II6Q')
    h = v.fields(fmt, 16)
    machine, version, phoff, shoff, ehsize, phsize, phnum, shsize, shnum, shstr = h[1], h[2], h[4], h[5], h[7], h[8], h[9], h[10], h[11], h[12]
    if version != 1 or ehsize != (52 if bits == 32 else 64):
        raise Invalid('ELF_HEADER_SIZE_OR_VERSION')
    if phnum == 65535 or (shoff and not shnum) or shstr == 65535:
        raise Invalid('ELF_EXTENDED_COUNTS_NOT_SUPPORTED')
    if phnum > 4096 or shnum > 4096:
        raise Invalid('ELF_TABLE_LIMIT')
    sections = []
    notes = set()
    if shnum:
        if shsize != struct.calcsize(v.endian + shfmt) or not shoff or shstr >= shnum:
            raise Invalid('ELF_SECTION_TABLE')
        v.check(shoff, shsize * shnum)
        for i in range(shnum):
            s = v.fields(shfmt, shoff + i * shsize)
            if s[1] != 8:  # NOBITS occupies no file bytes.
                v.check(s[4], s[5])
            if s[1] == 7:
                notes.add((s[4], s[5]))
            sections.append(s)
    if phnum:
        if phsize != struct.calcsize(v.endian + phfmt) or not phoff:
            raise Invalid('ELF_PROGRAM_TABLE')
        v.check(phoff, phsize * phnum)
        for i in range(phnum):
            p = v.fields(phfmt, phoff + i * phsize)
            offset, length = (p[1], p[4]) if bits == 32 else (p[2], p[5])
            v.check(offset, length)
            if p[0] == 4:
                notes.add((offset, length))
    build = []
    previous_end = -1
    total_notes = 0
    for offset, length in sorted(notes):
        if offset < previous_end:
            raise Invalid('ELF_OVERLAPPING_NOTE_RANGES')
        end = offset + length
        previous_end = end
        n = 0
        while offset < end:
            total_notes += 1
            if total_notes > 8192 or n >= 4096 or end - offset < 12:
                raise Invalid('ELF_NOTE_LIMIT_OR_RANGE')
            namesz, descsz, kind = v.fields('III', offset)
            nameoff = offset + 12
            descoff = nameoff + ((namesz + 3) & ~3)
            after = descoff + ((descsz + 3) & ~3)
            if after > end:
                raise Invalid('ELF_NOTE_RANGE')
            if kind == 3 and namesz == 4 and v.take(nameoff, 4) == b'GNU\0':
                if not 0 < descsz <= 128:
                    raise Invalid('ELF_BUILD_ID_LIMIT')
                identity = v.take(descoff, descsz).hex()
                if not any(row['value'] == identity for row in build):
                    build.append({'kind': 'GNU_BUILD_ID', 'value': identity,
                                  'meaning': 'linker identity; not a current-file checksum or application version'})
                    if len(build) > 32:
                        raise Invalid('ELF_BUILD_ID_COUNT_LIMIT')
            offset, n = after, n + 1
    names, count = [], 0
    for s in sections:
        if s[1] not in (2, 11):
            continue
        entsize = 16 if bits == 32 else 24
        if s[9] != entsize or s[5] % entsize or s[6] >= len(sections):
            raise Invalid('ELF_SYMBOL_TABLE')
        strings = sections[s[6]]
        if strings[1] != 3:
            raise Invalid('ELF_SYMBOL_STRINGS')
        n = s[5] // entsize
        count += n
        if count > MAX_TABLE:
            raise Invalid('ELF_SYMBOL_LIMIT')
        for i in range(min(n, MAX_NAMES - len(names))):
            noff = v.number('I', s[4] + i * entsize)
            if noff >= strings[5]:
                raise Invalid('ELF_SYMBOL_NAME_RANGE')
            name = v.name(strings[4] + noff, strings[4] + strings[5])
            if name:
                names.append(name)
    return {'architecture': [_arch(ELF_ARCH, machine, bits)], 'build_identity': build,
            'versions': [], 'symbols': _symbols('ELF SYMTAB / DYNSYM', names, count),
            'header': {'byte_order': 'little' if data[5] == 1 else 'big'}, 'warnings': []}


def _macho(data, *, fat_allowed=True):
    magic = data[:4]
    thin = {b'\xce\xfa\xed\xfe': ('<', 32), b'\xcf\xfa\xed\xfe': ('<', 64),
            b'\xfe\xed\xfa\xce': ('>', 32), b'\xfe\xed\xfa\xcf': ('>', 64)}
    fat = {b'\xca\xfe\xba\xbe': ('>', 32), b'\xbe\xba\xfe\xca': ('<', 32),
           b'\xca\xfe\xba\xbf': ('>', 64), b'\xbf\xba\xfe\xca': ('<', 64)}
    if magic in fat and fat_allowed:
        endian, bits = fat[magic]
        v = View(data, endian)
        count = v.number('I', 4)
        size = 20 if bits == 32 else 32
        if not 0 < count <= 32:
            raise Invalid('MACH_FAT_COUNT')
        v.check(8, count * size)
        slices, intervals = [], []
        for i in range(count):
            values = v.fields('5I' if bits == 32 else 'IIQQII', 8 + i * size)
            cpu, subtype, offset, length, align = values[:5]
            if align > 31 or offset % (1 << align) or offset < 8 + count * size:
                raise Invalid('MACH_FAT_ALIGNMENT')
            if any(offset < stop and offset + length > start for start, stop in intervals):
                raise Invalid('MACH_FAT_OVERLAP')
            intervals.append((offset, offset + length))
            child = _macho(v.take(offset, length), fat_allowed=False)
            if child['architecture'][0]['machine'] != cpu or child['header']['cpu_subtype'] != subtype:
                raise Invalid('MACH_FAT_ARCH_MISMATCH')
            slices.append(child)
        result = {'architecture': [], 'build_identity': [], 'versions': [], 'warnings': [],
                  'symbols': {'state': 'PER_SLICE', 'slices': []}, 'header': {'slices': count}}
        for i, child in enumerate(slices):
            result['architecture'] += [dict(row, slice=i) for row in child['architecture']]
            for field in ('build_identity', 'versions'):
                result[field] += [dict(row, slice=i) for row in child[field]]
            result['symbols']['slices'].append(dict(child['symbols'], slice=i))
        return result
    if magic not in thin:
        raise Invalid('MACH_MAGIC')
    endian, bits = thin[magic]
    v = View(data, endian)
    h = v.fields('6I' if bits == 32 else '7I', 4)
    cpu, subtype, filetype, count, length, flags = h[:6]
    header = 28 if bits == 32 else 32
    if count > 4096:
        raise Invalid('MACH_COMMAND_LIMIT')
    v.check(header, length)
    offset, build, versions, symbols = header, [], [], _symbols('Mach-O LC_SYMTAB', [], 0)
    singletons = set()
    for i in range(count):
        kind, size = v.fields('II', offset)
        if size < 8 or size % (8 if bits == 64 else 4) or offset + size > header + length:
            raise Invalid('MACH_COMMAND_RANGE')
        if kind in (0x1b, 0x2a, 0x32, 2):
            if kind in singletons:
                raise Invalid('MACH_DUPLICATE_SINGLETON_COMMAND')
            singletons.add(kind)
        if kind == 0x1b:
            if size != 24:
                raise Invalid('MACH_UUID_SIZE')
            build.append({'kind': 'MACH_UUID', 'value': str(uuid.UUID(bytes=v.take(offset + 8, 16))),
                          'meaning': 'linker UUID; not an application version'})
        elif kind == 0x2a:
            if size != 16:
                raise Invalid('MACH_SOURCE_VERSION_SIZE')
            value = v.number('Q', offset + 8)
            versions.append({'kind': 'SOURCE_VERSION', 'value': '.'.join(map(str, (value >> 40,
                (value >> 30) & 1023, (value >> 20) & 1023, (value >> 10) & 1023, value & 1023))),
                'meaning': 'embedded source-version claim'})
        elif kind == 0x32:
            if size < 24:
                raise Invalid('MACH_BUILD_VERSION_SIZE')
            platform, minimum, sdk, ntools = v.fields('4I', offset + 8)
            if ntools > 1024 or 24 + ntools * 8 > size:
                raise Invalid('MACH_BUILD_TOOLS_RANGE')
            for label, value in [('MINIMUM_OS', minimum), ('SDK_VERSION', sdk)]:
                versions.append({'kind': label, 'value': '.'.join(map(str, (value >> 16, (value >> 8) & 255, value & 255))),
                                 'platform': platform, 'meaning': 'platform metadata; not an application version'})
        elif kind == 2:
            if size != 24:
                raise Invalid('MACH_SYMBOL_COMMAND_SIZE')
            symoff, nsyms, stroff, strsize = v.fields('4I', offset + 8)
            if nsyms > MAX_TABLE:
                raise Invalid('MACH_SYMBOL_LIMIT')
            nsize = 12 if bits == 32 else 16
            v.check(symoff, nsyms * nsize)
            v.check(stroff, strsize)
            names = []
            for n in range(min(nsyms, MAX_NAMES)):
                index = v.number('I', symoff + n * nsize)
                if index >= strsize:
                    raise Invalid('MACH_SYMBOL_NAME_RANGE')
                names.append(v.name(stroff + index, stroff + strsize))
            symbols = _symbols('Mach-O LC_SYMTAB', names, nsyms)
        offset += size
    if offset != header + length:
        raise Invalid('MACH_COMMAND_COUNT_MISMATCH')
    return {'architecture': [_arch(MACH_ARCH, cpu, bits)], 'build_identity': build,
            'versions': versions, 'symbols': symbols, 'warnings': [],
            'header': {'cpu_subtype': subtype, 'file_type': filetype, 'flags': flags}}


def inspect_bytes(data, kind, filename):
    result = {'schema': 'gg.research-binary.v1', 'state': 'UNKNOWN', 'format': kind,
              'architecture': [], 'build_identity': [], 'versions': [],
              'symbols': {'state': 'UNKNOWN'}, 'warnings': [], 'unknowns': []}
    parser = _pe if kind == 'PE' else _elf if kind == 'ELF' else _macho if kind.startswith('MACH-O') else None
    if parser:
        try:
            result.update(parser(data))
            result['state'] = 'HEADER_OBSERVED'
        except (Invalid, struct.error, OverflowError) as exc:
            result['state'] = 'INVALID_OR_UNSUPPORTED_STRUCTURE'
            result['warnings'].append(str(exc))
    elif kind == 'WASM':
        result.update(state='HEADER_OBSERVED' if data[:8] == b'\0asm\1\0\0\0' else 'INVALID_OR_UNSUPPORTED_STRUCTURE',
                      architecture=[{'state': 'UNKNOWN', 'name': 'WebAssembly virtual ISA', 'bits': None,
                                     'machine': None, 'consistency': 'UNKNOWN'}])
        result['warnings'].append('WASM version 1 is the file format version, not a release or memory-address width.')
    suffix = Path(filename).suffix.lower()
    expected = {'.exe': {'PE', 'DOS / MZ'}, '.dll': {'PE'}, '.so': {'ELF'}, '.dylib': {'MACH-O'},
                '.wasm': {'WASM'}, '.class': {'JAVA CLASS CANDIDATE'}}.get(suffix)
    actual = 'MACH-O' if kind.startswith('MACH-O') else kind
    result['filename_check'] = {'state': 'UNVERIFIED' if expected and actual == 'UNKNOWN' else
                                'MISMATCH' if expected and actual not in expected else
                                'CONSISTENT' if expected else 'UNSPECIFIED', 'extension': suffix}
    if result['filename_check']['state'] == 'MISMATCH':
        result['warnings'].append('Filename extension disagrees with observed file signature.')
    for field in ('architecture', 'build_identity', 'versions'):
        if not result[field]:
            result['unknowns'].append(field + ': not recovered from supported structures')
    if result['symbols']['state'] in {'UNKNOWN', 'NOT_PRESENT'}:
        result['unknowns'].append('symbols: absent or not recovered; no debug information was invented')
    result['unknowns'].append('Runtime behavior, trust/signature validity and source commit are not established by headers.')
    if len(json.dumps(result, ensure_ascii=False).encode('utf-8')) > 1024 * 1024:
        raise Invalid('BINARY_METADATA_SIZE_LIMIT')
    return result


def package_membership(path, digest, read, catalog=''):
    """Associate this exact path+digest with one bounded catalog, never its other files."""
    path = Path(path)
    if catalog:
        selected = str(catalog)
    else:
        # Bounded deterministic nearest-ancestor convention; no filesystem-wide search.
        selected = next((str(parent / 'FILE-CATALOG.json') for parent in list(path.parents)[:12]
                         if (parent / 'FILE-CATALOG.json').is_file()), '')
    if not selected:
        return {'state': 'UNASSIGNED', 'reason': 'No explicit or nearest-ancestor FILE-CATALOG.json.'}
    try:
        manifest, raw = read(selected, MAX_CATALOG)
        parsed = json.loads(raw)
        if parsed.get('schema') != 'gg.ai-desktop.file-catalog.v1' or parsed.get('source_root') != '.':
            raise ValueError('UNSUPPORTED_BUILD_CATALOG')
        entries = parsed.get('files')
        if not isinstance(entries, list) or len(entries) > 50000:
            raise ValueError('BUILD_CATALOG_ENTRY_LIMIT')
        relative = path.relative_to(manifest.parent).as_posix()
        matches = [row for row in entries if isinstance(row, dict) and row.get('path') == relative]
        if len(matches) != 1 or matches[0].get('kind') != 'file':
            raise ValueError('BUILD_MEMBER_MISSING_OR_AMBIGUOUS')
        expected = matches[0].get('sha256')
        if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
            raise ValueError('BUILD_MEMBER_DIGEST_INVALID')
        return {'state': 'MATCHED' if expected == digest else 'MISMATCH',
                'catalog_path': str(manifest), 'catalog_sha256': hashlib.sha256(raw).hexdigest(),
                'relative_path': relative, 'application': str(parsed.get('application', ''))[:120],
                'scope': 'Only this exact artifact path and content matched a local catalog entry; package origin is unverified.'}
    except (OSError, ValueError, TypeError, AttributeError, RecursionError) as exc:
        return {'state': 'UNVERIFIED', 'reason': str(exc) if isinstance(exc, ValueError) else type(exc).__name__}


def facts(report):
    rows = ['Structure: ' + report['state'], 'Filename: ' + report['filename_check']['state']]
    for row in report['architecture']:
        rows.append('Architecture: ' + row['name'] + (' / ' + str(row['bits']) + '-bit' if row['bits'] is not None else '')
                    + ' / ' + row['consistency'])
    rows += [row['kind'] + ': ' + row['value'] + ' (' + row['meaning'] + ')'
             for row in report['versions']]
    rows += ['Build identity: ' + row['kind'] + ' present (' + row['meaning'] + ')'
             for row in report['build_identity']]
    symbols = report['symbols']
    rows.append('Symbols: ' + symbols['state'] +
                (' / ' + str(symbols['declared_entries']) + ' declared entries' if 'declared_entries' in symbols else ''))
    for item in symbols.get('slices', [symbols]):
        names = item.get('names', [])
        prefix = 'Slice ' + str(item['slice']) + ': ' if 'slice' in item else ''
        if names:
            rows.append(prefix + 'Symbol names (first ' + str(min(8, len(names))) +
                        ' of at most ' + str(item.get('sample_limit', MAX_NAMES)) +
                        ' retained): ' + ', '.join(names[:8]))
    rows.append('Build package: ' + report['package']['state'] + ' / ' + report['package'].get('relative_path', report['package'].get('reason', '')))
    rows += report['warnings'] + report['unknowns']
    return rows
