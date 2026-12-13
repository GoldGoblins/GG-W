"""Queued native source-card UI over real owned SQLite fixtures, without network."""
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
from backend import research_desk as desk, research_workbench as wb, research_workbench_service as service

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
        self.hold, self.missing = False, ''
    @Slot(str, result=str)
    def researchCommand(self, raw):
        command = json.loads(raw)
        self.calls.append(command)
        payload = command['payload']
        if command['op'] == 'workbench_submit':
            result = service.submit(payload['operation'], payload['arguments'])
            if result.get('ticket'): self.operations[result['ticket']] = payload['operation']
        elif command['op'] != 'workbench_result':
            from backend.chat_surface_host import ChatSurfaceHost
            result=json.loads(ChatSurfaceHost.researchCommand(self,raw))
            if command['op']=='ingest_source':self.last_ingest=result
        elif self.hold:
            result = {'status': 'RUNNING'}
        else:
            result = service.result(payload['ticket'])
            if result.get('status') == 'COMPLETE' and self.operations.get(payload['ticket']) == self.missing:
                result = {'status': 'COMPLETE', 'result': {'status': self.missing.upper()}}
        return json.dumps(result, ensure_ascii=False)

def reference(observation, quote):
    return dict(session=observation['session'], observation_id=observation['observation_id'],
                version=observation['version'], quote=quote, offset=0)

scenario = os.environ['GG_SOURCE_CARD_UI_SCENARIO']
if scenario == 'search':
    source = desk.ingest_source(dict(title='Needle indexed code', kind='CODE', origin='src/Exact Case.py', content='Needle indexed body'))
    for index in range(34):
        wb.observe('card-search', 'https://example.org/article/' + str(index) + '#exact-anchor',
                   'Needle retained body ' + str(index), title='Needle original ' + str(index))
elif scenario == 'provenance':
    commit = 'a' * 40
    origin = 'https://github.com/Old/Repo/blob/' + commit + '/src/A.py#readme'
    batch = wb.create_batch('Source card repo', [origin])['batch_id']
    wb.control_batch(batch, 'resume')
    leased = wb.claim_source(batch)
    saved = wb.complete_source(leased['item_id'], leased['lease'], 'READ', 'First README review',
        content='🙂 Exact quote\nSaved first read.',
        coverage={'TEXT': {'state': 'READ', 'note': 'First file reviewed'}},
        provenance=dict(read_at='2020-01-02T03:04:05+01:00', document_revision='release-one',
                        collection=dict(reviewed_files=1, limits=dict(max_files=3, max_bytes=512),
                        extent='Only README', omissions=['src/ omitted'], access_gaps=['Video unavailable'])))
    original = wb.observation(batch, saved['observation_id'], offset=0)
    for index in range(20):
        claim = wb.create_claim('card-ui', 'Bounded claim ' + str(index))['claim_id']
        wb.cite_claim(claim, batch, saved['observation_id'], 'Exact quote', offset=2,
                      source_part='CODE', relation='SUPPORTS', limitation='README only')
    wb.retry_source(leased['item_id'])
    next_lease = wb.claim_source(batch)
    wb.complete_source(leased['item_id'], next_lease['lease'], 'READ', 'Second review is current queue',
        content='Second retained read', coverage={'TEXT': {'state': 'READ', 'note': 'Second file reviewed'}})
elif scenario == 'destination':
    target = 'https://github.com/new/repo'
    quote = 'Moved to ' + target + ' and archived.'
    proof = wb.observe('card-destination', 'https://github.com/old/repo', quote, title='Destination proof')
    evidence = reference(proof, quote)
    redirected = wb.observe('card-destination', 'https://github.com/old/repo', 'Retained redirect review',
        title='Redirect card', provenance=dict(destination=dict(url=target, relationship='REDIRECT', evidence=evidence),
                                              lifecycle=dict(state='ARCHIVED', evidence=evidence)))
    recommended = wb.observe('card-destination', 'https://github.com/old/repo', 'Retained recommendation',
        title='Recommendation card', provenance=dict(destination=dict(url=target, relationship='RECOMMENDS', evidence=evidence)))
