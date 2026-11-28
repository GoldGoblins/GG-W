"""Exercise the bundled living illustration and raster fallback through KNOWLEDGE."""
from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from backend.test_artifact_budget import ArtifactBudget


PROJECT = Path(__file__).resolve().parents[1]


class KnowledgeLivingUiTests(unittest.TestCase):
    def run_qt_check(self, scenario):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env = dict(os.environ,
                       GG_DESKTOP_STATE_ROOT=str(scratch.path / 'state'),
                       GG_DESKTOP_DATA_ROOT=str(scratch.path / 'data'),
                       XDG_CACHE_HOME=str(scratch.path / 'cache'),
                       LOCALAPPDATA=str(scratch.path / 'local'),
                       QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                       QT_QUICK_CONTROLS_STYLE='Basic', PYTHONIOENCODING='utf-8')
            webgl = ('--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader'
                     if scenario != 'fallback' else '--disable-webgl')
            env['QTWEBENGINE_CHROMIUM_FLAGS'] = '--disable-background-networking ' + webgl
            completed = subprocess.run(
                [sys.executable, '-B', '-m', 'tests.test_knowledge_living_ui', '--qt-check', scenario],
                cwd=PROJECT, env=env, capture_output=True, text=True, encoding='utf-8',
                errors='replace', timeout=40,
            )
            scratch.check_budget()
        self.assertEqual(completed.returncode, 0, (completed.stdout + completed.stderr)[-6000:])
        self.assertIn(f'PASS {scenario}', completed.stdout)

    def test_scene_hover_click_and_animations(self):
        self.run_qt_check('interactive')

    def test_object_occurrence_navigation_and_back(self):
        self.run_qt_check('occurrences')

    def test_disabled_webgl_returns_to_working_raster(self):
        self.run_qt_check('fallback')


