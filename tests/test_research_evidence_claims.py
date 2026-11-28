"""Fault-oriented checks for source links, result channels and recovery."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from backend import research_desk as desk, research_evidence as evidence, research_workbench as wb


class EvidenceClaimsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-evidence-claims-')
        self.root = Path(self.temp.name)
        self.patch = patch.object(desk, 'ROOT', self.root / 'desk')
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def source(self, body='The documented suffix is _nomap.\r\n', session='source-session'):
        return wb.observe(session, 'https://example.org/reference', body)

    def claim(self, statement='The suffix is _nomap.'):
        return wb.create_claim('review-task', statement)['claim_id']

    def cite(self, claim, source, quote='_nomap', **kwargs):
        return wb.cite_claim(claim, 'source-session', source['observation_id'], quote, **kwargs)

    def test_exact_source_link_is_bound_but_never_verified(self):
        source, claim = self.source(), self.claim()
        self.assertEqual(wb.claims('review-task')['claims'][0]['state'], 'PROPOSED')
        self.cite(claim, source, source_part='PRIMARY', limitation='Only the opt-out suffix is supported.')
        row = wb.claims('review-task')['claims'][0]
        self.assertEqual(row['state'], 'SOURCE_BOUND')
        self.assertFalse(row['verified'])
        self.assertEqual(row['citations'][0]['source_part'], 'PRIMARY')
        self.assertEqual(row['citations'][0]['state'], 'CURRENT')
        self.assertEqual(desk.snapshot()['methods'], [])

    def test_contradiction_is_retained_alongside_support(self):
        source, claim = self.source(), self.claim()
        self.cite(claim, source, source_part='POST')
        self.cite(claim, source, relation='CONTRADICTS', source_part='ARTICLE')
        row = wb.claims('review-task')['claims'][0]
        self.assertEqual(row['state'], 'CONTESTED')
        self.assertEqual(len(row['citations']), 2)
        self.assertFalse(row['verified'])

    def test_context_is_not_promoted_to_support(self):
        self.cite(self.claim(), self.source(), relation='CONTEXT')
        self.assertEqual(wb.claims('review-task')['claims'][0]['state'], 'PROPOSED')

    def test_unknown_session_and_inexact_quote_are_rejected(self):
        source, claim = self.source(), self.claim()
        with self.assertRaisesRegex(ValueError, 'OBSERVATION_NOT_FOUND'):
            wb.cite_claim(claim, 'different-session', source['observation_id'], '_nomap')
        with self.assertRaisesRegex(ValueError, 'EXACT_SOURCE_QUOTE_REQUIRED'):
            self.cite(claim, source, '_normal')
        with self.assertRaisesRegex(ValueError, 'SOURCE_PART_OR_RELATION'):
            self.cite(claim, source, relation='VERIFIED')
        self.assertEqual(wb.claims('review-task')['claims'][0]['citations'], [])

    def test_ambiguous_quote_needs_an_exact_position(self):
        source, claim = self.source('POST: _nomap\nARTICLE: _nomap\n'), self.claim()
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS_QUOTE_REQUIRE_OFFSET'):
            self.cite(claim, source)
        self.cite(claim, source, offset=22, source_part='ARTICLE')
        row = wb.claims('review-task')['claims'][0]['citations'][0]
        self.assertEqual(row['offset'], 22)
        with self.assertRaisesRegex(ValueError, 'EXACT_SOURCE_QUOTE_REQUIRED'):
            self.cite(claim, source, offset=False)

    def test_corruption_or_a_changed_revision_revokes_source_bound_state(self):
        source, claim = self.source(), self.claim()
        self.cite(claim, source)
        with wb._db() as db:
            db.execute("UPDATE wb_observations SET body='changed'")
        row = wb.claims('review-task')['claims'][0]
        self.assertEqual(row['state'], 'PROPOSED')
        self.assertEqual(row['stale_citations'], 1)
        with self.assertRaisesRegex(ValueError, 'OBSERVATION_CORRUPT'):
            self.cite(claim, source)
        replacement = 'The documented suffix is _nomap.\r\nA later revision.'
        with wb._db() as db:
            db.execute('UPDATE wb_observations SET body=?,version=?', (replacement, desk._sha(replacement)))
        self.assertEqual(wb.claims('review-task')['claims'][0]['state'], 'PROPOSED')

    def test_idempotence_and_storage_bounds_do_not_discard_citations(self):
        with patch.object(evidence, 'MAX_CLAIMS', 1), patch.object(evidence, 'MAX_CITATIONS', 1):
            claim, source = self.claim(), self.source()
            self.assertEqual(self.claim(), claim)
            self.cite(claim, source)
            self.assertEqual(self.cite(claim, source)['status'], 'CITATION_EXISTS')
            with self.assertRaisesRegex(ValueError, 'CITATION_LIMIT'):
                self.cite(claim, source, relation='CONTEXT')
            with self.assertRaisesRegex(ValueError, 'CLAIM_STORAGE_LIMIT'):
                self.claim('A different claim')
        self.assertEqual(len(wb.claims('review-task')['claims'][0]['citations']), 1)

    def test_claim_notes_are_redacted_and_limits_are_explicit(self):
        value = wb.create_claim('task', 'A useful statement', note='password=do-not-store')
        row = wb.claims('task')['claims'][0]
        self.assertNotIn('do-not-store', row['note'])
        for text in ['', 'x' * 4001, 'bad\0text']:
            with self.assertRaises(ValueError):
                wb.create_claim('task', text)
        self.assertTrue(value['claim_id'])

    def test_delivery_sheet_separates_source_links_from_tests_and_hides_handles(self):
        source, claim = self.source(), self.claim()
        self.cite(claim, source)
        sheet = wb.delivery_summary('review-task')
        self.assertFalse(sheet['tests_passed'])
        self.assertEqual(sheet['status'], 'UNVERIFIED')
        self.assertEqual(sheet['claim_counts']['source_bound'], 1)
        self.assertEqual(sheet['authority'], 'NONE')
        shown = json.dumps(sheet)
        for hidden in [claim, source['observation_id'], source['version']]:
            self.assertNotIn(hidden, shown)


class ResultChannelAndRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-verifier-faults-')
        self.root = Path(self.temp.name)
        self.patch = patch.object(desk, 'ROOT', self.root/'desk')
        self.patch.start()
        self.project = self.root/'project'
        (self.project/'tests').mkdir(parents=True)
        (self.project/'tests/__init__.py').write_text('', encoding='utf-8')
        (self.project/'source.py').write_text('VALUE = 4\n', encoding='utf-8')

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def capture(self, code):
        (self.project/'tests/test_fault.py').write_text(code, encoding='utf-8')
        with patch.object(wb, 'PROJECT', self.project):
            return wb._capture_test('tests.test_fault')

    def test_forged_ok_with_an_empty_suite_is_no_tests(self):
        state, text, code = self.capture('print("Ran 77 tests in 0.1s\\nOK")\n')
        self.assertEqual(code, 0)
        self.assertIn('Ran 77 tests', text)
        self.assertEqual(state, 'NO_TESTS')

    def test_forged_ok_cannot_hide_a_real_failure(self):
        state, _, code = self.capture('import unittest\nprint("Ran 77 tests in 0.1s\\nOK")\nclass F(unittest.TestCase):\n def test_bad(self): self.fail("wrong constant")\n')
        self.assertNotEqual(code, 0)
        self.assertEqual(state, 'FAIL')

    def test_early_successful_process_exit_has_no_valid_result(self):
        state, _, code = self.capture('import os\nprint("Ran 1 test in 0.1s\\nOK",flush=True)\nos._exit(0)\n')
        self.assertEqual(code, 0)
        self.assertEqual(state, 'INVALID_OUTPUT')

    def test_nonzero_exit_overrides_a_passing_structured_result(self):
        state, _, code = self.capture('import unittest,atexit,os\natexit.register(lambda:os._exit(3))\nclass F(unittest.TestCase):\n def test_ok(self): self.assertEqual(2+2,4)\n')
        self.assertEqual(code, 3)
        self.assertEqual(state, 'FAIL')

    def test_expected_failure_is_incomplete_and_output_limit_cannot_pass(self):
        state, _, _ = self.capture('import unittest\nclass F(unittest.TestCase):\n @unittest.expectedFailure\n def test_known_bad(self): self.fail("expected")\n')
        self.assertEqual(state, 'INCOMPLETE')
        with patch.object(wb, 'MAX_BODY', 1024):
            state, _, _ = self.capture('import unittest\nprint("x"*4000)\nclass F(unittest.TestCase):\n def test_ok(self): pass\n')
        self.assertEqual(state, 'OUTPUT_LIMIT')

    def test_planted_wrong_constant_is_rejected_by_a_real_target_assertion(self):
        code = 'import unittest,source\nclass F(unittest.TestCase):\n def test_value(self): self.assertEqual(source.VALUE,4)\n'
        (self.project/'tests/test_fault.py').write_text(code, encoding='utf-8')
        with patch.object(wb, 'PROJECT', self.project):
            req = wb.add_requirement('oracle-task', 'Target constant', ['source.py'], 'tests.test_fault')['requirement_id']
            self.assertEqual(wb.run_requirement(req)['status'], 'PASS')
            (self.project/'source.py').write_text('VALUE = 9\n', encoding='utf-8')
            self.assertEqual(wb.run_requirement(req)['status'], 'FAIL')
            self.assertFalse(wb.task_verdict('oracle-task')['accepted'])

    def test_compaction_keeps_the_decisive_suffix_after_many_earlier_errors(self):
        original = ''.join('ERROR early '+str(n)+' '+('x'*700)+'\n' for n in range(60))+'FINAL ERROR exact=17.25\r\n'
        saved = wb.observe('compact', 'fixture', original, exit_code=7)
        self.assertIn('FINAL ERROR exact=17.25', ''.join(x['text'] for x in saved['lines']))
        self.assertEqual(saved['exit_code'], 7)
        self.assertLessEqual(saved['returned_characters'], 6000)
        restored = ''
        offset = 0
        while True:
            part = wb.observation('compact', saved['observation_id'], offset=offset,
                                  expected_version=saved['version'])
            restored += part['text'];offset=part['next_offset']
            if part['eof']:break
        self.assertEqual(restored, original)

    def test_single_long_unicode_line_has_exact_tail_offset_and_no_token_claim(self):
        original = ('åäö'*6000)+' decisive ERROR tail=42\r\n'
        saved = wb.observe('compact', 'fixture', original)
        tail = saved['lines'][-1]
        self.assertIn('decisive ERROR tail=42', tail['text'])
        fragment = wb.observation('compact', saved['observation_id'], offset=tail['character_offset'],
                                  length=len(tail['text']), expected_version=saved['version'])
        self.assertEqual(fragment['text'], tail['text'])
        measurement = saved['content_measurement']
        self.assertEqual(measurement['original_utf8_bytes'], len(original.encode('utf-8')))
        self.assertIsNone(measurement['token_savings'])
        self.assertFalse(saved['complete'])


class CitationAnnotationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-citation-annotations-')
        self.patch = patch.object(desk, 'ROOT', Path(self.temp.name) / 'desk')
        self.patch.start()
        source = wb.observe('annotation-session', 'https://example.org/reference', 'The value is 42.')
        claim = wb.create_claim('annotation-task', 'The documented value is 42.')
        self.args = dict(claim_id=claim['claim_id'], session='annotation-session',
                         observation_id=source['observation_id'], quote='42',
                         source_part='PRIMARY', relation='SUPPORTS')

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def cite(self, limitation, **changes):
        return wb.cite_claim(**dict(self.args, limitation=limitation, **changes))

    def claim(self):
        return wb.claims('annotation-task')['claims'][0]

    def row(self):
        return self.claim()['citations'][0]

    def test_add_change_clear_preserves_binding_and_truth_status(self):
        self.assertEqual(self.cite('')['status'], 'CITATION_RECORDED')
        initial = self.row()
        with wb._db() as db:
            created_at = db.execute('SELECT created_at FROM wb_claim_citations').fetchone()[0]
        for limitation in ('Only this model.', 'Only the texturing model.', ''):
            result = self.cite(limitation)
            self.assertEqual(result['status'], 'CITATION_UPDATED')
            self.assertFalse(result['verified'])
            self.assertEqual(result['authority'], 'NONE')
            self.assertEqual(self.row()['limitation'], limitation)
            for field in ('id', 'session', 'observation_id', 'version', 'quote', 'offset',
                          'end_offset', 'source_part', 'relation', 'state'):
                self.assertEqual(self.row()[field], initial[field])
            self.assertFalse(self.claim()['verified'])
            self.assertEqual(len(self.claim()['citations']), 1)
            with wb._db() as db:
                self.assertEqual(db.execute('SELECT created_at FROM wb_claim_citations').fetchone()[0],
                                 created_at)

    def test_identical_normalized_annotation_is_idempotent(self):
        self.cite('Scope')
        self.assertEqual(self.cite('  Scope\n')['status'], 'CITATION_EXISTS')
        self.assertEqual(self.row()['limitation'], 'Scope')

    def test_redaction_precedes_comparison_and_quota(self):
        self.cite('token=first-private')
        self.assertEqual(self.row()['limitation'], 'token=[REDACTED]')
        used = len(('42' + self.row()['limitation']).encode('utf-8'))
        with patch.object(evidence, 'MAX_CITATION_TEXT_BYTES', used):
            result = self.cite('  token=' + ('private' * 200) + '  ')
        self.assertEqual(result['status'], 'CITATION_EXISTS')
        self.assertEqual(self.row()['limitation'], 'token=[REDACTED]')

    def test_multibyte_quota_delta_and_quota_failure_rollback(self):
        self.cite('a')
        with patch.object(evidence, 'MAX_CITATION_TEXT_BYTES', 5):
            with self.assertRaisesRegex(ValueError, 'CITATION_TEXT_STORAGE_LIMIT'):
                self.cite('\u00e5\u00e5')
        self.assertEqual(self.row()['limitation'], 'a')
        with patch.object(evidence, 'MAX_CITATION_TEXT_BYTES', 6):
            self.assertEqual(self.cite('\u00e5\u00e5')['status'], 'CITATION_UPDATED')
        self.assertEqual(self.row()['limitation'], '\u00e5\u00e5')

    def test_same_byte_edit_at_cap_and_clear_below_reduced_quota(self):
        self.cite('abc')
        with patch.object(evidence, 'MAX_CITATION_TEXT_BYTES', 5):
            self.assertEqual(self.cite('def')['status'], 'CITATION_UPDATED')
        with patch.object(evidence, 'MAX_CITATION_TEXT_BYTES', 0):
            self.assertEqual(self.cite('d')['status'], 'CITATION_UPDATED')
            self.assertEqual(self.cite('')['status'], 'CITATION_UPDATED')
        self.assertEqual(self.row()['limitation'], '')

    def test_database_failure_rolls_back_annotation(self):
        self.cite('Original scope')
        with wb._db(write=True) as db:
            db.execute("CREATE TRIGGER fail_update BEFORE UPDATE OF limitation ON wb_claim_citations "
                       "BEGIN SELECT RAISE(ABORT,'synthetic storage failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.cite('New scope')
        self.assertEqual(self.row()['limitation'], 'Original scope')

    def test_count_quota_allows_edit_but_rejects_new_binding(self):
        self.cite('Old')
        with patch.object(evidence, 'MAX_CITATIONS', 1):
            self.assertEqual(self.cite('New')['status'], 'CITATION_UPDATED')
            with self.assertRaisesRegex(ValueError, 'CLAIM_CITATION_LIMIT'):
                self.cite('New', relation='CONTEXT')
        self.assertEqual(self.row()['limitation'], 'New')

    def test_invalid_source_binding_does_not_update_annotation(self):
        self.cite('Original scope')
        with self.assertRaisesRegex(ValueError, 'EXACT_SOURCE_QUOTE_REQUIRED'):
            self.cite('New scope', quote='not present')
        self.assertEqual(self.row()['limitation'], 'Original scope')


if __name__ == '__main__':
    unittest.main()