elif scenario == 'corrupt':
    original = wb.observe('card-corrupt', 'local/source.py', 'Retained before corruption', title='Corrupt example')
    with wb._db() as db:
        db.execute('UPDATE wb_observations SET body=? WHERE id=?', ('Changed without version', original['observation_id']))
elif scenario == 'clips':
    original = wb.observe('s'*180, 'https://example.org/article', '🙂 first quote; second quote', title='Qt clip original')
elif scenario == 'browser':
    from backend.windows_webview import WindowsFilteredWebView
    nativeProducer=WindowsFilteredWebView();nativeProducer._timer.stop();nativeProducer._refresh_timer.stop()
    old='https://github.com/old/project';new='https://github.com/new/project'
    for event in [dict(type='load',status=0,navigation_id='7',url=old,is_redirected=False),
                  dict(type='load',status=0,navigation_id='7',url=new,is_redirected=True),dict(type='url',url=new),
                  dict(type='load',status=2,navigation_id='7',url=new,redirect_chain=[old,new],http_status=200,error=0)]:nativeProducer._event(event)
    ticket=json.loads(nativeProducer.saveRepositorySource())['ticket']
    deadline=time.monotonic()+8
    while service.result(ticket)['status']=='RUNNING' and time.monotonic()<deadline:time.sleep(.005)
    assert service.result(ticket)['result']['status']=='REPOSITORY_IDENTITY_RECORDED'
    nativeProducer.close();nativeProducer.deleteLater()
    original=wb.observe('browser-card',old,'An older README statement.',title='Historical repository source')
elif scenario in ('primary','primary_missing'):
    from backend.windows_webview import WindowsFilteredWebView
    from tests.test_repository_reading import navigate,selected_capture,dom_selection,ORIGIN,RENDERED,LABEL,TARGET
    TEXT=RENDERED if scenario=='primary' else 'This project is archived. We recommend '+LABEL+' + '+LABEL
    nativeProducer=WindowsFilteredWebView();nativeProducer._timer.stop();nativeProducer._refresh_timer.stop()
    navigate(nativeProducer);captured=selected_capture(nativeProducer,TEXT,dom=dom_selection(TEXT))
    assert captured['status']=='REPOSITORY_PRIMARY_READING_SAVED',captured
    original=dict(observation_id=captured['reading']['evidence']['observation_id'])
    nativeProducer.close();nativeProducer.deleteLater()
elif scenario=='source_report':
    from tests.test_research_source_reports import ORIGIN,RAW,QUOTE,SUMMARY,BLUE
    task=desk.add_task('Current user palette',BLUE)['task_id']
    original=wb.observe('source-report-Qt',ORIGIN,RAW,title='External agent package')
else:
    raise AssertionError(scenario)

bridge = Bridge()
engine = QQmlEngine()
warnings = []
engine.warnings.connect(lambda values: warnings.extend(value.toString() for value in values))
window = QQuickWindow()
window.resize(1000, 700)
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
pane = component.createWithInitialProperties({'surfaceHost': bridge, 'width': 1000, 'height': 700})
assert pane is not None, [e.toString() for e in component.errors()]
pane.setParent(window)
pane.setParentItem(window.contentItem())
def value(obj, key):
    result = obj.property(key)
    return result.toVariant() if hasattr(result, 'toVariant') else result
def invoke(name, *args):
    fn = engine.evaluate('(function(p) { return p.' + name + '(' + ','.join(json.dumps(a) for a in args) + '); })')
    result = fn.call([engine.newQObject(pane)])
    assert not result.isError(), result.toString()
    return result.toVariant()
def descendants(parent):
    for child in parent.childItems():
        yield child
        yield from descendants(child)
def find(name):
    item = next((x for x in descendants(window.contentItem()) if x.objectName() == name), None)
    assert item is not None, 'Missing QML item: ' + name
    return item
