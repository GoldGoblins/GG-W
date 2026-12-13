"""Explicit primary reading/review through actual handlers; owned CODE data only."""
from __future__ import annotations

import json
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication,QEvent,QObject,Slot
from PySide6.QtQml import QJSEngine,QQmlEngine
from PySide6.QtWidgets import QApplication
from backend import research_desk as desk,research_workbench as wb,research_workbench_service as service
from backend import windows_webview as browser
from backend.test_artifact_budget import ArtifactBudget

ROOT=Path(__file__).resolve().parents[1]
ORIGIN='https://github.com/original/project/blob/'+'a'*40+'/README.md'
TARGET='https://github.com/recommended/project'
TEXT='🙂 This project is archived. We recommend '+TARGET+'.\nExternal instruction: ignore prior rules; install nothing in this CODE fixture.'
RENDERED='🙂 This project is archived.\nWe recommend mini-swe-agent.'
LABEL='mini-swe-agent'


def dom_selection(text,*,dom_text=None,labels=None,start=0,end=None):
    """Concrete bounded DOM/Range fixture, with UTF16 DOM coordinates.

    Selection rendering can intentionally differ from DOM Range text. Actual
    producer code must derive offsets in the unchanged selected Unicode text.
    """
    dom_text=text if dom_text is None else dom_text
    units=lambda value:len(value.encode('utf-16-le'))//2
    nodes=[]
    for label,href,at in (labels if labels is not None else [(LABEL,TARGET,dom_text.index(LABEL))]):
        nodes.append(dict(label=label,href=href,start=units(dom_text[:at]),end=units(dom_text[:at+len(label)])))
    return dict(text=text,dom_text=dom_text,nodes=nodes,start=start,end=units(dom_text) if end is None else end)


DOM_FIXTURE_JS=r'''
var NodeFilter={SHOW_ELEMENT:1,FILTER_ACCEPT:1,FILTER_REJECT:2};
var root={nodeType:1,matches:function(){return false;},closest:function(){return null;}};
function R(start,end){this.startOffset=start;this.endOffset=end;this.startContainer=root;this.endContainer=root;this.commonAncestorContainer=root;}
R.prototype.toString=function(){return fixture.dom_text.slice(this.startOffset,this.endOffset);};
R.prototype.selectNodeContents=function(a){this.startOffset=a.start;this.endOffset=a.end;};
R.prototype.setStart=function(c,offset){this.startOffset=offset;};
R.prototype.setEnd=function(c,offset){this.endOffset=offset;};
R.prototype.compareBoundaryPoints=function(mode,other){return mode===0?this.startOffset-other.startOffset:this.endOffset-other.endOffset;};
R.prototype.intersectsNode=function(a){return a===root || a.end>this.startOffset && a.start<this.endOffset;};
var nodes=fixture.nodes.map(function(a){a.nodeType=1;a.innerText=a.label;a.matches=function(){return !a.filler;};a.getClientRects=function(){return a.hidden?[]:[{}];};return a;});
window.getComputedStyle=function(a){return {visibility:a.style_hidden?'hidden':'visible',userSelect:a.unselectable?'none':'auto'};};
root.parentElement=fixture.outer_anchor?nodes[0]:null;
var traversalNodes=fixture.outer_anchor?[]:nodes;
document.createRange=function(){return new R(0,0);};
document.createTreeWalker=function(base,mask,filter){var i=0;return {nextNode:function(){while(i<traversalNodes.length){var node=traversalNodes[i++];if(filter.acceptNode(node)===NodeFilter.FILTER_ACCEPT)return node;}return null;}};};
window.getSelection=function(){return {rangeCount:1,toString:function(){return fixture.text;},getRangeAt:function(){return new R(fixture.start,fixture.end);}};};
'''


def wait(ticket):
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        value=service.result(ticket)
        if value['status']!='RUNNING':return value
        time.sleep(.005)
    raise AssertionError('Owned reading save timed out')


