"""Native queued workbench flows for content coverage and linked task inventory."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget


PROJECT = Path(__file__).resolve().parents[1]
HARNESS = r'''
import json, os, time
from pathlib import Path
from PySide6.QtCore import QObject, QPointF, Qt, QUrl, Slot
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from backend import research_workbench as wb, research_workbench_service as service

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
if os.name == 'nt':
    fonts = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts'
    for name in ('consola.ttf', 'consolab.ttf'):
        if (fonts / name).is_file(): QFontDatabase.addApplicationFont(str(fonts / name))
    app.setFont(QFont('Consolas', 9))
    QFont.insertSubstitution('monospace', 'Consolas')

class Bridge(QObject):
    def __init__(self):
        super().__init__()
        self.calls, self.operations = [], {}
        self.hold = False
        self.missing = False

    @Slot(str, result=str)
    def researchCommand(self, raw):
        command = json.loads(raw)
        self.calls.append(command)
        payload = command['payload']
        if command['op'] == 'workbench_submit':
            result = service.submit(payload['operation'], payload['arguments'])
            if result.get('ticket'): self.operations[result['ticket']] = payload['operation']
        elif self.hold:
            result = {'status': 'RUNNING'}
        else:
            result = service.result(payload['ticket'])
            if self.missing and result.get('status') == 'COMPLETE':
                op = self.operations[payload['ticket']]
                if op == 'snapshot':
                    result = json.loads(json.dumps(result))
                    for item in result['result']['items']:
                        item.pop('coverage', None)
                        item.pop('coverage_state', None)
                elif op == 'source_parts':
                    result = {'status': 'COMPLETE', 'result': {'status': 'SOURCE_PARTS'}}
                elif op == 'delivery_summary':
                    result = {'status': 'COMPLETE', 'result': {'status': 'READY_FOR_REVIEW', 'tests_passed': True}}
        return json.dumps(result, ensure_ascii=False)

def batch(name, url, task='coverage-ui'):
    return wb.create_batch(name, [url], task=task)['batch_id']

def read(batch_id, complete=False):
    wb.control_batch(batch_id, 'resume')
    lease = wb.claim_source(batch_id)
    coverage = {part: {'state': 'READ', 'note': 'Reviewed ' + part}
                for part in (wb.CONTENT_PARTS if complete else ['TEXT'])}
    if not complete: coverage['VIDEO'] = {'state': 'BLOCKED', 'note': 'Video saknas i underlaget'}
    wb.complete_source(lease['item_id'], lease['lease'], 'READ', 'Explicit source review',
                       content='Saved original text for content coverage.', coverage=coverage)
    return lease['item_id']

scenario = os.environ['GG_COVERAGE_UI_SCENARIO']
first = batch('Läst gren', 'https://example.org/article#discovery')
item_id = read(first, complete=scenario == 'aggregate')
if scenario == 'large':
    for index in range(1, 64):
        wb.retry_source(item_id)
        lease = wb.claim_source(first)
        wb.complete_source(item_id, lease['lease'], 'READ', 'Explicit review ' + str(index),
                           content='Review number ' + str(index),
                           coverage={'TEXT': {'state': 'READ', 'note': 'Review note ' + str(index)}})
second = batch('Väntande gren', 'https://example.org/pending')
if scenario == 'selectors': batch('Other task', 'https://example.org/other-task', task='other-ui')
bridge = Bridge()
engine = QQmlEngine()
warnings = []
engine.warnings.connect(lambda values: warnings.extend(value.toString() for value in values))
window = QQuickWindow()
window.resize(1100, 900)
window.show()
component = QQmlComponent(engine)

def pump(predicate, message):
    end = time.monotonic() + 8
    while not predicate() and time.monotonic() < end:
        app.processEvents(); time.sleep(.005)
    app.processEvents()
    assert predicate(), message

component.loadUrl(QUrl.fromLocalFile(str(Path('qml/components/ResearchWorkbenchSurface.qml').resolve())))
pump(lambda: component.status() != QQmlComponent.Loading, 'QML load timeout')
assert component.status() == QQmlComponent.Ready, [e.toString() for e in component.errors()]
pane = component.createWithInitialProperties({'surfaceHost': bridge, 'width': 1100, 'height': 900})
assert pane is not None, [e.toString() for e in component.errors()]
pane.setParent(window)
pane.setParentItem(window.contentItem())

def value(obj, key):
    result = obj.property(key)
    return result.toVariant() if hasattr(result, 'toVariant') else result

def invoke(name, *args):
    function = engine.evaluate('(function(p) { return p.' + name + '(' + ','.join(json.dumps(a) for a in args) + '); })')
    result = function.call([engine.newQObject(pane)])
    assert not result.isError(), result.toString()
    return result.toVariant()

def descendants(parent):
    for child in parent.childItems():
        yield child
        yield from descendants(child)

def find(name):
    result = next((x for x in descendants(window.contentItem()) if x.objectName() == name), None)
    assert result is not None, 'Missing QML item: ' + name
    return result

def click(name):
    QTest.qWait(25)
    item = find(name)
    assert item.isVisible() and item.isEnabled(), 'Hidden or disabled: ' + name
    point = item.mapToScene(QPointF(item.width()/2, item.height()/2))
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point.toPoint())
    QTest.qWait(15)

def settle():
    pump(lambda: not value(pane, 'busy'), 'Queued workbench request timeout')

def submissions(operation):
    return [call['payload']['arguments'] for call in bridge.calls
            if call['op'] == 'workbench_submit' and call['payload']['operation'] == operation]

try:
    settle()
    pane.setProperty('taskFilter', 'coverage-ui')
    pane.setProperty('batchId', first)
    invoke('refresh'); settle()
    assert submissions('snapshot')[-1] == {'batch_id': first, 'task': 'coverage-ui'}

    if scenario == 'selectors':
        pane.setProperty('taskFilter', '')
        invoke('refresh'); settle()
        combo = find('workbenchTaskScope')
        popup_visible = lambda item: engine.evaluate('(function(c) { return c.popup.visible; })').call([engine.newQObject(item)]).toBool()
        click('workbenchTaskScope')
        pump(lambda: popup_visible(combo), 'Task popup did not open')
        bridge.hold = True
        # Real repeating QML timer: leave the popup open across its 5-second tick.
        QTest.qWait(5400)
        assert not value(pane, 'busy'), 'Automatic refresh began while task popup was open'
        assert popup_visible(combo), 'Automatic refresh closed task popup'
        before = len(submissions('snapshot'))
        assert invoke('refresh') is False
        assert len(submissions('snapshot')) == before
        assert popup_visible(combo), 'Explicit refresh closed task popup'
        bridge.hold = False
        QTest.keyClick(window, Qt.Key_End)
        QTest.keyClick(window, Qt.Key_Return)
        settle()
        assert value(pane, 'taskFilter') == 'other-ui', value(pane, 'taskFilter')
        assert not popup_visible(combo)
        # A closed selector resumes periodic polling, without changing its selection.
        before = len(submissions('snapshot'))
        pump(lambda: len(submissions('snapshot')) > before, 'Periodic refresh did not resume')
        settle()
        assert value(pane, 'taskFilter') == 'other-ui'
        batch_combo = find('workbenchBatchScope')
        batch_popup_visible = lambda: popup_visible(batch_combo)
        target = value(pane, 'batches')[-1]['id']
        click('workbenchBatchScope')
        pump(lambda: batch_popup_visible(), 'Batch popup did not open')
        assert invoke('refresh') is False
        assert batch_popup_visible()
        QTest.keyClick(window, Qt.Key_End)
        QTest.keyClick(window, Qt.Key_Return)
        settle()
        assert value(pane, 'batchId') == target
        assert not batch_popup_visible()

    elif scenario == 'parts':
        snapshot = wb.snapshot(first, 'coverage-ui')
        item = snapshot['items'][0]
        position = str(item['position'])
        assert 'Delvis granskat' in value(find('workbenchCoverage_' + position), 'text')
        assert find('workbenchRetry_' + position).isVisible()
        click('workbenchInspect_' + position); settle()
        assert submissions('source_parts')[-1] == {'item_id': item_id}
        text = value(find('workbenchOriginal'), 'text')
        assert 'Kanonisk resurs: https://example.org/article\n' in text
        assert 'Ursprunglig adress: https://example.org/article#discovery' in text
        assert 'Upptäcktsankare: discovery' in text
        for label in ['Text', 'Artikel', 'Kommentarer', 'Länkar', 'Bild', 'Video', 'Ljud']:
            assert label + ' · ' in text, label
        assert 'Video saknas i underlaget' in text
        click('workbenchPart_TEXT')
        click('workbenchPartEvidence_0'); settle()
        assert 'Saved original text' in value(find('workbenchOriginal'), 'text')
        assert submissions('observation')[-1]['expected_version']
        click('workbenchPart_VIDEO')
        assert 'Video saknas' in value(find('workbenchOriginal'), 'text')
        click('workbenchSection_0'); settle()
        old_observation = wb.snapshot(first)['items'][0]['observation_id']
        click('workbenchRetry_' + position); settle()
        result = wb.snapshot(first)['items'][0]
        assert result['state'] == 'PENDING' and result['observation_id'] == old_observation
        assert result['coverage']['TEXT']['evidence']
        assert not submissions('claim_source') and not submissions('complete_source')
        assert 'läst' not in value(pane, 'notice').lower()

    elif scenario == 'aggregate':
        click('workbenchSection_5'); settle()
        assert submissions('delivery_summary')[-1] == {'task': 'coverage-ui'}
        delivery = value(pane, 'deliveryData')
        assert delivery['source_counts']['total'] == 2
        assert delivery['source_counts']['pending'] == 1
        assert not delivery['source_coverage_complete']
        text = value(find('workbenchDelivery'), 'text')
        assert '1/2 fullt granskade' in text and '1 väntande' in text
        assert 'Vald källkö (separat urval): Läst gren' in text
        assert 'källkön färdig' in text and 'obligatorisk' in text
        click('workbenchSection_0'); settle()
        third = batch('Valfri gren', 'https://example.org/optional', task='')
        pane.setProperty('batchId', third); invoke('refresh'); settle()
        click('workbenchBranchRequired')
        assert not find('workbenchLinkBatch').isEnabled()
        find('workbenchOmissionReason').setProperty('text', 'Fristående jämförelse utanför kravets underlag')
        pane.setProperty('branchDraft', 'jämförelse')
        click('workbenchLinkBatch'); settle()
        args = submissions('link_batch')[-1]
        assert args['task'] == 'coverage-ui' and args['batch_id'] == third
        assert args['required'] is False and args['reason'] and args['branch'] == 'jämförelse'
        pane.setProperty('linksDraft', 'https://example.org/new-selected-task')
        click('workbenchCreate'); settle()
        assert submissions('create_batch')[-1]['task'] == 'coverage-ui'
        click('workbenchSection_5'); settle()
        delivery = value(pane, 'deliveryData')
        assert delivery['batch_count'] == 4 and delivery['source_counts']['total'] == 4
        text = value(find('workbenchDelivery'), 'text')
        assert 'valfri' in text and 'jämförelse' in text and 'Fristående jämförelse' in text
        assert find('workbenchTaskScope').isVisible()

    elif scenario == 'large':
        pane.setWidth(900); pane.setHeight(650); window.resize(900, 650)
        position = str(wb.snapshot(first)['items'][0]['position'])
        click('workbenchInspect_' + position); settle()
        click('workbenchPart_TEXT')
        evidence = wb.source_parts(item_id)['coverage']['TEXT']['evidence']
        assert len(evidence) == 64
        def visible_references():
            return [x for x in descendants(window.contentItem()) if x.isVisible() and x.objectName().startswith('workbenchPartEvidence_')]
        assert len(visible_references()) == 4
        assert find('workbenchOriginalViewport').height() >= 140, find('workbenchOriginalViewport').height()
        click('workbenchEvidenceNext')
        assert value(pane, 'partEvidenceOffset') == 4
        click('workbenchPartEvidence_4'); settle()
        assert submissions('observation')[-1]['observation_id'] == evidence[4]['observation_id']
        assert submissions('observation')[-1]['expected_version'] == evidence[4]['version']
        assert 'Review number 4' in value(find('workbenchOriginal'), 'text')
        for page in range(2, 16):
            click('workbenchEvidenceNext')
            assert value(pane, 'partEvidenceOffset') == page * 4
            assert len(visible_references()) == 4
        assert not find('workbenchEvidenceNext').isEnabled()
        click('workbenchPartEvidence_63'); settle()
        assert submissions('observation')[-1]['expected_version'] == evidence[63]['version']
        assert 'Review number 63' in value(find('workbenchOriginal'), 'text')
        assert find('workbenchOriginalViewport').height() >= 140
        click('workbenchEvidencePrevious')
        assert value(pane, 'partEvidenceOffset') == 56

    elif scenario == 'missing':
        bridge.hold = True
        invoke('refresh')
        assert value(pane, 'busy')
        assert not find('workbenchTaskScope').isEnabled()
        assert not find('workbenchBatchScope').isEnabled()
        bridge.hold = False; bridge.missing = True; settle()
        item = value(pane, 'items')[0]
        assert item['state'] == 'READ' and 'coverage_state' not in item
        assert 'Täckning okänd' in invoke('coverageLabel', item)
        assert 'Full täckning' not in invoke('coverageLabel', item)
        assert invoke('canRetry', item) is True
        click('workbenchInspect_' + str(item['position'])); settle()
        assert 'Ofullständigt täckningssvar' in value(pane, 'notice')
        assert 'Täckning okänd' in value(find('workbenchOriginal'), 'text')
        click('workbenchSection_5'); settle()
        assert 'Källtäckning okänd' in value(find('workbenchDelivery'), 'text')
        assert 'redo för granskning' not in value(pane, 'notice')
        assert service.submit('complete_source', {})['reason'] == 'UI_OPERATION_NOT_AVAILABLE'
        assert service.submit('claim_source', {})['reason'] == 'UI_OPERATION_NOT_AVAILABLE'
    else:
        raise AssertionError(scenario)
    assert not warnings, '\n'.join(warnings)
    print(json.dumps({'scenario': scenario, 'status': 'PASS', 'qml_warnings': 0}), flush=True)
finally:
    pane.setVisible(False)
    pane.setParentItem(None)
    pane.deleteLater()
    service._POOL.shutdown(wait=True, cancel_futures=True)
    window.close()
    app.processEvents()
'''


class ResearchCoverageUiTests(unittest.TestCase):
    def run_scenario(self, scenario):
        with tempfile.TemporaryDirectory(prefix='gg-coverage-ui-') as scratch:
            with ArtifactBudget(scratch) as budget:
                owned = budget.path
                env = os.environ.copy()
                env.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                           QT_QUICK_CONTROLS_STYLE='Basic', PYTHONDONTWRITEBYTECODE='1',
                           TEMP=str(owned), TMP=str(owned),
                           GG_DESKTOP_STATE_ROOT=str(owned / 'state'),
                           GG_DESKTOP_DATA_ROOT=str(owned / 'data'),
                           GG_RESEARCH_DESK_ROOT=str(owned / 'desk'),
                           GG_RESEARCH_JOBS_ROOT=str(owned / 'jobs'),
                           GG_RESEARCH_TOOLS_ROOT=str(owned / 'tools'),
                           GG_COVERAGE_UI_SCENARIO=scenario)
                result = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-X', 'faulthandler', '-c', HARNESS],
                                        cwd=PROJECT, env=env, capture_output=True, text=True,
                                        encoding='utf-8', timeout=45)
                budget.check_budget()
                self.assertLess(len(result.stdout.encode('utf-8')) + len(result.stderr.encode('utf-8')), 32768)
                self.assertEqual(result.returncode, 0, result.stdout[-1000:] + '\n' + result.stderr[-6000:])
                self.assertIn('"status": "PASS"', result.stdout)
            self.assertFalse(owned.exists(), 'Owned test scratch was not cleaned')

    def test_scope_popups_survive_periodic_and_manual_refresh_and_resume_polling_after_selection(self):
        self.run_scenario('selectors')

    def test_part_inspection_real_evidence_and_explicit_partial_read_retry(self):
        self.run_scenario('parts')

    def test_full_task_delivery_required_and_optional_branches_and_selected_task_creation(self):
        self.run_scenario('aggregate')

    def test_pending_scope_controls_and_missing_coverage_do_not_claim_full_reading(self):
        self.run_scenario('missing')

    def test_sixty_four_retained_reviews_page_evidence_and_keep_original_viewport_usable(self):
        self.run_scenario('large')


if __name__ == '__main__':
    unittest.main()
