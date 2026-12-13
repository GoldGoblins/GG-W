"""Owned actual Qt KnowledgeSurface study controls; no application/global input."""
from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import time
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, QUrl, Qt
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from backend import knowledge_study as study
from tests import test_knowledge_reader as reader
from tests import test_knowledge_study as fixtures

PROJECT = Path(__file__).resolve().parents[1]


class StudyUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        fixtures.StudyTests.setUp(self)
        self.views = []
        self.hosts = []
        self.last_click_name = ''

    def tearDown(self):
        try:
            import shiboken6
            for view in self.views:
                view.close()
                view.setSource(QUrl())
                view.engine().clearComponentCache()
                shiboken6.delete(view)
            for host in self.hosts:
                host.bridge.shutdown()
            self.app.processEvents()
            QTest.qWait(40)
            gc.collect()
        finally:
            fixtures.StudyTests.tearDown(self)

    def wait(self, predicate, timeout=9000):
        deadline = time.monotonic() + timeout / 1000
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            QTest.qWait(10)
        self.fail('Owned study Qt view/worker did not reach expected bounded state')

    def view(self, width=1280):
        host = reader.Host(self.store)
        self.hosts.append(host)
        view = QQuickView()
        self.views.append(view)
        warnings = []
        view.engine().warnings.connect(lambda values: warnings.extend(value.toString() for value in values))
        view.setResizeMode(QQuickView.SizeRootObjectToView)
        view.setSource(QUrl.fromLocalFile(str(PROJECT / 'qml/components/KnowledgeSurface.qml')))
        self.assertEqual(view.status(), QQuickView.Ready, [error.toString() for error in view.errors()])
        surface = view.rootObject()
        surface.setProperty('surfaceHost', host)
        view.resize(width, 800)
        view.show()
        self.app.processEvents()
        surface.selectNodeRevision(self.citation['source_id'], True, 1, self.citation['revision'], None)
        self.wait(lambda: not surface.property('pageBusy') and reader.variant(surface.property('pageView')))
        return view, surface, host, warnings

    def control(self, view, name):
        found = view.rootObject().findChild(QObject, name)
        if found is None:
            found = reader.item(view.contentItem(), name)
        self.assertIsNotNone(found, name)
        return found

    def reveal(self, view, name):
        target = self.control(view, name)
        self.assertTrue(target.property('enabled'), name + ' disabled')
        self.assertTrue(target.property('visible'), name + ' hidden')
        # Scroll each owned ancestor Flickable so the actual QTest click is in
        # its clipping viewport, including the 520px study panel case.
        for _ in range(3):
            ancestor = target.parentItem()
            while ancestor is not None:
                content_y = ancestor.property('contentY')
                content_height = ancestor.property('contentHeight')
                if isinstance(content_y, (int, float)) and isinstance(content_height, (int, float)):
                    point = target.mapToScene(QPointF(target.width() / 2, target.height() / 2))
                    middle = ancestor.mapToScene(QPointF(ancestor.width() / 2, ancestor.height() / 2))
                    ancestor.setProperty('contentY', max(0, min(content_height - ancestor.height(), content_y + point.y() - middle.y())))
                    self.app.processEvents()
                ancestor = ancestor.parentItem()
            # Text wrapping, participant/module reload and a changed notice
            # relayout on subsequent owned Qt frames. Three passes are bounded.
            QTest.qWait(25)
        point = target.mapToScene(QPointF(target.width() / 2, target.height() / 2))
        self.assertTrue(0 <= point.x() < view.width() and 0 <= point.y() < view.height(),
                        name + ' click outside owned view: ' + str((point.x(), point.y())))
        ancestor = target.parentItem()
        while ancestor is not None:
            if ancestor.property('clip'):
                local = ancestor.mapFromScene(point)
                self.assertTrue(0 <= local.x() <= ancestor.width() and 0 <= local.y() <= ancestor.height(),
                                name + ' click clipped by owned ancestor')
            ancestor = ancestor.parentItem()
        return target, point

    def click(self, view, name):
        # A second immediate MouseArea click can become doubleClicked instead
        # of clicked. Correction/retry interactions are separate user clicks.
        if name == self.last_click_name:
            QTest.qWait(self.app.doubleClickInterval() + 1)
        target, point = self.reveal(view, name)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point.toPoint(), 1)
        self.last_click_name = name
        self.app.processEvents()
        QTest.qWait(15)
        return target

    def text(self, view, name, value):
        self.control(view, name).setProperty('text', value)
        self.app.processEvents()

    def combo(self, view, name, index):
        control = self.click(view, name)
        QTest.keyClick(view, Qt.Key_Home)
        for _ in range(index):
            QTest.keyClick(view, Qt.Key_Down)
        QTest.keyClick(view, Qt.Key_Return)
        self.app.processEvents()
        self.assertEqual(control.property('currentIndex'), index, name)

    def settled(self, panel):
        self.wait(lambda: not panel.property('busy'))
        self.budget.check_budget()

    def start_draft(self, view, surface):
        self.click(view, 'knowledgeStudyOpen')
        panel = self.control(view, 'knowledgeStudyDialog')
        self.wait(lambda: panel.property('visible'))
        self.click(view, 'knowledgeStudyAddSource')
        self.assertEqual(len(reader.variant(panel.property('sources'))), 1)
        for name, value in [('Title', 'Owned editable course'), ('Audience', 'Local learners'),
                            ('Level', 'Introductory'), ('Subject', 'Addition'),
                            ('Instructions', 'Preserve the exact code and table.')]:
            self.text(view, 'knowledgeStudy' + name, value)
        self.combo(view, 'knowledgeStudyStructure', 2)
        self.click(view, 'knowledgeStudyGenerate')
        self.settled(panel)
        body = reader.variant(panel.property('material'))
        self.assertIsInstance(body, dict, panel.property('notice'))
        self.assertEqual(body['template'], 'WORKED_STEPS')
        self.assertIn(self.page_text, body['modules'][0]['markdown'])
        return panel

    def test_actual_study_dialog_width_and_ordinary_scroll_for_guide_quiz_card(self):
        from PySide6.QtGui import QFont, QFontDatabase
        if os.name == 'nt':
            fonts = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts'
            for name in ('consola.ttf', 'consolab.ttf', 'consolai.ttf', 'consolaz.ttf', 'seguisym.ttf'):
                self.assertGreaterEqual(QFontDatabase.addApplicationFont(str(fonts / name)), 0)
            QFont.insertSubstitution('monospace', 'Consolas')
            self.app.setFont(QFont('Consolas'))
        view, surface, host, warnings = self.view(1707)
        view.resize(1707, 912); view.requestActivate(); QTest.qWait(30)

        def bounds(item):
            point = item.mapToScene(QPointF())
            return QRectF(point.x(), point.y(), item.width(), item.height())

        def fully_visible(item):
            original = bounds(item)
            visible = original.intersected(QRectF(0, 0, view.width(), view.height()))
            ancestor = item.parentItem()
            while ancestor is not None:
                if ancestor.clip(): visible = visible.intersected(bounds(ancestor))
                ancestor = ancestor.parentItem()
            return item.isVisible() and original.width() > 0 and original.height() > 0 and visible.contains(original)

        def pointer_click(item):
            self.assertTrue(fully_visible(item), item.objectName())
            self.assertTrue(item.property('enabled'), item.objectName()+' disabled')
            point = bounds(item).center().toPoint()
            QTest.mouseMove(view, point, 10)
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
            self.app.processEvents(); QTest.qWait(30)

        pointer_click(self.control(view, 'knowledgeStudyOpen'))
        panel = self.control(view, 'knowledgeStudyDialog')
        self.wait(lambda: panel.property('visible'))
        viewport = self.control(view, 'knowledgeStudyViewport')
        bar = self.control(view, 'knowledgeStudyVerticalScrollBar')
        flick = viewport.property('contentItem')

        def trough(fraction):
            point = bar.mapToScene(QPointF(bar.width() / 2, max(1, min(bar.height()-1, bar.height()*fraction)))).toPoint()
            QTest.mouseMove(view, point, 10); QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
            self.app.processEvents(); QTest.qWait(30)

        def ordinary_click(name):
            target = self.control(view, name)
            for fraction in (0.001, .125, .25, .375, .5, .625, .75, .875, .999):
                if fully_visible(target): break
                trough(fraction)
            pointer_click(target)

        def choose(index):
            ordinary_click('knowledgeStudyKind')
            QTest.keyClick(view, Qt.Key_Home)
            for _ in range(index): QTest.keyClick(view, Qt.Key_Down)
            QTest.keyClick(view, Qt.Key_Return); self.app.processEvents()
            self.assertEqual(self.control(view, 'knowledgeStudyKind').property('currentIndex'), index)

        pointer_click(self.control(view, 'knowledgeStudyAddSource'))
        for name, value in (('Title', 'Own ordinary-scroll course'), ('Audience', 'Local learners'), ('Level', 'Introductory'), ('Subject', 'Addition')):
            self.text(view, 'knowledgeStudy'+name, value)
        ordinary_click('knowledgeStudyGenerate'); self.settled(panel)
        ordinary_click('knowledgeStudySave'); self.settled(panel)
        self.text(view, 'knowledgeStudyLearnerLabel', 'Own scroll learner')
        ordinary_click('knowledgeStudyLearnerAdd'); self.settled(panel)
        self.layout_measurements = []
        base_names = ['Title', 'Audience', 'Level', 'Subject', 'Instructions', 'Structure', 'ModuleTitle', 'Kind', 'Prerequisites', 'Markdown', 'Save', 'Export', 'LearnerLabel', 'LearnerAdd', 'LearnerChoice', 'LearnerNote', 'Feedback']
        for mode, index, extra in (('GUIDE', 0, ['Progress']), ('QUIZ', 2, ['Question', 'Choices', 'Expected', 'Explanation', 'Answer', 'Progress']), ('CARD', 4, ['CardFront', 'CardBack', 'CardHint', 'CardFace', 'CardReveal', 'CardRecall', 'CardAgain'])):
            if index:
                choose(index)
                if mode == 'QUIZ':
                    for name, value in (('Question', 'What is two plus three?'), ('Choices', 'Five\nSix'), ('Explanation', 'The retained source computes five.')):
                        self.text(view, 'knowledgeStudy'+name, value)
                else:
                    for name, value in (('CardFront', 'Two plus three?'), ('CardBack', 'Five, from the retained source.'), ('CardHint', 'Use the exact source.')):
                        self.text(view, 'knowledgeStudy'+name, value)
                ordinary_click('knowledgeStudySave'); self.settled(panel)
            for window_width in (1707, 674):
                view.resize(window_width, 912); self.app.processEvents(); QTest.qWait(30)
                self.assertAlmostEqual(panel.property('width'), 1100 if window_width == 1707 else 650)
                self.assertAlmostEqual(self.control(view, 'knowledgeStudyTitle').width(), viewport.property('availableWidth'))
                self.assertAlmostEqual(flick.property('contentWidth'), viewport.property('availableWidth'))
                start = bar.mapToItem(viewport, QPointF())
                self.assertAlmostEqual(start.x()+bar.width(), viewport.width())
                self.assertAlmostEqual(start.y(), 0); self.assertAlmostEqual(bar.height(), viewport.height())
                self.assertGreater(bar.z(), flick.z()); self.assertTrue(bar.property('contentItem').isVisible())
                needed = {'knowledgeStudy'+name for name in base_names+extra}; seen = set()
                for fraction in (.001, .125, .25, .375, .5, .625, .75, .875, .999):
                    trough(fraction)
                    seen.update(name for name in needed if fully_visible(self.control(view, name)))
                self.assertEqual(seen, needed, (mode, window_width, sorted(needed-seen)))
                self.assertTrue(bar.property('hovered'))
                self.layout_measurements.append(dict(mode=mode, dialog_width=panel.property('width'), available_width=viewport.property('availableWidth'), content_width=flick.property('contentWidth'), bar=[start.x(),start.y(),bar.width(),bar.height()], fully_seen=sorted(seen)))
            view.resize(1707, 912); self.app.processEvents(); QTest.qWait(30)
        ordinary_click('knowledgeStudyCardReveal')
        ordinary_click('knowledgeStudyCardRecall'); self.settled(panel)
        self.assertIn('kom ihåg', self.control(view, 'knowledgeStudyFeedback').property('text'))
        ordinary_click('knowledgeStudyCardReveal')
        ordinary_click('knowledgeStudyCardAgain'); self.settled(panel)
        self.assertIn('öva igen', self.control(view, 'knowledgeStudyFeedback').property('text'))
        wheel_facts = []
        for window_width in (1707, 674):
            view.resize(window_width, 912); self.app.processEvents(); QTest.qWait(30)
            trough(.001); before = float(flick.property('contentY'))
            pending = [panel.property('contentItem')]; labels = []
            while pending:
                item = pending.pop(); pending.extend(item.childItems())
                if item.property('text') == '1 källpassager valda' and not item.childItems(): labels.append(item)
            self.assertEqual(len(labels), 1)
            self.assertTrue(fully_visible(labels[0]))
            point = bounds(labels[0]).center(); QTest.mouseMove(view, point.toPoint(), 10)
            positions = [before]
            for _ in range(2):
                QTest.wheelEvent(view, point, QPoint(0,-120), QPoint(), Qt.NoModifier, Qt.NoScrollPhase)
                self.app.processEvents(); QTest.qWait(80)
                positions.append(float(flick.property('contentY')))
            self.assertGreater(positions[-1], before, (window_width, positions))
            self.wait(lambda: not flick.property('moving'))
            wheel_facts.append(dict(dialog_width=panel.property('width'), point=[point.x(),point.y()], positions=positions))
        ordinary_click('knowledgeStudyExport'); self.settled(panel)
        self.assertIn(self.page_text, panel.property('markdownExport'))
        QTest.keyClick(view, Qt.Key_Escape); self.app.processEvents()
        self.assertTrue(panel.property('visible'))
        self.assertFalse(self.control(view, 'knowledgeStudyExportText').property('visible'))
        self.assertEqual(self.source.read_text(encoding='utf-8'), self.raw)
        self.assertEqual(warnings, [])
        print('STUDY_LAYOUT_FACTS='+json.dumps(self.layout_measurements))
        print('STUDY_WHEEL_FACTS='+json.dumps(wheel_facts))

    def test_actual_qt_edit_modules_two_learners_feedback_resume_export_and_exact_source(self):
        view, surface, host, warnings = self.view()
        panel = self.start_draft(view, surface)
        self.text(view, 'knowledgeStudyMarkdown', 'Reviewed explanation.\n\n' + self.page_text)
        for kind, label, requires in [(1, 'Explanation', '1'), (3, 'Exercise', '2'), (2, 'Quiz', '3')]:
            self.click(view, 'knowledgeStudyAddModule')
            self.text(view, 'knowledgeStudyModuleTitle', label)
            self.text(view, 'knowledgeStudyMarkdown', label + ' bound to the exact source.')
            self.combo(view, 'knowledgeStudyKind', kind)
            self.text(view, 'knowledgeStudyPrerequisites', requires)
        self.text(view, 'knowledgeStudyQuestion', 'What is 2 + 3?')
        self.text(view, 'knowledgeStudyChoices', '5\n6')
        self.control(view, 'knowledgeStudyExpected').setProperty('value', 1)
        self.text(view, 'knowledgeStudyExplanation', 'The retained source computes 5.')
        self.text(view, 'knowledgeStudyPrerequisites', '0')
        self.click(view, 'knowledgeStudySave')
        self.assertIn('Förkrav', panel.property('notice'))
        self.assertEqual(reader.variant(panel.property('record')), {})
        self.assertFalse(panel.property('busy'))
        self.text(view, 'knowledgeStudyPrerequisites', '3')
        self.click(view, 'knowledgeStudySave')
        self.settled(panel)
        saved = reader.variant(panel.property('record'))
        self.assertIn('id', saved, panel.property('notice'))
        self.assertEqual([module['kind'] for module in saved['material']['modules']],
                         ['GUIDE', 'EXPLANATION', 'EXERCISE', 'QUIZ'])
        self.assertEqual(saved['material']['modules'][-1]['requires'], [saved['material']['modules'][2]['key']])
        self.click(view, 'knowledgeStudyExport')
        self.settled(panel)
        exported = panel.property('markdownExport')
        self.assertIn('Reviewed explanation.', exported)
        rendered_lines = exported.replace('\r\n', '\n')
        self.assertIn('```python\nresult = 2 + 3\n```', rendered_lines)
        self.assertIn('| Value | Meaning |\n|---|---|\n| 5 | sum |', rendered_lines)
        # Close only the owned export popup, then continue through the controls.
        export_text = self.control(view, 'knowledgeStudyExportText')
        popup = export_text.parent()
        while popup is not None and not hasattr(popup, 'close'):
            popup = popup.parent()
        self.assertIsNotNone(popup)
        popup.close()
        self.app.processEvents()
        self.text(view, 'knowledgeStudyLearnerLabel', 'Participant A')
        self.click(view, 'knowledgeStudyLearnerAdd')
        self.settled(panel)
        first_learner = panel.property('learnerID')
        self.click(view, 'knowledgeStudyModule3')
        self.assertEqual(reader.variant(panel.property('material')), reader.variant(panel.property('record'))['material'])
        original_markdown = self.control(view, 'knowledgeStudyMarkdown').property('text')
        self.text(view, 'knowledgeStudyMarkdown', original_markdown + '\nUnsaved teaching edit.')
        self.click(view, 'knowledgeStudyProgress')
        self.assertIn('Spara den redigerade kursrevisionen', panel.property('notice'))
        self.assertFalse(panel.property('busy'))
        self.assertEqual(reader.variant(panel.property('record'))['progress'], {})
        self.text(view, 'knowledgeStudyMarkdown', original_markdown)
        self.click(view, 'knowledgeStudyProgress')
        self.settled(panel)
        self.assertEqual(panel.property('notice'), 'STUDY_PREREQUISITE_INCOMPLETE')
        # A refused activity keeps the existing fail-closed fence until the
        # saved participant/course has been read again through its normal UI.
        self.assertTrue(panel.property('activityUnknown'))
        self.assertFalse(self.control(view, 'knowledgeStudyProgress').property('enabled'))
        self.combo(view, 'knowledgeStudyLibraryChoice', 0)
        self.settled(panel)
        self.assertFalse(panel.property('activityUnknown'))
        self.assertEqual(panel.property('learnerID'), first_learner)
        self.assertEqual(reader.variant(panel.property('record'))['progress'], {})
        for number in range(3):
            self.click(view, 'knowledgeStudyModule' + str(number))
            self.text(view, 'knowledgeStudyLearnerNote', 'Completed owned module ' + str(number + 1))
            self.click(view, 'knowledgeStudyProgress')
            self.settled(panel)
            completed, _ = self.reveal(view, 'knowledgeStudyModule' + str(number))
            self.assertTrue(completed.property('text').startswith('✓ '))
        self.click(view, 'knowledgeStudyModule3')
        self.combo(view, 'knowledgeStudyAnswer', 1)
        self.click(view, 'knowledgeStudyProgress')
        self.settled(panel)
        quiz_key = saved['material']['modules'][3]['key']
        wrong = reader.variant(panel.property('record'))['progress'][quiz_key]
        self.assertFalse(wrong['complete'])
        self.assertFalse(wrong['correct'])
        self.assertEqual(wrong['feedback'], 'The retained source computes 5.')
        feedback, _ = self.reveal(view, 'knowledgeStudyFeedback')
        self.assertEqual(feedback.property('text'),
                         'Svaret stämmer inte med sparat facit.\nThe retained source computes 5.')
        self.assertFalse(self.control(view, 'knowledgeStudyModule3').property('text').startswith('✓ '))
        self.combo(view, 'knowledgeStudyAnswer', 0)
        self.click(view, 'knowledgeStudyProgress')
        self.settled(panel)
        self.assertTrue(reader.variant(panel.property('record'))['progress'][quiz_key]['complete'])
        feedback, _ = self.reveal(view, 'knowledgeStudyFeedback')
        self.assertEqual(feedback.property('text'),
                         'Svaret stämmer med sparat facit.\nThe retained source computes 5.')
        self.assertTrue(self.control(view, 'knowledgeStudyModule3').property('text').startswith('✓ '))
        self.text(view, 'knowledgeStudyLearnerLabel', 'Participant B')
        self.click(view, 'knowledgeStudyLearnerAdd')
        self.settled(panel)
        second_record = reader.variant(panel.property('record'))
        self.assertNotEqual(panel.property('learnerID'), first_learner)
        self.assertEqual((second_record['id'], second_record['revision']), (saved['id'], saved['revision']))
        self.assertEqual(second_record['progress'], {})
        feedback, _ = self.reveal(view, 'knowledgeStudyFeedback')
        self.assertEqual(feedback.property('text'), 'Ingen sparad aktivitet för deltagaren i detta moment.')
        for number in range(4):
            self.assertFalse(self.control(view, 'knowledgeStudyModule' + str(number)).property('text').startswith('✓ '))
        self.combo(view, 'knowledgeStudyLearnerChoice', 0)
        self.settled(panel)
        resumed = reader.variant(panel.property('record'))
        self.assertEqual((resumed['id'], resumed['revision']), (saved['id'], saved['revision']))
        self.assertEqual(resumed['resume_module'], quiz_key)
        self.assertEqual(panel.property('selectedModule'), 3)
        self.assertTrue(resumed['progress'][quiz_key]['complete'])
        feedback, _ = self.reveal(view, 'knowledgeStudyFeedback')
        self.assertTrue(feedback.property('text').startswith('Svaret stämmer med sparat facit.'))
        self.assertTrue(self.control(view, 'knowledgeStudyModule3').property('text').startswith('✓ '))
        # Source buttons are the actual delegates: no copied internal IDs in UI.
        def visual_items(node):
            yield node
            for child in node.childItems():
                yield from visual_items(child)
        source_buttons = [obj for obj in visual_items(view.contentItem())
                          if obj.property('text') == 'Källpassage 1 · sida 1'
                          and obj.metaObject().indexOfSignal('clicked()') >= 0]
        self.assertEqual(len(source_buttons), 1)
        source_buttons[0].setObjectName('ownedStudySourceOpen')
        self.click(view, 'ownedStudySourceOpen')
        self.settled(panel)
        self.wait(lambda: not surface.property('pageBusy'))
        exact = reader.variant(surface.property('pageView'))
        self.assertEqual((exact['source_id'], exact['revision'], exact['page']),
                         (self.citation['source_id'], self.citation['revision'], 1))
        self.assertEqual(exact['selection']['quote'], self.page_text)
        self.assertEqual(self.source.read_text(encoding='utf-8'), self.raw)
        self.assertEqual(warnings, [])

    def test_actual_qt_narrow_dialog_hidden_host_switch_and_foreign_response_guards(self):
        view, surface, host, warnings = self.view()
        panel = self.start_draft(view, surface)
        view.resize(520, 800)
        self.app.processEvents()
        QTest.qWait(30)
        self.click(view, 'knowledgeStudySave')
        self.settled(panel)
        initial = reader.variant(panel.property('record'))
        self.assertIn('id', initial, panel.property('notice'))
        surface.setProperty('notice', 'Parent reader notice')
        surface.setProperty('importBusy', True)
        request_id = panel.property('requestID')
        unrelated = dict(status='STUDY_MATERIAL', study_response=True, request_id='foreign-study-owner',
                         material=initial['material'], id='foreign-record', revision='foreign')
        host.knowledgeImportFinished.emit(json.dumps(unrelated))
        self.app.processEvents()
        self.assertEqual(reader.variant(panel.property('record'))['id'], initial['id'])
        self.assertEqual(surface.property('notice'), 'Parent reader notice')
        self.assertTrue(surface.property('importBusy'), 'Study completion must not release a collection/import owner')
        host.knowledgeImportFinished.emit(json.dumps(dict(unrelated, study_response=False, request_id=request_id)))
        self.app.processEvents()
        self.assertEqual(reader.variant(panel.property('record'))['id'], initial['id'])
        surface.setProperty('importBusy', False)
        self.click(view, 'knowledgeStudyExport')
        self.settled(panel)
        self.assertTrue(self.control(view, 'knowledgeStudyExportText').property('visible'))
        surface.setProperty('visible', False)
        self.app.processEvents()
        self.assertFalse(panel.property('visible'))
        self.assertFalse(self.control(view, 'knowledgeStudyExportText').property('visible'))
        surface.setProperty('visible', True)
        view.resize(1280, 800)
        self.app.processEvents()
        self.click(view, 'knowledgeStudyOpen')
        second_host = reader.Host(self.base / 'second-atlas')
        self.hosts.append(second_host)
        surface.setProperty('surfaceHost', second_host)
        self.app.processEvents()
        self.assertFalse(panel.property('visible'))
        self.assertEqual(reader.variant(panel.property('sources')), [])
        self.assertIsNone(reader.variant(panel.property('material')))
        self.assertEqual(reader.variant(panel.property('record')), {})
        self.assertEqual(panel.property('learnerID'), '')
        self.assertFalse(panel.property('busy'))
        host.knowledgeImportFinished.emit(json.dumps(dict(unrelated, request_id=request_id)))
        second_host.knowledgeImportFinished.emit(json.dumps(dict(unrelated, request_id=request_id)))
        self.app.processEvents()
        self.assertEqual(reader.variant(panel.property('record')), {})
        self.assertEqual(warnings, [])

    def test_host_async_study_responses_are_typed_and_correlated(self):
        host = reader.Host(self.store)
        self.hosts.append(host)
        results = []
        host.bridge.importFinished.connect(lambda raw: results.append(json.loads(raw)))
        self.assertTrue(host.bridge.reader_action(json.dumps(dict(op='study-library', payload={}, request_id='owned-test-1'))))
        self.wait(lambda: bool(results))
        self.assertTrue(results[-1]['study_response'])
        self.assertEqual(results[-1]['request_id'], 'owned-test-1')
        self.assertEqual(results[-1]['status'], 'STUDY_LIBRARY')
        self.assertTrue(host.bridge.reader_action(json.dumps(dict(op='study-save', payload={}, request_id='owned-test-error'))))
        self.wait(lambda: len(results) == 2)
        self.assertEqual(results[-1]['status'], 'ERROR')
        self.assertTrue(results[-1]['study_response'])
        self.assertEqual(results[-1]['request_id'], 'owned-test-error')
        self.assertFalse(host.bridge.reader_action(json.dumps(dict(op='study-library', payload={}, request_id='x' * 129))))


if __name__ == '__main__':
    unittest.main()
