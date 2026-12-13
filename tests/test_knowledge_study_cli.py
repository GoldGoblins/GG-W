"""Bounded public CLI proofs for source-bound guides and local courses."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

from backend import knowledge_study as study
from backend.platform_process import run_bounded
from tests import test_knowledge_study as fixtures

PROJECT = Path(__file__).resolve().parents[1]


class StudyCliTests(unittest.TestCase):
    # Reuse the owned scratch lifecycle without inheriting its six unit tests.
    setUp = fixtures.StudyTests.setUp
    tearDown = fixtures.StudyTests.tearDown

    def cli(self, op, payload, *, ok=True):
        request = self.base / 'study-request.json'
        request.write_text(json.dumps({'op': op, 'payload': payload}, ensure_ascii=False), encoding='utf-8')
        self.budget.check_budget()
        code, stdout, stderr, trigger = run_bounded(
            [sys.executable, '-X', 'utf8', '-B', str(PROJECT / 'gg-knowledge'),
             '--root', str(self.store), 'study', str(request)],
            cwd=PROJECT, timeout=15, max_output_bytes=128 * 1024)
        self.assertEqual(trigger, 'NONE')
        self.assertEqual(code, 0 if ok else 1, stderr.decode('utf-8', 'replace'))
        result = json.loads(stdout)
        self.assertEqual(result['status'] == 'ERROR', not ok, result)
        return result

    def draft(self, template='OVERVIEW'):
        return self.cli('study-draft', dict(sources=[self.citation], title='CLI source course',
            audience='Local beginners', level='First lesson', subject='Retained addition',
            instructions='Keep the code block and table.', template=template))

    def test_public_cli_three_templates_edit_save_open_and_markdown(self):
        for template in study.TEMPLATES:
            with self.subTest(template=template):
                drafted = self.draft(template)
                self.assertEqual(drafted['status'], 'STUDY_DRAFT')
                self.assertEqual(drafted['generation'], 'LOCAL_EXTRACTIVE_TEMPLATE_NO_MODEL')
                body = deepcopy(drafted['material'])
                self.assertEqual((body['audience'], body['level'], body['subject']),
                    ('Local beginners', 'First lesson', 'Retained addition'))
                self.assertIn(self.page_text, body['modules'][0]['markdown'])
                body['modules'][0]['markdown'] = 'A reviewed local explanation.\n\n' + body['modules'][0]['markdown']
                saved = self.cli('study-save', dict(material=body))
                opened = self.cli('study-open', dict(id=saved['id'], revision=saved['revision']))
                self.assertEqual(opened['material'], body)
                self.assertEqual((opened['network_requests'], opened['model_calls']), (0, 0))
                exported = self.cli('study-markdown', dict(id=saved['id'], revision=saved['revision']))
                self.assertIn('Structure: ' + ' / '.join(study.TEMPLATES[template]), exported['text'])
                self.assertIn('A reviewed local explanation.', exported['text'])
                self.assertIn(self.page_text, exported['text'])
                rendered_lines = exported['text'].replace('\r\n', '\n')
                self.assertIn('```python\nresult = 2 + 3\n```', rendered_lines)
                self.assertIn('| Value | Meaning |\n|---|---|\n| 5 | sum |', rendered_lines)
                exact = self.cli('study-source', dict(source=opened['material']['sources'][0]))['source']
                self.assertEqual({key: exact[key] for key in self.citation}, self.citation)
                self.assertEqual(exact['selection']['quote'], self.page_text)
                self.assertEqual(exact['selection']['end'] - exact['selection']['start'], len(self.page_text))
        self.assertEqual(len(self.cli('study-library', {})['items']), 3)
        self.assertEqual(self.source.read_text(encoding='utf-8'), self.raw)

    def test_public_cli_two_learners_prerequisites_feedback_and_revision_resume(self):
        body = self.draft()['material']
        body['modules'].extend([
            dict(key='explain', title='Explanation', kind='EXPLANATION', markdown='Read 2 + 3 in the original.',
                 sources=[0], requires=['section-1'], quiz=None),
            dict(key='exercise', title='Exercise', kind='EXERCISE', markdown='Reproduce the sum locally.',
                 sources=[0], requires=['explain'], quiz=None),
            dict(key='quiz', title='Retained sum', kind='QUIZ', markdown='Use the cited source.',
                 sources=[0], requires=['exercise'], quiz=dict(question='What is 2 + 3?', choices=['5', '6'],
                 answer=0, explanation='The source code evaluates the sum to 5.')),
        ])
        saved = self.cli('study-save', dict(material=body))
        first = self.cli('study-learner', dict(label='CLI participant A'))['id']
        second = self.cli('study-learner', dict(label='CLI participant B'))['id']
        identity = dict(id=saved['id'], revision=saved['revision'], learner=first)
        blocked = self.cli('study-progress', dict(identity, module='quiz', answer=0), ok=False)
        self.assertEqual(blocked['reason'], 'STUDY_PREREQUISITE_INCOMPLETE')
        for key in ('section-1', 'explain', 'exercise'):
            self.cli('study-progress', dict(identity, module=key, complete=True, note='Owned local activity'))
        wrong = self.cli('study-progress', dict(identity, module='quiz', answer=1))
        self.assertFalse(wrong['progress']['quiz']['correct'])
        self.assertFalse(wrong['progress']['quiz']['complete'])
        self.assertEqual(wrong['progress']['quiz']['feedback'], body['modules'][-1]['quiz']['explanation'])
        right = self.cli('study-progress', dict(identity, module='quiz', answer=0))
        self.assertTrue(right['progress']['quiz']['correct'])
        self.assertTrue(right['progress']['quiz']['complete'])
        resumed = self.cli('study-open', identity)
        self.assertEqual(resumed['resume_module'], 'quiz')
        self.assertEqual(resumed['progress'], right['progress'])
        self.assertEqual(self.cli('study-open', dict(identity, learner=second))['progress'], {})
        body['title'] = 'Revised CLI course'
        revision = self.cli('study-save', dict(material=body, id=saved['id'], expected_revision=saved['revision']))
        self.assertNotEqual(revision['revision'], saved['revision'])
        self.assertEqual(self.cli('study-open', dict(id=saved['id'], learner=first))['progress'], {})
        old = self.cli('study-open', identity)
        self.assertTrue(old['historical'])
        self.assertTrue(old['progress']['quiz']['complete'])
        self.assertEqual(self.source.read_text(encoding='utf-8'), self.raw)


if __name__ == '__main__':
    unittest.main()
