"""Real asynchronous native Qt flows in isolated process-local state folders."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]

HARNESS = r'''
import json, os, time
from pathlib import Path
from PySide6.QtCore import QObject, QPointF, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtWebEngineQuick import QtWebEngineQuick
from PySide6.QtWidgets import QApplication

QtWebEngineQuick.initialize()
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
if os.name == 'nt':
    fonts = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts'
    for name in ('consola.ttf', 'consolab.ttf'):
        if (fonts / name).is_file():
            QFontDatabase.addApplicationFont(str(fonts / name))
    app.setFont(QFont('Consolas'))
    QFont.insertSubstitution('monospace', 'Consolas')

from backend import research_desk as desk, research_workbench as wb
from backend import research_workbench_service as service
from backend import research_evaluation, research_lessons, knowledge_atlas as atlas
from backend.knowledge_host import KnowledgeHost

base = Path(os.environ['GG_IMPLEMENTATION_UI_ROOT'])
atlas_root = base / 'atlas'
scenario = os.environ['GG_IMPLEMENTATION_UI_SCENARIO']


class Bridge(QObject):
    knowledgeUpdated = Signal(str)
    knowledgeImportFinished = Signal(str)
    knowledgePageReady = Signal(str)

    def __init__(self):
        super().__init__()
        self.calls = []
        self.gpu_fixture = {}
        self.hold_pages = False
        self.held_pages = []
        self.page_calls = 0
        self.kh = KnowledgeHost(self, root=atlas_root)
        self.kh.updated.connect(self.knowledgeUpdated)
        self.kh.importFinished.connect(self.knowledgeImportFinished)
        self.kh.pageReady.connect(self.deliver_page)

    @Slot(str)
    def deliver_page(self, raw):
        if self.hold_pages:
            self.held_pages.append(raw)
        else:
            self.knowledgePageReady.emit(raw)

    @Slot(str, result=str)
    def researchCommand(self, raw):
        value = json.loads(raw)
        self.calls.append(value)
        op = value.get('op')
        payload = value.get('payload', {})
        try:
            if op == 'workbench_submit':
                result = service.submit(payload.get('operation'), payload.get('arguments', {}))
            elif op == 'workbench_result':
                result = service.result(payload.get('ticket'))
            elif op == 'snapshot':
                result = desk.snapshot()
            elif op == 'propose_lesson':
                result = research_lessons.propose(payload)
            elif op == 'retire_method':
                result = research_lessons.retire(payload.get('method_id'), payload.get('reason'))
            elif op == 'lab_tools':
                from backend import research_lab
                result = research_lab.tool_inventory()
            elif op == 'game_tools':
                result = {'status': 'READY', 'tools': [], 'workflows': []}
            else:
                result = {'status': 'ERROR', 'reason': 'UNEXPECTED_UI_OPERATION'}
        except (ValueError, TypeError) as exc:
            result = {'status': 'ERROR', 'reason': str(exc)}
        return json.dumps(result, ensure_ascii=False)

    @Slot(str, str, result=str)
    def knowledgeSnapshot(self, query, kind):
        return self.kh.snapshot(query, kind)

    @Slot(str, result=str)
    def knowledgeDetail(self, node):
        return self.kh.detail(node)

    @Slot(str, result=str)
    def knowledgeScene(self, scene):
        return self.kh.scene(scene)

    @Slot(str, int, result=bool)
    def knowledgePage(self, source, page):
        self.page_calls += 1
        return self.kh.page(source, page)

    @Slot(str, result=bool)
    def knowledgeCodeMap(self, path):
        return self.kh.code_map(path)

    @Slot(str, result=bool)
    def knowledgeImport(self, raw):
        return self.kh.import_paths(raw)

    @Slot(str, result=str)
    def tmogSnapshot(self, page):
        return json.dumps(self.gpu_fixture)


bridge = Bridge()
engine = QQmlEngine()
warnings = []
engine.warnings.connect(lambda values: warnings.extend(v.toString() for v in values))
window = QQuickWindow()
window.resize(1280, 900)
window.show()
components = []
panes = []


def pump_until(predicate, message, seconds=8):
    deadline = time.monotonic() + seconds
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert predicate(), message


def value(item, name):
    result = item.property(name)
    return result.toVariant() if hasattr(result, 'toVariant') else result


def invoke(item, method, *args):
    source = '(function(item) {return item.' + method + '(' + ','.join(json.dumps(a) for a in args) + ');})'
    function = engine.evaluate(source)
    result = function.call([engine.newQObject(item)])
    assert not result.isError(), method + ': ' + result.toString()
    return result.toVariant()


def load(name):
    component = QQmlComponent(engine)
    component.loadUrl(QUrl.fromLocalFile(str(Path('qml/components') / name)), QQmlComponent.Asynchronous)
    pump_until(lambda: component.status() != QQmlComponent.Loading, 'Component stayed loading')
    assert component.status() == QQmlComponent.Ready, [e.toString() for e in component.errors()]
    pane = component.createWithInitialProperties({'surfaceHost': bridge, 'width': 1280, 'height': 900})
    assert pane is not None, [e.toString() for e in component.errors()]
    pane.setParent(window)
    pane.setParentItem(window.contentItem())
    components.append(component)
    panes.append(pane)
    app.processEvents()
    return pane


def items(parent):
    for child in parent.childItems():
        yield child
        yield from items(child)


def find(name):
    found = next((x for x in items(window.contentItem()) if x.objectName() == name), None)
    assert found is not None, 'Missing native item ' + name
    return found


def click_item(item):
    QTest.qWait(35)  # Native layout/delegate polish must precede coordinate lookup.
    assert item.isVisible() and item.isEnabled(), 'Item hidden or disabled: ' + item.objectName()
    point = item.mapToScene(QPointF(item.width()/2, item.height()/2))
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point.toPoint())
    QTest.qWait(20)


def click(name):
    click_item(find(name))


def settle(pane):
    pump_until(lambda: not value(pane, 'busy'), 'Workbench operation did not finish')


if scenario == 'claims':
    pane = load('ResearchWorkbenchSurface.qml')
    settle(pane)
    pane.setProperty('taskFilter', 'ui-evidence-task')
    pane.setProperty('section', 'Påståenden')
    invoke(pane, 'refresh')
    settle(pane)
    find('claimStatement').setProperty('text', 'The retained document reports value 7.')
    click('claimCreate')
    settle(pane)
    claim = wb.claims('ui-evidence-task')['claims'][0]
    assert claim['state'] == 'PROPOSED' and claim['verified'] is False

    quote = 'Observed value = 7.'
    body = '🙂 Source header\n' + quote + '\nOther context\n' + quote + '\n'
    saved = wb.observe('ui-evidence-session', 'fixture://original', body, title='Original source')
    pane.setProperty('section', 'Original')
    invoke(pane, 'request', 'observation', {'session': 'ui-evidence-session', 'observation_id': saved['observation_id'], 'offset': 0, 'length': 16000})
    settle(pane)
    assert value(pane, 'opened')['status'] == 'OBSERVATION_FRAGMENT'
    offset = body.rfind(quote)
    utf16_start = len(body[:offset].encode('utf-16-le')) // 2
    editor = find('workbenchOriginal')
    invoke(editor, 'select', utf16_start, utf16_start + len(quote))
    assert invoke(pane, 'quoteSelection') is True
    settle(pane)
    assert value(pane, 'quoteOffset') == offset, 'UTF-16 selection produced a wrong Python code-point offset'
    click('claimCite')
    settle(pane)
    claim = wb.claims('ui-evidence-task')['claims'][0]
    assert claim['state'] == 'SOURCE_BOUND' and claim['verified'] is False
    assert claim['citations'][0]['offset'] == offset
    assert 'inte sanningsverifierat' in invoke(pane, 'label', 'SOURCE_BOUND')

    # A citation button must reopen the exact retained fragment, not a row overview.
    buttons = [x for x in items(window.contentItem()) if x.isVisible() and
               value(x, 'text') == 'Öppna källstället' and hasattr(x, 'click')]
    assert buttons, 'Citation source action missing'
    click_item(buttons[0])
    settle(pane)
    assert value(pane, 'opened')['status'] == 'OBSERVATION_FRAGMENT'
    assert value(pane, 'opened')['offset'] == offset

    contrary = wb.observe('ui-evidence-session', 'fixture://counterexample', 'Observed value = 8.', title='Counterexample')
    pane.setProperty('section', 'Påståenden')
    invoke(pane, 'request', 'observation', {'session': 'ui-evidence-session', 'observation_id': contrary['observation_id'], 'offset': 0, 'length': 16000})
    settle(pane)
    pane.setProperty('quoteDraft', 'Observed value = 8.')
    pane.setProperty('quoteOffset', 0)
    relation = next((x for x in items(window.contentItem()) if isinstance(value(x, 'model'), list) and
                     value(x, 'model') and isinstance(value(x, 'model')[0], dict) and
                     value(x, 'model')[0].get('key') == 'SUPPORTS'), None)
    assert relation is not None
    relation.setProperty('currentIndex', 1)
    click('claimCite')
    settle(pane)
    claim = wb.claims('ui-evidence-task')['claims'][0]
    assert claim['state'] == 'CONTESTED' and claim['verified'] is False
    pane.setProperty('section', 'Leverans')
    invoke(pane, 'refresh')
    settle(pane)
    delivery = value(pane, 'deliveryData')
    assert delivery['status'] == 'UNVERIFIED' and not delivery['tests_passed']
    assert delivery['claim_counts']['contested'] == 1
    assert 'inte sanningsverifiering' in invoke(pane, 'deliveryText')

elif scenario == 'comparison':
    pane = load('ResearchComparisonSurface.qml')
    suite = {'title': 'Known constants and missing cases', 'version': '1', 'cases': [
        {'case_id': 'constant', 'surface': 'CODE', 'expected': {'value': 7}},
        {'case_id': 'other', 'surface': 'KNOWLEDGE', 'expected': 'SOURCE_BOUND'}]}
    frozen = research_evaluation.freeze(suite)
    packet = {'suite_revision': frozen['suite_revision'], 'attempts': [
        {'variant': 'baseline', 'case_id': 'constant', 'completed': True, 'result': {'value': 7}},
        {'variant': 'baseline', 'case_id': 'other', 'completed': True, 'result': 'SOURCE_BOUND'},
        {'variant': 'candidate', 'case_id': 'constant', 'completed': True, 'result': {'value': 8}}]}
    suite_file = base / 'suite.json'
    result_file = base / 'results.json'
    suite_file.write_text(json.dumps(suite), encoding='utf-8')
    result_file.write_text(json.dumps(packet), encoding='utf-8')
    pane.setProperty('suitePath', suite_file.as_uri())
    pane.setProperty('resultsPath', result_file.as_uri())
    assert invoke(pane, 'compare') is True
    settle(pane)
    report = value(pane, 'report')
    assert report['status'] == 'INCOMPLETE'
    variants = {r['variant']: r for r in report['variants']}
    assert variants['baseline']['accepted'] == 2
    assert variants['candidate']['accepted'] == 0
    assert variants['candidate']['false_complete'] == 1
    assert variants['candidate']['missing'] == ['other']
    assert variants['candidate']['reported_cost_per_accepted'] is None
    assert 'okänd' in invoke(pane, 'costText', variants['candidate'])
    packet['suite_revision'] = 'not-the-frozen-suite'
    result_file.write_text(json.dumps(packet), encoding='utf-8')
    assert invoke(pane, 'compare') is True
    assert value(pane, 'report') == {}, 'A new comparison retained the previous accepted result'
    assert not find('comparisonSuite').isEnabled() and not find('comparisonResults').isEnabled()
    settle(pane)
    assert 'annan version' in value(pane, 'notice')
    assert value(pane, 'report') == {} and find('comparisonVariants').property('count') == 0
    assert not value(pane, 'busy')
    assert find('comparisonSuite').isEnabled() and find('comparisonResults').isEnabled()
    packet['suite_revision'] = frozen['suite_revision']
    result_file.write_text(json.dumps(packet), encoding='utf-8')
    assert invoke(pane, 'compare') is True
    pane.setProperty('suitePath', (base / 'other-suite.json').as_uri())
    settle(pane)
    assert value(pane, 'report') == {} and 'Filvalet ändrades' in value(pane, 'notice')

elif scenario == 'knowledge':
    source_file = base / 'material.txt'
    source_file.write_text('Rotor clearance is 0.04 mm.', encoding='utf-8')
    source = atlas.import_paths([str(source_file)], root=atlas_root)['results'][0]['source_id']
    page = atlas.source_page(source, root=atlas_root)
    added = atlas.add_relation({'claim': 'The manual reports rotor clearance.', 'relation_type': 'SUPPORTS',
        'citations': [{'source_id': source, 'page': 1, 'quote': 'Rotor clearance is 0.04 mm.', 'revision': page['revision']}]}, root=atlas_root)
    assert added['status'] == 'RELATION_ADDED'
    pane = load('KnowledgeSurface.qml')
    invoke(pane, 'selectNode', source, True, 1)
    pump_until(lambda: not value(pane, 'pageBusy'), 'Source page did not load')
    click('knowledgeRelationsButton')
    assert value(pane, 'showRelations')
    assert value(pane, 'selectedRelations')[0]['status'] == 'SOURCE_BOUND'
    assert find('knowledgeRelationsList').property('count') == 1
    source_file.write_text('Rotor clearance changed to 0.08 mm.', encoding='utf-8')
    atlas.import_paths([str(source_file)], root=atlas_root)
    invoke(pane, 'refresh')
    assert value(pane, 'selectedRelations')[0]['status'] == 'STALE', 'Selected details did not refresh their citation status'
    assert 'ändrats' in invoke(pane, 'relationLabel', 'STALE')

    target = base / 'code'
    target.mkdir()
    marker = base / 'target-must-not-run'
    (target / 'sample.py').write_text('from pathlib import Path\nPath(' + repr(str(marker)) + ').write_text("executed")\ndef rotor():\n    return 7\n', encoding='utf-8')
    assert find('knowledgeCodeMapButton').isEnabled()
    assert invoke(pane, 'buildCodeMap', target.as_uri()) is True
    assert value(pane, 'importBusy') is True
    assert not find('knowledgeCodeMapButton').isEnabled()
    pump_until(lambda: not value(pane, 'importBusy'), 'Code map import did not deliver its completion signal')
    assert find('knowledgeCodeMapButton').isEnabled()
    assert not marker.exists()
    assert atlas.snapshot('rotor', root=atlas_root)['hits']
    assert 'NaN' not in value(pane, 'notice')
    assert 'Kodkarta: 1 filer' in value(pane, 'importSummary')

elif scenario == 'page_freshness':
    from PIL import Image
    from tests.test_knowledge_atlas import make_pdf
    checks = {}
    expected_notice = 'Källan har ändrats eller kunde inte kontrolleras. Öppna källsidan igen för att läsa aktuell version.'
    source_file = base / 'material.txt'
    source_file.write_text('Rotor clearance is 0.04 mm.', encoding='utf-8')
    source = atlas.import_paths([str(source_file)], root=atlas_root)['results'][0]['source_id']
    other_file = base / 'other.txt'
    other_file.write_text('Unrelated source.', encoding='utf-8')
    atlas.import_paths([str(other_file)], root=atlas_root)
    pane = load('KnowledgeSurface.qml')
    invoke(pane, 'selectNode', source, True, 1)
    pump_until(lambda: not value(pane, 'pageBusy'), 'Initial source page did not load')
    before = value(pane, 'pageView')
    calls = bridge.page_calls
    invoke(pane, 'refresh')
    checks['unchanged_refresh_keeps_page_without_worker'] = value(pane, 'pageView') == before and bridge.page_calls == calls
    other_file.write_text('Unrelated revised source.', encoding='utf-8')
    atlas.import_paths([str(other_file)], root=atlas_root)
    invoke(pane, 'refresh')
    checks['unrelated_source_edit_keeps_page'] = value(pane, 'pageView') == before and bridge.page_calls == calls
    pane.setProperty('searchQuery', 'Unrelated')
    invoke(pane, 'refresh')
    checks['filtered_library_keeps_current_page'] = value(pane, 'pageView') == before
    pane.setProperty('searchQuery', '')

    source_file.write_text('Rotor clearance changed to 0.08 mm.', encoding='utf-8')
    atlas.import_paths([str(source_file)], root=atlas_root)
    invoke(pane, 'refresh')
    checks['changed_open_page_is_hidden_with_notice'] = (value(pane, 'pageView') is None
        and value(find('knowledgeSourceText'), 'text') == '' and value(pane, 'notice') == expected_notice)
    invoke(pane, 'openPage', source, 1)
    pump_until(lambda: not value(pane, 'pageBusy'), 'Reopened current source did not load')
    checks['explicit_reopen_reads_current_text'] = value(find('knowledgeSourceText'), 'text') == 'Rotor clearance changed to 0.08 mm.'

    # Hold an actual completed worker delivery while reimport changes this same
    # source. No navigation/version change and no snapshot precede delivery.
    bridge.hold_pages = True
    invoke(pane, 'openPage', source, 1)
    pump_until(lambda: bool(bridge.held_pages), 'Real worker reply was not retained')
    held = bridge.held_pages.pop()
    source_file.write_text('Rotor clearance changed to 0.16 mm.', encoding='utf-8')
    atlas.import_paths([str(source_file)], root=atlas_root)
    bridge.kh._refresh_timer.stop()
    navigation_version = value(pane, 'viewRevision')
    bridge.knowledgePageReady.emit(held)
    checks['late_same_page_reply_is_rejected_without_navigation'] = (value(pane, 'pageView') is None
        and not value(pane, 'pageBusy') and value(pane, 'viewRevision') == navigation_version
        and value(pane, 'notice') == expected_notice)
    bridge.hold_pages = False
    invoke(pane, 'openPage', source, 1)
    pump_until(lambda: not value(pane, 'pageBusy'), 'Latest source did not reopen')
    checks['normal_latest_reply_is_accepted'] = value(find('knowledgeSourceText'), 'text') == 'Rotor clearance changed to 0.16 mm.'

    # Revision absence is also fail-closed, using a real current worker reply.
    bridge.hold_pages = True
    invoke(pane, 'openPage', source, 1)
    pump_until(lambda: bool(bridge.held_pages), 'Second real worker reply was not retained')
    missing_revision = json.loads(bridge.held_pages.pop())
    missing_revision.pop('revision', None)
    bridge.knowledgePageReady.emit(json.dumps(missing_revision))
    checks['unversioned_reply_is_rejected'] = value(pane, 'pageView') is None and value(pane, 'notice') == expected_notice
    bridge.hold_pages = False

    payloads = [atlas.page_image(source, root=atlas_root)]
    image_file = base / 'fixture.png'
    Image.new('RGB', (64, 64), '#203040').save(image_file)
    image_source = atlas.import_paths([str(image_file)], root=atlas_root)['results'][0]['source_id']
    payloads.append(atlas.page_image(image_source, root=atlas_root))
    pdf_file = base / 'fixture.pdf'
    make_pdf(pdf_file, ['Synthetic source page.'])
    pdf_source = atlas.import_paths([str(pdf_file)], root=atlas_root)['results'][0]['source_id']
    payloads.append(atlas.page_image(pdf_source, root=atlas_root))
    checks['text_image_pdf_page_payloads_match_source_revision'] = all(
        result.get('revision') == atlas.source_page(result['source_id'], root=atlas_root)['revision']
        for result in payloads)
    checks['detail_and_snapshot_revision_are_available'] = (
        atlas.detail(source, root=atlas_root)['node'].get('revision') == atlas.source_page(source, root=atlas_root)['revision']
        and all(row.get('revision') for row in atlas.snapshot(root=atlas_root)['sources']))
    print(json.dumps({'page_freshness_checks': checks}, ensure_ascii=False), flush=True)
    assert all(checks.values()), checks

elif scenario == 'lessons':
    retained = desk.ingest_source({'title': 'Correction record', 'kind': 'TEXT', 'origin': 'LOCAL_TEST',
                                  'content': 'An observed failure followed by a bounded correction.', 'remember': False})
    pane = load('ResearchSurface.qml')
    pane.setProperty('page', 'MEMORY')
    pane.setProperty('lessonMode', True)
    pane.setProperty('methodName', 'Inspect the decisive final error')
    pane.setProperty('methodTrigger', 'A long tool result contains an error')
    pane.setProperty('methodSteps', 'Read retained source\nInspect final error\nTest the proposed correction')
    pane.setProperty('lessonBefore', 'The useful error was omitted from an excerpt.')
    pane.setProperty('lessonAfter', 'The full original revealed the failing constant.')
    pane.setProperty('lessonLimitations', '')
    pane.setProperty('lessonRegression', 'A different file must reject a wrong constant.')
    pane.setProperty('lessonSourceId', retained['source_id'])
    assert invoke(pane, 'proposeLesson') is False
    assert value(pane, 'methodName') == 'Inspect the decisive final error'
    assert value(pane, 'lessonBefore') == 'The useful error was omitted from an excerpt.'
    assert desk.snapshot()['methods'] == []
    pane.setProperty('lessonLimitations', 'One synthetic case does not establish transfer.')
    assert invoke(pane, 'proposeLesson') is True
    methods = desk.snapshot()['methods']
    assert len(methods) == 1 and methods[0]['status'] == 'PROPOSED'
    assert methods[0]['verification_level'] == 'INDEPENDENT_TEST_REQUIRED'
    assert methods[0]['lesson']['reusable'] is False
    assert value(pane, 'methodName') == '' and value(pane, 'lessonBefore') == ''
    assert 'förslag' in value(pane, 'notice')
    lesson_buttons = [x for x in items(window.contentItem()) if x.isVisible() and
                      value(x, 'text') == 'Lärdom' and hasattr(x, 'click')]
    assert lesson_buttons, 'Saved lesson context action is not visible'
    click_item(lesson_buttons[0])
    if not value(pane, 'openedLesson'):
        button = lesson_buttons[0]
        geometry = []
        while button is not None:
            point = button.mapToScene(QPointF(0, 0))
            geometry.append({'type': button.metaObject().className(), 'x': point.x(), 'y': point.y(),
                             'width': button.width(), 'height': button.height(), 'clip': button.clip()})
            button = button.parentItem()
        print(json.dumps({'lesson_action_geometry': geometry, 'opened_lesson': value(pane, 'openedLesson')}), flush=True)
    assert 'The full original' in value(find('researchLessonContext'), 'text')
    close_buttons = [x for x in items(window.contentItem()) if x.isVisible() and
                     value(x, 'text') == 'Stäng' and hasattr(x, 'click')]
    assert close_buttons
    click_item(close_buttons[0])
    retire_buttons = [x for x in items(window.contentItem()) if x.isVisible() and
                      value(x, 'text') == 'Återkalla' and hasattr(x, 'click')]
    assert retire_buttons, 'Retirement action is not visible'
    click_item(retire_buttons[0])
    method = desk.snapshot()['methods'][0]
    assert method['status'] == 'RETIRED' and method['retirement_reason'] == 'Återkallad av användaren i RESEARCH'

elif scenario == 'timeline':
    from PIL import Image
    from backend import knowledge_scenes as scenes, knowledge_timeline as timeline
    source_file = base / 'motor.txt'
    quote = 'The rotor is inside the housing.'
    source_file.write_text(quote, encoding='utf-8')
    source = atlas.import_paths([str(source_file)], root=atlas_root)['results'][0]['source_id']
    citation = {'source_id': source, 'page': 1, 'quote': quote}
    image = base / 'motor.png'
    Image.new('RGB', (100, 100), '#203040').save(image)
    schedule = {'schema': timeline.SCHEMA, 'duration_seconds': 2, 'illustrative': False,
        'citations': [citation], 'interpolation': 'linear',
        'keyframes': [
            {'time': 0, 'state': {'rotorX': .2, 'rotorY': .4, 'rpm': 0}},
            {'time': 1, 'state': {'rotorX': .6, 'rotorY': .8, 'rpm': 100}},
            {'time': 2, 'state': {'rotorX': .8, 'rotorY': .2, 'rpm': 200}}],
        'hotspots': [{'id': 'rotor', 'x': 'rotorX', 'y': 'rotorY'}],
        'indicators': [{'id': 'speed', 'label': 'Rotation', 'field': 'rpm', 'unit': 'rpm'}]}
    payload = {'schema': scenes.SCHEMA, 'title': 'Authored rotor timeline', 'image_path': str(image),
        'illustrative': False, 'hotspots': [{'id': 'rotor', 'label': 'Rotor', 'x': .2, 'y': .4,
            'summary': quote, 'citations': [citation]}], 'timeline': schedule}
    pane = load('KnowledgeSurface.qml')
    for interpolation in ('linear', 'step'):
        payload['timeline']['interpolation'] = interpolation
        published = scenes.publish(payload, root=atlas_root)
        assert published['status'] == 'SCENE_PUBLISHED', published
        scene_id = published['scene_id']
        if interpolation == 'step':
            pane.setProperty('sceneTime', .25)
            pane.setProperty('timelinePlaying', True)
        invoke(pane, 'openScene', scene_id)
        assert not value(pane, 'sceneStale')
        assert value(pane, 'sceneTime') == 0 and not value(pane, 'timelinePlaying'), 'A different scene retained the old player state'
        assert find('knowledgeTimelineControls').isVisible()
        QTest.qWait(35)
        controls = find('knowledgeTimelineControls')
        zoom = find('knowledgeZoomReset')
        assert zoom.mapToScene(QPointF(0, zoom.height())).y() <= controls.mapToScene(QPointF(0, 0)).y(), 'Zoom toolbar overlaps timeline indicators'
        for instant in (0, .25, .5, 1, 2):
            pane.setProperty('sceneTime', instant)
            actual = value(pane, 'timelineState')
            expected = scenes.state_at(scene_id, instant, root=atlas_root)
            assert actual['status'] == expected['status'] == 'SCENE_STATE'
            for key, number in expected['state'].items():
                assert abs(actual['state'][key] - number) < 1e-12, (interpolation, instant, key)
            assert actual['hotspot_positions'] == expected['hotspot_positions']
            assert actual['indicators'] == expected['indicators']
            hotspot = value(pane, 'displayedHotspots')[0]
            assert hotspot['x'] == actual['state']['rotorX'] and hotspot['y'] == actual['state']['rotorY']
            assert actual['indicators'][0]['value'] == actual['state']['rpm']
        pane.setProperty('sceneTime', 0)
        click('knowledgeTimelineSeek')
        assert .5 < value(pane, 'sceneTime') < 1.5
        assert not value(pane, 'timelinePlaying')
        pane.setProperty('sceneTime', 0)
        click('knowledgeTimelinePlay')
        pump_until(lambda: value(pane, 'sceneTime') > 0, 'Native timeline play did not advance shared state')
        assert value(pane, 'timelinePlaying')
        pane.setProperty('timelinePlaying', False)

    pane.setProperty('sceneTime', .25)
    pane.setProperty('timelinePlaying', True)
    invoke(pane, 'refresh')
    assert value(pane, 'sceneTime') == .25 and value(pane, 'timelinePlaying'), 'An unchanged snapshot reset the player'
    pane.setProperty('timelinePlaying', False)

    # A revision edit must stop the native player even while its exact quote survives.
    QTest.qWait(450)  # A second native click must be outside the OS double-click interval.
    click('knowledgeTimelinePlay')
    assert value(pane, 'timelinePlaying')
    source_file.write_text(quote + '\nNew source context.', encoding='utf-8')
    atlas.import_paths([str(source_file)], root=atlas_root)
    invoke(pane, 'refresh')
    assert value(pane, 'sceneStale') and not value(pane, 'timelinePlaying')
    assert not find('knowledgeTimelinePlay').isEnabled()
    assert not find('knowledgeTimelineSeek').isEnabled()
    assert value(pane, 'timelineState')['state'] == {}
    assert value(pane, 'timelineState')['indicators'] == []
    assert find('knowledgeTimelineIndicators').property('count') == 0
    assert scenes.state_at(scene_id, .5, root=atlas_root)['status'] == 'SCENE_STALE'

elif scenario == 'gpu':
    bridge.gpu_fixture = {'cpu_busy': 0, 'cores': [{'id': 0, 'pct': 0, 'mhz': 3000}],
        'mhz': 3000, 'mem_used_kb': 1024, 'mem_total_kb': 2048,
        'processes': [], 'gpu_busy': 12.5,
        'gpu_sample': {'status': 'READY', 'age_ms': 20, 'sampled_at': time.time(),
                       'stale_after_ms': 15000, 'error': ''},
        'gpus': [{'name': 'Fixture GPU', 'dedicated_used_bytes': 2*1048576, 'shared_used_bytes': None}],
        'gpu_processes': [{'pid': 123, 'dedicated_used_bytes': 1048576, 'shared_used_bytes': None}]}
    pane = load('TmogSurface.qml')
    assert len(invoke(pane, 'gpuRows')) == 1
    memory = invoke(pane, 'gpuMemoryText')
    assert '2.0 MiB' in memory and 'okänt' in memory
    click('tmogGpuMemory')
    processes = find('tmogGpuProcesses')
    assert processes.isVisible() and processes.property('count') == 1
    fixture = json.loads(json.dumps(bridge.gpu_fixture))
    invalid_samples = ({'status': 'STALE'}, {'age_ms': 15001}, {'sampled_at': None},
                       {'error': 'FixtureFailure'}, {'stale_after_ms': None},
                       {'stale_after_ms': -1}, {'stale_after_ms': '15000'},
                       {'stale_after_ms': float('inf')})
    cases = [(change, {}) for change in invalid_samples] + [({}, change) for change in
             ({'error': 'TopLevelFailure'}, {'pending': True}, {'sample_errors': {'gpu': 'GpuFailure'}})]
    for change, top_level in cases:
        bridge.gpu_fixture = json.loads(json.dumps(fixture))
        bridge.gpu_fixture['gpu_sample'].update(change)
        bridge.gpu_fixture.update(top_level)
        invoke(pane, 'refresh')
        if change.get('stale_after_ms') == float('inf'):
            # 1e309 is legal JSON syntax and parses to a non-finite JS Number.
            pane.setProperty('statusJson', json.dumps(bridge.gpu_fixture).replace('Infinity', '1e309'))
        assert invoke(pane, 'gpuRows') == [], change
        assert invoke(pane, 'gpuMemoryText') == 'GPU-minne okänt', change
        assert processes.property('count') == 0, change
    bridge.gpu_fixture = fixture
    bridge.gpu_fixture['gpu_sample']['status'] = 'PARTIAL'
    invoke(pane, 'refresh')
    assert len(invoke(pane, 'gpuRows')) == 1 and processes.property('count') == 1
else:
    raise AssertionError('Unknown UI scenario')

app.processEvents()
assert not warnings, '\n'.join(warnings)
for pane in panes:
    pane.setVisible(False)
    pane.setParentItem(None)
    pane.deleteLater()
bridge.kh.shutdown()
service._POOL.shutdown(wait=True, cancel_futures=True)
window.close()
app.processEvents()
print(json.dumps({'scenario': scenario, 'status': 'PASS', 'warnings': 0}), flush=True)
'''


class ResearchImplementationUiTests(unittest.TestCase):
    def run_scenario(self, scenario):
        with tempfile.TemporaryDirectory(prefix="gg-implementation-ui-") as raw:
            base = Path(raw)
            env = os.environ.copy()
            env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                       QT_QUICK_CONTROLS_STYLE="Basic", PYTHONDONTWRITEBYTECODE="1",
                       GG_DESKTOP_STATE_ROOT=str(base / "state"), GG_DESKTOP_DATA_ROOT=str(base / "data"),
                       GG_RESEARCH_DESK_ROOT=str(base / "desk"), GG_RESEARCH_JOBS_ROOT=str(base / "jobs"),
                       GG_RESEARCH_TOOLS_ROOT=str(base / "tools"), GG_IMPLEMENTATION_UI_ROOT=raw,
                       GG_IMPLEMENTATION_UI_SCENARIO=scenario)
            result = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", HARNESS],
                                    cwd=PROJECT, env=env, capture_output=True, text=True,
                                    encoding="utf-8", timeout=75)
            self.assertEqual(result.returncode, 0, result.stdout[-2000:] + "\n" + result.stderr[-6500:])
            self.assertIn('"status": "PASS"', result.stdout)

    def test_claim_citation_selection_contradiction_and_unverified_delivery(self):
        self.run_scenario("claims")

    def test_frozen_comparison_wrong_constant_missing_case_and_binding(self):
        self.run_scenario("comparison")

    def test_knowledge_stale_relation_and_async_code_map_import(self):
        self.run_scenario("knowledge")

    def test_source_page_revision_freshness_and_late_reply(self):
        self.run_scenario("page_freshness")

    def test_lesson_context_stays_proposed_and_can_be_retired(self):
        self.run_scenario("lessons")

    def test_timeline_native_shared_state_parity_and_revision_stop(self):
        self.run_scenario("timeline")

    def test_gpu_memory_native_popup_hides_stale_and_unknown_readings(self):
        self.run_scenario("gpu")


if __name__ == "__main__":
    unittest.main()