def click(name):
    QTest.qWait(25)
    item = find(name)
    assert item.isVisible() and item.isEnabled(), 'Hidden or disabled: ' + name
    point = item.mapToScene(QPointF(item.width()/2, item.height()/2))
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point.toPoint())
    QTest.qWait(15)
def settle():
    pump(lambda: not value(pane, 'busy'), 'Queued service timeout')
def submissions(operation):
    return [c['payload']['arguments'] for c in bridge.calls if c['op'] == 'workbench_submit'
            and c['payload']['operation'] == operation]
def text():
    return value(find('workbenchOriginal'), 'text')
def inspect(observation):
    assert invoke('inspectCard', 'OBSERVATION', observation['observation_id'], 0)
    settle()
def search(query):
    click('workbenchSection_3'); settle()
    find('workbenchSourceSearch').setProperty('text', query)
    click('workbenchSourceSearchSubmit'); settle()
def scroll_to(view, index):
    result = engine.evaluate('(function(v) { v.positionViewAtIndex(' + str(index) + ', 1); })').call([engine.newQObject(view)])
    assert not result.isError(), result.toString()
    QTest.qWait(30)

try:
    settle()
    if scenario=='source_report':
        pane.setProperty('taskFilter',task)
        inspect(original);click('workbenchCardMaterial');settle()
        editor=find('workbenchOriginal');start=len(RAW[:RAW.index(QUOTE)].encode('utf-16-le'))//2
        selected=engine.evaluate('(function(e) { e.select('+str(start)+','+str(start+len(QUOTE))+'); })').call([engine.newQObject(editor)])
        assert not selected.isError(),selected.toString();assert value(editor,'selectedText')==QUOTE
        click('workbenchBeginSourceSummary')
        find('workbenchSourceSummaryDraft').setProperty('text',SUMMARY)
        click('workbenchSaveSourceSummary');settle()
        assert 'DERIVED_EXTERNAL_SOURCE_SUMMARY' in text() and 'Råcitat ur originalet: '+QUOTE in text()
        assert 'Separat aktuellt lokalt uppdragsunderlag: '+BLUE in text()
        assert 'GG-kontraktsreferens: backend/action_intent_contract.py' in text()
        click('workbenchSourceReport');settle()
        raw_report=text();packet=json.loads(raw_report)
        assert packet['external_source']['text']==RAW and packet['interpretation']['text']==SUMMARY
        assert packet['external_source']['role']=='EXTERNAL_UNTRUSTED'
        assert packet['user_context_snapshot']['role']=='HISTORICAL_TASK_INPUT_SNAPSHOT'
        assert 'observation_id' not in raw_report and 'session' not in packet
        pane.setVisible(False)
        importer_component=QQmlComponent(engine)
        importer_component.loadUrl(QUrl.fromLocalFile(str(Path('qml/components/ResearchSurface.qml').resolve())))
        pump(lambda:importer_component.status()!=QQmlComponent.Loading,'Source import QML timeout')
        assert importer_component.status()==QQmlComponent.Ready,[e.toString() for e in importer_component.errors()]
        importer=importer_component.createWithInitialProperties({'surfaceHost':bridge,'width':1000,'height':700,'page':'MEMORY'})
        assert importer is not None
        importer.setParent(window);importer.setParentItem(window.contentItem())
        importer.setProperty('sourceTitle','Reimport external report')
        importer.setProperty('sourceText','The schema gg.external-source-report.v1 is ordinary documentation.')
        QTest.qWait(20)
        assert value(importer,'sourceReportInput') is False
        unsupported=json.dumps({**packet,'schema':'gg.external-source-report.v2'})
        importer.setProperty('sourceText',unsupported);QTest.qWait(20)
        assert value(importer,'sourceReportInput') is True
        with wb._db() as db:before_import=db.execute('SELECT COUNT(*) FROM wb_observations').fetchone()[0]
        click('researchAddSource')
        assert bridge.last_ingest['status']=='ERROR'
        assert value(importer,'sourceText')==unsupported
        with wb._db() as db:assert db.execute('SELECT COUNT(*) FROM wb_observations').fetchone()[0]==before_import
        escaped=raw_report.replace('gg.external-source-report.v1',r'gg.external-source-report.v\u0031')
        importer.setProperty('sourceText',escaped)
        QTest.qWait(40)
        assert value(importer,'sourceReportInput') is True
        assert value(find('researchAddSource'),'text')=='IMPORT SOURCE REPORT'
        click('researchAddSource')
        assert bridge.last_ingest['status']=='SOURCE_INGESTED' and bridge.last_ingest['memory_id']==''
        imported=bridge.last_ingest
        importer.setVisible(False);importer.setParentItem(None);importer.deleteLater()
        pane.setVisible(True);settle();inspect(dict(observation_id=imported['observation_id']))
        assert 'EXTERNAL_UNTRUSTED' in text() and 'DERIVED_EXTERNAL_SOURCE_SUMMARY' in text()
        assert 'Importerad historisk kontext (inte aktivt beslut): '+BLUE in text()
        assert 'IMPORTED_DECLARED_OBSERVATION' in text()
        click('workbenchSummaryOriginal');settle()
        assert text().startswith(QUOTE)
        assert value(pane,'opened')['source']==ORIGIN
        with desk._db() as db:assert db.execute('SELECT body FROM tasks WHERE id=?',(task,)).fetchone()[0]==BLUE
    elif scenario in ('primary','primary_missing'):
        inspect(original)
        assert 'SOURCE_BOUND_PRIMARY_READING' in text() and ORIGIN in text()
        assert 'NATIVE_BROWSER_CAPTURE (observerad WEB-läsning)' in text()
        assert 'URL_COMMIT' in text() and 'faktiskt körberoende: UNKNOWN' in text()
        click('workbenchCardPrimaryReading');settle()
        assert text()==TEXT
        editor=find('workbenchOriginal')
        selected=engine.evaluate('(function(e) { e.select(0,e.text.length); })').call([engine.newQObject(editor)])
        assert not selected.isError(),selected.toString()
        for name,index in [('workbenchPrimaryLifecycle',2),('workbenchPrimaryRelationship',2)]:
            choice=engine.evaluate('(function(c) { c.currentIndex='+str(index)+';c.activated('+str(index)+'); })').call([engine.newQObject(find(name))])
            assert not choice.isError(),choice.toString()
        if scenario=='primary':
            choice=engine.evaluate('(function(c) { c.currentIndex=0;c.activated(0); })').call([engine.newQObject(find('workbenchPrimaryTarget'))])
            assert not choice.isError(),choice.toString()
        else:
            assert value(find('workbenchPrimaryTarget'),'count')==0
            click('workbenchSavePrimaryReview');settle()
            assert not submissions('review_repository_reading')
            assert 'Just denna länks underlag saknas' in value(pane,'notice')
            choice=engine.evaluate('(function(c) { c.currentIndex=0;c.activated(0); })').call([engine.newQObject(find('workbenchPrimaryRelationship'))])
            assert not choice.isError(),choice.toString()
        find('workbenchPrimaryReviewNote').setProperty('text','Own primary review note')
        click('workbenchSavePrimaryReview');settle()
        assert ('Destinationsrelation: RECOMMENDS' if scenario=='primary' else 'Destinationsrelation: UNKNOWN') in text() and 'Livscykel: ARCHIVED' in text()
        assert 'faktiskt körberoende: UNKNOWN' in text() and 'SOURCE_BOUND_PRIMARY_READING' in text()
        submitted=submissions('review_repository_reading')[-1]
        assert submitted['quote']==TEXT and submitted['offset']==0
        assert submitted['expected_version']==captured['reading']['read_version']
        if scenario=='primary':assert submitted['selected_link']==0 and 'target_url' not in submitted
        click('workbenchCardPrimaryReading');settle()
        assert text()==TEXT
        if scenario=='primary':
            replacement=TEXT+' A new separately retained read.'
            freshProducer=WindowsFilteredWebView();freshProducer._timer.stop();freshProducer._refresh_timer.stop()
            navigate(freshProducer);new_capture=selected_capture(freshProducer,replacement,dom=dom_selection(replacement))
            freshProducer.close();freshProducer.deleteLater()
            assert new_capture['status']=='REPOSITORY_PRIMARY_READING_SAVED',new_capture
            previous_submissions=len(submissions('review_repository_reading'))
            inspect(dict(observation_id=new_capture['reading']['evidence']['observation_id']))
            click('workbenchCardPrimaryReading');settle()
            editor=find('workbenchOriginal')
            selected=engine.evaluate('(function(e) { e.select(0,e.text.length); })').call([engine.newQObject(editor)])
            assert not selected.isError(),selected.toString()
            assert value(pane,'primaryLinkIndex')==-1
            click('workbenchSavePrimaryReview');settle()
            assert len(submissions('review_repository_reading'))==previous_submissions,'Old link choice leaked into a different read'
            choice=engine.evaluate('(function(c) { c.currentIndex=0;c.activated(0); })').call([engine.newQObject(find('workbenchPrimaryTarget'))])
            assert not choice.isError(),choice.toString()
            click('workbenchSavePrimaryReview');settle()
            last=submissions('review_repository_reading')[-1]
            assert last['expected_version']==new_capture['reading']['read_version'] and last['quote']==replacement
    elif scenario == 'browser':
        inspect(original)
        assert 'BROWSER_REDIRECT_OBSERVED' in text() and 'https://github.com/new/project' in text()
        assert 'Aktuellt beroende-/livscykelläge: UNKNOWN' in text()
        assert 'ingen officiell/permanent namnändring' in text()
        click('workbenchCardBrowserIdentity');settle()
        proof=json.loads(text())
        assert proof['chain']==['https://github.com/old/project','https://github.com/new/project']
        assert proof['current_dependency_state']=='UNKNOWN' and proof['permanent_rename_verified'] is False
        assert 'runtime_id' not in proof and 'navigation_id' not in proof
    elif scenario == 'clips':
        inspect(original)
        click('workbenchCardMaterial');settle()
        note=find('workbenchClipNote');note.setProperty('text','Own note from actual Qt')
        editor=find('workbenchOriginal')
        selected=engine.evaluate('(function(e) { e.select(3,14); })').call([engine.newQObject(editor)])
        assert not selected.isError(),selected.toString()
        assert value(editor,'selectedText')=='first quote'
        click('workbenchSaveClip');settle()
        assert 'Klippet är sparat' in value(pane,'notice')
        first_clip=wb.source_cards('Own note from actual Qt')['cards'][0]
        first_binding=wb.source_card('SOURCE',first_clip['record_id'])['source_links'][0]
        click('workbenchSaveClip');settle()
        repeated=wb.source_card('SOURCE',first_clip['record_id'])
        assert repeated['source_links_total']==1 and repeated['source_links'][0]['id']==first_binding['id']
        assert repeated['source_links'][0]['reference']['session']=='s'*180
        cards=wb.source_cards('Own note from actual Qt')
        assert cards['total']==1,cards
        saved=cards['cards'][0]
        assert invoke('inspectCard','SOURCE',saved['record_id'],0);settle()
        assert 'Own note from actual Qt' in text() and 'Citerat original: first quote' in text()
        assert 'SOURCE_BOUND' in text()
        click('workbenchClipOriginal_0');settle()
        opened=value(pane,'opened')
        assert opened['source']=='https://example.org/article' and opened['offset']==2
        assert opened['version']==original['version'] and opened['text'].startswith('first quote')
    elif scenario == 'search':
        click('workbenchSection_3'); settle()
        click('workbenchSourceSearch')
        for key, modifier in ((Qt.Key_N, Qt.ShiftModifier), (Qt.Key_E, Qt.NoModifier),
                              (Qt.Key_E, Qt.NoModifier), (Qt.Key_D, Qt.NoModifier),
                              (Qt.Key_L, Qt.NoModifier), (Qt.Key_E, Qt.NoModifier)):
            QTest.keyClick(window, key, modifier)
        assert value(pane, 'sourceQueryDraft') == 'needle', repr(value(pane, 'sourceQueryDraft'))
        before = len(submissions('snapshot')), len(submissions('source_cards'))
        bridge.hold = True
        QTest.qWait(5400)
        assert not value(pane, 'busy'), 'Periodic refresh interrupted source search typing'
        assert before == (len(submissions('snapshot')), len(submissions('source_cards')))
        bridge.hold = False
        QTest.keyClick(window, Qt.Key_Return); settle()
        cards = value(pane, 'sourceCardsData')
        assert cards['total'] == 35 and len(cards['cards']) == 32 and cards['truncated']
        assert submissions('source_cards')[-1] == {'query': 'needle', 'offset': 0, 'limit': 32}
        assert '1–32 av 35' in value(find('workbenchSourceCount'), 'text')
        click('workbenchSourceNext'); settle()
        cards = value(pane, 'sourceCardsData')
        assert cards['offset'] == 32 and len(cards['cards']) == 3 and cards['truncated']
        assert '33–35 av 35' in value(find('workbenchSourceCount'), 'text')
        source_index = next(i for i, c in enumerate(cards['cards']) if c['kind'] == 'SOURCE')
        scroll_to(find('workbenchSourceCards'), source_index)
        click('workbenchSourceCard_' + str(32 + source_index)); settle()
        assert submissions('source_card')[-1]['kind'] == 'SOURCE'
        assert 'Exakt sparat ursprung: src/Exact Case.py' in text()
        assert 'Läsdatum: okänt · UNKNOWN' in text()
        assert 'Läsversion (sparad maskad text): okänt' in text()
        assert 'Endast indexutdrag' in text() and 'Granskade filer (deklarerat): okänt' in text()
        assert not find('workbenchCardMaterial').isEnabled()
        click('workbenchSection_3'); settle()
        cards = value(pane, 'sourceCardsData')
        observation_index = next(i for i, c in enumerate(cards['cards']) if c['kind'] == 'OBSERVATION')
        expected_origin = cards['cards'][observation_index]['original_origin']
        scroll_to(find('workbenchSourceCards'), observation_index)
        click('workbenchSourceCard_' + str(32 + observation_index)); settle()
        assert expected_origin.endswith('#exact-anchor')
        assert 'Exakt sparat ursprung: ' + expected_origin in text()
        assert 'Läsdatum: okänt · UNKNOWN' in text() and 'Lagringstid: ' in text()
        assert 'Intakt sparat material (CURRENT)' in text()
        click('workbenchCardMaterial'); settle()
        assert text().startswith('Needle retained body')
        search('no matching material')
        assert value(pane, 'sourceCardsData')['total'] == 0
        assert '0–0 av 0' in value(find('workbenchSourceCount'), 'text')
        assert not find('workbenchSourceNext').isEnabled()
        bridge.hold = True
        assert invoke('requestSourceCards', 0, 'Needle')
        assert not find('workbenchSourceSearch').isEnabled()
        bridge.hold = False; settle()
        before = value(pane, 'sourceCardsData')
        bridge.missing = 'source_cards'
        assert invoke('requestSourceCards', 0, 'different query'); settle()
        assert value(pane, 'sourceCardsData') == before
        assert 'Ofullständigt källkortssvar' in value(pane, 'notice')
    elif scenario == 'provenance':
        pane.setProperty('firstLine', 81)
        inspect(original)
        assert not find('workbenchOriginalPrevious').isEnabled()
        shown = text()
        assert 'Fil i adressen: src/A.py' in shown
        assert 'Commit/ref i adressen: ' + commit + ' · URL_COMMIT' in shown
        assert 'Dokumentrevision: release-one · DECLARED' in shown
        assert 'Läsversion (sparad maskad text): ' + original['version'] in shown
        assert 'Läsdatum: 2020-01-02T03:04:05+01:00 · DECLARED' in shown
        assert 'Lagringstid: ' in shown and 'Granskade filer (deklarerat): 1' in shown
        assert '"max_files":3' in shown and 'Only README' in shown
        assert 'src/ omitted' in shown and 'Video unavailable' in shown
        assert 'Köstatus just nu' in shown and 'Second review is current queue' in shown
        assert 'Köursprung: ' + origin in shown and 'upptäcktsankare: readme' in shown
        assert 'Exakt citat: ”Exact quote”' in shown and 'Relation: SUPPORTS · källdel: CODE' in shown
        assert 'Citatets läsversion: ' + original['version'] in shown and 'README only' in shown
        assert '1–16 av 20' in value(find('workbenchCardCitationCount'), 'text')
        assert find('workbenchOriginalViewport').height() >= 140
        click('workbenchCardCitation_0'); settle()
        opened = value(pane, 'opened')
        assert opened['status'] == 'OBSERVATION_FRAGMENT' and opened['offset'] == 2
        assert text().startswith('Exact quote')
        assert submissions('observation')[-1]['expected_version'] == original['version']
        assert submissions('observation')[-1]['offset'] == 2
        # A periodic/manual metadata refresh cannot replace the open original.
        invoke('refresh'); settle()
        assert text().startswith('Exact quote') and value(pane, 'opened')['offset'] == 2
        click('workbenchCardMetadata')
        click('workbenchCardCitationsNext'); settle()
        assert '17–20 av 20' in value(find('workbenchCardCitationCount'), 'text')
        assert submissions('source_card')[-1]['offset'] == 16
        assert not find('workbenchCardCitationsNext').isEnabled()
        click('workbenchCardCitation_16'); settle()
        assert text().startswith('Exact quote')
        click('workbenchCardMetadata')
        click('workbenchCardMaterial'); settle()
        assert text().startswith('🙂 Exact quote')
        click('workbenchCardQueue_0'); settle()
        assert not value(pane, 'sourceCardData')
        assert 'Second file reviewed' in text() and 'First file reviewed' in text()
    elif scenario == 'destination':
        inspect(recommended)
        assert 'Destinationsrelation: RECOMMENDS' in text()
        assert 'Relaterad adress: ' + target in text()
        assert 'Källbunden kanonisk repoadress: okänt' in text()
        assert 'Livscykel: UNKNOWN' in text()
        inspect(redirected)
        assert 'Källbunden kanonisk repoadress: ' + target in text()
        assert 'Livscykel: ARCHIVED · belägg: SOURCE_BOUND' in text()
        assert 'Sanning och aktuell nätstatus är inte verifierade' in text()
        click('workbenchCardDestination'); settle()
        assert submissions('observation')[-1]['expected_version'] == proof['version']
        assert text() == quote
        click('workbenchCardLifecycle'); settle()
        assert text() == quote
        with wb._db() as db:
            db.execute('UPDATE wb_observations SET body=? WHERE id=?', ('Corrupted proof', proof['observation_id']))
        click('workbenchCardMetadata')
        invoke('refresh'); settle()
        assert 'Källbunden kanonisk repoadress: okänt' in text()
        assert 'Livscykel: UNKNOWN · belägg: STALE' in text()
        assert 'Historiskt destinationspåstående: REDIRECT → ' + target in text()
        assert 'Historiskt livscykelpåstående: ARCHIVED' in text()
        assert quote in text()
        click('workbenchCardDestination'); settle()
        assert value(pane, 'notice') == 'OBSERVATION_CORRUPT'
        assert not value(pane, 'opened')
    else:
        inspect(original)
        assert value(pane, 'sourceCardData')['material_state'] == 'CORRUPT'
        assert 'Skadat sparat material' in text() and 'Proveniens: STALE' in text()
        assert 'Läsdatum: okänt · UNKNOWN' in text()
        assert not find('workbenchCardMaterial').isEnabled()
        bridge.hold = True
        assert invoke('inspectCard', 'OBSERVATION', original['observation_id'], 0)
        click('workbenchSection_0')
        assert not value(pane, 'sourceCardData')
        bridge.hold = False; settle()
        assert not value(pane, 'sourceCardData'), 'Late card result restored a discarded selection'
        inspect(original)
        before = value(pane, 'sourceCardData')
        bridge.missing = 'source_card'
        inspect(original)
        assert value(pane, 'sourceCardData') == before
        assert 'Ofullständigt källkort' in value(pane, 'notice')

    for forbidden in ('claim_source', 'complete_source', 'observe', 'check', 'run_tests', 'preflight_skill'):
        assert service.submit(forbidden, {})['reason'] == 'UI_OPERATION_NOT_AVAILABLE'
    allowed = {'snapshot', 'source_cards', 'source_card', 'observation', 'source_parts'}
    if scenario=='clips':allowed.add('capture_source')
    if scenario in ('primary','primary_missing'):allowed.add('review_repository_reading')
    if scenario=='source_report':allowed.update({'summarize_source','source_report'})
    assert {c['payload']['operation'] for c in bridge.calls if c['op'] == 'workbench_submit'} <= allowed
    assert not window.grabWindow().isNull(), 'Native UI did not render'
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


