"""Bounded regression proofs for the frozen Study R1--R8 review findings."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from backend import knowledge_atlas as atlas, knowledge_study as study
from tests import test_knowledge_study as fixtures
from tests import test_knowledge_study_cli as cli_fixture
from tests import test_knowledge_study_ui as ui_fixture
from tests.test_knowledge_reader import variant
from PySide6.QtCore import Qt
from PySide6.QtQml import QQmlExpression
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

SCRATCH_CHECKS = []


def finish_scratch(test, cleanup):
    owned = test.base
    outer = test.outer.name
    measurement = {}
    try:
        measurement = test.budget.check_budget()
    finally:
        try:
            cleanup(test)
        finally:
            measurement.update(owned_removed=not owned.exists(), outer_removed=not Path(outer).exists())
            SCRATCH_CHECKS.append(measurement)
    test.assertTrue(measurement['owned_removed'])
    test.assertTrue(measurement['outer_removed'])


class StudyCorrectionTests(unittest.TestCase):
    setUp = fixtures.StudyTests.setUp
    cli = cli_fixture.StudyCliTests.cli

    def tearDown(self):
        finish_scratch(self, fixtures.StudyTests.tearDown)

    def imported(self, text, name):
        path = self.base / name
        path.write_text(text, encoding='utf-8', newline='')
        imported = atlas.import_paths([str(path)], root=self.store)['results'][0]
        page = atlas.source_page(imported['source_id'], 1, revision=imported['source_revision'], root=self.store)
        return dict(source_id=page['source_id'], revision=page['revision'], page=1), page['text']

    def body(self, citation=None):
        return study.draft([citation or self.citation], title='Correction course', audience='Local learners',
                           level='One', subject='Exact source', root=self.store)

    def test_source_return_bounds_and_second_unicode_occurrence_through_cli(self):
        for size in (2000, 2001, 4000):
            with self.subTest(size=size):
                identity, text = self.imported('🧭' + 'a' * (size - 1), 'span-' + str(size) + '.md')
                citation = dict(identity, start=0, end=len(text), quote=text)
                drafted = self.cli('study-draft', dict(sources=[citation], title='Bounds', audience='Local',
                    level='One', subject='Unicode', template='OVERVIEW'))
                self.assertEqual(drafted['status'], 'STUDY_DRAFT')
                opened = self.cli('study-source', dict(source=drafted['material']['sources'][0]))['source']
                self.assertEqual(opened['citation_span'], dict(start=0, end=size, quote=text))
                self.assertEqual(opened['selection_coverage'], 'FULL' if size <= 2000 else 'PREFIX')
                self.assertEqual(opened['selection'], dict(start=0, end=min(size, 2000), quote=text[:2000]))
                exact = atlas.source_page(identity['source_id'], 1, revision=identity['revision'],
                                          selection=opened['selection'], root=self.store)
                self.assertEqual(exact['status'], 'PAGE_TEXT', exact)
                self.assertEqual(exact['selection']['quote'], text[:2000])
        quote = 'Repeated exact passage.'
        identity, text = self.imported('🧭 ' + quote + '\n' + 'x' * 2010 + '\n' + quote, 'occurrence.md')
        second = text.rfind(quote)
        citation = dict(identity, start=second, end=second + len(quote), quote=quote)
        saved = self.cli('study-save', dict(material=self.body(citation)))
        opened = self.cli('study-source', dict(source=saved['material']['sources'][0]))['source']
        self.assertEqual(opened['selection']['start'], second)
        self.assertEqual(opened['selection']['end'], second + len(quote))
        ambiguous = self.cli('study-source', dict(source=dict(identity, quote=quote)), ok=False)
        self.assertIn('SPAN_REQUIRED', ambiguous['reason'])
        for bad in (dict(citation, start=second - 1), dict(citation, end=second + len(quote) - 1),
                    dict(citation, start=False), dict(citation, end=1.5)):
            result = study.command('study-source', dict(source=bad), root=self.store)
            self.assertEqual(result['status'], 'ERROR')
        unique = self.cli('study-source', dict(source=self.citation))['source']
        self.assertEqual(unique['citation_span']['quote'], self.page_text)
        self.assertEqual(unique['selection']['start'], 0)

    def test_progress_requires_exact_nonempty_revision_before_any_mutation(self):
        saved = study.save(self.body(), root=self.store)
        learner = study.add_learner('Revision participant', root=self.store)['id']
        payload = dict(id=saved['id'], learner=learner, module='section-1', complete=True)
        def count():
            with atlas._db(self.store) as db:
                return db.execute('SELECT count(*) FROM study_progress').fetchone()[0]
        before = count()
        for revision in (None, '', False, 0, [], {}, 'not-retained'):
            with self.subTest(revision=revision):
                result = study.command('study-progress', dict(payload, revision=revision), root=self.store)
                self.assertEqual(result['status'], 'ERROR', result)
                self.assertEqual(count(), before)
        for revision in (None, '', False, 0):
            self.cli('study-progress', dict(payload, revision=revision), ok=False)
            self.assertEqual(count(), before)
        self.cli('study-progress', payload, ok=False)
        self.assertEqual(count(), before)
        valid = self.cli('study-progress', dict(payload, revision=saved['revision']))
        self.assertEqual(valid['revision'], saved['revision'])
        self.assertTrue(valid['progress']['section-1']['complete'])
        self.assertEqual(count(), before + 1)

    def test_card_self_assessment_and_head_export_return_resolved_revision(self):
        body = self.body()
        card = deepcopy(body['modules'][0])
        card.update(key='retained-card', title='Source card', kind='CARD', requires=['section-1'],
                    quiz=None, card=dict(front='What does the source compute?', back='2 + 3 = 5', hint='Read the code.'))
        body['modules'].append(card)
        saved = self.cli('study-save', dict(material=body))
        learner = self.cli('study-learner', dict(label='Card participant'))['id']
        scope = dict(id=saved['id'], revision=saved['revision'], learner=learner)
        blocked = self.cli('study-progress', dict(scope, module=card['key'], answer='RECALLED'), ok=False)
        self.assertIn('PREREQUISITE', blocked['reason'])
        self.cli('study-progress', dict(scope, module='section-1', complete=True))
        for answer in ('REVEALED', 'AGAIN', 'RECALLED'):
            updated = self.cli('study-progress', dict(scope, module=card['key'], answer=answer))
            activity = updated['progress'][card['key']]
            self.assertEqual(activity['answer'], answer)
            self.assertIsNone(activity['correct'])
            self.assertEqual(activity['complete'], answer == 'RECALLED')
        body['title'] = 'Actual HEAD course'
        head = self.cli('study-save', dict(material=body, id=saved['id'], expected_revision=saved['revision']))
        exported = self.cli('study-markdown', dict(id=saved['id']))
        self.assertEqual(exported['revision'], head['revision'])
        self.assertIn('# Actual HEAD course', exported['text'])
        self.assertIn(card['card']['front'], exported['text'])
        self.assertIn(card['card']['back'], exported['text'])
        historical = self.cli('study-markdown', dict(id=saved['id'], revision=saved['revision']))
        self.assertEqual(historical['revision'], saved['revision'])
        self.assertIn('# Correction course', historical['text'])
        self.assertEqual(self.cli('study-open', dict(id=saved['id'], learner=learner))['progress'], {})
        self.assertTrue(self.cli('study-open', scope)['progress'][card['key']]['complete'])


class StudyCorrectionQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    setUp = ui_fixture.StudyUiTests.setUp
    wait = ui_fixture.StudyUiTests.wait
    view = ui_fixture.StudyUiTests.view
    control = ui_fixture.StudyUiTests.control
    reveal = ui_fixture.StudyUiTests.reveal
    click = ui_fixture.StudyUiTests.click
    text = ui_fixture.StudyUiTests.text
    combo = ui_fixture.StudyUiTests.combo
    settled = ui_fixture.StudyUiTests.settled
    start_draft = ui_fixture.StudyUiTests.start_draft
    imported = StudyCorrectionTests.imported

    def tearDown(self):
        finish_scratch(self, ui_fixture.StudyUiTests.tearDown)

    def source_button(self, view):
        def walk(node):
            yield node
            for child in node.childItems():
                yield from walk(child)
        rows = [node for node in walk(view.contentItem()) if node.property('text') == 'Källpassage 1 · sida 1'
                and node.metaObject().indexOfSignal('clicked()') >= 0]
        self.assertEqual(len(rows), 1)
        rows[0].setObjectName('ownedCorrectionSource')
        return rows[0]

    def test_actual_qt_second_occurrence_retains_selected_unicode_offsets(self):
        quote = 'Repeated exact passage.'
        identity, text = self.imported('🧭 ' + quote + '\n' + 'x' * 2010 + '\n' + quote, 'ui-occurrence.md')
        self.citation = dict(identity, quote=quote)
        self.page_text = quote
        view, surface, host, warnings = self.view()
        source_text = self.control(view, 'knowledgeSourceText')
        second = text.rfind(quote)
        utf16_start = len(text[:second].encode('utf-16-le')) // 2
        source_text.select(utf16_start, utf16_start + len(quote))
        self.app.processEvents()
        candidate = variant(surface.studySourceCandidate())
        self.assertEqual((candidate['start'], candidate['end'], candidate['quote']),
                         (second, second + len(quote), quote))
        panel = self.start_draft(view, surface)
        citation = variant(panel.property('material'))['sources'][0]
        self.assertEqual((citation['start'], citation['end']), (second, second + len(quote)))
        self.source_button(view)
        self.click(view, 'ownedCorrectionSource')
        self.settled(panel)
        self.wait(lambda: not surface.property('pageBusy'))
        selected = variant(surface.property('pageView'))['selection']
        self.assertEqual((selected['start'], selected['end'], selected['quote']),
                         (second, second + len(quote), quote))
        self.assertEqual(warnings, [])

    def test_actual_qt_4000_unicode_quote_returns_explicit_reader_prefix(self):
        identity, text = self.imported('🧭' + 'a' * 3999, 'ui-full-4000.md')
        self.citation = dict(identity, quote=text)
        self.page_text = text
        view, surface, host, warnings = self.view()
        panel = self.start_draft(view, surface)
        self.assertEqual(len(variant(panel.property('sources'))[0]['quote']), 4000)
        self.source_button(view)
        self.click(view, 'ownedCorrectionSource')
        self.settled(panel)
        self.wait(lambda: not surface.property('pageBusy'))
        page = variant(surface.property('pageView'))
        self.assertIn(page['status'], ('TEXT_READY', 'PAGE_READY'))
        self.assertEqual(page['selection']['quote'], text[:2000])
        self.assertEqual((page['selection']['start'], page['selection']['end']), (0, 2000))
        self.assertEqual(page['study_citation_span'], dict(start=0, end=4000, quote=text))
        self.assertIn('Början av det långa citatet är markerad', surface.property('notice'))
        self.assertEqual(warnings, [])

    def assert_plain_combo(self, view, name, literal):
        def render_format(node):
            # PySide cannot convert QQuickText::TextFormat directly on this
            # installed Qt. Inspect the same live value inside its QML scope.
            expression = QQmlExpression(view.engine().rootContext(), node, 'Number(textFormat)')
            value, undefined = expression.evaluate()
            self.assertFalse(expression.hasError(), expression.error().toString())
            self.assertFalse(undefined)
            return value
        control = self.control(view, name)
        content = control.property('contentItem')
        self.assertEqual(content.property('text'), literal)
        if not content.inherits('QQuickTextInput'):
            self.assertEqual(render_format(content), Qt.TextFormat.PlainText.value)
        self.click(view, name)
        def walk(node):
            yield node
            for child in node.childItems():
                yield from walk(child)
        rendered = [node for node in walk(view.contentItem()) if node.property('text') == literal
                    and node.metaObject().indexOfProperty('textFormat') >= 0]
        self.assertGreaterEqual(len(rendered), 2)
        for node in rendered:
            self.assertEqual(render_format(node), Qt.TextFormat.PlainText.value)
        QTest.keyClick(view, Qt.Key_Escape)
        self.app.processEvents()

    def test_actual_qt_card_history_active_learner_busy_fence_and_plain_text(self):
        view, surface, host, warnings = self.view()
        panel = self.start_draft(view, surface)
        # Existing static buttons retain their default; authored titles below
        # use the actual study control's explicit plain-text renderer.
        self.assertEqual(self.control(view, 'knowledgeStudyGenerate').property('textFormat'), Qt.TextFormat.AutoText.value)
        title = '<b>Literal course</b>'
        module_title = '<i>Literal source card</i>'
        first_label = '<b>Participant A</b>'
        second_label = '<i>Participant B</i>'
        self.text(view, 'knowledgeStudyTitle', title)
        self.combo(view, 'knowledgeStudyKind', 4)
        self.text(view, 'knowledgeStudyModuleTitle', module_title)
        self.text(view, 'knowledgeStudyCardFront', 'Which value does the source compute?')
        self.text(view, 'knowledgeStudyCardBack', '2 + 3 = 5')
        self.text(view, 'knowledgeStudyCardHint', 'Read the original code.')
        self.click(view, 'knowledgeStudySave')
        self.settled(panel)
        saved = variant(panel.property('record'))
        self.assertEqual(saved['material']['modules'][0]['kind'], 'CARD')
        card_key = saved['material']['modules'][0]['key']
        module_button = self.control(view, 'knowledgeStudyModule0')
        self.assertEqual(module_button.property('textFormat'), Qt.TextFormat.PlainText.value)
        rendered_titles = [child for child in module_button.childItems()
                           if child.property('text') == module_button.property('text')]
        self.assertTrue(rendered_titles)
        for child in rendered_titles:
            self.assertEqual(child.property('textFormat'), Qt.TextFormat.PlainText.value)
        self.text(view, 'knowledgeStudyLearnerLabel', first_label)
        self.click(view, 'knowledgeStudyLearnerAdd')
        self.settled(panel)
        first_id = panel.property('learnerID')
        def assert_visible_owner():
            learner = self.control(view, 'knowledgeStudyLearnerChoice')
            rows = variant(learner.property('model'))
            index = learner.property('currentIndex')
            self.assertGreaterEqual(index, 0)
            self.assertEqual(rows[index]['id'], panel.property('learnerID'))
            self.assertEqual(variant(panel.property('record'))['learner'], panel.property('learnerID'))
            self.assertEqual(learner.property('currentText'), rows[index]['label'])
        assert_visible_owner()
        self.assert_plain_combo(view, 'knowledgeStudyLearnerChoice', first_label)

        self.assert_plain_combo(view, 'knowledgeStudyLibraryChoice', title)
        face, _ = self.reveal(view, 'knowledgeStudyCardFace')
        self.assertIn('Which value', face.property('text'))
        self.click(view, 'knowledgeStudyCardReveal')
        self.settled(panel)
        face, _ = self.reveal(view, 'knowledgeStudyCardFace')
        self.assertIn('2 + 3 = 5', face.property('text'))
        self.click(view, 'knowledgeStudyCardAgain')
        self.settled(panel)
        activity = variant(panel.property('record'))['progress'][card_key]
        self.assertEqual(activity['answer'], 'AGAIN')
        self.assertIsNone(activity['correct'])
        self.assertFalse(activity['complete'])
        self.click(view, 'knowledgeStudyCardReveal')
        self.settled(panel)
        self.click(view, 'knowledgeStudyCardRecall')
        self.settled(panel)
        self.assertTrue(variant(panel.property('record'))['progress'][card_key]['complete'])
        self.text(view, 'knowledgeStudyTitle', '<b>New literal revision</b>')
        self.click(view, 'knowledgeStudySave')
        self.settled(panel)
        head = variant(panel.property('record'))
        self.assertNotEqual(head['revision'], saved['revision'])
        self.assertEqual(head['progress'], {})
        revisions = self.control(view, 'knowledgeStudyRevisionChoice')
        model = variant(revisions.property('model'))
        old_index = next(i for i, row in enumerate(model) if row['revision'] == saved['revision'])
        entered, release = threading.Event(), threading.Event()
        original_command = study.command
        def delayed(op, payload, **kwargs):
            if op == 'study-open':
                entered.set()
                if not release.wait(5):
                    raise RuntimeError('Owned delayed study response exceeded bounded release')
            return original_command(op, payload, **kwargs)
        with patch.object(study, 'command', side_effect=delayed):
            try:
                self.combo(view, 'knowledgeStudyRevisionChoice', old_index)
                self.wait(lambda: entered.is_set())
                self.assertTrue(panel.property('busy'))
                for name in ('knowledgeStudyLearnerChoice', 'knowledgeStudyRevisionChoice',
                             'knowledgeStudyModule0', 'knowledgeStudySave'):
                    self.assertFalse(self.control(view, name).property('enabled'), name)
                self.assertEqual(panel.property('learnerID'), first_id)
            finally:
                release.set()
            self.settled(panel)
        old = variant(panel.property('record'))
        self.assertEqual(old['revision'], saved['revision'])
        self.assertTrue(old['historical'])
        self.assertTrue(old['progress'][card_key]['complete'])
        assert_visible_owner()
        self.assert_plain_combo(view, 'knowledgeStudyLearnerChoice', first_label)
        self.text(view, 'knowledgeStudyLearnerLabel', second_label)
        self.click(view, 'knowledgeStudyLearnerAdd')
        self.settled(panel)
        second_id = panel.property('learnerID')
        self.assertNotEqual(first_id, second_id)
        second = variant(panel.property('record'))
        self.assertEqual((second['learner'], second['revision']), (second_id, saved['revision']))
        self.assertEqual(second['progress'], {})
        assert_visible_owner()
        self.assert_plain_combo(view, 'knowledgeStudyLearnerChoice', second_label)
        self.combo(view, 'knowledgeStudyLearnerChoice', 0)
        self.settled(panel)
        self.assertEqual(variant(panel.property('record'))['learner'], first_id)
        self.assertTrue(variant(panel.property('record'))['progress'][card_key]['complete'])
        assert_visible_owner()
        self.assert_plain_combo(view, 'knowledgeStudyLearnerChoice', first_label)
        self.assertEqual(self.source.read_text(encoding='utf-8'), self.raw)
        self.assertEqual(warnings, [])


    def test_refused_revision_switch_keeps_actual_head_selected_and_quiz_popup_is_plain(self):
        view,surface,host,warnings=self.view();panel=self.start_draft(view,surface)
        self.click(view,'knowledgeStudySave');self.settled(panel)
        original=variant(panel.property('record'))
        self.combo(view,'knowledgeStudyKind',2)
        literal='<b>Literal answer A</b>'
        self.text(view,'knowledgeStudyQuestion','Which authored answer?')
        self.text(view,'knowledgeStudyChoices',literal+'\nLiteral answer B')
        self.text(view,'knowledgeStudyExplanation','Check the retained source before accepting the authored answer.')
        self.click(view,'knowledgeStudySave');self.settled(panel)
        head=variant(panel.property('record'));self.assertNotEqual(head['revision'],original['revision'])
        editor=self.control(view,'knowledgeStudyMarkdown');edited=editor.property('text')+'\nUnsaved edit remains.'
        self.text(view,'knowledgeStudyMarkdown',edited)
        control=self.control(view,'knowledgeStudyRevisionChoice');rows=variant(control.property('model'))
        old_index=next(i for i,row in enumerate(rows) if row['revision']==original['revision'])
        self.click(view,'knowledgeStudyRevisionChoice');QTest.keyClick(view,Qt.Key_Home)
        for _ in range(old_index):QTest.keyClick(view,Qt.Key_Down)
        QTest.keyClick(view,Qt.Key_Return);self.app.processEvents()
        current=variant(panel.property('record'));self.assertEqual(current['revision'],head['revision'])
        self.assertEqual(rows[control.property('currentIndex')]['revision'],head['revision'])
        self.assertEqual(editor.property('text'),edited);self.assertFalse(panel.property('busy'))
        self.assertIn('Spara redigeringen',panel.property('notice'))
        self.text(view,'knowledgeStudyMarkdown',head['material']['modules'][0]['markdown'])
        self.assert_plain_combo(view,'knowledgeStudyAnswer',literal)
        self.assertEqual(warnings,[])

if __name__ == '__main__':
    unittest.main()
