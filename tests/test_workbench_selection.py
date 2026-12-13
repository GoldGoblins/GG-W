"""Selection ownership on real Qt components and the real local asset editor."""
from __future__ import annotations
import copy
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
from PySide6.QtCore import QCoreApplication,QEvent,QObject,QTimer,QUrl,Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from backend import node_flow
from backend import game_engine_asset_editor as editor,game_engine_assets as assets
from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]


def variant(value):
    return value.toVariant() if hasattr(value,'toVariant') else value


def function(source,name):
    match=re.search(r'^    function '+re.escape(name)+r'\(.*?^    }',source,re.M|re.S)
    if not match:raise AssertionError('Production function missing: '+name)
    return match.group()


class NodeHost(QObject):
    def __init__(self):super().__init__();self.once=None
    @Slot(result=str)
    def nodeFlowStatus(self):return json.dumps(node_flow.snapshot())
    @Slot(str,str,float,result=str)
    def nodeFlowSetParam(self,node,key,value):
        try:result=node_flow.set_param(node,key,value)
        except Exception as exc:result={'schema':node_flow.SCHEMA,'error':str(exc)}
        callback,self.once=self.once,None
        if callback:callback()
        return json.dumps(result)


class VaultHost(QObject):
    def __init__(self):
        super().__init__();self.rows=[];self.directory='file:///owned/';self.error='';self.once=None;self.read_once=None;self.read_calls=[]
    @Slot(str,str,result=str)
    def dataVaultList(self,branch,folder):
        raw=json.dumps({'error':self.error} if self.error else {'rows':self.rows,'directory':self.directory+folder})
        callback,self.once=self.once,None
        if callback:callback()
        return raw


    @Slot(str,str,result=str)
    def dataVaultRead(self,branch,path):
        self.read_calls.append((branch,path));raw=json.dumps({'text':path,'source':'C:/owned/'+path,'editable':False})
        callback,self.read_once=self.read_once,None
        if callback:callback()
        return raw


class FlightHost(QObject):
    def __init__(self):super().__init__();self.once=None
    @Slot(str,str,result=str)
    def osintLookupFlight(self,callsign,identity):
        callback,self.once=self.once,None
        if callback:callback()
        return json.dumps({'ok':True,'callsign':callsign,'route':'previous callback'})


class AssetHost(QObject):
    def __init__(self,scene):super().__init__();self._game_asset_editor=scene
    @Slot(QObject,QObject,str,result=str)
    def gameEngineAssetEditor(self,context,loader,request):return editor.dispatch(self,context,loader,request)


class WorkbenchSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QGuiApplication.instance() or QGuiApplication([])
    def setUp(self):
        raw=self.enterContext(TemporaryDirectory(prefix='gg-selection026-'))
        self.budget=self.enterContext(ArtifactBudget(Path(raw)));self.path=self.budget.path
        self.views=[];self.warnings=[];self.hosts=[];self.addCleanup(self.close_views)
        node_flow.reset()
    def close_views(self):
        for view in self.views:
            view.hide();view.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);self.app.processEvents()
        self.views.clear();self.budget.check_budget()
    def view(self,name,host=None,qml=None):
        view=QQuickView();self.views.append(view);view.engine().warnings.connect(lambda values:self.warnings.extend(v.toString() for v in values))
        if qml is None:source=PROJECT/'qml/components'/name
        else:source=self.path/name;source.write_text(qml,encoding='utf-8')
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.setSource(QUrl.fromLocalFile(str(source)))
        self.assertEqual(view.status(),QQuickView.Status.Ready,[e.toString() for e in view.errors()])
        view.resize(1100,760);view.show();root=view.rootObject()
        if host is not None:
            self.hosts.append(host);root.setProperty('host' if name=='DataVault.qml' else 'surfaceHost',host)
        QTest.qWait(15)
        return root
    def row(self,path,label='same.txt'):
        return {'key':'knowledge','path':path,'label':label,'folder':False}
    def vault(self):
        host=VaultHost();host.rows=[self.row('first.txt'),self.row('second.txt')]
        root=self.view('DataVault.qml',host);root.setProperty('branch','knowledge');root.refresh();QTest.qWait(5)
        return root,host,root.findChild(QObject,'dataVaultEntries')
    def test_nodes_failed_snapshot_preserves_pending_object_and_graph(self):
        root=self.view('NodeSurface.qml',NodeHost());root.refresh();before=root.property('statusJson')
        self.assertEqual(len(json.loads(before)['blocks']),8)
        root.setProperty('dragNode','CHAT');root.setProperty('pendingFromNode','RISK');root.setProperty('pendingFromPort','out')
        root.applyRaw(json.dumps({'schema':node_flow.SCHEMA,'error':'PARAM_UNKNOWN'}));self.app.processEvents()
        self.assertEqual(root.property('statusJson'),before)
        self.assertEqual((root.property('dragNode'),root.property('pendingFromNode')),('CHAT','RISK'))
        self.assertIn('PARAM_UNKNOWN',root.findChild(QObject,'nodeFlowStatus').property('text'))
        root.applyRaw('not JSON');self.assertEqual(root.property('statusJson'),before)
        root.refresh();self.assertEqual(root.property('snapshotNotice'),'');self.assertEqual(self.warnings,[])
    def test_nodes_real_zero_position_and_controls_are_not_defaulted(self):
        snap=node_flow.move('CHAT',0,0);chat=next(r for r in snap['blocks'] if r['node_id']=='CHAT')
        self.assertEqual((chat['x'],chat['y']),(0,0))
        node_flow.layout()['CHAT'].update(x=None,y=None)
        missing=next(r for r in node_flow.snapshot()['blocks'] if r['node_id']=='CHAT')
        self.assertEqual((missing['x'],missing['y']),(40,40));node_flow.move('CHAT',0,0)
        root=self.view('NodeSurface.qml',NodeHost());snap=node_flow.set_param('CHAT','gain',0)
        snap=node_flow.set_param('CHAT','mix',0);root.applyRaw(json.dumps(snap));self.app.processEvents()
        self.assertEqual(root.numberText(0,2),'0.00');self.assertEqual(root.numberText(None,None),'okänt')
        self.assertEqual(variant(root.property('blocks'))[-1]['node_id'],node_flow.snapshot()['blocks'][-1]['node_id'])
        snap['eval']={};root.applyRaw(json.dumps(snap));self.app.processEvents()
        self.assertIn('STREAM okänt',root.findChild(QObject,'nodeFlowStatus').property('text'))
        self.assertEqual(self.warnings,[])
    def test_nodes_reentrant_status_cannot_overwrite_newer_parameter(self):
        host=NodeHost();root=self.view('NodeSurface.qml',host);root.setProperty('dragNode','CHAT')
        def inner():
            self.assertTrue(root.property('snapshotBusy'));self.assertEqual(root.property('dragNode'),'CHAT')
            root.setParam('CHAT','gain',.25)
        host.once=inner;root.setParam('CHAT','gain',.75)
        current=json.loads(root.property('statusJson'));chat=next(row for row in current['blocks'] if row['node_id']=='CHAT')
        self.assertEqual(chat['params']['gain'],.25);self.assertFalse(root.property('snapshotBusy'));self.assertEqual(self.warnings,[])
    def scene(self):
        library=self.path/'library';library.mkdir();self.enterContext(patch.object(assets,'ASSET_ROOT',library))
        self.enterContext(patch.object(editor,'DOCUMENT_PATH',self.path/'no-user-scene.json'))
        runtime=SimpleNamespace(_running=False,_lock=threading.RLock(),_flora=SimpleNamespace(groups={}),_nature=SimpleNamespace(groups={}),
            _item_catalog={'items':{}},_render_entity_rows_locked=lambda:([],None,None,None))
        scene=editor.AssetEditor(runtime,QObject());scene.restored=True;scene.attach_native_models=lambda:None
        good=library/'good.gltf';good.write_text(json.dumps({'asset':{'version':'2.0'},'meshes':[]}),encoding='utf-8')
        bad=library/'bad.gltf';bad.write_text('{broken',encoding='utf-8')
        result=scene.response({'op':'SELECT_ASSET','source':str(good)},None)
        self.assertEqual(result['selected']['detail']['vertices'],0)
        return scene,good,bad
    def test_asset_failed_detail_keeps_visible_selection_as_edit_owner(self):
        scene,good,bad=self.scene();before=copy.deepcopy(scene.selected);scene.notice='previous owned notice'
        parent=SimpleNamespace(_game_asset_editor=scene)
        failed=json.loads(editor.dispatch(parent,None,None,json.dumps({'op':'SELECT_ASSET','source':str(bad)})))
        self.assertFalse(failed['ok']);self.assertEqual(scene.selected,before);self.assertEqual(scene.notice,'previous owned notice')
        scene._edit()['color']='#aabbcc'
        self.assertEqual(set(scene.document['edits']),{before['key']});self.assertNotIn('asset:'+bad.as_uri(),scene.document['edits'])
        retry=scene.response({'op':'SELECT_ASSET','source':str(good)},None)
        self.assertEqual(retry['selected']['key'],before['key'])
    def test_asset_failed_library_publication_restores_old_selection(self):
        scene,good,bad=self.scene();another=good.with_name('another.gltf');another.write_bytes(good.read_bytes());before=copy.deepcopy(scene.selected)
        with patch.object(scene,'library',side_effect=OSError('owned library unavailable')):
            with self.assertRaises(OSError):scene.response({'op':'SELECT_ASSET','source':str(another)},None)
        self.assertEqual(scene.selected,before)
        scene.response({'op':'SELECT_ASSET','source':str(another)},None);self.assertEqual(scene.selected['source'],another.as_uri())
    def test_asset_actual_qml_dispatch_keeps_visible_and_backend_owner_equal(self):
        scene,good,bad=self.scene();host=AssetHost(scene)
        source=(PROJECT/'qml/components/GameEngineSurface.qml').read_text(encoding='utf-8')
        qml='import QtQuick\nItem {id:root;property var surfaceHost:null;property var assetEditorState:({});property string assetEditorError:"";property int assetEditorRevision:0\n'+function(source,'assetEdit')+'\nfunction installFullStatus(raw,force){}\n}'
        root=self.view('AssetSelectionBridgeFixture.qml',host,qml)
        root.setProperty('assetEditorState',scene.response({'op':'REFRESH'},None))
        before=variant(root.property('assetEditorState'))['selected']['key']
        failed=variant(root.assetEdit({'op':'SELECT_ASSET','source':str(bad)}))
        self.assertFalse(failed['ok']);self.assertTrue(root.property('assetEditorError'))
        self.assertEqual(variant(root.property('assetEditorState'))['selected']['key'],before);self.assertEqual(scene.selected['key'],before)
        other=good.with_name('another.gltf');other.write_bytes(good.read_bytes())
        accepted=variant(root.assetEdit({'op':'SELECT_ASSET','source':str(other)}))
        self.assertTrue(accepted['ok']);self.assertEqual(root.property('assetEditorError'),'')
        self.assertEqual(variant(root.property('assetEditorState'))['selected']['key'],scene.selected['key']);self.assertNotEqual(scene.selected['key'],before)
        self.assertEqual(self.warnings,[])
    def test_asset_inspector_zero_and_missing_counts_are_explicit(self):
        component=(PROJECT/'qml/components').as_uri()
        qml='import QtQuick\nimport "'+component+'" as GG\nItem { id:root; width:600;height:800\n'+"""
    property var state:({dirty:false,undo:0,redo:0,selected:{key:'owned',source:'',name:'owned',detail:{vertices:0,triangles:0,joints:0,clips:[]}}})
    QtObject {id:controller;property var assetEditorState:root.state;property string assetEditorError:'';property string assetTool:'SELECT'
        property color frameBorder:'#333333';property color ledgerGold:'#ffcc44';property color ledgerGreen:'#44cc88'
        property color muted:'#888888';property color selectedPanel:'#333333';property color signalRed:'#ff4444';property color text:'#eeeeee'
        function assetEdit(value){return {ok:true,selected:root.state.selected}}
    }
    GG.GameAssetInspector {controller:controller;width:parent.width}
}"""
        root=self.view('AssetCountFixture.qml',qml=qml);label=root.findChild(QObject,'gameAssetInformation')
        self.assertIn('0 vertices',label.property('text'));self.assertIn('0 trianglar',label.property('text'));self.assertIn('0 ben',label.property('text'))
        root.setProperty('state',{'dirty':False,'undo':0,'redo':0,'selected':{'key':'owned','source':'','name':'owned','detail':{}}});self.app.processEvents()
        self.assertIn('okänt vertices',label.property('text'));self.assertIn('okänt ben',label.property('text'));self.assertIn('okänt animationer',label.property('text'))
        self.assertEqual(self.warnings,[])
    def test_vault_reordered_duplicate_labels_keep_exact_selected_path(self):
        root,host,entries=self.vault();entries.setProperty('currentIndex',1);self.app.processEvents()
        before=entries.property('currentItem').property('modelData');before=variant(before)
        host.rows=list(reversed(host.rows));root.refresh();self.app.processEvents()
        self.assertEqual(entries.property('currentIndex'),0);self.assertEqual(variant(entries.property('currentItem').property('modelData'))['path'],before['path'])
        self.assertEqual(self.warnings,[])
    def test_vault_missing_file_does_not_select_another_and_can_return(self):
        root,host,entries=self.vault();entries.setProperty('currentIndex',1);self.app.processEvents();selected=root.property('selectedEntryKey')
        old=copy.deepcopy(host.rows);host.rows=host.rows[:1];root.refresh();self.app.processEvents()
        self.assertEqual(entries.property('currentIndex'),-1);self.assertEqual(root.property('selectedEntryKey'),selected);self.assertIn('saknas',root.property('message'))
        host.rows=old;root.refresh();self.app.processEvents();self.assertEqual(entries.property('currentIndex'),1)
        host.directory='file:///different-owned-mount/';root.refresh();self.app.processEvents()
        self.assertEqual(entries.property('currentIndex'),-1);self.assertEqual(root.property('selectedEntryKey'),'');self.assertEqual(self.warnings,[])
    def test_vault_error_preserves_old_context_but_blocks_open_until_refresh(self):
        root,host,entries=self.vault();entries.setProperty('currentIndex',1);self.app.processEvents()
        old=variant(root.property('rows'));host.error='owned unavailable';root.setProperty('folder','another');root.refresh();self.app.processEvents()
        self.assertEqual(variant(root.property('rows')),old);self.assertEqual(root.property('folder'),'');self.assertFalse(root.property('listingReady'))
        self.assertIn('unavailable',root.property('message'));root.openEntry(old[1]);self.assertEqual(host.read_calls,[])
        host.error='';host.rows=[None];root.refresh();self.app.processEvents()
        self.assertFalse(root.property('listingReady'));self.assertEqual(variant(root.property('rows')),old)
        host.rows=old;root.refresh();self.app.processEvents();self.assertTrue(root.property('listingReady'));self.assertEqual(self.warnings,[])
    def test_vault_reentrant_listing_and_read_ignore_previous_context(self):
        root,host,entries=self.vault();old=copy.deepcopy(host.rows)
        def newer():
            root.setProperty('folder','new');host.rows=[self.row('new/real.txt')];root.refresh()
        host.once=newer;root.refresh();self.app.processEvents()
        self.assertEqual(root.property('folder'),'new');self.assertEqual(variant(root.property('rows'))[0]['path'],'new/real.txt')
        delivered=[];root.textChosen.connect(lambda branch,path,data:delivered.append((branch,path,variant(data))))
        def later_read():root.openFile('new/second.txt')
        host.read_once=later_read;root.openFile('new/first.txt');self.app.processEvents()
        self.assertEqual([row[1] for row in delivered],['new/second.txt']);self.assertEqual(self.warnings,[])
    def test_vault_new_host_and_unread_context_cannot_open_old_listing(self):
        root,old,entries=self.vault();entry=copy.deepcopy(old.rows[1]);entries.setProperty('currentIndex',1);self.app.processEvents()
        newer=VaultHost();newer.rows=[self.row('different.txt')];self.hosts.append(newer)
        root.setProperty('host',newer)
        root.openEntry(entry);root.openFile(entry['path'])
        self.assertEqual(newer.read_calls,[]);self.assertEqual(old.read_calls,[]);self.assertFalse(root.property('listingReady'))
        QTest.qWait(5);self.assertTrue(root.property('listingReady'));self.assertEqual(entries.property('currentIndex'),-1)
        root.setProperty('folder','unread-context');root.openFile('different.txt');root.openEntry(newer.rows[0])
        self.assertEqual(newer.read_calls,[])
        root.refresh();self.app.processEvents();root.openFile('unread-context/owned.txt')
        self.assertEqual(newer.read_calls,[('knowledge','unread-context/owned.txt')]);self.assertEqual(self.warnings,[])
    def osint(self):
        source=(PROJECT/'qml/components/OsintSurface.qml').read_text(encoding='utf-8')
        names=['rows','streamRows','mergeKeep','asEvent','findById','applyRaw','mapPoints','markerColor','selectEvent','enrichFlight','mergeFlight','number','knots','flightLevel','airportLabel','eventFacts']
        for name in ('selectedObservation','observationNumber','validMapPosition'):
            if '    function '+name+'(' in source:names.append(name)
        methods='\n'.join(function(source,name) for name in names)
        qml='import QtQuick\nItem {id:root;property var surfaceHost:null;property var payload:({});property var selectedEvent:null;property string statusJson:"{}";property bool fetchBusy:false;property string streamMode:"NEWS";property var popup:null;property bool navMode:false\nproperty color signalBlue:"#112233";property color ledgerGold:"#ddbb66";property color signalRed:"#ff4444";property color signalViolet:"#aa22cc";property color text:"#eeeeee"\nQtObject{id:overviewGlobe;function showPopup(value){root.popup=value}\nfunction setNavOpen(value){}\nfunction focusPoint(lat,lon,zoom){}}\nfunction saveUi(){}\n'+methods+'\n}'
        return self.view('OsintIdentityFixture.qml',qml=qml)
    def test_osint_same_id_in_other_layer_and_reorder_do_not_retarget(self):
        root=self.osint();selected={'id':'same','kind':'earthquakes','title':'owned quake','magnitude':3}
        root.setProperty('selectedEvent',selected)
        root.applyRaw(json.dumps({'aircraft':[{'id':'same','callsign':'wrong'}],'earthquakes':[{'id':'other'},{'id':'same','magnitude':4}]}))
        current=variant(root.property('selectedEvent'));self.assertEqual((current['id'],current['kind'],current['magnitude']),('same','earthquakes',4))
        root.applyRaw(json.dumps({'fetching':True,'earthquakes':[]}));self.assertEqual(variant(root.property('selectedEvent'))['id'],'same')
        self.assertEqual(self.warnings,[])
    def test_osint_late_shared_callsign_cannot_overwrite_current_aircraft(self):
        root=self.osint();root.setProperty('selectedEvent',{'id':'bbb222','kind':'aircraft','callsign':'SHARED','route':'current'})
        QTimer.singleShot(0,lambda:root.mergeFlight(json.dumps({'ok':True,'icao24':'aaa111','callsign':'SHARED','route':'late previous'})))
        QTest.qWait(5);self.assertEqual(variant(root.property('selectedEvent'))['route'],'current')
        root.mergeFlight(json.dumps({'ok':True,'icao24':'bbb222','callsign':'SHARED','route':'correct'}))
        self.assertEqual(variant(root.property('selectedEvent'))['route'],'correct')
        root.mergeFlight(json.dumps({'ok':True,'callsign':'SHARED','route':'missing stable identity'}))
        self.assertEqual(variant(root.property('selectedEvent'))['route'],'correct')
        root.setProperty('selectedEvent',{'id':'SHARED','kind':'aircraft','callsign':'SHARED','route':'legacy'})
        root.mergeFlight(json.dumps({'ok':True,'callsign':'SHARED','route':'legacy identity retained'}))
        self.assertEqual(variant(root.property('selectedEvent'))['route'],'legacy identity retained')
        root.setProperty('selectedEvent',{'id':'bbb222','kind':'news','callsign':'SHARED','route':'news'})
        root.mergeFlight(json.dumps({'ok':True,'icao24':'bbb222','callsign':'SHARED','route':'wrong kind'}))
        self.assertEqual(variant(root.property('selectedEvent'))['route'],'news')
        host=FlightHost();self.hosts.append(host);root.setProperty('surfaceHost',host)
        previous={'id':'aaa111','kind':'aircraft','callsign':'SHARED','route':'previous'}
        root.setProperty('selectedEvent',previous)
        host.once=lambda:root.setProperty('selectedEvent',{'id':'bbb222','kind':'aircraft','callsign':'SHARED','route':'newer owned selection'})
        root.enrichFlight(previous)
        self.assertEqual(variant(root.property('selectedEvent'))['route'],'newer owned selection');self.assertEqual(self.warnings,[])
    def test_osint_explicit_null_observation_is_unknown_but_enrichment_remains(self):
        root=self.osint();root.setProperty('selectedEvent',{'id':'aaa111','kind':'aircraft','callsign':'ONE','alt_m':1200,'speed_mps':250,'heading':90,
            'on_ground':False,'route':'kept enrichment','photo':'owned-static-photo','time':'old'})
        health=[{'id':'aircraft','status':'OK','stale':False}]
        root.applyRaw(json.dumps({'fetching':False,'sources':health,'aircraft':[{'id':'aaa111','callsign':'ONE','alt_m':None,'speed_mps':None,'heading':None,'on_ground':None,'last_contact':'new'}]}))
        current=variant(root.property('selectedEvent'))
        self.assertIsNone(current['alt_m']);self.assertIsNone(current['speed_mps']);self.assertIsNone(current['heading']);self.assertIsNone(current['on_ground'])
        self.assertEqual(current['route'],'kept enrichment');self.assertEqual(current['photo'],'owned-static-photo');self.assertEqual(current['time'],'new')
        self.assertEqual(root.number(None,0),'—');self.assertEqual(root.knots(None),'—');self.assertIn('UNKNOWN','\n'.join(variant(root.eventFacts(current))))
        root.applyRaw(json.dumps({'fetching':False,'sources':health,'aircraft':[{'id':'aaa111','callsign':'ONE','alt_m':0,'speed_mps':0,'heading':0,'on_ground':False}]}))
        current=variant(root.property('selectedEvent'));self.assertEqual(current['alt_m'],0);self.assertEqual(root.knots(0),'0 kt')
        self.assertIn('AIRBORNE','\n'.join(variant(root.eventFacts(current))));self.assertEqual(self.warnings,[])
    def test_osint_missing_or_failed_selected_record_is_explicit_last_known(self):
        root=self.osint();root.setProperty('selectedEvent',{'id':'aaa111','kind':'aircraft','callsign':'ONE','alt_m':1200,'on_ground':False})
        root.applyRaw(json.dumps({'fetching':False,'aircraft':[],'sources':[{'id':'aircraft','status':'OK','stale':False}]}))
        missing=variant(root.property('selectedEvent'));self.assertEqual(missing['id'],'aaa111');self.assertEqual(missing['alt_m'],1200)
        self.assertEqual(missing.get('observation_state'),'MISSING');self.assertIn('Senast kända','\n'.join(variant(root.eventFacts(missing))))
        root.applyRaw(json.dumps({'fetching':True,'aircraft':[]}));loading=variant(root.property('selectedEvent'))
        self.assertEqual(loading['alt_m'],1200);self.assertEqual(loading.get('observation_state'),'UPDATING')
        root.applyRaw(json.dumps({'fetching':False,'aircraft':[{'id':'aaa111','alt_m':1000}],'sources':[{'id':'aircraft','status':'STALE','stale':True}]}))
        stale=variant(root.property('selectedEvent'));self.assertEqual(stale.get('observation_state'),'STALE');self.assertIn('Senast kända','\n'.join(variant(root.eventFacts(stale))))
        root.applyRaw('not JSON');failed=variant(root.property('selectedEvent'));self.assertEqual(failed.get('observation_state'),'ERROR')
        self.assertEqual(failed['id'],'aaa111');self.assertIn('Senast kända','\n'.join(variant(root.eventFacts(failed))))
        root.applyRaw('null');self.assertIsInstance(variant(root.property('payload')),dict)
        self.assertEqual(variant(root.property('selectedEvent')).get('observation_state'),'ERROR')
        root.applyRaw(json.dumps({'fetching':False,'aircraft':[{'id':'aaa111','alt_m':900}],'sources':[{'id':'aircraft','status':'OK','stale':False}]}))
        self.assertEqual(variant(root.property('selectedEvent')).get('observation_state'),'CURRENT');self.assertEqual(self.warnings,[])
    def test_osint_actual_map_projection_and_pick_preserve_nullable_measurements(self):
        root=self.osint();record={'id':'owned-aircraft','callsign':'OWNED','lat':59,'lon':18,'alt_m':None,'speed_mps':None,'heading':None,'on_ground':None}
        root.applyRaw(json.dumps({'aircraft':[record],'sources':[{'id':'aircraft','status':'OK','stale':False}]}))
        points=variant(root.mapPoints());self.assertEqual(len(points),1)
        for key in ('alt_m','speed_mps','heading','on_ground'):self.assertIsNone(points[0][key])
        root.selectEvent(points[0],False);selected=variant(root.property('selectedEvent'))
        for key in ('alt_m','speed_mps','heading','on_ground'):self.assertIsNone(selected[key])
        self.assertEqual(selected['id'],record['id']);self.assertEqual(selected['observation_state'],'CURRENT')
        # A renderer/display DTO cannot replace the original observation fields.
        projected={**points[0],'alt_m':0,'speed_mps':0,'heading':0,'on_ground':False}
        root.selectEvent(projected,False);selected=variant(root.property('selectedEvent'))
        for key in ('alt_m','speed_mps','heading','on_ground'):self.assertIsNone(selected[key])
        self.assertIn('UNKNOWN','\n'.join(variant(root.eventFacts(selected))));self.assertEqual(self.warnings,[])
    def test_osint_map_projection_skips_invalid_positions_and_keeps_real_zero(self):
        root=self.osint();bad=[None,'',False,'not a position',91,-91]
        records=[{'id':'bad'+str(i),'lat':lat,'lon':18} for i,lat in enumerate(bad)]
        records.extend([{'id':'no-lon','lat':59,'lon':None},{'id':'outside-lon','lat':59,'lon':181},
                        {'id':'zero','callsign':'ZERO','lat':0,'lon':0,'alt_m':0,'speed_mps':0,'heading':0,'on_ground':False}])
        root.applyRaw(json.dumps({'aircraft':records,'sources':[{'id':'aircraft','status':'OK','stale':False}]}))
        points=variant(root.mapPoints());self.assertEqual([row['id'] for row in points],['zero'])
        root.selectEvent(points[0],False);selected=variant(root.property('selectedEvent'))
        self.assertEqual((selected['lat'],selected['lon'],selected['alt_m'],selected['speed_mps'],selected['heading'],selected['on_ground']),(0,0,0,0,0,False))
        self.assertIn('0 kt','\n'.join(variant(root.eventFacts(selected))));self.assertEqual(selected['observation_state'],'CURRENT');self.assertEqual(self.warnings,[])


if __name__=='__main__':unittest.main()
