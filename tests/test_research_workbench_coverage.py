"""Coverage, resumable evidence and complete task inventory without providers."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend import research_desk as desk, research_workbench as wb
from backend.test_artifact_budget import ArtifactBudget


class WorkbenchCoverageTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        scratch = self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-coverage-'))
        self.budget = self.stack.enter_context(ArtifactBudget(Path(scratch)))
        self.root = self.budget.path
        self.stack.enter_context(patch.object(desk, 'ROOT', self.root / 'desk'))

    def batch(self, name='Sources', count=1, task='review'):
        result = wb.create_batch(name, ['https://example.org/' + name + '/' + str(i) for i in range(count)], task=task)
        wb.control_batch(result['batch_id'], 'resume')
        return result['batch_id']

    def coverage(self, **changes):
        parts = {part: dict(state='NOT_APPLICABLE', note='Explicitly inspected: absent in this source')
                 for part in wb.CONTENT_PARTS}
        parts['TEXT'] = dict(state='READ', note='Retained root text was reviewed')
        for part, state in changes.items():
            parts[part] = dict(state=state, note='Explicit ' + state.lower() + ' decision for ' + part)
        return parts

    def finish(self, batch, coverage=None, content='Retained original material'):
        claim = wb.claim_source(batch)
        result = wb.complete_source(claim['item_id'], claim['lease'], 'READ', 'Bounded review', content,
                                    coverage=coverage)
        return claim, result

    def passing_check(self, task='review'):
        project = self.root / 'project'
        (project / 'tests').mkdir(parents=True)
        (project / 'tests/__init__.py').write_text('', encoding='utf-8')
        (project / 'source.py').write_text('VALUE = 4\n', encoding='utf-8')
        (project / 'tests/test_fixture.py').write_text(
            'import unittest\nfrom source import VALUE\nclass F(unittest.TestCase):\n'
            ' def test_value(self): self.assertEqual(VALUE, 4)\n', encoding='utf-8')
        self.stack.enter_context(patch.object(wb, 'PROJECT', project))
        requirement = wb.add_requirement(task, 'Actual local check', ['source.py'], 'tests.test_fixture')
        result = wb.run_requirement(requirement['requirement_id'])
        self.assertEqual(result['status'], 'PASS', result)

    def test_unspecified_legacy_read_never_becomes_full_and_can_retry(self):
        batch = self.batch()
        claim, result = self.finish(batch)
        item = wb.snapshot(batch, 'review')['items'][0]
        self.assertEqual((result['read'], result['full'], result['partial']), (1, 0, 1))
        self.assertEqual(set(item['coverage']), set(wb.CONTENT_PARTS))
        self.assertTrue(all(part['state'] == 'UNKNOWN' for part in item['coverage'].values()))
        self.assertFalse(wb.task_coverage('review')['complete'])
        self.assertEqual(wb.retry_source(claim['item_id'])['status'], 'SOURCE_REQUEUED')
        self.assertEqual(wb.snapshot(batch)['items'][0]['observation_id'], result['observation_id'])

    def test_public_cli_reopens_paused_partial_access_and_keeps_skipped_reason_and_old_original(self):
        """A new CLI process must reopen real progress, not just an empty batch ID."""
        env = {**os.environ, 'GG_RESEARCH_DESK_ROOT': str(desk.ROOT)}

        def cli(operation, **payload):
            self.budget.check_budget()
            result = subprocess.run(
                [sys.executable, '-X', 'utf8', '-B', 'gg-research', 'workbench', operation],
                input=json.dumps(payload), capture_output=True, text=True, encoding='utf-8',
                env=env, cwd=Path(__file__).resolve().parents[1], timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.budget.check_budget()
            return json.loads(result.stdout)

        batch = cli('create_batch', title='Interrupted public review', task='review',
                    links=['https://example.org/reopen/' + str(i) for i in range(3)])['batch_id']
        other = cli('create_batch', title='Other explicit branch', task='review',
                    links=['https://example.org/other-branch'])['batch_id']
        cli('control_batch', batch_id=batch, action='resume')
        first = cli('claim_source', batch_id=batch)
        original = 'Saved public paragraph: \u00e5 and an exact quotation.\n'
        scope = self.coverage(VIDEO='BLOCKED')
        scope['VIDEO']['note'] = 'Video requires login; only the public paragraph was accessible'
        saved = cli('complete_source', item_id=first['item_id'], lease=first['lease'],
                    outcome='READ', note='Public text reviewed; video inaccessible',
                    content=original, coverage=scope)
        second = cli('claim_source', batch_id=batch)
        skip_reason = 'Excluded from this review: unrelated discussion; not counted as read'
        cli('complete_source', item_id=second['item_id'], lease=second['lease'],
            outcome='SKIPPED', note=skip_reason)
        active = cli('claim_source', batch_id=batch)
        cli('control_batch', batch_id=batch, action='pause')

        # Every call launches a new process against the same owned durable store.
        reopened = cli('snapshot', batch_id=batch, task='review')
        self.assertFalse(reopened['automatic_execution'])
        selected = next(b for b in reopened['batches'] if b['id'] == batch)
        self.assertEqual((selected['state'], selected['read'], selected['skipped'], selected['pending']),
                         ('PAUSED', 1, 1, 1))
        self.assertEqual(reopened['task_coverage']['batch_count'], 2)
        self.assertIn(other, [b['id'] for b in reopened['batches']])
        first_item, skipped_item, pending_item = reopened['items']
        self.assertEqual(first_item['observation_id'], saved['observation_id'])
        self.assertEqual(first_item['coverage']['TEXT']['state'], 'READ')
        self.assertEqual(first_item['coverage']['VIDEO']['state'], 'BLOCKED')
        self.assertEqual(first_item['coverage']['VIDEO']['note'], scope['VIDEO']['note'])
        self.assertEqual(skipped_item['note'], skip_reason)
        self.assertEqual(pending_item['id'], active['item_id'])
        self.assertEqual(cli('claim_source', batch_id=batch)['status'], 'PAUSED')
        old = cli('observation', session=batch, observation_id=saved['observation_id'], offset=0)
        self.assertEqual(old['text'], original)
        self.assertFalse(reopened['task_coverage']['complete'])

        # An explicit follow-up is a new observation; earlier text and access gaps survive.
        cli('retry_source', item_id=first['item_id'])
        cli('control_batch', batch_id=batch, action='resume')
        retry = cli('claim_source', batch_id=batch)
        self.assertEqual(retry['item_id'], first['item_id'])
        supplement = cli('complete_source', item_id=retry['item_id'], lease=retry['lease'],
                         outcome='READ', note='Separate completed video inspection',
                         content='Video was reviewed in the explicit follow-up',
                         coverage={'VIDEO': dict(state='READ', note='Full video inspected in this follow-up')})
        self.assertNotEqual(supplement['observation_id'], saved['observation_id'])
        history = cli('source_parts', item_id=first['item_id'])
        self.assertEqual([h['state'] for h in history['coverage']['VIDEO']['history']], ['BLOCKED', 'READ'])
        self.assertEqual(history['coverage']['VIDEO']['history'][0]['note'], scope['VIDEO']['note'])
        self.assertEqual(history['coverage']['TEXT']['evidence'][0]['observation_id'], saved['observation_id'])
        self.assertEqual(history['coverage_state'], 'FULL')
        self.assertEqual(cli('observation', session=batch, observation_id=saved['observation_id'],
                             expected_version=old['version'], offset=0)['text'], original)
        final = cli('snapshot', batch_id=batch, task='review')
        self.assertEqual(final['items'][1], skipped_item)
        self.assertFalse(final['task_coverage']['complete'])

    def test_omitted_middle_log_signal_is_searchable_and_reopens_exact_saved_version(self):
        needle = 'violet copper lantern \u00e5 rotated slowly'
        lines = [f'{i:04d} steady spindle rotation measured\n' for i in range(400)]
        lines[217] = needle + '\n'
        body = ''.join(lines)
        compact = wb.observe('bounded-log', 'synthetic compiler stdout', body,
                             title='Retained process output', exit_code=9)
        self.assertFalse(compact['complete'])
        self.assertFalse(compact['redacted'])
        self.assertGreater(compact['omitted_lines'], 0)
        self.assertNotIn(needle, ''.join(line['text'] for line in compact['lines']))
        self.assertIsNone(compact['content_measurement']['token_savings'])

        # Search the retained full body, not the title, index excerpt or compact view.
        hits = wb.source_cards(needle)
        self.assertEqual(hits['total'], 1)
        hit = hits['cards'][0]
        self.assertEqual((hit['kind'], hit['record_id']), ('OBSERVATION', compact['observation_id']))
        matched = wb.observation('bounded-log', compact['observation_id'],
                                 query=needle, expected_version=compact['version'])
        self.assertEqual([(line['line'], line['text']) for line in matched['lines']], [(218, needle+'\n')])
        self.assertEqual(matched['exit_code'], 9)
        self.assertEqual(matched['lines'][0]['character_offset'], body.index(needle))

        card = wb.source_card(hit['kind'], hit['record_id'])
        reference = dict(card['retrieval'], offset=body.index(needle), length=len(needle))
        operation = reference.pop('operation')
        reopened = wb.command(operation, reference)
        self.assertEqual((reopened['text'], reopened['version'], reopened['exit_code']),
                         (needle, compact['version'], 9))
        reference['expected_version'] = 'different-read-version'
        with self.assertRaisesRegex(ValueError, 'VERSION_CHANGED'):
            wb.command(operation, reference)

    def test_partial_retry_keeps_old_evidence_quotes_origins_and_other_source(self):
        batch = self.batch(count=2)
        first, saved = self.finish(batch, self.coverage(VIDEO='PARTIAL'), 'Original exact quotation')
        self.finish(batch, self.coverage(), 'Other source evidence')
        before = wb.snapshot(batch)['items']
        statement = wb.create_claim('review', 'A claim from earlier material')['claim_id']
        wb.cite_claim(statement, batch, saved['observation_id'], 'Original exact quotation')
        wb.retry_source(first['item_id'])
        retry = wb.claim_source(batch)
        with self.assertRaisesRegex(ValueError, 'LEASE_EXPIRED'):
            wb.complete_source(first['item_id'], first['lease'], 'READ', 'Late old owner', 'late', coverage=self.coverage())
        wb.complete_source(retry['item_id'], retry['lease'], 'READ', 'Explicit video completion',
                           'Additional video inspection', coverage={'VIDEO': dict(state='READ', note='Video fully reviewed')})
        after = wb.snapshot(batch)['items']
        self.assertEqual(before[1], after[1])
        self.assertEqual(after[0]['coverage_state'], 'FULL')
        video = after[0]['coverage']['VIDEO']
        self.assertEqual([entry['state'] for entry in video['history']], ['PARTIAL', 'READ'])
        self.assertEqual(len(video['evidence']), 2)
        self.assertEqual(after[0]['coverage']['TEXT'], before[0]['coverage']['TEXT'])
        self.assertEqual(wb.observation(batch, saved['observation_id'], offset=0)['text'], 'Original exact quotation')
        self.assertEqual(wb.claims('review')['claims'][0]['state'], 'SOURCE_BOUND')
        with self.assertRaisesRegex(ValueError, 'SOURCE_NOT_RETRYABLE'):
            wb.retry_source(first['item_id'])

    def test_discovery_variants_are_separate_from_canonical_resource(self):
        raw = ['https://twitter.com/Owner/status/123?s=20#quote', 'https://x.com/owner/status/123#video']
        batch = wb.create_batch('Origins', raw, task='review')['batch_id']
        item = wb.snapshot(batch)['items'][0]
        self.assertEqual(item['url'], 'https://x.com/i/web/status/123')
        self.assertEqual(item['original_url'], raw[0])
        self.assertEqual([origin['discovery_anchor'] for origin in item['origins']], ['quote', 'video'])
        wb.create_batch('Origins', [dict(url='https://x.com/owner/status/123', discovery_anchor='search-result-4')])
        after = wb.snapshot(batch)['items'][0]
        self.assertEqual(after['id'], item['id'])
        self.assertEqual(len(after['origins']), 3)

    def test_explicit_skip_is_incomplete_while_not_applicable_closes_the_part(self):
        batch = self.batch()
        claim, _ = self.finish(batch, self.coverage(VIDEO='SKIPPED'))
        self.assertFalse(wb.task_coverage('review')['complete'])
        self.assertEqual(wb.task_coverage('review')['omissions'][0]['parts']['VIDEO']['state'], 'SKIPPED')
        wb.retry_source(claim['item_id'])
        retry = wb.claim_source(batch)
        wb.complete_source(retry['item_id'], retry['lease'], 'READ', 'Video absence checked', 'No video on source',
                           coverage={'VIDEO': dict(state='NOT_APPLICABLE', note='Inspected the source: no video exists')})
        self.assertTrue(wb.task_coverage('review')['complete'])

    def test_invalid_coverage_rolls_back_material_and_keeps_lease(self):
        batch = self.batch()
        claim = wb.claim_source(batch)
        for coverage in [{'OTHER': dict(state='READ', note='Wrong part')},
                         {'VIDEO': dict(state='READ', note='')},
                         {'VIDEO': dict(state='FULL', note='Wrong state')},
                         {'VIDEO': dict(state='READ', note='Missing observation', evidence=[])}]:
            with self.subTest(coverage=coverage), self.assertRaises(ValueError):
                wb.complete_source(claim['item_id'], claim['lease'], 'READ', 'Will roll back', 'Must not persist', coverage=coverage)
        snap = wb.snapshot(batch)
        self.assertEqual(snap['observations'], [])
        self.assertEqual(snap['items'][0]['state'], 'IN_PROGRESS')
        self.assertTrue(all(part['state'] == 'UNKNOWN' for part in snap['items'][0]['coverage'].values()))

    def test_cross_source_observation_cannot_satisfy_coverage(self):
        batch = self.batch(count=2)
        _, first = self.finish(batch, self.coverage())
        claim = wb.claim_source(batch)
        with self.assertRaisesRegex(ValueError, 'COVERAGE_EVIDENCE_INVALID'):
            wb.complete_source(claim['item_id'], claim['lease'], 'READ', 'Wrong source', 'Own material',
                coverage={'TEXT': dict(state='READ', note='Other source reference', evidence=[first['observation_id']])})
        self.assertEqual(len(wb.snapshot(batch)['observations']), 1)

    def test_corrupt_observation_invalidates_full_coverage_and_allows_retry(self):
        batch = self.batch()
        claim, saved = self.finish(batch, self.coverage())
        self.assertTrue(wb.task_coverage('review')['complete'])
        with wb._db(write=True) as db:
            db.execute('UPDATE wb_observations SET body=? WHERE id=?', ('Tampered', saved['observation_id']))
        coverage = wb.task_coverage('review')
        self.assertFalse(coverage['complete'])
        self.assertEqual(coverage['source_counts']['full'], 0)
        self.assertEqual(wb.snapshot(batch)['items'][0]['coverage']['TEXT']['evidence'][0]['state'], 'STALE')
        self.assertEqual(wb.retry_source(claim['item_id'])['status'], 'SOURCE_REQUEUED')
        retry = wb.claim_source(batch)
        wb.complete_source(retry['item_id'], retry['lease'], 'READ', 'Fresh independent re-review', 'Fresh retained evidence',
                           coverage={'TEXT': dict(state='READ', note='Entire text reviewed again')})
        repaired = wb.source_parts(claim['item_id'])['coverage']['TEXT']
        self.assertTrue(wb.task_coverage('review')['complete'])
        self.assertEqual([reference['state'] for reference in repaired['evidence']], ['STALE', 'CURRENT'])
        self.assertEqual(len(repaired['history']), 2)
        self.assertEqual([reference['state'] for reference in repaired['current_evidence']], ['CURRENT'])

    def test_retry_claim_complete_and_rejected_old_lease_do_not_recover_other_batch(self):
        batch, other = self.batch('Retry'), self.batch('Unrelated')
        claim, _ = self.finish(batch, self.coverage(VIDEO='PARTIAL'))
        unrelated = wb.claim_source(other)
        with wb._db(write=True) as db:
            db.execute('UPDATE wb_items SET lease_until=0,note=? WHERE id=?', ('Preserve other owner state', unrelated['item_id']))
            before = dict(db.execute('SELECT * FROM wb_items WHERE id=?', (unrelated['item_id'],)).fetchone())
        wb.retry_source(claim['item_id'])
        retry = wb.claim_source(batch)
        wb.renew_source(retry['item_id'], retry['lease'])
        with self.assertRaisesRegex(ValueError, 'LEASE_EXPIRED'):
            wb.complete_source(claim['item_id'], claim['lease'], 'READ', 'Rejected old reply', 'Must not persist')
        wb.complete_source(retry['item_id'], retry['lease'], 'READ', 'Finish missing video', 'Fresh video evidence',
                           coverage={'VIDEO': dict(state='READ', note='Reviewed the missing video')})
        self.assertFalse(wb.task_coverage('review')['complete'])
        with wb._db() as db:
            after = dict(db.execute('SELECT * FROM wb_items WHERE id=?', (unrelated['item_id'],)).fetchone())
        self.assertEqual(before, after)

    def test_snapshot_is_compact_but_explicit_source_detail_keeps_complete_history(self):
        batch = self.batch()
        claim, _ = self.finish(batch, {'TEXT': dict(state='READ', note='First bounded text review')})
        for position in range(63):
            wb.retry_source(claim['item_id'])
            claim = wb.claim_source(batch)
            wb.complete_source(claim['item_id'], claim['lease'], 'READ', 'Explicit completion attempt', 'Evidence ' + str(position),
                               coverage={'TEXT': dict(state='READ', note='Bounded repeated review ' + str(position))})
            if position % 16 == 0:
                self.budget.check_budget()
        compact = wb.snapshot(batch)['items'][0]['coverage']['TEXT']
        full = wb.command('source_parts', {'item_id': claim['item_id']})['coverage']['TEXT']
        self.assertEqual((compact['history_count'], compact['evidence_count']), (64, 64))
        self.assertLessEqual(len(compact['history']), 2)
        self.assertLessEqual(len(compact['evidence']), 4)
        self.assertTrue(compact['history_truncated'])
        self.assertTrue(compact['evidence_truncated'])
        self.assertEqual((len(full['history']), len(full['evidence'])), (64, 64))
        self.assertFalse(full['history_truncated'])
        self.assertFalse(full['evidence_truncated'])
        self.assertEqual(full['history'][0]['note'], 'First bounded text review')

    def test_additive_migration_preserves_legacy_observation_and_source_identity(self):
        with desk._db() as db:
            now = desk._now()
            db.execute('INSERT INTO wb_batches VALUES(?,?,?,?,?)', ('legacy-batch', 'Legacy', 'PAUSED', now, now))
            db.execute('INSERT INTO wb_items(id,batch_id,position,url,state,note,observation_id) VALUES(?,?,?,?,?,?,?)',
                       ('legacy-source', 'legacy-batch', 0, 'https://example.org/legacy', 'READ', 'Historical root-only review', 'legacy-observation'))
            body = 'Earlier immutable original'
            db.execute('INSERT INTO wb_observations VALUES(?,?,?,?,?,?,?,?,?)',
                       ('legacy-observation', 'legacy-batch', 'https://example.org/legacy', desk._sha(body), 'Original', body, None, 0, now))
            self.assertNotIn('coverage_json', {row['name'] for row in db.execute('PRAGMA table_info(wb_items)')})
        first = wb.snapshot('legacy-batch')['items'][0]
        self.assertEqual(first, wb.snapshot('legacy-batch')['items'][0])
        self.assertEqual((first['id'], first['observation_id'], first['state'], first['coverage_state']),
                         ('legacy-source', 'legacy-observation', 'READ', 'UNKNOWN'))
        self.assertEqual(wb.observation('legacy-batch', 'legacy-observation', offset=0)['text'], body)
        wb.link_batch('review', 'legacy-batch')
        self.assertFalse(wb.task_coverage('review')['complete'])
        wb.retry_source('legacy-source')
        self.assertEqual(wb.snapshot('legacy-batch')['items'][0]['note'], 'Historical root-only review')

    def test_901_sources_across_batches_cannot_be_delivered_from_only_first_512(self):
        self.passing_check()
        first, second = self.batch('First', 512), self.batch('Second', 389)
        for position in range(512):
            self.finish(first, self.coverage(), 'Original source ' + str(position))
            if position % 64 == 0:
                self.budget.check_budget()
        for selected in ['', first]:
            sheet = wb.delivery_summary('review', selected)
            self.assertTrue(sheet['tests_passed'])
            self.assertEqual(sheet['status'], 'UNVERIFIED')
            self.assertEqual((sheet['source_counts']['total'], sheet['source_counts']['full'], sheet['source_counts']['pending']),
                             (901, 512, 389))
            self.assertEqual(sheet['batch_count'], 2)
            self.assertEqual(sheet['source_omissions_total'], 389)
            self.assertTrue(sheet['source_omissions_truncated'])
        self.assertFalse(wb.task_coverage('review', second)['complete'])
        wb.link_batch('first-branch', first)
        self.assertTrue(wb.task_coverage('first-branch')['complete'])

    def test_older_linked_batch_is_counted_before_32_batch_snapshot_cap(self):
        old = self.batch('Old')
        for position in range(32):
            batch = self.batch('New' + str(position))
            self.finish(batch, self.coverage())
        snapshot = wb.snapshot(batch, 'review')
        self.assertEqual(len(snapshot['batches']), 32)
        self.assertNotIn(old, [row['id'] for row in snapshot['batches']])
        self.assertEqual(snapshot['batches_total'], 33)
        self.assertTrue(snapshot['batches_truncated'])
        coverage = snapshot['task_coverage']
        self.assertEqual((coverage['batch_count'], coverage['source_counts']['total'], coverage['source_counts']['pending']), (33, 33, 1))
        self.assertFalse(coverage['complete'])

    def test_optional_branch_requires_reason_and_does_not_hide_required_gap(self):
        first, optional = self.batch('Required'), self.batch('Optional')
        self.finish(first, self.coverage())
        self.assertFalse(wb.task_coverage('review')['complete'])
        with self.assertRaisesRegex(ValueError, 'FLAG_AND_REASON_INVALID'):
            wb.link_batch('review', optional, branch='Extra context', required=False)
        self.assertFalse(wb.task_coverage('review')['complete'])
        wb.link_batch('review', optional, branch='Extra context', required=False,
                      reason='Explicitly omitted optional supplementary research')
        coverage = wb.task_coverage('review')
        self.assertTrue(coverage['complete'])
        self.assertEqual((coverage['source_counts']['pending'], coverage['required_source_counts']['pending']), (1, 0))
        self.assertFalse(coverage['omissions'][0]['required'])
        self.assertIn('supplementary', coverage['omissions'][0]['reason'])
        wb.link_batch('other-task', optional)
        self.assertFalse(wb.task_coverage('other-task')['complete'])

    def test_required_skip_block_and_cancel_prevent_review_even_with_passing_check(self):
        self.passing_check()
        for state in ('SKIPPED', 'BLOCKED', 'CANCELLED'):
            with self.subTest(state=state):
                batch = self.batch(state, task=state)
                if state == 'CANCELLED':
                    self.finish(batch, self.coverage())
                    wb.control_batch(batch, 'cancel')
                else:
                    claim = wb.claim_source(batch)
                    wb.complete_source(claim['item_id'], claim['lease'], state, 'Explicit reason for ' + state)
                wb.link_batch('review', batch)
                sheet = wb.delivery_summary('review')
                self.assertEqual(sheet['status'], 'UNVERIFIED')
                self.assertTrue(sheet['tests_passed'])
                self.assertIn(state, json.dumps(sheet['source_omissions']))

    def test_complete_linked_source_and_current_check_are_ready_only_for_review(self):
        self.passing_check()
        batch = self.batch()
        self.finish(batch, self.coverage())
        ready = wb.delivery_summary('review')
        self.assertEqual(ready['status'], 'READY_FOR_REVIEW')
        self.assertEqual(ready['authority'], 'NONE')
        (self.root / 'project/source.py').write_text('VALUE = 5\n', encoding='utf-8')
        self.assertEqual(wb.delivery_summary('review')['status'], 'UNVERIFIED')

    def test_no_linked_inventory_stays_explicitly_incomplete(self):
        coverage = wb.command('task_coverage', {'task': 'empty'})
        self.assertEqual((coverage['batch_count'], coverage['source_counts']['total']), (0, 0))
        self.assertFalse(coverage['complete'])


if __name__ == '__main__':
    unittest.main()
