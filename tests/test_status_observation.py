"""Source-bound local model observation; public owned fixtures only."""
import json,os,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
from backend.model_usage_runtime import ModelUsageRuntime,usage_observation,read_usage
from backend import codex_wallet

class ObservationTests(unittest.TestCase):
    def test_exact_session_beats_conflicting_foreign_alias_44_used_vs_26_left(self):
        directory=Path(os.environ['GG_STATUS_SCRATCH'])/'session-match';directory.mkdir(exist_ok=True)
        selected='10000000-0000-0000-0000-000000000001';foreign='20000000-0000-0000-0000-000000000002'
        def write(path,ident,alias,used,stamp):
            path.write_text(json.dumps({'type':'session_meta','payload':{'id':ident,'session_id':alias}})+'\n'+json.dumps({'timestamp':stamp,'payload':{'rate_limits':{'limit_id':'codex','primary':{'used_percent':used,'window_minutes':10080,'resets_at':1900000000}}}})+'\n',encoding='utf-8')
        wrong=directory/'a-foreign.jsonl';right=directory/'b-exact.jsonl'
        write(wrong,foreign,selected,44,'2020-01-01T00:00:00Z');write(right,selected,selected,74,'2020-01-02T00:00:00Z')
        codex_wallet._SESSION_PATH_CACHE[(str(directory),selected)]=wrong
        self.assertEqual(codex_wallet.session_id_from_file(wrong),'')
        self.assertEqual(codex_wallet.session_path(selected,directory),right)
        value=read_usage(selected,directory)
        self.assertEqual(value['limit_percent'],74)
        weekly=value['rate_limit_windows'][0]
        self.assertEqual(weekly['remaining_percent'],26)
        self.assertEqual(weekly['window_minutes'],10080)
        # A late older event may not repaint a newer observation.
        with right.open('a',encoding='utf-8') as stream:stream.write(json.dumps({'timestamp':'2020-01-01T00:00:00Z','payload':{'rate_limits':{'limit_id':'codex','primary':{'used_percent':44,'window_minutes':10080}}}})+'\n')
        self.assertEqual(read_usage(selected,directory)['limit_percent'],74)
    def test_cached_identity_rewrite_duplicate_and_foreign_open_fail_closed(self):
        directory=Path(os.environ['GG_STATUS_SCRATCH'])/'identity-fences';directory.mkdir(exist_ok=True)
        selected='30000000-0000-0000-0000-000000000003';foreign='40000000-0000-0000-0000-000000000004'
        path=directory/'one.jsonl';raw=json.dumps({'payload':{'id':selected,'session_id':selected}})+'\n'
        path.write_text(raw,encoding='utf-8');self.assertEqual(codex_wallet.session_path(selected,directory),path)
        original=path.stat();path.write_text(raw.replace(selected,foreign),encoding='utf-8');os.utime(path,ns=(original.st_atime_ns,original.st_mtime_ns))
        self.assertIsNone(codex_wallet.session_path(selected,directory))
        value=codex_wallet.snapshot(session=path,expected_session_id=selected)
        self.assertEqual(value['source_error'],'SOURCE_INVALID')
        path.write_text(raw,encoding='utf-8');self.assertEqual(codex_wallet.session_path(selected,directory),path)
        duplicate=directory/'two.jsonl';duplicate.write_text(raw,encoding='utf-8')
        self.assertIsNone(codex_wallet.session_path(selected,directory))
        legacy=directory/'legacy.jsonl';legacy.write_text(json.dumps({'payload':{'session_id':foreign}})+'\n',encoding='utf-8')
        self.assertEqual(codex_wallet.session_path(foreign,directory),legacy)
    def test_same_stamp_cache_rebinds_to_exact_opened_header_and_pool_fence_precedes_clear(self):
        directory=Path(os.environ['GG_STATUS_SCRATCH'])/'reviewer-negatives';directory.mkdir(exist_ok=True)
        selected='50000000-0000-0000-0000-000000000005';foreign='60000000-0000-0000-0000-000000000006'
        path=directory/'one.jsonl'
        def raw(sid,used):return json.dumps({'payload':{'id':sid,'session_id':sid}})+'\n'+json.dumps({'timestamp':'2020-01-02T00:00:00Z','payload':{'rate_limits':{'limit_id':'codex','primary':{'used_percent':used,'window_minutes':10080}}}})+'\n'
        path.write_text(raw(foreign,44),encoding='utf-8');first=path.stat()
        self.assertEqual(codex_wallet.snapshot(session=path,expected_session_id=foreign)['limit_percent'],44)
        path.write_text(raw(selected,74),encoding='utf-8');os.utime(path,ns=(first.st_atime_ns,first.st_mtime_ns))
        self.assertEqual(codex_wallet.snapshot(session=path,expected_session_id=selected)['limit_percent'],74)
        with path.open('a',encoding='utf-8') as f:f.write(json.dumps({'timestamp':'2020-01-01T00:00:00Z','payload':{'rate_limits':{'limit_id':'other-pool','primary':{'used_percent':44,'window_minutes':10080}}}})+'\n')
        value=codex_wallet.snapshot(session=path,expected_session_id=selected)
        self.assertEqual(value['limit_percent'],74);self.assertEqual(value['rate_limit_windows'][0]['pool'],'CODEX')
    def test_weekly_window_is_semantic_not_primary_or_secondary_position(self):
        directory=Path(os.environ['GG_STATUS_SCRATCH'])/'windows';directory.mkdir(exist_ok=True)
        for swap in (False,True):
            path=directory/('swap.jsonl' if swap else 'normal.jsonl')
            short={'used_percent':44,'window_minutes':300,'resets_at':1900000000}
            week={'used_percent':74,'window_minutes':10080,'resets_at':1900100000}
            first={'timestamp':'2020-01-02T00:00:00Z','payload':{'rate_limits':{'limit_id':'codex','primary':week if swap else short,'secondary':short if swap else week}}}
            path.write_text(json.dumps(first)+'\n',encoding='utf-8');value=codex_wallet.snapshot(session=path)
            observed=usage_observation(value,source='CODEX_LOCAL_ROLLOUT',attempted_at=time.time())['observation']
            self.assertEqual(observed['quota']['remaining_percent'],26)
            self.assertEqual(observed['quota']['reset_at'],1900100000)
            self.assertEqual(observed['quota']['window_minutes'],10080)
            # A different window's fresh event cannot renew the weekly time.
            with path.open('a',encoding='utf-8') as f:f.write(json.dumps({'timestamp':'2020-01-03T00:00:00Z','payload':{'rate_limits':{'secondary' if swap else 'primary':dict(short,used_percent=45)}}})+'\n')
            again=usage_observation(codex_wallet.snapshot(session=path),source='CODEX_LOCAL_ROLLOUT',attempted_at=time.time())['observation']
            self.assertEqual(again['quota_observed_at'],1577923200)
    def test_catalog_missing_motor_and_mode_stay_unknown_without_rewriting_source(self):
        from backend.chat_sessions import list_for_ui
        path=Path(os.environ['GG_STATUS_SCRATCH'])/'catalog.json'
        raw=json.dumps({'sessions':[{'n':1,'session_id':'fixture-unknown'},{'n':2,'session_id':'fixture-gpt','engine':'GPT_TUI'}]})
        path.write_text(raw,encoding='utf-8');rows=list_for_ui(path=path)
        self.assertEqual(rows[1]['engine'],'UNKNOWN');self.assertEqual(rows[0]['mode'],'UNKNOWN')
        self.assertEqual(path.read_text(encoding='utf-8'),raw)
    def test_error_retains_exact_previous_success_and_distinct_times(self):
        value={'limit_percent':67,'limit_reset_at':10000,'quota_observed_at':900,'source_changed_at':950}
        good=usage_observation(value,source='CODEX_LOCAL_ROLLOUT',attempted_at=1000)
        failed=usage_observation({'source_state':'UNAVAILABLE','source_error':'SOURCE_MISSING','limit_percent':0},good,source='CODEX_LOCAL_ROLLOUT',attempted_at=1010)
        self.assertEqual(failed['limit_percent'],67)
        self.assertEqual(failed['observation']['last_success_at'],1000)
        self.assertEqual(failed['observation']['last_attempt_at'],1010)
        self.assertTrue(failed['observation']['retained'])
        self.assertEqual(good['observation']['state'],'READY')
        self.assertNotIn('source_state',good)
        self.assertEqual(value['limit_percent'],67)

    def test_empty_success_replaces_previous_error_values(self):
        good=usage_observation({'limit_percent':67},source='X',attempted_at=1000)
        empty=usage_observation({'source_state':'EMPTY','limit_percent':None},good,source='X',attempted_at=1010)
        self.assertIsNone(empty['limit_percent'])
        self.assertEqual(empty['observation']['state'],'EMPTY')
        self.assertEqual(empty['observation']['last_success_at'],1010)
        self.assertFalse(empty['observation']['retained'])

    def test_local_usage_never_mints_access_model_or_expiry(self):
        packet=usage_observation({'limit_percent':0,'access':'APPROVED','model':'claimed','expires_at':9999},source='CODEX_LOCAL_ROLLOUT',attempted_at=1000)['observation']
        self.assertEqual(packet['access'],{'state':'UNKNOWN','checked_at':None,'source':'NOT_CHECKED'})
        self.assertEqual(packet['model'],{'id':None,'source':'NOT_OBSERVED'})
        self.assertIsNone(packet['quota']['expires_at'])
        self.assertEqual(packet['action_authority'],'NONE')

    def test_missing_future_or_invalid_time_does_not_invent_age(self):
        for stamp in (None,True,float('inf'),1200,-1,'900'):
            value=usage_observation({'limit_percent':10,'quota_observed_at':stamp},source='X',attempted_at=1000)
            self.assertIsNone(value['observation']['quota_observed_at'])

    def test_real_rollout_event_time_remains_old_after_successful_repoll(self):
        directory=Path(os.environ['GG_STATUS_SCRATCH'])/'records';directory.mkdir(exist_ok=True)
        path=directory/'owned.jsonl'
        row={'timestamp':'2020-01-02T03:04:05+00:00','payload':{'rate_limits':{'primary':{'used_percent':42,'resets_at':1900000000}}}}
        path.write_text(json.dumps(row)+'\n',encoding='utf-8')
        first=codex_wallet.snapshot(session=path,sessions_root=directory,allow_latest=False)
        second=codex_wallet.snapshot(session=path,sessions_root=directory,allow_latest=False)
        self.assertEqual(first['quota_observed_at'],1577934245)
        self.assertEqual(second['quota_observed_at'],first['quota_observed_at'])
        self.assertEqual(first['limit_percent'],42)
        self.assertEqual(first['source_state'],'READY')
        row.pop('timestamp');path.write_text(json.dumps(row)+'\n',encoding='utf-8')
        self.assertIsNone(codex_wallet.snapshot(session=path)['quota_observed_at'])

    def test_real_empty_missing_and_unreadable_sources_are_distinct(self):
        directory=Path(os.environ['GG_STATUS_SCRATCH'])/'sources';directory.mkdir(exist_ok=True)
        path=directory/'empty.jsonl';path.write_text('',encoding='utf-8')
        self.assertEqual(codex_wallet.snapshot(session=path)['source_state'],'EMPTY')
        self.assertEqual(codex_wallet.snapshot(session=directory/'missing.jsonl')['source_state'],'UNAVAILABLE')
        # Changed source forces an actual open rather than an unchanged-cache hit.
        path.write_text('\n',encoding='utf-8')
        with patch.object(Path,'open',side_effect=PermissionError('not echoed')):
            value=codex_wallet.snapshot(session=path)
        self.assertEqual(value['source_state'],'UNAVAILABLE')

