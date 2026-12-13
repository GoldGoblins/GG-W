"""Independent formats, corrupt structures and exact build membership; no target execution."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend import research_binary as binary, research_lab as lab


def pe():
    value = bytearray(0xa00)
    value[:2] = b'MZ'
    struct.pack_into('<I', value, 60, 0x80)
    value[0x80:0x84] = b'PE\0\0'
    struct.pack_into('<HHIIIHH', value, 0x84, 0x8664, 1, 123, 0, 0, 240, 0x2022)
    opt = 0x98
    struct.pack_into('<H', value, opt, 0x20b)
    struct.pack_into('<I', value, opt + 60, 0x200)
    struct.pack_into('<I', value, opt + 108, 16)
    # Export/debug/resource directories in the single raw-backed section.
    struct.pack_into('<II', value, opt + 112, 0x1400, 40)
    struct.pack_into('<II', value, opt + 112 + 6 * 8, 0x1080, 28)
    struct.pack_into('<II', value, opt + 112 + 2 * 8, 0x1200, 0x200)
    section = opt + 240
    value[section:section + 8] = b'.rdata\0\0'
    struct.pack_into('<IIII', value, section + 8, 0x800, 0x1000, 0x800, 0x200)
    cv = b'RSDS' + bytes(range(16)) + struct.pack('<I', 2) + b'unit.pdb\0'
    struct.pack_into('<IIII', value, 0x280 + 12, 2, len(cv), 0x1100, 0x300)
    value[0x300:0x300 + len(cv)] = cv
    struct.pack_into('<HH', value, 0x400 + 12, 0, 1)
    struct.pack_into('<II', value, 0x410, 16, 0x80000020)
    struct.pack_into('<HH', value, 0x420 + 12, 0, 1)
    struct.pack_into('<II', value, 0x430, 1, 0x80000040)
    struct.pack_into('<HH', value, 0x440 + 12, 0, 1)
    struct.pack_into('<II', value, 0x450, 0x409, 0x60)
    key = 'VS_VERSION_INFO\0'.encode('utf-16-le')
    struct.pack_into('<HHH', value, 0x500, 92, 52, 0)
    value[0x506:0x506 + len(key)] = key
    struct.pack_into('<13I', value, 0x528, 0xfeef04bd, 0x10000, 0x10002, 0x30004,
                     0x50006, 0x70008, 0, 0, 0, 0, 0, 0, 0)
    struct.pack_into('<II', value, 0x460, 0x1300, 92)
    struct.pack_into('<IIIII', value, 0x600 + 20, 1, 1, 0x1440, 0x1444, 0x1448)
    struct.pack_into('<IIH', value, 0x640, 0x1600, 0x1450, 0)
    value[0x650:0x656] = b'entry\0'
    return bytes(value)


def elf(endian='<', bits=64):
    value = bytearray(0x600)
    value[:16] = b'\x7fELF' + bytes([2 if bits == 64 else 1, 1 if endian == '<' else 2, 1]) + b'\0' * 9
    fmt = 'HHIQQQIHHHHHH' if bits == 64 else 'HHIIIIIHHHHHH'
    ssize, psize, hsize, symsize = (64, 56, 64, 24) if bits == 64 else (40, 32, 52, 16)
    struct.pack_into(endian + fmt, value, 16, 3, 62 if bits == 64 else 3, 1,
                     0, 0, 0x200, 0, hsize, psize, 0, ssize, 4, 0)
    struct.pack_into(endian + 'III', value, 0x80, 4, 20, 3)
    value[0x8c:0x90] = b'GNU\0'
    value[0x90:0xa4] = bytes(range(20))
    value[0x100:0x107] = b'\0entry\0'
    struct.pack_into(endian + 'I', value, 0x120 + symsize, 1)
    sfmt = 'IIQQQQIIQQ' if bits == 64 else '10I'
    for i, row in enumerate([(0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
                              (0, 7, 0, 0, 0x80, 36, 0, 0, 4, 0),
                              (0, 3, 0, 0, 0x100, 7, 0, 0, 1, 0),
                              (0, 2, 0, 0, 0x120, symsize * 2, 2, 0, 8, symsize)]):
        struct.pack_into(endian + sfmt, value, 0x200 + i * ssize, *row)
    return bytes(value)


def macho(cpu=0x1000007, endian='<'):
    value = bytearray(0xc0)
    struct.pack_into(endian + '8I', value, 0, 0xfeedfacf, cpu, 3, 2, 4, 88, 0, 0)
    struct.pack_into(endian + 'II', value, 32, 0x1b, 24)
    value[40:56] = bytes(range(16))
    struct.pack_into(endian + 'IIQ', value, 56, 0x2a, 16, (1 << 40) | (2 << 30) | 3)
    struct.pack_into(endian + '6I', value, 72, 0x32, 24, 1, 0x0d0102, 0x0e0000, 0)
    struct.pack_into(endian + '6I', value, 96, 2, 24, 0xa0, 1, 0xb0, 8)
    struct.pack_into(endian + 'I', value, 0xa0, 1)
    value[0xb0:0xb8] = b'\0_entry\0'
    return bytes(value)


def fat():
    a, b = macho(), macho(0x100000c)
    value = bytearray(0x100 + len(b))
    struct.pack_into('>II', value, 0, 0xcafebabe, 2)
    struct.pack_into('>5I', value, 8, 0x1000007, 3, 0x40, len(a), 4)
    struct.pack_into('>5I', value, 28, 0x100000c, 3, 0x100, len(b), 4)
    value[0x40:0x40 + len(a)] = a
    value[0x100:] = b
    return bytes(value)


class ResearchBinaryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='gg-binary-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        with lab._LOCK:
            lab._REPORTS.clear()

    def inspect(self, value, name='fixture.bin'):
        path = self.root / name
        path.write_bytes(value)
        result = lab.inspect_file(str(path))
        self.assertEqual(result['status'], 'INSPECTED', result)
        self.assertEqual(result['artifact_sha256'], hashlib.sha256(value).hexdigest())
        self.assertEqual(result['binary']['source_snapshot']['sha256'], result['artifact_sha256'])
        self.assertEqual(path.read_bytes(), value)
        return result

    def test_pe_actual_tables_version_and_build_identity(self):
        result = self.inspect(pe(), 'unit.dll')['binary']
        self.assertEqual(result['state'], 'HEADER_OBSERVED')
        self.assertEqual(result['architecture'][0]['name'], 'x86-64')
        self.assertEqual(result['architecture'][0]['bits'], 64)
        self.assertEqual(result['versions'][0]['value'], '1.2.3.4')
        self.assertEqual(result['versions'][1]['value'], '5.6.7.8')
        self.assertEqual(result['build_identity'][0]['age'], 2)
        self.assertEqual(result['symbols']['names'], ['entry'])
        self.assertTrue(any('not a verified build date' in x for x in result['warnings']))

    def test_pe32_uses_its_own_optional_header_layout(self):
        value = bytearray(pe())
        opt = 0x98
        value[opt + 96:opt + 224] = value[opt + 112:opt + 240]
        value[opt + 224:opt + 240] = b'\0' * 16
        struct.pack_into('<H', value, opt, 0x10b)
        struct.pack_into('<H', value, 0x84, 0x14c)
        struct.pack_into('<I', value, opt + 92, 16)
        result = self.inspect(value)['binary']
        self.assertEqual(result['state'], 'HEADER_OBSERVED')
        self.assertEqual(result['architecture'][0]['bits'], 32)
        self.assertEqual(result['versions'][0]['value'], '1.2.3.4')

    def test_coff_zero_pointer_cannot_turn_dos_header_into_symbol(self):
        value = bytearray(pe())
        struct.pack_into('<II', value, 0x8c, 0, 1)
        report = self.inspect(value)['binary']
        self.assertEqual(report['state'], 'INVALID_OR_UNSUPPORTED_STRUCTURE')
        self.assertIn('PE_COFF_TABLE_POINTER', report['warnings'])

    def test_wrong_extension_is_visible_not_silently_trusted(self):
        report = self.inspect(elf(), 'fake.dll')
        self.assertEqual(report['format'], 'ELF')
        self.assertEqual(report['binary']['filename_check']['state'], 'MISMATCH')
        self.assertIn('Filename: MISMATCH', report['facts'])

    def test_unknown_machine_and_conflicting_bitness_are_explicit(self):
        value = bytearray(pe())
        for machine, state in [(0xffff, 'UNKNOWN'), (0x14c, 'OBSERVED')]:
            struct.pack_into('<H', value, 0x84, machine)
            arch = self.inspect(value)['binary']['architecture'][0]
            self.assertEqual(arch['state'], state)
            self.assertEqual(arch['consistency'], 'UNKNOWN' if machine == 0xffff else 'CONFLICT')

    def test_pe_truncated_tables_and_resource_cycles_reject_observations(self):
        mutations = [(0x98 + 108, 'I', 100), (0x98 + 240 + 20, 'I', 0x9fffffff),
                     (0x430 + 4, 'I', 0x80000020), (0x648, 'H', 2),
                     (0x460 + 4, 'I', 0xffffffff), (0x528, 'I', 0)]
        for offset, fmt, number in mutations:
            with self.subTest(offset=offset):
                value = bytearray(pe())
                struct.pack_into('<' + fmt, value, offset, number)
                report = self.inspect(value)['binary']
                self.assertEqual(report['state'], 'INVALID_OR_UNSUPPORTED_STRUCTURE')
                self.assertEqual(report['versions'], [])

    def test_pe_no_version_is_unknown_not_inferred_from_strings(self):
        value = bytearray(pe())
        struct.pack_into('<II', value, 0x98 + 112 + 16, 0, 0)
        value[0x800:0x80f] = b'Version 99.88.7\0'
        result = self.inspect(value)['binary']
        self.assertEqual(result['state'], 'HEADER_OBSERVED')
        self.assertEqual(result['versions'], [])
        self.assertTrue(any(x.startswith('versions:') for x in result['unknowns']))

    def test_pe_virtual_unbacked_and_overlapping_sections_are_not_read(self):
        value = bytearray(pe())
        struct.pack_into('<II', value, 0x98 + 112 + 48, 0x1900, 28)
        self.assertEqual(self.inspect(value)['binary']['state'], 'INVALID_OR_UNSUPPORTED_STRUCTURE')
        value = bytearray(pe())
        struct.pack_into('<H', value, 0x86, 2)
        section = 0x98 + 240
        value[section + 40:section + 80] = value[section:section + 40]
        self.assertIn('PE_AMBIGUOUS_OR_UNMAPPED_RVA', self.inspect(value)['binary']['warnings'])

    def test_elf_endian_and_bitness_have_independent_symbols_and_build_id(self):
        for endian in ('<', '>'):
            for bits in (32, 64):
                with self.subTest(endian=endian, bits=bits):
                    result = self.inspect(elf(endian, bits))['binary']
                    self.assertEqual(result['state'], 'HEADER_OBSERVED')
                    self.assertEqual(result['architecture'][0]['bits'], bits)
                    self.assertEqual(result['symbols']['names'], ['entry'])
                    self.assertEqual(result['build_identity'][0]['value'], bytes(range(20)).hex())
                    self.assertEqual(result['versions'], [])

    def test_elf_stripped_program_note_remains_available(self):
        value = bytearray(elf())
        struct.pack_into('<Q', value, 32, 0x180)  # phoff
        struct.pack_into('<Q', value, 40, 0)  # shoff
        struct.pack_into('<H', value, 56, 1)  # phnum
        struct.pack_into('<H', value, 60, 0)  # shnum
        struct.pack_into('<II6Q', value, 0x180, 4, 0, 0x80, 0, 0, 36, 36, 4)
        report = self.inspect(value)['binary']
        self.assertEqual(report['state'], 'HEADER_OBSERVED')
        self.assertEqual(report['build_identity'][0]['kind'], 'GNU_BUILD_ID')
        self.assertEqual(report['symbols']['state'], 'NOT_PRESENT')

    def test_elf_extended_counts_and_invalid_link_are_explicit(self):
        for offset, fmt, number in [(60, 'H', 0), (0x200 + 3 * 64 + 40, 'I', 255),
                                     (0x80 + 4, 'I', 0xffffffff), (52, 'H', 1)]:
            value = bytearray(elf())
            struct.pack_into('<' + fmt, value, offset, number)
            self.assertEqual(self.inspect(value)['binary']['state'], 'INVALID_OR_UNSUPPORTED_STRUCTURE')

    def test_elf_nobits_does_not_require_file_storage(self):
        value = bytearray(elf())
        struct.pack_into('<I', value, 0x200 + 64 + 4, 8)
        struct.pack_into('<Q', value, 0x200 + 64 + 24, 0xffffffffffffffff)
        struct.pack_into('<Q', value, 0x200 + 64 + 32, 0xffffffffffffffff)
        self.assertEqual(self.inspect(value)['binary']['state'], 'HEADER_OBSERVED')

    def test_macho_endian_uuid_source_sdk_versions_are_separate(self):
        for endian in ('<', '>'):
            report = self.inspect(macho(endian=endian))['binary']
            self.assertEqual(report['state'], 'HEADER_OBSERVED')
            self.assertEqual(report['symbols']['names'], ['_entry'])
            self.assertEqual(report['build_identity'][0]['kind'], 'MACH_UUID')
            versions = {row['kind']: row['value'] for row in report['versions']}
            self.assertEqual(versions, {'SOURCE_VERSION': '1.2.0.0.3', 'MINIMUM_OS': '13.1.2', 'SDK_VERSION': '14.0.0'})

    def test_macho32_load_commands_and_nlist(self):
        value = bytearray(macho())
        commands = bytes(value[32:120])
        value[28:116] = commands
        struct.pack_into('<7I', value, 0, 0xfeedface, 7, 3, 2, 4, 88, 0)
        report = self.inspect(value)['binary']
        self.assertEqual(report['state'], 'HEADER_OBSERVED')
        self.assertEqual(report['architecture'][0]['bits'], 32)
        self.assertEqual(report['symbols']['names'], ['_entry'])

    def test_duplicate_singleton_cannot_overwrite_symbols_or_amplify_output(self):
        value = bytearray(macho())
        struct.pack_into('<II', value, 16, 5, 112)
        struct.pack_into('<6I', value, 120, 2, 24, 0, 0, 0, 0)
        report = self.inspect(value)['binary']
        self.assertEqual(report['state'], 'INVALID_OR_UNSUPPORTED_STRUCTURE')
        self.assertIn('MACH_DUPLICATE_SINGLETON_COMMAND', report['warnings'])
        self.assertEqual(report['symbols']['state'], 'UNKNOWN')

    def test_fat_all_slices_stay_distinct(self):
        report = self.inspect(fat())['binary']
        self.assertEqual(report['state'], 'HEADER_OBSERVED')
        self.assertEqual([x['name'] for x in report['architecture']], ['x86-64', 'ARM64'])
        self.assertEqual([x['slice'] for x in report['build_identity']], [0, 1])
        self.assertEqual(report['symbols']['state'], 'PER_SLICE')

    def test_all_universal_magics_reach_structural_parser(self):
        for endian in ('<', '>'):
            for bits in (32, 64):
                with self.subTest(endian=endian, bits=bits):
                    one = macho()
                    value = bytearray(0x80 + len(one))
                    struct.pack_into(endian + 'II', value, 0, 0xcafebabe if bits == 32 else 0xcafebabf, 1)
                    struct.pack_into(endian + ('5I' if bits == 32 else 'IIQQII'), value, 8,
                        *([0x1000007, 3, 0x80, len(one), 4] + ([0] if bits == 64 else [])))
                    value[0x80:] = one
                    report = self.inspect(value)['binary']
                    self.assertEqual(report['state'], 'HEADER_OBSERVED')
                    self.assertEqual(report['architecture'][0]['name'], 'x86-64')

    @unittest.skipUnless(sys.platform == 'win32', 'Installed actual Windows executable')
    def test_actual_installed_interpreter_read_only(self):
        result = lab.inspect_file(sys.executable)
        self.assertEqual(result['status'], 'INSPECTED')
        self.assertEqual(result['format'], 'PE')
        self.assertEqual(result['binary']['state'], 'HEADER_OBSERVED')
        arch = result['binary']['architecture'][0]
        self.assertEqual(arch['bits'], struct.calcsize('P') * 8)
        self.assertEqual(arch['consistency'], 'CONSISTENT')
        version = next(x['value'] for x in result['binary']['versions'] if x['kind'] == 'FILE_VERSION')
        self.assertTrue(version.startswith(str(sys.version_info.major) + '.' + str(sys.version_info.minor) + '.'))

    def test_fat_overlap_arch_mismatch_and_nested_fat_rejected(self):
        for offset, number in [(28, 7), (28 + 8, 0x40), (8 + 8, 0)]:
            value = bytearray(fat())
            struct.pack_into('>I', value, offset, number)
            self.assertEqual(self.inspect(value)['binary']['state'], 'INVALID_OR_UNSUPPORTED_STRUCTURE')

    def test_macho_invalid_load_commands_do_not_publish_partial_uuid(self):
        for offset, number in [(16, 4097), (36, 0), (100, 0xffffffff), (108, MAX := 65537)]:
            value = bytearray(macho())
            struct.pack_into('<I', value, offset, number)
            report = self.inspect(value)['binary']
            self.assertEqual(report['state'], 'INVALID_OR_UNSUPPORTED_STRUCTURE')
            self.assertEqual(report['build_identity'], [])

    def test_macho64_unknown_command_still_requires_eight_byte_alignment(self):
        value = struct.pack('<8I', 0xfeedfacf, 0x1000007, 3, 2, 1, 12, 0, 0) + struct.pack('<3I', 0x1234, 12, 0)
        report = self.inspect(value)['binary']
        self.assertEqual(report['state'], 'INVALID_OR_UNSUPPORTED_STRUCTURE')
        self.assertIn('MACH_COMMAND_RANGE', report['warnings'])

    def test_java_and_unknown_magic_are_not_architectures(self):
        for value, name in [(b'\xca\xfe\xba\xbe\0\0\0\x41\0\1', 'A.class'),
                             (b'not an executable', 'fake.exe')]:
            result = self.inspect(value, name)['binary']
            self.assertEqual(result['architecture'], [])
            self.assertEqual(result['state'], 'UNKNOWN')

    def test_wasm_version_does_not_claim_native_cpu_or_memory_width(self):
        report = self.inspect(b'\0asm\1\0\0\0', 'module.wasm')['binary']
        self.assertEqual(report['state'], 'HEADER_OBSERVED')
        self.assertIsNone(report['architecture'][0]['bits'])
        self.assertEqual(report['versions'], [])

    def catalog(self, path, digest=None, duplicate=False):
        row = {'path': path.relative_to(self.root).as_posix(), 'kind': 'file',
               'sha256': digest if digest is not None else hashlib.sha256(path.read_bytes()).hexdigest()}
        catalog = self.root / 'FILE-CATALOG.json'
        catalog.write_text(json.dumps({'schema': 'gg.ai-desktop.file-catalog.v1', 'source_root': '.',
            'application': 'Fixture build', 'files': [row, row] if duplicate else [row]}), encoding='utf-8')
        return catalog

    def test_package_exact_path_and_content_not_filename_only(self):
        path = self.root / 'unit.dll'
        path.write_bytes(pe())
        self.catalog(path)
        result = lab.inspect_file(str(path))['binary']['package']
        self.assertEqual(result['state'], 'MATCHED')
        self.assertEqual(result['relative_path'], 'unit.dll')
        self.catalog(path, 'f' * 64)
        self.assertEqual(lab.inspect_file(str(path))['binary']['package']['state'], 'MISMATCH')

    def test_ambiguous_missing_and_invalid_package_never_match(self):
        path = self.root / 'unit.dll'
        path.write_bytes(pe())
        self.catalog(path, duplicate=True)
        self.assertEqual(lab.inspect_file(str(path))['binary']['package']['state'], 'UNVERIFIED')
        catalog = self.catalog(path)
        other = self.root / 'other.dll'
        other.write_bytes(pe())
        self.assertEqual(lab.inspect_file(str(other))['binary']['package']['state'], 'UNVERIFIED')
        catalog.write_text('[]', encoding='utf-8')
        self.assertEqual(lab.inspect_file(str(path))['binary']['package']['state'], 'UNVERIFIED')

    def test_deep_untrusted_catalog_cannot_raise_out_of_file_report(self):
        path = self.root / 'unit.dll'
        path.write_bytes(pe())
        catalog = self.root / 'FILE-CATALOG.json'
        catalog.write_text('{"ignored":' + '[' * 20000 + '0' + ']' * 20000 + '}', encoding='utf-8')
        report = lab.inspect_file(str(path))
        self.assertEqual(report['status'], 'INSPECTED')
        self.assertEqual(report['binary']['package']['state'], 'UNVERIFIED')
        self.assertEqual(report['binary']['package']['reason'], 'RecursionError')

    def test_nearest_package_mismatch_does_not_fall_back_to_parent(self):
        folder = self.root / 'nested'
        folder.mkdir()
        path = folder / 'unit.dll'
        path.write_bytes(pe())
        self.catalog(path)
        (folder / 'FILE-CATALOG.json').write_text(json.dumps({'schema': 'gg.ai-desktop.file-catalog.v1',
            'source_root': '.', 'files': [{'path': 'unit.dll', 'kind': 'file', 'sha256': '0' * 64}]}), encoding='utf-8')
        self.assertEqual(lab.inspect_file(str(path))['binary']['package']['state'], 'MISMATCH')
        self.assertEqual(lab.inspect_file(str(path), str(self.root / 'FILE-CATALOG.json'))['binary']['package']['state'], 'MATCHED')

    def test_source_change_after_snapshot_keeps_original_identity(self):
        path = self.root / 'unit.dll'
        path.write_bytes(pe())
        original = lab._read
        def capture(raw, limit):
            p, data = original(raw, limit)
            if p == path:
                path.write_bytes(b'changed after the captured read')
            return p, data
        with patch.object(lab, '_read', capture):
            result = lab.inspect_file(str(path))
        self.assertEqual(result['artifact_sha256'], hashlib.sha256(pe()).hexdigest())
        self.assertEqual(result['binary']['source_snapshot']['bytes'], len(pe()))
        self.assertNotEqual(path.read_bytes(), pe())

    def test_unknown_fields_reported_in_existing_readable_facts(self):
        report = self.inspect(b'not a binary')
        facts = '\n'.join(report['facts'])
        self.assertIn('Build package: UNASSIGNED', facts)
        self.assertIn('build_identity: not recovered', facts)
        self.assertIn('versions: not recovered', facts)

    def test_bad_header_still_has_snapshot_and_uncertain_fields(self):
        broken = self.inspect(b'\x7fELF' + b'\0' * 24)
        self.assertEqual(broken['binary']['state'], 'INVALID_OR_UNSUPPORTED_STRUCTURE')
        source = self.inspect(b'\xff\xfe\xff', 'not-source.py')
        self.assertEqual(source['format'], 'UNKNOWN')
        self.assertEqual(source['binary']['architecture'], [])
        unknown = self.inspect(b'not a supported signature', 'uncertain.exe')
        self.assertEqual(unknown['binary']['filename_check']['state'], 'UNVERIFIED')

    def test_symbol_sample_is_readable_in_existing_ui_facts(self):
        report = self.inspect(pe())
        self.assertTrue(any('Symbol names' in row and 'entry' in row for row in report['facts']))
        report = self.inspect(fat())
        self.assertTrue(any('Slice 1: Symbol names' in row and '_entry' in row for row in report['facts']))

    def test_symbols_remain_redacted_without_destroying_file_identity(self):
        value = bytearray(pe())
        value[0x650:0x650 + 23] = b'password=private-value\0'
        result = self.inspect(value)
        self.assertNotIn('private-value', json.dumps(result))
        self.assertEqual(result['binary']['source_snapshot']['sha256'], hashlib.sha256(value).hexdigest())


if __name__ == '__main__':
    unittest.main()
