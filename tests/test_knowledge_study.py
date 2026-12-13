"""Local draft/revision/course data invariants; product UI integration follows."""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import json,sys,tempfile,unittest
from unittest.mock import patch
from backend import knowledge_atlas as atlas,knowledge_study as study
from backend.test_artifact_budget import ArtifactBudget


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.outer=tempfile.TemporaryDirectory(prefix='gg-study-');self.budget=ArtifactBudget(Path(self.outer.name));self.budget.__enter__()
        self.base=self.budget.path;self.store=self.base/'atlas';self.source=self.base/'lesson.md'
        self.raw='# Exact lesson\n\n```python\nresult = 2 + 3\n```\n\n| Value | Meaning |\n|---|---|\n| 5 | sum |\n'
        self.source.write_text(self.raw,encoding='utf-8');item=atlas.import_paths([str(self.source)],root=self.store)['results'][0]
        self.page_text=atlas.source_page(item['source_id'],1,revision=item['source_revision'],root=self.store)['text']
        self.citation=dict(source_id=item['source_id'],revision=item['source_revision'],page=1,quote=self.page_text)
    def tearDown(self):
        try:self.budget.check_budget()
        finally:
            try:self.budget.__exit__(*sys.exc_info())
            finally:self.outer.cleanup()
    def draft(self,**kwargs):
        return study.draft([self.citation],title='Own course',audience='New learners',level='Introductory',subject='Addition',instructions='Preserve source examples',root=self.store,**kwargs)
    def save(self,**kwargs):return study.save(self.draft(),root=self.store,**kwargs)
    def test_three_templates_preserve_parameters_code_tables_and_exact_citations(self):
        for template in study.TEMPLATES:
            draft=self.draft(template=template);saved=study.save(draft,root=self.store)
            self.assertIn(self.page_text,saved['material']['modules'][0]['markdown'])
            self.assertEqual(saved['material']['audience'],'New learners')
            exported=study.markdown(saved['id'],saved['revision'],root=self.store)
            self.assertIn(self.page_text,exported['text']);self.assertIn('Structure: '+' / '.join(study.TEMPLATES[template]),exported['text'])
            self.assertEqual(saved['source_states'][0]['state'],'CURRENT')
    def test_revisions_keep_originals_and_history_no_title_merge_rollback_or_stale_edit(self):
        original=self.save();duplicate=self.save();self.assertNotEqual(original['id'],duplicate['id'])
        changed=deepcopy(original['material']);changed['modules'][0]['markdown']='Authored explanation\n'+self.raw
        nextone=study.save(changed,material=original['id'],expected_revision=original['revision'],root=self.store)
        with self.assertRaisesRegex(ValueError,'REVISION_CHANGED'):study.save(changed,material=original['id'],expected_revision=original['revision'],root=self.store)
        old=study.open_material(original['id'],revision=original['revision'],root=self.store);self.assertTrue(old['historical'])
        rollback=study.save(original['material'],material=original['id'],expected_revision=nextone['revision'],root=self.store)
        self.assertNotEqual(rollback['revision'],original['revision']);self.assertFalse(rollback['historical']);self.assertEqual(len(rollback['history']),3)
        again=study.save(rollback['material'],material=rollback['id'],expected_revision=rollback['revision'],root=self.store)
        self.assertEqual(again['revision'],rollback['revision']);self.assertEqual(len(again['history']),3)
    def test_two_learners_offline_progress_prerequisites_quiz_and_retained_old_revision(self):
        body=self.draft();body['modules'].append(dict(key='quiz',title='Check retained sum',kind='QUIZ',markdown='Use the cited sum.',sources=[0],requires=['section-1'],quiz=dict(question='What is2+3?',choices=['5','6'],answer=0,explanation='The retained source evaluates2+3 as5.')))
        saved=study.save(body,root=self.store);a=study.add_learner('Participant A',root=self.store)['id'];b=study.add_learner('Participant B',root=self.store)['id']
        with self.assertRaisesRegex(ValueError,'PREREQUISITE_INCOMPLETE'):study.record_progress(saved['id'],saved['revision'],a,'quiz',answer=0,root=self.store)
        study.record_progress(saved['id'],saved['revision'],a,'section-1',complete=True,note='Read local source',root=self.store)
        wrong=study.record_progress(saved['id'],saved['revision'],a,'quiz',answer=1,root=self.store);self.assertFalse(wrong['progress']['quiz']['complete'])
        right=study.record_progress(saved['id'],saved['revision'],a,'quiz',answer=0,root=self.store);self.assertTrue(right['progress']['quiz']['complete'])
        other=study.open_material(saved['id'],revision=saved['revision'],learner=b,root=self.store);self.assertEqual(other['progress'],{})
        body['title']='Revised course';updated=study.save(body,material=saved['id'],expected_revision=saved['revision'],root=self.store)
        self.assertEqual(study.open_material(updated['id'],learner=a,root=self.store)['progress'],{})
        old=study.open_material(saved['id'],revision=saved['revision'],learner=a,root=self.store);self.assertTrue(old['progress']['quiz']['complete'])
        self.assertEqual((self.source.read_text(encoding='utf-8'),old['model_calls'],old['network_requests']),(self.raw,0,0))
    def test_changed_source_keeps_exact_retained_passage_and_marks_historical(self):
        saved=self.save();self.source.write_text('# A different lesson\n',encoding='utf-8');atlas.import_paths([str(self.source)],root=self.store)
        self.source.unlink();reopened=study.open_material(saved['id'],revision=saved['revision'],root=self.store)
        self.assertEqual(reopened['source_states'][0]['state'],'HISTORICAL');self.assertEqual(reopened['material']['sources'][0]['quote'],self.page_text)
        self.assertEqual(atlas.source_page(self.citation['source_id'],1,revision=self.citation['revision'],root=self.store)['text'],self.page_text)
    def test_forged_source_missing_quote_bad_prerequisites_and_unsupported_schema_reject_atomically(self):
        before=len(study.library(root=self.store)['items'])
        for mutate in (lambda b:b.update(schema='unknown'),lambda b:b['sources'][0].update(quote='Invented original'),lambda b:b['modules'][0].update(requires=['not-yet-defined']),lambda b:b['modules'][0].update(sources=[9])):
            body=self.draft();mutate(body)
            with self.assertRaises(ValueError):study.save(body,root=self.store)
        self.assertEqual(len(study.library(root=self.store)['items']),before)
    def test_normal_command_dispatch_explicit_generation_and_missing_learner(self):
        saved=self.save();self.assertEqual(study.command('study-library',{},root=self.store)['status'],'STUDY_LIBRARY')
        self.assertEqual(study.command('study-open',dict(id=saved['id'],revision=saved['revision']),root=self.store)['material'],saved['material'])
        self.assertEqual(study.command('study-progress',dict(id=saved['id'],revision=saved['revision'],learner='absent',module='section-1',complete=True),root=self.store)['reason'],'STUDY_LEARNER_NOT_FOUND')
    def test_library_limit_keeps_every_saved_identity_accessible_and_allows_existing_revision(self):
        with patch.object(study,'MAX_MATERIALS',1):
            first=self.save()
            with self.assertRaisesRegex(ValueError,'LIBRARY_LIMIT'):self.save()
            changed=deepcopy(first['material']);changed['title']='Explicit revision at full library'
            updated=study.save(changed,material=first['id'],expected_revision=first['revision'],root=self.store)
            self.assertEqual(len(study.library(root=self.store)['items']),1)
            self.assertEqual(study.open_material(first['id'],revision=first['revision'],root=self.store)['material']['title'],'Own course')
            self.assertEqual(len(updated['history']),2)
    def test_source_open_uses_exact_retained_span_and_derived_title_not_client_label(self):
        reference=dict(self.citation,quote='result = 2 + 3',source_title='Forged client label')
        result=study.command('study-source',dict(source=reference),root=self.store)
        self.assertEqual(result['status'],'STUDY_SOURCE')
        source=result['source'];self.assertNotEqual(source['source_title'],'Forged client label')
        selection=source['selection'];self.assertEqual(self.page_text[selection['start']:selection['end']],reference['quote'])
        reference['quote']='Invented quotation'
        self.assertEqual(study.command('study-source',dict(source=reference),root=self.store)['reason'],'STUDY_QUOTE_NOT_ON_PAGE')


if __name__=='__main__':unittest.main()