class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QCoreApplication
        cls.app=QCoreApplication.instance() or QCoreApplication([])
    def wait(self,predicate):
        end=time.monotonic()+3
        while not predicate() and time.monotonic()<end:self.app.processEvents();time.sleep(.002)
        self.assertTrue(predicate())
    def test_exception_is_published_without_error_message_and_retry_recovers(self):
        mode=['ok'];rows=[]
        def source(*args):
            if mode[0]=='bad':raise PermissionError('private fixture error must not be copied')
            return {'limit_percent':70 if mode[0]=='ok' else 71}
        r=ModelUsageRuntime(source=source);r.updated.connect(lambda raw:rows.append(json.loads(raw)))
        try:
            r.refresh('a','owned');self.wait(lambda:len(rows)==1)
            mode[0]='bad';r.refresh('a','owned');self.wait(lambda:len(rows)==2)
            self.assertEqual(rows[-1]['limit_percent'],70)
            self.assertTrue(rows[-1]['observation']['retained'])
            self.assertNotIn('private fixture error',json.dumps(rows[-1]))
            mode[0]='again';r.refresh('a','owned');self.wait(lambda:len(rows)==3)
            self.assertEqual(rows[-1]['limit_percent'],71)
            self.assertFalse(rows[-1]['observation']['retained'])
        finally:r.close()
        self.assertFalse(r._worker.is_alive())
    def test_changed_selection_cannot_retain_another_session_success(self):
        mode=['ok'];rows=[]
        def source(session,root):
            if session=='b':raise FileNotFoundError('owned')
            return {'limit_percent':80,'session':session}
        r=ModelUsageRuntime(source=source);r.updated.connect(lambda raw:rows.append(json.loads(raw)))
        try:
            r.refresh('a','owned');self.wait(lambda:len(rows)==1)
            r.refresh('b','owned');self.wait(lambda:len(rows)==2)
            self.assertNotIn('limit_percent',rows[-1])
            self.assertIsNone(rows[-1]['observation']['last_success_at'])
        finally:r.close()
    def test_late_success_after_selection_change_and_close_is_rejected(self):
        entered=threading.Event();release=threading.Event();rows=[]
        def source(session,root):
            if session=='a':entered.set();release.wait(2)
            return {'session':session,'limit_percent':30}
        r=ModelUsageRuntime(source=source);r.updated.connect(lambda raw:rows.append(json.loads(raw)))
        try:
            r.refresh('a','owned');self.assertTrue(entered.wait(1));r.refresh('b','owned');release.set()
            self.wait(lambda:bool(rows));self.assertEqual([x['session'] for x in rows],['b'])
        finally:release.set();r.close()
        before=len(rows);self.app.processEvents();r.refresh('c','owned');self.app.processEvents();self.assertEqual(len(rows),before)

class StatusQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        cls.app=QGuiApplication.instance() or QGuiApplication([])
    def setUp(self):
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        from PySide6.QtCore import QUrl
        self.engine=QQmlEngine();self.components=[];self.roots=[];self.warnings=[]
        self.engine.warnings.connect(lambda rows:self.warnings.extend(x.toString() for x in rows))
    def load(self,name):
        from PySide6.QtQml import QQmlComponent
        from PySide6.QtCore import QUrl
        component=QQmlComponent(self.engine);self.components.append(component)
        source=Path(os.environ['GG_STATUS_STAGE'])/'qml/components'/name
        base=Path(os.environ['GG_STATUS_ORIGINAL'])/'qml/components'/name
        component.setData(source.read_bytes(),QUrl.fromLocalFile(str(base)))
        self.assertTrue(component.isReady(),[x.toString() for x in component.errors()])
        obj=component.create();self.assertIsNotNone(obj);self.roots.append(obj);return obj
    def tearDown(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        for root in self.roots:root.deleteLater()
        self.app.processEvents();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertFalse(self.warnings,self.warnings)
    def test_retained_quota_keeps_original_rail_without_extra_model_controls(self):
        from PySide6.QtQuick import QQuickItem
        rail=self.load('TelemetryRail.qml');rail.setWidth(220);rail.setHeight(900);rail.setProperty('engineTarget','FLOW_TUI')
        good=usage_observation({'limit_percent':67,'quota_observed_at':time.time()-600},source='CODEX_LOCAL_ROLLOUT',attempted_at=time.time())
        bad=usage_observation({'source_state':'UNAVAILABLE','source_error':'SOURCE_MISSING'},good,source='CODEX_LOCAL_ROLLOUT',attempted_at=time.time())
        rail.setProperty('gptWalletJson',json.dumps(bad));self.app.processEvents()
        self.assertEqual(rail.findChild(QQuickItem,'modelLimitLabel').property('text'),'LIMIT 67%')
        self.assertEqual(rail.findChild(QQuickItem,'modelUsageFrame').property('rightLegend'),'READY')
        self.assertIsNone(rail.findChild(QQuickItem,'modelObservationDetails'))
        self.assertIsNone(rail.findChild(QQuickItem,'modelObservationSummary'))
        self.assertIn('Kontoåtkomst: ej verifierad',rail.property('modelDetails'))
        self.assertIn('Äldre observation behållen',rail.property('modelDetails'))
    def test_actual_settings_shows_same_record_and_separate_access_reset_expiry(self):
        from PySide6.QtQuick import QQuickItem
        obj=self.load('SettingsActivityModule.qml');obj.setWidth(360);obj.setProperty('engineTarget','FLOW_TUI')
        good=usage_observation({'limit_percent':42,'limit_reset_at':1900000000,'quota_observed_at':1577934245},source='CODEX_LOCAL_ROLLOUT',attempted_at=time.time())
        obj.setProperty('modelUsageJson',json.dumps(good));self.app.processEvents()
        text=obj.findChild(QQuickItem,'settingsPermissionCopy').property('text')
        for literal in ('LOKALT MODELLUNDERLAG · FLOW_TUI','CODEX_LOCAL_ROLLOUT','Kvot använd: 42 %','Abonnemang slutar: okänd','Verifierad kontoåtkomst: okänd','Senaste lyckade läsning:','Senaste försök:'):self.assertIn(literal,text)
        self.assertGreater(obj.property('implicitHeight'),100)
        obj.setProperty('modelUsageJson','{');self.app.processEvents()
        self.assertIn('Ingen observation.',obj.findChild(QQuickItem,'settingsPermissionCopy').property('text'))
    def test_actual_rail_preserves_original_primary_used_percent_reset_and_bar(self):
        from PySide6.QtQuick import QQuickItem
        rail=self.load('TelemetryRail.qml');rail.setWidth(220);rail.setHeight(900);rail.setProperty('engineTarget','GPT_TUI')
        for weekly_slot in ('primary','secondary'):
            week=dict(slot=weekly_slot,pool='CODEX',window_minutes=10080,used_percent=74,remaining_percent=26,reset_label='weekly-reset',observed_at=time.time())
            short=dict(slot='secondary' if weekly_slot=='primary' else 'primary',pool='CODEX',window_minutes=300,used_percent=44,remaining_percent=56,reset_label='short-reset',observed_at=time.time())
            used=74 if weekly_slot=='primary' else 44
            value=usage_observation({'limit_percent':used,'limit_reset_label':'primary-reset','rate_limit_windows':[short,week]},source='CODEX_LOCAL_ROLLOUT',attempted_at=time.time())
            rail.setProperty('gptWalletJson',json.dumps(value));self.app.processEvents()
            self.assertEqual(rail.findChild(QQuickItem,'modelLimitLabel').property('text'),'LIMIT '+str(used)+'%')
            self.assertEqual(rail.findChild(QQuickItem,'modelLimitReset').property('text'),'RESET primary-reset')
            track=rail.findChild(QQuickItem,'modelLimitTrack');fill=rail.findChild(QQuickItem,'modelLimitFill')
            self.assertAlmostEqual(fill.width()/track.width(),used/100)
        # Another pool never masquerades as the account's weekly window.
        week['pool']='OTHER';rail.setProperty('gptWalletJson',json.dumps(dict(value,rate_limit_windows=[short,week])));self.app.processEvents()
        self.assertEqual(rail.findChild(QQuickItem,'modelLimitLabel').property('text'),'LIMIT 44%')
    def test_actual_rail_filter_changes_denominators_without_guessing_flow_or_hidden_modes(self):
        from PySide6.QtQuick import QQuickItem
        rail=self.load('TelemetryRail.qml');rail.setWidth(220);rail.setHeight(900)
        rows=[{'session_id':'a','engine':'GPT_TUI','label':'A'},
              {'session_id':'b','engine':'GPT_TUI','mode':'FLOW_TUI','label':'B'},
              {'session_id':'c','engine':'GROK_TUI','label':'C'},
              {'session_id':'d','label':'D'},
              {'session_id':'e','engine':'OTHER','mode':'FLOW_TUI','label':'E'}]
        rail.setProperty('chatSessionsJson',json.dumps(rows));self.app.processEvents()
        copy=rail.findChild(QQuickItem,'activityCoverageCopy')
        self.assertIn('Motor känd: 3/5 (60 %). Läge känt: 1/5 (20 %).',copy.property('text'))
        rail.setProperty('activityFilter','GPT');self.app.processEvents()
        self.assertIn('Sparade sessioner: 2 av 5.',copy.property('text'))
        self.assertIn('Motor känd: 2/2 (100 %). Läge känt: 1/2 (50 %).',copy.property('text'))
        self.assertIn('Ofiltrerat: motor 3/5 (60 %), läge 1/5 (20 %).',copy.property('text'))
        rail.setProperty('activityFilter','UNKNOWN');self.app.processEvents()
        self.assertIn('Motor känd: 0/2 (0 %). Läge känt: 0/2 (0 %).',copy.property('text'))
        rail.setProperty('chatSessionsJson','[]');self.app.processEvents()
        self.assertIn('0/0 (—)',copy.property('text'))

if __name__=='__main__':unittest.main()
