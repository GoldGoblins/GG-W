"""Frozen per-provider observations and independent held source views, no network."""
from __future__ import annotations
import copy
from datetime import datetime,timedelta,timezone
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'AGENTS.md').is_file())
STAGE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.test_artifact_budget import ArtifactBudget
spec=importlib.util.spec_from_file_location('own_osint036',STAGE/'backend/osint_contract.py')
osint=importlib.util.module_from_spec(spec);spec.loader.exec_module(osint)


class SourceViewsTests(unittest.TestCase):
    def setUp(self):
        self.budget=self.enterContext(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        self.enterContext(patch.object(osint,'_collections',{key:[] for key in osint._collections}))
        self.enterContext(patch.object(osint,'_sources',copy.deepcopy(osint._sources)))
        self.enterContext(patch.object(osint,'_histories',{key:[] for key in osint._histories}))
        self.enterContext(patch.object(osint,'_cached_alpr_total',return_value=0))
        self.enterContext(patch.object(osint,'_news_feed_cache',{}))
        for field in ('_camera_index','_camera_lod','_geo_lod','_geo_lod_size','_geo_lod_unlocated'):
            self.enterContext(patch.object(osint,field,{}))
        for field in ('_camera_index_size','_camera_lod_size','_alpr_total'):
            self.enterContext(patch.object(osint,field,0))
        self.enterContext(patch.object(osint,'_read_public',side_effect=AssertionError('NETWORK_FORBIDDEN')))
        self.now=datetime.now(timezone.utc).isoformat()
        self.old=(datetime.now(timezone.utc)-timedelta(minutes=10)).isoformat()

    def test_collection_update_does_not_make_another_layer_current(self):
        quake={'id':'same','lat':10,'lon':20,'time':'event-old'}
        osint._commit_source('earthquakes',([quake],{}),'',self.old)
        before=osint.snapshot()
        osint._commit_source('news',([{'id':'fresh','provider_id':'svt','title':'Own news','published':'new-event'}],{'feeds':[{'id':'svt','provider':'SVT','url':osint.SVT_URL,'status':'OK','last_success_at':self.now}]}),'',self.now)
        after=osint.snapshot()
        self.assertEqual(before['earthquakes'],after['earthquakes'])
        row=after['earthquakes'][0]
        self.assertEqual(row['time'],'event-old')
        self.assertEqual(row['collected_at'],self.old)
        self.assertEqual(row['source_freshness'],'STALE')
        self.assertNotEqual(row['collected_at'],after['news_stream'][0]['collected_at'])

    def test_same_external_identifier_and_link_stay_separate_by_provider(self):
        rows=[{'id':'external-same','provider_id':provider,'source':provider.upper(),'source_url':'https://example.invalid/'+provider,'url':'https://example.invalid/same','title':'Own independent provider','published_epoch':100,'collected_at':stamp}
              for provider,stamp in [('one',self.old),('two',self.now)]]
        feeds=[{'id':provider,'provider':provider.upper(),'url':'https://example.invalid/'+provider,'status':'ERROR' if provider=='one' else 'OK','last_success_at':stamp}
               for provider,stamp in [('one',self.old),('two',self.now)]]
        osint._commit_source('news',(rows,{'feeds':feeds,'error':'one failed'}),'',self.now)
        value=osint.snapshot();self.assertEqual(len(value['news_stream']),2)
        by_provider={row['provider_id']:row for row in value['news_stream']}
        self.assertEqual(by_provider['one']['source_freshness'],'STALE')
        self.assertEqual(by_provider['two']['source_freshness'],'FRESH')
        self.assertNotEqual(by_provider['one']['source_key'],by_provider['two']['source_key'])
        self.assertEqual(by_provider['one']['collected_at'],self.old)
        self.assertEqual(by_provider['two']['collected_at'],self.now)
        news=next(row for row in value['sources'] if row['id']=='news')
        self.assertEqual(news['status'],'PARTIAL')
        self.assertTrue(news['feeds'][0]['stale'])
        self.assertFalse(news['feeds'][1]['stale'])

    def test_evidence_does_not_alias_provider_collision_and_uses_own_health(self):
        rows=[{'id':'same','provider_id':provider,'source':provider.upper(),'source_url':'https://example.invalid/'+provider,'title':'Own','collected_at':stamp}
              for provider,stamp in [('one',self.old),('two',self.now)]]
        feeds=[{'id':provider,'provider':provider.upper(),'url':'https://example.invalid/'+provider,'status':'ERROR' if provider=='one' else 'OK','last_success_at':stamp}
               for provider,stamp in [('one',self.old),('two',self.now)]]
        osint._commit_source('news',(rows,{'feeds':feeds,'error':'one failed'}),'',self.now)
        self.assertEqual(osint.observation_evidence('news','same')['status'],'OBSERVATION_AMBIGUOUS')
        for row in osint._collections['news']:row['id']=row['provider_id']+':same'
        stale=osint.observation_evidence('news','one:same')
        current=osint.observation_evidence('news','two:same')
        self.assertEqual(stale['observed_at'],self.old)
        self.assertEqual(stale['details']['freshness'],'STALE')
        self.assertEqual(current['observed_at'],self.now)
        self.assertEqual(current['details']['freshness'],'FRESH')
        self.assertEqual(current['details']['source_status'],'OK')
        self.assertNotEqual(stale['source_url'],current['source_url'])

    def test_failed_attempt_retains_observation_time_and_unknown_is_not_now(self):
        osint._commit_source('aircraft',([{'id':'air','lat':20,'lon':10,'time':'own-source-time'}],{}),'',self.old)
        osint._sources['aircraft']['fetching']=True
        osint._commit_source('aircraft',None,'Own read failed',self.now)
        before=copy.deepcopy(osint._collections['aircraft'])
        value=osint.snapshot();row=value['aircraft'][0]
        self.assertEqual(osint._collections['aircraft'],before)
        source=next(source for source in value['sources'] if source['id']=='aircraft')
        self.assertEqual(row['collected_at'],self.old)
        self.assertEqual(row['time'],'own-source-time')
        self.assertEqual(source['last_attempt_at'],self.now)
        self.assertEqual(source['last_success_at'],self.old)
        self.assertFalse(source['fetching'])
        self.assertEqual(row['source_freshness'],'STALE')
        raw=osint._normalize_satellites([{'OBJECT_NAME':'OWN','NORAD_CAT_ID':123}])[0]
        self.assertNotIn('lat',raw);self.assertNotIn('lon',raw)

    def test_actual_camera_collectors_keep_same_external_id_per_provider_and_old_time(self):
        seed={'id':'same','source':'OWN SEED','lat':12,'lon':34,'photo':'https://example.invalid/seed.jpg'}
        tfl=[{'id':'same','lat':59,'lon':18,'commonName':'Own TfL','additionalProperties':[{'key':'imageUrl','value':'https://example.invalid/tfl.jpg'}]}]
        fin={'cameraStations':[{'id':'station','geometry':{'coordinates':[18,59]},'cameraPresets':[{'id':'same','imageUrl':'https://example.invalid/fin.jpg','presentationName':'Own FIN'}]}]}
        mode={'fail_tfl':False,'fail_fin':False}
        def read(url,**kwargs):
            if url==osint.TFL_CAM_URL:
                if mode['fail_tfl']:raise OSError('Own TfL unavailable')
                return tfl
            if url==osint.FIN_CAM_URL:
                if mode['fail_fin']:raise OSError('Own FIN unavailable')
                return fin
            raise AssertionError('UNEXPECTED_SOURCE')
        with patch.object(osint,'_load_bundled_cctv',return_value=[seed]),patch.object(osint,'_read_json',side_effect=read):
            with patch.object(osint,'_utc_now',return_value=self.old):
                rows,extra=osint._collect_cameras()
            self.assertEqual(len(rows),3)
            self.assertEqual(len({row['id'] for row in rows}),3)
            self.assertEqual({row['external_id'] for row in rows},{'same'})
            osint._commit_source('cameras',(rows,extra),'',self.old)
            mode['fail_tfl']=True
            with patch.object(osint,'_utc_now',return_value=self.now):
                rows,extra=osint._collect_cameras()
            osint._commit_source('cameras',(rows,extra),'',self.now)
            value=osint.viewport_snapshot({'zoom':12,'bounds':[[-180,-90],[180,90]]})
            by_provider={row['provider_id']:row for row in value['cameras']}
            self.assertEqual(set(by_provider),{'tfl','digitraffic','seed:own seed'})
            self.assertEqual(by_provider['tfl']['collected_at'],self.old)
            self.assertEqual(by_provider['tfl']['source_status'],'ERROR')
            self.assertEqual(by_provider['tfl']['source_freshness'],'STALE')
            self.assertEqual(by_provider['digitraffic']['collected_at'],self.now)
            self.assertEqual(by_provider['digitraffic']['source_url'],osint.FIN_CAM_URL)
            self.assertEqual(by_provider['digitraffic']['source_freshness'],'FRESH')
            self.assertEqual(by_provider['seed:own seed']['collected_at'],'')
            self.assertEqual(by_provider['seed:own seed']['source_url'],seed['photo'])
            self.assertEqual(by_provider['seed:own seed']['source_freshness'],'REFERENCE')
            reference=osint.observation_evidence('cameras',by_provider['seed:own seed']['id'])
            self.assertEqual(reference['observed_at'],'REFERENCE')
            self.assertEqual(reference['provenance'],'REFERENCE')
            current=osint.observation_evidence('cameras',by_provider['digitraffic']['id'])
            self.assertEqual(current['observed_at'],self.now)
            self.assertEqual(current['details']['source_status'],'OK')
            self.assertEqual(current['details']['provider_id'],'digitraffic')
            self.assertEqual(current['details']['external_id'],'same')
            with patch.object(osint,'MAX_CAMERA_RENDER',1):
                limited=osint.viewport_snapshot({'zoom':12,'bounds':[[-180,-90],[180,90]]})
            self.assertEqual(limited['catalog_counts']['cameras'],3)
            self.assertEqual(limited['render_counts']['cameras'],1)
            success=osint._sources['cameras']['last_success_at']
            history=list(osint._histories['cameras'])
            mode['fail_fin']=True
            with patch.object(osint,'_utc_now',return_value=self.now):
                rows,extra=osint._collect_cameras()
            osint._commit_source('cameras',(rows,extra),'',self.now)
            self.assertEqual(osint._sources['cameras']['last_success_at'],success)
            self.assertEqual(osint._histories['cameras'],history)
            self.assertEqual({row['provider_id']:row['collected_at'] for row in rows},
                             {'tfl':self.old,'digitraffic':self.now,'seed:own seed':''})

    def test_seed_with_no_origin_does_not_borrow_collection_url_or_time(self):
        with patch.object(osint,'_load_bundled_cctv',return_value=[{'id':'own','lat':12,'lon':34}]),patch.object(osint,'_read_json',side_effect=OSError('Own providers offline')):
            rows,extra=osint._collect_cameras()
        osint._commit_source('cameras',(rows,extra),'',self.now)
        row=osint.viewport_snapshot({'zoom':12,'bounds':[[-180,-90],[180,90]]})['cameras'][0]
        self.assertEqual(row['source_url'],'')
        self.assertEqual(row['collected_at'],'')
        self.assertEqual(row['source_freshness'],'REFERENCE')
        self.assertEqual(osint.observation_evidence('cameras',row['id'])['source_url'],'')

    def test_actual_adsb_fallback_keeps_both_providers_and_failed_provider_stamp(self):
        mode={'fail_live':False};released=threading.Event()
        def read(url,**kwargs):
            if 'airplanes.live' in url:
                if mode['fail_live']:raise OSError('Own live feed failed')
                self.assertTrue(released.wait(1),'Own second provider never completed')
            else:released.set()
            return json.dumps({'ac':[{'hex':'abc123','flight':'OWN123','lat':59,'lon':18}]}).encode()
        with patch.object(osint,'AIRCRAFT_SAMPLE_POINTS',[(59,18,350)]),patch.object(osint,'_read_map_api',side_effect=read),patch.object(osint,'_read_json',side_effect=OSError('Own OpenSky offline')):
            with patch.object(osint,'_utc_now',return_value=self.old):
                rows,extra=osint._collect_aircraft()
            self.assertEqual(len(rows),2)
            self.assertEqual({row['external_id'] for row in rows},{'abc123'})
            self.assertEqual(len({row['id'] for row in rows}),2)
            osint._commit_source('aircraft',(rows,extra),'',self.old)
            mode['fail_live']=True
            with patch.object(osint,'_utc_now',return_value=self.now):
                rows,extra=osint._collect_aircraft()
            osint._commit_source('aircraft',(rows,extra),'',self.now)
            value=osint.viewport_snapshot({'zoom':12,'bounds':[[-180,-90],[180,90]]})
            by_provider={row['provider_id']:row for row in value['aircraft']}
            self.assertEqual(by_provider['api.airplanes.live']['collected_at'],self.old)
            self.assertEqual(by_provider['api.airplanes.live']['source_freshness'],'STALE')
            self.assertEqual(by_provider['api.adsb.lol']['collected_at'],self.now)
            self.assertEqual(by_provider['api.adsb.lol']['source_freshness'],'FRESH')
            for row in value['aircraft']:
                self.assertIn(row['provider_id'],row['source_url'])
                self.assertNotEqual(row['source_url'],osint.OPENSKY_URL)
            signals={row['provider_id']:row for row in value['stream'] if row['kind']=='aircraft'}
            self.assertEqual(signals['api.adsb.lol']['source_url'],by_provider['api.adsb.lol']['source_url'])
            self.assertEqual(signals['api.airplanes.live']['collected_at'],self.old)
            self.assertEqual(osint._sources['aircraft']['status'],'PARTIAL')

    def test_real_qml_provider_identity_held_time_and_independent_updates(self):
        script=r'''
import json,os,sys
from pathlib import Path
from PySide6.QtCore import QCoreApplication,QEvent,QObject,QUrl,Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlExpression
from PySide6.QtQuick import QQuickItem
root=Path(os.environ['OWN_OSINT_ROOT']);stage=Path(os.environ['OWN_OSINT_STAGE'])
app=QGuiApplication([]);engine=QQmlEngine();warnings=[]
engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
component=QQmlComponent(engine)
component.setData((stage/'qml/components/OsintSurface.qml').read_bytes(),QUrl.fromLocalFile(str(root/'qml/components/OsintSurface.qml')))
assert component.isReady(),[e.toString() for e in component.errors()]
pane=component.createWithInitialProperties({'width':1100,'height':720})
assert pane is not None
class EvidenceHost(QObject):
 def __init__(self):super().__init__();self.calls=0
 @Slot(str,str,result=str)
 def osintRecordEvidence(self,kind,identity):self.calls+=1;return '{"status":"EVIDENCE_RECORDED"}'
 @Slot(str)
 def osintSaveUi(self,raw):pass
 @Slot(str,str,result=str)
 def osintLookupFlight(self,callsign,icao):return '{}'
host=EvidenceHost();pane.setProperty('surfaceHost',host)
globe=pane.findChild(QObject,'osintGlobe');assert globe is not None
def globe_counts():
 value=globe.property('catalogCounts')
 return value.toVariant() if hasattr(value,'toVariant') else value
def evaluate(code):
 expression=QQmlExpression(engine.rootContext(),pane,code);value=expression.evaluate()
 assert not expression.hasError(),expression.error().toString()
 if isinstance(value,tuple):value=value[0]
 return value.toVariant() if hasattr(value,'toVariant') else value
def apply(value):evaluate('applyRaw('+json.dumps(json.dumps(value))+')')
def get():return evaluate('selectedEvent')
first={'status':'DEGRADED','fetching':False,'counts':{'news':200,'aircraft':1},'catalog_counts':{'news':500,'aircraft':1},'render_counts':{'news':2,'aircraft':1},'histories':{'news':[40,50]},
 'news':[{'id':'same','kind':'news','source_key':'one','source':'ONE','title':'Own one','url':'https://example.invalid/one','time':'event-one','collected_at':'read-one','source_status':'ERROR','source_freshness':'STALE'},
         {'id':'same','kind':'news','source_key':'two','source':'TWO','title':'Own two','url':'https://example.invalid/two','time':'event-two','collected_at':'read-two','source_status':'OK','source_freshness':'FRESH'}],
 'aircraft':[{'id':'air','kind':'aircraft','source_key':'air-provider','source':'AIR','lat':10,'lon':20,'time':'air-event','collected_at':'air-read','source_status':'OK','source_freshness':'FRESH'}],
 'sources':[{'id':'news','status':'PARTIAL','stale':True,'last_success_at':'read-two','fetching':False},{'id':'aircraft','status':'OK','stale':False,'last_success_at':'air-read','fetching':False}],
 'news_stream':[],'stream':[]}
first['news_stream']=first['news'][:]
first['stream']=[first['news'][0],first['aircraft'][0],first['news'][1]]
apply(first)
assert evaluate('findById("same","news")') is None,'unqualified collision must not pick first provider'
evaluate('selectEvent(findById("same","news","two"),false)')
assert get()['source_key']=='two' and get()['url'].endswith('/two')
assert get()['observation_state']=='CURRENT'
assert not evaluate('sameObservation(selectedEvent,rows("news")[0],"news")')
assert evaluate('sameObservation(selectedEvent,rows("news")[1],"news")')
evaluate('setSourceHeld("news",true)')
assert get()['observation_state']=='HELD'
assert evaluate('count("news")')==200
assert evaluate('viewCatalogCounts().news')==500
assert globe_counts()['news']==500
assert evaluate('history("news")[1]')==50
assert not pane.findChild(QObject,'osintSaveEvidenceButton').property('enabled')
evaluate('saveEvidence()')
assert host.calls==0 and 'Resume' in evaluate('evidenceNotice')
new=json.loads(json.dumps(first));new['fetching']=True
new['news'][1].update(title='Later two',time='later-event',collected_at='later-read')
new['news'].append({'id':'new-only','kind':'news','source_key':'third','source':'THIRD','title':'Own newly added'})
new['counts']['news']=300;new['catalog_counts']['news']=700;new['render_counts']['news']=3;new['histories']['news']=[40,50,60]
new['sources'][0].update(last_success_at='later-read',status='OK',stale=False,fetching=True)
new['aircraft'][0].update(lat=11,time='later-air',collected_at='later-air-read')
apply(new)
assert get()['source_key']=='two' and get()['time']=='event-two' and get()['collected_at']=='read-two'
assert get()['observation_state']=='HELD'
assert evaluate('rows("aircraft")[0].lat')==11
assert evaluate('streamRows()[1].time')=='event-two'
assert evaluate('count("news")')==200
assert evaluate('viewCatalogCounts().news')==500
assert globe_counts()['news']==500
assert evaluate('history("news")[1]')==50
assert len(evaluate('history("news")'))==2
assert evaluate('renderedPointCount()')==3
assert evaluate('heldSources.news.at')=='read-two'
assert evaluate('sourceHealthText(payload.sources[0])').startswith('HELD VIEW · collector ')
# A completed/empty source cannot erase its held rows, order, time mode or selection.
ended=json.loads(json.dumps(new));ended['news']=[];ended['news_stream']=[]
ended['stream']=[dict(ended['aircraft'][0])]
ended['sources'][0].update(status='ERROR',fetching=False,stale=True)
ended['counts']['news']=0;ended['catalog_counts']['news']=0;ended['render_counts']['news']=0
ended['histories']['news'].append(0);ended['aircraft'][0]['lat']=12
pane.setProperty('streamMode','SIGNALS');apply(ended)
assert pane.property('streamMode')=='SIGNALS'
assert get()['source_key']=='two' and get()['time']=='event-two' and get()['observation_state']=='HELD'
held_signals=[row for row in evaluate('streamRows()') if row['kind']=='news']
assert [row['source_key'] for row in held_signals]==['one','two']
assert [row['time'] for row in held_signals]==['event-one','event-two']
assert evaluate('rows("aircraft")[0].lat')==12
assert evaluate('count("news")')==200 and globe_counts()['news']==500
assert len(evaluate('history("news")'))==2 and evaluate('renderedPointCount()')==3
assert not pane.findChild(QObject,'osintSaveEvidenceButton').property('enabled')
# Restoring the live collector payload still must not refresh the held view.
apply(new);pane.setProperty('streamMode','NEWS')
evaluate('selectEvent(findById("air","aircraft","air-provider"),false)')
assert get()['time']=='later-air' and get()['observation_state']=='CURRENT','other source fetching must not become UPDATING'
evaluate('selectEvent(findById("same","news","two"),false)')
evaluate('setSourceHeld("news",false)')
assert get()['source_key']=='two' and get()['collected_at']=='later-read'
assert evaluate('count("news")')==300 and evaluate('viewCatalogCounts().news')==700
assert globe_counts()['news']==700
assert not evaluate('sourceHealthText(payload.sources[0])').startswith('HELD VIEW')
assert len(evaluate('history("news")'))==3
assert get()['observation_state']=='UPDATING'
new['sources'][0]['fetching']=False;apply(new)
assert get()['observation_state']=='CURRENT'
new['satellites']=[{'id':'sat','name':'OWN SAT','source_key':'sat-provider','source':'CATALOG','norad':123}]
apply(new);evaluate('selectEvent(findById("sat","satellites","sat-provider"),false)')
assert get()['title']=='OWN SAT'
facts=evaluate('eventFacts(selectedEvent)')
assert any('Position och spår saknas' in text for text in facts)
assert all(row['id']!='sat' for row in evaluate('mapPoints()')),'missing satellite coordinates cannot map to0,0'
assert any('inte en kamera' in text for text in facts)
assert pane.window() is None
assert not any('WebEngineView' in obj.metaObject().className() for obj in pane.findChildren(QObject)),'no browser window or network surface'
pane.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
assert not warnings,warnings
print('PASS')
'''
        environment=dict(os.environ,QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QT_QUICK_CONTROLS_STYLE='Basic',QML_DISABLE_DISK_CACHE='1',OWN_OSINT_ROOT=str(ROOT),OWN_OSINT_STAGE=str(STAGE),TEMP=str(self.budget.path),TMP=str(self.budget.path),GG_DESKTOP_STATE_ROOT=str(self.budget.path/'state'),GG_DESKTOP_DATA_ROOT=str(self.budget.path/'data'))
        result=subprocess.run([sys.executable,'-X','utf8','-B','-c',script],cwd=ROOT,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=40)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(result.stdout.strip(),'PASS')

    def test_existing_map_bridge_retains_provider_time_link_across_projection(self):
        script=(ROOT/'tests/test_osint_map.js').read_text(encoding='utf-8')
        script=script.replace("require('../qml/osint-map/navigation.js')",'require('+json.dumps(str(ROOT/'qml/osint-map/navigation.js'))+')')
        script=script.replace("path.join(__dirname, '../qml/osint-map/map.js')",json.dumps(str(STAGE/'qml/osint-map/map.js')))
        marker="    console.log('OSINT_MAP_TEST=PASS (coalescing, terrain, position, nullable projection/pick/popup)');"
        extra=r'''
    const records=[{id:'same',kind:'news',lat:10,lon:20,source:'ONE',source_key:'one',time:'event-one',collected_at:'read-one',source_url:'https://example.invalid/feed-one',url:'https://example.invalid/article-one',source_status:'ERROR',source_freshness:'STALE'},
        {id:'same',kind:'news',lat:11,lon:21,source:'TWO',source_key:'two',time:'event-two',collected_at:'read-two',source_url:'https://example.invalid/feed-two',url:'https://example.invalid/article-two',source_status:'OK',source_freshness:'FRESH'}];
    window.setOsintPoints(records);flush();
    const second=instance.style.sources.events.data.features[1];
    instance.emit('click:events',{features:[second],lngLat:{lng:21,lat:11}});
    let selected=window.getOsintPick();
    assert.equal(selected.source_key,'two');assert.equal(selected.id,'same');
    assert.equal(selected.time,'event-two');assert.equal(selected.collected_at,'read-two');
    assert.equal(selected.source_url,'https://example.invalid/feed-two');
    assert.equal(selected.url,'https://example.invalid/article-two');
    assert.equal(selected.source_freshness,'FRESH');
    const selection=JSON.stringify(selected);
    window.setOsintProjection('mercator');window.setOsintProjection('globe');
    assert.equal(JSON.stringify(window.getOsintPick()),selection);
    assert.equal(instance.style.sources.events.data.features[0].properties.source_key,'one');
    assert.equal(instance.style.sources.events.data.features[0].properties.collected_at,'read-one');
    window.showOsintPopup({...selected,observation_state:'HELD'});
    assert.equal(window.getOsintPick().source_key,'two');
    assert.equal(window.getOsintPick().time,'event-two');
'''
        self.assertEqual(script.count(marker),1)
        script=script.replace(marker,extra+marker)
        target=self.budget.path/'map-source-views.js';target.write_text(script,encoding='utf-8')
        result=subprocess.run(['node',str(target)],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('OSINT_MAP_TEST=PASS',result.stdout)


if __name__=='__main__':unittest.main(verbosity=2)