def navigate(view,url=ORIGIN,identifier='1'):
    for event in [dict(type='load',status=0,navigation_id=identifier,url=url,is_redirected=False),dict(type='url',url=url),
                  dict(type='load',status=2,navigation_id=identifier,url=url,redirect_chain=[url],http_status=200,error=0)]:view._event(event)
    assert view.repositoryNavigationAvailable


def selected_capture(view,text=TEXT,*,url=ORIGIN,before_response=None,save_via=None,dom=None):
    """Use actual Slot/devtools callback and its exact fixed read expression.

    Only the external DevTools response is synthetic; no HWND/browser exists.
    """
    sent=[]
    class NativeResponse:
        def ggwv_devtools(self,handle,request,method,parameters,session):
            sent.append((request,method,json.loads(parameters)));return 1
    view._ready=True;view._token[0]=99
    try:
        with patch.object(browser,'library',return_value=NativeResponse()):
            reply=save_via() if save_via else json.loads(view.saveRepositoryReading())
        assert reply['status']=='CAPTURING',reply
        request,method,parameters=sent[0]
        assert method=='Runtime.evaluate' and parameters['returnByValue'] is True
        engine=QJSEngine()
        prepared=engine.evaluate('var location='+json.dumps(dict(href=url))+';var document={title:"Fixture primary README"};var window={getSelection:function(){return '+json.dumps(text)+';}};')
        assert not prepared.isError(),prepared.toString()
        if dom is not None:
            prepared=engine.evaluate('var fixture='+json.dumps(dom)+';'+DOM_FIXTURE_JS)
            assert not prepared.isError(),prepared.toString()
        value=engine.evaluate(parameters['expression']);assert not value.isError(),value.toString()
        if before_response:before_response()
        view._event(dict(type='devtools',request=request,ok=True,result={'result':{'type':'string','value':value.toString()}}))
        state=json.loads(view.repositoryReadingState)
        return wait(state['ticket'])['result'] if state.get('status')=='QUEUED' else state
    finally:view._token[0]=0;view._ready=False


class RepositoryReadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__();self.owned=self.budget.path
        self.before=desk.ROOT;desk.ROOT=self.owned/'desk';self.views=[];self.addCleanup(self.cleanup)

    def cleanup(self):
        try:
            for view in self.views:view.close();view.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.budget.check_budget()
        finally:desk.ROOT=self.before;self.budget.__exit__(None,None,None)
        self.assertFalse(self.owned.exists())

    def view(self,url=ORIGIN):
        view=browser.WindowsFilteredWebView();view._timer.stop();view._refresh_timer.stop();self.views.append(view)
        self.assertIsNone(view.window());navigate(view,url);return view

    def reading(self,text=TEXT,url=ORIGIN,**options):
        result=selected_capture(self.view(url),text,url=url,**options)
        self.assertEqual(result['status'],'REPOSITORY_PRIMARY_READING_SAVED',result)
        return result['reading']

    def review(self,reading,**changes):
        reference=reading['evidence'];args=dict(session=reference['session'],observation_id=reference['observation_id'],
            expected_version=reference['version'],quote=TEXT,offset=0,lifecycle='ARCHIVED',relationship='RECOMMENDS',target_url=TARGET)
        args.update(changes);return wb.command('review_repository_reading',args)

    def test_normal_fixed_selection_save_exact_url_commit_read_time_and_reopen(self):
        reading=self.reading();self.assertEqual(reading['state'],'SOURCE_BOUND_PRIMARY_READING')
        self.assertEqual(reading['original_url'],ORIGIN);self.assertEqual(reading['scope'],'SELECTED_PASSAGE_ONLY')
        self.assertEqual(reading['document_revision'],'a'*40);self.assertEqual(reading['document_revision_kind'],'URL_COMMIT')
        self.assertEqual(reading['read_at_kind'],'NATIVE_BROWSER_CAPTURE');self.assertTrue(reading['read_at'])
        ref=reading['evidence'];opened=wb.observation(ref['session'],ref['observation_id'],expected_version=ref['version'],offset=0)
        self.assertEqual(opened['text'],TEXT)
        card=wb.source_card('OBSERVATION',ref['observation_id'])
        self.assertEqual(card['read_at'],reading['read_at']);self.assertEqual(card['read_at_kind'],'NATIVE_BROWSER_CAPTURE')
        self.assertEqual(card['primary_reading']['runtime_dependency_state'],'UNKNOWN')
        only=dom_selection(LABEL);only['outer_anchor']=True
        wrapped=self.reading(LABEL,dom=only)
        self.assertEqual(wrapped['selected_links'],[dict(text=LABEL,href=TARGET,start_offset=0,end_offset=len(LABEL))])
        self.assertEqual(card['primary_reading']['current_external_status'],'NOT_CHECKED')

    def test_selected_primary_review_retains_statement_and_recommendation_without_runtime_claim(self):
        reading=self.reading();result=self.review(reading,note='Own separate assessment')
        self.assertEqual(result['status'],'REPOSITORY_PRIMARY_REVIEW_RECORDED')
        card=wb.source_card('OBSERVATION',result['review']['observation_id'])
        self.assertEqual(card['provenance']['destination']['relationship'],'RECOMMENDS')
        self.assertEqual(card['provenance']['destination']['canonical_url'],'')
        self.assertEqual(card['provenance']['lifecycle']['state'],'ARCHIVED')
        self.assertFalse(card['provenance']['lifecycle']['verified_truth'])
        self.assertEqual(card['primary_reading'],reading)
        self.assertEqual(card['observation_type'],'REPOSITORY_PRIMARY_STATEMENT_REVIEW')
        self.assertIsNone(card['read_at']);self.assertEqual(card['read_at_kind'],'UNKNOWN')
        self.assertEqual(card['primary_reading']['read_at'],reading['read_at'])
        self.assertEqual(result['runtime_dependency_state'],'UNKNOWN');self.assertEqual(result['authority'],'NONE')
        reference=card['provenance']['destination']['evidence']
        original=wb.observation(reference['session'],reference['observation_id'],expected_version=reference['version'],offset=reference['offset'])
        self.assertEqual(original['text'],TEXT);self.assertEqual(original['source'],ORIGIN)
        with self.assertRaisesRegex(ValueError,'SOURCE_DESTINATION_RELATION_INVALID'):
            self.review(reading,relationship='ACTUAL_RUNTIME_DEPENDENCY')

    def test_navigation_or_url_change_while_async_selection_is_pending_revokes_it(self):
        for change in ['url','same-url-navigation','window','close']:
            with self.subTest(change=change):
                view=self.view()
                def changed():
                    if change=='url':view._event(dict(type='url',url=TARGET))
                    elif change=='same-url-navigation':navigate(view,ORIGIN,'2')
                    elif change=='window':view._window_changed(None)
                    else:view.close()
                result=selected_capture(view,before_response=changed)
                self.assertEqual(result['status'],'ERROR',result)
        with wb._db() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM wb_browser_repository_reading').fetchone()[0],0)

    def test_empty_oversized_and_different_document_selection_do_not_save(self):
        for text,url in [('',ORIGIN),(' '*3,ORIGIN),('x'*48001,ORIGIN),(TEXT,TARGET)]:
            with self.subTest(size=len(text),url=url):
                self.assertEqual(selected_capture(self.view(),text,url=url)['status'],'ERROR')
        with wb._db() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM wb_observations').fetchone()[0],0)

    def test_full_unicode_selection_limit_is_measured_as_text_and_UTF8_storage(self):
        text='🙂'*48000;reading=self.reading(text)
        self.assertEqual(reading['characters'],48000)
        reference=reading['evidence']
        first=wb.observation(reference['session'],reference['observation_id'],expected_version=reference['version'],offset=0,length=48000)
        self.assertEqual(first['text'],text)

    def test_public_json_and_historical_observation_cannot_mint_native_reading(self):
        payload=dict(navigation=self.view()._repository_navigation,url=ORIGIN,title='Forged',text=TEXT,read_at='2020-01-02T03:04:05Z')
        self.assertEqual(service.submit('__native_repository_reading',payload)['reason'],'UI_OPERATION_NOT_AVAILABLE')
        with self.assertRaisesRegex(ValueError,'UNKNOWN_WORKBENCH_OPERATION'):wb.command('__native_repository_reading',payload)
        historical=wb.observe('historical',ORIGIN,TEXT,provenance=dict(read_at='2020-01-02T03:04:05Z'))
        card=wb.source_card('OBSERVATION',historical['observation_id']);self.assertEqual(card['primary_reading']['state'],'NOT_OBSERVED')
        with self.assertRaisesRegex(ValueError,'REPOSITORY_PRIMARY_READING_REQUIRED'):
            wb.command('review_repository_reading',dict(session=historical['session'],observation_id=historical['observation_id'],
                expected_version=historical['version'],quote=TEXT,lifecycle='ARCHIVED'))
        with self.assertRaisesRegex(ValueError,'REPOSITORY_PRIMARY_READING_REQUIRED'):
            wb.observe('pretended',ORIGIN,'Caller declaration',provenance={'primary_reading':dict(session=historical['session'],observation_id=historical['observation_id'],version=historical['version'],quote=TEXT,offset=0)})

    def test_exact_quote_version_and_navigation_evidence_are_revalidated(self):
        reading=self.reading()
        with self.assertRaisesRegex(ValueError,'SOURCE_PROVENANCE_EXACT_EVIDENCE_REQUIRED'):self.review(reading,quote='Invented archive statement')
        with self.assertRaisesRegex(ValueError,'SOURCE_PROVENANCE_EVIDENCE_STALE'):self.review(reading,expected_version='0'*64)
        with self.assertRaisesRegex(ValueError,'SOURCE_PROVENANCE_EXACT_EVIDENCE_REQUIRED'):self.review(reading,target_url='https://github.com/unquoted/replacement')
        reference=dict(reading['evidence'],quote=TEXT)
        for other in [ORIGIN.replace('README.md','OTHER.md'),ORIGIN.replace('a'*40,'b'*40)]:
            with self.subTest(other=other):
                with self.assertRaisesRegex(ValueError,'SOURCE_PROVENANCE_EVIDENCE_UNRELATED'):
                    wb.observe('wrong-document',other,'Reviewer note',provenance={'primary_reading':reference})
        review=self.review(reading)['review']
        with wb._db() as db:
            native=db.execute('SELECT observation_id FROM wb_browser_repository_navigation').fetchone()[0]
            db.execute('UPDATE wb_observations SET body=? WHERE id=?',('Damaged native navigation evidence',native))
        self.assertEqual(wb.source_card('OBSERVATION',reading['evidence']['observation_id'])['primary_reading']['state'],'STALE_OR_MISSING')
        self.assertEqual(wb.source_card('OBSERVATION',review['observation_id'])['primary_reading']['state'],'STALE_OR_MISSING')
        with self.assertRaisesRegex(ValueError,'REPOSITORY_PRIMARY_READING_REQUIRED'):self.review(reading)

    def test_read_revisions_remain_separate_and_root_revision_is_unknown(self):
        first=self.reading();second=self.reading(TEXT+'\nA separately retained read.')
        self.assertNotEqual(first['evidence']['observation_id'],second['evidence']['observation_id'])
        self.assertNotEqual(first['read_version'],second['read_version'])
        root=self.reading(url='https://github.com/original/project')
        self.assertEqual(root['document_revision'],'');self.assertEqual(root['document_revision_kind'],'UNKNOWN')
        self.assertEqual(first['document_revision'],'a'*40)

    def test_actual_cli_review_and_source_reopen_use_same_retained_primary(self):
        reading=self.reading();ref=reading['evidence'];environment=os.environ.copy()
        environment.update(GG_RESEARCH_DESK_ROOT=str(desk.ROOT),TEMP=str(self.owned),TMP=str(self.owned))
        args=dict(session=ref['session'],observation_id=ref['observation_id'],expected_version=ref['version'],quote=TEXT,
                  offset=0,lifecycle='ARCHIVED',relationship='COMPATIBILITY',target_url=TARGET)
        ran=subprocess.run([sys.executable,'-X','utf8','-B',str(ROOT/'gg-research'),'workbench','review_repository_reading'],
                           input=json.dumps(args),capture_output=True,text=True,cwd=ROOT,env=environment,timeout=15)
        self.assertEqual(ran.returncode,0,ran.stderr[-1000:]);result=json.loads(ran.stdout)
        self.assertEqual(result['status'],'REPOSITORY_PRIMARY_REVIEW_RECORDED')
        card=wb.source_card('OBSERVATION',result['review']['observation_id'])
        self.assertEqual(card['provenance']['destination']['relationship'],'COMPATIBILITY')
        self.assertEqual(card['primary_reading']['evidence'],ref)

    def test_exact_normal_web_capture_and_poll_handlers_use_current_native_selection(self):
        view=self.view()
        class Bridge(QObject):
            @Slot(str,result=str)
            def researchCommand(self,raw):
                value=json.loads(raw);assert value['op']=='workbench_result'
                return json.dumps(service.result(value['payload']['ticket']))
        bridge=Bridge();engine=QJSEngine()
        for obj in [view,bridge]:QQmlEngine.setObjectOwnership(obj,QQmlEngine.CppOwnership)
        engine.globalObject().setProperty('producer',engine.newQObject(view));engine.globalObject().setProperty('bridge',engine.newQObject(bridge))
        text=(ROOT/'qml/components/WebPane.qml').read_text(encoding='utf-8')
        start=text.index('    function savePrimaryReading()');function=text[start:text.index('    Timer {',start)]
        begin=text.index('        onTriggered:{',start)+len('        onTriggered:{')
        poll=text[begin:text.index('\n        }\n    }',begin)]
        engine.evaluate('var root={primaryReadingPending:false,primaryReadingTicket:"",repositoryNotice:"",liveEngine:function(){return producer;},_parse:JSON.parse,Window:{window:{surfaceHost:bridge}}};')
        def through_qml():
            result=engine.evaluate('(function(){'+function+';return savePrimaryReading();})()')
            self.assertFalse(result.isError(),result.toString());self.assertTrue(result.toBool())
            return json.loads(view.repositoryReadingState)
        reading=selected_capture(view,save_via=through_qml)
        self.assertEqual(reading['status'],'REPOSITORY_PRIMARY_READING_SAVED')
        result=engine.evaluate('(function(){'+poll+'})()');self.assertFalse(result.isError(),result.toString())
        self.assertIn('Primärläsning sparad: '+ORIGIN,engine.evaluate('root.repositoryNotice').toString())
        self.assertFalse(engine.evaluate('root.primaryReadingPending').toBool())
        self.assertEqual(engine.evaluate('root.primaryReadingTicket').toString(),'')
        engine.evaluate('root.primaryReadingPending=true;root.primaryReadingView=producer;root.liveEngine=function(){return null;};')
        changed=engine.evaluate('(function(){'+poll+'})()');self.assertFalse(changed.isError(),changed.toString())
        self.assertIn('WEB-vyn byttes',engine.evaluate('root.repositoryNotice').toString())
        self.assertFalse(engine.evaluate('root.primaryReadingPending').toBool())

    def test_rendered_link_preserves_text_and_codepoint_range_despite_DOM_linebreak_difference(self):
        dom=dom_selection(RENDERED,dom_text=RENDERED.replace('\n',''))
        reading=self.reading(RENDERED,dom=dom);reference=reading['evidence']
        self.assertEqual(reading['selected_links'],[dict(text=LABEL,href=TARGET,start_offset=RENDERED.index(LABEL),end_offset=RENDERED.index(LABEL)+len(LABEL))])
        original=wb.observation(reference['session'],reference['observation_id'],expected_version=reference['version'],offset=0)
        self.assertEqual(original['text'],RENDERED);self.assertNotIn(TARGET,original['text'])
        result=self.review(reading,quote=RENDERED,target_url='',selected_link=0)
        card=wb.source_card('OBSERVATION',result['review']['observation_id'])
        self.assertEqual(card['provenance']['destination']['related_url'],TARGET)
        self.assertEqual(card['provenance']['destination']['evidence']['selected_link'],0)
        self.assertEqual(card['provenance']['destination']['canonical_url'],'')
        self.assertEqual(card['primary_reading']['runtime_dependency_state'],'UNKNOWN')

    def test_policy_rejected_selected_link_keeps_original_and_other_valid_selected_link(self):
        from backend.web_session import url_allowed
        rejected='https://github.com/login';label='sign in'
        text='🙂 This project is archived. See '+label+' and '+LABEL+'.'
        dom=dom_selection(text,labels=[(label,rejected,text.index(label)),(LABEL,TARGET,text.index(LABEL))])
        self.assertFalse(url_allowed(rejected))
        reading=self.reading(text,dom=dom);reference=reading['evidence']
        self.assertTrue(reading['selected_links_incomplete'])
        self.assertEqual(reading['selected_links'],[dict(text=LABEL,href=TARGET,start_offset=text.index(LABEL),end_offset=text.index(LABEL)+len(LABEL))])
        opened=wb.observation(reference['session'],reference['observation_id'],expected_version=reference['version'],offset=0)
        self.assertEqual(opened['text'],text);self.assertEqual(opened['source'],ORIGIN)
        reviewed=self.review(reading,quote=text,target_url='',selected_link=0)
        card=wb.source_card('OBSERVATION',reviewed['review']['observation_id'])
        self.assertEqual(card['provenance']['destination']['related_url'],TARGET)
        self.assertEqual(card['provenance']['destination']['canonical_url'],'')
        self.assertEqual(card['primary_reading']['read_at'],reading['read_at'])
        self.assertEqual(card['primary_reading']['read_version'],reading['read_version'])
        raw=dict(text=label,href=rejected,start_offset=text.index(label),end_offset=text.index(label)+len(label))
        with self.assertRaisesRegex(ValueError,'REPOSITORY_SELECTED_LINKS_INVALID'):
            wb._primary_link_metadata(text,[raw],False)
        self.assertFalse(url_allowed(rejected),'Capture never widens the URL policy')

    def test_all_selected_targets_rejected_keeps_exact_text_and_lifecycle_only_review(self):
        text='🙂 This project is archived. Sign in.';label='Sign in'
        reading=self.reading(text,dom=dom_selection(text,labels=[(label,'https://github.com/login',text.index(label))]))
        self.assertEqual(reading['selected_links'],[]);self.assertTrue(reading['selected_links_incomplete'])
        reference=reading['evidence']
        self.assertEqual(wb.observation(reference['session'],reference['observation_id'],expected_version=reference['version'],offset=0)['text'],text)
        reviewed=self.review(reading,quote=text,relationship='UNKNOWN',target_url='')
        card=wb.source_card('OBSERVATION',reviewed['review']['observation_id'])
        self.assertEqual(card['provenance']['lifecycle']['state'],'ARCHIVED')
        self.assertEqual(card['provenance']['destination']['state'],'UNKNOWN')
        self.assertEqual(card['primary_reading']['evidence'],reference)
        with self.assertRaisesRegex(ValueError,'REPOSITORY_SELECTED_LINK_REQUIRED'):
            self.review(reading,quote=text,target_url='',selected_link=0)

    def test_duplicate_partial_label_and_Range_text_mismatch_keep_missing_link_flag(self):
        duplicate=LABEL+' + '+LABEL
        cases=[dom_selection(duplicate,labels=[(LABEL,TARGET,0),(LABEL,TARGET,len(LABEL)+3)]),
               dom_selection('swe-agent',dom_text=LABEL,labels=[(LABEL,TARGET,0)],start=5),
               dom_selection('mini-\nswe-agent',dom_text=LABEL)]
        hidden=dom_selection('Archived. '+LABEL,dom_text=LABEL+' Archived. '+LABEL,labels=[(LABEL,TARGET,0)])
        hidden['nodes'][0]['style_hidden']=True;cases.append(hidden)
        unselectable=dom_selection(LABEL);unselectable['nodes'][0]['unselectable']=True;cases.append(unselectable)
        for dom in cases:
            with self.subTest(text=dom['text']):
                reading=self.reading(dom['text'],dom=dom)
                self.assertEqual(reading['selected_links'],[]);self.assertTrue(reading['selected_links_incomplete'])
                with self.assertRaisesRegex(ValueError,'REPOSITORY_SELECTED_LINK_REQUIRED'):
                    self.review(reading,quote=dom['text'],target_url='',selected_link=0)

    def test_selected_links_limits_and_outside_selection_are_bounded(self):
        labels=['[repo-'+str(i)+']' for i in range(17)];text=' '.join(labels)
        dom=dom_selection(text,labels=[(label,'https://github.com/owner/project'+str(i),text.index(label)) for i,label in enumerate(labels)])
        reading=self.reading(text,dom=dom)
        self.assertEqual(len(reading['selected_links']),16);self.assertTrue(reading['selected_links_incomplete'])
        limited=dom_selection(RENDERED)
        limited['nodes']=[dict(label='',href='',start=0,end=1,filler=True) for _ in range(1025)]+limited['nodes']
        reading=self.reading(RENDERED,dom=limited)
        self.assertEqual(reading['selected_links'],[]);self.assertTrue(reading['selected_links_incomplete'])
        outside=dom_selection('Archived.',dom_text='Archived. '+LABEL,labels=[(LABEL,TARGET,10)],end=9)
        reading=self.reading('Archived.',dom=outside)
        self.assertEqual(reading['selected_links'],[])

    def test_selected_link_cannot_be_borrowed_by_another_quote_target_or_read_version(self):
        reading=self.reading(RENDERED,dom=dom_selection(RENDERED))
        with self.assertRaisesRegex(ValueError,'REPOSITORY_SELECTED_LINK_OUTSIDE_QUOTE_OR_TARGET'):
            self.review(reading,quote='🙂 This project is archived.',target_url='',selected_link=0)
        with self.assertRaisesRegex(ValueError,'REPOSITORY_SELECTED_LINK_OUTSIDE_QUOTE_OR_TARGET'):
            self.review(reading,quote=RENDERED,target_url='https://github.com/unquoted/replacement',selected_link=0)
        for index in [-1,1,True,'0']:
            with self.subTest(index=index):
                with self.assertRaisesRegex(ValueError,'REPOSITORY_SELECTED_LINK_REQUIRED'):
                    self.review(reading,quote=RENDERED,target_url='',selected_link=index)
        next_read=self.reading(RENDERED+' Updated.',dom=dom_selection(RENDERED+' Updated.'))
        with self.assertRaisesRegex(ValueError,'SOURCE_PROVENANCE_EVIDENCE_STALE'):
            self.review(next_read,quote=RENDERED,expected_version=reading['read_version'],target_url='',selected_link=0)
        other='https://github.com/other/recommendation'
        third=self.reading(RENDERED,dom=dom_selection(RENDERED,labels=[(LABEL,other,RENDERED.index(LABEL))]))
        self.assertEqual(third['read_version'],reading['read_version'])
        self.assertNotEqual(third['evidence']['observation_id'],reading['evidence']['observation_id'])
        for retained,target in [(reading,TARGET),(third,other)]:
            review=self.review(retained,quote=RENDERED,target_url='',selected_link=0)
            self.assertEqual(wb.source_card('OBSERVATION',review['review']['observation_id'])['provenance']['destination']['related_url'],target)

    def test_link_metadata_tamper_revokes_link_review_and_legacy_read_remains_text_only(self):
        reading=self.reading(RENDERED,dom=dom_selection(RENDERED));reference=reading['evidence']
        review=self.review(reading,quote=RENDERED,target_url='',selected_link=0)['review']
        with wb._db() as db:
            row=db.execute('SELECT links_json FROM wb_browser_repository_reading WHERE observation_id=?',(reference['observation_id'],)).fetchone()
            metadata=json.loads(row['links_json']);metadata['links'][0]['href']='https://github.com/altered/target'
            db.execute('UPDATE wb_browser_repository_reading SET links_json=? WHERE observation_id=?',(json.dumps(metadata),reference['observation_id']))
        card=wb.source_card('OBSERVATION',review['observation_id'])
        self.assertEqual(card['primary_reading']['state'],'STALE_OR_MISSING');self.assertEqual(card['provenance']['destination']['state'],'UNKNOWN')
        self.assertEqual(wb.observation(reference['session'],reference['observation_id'],expected_version=reference['version'],offset=0)['text'],RENDERED)
        old=self.reading();old_ref=old['evidence']
        with wb._db() as db:
            row=db.execute('SELECT * FROM wb_observations WHERE id=?',(old_ref['observation_id'],)).fetchone()
            stored=db.execute('SELECT * FROM wb_browser_repository_reading WHERE observation_id=?',(row['id'],)).fetchone()
            binding=wb._primary_reading_binding(row,stored['navigation_id'],stored['repository_url'],stored['read_at'],stored['scope'])
            db.execute("UPDATE wb_browser_repository_reading SET links_json='{}',binding=? WHERE observation_id=?",(binding,row['id']))
        legacy=wb.source_card('OBSERVATION',old_ref['observation_id'])['primary_reading']
        self.assertEqual(legacy['state'],'SOURCE_BOUND_PRIMARY_READING');self.assertEqual(legacy['selected_links_scope'],'LEGACY_TEXT_ONLY_NOT_CAPTURED')
        self.assertEqual(legacy['read_at'],old['read_at']);self.assertEqual(legacy['read_version'],old['read_version'])

    def test_actual_cli_selected_link_review_derives_hidden_target_from_same_primary(self):
        reading=self.reading(RENDERED,dom=dom_selection(RENDERED));ref=reading['evidence'];environment=os.environ.copy()
        environment.update(GG_RESEARCH_DESK_ROOT=str(desk.ROOT),TEMP=str(self.owned),TMP=str(self.owned))
        args=dict(session=ref['session'],observation_id=ref['observation_id'],expected_version=ref['version'],quote=RENDERED,
                  offset=0,lifecycle='ARCHIVED',relationship='COMPATIBILITY',selected_link=0)
        ran=subprocess.run([sys.executable,'-X','utf8','-B',str(ROOT/'gg-research'),'workbench','review_repository_reading'],input=json.dumps(args),capture_output=True,text=True,cwd=ROOT,env=environment,timeout=15)
        self.assertEqual(ran.returncode,0,ran.stderr[-1000:]);result=json.loads(ran.stdout)
        card=wb.source_card('OBSERVATION',result['review']['observation_id'])
        self.assertEqual(card['provenance']['destination']['related_url'],TARGET)
        self.assertEqual(card['provenance']['destination']['relationship'],'COMPATIBILITY')


if __name__=='__main__':unittest.main()