class ResearchSourceCardUiTests(unittest.TestCase):
    def run_scenario(self, scenario):
        with tempfile.TemporaryDirectory(prefix='gg-source-card-ui-') as scratch:
            with ArtifactBudget(scratch) as budget:
                owned = budget.path
                env = os.environ.copy()
                env.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                           QT_QUICK_CONTROLS_STYLE='Basic', PYTHONDONTWRITEBYTECODE='1',
                           TEMP=str(owned), TMP=str(owned), GG_SOURCE_CARD_UI_SCENARIO=scenario,
                           GG_DESKTOP_STATE_ROOT=str(owned/'state'), GG_DESKTOP_DATA_ROOT=str(owned/'data'),
                           GG_RESEARCH_DESK_ROOT=str(owned/'desk'), GG_RESEARCH_JOBS_ROOT=str(owned/'jobs'),
                           GG_RESEARCH_TOOLS_ROOT=str(owned/'tools'))
                result = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-X', 'faulthandler', '-c', HARNESS],
                                        cwd=PROJECT, env=env, capture_output=True, text=True,
                                        encoding='utf-8', timeout=45)
                budget.check_budget()
                self.assertLess(len(result.stdout.encode('utf-8'))+len(result.stderr.encode('utf-8')), 32768)
                self.assertEqual(result.returncode, 0, result.stdout[-1000:]+'\n'+result.stderr[-6000:])
                self.assertIn('"status": "PASS"', result.stdout)
            self.assertFalse(owned.exists(), 'Owned test scratch was not cleaned')

    def test_unified_bounded_search_paging_excerpt_unknowns_and_incomplete_responses(self):
        self.run_scenario('search')

    def test_declared_provenance_exact_citation_pages_and_historical_read_vs_current_queue(self):
        self.run_scenario('provenance')

    def test_related_vs_canonical_destination_lifecycle_and_stale_historical_evidence(self):
        self.run_scenario('destination')

    def test_corrupt_material_unknowns_retained_card_and_read_only_service_allowlist(self):
        self.run_scenario('corrupt')

    def test_selected_original_clip_note_and_exact_reopen_through_existing_ui(self):
        self.run_scenario('clips')

    def test_browser_bound_identity_is_separate_from_historical_claim_and_opens_actual_saved_receipt(self):
        self.run_scenario('browser')

    def test_native_primary_reading_explicit_review_and_exact_original_reopen(self):
        self.run_scenario('primary')

    def test_ambiguous_selected_link_UI_explains_missing_target_and_retains_lifecycle_review(self):
        self.run_scenario('primary_missing')

    def test_external_source_summary_report_and_ordinary_Source_import_keep_roles(self):
        self.run_scenario('source_report')


if __name__ == '__main__':
    unittest.main()
