"""Lossless offline filesystem boundaries; no native node or existing data.

The fake native reviewer is an explicit seam: binary file bytes are real and
all gzip/hash/rename/quarantine operations are real. It does not assert those
fixture bytes are SDK-valid WAL frames; native framing/floor proofs belong to
the native reviewer tests. Every fixture is owned and removed after the case.
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import zlib

from backend import gg_consensus_wal_archive as archive
from backend.test_artifact_budget import ArtifactBudget


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def native_plan_digest(plan):
    """Fixture implementation of the published native Go JSON/hash contract."""
    unsigned = {name:value for name, value in plan.items() if name != 'plan_sha256'}
    raw = json.dumps(unsigned, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    for character, escaped in ((b'&', b'\\u0026'), (b'<', b'\\u003c'), (b'>', b'\\u003e'),
                               ('\u2028'.encode(), b'\\u2028'), ('\u2029'.encode(), b'\\u2029')):
        raw = raw.replace(character, escaped)
    return sha(b'GG-CONSENSUS-WAL-REVIEW-v1\0' + raw)


class FakeNativeReview:
    """Re-review only the current real contiguous suffix, never the archive."""
    def __init__(self, root):
        self.root = root
        self.calls = 0

    def __call__(self):
        self.calls += 1
        wal = self.root / 'data' / 'cs.wal'
        closed = sorted((path for path in wal.iterdir() if path.name.startswith('wal.')),
                        key=lambda path:int(path.name[4:]))
        indices = [int(path.name[4:]) for path in closed]
        if indices and indices != list(range(indices[0], indices[-1] + 1)):
            raise AssertionError('Fixture reviewer saw a noncontiguous suffix')
        head_index = indices[-1] + 1 if indices else 0
        paths = [(path, index) for path, index in zip(closed, indices)] + [(wal / 'wal', head_index)]
        # wal.002 contains the replay floor; wal.003 is the highest closed.
        keep = min(2, indices[-1]) if indices else head_index
        rows = []
        retained = bytearray()
        for path, index in paths:
            raw = path.read_bytes()
            eligible = path.name != 'wal' and index < keep
            rows.append(dict(name=path.name, index=index, bytes=len(raw), sha256=sha(raw), archive_eligible=eligible))
            if not eligible:
                retained.extend(raw)
        floor = next(row for row in rows if row['index'] == 2)
        first = next(row for row in rows if row['index'] == keep)
        plan = dict(schema='gg.consensus.wal-review.v1', readonly=True, root=str(self.root),
            genesis_hash=sha(b'fixture-genesis'), chain_id='offline-WAL-fixture',
            safe_to_archive=any(row['archive_eligible'] for row in rows),
            archive_eligible_bytes=sum(row['bytes'] for row in rows if row['archive_eligible']),
            replay_floor_height=17, sdk_block_id=sha(b'fixture-SDK-block'), state_root=sha(b'fixture-state'),
            root_marker_sha256=sha(b'fixture-root-marker'), application_head_sha256=sha(b'fixture-app-head'),
            orderedsegments=rows,
            retained_raw=dict(first_name=first['name'], first_index=first['index'], floor_name=floor['name'],
                floor_index=floor['index'], floor_offset=7, bytes=len(retained), sha256=sha(retained)),
            state_certificate=False, full_original_replay_performed=False, snapshot_trust_used=False,
            requires_exclusive_profile_lease=True)
        plan['plan_sha256'] = native_plan_digest(plan)
        return plan


class SimulatedPowerCut(BaseException):
    pass


class ConsensusWALArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='gg-wal-archive-')
        self.addCleanup(self.temporary.cleanup)
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)

    def fixture(self, name='profile', *, first=None):
        root = self.budget.path / name / 'native'
        wal = root / 'data' / 'cs.wal'
        wal.mkdir(parents=True)
        payloads = {
            'wal.000': first if first is not None else b'\x00GG-WAL-A\xff' + bytes(range(256)) * 256,
            'wal.001': b'\x00GG-WAL-B\x80' + bytes(reversed(range(256))) * 128,
            'wal.002': b'\x00\xfeFLOOR\x81\x00' + bytes(range(256)) * 3,
            'wal.003': b'\x00HIGHEST-CLOSED\xff' + bytes(range(64)),
            'wal': b'\x00\x01CURRENT-RAW-HEAD\xff\x80',
        }
        for filename, raw in payloads.items():
            (wal / filename).write_bytes(raw)
        reviewer = FakeNativeReview(root)
        review = reviewer()
        self.budget.check_budget()
        return root, payloads, reviewer, review

    def invoke(self, review, reviewer, *, recover=False):
        operation = archive.recover_same if recover else archive.apply
        return operation(review, revalidate=reviewer, cancelled=lambda:False, check_budget=self.budget.check_budget)

    def paths(self, root, review):
        outer = root.parent / 'wal-archive'
        return (outer, outer / 'transactions' / (review['plan_sha256'] + '.json'),
                outer / 'quarantine' / review['plan_sha256'])

    def kept(self, root):
        wal = root / 'data' / 'cs.wal'
        return {name:(wal / name).read_bytes() for name in ('wal.002', 'wal.003', 'wal')}

    def test_apply_archives_binary_prefix_losslessly_and_keeps_floor_highest_head_exact(self):
        root, payloads, reviewer, review = self.fixture()
        original_kept = self.kept(root)
        original_ids = {name:(root / 'data' / 'cs.wal' / name).stat().st_ino for name in original_kept}
        result = self.invoke(review, reviewer)
        self.assertEqual(result['state'], 'COMPLETE')
        self.assertEqual(result['archived_files'], 2)
        self.assertEqual(result['archived_raw_bytes'], len(payloads['wal.000']) + len(payloads['wal.001']))
        self.assertEqual(result['remaining_files'], 0)
        self.assertEqual(self.kept(root), original_kept)
        self.assertEqual({name:(root / 'data' / 'cs.wal' / name).stat().st_ino for name in original_kept}, original_ids)
        outer, manifest, quarantine = self.paths(root, review)
        self.assertFalse(outer.is_relative_to(root))
        for name in ('wal.000', 'wal.001'):
            self.assertFalse((root / 'data' / 'cs.wal' / name).exists())
            obj = outer / 'objects' / (sha(payloads[name]) + '.gz')
            self.assertEqual(gzip.decompress(obj.read_bytes()), payloads[name])
            self.assertLess(obj.stat().st_size, len(payloads[name]))
        self.assertEqual(list(quarantine.iterdir()), [])
        self.assertEqual(json.loads(manifest.read_bytes())['state'], 'COMPLETE')
        self.assertEqual(archive.summarize_progress(review)['state'], 'RECORDED_COMPLETE')
        self.assertTrue(archive.transaction_exists(review))
        self.assertEqual(archive.validate_review(review), review)

    def test_power_cut_after_real_second_rename_recovers_without_restore_or_recompression(self):
        root, payloads, reviewer, review = self.fixture()
        kept = self.kept(root)
        real_rename = archive._rename
        renamed = []
        def cut_after_raw_rename(source, destination, *, replace=False):
            real_rename(source, destination, replace=replace)
            if Path(source).parent == root / 'data' / 'cs.wal':
                renamed.append(Path(source).name)
                if len(renamed) == 2:
                    raise SimulatedPowerCut()
        with patch.object(archive, '_rename', side_effect=cut_after_raw_rename):
            with self.assertRaises(SimulatedPowerCut):
                self.invoke(review, reviewer)
        self.assertEqual(renamed, ['wal.000', 'wal.001'])
        outer, manifest, quarantine = self.paths(root, review)
        journal = json.loads(manifest.read_bytes())
        self.assertEqual([row['state'] for row in journal['entries']], ['DONE', 'MOVE_PENDING'])
        self.assertEqual((quarantine / 'wal.001').read_bytes(), payloads['wal.001'])
        objects = {path.name:(path.read_bytes(), path.stat().st_ino) for path in (outer / 'objects').iterdir()}
        with patch.object(archive, '_compress', side_effect=AssertionError('Existing objects must not be recompressed')) as compress:
            result = self.invoke(review, reviewer, recover=True)
            self.assertEqual(result['state'], 'COMPLETE')
            # apply also discovers and verifies an already completed same-plan journal.
            self.assertEqual(self.invoke(review, reviewer)['state'], 'COMPLETE')
            compress.assert_not_called()
        self.assertEqual({path.name:(path.read_bytes(), path.stat().st_ino) for path in (outer / 'objects').iterdir()}, objects)
        self.assertEqual(self.kept(root), kept)
        self.assertFalse((root / 'data' / 'cs.wal' / 'wal.000').exists())
        self.assertFalse((root / 'data' / 'cs.wal' / 'wal.001').exists())
        self.assertEqual(list(quarantine.iterdir()), [])

    def test_recovery_rejects_changed_immutable_or_retained_bytes_without_further_writes(self):
        for target in ('immutable-object', 'retained-raw'):
            with self.subTest(target=target):
                root, payloads, reviewer, review = self.fixture(target)
                self.assertEqual(self.invoke(review, reviewer)['state'], 'COMPLETE')
                outer, manifest, quarantine = self.paths(root, review)
                file = (outer / 'objects' / (sha(payloads['wal.000']) + '.gz') if target == 'immutable-object'
                        else root / 'data' / 'cs.wal' / 'wal.002')
                changed = bytearray(file.read_bytes())
                changed[0] ^= 0x7f
                file.write_bytes(changed)
                journal_before = manifest.read_bytes()
                kept_before = self.kept(root)
                with self.assertRaises((ValueError, zlib.error)):
                    self.invoke(review, reviewer, recover=True)
                self.assertEqual(file.read_bytes(), bytes(changed))
                self.assertEqual(manifest.read_bytes(), journal_before)
                self.assertEqual(self.kept(root), kept_before)
                self.assertEqual(list(quarantine.iterdir()), [])

    def test_no_benefit_stops_prefix_and_retry_reuses_verified_object(self):
        root, payloads, reviewer, review = self.fixture(first=bytes(range(32)))
        result = self.invoke(review, reviewer)
        self.assertEqual(result['state'], 'NO_BENEFIT')
        self.assertEqual(result['archived_files'], 0)
        self.assertEqual(result['remaining_files'], 2)
        outer, manifest, quarantine = self.paths(root, review)
        objects = {path.name:path.read_bytes() for path in (outer / 'objects').iterdir()}
        self.assertEqual(len(objects), 1)
        self.assertGreaterEqual(len(next(iter(objects.values()))), len(payloads['wal.000']))
        with patch.object(archive, '_compress', side_effect=AssertionError('NO_BENEFIT retry must reuse its object')) as compress:
            repeated = self.invoke(review, reviewer)
            compress.assert_not_called()
        self.assertEqual(repeated['state'], 'NO_BENEFIT')
        self.assertEqual({path.name:path.read_bytes() for path in (outer / 'objects').iterdir()}, objects)
        self.assertEqual({path.name:path.read_bytes() for path in (root / 'data' / 'cs.wal').iterdir()}, payloads)
        self.assertEqual(list(quarantine.iterdir()), [])
        self.assertEqual(json.loads(manifest.read_bytes())['state'], 'RUNNING')
        self.assertEqual(archive.summarize_progress(review)['state'], 'RECOVERY_PENDING')

    def test_changed_native_plan_cannot_retire_original_files(self):
        root, payloads, reviewer, review = self.fixture()
        changed = copy.deepcopy(review)
        changed['application_head_sha256'] = sha(b'different-application-head')
        changed['plan_sha256'] = native_plan_digest(changed)
        fresh = Mock(return_value=changed)
        with self.assertRaisesRegex(ValueError, 'PLAN_CHANGED'):
            self.invoke(review, fresh)
        fresh.assert_called_once_with()
        self.assertEqual({path.name:path.read_bytes() for path in (root / 'data' / 'cs.wal').iterdir()}, payloads)
        self.assertFalse((root.parent / 'wal-archive').exists())

    def test_candidate_hardlink_is_rejected_before_native_callback_when_supported(self):
        root, payloads, reviewer, review = self.fixture()
        source = root / 'data' / 'cs.wal' / 'wal.000'
        link = self.budget.path / 'intentional-owned-hardlink'
        try:
            os.link(source, link)
        except (OSError, NotImplementedError):
            self.skipTest('Hardlink creation is unavailable for this owned filesystem')
        fresh = Mock(side_effect=AssertionError('Hardlink must fail before native revalidation'))
        try:
            # The budget was checked before this deliberate invalid fixture.
            # Its ordinary hardlink guard would mask the module's own guard;
            # restore single-link ownership in finally before the next check.
            with self.assertRaisesRegex(ValueError, 'REGULAR_FILE'):
                archive.apply(review, revalidate=fresh, cancelled=lambda:False, check_budget=lambda:None)
            fresh.assert_not_called()
            self.assertEqual(source.read_bytes(), payloads['wal.000'])
            self.assertFalse((root.parent / 'wal-archive').exists())
        finally:
            link.unlink()
        self.budget.check_budget()


if __name__ == '__main__':
    unittest.main()
