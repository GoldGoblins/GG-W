"""Selected-browser export, binary stdio and real renderer coverage contracts."""
import copy
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from backend import firefox_research as f, research_desk as desk, research_workbench as wb

ROOT=Path(__file__).resolve().parents[1]

def packet():
    return dict(schema=f.SCHEMA,export_id='f554b5da-f372-4029-a197-879880bb7cf2',
        page=dict(url='https://example.org/feed#top',title='Egen testlista',captured_at='2026-12-01T12:00:00Z'),
        coverage=dict(mode='REGION',region='First CSS match: #owned-list',examined_nodes=12,found_links=3,selected_links=2,node_budget=5000,link_budget=256,page_budget=1,
            scroll_window=[0,125,900,700,4000],truncated=False,dynamic_list=True,notes=['Rendered selected region only.']),
        links=[dict(url='https://example.org/a#one',label='Källa A',read_status='NOT_READ',image_status='NOT_CAPTURED',error=None),
               dict(url='https://example.org/a#two',label='Källa A del2',read_status='NOT_READ',image_status='NOT_CAPTURED',error=None)])

def frame(value):
    body=json.dumps(value,ensure_ascii=False).encode('utf-8');return struct.pack('=I',len(body))+body

class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='firefox-export-');self.root=Path(self.temp.name)
        self.bind=patch.object(desk,'ROOT',self.root/'desk');self.bind.start()
    def tearDown(self):self.bind.stop();self.temp.cleanup()

    def test_selected_links_are_paused_and_exact_coverage_reopens(self):
        source=packet();saved=f.receive(source)
        self.assertEqual(saved['status'],'IMPORTED');self.assertEqual(saved['queue_state'],'PAUSED')
        snap=wb.snapshot(saved['batch_id']);self.assertEqual(len(snap['items']),1)
        self.assertEqual(snap['items'][0]['state'],'PENDING');self.assertFalse(snap['automatic_execution'])
        value=wb.observation(saved['session'],saved['observation_id'],offset=0,length=48000)
        self.assertEqual(json.loads(value['text']),source)
        self.assertEqual(len(snap['items'][0]['origins']),2)
        self.assertIn(source['page']['url'],snap['items'][0]['origins'][0]['discovery_anchor'])
        self.assertEqual(f.receive(source)['status'],'ALREADY_IMPORTED')
        self.assertEqual(len(wb.snapshot()['observations']),1)
        changed=copy.deepcopy(source);changed['links'][0]['label']='new'
        with self.assertRaisesRegex(ValueError,'CONTENT_CHANGED'):f.receive(changed)

    def test_untrusted_or_unbounded_fields_never_write(self):
        mutations=[lambda p:p.update(command='run'),lambda p:p['page'].update(url='https://u:pass@example.org/'),
          lambda p:p['links'][0].update(url='https://example.org/?token=dummy'),
          lambda p:p['links'][0].update(read_status='READ'),lambda p:p['links'][0].update(image_status='CAPTURED'),
          lambda p:p['coverage'].update(selected_links=1),lambda p:p['coverage'].update(page_budget=2),
          lambda p:p['coverage'].update(node_budget=5001),lambda p:p['coverage'].update(examined_nodes=True),
          lambda p:p['page'].update(captured_at='2026-12-01T12:00:00'),lambda p:p['coverage'].update(notes=['x'*301])]
        for mutate in mutations:
            p=packet();mutate(p)
            with self.subTest(p=p):
                with self.assertRaises((ValueError,TypeError)):f.receive(p)
        self.assertFalse(wb.snapshot()['observations']);self.assertFalse(wb.snapshot()['batches'])

    def test_stdio_frames_partial_reads_invalid_json_and_errors(self):
        class Short(io.BytesIO):
            def read(self,n=-1):return super().read(min(n,7))
        p=packet();self.assertEqual(f.read_frame(Short(frame(p))),p)
        for data in [b'\1',struct.pack('=I',f.MAX_FRAME+1),struct.pack('=I',10)+b'{}',struct.pack('=I',13)+b'{"a":1,"a":2}']:
            with self.assertRaises(ValueError):f.read_frame(io.BytesIO(data))
        out=io.BytesIO();self.assertEqual(f.serve(io.BytesIO(frame(p)),out),0)
        self.assertEqual(f.read_frame(io.BytesIO(out.getvalue()))['status'],'IMPORTED')
        out=io.BytesIO();self.assertEqual(f.serve(io.BytesIO(b'\1'),out),2)
        self.assertEqual(f.read_frame(io.BytesIO(out.getvalue()))['reason'],'INVALID_OR_UNAVAILABLE_EXPORT')

    def test_persistence_failure_is_not_imported_and_retry_is_safe(self):
        p=packet()
        with patch.object(wb,'observe',side_effect=OSError('dummy')):saved=f.receive(p)
        self.assertEqual(saved['status'],'INCOMPLETE');self.assertEqual(wb.snapshot()['batches'][0]['state'],'PAUSED')
        self.assertFalse(wb.snapshot()['observations']);self.assertEqual(f.receive(p)['status'],'IMPORTED')

    def test_existing_running_queue_is_not_falsely_reported_paused(self):
        p=packet();batch=wb.create_batch('Firefox: '+p['page']['title'],[dict(url=x['url'],discovery_anchor=p['page']['url']) for x in p['links']])
        wb.control_batch(batch['batch_id'],'resume')
        result=f.receive(p);self.assertEqual(result['queue_state'],'RUNNING')
        self.assertEqual(wb.snapshot(batch['batch_id'])['batches'][0]['state'],'RUNNING')
        with wb._db(write=True) as db:db.execute('UPDATE wb_observations SET source=? WHERE id=?',('different-source',result['observation_id']))
        with self.assertRaisesRegex(ValueError,'CONTENT_CHANGED'):f.receive(p)
        with wb._db(write=True) as db:db.execute('UPDATE wb_observations SET source=? WHERE id=?',(p['page']['url'],result['observation_id']))
        with wb._db(write=True) as db:db.execute('UPDATE wb_observations SET body=? WHERE id=?',('corrupt',result['observation_id']))
        with self.assertRaisesRegex(ValueError,'CONTENT_CHANGED'):f.receive(p)

    def test_structured_journal_redaction_preserves_valid_json_and_exact_retry(self):
        p=packet();p['page']['title']='Example token=dummy'
        p['links'][0]['label']='password=placeholder'
        validated,body=f.validate(p);saved=f.receive(p)
        original=wb.observation(saved['session'],saved['observation_id'],offset=0,length=48000)
        self.assertEqual(original['text'],body);self.assertEqual(json.loads(original['text']),validated)
        self.assertNotIn('placeholder',original['text']);self.assertNotIn('dummy',original['text'])
        self.assertEqual(f.receive(p)['status'],'ALREADY_IMPORTED')
        observed=wb.observe('own-json','own-data',json.dumps({'password':'dummy','title':'Example token=dummy','rows':[1,2]}),content_format='JSON')
        value=json.loads(wb.observation('own-json',observed['observation_id'],offset=0,length=48000)['text'])
        self.assertEqual(value,{'password':'[REDACTED]','title':'Example token=[REDACTED]','rows':[1,2]})
        before=len(wb.snapshot()['observations'])
        for content in ['{"x":1,"x":2}','['*1100+'0'+']'*1100,'{"n":NaN}']:
            with self.assertRaises(ValueError):wb.observe('own-json','own-data',content,content_format='JSON')
        self.assertEqual(len(wb.snapshot()['observations']),before)

    def test_quoted_credential_text_redaction_is_stable_across_native_retry(self):
        p=packet();p['page']['title']='Example {"api_key":"dummy"}'
        p['links'][0]['label']='Text {"password":"placeholder"}'
        validated,body=f.validate(p);saved=f.receive(p)
        original=wb.observation(saved['session'],saved['observation_id'],offset=0,length=48000)
        self.assertEqual(original['text'],body)
        self.assertEqual(f.receive(p)['status'],'ALREADY_IMPORTED')

    def test_actual_native_cli_reopens_existing_shared_journal(self):
        env={**os.environ,'GG_RESEARCH_DESK_ROOT':str(self.root/'desk')}
        args=[sys.executable,'-X','utf8','-B',str(ROOT/'gg-firefox'),'host']
        first=subprocess.run(args,input=frame(packet()),capture_output=True,env=env,cwd=ROOT,timeout=15)
        self.assertEqual(first.returncode,0,first.stderr.decode('utf-8','replace'))
        a=f.read_frame(io.BytesIO(first.stdout));self.assertEqual(a['status'],'IMPORTED')
        second=subprocess.run(args,input=frame(packet()),capture_output=True,env=env,cwd=ROOT,timeout=15)
        self.assertEqual(f.read_frame(io.BytesIO(second.stdout))['observation_id'],a['observation_id'])
        read=subprocess.run([sys.executable,'-B',str(ROOT/'gg-research'),'workbench','observation'],input=json.dumps(dict(session=a['session'],observation_id=a['observation_id'],offset=0,length=48000)).encode(),capture_output=True,env=env,cwd=ROOT,timeout=15)
        self.assertEqual(json.loads(json.loads(read.stdout)['text']),packet())

    def test_two_native_deliveries_share_one_exact_export(self):
        from concurrent.futures import ThreadPoolExecutor
        env={**os.environ,'GG_RESEARCH_DESK_ROOT':str(self.root/'desk')}
        wb.snapshot()
        def send(_):
            run=subprocess.run([sys.executable,'-X','utf8','-B',str(ROOT/'gg-firefox'),'host'],input=frame(packet()),capture_output=True,env=env,cwd=ROOT,timeout=15)
            self.assertEqual(run.returncode,0,run.stderr.decode('utf-8','replace'))
            return f.read_frame(io.BytesIO(run.stdout))
        with ThreadPoolExecutor(max_workers=2) as pool:a,b=pool.map(send,[0,1])
        self.assertEqual(a['observation_id'],b['observation_id']);self.assertEqual(len(wb.snapshot()['observations']),1)

    def test_explicit_setup_generates_only_allowed_manifest_without_registration(self):
        result=f.setup(self.root/'host')
        self.assertFalse(result['registered']);manifest=json.loads(Path(result['manifest']).read_text())
        extension=json.loads((ROOT/'integrations/firefox-research/manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['allowed_extensions'],[extension['browser_specific_settings']['gecko']['id']])
        self.assertEqual(set(extension['permissions']),{'activeTab','scripting','nativeMessaging'})
        self.assertNotIn('host_permissions',extension);self.assertEqual(manifest['type'],'stdio')
        self.assertIn('gg-firefox',Path(manifest['path']).read_text());self.assertNotIn('start ',Path(manifest['path']).read_text().lower())


class RealDomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtWebEngineWidgets import QWebEngineView
        cls.app=QApplication.instance() or QApplication([])
        cls.view=QWebEngineView();cls.view.resize(900,700);cls.view.show()
        cls.page=cls.view.page();cls.app.processEvents()
        cls.source=(ROOT/'integrations/firefox-research/collector.js').read_text(encoding='utf-8')
    @classmethod
    def tearDownClass(cls):cls.view.close();cls.view.deleteLater();cls.app.processEvents()
    def wait(self,predicate,seconds=12):
        end=time.monotonic()+seconds
        while not predicate() and time.monotonic()<end:self.app.processEvents();time.sleep(.005)
        self.assertTrue(predicate(),'Qt browser callback timeout')
    def html(self,body):
        from PySide6.QtCore import QUrl
        done=[];self.page.loadFinished.connect(done.append)
        self.page.setHtml('<!doctype html><meta charset="utf-8"><title>Own source</title>'+body,QUrl('https://example.org/'))
        self.wait(lambda:bool(done));self.page.loadFinished.disconnect(done.append)
    def js(self,code):
        done=[];self.page.runJavaScript('JSON.stringify((()=>{'+code+'})())',lambda x:done.append(x));self.wait(lambda:bool(done));return json.loads(done[0])

    def test_region_after_many_navigation_links_and_dynamic_coverage(self):
        self.html('<nav>'+''.join('<a href="/nav'+str(i)+'">nav</a>' for i in range(1500))+'</nav><main id="material" role="feed"><a href="/paper#one">Ångström</a><a href="/repo">Repo</a></main>')
        value=self.js(self.source+';return ggCollectLinks({mode:"REGION",selector:"#material",mark:true});')
        self.assertEqual([x['url'] for x in value['links']],['https://example.org/paper#one','https://example.org/repo'])
        self.assertTrue(value['coverage']['dynamic_list']);self.assertFalse(value['coverage']['truncated'])
        self.assertEqual(value['coverage']['page_budget'],1)
        self.assertEqual(self.js('return document.querySelectorAll("[data-gg-research-link]").length;'),2)

    def test_budgets_are_truthful_and_marking_preserves_focus_text_and_colors(self):
        self.html('<input id="focus"><section id="region">'+''.join('<a style="display:block;color:rgb(10,20,30)" href="/p'+str(i)+'">länk'+str(i)+'</a>' for i in range(20))+'</section>')
        value=self.js(self.source+';document.querySelector("#focus").focus();const a=document.querySelector("a"),before=[a.textContent,getComputedStyle(a).color];const p=ggCollectLinks({mode:"REGION",selector:"#region",linkBudget:3,mark:true});return {p,stable:JSON.stringify(before)===JSON.stringify([a.textContent,getComputedStyle(a).color]),focus:document.activeElement.id};')
        self.assertEqual(len(value['p']['links']),3);self.assertTrue(value['p']['coverage']['truncated']);self.assertTrue(value['stable']);self.assertEqual(value['focus'],'focus')
        value=self.js(self.source+';return ggCollectLinks({mode:"REGION",selector:"#region",nodeBudget:2});')
        self.assertTrue(value['coverage']['truncated']);self.assertEqual(value['coverage']['examined_nodes'],2)

    def test_selected_range_excludes_same_url_elsewhere_and_empty_scope_fails(self):
        self.html('<p><a id="a" href="/same">one</a><a id="b" href="/same">two</a></p>')
        value=self.js(self.source+';const s=getSelection(),r=document.createRange();r.selectNode(document.querySelector("#a"));s.removeAllRanges();s.addRange(r);const p=ggCollectLinks({mode:"SELECTION",mark:true});return {p,unselected:document.querySelector("#b").hasAttribute("data-gg-research-link")};')
        self.assertEqual(len(value['p']['links']),1);self.assertFalse(value['unselected'])
        result=self.js(self.source+';getSelection().removeAllRanges();try{ggCollectLinks({mode:"SELECTION"});return false;}catch(_){return true;}')
        self.assertTrue(result)

    def test_viewport_hidden_links_and_snapshot_destinations_are_unread(self):
        self.html('<a href="/visible" style="display:block;width:40px;height:20px">visible</a><a style="display:none" href="/hidden">hidden</a><div style="height:5000px"></div><a href="/below">below</a>')
        value=self.js(self.source+';return ggCollectLinks({mode:"VIEWPORT"});')
        # QWebEnginePage's default viewport is platform dependent; assert the
        # explicit coverage against actual DOM geometry rather than a fake size.
        expected=self.js('return [...document.querySelectorAll("a")].filter(a=>{const r=a.getBoundingClientRect();return r.width>0&&r.height>0&&r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth}).map(a=>a.href);')
        self.assertEqual(expected,['https://example.org/visible'])
        self.assertEqual([x['url'] for x in value['links']],expected)
        self.assertTrue(all(x['read_status']=='NOT_READ' and x['image_status']=='NOT_CAPTURED' and x['error'] is None for x in value['links']))

    def test_popup_explicit_selection_exports_one_paused_journal_entry(self):
        # Firefox API boundary is simulated; popup scripts and DOM are real Qt
        # browser execution, and the emitted native payload uses the real host.
        p=packet();p['coverage']['selected_links']=2
        self.html('<p>Popup test</p>')
        folder=ROOT/'integrations/firefox-research'
        script=(folder/'popup.js').read_text(encoding='utf-8')
        html=(folder/'popup.html').read_text(encoding='utf-8')
        html=html[:html.index('<script src=')]
        bootstrap='document.body.innerHTML='+json.dumps(html[html.index('<body>')+6:])+';globalThis.browser={tabs:{query:async()=>[{id:1}]},scripting:{executeScript:async()=>[{result:'+json.dumps(p)+'}]},runtime:{sendNativeMessage:async(name,value)=>{globalThis.sent={name,value};return {status:"IMPORTED",queue_state:"PAUSED"};}}};'
        self.js(bootstrap+self.source+';'+script+';document.querySelector("#collect").click();return true;')
        self.wait(lambda:self.js('return !document.querySelector("#export").disabled;'))
        self.assertEqual(self.js('return document.querySelectorAll("#links input").length;'),2)
        self.js('document.querySelector("#links input").checked=false;document.querySelector("#export").click();return true;')
        self.wait(lambda:self.js('return !!globalThis.sent;'))
        sent=self.js('return globalThis.sent;');self.assertEqual(sent['name'],f.HOST_NAME)
        self.assertEqual(len(sent['value']['links']),1);self.assertEqual(sent['value']['coverage']['selected_links'],1)
        with tempfile.TemporaryDirectory(prefix='popup-receive-') as own,patch.object(desk,'ROOT',Path(own)/'desk'):
            saved=f.receive(sent['value']);self.assertEqual(saved['status'],'IMPORTED')
            self.assertEqual(wb.snapshot(saved['batch_id'])['items'][0]['state'],'PENDING')
        self.assertIn('Länkkön är pausad',self.js('return document.querySelector("#notice").textContent;'))

if __name__=='__main__':unittest.main()