def check_qt(scenario):
    from PySide6.QtCore import QObject, QPointF, Qt, QUrl
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QSignalSpy, QTest
    from PySide6.QtWebEngineQuick import QtWebEngineQuick
    from PySide6.QtWidgets import QApplication
    from tests.test_knowledge_ui import AtlasHost, variant, visual_item

    QtWebEngineQuick.initialize()
    app = QApplication([])
    if os.name == 'nt':
        font_root = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts'
        for file in ('consola.ttf', 'consolab.ttf'):
            QFontDatabase.addApplicationFont(str(font_root / file))
        QFont.insertSubstitution('monospace', 'Consolas')
        app.setFont(QFont('Consolas'))

    view = QQuickView()
    engine = view.engine()
    warnings = []
    engine.warnings.connect(lambda errors: warnings.extend(error.toString() for error in errors))
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(str(PROJECT / 'qml/components/KnowledgeSurface.qml')))
    assert view.status() == QQuickView.Ready, warnings
    root = view.rootObject()
    host = AtlasHost(Path(os.environ['GG_DESKTOP_STATE_ROOT']))
    root.setProperty('surfaceHost', host)
    view.resize(1280, 800)
    view.show()

    def wait_for(check, description, seconds=8):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            result = check()
            if result:
                return result
            QTest.qWait(20)
        scene = variant(root.property('scene')) or {}
        raise AssertionError(f'{description}; scene={scene.get("id")}; mode={root.property("mode")}; '
                             f'notice={root.property("notice")}; warnings={warnings}')

    def item(name):
        return visual_item(root, name)

    def click(name):
        target = item(name)
        assert target is not None and target.isVisible() and target.isEnabled(), name
        point = target.mapToScene(target.boundingRect().center()).toPoint()
        QTest.mouseMove(view, point, 30)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)

    def raster_ready():
        raster = item('knowledgeRasterView')
        return raster and raster.isVisible() and raster.property('imageReady')

    try:
        wait_for(raster_ready, 'Initial cell raster did not load')
        assert root.findChild(QObject, 'knowledgeLivingCellBrowser') is None
        click('knowledgeLivingViewButton')
        if scenario == 'fallback':
            wait_for(lambda: root.property('mode') == 'BILD' and root.property('notice'),
                     'Unavailable WebGL did not restore Bild mode')
            assert 'Bildläget' in root.property('notice'), root.property('notice')
            wait_for(raster_ready, 'Raster was unavailable after WebGL fallback')
            click('knowledgeHotspot0')
            assert variant(root.property('selectedHotspot'))['id'] == 'nucleus'
            print('PASS fallback', flush=True)
            return

        living = wait_for(lambda: item('knowledgeLivingView'), 'Living view was not loaded')
        wait_for(lambda: living.property('ready'), 'Living cell WebGL scene did not become ready')
        browser = wait_for(lambda: item('knowledgeLivingCellBrowser'), 'Cell WebEngine receiver is missing')
        read_browser = engine.evaluate('''(function(browser, script) {
            __ggTestValue = undefined;
            browser.runJavaScript(script, function(value) { __ggTestValue = value; });
        })''')
        engine.evaluate('var __ggTestValue;')

        def browser_json(expression):
            browser = wait_for(lambda: item('knowledgeLivingCellBrowser'),
                               'Living WebEngine receiver is missing')
            result = read_browser.call([engine.newQObject(browser),
                engine.toScriptValue(f'JSON.stringify({expression})')])
            assert not result.isError(), result.toString()
            value = wait_for(lambda: engine.evaluate('__ggTestValue').toString()
                             if not engine.evaluate('__ggTestValue').isUndefined() else None,
                             'WebEngine did not return JSON')
            return json.loads(value)

        def status():
            return browser_json('window.ggCell ? window.ggCell.status() : null') or {}

        state = status()
        assert state['ready'] and state['meshCount'] == 3, state
        raster = state['raster']
        assert raster['width'] > 230 and raster['height'] > 160, state
        dimensions = browser_json('({width: innerWidth, height: innerHeight})')

        def cell_point(x, y):
            browser = item('knowledgeLivingCellBrowser')
            raster = status()['raster']
            dimensions = browser_json('({width: innerWidth, height: innerHeight})')
            return browser.mapToScene(QPointF(
                (raster['left'] + x / 1536 * raster['width']) * browser.width() / dimensions['width'],
                (raster['top'] + y / 1024 * raster['height']) * browser.height() / dimensions['height'],
            )).toPoint()

        no_part = cell_point(92, 130)
        QTest.mouseMove(view, no_part)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, no_part)
        assert not status()['selected'], 'Blank image region activated an organelle'

        if scenario == 'occurrences':
            def selected_object():
                return variant(root.property('selectedObject')) or {}

            def preset_ready(preset):
                living = item('knowledgeLivingView')
                frame = status() if living and living.property('ready') else {}
                return frame.get('preset') == preset and frame.get('ready')

            def click_mitochondrion(coordinates):
                point = cell_point(*coordinates)
                QTest.mouseMove(view, point, 30)
                wait_for(lambda: status().get('hovered') == 'mitochondrion',
                         f'Mitochondrion mesh did not respond to hover at raster {coordinates}, window {point}')
                QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)

            def occurrence_in_view():
                target = item('knowledgeObjectOccurrence0')
                if not target or not target.isVisible() or not target.isEnabled():
                    return False
                center = target.mapToScene(target.boundingRect().center())
                ancestor = target.parentItem()
                while ancestor:
                    if ancestor.property('clip') and not ancestor.contains(ancestor.mapFromScene(center)):
                        return False
                    ancestor = ancestor.parentItem()
                return True

            wait_for(lambda: preset_ready('cell'), 'Cell preset did not load')
            click_mitochondrion((1100, 278))
            key = 'biology:mitochondrion'
            wait_for(lambda: selected_object().get('key') == key,
                     'Cell did not resolve the canonical mitochondrion')
            obj = selected_object()
            assert len(obj['occurrences']) == 2, obj['occurrences']
            assert {(entry['scene_id'], entry['part_id']) for entry in obj['occurrences']} == {
                ('builtin-cell', 'mitochondrion'), ('builtin-mitochondrion', 'mitochondrion'),
            }, obj['occurrences']
            reference = obj['reference']
            assert reference['chapter'] == '4.3', reference
            source_text = item('knowledgeLivingSource').property('text')
            wait_for(occurrence_in_view, 'Crosslink to the mitochondrion close-up was outside the visible panel')
            # The delegate exists before the details column completes its layout.
            frame_swapped = QSignalSpy(view.frameSwapped)
            view.requestUpdate()
            assert frame_swapped.wait(1500), 'Details panel did not render the occurrence button'
            assert occurrence_in_view(), 'Rendered occurrence button was clipped'
            click('knowledgeObjectOccurrence0')
            wait_for(lambda: preset_ready('mitochondrion'),
                     'Mitochondrion close-up was not loaded in Living view')
            wait_for(lambda: status().get('selected') == 'mitochondrion',
                     'Crosslink did not select the mitochondrion in the close-up')
            frame = status()
            assert frame['meshCount'] == 1 and frame['animation'] == 'cristae', frame
            assert selected_object()['key'] == key, selected_object()
            assert selected_object()['reference'] == reference, selected_object()
            assert item('knowledgeLivingSource').isVisible()
            assert item('knowledgeLivingSource').property('text') == source_text

            closeup_point = (532, 680)
            click_mitochondrion(closeup_point)
            wait_for(lambda: root.property('selectionTitle') == 'Mitokondrie i närbild',
                     'Second click did not return to the close-up overview')
            wait_for(lambda: status().get('progress') == 0, 'Close-up mesh did not settle')
            click_mitochondrion(closeup_point)
            wait_for(lambda: selected_object().get('key') == key, 'Close-up mesh did not reopen the object')
            click('knowledgeBack')
            wait_for(lambda: preset_ready('cell'),
                     'Back did not restore the cell in Living view')
            wait_for(lambda: status().get('selected') == 'mitochondrion',
                     'Back did not restore the selected mitochondrion')
            assert selected_object()['key'] == key, selected_object()
            assert selected_object()['reference'] == reference, selected_object()
            assert item('knowledgeLivingSource').isVisible()
            assert item('knowledgeLivingSource').property('text') == source_text
            assert not warnings, warnings
            print('PASS occurrences', flush=True)
            return

        selections = (
            ('nucleus', 'Cellkärna', 'nuclear-envelope', (700, 375)),
            ('mitochondrion', 'Mitokondrie', 'cristae', (1100, 278)),
            ('golgi', 'Golgiapparat', 'cisternae', (1095, 620)),
        )
        last_selected = ''
        for part, title, animation, coordinates in selections:
            point = cell_point(*coordinates)
            QTest.mouseMove(view, point, 30)
            wait_for(lambda: status()['hovered'] == part, f'Hover missed {part}')
            assert (status()['selected'] or '') == last_selected, 'Hover changed persistent selection'
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
            wait_for(lambda: root.property('selectionTitle') == title, f'Native details missed {part}')
            assert variant(root.property('selectedHotspot'))['id'] == part
            assert root.property('selectionSummary'), part
            reference = item('knowledgeLivingSource')
            assert reference is not None and reference.isVisible(), part
            section = '4.4' if part == 'golgi' else '4.3'
            assert f'OpenStax · Biology 2e · {section}' in reference.property('text'), reference.property('text')
            frame = status()
            assert frame['selected'] == part and frame['animation'] == animation, frame
            wait_for(lambda: status()['progress'] > 0, f'{part} animation did not advance')
            last_selected = part

        QTest.mouseMove(view, no_part, 20)
        wait_for(lambda: not status()['hovered'], 'Hover remained over the blank image')
        assert status()['selected'] == 'golgi', 'Leaving the region changed persistent selection'

        wait_for(lambda: status()['progress'] == 1, 'Golgi did not finish lifting')
        lifted_golgi = cell_point(1282, 669)
        QTest.mouseMove(view, lifted_golgi, 30)
        wait_for(lambda: status()['hovered'] == 'golgi', 'Moved Golgi surface was not clickable')
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, lifted_golgi)
        if browser_json('!matchMedia("(prefers-reduced-motion: reduce)").matches'):
            wait_for(lambda: 0 < status()['progress'] < 1, 'Golgi did not animate back down')
        wait_for(lambda: root.property('selectionTitle') == 'Cellens inre värld',
                 'Native details did not return to the cell overview')
        wait_for(lambda: status()['progress'] == 0, 'Golgi did not settle back into the image')
        assert root.property('mode') == 'LIVING'
        frame = status()
        assert not frame['selected'] and not frame['animation'] and not frame['hovered'], frame
        assert not item('knowledgeLivingSource').isVisible()

        x, y = browser_json('''(() => {
            const rect = document.querySelector('button[data-part="golgi"]').getBoundingClientRect();
            return [rect.left + rect.width / 2, rect.top + rect.height / 2];
        })()''')
        part_button = browser.mapToScene(QPointF(x * browser.width() / dimensions['width'],
                                                y * browser.height() / dimensions['height'])).toPoint()
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, part_button)
        wait_for(lambda: root.property('selectionTitle') == 'Golgiapparat', 'Part button did not reopen Golgi')
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, part_button)
        wait_for(lambda: root.property('selectionTitle') == 'Cellens inre värld', 'Part button did not close Golgi')

        image_url = (PROJECT / 'qml/assets/knowledge-cell.png').as_uri()
        host.scene = {'id': 'custom-scene', 'title': 'Importerad bild', 'image_url': image_url,
                      'illustrative': True,
                      'hotspots': [{'id': 'custom', 'label': 'Egen markering', 'x': 0.5, 'y': 0.5}]}
        root.openScene('custom-scene')
        wait_for(raster_ready, 'Imported scene stopped using its raster viewer')
        assert not item('knowledgeLivingViewButton').isVisible()
        wait_for(lambda: root.findChild(QObject, 'knowledgeLivingCellBrowser') is None,
                 'Imported scene retained the living browser')
        click('knowledgeHotspot0')
        assert root.property('selectionTitle') == 'Egen markering'
        print('PASS interactive', flush=True)
    finally:
        view.setSource(QUrl())
        view.close()
        app.processEvents()
        gc.collect()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--qt-check':
        check_qt(sys.argv[2])
    else:
        unittest.main()
