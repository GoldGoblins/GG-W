"""Stored experience stays proposed, recoverable and withdrawable."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import research_desk as desk, research_lessons as lessons, research_workbench as wb


class ResearchLessonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-lessons-')
        self.patch = patch.object(desk, 'ROOT', Path(self.temp.name)/'desk')
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def payload(self, **updates):
        return dict(name='Preserve decisive suffix', trigger='compress tool output',
            steps=['Retain original', 'Check the final error', 'Read the original if clipped'],
            before='The early error list consumed the budget.\r\nTail was absent.',
            after='Reserve a bounded suffix.\r\nRead exact original ranges.',
            limitations='Visual or text sampling is not a complete semantic review.',
            regression_case='Many early failures followed by a distinct final failure.', **updates)

    def test_propose_preserves_full_context_and_cannot_request_verified(self):
        data=self.payload();data['status']='VERIFIED';data['verify']=True
        saved=lessons.propose(data)
        self.assertEqual(saved['status'], 'LESSON_PROPOSED')
        self.assertEqual(saved['method_status'], 'PROPOSED')
        self.assertFalse(saved['model_weights_changed'])
        method=desk.snapshot()['methods'][0]
        self.assertEqual(method['lesson']['before'], data['before'])
        self.assertEqual(method['lesson']['after'], data['after'])
        self.assertEqual(method['lesson']['regression_case'], data['regression_case'])
        self.assertFalse(method['lesson']['reusable'])
        self.assertTrue(method['lesson']['binding_current'])
        self.assertIsNone(desk.method_test(saved['method_id']))

    def test_required_context_and_steps_are_not_silently_truncated_or_invented(self):
        for field in ['name','trigger','before','after','limitations','regression_case']:
            data=self.payload();data[field]=''
            with self.subTest(field=field),self.assertRaises(ValueError):lessons.propose(data)
        for steps in [[],['one']*13,['']]:
            data=self.payload();data['steps']=steps
            with self.assertRaises(ValueError):lessons.propose(data)
        data=self.payload();data['before']='x'*8001
        with self.assertRaises(ValueError):lessons.propose(data)
        self.assertEqual(desk.snapshot()['methods'], [])

    def test_nonexistent_source_is_rejected_without_partial_method(self):
        with self.assertRaisesRegex(ValueError,'LESSON_SOURCE_NOT_FOUND'):
            lessons.propose(self.payload(source_id='source-does-not-exist'))
        self.assertEqual(desk.snapshot()['methods'], [])

    def test_late_storage_failure_rolls_back_the_method_and_context(self):
        with patch.object(desk,'_method_digest',side_effect=OSError('synthetic failure')):
            with self.assertRaises(OSError):lessons.propose(self.payload())
        self.assertEqual(desk.snapshot()['methods'], [])
        with desk._db() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM method_lessons').fetchone()[0],0)

    def test_identical_proposal_is_idempotent_and_changed_context_is_retained(self):
        first=lessons.propose(self.payload())
        again=lessons.propose(self.payload())
        self.assertEqual(first['method_id'],again['method_id'])
        self.assertTrue(again['existing'])
        changed=self.payload();changed['regression_case']='A different transfer task using structured JSON.'
        second=lessons.propose(changed)
        self.assertNotEqual(first['method_id'],second['method_id'])
        methods=desk.snapshot()['methods']
        self.assertEqual(len(methods),2)
        self.assertEqual({m['lesson']['regression_case'] for m in methods},
                         {self.payload()['regression_case'],changed['regression_case']})

    def test_retirement_preserves_context_and_is_not_revived_by_reproposal(self):
        saved=lessons.propose(self.payload())
        result=lessons.retire(saved['method_id'],'Failed on the independent transfer example.')
        self.assertEqual(result['status'],'METHOD_RETIRED')
        self.assertEqual(desk.match_methods('compress tool output'),[])
        method=desk.snapshot()['methods'][0]
        self.assertEqual(method['status'],'RETIRED')
        self.assertEqual(method['lesson']['before'],self.payload()['before'])
        self.assertIn('independent transfer',method['lesson']['retirement_reason'])
        self.assertEqual(lessons.propose(self.payload())['status'],'METHOD_RETIRED')

    def test_secret_washing_happens_before_persistence(self):
        data=self.payload();data['before']='authorization: Bearer do-not-store\npassword=also-private'
        data['after']='{"api_key":"private-key-value"}'
        saved=lessons.propose(data)
        lessons.retire(saved['method_id'],'token=retirement-secret')
        public=json.dumps(desk.snapshot())
        for secret in ['do-not-store','also-private','private-key-value','retirement-secret']:
            self.assertNotIn(secret,public)
        self.assertIn('[REDACTED]',public)

    def test_changed_or_contested_source_is_visible_in_matching(self):
        source=desk.ingest_source({'title':'Reference','content':'First material','remember':False})['source_id']
        saved=lessons.propose(self.payload(source_id=source))
        wb.source_event(source,'CONTESTED','New counterexample')
        method=desk.match_methods('compress tool output')[0]
        self.assertEqual(method['lesson']['source_freshness'],'CONTESTED')
        self.assertTrue(method['lesson']['review_required'])
        self.assertEqual(method['status'],'PROPOSED')
        with desk._db() as db:db.execute("UPDATE sources SET sha256='changed' WHERE id=?",(source,))
        self.assertEqual(desk.snapshot()['methods'][0]['lesson']['source_freshness'],'STALE')
        self.assertIsNone(desk.method_test(saved['method_id']))

    def test_modified_method_cannot_claim_the_old_lesson_binding(self):
        saved=lessons.propose(self.payload())
        with desk._db() as db:db.execute("UPDATE methods SET steps_json='[\"Different action\"]' WHERE id=?",(saved['method_id'],))
        method=desk.snapshot()['methods'][0]
        self.assertFalse(method['lesson']['binding_current'])
        self.assertTrue(method['lesson']['review_required'])

    def test_quota_failure_does_not_create_a_second_method(self):
        with patch.object(lessons,'MAX_LESSONS',1):
            first=lessons.propose(self.payload())
            self.assertEqual(lessons.propose(self.payload())['method_id'],first['method_id'])
            data=self.payload();data['after']='Different proposal'
            with self.assertRaisesRegex(ValueError,'LESSON_STORAGE_LIMIT'):lessons.propose(data)
        self.assertEqual(len(desk.snapshot()['methods']),1)

    def test_legacy_method_retirement_does_not_require_fabricated_lesson_context(self):
        saved=desk.add_method({'name':'Old procedure','trigger':'legacy','steps':['Inspect']})
        lessons.retire(saved['method_id'],'Replaced by a scoped procedure')
        method=desk.snapshot()['methods'][0]
        self.assertIsNone(method['lesson'])
        self.assertEqual(method['retirement_reason'],'Replaced by a scoped procedure')
        self.assertEqual(desk.match_methods('legacy'),[])

    def test_reproposal_never_echoes_an_unsupported_verified_flag(self):
        saved=lessons.propose(self.payload())
        with desk._db() as db:db.execute("UPDATE methods SET status='VERIFIED' WHERE id=?",(saved['method_id'],))
        self.assertIsNone(desk.method_test(saved['method_id']))
        again=lessons.propose(self.payload())
        self.assertEqual(again['method_status'],'PROPOSED')
        self.assertEqual(desk.snapshot()['methods'][0]['status'],'PROPOSED')


if __name__=='__main__':unittest.main()
